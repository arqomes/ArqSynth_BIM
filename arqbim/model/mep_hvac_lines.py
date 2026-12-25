"""(0.754) The refrigerant pipes, the condensate's and the extractors' ducts on a project (docs/ARQSYNTH_AUTOMEP.md §7-Y): the building read as
core/mep/space.py's bodies — walls, slabs, beams, doors and windows, rooms and the voids over their ceilings, what stands or hangs there and
the other installations' pipes —, each line of core/mep/hvac_lines.py found its way through them, one after another, and laid with the
program's own pipes, bends and tees.

They are made with the units they join (model/mep_hvac.py), in the same undo step, and carry the same mark as the water's: a line the
architect locked, changed or drew on stays whole. Nothing is cut in the building: what a line goes through is told."""

import hashlib
import json
import math
import weakref
from dataclasses import dataclass, field, replace

import numpy as np
import shapely
from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union

from ..core.mep import graph as gr
from ..core.mep import hvac as hv
from ..core.mep import hvac_lines as hl
from ..core.mep import sewer as sw
from ..core.mep import space as sp
from ..core.mep import zones as zn
from ..ifc import catalog
from ..ifc.equipment import EQUIPMENT, frame
from ..ifc.terminals import FACE, NECK
from . import autostructure as au
from . import mep
from . import mep_electric as me
from . import mep_loads as ml
from . import mep_made as mm
from . import mep_water as mw

LAID = "AutoMEPClimaRede"           # the building's: the lines last laid — {"of": [[its kind, its unit, its signature, how many pipes, how many ends joined]],
#                                     "gone": [[kind, unit]] those the architect deleted, "failed": [[kind, unit, signature]] those that did not go in}
SYSTEMS = ("refrigerant_liquid", "refrigerant_gas", "condensate", "exhaust")
CLASSES = ("IfcPipeSegment", "IfcPipeFitting", "IfcDuctSegment", "IfcDuctFitting")
SEGMENTS, FITTINGS = CLASSES[0::2], CLASSES[1::2]
INDOOR, OUTDOOR, EXTRACTOR = "split_wall", "outdoor_unit", "extractor"
STUB = 0.015                        # m of a copper pipe left between two of its bends, by an outdoor unit
AROUND = 60.0                       # m: how far round the building it is looked
ODD = 1.3e-4                        # m added before a place is rounded to the millimetre: many are on half ones, that go either way
EDGE = 0.10                         # m of a slab's or a wall's height that is not looked at
# what is no body in a line's way, or is looked at apart
PASSED = ("IfcWall", "IfcDoor", "IfcWindow", "IfcSlab", "IfcRoof", "IfcCovering", "IfcSpace", "IfcSpatialZone", "IfcSite", "IfcBuilding",
          "IfcGeographicElement", "IfcAnnotation", "IfcOpeningElement", "IfcVirtualElement", "IfcGrid", "IfcReinforcing", "IfcSurfaceFeature")


@dataclass
class End:
    """A unit as it will be."""
    key: object                     # its GlobalId, or its place among those to be made
    kind: str
    at: tuple                       # (x, y, z) as mep_made has it
    angle: float = 0.0
    storey: str = ""
    size: float = 0.0               # kW
    flow: float = 0.0               # m³/h
    mate: object = None             # an indoor unit's outdoor one: its key
    guid: str = None                # when it is there already
    busy: set = field(default_factory=set)      # its connections joined to a line that stays

    def port(self, name):
        """((x, y, z), the way out of it) of one of its connections."""
        if self.kind == EXTRACTOR:
            return (float(self.at[0]), float(self.at[1]), float(self.at[2]) + FACE + NECK), (0.0, 0.0, 1.0)
        spot, way = next((p[1], p[2]) for p in EQUIPMENT[self.kind][3] if p[0] == name)
        m = frame(np.asarray(self.at, float), self.angle)
        return tuple(map(float, (m @ np.array((*spot, 1.0)))[:3])), tuple(float(v) + 0.0 for v in m[:3, :3] @ np.asarray(way, float))

    def box(self, x0, x1, y0, y1):
        m = frame(np.asarray(self.at, float), self.angle)
        return shapely.Polygon([tuple((m @ np.array((x, y, 0.0, 1.0)))[:2]) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))])

    def body(self, grow):
        if self.kind == EXTRACTOR:
            return Point(*self.at[:2]).buffer(0.08 + grow, 4), self.at[2] - grow, self.at[2] + FACE + NECK
        long, deep, tall = EQUIPMENT[self.kind][1]
        return self.box(-long / 2 - grow, long / 2 + grow, -deep / 2 - grow, deep / 2 + grow), self.at[2] - grow, self.at[2] + tall + grow


@dataclass
class Plan:
    lines: list = field(default_factory=list)       # [hl.Line]
    left: dict = field(default_factory=dict)        # {(what, unit's key): (why, {…})}
    free: list = field(default_factory=list)        # the pipes, ducts and fittings that may be made again
    pipes: list = field(default_factory=list)       # …the pipes and ducts among them
    held: dict = field(default_factory=dict)        # {unit: "locked" | "by_hand" | "theirs"} those that go with a line that stays
    still: set = field(default_factory=set)         # {(kind, unit's GlobalId)} the lines that are locked, just as they were laid
    asleep: set = field(default_factory=set)        # …their pieces
    pinned: set = field(default_factory=set)        # the pieces of every line of ours that stays, locked or changed
    rows: list = field(default_factory=list)        # LAID's of the lines that stay
    gone: list = field(default_factory=list)        # [(kind, unit's GlobalId)] the lines the architect deleted
    failed: dict = field(default_factory=dict)      # {(kind, unit's key): its signature} those that did not go in
    signs: dict = field(default_factory=dict)       # {(kind, unit's key): its signature}
    guids: dict = field(default_factory=dict)       # {unit's key: its GlobalId} of the units that are there already
    crossed: dict = field(default_factory=dict)     # {"walls" | "bearing" | "slabs": how many are gone through}
    kept: dict = field(default_factory=dict)        # {a line's place in `lines`: its row of LAID} of those there already as they would be made


class NoRoom(Exception):
    """A line does not go in: nothing of it stays."""

    def __init__(self, line):
        super().__init__(line)
        self.line = line


# ---------------------------------------------------------------- the lines there are

def networks(doc):
    """[(gr.Network, "free" | "locked" | "by_hand" | "theirs")] of the air conditioning's lines, whoever made them."""
    states = {members[0]: state for members, state in mw.made(doc)}
    return [(net, next((states[g] for g in net.members if g in states), "theirs")) for net in mep.graph(doc).networks
            if any(s in SYSTEMS for s in net.systems)]


