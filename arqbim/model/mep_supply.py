"""(0.730) AutoMEP's tanks and pumps on a project (docs/ARQSYNTH_AUTOMEP.md §7-G): how much water is to be kept and in what
(core/mep/storage.py), what a pump is asked for and whether the one the architect gives the maker's curve of does it
(core/mep/pumping.py), where they stand (core/mep/supply.py) and what is still missing.

They are appliances of the program like any other (core/appliances.SUPPLY: IfcTank, IfcPump), put by hand or by `apply`;
their pipes are the networks' own (model/mep_water.py lays them, model/water_calc.py works them out). What the program put
is marked (ArqSynth_Parametros.AutoMEPAgua) and may be put again; what the architect put, moved or locked stays."""

import json
import math
from dataclasses import dataclass, field

import numpy as np
from shapely.geometry import MultiPoint, Point, Polygon
from shapely.ops import unary_union

from ..core import water_supply as ws
from ..core.appliances import PUMP, SUPPLY, TANK, PUMP_FIRST, ports as ports_of, size as size_of, tank_shape
from ..core.mep import plumbing as pl
from ..core.mep import pumping as pu
from ..core.mep import routes as rt
from ..core.mep import storage as so
from ..core.mep import supply as sy
from ..core.mep import entries
from ..core.mep import zones as zn
from ..i18n import lang, t
from ..ifc.sanitary import fixture_frame
from . import mep
from . import water_calc as wc
from .kept import Kept

STAMP = "AutoMEPAgua"               # a tank's / pump's: that the program put it: {"role", "at": [x, y, z], "angle"}
MOVED = 0.02                        # m: farther than this from where it was put, it was moved by hand
LOWER = ("outside", "buried", "inside")         # where the lower tank may be
ROOMS = ("tecnica", "garagem", "arrumos", "lavandaria")         # the rooms it may go in, the best first
ROLES = {"low": TANK, "pump": PUMP, "high": TANK, "high_pump": PUMP}
CLEAR = 0.05                        # m: a pipe's axis from what stands in its way
FLAT = 0.02                         # m: a slab whose top is this level is flat
OVER = 2.0                          # m over the ground or a roof: what stands there is in the way
NOT_THERE = ("IfcSpace", "IfcSite", "IfcOpeningElement", "IfcSlab", "IfcRoof", "IfcCovering", "IfcAnnotation", "IfcGrid",
             "IfcGeographicElement", "IfcVirtualElement", "IfcPipeSegment", "IfcPipeFitting", "IfcDuctSegment",
             "IfcDuctFitting", "IfcCableCarrierSegment", "IfcCableCarrierFitting", "IfcFooting", "IfcReinforcingBar",
             "IfcDoor", "IfcWindow")
_KEPT = Kept()


def is_supply(doc, guid):
    return wc._fixture_kind(doc.ifc, guid) in SUPPLY


def feeding(doc):
    """The pipes and fittings that only bring water to a tank or a pump: no fixture is joined to them."""
    nodes, out = mep.graph(doc), set()
    for net in nodes.networks:
        ends = [(g, nodes.nodes[g].ports[k].flow) for g, k, _m in net.equipment]
        theirs = [is_supply(doc, g) for g, _flow in ends]
        if ends and all(theirs) and any(flow == "in" for _g, flow in ends):
            out.update(net.members)
    return out


# ---------------------------------------------------------------- what the networks' layout asks (mep_water.read)

def _corners(polygon):
    return np.asarray(polygon.exterior.coords[:-1], float)[:, :2]


def _standing(doc, low, high, skip=()):
    """[polygon] of what stands between two heights: in plan, as it is seen from over it."""
    from .mep_electric import _bounds, _hull
    out = []
    for o in doc.objects.values():
        if not getattr(o, "is_bim", False) or o.ifc_class in NOT_THERE or o.id in skip or _bounds(o) is None:
            continue
        lo, hi = _bounds(o)
        if lo[2] < high and hi[2] > low:
            hull = _hull(o)
            if hull is not None and hull.geom_type == "Polygon" and not hull.is_empty:
                out.append(hull)
    return out


