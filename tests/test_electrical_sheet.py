"""0.630 — the electrical sheet (chapter G, step 4, of docs/PLANO-RECURSOS-EM-FALTA.md): each board's circuits, the
power installed and to contract, the quantities — one document made from the model."""

import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, electrical_sheet, unifilar  # noqa: E402
from arqbim.model.document import Document  # noqa: E402


class Sheet(unittest.TestCase):

    def _project(self):
        doc = Document()
        bim.add_wall(doc, np.array((0.0, 0.0, 0.0)), np.array((8.0, 0.0, 0.0)), catalog.BY_KEY["parede_alv_20"])
        bim.add_point(doc, (7.5, 0.1), "board", 0.0)
        first = bim.add_circuit(doc, [bim.add_point(doc, (float(x), 0.1), "outlet", 0.0) for x in (1, 2, 3)])
        second = bim.add_circuit(doc, [bim.add_point(doc, (float(x), 0.1), "outlet_counter", 0.0) for x in (4, 5)])
        return doc, first, second

    def test_no_circuits(self):
        doc = Document()
        self.assertIsNone(electrical_sheet.report_html(doc))
        self.assertEqual(electrical_sheet.summary(doc)["circuits"], 0)

    def test_summary_and_page(self):
        doc, first, second = self._project()
        found = electrical_sheet.summary(doc)
        self.assertEqual((found["circuits"], found["failing"], found["unrouted"]), (2, 0, 2))
        self.assertAlmostEqual(found["power"], 3 * 300.0 + 2 * 1000.0)
        name, circuits, power, kva = found["boards"][0]
        self.assertEqual([c["guid"] for c in circuits], [first, second])
        self.assertEqual(kva, unifilar.contracted(power))
        page = electrical_sheet.report_html(doc, "0.630.0")
        for words in ("Ficha eletrotécnica", name, "C1", "C2", "Tomadas", "900 W", "2000 W", "16 A", "2,5 mm²",
                      "Potência instalada: 2,90 kW", "Potência a contratar", "Quantidades", "Base dos números",
                      "todos dentro da verificação", "ainda sem canalizações"):
            self.assertIn(words, page)
        self.assertEqual(page.count("<table>"), 2)                          # (the board's circuits, the quantities)
        self.assertNotIn("class='falha'", page)

    def test_routed_and_failing(self):
        doc, first, _second = self._project()
        bim.route_circuits(doc)
        bim.edit_circuit(doc, first, breaker=6.0, section=0.1)              # (a cable far too thin)
        found = electrical_sheet.summary(doc)
        self.assertEqual((found["failing"], found["unrouted"]), (1, 0))
        page = electrical_sheet.report_html(doc)
        self.assertIn("class='falha'", page)
        self.assertIn("1 a rever", page)
        self.assertIn("% (≤ 5 %)", page)                                    # (the voltage drop beside its limit)
        self.assertNotIn("ainda sem canalizações", page)


if __name__ == "__main__":
    unittest.main()
