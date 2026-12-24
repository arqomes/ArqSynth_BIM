"""0.746 — The technical zones by themselves (arqbim/core/mep/zones.py) and what the networks' layout does with them (core/mep/plumbing.py):
forbidden, reserved, conditioned and preferred zones, the places to be gone through, the courettes, their sizes and their places."""

import math
import os
import random
import sys
import unittest
from dataclasses import replace

from shapely.geometry import LineString, Point, box

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from arqbim.core.mep import plumbing as pl  # noqa: E402
from arqbim.core.mep import routes as rt  # noqa: E402
from arqbim.core.mep import zones as zn  # noqa: E402

ENTRY = {"points": [(0.4, -0.5, 0.6), (0.4, 0.1, 0.6), (0.4, 0.1, 0.6)], "storey": 0}
WASH = ("cold", "hot", "waste")


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def zone(outline, rule="forbidden", kind="other", low=-3.0, high=7.0, groups=(), name="Z", key="z"):
    return zn.Zone(key, name, kind, rule, tuple(outline), low, high, frozenset(groups))


def bath(key, storey, x, y):
    asks = {"wc": ("cold", "sewage"), "basin": WASH, "shower": WASH}
    made = [pl.Fixture(key + kind, (x + dx, y), (0.0, 1.0), frozenset(asks[kind]), kind, False, frozenset(asks[kind]))
            for dx, kind in ((0.6, "wc"), (1.6, "basin"), (2.5, "shower"))]
    return pl.Room(key, key, storey, rect(x, y, x + 3, y + 2.5), "sanitario", made)


def kitchen():
    made = [pl.Fixture("sink", (8, 3), (0.0, -1.0), frozenset(WASH), "kitchen_sink"),
            pl.Fixture("heater", (6.6, 3), (0.0, -1.0), frozenset({"cold", "hot"}), "water_heater", True)]
    return pl.Room("k", "Cozinha", 0, rect(6, 0, 10, 3), "cozinha", made)


def levels(tech=(), zones=()):
    return [pl.Level(str(k), 3.0 * k, 3.0, rt.Storey([], [], 0.0, []), zones=list(zones), tech=tuple(tech)) for k in (0, 1)]


def rooms():
    return [bath("a", 0, 0, 0), bath("b", 1, 0, 0), kitchen()]


def lay(tech=(), wanted=("cold", "hot", "drains"), **how):
    return pl.layout(how.pop("rooms", None) or rooms(), levels(tech, how.pop("zones", ())), wanted, entry=ENTRY, discharge={"at": (12.0, -1.0)}, **how)


def codes(plan):
    return [code for code, _data in plan.notes]


def shape(plan):
    return [(r.system, r.kind, [tuple(round(v, 6) for v in p) for p in r.points]) for r in plan.runs], [s.at for s in plan.stacks]


def in_plan(plan, systems, polygon, level=True):
    """m of the runs of these systems over a polygon."""
    return sum(LineString([a[:2], b[:2]]).intersection(polygon).length for r in plan.runs if r.system in systems for a, b in zip(r.points, r.points[1:])
               if math.dist(a[:2], b[:2]) > 1e-6)


