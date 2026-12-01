"""(0.598) The shape of the simple elements worked out here, not by the geometry kernel (OpenCascade) — the first step
of «the model's shapes are ours» of docs/PLANO-ESTRUTURA-FLUIDA.md (what an open-source BIM program does for everything).

A straight wall, a slab, a rectangular column… whose body is flat-sided prisms (IfcExtrudedAreaSolid of a polygon),
with the openings cut in it (boxes, outlines, the meshes of the structure's cuts): the prisms made and subtracted
with manifold (the boolean engine of the Presentation's diagrams, 0.493) — under 1 ms, against 15–40 ms in the kernel
for a wall with a door. The same solid: the same faces and edges, another choice of diagonals inside the flat faces
(never seen: core/mesh.TriMesh shows only the edges between faces).

Anything else — arcs in the outline, clippings, mapped items, a body of another program's making — gives None: the
kernel makes it, as before. No IfcOpenShell call here: only the entities' attributes are read.
"""

import math

import numpy as np

import os

QUICK = not os.environ.get("ARQSYNTH_KERNEL_ONLY")    # (as ifc/model.QUICK_SHAPES: all by the kernel, to compare)
EPS = 1e-9
MIN_VOLUME = 1e-12                   # m³: under it, nothing was made (left to the kernel)
GROW = 1e-9                          # m: a cut (an opening, a structure's) made this much larger every way


def _engine():
    try:
        import manifold3d
    except Exception:                # noqa: BLE001 (not installed: every shape by the kernel)
        return None
    return manifold3d


def _axis3(placement):
    """An IfcAxis2Placement3D as a 4×4 matrix (project units); None: the identity."""
    m = np.eye(4)
    if placement is None:
        return m
    if not placement.is_a("IfcAxis2Placement3D"):
        raise ValueError("placement")
    z = np.array(placement.Axis.DirectionRatios, dtype=float) if placement.Axis is not None else np.array((0, 0, 1.0))
    x = np.array(placement.RefDirection.DirectionRatios, dtype=float) if placement.RefDirection is not None \
        else np.array((1.0, 0, 0))
    z = z / np.linalg.norm(z)
    x = x - z * float(x @ z)
    n = np.linalg.norm(x)
    if n < EPS:
        raise ValueError("placement")
    x = x / n
    m[:3, 0], m[:3, 1], m[:3, 2] = x, np.cross(z, x), z
    m[:3, 3] = np.array(placement.Location.Coordinates, dtype=float)[:3]
    return m


def _axis2(placement):
    """An IfcAxis2Placement2D as (2×2 rotation, translation); None: the identity."""
    if placement is None:
        return np.eye(2), np.zeros(2)
    x = np.array(placement.RefDirection.DirectionRatios, dtype=float)[:2] if placement.RefDirection is not None \
        else np.array((1.0, 0.0))
    x = x / np.linalg.norm(x)
    return np.column_stack((x, (-x[1], x[0]))), np.array(placement.Location.Coordinates, dtype=float)[:2]


def _curve(curve):
    """A closed curve of straight pieces as its corners (N, 2), the closing one not repeated; ValueError for any
    other (arcs, a composite curve…)."""
    if curve.is_a("IfcPolyline"):
        pts = [p.Coordinates[:2] for p in curve.Points]
    elif curve.is_a("IfcIndexedPolyCurve"):
        coords = curve.Points.CoordList
        if curve.Segments:
            order = []
            for seg in curve.Segments:
                if not seg.is_a("IfcLineIndex"):
                    raise ValueError("arc")
                idx = list(seg.wrappedValue)
                order += idx if not order else idx[1:] if order[-1] == idx[0] else idx
            pts = [coords[i - 1][:2] for i in order]
        else:
            pts = [c[:2] for c in coords]
    else:
        raise ValueError("curve")
    pts = np.array(pts, dtype=float).reshape(-1, 2)
    if len(pts) > 1 and np.allclose(pts[0], pts[-1], atol=1e-9):
        pts = pts[:-1]
    if len(pts) < 3:
        raise ValueError("curve")
    return pts


