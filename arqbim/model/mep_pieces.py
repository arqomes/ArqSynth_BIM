"""(0.739) The networks' valves and other pieces put by the program (docs/ARQSYNTH_AUTOMEP.md §7-O; the request's §39): where the water is to
be shut off, what a storage heater, a pump and a tank have beside them, the stacks' cleanouts and cowls.

They stand on the pipes (ifc/pieces.py) and follow them. Which, and where, is a rule of the program — the usual practice, near what the
Portuguese regulation asks (DR 23/95, arts. 102 and 235), NOT read as another country's —, TO CONFIRM by the engineer:
- water: a valve where the water comes in; at the entry of each room with fixtures — on each pipe that only that room uses, cold and hot;
  before a WC's cistern, a washing machine, a dishwasher, a water heater, a tank, a pump; before a storage heater, after its valve, a check
  valve and a safety valve; after a pump a check valve and a valve, after a tank a valve;
- drains: on each stack a cleanout at its foot, by its highest branch and every 3 storeys between; a cowl on its open top.
What goes where a hand gets to it is put there first; what only fits higher up is told.

Kept as the other installations made one by one (mep_made.py): moved, changed or locked, a piece is the architect's."""

import math
from dataclasses import dataclass, field

import numpy as np

from ..core.appliances import HEATERS, PUMP, TANK
from ..core.mep import graph as gr
from ..core.mep import pieces as pc
from ..core.mep import vents
from ..i18n import lang, t
from ..ifc import pieces as ip
from . import drain_calc, mep, mep_sewer, water_calc
from . import mep_made as mm

STAMP = ip.STAMP
CLASSES = ("IfcValve", "IfcFlowMeter", "IfcPipeFitting", "IfcStackTerminal")
MACHINES = ("washing_machine", "dishwasher")
WHAT = ("all", "water", "drains", "none")
LOW, HIGH = 0.10, 2.10              # m over the floor: where a hand gets to a valve
EASY = (0.30, 1.80)                 # …and where it is at hand (TO CONFIRM)
CLEAN_AT = 0.60                     # m over the floor: a cleanout's height (TO CONFIRM)
STEP, GAP = 0.02, 0.012             # m: how finely a place is looked for along a pipe; between two pieces, one after another
IN_WALL = 0.30                      # m: a pipe this far outside a room, or nearer, is in its wall
IN_LINE = 0.05                      # m: the pieces of a stack are over one another within this


@dataclass
class Spot:
    """Where a piece goes: on which pipe."""
    pipe: str
    on: float                           # m from the pipe's start
    against: bool = False               # the water goes from the pipe's end to its start


@dataclass
class Plan:
    items: list = field(default_factory=list)           # [mep_made.Item]
    spots: list = field(default_factory=list)           # [Spot], one an item
    notes: list = field(default_factory=list)           # [(code, {…})]
    there: object = None
    options: dict = None
    same: dict = field(default_factory=dict)
    networks: int = 0                                   # looked at

    @property
    def nothing(self):
        return not self.items and not self.there.free

    @property
    def idle(self):
        return len(self.same) == len(self.items) and len(self.there.free) == len(self.items)


@dataclass
class Made:
    """What mep_made asks of a system made again."""
    fresh: list = field(default_factory=list)
    removed: list = field(default_factory=list)


@dataclass
class Stretch:
    """A pipe as it is gone along, one way or the other."""
    pipe: str
    a: np.ndarray                       # where it is gone in by
    way: np.ndarray
    length: float
    turned: bool                        # it is gone along from the pipe's end
    against: bool                       # the water goes from the pipe's end to its start
    ends: float                         # m at each end that a socket takes
    d: float

    def on(self, s):
        return self.length - s if self.turned else s


def kind_of(ifc, e):
    return ifc._params(e).get(ip.PIECE) if ifc.kind_of(e.GlobalId) == ip.KIND else None


def place(doc, o, e):
    p = doc.ifc.piece_params(o.id)
    x, y = p["handle"][:2]
    return (*map(float, p["at"]), math.degrees(math.atan2(y, x)) if math.hypot(x, y) > 0.1 else 0.0)


