"""(0.743) Where the tank of rainwater goes, and the way of its pipes (docs/ARQSYNTH_AUTOMEP.md §7-R): near the last chamber of the collectors, in the
yard, off the house by as much as it is deep when there is room for it, off whatever else is in the ground; the pipe that fills it straight from
the chamber, or with one turn; and, from its pump, the pipes to the hose taps on the outer walls, in the ground round the house, never through
it. Pure geometry: nothing of the project's.

What is not said to be of the regulation is TO CONFIRM (docs/VALORES-A-CONFIRMAR.md §35)."""

import math
from dataclasses import dataclass, field

import numpy as np
import shapely

from . import plumbing as pl
from . import reuse as ru
from . import routes as rt

FROM_HOUSE = 1.50           # m from the walls to the tank, at the least…
TOO_NEAR = 1.0              # …and what each metre less than its own depth costs, in metres of pipe: its hole would be by the footings
FROM_LIMIT = 0.50           # m from the lot's limit to it
CLEAR = 0.30                # m from it to what else is in the ground
PIPE_CLEAR = 0.15           # m from the pipe that fills it to the same
FARTHEST = 12.0             # m of pipe from the chamber to it, each way
STEP, LEG = 0.10, 0.40      # m: how close to each other the places looked at are, straight on and after a turn
TURN = 3.0                  # m of pipe a turn is worth: a chamber more
NEAREST = 0.60              # m from the chamber's middle to it, at the least
DEEP = 0.30                 # m from the ground to the axis of the pipes to the taps
OVER = 0.05                 # m between one of them and what it goes over or under
UNDER_WATER = 0.10          # m: …and under a pipe of drinking water, which it never goes over
BESIDE = 0.40               # m from the walls: nearer, a pipe goes only to get to its tap…
BESIDE_COST = 6.0           # …and what a metre there costs, in metres
LINES = (0.60, 1.60)        # m from the walls: where they are looked for first (between the house and the rain's collectors; past them)
OUT = 0.60                  # m a pipe goes straight out of the tank before it turns: room for another to leave it there…
REACHES = (OUT, 0.40, 0.25)             # …or less, for what is in its way
RISE = 0.20                 # m: a shorter step up or down than this is not made
APART = 0.10                # m: two of its pipes nearer than this are one
HAIR = 1e-3                 # m
NO_WAY = 5000.0             # a way that costs this goes through the house, or through what it may not: it is none (as rain_out's)


@dataclass
class Place:
    """Where the tank goes."""
    back: tuple                         # (x, y) of the middle of its back
    degrees: float                      # its width's direction
    turned: bool
    inlet: float                        # m along its back
    way: list                           # [(x, y)] of the pipe that fills it, from the chamber to its back
    off: float                          # m from the walls
    corners: list = field(default_factory=list)         # its four in plan
    cost: float = 0.0


def filled(house):
    """A house in plan with what its walls close: nothing is dug in there, whether its rooms are drawn or not."""
    return shapely.union_all([shapely.Polygon(g.exterior) for g in getattr(house, "geoms", [house]) if g.geom_type == "Polygon"])


def inlets(w):
    """Where along its back, `w` wide, the pipe that fills it may come: its two ends and its middle."""
    a, b = ru.WALL + ru.IN_CORNER, w - ru.WALL - ru.IN_CORNER
    return sorted({round(v, 4) for v in (a, w / 2, b)}) if b > a else [w / 2]


def _boxes(back, out, inlet, w, d):
    """The tank in plan for each place (n, 2) of its inlet, `out` the way out from its back: (n, 4) corners' bounds."""
    x = np.array((out[1], -out[0]))
    a, b = back - x * inlet, back + x * (w - inlet) + out * d
    return np.hstack([np.minimum(a, b), np.maximum(a, b)])


def _strip(a, b):
    """The room of a pipe a → b (n, 2) square to the axes."""
    lo, hi = np.minimum(a, b) - PIPE_CLEAR, np.maximum(a, b) + PIPE_CLEAR
    return shapely.box(lo[:, 0], lo[:, 1], hi[:, 0], hi[:, 1])


