"""Rooms (0.99), as in professional BIM programs: a click inside walls finds the room — the free part of the plan, between the walls
and columns of a storey, that holds the point ("magic wand"). Pure geometry (shapely, which IfcOpenShell already
needs: BSD-3).

A gap of up to GAP between two walls is closed (a wall drawn a hair short still bounds the room); a region that
reaches out of the walls' extent is not a room (not enclosed)."""

from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

GAP = 0.02                 # m: walls this near each other close the room
MARGIN = 1.0               # m round the walls: what is outside them


def region(obstacles, point, gap=GAP):
    """The free region holding `point`, between the obstacles (plan polygons [(x, y)…] of walls and columns):
    a shapely Polygon (holes where a column stands inside), or None — the point in a wall, or not enclosed."""
    polys = [Polygon(p).buffer(0) for p in obstacles if len(p) >= 3]
    polys = [p for p in polys if not p.is_empty]
    if not polys:
        return None
    blocked = unary_union(polys)
    if gap > 0:                                   # (closed: gaps narrower than `gap` filled)
        blocked = blocked.buffer(gap / 2, join_style="mitre").buffer(-gap / 2, join_style="mitre")
    x0, y0, x1, y1 = blocked.bounds
    domain = box(x0 - MARGIN, y0 - MARGIN, x1 + MARGIN, y1 + MARGIN)
    free = domain.difference(blocked)
    here = Point(point)
    for part in getattr(free, "geoms", [free]):
        if part.contains(here):
            if part.exterior.distance(domain.exterior) < 1e-9:
                return None                       # (it reaches the outside: not a room)
            return Polygon(part.exterior.coords, [h.coords for h in part.interiors]).simplify(1e-4)
    return None


def regions(obstacles, gap=GAP):
    """(0.422) All the enclosed free regions between the obstacles at once ([Polygon]) — what region() finds for one
    point, for every point (the union of the walls made once, not once per point). (0.424) Shapely polygons are taken
    as they are."""
    polys = [p if hasattr(p, "geom_type") else Polygon(p).buffer(0)
             for p in obstacles if hasattr(p, "geom_type") or len(p) >= 3]
    polys = [p for p in polys if not p.is_empty]
    if not polys:
        return []
    blocked = unary_union(polys)
    if gap > 0:
        blocked = blocked.buffer(gap / 2, join_style="mitre").buffer(-gap / 2, join_style="mitre")
    x0, y0, x1, y1 = blocked.bounds
    domain = box(x0 - MARGIN, y0 - MARGIN, x1 + MARGIN, y1 + MARGIN)
    free = domain.difference(blocked)
    return [Polygon(part.exterior.coords, [h.coords for h in part.interiors])
            for part in getattr(free, "geoms", [free])
            if part.geom_type == "Polygon" and part.exterior.distance(domain.exterior) >= 1e-9]


def region_at(found, point):
    """(0.661) The one of regions()'s that holds `point`, as region() gives it — None: the point in a wall, or not
    enclosed. For many rooms looked for at once (the walls joined once, not once for each room)."""
    here = Point(point)
    for part in found or ():
        if part.contains(here):
            return part.simplify(1e-4)
    return None


def outline(polygon):
    """([(x, y)] round its outside, counter-clockwise, without the repeated last point; [[(x, y)]] each hole)."""
    from shapely.geometry.polygon import orient
    p = orient(polygon, 1.0)
    return [tuple(c) for c in p.exterior.coords[:-1]], [[tuple(c) for c in h.coords[:-1]] for h in p.interiors]


def label_point(polygon):
    """Where a room's label goes: a point well inside it."""
    p = polygon.representative_point()
    return float(p.x), float(p.y)


def tag_spot(polygon, at, lights, mm):
    """(0.725) Where a room's tag goes for no ceiling light's symbol to be under it: `at`, or the nearest place under or
    over it inside the room, or else at its side; none free: `at`. lights: [(x, y)]; mm: metres in the model per mm on
    paper."""
    from shapely.geometry import Point
    x, y = float(at[0]), float(at[1])
    near = [(float(p[0]), float(p[1])) for p in lights if max(abs(p[0] - x), abs(p[1] - y)) < 50.0 * mm]

    def clear(u, v):
        return all(abs(px - u) > 13.0 * mm - 1e-9 or abs(py - v) > 7.0 * mm - 1e-9 for px, py in near)
    if clear(x, y):
        return x, y
    inside = polygon.buffer(-4.0 * mm)
    for along, across in ((0.0, -1.0), (1.0, 0.0)):
        for step in range(1, 31):
            for way in (1, -1):
                u, v = x + way * along * step * mm, y + way * across * step * mm
                if clear(u, v) and inside.contains(Point(u, v)):
                    return u, v
    return x, y
