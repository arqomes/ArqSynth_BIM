"""(0.663) What lies under a Concept's rooms: the floor slab of the whole plan and a floor finish in each room. Rules
only, in the Concept's own frame: the same Concept always gives the same outlines. No IFC, no slab of the program,
no words (the texts are the window's, by the issue's code).

The rules:

 1. the walls are where the generation makes them (topology.wall_boxes): centred on their boundaries, as thick as
    their types, their ends where the one rule of the corners leaves them (topology.wall_ends) — the floors and
    the slab are drawn against the very rectangles the walls stand on;
 2. the slab: the indoor rooms and the walls round them, together — its edge the outer faces of the outside walls,
    its holes the yards the rooms close in; a plan in several parts has a slab for each;
 3. a room's floor finish: its rectangle less the walls — what is left between their faces; an open boundary (no
    wall) leaves it going up to the line, where the next room's floor begins;
 4. which finish: the room's own; else the profile's — "auto" being the usual one for the room's use (BY_USE, a
    recommendation for a first sketch); an outdoor space has only the one the architect gives it.

What cannot be made is said (an Issue). Nothing here designs a structure: the slab is an element to go on working
with, as thick as its type."""

from dataclasses import dataclass, field

from . import topology
from .validate import WARNING, Issue

AUTO, NONE = "auto", "none"
MIN_AREA = 0.05             # m²: less than this is not a floor, nor a yard in a slab
DIGITS = 6
# the usual finish for a room's use (the library's uses; core/coverings' finishes): a recommendation for a first
# sketch, the architect's to change — not a rule of any regulation
BY_USE = {"estar": "madeira", "refeicoes": "madeira", "quarto": "madeira", "escritorio": "madeira",
          "circulacao": "madeira", "cozinha": "ceramico", "sanitario": "ceramico", "lavandaria": "ceramico",
          "entrada": "ceramico", "arrumos": "ceramico", "garagem": "betao"}
USUAL = "ceramico"          # a use that is not in the table


@dataclass
class Slab:
    index: int                  # its number in the plan, from 0 (the largest part first): what it is known by
    outline: list               # [(x, y)…] in the Concept's frame, anticlockwise, from its lowest-left corner
    holes: list = field(default_factory=list)
    rooms: list = field(default_factory=list)       # the rooms standing on it
    area: float = 0.0

    @property
    def source(self):
        return "slab#{}".format(self.index)


@dataclass
class Floor:
    room: str
    finish: str
    outline: list
    area: float = 0.0

    @property
    def source(self):
        return "{}#f".format(self.room)


def finish_of(concept, space):
    """The floor finish a room is to have ("" none): its own; else the profile's ("auto": by the room's use). An
    outdoor space has only its own."""
    own = space.floor or ""
    if own == NONE:
        return ""
    if own and own != AUTO:
        return own
    if space.exterior and own != AUTO:
        return ""
    base = concept.profile.floor or ""
    if base == AUTO or own == AUTO:
        return USUAL if space.exterior else BY_USE.get(space.use, USUAL)
    return base


def bands(concept, topo, thickness):
    """[(Run, (x0, y0, x1, y1))] of the walls: the rectangle each one stands on — the very one the generation
    makes it on (topology.wall_boxes: centred on its line, as thick as its type, its ends where the walls it
    meets leave them). thickness(wall type key) -> m."""
    return topology.wall_boxes(concept, topo, thickness)


def _beside(run, topo, rooms):
    """A wall stands by one of these rooms."""
    for key in run.keys:
        seg = topo.segment(key)
        if seg is not None and (seg.a in rooms or seg.b in rooms):
            return True
    return False


def _ring(coords):
    """A ring as it is kept: anticlockwise, from its lowest-left corner, no corner in the middle of a side."""
    pts = [(round(float(x), DIGITS), round(float(y), DIGITS)) for x, y in coords]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts.pop()
    clean = []
    for k, p in enumerate(pts):                         # (corners on a straight side are of no use)
        a, b = pts[k - 1], pts[(k + 1) % len(pts)]
        if abs((p[0] - a[0]) * (b[1] - p[1]) - (p[1] - a[1]) * (b[0] - p[0])) > 1e-9:
            clean.append(p)
    pts = clean or pts
    twice = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))
    if twice < 0:
        pts.reverse()
    first = min(range(len(pts)), key=lambda k: (pts[k][0], pts[k][1]))
    return pts[first:] + pts[:first]