# ---------------------------------------------------------------- the way the water goes

def _flow(nodes, first, port):
    """{element: the place among its ports of the one the water comes in by}, from a network's entry on."""
    out, todo = {}, [(first, port)]
    while todo:
        g, k = todo.pop()
        if g in out or g not in nodes or nodes[g].kind == "equipment":
            continue
        out[g] = k
        todo += [p.to for j, p in enumerate(nodes[g].ports) if j != k and p.to]
    return out


class _Reader:
    """What a plan looks at, once."""

    def __init__(self, doc):
        from shapely.geometry import Polygon
        from ..verify import reader
        self.doc, self.ifc, self.nodes = doc, doc.ifc, mep.graph(doc).nodes
        facts = reader.read(doc)
        self.at = mep.room_finder(doc, facts)
        self.rooms = {g: (info["storey"], info.get("name") or "", Polygon(info["outline"], info["holes"]).buffer(0)) for g, info in facts.infos.items()}
        self.storeys = sorted(doc.storeys(), key=lambda s: s[2])
        self.lines = {}

    def line(self, g):
        if g not in self.lines:
            a, way, length = self.ifc._pipe_line(g)
            e = self.ifc.by_guid(g)
            d, room = max(self.ifc._size(e)), self.ifc.piece_room(g, pc.SHUTOFF)
            self.lines[g] = (a, way, length, d, room[0] - pc.half(pc.SHUTOFF, d) if room else length)
        return self.lines[g]

    def stretch(self, g, enters, up=False):
        """A pipe gone along the way the water goes in it — or, `up`, against it. enters: whether the water comes in by its start."""
        a, way, length, d, ends = self.line(g)
        turned = enters == up
        return Stretch(g, a + way * length if turned else a, -way if turned else way, length, turned, not enters, ends, d)

    def room_of(self, guid):
        o = self.doc.get(guid)
        box = o.mesh.bounds() if o is not None and getattr(o, "mesh", None) is not None else None
        if box is None:
            return None
        return self.at(o.storey, float(box[0][0] + box[1][0]) / 2, float(box[0][1] + box[1][1]) / 2)

    def floor(self, z):
        """The storey a height is on: (its GlobalId, its floor's height)."""
        found = [s for s in self.storeys if s[2] <= z + 0.05] or self.storeys[:1]
        return (found[-1][0], float(found[-1][2])) if found else (None, 0.0)

    def reachable(self, p, low=LOW, high=HIGH):
        return low <= p[2] - self.floor(p[2])[1] <= high + 1e-6

    def easy(self, p):
        return self.reachable(p, *EASY)

    def by_room(self, p, room):
        from shapely.geometry import Point
        storey, _name, outline = self.rooms[room]
        return self.floor(p[2])[0] == storey and outline.distance(Point(p[0], p[1])) <= IN_WALL

    def facing(self, p, way):
        """Which way a piece's handle looks there: into the room a pipe in a wall is by, away from the wall of one in a room; a level pipe's:
        up, when there is room over it for the hand."""
        from shapely.geometry import Point
        from shapely.ops import nearest_points
        if abs(way[2]) < 0.9:
            return None                                             # (up)
        here, storey = Point(p[0], p[1]), self.floor(p[2])[0]
        near = min(((outline.distance(here), g) for g, (home, _n, outline) in self.rooms.items() if home == storey), default=None)
        if near is None or near[0] > IN_WALL:
            return None
        outline = self.rooms[near[1]][2]
        if near[0] > 1e-6:
            q = nearest_points(outline, here)[0]
            y = (q.x - here.x, q.y - here.y)
        else:
            q = outline.exterior.interpolate(outline.exterior.project(here))
            y = (here.x - q.x, here.y - q.y)
        size = math.hypot(*y)
        return (y[0] / size, y[1] / size, 0.0) if size > 1e-6 else None


