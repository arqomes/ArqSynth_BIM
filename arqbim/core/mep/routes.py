"""(0.723) The way of a network's run through a storey (docs/ARQSYNTH_AUTOMEP.md §12 of the request): square to the
building, from the nearest good point of what is already laid to where it has to get, through no obstacle, and — of the
ways there are — the cheapest: length, bends, and what each metre costs where it goes (a corridor or a bathroom
nothing, a bedroom something, a load-bearing wall a lot).

core/routing.py goes round boxes along one straight line (a branch's); this lays a tree over a whole storey. The same
rule of its: every straight run is long enough for its bends. Deterministic: the same storey gives the same ways."""

import heapq
import math
from dataclasses import dataclass, field

import numpy as np
import shapely
from shapely.geometry import Polygon

BEND = 1.0                  # m: what a bend costs against length: a straight pipe over a room before one round it
WINDOW = 4.0                # m: how far round what is to be joined a way is looked for
TEE_ROOM = 0.20             # m: a tee this far from the ends of the run it is put in, and from another tee
APART = 0.05                # m: a run this near another, along it, is on top of it
MOST_LINES = 90             # grid lines each way (more: the farthest obstacles' sides left out)
MOST_STARTS = 8             # good lines a laid run may be left along
DROP_ROOM = 0.24            # m: a tee this near where a fixture's own comes may leave no room for it
DROP_COST = 1.5             # m: …so another place to leave the run by is worth this much more pipe
CROSSING = 6.0              # m: going through a run at its own height is worth this much more pipe to go round
FORBIDDEN = 1e6             # the cost of a metre where no run may go


@dataclass
class Storey:
    """What a run finds in a storey at its height, in plan."""
    boxes: list = field(default_factory=list)       # [(n, 2) corners]: never through (already grown by the clearance)
    zones: list = field(default_factory=list)       # [(shapely polygon, cost of a metre in it)]
    angle: float = 0.0                              # the building's own axis (radians)
    lines: list = field(default_factory=list)       # points whose square lines are good to run along (corridors)
    corners: list = field(default_factory=list)     # (0.731) [(polygon, what a bend or a tee in it costs more)]


@dataclass
class Laid:
    """A straight run already laid, in plan."""
    a: tuple
    b: tuple
    tees: list = field(default_factory=list)        # [(x, y)] where something already leaves it
    key: object = None                              # whatever the caller tells it by
    drops: list = field(default_factory=list)       # [(x, y)] where a fixture will come onto it: better not left there


@dataclass
class Way:
    points: list                                    # [(x, y)] from the start to the goal
    laid: Laid = None                               # the run it leaves (None: from a given start)
    cost: float = 0.0


def _turn(points, angle):
    c, s = math.cos(-angle), math.sin(-angle)
    p = np.asarray(points, float).reshape(-1, 2)
    return p @ np.array(((c, s), (-s, c)))


def _starts(laid, goal, room, good):
    """The points of a laid run something may leave it by: the foot of the goal on it, near its ends, its middle, and
    where the good lines (a corridor's) cross it."""
    a, b = np.asarray(laid.a, float), np.asarray(laid.b, float)
    d = b - a
    length = float(np.linalg.norm(d))
    if length < 2 * room + 1e-6:
        return []
    d = d / length
    foot = min(max(float(np.dot(goal - a, d)), room), length - room)
    out, lines = [], sorted({round(float(np.dot(np.asarray(q, float) - a, d)), 4) for q in good})
    lines = sorted((s for s in lines if room <= s <= length - room), key=lambda s: (abs(s - foot), s))[:MOST_STARTS]
    beside = [float(np.dot(np.asarray(q, float) - a, d)) + w for q in laid.drops for w in (-DROP_ROOM, DROP_ROOM)]
    for s in (foot, room, length - room, length / 2, *lines, *(s for s in beside if room <= s <= length - room)):
        p = a + d * s
        if all(float(np.linalg.norm(p - np.asarray(q, float))) >= room for q in laid.tees) \
                and all(float(np.linalg.norm(p - q)) > 1e-6 for q in out):
            out.append(p)
    return out


def _lines(values, hard, room):
    """The grid's lines in one direction: the hard ones, and the others that are not on top of one."""
    out = sorted(set(round(float(v), 6) for v in hard))         # (float: numpy's own rounding is not the same)
    extra = sorted(set(round(float(v), 6) for v in values) - set(out), key=lambda v: (min(abs(v - h) for h in out), v))
    return sorted(out + extra[:max(0, room - len(out))])


