"""0.638 — hot water (chapter F, step 3, of docs/PLANO-RECURSOS-EM-FALTA.md): the water heaters (an electric storage
heater, a gas one, a heat pump) as the hot network's source and a taker on the cold one; what a dwelling asks of
them; the wait for hot water at each fixture; the tables, the Verifier's good-practice rules with «Corrigir»."""

import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim.core import appliances as core_app  # noqa: E402
from arqbim.core import hot_water as hw  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, hot_water, schedules, water_calc  # noqa: E402
from arqbim.model.document import Document  # noqa: E402


class Numbers(unittest.TestCase):
    """The reference numbers (to confirm): the REH's occupants and 40 l a day, the 3 litres of the return."""

    def test_occupants_and_consumption(self):
        self.assertEqual([hw.occupants(n) for n in (0, 1, 2, 3, 4)], [2, 2, 3, 4, 5])
        self.assertEqual(hw.daily(4), 160.0)
        self.assertAlmostEqual(hw.energy(4), 160.0 * 4.187 * 35.0 * 365.0 / 3600.0)      # (2377 kWh a year)
        self.assertAlmostEqual(hw.energy(4), 2377.0, delta=1.0)

    def test_needed(self):
        self.assertEqual(hw.needed("storage", people=3), 120.0)
        self.assertIsNone(hw.needed("storage"))
        self.assertAlmostEqual(hw.needed("instant", flow=0.25), 15.0)       # (l/s -> l/min)
        self.assertIsNone(hw.needed("instant"))
        self.assertEqual(hw.smallest((50, 80, 100, 150, 200), 120.0), 150)
        self.assertEqual(hw.smallest((50, 80, 100), 100.0), 100)
        self.assertEqual(hw.smallest((11, 14, 17), 30.0), 17)               # (none is enough: the largest)

    def test_wait(self):
        self.assertAlmostEqual(hw.pipe_volume(0.012, 10.0), 1.131, places=3)   # (10 m of a Ø16: 1,13 l)
        self.assertAlmostEqual(hw.wait(1.131, 0.10), 11.31, places=2)
        self.assertIsNone(hw.wait(1.0, 0.0))


def bathroom(heater="water_heater"):
    """A bathroom 3,0 × 2,5 with a WC, a basin and a shower, a water heater on its left wall, the water proposed.
    Returns (doc, the heater, (wc, basin, shower))."""
    doc = Document()
    spec = catalog.BY_KEY["parede_alv_15"]
    bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0, 0), (3.0, 0, 0), (3.0, 2.5, 0), (0.0, 2.5, 0))], spec)
    bim.add_room(doc, (1.5, 1.2), "WC")
    fixtures = [bim.add_fixture(doc, np.array((x, 0.08, 0.0)), kind, 0.0)
                for x, kind in ((0.6, "wc"), (1.6, "basin"), (2.5, "shower"))]
    made = bim.add_appliance(doc, np.array((0.08, 2.0, 0.0)), heater, 270.0) if heater else None
    bim.apply_water_proposal(doc, bim.propose_water(doc))
    return doc, made, fixtures


def house(heater="water_heater"):
    """A T2 (tests/test_verificacao.t2_house: 10 × 8 m, two bedrooms, doors between the rooms) with a WC, a basin
    and a shower along the kitchen's front wall and a water heater on the wall between it and the living room, the
    water proposed, Portugal's regulations chosen. Returns (doc, the heater, (wc, basin, shower))."""
    sys.path.insert(0, os.path.dirname(__file__))
    from test_verificacao import t2_house
    from arqbim.verify import project
    doc = Document()
    t2_house(doc)
    fixtures = [bim.add_fixture(doc, np.array((x, 0.12, 0.0)), kind, 0.0)
                for x, kind in ((6.0, "wc"), (7.0, "basin"), (8.2, "shower"))]
    made = bim.add_appliance(doc, np.array((5.12, 2.8, 0.0)), heater, 270.0)
    bim.apply_water_proposal(doc, bim.propose_water(doc))
    s = dict(project.settings(doc))
    s.update(country="PT")
    doc.ifc.set_verify_settings(s)
    return doc, made, fixtures


