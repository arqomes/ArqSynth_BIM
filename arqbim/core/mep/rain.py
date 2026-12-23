"""(0.741) The rainwater of a building, worked out from its roofs (docs/ARQSYNTH_AUTOMEP.md §7-P; the request's §23): pure geometry and
numbers, nothing of the project's.

- `trace`: where the water of each roof plane goes. A plane is cut into strips along its fall; each strip's water leaves by the edge it
  comes down to — an eave, or over a change of slope to the next plane, or into a valley and along it to where that ends.
- `eaves`: those edges joined into lines a gutter may hang along, each with the water it gets, place by place.
- `outlets`: how many downpipes a run of gutters needs and where, among the places the building has for them: the fewest that carry the
  water, then those by a corner of the building, then the evenest.
- `drains`: the same for a flat roof, whose water goes to the nearest drain.

Where a downpipe can go down is the building's to say: model/mep_rain_places.py.

What is of the regulation (DR 23/95, read at its source) says its article; the rest is TO CONFIRM (docs/VALORES-A-CONFIRMAR.md §33)."""

import math
from dataclasses import dataclass, field

import numpy as np
from shapely.geometry import Point

from .. import rainwater

FLAT = 0.02                         # the slope under which a plane is a flat roof: it is drained by drains, not by an eave
NEXT = 0.05                         # m: the plane past an edge goes on from it when it is this near its height there
STEP = 0.01                         # m: how far past an edge the plane there is looked for
LEVEL = 0.02                        # an eave that rises more than this along it cannot have a level gutter
LEAST_EAVE = 0.30                   # m: a shorter eave gets no gutter of its own
CRUMB = 0.005                       # m²: …what a strip of the roof's rounding is
LEAST_WATER = 0.05                  # m² of roof: less than this is no water
JOINED = 0.05                       # m: two eaves' ends this near are one run of gutters round the corner
CORNER = 0.30                       # m: water a valley brings this near an eave falls into that eave's gutter

SECTIONS = ((0.15, 0.10), (0.20, 0.125), (0.25, 0.15), (0.30, 0.20))        # m: (width, depth) a gutter is chosen among: TO CONFIRM
WATER = 0.7                         # the water's height in a gutter, of its own: no more (DR 23/95, art. 227.º d))
PIPES = (("esgoto_75", 0.075), ("esgoto_90", 0.090), ("esgoto_110", 0.110), ("esgoto_125", 0.125), ("esgoto_160", 0.160))
BORE = 0.92                         # a pipe's inside, of its diameter (as the gutters' downpipes were checked for: model/rain_calc.py)
LEAST_PIPE = 0.050                  # m: the least a downpipe may be (art. 232.º)
REACH = 12.0                        # m: the farthest the water runs along a gutter to its downpipe: TO CONFIRM
FLAT_REACH = 12.0                   # m: …and over a flat roof to its drain: TO CONFIRM
OVER_DRAIN = 0.035                  # m: the water over a flat roof's drain: TO CONFIRM
IN_END = 0.20                       # m: an outlet is no nearer than this to its gutter's end
GRID = 1.00                         # m: how near each other the places looked at along a gutter are
OFF_CORNER = 0.12                   # m: from a building's corner to the axis of a downpipe beside it
BY_CORNER = 0.35                    # m: …and up to here it still is beside it
OFF_WALL = 0.03                     # m: from the wall to the pipe
MOST_OUT = 2.50                     # m: an eave farther out than this from its wall: no pipe goes back to it
STRAIGHT = 0.12                     # m: this near where it should be, a downpipe goes straight down with no bends
UNDER_EAVE = 0.05                   # m: the pipe goes back under the eave this much lower than it
SHIFT = 10.0                        # diameters: a downpipe moves aside no more than this, or it is a collector there (art. 233.º 2, 3)
STUB_FALL = 0.02                    # the short pipe from a flat roof's drain to the front falls this much (no less than 0,5 %: art. 214.º 5 b))
APART = 0.60                        # m: two outlets of a run are no nearer than this
MOST = 12                           # downpipes of one run
TWO = 2                             # drains of a flat roof with a parapet: when one is blocked, there is the other: TO CONFIRM…
TWO_FROM = 25.0                     # m²: …from this size on: TO CONFIRM


