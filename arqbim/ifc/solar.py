"""(0.735) Solar energy in the IFC, mixed into IfcModel: a photovoltaic panel and a hot water collector on a roof (IfcSolarDevice,
SOLARPANEL and SOLARCOLLECTOR) — a frame, its dark face, the rails or the legs that hold it —, the inverter (IfcTransformer, INVERTER) and
the battery (IfcElectricFlowStorageDevice, BATTERY) on a wall; those that make electricity in one IfcDistributionSystem
(POWERGENERATION).

ArqSynth_Parametros: Elemento "solar", Solar (its kind), Largura (along its row), Comprimento (up its slope), Altura, Inclinacao, Assente
("telhado": lying on a pitched roof, "pes": on legs on a flat one); Potencia (W) and Capacidade (kWh), as they were given."""

import math

import numpy as np

import ifcopenshell.api as api
import ifcopenshell.api.system  # noqa: F401

from ..core.mep import panels as pn
from .sanitary import fixture_frame

CLASSES = {pn.PANEL: ("IfcSolarDevice", "SOLARPANEL"), pn.COLLECTOR: ("IfcSolarDevice", "SOLARCOLLECTOR"),
           pn.INVERTER: ("IfcTransformer", "INVERTER"), pn.BATTERY: ("IfcElectricFlowStorageDevice", "BATTERY")}
DEEP = {pn.PANEL: 0.035, pn.COLLECTOR: 0.08}        # m: how thick they are
RIM = 0.018                                         # m of frame round the face
RAIL = 0.04                                         # m: a rail's, a leg's side
POWER, CAPACITY = "Potencia", "Capacidade"
SYSTEM = {"pt": "Energia solar", "en": "Solar energy"}


def tilted(at, turn, tilt):
    """The placement of a panel: the middle of its underside, x along its row, y up its slope, z out of its face."""
    a, s = math.radians(turn), math.radians(tilt)
    x = np.array((math.cos(a), math.sin(a), 0.0))
    y = np.array((-math.sin(a) * math.cos(s), math.cos(a) * math.cos(s), math.sin(s)))
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = x, y, np.cross(x, y), at
    return m