def _stations(doc, there, removed):
    """[sy.Station] of the project, each where it is."""
    ifc, out, index = doc.ifc, [], {v.key: k for k, v in enumerate(there.levels)}
    for guid, node in mep.graph(doc).nodes.items():
        kind = wc._fixture_kind(ifc, guid) if node.kind == "equipment" else None
        if kind not in SUPPLY:
            continue
        p = ifc.appliance_params(guid)
        m, (w, d, _h) = fixture_frame(p["back"], p["angle"]), size_of(kind, p["supply"])
        ports = {port.flow: port for port in node.ports if port.system == "cold"}
        if "in" not in ports or "out" not in ports:
            continue
        ring = [tuple(map(float, (m[:3, 3] + m[:3, 0] * x + m[:3, 1] * y)[:2])) for x, y in (
            (-w / 2, 0.0), (w / 2, 0.0), (w / 2, d), (-w / 2, d))]
        base, middle = float(p["back"][2]), Point(np.mean(ring, axis=0))
        storey = index.get(ifc.storey_of(guid))
        if storey is None:
            storey = max((k for k, v in enumerate(there.levels) if v.z <= base + 0.3), default=0)
        holding = [(poly.area, r.id) for r in there.rooms if r.storey == storey
                   for poly in (Polygon(r.outline),) if poly.contains(middle) and base < there.levels[storey].z + 1.0]
        room = min(holding)[1] if holding else None
        raised = room is None and base > there.levels[0].z + sy.RAISED
        if raised:                                      # (the storey under it)
            storey = max((k for k, v in enumerate(there.levels) if v.z < base - 1.0), default=0)

        def free(port):
            return port.to is None or port.to[0] in removed
        out.append(sy.Station(guid, kind == TANK, tuple(ports["in"].at), tuple(ports["out"].at),
                              tuple(float(v) for v in -m[:2, 1]), base, storey if raised or room else 0, raised, room, ring,
                              free(ports["in"]), free(ports["out"])))
    return out


def chain(doc, there, storeys, removed):
    """The sy.Chain of the project — what its networks' layout goes by —, or None: no tank, no pump. there: mep_water.Read;
    storeys: autostructure's."""
    from . import mep_water as mw
    stations = _stations(doc, there, removed)
    if not stations:
        return None
    ids, angle = {s.id for s in stations}, there.angle
    rings = {s.id: np.asarray(Polygon(s.ring).buffer(CLEAR, join_style=2).minimum_rotated_rectangle.exterior.coords[:-1])
             for s in stations}

    def walls(k):
        return [_corners(mw._strip(w, 0.0, math.dist(w.a, w.b), w.thickness / 2 + CLEAR)) for w in storeys[k].walls]

    def about(low, high):
        return [_corners(p.buffer(CLEAR, join_style=2).minimum_rotated_rectangle) for p in _standing(doc, low, high, ids)]
    floor = there.levels[0].z
    out = sy.Chain(stations, floor=floor, gates={
        "footprint": there.footprint, "rooms": [(r.id, mw._polygon(r.outline), r.use) for r in there.rooms if r.storey == 0],
        "openings": there.doorways, "closed": there.closed}, barred=zn.shut(there.tech, "water", floor, floor + entries.HEIGHT + 0.1))
    outside = [c for c in about(floor + 0.05, floor + OVER)
               if not there.footprint.buffer(0.05).contains(Point(c.mean(axis=0)))]
    out.ground = zn.priced(rt.Storey(walls(0) + outside + [rings[s.id] for s in stations if not s.raised], [], angle, []),
                           there.tech, "water", floor - zn.GROUND_DOWN, floor + 1.0)        # (0.746: the technical zones)
    for k in {s.storey for s in stations if s.room is not None}:
        level = there.levels[k]
        out.inside[k] = zn.priced(rt.Storey(walls(k) + [rings[s.id] for s in stations if s.room is not None and s.storey == k], [], angle, []),
                                  there.tech, "water", level.z + 0.05, level.z + level.height - 0.20)
    raised = [s for s in stations if s.raised]
    if raised:
        base = min(s.base for s in raised)
        out.roof = rt.Storey(about(base + 0.10, base + OVER) + [rings[s.id] for s in raised], [], angle, [])
    return out


# ---------------------------------------------------------------- what there is

@dataclass
class Tank:
    guid: str
    name: str
    shape: so.Shape
    litres: float
    raised: bool = False
    room: str = None
    storey: str = None
    fill: float = 0.0                   # l/s: the flow it is filled with
    filled: bool = False                # something brings it water
    gives: bool = False                 # …and something takes it
    level: float = None                 # kPa its lowest water leaves its outlet with
    codes: list = field(default_factory=list)


