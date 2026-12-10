"""(0.661) The Concept's drawing board (docs/CONCEPCAO-ARQUITETURA.md §6): rooms as bubbles or rectangles, their
zones behind them, the relations between them, the site's limit and — once regular — the boundaries as the
generation will read them (walls, open space, doors). Plain 2D painting (QPainter): nothing of the 3D view is made
while rooms are being arranged.

The board draws the document's Concept and asks: every change goes out as a command (`ask(command id, params)` —
ui/concept_mode.py runs it through model/commands.run, as an automation or an AI would). What is under the mouse
and where a dragged room catches the others comes from core/concept/sketching.py."""

import math

from PySide6 import QtCore, QtGui, QtWidgets

import dataclasses

from ..core.concept import doors as doors_core
from ..core.concept import sketching, topology, validate
from ..core.concept import windows as windows_core
from ..core.concept.data import EXTERIOR, Relation, clean_places
from ..i18n import decimal_sep, lang, t
from . import theme

TOOLS = ("select", "room", "free", "relation", "door", "window", "site")
OPENING_STEP = 0.05     # m: a door or a window dragged along its wall goes by this much (Ctrl: freely)
HANDLE_PX = 7           # half the side of a handle, on the screen
CATCH_PX = 9            # how near (on the screen) a side catches another, a click finds a line
MOVE_PX = 4             # a press that moves less than this is a click
FLIP_PX = 9.0           # (0.665) the radius of each of the two arrows beside the door chosen, on the screen…
FLIP_NEAR_PX, FLIP_FAR_PX = 16.0, 38.0      # …and how far from its wall's face they are (hinges; side)
FURNITURE_HIGH = 1.20   # m: (0.683) a schematic piece whose underside is this high hangs over another: in dashes
FURNITURE_NAMES = 70.0  # px a metre: (0.683) from this near, each schematic piece has its name written in it
FINISH_JOINTS = 5.0     # px: (0.700) a floor's pieces at least this big on the screen have their joints drawn
ZOOM_MIN, ZOOM_MAX = 4.0, 400.0     # pixels a metre
USUAL_SIZE = (3.873, 3.098)         # m: a room clicked with no template — 12 m², 1,25 : 1 (as concept.space.create's)
MIME = "application/x-arqsynth-concept-room"    # a room of the library dragged from its list: its template's key


def number(value, places=2):
    return "{:.{}f}".format(float(value), places).replace(".", decimal_sep())


