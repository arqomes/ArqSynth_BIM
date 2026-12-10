"""(0.691) The generator of a structural layout (docs/ARQSYNTH_AUTOSTRUCTURE.md §5): from the walls of every storey,
read together, the support lines, the columns and the beams of a framed structure — a conceptual proposal, nothing
sized, nothing verified.

How it goes, always the same way for the same building:

1. Each storey's walls are a graph (core/structure.proposal_nodes: a node at each corner, T junction, crossing and
   free end); the contours they close are its cells, their union the storey's footprint. A wall with the footprint
   on one side only is external; one that bounds no cell is loose (left out).
2. Support lines: the external walls, and the inner walls needed so that no bay — a part of the footprint between
   support lines — has its shorter span (the widest circle that fits in it) over the strategy's span: the wall
   that passes nearest the middle of the widest bay is taken, until none is over or no wall is there to take
   (said: the slab wants a beam with no wall under it, or another kind of slab).
3. Columns, from the top storey down: along each support line (the walls in a row), a column at each end, and as
   few more as keep the spans under the limit — at the junctions first, away from the doors and windows; a place
   is worth less when, on the storeys under it, the column would stand free in a room, and is not taken when it
   would stand in a doorway, a way through or a zone the architect closed. A column chosen on a storey goes down
   through every storey under it; where it cannot (0.692) it stops and starts on a transfer beam of the storey
   under it: over a door or a window of a support line, the line's own beam between the columns on either side;
   over a way through or a closed room, a beam from wall to wall (the shorter way, along the wall it stands on or
   across it), a column at each end of it. Said as a warning — a transfer beam takes a concentrated load and is
   the engineer's to design; no beam found: an error, as before.
4. Beams: between the columns next to each other along each support line.
5. Slabs (0.693): over each storey, one slab on its footprint out to the outer face of the façades' beams — the
   floor of the storey above, or the roof. Its bays were measured in 2. (0.694) It is opened where a stair
   reaches it and where an elevator's shaft goes through it (openings.py); a beam that crosses such an opening is
   said. The ground floor's own slab is not made (it is the foundations'). A storey above that reaches past the
   slab under it is said (an overhang: the slab is not made longer).

Nothing here knows of IFC: storeys are core/autostructure/building.Storey, results plain data."""

import math
from dataclasses import dataclass, field

import numpy as np
import shapely
from shapely.geometry import LineString, MultiLineString, Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import polygonize, unary_union

from ..structure import proposal_nodes
from . import building as bd
from . import openings as op

TOL = 0.05              # m: as core/structure's
SNAP = 0.15             # m: two places this near, on a storey or on two, are one column
STEP = 0.25             # m: the places tried along a wall, between its junctions
MARGIN = 0.10           # m: from a column's face to the edge of a door or a window
EPS = 0.02              # m: half the width a support line takes out of the footprint, to cut it into bays
MIN_BAY = 1.0           # m²: a part of the footprint smaller than this is not a bay
MIN_WALL = 0.20         # m: a wall shorter than this is not read
CUT = 0.6               # a wall is taken to cut a bay when it passes this near its middle (of the circle's radius)
CLOSE = 0.80            # m: two columns nearer than this are told
FORBIDDEN = 1000.0      # what a place costs where a column may not stand
NODE, FREE = 1.0, 1.3   # what a new column costs at a junction, along a wall (an existing one: nothing)
EVEN = 0.01             # × span²: what uneven spans cost (never as much as a column)
TRANSFER_MOST = 12.0    # m: a transfer beam longer than this is not proposed

WALL, ROOM, OUTSIDE = "wall", "room", "outside"             # how a column stands on a storey
OPENING, CLEAR, ZONE = "opening", "clear", "zone"           # …and where it may not
NO_GO = (OPENING, CLEAR, ZONE)


@dataclass
class Column:
    storey: int
    xy: tuple                   # its place on the grid: where the walls' axes meet, or along a wall's axis
    x_dir: tuple                # the way its longer side goes (along the wall it was chosen on)
    stack: int                  # the same number on every storey it goes through
    why: str                    # "end" | "node" | "wall" (where it was chosen) | "through" (it comes from above)
    state: str = WALL           # WALL | ROOM | OUTSIDE
    at: tuple = None            # its middle: its place, or — at the end of a line — far enough along the wall for
    #                             it to stand inside it, its end at the corner's outer face

    on_beam: bool = False       # (0.692) it starts here on a transfer beam: it could not go down

    def __post_init__(self):
        if self.at is None:
            self.at = self.xy


@dataclass
class Beam:
    storey: int
    a: tuple                    # ("new", stack) | ("there", the standing column's key)
    b: tuple
    span: float                 # m: between the columns' places
    over: bool = False
    p0: tuple = None            # the two places, on the wall's axis: the beam runs along it
    p1: tuple = None
    carries: tuple = ()         # (0.692) the stacks of columns that start on it: a transfer beam


