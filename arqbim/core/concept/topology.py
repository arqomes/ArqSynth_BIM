"""(0.661) The topology of a set of rectangular rooms: which boundaries they share, which they have with the
outside, where those boundaries meet (L, T, X) and what is left over between them. A boundary knows the room on each
of its sides — it is not a wall yet: what it becomes (a wall, a wall with a door, nothing but a line between two
counted spaces) is said by kind_of, from the architect's rules or, with none, from what is on each side.

wall_runs turns the boundaries that are walls into the fewest straight walls: boundaries in line joined into one, and
no two walls crossing in an X (one of them is cut there), because the program's wall joints are corners and Ts."""

from dataclasses import dataclass, field

from .data import EXTERIOR, pair_key, side_key

EPS = 1e-6          # two coordinates this near are the same (the engine has already aligned them)
KEY_DIGITS = 6


@dataclass
class Segment:
    """A piece of boundary on the line x = c ("v": from y = lo to y = hi) or y = c ("h": from x = lo to x = hi).
    a: the room on its west / south side; b: on its east / north side (EXTERIOR for none)."""
    orient: str
    c: float
    lo: float
    hi: float
    a: str
    b: str
    key: str = ""               # pair_key(a, b), or side_key(room, side) when one side is the outside
    part: int = 0               # which piece of that key, along the line (a side may be in several pieces)

    @property
    def length(self):
        return self.hi - self.lo

    @property
    def shared(self):
        return self.a != EXTERIOR and self.b != EXTERIOR

    @property
    def uid(self):
        return self.key if self.part == 0 else "{}#{}".format(self.key, self.part)

    def ends(self):
        if self.orient == "v":
            return (self.c, self.lo), (self.c, self.hi)
        return (self.lo, self.c), (self.hi, self.c)

    def point(self, t):
        """The point a fraction t (0…1) along it."""
        at = self.lo + (self.hi - self.lo) * t
        return (self.c, at) if self.orient == "v" else (at, self.c)


@dataclass
class Topology:
    segments: list = field(default_factory=list)
    shared: dict = field(default_factory=dict)      # pair key -> the length the two rooms share
    overlaps: list = field(default_factory=list)    # (uid, uid, area, depth in x, depth in y)
    nodes: dict = field(default_factory=dict)       # (x, y) -> "L" | "T" | "X" | "I" (in line) | "end"
    leftovers: list = field(default_factory=list)   # (outline [(x, y)…], area, "hole" | "gap")

    def of(self, key):
        return [s for s in self.segments if s.key == key]

    def segment(self, uid):
        return next((s for s in self.segments if s.uid == uid), None)

    def neighbours(self, uid):
        """{other room: shared length} of a room."""
        out = {}
        for s in self.segments:
            if s.shared and uid in (s.a, s.b):
                other = s.b if s.a == uid else s.a
                out[other] = out.get(other, 0.0) + s.length
        return out

    def outside_length(self, uid):
        return sum(s.length for s in self.segments if not s.shared and uid in (s.a, s.b))


def _k(value):
    return round(float(value), KEY_DIGITS)


def overlaps(boxes):
    """[(uid, uid, area, dx, dy)] of the rooms that lie over each other (their insides, not their edges)."""
    out, items = [], sorted(boxes.items())
    for i, (ua, a) in enumerate(items):
        for ub, b in items[i + 1:]:
            dx = min(a[2], b[2]) - max(a[0], b[0])
            dy = min(a[3], b[3]) - max(a[1], b[1])
            if dx > EPS and dy > EPS:
                out.append((ua, ub, dx * dy, dx, dy))
    return out


