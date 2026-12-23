"""0.730 — AutoMEP's tanks and pumps: how much water is kept and in what (arqbim/core/mep/storage.py), what a pump is asked for
and whether one of a given curve does it (pumping.py), where they stand and how the water goes through them (supply.py), and
all of it on a project (arqbim/model/mep_supply.py, mep_supply_commands.py): the numbers against ones worked out by hand, the
two scenarios of the request (a raised tank; a tank below with a pump), nothing doubled when run again, what the architect
put, moved or locked left alone, and what was not said asked for instead of made up."""

import math
import os
import re
import sys
import tempfile
import unittest

import numpy as np
from shapely.geometry import Polygon, box

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim import i18n  # noqa: E402
from arqbim.core import water_supply as ws  # noqa: E402
from arqbim.core.appliances import PUMP, TANK  # noqa: E402
from arqbim.core.automation import native  # noqa: E402
from arqbim.core.mep import pumping as pu  # noqa: E402
from arqbim.core.mep import storage as so  # noqa: E402
from arqbim.core.mep import supply as sy  # noqa: E402
from arqbim.core.mep import texts  # noqa: E402
from arqbim.i18n import t  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import automation, bim, commands, mep, mep_size, mep_supply as ms, networks_report  # noqa: E402
from arqbim.model import mep_center as mc, mep_water as mw, water_calc as wc  # noqa: E402
from arqbim.model.document import Document  # noqa: E402
from test_mep_water import house, pipes, run  # noqa: E402

SAID = {"occupants": 4, "days": 2, "water_side": "down"}


class Storage(unittest.TestCase):
    def test_the_volume_is_people_times_litres_times_days(self):
        self.assertEqual(so.daily(4, 100), 400.0)
        self.assertEqual(so.volume(4, 3, 100), 1200.0)
        self.assertEqual(so.volume(4, 3, 100, reserve=500, growth=25), 2000.0)       # (1200 · 1,25 + 500)
        self.assertEqual(so.volume(4, 2), 4 * so.LITRES * 2)
        self.assertEqual(so.days_of(2000, 4, 100, reserve=800), 3.0)
        self.assertEqual(so.days_of(300, 4, 100, reserve=800), 0.0)
        self.assertAlmostEqual(so.fill_flow(2880, 8), 0.1)

    def test_a_tank_holds_what_it_is_for_and_weighs_what_it_holds(self):
        for place in so.PLACES:
            for litres in (200, 750, 1500, 3000, 12000, 60000):
                s = so.shape(litres, place)
                self.assertGreaterEqual(s.litres, litres - 1e-6, (place, litres))
                self.assertLess(s.litres, litres * 1.05 + 90.0, (place, litres))
                inside = s.cells * s.cell * (s.d - 2 * s.wall)
                self.assertAlmostEqual(s.litres, inside * (s.top - s.low) * 1000.0, 3)
                self.assertAlmostEqual(s.weight, (s.litres / 1000.0 + inside * so.DEAD) * 9.81, 3)
                self.assertAlmostEqual(s.load * s.w * s.d, s.weight, 6)
                self.assertGreaterEqual(s.cell, so.NARROW - 1e-9)
                self.assertEqual(s.cells, 2 if litres >= so.CELLS_FROM else 1)
                self.assertGreaterEqual(s.top - s.low, 0.0)
                self.assertLessEqual(s.top + so.FREE + s.wall, s.bottom + s.h + 1e-6)
        self.assertAlmostEqual(so.shape(1500, "buried").bottom + so.shape(1500, "buried").h, so.OVER_GROUND, 4)
        self.assertEqual(so.shape(10).litres >= so.LEAST, True)

    def test_the_water_comes_in_over_its_highest_and_goes_out_over_what_settles(self):
        for litres in (300, 1500, 9000):
            s = so.shape(litres, "outside")
            at = {name: p for name, p, _system in so.ports(s)}
            self.assertGreater(at["cold"][2], s.top)
            self.assertLess(at["outlet"][2], s.low + 1e-9)
            self.assertGreater(at["outlet"][2], s.bottom + s.wall)
            self.assertTrue(all(0.0 < p[0] < s.w and p[1] == 0.0 for p in at.values()))

    def test_two_tanks_the_upper_one_a_days_water_at_the_most(self):
        for total, a_day, want in ((3000, 500, (2500, 500)), (800, 500, (400, 400)), (600, 100, (400, 200)), (5000, 625, (4375, 625))):
            self.assertEqual(so.split(total, a_day), want)

    def test_what_stands_on_the_building_asks_for_its_check(self):
        self.assertIn("structure", so.asks("roof"))
        self.assertIn("structure", so.asks("inside"))
        self.assertNotIn("structure", so.asks("outside"))
        self.assertNotIn("structure", so.asks("buried"))
        for place in so.PLACES:
            for code in ("overflow", "purge", "vent", "clean", "float"):    # (the request's: access, cleaning, draining, air)
                self.assertIn(code, so.asks(place))
        self.assertIn("salt", so.asks("roof", marine=True))


