"""0.723 — AutoMEP's water and drainage of a whole building: the layout by itself (arqbim/core/mep/plumbing.py, routes.py,
entries.py) and on a project (arqbim/model/mep_water.py, mep_water_commands.py) — every fixture joined, the drains
falling, nothing doubled when run again, what the architect locked, moved or drew left alone, and what was not said told
instead of made up."""

import math
import os
import sys
import tempfile
import unittest

import numpy as np
from shapely.geometry import LineString, Point, box

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim import i18n  # noqa: E402
from arqbim.core.automation import native  # noqa: E402
from arqbim.core.mep import entries, texts  # noqa: E402
from arqbim.core.mep import plumbing as pl  # noqa: E402
from arqbim.core.mep import routes as rt  # noqa: E402
from arqbim.i18n import t  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import automation, bim, commands, mep, water_calc  # noqa: E402
from arqbim.model import mep_water as mw  # noqa: E402
from arqbim.model.document import Document  # noqa: E402

SIDES = {"water_side": "down", "sewer_side": "down"}


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def bath(key, storey, x, y):
    all_ = {"wc": ("cold", "sewage"), "basin": ("cold", "hot", "waste"), "shower": ("cold", "hot", "waste")}
    fixtures = [pl.Fixture(key + kind, (x + dx, y), (0.0, 1.0), frozenset(all_[kind]), kind)
                for dx, kind in ((0.6, "wc"), (1.6, "basin"), (2.5, "shower"))]
    return pl.Room(key, key, storey, rect(x, y, x + 3, y + 2.5), "sanitario", fixtures)


def kitchen():
    fixtures = [pl.Fixture("sink", (8, 3), (0.0, -1.0), frozenset({"cold", "hot", "waste"}), "kitchen_sink"),
                pl.Fixture("heater", (6.6, 3), (0.0, -1.0), frozenset({"cold", "hot"}), "water_heater", True)]
    return pl.Room("k", "Cozinha", 0, rect(6, 0, 10, 3), "cozinha", fixtures)


def levels(boxes=(), zones=()):
    return [pl.Level(str(k), 3.0 * k, 3.0, rt.Storey(list(boxes), list(zones), 0.0, [])) for k in (0, 1)]


ENTRY = {"points": [(0.4, -0.5, 0.6), (0.4, 0.1, 0.6), (0.4, 0.1, 0.6)], "storey": 0}


def codes(plan):
    return [code for code, _data in plan.notes]


