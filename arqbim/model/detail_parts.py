"""(0.703) What a detail's template adds to the model (docs/ARQSYNTH_AUTODETAILS_AUTOSPEC.md §6A, knowledge
`RuleComponent`) drawn in the detail as a scheme: a frame's seal beads and fixing, a lintel, an outside sill or a
threshold, the roof's insulation, screed to falls, waterproofing, coping and edge flashing, a damp-proof course, a
slab edge's insulation, the waterproofing of a wet room turned up its wall, the tie of a wall to a column or to what
was there.

Where each goes is read from the cut itself — the main wall's faces, the frame's contact with the wall, the roof's
top, the slab's edge — and which side is outside from the building's plan. Each is a scheme: thin, dashed or a
single heavy line, never dimensioned, its label «… — esquema, por especificar»: the program does not choose a
product, a material or a size. A component it cannot place (the model's frame already makes the sill, no frame cut,
nothing on that side) is not drawn and stays written in the notes; one that depends on the project («only if
planned») is never drawn."""

import numpy as np
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import nearest_points, unary_union

FINE = 0.25                     # mm: a scheme's outline
HEAVY = 0.7                     # mm: a membrane, a flashing, a damp-proof course
TEXT = 2.5

DRAWABLE = {                    # junction kind -> the components it knows where to draw
    "window_jamb": ("selagem", "fixacao"),
    "window_head": ("selagem", "verga"),
    "window_sill": ("selagem", "peitoril"),
    "door_threshold": ("selagem", "soleira"),
    "wall_slab_edge": ("ponte_termica",),
    "wall_column": ("ligacao",),
    "new_existing": ("ligacao",),
    "roof_parapet": ("impermeabilizacao", "formacao_pendentes", "isolamento", "capeamento"),
    "roof_edge": ("impermeabilizacao", "rufo", "isolamento"),
    "roof_eaves": ("caleira",),
    "wall_ground": ("corte_capilaridade",),
    "wet_room": ("impermeabilizacao", "banda"),
    "floor_finish": ("junta_periferica",),               # (0.705)
    "wall_finish": ("remate_superior",),
    "false_ceiling": ("suspensao", "perfil_perimetral"),
    "stair_flight": ("revestimento_degraus", "ligacao_laje"),             # (0.708)
    "stair_landing": ("revestimento_degraus",),                           # (0.712)
    "stair_arrival": ("revestimento_degraus", "apoio_chegada"),
    "railing": ("fixacao_guarda",),
    "ramp": ("revestimento_rampa", "remate_arranque"),
}


def drawable(kind, key):
    return key in DRAWABLE.get(kind, ())


class Cut:
    """The detail's cut as the schemes need it, in the drawing (metres, the place at (0, 0)): the main wall's region
    and its layers [(piece, thickness)], the frame's (a window's or door's), the floor slabs', the roof's, the other
    elements' of the junction; `out` the unit vector to the outside (across the wall), `room` to the wet room's
    side; `rect` what is kept of the cut."""

    def __init__(self, kind, rect, wall=None, layers=(), frame=None, slab=None, roof=None, others=(), out=None,
                 room=None, half=0.15, finish=None, main=None, data=None):
        empty = Polygon()
        self.finish = finish if finish is not None else empty  # (0.705) the floor's, wall's or ceiling's finish cut
        self.main = main if main is not None else empty         # (0.708) the stair's, ramp's or guard's own cut
        self.data = dict(data or {})                            #  and its junction's facts (risers, slope…)
        self.kind, self.rect = kind, rect
        self.wall = wall if wall is not None else empty
        self.layers = list(layers)
        self.frame = frame if frame is not None else empty
        self.slab = slab if slab is not None else empty
        self.roof = roof if roof is not None else empty
        self.others = [o for o in others if not o.is_empty]
        self.out = np.array(out if out is not None else (1.0, 0.0), dtype=float)
        self.room = np.array(room if room is not None else -self.out, dtype=float)
        self.half = half
        self.ax = 0 if abs(self.out[0]) >= abs(self.out[1]) else 1

    # (positions across the wall, along `out`; and up / along it)
    def across(self, g, outward=True, toward=None):
        """The extreme of g across: on the outside's side (outward) or the inside's — or toward a unit vector."""
        d = self.out if toward is None else toward
        d = d if outward else -d
        coords = _coords(g)
        if not coords:
            return None
        return max(float(np.dot(c, d)) for c in coords) * float(d[self.ax])

    def pt(self, across, along):
        return np.array((across, along)) if self.ax == 0 else np.array((along, across))

    def along_range(self, g):
        b = g.bounds
        return (b[1], b[3]) if self.ax == 0 else (b[0], b[2])

    def inside_end(self):
        """The rectangle's edge on the inside's side, across."""
        x0, y0, x1, y1 = self.rect
        lo, hi = (x0, x1) if self.ax == 0 else (y0, y1)
        return lo if self.out[self.ax] > 0 else hi


