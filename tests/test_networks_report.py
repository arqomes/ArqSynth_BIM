"""0.642 — the descriptive report of the water and drainage networks (chapter F of
docs/PLANO-RECURSOS-EM-FALTA.md): the Tables panel's tables of the water supply, the hot water, the drains and the
rainwater in one document, with the pipes' quantities and what is to review."""

import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim.model import bim, networks_report, schedules  # noqa: E402
from arqbim.model.document import Document  # noqa: E402
from test_hot_water import house  # noqa: E402


class Report(unittest.TestCase):

    def test_nothing_to_tell(self):
        self.assertIsNone(networks_report.report_html(Document()))

    def test_summary(self):
        doc, heater, _fixtures = house()                    # (a T2: a WC, a basin and a shower, a 100 l heater)
        bim.size_water(doc)
        found = networks_report.summary(doc)
        self.assertEqual(set(found["tables"]), {"water", "water_pressure", "hot_water", "hot_wait", "drains"})
        for category, (headings, rows, _bad) in found["tables"].items():   # (the Tables panel's own lines)
            self.assertEqual(len(rows), len(schedules.rows(doc, category)), category)
            self.assertEqual(len(headings), len(schedules.CATEGORIES[category][1]))
        self.assertEqual(found["lines"], sum(len(r) for _h, r, _b in found["tables"].values()))
        # the heater is too small for a T2 (100 l for 120): the one line to review
        self.assertEqual((found["bad"], found["tables"]["hot_water"][2]), (1, 1))
        self.assertEqual((found["supply"], found["region"]), (300.0, "A"))
        bim.size_heater(doc, heater)
        self.assertEqual(networks_report.summary(doc)["bad"], 0)

    def test_quantities(self):
        doc, _heater, _fixtures = house()
        pipes, fittings, fixtures = networks_report.quantities(doc)
        names = [label for label, _size, _m, _n in pipes]
        self.assertEqual(sorted(set(names), key=names.index),
                         ["Água fria", "Água quente", "Águas negras", "Águas saponáceas"])     # (in that order)
        self.assertTrue(all(size.startswith("Ø") and metres > 0 and n > 0 for _l, size, metres, n in pipes))
        segments = [o for o in doc.objects.values() if o.ifc_class == "IfcPipeSegment"]
        self.assertEqual(sum(n for _l, _s, _m, n in pipes), len(segments))
        self.assertAlmostEqual(sum(m for _l, _s, m, _n in pipes), networks_report.summary(doc)["metres"])
        self.assertEqual(sum(n for _l, n in fittings),
                         sum(1 for o in doc.objects.values() if o.ifc_class == "IfcPipeFitting"))
        self.assertEqual(dict(fixtures), {"Sanita": 1, "Lavatório": 1, "Base de duche": 1, "Termoacumulador": 1})

    def test_page(self):
        doc, _heater, _fixtures = house()
        bim.size_water(doc)                                 # (the water's stretches all within 0,5–2,0 m/s)
        page = networks_report.report_html(doc, "9.9.9")
        self.assertIn("Memória descritiva das redes de águas e esgotos", page)
        self.assertIn("9.9.9", page)
        chapters = re.findall(r"<h2>(.*?)</h2>", page)
        # (no gutters: the rainwater is left out, and the chapters stay numbered in a row)
        self.assertEqual(chapters, ["1. Abastecimento de água", "2. Água quente", "3. Drenagem de águas residuais",
                                    "4. Quantidades", "Base dos números"])
        self.assertEqual(re.findall(r"<h3>(.*?)</h3>", page),
                         ["Águas: dimensionamento", "Águas: pressão nos aparelhos", "Água quente: equipamento",
                          "Água quente: espera nos aparelhos", "Esgotos: dimensionamento", "Ventilação, caixas de visita e saída"])
        # (0.731: no roof in it, and nobody said where its drains go: told by the verdict, not only at the end)
        self.assertIn("1 rede(s) de esgotos têm problemas ou dados em falta", page)
        self.assertIn("300 kPa", page)
        self.assertIn("1 a rever", page)                    # (the heater)
        self.assertEqual(page.count("class='falha'"), 1)
        self.assertIn("pequeno para o que serve", page)
        self.assertIn("Tubo, ao todo", page)
        self.assertIn("por confirmar", page)


if __name__ == "__main__":
    unittest.main()