def owner(ifc, guid):
    """(kind, unit) of the line a piece was made for, or None."""
    of = (mw.stamp_of(ifc, ifc.by_guid(guid)) or {}).get("l")
    return tuple(of) if of else None


def read(doc):
    """A Plan with what there is, nothing laid yet; {unit: {the connections with a line that stays}}."""
    out, busy, nodes, nets = Plan(), {}, mep.graph(doc).nodes, networks(doc)
    two = lambda net: frozenset(g for g, _k, _m in net.equipment) if (net.system or "").startswith("refrigerant") else None      # noqa: E731
    stays = {two(net): state for net, state in nets if state != "free" and two(net)}
    drawn, moved = {owner(doc.ifc, g) for net, _state in nets for g in net.members}, set()
    levels = {g: float(z) for g, _n, z in doc.ifc.storeys()}
    for net, state in nets:
        state = stays.get(two(net), state) if state == "free" else state        # (one of the two pipes stays: so does the other)
        if state == "free":
            out.free += net.members
            out.pipes += [g for g in net.members if nodes[g].kind == "segment"]
            continue
        mine = {owner(doc.ifc, g) for g in net.members}
        if state != "locked" or None in mine or any(nodes[g].kind == "segment" and mw._moved(
                doc.ifc, g, mw.stamp_of(doc.ifc, doc.ifc.by_guid(g)), levels) for g in net.members):
            moved |= mine
        out.still |= mine
        out.asleep.update(net.members)
        out.pinned.update(g for g in net.members if owner(doc.ifc, g) is not None)
        for g, k, _member in net.equipment:
            out.held[g] = state
            port = nodes[g].ports[k]
            busy.setdefault(g, set()).add(_name(nodes[g], port))
    held, out.still = out.still, out.still - moved - {None}
    out.asleep = {g for g in out.asleep if owner(doc.ifc, g) in out.still}
    of = laid(doc.ifc)
    out.rows = [x for x in of.get("of") or () if (x[0], x[1]) in held]
    out.gone = [(kind, g) for kind, g in of.get("gone") or () if ifc_has(doc, g)]
    for kind, g, *_rest in of.get("of") or ():          # (laid, its unit still there, and nothing of it any more)
        if ifc_has(doc, g) and (kind, g) not in out.gone and (kind, g) not in drawn and not _joined(doc.ifc, g, FIRST[kind]):
            out.gone.append((kind, g))
    return out, busy


FIRST = {hl.PAIR: ("liquid", "gas"), hl.DRAIN: ("condensate",), hl.DUCT: ("1",)}


def ifc_has(doc, guid):
    return doc.get(guid) is not None


def _joined(ifc, guid, names):
    return any(ifc.connected(p) is not None for p in ifc.ports(guid) if (p.Name or "1") in names)


def _name(node, port):
    return {"refrigerant_liquid": "liquid", "refrigerant_gas": "gas", "condensate": "condensate"}.get(port.system, "1")


# ---------------------------------------------------------------- the building

@dataclass
class _Solid:
    """What is in the way, not yet grown nor priced."""
    what: str
    ring: object
    low: float
    high: float
    axis: int = None                # a wall's: the building's axis it goes along; None: neither
    bearing: bool = False
    data: object = None
    guid: str = ""


