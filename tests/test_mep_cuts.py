"""(0.753) The networks' technical elevations, cuts and details: the upright planes by themselves (core/mep/side.py), and on a project — every height,
diameter and crossing written on paper compared with the model's own (model/mep_cuts.py) —, on sheets, in files, and after a change.

Run from the project folder: python -m unittest tests.test_mep_cuts
"""

import math
import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from arqbim import i18n  # noqa: E402
from arqbim.core.mep import drawn as dw  # noqa: E402
from arqbim.core.mep import side as sd  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, commands, drawings, dxf, sheets  # noqa: E402
from arqbim.model import mep_cuts as mc  # noqa: E402
from arqbim.model import mep_drawings as md  # noqa: E402
from arqbim.model import mep_sheets as ms  # noqa: E402
from arqbim.model.document import Document  # noqa: E402
from tests.test_mep_drawings import made, said  # noqa: E402
from tests.test_mep_water import house, run  # noqa: E402

RUN = "doc.mep.sheets"
_SAVED = {}


# ---------------------------------------------------------------- the planes by themselves

def block(x0, y0, z0, x1, y1, z1):
    """(vertices, triangles) of a box."""
    v = np.array([(x, y, z) for z in (z0, z1) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))], float)
    quads = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    return v, np.array([t for a, b, c, d in quads for t in ((a, b, c), (a, c, d))])


