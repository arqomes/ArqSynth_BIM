"""0.624 — the ways out (chapter D, step 3, of docs/PLANO-RECURSOS-EM-FALTA.md): from each room's farthest corner the
shortest way on foot to a way out, through the doors and round the corners."""

import math
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, escape_routes  # noqa: E402
from arqbim.model.document import Document  # noqa: E402

SPEC = catalog.BY_KEY["parede_alv_20"]


def along(doc, loop, axis, value):
    """The loop's wall lying on the line x = value (axis 0) or y = value (axis 1)."""
    return next(g for g in loop if all(abs(p[axis] - value) < 0.2 for p in doc.ifc.wall_axis(g)[:2]))


def door(doc, wall, s, key="porta_80"):
    return bim.add_opening(doc, wall, catalog.OPENING_BY_KEY[key], bim.wall_frame(doc, wall), s, 1)


def length(points):
    return sum(math.dist(a, b) for a, b in zip(points, points[1:]))


class House(unittest.TestCase):
    """Two rooms in a row: a living room with the entrance, a bedroom behind a door."""

    def _house(self):
        doc = Document()
        loop = bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0, 0), (10.0, 0, 0), (10.0, 6, 0), (0.0, 6, 0))],
                                 SPEC)
        inner = bim.add_wall(doc, np.array((6.0, 0, 0)), np.array((6.0, 6, 0)), SPEC)
        entrance = door(doc, along(doc, loop, 1, 0.0), 2.0, "porta_90")
        between = door(doc, inner, 3.0)
        living = bim.add_room(doc, (3.0, 3.0), "Sala")
        bedroom = bim.add_room(doc, (8.0, 3.0), "Quarto")
        return doc, living, bedroom, entrance, between

    def test_routes(self):
        doc, living, bedroom, entrance, between = self._house()
        found = escape_routes.routes(doc)
        self.assertEqual(set(found), {living, bedroom})
        self.assertIs(escape_routes.routes(doc), found)                     # (kept until the document changes)
        a, b = found[living], found[bedroom]
        self.assertEqual((a.exit, a.kind, a.exits), (entrance, "door", 1))
        self.assertEqual((b.exit, b.kind, b.exits), (entrance, "door", 1))
        self.assertAlmostEqual(a.length, length(a.points), places=1)
        self.assertAlmostEqual(b.length, length(b.points), places=1)
        # the living room: from its far corner straight to the entrance
        middle = doc.get(entrance).mesh.bounds()
        ex, ey = (float(middle[0][k] + middle[1][k]) / 2 for k in (0, 1))
        far = max(((5.9, 5.9), (0.1, 5.9), (5.9, 0.1), (0.1, 0.1)), key=lambda p: math.dist(p, (ex, ey)))
        self.assertAlmostEqual(a.length, math.dist(far, (ex, ey)), delta=0.3)
        # the bedroom: through its door, then across the living room — longer than the straight line through the wall
        self.assertGreater(len(b.points), 3)
        self.assertGreater(b.length, a.length)
        self.assertGreater(b.length, math.dist(b.points[0], (ex, ey)) + 0.2)
        bx = float(doc.get(between).mesh.bounds()[0][0] + doc.get(between).mesh.bounds()[1][0]) / 2
        self.assertTrue(any(abs(p[0] - bx) < 0.5 and abs(p[1] - 3.4) < 0.8 for p in b.points), b.points)

    def test_two_ways_out_and_none(self):
        doc, living, bedroom, _entrance, between = self._house()
        loop_wall = next(o.id for o in doc.objects.values() if o.ifc_class == "IfcWall"
                         and all(abs(p[0] - 10.0) < 0.2 for p in doc.ifc.wall_axis(o.id)[:2]))
        back = door(doc, loop_wall, 3.0, "porta_90")
        found = escape_routes.routes(doc)
        self.assertEqual(found[bedroom].exit, back)                         # (its own door out: nearer)
        self.assertEqual((found[bedroom].exits, found[living].exits), (2, 2))
        self.assertLess(found[bedroom].length, 8.0)
        bim.delete(doc, [between, back])
        found = escape_routes.routes(doc)
        self.assertIsNone(found[bedroom].length)                            # (a room with no door: no way out)
        self.assertEqual(found[bedroom].points, [])
        self.assertEqual(found[living].exits, 1)