class Heater(unittest.TestCase):

    def test_the_three_kinds(self):
        doc = Document()
        bim.add_wall(doc, np.array((0.0, 0.0, 0.0)), np.array((6.0, 0.0, 0.0)), catalog.BY_KEY["parede_alv_15"])
        ifc = doc.ifc
        for x, kind in ((1.0, "water_heater"), (3.0, "gas_water_heater"), (5.0, "heat_pump_water_heater")):
            g = bim.add_appliance(doc, np.array((x, 0.08, 0.0)), kind, 0.0)
            p = ifc.appliance_params(g)
            self.assertEqual((p["kind"], p["capacity"]), (kind, float(core_app.HEATERS[kind][2])))
            ports = {port.Name: port.FlowDirection for port in ifc.ports(g)}
            self.assertEqual((ports["cold"], ports["hot"]), ("SINK", "SOURCE"))        # (the hot water OUT of it)
            self.assertEqual("gas" in ports, kind == "gas_water_heater")
            self.assertEqual("power" in ports, kind != "gas_water_heater")
            size = np.ptp(doc.get(g).mesh.verts, axis=0)
            self.assertGreater(float(size[2]), 0.55)
            self.assertIn(doc.get(g).name.split(" ")[0], ("Termoacumulador", "Esquentador", "Bomba"))
        self.assertEqual(doc.ifc.validate(express_rules=True), [])
        self.assertEqual(ifc.point_power(g), 700.0)                         # (the heat pump's, for its circuit)

    def test_source_of_the_hot_network(self):
        doc, heater, (wc, basin, shower) = bathroom()
        nets = {n["system"]: n for n in water_calc.networks(doc)}
        hot, cold = nets["hot"], nets["cold"]
        self.assertEqual((hot["source"], hot["why"]), (heater, ""))
        self.assertEqual(set(hot["fixtures"]), {basin, shower})             # (the heater is not one of its fixtures)
        self.assertEqual(set(cold["fixtures"]), {wc, basin, shower, heater})
        self.assertIsNone(cold["source"])
        self.assertAlmostEqual(cold["fixtures"][heater]["flow"], 0.25)      # (what its hot taps ask: 0,10 + 0,15)
        self.assertAlmostEqual(cold["pipes"][cold["entry"][0]]["qa"], 0.60)  # (0,35 cold + 0,25 through the heater)
        entry = hot["pipes"][hot["entry"][0]]
        self.assertAlmostEqual(entry["qa"], 0.25)
        for f in hot["fixtures"].values():                                  # (the pipes from the heater to each)
            self.assertGreater(f["run"], 2.0)
            self.assertGreater(f["volume"], 0.3)
        # the pressure at a hot tap: what the cold water lost down to the heater counts too
        reached = {(r["guid"], r["system"]): r for r in water_calc.pressures(doc)}
        self.assertAlmostEqual(reached[(basin, "hot")]["loss"],
                               hot["fixtures"][basin]["loss"] + cold["fixtures"][heater]["loss"])
        self.assertIn((heater, "cold"), reached)
        bim.size_water(doc)
        self.assertTrue(all(r["status"] == "OK" for r in schedules.rows(doc, "water")))
        self.assertEqual(doc.ifc.validate(express_rules=True), [])

    def test_no_heater(self):
        doc, _none, (_wc, basin, _shower) = bathroom(heater=None)
        hot = next(n for n in water_calc.networks(doc) if n["system"] == "hot")
        self.assertIsNone(hot["source"])                                    # (its entry: a free end, as before)
        self.assertEqual(hot_water.heaters(doc), [])
        waits = hot_water.waits(doc)
        self.assertEqual({r["status"] for r in waits}, {"no_heater"})
        self.assertIn("rede sem equipamento", schedules.rows(doc, "hot_wait")[0]["status"])
        self.assertEqual(schedules.counts(doc)["hot_water"], 0)

    def test_what_a_dwelling_asks(self):
        doc, heater, _fixtures = house()                                    # (a T2: 3 occupants, 120 l a day)
        h = hot_water.of_heater(doc, heater)
        self.assertEqual((h["dwelling"], h["people"], h["daily"], h["needed"]), ("Fogo A", 3, 120.0, 120.0))
        self.assertEqual((h["capacity"], h["status"], h["fixtures"]), (100.0, "small", 2))
        row = schedules.rows(doc, "hot_water")[0]
        self.assertEqual((row["heater_capacity"], row["heater_needed"], row["people"]), ("100 l", "120 l", 3))
        self.assertEqual(row["status"], "pequeno para o que serve")
        steps = len(doc._undo)
        self.assertEqual(bim.size_heater(doc, heater), 150)                 # (the least of 50…200 that is enough)
        self.assertEqual(len(doc._undo), steps + 1)
        self.assertEqual(hot_water.of_heater(doc, heater)["status"], "")
        self.assertIsNone(bim.size_heater(doc, heater))                     # (again: it has it)
        doc.undo()
        self.assertEqual(doc.ifc.appliance_params(heater)["capacity"], 100.0)

    def test_a_gas_heater_by_the_flow(self):
        doc, heater, _fixtures = bathroom("gas_water_heater")
        h = hot_water.of_heater(doc, heater)
        self.assertEqual((h["how"], h["capacity"]), ("instant", 14.0))
        self.assertAlmostEqual(h["needed"], 15.0)                           # (0,25 l/s: 15 l/min)
        self.assertEqual(h["status"], "small")
        self.assertEqual(bim.size_heater(doc, heater), 17)
        self.assertEqual(schedules.rows(doc, "hot_water")[0]["heater_capacity"], "17 l/min")

    def test_not_connected(self):
        doc = Document()
        bim.add_wall(doc, np.array((0.0, 0.0, 0.0)), np.array((4.0, 0.0, 0.0)), catalog.BY_KEY["parede_alv_15"])
        heater = bim.add_appliance(doc, np.array((2.0, 0.08, 0.0)), "water_heater", 0.0)
        h = hot_water.of_heater(doc, heater)
        self.assertEqual((h["status"], h["people"], h["needed"]), ("no_hot", None, None))
        self.assertIsNone(bim.size_heater(doc, heater))