class Building:
    """The building as its lines find it, read once for a plan."""

    def __init__(self, doc, shell, found, roof, skip):
        """shell: mw.Read; found: me.Read; roof: (the flat roof in plan, its z), or None; skip: what will not be there."""
        self.doc, self.shell, self.found, self.roof = doc, shell, found, roof
        self.angle, self.skip = shell.angle, set(skip)
        self.storeys = au.read(doc).storeys
        self.solids, self.slabs, self.voids = [], [], {}
        self.heights = {k: [] for k in hl.KINDS}
        self.points = {k: [] for k in hl.KINDS}
        self.street = next((s.level for s in self.storeys if s.level >= -mw.STREET), self.storeys[0].level)
        self.base = next(k for k, s in enumerate(self.storeys) if s.level >= self.street - 1e-6)
        whole = unary_union(shell.prints)
        x0, y0, x1, y1 = whole.bounds
        self.around = box(x0 - AROUND, y0 - AROUND, x1 + AROUND, y1 + AROUND)
        self._walls()
        self._things()
        self._rooms()
        self._outside()

    def add(self, *a, **k):
        self.solids.append(_Solid(*a, **k))

    def _axis(self, a, b):
        d = np.subtract(b[:2], a[:2])
        turn = (math.degrees(math.atan2(d[1], d[0]) - self.angle)) % 180.0
        return 0 if min(turn, 180.0 - turn) < 0.5 else 1 if abs(turn - 90.0) < 0.5 else None

    def _walls(self):
        doc, ifc, seen = self.doc, self.doc.ifc, set()
        for s in self.storeys:
            for w in s.walls:
                o, long = doc.get(w.key), math.dist(w.a, w.b)
                if o is None or w.key in seen or long < 1e-6:
                    continue
                seen.add(w.key)
                lo, hi = me._bounds(o)
                axis = self._axis(w.a, w.b)
                self.add("wall", (w, long), float(lo[2]), float(hi[2]), axis, mep._bearing(doc, w.key), guid=w.key)
                element = ifc.by_guid(w.key)
                m = ifc._placement_si(element)
                for opening, a, b in ifc._openings_along(element):
                    if b - a > 0.05 and not ifc.is_structure_cut(opening):
                        low, high = ifc._local_aabb(opening, m)
                        self.add("opening", mw._strip(w, a - hl.BESIDE, b + hl.BESIDE, w.thickness / 2 + hl.BEFORE),
                                 float(m[2, 3] + low[2]) - hl.BESIDE, float(m[2, 3] + high[2]) + hl.BESIDE)
        for o in doc.objects.values():                  # (a curved one, a curtain wall, another program's)
            if getattr(o, "is_bim", False) and o.ifc_class.startswith(("IfcWall", "IfcCurtainWall")) and o.id not in seen and me._bounds(o) is not None:
                lo, hi = me._bounds(o)
                self.add("glass" if o.ifc_class == "IfcCurtainWall" else "other_wall", mw._shadow(o.mesh), float(lo[2]), float(hi[2]), guid=o.id)

    def _things(self):
        from . import mep_supply as su
        for o in sorted(self.doc.objects.values(), key=lambda o: str(o.id)):
            if not getattr(o, "is_bim", False) or o.id in self.skip or me._bounds(o) is None or not len(o.mesh.tris):
                continue
            lo, hi = me._bounds(o)
            low, high = float(lo[2]), float(hi[2])
            if o.ifc_class == "IfcSlab":
                plan = su._plan(self.doc, o)
                if plan is not None and high - low < 1.0:
                    self.slabs.append((plan, low, high))
                    self.add("slab", plan, low, high, guid=o.id)
                    continue
            if o.ifc_class in ("IfcSlab", "IfcRoof"):
                hull = me._hull(o)
                if hull is not None:
                    self.add("slab" if high - low < 0.6 else "roof", hull, low, high, guid=o.id)
                continue
            if o.ifc_class == "IfcCovering" and self.doc.ifc.kind_of(o.id) == "ceiling":
                p = self.doc.ifc.ceiling_params(o.id)
                self.add("ceiling", mw._polygon(p["outline"], p["holes"]), low, high, guid=o.id)
                continue
            if o.ifc_class.startswith(PASSED) or o.ifc_class == "IfcCurtainWall":
                continue
            hull = me._hull(o)
            if hull is not None:
                self.add("thing", hull, low, high, guid=o.id)

    def over(self, at, level):
        """z of the underside of the slab over a place of a storey, None: there is none."""
        p = Point(*at)
        return min((low for plan, low, _high in self.slabs if level + 1.8 < low < level + 6.0 and plan.contains(p)), default=None)

    def _rooms(self):
        for r in self.found.rooms:
            guid, _name, level = self.found.storeys[r.storey]
            p = r.polygon.representative_point()
            slab = self.over((p.x, p.y), level)
            if slab is None:
                tall = next((s.height for s in self.storeys if s.key == guid), 3.0)
                slab = level + tall
            ceiling = self.doc.ifc.ceiling_z_at((p.x, p.y), guid)
            top = min(slab, float(ceiling)) if ceiling is not None else slab
            self.voids[r.id] = (float(top) if ceiling is not None else None, float(slab))
            lived = r.use in ml.STAY
            self.add("room", r.polygon, level + EDGE, float(top), data=lived)
            inside = r.polygon.buffer(-hl.IN_ROOM, join_style=2)
            for g in getattr(inside, "geoms", [inside]):
                if not g.is_empty:
                    for kind in hl.KINDS:
                        self.points[kind] += [tuple(c[:2]) for c in g.exterior.coords[:-1]]
            for kind in hl.KINDS:
                self.heights[kind].append(slab - hl.UNDER[kind])
                if ceiling is not None and slab - top > 0.10:
                    self.heights[kind].append((slab + top) / 2)

    def _outside(self):
        prints = self.shell.prints
        tops = [s.level for s in self.storeys[1:]] + [self.top]
        for k, plan in enumerate(prints):
            low = self.storeys[k].level
            for kind in hl.KINDS:
                for lane in hl.LANES[kind]:
                    ring = plan.buffer(lane, join_style=2)
                    for g in getattr(ring, "geoms", [ring]):
                        self.points[kind] += [tuple(c[:2]) for c in g.exterior.coords[:-1]]
            if tops[k] <= self.street:
                continue
            self.add("second", plan.buffer(hl.FAR_WALL, join_style=2).difference(plan.buffer(hl.NEAR_WALL[hl.PAIR], join_style=2)), low, tops[k])
            self.add("air", self.around.difference(plan.buffer(hl.FAR_WALL, join_style=2)), low, tops[k])
        self.add("air", self.around, self.top + hl.OVER_ROOF, self.top + 60.0)
        under = self.around.difference(prints[self.base]) if prints[self.base] is not None else self.around
        self.add("earth", under, -1e4, self.street + 0.02)
        if self.shell.lot is not None:
            self.add("lot", self.around.difference(self.shell.lot), -1e4, 1e4)
        for kind in hl.KINDS:
            self.heights[kind].append(self.top + hl.LANES[hl.PAIR][0])
        for s, z1 in zip(self.storeys, tops):
            more, _liked = zn.extra(self.shell.tech, "air", s.level, z1) if self.shell.tech else ((), ())
            for ring, price in more:
                self.add("zone", ring, s.level, z1, data=min(float(price), hl.N))

    @property
    def top(self):
        """z of the building's top: the flat roof's, or the last storey's."""
        last = self.storeys[-1]
        return float(self.roof[1]) if self.roof is not None else last.level + last.height

    # ---- as one kind of line finds it

    def bodies(self, kind):
        """[sp.Body] for one kind of line."""
        return [b for s in self.solids for b in self.body(s, kind)]

    def body(self, s, kind):
        grow, price, n = hl.RADIUS[kind] + hl.CLEAR, hl.PRICE[kind], hl.N
        never = (n, n, n)
        if s.what == "wall":
            w, long = s.ring
            across = price["bearing" if s.bearing else "through"]
            up = n if s.bearing else price["up"]
            ring = mw._strip(w, -grow, long + grow, w.thickness / 2 + grow)
            level = (across, across) if s.axis is None else (n, across) if s.axis == 0 else (across, n)
            return [sp.Body(ring, s.low, s.high, (*level, up), False)]
        if s.what == "other_wall":
            return [sp.Body(s.ring.buffer(grow, join_style=2), s.low, s.high, (price["bearing"], price["bearing"], n), False)]
        if s.what == "opening":
            return [sp.Body(s.ring, s.low - grow, s.high + grow, never)]
        if s.what in ("glass", "thing"):
            return [sp.Body(s.ring.buffer(grow, join_style=2), s.low - grow, s.high + grow, never)]
        if s.what == "unit":
            ring, low, high = s.data.body(grow)
            return [sp.Body(ring, low, high, never)]
        if s.what in ("slab", "ceiling", "roof"):
            return [sp.Body(s.ring.buffer(grow, join_style=2) if s.what == "slab" else s.ring, s.low - grow, s.high + grow, (n, n, price[s.what]), False)]
        if s.what == "room":
            if kind == hl.DUCT:
                return [sp.Body(s.ring, s.low, s.high, never, False)]
            level, seen = s.low - EDGE, hl.SEEN[kind] + (hl.LIVED[kind] if s.data else 0.0)
            out = [sp.Body(s.ring, s.low, s.high, (seen,) * 3, False), sp.Body(s.ring, s.low, level + hl.HIGH, (hl.LOW[kind],) * 3, False)]
            core = s.ring.buffer(-hl.IN_ROOM - 0.10, join_style=2)
            return out + ([] if core.is_empty else [sp.Body(core, s.low, s.high, (hl.MIDDLE,) * 3, False)])
        cost = {"second": hl.SECOND, "air": hl.AIR, "zone": s.data}.get(s.what, n)
        return [sp.Body(s.ring, s.low, s.high, (cost,) * 3, False)]

    def crossed(self, lines):
        """{"walls" | "bearing" | "slabs": how many places these lines go through one at}."""
        out = {}
        for line in lines:
            runs = [(LineString([a[:2], b[:2]]), min(a[2], b[2]), max(a[2], b[2]), a, b) for p in line.pipes for a, b in zip(p.points, p.points[1:])
                    if math.dist(a[:2], b[:2]) > 1e-6]
            falls = [(Point(*a[:2]), min(a[2], b[2]), max(a[2], b[2])) for p in line.pipes for a, b in zip(p.points, p.points[1:])
                     if math.dist(a[:2], b[:2]) <= 1e-6]
            for s in self.solids:
                if s.what == "wall":
                    w, long = s.ring
                    middle = LineString([tuple(w.a[:2]), tuple(w.b[:2])])
                    n = sum(low < s.high and high > s.low and run.intersects(middle) for run, low, high, _a, _b in runs)
                    if n:
                        what = "bearing" if s.bearing else "walls"
                        out[what] = out.get(what, 0) + n
                elif s.what == "slab":
                    n = sum(low < s.low and high > s.high and s.ring.contains(p) for p, low, high in falls)
                    if n:
                        out["slabs"] = out.get("slabs", 0) + n
        return out

    def ground(self, at):
        found = self.shell.cover.earth(at) if self.shell.cover is not None else None
        return self.street if found is None or abs(found - self.street) > mw.YARD_UNDER else float(found)