class Corners(unittest.TestCase):

    def test_round_a_corner(self):
        """An L-shaped room with its door at the end of one arm: the way from the end of the other bends round the
        inner corner."""
        doc = Document()
        outline = ((0.0, 0.0), (8.0, 0.0), (8.0, 3.0), (3.0, 3.0), (3.0, 8.0), (0.0, 8.0))
        loop = bim.add_wall_loop(doc, [np.array((x, y, 0.0)) for x, y in outline], SPEC)
        out = door(doc, along(doc, loop, 1, 8.0), 1.2, "porta_90")
        room = bim.add_room(doc, (1.5, 1.5), "Sala")
        route = escape_routes.routes(doc)[room]
        self.assertEqual(route.exit, out)
        self.assertGreaterEqual(len(route.points), 3)
        straight = math.dist(route.points[0], route.points[-1])
        self.assertGreater(route.length, straight + 0.3)
        self.assertTrue(any(abs(p[0] - 3.0) < 0.35 and abs(p[1] - 3.0) < 0.35 for p in route.points[1:-1]),
                        route.points)                                       # (round the inner corner)
        self.assertGreater(route.points[0][0], 7.0)                         # (it starts at the far end of the arm)

    def test_through_a_corridor_that_is_no_room(self):
        """A bedroom opening to a corridor not made a room, the corridor to the outside: the way crosses it."""
        doc = Document()
        loop = bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0, 0), (8.0, 0, 0), (8.0, 6, 0), (0.0, 6, 0))], SPEC)
        inner = bim.add_wall(doc, np.array((0.0, 2.0, 0)), np.array((8.0, 2.0, 0)), SPEC)
        out = door(doc, along(doc, loop, 1, 0.0), 1.0, "porta_90")       # (the corridor's own door to the outside)
        door(doc, inner, 6.5)
        bedroom = bim.add_room(doc, (4.0, 4.0), "Quarto")
        route = escape_routes.routes(doc)[bedroom]
        self.assertEqual((route.exit, route.kind), (out, "door"))
        self.assertGreater(route.length, 6.0)
        self.assertTrue(any(p[1] < 1.9 for p in route.points))             # (through the corridor)


class Stairs(unittest.TestCase):

    def test_upper_floor_to_its_stairs(self):
        doc = Document()
        loop = bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0, 0), (8.0, 0, 0), (8.0, 5, 0), (0.0, 5, 0))], SPEC)
        out = door(doc, along(doc, loop, 1, 0.0), 6.0, "porta_90")
        ground = bim.add_room(doc, (4.0, 2.5), "Sala")
        stair = bim.add_stair(doc, np.array((1.0, 1.0, 0.0)), (1.0, 0.0), catalog.BY_KEY["laje_15"], "straight", 3.0)
        upper = bim.add_storey(doc, "Piso 1", 3.0)
        bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0, 3.0), (8.0, 0, 3.0), (8.0, 5, 3.0), (0.0, 5, 3.0))],
                          SPEC, storey=upper)
        above = bim.add_room(doc, (4.0, 2.5), "Quarto", storey=upper)
        found = escape_routes.routes(doc)
        self.assertEqual((found[ground].exit, found[ground].kind), (out, "door"))
        self.assertEqual((found[above].exit, found[above].kind, found[above].exits), (stair, "stair", 1))
        self.assertGreater(found[above].length, 3.0)


class Rule(unittest.TestCase):
    """The SCIE's longest way out, in the Verifier: a shop 20 m deep with its door at one end — over the 15 m of a
    dead end; a second door at the other end: within the 30 m of two ways out. A dwelling's rooms: nothing asked."""

    def _findings(self, doc):
        from arqbim.verify import check, project
        s = dict(project.settings(doc))
        s.update(country="PT")
        doc.ifc.set_verify_settings(s)
        result = check.check(doc, project.settings(doc), force=True)
        return [f for f in result.findings if f.rule.id == "PT-SCIE-distancia-saida"]

    def test_shop(self):
        doc = Document()
        loop = bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0, 0), (20.0, 0, 0), (20.0, 6, 0), (0.0, 6, 0))],
                                 SPEC)
        south = along(doc, loop, 1, 0.0)
        door(doc, south, 1.5, "porta_90")
        shop = bim.add_room(doc, (10.0, 3.0), "Loja")
        bim.set_room_use(doc, [shop], "comercio")
        found = self._findings(doc)
        self.assertEqual([(f.subject.id, f.status, f.limit) for f in found], [(shop, "fail", 15.0)])
        self.assertAlmostEqual(found[0].value, escape_routes.routes(doc)[shop].length, places=2)
        self.assertGreater(found[0].value, 18.0)
        self.assertEqual(escape_routes.limits(doc), {shop: 15.0})
        door(doc, south, 18.5, "porta_90")                                  # (a second way out, at the other end)
        found = self._findings(doc)
        self.assertEqual([(f.status, f.limit) for f in found], [("ok", 30.0)])
        self.assertLess(found[0].value, 12.0)
        self.assertGreater(found[0].value, 9.0)                             # (from the middle of its far wall: not a
        start = escape_routes.routes(doc)[shop].points[0]                   # corner — the corners are nearer a door)
        self.assertTrue(6.0 < start[0] < 14.0 and start[1] > 5.0, start)
        self.assertEqual(escape_routes.limits(doc), {shop: 30.0})

    def test_dwelling_not_asked(self):
        doc = Document()
        loop = bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0, 0), (20.0, 0, 0), (20.0, 6, 0), (0.0, 6, 0))],
                                 SPEC)
        door(doc, along(doc, loop, 1, 0.0), 1.5, "porta_90")
        living = bim.add_room(doc, (10.0, 3.0), "Sala")
        self.assertEqual(self._findings(doc), [])
        self.assertGreater(escape_routes.routes(doc)[living].length, 18.0)  # (drawn all the same)
        self.assertEqual(escape_routes.limits(doc), {})

    def test_no_rule_in_another_country(self):
        from arqbim.verify import project
        doc = Document()
        loop = bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0, 0), (20.0, 0, 0), (20.0, 6, 0), (0.0, 6, 0))],
                                 SPEC)
        door(doc, along(doc, loop, 1, 0.0), 1.5, "porta_90")
        shop = bim.add_room(doc, (10.0, 3.0), "Loja")
        bim.set_room_use(doc, [shop], "comercio")
        s = dict(project.settings(doc))
        s.update(country="CV")
        doc.ifc.set_verify_settings(s)
        doc.revision = getattr(doc, "revision", 0) + 1
        self.assertEqual(escape_routes.limits(doc), {})                     # (Cabo Verde's packs have no such rule)
        self.assertIsNotNone(escape_routes.routes(doc)[shop].length)


