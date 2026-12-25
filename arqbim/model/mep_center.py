"""(0.726) AutoMEP's center on a project (docs/ARQSYNTH_AUTOMEP.md §7-D; the request's §53): everything the installations
are, read once — the networks and circuits, what is joined and what is not, the lengths, the clashes, what is still to be
checked — for the «Centro MEP» panel (ui/mep_center.py) and for `doc.mep.overview`.

It works nothing out of its own: the joints are model/mep.py's, the pipes' numbers and states model/mep_size.py's, the
circuits' model/mep_electric.py's, the clashes model/clashes.py's. `rows` lists it — by network, or by discipline, system,
storey, room, circuit, diameter, material or state — and `picture` draws one of its results over the model: only when it
was worked out, else it says what is missing."""

import math
from dataclasses import dataclass, field

import ifcopenshell.util.element as ue

from ..core import drainage as dr
from ..core import water_supply as ws
from ..core.mep import crossings as cr
from ..core.mep import graph as gr
from ..core.mep import rain_out as ro
from ..core.mep import states as st
from ..i18n import t
from ..ifc.systems import SYSTEMS
from . import drain_calc, mep, water_calc
from . import mep_electric as me
from . import mep_gas as mg
from . import mep_rain as mr
from . import mep_hvac as mh
from . import mep_pieces as mp
from . import mep_reuse as mu
from . import mep_solar as mo
from . import mep_size as ms
from . import mep_telecom as mt
from .commands import command
from .graphic_rules import PALETTE
from .mep_commands import _missing, _n, _rank, _system
from .mep_electric_commands import FAULTS, NOT_CHECKED, _circuit_words
from .mep_size_commands import _net_lines

BY = ("nets", "discipline", "system", "storey", "room", "circuit", "size", "material", "state")
PICTURES = ("none", "state", "joined", "loose", "flow", "flows", "pressure", "slope", "drop", "loads", "clashes")
DISCIPLINES = ("water", "drains", "rain", "gas", "air", "power", "lighting", "data", "solar")
DISCIPLINE = {"cold": "water", "hot": "water", "sewage": "drains", "waste": "drains", "rain": "rain", "reuse": "rain", "gas": "gas",
              "power": "power", "lighting": "lighting", "data": "data", "solar": "solar", "condensate": "air", "air": "air"}
LIGHTING = ("light", "emergency_light", "switch", "switch_two_way")
LOOSE, JOINED = "loose", "joined"
STATES = (LOOSE,) + st.CALC + (JOINED,)
GOOD, WARN, BAD, PLAIN = "#2e9e5b", "#e08a00", "#d23c3c", "#8a8a8a"
STATE_COLOURS = {LOOSE: BAD, st.NONE: PLAIN, st.TO_SIZE: WARN, st.PROBLEMS: BAD, st.PENDING: "#d9b81f", st.SIZED: GOOD,
                 JOINED: GOOD}
LEVEL_COLOURS = {gr.ERROR: BAD, gr.WARNING: WARN, gr.NOTE: "#d9b81f"}
COLOURS = tuple(c for c in PALETTE if c not in ("#e15759", "#ff9da7"))      # (its reds left to what waits to be joined)
RAMP = ("#a9cbe8", "#5f9fd3", "#2a6fb0", "#123f73")     # little to much
FLOWS = (0.2, 0.5, 1.0)             # l/s: the steps of the flows' colours
LOADS = (1000.0, 2000.0, 3500.0)    # W: …of the circuits' loads
WRITTEN = 0.60                      # m: a pipe shorter than this gets no number
LETTER = (0.12, 0.26)               # m: the room a number takes in a plan at 1:100, a letter's width and a line's height
BESIDE = 0.12                       # m: …and how far it is from its pipe or its point
SAME = 1.50                         # m: the same number is not written twice nearer than this


@dataclass
class Piece:
    """One element of the installations."""
    id: str
    name: str
    kind: str = ""                      # its type's name: what it is told by among others of its own
    systems: tuple = ()                 # ifc/systems' keys, "power" | "lighting" | "data" | "solar"
    storey: str = None
    room: str = None
    circuits: tuple = ()
    size: str = ""                      # as it is told: «Ø25», «200 × 150»
    width: float = 0.0                  # mm: to sort by
    material: str = ""
    state: str = st.NONE
    length: float = 0.0                 # m, of a pipe, a duct or a conduit


@dataclass
class Center:
    pieces: dict = field(default_factory=dict)          # id -> Piece
    nets: list = field(default_factory=list)            # [(mep_size.Net or None, core/mep/graph.Network)]
    sizing: ms.Report = None
    electric: me.Report = None
    telecom: mt.Report = None
    air: mh.Report = None               # (0.734)
    solar: mo.Report = None             # (0.735)
    gas: mg.Report = None               # (0.736)
    rain: mr.Report = None              # (0.741)
    place: dict = field(default_factory=dict)           # (0.742) mep.settings'
    valves: mp.Report = None            # (0.739) the pieces that stand on the pipes
    read: mep.Read = None
    loose: list = field(default_factory=list)           # [(id, (the systems it waits for))]
    clashes: list = field(default_factory=list)         # [mep.Crossing]
    approved: int = 0
    missing: list = field(default_factory=list)         # the place's data nobody has said
    rooms: dict = field(default_factory=dict)           # id -> its name
    storeys: list = field(default_factory=list)         # [(guid, name)]
    cost: tuple = None                  # (0.744) _cost's

    @property
    def length(self):
        return sum(p.length for p in self.pieces.values())

    @property
    def apart(self):
        """How many pieces of equipment are away from their pipes (0.728)."""
        return sum(1 for f in self.read.findings if f.code == "apart" and f.data.get("equipment")) if self.read is not None else 0


@dataclass
class Row:
    """A line of the list: what it says, the elements it is about."""
    key: str
    title: str
    ids: tuple = ()
    n: int = None
    length: float = None
    state: str = ""                     # STATES' code | "" : none to tell
    storey: str = ""
    level: str = ""                     # "error" | "warning" | "note"
    rows: list = field(default_factory=list)


@dataclass
class Picture:
    """A result over the model: colours of its elements, lines along its pipes, marks and words."""
    kind: str
    colours: dict = field(default_factory=dict)         # {element: "#rrggbb"}
    lines: list = field(default_factory=list)           # [(storey, element, a, b, colour, whether it is an arrow a -> b)]
    points: list = field(default_factory=list)          # [(storey, element, at, colour)]
    labels: list = field(default_factory=list)          # [(storey, element, at, text, colour, "above" | "right")]
    legend: list = field(default_factory=list)          # [(colour, text)]
    said: list = field(default_factory=list)            # why there is nothing, what it does not cover

    @property
    def empty(self):
        return not (self.colours or self.lines or self.points)


# ---------------------------------------------------------------- read once

def _width(ifc, e, node):
    """(mm to sort by, as it is told) of a pipe or a duct."""
    try:
        size = [1000.0 * float(x) for x in ifc._size(e)]
    except Exception:                                   # noqa: BLE001 (another program's: no profile to read)
        size = []
    if len(size) >= 2 and abs(size[0] - size[1]) > 0.5 or (size and node.medium == "duct" and not ifc.round_size(e)):
        return max(size), " × ".join("{:.0f}".format(x) for x in size[:2])
    width = 2000.0 * node.radius or (size[0] if size else 0.0)
    return width, "Ø{:.0f}".format(width) if width else ""


