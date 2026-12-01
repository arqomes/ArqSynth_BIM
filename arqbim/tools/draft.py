"""2D drawing in the views (0.120, Phase 5 step 1): in a plan, a section or an elevation, a line, a polyline, a
rectangle, a circle, an arc, a region with a hatch or a text — drawn on the view's paper (the inferences work:
a wall's corner, the end of a line drawn before…) and kept with that view only, as its dimensions are. Tab
changes what is drawn.

  line       two clicks (or the length typed after the first)
  polyline   clicks; Enter ends it (a click on its first point closes it)
  rectangle  two opposite corners (or "a;b" typed after the first)
  circle     its centre, then a point on it (or the radius typed)
  arc        its start, its end, then a point it passes through
  region     its corners; Enter or a click on the first one closes it — hatched on paper
  text       a click where it starts, then the words typed and Enter
  spot       a click: the height there, always the model's (0.156)"""

import numpy as np

from ..core import outline_loops, outline_shapes
from ..core.sketch_geometry import ray_plane
from ..core.units import format_length, parse_lengths
from ..i18n import decimal_sep, t
from ..model import annotations as notes2d
from ..model import graphic_styles as styles_model
from ..render.viewport import PREVIEW
from .base import LEFT, RIGHT, SNAPPABLE, Option, show_snap
from .bim_draw import _PointTool

CLOSE_PX = 10                    # pixels: a click this near the first point closes a polyline / region
REGION_OUTLINES = ("poly", "rect", "circle", "poly_in", "poly_out", "ellipse", "pick")   # (0.456) a region's outline
REGION_CENTRED = ("circle", "poly_in", "poly_out", "ellipse")
REGION_ROUNDED = ("poly", "rect", "poly_in", "poly_out", "pick")
TEXT_SIZES = (1.8, 2.5, 3.5, 5.0)   # mm on paper
NEEDED = {"line": 2, "rectangle": 2, "circle": 2, "arc": 3, "text": 1, "spot": 1, "level": 1,   # points that end it
          "keynote": 2}


def _fmt(v):
    return format_length(v, decimal_sep())


