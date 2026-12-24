"""(0.732) A network as it is drawn: a Picture — its lines, marks, words and legend, in the drawing's metres — and how it goes on
paper at a scale (`lay_out`): each word where there is room for it, at the size it has on the sheet whatever the scale. The
same on screen, in a PDF, an SVG and a DXF (ui/pdf.py, model/dxf.py), as core/dim_layout.py is for the dimensions.

The lines and signs are those of the Portuguese regulation of water and drains in buildings (DR 23/95, annexes II and XIII):
cold water and drains continuous, hot water and rainwater dash-dot, ventilation dashed; a stack told by a letter and its number
over its diameter; an appliance by its letters. No Qt, no document."""

import math
from dataclasses import dataclass, field, replace

import numpy as np
from shapely import STRtree
from shapely.geometry import LineString, Polygon
from shapely.ops import substring, unary_union

DASHES = {"": None, "dashed": (2.4, 1.2), "dashdot": (5.0, 1.2, 0.7, 1.2), "dashdotdot": (5.0, 1.0, 0.7, 1.0, 0.7, 1.0),
          "hidden": (1.2, 0.9)}                                         # mm on paper
PENS = ((16, 0.25), (25, 0.35), (50, 0.45), (75, 0.60), (110, 0.80))    # a pipe up to so many mm wide is drawn so thick
PEN_ELSE = 1.00
WORD = 2.2                          # mm: a pipe's diameter, an appliance's letters
TAG = 2.4                           # mm: a stack's, a chamber's, a circuit's name
THIN = 0.13                         # mm: a leader, a frame
LETTER = 0.56                       # an average letter's width, of the text's height
DIMS, DIMS_ROOM = 9.0, 5.0           # mm: from what is drawn to its dimensions; the room their figures take beyond that
EYE = 2.3                           # mm: the circle of a wall's letter, of a cut's name (0.753), its radius
RISER = 1.1                         # mm: a stack's circle's radius
DOT = 0.45                          # …of a pipe that goes up or down to an appliance
ARROW = 2.0                         # mm: a flow's arrow head
REACH = (4.5, 7.0, 10.0, 14.0, 19.0, 25.0, 32.0)        # mm from what it tells: where a tag with a leader is tried
TURNS = (45, 135, -45, -135, 0, 180, 90, -90)
WRITTEN = 4.0                       # mm: a pipe shorter than this on paper is not missed when its diameter finds no room
SAME = 45.0                         # mm: the same words are not written twice along pipes nearer than this
HALO = 0.9                          # mm: the white on each side of a line that goes over another
SIGN_ROOM = 0.4                     # mm left clear round a sign
EDGE = 14.0                         # mm round a drawing, for its tags
ROW, COLUMN = 4.2, 62.0             # mm: a line of the legend, and one of its columns at the least
LEGEND_TEXT = 2.2
SAMPLE = 11.0                       # mm: the sample of a line in the legend
BESIDE = 5.0                        # mm between a drawing and a legend beside it
SHEETS = ((392.0, 209.0), (566.0, 332.0), (813.0, 506.0), (1161.0, 753.0))     # mm: what an A3, A2, A1, A0 have for a drawing
NOTE = 2.0
CAD = {1: "#ff0000", 2: "#ffff00", 3: "#00a000", 4: "#00c0c0", 5: "#0000ff", 6: "#ff00ff", 7: "#000000", 8: "#808080", 30: "#ff7f00",
       32: "#a55200", 34: "#804000", 94: "#006000", 150: "#0072c6", 170: "#003a9e", 200: "#7a00cc", 240: "#cc0033"}     # indices of the CAD palette


def cad_colour(colour):
    """The index of the CAD palette nearest to a colour ("#rrggbb")."""
    rgb = [int(colour[k:k + 2], 16) for k in (1, 3, 5)]
    return min(CAD, key=lambda i: sum((a - int(CAD[i][k:k + 2], 16)) ** 2 for a, k in zip(rgb, (1, 3, 5))))


@dataclass
class Style:
    """How a network is drawn."""
    colour: str = "#000000"
    dash: str = ""                      # DASHES' key
    layer: str = "REDES"                # in a CAD file


@dataclass
class Line:
    points: list                        # [(x, y)], the way what it carries goes, when that is known
    style: str
    pen: float = 0.35                   # mm
    flow: bool = False                  # an arrow head on it
    dash: str = None                    # over its style's
    over: bool = False                  # it goes over the lines drawn before it: a gap round it


