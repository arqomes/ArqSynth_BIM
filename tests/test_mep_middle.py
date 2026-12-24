"""0.747 — AutoMEP's water when it is heated, or comes in, on a middle storey: one upright pipe goes up and down from there, with
a tee where the storey's own pipe gets to it — by itself (arqbim/core/mep/plumbing.py, routes.py; arqbim/ifc/services.py) and in
a project (arqbim/model/mep_water.py, mep_patch.py). Before it each way had a pipe of its own, and those went into one another."""

import math
import os
import sys
import unittest

import numpy as np
from shapely.geometry import LineString, Point

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim import i18n  # noqa: E402
from arqbim.core.mep import options, plumbing as pl  # noqa: E402
from arqbim.core.mep import routes as rt  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, commands, mep_drawings as md  # noqa: E402
from arqbim.model.document import Document, IfcCommand  # noqa: E402

FOUR = ((4.1, "wc"), (4.9, "basin"), (5.6, "shower"), (7.4, "kitchen_sink"))
SIDES = {"what": "all", "water_side": "down", "sewer_side": "down"}


def forks(plan):
    """[(the run that ends there, the one up, the one down)] of a plan."""
    out = []
    for down in plan.runs:
        if down.start[0] == "fork":
            up = [r for r in plan.runs if r.kind == "riser" and r.start == ("join", down.start[1])]
            out.append((plan.runs[down.start[1]], up[0] if len(up) == 1 else None, down))
    return out


class Layout(unittest.TestCase):

    def check(self, enters=0, **how):
        """The layout of tests/test_mep_water's block: every room with its water, no pipe through another. Its Plan."""
        from test_mep_water import block
        rooms, floors, entry, discharge = block(**how)
        entry = dict(entry, storey=enters, points=[(x, y, z + 3.0 * enters) for x, y, z in entry["points"]])
        plan = pl.layout(rooms, floors, entry=entry, discharge=discharge)
        self.assertEqual([c for c, _d in plan.notes if c != "through"], [])
        for system in ("cold", "hot"):
            wants = {r.id for r in rooms if any(system in f.systems for f in r.fixtures)}
            self.assertEqual(wants - {i for r in plan.runs if r.system == system for i in r.rooms}, set(), system)
        mains = [(r, LineString([p[:2] for p in r.points])) for r in plan.runs
                 if r.system in ("cold", "hot") and r.kind == "main" and len(r.points) > 1]
        for i, (one, line) in enumerate(mains):
            self.assertTrue(line.is_simple, one)
            for other, way in mains[i + 1:]:
                if one.system == other.system and abs(one.points[-1][2] - other.points[-1][2]) < 0.05:
                    meet = line.intersection(way)
                    if not meet.is_empty:               # (only where one of the two starts, or ends on a riser)
                        self.assertLess(min(meet.hausdorff_distance(Point(p[:2])) for r in (one, other) for p in
                                            (r.points[0], r.points[-1])), 1e-3, (one, other))
        for main, up, down in forks(plan):
            self.assertIsNotNone(up)
            self.assertEqual({tuple(main.points[-1]), tuple(up.points[0]), tuple(down.points[0])}, {tuple(main.points[-1])})
            self.assertGreater(up.points[-1][2], up.points[0][2] + 1.0)
            self.assertLess(down.points[-1][2], down.points[0][2] - 1.0)
        return plan

    def test_heated_on_a_middle_storey(self):
        for how in (dict(bays=1, storeys=3, heater=1), dict(bays=2, storeys=3, heater=1, degrees=30.0),
                    dict(bays=3, storeys=3, heater=1, degrees=47.0), dict(bays=1, storeys=4, heater=2, degrees=90.0)):
            with self.subTest(**how):
                plan = self.check(**how)
                there = [one for one in forks(plan) if one[0].system == "hot"]
                self.assertTrue(there)
                self.assertEqual({one[0].storey for one in there}, {how["heater"]})

    def test_four_storeys_more(self):
        self.check(bays=2, storeys=4, heater=1)
        self.check(bays=3, storeys=4, heater=2, degrees=30.0)

    def test_the_water_comes_in_on_a_middle_storey(self):
        for enters, how in ((1, dict(bays=2, storeys=3)), (2, dict(bays=1, storeys=4, degrees=47.0)), (1, dict(bays=3, storeys=4, degrees=30.0))):
            with self.subTest(enters=enters, **how):
                self.check(enters, **how)

    def test_on_the_lowest_and_the_highest_nothing_forks(self):
        for heater in (0, 2):
            self.assertEqual(forks(self.check(bays=2, storeys=3, heater=heater)), [])

    def test_how_far_the_hot_water_goes(self):
        """(from the heater, along its own pipe to where it goes up and down, then on)"""
        from test_mep_water import block
        rooms = block(bays=1, storeys=3, heater=1)[0]
        plan = self.check(bays=1, storeys=3, heater=1)
        far = options._farthest_hot(plan, rooms)
        self.assertGreater(far, 3.0)
        self.assertLess(far, sum(math.dist(a, b) for r in plan.runs if r.system == "hot" for a, b in zip(r.points, r.points[1:])))

    def test_a_place_that_is_taken_is_not_left_by(self):
        """(a fixture's hot water comes down just past it, though there is room for the tee)"""
        laid = lambda taken: rt.Laid((0.0, 0.0), (4.0, 0.0), [], None, [], taken)      # noqa: E731
        self.assertAlmostEqual(rt.way(rt.Storey(), (2.0, 3.0), [laid([])]).points[0][0], 2.0)
        moved = rt.way(rt.Storey(), (2.0, 3.0), [laid([((2.0, 0.0), 0.05)])])
        self.assertGreaterEqual(abs(moved.points[0][0] - 2.0), 0.05)

    def test_what_passing_near_a_pipe_costs(self):
        costs = [pl._near(d, 0.08, 0.05) for d in (0.0, 0.03, 0.049, 0.051, 0.07, 0.08, 1.0)]
        self.assertEqual(costs, sorted(costs, reverse=True))
        self.assertEqual(costs[-2:], [0.0, 0.0])
        self.assertGreater(costs[2], 3 * costs[3])          # (going into it: not a little dearer than going beside it)