class DraftTool(_PointTool):
    name = "draft"
    keys_help = "keys.draft"

    def __init__(self, host):
        super().__init__(host)
        self.shape = "line"
        self.hatch = "diagonal"
        self.size = notes2d.TEXT_SIZE
        self.line = "continuous"     # (0.126) its line type
        self.width = 0.0             # …and its pen (mm; 0: the project's pen for what is drawn)
        self._points = []            # clicked so far
        self._end = None             # the point under the mouse
        self._fillet = []            # (0.455) the sides picked for a fillet: [(annotation, side, the point 2D)]
        self._fillet_now = None      # …and the fillet under the mouse
        # (0.456, professional BIM programs' «Draw» panel on a filled / masking region) its outline drawn as a polygon point by point, a
        # rectangle, a circle, a regular polygon, an ellipse or the lines picked — moved by an Offset, its corners
        # rounded by a Radius
        self.outline = "poly"
        self.sides = 6
        self.offset = 0.0
        self.radius = 0.0
        self._lines = []             # the lines picked (2D): [(a point, its direction, the edge (world))]

    @property
    def accepts_typing(self):
        """A text's words; a line's length, a circle's radius, a rectangle's sides."""
        if self.shape == "text":
            return len(self._points) == 1
        if self.shape == "fillet":                           # (0.455) the fillet's radius
            return len(self._fillet) >= 2
        if self._outlined():                                 # (0.456) a polygon's radius, an ellipse's half-axes
            return self.outline in REGION_CENTRED and len(self._points) in (1, 2)
        return self.shape in ("line", "circle", "rectangle") and len(self._points) == 1

    def _outlined(self):
        """(0.456) A region drawn by one of professional BIM programs' other outlines (not point by point)."""
        return self.shape == "region" and self.outline != "poly"

    @property
    def accepts_text(self):
        """Letters, capitals and spaces too (the window types them in the Measurements box): a text's words."""
        return self.shape == "text" and len(self._points) == 1

    def options(self):
        # (0.450) as icons on the bar, as professional BIM programs' «Draw» panel — a mask beside the region (a region filled white)
        shapes = [k for k in notes2d.KINDS]
        shapes.insert(shapes.index("region") + 1, "mask")
        shapes.insert(shapes.index("arc") + 1, "fillet")       # (0.455) professional BIM programs' «Fillet Arc» on what is drawn
        shown = "mask" if self.shape == "region" and self.hatch == "mask" else self.shape
        opts = [Option("shape", t("ctx.draft_shape"), "choice", shown, tuple((k, t("draft." + k)) for k in shapes))]
        if self.shape == "region":                           # (0.456) its outline's shapes, as a floor's
            opts.append(Option("mode", t("ctx.region_outline"), "choice", self.outline,
                               tuple((m, t("slabshape." + m)) for m in REGION_OUTLINES)))
            if self.outline in ("poly_in", "poly_out"):
                opts.append(Option("sides", t("ctx.sides"), "choice", self.sides,
                                   tuple((s, str(s)) for s in outline_shapes.SIDES)))
            opts.append(Option("offset", t("ctx.outline_offset"), "length", float(self.offset)))
            if self.outline in REGION_ROUNDED:
                opts.append(Option("radius", t("ctx.corner_radius"), "length", float(self.radius)))
        if self.shape == "region" and self.hatch != "mask":
            opts.append(Option("hatch", t("ctx.draft_hatch"), "choice", self.hatch,
                               tuple((h, t("drafthatch." + h)) for h in notes2d.HATCHES)))
        if self.shape == "text":
            opts.append(Option("size", t("ctx.text_size"), "choice", self.size,
                               tuple((s, "{} mm".format(str(s).replace(".", decimal_sep()))) for s in TEXT_SIZES)))
        else:
            opts.append(Option("line", t("ctx.line_type"), "choice", self.line,
                               tuple((k, t("linetype." + k)) for k in styles_model.LINE_TYPES)))
            opts.append(Option("width", t("ctx.line_width"), "choice", self.width,
                               ((0.0, t("linewidth.project")),) + tuple(
                                   (w, "{:.2f} mm".format(w).replace(".", decimal_sep()))
                                   for w in styles_model.LINE_WIDTHS)))
        return opts

    def set_option(self, key, value):
        if key == "shape" and value == "mask":           # (0.450) a masking region: a region filled white
            self.set_shape("region")
            self.hatch = "mask"
            return
        if key == "shape" and value == "fillet":         # (0.455) two sides picked, the arc between them
            self.set_shape("fillet")
            return
        if key == "shape" and value in notes2d.KINDS:
            if value == "region" and self.hatch == "mask":
                self.hatch = "diagonal"
            self.set_shape(value)
            return
        if key == "mode" and value in REGION_OUTLINES:      # (0.456)
            self.cancel()
            self.outline = value
        elif key == "sides" and int(value) >= 3:
            self.sides = int(value)
        elif key == "offset":
            self.offset = float(value)
        elif key == "radius" and float(value) >= 0.0:
            self.radius = float(value)
        elif key == "hatch" and value in notes2d.HATCHES:
            self.hatch = value
        elif key == "size":
            self.size = float(value)
        elif key == "line" and value in styles_model.LINE_TYPES:
            self.line = value
        elif key == "width":
            self.width = float(value)
        self.host.set_hint(self.hint())

    def set_shape(self, shape):
        self.cancel()
        self.shape = shape
        self.host.set_hint(self.hint())             # (and the contextual bar shows its options)

    def tab(self):
        kinds = notes2d.KINDS
        here = kinds.index(self.shape) if self.shape in kinds else kinds.index("arc")
        self.set_shape(kinds[(here + 1) % len(kinds)])
        self.host.message(t("info.draft_shape", k=t("draft." + self.shape)))
        return True

    def hint(self):
        if self.viewport.current_view() is None:
            return t("hint.draft_view")
        n = len(self._points)
        if self.shape == "fillet":                          # (0.455)
            return t("hint.draft.fillet_" + str(min(len(self._fillet), 2)))
        if self._outlined():                                # (0.456) the steps of a region's other outlines
            if self.outline == "rect":
                return t("hint.draft.end_rectangle") if n else t("hint.draft.rectangle")
            if self.outline == "circle":
                return t("hint.slab.circle_end") if n else t("hint.outline.circle_0")
            if self.outline in ("poly_in", "poly_out"):
                return t("hint.outline.{}_{}".format(self.outline, min(n, 1)), n=self.sides)
            if self.outline == "ellipse":
                return t("hint.outline.ellipse_" + str(min(n, 2)))
            return t("hint.outline.pick_" + str(min(len(self._lines), 3)), n=len(self._lines))
        if self.shape == "text":
            return t("hint.draft.text_2") if n else t("hint.draft.text")
        if n == 0:
            return t("hint.draft." + self.shape)
        if self.shape in ("polyline", "region"):
            return t("hint.draft.more")
        if self.shape == "arc" and n == 2:
            return t("hint.draft.arc_3")
        return t("hint.draft.end_" + self.shape)

    def vcb_title(self):
        return t("vcb.text") if self.shape == "text" else t("vcb.length")

    # ------------------------------------------------------------ points

    def _pick(self, x, y):
        """(point, snap) under the mouse: an inference, else on the view's paper; (None, None) in 3D."""
        plane = self.viewport.view_plane()
        if plane is None:
            return None, None
        snap, _hit = self.viewport.snap(x, y)
        if snap is not None and snap.kind in SNAPPABLE:
            return snap.point.copy(), snap
        origin, _u, _v, n = plane
        ray_o, ray_d = self.viewport.ray(x, y)
        p = ray_plane(ray_o, ray_d, origin, n)
        return (p if p is not None else ray_plane(ray_o, ray_d, origin, -n)), None

    def _on_paper(self, p):
        """p brought onto the view's paper (a snap on an element's corner may be off it)."""
        origin, u, v, _n = self.viewport.view_plane()
        q = notes2d.to2([p], origin, u, v)[0]
        return origin + u * q[0] + v * q[1]

    def _near_first(self, x, y):
        if len(self._points) < (3 if self.shape == "region" else 2) or self.shape not in ("polyline", "region"):
            return False
        sx, sy = self.viewport.project(self._points[0])
        return float(np.hypot(sx - x, sy - y)) <= CLOSE_PX

    def _draft(self, points):
        extra = {} if self.shape == "text" else {"line": self.line}
        if self.width and self.shape != "text":
            extra["width"] = self.width
        if self.shape == "keynote":                      # (0.194) the element it points at
            extra["element"] = getattr(self, "_element", None)
        return notes2d.Annotation(self.viewport.current_view(), self.shape, list(points), hatch=self.hatch,
                                  size=self.size, extra=extra)

    # ------------------------------------------------------------ (0.455) professional BIM programs' «Fillet Arc» on what is drawn

    @staticmethod
    def _corners2(ann, origin, u, v):
        """The points whose sides can be picked (2D): a rectangle's four corners, else its points."""
        p = notes2d.to2(ann.points, origin, u, v)
        if ann.kind == "rectangle" and len(p) >= 2:
            (x0, y0), (x1, y1) = p[0], p[1]
            return np.array(((x0, y0), (x1, y0), (x1, y1), (x0, y1)))
        return p

    def _side_at(self, x, y):
        """(the annotation, its side k, the point 2D) of what is drawn under the mouse — a line, a polyline's,
        a region's, a mask's or a rectangle's side — or None."""
        ann = self.viewport.annotation_at(x, y)
        plane = self.viewport.view_plane()
        if ann is None or plane is None or ann.kind not in ("line", "polyline", "region", "rectangle"):
            return None
        origin, u, v, n = plane
        ray_o, ray_d = self.viewport.ray(x, y)
        p = ray_plane(ray_o, ray_d, origin, n)
        if p is None:
            p = ray_plane(ray_o, ray_d, origin, -n)
        if p is None:
            return None
        q = notes2d.to2([p], origin, u, v)[0]
        pts = self._corners2(ann, origin, u, v)
        closed = ann.kind in ("region", "rectangle")
        best = None
        for k in range(len(pts) if closed else len(pts) - 1):
            a, b = pts[k], pts[(k + 1) % len(pts)]
            d = b - a
            s = float(np.clip((q - a) @ d / max(float(d @ d), 1e-12), 0.0, 1.0))
            gap = float(np.linalg.norm(a + d * s - q))
            if best is None or gap < best[0]:
                best = (gap, k)
        return None if best is None else (ann, best[1], q)

    def _side_ends(self, pick):
        ann, k, _q = pick
        origin, u, v, _n = self.viewport.view_plane()
        pts = self._corners2(ann, origin, u, v)
        return pts[k], pts[(k + 1) % len(pts)]

    def _fillet_move(self, x, y):
        from ..core.fillet import arc_points, fillet
        if len(self._fillet) < 2:
            found = self._side_at(x, y)
            self.viewport.clear_overlays()
            origin, u, v, _n = self.viewport.view_plane()
            if found is not None:
                a, b = self._side_ends(found)
                self.viewport.show_lines([origin + u * a[0] + v * a[1], origin + u * b[0] + v * b[1]],
                                         [PREVIEW, PREVIEW])
            return
        origin, u, v, n = self.viewport.view_plane()
        ray_o, ray_d = self.viewport.ray(x, y)
        p = ray_plane(ray_o, ray_d, origin, n)
        if p is None:
            p = ray_plane(ray_o, ray_d, origin, -n)
        if p is None:
            return
        mouse = notes2d.to2([p], origin, u, v)[0]
        (pa, pb) = self._fillet[:2]
        f = fillet(self._side_ends(pa), pa[2], self._side_ends(pb), pb[2], through=mouse)
        self._fillet_now = f
        if f is None:
            self.viewport.clear_overlays()
            return
        pts = [origin + u * q[0] + v * q[1] for q in arc_points(f)]
        self.viewport.show_lines([q for a, b in zip(pts, pts[1:]) for q in (a, b)],
                                 [PREVIEW] * (2 * (len(pts) - 1)))
        self.viewport.show_tip(t("tip.fillet_radius", r=_fmt(f.radius)), pts[len(pts) // 2])
        self.host.set_vcb(_fmt(f.radius))

    def _fillet_down(self, x, y, radius=None):
        if len(self._fillet) < 2:
            found = self._side_at(x, y)
            if found is None:
                self.host.message(t("tip.fillet_drawn", n=len(self._fillet) + 1), warning=True)
                return
            if self._fillet and self._fillet[0][0] is found[0] and self._fillet[0][1] == found[1]:
                return
            self._fillet.append(found)
            self.host.set_hint(self.hint())
            return
        if radius is None:
            if self._fillet_now is None:
                self.host.message(t("err.fillet_none"), warning=True)
                return
            radius = self._fillet_now.radius
        self._make_fillet(radius)

    def _make_fillet(self, radius):
        from ..model.document import JoinedCommand
        from ..i18n import refusal
        (a, ka, qa), (b, kb, qb) = self._fillet[:2]
        origin, u, v, _n = self.viewport.view_plane()
        label = t("cmd.fillet")
        try:
            if a is b:                                       # a corner of one drawing
                kind, pts, bulges = notes2d.corner_fillet(a, ka, qa, kb, qb, radius, origin, u, v)
                extra = dict(a.extra, bulges=bulges)
                if kind == a.kind:
                    step = notes2d.EditAnnotation(a, label, points=pts, extra=extra)
                else:                                        # (a rectangle: a region with no hatch now)
                    new = notes2d.Annotation(a.view, kind, pts, hatch="none", extra=extra)
                    step = JoinedCommand([notes2d.RemoveAnnotations([a], label), notes2d.AddAnnotation(new, label)],
                                         label)
            elif a.kind == "line" and b.kind == "line":      # two lines: trimmed, an arc of its own between them
                pa, pb, arc = notes2d.lines_fillet(a, qa, b, qb, radius, origin, u, v)
                step = JoinedCommand([notes2d.EditAnnotation(a, label, points=pa),
                                      notes2d.EditAnnotation(b, label, points=pb),
                                      notes2d.AddAnnotation(notes2d.Annotation(a.view, "arc", arc,
                                                                               extra=dict(a.extra)), label)], label)
            else:
                raise ValueError("not_corner")
        except ValueError as exc:
            self.host.message(t("err.edit_refused", e=refusal(exc)), warning=True)
            self._fillet, self._fillet_now = [], None
            self.host.set_hint(self.hint())
            return
        self.doc.execute(step)
        self.host.message(t("info.fillet_drawn", r=_fmt(radius)))
        self._fillet, self._fillet_now = [], None
        self.viewport.clear_overlays()
        self.host.set_hint(self.hint())

    # ------------------------------------------------------------ (0.456) a region's other outlines

    def _to2(self, p):
        origin, u, v, _n = self.viewport.view_plane()
        return notes2d.to2([p], origin, u, v)[0]

    def _region_loop(self, end2):
        """The outline (2D, core/outline_loops) the clicks so far and the mouse at end2 make, or None."""
        pts = [self._to2(p) for p in self._points]
        if self.outline == "pick":
            lines = [(a, d) for a, d, _e in self._lines]
            return outline_shapes.picked(lines)
        if not pts or end2 is None:
            return None
        c = pts[0]
        if self.outline == "rect":
            (x0, y0), (x1, y1) = c, end2
            if abs(x1 - x0) < notes2d.MIN_SIZE or abs(y1 - y0) < notes2d.MIN_SIZE:
                return None
            return [[(x0, y0), (x1, y0), (x1, y1), (x0, y1)], [None] * 4]
        if self.outline in ("poly_in", "poly_out"):
            return outline_shapes.regular(c, end2, self.sides, inscribed=self.outline == "poly_in")
        if self.outline == "circle":
            return outline_loops.circle(c, float(np.linalg.norm(end2 - c)) + self.offset)
        if len(pts) == 1:                                    # an ellipse: one half-axis so far
            r = float(np.linalg.norm(end2 - c))
            if r < outline_shapes.MIN_SIZE:
                return None
            return outline_shapes.ellipse(c, c + (end2 - c) / r * (r + self.offset), r + self.offset)
        a = float(np.linalg.norm(pts[1] - c))
        d = (pts[1] - c) / max(a, 1e-12)
        return outline_shapes.ellipse(c, c + d * (a + self.offset),
                                      outline_shapes.axis_distance(c, pts[1], end2) + self.offset)

    def _region_final(self, loop):
        """The outline as it will be drawn: moved by the Offset (a straight one), its corners rounded."""
        if loop is None:
            return None
        loop = outline_shapes.ccw(loop)
        if self.offset and outline_shapes.straight(loop):
            loop = outline_shapes.offset(loop, self.offset)
        if loop is not None and self.radius > 0 and outline_shapes.straight(loop):
            loop = outline_shapes.rounded(loop, self.radius)
        return loop

    def _show_region(self, loop):
        origin, u, v, _n = self.viewport.view_plane()
        if loop is None:
            self.viewport.show_lines([], [])
            return
        ring = outline_loops.rings([loop])[0]
        pts = [origin + u * q[0] + v * q[1] for q in ring]
        segs = [w for a, b in zip(pts, pts[1:] + pts[:1]) for w in (a, b)]
        self.viewport.show_lines(segs, [PREVIEW] * len(segs))

    def _region_move(self, x, y, modifiers):
        if self.outline == "pick":
            from . import pick_lines
            edge = pick_lines.edge_at(self.viewport, self.doc, x, y)
            if edge is not None and len(self._lines) >= 2:
                a, b = (self._to2(np.asarray(p, dtype=float)) for p in edge)
                lines = [(p, d) for p, d, _e in self._lines]
                closing = len(self._lines) >= 3 and self._same(edge, self._lines[0][2])
                loop = outline_shapes.picked(lines if closing else lines + [(a, b - a)])
                self._show_region(self._region_final(loop))
            elif self._lines:
                origin, u, v, _n = self.viewport.view_plane()
                segs = [np.asarray(w, dtype=float) for _p, _d, e in self._lines for w in e]
                self.viewport.show_lines(segs, [PREVIEW] * len(segs))
            if edge is not None and hasattr(self.viewport, "show_glyph"):
                self.viewport.show_glyph(None, None, edge)
            return
        p, snap = self._pick(x, y)
        if p is None:
            return
        p = self._on_paper(p)
        self._hover = (p, snap)
        self._end = p
        show_snap(self.viewport, snap, p)
        if not self._points:
            return
        self._show_region(self._region_final(self._region_loop(self._to2(p))))
        a2, b2 = self._to2(self._points[-1]), self._to2(p)
        self.host.set_vcb(_fmt(float(np.linalg.norm(b2 - a2))))

    @staticmethod
    def _same(edge, other):
        ends = [np.asarray(q, dtype=float) for q in other]
        return all(np.linalg.norm(np.asarray(p, dtype=float) - q) < 1e-6 for p, q in zip(edge, ends)) or \
            all(np.linalg.norm(np.asarray(p, dtype=float) - q) < 1e-6 for p, q in zip(edge, ends[::-1]))

    def _region_down(self, x, y):
        if self.outline == "pick":
            from . import pick_lines
            edge = pick_lines.edge_at(self.viewport, self.doc, x, y)
            if edge is None:
                self.host.message(t("tip.wall_pick_none"), warning=True)
                return
            if len(self._lines) >= 3 and self._same(edge, self._lines[0][2]):
                self._region_finish(outline_shapes.picked([(p, d) for p, d, _e in self._lines]))
                return
            if any(self._same(edge, e) for _p, _d, e in self._lines):
                return
            a, b = (self._to2(np.asarray(p, dtype=float)) for p in edge)
            if float(np.linalg.norm(b - a)) < notes2d.MIN_SIZE:
                return
            self._lines.append((a, b - a, edge))
            self.host.set_hint(self.hint())
            return
        p, _snap = self._pick(x, y)
        if p is None:
            return
        p = self._on_paper(p)
        if self._points and np.linalg.norm(p - self._points[-1]) < notes2d.MIN_SIZE:
            return
        if not self._points or self.outline == "ellipse" and len(self._points) == 1:
            self._points.append(p)
            self.host.set_hint(self.hint())
            return
        self._region_finish(self._region_loop(self._to2(p)))

    def _region_typed(self, value):
        """A length typed towards the mouse: a circle's / polygon's radius, an ellipse's half-axes one by one."""
        if value is None or value <= 0 or not self._points:
            return
        c = self._to2(self._points[0])
        towards = self._to2(self._end) - c if self._end is not None else np.array((1.0, 0.0))
        n = float(np.linalg.norm(towards))
        towards = towards / n if n > 1e-9 else np.array((1.0, 0.0))
        origin, u, v, _n = self.viewport.view_plane()
        if self.outline == "ellipse" and len(self._points) == 1:
            q = c + towards * value
            self._points.append(origin + u * q[0] + v * q[1])
            self.host.set_hint(self.hint())
            return
        if self.outline == "ellipse":
            a2 = self._to2(self._points[1])
            a = float(np.linalg.norm(a2 - c))
            d = (a2 - c) / max(a, 1e-12)
            loop = outline_shapes.ellipse(c, c + d * (a + self.offset), value + self.offset)
        else:
            loop = self._region_loop(c + towards * value)
        self._region_finish(loop)

    def _region_finish(self, loop):
        """The region (a mask) drawn over the outline: its arcs kept as its sides' bulges."""
        final = self._region_final(loop)
        if final is None or outline_loops.polygon([final]) is None:
            self.host.message(t("err.slab_outline_bad"), warning=True)
            return
        origin, u, v, _n = self.viewport.view_plane()
        pts2, bulges = notes2d.region_from_loop(final)
        ann = self._draft([origin + u * q[0] + v * q[1] for q in pts2])
        if any(abs(b) > 1e-12 for b in bulges):
            ann.extra["bulges"] = bulges
        self.doc.execute(notes2d.AddAnnotation(ann, t("cmd.draft")))
        self.host.message(t("info.draft", k=t("draft." + ann.kind)))
        self.cancel()

    def pointer_move(self, x, y, modifiers):
        if self.shape == "fillet":
            self._fillet_move(x, y)
            return
        if self._outlined():                                 # (0.456)
            self._region_move(x, y, modifiers)
            return
        p, snap = self._pick(x, y)
        if p is None:
            return
        p = self._on_paper(p)
        self._hover = (p, snap)
        self._end = p
        if not self._points or self.shape == "text":
            show_snap(self.viewport, snap, p)
            return
        origin, u, v, _n = self.viewport.view_plane()
        to3 = lambda q: origin + u * q[0] + v * q[1]               # noqa: E731
        pts = self._points + [p]
        kind = "polyline" if self.shape == "arc" and len(pts) == 2 else ("region" if self.shape == "region"
                                                                          and len(pts) >= 3 else self.shape)
        if self.shape == "region" and len(pts) < 3:
            kind = "polyline"
        draft = notes2d.Annotation(self.viewport.current_view(), kind, pts)
        segs = [to3(q) for a, b in notes2d.segments(draft, origin, u, v) for q in (a, b)]
        self.viewport.show_lines(segs, [PREVIEW] * len(segs))
        a2, b2 = notes2d.to2([self._points[-1], p], origin, u, v)
        self.host.set_vcb(_fmt(float(np.linalg.norm(b2 - a2))))
        show_snap(self.viewport, snap, p)

    def pointer_down(self, x, y, button, modifiers):
        if button == RIGHT:
            if self._points:
                self.cancel()
            else:
                self.host.set_tool("select")
            return
        if button != LEFT:
            return
        if self.viewport.current_view() is None:
            self.host.message(t("hint.draft_view"))
            return
        if self.shape == "fillet":                           # (0.455)
            self._fillet_down(x, y)
            return
        if self._outlined():                                 # (0.456)
            self._region_down(x, y)
            return
        if self._near_first(x, y):
            self._finish(closed=True)
            return
        p, _snap = self._pick(x, y)
        if p is None:
            return
        p = self._on_paper(p)
        if self._points and np.linalg.norm(p - self._points[-1]) < notes2d.MIN_SIZE:
            return
        if self.shape == "keynote" and not self._points:  # (0.194) its leader starts on an element
            guid = self.viewport.pick_object(x, y)
            obj = self.doc.get(guid) if guid is not None else None
            if obj is None or not obj.is_bim:
                self.host.message(t("err.keynote_element"), warning=True)
                return
            self._element = guid
        self._points.append(p)
        if len(self._points) >= NEEDED.get(self.shape, 10 ** 6) and self.shape != "text":
            self._finish()
            return
        self.host.set_hint(self.hint())

    def enter(self):
        if self._outlined():                                 # (0.456) the lines picked close
            if self.outline == "pick" and len(self._lines) >= 3:
                self._region_finish(outline_shapes.picked([(p, d) for p, d, _e in self._lines]))
            return
        if self.shape in ("polyline", "region"):
            self._finish(closed=self.shape == "region")

    def typed(self, text):
        if self.shape == "fillet":                           # (0.455) the fillet's radius typed
            values = parse_lengths(text, 1)
            if len(self._fillet) >= 2 and values is not None and values[0] is not None and values[0] > 0:
                self._make_fillet(values[0])
            return
        if self._outlined():                                 # (0.456)
            values = parse_lengths(text, 1)
            if values is not None:
                self._region_typed(values[0])
            return
        if self.shape == "text":
            if self._points and text.strip():
                self._make(self._points[:1], text=text.strip())
            return
        if len(self._points) != 1:
            return
        origin, u, v, _n = self.viewport.view_plane()
        a2 = notes2d.to2(self._points[:1], origin, u, v)[0]
        b2 = notes2d.to2([self._end if self._end is not None else self._points[0]], origin, u, v)[0]
        d = b2 - a2
        d = d / np.linalg.norm(d) if np.linalg.norm(d) > 1e-9 else np.array((1.0, 0.0))
        to3 = lambda q: origin + u * q[0] + v * q[1]               # noqa: E731
        values = parse_lengths(text, 2)
        if values is None or values[0] is None or values[0] <= 0:
            self.host.message(t("err.bad_value", t=text), warning=True)
            return
        if self.shape == "rectangle":
            w = values[0]
            h = values[1] if values[1] is not None else values[0]
            sx = -1.0 if d[0] < 0 else 1.0
            sy = -1.0 if d[1] < 0 else 1.0
            self._points.append(to3(a2 + np.array((sx * w, sy * h))))
        else:                                                   # a line's length, a circle's radius
            self._points.append(to3(a2 + d * values[0]))
        self._finish()

    def delete(self):
        """Delete: the last point clicked taken back."""
        if self._points:
            self._points.pop()
            self.host.set_hint(self.hint())

    def _finish(self, closed=False):
        pts = list(self._points)
        if self.shape == "polyline" and closed:
            pts.append(pts[0])
        if self.shape in ("polyline",) and len(pts) < 2 or self.shape == "region" and len(pts) < 3:
            return
        if self.shape == "region" and (self.offset or self.radius > 0):     # (0.456) moved, its corners rounded
            ring = [tuple(map(float, self._to2(p))) for p in pts]
            self._region_finish([ring, [None] * len(ring)])
            return
        self._make(pts)

    def _make(self, pts, text=""):
        ann = self._draft(pts)
        ann.text = text
        origin, u, v, _n = self.viewport.view_plane()
        if ann.kind != "text" and not notes2d.shape(ann, origin, u, v):
            self.cancel()
            return
        self.doc.execute(notes2d.AddAnnotation(ann, t("cmd.draft")))
        self.host.message(t("info.draft", k=t("draft." + ann.kind)))
        self.cancel()

    def cancel(self):
        self._points = []
        self._end = None
        self._element = None
        self._fillet, self._fillet_now = [], None
        self._lines = []
        self.viewport.clear_overlays()
        self.host.set_vcb("")
        self.host.set_hint(self.hint())