def _put(line, kinds, tests):
    """The first places along a line of stretches where these kinds go one after another: ([(stretch, m along it)], which of the tests they
    pass — the first that all of them can). None: there is none."""
    for n, test in enumerate(tests):
        out, at, k = [], 0.0, 0
        for kind in kinds:
            found = None
            while k < len(line) and found is None:
                one = line[k]
                half = pc.half(kind, one.d)
                s, last = max(at + half, one.ends + half), one.length - one.ends - half
                while s <= last + 1e-9 and found is None:
                    if test is None or test(one.a + one.way * s):
                        found = s
                    else:
                        s += STEP
                if found is None:
                    k, at = k + 1, 0.0
            if found is None:
                break
            out.append((line[k], found))
            at = found + pc.half(kind, line[k].d) + GAP
        if len(out) == len(kinds):
            return out, n
    return None


# ---------------------------------------------------------------- the water's

def _name(ifc, g):
    e = ifc.by_guid(g)
    return (e.Name or "") if e is not None else ""


def _water(read, out):
    doc, ifc, nodes = read.doc, read.ifc, read.nodes
    for net in water_calc.networks(doc):
        if net["why"] or net["entry"] is None or not net["pipes"]:
            if net["why"]:
                out.notes.append(("net_" + net["why"], {"system": net["system"]}))
            continue
        out.networks += 1
        first, k = net["entry"]
        ends = ifc.ports(first)
        at = ifc._placement_si(ends[k])[:3, 3]
        port = min(range(len(nodes[first].ports)), key=lambda j: math.dist(nodes[first].ports[j].at, at))
        flow, sets, enters = _flow(nodes, first, port), {}, {}
        for g, row in net["pipes"].items():                         # (from the entry on)
            if g in flow:
                sets.setdefault(frozenset((*row["fixtures"], *row["stations"])), []).append(g)
                start = read.line(g)[0]
                enters[g] = math.dist(nodes[g].ports[flow[g]].at, start) < 0.01
        system, kinds = net["system"], {f: water_calc._fixture_kind(ifc, f) for f in (*net["fixtures"], *net["stations"])}
        everything = frozenset(kinds)
        source = water_calc._fixture_kind(ifc, net["source"]) if net["source"] else None

        def place(these, line, room=None):
            tests = [read.easy, read.reachable, None]
            if room is not None:
                tests = [lambda p: read.easy(p) and read.by_room(p, room), lambda p: read.reachable(p) and read.by_room(p, room), lambda p: read.by_room(p, room), *tests]
            return _put(line, these, tests)

        def ask(why, these, line, serves=(), room=None):
            """These kinds on this line, the first the nearest to where it starts."""
            got = place(these, line, room)
            if got is None:
                out.notes.append(("no_general" if why == "general" else "no_room", {"why": why, "kinds": list(these), "serves": sorted(serves), "room": room, "system": system}))
                return
            for kind, (one, s) in zip(these, got[0]):
                p = one.a + one.way * s
                _add(read, out, kind, why, p, read.facing(p, one.way) or ifc.handle_way(one.way), Spot(one.pipe, one.on(s), one.against), {"s": system, "f": sorted(serves), "r": room or ""})
                if not read.reachable(p) and kind != pc.CHECK:
                    out.notes.append(("high", {"why": why, "kind": kind, "m": float(p[2] - read.floor(p[2])[1]), "serves": sorted(serves), "room": room,
                                               "system": system}))

        def down(these):
            return [read.stretch(g, enters[g]) for g in sets.get(frozenset(these), ())]

        def up(these):
            return [read.stretch(g, enters[g], up=True) for g in reversed(sets.get(frozenset(these), ()))]

        def each(group, room):
            """(0.748) Whether each fixture of a room is given its own valve, there being no good place for the room's: none at all — or only by the
            ceiling, in a room the water of others goes through, where each one's own is at hand."""
            at_hand = lambda got: got is not None and all(read.reachable(one.a + one.way * s) for one, s in got[0])      # noqa: E731
            got = place([pc.ROOM], down(group), room)
            if got is None or at_hand(got):
                return got is None
            half = lambda a, way, length, *_r: a + way * length / 2                          # noqa: E731
            through = any(read.by_room(half(*read.line(g)), room) for s, pipes in sets.items() if s > group for g in pipes)
            return through and all(at_hand(place([pc.SHUTOFF], down([f]), room)) for f in group if frozenset([f]) not in closed)

        closed = set()
        # where its water comes from
        if source is None and system == "cold":
            ask("general", [pc.SHUTOFF], down(everything), everything)
            closed.add(everything)
        elif source == PUMP:
            ask("pump", [pc.CHECK, pc.SHUTOFF], down(everything), [net["source"]])
            closed.add(everything)
        elif source == TANK:
            ask("tank", [pc.SHUTOFF], down(everything), [net["source"]])
            closed.add(everything)
        # what is shut off by itself
        for g, kind in sorted(kinds.items()):
            if kind in HEATERS and system == "cold":
                stored = HEATERS[kind][0] == "storage"
                ask("heater", [pc.SAFETY, pc.CHECK, pc.SHUTOFF] if stored else [pc.SHUTOFF], up([g]), [g])
            elif kind in (PUMP, TANK) or kind == "wc" or kind in MACHINES:
                ask({PUMP: "pump", TANK: "tank"}.get(kind, "fixture"), [pc.SHUTOFF], up([g]), [g])
            else:
                continue
            closed.add(frozenset([g]))
        # each room
        rooms, done = {f: read.room_of(f) for f in net["fixtures"]}, set()
        for group, pipes in sorted(sets.items(), key=lambda v: list(net["pipes"]).index(v[1][0])):
            here = {rooms.get(f) for f in group}
            if len(here) != 1 or None in here or group <= done or not group:
                continue
            done |= group
            if group in closed or group == everything and everything in closed or all(kinds[f] in HEATERS for f in group):
                continue
            room = here.pop()
            if len(group) > 1 and each(group, room):
                for f in sorted(group - {f for f in group if frozenset([f]) in closed}):
                    ask("room", [pc.SHUTOFF], down([f]), [f], room)
                continue
            ask("room", [pc.ROOM if len(group) > 1 else pc.SHUTOFF], down(group), group, room)
        lost = [f for f in net["fixtures"] if rooms.get(f) is None and frozenset([f]) not in closed]
        if lost:
            out.notes.append(("no_place", {"serves": sorted(lost), "system": system}))


