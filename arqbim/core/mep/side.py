"""(0.753) The networks seen from the side (docs/ARQSYNTH_AUTOMEP.md §7-X): the upright plane one looks at, what of a pipe is in the box one
sees in it, what an upright pipe goes through on its way, and which risers one cut takes in. No document, no Qt."""

import math
from dataclasses import dataclass, field

import numpy as np
from shapely.geometry import LineString, MultiPoint

SAME = 0.005                                # m: two solids this near are one over the other, with nothing between
LEAST = 0.005                               # m: less of a solid than this on a pipe's way is no crossing
ODD = (1.3e-5, 1.9e-5)                      # m: a way through a mesh is looked for this far aside, never along its triangles' sides
DEEP = 0.60                                 # m: risers no farther than this one behind another are in the same cut
WIDE = 4.00                                 # m: …and no farther than this along it
BY_WALL = 0.60                              # m: the wall a riser is by
CLEAR = 0.02                                # m: from a cut to what it goes in front of
STEPS = 4                                   # walls a cut may be brought out of, one after another


@dataclass(frozen=True)
class Frame:
    """An upright plane as one sees it: x to the right from `at`, y the height."""
    at: tuple                               # (x, y) in plan
    look: tuple                             # the way one looks, one long

    @property
    def right(self):
        return self.look[1], -self.look[0]

    def flat(self, p):
        """(x, y) of a place in it."""
        dx, dy = float(p[0]) - self.at[0], float(p[1]) - self.at[1]
        return dx * self.look[1] - dy * self.look[0], float(p[2])

    def far(self, p):
        """m behind it (less than nothing: on the side one looks from)."""
        return (float(p[0]) - self.at[0]) * self.look[0] + (float(p[1]) - self.at[1]) * self.look[1]

    def plan(self, along, far=0.0):
        """Where a place of it is in plan."""
        r = self.right
        return self.at[0] + r[0] * along + self.look[0] * far, self.at[1] + r[1] * along + self.look[1] * far


@dataclass(frozen=True)
class Box:
    """What is looked at: x0…x1 along the plane, z0…z1 up, near…far behind it."""
    x0: float
    z0: float
    x1: float
    z1: float
    near: float
    far: float

    @property
    def rect(self):
        return self.x0, self.z0, self.x1, self.z1

    def holds(self, flat, far, more=0.0):
        return self.x0 - more <= flat[0] <= self.x1 + more and self.z0 - more <= flat[1] <= self.z1 + more and \
            self.near - more <= far <= self.far + more


def inside(frame, box, a, b):
    """((x, y), (x, y)) of what of a line between two places in space is in a Box, the way it goes, or None."""
    p, q = (*frame.flat(a), frame.far(a)), (*frame.flat(b), frame.far(b))
    low, high = 0.0, 1.0
    for v, w, least, most in zip(p, q, (box.x0, box.z0, box.near), (box.x1, box.z1, box.far)):
        d = w - v
        if abs(d) < 1e-9:
            if not least - 1e-9 <= v <= most + 1e-9:
                return None
            continue
        s, e = sorted(((least - v) / d, (most - v) / d))
        low, high = max(low, s), min(high, e)
        if low > high + 1e-9:
            return None
    return tuple(tuple(p[k] + (q[k] - p[k]) * s for k in (0, 1)) for s in (low, high))


# ---------------------------------------------------------------- what an upright pipe goes through