class Layout(unittest.TestCase):

    def test_one_stack_for_rooms_one_over_another(self):
        stacks, of = pl.stacks([bath("a", 0, 0, 0), bath("b", 1, 0, 0), kitchen()], levels())
        self.assertEqual(len(stacks), 2)
        self.assertEqual((of["a"], stacks[of["a"]].system), (of["b"], "sewage"))
        self.assertEqual(stacks[of["k"]].system, "waste")
        self.assertTrue(math.dist(stacks[of["a"]].at, (pl.STACK_IN, pl.STACK_IN)) < 1e-6)      # (the WC's corner)

    def test_a_stack_through_a_room_is_told(self):
        rooms = [bath("b", 1, 0, 0), pl.Room("s", "Sala", 0, rect(0, 0, 6, 5), "estar")]
        plan = pl.layout(rooms, levels(), ("drains",))
        self.assertIn(("through", {"stack": 0, "rooms": ["s"]}), plan.notes)

    def test_no_drain_through_a_door(self):
        room = pl.Room("k", "Cozinha", 0, rect(0, 0, 6, 3), "cozinha", [
            pl.Fixture("sink", (2.6, 0.0), (0.0, 1.0), frozenset({"cold", "waste"}), "kitchen_sink")])
        stacks, _of = pl.stacks([room], levels())
        self.assertLess(stacks[0].at[0], 1.0)                   # (the nearest corner…)
        floors = levels()
        floors[0].doors.append(box(0.8, -0.3, 1.7, 0.3))
        stacks, _of = pl.stacks([room], floors)
        self.assertGreater(stacks[0].at[0], 5.0)                # (…but for the door between)
        self.assertLess(stacks[0].at[1], 0.4)

    def test_a_room_above_its_air_goes_through_is_told(self):
        bedroom = pl.Room("q", "Quarto", 1, rect(6, 0, 10, 3), "quarto")
        plan = pl.layout([kitchen(), bedroom], levels(), ("drains",))
        self.assertIn(("through", {"stack": 0, "rooms": ["q"]}), plan.notes)

    def test_the_collectors_fall_all_the_way(self):
        rooms = [bath("a", 0, 0, 0), bath("b", 1, 0, 0), kitchen(), bath("c", 1, 5, 4)]
        plan = pl.layout(rooms, levels(), ("drains",), discharge={"at": (12.0, -1.0)})
        runs = [r for r in plan.runs if r.kind == "collector"]
        self.assertEqual(len(runs), len(plan.stacks))
        for run in runs:
            for a, b in zip(run.points, run.points[1:]):
                self.assertAlmostEqual((a[2] - b[2]) / math.dist(a[:2], b[:2]), pl.SLOPE, 6)
            if run.into is not None:                    # (it meets the other one where it is, at its height)
                end, into = run.points[-1], plan.runs[run.into].points
                gap = min(_gap(end, p, q) for p, q in zip(into, into[1:]))
                self.assertLess(gap, 1e-6)
        self.assertEqual([r.points[-1][2] for r in runs if r.into is None], [plan.discharge_z])
        self.assertLess(max(r.points[0][2] for r in runs), -pl.FOOT + 1e-9)

    def test_what_a_wc_drains_into_is_sewage(self):
        rooms = [kitchen(), bath("a", 0, 0, 0)]
        plan = pl.layout(rooms, levels(), ("drains",), discharge={"at": (12.0, 1.0)})
        out = next(r for r in plan.runs if r.into is None)
        self.assertEqual(plan.stacks[out.start[1]].system, "waste")         # (the kitchen's stack, the nearest…)
        self.assertEqual(out.system, "sewage")                              # (…but the bathroom's comes into it)

    def test_what_was_not_said_is_told_and_not_made(self):
        plan = pl.layout([bath("a", 0, 0, 0)], levels())
        self.assertEqual(codes(plan), ["no_discharge", "no_entry", "no_heater"])
        self.assertFalse([r for r in plan.runs if r.kind in ("collector", "entry") or r.system == "hot"])

    def test_the_water_gets_to_every_room(self):
        rooms = [bath("a", 0, 0, 0), bath("b", 1, 0, 0), kitchen(), bath("c", 1, 5, 4)]
        plan = pl.layout(rooms, levels(), entry=ENTRY, discharge={"at": (12.0, -1.0)})
        self.assertEqual(codes(plan), [])
        for system, wanted in (("cold", {"a", "b", "c", "k"}), ("hot", {"a", "b", "c", "k"})):
            self.assertEqual({g for r in plan.runs if r.system == system for g in r.rooms}, wanted)
        self.assertEqual(sum(1 for r in plan.runs if r.start == ("open",)), 2)      # (the entry; the heater's)
        for run in plan.runs:                                                       # (none on top of a stack)
            if run.system in ("cold", "hot"):
                for a, b in zip(run.points, run.points[1:]):
                    for stack in plan.stacks:
                        self.assertGreater(_flat(stack.at, a, b), 0.075)

    def test_the_same_building_gives_the_same_network(self):
        make = lambda: pl.layout([bath("a", 0, 0, 0), kitchen(), bath("c", 1, 5, 4)], levels(), entry=ENTRY,   # noqa
                                 discharge={"at": (12.0, -1.0)})
        one, other = make(), make()
        self.assertEqual([(r.system, r.points) for r in one.runs], [(r.system, r.points) for r in other.runs])

    def test_no_fixture_no_network(self):
        plan = pl.layout([pl.Room("q", "Quarto", 0, rect(0, 0, 4, 3), "quarto")], levels(), entry=ENTRY)
        self.assertEqual((plan.runs, plan.stacks), ([], []))


def _flat(p, a, b):
    p, a, b = (np.asarray(v, float)[:2] for v in (p, a, b))
    d = b - a
    k = min(max(float(np.dot(p - a, d)) / max(float(np.dot(d, d)), 1e-12), 0.0), 1.0)
    return float(np.linalg.norm(a + d * k - p))


def _gap(p, a, b):
    p, a, b = (np.asarray(v, float) for v in (p, a, b))
    d = b - a
    k = min(max(float(np.dot(p - a, d)) / max(float(np.dot(d, d)), 1e-12), 0.0), 1.0)
    return float(np.linalg.norm(a + d * k - p))