class Planes(unittest.TestCase):
    def test_seen_from_each_side(self):
        for deg in (0, 90, 180, 270, 23, -137):
            a = math.radians(deg)
            frame = sd.Frame((2.0, 1.0), (math.cos(a), math.sin(a)))
            for along, far, z in ((0.0, 0.0, 0.0), (1.5, 0.0, 2.0), (-0.4, 0.7, 1.0), (3.0, -2.0, -0.5)):
                p = (*frame.plan(along, far), z)
                self.assertAlmostEqual(frame.flat(p)[0], along, 9)
                self.assertAlmostEqual(frame.flat(p)[1], z, 9)
                self.assertAlmostEqual(frame.far(p), far, 9)
        north = sd.Frame((0.0, 0.0), (0.0, 1.0))                    # (looking to the north the east is at the right, and nothing is mirrored)
        self.assertEqual(north.flat((3.0, 5.0, 1.0)), (3.0, 1.0))
        south = sd.Frame((0.0, 0.0), (0.0, -1.0))
        self.assertEqual(south.flat((3.0, 5.0, 1.0))[0], -3.0)

    def test_what_of_a_line_is_in_the_box(self):
        frame, box = sd.Frame((0.0, 0.0), (0.0, 1.0)), sd.Box(0.0, 0.0, 4.0, 3.0, -0.5, 0.5)
        self.assertEqual(sd.inside(frame, box, (-1.0, 0.0, 1.0), (5.0, 0.0, 1.0)), ((0.0, 1.0), (4.0, 1.0)))
        self.assertEqual(sd.inside(frame, box, (5.0, 0.0, 1.0), (-1.0, 0.0, 1.0)), ((4.0, 1.0), (0.0, 1.0)))     # (the way it goes is kept)
        self.assertIsNone(sd.inside(frame, box, (1.0, 0.6, 1.0), (2.0, 0.6, 1.0)))                                # (behind it)
        self.assertIsNone(sd.inside(frame, box, (1.0, 0.0, 3.5), (2.0, 0.0, 3.5)))
        a, b = sd.inside(frame, box, (1.0, -1.0, 1.0), (2.0, 1.0, 1.0))                                           # (across it: only what is in it)
        self.assertAlmostEqual(a[0], 1.25)
        self.assertAlmostEqual(b[0], 1.75)
        a, b = sd.inside(frame, box, (1.0, -3.0, 1.0), (1.0, 3.0, 1.0))                                           # (straight at the eye: a point)
        self.assertAlmostEqual(math.dist(a, b), 0.0)

    def test_a_pipe_goes_through_a_slab_from_one_face_to_the_other(self):
        v, tris = block(0.0, 0.0, 2.8, 4.0, 4.0, 3.0)
        for at in ((1.0, 1.0), (2.0, 2.0), (3.99, 0.01)):           # (its middle: where its triangles meet)
            (z0, z1), = sd.pierced(v, tris, at)
            self.assertAlmostEqual(z0, 2.8)
            self.assertAlmostEqual(z1, 3.0)
        self.assertEqual(sd.pierced(v, tris, (4.03, 1.0)), [])
        self.assertEqual(len(sd.pierced_round(v, tris, (4.03, 1.0), 0.055)), 1)      # (its axis goes past the edge; the pipe does not)
        self.assertEqual(sd.pierced_round(v, tris, (4.06, 1.0), 0.055), [])

    def test_a_sloping_roof_is_as_thick_as_the_pipe_finds_it(self):
        v, tris = block(0.0, 0.0, 0.0, 4.0, 4.0, 0.2)
        v[:, 2] += 0.5 * v[:, 0]                                    # (27 degrees)
        (z0, z1), = sd.pierced_round(v, tris, (2.0, 2.0), 0.05)
        self.assertAlmostEqual(z0, 1.0 - 0.96 * 0.05 * 0.5, 3)
        self.assertAlmostEqual(z1, 1.2 + 0.96 * 0.05 * 0.5, 3)

    def test_solids_one_on_another_are_one_crossing(self):
        got = sd.through([(3.0, 3.02, "finish", "c"), (2.8, 3.0, "floor", "a"), (2.6, 2.61, "ceiling", "b"), (5.8, 6.0, "floor", "d"), (6.8, 7.0, "roof", "e")], 0.0, 6.5)
        self.assertEqual([(x.what, round(x.z0, 3), round(x.z1, 3)) for x in got], [("ceiling", 2.6, 2.61), ("floor", 2.8, 3.02), ("floor", 5.8, 6.0)])
        self.assertEqual(got[1].ids, ["a", "c"])
        self.assertEqual([(x.z0, x.z1) for x in sd.through([(2.8, 3.0, "floor", "a")], 2.9, 6.0)], [(2.9, 3.0)])     # (it begins in it)
        self.assertEqual(sd.through([(2.8, 3.0, "floor", "a")], 3.0, 6.0), [])                                       # (it stands on it)

    def test_a_wall_by_its_points(self):
        a = math.radians(23.0)
        turn = np.array(((math.cos(a), -math.sin(a)), (math.sin(a), math.cos(a))))
        ring = np.array(((0.0, 0.0), (5.0, 0.0), (5.0, 0.15), (0.0, 0.15))) @ turn.T
        one = sd.strip(ring)
        self.assertAlmostEqual(one.wide, 0.15, 6)
        self.assertAlmostEqual(math.dist(one.a, one.b), 5.0, 6)
        self.assertAlmostEqual(abs(one.way[0] * math.cos(a) + one.way[1] * math.sin(a)), 1.0, 9)
        self.assertIsNone(sd.strip([(0, 0), (4, 0), (4, 3), (0, 3)]))        # (an L of walls, a curved one: no strip)
        self.assertIsNone(sd.strip([(0, 0), (0.3, 0), (0.3, 0.3), (0, 0.3)]))
        self.assertIsNone(sd.strip([(0, 0), (1, 1), (2, 2)]))

    def risers(self, *places):
        return [sd.Riser(k, at, 0.055, 0.0, 6.0) for k, at in enumerate(places)]

    def test_each_riser_in_one_cut_and_only_one(self):
        wall = sd.Strip((0.0, 0.0), (8.0, 0.0), 0.15)
        got = sd.cuts(self.risers((0.3, 0.2), (2.0, 0.25), (3.9, 0.2), (7.5, 0.2), (3.0, 4.0)), [wall])
        self.assertEqual([[r.key for r in c.risers] for c in got], [[0, 1, 2], [3], [4]])       # (4 m along it; the last alone)
        for cut in got:
            for r in cut.risers:
                u, far = cut.frame.flat((*r.at, 0.0))[0], cut.frame.far(r.at)
                self.assertTrue(-1e-9 <= u <= cut.wide + 1e-9)
                self.assertLess(cut.front, far - r.radius)          # (the cut goes in front of it, not through it)
        self.assertGreater(got[0].frame.plan(0.0, got[0].front)[1], 0.075)      # (between their wall and them: no wall in front)

    def test_a_cut_goes_along_the_wall_the_riser_is_by(self):
        wall = sd.Strip((0.0, 0.0), (0.0, 5.0), 0.15)
        cut, = sd.cuts(self.risers((0.2, 1.0), (0.2, 3.0)), [wall])
        self.assertAlmostEqual(cut.wide, 2.0)
        self.assertAlmostEqual(abs(cut.frame.look[0]), 1.0)

    def test_the_same_again(self):
        places = [(0.3 + 0.9 * k % 7.0, 0.2 + (k % 3) * 0.25) for k in range(9)]
        wall = sd.Strip((0.0, 0.0), (8.0, 0.0), 0.15)
        one, two = (sd.cuts(self.risers(*places), [wall]) for _ in range(2))
        self.assertEqual([([r.key for r in c.risers], c.frame, c.front) for c in one], [([r.key for r in c.risers], c.frame, c.front) for c in two])
        self.assertEqual(sorted(r.key for c in one for r in c.risers), list(range(9)))
        self.assertEqual(sd.cuts([], [wall]), [])


