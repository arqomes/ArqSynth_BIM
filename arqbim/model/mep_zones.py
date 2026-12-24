"""(0.746) The technical zones of a project (docs/ARQSYNTH_AUTOMEP.md §7-T; rules: core/mep/zones.py; kept: ifc/tech_zones.py).

`zones` is what the networks' layouts go by: those drawn, those the program proposed, and the rooms that are a courette by their name, one over
another. `report` looks at the networks there are, whoever drew them, against them. `propose` finds the courettes the rooms with drains one over
another ask for — a place reserved, nothing built, nothing of the architecture changed — and, when one does not go in, says what is in its way and
by how much. Making the networks again is another order: a zone alone moves no pipe."""

import math
import re
import unicodedata
from dataclasses import dataclass, field, replace

import numpy as np
import shapely
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from ..core.mep import plumbing as pl
from ..core.mep import zones as zn
from ..i18n import t
from ..ifc import catalog
from . import autostructure as au
from . import mep
from .bim import IfcCommand
from .kept import Kept

_KEPT = Kept()
COLOURS = {"preferred": "#2e9d5b", "allowed": "#3d7fc4", "conditioned": "#e08a1e", "forbidden": "#d0342c", "reserved": "#8a4fc0", "must": "#c2187a"}   # the rules'
CALLED = re.compile(r"\b(cou?rett?es?|ductos?|dutos?|shafts?|prumadas?|risers?)\b")          # a room so called is a courette
LEAST_AREA = 0.01                   # m²
STANDING = 0.9                      # an upright pipe this much of a storey's height goes through it
# m, TO CONFIRM
FULL, ALMOST = 1.0, 0.70            # how much of a courette its pipes take: they do not go in; there is no room left
HANGS = 1.60                        # m over the floor: a pipe along a wall under this goes to a fixture
UNDER = 2.20                        # m free under what hangs in a ceiling's void
INSULATION = {"cold": 0.013, "hot": 0.020}
SPARE = 0.05                        # m: the room kept for one more pipe
DOOR, WINDOW = 0.80, 0.30           # m before them to be left clear
SAME = 0.60                         # m: two rooms' drains this near in plan are one over the other
TRIES = 12                          # places a courette fits in that are tried with the pipes, at the most
POWER = (0.60, 0.25)                # m: the electricity's and telecommunications' courette of a building of several dwellings
STRUCTURE = ("IfcColumn", "IfcBeam", "IfcFooting", "IfcPile")
IN_THE_WAY = ("fixture", "appliance", "cabinet")


# ---------------------------------------------------------------- what there is

def _plain(name):
    return "".join(c for c in unicodedata.normalize("NFD", str(name or "").lower()) if unicodedata.category(c) != "Mn")


def _levels(doc, building):
    """({storey: (its level, its height)}, the lowest level, the last ceiling)."""
    rows = sorted(((g, float(z)) for g, _n, z in doc.storeys()), key=lambda s: s[1])
    known = {s.key: (float(s.level), float(s.height)) for s in building.storeys}
    out = {}
    for k, (guid, z) in enumerate(rows):
        out[guid] = known.get(guid) or (z, rows[k + 1][1] - z if k + 1 < len(rows) and rows[k + 1][1] - z > 0.5 else 2.80)
    there = list(known.values()) or list(out.values())
    return out, min((z for z, _h in there), default=0.0), max((z + h for z, h in there), default=2.80)


def _called(building):
    """[zn.Zone] of the rooms that are courettes by their name, those one over another as one."""
    out = []
    for storey in building.storeys:
        for room in storey.rooms:
            if not CALLED.search(_plain(room.name)):
                continue
            poly = shapely.Polygon(room.outline).buffer(0)
            under = next((z for z in out if abs(z["high"] - storey.level) < 0.05 and z["poly"].intersection(poly).area > 0.5 * min(z["poly"].area, poly.area)), None)
            if under is None:
                out.append({"poly": poly, "low": float(storey.level), "high": float(storey.level + storey.height), "room": room, "storey": storey.key})
            else:
                both = under["poly"].intersection(poly)
                under.update(poly=max(getattr(both, "geoms", [both]), key=lambda g: g.area), high=float(storey.level + storey.height))
    return [zn.Zone(z["room"].key, z["room"].name, "shaft", "preferred", tuple(tuple(map(float, p[:2])) for p in z["poly"].exterior.coords[:-1]),
                    z["low"], z["high"], frozenset(), z["storey"], "all" if len(building.storeys) > 1 else "storey", "room") for z in out]