def block(bays=3, storeys=2, heater=0, degrees=0.0):
    """(rooms, levels, where the water comes in, where the drains leave) of a block turned by an angle: in each bay of
    each storey two bathrooms and a kitchen on the two sides of a corridor; one heater, on the storey said."""
    a = math.radians(degrees)
    c, s = math.cos(a), math.sin(a)

    def at(x, y):
        return x * c - y * s, x * s + y * c

    def room(key, k, x0, y0, x1, y1, use, fixtures):
        made = [pl.Fixture(key + kind, at(x, y), (-s * out, c * out), frozenset(asks), kind, kind == "water_heater")
                for kind, x, y, out, asks in fixtures]
        return pl.Room(key, key, k, [at(*p) for p in rect(x0, y0, x1, y1)], use, made)
    wash, rooms = {"cold", "hot", "waste"}, []
    for k in range(storeys):
        for i in range(bays):
            x, name = 8.0 * i, "{}{}".format(k, i)
            rooms.append(room("a" + name, k, x + .1, .1, x + 2.9, 2.9, "sanitario", [
                ("wc", x + .6, .1, 1, {"cold", "sewage"}), ("basin", x + 1.6, .1, 1, wash), ("shower", x + 2.4, .1, 1, wash)]))
            rooms.append(room("b" + name, k, x + .1, 5.1, x + 2.9, 7.9, "sanitario", [
                ("shower", x + .6, 7.9, -1, wash), ("basin", x + 1.4, 7.9, -1, wash), ("wc", x + 2.4, 7.9, -1, {"cold", "sewage"})]))
            sink = [("kitchen_sink", x + 6.0, 2.9, -1, wash)]
            rooms.append(room("k" + name, k, x + 3.1, .1, x + 7.9, 2.9, "cozinha", sink + (
                [("water_heater", x + 7.4, 2.9, -1, {"cold", "hot"})] if (k, i) == (heater, 0) else [])))
    corridor = at(1.0, 4.0)
    floors = [pl.Level(str(k), 3.0 * k, 3.0, rt.Storey([], [], a, [corridor])) for k in range(storeys)]
    entry = {"points": [(*at(.4, -.5), .6), (*at(.4, .1), .6), (*at(.4, .1), .6)], "storey": 0}
    return rooms, floors, entry, {"at": at(8.0 * bays + 1.0, 1.0)}


class Blocks(unittest.TestCase):
    """What a plan of several bays and storeys must never have."""

    def check(self, **how):
        rooms, floors, entry, discharge = block(**how)
        plan = pl.layout(rooms, floors, entry=entry, discharge=discharge)
        self.assertEqual([c for c in codes(plan) if c != "through"], [])
        level = [(r, LineString([p[:2] for p in r.points])) for r in plan.runs
                 if r.system in ("cold", "hot") and r.kind in ("main", "entry") and len(r.points) > 1]
        for i, (one, line) in enumerate(level):
            if one.kind == "main":
                self.assertTrue(line.is_simple, one)
            for other, way in level[i + 1:]:
                if one.system == other.system and abs(one.points[-1][2] - other.points[-1][2]) < 0.05:
                    meet = line.intersection(way)
                    if not meet.is_empty:               # (only where one of the two starts, or ends on a riser)
                        self.assertLess(min(meet.hausdorff_distance(Point(p[:2])) for r in (one, other) for p in
                                            (r.points[0], r.points[-1])), 1e-3, (one, other))
        for one in plan.runs:                           # (the hot water over the cold, never through its risers)
            if one.system == "cold" and one.kind == "riser":
                for other in plan.runs:
                    if other.system == "hot" and other.kind == "main" and min(p[2] for p in one.points) < \
                            other.points[0][2] < max(p[2] for p in one.points):
                        self.assertGreater(LineString([p[:2] for p in other.points]).distance(Point(one.points[0][:2])),
                                           0.045)
        return rooms, plan

    def test_two_storeys(self):
        self.check()

    def test_four_storeys(self):
        rooms, plan = self.check(storeys=4)
        self.assertEqual(sorted(len(s.rooms) for s in plan.stacks)[0], 4)       # (each stack all the way down)

    def test_at_an_angle(self):
        self.check(degrees=25.0)
        self.check(degrees=-38.0, bays=2)

    def test_the_heater_on_the_top_storey(self):
        self.check(heater=1, bays=1)

    def test_a_basins_drain_keeps_to_its_wall(self):
        rooms, plan = self.check()
        for room in rooms:
            stack = plan.stacks[plan.stack_of[room.id]]
            for f in room.fixtures:
                if f.drained:
                    out = (stack.at[0] - f.at[0]) * f.out[0] + (stack.at[1] - f.at[1]) * f.out[1]
                    self.assertLess(out, pl.AT_WALL)

    def test_the_names_do_not_change_it(self):
        rooms, floors, entry, discharge = block()
        one = pl.layout(rooms, floors, entry=entry, discharge=discharge)
        for n, room in enumerate(rooms):
            room.id = room.key = "{:03d}".format(997 * (n + 5) % 1000)
        other = pl.layout(rooms[::-1], floors, entry=entry, discharge=discharge)
        self.assertEqual(sorted((r.system, r.points) for r in one.runs), sorted((r.system, r.points) for r in other.runs))