# ---------------------------------------------------------------- on a project

def outline():
    return [(0.0, 0.0), (8.0, 0.0), (8.0, 5.0), (0.0, 5.0)]


def built(slabs=False):
    """A copy of the house with its networks, sized, its own chambers; slabs: with floors of 15 cm too, a ceiling and a flat roof."""
    if slabs not in _SAVED:
        doc = house()
        if slabs:
            for g, _n, z in sorted(doc.storeys(), key=lambda s: s[2])[:2]:
                bim.add_slab_outline(doc, outline(), z - 0.15, catalog.BY_KEY["laje_15"], storey=g)
            bim.add_ceiling(doc, outline(), height=2.6, storey=min(doc.storeys(), key=lambda s: s[2])[0])
        made(doc, electric=False)
        _SAVED[slabs] = os.path.join(tempfile.mkdtemp(), "a.ifc")
        doc.save(_SAVED[slabs])
    doc = Document()
    doc.open(_SAVED[slabs])
    return doc


def tags(drawing):
    return [x for x in drawing.net.labels if x.tag]


def heights(drawing):
    """[«h 0,55»] written at the connections."""
    return sorted(x.lines[1] for x in tags(drawing) if len(x.lines) > 1 and x.lines[1].startswith("h "))


def number(words):
    return float(words.replace("−", "-").replace("+", "").replace(",", "."))


class Base(unittest.TestCase):
    SLABS = False

    @classmethod
    def setUpClass(cls):
        i18n.set_language("pt")
        cls.doc = built(cls.SLABS)
        cls.mark = cls.doc.undo_mark()
        cls.low, cls.high = [g for g, _n, _z in sorted(cls.doc.storeys(), key=lambda s: s[2])][:2]

    def setUp(self):
        i18n.set_language("pt")

    def tearDown(self):
        i18n.set_language("pt")
        while self.doc.undo_mark() != self.mark and self.doc.can_undo():
            self.doc.undo()

    def view(self, kind, ref, doc=None):
        return drawings.of_view(doc or self.doc, kind, ref, "Título")

    def refs(self, kind):
        return [ref for k, ref in mc.refs(self.doc) if k == kind]

    def walls(self, doc=None):
        """[(ref, Side, [Stand], level)] of the elevations."""
        f = mc.found(doc or self.doc)
        return [(room + "|" + letter, side, stands, f.rooms[room]["level"]) for room, walls in f.walls.items() for letter, (side, stands) in walls.items()]


