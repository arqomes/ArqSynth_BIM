"""(0.602) A plan's cut worked out again after an edit from what was kept (drawings.cut_fills / cut_joins.join /
cut_hatches.build with a cache): the same as worked out whole, edit after edit."""

import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from arqbim.core.transform import translation  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, cut_hatches, cut_joins, drawings  # noqa: E402
from arqbim.model import graphic_styles as styles_model  # noqa: E402
from arqbim.model.document import Document  # noqa: E402

WALL, INNER = catalog.BY_KEY["parede_alv_20"], catalog.BY_KEY["parede_alv_15"]
N, OFFSET = np.array((0.0, 0.0, -1.0)), -1.2
ORIGIN, U, V = np.array((0.0, 0.0, 1.2)), np.array((1.0, 0.0, 0.0)), np.array((0.0, 1.0, 0.0))


def house(doc):
    """Three rooms in a row and a wall on its own: 11 walls, a door, two windows."""
    walls = []
    for a, b in (((0, 0), (12, 0)), ((12, 0), (12, 5)), ((12, 5), (0, 5)), ((0, 5), (0, 0))):
        walls.append(bim.add_wall(doc, np.array(a + (0.0,), float), np.array(b + (0.0,), float), WALL))
    for x in (4.0, 8.0):
        walls.append(bim.add_wall(doc, np.array((x, 0.0, 0.0)), np.array((x, 5.0, 0.0)), INNER))
    for k in range(4):
        walls.append(bim.add_wall(doc, np.array((20.0 + 3 * k, 0.0, 0.0)), np.array((20.0 + 3 * k, 4.0, 0.0)), WALL))
    walls.append(bim.add_wall(doc, np.array((20.0, 8.0, 0.0)), np.array((29.0, 8.0, 0.0)), WALL))
    bim.add_opening(doc, walls[0], catalog.OPENING_BY_KEY["porta_80"], bim.wall_frame(doc, walls[0]), 1.5, -1)
    bim.add_opening(doc, walls[2], catalog.OPENING_BY_KEY["janela_120"], bim.wall_frame(doc, walls[2]), 2.0, -1)
    bim.add_opening(doc, walls[2], catalog.OPENING_BY_KEY["janela_120"], bim.wall_frame(doc, walls[2]), 9.0, -1)
    return walls


class CutKept(unittest.TestCase):
    def setUp(self):
        self.doc = Document()
        self.walls = house(self.doc)
        self.kept = {"fills": {}, "build": {}}
        self.style = styles_model.clean(getattr(self.doc, "graphic_style", None))
        self.again = 0

    def both(self):
        objects = [o for o in self.doc.objects.values() if o.is_bim]
        args = (self.doc, objects, N, OFFSET, ORIGIN, U, V, None, "fine", None, None)
        whole = drawings.cut_fills(*args)
        was = dict(self.kept["fills"].get("join", {}).get("sig", {}))
        kept = drawings.cut_fills(*args, cache=self.kept["fills"])
        return whole, kept, was

    def check(self, what):
        (fills, own, whose), (fills2, own2, whose2), _was = self.both()
        self.assertEqual(own, own2, what)
        self.assertEqual(sorted(fills.parts, key=repr), sorted(fills2.parts, key=repr), what)
        for key, region in fills.parts.items():
            self.assertLess(region.symmetric_difference(fills2.parts[key]).area, 1e-6, "{}: {} {}".format(
                what, self.doc.get(key[0]).name if self.doc.get(key[0]) else key[0], key[1]))
        self.assertEqual(set(whose), set(whose2), what)
        self.assertEqual(set(fills.regions), set(fills2.regions), what)
        for key, region in fills.regions.items():
            self.assertLess(region.symmetric_difference(fills2.regions[key]).area, 1e-6, "{}: {}".format(what, key))
        a = cut_hatches.build(fills, whose, own, self.style, 100, ORIGIN, U, V, N * 0.001)
        b = cut_hatches.build(fills2, whose2, own2, self.style, 100, ORIGIN, U, V, N * 0.001, cache=self.kept["build"])
        self.assertEqual(set(a), set(b), what)
        def area(tris):
            return float(np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1).sum() / 2)

        def length(segs):
            return float(np.linalg.norm(segs[:, 1] - segs[:, 0], axis=1).sum())
        for owner in a:
            # (the same drawing: as much filled, as much line — a corner more along a straight side changes neither)
            self.assertAlmostEqual(area(a[owner][0]), area(b[owner][0]), places=4, msg="{}: {}".format(what, owner))
            self.assertAlmostEqual(length(a[owner][2]), length(b[owner][2]), places=3, msg="{}: {}".format(what, owner))

    def test_edit_after_edit(self):
        doc, w = self.doc, self.walls
        self.check("como abre")
        self.check("nada mudou")
        bim.resize_wall(doc, w[10], at_end=0.4)
        self.check("uma parede sozinha alongada")
        bim.transform_objects(doc, [w[4]], translation((0.5, 0.0, 0.0)), "Mover")
        self.check("uma divisória movida entre as paredes")
        bim.add_opening(doc, w[4], catalog.OPENING_BY_KEY["porta_80"], bim.wall_frame(doc, w[4]), 1.0, -1)
        self.check("uma porta na divisória")
        new = bim.add_wall(doc, np.array((0.0, 2.5, 0.0)), np.array((4.5, 2.5, 0.0)), INNER)
        self.check("uma parede nova entre duas")
        bim.set_type(doc, w[5], WALL)
        self.check("outra divisória mais grossa")
        bim.delete(doc, [new])
        self.check("a parede nova apagada")
        doc.undo()
        self.check("desfeito")
        doc.undo()
        doc.undo()
        self.check("desfeito mais duas vezes")
        bim.transform_objects(doc, [w[1]], translation((1.0, 0.0, 0.0)), "Mover")
        self.check("uma parede exterior movida (as vizinhas esticam)")

    def test_only_what_changed_is_worked_out(self):
        if cut_joins.CHECK_JOINS:                        # (then every join is also worked out whole, to compare)
            self.skipTest("ARQSYNTH_CHECK_JOINS")
        self.check("como abre")
        calls = []
        real = cut_joins._butt_joins

        def counted(elements, apart=()):
            calls.append(len(elements))
            return real(elements, apart)
        cut_joins._butt_joins = counted
        try:
            bim.resize_wall(self.doc, self.walls[10], at_end=0.4)        # (the wall on its own, far from the house)
            objects = [o for o in self.doc.objects.values() if o.is_bim]
            drawings.cut_fills(self.doc, objects, N, OFFSET, ORIGIN, U, V, None, "fine", None, None,
                               cache=self.kept["fills"])
            self.assertEqual(len(calls), 1)
            self.assertLess(calls[0], 5)                                 # (not the eleven walls)
            del calls[:]
            drawings.cut_fills(self.doc, objects, N, OFFSET, ORIGIN, U, V, None, "fine", None, None,
                               cache=self.kept["fills"])
            self.assertEqual(calls, [])                                  # (nothing changed: nothing joined)
        finally:
            cut_joins._butt_joins = real


if __name__ == "__main__":
    unittest.main()
