"""(0.702) AutoDetails' drawings (docs/ARQSYNTH_AUTODETAILS_AUTOSPEC.md §5): each detail of the project's register
drawn from the model — the model cut through the place the detail stands for (a horizontal section for a wall's
build-up, its corners, a window's jamb; a vertical one across the wall for a sill, a head, a threshold, a slab's edge,
the ground, a roof's edge, parapet or eaves, a wet room), kept to a rectangle round it, with its materials' layers
hatched as the program cuts them everywhere (by layers, «fine»), each layer named with its thickness, a string of
their thicknesses, and the notes of its template: what is still to be specified (seals, fixings, sills — drawn by
none, never dimensioned: the program does not invent a product), how many places it stands for, and that it is
generated, to be reviewed — never approved.

Nothing is drawn that the model does not have: what a template adds to the model (§11 «components») is written, not
drawn. Like the interior elevations (0.699), each detail is a detail view of a kind of its own («construction_detail»,
ref: the register's key — the construction's signature), made again from the model each time it is drawn: nothing is
written to the IFC. A detail whose construction left the model draws nothing (its view stays, empty, until the
designer deals with it)."""

import numpy as np
from shapely.geometry import LineString, Polygon, box

from ..core import drawing2d
from ..core.techdoc import junctions as jn
from ..core.techdoc import knowledge as kn
from ..core.techdoc import requirements as rq
from ..i18n import decimal_sep, lang, t
from . import techdoc as td

KIND = "construction_detail"    # a sheet view (a detail view's parent): ref = the register's key
HORIZONTAL = ("wall_type", "wall_wall", "new_existing", "window_jamb", "wall_column")   # when the template says nothing
TEXT = 2.5                      # mm on paper: a label's and a note's text
ROW = 5.5                       # mm between two labels
NOTE_ROW = 4.5                  # mm between two lines of the notes
LABELS_W = 58.0                 # mm: the labels' column, right of the cut
PAD = 10.0                      # mm round the cut: the string of thicknesses
NEAR = 2.0                      # m: what is farther than this from the place is not drawn
STATES_DRAWN = ("conceptual", "gerado", "incompleto", "em_revisao", "revisto", "aprovado", "emitido")
NAMED = ("IfcWall", "IfcWallStandardCase", "IfcSlab", "IfcRoof", "IfcColumn", "IfcBeam", "IfcCovering",
         "IfcDoor", "IfcWindow", "IfcPlate", "IfcMember", "IfcFooting", "IfcStair", "IfcRailing")   # (labelled when cut)


def _paper(mm, scale):
    """mm on paper as metres in the drawing at 1:scale."""
    return mm * scale / 1000.0


# ---------------------------------------------------------------- where it is cut

def group_of(reading, key):
    return next((g for g in reading.groups if g.signature == key), None)


def _walls(reading):
    return {w.guid: w for w in reading.walls}


def main_wall(reading, junction):
    walls = _walls(reading)
    return next((walls[e] for e in junction.elements if e in walls), None)


def section_of(junction, library=None):
    """"horizontal" | "vertical": how the detail is cut — its template's, else by its kind."""
    lib = library or td.library()
    template = lib.templates.get(rq.match(jn.Group(junction.kind, junction.signature, junction.exposure,
                                                   [junction]), lib))
    if template is not None and template.section in ("horizontal", "vertical"):
        return template.section
    return "horizontal" if junction.kind in HORIZONTAL else "vertical"


def _free_point(reading, wall):
    """The place along a wall farthest from the other walls that meet it and from its openings: where its build-up
    is drawn alone."""
    from shapely.geometry import Point
    others = [w.band() for w in reading.walls if w.guid != wall.guid and w.storey == wall.storey
              and w.length > 1e-6]
    spans = [(o.s0, o.s1) for o in reading.openings if o.wall == wall.guid]
    best, best_score = wall.at(wall.length / 2.0), -1.0
    for k in range(3, 18):
        s = wall.length * k / 20.0
        p = wall.at(s)
        score = min([b.distance(Point(p)) for b in others] + [max(a - s, s - b, 0.0) for a, b in spans] + [9.0])
        if score > best_score + 1e-6:
            best, best_score = p, score
    return best


