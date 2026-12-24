"""0.749 — AutoMEP's water going through nothing: the branches of one fixture, the uprights where the storeys have other fixtures, the waste under
the taps, the tee of each fixture (arqbim/core/mep/plumbing.py, arqbim/ifc/branches.py, arqbim/model/mep_water.py)."""

import math
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim import i18n  # noqa: E402
from arqbim.core.mep import plumbing as pl  # noqa: E402
from arqbim.model import bim, commands  # noqa: E402
from arqbim.model import mep_water as mw  # noqa: E402

SIDES = {"what": "all", "water_side": "down", "sewer_side": "down"}
WATER = ("cold", "hot")


def house(storeys, degrees=0):
    """A block of tests/test_mep_electric with these fixtures, against the wall below: storeys, the lowest first, [(x, kind)] each. Its Document."""
    from test_mep_electric import flats
    doc, a = flats(len(storeys), 1, degrees), math.radians(degrees)
    for (g, _name, z), fixtures in zip(sorted(doc.storeys(), key=lambda s: s[2]), storeys):
        doc.active_storey = g
        for x, what in fixtures:
            at = np.array((x * math.cos(a) - 0.08 * math.sin(a), x * math.sin(a) + 0.08 * math.cos(a), z))
            (bim.add_appliance if what == "water_heater" else bim.add_fixture)(doc, at, what, degrees)
    return doc


class Houses(unittest.TestCase):

    def setUp(self):
        self.language = i18n.lang()
        i18n.set_language("pt")

    def tearDown(self):
        i18n.set_language(self.language)

    def run_(self, name, **params):
        result = commands.run(self.doc, name, params)
        self.assertTrue(result.ok, result.message)
        return result.data

    def check(self, storeys, degrees=0):
        """Its networks made: nothing goes through anything, nothing is left to join."""
        self.doc = house(storeys, degrees)
        self.run_("doc.mep.water.generate", **SIDES)
        self.clean()
        return self.doc

    def clean(self):
        what = lambda g: (self.doc.get(g).name, self.doc.ifc.system_of(g))      # noqa: E731
        self.assertEqual([(what(c["service"]), what(c["element"]), np.round(c["at"], 2).tolist()) for c in self.run_("doc.mep.clashes")["crossings"]], [])
        self.assertEqual([f["text"] for f in self.run_("doc.mep.connectivity")["findings"]], [])

    def pipes(self, system):
        ifc = self.doc.ifc
        return [tuple(np.array(v) for v in ifc.segment_params(e.GlobalId)[:2]) for e in ifc.file.by_type("IfcPipeSegment")
                if ifc.system_of(e.GlobalId) == system]


class OneFixture(Houses):
    """What was seen: a fixture by the corner where the water comes up."""

    def test_the_heater_by_each_corner_of_the_kitchen(self):
        for x in (8.55, 6.55):
            with self.subTest(x=x):
                self.check([[(x, "water_heater"), (7.4, "kitchen_sink")], [(7.4, "kitchen_sink")]])

    def test_the_heater_by_the_corner(self):
        for x in (4.05, 4.2):
            with self.subTest(x=x):
                self.check([[(x, "water_heater"), (5.3, "wc")], [(5.3, "wc"), (4.4, "basin")]])

    def test_the_heater_by_the_other_corner(self):
        self.check([[(5.8, "water_heater"), (4.4, "wc")], [(4.4, "wc"), (5.4, "basin")]], 30)

    def test_the_sink_by_each_corner_of_the_kitchen(self):
        self.check([[(6.72, "kitchen_sink"), (7.6, "water_heater")], [(6.72, "kitchen_sink")]])
        self.check([[(8.28, "kitchen_sink"), (7.2, "water_heater")], [(8.28, "kitchen_sink")]], 90)


class Alone(Houses):

    def test_the_heater_alone_in_the_kitchen_by_the_corner(self):
        """(its room's pipe, cut short by the corner, was too short to be one: it was left with no water)"""
        self.check([[(4.1, "basin"), (5.25, "bath"), (6.94, "kitchen_sink")], [(6.58, "water_heater")]])