class Pumping(unittest.TestCase):
    def test_head_power_and_suction_by_hand(self):
        self.assertAlmostEqual(pu.head_between(196.2, 0.0), 20.0)
        self.assertAlmostEqual(pu.head_between(196.2, 98.1, 2.0), 12.0)
        asked = pu.Asked(1.0, 20.0, 15.0, 0.0)
        self.assertAlmostEqual(asked.power, 196.2)                      # (9,81 · 1 l/s · 20 m)
        self.assertAlmostEqual(asked.npsh, 10.09)
        self.assertAlmostEqual(pu.Asked(1.0, 20.0, 15.0, -19.62).npsh, 8.09)
        self.assertAlmostEqual(pu.energy(1000.0, 36.0, 0.5), 9.81 * 36.0 / 3600.0 / 0.5)

    def test_a_curve_is_read_as_the_sheet_gives_it(self):
        points = pu.parse("0:45; 1,8:43 ; 3.6 : 38 : 41 : 1,5")
        self.assertEqual([(round(p.flow, 6), p.head) for p in points], [(0.0, 45.0), (0.5, 43.0), (1.0, 38.0)])
        self.assertEqual((points[2].efficiency, points[2].npsh, points[1].efficiency), (0.41, 1.5, None))
        self.assertEqual(pu.parse(pu.written(points)), points)
        self.assertEqual(pu.parse(""), [])
        for text, code in (("2:30", "few"), ("0:45; x:3", "number"), ("0:45; 5", "number"), ("2:40; 1:45", "order"), ("0:20; 1:40", "order"),
                           ("0:45; 900:10", "range"), ("0:45; 2:40:120", "range")):
            with self.assertRaises(pu.BadCurve) as caught:
                pu.parse(text)
            self.assertEqual(caught.exception.args[0], code, text)

    def test_where_the_curve_and_the_network_meet(self):
        # (a curve straight from 30 m to 20 m between 0 and 2 l/s: 30 − 5 Q; a network of 25 m whatever the flow: 1 l/s)
        points = [pu.Point(0.0, 30.0, 0.2, 1.0), pu.Point(2.0, 20.0, 0.6, 3.0)]
        duty = pu.duty(points, pu.Asked(0.8, 25.0, 25.0, 0.0), 600.0)
        self.assertAlmostEqual(duty.flow, 1.0, 6)
        self.assertAlmostEqual(duty.at, 25.0, 6)
        self.assertAlmostEqual(duty.head, 26.0, 6)
        self.assertAlmostEqual(duty.efficiency, 0.4, 6)
        self.assertAlmostEqual(duty.shaft, 9.81 * 25.0 / 0.4, 4)
        self.assertEqual((duty.codes, duty.fits), ([], True))
        self.assertAlmostEqual(pu.network_head(pu.Asked(1.0, 25.0, 15.0, 0.0), 2.0), 15.0 + 10.0 * 2 ** 1.75)

    def test_what_is_against_a_pump(self):
        points = pu.parse("0:30; 7.2:20:50:3")
        self.assertIn("short", pu.duty(points, pu.Asked(1.0, 28.0, 20.0, 0.0)).codes)
        self.assertIn("past", pu.duty(points, pu.Asked(3.0, 10.0, 5.0, 0.0)).codes)
        for codes in (pu.duty(points, pu.Asked(1.0, 28.0, 20.0, 0.0)), pu.duty(points, pu.Asked(3.0, 10.0, 5.0, 0.0))):
            self.assertFalse(codes.fits)
        self.assertIn("over", pu.duty(points, pu.Asked(1.0, 20.0, 20.0, 400.0), 600.0).codes)        # (400 + 9,81 · 30 kPa)
        thirsty = [pu.Point(0.0, 30.0, 0.5, 9.0), pu.Point(2.0, 20.0, 0.5, 9.8)]
        self.assertIn("inlet", pu.duty(thirsty, pu.Asked(1.0, 20.0, 20.0, 0.0)).codes)
        silent = pu.duty(pu.parse("0:30; 7:20"), pu.Asked(1.0, 20.0, 20.0, 0.0))
        self.assertEqual((silent.shaft, silent.efficiency), (None, None))                  # (not made up)
        self.assertEqual(set(silent.codes), {"no_efficiency", "no_npsh"})


def station(name, tank, raised=False, room=None, at=(0.0, 0.0)):
    x, y = at
    return sy.Station(name, tank, (x, y, 0.5), (x + 0.5, y, 0.15), (0.0, 1.0), 0.0, 0, raised, room)


