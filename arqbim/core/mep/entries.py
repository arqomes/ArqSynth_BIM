"""(0.723) Where the water comes into the building and where its drains leave it, on the side the architect says
(docs/ARQSYNTH_AUTOMEP.md, step 2): through a stretch of outer wall with no door or window, near the rooms that need it
and not in the middle of a bedroom. The side is the architect's to say — nobody asks the public network for it here —,
the place on it is proposed. Plan geometry only, deterministic."""

import math

import numpy as np
from shapely.geometry import LineString, Point

from . import plumbing as pl
from . import routes as rt
from .sewer import TO_LIMIT, YARD_LEAST

SIDES = {"up": (0.0, 1.0), "down": (0.0, -1.0), "left": (-1.0, 0.0), "right": (1.0, 0.0)}   # of the plan
STEP = 0.10                 # m: the places tried along the side
INSIDE = 0.10               # m: a pipe that comes in rises this far from the wall's inner face
OUT_WATER, OUT_DRAIN = 0.50, 1.00   # m: how far out of the wall each is left
HEIGHT = 0.60               # m over the ground floor: the water's way through the wall
THICK = 1.00                # m: more than this from the outer face to a room is no wall (a porch, a void)
CORNER = 0.40               # m: this near a wall of the room, the pipe that rises is in a corner
OPEN = 0.15                 # m: kept from a door or a window
FAR = 500.0                 # m: the limit of a lot is looked for as far as this


def outward(side, angle):
    """The way out of the building on this side of the plan (2,), square to the building's own axis."""
    x, y = SIDES[side]
    c, s = math.cos(angle), math.sin(angle)
    return np.array((x * c - y * s, x * s + y * c))


def place(side, angle, footprint, towards, rooms=(), openings=(), closed=(), water=True, out=OUT_DRAIN, lot=None):
    """{"outside": (x, y), "inside": (x, y) or None, "room": id or None}: the best place on that side of the building, or
    None. footprint: the building in plan (shapely); towards: [(x, y)] what it should be near to; rooms: [(id, polygon,
    use)]; openings: [polygon] the doors' and windows'; closed: [polygon] where a pipe may not rise; water: it comes in
    through the wall over the floor — else it is a drain, under it all: (0.731) `out` m from the wall, None as far as the
    limit of the lot (shapely) allows, and never past it."""
    return next(iter(places(side, angle, footprint, towards, rooms, openings, closed, water, out, lot)), None)


def places(side, angle, footprint, towards, rooms=(), openings=(), closed=(), water=True, out=OUT_DRAIN, lot=None, into=INSIDE, clear=OUT_WATER,
           also=()):
    """(0.730) Every such place on that side, the best first. into, clear (0.736): how far from the wall's inner face what comes in rises, and
    from its outer face it is left. also (0.752): [(x, y)] tried by these too, whether near to what needs it or not."""
    if footprint is None or footprint.is_empty or not towards:
        return []
    n = outward(side, angle)
    t = np.array((-n[1], n[0]))
    corners = np.array([p for g in getattr(footprint, "geoms", [footprint]) for p in g.exterior.coords])[:, :2]
    along, off = corners @ t, corners @ n
    far, near = float(off.max()) + 5.0, float(off.min()) - 1.0
    lo, hi = float(along.min()), float(along.max())
    tries = {round(lo + STEP * k, 4) for k in range(int((hi - lo) / STEP) + 1)}
    tries |= {round(float(np.dot(p, t)), 4) for p in (*towards, *also) if lo < float(np.dot(p, t)) < hi}
    good = []
    for s in sorted(tries):
        ray = LineString([t * s + n * far, t * s + n * near])
        outer = _first(ray, footprint)
        if outer is None:
            continue
        outer = far - outer
        if not water:                               # (0.731: a line along a wall's face may miss it: what is beside it too)
            beside = [_first(LineString([t * (s + d) + n * far, t * (s + d) + n * near]), footprint) for d in (-0.05, 0.05)]
            outer = max([outer] + [far - d for d in beside if d is not None])
            away, limit = OUT_DRAIN if out is None else out, None
            if lot is not None:
                yard = LineString([t * s + n * (outer + 1e-3), t * s + n * (outer + FAR)]).intersection(lot)
                yard = min((g for g in getattr(yard, "geoms", [yard]) if not g.is_empty),
                           key=lambda g: g.distance(Point(t * s + n * outer)), default=None)
                room = max((float(np.dot(p[:2], n)) for p in yard.coords), default=outer) - outer if yard is not None and \
                    yard.distance(Point(t * s + n * outer)) < 0.05 else 0.0
                if room < YARD_LEAST:
                    continue
                limit = room
                away = room - TO_LIMIT if out is None else min(out, room - TO_LIMIT)
            at = t * s + n * (outer + away)
            price = min(_square(at, p, n, t) for p in towards)
            found = {"outside": tuple(map(float, at)), "inside": None, "room": None,
                     "limit": None if limit is None else tuple(map(float, t * s + n * (outer + limit))),
                     "wall": tuple(map(float, t * s + n * outer)), "way": tuple(map(float, n))}
        else:
            hits = [(d, k) for k, d in enumerate(_first(ray, polygon) for _i, polygon, _u in rooms) if d is not None]
            if not hits:
                continue
            depth, k = min(hits)
            room, polygon, use = rooms[k]
            inner = far - depth
            if outer - inner > THICK:
                continue
            at = t * s + n * (inner - into)
            passage = rt.rectangle(t * s + n * outer, at, OPEN)
            if not polygon.contains(Point(at)) or any(passage.intersects(o) for o in openings) \
                    or any(passage.intersects(c) for c in closed):
                continue
            price = min(_square(at, p, n, t) for p in towards) + (2.0 if use in pl.LIVING else 0.0)
            if all(polygon.contains(Point(at + t * d)) for d in (-CORNER, CORNER)):
                price += 1.0                        # (in the middle of a wall)
            found = {"outside": tuple(map(float, t * s + n * (outer + clear))), "inside": tuple(map(float, at)),
                     "room": room}
        good.append((round(price, 9), len(good), found))
    return [found for _price, _k, found in sorted(good, key=lambda f: f[:2])]


def _first(ray, shape):
    """How far along the ray it first meets the shape, or None."""
    met = ray.intersection(shape)
    if met.is_empty:
        return None
    start = Point(ray.coords[0])
    return float(start.distance(met))


def _square(a, b, n, t):
    d = np.asarray(b, float) - np.asarray(a, float)
    return abs(float(np.dot(d, n))) + abs(float(np.dot(d, t)))