class Elevations(Base):
    def test_each_room_with_fixtures_its_plan_first_and_then_its_walls(self):
        names = [mc.name_of(self.doc, md.WALL, ref) for ref in self.refs(md.WALL)]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual([n.split(":")[0] for n in names if "planta" in n], ["WC (Térreo)", "Cozinha", "WC (Piso 1)"])
        self.assertIn("planta", names[0])
        self.assertIn("alçado", names[1])
        self.assertFalse(any("Corredor" in n or "Quarto" in n for n in names))
        on = [one.id for _ref, _side, stands, _level in self.walls() for one in stands]
        self.assertEqual(len(on), len(set(on)))                                 # (each fixture on one elevation)
        self.assertEqual(set(on), {g for g, x in md.read(self.doc).things.items() if x.sigla or x.kind in md.BOXED})
        self.assertEqual(mc.without(self.doc), [])

    def test_the_heights_written_are_the_models(self):
        """Compared with where the file has each connection, not with what the drawing was made from."""
        ifc, checked = self.doc.ifc, 0
        for ref, _side, stands, level in self.walls():
            want = []
            for one in stands:
                for port in ifc.ports(one.id):
                    if ifc.connected(port) is not None:
                        want.append(float(ifc._placement_si(port)[2, 3]) - level)
            got = [number(h[2:]) for h in heights(self.view(md.WALL, ref))]
            self.assertEqual(len(got), len(want), ref)
            for a, b in zip(sorted(got), sorted(want)):
                self.assertAlmostEqual(a, b, delta=0.0051, msg=ref)
            checked += len(got)
        self.assertGreater(checked, 12)

    def test_the_diameters_written_are_the_networks(self):
        reads = md.read(self.doc)
        for ref, _side, stands, _level in self.walls():
            mine = [x.lines[0] for x in tags(self.view(md.WALL, ref)) if len(x.lines) > 1 and x.lines[1].startswith("h ")]
            self.assertEqual(sum(1 for x in mine if " Ø" in x), len(mine), ref)
            for word in mine:
                code, size = word.split(" ")
                which = next(k for k, v in md.letters(self.doc).items() if v == code)
                self.assertIn(size, {p.size for p in reads.pipes.values() if p.set == which}, word)
            self.assertEqual(len(mine), sum(len(reads.things[one.id].ports) for one in stands))

    def test_the_widths_dimensioned_add_up_to_the_wall(self):
        for ref, side, stands, _level in self.walls():
            drawing = self.view(md.WALL, ref)
            values = [number(q[4]) for q in drawing.dims]
            self.assertEqual(len(values), len(stands) + 1, ref)
            self.assertAlmostEqual(sum(values), side.length, delta=0.006 * len(values), msg=ref)

    def test_framed_at_another_scale_the_dimensions_are_not_doubled(self):
        ref = self.walls()[0][0]
        drawing = self.view(md.WALL, ref)
        once = md.framed(drawing, 50, "x")
        again = md.framed(once, 25, "x")
        self.assertEqual(len(once.dims), len(drawing.dims))
        self.assertEqual([q[4] for q in again.dims], [q[4] for q in drawing.dims])

    def test_nothing_of_the_storey_above_nor_what_is_not_in_the_room(self):
        for ref, _side, _stands, level in self.walls():
            drawing = self.view(md.WALL, ref)
            ys = [p[1] for one in drawing.net.lines for p in one.points]
            self.assertLessEqual(max(ys), 3.02 + 1e-6 if level < 1.0 else level + 2.8 + mc.OVER + 1e-6, ref)
            self.assertGreaterEqual(min(ys), level - mc.LOWEST - 1e-6, ref)

    def test_the_walls_letters_are_on_the_plan_in_the_room(self):
        from shapely.geometry import Point, Polygon
        f = mc.found(self.doc)
        for room, walls in f.walls.items():
            drawing = self.view(md.WALL, room + "|")
            eyes = {m.text: m for m in drawing.net.marks if m.kind == "eye"}
            self.assertEqual(set(eyes), set(walls))
            for letter, mark in eyes.items():
                self.assertTrue(Polygon(f.rooms[room]["outline"]).contains(Point(mark.at)))
                look = walls[letter][0].look
                self.assertAlmostEqual(math.cos(math.radians(mark.angle)) * look[0] + math.sin(math.radians(mark.angle)) * look[1], 1.0, 6)

    def test_the_words_all_find_a_place(self):
        for kind, ref in mc.refs(self.doc):
            drawing = self.view(kind, ref)
            for n in mc.SCALES[kind]:
                one = md.framed(drawing, n, "x")
                laid = dw.on_paper(one.net, one.net_place, n / 1000.0)[0]
                self.assertLessEqual(laid.left, 0 if n == mc.SCALES[kind][0] else 2, (kind, ref, n))

    def test_a_fixture_moved_the_elevation_after_it(self):
        ref, side, stands, _level = next(x for x in self.walls() if len(x[2]) > 2)
        before = [q[4] for q in self.view(md.WALL, ref).dims]
        one = next(s for s in stands if s.kind == "basin")
        m = np.eye(4)
        m[:3, 3] = np.array((*one.way, 0.0)) * 0.10
        bim.transform_objects(self.doc, [one.id], m, "Mover")
        run(self.doc, "doc.mep.update")
        after = self.view(md.WALL, ref)
        self.assertNotEqual([q[4] for q in after.dims], before)
        self.assertAlmostEqual(sum(number(q[4]) for q in after.dims), side.length, delta=0.03)
        while self.doc.undo_mark() != self.mark:
            self.doc.undo()
        self.assertEqual([q[4] for q in self.view(md.WALL, ref).dims], before)

    def test_what_stands_in_the_middle_of_a_room_is_told(self):
        self.doc.active_storey = self.low
        bim.add_fixture(self.doc, np.array((4.0, 4.0, 0.0)), "basin", 0.0)
        run(self.doc, "doc.mep.update")
        run(self.doc, "doc.mep.water.generate", {"what": "all"})
        loose = mc.without(self.doc)
        if md.read(self.doc).things.keys() - {s.id for _r, _s, stands, _l in self.walls() for s in stands}:
            self.assertEqual(len(loose), 1)
            words = run(self.doc, RUN, preview=True).data["lines"]
            self.assertTrue(any(loose[0] in line and "sem alçado" in line for line in words), words)

    def test_a_room_taken_away_its_drawing_is_nothing(self):
        ref = self.refs(md.WALL)[1]
        self.assertIsNotNone(self.view(md.WALL, ref))
        bim.remove_rooms(self.doc, [ref.split("|")[0]])
        self.assertIsNone(self.view(md.WALL, ref))
        for bad in ("", "x|A", "|", ref.split("|")[0] + "|Z"):
            self.assertIsNone(self.view(md.WALL, bad), bad)

    def test_no_network_no_drawing(self):
        for doc in (Document(), house()):
            self.assertEqual(mc.refs(doc), [])
            for kind, ref in ((md.WALL, "x|A"), (md.CUT, "1"), (md.DETAIL, "wc"), (md.DETAIL, "chamber")):
                self.assertIsNone(self.view(kind, ref, doc))


