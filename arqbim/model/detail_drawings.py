"""(0.702) AutoDetails' drawings (docs/ARQSYNTH_AUTODETAILS_AUTOSPEC.md §5): each detail of the project's register
drawn from the model — the model cut through the place the detail stands for (a horizontal section for a wall's
build-up, its corners, a window's jamb; a vertical one across the wall for a sill, a head, a threshold, a slab's edge,
the ground, a roof's edge, parapet or eaves, a wet room), kept to a rectangle round it, with its materials' layers
hatched as the program cuts them everywhere (by layers, «fine»), each layer named with its thickness, a string of
their thicknesses, and the notes of its template: what is still to be specified (seals, fixings, sills — drawn by
none, never dimensioned: the program does not invent a product), how many places it stands for, and that it is
generated, to be reviewed — never approved.

What a template adds to the model (§11 «components»: seals, a lintel, a sill, a membrane, a flashing…) is drawn as a
scheme where the cut shows it goes, never dimensioned, labelled «esquema, por especificar» (0.703,
model/detail_parts.py); one it cannot place stays written in the notes. Each detail's callout is in the plans (the
details cut horizontally, at each place) and in the sections that cross its wall (the details cut vertically) —
`callouts`, 0.703. Like the interior elevations (0.699), each detail is a detail view of a kind of its own («construction_detail»,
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
from . import detail_parts as parts_model
from . import techdoc as td

KIND = "construction_detail"    # a sheet view (a detail view's parent): ref = the register's key
KIND_INDEX = "detail_index"     # (0.704) a sheet view: the register as a table — ref ""
HORIZONTAL = ("wall_type", "wall_wall", "new_existing", "window_jamb", "wall_column")   # when the template says nothing
ON_WALL = ("wet_room", "floor_finish", "wall_finish", "false_ceiling")    # (a room's: cut at its wall, the room aside)
FREE_ON_WALL = ("floor_finish", "wall_finish", "false_ceiling")    # (…cut where nothing else meets that stretch)
TEXT = 2.5                      # mm on paper: a label's and a note's text
ROW = 5.5                       # mm between two labels
NOTE_ROW = 4.5                  # mm between two lines of the notes
LABELS_W = 58.0                 # mm: the labels' column, right of the cut (at least)
CHAR_MM = 1.2                   # mm a character of a label takes, about (its text 2,5 mm high)
PAD = 10.0                      # mm round the cut: the string of thicknesses
NEAR = 2.0                      # m: what is farther than this from the place is not drawn
STATES_DRAWN = ("conceptual", "gerado", "incompleto", "em_revisao", "revisto", "aprovado", "emitido")
NAMED = ("IfcWall", "IfcWallStandardCase", "IfcSlab", "IfcRoof", "IfcColumn", "IfcBeam", "IfcCovering",
         "IfcDoor", "IfcWindow", "IfcPlate", "IfcMember", "IfcFooting", "IfcStair", "IfcRailing",
         "IfcRamp")             # (labelled when cut)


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


def _free_point(reading, wall, lo=None, hi=None):
    """The place along a wall farthest from the other walls that meet it and from its openings: where its build-up
    is drawn alone. (0.705) lo, hi: only between these (along the wall from its start) — a room's stretch of it."""
    from shapely.geometry import Point
    others = [w.band() for w in reading.walls if w.guid != wall.guid and w.storey == wall.storey
              and w.length > 1e-6]
    spans = [(o.s0, o.s1) for o in reading.openings if o.wall == wall.guid]
    lo = 0.0 if lo is None else max(0.0, lo)
    hi = wall.length if hi is None else min(wall.length, hi)
    if hi - lo < 1e-3:
        lo, hi = 0.0, wall.length
    best, best_score = wall.at((lo + hi) / 2.0), -1.0
    for k in range(3, 18):
        s = lo + (hi - lo) * k / 20.0
        p = wall.at(s)
        score = min([b.distance(Point(p)) for b in others] + [max(a - s, s - b, 0.0) for a, b in spans] + [9.0])
        if score > best_score + 1e-6:
            best, best_score = p, score
    return best