def _material(e):
    found = ue.get_material(e, should_skip_usage=True)
    if found is None:
        return ""
    if found.is_a("IfcMaterialProfileSet") and found.MaterialProfiles:
        found = found.MaterialProfiles[0].Material
    elif found.is_a("IfcMaterialLayerSet") and found.MaterialLayers:
        found = found.MaterialLayers[0].Material
    elif found.is_a("IfcMaterialConstituentSet") and found.MaterialConstituents:
        found = found.MaterialConstituents[0].Material
    return (getattr(found, "Name", None) or "") if found is not None else ""


def _piece(doc, guid, systems=(), room=None, circuits=(), state=st.NONE, material=""):
    o, type_ = doc.get(guid), ue.get_type(doc.ifc.by_guid(guid))
    name = o.name or o.ifc_class
    return Piece(guid, name, (getattr(type_, "Name", None) or "") or name.rstrip("0123456789 ") or name, tuple(systems),
                 o.storey, room, tuple(circuits), material=material, state=state)


def _pipes(doc, out, room_at):
    """The pipes, ducts and what joins them, network by network, with its state."""
    ifc, nodes = doc.ifc, out.read.nodes
    by_pipe = {g: net for net in out.sizing.nets for g in net.pipes}
    out.gas, out.rain = mg.report(doc), mr.report(doc)
    own = {"gas": out.gas.state, "rain": out.rain.state, "reuse": out.rain.state}
    for net in out.read.networks:
        sized = next((by_pipe[g] for g in net.members if g in by_pipe), None)
        out.nets.append((sized, net))
        for g in net.members:
            e, node = ifc.by_guid(g), nodes[g]
            piece = _piece(doc, g, (node.system,) if node.system else (), material=_material(e),
                           state=sized.calc if sized is not None else own.get(net.system, st.NONE))
            if node.kind == "segment":
                piece.width, piece.size = _width(ifc, e, node)
                if len(node.ports) == 2:
                    piece.length = math.dist(node.ports[0].at, node.ports[1].at)
            if node.ports:
                piece.room = room_at(piece.storey, *_mean([p.at for p in node.ports])[:2])
            out.pieces[g] = piece
    order = {s: k for k, s in enumerate(SYSTEMS)}
    out.nets.sort(key=lambda n: (order.get(n[1].system, len(order)), -n[1].length))
    for g in out.read.unread:
        out.pieces[g] = _piece(doc, g)
    from . import mep_sewer
    on = {c.guid: net for net in out.sizing.nets if net.drains is not None for c in net.drains[1].chambers}
    for c in mep_sewer.chambers(doc):                   # (0.731: over the pipes, joined to none)
        net = on.get(c.guid)
        out.pieces[c.guid] = _piece(doc, c.guid, (net.system,) if net is not None else ("sewage",), material=_material(ifc.by_guid(c.guid)),
                                    state=net.calc if net is not None else st.NONE)
    for c in out.rain.out.boxes:                        # (0.742)
        out.pieces[c.guid] = _piece(doc, c.guid, ("rain",), material=_material(ifc.by_guid(c.guid)), state=out.rain.state)


def _served(doc, out):
    """The equipment the pipes and ducts serve: joined, or waiting for what."""
    waits = {}
    for f in out.read.findings:
        if f.code == "not_joined" or f.data.get("equipment"):       # (0.728: moved away from its pipes too)
            g = f.elements[0]
            waits[g] = tuple(dict.fromkeys(waits.get(g, ()) + tuple(f.data.get("systems") or ())))
    homes = {e.id: e.room for e in mep.needs(doc).equipment}
    for g, node in out.read.nodes.items():
        if node.kind != "equipment":
            continue
        systems = dict.fromkeys(p.system or p.what for p in node.ports if p.system or p.what)
        out.pieces[g] = _piece(doc, g, systems, homes.get(g), material=_material(doc.ifc.by_guid(g)),
                               state=LOOSE if g in waits else JOINED)
    return waits


def _wired(doc, out, waits):
    """The electrical points, boards, conduits and what is fed, with their circuits."""
    ifc, r = doc.ifc, out.electric
    state, of, board_of = {}, {}, {}
    for b in r.boards:
        for c in b["circuits"]:
            state[c["guid"]] = st.PROBLEMS if c["why"] else st.PENDING
            board_of[c["guid"]] = b["guid"]
            for g in ifc.circuit_points(c["guid"]):
                of.setdefault(g, []).append(c["guid"])
            for g in ifc.circuit_conduits(c["guid"]):
                if doc.get(g) is None:
                    continue
                if g not in out.pieces:
                    out.pieces[g] = _piece(doc, g, ("power",), state=state[c["guid"]])
                piece = out.pieces[g]
                piece.circuits += (c["guid"],)
                try:
                    a, b_, _z = ifc.segment_params(g)
                    piece.length = math.dist(a, b_)
                except Exception:                       # noqa: BLE001 (a bend: no length of its own)
                    pass
    homes = {p.id: room.id for room in r.read.rooms for p in room.there}
    for o, _e, kind in me._elements(doc):
        if kind in mt.DATA:
            continue
        mine = tuple(of.get(o.id, ()))
        fine = kind == "board" and o.id in board_of.values()
        what = "lighting" if kind in LIGHTING else "power"
        out.pieces[o.id] = _piece(doc, o.id, (what,), homes.get(o.id), mine,
                                  _worst_of(state, mine) if mine else JOINED if fine else LOOSE)
        if not mine and not fine:
            waits.setdefault(o.id, ("power",))
    fed = [g for g in of if g not in homes and doc.get(g) is not None]
    for g in fed + list(r.unfed):                       # (the appliances and units: on the pipes' side too, some)
        if doc.get(g) is None:
            continue
        if g not in out.pieces:
            out.pieces[g] = _piece(doc, g, state=JOINED)
        piece = out.pieces[g]
        if "power" not in piece.systems and not set(piece.systems) & {"lighting", "data"}:
            piece.systems += ("power",)
        piece.circuits = tuple(of.get(g, ()))
        if g in r.unfed:
            piece.state = LOOSE
            waits[g] = tuple(dict.fromkeys(waits.get(g, ()) + ("power",)))


def _told(doc, out, waits):
    """(0.733) The telecommunications' points, cabinets and ducts: joined to their cabinet, or waiting for one — where there are
    cabinets."""
    r, homes = out.telecom, {p.id: room.id for room in out.telecom.read.rooms for p in room.there}
    for o, _e, _kind in mt.points(doc):
        alone = o.id in r.loose and bool(r.cabinets)
        out.pieces[o.id] = _piece(doc, o.id, ("data",), homes.get(o.id), state=LOOSE if alone else JOINED)
        if alone:
            waits.setdefault(o.id, ("data",))
    free, _held, stay = mt.ducts(doc)
    for g in free + stay:
        out.pieces[g] = _piece(doc, g, ("data",), state=JOINED)
        if doc.get(g).ifc_class == "IfcCableCarrierSegment":
            a, b, _z = doc.ifc.segment_params(g)
            out.pieces[g].length = math.dist(a, b)


def _worst_of(state, circuits):
    return st.PROBLEMS if any(state[c] == st.PROBLEMS for c in circuits) else st.PENDING


def _mean(points):
    return tuple(sum(float(p[k]) for p in points) / len(points) for k in range(3))


