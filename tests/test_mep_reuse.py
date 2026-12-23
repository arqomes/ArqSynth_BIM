"""0.743 — the rainwater kept to be used again (arqbim/core/mep/reuse.py, reuse_lay.py, arqbim/model/mep_reuse.py): how much, the buried tank and
its body, where it goes, the pipes to the garden's taps; on a project: asked by nobody, nothing kept; asked: laid, filled first, apart from the
drinking water, checked, drawn, changed by hand, locked, deleted, given another volume."""

import math
import os
import sys
import unittest

import numpy as np
from shapely.geometry import LineString, Point, Polygon, box

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from arqbim import i18n  # noqa: E402
from arqbim.core import appliances as ca  # noqa: E402
from arqbim.core.mep import context as cx  # noqa: E402
from arqbim.core.mep import reuse as ru  # noqa: E402
from arqbim.core.mep import reuse_lay as rl  # noqa: E402
from arqbim.i18n import t  # noqa: E402
from arqbim.model import bim, clashes, drawings, mep, networks_report  # noqa: E402
from arqbim.model import mep_center as mc  # noqa: E402
from arqbim.model import mep_drawings as md  # noqa: E402
from arqbim.model import mep_rain as mr  # noqa: E402
from arqbim.model import mep_rain_out as mo  # noqa: E402
from arqbim.model import mep_reuse as mu  # noqa: E402
from tests.test_mep_rain import CLEAR, GENERATE, LOCK, LOCK_PIPES, SHEETS, STATE, UPDATE, faults, house, move, picture, pipes, run, things  # noqa: E402

TANK_CMD = "doc.mep.rain.tank"
KEEP = {"rain": 150, "rain_to": "public", "rain_side": "down", "rain_depth": 1.5, "reuse_garden": 80, "rain_year": 700}
HOUSE = box(0, 0, 10, 7)


def kept(**more):
    doc = house(storeys=2)
    return doc, run(doc, GENERATE, **dict(KEEP, **more)).data


def tank(doc):
    return next((p for p in mu.pieces(doc) if p.kind == mu.TANK), None)


def taps(doc):
    return [p for p in mu.pieces(doc) if p.kind == mu.TAP]


def codes(got):
    return [n["code"] for n in got["notes"]]


def ours(doc):
    """The pipes of the water that is not for drinking."""
    nodes = mep.graph(doc).nodes
    return {g: tuple(p.at for p in nodes[g].ports) for net, _s in mu.networks(doc) for g in net.members if nodes[g].kind == "segment"}


def clash_names(doc):
    return [(doc.get(c.a).name, doc.get(c.b).name) for c in clashes.find(doc)]


# ---------------------------------------------------------------- how much

class Need(unittest.TestCase):

    def test_a_garden_and_a_paving(self):
        got = ru.need({"reuse_garden": 100, "reuse_paving": 70, "garden_kind": "mixed"}, 100.0)
        self.assertAlmostEqual(got.daily, 100 * 3.0 + 70 * 5.0 / 7.0)
        self.assertEqual((got.days, got.days_said, got.yields), (ru.DAYS, False, None))
        self.assertAlmostEqual(got.litres, 350.0 * 30)
        self.assertAlmostEqual(ru.need({"reuse_garden": 100, "garden_kind": "lawn"}, 0).daily, 600.0)

    def test_the_rain_of_the_place_is_the_limit(self):
        got = ru.need({"reuse_garden": 80, "rain_year": 700}, 88.0)
        self.assertAlmostEqual(got.yields, 700 * 88 * 0.72)
        self.assertAlmostEqual(got.litres, 0.0015 * 700 * 88 * 30)
        self.assertEqual(got.codes, ("rain_limits",))
        self.assertEqual(ru.need({"reuse_garden": 10, "rain_year": 700}, 88.0).codes, ("least",))

    def test_what_the_architect_says_goes(self):
        got = ru.need({"reuse_garden": 80, "rain_year": 700, "reuse_litres": 6000}, 88.0)
        self.assertEqual((got.litres, got.said, got.codes), (6000.0, True, ()))
        self.assertAlmostEqual(got.lasts, 25.0)
        self.assertEqual(ru.need({"reuse_garden": 80, "reuse_litres": 30000}, 88.0).codes, ("long",))      # (125 days: the water spoils)
        self.assertEqual(ru.need({"reuse_garden": 9000, "reuse_days": 60}, 88.0).codes, ("most",))
        self.assertIsNone(ru.need({"reuse_litres": 3000}, 88.0).lasts)

    def test_nobody_asks(self):
        self.assertFalse(ru.wanted({}) or ru.wanted({"rain_year": 700, "reuse_days": 20}))
        self.assertTrue(ru.wanted({"reuse_paving": 5}))