class Places(unittest.TestCase):
    """Where they stand, on a plain 10 × 8 m building whose lower side is the one the water comes in by."""

    FOOT = Polygon(box(0, 0, 10, 8))
    ITEMS = [sy.Item("low", 1.6, 1.1, 1.6, 0.2, 1.4), sy.Item("pump", 0.5, 0.35, 0.6, 0.1, 0.4)]

    def ground(self, openings=(), towards=((2.0, 0.5),), lot=None, obstacles=(), items=None):
        return sy.place_ground(items or self.ITEMS, ["down"], 0.0, list(towards), self.FOOT, [("r", box(0.1, 0.1, 9.9, 7.9), "sanitario")],
                               list(openings), [], list(obstacles), lot)

    @staticmethod
    def rings(items, spots):
        out = []
        for item, spot in zip(items, spots):
            a = math.radians(spot.angle)
            x, y = np.array((math.cos(a), math.sin(a))), np.array((-math.sin(a), math.cos(a)))
            back = np.asarray(spot.back)
            out.append(Polygon([tuple(back + x * dx + y * dy) for dx, dy in (
                (-item.w / 2, 0), (item.w / 2, 0), (item.w / 2, item.d), (-item.w / 2, item.d))]))
        return out

    def test_the_order_of_the_water(self):
        a, b, c, d = station("a", True), station("b", False), station("c", True, True), station("d", False, True)
        self.assertEqual([s.id for s in sy.in_order([d, c, b, a])[0]], ["a", "b", "c", "d"])
        order, extra = sy.in_order([station("z", True), station("a", True), b])
        self.assertEqual(([s.id for s in order], [s.id for s in extra]), (["a", "b"], ["z"]))

    def test_no_pipe_goes_back_over_itself(self):
        self.assertEqual(sy._clean([(0, 0, 0), (1, 0, 0), (2, 0, 0), (2, 3, 0)]), [(0, 0, 0), (2, 0, 0), (2, 3, 0)])
        self.assertEqual(sy._clean([(0, 0, 0), (0, 2, 0), (0, 1, 0), (0, 5, 0)]), [(0, 0, 0), (0, 5, 0)])
        self.assertEqual(sy._clean([(0, 0, 0), (1, 0, 0), (0, 0, 0), (0, 1, 0)]), [(0, 0, 0), (0, 1, 0)])
        self.assertEqual(sy._clean([(0, 0, 0), (0, 0, 0)]), [(0, 0, 0)])

    def test_outside_by_the_wall_and_out_of_the_way(self):
        spots = self.ground()
        tank, pump = self.rings(self.ITEMS, spots)
        self.assertFalse(tank.intersects(self.FOOT) or pump.intersects(self.FOOT) or tank.intersects(pump))
        self.assertAlmostEqual(tank.distance(self.FOOT), sy.GAP, 6)
        self.assertAlmostEqual(tank.distance(pump), sy.BETWEEN, 6)
        window = box(1.0, -0.1, 3.0, 0.1)
        moved = self.rings(self.ITEMS, self.ground([window]))
        before = box(1.0, -sy.DOOR, 3.0, 0.1)
        self.assertFalse(any(r.intersects(before) for r in moved))
        car = box(-1, -3, 6, -0.3)
        self.assertFalse(any(r.intersects(car) for r in self.rings(self.ITEMS, self.ground(obstacles=[car]))))

    def test_a_buried_tank_stands_as_far_as_it_goes_deep(self):
        items = [sy.Item("low", 1.6, 1.4, 1.9, 0.6, 1.0, 1.8), self.ITEMS[1]]
        tank, pump = self.rings(items, self.ground(items=items))
        self.assertAlmostEqual(tank.distance(self.FOOT), 1.8, 6)
        self.assertAlmostEqual(pump.distance(self.FOOT), sy.GAP, 6)

    def test_no_room_is_none_not_a_bad_place(self):
        self.assertIsNone(self.ground(lot=box(-0.5, -0.5, 10.5, 8.5)))
        self.assertIsNotNone(self.ground(lot=box(-5, -5, 15, 13)))

    def test_on_a_roof_whatever_the_order_the_rooms_are_read_in(self):
        items = [sy.Item("high", 1.4, 1.0, 1.3, 0.2, 1.2)]
        drops = [(2.0, 2.0), (8.0, 2.0), (5.0, 6.0), (5.0, 2.0)]
        beam = box(4.9, 0, 5.1, 8)
        found = [sy.place_roof(items, some, self.FOOT, [], [beam], 0.0) for some in (drops, drops[::-1], drops[2:] + drops[:2])]
        self.assertEqual({f[0].back for f in found}, {found[0][0].back})
        tank = self.rings(items, found[0])[0]
        self.assertTrue(self.FOOT.buffer(-sy.EDGE + 1e-6).contains(tank))
        self.assertLess(tank.centroid.distance(beam), 1.0)
        self.assertIsNone(sy.place_roof(items, drops, box(0, 0, 2, 2), [], [], 0.0))


def roofed():
    """test_mep_water's house of two storeys, with a flat slab over the first floor."""
    doc = house()
    storeys = sorted(doc.storeys(), key=lambda s: s[2])
    slab = next(s for k, s in catalog.BY_KEY.items() if k.startswith("laje"))
    doc.active_storey = storeys[1][0]
    bim.add_slab(doc, np.array((0.0, 0.0, 6.0)), 8.0, 5.0, slab)
    doc.active_storey = storeys[0][0]
    return doc


def of_class(doc, cls):
    return sorted((o for o in doc.objects.values() if o.is_bim and o.ifc_class == cls), key=lambda o: o.name)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        i18n.set_language("pt")
        cls.doc = roofed()
        cls.mark = cls.doc.undo_mark()

    def setUp(self):
        i18n.set_language("pt")

    def tearDown(self):
        i18n.set_language("pt")
        while self.doc.undo_mark() != self.mark and self.doc.can_undo():
            self.doc.undo()
        self.assertEqual((of_class(self.doc, "IfcTank"), of_class(self.doc, "IfcPump"), pipes(self.doc)), ([], [], set()))

    def place(self, scheme, **more):
        return run(self.doc, "doc.mep.supply.place", dict(SAID, scheme=scheme, **more)).data

    def made(self, scheme, size=True, **more):
        """A scheme put, its water laid — and its diameters worked out."""
        self.place(scheme, **more)
        laid = run(self.doc, "doc.mep.water.generate", {"what": "water"}).data
        self.assertEqual((laid["unjoined"], laid["loose"]), ([], 0), scheme)
        if size:
            run(self.doc, "doc.mep.size", {"what": "water"})
        return laid

    def refused(self, name, params):
        before = (self.doc.undo_mark(), set(self.doc.objects))
        result = commands.run(self.doc, name, params)
        self.assertFalse(result.ok)
        self.assertEqual((self.doc.undo_mark(), set(self.doc.objects)), before)
        return result.message