def read(doc):
    """The Center: the project as it is now, nothing changed."""
    needed = mep.needs(doc)
    out = Center(sizing=ms.report(doc), electric=me.report(doc), read=mep.graph(doc),
                 storeys=[(g, name) for g, name, _z in doc.ifc.storeys()],
                 rooms={g: room.name for g, room in needed.rooms.items()})
    room_at = mep.room_finder(doc)
    _pipes(doc, out, room_at)
    waits = _served(doc, out)
    _wired(doc, out, waits)
    out.telecom = mt.report(doc, out.electric.read)
    _told(doc, out, waits)
    out.air = mh.report(doc, out.electric.read)
    out.solar = mo.report(doc)
    for x in out.solar.panels + out.solar.others:
        out.pieces[x.guid] = _piece(doc, x.guid, ("solar",))
    for g in out.gas.cocks + [g for g in out.gas.sources + out.gas.meters if g not in out.pieces]:      # (0.736)
        out.pieces[g] = _piece(doc, g, ("gas",), state=JOINED if g in out.gas.cocks else LOOSE)
    fed = {s.guid for s in out.rain.downs if s.pipe}
    for g, systems in [(r["guid"], ("rain",)) for r in out.rain.gutters] + [(s.guid, ("rain",)) for s in out.rain.downs]:       # (0.741)
        runs = next((r["run_downpipes"] for r in out.rain.gutters if r["guid"] == g), None)
        out.pieces[g] = _piece(doc, g, systems, state=JOINED if g in fed or runs else LOOSE)
    lost = {f[1] for f in out.rain.reuse.faults if f[0] in ("tank_dry", "tap_loose")}               # (0.743)
    for x in out.rain.reuse.tanks + out.rain.reuse.taps:
        out.pieces[x.guid] = _piece(doc, x.guid, ("rain", "reuse") if x.kind == mu.TANK else ("reuse",), material=_material(doc.ifc.by_guid(x.guid)),
                                    state=LOOSE if x.guid in lost else JOINED)
    out.valves = mp.report(doc, fittings=False)             # (0.739)
    out.cost = _cost(doc)                                   # (0.744)
    for x in out.valves.pieces:
        out.pieces[x["guid"]] = _piece(doc, x["guid"], tuple(filter(None, (doc.ifc.system_of(x["guid"]),))), state=JOINED if x["pipe"] else LOOSE)
    for g, piece in out.pieces.items():
        if piece.room is None and doc.get(g) is not None and doc.get(g).mesh is not None:
            box = doc.get(g).mesh.bounds()
            if box is not None:
                piece.room = room_at(piece.storey, *(float(box[0][k] + box[1][k]) / 2.0 for k in (0, 1)))
    out.loose = sorted(((g, systems) for g, systems in waits.items() if g in out.pieces),
                       key=lambda x: (_place_rank(out, x[0]), out.pieces[x[0]].name, x[0]))
    out.clashes, out.approved = mep.crossings(doc)
    asked = tuple(k for k, systems in (("water", ("cold", "hot")), ("sewer", ("sewage", "waste")), ("power", ("power", "lighting")))
                  if any(s in systems for p in out.pieces.values() for s in p.systems))
    out.place = mep.settings(doc)
    out.missing = list(_missing(doc, out.place, asked)) if asked else []
    return out


def _place_rank(center, guid):
    storeys = [g for g, _name in center.storeys]
    piece = center.pieces[guid]
    return (storeys.index(piece.storey) if piece.storey in storeys else len(storeys), center.rooms.get(piece.room, ""))


# ---------------------------------------------------------------- the list

def _storey_name(center, ids):
    """The storey of some elements, when they are all on one."""
    names = dict(center.storeys)
    here = {center.pieces[g].storey for g in ids if g in center.pieces}
    return names.get(here.pop(), "") if len(here) == 1 else t("mep.ce.storeys", n=len(here)) if here else ""


def _place(center, guid):
    return center.rooms.get(center.pieces[guid].room, "") if guid in center.pieces else ""


def _by_name(center, key, ids):
    """Some elements as lines, those of one type together."""
    names = {}
    for g in ids:
        names.setdefault(center.pieces[g].kind, []).append(g)
    return [Row("{}|{}".format(key, name), name, tuple(these), len(these),
                sum(center.pieces[g].length for g in these) or None, storey=_storey_name(center, these))
            for name, these in sorted(names.items())]


def _net_row(doc, center, k, net, joined):
    ids = tuple(joined.members)
    names = ", ".join(_system(s) for s in sorted(joined.systems, key=_rank)) or t("mep.system.none")
    served = len({g for g, _p, _m in joined.equipment})
    row = Row("net|{}".format(ids[0]), t("mep.ce.net", system=names, n=served), ids, len(ids), joined.length,
              net.calc if net is not None else st.NONE, _storey_name(center, ids))
    if net is None and joined.system in ("gas", "rain", "reuse"):       # (0.736, 0.741: told in its own section)
        row.state, row.rows = (center.gas if joined.system == "gas" else center.rain).state, _by_name(center, row.key, ids)
        return row
    if net is None:
        row.rows = [Row(row.key + "|why", t("mep.ce.no_calc"), ids)] + _by_name(center, row.key, ids)
        return row
    about = {}                                          # (a line on some of its pipes chooses those)
    for code, guids in net.problems:
        about[t("mep.size.bad." + code, n=len(guids), names=_names(doc, guids))] = (guids, gr.WARNING)
    for code, guids in net.notes:
        about[t("mep.size.note." + code, n=len(guids))] = (guids, gr.NOTE)
    for j, line in enumerate(_net_lines(doc, net, center.sizing.supply, True)[1:]):
        guids, level = about.get(line.strip(), (ids, ""))
        row.rows.append(Row("{}|{}".format(row.key, j), line.strip(), tuple(guids), level=level))
    for f in center.read.findings:
        if f.code != "not_joined" and set(f.elements) & set(ids):
            from .mep_commands import _finding_words
            row.rows.append(Row("{}|{}|{}".format(row.key, f.code, f.elements[0]), _finding_words(f), tuple(f.elements),
                                level=f.level))
    if net.drains is not None and net.drains[1].chambers:           # (0.731)
        from . import mep_sewer_commands as sewer
        boxes = net.drains[1].chambers
        row.rows.append(Row(row.key + "|chambers", t("mep.ce.chambers", n=len(boxes)), tuple(c.guid for c in boxes), rows=[
            Row("{}|chamber|{}".format(row.key, c.guid), sewer.chamber_line(c), (c.guid,)) for c in boxes]))
    row.rows.append(Row(row.key + "|parts", t("mep.ce.parts"), ids, len(ids), joined.length, rows=_by_name(center, row.key, ids)))
    return row


def _names(doc, guids):
    from .mep_commands import _names as words
    return words(doc, guids, 3)                         # (as mep_size_commands._net_lines tells them)


def _board_rows(doc, center):
    out = []
    for b in center.electric.boards:
        rows = []
        for c in b["circuits"]:
            ids = tuple(g for g, p in center.pieces.items() if c["guid"] in p.circuits)
            rows.append(Row("circuit|" + c["guid"], _circuit_words(c), ids, len(ids), sum(center.pieces[g].length for g in ids)
                            or None, st.PROBLEMS if c["why"] else st.PENDING, _storey_name(center, ids)))
        ids = tuple(dict.fromkeys(([b["guid"]] if b["guid"] else []) + [g for r in rows for g in r.ids]))
        name = t("mep.ce.board", name=b["name"], room=b["room"].name) if b["guid"] and b["room"] is not None else \
            b["name"] or t("mep.el.no_board")
        out.append(Row("board|" + b["guid"], "{} — {} kW".format(name, _n(sum(c["power"] for c in b["circuits"]) / 1000.0)),
                       ids, len(ids), state=st.worst([r.state for r in rows]) or "", storey=_storey_name(center, ids[:1]),
                       level="" if b["guid"] else gr.WARNING, rows=rows))
    return out