def _stretch(reading, junction, wall):
    """(0.705) (lo, hi) along `wall` of what the detail is about: a wall finish's own extent, else its room's
    outline; None when not known."""
    a = np.array(wall.a, dtype=float)
    d = np.array(wall.direction(), dtype=float)
    points = None
    if junction.kind == "wall_finish":
        f = next((f for f in getattr(reading, "finishes", ()) if f.guid == junction.elements[0]), None)
        if f is not None:
            points = [(f.low[0], f.low[1]), (f.high[0], f.high[1])]
    else:
        room = next((r for r in reading.rooms if r.guid == junction.room), None)
        if room is not None and len(room.outline) >= 3:
            points = room.outline
    if not points:
        return None
    s = [float((np.array(p, dtype=float) - a) @ d) for p in points]
    return min(s), max(s)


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
    if junction.kind in FREE_ON_WALL and wall is not None:     # (0.705: the room's stretch of its wall, its free place)
        stretch = _stretch(reading, junction, wall)
        if stretch is not None:
            free = _free_point(reading, wall, *stretch)
            at = np.array((free[0], free[1], at[2]))
    elif junction.kind in ON_WALL and wall is not None:         # (the room's middle onto its wall: the wall's foot)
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
    if kind == "floor_finish":                          # (0.705: the floor's layers, the slab, the skirting)
        return (-(t2 + 0.35), -0.3, t2 + 0.35, 0.25)
    if kind == "wall_finish":                           # (…a covering's top edge)
        return (-(t2 + 0.3), -0.25, t2 + 0.3, 0.2)
    if kind == "false_ceiling":                         # (…the ceiling at the wall, up to what is over it)
        plenum = float(junction.data.get("plenum") or 30) / 100.0
        return (-(t2 + 0.6), -0.2, t2 + 0.6, min(0.8, max(0.25, plenum + 0.15)))
    if kind == "stair_flight":                          # (0.708: the foot, the first four steps)
        going = float(junction.data.get("going") or 280) / 1000.0
        riser = float(junction.data.get("riser") or 175) / 1000.0
        return (-0.5, -0.4, min(1.4, 4.0 * going) + 0.1, min(1.1, 5.0 * riser) + 0.1)
    if kind in ("stair_landing", "stair_arrival"):      # (0.712: the last three steps, the landing or the floor)
        going = float(junction.data.get("going") or 280) / 1000.0
        riser = float(junction.data.get("riser") or 175) / 1000.0
        ahead = min(1.5, float(junction.data.get("width") or 120) / 100.0) + 0.15 \
            if kind == "stair_landing" else 0.6
        return (-min(1.0, 3.0 * going) - 0.1, -min(0.75, 3.0 * riser) - 0.45, ahead, 0.4)
    if kind == "ramp":                                  # (…its foot and the first 1,6 m)
        slope = float(junction.data.get("slope") or 8.0) / 100.0
        return (-0.6, -0.4, 1.6, max(0.35, 1.6 * slope + 0.25))
    if kind == "railing":                               # (…across it, from its support to over its top)
        high = float(junction.data.get("height") or 100) / 100.0
        return (-0.35, -0.35, 0.35, min(1.6, high + 0.12))
    return (-(t2 + 0.1), -0.3, t2 + 0.1, 0.3)           # (a window's head and sill, a door's threshold)


def template_of(group, library):
    return library.templates.get(rq.match(group, library)) if group is not None else None


def _part_name(c):
    return c.name_pt if lang() == "pt" else c.name_en


MOST_ARTICLES = 3


def articles_note(doc, entry):
    """(0.707) The note of a detail's cross reference to the specification book: the articles that specify what it
    draws — «Caderno de encargos: art. 13.01 Caixilharia exterior» once the book is made, else the specifications'
    codes and «caderno de encargos por gerar»; "" when no article lists it."""
    found = td.articles_of_details(doc, lang())
    found = found.get(entry.get("number"), []) if entry else []
    if not found:
        return ""
    more = " …" if len(found) > MOST_ARTICLES else ""
    if td.book_made(doc):
        return t("techdoc.draw.articles", what="; ".join("{} {}".format(n, name) for n, _c, name in
                                                          found[:MOST_ARTICLES]) + more)
    return t("techdoc.draw.specs", what="; ".join("{} {}".format(c, name) for _n, c, name in
                                                   found[:MOST_ARTICLES]) + more)