def _across(p, banned):
    """How many of the runs laid each point is on (their strips, their axes)."""
    count = np.zeros(p.shape[:-1])
    for x0, y0, x1, y1 in banned:
        if x1 - x0 >= y1 - y0:
            count += (np.abs(p[..., 1] - (y0 + y1) / 2) < 1e-6) & (p[..., 0] > x0) & (p[..., 0] < x1)
        else:
            count += (np.abs(p[..., 0] - (x0 + x1) / 2) < 1e-6) & (p[..., 1] > y0) & (p[..., 1] < y1)
    return count


def _edge_costs(p, q, rects, zones, banned):
    """What each straight piece p[i] → q[i] (between two lines of the grid) costs: its length, dearer in the zones it
    goes through and through a run at its height; no way (inf) through a box or on top of a run already laid."""
    length = np.abs(q - p).sum(axis=1)
    cost = length.copy()
    lo, hi = np.minimum(p, q), np.maximum(p, q)
    bad = np.zeros(len(p), bool)
    for x0, y0, x1, y1 in rects:
        bad |= (hi[:, 0] > x0 + 1e-6) & (lo[:, 0] < x1 - 1e-6) & (hi[:, 1] > y0 + 1e-6) & (lo[:, 1] < y1 - 1e-6)
    for x0, y0, x1, y1 in banned:                   # (a laid run's own strip: along it only — across it is a crossing)
        along_x = x1 - x0 >= y1 - y0
        shared = (np.minimum(hi[:, 0], x1) - np.maximum(lo[:, 0], x0)) if along_x else \
                 (np.minimum(hi[:, 1], y1) - np.maximum(lo[:, 1], y0))
        inside = (lo[:, 1] > y0) & (hi[:, 1] < y1) if along_x else (lo[:, 0] > x0) & (hi[:, 0] < x1)
        bad |= inside & (shared > 1e-6)
        middle = (y0 + y1) / 2 if along_x else (x0 + x1) / 2
        k, m = (0, 1) if along_x else (1, 0)
        cost += CROSSING * ((lo[:, m] < middle - 1e-6) & (hi[:, m] > middle + 1e-6)
                            & (lo[:, k] > (x0 if along_x else y0)) & (hi[:, k] < (x1 if along_x else y1)))
    if zones:
        segments = shapely.linestrings(np.stack([p, q], axis=1))
        for polygon, price in zones:
            if price:
                shapely.prepare(polygon)
                near = shapely.intersects(polygon, segments)
                if near.any():                      # (0.731: only those that go out of it are cut)
                    within = near & shapely.contains_properly(polygon, segments)
                    cost[within] += price * length[within]
                    near &= ~within
                    cost[near] += price * shapely.length(shapely.intersection(segments[near], polygon))
    cost[bad] = np.inf
    return cost


def _left(goal, along_x, along_y):
    """(0.731) What is left to pay from each point of the grid, at the least: the cheapest way to the goal, its bends apart."""
    out = np.full((along_y.shape[0], along_x.shape[1]), np.inf)
    out[goal] = 0.0
    while True:
        before = out.copy()
        for cost, there in ((along_x, out), (along_y.T, out.T)):
            for i in range(1, len(there)):
                np.minimum(there[i], there[i - 1] + cost[i - 1], out=there[i])
            for i in range(len(there) - 2, -1, -1):
                np.minimum(there[i], there[i + 1] + cost[i], out=there[i])
        if np.array_equal(before, out):
            return out


