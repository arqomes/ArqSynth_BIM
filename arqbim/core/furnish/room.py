"""(0.677) A room as furniture sees it (docs/ARQSYNTH_AUTOFURNISHING.md §4): its useful outline, the straight sides
a piece can stand against, its doors and windows with the zones they keep, and what is already in it. Pure plan
geometry; model/furnish.py reads one from the project."""

import math
from dataclasses import dataclass, field

import numpy as np
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

from . import envelopes as env

MIN_SIDE = 0.30                 # m: a side shorter than this is not one a piece stands against
STRAIGHT = 1e-3                 # two edges turning less than this (rad) are one side
ARC_STEPS = 8                   # a door's quarter circle, in straight pieces


@dataclass
class Opening:
    kind: str                   # "door" | "window"
    key: str                    # its identifier (its GlobalId)
    a: tuple                    # its two jambs (x, y), on the room's side of the wall
    b: tuple
    sill: float = 0.0           # m over the floor (a window's)
    head: float = 2.0           # m over the floor: its top
    swing: str = "in"           # a door: "in" (into this room) | "out" | "slide" | "unknown"
    hinge: tuple = None         # the jamb its hinges are at (one leaf) — None: two leaves, or not known
    name: str = ""

    @property
    def width(self):
        return float(math.hypot(self.b[0] - self.a[0], self.b[1] - self.a[1]))


@dataclass
class Item:
    """Something standing in the room."""
    key: str                    # its identifier (its GlobalId)
    ring: list                  # its footprint [(x, y)…]
    height: float = 1.0         # m: its top over the floor
    base: float = 0.0           # m: its underside over the floor
    piece: str = None           # the library object it is (objects.SmartObject.key), or None: not known
    x: float = 0.0              # (a known piece) the middle of its footprint, its angle (degrees), its sizes
    y: float = 0.0
    angle: float = 0.0
    size: tuple = None
    fixed: bool = True          # the architect's: never moved or taken away
    auto: dict = None           # how AutoFurnishing made it (model/furnish.py), None: by hand
    locked: bool = False        # (0.682) the architect said «this one stays»: fixed, and its need of the programme met
    name: str = ""

    @property
    def polygon(self):
        return Polygon(self.ring)


@dataclass
class Side:
    index: int
    p: np.ndarray               # its ends, the room on the left going from p to q
    q: np.ndarray
    along: np.ndarray           # unit, p → q
    inward: np.ndarray          # unit, into the room

    @property
    def length(self):
        return float(np.linalg.norm(self.q - self.p))


@dataclass
class Zone:
    kind: str                   # envelopes.DOOR_SWING, DOOR_APPROACH, WINDOW, PATH, FORBIDDEN
    polygon: object
    opening: Opening = None