@dataclass
class Pump:
    guid: str
    name: str
    data: dict
    start: object = None                # water_calc.Start of the network it feeds; None: nothing leaves it
    asked: object = None                # pu.Asked; None: not known yet
    duty: object = None                 # pu.Duty of its curve there
    fed: bool = False                   # water comes to it
    wired: bool = False                 # it is in a circuit
    codes: list = field(default_factory=list)

    @property
    def spec(self):
        """There is only what it is asked for: no curve to choose it by."""
        return self.duty is None


@dataclass
class Report:
    tanks: list = field(default_factory=list)
    pumps: list = field(default_factory=list)
    people: int = 0
    days: float = 0.0                   # wanted
    daily: float = 0.0                  # l a day, of all
    said: bool = False                  # …with the litres a person the architect said
    wanted: float = 0.0                 # l to be kept
    kept: float = 0.0                   # l there are
    lasts: float = None                 # days they last
    codes: list = field(default_factory=list)           # of them all


def _place_of(doc, guid, p, ground):
    from ..verify import reader
    room, base = None, float(p["back"][2])
    o = doc.get(guid)
    level = next((float(z) for g, _n, z in doc.ifc.storeys() if g == o.storey), ground)
    m, (_w, d, _h) = fixture_frame(p["back"], p["angle"]), size_of(p["kind"], p["supply"])
    at = Point((m[:3, 3] + m[:3, 1] * d / 2)[:2])
    for g, info in reader.read(doc).infos.items():
        if info["storey"] == o.storey and base < level + 1.0 and not info.get("external") and Polygon(info["outline"]).contains(at):
            room = g
    return room, room is None and base > ground + sy.RAISED


def report(doc):
    """The project's tanks and pumps as they are: Report."""
    kept = _KEPT.get(doc)
    if kept is not Kept.MISS:
        return kept
    ifc, place = doc.ifc, mep.settings(doc)
    out = Report(people=place["occupants"], days=place["days"], said=bool(place["litres"]))
    found = [(o, ifc.appliance_params(o.id)) for o in doc.objects.values() if getattr(o, "is_bim", False)
             and o.ifc_class in ("IfcTank", "IfcPump") and is_supply(doc, o.id)]
    if out.people:
        out.daily = so.daily(out.people, place["litres"])
        if out.days:
            out.wanted = so.volume(out.people, out.days, place["litres"], place["reserve"], place["growth"])
    if not found:
        return _KEPT.put(doc, out)
    nets, supply = wc.networks(doc), mep.pressure_of(doc)
    begins = wc.starts(doc, supply)
    fed = {g: s for net in nets if not net["why"] for g, s in net["stations"].items()}
    leaves = {net["source"]: n for n, net in enumerate(nets) if net["system"] == "cold" and net["source"]}
    ground = _ground(doc)
    for o, p in sorted(found, key=lambda f: f[0].name or ""):
        if p["kind"] == TANK:
            out.tanks.append(_tank(doc, o, p, fed.get(o.id), begins.get(leaves.get(o.id)), ground))
        else:
            out.pumps.append(_pump(doc, o, p, o.id in fed, begins.get(leaves.get(o.id))))
    out.kept = sum(one.litres for one in out.tanks)
    if out.people and out.tanks:
        out.lasts = so.days_of(out.kept, out.people, place["litres"], place["reserve"])
        if out.wanted and out.kept < out.wanted - 1.0:
            out.codes.append("little")
    if out.tanks and not out.people:
        out.codes.append("people")
    if out.tanks and not out.days:
        out.codes.append("days")
    return _KEPT.put(doc, out)


def _ground(doc):
    """z of the lowest storey with walls."""
    with_walls = {o.storey for o in doc.objects.values() if getattr(o, "is_bim", False) and o.ifc_class.startswith("IfcWall")}
    return min((float(z) for g, _n, z in doc.ifc.storeys() if g in with_walls), default=0.0)


def _tank(doc, o, p, fed, start, ground):
    shape = tank_shape(p["supply"])
    room, raised = _place_of(doc, o.id, p, ground)
    out = Tank(o.id, o.name or "", shape, shape.litres, raised, room, o.storey, filled=fed is not None, gives=start is not None)
    if fed is not None:
        out.fill = fed["flow"]
    else:
        out.codes.append("not_filled")
    if start is None:
        out.codes.append("not_used")
    else:
        out.level = start.kpa
    if raised or room is not None:
        out.codes.append("structure")
    return out