class Rules(unittest.TestCase):

    def test_reserved_is_preferred_for_its_own_and_shut_to_the_others(self):
        z = zone(rect(0, 0, 1, 1), "reserved", groups=("gas",))
        self.assertEqual([z.rule_for(g) for g in ("gas", "water", "power")], ["preferred", "forbidden", "forbidden"])

    def test_a_rule_for_some_networks_says_nothing_of_the_others(self):
        z = zone(rect(0, 0, 1, 1), "forbidden", groups=("water",))
        self.assertEqual((z.rule_for("water"), z.rule_for("drains")), ("forbidden", None))

    def test_gas_only_in_a_courette_that_names_it(self):
        self.assertFalse(zone(rect(0, 0, 1, 1), "preferred", "shaft").takes("gas"))
        self.assertTrue(zone(rect(0, 0, 1, 1), "preferred", "shaft", groups=("gas",)).takes("gas"))
        self.assertTrue(zone(rect(0, 0, 1, 1), "preferred", "corridor").takes("gas"))

    def test_heights(self):
        self.assertEqual(zn.band("storey", 3.0, 2.8, 0.0, 5.8), (3.0, 5.8))
        self.assertEqual(zn.band("ceiling", 3.0, 3.0, 0.0, 6.0), (5.3, 6.0))
        self.assertAlmostEqual(zn.band("ceiling", 0.0, 2.6, 0.0, 2.6)[0], 2.1)
        self.assertEqual(zn.band("all", 3.0, 3.0, 0.0, 6.0), (-2.0, 7.0))
        self.assertEqual(zn.band("ground", 3.0, 3.0, 0.0, 6.0), (-2.0, -0.05))
        self.assertEqual(zn.band("own", 3.0, 3.0, 0.0, 6.0, (2.0, 0.5)), (3.5, 5.0))

    def test_every_kind_has_a_rule_and_a_height(self):
        for kind, (rule, span) in zn.KINDS.items():
            self.assertIn(rule, zn.RULES, kind)
            self.assertIn(span, zn.SPANS, kind)
        self.assertEqual(set(zn.GROUP_OF.values()), set(zn.GROUPS))


class Passes(unittest.TestCase):

    def test_how_much_of_a_pipe_is_in_a_zone(self):
        z = zone(rect(1, -1, 3, 1), low=0.0, high=3.0)
        found = zn.passes([("p", "water", (0, 0, 2.5), (5, 0, 2.5)), ("over", "water", (0, 0, 3.5), (5, 0, 3.5)), ("beside", "water", (0, 1, 2.5), (5, 1, 2.5))], [z])
        self.assertEqual([(f.id, round(f.length, 3)) for f in found], [("p", 2.0)])

    def test_an_upright_pipe_between_the_heights(self):
        z = zone(rect(0, 0, 1, 1), low=0.0, high=2.0)
        found = zn.passes([("up", "water", (0.5, 0.5, 1.0), (0.5, 0.5, 5.0))], [z])
        self.assertAlmostEqual(found[0].length, 1.0)

    def test_a_falling_pipe_counts_only_between_the_heights(self):
        z = zone(rect(0, -1, 10, 1), low=0.0, high=1.0)
        found = zn.passes([("p", "drains", (0, 0, 2.0), (10, 0, 0.0))], [z])
        self.assertAlmostEqual(found[0].length, math.hypot(10, 2) / 2, 3)

    def test_where_it_had_to_go(self):
        z = zone(rect(4, 4, 5, 5), "must", "via", low=0.0, high=3.0, groups=("water",))
        lines = [("p", "water", (0, 0, 2.5), (5, 0, 2.5)), ("d", "drains", (0, 0, 1.0), (5, 0, 0.9))]
        self.assertEqual([(q.id, g) for q, g in zn.not_passed([z], lines)], [("z", "water")])
        self.assertEqual(zn.not_passed([z], lines + [("q", "water", (4.5, 0, 2.5), (4.5, 6, 2.5))]), [])


class Slots(unittest.TestCase):

    def test_apart_from_each_other_and_the_faces(self):
        z, taken = zone(rect(0, 0, 0.55, 0.25), "preferred", "shaft"), []
        for group in ("drains", "water", "water"):
            at = zn.slot(z, group, (0.0, 0.0), taken)
            self.assertIsNotNone(at, group)
            least = zn.SLOT_DRAIN if group == "drains" else zn.SLOT_WATER
            self.assertGreaterEqual(z.polygon.exterior.distance(Point(at)), least - 1e-6)
            for q, g in taken:
                self.assertGreaterEqual(math.dist(at, q), zn.GAPS[tuple(sorted((group, g)))] - 1e-6)
            taken.append((at, group))

    def test_too_small_or_full(self):
        self.assertIsNone(zn.slot(zone(rect(0, 0, 0.10, 0.10), "preferred", "shaft"), "drains", (0, 0)))
        small = zone(rect(0, 0, 0.20, 0.20), "preferred", "shaft")
        at = zn.slot(small, "drains", (0, 0))
        self.assertIsNone(zn.slot(small, "drains", (0, 0), [(at, "drains")]))

    def test_where_it_may_not_be(self):
        z = zone(rect(0, 0, 1, 1), "preferred", "shaft")
        at = zn.slot(z, "water", (0, 0), (), lambda p: rt.FORBIDDEN if p[0] < 0.5 else 0.0)
        self.assertGreaterEqual(at[0], 0.5)
        self.assertIsNone(zn.slot(z, "water", (0, 0), (), lambda p: rt.FORBIDDEN))