class Ways(unittest.TestCase):

    def test_not_through_its_own_pipe(self):
        laid = rt.Laid((-0.5, 1.0), (3.0, 1.0), [])
        way = rt.way(rt.Storey(), (0.5, 3.0), start=(0.0, 0.0), taken=[(laid.a, laid.b)])
        line = LineString(way.points)
        self.assertTrue(line.intersection(LineString([laid.a, laid.b])).is_empty)     # (round its end)

    def test_round_a_column(self):
        column = rect(1.8, -0.2, 2.2, 0.2)
        way = rt.way(rt.Storey([column]), (4.0, 0.0), start=(0.0, 0.0))
        for a, b in zip(way.points, way.points[1:]):
            self.assertFalse(rt.rectangle(a, b, 0.001).intersects(box(1.81, -0.19, 2.19, 0.19)))
            self.assertGreaterEqual(math.dist(a, b), 0.12 - 1e-9)

    def test_by_the_corridor_and_not_the_bedroom(self):
        bedroom = box(1.0, -0.5, 5.0, 2.0)
        storey = rt.Storey([], [(bedroom, 3.0)], 0.0, [(3.0, 2.6)])
        way = rt.way(storey, (6.0, 0.0), start=(0.0, 0.0))
        self.assertLess(sum(rt.rectangle(a, b, 0.001).intersection(bedroom).area for a, b in
                            zip(way.points, way.points[1:])), 1e-6)

    def test_walled_in(self):
        around = [rect(-1, -1, 1, -0.5), rect(-1, 0.5, 1, 1), rect(-1, -1, -0.5, 1), rect(0.5, -1, 1, 1)]
        self.assertIsNone(rt.way(rt.Storey(around), (4.0, 0.0), start=(0.0, 0.0)))

    def test_a_tee_keeps_its_distance(self):
        laid = rt.Laid((0.0, 0.0), (4.0, 0.0), [(2.0, 0.0)])
        way = rt.way(rt.Storey(), (2.0, 3.0), [laid])
        self.assertIs(way.laid, laid)
        self.assertGreaterEqual(abs(way.points[0][0] - 2.0), rt.TEE_ROOM - 1e-9)

    def test_a_building_at_an_angle(self):
        a = math.radians(20.0)
        c, s = math.cos(a), math.sin(a)
        outline = [(x * c - y * s, x * s + y * c) for x, y in rect(0, 0, 8, 5)]
        self.assertAlmostEqual(rt.axis_of([outline]), a, 2)
        way = rt.way(rt.Storey(angle=a), (3.0, 3.0), start=(0.0, 0.0))
        for p, q in zip(way.points, way.points[1:]):
            turn = math.degrees(math.atan2(q[1] - p[1], q[0] - p[0])) - 20.0
            self.assertLess(min(turn % 90.0, 90.0 - turn % 90.0), 0.01)


class Entries(unittest.TestCase):
    HOUSE = box(0, 0, 10, 8)
    ROOMS = [("a", box(0.2, 0.2, 4, 7.8), "sanitario"), ("b", box(4.2, 0.2, 9.8, 7.8), "quarto")]

    def test_each_side(self):
        for side, axis, sign in (("up", 1, 1), ("down", 1, -1), ("left", 0, -1), ("right", 0, 1)):
            found = entries.place(side, 0.0, self.HOUSE, [(1.0, 4.0)], self.ROOMS)
            self.assertFalse(self.HOUSE.contains(Point(found["outside"])))
            self.assertTrue(self.HOUSE.contains(Point(found["inside"])))
            self.assertGreater(sign * (found["outside"][axis] - found["inside"][axis]), entries.OUT_WATER)

    def test_never_through_a_window(self):
        window = box(0.0, -0.1, 9.0, 0.3)
        found = entries.place("down", 0.0, self.HOUSE, [(1.0, 0.3)], self.ROOMS, [window])
        self.assertGreater(found["inside"][0], 9.0)
        self.assertIsNone(entries.place("down", 0.0, self.HOUSE, [(1.0, 0.3)], self.ROOMS, [box(-1, -0.1, 11, 0.3)]))

    def test_a_drain_goes_under_it(self):
        found = entries.place("down", 0.0, self.HOUSE, [(1.0, 0.3)], water=False)
        self.assertEqual((found["inside"], round(found["outside"][0], 6)), (None, 1.0))
        self.assertAlmostEqual(found["outside"][1], -entries.OUT_DRAIN, 6)