def _add(read, out, kind, why, p, y, spot, data):
    at = tuple(round(float(v), 4) + 0.0 for v in p)
    angle = math.degrees(math.atan2(y[1], y[0])) if math.hypot(y[0], y[1]) > 0.1 else 0.0
    out.items.append(mm.Item(kind, read.ifc.storey_at(at[2]).GlobalId, at, angle, dict(data, w=why)))
    out.spots.append((spot, tuple(map(float, y))))


# ---------------------------------------------------------------- the drains'

def clean_storeys(storeys):
    """Of the storeys a stack takes water from (from the lowest up), those with a cleanout: the first, the last, every CLEAN_EVERY."""
    n = len(storeys)
    return [storeys[k] for k in sorted({*range(0, n, vents.CLEAN_EVERY), n - 1})] if n else []


def _drains(read, out):
    doc, ifc = read.doc, read.ifc
    levels = {g: float(z) for g, _n, z in read.storeys}
    for net in drain_calc.networks(doc):
        if net["why"] or not net["fixtures"]:
            continue
        out.networks += 1
        rows, checked = net["pipes"], mep_sewer.check(doc, net)
        for top in checked.tops:
            pieces = [g for g, row in rows.items() if row["upright"] and math.dist(read.line(g)[0][:2], top.at) < IN_LINE]
            fed = {doc.get(f).storey for f in rows[top.stack]["fixtures"] if doc.get(f) is not None}
            taken = []
            for storey in clean_storeys(sorted((s for s in fed if s in levels), key=levels.get)):
                best = None
                for g in sorted(pieces):
                    a, way, length, d, _ends = read.line(g)
                    room = ifc.piece_room(g, pc.CLEANOUT)
                    for on in np.arange(room[0], room[1] + 1e-9, STEP) if room else ():
                        p = a + way * on
                        over = float(p[2]) - levels[storey]
                        away = abs(over - CLEAN_AT)
                        if not LOW <= over <= HIGH or any(abs(float(p[2]) - z) < 2 * pc.half(pc.CLEANOUT, d) + GAP for z in taken):
                            continue
                        if best is None or away < best[0] - 1e-9:
                            best = (away, g, float(on), p, way)
                if best is None:
                    out.notes.append(("no_clean", {"serves": [top.stack], "storey": storey}))
                    continue
                _away, g, on, p, way = best
                taken.append(float(p[2]))
                y = read.facing(p, way) or ifc.handle_way(way)
                _add(read, out, pc.CLEANOUT, "stack", p, y, Spot(g, on), {"s": net["system"], "f": [], "r": ""})
        for top in (*checked.tops, *checked.vents):
            if top.top is not None and top.open_z is not None and (top.asked is None or top.open_z >= top.asked - 0.05):
                a, way, length, _d, _ends = read.line(top.top)
                on = length if way[2] > 0 else 0.0
                z = way if on else -way
                _add(read, out, pc.COWL, "stack", a + way * on, ifc.handle_way(z), Spot(top.top, on), {"s": net["system"], "f": [], "r": ""})
            elif top not in checked.vents:
                out.notes.append(("no_top", {"serves": [top.stack]}))