class Courettes(unittest.TestCase):

    def test_sizes(self):
        self.assertEqual(zn.sizes([0.11, 0.051, 0.065, 0.05]), [(0.55, 0.25), (0.35, 0.35)])
        self.assertEqual(zn.sizes([0.11]), [(0.25, 0.25)])
        self.assertEqual(zn.sizes([]), [])

    def test_what_is_reserved_holds_its_pipes(self):
        for along, deep in zn.sizes([0.11, 0.051, 0.065, 0.05]):
            z, taken = zone(rect(0, 0, along, deep), "preferred", "shaft"), []
            for group in ("drains", "water", "water", "water"):
                at = zn.slot(z, group, (0.0, 0.0), taken)
                self.assertIsNotNone(at, (along, deep, taken))
                taken.append((at, group))

    def place(self, met=None, within=None, along=0.5, deep=0.25, towards=(((0.6, 0.0),),)):
        room = box(0, 0, 3, 2.5)
        return zn.place([room], within or {0: room, 1: room}, met or {}, along, deep, towards)

    def test_the_corner_nearest_the_wc(self):
        best = self.place()[0]
        self.assertTrue(best.fits)
        self.assertLess(max(x for x, _y in best.outline), 0.51)
        self.assertLess(max(y for _x, y in best.outline), 0.51)

    def test_not_where_a_door_is(self):
        best = self.place({1: [(box(-0.2, -0.2, 0.9, 0.9), "door", 40.0, True)]})[0]
        self.assertTrue(best.fits)
        self.assertGreater(min(math.dist(p, (0, 0)) for p in best.outline), 1.0)

    def test_what_is_in_its_way_and_how_much(self):
        narrow = box(0, 0, 3, 0.20)
        best = self.place(within={0: narrow, 1: box(0, 0, 3, 2.5)})[0]
        self.assertFalse(best.fits)
        self.assertEqual([(k, what, round(m, 2)) for k, what, m in best.hits], [(0, "wall", 0.05)])

    def test_through_a_room_is_told_and_no_hindrance(self):
        best = self.place({0: [(box(-1, -1, 4, 4), "Quarto", 6.0, False)]})[0]
        self.assertTrue(best.fits)
        self.assertEqual(best.through, [(0, "Quarto")])