# ---------------------------------------------------------------- the ways

class _Tracer:
    """The lines of a plan, one after another."""

    def __init__(self, building, ends, without):
        self.b, self.ends, self.without = building, {e.key: e for e in ends}, without
        self.spaces = {}
        self.stubs = []                             # [(unit's key, ring, low, high)] where a unit's own lines leave it: kept for them
        self.lines, self.left = [], {}
        self.uprights = []                          # [(x, y, z of its top, of its foot, the line)] of the condensates' pipes
        for e in ends:
            self.stubs += self._stubs(e)

    def _stubs(self, e):
        x, y, z = e.at
        if e.kind == INDOOR:
            return [(e.key, e.box(-0.46, -0.14, 0.11, 0.62), z - 0.02, z + 0.14)]
        if e.kind == OUTDOOR:
            return [(e.key, e.box(0.425, 0.425 + hl.ENDS[1] + 0.04, -0.02, 0.235), z, z + hl.OVER_PORTS)]
        return [(e.key, Point(x, y).buffer(0.10, 4), z + FACE + NECK, z + FACE + NECK + 0.20)]

    def space(self, kind):
        """The sp.Space of one kind of line, with its bodies: [(body, the unit it is of, the line it is of)]."""
        if kind not in self.spaces:
            b = self.b
            bodies = [(x, None, None) for x in b.bodies(kind)]
            for e in self.ends.values():
                bodies += [(x, e.key, None) for x in b.body(_Solid("unit", None, 0, 0, data=e), kind)]
            space = sp.Space(b.angle, [], b.points[kind], b.heights[kind])
            self.spaces[kind] = space, bodies
            for n, line in enumerate(self.lines):
                self.body_of(n, line, kind)
        return self.spaces[kind]

    def body_of(self, n, line, kind):
        """A line that is laid, in the way of those to come."""
        _space, bodies = self.spaces[kind]
        for pipe in line.pipes:
            r = max(catalog.BY_KEY[pipe.spec].profile[:2]) / 2 + hl.RADIUS[kind] + hl.CLEAR / 2
            for a, b in zip(pipe.points, pipe.points[1:]):
                ring = LineString([a[:2], b[:2]]).buffer(r, cap_style=3, join_style=2) if math.dist(a[:2], b[:2]) > 1e-6 else \
                    shapely.Polygon(self.square(a, r))
                bodies.append((sp.Body(ring, min(a[2], b[2]) - r, max(a[2], b[2]) + r, (hl.N,) * 3), None, n))

    def square(self, at, half):
        c, s = math.cos(self.b.angle) * half, math.sin(self.b.angle) * half
        return [(at[0] + i * c - j * s, at[1] + i * s + j * c) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]

    def way(self, kind, start, goals, units, half=0.0, falls=False, but=()):
        """The sp.Way of a line of these units. but: lines that are not in its way."""
        space, bodies = self.space(kind)
        grow = hl.RADIUS[kind] + hl.CLEAR
        here = [b for b, unit, line in bodies if unit not in units and (line is None or line not in but)]
        for key in units:                               # (its own unit is not gone through; it is left by its side)
            e = self.ends[key]
            if e.kind != EXTRACTOR:
                ring, low, high = e.body(-0.002)
                here.append(sp.Body(ring, low, high, (hl.N,) * 3, False))
        for key, ring, low, high in self.stubs:
            if key in units:
                continue
            ring = ring.buffer(grow - hl.CLEAR, join_style=2)
            if kind == hl.DRAIN and self.ends[key].kind == INDOOR:      # (it may come down just where another's goes out: that one runs into it)
                ring = ring.difference(self.ends[key].box(-0.40 - hl.CUT, -0.40 + hl.CUT, 0.0, 1.0))
            here.append(sp.Body(ring, low - grow, high + grow, (hl.N,) * 3))
        return sp.way(space, start, goals, half, hl.LEAST[kind], hl.BEND[kind], falls, here, 2 * hl.RADIUS[kind] + hl.CLEAR / 2)

    def lay(self, line):
        line.length = max((hl.length_of(p.points) for p in line.pipes), default=0.0)
        self.lines.append(line)
        for kind in self.spaces:
            self.body_of(len(self.lines) - 1, line, kind)

    def leave(self, what, key, why, **data):
        self.left[(what, key)] = (why, data)

    # ---- the two refrigerant pipes

    def pair(self, inner):
        outer = self.ends.get(inner.mate)
        if outer is None or {"liquid", "gas"} & (inner.busy | outer.busy):
            return
        if (hl.PAIR, inner.key) in self.without:
            return self.leave(hl.PAIR, inner.key, self.without[hl.PAIR, inner.key])
        (liquid, way), (gas, _w) = inner.port("liquid"), inner.port("gas")
        arrival = self.arrival(outer)
        if arrival is None:
            return self.leave(hl.PAIR, inner.key, "no_wall")
        found = self.way(hl.PAIR, hl.pair_start(liquid, gas, way), arrival.goals, (inner.key, outer.key), hl.HALF)
        if found is None:
            return self.leave(hl.PAIR, inner.key, "no_way")
        sizes, out = hv.PIPES.get(inner.size, hv.PIPES[hv.SIZES[0]]), hl.Line(hl.PAIR, inner.key)
        for name, spec, points in zip(("liquid", "gas"), sizes, sp.beside(found, hl.HALF)):
            out.pipes.append(hl.Pipe("refrigerant_" + name, spec, _tidy(hl.into_unit(points, arrival, outer.port(name)[0])),
                                     (inner.key, name), (outer.key, name)))
        self.lay(out)

    def arrival(self, outer):
        """The hl.Arrival at an outdoor unit, None: it is against no wall and on no roof."""
        m = frame(np.asarray(outer.at, float), outer.angle)
        long, deep, _tall = EQUIPMENT[OUTDOOR][1]
        side, back = m[:2, 0], m[:2, 1]
        face = m[:2, 3] + side * long / 2
        roof = self.b.roof
        if roof is not None and abs(outer.at[2] - roof[1]) < 0.35 and roof[0].contains(Point(*outer.at[:2])):
            return hl.arrival_on(face, side, back, deep, float(roof[1]))
        k = max((k for k, s in enumerate(self.b.storeys) if s.level <= outer.at[2] + 0.30), default=0)
        ray = LineString([tuple(face + side * sum(hl.ENDS) / 2), tuple(face + side * sum(hl.ENDS) / 2 + back * (deep / 2 + hl.OFF_BACK))])
        met = ray.intersection(self.b.shell.prints[k])
        if met.is_empty:
            return None
        wall = float(Point(ray.coords[0]).distance(met))
        return hl.arrival_down(face, side, back, float(outer.at[2]), wall) if wall > deep / 2 + 0.05 else None

    # ---- the condensate's

    def drain(self, inner, outer_wall):
        if "condensate" in inner.busy:
            return
        if (hl.DRAIN, inner.key) in self.without:
            return self.leave(hl.DRAIN, inner.key, self.without[hl.DRAIN, inner.key])
        if not outer_wall:
            return self.leave(hl.DRAIN, inner.key, "pump")
        at, way = inner.port("condensate")
        start = sp.Start(at, way, None, hl.FIRST[hl.DRAIN])
        for x, y, top, foot, n in self.uprights:        # (what comes down from over it, just before it)
            d = np.subtract((x, y), at[:2])
            along = float(np.dot(d, way[:2]))
            if abs(float(d[0] * way[1] - d[1] * way[0])) <= hl.JOIN and hl.FIRST[hl.DRAIN] < along < 0.80 and foot + 0.30 < at[2] < top - 0.10:
                found = self.way(hl.DRAIN, start, [sp.Goal((at[0] + way[0] * along, at[1] + way[1] * along, at[2]), ways=(way,))], (inner.key,), but=(n,))
                if found is not None and len(found.points) == 2:
                    points = sp.fallen([at, (x, y, at[2])], hl.SLOPE)
                    return self.lay(hl.Line(hl.DRAIN, inner.key, [hl.Pipe("condensate", hl.CONDENSATE, points, (inner.key, "condensate"), into=n)]))
        plan = self.b.shell.prints[self.b.base]
        foot = self.b.ground(tuple(np.asarray(at[:2]) + np.asarray(way[:2]) * 0.60)) + hl.END_UP
        ring = plan.buffer(hl.FAR_WALL, join_style=2).difference(plan)
        found = self.way(hl.DRAIN, start, [sp.Goal(ring=ring, low=foot, high=foot, ways=((0.0, 0.0, -1.0),))], (inner.key,), falls=True) \
            if at[2] > foot + 0.30 else None
        if found is None:
            return self.leave(hl.DRAIN, inner.key, "pump" if at[2] <= foot + 0.30 else "no_way")
        points = _tidy(sp.fallen(found.points, hl.SLOPE))
        self.lay(hl.Line(hl.DRAIN, inner.key, [hl.Pipe("condensate", hl.CONDENSATE, points, (inner.key, "condensate"))]))
        self.uprights.append((*points[-1][:2], points[-2][2], points[-1][2], len(self.lines) - 1))

    # ---- the ducts

    def duct(self, unit, room):
        if "1" in unit.busy:
            return
        if (hl.DUCT, unit.key) in self.without:
            return self.leave(hl.DUCT, unit.key, self.without[hl.DUCT, unit.key])
        at, way = unit.port("1")
        ceiling, slab = self.b.voids.get(room.id, (None, None)) if room is not None else (None, None)
        level = self.b.found.storeys[room.storey][2] if room is not None else 0.0
        k = max((k for k, s in enumerate(self.b.storeys) if s.level <= level + 0.1), default=0)
        goals = []
        if ceiling is not None:
            plan = self.b.shell.prints[k]
            lane = hl.LANES[hl.DUCT][0]
            ring = plan.buffer(lane + 0.01, join_style=2).difference(plan.buffer(lane - 0.01, join_style=2))
            shut = [s.ring.buffer(hl.OUTLET_OFF - hl.BESIDE) for s in self.b.solids if s.what == "opening" and s.low < slab and s.high > level + 0.5]
            ring = ring.difference(unary_union(shut)) if shut else ring
            goals.append(sp.Goal(ring=ring, low=ceiling, high=slab, ways=[(*map(float, w), 0.0) for w in self.square_ways()]))
        cover = self.b.shell.cover
        if cover is not None and cover.roof(at[:2], at[2]) is not None:
            z, _why = sw.opens_at(cover, at[:2], at[2], at[2] + 1.0, mep.settings(self.b.doc)["terrace"] != "no")
            goals.append(sp.Goal((at[0], at[1], float(z)), ways=((0.0, 0.0, 1.0),)))
        found = self.way(hl.DUCT, sp.Start(at, way, None, hl.FIRST[hl.DUCT]), goals, (unit.key,)) if goals else None
        if found is None:
            need = FACE + NECK + hl.FIRST[hl.DUCT] + hl.RADIUS[hl.DUCT] + hl.CLEAR
            if ceiling is None:
                return self.leave(hl.DUCT, unit.key, "no_void")
            if slab - ceiling < need:
                return self.leave(hl.DUCT, unit.key, "low_void", have=slab - ceiling, need=need)
            return self.leave(hl.DUCT, unit.key, "no_way")
        self.lay(hl.Line(hl.DUCT, unit.key, [hl.Pipe("exhaust", hl.EXHAUST, _tidy(found.points), (unit.key, "1"))]))

    def square_ways(self):
        c, s = math.cos(self.b.angle), math.sin(self.b.angle)
        return (c, s), (-c, -s), (-s, c), (s, -c)


