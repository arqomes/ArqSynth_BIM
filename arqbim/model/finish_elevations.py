"""(0.699) AutoFinishing's interior elevations (alçados interiores, docs/ARQSYNTH_AUTOFINISHING.md §4.12): for each
finished room, an elevation of each of its walls, seen from inside — a section through the room's middle looking at
that wall, kept to it (the side walls, the floor and the slab over it cut at its edges) —, with what AutoFinishing
laid on it filled in its code's colour, its codes (R walls, Rd skirting) tagged on it, the heights where its finishes
change dimensioned beside it; and, on the room's sheet, the room's finishes table (its codes: what each is, where it
goes). The walls are lettered A, B, C… round the room, from the one facing south; the room's finish plan gets their
marks.

Like the finish plans (0.690), each elevation is a detail view of a kind of its own («finish_elevation», ref: the
room's GlobalId and its letter), made again from the model each time it is drawn — nothing written to the IFC."""

import math
from dataclasses import dataclass

import numpy as np
from shapely.geometry import Polygon

from ..core.finish import profiles as pf
from ..i18n import decimal_sep, t
from . import finish
from . import finish_plans as fp
from .graphic_rules import PALETTE

KIND = "finish_elevation"       # a sheet view (a detail view's parent): ref «<room GlobalId>:<letter>»
KIND_TABLE = "finish_room"      # a sheet view: a room's finishes table — kind «finish_room:<its GlobalId>», ref "" (so
#                                 that the sheet names it by its own title, as the finishes schedule)
SCALE = 50                      # the interior elevations' scale on the sheets
SIDE = 0.35                     # m: the side walls / the floor / the slab over it, cut, round the wall's elevation
DIMS_OUT = 0.45                 # m: where the heights' dimensions stand, out from the wall's end
DIMS_ROOM = 0.30                # m: room for them beyond that
MIN_WALL = 0.30                 # m: a shorter side has no elevation of its own
TAG_SIZE = 2.5                  # mm: a code's tag
TAG_REACH = 0.30                # m: how far its leader goes
PARALLEL = 0.9995               # |cos| of two sides in a line
ON_LINE = 0.01                  # m
WALL_ROLES = (pf.WALLS, pf.ABOVE, pf.ZONE, pf.SKIRTING)
LOOSE = ("IfcFurniture", "IfcFurnishingElement")    # never cut: one the plane goes through is left out
LOW = 0.25                      # m: a zone this low (a skirting) has its tag under the floor, out of the furniture


@dataclass
class Side:
    """A wall of a room as seen in its interior elevation: from `a` to `b` (2D, the room on the left of a→b, so `b`
    is on the left of one looking at it from inside), into the room `inward`."""
    letter: str
    a: np.ndarray
    b: np.ndarray
    inward: np.ndarray

    @property
    def length(self):
        return float(np.linalg.norm(self.b - self.a))

    @property
    def look(self):
        """The way one looks at it (2D): from the room to the wall."""
        return -self.inward


def _number(value, places=2):
    return "{:.{}f}".format(float(value), places).replace(".", decimal_sep())