def place(start, ways, shapes, yard, house, solid, pipes, angle, fits=lambda corners: True):
    """The Place of the tank, or None: there is no room for it.
    start: (x, y) where its pipe leaves the collectors; ways: [(x, y)] the ways it may leave by, square to the building; shapes: [reuse.Shape] one or
    more it may have; yard, house: shapely, where it may be and what it is kept off; solid: shapely, what is in the ground or stands on it, for
    the tank; pipes: …for its pipe; angle: the building's axis; fits(its corners): whether the ground covers it there."""
    turn = lambda g: shapely.transform(g, lambda c: rt._turn(c, angle))                        # noqa: E731
    house = filled(house)
    yard, pipes = yard.difference(house), pipes.union(house)
    yard, house, solid, pipes = turn(yard), turn(house), turn(solid.buffer(CLEAR, join_style=2)), turn(pipes)
    for g in (yard, house, solid, pipes):
        shapely.prepare(g)
    p0, found = rt._turn([start], angle)[0], []
    straight = np.arange(NEAREST, FARTHEST, STEP)
    legs = np.stack(np.meshgrid(np.arange(NEAREST + LEG, FARTHEST, LEG), np.arange(LEG, FARTHEST, LEG), indexing="ij"), axis=-1).reshape(-1, 2)
    for way in ways:
        u = np.round(rt._turn([way], angle)[0], 6)
        for v in (u, np.array((-u[1], u[0])), np.array((u[1], -u[0]))):
            on = v is u
            corner = p0 + u * (straight[:, None] if on else legs[:, :1])
            back = corner if on else corner + v * legs[:, 1:]
            long = straight if on else legs.sum(axis=1)
            free = ~shapely.intersects(pipes, _strip(np.broadcast_to(p0, back.shape), corner))
            if not on:
                free &= ~shapely.intersects(pipes, _strip(corner, back))
            back, corner, long = back[free], corner[free], long[free]
            for shape in shapes if len(back) else ():
                for inlet in inlets(shape.w):
                    b = _boxes(back, v, inlet, shape.w, shape.d)
                    body = shapely.box(b[:, 0], b[:, 1], b[:, 2], b[:, 3])
                    off = shapely.distance(body, house)
                    ok = (off >= FROM_HOUSE - 1e-6) & shapely.contains(yard, body) & ~shapely.intersects(solid, body)
                    cost = long + (0.0 if on else TURN) + TOO_NEAR * np.maximum(shape.dug - off, 0.0)
                    found += [(round(float(cost[k]), 4), len(found) + n, shape, inlet, v, back[k], corner[k], on, float(off[k]), b[k])
                              for n, k in enumerate(np.flatnonzero(ok))]
    home = lambda q: tuple(float(c) for c in rt._turn([q], -angle)[0])                         # noqa: E731
    for cost, _n, shape, inlet, v, back, corner, on, off, b in sorted(found, key=lambda f: f[:2]):
        corners = [home(q) for q in ((b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3]))]
        if fits(corners):
            x = np.array((v[1], -v[0]))
            degrees = math.degrees(math.atan2(x[1], x[0]) + angle)
            return Place(home(back + x * (shape.w / 2 - inlet)), (degrees + 180.0) % 360.0 - 180.0, shape.turned, inlet,
                         [tuple(map(float, start)), *([] if on else [home(corner)]), home(back)], off, corners, cost)
    return None


# ---------------------------------------------------------------- the taps' pipes

@dataclass
class Other:
    """Another pipe in the ground."""
    a: tuple                            # (x, y, z) of its axis
    b: tuple
    radius: float
    water: bool = False                 # of drinking water


@dataclass
class Run:
    """A pipe to a tap."""
    points: list                        # [(x, y)], from the tank or the run it leaves to under the tap
    tap: int                            # the tap's place among those asked for
    into: int = None                    # the place among the runs of the one it leaves; None: the tank
    taps: list = field(default_factory=list)            # [(m from its start, how many taps it serves up to there)]


