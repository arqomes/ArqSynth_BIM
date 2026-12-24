"""Each element's IFC data (0.266), as the owner asked: «ao desenhar, cada elemento devia trazer uma categoria de
dados de IFC e parâmetros correspondentes». The standard property set of its class — IFC4's Pset_…Common (or, for
the distribution elements and furniture, Pset_…TypeCommon), from the buildingSMART templates IfcOpenShell carries:
no name is made up — every property of it, set or not, for the Properties to show and fill in place. What the
program knows is written by itself when an element is made or changed (its type's name as its Reference…); what
the user wrote by hand is never overwritten (the program's parameter DadosManuais: "Pset_…Common.Property;…"); a
value cleared by hand gives the automatic one back.

Mixed into IfcModel. The templates of IFC4 ADD2 give the LoadBearing of Pset_RoofCommon, Pset_StairCommon and
Pset_RampCommon with its fields one place on — its definition ("Indicates whether the object is intended to carry
loads…") as its name, its measure (IfcBoolean) as its kind: read as LoadBearing, a single boolean, as IFC4 has it
everywhere else."""

import ifcopenshell
import ifcopenshell.api
import ifcopenshell.util.element
import ifcopenshell.util.pset
import numpy as np

from ..core import acoustics
from .edit import PARAM_PSET, _MISSING, _own_param

api = ifcopenshell.api
# (0.620) those whose sound insulation the program estimates — by their mass; (0.622) a window by its glazing
SOUND_CLASSES = ("IfcWall", "IfcSlab", "IfcWindow")
MANUAL = "DadosManuais"
SHOWN_ELSEWHERE = {"Status"}        # (the phase: its own editor in the Properties)
WALL_LIKE = ("wall", "curved_wall", "curtain_wall")
SIDE_GAP = 0.05                     # m beyond a wall's face: which side is in a room (0.267)
SIDE_BY_HAND = "LadoManual"         # (0.297) a window turned to the other side by hand: not turned by the program
# (0.272) the surface resistances Rsi, Rse (m²·K/W) of EN ISO 6946 (its table 7: the conventional values) by the way
# the heat flows: across a wall, up through a roof, down through a floor
SURFACE = {"horizontal": (0.13, 0.04), "up": (0.10, 0.04), "down": (0.17, 0.04)}
FLOW = (("IfcWall", "horizontal"), ("IfcRoof", "up"), ("IfcSlab", "down"))
_LOAD_BEARING_TEXT = "Indicates whether the object is intended to carry loads"
_COMMON, _TEMPLATES = {}, {}


def common_pset(ifc_class):
    """The standard property set of an IFC class — Pset_<Class>Common, else Pset_<Class>TypeCommon — from IFC4's
    templates; a subclass without one of its own: its parent's (IfcWallStandardCase: the wall's). None if none."""
    if ifc_class not in _COMMON:
        templates = ifcopenshell.util.pset.get_template("IFC4")
        found = None
        try:
            decl = ifcopenshell.ifcopenshell_wrapper.schema_by_name("IFC4").declaration_by_name(ifc_class)
        except (RuntimeError, ValueError):
            decl = None
        while decl is not None and found is None:
            names = templates.get_applicable_names(decl.name(), pset_only=True)
            stem = decl.name()[3:]
            found = next((n for n in ("Pset_%sCommon" % stem, "Pset_%sTypeCommon" % stem) if n in names), None)
            decl = decl.supertype()
        _COMMON[ifc_class] = found
    return _COMMON[ifc_class]


def property_kind(prop):
    """(kind, choices) of a property template as the Properties edit it — kind "bool" | "text" | "integer" |
    "number" | "length" (metres here, the project's unit in the IFC) | "choice" (choices: the enumeration's) — or
    None (bounded values, lists, tables: not edited here)."""
    measure, kind = prop.PrimaryMeasureType or "", prop.TemplateType or ""
    if kind.startswith("Ifc"):                     # (IFC4 ADD2's LoadBearing of roofs…: its fields one place on)
        measure, kind = kind, "P_SINGLEVALUE"
    if kind == "P_ENUMERATEDVALUE" and prop.Enumerators:
        return "choice", tuple(v.wrappedValue for v in prop.Enumerators.EnumerationValues)
    if kind != "P_SINGLEVALUE":
        return None
    if measure in ("IfcBoolean", "IfcLogical"):
        return "bool", None
    if measure in ("IfcLabel", "IfcText", "IfcIdentifier"):
        return "text", None
    if measure in ("IfcInteger", "IfcCountMeasure"):
        return "integer", None
    if measure in ("IfcLengthMeasure", "IfcPositiveLengthMeasure"):
        return "length", None
    return "number", None


def property_name(prop):
    """A template's property name — IFC4 ADD2's LoadBearing named by its definition read as LoadBearing; None
    for any other name that is not one (with spaces)."""
    if " " not in prop.Name:
        return prop.Name
    return "LoadBearing" if prop.Name.startswith(_LOAD_BEARING_TEXT) else None