def memoria_note(doc, entry, library):
    """(0.710) The note of a detail's cross reference to the descriptive report: the section that describes what it
    draws (its category's, numbered as the report numbers them) — and «por gerar» while the report is not made; ""
    when no section of the report describes its category."""
    template = library.templates.get(entry.get("template")) if entry else None
    found = kn.memoria_section(template.category) if template is not None else None
    if found is None:
        return ""
    number, _key, names = found
    what = "{}. {}".format(number, names[0] if lang() == "pt" else names[1])
    return t("techdoc.draw.memoria" if td.memoria_made(doc) else "techdoc.draw.memoria_missing", what=what)


def notes_of(junction, group, entry, library, drawn=None, articles=""):
    """The notes under the detail: what is drawn as a scheme and still to be specified, what is only written, where
    it stands, what it is. drawn: the components drawn (None: those the kind knows where to draw — as many rows as
    the drawing will have, or more). (0.707) articles: the cross reference to the specification book
    (articles_note)."""
    template = template_of(group, library)
    rows = []
    if template is not None and template.components:
        if drawn is None:
            drawn = {c.key for c in template.components if parts_model.drawable(junction.kind, c.key)}
        shown = [_part_name(c) for c in template.components if c.key in drawn]
        written = [_part_name(c) for c in template.components if c.key not in drawn]
        if shown:
            rows.append(t("techdoc.draw.schemes", what="; ".join(shown)))
        if written:
            rows.append(t("techdoc.draw.components", what="; ".join(written)))
    if template is not None and template.requirements:
        rows.append(t("techdoc.draw.requirements", what=" ".join(template.requirements[:2])))
    if articles:                                        # (0.710: and the descriptive report's, a row each)
        rows += articles.split("\n")
    if group is not None:
        rows.append(t("techdoc.draw.places", n=group.count))
    rows.append(t("techdoc.draw.generated"))
    rows.append(t("techdoc.draw.units"))
    return rows


def frame_of(rect, scale, notes=5, labels=LABELS_W):
    """The detail's whole frame: the cut, the string of thicknesses round it, the labels right of it (labels: their
    column's width, mm), the notes under it."""
    x0, y0, x1, y1 = rect
    pad = _paper(PAD, scale)
    return (x0 - pad, y0 - pad - _paper(NOTE_ROW * (notes + 0.5), scale), x1 + _paper(labels, scale), y1 + pad)


def labels_width(texts):
    """(0.705) The labels' column, mm: wide enough for the longest of them (never narrower than LABELS_W)."""
    return max([LABELS_W] + [12.0 + CHAR_MM * len(x) for x in texts])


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
        rows = doc.ifc.material_layers([guid]).get(guid) or ()
        if by_id[guid].ifc_class == "IfcCovering" and any(th for _n, th in rows):     # (0.705: a finish's layers)
            out.append((region, " + ".join("{} {}".format(name, _mm(th)) if th and th >= 0.001 else name
                                           for name, th in rows if name)))     # (a paint: its name only)
            continue
        names = [name for name, _th in rows if name]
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


