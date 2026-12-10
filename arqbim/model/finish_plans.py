"""(0.690) AutoFinishing's drawings: the finish plan of each storey and the finishes schedule (mapa de acabamentos).

What the finishes are is read from what AutoFinishing made (model/finish.existing: each Revestimento with its stamp —
its room, its role — and its finish now, the architect's change included). Each finish gets a code by where it goes,
as Portuguese finish drawings have them: P (pavimento), Rd (rodapé), R (paredes, the equipment's zones included),
T (teto) — numbered across the project in the finishes' order, so that the same finish has the same code on every
storey and in the schedule.

- The finish plan (a sheet view of its own, kind «finishes», ref: the storey): the storey's plan as drawn on paper,
  each finished room filled with its floor's colour, its tag with its codes under its name and area, and a legend
  of the floors. It is kept as a detail view of that kind (its name, its rectangle and scale), so that it has a name
  on the sheets and in the Project panel.
- The schedule (kind «finish_map»): a row a code — the finish and its thickness (piece and bed), the rooms where it
  goes, the area laid.

Nothing here is written to the IFC: the drawings are made again from the model each time they are drawn.
"""

import numpy as np

from ..core import covering_finishes as cf
from ..core.finish import profiles as pf
from ..core.finish import zones as zn
from ..i18n import decimal_sep, lang, t
from . import finish
from .graphic_rules import PALETTE

KIND_PLAN = "finishes"          # a sheet view (a detail view's parent): the finish plan of the storey `ref`
KIND_MAP = "finish_map"         # a sheet view: the finishes schedule
GROUPS = ("P", "Rd", "R", "T")  # the codes' letters, in a tag's order: floor, skirting, walls, ceiling
GROUP_OF = {pf.FLOOR: "P", pf.SKIRTING: "Rd", pf.WALLS: "R", pf.ABOVE: "R", pf.ZONE: "R", pf.CEILING: "T"}
MARGIN = 2.0                    # m round the storey's drawing in its finish plan's rectangle
SCALE = 100                     # the finish plan's scale on the sheets


def _name(pair):
    return pair[0 if lang() == "pt" else 1] or pair[0]


def _area(value):
    return "{:.2f}".format(float(value)).replace(".", decimal_sep())


def codes(doc, there=None):
    """{(group, finish key): code} of the finishes AutoFinishing laid — «P1», «R2»… — numbered within each group
    in the finishes' order (their key: the same codes whatever the language)."""
    there = finish.existing(doc) if there is None else there
    found = {g: set() for g in GROUPS}
    for made in there.values():
        for m in made:
            group = GROUP_OF.get(m.stamp.get("role"))
            if group and m.finish:
                found[group].add(m.finish)
    return {(g, key): "{}{}".format(g, k + 1) for g in GROUPS for k, key in enumerate(sorted(found[g]))}


def room_codes(doc, there=None, table=None):
    """{room GlobalId: {group: [code…]}} — each finished room's codes, in their order."""
    there = finish.existing(doc) if there is None else there
    table = codes(doc, there) if table is None else table
    out = {}
    for room, made in there.items():
        groups = {}
        for m in made:
            group = GROUP_OF.get(m.stamp.get("role"))
            code = table.get((group, m.finish))
            if code and code not in groups.setdefault(group, []):
                groups[group].append(code)
        out[room] = {g: sorted(v, key=lambda c: int(c[len(g):])) for g, v in groups.items()}
    return out


def tag_words(groups):
    """A room's codes in a line: «P1 · Rd1 · R1, R2 · T1»."""
    return " · ".join(", ".join(groups[g]) for g in GROUPS if groups.get(g))


def floor_colours(table):
    """{floor finish key: colour}: each floor's finish its colour of the graphic rules' palette, in its code's order."""
    floors = sorted((int(code[1:]), key) for (g, key), code in table.items() if g == "P")
    return {key: PALETTE[k % len(PALETTE)] for k, (_n, key) in enumerate(floors)}


def finish_plan(doc, storey, title):
    """The finish plan of `storey` (GlobalId): its plan as drawn on paper, with
    finish_fills [(colour, [(outline, holes)])] — each finished room's floor in its floor's colour —,
    finish_legend (title, [(colour, words)]) — the floors in it —, and each finished room's tag with its codes.
    None when the storey is not there."""
    from . import drawings
    if not any(g == storey for g, _n, _z in doc.storeys()):
        return None
    drawing = drawings.plan(doc, storey, title, links=False)
    there = finish.existing(doc)
    table = codes(doc, there)
    per_room = room_codes(doc, there, table)
    colours = floor_colours(table)
    try:
        infos = doc.ifc.spaces(storey)
    except Exception:                                   # (the IFC still being read)
        infos = []
    fills, used, words = {}, set(), {}
    for info in infos:
        room = info.get("guid")
        groups = per_room.get(room)
        if not groups:
            continue
        words[room] = tag_words(groups)
        floor = next((m.finish for m in there.get(room, ()) if m.stamp.get("role") == pf.FLOOR), None)
        if floor in colours:
            fills.setdefault(colours[floor], []).append(
                (np.asarray(info["outline"], dtype=float), [np.asarray(h, dtype=float) for h in info["holes"]]))
            used.add(floor)
    drawing.finish_fills = list(fills.items())
    rows = [(colours[key], "{} — {}".format(code, finish.finish_name(key)))
            for (g, key), code in sorted(table.items(), key=lambda kv: (kv[0][0], int(kv[1][len(kv[0][0]):])))
            if g == "P" and key in used]
    drawing.finish_legend = (t("finish.plan.legend"), rows) if rows else None
    tags = []                                           # (the rooms' tags: their codes under their area)
    from shapely.geometry import Polygon
    from ..core.rooms import label_point
    for info in infos:
        poly = Polygon(info["outline"], info["holes"])
        if poly.is_empty or not poly.is_valid:
            continue
        area = "{} m²".format(_area(info["area"]))
        extra = words.get(info.get("guid"))
        tags.append((np.array(label_point(poly), dtype=float), info["name"], info["number"],
                     "{} — {}".format(area, extra) if extra else area))
    drawing.rooms = tags
    from .finish_elevations import plan_marks       # (0.699) its rooms' interior elevations: their marks
    drawing.kept_marks = plan_marks(doc, storey)
    return drawing