# ---------------------------------------------------------------- on a project

def house(heater=True):
    doc = Document()
    bim.add_storey(doc, "Piso 1", 3.0)
    wall = catalog.BY_KEY["parede_alv_15"]
    for k, (guid, _name, z) in enumerate(sorted(doc.storeys(), key=lambda s: s[2])[:2]):
        doc.active_storey = guid
        at = lambda x, y, z=z: np.array((x, y, z))          # noqa: E731
        bim.add_wall_loop(doc, [at(0, 0), at(8, 0), at(8, 5), at(0, 5)], wall)
        for a, b in (((3, 0), (3, 3)), ((0, 3), (8, 3))):
            bim.add_wall(doc, at(*a), at(*b), wall)
        for p, name in (((1.5, 1.5), "WC"), ((5.5, 1.5), "Cozinha" if k == 0 else "Quarto"), ((4, 4), "Corredor")):
            bim.add_room(doc, p, name)
        for x, kind in ((0.6, "wc"), (1.6, "basin"), (2.4, "shower")):
            bim.add_fixture(doc, at(x, 0.08), kind, 0.0)
        if k == 0:
            bim.add_fixture(doc, at(6.0, 2.92), "kitchen_sink", 180.0)
            if heater:
                bim.add_appliance(doc, at(7.4, 2.92), "water_heater", 180.0)
    return doc


def run(doc, name, params=None, preview=False):
    result = commands.run(doc, name, params or {}, preview=preview)
    assert result.ok, result.message
    return result


def generate(doc, **params):
    return run(doc, "doc.mep.water.generate", dict(SIDES, **params))


def pipes(doc):
    return {o.id for o in doc.objects.values() if o.is_bim and o.ifc_class in ("IfcPipeSegment", "IfcPipeFitting")}


def found_of(doc):
    data = run(doc, "doc.mep.connectivity").data
    return [(f["code"], f["level"]) for f in data["findings"]]