def _coords(g):
    if g is None or g.is_empty:
        return []
    out = []
    for part in getattr(g, "geoms", [g]):
        if hasattr(part, "exterior"):
            out += [np.array(c[:2]) for c in part.exterior.coords]
        else:
            out += [np.array(c[:2]) for c in part.coords]
    return out


# ---------------------------------------------------------------- the shapes

def _line(points, width=HEAVY, style="continuous", closed=False):
    pts = np.array(points, dtype=float)
    return ("line", [(pts, closed)], None, "", pts[0], TEXT, style, width)


def _region(polygon, hatch="diagonal", width=FINE):
    rings = []
    for part in getattr(polygon, "geoms", [polygon]):
        if hasattr(part, "exterior") and part.area > 1e-8:
            rings.append(np.array(part.exterior.coords)[:-1])
    return [("region", [(r, True)], hatch, "", r[0], TEXT, "continuous", width) for r in rings]


def _circle(c, r, n=14):
    return Point(float(c[0]), float(c[1])).buffer(r, quad_segs=n)


def _piece(points, thick=0.006):
    return LineString([tuple(p) for p in points]).buffer(thick)


# ---------------------------------------------------------------- each component: (annotations, its piece) or None

def _contact(cut):
    if cut.frame.is_empty or cut.wall.is_empty:
        return None
    touch = cut.frame.buffer(0.004).intersection(cut.wall.buffer(0.004))
    if touch.is_empty or touch.area < 1e-7:
        p, q = nearest_points(cut.frame, cut.wall)
        if p.distance(q) > 0.05:
            return None
        touch = LineString([p, q]).buffer(0.004)
    return touch


def _seal(cut):
    touch = _contact(cut)
    if touch is None:
        return None
    coords = _coords(touch)
    ends = [max(coords, key=lambda c: float(np.dot(c, cut.out))), min(coords, key=lambda c: float(np.dot(c, cut.out)))]
    beads = [_circle(c, 0.006) for c in ends]
    return sum((_region(b, "solid") for b in beads), []), unary_union(beads).buffer(0.002)


def _fixing(cut):
    touch = _contact(cut)
    if touch is None:
        return None
    c = np.array(touch.centroid.coords[0])
    d = c - np.array(cut.frame.centroid.coords[0])
    d = np.array((np.sign(d[0]), 0.0)) if abs(d[0]) >= abs(d[1]) else np.array((0.0, np.sign(d[1])))
    if not d.any():
        return None
    a, b = c - d * 0.01, c + d * 0.08
    return [_line((a, b), 0.35, "hidden")], _piece((a, b), 0.004)


def _lintel(cut):
    if cut.wall.is_empty or not cut.layers:
        return None
    piece = max(cut.layers, key=lambda pl: pl[1])[0]
    lo = cut.wall.bounds[1]
    block = piece.intersection(box(-50.0, lo, 50.0, lo + 0.20))
    if block.is_empty or block.area < 1e-5:
        return None
    x0, y0, x1, y1 = block.bounds
    ring = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    return [_line(ring, 0.35, "dashed", closed=True)], box(x0, y0, x1, y1)


def _sill(cut):
    if cut.wall.is_empty:
        return None
    top = cut.wall.bounds[3]
    face = cut.across(cut.wall)
    start = cut.across(cut.frame) if not cut.frame.is_empty else 0.0
    o = float(cut.out[cut.ax])
    end = face + o * 0.03
    if (end - start) * o < 0.02:
        return None
    board = Polygon([cut.pt(start, top), cut.pt(end, top), cut.pt(end, top + 0.025), cut.pt(start, top + 0.035)])
    shown = board.difference(cut.frame)
    if shown.is_empty or shown.area < 0.3 * board.area:     # (the model's frame already makes the sill)
        return None
    return _region(shown), shown