class Ways(unittest.TestCase):

    def test_no_zone_nothing_changes(self):
        self.assertEqual(shape(lay()), shape(lay([zone(rect(50, 50, 51, 51), "allowed")])))
        self.assertEqual(codes(lay()), [])

    def test_no_water_through_a_forbidden_zone(self):
        shut = box(3.4, -0.5, 5.2, 2.75)
        self.assertGreater(in_plan(lay(), ("cold", "hot"), shut), 1.0)
        plan = lay([zone(list(shut.exterior.coords[:-1]), groups=("water",), low=0.0, high=3.0)])
        self.assertLess(in_plan(plan, ("cold", "hot"), shut), 1e-6)
        self.assertEqual(codes(plan), [])
        served = {g for r in plan.runs if r.system == "cold" for g in r.rooms}
        self.assertEqual(served, {"a", "b", "k"})

    def test_all_shut_is_told_and_not_drawn(self):
        plan = lay([zone(rect(3.4, -30, 5.2, 30), low=0.0, high=3.0, groups=("water",))])
        self.assertIn("no_way", codes(plan))
        self.assertLess(in_plan(plan, ("cold", "hot"), box(3.4, -30, 5.2, 30)), 1e-6)

    def test_reserved_for_the_gas_no_water_goes_in(self):
        plan = lay([zone(rect(3.4, -0.5, 5.2, 2.75), "reserved", groups=("gas",), low=0.0, high=3.0)])
        self.assertLess(in_plan(plan, ("cold", "hot"), box(3.4, -0.5, 5.2, 2.75)), 1e-6)

    def test_a_conditioned_zone_is_gone_round_or_told(self):
        small = lay([zone(rect(3.4, -0.5, 5.2, 2.75), "conditioned", low=0.0, high=3.0, groups=("water",))])
        self.assertLess(in_plan(small, ("cold", "hot"), box(3.4, -0.5, 5.2, 2.75)), 1e-6)
        wide = lay([zone(rect(3.4, -30, 5.2, 30), "conditioned", low=0.0, high=3.0, groups=("water",))])
        self.assertIn("in_conditioned", codes(wide))
        self.assertNotIn("no_way", codes(wide))

    def test_a_preferred_zone_is_followed(self):
        liked = box(-0.5, 1.2, 11.0, 2.0)
        self.assertLess(in_plan(lay(), ("cold",), liked), 2.0)
        plan = lay([zone(list(liked.exterior.coords[:-1]), "preferred", "corridor", low=2.0, high=3.0)])
        self.assertGreater(in_plan(plan, ("cold",), liked), 5.0)

    def test_allowed_lifts_the_programs_own_reluctance(self):
        hall = box(3.2, -0.4, 5.5, 1.0)                 # (0.748: where the pipe goes straight on from one room to the other)
        dear = [(hall, "living")]
        self.assertLess(in_plan(lay(zones=dear), ("cold",), hall), in_plan(lay(), ("cold",), hall) - 0.5)
        plan = lay([zone(list(hall.exterior.coords[:-1]), "allowed", low=0.0, high=3.0)], zones=dear)
        self.assertAlmostEqual(in_plan(plan, ("cold",), hall), in_plan(lay(), ("cold",), hall), 1)

    def test_the_water_goes_through_the_place_it_has_to(self):
        for spot in (rect(2.0, 4.0, 2.4, 4.4), rect(4.4, 3.6, 4.8, 4.0), rect(-2.0, 1.0, -1.6, 1.4)):
            with self.subTest(spot[0]):
                must = zone(spot, "must", "via", low=0.0, high=3.0, groups=("water",))
                plan = lay([must])
                self.assertEqual(codes(plan), [])
                self.assertGreater(in_plan(plan, ("cold",), box(*spot[0], *spot[2])), 0.05)
                self.assertEqual({g for r in plan.runs if r.system == "cold" for g in r.rooms}, {"a", "b", "k"})

    def test_two_places_one_after_the_other(self):
        tech = [zone(rect(2.0, 4.0, 2.4, 4.4), "must", "via", low=0.0, high=3.0, groups=("water",), key="one", name="1"),
                zone(rect(4.4, 5.0, 4.8, 5.4), "must", "via", low=0.0, high=3.0, groups=("water",), key="two", name="2")]
        plan = lay(tech)
        self.assertEqual(codes(plan), [])

    def test_the_drains_go_through_the_place_they_have_to(self):
        spot = rect(11.0, 4.0, 11.6, 4.6)
        plan = lay([zone(spot, "must", "via", low=-2.0, high=-0.05, groups=("drains",))])
        runs = [r for r in plan.runs if r.kind == "collector"]
        self.assertEqual(codes(plan), [])
        out = next(r for r in runs if r.into is None)
        self.assertGreater(LineString([p[:2] for p in out.points]).intersection(box(*spot[0], *spot[2])).length, 0.1)
        for run in runs:                                # (falling all the way, and nothing joins it past there)
            for a, b in zip(run.points, run.points[1:]):
                self.assertAlmostEqual((a[2] - b[2]) / math.dist(a[:2], b[:2]), pl.SLOPE, 6)