def zones(doc, building=None):
    """(zn.Zone, …) of a project, kept until it changes. building: autostructure's Read, when it is read already."""
    kept = _KEPT.get(doc)
    if kept is not Kept.MISS:
        return kept
    try:
        rows = doc.ifc.tech_zones()
    except (RuntimeError, AttributeError):              # (the IFC still being read)
        return ()
    if building is None:
        building = au.read(doc)
    out, levels = [], None
    if rows:
        levels, lowest, top = _levels(doc, building)
    for row in rows:
        level, height = levels.get(row["storey"], (lowest, top - lowest))
        low, high = zn.band(row["span"], level, height, lowest, top, row["own"])
        out.append(zn.Zone(row["guid"], row["name"], row["kind"], row["rule"], tuple(row["outline"]), low, high, frozenset(row["groups"]),
                           row["storey"] or "", row["span"], row["source"], row["own"]))
    return _KEPT.put(doc, tuple(out + _called(building)))


def by_id(doc, guid):
    return next((z for z in zones(doc) if z.id == guid), None)


def mine(doc):
    """The zones that are the project's own to change: no room among them."""
    return [z for z in zones(doc) if z.source != "room"]


def kind_name(kind):
    return t("mep.tz.kind." + kind)


def next_name(doc, kind, taken=()):
    names, n = {z.name for z in zones(doc)} | set(taken), 1
    while "{} {}".format(kind_name(kind), n) in names:
        n += 1
    return "{} {}".format(kind_name(kind), n)


# ---------------------------------------------------------------- changing them

def ring_of(points):
    """[(x, y)] of an outline that encloses something and does not cross itself, square corners kept; or None."""
    ring = [(float(p[0]), float(p[1])) for p in points or ()]
    ring = [p for k, p in enumerate(ring) if math.dist(p, ring[k - 1]) > 1e-4]
    if len(ring) < 3:
        return None
    poly = shapely.Polygon(ring)
    return ring if poly.is_valid and poly.area >= LEAST_AREA else None


def add(doc, outline, kind="shaft", rule=None, groups=(), name=None, storey=None, span=None, own=(0.0, 0.0), source="drawn", label=None):
    """A zone made, one undo step. Returns its GlobalId."""
    data = {"kind": kind, "rule": rule or zn.KINDS[kind][0], "groups": [g for g in zn.GROUPS if g in set(groups)], "span": span or zn.KINDS[kind][1],
            "own": [float(v) for v in own], "source": source}
    storey, name = storey or doc.active_storey, name or next_name(doc, kind)
    return doc.execute(IfcCommand(label or t("mep.cmd.zone_add"), lambda ifc: ifc.add_tech_zone(storey, outline, name, data), plan=False)).result


