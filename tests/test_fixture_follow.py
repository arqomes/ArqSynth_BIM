"""(0.752) A fixture moved, and its pipes with it (arqbim/model/fixture_follow.py, docs/ARQSYNTH_AUTOMEP.md §7-V): joined still, through nothing,
up to date, in one undo step; what cannot follow stays and is told why; the architect's own and what is locked is never made again."""

import math
import os
import sys
import tempfile
import unittest
from dataclasses import replace
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ARQSYNTH_HOME", tempfile.mkdtemp())
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim import i18n  # noqa: E402
from arqbim.core import branch_clear as bc, clash as cl  # noqa: E402
from arqbim.core.coordination import relations as rl  # noqa: E402
from arqbim.core.transform import translation  # noqa: E402
from arqbim.ifc import branches as br, sanitary  # noqa: E402
from arqbim.model import bim, clashes, commands, fixture_follow as ff, impact, mep, mep_update as mu, mep_water as mw  # noqa: E402
from arqbim.model import relations as rs  # noqa: E402
from arqbim.model.document import Document, IfcCommand  # noqa: E402
from test_mep_crossings import SIDES, house  # noqa: E402

ROW = [[(4.4, "wc"), (5.4, "basin"), (7.4, "kitchen_sink"), (8.2, "water_heater")]]
IDLE = ": está tudo em dia, nada mudou."


def turned(angle, about, shift=(0.0, 0.0, 0.0)):
    m, a = np.eye(4), math.radians(angle)
    m[:2, :2] = (math.cos(a), -math.sin(a)), (math.sin(a), math.cos(a))
    m[:3, 3] = np.asarray(about, float) - m[:3, :3] @ np.asarray(about, float) + shift
    return m


class Base(unittest.TestCase):
    rows = ROW

    @classmethod
    def setUpClass(cls):
        i18n.set_language("pt")
        cls.doc = house(cls.rows)
        assert commands.run(cls.doc, "doc.mep.water.generate", SIDES).ok
        cls.mark = cls.doc.undo_mark()
        cls.falls = cls.slopes()

    def setUp(self):
        i18n.set_language("pt")
        self.ifc = self.doc.ifc
        self.was = self.shape()

    def tearDown(self):
        i18n.set_language("pt")
        while self.doc.undo_mark() > self.mark:
            self.doc.undo()
        now = self.shape()                              # (undone, all is as it was: also what each pipe is joined to)
        self.assertEqual(set(now), set(self.was))
        for g, (ends, joined) in self.was.items():
            np.testing.assert_allclose(now[g][0], ends, atol=1e-9)
            self.assertEqual(now[g][1], joined)

    def shape(self):
        joined = lambda g: sorted(clashes._neighbours(self.doc, g))        # noqa: E731
        return {e.GlobalId: (np.array(self.ifc.segment_params(e.GlobalId)[:2]), joined(e.GlobalId)) for e in self.ifc.file.by_type("IfcPipeSegment")}

    @classmethod
    def slopes(cls):
        """How much each drain that is not upright falls, metre by metre."""
        out, ifc = {}, cls.doc.ifc
        for e in ifc.file.by_type("IfcPipeSegment"):
            a, b = (np.array(v) for v in ifc.segment_params(e.GlobalId)[:2])
            if ifc.is_drain(e.GlobalId) and not ifc.is_elbow(e.GlobalId) and float(np.linalg.norm((a - b)[:2])) > 0.02:
                out[e.GlobalId] = abs(float(a[2] - b[2])) / float(np.linalg.norm((a - b)[:2]))
        return out

    def named(self, name):
        return next(e.GlobalId for c in ("IfcSanitaryTerminal", "IfcElectricAppliance") for e in self.ifc.file.by_type(c) if e.Name.startswith(name))

    def move(self, ids, matrix):
        ids, before = [ids] if isinstance(ids, str) else ids, self.doc.undo_mark()
        bim.transform_objects(self.doc, ids, matrix if np.ndim(matrix) == 2 else translation(matrix), "Mover")
        self.assertEqual(self.doc.undo_mark(), before + 1)          # (one step, whatever it took)
        return self.doc.fixtures_followed

    def of(self, guid, *systems):
        """The pipes of a fixture's branches, from it to the first tee."""
        found = [mu.chain(self.ifc, p) for p in self.ifc.ports(guid) if self.ifc.connected(p) is not None and self.ifc.port_system(p) in (systems or mw.SYSTEMS)]
        return {g for f in found for g in f[0] if self.ifc.by_guid(g).is_a("IfcPipeSegment")}

    def data(self, name, **params):
        done = commands.run(self.doc, name, params)
        self.assertTrue(done.ok, done.message)
        return done.data

    def whole(self, crossings=0):
        self.assertEqual([f["text"] for f in self.data("doc.mep.connectivity")["findings"]], [])
        self.assertEqual(len(self.data("doc.mep.clashes")["crossings"]), crossings)
        least = min(self.falls.values())
        for g, fall in self.slopes().items():           # (every drain falls as much as they did)
            self.assertGreater(fall, min(least, 0.01) - 1e-4, self.ifc.by_guid(g).Name)