def build(boxes, leftovers_within=0.0):
    """The Topology of {uid: (x0, y0, x1, y1)}. leftovers_within: the gaps narrower than this between rooms are
    found too (0: only the holes they close in)."""
    topo = Topology()
    topo.overlaps = overlaps(boxes)
    lines = {"v": {}, "h": {}}      # orient -> line coordinate -> [(lo, hi, uid, on the low side of the line)]
    for uid in sorted(boxes):
        x0, y0, x1, y1 = boxes[uid]
        if x1 - x0 <= EPS or y1 - y0 <= EPS:
            continue
        lines["v"].setdefault(_k(x0), []).append((y0, y1, uid, False))     # its W side: the room is east of it
        lines["v"].setdefault(_k(x1), []).append((y0, y1, uid, True))      # its E side: the room is west of it
        lines["h"].setdefault(_k(y0), []).append((x0, x1, uid, False))     # its S side: the room is north of it
        lines["h"].setdefault(_k(y1), []).append((x0, x1, uid, True))      # its N side: the room is south of it
    for orient in ("v", "h"):
        for c in sorted(lines[orient]):
            records = lines[orient][c]
            cuts = sorted({_k(v) for lo, hi, _u, _s in records for v in (lo, hi)})
            pieces = []
            for t0, t1 in zip(cuts, cuts[1:]):
                if t1 - t0 <= EPS:
                    continue
                mid = (t0 + t1) / 2.0
                low = next((u for lo, hi, u, below in records if below and lo - EPS <= mid <= hi + EPS), EXTERIOR)
                high = next((u for lo, hi, u, below in records if not below and lo - EPS <= mid <= hi + EPS),
                            EXTERIOR)
                if low == EXTERIOR and high == EXTERIOR:
                    continue
                if pieces and pieces[-1][2] == low and pieces[-1][3] == high and abs(pieces[-1][1] - t0) <= EPS:
                    pieces[-1][1] = t1
                else:
                    pieces.append([t0, t1, low, high])
            for t0, t1, low, high in pieces:
                if low != EXTERIOR and high != EXTERIOR:
                    key = pair_key(low, high)
                elif low != EXTERIOR:
                    key = side_key(low, "E" if orient == "v" else "N")
                else:
                    key = side_key(high, "W" if orient == "v" else "S")
                topo.segments.append(Segment(orient, c, t0, t1, low, high, key))
    seen = {}
    for seg in topo.segments:
        if seg.shared:
            topo.shared[seg.key] = topo.shared.get(seg.key, 0.0) + seg.length
        seg.part = seen.get(seg.key, 0)
        seen[seg.key] = seg.part + 1
    topo.nodes = _nodes(topo.segments)
    topo.leftovers = _leftovers(boxes, leftovers_within)
    return topo


def _nodes(segments):
    """Where the boundaries end and meet: {(x, y): kind} by how many arrive from each direction."""
    arms = {}
    for seg in segments:
        p, q = seg.ends()
        if seg.orient == "v":
            arms.setdefault((_k(p[0]), _k(p[1])), set()).add("N")
            arms.setdefault((_k(q[0]), _k(q[1])), set()).add("S")
        else:
            arms.setdefault((_k(p[0]), _k(p[1])), set()).add("E")
            arms.setdefault((_k(q[0]), _k(q[1])), set()).add("W")
    out = {}
    for point, found in arms.items():
        n = len(found)
        if n == 4:
            out[point] = "X"
        elif n == 3:
            out[point] = "T"
        elif n == 2:
            out[point] = "I" if found in ({"N", "S"}, {"E", "W"}) else "L"
        else:
            out[point] = "end"
    return out


def _leftovers(boxes, within):
    """The spaces left between the rooms: the holes they close in, and (within > 0) the gaps narrower than that."""
    live = [b for b in boxes.values() if b[2] - b[0] > EPS and b[3] - b[1] > EPS]
    if len(live) < 2:
        return []
    from shapely.geometry import box as shapely_box
    from shapely.ops import unary_union
    union = unary_union([shapely_box(*b) for b in live])
    out = []
    parts = list(union.geoms) if hasattr(union, "geoms") else [union]
    for part in parts:
        for ring in part.interiors:
            pts = [(float(x), float(y)) for x, y in ring.coords[:-1]]
            from shapely.geometry import Polygon
            area = Polygon(pts).area
            if area > 1e-4:
                out.append((pts, float(area), "hole"))
    if within > 0:
        closed = union.buffer(within / 2.0, join_style=2).buffer(-within / 2.0, join_style=2)
        gaps = closed.difference(union)
        for part in (list(gaps.geoms) if hasattr(gaps, "geoms") else [gaps]):
            if part.is_empty or part.geom_type != "Polygon" or part.area <= 1e-3:
                continue
            pts = [(float(x), float(y)) for x, y in part.exterior.coords[:-1]]
            if not any(_same_ring(pts, done[0]) for done in out):
                out.append((pts, float(part.area), "gap"))
    out.sort(key=lambda item: (-item[1], item[0]))
    return out


def _same_ring(a, b):
    return len(a) == len(b) and {(_k(x), _k(y)) for x, y in a} == {(_k(x), _k(y)) for x, y in b}


def distance(a, b):
    """The clear distance between two boxes (0 when they touch or overlap)."""
    dx = max(0.0, max(a[0], b[0]) - min(a[2], b[2]))
    dy = max(0.0, max(a[1], b[1]) - min(a[3], b[3]))
    return (dx * dx + dy * dy) ** 0.5


# ---------------------------------------------------------------- what a boundary is

