"""(0.713) A piece's real measures, in its own frame — not the box of its projection on the building's axes (pedido
§7): a cabinet turned 30° has its own width and depth.

The frame: the element's own placement when it says which way it lies (a cabinet, a fixture: X along its width, Y out
of the wall), else the smallest rectangle round its plan (a worktop's placement is the project's axes). Its front:
the placement's +Y when it has one, else the long side farthest from what is behind it (the room's walls) — and the
architect may choose another (fields.FRONTS).

From the triangles only (the world's coordinates): what a model shows, nothing inferred. A measure that cannot be
told is None, never a guess."""

import hashlib
import math
from dataclasses import dataclass, field

import numpy as np

ROUND = 1e-4                    # m: coordinates read to a tenth of a millimetre
STRAIGHT = 0.999                # |cos|: a side this close to the frame's axes is square to it
MIN_SIDE = 0.002                # m: a shorter side of the plan is not one (the joins of its triangles)
CURVED_SIDES = 24               # a plan with more sides than this is a curved one (its sides not dimensioned one by one)
UP = 0.5                        # a triangle's normal over this looks up (its plan's top faces)


@dataclass
class Frame:
    """The piece's own frame: `origin` (3,) its lowest corner, `x`, `y` (unit, horizontal), z up. Its sizes along x
    (`length`), y (`depth`), z (`height`), its bottom and top (world z)."""
    origin: np.ndarray
    x: np.ndarray
    y: np.ndarray
    length: float
    depth: float
    height: float
    z0: float
    z1: float

    def local(self, points):
        """(N, 3) world points in the frame: (along x, along y, z over its bottom)."""
        p = np.asarray(points, dtype=float).reshape(-1, 3) - self.origin
        return np.column_stack((p[:, :2] @ self.x[:2], p[:, :2] @ self.y[:2], p[:, 2]))

    def world(self, local):
        q = np.asarray(local, dtype=float).reshape(-1, 3)
        return self.origin + np.outer(q[:, 0], self.x) + np.outer(q[:, 1], self.y) + np.outer(q[:, 2], (0, 0, 1))

    @property
    def angle(self):
        """Degrees of its x from the project's east."""
        return math.degrees(math.atan2(float(self.x[1]), float(self.x[0]))) % 360.0


@dataclass
class Cutout:
    """A hole through the piece's plan (a basin's, a hob's cut-out), in the frame: its box and its outline."""
    x0: float
    y0: float
    x1: float
    y1: float
    ring: list = field(default_factory=list)

    @property
    def width(self):
        return self.x1 - self.x0

    @property
    def depth(self):
        return self.y1 - self.y0


@dataclass
class Measure:
    """What the geometry says of a piece: its frame, its plan in the frame (outer ring, holes — cut-outs), its shape
    («rectangular», «L», «polygonal», «curved»), its plan's area, its volume (None: not a closed solid), the area of
    its faces."""
    frame: Frame
    outline: list
    cutouts: list
    shape: str
    plan_area: float
    volume: object
    surface: float
    mirrored_placement: bool = False

    @property
    def sizes(self):
        return self.frame.length, self.frame.depth, self.frame.height


def _unit(v):
    v = np.asarray(v, dtype=float)
    n = float(np.linalg.norm(v))
    return v / n if n > 1e-12 else None


_PLANS, _PLANS_MOST = {}, 4096      # (0.727) {the triangles, as a digest: their plan} — a piece not changed is not cut again


def footprint(verts, tris):
    """The piece's plan (shapely Polygon or MultiPolygon, maybe empty): the union of its triangles seen from above —
    of the faces that look up when it has some (a worktop's top: its cut-outs stay holes), else of all. (0.727) Kept by
    the triangles themselves: the same ones, the same plan (a shapely shape is never changed)."""
    v = np.ascontiguousarray(np.asarray(verts, dtype=float).reshape(-1, 3))
    t = np.ascontiguousarray(np.asarray(tris, dtype=np.int64).reshape(-1, 3))
    key = hashlib.blake2b(v, digest_size=16)
    key.update(t)
    key = (len(v), len(t), key.digest())
    found = _PLANS.get(key)
    if found is None:
        found = _footprint(v, t)
        if len(_PLANS) >= _PLANS_MOST:
            _PLANS.clear()
        _PLANS[key] = found
    return found