# ---------------------------------------------------------------- what they carry

def gutter_section(width, depth, half_round=False, height=WATER):
    """mm² of a gutter's section up to `height` of its depth (a half-round one's depth is half its width)."""
    if not half_round:
        return width * 1000.0 * depth * 1000.0 * height
    r = width * 500.0
    d = r * height                                      # (a segment of a circle, from its bottom)
    return r * r * math.acos((r - d) / r) - (r - d) * math.sqrt(max(2.0 * r * d - d * d, 0.0))


def gutter_carries(width, depth, half_round=False):
    """l/s a level gutter carries with the water no higher than the regulation lets it."""
    return rainwater.gutter_capacity(gutter_section(width, depth, half_round), half_round)


def head_of(width, depth, half_round=False):
    """m of water over a gutter's outlet."""
    return WATER * (width / 2.0 if half_round else depth)


def pipe_carries(diameter, head=None):
    """l/s a downpipe of this diameter (m, outside) carries: what falls down it and — head: m of water over its mouth — what gets in."""
    bore = diameter * BORE
    down = rainwater.downpipe_capacity(bore * 1000.0)
    return down if head is None else min(down, rainwater.mouth_capacity(bore * 1000.0, head * 1000.0))


def pipe_for(flow, head=None, least=0):
    """The place in PIPES of the smallest that carries a flow (None: not known — the smallest there is), or None: none does."""
    if flow is None:
        return least
    return next((k for k in range(least, len(PIPES)) if pipe_carries(PIPES[k][1], head) >= flow - 1e-9), None)


# ---------------------------------------------------------------- where the water goes

@dataclass
class Plane:
    """A plane of a roof, open to the sky."""
    roof: str                       # its roof's id
    ring: object                    # its outline in plan (shapely Polygon)
    z: tuple                        # (a, b, c): its height is a·x + b·y + c
    fall: tuple = None              # the way its water runs (2,), unit; None: flat

    def height(self, p):
        return self.z[0] * p[0] + self.z[1] * p[1] + self.z[2]


def plane(roof, ring, normal, at):
    """The Plane with this normal (up) through a point."""
    nx, ny, nz = (float(v) for v in normal)
    a, b = -nx / nz, -ny / nz
    slope = math.hypot(a, b)
    return Plane(roof, ring, (a, b, float(at[2]) - a * float(at[0]) - b * float(at[1])), (-a / slope, -b / slope) if slope >= FLAT else None)


@dataclass
class Leaves:
    """Water leaving a roof over a piece of an edge."""
    a: tuple                        # (x, y, z)
    b: tuple
    out: tuple                      # (x, y): the way out of the roof, across the edge
    area: float                     # m² in plan of the roof whose water it is
    roof: str


@dataclass
class Water:
    leaves: list = field(default_factory=list)          # [Leaves]
    held: list = field(default_factory=list)            # [((x, y, z), m², roof)]: water that ends in a level valley, or inside a roof
    flat: list = field(default_factory=list)            # [Plane] the flat ones


def _edges(ring):
    """[(p, q, (x, y) out of it)] of a polygon's sides, holes too."""
    out = []
    for loop, sign in ((ring.exterior, 1.0), *((h, -1.0) for h in ring.interiors)):
        pts = [tuple(map(float, p[:2])) for p in loop.coords]
        area2 = sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(pts, pts[1:]))
        turn = 1.0 if area2 * sign > 0 else -1.0
        for p, q in zip(pts, pts[1:]):
            d = math.dist(p, q)
            if d > 1e-6:
                out.append((p, q, ((q[1] - p[1]) / d * turn, -(q[0] - p[0]) / d * turn)))
    return out