class Follows(Base):

    def test_a_basin_along_its_wall(self):
        basin, others = self.named("Lavat"), {n: self.ifc._placement_si(self.ifc.by_guid(self.named(n))) for n in ("Sanita", "Lava-lo", "Termo")}
        water = self.of(basin, "cold", "hot")
        got = self.move(basin, (0.1, 0, 0))
        self.assertEqual((got.done, got.behind, got.crossed, ff.away(self.ifc, basin)), ([basin], {}, {}, []))
        self.assertEqual(self.of(basin, "cold", "hot"), water)      # (the same pipes, elsewhere)
        for name, m in others.items():
            np.testing.assert_allclose(self.ifc._placement_si(self.ifc.by_guid(self.named(name))), m, atol=1e-9)
        self.whole()
        self.assertEqual(self.data("doc.mep.update")["words"], IDLE)
        self.assertNotIn("by_hand", [state for _m, state in mw.made(self.doc)])

    def test_each_of_them_each_way(self):
        for name in ("Sanita", "Lavat", "Lava-lo", "Termo"):
            for d in ((0.2, 0, 0), (-0.05, 0, 0), (0, 0.05, 0), (0, 0, 0.1)):
                with self.subTest(name=name, d=d):
                    g = self.named(name)
                    got = self.move(g, d)
                    try:
                        self.assertEqual((got.done, got.behind, got.crossed, ff.away(self.ifc, g)), ([g], {}, {}, []))
                        self.whole()
                        self.assertTrue(mw.plan(self.doc).idle)
                    finally:
                        self.doc.undo()

    def test_turned_its_branches_are_made_again(self):
        basin = self.named("Lavat")
        at = self.ifc._placement_si(self.ifc.by_guid(basin))[:3, 3]
        got = self.move(basin, turned(180, at, (0, 0.3, 0)))
        self.assertEqual((got.done, got.behind, ff.away(self.ifc, basin)), ([basin], {}, []))
        self.assertAlmostEqual(abs(self.ifc.fixture_params(basin)["angle"]), 180.0, places=4)
        self.assertEqual([f["text"] for f in self.data("doc.mep.connectivity")["findings"]], [])

    def test_moved_and_moved_and_back(self):
        basin = self.named("Lavat")
        first = mw.where(self.ifc, basin)
        for d in ((0.1, 0, 0), (0.1, 0.05, 0), (-0.05, 0, 0)):
            self.assertEqual(self.move(basin, d).done, [basin])
            self.assertEqual(mw._mark(self.ifc, basin)["from"], first)      # (where it was when they were laid)
            self.assertTrue(mw.plan(self.doc).idle)
        self.move(basin, (-0.15, -0.05, 0))
        self.whole()
        self.assertEqual(self.data("doc.mep.update")["words"], IDLE)

    def test_two_at_once(self):
        both = [self.named("Sanita"), self.named("Lavat")]
        got = self.move(both, (0.15, 0, 0))
        self.assertEqual((sorted(got.done), got.behind, got.crossed), (sorted(both), {}, {}))
        self.whole()
        self.assertEqual(self.data("doc.mep.update")["words"], IDLE)

    def test_saved_and_opened_it_goes_on(self):
        basin = self.named("Lavat")
        self.move(basin, (0.1, 0, 0))
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "casa.ifc")
            self.doc.save(path)
            again = Document()
            again.open(path)
            self.assertTrue(mw.plan(again).idle)
            bim.transform_objects(again, [basin], translation((-0.2, 0, 0)), "Mover")
            self.assertEqual((again.fixtures_followed.done, ff.away(again.ifc, basin), mw.plan(again).idle), ([basin], [], True))

    def test_its_own_diameters_stay(self):
        wc = self.named("Sanita")
        size = lambda: {(self.ifc.system_of(g), round(2000 * mep.graph(self.doc).nodes[g].radius)) for g in self.of(wc)}        # noqa: E731
        was = size()
        self.move(wc, (0.3, 0, 0))
        self.assertEqual(size(), was)