@dataclass
class Mark:
    """A sign: "dot", "riser" (circle; up, down: it goes on), "box" / "disc" (with its letters), "pump", "chamber" (its real side,
    turned), "in" / "out" (an arrow where the network starts or ends), "stop" (a capped end), "vent" (open to the air), "eye" (0.753: a
    wall's or a cut's letters, looked at the way of its angle; up, down: the cut runs on from it to its left, to its right), or —
    `draw`, mm → (lines, filled polygons) — any other."""
    kind: str
    at: tuple
    style: str
    angle: float = 0.0                  # degrees
    size: float = 0.0                   # m: a chamber's side
    text: str = ""
    up: bool = False
    down: bool = False
    draw: object = None


@dataclass
class Label:
    """Words about something. Along a pipe (`along`: [(a, b)] the pieces of it they may go on, the best first), beside a point, or — a
    tag — with a leader: its first line over the rule, the others under it."""
    lines: tuple
    style: str
    at: tuple = None
    along: list = field(default_factory=list)
    size: float = WORD
    tag: bool = False
    must: bool = False                  # written even where it goes over something
    fixed: bool = False                 # just there: its middle at `at`
    angle: float = 0.0                  # of a fixed one
    off: float = 0.8                    # mm between it and what it is about
    colour: str = ""
    bold: bool = False
    centre: bool = False                # over what it is about, if there is room; beside it else
    inside: float = 0.0                 # m: the side of the square it is about — written in it when it fits there
    clear: float = 0.0                  # m round `at` that is its own sign: a leader starts there
    ring: list = None                   # [points] …the sign's outline, when it is longer than it is wide (0.734)


@dataclass
class Room:
    """A room's name on a plan: in its room, where it is in nothing's way."""
    at: tuple
    name: str
    shape: object                       # shapely, m


@dataclass
class Legend:
    """A line of the legend: its sample — ("line", style, pen, dash) | ("mark", Mark) | ("word", "Br", style) | None — and what it is."""
    sample: tuple
    text: str


@dataclass
class Picture:
    title: str = ""
    styles: dict = field(default_factory=dict)          # {name: Style}
    lines: list = field(default_factory=list)
    marks: list = field(default_factory=list)
    labels: list = field(default_factory=list)          # in the order they are given room
    legend: list = field(default_factory=list)
    notes: list = field(default_factory=list)           # paragraphs under the legend
    rooms: list = field(default_factory=list)           # [Room]
    left_note: str = ""                                 # with {n}: how many words found no room
    north: bool = False
    grey: list = field(default_factory=list)            # [((x, y), (x, y))] of the building, in grey (a scheme's floors)
    grey_words: list = field(default_factory=list)      # [((x, y), text, mm, "left" | "centre")]
    walls: list = field(default_factory=list)           # [points] of the building's cut lines: a tag is put clear of them when it can
    bodies: list = field(default_factory=list)          # (0.753) [((K, 2, 2), style)]: the outlines of the pipes and pieces as they are, thin
    floors: list = field(default_factory=list)          # (0.753) [(x, y, name, height, -1 | 1)]: a storey's mark at the left, or the right, of a drawing
    heads: list = field(default_factory=list)           # (0.753) [(x, y, text)]: what a part of a drawing is, over its top
    chains: list = field(default_factory=list)          # (0.753) [([places], edge, -1 | 1, upright, key)]: strings of dimensions DIMS mm from an edge
    shut: list = field(default_factory=list)            # (0.753) [(x0, y0, x1, y1)] where no word may go: the dimensions are there

    def bounds(self):
        """(x0, y0, x1, y1) of its lines and marks, or None."""
        points = [p for one in self.lines for p in one.points] + [m.at for m in self.marks] + [p for s in self.grey for p in s]
        points += [one.at for one in self.labels if one.fixed]
        if not points:
            return None
        xs, ys = [float(p[0]) for p in points], [float(p[1]) for p in points]
        return min(xs), min(ys), max(xs), max(ys)


@dataclass
class Word:
    at: tuple                           # its middle — its left end, half way up, when align is "left"
    text: str
    size: float                         # mm
    angle: float = 0.0
    colour: str = "#000000"
    bold: bool = False
    layer: str = "REDES"
    align: str = "centre"


@dataclass
class Laid:
    """What goes on paper at one scale, in the drawing's metres; pens and dashes in mm."""
    strokes: list = field(default_factory=list)         # [(points, colour, pen, dash or None, layer, closed)]
    fills: list = field(default_factory=list)           # [(points, colour, layer)]
    halos: list = field(default_factory=list)           # {index of a stroke: ...} drawn just before it: [(index, points, pen)]
    words: list = field(default_factory=list)
    covers: list = field(default_factory=list)          # white under some words: [points]
    left: int = 0                                       # words that found no room


def pen_of(mm, weight=1.0):
    """The pen (mm) of a pipe so many mm wide."""
    return weight * next((pen for most, pen in PENS if mm <= most + 0.5), PEN_ELSE)


def width_of(text, size):
    return LETTER * size * len(text)


def _box(at, w, h, angle=0.0):
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    return Polygon([(at[0] + x * c - y * s, at[1] + x * s + y * c) for x, y in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))])