class Schemes(Base):
    def test_every_scheme_joined_and_nothing_wrong(self):
        doc = self.doc
        want = {"ground": (1, 1), "roof": (1, 0), "roof_pump": (1, 1), "both": (2, 1), "pump": (0, 1)}
        for scheme, (tanks, pumps) in want.items():
            with self.subTest(scheme):
                laid = self.made(scheme)
                self.assertEqual((len(of_class(doc, "IfcTank")), len(of_class(doc, "IfcPump"))), (tanks, pumps))
                self.assertIn(" → ".join([t("mep.supply.street"), *(o.name for o in sorted(
                    of_class(doc, "IfcTank") + of_class(doc, "IfcPump"), key=lambda o: self.order(o.id))), t("mep.supply.house")]),
                    " ".join(laid["lines"]))
                stations = {o.id for o in of_class(doc, "IfcTank") + of_class(doc, "IfcPump")}
                found = mep.graph(doc)
                self.assertEqual([f.code for f in found.findings if stations & set(f.elements)], [])
                self.assertFalse([f for f in found.findings if f.code in ("overlap", "apart", "ring_water", "open_ends", "no_entry")])
                nets = wc.networks(doc)
                self.assertEqual([net["why"] for net in nets], [""] * len(nets))
                self.assertEqual({g for net in nets for g in net["stations"]}, stations)                 # (each is fed)
                self.assertEqual({net["source"] for net in nets if net["system"] == "cold"} - {None, ""}, stations)   # …and gives)
                self.assertTrue(mw.plan(doc, "water").idle)
                self.assertEqual([c for c in mep.crossings(doc, True)[0] if (c.a in stations or c.b in stations)], [])
                self.tearDown()

    def order(self, guid):
        chain = mw.read(self.doc, "water").chain
        return [s.id for s in sy.in_order(chain.stations)[0]].index(guid)

    def test_a_raised_tank_gives_its_height(self):
        """§56, 8: a building fed by a raised tank."""
        doc = self.doc
        self.made("roof")
        tank = of_class(doc, "IfcTank")[0]
        data = doc.ifc.supply_data(tank.id)
        shape = so.shape(data["litres"], "roof")
        self.assertGreaterEqual(shape.litres, 4 * 125 * 2)
        z = doc.ifc.appliance_params(tank.id)["back"][2]
        nets = wc.networks(doc)
        net = next(n for n in nets if n["source"] == tank.id)
        rows = [r for r in wc.pressures(doc, 300.0) if r["system"] == "cold"]
        self.assertEqual(len(rows), 7 + 1)                              # (7 fixtures and the heater)
        ports = {g: next(p.at[2] for p in mep.graph(doc).nodes[g].ports if p.system == "cold" and p.flow != "out") for g in net["fixtures"]}
        for r in rows:                                  # by hand: the lowest water's height over each less what is lost
            head = z + shape.low - ports[r["guid"]] - r["loss"]
            self.assertAlmostEqual(r["pressure"], 9.81 * head, 1, r["name"])
            self.assertEqual((r["of"], r["asked"], r["mains"]), (TANK, False, False))
        self.assertEqual([r["pressure"] for r in wc.pressures(doc, 100.0)], [r["pressure"] for r in wc.pressures(doc, 500.0)])
        self.assertLess(rows[0]["pressure"], ws.P_MIN)                  # (the first floor's, right under it: too little…)
        found = mep_size.report(doc, "water")
        cold = next(n for n in found.nets if n.system == "cold" and n.fixtures)
        self.assertIn("low", dict(cold.problems))                       # …and it is told
        lines = run(doc, "doc.mep.state").data["lines"]
        told = t("mep.size.least_tank", kpa="{:.0f}".format(rows[0]["pressure"]), least="50")
        self.assertIn("  " + told, lines)
        self.assertTrue(any(t("mep.supply.structure") in line for line in lines))

    def test_a_tank_below_and_its_pump(self):
        """§56, 9: a lower tank and pumping: the pump's flow and head by hand."""
        doc = self.doc
        self.made("ground")
        found = ms.report(doc)
        pump, tank = found.pumps[0], found.tanks[0]
        flows = [ws.flow_of(wc._fixture_kind(doc.ifc, g)) for g, n in mep.graph(doc).nodes.items() if n.kind == "equipment"
                 and wc._fixture_kind(doc.ifc, g) not in (TANK, PUMP, "water_heater") for p in n.ports if p.system in ("cold", "hot")]
        self.assertAlmostEqual(pump.asked.flow, ws.design_flow(sum(flows)), 6)
        rows = [r for r in wc.pressures(doc, None)]
        self.assertAlmostEqual(min(r["pressure"] for r in rows), ws.P_MIN, 6)       # (asked so: the worst has the least there is to be)
        self.assertTrue(all(r["asked"] and r["of"] == PUMP and not r["mains"] for r in rows))
        worst = min(rows, key=lambda r: r["pressure"])
        outlet = ws.P_MIN + 9.81 * (worst["loss"] + worst["rise"])
        self.assertAlmostEqual(pump.start.needed, outlet, 6)
        shape, back = tank.shape, doc.ifc.appliance_params(tank.guid)["back"][2]
        ports = {p.flow: p.at for p in mep.graph(doc).nodes[pump.guid].ports if p.system == "cold"}
        fed = next(net["stations"][pump.guid] for net in wc.networks(doc) if pump.guid in net["stations"])
        inlet = 9.81 * (back + shape.low - ports["in"][2] - fed["loss"])
        self.assertAlmostEqual(pump.asked.inlet, inlet, 1)
        self.assertAlmostEqual(pump.asked.head, (outlet - pump.asked.inlet) / 9.81 + ports["out"][2] - ports["in"][2], 6)
        self.assertAlmostEqual(tank.fill, tank.litres / (8 * 3600.0), 6)
        self.assertIn("no_curve", pump.codes)
        self.assertEqual((pump.spec, pump.duty), (True, None))
        self.assertAlmostEqual(found.lasts, tank.litres / 500.0, 6)
        lines = run(doc, "doc.mep.supply.state").data["lines"]
        self.assertIn("  " + t("mep.supply.spec"), lines)

    def test_a_pump_by_its_curve(self):
        doc = self.doc
        self.made("ground")
        pump = of_class(doc, "IfcPump")[0]
        asked = ms.report(doc).pumps[0].asked
        good = "0:{0}; {1}:{2}:45:2; {3}:{4}:40:3".format(*(round(v, 2) for v in (
            asked.head * 1.5, 3.6 * asked.flow, asked.head * 1.2, 7.2 * asked.flow, asked.head * 0.6)))
        run(doc, "doc.mep.supply.data", {"element": pump.id, "curve": good, "maker": "Fabricante", "model": "P1", "power": 900})
        one = ms.report(doc).pumps[0]
        self.assertTrue(one.duty.fits)
        self.assertNotIn("no_curve", one.codes)
        self.assertGreater(one.duty.flow, asked.flow)
        given = pu.at_flow(pu.parse(doc.ifc.supply_data(pump.id)["curve"]), asked.flow)
        rows = wc.pressures(doc, None)
        self.assertAlmostEqual(rows[0]["pressure"], ws.P_MIN + 9.81 * (given - asked.head), 3)
        self.assertFalse(rows[0]["asked"])
        self.assertEqual(doc.ifc.point_power(pump.id), 900.0)
        weak = "0:{0}; {1}:{2}".format(*(round(v, 2) for v in (asked.head * 0.9, 7.2 * asked.flow, asked.head * 0.4)))
        lines = run(doc, "doc.mep.supply.data", {"element": pump.id, "curve": weak}).data["lines"]
        self.assertIn("short", ms.report(doc).pumps[0].codes)
        self.assertNotIn(t("mep.supply.fits"), lines)
        net = next(n for n in mep_size.report(doc, "water").nets if n.system == "cold" and n.fixtures)
        self.assertIn("low", dict(net.problems))
        self.assertIn(t("mep.supply.err.order"), self.refused("doc.mep.supply.data", {"element": pump.id, "curve": "3:20; 1:30"}))
        self.refused("doc.mep.supply.data", {"element": of_class(doc, "IfcWall")[0].id, "litres": 500})

    def test_the_mains_alone_and_a_pump(self):
        doc = self.doc
        self.made("pump")
        one = ms.report(doc).pumps[0]
        self.assertIsNone(one.asked)                                    # (what comes to it nobody said: no head made up)
        self.assertIn("no_pressure", one.codes)
        run(doc, "doc.mep.configure", {"pressure": 100})
        one = ms.report(doc).pumps[0]
        self.assertLess(one.asked.inlet, 100.0)
        self.assertAlmostEqual(one.asked.head, (one.start.needed - one.asked.inlet) / 9.81 + one.start.over, 6)