class ConceptCanvas(QtWidgets.QWidget):
    """The board. selection: {"rooms": [uid], "relation": uid or "", "boundary": Segment.uid or "" (the first of
    "boundaries": the walls chosen together, 0.664), "window": a window's source («room#w0») or ""}."""

    selection_changed = QtCore.Signal()
    asked = QtCore.Signal(str, dict)            # a command to run: (id, params)
    hint = QtCore.Signal(str)                   # what the tool in hand expects next (the footer says it)
    tool_changed = QtCore.Signal(str)
    dragged_in = QtCore.Signal(str)             # a library room dragged over the board (its template's key)

    def __init__(self, doc, parent=None):
        super().__init__(parent)
        self.doc = doc
        self.setObjectName("concept_canvas")
        self.setMouseTracking(True)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus)
        self.setMinimumSize(240, 180)
        self.setAcceptDrops(True)
        self.scale = 40.0                       # pixels a metre
        self.origin = QtCore.QPointF(60.0, 60.0)    # where the Concept's (0, 0) is on the screen… y up
        self.tool = "select"
        self.relation_kind = "access"
        self.template = ""                      # a library template in hand: the next click places it
        self.rooms = []                         # the rooms chosen (uids, the first chosen first)
        self.relation = ""
        self.boundaries = []                    # (0.664) the pieces of boundary chosen (Segment.uid), the first first
        self.pane = ""                        # (0.664) the window chosen: its source («room#w0»)
        self._doors = {}                        # relation uid -> (Segment, width, middle along it) of its door now
        self._swings = {}                       # (0.665) relation uid -> doors.Swing: which way that door opens
        self._door_rule = doors_core.IN         # (0.665) the rule the doors open by (the profile's / the typology's)
        self._preview = None                    # the door / window tool: what a click here would make
        self.issues = []                        # validate.Issue, as the mode last worked them out
        self.states = {}                        # room uid -> the gravest state of what was generated from it
        self.show_relations = True
        self.show_grid = True
        self._topo = None
        self._kinds = {}
        self._windows = []                      # (0.662) where the rules put the windows now (core.concept.windows)
        self._floors = None                     # (0.663) {room uid: its floor finish as it would be laid now}
        self._net = {}                          # room uid -> its clear area (between its walls), when regular
        self._furniture = {}                    # (0.683) room uid -> its furniture study as drawn (concept_furnish.shown)
        self.show_furniture = True
        self._finishes = {}                     # (0.700) room uid -> its finishes as drawn (concept_finish.shown)
        self.show_finishes = True
        self._fitted = False
        self._press = None                      # what the mouse went down on
        self._drag = None                       # what is being dragged: dict(kind=…)
        self._hover = None
        self._pan = None
        self._pending = ""                      # the relation tool: the first room clicked
        self._hover_point = None                # where the mouse is, on the plan (a tool in hand)
        self.ghost = None                       # (w, h) of the library room in hand: shown under the mouse

    # ------------------------------------------------------------ the Concept, read

    @property
    def concept(self):
        return self.doc.concept

    @property
    def boundary(self):
        """The piece of boundary chosen — the first, when several are (`boundaries`)."""
        return self.boundaries[0] if self.boundaries else ""

    @boundary.setter
    def boundary(self, uid):
        self.boundaries = [uid] if uid else []

    def _chosen(self):
        return (list(self.rooms), self.relation, list(self.boundaries), self.pane)

    def refresh(self):
        """The Concept changed: what was chosen and is gone is let go, the boundaries are found again."""
        concept = self.concept
        before = self._chosen()
        self.rooms = [u for u in self.rooms if u in concept.spaces]
        if self.relation not in concept.relations:
            self.relation = ""
        boxes = {s.uid: tuple(s.rect) for s in concept.spaces.values() if s.rect}
        self._topo = topology.build(boxes) if boxes else None
        self._kinds = sketching.boundary_kinds(concept, self._topo) if self._topo is not None else {}
        self._windows = self._planned_windows()
        self._doors = self._planned_doors()
        self._swings = self._planned_swings()
        self._floors = None                     # (0.663) worked out when first asked for (floor_of)
        self._net = self._clear_areas(boxes)
        self._furniture = self._planned_furniture()
        self._finishes = self._planned_finishes()
        self._preview = None
        self.boundaries = [u for u in self.boundaries if self._topo is not None
                           and self._topo.segment(u) is not None]
        if self.pane and self.pane not in {w.source for w in self._windows}:
            self.pane = ""
        if self._pending not in concept.spaces:
            self._pending = ""
        if not self._fitted and concept.spaces and self.width() > 10:
            self.fit()
        if before != self._chosen():
            self.selection_changed.emit()
        self.update()

    def _planned_doors(self):
        """(0.664) {relation uid: (its boundary, its width, its middle along it)} of the doors as the generation
        will put them now — what is drawn, and what the mouse takes hold of."""
        if self._topo is None:
            return {}
        from ..model import concept_bim
        out = {}
        for rel in self.concept.relations.values():
            try:
                seat = concept_bim.door_seat(self.concept, self._topo, rel)
            except Exception:                           # noqa: BLE001 (not drawn rather than the board not shown)
                seat = None
            if seat is not None and seat[3] is not None:
                out[rel.uid] = (seat[0], float(seat[2]), float(seat[3]))
        return out

    def _planned_swings(self):
        """(0.665) {relation uid: doors.Swing} of the doors drawn: the room each opens into and its hinges' jamb,
        as the rules of core/concept/doors (or the architect) have them — what the generation will make."""
        from ..model import concept_bim
        try:
            self._door_rule = concept_bim.door_rule(self.concept)
        except Exception:                               # noqa: BLE001
            self._door_rule = doors_core.IN
        return {uid: self._swing_of(self.concept.relations[uid], seat) for uid, seat in self._doors.items()}

    def _swing_of(self, rel, seat):
        """Which way a relation's door opens with its (boundary, width, middle along it) `seat`."""
        return doors_core.swing(self.concept, rel, seat[0], seat[2], seat[1], self._door_rule)

    def swing_chosen(self):
        """(0.665) (the relation chosen, its door's doors.Swing, its boundary) — None when it has no door drawn."""
        rel = self.concept.relations.get(self.relation)
        if rel is None or rel.uid not in self._doors or rel.uid not in self._swings:
            return None
        return rel, self._swings[rel.uid], self._doors[rel.uid][0]

    def _flip_points(self):
        """(0.665) The two arrows beside the door chosen, as points of the screen: {"hinge": its hinges to the other
        jamb, "side": it opens to the other side of its wall} — on the side of the wall its leaf is not on."""
        if self.tool != "select" or self._drag is not None or self.relation not in self._doors \
                or self.relation not in self._swings:
            return {}
        seg, _width, centre = self._doors[self.relation]
        away = -self._swings[self.relation].sign
        half = self._wall_half(seg.uid)
        out = {}
        for what, px in (("hinge", FLIP_NEAR_PX), ("side", FLIP_FAR_PX)):
            across = seg.c + away * (half + px / self.scale)
            out[what] = self.to_screen(across, centre) if seg.orient == "v" else self.to_screen(centre, across)
        return out

    def _flip_at(self, pos):
        """Which of the door's two arrows is under a point of the screen ("hinge" / "side"), or None."""
        for what, at in self._flip_points().items():
            if math.hypot(pos.x() - at.x(), pos.y() - at.y()) <= FLIP_PX + 2.0:
                return what
        return None

    def _planned_windows(self):
        """Where the windows of the regular rooms would go now, as the generation will put them."""
        if self._topo is None:
            return []
        from ..model import concept_bim
        try:
            return concept_bim.windows_of(self.concept, self._topo)[0]
        except Exception:                               # noqa: BLE001 (not drawn rather than the board not shown)
            return []

    def window_share(self, space):
        """(how many, opening area m², fraction of the clear floor area) of a room's windows as drawn here."""
        if self._topo is None or not space.rect:
            return 0, 0.0, 0.0
        from ..model import concept_bim
        return concept_bim.window_share(self.concept, space, self._windows, self._topo)

    def floor_of(self, space):
        """(0.663) The floor finish the generation would lay in this room now (core.concept.floors.Floor), or None
        — worked out once for the plan as it is, the first time it is asked for."""
        if self._topo is None or not space.rect:
            return None
        if self._floors is None:
            from ..model import concept_bim
            try:
                self._floors = {f.room: f for f in concept_bim.floors_of(self.concept, self._topo)[0]}
            except Exception:                           # noqa: BLE001 (not said rather than the panel not shown)
                self._floors = {}
        return self._floors.get(space.uid)

    def _planned_furniture(self):
        """(0.683) The furniture studies the rooms keep (model/concept_furnish.shown): each room's schematic pieces
        and the spaces they are used from, in metres from the room's corner, and whether the study is still the
        room's (a room resized since: out of date). Nothing is worked out here but that."""
        if not any(s.furnish for s in self.concept.spaces.values()):
            return {}
        from ..model import concept_furnish
        try:
            return concept_furnish.shown(self.concept)
        except Exception:                               # noqa: BLE001 (not drawn rather than the board not shown)
            return {}

    def _planned_finishes(self):
        """(0.700) The finishes the rooms were given (model/concept_finish.shown): each room's floor, its colour and
        pattern, its accent wall — {} when none was."""
        if not any(s.finish for s in self.concept.spaces.values()):
            return {}
        from ..model import concept_finish
        try:
            return concept_finish.shown(self.concept, self._topo)
        except Exception:                               # noqa: BLE001 (finishes that cannot be read: not drawn)
            return {}

    def finish_of(self, uid):
        """(0.700) A room's finishes as drawn (concept_finish.survey), or None."""
        return self._finishes.get(uid)

    def furniture_of(self, uid):
        """(0.683) What is drawn of a room's furniture study, or None when it keeps none."""
        return self._furniture.get(uid)

    def _piece_at(self, pos):
        """(0.683) The name of the schematic piece under a point of the screen ("" none)."""
        if not self.show_furniture or not self._furniture:
            return ""
        x, y = self.to_plan(pos)
        here = QtCore.QPointF(x, y)
        for found in self._furniture.values():
            x0, y0 = found["at"]
            for piece in reversed(found["pieces"]):
                shape = QtGui.QPolygonF([QtCore.QPointF(x0 + q[0], y0 + q[1]) for q in piece["ring"]])
                if shape.containsPoint(here, QtCore.Qt.FillRule.OddEvenFill):
                    names = list(piece.get("names") or ()) + ["", ""]
                    return names[0 if lang() == "pt" else 1] or names[0]
        return ""

    def _clear_areas(self, boxes):
        """{room uid: its clear area, m²} of the regular rooms: each rectangle drawn in by half the thickness of the
        walls on its sides (the boundaries are the walls' axes; the areas wanted are clear areas) — what its label
        says, as validate.net_box works it out."""
        if self._topo is None:
            return {}
        from ..model import concept_bim
        half, grow = {}, {}
        for seg in self._topo.segments:
            kind, wall_type = self._kinds[seg.uid]
            if not topology.is_wall(kind):
                continue
            if wall_type not in half:
                half[wall_type] = float(concept_bim.thickness_of(wall_type) or 0.0) / 2.0
            upright = seg.orient == "v"
            for uid, side in ((seg.a, "E" if upright else "N"), (seg.b, "W" if upright else "S")):
                if uid != EXTERIOR:
                    grow[(uid, side)] = max(grow.get((uid, side), 0.0), half[wall_type])
        out = {}
        for uid, box in boxes.items():
            w = box[2] - box[0] - grow.get((uid, "W"), 0.0) - grow.get((uid, "E"), 0.0)
            h = box[3] - box[1] - grow.get((uid, "S"), 0.0) - grow.get((uid, "N"), 0.0)
            out[uid] = max(0.0, w) * max(0.0, h)
        return out

    def set_issues(self, issues, states=None):
        self.issues = list(issues)
        self.states = dict(states or {})
        self.update()

    # ------------------------------------------------------------ the view

    def to_screen(self, x, y):
        return QtCore.QPointF(self.origin.x() + x * self.scale, self.origin.y() - y * self.scale)

    def to_plan(self, pos):
        return (pos.x() - self.origin.x()) / self.scale, (self.origin.y() - pos.y()) / self.scale

    def _rect(self, box):
        a, b = self.to_screen(box[0], box[3]), self.to_screen(box[2], box[1])
        return QtCore.QRectF(a, b)

    def extent(self):
        """The plan rectangle that holds everything drawn (None: nothing yet)."""
        concept = self.concept
        boxes = [s.box() for s in concept.spaces.values()]
        if not boxes:
            return tuple(concept.site.rect) if concept.site.rect else None
        # (the rooms, with some room round them — not the whole site: on a large plot the house was a stamp)
        return (min(b[0] for b in boxes) - 1.0, min(b[1] for b in boxes) - 1.0, max(b[2] for b in boxes) + 1.0,
                max(b[3] for b in boxes) + 1.0)

    def fit(self, box=None, margin=30):
        box = box or self.extent()
        if box is None or self.width() <= 2 * margin or self.height() <= 2 * margin:
            return
        w, h = max(box[2] - box[0], 1.0), max(box[3] - box[1], 1.0)
        self.scale = max(ZOOM_MIN, min(ZOOM_MAX, min((self.width() - 2 * margin) / w,
                                                     (self.height() - 2 * margin) / h)))
        cx, cy = (box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0
        self.origin = QtCore.QPointF(self.width() / 2.0 - cx * self.scale, self.height() / 2.0 + cy * self.scale)
        self._fitted = True
        self.update()

    def show_rooms(self, uids):
        """The view brought to some rooms (an issue clicked in the list), with room round them."""
        boxes = [self.concept.spaces[u].box() for u in uids if u in self.concept.spaces]
        if boxes:
            box = (min(b[0] for b in boxes) - 2.0, min(b[1] for b in boxes) - 2.0,
                   max(b[2] for b in boxes) + 2.0, max(b[3] for b in boxes) + 2.0)
            whole = self.extent()
            if whole is not None and (box[2] - box[0]) * self.scale > self.width() * 0.9:
                box = whole
            visible = self._rect(box).intersected(QtCore.QRectF(self.rect())) == self._rect(box)
            if not visible:
                self.fit(box)

    def zoom_at(self, pos, factor):
        x, y = self.to_plan(pos)
        self.scale = max(ZOOM_MIN, min(ZOOM_MAX, self.scale * factor))
        self.origin = QtCore.QPointF(pos.x() - x * self.scale, pos.y() + y * self.scale)
        self._fitted = True
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not self._fitted and self.concept.spaces:
            self.fit()

    # ------------------------------------------------------------ what is chosen

    def selection(self):
        return {"rooms": list(self.rooms), "relation": self.relation, "boundary": self.boundary,
                "boundaries": list(self.boundaries), "window": self.pane}

    def segment(self):
        """The piece of boundary chosen (a topology.Segment), or None."""
        return self._topo.segment(self.boundary) if self.boundary and self._topo is not None else None

    def segments(self):
        """(0.664) Every piece of boundary chosen (topology.Segment), the first chosen first."""
        if self._topo is None:
            return []
        return [s for s in (self._topo.segment(u) for u in self.boundaries) if s is not None]

    def boundary_key(self):
        """The chosen boundary's key — what a rule is kept under (a side in several pieces has one key)."""
        seg = self.segment()
        return seg.key if seg is not None else ""

    def boundary_keys(self, walls_only=False):
        """(0.664) The keys of the boundaries chosen, each once (walls_only: of those that are walls now)."""
        out = []
        for seg in self.segments():
            if walls_only and not topology.is_wall(self.kind_of(seg)[0]):
                continue
            if seg.key not in out:
                out.append(seg.key)
        return out

    def is_outside(self, seg):
        """Whether a piece of boundary is an outside wall's: the outside, or an outdoor space, on one of its
        sides."""
        spaces = self.concept.spaces
        return sum(1 for u in (seg.a, seg.b) if u != EXTERIOR and u in spaces and not spaces[u].exterior) < 2

    def walls(self, which="all"):
        """(0.664) The pieces of boundary that are walls now: "all", the "exterior" ones, the "interior" ones, or
        those "like" the first one chosen (outside or inside, as it is)."""
        if self._topo is None:
            return []
        if which == "like":
            first = self.segment()
            if first is None:
                return []
            which = "exterior" if self.is_outside(first) else "interior"
        out = []
        for seg in self._topo.segments:
            if not topology.is_wall(self.kind_of(seg)[0]):
                continue
            if which == "all" or (which == "exterior") == self.is_outside(seg):
                out.append(seg.uid)
        return out

    def select_walls(self, which="all"):
        """(0.664) Every wall chosen at once (all, the outside ones, the inside ones): to give them one type."""
        self.select(boundaries=self.walls(which))
        self.setFocus()

    def window_chosen(self):
        """(0.664) The window chosen (core.concept.windows.Window), or None."""
        return next((w for w in self._windows if w.source == self.pane), None) if self.pane else None

    def kind_of(self, seg):
        """(kind, wall type) of a piece of boundary, as the generation will read it."""
        return self._kinds.get(seg.uid, ("wall", ""))

    def relation_met(self, rel):
        """(met, expected, found, unit) of a relation, or None when it cannot be told yet."""
        if self._topo is None:
            return None
        boxes = {s.uid: tuple(s.rect) for s in self.concept.spaces.values() if s.rect}
        try:
            return validate.relation_state(self.concept, self._topo, boxes, rel,
                                           self._door_width()(rel))
        except Exception:                               # noqa: BLE001 (not told rather than not drawn)
            return None

    def _door_width(self):
        from ..model import concept_bim
        return concept_bim.door_width_of(self.concept)

    def select(self, rooms=(), relation="", boundary="", boundaries=None, window=""):
        """What is chosen from now on: rooms, or a relation, or boundaries (one, or several: `boundaries`), or a
        window — whatever is not said is let go."""
        walls = list(dict.fromkeys(boundaries)) if boundaries is not None else ([boundary] if boundary else [])
        new = ([u for u in rooms if u in self.concept.spaces], relation or "", walls, window or "")
        if new != self._chosen():
            self.rooms, self.relation, self.boundaries, self.pane = new
            self.selection_changed.emit()
            self.update()

    def set_tool(self, tool, template=""):
        if tool not in TOOLS:
            tool = "select"
        self.tool, self.template, self._pending, self._drag = tool, template or "", "", None
        self._preview = None
        self.setCursor(QtCore.Qt.CursorShape.ArrowCursor if tool == "select" else QtCore.Qt.CursorShape.CrossCursor)
        self.tool_changed.emit(tool)
        self.hint.emit(self._tool_hint())
        self.update()

    def _tool_hint(self):
        if self.template:
            return t("concept.hint.place")
        if self.tool == "relation":
            return t("concept.hint.relation_b") if self._pending else t("concept.hint.relation_a")
        return t("concept.hint." + self.tool)

    # ------------------------------------------------------------ the mouse

    def _catch(self):
        return CATCH_PX / self.scale

    def _under(self, pos):
        """What is under the mouse: ("handle", uid, name) | ("room", uid) | ("relation", uid) | ("boundary", uid)
        | None."""
        x, y = self.to_plan(pos)
        concept = self.concept
        if len(self.rooms) == 1 and self.rooms[0] in concept.spaces:
            space = concept.spaces[self.rooms[0]]
            name = sketching.handle_at(space.box(), x, y, HANDLE_PX * 1.3 / self.scale)
            if name and not space.locked:
                return ("handle", space.uid, name)
        flip = self._flip_at(pos)                       # (0.665) one of the two arrows of the door chosen
        if flip is not None:
            return ("flip", self.relation, flip)
        opening = self._hit_opening(x, y)               # (0.664) a door or a window: taken hold of before its wall
        if opening is not None:
            return opening
        if self._topo is not None:
            seg = sketching.hit_boundary(self._topo, x, y, self._catch() * 0.6)
            if seg is not None:
                return ("boundary", seg.uid)
        if self.show_relations:
            rel = sketching.hit_relation(concept, x, y, self._catch() * 0.6)
            room = sketching.hit_room(concept, x, y)
            if rel and (room is None or self._near_marker(rel, x, y)):
                return ("relation", rel)
        room = sketching.hit_room(concept, x, y)
        return ("room", room) if room else None

    # (0.664) doors and windows on the board: found under the mouse, dragged along their walls, put with a click

    def _wall_half(self, seg_uid):
        from ..model import concept_bim
        return float(concept_bim.thickness_of(self._kinds.get(seg_uid, ("wall", ""))[1]) or 0.0) / 2.0

    def _hit_opening(self, x, y):
        """("door", relation uid) | ("window", source) of the door or window under a point, or None."""
        if self._topo is None:
            return None
        tol = self._catch() * 0.7
        items = [("door", uid, seg.orient, seg.c, centre, width, seg.uid)
                 for uid, (seg, width, centre) in self._doors.items()]
        items += [("window", w.source, w.orient, w.c, w.centre, w.width, w.seg) for w in self._windows]
        best = None
        for kind, key, orient, c, centre, width, seg_uid in items:
            along, across = (y, x) if orient == "v" else (x, y)
            if abs(along - centre) > width / 2.0 + tol * 0.3:
                continue
            if abs(across - c) > max(self._wall_half(seg_uid), tol):
                continue
            rank = (round(abs(across - c), 6), round(abs(along - centre), 6), key)
            if best is None or rank < best[0]:
                best = (rank, (kind, key))
        return best[1] if best is not None else None

    @staticmethod
    def _stepped(seg, along, free):
        """A place along a wall brought to a round distance from its start (free: as it is), inside the wall."""
        if not free:
            along = seg.lo + round((along - seg.lo) / OPENING_STEP) * OPENING_STEP
        return min(max(along, seg.lo), seg.hi)

    def _door_trial(self, rel, x, y, free=False):
        """Where the door of a relation would stand were it put at a point: {"seg", "position", "seat": (boundary,
        width, middle)} — the wall of it nearest the point —, or None."""
        from ..model import concept_bim
        found = concept_bim.door_place(self.concept, self._topo, rel, x, y)
        if found is None:
            return None
        seg = found[0]
        along = self._stepped(seg, seg.lo + found[1] * seg.length, free)
        position = round((along - seg.lo) / seg.length, 6) if seg.length > 1e-9 else 0.5
        there = dataclasses.replace(rel, seg=seg.uid, position=position)
        seat = concept_bim.door_seat(self.concept, self._topo, there)
        if seat is None or seat[3] is None:
            return None
        seat = (seat[0], float(seat[2]), float(seat[3]))
        return {"seg": seg.uid, "position": position, "seat": seat, "swing": self._swing_of(there, seat)}

    def _window_places(self, uid):
        """A room's windows as places put by hand: its own, else those the rules give it now."""
        space = self.concept.spaces[uid]
        if space.window_manual:
            return clean_places(space.window_places)
        return windows_core.places_now(self.concept, self._topo, self._windows, uid)

    def _window_trial(self, uid, index, x, y, free=False):
        """Where a room's windows would stand were one of them (`index`; None: one more) put at a point:
        {"room", "index", "place": [side, t], "windows": every window of the plan then, "at": the point on the
        wall}, or None when the room has no wall to the outside."""
        from ..model import concept_bim
        space = self.concept.spaces.get(uid)
        if space is None or space.exterior or self._topo is None:
            return None
        found = windows_core.nearest_facade(self.concept, self._topo, uid, x, y)
        if found is None:
            return None
        seg = found[0]
        along = self._stepped(seg, found[1], free)
        place = windows_core.place_of(space, seg, along)
        places = self._window_places(uid)
        if index is None:
            places, index = places + [place], len(places)
        elif index < len(places):
            places[index] = place
        else:
            return None
        try:                                            # (it gives way to the room's others: they stay where they are)
            windows = concept_bim.windows_of(self.concept, self._topo, by_hand={uid: places},
                                             moving={uid: index})[0]
        except Exception:                               # noqa: BLE001 (not shown rather than the drag broken)
            return None
        place = windows_core.settled(self.concept, self._topo, windows, uid, index)
        if place is None:                               # (no room for it on that wall)
            return None
        return {"room": uid, "index": index, "place": place, "windows": windows}

    def _wall_room(self, seg):
        """The indoor room a wall to the outside belongs to (whose window a click on it makes), or None."""
        for uid in (seg.a, seg.b):
            space = self.concept.spaces.get(uid) if uid != EXTERIOR else None
            if space is not None and not space.exterior and any(
                    s.uid == seg.uid for s in windows_core.facades(self.concept, self._topo, uid)):
                return uid
        return None

    def _tool_preview(self, x, y, free=False):
        """The door / window tool: what a click at a point would make — {"kind": "door", "boundary", "position",
        "seat"} or {"kind": "window", "room", "place", "windows", "at"} —, or None away from a wall that takes
        one."""
        if self._topo is None:
            return None
        seg = sketching.hit_boundary(self._topo, x, y, self._catch() * 1.6)
        if seg is None or not topology.is_wall(self.kind_of(seg)[0]):
            return None
        if self.tool == "window":
            uid = self._wall_room(seg)
            trial = self._window_trial(uid, None, x, y, free) if uid else None
            return dict(trial, kind="window") if trial is not None else None
        rooms = [u for u in (seg.a, seg.b) if u != EXTERIOR]
        indoor = [u for u in rooms if not self.concept.spaces[u].exterior]
        if not indoor:
            return None
        a = indoor[0]
        b = next((u for u in rooms if u != a), EXTERIOR)
        rel = topology.access_between(self.concept, a, b) or Relation(a=a, b=b, kind="access")
        along = self._stepped(seg, y if seg.orient == "v" else x, free)
        position = round((along - seg.lo) / seg.length, 6) if seg.length > 1e-9 else 0.5
        from ..model import concept_bim
        there = dataclasses.replace(rel, seg=seg.uid, position=position, access="door")
        seat = concept_bim.door_seat(self.concept, self._topo, there)
        if seat is None or seat[3] is None or seat[0].uid != seg.uid:
            return None
        seat = (seat[0], float(seat[2]), float(seat[3]))
        return {"kind": "door", "boundary": seg.uid, "position": position, "seat": seat,
                "swing": self._swing_of(there, seat)}

    def _near_marker(self, rel_uid, x, y):
        ends = sketching.relation_ends(self.concept, self.concept.relations[rel_uid])
        if ends is None:
            return False
        mx, my = (ends[0][0] + ends[1][0]) / 2.0, (ends[0][1] + ends[1][1]) / 2.0
        return math.hypot(x - mx, y - my) <= 12.0 / self.scale

    def mousePressEvent(self, event):
        self.setFocus()
        pos = event.position()
        if event.button() == QtCore.Qt.MouseButton.MiddleButton or (
                event.button() == QtCore.Qt.MouseButton.LeftButton
                and event.modifiers() & QtCore.Qt.KeyboardModifier.AltModifier and self.tool == "select"):
            self._pan = (pos, QtCore.QPointF(self.origin))
            self.setCursor(QtCore.Qt.CursorShape.ClosedHandCursor)
            return
        if event.button() == QtCore.Qt.MouseButton.RightButton:
            if self.tool != "select" or self.template:
                self.set_tool("select")
            return
        if event.button() != QtCore.Qt.MouseButton.LeftButton:
            return
        x, y = self.to_plan(pos)
        self._press = {"pos": pos, "plan": (x, y), "under": self._under(pos),
                       "add": bool(event.modifiers() & (QtCore.Qt.KeyboardModifier.ShiftModifier
                                                        | QtCore.Qt.KeyboardModifier.ControlModifier)),
                       "free": bool(event.modifiers() & QtCore.Qt.KeyboardModifier.ControlModifier)}
        if self.template:
            return
        if self.tool in ("room", "site"):
            sx, sy = sketching.snap_point(self.concept, x, y, self._catch())
            self._drag = {"kind": self.tool, "from": (sx, sy), "to": (sx, sy)}
        elif self.tool == "free":
            self._drag = {"kind": "free", "points": [(x, y)]}

    def mouseMoveEvent(self, event):
        pos = event.position()
        if self._pan is not None:
            start, origin = self._pan
            self.origin = origin + (pos - start)
            self._fitted = True
            self.update()
            return
        x, y = self.to_plan(pos)
        if self._press is None:
            under = self._under(pos) if self.tool in ("select", "relation") and not self.template else None
            if under != self._hover:
                was, self._hover = self._hover, under
                self._cursor_for(under)
                if under is not None and under[0] == "flip":    # (0.665) what a click on that arrow does
                    self.hint.emit(t("concept.hint.flip_" + under[2]))
                elif was is not None and was[0] == "flip":
                    self.hint.emit(self._tool_hint())
                self.update()
            if self.template or self.tool != "select":
                self._hover_point = (x, y)
                if self.tool in ("door", "window") and not self.template:   # (0.664) what a click here would make
                    self._preview = self._tool_preview(
                        x, y, bool(event.modifiers() & QtCore.Qt.KeyboardModifier.ControlModifier))
                self.update()
            return
        moved = (pos - self._press["pos"]).manhattanLength() >= MOVE_PX
        drag = self._drag
        if drag is None and moved and self.tool == "select" and not self.template:
            drag = self._drag = self._start_drag()
        if drag is None:
            return
        kind = drag["kind"]
        if kind == "move":
            dx, dy = x - self._press["plan"][0], y - self._press["plan"][1]
            if event.modifiers() & QtCore.Qt.KeyboardModifier.ControlModifier:
                drag["delta"], drag["lines"] = (dx, dy), (None, None)
            else:
                sx, sy, at_x, at_y = sketching.snap_move(self.concept, drag["uids"], dx, dy, self._catch())
                drag["delta"], drag["lines"] = (sx, sy), (at_x, at_y)
        elif kind == "stretch":
            drag["box"] = sketching.stretch(self.concept, drag["uid"], drag["start"], drag["handle"], x, y,
                                            0.0 if event.modifiers() & QtCore.Qt.KeyboardModifier.ControlModifier
                                            else self._catch())
        elif kind in ("room", "site"):
            drag["to"] = sketching.snap_point(self.concept, x, y, self._catch())
        elif kind == "free":
            if math.hypot(x - drag["points"][-1][0], y - drag["points"][-1][1]) * self.scale >= 3.0:
                drag["points"].append((x, y))
        elif kind == "box":
            drag["to"] = (x, y)
        elif kind == "door":                            # (0.664) along its wall — or to another wall of its rooms
            rel = self.concept.relations.get(drag["uid"])
            free = bool(event.modifiers() & QtCore.Qt.KeyboardModifier.ControlModifier)
            drag["trial"] = self._door_trial(rel, x, y, free) if rel is not None else None
        elif kind == "window":                          # (0.664) along its room's walls to the outside
            free = bool(event.modifiers() & QtCore.Qt.KeyboardModifier.ControlModifier)
            drag["trial"] = self._window_trial(drag["room"], drag["index"], x, y, free)
        self.update()

    def _start_drag(self):
        under = self._press["under"]
        if under is not None and under[0] == "flip":    # (an arrow of the door is clicked, not dragged)
            return {"kind": "none"}
        if under is not None and under[0] == "door":
            if under[1] not in self.concept.relations:
                return {"kind": "none"}
            self.select(relation=under[1])
            return {"kind": "door", "uid": under[1], "trial": None}
        if under is not None and under[0] == "window":
            room, _sep, index = under[1].partition("#w")
            if room not in self.concept.spaces or not index.isdigit():
                return {"kind": "none"}
            self.select(window=under[1])
            return {"kind": "window", "room": room, "index": int(index), "trial": None}
        if under is None or under[0] in ("relation", "boundary"):
            # (a press on a room's very edge finds its boundary: dragged, it is still the room that moves)
            room = sketching.hit_room(self.concept, *self._press["plan"])
            if room is None:
                return {"kind": "box", "from": self._press["plan"], "to": self._press["plan"]}
            under = ("room", room)
        if under[0] == "handle":
            space = self.concept.spaces[under[1]]
            return {"kind": "stretch", "uid": space.uid, "handle": under[2], "start": tuple(space.box()),
                    "box": tuple(space.box())}
        uid = under[1]
        if uid not in self.rooms:
            self.select(self.rooms + [uid] if self._press["add"] else [uid])
        uids = [u for u in self.rooms if not self.concept.spaces[u].is_locked("position")]
        if not uids:
            self.hint.emit(t("concept.hint.locked"))
            return {"kind": "none"}
        return {"kind": "move", "uids": uids, "delta": (0.0, 0.0), "lines": (None, None)}

    def mouseReleaseEvent(self, event):
        if self._pan is not None:
            self._pan = None
            self.setCursor(QtCore.Qt.CursorShape.ArrowCursor if self.tool == "select"
                           else QtCore.Qt.CursorShape.CrossCursor)
            return
        if event.button() != QtCore.Qt.MouseButton.LeftButton or self._press is None:
            return
        press, drag = self._press, self._drag
        self._press, self._drag = None, None
        x, y = self.to_plan(event.position())
        if drag is None:
            self._clicked(press, x, y)
        elif drag["kind"] == "move":
            dx, dy = drag["delta"]
            if abs(dx) > 1e-6 or abs(dy) > 1e-6:
                self.asked.emit("concept.space.move", {"uids": list(drag["uids"]), "dx": round(dx, 4),
                                                       "dy": round(dy, 4)})
        elif drag["kind"] == "stretch":
            if any(abs(a - b) > 1e-6 for a, b in zip(drag["box"], drag["start"])):
                self.asked.emit("concept.space.resize", {"uid": drag["uid"],
                                                         "box": [round(float(v), 4) for v in drag["box"]]})
        elif drag["kind"] in ("room", "site"):
            (x0, y0), (x1, y1) = drag["from"], drag["to"]
            box = [round(min(x0, x1), 4), round(min(y0, y1), 4), round(max(x0, x1), 4), round(max(y0, y1), 4)]
            if box[2] - box[0] >= 0.30 and box[3] - box[1] >= 0.30:
                if drag["kind"] == "site":
                    self.asked.emit("concept.site.set", {"rect": box})
                    self.set_tool("select")
                elif self.concept.mode == "dimensioned":
                    self.asked.emit("concept.space.create", {"rect": box})
                else:                                   # (free mode: a bubble of that size, made regular later)
                    self.asked.emit("concept.space.create", {
                        "x": (box[0] + box[2]) / 2.0, "y": (box[1] + box[3]) / 2.0, "w": box[2] - box[0],
                        "h": box[3] - box[1], "shape": "ellipse"})
            elif drag["kind"] == "room":
                self._clicked(press, x, y)
        elif drag["kind"] == "free":
            ring = sketching.closed_outline(drag["points"], max(0.05, 6.0 / self.scale))
            if ring is not None:
                self.asked.emit("concept.space.create", {"outline": ring})
            else:
                self.hint.emit(t("concept.hint.free_again"))
        elif drag["kind"] == "box":
            (x0, y0), (x1, y1) = drag["from"], drag["to"]
            found = sketching.rooms_in(self.concept, x0, y0, x1, y1)
            walls = [] if found else self._walls_in(x0, y0, x1, y1)
            if walls:                                   # (0.664) no room wholly inside: the walls it crosses
                self.select(boundaries=self.boundaries + walls if press["add"] else walls)
            else:
                self.select(self.rooms + [u for u in found if u not in self.rooms] if press["add"] else found)
        elif drag["kind"] == "door":
            trial, now = drag.get("trial"), self._doors.get(drag["uid"])
            if trial is not None and (now is None or now[0].uid != trial["seat"][0].uid
                                      or abs(now[2] - trial["seat"][2]) > 1e-4):
                self.asked.emit("concept.relation.update", {"uid": drag["uid"], "seg": trial["seg"],
                                                            "position": trial["position"]})
        elif drag["kind"] == "window":
            trial = drag.get("trial")
            if trial is not None:
                source = "{}#w{}".format(trial["room"], trial["index"])
                now = next((w for w in self._windows if w.source == source), None)
                new = next((w for w in trial["windows"] if w.source == source), None)
                if new is not None and (now is None or now.seg != new.seg or abs(now.centre - new.centre) > 1e-4):
                    self.asked.emit("concept.window.place", {"room": trial["room"], "index": trial["index"],
                                                             "side": trial["place"][0], "t": trial["place"][1]})
        self.update()

    def _walls_in(self, x0, y0, x1, y1):
        """The walls a rectangle dragged on the board crosses or holds (Segment.uid, in the topology's order)."""
        if self._topo is None:
            return []
        lo_x, hi_x, lo_y, hi_y = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
        out = []
        for seg in self._topo.segments:
            if not topology.is_wall(self.kind_of(seg)[0]):
                continue
            (c_lo, c_hi), (a_lo, a_hi) = ((lo_x, hi_x), (lo_y, hi_y)) if seg.orient == "v" else \
                ((lo_y, hi_y), (lo_x, hi_x))
            if c_lo <= seg.c <= c_hi and seg.lo <= a_hi and seg.hi >= a_lo:
                out.append(seg.uid)
        return out

    def _clicked(self, press, x, y):
        under = press["under"]
        if self.template or self.tool == "room":
            # a library room in hand, placed where clicked — or, with the tool alone, a room of the usual size.
            # Dimensioned: a rectangle already (its sides caught by the others'); free: a bubble
            params = {"x": round(x, 3), "y": round(y, 3)}
            if self.template:
                params["template"] = self.template
            if self.concept.mode == "dimensioned":
                w, h = self.ghost if self.template and self.ghost else USUAL_SIZE
                sx, sy = sketching.snap_point(self.concept, x - w / 2.0, y - h / 2.0, self._catch())
                params["rect"] = [round(sx, 4), round(sy, 4), round(sx + w, 4), round(sy + h, 4)]
            self.asked.emit("concept.space.create", params)
            return
        if self.tool == "relation":
            room = sketching.hit_room(self.concept, x, y)
            if not self._pending:
                if room:
                    self._pending = room
                    self.select([room])
                    self.hint.emit(self._tool_hint())
            elif room != self._pending:
                params = {"a": self._pending, "kind": self.relation_kind}
                if room:
                    params["b"] = room
                self._pending = ""
                self.asked.emit("concept.relation.create", params)
                self.hint.emit(self._tool_hint())
            return
        if self.tool in ("door", "window"):             # (0.664) a click on a wall: a door or a window there
            preview = self._tool_preview(x, y, bool(press.get("free")))
            if preview is None:
                self.hint.emit(t("concept.hint.{}_nowhere".format(self.tool)))
            elif preview["kind"] == "door":
                self.asked.emit("concept.door.place", {"boundary": preview["boundary"],
                                                       "position": preview["position"]})
            else:
                self.asked.emit("concept.window.place", {"room": preview["room"], "side": preview["place"][0],
                                                         "t": preview["place"][1]})
            self._preview = None
            return
        if self.tool != "select":
            return
        if under is not None and under[0] in ("door", "window") and press["add"] and self.boundaries:
            # (walls being chosen together: Shift / Ctrl on a door or a window is its wall — a short wall is all door)
            seat = self._doors.get(under[1]) if under[0] == "door" else None
            window = next((w for w in self._windows if w.source == under[1]), None)
            seg_uid = seat[0].uid if seat is not None else (window.seg if window is not None else "")
            if seg_uid:
                under = ("boundary", seg_uid)
        if under is None:
            if not press["add"]:
                self.select()
        elif under[0] == "flip":                        # (0.665) the door turned: to the other side, or its hinges
            if under[1] in self.concept.relations:
                self.asked.emit("concept.door.flip", {"relation": under[1], "what": under[2]})
        elif under[0] in ("room", "handle"):
            uid = under[1]
            if press["add"]:
                self.select([u for u in self.rooms if u != uid] if uid in self.rooms else self.rooms + [uid])
            else:
                self.select([uid])
        elif under[0] in ("relation", "door"):          # (a door is its relation's: its position is that one's)
            self.select(relation=under[1])
        elif under[0] == "window":
            self.select(window=under[1])
        elif under[0] == "boundary":
            uid = under[1]
            if press["add"]:                            # (0.664) Shift / Ctrl: one more wall — or one less
                self.select(boundaries=[u for u in self.boundaries if u != uid] if uid in self.boundaries
                            else self.boundaries + [uid])
            else:
                self.select(boundary=uid)

    # a room dragged from the library's list: shown under the mouse while over the board, placed where it is dropped
    # (one room — the list clicked instead leaves it in hand, to place again and again)

    def dragEnterEvent(self, event):
        data = event.mimeData()
        if not data.hasFormat(MIME):
            return
        self.dragged_in.emit(bytes(data.data(MIME)).decode("utf-8"))
        if self.template:
            self._hover_point = self.to_plan(event.position())
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        if self.template and event.mimeData().hasFormat(MIME):
            self._hover_point = self.to_plan(event.position())
            self.update()
            event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        self._hover_point, self.ghost = None, None
        self.set_tool("select")

    def dropEvent(self, event):
        if not self.template or not event.mimeData().hasFormat(MIME):
            return
        x, y = self.to_plan(event.position())
        self._clicked({"under": None, "add": False}, x, y)
        self._hover_point, self.ghost = None, None
        self.set_tool("select")
        self.setFocus()
        event.setDropAction(QtCore.Qt.DropAction.CopyAction)    # (never a move: the list keeps its room)
        event.accept()

    def mouseDoubleClickEvent(self, event):
        if event.button() == QtCore.Qt.MouseButton.MiddleButton:
            self.fit()

    def wheelEvent(self, event):
        steps = event.angleDelta().y() / 120.0
        if steps:
            self.zoom_at(event.position(), 1.2 ** steps)

    def leaveEvent(self, event):
        self._hover, self._hover_point = None, None
        self.update()

    def _cursor_for(self, under):
        if self.tool != "select":
            return
        shape = QtCore.Qt.CursorShape.ArrowCursor
        if under is not None and under[0] == "handle":
            shape = {"W": QtCore.Qt.CursorShape.SizeHorCursor, "E": QtCore.Qt.CursorShape.SizeHorCursor,
                     "S": QtCore.Qt.CursorShape.SizeVerCursor, "N": QtCore.Qt.CursorShape.SizeVerCursor,
                     "SW": QtCore.Qt.CursorShape.SizeBDiagCursor, "NE": QtCore.Qt.CursorShape.SizeBDiagCursor,
                     "NW": QtCore.Qt.CursorShape.SizeFDiagCursor, "SE": QtCore.Qt.CursorShape.SizeFDiagCursor}[under[2]]
        elif under is not None and under[0] in ("door", "window"):
            shape = QtCore.Qt.CursorShape.OpenHandCursor    # (0.664: it can be dragged along its wall)
        elif under is not None and under[0] == "room":
            shape = QtCore.Qt.CursorShape.SizeAllCursor if under[1] in self.rooms else \
                QtCore.Qt.CursorShape.PointingHandCursor
        elif under is not None:
            shape = QtCore.Qt.CursorShape.PointingHandCursor
        self.setCursor(shape)

    # ------------------------------------------------------------ the keyboard

    def event(self, event):
        """The keys typed on the board are the board's: a letter, Delete, Esc or an arrow is not one of the window's
        shortcuts (a 3D tool's letter would start drawing on a view that is not shown). Ctrl+Z, Ctrl+S… stay the
        window's — but Ctrl+A, which chooses every room here."""
        if event.type() == QtCore.QEvent.Type.ShortcutOverride:
            mods = event.modifiers() & (QtCore.Qt.KeyboardModifier.ControlModifier
                                        | QtCore.Qt.KeyboardModifier.AltModifier
                                        | QtCore.Qt.KeyboardModifier.MetaModifier)
            ours = not mods and not (QtCore.Qt.Key.Key_F1 <= event.key() <= QtCore.Qt.Key.Key_F35)
            if ours or (mods == QtCore.Qt.KeyboardModifier.ControlModifier and event.key() == QtCore.Qt.Key.Key_A):
                event.accept()
                return True
        if event.type() == QtCore.QEvent.Type.ToolTip:  # (0.683) a schematic piece under the mouse: what it is
            name = self._piece_at(event.pos())
            if name:
                QtWidgets.QToolTip.showText(event.globalPos(), name, self)
                return True
            QtWidgets.QToolTip.hideText()
        return super().event(event)

    def keyPressEvent(self, event):
        key = event.key()
        if key == QtCore.Qt.Key.Key_Escape:
            if self._drag is not None or self._press is not None:
                self._drag, self._press = None, None
            elif self.tool != "select" or self.template:
                self.set_tool("select")
            else:
                self.select()
            self.update()
        elif key in (QtCore.Qt.Key.Key_Delete, QtCore.Qt.Key.Key_Backspace):
            self.delete_chosen()
        elif key == QtCore.Qt.Key.Key_F or key == QtCore.Qt.Key.Key_Home:
            self.fit()
        elif key == QtCore.Qt.Key.Key_A and event.modifiers() & QtCore.Qt.KeyboardModifier.ControlModifier:
            if self.boundaries:                         # (0.664) with a wall chosen: every wall
                self.select(boundaries=self.walls("all"))
            else:
                self.select([s.uid for s in self.concept.ordered()])
        elif key in (QtCore.Qt.Key.Key_Left, QtCore.Qt.Key.Key_Right, QtCore.Qt.Key.Key_Up, QtCore.Qt.Key.Key_Down) \
                and self.rooms:
            step = 0.01 if event.modifiers() & QtCore.Qt.KeyboardModifier.ShiftModifier else 0.10
            dx = {QtCore.Qt.Key.Key_Left: -step, QtCore.Qt.Key.Key_Right: step}.get(key, 0.0)
            dy = {QtCore.Qt.Key.Key_Down: -step, QtCore.Qt.Key.Key_Up: step}.get(key, 0.0)
            self.asked.emit("concept.space.move", {"uids": list(self.rooms), "dx": dx, "dy": dy})
        else:
            super().keyPressEvent(event)

    def delete_chosen(self):
        """What is chosen, deleted: rooms, a relation (its door with it), a window — and of boundaries, what was
        said of them taken back (worked out again)."""
        if self.rooms:
            self.asked.emit("concept.space.delete", {"uids": list(self.rooms)})
        elif self.relation:
            self.asked.emit("concept.relation.delete", {"uids": [self.relation]})
        elif self.pane:
            room, _sep, index = self.pane.partition("#w")
            if index.isdigit():
                self.asked.emit("concept.window.remove", {"room": room, "index": int(index)})
        else:
            keys = [k for k in self.boundary_keys() if k in self.concept.boundaries]
            if keys:
                self.asked.emit("concept.boundary.set", {"keys": keys, "kind": "auto"})

    # ------------------------------------------------------------ painting

    def _ink_on(self, fill):
        dark, light = theme.colour("header"), theme.colour("header_text")
        if dark.lightness() > light.lightness():
            dark, light = light, dark
        return dark if fill.lightness() > 128 else light

    def _room_fill(self, space):
        concept = self.concept
        zone = concept.zones.get(space.zone)
        value = space.color or (zone.color if zone is not None else "")
        colour = QtGui.QColor(value) if value else QtGui.QColor(theme.colour("card"))
        if not colour.isValid():
            colour = QtGui.QColor(theme.colour("card"))
        return colour

    def _worst(self):
        """{room uid: "error" | "warning"} of the rooms the issues are about."""
        out = {}
        for issue in self.issues:
            if issue.severity not in (validate.ERROR, validate.WARNING):
                continue
            for uid in issue.spaces:
                if out.get(uid) != validate.ERROR:
                    out[uid] = issue.severity
        return out

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        p.fillRect(self.rect(), theme.colour("canvas"))
        concept = self.concept
        if self.show_grid:
            self._paint_grid(p)
        if concept.site.rect:
            pen = QtGui.QPen(theme.colour("muted"), 1.4, QtCore.Qt.PenStyle.DashDotLine)
            p.setPen(pen)
            p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
            p.drawRect(self._rect(concept.site.rect))
            self._paint_north(p)
        if not concept.spaces and self._drag is None:
            self._paint_empty(p)
        self._paint_zones(p)
        worst = self._worst()
        moving = self._drag if self._drag is not None and self._drag["kind"] in ("move", "stretch") else None
        for space in sorted(concept.spaces.values(), key=lambda s: (-s.area(), s.uid)):
            box = space.box()
            ghost = False
            if moving is not None and moving["kind"] == "move" and space.uid in moving["uids"]:
                dx, dy = moving["delta"]
                box, ghost = (box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy), True
            elif moving is not None and moving["kind"] == "stretch" and space.uid == moving["uid"]:
                box, ghost = moving["box"], True
            self._paint_room(p, space, box, worst.get(space.uid), ghost)
        if self._topo is not None and moving is None:
            self._paint_boundaries(p)
        if self.show_relations:
            self._paint_relations(p)
        self._paint_selection(p)
        self._paint_drag(p)
        p.end()

    def _paint_grid(self, p):
        step = 1.0
        while step * self.scale < 14.0:
            step *= 5.0 if str(step).startswith("1") else 2.0
        x0, y1 = self.to_plan(QtCore.QPointF(0, 0))
        x1, y0 = self.to_plan(QtCore.QPointF(self.width(), self.height()))
        pen = QtGui.QPen(theme.colour("grid"), 1.0)
        p.setPen(pen)
        x = math.floor(x0 / step) * step
        while x <= x1:
            sx = self.to_screen(x, 0).x()
            p.drawLine(QtCore.QPointF(sx, 0), QtCore.QPointF(sx, self.height()))
            x += step
        y = math.floor(y0 / step) * step
        while y <= y1:
            sy = self.to_screen(0, y).y()
            p.drawLine(QtCore.QPointF(0, sy), QtCore.QPointF(self.width(), sy))
            y += step
        # the scale, said: a bar of a round length at the bottom left
        length = step if step * self.scale >= 60 else step * 5
        bar = QtCore.QRectF(14, self.height() - 22, length * self.scale, 4)
        p.fillRect(bar, theme.colour("muted"))
        p.setPen(theme.colour("muted"))
        p.drawText(QtCore.QPointF(bar.right() + 6, bar.bottom() + 3), "{} m".format(number(length, 0)))

    def _paint_north(self, p):
        site = self.concept.site
        rect = self._rect(site.rect)
        centre = QtCore.QPointF(rect.right() - 20, rect.top() + 22)
        angle = math.radians(float(site.north))
        tip = QtCore.QPointF(centre.x() + math.cos(angle) * 13, centre.y() - math.sin(angle) * 13)
        p.setPen(QtGui.QPen(theme.colour("muted"), 1.6))
        p.drawLine(centre, tip)
        p.drawEllipse(centre, 3.0, 3.0)
        p.drawText(QtCore.QPointF(tip.x() + math.cos(angle) * 6 - 4, tip.y() - math.sin(angle) * 6 + 4), "N")

    def _paint_empty(self, p):
        p.setPen(theme.colour("muted"))
        font = QtGui.QFont(self.font())
        font.setPointSizeF(font.pointSizeF() + 1.5)
        p.setFont(font)
        p.drawText(self.rect().adjusted(40, 40, -40, -40), QtCore.Qt.AlignmentFlag.AlignCenter
                   | QtCore.Qt.TextFlag.TextWordWrap, t("concept.board.empty"))
        p.setFont(self.font())

    def _paint_zones(self, p):
        concept = self.concept
        groups = {}
        for space in concept.spaces.values():
            if space.zone in concept.zones:
                groups.setdefault(space.zone, []).append(space.box())
        for uid in sorted(groups):
            zone, boxes = concept.zones[uid], groups[uid]
            box = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes),
                   max(b[3] for b in boxes))
            rect = self._rect(box).adjusted(-9, -9, 9, 9)
            colour = QtGui.QColor(zone.color) if QtGui.QColor(zone.color).isValid() else theme.colour("muted")
            soft = QtGui.QColor(colour)
            soft.setAlpha(34)
            p.setBrush(soft)
            p.setPen(QtGui.QPen(colour, 1.0, QtCore.Qt.PenStyle.DotLine))
            p.drawRoundedRect(rect, 10, 10)
            p.setPen(theme.colour("muted"))
            small = QtGui.QFont(self.font())
            small.setPointSizeF(max(6.5, small.pointSizeF() - 1.5))
            p.setFont(small)
            p.drawText(QtCore.QPointF(rect.left() + 6, rect.top() - 3), zone.name)
            p.setFont(self.font())

    def _paint_room(self, p, space, box, worst, ghost):
        rect = self._rect(box)
        fill = self._room_fill(space)
        regular = bool(space.rect)
        body = QtGui.QColor(fill)
        body.setAlpha(150 if ghost else (235 if regular else 175))
        edge = theme.colour("text") if regular else theme.colour("muted")
        if worst == validate.ERROR:
            edge = theme.colour("fail")
        elif worst == validate.WARNING:
            edge = theme.colour("attention")
        pen = QtGui.QPen(edge, 1.2 if worst is None else 2.2)
        if not regular:
            pen.setStyle(QtCore.Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.setBrush(body)
        if regular or ghost or space.shape == "rect":
            p.drawRect(rect)
        elif space.shape == "ellipse":
            p.drawEllipse(rect)
        else:
            if len(space.outline) >= 3:
                p.drawPolygon(QtGui.QPolygonF([self.to_screen(q[0], q[1]) for q in space.outline]))
            else:
                p.drawRect(rect)
        if space.exterior:                              # an outdoor space: hatched lightly
            hatch = QtGui.QBrush(theme.colour("muted"), QtCore.Qt.BrushStyle.BDiagPattern)
            p.setBrush(hatch)
            p.setPen(QtCore.Qt.PenStyle.NoPen)
            p.setOpacity(0.25)
            p.drawRect(rect)
            p.setOpacity(1.0)
        if self.show_finishes and not ghost and space.uid in self._finishes:
            self._paint_finishes(p, space.uid)          # (0.700) its floor and its accent wall, under the furniture
        if self.show_furniture and not ghost and space.uid in self._furniture:
            self._paint_furniture(p, space.uid)         # (0.683) its furniture study, under its name
        if rect.width() < 26 or rect.height() < 16:
            return
        ink = self._ink_on(fill)
        p.setPen(ink)
        name = QtGui.QFont(self.font())
        name.setBold(True)
        p.setFont(name)
        metrics = QtGui.QFontMetricsF(name)
        words = (space.name or space.code or space.uid).split(" ")
        room = rect.width() - 12                        # (what is measured and what is drawn differ by a pixel or two)
        lines = [" ".join(words)]
        if metrics.horizontalAdvance(lines[0]) > room and len(words) > 1 and rect.height() >= 3.2 * metrics.height():
            # (a name wider than its room: on two lines, broken where the two are most alike in length)
            cut = min(range(1, len(words)), key=lambda k: abs(len(" ".join(words[:k])) - len(" ".join(words[k:]))))
            lines = [" ".join(words[:cut]), " ".join(words[cut:])]
        lines = [metrics.elidedText(line, QtCore.Qt.TextElideMode.ElideRight, room) for line in lines]
        named = len(lines)
        # what its label says: its clear area between its walls once regular (what the area wanted is compared
        # with); while it is a sketch or being dragged, its rectangle's
        area = (box[2] - box[0]) * (box[3] - box[1]) if ghost or space.uid not in self._net else self._net[space.uid]
        small = QtGui.QFont(self.font())
        if small.pointSizeF() > 0:
            small.setPointSizeF(max(6.5, small.pointSizeF() - 1.0))
        fine = QtGui.QFontMetricsF(small)
        if rect.height() >= 34:
            # (the area against the one wanted; in a narrow room the area alone, and nothing sooner than a cut one)
            said = ["{} m²".format(number(area, 1)), number(area, 1)]
            if space.target_area > 0:
                said.insert(0, "{} / {} m²".format(number(area, 1), number(space.target_area, 1)))
            fits = next((text for text in said if fine.horizontalAdvance(text) <= room), None)
            if fits:
                lines.append(fits)
        if ghost and rect.height() >= 50:
            size = "{} × {} m".format(number(box[2] - box[0]), number(box[3] - box[1]))
            if fine.horizontalAdvance(size) <= room:
                lines.append(size)
        height = metrics.height()
        top = rect.center().y() - height * len(lines) / 2.0
        flags = QtCore.Qt.AlignmentFlag.AlignCenter | QtCore.Qt.TextFlag.TextDontClip
        for i, line in enumerate(lines):
            if i == named:
                p.setFont(small)
            p.drawText(QtCore.QRectF(rect.left() + 4, top + i * height, rect.width() - 8, height), flags, line)
        p.setFont(self.font())
        marks = []
        if space.locked or space.locks:
            marks.append("🔒")
        state = self.states.get(space.uid)
        if state in ("manual", "deleted"):
            marks.append("✎")
        if marks and rect.width() >= 40:
            p.drawText(QtCore.QRectF(rect.left() + 3, rect.top() + 2, rect.width() - 6, height),
                       QtCore.Qt.AlignmentFlag.AlignRight, " ".join(marks))

    def _paint_boundaries(self, p):
        thick = {}
        from ..model import concept_bim
        for seg in self._topo.segments:
            kind, wall_type = self._kinds.get(seg.uid, ("wall", ""))
            a, b = seg.ends()
            pa, pb = self.to_screen(*a), self.to_screen(*b)
            if topology.is_wall(kind):
                if wall_type not in thick:
                    thick[wall_type] = concept_bim.thickness_of(wall_type)
                width = max(2.0, thick[wall_type] * self.scale)
                pen = QtGui.QPen(theme.colour("text"), width, QtCore.Qt.PenStyle.SolidLine,
                                 QtCore.Qt.PenCapStyle.SquareCap)
            elif kind == "virtual":
                pen = QtGui.QPen(theme.colour("muted"), 1.6, QtCore.Qt.PenStyle.DashLine)
            else:                                       # a kind this version does not generate yet: said by a dot line
                pen = QtGui.QPen(theme.colour("attention"), 2.0, QtCore.Qt.PenStyle.DotLine)
            p.setPen(pen)
            p.drawLine(pa, pb)
        # the doors: a gap in the wall and its leaf, where the relation of access puts it (0.664: as door_seat puts
        # it — the one being dragged, where it would stand; the one chosen, in the selection's colour)
        drag = self._drag if self._drag is not None and self._drag["kind"] in ("door", "window") else None
        measured = None
        for uid, seat in self._doors.items():
            moving = drag is not None and drag["kind"] == "door" and drag["uid"] == uid
            if moving and drag.get("trial") is not None:
                seat = drag["trial"]["seat"]
                measured = (seat[0], seat[2], seat[1])
                swing = drag["trial"].get("swing")      # (0.665: as it would open there)
            else:
                swing = self._swings.get(uid)
            self._paint_door(p, seat, "select" if moving or uid == self.relation else "accent_strong", swing)
        # (0.662) the windows: a gap in the wall with its frame and its glass, where the rules — or (0.664) the
        # architect — put them
        windows = self._windows
        if drag is not None and drag["kind"] == "window" and drag.get("trial") is not None:
            windows = drag["trial"]["windows"]
            source = "{}#w{}".format(drag["room"], drag["index"])
            for window in windows:
                if window.source == source and self._topo.segment(window.seg) is not None:
                    measured = (self._topo.segment(window.seg), window.centre, window.width)
        for window in windows:
            self._paint_window(p, window, "select" if window.source == self.pane else "accent_strong")
        preview = self._preview if self._drag is None and self.tool in ("door", "window") else None
        if preview is not None:                         # the tool in hand: what a click here would make
            p.setOpacity(0.85)
            if preview["kind"] == "door":
                self._paint_door(p, preview["seat"], "select", preview.get("swing"))
                measured = (preview["seat"][0], preview["seat"][2], preview["seat"][1])
            else:
                for window in preview["windows"]:
                    if window.room == preview["room"] and window.index == preview["index"]:
                        self._paint_window(p, window, "select")
                        if self._topo.segment(window.seg) is not None:
                            measured = (self._topo.segment(window.seg), window.centre, window.width)
            p.setOpacity(1.0)
        if measured is not None:
            self._paint_clearances(p, *measured)

    def _paint_finishes(self, p, uid):
        """(0.700) A room's finishes, schematic: its floor between its walls in the colour of its finish's material,
        the pieces' joints drawn when they are big enough on the screen (staggered, or turned 45°, as the pattern
        lays them); its accent wall a thick line of its finish's colour along the wall's face."""
        said = self._finishes[uid]
        floor = said.get("floor")
        p.save()
        if floor and len(said.get("outline") or ()) >= 3:
            shape = QtGui.QPolygonF([self.to_screen(x, y) for x, y in said["outline"]])
            tint = QtGui.QColor(floor["colour"])
            tint.setAlpha(150)
            p.setPen(QtCore.Qt.PenStyle.NoPen)
            p.setBrush(tint)
            p.drawPolygon(shape)
            w, h = float(floor.get("w") or 0.0), float(floor.get("h") or 0.0)
            if floor.get("pattern") != "continuo" and min(w, h) * self.scale >= FINISH_JOINTS:
                path = QtGui.QPainterPath()
                path.addPolygon(shape)
                p.setClipPath(path)
                joint = QtGui.QColor(tint).darker(150)
                joint.setAlpha(110)
                p.setPen(QtGui.QPen(joint, 0.7))
                self._paint_joints(p, said["outline"], floor["pattern"], w, h)
        accent = said.get("accent")
        if accent and accent.get("lines"):
            p.setClipping(False)
            width = 5.0
            colour = QtGui.QColor(accent["colour"])
            edge = QtGui.QPen(colour.darker(220), width + 2.0, QtCore.Qt.PenStyle.SolidLine,
                              QtCore.Qt.PenCapStyle.FlatCap)          # (a dark edge: seen on any floor's colour)
            body = QtGui.QPen(colour, width, QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.FlatCap)
            inside = (width / 2.0 + 2.0) / self.scale  # (in from the face: the wall is drawn over the line)
            for a, b in accent["lines"]:
                dx, dy = b[0] - a[0], b[1] - a[1]
                length = math.hypot(dx, dy) or 1.0
                nx, ny = -dy / length * inside, dx / length * inside      # (the room on the left)
                ends = (self.to_screen(a[0] + nx, a[1] + ny), self.to_screen(b[0] + nx, b[1] + ny))
                for pen in (edge, body):
                    p.setPen(pen)
                    p.drawLine(*ends)
        p.restore()

    def _paint_joints(self, p, outline, pattern, w, h):
        """The joints of a floor's pieces (w along x, h across), over its outline's box: rows, the joints of each row
        staggered by half a piece where the pattern is (boards, running bond), everything turned 45° on a diagonal."""
        xs, ys = [q[0] for q in outline], [q[1] for q in outline]
        x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
        turn = pattern == "diagonal"
        if turn:                                        # (turned about the middle: a square box round it)
            cx, cy, r = (x0 + x1) / 2.0, (y0 + y1) / 2.0, math.hypot(x1 - x0, y1 - y0) / 2.0
            x0, y0, x1, y1 = cx - r, cy - r, cx + r, cy + r
            c = s = math.sqrt(0.5)

            def at(x, y):
                return self.to_screen(cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c)
        else:
            at = self.to_screen
        stagger = pattern in ("desencontrado", "reguas", "espinha", "opus", "flamengo")
        rows = int(math.ceil((y1 - y0) / h)) + 1
        if rows > 400:
            return
        for k in range(rows + 1):
            y = y0 + k * h
            p.drawLine(at(x0, y), at(x1, y))
            if k == rows:
                break
            shift = (w / 2.0) if stagger and k % 2 else 0.0
            x = x0 - shift
            n = 0
            while x <= x1 and n < 600:
                p.drawLine(at(x, y), at(x, min(y + h, y1)))
                x += w
                n += 1

    def _paint_furniture(self, p, uid):
        """(0.683) A room's furniture study, schematic, under the room's name: each piece its outline (what hangs
        on the wall over another, in dashes), the spaces the pieces are used from a light tint; with the board
        near enough (FURNITURE_NAMES px a metre), what each piece is, written in it — farther, the mouse over it
        says it. A study out of date — its room, its door or its window changed since — is drawn in grey dashes
        with no tint: it is not to be read as true."""
        found = self._furniture[uid]
        x0, y0 = found["at"]
        stale = found["state"] != "current"
        small = QtGui.QFont(self.font())
        if small.pointSizeF() > 0:
            small.setPointSizeF(max(6.0, small.pointSizeF() - 1.5))
        fine = QtGui.QFontMetricsF(small)
        index = 0 if lang() == "pt" else 1

        def shape_of(ring):
            return QtGui.QPolygonF([self.to_screen(x0 + q[0], y0 + q[1]) for q in ring])
        p.save()
        p.setFont(small)
        if not stale:
            tint = QtGui.QColor(theme.colour("accent"))
            tint.setAlpha(34)
            p.setPen(QtCore.Qt.PenStyle.NoPen)
            p.setBrush(tint)
            for use in found["uses"]:
                if not use.get("soft"):
                    p.drawPolygon(shape_of(use["ring"]))
        for piece in found["pieces"]:
            shape = shape_of(piece["ring"])
            high = float(piece.get("base") or 0.0) >= FURNITURE_HIGH
            pen = QtGui.QPen(theme.colour("muted" if stale or high else "text"), 1.0)
            if stale or high:
                pen.setStyle(QtCore.Qt.PenStyle.DashLine)
            fill = QtGui.QColor(theme.colour("card"))
            fill.setAlpha(0 if stale or high else 150)
            p.setPen(pen)
            p.setBrush(fill)
            p.drawPolygon(shape)
            if stale or high or self.scale < FURNITURE_NAMES:
                continue
            names = list(piece.get("names") or ()) + ["", ""]
            name = names[index] or names[0]
            box = shape.boundingRect()
            if name and fine.horizontalAdvance(name) <= box.width() - 4 and fine.height() <= box.height() - 2:
                p.setPen(theme.colour("muted"))
                p.drawText(box, QtCore.Qt.AlignmentFlag.AlignCenter, name)
        p.restore()

    def _paint_door(self, p, seat, colour, swing=None):
        """A door: a gap in its wall, its leaf open into the room it opens into — hinged on the jamb its hinges are
        on — and its swing (0.665: as core/concept/doors has them; swing None: towards the boundary's first room)."""
        seg, width, centre = seat
        lo, hi = centre - width / 2.0, centre + width / 2.0
        a = self.to_screen(seg.c, lo) if seg.orient == "v" else self.to_screen(lo, seg.c)
        b = self.to_screen(seg.c, hi) if seg.orient == "v" else self.to_screen(hi, seg.c)
        wall_px = max(2.0, self._wall_half(seg.uid) * 2.0 * self.scale)
        p.setPen(QtGui.QPen(theme.colour("canvas"), wall_px + 1.5, QtCore.Qt.PenStyle.SolidLine,
                            QtCore.Qt.PenCapStyle.FlatCap))
        p.drawLine(a, b)
        p.setPen(QtGui.QPen(theme.colour(colour), 2.4 if colour == "select" else 1.6))
        swing = swing if swing is not None else doors_core.Swing(seg.a, -1, doors_core.LO)
        hinge, latch, opened = (self.to_screen(*point) for point in doors_core.leaf(seg, centre, width, swing))
        p.drawLine(hinge, opened)
        p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        path = QtGui.QPainterPath(opened)
        path.quadTo(QtCore.QPointF(opened.x() + (latch.x() - hinge.x()), opened.y() + (latch.y() - hinge.y())), latch)
        p.drawPath(path)

    def _paint_flips(self, p):
        """(0.665) The two arrows beside the door chosen: a click on one turns the door — «hinge» along the wall
        (its hinges to the other jamb), «side» across it (it opens to the other side)."""
        points = self._flip_points()
        if not points:
            return
        seg = self._doors[self.relation][0]
        along = QtCore.QPointF(0.0, 1.0) if seg.orient == "v" else QtCore.QPointF(1.0, 0.0)
        across = QtCore.QPointF(1.0, 0.0) if seg.orient == "v" else QtCore.QPointF(0.0, 1.0)
        hover = self._hover[2] if self._hover is not None and self._hover[0] == "flip" else None
        for what, at in points.items():
            p.setPen(QtGui.QPen(theme.colour("select"), 1.4))
            p.setBrush(theme.colour("select") if what == hover else theme.colour("card"))
            p.drawEllipse(at, FLIP_PX, FLIP_PX)
            d = along if what == "hinge" else across
            n = across if what == "hinge" else along
            p.setPen(QtGui.QPen(theme.colour("card") if what == hover else theme.colour("select"), 1.6))
            reach, head = FLIP_PX - 3.5, 2.8
            ends = [QtCore.QPointF(at.x() + d.x() * reach * k, at.y() + d.y() * reach * k) for k in (-1.0, 1.0)]
            p.drawLine(ends[0], ends[1])
            for k, end in zip((-1.0, 1.0), ends):       # (an arrow's head at each end: it goes both ways)
                for m in (-1.0, 1.0):
                    p.drawLine(end, QtCore.QPointF(end.x() - d.x() * head * k + n.x() * head * m,
                                                   end.y() - d.y() * head * k + n.y() * head * m))

    def _paint_window(self, p, window, colour):
        """A window: a gap in its wall with its frame and its glass."""
        ends = window.ends()
        a, b = self.to_screen(*ends[0]), self.to_screen(*ends[1])
        wall_px = max(4.0, self._wall_half(window.seg) * 2.0 * self.scale)
        p.setPen(QtGui.QPen(theme.colour("canvas"), wall_px + 1.5, QtCore.Qt.PenStyle.SolidLine,
                            QtCore.Qt.PenCapStyle.FlatCap))
        p.drawLine(a, b)
        length = max(1e-6, ((b.x() - a.x()) ** 2 + (b.y() - a.y()) ** 2) ** 0.5)
        nx, ny = -(b.y() - a.y()) / length * wall_px / 2.0, (b.x() - a.x()) / length * wall_px / 2.0
        p.setPen(QtGui.QPen(theme.colour(colour), 2.4 if colour == "select" else 1.3))
        p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(a.x() + nx, a.y() + ny), QtCore.QPointF(b.x() + nx, b.y() + ny),
                                       QtCore.QPointF(b.x() - nx, b.y() - ny),
                                       QtCore.QPointF(a.x() - nx, a.y() - ny)]))
        p.drawLine(a, b)

    def _paint_clearances(self, p, seg, centre, width):
        """(0.664) A door or a window being put: how far it is from each end of its wall, written at its sides."""
        small = QtGui.QFont(self.font())
        if small.pointSizeF() > 0:
            small.setPointSizeF(max(6.5, small.pointSizeF() - 1.0))
        p.setFont(small)
        p.setPen(theme.colour("text"))
        for value, along in ((centre - width / 2.0 - seg.lo, (seg.lo + centre - width / 2.0) / 2.0),
                             (seg.hi - centre - width / 2.0, (seg.hi + centre + width / 2.0) / 2.0)):
            if value < 0.005:
                continue
            at = self.to_screen(seg.c, along) if seg.orient == "v" else self.to_screen(along, seg.c)
            text = number(value)
            box = QtCore.QRectF(at.x() - 30, at.y() - 9, 60, 18)
            box.translate(26 if seg.orient == "v" else 0, 0 if seg.orient == "v" else -16)
            back = QtGui.QColor(theme.colour("canvas"))
            back.setAlpha(215)
            metrics = QtGui.QFontMetricsF(small)
            pad = QtCore.QRectF(0, 0, metrics.horizontalAdvance(text) + 8, metrics.height() + 2)
            pad.moveCenter(box.center())
            p.fillRect(pad, back)
            p.drawText(box, QtCore.Qt.AlignmentFlag.AlignCenter, text)
        p.setFont(self.font())

    def _relation_state(self, rel):
        """True met, False not met, None not known yet (a room of it not regular, or a kind not checked)."""
        found = self.relation_met(rel)
        return None if found is None else bool(found[0])

    def _paint_relations(self, p):
        concept = self.concept
        for uid in sorted(concept.relations):
            rel = concept.relations[uid]
            ends = sketching.relation_ends(concept, rel)
            if ends is None:
                continue
            a, b = self.to_screen(*ends[0]), self.to_screen(*ends[1])
            met = self._relation_state(rel)
            colour = theme.colour("good") if met else (theme.colour("bad") if met is False else theme.colour("muted"))
            chosen = uid == self.relation
            pen = QtGui.QPen(colour, 2.6 if chosen else 1.4,
                             QtCore.Qt.PenStyle.SolidLine if rel.required else QtCore.Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.setOpacity(1.0 if chosen or met is False else 0.75)
            p.drawLine(a, b)
            mid = QtCore.QPointF((a.x() + b.x()) / 2.0, (a.y() + b.y()) / 2.0)
            p.setBrush(theme.colour("canvas"))
            p.drawEllipse(mid, 8.0, 8.0)
            p.setPen(colour)
            small = QtGui.QFont(self.font())
            small.setPointSizeF(max(6.0, small.pointSizeF() - 2.0))
            small.setBold(True)
            p.setFont(small)
            p.drawText(QtCore.QRectF(mid.x() - 8, mid.y() - 8, 16, 16), QtCore.Qt.AlignmentFlag.AlignCenter,
                       t("concept.rel.mark." + rel.kind))
            p.setFont(self.font())
            p.setOpacity(1.0)

    def _paint_selection(self, p):
        concept = self.concept
        p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        dragging = self._drag is not None and self._drag["kind"] in ("move", "stretch")
        for uid in self.rooms:
            space = concept.spaces.get(uid)
            if space is None or dragging:
                continue
            p.setPen(QtGui.QPen(theme.colour("select"), 2.4))
            p.drawRect(self._rect(space.box()).adjusted(-1.5, -1.5, 1.5, 1.5))
        if len(self.rooms) == 1 and not dragging and self.rooms[0] in concept.spaces \
                and not concept.spaces[self.rooms[0]].locked and self.tool == "select":
            p.setPen(QtGui.QPen(theme.colour("select"), 1.2))
            p.setBrush(theme.colour("card"))
            for x, y in sketching.handle_points(concept.spaces[self.rooms[0]].box()).values():
                c = self.to_screen(x, y)
                p.drawRect(QtCore.QRectF(c.x() - HANDLE_PX / 2.0, c.y() - HANDLE_PX / 2.0, HANDLE_PX, HANDLE_PX))
        for seg in self.segments():                     # (0.664: every wall chosen)
            a, b = seg.ends()
            p.setPen(QtGui.QPen(theme.colour("select"), 5.0, QtCore.Qt.PenStyle.SolidLine,
                                QtCore.Qt.PenCapStyle.RoundCap))
            p.setOpacity(0.75)
            p.drawLine(self.to_screen(*a), self.to_screen(*b))
            p.setOpacity(1.0)
        self._paint_flips(p)                            # (0.665) the door chosen: its two arrows
        hover = self._hover
        if hover is not None and hover[0] == "boundary" and self._topo is not None \
                and hover[1] not in self.boundaries:
            seg = self._topo.segment(hover[1])
            if seg is not None:
                a, b = seg.ends()
                p.setPen(QtGui.QPen(theme.colour("select_border"), 4.0))
                p.setOpacity(0.6)
                p.drawLine(self.to_screen(*a), self.to_screen(*b))
                p.setOpacity(1.0)
        if self._pending and self._pending in concept.spaces:
            p.setPen(QtGui.QPen(theme.colour("accent"), 2.0, QtCore.Qt.PenStyle.DashLine))
            p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
            p.drawRect(self._rect(concept.spaces[self._pending].box()).adjusted(-4, -4, 4, 4))

    def _paint_drag(self, p):
        drag = self._drag
        p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        if drag is None:
            at = self._hover_point
            if at is None:
                return
            if self.template and self.ghost:            # the library room in hand, where a click would put it
                w, h = self.ghost
                rect = self._rect((at[0] - w / 2.0, at[1] - h / 2.0, at[0] + w / 2.0, at[1] + h / 2.0))
                p.setPen(QtGui.QPen(theme.colour("accent"), 1.4, QtCore.Qt.PenStyle.DashLine))
                if self.concept.mode == "dimensioned":
                    p.drawRect(rect)
                else:
                    p.drawEllipse(rect)
            elif self.tool == "relation" and self._pending in self.concept.spaces:
                a = sketching.centre(self.concept.spaces[self._pending])
                p.setPen(QtGui.QPen(theme.colour("accent"), 1.4, QtCore.Qt.PenStyle.DashLine))
                p.drawLine(self.to_screen(*a), self.to_screen(*at))
            return
        if drag["kind"] == "move":
            at_x, at_y = drag["lines"]
            p.setPen(QtGui.QPen(theme.colour("accent"), 1.0, QtCore.Qt.PenStyle.DashLine))
            if at_x is not None:                        # the line caught, shown from edge to edge of the board
                sx = self.to_screen(at_x, 0).x()
                p.drawLine(QtCore.QPointF(sx, 0), QtCore.QPointF(sx, self.height()))
            if at_y is not None:
                sy = self.to_screen(0, at_y).y()
                p.drawLine(QtCore.QPointF(0, sy), QtCore.QPointF(self.width(), sy))
        elif drag["kind"] in ("room", "site", "box"):
            (x0, y0), (x1, y1) = drag["from"], drag["to"]
            box = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
            rect = self._rect(box)
            if drag["kind"] == "box":
                soft = QtGui.QColor(theme.colour("select"))
                soft.setAlpha(30)
                p.setBrush(soft)
                p.setPen(QtGui.QPen(theme.colour("select"), 1.0, QtCore.Qt.PenStyle.DashLine))
                p.drawRect(rect)
                return
            p.setPen(QtGui.QPen(theme.colour("accent"), 1.6, QtCore.Qt.PenStyle.DashLine))
            if drag["kind"] == "room" and self.concept.mode != "dimensioned":
                p.drawEllipse(rect)
            else:
                p.drawRect(rect)
            p.setPen(theme.colour("text"))
            p.drawText(QtCore.QPointF(rect.left() + 4, rect.top() - 5), "{} × {} m  ·  {} m²".format(
                number(box[2] - box[0]), number(box[3] - box[1]), number((box[2] - box[0]) * (box[3] - box[1]), 1)))
        elif drag["kind"] == "free" and len(drag["points"]) >= 2:
            p.setPen(QtGui.QPen(theme.colour("accent"), 1.8))
            p.drawPolyline(QtGui.QPolygonF([self.to_screen(x, y) for x, y in drag["points"]]))