def _threshold(cut):
    half = cut.half
    o = float(cut.out[cut.ax])
    y = cut.frame.bounds[1] if not cut.frame.is_empty else 0.0
    board = Polygon([cut.pt(-o * half, y - 0.03), cut.pt(o * (half + 0.03), y - 0.03),
                     cut.pt(o * (half + 0.03), y), cut.pt(-o * half, y)])
    shown = board.difference(cut.frame)
    if shown.is_empty or shown.area < 0.3 * board.area:
        return None
    return _region(shown), shown


def _slab_edge(cut):
    if cut.slab.is_empty:
        return None
    o = float(cut.out[cut.ax])
    edge = cut.across(cut.slab)
    lo, hi = cut.along_range(cut.slab)
    strip = Polygon([cut.pt(edge, lo), cut.pt(edge + o * 0.04, lo), cut.pt(edge + o * 0.04, hi), cut.pt(edge, hi)])
    shown = strip.difference(cut.wall) if not cut.wall.is_empty else strip
    if shown.is_empty or shown.area < 1e-5:
        return None
    return _region(shown), shown


def _tie(cut):
    if cut.wall.is_empty or not cut.others:
        return None
    return _tie_between(cut.wall, unary_union(cut.others))


def _tie_between(a_region, b_region):
    """A zigzag along where two regions meet; None where they do not."""
    touch = a_region.buffer(0.004).intersection(b_region.buffer(0.004))
    if touch.is_empty or touch.area < 1e-7:
        return None
    ring = np.array(touch.minimum_rotated_rectangle.exterior.coords)[:4]
    sides = sorted(((ring[k], ring[(k + 1) % 4]) for k in range(4)), key=lambda s: -np.linalg.norm(s[1] - s[0]))
    a, b = sides[0]
    c = touch.centroid.coords[0]
    mid = (a + b) / 2.0
    a, b = a - mid + c, b - mid + c
    size = float(np.linalg.norm(b - a))
    if size < 0.02:
        return None
    d = (b - a) / size
    q = np.array((-d[1], d[0]))
    k = max(4, int(size / 0.02))
    points = [a + d * size * i / k + q * (0.006 if i % 2 else -0.006) for i in range(k + 1)]
    return [_line(points, 0.35)], _piece(points)


def _roof_parts(cut, wanted):
    """The roof's schemes, stacked as built: insulation, screed to falls, the membrane over them (turned up the
    parapet or down the edge), the coping or the edge flashing."""
    if cut.roof.is_empty or cut.wall.is_empty:
        return {}
    o = float(cut.out[cut.ax])
    top = cut.roof.bounds[3]
    start = cut.inside_end()
    parapet = cut.kind == "roof_parapet"
    stop = cut.across(cut.wall, outward=False) if parapet else max(cut.across(cut.roof), cut.across(cut.wall),
                                                                   key=lambda x: x * o)
    if (stop - start) * o < 0.05:
        return {}
    out = {}
    low = high = top                                    # (the top of what is laid so far: at the inside, at the stop)
    if "isolamento" in wanted:
        ring = (cut.pt(start, low + 0.08), cut.pt(stop, low + 0.08), cut.pt(stop, low), cut.pt(start, low))
        out["isolamento"] = ([_line(ring, FINE, "dashed")], Polygon(ring))      # (open where the cut stops)
        low = high = low + 0.08
    if "formacao_pendentes" in wanted:
        ring = (cut.pt(start, low + 0.08), cut.pt(stop, high + 0.03), cut.pt(stop, high), cut.pt(start, low))
        out["formacao_pendentes"] = ([_line(ring, FINE, "dashed")], Polygon(ring))
        low, high = low + 0.08, high + 0.03
    e = 0.006
    if "impermeabilizacao" in wanted:
        if parapet:
            points = (cut.pt(start, low + e), cut.pt(stop - o * e, high + e), cut.pt(stop - o * e, high + 0.20))
        else:
            points = (cut.pt(start, low + e), cut.pt(stop + o * e, high + e), cut.pt(stop + o * e, high - 0.06))
        out["impermeabilizacao"] = ([_line(points)], _piece(points))
    if parapet and "capeamento" in wanted:
        crest = cut.wall.bounds[3]
        if crest < cut.rect[3] - 1e-3:
            inner, outer = stop, cut.across(cut.wall)
            points = (cut.pt(inner - o * 0.02, crest - 0.06), cut.pt(inner - o * 0.02, crest + 0.015),
                      cut.pt(outer + o * 0.03, crest + 0.005), cut.pt(outer + o * 0.03, crest - 0.08),
                      cut.pt(outer + o * 0.045, crest - 0.09))
            out["capeamento"] = ([_line(points)], _piece(points))
    if not parapet and "rufo" in wanted:
        bottom = cut.roof.bounds[1]
        points = (cut.pt(stop - o * 0.10, high + 0.014), cut.pt(stop + o * 0.025, high + 0.014),
                  cut.pt(stop + o * 0.025, bottom - 0.03), cut.pt(stop + o * 0.04, bottom - 0.045))
        out["rufo"] = ([_line(points)], _piece(points))
    return out