def change(doc, guid, outline=None, name=None, storey=None, label=None, **data):
    """What is said of a zone changed, one undo step; one the program proposed is the architect's from then on. Returns whether it changed."""
    zone = by_id(doc, guid)
    if zone is None or zone.source == "room":
        return False
    before = {"kind": zone.kind, "rule": zone.rule, "groups": [g for g in zn.GROUPS if g in zone.groups], "span": zone.span, "own": [float(v) for v in zone.own]}
    data = {k: ([g for g in zn.GROUPS if g in set(v)] if k == "groups" else [float(x) for x in v] if k == "own" else v)
            for k, v in data.items() if v is not None}
    same = all(before[k] == v for k, v in data.items()) and name in (None, zone.name) and storey in (None, zone.storey) and (
        outline is None or len(outline) == len(zone.outline) and all(math.dist(p, q) < 1e-4 for p, q in zip(outline, zone.outline)))
    if same:
        return False
    if name is None and data.get("kind", zone.kind) != zone.kind and re.fullmatch(re.escape(kind_name(zone.kind)) + r" \d+", zone.name):
        name = next_name(doc, data["kind"])                 # (its name was only its kind's and a number: it goes with it)
    data = dict(before, **data, source="drawn")
    doc.execute(IfcCommand(label or t("mep.cmd.zone_set"), lambda ifc: ifc.set_tech_zone(guid, storey, outline, name, data), plan=False))
    return True


def remove(doc, guids, label=None):
    """Zones taken away, one undo step. Returns how many."""
    there = [g for g in guids if any(z.id == g for z in mine(doc))]
    if there:
        doc.execute(IfcCommand(label or t("mep.cmd.zone_remove"), lambda ifc: ifc.remove_tech_zones(there), plan=False))
    return len(there)


# ---------------------------------------------------------------- the networks against them

@dataclass
class Fault:
    code: str
    level: str                          # "error" | "warning" | "note"
    zone: zn.Zone
    elements: list = field(default_factory=list)
    data: dict = field(default_factory=dict)


@dataclass
class Report:
    zones: tuple = ()
    faults: list = field(default_factory=list)
    inside: dict = field(default_factory=dict)          # {zone's id: {group: m}}
    upright: dict = field(default_factory=dict)         # {zone's id: how many pipes go up in it}
    filled: dict = field(default_factory=dict)          # {a courette's id: how much of it they take}
    pieces: int = 0                                     # what was looked at

    @property
    def problems(self):
        return [f for f in self.faults if f.level != "note"]


def pieces(doc):
    """[(id, group, a, b, its diameter)] of every straight pipe, duct and conduit whose network is known."""
    out, ifc, seen = [], doc.ifc, mep.graph(doc).nodes
    for g in sorted(seen):
        node = seen[g]
        if node.kind == "segment" and len(node.ports) == 2 and node.system in zn.GROUP_OF:
            out.append((g, zn.GROUP_OF[node.system], node.ports[0].at, node.ports[1].at, 2 * node.radius))
    conduits = [o.id for o in doc.objects.values() if getattr(o, "is_bim", False) and o.ifc_class == "IfcCableCarrierSegment"]
    if conduits:
        power = {g for c, _name in ifc.circuits() for g in ifc.circuit_conduits(c)}
        for g in sorted(conduits):
            try:
                a, b, _z = ifc.segment_params(g)
                d = float(max(ifc._size(ifc.by_guid(g))))
            except Exception:                           # noqa: BLE001 (another program's)
                continue
            out.append((g, "power" if g in power else "telecom", tuple(map(float, a)), tuple(map(float, b)), d))
    return out


def _uprights(found, zone):
    """[((x, y), group, diameter, [ids])] of the pipes that go up in a zone: the pieces one over another as one."""
    out = {}
    for g, group, a, b, d in found:
        if math.dist(a[:2], b[:2]) < 0.02 and abs(a[2] - b[2]) > 0.30 and max(a[2], b[2]) > zone.low and min(a[2], b[2]) < zone.high \
                and zone.polygon.buffer(1e-3).contains(Point(a[:2])):
            key = round(a[0], 2), round(a[1], 2)
            had = out.get(key)
            out[key] = (a[:2], group, max(d, had[2] if had else 0.0), (had[3] if had else []) + [g])
    return [out[k] for k in sorted(out)]


def _shadow(o):
    """What an element covers in plan (shapely)."""
    triangles = shapely.polygons(np.asarray(o.mesh.verts, float)[np.asarray(o.mesh.tris, int)][:, :, :2])
    return unary_union(triangles[shapely.area(triangles) > 1e-6])


