"""(0.750) Pipes moved by hand in the project: nothing comes apart, what is not a pipe stays where it is, a drain keeps its fall and turns by
two bends of 45°, and a move that cannot be made says why and changes nothing."""

import math
import unittest
from unittest import mock

import ifcopenshell.util.element as ue
import numpy as np

from arqbim import i18n
from arqbim.core.mep import pieces
from arqbim.core.transform import translation
from arqbim.ifc import catalog
from arqbim.ifc.edit import EditRefused
from arqbim.model import bim, commands, fixture_follow
from arqbim.model import mep_water as mw
from arqbim.model import relations
from arqbim.model.document import Document, IfcCommand

try:
    from .test_mep_crossings import SIDES, house
except ImportError:
    from test_mep_crossings import SIDES, house

ROOM = [[(4.4, "wc"), (5.4, "basin"), (7.4, "kitchen_sink"), (8.2, "water_heater")]]


def pipe(doc, a, b, z, key="tubo_25", system="cold", after=None, end_z=None, tee=None):
    return bim.add_segment(doc, np.array(a, float), np.array(b, float), catalog.BY_KEY[key], z, storey=doc.active_storey, after=after, end_z=end_z,
                           tee=tee, system=system)


def move(doc, guids, by):
    return bim.transform_objects(doc, [guids] if isinstance(guids, str) else guids, translation(np.array(by, float)), "Mover")


def alone(doc, guids, by):
    """(0.752) The fixture moved and its pipes left where they were, as when they cannot follow it."""
    with mock.patch.object(fixture_follow, "follow", return_value=None):
        return move(doc, guids, by)


def line(doc, g):
    return np.array(doc.ifc.segment_params(g)[:2])


def shape(doc):
    ifc = doc.ifc
    out = {e.GlobalId: line(doc, e.GlobalId) for e in ifc.file.by_type("IfcPipeSegment")}
    for cls in ("IfcPipeFitting", "IfcSanitaryTerminal", "IfcElectricAppliance"):
        out.update((e.GlobalId, ifc._placement_si(e)) for e in ifc.file.by_type(cls))
    return out


class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        i18n.set_language("pt")

    def whole(self, doc, valid=True):
        """Every joint has its two ends in one place, each going on from the other's axis; every piece is in a system."""
        ifc = doc.ifc
        for cls in ("IfcFlowSegment", "IfcFlowFitting"):
            for e in ifc.file.by_type(cls):
                for port in ifc.ports(e.GlobalId):
                    other = ifc.connected(port)
                    if other is None:
                        continue
                    a, b = ifc._placement_si(port), ifc._placement_si(other)
                    self.assertLess(float(np.linalg.norm(a[:3, 3] - b[:3, 3])), 1e-4, e.Name)
                    if ifc.kind_of(ifc.owner_of(other).GlobalId) in ("pipe", "duct", "fitting"):
                        self.assertGreater(abs(float(np.dot(a[:3, 2], b[:3, 2]))), 1 - 1e-6, e.Name)
        if valid:
            self.assertEqual(ifc.validate(express_rules=True), [])

    def same(self, before, after):
        self.assertEqual(set(before), set(after))
        for g, was in before.items():
            np.testing.assert_allclose(after[g], was, atol=1e-9)


