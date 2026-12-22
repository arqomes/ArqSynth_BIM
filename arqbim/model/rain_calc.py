"""(0.631) The rainwater's gutters and downpipes, checked by themselves (chapter F, step 5, of
docs/PLANO-RECURSOS-EM-FALTA.md). For each gutter: the roof's area that drains to it (in plan — the roof's sloping
faces that fall towards it, behind its eave), the rain's flow off that area (core/rainwater.py, the region chosen in
the Verifier's settings), what its section carries; and for each run of gutters joined at their corners (one gutter
round the building): the flow of them all against the downpipes it has.

Read from the model as it is (the gutters' eave lines, the roofs' shapes): nothing is filled in. Read once per state of
the document."""


import numpy as np

from ..core import rainwater
from .kept import Kept

_KEPT = Kept()                              # the gutters, for a region, until the document changes (model/kept.py)
FACING = 0.5                                # a face drains to a gutter when its fall is within 60° of the gutter's way out
SLOPING = 0.02                              # a face's least horizontal part of its normal: flat roofs drain otherwise
BEHIND = 0.6                                # m: a face this far outside the eave still counts (the roof's overhang)


def region_of(doc):
    from ..verify import project
    try:
        return project.settings(doc).get("rain_region") or rainwater.REGION
    except Exception:                                       # noqa: BLE001
        return rainwater.REGION


def intensity_of(doc):
    """(0.724) (the rain's intensity the gutters are checked for, mm/h; whose it is: "said" — the place's own, given
    with «Configurar instalações» —, "region" — that of the region chosen in the Verifier's settings — or "assumed": of
    region A, nobody having said)."""
    from . import mep
    said = mep.settings(doc)["rain"]
    if said:
        return float(said), "said"
    from ..verify import project
    try:
        chosen = project.settings(doc).get("rain_region")
    except Exception:                                       # noqa: BLE001
        chosen = None
    return rainwater.intensity(region_of(doc)), "region" if chosen else "assumed"


def _roof_faces(doc):
    """[(the middle (3,), the area in plan m², the horizontal way its water runs (2,) unit)] of the roofs' sloping
    faces that look up."""
    out = []
    for o in doc.objects.values():
        if getattr(o, "ifc_class", "") != "IfcRoof" or getattr(o, "mesh", None) is None:
            continue
        verts = np.asarray(o.mesh.verts, dtype=float)
        tris = np.asarray(o.mesh.tris, dtype=int)
        if not len(tris):
            continue
        a, b, c = verts[tris[:, 0]], verts[tris[:, 1]], verts[tris[:, 2]]
        normal = np.cross(b - a, c - a)
        size = np.linalg.norm(normal, axis=1)
        ok = (size > 1e-9) & (normal[:, 2] > 1e-9)          # (its upper faces: not its underside, not its edges)
        flat = np.linalg.norm(normal[:, :2], axis=1)
        ok &= flat > SLOPING * size
        for k in np.flatnonzero(ok):
            out.append(((a[k] + b[k] + c[k]) / 3.0, float(normal[k, 2]) / 2.0, normal[k, :2] / flat[k]))
    return out


def gutters(doc):
    """[{"guid", "name", "length" m, "area" m² of roof draining to it, "flow" l/s, "capacity" l/s of its section,
    "downpipes" (its own), "run" (the index of its run of joined gutters), "run_flow" l/s, "run_downpipes",
    "run_needed" (how many the run's flow asks for), "diameter" mm of the downpipes}] of the project's gutters."""
    rain = intensity_of(doc)[0]
    kept = _KEPT.get(doc, rain)
    if kept is not Kept.MISS:
        return kept
    from ..ifc.architecture import DOWNPIPE, GUTTER, GUTTER_JOIN
    try:
        lines = doc.ifc.gutter_lines()
    except Exception:                                       # noqa: BLE001 (the IFC still being read)
        return []
    faces = _roof_faces(doc) if lines else []
    w, h, _sheet = GUTTER
    out = []
    for guid, a, b, outward, _ca, _cb in lines:
        a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
        along = (b - a)[:2]
        length = float(np.linalg.norm(along))
        if length < 1e-6:
            continue
        along = along / length
        way = np.asarray(outward, dtype=float)[:2]
        way = way - float(way @ along) * along
        way = way / max(float(np.linalg.norm(way)), 1e-9)
        area = 0.0
        for middle, plan, fall in faces:
            d = middle[:2] - a[:2]
            if float(fall @ way) >= FACING and -1e-6 <= float(d @ along) <= length + 1e-6 \
                    and float(d @ way) <= BEHIND and middle[2] >= min(a[2], b[2]) - 0.5:
                area += plan
        half_round = doc.ifc.gutter_shape(guid) == "meia_cana"
        section = (np.pi * (w * 500.0) ** 2 / 2.0) if half_round else (w * 1000.0) * (h * 1000.0)
        obj = doc.get(guid)
        out.append({"guid": guid, "name": getattr(obj, "name", "") or "", "length": length, "area": area,
                    "flow": rainwater.flow(area, mm_h=rain), "capacity": rainwater.gutter_capacity(section, half_round),
                    "downpipes": len(doc.ifc.downpipes_of(guid)), "ends": (a, b)})
    # the runs: gutters whose ends meet (one gutter round the building shares its downpipes)
    group = list(range(len(out)))

    def root(k):
        while group[k] != k:
            group[k] = group[group[k]]
            k = group[k]
        return k
    for i, first in enumerate(out):
        for j in range(i + 1, len(out)):
            if any(float(np.linalg.norm(p[:2] - q[:2])) <= GUTTER_JOIN * 4 and abs(float(p[2] - q[2])) < 0.05
                   for p in first["ends"] for q in out[j]["ends"]):
                group[root(i)] = root(j)
    runs = {}
    for k, g in enumerate(out):
        runs.setdefault(root(k), []).append(g)
    diameter = DOWNPIPE * 0.92 * 1000.0                     # (its bore: the pipe's wall off)
    for index, members in enumerate(runs.values()):
        total = sum(g["flow"] for g in members)
        pipes = sum(g["downpipes"] for g in members)
        for g in members:
            g.update(run=index, run_flow=total, run_downpipes=pipes, diameter=diameter,
                     run_needed=rainwater.downpipes_needed(total, diameter))
            g.pop("ends", None)
    return _KEPT.put(doc, out, rain)


def rows(doc):
    """«Águas pluviais: caleiras» — a line a gutter: dicts with "guid", "kind" "rain", "name", "type", "storey",
    "roof_area" (m²), "rain_flow" (l/s), "gutter_cap" (l/s), "pipes" («2 de 1» — those of its run, of those needed),
    "status"."""
    from ..i18n import t
    out = []
    for g in gutters(doc):
        why = []
        if g["flow"] > g["capacity"] + 1e-9:
            why.append(t("rain.small_gutter"))
        if g["run_flow"] > 1e-9 and g["run_downpipes"] < g["run_needed"]:
            why.append(t("rain.few_pipes") if g["run_downpipes"] else t("rain.no_pipes"))
        out.append({"guid": g["guid"], "kind": "rain", "name": g["name"], "type": "", "storey": "",
                    "roof_area": g["area"], "rain_flow": g["flow"], "gutter_cap": g["capacity"],
                    "pipes": t("rain.pipes", n=g["run_downpipes"], need=g["run_needed"]),
                    "status": "; ".join(why) if why else t("water.ok")})
    return out