def _gutter(cut):
    if cut.roof.is_empty:
        return None
    coords = _coords(cut.roof)
    p = max(coords, key=lambda c: (round(float(np.dot(c, cut.out)), 4), -c[1]))
    o = float(cut.out[cut.ax])
    x = float(p[cut.ax]) - o * 0.02
    y = float(p[1 - cut.ax])
    points = (cut.pt(x, y - 0.03), cut.pt(x, y - 0.13), cut.pt(x + o * 0.12, y - 0.13), cut.pt(x + o * 0.12, y - 0.03))
    return [_line(points, 0.5)], _piece(points)


def _damp_course(cut):
    if cut.wall.is_empty:
        return None
    y = cut.wall.bounds[1] + 0.01
    a, b = cut.across(cut.wall, outward=False), cut.across(cut.wall)
    points = (cut.pt(a, y), cut.pt(b, y))
    return [_line(points, HEAVY, "dashed")], _piece(points)


def _wet(cut, wanted):
    if cut.wall.is_empty:
        return {}
    r = float(cut.room[cut.ax])
    face = cut.across(cut.wall, toward=cut.room)
    side = cut.slab.intersection(box(*cut.rect)) if not cut.slab.is_empty else cut.slab
    floor = side.bounds[3] if not side.is_empty else 0.0
    x0, _y0, x1, _y1 = cut.rect
    end = x1 if r > 0 else x0
    out = {}
    e = 0.006
    if "impermeabilizacao" in wanted:
        points = (cut.pt(end, floor + e), cut.pt(face + r * e, floor + e), cut.pt(face + r * e, floor + 0.25))
        out["impermeabilizacao"] = ([_line(points)], _piece(points))
    if "banda" in wanted:
        points = (cut.pt(face + r * 0.10, floor + 0.016), cut.pt(face + r * 0.016, floor + 0.016),
                  cut.pt(face + r * 0.016, floor + 0.10))
        out["banda"] = ([_line(points, 0.5)], _piece(points, 0.004))
    return out


def _room_side(cut):
    """(face across, r): the main wall's face on the room's side and the sign toward the room."""
    r = float(cut.room[cut.ax])
    return cut.across(cut.wall, toward=cut.room), r


def _joint(cut):
    """(0.705) The floor's perimeter joint: a narrow strip where the floor finish meets the wall's face."""
    if cut.wall.is_empty or cut.finish.is_empty:
        return None
    face, r = _room_side(cut)
    lo, hi = cut.along_range(cut.finish)
    strip = Polygon([cut.pt(face, lo), cut.pt(face + r * 0.006, lo), cut.pt(face + r * 0.006, hi), cut.pt(face, hi)])
    if strip.intersection(cut.finish.buffer(0.004)).area < 0.3 * strip.area:
        return None                                     # (the floor does not reach this wall)
    return _region(strip, "solid"), strip.buffer(0.002)


def _top_trim(cut):
    """(0.705) A wall covering's top edge trim: a small angle over the covering's top, from the wall's face."""
    if cut.wall.is_empty or cut.finish.is_empty:
        return None
    r = float(cut.room[cut.ax])
    out_face = cut.across(cut.finish, toward=cut.room)                  # (its face, and its back on the wall)
    back = cut.across(cut.finish, toward=-cut.room)
    if out_face is None or back is None or (out_face - back) * r < 0.001:
        return None
    top = cut.along_range(cut.finish)[1]
    points = (cut.pt(back, top + 0.004), cut.pt(out_face + r * 0.004, top + 0.004),
              cut.pt(out_face + r * 0.004, top - 0.025))
    return [_line(points, 0.5)], _piece(points, 0.004)


