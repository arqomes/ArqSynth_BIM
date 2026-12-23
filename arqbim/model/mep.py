"""(0.722) AutoMEP on a project (docs/ARQSYNTH_AUTOMEP.md): the model read as core/mep sees it — its rooms with their
use and what is in them, its pipes, ducts, fittings and equipment as one graph joined port to port —, the place's data
kept with the project, and each clash told by what it asks for.

Its connectors are the IFC's own ports (IfcDistributionPort), which every fixture, appliance and unit of the program
already had: no entity of its own. Its clashes are model/clashes.py's, its rooms' uses the programme's and the
Verifier's (model/program_rules.py). It reads; the only thing written here is the place's data."""

import json
import math
from dataclasses import dataclass, field

import numpy as np

import ifcopenshell.util.element as ue

from ..core.appliances import HEATERS, POWERS as APPLIANCE_POWERS, PUMP, RAIN_TANK, REUSE, SUPPLY
from ..core.mep import context as cx
from ..core.mep import crossings as cr
from ..core.mep import graph as gr
from ..core.mep import needs as nd
from ..ifc import branches, electrical, systems
from .kept import Kept
from .water_calc import _fixture_kind, _ports

STAMP = "AutoMEP"                   # the building's: the place's data (JSON)
DRAINS = tuple(k for k, v in systems.SYSTEMS.items() if v[4])
# a duct's port with no system of its own is told by its name (ifc/equipment.py, ifc/terminals.py)
AIR = {"supply": "supply_air", "return": "return_air", "exhaust": "exhaust"}
SANITARY = {"TOILETPAN": "wc", "WCSEAT": "wc", "WASHHANDBASIN": "basin", "BIDET": "bidet", "SHOWER": "shower",
            "BATH": "bath", "SINK": "kitchen_sink"}           # another program's fixture, by its PredefinedType
PRESSURE = (10.0, 2000.0)           # kPa: what may be given as the supply's pressure
_KEPT = Kept()


# ---------------------------------------------------------------- the place's data

def _building(ifc):
    found = ifc.file.by_type("IfcBuilding")
    return found[0] if found else None


def settings(doc):
    """The place's data (core/mep/context.py), each thing «not said» until someone says it."""
    building = _building(doc.ifc)
    raw = doc.ifc._params(building).get(STAMP) if building is not None else None
    try:
        found = json.loads(raw) if raw else {}
    except (TypeError, ValueError):
        found = {}
    return cx.clean(found if isinstance(found, dict) else {})


def pressure_of(doc):
    """The supply's pressure (kPa) the project says, or None — never the program's own (water_calc.SUPPLY)."""
    from ..verify import project
    value = project.settings(doc).get("water_pressure")
    return float(value) if isinstance(value, (int, float)) and value > 0 else None


def rain_of(doc):
    """(0.724) (the rain's intensity mm/h, "said" | "region"), or None: nobody has said it — region A, which the
    gutters are checked for then (model/rain_calc.py), is the program's and not the place's."""
    from . import rain_calc
    value, whose = rain_calc.intensity_of(doc)
    return None if whose == "assumed" else (value, whose)


def country_of(doc):
    from ..verify import project
    return project.settings(doc).get("country")


def set_settings(doc, values, pressure=False, label=""):
    """The place's data changed — and the supply's pressure where the Verifier keeps it (pressure: kPa, None: taken
    away, False: as it is). One undo step; none when nothing changes. Returns whether it changed."""
    from ..verify import project
    from .document import IfcCommand
    now = settings(doc)
    after = cx.clean(dict(now, **values))
    verify = None
    if pressure is not False and pressure != pressure_of(doc):
        verify = dict(project.settings(doc), water_pressure=pressure)
    if after == now and verify is None:
        return False

    def action(ifc):
        building = _building(ifc)
        if building is not None and after != now:
            ifc._set_params(building, {STAMP: json.dumps(after, sort_keys=True, ensure_ascii=False)})
        if verify is not None:
            ifc.set_verify_settings(verify)
    doc.execute(IfcCommand(label, action, plan=False))
    return True