@dataclass
class Net:
    z: float                            # of its axis, in the ground
    runs: list = field(default_factory=list)
    lost: list = field(default_factory=list)            # the taps with no way
    cost: float = 0.0


def ground_of(house, yard, angle, boxes, more=()):
    """What the pipes find round a house (rt.Storey). boxes: [corners] what is dug or stands there, grown; more (0.746): the technical zones'
    [(polygon, what a metre in it costs more)]."""
    house = filled(house)
    beside = house.buffer(BESIDE, join_style=2).difference(house)
    zones = [(house, rt.FORBIDDEN), (beside, BESIDE_COST)]
    if yard is not None:
        inside = yard.union(house.buffer(0.10, join_style=2))
        zones.append((shapely.box(*inside.buffer(20.0).bounds).difference(inside), rt.FORBIDDEN))
    lines = [tuple(p[:2]) for away in LINES for g in [house.buffer(away, join_style=2).simplify(0.15)]
             for part in getattr(g, "geoms", [g]) for p in part.exterior.coords[:-1]]
    return rt.Storey(list(boxes), zones + list(more), angle, lines)


def shut(others, z, radius):
    """[((2,), (2,))] of the pipes one at the height z may not cross: those it would touch, and drinking water it would go over."""
    out = []
    for o in others:
        lo, hi = min(o.a[2], o.b[2]) - o.radius, max(o.a[2], o.b[2]) + o.radius
        over, under = z - radius >= hi + OVER - 1e-6 and not o.water, z + radius <= lo - (UNDER_WATER if o.water else OVER) + 1e-6
        if not over and not under and math.dist(o.a[:2], o.b[:2]) > 0.05:
            out.append((tuple(o.a[:2]), tuple(o.b[:2])))
    return out


def clear(a, b, radius, others, boxes=()):
    """Whether a pipe a → b ((x, y, z)) touches none of the other pipes, with room to spare, nor what is dug (boxes: [corners])."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    p = a + (b - a) * np.linspace(0.0, 1.0, max(int(np.linalg.norm(b - a) / 0.02), 1) + 1)[:, None]
    for o in others:
        q, d = np.asarray(o.a, float), np.subtract(o.b, o.a)
        s = np.clip((p - q) @ d / max(float(d @ d), 1e-12), 0.0, 1.0)
        if float(np.min(np.linalg.norm(p - q - s[:, None] * d, axis=1))) < o.radius + radius + (UNDER_WATER if o.water else OVER) - 1e-6:
            return False
    line = shapely.LineString(p[:, :2])
    return not any(line.distance(shapely.Polygon(c)) < radius + OVER for c in boxes)


def network(start, out_way, goals, ground, others, heights, radius, reach=OUT):
    """The Net from the tank's pump to the places under the taps (goals: [(x, y)]), at the best of these heights of its axis: the one that gets to
    most of them, then the shortest. start: (x, y) of the tank's outlet; out_way: the way it goes out, `reach` m of it straight."""
    best = None
    for z in heights:
        found = _grown(start, out_way, goals, ground, shut(others, z, radius), z, reach)
        if best is None or (len(found.lost), round(found.cost, 3)) < (len(best.lost), round(best.cost, 3)):
            best = found
    return best


def _in_line(goal, others, angle):
    """A place in line with one of these, when it is so but for a hair: a pipe goes straight to it."""
    g, theirs = rt._turn([goal], angle)[0], rt._turn(others, angle)
    for k in (0, 1):
        near = theirs[np.argmin(np.abs(theirs[:, k] - g[k])), k]
        g[k] = near if abs(near - g[k]) < HAIR else g[k]
    return tuple(map(float, rt._turn([g], -angle)[0]))