def template(pset_name):
    """[(property, kind, choices)] of a standard property set, in the templates' order (what can be edited)."""
    if pset_name not in _TEMPLATES:
        found = ifcopenshell.util.pset.get_template("IFC4").get_by_name(pset_name)
        out = []
        for prop in (found.HasPropertyTemplates or ()) if found is not None else ():
            name = property_name(prop) if prop.is_a("IfcSimplePropertyTemplate") else None
            kind = property_kind(prop) if name else None
            if kind is not None and all(name != n for n, _k, _c in out):
                out.append((name, kind[0], kind[1]))
        _TEMPLATES[pset_name] = out
    return _TEMPLATES[pset_name]


def _value(prop):
    """A property's value as read: a single value's, an enumeration's first, else None."""
    if prop.is_a("IfcPropertySingleValue"):
        return prop.NominalValue.wrappedValue if prop.NominalValue is not None else None
    if prop.is_a("IfcPropertyEnumeratedValue"):
        values = prop.EnumerationValues or ()
        return values[0].wrappedValue if values else None
    return None


def own_pset(element, pset_name):
    """The element's own property set of that name (not its type's) — (0.271) a type's: in its HasPropertySets —
    or None."""
    if element.is_a("IfcTypeObject"):
        return next((p for p in element.HasPropertySets or () if p.is_a("IfcPropertySet") and p.Name == pset_name),
                    None)
    for rel in getattr(element, "IsDefinedBy", None) or ():
        if rel.is_a("IfcRelDefinesByProperties") and rel.RelatingPropertyDefinition.is_a("IfcPropertySet") and \
                rel.RelatingPropertyDefinition.Name == pset_name:
            return rel.RelatingPropertyDefinition
    return None


def own_values(element, pset_name):
    """{property: value} of the element's own property set of that name (not its type's)."""
    pset = own_pset(element, pset_name)
    return {p.Name: _value(p) for p in pset.HasProperties or ()} if pset is not None else {}


def _conductivity(material):
    """A material's thermal conductivity λ (W/(m·K), Pset_MaterialThermal), or None. (0.608) Without one in the file,
    the library's for a material of that name (one made before the catalogue had it)."""
    if material is None:
        return None
    value = ifcopenshell.util.element.get_psets(material).get("Pset_MaterialThermal", {}).get("ThermalConductivity")
    if isinstance(value, (int, float)) and value > 0:
        return float(value)
    from .catalog import material_by_name
    spec = material_by_name(getattr(material, "Name", None))
    return float(spec.conductivity) if spec is not None and spec.conductivity else None


def _density(material):
    """(0.620) A material's density (kg/m³, Pset_MaterialCommon.MassDensity), or None — without one in the file, the
    library's for a material of that name (as its λ: _conductivity)."""
    if material is None:
        return None
    value = ifcopenshell.util.element.get_psets(material).get("Pset_MaterialCommon", {}).get("MassDensity")
    if isinstance(value, (int, float)) and value > 0:
        return float(value)
    from .catalog import material_by_name
    spec = material_by_name(getattr(material, "Name", None))
    return float(spec.density) if spec is not None and spec.density else None


def _occurrence_class(type_class):
    """IfcWallType -> IfcWall (a type's elements' class, whose standard set it shares)."""
    return type_class[:-4] if type_class.endswith("Type") else type_class


def _type_of(element):
    for rel in getattr(element, "IsTypedBy", None) or ():
        return rel.RelatingType
    return None