@dataclass
class Bay:
    storey: int
    span: float                 # m: its shorter span — the widest circle that fits between its support lines
    xy: tuple                   # that circle's middle
    area: float
    over: bool = False


@dataclass
class Slab:
    """(0.693) The slab over a storey."""
    storey: int                 # the storey whose columns and beams hold it up
    level: float                # m: its top — the level of the storey above, or the top of the highest one
    outline: tuple              # ((x, y)…) anticlockwise, from its lowest left corner
    holes: tuple = ()
    area: float = 0.0
    roof: bool = False          # over the highest storey
    voids: tuple = ()           # (0.694) the keys of the stairs and shafts it is opened for


@dataclass
class Conflict:
    code: str
    level: str                  # "error" | "warning" | "note"
    storey: int
    xy: tuple = None
    data: dict = field(default_factory=dict)


@dataclass
class Layout:
    columns: list = field(default_factory=list)
    beams: list = field(default_factory=list)
    bays: list = field(default_factory=list)
    conflicts: list = field(default_factory=list)
    lines: dict = field(default_factory=dict)       # storey index -> [(wall key, "external" | "bay" | "all")]
    facts: list = field(default_factory=list)       # per storey: what was read (counts)
    stacks: int = 0
    continuous: int = 0         # the stacks that go down to the lowest storey
    transfers: int = 0          # (0.692) the columns that start on a transfer beam
    slabs: list = field(default_factory=list)       # (0.693) [Slab]


# ---------------------------------------------------------------- a storey's walls as a graph

@dataclass
class _Plan:
    index: int
    walls: list
    nodes: list
    along: list
    footprint: object = None
    external: set = field(default_factory=set)
    loose: set = field(default_factory=set)
    structural: dict = field(default_factory=dict)
    rooms: list = field(default_factory=list)       # [(shapely polygon, bd.Room)]
    zones: list = field(default_factory=list)       # [shapely polygon]: where no column goes
    cells: int = 0


def _unit(a, b):
    d = np.asarray(b, dtype=float) - np.asarray(a, dtype=float)
    length = float(np.linalg.norm(d))
    return (d / length if length > 1e-9 else np.zeros(2)), length


def _edges(plan, i):
    seq = plan.along[i]
    return [(plan.nodes[a], plan.nodes[b]) for a, b in zip(seq, seq[1:])
            if math.dist(plan.nodes[a], plan.nodes[b]) > 1e-6]


def _polygon(outline):
    try:
        found = Polygon(outline)
        if not found.is_valid:
            found = found.buffer(0)
        return found if not found.is_empty and found.area > 1e-6 else None
    except (ValueError, TypeError):
        return None


def _plan(storey, index, zones):
    walls = [w for w in storey.walls if math.dist(w.a, w.b) >= MIN_WALL]
    nodes, along = proposal_nodes([(w.a, w.b, w.thickness) for w in walls], max_span=1e9, tol=TOL) \
        if walls else ([], [])
    plan = _Plan(index, walls, nodes, along)
    lines = [LineString(e) for i in range(len(walls)) for e in _edges(plan, i)]
    cells = [c for c in polygonize(unary_union(lines))] if lines else []
    plan.cells = len(cells)
    plan.footprint = unary_union(cells) if cells else None
    for room in storey.rooms:
        found = _polygon(room.outline)
        if found is not None:
            plan.rooms.append((found, room))
    for zone in zones:
        if zone.kind == "forbidden" and zone.storey in (None, index):
            found = _polygon(zone.outline)
            if found is not None:
                plan.zones.append(found)
    if plan.footprint is None:
        return plan
    inside = shapely.prepared.prep(plan.footprint)
    for i in range(len(walls)):
        sides = set()
        for a, b in _edges(plan, i):
            d, length = _unit(a, b)
            if length < 0.3:
                continue
            mid = (np.asarray(a) + np.asarray(b)) / 2
            normal = np.array((-d[1], d[0])) * 0.01
            sides.add((inside.contains(Point(mid + normal)), inside.contains(Point(mid - normal))))
        if any(left != right for left, right in sides):
            plan.external.add(i)
        elif not any(left and right for left, right in sides):
            plan.loose.add(i)
    return plan


def _wall_lines(plan, indices):
    return [LineString(e) for i in indices for e in _edges(plan, i)]