# ---------------------------------------------------------------- the plan and what is made of it

def plan(doc, options=None, **said):
    """The Plan of what these networks ask for. what: one of WHAT."""
    options = dict({"what": "all"}, **(options or {}), **said)
    out = Plan(options=options)
    out.there = mm.there(doc, SYSTEM)
    read = _Reader(doc)
    if options["what"] in ("all", "water"):
        _water(read, out)
    if options["what"] in ("all", "drains"):
        _drains(read, out)
    _leave_out(doc, out)
    words = {}
    for item in out.items:                                          # («Registo de corte 3»)
        base = t("mep.pc.kind." + item.kind)
        words[base] = words.get(base, 0) + 1
        item.name = "{} {}".format(base, words[base])
    out.same = mm.match(out.there, out.items)
    return out


def _leave_out(doc, out):
    """Not asked for again: what the architect put, moved or locked where the plan wants one of the kind, and what he deleted."""
    kept = [doc.ifc.piece_params(g) for g in (*out.there.locked, *out.there.by_hand, *out.there.theirs)]
    left = []
    for k, (item, (spot, _y)) in enumerate(zip(out.items, out.spots)):
        line = [p for p in kept if p and _alike(p["kind"], item.kind) and (p["pipe"] == spot.pipe or math.dist(p["at"], item.at) < 0.50)]
        gone = any(kind == item.kind and storey == item.storey and math.dist((x, y), item.at[:2]) < 0.05 for kind, storey, x, y in out.there.dropped)
        if line:
            kept.remove(line[0])
        if line or gone:
            left.append(k)
    out.items = [v for k, v in enumerate(out.items) if k not in left]
    out.spots = [v for k, v in enumerate(out.spots) if k not in left]
    if left:
        out.notes.append(("yours", {"n": len(left)}))


def _alike(a, b):
    return a == b or a in pc.SHUTS and b in pc.SHUTS


def apply(doc, found, label, sockets=None):
    """The pieces of a plan put in one undo step — with the project's fittings given their sockets, or made plain (sockets: None: as they
    are). (those made, those removed, how many fittings changed)."""
    detailing = sockets is not None and doc.ifc.pieces_detailed() is not bool(sockets)
    if found.idle and not detailing:
        return [], [], 0
    changed = []

    def build(ifc, item, k):
        spot, handle = found.spots[k]
        return ifc.add_pipe_piece(item.kind, spot.pipe, spot.on, item.name, lang(), spot.against, handle)

    def after(ifc, _guids):
        if detailing:
            changed.extend(ifc.detail_pieces(sockets))
    _all, fresh, gone = mm.make(doc, SYSTEM, found.there, found.items, found.options, label, build, after, changed=changed)
    return fresh, gone, len(changed)