def _grown(start, out_way, goals, ground, closed, z, reach):
    first = tuple(float(p + w * reach) for p, w in zip(start, out_way))
    out, laid, fars = Net(z), [], []
    for k in sorted(range(len(goals)), key=lambda k: (round(math.dist(start, goals[k]), 3), k)):
        goal = _in_line(goals[k], [first, *(p for r in out.runs for p in r.points)], ground.angle)
        for whole in (False, True):                     # (all round the house, when there is no way near them)
            found = rt.way(ground, goal, laid, None if laid else first, None, None, 0.20, (), 0.25, start_shut=tuple(-w for w in out_way), apart=APART,
                           crossing=rt.FORBIDDEN, closed=closed, whole=whole)
            if found is not None and found.cost < NO_WAY:
                break
        if found is None or found.cost >= NO_WAY:
            out.lost.append(k)
            continue
        out.cost += found.cost
        points = pl._straight(found.points if found.laid is not None else [tuple(map(float, start))] + found.points)
        into, before = found.laid.key if found.laid is not None else (None, 0.0)
        if into is not None:
            before += math.dist(found.laid.a, points[0])
            found.laid.tees.append(points[0])
        n, far = len(out.runs), 0.0
        out.runs.append(Run([tuple(map(float, p[:2])) for p in points], k, into))
        fars.append(before)
        for a, b in zip(points, points[1:]):
            laid.append(rt.Laid(tuple(a), tuple(b), [], (n, far)))
            far += math.dist(a, b)
    # how many taps each length of each run serves
    comes = [[] for _r in out.runs]
    count = [1] * len(out.runs)
    for n in reversed(range(len(out.runs))):
        count[n] += sum(c for _f, c in comes[n])
        if out.runs[n].into is not None:
            comes[out.runs[n].into].append((fars[n], count[n]))
    for n, run in enumerate(out.runs):
        whole = sum(math.dist(a, b) for a, b in zip(run.points, run.points[1:]))
        left, run.taps = count[n], []
        for far, c in sorted(comes[n]):
            run.taps.append((far, left))
            left -= c
        run.taps.append((whole, left))
    return out


def lengths(run, more=0.0):
    """[(m, how many taps it serves)] of a run; more: what the last length has besides (up to its tap)."""
    out, before = [], 0.0
    for far, n in run.taps:
        out.append((far - before, n))
        before = far
    out[-1] = (out[-1][0] + more, out[-1][1])
    return [v for v in out if v[0] > 1e-6]


def longest(net, more=0.0):
    """[(m, taps served)] of the way to the tap that loses most, by the pipes' own losses."""
    best, told = None, []
    for n, run in enumerate(net.runs):
        way, k, upto = list(lengths(run, more)), n, None
        while net.runs[k].into is not None:
            parent = net.runs[k].into
            upto = _along(net.runs[parent].points, net.runs[k].points[0])
            before = 0.0
            for far, count in net.runs[parent].taps:
                if upto > before + 1e-6:
                    way.append((min(far, upto) - before, count))
                before = far
            k = parent
        lost = ru.losses([(m, ru.size_for(c)[2], c) for m, c in way])
        if best is None or lost > best + 1e-9:
            best, told = lost, way
    return best or 0.0, told


def _along(points, at):
    """m along a line to the place of it nearest a point."""
    best, far = None, 0.0
    for a, b in zip(points, points[1:]):
        a_, d = np.asarray(a, float), np.subtract(b, a)
        long = float(np.linalg.norm(d))
        s = min(max(float(np.dot(np.subtract(at, a_), d)) / max(long * long, 1e-12), 0.0), 1.0)
        off = float(np.linalg.norm(a_ + d * s - np.asarray(at, float)))
        if best is None or off < best[0] - 1e-9:
            best = (off, far + s * long)
        far += long
    return best[1] if best is not None else 0.0


# ---------------------------------------------------------------- the taps

def spread(spots, n, start):
    """Of the places a tap may be at — [(x, y)] —, `n` as far from each other as there are, for a hose to get everywhere: the first the one nearest to
    `start`. Their places in the list."""
    if not spots or n < 1:
        return []
    out = [min(range(len(spots)), key=lambda k: (round(math.dist(spots[k], start), 2), k))]
    while len(out) < min(n, len(spots)):
        far, k = max((round(min(math.dist(spots[k], spots[j]) for j in out), 2), -k) for k in range(len(spots)))
        if far < 1.0:
            break
        out.append(-k)
    return out