class IfcDataMixin:
    def manual_data(self, element):
        """The standard properties written by hand on an element: {"Pset_…Common.Property"}."""
        value = _own_param(element, MANUAL)
        return set(value.split(";")) - {""} if isinstance(value, str) else set()

    def mark_manual(self, guid, pset_name, prop, on=True):
        """A property written by hand (on), or given back to the program (off)."""
        e = self.by_guid(guid)
        marks = self.manual_data(e)
        key = "{}.{}".format(pset_name, prop)
        if (key in marks) == bool(on):
            return
        marks = (marks | {key}) if on else (marks - {key})
        self.set_property(guid, PARAM_PSET, MANUAL, ";".join(sorted(marks)) if marks else None)

    def derived_data(self, element):
        """What the program knows of an element's standard set: {property: value} — its type's name as its
        Reference (as a professional BIM program writes it)."""
        out = {}
        type_ = _type_of(element)
        if type_ is not None and type_.Name:
            out["Reference"] = type_.Name
        if element.is_a("IfcDoor") or element.is_a("IfcWindow"):     # (0.267) outside if its wall is
            host = self.host_wall(element.GlobalId)
            wall = self.by_guid(host) if host else None
            name = common_pset(wall.is_a()) if wall is not None else None
            outside = own_values(wall, name).get("IsExternal") if name else None
            if isinstance(outside, bool):
                out["IsExternal"] = outside
        if any(element.is_a(cls) for cls, _flow in FLOW):                # (0.272) U by its layers, if it can be
            out["ThermalTransmittance"] = self.thermal_transmittance(element)
        elif element.is_a("IfcWindow"):                                   # (0.613) a window's Uw, estimated
            out["ThermalTransmittance"] = self.window_u(element)
        if any(element.is_a(cls) for cls in SOUND_CLASSES):               # (0.620) its Rw, estimated by its mass
            name = common_pset(element.is_a())
            own = own_values(element, name).get("AcousticRating") if name else None
            if own is None or acoustics.is_estimate(own):                 # (what was written by hand: kept)
                found = self.sound_reduction(element, own=False)
                # its type's own value holds for it: the element's estimate taken away
                out["AcousticRating"] = acoustics.label(found[0]) if found is not None and found[1] != "type" \
                    else None
        return out

    def surface_mass(self, element):
        """(0.620) The mass per square metre (kg/m²) of a wall, slab or roof of layers — Σ thickness × density —, or
        None (not of layers, or a layer's material without a density)."""
        material = ifcopenshell.util.element.get_material(element, should_skip_usage=True)
        if material is None or not material.is_a("IfcMaterialLayerSet") or not material.MaterialLayers:
            return None
        mass = 0.0
        for layer in material.MaterialLayers:
            density = _density(layer.Material)
            if not density or not layer.LayerThickness:
                return None
            mass += float(layer.LayerThickness) * self.unit_scale * density
        return mass

    def sound_reduction(self, element, own=True):
        """(0.620) The weighted sound reduction index Rw (dB) of a wall or slab and where it comes from: (Rw, how) —
        how "manual" (its own AcousticRating, written by hand: the number in it), "type" (its type's), "catalog" (the
        catalogue's tested value for a light wall of that type) or "mass" (estimated by its mass per square metre:
        core/acoustics.mass_law) — or None when not known. own False: not what is written on the element itself."""
        name = common_pset(element.is_a())
        if name is not None:
            mine = own_values(element, name).get("AcousticRating") if own else None
            by_hand = mine is not None and (not acoustics.is_estimate(mine)
                                            or name + ".AcousticRating" in self.manual_data(element))
            if by_hand and acoustics.read(mine) is not None:
                return acoustics.read(mine), "manual"
            type_ = _type_of(element)
            typed = own_values(type_, name).get("AcousticRating") if type_ is not None else None
            if acoustics.read(typed) is not None:
                return acoustics.read(typed), "type"
        if element.is_a("IfcWindow") or element.is_a("IfcDoor"):          # (0.622) by its glazing ("glass"), a door
            return self._opening_sound(element)                           # not glazed a usual value ("door")
        material = ifcopenshell.util.element.get_material(element, should_skip_usage=True)
        if material is not None and material.is_a("IfcMaterialLayerSet"):
            from .catalog import tested_rw
            type_ = _type_of(element)
            tested = tested_rw(type_.Name if type_ is not None else None,
                               [float(layer.LayerThickness or 0.0) * self.unit_scale
                                for layer in material.MaterialLayers])
            if tested is not None:
                return float(tested), "catalog"
        rw = acoustics.mass_law(self.surface_mass(element))
        if rw is not None and self._absorbent_cavity(material):            # (0.621) two heavy leaves, wool between
            rw += acoustics.CAVITY_BONUS
        return (float(int(round(rw))), "mass") if rw is not None else None

    def _opening_sound(self, element):
        """(0.622) A window's or door's Rw estimated: (Rw, "glass") by its glazing's thickness when it is mostly glass
        (core/acoustics.window_rw), (Rw, "door") for a door that is not; None for a window of another program."""
        from ..core import joinery
        try:
            design = self.opening_design(element)
        except Exception:                                   # noqa: BLE001 (a window from another program)
            design = None
        if design is None:
            return (acoustics.DOOR_RW, "door") if element.is_a("IfcDoor") else None
        s = self.unit_scale
        width, height = float(element.OverallWidth or 0.0) * s, float(element.OverallHeight or 0.0) * s
        try:
            glazed = joinery.glazing_fraction(design, width, height) if width > 0 and height > 0 else 0.0
        except Exception:                                   # noqa: BLE001
            glazed = 0.0
        if element.is_a("IfcDoor") and glazed < 0.3:
            return acoustics.DOOR_RW, "door"
        rw = acoustics.window_rw(getattr(design, "glass", None))
        return (rw, "glass") if rw is not None else None

    def _absorbent_cavity(self, material):
        """(0.621) Is this a double wall with a sound-absorbing cavity: a layer of mineral wool (core/acoustics
        .absorbent) at least CAVITY thick with a heavy leaf (LEAF kg/m² or more) on each side?"""
        layers = list(material.MaterialLayers or ()) if material is not None and \
            material.is_a("IfcMaterialLayerSet") else []
        s = self.unit_scale
        masses = [float(layer.LayerThickness or 0.0) * s * (_density(layer.Material) or 0.0) for layer in layers]
        for k, layer in enumerate(layers):
            if float(layer.LayerThickness or 0.0) * s >= acoustics.CAVITY - 1e-9 and \
                    acoustics.absorbent(getattr(layer.Material, "Name", None)) and \
                    sum(masses[:k]) >= acoustics.LEAF and sum(masses[k + 1:]) >= acoustics.LEAF:
                return True
        return False

    def window_u(self, element):
        """(0.613) A window's Uw (W/(m²·K)) estimated from its design (core/window_thermal.py), or None."""
        from ..core import window_thermal
        from .catalog import MATERIALS
        try:
            design = self.opening_design(element)
        except Exception:                                   # noqa: BLE001 (a window from another program)
            return None
        if design is None:
            return None
        s = self.unit_scale
        width, height = float(element.OverallWidth or 0.0) * s, float(element.OverallHeight or 0.0) * s
        frame = MATERIALS.get(design.frame_material)
        found = window_thermal.uw(design, width, height, frame.category if frame is not None else None)
        return found[0] if found is not None else None

    def window_solar(self, element):
        """(0.639) A window's (or glazed door's) solar factor in summer (core/solar.py): {"g": its glass's, "g_how":
        "manual" (the maker's, written in its Pset_DoorWindowGlazingType.SolarHeatGainTransmittance) | "glass" (by how
        thick its glazing is), "protection": "" | a key of solar.PROTECTIONS, "tone", "where": "chosen" (said in its
        Properties) | "design" (its type's estore or portadas) | "", "gt": with the protection shut} — or None (no
        design: another program's)."""
        from ..core import solar
        from .catalog import MATERIALS
        try:
            design = self.opening_design(element)
        except Exception:                                   # noqa: BLE001 (a window from another program)
            return None
        if design is None:
            return None
        written = own_values(element, "Pset_DoorWindowGlazingType").get("SolarHeatGainTransmittance")
        manual = isinstance(written, (int, float)) and 0.0 < float(written) <= 1.0
        g = float(written) if manual else solar.glass_g(design.glass)
        params = self._params(element)
        chosen, tone = params.get("ProtecaoSolar") or "", params.get("ProtecaoCor") or ""
        if chosen == "none":
            protection, where = "", "chosen"
        elif chosen in solar.PROTECTIONS:
            protection, where = chosen, "chosen"
        else:                                               # (by its design: what is drawn on it)
            protection = "roller" if design.shutter > 0 else "louvres" if design.louvres else ""
            where = "design" if protection else ""
            if protection and tone not in solar.TONES:
                made = MATERIALS.get(design.shutter_material if protection == "roller" else design.louvres_material)
                tone = solar.tone_of(made.color) if made is not None else "light"
        if tone not in solar.TONES:
            tone = "light"
        return {"g": g, "g_how": "manual" if manual else "glass", "protection": protection, "tone": tone,
                "where": where, "gt": solar.total(g, protection, tone, solar.is_single(design.glass))}

    def thermal_transmittance(self, element):
        """(0.272) U (W/m²·K) of a wall, roof or slab of layers, as EN ISO 6946 has it for plane layers:
        1 / (Rsi + Σ thickness / λ + Rse) — its surface resistances by the way heat flows through it (FLOW); None
        when it is not of layers or a layer's material has no thermal conductivity (Pset_MaterialThermal)."""
        flow = next((f for cls, f in FLOW if element.is_a(cls)), None)
        material = ifcopenshell.util.element.get_material(element, should_skip_usage=True) if flow else None
        if material is None or not material.is_a("IfcMaterialLayerSet") or not material.MaterialLayers:
            return None
        resistance = sum(SURFACE[flow])
        for layer in material.MaterialLayers:
            conductivity = _conductivity(layer.Material)
            if not conductivity or not layer.LayerThickness:
                return None
            resistance += float(layer.LayerThickness) * self.unit_scale / conductivity
        return round(1.0 / resistance, 3)

    def _derive(self, e, wanted):
        """Values the program knows written into an element's standard set where they are not so already — what
        the user wrote by hand kept. Returns how many were written."""
        name = common_pset(e.is_a())
        if name is None or not wanted:
            return 0
        manual = self.manual_data(e)
        own = own_values(e, name)
        changes = {k: v for k, v in wanted.items() if "{}.{}".format(name, k) not in manual
                   and own.get(k, _MISSING) != v and not (v is None and k not in own)}     # (None: taken away)
        if not changes:
            return 0
        pset = own_pset(e, name) or api.pset.add_pset(self.file, product=e, name=name)
        api.pset.edit_pset(self.file, pset=pset, properties=dict(changes))      # (0.745: it empties what it is given: counted 0)
        if not pset.HasProperties:
            api.pset.remove_pset(self.file, product=e, pset=pset)
        return len(changes)

    # ------------------------------------------------------------ the type's (0.271)

    def type_data(self, type_):
        """A type's standard set, every property of it: (its name, [(property, kind, choices, value)]) — None when
        its class has none (an IfcWallType: Pset_WallCommon, as its walls')."""
        name = common_pset(_occurrence_class(type_.is_a())) if type_ is not None else None
        if name is None:
            return None
        own = own_values(type_, name)
        rows = []
        for prop, kind, choices in template(name):
            if prop in SHOWN_ELSEWHERE or prop in ("Reference", "IsExternal"):
                continue                                    # (an element's own: its type's name, where it stands)
            value = own.get(prop)
            if kind == "length" and isinstance(value, (int, float)):
                value = float(value) * self.unit_scale
            rows.append((prop, kind, choices, value))
        return name, rows

    def set_type_property(self, type_, pset_name, prop, value):
        """A property of a type (None: taken away) — its elements have it unless they say otherwise by hand; the
        value an element was made with (not written by hand, not the program's) gives way to the type's."""
        pset = own_pset(type_, pset_name)
        if pset is None and value is None:
            return []
        pset = pset or api.pset.add_pset(self.file, product=type_, name=pset_name)
        old = next((p for p in pset.HasProperties or () if p.Name == prop), None)
        from .edit import _template_type
        enumerated = old.is_a("IfcPropertyEnumeratedValue") if old is not None else \
            _template_type(pset_name, prop) == "P_ENUMERATEDVALUE"
        api.pset.edit_pset(self.file, pset=pset, properties={prop: [value] if enumerated and value is not None
                                                             else value})
        if value is None and not pset.HasProperties:
            api.pset.remove_pset(self.file, product=type_, pset=pset)
        changed = []
        for rel in getattr(type_, "Types", None) or ():
            for e in rel.RelatedObjects:
                key = "{}.{}".format(pset_name, prop)
                if prop in own_values(e, pset_name) and key not in self.manual_data(e) and \
                        prop not in self.auto_properties(e):
                    self.set_property(e.GlobalId, pset_name, prop, None)
                changed.append(e.GlobalId)
        if prop == "AcousticRating":                    # (0.620) the type's own value: its elements' estimates give
            self.fill_ifc_data(changed)                 # way to it (or come back when it is taken away)
        return changed

    def fill_ifc_data(self, guids):
        """The derived values (derived_data) written into the elements' standard sets. Returns how many."""
        written = 0
        for guid in dict.fromkeys(guids):
            e = self.by_guid(guid)
            if e is not None and e.is_a("IfcElement"):
                written += self._derive(e, self.derived_data(e))
        return written

    # ------------------------------------------------------------ outside or inside (0.267)

    def wall_sides(self, guid):
        """Points just beyond a wall's two faces, at a quarter, a half and three quarters along it: [(a, b)] (plan)
        — a straight, curved or curtain wall; [] for anything else."""
        kind = self.kind_of(guid)
        fractions = (0.25, 0.5, 0.75)
        if kind == "wall":
            length, _h, thickness = self.wall_params(guid)
            m = self.placement(guid)
            return [tuple(tuple((m @ np.array((length * f, s * (thickness / 2 + SIDE_GAP), 0.0, 1.0)))[:2])
                          for s in (1, -1)) for f in fractions]
        if kind == "curved_wall":
            centre, radius, start, sweep, _h, thickness = self.curved_wall_params(guid)
            out = []
            for f in fractions:
                d = np.array((np.cos(start + sweep * f), np.sin(start + sweep * f)))
                out.append(tuple(tuple(centre[:2] + d * (radius + s * (thickness / 2 + SIDE_GAP))) for s in (1, -1)))
            return out
        if kind == "curtain_wall":
            p = self.curtain_params(guid)
            out = []
            for f in fractions:
                if p["radius"] is None:
                    a, b = np.asarray(p["start"][:2]), np.asarray(p["end"][:2])
                    d = (b - a) / max(float(np.linalg.norm(b - a)), 1e-9)
                    at, n = a + (b - a) * f, np.array((-d[1], d[0]))
                else:
                    angle = p["angle"] + p["sweep"] * f
                    n = np.array((np.cos(angle), np.sin(angle)))
                    at = np.asarray(p["centre"][:2]) + n * p["radius"]
                out.append(tuple(tuple(at + n * s * 2 * SIDE_GAP) for s in (1, -1)))
            return out
        return []

    def _curtain_bands(self, storey):
        """The curtain walls of a storey as thin bands along their line (they close rooms as walls do)."""
        from shapely.geometry import LineString
        out = []
        for g in self.storey_elements(storey):
            if self.kind_of(g) != "curtain_wall":
                continue
            p = self.curtain_params(g)
            if p["radius"] is None:
                line = [tuple(p["start"][:2]), tuple(p["end"][:2])]
            else:
                line = [tuple(np.asarray(p["centre"][:2]) + p["radius"] * np.array(
                    (np.cos(p["angle"] + p["sweep"] * k / 16), np.sin(p["angle"] + p["sweep"] * k / 16))))
                        for k in range(17)]
            out.append(LineString(line).buffer(SIDE_GAP / 2, cap_style="flat"))
        return out

    def _plan_key(self, guid, kind):
        """Where a wall or column stands in the plan, rounded — what rings rooms (not its height)."""
        r = lambda v: tuple(round(float(x), 4) for x in np.ravel(v))           # noqa: E731
        if kind == "wall":
            length, _h, thickness = self.wall_params(guid)
            m = self.placement(guid)
            return r((*m[:2, :2].ravel(), *m[:2, 3], length, thickness, *self.wall_cuts(self.by_guid(guid))))
        if kind == "curved_wall":
            centre, radius, start, sweep, _h, thickness = self.curved_wall_params(guid)
            return r((*centre[:2], radius, start, sweep, thickness))
        if kind == "curtain_wall":
            p = self.curtain_params(guid)
            return r((*p["start"][:2], *p["end"][:2], p["radius"] or 0.0, p["sweep"] or 0.0))
        centre, x, size, _base, _top = self.column_box(guid)
        return r((*centre, *x[:2], *size))

    def external_storeys(self, changed):
        """The storeys where this transaction made a wall or a column (what rings the rooms), moved one in the
        plan (not only made it taller…), or removed something."""
        keys = self.__dict__.setdefault("_plan_keys", {})
        out = set(self.removed_storeys or ())
        made = set(self.made or ())
        for g in list(changed) + list(made):
            kind = self.kind_of(g) if self.by_guid(g) is not None else None
            if kind not in WALL_LIKE + ("column",):
                continue
            key = self._plan_key(g, kind)
            if g in made or keys.get(g) != key:
                keys[g] = key
                storey = self.storey_of(g)
                if storey:
                    out.add(storey)
        return out

    def _storey_rooms(self, storey):
        """(rooms, walls) of a storey, in one pass over it: what its walls, columns (as its rooms', storey_obstacles)
        and curtain walls ring — a shapely geometry, prepared; None if nothing — and, for each of its walls, the
        points beside its faces."""
        import shapely
        from shapely.geometry import Polygon
        from ..core.roof_blocks import polygons
        from ..core.walls import footprint
        bodies, walls = [], {}
        # (0.597) each straight wall's footprint and side points kept until an edit changes it (IfcCommand.do lets go
        # of those it changed: IfcModel.forget_room_parts; all of them at an undo / redo)
        parts = self.__dict__.setdefault("_room_parts", {})
        kinds = self.__dict__.setdefault("_room_kinds", {})    # (0.599: what each element is, kept the same way)
        for g in self.storey_elements(storey):
            kind = kinds.get(g, _MISSING)
            if kind is _MISSING:
                kind = kinds[g] = self.kind_of(g)
            if kind == "wall" and g in parts:
                body, sides = parts[g]
                bodies.append(body)
                walls[g] = sides
            elif kind == "wall":
                length, _h, thickness = self.wall_params(g)
                m = self.placement(g)
                start_cut, end_cut = self.wall_cuts(self.by_guid(g))
                # (0.597) the footprint's corners and the six points beside its faces put in place in one product
                corners = [(x, y) for x, y in footprint(length, thickness, start_cut, end_cut)]
                side = thickness / 2 + SIDE_GAP
                local = np.array(corners + [(length * f, s * side) for f in (0.25, 0.5, 0.75) for s in (1, -1)], float)
                placed = local @ m[:2, :2].T + m[:2, 3]
                n = len(corners)
                bodies.append(Polygon(placed[:n]))
                pts = [tuple(p) for p in placed[n:].tolist()]
                walls[g] = [(pts[i], pts[i + 1]) for i in range(0, 6, 2)]
                parts[g] = (bodies[-1], walls[g])
            elif kind == "curved_wall":
                bodies += [Polygon(p) for p in self.curved_wall_band(g) if len(p) >= 3]
                walls[g] = self.wall_sides(g)
            elif kind == "curtain_wall":
                walls[g] = self.wall_sides(g)
            elif kind == "column":
                centre, x, (a, b), _base, _top = self.column_box(g)
                y = np.array((-x[1], x[0]))
                bodies.append(Polygon([tuple(centre + x * sx * a + y * sy * b)
                                       for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]))
        if not walls:
            return None, walls
        if any(kinds.get(g) == "curtain_wall" for g in walls):
            bodies += self._curtain_bands(storey)
        try:
            union = shapely.union_all(bodies) if bodies else None
        except shapely.errors.GEOSException:                # (a footprint not quite simple: made valid first)
            union = shapely.union_all([shapely.make_valid(b) for b in bodies])
        rooms = shapely.union_all([Polygon(ring) for poly in polygons(union) for ring in poly.interiors]) \
            if union is not None else None
        if rooms is None or rooms.is_empty:
            return None, walls
        shapely.prepare(rooms)
        return rooms, walls

    def update_external(self, storeys, rooms_of=None, flipped=None):
        """IsExternal of the walls (straight, curved, curtain) of these storeys: outside when, somewhere along it,
        one of its sides is not in a room the storey's walls and columns ring (a garden wall alone: outside) — and
        of their doors and windows, their wall's. What the user wrote by hand kept. Returns how many changed.
        rooms_of: (0.297) a dict given the storeys' rooms found. flipped: (0.597) a set given the walls whose
        IsExternal it wrote."""
        import shapely
        changed = 0
        seen = self.__dict__.setdefault("_external_sides", {})     # wall -> its points beside it in a room, last time
        # what was written on each wall last time, kept between an edit's follow-ups (those give `flipped`; an edit
        # lets go of the walls it changed, an undo of all: IfcModel.forget_room_parts) — any other call (a property
        # given back to the program, a whole file filled in): everything looked at, nothing kept
        known = self.__dict__.setdefault("_external_known", {}) if flipped is not None else None
        if known is None:
            self.__dict__.pop("_external_known", None)
        for storey in storeys:
            if self.by_guid(storey) is None:
                continue
            rooms, walls = self._storey_rooms(storey)
            if rooms_of is not None:
                rooms_of[storey] = rooms
            if not walls:
                continue

            # (0.599) every wall's side points asked at once (one call, not one per point)…
            order = list(walls)
            pts = [p for g in order for pair in walls[g] for p in pair]
            if rooms is not None and pts:
                arr = np.asarray(pts, dtype=float)
                within = shapely.contains_xy(rooms, arr[:, 0], arr[:, 1]).tolist()
            else:
                within = [False] * len(pts)
            at = 0
            for g in order:
                sides = walls[g]
                beside = tuple(within[at:at + 2 * len(sides)])
                at += 2 * len(sides)
                outside = not sides or not all(beside)
                # …and a wall found as it was written last time (with as many doors and windows) is not looked at
                # again — its properties not read, nor its doors' and windows' (0.599: 400 elements of a storey read
                # on every edit, to write nothing)
                e = self.by_guid(g)
                openings = getattr(e, "HasOpenings", None) or ()
                state = (outside, len(openings))
                if known is not None and known.get(g) == state:
                    if flipped is not None and seen.get(g) != beside:
                        flipped.add(g)
                    seen[g] = beside
                    continue
                wrote = self._derive(e, {"IsExternal": outside})
                changed += wrote
                if flipped is not None:
                    # (0.597) its windows to be turned again: it went in or out, or a room came or went beside it
                    if wrote or seen.get(g) != beside:
                        flipped.add(g)
                    seen[g] = beside
                for rel in openings:
                    for fill in rel.RelatedOpeningElement.HasFillings or ():
                        changed += self._derive(fill.RelatedBuildingElement, {"IsExternal": outside})
                if known is not None:
                    known[g] = state
        return changed

    def windows_in(self, walls):
        """(0.597) The GlobalIds of the windows in these walls (through their openings)."""
        out = []
        for g in walls:
            e = self.by_guid(g) if isinstance(g, str) else None
            for rel in getattr(e, "HasOpenings", None) or ():
                for fill in rel.RelatedOpeningElement.HasFillings or ():
                    w = fill.RelatedBuildingElement
                    if w.is_a("IfcWindow") and w.GlobalId not in out:
                        out.append(w.GlobalId)
        return out

    def orient_windows(self, guids, lang="pt", rooms_of=None):
        """(0.297) These windows, where their wall is outside (its IsExternal), turned with their outer side — where
        their peitoril, estore and portadas go — to the outside: the side of the wall not in a room the storey's walls
        ring, its other side in one (the storey's rooms in rooms_of, found if not); one turned by hand («LadoManual»)
        left as it is. Returns the GlobalIds turned."""
        import shapely
        rooms_of = {} if rooms_of is None else rooms_of
        turned = []
        for g in guids:
            e = self.by_guid(g)
            if e is None or not e.is_a("IfcWindow") or _own_param(e, SIDE_BY_HAND) is True or not e.FillsVoids:
                continue
            host = self.host_wall(g)
            kind = self.kind_of(host) if host else None
            if kind not in ("wall", "curved_wall"):
                continue
            wall = self.by_guid(host)
            if own_values(wall, common_pset(wall.is_a())).get("IsExternal") is not True:
                continue
            storey = self.storey_of(host)
            if storey not in rooms_of:
                rooms_of[storey] = self._storey_rooms(storey)[0] if storey else None
            rooms = rooms_of[storey]
            if rooms is None:
                continue
            thickness = self.wall_params(host)[2] if kind == "wall" else self.curved_wall_params(host)[5]
            m = self._placement_si(e)
            half = float(e.OverallWidth or 0.0) * self.unit_scale / 2
            # beside its outer face (y0) and beyond the wall's other face, at its middle
            out_side, in_side = [tuple((m @ np.array((half, y, 0.0, 1.0)))[:2])
                                 for y in (-SIDE_GAP, thickness + SIDE_GAP)]
            if shapely.contains_xy(rooms, *out_side) and not shapely.contains_xy(rooms, *in_side):
                self.turn_window(g, lang)
                turned.append(g)
        return turned

    def auto_properties(self, element):
        """The standard properties the program keeps up to date on this element (shown as its own: in blue)."""
        out = {"Reference"}
        kind = self.kind_of(element.GlobalId)
        if kind in WALL_LIKE or element.is_a("IfcDoor") or element.is_a("IfcWindow"):
            out.add("IsExternal")
        if any(element.is_a(cls) for cls, _flow in FLOW):
            out.add("ThermalTransmittance")                         # (0.272)
        if any(element.is_a(cls) for cls in SOUND_CLASSES):         # (0.620) unless written by hand before it was so
            name = common_pset(element.is_a())
            own = own_values(element, name).get("AcousticRating") if name else None
            if own is None or acoustics.is_estimate(own):
                out.add("AcousticRating")
        return out

    # ------------------------------------------------------------ what is missing (0.273)

    def missing_data(self):
        """Before delivering: for each class of element in the model, each property of its standard set (the phase
        apart), the elements with no value for it (theirs or their type's) — [(class, set, [(property, [GlobalIds
        without], how many in all)])], the classes by name, their properties in the templates' order."""
        by_class = {}
        for e in self.file.by_type("IfcElement"):
            if e.is_a() in ("IfcOpeningElement", "IfcVirtualElement") or common_pset(e.is_a()) is None:
                continue
            by_class.setdefault(e.is_a(), []).append(e)
        out = []
        for cls in sorted(by_class):
            elements = by_class[cls]
            name = common_pset(cls)
            values = []
            for e in elements:
                type_ = _type_of(e)
                merged = dict(own_values(type_, name)) if type_ is not None else {}
                merged.update({k: v for k, v in own_values(e, name).items() if v is not None})
                values.append((e.GlobalId, merged))
            rows = [(prop, [g for g, v in values if v.get(prop) is None], len(elements))
                    for prop, _k, _c in template(name) if prop not in SHOWN_ELSEWHERE]
            out.append((cls, name, rows))
        return out

    def fill_known_data(self):
        """Everything the program knows written into every element (a file made before 0.266, or another
        program's): its type's name, outside or inside, its U. Returns how many properties were written."""
        storeys = {g for g, _n, _z in self.storeys()}
        written = self.update_external(storeys)
        return written + self.fill_ifc_data([e.GlobalId for e in self.file.by_type("IfcElement")])

    def ifc_type_data(self, guid):
        """(0.430) {property: value} an element's type gives in its standard set (a length in metres) — what «usar o
        valor do tipo» brings back when the element has its own."""
        e = self.by_guid(guid)
        name = common_pset(e.is_a()) if e is not None else None
        type_ = _type_of(e) if name is not None else None
        if type_ is None:
            return {}
        kinds = {prop: kind for prop, kind, _choices in template(name)}
        out = {}
        for prop, value in own_values(type_, name).items():
            if kinds.get(prop) == "length" and isinstance(value, (int, float)):
                value = float(value) * self.unit_scale
            out[prop] = value
        return out

    def ifc_data(self, guid):
        """An element's standard property set, every property of it: (its name, [(property, kind, choices, value,
        how)]) — value None if not set (a length in metres); how "manual" (written by hand), "auto" (the
        program's), "type" (its type's) or "" (written so). None when its class has none."""
        e = self.by_guid(guid)
        name = common_pset(e.is_a()) if e is not None else None
        if name is None:
            return None
        own = own_values(e, name)
        type_ = _type_of(e)
        inherited = own_values(type_, name) if type_ is not None else {}
        manual, auto = self.manual_data(e), self.auto_properties(e)
        rows = []
        for prop, kind, choices in template(name):
            if prop in SHOWN_ELSEWHERE:
                continue
            if prop in own:
                value = own[prop]
                how = "manual" if "{}.{}".format(name, prop) in manual else "auto" if prop in auto else ""
            elif prop in inherited:
                value, how = inherited[prop], "type"
            else:
                value, how = None, ""
            if kind == "length" and isinstance(value, (int, float)):
                value = float(value) * self.unit_scale
            rows.append((prop, kind, choices, value, how))
        return name, rows
