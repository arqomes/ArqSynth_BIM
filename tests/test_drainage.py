"""0.637 — the drains' sizing (chapter F, step 4, of docs/PLANO-RECURSOS-EM-FALTA.md): each sewage / waste water
network read from the model's connections from its outlet, what each pipe is, its discharges, its slope, how full;
«Dimensionar esgotos», the table, the DR 23/95's rules in the Verifier with «Corrigir»."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim.core import drainage as dr  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, drain_calc, schedules  # noqa: E402
from test_water import bathroom  # noqa: E402


class Numbers(unittest.TestCase):
    """The DR 23/95's numbers (to confirm): the discharges, the simultaneity curve, what a pipe carries."""

    def test_design_flow(self):
        self.assertEqual(dr.design_flow(0.0), 0.0)
        self.assertAlmostEqual(dr.design_flow(30.0), 30.0)                  # (one basin: all of it)
        self.assertAlmostEqual(dr.design_flow(90.0), 7.3497 * 90.0 ** 0.5352, places=6)      # (a WC: 81,7)
        self.assertAlmostEqual(dr.design_flow(150.0), 107.4, places=1)
        self.assertLess(dr.design_flow(600.0), 300.0)

    def test_discharges(self):
        self.assertEqual(dr.discharge_of("wc"), (90.0, 90.0))
        self.assertEqual(dr.discharge_of("basin"), (30.0, 40.0))
        self.assertEqual(dr.discharge_of("kitchen_sink")[1], 50.0)
        self.assertEqual(dr.discharge_of("something else"), dr.DISCHARGE_ELSE)

    def test_capacity(self):
        half = dr.capacity(0.044, 0.02)                                     # (a Ø50 at 2 %, half full)
        self.assertAlmostEqual(half, 38.3, places=1)
        self.assertAlmostEqual(dr.capacity(0.044, 0.02, filling=1.0), 2 * half, places=3)     # (full: twice)
        self.assertAlmostEqual(dr.capacity(0.069, 0.02), 127.1, places=1)
        self.assertGreater(dr.capacity(0.044, 0.04), half)                  # (steeper: more)
        self.assertLess(dr.capacity(0.044, 0.02, "concrete"), half)         # (rougher: less)
        self.assertEqual(dr.capacity(0.044, 0.0), 0.0)

    def test_stack(self):
        self.assertAlmostEqual(dr.occupation(44.0), 1 / 3)
        self.assertAlmostEqual(dr.occupation(93.6), 1 / 5)
        self.assertAlmostEqual(dr.occupation(153.6), 1 / 7)
        self.assertAlmostEqual(dr.stack_capacity(93.6), 234.7, places=1)
        # (the formula the right way round: D = 4,4205 · Q^(3/8) · ts^(−5/8))
        q = dr.stack_capacity(84.0)
        self.assertAlmostEqual(4.4205 * q ** 0.375 * (1 / 5) ** -0.625, 84.0, places=6)


def row(role, outer, slope=None, fixtures=1, qa=30.0, least=0.0, above=0.0, tail=False, own=0.0):
    """A pipe's row as drain_calc makes it, by hand."""
    r = {"fixtures": ["f"] * fixtures, "qa": qa, "qc": dr.design_flow(qa), "outer": outer,
         "inner": drain_calc.inner_diameter(outer), "upright": slope is None, "slope": slope, "category": "plastic",
         "tail": tail, "role": role, "stack": None, "own_least": own, "least": max(least, own, above * 1000.0),
         "above": above, "capacity": None, "status": ""}
    r["capacity"] = drain_calc.capacity(r, r["inner"])
    r["status"] = drain_calc._status(r)
    return r


class Status(unittest.TestCase):
    """What is wrong with a pipe, the first found: its diameter, then its slope, then how full."""

    def test_diameter(self):
        self.assertEqual(row("single", 0.040, 0.02, own=40.0)["status"], "")
        self.assertEqual(row("single", 0.050, 0.02, qa=90.0, own=90.0)["status"], "thin")       # (a WC on a Ø50)
        self.assertEqual(row("branch", 0.050, 0.02, fixtures=2, qa=60.0, above=0.075)["status"], "narrows")
        self.assertEqual(row("collector", 0.090, 0.02, fixtures=3, qa=150.0, own=100.0)["status"], "thin")

    def test_slope(self):
        self.assertEqual(row("single", 0.040, 0.005, own=40.0)["status"], "flat")
        self.assertEqual(row("single", 0.040, -0.01, own=40.0)["status"], "rises")
        self.assertEqual(row("single", 0.040, 0.06, own=40.0)["status"], "steep")
        self.assertEqual(row("single", 0.040, 0.0, own=40.0, tail=True)["status"], "")   # (out of the fixture: apart)
        self.assertEqual(row("single", 0.040, None, own=40.0)["status"], "")             # (upright)

    def test_full(self):
        two = row("branch", 0.050, 0.02, fixtures=2, qa=60.0)                # (two basins on a Ø50: 60 > 38 l/min)
        self.assertEqual(two["status"], "full")
        self.assertEqual(row("branch", 0.075, 0.02, fixtures=2, qa=60.0)["status"], "")
        self.assertIsNone(row("single", 0.040, 0.02, own=40.0)["capacity"])  # (one fixture's: by its diameter only)
        many = row("stack", 0.050, None, fixtures=8, qa=8 * 60.0, own=50.0)
        self.assertEqual(many["status"], "full")


