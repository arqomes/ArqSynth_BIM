"""(0.677) The Spatial Flow Engine (docs/ARQSYNTH_AUTOFURNISHING.md §5): whether a person — a disc as wide as the
way asked for — gets from one place of a room to another between what stands in it. A way of no width is not a way:
the free floor is shrunk by half the width (where the disc's middle may be), and two places are joined when one
piece of what is left reaches both. Plan geometry only (shapely)."""

from shapely.geometry import MultiPolygon, Polygon
from shapely.ops import unary_union

TOL = 0.005                     # m: a way exactly as wide as asked is a way
REACH = 0.05                    # m: a person this near a place is at it
CONTACT = 0.30                  # m: …along this much of its edge (a corner touched is not a way in)
LEAST, MOST, FINE = 0.30, 1.50, 0.01    # m: the widths a throat is looked for between, and how finely
QUAD = 6                        # straight pieces in a quarter of a buffer's round corner


def _polygons(geom):
    if geom is None or geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom]
    if isinstance(geom, MultiPolygon):
        return list(geom.geoms)
    return [g for g in getattr(geom, "geoms", ()) if isinstance(g, Polygon) and not g.is_empty]


def free_floor(room, bodies):
    """The room's floor with nothing standing on it: its polygon less the bodies' footprints."""
    bodies = [b for b in bodies if b is not None and not b.is_empty]
    if not bodies:
        return room
    return room.difference(unary_union(bodies))


class Flow:
    """The ways `width` wide over a free floor: `parts`, the pieces of floor a person can sweep without leaving
    (each the disc's middles grown back by its radius)."""

    def __init__(self, free, width):
        self.width = float(width)
        radius = max(self.width / 2.0 - TOL, 0.0)
        # (round a body's corner the disc's middle goes round an arc: the buffers' own round joins, in few pieces)
        middles = _polygons(free.buffer(-radius, QUAD) if radius > 0 else free)
        self.parts = [m.buffer(radius, QUAD) if radius > 0 else m for m in middles]
        self.area = float(sum(p.area for p in self.parts))

    def reaching(self, place):
        """The parts (their indices) that reach a place — a polygon: a person on the part comes up to it along at
        least CONTACT of its edge (or stands in it). A place narrower than the way asked (the strip beside a bed) is
        reached at its open end: the place itself is kept free by what it is the use space of."""
        near = place.buffer(REACH, 2, join_style=2)
        out = set()
        for k, part in enumerate(self.parts):
            if part.intersects(near) and part.intersection(near).area > REACH * CONTACT:
                out.add(k)
        return out

    def joins(self, a, b):
        """Whether a person gets from place a to place b."""
        return bool(self.reaching(a) & self.reaching(b))

    def largest(self):
        return max((p.area for p in self.parts), default=0.0)


def joined(free, width, a, b):
    return Flow(free, width).joins(a, b)


def throat(free, a, b, least=LEAST, most=MOST):
    """The widest a person can be and still get from a to b (m, to the centimetre, at most `most`) — the way's
    narrowest place. 0.0: not even `least` wide."""
    if not joined(free, least, a, b):
        return 0.0
    if joined(free, most, a, b):
        return most
    lo, hi = least, most
    while hi - lo > FINE:
        mid = (lo + hi) / 2.0
        if joined(free, mid, a, b):
            lo = mid
        else:
            hi = mid
    return round(lo, 2)


def turning(free, diameter, width, place):
    """Whether there is room to turn — a free circle of `diameter` — that a person `width` wide reaches from a
    place (a door's approach)."""
    spots = _polygons(free.buffer(-(diameter / 2.0 - TOL)))
    if not spots:
        return False
    flow = Flow(free, width)
    from_place = flow.reaching(place)
    return any(from_place & flow.reaching(s.buffer(diameter / 2.0)) for s in spots)