def _fault_rows(center):
    out = []
    for code in FAULTS:
        for c, room, point, _over in center.electric.faults:
            if c == code and point in center.pieces:
                out.append(Row("fault|{}|{}".format(code, point), t("mep.ce.fault." + code, name=center.pieces[point].name,
                                                                    room=room.name), (point,), level=gr.WARNING,
                               storey=_storey_name(center, (point,))))
    homes = {p.id: room.name for room in center.telecom.read.rooms for p in room.there}
    for code, point in center.telecom.faults:               # (0.733)
        out.append(Row("fault|{}|{}".format(code, point), t("mep.ce.fault." + code, name=center.pieces[point].name, room=homes.get(point, "")),
                       (point,), level=gr.WARNING, storey=_storey_name(center, (point,))))
    return out


def _telecom_rows(center):
    """(0.733) Each cabinet with its points and the cable each is expected to need, those too far from it told."""
    out, names = [], {b.guid: b.name for b in center.telecom.cabinets}
    for b in center.telecom.cabinets:
        ids, head = (b.guid, *(g for g, _k, _m in b.points), *(g for g, _m in b.homes)), "cabinet|" + b.guid
        rows = [Row(head + "|unfed", t("mep.tc.unfed", names=b.name), (b.guid,), level=gr.WARNING)] if b.guid in center.telecom.unfed else []
        rows += [Row("{}|{}".format(head, g), t("mep.ce.link", name=center.pieces[g].name, m=_n(m, 0)), (g,),
                     storey=" · ".join(x for x in (_place(center, g), _storey_name(center, (g,))) if x),
                     level=gr.WARNING if m > mt.tc.LINK_MOST else "") for g, _kind, m in sorted(b.points, key=lambda x: (-x[2], x[0]))]
        rows += [Row("{}|{}".format(head, g), t("mep.ce.link", name=names[g], m=_n(m, 0)), (g,)) for g, m in b.homes]
        out.append(Row(head, t("mep.ce.cabinet", name=b.name, n=len(b.points)), ids, len(ids), state=JOINED,
                       storey=_storey_name(center, ids[:1]), rows=rows))
    return out


def _air_rows(doc, center):
    """(0.734) Each unit with what its room asks for and what is wrong with it; the rooms with none and the bathrooms with no air of
    their own, where there is air conditioning."""
    from . import mep_hvac_commands as words
    r, out = center.air, []
    if not r.units:
        return out
    names, loads = {u.guid: u.name for u in r.units}, {row.room.id: row for row in r.loads}
    outer = {u.mate for u in r.units if u.kind == mh.INDOOR and u.mate}
    for u in r.units:
        if u.guid in outer:                                 # (told with its indoor one)
            continue
        head, row = "air|" + u.guid, loads.get(u.room.id) if u.room is not None else None
        rows = [Row("{}|{}".format(head, code), t("mep.ce.air." + code, m=_n(mh.hv.LINE_MOST, 0)), (u.guid,), level=gr.WARNING)
                for code in words.FAULTS if (code, u.guid) in r.faults]
        if row is not None and u.kind != mh.EXTRACTOR:
            rows += [Row("{}|{}".format(head, k), line, (u.guid,)) for k, line in enumerate(words.load_words(row))]
        if u.mate is not None:
            rows.append(Row(head + "|mate", t("mep.ce.air." + ("piped" if u.piped else "mate"), name=names.get(u.mate, ""), m=_n(u.line, 1 if u.piped else 0)),
                            (u.mate,)))
        rows += [Row("{}|{}".format(head, k), t("mep.ce.air." + k, m=_n(v)), (u.guid,)) for k, v in (("drain", u.drain), ("duct", u.duct)) if v is not None]
        ids = (u.guid,) + ((u.mate,) if u.mate is not None else ())
        out.append(Row(head, words.unit_words(u, row), ids, storey=" · ".join(x for x in (_place(center, u.guid), _storey_name(center, ids[:1])) if x),
                       level=gr.WARNING if any(x.level for x in rows) else "", rows=rows))
    out += [Row("air|bare|" + room.id, t("mep.ce.air.bare", name=room.name), (), level=gr.NOTE, storey=center.storeys[room.storey][1]) for room in r.bare]
    out += [Row("air|stuffy|" + room.id, t("mep.ce.air.stuffy", name=room.name), (), level=gr.WARNING, storey=center.storeys[room.storey][1])
            for room in r.stuffy]
    return out


def _solar_rows(doc, center):
    """(0.735) The panels and collectors of each roof plane with what they are expected to give, what is wrong with them; the inverter and the
    battery."""
    from . import mep_solar_commands as words
    r, out = center.solar, []
    wrong = {g: code for code, g in reversed(r.faults) if g}
    for kind in (mo.pn.PANEL, mo.pn.COLLECTOR):
        for k, (those, tilt, azimuth, roof) in enumerate(mo.groups(r, kind)):
            energy = sum(x.energy for x in those) if all(x.energy is not None for x in those) else None
            head = "solar|{}|{}".format(kind, k)
            rows = [Row("{}|{}".format(head, x.guid), t("mep.ce.solar." + wrong[x.guid], name=x.name, part=_n(100.0 * (1.0 - x.lit), 0)) if x.guid in wrong else
                        t("mep.ce.solar.light", name=x.name, part=_n(100.0 * x.lit, 0)) if r.latitude is not None else x.name, (x.guid,),
                        level=gr.WARNING if x.guid in wrong else "") for x in those]
            out.append(Row(head, words.group_words(doc, kind, len(those), roof, tilt, azimuth, energy), tuple(x.guid for x in those), len(those),
                           level=gr.WARNING if any(x.level for x in rows) else "", rows=rows))
    out += [Row("solar|no_inverter", t("mep.sl.fault.no_inverter"), (), level=gr.WARNING)] if ("no_inverter", "") in r.faults else []
    out += [Row("solar|" + x.guid, x.name + (" — {} kWh".format(_n(x.p["capacity"])) if x.p["capacity"] else ""), (x.guid,),
                storey=" · ".join(w for w in (_place(center, x.guid), _storey_name(center, (x.guid,))) if w)) for x in r.others]
    return out


def _gas_rows(doc, center):
    """(0.736) Each appliance that burns gas with what it loses, its tap and what is wrong with it; then what else is not as it should be."""
    from . import mep_gas_commands as words
    r, out, told = center.gas, [], set()
    for s in r.appliances:
        head, mine = "gas|" + s.a.guid, [f for f in r.faults if f[1] in (s.a.guid, s.cock)]
        told |= {id(f) for f in mine}
        rows = [Row("{}|{}".format(head, code), words.fault_words(doc, code, g, d), (g,), level=gr.WARNING) for code, g, d in mine]
        rows += [Row(head + "|tap", doc.get(s.cock).name, (s.cock,))] if s.cock else []
        said = [s.a.name, "{} kW".format(_n(s.kw)) if s.kw else "", t("mep.gs.fed" if s.fed else "mep.gs.not_fed"),
                t("mep.gs.loses", mbar=_n(s.lost, 2 if s.lost < 1 else 1)) if s.lost is not None else ""]
        out.append(Row(head, " — ".join([said[0], ", ".join(x for x in said[1:] if x)]), (s.a.guid,) + ((s.cock,) if s.cock else ()),
                       storey=" · ".join(x for x in (_place(center, s.a.guid), _storey_name(center, (s.a.guid,))) if x),
                       level=gr.WARNING if mine else "", rows=rows))
    out += [Row("gas|{}|{}".format(code, g), words.fault_words(doc, code, g, d), (g,), level=gr.WARNING, storey=_storey_name(center, (g,)))
            for f in r.faults if id(f) not in told for code, g, d in (f,)]
    return out