def _things(doc, zone, wanted):
    """[(id, what it covers in plan)] of the elements `wanted`(o) says that are in a zone."""
    out, (x0, y0, x1, y1) = [], zone.polygon.bounds
    for o in sorted(doc.objects.values(), key=lambda o: str(o.id)):
        if not getattr(o, "is_bim", False) or getattr(o, "mesh", None) is None or not len(o.mesh.tris) or not wanted(o):
            continue
        lo, hi = o.mesh.bounds()
        if lo[0] > x1 or hi[0] < x0 or lo[1] > y1 or hi[1] < y0 or lo[2] > zone.high - 0.05 or hi[2] < zone.low + 0.05:
            continue
        plan = _shadow(o)
        if plan.intersection(zone.polygon).area > 2e-3:
            out.append((o.id, plan))
    return out


def report(doc):
    """The networks there are against the zones (a Report). Changes nothing."""
    there = zones(doc)
    out = Report(there)
    if not there:
        return out
    found = pieces(doc)
    out.pieces = len(found)
    lines = [p[:4] for p in found]
    passed = zn.passes(lines, there)
    by = {}
    for f in passed:
        row = by.setdefault((f.zone.id, f.group, f.rule), [f.zone, 0.0, []])
        row[1] += f.length
        row[2] += [f.id] if f.id not in row[2] else []
        inside = out.inside.setdefault(f.zone.id, {})
        inside[f.group] = inside.get(f.group, 0.0) + f.length
    for (_id, group, rule), (zone, m, ids) in by.items():
        if rule == "forbidden":
            out.faults.append(Fault("reserved" if zone.rule == "reserved" else "forbidden", "error", zone, ids, {"group": group, "m": m}))
        elif rule == "conditioned":
            code = "fire" if zone.kind == "fire" else "not_for" if zone.shaft else "conditioned"
            out.faults.append(Fault(code, "warning", zone, ids, {"group": group, "m": m}))
    for zone, group in zn.not_passed(there, lines):
        out.faults.append(Fault("not_passed", "warning", zone, [], {"group": group}))
    storeys = sorted((float(z), g) for g, _n, z in doc.storeys())
    shafts = [z for z in there if z.shaft]
    for zone in shafts:
        up = _uprights(found, zone)
        out.upright[zone.id] = len(up)
        groups = {u[1] for u in up}
        if up:
            share = out.filled[zone.id] = zn.filled(zone, [u[2] for u in up])
            ids = [g for u in up for g in u[3]]
            if share > ALMOST:
                out.faults.append(Fault("full" if share > FULL else "almost_full", "error" if share > FULL else "warning", zone, ids,
                                        {"p": 100.0 * share, "n": len(up)}))
            if "gas" in groups and len(groups) > 1:
                out.faults.append(Fault("gas_together", "warning", zone, [g for u in up if u[1] == "gas" for g in u[3]]))
            if groups & {"power", "telecom"} and groups & {"water", "drains", "rain"}:
                out.faults.append(Fault("wet_and_power", "warning", zone, [g for u in up if u[1] in ("power", "telecom") for g in u[3]]))
        stands = _things(doc, zone, lambda o: o.ifc_class in STRUCTURE)
        if stands:
            out.faults.append(Fault("structure", "error", zone, [g for g, _p in stands]))
        slabs = [g for g, _p in _things(doc, zone, lambda o: o.ifc_class == "IfcSlab")]
        if slabs:
            out.faults.append(Fault("slabs", "note", zone, slabs, {"n": len(slabs)}))
    drains = [p for p in found if p[1] == "drains" and math.dist(p[2][:2], p[3][:2]) < 0.02]
    if any(z.takes("drains") for z in shafts):
        _off_shaft(out, drains, shafts, storeys)
    for zone in there:
        if zone.kind == "access":
            stands = _things(doc, zone, lambda o: o.ifc_class.startswith(("IfcFurni", "IfcSystemFurni")) or doc.ifc.kind_of(o.id) in IN_THE_WAY)
            if stands:
                out.faults.append(Fault("blocked", "warning", zone, [g for g, _p in stands]))
        if zone.kind == "ceiling":
            _under(out, zone, found, storeys)
    rank = {"error": 0, "warning": 1, "note": 2}
    out.faults.sort(key=lambda f: rank[f.level])
    return out


