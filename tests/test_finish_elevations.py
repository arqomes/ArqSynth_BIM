"""0.699 — AutoFinishing's interior elevations (model/finish_elevations.py, docs/ARQSYNTH_AUTOFINISHING.md §4.12): a
room's walls lettered from the south one, each wall's elevation with its finishes' fills, codes and heights, the
room's sheet with its finishes table, the marks on the finish plan, made once."""

import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, commands, drawings  # noqa: E402
from arqbim.model import finish_elevations as fe  # noqa: E402
from arqbim.model.document import Document  # noqa: E402
from tests.test_finish_doc import room_of, run  # noqa: E402


class Bathroom(unittest.TestCase):
    """The bathroom of test_finish_doc: 3,00 × 2,40 inside (from 0,10; 0,10), a door in the south wall, a window in
    the north wall; tiles to 2,10, paint over them."""

    @classmethod
    def setUpClass(cls):
        cls.doc, cls.room, _walls = room_of(3.2, 2.6, "Casa de banho")
        run(cls.doc, "doc.finish.rooms")

    def test_walls_lettered_from_the_south(self):
        found = fe.sides(self.doc, self.room)
        self.assertEqual([s.letter for s in found], ["A", "B", "C", "D"])
        looks = [tuple(np.round(s.look, 6)) for s in found]
        self.assertEqual(looks, [(0.0, -1.0), (1.0, 0.0), (0.0, 1.0), (-1.0, 0.0)])     # (south, east, north, west)
        self.assertEqual([round(s.length, 3) for s in found], [3.0, 2.4, 3.0, 2.4])
        # (seen from inside, its left end first: the south wall from the east end)
        self.assertEqual(tuple(float(c) for c in np.round(found[0].b, 3)), (3.1, 0.1))

    def test_an_elevation(self):
        drawing = fe.elevation(self.doc, fe.ref_of(self.room, "C"), "C")
        tags = sorted(a[3] for a in drawing.annotations if a[0] == "keynote")
        self.assertEqual(tags, ["R1", "R2"])
        self.assertEqual(len(drawing.finish_fills), 2)
        tiles = next(parts for colour, parts in drawing.finish_fills if colour == fe.wall_colours(
            fe.fp.codes(self.doc))[("R", "azulejo_30x60")])
        # the tiles on the north wall: from its left end (x 0) to its right (3,00), the window taken out
        outline, holes = tiles[0]
        self.assertAlmostEqual(float(outline[:, 0].min()), 0.0, places=2)
        self.assertAlmostEqual(float(outline[:, 0].max()), 3.0, delta=0.02)     # (the next wall's tiles butt)
        from shapely.geometry import Polygon     # (the window, 1,20 wide from 1,00 up, through the tiles' top: notched)
        laid = sum(Polygon(o, hs).area for o, hs in tiles)
        self.assertAlmostEqual(laid, 2.986 * 2.08 - 1.20 * 1.10, delta=0.05)
        heights = [d[4] for d in drawing.dims]
        self.assertEqual(heights[0], "2,08")              # (the finished floor 2 cm up, the tiles to 2,10)
        self.assertEqual(len(heights), 2)
        self.assertTrue(len(drawing.cut) >= 2)            # (the side walls, cut)
        x0, y0, x1, y1 = drawing.frame
        self.assertLess(x0, 0.0)
        self.assertGreater(x1, 3.0)
        self.assertIsNone(fe.elevation(self.doc, fe.ref_of(self.room, "Z"), "Z"))

    def test_the_room_table(self):
        table = fe.room_table(self.doc, self.room)
        rows = {r[0]: r for r in table.rows}
        self.assertEqual(sorted(rows), ["P1", "R1", "R2", "T1"])
        self.assertEqual(rows["R1"][3], "A, B, C, D")
        self.assertEqual(rows["P1"][3], "todo o compartimento")