def _rain_rows(doc, center):
    """(0.741) Each downpipe with the roof it serves, and what it gets of what it carries; then what is not as it should be."""
    from . import mep_rain_commands as words
    r, out, told = center.rain, [], set()
    of = {g: net.members for _n_, net in center.nets if net.system == "rain" for g, _p, _m in net.equipment}
    for s in r.downs:
        mine = [f for f in r.faults if f[1] == s.guid and f[0] in ("loose", "over_pipe")]
        told |= {id(f) for f in mine}
        out.append(Row("rain|" + s.guid, words.down_words(doc, s), (s.guid, *of.get(s.guid, ())), storey=_storey_name(center, (s.guid,)),
                       level=gr.WARNING if mine else "", rows=[
            Row("rain|{}|{}".format(s.guid, code), words.fault_words(doc, code, g, d), (g,), level=gr.WARNING) for code, g, d in mine]))
    lines = words.out_words(r)                              # (0.742: what is in the ground, and its chambers)
    if lines:
        from .mep_sewer_commands import chamber_line
        ids, boxes = tuple(x.guid for x in r.out.rows), tuple(c.guid for c in r.out.boxes)
        out.append(Row("rain|out", lines[0], ids + boxes, len(ids) + len(boxes), sum(x.length for x in r.out.rows), rows=[
            Row("rain|out|{}".format(k), line, ids) for k, line in enumerate(lines[1:])] + [
            Row("rain|chamber|" + c.guid, chamber_line(c), (c.guid,)) for c in r.out.boxes]))
    lines = words.reuse_words(doc, r)                       # (0.743: the tank, the taps, the water that is not for drinking)
    if lines:
        things, ids = tuple(x.guid for x in r.reuse.tanks + r.reuse.taps), tuple(x.guid for x in r.reuse.rows)
        out.append(Row("rain|reuse", lines[0], things + ids, len(things) + len(ids), sum(x.length for x in r.reuse.rows), rows=[
            Row("rain|reuse|{}".format(k), line, things + ids) for k, line in enumerate(lines[1:])] + [
            Row("rain|reuse|" + x.guid, x.name, (x.guid,), storey=_storey_name(center, (x.guid,))) for x in r.reuse.tanks + r.reuse.taps]))
    return out + [Row("rain|{}|{}".format(code, g), words.fault_words(doc, code, g, d), (g,), level=gr.WARNING, storey=_storey_name(center, (g,)))
                  for f in r.faults if id(f) not in told for code, g, d in (f,)]


def _valve_rows(doc, center):
    """(0.739) What is missing of the valves; then the pieces that stand on the pipes, by kind, each with what it shuts the water to."""
    from . import mep_pieces_commands as words
    r = center.valves
    out = [Row("pieces|" + code, words.fault_words(doc, code, guids), tuple(guids), len(guids), level=gr.WARNING) for code, guids in r.faults]
    for kind in dict.fromkeys(x["kind"] for x in r.pieces):
        these = [x for x in r.pieces if x["kind"] == kind]
        out.append(Row("pieces|" + kind, these[0]["piece"], tuple(x["guid"] for x in these), len(these), rows=[
            Row("pieces|{}|{}".format(kind, x["guid"]), x["name"] + (": " + t("mep.pc.closes", names=_names(doc, x["closes"])) if x["closes"] else ""),
                (x["guid"],), storey=x["storey"]) for x in these]))
    return out


def _clash_rows(doc, center):
    def name(guid):
        o = doc.get(guid)
        return (o.name if o is not None else "") or guid
    out = []
    for code in cr.CODES:
        these = [c for c in center.clashes if c.code == code]
        if these:
            out.append(Row("clash|" + code, t("mep.clash." + code, n=len(these)), tuple(dict.fromkeys(c.a for c in these)),
                           len(these), level=these[0].level, rows=[
                Row("clash|{}|{}".format(code, k), "{} × {}".format(name(c.a), name(c.b)), (c.a, c.b),
                    storey=_storey_name(center, (c.a,)), level=c.level) for k, c in enumerate(these)]))
    return out


def _cost(doc):
    """(0.744) (how many articles of the networks' budget have no price, what the others come to), or None: the project has no prices at all
    (they are not measured only to say so)."""
    from . import mep_budget
    if not mep_budget.data(doc)["prices"]:
        return None
    s = mep_budget.sums(doc)
    return len(s.missing), mep_budget.money(doc, s.net)


def _pending_rows(center):
    """What stands between these networks and an installation checked: never the program's to say it is."""
    out = [Row("pending|data", t("mep.ce.miss", what=", ".join(t("mep.field." + m).lower() for m in center.missing)))] \
        if center.missing else []
    if any(b["circuits"] for b in center.electric.boards):
        out += [Row("pending|" + c, words[:1].upper() + words[1:]) for c in NOT_CHECKED
                for words in (t("mep.el.pending." + c),)]
    if center.telecom.cabinets:                             # (0.733)
        out += [Row("pending|telecom|" + c, words[:1].upper() + words[1:]) for c in ("operator", "coverage", "rules", "tests")
                for words in (t("mep.tc.pending." + c),)]
    if center.air.units:                                    # (0.734)
        from .mep_hvac_commands import NOT_CHECKED as OPEN
        out += [Row("pending|air|" + c, t("mep.hv.miss." + c)) for c in ("summer", "latitude") if c in center.air.missing]
        out += [Row("pending|air|" + c, words[:1].upper() + words[1:]) for c in OPEN for words in (t("mep.hv.pending." + c),)]
    if center.solar.panels:                                 # (0.735)
        from . import mep_solar_commands as words
        kinds = {x.kind for x in center.solar.panels}
        codes = (words.NOT_CHECKED if mo.pn.PANEL in kinds else words.NOT_CHECKED[3:]) + (words.WATER_OPEN if mo.pn.COLLECTOR in kinds else ())
        out += [Row("pending|solar|" + c, t("mep.ce.solar.miss." + c)) for c in center.solar.missing]
        out += [Row("pending|solar|" + c, line[:1].upper() + line[1:]) for c in codes for line in (t("mep.sl.pending." + c),)]
    if center.gas.any:                                      # (0.736)
        from . import mep_gas_commands as words
        out += [Row("pending|gas|miss|" + c, t("mep.ce.gas.miss." + c)) for c in center.gas.missing]
        out += [Row("pending|gas|" + c, line[:1].upper() + line[1:]) for c in words.NOT_CHECKED
                if c != "flue" or any(s.a.kind != "gas_hob" for s in center.gas.appliances) for line in (t("mep.gs.pending." + c),)]
    if center.rain.any:                                     # (0.741)
        from . import mep_rain_commands as words
        out += [Row("pending|rain|miss", t("mep.ce.rain.miss"))] if center.rain.whose == "assumed" else []
        out += [Row("pending|rain|" + c, line[:1].upper() + line[1:]) for c in words.open_codes(center.place, center.rain.flats, bool(center.rain.out.rows), bool(center.rain.reuse.tanks))
                for line in (t("mep.rw.pending." + c),)]
    if center.valves.pieces:                                # (0.739)
        from . import mep_pieces_commands as words
        out += [Row("pending|pieces|" + c, line[:1].upper() + line[1:]) for c in words.NOT_CHECKED for line in (t("mep.pc.pending." + c),)]
    if center.pieces:
        out.append(Row("pending|walls", t("mep.ce.no_walls")))
        if center.cost is None or center.cost[0]:       # (0.744: every article has its price: nothing is waited for)
            out.append(Row("pending|cost", t("mep.ce.no_cost") if center.cost is None else t("mep.ce.cost", n=center.cost[0], total=center.cost[1])))
        out.append(Row("pending|approval", t("mep.ce.approval")))
    return out


