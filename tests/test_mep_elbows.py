"""(0.737) The drains turn by two bends of 45° with a short straight piece between them, not by one of 90°: made by hand, on a
fixture's branch and in the networks generated; what the calculation, the drawings and the sizing make of them."""

import math
import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ARQSYNTH_HOME", tempfile.mkdtemp())

import ifcopenshell.util.element as ue
import numpy as np
from shapely.geometry import LineString, Polygon

from arqbim import i18n
from arqbim.ifc import catalog, services
from arqbim.ifc.services import elbow, elbow_most, elbow_round, elbow_takes
from arqbim.model import bim, drain_calc, mep_drawings, mep_size
from arqbim.model.document import Document, IfcCommand
from test_mep_water import SIDES, house, run

DRAINS = ("sewage", "waste", "rain")


def at(*p):
    return np.array(p, float)


def pipe(doc, a, b, z, key="tubo_100", system="sewage", **more):
    return bim.add_segment(doc, at(*a), at(*b), catalog.BY_KEY[key], z, storey=doc.active_storey, system=system, **more)


def solid(doc, bend):
    return next(i for r in doc.ifc.by_guid(bend).Representation.Representations for i in r.Items)


def bends(doc, systems=DRAINS):
    """{a bend: how much its body turns, degrees} of these systems."""
    return {e.GlobalId: math.degrees(solid(doc, e.GlobalId).Angle) for e in doc.ifc.file.by_type("IfcPipeFitting")
            if ue.get_predefined_type(e) == "BEND" and doc.ifc.system_of(e.GlobalId) in systems}


def elbows(doc):
    return [e.GlobalId for e in doc.ifc.file.by_type("IfcPipeSegment") if doc.ifc.is_elbow(e.GlobalId)]


def way(doc, guid):
    start, end, _z = doc.ifc.segment_params(guid)
    return (end - start) / np.linalg.norm(end - start)


def faults(doc, systems=DRAINS):
    """What is wrong with how the pipes and bends of these systems meet: an end off the next one, a bend whose body does not
    turn as its pipes do, two pipes at an angle with nothing between them, one that rises."""
    ifc, out = doc.ifc, []
    for e in ifc.file.by_type("IfcPipeFitting") + ifc.file.by_type("IfcPipeSegment"):
        if ifc.system_of(e.GlobalId) not in systems:
            continue
        straight, ways = e.is_a("IfcPipeSegment"), []
        for port in ifc.ports(e.GlobalId):
            other = ifc.connected(port)
            if other is None:
                continue
            if math.dist(ifc._placement_si(port)[:3, 3], ifc._placement_si(other)[:3, 3]) > 1e-5:
                out.append(("apart", e.Name))
            there = ifc.owner_of(other)
            if there.is_a("IfcPipeSegment"):
                ways.append(way(doc, there.GlobalId))
                if straight and abs(float(np.dot(way(doc, e.GlobalId), ways[-1]))) < 0.9999:
                    out.append(("corner", e.Name, there.Name))
        if straight and way(doc, e.GlobalId)[2] > 1e-6:
            out.append(("rises", e.Name))
        if not straight and len(ways) == 2 and len(ifc.ports(e.GlobalId)) == 2 and ue.get_predefined_type(e) == "BEND":
            turn = math.degrees(math.acos(min(1.0, float(np.dot(*ways)))))
            if abs(turn - math.degrees(solid(doc, e.GlobalId).Angle)) > 0.1:
                out.append(("turn", e.Name))
    return out


