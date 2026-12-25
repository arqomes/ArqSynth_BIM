"""0.734 — AutoMEP's air conditioning: the clear sky (arqbim/core/mep/sky.py), the rooms' heat loads against sums made by hand
(core/mep/loads.py), where the units go (core/mep/hvac.py), and all of it on a project (model/mep_loads.py, mep_hvac.py,
mep_hvac_commands.py) — no size taken from the floor area, what is missing said and never made up, an indoor unit and its outdoor one told
of each other, one circuit for the two, what the architect did kept, nothing doubled when run again."""

import math
import os
import sys
import tempfile
import unittest

import numpy as np
from shapely.geometry import box

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim.core.mep import context as cx  # noqa: E402
from arqbim.core.mep import drawn as dw  # noqa: E402
from arqbim.core.mep import electrical as el  # noqa: E402
from arqbim.core.mep import hvac as hv  # noqa: E402
from arqbim.core.mep import loads as ld  # noqa: E402
from arqbim.core.mep import sky  # noqa: E402
from arqbim.i18n import t  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, commands, drawings, mep  # noqa: E402
from arqbim.model import mep_center as mc  # noqa: E402
from arqbim.model import mep_drawings as md  # noqa: E402
from arqbim.model import mep_hvac as mh  # noqa: E402
from arqbim.model import mep_loads as ml  # noqa: E402
from arqbim.model.document import Document, IfcCommand  # noqa: E402
from test_mep_electric import _lift, bathroom, bedroom, ready, rect, room, thing  # noqa: E402

LOADS, GENERATE, STATE = "doc.mep.hvac.loads", "doc.mep.hvac.generate", "doc.mep.hvac.state"
ELECTRIC, UPDATE, LOCK, CLEAR, SHEETS, SET = ("doc.mep.electric.generate", "doc.mep.update", "doc.mep.electric.lock", "doc.mep.made.clear",
                                              "doc.mep.sheets", "doc.mep.configure")
LISBON = (38.72, -9.14)
_SAVED = {}


def run(doc, name, preview=False, **params):
    got = commands.run(doc, name, params, preview=preview)
    if not got.ok:
        raise AssertionError(got.message)
    return got.data


class Sun(unittest.TestCase):

    def test_where_it_is_at_noon(self):
        for lat, month, high, way in ((38.72, 6, 90 - 38.72 + 23.45, 180.0), (38.72, 12, 90 - 38.72 - 23.45, 180.0), (14.92, 6, 90 + 14.92 - 23.45, 0.0)):
            at, azimuth = sky.position(lat, month, 12)
            self.assertAlmostEqual(at, high, delta=0.1)
            self.assertAlmostEqual(math.cos(math.radians(azimuth - way)), 1.0, places=6)

    def test_the_morning_in_the_east(self):
        high, way = sky.position(38.72, 9, 8)
        self.assertTrue(20 < high < 40 and 90 < way < 130, (high, way))
        self.assertAlmostEqual(sky.position(38.72, 9, 16)[1], 360.0 - way, places=6)

    def test_what_it_gives_a_flat_plane(self):
        high = math.radians(sky.position(40.0, 7, 12)[0])
        normal = 1085.0 * math.exp(-0.207 / math.sin(high))                       # (by hand, July's A, B and C)
        beam, rest = sky.on_plane(40.0, 7, 12, 0.0, 0.0)
        self.assertAlmostEqual(beam, normal * math.sin(high), places=6)
        self.assertAlmostEqual(rest, 0.136 * normal, places=6)
        self.assertTrue(850 < normal < 890)

    def test_a_wall_in_its_own_shade(self):
        beam, rest = sky.on_plane(38.72, 9, 12, 90.0, 0.0)                         # (to the north, at noon)
        self.assertEqual(beam, 0.0)
        self.assertGreater(rest, 30.0)
        self.assertEqual(sky.on_plane(38.72, 9, 2, 90.0, 180.0), (0.0, 0.0))       # (at night)

    def test_the_day_is_the_sum_of_its_hours(self):
        self.assertGreater(sky.day(38.72, 12, 40.0, 180.0), 1.5 * sky.day(38.72, 12, 0.0, 180.0))
        self.assertGreater(sky.day(38.72, 6, 0.0, 180.0), sky.day(38.72, 12, 0.0, 180.0) * 2.5)
        self.assertEqual((sky.hot_months(14.9), sky.hot_months(-23.5)), ((7, 8, 9), (1, 2, 3)))


def chamber(**more):
    """A bedroom of 12 m²: a window and a wall to the south."""
    given = dict(glass=[ld.Glass("j", 2.0, 2.8, 0.6, 0.8, 180.0)], faces=[ld.Face("p", "wall", 8.0, 0.5, 180.0)])
    given.update(more)
    return ld.Room("q", "Quarto", "quarto", 12.0, 2.5, 2, **given)