def _supply_rows(doc, center):
    """(0.730) The tanks and pumps, what each does and asks for."""
    from . import mep_supply_commands as words
    if center.sizing.storage is None:
        return []
    out = []
    for one, lines in words.element_lines(doc, center.sizing.storage):
        if one.guid in center.pieces:
            head = "supply|" + one.guid
            wrong = words.wrong(one)
            out.append(Row(head, lines[0], (one.guid,), storey=_storey_name(center, (one.guid,)), level=gr.WARNING if wrong else "",
                           rows=[Row("{}|{}".format(head, k), line, (one.guid,)) for k, line in enumerate(lines[1:])]))
    return out


def _sections(doc, center):
    nets = [_net_row(doc, center, k, *pair) for k, pair in enumerate(center.nets)]
    loose = [Row("loose|" + g, "{} — {}".format(center.pieces[g].name, ", ".join(_system(s).lower() for s in systems)),
                 (g,), state=LOOSE, storey=" · ".join(x for x in (_place(center, g), _storey_name(center, (g,))) if x),
                 level=gr.WARNING) for g, systems in center.loose]
    boards, faults, clashes = _board_rows(doc, center), _fault_rows(center), _clash_rows(doc, center)
    kept, told, air, solar = _supply_rows(doc, center), _telecom_rows(center), _air_rows(doc, center), _solar_rows(doc, center)
    pending, burnt, out = _pending_rows(center), _gas_rows(doc, center), []
    valves, rain = _valve_rows(doc, center), _rain_rows(doc, center)
    for key, rows, n in (("nets", nets, len(nets)), ("pieces", valves, len(center.valves.pieces)), ("supply", kept, len(kept)), ("boards", boards, sum(len(b.rows) for b in boards)),
                         ("telecom", told, len(told)), ("air", air, len(center.air.units)),
                         ("solar", solar, len(center.solar.panels) + len(center.solar.others)),
                         ("gas", burnt, len(center.gas.appliances)), ("rain", rain, len(center.rain.downs)),
                         ("loose", loose, len(loose)), ("faults", faults, len(faults)),
                         ("clashes", clashes, len(center.clashes)), ("pending", pending, len(pending))):
        if rows:
            out.append(Row(key, t("mep.ce.section." + key, n=n), tuple(dict.fromkeys(g for r in rows for g in r.ids)), n,
                           sum(r.length or 0.0 for r in rows) or None, rows=rows))
    return out


def _keys(center, by):
    """{(a sorting key, the group's name): [ids]}; an element is in each of its systems, in each of its circuits."""
    storeys, names, out = [g for g, _n_ in center.storeys], dict(center.storeys), {}
    circuits = {c["guid"]: (j, k, "{} — {}".format(b["name"] or t("mep.el.no_board"), c["name"]))
                for j, b in enumerate(center.electric.boards) for k, c in enumerate(b["circuits"])}
    for g, p in center.pieces.items():
        if by == "discipline":
            found = [DISCIPLINE.get(s, "air") for s in p.systems]
            keys = [((DISCIPLINES.index(d),), t("mep.ce.discipline." + d)) for d in dict.fromkeys(found)] or \
                [((len(DISCIPLINES),), t("mep.system.none"))]
        elif by == "system":
            keys = [((_rank(s), s), t("mep.ce.discipline." + s) if s in ("lighting", "data", "solar") else _system(s))
                    for s in p.systems] or [((len(SYSTEMS) + 1, ""), t("mep.system.none"))]
        elif by == "storey":
            keys = [((storeys.index(p.storey),), names[p.storey])] if p.storey in names else \
                [((len(storeys),), t("mep.ce.no_storey"))]
        elif by == "room":
            place = names.get(p.storey, "") if len(names) > 1 else ""
            keys = [((_place_rank(center, g)[0], 0, center.rooms[p.room], p.room), " · ".join(
                x for x in (center.rooms[p.room], place) if x))] if p.room in center.rooms else \
                [((len(storeys), 1, "", ""), t("mep.no_room"))]
        elif by == "circuit":
            keys = [(circuits[c][:2], circuits[c][2]) for c in p.circuits if c in circuits]
        elif by == "size":
            keys = [((round(p.width, 1), p.size), p.size)] if p.size else []
        elif by == "material":
            keys = [((not p.material, p.material), p.material or t("mep.ce.no_material"))]
        else:
            keys = [((STATES.index(p.state),), state_words(p.state))]
        for key in keys:
            out.setdefault(key, []).append(g)
    return out


def rows(doc, center, by="nets"):
    """The list: by network (its sections: networks, boards, what waits to be joined, what is badly placed, clashes, what is
    still to be checked), or the elements by one of what BY says."""
    if by == "nets":
        return _sections(doc, center)
    out = []
    for (key, name), ids in sorted(_keys(center, by).items()):
        states = [center.pieces[g].state for g in ids]
        worst = min(states, key=STATES.index)
        head = "{}|{}".format(by, key)
        out.append(Row(head, name, tuple(ids), len(ids), sum(center.pieces[g].length for g in ids) or None, worst,
                       _storey_name(center, ids), rows=_by_name(center, head, ids)))
    return out


def state_words(state):
    return t("mep.ce.state." + state) if state in (LOOSE, JOINED, st.PENDING, st.PROBLEMS) else t("mep.calc." + state)


def summary(center):
    """The line over the list."""
    return t("mep.ce.summary", nets=len(center.nets), m=_n(center.length, 0),
             circuits=sum(len(b["circuits"]) for b in center.electric.boards), loose=len(center.loose),
             clashes=len(center.clashes), pending=len(_pending_rows(center)))


# ---------------------------------------------------------------- over the model

def _start(doc, net, node):
    """The place of the port a water network is fed by (its entry, the heater's), on its first pipe's node."""
    guid, k = net["entry"]
    at = tuple(float(x) for x in doc.ifc._placement_si(doc.ifc.ports(guid)[k])[:3, 3])
    return min(range(len(node.ports)), key=lambda j: math.dist(node.ports[j].at, at))


def starts(doc, nodes):
    """[(a network worked out, (its first pipe, the port its water comes in by — goes out by, a drain's —), or None: it could not be
    followed)]. nodes: mep.graph's."""
    out = []
    for net in water_calc.networks(doc) + drain_calc.networks(doc):
        start = None
        if not net["why"]:
            drains = "outlet" in net
            guid = net["outlet"][0] if drains else net["entry"][0]
            if drains:
                free = [j for j, p in enumerate(nodes[guid].ports) if not p.to]
                start = guid, min(free, key=lambda j: nodes[guid].ports[j].at[2]) if free else 0
            else:
                start = guid, _start(doc, net, nodes[guid])
        out.append((net, start))
    return out + [({"system": "gas", "source": source, "why": "", "pipes": {}, "fixtures": {}}, start) for source, start in mg.starts(doc, nodes)] + \
        mr.starts(doc, nodes)                               # (0.736, 0.741)


def _runs(doc, center):
    """({pipe: (from, to)} the way the water goes in every network that could be followed, how many could not)."""
    nodes, out, left = center.read.nodes, {}, 0
    for net, start in starts(doc, nodes):
        if start is None:
            left += 1
            continue
        for g, near in gr.ways(nodes, start):
            a, b = nodes[g].ports[near].at, nodes[g].ports[1 - near].at
            out[g] = (b, a) if "outlet" in net else (a, b)
    return out, left


def _pipe_line(center, pic, g, colour, way=None):
    ports = center.read.nodes[g].ports
    a, b = way or (ports[0].at, ports[1].at)
    pic.lines.append((center.pieces[g].storey, g, a, b, colour, way is not None))
    pic.colours[g] = colour