class Project(unittest.TestCase):
    """One house for them all, taken back to how it was after each."""

    @classmethod
    def setUpClass(cls):
        i18n.set_language("pt")
        cls.doc = house()
        cls.mark = cls.doc.undo_mark()

    def setUp(self):
        i18n.set_language("pt")

    def tearDown(self):
        i18n.set_language("pt")
        while self.doc.undo_mark() != self.mark and self.doc.can_undo():
            self.doc.undo()
        self.assertEqual(pipes(self.doc), set())

    def test_every_fixture_joined_and_nothing_wrong(self):
        doc = self.doc
        data = generate(doc).data
        self.assertEqual((data["unjoined"], data["loose"], data["fixtures"]), ([], 0, 8))
        needs = run(doc, "doc.mep.needs").data["totals"]
        for system in ("cold", "hot", "sewage", "waste"):
            self.assertEqual(needs[system]["asked"], needs[system]["joined"], system)
        self.assertEqual([f for f in found_of(doc) if f[1] != "note"], [])
        self.assertEqual(run(doc, "doc.mep.clashes").data["crossings"], [])
        nets = run(doc, "doc.mep.connectivity").data["networks"]
        self.assertEqual(len(nets), 3)                          # (cold, hot, drains: one of each)
        words = " ".join(data["lines"])
        self.assertIn(t("mep.water.not_sized"), words)
        self.assertIn(t("mep.side.down"), words)
        entry = [g for g in pipes(doc) if doc.ifc._params(doc.ifc.by_guid(g)).get(water_calc.ENTRY)]
        self.assertEqual(len(entry), 1)
        self.assertEqual([n["why"] for n in water_calc.networks(doc)], ["", ""])

    def test_one_step_back_and_the_data_kept(self):
        doc = self.doc
        generate(doc)
        self.assertEqual((mep.settings(doc)["water_side"], mep.settings(doc)["sewer_side"]), ("down", "down"))
        doc.undo()
        self.assertEqual((pipes(doc), mep.settings(doc)["water_side"]), (set(), ""))

    def test_again_changes_nothing(self):
        doc = self.doc
        generate(doc)
        before, revision = pipes(doc), doc.revision
        data = run(doc, "doc.mep.water.generate").data          # (the sides: the project's)
        self.assertEqual((pipes(doc), doc.revision, data["words"]), (before, revision, t("mep.data.water_same")))

    def test_again_after_sizing(self):
        doc = self.doc
        generate(doc)
        _changed, unknown = bim.size_water(doc)
        self.assertEqual(unknown, 0)
        _changed, unknown = bim.size_drains(doc)
        self.assertEqual(unknown, 0)
        self.assertEqual({state for _m, state in mw.made(doc)}, {"free"})
        revision = doc.revision
        run(doc, "doc.mep.water.generate")
        self.assertEqual(doc.revision, revision)                # (the diameters worked out stay)

    def test_a_new_fixture_and_nothing_doubled(self):
        doc = self.doc
        generate(doc)
        doc.active_storey = min(doc.storeys(), key=lambda s: s[2])[0]
        bim.add_fixture(doc, np.array((4.5, 2.92, 0.0)), "kitchen_sink", 180.0)
        data = generate(doc).data
        self.assertEqual((data["unjoined"], data["fixtures"]), ([], 9))
        self.assertEqual([f for f in found_of(doc) if f[1] != "note"], [])
        self.assertEqual(len(run(doc, "doc.mep.connectivity").data["networks"]), 3)

    def test_locked_it_stays(self):
        doc = self.doc
        generate(doc)
        cold = next(m for m, _s in mw.made(doc) if doc.ifc.system_of(m[0]) == "cold")
        run(doc, "doc.mep.water.lock", {"elements": [cold[0]], "selected": True})
        self.assertEqual(sorted(s for _m, s in mw.made(doc)), ["free", "free", "locked"])
        data = generate(doc, water_side="up").data
        self.assertEqual(data["kept_locked"], 1)
        self.assertTrue(set(cold) <= pipes(doc))
        run(doc, "doc.mep.water.clear")
        self.assertEqual(pipes(doc), set(cold))
        run(doc, "doc.mep.water.lock", {"elements": [cold[0]], "locked": False, "selected": True})
        run(doc, "doc.mep.water.clear")
        self.assertEqual(pipes(doc), set())

    def test_locking_needs_a_pipe_of_its(self):
        wall = next(o.id for o in self.doc.objects.values() if o.ifc_class.startswith("IfcWall"))
        result = commands.run(self.doc, "doc.mep.water.lock", {"elements": [wall], "selected": True})
        self.assertEqual((result.ok, result.message), (False, t("mep.water.lock_need")))

    def test_a_pipe_drawn_on_it_keeps_the_network(self):
        doc = self.doc
        generate(doc)
        drains = next(m for m, _s in mw.made(doc) if doc.ifc.system_of(m[0]) in pl.DRAINS)
        first = next(g for g in drains if doc.ifc.by_guid(g).is_a("IfcPipeSegment"))

        def forget(ifc):                                        # (as one the architect drew himself)
            ifc._set_params(ifc.by_guid(first), {mw.STAMP: ""})
        from arqbim.model.document import IfcCommand
        doc.execute(IfcCommand("x", forget, touched=[first], plan=False))
        self.assertIn("by_hand", {s for _m, s in mw.made(doc)})
        data = generate(doc, sewer_side="up").data
        self.assertEqual(data["kept_by_hand"], 1)
        self.assertTrue(set(drains) <= pipes(doc))
        run(doc, "doc.mep.water.clear", {"everything": True})
        self.assertEqual(pipes(doc), {first})                   # (what is not its is never taken)

    def test_the_architects_pipe_is_used(self):
        doc = self.doc
        doc.active_storey = min(doc.storeys(), key=lambda s: s[2])[0]
        own = _own_pipe(doc)
        data = generate(doc, what="water").data
        self.assertIn(t("mep.water.theirs", n=3), data["lines"])
        self.assertTrue(own in pipes(doc))
        self.assertIsNone(mw.stamp_of(doc.ifc, doc.ifc.by_guid(own)))
        run(doc, "doc.mep.water.clear")
        self.assertIn(own, pipes(doc))                          # (and its branches: they are the architect's network)
        self.assertGreater(len(pipes(doc)), 1)

    def test_what_is_new_goes_on_from_what_is_locked(self):
        doc = self.doc
        generate(doc, what="water")
        cold = {g for m, _s in mw.made(doc) for g in m if doc.ifc.system_of(g) == "cold"}
        run(doc, "doc.mep.water.lock", {"elements": sorted(cold), "selected": True})
        doc.active_storey = min(doc.storeys(), key=lambda s: s[2])[0]
        bim.add_fixture(doc, np.array((5.0, 4.92, 0.0)), "basin", 180.0)          # (in the corridor, with no pipe in it)
        data = generate(doc, what="water").data
        self.assertEqual((data["unjoined"], data["loose"]), ([], 0))
        cold_nets = [n for n in run(doc, "doc.mep.connectivity").data["networks"] if n["systems"] == ["cold"]]
        self.assertEqual(len(cold_nets), 1)                                       # (one network, one entry)
        self.assertEqual(sum(1 for g in pipes(doc) if doc.ifc._params(doc.ifc.by_guid(g)).get(water_calc.ENTRY)), 1)
        self.assertEqual([s for m, s in mw.made(doc) if doc.ifc.system_of(m[0]) == "cold"], ["locked"])

    def test_with_the_sides_not_said(self):
        doc = self.doc
        data = run(doc, "doc.mep.water.generate").data
        self.assertEqual([n["code"] for n in data["notes"]][:2], ["no_discharge", "no_entry"])
        self.assertIn(t("mep.water.note.no_entry"), " ".join(data["lines"]))
        self.assertIsNone(data["discharge_z"])
        self.assertEqual(data["unjoined"], [])                  # (joined among themselves all the same)

    def test_only_the_water_or_only_the_drains(self):
        doc = self.doc
        generate(doc, what="drains")
        self.assertEqual({doc.ifc.system_of(g) for g in pipes(doc)}, {"sewage", "waste"})
        drains = pipes(doc)
        generate(doc, what="water")
        self.assertTrue(drains <= pipes(doc))
        self.assertEqual({doc.ifc.system_of(g) for g in pipes(doc) - drains}, {"cold", "hot"})
        self.assertEqual(run(doc, "doc.mep.clashes").data["crossings"], [])

    def test_a_preview_makes_nothing(self):
        doc = self.doc
        revision = doc.revision
        data = run(doc, "doc.mep.water.generate", SIDES, preview=True).data
        self.assertEqual((doc.revision, data["would_change"], pipes(doc)), (revision, True, set()))
        self.assertEqual(data["words"], t("mep.data.water_would", n=8))

    def test_the_drains_fall_and_are_under_the_floor(self):
        doc = self.doc
        generate(doc, what="drains")
        for g in pipes(doc):
            if doc.ifc.by_guid(g).is_a("IfcPipeSegment"):
                a, b, _z = doc.ifc.segment_params(g)
                run_ = math.dist(a[:2], b[:2])
                if run_ > 0.15:                         # (not the piece a fixture's outlet comes out by)
                    self.assertGreaterEqual((a[2] - b[2]) / run_, 0.0099)     # (never level, never rising)

    def test_each_stack_in_the_storeys_it_goes_through(self):
        doc = self.doc
        stacks = generate(doc, what="drains").data["stacks"]
        low, high = sorted(doc.storeys(), key=lambda s: s[2])[:2]
        seen = {}
        for g in pipes(doc):
            if doc.ifc.by_guid(g).is_a("IfcPipeSegment"):
                a, b, _z = doc.ifc.segment_params(g)
                stack = next((k for k, s in enumerate(stacks) if math.dist(a[:2], s["at"]) < 0.01
                              and math.dist(b[:2], s["at"]) < 0.01), None)
                if stack is not None:                           # (not a fixture's own drop)
                    where = doc.ifc.storey_of(g)
                    seen.setdefault(stack, set()).add(where)
                    self.assertEqual(where, (high if (a[2] + b[2]) / 2 >= high[2] else low)[0])
                    self.assertFalse(b[2] < high[2] - 0.1 and a[2] > high[2] + 0.1)       # (in two at the floor)
        self.assertEqual(list(seen.values()), [{low[0], high[0]}] * len(stacks))
        self.assertEqual(len(run(doc, "doc.mep.connectivity").data["networks"]), 1)

    def test_kept_in_the_file(self):
        doc = self.doc
        generate(doc)
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "casa.ifc")
            doc.save(path)
            other = Document()
            other.open(path)
            found = mw.plan(other)
            self.assertTrue(found.idle)
            self.assertEqual({s for _m, s in mw.made(other)}, {"free"})

    def test_in_the_panel(self):
        doc = self.doc
        flow = native.get("gerar_aguas_esgotos", "pt")
        report = automation.run(doc, flow, inputs=dict(SIDES, what="all"))
        self.assertTrue(report.ok, getattr(report, "message", ""))
        self.assertGreater(len(pipes(doc)), 50)