def _place_facts(drawing, cut, scale):
    """(0.708) The model's own sizes of a stair, a guard, a ramp on its detail (cm, as the layers'): the first step's
    riser and going, the guard's height over its foot, the ramp's slope — read from the model, never chosen here."""
    data, off = cut.data, _paper(6.0, scale)
    if cut.main.is_empty:
        return
    if cut.kind == "stair_flight" and data.get("stair") == "slab":
        h, g = float(data.get("riser") or 0) / 1000.0, float(data.get("going") or 0) / 1000.0
        if h > 0 and g > 0:
            drawing.dims.append((np.array((0.0, 0.0)), np.array((0.0, h)), np.array((-off, 0.0)),
                                 np.array((-off, h)), _cm(h), None, {"chain": "model-riser"}))
            drawing.dims.append((np.array((0.0, h)), np.array((g, h)), np.array((0.0, h + off)),
                                 np.array((g, h + off)), _cm(g), None, {"chain": "model-going"}))
    elif cut.kind in ("stair_landing", "stair_arrival") and data.get("stair") == "slab":
        # (0.712) the last riser and tread under it (the air over that tread takes the riser's line), the landing's
        #  depth along its top — the model's
        h, g = float(data.get("riser") or 0) / 1000.0, float(data.get("going") or 0) / 1000.0
        if h > 0 and g > 0:
            drawing.dims.append((np.array((0.0, -h)), np.array((0.0, 0.0)), np.array((-off, -h)),
                                 np.array((-off, 0.0)), _cm(h), None, {"chain": "model-riser"}))
            drawing.dims.append((np.array((-g, -h)), np.array((0.0, -h)), np.array((-g, off)),
                                 np.array((0.0, off)), _cm(g), None, {"chain": "model-going"}))
        depth = float(data.get("width") or 0) / 100.0
        if cut.kind == "stair_landing" and 0 < depth <= cut.rect[2]:
            drawing.dims.append((np.array((0.0, 0.0)), np.array((depth, 0.0)), np.array((0.0, off)),
                                 np.array((depth, off)), _cm(depth), None, {"chain": "model-landing"}))
    elif cut.kind == "railing":
        high = float(data.get("height") or 0) / 100.0
        x = cut.main.bounds[2]
        if high > 0 and x + off * 1.5 < cut.rect[2]:
            drawing.dims.append((np.array((x, 0.0)), np.array((x, high)), np.array((x + off, 0.0)),
                                 np.array((x + off, high)), _cm(high), None, {"chain": "model-height"}))
    elif cut.kind == "ramp" and data.get("slope") is not None:
        slope = float(data["slope"])
        at = min(0.5, cut.rect[2] * 0.4)
        text = t("techdoc.draw.slope", v="{:.1f}".format(slope).replace(".", decimal_sep()))
        drawing.annotations.append(("text", [], None, text,
                                    np.array((at, at * slope / 100.0 + _paper(5.0, scale))), TEXT, "continuous",
                                    None))


def _place_notes(drawing, notes, rect, scale):
    x0, y0, _x1, _y1 = rect
    pad = _paper(PAD, scale)
    for k, text in enumerate(notes):
        drawing.annotations.append(("text", [], None, text,
                                    np.array((x0 - pad, y0 - pad - _paper(NOTE_ROW * (k + 1), scale))), TEXT,
                                    "continuous", None))


# ---------------------------------------------------------------- the components, drawn as schemes (0.703)

def _filled(reading, storey):
    """The storey's building in plan: its walls' bands and rooms, filled (as junctions.mark_exterior reads it);
    None when its walls close nothing."""
    from shapely.ops import unary_union
    kept = reading.__dict__.setdefault("_dd_filled", {})
    if storey in kept:
        return kept[storey]
    bands = [w.band() for w in reading.walls if w.storey == storey and w.length > 1e-6]
    rooms = []
    for r in reading.rooms:
        if r.storey == storey and len(r.outline) >= 3:
            p = Polygon(r.outline)
            rooms.append(p if p.is_valid else p.buffer(0))
    found = None
    if bands:
        joined = unary_union(bands + rooms)
        found = unary_union([Polygon(p.exterior) for p in getattr(joined, "geoms", [joined])
                             if hasattr(p, "exterior")])
        if found.area < 1.2 * sum(b.area for b in bands):
            found = None
    kept[storey] = found
    return found


def outside_of(reading, wall, at):
    """The plan's unit vector across `wall` toward the outside at the point `at`, None when both sides or neither
    are outside (an inside wall, a lone one)."""
    from shapely.geometry import Point
    filled = _filled(reading, wall.storey)
    if filled is None:
        return None
    d = np.array(wall.direction(), dtype=float)
    n = np.array((-d[1], d[0]))
    off = wall.thickness / 2.0 + 0.05
    sides = [s for s in (1.0, -1.0) if not filled.contains(Point(at[0] + s * n[0] * off, at[1] + s * n[1] * off))]
    return n * sides[0] if len(sides) == 1 else None


