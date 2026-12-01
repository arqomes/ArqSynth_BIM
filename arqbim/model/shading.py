"""(0.640) What shades a glazed opening, measured in the model (chapter B, step 4, of docs/PLANO-RECURSOS-EM-FALTA.md):

- the overhang over it (a slab, a balcony, the roof's eaves, a beam, a brise): the angle α, in the vertical section
  across the wall, between the wall's face and the line from the opening's middle to the overhang's edge — as the
  REH measures it; 0 with nothing over it;
- what stands beside it (a wall of the same building turning out, a column, a fin): the angle β, in plan, between
  the wall's face and the line from the opening's middle to that thing's edge — to the left and to the right as
  seen from outside.

Each is the least found across the opening (three cuts: an overhang over half of it only counts for nothing), so the
whole opening has at least that shade. Measured from the outer face of the opening's wall: the depth of its own
reveal is not counted.

Pure numpy on the elements' meshes; the caller keeps the result (model/solar_gain.py)."""

import hashlib

import numpy as np

OVER = ("IfcSlab", "IfcRoof", "IfcBeam", "IfcCovering", "IfcShadingDevice", "IfcBuildingElementProxy", "IfcWall",
        "IfcMember", "IfcPlate")
BESIDE = ("IfcWall", "IfcColumn", "IfcMember", "IfcPlate", "IfcShadingDevice", "IfcBuildingElementProxy")
OUT = 0.05                          # m beyond the wall's face before a thing counts as standing out of it
NEAR = 0.02                         # m: a thing this much inside the opening's edge is still its edge's
CUTS = (-1.0 / 3.0, 0.0, 1.0 / 3.0)  # where the opening is cut across, in parts of its width / height
REACH = 15.0                        # m: how far up, out and aside things are looked for


class Scene:
    """The model's meshes as triangles, made once for all the openings of a reading: each element's when first
    asked; by classes, their middles and reaches (the ball round each) to choose among them at once."""

    def __init__(self, doc):
        self.doc = doc
        self._triangles, self._tables = {}, {}

    def triangles(self, guid):
        """(n, 3, 3) of an element, or None."""
        if guid not in self._triangles:
            obj = self.doc.get(guid) if guid else None
            mesh = getattr(obj, "mesh", None)
            tris = None
            if mesh is not None and len(mesh.verts) and len(mesh.faces):
                fans = [(f[0], f[k], f[k + 1]) for f in mesh.faces for k in range(1, len(f) - 1)]
                if fans:
                    tris = np.asarray(mesh.verts, dtype=float)[np.asarray(fans, dtype=int)]
            self._triangles[guid] = tris
        return self._triangles[guid]

    def table(self, classes):
        """(GlobalIds, their middles (k, 3), their reaches (k,)) of the elements of these classes with a mesh."""
        if classes not in self._tables:
            ids, middles, reaches = [], [], []
            for obj in self.doc.objects.values():
                if not getattr(obj, "is_bim", False) or obj.ifc_class not in classes or \
                        getattr(obj, "mesh", None) is None or not len(obj.mesh.verts):
                    continue
                lo, hi = (np.asarray(c, dtype=float) for c in obj.mesh.bounds())
                ids.append(obj.id)
                middles.append((lo + hi) / 2.0)
                reaches.append(float(np.linalg.norm(hi - lo)) / 2.0)
            self._tables[classes] = (ids, np.asarray(middles, dtype=float).reshape(-1, 3),
                                     np.asarray(reaches, dtype=float))
        return self._tables[classes]