def _polygons(shape):
    parts = list(shape.geoms) if hasattr(shape, "geoms") else [shape]
    return [p for p in parts if p.geom_type == "Polygon" and not p.is_empty]


def slabs(concept, topo, thickness):
    """[Slab] of the Concept as it is: under its indoor rooms and the walls round them."""
    from shapely.geometry import Point, box
    from shapely.ops import unary_union
    indoor = {s.uid: s.box() for s in concept.spaces.values() if s.rect and not s.exterior}
    indoor = {u: b for u, b in indoor.items() if b[2] - b[0] > topology.EPS and b[3] - b[1] > topology.EPS}
    if not indoor:
        return []
    pieces = [box(*b) for _u, b in sorted(indoor.items())]
    pieces += [box(*b) for run, b in bands(concept, topo, thickness) if _beside(run, topo, indoor)]
    parts = sorted(_polygons(unary_union(pieces)), key=lambda p: (-round(p.area, 4), p.bounds))
    out = []
    for part in parts:
        if part.area < MIN_AREA:
            continue
        holes = sorted((_ring(r.coords) for r in part.interiors if abs(_area(r.coords)) >= MIN_AREA))
        rooms = sorted(u for u, b in indoor.items() if part.contains(Point((b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0)))
        # (its area: the yards kept as holes are out of it already; a hole too small to be one is filled)
        net = part.area + sum(abs(_area(r.coords)) for r in part.interiors if abs(_area(r.coords)) < MIN_AREA)
        out.append(Slab(len(out), _ring(part.exterior.coords), holes, rooms, round(float(net), 4)))
    return out


def _area(coords):
    pts = list(coords)
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1])) / 2.0


def floors(concept, topo, thickness):
    """([Floor], [Issue]) of the Concept as it is: a floor finish for each room that is to have one, between the
    faces of its walls."""
    from shapely.geometry import box
    from shapely.ops import unary_union
    walls = bands(concept, topo, thickness)
    out, issues = [], []
    for space in concept.ordered():
        if not space.rect:
            continue
        finish = finish_of(concept, space)
        if not finish:
            continue
        x0, y0, x1, y1 = space.box()
        if x1 - x0 <= topology.EPS or y1 - y0 <= topology.EPS:
            continue
        room = box(x0, y0, x1, y1)
        near = [box(*b) for _seg, b in walls if b[0] < x1 and b[2] > x0 and b[1] < y1 and b[3] > y0]
        clear = room.difference(unary_union(near)) if near else room
        parts = sorted(_polygons(clear), key=lambda p: (-round(p.area, 4), p.bounds))
        if not parts or parts[0].area < MIN_AREA:
            issues.append(Issue("floor_no_room", WARNING, "function", [space.uid], fix="resize"))
            continue
        out.append(Floor(space.uid, finish, _ring(parts[0].exterior.coords), round(float(parts[0].area), 4)))
    return out, issues


# ---------------------------------------------------------------- an outline as a link keeps it

def pack(outline, holes=()):
    """An outline and its holes as one flat list of numbers: [how many corners, x, y, x, y…, how many, x, y…]."""
    out = []
    for ring in [outline] + list(holes):
        out.append(float(len(ring)))
        for x, y in ring:
            out += [round(float(x), DIGITS), round(float(y), DIGITS)]
    return out


def unpack(flat):
    """pack() read back: (outline, holes) — ([], []) when it is not one."""
    rings, k, flat = [], 0, list(flat or ())
    try:
        while k < len(flat):
            n = int(round(float(flat[k])))
            if n < 3 or k + 1 + 2 * n > len(flat):
                return [], []
            rings.append([(float(flat[k + 1 + 2 * i]), float(flat[k + 2 + 2 * i])) for i in range(n)])
            k += 1 + 2 * n
    except (TypeError, ValueError):
        return [], []
    return (rings[0], rings[1:]) if rings else ([], [])


def same(a, b, tol=1e-4):
    """Two packed outlines draw the same shape (wherever each ring starts, whichever way it goes round): what is
    in one and not in the other is less than `tol` m² for each metre of edge."""
    if not a or not b:
        return not a and not b
    from shapely.geometry import Polygon
    try:
        first, second = (Polygon(o, h).buffer(0) for o, h in (unpack(a), unpack(b)))
    except (TypeError, ValueError):
        return False
    if first.is_empty or second.is_empty:
        return first.is_empty and second.is_empty
    return first.symmetric_difference(second).area <= tol * max(1.0, first.length)