def _cut(doc, reading, junction, objects, n, offset, origin, u, v, rect, section):
    """The cut as the components' schemes need it (detail_parts.Cut)."""
    from shapely.ops import unary_union
    keep = box(*rect)
    wall = main_wall(reading, junction)
    slabs = {s.guid: s for s in reading.slabs}
    openings = {o.guid for o in reading.openings}
    regions = {}
    for o in objects:
        region = _region(o, n, offset, origin, u, v)
        if not region.is_empty:
            regions[o.id] = region.intersection(keep)
    main = regions.get(wall.guid) if wall is not None else None
    layers = []
    if wall is not None and main is not None and not main.is_empty:
        element = doc.ifc.by_guid(wall.guid)
        for span in (doc.ifc._layer_spans(element) if element is not None else None) or ():
            band, _gc = _strip(span, origin, u, v)
            if band is not None:
                piece = band.intersection(main)
                if not piece.is_empty and piece.area > 1e-6:
                    layers.append((piece, span[3] - span[2]))
    frame = [regions[g] for g in junction.elements if g in openings and g in regions]
    floor = [r for g, r in regions.items() if g in slabs and not slabs[g].roof]
    roof = [r for g, r in regions.items() if (g in slabs and slabs[g].roof)
            or any(o.id == g and o.ifc_class == "IfcRoof" for o in objects)]
    others = [regions[g] for g in junction.elements[1:] if g in regions and g not in openings
              and (wall is None or g != wall.guid)]
    axis = u if section == "vertical" else v               # (across the wall in the drawing)
    outside = outside_of(reading, wall, origin) if wall is not None else None
    sign = 1.0
    if outside is not None:
        sign = 1.0 if float(outside @ axis[:2]) >= 0 else -1.0
    out = (sign, 0.0) if section == "vertical" else (0.0, sign)
    room = None
    if junction.kind in ON_WALL:
        towards = float((_room_point(reading, junction) - origin[:2]) @ axis[:2])
        r = 1.0 if towards >= 0 else -1.0
        room = (r, 0.0) if section == "vertical" else (0.0, r)
    finish = regions.get(junction.elements[0]) if junction.kind in ON_WALL[1:] else None
    own = regions.get(junction.elements[0]) if junction.kind in ("stair_flight", "stair_landing", "stair_arrival",
                                                                 "ramp", "railing") else None
    return parts_model.Cut(junction.kind, rect, wall=main, layers=layers,
                           frame=unary_union(frame) if frame else None, slab=unary_union(floor) if floor else None,
                           roof=unary_union(roof) if roof else None, others=others, out=out, room=room,
                           half=(wall.thickness / 2.0) if wall is not None else 0.15,
                           finish=finish if finish is not None and not finish.is_empty else None,
                           main=own if own is not None and not own.is_empty else None, data=junction.data)


def _room_point(reading, junction):
    """A point inside the junction's room (plan), else the junction's own place."""
    room = next((r for r in reading.rooms if r.guid == junction.room), None)
    if room is not None and len(room.outline) >= 3:
        plan = Polygon(room.outline)
        plan = plan if plan.is_valid else plan.buffer(0)
        return np.array(plan.representative_point().coords[0], dtype=float)
    return np.array(junction.where[:2], dtype=float)


def _place_parts(drawing, made, template):
    """The schemes drawn, each labelled with its name — [(piece, label)] for the labels' column."""
    labels = []
    names = {c.key: _part_name(c) for c in (template.components if template is not None else ())}
    for key, (annotations, piece) in made.items():
        drawing.annotations.extend(annotations)
        labels.append((piece, t("techdoc.draw.scheme", what=names.get(key, key))))
    return labels


# ---------------------------------------------------------------- where each detail is, in the plans and sections (0.703)

SPREAD = 0.35                   # m: two callouts' heads nearer than this — the later one's rectangle grown by it
ALONG = 0.3                     # m: a callout on an elevation, along its wall each side of the place
ON_FACADES = ("window_head", "window_sill", "door_threshold", "wall_ground", "wall_slab_edge", "roof_edge",
              "roof_parapet", "roof_eaves")          # (the details an elevation calls: what is seen on a façade)