class Cuts(Base):
    SLABS = True

    def risers(self):
        return [c for c in md.read(self.doc).columns if c.name]

    def test_every_riser_is_on_one_cut(self):
        cuts = mc.found(self.doc).cuts
        self.assertEqual(sorted(r.key for c in cuts for r in c.risers), sorted(k for k, c in enumerate(md.read(self.doc).columns) if c.name))
        self.assertGreater(len(self.risers()), 2)
        named = []
        for k in range(len(cuts)):
            drawing = self.view(md.CUT, str(k + 1))
            named += [x.lines[0] for x in tags(drawing)]
        self.assertEqual(sorted(named), sorted(c.name for c in self.risers()))
        for bad in ("0", str(len(cuts) + 1), "x", "", "-1", "1.0"):
            self.assertIsNone(self.view(md.CUT, bad), bad)

    def test_the_heights_of_the_floors_are_the_slabs(self):
        checked = 0
        for c in self.risers():
            top = c.open_z if c.open_z is not None else c.z1
            got = mc.crossings(self.doc, c)
            floors = [x for x in got if x.what == "floor"]
            want = [(max(z - 0.15, c.z0), z) for z in (0.0, 3.0) if c.z0 < z - 0.01 and top > z - 0.14]
            self.assertEqual(len(floors), len(want), c.name)
            for one, (z0, z1) in zip(floors, want):
                self.assertAlmostEqual(one.z0, z0, 3)
                self.assertAlmostEqual(one.z1, min(z1, top), 3)
                checked += 1
            self.assertEqual(any(x.what == "ceiling" for x in got), c.z0 < 2.6 and top > 2.62, c.name)
        self.assertGreater(checked, 2)

    def test_they_are_written_and_dimensioned(self):
        whole = " ".join(row.text for ref in self.refs(md.CUT) for row in self.view(md.CUT, ref).net.legend)
        self.assertIn("Laje, Piso 1: de +2,85 a +3,00", whole)
        self.assertIn("Teto falso: de +2,60", whole)
        self.assertNotIn("sem laje", whole)
        values = [q[4] for ref in self.refs(md.CUT) for q in self.view(md.CUT, ref).dims]
        self.assertIn("0,15", values)

    def test_where_there_is_no_slab_it_is_told(self):
        """A riser where there is no slab goes through none, and that is what the cut says, whatever ceiling there is under it."""
        slab = next(o.id for o in self.doc.objects.values() if o.is_bim and o.ifc_class == "IfcSlab" and o.storey == self.high)
        bim.delete(self.doc, [slab])
        whole = " ".join(row.text for ref in self.refs(md.CUT) for row in self.view(md.CUT, ref).net.legend)
        self.assertIn("Piso 1 (+3,00): sem laje no modelo neste ponto", whole)
        self.assertNotIn("Laje, Piso 1", whole)

    def test_its_place_on_the_plans_once_it_is_on_a_sheet(self):
        ref = "drains|" + self.low

        def eyes():
            return sorted(m.text for m in self.view(md.PLAN, ref).net.marks if m.kind == "eye")
        self.assertEqual(eyes(), [])
        run(self.doc, RUN, {"drawings": "cuts", "tables": False})
        there = eyes()
        self.assertTrue(there)
        self.assertEqual(len(there) % 2, 0)                                     # (at each end of its line)
        self.assertIn("Tn", [x.sample[1] for x in self.view(md.PLAN, ref).net.legend if x.sample])
        self.doc.undo()
        self.assertEqual(eyes(), [])