def _ceiling_parts(cut, wanted):
    """(0.705) A false ceiling's hangers (dashed, up to what is over it) and its perimeter angle at the wall."""
    if cut.wall.is_empty or cut.finish.is_empty:
        return {}
    face, r = _room_side(cut)
    lo, hi = cut.along_range(cut.finish)
    out = {}
    if "suspensao" in wanted:
        over = unary_union([g for g in (cut.slab, cut.roof) if not g.is_empty])
        x0, _y0, x1, _y1 = cut.rect
        end = x1 if r > 0 else x0
        lines, pieces = [], []
        for gap in (0.10, 0.40):
            x = face + r * gap
            if (end - x) * r < 0.02:
                continue
            top = cut.rect[3]
            if not over.is_empty:
                cross = over.intersection(LineString([tuple(cut.pt(x, hi)), tuple(cut.pt(x, top + 5.0))]))
                if not cross.is_empty:
                    top = min(cut.along_range(cross)[0], top)
            if top - hi < 0.02:
                continue
            points = (cut.pt(x, hi + 0.03), cut.pt(x, top))
            lines.append(_line(points, FINE, "dashed"))
            pieces.append(_piece(points, 0.004))
        if lines:
            points = (cut.pt(face + r * 0.03, hi + 0.03), cut.pt(end, hi + 0.03))     # (the grid's carrier)
            lines.append(_line(points, FINE, "dashed"))
            out["suspensao"] = (lines, unary_union(pieces))
    if "perfil_perimetral" in wanted:
        points = (cut.pt(face + r * 0.002, hi + 0.025), cut.pt(face + r * 0.002, lo - 0.002),
                  cut.pt(face + r * 0.03, lo - 0.002))
        out["perfil_perimetral"] = ([_line(points, 0.5)], _piece(points, 0.004))
    return out


def _near(points, g, most=0.05):
    """Whether a scheme drawn from the junction's facts lies on what the model cut (else it is not drawn)."""
    return not g.is_empty and LineString([tuple(p) for p in points]).distance(g) <= most


def _treads_finish(cut):
    """(0.708) The steps' finish: a line just over the treads and in front of the risers, from the facts of the
    stair (its foot at (0, 0), up to the right) — only on a stair whose steps are a slab's (not a steel one's)."""
    if cut.main.is_empty or cut.data.get("stair") != "slab":
        return None
    h = float(cut.data.get("riser") or 0) / 1000.0
    g = float(cut.data.get("going") or 0) / 1000.0
    if h <= 0 or g <= 0:
        return None
    e = 0.015
    if cut.kind in ("stair_landing", "stair_arrival"):
        return _treads_down(cut, h, g, e)
    end = cut.rect[2]
    points = [(-e, 0.0)]
    k = 0
    while k * g - e < end and k < 40:
        points += [(k * g - e, (k + 1) * h + e), ((k + 1) * g - e, (k + 1) * h + e)]
        k += 1
    if not _near(points[:4], cut.main):
        return None
    return [_line(points, 0.5)], _piece(points)


def _treads_down(cut, h, g, e):
    """(0.712) The steps' finish down from a flight's last riser (at (0, 0), the flight coming up from the left):
    over the treads and in front of the risers; at a landing on along the landing, as deep as the model has it."""
    points = []
    if cut.kind == "stair_landing":
        depth = float(cut.data.get("width") or 0) / 100.0
        points.append((min(depth, cut.rect[2]), e))
    points.append((-e, e))
    k = 1
    while -(k - 1) * g > cut.rect[0] and k < 40:
        points += [(-(k - 1) * g - e, -k * h + e), (max(-k * g - e, cut.rect[0]), -k * h + e)]
        k += 1
    if not _near(points[:4], cut.main):
        return None
    return [_line(points, 0.5)], _piece(points)


def _stair_foot(cut):
    """(0.708) The stair's foot on the slab: a zigzag where the two meet."""
    if cut.main.is_empty or cut.slab.is_empty:
        return None
    return _tie_between(cut.main, cut.slab)


