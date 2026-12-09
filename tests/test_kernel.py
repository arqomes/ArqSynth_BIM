"""0.664 — Windows may refuse a library of the geometry kernel the first time it is loaded (Smart App Control asks
Microsoft's service about each unsigned one) and accept it moments later: the first «Gerar BIM» of a session failed
with «An Application Control policy has blocked this file», the second went well. A call into the kernel is tried
again when that is what the error says; when Windows goes on refusing, the command fails whole (the document as it
was) with words for the architect — and any other error of the kernel goes on as it always did."""

import os
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

from arqbim.i18n import _STRINGS, t  # noqa: E402
from arqbim.ifc import kernel  # noqa: E402
from arqbim.ifc import model as ifc_model  # noqa: E402
from arqbim.model import commands, concept_commands  # noqa: E402,F401
from arqbim.model.document import Document  # noqa: E402

REFUSED = ("boost::dll::shared_library::load() failed: An Application Control policy has blocked this file. "
           "[system:4551]")


class Refusing:
    """A call into the kernel that Windows refuses the first `times` times."""

    def __init__(self, times, error=REFUSED, then="made"):
        self.times, self.error, self.then, self.calls = times, error, then, 0

    def __call__(self, *_args, **_more):
        self.calls += 1
        if self.calls <= self.times:
            raise RuntimeError(self.error)
        return self.then


class Call(unittest.TestCase):
    def test_what_is_a_block(self):
        self.assertTrue(kernel.blocked(RuntimeError(REFUSED)))
        self.assertTrue(kernel.blocked(RuntimeError("boost::dll::shared_library::load() failed: other words")))
        self.assertTrue(kernel.blocked(ImportError("DLL load failed while importing _ifcopenshell_wrapper")))
        self.assertFalse(kernel.blocked(RuntimeError("Failed to process shape")))
        self.assertFalse(kernel.blocked(RuntimeError("")))

    def test_nothing_wrong_nothing_waited(self):
        naps = []
        self.assertEqual(kernel.call(lambda: 7, sleep=naps.append), 7)
        self.assertEqual(naps, [])

    def test_refused_once_then_accepted(self):
        naps, fn = [], Refusing(1)
        with self.assertLogs("arqbim.ifc", level="WARNING") as said:
            self.assertEqual(kernel.call(fn, sleep=naps.append), "made")
        self.assertEqual((fn.calls, naps, len(said.records)), (2, [kernel.WAITS[0]], 1))
        naps, fn = [], Refusing(3)
        with self.assertLogs("arqbim.ifc", level="WARNING"):
            self.assertEqual(kernel.call(fn, sleep=naps.append), "made")
        self.assertEqual((fn.calls, naps), (4, list(kernel.WAITS)))              # (the last try of all)

    def test_refused_every_time_is_said(self):
        naps, fn = [], Refusing(99)
        with self.assertLogs("arqbim.ifc", level="WARNING"):
            with self.assertRaises(kernel.KernelBlocked) as caught:
                kernel.call(fn, sleep=naps.append)
        self.assertEqual((fn.calls, naps), (len(kernel.WAITS) + 1, list(kernel.WAITS)))
        self.assertEqual(str(caught.exception), t("lib.kernel_blocked"))
        self.assertEqual((caught.exception.code, kernel.CODE), ("kernel_blocked", "kernel_blocked"))
        self.assertIsInstance(caught.exception, RuntimeError)
        self.assertIn("Application Control", str(caught.exception.__cause__))    # (the library's own words kept)
        self.assertLess(sum(kernel.WAITS), 6.0)                                  # (never a long wait)

    def test_any_other_error_goes_on_as_it_is(self):
        naps, fn = [], Refusing(99, "Failed to process shape")
        with self.assertRaises(RuntimeError) as caught:
            kernel.call(fn, sleep=naps.append)
        self.assertNotIsInstance(caught.exception, kernel.KernelBlocked)
        self.assertEqual((fn.calls, naps), (1, []))                              # (not tried again)
        with self.assertRaises(ValueError):
            kernel.call(self._value_error)

    @staticmethod
    def _value_error():
        raise ValueError(REFUSED)                                                # (not the kernel's kind of error)

    def test_the_words_are_for_the_architect(self):
        self.assertIn("lib.kernel_blocked", _STRINGS)
        words = _STRINGS["lib.kernel_blocked"][0]
        self.assertIn("Windows", words)
        for name in ("boost", "dll", "Smart App Control desligado"):
            self.assertNotIn(name, words)