# ---------------------------------------------------------------- the tank

class Tank(unittest.TestCase):

    def test_it_holds_what_is_asked(self):
        for litres in (1000, 2800, 5000, 19900, 20000, 60000, 100000):
            for turned in (False, True):
                s = ru.shape({"litres": litres, "cells": ru.cells_for(litres), "turned": turned})
                inside = s.cells * s.cell * s.deep
                self.assertAlmostEqual(inside * (s.high - s.low) * 1000.0, s.litres, places=3)
                self.assertTrue(litres - 1 <= s.litres <= litres * 1.01 + 20, (litres, s.litres))
                self.assertGreaterEqual(s.whole, ru.WHOLE * s.litres - 1.0)
                self.assertLessEqual(s.high - s.low, ru.WATER + 0.002)
                self.assertTrue(s.bottom < s.low < s.high < s.top < 0, s)
                self.assertTrue(s.w <= s.d if turned else s.w >= s.d)
                self.assertEqual(s.cells, 2 if litres >= ru.CELLS_FROM else 1)

    def test_its_body_is_hollow_and_whole(self):
        for data in ({}, {"litres": 30000, "cells": 2}, {"litres": 30000, "cells": 2, "turned": True}):
            s, parts = ru.shape(data), ru.boxes(data)
            self.assertEqual((min(p[2] for p in parts), max(p[0] for p in parts if len(p) < 8), min(p[1] for p in parts)), (s.bottom, max(p[0] for p in parts if len(p) < 8), 0.0))
            lids = [p for p in parts if abs(p[5] - ru.PROUD - ru.LID) < 1e-9]
            self.assertEqual(len(lids), s.cells)
            for name, at, _system, way in ru.ports(data):
                self.assertTrue(-1e-9 <= at[0] <= s.w + 1e-9 and -1e-9 <= at[1] <= s.d + 1e-9, (name, at))
                self.assertAlmostEqual(math.hypot(*way), 1.0)

    def test_the_outlet_on_each_side_never_by_the_inlet(self):
        for side in ru.SIDES:
            s = ru.shape({"outlet": side})
            self.assertGreater(math.dist(s.inlet[:2], s.outlet[:2]), 0.5)
            self.assertAlmostEqual(Polygon([(0, 0), (s.w, 0), (s.w, s.d), (0, s.d)]).exterior.distance(Point(s.outlet[:2])), 0.0, places=6)

    def test_an_appliance_like_the_others(self):
        self.assertEqual(ca.APPLIANCES[ca.RAIN_TANK][0], "IfcTank")
        s = ru.shape()
        w, d, h = ca.APPLIANCES[ca.RAIN_TANK][3]
        self.assertTrue(abs(w - s.w) < 0.06 and abs(d - s.d) < 0.06 and abs(h - (ru.PROUD - s.bottom)) < 0.10, (s.w, s.d, s.dug, w, d, h))


# ---------------------------------------------------------------- where it goes

