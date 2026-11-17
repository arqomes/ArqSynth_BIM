"""(0.627) «Térmica: envolvente (REH)» — the thermal sheet as a table (chapter B, step 6, of
docs/PLANO-RECURSOS-EM-FALTA.md): a line for each element of the thermal envelope, as the licensing's «quadro da
envolvente» lists them —

- each wall, roof and slab of the envelope (model/thermal_envelope.py: outside, a non-useful space, the ground), with
  its area, its U and — where the Verifier's REH pack gives one for the winter zone chosen — the highest U allowed;
- each window (and glazed door) to the outside, with its area, the way it faces and its Uw.

The U's are the ones in the Properties (ifc_data.thermal_transmittance, window_u: by the layers, by the frame and glass
— or written by hand). Read once per state of the document."""

import math

from .kept import Kept

_KEPT = Kept()                              # its rows, for a language and a zone, until the document changes
KINDS = {"exterior": 0, "enu": 1, "ground": 2}


def facing(normal, letters):
    """The compass point a thing faces — «N», «NE», «E»… — by its outward normal in plan (the plan's +Y is the north);
    letters: the four sides' letters in the language (N E S W)."""
    x, y = float(normal[0]), float(normal[1])
    if abs(x) < 1e-9 and abs(y) < 1e-9:
        return ""
    north, east, south, west = letters
    names = (north, north + east, east, south + east, south, south + west, west, north + west)
    return names[int(round(math.degrees(math.atan2(x, y)) / 45.0)) % 8]


def limits(zone):
    """{"wall": W/m²K, "roof": W/m²K} — the highest U the REH's pack allows in this winter zone (the user's own values
    when changed there); {} with no zone chosen."""
    out = {}
    if not zone:
        return out
    try:
        from ..verify import rules
        pack = rules.find("PT-REH")
        for rule in (pack.rules if pack is not None else ()):
            value = (((rule.limit or {}).get("max_table") or {}).get("values") or {}).get(zone)
            if rule.measure == "u" and rule.subject in ("wall", "roof") and isinstance(value, (int, float)):
                out[rule.subject] = float(value)
    except Exception:                                       # noqa: BLE001 (the packs not read: none)
        pass
    return out


