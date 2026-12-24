"""0.748 — AutoMEP's water going straight on from one room to the next: a pipe leaves another by its end, in one line with it, instead of by a
tee, a few centimetres to a side and back (arqbim/core/mep/routes.py, plumbing.py; arqbim/model/mep_water.py, mep_patch.py)."""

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

import test_mep_middle as middle  # noqa: E402
from arqbim.core.mep import options, plumbing as pl  # noqa: E402
from arqbim.core.mep import routes as rt  # noqa: E402
from arqbim.model import bim, mep_water as mw  # noqa: E402
from arqbim.model.document import IfcCommand  # noqa: E402

SIDES, BATH = middle.SIDES, tuple(kind for _x, kind in middle.FOUR[:3])


def unit(a, b):
    d = np.asarray(b[:2], float) - np.asarray(a[:2], float)
    return d / max(float(np.linalg.norm(d)), 1e-9)


def aside(plan):
    """The runs of water that leave the line they were on and come back to it with nothing there to go round: [(run, where)]."""
    out = []
    for run in plan.runs:
        if run.system not in ("cold", "hot") or run.kind != "main" or run.start[0] not in ("tee", "join", "head"):
            continue
        before, legs = plan.runs[run.start[1]], list(zip(run.points, run.points[1:]))
        if before.kind == "main":
            p = run.points[0]
            a, b = next((a, b) for a, b in zip(before.points, before.points[1:]) if LineString([a[:2], b[:2]]).distance(Point(p[:2])) < 1e-6)
            legs = [(b, a) if float(np.dot(unit(a, b), unit(*legs[-1]))) < 0 else (a, b)] + legs
        for i, one in enumerate(legs):
            for other in legs[i + 2:]:
                line = LineString([one[0][:2], (np.asarray(one[0][:2]) + unit(*one) * 100).tolist()])
                if float(np.dot(unit(*one), unit(*other))) < 0.999 or max(line.distance(Point(p[:2])) for p in other) > 0.01:
                    continue
                gap = LineString([one[1][:2], other[0][:2]])
                there = [s.at for s in plan.stacks] + [r.points[0][:2] for r in plan.runs if r.kind == "riser"]
                if min((gap.distance(Point(p)) for p in there), default=9.0) > 0.16:
                    out.append((run, one[1][:2]))
    return out