def _ring(at, r, n=20):
    return [(at[0] + r * math.cos(2 * math.pi * k / n), at[1] + r * math.sin(2 * math.pi * k / n)) for k in range(n)]


def readable(dx, dy):
    """The angle (degrees) of words along (dx, dy), read from below or from the right."""
    angle = math.degrees(math.atan2(dy, dx))
    if angle > 95.0:
        return angle - 180.0
    return angle + 180.0 if angle <= -85.0 else angle


# ---------------------------------------------------------------- the signs

def _sign(mark, mm):
    """(strokes [(points, closed)], fills [points], words [(at, text, size)]) of a mark, in metres."""
    x, y = mark.at
    turn = math.radians(mark.angle)
    c, s = math.cos(turn), math.sin(turn)

    def p(u, v):
        return x + (u * c - v * s) * mm, y + (u * s + v * c) * mm
    if mark.draw is not None:
        lines, solids = mark.draw(mm)
        return [([tuple(map(float, a)), tuple(map(float, b))], False) for a, b in lines], [[tuple(map(float, q)) for q in ring] for ring in solids], []
    if mark.kind == "dot":
        return [], [_ring((x, y), DOT * mm, 12)], []
    if mark.kind == "riser":
        strokes, fills = [(_ring((x, y), RISER * mm), True)], []
        k = math.sqrt(0.5)
        for on, way in ((mark.up, 1.0), (mark.down, -1.0)):    # (it goes on up: an arrow out of it; down: one more, the other way)
            if on:
                a, b = (x + way * k * RISER * mm, y + way * k * RISER * mm), (x + way * k * 4.2 * mm, y + way * k * 4.2 * mm)
                strokes.append(([a, b], False))
                tip, foot = (b, (x + way * k * 2.8 * mm, y + way * k * 2.8 * mm)) if way > 0 else (
                    b, (x + way * k * 2.8 * mm, y + way * k * 2.8 * mm))
                side = (0.45 * k * mm, -0.45 * k * mm)
                fills.append([tip, (foot[0] + side[0], foot[1] + side[1]), (foot[0] - side[0], foot[1] - side[1])])
        return strokes, fills, []
    if mark.kind == "box":
        w = max(5.0, width_of(mark.text, WORD) + 1.6)
        return [([p(-w / 2, -1.6), p(w / 2, -1.6), p(w / 2, 1.6), p(-w / 2, 1.6)], True)], [], [((x, y), mark.text, WORD)]
    if mark.kind == "disc":
        r = max(2.1, (width_of(mark.text, WORD) + 1.2) / 2.0)
        return [(_ring((x, y), r * mm, 28), True)], [], [((x, y), mark.text, WORD)]
    if mark.kind == "pump":
        return [(_ring((x, y), 2.1 * mm, 28), True)], [[p(-1.5, -1.1), p(1.5, -1.1), p(0.0, 1.9)]], []
    if mark.kind == "chamber":
        half = max(mark.size / 2.0, 1.5 * mm) / mm
        return [([p(-half, -half), p(half, -half), p(half, half), p(-half, half)], True)], [], []
    if mark.kind in ("in", "out"):      # (the arrow's tip at the network's end for "in", its foot there for "out")
        tip, foot = (0.0, -3.4) if mark.kind == "in" else (3.4, 0.0)
        return [], [[p(tip, 0.0), p(foot, 1.3), p(foot, -1.3)]], []
    if mark.kind == "eye":
        r = max(EYE, (width_of(mark.text, TAG) + 1.0) / 2.0)
        strokes = [(_ring((x, y), r * mm, 32), True)]
        strokes += [([p(0.0, side * r), p(0.0, side * (r + 7.0))], False) for on, side in ((mark.up, 1.0), (mark.down, -1.0)) if on]
        return strokes, [[p(r + 1.9, 0.0), p(0.72 * r, 0.78 * r), p(0.72 * r, -0.78 * r)]], [((x, y), mark.text, TAG)]
    if mark.kind == "stop":
        return [([p(0.0, -0.9), p(0.0, 0.9)], False)], [], []
    if mark.kind == "vent":
        return [([p(-1.6, 0.0), p(0.0, 1.4), p(1.6, 0.0)], False), ([p(0.0, 0.0), p(0.0, 1.4)], False)], [], []
    if mark.kind == "tap":
        return [([p(-1.0, 0.0), p(1.0, 0.0)], False)], [], []
    if mark.kind == "north":
        return [(_ring((x, y), 4.0 * mm, 32), True)], [[p(0.0, 3.7), p(1.7, -2.5), p(0.0, -1.4), p(-1.7, -2.5)]], [((x, y + 5.6 * mm), "N", 3.2)]
    return [], [], []