SYSTEM = mm.register(mm.System("pieces", STAMP, CLASSES, kind_of, place, lambda doc, options: plan(doc, options),
                               lambda doc, found, label: Made(*apply(doc, found, label)[:2])))


# ---------------------------------------------------------------- as they are

@dataclass
class Report:
    fittings: list = field(default_factory=list)        # rows of model/schedules' "pipe_fittings"
    pieces: list = field(default_factory=list)          # …and of its "pipe_pieces"
    faults: list = field(default_factory=list)          # [(code, [ids])]
    detailed: bool = False


def for_system(key):
    """The kinds of piece that go on a pipe of this system."""
    return pc.WATER if key in ("cold", "hot") else pc.DRAIN if key in ("sewage", "waste") else pc.DRAIN[:1] if key == "rain" else ()


def system_name(key):
    from ..ifc.systems import SYSTEMS
    return SYSTEMS[key][2][0 if lang() == "pt" else 1] if key in SYSTEMS else ""


def fitting_words(p):
    """What a fitting is («Curva 45°», «Tê», «Forquilha 45°»), its sizes («Ø110 × Ø110 × Ø50»)."""
    sizes = [("Ø{:.0f}" if len(s) == 1 else "{:.0f}×{:.0f}").format(*s) for s in p["sizes"]]
    what = t("mep.pc.form." + p["form"])
    if p["form"] in ("bend", "wye"):
        what += " {:.0f}°".format(p["angle"])
    if p["form"] == "bend":
        sizes = sizes[:1]
    elif p["form"] in ("tee", "wye"):
        sizes = [sizes[0], sizes[-1]]
    return what, (" → " if p["form"] == "reducer" else " × ").join(sizes)


def fitting_rows(doc):
    """The fittings counted: a row for each network, piece, size and way of joining — dicts with "guid" (one of them), "guids",
    "system_name", "piece", "dn", "joint_name", "count"."""
    ifc, out = doc.ifc, {}
    for o in doc.objects.values():
        if not getattr(o, "is_bim", False) or o.ifc_class not in ("IfcPipeFitting", "IfcDuctFitting", "IfcCableCarrierFitting"):
            continue
        p = ifc.fitting_params(o.id)
        if p is None:
            continue
        what, size = fitting_words(p)
        key = ifc.system_of(o.id)
        system = system_name(key) or t("mep.pc.net." + ("duct" if o.ifc_class == "IfcDuctFitting" else "conduit" if o.ifc_class.startswith("IfcCable") else "pipe"))
        row = out.setdefault((system, what, size, p["joint"]), {
            "guid": o.id, "guids": [], "kind": "pipe_fittings", "name": what, "type": what, "storey": "", "system_name": system, "piece": what, "dn": size,
            "joint_name": t("mep.pc.joint." + p["joint"]) if p["joint"] else "", "count": 0})
        row["guids"].append(o.id)
        row["count"] += 1
    return [out[k] for k in sorted(out, key=lambda k: (k[0], k[1], len(k[2]), k[2], k[3] or ""))]


def _trees(doc):
    """[(water network, {pipe: the fixtures after it})]."""
    return [(net, {g: row["fixtures"] for g, row in net["pipes"].items()}) for net in water_calc.networks(doc) if not net["why"]]


def piece_rows(doc):
    """The pieces that stand on a pipe: dicts with "guid", "kind", "name", "piece", "system_name", "storey", "dn", "closes" (what has no water
    when it is shut), "closes_names", "pipe"."""
    ifc, out = doc.ifc, []
    after = {g: fixtures for _net, pipes in _trees(doc) for g, fixtures in pipes.items()}
    names = {g: n for g, n, _z in doc.storeys()}
    for e in ifc.pipe_pieces():
        g = e.GlobalId
        p = ifc.piece_params(g)
        closes = list(after.get(p["pipe"], ())) if p["kind"] in pc.SHUTS else []
        out.append({"guid": g, "kind": p["kind"], "name": e.Name or "", "type": t("mep.pc.kind." + p["kind"]), "piece": t("mep.pc.kind." + p["kind"]),
                    "system_name": system_name(ifc.system_of(g)), "storey": names.get(ifc.storey_of(g), ""), "dn": "Ø{:.0f}".format(p["size"]),
                    "closes": closes, "closes_names": ", ".join(getattr(doc.get(f), "name", "") for f in closes), "pipe": p["pipe"]})
    from .schedules import _natural
    return sorted(out, key=lambda r: (pc.KINDS.index(r["kind"]), _natural(r["name"]), r["guid"]))