def plane(reading, junction, section):
    """(normal, offset, origin, u, v): the plane the detail is cut by and its drawing's axes — the place at (0, 0);
    a horizontal one looking down with the wall along u; a vertical one across the wall, the height up."""
    wall = main_wall(reading, junction)
    d = np.array(wall.direction() if wall is not None else (junction.normal[1], -junction.normal[0]), dtype=float)
    d = d / (np.linalg.norm(d) or 1.0)
    at = np.array(junction.where, dtype=float)
    if junction.kind == "wall_type" and wall is not None:      # (its build-up where nothing meets it)
        free = _free_point(reading, wall)
        at = np.array((free[0], free[1], at[2]))
    if junction.kind == "wet_room" and wall is not None:        # (the room's middle onto its wall: the wall's foot)
        a = np.array(wall.a, dtype=float)
        s = float((at[:2] - a) @ d)
        s = min(max(s, 0.0), wall.length)
        at = np.array((a[0] + d[0] * s, a[1] + d[1] * s, at[2]))
    if section == "horizontal":
        n = np.array((0.0, 0.0, -1.0))
        u = np.array((d[0], d[1], 0.0))
        v = np.array((-d[1], d[0], 0.0))
        return n, float(n @ at), at, u, v
    n = np.array((d[0], d[1], 0.0))
    up = np.array((0.0, 0.0, 1.0))
    u = np.cross(n, up)
    return n, float(n @ at), at, u, up


def rect_of(reading, junction, section):
    """The rectangle (x0, y0, x1, y1), metres about the place, that the detail keeps of the cut."""
    wall = main_wall(reading, junction)
    t2 = (wall.thickness if wall is not None else 0.25) / 2.0
    kind = junction.kind
    if section == "horizontal":
        if kind == "wall_type":
            return (-0.3, -(t2 + 0.08), 0.3, t2 + 0.08)
        if kind == "window_jamb":
            return (-0.45, -(t2 + 0.1), 0.45, t2 + 0.1)
        side = t2 + 0.35
        return (-side, -side, side, side)
    if kind == "roof_parapet":
        high = min(1.6, float(junction.data.get("parapet_height") or 100) / 100.0 + 0.1)
        return (-(t2 + 0.3), -0.4, t2 + 0.3, high)
    if kind == "roof_eaves":
        return (-(t2 + 0.6), -0.4, t2 + 0.6, 0.5)
    if kind == "roof_edge":
        return (-(t2 + 0.3), -0.35, t2 + 0.3, 0.45)
    if kind == "wall_ground":
        return (-(t2 + 0.3), -0.5, t2 + 0.3, 0.35)
    if kind in ("wall_floor", "wall_slab_edge"):
        return (-(t2 + 0.3), -0.35, t2 + 0.3, 0.35)
    if kind == "wet_room":
        return (-(t2 + 0.4), -0.3, t2 + 0.4, 0.35)
    if kind == "shower_drain":
        return (-0.6, -0.35, 0.6, 0.25)
    return (-(t2 + 0.1), -0.3, t2 + 0.1, 0.3)           # (a window's head and sill, a door's threshold)


def notes_of(junction, group, entry, library):
    """The notes under the detail: what is still to be specified, where it stands, what it is."""
    template = library.templates.get(rq.match(group, library)) if group is not None else None
    rows = []
    if template is not None and template.components:
        parts = "; ".join(c.name_pt if lang() == "pt" else c.name_en for c in template.components)
        rows.append(t("techdoc.draw.components", what=parts))
    if template is not None and template.requirements:
        rows.append(t("techdoc.draw.requirements", what=" ".join(template.requirements[:2])))
    if group is not None:
        rows.append(t("techdoc.draw.places", n=group.count))
    rows.append(t("techdoc.draw.generated"))
    rows.append(t("techdoc.draw.units"))
    return rows