class Kept(Base):
    def test_run_again_nothing_and_other_people_the_same_tank_bigger(self):
        doc = self.doc
        self.made("ground")
        mark, tank, pump = doc.undo_mark(), of_class(doc, "IfcTank")[0], of_class(doc, "IfcPump")[0]
        again = self.place("ground")
        self.assertEqual((again["settled"], doc.undo_mark()), (False, mark))
        run(doc, "doc.mep.water.generate", {"what": "water"})
        run(doc, "doc.mep.size", {"what": "water"})
        self.assertEqual(doc.undo_mark(), mark)
        self.place("ground", occupants=8)
        self.assertEqual([o.id for o in of_class(doc, "IfcTank")], [tank.id])
        self.assertEqual([o.id for o in of_class(doc, "IfcPump")], [pump.id])
        self.assertEqual(doc.ifc.supply_data(tank.id)["litres"], 2000)
        laid = run(doc, "doc.mep.water.generate", {"what": "water"}).data
        self.assertEqual((laid["unjoined"], laid["loose"]), ([], 0))
        self.assertFalse([f for f in mep.graph(doc).findings if f.code == "apart"])
        run(doc, "doc.mep.supply.place", {"scheme": "none"})
        self.assertEqual((of_class(doc, "IfcTank"), of_class(doc, "IfcPump")), ([], []))
        run(doc, "doc.mep.water.generate", {"what": "water"})
        self.assertEqual([n["source"] or None for n in wc.networks(doc) if n["system"] == "cold"], [None])

    def test_undo_and_redo(self):
        doc = self.doc
        self.place("both")
        made = {o.id for o in of_class(doc, "IfcTank") + of_class(doc, "IfcPump")}
        self.assertEqual((len(made), mep.settings(doc)["occupants"]), (3, 4))
        doc.undo()
        self.assertEqual((of_class(doc, "IfcTank"), mep.settings(doc)["occupants"]), ([], 0))
        doc.redo()
        self.assertEqual({o.id for o in of_class(doc, "IfcTank") + of_class(doc, "IfcPump")}, made)
        self.assertTrue(ms.plan(doc, "both", {}).idle)

    def test_saved_and_opened_again(self):
        doc = self.doc
        self.made("ground")
        pump = of_class(doc, "IfcPump")[0]
        run(doc, "doc.mep.supply.data", {"element": pump.id, "curve": "0:35; 4:25:50:1,5", "units": 2, "maker": "F"})
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.ifc")
            doc.save(path)
            with open(path, encoding="utf-8", errors="ignore") as fh:
                text = fh.read()
            self.assertEqual((len(re.findall(r"=\s*IFCTANK\(", text)), len(re.findall(r"=\s*IFCPUMP\(", text))), (1, 1))
            other = Document()
            other.open(path)
        want, got = ms.report(doc), ms.report(other)
        self.assertEqual([o.guid for o in got.tanks + got.pumps], [o.guid for o in want.tanks + want.pumps])
        self.assertAlmostEqual(got.pumps[0].asked.head, want.pumps[0].asked.head, 2)
        self.assertEqual(got.pumps[0].data, want.pumps[0].data)
        self.assertTrue(ms.plan(other, "ground", {}).idle)

    def test_moved_by_hand_it_stays_and_the_pipes_go_to_it(self):
        doc = self.doc
        self.made("ground", size=False)
        tank = of_class(doc, "IfcTank")[0]
        away = np.eye(4)
        away[:2, 3] = -1.0, -1.5
        bim.transform_objects(doc, [tank.id], away, "Mover")
        where = tuple(doc.ifc.appliance_params(tank.id)["back"])
        self.assertEqual(ms.there_is(doc)["low"], (tank.id, "by_hand"))
        data = self.place("ground", occupants=6)
        self.assertIn(t("mep.supply.stays.by_hand", name=tank.name), data["lines"])
        self.assertEqual(tuple(doc.ifc.appliance_params(tank.id)["back"]), where)
        self.assertEqual(doc.ifc.supply_data(tank.id)["litres"], 1500)          # (what it holds follows the people)
        laid = run(doc, "doc.mep.water.generate", {"what": "water"}).data
        self.assertEqual((laid["unjoined"], laid["loose"]), ([], 0))
        self.assertFalse([f for f in mep.graph(doc).findings if f.code in ("apart", "overlap")])
        self.assertEqual({g for net in wc.networks(doc) for g in net["stations"]}, {o.id for o in of_class(doc, "IfcTank") + of_class(doc, "IfcPump")})

    def test_the_architects_own_serves_and_is_never_touched(self):
        doc = self.doc
        at = np.array((5.5, -2.0, 0.0))
        own = bim.add_appliance(doc, at, TANK, 180.0)
        own = own if isinstance(own, str) else getattr(own, "GlobalId", None) or getattr(own, "id", None) or of_class(doc, "IfcTank")[0].id
        run(doc, "doc.mep.supply.data", {"element": own, "litres": 5000})
        data = self.place("ground")
        self.assertIn(t("mep.supply.stays.own", name=doc.get(own).name), data["lines"])
        self.assertEqual([o.id for o in of_class(doc, "IfcTank")], [own])
        self.assertEqual(doc.ifc.supply_data(own)["litres"], 5000)
        laid = run(doc, "doc.mep.water.generate", {"what": "water"}).data
        self.assertEqual((laid["unjoined"], laid["loose"]), ([], 0))
        run(doc, "doc.mep.supply.place", {"scheme": "none"})
        self.assertEqual([o.id for o in of_class(doc, "IfcTank")], [own])       # (the pump the program put goes, the tank stays)
        self.assertEqual(of_class(doc, "IfcPump"), [])

    def test_locked_it_stays(self):
        doc = self.doc
        self.place("ground")
        tank = of_class(doc, "IfcTank")[0]
        doc.ifc._set_params(doc.ifc.by_guid(tank.id), {mw.LOCK: True})
        doc.revision += 1
        try:
            data = self.place("ground", occupants=9)
            self.assertIn(t("mep.supply.stays.locked", name=tank.name), data["lines"])
            self.assertEqual(doc.ifc.supply_data(tank.id)["litres"], 1000)
            run(doc, "doc.mep.supply.place", {"scheme": "none"})
            self.assertEqual([o.id for o in of_class(doc, "IfcTank")], [tank.id])
        finally:
            while doc.undo_mark() != self.mark and doc.can_undo():
                doc.undo()

    def test_a_tank_is_not_a_fixture_to_be_hung_on_a_pipe(self):
        doc = self.doc
        self.made("ground", size=False)
        before = pipes(doc)
        both = [o.id for o in of_class(doc, "IfcTank") + of_class(doc, "IfcPump")]
        self.assertEqual(bim.connect_to_network(doc, both), [])
        self.assertEqual(pipes(doc), before)
        needs = mep.needs(doc)
        self.assertFalse({q.id for q in needs.equipment if q.group == "sanitary"} & set(both))