def _pump(doc, o, p, fed, start):
    out = Pump(o.id, o.name or "", p["supply"], start, None, None, fed, doc.ifc.circuit_of(o.id) is not None)
    if not fed:
        out.codes.append("not_filled")
    if start is None:
        out.codes.append("not_used")
    elif start.flow > 0:
        if start.inlet is not None:
            head = pu.head_between(start.needed, start.inlet, start.over)
            out.asked = pu.Asked(start.flow, head, head - start.lost, start.inlet)
            if head <= 0:
                out.codes.append("no_need")
        elif fed:
            out.codes.append("no_pressure")
        if start.points and out.asked is not None:
            out.duty = pu.duty(start.points, out.asked, ws.P_MAX)
            out.codes += out.duty.codes
    if not start or not start.points:
        out.codes.append("no_curve")
    if not out.wired:
        out.codes.append("no_circuit")
    if out.data["units"] < 2:
        out.codes.append("one")
    return out


# ---------------------------------------------------------------- the ways there are, before any is made

@dataclass
class Option:
    """A scheme, by what is certain before there are pipes: heights, volumes. The losses are not in it."""
    scheme: str
    tanks: list = field(default_factory=list)           # [(role, so.Shape)]
    flow: float = 0.0                   # l/s asked of its pump
    outlet: float = None                # kPa a pump on the ground has to leave with at the very least
    adds: float = None                  # kPa a pump beside the raised tank has to add at the very least
    gives: float = None                 # kPa the raised tank gives at the highest connection at the very most
    fill: float = None                  # kPa the mains need at the ground's level for the water to get into the raised tank
    codes: list = field(default_factory=list)           # why it would not do here


def highest(doc):
    """(z of the highest connection water has to get to, l/s of them all); (None, 0): there are none."""
    from ..core.appliances import HEATERS
    top, flow = None, 0.0
    for guid, node in mep.graph(doc).nodes.items():
        if node.kind != "equipment" or is_supply(doc, guid):
            continue
        for port in node.ports:
            if port.system in ("cold", "hot") and port.flow != "out":
                kind = wc._fixture_kind(doc.ifc, guid)
                flow += 0.0 if kind in HEATERS else ws.flow_of(kind)
                top = float(port.at[2]) if top is None else max(top, float(port.at[2]))
    return top, ws.design_flow(flow)


def split(place, scheme):
    """{role: litres} of a scheme's tanks for the place's data."""
    roles = [r for r in sy.SCHEMES[scheme] if ROLES[r] == TANK]
    if not roles or not place["occupants"] or not place["days"]:
        return {}
    total = so.volume(place["occupants"], place["days"], place["litres"], place["reserve"], place["growth"])
    if len(roles) == 1:
        return {roles[0]: max(total, so.LEAST)}
    low, high = so.split(total, so.daily(place["occupants"], place["litres"]), place["reserve"])
    return {"low": low, "high": high}


def options(doc, place, where="outside"):
    """[Option] of every scheme for this place's data: what each would keep and weigh, and the least its pump would have
    to give, or the most its height gives."""
    top, flow = highest(doc)
    ground, roof, pressure = _ground(doc), flat_roof(doc), mep.pressure_of(doc)
    pump_z = next(p[2] for name, p, _s in ports_of(PUMP) if name == "outlet")
    out = []
    for scheme, roles in sy.SCHEMES.items():
        one = Option(scheme, flow=flow)
        for role, litres in split(place, scheme).items():
            one.tanks.append((role, so.shape(litres, where if role == "low" else "roof")))
            if litres > so.MOST:
                one.codes.append("too_much")
        if "high" in roles and roof is None:
            one.codes.append("no_roof")
        elif "high" in roles:
            high = next((s for r, s in one.tanks if r == "high"), None) or so.shape(so.LEAST, "roof")
            climb = roof[1] + so.ports(high)[0][1][2] - ground
            if top is not None:
                one.gives = pu.G * (roof[1] + high.low - top)
                if one.gives < ws.P_MIN and scheme != "roof_pump":
                    one.codes.append("low")
                elif scheme == "roof_pump":
                    one.adds = max(ws.P_MIN - one.gives, 0.0)
            if scheme == "both":                        # (its pump only has to get the water up there)
                one.outlet, one.flow = ws.P_MIN + pu.G * (climb - pump_z), so.fill_flow(high.litres, so.LIFT_HOURS)
            else:
                one.fill = pu.G * climb
                if place["water"] == "own":
                    one.codes.append("own_fill")
                elif pressure is not None and pressure < one.fill:
                    one.codes.append("fill_short")
        elif top is not None:
            one.outlet = ws.P_MIN + pu.G * (top - ground - pump_z)
        if scheme == "pump" and place["water"] in ("intermittent", "own"):
            one.codes.append("no_store")
        out.append(one)
    return out