def _bays(plan):
    """[(polygon, middle (x, y), radius)] of the parts of the footprint between the support lines."""
    lines = _wall_lines(plan, plan.structural)
    region = plan.footprint
    if lines:
        region = region.difference(unary_union(lines).buffer(EPS, cap_style="flat"))
    out = []
    for part in getattr(region, "geoms", [region]):
        if part.is_empty or part.geom_type != "Polygon" or part.area < MIN_BAY:
            continue
        try:
            found = shapely.maximum_inscribed_circle(part, 0.02)
            middle, radius = found.coords[0], float(found.length)
        except (shapely.errors.GEOSException, ValueError, IndexError):
            point = part.representative_point()
            middle, radius = (point.x, point.y), float(part.boundary.distance(point))
        out.append((part, (float(middle[0]), float(middle[1])), radius))
    return sorted(out, key=lambda b: (-round(b[2], 3), round(b[1][0], 3), round(b[1][1], 3)))


def _support_lines(plan, span):
    """The walls that hold the structure up (plan.structural: wall index -> why). Returns the bays left over the
    span: [(middle, radius)]."""
    if plan.footprint is None:                          # (no contour closed: every wall, as the proposal of 0.98)
        plan.structural = {i: "all" for i in range(len(plan.walls))}
        return []
    plan.structural = {i: "external" for i in sorted(plan.external)}
    given_up = []
    while True:
        target = next((b for b in _bays(plan) if 2 * b[2] + 2 * EPS > span + 0.01
                       and not any(math.dist(b[1], g[0]) < 0.2 for g in given_up)), None)
        if target is None:
            return given_up
        part, middle, radius = target
        best = None
        for i, wall in enumerate(plan.walls):
            if i in plan.structural or i in plan.loose:
                continue
            lines = _wall_lines(plan, [i])
            if not lines:
                continue
            inside = MultiLineString(lines).intersection(part.buffer(2 * EPS))
            if inside.is_empty or inside.length < 0.5:
                continue
            away = float(inside.distance(Point(middle)))
            if away > CUT * radius:
                continue
            key = (round(away, 2), -round(inside.length, 2), tuple(wall.a), tuple(wall.b))
            if best is None or key < best[0]:
                best = (key, i)
        if best is None:
            given_up.append((middle, radius))
        else:
            plan.structural[best[1]] = "bay"


# ---------------------------------------------------------------- where a column may stand

def state_at(plan, xy, clearance):
    """How a column would stand at `xy` on this storey: (WALL | ROOM | OUTSIDE | OPENING | CLEAR | ZONE, what —
    a wall's key, a room's name). clearance: from the column's middle to where a door's or window's edge may be."""
    point = Point(xy)
    for zone in plan.zones:
        if zone.contains(point):
            return ZONE, ""
    p = np.asarray(xy, dtype=float)
    on = None
    for wall in plan.walls:
        d, length = _unit(wall.a, wall.b)
        u = float(np.dot(p - np.asarray(wall.a), d))
        across = abs(float(d[0] * (p - np.asarray(wall.a))[1] - d[1] * (p - np.asarray(wall.a))[0]))
        if not (-TOL <= u <= length + TOL) or across > wall.thickness / 2 + TOL:
            continue
        if any(s0 - clearance < u < s1 + clearance for s0, s1 in wall.openings):
            return OPENING, wall.key
        on = on or wall.key
    if on:
        return WALL, on
    for polygon, room in plan.rooms:
        if polygon.contains(point):
            closed = room.zone == "forbidden" or (room.zone != "allowed" and room.use in bd.KEPT_CLEAR)
            return (CLEAR if closed else ROOM), room.name or room.key
    if plan.footprint is not None and plan.footprint.contains(point):
        return ROOM, ""
    return OUTSIDE, ""


# ---------------------------------------------------------------- support lines: the walls in a row

@dataclass
class _Chain:
    walls: list                 # wall indices
    origin: np.ndarray
    d: np.ndarray
    length: float
    nodes: list                 # [(t, node index)] along it
    blocked: list               # [(t0, t1)]: the doors and windows
    external: bool = False


def _chains(plan):
    members = sorted(plan.structural)
    parent = {i: i for i in members}

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    units = {i: _unit(plan.walls[i].a, plan.walls[i].b)[0] for i in members}
    for k, i in enumerate(members):
        for j in members[k + 1:]:
            if abs(float(units[i][0] * units[j][1] - units[i][1] * units[j][0])) < 0.02 \
                    and set(plan.along[i]) & set(plan.along[j]):
                parent[find(j)] = find(i)
    groups = {}
    for i in members:
        groups.setdefault(find(i), []).append(i)
    out = []
    for group in groups.values():
        longest = max(group, key=lambda i: (round(math.dist(plan.walls[i].a, plan.walls[i].b), 3), -i))
        d = units[longest]
        if d[0] < -1e-9 or (abs(d[0]) <= 1e-9 and d[1] < 0):       # (always the same way along)
            d = -d
        indices = sorted({n for i in group for n in plan.along[i]})
        if len(indices) < 2:
            continue
        along = {n: float(np.dot(np.asarray(plan.nodes[n]), d)) for n in indices}
        first = min(indices, key=lambda n: (along[n], n))
        origin = np.asarray(plan.nodes[first], dtype=float)
        nodes = sorted((along[n] - along[first], n) for n in indices)
        length = nodes[-1][0]
        if length < MIN_WALL:
            continue
        blocked = []
        for i in group:
            wall = plan.walls[i]
            wd, _length = _unit(wall.a, wall.b)
            for s0, s1 in wall.openings:
                ends = sorted(float(np.dot(np.asarray(wall.a) + wd * s - origin, d)) for s in (s0, s1))
                blocked.append((ends[0], ends[1]))
        out.append(_Chain(sorted(group), origin, d, length, nodes, sorted(blocked),
                          any(i in plan.external for i in group)))
    return sorted(out, key=lambda c: (not c.external, -round(c.length, 3), round(float(c.origin[0]), 3),
                                      round(float(c.origin[1]), 3), round(float(c.d[0]), 3)))


