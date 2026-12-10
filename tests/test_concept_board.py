"""0.664 — The Concept's board and its side column, with the mouse (no model shown, offscreen): several walls chosen
together (Shift + click, a rectangle, «Todas / Exteriores / Interiores», Ctrl+A) and given one type in one step; a
door dragged along its wall; a window dragged along its room's walls; the «Porta» and «Janela» tools; Delete; what
the column says of a window and of several walls. What the board asks for is always a named command."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

from arqbim.core.concept import doors as doors_core  # noqa: E402
from arqbim.core.concept import topology  # noqa: E402
from arqbim.core.concept.data import EXTERIOR  # noqa: E402
from arqbim.i18n import t  # noqa: E402
from arqbim.model import commands, concept_bim, concept_commands  # noqa: E402,F401
from arqbim.model.document import Document  # noqa: E402
from arqbim.ui import concept_mode  # noqa: E402
from arqbim.ui.concept_canvas import OPENING_STEP, TOOLS, ConceptCanvas  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
LEFT, NONE = QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.MouseButton.NoButton
PLAIN = QtCore.Qt.KeyboardModifier.NoModifier
SHIFT = QtCore.Qt.KeyboardModifier.ShiftModifier
CTRL = QtCore.Qt.KeyboardModifier.ControlModifier


def house():
    doc = Document()
    assert commands.run(doc, "concept.sample.load", {"sketch": False}).ok
    return doc


def along(seg, at):
    """The point of the plan `at` along a boundary."""
    return (seg.c, at) if seg.orient == "v" else (at, seg.c)


class Mouse:
    """The mouse on a board: its events given straight to the board's own handlers (nothing shown on a screen)."""

    def __init__(self, board):
        self.board = board

    def _event(self, kind, point, button, buttons, mods):
        pos = self.board.to_screen(*point)
        return QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(pos), button, buttons, mods)

    def move(self, point, mods=PLAIN, held=NONE):
        self.board.mouseMoveEvent(self._event(QtCore.QEvent.Type.MouseMove, point, NONE, held, mods))

    def click(self, point, mods=PLAIN):
        self.move(point, mods)
        self.board.mousePressEvent(self._event(QtCore.QEvent.Type.MouseButtonPress, point, LEFT, LEFT, mods))
        self.board.mouseReleaseEvent(self._event(QtCore.QEvent.Type.MouseButtonRelease, point, LEFT, NONE, mods))

    def drag(self, start, end, mods=PLAIN, steps=6, during=None):
        self.move(start, mods)
        self.board.mousePressEvent(self._event(QtCore.QEvent.Type.MouseButtonPress, start, LEFT, LEFT, mods))
        for k in range(1, steps + 1):
            point = (start[0] + (end[0] - start[0]) * k / steps, start[1] + (end[1] - start[1]) * k / steps)
            self.move(point, mods, LEFT)
        if during is not None:
            during()
        self.board.mouseReleaseEvent(self._event(QtCore.QEvent.Type.MouseButtonRelease, end, LEFT, NONE, mods))