CLIMATE = ld.Climate(38.72, 34.0, 4.0)


class Loads(unittest.TestCase):

    def test_by_hand(self):
        parts = ld.at(chamber(), CLIMATE, 9, 12)
        beam, rest = sky.on_plane(38.72, 9, 12, 90.0, 180.0)
        self.assertAlmostEqual(parts["glass"], 2.0 * 2.8 * 9.0)
        self.assertAlmostEqual(parts["sun"], 2.0 * 0.8 * 0.6 * (beam + rest))
        self.assertAlmostEqual(parts["faces"], 8.0 * 0.5 * (9.0 + 0.6 * (beam + rest) / 25.0))
        self.assertAlmostEqual(parts["people"], 2 * 120.0)
        self.assertAlmostEqual(parts["lights"] + parts["things"], 12.0 * 8.0)
        self.assertAlmostEqual(parts["air"], 0.34 * 0.6 * 12.0 * 2.5 * 9.0)
        self.assertEqual(parts["moist"], 0.0)

    def test_the_worst_hour_is_the_one_kept(self):
        load = ld.cooling(chamber(), CLIMATE)
        everyone = [sum(ld.at(chamber(), CLIMATE, m, h).values()) for m in (7, 8, 9) for h in ld.HOURS]
        self.assertAlmostEqual(load.watts, max(everyone))
        self.assertEqual((load.month, load.hour), (9, 12))                         # (to the south, the lower sun of September)
        west = ld.cooling(chamber(glass=[ld.Glass("j", 2.0, 2.8, 0.6, 0.8, 270.0)]), CLIMATE)
        self.assertGreaterEqual(west.hour, 15)

    def test_the_way_it_faces_and_what_shades_it_count(self):
        def of(azimuth, **more):
            return ld.cooling(chamber(glass=[ld.Glass("j", 4.0, 2.8, 0.6, 0.8, azimuth, **more)]), CLIMATE).watts
        self.assertGreater(of(270.0), of(0.0) + 500.0)
        self.assertGreater(of(270.0), of(270.0, shade=0.4) + 300.0)

    def test_two_rooms_as_large_ask_for_different_things(self):
        plain = ld.cooling(chamber(glass=[], faces=[]), CLIMATE).watts
        under = ld.cooling(chamber(faces=[ld.Face("c", "roof", 12.0, 2.6)]), CLIMATE).watts
        self.assertGreater(under, 3.0 * plain)

    def test_the_moisture_of_the_new_air(self):
        self.assertAlmostEqual(ld.moisture(34.0, 50.0), 0.01677, delta=0.0003)
        wet = ld.at(chamber(), ld.Climate(14.92, 31.0, None, 75.0), 9, 12)
        inside, outside = ld.moisture(25.0, 50.0), ld.moisture(31.0, 75.0)
        self.assertAlmostEqual(wet["moist"], 1.2 * 2501.0 / 3.6 * 18.0 * (outside - inside))

    def test_the_cold(self):
        load = ld.heating(chamber(), CLIMATE)
        self.assertAlmostEqual(load.watts, 16.0 * (2.0 * 2.8 + 8.0 * 0.5 + 0.34 * 18.0))
        self.assertEqual(ld.heating(chamber(), ld.Climate(38.72, 34.0, 24.0)).watts, 0.0)

    def test_what_is_missing_leaves_no_load(self):
        self.assertEqual(ld.cooling(chamber(), ld.Climate()).missing, [("summer", ""), ("latitude", "")])
        blind = chamber(glass=[ld.Glass("j", 2.0, None, None, 0.8, 180.0)], faces=[ld.Face("p", "wall", 8.0)])
        load = ld.cooling(blind, CLIMATE)
        self.assertEqual((load.watts, load.missing), (0.0, [("u_glass", "j"), ("u_wall", "p"), ("g", "j")]))
        ground = chamber(faces=[ld.Face("l", "floor", 12.0, None, None, "ground")])
        self.assertFalse(ld.cooling(ground, CLIMATE).missing)                      # (against the heat the ground is not counted)
        self.assertEqual(ld.heating(ground, CLIMATE).missing, [("u_floor", "l")])

    def test_people_by_the_use(self):
        office = ld.Room("e", "", "escritorio", 25.0, 2.7)
        self.assertEqual((ld.people_of(office), ld.new_air(office)), (3, 90.0))