# ---------------------------------------------------------------- the networks

def _medium(e):
    """"pipe" | "duct" for a pipe, a duct or a fitting of one; None for what carries cables."""
    cls = e.is_a()
    if "Cable" in cls:
        return None
    return "duct" if "Duct" in cls else "pipe"


def _port_system(ifc, port):
    found = ifc.port_system(port)
    if found is None and (getattr(port, "PredefinedType", None) or "") == "DUCT":
        found = AIR.get((port.Name or "").lower())
    return found


def _port_what(port):
    """What a port in none of the program's systems is for (an air terminal's neck, a unit's condensate), or None."""
    if (port.Name or "").lower() == "condensate":
        return "condensate"
    return "air" if (getattr(port, "PredefinedType", None) or "") == "DUCT" else None


def _is_cable(port):
    return (getattr(port, "PredefinedType", None) or "").startswith("CABLE") \
        or (getattr(port, "SystemType", None) or "") in ("ELECTRICAL", "LIGHTING", "DATA", "SIGNAL")


@dataclass
class Read:
    """The installations as they are: core/mep/graph's nodes and networks, and what is wrong with them."""
    nodes: dict = field(default_factory=dict)
    networks: list = field(default_factory=list)
    findings: list = field(default_factory=list)
    unread: list = field(default_factory=list)          # pipes and ducts with no ports (another program's): not joined


def _node(ifc, e):
    segment, fitting = e.is_a("IfcFlowSegment"), e.is_a("IfcFlowFitting")
    if segment or fitting:
        medium = _medium(e)
        if medium is None or fitting and ifc.kind_of(e.GlobalId) == "pipe_piece" \
                or segment and ifc.kind_of(e.GlobalId) in ("gutter", "downpipe"):       # (0.739: a cleanout stands on its pipe; 0.741: a
            #                                             gutter is no pipe: what is joined to it is its outlet)
            return None, []
        ports, system = _ports(e), ifc.system_of(e.GlobalId)
        radius = 0.0
        if segment:
            try:
                radius = float(min(ifc._size(e))) / 2.0
            except Exception:                           # noqa: BLE001 (another program's: no profile to read)
                radius = 0.0
        node = gr.Node(e.GlobalId, "segment" if segment else "fitting", medium, system, radius=radius)
    else:
        ports = [p for p in _ports(e) if not _is_cable(p)]
        if not ports:
            return None, []
        medium = "duct" if any((getattr(p, "PredefinedType", None) or "") == "DUCT" for p in ports) else "pipe"
        node = gr.Node(e.GlobalId, "equipment", medium, None)
    return node, ports


def graph(doc):
    """The project's Read, kept until the document changes."""
    kept = _KEPT.get(doc)
    if kept is not Kept.MISS:
        return kept
    ifc, out = doc.ifc, Read()
    held, places = {}, {}                               # guid -> its ports; port entity id -> (guid, index)
    for o in sorted(doc.objects.values(), key=lambda o: str(o.id)):     # (a file read again: the same order)
        if not getattr(o, "is_bim", False):
            continue
        e = ifc.by_guid(o.id)
        if e is None or not e.is_a("IfcDistributionElement"):
            continue
        node, ports = _node(ifc, e)
        if node is None:
            continue
        if not ports:
            out.unread.append(o.id)
            continue
        out.nodes[o.id], held[o.id] = node, ports
        for k, port in enumerate(ports):
            places[port.id()] = (o.id, k)
    for guid, ports in held.items():
        node = out.nodes[guid]
        what = (_fixture_kind(ifc, guid) or "") if node.kind == "equipment" else ""
        heats = what in HEATERS
        for port in ports:
            at = tuple(float(x) for x in ifc._placement_si(port)[:3, 3])
            other = ifc.connected(port)
            system = _port_system(ifc, port) if node.kind == "equipment" else node.system
            flow = {"SOURCE": "out", "SINK": "in"}.get(getattr(port, "FlowDirection", None) or "", "")
            if what == RAIN_TANK and flow == "in":          # (0.743: the water it has no room for goes on)
                flow = "fill"
            node.ports.append(gr.Port(                  # (what heats the water gives the hot, as in water_calc._gather)
                at, system, "out" if heats and system == "hot" else flow if node.kind == "equipment" else "",
                places.get(other.id()) if other is not None else None, _port_what(port)))
    out.networks, out.findings = gr.check(out.nodes, DRAINS, branches.NETWORKS)
    return _KEPT.put(doc, out)


