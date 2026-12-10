"""(0.563, PLANO.md «Gerador de revestimentos 3D em IFC», step 2) A Revestimento, mixed into IfcModel: an IfcCovering
(CLADDING on an upright face, FLOORING on a floor, CEILING under one) laid in pieces on a flat face — each piece its
own solid with the joints between, on its bed of glue or mortar, the grout set back in the joints. Its type an
IfcCoveringType of the finish's name; its material a layer set (bed, piece); its body two tessellated items, the
pieces in their material's colour and the bed and grout in theirs; Qto_CoveringBaseQuantities (Width, GrossArea,
NetArea) and ArqSynth_Paginacao (whole and cut pieces, narrow cuts, the narrowest).

ArqSynth_Parametros: Elemento "tiled_covering", Contorno and Furos (the face in its own frame — its placement: x, y
in the face, z out of it), Paginacao (core/tiling's layout, JSON), Acabamento (core/covering_finishes key), Material,
Espessura (the piece's), Cama, MaterialCama, Junta (the grout's material, «» none), Recuo, Origem (the element or
drawing it was laid on)."""

import json

import numpy as np

import ifcopenshell
import ifcopenshell.api
import ifcopenshell.api.owner
import ifcopenshell.guid
import ifcopenshell.util.element
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient

from ..core import covering_finishes as cf
from ..core import tiling as tl
from .edit import EditRefused

api = ifcopenshell.api
KIND = "tiled_covering"
MAX_PIECES = 20000          # the most pieces one Revestimento carries (a whole façade in 10 × 10 cm mosaic is not one)


def _pts(text):
    return [tuple(float(v) for v in q.split(",")) for q in (text or "").split(";") if q]


def _text(pts):
    return ";".join("{:.6f},{:.6f}".format(float(x), float(y)) for x, y in pts)


def predefined_for(normal):
    """CLADDING on an upright face, FLOORING on one facing up, CEILING on one facing down."""
    nz = float(normal[2])
    return "FLOORING" if nz > 0.7 else "CEILING" if nz < -0.7 else "CLADDING"


def _finer(verts, tris, edge, rounds=4):
    """(0.581) A mesh with its long triangles cut in four (each edge's middle a new point), up to `rounds` times,
    until none is longer than `edge` — to follow a curved surface it is put on."""
    from ..core import surfaces
    v, t = surfaces.weld(np.asarray(verts, float), np.asarray(tris, np.int64).reshape(-1, 3))
    for _ in range(rounds):
        e = np.stack((t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]), axis=1)
        length = np.linalg.norm(v[e[:, :, 0]] - v[e[:, :, 1]], axis=2).max(axis=1)
        if not (length > edge).any() or len(t) * 4 > 300000:
            break
        long_ = np.ones(len(t), bool)                    # (all of them, so that neighbours share each new point)
        keys = np.sort(e[long_].reshape(-1, 2), axis=1)
        uniq, inv = np.unique(keys, axis=0, return_inverse=True)
        mids = (v[uniq[:, 0]] + v[uniq[:, 1]]) / 2.0
        base = len(v)
        v = np.vstack((v, mids))
        m = (inv.reshape(-1, 3) + base)
        a, b, c = t[long_, 0], t[long_, 1], t[long_, 2]
        ab, bc, ca = m[:, 0], m[:, 1], m[:, 2]
        new = np.vstack((np.column_stack((a, ab, ca)), np.column_stack((ab, b, bc)), np.column_stack((ca, bc, c)),
                         np.column_stack((ab, bc, ca))))
        t = np.vstack((t[~long_], new))
    return v, t


def face_frame_and_shape(outline, holes=()):
    """(frame (4, 4), face shapely in it) of a 3D face (its outline and holes): on a wall x level along it and y
    up, on a floor x east and y north."""
    fr = tl.face_frame(outline)
    o, x, y, n = fr
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = x, y, n, o
    face = Polygon(tl.to_plane(outline, fr), [tl.to_plane(h, fr) for h in holes if len(h) >= 3]).buffer(0)
    return m, face


CUSTOM_KEY = "RevestimentosProprios"


