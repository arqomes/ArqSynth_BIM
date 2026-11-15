"""(0.598) The simple shapes made here (ifc/quick_mesh.py) and the shapes remembered (IfcModel._shape_recall): the
same solids as the geometry kernel's, and never a stale one."""

import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from arqbim.core.transform import translation  # noqa: E402
from arqbim.ifc import catalog, quick_mesh  # noqa: E402
from arqbim.model import bim  # noqa: E402
from arqbim.model.document import Document  # noqa: E402

WALL = catalog.BY_KEY["parede_alv_20"]


def kernel(ifc, guid, painted=False):
    """An element's shape by the kernel alone: (verts, tris, colours)."""
    return ifc._kernel_mesh(ifc._settings(), ifc.by_guid(guid), False, painted)


class _Counting:
    """The kernel's calls counted, by the elements' GlobalIds."""

    def __init__(self, ifc):
        self.ifc, self.seen = ifc, []
        self._real = ifc._kernel_mesh

    def __enter__(self):
        from arqbim.ifc import model
        if model.CHECK_SHAPES:                           # (then every shape is also made by the kernel, to compare)
            raise unittest.SkipTest("ARQSYNTH_CHECK_SHAPES")

        def counted(settings, e, joined=False, painted=False):
            self.seen.append(e.GlobalId)
            return self._real(settings, e, joined, painted)
        self.ifc._kernel_mesh = counted
        return self

    def __exit__(self, *exc):
        del self.ifc._kernel_mesh
        return False


class QuickShapes(unittest.TestCase):
    def setUp(self):
        self.doc = Document()
        self.ifc = self.doc.ifc

    def same(self, guid):
        e = self.ifc.by_guid(guid)
        quick = quick_mesh.quick_mesh(e, self.ifc._placement_si, self.ifc.unit_scale)
        self.assertIsNotNone(quick, "não feita aqui: {}".format(e.is_a()))
        ref = kernel(self.ifc, guid)
        ok, why = quick_mesh.same_solid(quick, ref[:2])
        self.assertTrue(ok, why)
        return quick

    def test_wall_alone_and_with_openings(self):
        wall = bim.add_wall(self.doc, (0.0, 0.0, 0.0), (6.0, 0.0, 0.0), WALL)
        self.same(wall)
        bim.add_opening(self.doc, wall, catalog.OPENING_BY_KEY["porta_80"], bim.wall_frame(self.doc, wall), 0.6, -1)
        bim.add_opening(self.doc, wall, catalog.OPENING_BY_KEY["janela_120"], bim.wall_frame(self.doc, wall), 2.5, -1)
        bim.add_opening(self.doc, wall, catalog.OPENING_BY_KEY["janela_120"], bim.wall_frame(self.doc, wall), 4.4, -1)
        verts, tris = self.same(wall)
        # the door's and the windows' holes are there: less than the plain wall's volume
        from arqbim.core.mesh import TriMesh
        self.assertLess(TriMesh(verts, tris).volume(), 6.0 * 0.2 * 2.8 - 0.5)

    def test_walls_joined_at_a_corner_and_a_slab(self):
        a = bim.add_wall(self.doc, (0.0, 0.0, 0.0), (5.0, 0.0, 0.0), WALL)
        d = np.array((1.0, 0.0, 0.0))
        b = bim.add_wall(self.doc, (5.0, 0.0, 0.0), (5.0, 4.0, 0.0), WALL, prev=(a, d))
        self.same(a)                                     # (their ends cut at the mitre: a footprint, not a box)
        self.same(b)
        slab = bim.add_slab(self.doc, np.array((0.0, 0.0, 0.0)), 5.0, 4.0, catalog.BY_KEY["laje_12"])
        self.same(slab)

    def test_what_is_not_simple_is_left_to_the_kernel(self):
        wall = bim.add_wall(self.doc, (0.0, 0.0, 0.0), (6.0, 0.0, 0.0), WALL)
        door = bim.add_opening(self.doc, wall, catalog.OPENING_BY_KEY["porta_80"], bim.wall_frame(self.doc, wall),
                               0.6, -1)
        e = self.ifc.by_guid(door)                       # (a door: several pieces, each in its colour)
        self.assertIsNone(quick_mesh.quick_mesh(e, self.ifc._placement_si, self.ifc.unit_scale))

    def test_edge_segments_do_not_depend_on_the_triangles(self):
        v = np.array(((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)), float)
        one = quick_mesh.edge_segments(v, [(0, 1, 2), (0, 2, 3)])
        other = quick_mesh.edge_segments(v, [(0, 1, 3), (1, 2, 3)])
        self.assertEqual(one, other)
        self.assertEqual(len(one), 4)