def frame_of(rect, scale, notes=5):
    """The detail's whole frame: the cut, the string of thicknesses round it, the labels right of it, the notes
    under it."""
    x0, y0, x1, y1 = rect
    pad = _paper(PAD, scale)
    return (x0 - pad, y0 - pad - _paper(NOTE_ROW * (notes + 0.5), scale), x1 + _paper(LABELS_W, scale), y1 + pad)


# ---------------------------------------------------------------- labels and thicknesses

def _region(obj, n, offset, origin, u, v):
    """What of an element the plane cuts, in the drawing (a shapely geometry; empty: nothing)."""
    rings = drawing2d.loops(drawing2d.cut_segments(obj.mesh.verts, obj.mesh.tris, n, offset))
    if not rings:
        return Polygon()
    flat = drawing2d.oriented([drawing2d.flatten(r, origin, u, v) for r in rings])
    return drawing2d.region(flat)


def _strip(span, origin, u, v):
    """A layer d0 <= normal·p <= d1 as a band in the drawing, None if it lies along the plane."""
    _material, normal, d0, d1 = span[:4]
    normal = np.asarray(normal, dtype=float)
    g = np.array((float(normal @ u), float(normal @ v)))
    size = float(np.linalg.norm(g))
    if size < 0.5:
        return None, None
    c = float(normal @ origin)
    gh = g / size
    mid = gh * (((d0 + d1) / 2.0 - c) / size)
    q = np.array((-gh[1], gh[0]))
    width = (d1 - d0) / size
    band = LineString([mid - q * 20.0, mid + q * 20.0]).buffer(width / 2.0, cap_style=2)
    return band, (g, c)


def _mm(value):
    return "{:.0f} mm".format(value * 1000.0)


def _cm(value):
    text = "{:.1f}".format(value * 100.0).rstrip("0").rstrip(".")
    return text.replace(".", decimal_sep())


def _labels(doc, reading, junction, objects, n, offset, origin, u, v, rect):
    """[(point (2,), text)] — a label for each layer of each element of the place that is cut (its material and
    thickness), for each element of one material its material, for a window or door its frame's system — and the
    main wall's layers' boundaries along the string of thicknesses: (g, c, [d…]) or None."""
    keep = box(*rect)
    walls = _walls(reading)
    openings = {o.guid: o for o in reading.openings}
    out, chain = [], None
    main = main_wall(reading, junction)
    wanted = list(dict.fromkeys(list(junction.elements) + [o.id for o in objects if o.ifc_class in NAMED]))
    by_id = {o.id: o for o in objects}
    for guid in wanted:
        obj = by_id.get(guid)
        if obj is None:
            continue
        region = _region(obj, n, offset, origin, u, v).intersection(keep)
        if region.is_empty or region.area < 1e-5:
            continue
        element = doc.ifc.by_guid(guid)
        spans = doc.ifc._layer_spans(element) if element is not None else None
        if guid in openings:
            o = openings[guid]
            system = kn.SYSTEMS.get(o.system)
            name = system.name(lang()) if system is not None else t("techdoc.draw.frame")
            out.append((region, t("techdoc.draw.frame_of", what=name)))
            continue
        if spans:
            boundaries = []
            for span in spans:
                band, gc = _strip(span, origin, u, v)
                if band is None:
                    continue
                piece = band.intersection(region)
                boundaries += [span[2], span[3]]
                if piece.is_empty or piece.area < 1e-6:
                    continue
                material = span[0]
                name = (getattr(material, "Name", "") or "") if material is not None else ""
                out.append((piece, "{} — {}".format(name or t("techdoc.draw.no_material"), _mm(span[3] - span[2]))))
                if main is not None and guid == main.guid and chain is None:
                    chain = (gc[0], gc[1], [])
            if main is not None and guid == main.guid and chain is not None:
                chain = (chain[0], chain[1], sorted(set(round(b, 5) for b in boundaries)), region.bounds)
            continue
        names = [name for name, _th in (doc.ifc.material_layers([guid]).get(guid) or ()) if name]
        if names:
            out.append((region, ", ".join(dict.fromkeys(names))))
    return out, chain