class Network(unittest.TestCase):

    def test_read(self):
        doc, (wc, basin, shower) = bathroom()
        nets = drain_calc.networks(doc)
        self.assertEqual(len(nets), 1)                                      # (the basin's waste joins the WC's stack)
        net = nets[0]
        self.assertEqual((net["system"], net["why"]), ("sewage", ""))
        # (0.637: the shower's too — the proposed stack goes 50 cm under the floor, its floor drain can reach it)
        self.assertEqual(set(net["fixtures"]), {wc, basin, shower})
        self.assertAlmostEqual(net["outlet"][1], -bim.STACK_FOOT)            # (the stack's foot: the lowest free end)
        pipes = net["pipes"]
        foot = pipes[net["outlet"][0]]
        self.assertEqual((foot["role"], len(foot["fixtures"])), ("stack", 3))
        self.assertAlmostEqual(foot["qa"], 150.0)                           # (90 + 30 + 30)
        self.assertAlmostEqual(foot["qc"], dr.design_flow(150.0))
        roles = [r["role"] for r in pipes.values()]
        self.assertEqual(roles.count("vent"), 1)                            # (the stack over its last branch)
        self.assertEqual(roles.count("stack"), 3)                           # (its pieces between the tees: one stack)
        self.assertEqual({r["stack"] for r in pipes.values() if r["role"] == "stack"}, {net["outlet"][0]})
        laid = [r for r in pipes.values() if r["role"] == "single" and not r["upright"] and not r["tail"]]
        self.assertEqual(len(laid), 4)                                      # (0.737: the WC's along the wall, then at 45° to it)
        for r in laid:
            self.assertAlmostEqual(r["slope"], 0.02, places=6)              # (the branches fall 2 % to the stack)
        self.assertTrue(all(r["status"] == "" for r in pipes.values()), [(r["role"], r["status"]) for r in pipes.values()])
        self.assertIs(drain_calc.networks(doc), nets)                       # (kept until the document changes)

    def test_table(self):
        doc, _fixtures = bathroom()
        rows = schedules.rows(doc, "drains")
        self.assertEqual(schedules.counts(doc)["drains"], len(rows))
        self.assertEqual(len(rows), 10)                                     # (the vent is not listed, nor the pieces of the elbows)
        self.assertTrue(all(r["status"] == "OK" for r in rows))
        self.assertEqual({r["dn"] for r in rows}, {"Ø50", "Ø100"})
        self.assertEqual({r["system_name"] for r in rows}, {"Águas negras", "Águas saponáceas"})
        stack = [r for r in rows if r["drain_role"] == "tubo de queda"]
        self.assertEqual(len(stack), 3)
        self.assertAlmostEqual(max(r["fill"] for r in stack), 100.0 * dr.design_flow(150.0) / dr.stack_capacity(93.6))
        self.assertTrue(all(r["slope_pct"] is None for r in stack))
        self.assertIn("drains", schedules.ORDER)
        from arqbim.ui import tables_panel
        self.assertIn("drains", dict(tables_panel.GROUPS)["services"])

    def test_size(self):
        doc, _fixtures = bathroom()
        steps = len(doc._undo)
        changed, unknown = bim.size_drains(doc)
        # (every pipe, the vent with its stack — but the shower's branch: 2,2 m from the stack's air, over the 1,75 m of Annex XVI
        # at 2 %, it runs half full (0.731) and asks for the Ø50 it has)
        # (0.737: with the short pieces of the WC's elbow and of the basin's)
        self.assertEqual((changed, unknown), (12, 0))
        self.assertEqual(len(doc._undo), steps + 1)                         # (one undo step)
        net = drain_calc.networks(doc)[0]
        sizes = {}
        for r in net["pipes"].values():
            sizes.setdefault(r["role"], set()).add(round(r["outer"] * 1000.0))
        # (the WC's branch Ø90, the stack no thinner — one diameter foot to top, its vent with it —, the basin's Ø40)
        self.assertEqual(sizes["stack"], {90})
        self.assertEqual(sizes["vent"], {90})
        self.assertEqual(sizes["single"], {40, 50, 90})
        long = [r for r in net["pipes"].values() if r["long"]]
        self.assertEqual([(round(1000.0 * r["outer"]), r["capacity"] > r["qc"]) for r in long], [(50, True)])
        self.assertTrue(all(r["status"] == "" for r in net["pipes"].values()))
        self.assertEqual(bim.size_drains(doc), (0, 0))                      # (again: nothing to change)
        self.assertEqual(doc.ifc.validate(express_rules=True), [])
        doc.undo()
        self.assertEqual({r["dn"] for r in schedules.rows(doc, "drains")}, {"Ø50", "Ø100"})

    def test_what_serves_stays(self):
        """A Ø100 is not in the list «Dimensionar» chooses from: where a Ø110 would be chosen (a collector, 100 mm at
        the least) the Ø100 that serves is left."""
        def net_of(collector):
            pipes = {"c": collector,
                     "s": row("stack", 0.090, None, fixtures=3, qa=150.0, own=50.0, above=0.090),
                     "w": row("single", 0.090, 0.02, qa=90.0, own=90.0)}    # (the WC's branch into the stack)
            pipes["s"]["stack"] = "s"
            return {"why": "", "order": ["c", "s", "w"], "parent": {"c": None, "s": "c", "w": "s"}, "pipes": pipes}

        specs = [(catalog.BY_KEY[k].profile[0], k) for k in drain_calc.SIZES]
        as_it_is = net_of(row("collector", 0.100, 0.02, fixtures=3, qa=150.0, own=100.0, above=0.090))
        self.assertEqual(drain_calc.sizes(as_it_is, specs), {})
        thin = net_of(row("collector", 0.075, 0.02, fixtures=3, qa=150.0, own=100.0, above=0.090))
        self.assertEqual(drain_calc.sizes(thin, specs), {"c": "esgoto_110"})
        # (two basins on a Ø50 branch: 60 l/min, a Ø50 half full carries 38 — the Ø75)
        net = {"why": "", "order": ["b"], "parent": {"b": None},
               "pipes": {"b": row("branch", 0.050, 0.02, fixtures=2, qa=60.0)}}
        self.assertEqual(drain_calc.sizes(net, specs), {"b": "esgoto_75"})


