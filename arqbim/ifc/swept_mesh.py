"""(0.739) The shape of the networks' pieces — bends, tees, reducers with their sockets, valves — worked out here and not by the geometry
kernel: solids pushed along a line or turned round one (IfcExtrudedAreaSolid, IfcExtrudedAreaSolidTapered between two circles,
IfcRevolvedAreaSolid) of circles, rectangles and outlines of straight pieces. A piece with its sockets is some ten of these: 5 ms each in
the kernel, 0.05 ms here (docs/PLANO-ESTRUTURA-FLUIDA.md: «the model's shapes are ours»).

Anything else in the body gives None: the kernel makes it, as before. Only the entities' attributes are read."""

import math

import numpy as np

from .quick_mesh import EPS, _axis2, _axis3, _engine, _profile

ROUND, ROUND_SMALL = 26, 18         # sides of a circle — the kernel's own, so that a bend goes on from its pipe —; of a small turned ring
SMALL = 0.032                       # m: a turned ring of a smaller radius than this has fewer sides
STEP = math.radians(9.0)            # a bend is made of slices no wider than this


def _outline(profile, scale):
    """A profile's rings (metres): the outer one anticlockwise; a hollow one's inner ring the other way round, point by point."""
    if profile.is_a("IfcCircleProfileDef"):
        r, t = _axis2(profile.Position)
        angles = 2 * math.pi * np.arange(ROUND) / ROUND
        unit = np.column_stack((np.cos(angles), np.sin(angles)))
        radii = [float(profile.Radius)]
        if profile.is_a() == "IfcCircleHollowProfileDef":
            radii.append(radii[0] - float(profile.WallThickness))
        rings = [(unit * radius @ r.T + t) * scale for radius in radii]
        return rings[:1] + [ring[::-1] for ring in rings[1:]]
    if profile.is_a() == "IfcRectangleHollowProfileDef":
        r, t = _axis2(profile.Position)
        w = float(profile.WallThickness)
        out = []
        for k, less in enumerate((0.0, w)):
            a, b = float(profile.XDim) / 2 - less, float(profile.YDim) / 2 - less
            ring = (np.array(((-a, -b), (a, -b), (a, b), (-a, b))) @ r.T + t) * scale
            out.append(ring if k == 0 else ring[::-1])
        return out
    rings = _profile(profile)
    if len(rings) != 1:
        raise ValueError("voids")
    return [rings[0] * scale]


def _convex(ring):
    d = np.roll(ring, -1, axis=0) - ring
    e = np.roll(d, -1, axis=0)
    return bool(np.all(d[:, 0] * e[:, 1] - d[:, 1] * e[:, 0] >= -1e-15))


def _caps(rings):
    """The triangles that close a face of these rings, anticlockwise."""
    n = len(rings[0])
    if len(rings) == 1 and _convex(rings[0]):
        k = np.arange(1, n - 1)
        return np.column_stack((np.zeros(n - 2, dtype=np.int64), k, k + 1))
    if len(rings) == 2:                                     # (a hollow one: a band, point by point)
        i, j = np.arange(n), (np.arange(n) + 1) % n
        inner = n + (n - 1 - i), n + (n - 1 - j)            # (the hole goes the other way round)
        return np.concatenate((np.column_stack((i, j, inner[1])), np.column_stack((i, inner[1], inner[0]))))
    mf = _engine()
    if mf is None:
        raise ValueError("caps")
    out = np.asarray(mf.triangulate([np.ascontiguousarray(r) for r in rings]), dtype=np.int64).reshape(-1, 3)
    if not len(out):
        raise ValueError("caps")
    return out


def _sides(rings, low, high):
    """The bands of triangles between two copies of the rings, starting at the vertices `low` and `high`."""
    out, start = [], 0
    for ring in rings:
        i = np.arange(start, start + len(ring))
        j = np.roll(i, -1)
        out += [np.column_stack((low + i, low + j, high + j)), np.column_stack((low + i, high + j, high + i))]
        start += len(ring)
    return out


def _pushed(rings, top, direction, depth):
    """A prism — or, with other rings at its `top`, what goes from one to the other."""
    d = np.asarray(direction, dtype=float)
    d = d / np.linalg.norm(d)
    if d[2] < 1e-6 or depth < EPS:
        raise ValueError("direction")
    flat, high = np.concatenate(rings), np.concatenate(top)
    n, caps = len(flat), _caps(rings)
    verts = np.concatenate((np.column_stack((flat, np.zeros(n))), np.column_stack((high, np.zeros(n))) + d * depth))
    tris = np.concatenate([caps[:, ::-1], _caps(top) + n, *_sides(rings, 0, n)])
    return verts, tris