def _strips(ring, fall):
    """[(v0, v1, u in at v0, at v1, u out at v0, at v1, the edge it goes out by)]: a polygon cut along its fall — u along it, v across."""
    u, v = np.asarray(fall), np.array((-fall[1], fall[0]))
    edges = []
    for p, q, out in _edges(ring):
        a, b = (float(np.dot(p, v)), float(np.dot(p, u))), (float(np.dot(q, v)), float(np.dot(q, u)))
        if abs(a[0] - b[0]) > 1e-7:
            edges.append((*(sorted((a, b))), (p, q, out)))
    cuts = sorted({round(e[0][0], 6) for e in edges} | {round(e[1][0], 6) for e in edges})
    found = []
    for v0, v1 in zip(cuts, cuts[1:]):
        if v1 - v0 < 1e-5:
            continue
        mid, here = (v0 + v1) / 2, []
        for a, b, edge in edges:
            if a[0] <= mid <= b[0]:
                at = lambda x: a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0])            # noqa: E731, B023
                here.append((at(mid), at(v0), at(v1), edge))
        here.sort(key=lambda h: h[0])
        for (_m0, i0, i1, _e), (_m1, o0, o1, edge) in zip(here[::2], here[1::2]):
            found.append((v0, v1, i0, i1, o0, o1, edge))
    return found


class _Tracer:
    def __init__(self, planes):
        self.planes = [p for p in planes if p.fall is not None]
        self.strips = [_strips(p.ring, p.fall) for p in self.planes]
        self.out = Water()
        self.level = [p for p in planes if p.fall is None]
        self.valleys = []                               # [(its low end, its high end, m², roof)]

    def next_plane(self, face, at, out):
        """The place of the plane that goes on from an edge of another, or None: there the roof ends."""
        p = (at[0] + out[0] * STEP, at[1] + out[1] * STEP)
        z, here = face.height(p), Point(*p)
        best = None
        for j, other in enumerate(self.planes):
            gap = abs(other.height(p) - z)
            if other is not face and gap <= NEXT and other.ring.distance(here) < 1e-6 and (best is None or gap < best[0]):
                best = (gap, j)
        return best[1] if best is not None else None

    def leave(self, k, v0, v1, u0, u1, edge, area, depth):
        """A strip's water at the edge it comes down to: over it, on to the next plane, or into a valley."""
        face = self.planes[k]
        u, v = np.asarray(face.fall), np.array((-face.fall[1], face.fall[0]))
        a, b = (tuple(float(c) for c in u * uu + v * vv) for uu, vv in ((u0, v0), (u1, v1)))
        out, middle = edge[2], ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        j = self.next_plane(face, middle, out)
        if j is None:
            self.out.leaves.append(Leaves((*a, face.height(a)), (*b, face.height(b)), out, area, face.roof))
            return
        on = self.planes[j]
        if on.fall[0] * out[0] + on.fall[1] * out[1] <= FLAT:       # (it falls back to this edge too: a valley)
            ends = sorted(((face.height(p), p) for p in edge[:2]))
            (low, p), (high, q) = ends
            self.valleys.append(((*p, low), (*q, high), area, face.roof))
            return
        self.enter(j, a, b, out, area, depth, (*middle, face.height(middle)), face.roof)

    def enter(self, j, a, b, out, area, depth, middle, roof):
        """Water that comes on to a plane over a piece of its edge, a to b."""
        on = self.planes[j]
        if depth > 80:
            self.out.held.append((middle, area, roof))
            return
        ju, jv = np.asarray(on.fall), np.array((-on.fall[1], on.fall[0]))
        lo, hi = sorted((float(np.dot(a, jv)), float(np.dot(b, jv))))
        here, got = float(np.dot(np.asarray(middle[:2]) + np.asarray(out) * STEP, ju)), 0.0
        for s0, s1, i0, i1, o0, o1, down in self.strips[j]:
            x0, x1 = max(lo, s0), min(hi, s1)
            if hi - lo < 1e-6:                          # (it comes in at a point)
                share = 1.0 if s0 <= lo <= s1 and got == 0.0 else 0.0
                x0, x1 = s0, s1
            else:
                share = max(x1 - x0, 0.0) / (hi - lo)
            if share <= 1e-9:
                continue
            at = lambda x, p, q: p + (q - p) * (x - s0) / (s1 - s0)                         # noqa: E731, B023
            mid = (x0 + x1) / 2
            if on.ring.interiors and not at(mid, i0, i1) - 0.05 <= here <= at(mid, o0, o1) + 0.05:
                continue
            got += share
            self.leave(j, x0, x1, at(x0, o0, o1), at(x1, o0, o1), down, area * share, depth + 1)
        if got < 1.0 - 1e-6 and area * (1.0 - got) > LEAST_WATER:
            self.out.held.append((middle, area * (1.0 - got), roof))

    def spill(self, face):
        """A flat plane with others that fall away from it (the top of a vault, of a mansard): its water goes over to them, by the metre."""
        over = []
        for p, q, out in _edges(face.ring):
            middle = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
            j = self.next_plane(face, middle, out)
            if j is not None and self.planes[j].fall[0] * out[0] + self.planes[j].fall[1] * out[1] > FLAT:
                over.append((j, p, q, out, middle))
        whole = sum(math.dist(p, q) for _j, p, q, _o, _m in over)
        if whole < 1e-3:
            self.out.flat.append(face)
            return
        for j, p, q, out, middle in over:
            self.enter(j, p, q, out, face.ring.area * math.dist(p, q) / whole, 1, (*middle, face.height(middle)), face.roof)

    def run(self):
        for k, strips in enumerate(self.strips):
            for v0, v1, i0, i1, o0, o1, edge in strips:
                area = (v1 - v0) * ((o0 - i0) + (o1 - i1)) / 2.0
                if area > 1e-6:
                    self.leave(k, v0, v1, o0, o1, edge, area, 0)
        for face in self.level:
            self.spill(face)
        self.along_valleys()
        return self.out

    def along_valleys(self):
        """What came into the valleys, down each to where it ends: a level eave there, or another valley."""
        level = [x for x in self.out.leaves if x.area > CRUMB and math.dist(x.a[:2], x.b[:2]) > 1e-3
                 and abs(x.a[2] - x.b[2]) <= LEVEL * math.dist(x.a[:2], x.b[:2])]
        for low, high, area, roof in self.valleys:
            at, seen = low, {(low, high)}
            if low[2] > high[2] - 1e-6 or (high[2] - low[2]) < FLAT * math.dist(low[:2], high[:2]):
                self.out.held.append((low, area, roof))
                continue
            while True:
                eave = min(level, key=lambda x: _gap(at, x.a, x.b), default=None)
                if eave is not None and _gap(at, eave.a, eave.b) <= CORNER and abs(eave.a[2] - at[2]) <= 0.30:
                    a = _foot(at, eave.a, eave.b)
                    self.out.leaves.append(Leaves(a, a, eave.out, area, roof))
                    break
                on = next(((lo, hi) for lo, hi, _a, _r in self.valleys if (lo, hi) not in seen and math.dist(hi, at) < 0.10
                           and lo[2] < hi[2] - 1e-6), None)
                if on is None:
                    self.out.held.append((at, area, roof))
                    break
                seen.add(on)
                at = on[0]