class Drawn(Checks):
    """Pipes drawn by hand: along x at 2,40 m, a riser down, and one along y at 0,50 m."""

    def setUp(self):
        self.doc = doc = Document()
        self.a = pipe(doc, (0, -2), (0, 0), 2.4)
        self.b = pipe(doc, (0, 0), (4, 0), 2.4, after=self.a)
        self.c = pipe(doc, (4, 0), (4, 0), 2.4, after=self.b, end_z=0.5)
        self.d = pipe(doc, (4, 0), (4, 3), 0.5, after=self.c)

    def test_sideways(self):
        doc = self.doc
        before = shape(doc)
        self.assertEqual(move(doc, self.b, (0, 0.3, 0)), [self.b])
        np.testing.assert_allclose(line(doc, self.b)[:, 1], 0.3, atol=1e-9)
        np.testing.assert_allclose(line(doc, self.a)[0], before[self.a][0], atol=1e-9)
        np.testing.assert_allclose(line(doc, self.a)[1], before[self.a][1] + (0, 0.3, 0), atol=1e-9)
        np.testing.assert_allclose(line(doc, self.d)[1], before[self.d][1], atol=1e-9)
        self.whole(doc)
        doc.undo()
        self.same(before, shape(doc))
        doc.redo()
        self.whole(doc)

    def test_its_height_in_the_properties(self):
        doc = self.doc
        bim.resize_segment(doc, self.b, z=2.7)
        self.assertEqual(np.round(line(doc, self.a)[:, 2], 6).tolist(), [2.7, 2.7])
        self.assertAlmostEqual(float(line(doc, self.c)[0][2]), 2.675)
        np.testing.assert_allclose(line(doc, self.d)[:, 2], 0.5, atol=1e-9)
        self.whole(doc)
        with self.assertRaises(EditRefused) as told:
            bim.resize_segment(doc, self.b, z=0.48)
        self.assertIn("só tem comprimento para andar 2,", i18n.refusal(told.exception))
        self.whole(doc)
        bim.resize_segment(doc, self.b, z=0.3)                  # (under the one down there: the riser goes the other way)
        self.assertEqual(np.round(line(doc, self.d)[:, 2], 6).tolist(), [0.5, 0.5])
        self.whole(doc)

    def test_its_length_in_the_properties(self):
        doc = self.doc
        bim.resize_segment(doc, self.b, length=2.95)            # (a metre less)
        np.testing.assert_allclose(line(doc, self.c)[:, 0], 3.0, atol=1e-9)
        np.testing.assert_allclose(line(doc, self.d)[:, 0], 3.0, atol=1e-9)
        self.whole(doc)
        with self.assertRaises(EditRefused):
            bim.resize_segment(doc, self.b, length=0.05)

    def test_a_bend_moved(self):
        doc = self.doc
        bend, = [g for g in doc.ifc.fittings_of([self.a]) if g in doc.ifc.fittings_of([self.b])]
        move(doc, bend, (0.2, 0.3, 0))
        np.testing.assert_allclose(line(doc, self.a)[:, 0], 0.2, atol=1e-9)
        np.testing.assert_allclose(line(doc, self.b)[:, 1], 0.3, atol=1e-9)
        self.whole(doc)

    def test_all_of_it_moved_is_only_moved(self):
        doc = self.doc
        before = shape(doc)
        move(doc, list(before), (1.0, 2.0, 0.5))
        for g, now in shape(doc).items():
            moved = before[g].copy()
            if moved.shape == (4, 4):
                moved[:3, 3] += (1.0, 2.0, 0.5)
            else:
                moved = moved + (1.0, 2.0, 0.5)
            np.testing.assert_allclose(now, moved, atol=1e-9)
        self.whole(doc)

    def test_a_tee_goes_with_its_branch(self):
        doc = self.doc
        e = pipe(doc, (2, 0), (2, 2), 2.4, tee=self.b)
        self.assertEqual(sum(ue.get_predefined_type(f) == "JUNCTION" for f in doc.ifc.file.by_type("IfcPipeFitting")), 1)
        move(doc, e, (0.5, 0, 0))
        np.testing.assert_allclose(line(doc, e)[:, 0], 2.5, atol=1e-9)
        np.testing.assert_allclose(line(doc, self.c)[:, 0], 4.0, atol=1e-9)
        self.whole(doc)

    def test_a_step_between_two_goes_the_other_way_round(self):
        doc = Document()
        a = pipe(doc, (0, 0), (2, 0), 2.4)
        step = pipe(doc, (2, 0), (2, 0.2), 2.4, after=a)
        b = pipe(doc, (2, 0.2), (4, 0.2), 2.4, after=step)
        move(doc, a, (0, 0.5, 0))
        self.assertGreater(float(np.subtract(*line(doc, step))[1]), 0.1)
        np.testing.assert_allclose(line(doc, b)[1], (4, 0.2, 2.4), atol=1e-6)
        np.testing.assert_allclose(line(doc, a)[0], (0, 0.5, 2.4), atol=1e-6)
        self.assertEqual((doc.ifc.count("IfcPipeSegment"), doc.ifc.count("IfcPipeFitting")), (3, 2))
        self.assertEqual({doc.ifc.system_of(e.GlobalId) for e in doc.ifc.file.by_type("IfcPipeFitting")}, {"cold"})
        self.whole(doc)
        with self.assertRaises(EditRefused) as told:
            move(doc, a, (0, -0.3, 0))                          # (there it would have no length)
        self.assertIn("ou então 0,35 m ou mais, para passar para o outro lado", i18n.refusal(told.exception))
        doc.undo()
        self.whole(doc)

    def test_a_level_drain_drawn_by_hand_goes_on_growing(self):
        """(The 30 cm are for the short piece at a fixture, not for a drain drawn level.)"""
        doc = Document()
        a = pipe(doc, (0, 0), (3, 0), 0.5, "tubo_50", "waste")
        b = pipe(doc, (3, 0), (3, 3), 0.5, "tubo_50", "waste", after=a)
        bim.resize_segment(doc, a, length=4.0)
        self.assertAlmostEqual(float(np.linalg.norm(np.subtract(*line(doc, a)))), 4.0, places=6)
        long = float(np.linalg.norm(np.subtract(*line(doc, b))))
        move(doc, a, (0, -0.4, 0))
        self.assertAlmostEqual(float(np.linalg.norm(np.subtract(*line(doc, b)))), long + 0.4, places=4)
        self.whole(doc)

    def test_what_hangs_on_a_pipe_says_what_goes_with_it(self):
        """«O que depende disto»: the bend and the pipe after it change by themselves, the one farther on is not promised."""
        doc = Document()
        a = pipe(doc, (0, 0), (2, 0), 0.5)
        b = pipe(doc, (2, 0), (2, 2), 0.5, after=a)
        c = pipe(doc, (2, 2), (4, 2), 0.5, after=b)
        told = relations.of(doc).reach(a)
        self.assertEqual({(doc.ifc.by_guid(g).is_a(), step.link.how, step.link.reshaped) for g, step in told.items()},
                         {("IfcPipeFitting", "follows", False), ("IfcPipeSegment", "follows", True)})
        self.assertIn(b, told)
        self.assertNotIn(c, told)

    def test_a_circuit_s_conduit_goes_round_and_stays_in_the_circuit(self):
        doc = Document()
        bim.add_wall(doc, np.array((0.0, 0.0, 0.0)), np.array((6.0, 0.0, 0.0)), catalog.BY_KEY["parede_alv_20"])
        bim.add_point(doc, (5.5, 0.1), "board", 0.0)
        circuit = bim.add_circuit(doc, [bim.add_point(doc, (float(x), 0.1), "outlet", 0.0) for x in (1, 3)])
        bim.route_circuits(doc)
        ifc = doc.ifc
        upright = next(g for g in ifc.circuit_conduits(circuit) if np.allclose(line(doc, g)[:, 0], 5.5, atol=1e-6))
        count = len(ifc.circuit_conduits(circuit))
        move(doc, upright, (0.2, 0, 0))
        self.assertEqual(len(ifc.circuit_conduits(circuit)), count + 2)       # (what stays at the board, and the piece across)
        self.assertEqual(ifc.count("IfcCableCarrierSegment"), count + 2)
        self.whole(doc)

    def test_a_duct_goes_up_and_its_diffuser_stays(self):
        doc = Document()
        diffuser = bim.add_air_terminal(doc, np.array((3.0, 0.0)), "diffuser_60")
        at = doc.ifc.terminal_params(diffuser)["port"]
        a = bim.add_segment(doc, np.array((0.0, 0.0)), np.array((3.0, 0.0)), catalog.BY_KEY["conduta_30x20"], float(at[2]) + 0.6, storey=doc.active_storey)
        b = bim.add_segment(doc, np.array((3.0, 0.0)), np.array((3.0, 0.0)), catalog.BY_KEY["conduta_30x20"], float(at[2]) + 0.6, storey=doc.active_storey,
                            after=a, end_z=float(at[2]), to_port=diffuser)
        self.assertEqual(doc.ifc.connections(b)[1], doc.ifc.by_guid(diffuser).Name)
        bim.resize_segment(doc, a, z=float(at[2]) + 0.9)
        np.testing.assert_allclose(doc.ifc.terminal_params(diffuser)["port"], at, atol=1e-9)
        np.testing.assert_allclose(line(doc, b)[1], at, atol=1e-6)
        self.whole(doc)