def _turned(rings, at, way, angle):
    """The rings turned `angle` round the line through `at` along `way` (both in the rings' plane)."""
    flat = np.concatenate(rings)
    n = len(flat)
    way = np.asarray(way, dtype=float)
    way = way / np.linalg.norm(way)
    away = np.array((-way[1], way[0]))
    along, out = (flat - at) @ way, (flat - at) @ away          # (how far along the line, how far from it: on one side)
    if out.min() < -1e-9 and out.max() > 1e-9:
        raise ValueError("axis")
    whole = angle > 2 * math.pi - 1e-6
    if whole:
        steps = ROUND_SMALL if np.abs(out).max() < SMALL else ROUND
        angles = 2 * math.pi * np.arange(steps) / steps
    else:
        steps = max(3, int(math.ceil(angle / STEP - 1e-9)))
        angles = angle * np.arange(steps + 1) / steps
    cos, sin = np.cos(angles)[:, None], np.sin(angles)[:, None]
    foot = np.asarray(at, dtype=float) + along[:, None] * way
    verts = np.stack((foot[:, 0] + cos * out * away[0], foot[:, 1] + cos * out * away[1],
                      sin * out * (way[0] * away[1] - way[1] * away[0])), axis=2).reshape(-1, 3)      # (way × away: up out of the plane)
    tris = []
    for k in range(steps if whole else len(angles) - 1):
        tris += _sides(rings, k * n, ((k + 1) % steps if whole else k + 1) * n)
    if not whole:
        caps = _caps(rings)
        tris += [caps[:, ::-1], caps + (len(angles) - 1) * n]
    tris = np.concatenate(tris)
    if np.abs(out).min() < 1e-9:                               # (points on the line itself: one, not one each step)
        still = np.flatnonzero(np.abs(np.tile(out, len(angles))) < 1e-9)
        same = np.arange(len(verts))
        same[still] = still % n
        tris = same[tris]
        tris = tris[(tris[:, 0] != tris[:, 1]) & (tris[:, 1] != tris[:, 2]) & (tris[:, 0] != tris[:, 2])]
        used, back = np.unique(tris, return_inverse=True)
        verts, tris = verts[used], back.reshape(-1, 3)
    return verts, tris


def _faceted(item, scale):
    """A closed shell of triangles and flat four-sided faces (a duct's reducer)."""
    place, points, tris = {}, [], []
    for face in item.Outer.CfsFaces:
        if len(face.Bounds) != 1 or not face.Bounds[0].Bound.is_a("IfcPolyLoop"):
            raise ValueError("face")
        ring = []
        for p in face.Bounds[0].Bound.Polygon:
            if p.id() not in place:
                place[p.id()] = len(points)
                points.append(p.Coordinates)
            ring.append(place[p.id()])
        if not 3 <= len(ring) <= 4:
            raise ValueError("face")
        ring = ring if face.Bounds[0].Orientation else ring[::-1]
        tris += [(ring[0], ring[k], ring[k + 1]) for k in range(1, len(ring) - 1)]
    return np.array(points, dtype=float) * scale, np.array(tris, dtype=np.int64)


def _solid(item, scale):
    kind = item.is_a()
    if kind == "IfcFacetedBrep":
        return _faceted(item, scale)
    if kind == "IfcExtrudedAreaSolid":
        rings = _outline(item.SweptArea, scale)
        verts, tris = _pushed(rings, rings, item.ExtrudedDirection.DirectionRatios, float(item.Depth) * scale)
    elif kind == "IfcExtrudedAreaSolidTapered":
        if not (item.SweptArea.is_a() == item.EndSweptArea.is_a() == "IfcCircleProfileDef"):
            raise ValueError("tapered")
        verts, tris = _pushed(_outline(item.SweptArea, scale), _outline(item.EndSweptArea, scale), item.ExtrudedDirection.DirectionRatios,
                              float(item.Depth) * scale)
    elif kind == "IfcRevolvedAreaSolid":
        axis = item.Axis
        way = (0.0, 0.0, 1.0) if axis.Axis is None else axis.Axis.DirectionRatios
        at = np.array(axis.Location.Coordinates, dtype=float) * scale
        if abs(way[2]) > 1e-9 or abs(at[2]) > 1e-9:
            raise ValueError("axis")
        verts, tris = _turned(_outline(item.SweptArea, scale), at[:2], way[:2], float(item.Angle))
    else:
        raise ValueError("item")
    a, b, c = (verts[tris[:, k]] for k in range(3))
    if float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum()) < 0:       # (turned the other way: its faces looking out)
        tris = tris[:, ::-1]
    pos = _axis3(item.Position)
    return verts @ pos[:3, :3].T + pos[:3, 3] * scale, tris


def swept_mesh(element, matrix, scale):
    """(vertices (N, 3), triangles (T, 3), [how many triangles each of its items has]) of an element whose body is only such solids, placed
    by `matrix` (4×4, metres); None when it is not one of those. scale: metres per project unit."""
    try:
        if getattr(element, "HasOpenings", None) or element.Representation is None:
            return None
        body = [r for r in element.Representation.Representations if r.RepresentationIdentifier == "Body"]
        if len(body) != 1 or not body[0].Items:
            return None
        verts, tris, counts, start = [], [], [], 0
        for item in body[0].Items:
            v, t = _solid(item, scale)
            verts.append(v)
            tris.append(t + start)
            counts.append(len(t))
            start += len(v)
        verts, tris = np.concatenate(verts), np.concatenate(tris)
        if not np.all(np.isfinite(verts)):
            return None
        m = np.asarray(matrix, dtype=float)
        if np.linalg.det(m[:3, :3]) < 0:
            tris = tris[:, ::-1]
        return verts @ m[:3, :3].T + m[:3, 3], tris, counts
    except (ValueError, AttributeError, TypeError, IndexError, ZeroDivisionError, RuntimeError):
        return None