class Details(Base):
    def test_one_of_each_kind_and_a_chamber(self):
        self.assertEqual(self.refs(md.DETAIL), ["wc", "basin", "shower", "kitchen_sink", "water_heater", "chamber"])
        for ref in self.refs(md.DETAIL):
            drawing = self.view(md.DETAIL, ref)
            self.assertTrue(drawing.net.bodies and drawing.net.lines and drawing.dims, ref)

    def test_how_many_are_joined_alike_is_counted(self):
        reads = md.read(self.doc)
        for kind, those in mc.found(self.doc).kinds.items():
            one, alike, all_ = mc._typical(self.doc, reads, kind)
            self.assertEqual(all_, len(those))
            self.assertTrue(1 <= alike <= all_)
            self.assertIn("Ligação igual no modelo: {} de {}".format(alike, all_), [x.text for x in self.view(md.DETAIL, kind).net.legend])
            self.assertEqual(len(mc._joints(self.doc, reads, one)), max(len(mc._joints(self.doc, reads, x)) for x in those), kind)

    def test_only_its_own_pipes(self):
        """(found in the pictures: the pipes of what is beside it crossed the detail)"""
        reads = md.read(self.doc)
        for kind in mc.found(self.doc).kinds:
            one, _alike, _all = mc._typical(self.doc, reads, kind)
            own, ends = mc._own_pipes(reads, one)
            for other in reads.things.values():
                if other.id != one.id:
                    self.assertFalse(own & {member for _k, member in other.ports}, (kind, other.name))
            self.assertFalse(own & ends)

    def test_a_chambers_inverts(self):
        reads = md.read(self.doc)
        drawing = self.view(md.DETAIL, "chamber")
        lines = [x.lines for x in tags(drawing)]
        self.assertTrue(any(a.startswith("Sai Ø") for a, _b in lines), lines)
        self.assertTrue(any(a.startswith("Entra Ø") for a, _b in lines), lines)
        came = [number(b.split(" ")[1]) for a, b in lines if a.startswith("Entra")]
        went = [number(b.split(" ")[1]) for a, b in lines if a.startswith("Sai")]
        self.assertGreaterEqual(min(came), max(went) - 0.0051)                  # (what comes in is no lower than what goes out)
        rows = [x.text for x in drawing.net.legend if x.text.startswith("tampa")]
        self.assertEqual(len(rows), len(reads.boxes(md.DRAINS)))

    def test_no_trap_is_drawn_and_that_is_said(self):
        self.assertTrue(any("sifão" in n for n in self.view(md.DETAIL, "basin").net.notes))
        for ref in self.refs(md.DETAIL):
            self.assertTrue(any("não substitui o projeto da especialidade" in n for n in self.view(md.DETAIL, ref).net.notes), ref)