class Bath(Houses):

    def test_the_basin_right_by_the_stack(self):
        """(its waste went through its own hot water: it goes by under it)"""
        doc = self.check([[(4.2, "wc"), (5.8, "basin"), (7.4, "water_heater")]])
        inlets = [doc.ifc._placement_si(p)[:3, 3] for e in doc.ifc.file.by_type("IfcSanitaryTerminal") for p in doc.ifc.ports(e.GlobalId)
                  if doc.ifc.port_system(p) in WATER]
        self.assertEqual(len(inlets), 3)

    def test_the_taps_of_a_bath(self):
        self.check([[(4.65, "bath"), (5.8, "basin")], [(4.52, "wc"), (4.95, "water_heater"), (5.76, "basin"), (8.13, "kitchen_sink")]], 30)


class OtherStoreys(Houses):
    """Houses whose storeys have not the same fixtures one over another: each of these had a pipe through another, or a fixture left out."""

    def test_the_heater_over_a_kitchen(self):
        self.check([[(4.65, "bath"), (5.8, "basin"), (7.66, "kitchen_sink")], [(4.42, "wc"), (5.78, "basin"), (6.62, "water_heater")]], 30)

    def test_the_water_comes_in_by_the_stack(self):
        self.check([[(4.35, "shower"), (4.97, "wc"), (5.57, "basin"), (7.82, "kitchen_sink")],
                    [(4.22, "wc"), (5.7, "basin"), (7.05, "water_heater"), (8.09, "kitchen_sink")]], 30)


class Three(Houses):

    def test_three_storeys_each_with_its_own(self):
        self.check([[(4.74, "basin"), (5.6, "wc"), (6.57, "water_heater"), (7.57, "kitchen_sink")], [(4.38, "shower"), (5.07, "wc"), (5.65, "basin")],
                    [(4.23, "shower"), (4.93, "wc"), (5.45, "basin"), (7.68, "kitchen_sink")]])


class ManyDrains(Houses):
    """A stack with a WC, a shower, a basin and a kitchen's sink on one storey: each finds its place on it."""

    def test_the_sink_has_room_too(self):
        self.check([[(4.07, "wc"), (4.79, "shower"), (5.71, "basin"), (7.07, "water_heater"), (8.14, "kitchen_sink")],
                    [(4.33, "shower"), (4.99, "wc"), (5.71, "basin")]])
        for a, b in self.pipes("waste") + self.pipes("sewage"):             # (none rises, and none is left without a fall but to the wall)
            self.assertLessEqual(b[2], a[2] + 1e-6)

    def test_turned(self):
        self.check([[(4.49, "water_heater"), (5.02, "wc"), (5.58, "basin"), (7.45, "kitchen_sink")], [(5.04, "basin"), (5.62, "wc")]], 30)


class Again(Houses):

    STOREYS = [[(4.65, "bath"), (5.8, "basin"), (7.66, "kitchen_sink")], [(4.42, "wc"), (5.78, "basin"), (6.62, "water_heater")]]

    def test_the_same_house_the_same_networks(self):
        """(the order of the fixtures' ids — other in each file — chose where the stack stood)"""
        made = []
        for _n in range(2):
            doc = self.check(self.STOREYS)
            ifc = doc.ifc
            made.append(sorted((ifc.system_of(e.GlobalId), *np.round(np.concatenate(ifc.segment_params(e.GlobalId)[:2]), 3).tolist())
                               for e in ifc.file.by_type("IfcPipeSegment")))
        self.assertEqual(*made)

    def test_run_again_nothing_changes(self):
        doc = self.check(self.STOREYS)
        before = {e.GlobalId for e in doc.ifc.file.by_type("IfcPipeSegment")}
        self.run_("doc.mep.water.generate", **SIDES)
        self.assertEqual({e.GlobalId for e in doc.ifc.file.by_type("IfcPipeSegment")}, before)
        self.clean()