class Asked(Base):
    """What was not said is asked for; what cannot be is refused, saying why."""

    def test_no_people_no_tank(self):
        message = self.refused("doc.mep.supply.place", {"scheme": "ground", "water_side": "down"})
        self.assertIn(t("mep.field.occupants").lower(), message)
        self.assertIn(t("mep.field.days").lower(), message)
        message = self.refused("doc.mep.supply.place", {"scheme": "ground", "occupants": 4, "days": 2})
        self.assertEqual(message, t("mep.supply.err.side"))
        self.refused("doc.mep.supply.place", dict(SAID, scheme="ground", days=50, occupants=5000))
        self.refused("doc.mep.supply.place", dict(SAID, scheme="ground", where="inside"))       # (no technical room there)

    def test_the_ways_there_are_change_nothing_and_say_why_not(self):
        doc = self.doc
        before = (doc.undo_mark(), set(doc.objects))
        data = run(doc, "doc.mep.supply.options", dict(SAID)).data
        self.assertEqual((doc.undo_mark(), set(doc.objects)), before)
        self.assertEqual(mep.settings(doc)["occupants"], 0)
        by = {o["scheme"]: o for o in data["options"]}
        self.assertEqual(set(by), set(sy.SCHEMES))
        self.assertIn("low", by["roof"]["against"])
        top = ms.highest(doc)[0]
        self.assertAlmostEqual(by["ground"]["pump_outlet_kpa_least"], 50 + 9.81 * (top - 0.60), 1)
        self.assertEqual(data["suggestion"], "unknown")
        self.assertEqual(run(doc, "doc.mep.supply.options", dict(SAID)).data["place"]["days"], 2)
        run(doc, "doc.mep.configure", {"water": "intermittent"})
        data = run(doc, "doc.mep.supply.options", dict(SAID)).data
        self.assertEqual(data["suggestion"], "ground")
        self.assertIn("no_store", {o["scheme"]: o for o in data["options"]}["pump"]["against"])
        self.assertIn(t("mep.supply.assumed", litres="125").strip(), " ".join(data["lines"]))
        data = run(doc, "doc.mep.supply.options", {}).data
        self.assertIn(t("mep.supply.need_people"), data["lines"])
        self.assertEqual([o["tanks"] for o in data["options"]], [[]] * 5)

    def test_a_pump_only_when_the_pressure_is_short(self):
        doc = self.doc
        run(doc, "doc.mep.configure", {"water": "continuous", "water_side": "down", "pressure": 400})
        run(doc, "doc.mep.water.generate", {"what": "water"})
        run(doc, "doc.mep.size", {"what": "water"})
        self.assertEqual(run(doc, "doc.mep.supply.options", {}).data["suggestion"], "none")
        run(doc, "doc.mep.configure", {"pressure": 60})
        self.assertEqual(run(doc, "doc.mep.supply.options", {}).data["suggestion"], "pump")

    def test_nothing_on_a_roof_that_is_not_flat_or_not_there(self):
        doc = house()
        result = commands.run(doc, "doc.mep.supply.place", dict(SAID, scheme="roof"))
        self.assertEqual((result.ok, result.message), (False, t("mep.supply.err.no_roof")))
        self.assertIn("no_roof", {o["scheme"]: o for o in run(doc, "doc.mep.supply.options", dict(SAID)).data["options"]}["roof"]["against"])
        self.assertFalse(commands.run(Document(), "doc.mep.supply.place", dict(SAID, scheme="ground")).ok)
        self.assertEqual(run(Document(), "doc.mep.supply.state").data["lines"], [])

    def test_the_place_keeps_what_was_said(self):
        doc = self.doc
        self.place("ground", litres=80, reserve=300, growth=10)
        kept = mep.settings(doc)
        self.assertEqual([kept[k] for k in ("occupants", "days", "litres", "reserve", "growth")], [4, 2.0, 80.0, 300.0, 10.0])
        self.assertEqual(doc.ifc.supply_data(of_class(doc, "IfcTank")[0].id)["litres"], round(4 * 80 * 2 * 1.1 + 300))
        self.place("ground", litres=-1, reserve=-1, growth=-1)
        self.assertEqual([mep.settings(doc)[k] for k in ("litres", "reserve", "growth")], [0.0, 0.0, 0.0])
        lines = run(doc, "doc.mep.configure", {}).data["lines"]
        self.assertTrue(any(t("mep.field.days") in line for line in lines), lines)