class TiledCoveringMixin:
    def load_custom_finishes(self):
        """(0.569) The project's own finishes put in the catalogue (once per change of them)."""
        project = self.file.by_type("IfcProject")
        raw = self._params(project[0]).get(CUSTOM_KEY) if project else None
        if raw and raw != getattr(self, "_custom_seen", None):
            self._custom_seen = raw
            try:
                cf.register(json.loads(raw))
            except ValueError:
                pass

    def save_custom_finish(self, guid, name):
        """(0.569) A Revestimento's finish as it is now — piece, bond, joints, bed, grout — kept as a finish of one's
        own under `name` (in the project, its key returned)."""
        import re
        p = self.tiled_params(guid)
        d = p["layout"]
        key = cf.CUSTOM_PREFIX + (re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "revestimento")
        entry = {"key": key, "name_pt": name, "name_en": name, "material": p["material"], "w": d["w"], "h": d["h"],
                 "thickness": p["thickness"], "pattern": d["pattern"], "joint": d["joint"], "bond": d["bond"],
                 "bed": p["bed"], "bed_material": p["bed_material"], "grout": p["grout"] or "",
                 "recess": p["recess"], "lengths": list(d.get("lengths") or [])}
        project = self.file.by_type("IfcProject")[0]
        try:
            old = json.loads(self._params(project).get(CUSTOM_KEY) or "[]")
        except ValueError:
            old = []
        old = [q for q in old if q.get("key") != key] + [entry]
        self._set_params(project, {CUSTOM_KEY: json.dumps(old, ensure_ascii=False)})
        cf.register([entry])
        e = self.by_guid(guid)
        self._set_params(e, {"Acabamento": key})
        self._tiled_body(e)                               # (its type now the finish's own name)
        return key, entry

    def tiled_on(self, host, point, normal, reach=0.01):
        """(outline, holes, normal) of the flat face of element `host` round `point` (world), facing `normal` — or
        None. `reach`: how far the face may be from the point (following: anywhere in its plane)."""
        from ..core import face_region
        e = self.by_guid(host)
        joined = [host]                                   # (0.568) a wall's: the walls joined to it too — at a
        for rel in list(getattr(e, "ConnectedTo", None) or ()) + list(getattr(e, "ConnectedFrom", None) or ()):
            for other in (getattr(rel, "RelatingElement", None), getattr(rel, "RelatedElement", None)):
                if other is not None and other.GlobalId not in joined and other.is_a("IfcWall"):
                    joined.append(other.GlobalId)        # corner the square of it in this face's plane is its own
        shapes = self.triangulate(joined)
        found = shapes.get(host)
        if found is None:
            return None
        verts, tris = [np.asarray(found[0], float)], [np.asarray(found[1])]
        lo, hi = verts[0].min(axis=0) - 0.6, verts[0].max(axis=0) + 0.6
        k = len(verts[0])
        for g in joined[1:]:                              # (only its pieces by the host's end — the corner — not a
            if g not in shapes:                           # wall in line with it all along)
                continue
            v, t = np.asarray(shapes[g][0], float), np.asarray(shapes[g][1])
            c = v[t].mean(axis=1)
            near = ((c[:, :2] >= lo[:2]) & (c[:, :2] <= hi[:2])).all(axis=1)
            if near.any():
                verts.append(v)
                tris.append(t[near] + k)
                k += len(v)
        return face_region.face_at(np.vstack(verts), np.vstack(tris), point, normal, reach)

    def remember_face(self, guid, host, point, normal, stretch=None, ends=()):
        """(0.564) The face a Revestimento was laid on, kept in its host's own coordinates (so that it follows it):
        Origem, FacePonto, FaceNormal; (0.567) `stretch` (a, b, height): only that stretch of it (a room's) —
        Recorte; (0.687) `ends`: how its ends are cut or carried on at the room's corners (face_region
        .clip_to_stretch), kept with it, so that following its wall keeps them."""
        e, _ = self._require(guid, KIND)
        h = self.by_guid(host)
        m = self._placement_si(h)
        inv = np.linalg.inv(m)
        local = inv @ np.append(np.asarray(point, float), 1.0)
        n = inv[:3, :3] @ np.asarray(normal, float)
        changes = {"Origem": host, "FacePonto": "{:.6f},{:.6f},{:.6f}".format(*local[:3]),
                   "FaceNormal": "{:.6f},{:.6f},{:.6f}".format(*n)}
        if stretch is not None:
            a, b, height = stretch
            la, lb = (inv @ np.append(np.asarray(q, float), 1.0) for q in (a, b))
            changes["Recorte"] = "{:.6f},{:.6f},{:.6f};{:.6f},{:.6f},{:.6f};{:.6f}".format(*la[:3], *lb[:3], height)
            if ends:
                changes["Recorte"] += ";" + "|".join("{}:{:.5f}:{:.4f}:{:.4f}".format(*q) for q in ends)
        self._set_params(e, changes)
        if h.is_a("IfcElement") and not h.is_a("IfcCovering"):
            self._cover(e, h)                             # (IfcRelCoversBldgElements: the host knows it)

    def cover_space(self, guid, space):
        """(0.567) A Revestimento tied to the room it finishes (IfcRelCoversSpaces: a floor, a ceiling) — (0.697)
        or a ceiling of the program's (a false ceiling)."""
        e, _ = self._require(guid, KIND, "ceiling")
        s = self.by_guid(space)
        if s is None:
            return
        rel = next((r for r in self.file.by_type("IfcRelCoversSpaces") if r.RelatingSpace == s), None)
        if rel is None:
            self.file.create_entity("IfcRelCoversSpaces", GlobalId=ifcopenshell.guid.new(),
                                    OwnerHistory=api.owner.create_owner_history(self.file), RelatingSpace=s,
                                    RelatedCoverings=[e])
        elif e not in rel.RelatedCoverings:
            rel.RelatedCoverings = list(rel.RelatedCoverings) + [e]
        self._set_params(e, {"Ambiente": space})

    def add_module_covering(self, wall, side, mesh, material, name, operator="", mirror=False, lang="pt",
                            each=False):
        """(0.573) The Visual Graph's 3D modules (a mesh made on the wall's face: x along it, y up, z out of it) on a
        straight wall's face (`side` +1 its front): an IfcCovering CLADDING of them, keeping the operator that made
        them, placed with the wall (so it moves with it). Returns it."""
        if self.kind_of(wall) not in ("wall", "curved_wall", "param_surface"):
            raise EditRefused("modules_wall")
        f = self.file
        e = api.root.create_entity(f, ifc_class="IfcCovering", name=name, predefined_type="CLADDING")
        self._place(e, self._placement_si(self.by_guid(wall)))
        host = self.by_guid(wall)
        api.spatial.assign_container(f, products=[e], relating_structure=ifcopenshell.util.element.get_container(host)
                                     or self.storey())
        self._mark(e, "gv_modules")
        self._set_params(e, {"Parede": wall, "Lado": int(side)})
        self._cover(e, host)
        self.set_module_covering(e.GlobalId, mesh, material, operator, mirror, lang, each)
        return e

    def set_module_covering(self, guid, mesh, material, operator="", mirror=False, lang="pt", each=None):
        """(0.574) A module covering's modules made again (the GV Player changed a measure, its operator updated).
        (0.582) `each`: one element a module (shared shapes) — else one covering of them all (None: as it was)."""
        from . import catalog
        e = self.by_guid(guid)
        p = self._params(e)
        wall, side = p["Parede"], int(p.get("Lado") or 1)
        if self.by_guid(wall) is None:
            raise EditRefused("modules_wall")
        each = bool(float(p.get("CadaModulo") or 0)) if each is None else bool(each)
        self._drop_module_parts(e)
        if each and mesh.get("instances") and self.kind_of(wall) == "wall":
            return self._module_parts(e, wall, side, mesh, material, operator, mirror, lang)
        self._set_params(e, {"CadaModulo": 0.0})
        local, t = self.module_local(wall, side, mesh, mirror)
        if not len(t):
            raise EditRefused("tiling_empty")
        if len(t) > 600000:
            raise EditRefused("tiling_too_many")
        f, s = self.file, 1.0 / self.unit_scale
        key = material if material in catalog.MATERIALS else "concreto"
        self._clear_representations(e)
        item = f.createIfcTriangulatedFaceSet(
            f.createIfcCartesianPointList3D([tuple(float(c) * s for c in row) for row in local]), None, None,
            [tuple(int(i) + 1 for i in row) for row in t], None)
        api.geometry.assign_representation(f, product=e, representation=f.createIfcShapeRepresentation(
            self.body, self.body.ContextIdentifier, "Tessellation", [item]))
        mat = self._material(key, lang)
        f.createIfcStyledItem(item, [self._material_style(mat)], None)
        if ifcopenshell.util.element.get_material(e, should_skip_usage=True) != mat:
            api.material.unassign_material(f, products=[e])
            api.material.assign_material(f, products=[e], type="IfcMaterial", material=mat)
        self._set_params(e, {"Operador": operator or "", "Material": key, "Modulos": int(mesh.get("modules") or 0)})
        self._module_type([e], operator)                 # (0.579) its type: the operator's name
        return e

    def _move_keeping_children(self, e, matrix):
        """(0.582) An element's placement written in place (the same IfcLocalPlacement, a new axis placement in it):
        what is placed relative to it moves with it — IfcOpenShell's own editing keeps those still."""
        if not getattr(e, "IsDecomposedBy", None) or e.ObjectPlacement is None:
            self._place(e, matrix)
            return
        import ifcopenshell.util.placement as up
        f, s = self.file, 1.0 / self.unit_scale
        m = np.array(matrix, dtype=float)
        m[:3, 3] += self.origin
        m[:3, 3] *= s                                     # (in the file's units)
        if e.ObjectPlacement.PlacementRelTo is not None:  # (relative to what it is placed in — a storey)
            m = np.linalg.inv(up.get_local_placement(e.ObjectPlacement.PlacementRelTo)) @ m
        e.ObjectPlacement.RelativePlacement = f.createIfcAxis2Placement3D(
            f.createIfcCartesianPoint(tuple(float(c) for c in m[:3, 3])),
            f.createIfcDirection(tuple(float(c) for c in m[:3, 2])),
            f.createIfcDirection(tuple(float(c) for c in m[:3, 0])))

    def add_gridshell_bars(self, bars, diameter, wall, material, name, lang="pt", storey=None):
        """(0.583) A gridshell's bars at once: each an IfcMember (MEMBER) — a round tube (one
        IfcCircleHollowProfileDef shared by all) extruded from its start to its end —, all of one type, material and
        storey, set in one go (made one by one through the steel piece's way, 120 bars took half a minute). In a
        group named `name`. Returns them."""
        f, s = self.file, 1.0 / self.unit_scale
        profile = f.createIfcCircleHollowProfileDef("AREA", "CHS {:.0f}x{:.1f}".format(diameter * 1000, wall * 1000),
                                                    None, float(diameter / 2.0 * s), float(wall * s))
        ty = next((t_ for t_ in f.by_type("IfcMemberType") if t_.Name == profile.ProfileName), None)
        if ty is None:
            ty = api.root.create_entity(f, ifc_class="IfcMemberType", name=profile.ProfileName,
                                        predefined_type="MEMBER")
        mat = self._material(material, lang)
        container = self.storey(storey) if storey is not None else self.storey_at(
            float(min(min(p[2], q[2]) for p, q in bars)) + 0.01)
        origin = f.createIfcCartesianPoint((0.0, 0.0, 0.0))
        zdir = f.createIfcDirection((0.0, 0.0, 1.0))
        out = []
        for k, (p, q) in enumerate(bars):
            p, q = np.asarray(p, float), np.asarray(q, float)
            d = q - p
            ln = float(np.linalg.norm(d))
            z = d / ln
            a = np.array((0.0, 0.0, 1.0)) if abs(z[2]) < 0.9 else np.array((1.0, 0.0, 0.0))
            x = np.cross(a, z)
            x /= np.linalg.norm(x)
            m = np.eye(4)
            m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = x, np.cross(z, x), z, p
            e = f.createIfcMember(ifcopenshell.guid.new(), None, "{} {}".format(name, k + 1), None, None, None, None,
                                  None, "MEMBER")
            self._place(e, m)
            solid = f.createIfcExtrudedAreaSolid(profile, f.createIfcAxis2Placement3D(origin, None, None), zdir,
                                                 ln * s)
            e.Representation = f.createIfcProductDefinitionShape(None, None, [f.createIfcShapeRepresentation(
                self.body, self.body.ContextIdentifier, "SweptSolid", [solid])])
            out.append(e)
        if out:
            api.spatial.assign_container(f, products=out, relating_structure=container)
            api.material.assign_material(f, products=out, type="IfcMaterial", material=mat)
            api.type.assign_type(f, related_objects=out, relating_type=ty)
            grp = api.group.add_group(f, name=name)
            api.group.assign_group(f, products=out, group=grp)
        return out

    def _drop_module_parts(self, e):
        """(0.582) A module covering's own module elements (and their shared shapes) taken away."""
        f = self.file
        for rel in list(getattr(e, "IsDecomposedBy", None) or ()):
            for part in list(rel.RelatedObjects):
                api.root.remove_product(f, product=part)
            if self.by_guid(rel.GlobalId) is not None and rel in f:
                try:
                    f.remove(rel)
                except RuntimeError:
                    pass

    def _module_parts(self, e, wall, side, mesh, material, operator, mirror, lang):
        """(0.582) One element a module (IfcCovering CLADDING, its kind «gv_module»): each module shape made once
        (an IfcRepresentationMap) and every module that has it an IfcMappedItem of it, placed in the face at its
        point and turned — light however many; the elements under the covering (IfcRelAggregates), placed in it, so
        that they move with it."""
        from ..core import modules as mods
        from . import catalog
        f, s = self.file, 1.0 / self.unit_scale
        key = material if material in catalog.MATERIALS else "concreto"
        mat = self._material(key, lang)
        style = self._material_style(mat)
        frame = self.element_frame(wall)
        u_dir = np.array((1.0, 0.0, 0.0)) if side > 0 or not mirror else np.array((-1.0, 0.0, 0.0))
        fx0, _a, fx1, _b = mesh["panel"]["shape"].bounds
        lift = float(mesh.get("lift") or 0.0)
        origin3 = f.createIfcCartesianPoint((0.0, 0.0, 0.0))
        maps, parts = {}, []
        self._clear_representations(e)                   # (the covering itself: the modules' parent, no body)
        for k, inst in enumerate(mesh["instances"]):
            if inst["key"] not in maps:                  # (stored with z the other way: the face's frame is
                v, t = mods.unit_of(inst["key"])         # left-handed against the wall's — see the placement)
                v = v * np.array((1.0, 1.0, -1.0))
                t = t[:, [0, 2, 1]]
                item = f.createIfcTriangulatedFaceSet(
                    f.createIfcCartesianPointList3D([tuple(float(c) * s for c in row) for row in v]), None, True,
                    [tuple(int(i) + 1 for i in row) for row in t], None)
                f.createIfcStyledItem(item, [style], None)
                rep = f.createIfcShapeRepresentation(self.body, self.body.ContextIdentifier, "Tessellation", [item])
                maps[inst["key"]] = f.createIfcRepresentationMap(f.createIfcAxis2Placement3D(origin3, None, None), rep)
            u = inst["x"] if not (side < 0 and mirror) else fx0 + fx1 - inst["x"]
            if side > 0:
                at = np.array((frame.x0 + u, frame.y1 + lift, frame.z0 + inst["y"]))
            else:
                at = np.array((frame.x0 + u, frame.y0 - lift, frame.z0 + inst["y"]))
            a = np.radians(inst["turn"])
            up = np.array((0.0, 0.0, 1.0))
            ex = np.cos(a) * u_dir + np.sin(a) * up
            ey = -np.sin(a) * u_dir + np.cos(a) * up
            axis = np.cross(ex, ey)                       # (= −out: the stored shape's z reversed comes out)
            place = f.createIfcAxis2Placement3D(f.createIfcCartesianPoint(tuple(float(c) * s for c in at)),
                                                f.createIfcDirection(tuple(float(c) for c in axis)),
                                                f.createIfcDirection(tuple(float(c) for c in ex)))
            item = f.createIfcMappedItem(maps[inst["key"]], f.createIfcCartesianTransformationOperator3D(
                None, None, origin3, None, None))
            part = api.root.create_entity(f, ifc_class="IfcCovering", name="{} · {}".format(e.Name or "", k + 1),
                                          predefined_type="CLADDING")
            part.ObjectPlacement = f.createIfcLocalPlacement(e.ObjectPlacement, place)
            api.geometry.assign_representation(f, product=part, representation=f.createIfcShapeRepresentation(
                self.body, self.body.ContextIdentifier, "MappedRepresentation", [item]))
            parts.append(part)
        if parts:
            api.aggregate.assign_object(f, relating_object=e, products=parts)
            api.material.assign_material(f, products=parts, type="IfcMaterial", material=mat)
        self._set_params(e, {"Operador": operator or "", "Material": key, "Modulos": len(parts), "CadaModulo": 1.0,
                             "Formas": len(maps)})
        self._module_type([e] + parts, operator)
        return e

    def _module_type(self, products, operator):
        """(0.579) The modules' type: the operator's name (one IfcCoveringType per operator)."""
        f = self.file
        try:
            tname = (json.loads(operator).get("name") if operator else "") or "Módulos"
        except ValueError:
            tname = "Módulos"
        ctype = next((ty for ty in f.by_type("IfcCoveringType") if ty.Name == tname
                      and ty.PredefinedType == "CLADDING"), None)
        if ctype is None:
            ctype = api.root.create_entity(f, ifc_class="IfcCoveringType", name=tname, predefined_type="CLADDING")
        todo = [p for p in products if ifcopenshell.util.element.get_type(p) != ctype]
        if todo:
            api.type.assign_type(f, related_objects=todo, relating_type=ctype)

    def module_local(self, wall, side, mesh, mirror=False):
        """(0.575) A Visual Graph mesh (made on the wall's face: x along it, y up, z out) in the wall's own
        coordinates on that face (`side` +1 its front): (verts, tris) — what its placement takes to the world."""
        v = np.asarray(mesh["verts"], float)
        t = np.asarray(mesh["tris"], np.int64).reshape(-1, 3)
        u, h, w = v[:, 0], v[:, 1], v[:, 2]
        if self.kind_of(wall) == "param_surface":        # (0.581) on a parametric surface: put back on it
            from ..core import param_surface as ps
            from ..core import surface_sheet
            on = ps.Surface(self.surface_definition(wall))
            if mirror:                                    # (drawn as seen from its other side: put back)
                fx0, _a, fx1, _b = mesh["panel"]["shape"].bounds
                v = np.column_stack((fx0 + fx1 - v[:, 0], v[:, 1], v[:, 2]))
                t = t[:, [0, 2, 1]]
            # (each module made finer first, so that its faces follow the surface's curve)
            vv, tt = _finer(v, t, max(0.05, min(surface_sheet.flat_size(on)) / 40.0))
            local = surface_sheet.to_surface(on, vv, 1.0 if side > 0 else -1.0)
            if side < 0:
                tt = tt[:, [0, 2, 1]]
            return np.asarray(local, float), tt
        if self.kind_of(wall) == "curved_wall":          # (0.578) bent round the curved face, as its sheets are
            from ..core import surfaces
            frame, _face, radius, turn = self.curved_face(wall, 1 if side > 0 else -1)
            step = surfaces.strip_step(radius, frame.length)
            local = surfaces.bend(np.column_stack((u, h, w)), radius, turn, -1.0 if side > 0 else 1.0, step)
            if turn * (1 if side > 0 else -1) < 0:
                t = t[:, [0, 2, 1]]
            return np.asarray(local, float)[:, :3], t
        frame = self.element_frame(wall)
        if side > 0:
            local = np.column_stack((frame.x0 + u, frame.y1 + w, frame.z0 + h))
        else:                                             # (the back face, seen from behind: left and right swapped)
            fx0, _a, fx1, _b = mesh["panel"]["shape"].bounds
            uu = (fx0 + fx1) - u if mirror else u
            local = np.column_stack((frame.x0 + uu, frame.y0 - w, frame.z0 + h))
        if side > 0 or mirror:                            # (the panel's frame onto the wall's turns the faces
            t = t[:, [0, 2, 1]]                           # inside out: wound back)
        return local, t

    def follow_modules(self, changed):
        """(0.573) The module coverings on walls that changed moved with them (their placement the wall's)."""
        out = []
        for g in set(changed):
            h = self.by_guid(g)
            for rel in (getattr(h, "HasCoverings", None) or ()) if h is not None else ():
                for c in rel.RelatedCoverings:
                    if self._params(c).get("Elemento") == "gv_modules":      # (0.582: its module elements with
                        self._move_keeping_children(c, self._placement_si(h))    # it)
                        out.append(c.GlobalId)
        return out

    def follow_tiled(self, changed):
        """(0.564) After elements changed: the Revestimentos laid on their faces laid again on those faces as they
        are now (a wall longer, a window put in, a slab moved); a host gone takes them. Returns those changed."""
        changed = set(changed)
        if not changed:
            return []
        out, found_on = [], []
        for g in changed:                                 # (through the hosts' own ties: no look through the model)
            h = self.by_guid(g)
            for rel in (getattr(h, "HasCoverings", None) or ()) if h is not None else ():
                found_on += [c for c in rel.RelatedCoverings if c not in found_on]
        for e in found_on:
            p = self._params(e)
            if p.get("Elemento") == KIND and p.get("Origem") in changed and p.get("Cilindro") and \
                    self.kind_of(p["Origem"]) == "curved_wall":       # (0.572) a curved wall's: its face again
                cyl = json.loads(p["Cilindro"])
                _fr, face, rf, turn = self.curved_face(p["Origem"], int(cyl.get("side", 1)))
                centre, _r, start, _s, _h, _t = self.curved_wall_params(p["Origem"])
                cyl.update(radius=rf, start=start, turn=turn)
                m = np.eye(4)
                m[:3, 3] = centre
                self._set_params(e, {"Cilindro": json.dumps(cyl)})
                try:
                    self.set_tiled_covering(e.GlobalId, face=face, frame=m)
                except EditRefused:
                    continue
                out.append(e.GlobalId)
                continue
            if p.get("Elemento") != KIND or p.get("Origem") not in changed or not p.get("FacePonto"):
                continue
            host = self.by_guid(p["Origem"])
            m = self._placement_si(host)
            point = (m @ np.append([float(v) for v in p["FacePonto"].split(",")], 1.0))[:3]
            normal = m[:3, :3] @ np.array([float(v) for v in p["FaceNormal"].split(",")])
            found = self.tiled_on(host.GlobalId, point, normal, reach=1e9)
            if found is None:
                continue
            outline, holes = found[0], found[1]
            if p.get("Recorte"):                          # (0.567) a room's stretch of the face only
                from ..core import face_region
                qa, qb, height, *more = p["Recorte"].split(";")
                a, b = ((m @ np.append([float(v) for v in q.split(",")], 1.0))[:3] for q in (qa, qb))
                ends = []
                for q in (more[0].split("|") if more and more[0] else ()):     # (0.687: its corners' joints)
                    end, depth, c0, c1 = q.split(":")
                    ends.append((end, float(depth), float(c0), float(c1)))
                parts = face_region.clip_to_stretch(outline, holes, a, b, float(height), ends)
                if not parts:
                    continue
                outline, holes = max(parts, key=lambda q: Polygon(tl.to_plane(q[0], tl.face_frame(q[0]))).area)
            frame, face = face_frame_and_shape(outline, holes)
            try:
                self.set_tiled_covering(e.GlobalId, frame=frame, face=face)
            except EditRefused:
                continue
            out.append(e.GlobalId)
        return out

    def tiled_params(self, guid):
        """{finish, layout, material, thickness, bed, bed_material, grout, recess, source} of a Revestimento."""
        e, _ = self._require(guid, KIND)
        self.load_custom_finishes()
        p = self._params(e)
        try:
            layout = json.loads(p.get("Paginacao") or "{}")
        except ValueError:
            layout = {}
        fin = cf.finish(p.get("Acabamento"))
        try:
            under = [(str(m), float(t)) for m, t in json.loads(p.get("Camadas") or "[]")]
        except (ValueError, TypeError):
            under = []
        swap = self.swapped                               # (0.696) a material replaced in this project: the new one
        return {"finish": p.get("Acabamento") or fin.key, "layout": tl.layout(layout),
                "under": [(swap(m), t) for m, t in under],
                "material": swap(p.get("Material") or fin.material),
                "thickness": float(p.get("Espessura") if p.get("Espessura") is not None else fin.thickness),
                "bed": float(p.get("Cama") if p.get("Cama") is not None else fin.bed),
                "bed_material": swap(p.get("MaterialCama") or fin.bed_material),
                "grout": swap(p.get("Junta") if p.get("Junta") is not None else fin.grout),
                "recess": float(p.get("Recuo") if p.get("Recuo") is not None else fin.recess),
                "source": p.get("Origem") or ""}

    def tiled_face(self, guid):
        """(frame (4, 4), face shapely in it) of a Revestimento."""
        e, _ = self._require(guid, KIND)
        p = self._params(e)
        face = Polygon(_pts(p.get("Contorno")), [_pts(h) for h in (p.get("Furos") or "").split("|") if h]).buffer(0)
        e0, e1 = self.tiled_extend(guid)
        if (e0 or e1) and not face.is_empty:              # (0.568) prolonged at its start / end (over a corner)
            from shapely.geometry import box as _box
            c = np.asarray(face.exterior.coords)
            u0, u1 = c[:, 0].min(), c[:, 0].max()
            for e_, u, side in ((e0, u0, -1), (e1, u1, 1)):
                if e_ > 1e-6:
                    at = c[np.abs(c[:, 0] - u) < 1e-3]
                    if len(at):
                        lo, hi = at[:, 1].min(), at[:, 1].max()
                        face = face.union(_box(min(u, u + side * e_), lo, max(u, u + side * e_), hi)).buffer(0)
        return self._placement_si(e), face

    def tiled_extend(self, guid):
        """(0.568) How far a Revestimento goes on past its face at its start and its end (m)."""
        p = self._params(self.by_guid(guid))
        try:
            a, b = (float(v) for v in (p.get("Prolongar") or "0;0").split(";"))
        except ValueError:
            a = b = 0.0
        auto = (p.get("ProlongarAuto") or ";").split(";")      # (the corner's neighbour: as thick as it is now)
        out = [a, b]
        for k, g in enumerate(auto[:2]):
            other = self.by_guid(g) if g else None
            if other is not None and self._params(other).get("Elemento") == KIND:
                q = self._params(other)
                fin = cf.finish(q.get("Acabamento"))
                from ..core import covering_subframe as csub
                out[k] = float(q.get("Cama") if q.get("Cama") is not None else fin.bed) + \
                    float(q.get("Espessura") if q.get("Espessura") is not None else fin.thickness) + \
                    csub.depth(self.tiled_subframe(g))                  # (0.571: its subframe too)
        return tuple(out)

    def set_tiled_extend(self, guid, start=None, end=None, lang="pt"):
        """(0.568) Its start / end prolonged (0–1 m); its body made again."""
        e, _ = self._require(guid, KIND)
        a, b = self.tiled_extend(guid)
        a = a if start is None else float(start)
        b = b if end is None else float(end)
        if not (0.0 <= a <= 1.0 and 0.0 <= b <= 1.0):
            raise EditRefused("tiling_thickness")
        self._set_params(e, {"Prolongar": "{:.4f};{:.4f}".format(a, b)})
        self._tiled_body(e, lang)

    def close_corners(self, guids, lang="pt"):
        """(0.568) Where two of these Revestimentos meet at an outside corner (a building's edge), the first goes on
        past the corner as far as the other is thick — over its end, as a fitter laps them. Those changed."""
        info = []
        for g in guids:
            e = self.by_guid(g)
            if e is None:
                continue
            m, face = self.tiled_face(g)
            if face.is_empty:
                continue
            p = self.tiled_params(g)
            x0, y0, x1, y1 = face.bounds
            info.append((g, m, (x0, x1, (y0 + y1) / 2.0), p["bed"] + p["thickness"]))
        out = []
        for i, (g, m, (u0, u1, vm), _t) in enumerate(info):
            ext, who = [0.0, 0.0], ["", ""]
            for k, (u, side) in enumerate(((u0, -1.0), (u1, 1.0))):
                end = m[:3, 3] + m[:3, 0] * u + m[:3, 1] * vm
                way = m[:3, 0] * side
                for j, (g2, m2, _b, t2) in enumerate(info):
                    if j <= i:
                        continue
                    n2 = m2[:3, 2]
                    if abs(float(n2 @ (end - m2[:3, 3]))) < 0.03 and float(way @ n2) > 0.99 and t2 > ext[k]:
                        ext[k], who[k] = t2, g2
            if ext[0] or ext[1]:
                self._set_params(self.by_guid(g), {"ProlongarAuto": ";".join(who)})
                self.set_tiled_extend(g, ext[0] or None, ext[1] or None, lang)
                out.append(g)
        return out

    def _relap(self, guid, lang="pt"):
        """(0.569) The Revestimentos lapped over this one's end (at a corner) made again — it got thicker or
        thinner."""
        for e in self.file.by_type("IfcCovering"):
            if guid in (self._params(e).get("ProlongarAuto") or "").split(";") and e.GlobalId != guid:
                self._tiled_body(e, lang)

    def tiled_layout(self, guid):
        """core/tiling's Result of a Revestimento's pieces as they are."""
        return self.tiled_pieces(guid)[0]

    def tiled_cylinder(self, guid):
        """(0.572) The cylinder a curved Revestimento is bent on {radius, start, turn, out, pieces} — None: flat."""
        p = self._params(self.by_guid(guid))
        try:
            return json.loads(p["Cilindro"]) if p.get("Cilindro") else None
        except ValueError:
            return None

    def add_tiled_curved(self, wall, side, finish, name, layout=None, lang="pt", **changes):
        """(0.572) A Revestimento on a curved wall's face (`side` +1 its inside, −1 its outside): laid on the face
        unrolled (along the arc × up, its doors and windows left out) and bent round it; it follows the wall."""
        self.load_custom_finishes()
        if finish not in cf.FINISHES:
            raise EditRefused("tiling_finish")
        _frame, face, rf, turn = self.curved_face(wall, side)
        centre, _r, start, _sweep, _h, _t = self.curved_wall_params(wall)
        f = self.file
        e = api.root.create_entity(f, ifc_class="IfcCovering", name=name, predefined_type="CLADDING")
        m = np.eye(4)
        m[:3, 3] = centre
        self._place(e, m)
        host = self.by_guid(wall)
        api.spatial.assign_container(f, products=[e], relating_structure=ifcopenshell.util.element.get_container(host)
                                     or self.storey())
        self._mark(e, KIND)
        cyl = {"radius": rf, "start": start, "turn": turn, "out": -1.0 if side > 0 else 1.0, "pieces": "curvas",
               "side": side}
        d = cf.FINISHES[finish].layout()
        d.update(layout or {})
        self._set_params(e, {"Acabamento": finish, "Origem": wall, "Cilindro": json.dumps(cyl)})
        self._cover(e, host)
        self.set_tiled_covering(e.GlobalId, layout=d, face=face, lang=lang, **changes)
        return e

    def set_tiled_bent(self, guid, pieces, lang="pt"):
        """(0.572) A curved Revestimento's pieces bent with it («curvas») or each flat on the curve («planas»)."""
        e, _ = self._require(guid, KIND)
        cyl = self.tiled_cylinder(guid)
        if cyl is None or pieces not in ("curvas", "planas"):
            raise EditRefused("tiling_curved")
        cyl["pieces"] = pieces
        self._set_params(e, {"Cilindro": json.dumps(cyl)})
        self._tiled_body(e, lang)

    def tiled_subframe(self, guid):
        """(0.571) A Revestimento's subframe {system, …} (core/covering_subframe; «nenhuma»: bonded to the face)."""
        from ..core import covering_subframe as csub
        p = self._params(self.by_guid(guid))
        try:
            return csub.check(json.loads(p.get("Subestrutura") or "{}"))
        except ValueError:
            return {"system": "nenhuma"}

    def set_tiled_subframe(self, guid, sub, lang="pt"):
        """(0.571) Its subframe (a system and its measures; a key alone changes only that measure); its body made
        again."""
        from ..core import covering_subframe as csub
        e, _ = self._require(guid, KIND)
        now = self.tiled_subframe(guid)
        if sub.get("system") and sub["system"] != now["system"]:
            now = {"system": sub["system"]}
        now.update({k: v for k, v in sub.items() if k != "system"})
        try:
            now = csub.check(now)
        except ValueError as exc:
            raise EditRefused(str(exc)) from None
        self._set_params(e, {"Subestrutura": json.dumps(now)})
        self._tiled_body(e, lang)
        self._relap(guid, lang)

    def tiled_extras(self, guid):
        """(0.566) {zones, mix, picks} of a Revestimento: its bands and border, its mix of materials, the pieces
        given their own one by one."""
        e, _ = self._require(guid, KIND)
        p = self._params(e)

        def read(key, empty):
            try:
                return json.loads(p.get(key) or "") if p.get(key) else empty
            except ValueError:
                return empty

        return {"zones": read("Zonas", []), "mix": read("Mistura", {}), "picks": read("Escolhas", [])}

    def tiled_pieces(self, guid):
        """(Result, [material per piece]) of a Revestimento — its zones, mix and picked pieces with it (0.566)."""
        _m, face = self.tiled_face(guid)
        x = self.tiled_extras(guid)
        return tl.lay_all(orient(face, 1.0), self.tiled_params(guid)["layout"], x["zones"], x["mix"],
                          [tuple(q) for q in x["picks"]])

    def set_tiled_extras(self, guid, zones=None, mix=None, picks=None, lang="pt"):
        """(0.566) A Revestimento's bands and border, its mix, its pieces picked one by one — each given (a list or
        {} empty: none) replaces what it had; its body made again."""
        from . import catalog
        e, _ = self._require(guid, KIND)
        changes = {}
        if zones is not None:
            try:
                zones = tl.check_zones(zones)
            except tl.LayoutError as exc:
                raise EditRefused(exc.code) from None
            for z in zones:
                if z.get("material") and z["material"] not in catalog.MATERIALS:
                    raise EditRefused("tiling_material")
            changes["Zonas"] = json.dumps(zones) if zones else ""
        if mix is not None:
            mats = [m for m in (mix or {}).get("materials", []) if m]
            if any(m not in catalog.MATERIALS for m in mats):
                raise EditRefused("tiling_material")
            changes["Mistura"] = json.dumps({"materials": mats, "seed": int((mix or {}).get("seed", 1))}) \
                if mats else ""
        if picks is not None:
            if any(len(q) != 3 or q[2] not in catalog.MATERIALS for q in picks):
                raise EditRefused("tiling_material")
            changes["Escolhas"] = json.dumps([[float(q[0]), float(q[1]), q[2]] for q in picks]) if picks else ""
        self._set_params(e, changes)
        self._tiled_body(e, lang)

    def add_tiled_covering(self, frame, face, finish, name, layout=None, source="", lang="pt", storey=None,
                           **changes):
        """A Revestimento on a flat face: `frame` (4, 4) its plane (x, y in it, z out of it, its origin on it),
        `face` (shapely, the frame's x, y) the part covered; `finish` a core/covering_finishes key — its layout
        (`layout` over it) and anything of it changed by `changes` (as set_tiled_covering's). Returns it."""
        self.load_custom_finishes()
        if finish not in cf.FINISHES:
            raise EditRefused("tiling_finish")
        fin = cf.FINISHES[finish]
        frame = np.array(frame, dtype=float)
        f = self.file
        e = api.root.create_entity(f, ifc_class="IfcCovering", name=name,
                                   predefined_type=predefined_for(frame[:3, 2]))
        self._place(e, frame)
        container = self.storey(storey) if storey is not None else self.storey_at(float(frame[2, 3]) + 0.01)
        api.spatial.assign_container(f, products=[e], relating_structure=container)
        self._mark(e, KIND)
        d = fin.layout()
        d.update(layout or {})
        self._set_params(e, {"Acabamento": finish, "Origem": str(source or "")})
        self.set_tiled_covering(e.GlobalId, layout=d, face=face, lang=lang, **changes)
        return e

    def set_tiled_covering(self, guid, layout=None, face=None, frame=None, finish=None, material=None,
                           thickness=None, bed=None, bed_material=None, grout=None, recess=None, lang="pt",
                           under=None):
        """A Revestimento changed: its layout (all of it, or the keys given), its face or plane, another finish
        (its piece, layout, bed and grout — the layout's origin kept), or any one of these; its body made again.
        (0.689) `under` [(material, thickness)…]: the layers laid under its bed, closest to the face first ([]: none)
        — Camadas."""
        e, _ = self._require(guid, KIND)
        p = self._params(e)
        old = json.loads(p.get("Paginacao") or "{}") if p.get("Paginacao") else {}
        changes = {}
        if finish is not None:
            if finish not in cf.FINISHES:
                raise EditRefused("tiling_finish")
            fin = cf.FINISHES[finish]
            keep = {k: old[k] for k in ("origin", "point", "align", "dx", "dy", "angle", "min_cut") if k in old}
            old = dict(fin.layout(), **keep)
            changes.update({"Acabamento": finish, "Material": fin.material, "Espessura": fin.thickness,
                            "Cama": fin.bed, "MaterialCama": fin.bed_material, "Junta": fin.grout,
                            "Recuo": fin.recess})
        if layout is not None:
            old.update(layout)
        try:
            d = tl.layout(old)
        except tl.LayoutError as exc:
            raise EditRefused(exc.code) from None
        changes["Paginacao"] = json.dumps({k: (list(v) if isinstance(v, tuple) else v) for k, v in d.items()},
                                          sort_keys=True)
        for key, value in (("Material", material), ("Espessura", thickness), ("Cama", bed),
                           ("MaterialCama", bed_material), ("Junta", grout), ("Recuo", recess)):
            if value is not None:
                changes[key] = value
        from . import catalog
        for key in ("Material", "MaterialCama"):
            if changes.get(key) is not None and changes[key] not in catalog.MATERIALS:
                raise EditRefused("tiling_material")
        if changes.get("Junta") and changes["Junta"] not in catalog.MATERIALS:
            raise EditRefused("tiling_material")
        for key in ("Espessura", "Cama", "Recuo"):
            if key in changes and not 0.0 <= float(changes[key]) <= 0.5:
                raise EditRefused("tiling_thickness")
        if under is not None:                             # (0.689) the layers under it
            layers = [(str(m), float(t)) for m, t in under]
            if any(m not in catalog.MATERIALS for m, _t in layers):
                raise EditRefused("tiling_material")
            if any(not 0.0 < t <= 0.1 for _m, t in layers):
                raise EditRefused("tiling_thickness")
            changes["Camadas"] = json.dumps([[m, round(t, 5)] for m, t in layers]) if layers else ""
        if frame is not None:
            self._place(e, np.array(frame, dtype=float))
        if face is not None:
            rings = [q for q in getattr(face, "geoms", [face]) if q.geom_type == "Polygon" and q.area > 1e-6]
            if not rings:
                raise EditRefused("tiling_empty")
            q = orient(max(rings, key=lambda r: r.area), 1.0)
            changes.update({"Contorno": _text(list(q.exterior.coords)[:-1]),
                            "Furos": "|".join(_text(list(h.coords)[:-1]) for h in q.interiors)})
        self._set_params(e, changes)
        self._tiled_body(e, lang)
        if any(k in changes for k in ("Espessura", "Cama", "Camadas")):  # (0.569) those lapped over its end follow it
            self._relap(guid, lang)

    def _tiled_body(self, e, lang="pt"):
        f, u = self.file, 1.0 / self.unit_scale
        p = self.tiled_params(e.GlobalId)
        _m, face = self.tiled_face(e.GlobalId)
        if face.is_empty or face.area < 1e-6:
            raise EditRefused("tiling_empty")
        try:
            result, mats = self.tiled_pieces(e.GlobalId)
        except tl.LayoutError as exc:
            raise EditRefused(exc.code) from None
        if len(result.pieces) > MAX_PIECES:
            raise EditRefused("tiling_too_many")
        bed, t, recess = p["bed"], max(p["thickness"], 0.001), min(p["recess"], p["thickness"])
        under = p.get("under") or []                      # (0.689) the layers under the bed
        items, styled = [], []
        from ..core import covering_subframe as csub     # (0.571) what holds it off the face, the pieces lifted
        try:
            lift, sub_items, _sq = csub.lay(face, self.tiled_subframe(e.GlobalId), result.pieces)
        except ValueError as exc:
            raise EditRefused(str(exc)) from None

        def item(verts, tris, key):
            if not len(tris):
                return
            it = f.createIfcTriangulatedFaceSet(
                f.createIfcCartesianPointList3D([tuple(float(c) * u for c in row) for row in verts]), None, True,
                [tuple(int(i) + 1 for i in row) for row in tris], None)
            items.append(it)
            styled.append((it, key))

        cyl = self.tiled_cylinder(e.GlobalId)            # (0.572) on a curved face: made unrolled, then bent

        def solid(polys, z0, z1, pieces=False):
            if cyl is None:
                return tl.prisms(polys, z0, z1)
            if pieces and cyl.get("pieces") == "planas":      # (each piece flat, touching the curve)
                vs, ts, k = [], [], 0
                for poly in polys:
                    v_, t_ = tl.prisms([poly], z0, z1)
                    xc = float(np.mean([q[0] for q in poly[0]]))
                    v_, t_ = tl.bend(v_, t_, cyl, flat_at=xc)
                    vs.append(v_)
                    ts.append(t_ + k)
                    k += len(v_)
                return (np.vstack(vs), np.vstack(ts)) if vs else (np.zeros((0, 3)), np.zeros((0, 3), np.int64))
            v_, t_ = tl.prisms(tl.sliced(polys, 0.08), z0, z1)
            return tl.bend(v_, t_, cyl)

        q = orient(face, 1.0)
        outline = (list(q.exterior.coords)[:-1], [list(h.coords)[:-1] for h in q.interiors])
        for key, depth in under:                         # (0.689) the layers under the bed, from the face out
            verts, tris = solid([outline], lift, lift + depth)
            item(verts, tris, key)
            lift += depth
        groups = {}                                      # (0.566: each material its own item — bands, mix, picks)
        for pc, m in zip(result.pieces, mats):
            groups.setdefault(self.swapped(m) or p["material"], []).append((pc.points, pc.holes))
        for key, polys in groups.items():
            verts, tris = solid(polys, lift + bed, lift + bed + t, pieces=True)
            item(verts, tris, key)
        if bed > 1e-6:                                   # (the bed under the pieces)
            verts, tris = solid([outline], lift, lift + bed)
            item(verts, tris, p["bed_material"])
        if p["grout"] and recess > 1e-6 and t - recess > 1e-6:   # (the grout in the joints only, back from the
            verts, tris = solid(tl.joints(result, face, p["layout"]), lift + bed,   # face — never behind a
                                lift + bed + t - recess)                            # piece, where it would
            item(verts, tris, p["grout"])                                           # show through)
        for polys, z0, z1, key in sub_items:             # (0.571) the subframe's parts
            if polys and z1 - z0 > 1e-6:
                verts, tris = solid(polys, z0, z1)
                item(verts, tris, key)
        if not items:
            raise EditRefused("tiling_empty")
        self._clear_representations(e)
        api.geometry.assign_representation(f, product=e, representation=f.createIfcShapeRepresentation(
            self.body, self.body.ContextIdentifier, "Tessellation", items))
        materials = {}
        for it, key in styled:
            if key not in materials:
                materials[key] = self._material(key, lang)
            f.createIfcStyledItem(it, [self._material_style(materials[key])], None)
        self._tiled_material(e, p, lang)
        total = lift + bed + t
        self._set_qto(e, "Qto_CoveringBaseQuantities", {"Width": total * u, "GrossArea": float(face.area),
                                                        "NetArea": float(sum(pc.area for pc in result.pieces))})
        s = result.summary(p["layout"]["min_cut"])
        own = ifcopenshell.util.element.get_psets(e).get("ArqSynth_Paginacao")
        pset = f.by_id(own["id"]) if own else api.pset.add_pset(f, product=e, name="ArqSynth_Paginacao")
        api.pset.edit_pset(f, pset=pset, properties={
            "Pecas": int(s["pieces"]), "PecasInteiras": int(s["whole"]), "PecasCortadas": int(s["cut"]),
            "CortesEstreitos": int(s["narrow"]),
            "CorteMaisEstreito": float(s["narrowest"]) if s["narrowest"] != float("inf") else 0.0,
            "Aparelho": p["layout"]["pattern"]})

    def _tiled_material(self, e, p, lang):
        """Its material: a layer set — the bed (if any), the piece — shared by those alike; its type: an
        IfcCoveringType of the finish's name."""
        f = self.file
        fin = cf.finish(p["finish"])
        layers = [tuple(q) for q in p.get("under") or ()] \
            + ([(p["bed_material"], p["bed"])] if p["bed"] > 1e-6 else []) + [(p["material"], p["thickness"])]
        mats = [(self._material(k, lang), t) for k, t in layers]
        name = " + ".join("{} {:.0f} mm".format(m.Name, t * 1000) for m, t in mats)
        wanted = next((s for s in f.by_type("IfcMaterialLayerSet") if s.LayerSetName == name), None)
        if wanted is None:
            wanted = api.material.add_material_set(f, name=name, set_type="IfcMaterialLayerSet")
            for m, t in mats:
                layer = api.material.add_layer(f, layer_set=wanted, material=m)
                layer.LayerThickness = float(t) / self.unit_scale
        if ifcopenshell.util.element.get_material(e, should_skip_usage=True) != wanted:
            api.material.unassign_material(f, products=[e])
            api.material.assign_material(f, products=[e], type="IfcMaterialLayerSet", material=wanted)
        tname = fin.name_pt if lang == "pt" else fin.name_en
        kind = predefined_for(self._placement_si(e)[:3, 2])   # (the occurrence's own goes when typed: the type's)
        ctype = next((ty for ty in f.by_type("IfcCoveringType") if ty.Name == tname
                      and ty.PredefinedType == kind), None)
        if ctype is None:
            ctype = api.root.create_entity(f, ifc_class="IfcCoveringType", name=tname, predefined_type=kind)
        if ifcopenshell.util.element.get_type(e) != ctype:
            api.type.assign_type(f, related_objects=[e], relating_type=ctype)