class Way(unittest.TestCase):
    """One way from what is laid, on a storey with nothing in it."""

    def way(self, goal, ahead, boxes=(), taken=(), onward=(1.0, 0.0), degrees=0.0, b=(2.0, 0.0)):
        a = math.radians(degrees)
        turn = lambda p: (p[0] * math.cos(a) - p[1] * math.sin(a), p[0] * math.sin(a) + p[1] * math.cos(a))     # noqa: E731
        laid = [rt.Laid(turn((0.0, 0.0)), turn(b), [], 7, ahead=dict(ahead))]
        found = rt.way(rt.Storey([[turn(p) for p in box] for box in boxes], [], a, []), turn(goal), laid, None, None, np.array(turn(onward)), 0.12,
                       [(turn(p), turn(q)) for p, q in taken])
        points = [(p[0] * math.cos(a) + p[1] * math.sin(a), p[1] * math.cos(a) - p[0] * math.sin(a)) for p in found.points]
        return found, [(round(x, 4) + 0.0, round(y, 4) + 0.0) for x, y in points]

    def test_straight_on(self):
        for degrees in (0.0, 30.0, 90.0):
            found, points = self.way((6.0, 0.0), {"b": (0.12, True)}, degrees=degrees)
            self.assertEqual(points, [(2.0, 0.0), (6.0, 0.0)])
            self.assertEqual((found.end, found.laid.key), ("b", 7))
            self.assertAlmostEqual(found.cost, 4.0, 6)      # (its length: no piece there)

    def test_when_its_end_is_not_free_by_a_tee_and_beside_it(self):
        found, points = self.way((6.0, 0.0), {})
        self.assertEqual(found.end, "")
        self.assertGreater(len(points), 3)
        self.assertGreater(found.cost, 6.0)

    def test_its_own_place_is_not_in_its_way(self):
        """(the pipe of the room it is of is among those there will be along the walls)"""
        found, points = self.way((6.0, 0.0), {"b": (0.12, True)}, taken=[((0.0, 0.0), (2.0, 0.0))])
        self.assertEqual(points, [(2.0, 0.0), (6.0, 0.0)])
        found, points = self.way((6.0, 0.0), {"b": (0.12, True)}, taken=[((1.0, 0.0), (3.0, 0.0))])     # (another's, that goes on from there: it is)
        self.assertGreater(len(points), 2)

    def test_from_its_start_the_other_way(self):
        found, points = self.way((-4.0, 0.0), {"a": (0.12, True)}, onward=(-1.0, 0.0))
        self.assertEqual((found.end, points), ("a", [(0.0, 0.0), (-4.0, 0.0)]))

    def test_it_may_turn_there_but_not_back(self):
        found, points = self.way((2.0, 3.0), {"b": (0.12, True)}, onward=(0.0, 1.0))
        self.assertEqual((found.end, points), ("b", [(2.0, 0.0), (2.0, 3.0)]))
        self.assertAlmostEqual(found.cost, 3.0 + rt.BEND, 6)
        found, points = self.way((-4.0, 0.0), {"b": (0.12, True)}, onward=(-1.0, 0.0))
        self.assertNotEqual(points[:2], [(2.0, 0.0), (0.0, 0.0)])

    def test_where_an_upright_pipe_goes_on_it_does_not_turn(self):
        """(there is no tee for that) — it goes far enough past it first"""
        found, points = self.way((2.0, 3.0), {"b": (0.32, False)}, onward=(0.0, 1.0))
        self.assertEqual(found.end, "")
        found, points = self.way((2.6, 3.0), {"b": (0.32, False)}, onward=(0.0, 1.0))
        self.assertEqual((found.end, points), ("b", [(2.0, 0.0), (2.6, 0.0), (2.6, 3.0)]))
        found, points = self.way((2.2, 3.0), {"b": (0.32, False)}, onward=(0.0, 1.0))
        self.assertNotEqual(points[:2], [(2.0, 0.0), (2.2, 0.0)])

    def test_round_what_is_there_and_back_to_the_line(self):
        for degrees in (0.0, 47.0):
            found, points = self.way((6.0, 0.0), {"b": (0.12, True)}, [[(3.0, -0.1), (3.2, -0.1), (3.2, 0.1), (3.0, 0.1)]], degrees=degrees)
            self.assertEqual(found.end, "b")
            self.assertEqual([p for p in points if abs(p[1]) < 1e-3], [(2.0, 0.0), (3.0, 0.0), (3.2, 0.0), (6.0, 0.0)])
            self.assertEqual(len(points), 6)
            self.assertLess(max(abs(y) for _x, y in points), 0.13)

    def test_askew_it_is_not_gone_on_from(self):
        found, _points = self.way((6.0, 0.3), {"b": (0.12, True)}, b=(2.0, 0.1))
        self.assertEqual(found.end, "")

    def test_the_turn_into_what_follows_is_a_bend_too(self):
        cost = lambda onward: rt.way(rt.Storey(), (4.0, 3.0), (), (4.0, 0.0), None, onward).cost       # noqa: E731
        self.assertAlmostEqual(cost((0.0, 1.0)), 3.0 + rt.BEND)
        self.assertAlmostEqual(cost((1.0, 0.0)), 3.0 + 2 * rt.BEND)