def _tidy(points):
    """A line's points without those that turn nothing."""
    out = [points[0]]
    for a, b in zip(points[1:], points[2:]):
        if math.dist(out[-1], a) < 1e-6:
            continue
        d, e = np.subtract(a, out[-1]), np.subtract(b, a)
        size = float(np.linalg.norm(d) * np.linalg.norm(e))
        if size < 1e-12 or float(np.linalg.norm(np.cross(d, e))) > 1e-4 * size or float(np.dot(d, e)) < 0.0:
            out.append(a)
    return out + [points[-1]]


_TRACED = weakref.WeakKeyDictionary()       # doc -> (what the lines were found from, what was found): the same building is not looked through twice


def trace(doc, plan, shell, found, roof, ends, skip, outer, without=()):
    """The lines of these units put into a Plan (read's). outer: {the indoor units' keys on an outer wall}; without: {(kind, unit's key)} of the
    lines that did not go in now.

    What is locked as it was laid and what was deleted are traced with the others first, and left out after: so the others stay where they
    are. Only when a locked one would go another way now is it a thing in the way of the others."""
    if not ends or not shell.levels or not shell.prints:
        return plan
    plan.guids = {e.key: e.guid for e in ends if e.guid}
    keys = {e.guid: e.key for e in ends if e.guid}
    rows = {(x[0], keys[x[1]]): x[2] for x in laid(doc.ifc).get("of") or () if x[1] in keys}
    ghosts, still = {(kind, keys[g]) for kind, g in plan.gone if g in keys}, {(kind, keys[g]) for kind, g in plan.still if g in keys}
    skip = set(skip) | set(plan.free)
    if still:
        names = {}
        for kind, key in still:
            for unit in (key, next(e.mate for e in ends if e.key == key)) if kind == hl.PAIR else (key,):
                names.setdefault(unit, set()).update(FIRST[kind])
        waked = [replace(e, busy=e.busy - names.get(e.key, set())) for e in ends]
        building = Building(doc, shell, found, roof, skip | plan.asleep)
        lines, left, signs, failed = _settled(doc, building, waked, outer, without, ghosts, ghosts | still)
        if all(signs.get(k) == rows.get(k) for k in still):
            return _put(plan, building, lines, left, signs, failed, ghosts, still)
    building = Building(doc, shell, found, roof, skip)
    return _put(plan, building, *_settled(doc, building, ends, outer, without, ghosts, ghosts), ghosts, set())