def _off_shaft(out, drains, shafts, storeys):
    """The stacks that go up beside a courette they might be in."""
    told = {}
    for g, _group, a, b, _d in drains:
        low, high = sorted((a[2], b[2]))
        level = max((z for z, _s in storeys if z < high - 0.5), default=None)
        above = next((z for z, _s in storeys if level is not None and z > level + 0.5), None)
        if level is None or high - low < STANDING * min((above - level) if above is not None else 2.4, 2.6):
            continue                                    # (a fixture's own drop)
        able = [z for z in shafts if z.takes("drains") and z.between(low, high)]
        near = min(able, key=lambda z: (z.polygon.distance(Point(a[:2])), z.id), default=None)
        if near is None:
            continue
        away = near.polygon.distance(Point(a[:2]))
        if 1e-3 < away <= zn.SHAFT_BY and not any(z.polygon.buffer(1e-3).contains(Point(a[:2])) for z in able):
            told.setdefault((round(a[0], 2), round(a[1], 2)), (near, away, []))[2].append(g)
    for near, away, ids in told.values():
        out.faults.append(Fault("off_shaft", "warning", near, ids, {"m": away}))


def _under(out, zone, found, storeys):
    """How much is free under what hangs in a ceiling's void: not what goes down to a fixture, nor along the wall it is on."""
    floor = max((z for z, _g in storeys if z < zone.low - 0.5), default=None)
    if floor is None:
        return
    low, ids = zone.low, []
    for g, _group, a, b, d in found:
        if math.dist(a[:2], b[:2]) < 0.02 or min(a[2], b[2]) > zone.high or min(a[2], b[2]) < floor + HANGS:
            continue
        if LineString([a[:2], b[:2]]).intersection(zone.polygon.buffer(-0.01)).length > 0.05:
            under = min(a[2], b[2]) - d / 2
            if under < low - 1e-6:
                low, ids = under, ids + [g]
    if low - floor < UNDER - 1e-6:
        out.faults.append(Fault("low", "warning", zone, ids, {"m": low - floor, "least": UNDER}))


# ---------------------------------------------------------------- the courettes that would do

@dataclass
class Proposal:
    """A courette the building asks for, made or not."""
    what: str                           # "water" | "power"
    rooms: list                         # [(a room's name, its storey's)]
    storeys: int = 0                    # how many it goes through
    size: tuple = (0.0, 0.0)
    outline: list = None                # None: it does not go in
    hits: list = field(default_factory=list)            # [(storey's name, what is in its way, m)]
    through: list = field(default_factory=list)         # [(storey's name, a room it goes through that is lived in)]
    name: str = ""


@dataclass
class Proposals:
    made: list = field(default_factory=list)            # [Proposal]
    already: list = field(default_factory=list)         # [zone] the courettes there are already
    ground_only: int = 0                                # groups of rooms on the lowest storey alone
    old: list = field(default_factory=list)             # the program's own, not changed, to be made again
    storeys: int = 0
    any: bool = False                                   # whether anything has drains at all

    @property
    def fits(self):
        return [p for p in self.made if p.outline is not None]


def _outer(key):
    return float(max(catalog.BY_KEY[key].profile[:2]))