def _extent(mark, mm):
    """The room a mark takes."""
    strokes, fills, _words = _sign(mark, mm)
    parts = [Polygon(pts) if closed and len(pts) > 2 else LineString(pts) for pts, closed in strokes if len(pts) > 1]
    parts += [Polygon(ring) for ring in fills if len(ring) > 2]
    return unary_union([p.buffer(SIGN_ROOM * mm) for p in parts]) if parts else None


# ---------------------------------------------------------------- the room there is

class _Room:
    """What is taken on the paper: words and signs, which no word may go over, and lines, which it had better not."""

    def __init__(self, lines, signs, within=None, walls=()):
        self.within = within
        walls = [LineString(pts) for pts in walls if len(pts) > 1]
        self.walls = STRtree(walls) if walls else None
        self.lines = [g for g in lines if g.length > 0]
        self.tree = STRtree(self.lines) if self.lines else None
        self.taken = [(g.bounds, g) for g in signs]
        self.said = []                                  # [(words, x, y)]

    def crosses(self, shape):
        return self.tree is not None and len(self.tree.query(shape, predicate="intersects")) > 0

    def along(self, leader, mm):
        """(0.737) Whether a leader runs on top of a line, instead of over it."""
        near = self.lines and [self.lines[k] for k in self.tree.query(leader, predicate="dwithin", distance=0.2 * mm)]
        return any(leader.intersection(g.buffer(0.2 * mm)).length > 1.0 * mm for g in near)

    def on_wall(self, shape):
        return self.walls is not None and len(self.walls.query(shape, predicate="intersects")) > 0

    def hits(self, shape):
        a0, b0, a1, b1 = shape.bounds
        box = self.within
        if box is not None and (a0 < box[0] or b0 < box[1] or a1 > box[2] or b1 > box[3]):
            return True
        return any(x0 < a1 and a0 < x1 and y0 < b1 and b0 < y1 and shape.intersects(g) for (x0, y0, x1, y1), g in self.taken)

    def take(self, shape):
        self.taken.append((shape.bounds, shape))

    def repeats(self, words, at, reach):
        return any(w == words and math.dist(at, (x, y)) < reach for w, x, y in self.said)


def _along(label, room, mm, again):
    """(where, angle, its box) of words along a pipe, or None."""
    text = label.lines[0]
    w, h = width_of(text, label.size) * mm, label.size * 1.25 * mm
    for a, b in label.along:
        dx, dy = b[0] - a[0], b[1] - a[1]
        long = math.hypot(dx, dy)
        if long < 1e-9 or (long < 0.8 * w and not label.must):
            continue
        n = (-dy / long, dx / long)
        angle = readable(dx, dy)
        out = (label.off * mm + h / 2.0)
        for t in (0.5, 0.34, 0.66, 0.2, 0.8):
            for side in (1.0, -1.0) if (n[1] > 1e-9 or abs(n[1]) <= 1e-9 and n[0] < 0) else (-1.0, 1.0):
                at = (a[0] + dx * t + n[0] * out * side, a[1] + dy * t + n[1] * out * side)
                if not again and room.repeats(text, at, SAME * mm):
                    continue
                shape = _box(at, w, h, angle)
                if not room.hits(shape) and not room.crosses(shape):
                    return at, angle, shape
    return None


def _beside(label, room, mm):
    """(where, its box, whether it goes over a line) of a word by a point."""
    text = label.lines[0]
    w, h = width_of(text, label.size) * mm, label.size * 1.25 * mm
    if label.centre:
        shape = _box(label.at, w, h)
        if not room.hits(shape) and not room.crosses(shape):
            return label.at, shape, False
    for lines_too in (True, False):
        for far in (label.off, label.off + 1.5, label.off + 3.0):
            for turn in (90, -90, 0, 180, 45, 135, -45, -135):
                c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
                at = (label.at[0] + c * (far * mm + w / 2.0), label.at[1] + s * (far * mm + h / 2.0))
                shape = _box(at, w, h)
                if not room.hits(shape) and not (lines_too and room.crosses(shape)):
                    return at, shape, not lines_too
    return None