def schedule(doc, title=None):
    """The finishes schedule — a drawings.TableDrawing: a row a code (its finish and thickness, the rooms
    where it goes, the area laid), the codes in their order; None when nothing was finished."""
    from .drawings import TableDrawing
    there = finish.existing(doc)
    if not there:
        return None
    table = codes(doc, there)
    rooms, areas = {}, {}
    names = {}
    for room, made in there.items():
        info = doc.ifc.space_info(room) or {}
        names[room] = " ".join(x for x in (info.get("number") or "", info.get("name") or "") if x) or "?"
        for m in made:
            code = table.get((GROUP_OF.get(m.stamp.get("role")), m.finish))
            if not code:
                continue
            rooms.setdefault(code, []).append(room)
            try:
                areas[code] = areas.get(code, 0.0) + float(doc.ifc.tiled_face(m.guid)[1].area)
            except Exception:                           # (a covering without its face: not measured)
                pass
    rows = []
    for (g, key), code in sorted(table.items(), key=lambda kv: (GROUPS.index(kv[0][0]), int(kv[1][len(kv[0][0]):]))):
        depth = zn.thickness(key) * 1000.0 if key in cf.FINISHES else 0.0
        thick = "{:.0f} mm".format(depth) if depth >= 0.5 else "—"     # (a paint: no thickness to speak of)
        where = sorted({names[r] for r in rooms.get(code, ())})
        rows.append([code, t("finish.plan.group." + g), finish.finish_name(key), thick, ", ".join(where),
                     _area(areas.get(code, 0.0))])
    header = [t("finish.plan.col." + c) for c in ("code", "where", "finish", "thickness", "rooms", "area")]
    return TableDrawing(title or t("finish.plan.map"), header, rows, totals=t("finish.plan.note"))


# ---------------------------------------------------------------- the sheets

def plan_rect(drawing):
    """(x0, y0, x1, y1) of a finish plan's detail view: its drawing, and a margin round it."""
    lo, hi = drawing.bounds(with_levels=False)
    return (float(lo[0]) - MARGIN, float(lo[1]) - MARGIN, float(hi[0]) + MARGIN, float(hi[1]) + MARGIN)


def plan_name(storey_name):
    return t("finish.plan.name", storey=storey_name)


def sheet_name(storey_name):
    return t("finish.plan.sheet", storey=storey_name)


def make(doc, storeys, paper="A3", template="full"):
    """The finish plans of `storeys` [(GlobalId, name)] and the schedule, on sheets, in one undo step: for each
    storey its finish plan (a detail view of kind «finishes»: made, or its rectangle brought up to date) and a sheet
    with it; a sheet with the schedule. A sheet whose name is there is not made again. Returns {"details": [uid],
    "updated": [uid], "sheets": [name], "already_there": [name]}."""
    from .document import DetailView
    from .sheets import Placed, Sheet
    from . import sheets as sheets_model
    rects = {}
    for guid, name in storeys:
        drawing = finish_plan(doc, guid, plan_name(name))
        if drawing is not None and drawing.bounds(with_levels=False) is not None:
            rects[guid] = plan_rect(drawing)
    out = {"details": [], "updated": [], "sheets": [], "already_there": []}
    if not rects:
        return out
    there = {s.name for s in doc.sheets}
    todo = [g for g, name in storeys if g in rects and (
        sheet_name(name) not in there
        or next((tuple(v.rect) for v in doc.details if tuple(v.parent) == (KIND_PLAN, g)), None) != rects[g])]
    if not todo and t("finish.plan.map") in there:      # (all there as it is: no undo step for nothing)
        out["already_there"] = [sheet_name(n) for g, n in storeys if g in rects] + [t("finish.plan.map")]
        return out
    paper = paper if paper in sheets_model.PAPERS else "A3"
    template = template if template in sheets_model.TEMPLATES else "full"

    def change(d):
        for guid, name in storeys:
            if guid not in rects:
                continue
            detail = next((v for v in d.details if tuple(v.parent) == (KIND_PLAN, guid)), None)
            if detail is None:
                detail = DetailView(plan_name(name), (KIND_PLAN, guid), rects[guid], SCALE)
                d.details.append(detail)
                out["details"].append(detail.uid)
            elif tuple(detail.rect) != rects[guid]:
                detail.rect = rects[guid]
                out["updated"].append(detail.uid)
            sheet = sheet_name(name)
            if sheet in there:
                out["already_there"].append(sheet)
            else:
                d.sheets.append(Sheet(sheet, paper, [Placed("detail", detail.uid, SCALE)], template=template))
                out["sheets"].append(sheet)
        sheet = t("finish.plan.map")
        if sheet in there:
            out["already_there"].append(sheet)
        else:
            d.sheets.append(Sheet(sheet, paper, [Placed(KIND_MAP, "")], template=template))
            out["sheets"].append(sheet)
        return out
    return doc._views_command(t("finish.plan.undo"), change)