class InCourettes(unittest.TestCase):

    SHAFT = rect(3.1, 0.0, 3.65, 0.25)

    def shaft(self, outline=None, **how):
        return zone(outline or self.SHAFT, "preferred", "shaft", -2.0, 7.0, how.pop("groups", ("water", "drains")), "Courette 1", "c", **how)

    def test_the_stack_and_the_risers_go_up_in_it(self):
        z = self.shaft()
        plan = lay([z])
        self.assertEqual(codes(plan), [])
        stack = plan.stacks[plan.stack_of["a"]]
        self.assertEqual((stack.shaft, plan.stack_of["a"]), ("c", plan.stack_of["b"]))
        self.assertTrue(z.polygon.contains(Point(stack.at)))
        up = {(r.system, tuple(round(v, 4) for v in a[:2])) for r in plan.runs if r.system in ("cold", "hot") and r.kind != "entry" for a, b in zip(r.points, r.points[1:])
              if math.dist(a[:2], b[:2]) < 1e-6 and abs(a[2] - b[2]) > 1.5}
        self.assertEqual({s for s, _p in up}, {"cold", "hot"})
        spots = [("drains", stack.at)] + [("water", p) for _s, p in sorted(up)]
        for i, (g, p) in enumerate(spots):
            self.assertTrue(z.polygon.contains(Point(p)), (g, p))
            for h, q in spots[i + 1:]:
                self.assertGreaterEqual(math.dist(p, q), zn.GAPS[tuple(sorted((g, h)))] - 1e-3)
        self.assertEqual({g for r in plan.runs if r.system == "cold" for g in r.rooms}, {"a", "b", "k"})

    def test_rooms_beside_each_other_share_it(self):
        two = [bath("a", 0, 0, 0), bath("b", 1, 0, 0), bath("c", 0, 3.8, 0), bath("d", 1, 3.8, 0), kitchen()]
        plan = lay([self.shaft()], rooms=two)
        self.assertEqual(len({plan.stack_of[r] for r in "abcd"}), 1)
        self.assertEqual(codes(plan), [])

    def test_a_room_of_the_lowest_storey_alone_needs_none(self):
        near = lay([self.shaft(rect(5.4, 2.7, 5.95, 2.95))], rooms=[kitchen()])
        self.assertFalse(any(s.shaft for s in near.stacks))
        self.assertEqual(codes(near), [])

    def test_the_water_that_comes_in_beside_it_goes_up_in_it(self):
        z = self.shaft(rect(0.0, 0.0, 0.25, 0.6))
        plan = lay([z])
        up = [a[:2] for r in plan.runs if r.system == "cold" for a, b in zip(r.points, r.points[1:]) if math.dist(a[:2], b[:2]) < 1e-6 and b[2] - a[2] > 2.5]
        self.assertEqual(len(up), 1)
        self.assertTrue(z.polygon.contains(Point(up[0])))

    def test_too_far_is_left_and_told(self):
        z = self.shaft(rect(14.0, 8.0, 14.6, 8.3))
        plan = lay([z])
        self.assertFalse(any(s.shaft for s in plan.stacks))
        self.assertEqual([d["zone"] for c, d in plan.notes if c == "no_use"], ["Courette 1"])

    def test_too_small_is_left_and_told(self):
        plan = lay([self.shaft(rect(3.1, 0.0, 3.2, 0.1))])
        self.assertFalse(any(s.shaft for s in plan.stacks))
        self.assertIn("off_shaft", codes(plan))

    def test_one_of_a_single_storey_is_no_way_up(self):
        z = zone(self.SHAFT, "preferred", "shaft", 3.0, 6.0, ("water", "drains"), "Courette 1", "c")
        self.assertFalse(any(s.shaft for s in lay([z]).stacks))

    def test_one_for_the_electricity_is_not_the_drains(self):
        plan = lay([self.shaft(groups=("power", "telecom"))])
        self.assertFalse(any(s.shaft for s in plan.stacks))
        self.assertEqual([c for c in codes(plan) if c in ("off_shaft", "no_use")], [])

    def test_no_stack_in_a_forbidden_zone(self):
        corner = box(-0.1, -0.1, 0.8, 0.8)
        self.assertTrue(corner.contains(Point(lay().stacks[0].at)))
        plan = lay([zone(list(corner.exterior.coords[:-1]), low=0.0, high=6.0)])
        self.assertFalse(any(corner.contains(Point(s.at)) for s in plan.stacks))

    def test_the_same_twice(self):
        self.assertEqual(shape(lay([self.shaft()])), shape(lay([self.shaft()])))

    def test_one_pipe_of_a_network_in_it_for_all(self):
        """(found by trying blocks at random: each group of rooms put its own beside the others, and the pipes to them crossed)"""
        two = [bath("a", 0, 0, 0), bath("b", 1, 0, 0), bath("c", 0, 3.8, 0), bath("d", 1, 3.8, 0), kitchen()]
        plan = lay([self.shaft()], rooms=two)
        for system in ("cold", "hot"):
            up = {tuple(round(v, 4) for v in a[:2]) for r in plan.runs if r.system == system and r.kind != "entry" for a, b in zip(r.points, r.points[1:])
                  if math.dist(a[:2], b[:2]) < 1e-6 and abs(a[2] - b[2]) > 1.5}
            self.assertEqual(len(up), 1, (system, up))

    def test_the_room_under_goes_where_the_one_over_it_does(self):
        """(found on a dwelling: the ground's kitchen kept a stack of its own, that went up through the kitchen over it)"""
        def sink(key, storey, more=()):
            return pl.Room(key, key, storey, rect(3.8, 0, 7.0, 3), "cozinha",
                           [pl.Fixture(key + "sink", (6.0, 0.0), (0.0, 1.0), frozenset(WASH), "kitchen_sink"), *more])
        heater = pl.Fixture("heater", (4.4, 0.0), (0.0, 1.0), frozenset({"cold", "hot"}), "water_heater", True)
        plan = lay([self.shaft(rect(0.0, 0.0, 0.3, 0.35))], rooms=[bath("a", 0, 0, 0), bath("b", 1, 0, 0), sink("c", 0, [heater]), sink("d", 1)])
        of = {r: plan.stacks[k].shaft for r, k in plan.stack_of.items()}
        self.assertEqual((of["a"], of["b"], of["c"]), ("c", "c", of["d"]))
        self.assertEqual(codes(plan), [])

    def test_the_corner_shared_by_two_rooms(self):
        """The nearest to the drains of both, not to those of one of them."""
        one, both = self.near([[(0.6, 0.0)]]), self.near([[(0.6, 0.0)], [(2.9, 0.0)], [(2.9, 0.4)]])
        self.assertLess(one, 1.0)
        self.assertGreater(both, 2.0)

    def near(self, towards):
        room = box(0, 0, 3, 2.5)
        best = zn.place([room], {0: room, 1: room}, {}, 0.5, 0.25, towards)[0]
        return sum(x for x, _y in best.outline) / len(best.outline)

    def test_the_stack_keeps_off_the_water_along_the_wall(self):
        """A courette drawn by hand in the bathroom's corner, before its fixtures' wall."""
        plan = lay([self.shaft(rect(2.4, 0.0, 2.85, 0.4))], rooms=[bath("a", 0, 0, 0), bath("b", 1, 0, 0), kitchen()])
        self.assertEqual([s.shaft for s in plan.stacks if "a" in s.rooms], ["c"])
        Blocks.off_the_water(self, plan, next(s for s in plan.stacks if s.shaft), 3.0)

    def test_a_place_is_neat_in_the_buildings_own_axes(self):
        a = math.radians(30)
        x, y = pl._neat((6.545007 * math.cos(a) - 0.15505 * math.sin(a), 6.545007 * math.sin(a) + 0.15505 * math.cos(a)), a)
        self.assertAlmostEqual(x * math.cos(a) + y * math.sin(a), 6.5450, 12)
        self.assertIsNone(pl._neat(None, a))

    def test_how_a_pipe_goes_on(self):
        line = [(1.0, 0.0), (3.0, 0.0)]
        for p, off in (((0.8, 0.0), 0.0), ((3.2, 0.0), 0.0), ((0.8, 0.05), 0.5), ((1.0, 0.3), 0.0), ((2.0, 0.3), 1.0)):
            self.assertEqual(pl._off(p, line), off, p)
        free = rt.Storey([], [], 0.0, [])
        self.assertEqual(pl._up_to((0.8, 0.0), line, free), [(3.0, 0.0), (0.8, 0.0)])
        self.assertEqual(pl._up_to((3.0, 0.0), line, free), [(1.0, 0.0), (3.0, 0.0)])
        self.assertIsNone(pl._up_to((0.8, 0.05), line, free))
        self.assertIsNone(pl._up_to((5.0, 0.0), line, free))