class Stays(Base):
    """What does not follow, or goes through something, and what is said."""

    def test_a_locked_network(self):
        self.data("doc.mep.water.lock", elements=sorted(self.was), locked=True)
        basin, before = self.named("Lavat"), self.shape()
        got = self.move(basin, (0.1, 0, 0))
        self.assertEqual((got.done, got.behind), ([], {basin: "a rede está trancada"}))
        for g, (ends, _joined) in before.items():
            np.testing.assert_allclose(self.shape()[g][0], ends, atol=1e-9)
        self.assertAlmostEqual(float(self.ifc._placement_si(self.ifc.by_guid(basin))[0, 3]), 5.5, places=6)       # (it goes where it is put)
        note = impact.impact(self.doc, impact.Change(impact.MOVE, (basin,), (0.1, 0.0, 0.0))).notes
        self.assertIn("a rede está trancada", " ".join(note))

    def test_the_architects_branch_is_never_made_again(self):
        basin = self.named("Lavat")
        own = self.of(basin)
        self.doc.execute(IfcCommand("x", lambda ifc: [ifc._set_params(ifc.by_guid(g), {mw.STAMP: ""}) for g in own], touched=sorted(own)))
        got = self.move(basin, (0.1, 0, 0))
        self.assertTrue(all(self.ifc.by_guid(g) is not None for g in own))
        self.assertTrue(all(mw.stamp_of(self.ifc, self.ifc.by_guid(g)) is None for g in own))       # (and it is still his)
        self.assertEqual(sorted({p.name for p in ff.away(self.ifc, basin)}) == [], basin in got.done)
        self.doc.undo()
        got = self.move(basin, turned(180, self.ifc._placement_si(self.ifc.by_guid(basin))[:3, 3], (0, 1.2, 0)))
        self.assertIn("rodar", got.behind[basin])
        self.assertEqual(self.of(basin), own)

    def test_many_at_once_wait(self):
        both = [self.named("Sanita"), self.named("Lavat")]
        with mock.patch.object(ff, "MANY", 1):
            got = self.move(both, (0.1, 0, 0))
        self.assertEqual((got.done, set(got.behind)), ([], set(both)))
        self.assertIn("muitas", got.behind[both[0]])
        self.assertEqual(set(mu.left_behind(self.doc, set(both))), set(both))
        self.data("doc.mep.update")
        self.whole()

    def test_through_something_it_is_joined_and_told(self):
        """A pipe of the architect's right where the water has to come: there is no other way."""
        basin = self.named("Lavat")
        spec = mw.catalog.BY_KEY["tubo_50"]
        storey = self.doc.storeys()[0][0]
        cold = next(p for p in self.ifc.ports(basin) if self.ifc.port_system(p) == "cold")
        at = self.ifc._placement_si(cold)[:3, 3] - (0.45, 0, 0)
        self.doc.execute(IfcCommand("x", lambda ifc: ifc.set_system([ifc._piece(spec, at - (0.12, 0, 0), at + (0.12, 0, 0), "pt", storey)], "rain", "pt")))
        self.assertEqual(self.data("doc.mep.clashes")["crossings"], [])
        got = self.move(basin, (-0.45, 0, 0))
        self.assertEqual((got.done, ff.away(self.ifc, basin)), ([basin], []))
        self.assertIn("Tubo", got.crossed[basin])
        self.assertGreater(len(self.data("doc.mep.clashes")["crossings"]), 0)
        self.assertFalse(mw.plan(self.doc).idle)                    # («Atualizar instalações» is there to find them another way)

    def test_water_across_the_room_at_the_height_of_the_taps_is_told(self):
        """The basin 20 cm away from its wall, under its own upright pipe: its hot water comes the short way, joined, and that is not left unsaid."""
        basin = self.named("Lavat")
        got = self.move(basin, (0, 0.2, 0))
        self.assertEqual((got.done, ff.away(self.ifc, basin)), ([basin], []))
        self.assertIn("à altura das torneiras", got.crossed[basin])
        self.assertFalse(mw.plan(self.doc).idle)
        self.data("doc.mep.update")
        self.whole()
        self.assertIn("nada mudou", self.data("doc.mep.update")["words"])

    def test_what_it_went_through_already_is_not_told(self):
        basin = self.named("Lavat")
        cold = max(self.of(basin, "cold"), key=lambda g: np.ptp(self.was[g][0], axis=0).max())
        middle = self.was[cold][0].mean(axis=0)
        way = np.eye(3)[int(np.argmin(np.ptp(self.was[cold][0], axis=0)[:2]))] * 0.2
        storey = self.doc.storeys()[0][0]
        self.doc.execute(IfcCommand("x", lambda ifc: ifc.set_system([ifc._piece(mw.catalog.BY_KEY["tubo_50"], middle - way, middle + way, "pt", storey)], "rain", "pt")))
        self.assertGreater(len(self.data("doc.mep.clashes")["crossings"]), 0)
        got = self.move(basin, (0, 0, 0.02))
        self.assertEqual((got.done, got.crossed), ([basin], {}))


