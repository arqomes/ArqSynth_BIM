"""(0.573, PLANO.md «Aprimorar o Gráfico Visual», step 1) The 3D modules a façade is built of, one in each cell of a
pattern — a pyramid, a funnel with its opening off the middle, a coffer, a scoop, a folded diamond, a hexagonal
prism, a cube, a «Y» —, each made in its own cell (centred on the origin, w × h, z out of the wall from 0 to its
depth), then turned and moved to its place. Pure numpy: (verts (n, 3), tris (m, 3)).

What can change from cell to cell (a modulator's value 0–1 there): its depth, its opening, its turn, its size, its
apex (where a pyramid's tip or a funnel's opening is)."""

import math

import numpy as np

KINDS = {
    "piramide": ("Pirâmide", "Pyramid"),
    "funil": ("Funil (abertura)", "Funnel (opening)"),
    "caixotao": ("Caixotão (rebaixo)", "Coffer (recess)"),
    "concha": ("Concha", "Scoop"),
    "losango": ("Losango dobrado", "Folded diamond"),
    "prisma_hex": ("Prisma hexagonal", "Hexagonal prism"),
    "cubo": ("Cubo / bloco", "Cube / block"),
    "y": ("Peça em Y", "Y piece"),
}


def _quad(a, b, c, d):
    return [(a, b, c), (a, c, d)]


def _box(w, h, d):
    x, y = w / 2.0, h / 2.0
    v = [(-x, -y, 0), (x, -y, 0), (x, y, 0), (-x, y, 0), (-x, -y, d), (x, -y, d), (x, y, d), (-x, y, d)]
    t = _quad(0, 3, 2, 1) + _quad(4, 5, 6, 7) + _quad(0, 1, 5, 4) + _quad(1, 2, 6, 5) + _quad(2, 3, 7, 6) + \
        _quad(3, 0, 4, 7)
    return v, t


def _pyramid(w, h, d, ax, ay):
    x, y = w / 2.0, h / 2.0
    v = [(-x, -y, 0), (x, -y, 0), (x, y, 0), (-x, y, 0), (ax * x, ay * y, d)]
    t = [(0, 3, 2), (0, 2, 1), (0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)]
    return v, t


def _ring(w, h, d, o, ax, ay, depth_at_hole, depth_at_rim):
    """A square frame from the cell's edge (at depth_at_rim) to an opening `o` of its size (at depth_at_hole), the
    opening's middle moved by (ax, ay) — a funnel (rim at the wall, hole out) or a coffer (rim out, hole in). With
    the back of it closed round the opening (a solid)."""
    x, y = w / 2.0, h / 2.0
    ox, oy = x * o, y * o
    cx = ax * (x - ox)
    cy = ay * (y - oy)
    outer = [(-x, -y), (x, -y), (x, y), (-x, y)]
    inner = [(cx - ox, cy - oy), (cx + ox, cy - oy), (cx + ox, cy + oy), (cx - ox, cy + oy)]
    v = [(px, py, depth_at_rim) for px, py in outer] + [(px, py, depth_at_hole) for px, py in inner] + \
        [(px, py, 0.0) for px, py in outer] + [(px, py, 0.0) for px, py in inner]
    t = []
    for i in range(4):
        j = (i + 1) % 4
        t += _quad(i, j, 4 + j, 4 + i)                       # (the sloped face, rim to opening)
        t += _quad(8 + j, 8 + i, 12 + i, 12 + j)             # (the back, round the opening)
        if depth_at_rim > 1e-9:
            t += _quad(8 + i, 8 + j, j, i)                   # (the rim's edge, down to the wall)
        if depth_at_hole > 1e-9:
            t += _quad(4 + i, 4 + j, 12 + j, 12 + i)         # (the opening's sides, back to the wall)
    return v, t


def _scoop(w, h, d, n=8):
    """A curved scoop: rising along y from the wall to its depth, round across x (a quarter of a tube)."""
    xs = np.linspace(-w / 2.0, w / 2.0, n + 1)
    ys = np.linspace(-h / 2.0, h / 2.0, n + 1)
    v, t = [], []
    for j, yy in enumerate(ys):
        for i, xx in enumerate(xs):
            v.append((xx, yy, d * math.sin(math.pi * (i / n)) * (j / n)))
    for j in range(n):
        for i in range(n):
            a = j * (n + 1) + i
            t += _quad(a, a + 1, a + n + 2, a + n + 1)
    return v, t


def _diamond(w, h, d, ax, ay):
    """A rhombus (its corners at the middles of the cell's sides) raised to a ridge at (ax, ay)."""
    x, y = w / 2.0, h / 2.0
    v = [(0, -y, 0), (x, 0, 0), (0, y, 0), (-x, 0, 0), (ax * x * 0.5, ay * y * 0.5, d)]
    t = [(0, 3, 2), (0, 2, 1), (0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)]
    return v, t