def _put(plan, building, lines, left, signs, failed, ghosts, still):
    out = ghosts | still
    stay = [k for k, line in enumerate(lines) if (line.kind, line.unit) not in out]
    place = {k: n for n, k in enumerate(stay)}
    plan.lines = [replace(lines[k], pipes=[replace(p, into=None if p.into is None else place[p.into]) for p in lines[k].pipes]) for k in stay]
    plan.left = {**{k: v for k, v in left.items() if k not in out}, **{k: ("gone", {}) for k in sorted(ghosts, key=str)}}
    plan.signs, plan.failed = {k: v for k, v in signs.items() if k not in out}, {**plan.failed, **failed}
    plan.crossed = building.crossed(plan.lines)
    return plan


def _settled(doc, building, ends, outer, without, ghosts, apart):
    """(lines, left, signs, {those that did not go in: their signature}) with every line in it. A line that runs into one of `apart` cannot
    be there without it."""
    out, failed = {k: "no_room" for k in without}, {}
    was, guids = {(kind, g): sign for kind, g, sign in laid(doc.ifc).get("failed") or ()}, {e.key: e.guid for e in ends}
    asked = _asked(building, ends, outer)
    while True:
        key = (asked, tuple(sorted((str(k), v) for k, v in out.items())))
        kept = _TRACED.setdefault(doc, {})
        if key not in kept:
            if len(kept) > 5:
                kept.clear()
            kept[key] = _traced(building, ends, outer, out)
        lines, left, signs = kept[key]
        again = [k for k in signs if guids.get(k[1]) and was.get((k[0], guids[k[1]])) == signs[k]]
        failed.update({k: signs[k] for k in again})             # (tried like this already, and it did not go in)
        name = lambda n: (lines[n].kind, lines[n].unit)                                             # noqa: E731, B023
        again += [name(p.into) for line in lines for p in line.pipes
                  if p.into is not None and name(p.into) in apart and (line.kind, line.unit) not in apart]
        if not again:
            return lines, left, signs, failed
        out.update({k: "no_room" for k in again})


def _asked(building, ends, outer):
    """All the lines depend on, in one word."""
    h = hashlib.sha1()
    say = lambda *a: h.update(repr([round(v, 4) + 0.0 if isinstance(v, float) else v for v in a]).encode("utf-8"))      # noqa: E731
    say(building.angle, building.top, building.street, building.base, building.roof[1] if building.roof else None)
    for s in building.solids:
        say(s.what, float(s.low), float(s.high), s.axis, s.bearing, s.data)
        if s.what == "wall":
            w, long = s.ring
            say(*map(float, (*w.a, *w.b, w.thickness, long)))
        else:
            h.update(shapely.to_wkb(shapely.set_precision(s.ring, 1e-4)))
    for kind in hl.KINDS:
        for p in sorted(building.points[kind]):
            say(float(p[0]), float(p[1]))
        say(*map(float, building.heights[kind]))
    for e in ends:
        say(str(e.key), e.kind, *map(float, e.at), float(e.angle), float(e.size), float(e.flow), str(e.mate), sorted(e.busy), e.storey, e.key in outer)
    for r, v in building.voids.items():
        say(r, *v)
    return h.hexdigest()


def _traced(building, ends, outer, without):
    """(the lines, those left, {line: its signature})."""
    indoor, found = [e for e in ends if e.kind == INDOOR], building.found
    tracer = _Tracer(building, ends, without)
    index = {g: k for k, (g, _n, _z) in enumerate(found.storeys)}
    key = lambda e: (index.get(e.storey, -1), round(e.at[0] + ODD, 3), round(e.at[1] + ODD, 3))        # noqa: E731
    for e in sorted(indoor, key=key):                   # (from the ground up: what comes from over goes round them)
        tracer.pair(e)
    for e in sorted(indoor, key=lambda e: (-key(e)[0], *key(e)[1:])):
        tracer.drain(e, e.key in outer)
    for e in sorted((e for e in ends if e.kind == EXTRACTOR), key=key):
        k, here = index.get(e.storey), Point(*e.at[:2])
        tracer.duct(e, next((r for r in found.rooms if r.storey == k and r.polygon.buffer(0.05).contains(here)), None))
    return tracer.lines, tracer.left, {(line.kind, line.unit): sign_of(line, tracer.lines) for line in tracer.lines}