def _write(center, pic, g, at, text, colour, side="above"):
    """A number beside an element, if there is room for it among those written: whether it was."""
    storey, half = center.pieces[g].storey, LETTER[0] * len(text) / 2.0
    x, y = (at[0], at[1] + BESIDE + LETTER[1] / 2.0) if side == "above" else (at[0] + BESIDE + half, at[1])
    for other, _g, there, words, _colour, beside in pic.labels:
        long = LETTER[0] * len(words) / 2.0
        u, v = (there[0], there[1] + BESIDE + LETTER[1] / 2.0) if beside == "above" else (there[0] + BESIDE + long, there[1])
        if other == storey and ((words == text and math.dist((x, y), (u, v)) < SAME)
                                or (abs(x - u) < half + long and abs(y - v) < LETTER[1])):
            return False
    pic.labels.append((storey, g, at, text, colour, side))
    return True


def _written(pic, center, items):
    """The numbers on the pipes [(pipe, text, colour)], the longest pipes first: each where there is room for it, and none
    beside the same number."""
    for g, text, colour in sorted(items, key=lambda i: (-center.pieces[i[0]].length, i[0])):
        if center.pieces[g].length >= WRITTEN:
            a, b = (p.at for p in center.read.nodes[g].ports)
            _write(center, pic, g, _mean((a, b)), text, colour, "right" if abs(b[1] - a[1]) > abs(b[0] - a[0]) else "above")
    if len(pic.labels) < len(items):
        pic.said.append(t("mep.ce.said.labels"))


def _step(value, steps):
    return next((k for k, most in enumerate(steps) if value <= most + 1e-9), len(steps))


def _steps_legend(steps, unit, digits=0):
    return [(RAMP[k], t("mep.ce.legend.up_to", n=_n(v, digits), unit=unit)) for k, v in enumerate(steps)] + \
        [(RAMP[len(steps)], t("mep.ce.legend.over", n=_n(steps[-1], digits), unit=unit))]


def _segments(center, systems=None):
    return [g for g, n in center.read.nodes.items() if n.kind == "segment" and len(n.ports) == 2 and g in center.pieces
            and (systems is None or n.system in systems)]


def _middle(doc, guid):
    box = doc.get(guid).mesh.bounds()
    return tuple(float(box[0][k] + box[1][k]) / 2.0 for k in range(3))


def _state(doc, center, pic):
    for g in _segments(center):
        _pipe_line(center, pic, g, STATE_COLOURS[center.pieces[g].state])
    pic.colours.update((g, STATE_COLOURS[p.state]) for g, p in center.pieces.items())
    used = {p.state for p in center.pieces.values()}
    pic.legend = [(STATE_COLOURS[s], state_words(s)) for s in STATES if s in used]
    pic.said.append(t("mep.ce.approval"))


def _joined(doc, center, pic):
    _loose(doc, center, pic)
    for k, (_net, joined) in enumerate(center.nets):
        colour = COLOURS[k % len(COLOURS)]
        for g in joined.members:
            pic.colours[g] = colour
            if g in center.read.nodes and center.read.nodes[g].kind == "segment" and len(center.read.nodes[g].ports) == 2:
                _pipe_line(center, pic, g, colour)
        pic.legend.append((colour, "{}, {} m".format(", ".join(_system(s) for s in joined.systems) or t("mep.system.none"),
                                                      _n(joined.length, 0))))
    k = len(center.nets)
    for b in center.electric.boards:
        for c in b["circuits"]:
            colour, away = COLOURS[k % len(COLOURS)], {g for g, _systems in center.loose}
            for g, p in center.pieces.items():
                if c["guid"] in p.circuits and g not in away:
                    pic.colours[g] = colour
                    pic.points.append((p.storey, g, _middle(doc, g), colour))
            pic.legend.append((colour, c["name"]))
            k += 1
    for b in center.telecom.cabinets:                       # (0.733)
        colour = COLOURS[k % len(COLOURS)]
        for g in (b.guid, *(g for g, _kind, _m in b.points)):
            pic.colours[g] = colour
            pic.points.append((center.pieces[g].storey, g, _middle(doc, g), colour))
        pic.legend.append((colour, b.name))
        k += 1
    if k > len(COLOURS):
        pic.said.append(t("mep.ce.said.colours", n=len(COLOURS)))


def _loose(doc, center, pic):
    for g, systems in center.loose:
        pic.colours[g] = BAD
        at = _middle(doc, g)
        pic.points.append((center.pieces[g].storey, g, at, BAD))
        if pic.kind == "loose":
            pic.labels.append((center.pieces[g].storey, g, at, ", ".join(_system(s) for s in systems), BAD, "above"))
    if center.loose:
        pic.legend.append((BAD, state_words(LOOSE)))
    elif pic.kind == "loose":
        pic.said.append(t("mep.ce.said.none_loose"))


def _flow(doc, center, pic):
    runs, left = _runs(doc, center)
    for g, way in runs.items():
        _pipe_line(center, pic, g, SYSTEMS[center.read.nodes[g].system][3], way)
    pic.legend = [(SYSTEMS[s][3], _system(s)) for s in SYSTEMS if any(center.read.nodes[g].system == s for g in runs)]
    _left_said(pic, runs, left)


def _left_said(pic, found, left):
    if left:
        pic.said.append(t("mep.ce.said.left", n=left))
    if not found:
        pic.said.append(t("mep.ce.said.no_nets"))


def _flows(doc, center, pic):
    runs, left = _runs(doc, center)
    flows = {g: r["qc"] for net in water_calc.networks(doc) if not net["why"] for g, r in net["pipes"].items() if r["qc"] > 0}
    flows.update((g, r["qc"] / 60.0) for net in drain_calc.networks(doc) if not net["why"]
                 for g, r in net["pipes"].items() if r["qa"] > 0)
    if center.rain.whose != "assumed":                      # (0.742)
        flows.update((g, q) for g, q in center.rain.pipes.items() if q > 0)
    flows.update((x.guid, x.flow) for x in center.rain.reuse.rows if x.flow > 0)        # (0.743)
    for g, q in flows.items():
        _pipe_line(center, pic, g, RAMP[_step(q, FLOWS)], runs.get(g))
    for net in drain_calc.networks(doc):                 # (0.737: a drain's elbows, as the pipe they go on to)
        for g, below in net["elbows"].items():
            if below in flows:
                _pipe_line(center, pic, g, RAMP[_step(flows[below], FLOWS)], runs.get(g))
    _written(pic, center, [(g, "{} l/s".format(_n(q, 2)), RAMP[-1]) for g, q in flows.items()])
    if flows:
        pic.legend = _steps_legend(FLOWS, "l/s", 1)
        pic.said.append(t("mep.ce.said.flows"))
    _left_said(pic, flows, left)


def _pressure(doc, center, pic):
    nets = [net for net in center.sizing.nets if net.system in ("cold", "hot")]
    supply, asked = center.sizing.supply, False
    every = water_calc.pressures(doc, supply or 0.0)
    known = [r for r in every if supply is not None or not r["mains"]]  # (0.730: what a tank or a pump gives does not wait for it)
    if supply is None and len(known) == 0:
        pic.said.append(t("mep.ce.said.no_pressure"))
        return
    ready = {(net.system, g) for net in nets if net.calc not in (st.NONE, st.TO_SIZE) for g in net.fixtures}
    if len([net for net in nets if net.calc in (st.NONE, st.TO_SIZE)]):
        pic.said.append(t("mep.ce.said.to_size"))
    for r in known:                                     # (the least first: a fixture's worst is kept)
        g = r["guid"]
        if (r["system"], g) not in ready or g not in center.pieces or g in pic.colours:
            continue
        colour = BAD if r["pressure"] < ws.P_MIN - 1e-6 else WARN if r["pressure"] > ws.P_MAX + 1e-6 else GOOD
        at, asked = _middle(doc, g), asked or r["asked"]
        pic.colours[g] = colour
        pic.points.append((center.pieces[g].storey, g, at, colour))
        pic.labels.append((center.pieces[g].storey, g, at, "{} kPa".format(_n(r["pressure"] if abs(r["pressure"]) >= 0.5 else 0.0, 0)),
                           colour, "above"))
    if len(known) < len(every):
        pic.said.append(t("mep.ce.said.no_pressure"))
    if asked:
        pic.said.append(t("mep.ce.said.asked"))
    if pic.colours:
        pic.legend = [(BAD, t("mep.ce.legend.under", n=_n(ws.P_MIN, 0), unit="kPa")), (GOOD, t("mep.ce.legend.within")),
                      (WARN, t("mep.ce.legend.over", n=_n(ws.P_MAX, 0), unit="kPa"))]
        pic.said.append(t("mep.ce.said.pressure"))