class Around(Base):
    """What it stands on."""

    def test_told_once_to_the_view(self):
        told = []
        hear = lambda changed, removed: told.append((set(changed), set(removed)))       # noqa: E731
        self.doc.subscribe(hear)
        try:
            basin = self.named("Lavat")
            self.move(basin, (0.1, 0, 0))
            self.assertEqual(len(told), 1)
            changed, removed = told[0]
            self.assertIn(basin, changed)
            self.assertTrue(all(g in self.doc.objects for g in changed if isinstance(g, str) and len(g) == 22))
            self.assertFalse(any(g in self.doc.objects for g in removed))
            now = {e.GlobalId for e in self.ifc.file.by_type("IfcPipeSegment")}
            self.assertLessEqual(now - set(self.was), changed)
            self.assertLessEqual(set(self.was) - now, removed)
        finally:
            self.doc._listeners.remove(hear)

    def test_a_trial_leaves_nothing_to_tell(self):
        self.doc.fixtures_followed = None
        with self.doc.trial(unseen=True):
            bim.transform_objects(self.doc, [self.named("Lavat")], translation((0.1, 0, 0)), "Mover")
            self.assertIsNotNone(self.doc.fixtures_followed)
        self.assertIsNone(self.doc.fixtures_followed)

    def test_only_these_looked_at_the_same_is_found(self):
        some = sorted(self.was)[::2]
        self.doc.execute(IfcCommand("x", lambda ifc: [ifc.transform(g, translation((0.6, 0.0, 0.0))) for g in some], changed=some))
        whole = clashes.find(self.doc)
        self.assertTrue(whole)
        for g in some[:8]:
            self.assertEqual({c.key for c in clashes.find(self.doc, of={g})}, {c.key for c in whole if g in (c.a, c.b)})
        self.assertEqual(clashes.find(self.doc, of=set()), [])

    def test_what_depends_on_it_says_they_follow(self):
        basin = self.named("Lavat")
        down = {k.guid: k.how for k in rs.of(self.doc).down(basin)}
        first = {self.ifc.owner_of(self.ifc.connected(p)).GlobalId for p in self.ifc.ports(basin) if self.ifc.connected(p) is not None}
        self.assertTrue(first)
        self.assertEqual({down[g] for g in first}, {rl.FOLLOWS})


class Small(unittest.TestCase):
    def test_a_drop_is_never_right_beside_the_inlet(self):
        s, d = np.array((0.0, 0.0, 2.45)), np.array((5.0, 0.0, 0.0))
        for across in (0.0, 0.045, -0.07):
            inlet = np.array((2.0, across, 0.55))
            for k, side in ((0.401, 1), (0.399, -1)):
                got = br._beside(s, d, k, inlet, 0.05)
                far = float(np.linalg.norm((s + d * got - inlet)[:2]))
                self.assertGreaterEqual(far, br.BESIDE)
                self.assertLess(far, br.BESIDE + 0.002)
                self.assertGreater((got - 0.4) * side, 0.0)             # (on the side it was, the nearest)
        self.assertGreater(br._beside(s, d, 0.05, np.array((0.25, 0.0, 0.55)), 0.05), 0.05)      # (there is no pipe left on the other side)
        self.assertIsNone(br._beside(np.zeros(3), np.array((0.1, 0.0, 0.0)), 0.5, np.array((0.05, 0.0, 0.0)), 0.3))

    def test_out_of_the_way_of_another_it_is_not_left_beside_its_inlet(self):
        """The hot water's own place is taken by an upright pipe: it goes along until it is clear of it, and has room to come down and turn in."""
        at, way = np.array((0.0, 0.045, 0.55)), np.array((1.0, 0.0, 0.0))
        for beside in (0.0, br.BESIDE):
            want = bc.Want(at, np.array((0.068, 0.0, 2.45)), way, 0.0125, [(-0.5, 0.5)], [(np.array((0.075, 0.0, 0.0)), np.array((0.075, 0.0, 3.0)), 0.0125)], beside)
            move = bc.choose([want])[0]
            far = float(np.linalg.norm((want.point + way * move - at)[:2]))
            self.assertNotEqual(move, 0.0)
            self.assertEqual(far >= br.BESIDE or far <= bc.OVER, bool(beside), (move, far))

    def test_the_angle_of_what_was_turned_with_the_general_commands(self):
        for kept, turn, want in ((0.0, 0.0, 0.0), (180.0, 0.0, 180.0), (90.0, 30.0, 120.0), (-180.0, 0.0, -180.0)):
            m = sanitary.fixture_frame(np.array((1.0, 2.0, 0.0)), kept)
            got = sanitary.angle_of(kept, turned(turn, (3.0, 1.0, 0.0)) @ m)
            self.assertAlmostEqual((got - want + 180.0) % 360.0 - 180.0, 0.0, places=6)
            if not turn:
                self.assertEqual(got, kept)             # (the very number it was put with: 180 does not become -180)