def _on_chain(chain, xy):
    """Where along a chain a place is (m from its start), or None: it is not on it."""
    p = np.asarray(xy, dtype=float) - chain.origin
    along = float(np.dot(p, chain.d))
    across = abs(float(chain.d[0] * p[1] - chain.d[1] * p[0]))
    if across > SNAP or not (-SNAP <= along <= chain.length + SNAP):
        return None
    return min(max(along, 0.0), chain.length)


def _choose(candidates, span, least):
    """The columns of a line: of `candidates` [(t, cost, must)] in order along it — the first and the last always
    there —, those that keep the spans under `span` for the least cost. Returns their indices."""
    n = len(candidates)
    best, back = [math.inf] * n, [-1] * n
    best[0] = 0.0
    for j in range(1, n):
        tj, cost, must_j = candidates[j]
        for i in range(j - 1, -1, -1):
            ti, _cost, must_i = candidates[i]
            gap = tj - ti
            if best[i] < math.inf and (gap >= least - 1e-9 or (must_i and must_j)):
                total = best[i] + cost + EVEN * gap * gap + 100.0 * max(0.0, gap - span)
                if total < best[j] - 1e-12:
                    best[j], back[j] = total, i
            if must_i:
                break                                   # (no beam goes past a column that is there)
    out, k = [], n - 1
    while k >= 0:
        out.append(k)
        k = back[k]
    return out[::-1]


# ---------------------------------------------------------------- (0.692) what holds up a column that cannot go down

def _rounded(point):
    return tuple(round(float(v), 4) + 0.0 for v in point)


def _way(d):
    """A wall's direction, always the same way along."""
    d = np.asarray(d, dtype=float)
    if d[0] < -1e-9 or (abs(d[0]) <= 1e-9 and d[1] < 0):
        d = -d
    return (round(float(d[0]), 6) + 0.0, round(float(d[1]), 6) + 0.0)


def _reach(plan, xy, way):
    """Where a line from `xy` along `way` first meets a wall's axis on this storey: ((x, y), the wall's way), or
    None."""
    p, w = np.asarray(xy, dtype=float), np.asarray(way, dtype=float)
    best = None
    for wall in plan.walls:
        d, length = _unit(wall.a, wall.b)
        cross = float(w[0] * d[1] - w[1] * d[0])
        if abs(cross) < 0.05:                           # (along it: never met)
            continue
        q = np.asarray(wall.a, dtype=float) - p
        s = float(q[0] * d[1] - q[1] * d[0]) / cross    # along the line
        u = float(q[0] * w[1] - q[1] * w[0]) / cross    # along the wall
        if s <= SNAP or not (-TOL <= u <= length + TOL):
            continue
        if best is None or s < best[0] - 1e-9:
            best = (s, p + w * s, d)
    return (_rounded(best[1]), _way(best[2])) if best is not None else None


def _beside(wall, xy, clearance):
    """The nearest places along a wall on either side of `xy`, clear of its doors and windows: two ((x, y), the
    wall's way), or None (no room on a side)."""
    d, length = _unit(wall.a, wall.b)
    u = float(np.dot(np.asarray(xy, dtype=float) - np.asarray(wall.a, dtype=float), d))
    gaps = [(s0 - clearance, s1 + clearance) for s0, s1 in wall.openings]
    lo = hi = u
    for _again in range(len(gaps) + 1):
        for a, b in gaps:
            if a < lo < b:
                lo = a - 0.001
            if a < hi < b:
                hi = b + 0.001
    if lo < 0.0 or hi > length or hi - lo < 1e-6:
        return None
    way = _way(d)
    return [(_rounded(np.asarray(wall.a) + d * lo), way), (_rounded(np.asarray(wall.a) + d * hi), way)]