def tag_of(view):
    """A detail's callout text: the number of its register's (DET-ARQ-007 → «007»)."""
    head = (view.name or "").split(" ", 1)[0]
    digits = head.rsplit("-", 1)[-1]
    return digits if digits.isdigit() else head[:3]


def callouts(doc, view, origin, u, v):
    """[(DetailView, (x0, y0, x1, y1))] — the drawn details that stand at places this view shows, each place's
    rectangle in the view's drawing: in a storey's plan the details cut horizontally (a wall's build-up, its corners,
    a window's jamb) at each of their places on that storey; in a named section looking along a wall the details cut
    vertically across that wall, where the section crosses it (a window's sill and head: where it crosses the
    window); (0.704) in an elevation, on the façades it sees, a window's head and sill and a door's threshold at each
    of them, the ground, slab edge and roof edge details once on each wall, at its middle."""
    ours = [d for d in getattr(doc, "details", ()) if tuple(d.parent)[:1] == (KIND,)]
    if not ours or view is None or view[0] not in ("plan", "section", "elevation"):
        return []
    section = None
    look = np.cross(np.asarray(v, dtype=float), np.asarray(u, dtype=float))     # (an elevation's: up × right)
    if view[0] == "section":
        section = next((s for s in doc.sections if s.name == view[1]), None)
        if section is None:
            return []
    reading = td.read(doc)
    library = td.library()
    groups = {g.signature: g for g in reading.groups}
    origin, u, v = (np.asarray(x, dtype=float) for x in (origin, u, v))
    out, seen = [], set()
    for detail in ours:
        group = groups.get(tuple(detail.parent)[1])
        if group is None:
            continue
        cut = section_of(group.first, library)
        if (cut == "horizontal") != (view[0] == "plan"):
            continue
        if view[0] == "elevation" and group.kind not in ON_FACADES:
            continue
        places = group.junctions if group.kind != "wall_type" else group.junctions[:1]
        walls_done = set()
        for junction in places:
            if view[0] == "plan" and junction.storey != view[1]:
                continue
            n, _offset, at, pu, pv = plane(reading, junction, cut)
            x0, y0, x1, y1 = rect_of(reading, junction, cut)
            if cut == "horizontal":
                corners = [at + pu * x + pv * y for x in (x0, x1) for y in (y0, y1)]
            elif view[0] == "elevation":                # (on the façade seen: the place, along its wall)
                wall = main_wall(reading, junction)
                outside = outside_of(reading, wall, junction.where) if wall is not None else None
                if outside is None or float(outside @ look[:2]) > -0.9:
                    continue
                opening = next((o for o in reading.openings if o.guid in junction.elements), None)
                if opening is None:                     # (one along a wall, once on it: at its middle)
                    if wall.guid in walls_done:
                        continue
                    walls_done.add(wall.guid)
                    mid = wall.at(wall.length / 2.0)
                    at = np.array((mid[0], mid[1], at[2]))
                d = np.array((n[0], n[1], 0.0))
                corners = [at + d * s + pv * y for s in (-ALONG, ALONG) for y in (y0, y1)]
            else:                                       # (where the section crosses the detail's wall — its opening's)
                normal = np.asarray(section.normal, dtype=float)
                normal = normal / (np.linalg.norm(normal) or 1.0)
                wall = main_wall(reading, junction)
                if wall is None or abs(float(normal @ n)) < 0.95:
                    continue
                a, d = np.array(wall.a, dtype=float), np.array(wall.direction(), dtype=float)
                point = np.asarray(section.point, dtype=float)
                s = float((point[:2] - a) @ d)
                lo, hi = 0.0, wall.length
                opening = next((o for o in reading.openings if o.guid in junction.elements), None)
                if opening is not None:
                    lo, hi = opening.s0, opening.s1
                if not lo - 1e-6 <= s <= hi + 1e-6:
                    continue
                at = np.array((a[0] + d[0] * s, a[1] + d[1] * s, at[2]))
                corners = [at + pu * x + pv * y for x in (x0, x1) for y in (y0, y1)]
            flat = [((c - origin) @ u, (c - origin) @ v) for c in corners]
            xs, ys = [p[0] for p in flat], [p[1] for p in flat]
            rect = (float(min(xs)), float(min(ys)), float(max(xs)), float(max(ys)))
            if (detail.uid, tuple(round(c, 3) for c in rect)) not in seen:      # (two places on one wall: once)
                seen.add((detail.uid, tuple(round(c, 3) for c in rect)))
                out.append((detail, rect))
    placed = []                                         # (two at one place: the later one's head moved out)
    for k, (detail, (x0, y0, x1, y1)) in enumerate(out):
        grow = 0.0
        while any(abs(x1 + grow - a) < SPREAD and abs(y1 + grow - b) < SPREAD for a, b in placed):
            grow += SPREAD
        placed.append((x1 + grow, y1 + grow))
        out[k] = (detail, (x0 - grow, y0 - grow, x1 + grow, y1 + grow))
    return out