class Piece(unittest.TestCase):
    """The tee where a pipe ends on two that go on in one line, one each way."""

    def lay(self, *ends, sizes=("tubo_25",) * 3):
        doc, made = Document(), []

        def action(ifc):
            storey = doc.storeys()[0][0]
            for (a, b), spec in zip(ends, sizes):
                g = ifc._piece(catalog.BY_KEY[spec], np.array(a, float), np.array(b, float), "pt", storey)
                ifc.set_system([g], "hot", "pt")
                made.append(g)
            made.append(ifc.fork(*made, "pt"))
        doc.execute(IfcCommand("peça", action, changed=[], plan=False))
        return doc, made

    def test_up_and_down(self):
        doc, (main, up, down, tee) = self.lay(((0, 0, 2.5), (2, 0, 2.5)), ((2, 0, 2.5), (2, 0, 5.5)), ((2, 0, 2.5), (2, 0, 0.5)))
        ifc = doc.ifc
        self.assertEqual({g for port in ifc.ports(tee) for g in (ifc.owner_of(ifc.connected(port)).GlobalId,)}, {main, up, down})
        for port in ifc.ports(tee):                         # (each end where the other's is, and facing it)
            here, there = (ifc._placement_si(p)[:3, 3] for p in (port, ifc.connected(port)))
            self.assertLess(float(np.linalg.norm(here - there)), 1e-6)
        heights = sorted(round(float(ifc._placement_si(p)[2, 3]) - 2.5, 3) + 0.0 for p in ifc.ports(tee))
        self.assertEqual(heights, [-heights[2], 0.0, heights[2]])
        self.assertGreater(heights[2], 0.02)
        flows = {ifc.owner_of(ifc.connected(p)).GlobalId: p.FlowDirection for p in ifc.ports(tee)}
        self.assertEqual(flows, {main: "SINK", up: "SOURCE", down: "SOURCE"})      # (the water comes in by the stub)
        self.assertEqual(ifc.system_of(tee), "hot")
        self.assertEqual(ifc.storey_of(tee), ifc.storey_of(main))
        lengths = [float(np.linalg.norm(b - a)) for a, b, _z in (ifc.segment_params(g) for g in (main, up, down))]
        for length, whole in zip(lengths, (2.0, 3.0, 2.0)):
            self.assertTrue(whole - 0.1 < length < whole, (length, whole))
        self.assertEqual(ifc.fitting_params(tee)["form"], "tee")

    def test_a_thicker_one(self):
        doc, (main, up, down, tee) = self.lay(((0, 0, 2.5), (2, 0, 2.5)), ((2, 0, 2.5), (2, 0, 5.5)), ((2, 0, 2.5), (2, 0, 0.5)),
                                              sizes=("tubo_25", "tubo_25", "tubo_50"))
        self.assertAlmostEqual(doc.ifc.round_size(doc.ifc.by_guid(tee)), doc.ifc.round_size(doc.ifc.by_guid(down)))

    def test_when_it_does_not_go_in(self):
        self.assertIsNone(self.lay(((0, 0, 2.5), (2, 0, 2.5)), ((2, 0, 2.5), (2, 0, 5.5)), ((2, 0, 2.5), (4, 0, 2.5)))[1][3])       # (not in one line)
        self.assertIsNone(self.lay(((0, 0, 2.5), (2, 0, 2.5)), ((2, 0, 2.5), (2, 0, 2.55)), ((2, 0, 2.5), (2, 0, 0.5)))[1][3])      # (no room)