def _cut(tris, axis, at):
    """The segments (m, 2, 3) a plane (the coordinate `axis` = `at`) cuts the triangles by."""
    d = tris[:, :, axis] - at
    crossing = (d.min(axis=1) < 0) & (d.max(axis=1) > 0)
    tris, d = tris[crossing], d[crossing]
    if not len(tris):
        return np.zeros((0, 2, 3))
    points, crosses = [], []
    for i, j in ((0, 1), (1, 2), (2, 0)):
        di, dj = d[:, i], d[:, j]
        cross = di * dj < 0
        t = np.where(cross, di / np.where(cross, di - dj, 1.0), 0.0)
        points.append(tris[:, i] + t[:, None] * (tris[:, j] - tris[:, i]))
        crosses.append(cross)
    points, crosses = np.stack(points, axis=1), np.stack(crosses, axis=1)
    good = crosses.sum(axis=1) == 2
    points, crosses = points[good], crosses[good]
    order = np.argsort(~crosses, axis=1, kind="stable")[:, :2]             # (the two edges cut, first)
    return np.take_along_axis(points, order[:, :, None], axis=1)


def _widest(segments, u, v, u_min, v_min):
    """The widest angle (°) atan2(u, v) seen from the origin among the parts of the segments with u ≥ u_min and
    v ≥ v_min (u, v: two of their coordinates); 0 with none. (Along a straight segment the angle only grows or only
    falls: its ends are enough.)"""
    if not len(segments):
        return 0.0
    p, q = segments[:, 0], segments[:, 1]
    t0, t1 = np.zeros(len(p)), np.ones(len(p))
    ok = np.ones(len(p), dtype=bool)
    for axis, least in ((u, u_min), (v, v_min)):
        a, step = p[:, axis], q[:, axis] - p[:, axis]
        flat = np.abs(step) < 1e-12
        ok &= ~flat | (a >= least)
        t = (least - a) / np.where(flat, 1.0, step)
        t0 = np.where(~flat & (step > 0), np.maximum(t0, t), t0)
        t1 = np.where(~flat & (step < 0), np.minimum(t1, t), t1)
    ok &= t0 <= t1
    if not ok.any():
        return 0.0
    p, q, t0, t1 = p[ok], q[ok], t0[ok], t1[ok]
    ends = np.concatenate((p + t0[:, None] * (q - p), p + t1[:, None] * (q - p)))
    return float(np.degrees(np.arctan2(ends[:, u], np.maximum(ends[:, v], 1e-9))).max())


_MEMO = {}                          # (0.658) key (the meshes by their content, _sign) -> (measure, ())
_FACES = {}                         # (0.658) the same, for the wall's face
MEMO_MOST = 2000


def _mesh_of(scene, guid):
    obj = scene.doc.get(guid) if guid else None
    return getattr(obj, "mesh", None)


_SIGNS = {}                         # (0.658) id(mesh) -> (mesh, its signature)


def _sign(mesh):
    """(0.658) What a mesh is, by its content — its points and triangles —, not by which object it is: moving a wall
    makes the walls joined to it again, the same as they were (a new mesh, the same shape)."""
    if mesh is None:
        return None
    found = _SIGNS.get(id(mesh))
    if found is not None and found[0] is mesh:
        return found[1]
    verts, tris = getattr(mesh, "verts", None), getattr(mesh, "tris", None)
    if verts is None or tris is None:
        sign = ("object", id(mesh))
    else:
        h = hashlib.blake2b(digest_size=16)
        h.update(np.ascontiguousarray(verts, dtype=float).tobytes())
        h.update(np.ascontiguousarray(tris, dtype=np.int64).tobytes())
        sign = h.digest()
    if len(_SIGNS) > MEMO_MOST:
        _SIGNS.clear()
    _SIGNS[id(mesh)] = (mesh, sign)
    return sign


def _remember(memo, key, value, meshes):
    if len(memo) > MEMO_MOST:
        memo.clear()
    memo[key] = (value, meshes)
    return value