def report(doc, fittings=True):
    """The Report of the project's pieces, whoever put them."""
    ifc, out = doc.ifc, Report(fitting_rows(doc) if fittings else [], piece_rows(doc))
    out.detailed = bool(ifc.pieces_detailed())
    on = {}
    for row in out.pieces:
        on.setdefault(row["pipe"], set()).add(row["kind"])
    loose = [row["guid"] for row in out.pieces if row["pipe"] is None]
    if loose:
        out.faults.append(("loose", loose))
    if not out.pieces:
        return out
    open_, bare = [], []
    for net, pipes in _trees(doc):
        for f in net["fixtures"]:
            path = {kind for g, fixtures in pipes.items() if f in fixtures for kind in on.get(g, ())}
            if not path & {pc.SHUTOFF, pc.ROOM}:
                open_.append(f)
            kind = water_calc._fixture_kind(ifc, f)
            if net["system"] == "cold" and kind in HEATERS and HEATERS[kind][0] == "storage" and pc.SAFETY not in path:
                bare.append(f)
    if open_:
        out.faults.append(("open", sorted(set(open_))))
    if bare:
        out.faults.append(("bare", sorted(bare)))
    shut = []
    for net in drain_calc.networks(doc):
        if net["why"] or not net["fixtures"]:
            continue
        for top in mep_sewer.check(doc, net).tops:
            near = [g for g in net["pipes"] if math.dist(ifc._pipe_line(g)[0][:2], top.at) < IN_LINE]
            if not any(pc.CLEANOUT in on.get(g, ()) for g in near):
                shut.append(top.stack)
    if shut:
        out.faults.append(("blocked", sorted(shut)))
    return out


# ---------------------------------------------------------------- one by hand, and the fittings' sockets

def add(doc, kind, pipe, label, on=None, near=None):
    """A piece put by hand on a pipe: `on` metres from its start, or nearest to a point; else half way. In one undo step. Its GlobalId."""
    from .document import IfcCommand
    ifc = doc.ifc
    a, way, length = ifc._pipe_line(pipe)
    if near is not None:
        on = float(np.dot(np.asarray(near, float) - a, way))
    room = ifc.piece_room(pipe, kind)
    if kind == pc.COWL:
        on = length if way[2] >= 0 else 0.0
    else:
        on = length / 2 if on is None or room is None else min(max(on, room[0]), room[1])
    read = _Reader(doc)
    against = False
    if kind in pc.WATER:
        for net in water_calc.networks(doc):
            if pipe in net["pipes"] and net["entry"] is not None:
                first, k = net["entry"]
                at = ifc._placement_si(ifc.ports(first)[k])[:3, 3]
                flow = _flow(read.nodes, first, min(range(len(read.nodes[first].ports)), key=lambda j: math.dist(read.nodes[first].ports[j].at, at)))
                against = pipe in flow and math.dist(read.nodes[pipe].ports[flow[pipe]].at, a) > 0.01
    p = a + way * on
    handle, made = read.facing(p, way), []
    n = 1 + sum(1 for e in ifc.pipe_pieces() if ifc._params(e).get(ip.PIECE) == kind)

    def action(model):
        made.append(model.add_pipe_piece(kind, pipe, on, "{} {}".format(t("mep.pc.kind." + kind), n), lang(), against, handle).GlobalId)
    doc.execute(IfcCommand(label, action, plan=False))
    doc.schedules_changed()
    return made[0]


def follow(doc, label):
    """The pieces the program put, brought to the networks as they are now (inside a command: one undo step): ([made], [removed])."""
    got = mm.follow(doc, SYSTEM.key, label)
    return (got[1].fresh, got[1].removed) if got is not None else ([], [])