class Blocks(unittest.TestCase):
    """Blocks of several bays and storeys, turned, with courettes and zones: nothing in them that there is not without zones (tests/test_mep_water.Blocks)."""

    def check(self, seed):
        from test_mep_water import block
        rnd = random.Random(seed)
        storeys, turn, bays = rnd.choice((2, 3, 4)), rnd.choice((0, 30, 47, 90)), rnd.choice((1, 2, 3))
        rooms, floors, entry, discharge = block(bays=bays, storeys=storeys, heater=rnd.randrange(storeys), degrees=turn)     # (0.747: a middle one too)
        a, top, tech = math.radians(turn), 3.0 * storeys + 1, []

        def add(key, x0, y0, x1, y1, *more):
            out = [(x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)) for x, y in rect(x0, y0, x1, y1)]
            tech.append(zone(out, *more, name=key, key=key))
        for i in range(bays):
            for side, x, y in (("a", 8.0 * i + 2.4, 0.1), ("b", 8.0 * i + 0.1, 7.45)):
                if rnd.random() < 0.7:
                    add("C%s%d" % (side, i), x, y, x + 0.45, y + 0.4, "preferred", "shaft", -2.0, top, ("water", "drains"))
        for i in range(rnd.randrange(0, 3)):
            x, y, s = rnd.uniform(0, 8 * bays - 2), rnd.uniform(2.9, 5.0), rnd.randrange(storeys)
            add("Z%d" % i, x, y, x + rnd.uniform(0.3, 2.5), y + rnd.uniform(0.3, 1.8), rnd.choice(("forbidden", "conditioned", "preferred")),
                "other", 3.0 * s, 3.0 * s + 3.0)
        plan = pl.layout(rooms, [replace(f, tech=tuple(tech)) for f in floors], entry=entry, discharge=discharge)
        lost = {r for c, d in plan.notes if c == "no_way" for r in d["rooms"]}
        self.assertEqual({r.id for r in rooms} - {g for r in plan.runs if r.system == "cold" for g in r.rooms} - lost, set())
        mains = [(r, LineString([p[:2] for p in r.points])) for r in plan.runs if r.system in ("cold", "hot") and r.kind == "main" and len(r.points) > 1]
        for i, (one, line) in enumerate(mains):
            self.assertTrue(line.is_simple, one)
            for other, way in mains[i + 1:]:
                if one.system == other.system and abs(one.points[-1][2] - other.points[-1][2]) < 0.05:
                    meet = line.intersection(way)
                    if not meet.is_empty:               # (only where one of the two starts, or ends on a riser)
                        self.assertLess(min(meet.hausdorff_distance(Point(p[:2])) for r in (one, other) for p in (r.points[0], r.points[-1])), 1e-3, (one, other))
        for one in plan.runs:
            for other, way in mains:
                if one.kind == "riser" and (one.system, other.system) == ("cold", "hot")                         and min(p[2] for p in one.points) < other.points[0][2] < max(p[2] for p in one.points):
                    self.assertGreater(way.distance(Point(one.points[0][:2])), 0.045, (one, other))
        for i, s in enumerate(plan.stacks):
            for q in plan.stacks[i + 1:]:
                self.assertFalse(s.shaft and s.shaft == q.shaft, (s, q))
            self.off_the_water(plan, s, floors[s.top].z)
        return plan

    def off_the_water(self, plan, stack, top):
        """(found by trying them: a stack stood in the courette on the very line of the water along the wall)"""
        for r in plan.runs:
            for a, b in zip(r.points, r.points[1:]):
                if r.system in ("cold", "hot") and min(a[2], b[2]) <= top and max(a[2], b[2]) >= 0.0:
                    way = LineString([a[:2], b[:2]]) if math.dist(a[:2], b[:2]) > 1e-6 else Point(a[:2])
                    self.assertGreater(way.distance(Point(stack.at)), 0.075, (stack, r))

    def test_with_courettes(self):
        used = 0
        for seed in range(9):
            with self.subTest(seed=seed):
                used += sum(bool(s.shaft) for s in self.check(seed).stacks)
        self.assertGreater(used, 9)

    def test_with_courettes_more(self):
        for seed in range(9, 18):
            with self.subTest(seed=seed):
                self.check(seed)


if __name__ == "__main__":
    unittest.main()