class Sheets(unittest.TestCase):
    def test_made_once_and_undone(self):
        doc, room, _w = room_of(3.2, 2.6, "Casa de banho")
        run(doc, "doc.finish.rooms")
        result = run(doc, "doc.finish.elevations")
        self.assertEqual(len(result.data["details"]), 4)
        self.assertEqual(result.data["sheets"], ["Alçados interiores — 1 Casa de banho"])
        sheet = next(s for s in doc.sheets if s.name == result.data["sheets"][0])
        self.assertEqual([v.kind for v in sheet.views], ["detail"] * 4 + [fe.table_kind(room)])
        self.assertEqual(sheet.views[-1].ref, "")
        names = [doc.detail(v.ref).name for v in sheet.views[:4]]
        self.assertEqual(names, ["Alçado {} — 1 Casa de banho".format(k) for k in "ABCD"])
        drawn = drawings.of_view(doc, "detail", sheet.views[2].ref, "")
        self.assertEqual(sorted(a[3] for a in drawn.annotations if a[0] == "keynote"), ["R1", "R2"])
        self.assertEqual(drawings.of_view(doc, fe.table_kind(room), "", "").title, "Acabamentos — 1 Casa de banho")
        mark = doc.undo_mark()
        again = run(doc, "doc.finish.elevations")       # (all there as it is: nothing, no undo step)
        self.assertEqual((again.data["details"], again.data["sheets"], doc.undo_mark()), ([], [], mark))
        # the finish plan: the walls' marks in the room
        run(doc, "doc.finish.plans")
        plan = next(v for v in doc.details if v.parent[0] == "finishes")
        marks = drawings.of_view(doc, "detail", plan.uid, "").marks
        self.assertEqual(sorted(m.tag for m in marks if m.kind == "elevation"), ["A", "B", "C", "D"])
        a = next(m for m in marks if m.tag == "A")
        self.assertEqual(tuple(np.round(a.look, 6)), (0.0, -1.0))
        doc.undo()                                      # (the plans)
        doc.undo()                                      # (the elevations)
        self.assertFalse(any(s.name.startswith("Alçados interiores") for s in doc.sheets))
        self.assertFalse(any(v.parent[0] == fe.KIND for v in doc.details))

    def test_walls_in_a_line_one_elevation(self):
        doc = Document()
        bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0.0, 0.0), (1.6, 0.0, 0.0), (3.2, 0.0, 0.0),
                                                      (3.2, 2.6, 0.0), (0.0, 2.6, 0.0))],
                          catalog.BY_KEY["parede_alv_20"])
        room = bim.add_room(doc, (1.6, 1.3), "Quarto")
        found = fe.sides(doc, room)
        self.assertEqual(len(found), 4)
        self.assertAlmostEqual(found[0].length, 3.0, places=3)

    def test_a_bedroom_with_its_skirting(self):
        """(0.699) A bedroom: the general profile — a skirting (Rd1), the paint over it; the finish plan of its storey
        made with them (before, a code «Rd1» stopped it) and its elevations with both tagged."""
        doc, room, _w = room_of(4.2, 3.7, "Quarto", window_at=None)
        run(doc, "doc.finish.rooms")
        run(doc, "doc.finish.elevations")
        run(doc, "doc.finish.plans")
        drawn = fe.elevation(doc, fe.ref_of(room, "B"), "B")
        self.assertIn("Rd1", [a[3] for a in drawn.annotations if a[0] == "keynote"])
        plan = next(v for v in doc.details if v.parent[0] == "finishes")
        self.assertEqual(sorted(m.tag for m in drawings.of_view(doc, "detail", plan.uid, "").marks), list("ABCD"))

    def test_nothing_finished(self):
        doc, _room, _w = room_of(3.2, 2.6, "Casa de banho")
        self.assertFalse(commands.run(doc, "doc.finish.elevations", {}).ok)


if __name__ == "__main__":
    unittest.main()
