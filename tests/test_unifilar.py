"""0.629 — the boards' single-line diagram (chapter G, step 3, of docs/PLANO-RECURSOS-EM-FALTA.md): made from the
circuits, a branch each under its board's bar, with the power installed and the power to contract."""

import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, drawings, sheets, unifilar  # noqa: E402
from arqbim.model.document import Document  # noqa: E402


def texts(drawing):
    return [words for kind, _shapes, _h, words, *_rest in drawing.annotations if kind == "text"]


def lines(drawing):
    return [shapes[0][0] for kind, shapes, *_rest in drawing.annotations if kind == "polyline"]


class Diagram(unittest.TestCase):

    def _project(self):
        doc = Document()
        bim.add_wall(doc, np.array((0.0, 0.0, 0.0)), np.array((8.0, 0.0, 0.0)), catalog.BY_KEY["parede_alv_20"])
        board = bim.add_point(doc, (7.5, 0.1), "board", 0.0)
        outlets = [bim.add_point(doc, (float(x), 0.1), "outlet", 0.0) for x in (1, 2, 3)]
        counter = [bim.add_point(doc, (float(x), 0.1), "outlet_counter", 0.0) for x in (4, 5)]
        first = bim.add_circuit(doc, outlets)
        second = bim.add_circuit(doc, counter)
        return doc, board, first, second

    def test_contracted(self):
        self.assertEqual(unifilar.contracted(0.0), 1.15)
        self.assertEqual(unifilar.contracted(6000.0), 3.45)                 # (half of 6 kW: the step that takes 3 kVA)
        self.assertEqual(unifilar.contracted(13800.0), 6.9)
        self.assertEqual(unifilar.contracted(10 ** 6), unifilar.STEPS[-1])

    def test_no_circuits(self):
        doc = Document()
        self.assertEqual(unifilar.boards(doc), [])
        self.assertIsNone(unifilar.unifilar(doc, "Unifilar"))
        self.assertIsNone(drawings.of_view(doc, "unifilar", "", "Unifilar"))

    def test_diagram(self):
        doc, board, first, second = self._project()
        found = unifilar.boards(doc)
        self.assertEqual(len(found), 1)
        guid, name, circuits = found[0]
        self.assertEqual(guid, board)
        self.assertEqual([c["guid"] for c in circuits], [first, second])
        drawing = drawings.of_view(doc, "unifilar", "", "Esquema unifilar")
        said = texts(drawing)
        self.assertEqual(said[0], name)
        power = 3 * 300.0 + 2 * 1000.0
        self.assertIn("Potência instalada: 2,90 kW", said[1])
        self.assertIn("{:.2f} kVA".format(unifilar.contracted(power)).replace(".", ","), said[2])
        for words in ("C1", "C2", "16 A", "2,5 mm²", "3 ponto(s)", "900 W", "2 ponto(s)", "2000 W", "Corte geral",
                      "Rede"):
            self.assertIn(words, said)
        self.assertTrue(any("diferencial" in words for words in said))      # (not drawn as if it were there)
        drawn = lines(drawing)
        bar = max(drawn, key=lambda p: float(np.ptp(p[:, 0])))              # (the bar: the longest level line)
        self.assertAlmostEqual(float(np.ptp(bar[:, 1])), 0.0)
        branches = [p for p in drawn if len(p) == 2 and abs(p[0][0] - p[1][0]) < 1e-9
                    and abs(max(p[:, 1]) - bar[0][1]) < 1e-9]
        self.assertEqual(len(branches), 2)                                  # (one a circuit, hanging from the bar)
        self.assertIsNotNone(drawing.frame)
        self.assertIn("unifilar", sheets.KINDS)
        self.assertEqual(sheets.USUAL_SCALES["unifilar"], unifilar.SCALE)

    def test_follows_the_circuits(self):
        doc, _board, first, _second = self._project()
        before = texts(drawings.of_view(doc, "unifilar", "", "U"))
        bim.edit_circuit(doc, first, breaker=6.0, section=1.5)              # (a breaker under its current's needs)
        more = bim.add_circuit(doc, [bim.add_point(doc, (6.0, 0.1), "outlet", 0.0)])
        after = texts(drawings.of_view(doc, "unifilar", "", "U"))
        self.assertNotEqual(after, before)
        self.assertIn("6 A", after)
        self.assertIn(doc.ifc.circuit_report(more)["name"], after)
        self.assertEqual(sum(1 for words in after if words.endswith("ponto(s)")), 3)

    def test_circuits_of_no_board(self):
        doc = Document()
        bim.add_wall(doc, np.array((0.0, 0.0, 0.0)), np.array((8.0, 0.0, 0.0)), catalog.BY_KEY["parede_alv_20"])
        bim.add_circuit(doc, [bim.add_point(doc, (1.0, 0.1), "outlet", 0.0)])
        found = unifilar.boards(doc)
        if found[0][0] == "":                                               # (no board in the project: said so)
            self.assertEqual(found[0][1], "Circuitos sem quadro")
        self.assertIsNotNone(unifilar.unifilar(doc, "U"))


if __name__ == "__main__":
    unittest.main()