def _over(beam, xy):
    """Whether a place is over a beam, between its ends."""
    if beam.p0 is None or beam.p1 is None:
        return False
    d, length = _unit(beam.p0, beam.p1)
    p = np.asarray(xy, dtype=float) - np.asarray(beam.p0, dtype=float)
    along, across = float(np.dot(p, d)), abs(float(d[0] * p[1] - d[1] * p[0]))
    return SNAP < along < length - SNAP and across <= 0.20


# ---------------------------------------------------------------- (0.693) the slabs

def _ring(coords):
    pts = [(round(float(x), 4) + 0.0, round(float(y), 4) + 0.0) for x, y in list(coords)[:-1]]
    k = pts.index(min(pts))
    return tuple(pts[k:] + pts[:k])


def slab_outlines(region, edge=0.0):
    """[(outline, holes, area)] of the slabs over a region of plan (a shapely polygon or several) grown by `edge`
    (m, square corners): always written the same way — anticlockwise, from the lowest left corner, the straight
    runs with no point in their middle."""
    if region is None or region.is_empty:
        return []
    if edge > 0:
        region = region.buffer(edge, join_style="mitre", mitre_limit=5.0)
    out = []
    for part in getattr(region, "geoms", [region]):
        if part.geom_type != "Polygon" or part.area < MIN_BAY:
            continue
        part = orient(part.simplify(0.001), 1.0)
        if part.is_empty or part.geom_type != "Polygon":
            continue
        holes = tuple(sorted(_ring(r.coords) for r in part.interiors if Polygon(r).area >= 0.05))
        out.append((_ring(part.exterior.coords), holes, float(part.area)))
    return sorted(out)


# ---------------------------------------------------------------- the generator