class SolarMixin:
    def add_solar(self, kind, at, turn, name, tilt=0.0, size=None, legs=False, storey=None, lang="pt", power=0.0, capacity=0.0):
        """A panel or a collector with the middle of its underside at `at` (3,), its row along `turn` degrees, its slope `tilt`; an
        inverter or a battery with the middle of its back at `at` (at its floor), as the electrical points. Returns it."""
        f = self.file
        cls, predefined = CLASSES[kind]
        element = api.root.create_entity(f, ifc_class=cls, name=name, predefined_type=predefined)
        wall = kind in pn.WALL
        if wall:
            w, d, h, middle = pn.WALL[kind]
            self._place(element, fixture_frame(np.asarray(at, float), turn))
            pieces = [((0.0, d / 2.0, middle - h / 2.0), (0.0, 0.0, 1.0), (w, d), h, "aco")]
            told = {"Largura": w, "Comprimento": d, "Altura": middle}
        else:
            w, d = (float(v) for v in size or pn.SIZES[kind])
            self._place(element, tilted(np.asarray(at, float), turn, tilt))
            pieces = self._panel_pieces(kind, w, d, tilt, legs)
            told = {"Largura": w, "Comprimento": d, "Inclinacao": float(tilt), "Assente": "pes" if legs else "telhado"}
        self._solar_body(element, pieces, lang)
        container = self.storey(storey) if storey is not None else self.storey_at(float(at[2]))
        api.spatial.assign_container(f, products=[element], relating_structure=container)
        self._mark(element, "solar")
        self._set_params(element, dict({"Solar": kind}, **told, **{k: float(v) for k, v in ((POWER, power), (CAPACITY, capacity)) if v}))
        return element

    @staticmethod
    def _panel_pieces(kind, w, d, tilt, legs):
        """[(the middle of its base, the way it is pulled, (its sides), how far, material)] in the panel's own axes."""
        deep, s = DEEP[kind], math.radians(tilt)
        out = [((0.0, 0.0, 0.0), (0.0, 0.0, 1.0), (w, d), deep, "aluminio"),
               ((0.0, 0.0, deep), (0.0, 0.0, 1.0), (w - 2 * RIM, d - 2 * RIM), 0.004, "celulas_solares")]
        if not legs:                                        # (two rails under it, along the row: the next panel's go on from them)
            return out + [((-w / 2.0, y, -RAIL / 2.0), (1.0, 0.0, 0.0), (RAIL, RAIL), w, "aluminio") for y in (-d / 4.0, d / 4.0)]
        down, back = np.array((0.0, -math.sin(s), -math.cos(s))), np.array((0.0, math.cos(s), -math.sin(s)))      # (the world's, on it)
        for x in (-w / 2.0 + 0.15, w / 2.0 - 0.15):
            foot = np.array((x, -d / 2.0 + 0.05, 0.0)) + down * (pn.LIFT + 0.05 * math.sin(s) - RAIL / 2.0)
            for y in (-d / 2.0 + 0.05, d / 2.0 - 0.05):
                out.append(((x, y, 0.0), tuple(down), (RAIL, RAIL), pn.LIFT + (y + d / 2.0) * math.sin(s), "aluminio"))
            out.append((tuple(foot), tuple(back), (RAIL, RAIL), (d - 0.10) * math.cos(s), "aluminio"))
        return out

    def _solar_body(self, element, pieces, lang):
        f, u, items, used = self.file, 1.0 / self.unit_scale, [], []
        for at, way, (a, b), long, material in pieces:
            way = np.asarray(way, float)
            across = np.array((1.0, 0.0, 0.0)) if abs(way[0]) < 0.9 else np.array((0.0, 1.0, 0.0))
            profile = f.createIfcRectangleProfileDef("AREA", None, f.createIfcAxis2Placement2D(f.createIfcCartesianPoint((0.0, 0.0)), None),
                                                     float(a * u), float(b * u))
            items.append((f.createIfcExtrudedAreaSolid(profile, f.createIfcAxis2Placement3D(
                f.createIfcCartesianPoint(tuple(float(v * u) for v in at)), f.createIfcDirection(tuple(map(float, way))),
                f.createIfcDirection(tuple(map(float, across)))), f.createIfcDirection((0.0, 0.0, 1.0)), float(long * u)), material))
            if material not in used:
                used.append(material)
        api.geometry.assign_representation(f, product=element, representation=f.createIfcShapeRepresentation(
            self.body, self.body.ContextIdentifier, "SweptSolid", [i for i, _m in items]))
        materials = {key: self._material(key, lang) for key in used}
        for item, key in items:
            f.createIfcStyledItem(item, [self._material_style(materials[key])], None)
        self._loose_material(element, [materials[k] for k in used], lang)

    def solar_params(self, guid):
        """{kind, at (3,), turn, tilt, size, legs, power (W or None), capacity (kWh or None)} of one made by this program — or of another's,
        as far as its class says —, or None."""
        e = self.by_guid(guid)
        if e is None:
            return None
        p, cls = self._params(e), e.is_a()
        kind = p.get("Solar") or next((k for k, (c, pre) in CLASSES.items() if c == cls and getattr(e, "PredefinedType", None) == pre), None)
        if kind not in CLASSES:
            return None
        m = self._placement_si(e)
        w, d = pn.WALL[kind][:2] if kind in pn.WALL else pn.SIZES[kind]

        def number(key, default=None):
            try:
                return float(p.get(key)) or default
            except (TypeError, ValueError):
                return default
        turn = math.degrees(math.atan2(m[1, 0], m[0, 0]))
        return {"kind": kind, "at": m[:3, 3].copy(), "turn": turn, "tilt": math.degrees(math.acos(max(-1.0, min(1.0, float(m[2, 2]))))),
                "azimuth": math.degrees(math.atan2(m[0, 2], m[1, 2])) % 360.0 if abs(float(m[2, 2])) < 0.9999 else 180.0,
                "size": (number("Largura", w), number("Comprimento", d)), "legs": p.get("Assente") == "pes",
                "power": number(POWER), "capacity": number(CAPACITY), "made": bool(p.get("Solar"))}

    def set_solar_system(self, guids, lang="pt"):
        """What makes electricity from the sun, in one system; none of it left: the system goes too."""
        f = self.file
        system = next((s for s in f.by_type("IfcDistributionSystem", include_subtypes=False)
                       if s.PredefinedType == "POWERGENERATION" and self._params(s).get("Solar")), None)
        wanted = {g for g in guids if self.by_guid(g) is not None}
        if not wanted:
            if system is not None:
                api.system.remove_system(f, system=system)
            return
        if system is None:
            system = api.system.add_system(f, ifc_class="IfcDistributionSystem")
            system.PredefinedType, system.Name = "POWERGENERATION", SYSTEM.get(lang, SYSTEM["pt"])
            self._set_params(system, {"Solar": "1"})
        inside = {o.GlobalId: o for rel in getattr(system, "IsGroupedBy", None) or () for o in rel.RelatedObjects}
        out, new = [o for g, o in inside.items() if g not in wanted], [self.by_guid(g) for g in sorted(wanted) if g not in inside]
        if out:
            api.system.unassign_system(f, products=out, system=system)
        if new:
            api.system.assign_system(f, products=new, system=system)