def _slope(doc, center, pic):
    items, left = [], 0
    runs, _left = _runs(doc, center)
    for net in drain_calc.networks(doc):
        if net["why"]:
            left += 1
            continue
        for g, r in net["pipes"].items():
            if r["upright"] or r["tail"]:
                continue
            bad = r["slope"] < dr.SLOPE_MIN - 1e-6
            colour = BAD if bad else WARN if r["slope"] > dr.SLOPE_MAX + 1e-6 else GOOD
            _pipe_line(center, pic, g, colour, runs.get(g))
            items.append((g, "{} %".format(_n(100.0 * r["slope"])), colour))
        for g, below in net["elbows"].items():
            if below in pic.colours:
                _pipe_line(center, pic, g, pic.colours[below], runs.get(g))
    for x in center.rain.out.rows:                          # (0.742: the rain's collectors, by their own limits)
        if x.laid:
            colour = BAD if x.slope < ro.SLOPES[0] - 1e-4 else WARN if x.slope > ro.SLOPES[1] + 1e-6 else GOOD
            _pipe_line(center, pic, x.guid, colour, runs.get(x.guid))
            items.append((x.guid, "{} %".format(_n(100.0 * x.slope)), colour))
    _written(pic, center, items)
    if items:
        pic.legend = [(BAD, t("mep.ce.legend.under", n=_n(100.0 * dr.SLOPE_MIN, 0), unit="%")), (GOOD, t("mep.ce.legend.within")),
                      (WARN, t("mep.ce.legend.over", n=_n(100.0 * dr.SLOPE_MAX, 0), unit="%"))]
    _left_said(pic, items, left)


def _circuits(center):
    for b in center.electric.boards:
        for c in b["circuits"]:
            ids = [g for g, p in center.pieces.items() if c["guid"] in p.circuits and g != b["guid"]]
            if ids:
                yield b, c, ids


def _circuit_label(doc, center, pic, ids, text, colour):
    """A circuit's number, its name before it, beside the point nearest the middle of them all that has room for it."""
    places = {g: _middle(doc, g) for g in ids}
    middle = _mean(list(places.values()))
    if not any(_write(center, pic, g, places[g], text, colour)
               for g in sorted(ids, key=lambda g: (math.dist(places[g], middle), g))) and \
            t("mep.ce.said.labels") not in pic.said:
        pic.said.append(t("mep.ce.said.labels"))


def _drop(doc, center, pic):
    if not mep.settings(doc).get("power"):
        pic.said.append(t("mep.ce.said.no_power"))
        return
    expected = False
    for _b, c, ids in _circuits(center):
        if c["drop"] is None:
            continue
        expected = expected or not c["wired"]
        colour = BAD if c["drop"] > c["drop_limit"] + 1e-9 else GOOD
        pic.colours.update((g, colour) for g in ids)
        pic.points += [(center.pieces[g].storey, g, _middle(doc, g), colour) for g in ids]
        _circuit_label(doc, center, pic, ids, "{}: {} %".format(c["name"], _n(c["drop"])), colour)
    if pic.empty:
        pic.said.append(t("mep.ce.said.no_circuits"))
        return
    pic.legend = [(GOOD, t("mep.ce.legend.within")), (BAD, t("mep.ce.legend.drop"))]
    if expected:
        pic.said.append(t("mep.ce.said.expected"))


def _loads(doc, center, pic):
    for b in center.electric.boards:
        if b["guid"] and b["circuits"]:
            _write(center, pic, b["guid"], _middle(doc, b["guid"]), "{}: {} kW".format(
                b["name"], _n(sum(c["power"] for c in b["circuits"]) / 1000.0)), BAD)
    for b, c, ids in _circuits(center):
        colour = RAMP[_step(c["power"], LOADS)]
        pic.colours.update((g, colour) for g in ids)
        pic.points += [(center.pieces[g].storey, g, _middle(doc, g), colour) for g in ids]
        _circuit_label(doc, center, pic, ids, "{}: {} W".format(c["name"], _n(c["power"], 0)), RAMP[-1])
    if pic.empty:
        pic.said.append(t("mep.ce.said.no_circuits"))
        return
    pic.legend = _steps_legend(LOADS, "W")
    pic.said.append(t("mep.ce.said.loads"))


def _clashing(doc, center, pic):
    for c in center.clashes:
        colour = LEVEL_COLOURS[c.level]
        if LEVEL_COLOURS[gr.ERROR] != pic.colours.get(c.a):         # (the most serious of an element's)
            pic.colours[c.a] = colour
        storey = center.pieces[c.a].storey if c.a in center.pieces else getattr(doc.get(c.a), "storey", None)
        pic.points.append((storey, c.a, c.at, colour))
    pic.legend = [(LEVEL_COLOURS[level], t("mep.ce.level." + level)) for level in gr.LEVELS
                  if any(c.level == level for c in center.clashes)]
    if not center.clashes:
        pic.said.append(t("mep.ce.said.no_clashes"))
    pic.said.append(t("mep.ce.no_walls"))


_MAKE = {"state": _state, "joined": _joined, "loose": _loose, "flow": _flow, "flows": _flows, "pressure": _pressure,
         "slope": _slope, "drop": _drop, "loads": _loads, "clashes": _clashing}


def picture(doc, center, kind):
    """The Picture of one of PICTURES; nothing in it when it was not worked out (its `said` says what is missing)."""
    pic = Picture(kind)
    if kind in _MAKE:
        _MAKE[kind](doc, center, pic)
    return pic


# ---------------------------------------------------------------- the command

def _row_data(row):
    data = {"title": row.title, "elements": list(row.ids)}
    for key in ("n", "state", "storey", "level"):
        if getattr(row, key) not in (None, ""):
            data[key] = getattr(row, key)
    if row.length:
        data["length_m"] = round(row.length, 2)
    if row.rows:
        data["rows"] = [_row_data(r) for r in row.rows]
    return data


@command("doc.mep.overview", ("Centro MEP", "MEP Center"), "mep", read_only=True,
         params={"by": {"type": "string", "enum": list(BY), "default": "nets"}})
def _overview(doc, p, context):
    """Everything the installations are, as the «Centro MEP» panel lists it: by network and circuit (with what waits to be
    joined, what is badly placed, the clashes and what is still to be checked), or every element by discipline, system,
    storey, room, circuit, size, material or state — each line with its elements. Changes nothing."""
    center = read(doc)
    if not center.pieces:
        return {"rows": [], "words": t("mep.data.overview_none"), "lines": []}
    found = rows(doc, center, p["by"])
    return {"rows": [_row_data(r) for r in found], "words": ": " + summary(center), "lines": [
        "{}{}".format(r.title, " ({})".format(r.n) if r.n and p["by"] != "nets" else "") for r in found]}