class ShapesRemembered(unittest.TestCase):
    def setUp(self):
        self.doc = Document()
        self.ifc = self.doc.ifc
        self.wall = bim.add_wall(self.doc, (0.0, 0.0, 0.0), (6.0, 0.0, 0.0), WALL)
        self.door = bim.add_opening(self.doc, self.wall, catalog.OPENING_BY_KEY["porta_80"],
                                    bim.wall_frame(self.doc, self.wall), 0.6, -1)
        self.window = bim.add_opening(self.doc, self.wall, catalog.OPENING_BY_KEY["janela_120"],
                                      bim.wall_frame(self.doc, self.wall), 3.0, -1)

    def shown_as_kernel(self, guid):
        from arqbim.ifc.model import COLOURED
        mesh = self.doc.get(guid).mesh
        ref = kernel(self.ifc, guid, painted=self.ifc.by_guid(guid).is_a() in COLOURED)
        ok, why = quick_mesh.same_solid((mesh.verts, mesh.tris), ref[:2], closed=False)
        self.assertTrue(ok, "{}: {}".format(self.ifc.by_guid(guid).is_a(), why))
        if ref[2] is not None:
            self.assertIsNotNone(mesh.colors)
            self.assertEqual({tuple(c) for c in np.round(mesh.colors, 3).tolist()},
                             {tuple(c) for c in np.round(ref[2], 3).tolist()})

    def test_a_wall_moved_takes_its_door_without_the_kernel(self):
        was = float(self.doc.get(self.door).mesh.bounds()[0][1])
        with _Counting(self.ifc) as k:
            bim.transform_objects(self.doc, [self.wall], translation((0.0, 2.0, 0.0)), "Mover")
        self.assertNotIn(self.door, k.seen)              # (only moved: put where it went)
        self.assertNotIn(self.window, k.seen)
        self.assertNotIn(self.wall, k.seen)
        for g in (self.wall, self.door, self.window):
            self.shown_as_kernel(g)
        self.assertAlmostEqual(float(self.doc.get(self.door).mesh.bounds()[0][1]), was + 2.0, places=6)

    def test_undo_and_redo_bring_the_shapes_back_without_the_kernel(self):
        bim.transform_objects(self.doc, [self.wall], translation((1.0, 0.0, 0.0)), "Mover")
        with _Counting(self.ifc) as k:
            self.doc.undo()
            self.doc.redo()
            self.doc.undo()
        self.assertEqual(k.seen, [])
        for g in (self.wall, self.door, self.window):
            self.shown_as_kernel(g)

    def test_a_shape_changed_in_place_is_made_again(self):
        bim.resize_wall(self.doc, self.wall, height=3.4)   # (its extrusion made deeper: the same entities)
        self.shown_as_kernel(self.wall)
        self.assertAlmostEqual(float(self.doc.get(self.wall).mesh.bounds()[1][2]), 3.4, places=6)
        self.doc.undo()
        self.shown_as_kernel(self.wall)
        self.assertAlmostEqual(float(self.doc.get(self.wall).mesh.bounds()[1][2]), 2.8, places=6)

    def test_a_door_moved_along_its_wall(self):
        bim.move_filling(self.doc, self.door, s=1.5)
        for g in (self.wall, self.door, self.window):
            self.shown_as_kernel(g)
        self.doc.undo()
        for g in (self.wall, self.door, self.window):
            self.shown_as_kernel(g)

    def test_versions_follow_undo(self):
        e = self.ifc.by_guid(self.wall)
        before = self.ifc._shape_key(e)
        bim.resize_wall(self.doc, self.wall, height=3.0)
        changed = self.ifc._shape_key(e)
        self.assertNotEqual(before, changed)
        self.doc.undo()
        self.assertEqual(self.ifc._shape_key(self.ifc.by_guid(self.wall)), before)
        self.doc.redo()
        self.assertEqual(self.ifc._shape_key(self.ifc.by_guid(self.wall)), changed)

    def test_a_door_given_another_type(self):
        bim.set_type(self.doc, self.door, catalog.OPENING_BY_KEY["porta_90"])
        for g in (self.wall, self.door, self.window):
            self.shown_as_kernel(g)
        self.doc.undo()
        for g in (self.wall, self.door, self.window):
            self.shown_as_kernel(g)

    def test_a_second_door_of_the_same_type_is_not_made_by_the_kernel(self):
        spec = catalog.OPENING_BY_KEY["porta_80"]
        with _Counting(self.ifc) as k:
            other = bim.add_opening(self.doc, self.wall, spec, bim.wall_frame(self.doc, self.wall), 4.8, -1)
        first = list(k.seen)
        with _Counting(self.ifc) as k:
            wall2 = bim.add_wall(self.doc, (0.0, 5.0, 0.0), (0.0, 9.0, 0.0), WALL)
            third = bim.add_opening(self.doc, wall2, spec, bim.wall_frame(self.doc, wall2), 1.0, -1)
        self.assertNotIn(third, k.seen)                  # (made of the same things as the one before: put in place)
        self.assertLessEqual(len(first), 1)
        for g in (self.wall, self.door, other, wall2, third):
            self.shown_as_kernel(g)
        # …and a copy of the wall with its doors and window: made of the same things as the originals — none of them
        # by the kernel, each in its pieces' colours (0.598: a copy keeps its pieces' styles)
        with _Counting(self.ifc) as k:
            new = bim.copy_objects(self.doc, [self.wall], [translation((0.0, -4.0, 0.0))], "Copiar")
        self.assertEqual(k.seen, [])
        copies = list(bim._fillings(self.doc, new[0]))
        self.assertEqual(len(copies), 3)
        for g in new + copies:
            self.shown_as_kernel(g)
        for g in copies:
            self.assertIsNotNone(self.doc.get(g).mesh.colors)
            original = self.window if self.ifc.by_guid(g).is_a("IfcWindow") else self.door
            self.assertEqual({tuple(c) for c in np.round(self.doc.get(g).mesh.colors, 3).tolist()},
                             {tuple(c) for c in np.round(self.doc.get(original).mesh.colors, 3).tolist()})

    def test_kernel_only_switch(self):
        from arqbim.ifc import model
        was = model.QUICK_SHAPES
        model.QUICK_SHAPES = False
        try:
            with _Counting(self.ifc) as k:
                bim.transform_objects(self.doc, [self.wall], translation((0.0, 1.0, 0.0)), "Mover")
            self.assertIn(self.door, k.seen)
            self.assertIn(self.wall, k.seen)
        finally:
            model.QUICK_SHAPES = was


if __name__ == "__main__":
    unittest.main()