def _footprint(v, t):
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    if not len(t):
        return Polygon()
    p = v[t]
    normals = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    lengths = np.linalg.norm(normals, axis=1)
    ok = lengths > 1e-12
    up = np.zeros(len(t), dtype=bool)
    up[ok] = normals[ok, 2] / lengths[ok] > UP
    chosen = p[up] if up.any() else p
    polys = []
    for tri in chosen:
        poly = Polygon(np.round(tri[:, :2], 6))
        if poly.is_valid and poly.area > 1e-10:
            polys.append(poly)
    if not polys:
        return Polygon()
    whole = unary_union(polys).buffer(1e-5, join_style=2).buffer(-1e-5, join_style=2)
    return whole.simplify(ROUND / 2, preserve_topology=True)


def _main_part(shape):
    if shape.is_empty:
        return None
    if shape.geom_type == "Polygon":
        return shape
    parts = [g for g in getattr(shape, "geoms", ()) if g.geom_type == "Polygon"]
    return max(parts, key=lambda g: g.area) if parts else None


def rectangle_axis(shape):
    """The direction (2,) of the long side of the smallest rectangle round a plan, or None."""
    env = shape.minimum_rotated_rectangle
    if env.geom_type != "Polygon":
        return None
    pts = np.array(env.exterior.coords)[:4]
    a, b = pts[1] - pts[0], pts[2] - pts[1]
    return _unit(a if np.linalg.norm(a) >= np.linalg.norm(b) else b)


def make_frame(verts, x_dir=None):
    """The frame of a piece's vertices (N, 3) with its x along `x_dir` (2, or 3,; None: the smallest rectangle round
    its plan, its long side). x is turned so that the piece's longer plan size is along it when it is not given."""
    v = np.asarray(verts, dtype=float).reshape(-1, 3)
    if x_dir is None:
        from shapely.geometry import MultiPoint
        hull = MultiPoint([tuple(p) for p in np.round(v[:, :2], 6)]).convex_hull
        axis = rectangle_axis(hull) if hull.geom_type == "Polygon" else None
        if axis is None:
            axis = np.array((1.0, 0.0))
        x = np.array((axis[0], axis[1], 0.0))
    else:
        x = np.array((float(x_dir[0]), float(x_dir[1]), 0.0))
        x = _unit(x) if _unit(x) is not None else np.array((1.0, 0.0, 0.0))
    y = np.array((-x[1], x[0], 0.0))
    a, b = v[:, :2] @ x[:2], v[:, :2] @ y[:2]
    origin = np.array((0.0, 0.0, float(v[:, 2].min()))) + x * float(a.min()) + y * float(b.min())
    return Frame(origin, x, y, float(np.ptp(a)), float(np.ptp(b)), float(np.ptp(v[:, 2])), float(v[:, 2].min()),
                 float(v[:, 2].max()))


def turned(frame, quarter):
    """The same frame turned by `quarter` × 90° about its box (x on what was y…): another face taken as its front."""
    f = frame
    for _ in range(int(quarter) % 4):
        corner = f.origin + f.x * f.length                  # (the new origin: the old box's corner on x)
        f = Frame(corner, f.y.copy(), -f.x, f.depth, f.length, f.height, f.z0, f.z1)
    return f


def _clean_ring(coords):
    """A ring's corners without the points that do not turn it (on a straight side) nor make a side under MIN_SIDE."""
    pts = [np.asarray(c, dtype=float) for c in coords]
    if len(pts) > 1 and np.allclose(pts[0], pts[-1]):
        pts = pts[:-1]
    changed = True
    while changed and len(pts) > 3:
        changed = False
        for k in range(len(pts)):
            a, b, c = pts[k - 1], pts[k], pts[(k + 1) % len(pts)]
            ab, bc = b - a, c - b
            if np.linalg.norm(ab) < MIN_SIDE or abs(ab[0] * bc[1] - ab[1] * bc[0]) < 1e-7:
                del pts[k]
                changed = True
                break
    return [(round(float(p[0]), 4), round(float(p[1]), 4)) for p in pts]


def shape_of(ring):
    """«rectangular», «L», «polygonal» (square corners otherwise, or slanted sides) or «curved» of a ring in the frame."""
    n = len(ring)
    if n > CURVED_SIDES:
        return "curved"
    square = True
    for k in range(n):
        a, b = np.asarray(ring[k - 1]), np.asarray(ring[k])
        d = _unit(b - a)
        if d is None or (abs(d[0]) < STRAIGHT and abs(d[1]) < STRAIGHT):
            square = False
    if square and n == 4:
        return "rectangular"
    if square and n == 6:
        return "L"
    return "polygonal"