class Shape(unittest.TestCase):
    """How much room an elbow asks for, and what it gives up when there is less."""

    def test_what_it_takes(self):
        self.assertAlmostEqual(elbow_takes(0.1), 0.15 / math.sqrt(2) + 0.1, places=9)      # (at 90°: the piece across, a radius)
        radius, piece, takes = elbow(0.1, math.pi / 2, 1.0, 1.0)
        self.assertEqual((radius, piece), (0.1, 0.1 * services.STRAIGHT))
        self.assertAlmostEqual(takes, elbow_takes(0.1))

    def test_with_less_room_it_is_smaller(self):
        before = elbow_takes(0.1)
        for room in (0.19, 0.15, 0.12, 0.08):
            radius, piece, takes = elbow(0.1, math.pi / 2, room - 0.03, room)
            self.assertLessEqual(takes, room + 1e-9)
            self.assertLess(takes, before)
            self.assertGreaterEqual(radius, services.TIGHT * 0.1 - 1e-9)        # (never so tight that its inside folds)
            self.assertGreaterEqual(piece, services.LEAST_STRAIGHT)
            before = takes
        self.assertIsNone(elbow(0.1, math.pi / 2, 0.03, 0.06))

    def test_round_an_obstacle(self):
        """The corner of what it goes round is `clear` of the pipe, whose axis cuts the corner of its way."""
        for size in (0.05, 0.1):
            away, takes = elbow_round(size, 0.05), elbow_takes(size)
            cut = LineString([(0.0, takes), (takes, 0.0)])                      # (its way: down one axis, along the other)
            corner = Polygon([(away, away), (2, away), (2, 2), (away, 2)])
            self.assertAlmostEqual(cut.distance(corner) - size / 2, 0.05, places=6)
            self.assertLess(elbow_most(size, size / 2 + 0.05), takes)