class Layout(unittest.TestCase):

    def lay(self, **how):
        plan = middle.Layout().check(**how)
        from test_mep_water import block
        self.rooms, self.floors = block(**how)[:2]
        return plan

    def test_nothing_steps_aside_and_back(self):
        for how in (dict(bays=1, storeys=1), dict(bays=3, storeys=1), dict(bays=2, storeys=2, degrees=30.0), dict(bays=3, storeys=3, degrees=47.0),
                    dict(bays=2, storeys=3, heater=2), dict(bays=2, storeys=4, heater=1, degrees=90.0)):
            with self.subTest(**how):
                plan = self.lay(**how)
                self.assertEqual(aside(plan), [])
                self.assertTrue([r for r in plan.runs if r.kind == "main" and r.start[0] == "join" and plan.runs[r.start[1]].kind == "main"]
                                or how["bays"] == 1)

    def test_every_pipe_lies_along_the_building(self):
        """(where the water came in, ten centimetres from the line of the first room's pipe, that one went askew to its far end)"""
        for degrees in (0.0, 30.0, 47.0):
            plan, a = self.lay(bays=2, storeys=2, degrees=degrees), math.radians(degrees)
            for run in plan.runs:
                if run.system in ("cold", "hot"):
                    for p, q in zip(run.points, run.points[1:]):
                        if math.dist(p[:2], q[:2]) > 1e-6:
                            along = float(np.dot(unit(p, q), (math.cos(a), math.sin(a))))
                            self.assertLess(min(abs(along), 1.0 - abs(along)), 1e-6, run)

    def test_past_an_upright_pipe_that_one_leaves_by_a_tee(self):
        plan = self.lay(bays=2, storeys=3)
        past = [(r, plan.runs[r.start[1]]) for r in plan.runs if r.kind == "riser" and r.start[0] == "tee" and plan.runs[r.start[1]].kind == "main"]
        self.assertTrue(past)
        for riser, main in past:
            at = riser.points[0]
            self.assertLess(LineString([p[:2] for p in main.points]).distance(Point(at[:2])), 1e-6)
            self.assertGreaterEqual(min(math.dist(at, main.points[0]), math.dist(at, main.points[-1])), pl.AHEAD - 1e-6)      # (room for the tee)
            self.assertAlmostEqual(at[2], main.points[0][2])

    def test_each_end_is_gone_on_from_once(self):
        for how in (dict(bays=3, storeys=3, heater=1), dict(bays=3, storeys=2), dict(bays=2, storeys=4, heater=3, degrees=30.0)):
            plan = self.lay(**how)
            used = [r.start for r in plan.runs if r.start[0] in ("join", "head") and plan.runs[r.start[1]].kind == "main"]
            self.assertEqual(len(used), len(set(used)))
            for run in plan.runs:                       # (…and just there)
                if run.start[0] in ("join", "head") and plan.runs[run.start[1]].kind == "main":
                    self.assertLess(math.dist(run.points[0], plan.runs[run.start[1]].points[-1 if run.start[0] == "join" else 0]), 1e-6)

    def test_no_piece_is_counted_where_it_goes_straight_on(self):
        line = lambda *points: pl.Run("cold", [(*p, 2.4) for p in points], ("open",), 0, [], "main")            # noqa: E731
        plan = pl.Plan()
        plan.runs = [line((0, 0), (2, 0))]
        for start, points, pieces in ((("join", 0), ((2, 0), (5, 0)), 0), (("join", 0), ((2, 0), (2, 3)), 1), (("head", 0), ((0, 0), (-3, 0)), 0),
                                      (("tee", 0), ((1, 0), (1, 3)), 1), (("open",), ((9, 9), (9, 12)), 0)):
            run = line(*points)
            run.start = start
            self.assertEqual(options._joined(plan, run), pieces, (start, points))

    def test_the_way_in_is_set_on_the_line(self):
        line, out = [(0.4, 0.2), (3.0, 0.2)], (0.4, -0.5)
        self.assertEqual(pl._squared([(*out, 0.6), (0.4, 0.1, 0.6), (0.4, 0.1, 2.4)], [line]), [(*out, 0.6), (0.4, 0.2, 0.6), (0.4, 0.2, 2.4)])
        self.assertEqual(pl._squared([(*out, 0.6), (0.5, 0.1, 0.6)], [line]), [(*out, 0.6), (0.5, 0.1, 0.6)])                  # (not square to it)
        self.assertEqual(pl._squared([(*out, 0.6), (0.4, 0.05, 0.6)], [line]), [(*out, 0.6), (0.4, 0.05, 0.6)])                # (too far: a way of its own)
        self.assertEqual(pl._squared([(0.4, 0.1, 0.0), (0.4, 0.1, 2.4)], [line]), [(0.4, 0.1, 0.0), (0.4, 0.1, 2.4)])          # (it only comes up)


