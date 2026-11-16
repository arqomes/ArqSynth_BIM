"""0.618 — the circuits sized (chapter G of docs/PLANO-RECURSOS-EM-FALTA.md): the voltage drop along a circuit's
conduits, «Dimensionar circuitos»."""

import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim.ifc import catalog  # noqa: E402
from arqbim.ifc import circuits as cc  # noqa: E402
from arqbim.model import bim, schedules  # noqa: E402
from arqbim.model.document import Document  # noqa: E402


class Numbers(unittest.TestCase):

    def test_drop(self):
        # 16 A, 20 m, 2,5 mm²: 2 × 0,0225 × 20 × 16 / 2,5 = 5,76 V = 2,50 %
        self.assertAlmostEqual(cc.voltage_drop(16.0, 20.0, 2.5), 5.76 / 230.0 * 100.0, places=6)
        self.assertEqual(cc.drop_limit("lighting"), 3.0)
        self.assertEqual(cc.drop_limit("outlets"), 5.0)

    def test_sized(self):
        self.assertEqual(cc.sized("outlets", 5.0, 10.0), (16.0, 2.5))       # (its type's usual ones)
        self.assertEqual(cc.sized("lighting", 4.0, 15.0), (10.0, 1.5))
        self.assertEqual(cc.sized("outlets", 18.0, 10.0), (20.0, 4.0))      # (more current: the next breaker)
        breaker, section = cc.sized("lighting", 9.0, 60.0)                   # (a long run: a bigger cable)
        self.assertEqual(breaker, 10.0)
        self.assertGreater(section, 1.5)
        self.assertLessEqual(cc.voltage_drop(9.0, 60.0, section), 3.0)


class Circuit(unittest.TestCase):
    """Three outlets wired to their board (17,5 m of conduits): the drop in the report and the table; a section made
    too small by hand fails («queda de tensão»), «Dimensionar» puts it right in one undo step."""

    def test_report_and_size(self):
        doc = Document()
        bim.add_wall(doc, np.array((0.0, 0.0, 0.0)), np.array((6.0, 0.0, 0.0)), catalog.BY_KEY["parede_alv_20"])
        bim.add_point(doc, (5.5, 0.1), "board", 0.0)
        outlets = [bim.add_point(doc, (float(x), 0.1), "outlet", 0.0) for x in (1, 2, 3)]
        circuit = bim.add_circuit(doc, outlets)
        report = doc.ifc.circuit_report(circuit)
        self.assertIsNone(report["drop"])                                   # (not wired: nothing to measure)
        bim.route_circuits(doc)
        report = doc.ifc.circuit_report(circuit)
        expected = cc.voltage_drop(report["current"], report["conduit"], report["section"])
        self.assertAlmostEqual(report["drop"], expected)
        self.assertTrue(report["ok"])
        row = schedules.rows(doc, "circuits")[0]
        self.assertAlmostEqual(row["drop"], expected)
        self.assertEqual(schedules.text_of("drop", row["drop"]), "{:.1f} %".format(expected).replace(".", ","))
        self.assertEqual(bim.size_circuits(doc), [])                        # (as it should be already)
        bim.edit_circuit(doc, circuit, breaker=6.0, section=0.1)            # (a cable far too thin)
        report = doc.ifc.circuit_report(circuit)
        self.assertIn("drop", report["why"])
        steps = len(doc._undo)
        made = bim.size_circuits(doc)
        self.assertEqual(made, [(circuit, 16.0, 2.5)])
        self.assertEqual(len(doc._undo), steps + 1)
        self.assertTrue(doc.ifc.circuit_report(circuit)["ok"])
        doc.undo()
        self.assertIn("drop", doc.ifc.circuit_report(circuit)["why"])
        self.assertEqual(doc.ifc.validate(express_rules=True), [])


if __name__ == "__main__":
    unittest.main()