def _hit(piece, y):
    """The middle of where the line at height y crosses `piece`, None if it does not."""
    x0, _y0, x1, _y1 = piece.bounds
    cut = piece.intersection(LineString([(x0 - 1.0, y), (x1 + 1.0, y)]))
    if cut.is_empty or cut.length < 1e-4:
        return None
    parts = list(getattr(cut, "geoms", [cut]))
    longest = max(parts, key=lambda p: p.length)
    a, b = longest.bounds[0], longest.bounds[2]
    return np.array(((a + b) / 2.0, y))


def _place_labels(drawing, labels, rect, scale):
    """The labels in a column right of the cut, each at the height of what it names, its leader straight across —
    so no two leaders cross. Top to bottom as what they name stands; a label is at least a row under the one
    above; one whose part has no room left at its height gets a leader bent up to its row."""
    _x0, y0, x1, y1 = rect
    step = _paper(ROW, scale)
    labels = sorted(labels, key=lambda pl: (-pl[0].bounds[3], pl[0].bounds[0]))
    row = y1 + step * 0.5
    for piece, text in labels:
        top = min(row - step, piece.bounds[3] - step * 0.15)
        y, point = top, None
        while y >= piece.bounds[1] - 1e-9:
            point = _hit(piece, y)
            if point is not None:
                break
            y -= step * 0.25
        if point is None:                               # (no room at its height: a bent leader)
            y = row - step
            point = np.array(piece.representative_point().coords[0])
        row = y
        elbow = np.array((x1 + _paper(4.0, scale), y))
        end = np.array((x1 + _paper(8.0, scale), y))
        drawing.annotations.append(("text", [(np.array((point, elbow, end)), False)], None, text,
                                    np.array((x1 + _paper(10.0, scale), y - _paper(1.2, scale))), TEXT,
                                    "continuous", None))


def _place_chain(drawing, chain, rect, scale):
    """The main wall's layers' thicknesses, a string of dimensions outside the cut (cm), on the side where the wall
    reaches the rectangle's edge (over a sill's wall, under a head's), else at the wall's end."""
    if chain is None or len(chain) < 4 or len(chain[2]) < 2:
        return
    g, c, values, (rx0, ry0, rx1, ry1) = chain
    x0, y0, x1, y1 = rect
    pad = _paper(PAD, scale)
    if abs(g[0]) >= abs(g[1]):                          # (the layers across the drawing: the string under or over)
        if ry0 <= y0 + 1e-3:
            y, line = y0, y0 - pad * 0.55
        elif ry1 >= y1 - 1e-3:
            y, line = y1, y1 + pad * 0.55
        else:
            y, line = ry0, ry0 - pad * 0.55
        points = [((d - c - g[1] * y) / g[0], y) for d in values]
        points = [p for p in points if x0 - 1e-6 <= p[0] <= x1 + 1e-6]
        ends = [(np.array(p), np.array((p[0], line))) for p in points]
    else:                                               # (the layers up the drawing: the string beside it)
        x = x0 if rx0 <= x0 + 1e-3 else rx0
        line = x - pad * 0.55
        points = [(x, (d - c - g[0] * x) / g[1]) for d in values]
        points = [p for p in points if y0 - 1e-6 <= p[1] <= y1 + 1e-6]
        ends = [(np.array(p), np.array((line, p[1]))) for p in points]
    ends.sort(key=lambda e: (e[0][0], e[0][1]))
    for (p1, l1), (p2, l2) in zip(ends, ends[1:]):
        size = float(np.linalg.norm(p2 - p1))
        if size < 0.002:
            continue
        drawing.dims.append((p1, p2, l1, l2, _cm(size), None, {"chain": "layers"}))