def generate(storeys, strategy, size=(0.20, 0.50), standing=(), zones=(), edge=0.10, slabs="all", voids=()):
    """The structural layout of a building — storeys: [building.Storey] from the lowest; size: the column's
    section (its shorter and its longer side, m), the longer one along the wall; standing: the columns that are
    there and stay; zones: [building.Zone]; (0.693) edge: from the façades' axes out to the slabs' edge (half the
    beams' width); slabs: "all" | "floors" (not the roof's) | "none"; (0.694) voids: [building.Void] — the stairs
    and the elevators' shafts the slabs are opened for. Returns a Layout."""
    short, long_ = sorted(float(v) for v in size)
    half = long_ / 2
    out = Layout()
    plans = [_plan(storey, k, zones) for k, storey in enumerate(storeys)]
    for plan in plans:
        left = _support_lines(plan, strategy.span)
        out.lines[plan.index] = [(plan.walls[i].key, why) for i, why in sorted(plan.structural.items())]
        for part, middle, radius in (_bays(plan) if plan.footprint is not None else []):
            wide = 2 * radius + 2 * EPS
            out.bays.append(Bay(plan.index, round(wide, 3), middle, round(float(part.area), 2),
                                wide > strategy.span + 0.01))
        for middle, radius in left:
            out.conflicts.append(Conflict("bay_over", "warning", plan.index, middle,
                                          {"span": round(2 * radius + 2 * EPS, 2), "limit": strategy.span}))
        storey = storeys[plan.index]
        out.facts.append({
            "storey": plan.index, "walls": len(plan.walls), "external": len(plan.external),
            "loose": len(plan.loose), "nodes": len(plan.nodes), "cells": plan.cells,
            "openings": sum(len(w.openings) for w in plan.walls), "rooms": len(plan.rooms),
            "clear": sorted({room.name or room.key for _p, room in plan.rooms
                             if room.zone == "forbidden" or (room.zone != "allowed" and room.use in bd.KEPT_CLEAR)}),
            "lines": len(plan.structural), "contour": plan.footprint is not None,
            "unread": int(getattr(storey, "unread", 0) or 0)})
        if plan.walls and plan.footprint is None:
            out.conflicts.append(Conflict("no_contour", "note", plan.index))

    opened = {}                 # (0.694) storey -> [(void, its plan)]: what goes through the slab over it
    for plan in plans:                                  # (0.693) the slab over each storey
        if plan.footprint is None:
            continue
        roof = plan.index == len(plans) - 1
        storey = storeys[plan.index]
        level = round(storey.level + storey.height, 4)
        whole = plan.footprint.buffer(edge, join_style="mitre", mitre_limit=5.0) if edge > 0 else plan.footprint
        through = []
        for void in sorted(voids, key=lambda v: v.key):
            hole = op.region(void) if op.goes_through(void, level) else None
            if hole is not None and hole.intersection(whole).area > op.LEAST:
                through.append((void, hole))
        opened[plan.index] = through
        out.facts[plan.index]["through"] = [void.name or void.key for void, _hole in through]
        if slabs == "none" or (roof and slabs == "floors"):
            continue
        if not through:
            for outline, holes, area in slab_outlines(plan.footprint, edge):
                out.slabs.append(Slab(plan.index, level, outline, holes, round(area, 2), roof))
            continue
        for outline, holes, area in slab_outlines(whole.difference(unary_union([hole for _v, hole in through]))):
            piece = Polygon(outline, holes)             # (an opening inside it, or a notch in its edge: beside it)
            out.slabs.append(Slab(plan.index, level, outline, holes, round(area, 2), roof,
                                  tuple(void.key for void, hole in through if piece.distance(hole) < 0.01)))
    for plan in plans if slabs != "none" else ():
        if plan.footprint is None:
            continue
        roof = plan.index == len(plans) - 1
        above = plans[plan.index + 1].footprint if not roof else None
        if above is not None:
            past = above.difference(plan.footprint.buffer(edge + 0.01, join_style="mitre", mitre_limit=5.0))
            if past.area > 0.5:
                middle = past.representative_point()
                out.conflicts.append(Conflict("overhang", "warning", plan.index + 1,
                                              (round(middle.x, 3), round(middle.y, 3)),
                                              {"area": round(float(past.area), 2)}))

    stacks = []                 # [{"xy", "dir", "top", "base", "why"}]
    present = {k: [] for k in range(len(plans))}        # storey -> the stacks standing on it
    states = {}                 # (stack, storey) -> state
    there = {k: [s for s in standing if s.storey == k] for k in range(len(plans))}

    def below(xy, index):
        """What a column at `xy` on storey `index` costs on the storeys under it."""
        total = 0.0
        for plan in plans[:index]:
            state, _what = state_at(plan, xy, MARGIN + short / 2)
            if state in NO_GO:
                total += FORBIDDEN
            elif state in (ROOM, OUTSIDE):
                total += strategy.free
            elif any(math.dist(xy, n) <= SNAP for n in plan.nodes):
                total -= 0.05
        return total

    def stand(index, point):
        """The column that is at `point` on a storey — one that comes from above, or one that is there and stays:
        how a beam names it, or None."""
        near = next((s for s in present[index] if math.dist(stacks[s]["xy"], point) <= SNAP), None)
        if near is not None:
            return ("new", near)
        column = next((c for c in there[index] if math.dist(c.xy, point) <= SNAP), None)
        return ("there", column.key) if column is not None else None

    def carry(index, k, state, what):
        """(0.692) A beam on storey `index` to hold up the stack k, which cannot stand on it: from wall to wall
        through its place — beside the door or the window it is over, or the shorter way across the room to be kept
        clear —, a column at each end (one that is there, or a new one that goes on down). Returns the beam's span,
        or None: no beam can be proposed."""
        plan, xy = plans[index], stacks[k]["xy"]
        options = []
        if state == OPENING:
            wall = next((w for w in plan.walls if w.key == what), None)
            ends = _beside(wall, xy, MARGIN + half) if wall is not None else None
            if ends is not None:
                options.append(ends)
        else:
            d = np.asarray(stacks[k]["dir"], dtype=float)
            for way in (d, np.array((-d[1], d[0]))):
                ends = [_reach(plan, xy, way * sense) for sense in (-1.0, 1.0)]
                if None not in ends:
                    options.append(ends)
        best = None
        for ends in options:
            span = math.dist(ends[0][0], ends[1][0])
            if not 2 * SNAP < span <= TRANSFER_MOST:
                continue
            score = span
            for point, _along in ends:
                if stand(index, point) is not None:
                    continue
                if state_at(plan, point, MARGIN + half)[0] != WALL:
                    score = math.inf
                    break
                score += NODE + below(point, index)
            if score < FORBIDDEN / 2 and (best is None or score < best[0] - 1e-9):
                best = (score, ends, span)
        if best is None:
            return None
        _score, ends, span = best
        refs = []
        for point, along in ends:
            ref = stand(index, point)
            if ref is None:
                stacks.append({"xy": point, "at": point, "dir": along, "top": index, "base": 0, "why": "transfer"})
                ref = ("new", len(stacks) - 1)
                present[index].append(ref[1])
                states[(ref[1], index)] = WALL
            refs.append(ref)
        if refs[0] == refs[1]:
            return None
        same = next((b for b in out.beams if b.storey == index and {b.a, b.b} == set(refs)), None)
        if same is not None:
            same.carries += (k,)
        else:
            over = span > strategy.span + 0.01
            out.beams.append(Beam(index, refs[0], refs[1], round(span, 3), over, ends[0][0], ends[1][0], (k,)))
            if over:
                out.conflicts.append(Conflict("transfer_long", "warning", index, xy,
                                              {"span": round(span, 2), "limit": strategy.span}))
        return span

    def held(index, k, state, what, span):
        """What is said of the stack k, which stops over storey `index`: on a transfer beam (span), or on nothing."""
        data = {"under": state, "what": what, "storey_under": index}
        if span is None:
            out.conflicts.append(Conflict("planted", "error", index + 1, stacks[k]["xy"], data))
            return
        stacks[k]["on_beam"] = True
        out.transfers += 1
        out.conflicts.append(Conflict("transfer", "warning", index + 1, stacks[k]["xy"],
                                      dict(data, span=round(span, 2))))

    for index in range(len(plans) - 1, -1, -1):
        plan = plans[index]
        stopped, waiting = [], []
        if index + 1 < len(plans):                      # the columns of the storey above come down
            for k in present[index + 1]:
                stack = stacks[k]
                state, what = state_at(plan, stack["xy"], MARGIN + short / 2)
                if state in NO_GO:
                    stack["base"] = index + 1
                    stopped.append((k, state, what))
                    continue
                present[index].append(k)
                states[(k, index)] = state
                if state != WALL:
                    out.conflicts.append(Conflict("free_standing" if state == ROOM else "outside", "warning",
                                                  index, stack["xy"], {"what": what}))
        for k, state, what in stopped:                  # (0.692) …and those that cannot start on a beam
            line = state == OPENING and any(plan.walls[i].key == what for i in plan.structural)
            if line:                                    # (over a support line's door: the line's own beam, below)
                waiting.append((k, state, what))
            else:
                held(index, k, state, what, carry(index, k, state, what))
        junctions = {}
        for i in plan.structural:
            for n in plan.along[i]:
                junctions[n] = junctions.get(n, 0) + 1
        chains = _chains(plan)
        ends = {n for chain in chains for n in (chain.nodes[0][1], chain.nodes[-1][1])}
        for chain in chains:
            gaps = [(a - MARGIN - half, b + MARGIN + half) for a, b in chain.blocked]
            found = []          # [(t, cost, must, ref, why)]
            for k in present[index]:
                t = _on_chain(chain, stacks[k]["xy"])
                if t is not None:
                    found.append((t, 0.0, True, ("new", k), "through", None))
            for column in there[index]:
                t = _on_chain(chain, column.xy)
                if t is not None:
                    found.append((t, 0.0, True, ("there", column.key), "there", None))
            taken = [f[0] for f in found]
            for t, n in chain.nodes:
                if any(abs(t - other) <= SNAP for other in taken):
                    continue
                end = n in ends                         # (a line ends here: its column is every line's)
                if not end and any(a < t < b for a, b in gaps):
                    continue
                xy = tuple(chain.origin + chain.d * t)
                cost = (NODE if junctions.get(n, 0) > 1 else NODE + 0.1) + below(xy, index)
                found.append((t, max(cost, 0.2), end, None, "end" if end else "node", n))
                taken.append(t)
            steps = int(chain.length / STEP)
            for m in range(1, steps + 1):
                t = m * STEP
                if t >= chain.length - TOL or any(abs(t - other) <= SNAP for other in taken) \
                        or any(a < t < b for a, b in gaps):
                    continue
                xy = tuple(chain.origin + chain.d * t)
                found.append((t, max(FREE + below(xy, index), 0.2), False, None, "wall", None))
            found.sort(key=lambda f: (round(f[0], 4), f[4]))
            if len(found) < 2:
                continue
            chosen = _choose([(f[0], f[1], f[2]) for f in found], strategy.span, strategy.least)
            refs = []
            for k in chosen:
                t, _cost, _must, ref, why, node = found[k]
                if ref is None:
                    xy = tuple(round(float(v), 4) + 0.0 for v in chain.origin + chain.d * t)
                    near = next((s for s in present[index] if math.dist(stacks[s]["xy"], xy) <= SNAP), None)
                    if near is None:
                        at = xy
                        if node is not None and (t <= TOL or t >= chain.length - TOL):
                            # the line ends here: the column inside the wall, its end at the corner's outer face
                            across = max((plan.walls[i].thickness / 2 for i in range(len(plan.walls))
                                          if i not in chain.walls and node in plan.along[i]), default=0.0)
                            inward = min(max(0.0, half - across), chain.length / 2)
                            moved = chain.origin + chain.d * (t + inward if t <= TOL else t - inward)
                            at = tuple(round(float(v), 4) + 0.0 for v in moved)
                        stacks.append({"xy": xy, "at": at,
                                       "dir": (round(float(chain.d[0]), 6) + 0.0, round(float(chain.d[1]), 6) + 0.0),
                                       "top": index, "base": 0, "why": why})
                        near = len(stacks) - 1
                        present[index].append(near)
                        states[(near, index)] = WALL
                    ref = ("new", near)
                refs.append((t, ref))
            for (t0, a), (t1, b) in zip(refs, refs[1:]):
                if a == b:
                    continue
                gap = t1 - t0
                over = gap > strategy.span + 0.01
                out.beams.append(Beam(index, a, b, round(gap, 3), over,
                                      tuple(round(float(v), 4) + 0.0 for v in chain.origin + chain.d * t0),
                                      tuple(round(float(v), 4) + 0.0 for v in chain.origin + chain.d * t1)))
                if over:
                    middle = tuple(round(float(v), 3) for v in chain.origin + chain.d * (t0 + t1) / 2)
                    out.conflicts.append(Conflict("span_over", "warning", index, middle,
                                                  {"span": round(gap, 2), "limit": strategy.span}))
        for k, state, what in waiting:
            beam = next((b for b in out.beams if b.storey == index and _over(b, stacks[k]["xy"])), None)
            if beam is not None:
                beam.carries += (k,)
            held(index, k, state, what, beam.span if beam is not None else None)

    for k, stack in enumerate(stacks):
        for index in range(stack["base"], stack["top"] + 1):
            if k in present[index]:
                out.columns.append(Column(index, stack["xy"], stack["dir"], k,
                                          stack["why"] if index == stack["top"] else "through",
                                          states.get((k, index), WALL), stack["at"],
                                          bool(stack.get("on_beam")) and index == stack["base"]))
    out.columns.sort(key=lambda c: (c.storey, c.xy))
    out.beams.sort(key=lambda b: (b.storey, b.a, b.b))
    out.stacks = len(stacks)
    out.continuous = sum(1 for s in stacks if s["base"] == 0)
    _fit(out, plans, (short, long_), strategy)
    for index, through in sorted(opened.items()):       # (0.694) what stands in the way of a stair or a shaft
        for void, hole in through:
            inner = hole.buffer(-0.05)
            if inner.is_empty:
                continue
            said = {"kind": void.kind, "name": void.name or void.key}
            across = [LineString([b.p0, b.p1]).intersection(inner) for b in out.beams
                      if b.storey == index and b.p0 is not None and b.p1 is not None]
            across = [part for part in across if not part.is_empty and part.length > 0.0]
            length = sum(part.length for part in across)
            if length > 0.20:                           # (a beam across the opening — over the way up —, said once)
                middle = unary_union(across).centroid
                out.conflicts.append(Conflict("void_beam", "warning", index, (round(middle.x, 3), round(middle.y, 3)),
                                              dict(said, length=round(float(length), 2))))
            for column in out.columns:                  # (a column standing in it)
                at = column.at or column.xy
                if column.storey == index and inner.contains(Point(at)):
                    out.conflicts.append(Conflict("void_column", "warning", index,
                                                  (round(float(at[0]), 3), round(float(at[1]), 3)), dict(said)))
    out.conflicts.sort(key=lambda c: (("error", "warning", "note").index(c.level), c.storey, c.code,
                                      c.xy or (0.0, 0.0)))
    return out


