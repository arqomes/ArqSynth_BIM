"""(0.669) The linked blocks on the set's own drawings (model/link_drawings.py, drawings.plan / section / elevation /
view3d_drawing): each block where the set has it — turned, moved —, cut with its own materials and layers, its doors
with their swing, its rooms labelled; a plan cutting each block at its own height; one building hiding another in an
elevation; a block not shown or not read left out; links=False as before. The real window: gui_smoke's
linked_drawings_flow."""

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "/tmp"), "arqbim_test_cache"))

import numpy as np  # noqa: E402
from PySide6 import QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, drawings  # noqa: E402
from arqbim.model import link_drawings as ld  # noqa: E402
from arqbim.model import project_links as pl  # noqa: E402
from arqbim.model.document import Document, ProjectLinksChange  # noqa: E402

SPEC = "parede_alv_20"


def make_block(folder, name="blocoA"):
    """A block's file: a 6 × 4 m room of four walls, a door in the first (its swing in the plan), a room «Sala»."""
    doc = Document()
    doc.new()
    spec = catalog.BY_KEY[SPEC]
    corners = [(0.0, 0.0), (6.0, 0.0), (6.0, 4.0), (0.0, 4.0)]
    walls = [bim.add_wall(doc, np.array((*corners[k], 0.0)), np.array((*corners[(k + 1) % 4], 0.0)), spec)
             for k in range(4)]
    bim.add_opening(doc, walls[0], catalog.OPENING_BY_KEY["porta_80"], bim.wall_frame(doc, walls[0]), 2.0, 1)
    bim.add_room(doc, (3.0, 2.0), "Sala")
    path = os.path.join(folder, name + ".ifc")
    doc.save(path)
    doc.discard()
    return path


def read(path):
    opened, stamp = pl.read(path)
    return pl.adopt(path, opened, stamp)[0]