class Places(unittest.TestCase):
    """The last chamber at (-0.5, -2.35): the ways its pipe may leave are along x."""

    def at(self, start=(-0.5, -2.35), yard=box(-15, -15, 25, 22), house_=HOUSE, solid=box(-1.3, -2.7, 0.2, -1.1), pipes_=Polygon(), angle=0.0, **more):
        shapes = [ru.shape(dict(ru.FIRST, litres=2800.0, turned=k)) for k in (False, True)]
        return rl.place(start, [(1.0, 0.0), (-1.0, 0.0)], shapes, yard.difference(house_), house_, solid, pipes_, angle, **more), shapes

    def test_off_the_house_and_off_the_chamber(self):
        got, shapes = self.at()
        body = Polygon(got.corners)
        self.assertAlmostEqual(body.area, shapes[got.turned].w * shapes[got.turned].d, places=6)
        self.assertGreaterEqual(body.distance(HOUSE), rl.FROM_HOUSE - 1e-6)
        self.assertAlmostEqual(body.distance(HOUSE), got.off, places=6)
        self.assertGreaterEqual(body.distance(box(-1.3, -2.7, 0.2, -1.1)), rl.CLEAR - 1e-6)
        self.assertEqual(got.way[0], (-0.5, -2.35))
        self.assertLess(body.exterior.distance(Point(got.way[-1])), 1e-6)

    def test_no_room(self):
        self.assertIsNone(self.at(yard=box(-1.5, -3.0, 11.5, 8.5))[0])
        self.assertIsNone(self.at(fits=lambda corners: False)[0])

    def test_never_under_the_house_nor_in_its_yard(self):
        """The plan of the walls alone: what they close is the house too."""
        ring = HOUSE.difference(HOUSE.buffer(-0.2))
        got, _shapes = self.at(house_=ring)
        self.assertFalse(Polygon(got.corners).intersects(HOUSE))

    def test_a_way_with_a_turn(self):
        wall = box(-15, -2.0, 25, -1.0).union(box(0.6, -5.0, 25, 0)).union(box(-15, -5.0, -1.6, 0))
        got, _shapes = self.at(start=(-0.5, -2.8), solid=wall, pipes_=wall, yard=box(-15, -15, 25, 22))
        self.assertIsNone(got)                                                                  # (both its ways are shut)
        got, _shapes = self.at(start=(-0.5, -5.6), solid=wall.union(box(1.0, -9.0, 1.2, -5.2)), pipes_=wall)
        self.assertIsNotNone(got)

    def test_as_the_building_is_turned(self):
        a = math.radians(27)
        turn = lambda g: __import__("shapely").affinity.rotate(g, 27, origin=(0, 0))            # noqa: E731
        c, s = math.cos(a), math.sin(a)
        shapes = [ru.shape(dict(ru.FIRST, litres=2800.0))]
        got = rl.place((-0.5 * c + 2.35 * s, -0.5 * s - 2.35 * c), [(c, s), (-c, -s)], shapes, turn(box(-15, -15, 25, 22)).difference(turn(HOUSE)), turn(HOUSE),
                       turn(box(-1.3, -2.7, 0.2, -1.1)), Polygon(), a)
        self.assertGreaterEqual(Polygon(got.corners).distance(turn(HOUSE)), rl.FROM_HOUSE - 1e-6)
        self.assertAlmostEqual((got.degrees - 27) % 90, 0.0, places=6)


# ---------------------------------------------------------------- the pipes to the taps

class Taps(unittest.TestCase):

    def net(self, goals, house_=HOUSE, others=(), boxes=(), yard=None, heights=(-0.30,), start=(1.4, -1.85), way=(0.0, 1.0)):
        return rl.network(start, way, goals, rl.ground_of(house_, yard, 0.0, boxes), list(others), list(heights), 0.0125)

    def test_round_the_house_never_through_it(self):
        for shape in (HOUSE, HOUSE.difference(HOUSE.buffer(-0.2))):
            got = self.net([(1.4, -0.04), (8.0, 7.04)], shape)
            self.assertEqual((got.lost, len(got.runs)), ([], 2))
            for r in got.runs:
                self.assertLess(LineString(r.points).intersection(HOUSE).length, 1e-6)
                self.assertTrue(all(abs(a[0] - b[0]) < 1e-6 or abs(a[1] - b[1]) < 1e-6 for a, b in zip(r.points, r.points[1:])))

    def test_all_round_an_L(self):
        """Into the corner of an L, past its far ends: the way is looked for all round it."""
        shape = Polygon([(0, 0), (12, 0), (12, 6), (6, 6), (6, 12), (0, 12)])
        got = self.net([(1.4, -0.04), (6.04, 7.5)], shape)
        self.assertEqual(got.lost, [])
        self.assertLess(max(LineString(r.points).intersection(shape).length for r in got.runs), 1e-6)

    def test_one_straight_before_the_tank(self):
        got = self.net([(1.4 + 4e-6, -0.04)])
        self.assertEqual(len(got.runs[0].points), 2)
        self.assertEqual(self.net([(1.4, -0.04)], yard=box(-3, -3, 13, 10)).lost, [])
        self.assertEqual(self.net([(1.4, -0.04)], yard=box(-3, -3, 13, -1.0)).lost, [0])        # (never out of the lot)

    def test_no_way(self):
        court = box(-3, -3, 13, 10).difference(box(4, 3, 6, 5))
        self.assertEqual(self.net([(1.0, -3.04), (5.0, 3.04)], court, start=(1.0, -5.0)).lost, [1])

    def test_how_many_each_length_serves(self):
        got = self.net([(1.4, -0.04), (9.0, -0.04), (8.0, 7.04)])
        self.assertEqual((got.runs[0].taps[0][1], sum(r.taps[-1][1] for r in got.runs)), (3, 3))
        for r in got.runs:
            counts = [n for _f, n in r.taps]
            self.assertEqual(counts, sorted(counts, reverse=True))
            self.assertAlmostEqual(r.taps[-1][0], sum(math.dist(a, b) for a, b in zip(r.points, r.points[1:])))
        lost, way = rl.longest(got, 0.9)
        self.assertTrue(lost > 0 and way[0][1] >= 1)

    def test_over_a_drain_and_under_the_drinking_water(self):
        drain, water = rl.Other((-5, -1.0, -0.9), (15, -1.0, -0.95), 0.055), rl.Other((-5, -1.0, -0.6), (15, -1.0, -0.6), 0.0125, True)
        self.assertEqual(rl.shut([drain], -0.30, 0.0125), [])
        self.assertEqual(len(rl.shut([drain], -0.86, 0.0125)), 1)
        self.assertEqual(len(rl.shut([water], -0.30, 0.0125)), 1)                               # (never over it)
        self.assertEqual(rl.shut([water], -0.75, 0.0125), [])
        got = self.net([(1.4, -0.04)], others=[water], heights=(-0.30, -0.75))
        self.assertEqual((got.lost, got.z), ([], -0.75))

    def test_clear_of_the_others(self):
        other = rl.Other((0, 0, -0.8), (5, 0, -0.8), 0.055)
        self.assertFalse(rl.clear((2, -1, -0.82), (2, 1, -0.82), 0.0125, [other]))
        self.assertTrue(rl.clear((2, -1, -0.60), (2, 1, -0.60), 0.0125, [other]))
        self.assertFalse(rl.clear((2, 1, -0.6), (2, 2, -0.6), 0.0125, [], [[(1, 1.5), (3, 1.5), (3, 3), (1, 3)]]))

    def test_far_from_each_other(self):
        spots = [(float(x), 0.0) for x in range(11)]
        self.assertEqual(rl.spread(spots, 3, (2.1, -3.0)), [2, 10, 6])
        self.assertEqual((rl.spread(spots, 0, (0, 0)), rl.spread([], 2, (0, 0)), len(rl.spread(spots[:2] + [(0.5, 0)], 3, (0, 0)))), ([], [], 2))

    def test_the_pump(self):
        self.assertEqual((ru.taps_for(34.0), ru.taps_for(41.0), ru.taps_for(3.0)), (1, 2, 1))
        self.assertAlmostEqual(ru.flow_for(1), 0.45)
        self.assertTrue(0.45 < ru.flow_for(2) < 0.90)
        asked = ru.pump_for(1, 2.5, 1.0)
        self.assertAlmostEqual(asked.head, 2.5 + 150 / 9.80665 + 1.0, delta=0.03)
        for n in (1, 2, 3, 6):
            self.assertLessEqual(ru.ws.velocity(ru.flow_for(n), ru.size_for(n)[2]), ru.ws.V_MAX + 1e-9)