def _gap(p, a, b):
    return math.dist(p[:2], _foot(p, a, b)[:2])


def _foot(p, a, b):
    """The nearest point of a segment to p, in plan."""
    d = (b[0] - a[0], b[1] - a[1])
    n = d[0] * d[0] + d[1] * d[1]
    k = 0.0 if n < 1e-12 else min(max(((p[0] - a[0]) * d[0] + (p[1] - a[1]) * d[1]) / n, 0.0), 1.0)
    return tuple(a[i] + (b[i] - a[i]) * k for i in range(3))


def trace(planes):
    """The Water of a building's roof planes."""
    return _Tracer(planes).run()


# ---------------------------------------------------------------- the eaves

@dataclass
class Eave:
    """A straight edge the water of a roof falls over."""
    a: tuple                        # (x, y, z), a to b with the outside on its right
    b: tuple
    out: tuple                      # (x, y)
    roofs: list = field(default_factory=list)
    loads: list = field(default_factory=list)           # [(from, to, m²)] along it (m from a)

    @property
    def length(self):
        return math.dist(self.a[:2], self.b[:2])

    @property
    def area(self):
        return sum(w for _s, _e, w in self.loads)

    @property
    def level(self):
        return abs(self.a[2] - self.b[2]) <= LEVEL * max(self.length, 1e-9)