def rows(doc):
    """Dicts with "guid", "kind" "thermal", "name", "type", "storey", "element" («Parede», «Cobertura», «Pavimento»,
    «Janela»), "envelope" (what it is in contact with), "area" (m²), "facing" (a window's), "u" (W/m²K), "u_max"
    («≤ 0,60» or «—»), "status" — the walls, the roofs, the slabs, then the windows."""
    from ..i18n import lang, t
    from ..verify import project, reader
    from . import schedules, thermal_envelope
    try:
        settings = project.settings(doc)
    except Exception:                                       # noqa: BLE001 (no IFC yet)
        settings = {}
    zone = settings.get("climate_winter") or ""
    # (0.639: the windows' solar factor too — by the summer zone and the thermal inertia)
    key = (lang(), zone, settings.get("climate_summer") or "", settings.get("thermal_inertia") or "")
    kept = _KEPT.get(doc, key)
    if kept is not Kept.MISS:
        return kept
    out = []
    try:
        envelope = thermal_envelope.classify(doc)
        facts = reader.read(doc)
    except RuntimeError:                                    # (the IFC still being read)
        return out
    most = limits(zone)
    ifc = doc.ifc
    comma = lambda v: "{:.2f}".format(v).replace(".", "," if lang() == "pt" else ".")       # noqa: E731

    def status(u, bound):
        if bound is None:
            return ""
        if u is None:
            return t("sound.unknown")
        return t("sound.ok") if u <= bound + 1e-9 else t("sound.fail")

    for category, element, rule in (("walls", "wall", "wall"), ("roofs", "roof", "roof"), ("slabs", "slab", None)):
        lines = []
        for r in schedules.rows(doc, category):
            kind = envelope.get(r["guid"])
            if kind is None:
                continue
            e = ifc.by_guid(r["guid"])
            u = ifc.thermal_transmittance(e) if e is not None else None
            bound = most.get(rule) if rule is not None and kind == "exterior" else None
            lines.append((KINDS[kind], {
                "guid": r["guid"], "kind": "thermal", "name": r.get("name") or "", "type": r.get("type") or "",
                "storey": r.get("storey") or "", "element": t("thermal.element." + element),
                "envelope": t("rules.envelope." + kind), "area": r.get("area"), "facing": "", "u": u,
                "u_max": "≤ " + comma(bound) if bound is not None else "—", "protection": "", "gt": None,
                "fo": None, "gt_value": None, "gt_max": "", "status": status(u, bound)}))
        out += [line for _order, line in sorted(lines, key=lambda x: x[0])]
    from . import solar_gain                                # (0.639) the openings' solar factor against the REH's
    try:
        sun = solar_gain.windows(doc)
    except Exception:                                       # noqa: BLE001
        sun = {}
    letters = t("cube.letters").split()
    sides = facts.window_sides or {}
    windows = {w.guid: w for w in facts.windows}
    scale = ifc.unit_scale
    for guid, w in windows.items():                         # the windows and glazed doors to the outside
        a, b = sides.get(guid, (None, None))
        if (a is None) == (b is None):                      # (both sides inside, or neither a room)
            continue
        e = ifc.by_guid(guid)
        if e is None or not e.is_a("IfcWindow") and not _glazed(ifc, e):
            continue
        outward = w.normal if a is None else (-w.normal[0], -w.normal[1])
        obj = doc.get(guid)
        u = ifc.window_u(e) if e.is_a("IfcWindow") else None
        written = _written_u(ifc, e)
        out.append({"guid": guid, "kind": "thermal", "name": getattr(obj, "name", "") or "",
                    "type": _type_name(e), "storey": "", "element": t("thermal.element.window"),
                    "envelope": t("rules.envelope.exterior"),
                    "area": float(e.OverallWidth or 0.0) * scale * float(e.OverallHeight or 0.0) * scale,
                    "facing": facing(outward, letters), "u": written if written is not None else u,
                    "u_max": "—", **_solar_cells(sun.get(guid), comma, t)})
    return _KEPT.put(doc, out, key)


def _solar_cells(r, comma, t):
    """(0.639) A window's cells of the solar factor: its protection, its gT, (0.640) the shade of what is over it
    (Fo) and their product, the most allowed («≤ 0,56», or why nothing is asked), and the status."""
    if r is None:
        return {"protection": "", "gt": None, "fo": None, "gt_value": None, "gt_max": "—", "status": ""}
    from . import solar_gain
    most = "≤ " + comma(r["gt_max"]) if r["gt_max"] is not None else t("solar.why." + r["why"])
    status = "" if r["ok"] is None else t("sound.ok") if r["ok"] else t("sound.fail")
    return {"protection": solar_gain.protection_text(r), "gt": r["gt"], "fo": r["fo"] * r["ff"],   # (0.640: its shade)
            "gt_value": r["value"], "gt_max": most, "status": status}


def _type_name(element):
    for rel in getattr(element, "IsTypedBy", None) or ():
        return rel.RelatingType.Name or ""
    return ""


def _written_u(ifc, element):
    """The U in the element's own standard set (the program's, or the maker's written by hand), or None."""
    from ..ifc.ifc_data import common_pset, own_values
    name = common_pset(element.is_a())
    value = own_values(element, name).get("ThermalTransmittance") if name else None
    return float(value) if isinstance(value, (int, float)) and value > 0 else None


def _glazed(ifc, element):
    """Is this door mostly glass (a French door)?"""
    from ..core import joinery
    try:
        design = ifc.opening_design(element)
        s = ifc.unit_scale
        return joinery.glazing_fraction(design, float(element.OverallWidth or 0.0) * s,
                                        float(element.OverallHeight or 0.0) * s) >= 0.3
    except Exception:                                       # noqa: BLE001
        return False