def _tag(label, room, mm, strict=False):
    """(where its rule is — left end, right end —, the leader's two ends, its box, whether it goes over a line) of a tag. strict: only
    where it goes over nothing."""
    w = (max(width_of(x, label.size) for x in label.lines) + 1.0) * mm
    line = label.size * 1.35 * mm
    below = len(label.lines) - 1
    first, clear = None, max(label.clear, 0.0 if strict else (RISER + SIGN_ROOM + 0.1) * mm)
    own = Polygon(label.ring).buffer((SIGN_ROOM + 0.1) * mm) if label.ring else None
    for lines_too, walls_too in ((True, True), (True, False)) if strict else ((True, True), (True, False), (False, False)):
        for far in REACH if not walls_too else REACH[:4]:
            for turn in TURNS:
                c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
                rim = label.clear
                if own is not None:                         # (as far as its sign goes this way)
                    ray = LineString([label.at, (label.at[0] + c * 99.0, label.at[1] + s * 99.0)]).intersection(own)
                    rim = clear = float(ray.length)
                start = (label.at[0] + c * clear, label.at[1] + s * clear)
                near = (label.at[0] + c * (far * mm + rim), label.at[1] + s * (far * mm + rim))
                left = near[0] - w if c < -0.1 else near[0]     # (0.737: from right over it or under it, its leader is beside the words)
                middle = (left + w / 2.0, near[1] + (line - below * line) / 2.0)
                shape = _box(middle, w, (1 + below) * line)
                spot = ((left, near[1]), (left + w, near[1]), (start, near), shape, not lines_too)
                first = first or spot
                leader = LineString([start, near])
                if room.hits(shape) or lines_too and room.crosses(shape) or walls_too and room.on_wall(shape) or room.hits(leader):
                    continue
                if lines_too and room.along(leader, mm):
                    continue
                return spot
    return first if label.must else None


# ---------------------------------------------------------------- on paper

def lay_out(picture, mm, within=None):
    """The Laid of a Picture at a scale. mm: metres in the drawing for one on paper (0.1 at 1:100). within: (x0, y0, x1, y1) no
    word may go out of."""
    out = Laid()
    styles = picture.styles
    for a, b in picture.grey:
        out.strokes.append(([a, b], "#9a9a9a", THIN, None, "PISOS", False))
    for found, name in picture.bodies:
        out.strokes += [([tuple(a), tuple(b)], styles[name].colour, THIN, None, styles[name].layer + "_PECAS", False) for a, b in np.asarray(found).tolist()]
    for one in picture.lines:
        style = styles[one.style]
        dash = DASHES[one.dash if one.dash is not None else style.dash]
        if one.over:
            shorter = _shorter(one.points, 1.4 * mm)
            if shorter:
                out.halos.append((len(out.strokes), shorter, one.pen + 2 * HALO))
        out.strokes.append((list(one.points), style.colour, one.pen, dash, style.layer, False))
        if one.flow:
            _flow(out, one, style, mm)
    signs = []
    for mark in picture.marks:
        style = styles[mark.style]
        strokes, fills, words = _sign(mark, mm)
        if mark.kind in ("riser", "box", "disc", "pump", "chamber", "eye"):     # (white inside: the pipe stops at it)
            out.covers.append((len(out.strokes), strokes[0][0]))
        out.strokes += [(pts, style.colour, 0.25, None, style.layer, closed) for pts, closed in strokes]
        out.fills += [(ring, style.colour, style.layer) for ring in fills]
        out.words += [Word(at, text, size, 0.0, style.colour, True, style.layer) for at, text, size in words]
        shape = _extent(mark, mm)
        if shape is not None and mark.kind != "dot":
            signs.append(shape)
    signs += [_box(((a + c) / 2.0, (b + d) / 2.0), c - a, d - b) for a, b, c, d in picture.shut]
    lines = [LineString(one.points) for one in picture.lines if len(one.points) > 1]
    lines += [LineString(part) for found, _name in picture.bodies for part in np.asarray(found).tolist()]
    room = _Room(lines, signs, within, picture.walls)
    for x, y, name, height, way in picture.floors:
        wide = max(width_of(name, WORD), width_of(height, WORD), 6.0)
        end, line = x + way * (wide + 1.5) * mm, WORD * 0.85 * mm
        out.strokes.append(([(x, y), (end, y)], "#7a7a7a", THIN, None, "PISOS", False))
        middle = (x + end) / 2.0 + way * 0.4 * mm
        out.words += [Word((middle, y + line), name, WORD, 0.0, "#5a5a5a", False, "PISOS"), Word((middle, y - line), height, WORD, 0.0, "#5a5a5a", False, "PISOS")]
        room.take(_box(((x + end) / 2.0, y), abs(end - x), 4.0 * line))
    for x, y, text in picture.heads:
        out.words.append(Word((x, y + 4.0 * mm), text, WORD, 0.0, "#5a5a5a", False, "PISOS"))
        room.take(_box((x, y + 4.0 * mm), width_of(text, WORD) * mm, 1.2 * WORD * mm))
    for at, text, size, align in picture.grey_words:
        w = width_of(text, size) * mm
        middle = (at[0] + w / 2.0, at[1]) if align == "left" else at
        out.words.append(Word(at, text, size, 0.0, "#5a5a5a", False, "PISOS", align))
        room.take(_box(middle, w, size * 1.2 * mm))
    tags = [x for x in picture.labels if x.tag or x.centre]         # (these first: they have the least choice)
    for label in tags:
        _write(out, label, styles[label.style], room, mm)
    for one in picture.rooms:
        _name_room(out, one, room, mm)
    for label in picture.labels:
        if not (label.tag or label.centre):
            _write(out, label, styles[label.style], room, mm)
    return out