def sign_of(line, lines):
    """A line in one word: the same line, the same word."""
    say = lambda q: [round(v + ODD, 3) + 0.0 for v in q]                                         # noqa: E731
    body = [[p.system, p.spec, [say(q) for q in p.points], None if p.into is None else say(lines[p.into].pipes[0].points[0])] for p in line.pipes]
    return hashlib.sha1(json.dumps([line.kind, body]).encode("utf-8")).hexdigest()[:12]


# ---------------------------------------------------------------- as they were laid

def laid(ifc):
    building = mep._building(ifc)
    return (mm.loads(ifc._params(building).get(LAID)) if building is not None else None) or {}


def count(ifc, pipes):
    """[how many of these pipes there are, how many of their ends are joined]."""
    here = [g for g in pipes if ifc.by_guid(g) is not None]
    return [len(here), sum(ifc.connected(p) is not None for g in here for p in ifc.ports(g))]


def keep(doc, plan, guids):
    """The lines of a Plan that are there already, whole and as they were laid, taken out of what is made again: `kept`. guids: {a unit's
    key: its GlobalId} of those that stay. Condensates that run into each other go together."""
    ifc, rows = doc.ifc, {(x[0], x[1]): x for x in laid(doc.ifc).get("of") or ()}
    of, nodes = {}, mep.graph(doc).nodes
    for net, state in networks(doc):
        if state == "free" and net.members[0] in plan.free:
            for g in net.members:
                of.setdefault(owner(ifc, g), []).append(g)
    apart, pipes = {g for f in mep.graph(doc).findings if f.code == "apart" for g in f.elements}, set(plan.pipes)
    first = lambda k: k if plan.lines[k].pipes[0].into is None else first(plan.lines[k].pipes[0].into)              # noqa: E731
    groups = {}
    for k, line in enumerate(plan.lines):
        groups.setdefault(first(k), []).append(k)

    def whole(k):
        line = plan.lines[k]
        ends = [end[0] for p in line.pipes for end in (p.start, p.end) if end is not None]
        mine = (line.kind, guids.get(line.unit))
        row, members = rows.get(mine), of.get(mine) or []
        return row is not None and all(guids.get(e) for e in ends) and row[2] == plan.signs[line.kind, line.unit] and not apart & set(members) \
            and row[3:5] == count(ifc, [g for g in members if g in pipes]) \
            and {n.to[0] for g in members for n in nodes[g].ports if n.to and nodes[n.to[0]].kind == "equipment"} == {guids[e] for e in ends}

    def alone(these):
        """Nothing else runs into them: without it they would be left in two."""
        names = {(plan.lines[k].kind, guids[plan.lines[k].unit]) for k in these}
        return all(owner(ifc, n.to[0]) in names for name in names for g in of[name] for n in nodes[g].ports
                   if n.to and nodes[n.to[0]].kind in ("segment", "fitting"))
    gone = set()
    for these in groups.values():
        if all(whole(k) for k in these) and alone(these):
            for k in these:
                mine = (plan.lines[k].kind, guids[plan.lines[k].unit])
                plan.kept[k] = rows[mine]
                gone.update(of[mine])
    plan.free, plan.pipes = [g for g in plan.free if g not in gone], [g for g in plan.pipes if g not in gone]


def same(plan):
    """Whether the lines of a Plan are there already, and nothing else."""
    return not plan.free and len(plan.kept) == len(plan.lines)


def remember_failed(doc, plan, label):
    """Those that did not go in kept, when nothing else is made: they are not tried again as they were."""
    from ..model.document import IfcCommand
    ids = {k: g for k, g in plan.guids.items() if g}
    rows = [[kind, ids[unit], sign] for (kind, unit), sign in plan.failed.items() if unit in ids]
    building = mep._building(doc.ifc)
    if building is not None and sorted(rows) != sorted(laid(doc.ifc).get("failed") or ()):
        doc.execute(IfcCommand(label, lambda ifc: ifc._set_params(mep._building(ifc), {LAID: json.dumps(dict(laid(ifc), failed=rows), sort_keys=True)}),
                               touched=[], plan=False))


def tidy(ifc):
    building = mep._building(ifc)
    if building is not None and ifc._params(building).get(LAID):
        ifc._set_params(building, {LAID: ""})


# ---------------------------------------------------------------- laying them

def lay(ifc, plan, ids, language):
    """The lines of a Plan made, in the transaction of the units they join. ids: {a unit's key: its GlobalId}. What was made: [GlobalId]."""
    before = {e.GlobalId for c in CLASSES for e in ifc.file.by_type(c)}
    levels = sorted(((g, float(z)) for g, _n, z in ifc.storeys()), key=lambda s: s[1])
    own = lambda z: next((g for g, level in reversed(levels) if level <= z + 1e-6), levels[0][0])                    # noqa: E731
    groups = {}                                         # {a line's place: its pieces}
    for k, line in enumerate(plan.lines):
        if k in plan.kept:
            continue
        group = groups[k] = set()
        for pipe in line.pipes:
            made = _pipe(ifc, line, pipe, ids, own, language)
            group |= set(made)
            if pipe.into is not None:
                tee = _run_into(ifc, groups[pipe.into], made[-1], pipe.points[-1], language)
                if tee is None:
                    raise NoRoom((line.kind, line.unit))
                group.add(tee)
    new = [e.GlobalId for c in SEGMENTS for e in ifc.file.by_type(c) if e.GlobalId not in before]
    _by_storey(ifc, new, levels, own, language, list(groups.values()))
    _name_apart(ifc, before)
    heights, out = dict(levels), []
    line_of = {g: [plan.lines[k].kind, ids[plan.lines[k].unit]] for k, group in groups.items() for g in group}
    for c in CLASSES:
        for e in ifc.file.by_type(c):
            g = e.GlobalId
            if g in before:
                continue
            stamp = {"state": mw.STATE, **({"l": line_of[g]} if g in line_of else {})}
            if c in SEGMENTS:
                stamp.update(ax=mw._axis(ifc, g), z=round(heights.get(ifc.storey_of(g), 0.0), 4))
            ifc._set_params(e, {mw.STAMP: json.dumps(stamp, sort_keys=True)})
            out.append(g)
    building = mep._building(ifc)
    if building is not None:
        kept = {"of": [plan.kept[k] if k in plan.kept else [line.kind, ids[line.unit], plan.signs[line.kind, line.unit], *count(
                    ifc, [g for g in groups[k] if ifc.by_guid(g).is_a() in SEGMENTS])] for k, line in enumerate(plan.lines)] + plan.rows,
                "gone": [list(x) for x in plan.gone if ifc.by_guid(x[1]) is not None],
                "failed": [[kind, ids[unit], sign] for (kind, unit), sign in plan.failed.items() if unit in ids]}
        ifc._set_params(building, {LAID: json.dumps(kept, sort_keys=True) if any(kept.values()) else ""})
    return out