class ComesIn(unittest.TestCase):
    def test_the_water_goes_on_coming_in_where_it_did(self):
        """The networks laid again after a change: the water comes in by the same place while it can, and by the best one when it cannot."""
        i18n.set_language("pt")
        doc = house([[(4.4, "wc"), (5.4, "basin"), (7.4, "kitchen_sink"), (8.2, "water_heater")]])
        there = mw.read(doc)
        self.assertIsNone(there.came_in)                # (nothing laid yet)
        place = mw._sides(doc, SIDES)
        best = mw.lay(there, "all", place).entry["points"][0]
        self.assertTrue(commands.run(doc, "doc.mep.water.generate", SIDES).ok)
        there = mw.read(doc)
        np.testing.assert_allclose(there.came_in, best[:2], atol=1e-3)
        self.assertTrue(mw.plan(doc).idle)
        other = (best[0] + 1.0, best[1])
        out = mw.lay(replace(there, came_in=other), "all", place)
        np.testing.assert_allclose(out.entry["points"][0][:2], other, atol=1e-3)
        self.assertTrue(out.stayed)
        for e in doc.ifc.file.by_type("IfcPipeSegment"):                # (whichever way its pipe was drawn, whichever of its ends was made first)
            if doc.ifc.system_of(e.GlobalId) == "cold":
                doc.ifc.turn_segment(e.GlobalId)
        np.testing.assert_allclose(mw.read(doc).came_in, best[:2], atol=1e-3)
        for gone in ((best[0], best[1] - 3.0), (-50.0, 0.0), None):     # (that wall is somewhere else now; or it never came in)
            out = mw.lay(replace(there, came_in=gone), "all", place)
            np.testing.assert_allclose(out.entry["points"][0][:2], best[:2], atol=1e-6)
            self.assertFalse(out.stayed)


class Crossed(unittest.TestCase):
    """core/clash.edges_through looks only at the pairs whose boxes meet: what it finds is what looking at all finds."""

    def test_as_one_by_one(self):
        rng = np.random.default_rng(5)
        p, tris = rng.uniform(-1, 1, (90, 3)), rng.uniform(-1, 1, (60, 3, 3))
        q = p + rng.uniform(-0.8, 0.8, (90, 3))
        q[::9] = p[::9] + (0, 0, 0.7)                               # (upright ones: a box with no width)
        hit, where = cl.edges_through(p, q, tris)
        self.assertTrue(10 < hit.sum() < 90)
        for k in range(len(p)):
            points = []
            for v0, v1, v2 in tris:
                m = np.column_stack((p[k] - q[k], v1 - v0, v2 - v0))
                s, u, v = np.linalg.solve(m, p[k] - v0)
                if 1e-3 < s < 1 - 1e-3 and u > 1e-3 and v > 1e-3 and u + v < 1 - 1e-3:
                    points.append(p[k] + s * (q[k] - p[k]))
            if points:                                              # (well inside: it must be told, at the first face)
                self.assertTrue(hit[k])
                self.assertLess(min(float(np.linalg.norm(where[k] - x)) for x in points), 1e-6)
        self.assertFalse(cl.edges_through(p, q, np.zeros((0, 3, 3)))[0].any())
        self.assertFalse(cl.edges_through(p, q, tris + 10.0)[0].any())


if __name__ == "__main__":
    unittest.main()