class Verifier(unittest.TestCase):

    def test_rules_and_fix(self):
        """The DR 23/95 in the Verifier: the proposal passes; the WC's branch made a Ø50 fails the least diameter (it
        alone: the stack is still no thinner than what drains into it); «Corrigir» sizes the network."""
        from arqbim.verify import check, fixes, project
        doc, (wc, _basin, _shower) = bathroom()
        s = dict(project.settings(doc))
        s.update(country="PT")
        doc.ifc.set_verify_settings(s)

        def found():
            return [f for f in check.check(doc, project.settings(doc), force=True).findings
                    if f.rule.pack == "PT-DR23-95" and "esgotos" in f.rule.id]

        first = found()
        self.assertEqual({f.rule.id for f in first},
                         {"PT-DR23-95-esgotos-diametro", "PT-DR23-95-esgotos-capacidade",
                          "PT-DR23-95-esgotos-inclinacao-min", "PT-DR23-95-esgotos-inclinacao-max"})
        self.assertFalse([(f.rule.id, f.status, f.value) for f in first if f.status != "ok"])
        net = drain_calc.networks(doc)[0]
        branch = [g for g, r in net["pipes"].items() if r["role"] == "single" and r["fixtures"] == [wc]]
        self.assertEqual(len(branch), 3)                                    # (out of the WC, along the wall and on to the stack)
        mark = doc.undo_mark()
        for g in branch:
            bim.set_type(doc, g, catalog.BY_KEY["tubo_50"])
        doc.join_since(mark)
        failing = [f for f in found() if f.status == "fail"]
        self.assertEqual({f.subject.id for f in failing}, set(branch))
        self.assertEqual({f.rule.id for f in failing}, {"PT-DR23-95-esgotos-diametro"})
        self.assertIn("90 mm", check.message(failing[0]))
        words, do = fixes.fix_for(doc, failing[0])
        self.assertIn("Dimensionar", words)
        do()
        self.assertFalse([f for f in found() if f.status == "fail"])
        self.assertEqual(round(drain_calc.of_pipe(doc, branch[0])[0]["outer"] * 1000.0), 90)


if __name__ == "__main__":
    unittest.main()