class Board(unittest.TestCase):
    def setUp(self):
        self.doc = house()
        self.board = ConceptCanvas(self.doc)
        self.addCleanup(self.board.deleteLater)
        self.board.resize(1100, 800)
        self.asked, self.hints = [], []
        self.board.asked.connect(self._run)
        self.board.hint.connect(self.hints.append)
        self.board.refresh()
        self.board.fit()
        self.mouse = Mouse(self.board)

    def _run(self, command, params):
        result = commands.run(self.doc, command, dict(params))
        self.asked.append((command, dict(params), result.ok))
        self.board.refresh()

    def seg(self, uid):
        return self.board._topo.segment(uid)

    def clear_of_openings(self, uid):
        """A point of a wall with no door or window under it."""
        seg = self.seg(uid)
        for at in (seg.lo + 0.25, seg.hi - 0.25, (seg.lo + seg.hi) / 2.0, seg.lo + 0.1, seg.hi - 0.1):
            if self.board._hit_opening(*along(seg, at)) is None:
                return along(seg, at)
        self.fail("no free point on " + uid)

    def paint(self):
        """What the board draws of the walls, of what is chosen and of what is being dragged: nothing raises."""
        image = QtGui.QImage(self.board.size(), QtGui.QImage.Format.Format_ARGB32)
        painter = QtGui.QPainter(image)
        try:
            self.board._paint_boundaries(painter)
            self.board._paint_selection(painter)
            self.board._paint_drag(painter)
        finally:
            painter.end()

    # ---- several walls

    def test_the_doors_and_windows_are_on_the_board(self):
        self.assertEqual(TOOLS, ("select", "room", "free", "relation", "door", "window", "site"))
        self.assertEqual((len(self.board._doors), len(self.board._windows)), (11, 8))
        seg, width, middle = self.board._doors["r11"]
        self.assertEqual((seg.uid, width, round(middle, 3)), ("circulacao|quarto1", 0.8, 7.725))
        self.assertEqual(self.board._under(self.board.to_screen(*along(seg, middle))), ("door", "r11"))
        window = next(w for w in self.board._windows if w.source == "quarto1#w0")
        self.assertEqual(self.board._under(self.board.to_screen(*window.at())), ("window", "quarto1#w0"))
        self.assertEqual(self.board.selection(), {"rooms": [], "relation": "", "boundary": "", "boundaries": [],
                                                  "window": ""})
        self.paint()

    def test_shift_click_one_more_wall_and_one_less(self):
        first, second = "is_comum|quarto1", "quarto1|quarto2"
        self.mouse.click(self.clear_of_openings(first))
        self.assertEqual((self.board.boundaries, self.board.boundary), ([first], first))
        self.mouse.click(self.clear_of_openings(second), SHIFT)
        self.assertEqual(self.board.boundaries, [first, second])
        self.assertEqual(self.board.boundary_keys(), [first, second])
        self.assertEqual([s.uid for s in self.board.segments()], [first, second])
        self.paint()
        self.mouse.click(self.clear_of_openings(second), CTRL)                   # (Ctrl as Shift: let go)
        self.assertEqual(self.board.boundaries, [first])
        self.mouse.click(self.clear_of_openings(second))                         # (a plain click: only that one)
        self.assertEqual(self.board.boundaries, [second])
        self.assertEqual(self.asked, [])                                         # (choosing changes nothing)

    def test_a_door_or_a_window_in_the_way_is_its_wall(self):
        seg, _width, middle = self.board._doors["r11"]
        self.mouse.click(along(seg, middle))                                     # (alone: the door, its relation)
        self.assertEqual((self.board.relation, self.board.boundaries), ("r11", []))
        self.mouse.click(self.clear_of_openings("quarto1|quarto2"))
        self.mouse.click(along(seg, middle), SHIFT)                              # (walls being chosen: its wall)
        self.assertEqual((self.board.relation, self.board.boundaries),
                         ("", ["quarto1|quarto2", "circulacao|quarto1"]))
        window = next(w for w in self.board._windows if w.source == "quarto1#w0")
        self.mouse.click(window.at(), SHIFT)
        self.assertEqual(self.board.boundaries, ["quarto1|quarto2", "circulacao|quarto1", "quarto1|N"])

    def test_all_the_outside_ones_the_inside_ones(self):
        board = self.board
        every, outside, inside = board.walls("all"), board.walls("exterior"), board.walls("interior")
        self.assertEqual((len(every), len(outside), len(inside)), (35, 15, 20))
        self.assertEqual(sorted(every), sorted(outside + inside))
        self.assertTrue(all(topology.is_wall(board.kind_of(self.seg(u))[0]) for u in every))
        self.assertTrue(all(board.is_outside(self.seg(u)) for u in outside))
        self.assertIn("quarto1|N", outside)
        self.assertIn("cozinha|patio", outside)                                  # (to an outdoor space: outside)
        self.assertNotIn("jantar|sala", every)                                   # (an open space between them: no wall)
        self.assertEqual(board.walls("like"), [])                                # (none chosen to be like)
        board.select_walls("interior")
        self.assertEqual(board.boundaries, inside)
        self.assertEqual(board.walls("like"), inside)
        board.select(boundary="quarto1|N")
        self.assertEqual(board.walls("like"), outside)
        board.select_walls("all")
        self.assertEqual(len(board.boundary_keys(walls_only=True)), 35)
        self.paint()

    def test_ctrl_a(self):
        key = QtGui.QKeyEvent(QtCore.QEvent.Type.KeyPress, QtCore.Qt.Key.Key_A, CTRL)
        self.board.keyPressEvent(key)
        self.assertEqual((len(self.board.rooms), self.board.boundaries), (12, []))   # (nothing chosen: every room)
        self.board.select(boundary="quarto1|N")
        self.board.keyPressEvent(key)
        self.assertEqual((self.board.rooms, len(self.board.boundaries)), ([], 35))   # (a wall chosen: every wall)

    def test_a_rectangle_over_walls_only(self):
        box = self.doc.concept.spaces["sala"].box()
        self.mouse.drag((box[0] - 0.6, box[1] - 0.6), (box[0] + 0.5, box[1] + 0.5))
        self.assertEqual((self.board.rooms, self.board.boundaries), ([], ["garagem|sala", "garagem|S", "sala|S"]))
        # with a room wholly inside it: the rooms, as before
        self.mouse.drag((box[0] - 0.6, box[1] - 0.6), (box[2] + 0.2, box[3] + 0.2))
        self.assertEqual((self.board.rooms, self.board.boundaries), (["sala"], []))

    def test_delete_takes_back_what_was_said_of_the_walls(self):
        keys = ["circulacao|quarto1", "quarto1|quarto2"]
        self.assertTrue(commands.run(self.doc, "concept.boundary.set",
                                     {"keys": keys, "kind": "keep", "wall_type": "parede_alv_20"}).ok)
        self.board.refresh()
        self.board.select(boundaries=keys + ["quarto1|N"])
        self.board.delete_chosen()
        self.assertEqual(self.asked, [("concept.boundary.set", {"keys": keys, "kind": "auto"}, True)])
        self.assertEqual({k: v for k, v in self.doc.concept.boundaries.items() if k in keys}, {})
        self.asked.clear()
        self.board.delete_chosen()                                               # (nothing said of them: nothing asked)
        self.assertEqual(self.asked, [])

    # ---- a door

    def test_a_door_dragged_along_its_wall(self):
        seg, _width, middle = self.board._doors["r00"]                           # (the way in, in the living room)
        self.assertEqual(seg.uid, "sala|S")
        seen = {}

        def during():
            seen.update(self.board._drag)
            self.paint()                                                         # (its distances to the wall's ends)

        self.mouse.drag(along(seg, middle), along(seg, middle + 0.5), during=during)
        self.assertEqual((seen["kind"], seen["uid"], seen["trial"]["seg"]), ("door", "r00", "sala|S"))
        self.assertEqual(len(self.asked), 1)
        command, params, ok = self.asked[0]
        self.assertEqual((command, params["uid"], params["seg"], ok), ("concept.relation.update", "r00", "sala|S", True))
        now = self.board._doors["r00"][2]
        self.assertLessEqual(abs(now - (middle + 0.5)), OPENING_STEP)
        step = (now - seg.lo) / OPENING_STEP                                     # (in steps of 5 cm from the wall's end)
        self.assertAlmostEqual(step, round(step), places=3)
        self.assertEqual(self.board.relation, "r00")                             # (what was dragged is what is chosen)
        self.assertEqual(self.doc.undo_mark(), 2)                                # (the house, and this: one step)

    def test_a_door_let_go_where_it_was_asks_nothing(self):
        seg, _width, middle = self.board._doors["r11"]
        self.mouse.drag(along(seg, middle), along(seg, middle + 0.01), steps=2)
        self.assertEqual(self.asked, [])

    def test_the_way_in_dragged_to_another_wall_of_its_room(self):
        self.assertTrue(commands.run(self.doc, "concept.door.place", {"boundary": "garagem|S", "position": 0.5}).ok)
        self.board.refresh()
        uid = next(u for u, d in self.board._doors.items() if d[0].uid == "garagem|S")
        seg, _width, middle = self.board._doors[uid]
        other = self.seg("garagem|W")
        self.mouse.drag(along(seg, middle), (other.c - 0.3, 2.0))                # (out through the west wall)
        self.assertEqual(self.asked[-1][0], "concept.relation.update")
        self.assertEqual((self.asked[-1][1]["seg"], self.board._doors[uid][0].uid), ("garagem|W", "garagem|W"))
        self.assertAlmostEqual(self.board._doors[uid][2], 2.0, places=2)

    def test_the_door_tool(self):
        self.board.set_tool("door")
        self.assertEqual(self.hints[-1], t("concept.hint.door"))
        seg = self.seg("is_comum|suite")                                         # (a wall with no door)
        point = along(seg, (seg.lo + seg.hi) / 2.0)
        self.mouse.move(point)
        preview = self.board._preview
        self.assertEqual((preview["kind"], preview["boundary"]), ("door", "is_comum|suite"))
        self.assertAlmostEqual(preview["position"], 1.10 / 2.15, places=5)       # (1,075 m: the 5 cm step next to it)
        self.paint()
        self.mouse.click(point)
        self.assertEqual(self.asked, [("concept.door.place", {"boundary": "is_comum|suite",
                                                              "position": preview["position"]}, True)])
        self.assertEqual(len(self.board._doors), 12)
        self.assertEqual(self.board.tool, "door")                                # (in hand: another, until Esc)
        # away from every wall: nothing asked, and said
        self.asked.clear()
        centre = self.doc.concept.spaces["sala"].box()
        self.mouse.click(((centre[0] + centre[2]) / 2.0, (centre[1] + centre[3]) / 2.0))
        self.assertEqual((self.asked, self.hints[-1]), ([], t("concept.hint.door_nowhere")))
        # a wall that has its door: that door comes there (none made)
        seg = self.seg("circulacao|quarto1")
        self.mouse.click(along(seg, seg.lo + 0.9))
        self.assertEqual((self.asked[-1][0], len(self.board._doors)), ("concept.door.place", 12))
        self.assertLess(self.board._doors["r11"][2], 7.3)

    # ---- a window

    def test_a_window_dragged_along_its_wall(self):
        window = next(w for w in self.board._windows if w.source == "quarto1#w0")
        seg = self.seg(window.seg)
        seen = {}

        def during():
            seen.update(self.board._drag)
            self.paint()

        self.mouse.drag(window.at(), along(seg, window.centre - 0.4), during=during)
        self.assertEqual((seen["kind"], seen["room"], seen["index"]), ("window", "quarto1", 0))
        self.assertEqual(len(self.asked), 1)
        command, params, ok = self.asked[0]
        self.assertEqual((command, params["room"], params["index"], params["side"], ok),
                         ("concept.window.place", "quarto1", 0, "N", True))
        moved = next(w for w in self.board._windows if w.source == "quarto1#w0")
        self.assertLessEqual(abs(moved.centre - (window.centre - 0.4)), OPENING_STEP)
        self.assertTrue(self.doc.concept.spaces["quarto1"].window_manual)
        self.assertEqual(self.board.pane, "quarto1#w0")
        self.assertIsNotNone(self.board.window_chosen())
        self.paint()
        # Ctrl: where the mouse is, no steps
        self.asked.clear()
        self.mouse.drag(moved.at(), along(seg, 7.633), CTRL)
        now = next(w for w in self.board._windows if w.source == "quarto1#w0")
        self.assertAlmostEqual(now.centre, 7.633, places=2)

    def test_a_window_dragged_to_another_wall_of_its_room(self):
        window = next(w for w in self.board._windows if w.source == "suite#w0")
        self.assertEqual(window.seg, "suite|W")
        north = self.seg("suite|N")
        self.mouse.drag(window.at(), (1.8, north.c + 0.3))
        self.assertEqual((self.asked[-1][0], self.asked[-1][1]["side"]), ("concept.window.place", "N"))
        now = {w.source: w.seg for w in self.board._windows if w.room == "suite"}
        self.assertEqual(now, {"suite#w0": "suite|N", "suite#w1": "suite|W"})    # (the other one stays)

    def test_a_window_clicked_and_deleted(self):
        window = next(w for w in self.board._windows if w.source == "sala#w1")
        self.mouse.click(window.at())
        self.assertEqual((self.board.pane, self.board.rooms, self.board.relation), ("sala#w1", [], ""))
        self.assertEqual(self.asked, [])
        self.board.keyPressEvent(QtGui.QKeyEvent(QtCore.QEvent.Type.KeyPress, QtCore.Qt.Key.Key_Delete, PLAIN))
        self.assertEqual(self.asked, [("concept.window.remove", {"room": "sala", "index": 1}, True)])
        self.assertEqual([w.source for w in self.board._windows if w.room == "sala"], ["sala#w0"])
        self.assertEqual(self.board.pane, "")                                  # (gone: let go)

    def test_the_window_tool(self):
        self.board.set_tool("window")
        self.assertEqual(self.hints[-1], t("concept.hint.window"))
        seg = self.seg("garagem|W")                                              # (a room with no window)
        point = along(seg, seg.lo + 2.0)
        self.mouse.move(point)
        preview = self.board._preview
        self.assertEqual((preview["kind"], preview["room"], preview["place"][0]), ("window", "garagem", "W"))
        self.paint()
        self.mouse.click(point)
        command, params, ok = self.asked[-1]
        self.assertEqual((command, params["room"], params["side"], ok), ("concept.window.place", "garagem", "W", True))
        made = next(w for w in self.board._windows if w.room == "garagem")
        self.assertAlmostEqual(made.centre, seg.lo + 2.0, places=2)
        # a wall between two rooms takes none, and one with no room left neither: said
        self.asked.clear()
        inner = self.seg("quarto1|quarto2")
        self.mouse.click(along(inner, (inner.lo + inner.hi) / 2.0))
        self.assertEqual((self.asked, self.hints[-1]), ([], t("concept.hint.window_nowhere")))
        full = self.seg("quarto1|N")
        self.mouse.click(along(full, full.lo + 0.7))
        self.assertEqual((self.asked, self.hints[-1]), ([], t("concept.hint.window_nowhere")))


    # ---- (0.665) which way a door opens

    def in_room(self, uid, point):
        box = self.doc.concept.spaces[uid].box()
        return box[0] <= point[0] <= box[2] and box[1] <= point[1] <= box[3]

    def test_each_door_is_drawn_as_it_opens(self):
        self.assertEqual(set(self.board._swings), set(self.board._doors))
        self.assertEqual(self.board._door_rule, doors_core.IN)
        for uid, room in (("r11", "quarto1"), ("r09", "is_suite"), ("r00", "sala")):
            seg, width, middle = self.board._doors[uid]
            found = self.board._swings[uid]
            self.assertEqual((found.into, found.into_by_hand), (room, False), uid)
            self.assertTrue(self.in_room(room, doors_core.leaf(seg, middle, width, found)[2]), uid)
        self.paint()

    def test_the_leaf_goes_to_the_nearer_wall_while_the_door_is_dragged(self):
        seg, width, middle = self.board._doors["r11"]
        self.assertEqual(self.board._swings["r11"].hinge, doors_core.LO)        # (in the middle: the wall's start)
        seen = {}

        def during():
            seen.update(self.board._drag["trial"])
            self.paint()

        self.mouse.drag(along(seg, middle), along(seg, seg.hi - 0.6), during=during)
        self.assertEqual(seen["swing"].hinge, doors_core.HI)                    # (shown so before it is let go)
        self.assertEqual(self.board._swings["r11"].hinge, doors_core.HI)
        self.assertEqual(self.doc.concept.relations["r11"].hinge, "")           # (the rules', not put by hand)
        seg, width, middle = self.board._doors["r11"]
        self.mouse.drag(along(seg, middle), along(seg, seg.lo + 0.6))
        self.assertEqual(self.board._swings["r11"].hinge, doors_core.LO)

    def test_the_two_arrows_of_the_door_chosen(self):
        self.assertEqual(self.board._flip_points(), {})
        self.board.select(relation="r11")
        points = self.board._flip_points()
        self.assertEqual(sorted(points), ["hinge", "side"])
        for what, at in points.items():                                          # (on the side its leaf is not on)
            self.assertTrue(self.in_room("circulacao", self.board.to_plan(at)), what)
            self.assertEqual(self.board._under(at), ("flip", "r11", what))
        self.paint()
        self.mouse.move(self.board.to_plan(points["side"]))
        self.assertEqual(self.hints[-1], t("concept.hint.flip_side"))
        self.mouse.click(self.board.to_plan(points["side"]))
        self.assertEqual(self.asked, [("concept.door.flip", {"relation": "r11", "what": "side"}, True)])
        self.assertEqual((self.board._swings["r11"].into, self.board.relation), ("circulacao", "r11"))
        points = self.board._flip_points()                                       # (they went to the other side)
        self.assertTrue(self.in_room("quarto1", self.board.to_plan(points["hinge"])))
        before = self.board._swings["r11"].hinge
        self.mouse.click(self.board.to_plan(points["hinge"]))
        self.assertEqual(self.asked[-1], ("concept.door.flip", {"relation": "r11", "what": "hinge"}, True))
        self.assertNotEqual(self.board._swings["r11"].hinge, before)
        self.assertEqual(self.doc.undo_mark(), 3)                                # (the house, and one step each)
        self.paint()
        # a press on an arrow that moves is not a door dragged
        self.mouse.drag(self.board.to_plan(self.board._flip_points()["side"]), (0.0, 0.0))
        self.assertEqual(len(self.asked), 2)
        self.board.set_tool("door")                                              # (only with the arrow tool)
        self.assertEqual(self.board._flip_points(), {})
        self.board.set_tool("select")
        self.board.select(relation="r02")                                        # (no door: no arrows)
        self.assertEqual(self.board._flip_points(), {})

    def test_the_door_tool_shows_how_it_would_open(self):
        self.board.set_tool("door")
        seg = self.seg("is_comum|suite")
        self.mouse.move(along(seg, seg.lo + 0.7))
        preview = self.board._preview
        self.assertEqual(preview["kind"], "door")
        self.assertEqual((preview["swing"].into, preview["swing"].hinge), ("is_comum", doors_core.LO))
        self.mouse.move(along(seg, seg.hi - 0.7))
        self.assertEqual(self.board._preview["swing"].hinge, doors_core.HI)
        self.paint()

    def test_open_to_the_public_on_the_board(self):
        self.assertTrue(commands.run(self.doc, "concept.profile.set", {"door_swing": "exits_out"}).ok)
        self.board.refresh()
        self.assertEqual(self.board._door_rule, doors_core.EXITS_OUT)
        seg, width, middle = self.board._doors["r00"]
        found = self.board._swings["r00"]
        self.assertEqual(found.into, EXTERIOR)
        self.assertFalse(self.in_room("sala", doors_core.leaf(seg, middle, width, found)[2]))
        self.assertEqual(self.board._swings["r11"].into, "quarto1")
        self.paint()