def _signed_area(ring):
    x, y = ring[:, 0], ring[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def _profile(profile):
    """A profile as [outer ring, holes…] (project units; the outer one anticlockwise, the holes clockwise)."""
    if profile.ProfileType != "AREA":
        raise ValueError("profile")
    if profile.is_a("IfcRectangleProfileDef") and profile.is_a() == "IfcRectangleProfileDef":
        a, b = float(profile.XDim) / 2, float(profile.YDim) / 2
        r, t = _axis2(profile.Position)
        rings = [np.array(((-a, -b), (a, -b), (a, b), (-a, b))) @ r.T + t]
    elif profile.is_a() == "IfcArbitraryClosedProfileDef":
        rings = [_curve(profile.OuterCurve)]
    elif profile.is_a() == "IfcArbitraryProfileDefWithVoids":
        rings = [_curve(profile.OuterCurve)] + [_curve(c) for c in profile.InnerCurves]
    else:
        raise ValueError("profile")
    out = []
    for k, ring in enumerate(rings):
        area = _signed_area(ring)
        if abs(area) < EPS:
            raise ValueError("profile")
        out.append(ring if (area > 0) == (k == 0) else ring[::-1])
    return out


def _prism(mf, solid, scale):
    """An IfcExtrudedAreaSolid as a manifold, in its element's frame, in metres."""
    rings = [r * scale for r in _profile(solid.SweptArea)]
    d = np.array(solid.ExtrudedDirection.DirectionRatios, dtype=float)
    d = d / np.linalg.norm(d)
    depth = float(solid.Depth) * scale
    if d[2] < 1e-6 or depth < EPS:
        raise ValueError("direction")
    # the prism's own mesh, in 64-bit numbers (manifold's CrossSection keeps 32-bit ones: 0,2 m → 0,200000003): its
    # two caps (the rings triangulated, holes and all) and a band of two triangles for each side of each ring
    caps = np.asarray(mf.triangulate([np.ascontiguousarray(r) for r in rings]), dtype=np.int64).reshape(-1, 3)
    if not len(caps):
        raise ValueError("profile")
    flat = np.concatenate(rings)
    n = len(flat)
    height = depth * d[2]
    bottom = np.column_stack((flat, np.zeros(n)))
    top = np.column_stack((flat + np.array((d[0] / d[2], d[1] / d[2])) * height, np.full(n, height)))
    tris = [caps[:, ::-1], caps + n]
    start = 0
    for ring in rings:
        i = np.arange(start, start + len(ring))
        j = np.roll(i, -1)
        tris += [np.column_stack((i, j, j + n)), np.column_stack((i, j + n, i + n))]
        start += len(ring)
    pos = _axis3(solid.Position)
    pos[:3, 3] *= scale
    verts = np.concatenate((bottom, top)) @ pos[:3, :3].T + pos[:3, 3]
    out = mf.Manifold(mf.Mesh64(vert_properties=np.ascontiguousarray(verts, dtype=np.float64),
                                tri_verts=np.ascontiguousarray(np.concatenate(tris), dtype=np.uint64)))
    if out.status() != mf.Error.NoError or out.is_empty():
        raise ValueError("prism")
    return out


def _face_set(mf, item, scale):
    """A closed IfcPolygonalFaceSet / IfcTriangulatedFaceSet (a structure's cut in a wall) as a manifold, metres."""
    from ..core.mesh import triangulate_polygon
    verts = np.array(item.Coordinates.CoordList, dtype=float).reshape(-1, 3) * scale
    tris = []
    if item.is_a("IfcTriangulatedFaceSet"):
        tris = [[i - 1 for i in t] for t in item.CoordIndex]
    elif item.is_a("IfcPolygonalFaceSet"):
        if item.PnIndex:
            raise ValueError("faces")
        for face in item.Faces:
            if face.is_a("IfcIndexedPolygonalFaceWithVoids"):
                raise ValueError("faces")
            idx = [i - 1 for i in face.CoordIndex]
            if len(idx) == 3:
                tris.append(idx)
            else:
                tris += [[idx[a], idx[b], idx[c]] for a, b, c in triangulate_polygon(verts[idx])]
    else:
        raise ValueError("faces")
    mesh = mf.Mesh64(vert_properties=np.ascontiguousarray(verts, dtype=np.float64),
                     tri_verts=np.ascontiguousarray(tris, dtype=np.uint64))
    if hasattr(mesh, "merge"):
        mesh.merge()
    out = mf.Manifold(mesh)
    if out.status() != mf.Error.NoError or out.is_empty():
        raise ValueError("faces")
    if out.volume() < 0:
        raise ValueError("faces")
    return out


def body_points(element, scale):
    """(0.599) The corners of an element whose body is prisms (an opening's box, a door's outline), in its own
    frame, metres: (N, 3) — to measure it without making its shape; None for any other body."""
    try:
        out = []
        for item in _body_items(element):
            if item.is_a() != "IfcExtrudedAreaSolid":
                return None
            d = np.array(item.ExtrudedDirection.DirectionRatios, dtype=float)
            d = d / np.linalg.norm(d)
            flat = np.concatenate(_profile(item.SweptArea)) * scale
            n = len(flat)
            bottom = np.column_stack((flat, np.zeros(n)))
            pos = _axis3(item.Position)
            pos[:3, 3] *= scale
            both = np.concatenate((bottom, bottom + d * float(item.Depth) * scale))
            out.append(both @ pos[:3, :3].T + pos[:3, 3])
        return np.concatenate(out)
    except (ValueError, AttributeError, TypeError, IndexError, ZeroDivisionError):
        return None


def _body_items(element):
    """The items of an element's one Body representation, or ValueError."""
    rep = element.Representation
    if rep is None:
        raise ValueError("body")
    body = [r for r in rep.Representations if r.RepresentationIdentifier == "Body"]
    if len(body) != 1 or not body[0].Items:
        raise ValueError("body")
    return body[0].Items


def _solid(mf, element, scale, cuts=False):
    """An element's body as one manifold in its own frame (metres): one prism — and, for an opening (`cuts`), closed
    face sets too, any number of them, joined. (An element of several pieces — a piece of furniture, a railing — is
    left to the kernel, which keeps each piece's own faces where they touch; joined here, they would lose them.)"""
    parts = []
    items = _body_items(element)
    if len(items) != 1 and not cuts:
        raise ValueError("body")
    for item in items:
        if item.is_a("IfcExtrudedAreaSolid") and item.is_a() == "IfcExtrudedAreaSolid":
            parts.append(_prism(mf, item, scale))
        elif cuts and (item.is_a("IfcPolygonalFaceSet") or item.is_a("IfcTriangulatedFaceSet")):
            parts.append(_face_set(mf, item, scale))
        else:
            raise ValueError("item")
    out = parts[0]
    for p in parts[1:]:
        out = out + p
    return out


def quick_mesh(element, placement_of, scale):
    """(vertices (N, 3), triangles (T, 3)) of an element made of prisms with its openings cut, in the coordinates
    `placement_of(entity)` gives (a 4×4 matrix, metres); None when it is not one of those — the kernel's, then.
    scale: metres per project unit."""
    mf = _engine()
    if mf is None:
        return None
    try:
        if getattr(element, "HasProjections", None) or getattr(element, "IsDecomposedBy", None):
            return None
        body = _solid(mf, element, scale)
        m = np.asarray(placement_of(element), dtype=float)
        if abs(np.linalg.det(m[:3, :3]) - 1.0) > 1e-6:
            return None
        inv = np.linalg.inv(m)
        holes = []
        for rel in getattr(element, "HasOpenings", None) or ():
            opening = rel.RelatedOpeningElement
            if getattr(opening, "HasOpenings", None):
                return None
            rel_m = inv @ np.asarray(placement_of(opening), dtype=float)
            hole = _solid(mf, opening, scale, cuts=True).transform(np.ascontiguousarray(rel_m[:3, :]))
            # a nanometre larger every way: a cut is often meant flush with a face of its wall (a door's foot at the
            # wall's base, a column as high as the wall), but its numbers come through a matrix — a hair inside the
            # face, it would leave a skin of no thickness there
            box = np.asarray(hole.bounding_box(), dtype=float)
            lo, hi = box[:3], box[3:]
            middle = (lo + hi) / 2
            grow = 1.0 + 2 * GROW / np.maximum(hi - lo, 1e-6)
            holes.append(hole.translate(tuple(-middle)).scale(tuple(grow)).translate(tuple(middle)))
        if holes:
            body = mf.Manifold.batch_boolean([body] + holes, mf.OpType.Subtract)
        if body.status() != mf.Error.NoError or body.is_empty() or body.volume() < MIN_VOLUME:
            return None
        mesh = body.to_mesh64() if hasattr(body, "to_mesh64") else body.to_mesh()
        verts = np.asarray(mesh.vert_properties, dtype=float)[:, :3]
        tris = np.asarray(mesh.tri_verts, dtype=np.int64).reshape(-1, 3)
        if not len(tris) or not np.all(np.isfinite(verts)):
            return None
        return verts @ m[:3, :3].T + m[:3, 3], tris
    except (ValueError, AttributeError, TypeError, IndexError, ZeroDivisionError, RuntimeError, np.linalg.LinAlgError):
        return None


def edge_segments(verts, tris, digits=5):
    """(tests) The lines an element is drawn with — the edges between its faces, those in one straight line joined —
    as a sorted list of ((x, y, z), (x, y, z)) rounded: the same for two meshes of the same solid, whatever their
    triangles."""
    from ..core.mesh import TriMesh
    mesh = TriMesh(verts, tris)
    pairs, _faces = mesh.edge_array()
    v = mesh.verts
    lines = {}
    for a, b in pairs:
        p, q = v[a], v[b]
        d = q - p
        length = float(np.linalg.norm(d))
        if length < 1e-9:
            continue
        d = d / length
        lead = int(np.argmax(np.abs(d) > 1e-6))
        if d[lead] < 0:
            d, p, q = -d, q, p
        foot = p - d * float(p @ d)                       # the line: its direction and its point nearest the origin
        key = (tuple(np.round(d, 4) + 0.0), tuple(np.round(foot, 4) + 0.0))
        lines.setdefault(key, []).append((float(p @ d), float(q @ d), d, foot))
    out = []
    for spans in lines.values():
        spans.sort(key=lambda s: s[0])
        d, foot = spans[0][2], spans[0][3]
        lo, hi = spans[0][0], spans[0][1]
        merged = []
        for a, b, _d, _f in spans[1:]:
            if a <= hi + 1e-6:
                hi = max(hi, b)
            else:
                merged.append((lo, hi))
                lo, hi = a, b
        merged.append((lo, hi))
        for a, b in merged:
            out.append((tuple(round(float(c), digits) + 0.0 for c in foot + d * a),
                        tuple(round(float(c), digits) + 0.0 for c in foot + d * b)))
    return sorted(out)


def same_solid(a, b, tol=1e-4, closed=True):
    """(tests) Two meshes (verts, tris) of the same solid? Their volumes, their boxes and the lines they are drawn
    with (edge_segments) the same, within `tol` (m) — and (`closed`) the first one closed. Returns (True, "") or
    (False, why)."""
    from ..core.mesh import TriMesh
    ma, mb = TriMesh(*a), TriMesh(*b)
    va, vb = ma.volume(), mb.volume()
    if abs(va - vb) > max(tol * tol, 1e-6 * abs(va)):
        return False, "volume {:.6f} != {:.6f}".format(va, vb)
    for ca, cb in zip(ma.bounds(), mb.bounds()):
        if np.max(np.abs(ca - cb)) > tol:
            return False, "caixa {} != {}".format(ca, cb)
    ea, eb = edge_segments(*a, digits=4), edge_segments(*b, digits=4)
    if len(ea) != len(eb):
        return False, "arestas {} != {}".format(len(ea), len(eb))
    for (p, q), (r, s) in zip(ea, eb):
        if math.dist(p, r) > 10 * tol or math.dist(q, s) > 10 * tol:
            return False, "aresta {} {} != {} {}".format(p, q, r, s)
    # (`a` is ours: always closed — the kernel's has, now and then, a crack along a door's foot, where the opening's
    # box and the wall's base are in one plane)
    if closed and not ma.is_closed():
        return False, "aberta"
    return True, ""