def marks_key(doc):
    """What the drawn details' callouts in a view depend on, for a view's kept marks: None when there are none."""
    if not any(tuple(d.parent)[:1] == (KIND,) for d in getattr(doc, "details", ())):
        return None
    return getattr(doc, "revision", 0)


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
    template = template_of(group, library)
    cut = _cut(doc, reading, junction, objects, n, offset, origin, u, v, rect, section)
    made = parts_model.draw(cut, [c.key for c in template.components] if template is not None else [])
    labels += _place_parts(out, made, template)
    _place_labels(out, labels, rect, scale)
    _place_chain(out, chain, rect, scale)
    _place_facts(out, cut, scale)
    entry = td.state(doc)["details"].get(key) or {}
    articles = "\n".join(x for x in (articles_note(doc, entry), memoria_note(doc, entry, library)) if x)   # (0.710)
    notes = notes_of(junction, group, entry, library, drawn=set(made), articles=articles)
    if len(notes) > len(notes_of(junction, group, entry, library, articles=articles)):   # (one it could not place)
        notes[0:2] = [notes[0] + " " + notes[1]]
    _place_notes(out, notes, rect, scale)
    out.detail_parts = sorted(made)
    out.levels, out.marks, out.callouts = [], [], []
    out.frame = frame_of(rect, scale, len(notes), labels_width(text for _p, text in labels))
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


SHOWN_IN_INDEX = ("conceptual", "gerado", "incompleto", "em_revisao", "revisto", "aprovado", "emitido",
                  "desatualizado")


def sheets_of_details(doc):
    """(0.706) {register key: the name of the sheet its drawing is on} — the details drawn and placed."""
    views = {tuple(d.parent)[1]: d for d in getattr(doc, "details", ()) if tuple(d.parent)[:1] == (KIND,)}
    sheet_of = {p.ref: s.name for s in getattr(doc, "sheets", ()) or () for p in s.views if p.kind == "detail"}
    return {key: sheet_of[view.uid] for key, view in views.items() if view.uid in sheet_of}


def index_table(doc, title=None):
    """(0.704) The register of details as a table for a sheet (drawings.TableDrawing): number, designation, scale,
    the sheet it is drawn on, (0.707) the articles of the specification book that specify it, how many places,
    which storeys, its state — out of date ones too, flagged; archived and
    replaced ones left out. None when the register is empty."""
    from .drawings import TableDrawing
    st = td.state(doc)
    library = td.library()
    entries = [(k, e) for k, e in st["details"].items() if e.get("state") in SHOWN_IN_INDEX]
    if not entries:
        return None
    sheets = sheets_of_details(doc)
    storeys = {g: n for g, n, _z in doc.storeys()}
    articles = td.articles_of_details(doc, lang())      # (0.707) the articles of the specification book
    made = td.book_made(doc)                            #  (its numbers once made; the codes before)
    rows = []
    for key, entry in sorted(entries, key=lambda kv: kv[1]["number"]):
        state = t("techdoc.state." + entry["state"])
        if entry.get("review"):
            state += " — " + t("techdoc.review")
        mine = articles.get(entry["number"], ())
        rows.append([entry["number"], detail_name(entry, library).split(" — ", 1)[-1],
                     "1:{}".format(int(entry.get("scale") or 10)),
                     sheets.get(key, "—"), (("art. " if made else "") + ", ".join(a[0 if made else 1] for a in mine))
                     if mine else "—",
                     str(entry.get("count", 0)),
                     ", ".join(storeys.get(g, "?") for g in entry.get("storeys") or ()) or "—", state])
    header = [t("techdoc.index.col." + c) for c in ("number", "name", "scale", "sheet", "articles", "places",
                                                     "storeys", "state")]
    return TableDrawing(title or t("techdoc.index_title"), header, rows, totals=t("techdoc.index_note"))


