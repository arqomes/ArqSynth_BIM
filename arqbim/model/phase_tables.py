"""(0.607) The tables of a renovation (chapter A, step 4, of docs/PLANO-RECURSOS-EM-FALTA.md):

- «Quadro de alterações» (phase_rows): what exists, what is demolished, what is new — a line a phase and category, with
  how many, their length (walls), area and volume; the proposal (what exists, less what is demolished, plus what is
  new) at the end of each category;
- «Resíduos de demolição (RCD)» (waste_rows): what the demolition leaves, by the European waste list's code (LER,
  Decisão 2014/955/UE, the codes of chapter 17) — the volume and weight of each material of what is to demolish,
  the pieces new doors and windows take out of existing walls counted too: the estimate the Plano de Prevenção e
  Gestão de RCD asks for.

Both read the model each time (never kept). Empty in a project with no phases."""

import numpy as np

from ..i18n import t
from ..ifc import catalog

PHASES = ("EXISTING", "DEMOLISH", "NEW", "TEMPORARY")
# the categories counted in the changes' table (schedules' keys) — the building's, not the drawings'
COUNTED = ("walls", "slabs", "roofs", "columns", "doors", "windows", "other")

# (the European waste list, chapter 17 — construction and demolition) a material's IFC category → (code, words)
LER = {
    "concrete": ("17 01 01", "ler.concrete"), "block": ("17 01 01", "ler.concrete"),
    "brick": ("17 01 02", "ler.brick"), "masonry": ("17 01 02", "ler.brick"),
    "ceramic": ("17 01 03", "ler.ceramic"), "clay": ("17 01 03", "ler.ceramic"), "tile": ("17 01 03", "ler.ceramic"),
    "plaster": ("17 01 07", "ler.mixed_mineral"), "mortar": ("17 01 07", "ler.mixed_mineral"),
    "wood": ("17 02 01", "ler.wood"), "glass": ("17 02 02", "ler.glass"), "plastic": ("17 02 03", "ler.plastic"),
    "bitumen": ("17 03 02", "ler.bitumen"),
    "copper": ("17 04 01", "ler.copper"), "aluminium": ("17 04 02", "ler.aluminium"), "zinc": ("17 04 04", "ler.zinc"),
    "steel": ("17 04 05", "ler.steel"), "metal": ("17 04 05", "ler.steel"), "iron": ("17 04 05", "ler.steel"),
    "stone": ("17 05 04", "ler.stone"), "earth": ("17 05 04", "ler.stone"),
    "insulation": ("17 06 04", "ler.insulation"), "gypsum": ("17 08 02", "ler.gypsum"),
}
MIXED = ("17 09 04", "ler.mixed")
# kg/m³ when the material is not in the library: by its category
DENSITY = {"concrete": 2400.0, "block": 1200.0, "brick": 900.0, "masonry": 1400.0, "ceramic": 2000.0, "clay": 1900.0,
           "plaster": 1500.0, "mortar": 1800.0, "wood": 550.0, "glass": 2500.0, "plastic": 1100.0, "bitumen": 1100.0,
           "copper": 8900.0, "aluminium": 2700.0, "zinc": 7140.0, "steel": 7850.0, "metal": 7850.0, "iron": 7850.0,
           "stone": 2600.0, "earth": 1800.0, "insulation": 40.0, "gypsum": 900.0}
MIXED_DENSITY = 1500.0


def has_phases(doc):
    return getattr(doc, "drawing_phase", None) is not None


def _volume(obj):
    """An element's volume (m³) when its shape is closed, else None."""
    mesh = getattr(obj, "mesh", None)
    try:
        return abs(float(mesh.volume())) if mesh is not None and mesh.is_closed() else None
    except (AttributeError, ValueError):
        return None


