"""0.614– — fire safety (chapter D of docs/PLANO-RECURSOS-EM-FALTA.md): the SCIE's risk category, the structure's fire
resistance."""

import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim  # noqa: E402
from arqbim.model.document import Document  # noqa: E402
from arqbim.verify import check, fixes, project  # noqa: E402


class RiskCategory(unittest.TestCase):
    """0.614: a dwelling building's category by its height and its storeys under the reference plane."""

    def test_categories(self):
        self.assertEqual(check.risk_category("habitacao", [0.0, 3.0]), "1")
        self.assertEqual(check.risk_category("habitacao", [-3.0, 0.0, 3.0, 6.0, 9.0]), "1")      # (9 m, 1 below)
        self.assertEqual(check.risk_category("habitacao", [-6.0, -3.0, 0.0, 3.0]), "2")           # (2 below)
        self.assertEqual(check.risk_category("habitacao", [0.0] + [3.0 * k for k in range(1, 10)]), "2")   # (27 m)
        self.assertEqual(check.risk_category("habitacao", [3.0 * k for k in range(0, 15)]), "3")   # (42 m)
        self.assertEqual(check.risk_category("habitacao", [3.0 * k for k in range(0, 20)]), "4")   # (57 m)
        self.assertEqual(check.risk_category("servicos", [0.0, 3.0]), "")                       # (not done yet)


class Structure(unittest.TestCase):
    """0.614: the columns and slabs of a house of 1.ª category: no fire resistance given — not known, «Corrigir»
    records R 30 on the column's type; a slab with REI 15 fails, with REI 30 passes."""

    def _result(self, doc):
        s = dict(project.settings(doc))
        s.update(country="PT")
        doc.ifc.set_verify_settings(s)
        return [f for f in check.check(doc, project.settings(doc), force=True).findings if f.rule.pack == "PT-SCIE"]

    def test_house(self):
        doc = Document()
        corners = [np.array(p) for p in ((0.0, 0, 0), (6.0, 0, 0), (6.0, 4, 0), (0.0, 4, 0))]
        bim.add_wall_loop(doc, corners, catalog.BY_KEY["parede_alv_20"])
        column = bim.add_column(doc, np.array((3.0, 2.0, 0.0)), catalog.BY_KEY["pilar_30"])
        slab = bim.add_slab(doc, (0, 0, 2.8), 6, 4, catalog.BY_KEY["laje_15"])
        found = {f.subject.id: f for f in self._result(doc)}
        self.assertEqual(found[column].status, "unknown")
        self.assertEqual(found[column].limit, 30)                      # (1.ª categoria: R 30)
        words, do = fixes.fix_for(doc, found[column])
        self.assertIn("R 30", words)
        do()
        found = {f.subject.id: f for f in self._result(doc)}
        self.assertEqual(found[column].status, "ok")
        bim.set_property(doc, slab, "Pset_SlabCommon", "FireRating", "REI 15")
        found = {f.subject.id: f for f in self._result(doc)}
        self.assertEqual(found[slab].status, "fail")
        self.assertEqual(check.number(found[slab].value, "min"), "15 min")
        bim.set_property(doc, slab, "Pset_SlabCommon", "FireRating", "REI 30")
        self.assertEqual({f.subject.id: f for f in self._result(doc)}[slab].status, "ok")


if __name__ == "__main__":
    unittest.main()