def make(doc, paper="A3", template="full"):
    """The details of the register drawn — each a detail view of KIND (made, or its rectangle, name and scale
    brought up to date) — and laid on sheets «Pormenores construtivos 01, 02…», as many on each as fit; one undo
    step. A detail already on a sheet stays where it is. Details out of date or archived are not drawn anew (their
    views stay). (0.709) The schedule of openings on a sheet of its own after them, when the project has doors or
    windows and no sheet shows it. Returns {"details": [uid], "updated": [uid], "sheets": [name], "placed": n,
    "skipped": [number], "index": its sheet or None, "map": its sheet or None}."""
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
        drawn = drawing(doc, key, "")                   # (0.705: its frame as drawn, the labels' column as wide as they)
        rect = drawn.frame if drawn is not None else \
            frame_of(rect_of(reading, junction, section), scale, len(notes_of(junction, group, entry, library)))
        wanted.append((key, detail_name(entry, library), tuple(round(c, 4) for c in rect), scale))
    out = {"details": [], "updated": [], "sheets": [], "placed": 0, "skipped": skipped, "index": None, "map": None}
    if not wanted:
        return out
    have = {tuple(d.parent): d for d in doc.details if tuple(d.parent)[:1] == (KIND,)}
    on_sheets = {p.ref for s in doc.sheets for p in s.views if p.kind == "detail"}
    indexed = any(p.kind == KIND_INDEX for s in doc.sheets for p in s.views)
    unmapped = _openings_unmapped(doc)                  # (0.709) the schedule of openings, on no sheet yet
    todo = not indexed or unmapped or any((KIND, key) not in have or have[(KIND, key)].uid not in on_sheets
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
        if not any(p.kind == KIND_INDEX for s in d.sheets for p in s.views):      # (0.704: the index, first)
            first = next((k for k, s in enumerate(d.sheets) if s in ours), len(d.sheets))
            d.sheets.insert(first, Sheet(t("techdoc.draw.index_sheet"), paper, [Placed(KIND_INDEX, "")],
                                         template=template))
            out["index"] = t("techdoc.draw.index_sheet")
        if unmapped and not any(p.kind == MAP_KIND for s in d.sheets for p in s.views):
            last = max((k for k, s in enumerate(d.sheets) if s in ours), default=len(d.sheets) - 1)
            name = _free_name(d, t("tree.openings"))        # (0.709: after the details, at its own scale)
            d.sheets.insert(last + 1, Sheet(name, paper, [Placed(MAP_KIND, "", MAP_SCALE)], template=template))
            out["map"] = name
        return out
    return doc._views_command(t("techdoc.cmd_draw"), change)


MAP_KIND, MAP_SCALE = "openings", 50     # (0.709) the project's schedule of openings (model/openings_map.py) on a sheet


def _openings_unmapped(doc):
    """(0.709) Whether the project has doors or windows and no sheet shows its schedule of openings."""
    if any(p.kind == MAP_KIND for s in doc.sheets for p in s.views):
        return False
    try:
        return bool(doc.ifc.opening_types_used())
    except RuntimeError:                                # (its IFC still being read)
        return False


def _free_name(doc, name):
    """A sheet's name no other sheet has: `name`, else «name (2)»…"""
    names = {s.name for s in doc.sheets}
    k = 1
    out = name
    while out in names:
        k += 1
        out = "{} ({})".format(name, k)
    return out
