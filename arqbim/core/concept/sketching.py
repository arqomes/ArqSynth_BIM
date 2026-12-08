"""(0.661) What a drawing board of the Concept needs to know of it, without a window (docs/CONCEPCAO-ARQUITETURA.md
§6): what is under a point (a room, a boundary, a relation), where a room being dragged or stretched catches the
others' sides, a line drawn by hand made into a few corners, and how the programme stands (wanted, placed, still to
place). No Qt here: the window's canvas (ui/concept_canvas.py) only draws and asks; the ArqSynth CAD can ask the
same."""

import math
from dataclasses import dataclass

from . import topology
from .data import EXTERIOR, ring_area

HANDLES = ("W", "E", "S", "N", "SW", "SE", "NW", "NE")


# ---------------------------------------------------------------- what is under a point

def _in_ring(ring, x, y):
    inside = False
    n = len(ring)
    for i in range(n):
        x0, y0 = ring[i][0], ring[i][1]
        x1, y1 = ring[(i + 1) % n][0], ring[(i + 1) % n][1]
        if (y0 > y) != (y1 > y) and x < x0 + (x1 - x0) * (y - y0) / (y1 - y0):
            inside = not inside
    return inside


def contains(space, x, y):
    """Whether a room, as it is drawn now (its rectangle; else its bubble, its free shape), holds a point."""
    x0, y0, x1, y1 = space.box()
    if not (x0 <= x <= x1 and y0 <= y <= y1):
        return False
    if space.rect:
        return True
    if space.shape == "ellipse":
        rx, ry = (x1 - x0) / 2.0, (y1 - y0) / 2.0
        if rx <= 0 or ry <= 0:
            return False
        return ((x - (x0 + x1) / 2.0) / rx) ** 2 + ((y - (y0 + y1) / 2.0) / ry) ** 2 <= 1.0
    if space.shape == "free" and len(space.outline) >= 3:
        return _in_ring(space.outline, x, y)
    return True


def hit_room(concept, x, y):
    """The room under a point — the smallest of those that hold it (a small room drawn over a large one is the one
    meant) —, or None."""
    found = [s for s in concept.spaces.values() if contains(s, x, y)]
    if not found:
        return None
    return min(found, key=lambda s: (s.area(), s.uid)).uid


def rooms_in(concept, x0, y0, x1, y1):
    """The rooms wholly inside a rectangle dragged on the board, in the algorithms' order."""
    lo_x, hi_x, lo_y, hi_y = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
    out = []
    for space in concept.ordered():
        b = space.box()
        if b[0] >= lo_x and b[2] <= hi_x and b[1] >= lo_y and b[3] <= hi_y:
            out.append(space.uid)
    return out


def hit_boundary(topo, x, y, tol):
    """The boundary (topology.Segment) nearest a point, within `tol`, or None."""
    best, best_d = None, tol
    for seg in topo.segments:
        along, across = (y, x) if seg.orient == "v" else (x, y)
        if seg.lo - tol <= along <= seg.hi + tol:
            d = abs(across - seg.c)
            if d < best_d or (d == best_d and best is not None and seg.uid < best.uid):
                best, best_d = seg, d
    return best


def centre(space):
    x0, y0, x1, y1 = space.box()
    return (x0 + x1) / 2.0, (y0 + y1) / 2.0


def relation_ends(concept, rel):
    """The two points a relation is drawn between: its rooms' centres — for the way in from outside, the middle of
    the nearest side of the whole plan, a little beyond it. None when a room of it is gone."""
    a = concept.spaces.get(rel.a)
    if a is None:
        return None
    p = centre(a)
    if rel.b != EXTERIOR:
        b = concept.spaces.get(rel.b)
        return (p, centre(b)) if b is not None else None
    boxes = [s.box() for s in concept.spaces.values()]
    x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
    box = a.box()
    sides = sorted(((box[1] - y0, 0, (p[0], box[1] - 1.2)), (x1 - box[2], 1, (box[2] + 1.2, p[1])),
                    (y1 - box[3], 2, (p[0], box[3] + 1.2)), (box[0] - x0, 3, (box[0] - 1.2, p[1]))))
    return p, sides[0][2]