def _place_notes(drawing, notes, rect, scale):
    x0, y0, _x1, _y1 = rect
    pad = _paper(PAD, scale)
    for k, text in enumerate(notes):
        drawing.annotations.append(("text", [], None, text,
                                    np.array((x0 - pad, y0 - pad - _paper(NOTE_ROW * (k + 1), scale))), TEXT,
                                    "continuous", None))


# ---------------------------------------------------------------- the drawing

def scale_of(doc, key, default=10):
    entry = td.state(doc)["details"].get(key) or {}
    try:
        return int(entry.get("scale") or default)
    except (TypeError, ValueError):
        return default


def drawing(doc, key, title):
    """The detail `key` (the register's) drawn from the model, as drawings.Drawing (metres, the place at (0, 0));
    None when its construction is no longer in the model."""
    from . import drawings
    reading = td.read(doc)
    group = group_of(reading, key)
    if group is None:
        return None
    library = td.library()
    junction = group.first
    section = section_of(junction, library)
    n, offset, origin, u, v = plane(reading, junction, section)
    rect = rect_of(reading, junction, section)
    scale = scale_of(doc, key)
    settings = doc.view_settings((KIND, key))
    lo, hi = origin - NEAR, origin + NEAR
    objects = []
    for o in doc.objects.values():                      # (only what is round the place)
        if not o.is_bim or not drawings._shown(doc, o, settings):
            continue
        b = o.mesh.bounds()
        if b is None or np.any(b[1] < lo) or np.any(b[0] > hi):
            continue
        objects.append(o)
    out = drawings._draw(doc, objects, n, offset, origin, u, v, title, detail="fine",
                         look=drawings.drawn_look(doc, settings), elements=settings.elements)
    drawings.crop(out, rect)
    labels, chain = _labels(doc, reading, junction, objects, n, offset, origin, u, v, rect)
    _place_labels(out, labels, rect, scale)
    _place_chain(out, chain, rect, scale)
    entry = td.state(doc)["details"].get(key) or {}
    notes = notes_of(junction, group, entry, library)
    _place_notes(out, notes, rect, scale)
    out.levels, out.marks, out.callouts = [], [], []
    out.frame = frame_of(rect, scale, len(notes))
    out.dim_style = drawings.dims_model.clean_style(getattr(doc, "dim_style", None))
    out.graphic_style = drawings.styles_model.clean(getattr(doc, "graphic_style", None))
    out.detail_labels = [a[3] for a in out.annotations if a[0] == "text" and a[1]]
    return out


# ---------------------------------------------------------------- the sheets

def detail_name(entry, library):
    template = library.templates.get(entry.get("template") or "")
    what = template.name(lang()) if template is not None else t("techdoc.kind." + entry.get("kind", ""))
    variant = int(entry.get("variant") or 0)
    return "{} — {}{}".format(entry["number"], what, " " + t("techdoc.variant", n=variant + 1) if variant else "")


def _frame_size(rect, scale):
    """(w, h) mm on paper of a detail's frame, its label under it."""
    from . import sheets as sheets_model
    x0, y0, x1, y1 = rect
    return sheets_model._size_at((x1 - x0, y1 - y0), scale)


def sheet_name(k):
    return "{} {:02d}".format(t("techdoc.draw.sheet"), k)