def lay(rooms, loads, place=None, **more):
    given = dict(serve=("quarto", "estar"), outside={r.id: [(k, 0.0, s.length) for k, s in enumerate(r.sides)] for r in rooms}, heights={r.id: 2.6 for r in rooms})
    given.update(more)
    return hv.layout(rooms, loads, [0.0, 3.0], place or hv.Outside(ring=box(-0.2, -1.8, 8.2, 3.7), roof=box(-0.2, -1.8, 8.2, 3.7)), **given)


def only(plan, kind):
    return [u for u in plan.units if u.kind == kind]


class Rules(unittest.TestCase):

    def test_the_class_for_the_load(self):
        self.assertEqual([hv.choose(w) for w in (300, 2000, 2001, 3500, 7100, 7200, 21300)],
                         [(1, 2.0), (1, 2.0), (1, 2.5), (1, 3.5), (1, 7.1), (2, 5.0), (3, 7.1)])
        self.assertIsNone(hv.choose(21400))
        plan = lay([bedroom()], {"quarto": 30000.0})
        self.assertEqual(([c for c, _d in plan.notes], plan.units), (["central"], []))

    def test_no_load_no_size(self):
        plan = lay([bedroom()], {"quarto": None})
        inside, = only(plan, "split_wall")
        self.assertEqual((inside.size, only(plan, "outdoor_unit")[0].size), (0.0, 0.0))

    def test_off_the_window_the_door_and_the_bed(self):
        inside, = only(lay([bedroom()], {"quarto": 1800.0}), "split_wall")
        ring = box(inside.at[0] - 0.45, inside.at[1] - 0.45, inside.at[0] + 0.45, inside.at[1] + 0.45)
        self.assertFalse(ring.intersects(box(3.95, 1.0, 4.1, 2.4)))                # (the window)
        self.assertLess(inside.at[1], 3.4)                                         # (the bed's head is against y = 3.5)

    def test_an_outer_wall_first(self):
        west = lay([bedroom()], {"quarto": 1800.0}, outside={"quarto": [(k, 0.0, s.length) for k, s in enumerate(bedroom().sides) if s.inward[0] > 0.9]})
        inside, = only(west, "split_wall")
        self.assertTrue(inside.outer)
        self.assertAlmostEqual(inside.at[0], 0.0)
        self.assertFalse(only(lay([bedroom()], {"quarto": 1800.0}, outside={}), "split_wall")[0].outer)

    def test_off_what_hangs_there(self):
        first = only(lay([bedroom()], {"quarto": 1800.0}), "split_wall")[0].at
        shelf = box(first[0] - 0.4, first[1] - 0.4, first[0] + 0.4, first[1] + 0.4)
        other = only(lay([bedroom()], {"quarto": 1800.0}, busy={"quarto": [shelf]}), "split_wall")[0].at
        self.assertGreater(math.dist(first, other), 0.3)

    def test_the_roof_when_nobody_goes_on_it(self):
        place = hv.Outside(ring=box(-0.2, -1.8, 8.2, 3.7), roof=box(-0.2, -1.8, 8.2, 3.7))
        outer, = only(lay([bedroom()], {"quarto": 1800.0}, place), "outdoor_unit")
        self.assertTrue(outer.roof and place.roof.buffer(-hv.EDGE + 0.01).contains(hv._box(np.array(outer.at), np.array((1.0, 0.0)), np.array(outer.out),
                                                                                         hv.OUTDOOR[0], 0.0, hv.OUTDOOR[1])))
        place.terrace = True
        self.assertFalse(only(lay([bedroom()], {"quarto": 1800.0}, place), "outdoor_unit")[0].roof)
        self.assertTrue(only(lay([bedroom()], {"quarto": 1800.0}, place, where="roof"), "outdoor_unit")[0].roof)
        self.assertEqual(only(lay([bedroom()], {"quarto": 1800.0}, place, where="none"), "outdoor_unit"), [])

    def test_on_the_ground_off_the_openings_and_in_the_lot(self):
        ring = box(0, 0, 4, 3.5)
        window = (box(4.0, 1.0, 4.5, 2.4), (1.0, 0.0))
        for more in ({}, {"keep": [window]}, {"keep": [window], "lot": box(-0.5, -3.0, 9.0, 9.0)}):
            place = hv.Outside(ring=ring, **more)
            outer, = only(lay([bedroom()], {"quarto": 1800.0}, place, where="ground"), "outdoor_unit")
            body = hv._box(np.array(outer.at), np.array((outer.out[1], -outer.out[0])), np.array(outer.out), hv.OUTDOOR[0], 0.0, hv.OUTDOOR[1])
            self.assertFalse(body.intersects(ring))
            if "keep" in more:
                self.assertFalse(body.distance(window[0]) < hv.KEEP and outer.out[0] > 0.5)
            if "lot" in more:
                self.assertTrue(more["lot"].contains(body))

    def test_two_never_in_the_same_place(self):
        rooms = [bedroom(), room("sala", "estar", rect(4.2, 0, 8, 3.5))]
        outer = only(lay(rooms, {"quarto": 1800.0, "sala": 9000.0}), "outdoor_unit")
        self.assertEqual(len(outer), 3)                                            # (the living room's two)
        self.assertTrue(all(math.dist(a.at, b.at) > 0.9 for k, a in enumerate(outer) for b in outer[:k]))

    def test_a_room_s_units_go_together(self):
        place = hv.Outside(ring=box(-1, -1, 6, 3), roof=box(13, -2, 20, 2))        # (a roof too far for the first, near enough for the other)
        for other, expected in (("sala", [False, False]), ("quarto", [False, True])):
            plan = hv.Plan(units=[hv.Unit("split_wall", "sala", 0, (0.0, 0.0), (0.0, 1.0), size=7.1), hv.Unit("split_wall", other, 0, (4.0, 0.0), (0.0, 1.0), size=7.1)])
            hv._outdoors(plan, [(u, k) for k, u in enumerate(plan.units)], [0.0, 3.0], place, "auto", (1.0, 0.0), [], [])
            self.assertEqual(sorted(plan.units[2 + k].roof for k in range(2)), sorted(expected))

    def test_no_room_for_it_is_told(self):
        plan = lay([bedroom()], {"quarto": 1800.0}, hv.Outside())
        self.assertEqual(([c for c, _d in plan.notes], only(plan, "outdoor_unit")), (["no_outside"], []))
        self.assertEqual([c for c, _d in lay([bedroom()], {"quarto": 1800.0}, heights={"quarto": 2.2}).notes], ["low"])

    def test_what_was_deleted_is_not_put_again(self):
        first = lay([bedroom()], {"quarto": 1800.0})
        gone = only(first, "outdoor_unit")[0]
        again = lay([bedroom()], {"quarto": 1800.0}, dropped=[("outdoor_unit", gone.storey, gone.at)])
        self.assertEqual((only(again, "outdoor_unit"), len(only(again, "split_wall"))), ([], 1))
        inside = only(first, "split_wall")[0]
        self.assertEqual(lay([bedroom()], {"quarto": 1800.0}, dropped=[("split_wall", 0, inside.at)]).units, [])

    def test_one_of_two_that_stays_is_one_of_the_two(self):
        big = room("sala", "estar", rect(0, 0, 9, 7), [el.Door((0.1, 0), (0.9, 0), (0.9, 0), "in", 2.0, "hall")])
        inside = lambda **more: only(lay([big], {"sala": 9000.0}, **more), "split_wall")       # noqa: E731
        two = inside()
        self.assertEqual(len(two), 2)
        for k in (0, 1):
            self.assertEqual([u.at for u in inside(stay={"sala": [two[k].at]})], [two[1 - k].at])
            self.assertEqual([u.at for u in inside(dropped=[("split_wall", 0, two[k].at)])], [two[1 - k].at])     # (nor does one deleted take the other)
        self.assertEqual(inside(stay={"sala": [u.at for u in two]}), [])
        near = (two[1].at[0] + two[1].out[1] * 0.6, two[1].at[1] - two[1].out[0] * 0.6)
        got = inside(stay={"sala": [near]})                                # (one moved: the other keeps off it)
        self.assertEqual(len(got), 1)
        self.assertGreaterEqual(math.dist(got[0].at, near), hv.APART - 0.01)

    def test_the_bathroom_s_extract(self):
        got, = lay([bathroom()], {}).units
        self.assertEqual((got.kind, got.flow), ("extractor", max(45.0, math.ceil(4.0 * 4.0 * 2.6 / 5.0) * 5.0)))
        self.assertLess(math.dist(got.at, (5.8, 1.6)), 0.3)                        # (over the shower)
        self.assertEqual(lay([bathroom()], {}, extract=False).units, [])
        lit = bathroom()
        lit.windows = [el.Window((6.2, 0.5), (6.2, 1.1))]
        self.assertEqual(lay([lit], {}).units, [])

    def test_the_same_every_time(self):
        rooms = [bedroom(), bathroom()]
        self.assertEqual(lay(rooms, {"quarto": 2400.0}), lay(rooms, {"quarto": 2400.0}))