class Around(Base):
    """What the rest of the program makes of them."""

    def test_a_tank_is_hollow(self):
        doc = self.doc
        for cells, litres in ((1, 1500), (2, 4000)):
            self.place("ground", occupants=1, days=1, reserve=litres - 125)
            tank = of_class(doc, "IfcTank")[0]
            shape = so.shape(doc.ifc.supply_data(tank.id)["litres"], "outside")
            self.assertEqual(shape.cells, cells)
            empty = shape.cells * shape.cell * (shape.d - 2 * shape.wall) * (shape.h - 2 * shape.wall)
            solid = shape.w * shape.d * shape.h - empty
            side = min(0.25, shape.cell / 2 - 0.02, shape.d / 2 - 0.10) * 2
            solid += shape.cells * (side * side * 0.05 + math.pi * 0.03 ** 2 * 0.25)        # (its lids, its air vents)
            self.assertAlmostEqual(tank.mesh.volume(), solid, 2)
            self.assertGreater(empty * 1000.0, shape.full)
            lo, hi = tank.mesh.bounds()
            self.assertAlmostEqual(float(hi[2] - lo[2]), shape.h + 0.25, 3)
            doc.undo()

    def test_the_weight_goes_to_the_structure(self):
        doc = self.doc
        self.place("roof")
        issues = [i for i in run(doc, "doc.structure.check").data["issues"] if i["code"] == "tank"]
        tank = of_class(doc, "IfcTank")[0]
        self.assertEqual([i["element"] for i in issues], [tank.id])
        shape = so.shape(doc.ifc.supply_data(tank.id)["litres"], "roof")
        self.assertAlmostEqual(issues[0]["data"]["kn"], shape.weight, 1)
        self.assertIn("tank_load", [i.code for i in bim.analytical_model(doc).issues])
        doc.undo()
        self.place("ground")
        self.assertEqual([i for i in run(doc, "doc.structure.check").data["issues"] if i["code"] == "tank"], [])

    def test_the_pump_has_a_circuit_of_its_own(self):
        doc = self.doc
        self.place("ground")
        run(doc, "doc.mep.configure", {"power": "single"})
        run(doc, "doc.mep.electric.generate")
        pump = of_class(doc, "IfcPump")[0].id
        circuit = doc.ifc.circuit_of(pump)
        self.assertIsNotNone(circuit)
        self.assertEqual(list(doc.ifc.circuit_points(circuit)), [pump])
        self.assertNotIn("no_circuit", ms.report(doc).pumps[0].codes)

    def test_the_panel_and_the_report_tell_them(self):
        doc = self.doc
        self.made("ground")
        center = mc.read(doc)
        rows = next(s for s in mc._sections(doc, center) if s.key == "supply").rows
        self.assertEqual([r.ids[0] for r in rows], [o.id for o in of_class(doc, "IfcTank") + of_class(doc, "IfcPump")])
        painted = mc.picture(doc, center, "pressure")
        self.assertIn(t("mep.ce.said.asked"), painted.said)             # (told as what is asked of the pump, not as a result)
        self.assertEqual(len({m[1] for m in painted.labels}), 8)
        page = networks_report.report_html(doc)
        self.assertIn(t("nrep.h.storage"), page)
        self.assertIn(of_class(doc, "IfcPump")[0].name, page)

    def test_the_automation(self):
        doc, flow = self.doc, native.get("reservatorio_bomba", "pt")
        mark = doc.undo_mark()
        made = automation.run(doc, flow, {"occupants": 4, "days": 2}, automation.context_of(doc))
        self.assertEqual((made.state, made.undo_steps, doc.undo_mark()), ("done", 0, mark), made.message)
        made = automation.run(doc, flow, dict(SAID, scheme="ground", units="2"), automation.context_of(doc))
        self.assertEqual((made.state, made.undo_steps), ("done", 1), made.message)
        self.assertEqual(doc.ifc.supply_data(of_class(doc, "IfcPump")[0].id)["units"], 2)
        self.assertTrue(pipes(doc))
        self.assertEqual({g for net in wc.networks(doc) for g in net["stations"]}, {o.id for o in of_class(doc, "IfcTank") + of_class(doc, "IfcPump")})
        doc.undo()
        self.assertEqual((of_class(doc, "IfcTank"), pipes(doc)), ([], set()))

    def test_a_wall_moves_and_the_networks_follow(self):
        doc = self.doc
        self.made("ground", size=False)
        run(doc, "doc.mep.supply.data", {"element": of_class(doc, "IfcTank")[0].id, "litres": 2500})
        self.assertTrue([f for f in mep.graph(doc).findings if f.code == "apart"])
        run(doc, "doc.mep.update")
        self.assertFalse([f for f in mep.graph(doc).findings if f.code == "apart"])
        self.assertEqual([n["why"] for n in wc.networks(doc)], [""] * len(wc.networks(doc)))