def sides(doc, room, info=None):
    """[Side] of a room's walls, lettered round it (as its outline goes, counter-clockwise) from the one that
    faces south (its look the most to the south; a tie: the westmost): the sides in a line with a wall behind them
    one each, those shorter than MIN_WALL, or with no wall, none."""
    from . import covering_targets as ct
    info = doc.ifc.space_info(room) if info is None else info
    if not info or len(info.get("outline") or ()) < 3:
        return []
    ccw = Polygon(info["outline"]).exterior.is_ccw
    found = [(np.asarray(a, dtype=float)[:2], np.asarray(b, dtype=float)[:2], host)
             for _index, a, b, host, _face in ct.room_faces(doc.ifc, info)]
    if not ccw:                                         # (counter-clockwise: the room on the left of a→b)
        found = [(b2, a2, host) for a2, b2, host in reversed(found)]
    runs = []
    for a2, b2, host in found:
        if host is None:
            runs.append(None)
            continue
        d = (b2 - a2) / max(np.linalg.norm(b2 - a2), 1e-12)
        last = runs[-1] if runs else None
        if last is not None and float(d @ last[2]) > PARALLEL and \
                abs(float(np.cross(last[2], a2 - last[0]))) < ON_LINE and np.linalg.norm(a2 - last[1]) < ON_LINE:
            runs[-1] = (last[0], b2, last[2])           # (a wall in a line with the last one: the same elevation)
            continue
        runs.append((a2, b2, d))
    if len(runs) > 1 and runs[0] is not None and runs[-1] is not None:    # (the first in a line with the last)
        first, last = runs[0], runs[-1]
        if float(first[2] @ last[2]) > PARALLEL and np.linalg.norm(first[0] - last[1]) < ON_LINE:
            runs[0] = (last[0], first[1], first[2])
            runs.pop()
    walls = [r for r in runs if r is not None and np.linalg.norm(r[1] - r[0]) >= MIN_WALL]
    if not walls:
        return []

    def facing(r):                                      # (its look, from the room: the right normal of a→b)
        return np.array((r[2][1], -r[2][0]))
    start = min(range(len(walls)), key=lambda k: (round(float(facing(walls[k])[1]), 3),
                                                  float(min(walls[k][0][0], walls[k][1][0]))))
    walls = walls[start:] + walls[:start]
    out = []
    for k, (a, b, d) in enumerate(walls):
        letter = chr(ord("A") + k) if k < 26 else "A{}".format(k - 25)
        out.append(Side(letter, a, b, np.array((-d[1], d[0]))))
    return out


def side_of(doc, room, letter):
    return next((s for s in sides(doc, room) if s.letter == letter), None)


def table_kind(room):
    return "{}:{}".format(KIND_TABLE, room)


def ref_of(room, letter):
    return "{}:{}".format(room, letter)


def parse_ref(ref):
    room, _sep, letter = str(ref).rpartition(":")
    return room, letter


def wall_colours(table):
    """{(group, finish key): colour} of the walls' and skirtings' finishes — the graphic rules' palette, in their
    codes' order (R first, then Rd)."""
    keys = sorted(((g, key) for (g, key) in table if g in ("R", "Rd")),
                  key=lambda gk: (("R", "Rd").index(gk[0]), int(table[gk][len(gk[0]):])))
    return {gk: PALETTE[k % len(PALETTE)] for k, gk in enumerate(keys)}


def _frame(side, level):
    """(origin, look n, right u, up v) of an elevation: its paper's x from the wall's left end (b, seen from
    inside), its y the model's heights."""
    n = np.array((side.look[0], side.look[1], 0.0))
    right = np.cross(n, (0.0, 0.0, 1.0))
    origin = np.array((side.b[0], side.b[1], 0.0))
    return origin, n, right, np.array((0.0, 0.0, 1.0))


def _to2(points, origin, u, v):
    p = np.asarray(points, dtype=float) - origin
    return np.stack((p @ u, p @ v), axis=-1)


def zones_on(doc, room, side, info, there=None):
    """[(Made, outline (N, 2), holes)] of what AutoFinishing laid on a side's wall, in its elevation's frame."""
    there = finish.existing(doc) if there is None else there
    origin, n, u, v = _frame(side, float(info["level"]))
    inward = np.array((side.inward[0], side.inward[1], 0.0))
    a3 = np.array((side.a[0], side.a[1], 0.0))
    out = []
    for m in there.get(room, ()):
        if m.stamp.get("role") not in WALL_ROLES:
            continue
        try:
            matrix, face = doc.ifc.tiled_face(m.guid)
        except Exception:                               # (a covering with no face: not drawn)
            continue
        if face.is_empty:
            continue
        matrix = np.asarray(matrix, dtype=float)
        normal = matrix[:3, 2]
        if abs(float(normal @ inward)) < 0.95 or abs(float((matrix[:3, 3] - a3) @ inward)) > 0.20:
            continue                                    # (another wall's)

        def world(ring):
            c = np.asarray(ring, dtype=float)[:, :2]
            return (matrix @ np.column_stack((c, np.zeros(len(c)), np.ones(len(c)))).T).T[:, :3]
        polys = list(face.geoms) if face.geom_type == "MultiPolygon" else [face]
        for poly in polys:
            ring = _to2(world(list(poly.exterior.coords)[:-1]), origin, u, v)
            if float(ring[:, 0].max()) < -1e-3 or float(ring[:, 0].min()) > side.length + 1e-3:
                continue
            holes = [_to2(world(list(h.coords)[:-1]), origin, u, v) for h in poly.interiors]
            out.append((m, ring, holes))
    return out


