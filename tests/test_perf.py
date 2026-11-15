"""(0.597) core/perf.py: the stopwatch on each step of an edit (docs/PLANO-ESTRUTURA-FLUIDA.md)."""

import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from arqbim.core import perf  # noqa: E402


class _Thing:
    def slow(self):
        time.sleep(0.002)
        return 7


perf.instrument(_Thing, ["slow", "missing"], "t.")


class PerfTest(unittest.TestCase):
    def test_nothing_recorded_out_of_an_edit(self):
        before = perf.last
        self.assertEqual(_Thing().slow(), 7)
        self.assertIs(perf.last, before)
        self.assertFalse(perf.recording())

    def test_steps_added_up_by_name(self):
        started = perf.begin("Mover")
        self.assertTrue(started)
        self.assertFalse(perf.begin("dentro"))          # (nested: the outer record only)
        t = _Thing()
        t.slow()
        t.slow()
        with perf.step("outro"):
            pass
        rec = perf.end(started)
        self.assertIs(perf.last, rec)
        ms, calls, depth = rec.steps["t.slow"]
        self.assertEqual(calls, 2)
        self.assertGreater(ms, 3.0)
        self.assertEqual(depth, 0)
        self.assertGreaterEqual(rec.total_ms, ms)
        self.assertEqual(rec.top(1)[0][0], "t.slow")
        self.assertIn("Mover", rec.text())

    def test_instrument_once(self):
        fn = _Thing.__dict__["slow"]
        perf.instrument(_Thing, ["slow"], "t.")
        self.assertIs(_Thing.__dict__["slow"], fn)


if __name__ == "__main__":
    unittest.main()