class Words(unittest.TestCase):
    def test_every_word_there_is(self):
        need = ["mep.supply.scheme." + s for s in (*sy.SCHEMES, "none")] + ["mep.supply.way." + s for s in sy.SCHEMES]
        need += ["mep.supply.use." + s for s in sy.SCHEMES] + ["mep.supply.at." + p for p in so.PLACES]
        need += ["mep.supply.ask." + c for p in so.PLACES for c in so.asks(p, 1, 5000, True)]
        need += ["mep.supply.bad." + c for c in ("short", "past", "inlet", "over", "no_efficiency", "no_npsh")]
        need += ["mep.supply.code." + c for c in ("not_filled", "not_used", "no_need", "no_pressure", "no_circuit", "one")]
        need += ["mep.supply.no." + c for c in ("too_much", "no_roof", "low", "own_fill", "fill_short", "no_store")]
        need += ["mep.supply.err." + c for c in ("volume", "too_much", "no_building", "no_room", "room_small", "side", "no_wall", "no_roof", "roof_small",
                                                 "few", "number", "order", "range", "which", "between")]
        need += ["mep.supply.suggest." + c for c in ("ground", "pump", "none", "unknown")] + ["mep.supply.stays." + c for c in (
            "own", "by_hand", "locked")]
        need += ["mep.water.note." + c for c in ("extra_station", "no_lift", "no_mains", "no_gate", "no_link_supply", "no_drop", "supply_taken")]
        need += ["mep.size.{}_{}".format(a, b) for a in ("least", "unreached") for b in ("tank", "pump")]
        self.assertEqual([key for key in need if key not in texts.STRINGS], [])
        for key in need:
            pt, en = texts.STRINGS[key]
            self.assertEqual(set(re.findall(r"\{(\w+)", pt)), set(re.findall(r"\{(\w+)", en)), key)

    def test_told_in_both_languages(self):
        doc = roofed()
        for language in ("en", "pt"):
            i18n.set_language(language)
            for scheme in ("both", "pump"):
                for name, params in (("doc.mep.supply.options", SAID), ("doc.mep.supply.place", dict(SAID, scheme=scheme)),
                                     ("doc.mep.water.generate", {"what": "water"}), ("doc.mep.size", {"what": "water"}),
                                     ("doc.mep.supply.state", {}), ("doc.mep.state", {})):
                    data = run(doc, name, dict(params)).data
                    words = " ".join([data["words"], *data["lines"]])
                    self.assertNotIn("{", words)
                    self.assertNotRegex(words, r"\bmep\.\w+\.")
                    self.assertNotRegex(words, r"-0(?:[.,]0+)?\s(?:kPa|m|l)")


if __name__ == "__main__":
    unittest.main()