def elevation(doc, ref, title):
    """The interior elevation `ref` («room:letter»): the room's section through its middle, looking at that wall,
    kept to it — with
    finish_fills [(colour, [(outline, holes)])] — what AutoFinishing laid on the wall, in its code's colour —,
    its codes' tags (keynotes), and a string of heights beside it: the finished floor, where the finishes change,
    the ceiling. None when the room or the wall is no longer there."""
    from . import drawings
    room, letter = parse_ref(ref)
    info = doc.ifc.space_info(room) if room else None
    if not info:
        return None
    side = side_of(doc, room, letter)
    if side is None:
        return None
    level, height = float(info["level"]), float(info["height"])
    origin, n, u, v = _frame(side, level)
    ring = np.asarray(info["outline"], dtype=float)
    depth = float(np.max((ring - side.a) @ side.inward)) if len(ring) else 1.0
    middle = np.array((side.a[0], side.a[1], 0.0)) + np.array((side.inward[0], side.inward[1], 0.0)) * max(
        depth / 2.0, 0.1)
    offset = float(n @ middle)
    settings = doc.view_settings((KIND, ref))
    lo = ring.min(axis=0) - 1.0
    hi = ring.max(axis=0) + 1.0
    z0, z1 = level - 1.0, level + height + 1.0
    objects = []
    for o in doc.objects.values():                     # (only what is round the room: nothing of the rest is seen)
        if not o.is_bim or not drawings._shown(doc, o, settings):
            continue
        box = o.mesh.bounds()
        if box is None or (box[1][0] < lo[0] or box[0][0] > hi[0] or box[1][1] < lo[1] or box[0][1] > hi[1]
                           or box[1][2] < z0 or box[0][2] > z1):
            continue
        if o.ifc_class in LOOSE:                        # (a bed through the room's middle: not drawn cut in two)
            depths = np.array([float(n @ np.array((x, y, 0.0))) for x in (box[0][0], box[1][0])
                               for y in (box[0][1], box[1][1])])
            if depths.min() < offset < depths.max():
                continue
        objects.append(o)
    drawing = drawings._draw(doc, objects, n, offset, origin, u, v, title, rule=settings.rule,
                             detail=settings.detail, look=drawings.drawn_look(doc, settings),
                             elements=settings.elements)
    drawing.symbols = drawings.opening_signs(doc, objects, n, offset, origin, u, v, drawing._occluders)
    length = side.length
    rect = (-SIDE, level - SIDE, length + SIDE, level + height + SIDE)
    drawings.crop(drawing, rect)
    there = finish.existing(doc)
    table = fp.codes(doc, there)
    colours = wall_colours(table)
    fills, tags, cuts = {}, {}, set()
    for m, outline, holes in zones_on(doc, room, side, info, there):
        group = fp.GROUP_OF.get(m.stamp.get("role"))
        colour = colours.get((group, m.finish))
        if colour is None:
            continue
        fills.setdefault(colour, []).append((outline, holes))
        code = table[(group, m.finish)]
        poly = Polygon(outline, holes).buffer(0)
        if not poly.is_empty and (code not in tags or poly.area > tags[code][1]):
            tags[code] = (poly, poly.area)
        cuts.update((round(float(outline[:, 1].min()), 3), round(float(outline[:, 1].max()), 3)))   # (its foot, its
        #                                                                                              top)
    drawing.finish_fills = list(fills.items())
    drawing.finish_legend = None
    for code, (poly, _area) in sorted(tags.items()):
        at = np.array(poly.representative_point().coords[0])
        low = poly.bounds[3] - poly.bounds[1] < LOW
        tip = at + np.array((TAG_REACH, -(at[1] - level) - SIDE * 0.55 if low else TAG_REACH * 0.6))
        drawing.annotations.append(("keynote", [(np.array((at, tip)), False)], None, code, tip, TAG_SIZE,
                                    "continuous", None))
    x = length + DIMS_OUT                               # (the heights, outside the side wall on the right)
    marks = sorted(cuts) or [level, level + height]     # (from the finished floor to under the ceiling's finish)
    for k, (y0, y1) in enumerate(zip(marks, marks[1:])):
        if y1 - y0 < 0.005:
            continue
        drawing.dims.append((np.array((length, y0)), np.array((length, y1)), np.array((x, y0)), np.array((x, y1)),
                             _number(y1 - y0), None, {"chain": "heights"}))
    drawing.levels, drawing.marks, drawing.callouts = [], [], []
    drawing.frame = (-SIDE, level - SIDE, length + DIMS_OUT + DIMS_ROOM, level + height + SIDE)
    drawing.dim_style = drawings.dims_model.clean_style(getattr(doc, "dim_style", None))
    drawing.graphic_style = drawings.styles_model.clean(getattr(doc, "graphic_style", None))
    return drawing


