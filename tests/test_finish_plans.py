"""0.690 — AutoFinishing's drawings: the finish plan of each storey (the rooms filled by their floor's finish, their
codes, the floors' legend) and the finishes schedule, on sheets made by «Plantas de acabamentos»."""

import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_finish_doc import made, room_of, run  # noqa: E402

from arqbim.core.finish import profiles as pf  # noqa: E402
from arqbim.core.finish import zones as zn  # noqa: E402
from arqbim.model import commands, drawings, finish_plans  # noqa: E402
from arqbim.model.graphic_rules import PALETTE  # noqa: E402


def floor_key(doc, room):
    return next(m.finish for m in made(doc, room) if m.stamp["role"] == pf.FLOOR)


class Plans(unittest.TestCase):

    def setUp(self):
        self.doc, self.room, _walls = room_of(3.2, 2.6, "Casa de banho")
        run(self.doc, "doc.furnish.rooms", {"bath": "duche"})
        run(self.doc, "doc.finish.rooms")
        self.storey = self.doc.ifc.space_storey(self.room)

    def test_codes_by_where_they_go(self):
        doc, room = self.doc, self.room
        table = finish_plans.codes(doc)
        laid = {(finish_plans.GROUP_OF[m.stamp["role"]], m.finish) for m in made(doc, room)}
        self.assertEqual(set(table), laid)                      # (a code a finish where it goes, no more)
        floor = next(m.finish for m in made(doc, room) if m.stamp["role"] == pf.FLOOR)
        self.assertEqual(table[("P", floor)], "P1")
        walls = sorted(key for g, key in table if g == "R")
        self.assertEqual([table[("R", k)] for k in walls], ["R{}".format(k + 1) for k in range(len(walls))])
        words = finish_plans.tag_words(finish_plans.room_codes(doc)[room])
        self.assertTrue(words.startswith("P1 · "), words)
        self.assertIn("T1", words)

    def test_the_plan_filled_by_the_floor(self):
        doc, room = self.doc, self.room
        drawing = finish_plans.finish_plan(doc, self.storey, "Planta de acabamentos")
        info = doc.ifc.space_info(room)
        [(colour, parts)] = drawing.finish_fills
        self.assertEqual(colour, PALETTE[0])
        from shapely.geometry import Polygon
        self.assertAlmostEqual(sum(Polygon(o, h).area for o, h in parts), info["area"], places=3)
        title, rows = drawing.finish_legend
        self.assertEqual((title, len(rows), rows[0][0]), ("Pavimentos", 1, PALETTE[0]))
        self.assertTrue(rows[0][1].startswith("P1 — "))
        [tag] = drawing.rooms
        self.assertIn("m² — P1 · ", tag[3])
        self.assertGreater(len(drawing.cut), 0)                 # (the plan itself: its walls cut)
        # painted: the room's floor in its colour, lighter, on the paper
        from PySide6 import QtCore, QtGui, QtWidgets
        from arqbim.ui import pdf
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        image = QtGui.QImage(400, 300, QtGui.QImage.Format.Format_RGB32)
        image.fill(QtGui.QColor("white"))
        painter = QtGui.QPainter(image)
        pdf.paint_drawing(painter, drawing, 50, (100.0, 75.0), 2.0)
        painter.end()
        blue = QtGui.QColor(PALETTE[0])
        tinted = [image.pixelColor(x, y) for x in range(0, 400, 2) for y in range(0, 300, 2)]
        self.assertTrue(any(c.blue() > c.red() + 20 and c.red() > blue.red() for c in tinted))

    def test_the_schedule(self):
        doc, room = self.doc, self.room
        table = finish_plans.schedule(doc)
        codes = [r[0] for r in table.rows]
        self.assertEqual(codes[0], "P1")
        order = [finish_plans.GROUPS.index(c.rstrip("0123456789")) for c in codes]
        self.assertEqual(order, sorted(order))                  # (floor, skirting, walls, ceiling)
        floor = table.rows[0]
        self.assertEqual(floor[1], "Pavimento")
        self.assertIn("Casa de banho", floor[4])
        self.assertEqual(floor[3], "{:.0f} mm".format(zn.thickness(floor_key(doc, room)) * 1000.0))
        area = float(floor[5].replace(",", "."))
        self.assertAlmostEqual(area, doc.ifc.space_info(room)["area"], delta=0.05)
        self.assertEqual(len(table.header), len(floor))
        self.assertIn("não exigências legais", table.totals)

    def test_on_sheets_once(self):
        doc = self.doc
        sheets, details = len(doc.sheets), len(doc.details)
        mark = doc.undo_mark()
        result = run(doc, "doc.finish.plans").data
        self.assertEqual(doc.undo_mark(), mark + 1)             # (one undo step)
        self.assertEqual(len(result["details"]), 1)
        self.assertEqual(len(doc.sheets), sheets + 2)
        detail = doc.details[-1]
        self.assertEqual((tuple(detail.parent), detail.scale), (("finishes", self.storey), 100))
        self.assertTrue(detail.name.startswith("Planta de acabamentos — "))
        plan_sheet, map_sheet = doc.sheets[-2:]
        self.assertEqual([(v.kind, v.ref) for v in plan_sheet.views], [("detail", detail.uid)])
        self.assertEqual([(v.kind, v.ref) for v in map_sheet.views], [("finish_map", "")])
        drawn = drawings.of_view(doc, "detail", detail.uid, "")
        self.assertTrue(drawn.finish_fills)                     # (kept by the detail's rectangle)
        self.assertEqual(drawings.of_view(doc, "finish_map", "", "").title, "Mapa de acabamentos")
        self.assertEqual(result["codes"][0]["code"], "P1")
        # again: no sheet twice, the plan kept
        mark = doc.undo_mark()
        again = run(doc, "doc.finish.plans").data
        self.assertEqual(doc.undo_mark(), mark)                 # (nothing to do: no undo step)
        self.assertEqual((again["sheets"], again["details"], len(doc.sheets), len(doc.details)),
                         ([], [], sheets + 2, details + 1))
        self.assertEqual(len(again["already_there"]), 2)
        doc.undo()
        self.assertEqual((len(doc.sheets), len(doc.details)), (sheets, details))

    def test_nothing_finished(self):
        doc, _room, _walls = room_of(3.0, 3.0, "Quarto")
        result = commands.run(doc, "doc.finish.plans", {})
        self.assertFalse(result.ok)
        self.assertIn("aplique os acabamentos", result.message)


if __name__ == "__main__":
    unittest.main()