def _box(xy, x_dir, half_long, half_short):
    d = np.asarray(x_dir, dtype=float)
    n = np.array((-d[1], d[0]))
    c = np.asarray(xy, dtype=float)
    return Polygon([c + d * half_long * sx + n * half_short * sy for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))])


def _fit(out, plans, size, strategy):
    """What the columns chosen do not fit: a door or a window they stand in, a wall thinner than they are, another
    column too near."""
    short, long_ = size
    for column in out.columns:
        plan = plans[column.storey]
        box = _box(column.at, column.x_dir, long_ / 2, short / 2)
        for wall in plan.walls:
            d, _length = _unit(wall.a, wall.b)
            n = np.array((-d[1], d[0])) * (wall.thickness / 2)
            for s0, s1 in wall.openings:
                a, b = np.asarray(wall.a) + d * s0, np.asarray(wall.a) + d * s1
                gap = Polygon([a - n, b - n, b + n, a + n])
                if gap.is_valid and box.intersection(gap).area > 1e-4:
                    out.conflicts.append(Conflict("in_opening", "error", column.storey, column.xy,
                                                  {"wall": wall.key}))
        if column.state == WALL:
            _state, key = state_at(plan, column.xy, 0.0)
            wall = next((w for w in plan.walls if w.key == key), None)
            if wall is not None and short > wall.thickness + 0.011:
                out.conflicts.append(Conflict("wider_than_wall", "note", column.storey, column.xy,
                                              {"wall": key, "column": short, "thickness": wall.thickness}))
    by_storey = {}
    for column in out.columns:
        by_storey.setdefault(column.storey, []).append(column)
    for index, columns in by_storey.items():
        for k, a in enumerate(columns):
            for b in columns[k + 1:]:
                if math.dist(a.at, b.at) < CLOSE:
                    out.conflicts.append(Conflict("close", "note", index, a.xy,
                                                  {"distance": round(math.dist(a.at, b.at), 2)}))
