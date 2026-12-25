"""(0.754) The way of a pipe, of two side by side, or of a duct through a building in three dimensions (docs/ARQSYNTH_AUTOMEP.md §7-Y):
square to the building, from where it has to leave to where it may arrive, through nothing that is in the way, and — of the ways there are —
the cheapest: its length, its bends, and what each metre costs where it goes.

core/mep/routes.py finds a run's way in plan, at the one height its storey has for it; here the height is part of the way: a façade is come
down, a slab is gone through, a void over a ceiling is followed. The same rules of its: every straight piece is long enough for its bends,
and the same building gives the same ways.

Two pipes side by side go as one: their middle line, and on which side of it the first one is. When they turn towards one another's side
the one inside turns first, and they are still side by side; they never cross. What each metre costs is what it costs to both."""

import heapq
import math
from dataclasses import dataclass, field

import numpy as np
import shapely

from . import routes as rt

NEVER = 1e6                     # the cost of a metre where nothing may go
SHUT = 1e3                      # …a piece that costs this much is not gone through
BEND = 1.0                      # m: what a bend costs against length
MOST_LINES = 80                # grid lines in each direction (more: those farthest from the ends left out)
MOST_LOOKED = 60000              # places looked at, at the most: a way harder to find than this is not found
WINDOW = 3.0                    # m: how far round the ends a way is looked for first; then everywhere
KNOTS = 4                       # how many times a way that goes through itself is looked for again
NEAR = 0.002                    # m: two grid lines this near are one
BESIDE = 0.001                  # m: a grid line goes this much beside what is in the way
WAYS = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
UP, DOWN = 4, 5
LEVEL = (0, 1, 2, 3)


@dataclass
class Body:
    """Something in the building: its plan between two heights, already grown by what is to be left round it."""
    ring: object                    # shapely, in plan
    low: float
    high: float
    price: tuple                    # what a metre in it costs more: along the building's first axis, its second, up or down
    lines: bool = True              # whether a way may go right beside it


@dataclass
class Space:
    angle: float = 0.0              # the building's own axis (radians)
    bodies: list = field(default_factory=list)
    lines: list = field(default_factory=list)       # [(x, y)] points whose square lines are good to go along
    heights: list = field(default_factory=list)     # [z] good heights
    kept: dict = field(default_factory=dict, repr=False, compare=False)


@dataclass
class Start:
    at: tuple                       # (x, y, z)
    way: tuple                      # the way it leaves (3D)
    side: tuple = None              # of two: from their middle to the first one
    least: float = 0.10             # m: the first piece is no shorter


@dataclass
class Goal:
    """Where it may arrive: a point, or everywhere of a plan between two heights."""
    at: tuple = None                # (x, y, z)
    ring: object = None             # …or shapely, with
    low: float = 0.0
    high: float = 0.0
    ways: tuple = ()                # the ways it may arrive by (3D); none: any
    side: tuple = None              # of two: the axis they are to be along
    price: float = 0.0


@dataclass
class Way:
    points: list                    # [(x, y, z)]
    sides: list                     # of two: for each piece, from the middle to the first one ([]: it is one)
    cost: float
    goal: int                       # which of the goals


# ---------------------------------------------------------------- directions

def _turned(way, angle):
    """Which of WAYS a direction is in the building's own axes, or None: it is not square to it."""
    x, y = rt._turn([way[:2]], angle)[0]
    v = np.array((x, y, way[2]), float)
    v = v / max(float(np.linalg.norm(v)), 1e-9)
    return next((k for k, w in enumerate(WAYS) if float(np.dot(v, w)) > 0.9999), None)


def _world(k, angle):
    x, y = rt._turn([WAYS[k][:2]], -angle)[0]
    return float(x) + 0.0, float(y) + 0.0, float(WAYS[k][2])


def _back(k):
    return k ^ 1


def turn_side(side, before, after):
    """Of two that turn from one of WAYS to another: the side the first one is on after it."""
    if side // 2 != after // 2:
        return side
    return _back(before) if side == after else before


# ---------------------------------------------------------------- the grid

def _axis(hard, soft, middle):
    """The grid's lines in one direction: the ends' own, then the others — soft: [(how far from the ends what they are of is, where)] — the
    nearest first."""
    out = []
    for v in (round(float(v), 5) for v in hard):        # (the start's first: an end this near its line is on it)
        if all(abs(v - o) > NEAR for o in out):
            out.append(v)
    out.sort()
    room = max(0, MOST_LINES - len(out))
    ends = np.asarray(middle, float)
    extra = sorted((round(far, 2), round(float(np.abs(ends - v).min()), 5), round(float(v), 5)) for far, v in set(soft))
    taken = np.asarray(out)
    for _far, _off, v in extra:
        if room == 0:
            break
        if np.abs(taken - v).min() > NEAR:
            taken = np.append(taken, v)
            room -= 1
    return np.sort(taken)