@dataclass
class Room:
    key: str
    outline: list               # [(x, y)…] its useful outline (the walls' finished faces)
    holes: list = field(default_factory=list)   # columns, shafts
    name: str = ""
    use: str = ""               # its use (model/program_rules.USES), "" not known
    height: float = 2.60
    openings: list = field(default_factory=list)
    items: list = field(default_factory=list)
    closed: list = field(default_factory=list)  # rings the architect closed to furniture
    notes: list = field(default_factory=list)   # what could not be read for sure, in codes

    def __post_init__(self):
        poly = Polygon(self.outline, [h for h in self.holes if len(h) >= 3])
        if not poly.is_valid:
            poly = poly.buffer(0)
        if poly.geom_type == "MultiPolygon":
            poly = max(poly.geoms, key=lambda g: g.area)
        from shapely.geometry.polygon import orient
        self.polygon = orient(poly, 1.0)

    @property
    def area(self):
        return float(self.polygon.area)

    def doors(self):
        return [o for o in self.openings if o.kind == "door"]

    def windows(self):
        return [o for o in self.openings if o.kind == "window"]

    def sides(self):
        """Its straight sides, counter-clockwise (the room on the left): consecutive edges in one line are one
        side; those shorter than MIN_SIDE (a curved wall's facets, a column's nib) are left out."""
        pts = [np.array(c, dtype=float) for c in self.polygon.exterior.coords[:-1]]
        n = len(pts)
        if n < 3:
            return []
        dirs = []
        for k in range(n):
            d = pts[(k + 1) % n] - pts[k]
            length = float(np.linalg.norm(d))
            dirs.append(d / length if length > 1e-9 else np.zeros(2))

        def turns(k):                                   # (whether the outline bends at its corner k)
            a, b = dirs[k - 1], dirs[k]
            return abs(float(a[0] * b[1] - a[1] * b[0])) > STRAIGHT or float(a @ b) < 0
        corners = [k for k in range(n) if turns(k)]
        out = []
        for j, k in enumerate(corners):
            p, q = pts[k], pts[corners[(j + 1) % len(corners)]]
            length = float(np.linalg.norm(q - p))
            if length < MIN_SIDE:
                continue
            along = (q - p) / length
            out.append(Side(len(out), p, q, along, np.array((-along[1], along[0]))))
        return out

    def inward_at(self, opening):
        """The unit way into the room, square to an opening."""
        a, b = np.array(opening.a, dtype=float), np.array(opening.b, dtype=float)
        d = b - a
        length = float(np.linalg.norm(d))
        if length < 1e-9:
            return np.array((0.0, 1.0))
        n = np.array((-d[1], d[0])) / length
        mid = (a + b) / 2.0
        inside = self.polygon.buffer(1e-6)
        for reach in (0.05, 0.15, 0.30):
            if inside.contains(Point(*(mid + n * reach))):
                return n
            if inside.contains(Point(*(mid - n * reach))):
                return -n
        return n

    def zones(self, profile):
        """The zones its doors and windows keep, with the widths of a circulation profile (objects.Profile), and
        those the architect closed: [Zone], each cut to the room."""
        out = []
        for o in self.openings:
            a, b = np.array(o.a, dtype=float), np.array(o.b, dtype=float)
            n = self.inward_at(o)
            if o.kind == "window":
                out.append(Zone(env.WINDOW, _rect(a, b, n, profile.window_front), o))
                continue
            out.append(Zone(env.DOOR_APPROACH, _rect(a, b, n, profile.door_approach), o))
            if o.swing in ("in", "unknown"):
                out.append(Zone(env.DOOR_SWING, _swing(o, a, b, n), o))
        for ring in self.closed:
            if len(ring) >= 3:
                out.append(Zone(env.FORBIDDEN, Polygon(ring)))
        kept = []
        for z in out:
            poly = z.polygon if z.polygon.is_valid else z.polygon.buffer(0)
            poly = poly.intersection(self.polygon)
            if not poly.is_empty and poly.area > 1e-6:
                kept.append(Zone(z.kind, poly, z.opening))
        return kept


def _rect(a, b, n, depth):
    return Polygon([tuple(a), tuple(b), tuple(b + n * depth), tuple(a + n * depth)])


def _swing(opening, a, b, n):
    """What a door's leaves sweep opening into the room: one leaf with its hinges known, the quarter circle round
    them; two leaves, a quarter circle at each jamb, half the width; one leaf, its hinges not known, both quarter
    circles it may be (the more demanding reading, said in the room's notes)."""
    width = float(np.linalg.norm(b - a))

    def quarter(centre, other, radius):
        d = (other - centre) / max(float(np.linalg.norm(other - centre)), 1e-9)
        pts = [tuple(centre)]
        for k in range(ARC_STEPS + 1):
            t = math.pi / 2.0 * k / ARC_STEPS
            pts.append(tuple(centre + (d * math.cos(t) + n * math.sin(t)) * radius))
        return Polygon(pts)

    if opening.hinge is not None:
        h = np.array(opening.hinge, dtype=float)
        if np.linalg.norm(h - b) < np.linalg.norm(h - a):
            return quarter(b, a, width)
        return quarter(a, b, width)
    if opening.swing == "unknown":
        return unary_union([quarter(a, b, width), quarter(b, a, width)])
    return unary_union([quarter(a, b, width / 2.0), quarter(b, a, width / 2.0)])


def rectangle(x, y, angle, x0, y0, x1, y1):
    """The plan polygon of a rectangle (x0, y0, x1, y1) of the frame at (x, y) turned `angle` degrees — a frame's
    x along the angle, its y a quarter turn on (counter-clockwise), as the pieces are placed."""
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    return Polygon([(x + u * c - v * s, y + u * s + v * c) for u, v in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))])