class RoomPipe(unittest.TestCase):

    ROOM = [(0.0, 0.0), (4.0, 0.0), (4.0, 3.0), (0.0, 3.0)]

    def heater(self, x, cold=0.06):
        return pl.Fixture("t", (x, 0.0), (0.0, 1.0), frozenset({"cold", "hot"}), "water_heater", True, ends={"cold": (x + cold, 0.0), "hot": (x - cold, 0.0)})

    def test_by_a_corner_it_grows_the_other_way(self):
        for x in (0.25, 3.75, 2.0):
            line, _corners = pl.main_line(self.ROOM, [self.heater(x)], 0.1)
            self.assertIsNotNone(line, x)
            self.assertGreaterEqual(math.dist(*line), pl.SHORTEST - 1e-6 if x != 2.0 else 0.39)
            for px, _y in line:
                self.assertTrue(pl.CORNER - 1e-6 <= px <= 4.0 - pl.CORNER + 1e-6)

    def test_it_goes_past_the_outer_tap(self):
        line = [(1.0, 0.1), (3.68, 0.1)]
        there = lambda f, system="cold", storey=None: pl.past_the_taps(line, system, [f], self.ROOM, storey)      # noqa: E731
        self.assertEqual(there(self.heater(2.0)), line)                                             # (there is room: as it was)
        self.assertAlmostEqual(there(self.heater(3.70))[-1][0], 3.76 + pl.END_ROOM)
        self.assertEqual(there(self.heater(3.70), "hot"), line)                                     # (the hot is the nearer: nothing between)
        self.assertAlmostEqual(there(self.heater(3.70, -0.06), "hot")[-1][0], 3.76 + pl.END_ROOM)
        self.assertEqual(there(self.heater(3.76)), [(1.0, 0.1), there(self.heater(3.76))[-1]])
        self.assertLessEqual(there(self.heater(3.76))[-1][0], 4.0 - pl.BY_WALL + 1e-6)
        from arqbim.core.mep import routes as rt
        stack = rt.Storey([rt.square((3.85, 0.15), pl.STACK_BOX, 0.0)], [], 0.0, [])
        self.assertEqual(there(self.heater(3.70), "cold", stack), line)                             # (a stack stands there)
        self.assertEqual(there(pl.Fixture("w", (3.7, 0.0), (0.0, 1.0), frozenset({"cold"}), "wc", ends={"cold": (3.76, 0.0)})), line)