def _turned_ring(space, ring):
    """(a plan in the building's own axes, its bounds, whether it is a rectangle there), kept with the plan itself."""
    if id(ring) not in space.kept:
        there = shapely.transform(ring, lambda c: rt._turn(c, space.angle))
        box = there.bounds if not there.is_empty else (0.0, 0.0, 0.0, 0.0)
        full = (box[2] - box[0]) * (box[3] - box[1])
        space.kept[id(ring)] = ring, there, box, abs(there.area - full) < 1e-6 + 1e-6 * full
    return space.kept[id(ring)][1:]


def _span(values, low, high):
    """The slice of sorted values strictly between two."""
    return slice(int(np.searchsorted(values, low, "right")), int(np.searchsorted(values, high, "left")))


def _along(told, along, lines, k):
    """(m of each piece of the grid's lines in a plan, its pieces' slice, its lines'), or None: none goes in; k: 0 when they go along the first
    axis."""
    there, box, whole = told
    lo, hi, near, far = box[k], box[k + 2], box[1 - k], box[3 - k]
    on = _span(lines, near, far)
    part = slice(max(int(np.searchsorted(along, lo, "right")) - 1, 0), min(int(np.searchsorted(along, hi, "left")), len(along) - 1))
    if on.stop <= on.start or part.stop <= part.start:
        return None
    along = along[part.start:part.stop + 1]
    if whole:
        return np.repeat(np.diff(np.clip(along, lo, hi))[:, None], on.stop - on.start, axis=1), part, on
    out = np.zeros((len(along) - 1, on.stop - on.start))
    ends = np.empty((out.shape[1], 2, 2))
    ends[:, 0, k], ends[:, 1, k], ends[:, :, 1 - k] = lo - 1.0, hi + 1.0, lines[on][:, None]
    parts, of = shapely.get_parts(shapely.intersection(there, shapely.linestrings(ends)), return_index=True)
    boxes = shapely.bounds(parts).reshape(-1, 4)
    for n, a, b in zip(of.tolist(), boxes[:, k].tolist(), boxes[:, k + 2].tolist()):
        if b > a:
            out[:, n] += np.diff(np.clip(along, a, b))
    return out, part, on


def _within(told, us, vs):
    there, box, whole = told
    if whole:
        return ((us > box[0]) & (us < box[2]))[:, None] & ((vs > box[1]) & (vs < box[3]))[None, :]
    gu, gv = np.meshgrid(us, vs, indexing="ij")
    return shapely.contains_xy(there, gu.ravel(), gv.ravel()).reshape(gu.shape)


def _costs(space, bodies, us, vs, zs, half):
    """{(axis, the axis two pipes are side by side along — None: one alone)}: what each piece of the grid costs."""
    axes, shape = (us, vs, zs), (len(us), len(vs), len(zs))
    out = {}
    for a in range(3):
        size = list(shape)
        size[a] -= 1
        long = np.diff(axes[a]).reshape([-1 if k == a else 1 for k in range(3)])
        for w in ((None,) if not half else tuple(k for k in range(3) if k != a)):
            out[(a, w)] = np.broadcast_to(long, size).copy()
    shifts = (0.0,) if not half else (-half, half)
    share = 1.0 / len(shifts)
    for body in bodies:
        if zs[-1] <= body.low - half or zs[0] >= body.high + half:
            continue
        told = _turned_ring(space, body.ring)
        box = told[1]
        if box[2] <= us[0] - half or box[0] >= us[-1] + half or box[3] <= vs[0] - half or box[1] >= vs[-1] + half:
            continue
        inside = {s: _span(zs, body.low - s, body.high - s) for s in {0.0, *shifts}}        # (what lies in it at each shift of the heights)
        for a in (0, 1):
            if not body.price[a]:
                continue
            across = vs if a == 0 else us
            for w in ((None,) if not half else (1 - a, 2)):
                here = {}
                for s in shifts:
                    ks = inside[s if w == 2 else 0.0]
                    if ks.stop <= ks.start:
                        continue
                    off = s if w == 1 - a else 0.0
                    if off not in here:
                        here[off] = _along(told, axes[a], across + off, a)
                    if here[off] is not None:
                        m, part, on = here[off]
                        cost = (m if a == 0 else m.T) * (body.price[a] * share)
                        out[(a, w)][(part, on, ks) if a == 0 else (on, part, ks)] += cost[:, :, None]
        ks = slice(max(int(np.searchsorted(zs, body.low, "right")) - 1, 0), min(int(np.searchsorted(zs, body.high, "left")), len(zs) - 1))
        if not body.price[2] or ks.stop <= ks.start:
            continue
        tall = np.diff(np.clip(zs[ks.start:ks.stop + 1], body.low, body.high)) * (body.price[2] * share)
        for w in ((None,) if not half else (0, 1)):
            for s in shifts:
                pu, pv = us + (s if w == 0 else 0.0), vs + (s if w == 1 else 0.0)
                iu, iv = _span(pu, box[0], box[2]), _span(pv, box[1], box[3])
                if iu.stop > iu.start and iv.stop > iv.start:
                    out[(2, w)][iu, iv, ks] += _within(told, pu[iu], pv[iv])[:, :, None] * tall
    for cost in out.values():
        cost[cost >= SHUT] = np.inf
    return out


