"""(0.639) The glazed openings' solar factor against the REH's (chapter B, step 4, of docs/PLANO-RECURSOS-EM-FALTA.md):
every window and glazed door between a room and the outside, with

- its solar factor with its protection shut (IfcDataMixin.window_solar: the glass's, by the design or the maker's;
  the protection its Properties say, else the estore or the portadas drawn on its type);
- the way it faces (the plan's +Y is the north), and whether that is the north quadrant;
- its room, and the share of that room's floor its openings to the outside are together;
- the most the REH allows there (core/solar.limit: by the project's thermal inertia and summer zone — the Verifier's
  settings), or why nothing is asked: "north", "small" (5 % of the floor or less), "no_zone".

Read once per state of the document (model/kept.py) and settings."""

from ..core import solar
from .kept import Kept

_KEPT = Kept()
GLAZED = 0.3                        # a door with this much of it glass or more is a glazed opening (a French door)


def settings_of(doc):
    """(the thermal inertia, the summer zone) of the project: "media" when not chosen; "" with no zone."""
    from ..verify import project
    try:
        s = project.settings(doc)
    except Exception:                                       # noqa: BLE001 (no IFC yet)
        s = {}
    inertia = s.get("thermal_inertia") or "media"
    return (inertia if inertia in solar.INERTIAS else "media"), s.get("climate_summer") or ""


def windows(doc):
    """{GlobalId: {"guid", "name", "room" (its GlobalId), "area" (m², the whole opening), "azimuth" (°), "north"
    (bool), "ratio" (its room's openings over its floor), "g", "g_how", "protection", "tone", "where", "gt",
    "over" (° the overhang over it is seen under), "left", "right" (° what stands beside it), "fo", "ff" (their
    shading), "value" (gT · Fo · Ff: what is compared), "gt_max" (None: nothing asked), "why" ("" asked | "north" |
    "small" | "no_zone"), "ok" (None: nothing asked)}} — the glazed openings to the outside."""
    inertia, zone = settings_of(doc)
    key = ("windows", inertia, zone)
    kept = _KEPT.get(doc, key)
    if kept is not Kept.MISS:
        return kept
    from ..core import joinery
    from ..verify import reader
    from . import shading
    out = {}
    try:
        scene = shading.Scene(doc)
        facts = reader.read(doc)
        ifc = doc.ifc
        scale = ifc.unit_scale
        sides = facts.window_sides or {}
        for w in facts.windows:
            a, b = sides.get(w.guid, (None, None))
            if (a is None) == (b is None):                  # (both sides inside, or neither a room)
                continue
            e = ifc.by_guid(w.guid)
            if e is None:
                continue
            found = ifc.window_solar(e)
            if found is None:
                continue
            width, height = float(e.OverallWidth or 0.0) * scale, float(e.OverallHeight or 0.0) * scale
            if not e.is_a("IfcWindow") and \
                    joinery.glazing_fraction(ifc.opening_design(e), width, height) < GLAZED:
                continue                                    # (a door that is not glass)
            outward = w.normal if a is None else (-w.normal[0], -w.normal[1])
            degrees = solar.azimuth(outward)
            obj = doc.get(w.guid)
            # (0.640) what shades it: the overhang over it, what stands beside it (model/shading.py)
            lo, hi = (float(c[2]) for c in obj.mesh.bounds())
            shade = shading.measure(scene, w.guid, ifc.host_wall(w.guid), w.middle, outward, width, height,
                                    (lo + hi) / 2.0)
            fo = solar.overhang_factor(shade["over"], degrees)
            ff = solar.fin_factor(shade["left"], shade["right"], degrees)
            out[w.guid] = dict(found, guid=w.guid, name=getattr(obj, "name", "") or "", room=a if b is None else b,
                               area=width * height, azimuth=degrees, north=solar.faces_north(degrees),
                               over=shade["over"], left=shade["left"], right=shade["right"], fo=fo, ff=ff,
                               value=round(found["gt"] * fo * ff, 3))
    except RuntimeError:                                    # (the IFC still being read)
        return {}
    by_room = {}
    for r in out.values():
        by_room[r["room"]] = by_room.get(r["room"], 0.0) + r["area"]
    for r in out.values():
        room = facts.rooms.get(r["room"])
        floor = float(getattr(room, "area", 0.0) or 0.0)
        r["ratio"] = by_room[r["room"]] / floor if floor > 1e-6 else None
        most = solar.limit(inertia, zone, r["ratio"])
        if r["north"]:
            r["gt_max"], r["why"] = None, "north"
        elif not zone:
            r["gt_max"], r["why"] = None, "no_zone"
        elif most is None:
            r["gt_max"], r["why"] = None, "small"
        else:
            r["gt_max"], r["why"] = most, ""
        r["ok"] = None if r["gt_max"] is None else r["value"] <= r["gt_max"] + 1e-6
    return _KEPT.put(doc, out, key)


def of_window(doc, guid):
    return windows(doc).get(guid)


def protection_text(r):
    """«Estore (persiana exterior), claro», «nenhuma»…"""
    from ..i18n import t
    if not r["protection"]:
        return t("solar.protection.none")
    return "{}, {}".format(t("solar.protection." + r["protection"]), t("solar.tone." + r["tone"]))