def phase_rows(doc):
    """(0.607) «Quadro de alterações»: dicts with "guid" None, "kind" "phase", "category_name", "phase_name", "count",
    "length", "area", "volume", "guids" — a line a category and phase (in PHASES' order), then, where something is
    demolished or new, the category before the works (existing + to demolish) and after them (existing + new). The
    elements without a phase count as existing."""
    from . import schedules
    if not has_phases(doc):
        return []
    try:
        by = {}
        for category in COUNTED:
            for r in schedules.rows(doc, category):
                phase = doc.status_of(r["guid"]) or "EXISTING"
                line = by.setdefault((category, phase), {"count": 0, "length": None, "area": None, "volume": None,
                                                        "guids": []})
                line["count"] += 1
                line["guids"].append(r["guid"])
                for column in ("length", "area", "volume"):
                    value = r.get(column) if not (column == "length" and category != "walls") else None
                    if value is not None:
                        line[column] = (line[column] or 0.0) + float(value)
    except RuntimeError:                                  # (the IFC still being read)
        return []
    out = []
    for category in COUNTED:
        lines = [(phase, by[(category, phase)]) for phase in PHASES if (category, phase) in by]
        if not lines:
            continue
        name = t("sched.cat." + category)
        for phase, line in lines:
            out.append({"guid": None, "kind": "phase", "category_name": name, "type": name,
                        "phase_name": t("phase." + phase.lower()), "name": name, "storey": "", **line})
        if not any(p in ("DEMOLISH", "NEW") for p, _l in lines):
            continue
        # «Existente» is what stays: before the works = existing + to demolish; after = existing + new
        for key, phases in (("phase.before_total", ("EXISTING", "DEMOLISH")), ("phase.after_total", ("EXISTING", "NEW"))):
            sums = {"count": 0, "length": None, "area": None, "volume": None}
            for phase, line in lines:
                if phase not in phases:
                    continue
                sums["count"] += line["count"]
                for column in ("length", "area", "volume"):
                    if line[column] is not None:
                        sums[column] = (sums[column] or 0.0) + line[column]
            out.append({"guid": None, "kind": "phase_total", "category_name": name, "type": name,
                        "phase_name": t(key), "name": name, "storey": "", "guids": [], **sums})
    return out


def _density(name, category):
    """kg/m³ of a material: the library's (by its name) or its category's."""
    for spec in catalog.MATERIALS.values():
        if name and name in (spec.name_pt, spec.name_en, spec.key) and getattr(spec, "density", None):
            return float(spec.density)
    return DENSITY.get((category or "").lower(), MIXED_DENSITY)


def _code(category):
    return LER.get((category or "").lower(), MIXED)


def waste_rows(doc):
    """(0.607) «Resíduos de demolição (RCD)»: dicts with "guid" None, "kind" "waste", "ler" (the code), "waste_name",
    "volume" (m³, as built — not loosened), "weight" (kg), "tonnes", "guids" — a line a code, by code. What is to
    demolish, each material its part of the element's volume (the layers of a wall by their thicknesses); and the
    pieces new doors and windows take out of existing walls (their opening's box within the wall)."""
    if not has_phases(doc):
        return []
    ifc = doc.ifc
    lines = {}

    def add(guid, volume, fractions):
        if not volume or volume <= 0:
            return
        if not fractions:
            fractions = [("", "", 1.0)]
        for name, category, part in fractions:
            code, words = _code(category)
            line = lines.setdefault(code, {"volume": 0.0, "weight": 0.0, "guids": [], "words": words})
            v = volume * part
            line["volume"] += v
            line["weight"] += v * _density(name, category)
            if guid not in line["guids"]:
                line["guids"].append(guid)

    try:
        for obj in doc.objects.values():
            if not obj.is_bim or doc.status_of(obj.id) != "DEMOLISH":
                continue
            add(obj.id, _volume(obj), ifc.material_fractions(obj.id))
        walls = [o.id for o in doc.objects.values() if o.is_bim and o.ifc_class in ("IfcWall", "IfcWallStandardCase")
                 and doc.status_of(o.id) != "NEW"]
        for wall, filling, corners, z0, z1 in (ifc.opening_gaps(walls) if hasattr(ifc, "opening_gaps") else ()):
            if doc.status_of(filling) != "NEW" or doc.status_of(wall) == "DEMOLISH":
                continue
            c = np.asarray(corners, dtype=float)[:, :2]
            area = 0.5 * abs(float(np.dot(c[:, 0], np.roll(c[:, 1], 1)) - np.dot(c[:, 1], np.roll(c[:, 0], 1))))
            add(wall, area * max(0.0, z1 - z0), ifc.material_fractions(wall))
    except RuntimeError:                                  # (the IFC still being read)
        return []
    out = []
    for code in sorted(lines):
        line = lines[code]
        out.append({"guid": None, "kind": "waste", "ler": code, "waste_name": t(line["words"]), "name": code,
                    "type": code, "storey": "", "volume": line["volume"], "weight": line["weight"],
                    "tonnes": line["weight"] / 1000.0, "guids": line["guids"]})
    return out