def room_table(doc, room, title=None):
    """A room's finishes — a drawings.TableDrawing: a row a code of its (P, Rd, R, T), its finish, its thickness,
    the walls where it goes (their letters); None when the room was not finished."""
    from .drawings import TableDrawing
    from ..core import covering_finishes as cf
    from ..core.finish import zones as zn
    there = finish.existing(doc)
    if not there.get(room):
        return None
    info = doc.ifc.space_info(room) or {}
    table = fp.codes(doc, there)
    walls = sides(doc, room, info) if info else []
    where = {}
    for side in walls:
        for m, _o, _h in zones_on(doc, room, side, info, there):
            code = table.get((fp.GROUP_OF.get(m.stamp.get("role")), m.finish))
            if code:
                where.setdefault(code, set()).add(side.letter)
    rows, seen = [], set()
    for m in there[room]:
        group = fp.GROUP_OF.get(m.stamp.get("role"))
        code = table.get((group, m.finish))
        if not code or code in seen:
            continue
        seen.add(code)
        depth = zn.thickness(m.finish) * 1000.0 if m.finish in cf.FINISHES else 0.0
        thick = "{:.0f} mm".format(depth) if depth >= 0.5 else "—"
        letters = ", ".join(sorted(where.get(code, ()))) if group in ("R", "Rd") else t("finish.elev.all_of_it")
        rows.append((fp.GROUPS.index(group), int(code[len(group):]),
                     [code, finish.finish_name(m.finish), thick, letters or "—"]))
    rows.sort(key=lambda r: (r[0], r[1]))
    header = [t("finish.elev.col." + c) for c in ("code", "finish", "thickness", "walls")]
    name = " ".join(x for x in (info.get("number") or "", info.get("name") or "") if x) or "?"
    return TableDrawing(title or t("finish.elev.table", room=name), header, [r[2] for r in rows],
                        totals=t("finish.plan.note"))


def plan_marks(doc, storey):
    """(symbols.Mark) the interior elevations' marks of a storey's rooms that have them (a detail view of KIND):
    each wall's letter in its head, near the room's middle, looking at its wall."""
    from .symbols import Mark
    made = {}
    for d in getattr(doc, "details", ()):
        if tuple(d.parent)[:1] == (KIND,):
            room, letter = parse_ref(d.parent[1])
            made.setdefault(room, set()).add(letter)
    out = []
    for room, letters in made.items():
        info = doc.ifc.space_info(room)
        if not info or info.get("storey") != storey:
            continue
        poly = Polygon(info["outline"]).buffer(0)
        if poly.is_empty:
            continue
        from ..core.rooms import label_point
        centre = np.array(label_point(poly), dtype=float)
        for side in sides(doc, room, info):
            if side.letter not in letters:
                continue
            reach = min(0.6, max(0.25, float(np.min(np.abs((np.asarray(info["outline"]) - centre) @ side.inward)))
                                 / 3.0))
            at = centre + side.look * reach
            out.append(Mark("elevation", side.letter, at, at.copy(), np.asarray(side.look, dtype=float),
                            ref_of(room, side.letter)))
    return out


# ---------------------------------------------------------------- the sheets