def suggest(doc, place):
    """(the scheme that answers what was said of the place, or "none": it needs none, "unknown": not enough was said; what
    it goes by). Only on facts: the cuts, and the pressure there is against the one the networks need."""
    if place["water"] in ("intermittent", "own"):
        return "ground", {}
    pressure = mep.pressure_of(doc)
    need = wc.needed_supply(doc)[0]
    if place["water"] != "continuous" or pressure is None or need is None:
        return "unknown", {}
    return ("none" if need <= pressure else "pump"), {"kpa": pressure, "need": need}


def flat_roof(doc):
    """(the plan of the flat slab over the last storey, z of its top), or None: there is none, or it slopes."""
    from .mep_electric import _bounds, _hull
    ground = [o for o in doc.objects.values() if getattr(o, "is_bim", False) and o.ifc_class.startswith("IfcWall")
              and _bounds(o) is not None]
    if not ground:
        return None
    top = max(float(_bounds(o)[1][2]) for o in ground)
    flat, sloped = {}, []
    for o in doc.objects.values():
        if not getattr(o, "is_bim", False) or o.ifc_class not in ("IfcSlab", "IfcRoof") or _bounds(o) is None:
            continue
        lo, hi = _bounds(o)
        if hi[2] < top - 1.2 or _hull(o) is None or _hull(o).geom_type != "Polygon":
            continue
        z = _heights(o)
        if z is not None and np.all((np.abs(z - hi[2]) < FLAT) | (np.abs(z - lo[2]) < FLAT)) and hi[2] - lo[2] < 1.0:
            flat.setdefault(round(float(hi[2]), 2), []).append(_plan(doc, o))
        else:
            sloped.append(_hull(o))
    if not flat:
        return None
    z = max(flat, key=lambda k: (round(unary_union(flat[k]).area, 3), k))
    area = unary_union(flat[z])
    if sloped:
        area = area.difference(unary_union(sloped))
    area = max(getattr(area, "geoms", [area]), key=lambda g: g.area)
    return (area, z) if area.geom_type == "Polygon" and not area.is_empty else None


def _plan(doc, o):
    """A slab's own outline — an L is not its hull —, or its hull when it cannot be read."""
    from .mep_electric import _hull
    try:
        info = doc.ifc.slab_outline(o.id)
        poly = Polygon(info["outline"], info.get("holes") or ()) if info else None
    except Exception:                                   # noqa: BLE001 (another program's)
        poly = None
    if poly is not None and not poly.is_valid:
        poly = poly.buffer(0)
    return poly if poly is not None and poly.geom_type == "Polygon" and not poly.is_empty else _hull(o)


def _heights(o):
    points = getattr(getattr(o, "mesh", None), "verts", None)
    return np.asarray(points, float)[:, 2] if points is not None and len(points) else None


# ---------------------------------------------------------------- putting them

class Refused(Exception):
    """args[0]: a code of texts.STRINGS «mep.supply.err.…»; args[1]: its words' values."""


@dataclass
class One:
    role: str
    data: dict
    back: tuple = None                  # (x, y, z)
    angle: float = 0.0
    storey: str = None
    guid: str = None                    # the one there is, kept or changed
    stays: str = ""                     # "own" | "by_hand" | "locked": where it is, and as the architect has it


@dataclass
class Plan:
    scheme: str
    values: dict = field(default_factory=dict)          # the place's data to be kept
    place: dict = field(default_factory=dict)           # …with what there was
    ones: list = field(default_factory=list)            # [One]
    remove: list = field(default_factory=list)          # GlobalIds of what the program put and is no longer wanted
    room: str = ""
    idle: bool = False


def _stamp(ifc, guid):
    raw = ifc._params(ifc.by_guid(guid)).get(STAMP)
    try:
        found = json.loads(raw) if raw else None
    except (TypeError, ValueError):
        return None
    return found if isinstance(found, dict) and found.get("role") in ROLES else None


