"""0.619 — the structural solver against the textbooks (chapter I, step 1, of docs/PLANO-RECURSOS-EM-FALTA.md): each
case within its tolerance — the bars' to a hair, the slab's shells to 2 % —, and the report made of them."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from arqbim.model import structure_validation as v  # noqa: E402


class Validation(unittest.TestCase):

    def test_cases(self):
        found = v.cases()
        self.assertEqual(len(found), 9)
        for case in found:
            self.assertLessEqual(case["worst"], case["tolerance"], (case["key"], case["rows"]))
        bars = [c for c in found if c["key"] != "plate"]
        self.assertLess(max(c["worst"] for c in bars), 0.01)            # (the closed forms: the stiffness method's own)
        plate = next(c for c in found if c["key"] == "plate")
        self.assertLess(plate["rows"][0][4], 0.5)                       # (the deflection at a 16 × 16 mesh)
        self.assertTrue(v.passed(found))

    def test_plate_converges(self):
        coarse, fine = v._plate(8), v._plate(16)
        self.assertLess(fine[0][4], coarse[0][4])                       # (a finer mesh: nearer the answer)
        self.assertLess(fine[1][4], coarse[1][4])

    def test_report(self):
        page = v.report_html("0.619.0")
        self.assertIn("Relatório de validação do cálculo estrutural", page)
        self.assertIn("todos os casos dentro da tolerância", page)
        self.assertIn("9. Laje quadrada", page)
        self.assertNotIn("class='falha'", page)
        self.assertEqual(page.count("<table>"), 9)


if __name__ == "__main__":
    unittest.main()