def detail_name(room_name, letter):
    return t("finish.elev.name", room=room_name, letter=letter)


def sheet_name(room_name):
    return t("finish.elev.sheet", room=room_name)


def room_name(info):
    return " ".join(x for x in (info.get("number") or "", info.get("name") or "") if x) or "?"


def make(doc, rooms, paper="A3", template="full"):
    """The interior elevations of `rooms` [GlobalId] — those finished by AutoFinishing — on sheets, in one undo step:
    for each room an elevation of each of its walls (a detail view of KIND: made, or its rectangle brought up to
    date; one of a wall no longer there taken away) and a sheet with them and its finishes table. A sheet whose name
    is there is not made again (its elevations made new are put on it). Returns {"details": [uid], "updated": [uid],
    "removed": [uid], "sheets": [name], "already_there": [name], "rooms": {name: [letters]}}."""
    from .document import DetailView
    from .sheets import Placed, Sheet
    from . import sheets as sheets_model
    there = finish.existing(doc)
    wanted = []
    for room in rooms:
        info = doc.ifc.space_info(room)
        if not info or not there.get(room):
            continue
        walls = sides(doc, room, info)
        if not walls:
            continue
        level, height = float(info["level"]), float(info["height"])
        rects = {s.letter: (-SIDE, level - SIDE, s.length + DIMS_OUT + DIMS_ROOM, level + height + SIDE)
                 for s in walls}
        wanted.append((room, room_name(info), rects))
    out = {"details": [], "updated": [], "removed": [], "sheets": [], "already_there": [], "rooms": {}}
    if not wanted:
        return out
    names = {s.name for s in doc.sheets}
    have = {tuple(d.parent): d for d in doc.details if tuple(d.parent)[:1] == (KIND,)}
    todo = False
    for room, name, rects in wanted:
        out["rooms"][name] = sorted(rects)
        mine = {parse_ref(p[1])[1]: d for p, d in have.items() if parse_ref(p[1])[0] == room}
        if sheet_name(name) not in names or set(mine) != set(rects) or \
                any(tuple(mine[k].rect) != rects[k] for k in rects):
            todo = True
    if not todo:
        out["already_there"] = [sheet_name(name) for _r, name, _x in wanted]
        return out
    paper = paper if paper in sheets_model.PAPERS else "A3"
    template = template if template in sheets_model.TEMPLATES else "full"

    def change(d):
        for room, name, rects in wanted:
            sheet = next((s for s in d.sheets if s.name == sheet_name(name)), None)
            placed = []
            for detail in [v for v in d.details if tuple(v.parent)[:1] == (KIND,)
                           and parse_ref(v.parent[1])[0] == room and parse_ref(v.parent[1])[1] not in rects]:
                d.details.remove(detail)                # (a wall no longer there: its elevation goes, and off its sheet)
                out["removed"].append(detail.uid)
                for s in d.sheets:
                    s.views = [p for p in s.views if not (p.kind == "detail" and p.ref == detail.uid)]
            for letter in sorted(rects):
                detail = next((v for v in d.details if tuple(v.parent) == (KIND, ref_of(room, letter))), None)
                if detail is None:
                    detail = DetailView(detail_name(name, letter), (KIND, ref_of(room, letter)), rects[letter], SCALE)
                    d.details.append(detail)
                    out["details"].append(detail.uid)
                    placed.append(detail.uid)
                elif tuple(detail.rect) != rects[letter]:
                    detail.rect = rects[letter]
                    out["updated"].append(detail.uid)
            if sheet is None:
                views = [Placed("detail", v.uid, SCALE) for v in d.details
                         if tuple(v.parent)[:1] == (KIND,) and parse_ref(v.parent[1])[0] == room]
                views.sort(key=lambda p: parse_ref(next(v.parent[1] for v in d.details if v.uid == p.ref))[1])
                d.sheets.append(Sheet(sheet_name(name), paper, views + [Placed(table_kind(room), "")],
                                      template=template))
                out["sheets"].append(sheet_name(name))
            else:
                out["already_there"].append(sheet.name)
                sheet.views[:0] = [Placed("detail", uid, SCALE) for uid in placed]
        return out
    return doc._views_command(t("finish.elev.undo"), change)