class House(unittest.TestCase):
    """Three storeys and one heater, in the middle one."""

    HEATER, STOREYS, DEGREES, ZONES = 1, 3, 0, False

    @classmethod
    def setUpClass(cls):
        from test_mep_electric import flats
        i18n.set_language("pt")
        cls.doc, cls.ids = flats(cls.STOREYS, 1, cls.DEGREES), {}
        cls.levels = sorted(cls.doc.storeys(), key=lambda s: s[2])[:cls.STOREYS]
        for k in range(cls.STOREYS):
            cls.put(k, FOUR + (((8.5, "water_heater"),) if k == cls.HEATER else ()))
        if cls.ZONES:
            cls.run_("doc.mep.zones.propose")
        cls.run_("doc.mep.water.generate", **SIDES)
        cls.mark = cls.doc.undo_mark()

    @classmethod
    def run_(cls, name, **params):
        result = commands.run(cls.doc, name, params)
        assert result.ok, result.message
        return result.data

    @classmethod
    def put(cls, storey, kinds):
        doc, a = cls.doc, math.radians(cls.DEGREES)
        guid, _name, z = cls.levels[storey]
        doc.active_storey = guid
        for x, kind in kinds:
            at, before = np.array((x * math.cos(a) - 0.08 * math.sin(a), x * math.sin(a) + 0.08 * math.cos(a), z)), set(doc.objects)
            (bim.add_appliance if kind == "water_heater" else bim.add_fixture)(doc, at, kind, cls.DEGREES)
            cls.ids[storey, kind] = next(iter(set(doc.objects) - before))

    def setUp(self):
        i18n.set_language("pt")

    def tearDown(self):
        while self.doc.undo_mark() != self.mark and self.doc.can_undo():
            self.doc.undo()

    def whole(self):
        """Every pipe joined, none through another."""
        self.assertEqual([f["text"] for f in self.run_("doc.mep.connectivity")["findings"]], [])
        self.assertEqual([c["at"] for c in self.run_("doc.mep.clashes")["crossings"]], [])

    def tees(self):
        """The tees of the hot water whose two ends are upright, on the heater's storey."""
        ifc, out = self.doc.ifc, []
        for e in ifc.file.by_type("IfcPipeFitting"):
            ports = ifc.ports(e.GlobalId)
            if len(ports) == 3 and ifc.system_of(e.GlobalId) == "hot" and ifc.storey_of(e.GlobalId) == self.levels[self.HEATER][0] \
                    and sum(abs(float(ifc.port_way(p)[2])) > 0.99 for p in ports) == 2:
                out.append(e.GlobalId)
        return out

    def segments(self):
        ifc = self.doc.ifc
        return {e.GlobalId for e in ifc.file.by_type("IfcPipeSegment")}