def pierced(verts, tris, at):
    """[(z where it goes in, z where it comes out)] of an upright line at a place in plan, through a closed body."""
    v = np.asarray(verts, float)
    t = v[np.asarray(tris, int)]
    x, y = float(at[0]) + ODD[0], float(at[1]) + ODD[1]
    a, b, c = t[:, 0], t[:, 1], t[:, 2]
    d = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])
    flat = np.abs(d) > 1e-12                                # (an upright triangle: the line goes along it)
    a, b, c, d = a[flat], b[flat], c[flat], d[flat]
    u = ((x - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (y - a[:, 1])) / d
    w = ((b[:, 0] - a[:, 0]) * (y - a[:, 1]) - (x - a[:, 0]) * (b[:, 1] - a[:, 1])) / d
    on = (u >= 0.0) & (w >= 0.0) & (u + w <= 1.0)
    zs = sorted(float(z) for z in (a[:, 2] + u * (b[:, 2] - a[:, 2]) + w * (c[:, 2] - a[:, 2]))[on])
    out = []
    for z0, z1 in zip(zs[::2], zs[1::2]):
        if out and z0 - out[-1][1] < 1e-6:                  # (solids of one body, one on another)
            out[-1] = (out[-1][0], z1)
        elif z1 - z0 > 1e-6:
            out.append((z0, z1))
    return out


def pierced_round(verts, tris, at, radius):
    """…of an upright pipe as wide as it is: from where any of it goes in to where all of it is out."""
    ways = [at] + [(at[0] + 0.96 * radius * math.cos(k * math.pi / 4.0), at[1] + 0.96 * radius * math.sin(k * math.pi / 4.0)) for k in range(8)]
    out = []
    for z0, z1 in sorted(s for way in ways for s in pierced(verts, tris, way)):
        if out and z0 <= out[-1][1] + 1e-6:
            out[-1] = (out[-1][0], max(out[-1][1], z1))
        else:
            out.append((z0, z1))
    return out


@dataclass
class Through:
    """What a pipe goes through, from one height to another."""
    z0: float
    z1: float
    what: str                               # the first of its RANK
    ids: list = field(default_factory=list)


RANK = ("footing", "roof", "floor", "beam", "ceiling", "finish")    # what several solids one on another are called by


def through(found, low, high):
    """[Through] of a pipe from `low` to `high`, from the lowest up. found: [(z0, z1, what, id)], in any order."""
    out = []
    for z0, z1, what, key in sorted(found):
        z0, z1 = max(z0, low), min(z1, high)
        if z1 - z0 < LEAST:
            continue
        last = out[-1] if out else None
        if last is not None and z0 <= last.z1 + SAME:
            last.z1 = max(last.z1, z1)
            last.ids.append(key)
            last.what = min(last.what, what, key=RANK.index)
        else:
            out.append(Through(z0, z1, what, [key]))
    return out


# ---------------------------------------------------------------- the walls and the cuts

@dataclass(frozen=True)
class Strip:
    """A straight wall in plan: its middle line, how wide it is, its foot and its top."""
    a: tuple
    b: tuple
    wide: float
    z0: float = -math.inf
    z1: float = math.inf

    @property
    def way(self):
        long = math.dist(self.a, self.b)
        return (self.b[0] - self.a[0]) / long, (self.b[1] - self.a[1]) / long

    def off(self, at):
        """m from a place in plan to its side (nothing: in it)."""
        from shapely.geometry import Point
        return max(LineString([self.a, self.b]).distance(Point(at[0], at[1])) - self.wide / 2.0, 0.0)


def strip(points, z0=-math.inf, z1=math.inf, most=0.70):
    """The Strip of a wall by its points in plan; None when it is no straight wall (wider than `most`, or as wide as it is long)."""
    ring = MultiPoint([tuple(map(float, p[:2])) for p in points]).minimum_rotated_rectangle
    if ring.geom_type != "Polygon":
        return None
    c = list(ring.exterior.coords)[:4]
    sides = [math.dist(c[k], c[(k + 1) % 4]) for k in range(4)]
    k = 0 if sides[0] <= sides[1] else 1
    if sides[k] > most or sides[k] < 1e-3 or sides[k] > 0.9 * sides[k + 1]:
        return None
    a, b = (tuple((c[i][j] + c[(i + 1) % 4][j]) / 2.0 for j in (0, 1)) for i in (k, (k + 2) % 4))
    return Strip(*sorted((a, b), key=lambda p: (round(p[0], 4), round(p[1], 4))), sides[k], z0, z1)


@dataclass
class Riser:
    key: object
    at: tuple                               # in plan
    radius: float
    z0: float
    z1: float


@dataclass
class Cut:
    """An upright cut in front of some risers."""
    risers: list                            # [Riser], from the left to the right
    frame: Frame                            # its `at`: the first riser's place along it, in line with the farthest behind
    front: float                            # m from the frame to the cut (less than nothing: nearer the eye)
    wide: float                             # m from the first to the last


def _ways(one, strips):
    """The two ways a cut by a riser may run: along the wall it is by, across it."""
    near = [(s.off(one.at), -math.dist(s.a, s.b), s) for s in strips if s.z0 < one.z1 and s.z1 > one.z0]
    near = [x for x in near if x[0] <= BY_WALL]
    way = min(near, key=lambda x: (round(x[0], 3), x[1], x[2].a, x[2].b))[2].way if near else (1.0, 0.0)
    if way[0] < -1e-9 or abs(way[0]) <= 1e-9 and way[1] < 0.0:
        way = (-way[0], -way[1])
    return way, (-way[1], way[0])


def _with(one, others, way):
    """The risers one cut this way takes in with a first one: the nearest along it first."""
    def along(r):
        return (r.at[0] - one.at[0]) * way[0] + (r.at[1] - one.at[1]) * way[1]

    def aside(r):
        return (r.at[1] - one.at[1]) * way[0] - (r.at[0] - one.at[0]) * way[1]
    low = high = deep0 = deep1 = 0.0
    out = [one]
    for r in sorted(others, key=lambda r: (abs(along(r)), str(r.key))):
        u, v = along(r), aside(r)
        if max(high, u) - min(low, u) <= WIDE and max(deep1, v) - min(deep0, v) <= DEEP:
            low, high, deep0, deep1 = min(low, u), max(high, u), min(deep0, v), max(deep1, v)
            out.append(r)
    return out


def _front(risers, look, strips):
    """(the frame, how far in front of it the cut is) of some risers looked at this way: in front of them all, and of the walls it would
    run along inside of."""
    frame = Frame(risers[0].at, look)
    far = max(frame.far(r.at) for r in risers)
    us = [frame.flat((*r.at, 0.0))[0] for r in risers]
    frame = Frame(frame.plan(min(us), far), look)
    front = first = min(frame.far(r.at) - r.radius for r in risers) - CLEAR
    wide, z0, z1 = max(us) - min(us), min(r.z0 for r in risers), max(r.z1 for r in risers)
    for _ in range(STEPS):
        moved = False
        for s in strips:
            if s.z0 > z1 or s.z1 < z0 or abs(s.way[0] * look[0] + s.way[1] * look[1]) > 0.05:
                continue
            side = (frame.far(s.a) + frame.far(s.b)) / 2.0
            u = sorted((frame.flat((*s.a, 0.0))[0], frame.flat((*s.b, 0.0))[0]))
            if side - s.wide / 2.0 - CLEAR / 2.0 < front < side + s.wide / 2.0 and u[0] < wide + 0.3 and u[1] > -0.3:
                front, moved = side - s.wide / 2.0 - CLEAR, True
        if not moved:
            break
    return frame, front, first - front, wide


def cuts(risers, strips):
    """[Cut] that together show every riser once: each along the wall of its first, or across it when that takes more of them in; seen from
    the side where less stands in front of them. risers: in the order they are to be shown."""
    left, out = list(risers), []
    while left:
        one = left[0]
        found = max((_with(one, left[1:], way) for way in _ways(one, strips)), key=len)
        way = next(w for w in _ways(one, strips) if len(_with(one, left[1:], w)) == len(found))
        looks = [(-way[1], way[0]), (way[1], -way[0])]          # (to the north first, else to the west)
        looks.sort(key=lambda k: (-round(k[1], 6), round(k[0], 6)))
        frame, front, _shift, wide = min((_front(found, look, strips) for look in looks), key=lambda x: round(x[2], 3))
        found.sort(key=lambda r: (round(frame.flat((*r.at, 0.0))[0], 3), str(r.key)))
        out.append(Cut(found, frame, front, wide))
        taken = {id(r) for r in found}
        left = [r for r in left if id(r) not in taken]
    return out