def measure(verts, tris, x_dir=None, front_quarter=0):
    """The Measure of a piece's mesh (world coordinates). x_dir: its own placement's x (None: from its plan);
    front_quarter: its frame turned this many quarters (another face its front)."""
    from shapely.geometry import Polygon
    v = np.asarray(verts, dtype=float).reshape(-1, 3)
    t = np.asarray(tris, dtype=np.int64).reshape(-1, 3)
    plan = footprint(v, t)
    main = _main_part(plan)
    if x_dir is None and main is not None:
        axis = rectangle_axis(main)
        x_dir = axis if axis is not None else None
    frame = turned(make_frame(v, x_dir), front_quarter)
    outline, cutouts, area = [], [], 0.0
    if main is not None:
        area = float(plan.area)
        local = lambda pts: [tuple(p) for p in frame.local(  # noqa: E731
            np.column_stack((np.asarray(pts)[:, :2], np.zeros(len(pts)))) + np.array((0.0, 0.0, frame.z0)))[:, :2]]
        outline = _clean_ring(local(np.array(main.exterior.coords)))
        for hole in main.interiors:
            ring = _clean_ring(local(np.array(hole.coords)))
            if len(ring) >= 3 and Polygon(ring).area > 1e-6:
                xs, ys = [p[0] for p in ring], [p[1] for p in ring]
                cutouts.append(Cutout(round(min(xs), 4), round(min(ys), 4), round(max(xs), 4), round(max(ys), 4),
                                      ring))
        cutouts.sort(key=lambda c: (c.x0, c.y0))
    shape = shape_of(outline) if len(outline) >= 3 else "unknown"
    volume = None
    if len(t):
        p = v[t]
        vol = float(np.einsum("ij,ij->i", p[:, 0], np.cross(p[:, 1], p[:, 2])).sum() / 6.0)
        volume = abs(vol) if _closed(t, v) and abs(vol) > 1e-9 else None
        surface = float(np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1).sum() / 2.0)
    else:
        surface = 0.0
    return Measure(frame, outline, cutouts, shape, area, volume, surface)


def _closed(tris, verts=None):
    """Every edge shared by an even number of triangles (a closed solid, maybe of several bodies) — the corners told
    by where they are (to a tenth of a millimetre), not by their numbers: triangles that do not share their corners'
    numbers still close a solid."""
    t = np.asarray(tris, dtype=np.int64).reshape(-1, 3)
    if verts is not None:
        keys = np.round(np.asarray(verts, dtype=float).reshape(-1, 3) / ROUND).astype(np.int64)
        _u, ids = np.unique(keys, axis=0, return_inverse=True)
        t = ids.reshape(-1)[t]
    edges = np.sort(np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), axis=1)
    _u, counts = np.unique(edges, axis=0, return_counts=True)
    return bool(len(counts)) and bool(np.all(counts % 2 == 0))


def front_quarter_from_walls(frame, walls):
    """(0.713) Which way a piece with no front of its own faces: the quarter turn (0–3) that puts its back on the side
    of its box nearest to `walls` (shapely geometry: the room's outline), its front opposite — of its two long sides
    first (a worktop is against a wall along its length). 0 when nothing is near."""
    if walls is None or walls.is_empty:
        return 0
    from shapely.geometry import LineString
    o, x, y, L, D = frame.origin, frame.x, frame.y, frame.length, frame.depth
    # the box's sides, by the quarter that makes each one the back (quarter 0: the back on y = depth)
    sides = {0: (o + y * D, o + x * L + y * D), 1: (o, o + y * D), 2: (o, o + x * L), 3: (o + x * L, o + x * L + y * D)}
    best, best_key = 0, None
    for quarter, (a, b) in sides.items():
        long_side = (quarter in (0, 2)) == (L >= D)
        line = LineString([tuple(a[:2]), tuple(b[:2])])
        mid = line.interpolate(0.5, normalized=True)
        key = (round(walls.distance(mid), 3), 0 if long_side else 1, quarter)
        if best_key is None or key < best_key:
            best, best_key = quarter, key
    return best