def _name_room(out, one, room, mm):
    """A room's name: the nearest place to its own, in the room, that nothing goes over; else its own."""
    w, h = width_of(one.name, WORD) * mm, WORD * 1.25 * mm
    steps = sorted(((i * 2.0 * mm, j * 2.0 * mm) for i in range(-9, 10) for j in range(-9, 10)), key=lambda s: (round(math.hypot(*s), 6), s))
    best = None
    for dx, dy in steps:
        at = (one.at[0] + dx, one.at[1] + dy)
        shape = _box(at, w, h)
        if room.hits(shape) or not one.shape.contains(shape):
            continue
        best = best or (at, shape)
        if not room.crosses(shape):
            best = (at, shape)
            break
    if best is None:                                    # (a room too small for it: where it always is, if nothing is there)
        best = one.at, _box(one.at, w, h)
        if room.hits(best[1]):
            return
    out.words.append(Word(best[0], one.name, WORD, 0.0, "#6e6e6e", False, "PISOS"))
    room.take(best[1])


def _shorter(points, off):
    """A line without `off` at each end, or None."""
    line = LineString(points)
    if line.length <= 2.5 * off:
        return None
    return list(substring(line, off, line.length - off).coords)


def _flow(out, one, style, mm):
    """An arrow head on the longest piece of a line, if it is long enough to have one."""
    a, b = max(zip(one.points, one.points[1:]), key=lambda s: math.dist(*s))
    long = math.dist(a, b)
    if long < 4.0 * ARROW * mm:
        return
    d = ((b[0] - a[0]) / long, (b[1] - a[1]) / long)
    tip = (a[0] + d[0] * (0.62 * long), a[1] + d[1] * (0.62 * long))
    foot = (tip[0] - d[0] * ARROW * mm, tip[1] - d[1] * ARROW * mm)
    half = (0.32 * ARROW + one.pen / 2.0) * mm
    out.fills.append(([tip, (foot[0] - d[1] * half, foot[1] + d[0] * half), (foot[0] + d[1] * half, foot[1] - d[0] * half)], style.colour,
                      style.layer))


def _write(out, label, style, room, mm):
    colour = label.colour or style.colour
    if label.fixed:
        text = label.lines[0]
        shape = _box(label.at, width_of(text, label.size) * mm, label.size * 1.2 * mm, label.angle)
        if room.crosses(shape):
            out.covers.append((len(out.strokes), list(shape.exterior.coords)[:-1]))
        out.words.append(Word(label.at, text, label.size, label.angle, colour, label.bold, style.layer))
        room.take(shape)
        return
    if label.along:
        found = _along(label, room, mm, False)
        if found is None:
            a, b = label.along[0]
            middle = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
            if not label.must and (math.dist(a, b) < WRITTEN * mm or room.repeats(label.lines[0], middle, SAME * mm)):
                return
            aside = _tag(replace(label, at=middle), room, mm, True)     # (no room along it: with a leader, if there is any near)
            if aside is None:
                out.left += 1
            else:
                _put_tag(out, label, aside, style, room, mm)
                room.said.append((label.lines[0], *middle))
            return
        at, angle, shape = found
        out.words.append(Word(at, label.lines[0], label.size, angle, colour, label.bold, style.layer))
        room.said.append((label.lines[0], *at))
        room.take(shape)
        return
    if label.inside and label.inside >= (max(width_of(x, label.size) for x in label.lines) + 1.0) * mm \
            and label.inside >= label.size * 1.35 * len(label.lines) * mm:
        line = label.size * 1.35 * mm
        for k, text in enumerate(label.lines):
            at = label.at[0], label.at[1] + line * ((len(label.lines) - 1) / 2.0 - k)
            out.words.append(Word(at, text, label.size, 0.0, colour, k == 0, style.layer))
        return
    if label.tag:
        found = _tag(label, room, mm)
        if found is None:
            out.left += 1
            return
        _put_tag(out, label, found, style, room, mm)
        return
    found = _beside(label, room, mm)
    if found is None:
        out.left += 1 if label.must else 0
        return
    at, shape, over = found
    if over:
        out.covers.append((len(out.strokes), list(shape.exterior.coords)[:-1]))
    out.words.append(Word(at, label.lines[0], label.size, 0.0, colour, label.bold, style.layer))
    room.take(shape)


def _put_tag(out, label, found, style, room, mm):
    left, right, leader, shape, over = found
    colour = label.colour or style.colour
    if over:
        out.covers.append((len(out.strokes), list(shape.exterior.coords)[:-1]))
    out.strokes += [(list(leader), colour, THIN, None, style.layer, False), ([left, right], colour, THIN, None, style.layer, False)]
    x, line = (left[0] + right[0]) / 2.0, label.size * 1.35 * mm
    for k, text in enumerate(label.lines):
        y = left[1] + line * 0.55 if k == 0 else left[1] - line * (k - 0.45)
        out.words.append(Word((x, y), text, label.size, 0.0, colour, k == 0 and label.tag, style.layer))
    room.take(shape)


