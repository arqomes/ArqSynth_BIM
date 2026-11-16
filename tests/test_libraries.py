"""0.603 — the optional libraries (arqbim/libraries.py): what a command says when its library does not load."""

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from arqbim import libraries  # noqa: E402
from arqbim.i18n import t  # noqa: E402


class Libraries(unittest.TestCase):

    def setUp(self):
        libraries._USABLE.clear()

    def tearDown(self):
        libraries._USABLE.clear()

    def test_installed(self):
        self.assertTrue(libraries.installed("json"))
        self.assertTrue(libraries.installed("json, os"))                 # (several: the first's package)
        self.assertFalse(libraries.installed("no_such_library_arqsynth"))

    def test_usable(self):
        self.assertTrue(libraries.usable("json"))
        self.assertFalse(libraries.usable("no_such_library_arqsynth"))
        with mock.patch.object(libraries, "on_windows", return_value=True):
            libraries._USABLE.clear()
            self.assertTrue(libraries.usable("json"))                    # (tried in another process: loads)
            libraries._USABLE.clear()
            with mock.patch("subprocess.run") as run:
                run.return_value.returncode = 1                          # (blocked: the import fails there)
                self.assertFalse(libraries.usable("json"))
                self.assertFalse(libraries.usable("json"))               # (once a session)
                self.assertEqual(run.call_count, 1)

    def test_blocked_part(self):
        """0.626: a library that loads but has a part Windows blocks when it is first used (a Mitsuba plugin)."""
        said = ('RuntimeError: [PluginManager] Error while loading plugin "…\\dielectric.dll": An Application Control '
                'policy has blocked this file.')
        self.assertTrue(libraries.blocked(said))
        self.assertTrue(libraries.blocked("ImportError: DLL load failed while importing _core"))
        self.assertFalse(libraries.blocked("ValueError: the scene has no camera"))
        self.assertFalse(libraries.blocked(None))

    def test_text(self):
        with mock.patch.object(libraries, "on_windows", return_value=True), \
                mock.patch.object(libraries, "installed", return_value=True):
            said = libraries.text("render")
            self.assertIn("Smart App Control", said)
            self.assertIn("ArqSynth BIM.bat", said)
            self.assertIn("mitsuba", said)
        with mock.patch.object(libraries, "installed", return_value=False):
            self.assertEqual(libraries.text("usdz"), t("lib.missing", what=t("lib.what.usdz"), lib="usd-core"))
        with mock.patch.object(libraries, "on_windows", return_value=False), \
                mock.patch.object(libraries, "installed", return_value=True):
            self.assertNotIn("Smart App Control", libraries.text("3dm"))  # (on Linux, never «blocked»)
        for what in libraries.LIBRARIES:
            self.assertTrue(libraries.text(what))


if __name__ == "__main__":
    unittest.main()