class Generated(Checks):
    """In the networks AutoMEP made: a wall with a WC, a basin, a sink and a water heater."""

    def setUp(self):
        self.doc = house(ROOM)
        self.assertTrue(commands.run(self.doc, "doc.mep.water.generate", SIDES).ok)

    def pipes(self, system, upright):
        doc = self.doc
        found = [g for g in (e.GlobalId for e in doc.ifc.file.by_type("IfcPipeSegment")) if doc.ifc.system_of(g) == system]
        steep = lambda g: abs(float(np.subtract(*line(doc, g))[2])) > 0.9 * float(np.linalg.norm(np.subtract(*line(doc, g))))     # noqa: E731
        return sorted((g for g in found if steep(g) == upright), key=lambda g: -float(np.linalg.norm(np.subtract(*line(doc, g)))))

    def told(self):
        doc = self.doc
        return ([f["text"] for f in commands.run(doc, "doc.mep.connectivity", {}).data["findings"]],
                commands.run(doc, "doc.mep.clashes", {}).data["crossings"])

    def fixtures(self):
        ifc = self.doc.ifc
        return {e.Name: ifc._placement_si(e) for cls in ("IfcSanitaryTerminal", "IfcElectricAppliance") for e in ifc.file.by_type(cls)}

    def test_higher_only_its_network_goes(self):
        """(What the owner was told of: the WC went up 25 cm, and the drains and the other water with it.)"""
        doc, g = self.doc, self.pipes("cold", False)[0]
        before, fixtures = shape(doc), self.fixtures()
        bim.resize_segment(doc, g, z=float(line(doc, g)[0][2]) + 0.25)
        after = shape(doc)
        self.assertEqual({doc.ifc.system_of(k) for k in before if not np.allclose(before[k], after[k], atol=1e-6)}, {"cold"})
        for name, was in fixtures.items():
            np.testing.assert_allclose(self.fixtures()[name], was, atol=1e-9)
        self.assertEqual(self.told(), ([], []))
        self.whole(doc)

    def test_sideways_and_generated_again_it_stays_as_it_was_put(self):
        doc, g = self.doc, self.pipes("cold", False)[0]
        move(doc, g, (0, 0.1, 0))
        self.assertEqual(self.told()[0], [])
        self.whole(doc, valid=False)
        self.assertEqual(sorted({s for _m, s in mw.made(doc)}), ["by_hand", "free"])
        put = {k: v for k, v in shape(doc).items() if doc.ifc.system_of(k) == "cold"}
        self.assertTrue(commands.run(doc, "doc.mep.water.generate", SIDES).ok)
        self.same(put, {k: v for k, v in shape(doc).items() if doc.ifc.system_of(k) == "cold"})
        self.assertEqual(self.told()[0], [])

    def test_a_riser_beside_a_fixture_goes_round(self):
        doc, ifc = self.doc, self.doc.ifc
        g = next(g for g in self.pipes("cold", True) if abs(float(line(doc, g)[0][0]) - 5.3) < 0.02)
        pipes, bends = ifc.count("IfcPipeSegment"), ifc.count("IfcPipeFitting")
        fixtures = self.fixtures()
        move(doc, g, (-0.1, 0, 0))
        np.testing.assert_allclose(line(doc, g)[:, 0], 5.2, atol=1e-6)
        self.assertEqual((ifc.count("IfcPipeSegment"), ifc.count("IfcPipeFitting")), (pipes + 1, bends + 1))
        self.assertEqual({ifc.system_of(e.GlobalId) for e in ifc.file.by_type("IfcPipeSegment")} - {"cold", "hot", "sewage", "waste"}, set())
        for name, was in fixtures.items():
            np.testing.assert_allclose(self.fixtures()[name], was, atol=1e-9)
        self.assertEqual(self.told()[0], [])
        self.whole(doc)

    def test_no_room_to_go_round_is_said_and_nothing_changes(self):
        doc = self.doc
        g = next(g for g in self.pipes("cold", True) if abs(float(line(doc, g)[0][0]) - 5.3) < 0.02)
        before = shape(doc)
        with self.assertRaises(EditRefused) as told:
            move(doc, g, (0.02, 0, 0))
        text = i18n.refusal(told.exception)
        self.assertIn("«Lavatório 2», que fica no sítio; para dar a volta tem de andar pelo menos 0,05 m", text)
        self.same(before, shape(doc))

    def test_with_the_fixture_it_all_goes(self):
        doc, ifc = self.doc, self.doc.ifc
        basin = next(e.GlobalId for e in ifc.file.by_type("IfcSanitaryTerminal") if e.Name.startswith("Lavat"))
        own = [ifc.owner_of(ifc.connected(p)).GlobalId for p in ifc.ports(basin) if ifc.connected(p) is not None and ifc.port_system(p) in ("cold", "hot")]
        count = ifc.count("IfcPipeSegment")
        move(doc, [basin, *own], (0.1, 0, 0))
        for g in own:
            port = next(p for p in ifc.ports(basin) if ifc.connected(p) is not None and ifc.owner_of(ifc.connected(p)).GlobalId == g)
            self.assertLess(float(np.linalg.norm(ifc._placement_si(port)[:3, 3] - ifc._placement_si(ifc.connected(port))[:3, 3])), 1e-6)
        self.assertEqual(ifc.count("IfcPipeSegment"), count + 0)

    def test_the_stack_moved_its_branches_swing(self):
        doc, ifc = self.doc, self.doc.ifc
        stack = self.pipes("sewage", True)[0]
        fixtures = self.fixtures()
        slopes = lambda: {g: abs(float((v[1] - v[0])[2])) / float(np.linalg.norm((v[1] - v[0])[:2])) for g, v in shape(doc).items()     # noqa: E731
                          if v.shape == (2, 3) and ifc.is_drain(g) and not ifc.is_elbow(g) and float(np.linalg.norm((v[1] - v[0])[:2])) > 0.05}
        was = slopes()
        move(doc, stack, (0.12, 0, 0))
        now = slopes()
        self.assertGreater(len(was), 2)
        for g in set(was) & set(now):
            self.assertAlmostEqual(was[g], now[g], places=3)
        bends = 0
        for e in ifc.file.by_type("IfcPipeFitting"):            # (never a drain's bend of 90°)
            if ifc.is_drain(e.GlobalId) and ue.get_predefined_type(e) == "BEND":
                bends += 1
                body = next(i for r in e.Representation.Representations for i in r.Items if i.is_a("IfcRevolvedAreaSolid"))
                self.assertLess(math.degrees(body.Angle), 60.0)
        self.assertGreater(bends, 4)
        for name, there in fixtures.items():
            np.testing.assert_allclose(self.fixtures()[name], there, atol=1e-9)
        self.assertEqual(self.told()[0], [])
        self.whole(doc)

    def test_the_stack_moved_with_a_drain_another_comes_into(self):
        """A bidet's drain comes into the shower's under the floor: they swing as one."""
        self.doc = doc = house([[(4.4, "wc"), (5.45, "basin"), (6.89, "bidet"), (8.4, "shower")]])
        self.assertTrue(commands.run(doc, "doc.mep.water.generate", SIDES).ok)
        fixtures, tees = self.fixtures(), sum(ue.get_predefined_type(f) == "JUNCTION" for f in doc.ifc.file.by_type("IfcPipeFitting"))
        said = self.told()[0]                                   # (the house has no water heater)
        move(doc, self.pipes("sewage", True)[0], (0, 0.1, 0))
        self.assertEqual(sum(ue.get_predefined_type(f) == "JUNCTION" for f in doc.ifc.file.by_type("IfcPipeFitting")), tees)
        for name, was in fixtures.items():
            np.testing.assert_allclose(self.fixtures()[name], was, atol=1e-9)
        self.assertEqual(self.told()[0], said)
        self.whole(doc)

    def test_a_valve_stays_at_its_height(self):
        doc, ifc = self.doc, self.doc.ifc
        g = next(g for g in self.pipes("cold", True) if abs(float(line(doc, g)[0][0]) - 5.3) < 0.02)
        made = doc.execute(IfcCommand("x", lambda ifc: ifc.add_pipe_piece(pieces.SHUTOFF, g, 1.0, "Válvula 1").GlobalId)).result
        at = ifc.piece_params(made)["at"]
        move(doc, g, (0.1, 0, 0))
        now = ifc.piece_params(made)
        self.assertEqual(now["pipe"], g)
        np.testing.assert_allclose(now["at"], at + (0.1, 0, 0), atol=1e-6)
        level = self.pipes("cold", False)[0]
        bim.resize_segment(doc, level, z=float(line(doc, level)[0][2]) + 0.2)
        np.testing.assert_allclose(ifc.piece_params(made)["at"], at + (0.1, 0, 0), atol=1e-6)

    def test_a_branch_that_only_followed_is_still_the_program_s(self):
        """The stack moved by hand and its drains behind it; then the WC moved: «Atualizar instalações» makes its branches again, to the stack
        where it was put. A branch the architect moved himself stays, and is told."""
        doc, ifc = self.doc, self.doc.ifc
        stack = self.pipes("sewage", True)[0]
        move(doc, stack, (0.1, 0, 0))
        put = line(doc, stack)
        self.assertIn("by_hand", {s for _m, s in mw.made(doc)})
        wc = next(e.GlobalId for e in ifc.file.by_type("IfcSanitaryTerminal") if e.Name.startswith("Sanita"))
        alone(doc, wc, (-0.1, 0, 0))
        done = commands.run(doc, "doc.mep.update", {})
        self.assertEqual(({m["system"]: m["how"] for m in done.data["moved"]}["sewage"], done.data["failed"]), ("branch", []))
        self.assertEqual(self.told()[0], [])
        np.testing.assert_allclose(line(doc, stack)[:, :2], put[:, :2], atol=1e-6)
        basin = next(e.GlobalId for e in ifc.file.by_type("IfcSanitaryTerminal") if e.Name.startswith("Lavat"))
        riser = next(g for g in self.pipes("cold", True) if abs(float(line(doc, g)[0][0]) - 5.3) < 0.02)
        move(doc, riser, (-0.1, 0, 0))
        alone(doc, basin, (0.1, 0, 0))
        done = commands.run(doc, "doc.mep.update", {})
        self.assertEqual({m["system"]: m["how"] for m in done.data["moved"]}["cold"], "mine")
        np.testing.assert_allclose(line(doc, riser)[:, 0], 5.2, atol=1e-6)


if __name__ == "__main__":
    unittest.main()