def make(doc, paper="A3", template="full"):
    """The details of the register drawn — each a detail view of KIND (made, or its rectangle, name and scale
    brought up to date) — and laid on sheets «Pormenores construtivos 01, 02…», as many on each as fit; one undo
    step. A detail already on a sheet stays where it is. Details out of date or archived are not drawn anew (their
    views stay). Returns {"details": [uid], "updated": [uid], "sheets": [name], "placed": n, "skipped": [number]}."""
    from . import sheets as sheets_model
    from .document import DetailView
    from .sheets import Placed, Sheet
    reading = td.read(doc)
    library = td.library()
    st = td.state(doc)
    wanted, skipped = [], []
    for key, entry in sorted(st["details"].items(), key=lambda kv: kv[1]["number"]):
        if entry.get("state") not in STATES_DRAWN:
            continue
        group = group_of(reading, key)
        if group is None:
            skipped.append(entry["number"])
            continue
        junction = group.first
        section = section_of(junction, library)
        scale = int(entry.get("scale") or 10)
        rect = frame_of(rect_of(reading, junction, section), scale, len(notes_of(junction, group, entry, library)))
        wanted.append((key, detail_name(entry, library), tuple(round(c, 4) for c in rect), scale))
    out = {"details": [], "updated": [], "sheets": [], "placed": 0, "skipped": skipped}
    if not wanted:
        return out
    have = {tuple(d.parent): d for d in doc.details if tuple(d.parent)[:1] == (KIND,)}
    on_sheets = {p.ref for s in doc.sheets for p in s.views if p.kind == "detail"}
    todo = any((KIND, key) not in have or have[(KIND, key)].uid not in on_sheets
               or tuple(have[(KIND, key)].rect) != rect or have[(KIND, key)].name != name
               or have[(KIND, key)].scale != scale for key, name, rect, scale in wanted)
    if not todo:
        return out
    paper = paper if paper in sheets_model.PAPERS else "A3"
    template = template if template in sheets_model.TEMPLATES else "full"
    _left, _top, width, height = sheets_model.drawing_area(paper, template)

    def fits(sizes):
        _rows, (w, h) = sheets_model._shelves(list(enumerate(sizes)), width)
        return w <= width + 1e-6 and h <= height + 1e-6

    def change(d):
        placed_uids = {p.ref for s in d.sheets for p in s.views if p.kind == "detail"}
        new = []
        for key, name, rect, scale in wanted:
            view = next((x for x in d.details if tuple(x.parent) == (KIND, key)), None)
            if view is None:
                view = DetailView(name, (KIND, key), rect, scale)
                d.details.append(view)
                out["details"].append(view.uid)
            elif (tuple(view.rect), view.name, view.scale) != (rect, name, scale):
                view.rect, view.name, view.scale = rect, name, scale
                out["updated"].append(view.uid)
                for s in d.sheets:                      # (its scale on the sheets follows)
                    for p in s.views:
                        if p.kind == "detail" and p.ref == view.uid:
                            p.scale = scale
            if view.uid not in placed_uids:
                new.append(view)
        ours = [s for s in d.sheets if s.name.startswith(t("techdoc.draw.sheet") + " ")]
        numbers = [int(s.name.rsplit(" ", 1)[1]) for s in ours if s.name.rsplit(" ", 1)[1].isdigit()]
        for view in new:
            size = _frame_size(view.rect, view.scale)
            home = None
            for sheet in ours:                          # (the first of its sheets it fits on, with what is there)
                if sheet.paper != paper or any(p.kind != "detail" or p.at is not None for p in sheet.views):
                    continue
                sizes = [_frame_size(x.rect, x.scale) for p in sheet.views for x in d.details if x.uid == p.ref]
                if fits(sizes + [size]):
                    home = sheet
                    break
            if home is not None:
                home.views.append(Placed("detail", view.uid, view.scale))
                out["placed"] += 1
                continue
            k = max(numbers, default=0) + 1
            numbers.append(k)
            sheet = Sheet(sheet_name(k), paper, [Placed("detail", view.uid, view.scale)], template=template)
            d.sheets.append(sheet)
            ours.append(sheet)
            out["sheets"].append(sheet.name)
            out["placed"] += 1
        return out
    return doc._views_command(t("techdoc.cmd_draw"), change)