class InTheProgram(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(kernel, "WAITS", (0.0, 0.0, 0.0))            # (the tests do not wait)
        patcher.start()
        self.addCleanup(patcher.stop)

    def house(self):
        doc = Document()
        self.assertTrue(commands.run(doc, "concept.sample.load", {"sketch": False}).ok)
        return doc

    def test_generating_goes_through_a_first_refusal(self):
        doc = self.house()
        real = ifc_model.ifcopenshell.geom.iterator
        seen = {"n": 0}

        def once(*args, **more):
            seen["n"] += 1
            if seen["n"] == 1:
                raise RuntimeError(REFUSED)
            return real(*args, **more)

        with mock.patch.object(ifc_model.ifcopenshell.geom, "iterator", side_effect=once):
            with self.assertLogs("arqbim.ifc", level="WARNING"):
                result = commands.run(doc, "concept.generate", {})
        self.assertTrue(result.ok, result.message)
        self.assertGreaterEqual(seen["n"], 2)
        self.assertEqual(len(doc.ifc.file.by_type("IfcWall")), 17)

    def test_refused_to_the_end_the_command_fails_whole(self):
        doc = self.house()
        mark, walls = doc.undo_mark(), len(doc.ifc.file.by_type("IfcWall"))
        with mock.patch.object(ifc_model.ifcopenshell.geom, "iterator", side_effect=RuntimeError(REFUSED)):
            with self.assertLogs(level="WARNING"):
                result = commands.run(doc, "concept.generate", {})
        self.assertFalse(result.ok)
        self.assertEqual((result.error, result.message), ("kernel_blocked", t("lib.kernel_blocked")))
        self.assertEqual((doc.undo_mark(), len(doc.ifc.file.by_type("IfcWall"))), (mark, walls))
        self.assertEqual(doc.concept.links, [])
        # and once Windows lets it through, the same command goes well
        result = commands.run(doc, "concept.generate", {})
        self.assertTrue(result.ok, result.message)
        self.assertEqual(len(doc.ifc.file.by_type("IfcWall")), walls + 17)

    def test_one_shape_refused_is_never_an_element_without_its_shape(self):
        doc = self.house()
        self.assertTrue(commands.run(doc, "concept.generate", {}).ok)
        wall = doc.ifc.file.by_type("IfcWall")[0]
        settings = doc.ifc._settings()
        with mock.patch.object(ifc_model.ifcopenshell.geom, "create_shape", side_effect=RuntimeError(REFUSED)):
            with self.assertLogs("arqbim.ifc", level="WARNING"):
                with self.assertRaises(kernel.KernelBlocked):
                    doc.ifc._kernel_mesh(settings, wall)
        # the kernel making nothing of an element is still «no shape», as before
        with mock.patch.object(ifc_model.ifcopenshell.geom, "create_shape",
                               side_effect=RuntimeError("Failed to process shape")):
            self.assertIsNone(doc.ifc._kernel_mesh(settings, wall))
        self.assertIsNotNone(doc.ifc._kernel_mesh(settings, wall))


class Warm(unittest.TestCase):
    def test_started_and_left_only_on_windows(self):
        with mock.patch.object(kernel.subprocess, "Popen") as popen, mock.patch.object(kernel, "os", types.SimpleNamespace(name="posix")):
            self.assertIsNone(kernel.warm())
            popen.assert_not_called()
        with mock.patch.object(kernel.subprocess, "Popen") as popen, mock.patch.object(kernel, "os", types.SimpleNamespace(name="nt")):
            self.assertIsNone(kernel.warm())
            popen.assert_called_once()
            args, more = popen.call_args
            self.assertEqual(args[0][:2], [sys.executable, "-c"])
            self.assertIn("ifcopenshell.geom.iterator", args[0][2])
            self.assertIn("create_shape", args[0][2])

    def test_never_in_the_way(self):
        with mock.patch.object(kernel.subprocess, "Popen", side_effect=OSError("no")), \
                mock.patch.object(kernel, "os", types.SimpleNamespace(name="nt")):
            with self.assertLogs("arqbim.ifc", level="WARNING"):
                self.assertIsNone(kernel.warm())

    def test_what_it_runs_makes_shapes(self):
        said = kernel.warm(wait=True)
        self.assertIn("ok 2", said, said)


if __name__ == "__main__":
    unittest.main()