class Wait(unittest.TestCase):

    def test_table_and_rule(self):
        """«Água quente: espera nos aparelhos»: the pipes from the heater, their water, the seconds; over 3 litres a
        return — the pipes made thick by hand: the good-practice rule warns."""
        from arqbim.verify import check, project
        doc, heater, (_wc, basin, shower) = house()
        bim.size_water(doc)
        rows = schedules.rows(doc, "hot_wait")
        self.assertEqual({r["guid"] for r in rows}, {basin, shower})
        self.assertEqual(schedules.counts(doc)["hot_wait"], 2)
        self.assertTrue(all(r["status"] == "OK" and r["heater_name"].startswith("Termoacumulador") for r in rows))
        self.assertTrue(all(0.2 < r["volume_l"] < 3.0 and 2.0 < r["wait_s"] < 30.0 for r in rows), rows)
        self.assertGreaterEqual(rows[0]["volume_l"], rows[1]["volume_l"])   # (the longest wait first)

        def found():
            return [f for f in check.check(doc, project.settings(doc), force=True).findings
                    if f.rule.id == "BP-aqs-retorno"]

        first = found()
        self.assertEqual({f.subject.id for f in first}, {basin, shower})    # (not the WC: no hot water)
        self.assertTrue(all(f.status == "ok" for f in first))
        hot = next(n for n in water_calc.networks(doc) if n["system"] == "hot")
        mark = doc.undo_mark()
        for g in hot["pipes"]:
            bim.set_type(doc, g, catalog.BY_KEY["agua_40"])                 # (Ø40: 0,8 l a metre)
        doc.join_since(mark)
        self.assertEqual({r["status"] for r in schedules.rows(doc, "hot_wait")},
                         {"espera longa (mais de 3 l no tubo): retorno"})
        failing = [f for f in found() if f.status == "fail"]
        self.assertEqual(len(failing), 2)
        self.assertEqual(failing[0].rule.severity, "warning")
        self.assertIn(" l", check.message(failing[0]))


class Verifier(unittest.TestCase):

    def test_capacity_and_fix(self):
        from arqbim.verify import check, fixes, project
        doc, heater, _fixtures = house()

        def found():
            return [f for f in check.check(doc, project.settings(doc), force=True).findings
                    if f.rule.id.startswith("BP-aqs-") and f.subject.id == heater]

        first = found()
        self.assertEqual([f.rule.id for f in first], ["BP-aqs-acumulador"])  # (not the gas heater's rule)
        self.assertEqual((first[0].status, first[0].rule.severity), ("fail", "warning"))
        self.assertIn("120 l", check.message(first[0]))
        words, do = fixes.fix_for(doc, first[0])
        self.assertIn("150 l", words)
        do()
        self.assertEqual([f.status for f in found()], ["ok"])
        self.assertIsNone(fixes.fix_for(doc, found()[0]))

    def test_tables_listed(self):
        from arqbim.ui import tables_panel
        services = dict(tables_panel.GROUPS)["services"]
        self.assertIn("hot_water", services)
        self.assertIn("hot_wait", services)
        self.assertIn("hot_water", schedules.READ_FROM_SETTINGS)            # (its dwelling: read from the rooms)


if __name__ == "__main__":
    unittest.main()