def _in_way(doc, building, rooms):
    """{storey's place: [(polygon, what, cost, whether it stops it)]} for zones.place. rooms: [pl.Room] of the whole building."""
    from . import mep_water as mw
    out = {k: [] for k in range(len(building.storeys))}
    beams, stands = mw._beams(doc), []
    for o in sorted(doc.objects.values(), key=lambda o: str(o.id)):
        if not getattr(o, "is_bim", False) or getattr(o, "mesh", None) is None or not len(o.mesh.tris):
            continue
        kind = "column" if o.ifc_class == "IfcColumn" else "fixture" if doc.ifc.kind_of(o.id) in IN_THE_WAY else None
        if kind:
            lo, hi = o.mesh.bounds()
            stands.append((mw.hull_of(o).buffer(0.01, join_style=2), float(lo[2]), float(hi[2]), kind))
    for k, storey in enumerate(building.storeys):
        low, high = storey.level, storey.level + storey.height
        for wall in storey.walls:
            to_floor = {tuple(np.round(o, 3)) for o in mw._to_the_floor(doc.ifc, wall, storey.level)}
            for x0, x1 in wall.openings:
                door = tuple(np.round((x0, x1), 3)) in to_floor
                strip = mw._strip(wall, x0, x1, wall.thickness / 2 + (DOOR if door else WINDOW))
                out[k].append((strip, "door" if door else "window", 40.0, True))
        out[k] += [(p, what, 60.0 if what == "column" else 15.0, True) for p, a, b, what in stands
                   if a < high - 0.05 and b > low + (0.005 if what != "column" else 0.05)]         # (a shower's base is a few centimetres high)
        out[k] += [(strip, "beam", 60.0, True) for strip, bottom, top in beams if bottom < high and top > low + 0.05]
        out[k] += [(mw._polygon(ring), "stair", 80.0, True) for v in building.voids if v.base < high and v.top > low for ring in v.rings]
    for room in rooms:
        if room.use in pl.LIVING:
            out[room.storey].append((mw._polygon(room.outline), room.name, 6.0, False))
    return out


def _spot(plans, within, met, shapes, towards, served=None):
    """(the best zn.Spot, the size it is of) for a courette of one of these sizes, the first preferred (in two rows: the water in front of the
    stack, out of the way of the branches that come to it along the wall): of those that fit, the first that serves
    the most (`served`: how many rooms one there does; `served.all`, all there are), else the one with the least in its way."""
    found = []
    for k, (along, deep) in enumerate(shapes):
        for n, spot in enumerate(zn.place(plans, within, met, along, deep, towards)):
            if spot.fits or not n:
                found.append(((not spot.fits, spot.cost + 0.3 * k, k, n), spot, (along, deep)))
    found.sort(key=lambda f: f[0])
    if not found:
        return None, shapes[0]
    best = None
    for _rank, spot, size in [f for f in found if f[1].fits][:TRIES] if served is not None else ():
        n = served(spot)
        if best is None or n > best[0]:
            best = (n, spot, size)
        if n >= served.all:
            break
    return (best or found[0])[1:]


class _Served:
    """How many of a group's rooms would take their drains to a courette in a Spot: asked of the layout itself."""

    def __init__(self, rooms, levels, there, mine, top):
        self.rooms, self.levels, self.there, self.mine, self.all, self.top = rooms, levels, there, mine, len(mine), top

    def __call__(self, spot):
        return sum(z == "?" for r, z in _taken_to(self.rooms, self.levels, self.there + [_courette("?", spot.outline, self.top)]).items() if r in self.mine)


def _courette(key, outline, top):
    """A courette not made yet, as the layout takes it, up to the height `top`."""
    return zn.Zone(key, key, "shaft", "preferred", tuple(outline), -math.inf, top, frozenset(GROUPS_OF["water"]), span="all")


def _taken_to(rooms, levels, courettes):
    """{room's id: the id of the courette its drains would go down in}."""
    found, of = pl.stacks(rooms, [replace(v, tech=tuple(courettes)) for v in levels], every=True)
    return {r: found[k].shaft for r, k in of.items() if found[k].shaft}