class OnPaper(unittest.TestCase):
    """The ways out are a view's own: kept with it, drawn in its plan on paper."""

    def test_view_property_and_plan(self):
        from arqbim.model import drawings, view_templates
        doc = Document()
        loop = bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0, 0), (20.0, 0, 0), (20.0, 6, 0), (0.0, 6, 0))],
                                 SPEC)
        door(doc, along(doc, loop, 1, 0.0), 1.5, "porta_90")
        shop = bim.add_room(doc, (10.0, 3.0), "Loja")
        bim.set_room_use(doc, [shop], "comercio")
        storey = doc.active_storey
        view = ("plan", storey)
        self.assertFalse(doc.view_settings(view).escape)
        self.assertEqual(drawings.plan(doc, storey, "Planta").escape, [])
        self.assertTrue(doc.set_view_props(view, escape=True))
        self.assertTrue(doc.view_settings(view).escape)
        kept = view_templates.own_from_dict(view_templates.own_to_dict(doc.view_props[view]))
        self.assertIs(kept.get("escape"), True)                             # (saved with the project)
        found = drawings.plan(doc, storey, "Planta").escape
        self.assertEqual(len(found), 1)
        points, text, over = found[0]
        self.assertEqual(len(points), len(escape_routes.routes(doc)[shop].points))
        self.assertTrue(text.endswith(" m") and "," in text)
        self.assertFalse(over)                                              # (no country chosen: nothing asked)
        from arqbim.verify import project
        s = dict(project.settings(doc))
        s.update(country="PT")
        doc.ifc.set_verify_settings(s)
        doc.revision = getattr(doc, "revision", 0) + 1
        self.assertTrue(drawings.plan(doc, storey, "Planta").escape[0][2])  # (Portugal: over the 15 m)
        self.assertTrue(doc.set_view_props(view, escape=False))
        self.assertNotIn("escape", doc.view_props.get(view, {}))
        self.assertEqual(drawings.plan(doc, storey, "Planta").escape, [])

    def test_printed(self):
        from PySide6 import QtCore, QtGui, QtWidgets
        from arqbim.model import drawings
        from arqbim.ui import pdf
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.assertIsNotNone(app)
        image = QtGui.QImage(400, 300, QtGui.QImage.Format.Format_RGB32)
        image.fill(QtGui.QColor("white"))
        painter = QtGui.QPainter(image)
        to_page = lambda pts: np.asarray(pts, dtype=float) * 20.0 + 20.0      # noqa: E731
        pdf._escape(painter, [([(0.0, 0.0), (10.0, 0.0), (10.0, 8.0)], "18,0 m", True),
                              ([(0.0, 10.0), (15.0, 10.0)], "15,0 m", False)], to_page, 4.0)
        painter.end()
        red, green = QtGui.QColor(pdf.ESCAPE_COLOURS[1]), QtGui.QColor(pdf.ESCAPE_COLOURS[0])
        seen = {image.pixelColor(x, y).name() for x in range(0, 400, 1) for y in (20, 220)}
        self.assertIn(red.name(), seen)                                     # (the long one, along y = 0)
        self.assertIn(green.name(), seen)                                   # (the other, along y = 10)
        self.assertIsNotNone(drawings.escape_lines)


if __name__ == "__main__":
    unittest.main()