# ---------------------------------------------------------------- the legend

def _wrapped(text, width, size):
    """A paragraph in lines no wider than `width` mm."""
    out, line = [], ""
    for word in text.split():
        longer = (line + " " + word).strip()
        if line and width_of(longer, size) > width:
            out.append(line)
            line = word
        else:
            line = longer
    return out + ([line] if line else [])


def _columns(rows, width):
    """(how many columns, the width of one, mm) the legend has in `width` mm: each as wide as its longest line asks."""
    need = max([COLUMN] + [SAMPLE + 3.0 + width_of(r.text, LEGEND_TEXT) for r in rows]) if rows else COLUMN
    n = max(1, int(width // need))
    return n, width / n


def legend_height(picture, width):
    """mm the legend takes in `width` mm, with its title and its notes."""
    if not picture.legend and not picture.notes:
        return 0.0
    n, _w = _columns(picture.legend, width)
    notes = [line for text in _notes(picture, 1) for line in _wrapped(text, width, NOTE)]
    return 2.0 + ROW * (1 + math.ceil(len(picture.legend) / n)) + NOTE * 1.45 * len(notes) + (1.0 if notes else 0.0)


def _notes(picture, left):
    return list(picture.notes) + ([picture.left_note.format(n=left)] if left and picture.left_note else [])


def legend(picture, corner, width, mm, left=0):
    """The Laid of the legend: `corner` its upper left one (m), `width` in mm. left: how many words found no room."""
    out = Laid()
    if not picture.legend and not picture.notes:
        return out
    x0, y = corner[0], corner[1] - 1.0 * mm
    out.words.append(Word((x0, y - ROW / 2.0 * mm), picture.title, LEGEND_TEXT * 1.15, 0.0, "#000000", True, "LEGENDA", "left"))
    y -= ROW * mm
    n, wide = _columns(picture.legend, width)
    rows = math.ceil(len(picture.legend) / n)
    for k, one in enumerate(picture.legend):
        at = (x0 + (k // rows) * wide * mm, y - (k % rows + 0.5) * ROW * mm)
        _sample(out, picture, one.sample, at, mm)
        out.words.append(Word((at[0] + (SAMPLE + 2.0) * mm, at[1]), one.text, LEGEND_TEXT, 0.0, "#000000", False, "LEGENDA", "left"))
    y -= rows * ROW * mm + 1.0 * mm
    for text in _notes(picture, left):
        for line in _wrapped(text, width, NOTE):
            out.words.append(Word((x0, y - NOTE * 0.7 * mm), line, NOTE, 0.0, "#404040", False, "LEGENDA", "left"))
            y -= NOTE * 1.45 * mm
    return out


def _sample(out, picture, sample, at, mm):
    if sample is None:
        return
    middle = (at[0] + SAMPLE / 2.0 * mm, at[1])
    if sample[0] == "line":
        _what, name, pen, dash = sample
        style = picture.styles[name]
        out.strokes.append(([at, (at[0] + SAMPLE * mm, at[1])], style.colour, pen, DASHES[style.dash if dash is None else dash], style.layer, False))
    elif sample[0] == "word":
        _what, text, name = sample
        out.words.append(Word(middle, text, LEGEND_TEXT, 0.0, picture.styles[name].colour, True, "LEGENDA"))
    elif sample[0] == "mark":
        mark = sample[1]
        style = picture.styles[mark.style]
        here = Mark(mark.kind, middle, mark.style, mark.angle, 0.0, mark.text, mark.up, mark.down, mark.draw)
        if mark.draw is not None:                       # (one that draws itself where it is: drawn there, brought here)
            strokes, fills, words = _sign(mark, mm)
            points = [q for pts, _c in strokes for q in pts] + [q for ring in fills for q in ring]
            if not points:
                return
            cx = (min(q[0] for q in points) + max(q[0] for q in points)) / 2.0
            cy = (min(q[1] for q in points) + max(q[1] for q in points)) / 2.0
            tall = max(max(q[1] for q in points) - min(q[1] for q in points), max(q[0] for q in points) - min(q[0] for q in points), 1e-9)
            k = min(1.0, (ROW - 0.8) * mm / tall)

            def move(q):
                return middle[0] + (q[0] - cx) * k, middle[1] + (q[1] - cy) * k
            strokes, fills = [([move(q) for q in pts], c) for pts, c in strokes], [[move(q) for q in ring] for ring in fills]
        else:
            strokes, fills, words = _sign(here, mm)
        out.strokes += [(pts, style.colour, 0.2, None, style.layer, closed) for pts, closed in strokes]
        out.fills += [(ring, style.colour, style.layer) for ring in fills]
        out.words += [Word(w_at, text, size, 0.0, style.colour, True, "LEGENDA") for w_at, text, size in words]


@dataclass
class Place:
    """Where things go in a drawing's frame, m: the drawing with its tags, and its legend — its upper left corner, its width."""
    inner: tuple
    corner: tuple
    width: float

    def low(self, picture, mm):
        """The height the legend goes down to at a scale."""
        return self.corner[1] - legend_height(picture, self.width / mm) * mm


def frame(picture, box, mm):
    """((x0, y0, x1, y1) the drawing takes with its tags and its legend, its Place). box: (x0, y0, x1, y1) of what is drawn, m. The
    legend is under it — or beside it, when only so the drawing goes on a sheet as small as that."""
    edge = EDGE * mm
    x0, y0, x1, y1 = box[0] - edge, box[1] - edge, box[2] + edge, box[3] + edge
    least = COLUMN * 1.6 * mm
    if x1 - x0 < least:
        middle = (x0 + x1) / 2.0
        x0, x1 = middle - least / 2.0, middle + least / 2.0
    wide, tall = (x1 - x0) / mm, (y1 - y0) / mm
    under = legend_height(picture, wide)
    one = max([COLUMN] + [SAMPLE + 3.0 + width_of(r.text, LEGEND_TEXT) for r in picture.legend])
    aside = next((n * one for n in (1, 2, 3) if legend_height(picture, n * one + 0.01) <= tall), None)
    for most, high in SHEETS if aside and under else ():
        if wide <= most and tall + under <= high:
            break
        if wide + BESIDE + aside <= most and tall <= high:
            return (x0, y0, x1 + (BESIDE + aside + 0.01) * mm, y1), Place((x0, y0, x1, y1), (x1 + BESIDE * mm, y1), (aside + 0.01) * mm)
    return (x0, y0 - under * mm, x1, y1), Place((x0, y0, x1, y1), (x0, y0), x1 - x0)


def on_paper(picture, place, mm):
    """[Laid] of the whole of it — drawing, north and legend — in its Place."""
    main, box = lay_out(picture, mm, place.inner), place.inner
    out = [main, legend(picture, place.corner, place.width / mm, mm, main.left)]
    if picture.north:
        style = "north"
        sign = Picture(styles={style: Style("#000000", "", "NORTE")}, marks=[Mark("north", (box[2] - 6.0 * mm, box[3] - 10.0 * mm), style)])
        out.append(lay_out(sign, mm))
    return out


# ---------------------------------------------------------------- the pipes' axes

def meet(ends):
    """The point where some axes come nearest to one another: ends [(a point of it, its way)], 3D."""
    middle = np.mean([np.asarray(p, float) for p, _d in ends], axis=0)
    left, right = np.eye(3) * 1e-6, middle * 1e-6
    for p, d in ends:
        d = np.asarray(d, float)
        n = float(np.linalg.norm(d))
        if n < 1e-9:
            continue
        across = np.eye(3) - np.outer(d / n, d / n)
        left, right = left + across, right + across @ np.asarray(p, float)
    return tuple(float(v) for v in np.linalg.solve(left, right))


def axes(nodes):
    """{pipe: (its two ends, each drawn on to the middle of the fitting it is joined to)}: the lines of a network with no gaps at its
    fittings. nodes: core/mep/graph's."""
    middles = {}
    for g, node in nodes.items():
        if node.kind != "fitting" or not node.ports:
            continue
        ends = []
        for port in node.ports:
            other = nodes.get(port.to[0]) if port.to else None
            if other is not None and other.kind == "segment" and len(other.ports) == 2:
                ends.append((other.ports[port.to[1]].at, np.subtract(other.ports[1].at, other.ports[0].at)))
        middles[g] = meet(ends) if len(ends) > 1 and _apart(ends) else tuple(np.mean([p.at for p in node.ports], axis=0))
        far = max(math.dist(middles[g], p.at) for p in node.ports)
        if far > 0.60:                                  # (axes that all but run together meet far away: the fitting's own middle)
            middles[g] = tuple(np.mean([p.at for p in node.ports], axis=0))
    out = {}
    for g, node in nodes.items():
        if node.kind == "segment" and len(node.ports) == 2:
            out[g] = tuple(middles.get(p.to[0], p.at) if p.to else p.at for p in node.ports)
    return out, middles


def _apart(ends):
    """Whether some two of these axes are not the same line."""
    ways = [np.asarray(d, float) / max(float(np.linalg.norm(d)), 1e-9) for _p, d in ends]
    return any(abs(float(np.dot(ways[0], w))) < 0.999 for w in ways[1:])