class Layout(unittest.TestCase):
    """The layout by itself."""

    def plan(self, **how):
        from test_mep_water import block
        self.rooms, self.levels, entry, discharge = block(**how)
        return pl.layout(self.rooms, self.levels, entry=entry, discharge=discharge)

    def test_no_clash_in_the_blocks(self):
        for how in (dict(bays=1, storeys=2), dict(bays=2, storeys=3, heater=1, degrees=30.0), dict(bays=3, storeys=3, heater=2)):
            with self.subTest(**how):
                self.assertEqual(pl.clashes(self.plan(**how), self.rooms, self.levels), [])

    def test_what_a_clash_is(self):
        run = lambda system, kind, *points, start=("open",): pl.Run(system, list(points), start, 0, [], kind)     # noqa: E731
        levels = [pl.Level(str(k), 3.0 * k, 3.0) for k in range(2)]
        through = [run("cold", "main", (0, 0, 2.4), (4, 0, 2.4)), run("hot", "riser", (2, 0, 2.0), (2, 0, 5.0))]
        for runs, found in ((through, [1]), ([through[0], run("hot", "riser", (2, 0.2, 2.0), (2, 0.2, 5.0))], []),
                            ([run("cold", "main", (0, 0, 2.4), (4, 0, 2.4)), run("cold", "main", (2, 1, 2.4), (2, -1, 2.4))], [None]),
                            ([run("cold", "riser", (0, 0, 0.0), (0, 0, 2.4)), run("cold", "main", (0, 0, 2.4), (2, 0, 2.4), (2, 1, 2.4), (1, 1, 2.4), (1, -1, 2.4),
                                                                                 start=("join", 0))], [0]),          # (through itself: what it comes from)
                            ([run("cold", "riser", (0, 0, 0.0), (0, 0, 2.4)), run("hot", "riser", (0.01, 0, 1.0), (0.01, 0, 4.0))], [1])):
            plan = pl.Plan()
            plan.runs = runs
            self.assertEqual(pl.clashes(plan, [], levels), found, runs)

    def test_one_that_begins_on_another_it_has_nothing_to_do_with(self):
        """(it comes out of an upright pipe that stands on it)"""
        run = lambda kind, *points, start=("open",): pl.Run("hot", list(points), start, 0, [], kind)       # noqa: E731
        plan, level = pl.Plan(), [pl.Level("0", 0.0, 3.0), pl.Level("1", 3.0, 3.0)]
        plan.runs = [run("main", (0, 0, 2.4), (4, 0, 2.4)), run("main", (0, 5, 5.4), (2, 0.5, 5.4)), run("riser", (2, 0.5, 5.4), (2, 0.5, 2.4), start=("join", 1)),
                     run("main", (2, 0, 2.4), (2, 1, 2.4), start=("join", 2))]
        self.assertEqual(pl.clashes(plan, [], level), [2])
        plan.runs[3].start = ("tee", 0)
        self.assertEqual(pl.clashes(plan, [], level), [])

    def test_one_that_turns_back_by_where_it_began(self):
        plan = pl.Plan()
        plan.runs = [pl.Run("cold", [(0, 0, 0.0), (0, 0, 2.4)], ("open",), 0, [], "entry"),
                     pl.Run("cold", [(0, 0, 2.4), (0, 0.12, 2.4), (0.5, 0.12, 2.4), (0.5, 0.01, 2.4), (-2, 0.01, 2.4)], ("join", 0), 0, [], "main")]
        self.assertEqual(pl.clashes(plan, [], [pl.Level("0", 0.0, 3.0)]), [0])

    def test_before_the_taps(self):
        self.assertTrue(pl._before_it((1.02, 0.1), (1.0, 0.0), (0.0, 1.0)))
        self.assertFalse(pl._before_it((1.2, 0.1), (1.0, 0.0), (0.0, 1.0)))
        self.assertFalse(pl._before_it((1.02, 0.5), (1.0, 0.0), (0.0, 1.0)))

    def test_with_a_clash_others_are_tried_and_the_best_is_kept(self):
        """(as many as it takes, not more than TRIES; one where a room has no water is never better)"""
        real, seen = pl._layout, []
        clash = lambda n: [None] * n        # noqa: E731
        def counted(*a, **k):               # noqa: E306
            seen.append(a[3]["points"])
            return real(*a, **k)
        counts, found = iter([3, 1, 2, 0, 5]), pl.clashes
        from test_mep_water import block
        rooms, levels, entry, discharge = block(bays=1, storeys=2)
        others = [[(x + 0.1 * k, y, z) for x, y, z in entry["points"]] for k in range(1, 5)]
        pl._layout = counted
        try:
            pl.clashes = lambda plan, *_a: [next(k for k, r in enumerate(plan.runs) if r.kind == "entry")] * next(counts)
            pl.layout(rooms, levels, entry=dict(entry, others=others), discharge=discharge)
            self.assertEqual(seen, [entry["points"], *others[:3]])          # (the fourth had none: no more)
            del seen[:]
            pl.clashes = lambda *_a: clash(1)
            pl.layout(rooms, levels, entry=dict(entry, others=others), discharge=discharge)
            self.assertEqual(len(seen), 1)                                  # (nothing to move: not again)
        finally:
            pl._layout, pl.clashes = real, found

    def test_the_drains_are_laid_once(self):
        real, seen = pl._collectors, []
        pl._collectors = lambda *a: (seen.append(1), real(*a))[1]
        try:
            self.plan(bays=2, storeys=3, heater=1)
        finally:
            pl._collectors = real
        self.assertEqual(len(seen), 1)


class Entry(unittest.TestCase):

    def test_other_places_for_the_water_to_come_in(self):
        seen, real = [], pl.layout
        def layout(rooms, levels, wanted, entry, *a, **k):      # noqa: E306
            seen.append(entry)
            return real(rooms, levels, wanted, entry, *a, **k)
        doc = house([[(4.1, "wc"), (4.9, "basin"), (5.6, "shower"), (7.4, "kitchen_sink"), (8.3, "water_heater")]])
        pl.layout = layout
        try:
            result = commands.run(doc, "doc.mep.water.generate", SIDES)
        finally:
            pl.layout = real
        self.assertTrue(result.ok, result.message)
        entry = next(e for e in seen if e)
        places = [entry["points"][-1][:2], *(p[-1][:2] for p in entry["others"])]
        self.assertGreater(len(places), 1)
        self.assertLessEqual(len(places), mw.ENTRIES)
        for i, p in enumerate(places):
            for q in places[:i]:
                self.assertGreater(math.dist(p, q), 0.05)


if __name__ == "__main__":
    unittest.main()