def there_is(doc):
    """{role: (guid, "made" | "by_hand" | "locked" | "own")} of the tanks and pumps there are: the architect's first."""
    from .mep_water import LOCK
    ifc, ground, out = doc.ifc, _ground(doc), {}
    order = ("locked", "own", "by_hand", "made")
    for o in sorted(doc.objects.values(), key=lambda o: str(o.id)):
        if not getattr(o, "is_bim", False) or o.ifc_class not in ("IfcTank", "IfcPump") or not is_supply(doc, o.id):
            continue
        p, stamp = ifc.appliance_params(o.id), _stamp(ifc, o.id)
        raised = _place_of(doc, o.id, p, ground)[1]
        role = ("high" if raised else "low") if p["kind"] == TANK else ("high_pump" if raised else "pump")
        if ifc._params(ifc.by_guid(o.id)).get(LOCK):
            state = "locked"
        elif stamp is None:
            state = "own"
        elif math.dist(stamp["at"], p["back"]) > MOVED or abs((stamp["angle"] - p["angle"] + 180.0) % 360.0 - 180.0) > 0.5:
            state = "by_hand"
        else:
            state, role = "made", stamp["role"]
        if role not in out or order.index(state) < order.index(out[role][1]):
            out[role] = (o.id, state)
    return out


def _item(role, data):
    kind = ROLES[role]
    w, d, h = size_of(kind, data)
    at = {name: p[0] for name, p, _s in ports_of(kind, data)}
    deep = -tank_shape(data).bottom if kind == TANK else 0.0
    return sy.Item(role, w, d, h, at["cold"], at["outlet"], max(deep, 0.0))


def _towards(there):
    """Where the water is wanted: the ends of the lowest wet rooms' own pipes."""
    wet = [(r, [f for f in r.fixtures if "cold" in (f.asks or f.systems)]) for r in there.rooms]
    wet = [(r, fixtures) for r, fixtures in wet if fixtures]
    lowest, out = min((r.storey for r, _f in wet), default=0), []
    for room, fixtures in wet:
        if room.storey == lowest:
            line, _corners_ = pl.main_line(room.outline, fixtures, pl.COLD_IN)
            out += [line[0], line[-1]] if line is not None else []
    if not out and there.footprint is not None and not there.footprint.is_empty:
        out = [tuple(there.footprint.centroid.coords[0])]
    return out


def _spot_ground(doc, there, items, place, where, skip):
    """[sy.Spot] of the lower ones, and the name of the room they are in."""
    sides = [place["water_side"]] if place["water_side"] else []
    floor = there.levels[0].z
    rooms = [(r.id, Polygon(r.outline), r.use) for r in there.rooms if r.storey == 0]
    if where == "inside":
        ways = sides + [s for s in ("down", "up", "left", "right") if s not in sides]
        order = {use: k for k, use in enumerate(ROOMS)}
        fit = sorted((r for r in rooms if r[2] in order), key=lambda r: (order[r[2]], -r[1].area, r[0]))
        if not fit:
            raise Refused("no_room", {})
        solid = _standing(doc, floor + 0.05, floor + OVER, skip)
        inner = [p for p in solid if any(poly.buffer(-0.05).contains(p.centroid) for _i, poly, _u in fit)]
        inner += zn.no_gear(there.tech, "water", floor + 0.05, floor + OVER)
        found = sy.place_inside(items, [(i, poly) for i, poly, _u in fit], there.levels[0].height - 0.25, there.angle, ways,
                                there.footprint, there.doorways, inner + list(there.closed))
        if found is None:
            raise Refused("room_small", {"w": _row_width(items), "d": max(i.d for i in items) + sy.GAP + sy.FRONT})
        return found[0], next(r.name for r in there.rooms if r.id == found[1])
    if not sides:
        raise Refused("side", {})
    lot = None
    try:
        info = doc.ifc.lot()
        lot = Polygon(info["outline"]) if info else None
    except Exception:                                   # noqa: BLE001 (no lot that can be read)
        lot = None
    around = [p for p in _standing(doc, floor + 0.05, floor + OVER, skip)
              if not there.footprint.buffer(0.05).contains(p.centroid)] + zn.no_gear(there.tech, "water", floor + 0.05, floor + OVER)
    found = sy.place_ground(items, sides, there.angle, _towards(there), there.footprint, rooms, there.doorways, there.closed,
                            around, lot if lot is not None and lot.is_valid else None)
    if found is None:
        raise Refused("no_wall", {"side": place["water_side"], "w": _row_width(items), "lot": lot is not None})
    return found, ""


def _row_width(items):
    return sum(i.w for i in items) + sy.BETWEEN * (len(items) - 1) + sy.ASIDE