def eaves(leaves):
    """[Eave] the water leaves by: pieces on one line, at one height and that touch are one."""
    lines, points = [], []
    for x in leaves:
        if x.area <= CRUMB:
            continue
        if math.dist(x.a[:2], x.b[:2]) < 1e-4:
            points.append(x)
            continue
        d = np.array((-x.out[1], x.out[0]))             # (along it, the outside on its right)
        s0, s1 = float(np.dot(x.a[:2], d)), float(np.dot(x.b[:2], d))
        z0, z1 = x.a[2], x.b[2]
        if s0 > s1:
            s0, s1, z0, z1 = s1, s0, z1, z0
        lines.append((x.out, float(np.dot(x.a[:2], x.out)), s0, s1, z0, z1, x.area, x.roof))
    groups = []
    for line in sorted(lines, key=lambda k: (round(k[0][0], 3), round(k[0][1], 3), round(k[1], 2), k[2])):
        for g in groups:
            way, off, s0, s1, z0, z1 = g[0][:6]
            at = lambda s: z0 + (z1 - z0) * (s - s0) / (s1 - s0)                                # noqa: E731, B023
            if math.dist(way, line[0]) < 1e-3 and abs(off - line[1]) < 0.02 and line[2] <= max(k[3] for k in g) + 0.03 \
                    and abs(at(line[2]) - line[4]) < 0.03 and abs(at(line[3]) - line[5]) < 0.03:
                g.append(line)
                break
        else:
            groups.append([line])
    out = []
    for g in groups:
        way, off = g[0][0], sum(k[1] * (k[3] - k[2]) for k in g) / sum(k[3] - k[2] for k in g)
        d = np.array((-way[1], way[0]))
        s0, s1 = min(k[2] for k in g), max(k[3] for k in g)
        a, b = (tuple(float(c) for c in np.asarray(way) * off + d * s) for s in (s0, s1))
        last = max(g, key=lambda k: k[3])
        out.append(Eave((*a, g[0][4]), (*b, last[5]), tuple(way), sorted({k[7] for k in g}), [(k[2] - s0, k[3] - s0, k[6]) for k in g]))
    for x in points:                                    # (what a valley brings comes in at a point)
        near = min((e for e in out if e.level), key=lambda e: (round(_gap(x.a, e.a, e.b), 2), abs(e.a[2] - x.a[2])), default=None)
        if near is not None:
            s = math.dist(near.a[:2], _foot(x.a, near.a, near.b)[:2])
            near.loads.append((s, s, x.area))
    return out


# ---------------------------------------------------------------- a run of gutters and its downpipes

@dataclass
class Place:
    """Somewhere an outlet may be."""
    s: float                        # m along the run
    cost: float                     # 0: by a corner of the building; more: worse
    data: object = None


@dataclass
class Run:
    """A run of gutters: the water along it, by the metre."""
    length: float
    loads: list                     # [(from, to, m²)]
    closed: bool = False
    seen: dict = field(default_factory=dict, repr=False)            # …what `upto` found already

    def upto(self, s):
        """m² of roof whose water comes in before s."""
        s = round(s, 6)
        if s not in self.seen:
            self.seen[s] = self._upto(s)
        return self.seen[s]

    def _upto(self, s):
        out = 0.0
        for a, b, w in self.loads:
            out += w * (1.0 if s >= b - 1e-9 and s >= a else 0.0 if s <= a else (s - a) / (b - a))
        return out

    def area(self, a, b):
        """…between a and b (b may be past the end of a closed one)."""
        if b <= self.length:
            return max(self.upto(b) - self.upto(a), 0.0)
        return max(self.upto(self.length) - self.upto(a) + self.upto(b - self.length), 0.0)


@dataclass
class Outlets:
    places: list = field(default_factory=list)          # [Place]
    areas: list = field(default_factory=list)           # [m²] each gets
    sides: list = field(default_factory=list)           # [m²] the most that comes to each along one side of its gutter
    reach: float = 0.0                                  # m: the farthest the water runs