class ByHand(unittest.TestCase):

    def setUp(self):
        i18n.set_language("pt")

    def test_a_drain_turns_by_two(self):
        doc = Document()
        a = pipe(doc, (0, 0), (3, 0), 0.5)
        steps = len(doc._undo)
        b = pipe(doc, (3, 0), (3, 3), 0.5, after=a)
        self.assertEqual(len(doc._undo), steps + 1)
        self.assertEqual([round(turn, 6) for turn in bends(doc).values()], [45.0, 45.0])
        (piece,) = elbows(doc)
        np.testing.assert_allclose(way(doc, piece), (math.sqrt(0.5), math.sqrt(0.5), 0.0), atol=1e-9)
        # (from the bend at one end to the one at the other: their radius a diameter, the piece one and a half)
        self.assertAlmostEqual(doc.ifc.describe(piece)["params"]["length"], 0.15, places=6)
        np.testing.assert_allclose(doc.ifc.segment_params(a)[1], (3 - elbow_takes(0.1), 0, 0.5), atol=1e-6)
        np.testing.assert_allclose(doc.ifc.segment_params(b)[0], (3, elbow_takes(0.1), 0.5), atol=1e-6)
        self.assertEqual(faults(doc), [])
        self.assertEqual({doc.ifc.system_of(g) for g in [a, b, piece, *bends(doc)]}, {"sewage"})
        doc.execute(IfcCommand("simples", lambda ifc: ifc.detail_pieces(False) and None, changed=bends(doc)))      # (0.739: without its sockets)
        for g in bends(doc):
            self.assertAlmostEqual(doc.get(g).mesh.volume(), math.pi * 0.05 ** 2 * 0.1 * math.pi / 4, delta=2e-5)       # Pappus
        self.assertEqual(doc.ifc.validate(express_rules=True), [])
        doc.undo()
        doc.undo()
        self.assertEqual((len(bends(doc)), elbows(doc)), (0, []))

    def test_down_a_stack_and_along(self):
        doc = Document()
        a = pipe(doc, (0, 0), (0, 0), 3.0, end_z=-0.6)
        pipe(doc, (0, 0), (4, 0), -0.6, after=a, end_z=-0.68)
        self.assertEqual(len(elbows(doc)), 1)
        self.assertTrue(all(40.0 < turn < 50.0 for turn in bends(doc).values()))
        self.assertEqual(faults(doc), [])

    def test_a_gentle_turn_and_water_as_before(self):
        doc = Document()
        a = pipe(doc, (0, 0), (3, 0), 0.5)
        pipe(doc, (3, 0), (5, 2), 0.5, after=a)                                 # (45°: one bend does it)
        self.assertEqual((len(bends(doc)), elbows(doc)), (1, []))
        for system in ("cold", None):
            doc = Document()
            a = pipe(doc, (0, 0), (3, 0), 0.5, "tubo_25", system)
            pipe(doc, (3, 0), (3, 3), 0.5, "tubo_25", system, after=a)
            self.assertEqual((len(doc.ifc.file.by_type("IfcPipeFitting")), elbows(doc)), (1, []))

    def test_with_no_room_one_bend_and_it_is_told(self):
        doc = Document()
        a = pipe(doc, (0, 0), (3, 0), 0.5)
        pipe(doc, (3, 0), (3, 0.11), 0.5, after=a)
        self.assertEqual((len(bends(doc)), elbows(doc)), (1, []))
        net, = drain_calc.networks(doc)
        self.assertEqual(mep_size._square_bends(doc, net), list(bends(doc)))
        self.assertIn("1 curva(s) de esgoto a 90°", i18n.t("mep.size.note.square_bend", n=1))

    def test_made_longer_the_rest_goes_along(self):
        doc = Document()
        a = pipe(doc, (0, 0), (3, 0), 0.5)
        pipe(doc, (3, 0), (3, 3), 0.5, after=a)
        bim.resize_segment(doc, a, length=4.0)
        self.assertEqual((faults(doc), len(elbows(doc))), ([], 1))

    def test_a_thicker_pipe_has_its_bends_made_again(self):
        doc = Document()
        a = pipe(doc, (0, 0), (3, 0), 0.5, "tubo_50", "waste")
        b = pipe(doc, (3, 0), (3, 3), 0.5, "tubo_50", "waste", after=a)
        bim.set_pipe_types(doc, {g: catalog.BY_KEY["esgoto_125"] for g in (a, b)})
        (piece,) = elbows(doc)
        self.assertEqual({round(1000 * max(doc.ifc._size(doc.ifc.by_guid(g)))) for g in (a, b, piece)}, {125})
        self.assertEqual(faults(doc), [])
        for g in bends(doc):
            centre = solid(doc, g).Axis.Location.Coordinates
            self.assertGreater(math.hypot(*centre[:2]) * doc.ifc.unit_scale, 0.0625)
        self.assertEqual(doc.ifc.validate(express_rules=True), [])


class Branch(unittest.TestCase):
    """A fixture's own drain, to a stack beside it, behind it or away along the wall."""

    def joined(self, kind, stack):
        doc = Document()
        pipe(doc, stack, stack, 3.0, end_z=-1.0)
        g = bim.add_fixture(doc, (0.0, 0.0), kind, 0.0)
        report = [r for r in bim.connect_to_network(doc, [g]) if r[2] in DRAINS]
        self.assertTrue(report and all(r[3] for r in report), kind)
        return doc

    def test_each_fixture(self):
        for kind in ("wc", "basin", "bidet", "kitchen_sink", "shower", "bath"):
            for stack in ((-1.4, -0.2), (0.45, -0.1), (2.0, -0.4)):
                with self.subTest(kind=kind, stack=stack):
                    doc = self.joined(kind, stack)
                    self.assertEqual(faults(doc), [])
                    self.assertTrue(all(turn < 65.0 for turn in bends(doc).values()), bends(doc))

    def test_a_short_branch_leaves_its_tee_its_room(self):
        """A bath whose outlet is 20 cm from its stack: a smaller elbow, and it is joined."""
        doc = self.joined("bath", (-0.8853, 0.4361))
        self.assertEqual(faults(doc), [])

    def test_a_wc_beside_its_stack_keeps_its_fall(self):
        """Along the wall first, then at 45° to it: the longer way falls 2 % too."""
        doc = self.joined("wc", (-0.35, 0.05))
        net, = drain_calc.networks(doc)
        laid = [r["slope"] for r in net["pipes"].values() if r["role"] == "single" and not r["upright"] and not r["tail"]]
        self.assertGreaterEqual(len(laid), 2)
        for slope in laid:
            self.assertAlmostEqual(slope, 0.02, places=5)