def measure(scene, guid, host, middle, outward, width, height, z_mid):
    """{"over": α°, "left": β°, "right": β°} of an opening `width` × `height` whose middle in plan is `middle`, at
    the height `z_mid`, facing `outward` (2,) — `host` its wall, `guid` itself (neither shades it).
    (0.658) Remembered by what it was measured from — the opening's place and size, its wall's mesh, the meshes of the
    elements that could shade it —: after an edit only the openings it can change are measured again (the Verifier
    measured every window of the model again on every edit, 45 ms in the owner's house of 14)."""
    n = np.array((float(outward[0]), float(outward[1]), 0.0))
    n /= max(np.linalg.norm(n), 1e-12)
    along = np.array((-n[1], n[0], 0.0))                # (to the right, seen from outside)
    origin = np.array((float(middle[0]), float(middle[1]), float(z_mid)))
    frame = np.stack((along, n, np.array((0.0, 0.0, 1.0))))
    half_w, half_h = width / 2.0, height / 2.0
    place = (guid, host, tuple(np.round(origin, 6)), tuple(np.round(n, 6)), round(float(width), 6),
             round(float(height), 6))
    host_mesh = _mesh_of(scene, host)
    face_key = place + (_sign(host_mesh),)
    found = _FACES.get(face_key)
    if found is not None:
        face = found[0]
    else:
        face = 0.0                                      # the wall's outer face, out from the opening's middle
        wall = scene.triangles(host)
        if wall is not None:
            pts = ((wall - origin) @ frame.T).reshape(-1, 3)
            near = pts[np.abs(pts[:, 0]) <= half_w + 1.0]
            if len(near):
                face = max(face, float(near[:, 1].max()))
        _remember(_FACES, face_key, face, ())

    def candidates(classes, chosen):
        """The GlobalIds `chosen` picks among the classes' table (by their middles in the opening's frame and their
        reaches), the opening and its wall left out."""
        ids, middles, reaches = scene.table(classes)
        if not len(ids):
            return []
        rel = (middles - origin) @ frame.T
        rel[:, 1] -= face
        mask = chosen(rel, reaches) & (np.linalg.norm(rel, axis=1) - reaches < REACH)
        return [ids[k] for k in np.flatnonzero(mask) if ids[k] not in (guid, host)]

    def reach(chosen_ids, axis, cuts, pick):
        """The least, over the cuts, of the widest angle found among these elements."""
        widest = [0.0] * len(cuts)
        for other in chosen_ids:
            tris = scene.triangles(other)
            if tris is None:
                continue
            pts = (tris - origin) @ frame.T
            pts[:, :, 1] -= face
            for c, at in enumerate(cuts):
                widest[c] = max(widest[c], pick(_cut(pts, axis, at)))
        return min(widest)

    def side_pick(sign):
        def pick(segments):
            if not len(segments):
                return 0.0
            turned = segments.copy()
            turned[:, :, 0] *= sign
            return _widest(turned, 1, 0, OUT, half_w - NEAR)
        return pick

    over_ids = candidates(OVER, lambda rel, r: (rel[:, 1] + r > OUT) & (np.abs(rel[:, 0]) - r < half_w)
                          & (rel[:, 2] + r > half_h - NEAR))
    side_ids = {sign: candidates(BESIDE, lambda rel, r, sign=sign: (rel[:, 1] + r > OUT)
                                 & (np.abs(rel[:, 2]) - r < half_h) & (sign * rel[:, 0] + r > half_w - NEAR))
                for sign in (-1.0, 1.0)}
    every = sorted(set(over_ids) | set(side_ids[-1.0]) | set(side_ids[1.0]))
    key = place + (face, tuple(over_ids), tuple(side_ids[-1.0]), tuple(side_ids[1.0]),
                   tuple(_sign(_mesh_of(scene, g)) for g in every))
    found = _MEMO.get(key)
    if found is not None:
        return dict(found[0])
    out = {"over": reach(over_ids, 0, [c * width for c in CUTS], lambda s: _widest(s, 1, 2, OUT, half_h - NEAR)),
           "left": reach(side_ids[-1.0], 2, [c * height for c in CUTS], side_pick(-1.0)),
           "right": reach(side_ids[1.0], 2, [c * height for c in CUTS], side_pick(1.0))}
    return dict(_remember(_MEMO, key, out, ()))