def proposals(doc):
    """The Proposals of a project as it is: what would be made, nothing made."""
    from . import mep_water as mw
    out, building = Proposals(), au.read(doc)
    out.storeys = len(building.storeys)
    if not building.storeys:
        return out
    there = mw.read(doc, "all")
    levels = [replace(v, tech=()) for v in there.levels]          # (where the pipes would go up by themselves)
    groups, _of = pl.stacks(there.rooms, levels, every=True)
    by_room, names = {r.id: r for r in there.rooms}, [s.name for s in building.storeys]
    out.any, out.old = bool(groups), [z for z in zones(doc) if z.source == "proposed"]
    standing = [z for z in zones(doc) if z.source != "proposed"]
    plans = {}                                          # storey -> [(room, its plan)]
    for r in there.rooms:
        plans.setdefault(r.storey, []).append((r, mw._polygon(r.outline)))
    met, taken = _in_way(doc, building, there.rooms), []
    for z in standing:                                  # (another zone that says no; a courette that is another network's)
        for k, s in enumerate(building.storeys):
            if z.between(s.level, s.level + s.height) and (z.rule_for("drains") == "forbidden" or z.shaft):
                met[k].append((z.polygon, z.name, 40.0, True))
    roof = max(s.level + s.height for s in building.storeys) + 1.0
    had_already, water = [z for z in standing if z.shaft and z.takes("drains")], []
    for group in groups:
        rooms = [by_room[r] for r in group.rooms if r in by_room]
        top = max(r.storey for r in rooms)
        if top == 0:
            out.ground_only += 1
            continue
        had = [z for z in zn.shafts(standing, "drains", levels[0].z, levels[top].z + 2.0) if z.polygon.distance(Point(group.at)) <= zn.SHAFT_FAR]
        if had:
            out.already += [z for z in had[:1] if z not in out.already]
            continue
        if water:                                       # (one of those proposed takes them all: no other)
            goes = _taken_to(there.rooms, levels, had_already + [_courette(str(k), p.outline, roof) for k, p in enumerate(water)])
            if all(r.id in goes for r in rooms):
                for r in rooms:
                    if goes[r.id].isdigit() and (r.name, names[r.storey]) not in water[int(goes[r.id])].rooms:
                        water[int(goes[r.id])].rooms.append((r.name, names[r.storey]))
                continue
        asked = {s for r in rooms for f in r.fixtures for s in f.asks}
        pipes = [_outer(mw.STACK)] + [_outer(mw.PIPE) + 2 * INSULATION[s] for s in ("cold", "hot") if s in asked] + [SPARE]
        own = {k: unary_union([p for r, p in plans.get(k, ()) if r in rooms]) for k in range(top + 1) if any(r.storey == k for r in rooms)}
        within = {k: own.get(k) or unary_union([p for _r, p in plans.get(k, ())]) for k in range(top + 1)}
        every = within[0]
        for k in range(1, top + 1):
            every = every.intersection(within[k])
        towards = []                                    # (the drains of its rooms, one of those one over another)
        for r in sorted(rooms, key=lambda r: -r.storey):
            ask = [f.at for f in r.fixtures if "sewage" in f.asks] or [f.at for f in r.fixtures if "waste" in f.asks]
            if ask and all(min(math.dist(p, q) for p in ask for q in one) > SAME for one in towards):
                towards.append(ask)
        found, size = _spot([every, *own.values()], within, {k: met[k] + [(p, "shaft", 40.0, True) for p in taken] for k in within},
                            zn.sizes(pipes)[::-1], towards, _Served(there.rooms, levels, had_already + [_courette(str(k), p.outline, roof)
                                                                                                  for k, p in enumerate(water)], {r.id for r in rooms}, roof))
        one = Proposal("water", [(r.name, names[r.storey]) for r in rooms], top + 1, size)
        if found is not None:
            one.through = [(names[k], what) for k, what in found.through if what not in {r.name for r in rooms}]
            if found.fits:
                one.outline = found.outline
                water.append(one)
                taken.append(shapely.Polygon(found.outline).buffer(0.05, join_style=2))
            else:
                one.hits = _told(found.hits, names)
        out.made.append(one)
    _for_power(doc, out, plans, met, taken, names, standing, levels)
    used = {z.name for z in standing}
    for one in out.fits:
        n = 1
        while "{} {}".format(kind_name("shaft"), n) in used:
            n += 1
        one.name = "{} {}".format(kind_name("shaft"), n)
        used.add(one.name)
    return out