def flat(n=1, m=1, climate=True, slabs=True):
    """A copy of flats with their slabs, in Lisbon."""
    key = (n, m, climate, slabs)
    if key not in _SAVED:
        doc = ready(n=n, m=m)
        for k in range(n + 1) if slabs else ():
            bim.add_slab_outline(doc, [(0, 0), (9 * m, 0), (9 * m, 9), (0, 9)], 3.0 * k, catalog.BY_KEY["laje_15"])
        if climate:
            bim.set_site_location(doc, *LISBON)
            mep.set_settings(doc, {"summer_out": 34.0, "winter_out": 4.0}, label="x")
        _SAVED[key] = os.path.join(tempfile.mkdtemp(), "a.ifc")
        doc.save(_SAVED[key])
    doc = Document()
    doc.open(_SAVED[key])
    return doc


def units(doc, kind=None):
    return [o.id for o, _e, k in mh.mm.elements(doc, mh.SYSTEM) if kind is None or k == kind]


def spots(doc):
    return sorted((k,) + tuple(round(v, 3) for v in mh.place(doc, o, e)) for o, e, k in mh.mm.elements(doc, mh.SYSTEM))


class Stays(unittest.TestCase):

    def test_one_locked_the_others_stay_where_they_are(self):
        doc = flat(m=2)
        run(doc, GENERATE)
        before, mark = spots(doc), len(doc._undo)
        for g in units(doc):
            run(doc, LOCK, elements=[g], locked=True)
            run(doc, GENERATE)
            self.assertEqual(spots(doc), before, doc.get(g).name)
            while len(doc._undo) > mark:
                doc.undo()

    def test_one_deleted_takes_no_other_away(self):
        doc = flat(m=2)
        run(doc, GENERATE)
        before, mark = {g: mh.place(doc, doc.get(g), doc.ifc.by_guid(g)) for g in units(doc)}, len(doc._undo)
        near = lambda p, ps: min(math.dist(p[:3], q[:3]) for q in ps) < 0.01       # noqa: E731
        for lock, gone in [(units(doc, mh.INDOOR)[0], g) for g in units(doc, mh.OUTDOOR)] + [(units(doc, mh.OUTDOOR)[0], g) for g in units(doc, mh.INDOOR)]:
            mate = mh.mate_of(doc.ifc, gone)
            if lock == mate:
                continue
            run(doc, LOCK, elements=[lock], locked=True)
            doc.execute(IfcCommand("apagar", lambda ifc: ifc.remove([gone]), touched=[], plan=False))    # noqa: B023
            run(doc, GENERATE)
            now = [mh.place(doc, doc.get(g), doc.ifc.by_guid(g)) for g in units(doc)]
            left = [p for g, p in before.items() if g != gone and (g != mate or doc.get(gone) is None and g in units(doc, mh.INDOOR))]
            self.assertTrue(all(near(p, now) for p in left))
            self.assertFalse(near(before[gone], now))
            while len(doc._undo) > mark:
                doc.undo()