def kind_of(concept, seg):
    """What a boundary is: (kind, wall type key). The architect's rule for it when there is one (for the boundary
    itself, else for the room's whole side); else: a wall between two indoor rooms — with a door when a relation
    of access joins them —, the exterior wall between an indoor room and the outside or an outdoor space, and only
    a line (virtual) round an outdoor space."""
    profile = concept.profile
    a = concept.spaces.get(seg.a) if seg.a != EXTERIOR else None
    b = concept.spaces.get(seg.b) if seg.b != EXTERIOR else None
    indoor = [s for s in (a, b) if s is not None and not s.exterior]
    outside = len(indoor) < 2                           # one side is the outside or an outdoor space
    usual = profile.exterior_wall if outside else profile.interior_wall
    rule = concept.boundaries.get(seg.uid) or concept.boundaries.get(seg.key)
    if rule is not None:
        return rule.kind, (rule.wall_type or usual)
    if not indoor:
        return "virtual", ""
    if access_between(concept, seg.a, seg.b) is not None:
        return "door", usual
    return "wall", usual


def access_between(concept, a, b):
    """The relation of access (or circulation) between two rooms — or a room and the outside —, or None."""
    for rel in sorted(concept.relations.values(), key=lambda r: r.uid):
        if rel.kind in ("access", "circulation") and {rel.a, rel.b} == {a, b}:
            return rel
    return None


def is_wall(kind):
    return kind in ("wall", "door")


# ---------------------------------------------------------------- the walls of a topology

@dataclass
class Run:
    """A straight wall to make: on the line x = c ("v") or y = c ("h"), from lo to hi, of one type, covering the
    boundaries `keys` (Segment.uid, in the line's order)."""
    orient: str
    c: float
    lo: float
    hi: float
    wall_type: str
    keys: list
    outside: bool = False

    @property
    def length(self):
        return self.hi - self.lo

    def ends(self):
        if self.orient == "v":
            return (self.c, self.lo), (self.c, self.hi)
        return (self.lo, self.c), (self.hi, self.c)

    @property
    def source(self):
        return "+".join(self.keys)


def wall_runs(concept, topo):
    """The walls of a topology: [Run], the ones made first (those the others meet) first. Boundaries in line and of
    the same wall type are one wall; where two walls would cross, the lesser one — the interior before the
    exterior, the shorter before the longer, the one along y before the one along x — is cut in two at the
    crossing."""
    lines = {}
    for seg in topo.segments:
        kind, wall_type = kind_of(concept, seg)
        if not is_wall(kind):
            continue
        lines.setdefault((seg.orient, seg.c), []).append((seg, wall_type, not seg.shared or _outdoor(concept, seg)))
    runs = []
    for (orient, c) in sorted(lines):
        current = None
        for seg, wall_type, outside in sorted(lines[(orient, c)], key=lambda item: item[0].lo):
            if current is not None and abs(current.hi - seg.lo) <= EPS and current.wall_type == wall_type \
                    and current.outside == outside:
                current.hi = seg.hi
                current.keys.append(seg.uid)
            else:
                current = Run(orient, c, seg.lo, seg.hi, wall_type, [seg.uid], outside)
                runs.append(current)

    def rank(run):
        return (0 if run.outside else 1, -round(run.length, 6), 0 if run.orient == "h" else 1, run.c, run.lo)

    accepted = []
    for run in sorted(runs, key=rank):
        pieces = [run]
        for other in accepted:
            if other.orient == run.orient:
                continue
            cut = []
            for piece in pieces:
                # they cross when each one's line passes strictly inside the other's span
                if piece.lo + EPS < other.c < piece.hi - EPS and other.lo + EPS < piece.c < other.hi - EPS:
                    cut += _split(piece, other.c, topo)
                else:
                    cut.append(piece)
            pieces = cut
        accepted += pieces
    return sorted(accepted, key=rank)


def _outdoor(concept, seg):
    a, b = concept.spaces.get(seg.a), concept.spaces.get(seg.b)
    return bool((a is not None and a.exterior) or (b is not None and b.exterior))


def _split(run, at, topo):
    """A run cut at the coordinate `at` along it: its boundaries shared out between the two parts."""
    first, second = [], []
    for key in run.keys:
        seg = topo.segment(key)
        (first if seg is not None and (seg.lo + seg.hi) / 2.0 < at else second).append(key)
    out = []
    if first:
        out.append(Run(run.orient, run.c, run.lo, at, run.wall_type, first, run.outside))
    if second:
        out.append(Run(run.orient, run.c, at, run.hi, run.wall_type, second, run.outside))
    return out or [run]