def _left(price, least, bend, falls):
    """[for each of WAYS: what is left to pay from each point of the grid at the least, going that way] — the cheapest way to a goal with its
    bends, but for the length each piece of it must have. price: the same, of arriving there."""
    out = price
    ways = [w for w in range(6) if not (falls and w == UP)]
    views = [(w % 2 == 0, np.moveaxis(least[w // 2], w // 2, 0), np.moveaxis(out[w], w // 2, 0)) for w in ways]
    for _bends in range(60):
        for on, cost, there in views:
            if on:
                for i in range(len(there) - 2, -1, -1):
                    np.minimum(there[i], there[i + 1] + cost[i], out=there[i])
            else:
                for i in range(1, len(there)):
                    np.minimum(there[i], there[i - 1] + cost[i - 1], out=there[i])
        best = [np.minimum(out[2 * a], out[2 * a + 1]) for a in range(3)]
        more = False
        for w in ways:
            a, b = (best[k] for k in range(3) if k != w // 2)
            turned = np.minimum(a, b) + bend
            if not more:
                more = bool((turned < out[w] - 1e-9).any())
            np.minimum(out[w], turned, out=out[w])
        if not more:
            break
    return out


# ---------------------------------------------------------------- the way

def way(space, start, goals, half=0.0, least=0.15, bend=BEND, falls=False, bodies=None, own=0.0):
    """The cheapest Way from a Start to one of the goals, or None: there is none.

    half: half of what two pipes' axes are apart (0: one alone); least: m, the shortest piece between two bends; falls: it never goes up;
    bodies: those of the space it finds, when not all; own: m, how near its own axes may come to each other where it goes by itself again."""
    if not goals:
        return None
    bodies = list(space.bodies if bodies is None else bodies)
    ends = [start.at] + [g.at for g in goals if g.at is not None]
    turned = np.column_stack([rt._turn([p[:2] for p in ends], space.angle), [p[2] for p in ends]])
    low, high = turned.min(axis=0) - WINDOW, turned.max(axis=0) + WINDOW
    for g in goals:
        if g.ring is not None:
            low[2], high[2] = min(low[2], g.low - 0.5), max(high[2], g.high + 0.5)
    whole = (np.full(3, -np.inf), np.full(3, np.inf))
    for lo, hi in ((low, high), whole):
        for _again in range(KNOTS):
            found = _look(space, start, goals, half, least, bend, falls, bodies, lo, hi)
            knot = _knot(space, found, half, own) if found is not None and own else None
            if knot is None:
                break
            bodies.append(knot)
        else:
            found = None
        if found is not None:
            return found
    return None


def _knot(space, found, half, own):
    """What keeps a Way from going again through where it went already: a Body in the way of what crosses there, or None: it does not."""
    lines = beside(found, half) if half else (found.points,)
    pieces = [(k, a, b) for line in lines for k, (a, b) in enumerate(zip(line, line[1:]))]
    for k, a, b in pieces:
        for j, c, d in pieces:
            if j < k + 2:
                continue
            box = [[(min(p[i], q[i]), max(p[i], q[i])) for i in range(3)] for p, q in (_flat(space, a, b), _flat(space, c, d))]
            if any(box[0][i][0] - own >= box[1][i][1] or box[1][i][0] - own >= box[0][i][1] for i in range(3)):
                continue
            along = max(range(3), key=lambda i: box[1][i][1] - box[1][i][0])
            (x0, x1), (y0, y1), (z0, z1) = box[0]
            ring = shapely.Polygon(rt._turn([(x0 - own, y0 - own), (x1 + own, y0 - own), (x1 + own, y1 + own), (x0 - own, y1 + own)], -space.angle))
            return Body(ring, z0 - own, z1 + own, tuple(NEVER if i == along else 0.0 for i in range(3)))
    return None


def _flat(space, a, b):
    """Two points in the building's own axes."""
    return [(float(u), float(v), float(z)) for (u, v), z in zip(rt._turn([a[:2], b[:2]], space.angle), (a[2], b[2]))]


def _grid(space, start, goals, half, least, bodies, lo, hi):
    angle, hard, soft = space.angle, [[], [], []], [[], [], []]
    ends = [start.at] + [g.at for g in goals if g.at is not None]
    for p in ends:
        u, v = rt._turn([p[:2]], angle)[0]
        for k, value in enumerate((u, v, p[2])):
            hard[k].append(value)
            soft[k] += [(0.0, value - least), (0.0, value + least)]
    ends = [(min(h), max(h)) for h in hard]
    for g in goals:
        if g.ring is not None:
            hard[2] += [g.low] if g.high - g.low < 1e-6 else []
    if space.lines:
        for u, v in rt._turn(space.lines, angle).tolist():
            soft[0].append((0.0, u))
            soft[1].append((0.0, v))
    soft[2] += [(0.0, float(z)) for z in space.heights]
    for b in bodies:
        if not b.lines or max(b.price) < SHUT:
            continue
        box = _turned_ring(space, b.ring)[1]
        sides = ((box[0], box[2]), (box[1], box[3]), (b.low, b.high))
        if any(far < lo[k] or near > hi[k] for k, (near, far) in enumerate(sides)):
            continue
        away = float(max(max(near - ends[k][1], ends[k][0] - far, 0.0) for k, (near, far) in enumerate(sides)))
        for k, (near, far) in enumerate(sides):
            for off in ((0.0,) if not half else (0.0, half)):
                soft[k] += [(away, near - BESIDE - off), (away, far + BESIDE + off)]
    return [_axis(hard[k], [(far, v) for far, v in soft[k] if lo[k] < v < hi[k] and math.isfinite(v)], hard[k]) for k in range(3)]


def _look(space, start, goals, half, least, bend, falls, bodies, lo, hi):
    angle = space.angle
    first, side = _turned(start.way, angle), _turned(start.side, angle) if half else None
    if first is None or half and (side is None or side // 2 == first // 2):
        return None
    us, vs, zs = _grid(space, start, goals, half, least, bodies, lo, hi)
    costs = _costs(space, bodies, us, vs, zs, half)
    shape = (len(us), len(vs), len(zs))
    if min(shape) < 2:
        return None
    at = lambda p: tuple(int(np.abs(axis - v).argmin()) for axis, v in zip((us, vs, zs), (*rt._turn([p[:2]], angle)[0], p[2])))        # noqa: E731
    # ---- where it may arrive
    price = np.full((6, *shape), np.inf)
    arrive = {}                                         # {node: [(price, goal, the ways, the axis of the two)]}
    for n, g in enumerate(goals):
        ways = tuple(w for w in (_turned(w, angle) for w in g.ways) if w is not None)
        if g.ways and not ways:
            continue
        axis = _turned(g.side, angle) if g.side is not None and half else None
        axis = None if axis is None else axis // 2
        if g.ring is None:
            nodes = [at(g.at)]
        else:
            on = _within(_turned_ring(space, g.ring), us, vs)
            ks = [int(np.abs(zs - g.low).argmin())] if g.high - g.low < 1e-6 else np.flatnonzero((zs >= g.low - 1e-9) & (zs <= g.high + 1e-9)).tolist()
            nodes = [(int(i), int(j), k) for i, j in zip(*np.nonzero(on)) for k in ks]
        for node in nodes:
            arrive.setdefault(node, []).append((g.price, n, ways, axis))
            for w in ways or range(6):
                price[(w, *node)] = min(price[(w, *node)], g.price)
    if not arrive:
        return None
    left = _left(price, [np.minimum.reduce([c for (a, _w), c in costs.items() if a == k]) for k in range(3)], bend, falls)
    here = at(start.at)
    if not math.isfinite(left[(first, *here)]):
        return None
    # ---- looking for it
    left = memoryview(left)
    lists = {key: memoryview(c) for key, c in costs.items()}
    axes = (us.tolist(), vs.tolist(), zs.tolist())

    def go(node, w, s, most):
        """(the first node `most` m away along a way, or None; what it costs)."""
        a, (di, dj, dk) = w // 2, WAYS[w]
        cost = lists[(a, None if s is None else s // 2)]
        i, j, k = node
        spent, gone, line = 0.0, 0.0, axes[a]
        while gone < most - 1e-9:
            i1, j1, k1 = i + di, j + dj, k + dk
            if not (0 <= i1 < shape[0] and 0 <= j1 < shape[1] and 0 <= k1 < shape[2]):
                return None, 0.0
            spent += cost[i if i < i1 else i1, j if j < j1 else j1, k if k < k1 else k1]
            if spent == math.inf:
                return None, 0.0
            gone += abs(line[(i1, j1, k1)[a]] - line[(i, j, k)[a]])
            i, j, k = i1, j1, k1
        return (i, j, k), spent

    todo, n, best, cheapest, over = [], 0, {}, {}, half - 2 * NEAR

    def push(node, w, s, cost, back):
        nonlocal n
        key = (node, w, None if s is None else s // 2)
        if cost < cheapest.get(key, math.inf) - 1e-9:
            guess = left[w, node[0], node[1], node[2]]
            if guess < math.inf:
                cheapest[key] = cost
                heapq.heappush(todo, (cost + guess, n, node, w, s, back, cost, None))
                n += 1

    node, spent = go(here, first, side, start.least)
    if node is None:
        return None
    push(node, first, side, spent, None)
    found = None
    while todo:
        _guess, _n, node, w, s, back, cost, end = heapq.heappop(todo)
        if end is not None:
            found = (back, end, cost)
            break
        key = (node, w, None if s is None else s // 2)
        if key in best:
            continue
        if len(best) >= MOST_LOOKED:
            return None
        best[key] = (node, w, s, back)
        for more, goal, ways, axis in arrive.get(node, ()):
            if (not ways or w in ways) and (axis is None or s // 2 == axis):
                heapq.heappush(todo, (cost + more, n, node, w, s, key, cost + more, goal))
                n += 1
        on, spent = go(node, w, s, 1e-6)
        if on is not None:
            push(on, w, s, cost + spent, key)
        for turn in range(6):
            if turn // 2 == w // 2 or falls and turn == UP:
                continue
            after = None if s is None else turn_side(s, w, turn)
            # (of two that turn towards each other's side, the one outside goes `half` farther before it turns)
            if s is not None and s // 2 == turn // 2 and (go(node, w, s, over)[0] is None or go(node, _back(turn), after, over)[0] is None):
                continue
            on, spent = go(node, turn, after, least)
            if on is not None:
                push(on, turn, after, cost + spent + bend, key)
    if found is None:
        return None
    # ---- what it is
    key, goal, cost = found
    chain = []
    while key is not None:
        node, w, s, key = best[key]
        chain.append((node, w, s))
    chain.append((here, first, side))
    chain.reverse()
    corners, ways = [here], [(first, side)]
    for (a, w, s), (_b, w1, s1) in zip(chain[1:], chain[2:]):
        if w1 != w:
            corners.append(a)
            ways.append((w1, s1))
    corners.append(chain[-1][0])
    # (a turn's node is where the piece before it ends: the search goes on from there)
    points = []
    for i, j, k in corners:
        x, y = rt._turn([(us[i], vs[j])], -angle)[0]
        points.append((float(x), float(y), float(zs[k])))
    points[0] = tuple(map(float, start.at))
    return Way(points, [_world(s, angle) for _w, s in ways] if half else [], float(cost), goal)


def beside(found, half):
    """([points of the first of two pipes], [of the other]) of a Way of two side by side."""
    points, sides = [np.asarray(p, float) for p in found.points], [np.asarray(s, float) for s in found.sides]
    out = []
    for sign in (half, -half):
        line = [points[0] + sides[0] * sign]
        for k in range(1, len(points) - 1):
            before, after = sides[k - 1], sides[k]
            line.append(points[k] + (before if np.allclose(before, after) else before + after) * sign)
        line.append(points[-1] + sides[-1] * sign)
        out.append([tuple(map(float, p)) for p in line])
    return tuple(out)


def fallen(points, slope):
    """The points of a pipe that falls `slope` m in each metre it goes level: what it falls, the pieces that go down are shorter by."""
    out, down = [tuple(map(float, points[0]))], 0.0
    for k, (a, b) in enumerate(zip(points, points[1:])):
        level = math.dist(a[:2], b[:2])
        down += slope * level
        last = k == len(points) - 2
        out.append((float(b[0]), float(b[1]), float(b[2]) - (0.0 if last and level < 1e-9 else down)))
    return out