def _own_pipe(doc):
    """A cold water pipe the architect drew in the ground floor's bathroom."""
    from arqbim.model.document import IfcCommand
    storey = doc.active_storey

    def action(ifc):
        g = ifc.add_segment(catalog.BY_KEY["tubo_25"], (0.3, 0.18), (2.8, 0.18), 2.4, "Meu tubo", "pt",
                            storey=storey).GlobalId
        ifc.set_system([g], "cold", "pt")
        return g
    return doc.execute(IfcCommand("x", action)).result


class Empty(unittest.TestCase):

    def test_the_fixtures_in_no_room_are_told(self):
        i18n.set_language("pt")
        doc = Document()
        bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0, 0), (4.0, 0, 0), (4.0, 3.0, 0), (0.0, 3.0, 0))],
                          catalog.BY_KEY["parede_alv_15"])
        bim.add_fixture(doc, np.array((1.0, 0.08, 0.0)), "wc", 0.0)
        data = run(doc, "doc.mep.water.generate").data
        self.assertEqual((pipes(doc), data["words"]), (set(), t("mep.data.water_outside", n=1)))

    def test_no_walls_and_no_fixtures(self):
        i18n.set_language("pt")
        doc = Document()
        result = commands.run(doc, "doc.mep.water.generate", {})
        self.assertEqual((result.ok, result.message), (False, t("mep.water.no_building")))
        bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0, 0), (4.0, 0, 0), (4.0, 3.0, 0), (0.0, 3.0, 0))],
                          catalog.BY_KEY["parede_alv_15"])
        bim.add_room(doc, (2.0, 1.5), "Quarto")
        data = run(doc, "doc.mep.water.generate").data
        self.assertEqual((pipes(doc), data["words"]), (set(), t("mep.data.water_nothing")))

    def test_the_drain_on_the_side_with_no_door(self):
        """A door and a window in the sink's wall: only the door is in the way, and the stack goes to the other corner."""
        i18n.set_language("pt")
        doc = Document()
        walls = bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0, 0), (6.0, 0, 0), (6.0, 3.0, 0), (0.0, 3.0, 0))],
                                  catalog.BY_KEY["parede_alv_15"])
        frame = bim.wall_frame(doc, walls[0])
        bim.add_room(doc, (3.0, 1.5), "Cozinha")
        bim.add_fixture(doc, np.array((2.7, 0.08, 0.0)), "kitchen_sink", 0.0)
        at = lambda: mw.plan(doc, "drains", SIDES).layout.stacks[0].at          # noqa: E731
        self.assertLess(at()[0], 1.0)
        bim.add_opening(doc, walls[0], catalog.OPENING_BY_KEY["janela_120"], frame, frame.x0 + 4.0, -1)
        self.assertEqual(len(mw.read(doc).levels[0].doors), 0)
        bim.add_opening(doc, walls[0], catalog.OPENING_BY_KEY["porta_80"], frame, frame.x0 + 0.9, -1)
        self.assertEqual(len(mw.read(doc).levels[0].doors), 1)
        self.assertGreater(at()[0], 5.0)

    def test_no_heater_no_hot_water(self):
        i18n.set_language("pt")
        doc = house(heater=False)
        data = generate(doc, what="water").data
        self.assertEqual([n["code"] for n in data["notes"]], ["no_heater"])
        self.assertEqual({doc.ifc.system_of(g) for g in pipes(doc)}, {"cold"})


class Words(unittest.TestCase):

    def test_both_languages_and_what_the_layout_says(self):
        import re
        for key, pair in texts.STRINGS.items():
            self.assertEqual(len(pair), 2, key)
            self.assertEqual(set(re.findall(r"{(\w+)}", pair[0])), set(re.findall(r"{(\w+)}", pair[1])), key)
        for code in ("no_entry", "no_discharge", "no_heater", "no_line", "no_way", "no_collector"):
            self.assertIn("mep.water.note." + code, texts.STRINGS)


if __name__ == "__main__":
    unittest.main()