def _spot_roof(doc, there, items, skip):
    roof = flat_roof(doc)
    if roof is None:
        raise Refused("no_roof", {})
    area, z = roof
    top = len(there.levels) - 1
    level = there.levels[top]
    drops, corners = [], []             # (sorted: the same building, the same place, whatever its elements' GlobalIds)
    for room in there.rooms:
        if room.storey != top:
            continue
        fixtures = [f for f in room.fixtures if "cold" in (f.asks or f.systems)]
        line, _c = pl.main_line(room.outline, fixtures, pl.COLD_IN) if fixtures else (None, None)
        if line is not None:
            drops += [line[0], line[-1]]
        if room.use not in pl.LIVING:
            corners += [tuple(map(float, s)) for s, _corner in pl._corner_spots(room.outline)]
    stacks = {s.at for s in pl.stacks(there.rooms, there.levels, every=True)[0]}
    good = [p for p in sorted(set(drops)) + sorted(set(corners)) if not pl._blocked(p, level) and all(math.dist(p, s) > sy.BESIDE for s in stacks)]
    # (what bears the roof: the walls under it — the bearing ones when some are told apart —, the beams, the columns)
    bearing = [p for p, kind in level.zones if kind == "bearing"]
    supports = (bearing or [p for p, kind in level.zones if kind == "partition"]) + [p for p, kind in level.zones if kind == "beam"]
    around = _standing(doc, z + 0.05, z + OVER, skip) + zn.no_gear(there.tech, "water", z + 0.05, z + OVER) + [Polygon(rt.square(s, 0.15, there.angle)) for s in stacks]
    found = sy.place_roof(items, good, area, around, supports, there.angle)
    if found is None:
        raise Refused("roof_small", {"w": _row_width(items), "d": max(i.d for i in items)})
    return found, z


def plan(doc, scheme, values=None, where="outside", units=0):
    """What putting a scheme's tanks and pump would do: Plan. scheme "none": what the program put goes. values: the
    place's data to be kept with it; units: pumps in one (0: as it is). Raises Refused."""
    from . import mep_water as mw
    now = mep.settings(doc)
    place = mep.cx.clean(dict(now, **(values or {})))
    out = Plan(scheme, {k: v for k, v in place.items() if v != now[k]}, place)
    have = there_is(doc)
    roles = sy.SCHEMES.get(scheme, ())
    out.remove = [g for role, (g, state) in have.items() if state == "made" and role not in roles]
    if not roles:
        out.idle = not out.remove and not out.values
        return out
    litres = split(place, scheme)
    if not litres and any(ROLES[r] == TANK for r in roles):
        raise Refused("volume", {"what": [k for k in ("occupants", "days") if not place[k]]})
    if any(v > so.MOST for v in litres.values()):
        raise Refused("too_much", {"litres": max(litres.values())})
    there = mw.read(doc, "all")
    if not there.levels:
        raise Refused("no_building", {})
    for role in roles:
        guid, state = have.get(role, (None, ""))
        data = doc.ifc.supply_data(guid) if guid else dict(PUMP_FIRST) if ROLES[role] == PUMP else {}
        if ROLES[role] == TANK and state in ("", "made", "by_hand"):
            kept = where if role == "low" and state != "by_hand" else "roof" if role == "high" else data["place"]
            data = {"litres": round(litres[role]), "place": kept, "cells": so.cells_for(litres[role])}
        elif ROLES[role] == PUMP and units and state in ("", "made", "by_hand"):
            data = dict(data, units=int(units))
        out.ones.append(One(role, data, guid=guid, stays=state if state in ("own", "by_hand", "locked") else ""))
    new = [one for one in out.ones if not one.stays]
    skip = {one.guid for one in new if one.guid} | set(out.remove)
    storeys = sorted(doc.ifc.storeys(), key=lambda s: s[2])
    for raised in (False, True):
        mine = [one for one in new if (one.role in ("high", "high_pump")) == raised]
        if not mine:
            continue
        items = [_item(one.role, one.data) for one in mine]
        if raised:
            spots, z = _spot_roof(doc, there, items, skip)
        else:
            (spots, out.room), z = _spot_ground(doc, there, items, place, where, skip), there.levels[0].z
        for one, spot in zip(mine, spots):
            one.back, one.angle = (*spot.back, z), spot.angle % 360.0
            one.storey = max((s for s in storeys if s[2] <= z + 0.05), key=lambda s: s[2], default=storeys[0])[0]
    out.idle = not out.values and not out.remove and all(_same(doc, one) for one in out.ones)
    return out


