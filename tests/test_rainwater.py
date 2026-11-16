"""0.631 — the rainwater (chapter F, step 5, of docs/PLANO-RECURSOS-EM-FALTA.md): the roof's water each gutter gets,
against what the gutter and its run's downpipes carry."""

import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim.core import rainwater  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, rain_calc, schedules  # noqa: E402
from arqbim.model.document import Document  # noqa: E402


class Numbers(unittest.TestCase):

    def test_rain(self):
        self.assertAlmostEqual(rainwater.intensity("A"), 259.26 * 5.0 ** -0.562)       # (about 105 mm/h)
        self.assertTrue(100.0 < rainwater.intensity("A") < 110.0)
        self.assertLess(rainwater.intensity("B"), rainwater.intensity("A"))
        self.assertGreater(rainwater.intensity("C"), rainwater.intensity("A"))
        self.assertEqual(rainwater.intensity(None), rainwater.intensity("A"))            # (none chosen: A)
        self.assertAlmostEqual(rainwater.flow(100.0, "A"), rainwater.intensity("A") * 100.0 / 3600.0)
        self.assertEqual(rainwater.flow(0.0), 0.0)

    def test_capacities(self):
        box = rainwater.gutter_capacity(150.0 * 100.0)
        half = rainwater.gutter_capacity(np.pi * 75.0 ** 2 / 2.0, half_round=True)
        self.assertTrue(4.0 < box < 6.5, box)
        self.assertTrue(1.5 < half < 2.8, half)
        self.assertEqual(rainwater.gutter_capacity(0.0), 0.0)
        self.assertTrue(9.0 < rainwater.downpipe_capacity(100.0) < 12.0)                 # (about 10,7 l/s)
        self.assertLess(rainwater.downpipe_capacity(50.0), 2.0)
        self.assertEqual(rainwater.downpipes_needed(0.0, 75.0), 0)
        self.assertEqual(rainwater.downpipes_needed(0.5, 75.0), 1)
        self.assertEqual(rainwater.downpipes_needed(2.5 * rainwater.downpipe_capacity(75.0), 75.0), 3)


class Roof(unittest.TestCase):
    """A hipped roof 10 × 6 m over four walls: a gutter along a long eave gets that side's water."""

    def _house(self, downpipes="nenhum", shape="caixa"):
        doc = Document()
        spec = catalog.BY_KEY["parede_alv_20"]
        for a, b in (((0, 0), (10, 0)), ((10, 0), (10, 6)), ((10, 6), (0, 6)), ((0, 6), (0, 0))):
            bim.add_wall(doc, np.array(a + (0.0,), dtype=float), np.array(b + (0.0,), dtype=float), spec, height=3.0)
        roof = bim.add_roof(doc, [(-0.1, -0.1), (10.1, -0.1), (10.1, 6.1), (-0.1, 6.1)],
                            next(s for s in catalog.types() if s.kind == "roof"))
        eaves = sorted(bim.roof_eaves(doc, roof), key=lambda e: -float(np.linalg.norm(e[1] - e[0])))
        a, b, out = eaves[0]
        gutter = bim.add_gutter(doc, a, b, out, shape=shape, downpipes=downpipes)
        return doc, roof, gutter, eaves

    def _findings(self, doc):
        from arqbim.verify import check, project
        s = dict(project.settings(doc))
        s.update(country="PT")
        doc.ifc.set_verify_settings(s)
        result = check.check(doc, project.settings(doc), force=True)
        return {f.rule.id: f for f in result.findings if f.rule.topic.startswith("aguas.pluviais")}

    def test_area_and_flow(self):
        doc, _roof, gutter, eaves = self._house()
        found = rain_calc.gutters(doc)
        self.assertIs(rain_calc.gutters(doc), found)                        # (kept until the document changes)
        self.assertEqual([g["guid"] for g in found], [gutter])
        g = found[0]
        length = float(np.linalg.norm(eaves[0][1] - eaves[0][0]))
        self.assertAlmostEqual(g["length"], length, places=2)
        # a hip roof's long side: a trapezium — more than a third of the roof's plan, less than half of it
        whole = length * float(np.linalg.norm(eaves[-1][1] - eaves[-1][0]))
        self.assertTrue(0.25 * whole < g["area"] < 0.5 * whole, (g["area"], whole))
        self.assertAlmostEqual(g["flow"], rainwater.flow(g["area"], "A"))
        self.assertGreater(g["capacity"], g["flow"])                        # (a box gutter: far more than it gets)
        self.assertEqual((g["downpipes"], g["run_downpipes"], g["run_needed"]), (0, 0, 1))

    def test_verifier_and_fix(self):
        from arqbim.verify import fixes
        doc, _roof, gutter, _eaves = self._house()
        found = self._findings(doc)
        self.assertEqual(found["PT-DR23-95-pluviais-caleira"].status, "ok")
        pipes = found["PT-DR23-95-pluviais-tubos"]
        self.assertEqual((pipes.subject.id, pipes.status, pipes.value, pipes.limit), (gutter, "fail", 0.0, 1.0))
        words, do = fixes.fix_for(doc, pipes)
        self.assertIn("tubo de queda", words)
        do()
        self.assertEqual(doc.ifc.gutter_downpipes(gutter), "ambos")
        self.assertEqual(self._findings(doc)["PT-DR23-95-pluviais-tubos"].status, "ok")
        doc.undo()
        self.assertEqual(self._findings(doc)["PT-DR23-95-pluviais-tubos"].status, "fail")

    def test_table_and_region(self):
        from arqbim.verify import project
        doc, _roof, gutter, _eaves = self._house(downpipes="ambos", shape="meia_cana")
        rows = schedules.rows(doc, "rain")
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual((row["guid"], row["status"]), (gutter, "OK"))
        self.assertEqual(row["pipes"], "2 (precisa de 1)")
        self.assertEqual(schedules.counts(doc)["rain"], 1)
        before = row["rain_flow"]
        s = dict(project.settings(doc))
        s.update(rain_region="C")
        doc.ifc.set_verify_settings(s)
        doc.revision = getattr(doc, "revision", 0) + 1
        self.assertAlmostEqual(schedules.rows(doc, "rain")[0]["rain_flow"], before * 1.2, delta=before * 0.01)

    def test_run_shares_its_downpipes(self):
        doc, _roof, first, eaves = self._house(downpipes="ambos")
        a, b, out = eaves[2]                                                # (a short side, round the corner)
        second = bim.add_gutter(doc, a, b, out)
        found = {g["guid"]: g for g in rain_calc.gutters(doc)}
        joined = found[first]["run"] == found[second]["run"]
        if joined:                                                          # (one gutter round the corner)
            self.assertEqual(found[second]["run_downpipes"], 2)
            self.assertAlmostEqual(found[second]["run_flow"], found[first]["flow"] + found[second]["flow"])
            self.assertEqual(self._findings(doc)["PT-DR23-95-pluviais-tubos"].status, "ok")
        else:
            self.assertEqual(found[second]["run_downpipes"], 0)
        self.assertGreater(found[second]["area"], 1.0)

    def test_no_gutters(self):
        doc = Document()
        self.assertEqual(rain_calc.gutters(doc), [])
        self.assertEqual(schedules.rows(doc, "rain"), [])


if __name__ == "__main__":
    unittest.main()