# ---------------------------------------------------------------- the needs

DATA_OUTLETS = ("DATAOUTLET", "COMMUNICATIONSOUTLET", "TELEPHONEOUTLET", "AUDIOVISUALOUTLET")     # (0.733: on no circuit)


@dataclass
class Needs:
    rooms: dict = field(default_factory=dict)           # id -> nd.Room
    equipment: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    missing: list = field(default_factory=list)
    boards: int = 0


def _equipment(doc, o, e, read):
    """One piece of equipment as core/mep/needs sees it, or None (a pipe, a switch, a fire detector…)."""
    ifc, cls = doc.ifc, e.is_a()
    params = ifc._params(e)
    if params.get("Ponto") in electrical.FIRE:
        return None
    kind, power, electric = _fixture_kind(ifc, o.id) or "", 0.0, False
    if kind in REUSE:                                   # (0.743: the rainwater's, told with it: model/mep_reuse.py)
        return None
    if cls == "IfcSanitaryTerminal":
        kind = kind or SANITARY.get(getattr(e, "PredefinedType", None) or "", "")
        group = "sanitary"
    elif cls == "IfcOutlet":
        group = "data" if (getattr(e, "PredefinedType", None) or "") in DATA_OUTLETS else "outlet"
    elif cls in ("IfcCommunicationsAppliance", "IfcWasteTerminal") or params.get("Gas"):      # (0.733: joined to its cabinet,
        return None                                     # model/mep_telecom.py; 0.736: what the gas goes through; 0.741: the rain's: model/mep_rain.py)
    elif cls == "IfcLightFixture":
        group = "light"
    elif cls in ("IfcElectricAppliance", "IfcBurner"):
        group = "heater" if kind in HEATERS else "appliance"
        electric, power = cls == "IfcElectricAppliance", APPLIANCE_POWERS.get(kind, 0.0)
    elif kind in SUPPLY:                                # (0.730: a tank or a pump: the water goes through it)
        return nd.Equipment(o.id, o.name or cls, kind, "supply", None, o.storey, [], ifc.point_power(o.id), kind == PUMP,
                            kind == PUMP and ifc.circuit_of(o.id) is not None)
    elif cls == "IfcUnitaryEquipment":
        if ifc.fed_by_its_pair(o.id):                   # (0.734: an outdoor unit: the indoor one's circuit is its)
            return None
        group, electric, power = "equipment", True, ifc.point_power(o.id)
    elif o.id in read.nodes:
        group = "equipment"
    else:
        return None
    node = read.nodes.get(o.id)
    ports = [(p.system, bool(p.to) and not p.apart) for p in node.ports] if node is not None else []
    return nd.Equipment(o.id, o.name or cls, kind, group, None, o.storey, ports, float(power), electric,
                        electric and ifc.circuit_of(o.id) is not None)


def room_finder(doc, facts=None):
    """(storey, x, y) -> the room there (the smallest that holds the place), or None. (0.726: needs' own, for all)"""
    from shapely.geometry import Point, Polygon
    from shapely.prepared import prep
    from ..verify import reader
    plans = {}
    for guid, info in (facts or reader.read(doc)).infos.items():
        poly = Polygon(info["outline"], info["holes"])
        poly = poly if poly.is_valid else poly.buffer(0)
        plans.setdefault(info["storey"], []).append((poly.area, guid, prep(poly.buffer(0.02))))

    def at(storey, x, y):
        here = Point(float(x), float(y))
        holding = [(area, g) for area, g, plan in plans.get(storey, ()) if plan.contains(here)]
        return min(holding)[1] if holding else None
    return at