def _same(doc, one):
    if one.guid is None:
        return False
    if one.stays in ("own", "locked"):
        return True
    now = doc.ifc.appliance_params(one.guid)
    if any(now["supply"].get(k) != v for k, v in one.data.items()):
        return False
    return bool(one.stays) or math.dist(now["back"], one.back) < 1e-3 and \
        abs((now["angle"] - one.angle + 180.0) % 360.0 - 180.0) < 0.01


def names(kind):
    return t("appliance." + kind)


def on_structure(one):
    """Whether one of a Plan stands on the building."""
    return one.role in ("high", "high_pump") or one.data.get("place") == "inside"


def apply(doc, found, label):
    """A Plan made: one undo step, none when it changes nothing. Returns ([GlobalIds put or changed], [taken away])."""
    from .document import IfcCommand
    if found.idle:
        return [], []
    done, language, cmd = [], lang(), IfcCommand(label, None, changed=[], plan=False)

    def action(ifc):
        building = mep._building(ifc)
        if found.values and building is not None:
            ifc._set_params(building, {mep.STAMP: json.dumps(found.place, sort_keys=True, ensure_ascii=False)})
        if found.remove:
            ifc.remove(list(found.remove))
        for one in found.ones:
            if one.stays in ("own", "locked"):
                continue
            if one.stays or one.guid:
                if one.stays:                           # (moved by hand: what it holds changes, not where it is)
                    ifc.set_supply(one.guid, one.data)
                else:
                    ifc.set_supply(one.guid, one.data, one.back, one.angle)
                    if ifc.storey_of(one.guid) != one.storey:
                        ifc.move_to_storey(one.guid, one.storey)
                cmd.changed.append(one.guid)
                guid = one.guid
            else:
                kind = ROLES[one.role]
                n = sum(1 for e in ifc.file.by_type("IfcTank" if kind == TANK else "IfcPump") if ifc._params(e).get("Aparelho") == kind)
                guid = one.guid = ifc.add_appliance(np.array(one.back), one.angle, kind, "{} {}".format(names(kind), n + 1),
                                                    language, storey=one.storey, data=one.data).GlobalId
            done.append(guid)
            if not one.stays:
                ifc._set_params(ifc.by_guid(guid), {STAMP: json.dumps({
                    "role": one.role, "at": [round(float(v), 4) for v in one.back], "angle": round(float(one.angle), 3)}, sort_keys=True)})
    cmd.action = action
    doc.execute(cmd)
    return done, list(found.remove)


def set_data(doc, guid, values, label):
    """A tank or a pump given other data: one undo step, none when it is as it was. Whether it changed. When what it
    measures changes, its pipes stay where they were: «Atualizar» takes them to it."""
    from .document import IfcCommand
    now = doc.ifc.supply_data(guid)
    values = {k: v for k, v in values.items() if k in now and now[k] != v}
    if not values:
        return False
    cmd = IfcCommand(label, None, changed=[guid], plan=False)
    cmd.action = lambda ifc: ifc.set_supply(guid, values)
    doc.execute(cmd)
    return True


# ---------------------------------------------------------------- what they weigh (model/autostructure.py)

def loads(doc):
    """[(guid, name, litres, kN of water full, kN/m² under it, "ground" | "inside" | "roof")] of the tanks: what whoever works out
    the structure has to know. Its own weight, and a pump's, are their makers' to say."""
    out = []
    for one in report(doc).tanks:
        s = one.shape
        out.append((one.guid, one.name, one.litres, s.weight, s.load, "roof" if one.raised else "inside" if one.room else "ground"))
    return out


def outline(doc, guid):
    """A tank's or a pump's place in plan (shapely), to be drawn or compared."""
    p = doc.ifc.appliance_params(guid)
    w, d, _h = size_of(p["kind"], p["supply"])
    m = fixture_frame(p["back"], p["angle"])
    return MultiPoint([tuple((m[:3, 3] + m[:3, 0] * x + m[:3, 1] * y)[:2]) for x, y in (
        (-w / 2, 0.0), (w / 2, 0.0), (w / 2, d), (-w / 2, d))]).convex_hull


def way_words(doc, found):
    """«rua → Reservatório 1 → Bomba 1 → casa»: the way the water takes in a layout's chain."""
    order, _extra = sy.in_order(found.stations)
    return " → ".join([t("mep.supply.street"), *((getattr(doc.get(s.id), "name", "") or s.id) for s in order), t("mep.supply.house")])
