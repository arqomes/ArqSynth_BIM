"""(0.645) Closing the project without closing the program (docs/PLANO-PROJETOS-ABERTOS.md, step 1): the view tabs with
no project open — the house alone, shown; no view opens until a project comes (reset) —, the ribbon's button and its
picture, the window's list of what stays usable. The window itself: gui_smoke's close_project_flow."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "/tmp"), "arqbim_test_cache"))

from PySide6 import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

from arqbim.i18n import t  # noqa: E402
from arqbim.ui import art_icons, ribbon, view_tabs  # noqa: E402

PLAN = ("plan", "piso0")
CAMERA = {"position": (1.0, 2.0, 3.0), "rotation": (0.0, 0.0, 0.0, 1.0), "focus": (0.0, 0.0, 0.0), "fov": 45.0,
          "width": 16.0, "height": 9.0, "zoom": 1.0}


def tearDownModule():
    for widget in QtWidgets.QApplication.topLevelWidgets():
        widget.close()
        widget.deleteLater()
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete.value)


class NoProjectTabs(unittest.TestCase):
    def setUp(self):
        self.bar = QtWidgets.QTabBar()
        self.shown = []
        self.tabs = view_tabs.ViewTabs(self.bar, self.shown.append, lambda key: "/".join(key),
                                       lambda: dict(CAMERA), lambda state: None)

    def test_house_alone_then_a_project(self):
        tabs = self.tabs
        tabs.open(view_tabs.THREE_D)
        tabs.open(PLAN)
        tabs.clear()                                          # (the project closed)
        self.assertEqual(tabs.keys, [view_tabs.START])
        self.assertEqual(self.bar.count(), 1)
        self.assertEqual(tabs.current(), view_tabs.START)
        self.assertEqual(self.shown[-1], view_tabs.START)     # (the start page in front)
        self.assertEqual(tabs.cameras, {})                    # (nothing kept of the closed project's views)
        for key in (view_tabs.THREE_D, PLAN, view_tabs.PRESENT):
            tabs.open(key)                                    # (no view without a project)
        self.assertEqual(tabs.keys, [view_tabs.START])
        tabs.close(0)                                         # (the house stays)
        self.assertEqual(tabs.keys, [view_tabs.START])
        tabs.step(1)
        self.assertEqual(tabs.current(), view_tabs.START)
        tabs.reset()                                          # (a project opened or made: its views again)
        self.assertEqual(tabs.keys, [view_tabs.START, view_tabs.THREE_D])
        self.assertEqual(tabs.current(), view_tabs.THREE_D)
        tabs.open(PLAN)
        self.assertEqual(tabs.keys, [view_tabs.START, view_tabs.THREE_D, PLAN])


class Commands(unittest.TestCase):
    def test_ribbon_button_and_picture(self):
        file_panel = dict(ribbon.PANELS["home"])["file"]
        names = [n for item in file_panel for n in (item if isinstance(item, tuple) else (item,))]
        self.assertIn("close_project", names)
        self.assertIn("close_project", art_icons.NAMES)
        self.assertFalse(art_icons.pixmap("close_project").isNull())
        self.assertEqual(t("act.close_project"), "Fechar projeto")
        self.assertTrue(t("tip.close_project"))

    def test_kept_without_a_project(self):
        from arqbim.ui.main_window import MainWindow
        keep = MainWindow.NO_PROJECT_KEEP
        for name in ("act_new", "act_open", "act_new_from_base", "act_open_shared", "act_start_page", "act_quit"):
            self.assertIn(name, keep)
        for name in ("act_save", "act_save_as", "act_close_project", "act_undo", "act_pdf"):
            self.assertNotIn(name, keep)                      # (they need a project)
        self.assertEqual(set(MainWindow.NO_PROJECT_HEADER), {"save", "undo", "redo", "sync"})


if __name__ == "__main__":
    unittest.main()