class NextRoom(middle.House):
    """The heater in the kitchen of the lower of two storeys, the bathroom beside it, a stack against the wall between the two."""

    HEATER, STOREYS, DEGREES, ZONES = 0, 2, 0, False

    def level(self, system, storey=0):
        """[(a, b)] of the pipes of a system that lie level under a storey's ceiling."""
        ifc, out = self.doc.ifc, []
        for g in self.segments():
            a, b, _z = ifc.segment_params(g)
            if ifc.system_of(g) == system and ifc.storey_of(g) == self.levels[storey][0] and abs(a[2] - b[2]) < 1e-3 and a[2] > self.levels[storey][2] + 2.0:
                out.append((a, b))
        return out

    def stack(self):
        ifc = self.doc.ifc
        return next(ifc.segment_params(g)[0][:2] for g in self.segments() if ifc.system_of(g) in ("sewage", "waste")
                    and np.linalg.norm(np.subtract(*ifc.segment_params(g)[:2])[:2]) < 1e-6 and abs(np.subtract(*ifc.segment_params(g)[:2])[2]) > 1.0)

    def test_nothing_wrong(self):
        self.whole()

    def test_off_its_line_only_round_the_stack(self):
        stack, ways = self.stack(), self.level("hot")
        lines = [round(float(a[1]), 2) for a, b in ways if abs(a[1] - b[1]) < 1e-3 for _n in range(int(100 * abs(b[0] - a[0])))]
        line = max(set(lines), key=lines.count)
        off = [p for a, b in ways for p in (a, b) if abs(float(p[1]) - line) > 0.01]
        self.assertTrue(off)
        for p in off:
            self.assertLess(abs(float(p[0] - stack[0])), 0.16)

    def test_the_kitchens_pipe_goes_on_from_its_start_too(self):
        """(the heater's: the bathroom's begins where it does and goes the other way, joined to it)"""
        ifc = self.doc.ifc
        shared = 0
        for g in self.segments():
            if ifc.system_of(g) == "hot":
                start = ifc.ports(g)[0]
                other = ifc.connected(start)
                owner = ifc.owner_of(other) if other is not None else None
                if owner is not None and owner.is_a("IfcPipeSegment") and other == ifc.ports(owner.GlobalId)[0]:
                    ways = [unit(*ifc.segment_params(x)[:2]) for x in (g, owner.GlobalId)]
                    self.assertLess(float(np.dot(*ways)), -0.999)
                    self.assertLess(float(np.linalg.norm(ifc._placement_si(start)[:3, 3] - ifc._placement_si(other)[:3, 3])), 1e-6)
                    shared += 1
        self.assertEqual(shared, 2)                         # (the one joint, from each of its sides)

    def test_again_changes_nothing(self):
        was = self.segments()
        self.run_("doc.mep.water.generate", **SIDES)
        self.assertEqual(self.segments(), was)

    def test_the_bathrooms_go_and_come_back(self):
        """(the kitchen's pipe is cut at its last fixture on that side, and given its start back when they are there again: it stays)"""
        level = lambda: sorted((tuple(np.round(a, 2).tolist()), tuple(np.round(b, 2).tolist())) for a, b in self.level("hot"))     # noqa: E731
        for storeys, kinds in (((0,), BATH), ((0, 1), BATH[1:]), ((0, 1), BATH)):
            with self.subTest(storeys=storeys, kinds=kinds):
                first, ids = level(), dict(self.ids)
                back = [f for f in middle.FOUR if f[1] in kinds]
                try:
                    bim.delete(self.doc, [self.ids[k, kind] for k in storeys for kind in kinds])
                    self.run_("doc.mep.water.generate", **SIDES)
                    self.assertEqual([f["text"] for f in self.run_("doc.mep.connectivity")["findings"]], [])
                    self.assertNotEqual(level(), first)
                    was = self.segments()
                    for k in storeys:
                        self.put(k, back)
                    self.run_("doc.mep.water.generate", **SIDES)
                    self.whole()
                    self.assertTrue(self.segments() & was)          # (it was not all made again)
                    self.assertEqual(level(), first)
                finally:
                    type(self).ids = ids
                    self.tearDown()

    def test_a_pipe_turned_round_was_not_moved_by_hand(self):
        """(a fixture's own that now feeds the pipe it left starts from its other end: its network was taken for one changed by hand)"""
        ifc = self.doc.ifc
        guid = max((g for g in self.segments() if ifc.system_of(g) == "hot"), key=lambda g: float(np.linalg.norm(np.subtract(*ifc.segment_params(g)[:2]))))
        stamp = mw.stamp_of(ifc, ifc.by_guid(guid))
        self.assertFalse(mw._moved(ifc, guid, stamp))
        a, b, _z = ifc.segment_params(guid)
        self.doc.execute(IfcCommand("virar", lambda i: i.turn_segment(guid), changed=[guid], plan=False))
        self.assertLess(float(np.linalg.norm(ifc.segment_params(guid)[0] - b)), 1e-6)
        self.assertFalse(mw._moved(ifc, guid, stamp))
        self.assertTrue(mw._moved(ifc, guid, dict(stamp, ax=[*stamp["ax"][:3], *(v + 0.05 for v in stamp["ax"][3:])])))

    def test_it_can_be_sized(self):
        data = self.run_("doc.mep.size")
        self.assertTrue(any("6 equipamento(s)" in line for line in data["lines"]), data["lines"])
        self.whole()


class NextRoomTurned(NextRoom):
    DEGREES = 30

    def test_off_its_line_only_round_the_stack(self):
        pass                                                # (measured along the axes: only in the one that is square to them)


if __name__ == "__main__":
    unittest.main()