def a_set(*links, wall=True):
    doc = Document()
    doc.new()
    if wall:
        bim.add_wall(doc, np.array((0.0, -5.0, 0.0)), np.array((10.0, -5.0, 0.0)), catalog.BY_KEY[SPEC])
    doc.execute(ProjectLinksChange(doc.project_links, list(links), "vincular"))
    return doc


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp()
        cls.path = make_block(cls.dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def setUp(self):
        self.block = read(self.path)
        self.storey = self.block.storeys()[0][0]
        self.own = drawings.plan(self.block, self.storey, "")
        self.docs = []

    def tearDown(self):
        for doc in self.docs:
            doc.discard()
        for doc in pl.forget_unused([]):
            doc.discard()

    def make(self, *links, wall=True):
        doc = a_set(*links, wall=wall)
        self.docs.append(doc)
        return doc

    def ground(self, doc):
        return sorted(doc.storeys(), key=lambda s: s[2])[0][0]


class Plan(_Base):
    def test_the_block_where_the_set_has_it(self):
        doc = self.make(pl.ProjectLink("A", self.path, (20.0, 0.0, 0.0), 90.0))
        d = drawings.plan(doc, self.ground(doc), "")
        alone = drawings.plan(doc, self.ground(doc), "", links=False)
        self.assertEqual(len(d.cut), len(alone.cut) + len(self.own.cut))
        self.assertEqual(len(d.hatch), len(d.cut))
        lo, hi = d.bounds()
        # the block's 6 × 4 turned a quarter: x 16 … 20 (and its walls' half thickness), y 0 … 6
        block_rings = np.vstack(d.cut[len(alone.cut):])
        self.assertAlmostEqual(float(block_rings[:, 0].max()), 20.1, places=3)
        self.assertAlmostEqual(float(block_rings[:, 0].min()), 15.9, places=3)
        self.assertAlmostEqual(float(block_rings[:, 1].min()), -0.1, places=3)
        self.assertAlmostEqual(float(block_rings[:, 1].max()), 6.1, places=3)
        self.assertAlmostEqual(float(lo[1]), -5.1, places=3)                  # (the set's own wall)

    def test_cut_with_the_blocks_materials(self):
        doc = self.make(pl.ProjectLink("A", self.path, (20.0, 0.0, 0.0), 90.0))
        d = drawings.plan(doc, self.ground(doc), "")
        alone = drawings.plan(doc, self.ground(doc), "", links=False)
        own_hatches = sorted(str(h) for _r, h in self.own.fills)
        added = sorted(str(h) for _r, h in d.fills[len(alone.fills):])
        self.assertEqual(added, own_hatches)                             # (its plaster | block | plaster)
        self.assertGreater(len(set(own_hatches)), 1)

    def test_its_doors_swing_and_its_rooms(self):
        self.assertGreater(len(self.own.symbols), 0)
        doc = self.make(pl.ProjectLink("A", self.path, (20.0, 0.0, 0.0), 90.0))
        d = drawings.plan(doc, self.ground(doc), "")
        self.assertEqual(len(d.symbols), len(self.own.symbols))
        turned = self.own.symbols.reshape(-1, 2) @ np.array(((0.0, 1.0), (-1.0, 0.0))) + (20.0, 0.0)
        np.testing.assert_allclose(np.sort(d.symbols.reshape(-1, 2), axis=0), np.sort(turned, axis=0), atol=1e-6)
        ((where, name, _number, area),) = d.rooms
        self.assertEqual(name, "Sala")
        np.testing.assert_allclose(where, (18.0, 3.0), atol=0.05)
        self.assertEqual(area, self.own.rooms[0][3])

    def test_a_block_on_a_higher_platform_cut_at_its_own_height(self):
        doc = self.make(pl.ProjectLink("A", self.path, (0.0, 10.0, 1.5)))
        storeys = doc.storeys()
        self.assertEqual(pl.storeys_in_set(doc.project_links[0], storeys)[self.storey], self.ground(doc))
        d = drawings.plan(doc, self.ground(doc), "")
        alone = drawings.plan(doc, self.ground(doc), "", links=False)
        # the set's plan is cut at 1,20; the block's floor at 1,50: cut where its own plan cuts it (2,70), not below it
        self.assertEqual(len(d.cut) - len(alone.cut), len(self.own.cut))
        self.assertEqual(len(d.symbols), len(self.own.symbols))

    def test_a_block_on_another_storey_is_not_on_this_plan(self):
        doc = self.make(pl.ProjectLink("A", self.path, (0.0, 10.0, 0.0)))
        upper = bim.add_storey(doc, "Piso 1", 3.0)
        self.assertEqual(len(drawings.plan(doc, upper, "").cut), 0)           # (the block's one storey is the ground)
        doc.project_links[0].origin = (0.0, 10.0, 3.0)                        # (the block raised onto the upper one)
        self.assertEqual(len(drawings.plan(doc, upper, "").cut), len(self.own.cut))
        self.assertEqual(len(drawings.plan(doc, self.ground(doc), "").cut), 1)

    def test_the_elevation_marks_round_all_the_buildings(self):
        from arqbim.model import symbols
        doc = self.make(pl.ProjectLink("A", self.path, (20.0, 0.0, 0.0), 90.0))
        lo, hi = symbols.extent(doc)
        np.testing.assert_allclose(lo, (0.0, -5.1), atol=1e-6)
        self.assertGreater(float(hi[0]), 20.0)
        self.assertGreater(float(hi[1]), 6.0)

    def test_the_elevation_marks_round_all_the_buildings(self):
        from arqbim.model import symbols
        doc = self.make(pl.ProjectLink("A", self.path, (20.0, 0.0, 0.0), 90.0))
        lo, hi = symbols.extent(doc)
        np.testing.assert_allclose(lo, (0.0, -5.1), atol=1e-6)
        self.assertGreater(float(hi[0]), 20.0)
        self.assertGreater(float(hi[1]), 6.0)

    def test_not_shown_not_read_and_links_off(self):
        link = pl.ProjectLink("A", self.path, (20.0, 0.0, 0.0), 90.0, visible=False)
        gone = pl.ProjectLink("C", os.path.join(self.dir, "nao_existe.ifc"))
        doc = self.make(link, gone)
        self.assertEqual(ld.placed(doc), [])
        self.assertEqual(len(drawings.plan(doc, self.ground(doc), "").cut), 1)


class Views(_Base):
    def test_an_elevation_behind_the_blocks_too(self):
        doc = self.make(pl.ProjectLink("A", self.path, (20.0, 0.0, 0.0)))
        e = drawings.elevation(doc, "S", "")
        lo, hi = e.bounds()
        self.assertAlmostEqual(float(hi[0] - lo[0]), 26.1, places=2)          # (the set's wall at 0 … to the block's 26,1)
        self.assertAlmostEqual(float(hi[1]), max(float(b.mesh.bounds()[1][2]) for b in self.block.objects.values()
                                                 if b.is_bim), places=2)
        self.assertGreater(len(e.symbols), 0)                                 # (its door's sign)

    def test_one_building_hides_another(self):
        front = pl.ProjectLink("A", self.path, (20.0, 0.0, 0.0))
        behind = pl.ProjectLink("B", self.path, (20.0, 10.0, 0.0))
        one = drawings.elevation(self.make(front, wall=False), "S", "")
        two = drawings.elevation(self.make(dataclass_copy(front), behind, wall=False), "S", "")
        # the same house right behind the first one: what is drawn of it lies on the first one's outline (without
        # hiding: twice the lines)
        self.assertLess(_length(two.lines), 1.5 * _length(one.lines))
        self.assertGreater(_length(two.lines), _length(one.lines))

    def test_a_section_through_a_block(self):
        doc = self.make(pl.ProjectLink("A", self.path, (20.0, 0.0, 0.0)))
        s = drawings.section(doc, (23.0, 2.0, 1.0), (1.0, 0.0, 0.0), "")
        alone = drawings.section(doc, (23.0, 2.0, 1.0), (1.0, 0.0, 0.0), "", links=False)
        self.assertEqual(len(alone.cut), 0)
        self.assertEqual(len(s.cut), 2)                                       # (its two walls cut across)
        self.assertGreater(len(s.fills), 2)                                    # (each by its layers)

    def test_a_3d_view(self):
        doc = self.make(pl.ProjectLink("A", self.path, (20.0, 0.0, 0.0)))
        with_block = drawings.view3d_drawing(doc, None, "")
        doc.project_links[0].visible = False
        alone = drawings.view3d_drawing(doc, None, "")
        self.assertGreater(len(with_block.lines), len(alone.lines))
        self.assertEqual(with_block.cut, [])


class Pieces(unittest.TestCase):
    def test_the_frame(self):
        class _Doc:
            pass
        m = pl.ProjectLink("A", "x", (5.0, 2.0, 1.0), 90.0).matrix()
        p = ld.Placed(None, _Doc(), m)
        point = np.array((1.0, 0.0, 0.5))
        in_set = p.to_set(point)
        np.testing.assert_allclose(in_set, (5.0, 3.0, 1.5), atol=1e-9)
        np.testing.assert_allclose(p.from_set(in_set), point, atol=1e-9)
        n, off, origin, u, v = (0.0, 1.0, 0.0), 2.0, np.array((1.0, 0.0, 0.0)), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)
        nb, offb, ob, ub, vb = p.frame(n, off, origin, u, v)
        self.assertAlmostEqual(float(nb @ point) - offb, float(np.array(n) @ in_set) - off)
        paper = ((in_set - origin) @ np.array(u), (in_set - origin) @ np.array(v))
        self.assertAlmostEqual(float((point - ob) @ ub), float(paper[0]))
        self.assertAlmostEqual(float((point - ob) @ vb), float(paper[1]))


def dataclass_copy(link):
    import dataclasses
    return dataclasses.replace(link)


def _length(lines):
    lines = np.asarray(lines, dtype=float).reshape(-1, 2, 2)
    return float(np.linalg.norm(lines[:, 1] - lines[:, 0], axis=1).sum()) if len(lines) else 0.0


if __name__ == "__main__":
    unittest.main()