class Networks(unittest.TestCase):
    """A house with its networks generated, and pre-sized."""

    @classmethod
    def setUpClass(cls):
        i18n.set_language("pt")
        cls.doc = house()
        cls.made = run(cls.doc, "doc.mep.water.generate", dict(SIDES))
        cls.before = {g: r["status"] for net in drain_calc.networks(cls.doc) for g, r in net["pipes"].items()}
        cls.faults, cls.turns, cls.pieces = faults(cls.doc), bends(cls.doc), elbows(cls.doc)
        run(cls.doc, "doc.mep.size")

    def test_no_bend_of_90(self):
        self.assertGreater(len(self.pieces), 5)
        self.assertGreaterEqual(len(self.turns), 2 * len(self.pieces))
        self.assertTrue(all(turn < 60.0 for turn in self.turns.values()), self.turns)
        self.assertEqual(self.faults, [])
        self.assertFalse([line for line in self.made.data["lines"] if "por ligar" in line])
        for net in mep_size.report(self.doc, "drains").nets:
            self.assertNotIn("square_bend", dict(net.notes))

    def test_the_water_turns_as_before(self):
        self.assertIn(90, [round(turn) for turn in bends(self.doc, ("cold", "hot")).values()])

    def test_the_calculation_takes_them_as_part_of_the_turn(self):
        nets, pieces = drain_calc.networks(self.doc), set(elbows(self.doc))
        self.assertEqual({g for net in nets for g in net["elbows"]}, pieces)
        for net in nets:
            self.assertFalse(pieces & set(net["pipes"]))
            for g, below in net["elbows"].items():
                self.assertAlmostEqual(net["wide"][g], net["pipes"][below]["outer"])      # (as wide as what it goes on to)
        self.assertEqual(set(self.before.values()) - {"thin", "narrows", "full"}, {""})   # (no fall wrong for them)

    def test_sized_they_still_meet(self):
        self.assertEqual(faults(self.doc), [])
        self.assertEqual({r["status"] for net in drain_calc.networks(self.doc) for r in net["pipes"].values()}, {""})
        self.assertEqual(bim.drain_sizes(self.doc), {})

    def test_nothing_is_written_beside_them(self):
        read = mep_drawings.read(self.doc)
        for g in elbows(self.doc):
            self.assertTrue(read.pipes[g].elbow)
            self.assertEqual((read.pipes[g].size, read.pipes[g].upright), ("", False))
        self.assertFalse(set(self.doc.ifc.slopes(list(read.pipes))) & set(elbows(self.doc)))

    def test_only_their_ends_are_drawn(self):
        """A bend is smooth: its two rims, no line across it."""
        for g in bends(self.doc):
            mesh = self.doc.get(g).mesh
            ways = [np.asarray(self.doc.ifc._placement_si(p)[:3, 2]) for p in self.doc.ifc.ports(g)]
            for a, b in mesh.visible_edges():
                along = mesh.verts[b] - mesh.verts[a]
                along = along / np.linalg.norm(along)
                self.assertLess(min(abs(float(np.dot(along, w))) for w in ways), 1e-3)

    def test_in_the_file_as_ifc(self):
        self.assertEqual(self.doc.ifc.validate(express_rules=True), [])

    def test_generated_again_the_same(self):
        run(self.doc, "doc.mep.water.generate", dict(SIDES))
        self.assertEqual((faults(self.doc), len(elbows(self.doc))), ([], len(self.pieces)))


if __name__ == "__main__":
    unittest.main()