class Window(QtWidgets.QMainWindow):
    """What the Concept's tab asks of the program's window, and no more."""

    def __init__(self):
        super().__init__()
        self.doc = house()
        middle = QtWidgets.QWidget()
        self._lay = QtWidgets.QVBoxLayout(middle)
        self.setCentralWidget(middle)
        self.hint_label = QtWidgets.QLabel("")
        self.view_bar = QtWidgets.QTabBar(self)
        self.said = []

    def _central_add(self, widget, stretch=0):
        self._lay.addWidget(widget, stretch)

    def set_hint(self, text):
        self.hint_label.setText(text)

    def refresh_context_bar(self):
        pass

    def message(self, text, warning=False, action=None):
        self.said.append((text, warning))


class Column(unittest.TestCase):
    def setUp(self):
        self.win = Window()
        self.addCleanup(self.win.deleteLater)
        self.win.resize(1500, 900)
        self.mode = concept_mode.ConceptMode(self.win)
        self.win.doc.subscribe(lambda changed, removed: self.mode.refresh(changed, removed))
        self.mode.enter()
        self.board, self.side = self.mode.canvas, self.mode.side
        self.pump()

    def pump(self):
        for _ in range(4):
            APP.processEvents()
            QtCore.QCoreApplication.sendPostedEvents()

    def page(self):
        return next(k for k, v in self.side.page_of.items() if v == self.side.pages.currentIndex())

    def test_no_field_hides_a_function_of_the_widget(self):
        """A field named as one of Qt's own functions (`window`, `size`, `pos`…) hides it: the main window's
        filter of events calls `obj.window()` on every widget and stops at the first key (found in the real
        window, 0.664: the board's chosen window was `board.window`)."""
        for widget in (self.board, self.side, self.mode.panel, self.mode.tools):
            hidden = sorted(name for name, value in vars(widget).items()
                            if callable(getattr(QtWidgets.QWidget, name, None))
                            and not isinstance(value, QtCore.SignalInstance))   # (Qt's own signals, once used)
            self.assertEqual(hidden, [], type(widget).__name__)
        self.assertTrue(callable(self.board.window))
        self.board.select(window="quarto1#w0")
        self.assertEqual(self.board.pane, "quarto1#w0")
        self.assertIs(self.board.window(), self.win)

    def choose(self, box, value):
        index = box.findData(value)
        self.assertGreaterEqual(index, 0, value)
        box.setCurrentIndex(index)
        box.activated.emit(index)
        self.pump()

    def kinds(self, which):
        concept = self.win.doc.concept
        topo = concept_bim._topo_of(concept)
        return {topology.kind_of(concept, topo.segment(u)) for u in self.board.walls(which)}

    def test_one_wall_says_how_to_choose_more(self):
        self.assertEqual(self.page(), "profile")
        self.board.select(boundary="circulacao|quarto1")
        self.pump()
        self.assertEqual(self.page(), "boundary")
        self.assertEqual(self.side.boundary_title.text(), "Circulação | Quarto 01")
        info = self.side.boundary_info.text()
        self.assertIn("Parede com porta", info)                                  # (never the program's own word)
        self.assertNotIn("door", info)
        self.assertIn("Shift", info)
        self.assertEqual(sorted(self.side.wall_picks), ["all", "exterior", "interior"])

    def test_every_wall_at_a_click_and_one_type_for_them_all(self):
        self.board.select(boundary="circulacao|quarto1")
        self.pump()
        for which, count in (("all", 35), ("exterior", 15), ("interior", 20)):
            self.side.wall_picks[which].click()
            self.pump()
            self.assertEqual(len(self.board.boundaries), count, which)
            self.assertIn("{} paredes".format(count), self.side.boundary_title.text())
        self.assertEqual((self.side.boundary_kind.currentData(), self.side.boundary_type.currentData()), ("auto", ""))
        self.assertTrue(self.side.boundary_type.isVisibleTo(self.side))
        mark = self.win.doc.undo_mark()
        self.choose(self.side.boundary_type, "parede_alv_20")
        self.assertEqual(self.win.doc.undo_mark(), mark + 1)                     # (twenty walls: one step to undo)
        self.assertEqual({k[1] for k in self.kinds("interior")}, {"parede_alv_20"})
        self.assertEqual({k[1] for k in self.kinds("exterior")}, {"parede_dupla_xps"})   # (the others: as they were)
        self.assertEqual(self.win.said, [])
        self.assertEqual((len(self.board.boundaries), self.side.boundary_type.currentData()), (20, "parede_alv_20"))
        self.assertEqual(len(self.board._doors), 11)                             # (their doors still theirs)
        # back to the profile's type
        self.choose(self.side.boundary_type, "")
        self.assertEqual({k[1] for k in self.kinds("interior")}, {"parede_alv_15"})
        self.win.doc.undo()
        self.win.doc.undo()
        self.pump()
        self.assertEqual({k[1] for k in self.kinds("interior")}, {"parede_alv_15"})

    def test_walls_of_several_types_show_none_as_theirs(self):
        self.mode.run("concept.boundary.set", {"key": "quarto1|quarto2", "kind": "wall", "wall_type": "parede_alv_20"})
        self.board.select(boundary="quarto1|quarto2")
        self.pump()
        self.side.wall_picks["interior"].click()
        self.pump()
        self.assertEqual((self.side.boundary_kind.currentIndex(), self.side.boundary_type.currentIndex()), (-1, -1))
        self.choose(self.side.boundary_kind, "auto")                             # (what was said of them: taken back)
        self.assertNotIn("quarto1|quarto2", self.win.doc.concept.boundaries)

    def test_a_window_chosen(self):
        self.board.select(window="quarto1#w0")
        self.pump()
        self.assertEqual((self.page(), self.side.box.title()), ("window", "Janela"))
        self.assertEqual(self.side.window_title.text(), "Quarto 01 — janela 1")
        info = self.side.window_info.text()
        self.assertIn("Norte", info)
        self.assertIn("automática", info)
        self.assertFalse(self.side.window_auto.isVisibleTo(self.side))
        self.mode.run("concept.window.place", {"room": "quarto1", "index": 0, "side": "N", "t": 0.3})
        self.pump()
        self.assertEqual(self.board.pane, "quarto1#w0")                        # (what was put is what is chosen)
        self.assertIn("Posta à mão", self.side.window_info.text())
        self.assertTrue(self.side.window_auto.isVisibleTo(self.side))
        # its room: no count and no side to look to while they are put by hand; the rules given back at a click
        self.side.window_room.click()
        self.pump()
        self.assertEqual((self.page(), self.board.rooms), ("room", ["quarto1"]))
        self.assertFalse(self.side.room_window_count.isVisibleTo(self.side))
        self.assertTrue(self.side.room_windows_auto.isVisibleTo(self.side))
        self.assertIn("Janelas postas à mão: 1", self.side.room_info.text())
        self.side.room_windows_auto.click()
        self.pump()
        self.assertFalse(self.win.doc.concept.spaces["quarto1"].window_manual)
        self.assertTrue(self.side.room_window_count.isVisibleTo(self.side))
        # taken out by its button
        self.board.select(window="quarto1#w0")
        self.pump()
        self.side.findChild(QtWidgets.QAbstractButton, "concept_window_remove").click()
        self.pump()
        self.assertFalse(self.win.doc.concept.spaces["quarto1"].daylight)
        self.assertEqual((self.board.pane, self.page()), ("", "profile"))

    def test_a_door_chosen_says_it_is_dragged(self):
        self.board.select(relation="r11")
        self.pump()
        self.assertEqual(self.page(), "relation")
        self.assertTrue(self.side.relation_drag.isVisibleTo(self.side))
        self.assertIn("arraste a porta", self.side.relation_drag.text())
        self.board.select(relation="r02")                                        # (not a door: an open space)
        self.pump()
        if self.win.doc.concept.relations["r02"].kind not in ("access", "circulation"):
            self.assertFalse(self.side.relation_drag.isVisibleTo(self.side))

    def test_a_door_chosen_says_how_it_opens(self):
        self.board.select(relation="r11")
        self.pump()
        side = self.side
        self.assertTrue(side.relation_swing.isVisibleTo(side))
        self.assertEqual(side.relation_swing.text(),
                         t("concept.ui.door.opens", room="Quarto 01") + "\n" + t("concept.ui.door.by_rule.in"))
        self.assertEqual([side.door_flips[k].text() for k in ("side", "hinge", "auto")],
                         ["Lado", "Dobradiça", "Automático"])
        self.assertFalse(side.door_flips["auto"].isEnabled())
        side.door_flips["side"].click()
        self.pump()
        self.assertEqual(self.win.doc.concept.relations["r11"].opens, "circulacao")
        self.assertEqual(side.relation_swing.text(),
                         t("concept.ui.door.opens", room="Circulação") + "\n" + t("concept.ui.door.by_hand"))
        self.assertTrue(side.door_flips["auto"].isEnabled())
        side.door_flips["hinge"].click()
        self.pump()
        self.assertIn(self.win.doc.concept.relations["r11"].hinge, ("lo", "hi"))
        side.door_flips["auto"].click()
        self.pump()
        rel = self.win.doc.concept.relations["r11"]
        self.assertEqual((rel.opens, rel.hinge, self.board.relation), ("", "", "r11"))
        self.assertFalse(side.door_flips["auto"].isEnabled())
        self.board.select(relation="r02")                                        # (not a door: nothing to turn)
        self.pump()
        self.assertFalse(side.relation_swing.isVisibleTo(side))
        self.assertFalse(side.relation_flips.isVisibleTo(side))

    def test_the_rule_of_the_doors_in_the_profile(self):
        side, concept = self.side, (lambda: self.win.doc.concept)
        self.assertEqual(self.page(), "profile")
        self.assertEqual(side.profile_door_swing.currentData(), "")
        self.assertEqual([side.profile_door_swing.itemData(i) for i in range(side.profile_door_swing.count())],
                         ["", "in", "exits_out"])
        self.board.select(["quarto1"])                                           # housing: no occupancy asked
        self.pump()
        self.assertFalse(side.room_occupancy.isVisibleTo(side))
        self.board.select()
        self.pump()
        self.choose(side.profile_door_swing, "exits_out")
        self.assertEqual((concept().profile.door_swing, self.board._door_rule), ("exits_out", "exits_out"))
        self.assertEqual(self.board._swings["r00"].into, EXTERIOR)
        self.board.select(relation="r00")
        self.pump()
        self.assertIn(t("concept.ui.door.by_rule.exits_out"), side.relation_swing.text())
        self.board.select(["quarto1"])
        self.pump()
        self.assertTrue(side.room_occupancy.isVisibleTo(side))
        self.assertEqual(side.room_occupancy.text(), "")
        side.room_occupancy.setText("80")
        side.room_occupancy.editingFinished.emit()
        self.pump()
        self.assertEqual(concept().spaces["quarto1"].occupancy, 80)
        self.assertEqual(self.board._swings["r11"].into, "circulacao")           # (the way the many leave)
        self.assertEqual(side.room_occupancy.text(), "80")
        side.room_occupancy.setText("muitas")
        side.room_occupancy.editingFinished.emit()
        self.pump()
        self.assertEqual(concept().spaces["quarto1"].occupancy, 80)
        self.assertTrue(self.win.said and self.win.said[-1][1])
        self.board.select()
        self.pump()
        self.assertEqual(side.profile_door_swing.currentData(), "exits_out")

    def test_the_tools_and_what_is_put_is_chosen(self):
        buttons = self.mode.tools.buttons
        self.assertTrue({"door", "window"} <= set(buttons))
        for name in ("door", "window"):
            buttons[name].click()
            self.pump()
            self.assertEqual(self.board.tool, name)
            self.assertEqual(self.win.hint_label.text(), t("concept.hint." + name))
            self.assertTrue(buttons[name].toolTip())
        self.mode.set_tool("select")
        result = self.mode.run("concept.door.place", {"boundary": "is_comum|suite", "position": 0.5})
        self.assertEqual(self.board.relation, result.data["relation"])
        self.mode.run("concept.window.place", {"room": "garagem", "side": "W", "t": 0.5})
        self.assertEqual(self.board.pane, "garagem#w0")
        # what cannot be is said in the architect's words, and nothing changes
        result = self.mode.run("concept.window.place", {"room": "quarto2", "side": "N", "t": 0.2})
        self.assertFalse(result.ok)
        self.assertEqual(self.win.said[-1], (t("concept.err.window_no_room", name="Quarto 02"), True))
        self.mode.delete()                                                       # (Delete: the window chosen)
        self.assertEqual([w for w in self.board._windows if w.room == "garagem"], [])
        self.mode.restyle()