class OnSheets(Base):
    def on(self):
        details = {d.uid: tuple(d.parent[:2]) for d in self.doc.details}
        return {s.name: [details[v.ref] for v in s.views if v.kind == "detail"] for s in self.doc.sheets}

    def test_by_themselves(self):
        for drawn, kind in (("walls", md.WALL), ("cuts", md.CUT), ("details", md.DETAIL)):
            data = run(self.doc, RUN, {"drawings": drawn, "tables": False}).data
            there = [x for views in self.on().values() for x in views]
            self.assertEqual(sorted(there), sorted((kind, ref) for ref in self.refs(kind)), drawn)
            self.assertTrue(data["settled"])
            self.assertFalse(run(self.doc, RUN, {"drawings": drawn, "tables": False}).data["settled"], drawn)
            self.doc.undo()
            self.assertEqual(self.doc.sheets, [])

    def test_a_rooms_drawings_together_at_one_scale_and_the_details_at_one(self):
        run(self.doc, RUN, {"tables": False})
        of = {d.uid: d for d in self.doc.details}
        scales = {}
        for sheet in self.doc.sheets:
            for view in sheet.views:
                kind, ref = of[view.ref].parent[:2]
                if kind in md.TOGETHER:
                    self.assertIn(view.scale, mc.SCALES[kind])
                    self.assertEqual(of[view.ref].scale, view.scale)
                    scales.setdefault((kind, ref.split("|")[0] if kind == md.WALL else ""), set()).add(view.scale)
        self.assertTrue(all(len(found) == 1 for found in scales.values()), scales)
        details = [s for s in self.doc.sheets if any(of[v.ref].parent[0] == md.DETAIL for v in s.views)]
        self.assertLessEqual(len(details), (len(self.refs(md.DETAIL)) + 1) // 2)        # (at least two on a sheet)

    def test_of_some_networks(self):
        run(self.doc, RUN, {"what": "water", "tables": False})
        self.assertFalse({k for views in self.on().values() for k, _r in views} & set(md.TOGETHER))     # (all of them together only with them all)
        self.doc.undo()
        run(self.doc, RUN, {"what": "water", "drawings": "details", "tables": False})
        self.assertEqual({r for views in self.on().values() for _k, r in views}, {"wc", "basin", "shower", "kitchen_sink", "water_heater"})
        self.doc.undo()
        run(self.doc, RUN, {"what": "drains", "drawings": "details", "tables": False})
        self.assertEqual({r for views in self.on().values() for _k, r in views}, {"wc", "basin", "shower", "kitchen_sink", "chamber"})
        self.doc.undo()
        self.assertFalse(run(self.doc, RUN, {"what": "gas", "drawings": "walls"}).data["settled"])

    def test_made_again_the_same_and_named_so(self):
        run(self.doc, RUN, {"tables": False})
        names = [s.name for s in self.doc.sheets]
        self.assertTrue({"Cozinha: alçados técnicos", "Redes: cortes técnicos", "Redes: pormenores de ligação"} <= set(names), names)
        run(self.doc, RUN, {"tables": False, "again": True})
        self.assertEqual([s.name for s in self.doc.sheets], names)

    def test_the_sheets_go_off_when_the_networks_do(self):
        run(self.doc, RUN, {"tables": False})
        run(self.doc, "doc.mep.water.clear", {"everything": True})
        for sheet in self.doc.sheets:
            for v in sheet.views:
                drawings.of_view(self.doc, v.kind, v.ref, "x")                  # (none breaks)
        run(self.doc, RUN, {"tables": False})
        alive = set(md.views(self.doc))
        self.assertTrue(all(x in alive for views in self.on().values() for x in views))

    def test_saved_and_opened_the_same(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "x.ifc")
            self.doc.save(path)
            other = Document()
            other.open(path)
            self.assertEqual(mc.refs(other), mc.refs(self.doc))
            for kind, ref in mc.refs(self.doc):
                n = mc.SCALES[kind][0]
                self.assertEqual(sorted(said(self.view(kind, ref), n)), sorted(said(self.view(kind, ref, other), n)), (kind, ref))

    def test_in_english(self):
        i18n.set_language("en")
        whole = " ".join(w for kind, ref in mc.refs(self.doc) for w in [mc.name_of(self.doc, kind, ref), *said(drawings.of_view(self.doc, kind, ref, ""), mc.SCALES[kind][0])])
        data = run(self.doc, RUN).data
        whole += " ".join([data["words"], *data["lines"], *(s.name for s in self.doc.sheets)])
        for bad in ("Planta", "planta", "alçado", "Corte", "Pormenor", "soleira", "Entra", "Laje", "sem laje", "tampa", "Louças", "Ligação", "mep.", "{"):
            self.assertNotIn(bad, whole)

    def test_all_black_when_asked(self):
        run(self.doc, "doc.mep.look", {"ink": "black"})
        for kind, ref in mc.refs(self.doc):
            self.assertEqual({s.colour for s in self.view(kind, ref).net.styles.values()}, {"#000000"}, (kind, ref))

    def test_in_a_drawing_file_the_pieces_have_their_own_layer(self):
        with tempfile.TemporaryDirectory() as folder:
            for kind, ref, wanted in ((md.WALL, self.refs(md.WALL)[1], {"PISOS", md.LAYERS["cold"], md.LAYERS["cold"] + "_PECAS", md.LAYERS["drains"] + "_PECAS"}),
                                      (md.CUT, "1", {"PISOS", md.LAYERS["drains"] + "_PECAS"}),
                                      (md.DETAIL, "wc", {md.LAYERS["drains"], md.LAYERS["drains"] + "_PECAS"})):
                path = os.path.join(folder, "x.dxf")
                self.assertGreater(dxf.write(path, self.view(kind, ref), mc.SCALES[kind][0]), 10)
                with open(path, encoding="cp1252", errors="replace") as f:
                    lines = [x.rstrip("\r\n") for x in f]
                pairs = list(zip([x.strip() for x in lines[0::2]], lines[1::2]))
                on = {v for c, v in pairs if c == "8"}
                self.assertLessEqual(wanted, on, (kind, ref))
                table = {v for k, (c, v) in enumerate(pairs) if c == "2" and any(p == ("0", "LAYER") for p in pairs[max(0, k - 6):k])}
                self.assertLessEqual(on, table, (kind, ref))

    def test_they_go_to_pdf(self):
        from PySide6 import QtWidgets
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        from arqbim.ui import pdf
        for drawn in ("walls", "cuts", "details"):
            run(self.doc, RUN, {"drawings": drawn, "tables": False})
        block_ = {k: "" for k in ("project", "title", "number", "owner", "address", "author", "phase")}
        block_.update(extra=[], revisions=[], revision="", count="")
        pages = []
        for sheet in self.doc.sheets:
            views = [drawings.of_view(self.doc, v.kind, v.ref, "x") for v in sheet.views]
            frames = sheets.layout(sheet, [sheets.extent(d) for d in views])
            pages.append((sheet, [(d, f, "x") for d, f in zip(views, frames)], block_))
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "x.pdf")
            pdf.write_sheets(path, pages)
            with open(path, "rb") as f:
                self.assertEqual(f.read().count(b"/Type /Page\n"), len(pages))

    def test_the_library_asks_for_each_kind(self):
        from arqbim.core.automation import native
        flow = native.get("folhas_redes", "pt")
        self.assertEqual(set(flow.inputs["drawings"]["enum"]), set(ms.DRAWN))
        self.assertFalse(commands.run(self.doc, RUN, {"drawings": "nada"}).ok)