def outlets(run, places, rain=None, side_most=None, pipe_most=None, reach=REACH, fixed=()):
    """The Outlets of a run, or None: with these places it cannot be. rain: mm/h (None: not known — only the reach counts); side_most: l/s the
    gutter carries to an outlet from a side; pipe_most: l/s a downpipe carries; fixed: outlets there are already (m along it), to be counted.

    Between two outlets the water parts at the middle (a level gutter). The fewest, then the best places, then the shortest way."""
    places = sorted([*places, *(Place(float(s), -1.0, "fixed") for s in fixed)], key=lambda p: (p.s, p.cost))
    if not places:
        return None
    flow = lambda area: 0.0 if rain is None else rainwater.flow(area, mm_h=rain)                # noqa: E731

    def fits(left, right):
        return (side_most is None or max(flow(left), flow(right)) <= side_most + 1e-9) and (pipe_most is None or flow(left + right) <= pipe_most + 1e-9)
    if not run.closed:
        found = _best_way(run, [(p.s, p) for p in places], fits, reach)
        return _shares(run, found[1]) if found is not None else None
    best = None                                         # (round and round: opened at one of the likeliest places, there at both ends)
    starts = [k for k, p in enumerate(places) if p.cost < 0][:1] or sorted(range(len(places)), key=lambda k: (places[k].cost, places[k].s))[:6]
    for k in starts:
        s0 = places[k].s
        order = [(s0 + (p.s - s0) % run.length, p) for p in places[k:] + places[:k]] + [(s0 + run.length, places[k])]
        found = _best_way(run, order, fits, reach)
        if found is not None and (best is None or found[0] < best[0]):
            out = _shares(run, found[1])
            if pipe_most is None or max(flow(a) for a in out.areas) <= pipe_most + 1e-9:
                best = (found[0], out)
    return best[1] if best is not None else None


def _best_way(run, order, fits, reach):
    """((how many, what they cost, how far the water runs), [Place]) of the best outlets among `order`, [(m along the run, Place)] — a
    closed run's first is there again as its last —, or None."""
    need, last, best = [k for k, (_s, p) in enumerate(order) if p.cost < 0], len(order) - 1, [{} for _p in order]
    cost = lambda k: max(order[k][1].cost, 0.0)                                                  # noqa: E731
    for k, (s, _p) in enumerate(order):                 # (the first of them)
        if run.closed and k or s > reach + 1e-9 and not run.closed or any(m < k for m in need):
            break
        best[k][-1] = ((1, cost(k), 0.0 if run.closed else s), [k], 0.0 if run.closed else run.area(0.0, s))
    done = None
    for k, (s, _p) in enumerate(order):
        for score, path, left in best[k].values():      # (the water that comes to k from its left is known)
            if not run.closed and run.length - s <= reach + 1e-9 and not any(m > k for m in need) and fits(left, run.area(s, run.length)):
                total = (*score[:2], max(score[2], run.length - s))
                done = (total, path) if done is None or total < done[0] else done
            for j in range(k + 1, len(order)):
                gap = order[j][0] - s
                if gap / 2 > reach + 1e-9 or any(k < m < j for m in need) or score[0] >= MOST:
                    break
                if gap < APART:
                    continue
                middle, back = s + gap / 2, run.closed and j == last
                if not fits(left, run.area(s, middle)):
                    break
                into = run.area(middle, order[j][0])
                if back:
                    total = (*score[:2], max(score[2], gap / 2))
                    if fits(into, 0.0) and (done is None or total < done[0]):
                        done = (total, path)
                    continue
                total = (score[0] + 1, score[1] + cost(j), max(score[2], gap / 2))
                if k not in best[j] or total < best[j][k][0]:
                    best[j][k] = (total, path + [j], into)
    if done is None:
        return None
    return done[0], sorted((order[k][1] for k in done[1]), key=lambda p: p.s)


def _shares(run, path):
    """The Outlets at these places, with what comes to each."""
    out = Outlets(path)
    n = len(path)
    for k, p in enumerate(path):
        if run.closed:
            before = (p.s - path[k - 1].s) % run.length if n > 1 else run.length
            after = (path[(k + 1) % n].s - p.s) % run.length if n > 1 else run.length
            left = run.area((p.s - before / 2) % run.length, (p.s - before / 2) % run.length + before / 2)
            right = run.area(p.s, p.s + after / 2)
            out.reach = max(out.reach, before / 2, after / 2)
        else:
            a = 0.0 if k == 0 else (path[k - 1].s + p.s) / 2
            b = run.length if k == n - 1 else (path[k + 1].s + p.s) / 2
            left, right = run.area(a, p.s), run.area(p.s, b)
            out.reach = max(out.reach, p.s - a, b - p.s)
        out.areas.append(left + right)
        out.sides.append(max(left, right))
    return out