def _to_line(px, py, a, b):
    ax, ay, bx, by = a[0], a[1], b[0], b[1]
    dx, dy = bx - ax, by - ay
    length = dx * dx + dy * dy
    t = 0.0 if length <= 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def hit_relation(concept, x, y, tol):
    """The relation whose line passes nearest a point, within `tol`: its uid, or None."""
    best, best_d = None, tol
    for uid in sorted(concept.relations):
        ends = relation_ends(concept, concept.relations[uid])
        if ends is None:
            continue
        d = _to_line(x, y, *ends)
        if d < best_d:
            best, best_d = uid, d
    return best


# ---------------------------------------------------------------- catching the others' sides

def _lines(concept, moving):
    xs, ys = [], []
    for space in concept.spaces.values():
        if space.uid in moving:
            continue
        b = space.box()
        xs += [b[0], b[2]]
        ys += [b[1], b[3]]
    if concept.site.rect:
        xs += [concept.site.rect[0], concept.site.rect[2]]
        ys += [concept.site.rect[1], concept.site.rect[3]]
    return sorted(set(xs)), sorted(set(ys))


def _nearest(value, lines, tol):
    best = None
    for line in lines:
        d = line - value
        if abs(d) <= tol and (best is None or abs(d) < abs(best)):
            best = d
    return best


def snap_move(concept, uids, dx, dy, tol):
    """A move of some rooms by (dx, dy) brought to where one of their sides meets a side of a room that stays (or
    the site's limit), when one is within `tol`: (dx, dy, the vertical line caught or None, the horizontal one)."""
    moving = set(uids)
    xs, ys = _lines(concept, moving)
    best_x, best_y, at_x, at_y = None, None, None, None
    for uid in sorted(moving):
        space = concept.spaces.get(uid)
        if space is None:
            continue
        b = space.box()
        for edge in (b[0] + dx, b[2] + dx):
            d = _nearest(edge, xs, tol)
            if d is not None and (best_x is None or abs(d) < abs(best_x)):
                best_x, at_x = d, edge + d
        for edge in (b[1] + dy, b[3] + dy):
            d = _nearest(edge, ys, tol)
            if d is not None and (best_y is None or abs(d) < abs(best_y)):
                best_y, at_y = d, edge + d
    return dx + (best_x or 0.0), dy + (best_y or 0.0), at_x, at_y


def handle_at(box, x, y, tol):
    """The handle of a room's rectangle under a point ("W", "NE"…), or None: its corners first, then its sides."""
    x0, y0, x1, y1 = box
    mx, my = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    spots = (("SW", x0, y0), ("SE", x1, y0), ("NW", x0, y1), ("NE", x1, y1), ("W", x0, my), ("E", x1, my),
             ("S", mx, y0), ("N", mx, y1))
    best, best_d = None, tol
    for name, hx, hy in spots:
        d = max(abs(x - hx), abs(y - hy))
        if d <= best_d:
            best, best_d = name, d
    return best


def handle_points(box):
    x0, y0, x1, y1 = box
    mx, my = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    return {"SW": (x0, y0), "SE": (x1, y0), "NW": (x0, y1), "NE": (x1, y1), "W": (x0, my), "E": (x1, my),
            "S": (mx, y0), "N": (mx, y1)}


def stretch(concept, uid, box, handle, x, y, tol, least=0.30):
    """A room's rectangle with one handle taken to a point: the sides that handle holds follow it, catch the
    others' sides within `tol`, and never come nearer the opposite side than `least`. The new (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = box
    xs, ys = _lines(concept, {uid})
    if "W" in handle:
        x0 = x + (_nearest(x, xs, tol) or 0.0)
        x0 = min(x0, x1 - least)
    if "E" in handle:
        x1 = x + (_nearest(x, xs, tol) or 0.0)
        x1 = max(x1, x0 + least)
    if "S" in handle:
        y0 = y + (_nearest(y, ys, tol) or 0.0)
        y0 = min(y0, y1 - least)
    if "N" in handle:
        y1 = y + (_nearest(y, ys, tol) or 0.0)
        y1 = max(y1, y0 + least)
    return (x0, y0, x1, y1)


def snap_point(concept, x, y, tol):
    """A point being drawn brought to the others' sides within `tol`."""
    xs, ys = _lines(concept, set())
    return x + (_nearest(x, xs, tol) or 0.0), y + (_nearest(y, ys, tol) or 0.0)