class OnProject(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.doc = flat(m=2)
        run(cls.doc, ELECTRIC)
        cls.first = run(cls.doc, GENERATE)

    def test_each_room_its_unit_and_each_unit_its_pair(self):
        ifc = self.doc.ifc
        self.assertEqual([len(units(self.doc, k)) for k in (mh.INDOOR, mh.OUTDOOR, mh.EXTRACTOR)], [4, 4, 2])
        for g in units(self.doc, mh.INDOOR):
            mate = mh.mate_of(ifc, g)
            self.assertEqual(mh.mate_of(ifc, mate), g)
            self.assertEqual(self.doc.get(g).name.split()[-1], self.doc.get(mate).name.split()[-1])
            self.assertEqual(mh.number(ifc, g, mh.SIZE), mh.number(ifc, mate, mh.SIZE))
        self.assertEqual({ifc.by_guid(g).is_a() for g in units(self.doc)}, {"IfcUnitaryEquipment", "IfcAirTerminal"})

    def test_the_class_is_for_the_load(self):
        for row in run(self.doc, STATE)["units"]:
            if row["kind"] == mh.INDOOR:
                asked = next(mh.asks(r) for r in mh.report(self.doc).loads if r.room.id == row["room"])
                self.assertTrue(row["size"] * 1000.0 >= asked - 1e-6, row)
                self.assertIn(row["size"], hv.SIZES)

    def test_one_circuit_for_the_two(self):
        ifc = self.doc.ifc
        for g in units(self.doc, mh.INDOOR):
            mate = mh.mate_of(ifc, g)
            self.assertIsNotNone(ifc.circuit_of(g))
            self.assertIsNone(ifc.circuit_of(mate))
            self.assertTrue(ifc.fed_by_its_pair(mate))
            self.assertAlmostEqual(ifc.point_power(g), mh.number(ifc, g, mh.SIZE) * 1000.0 * hv.POWER_SHARE)
        self.assertIn(t("mep.hv.circuits"), self.first["lines"])
        self.assertEqual(run(self.doc, STATE)["faults"], [])

    def test_run_again_nothing_changes(self):
        now, before = set(self.doc.objects), spots(self.doc)
        again = run(self.doc, GENERATE)
        self.assertEqual((again["settled"], again["words"], set(self.doc.objects), spots(self.doc)), (False, t("mep.data.hv_same"), now, before))
        self.assertFalse(run(self.doc, GENERATE, preview=True)["would_change"])
        self.assertEqual(run(self.doc, UPDATE)["words"], t("mep.data.up_same"))

    def test_nothing_goes_into_the_slab(self):
        self.assertFalse([c for c in mep.crossings(self.doc)[0] if {c.a, c.b} & set(units(self.doc))])
        self.assertTrue(any(line.startswith(t("mep.hv.uncovered", names="")) for line in self.first["lines"]))

    def test_nothing_is_claimed_that_was_not_worked_out(self):
        for data in (self.first, run(self.doc, GENERATE, preview=True)):
            self.assertIn(t("mep.hv.concept"), data["lines"])
            self.assertEqual(data["state"], "conceptual")
            for code in ("product", "lines", "drain", "air", "holes", "noise", "structure"):
                self.assertIn("  " + t("mep.hv.pending." + code), data["lines"])
        self.assertEqual(run(self.doc, STATE)["state"], "pending")

    def test_the_loads_say_how_they_were_made(self):
        data = run(self.doc, LOADS)
        self.assertEqual((data["state"], len(data["rooms"]), data["missing"]), ("estimated", 4, []))
        for line in (t("mep.hv.method"), t("mep.hv.limits"), t("mep.hv.miss.humidity")):
            self.assertIn(line, data["lines"])
        for row in data["rooms"]:
            self.assertAlmostEqual(sum(row["parts"].values()), row["cooling"], delta=6)
        self.assertFalse(run(self.doc, LOADS).get("settled"))

    def test_the_centre_lists_them(self):
        center = mc.read(self.doc)
        rows = {r.key: r for r in mc.rows(self.doc, center)}
        self.assertEqual((rows["air"].n, len(rows["air"].rows)), (10, 6))           # (a pair is one line)
        self.assertFalse([r for r in rows["air"].rows if r.level])
        self.assertTrue(all(any(t("mep.ce.air.piped", name="", m="").rsplit(" m ", 1)[1] in s.title for s in r.rows) for r in rows["air"].rows[:4]))
        self.assertIn("pending|air|drain", [r.key for r in rows["pending"].rows])

    def test_its_plans(self):
        low = sorted(self.doc.storeys(), key=lambda s: s[2])[0][0]
        self.assertEqual([ref for _k, ref in md.views(self.doc) if ref.startswith("hvac")], ["hvac|" + low, "hvac|" + md.ROOF])
        plan = drawings.of_view(self.doc, md.PLAN, "hvac|" + low, "x")
        self.assertEqual((len(plan.net.marks), len([x for x in plan.net.labels if x.tag])), (6, 6))
        roof = drawings.of_view(self.doc, md.PLAN, "hvac|" + md.ROOF, "x")
        self.assertEqual(len(roof.net.marks), 4)
        self.assertEqual(md.name_of(self.doc, md.PLAN, "hvac", md.ROOF), "{} — {}".format(t("mep.dr.set.hvac"), t("mep.dr.roof")))
        for one in (plan, roof):
            laid = dw.lay_out(one.net, 0.1)
            boxes = [dw._box(w.at, dw.width_of(w.text, w.size) * 0.1, w.size * 0.1) for w in laid.words if w.bold and w.text.startswith(("UI", "UE", "EX"))]
            self.assertFalse([1 for k, a in enumerate(boxes) for b in boxes[:k] if a.intersects(b)])
            self.assertIn(t("mep.dr.note.concept"), one.net.notes)


class Changed(unittest.TestCase):

    def setUp(self):
        self.doc = flat()

    def test_a_preview_makes_nothing_and_one_step_back(self):
        doc, before = self.doc, set(self.doc.objects)
        would = run(doc, GENERATE, preview=True)
        self.assertEqual((set(doc.objects), would["would_change"]), (before, True))
        run(doc, ELECTRIC)
        wired, circuits = set(doc.objects), len(doc.ifc.circuits())
        run(doc, GENERATE)
        self.assertGreater(len(doc.ifc.circuits()), circuits)
        doc.undo()                                                                 # (the units and their circuits, one step)
        self.assertEqual((set(doc.objects), len(doc.ifc.circuits())), (wired, circuits))
        self.assertFalse(mh.mm.kept(doc, mh.SYSTEM))

    def test_without_the_place_s_data_no_size(self):
        doc = flat(climate=False)
        data = run(doc, LOADS)
        self.assertEqual((data["state"], data["missing"]), ("pending", ["latitude", "summer"]))
        got = run(doc, GENERATE)
        self.assertEqual({u["size"] for u in got["units"]}, {None})
        self.assertIn(t("mep.hv.miss.summer"), got["lines"])
        self.assertEqual({f["code"] for f in run(doc, STATE)["faults"]}, {"unfed", "no_size"})
        self.assertIn(t("mep.dr.note.no_loads"), drawings.of_view(doc, md.PLAN, "hvac|" + doc.storeys()[0][0], "x").net.notes)
        run(doc, SET, summer_out=34.0)
        bim.set_site_location(doc, *LISBON)
        run(doc, UPDATE)                                                           # (now they have one)
        self.assertEqual(len(units(doc)), 5)
        self.assertTrue(all(mh.number(doc.ifc, g, mh.SIZE) for g in units(doc, mh.INDOOR) + units(doc, mh.OUTDOOR)))

    def test_the_place_s_data(self):
        doc = self.doc
        got = run(doc, SET, summer_out=31.0, humidity_out=75.0, winter_out=cx.CLEAR, shades="shut")
        self.assertTrue(got["settled"] if "settled" in got else True)
        found = mep.settings(doc)
        self.assertEqual((found["summer_out"], found["humidity_out"], found["winter_out"] or 0.0, found["shades"]), (31.0, 75.0, 0.0, "shut"))
        self.assertEqual(ml.climate_of(doc).winter, None)
        for wrong in ({"summer_out": 5.0}, {"winter_out": -60.0}, {"humidity_out": 3.0}):
            with self.assertRaises(AssertionError):
                run(doc, SET, **wrong)
        self.assertIn(t("mep.hv.from.shades.none"), run(doc, LOADS)["lines"])       # (none is drawn, none is said)
        window = next(o.id for o in doc.objects.values() if getattr(o, "is_bim", False) and o.ifc_class == "IfcWindow")
        bim.set_solar_protection(doc, window, "roller")
        got = run(doc, LOADS)
        self.assertIn(t("mep.hv.from.shades.shut", n=1), got["lines"])
        run(doc, SET, shades="open")
        self.assertGreater(run(doc, LOADS)["cooling"], got["cooling"])

    def test_a_hotter_place_a_larger_class(self):
        doc = self.doc
        run(doc, GENERATE)
        before = sorted(mh.number(doc.ifc, g, mh.SIZE) for g in units(doc, mh.INDOOR))
        run(doc, SET, summer_out=46.0)
        self.assertIn("short", {f["code"] for f in run(doc, STATE)["faults"]})
        run(doc, UPDATE)
        after = sorted(mh.number(doc.ifc, g, mh.SIZE) for g in units(doc, mh.INDOOR))
        self.assertTrue(len(after) == len(before) and sum(after) > sum(before), (before, after))
        self.assertNotIn("short", {f["code"] for f in run(doc, STATE)["faults"]})

    def test_moved_locked_and_deleted(self):
        doc = self.doc
        run(doc, GENERATE)
        moved, locked = units(doc, mh.INDOOR)
        pair, gone = mh.mate_of(doc.ifc, moved), units(doc, mh.EXTRACTOR)[0]
        _lift(doc, moved, 0.1)
        self.assertEqual(run(doc, LOCK, elements=[locked], locked=True)["locked"], 1)
        bim.delete(doc, [gone])
        run(doc, SET, summer_out=46.0)
        data = run(doc, GENERATE)
        for g in (moved, locked, pair, mh.mate_of(doc.ifc, locked)):
            self.assertIsNotNone(doc.get(g))
        self.assertEqual((len(units(doc)), units(doc, mh.EXTRACTOR), data["deleted_before"], data["kept_locked"]), (4, [], 1, 1))

    def test_an_outdoor_unit_taken_away(self):
        doc = self.doc
        run(doc, GENERATE)
        inside = units(doc, mh.INDOOR)[0]
        bim.delete(doc, [mh.mate_of(doc.ifc, inside)])
        run(doc, GENERATE)
        self.assertEqual((len(units(doc, mh.INDOOR)), len(units(doc, mh.OUTDOOR))), (2, 1))
        self.assertIn("alone", {f["code"] for f in run(doc, STATE)["faults"]})

    def test_the_architect_s_own_is_used(self):
        doc = self.doc
        mine = bim.add_equipment(doc, np.array((0.19, 2.5, 2.1)), "split_wall", 90.0, base=2.1)
        run(doc, GENERATE)
        self.assertEqual(len(units(doc, mh.INDOOR)), 2)
        self.assertIn(mine, units(doc, mh.INDOOR))
        self.assertIsNone(mh.mate_of(doc.ifc, mine))
        self.assertEqual([f["unit"] for f in run(doc, STATE)["faults"] if f["code"] == "alone"], [mine])
        got = run(doc, CLEAR, what="hvac")
        self.assertEqual((units(doc), got["settled"]), ([mine], True))
        self.assertFalse(run(doc, CLEAR, what="hvac")["settled"])

    def test_a_pair_joined_by_its_pipes(self):
        doc = self.doc
        inside = bim.add_equipment(doc, np.array((0.19, 2.5, 2.1)), "split_wall", 90.0, base=2.1)
        outer = bim.add_equipment(doc, np.array((-0.5, 2.5, 0.0)), "outdoor_unit", 90.0, base=0.1)
        self.assertEqual(mh.by_lines(doc), {})
        from types import SimpleNamespace
        nets = [SimpleNamespace(system="refrigerant_gas", equipment=[(inside, 0, "x"), (outer, 0, "y")])]
        keep, mep.graph = mep.graph, lambda _doc: SimpleNamespace(networks=nets, nodes={}, findings=[])
        try:
            self.assertEqual(mh.by_lines(doc), {inside: outer, outer: inside})
        finally:
            mep.graph = keep

    def test_a_diffuser_is_enough(self):
        doc = self.doc
        bim.add_air_terminal(doc, np.array((2.0, 2.0)), "diffuser_60")
        run(doc, GENERATE)
        self.assertEqual(len(units(doc, mh.INDOOR)), 1)

    def test_only_what_was_asked_for(self):
        doc = self.doc
        run(doc, GENERATE, rooms="bedrooms", where="none", extract=False)
        self.assertEqual([len(units(doc, k)) for k in (mh.INDOOR, mh.OUTDOOR, mh.EXTRACTOR)], [1, 0, 0])
        run(doc, UPDATE)                                                           # (…and so it stays)
        self.assertEqual(len(units(doc)), 1)
        run(doc, GENERATE, where="ground")
        outer = [mh.place(doc, doc.get(g), doc.ifc.by_guid(g)) for g in units(doc, mh.OUTDOOR)]
        self.assertEqual((len(outer), {round(p[2], 2) for p in outer}), (2, {0.1}))
        self.assertFalse([p for p in outer if box(0, 0, 9, 9).contains(box(p[0] - .1, p[1] - .1, p[0] + .1, p[1] + .1))])

    def test_a_false_ceiling_takes_the_extract(self):
        doc = self.doc
        run(doc, GENERATE)
        high = mh.place(doc, *[(doc.get(g), doc.ifc.by_guid(g)) for g in units(doc, mh.EXTRACTOR)][0])[2]
        wc = next(r for r in mh.me.read(doc, None).rooms if r.use == "sanitario")
        bim.add_ceiling(doc, list(wc.polygon.exterior.coords)[:-1], 2.4)
        run(doc, UPDATE)
        g, = units(doc, mh.EXTRACTOR)
        self.assertAlmostEqual(mh.place(doc, doc.get(g), doc.ifc.by_guid(g))[2], 2.4, delta=0.02)
        self.assertGreater(high, 2.5)

    def test_a_room_whose_use_is_not_known(self):
        doc = self.doc
        g = next(r.id for r in mh.me.read(doc, None).rooms if r.use == "quarto")
        bim.rename(doc, g, "Compartimento 7") if hasattr(bim, "rename") else self.skipTest("no such command")
        self.assertTrue(any("Compartimento 7" in line for line in run(doc, GENERATE)["lines"]))

    def test_saved_and_opened(self):
        run(self.doc, GENERATE)
        path = os.path.join(tempfile.mkdtemp(), "t.ifc")
        self.doc.save(path)
        doc = Document()
        doc.open(path)
        self.assertEqual(spots(doc), spots(self.doc))
        self.assertFalse(run(doc, GENERATE)["settled"])
        self.assertEqual(sum(1 for g in units(doc, mh.INDOOR) if mh.mate_of(doc.ifc, g)), 2)

    def test_on_a_sheet(self):
        doc = self.doc
        run(doc, GENERATE)
        self.assertEqual([len(s["drawings"]) for s in run(doc, SHEETS, what="hvac")["sheets"]], [2])
        self.assertFalse(run(doc, SHEETS, what="hvac")["settled"])
        run(doc, CLEAR, what="hvac")
        self.assertEqual(len(run(doc, SHEETS, what="hvac")["gone"]), 2)
        self.assertEqual(run(doc, "doc.mep.look", network="hvac", colour="blue")["look"]["colours"], {"hvac": "#0b63b0"})

    def test_nothing_to_put_them_in(self):
        for name in (GENERATE, LOADS):
            with self.assertRaises(AssertionError):
                run(Document(), name)
        self.assertEqual(run(Document(), STATE)["words"], t("mep.data.hv_state_none"))


if __name__ == "__main__":
    unittest.main()