def way(storey, goal, laid=(), start=None, start_way=None, goal_way=None, min_run=0.12, taken=(), tee_room=TEE_ROOM,
        bend=BEND, start_shut=None):
    """The cheapest Way to `goal` (2,) — from `start` (2,), or from any good point of the runs `laid` ([Laid]) —, or None
    when there is none.

    start_way: a direction (2,) it may not leave the start along (nor back along it); goal_way: the direction (2,)
    what follows it goes on in from the goal: it may not come from there. min_run: the least length of each run.
    taken: [((2,), (2,))] other runs at its height: dear to cross, never to lie on. tee_room: what a tee asks for on the run
    it is put in (a thick pipe: more). bend: what one costs, in metres of pipe. (0.731) start_shut: the direction (2,) it may not
    leave the start in, while it may leave the other way: what follows the start goes on there."""
    angle = storey.angle
    shut = _turn([start_shut], angle)[0] if start_shut is not None else None
    g = _turn([goal], angle)[0]
    starts = []                                     # [(point turned, the run it is on, its direction or None, its cost)]
    if start is not None:
        d = _turn([start_way], angle)[0] if start_way is not None else None
        starts.append((_turn([start], angle)[0], None, d, 0.0))
    for run in laid:
        d = _turn([np.asarray(run.b, float) - np.asarray(run.a, float)], angle)[0]
        d = d / max(float(np.linalg.norm(d)), 1e-9)
        for p in _starts(run, np.asarray(goal, float), tee_room, storey.lines):
            near = any(math.dist(p, q) < DROP_ROOM for q in run.drops)
            starts.append((_turn([p], angle)[0], run, d, (DROP_COST if near else 0.0) + sum(
                price for z, price in storey.corners if z.contains(shapely.Point(p)))))
    if not starts:
        return None
    if start is not None and float(np.linalg.norm(starts[0][0] - g)) < 1e-6:
        return Way([tuple(map(float, start))], None, 0.0)
    points = np.array([s[0] for s in starts] + [g])
    lo, hi = points.min(axis=0) - WINDOW, points.max(axis=0) + WINDOW
    rects = []
    for box in storey.boxes:
        c = _turn(box, angle)
        r = (*c.min(axis=0), *c.max(axis=0))
        if r[0] < hi[0] and r[2] > lo[0] and r[1] < hi[1] and r[3] > lo[1]:
            rects.append(r)
    # (a box the start or the goal is in does not count: a riser in its own shaft)
    rects = [r for r in rects if not any(r[0] < p[0] < r[2] and r[1] < p[1] < r[3] for p in points)]
    good = _turn(storey.lines, angle) if len(storey.lines) else np.zeros((0, 2))
    axes = []
    runs = [_turn(ends, angle) for ends in [(r.a, r.b) for r in laid] + list(taken)]
    past = max(min_run, 2 * APART)                  # (round the end of a run that is in the way)
    for k in (0, 1):
        extra = [r[k] for r in rects] + [r[k + 2] for r in rects] + list(good[:, k])
        extra += [v for c in runs for v in (c[:, k].min() - past, c[:, k].max() + past)]
        extra += [v + s * min_run for v in (g[k], *(p[0][k] for p in starts[:8])) for s in (-1, 1)]
        axes.append(_lines([v for v in extra if lo[k] < v < hi[k]], list(points[:, k]), MOST_LINES))
    xs, ys = (np.array(a) for a in axes)
    nx, ny = len(xs), len(ys)
    zones = [(shapely.transform(z, lambda c: _turn(c, angle)), price) for z, price in storey.zones]
    banned = []
    for c in runs:
        if min(abs(c[0] - c[1])) < 1e-3:            # (a run square to the building: its strip)
            banned.append((*(c.min(axis=0) - APART), *(c.max(axis=0) + APART)))
    gx, gy = np.meshgrid(xs, ys, indexing="ij")
    nodes = np.stack([gx, gy], axis=-1)
    along_x = _edge_costs(nodes[:-1].reshape(-1, 2), nodes[1:].reshape(-1, 2), rects, zones, banned).reshape(nx - 1, ny) \
        if nx > 1 else np.zeros((0, ny))
    along_y = _edge_costs(nodes[:, :-1].reshape(-1, 2), nodes[:, 1:].reshape(-1, 2), rects, zones, banned) \
        .reshape(nx, ny - 1) if ny > 1 else np.zeros((nx, 0))
    ix = {v: i for i, v in enumerate(xs)}
    iy = {v: i for i, v in enumerate(ys)}

    def node(p):
        return ix[round(float(p[0]), 6)], iy[round(float(p[1]), 6)]
    goal_node = node(g)
    after = _turn([goal_way], angle)[0] if goal_way is not None else None
    ways = ((1, 0), (-1, 0), (0, 1), (0, -1))
    # (the straight distance left is never more than what is left to pay: the ways that lead there are looked at first)
    left = np.abs(xs - xs[goal_node[0]])[:, None] + np.abs(ys - ys[goal_node[1]])[None, :]
    if storey.corners:                              # (0.731: in the ground, where a metre may cost much more than it is long)
        left = _left(goal_node, along_x, along_y)
    through = (CROSSING * _across(nodes, banned)).tolist()
    turning = np.zeros((nx, ny))                    # (0.731)
    for z, price in storey.corners:
        back = _turn(nodes.reshape(-1, 2), -angle)
        turning += price * shapely.contains_xy(z, back[:, 0], back[:, 1]).reshape(nx, ny)
    turning = turning.tolist()
    left, along_x, along_y, gx, gy = left.tolist(), along_x.tolist(), along_y.tolist(), xs.tolist(), ys.tolist()
    todo, n = [], 0
    for k, (p, _run, _d, price) in enumerate(starts):
        i, j = node(p)
        heapq.heappush(todo, (price + left[i][j], n, (i, j), None, None, k, price))
        n += 1
    best, cheapest = {}, {}
    found = None
    while todo:
        _guess, _n, here, last, back, origin, cost = heapq.heappop(todo)
        state = (here, last, origin if last is None else -1)
        if state in best:
            continue
        best[state] = (back, origin)
        if here == goal_node and last is not None:
            found = state
            break
        i0, j0 = here
        if last is not None:
            cost += turning[i0][j0]                 # (whatever it does next, it turns here)
        for w, (di, dj) in enumerate(ways):
            if last is not None and w // 2 == last // 2:
                continue                            # (a run ends in a turn: along the same line it is one longer run)
            if last is None and shut is not None and starts[origin][1] is None and shut[0] * di + shut[1] * dj > 0.9:
                continue
            if last is None and starts[origin][2] is not None:
                d = starts[origin][2]
                if abs(d[0] * di + d[1] * dj) > 0.9:
                    continue                        # (not along the run it leaves)
            i, j, spent, run = i0, j0, 0.0, 0.0
            while True:
                i1, j1 = i + di, j + dj
                if not (0 <= i1 < nx and 0 <= j1 < ny):
                    break
                step = along_x[min(i, i1)][j] if di else along_y[i][min(j, j1)]
                if not step < FORBIDDEN:
                    break
                spent += step
                if last is not None or (i, j) != here:
                    spent += through[i][j]          # (a turn on another run, or straight through it)
                run += abs(gx[i1] - gx[i]) + abs(gy[j1] - gy[j])
                i, j = i1, j1
                if run < min_run - 1e-9:
                    continue
                if (i, j) == goal_node and after is not None and after[0] * di + after[1] * dj < -0.9:
                    continue                        # (it would come back along what follows it)
                price = cost + spent + bend
                if price < cheapest.get((i, j, w), math.inf) - 1e-9:
                    cheapest[(i, j, w)] = price
                    heapq.heappush(todo, (price + left[i][j], n, (i, j), w, state, origin, price))
                    n += 1
    if found is None:
        return None
    chain, state, origin = [], found, best[found][1]
    while state is not None:
        chain.append(state[0])
        state = best[state][0]
    chain.reverse()
    back = [tuple(float(v) for v in _turn([(xs[i], ys[j])], -angle)[0]) for i, j in chain]
    back[-1] = tuple(float(v) for v in goal)
    return Way(back, starts[origin][1], cost)


def axis_of(outlines):
    """The building's own axis (radians, -45° to 45°): the direction its walls run most metres in."""
    count = {}
    for outline in outlines:
        for p, q in zip(outline, list(outline[1:]) + [outline[0]]):
            dx, dy = q[0] - p[0], q[1] - p[1]
            length = math.hypot(dx, dy)
            if length > 0.05:
                angle = round((math.degrees(math.atan2(dy, dx)) + 45.0) % 90.0 - 45.0, 1)
                count[angle] = count.get(angle, 0.0) + length
    if not count:
        return 0.0
    return math.radians(min(count, key=lambda a: (-count[a], abs(a), a)))


def square(at, half, angle):
    """The corners of a square round a point, turned as the building is."""
    c, s = math.cos(angle) * half, math.sin(angle) * half
    return [(at[0] + i * c - j * s, at[1] + i * s + j * c) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


def rectangle(a, b, half):
    """The strip `half` wide on each side of a → b, as a polygon."""
    a, b = np.asarray(a, float)[:2], np.asarray(b, float)[:2]
    d = b - a
    d = d / max(float(np.linalg.norm(d)), 1e-9)
    n = np.array((-d[1], d[0])) * half
    return Polygon([a + n, b + n, b - n, a - n])