# ---------------------------------------------------------------- a flat roof's drains

def samples(ring, step=1.0):
    """[(x, y)] over a polygon, the same area each."""
    x0, y0, x1, y1 = ring.bounds
    step = max(step, math.sqrt(max(ring.area, 1e-9) / 900.0))
    nx, ny = max(int(math.ceil((x1 - x0) / step)), 1), max(int(math.ceil((y1 - y0) / step)), 1)
    out = [(x0 + (i + 0.5) * (x1 - x0) / nx, y0 + (j + 0.5) * (y1 - y0) / ny) for i in range(nx) for j in range(ny)]
    from shapely.prepared import prep
    inside = prep(ring)
    out = [p for p in out if inside.contains(Point(*p))]
    p = ring.representative_point()
    return out or [(p.x, p.y)]


def flat_shares(ring, spots):
    """([m²] of a flat roof whose water goes to each of its drains — the nearest —, m from the farthest place to its drain)."""
    if not spots:
        return [], 0.0
    points = np.asarray(samples(ring), float)
    away = np.stack([np.linalg.norm(points - np.asarray(p, float)[:2], axis=1) for p in spots])
    near = np.argmin(away, axis=0)
    return [float(ring.area) * float(np.count_nonzero(near == k)) / len(points) for k in range(len(spots))], float(away.min(axis=0).max())


def drains(ring, places, rain=None, pipe_most=None, least=1, reach=FLAT_REACH, fixed=()):
    """(the places in `places` — [((x, y), cost)] — of a flat roof's drains, [m²] of each one — the fixed first —, the farthest m) or None:
    there is nowhere for enough of them. fixed: [(x, y)] the drains there are already."""
    spots = np.asarray(samples(ring), float)
    there = [np.linalg.norm(spots - np.asarray(p, float)[:2], axis=1) for p in fixed]
    away = [np.linalg.norm(spots - np.asarray(p, float)[:2], axis=1) for p, _c in places]
    each = float(ring.area) / len(spots)
    most = None if rain is None or pipe_most is None else pipe_most / max(rainwater.flow(1.0, mm_h=rain), 1e-12)     # m² one drain takes

    def look(these):
        """(m² of each, the farthest m, how good it is — less is better)"""
        every = np.stack([*there, *(away[k] for k in these)])
        near, far = np.argmin(every, axis=0), every.min(axis=0)
        areas = [each * float(np.count_nonzero(near == k)) for k in range(len(every))]
        over = max(max(areas) / most - 1.0, 0.0) if most else 0.0
        return areas, float(far.max()), round(10.0 * over + float(far.max()) + 0.6 * float(far.mean()) + sum(places[k][1] for k in these), 4)

    def enough(these):
        if len(there) + len(these) < max(least, 1):
            return False
        areas, far, _score = look(these)
        return far <= reach + 1e-9 and (most is None or max(areas) <= most + 1e-9)

    def search(among):
        """The fewest of these places that are enough, each moved to a better one while there is one; None: they are not enough."""
        chosen = []
        while not (there or chosen) or not enough(chosen):
            if len(chosen) >= min(MOST, len(among)):
                return None
            chosen.append(min((k for k in among if k not in chosen), key=lambda k: (look([*chosen, k])[2], k)))
            for _turn in range(4):
                before = list(chosen)
                for i in range(len(chosen)):
                    rest = chosen[:i] + chosen[i + 1:]
                    chosen[i] = min((k for k in among if k not in rest), key=lambda k: (look([*rest, k])[2], k))
                if chosen == before:
                    break
        return chosen
    every = list(range(len(places)))
    cheap = [k for k in every if places[k][1] <= min(c for _p, c in places) + 1e-9]          # (the good places alone, too: one at a time is not enough
    tries = [c for c in (search(cheap) if len(cheap) < len(every) else None, search(every)) if c is not None]       # to go from the middle of the
    if not tries:                                                                                                  # sides to the corners)
        return None
    chosen = min(tries, key=lambda c: (len(c), look(c)[2] if c or there else 0.0))
    areas, far, _score = look(chosen)
    return chosen, areas, far