class Furniture(unittest.TestCase):
    """(0.683) «Mobilar o estudo»: the rooms furnished as a study from the tab, drawn on the board and said in the
    room's properties — through the named commands."""

    setUp = Column.setUp
    pump = Column.pump

    def painted(self):
        image = QtGui.QImage(self.board.size(), QtGui.QImage.Format.Format_ARGB32)
        image.fill(0)
        self.board.render(image)
        return image

    def test_furnished_from_the_tab_drawn_and_said(self):
        mode, board = self.mode, self.board
        self.assertIn(("action", mode.act_furnish), mode.context_items())
        self.assertEqual((mode.act_furnish.isEnabled(), mode.act_furnish_clear.isEnabled(),
                          mode.act_furnish_bim.isEnabled()), (True, False, False))
        before = self.painted()
        result = mode.furnish()
        self.pump()
        self.assertTrue(result.ok, result.message)
        self.assertEqual(len(board._furniture), 8)
        text, warning = self.win.said[-1]
        self.assertEqual((text, warning), (t("concept.msg.furnished", fit=8)
                                           + t("concept.msg.furnished_without", n=3) + ".", False))
        self.assertNotEqual(self.painted(), before)     # (the pieces are on the board)
        self.assertEqual((mode.act_furnish_clear.isEnabled(), mode.act_furnish_bim.isEnabled()), (True, False))
        # the piece under the mouse says what it is
        found = board.furniture_of("quarto1")
        piece = found["pieces"][0]
        cx = found["at"][0] + sum(q[0] for q in piece["ring"]) / len(piece["ring"])
        cy = found["at"][1] + sum(q[1] for q in piece["ring"]) / len(piece["ring"])
        self.assertEqual(board._piece_at(board.to_screen(cx, cy)), piece["names"][0])
        # the room chosen: its properties say the study fits
        board.select(["quarto1"])
        self.pump()
        kept = self.win.doc.concept.spaces["quarto1"].furnish
        self.assertIn(t("concept.ui.room.furnish_fits", n=len(kept["pieces"]),
                        throat=concept_mode.number(kept["throat"])), self.side.room_info.text())
        # hidden and shown again from the menu
        mode.act_furniture.setChecked(False)
        mode._toggle_furniture()
        self.assertEqual(board._piece_at(board.to_screen(cx, cy)), "")
        hidden = self.painted()
        mode.act_furniture.setChecked(True)
        mode._toggle_furniture()
        self.assertNotEqual(self.painted(), hidden)
        # the room made smaller: its study is out of date — said in its properties, drawn in grey dashes
        box = list(self.win.doc.concept.spaces["quarto1"].box())
        box[3] -= 0.5
        self.assertTrue(commands.run(self.win.doc, "concept.space.resize", {"uid": "quarto1", "box": box}).ok)
        self.pump()
        self.assertEqual(board.furniture_of("quarto1")["state"], "stale")
        self.assertIn(t("concept.ui.room.furnish_stale"), self.side.room_info.text())
        self.painted()
        # with that room chosen, «Mobilar o estudo» works on it alone; and «Tirar» takes its study away
        again = mode.furnish()
        self.pump()
        self.assertEqual((again.ok, again.changed), (True, ["quarto1"]))
        self.assertEqual(board.furniture_of("quarto1")["state"], "current")
        gone = mode.furnish_clear()
        self.pump()
        self.assertEqual(gone.changed, ["quarto1"])
        self.assertEqual((board.furniture_of("quarto1"), len(board._furniture)), (None, 7))
        self.assertNotIn("(estudo)", self.side.room_info.text())

    def test_the_generated_rooms_furnished_from_the_menu(self):
        mode = self.mode
        self.assertTrue(mode.furnish().ok)
        self.assertTrue(mode.generate().ok)
        self.pump()
        self.assertTrue(mode.act_furnish_bim.isEnabled())
        self.mode._fill_more()
        self.assertIn(mode.act_furnish_bim, mode.more_menu.actions())
        result = mode.furnish_bim()
        self.pump()
        self.assertTrue(result.ok, result.message)
        text, warning = self.win.said[-1]
        self.assertEqual((text, warning), (t("concept.msg.furnish_bim", n=8, objects=len(result.created)), False))

if __name__ == "__main__":
    unittest.main()