def needs(doc):
    """What the building asks of its installations: Needs."""
    from ..verify import reader
    from . import program_rules
    facts, read, out = reader.read(doc), graph(doc), Needs()
    uses = program_rules.room_uses(doc, facts)
    windows = {}
    for sides in facts.window_sides.values():
        for one, other in (sides, sides[::-1]):
            if one in facts.rooms and (other is None or getattr(facts.rooms.get(other), "external", False)):
                windows[one] = windows.get(one, 0) + 1
    room_at = room_finder(doc, facts)
    for guid, info in facts.infos.items():
        name = " ".join(x for x in (info.get("number") or "", info.get("name") or "") if x) or "?"
        out.rooms[guid] = nd.Room(guid, name, uses.get(guid, "outro"), info["storey"], float(info["area"]),
                                  bool(info.get("external")), windows.get(guid, 0))
    for o in doc.objects.values():
        if not getattr(o, "is_bim", False):
            continue
        e = doc.ifc.by_guid(o.id)
        if e is None or not e.is_a("IfcDistributionElement") or e.is_a("IfcFlowSegment") or e.is_a("IfcFlowFitting"):
            continue
        if e.is_a("IfcElectricDistributionBoard"):
            out.boards += 1
            continue
        found = _equipment(doc, o, e, read)
        if found is None:
            continue
        box = o.mesh.bounds() if getattr(o, "mesh", None) is not None else None
        if box is not None:
            middle = (np.asarray(box[0], float) + np.asarray(box[1], float)) / 2.0
            found.room = room_at(o.storey, middle[0], middle[1])
        out.equipment.append(found)
    rooms = list(out.rooms.values())
    out.rows = nd.rows(rooms, out.equipment)
    out.missing = nd.missing(rooms, out.equipment, out.rows)
    return out


# ---------------------------------------------------------------- the clashes

@dataclass
class Crossing:
    code: str
    level: str
    a: str                              # the installation
    b: str                              # what it goes into
    at: tuple
    key: str = ""


def _ways(doc, guid, nodes):
    """[(rise, run)] of a segment, or — a fitting — of the segments joined to it."""
    node = nodes.get(guid)
    if node is None:
        o = doc.get(guid)
        if o is not None and o.ifc_class == "IfcDistributionChamberElement":
            return [(1.0, 0.0)]                         # (0.731: it goes down through the floor it is in)
        try:
            a, b, _z = doc.ifc.segment_params(guid)     # (an electrical conduit: not in the graph)
        except Exception:                               # noqa: BLE001
            return []
        return [(float(b[2] - a[2]), math.dist(a[:2], b[:2]))]
    around = [node] if node.kind == "segment" else [nodes[p.to[0]] for p in node.ports if p.to and p.to[0] in nodes]
    return [(n.ports[1].at[2] - n.ports[0].at[2], math.dist(n.ports[0].at[:2], n.ports[1].at[:2]))
            for n in around if n.kind == "segment" and len(n.ports) == 2]


def _bearing(doc, guid):
    e = doc.ifc.by_guid(guid)
    common = ue.get_pset(e, "Pset_WallCommon") if e is not None else None
    return bool((common or {}).get("LoadBearing"))


def crossings(doc, walls=False):
    """([Crossing] — the serious first —, how many clashes the architect had approved and are left out)."""
    from . import clashes
    pairs = clashes.PAIRS if walls else clashes.DEFAULT_PAIRS
    nodes, approved, out = graph(doc).nodes, 0, []
    for c in clashes.find(doc, pairs):
        if (getattr(doc, "clash_status", None) or {}).get(c.key) == "approved":
            approved += 1
            continue
        service = c.pair == ("services", "services")
        other = doc.get(c.b)
        bearing = c.pair[1] == "walls" and _bearing(doc, c.b)
        code, level = cr.classify(other.ifc_class if other is not None else "", _ways(doc, c.a, nodes), bearing, service)
        out.append(Crossing(code, level, c.a, c.b, tuple(float(x) for x in c.point), c.key))
    return sorted(out, key=lambda x: cr.CODES.index(x.code)), approved