class Middle(House):

    def test_nothing_wrong(self):
        self.whole()
        self.assertEqual(len(self.tees()), 1)

    def test_again_changes_nothing(self):
        was = self.segments()
        self.run_("doc.mep.water.generate", **SIDES)
        self.assertEqual(self.segments(), was)

    def test_those_below_go_and_come_back(self):
        self.goes_and_comes(range(self.HEATER))

    def test_those_above_go_and_come_back(self):
        self.goes_and_comes(range(self.HEATER + 1, self.STOREYS))

    def goes_and_comes(self, storeys):
        """(only what changes is made again: the tee goes and comes with them)"""
        for k in storeys:
            bim.delete(self.doc, [self.ids[k, kind] for _x, kind in FOUR])
        was = self.segments()
        self.run_("doc.mep.water.generate", **SIDES)
        self.whole()
        self.assertEqual(self.tees(), [])
        self.assertGreater(len(self.segments() & was), 60)
        ids = dict(self.ids)
        try:
            for k in storeys:
                self.put(k, FOUR)
            was = self.segments()
            self.run_("doc.mep.water.generate", **SIDES)
            self.whole()
            self.assertEqual(len(self.tees()), 1)
            self.assertGreater(len(self.segments() & was), 60)
        finally:
            type(self).ids = ids

    def test_it_can_be_sized(self):
        data = self.run_("doc.mep.size")
        self.assertTrue(any("9 equipamento(s)" in line for line in data["lines"]), data["lines"])       # (the hot water gets to all nine)
        self.whole()
        self.assertEqual(len(self.tees()), 1)

    def test_on_the_plans_it_goes_both_ways(self):
        reads = md.read(self.doc)
        ways = {}
        for column in reads.columns:
            if column.set == "hot" and column.name:         # (without one: what only goes down to an appliance)
                for k, (guid, _name, _z) in enumerate(self.levels):
                    there, up, down = md._here(reads, column, guid)
                    if there:
                        ways.setdefault(k, []).append((bool(up), bool(down)))
        self.assertEqual(ways, {0: [(True, False)], 1: [(True, True)], 2: [(False, True)]})


class InACourette(House):
    """Two storeys, turned, with the courettes the program proposes: the hot water stood where the shower's drain goes to its stack."""

    HEATER, STOREYS, DEGREES, ZONES = 0, 2, 30, True

    def test_nothing_wrong(self):
        self.whole()

    def test_heated_above(self):
        bim.delete(self.doc, [self.ids[0, "water_heater"]])
        self.put(1, ((8.5, "water_heater"),))
        self.run_("doc.mep.water.generate", **SIDES)
        self.whole()


class TwoDwellings(unittest.TestCase):
    """Two dwellings a storey, one heater: the cold water of the second left the first one's pipe just where the hot of its sink comes down."""

    def test_nothing_wrong(self):
        class Two(House):
            pass
        Two.STOREYS = 3
        from test_mep_electric import flats
        i18n.set_language("pt")
        Two.doc, Two.ids = flats(3, 2, 0), {}
        Two.levels = sorted(Two.doc.storeys(), key=lambda s: s[2])[:3]
        for k in range(3):
            for i in range(2):
                Two.put(k, tuple((x + 9.0 * i, kind) for x, kind in FOUR) + (((8.5, "water_heater"),) if (k, i) == (1, 0) else ()))
        notes = Two.run_("doc.mep.water.generate", **SIDES)["notes"]
        self.assertNotIn("no_way", [n["code"] for n in notes])
        house = Two("whole")
        house.whole()
        self.assertEqual(len(house.tees()), 2)


if __name__ == "__main__":
    unittest.main()