def _told(hits, names):
    """[(storey's name, what, m)], the worst of each thing on each storey."""
    out = {}
    for k, what, m in hits:
        out[k, what] = max(out.get((k, what), 0.0), m)
    return [(names[k], what, m) for (k, what), m in sorted(out.items(), key=lambda i: (i[0][0], -i[1]))]


def _for_power(doc, out, plans, met, taken, names, standing, levels):
    """The electricity's and telecommunications' own courette, when several dwellings one over another share the stairs: in the common circulation."""
    from . import mep_electric as me
    if len(names) < 2 or any(z.takes("power") and not z.takes("water") for z in standing if z.shaft):
        return
    seen = me.read(doc, None)
    units = {r.unit for r in seen.rooms if r.unit and not r.unit.startswith("@")}
    if len(units) < 2:
        return
    commons = {r.id for r in seen.rooms if r.unit == me.COMMON and r.use in ("circulacao", "entrada", "escada")}
    own = {k: unary_union([p for r, p in rows if r.id in commons]) for k, rows in plans.items() if any(r.id in commons for r, _p in rows)}
    if len(own) < len(names):
        return
    every = own[0]
    for k in range(1, len(names)):
        every = every.intersection(own[k])
    if every.is_empty:
        return
    at = every.representative_point()
    found, size = _spot([every], own, {k: met[k] + [(p, "shaft", 40.0, True) for p in taken] for k in own}, [POWER], [[(at.x, at.y)]])
    one = Proposal("power", [(r.name, names[k]) for k, rows in sorted(plans.items()) for r, _p in rows if r.id in commons], len(names), size)
    if found is not None and found.fits:
        one.outline = found.outline
    elif found is not None:
        one.hits = _told(found.hits, names)
    out.made.append(one)


GROUPS_OF = {"water": ("water", "drains"), "power": ("power", "telecom")}


def apply(doc, found):
    """The courettes that fit made, the program's old ones that nobody changed taken away: one undo step. Returns [their GlobalIds]; [] and no step
    when they are there already."""
    old = {(z.name, tuple((round(x, 3), round(y, 3)) for x, y in z.outline), z.groups) for z in found.old}
    new = {(p.name, tuple((round(x, 3), round(y, 3)) for x, y in p.outline), frozenset(GROUPS_OF[p.what])) for p in found.fits}
    if old == new:
        return []
    storey = min(doc.storeys(), key=lambda s: s[2])[0] if not au.read(doc).storeys else au.read(doc).storeys[0].key

    def make(ifc):
        ifc.remove_tech_zones([z.id for z in found.old])
        return [ifc.add_tech_zone(storey, p.outline, p.name, {"kind": "shaft", "rule": "preferred", "groups": list(GROUPS_OF[p.what]), "span": "all",
                                                             "own": [0.0, 0.0], "source": "proposed"}) for p in found.fits]
    return doc.execute(IfcCommand(t("mep.cmd.zone_propose"), make, plan=False)).result


# ---------------------------------------------------------------- what the program sees by itself

def seen(doc):
    """[(what, how many, whether the networks keep off it or like it)] of what the layouts already go by, with no zone: told in the panel."""
    building = au.read(doc)
    rooms = [r for s in building.storeys for r in s.rooms]
    from . import mep_water as mw
    out = [("corridors", sum(r.use in mw.WAYS for r in rooms)), ("living", sum(r.use in pl.LIVING for r in rooms)),
           ("stairs", sum(v.kind != "elevator" for v in building.voids)), ("lifts", sum(v.kind == "elevator" for v in building.voids)),
           ("bearing", sum(mep._bearing(doc, w.key) for s in building.storeys for w in s.walls)), ("columns", len(building.boxes)),
           ("beams", len(mw._beams(doc)))]
    return [(what, n) for what, n in out if n]