# ---------------------------------------------------------------- on a project

class Project(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.doc, cls.first = kept()

    def test_laid_joined_and_right(self):
        doc = self.doc
        self.assertEqual((faults(doc), [f.code for f in mep.graph(doc).findings], clash_names(doc)), ([], [], []))
        self.assertEqual(doc.ifc.validate(express_rules=True), [])
        self.assertEqual((len(mr.networks(doc)), len(mu.networks(doc)), len(taps(doc))), (1, 1, 1))
        self.assertEqual((self.first["count"][mu.TANK], self.first["count"][mu.TAP], self.first["reuse"]["filled"], self.first["reuse"]["taps"]), (1, 1, True, 1))
        self.assertTrue(all(joined for p in mu.pieces(doc) for _a, _w, joined in p.ports.values()))

    def test_as_much_as_was_asked(self):
        one, r = tank(self.doc), mr.report(self.doc).reuse
        self.assertAlmostEqual(r.area, 88.0, delta=0.5)
        self.assertAlmostEqual(mu.litres_of(one), ru.need(KEEP, r.area).litres, delta=60)
        self.assertEqual((round(r.need.litres), self.first["reuse"]["limits"]), (round(ru.need(KEEP, r.area).litres), ["rain_limits"]))
        self.assertAlmostEqual(r.pump.head, self.first["reuse"]["pump"]["head"], delta=0.35)
        self.assertAlmostEqual(r.pump.flow, 0.45)

    def test_it_fills_first_and_the_rest_goes_on(self):
        """The pipe to the tank leaves the way out by a tee that looks down; its water is no higher than what goes on."""
        doc, one = self.doc, tank(self.doc)
        inlet, high = one.ports["rain"][0][2], one.back[2] + ru.shape(one.data).high
        ends = mr.report(doc).out.ends
        self.assertLess(inlet, -ends - 0.2)
        self.assertTrue(-0.12 < high + ends < 0.05, (high, ends))

    def test_off_the_house_in_the_ground(self):
        one = tank(self.doc)
        body, s = Polygon(mu.outline(one)), ru.shape(one.data)
        self.assertGreaterEqual(body.distance(box(-0.1, -0.1, 10.1, 7.1)), rl.FROM_HOUSE - 1e-6)
        self.assertLess(s.top, -ru.UNDER_GROUND + 1e-9)
        for a, b in ours(self.doc).values():
            self.assertLess(LineString([a[:2], b[:2]]).intersection(box(-0.09, -0.09, 10.09, 7.09)).length, 1e-6)

    def test_never_with_the_drinking_water(self):
        for net, _s in mu.networks(self.doc):
            self.assertEqual(set(net.systems), {"reuse"})
        self.assertEqual({self.doc.ifc.system_of(g) for g in ours(self.doc)}, {"reuse"})

    def test_what_is_told(self):
        text = "\n".join(self.first["lines"] + run(self.doc, STATE).data["lines"])
        for key in ("formula.reuse_need", "formula.reuse_rain", "formula.reuse_pump", "concept_reuse", "keep_first", "pending.reuse_filter", "pending.reuse_balance",
                    "pending.reuse_overflow", "pending.reuse_ground", "pending.reuse_top_up", "pending.reuse_signs", "pending.reuse_quality"):
            words = t("mep.rw." + key, mixed="3", lawn="6", wash="5")
            self.assertIn(words, text)
        self.assertIn(t("mep.rw.keep_days", days="30"), text)                                   # (nobody said the days: it is told)
        self.assertNotIn("mep.", text)
        self.assertNotIn("{", text)

    def test_in_the_centre(self):
        doc, center = self.doc, mc.read(self.doc)
        rows = {r.key: r for r in {r.key: r for r in mc._sections(doc, center)}["rain"].rows}
        mine = {p.guid for p in mu.pieces(doc)}
        self.assertTrue(mine <= set(rows["rain|reuse"].ids) and mine <= set(center.pieces))
        self.assertEqual(center.pieces[tank(doc).guid].systems, ("rain", "reuse"))
        said = [r.key for s in mc._sections(doc, center) for r in s.rows]
        self.assertIn("pending|rain|reuse_filter", said)

    def test_on_paper(self):
        doc, found = self.doc, md.read(self.doc)
        self.assertEqual(set(found.kept), {tank(doc).guid})
        said = {}
        for kind, ref in [v for v in md.views(doc) if v[1].split("|")[0] in ("rain", "reuse")]:
            pic = drawings.of_view(doc, kind, ref, "x").net
            said.setdefault((kind, ref.split("|")[0]), set()).update(line for x in pic.labels for line in x.lines)
            said[kind, ref.split("|")[0]] |= {x.text for x in [*pic.legend, *pic.marks]}
        for kind in (md.PLAN, md.SCHEME, md.ISO):
            for which in ("rain", "reuse"):
                self.assertIn("RAP", said[kind, which], (kind, which))
            self.assertTrue(any(s.startswith(t("appliance.garden_tap")) for s in said[kind, "reuse"]), (kind, said[kind, "reuse"]))
            self.assertTrue(any("25" in s for s in said[kind, "reuse"]), kind)
        self.assertIn("2,8 m³", said[md.PLAN, "reuse"])

    def test_in_the_descriptive_report(self):
        page = networks_report.report_html(self.doc)
        self.assertIn(t("mep.rw.keep_title"), page)
        self.assertIn(t("mep.rw.concept_reuse"), page)
        self.assertNotIn("mep.rw", page)

    def test_no_bend_of_90_in_the_rains_pipes(self):
        for a, b in pipes(self.doc).values():
            flat, up = math.dist(a[:2], b[:2]), abs(a[2] - b[2])
            self.assertTrue(flat < 0.005 or up / flat < 0.05 or 0.9 < up / flat < 1.1, (a, b))


class Again(unittest.TestCase):

    def test_run_again_nothing_changes_and_all_undone(self):
        doc = house(storeys=2)
        steps = len(doc._undo)
        run(doc, GENERATE, **KEEP)
        self.assertEqual(len(doc._undo), steps + 1)
        before = picture(doc), sorted(ours(doc).values())
        self.assertEqual((run(doc, GENERATE).data["settled"], (picture(doc), sorted(ours(doc).values()))), (False, before))
        run(doc, UPDATE)
        self.assertEqual(((picture(doc), sorted(ours(doc).values())), len(doc._undo)), (before, steps + 1))
        doc.undo()
        self.assertEqual((mu.pieces(doc), pipes(doc), mep.settings(doc)["reuse_garden"]), ([], {}, 0.0))

    def test_asked_no_more_it_goes(self):
        doc, _got = kept()
        run(doc, GENERATE, reuse_garden=-1)
        self.assertEqual((mu.pieces(doc), ours(doc), faults(doc)), ([], {}, []))
        self.assertTrue(mo.chambers(doc))

    def test_cleared_with_the_rain(self):
        doc, _got = kept()
        run(doc, CLEAR, what="rain")
        self.assertEqual((mu.pieces(doc), ours(doc), pipes(doc), things(doc)), ([], {}, {}, []))

    def test_another_volume(self):
        doc, _got = kept()
        steps = len(doc._undo)
        got = run(doc, TANK_CMD, element=tank(doc).guid, m3=6).data
        self.assertAlmostEqual(mu.litres_of(tank(doc)), 6000, delta=30)
        self.assertEqual((faults(doc), clash_names(doc), len(doc._undo), got["reuse"]["taps"]), ([], [], steps + 1, 1))
        run(doc, GENERATE)
        self.assertAlmostEqual(mu.litres_of(tank(doc)), 6000, delta=30)                         # (it is the project's from then on)
        with self.assertRaises(AssertionError):
            run(doc, TANK_CMD, element=taps(doc)[0].guid, m3=6)
        run(doc, LOCK, elements=[tank(doc).guid])
        with self.assertRaises(AssertionError):
            run(doc, TANK_CMD, element=tank(doc).guid, m3=4)


class Said(unittest.TestCase):

    def test_nobody_asks_for_it(self):
        doc = house()
        run(doc, GENERATE, **{k: v for k, v in KEEP.items() if k != "reuse_garden"})
        self.assertEqual((mu.pieces(doc), ours(doc)), ([], {}))
        self.assertNotIn(t("mep.rw.concept_reuse"), "\n".join(run(doc, STATE).data["lines"]))

    def test_where_the_rest_goes_has_to_be_said(self):
        doc = house()
        got = run(doc, GENERATE, rain=150, reuse_garden=80).data
        self.assertEqual((codes(got), mu.pieces(doc), got["reuse"]), (["reuse_to"], [], None))

    def test_with_no_rain_of_the_year_it_is_told(self):
        doc, got = kept(rain_year=0)
        self.assertIn(t("mep.rw.keep_no_year"), got["lines"])
        self.assertAlmostEqual(got["reuse"]["litres"], 80 * 3 * 30, delta=60)

    def test_a_small_lot(self):
        doc = house(storeys=2)
        doc.ifc.set_lot([(-1.5, -2.0), (11.5, -2.0), (11.5, 8.5), (-1.5, 8.5)])
        got = run(doc, GENERATE, **KEEP).data
        self.assertEqual((codes(got), mu.pieces(doc), faults(doc)), (["tank_no_room"], [], []))
        self.assertTrue(mo.chambers(doc))                                                       # (the rest of it is made all the same)

    def test_in_the_lot(self):
        doc = house(storeys=2)
        doc.ifc.set_lot([(-6, -7), (16, -7), (16, 13), (-6, 13)])
        run(doc, GENERATE, **KEEP)
        lot = box(-6, -7, 16, 13)
        self.assertTrue(lot.buffer(-rl.FROM_LIMIT + 1e-6).contains(Polygon(mu.outline(tank(doc)))))
        for a, b in ours(doc).values():
            self.assertTrue(lot.contains(LineString([a[:2], b[:2]])) if math.dist(a[:2], b[:2]) > 1e-3 else True)
        self.assertEqual(faults(doc), [])

    def test_numbers_out_of_bounds(self):
        doc = house()
        for bad in ({"reuse_garden": 0.5}, {"reuse_days": 400}, {"reuse_litres": 200}, {"rain_year": 2}, {"garden_kind": "rice"}):
            with self.assertRaises(AssertionError):
                run(doc, GENERATE, **dict(KEEP, **bad))
        self.assertEqual(set(cx.REUSE), {"reuse_garden", "reuse_paving", "reuse_days", "rain_year", "reuse_litres"})

    def test_in_english(self):
        i18n.set_language("en")
        try:
            doc, got = kept()
            text = "\n".join(got["lines"] + run(doc, STATE).data["lines"]).lower()
            self.assertIn("garden tap", text)
            for word in ("reservat", "torneira", "chuva", "mep."):
                self.assertNotIn(word, text)
        finally:
            i18n.set_language("pt")


class Sides(unittest.TestCase):

    def right(self, doc):
        self.assertEqual((faults(doc), [f.code for f in mep.graph(doc).findings], clash_names(doc)), ([], [], []))
        self.assertTrue(run(doc, GENERATE).data["settled"] is False)

    def test_each_side(self):
        for side in ("up", "left", "right"):
            doc, got = kept(rain_side=side)
            self.assertTrue(got["reuse"]["filled"] and got["reuse"]["taps"], side)
            self.right(doc)

    def test_the_other_ways_out(self):
        for to in ("ground", "street"):
            doc, got = kept(rain_to=to, rain_depth=0)
            self.assertTrue(got["reuse"]["filled"] and got["reuse"]["taps"], to)
            self.right(doc)

    def test_a_house_turned(self):
        a = math.radians(27)
        corners = tuple((round(x * math.cos(a) - y * math.sin(a), 4), round(x * math.sin(a) + y * math.cos(a), 4)) for x, y in ((0, 0), (10, 0), (10, 7), (0, 7)))
        doc = house(corners, storeys=2)
        run(doc, GENERATE, **KEEP)
        self.assertAlmostEqual((tank(doc).angle - 27) % 90, 0.0, places=3)
        self.right(doc)

    def test_an_L_shaped_one(self):
        doc = house(((0, 0), (12, 0), (12, 6), (6, 6), (6, 12), (0, 12)), storeys=2)
        got = run(doc, GENERATE, **dict(KEEP, rain_depth=2.0, reuse_garden=150)).data
        self.assertEqual(got["reuse"]["taps"], 2)
        shape = Polygon([(0, 0), (12, 0), (12, 6), (6, 6), (6, 12), (0, 12)]).buffer(0.09, join_style=2)
        for a, b in ours(doc).values():
            self.assertLess(LineString([a[:2], b[:2]]).intersection(shape).length, 1e-6)
        self.right(doc)

    def test_two_compartments(self):
        doc, _got = kept(reuse_litres=30000, rain_depth=2.0)
        self.assertEqual((ru.shape(tank(doc).data).cells, round(mu.litres_of(tank(doc)) / 100)), (2, 300))
        self.assertEqual(doc.ifc.validate(express_rules=True), [])
        self.right(doc)


class ByHand(unittest.TestCase):

    def test_the_tank_deleted_stays_so(self):
        doc, _got = kept()
        bim.delete(doc, [tank(doc).guid])
        got = run(doc, GENERATE).data
        self.assertEqual((codes(got), mu.pieces(doc), ours(doc), faults(doc)), (["tank_deleted"], [], {}, []))
        run(doc, GENERATE, reuse_garden=80)                                                     # (asked for again: it is back)
        self.assertIsNotNone(tank(doc))

    def test_a_tap_deleted_stays_so(self):
        doc, _got = kept()
        bim.delete(doc, [taps(doc)[0].guid])
        got = run(doc, GENERATE).data
        self.assertEqual((codes(got), taps(doc), faults(doc)), (["taps_deleted"], [], ["no_taps"]))
        self.assertNotIn(t("mep.rw.formula.reuse_pump"), got["lines"])

    def test_the_tank_moved_is_gone_to(self):
        doc, _got = kept()
        one = tank(doc)
        for dx, dy in ((0.4, 0.0), (0.8, -1.0)):
            move(doc, [one.guid], dx=dx, dy=dy)
            at = tank(doc).back
            got = run(doc, GENERATE).data
            now = tank(doc)
            self.assertEqual((now.guid, now.back, now.state), (one.guid, at, "by_hand"))
            self.assertTrue(got["reuse"]["filled"] and all(j for _a, _w, j in now.ports.values()), (dx, got["notes"]))
            self.assertEqual((faults(doc), clash_names(doc)), ([], []))

    def test_a_tap_moved_is_not_doubled(self):
        doc, _got = kept()
        one = taps(doc)[0]
        move(doc, [one.guid], dx=1.0)
        run(doc, GENERATE)
        self.assertEqual(([p.guid for p in taps(doc)], faults(doc), clash_names(doc)), ([one.guid], [], []))

    def test_his_own_tank(self):
        doc = house(storeys=2)
        own = bim.add_appliance(doc, np.array((3.0, -4.6, 0.0)), "rain_tank", 180.0)
        got = run(doc, GENERATE, **KEEP).data
        self.assertEqual(([p.guid for p in mu.pieces(doc) if p.kind == mu.TANK], got["reuse"]["tank"], got["reuse"]["filled"]), ([own], own, True))
        self.assertEqual((faults(doc), clash_names(doc)), ([], []))
        run(doc, CLEAR, what="rain")
        self.assertEqual([p.guid for p in mu.pieces(doc)], [own])

    def test_one_too_high_is_told_and_not_moved(self):
        doc = house(storeys=2)
        own = bim.add_appliance(doc, np.array((3.0, -4.6, 0.0)), "rain_tank", 180.0)
        move(doc, [own], dz=0.8)
        got = run(doc, GENERATE, **KEEP).data
        note = next(n for n in got["notes"] if n["code"] == "tank_high")
        self.assertGreater(note["cm"], 20)
        self.assertIn(t("mep.rw.keep_dry", name=doc.get(own).name, m3="5,0"), got["lines"])
        self.assertIn("tank_dry", faults(doc))


class Locked(unittest.TestCase):

    def test_the_pipes_locked_and_the_rain_by_another_side(self):
        doc, _got = kept()
        before = sorted(ours(doc).values())
        run(doc, LOCK_PIPES, elements=[next(iter(ours(doc)))])
        one = tank(doc)
        run(doc, GENERATE, rain_side="right")
        self.assertEqual((sorted(ours(doc).values()), tank(doc).back), (before, one.back))
        run(doc, CLEAR, what="rain")
        self.assertEqual((sorted(ours(doc).values()), tank(doc).guid), (before, one.guid))

    def test_the_collectors_locked_no_tank_is_put(self):
        doc = house(storeys=2)
        run(doc, GENERATE, **{k: v for k, v in KEEP.items() if k != "reuse_garden"})
        run(doc, LOCK_PIPES, elements=[next(iter(pipes(doc)))])
        before = picture(doc)
        got = run(doc, GENERATE, reuse_garden=80).data
        self.assertIn("tank_out_stays", codes(got))
        self.assertEqual((mu.pieces(doc), picture(doc)), ([], before))


class Apart(unittest.TestCase):
    """The drinking water and the water that is not."""

    def with_water(self):
        doc = house(storeys=2)
        level = min(doc.storeys(), key=lambda s: s[2])
        doc.active_storey = level[0]
        bim.add_room(doc, (5.0, 3.0), "WC")
        for x, kind in ((4.0, "wc"), (5.2, "basin")):
            bim.add_fixture(doc, np.array((x, 0.11, level[2])), kind, 0.0)
        run(doc, "doc.mep.water.generate", what="all", water_side="down", sewer_side="down")
        return doc

    def test_beside_the_water_and_the_drains(self):
        doc = self.with_water()
        run(doc, GENERATE, **KEEP)
        self.assertEqual((faults(doc), clash_names(doc)), ([], []))
        self.assertEqual([f.code for f in mep.graph(doc).findings if f.code.startswith("mixed")], [])
        before = picture(doc), sorted(ours(doc).values())
        run(doc, "doc.mep.water.generate", what="all")
        self.assertEqual((picture(doc), sorted(ours(doc).values())), before)
        run(doc, "doc.mep.water.clear")
        self.assertEqual((picture(doc), sorted(ours(doc).values())), before)                    # (the water's commands leave it alone)

    def test_joined_to_the_drinking_water_it_is_an_error(self):
        doc, _got = kept()
        mine = ours(doc)
        doc.ifc.set_system([next(iter(mine))], "cold")                                          # (one pipe of it)
        doc.revision += 1
        self.assertIn("cross", faults(doc))
        self.assertEqual(mr.report(doc).state, "problems")
        self.assertIn(("mixed_potable", "error"), [(f.code, f.level) for f in mep.graph(doc).findings])
        for net, _s in mu.networks(doc):
            doc.ifc.set_system([g for g in net.members if mep.graph(doc).nodes[g].kind != "equipment"], "cold")
        doc.revision += 1
        self.assertIn("tap_potable", faults(doc))

    def test_water_of_another_program_is_not_taken_for_it(self):
        """A connection said to be of any water: not for drinking only when it is of one of these pieces."""
        doc = self.with_water()
        ifc = doc.ifc
        basin = next(o.id for o in doc.objects.values() if o.ifc_class == "IfcSanitaryTerminal")
        port = next(p for p in ifc.ports(basin) if ifc.port_system(p) == "cold")
        port.SystemType = "WATERSUPPLY"
        self.assertIsNone(ifc.port_system(port))
        own = bim.add_appliance(doc, np.array((3.0, -0.1, 0.0)), "garden_tap", 0.0)
        self.assertEqual([ifc.port_system(p) for p in ifc.ports(own)], ["reuse"])

    def test_it_is_no_tank_of_drinking_water(self):
        from arqbim.model import mep_supply
        doc, _got = kept()
        self.assertFalse(doc.ifc.is_supply(tank(doc).guid))
        self.assertEqual(mep_supply.loads(doc), [])


class Sheets(unittest.TestCase):

    def test_a_sheet_of_it(self):
        doc, _got = kept()
        self.assertTrue(run(doc, SHEETS, what="drains").data)
        refs = {v[1].split("|")[0] for v in md.views(doc)}
        self.assertTrue({"rain", "reuse"} <= refs)


if __name__ == "__main__":
    unittest.main()