# ---------------------------------------------------------------- a line drawn by hand

def simplify(points, tol):
    """A line drawn by hand (many points) with only the corners that matter (Ramer–Douglas–Peucker): no point of
    the line drawn is further than `tol` from the one kept."""
    pts = [(float(p[0]), float(p[1])) for p in points]
    clean = []
    for p in pts:                                       # (the same point twice in a row: once)
        if not clean or math.hypot(p[0] - clean[-1][0], p[1] - clean[-1][1]) > 1e-9:
            clean.append(p)
    if len(clean) < 3:
        return clean
    keep = [False] * len(clean)
    keep[0] = keep[-1] = True
    stack = [(0, len(clean) - 1)]
    while stack:
        lo, hi = stack.pop()
        best, best_d = None, tol
        for i in range(lo + 1, hi):
            d = _to_line(clean[i][0], clean[i][1], clean[lo], clean[hi])
            if d > best_d:
                best, best_d = i, d
        if best is not None:
            keep[best] = True
            stack += [(lo, best), (best, hi)]
    return [p for p, k in zip(clean, keep) if k]


def closed_outline(points, tol):
    """A closed shape of a line drawn by hand round a room: simplified, its end joined to its start, at least three
    corners — or None when it is not a shape (too few corners, no area)."""
    ring = simplify(points, tol)
    if len(ring) >= 2 and math.hypot(ring[0][0] - ring[-1][0], ring[0][1] - ring[-1][1]) <= max(tol * 2.0, 1e-6):
        ring = ring[:-1]
    if len(ring) < 3 or abs(ring_area(ring)) < tol * tol:
        return None
    return [[round(x, 4), round(y, 4)] for x, y in ring]


# ---------------------------------------------------------------- how the programme stands

@dataclass
class ProgrammeRow:
    key: str                # the template's key ("" the rooms placed with no template)
    name: str
    zone: str               # the library's zone kind
    wanted: int             # how many the typology's programme starts with
    placed: int
    wanted_area: float      # m², of the ones wanted
    placed_area: float      # m², the target areas of the ones placed

    @property
    def pending(self):
        return max(0, self.wanted - self.placed)


def programme_state(concept, typ, lang="pt"):
    """How the typology's programme stands against the rooms placed: a ProgrammeRow for each template wanted or
    placed (the library's order), then one for the rooms that came from no template."""
    placed = {}
    for space in concept.spaces.values():
        entry = placed.setdefault(space.template if typ is not None and typ.template(space.template) else "", [0, 0.0])
        entry[0] += 1
        entry[1] += float(space.target_area or space.area())
    rows = []
    for tmpl in (typ.templates if typ is not None else ()):
        count, area = placed.get(tmpl.key, (0, 0.0))
        if tmpl.count <= 0 and count == 0:
            continue
        rows.append(ProgrammeRow(tmpl.key, tmpl.name(lang), tmpl.zone, int(tmpl.count), count,
                                 float(tmpl.area) * int(tmpl.count), area))
    if "" in placed:
        rows.append(ProgrammeRow("", "", "", 0, placed[""][0], 0.0, placed[""][1]))
    return rows


def programme_totals(rows):
    """{"wanted", "placed", "pending" (rooms), "wanted_area", "placed_area" (m²)} of programme_state's rows."""
    return {"wanted": sum(r.wanted for r in rows), "placed": sum(r.placed for r in rows),
            "pending": sum(r.pending for r in rows), "wanted_area": sum(r.wanted_area for r in rows),
            "placed_area": sum(r.placed_area for r in rows)}


def boundary_kinds(concept, topo):
    """{Segment.uid: (its kind, its wall type)} of every boundary, as the generation will read them."""
    return {seg.uid: topology.kind_of(concept, seg) for seg in topo.segments}