def _pipe(ifc, line, pipe, ids, own, language):
    """A pipe's or a duct's pieces, joined to each other and to the units it goes between (the last one last)."""
    spec, points = catalog.BY_KEY[pipe.spec], [np.asarray(p, float) for p in pipe.points]
    word = {"pipe": ("Tubo", "Pipe"), "duct": ("Conduta", "Duct")}[spec.kind][0 if language == "pt" else 1]
    pieces, between = [], []
    for a, b in zip(points, points[1:]):
        e = ifc.add_segment(spec, a[:2], b[:2], float(a[2]), "{} {}".format(word, ifc.count("IfcPipeSegment" if spec.kind == "pipe" else "IfcDuctSegment") + 1),
                            language, storey=own((a[2] + b[2]) / 2), end_z=float(b[2]))
        pieces.append(e.GlobalId)
    ifc.set_system(pieces, pipe.system, language)
    for first, second in zip(list(pieces), pieces[1:]):
        made = [ifc.join_segments(first, second, language, leave=STUB)] if line.kind == hl.PAIR else ifc.join_run(first, second, language)
        if not made or made[0] is None:
            raise NoRoom((line.kind, line.unit))
        ifc.set_system(made, pipe.system, language)
        between += made                                 # (a drain's bend is two, with a piece between)
    for end, piece, at_end in ((pipe.start, pieces[0], False), (pipe.end, pieces[-1], True)):
        if end is None:
            continue
        port = next((p for p in ifc.ports(ids[end[0]]) if (p.Name or "1") == end[1]), None)
        if port is None or ifc.connected(port) is not None:
            raise NoRoom((line.kind, line.unit))
        ifc.connect_to_port(piece, port, at_end)
    return between + pieces


def _run_into(ifc, group, branch, point, language):
    """A condensate's pipe joined to the one that comes down there: the tee, or None."""
    best = None
    for g in sorted(g for g in group if ifc.by_guid(g).is_a() in SEGMENTS):
        a, b, _z = ifc.segment_params(g)
        way = (b - a) / max(float(np.linalg.norm(b - a)), 1e-9)
        k = float(np.dot(np.asarray(point, float) - a, way))
        gap = float(np.linalg.norm(a + way * min(max(k, 0.0), float(np.linalg.norm(b - a))) - point))
        if best is None or gap < best[0]:
            best = (gap, g)
    tee = ifc.add_tee(best[1], branch, language) if best is not None and best[0] <= hl.JOIN + 0.01 else None
    if tee is not None:
        group.add(ifc._last_rest)
    return tee


def _by_storey(ifc, pipes, levels, own, language, groups):
    """What goes up through several storeys in two at each floor, each piece in its own storey: a plan shows what is in its storey."""
    todo = list(pipes)
    while todo:
        g = todo.pop()
        a, b, _z = ifc.segment_params(g)
        low, high, long = min(a[2], b[2]), max(a[2], b[2]), float(np.linalg.norm(b - a))
        cut = next((z for _g, z in levels[1:] if low + mw.ON_FLOOR < z < high - mw.ON_FLOOR), None)
        if cut is not None and high - low > 0.99 * long:
            rest = ifc.split_segment(g, abs(cut - float(a[2])), language)
            next(group for group in groups if g in group).add(rest)
            todo += [g, rest]
            continue
        here = own((a[2] + b[2]) / 2)
        if ifc.storey_of(g) != here:
            ifc.move_to_storey(g, here)


def _name_apart(ifc, before):
    """Each new piece a name of its own."""
    from collections import Counter
    for c in CLASSES:
        every = ifc.file.by_type(c)
        used = Counter(e.Name for e in every)
        n = len(every)
        for e in every:
            if e.GlobalId in before or used[e.Name] < 2:
                continue
            used[e.Name] -= 1
            word = (e.Name or "").rsplit(" ", 1)[0]
            while used.get("{} {}".format(word, n), 0):
                n += 1
            e.Name = "{} {}".format(word, n)
            used[e.Name] += 1


# ---------------------------------------------------------------- as they are

@dataclass
class State:
    """What a unit is joined to."""
    pair: float = None                  # m of refrigerant pipe to its outdoor unit, the longer of the two; None: not drawn
    mate: str = None                    # …the unit at the other end
    drain: float = None                 # m of its condensate's pipe
    duct: float = None                  # m of an extractor's duct
    out: bool = False                   # …and it opens outside


def states(doc):
    """{unit: State} of every unit with one of these lines, whoever drew it."""
    out, read_ = {}, mep.graph(doc)
    of = lambda g: out.setdefault(g, State())                                                    # noqa: E731
    for net in read_.networks:
        if (net.system or "").startswith("refrigerant") and len(net.equipment) == 2:
            (a, _k, _m), (b, _j, _n) = net.equipment
            for g, other in ((a, b), (b, a)):
                of(g).pair = max(of(g).pair or 0.0, net.length)
                of(g).mate = other
        elif net.system == "condensate":
            for g, k, member in net.equipment:
                of(g).drain = _way_down(read_.nodes, net, g, k, member)
        elif net.system in ("exhaust", "return_air") and net.medium == "duct":
            for g, _k, _m in net.equipment:
                of(g).duct, of(g).out = net.length, bool(net.free)
    return out


def _way_down(nodes, net, guid, k, member):
    """m from a unit's condensate connection to where its pipe ends."""
    start = gr._discharge(nodes, net)
    if start is None or net.ring:
        return net.length
    back, stack = {start[0]: None}, [start[0]]
    while stack:
        g = stack.pop()
        for port in nodes[g].ports:
            other = nodes.get(port.to[0]) if port.to else None
            if other is not None and other.kind != "equipment" and other.id not in back:
                back[other.id] = g
                stack.append(other.id)
    out, g = 0.0, member
    while g is not None:
        node = nodes[g]
        if node.kind == "segment" and len(node.ports) == 2:
            out += math.dist(node.ports[0].at, node.ports[1].at)
        g = back.get(g)
    return out