class Turned(unittest.TestCase):
    """The same house turned: the same drawings."""

    def test_the_same_words_whatever_the_way_it_faces(self):
        from tests.test_mep_crossings import house as rows
        found = []
        for degrees in (0.0, 23.0, 180.0):
            i18n.set_language("pt")
            doc = rows([[(4.6, "wc"), (5.7, "basin"), (7.0, "kitchen_sink")], [(4.6, "wc"), (5.7, "shower")]], degrees)
            run(doc, "doc.mep.water.generate", {"what": "all", "water_side": "down", "sewer_side": "down"})
            walls = {}
            f = mc.found(doc)
            for room, sides in f.walls.items():
                for letter, (side, stands) in sides.items():
                    drawing = drawings.of_view(doc, md.WALL, room + "|" + letter, "x")
                    walls[f.rooms[room]["name"], f.rooms[room]["storey"] == min(doc.storeys(), key=lambda s: s[2])[0], len(stands)] = (
                        heights(drawing), sorted(number(q[4]) for q in drawing.dims))
            found.append((walls, len(f.cuts), [r for k, r in mc.refs(doc) if k == md.DETAIL]))
        self.assertGreater(len(found[0][0]), 1)
        for other in found[1:]:
            self.assertEqual(found[0][1:], other[1:])
            self.assertEqual(set(found[0][0]), set(other[0]))
            for key, (high, wide) in found[0][0].items():
                self.assertEqual(high, other[0][key][0], key)
                for a, b in zip(wide, other[0][key][1]):                        # (half a centimetre is rounded one way or the other)
                    self.assertAlmostEqual(a, b, delta=0.0101, msg=key)


if __name__ == "__main__":
    unittest.main()