def _guard_fixing(cut):
    """(0.708) A guard's fixing: a base plate under its lowest part and two anchors into what it stands on (dashed,
    never sized)."""
    if cut.main.is_empty:
        return None
    support = unary_union([g for g in [cut.slab] + cut.others if not g.is_empty])
    x0, y0, x1, _y1 = cut.main.bounds
    c = (x0 + x1) / 2.0
    if support.is_empty:
        return None
    # (its top under the guard: where the guard's foot is — on a stair's step it is not at the path's level)
    under = support.intersection(box(c - 0.03, y0 - 0.25, c + 0.03, y0 + 0.15))
    if under.is_empty:
        return None
    top = under.bounds[3]
    lines = [_line(((c - 0.05, top + 0.003), (c + 0.05, top + 0.003)), HEAVY)]
    pieces = [_piece(((c - 0.05, top + 0.003), (c + 0.05, top + 0.003)), 0.004)]
    for dx in (-0.025, 0.025):
        points = ((c + dx, top), (c + dx, top - 0.10))
        lines.append(_line(points, 0.35, "hidden"))
        pieces.append(_piece(points, 0.004))
    return lines, unary_union(pieces)


def _ramp_finish(cut):
    """(0.708) The ramp's non-slip finish: a heavy dashed line just over its surface, at its slope."""
    if cut.main.is_empty:
        return None
    slope = float(cut.data.get("slope") or 0.0) / 100.0
    e = 0.012
    end = cut.rect[2]
    points = ((0.0, e), (end, end * slope + e))
    if not _near(points, cut.main):
        return None
    return [_line(points, HEAVY, "dashed")], _piece(points)


def _ramp_start(cut):
    """(0.708) The trim at the ramp's foot: a short mark where it meets the floor."""
    if cut.main.is_empty or not _near(((0.0, -0.01), (0.0, 0.01)), cut.main, 0.03):
        return None
    strip = box(-0.005, -0.03, 0.005, 0.012)
    return _region(strip, "solid"), strip.buffer(0.002)


def draw(cut, keys):
    """{key: (annotations, piece)} of the components `keys` that can be placed in this cut."""
    wanted = [k for k in keys if drawable(cut.kind, k)]
    out = {}
    if cut.kind in ("roof_parapet", "roof_edge"):
        out.update(_roof_parts(cut, wanted))
    elif cut.kind == "wet_room":
        out.update(_wet(cut, wanted))
    elif cut.kind == "false_ceiling":
        out.update(_ceiling_parts(cut, wanted))
    else:
        one = {"selagem": _seal, "fixacao": _fixing, "verga": _lintel, "peitoril": _sill, "soleira": _threshold,
               "ponte_termica": _slab_edge, "ligacao": _tie, "caleira": _gutter, "corte_capilaridade": _damp_course,
               "junta_periferica": _joint, "remate_superior": _top_trim,
               "revestimento_degraus": _treads_finish, "ligacao_laje": _stair_foot,      # (0.708)
               "apoio_chegada": _stair_foot,                                              # (0.712)
               "fixacao_guarda": _guard_fixing, "revestimento_rampa": _ramp_finish, "remate_arranque": _ramp_start}
        for key in wanted:
            fn = one.get(key)
            made = fn(cut) if fn is not None else None
            if made is not None:
                out[key] = made
    keep = box(*cut.rect).buffer(1e-6)
    for key in list(out):                               # (nothing past the kept rectangle)
        anns, piece = out[key]
        if not all(keep.contains(Point(p)) for a in anns for pts, _c in a[1] for p in pts):
            clipped = []
            for a in anns:
                for pts, closed in a[1]:
                    geom = Polygon(pts) if closed and a[0] == "region" else LineString(
                        list(map(tuple, pts)) + ([tuple(pts[0])] if closed else []))
                    inside = geom.intersection(keep)
                    for part in getattr(inside, "geoms", [inside]):
                        if part.is_empty:
                            continue
                        coords = np.array(part.exterior.coords)[:-1] if hasattr(part, "exterior") else \
                            np.array(part.coords)
                        if len(coords) >= 2:
                            clipped.append((a[0], [(coords, a[0] == "region")]) + tuple(a[2:]))
            piece = piece.intersection(keep)
            if not clipped or piece.is_empty:
                del out[key]
                continue
            out[key] = (clipped, piece)
    return out