def _prism(points, d):
    n = len(points)
    v = [(px, py, 0.0) for px, py in points] + [(px, py, d) for px, py in points]
    t = [(0, k + 1, k) for k in range(1, n - 1)] + [(n, n + k, n + k + 1) for k in range(1, n - 1)]
    for i in range(n):
        j = (i + 1) % n
        t += _quad(i, j, n + j, n + i)
    return v, t


def _hexagon(w, d):
    r = w / math.sqrt(3.0)
    pts = [(r * math.cos(math.radians(30 + 60 * k)), r * math.sin(math.radians(30 + 60 * k))) for k in range(6)]
    return _prism(pts, d)


def _y(w, h, d, arm):
    """Three arms from the middle, 120° apart, `arm` of the cell wide."""
    from shapely import affinity
    from shapely.geometry import box
    from shapely.ops import unary_union
    from . import tiling as tl
    r = min(w, h) / 2.0
    a = max(arm * r * 2.0, 0.01)
    arm0 = box(-a / 2.0, 0.0, a / 2.0, r)
    shape = unary_union([affinity.rotate(arm0, 120 * k, origin=(0, 0)) for k in range(3)]).buffer(0)
    shape = shape.simplify(1e-6)
    v, t = tl.prisms([(list(shape.exterior.coords)[:-1], [])], 0.0, d)
    return v.tolist(), t.tolist()


def unit_of(key):
    """(0.582) One module from an instance's key: (verts, tris)."""
    kind, w, h, depth, opening, ax, ay = key
    return unit(kind, w, h, depth, opening, (ax, ay))


def unit(kind, w, h, depth, opening=0.5, apex=(0.0, 0.0)):
    """One module in its cell: (verts (n, 3), tris (m, 3))."""
    ax, ay = (float(c) for c in apex)
    depth = max(float(depth), 1e-4)
    o = min(max(float(opening), 0.02), 0.98)
    if kind == "piramide":
        v, t = _pyramid(w, h, depth, ax, ay)
    elif kind == "funil":
        v, t = _ring(w, h, depth, o, ax, ay, depth, 0.0)
    elif kind == "caixotao":
        v, t = _ring(w, h, depth, o, ax, ay, depth * 0.25, depth)
    elif kind == "concha":
        v, t = _scoop(w, h, depth)
    elif kind == "losango":
        v, t = _diamond(w, h, depth, ax, ay)
    elif kind == "prisma_hex":
        v, t = _hexagon(w * o * 1.6 if o < 0.6 else w, depth)
    elif kind == "y":
        v, t = _y(w, h, depth, max(o, 0.15) * 0.6)
    else:
        v, t = _box(w * (0.5 + o / 2), h * (0.5 + o / 2), depth)
    return np.asarray(v, float), np.asarray(t, np.int64)


def place(xy, kind, w, h, depth, opening, apex, turn, scale=None, most=400000, instances=None):
    """Modules at the points `xy` (n, 2): each with its own depth, opening, apex (n, 2) and turn (degrees) — arrays
    or one value for all —, scaled by `scale` (n,). One mesh (verts, tris). (0.582) `instances`: a list each
    module's {key (its shape: unit()'s arguments, rounded), x, y, turn} is added to."""
    xy = np.asarray(xy, float).reshape(-1, 2)
    n = len(xy)

    def each(value, shape=()):
        a = np.asarray(value, float)
        return np.broadcast_to(a, (n,) + shape) if a.ndim <= len(shape) else a

    depth, opening, turn = each(depth), each(opening), each(turn)
    apex = each(apex, (2,))
    scale = np.ones(n) if scale is None else each(scale)
    if instances is not None:                     # (0.582) each module's shape and place, to be one element each
        for i in range(n):
            instances.append({"key": (kind, round(float(w * scale[i]), 4), round(float(h * scale[i]), 4),
                                      round(float(depth[i]), 3), round(float(opening[i]), 2),
                                      round(float(apex[i][0]), 2), round(float(apex[i][1]), 2)),
                              "x": float(xy[i, 0]), "y": float(xy[i, 1]), "turn": float(turn[i])})
    verts, tris, k = [], [], 0
    for i in range(n):
        v, t = unit(kind, w * scale[i], h * scale[i], depth[i], opening[i], apex[i])
        a = math.radians(turn[i])
        c, s = math.cos(a), math.sin(a)
        v = np.column_stack((v[:, 0] * c - v[:, 1] * s + xy[i, 0], v[:, 0] * s + v[:, 1] * c + xy[i, 1], v[:, 2]))
        verts.append(v)
        tris.append(t + k)
        k += len(v)
        if k * 2 > most:
            raise ValueError("módulos demais: aumente o passo do padrão")
    if not verts:
        return np.zeros((0, 3)), np.zeros((0, 3), np.int64)
    return np.vstack(verts), np.vstack(tris)
