"""(0.656) The program started as the owner starts it — arqbim.app.main's own steps: the window made, the start page
with no project open —, then Novo, a project closed, Novo again. The window's battery (gui_smoke) makes its window
another way and never saw it: the types' actions made again while the window was being made were still the window's
(deleteLater) when «no project open» kept every action's state, and Novo and Abrir gave it back to actions already
deleted — «Internal C++ object (PySide6.QtGui.QAction) already deleted», no project could be started.

In a process of its own (one QApplication, one window), with the settings and the user's folder of a temporary home."""

import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SCRIPT = r"""
import os, sys
sys.path.insert(0, {root!r})
from PySide6 import QtCore, QtTest, QtWidgets
from arqbim.app import create_window
import shiboken6

app, win = create_window()
win.show()
win.start_without_project()                  # (as app.main)


def pump(ms):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


pump(800)                                    # (the deferred deletes done)
kept = win._enabled_no_project
dead = [a for a in kept if not shiboken6.isValid(a)]
types = list(win.draw_type_actions.values()) + list(win.classify_actions.values()) + list(win.opening_actions.values())
b = win.title_bar.buttons
greyed = win.no_project and not any(a.isEnabled() for a in types) and not win.act_save.isEnabled() \
    and win.act_new.isEnabled() and win.act_open.isEnabled() \
    and not any(b[name].isEnabled() for name in ("save", "undo", "redo", "sync")) \
    and all(b[name].isEnabled() for name in ("new", "open")) and not win.title_bar.project.text()
QtTest.QTest.mouseClick(b["new"], QtCore.Qt.MouseButton.LeftButton)
pump(300)
made = not win.no_project and win.act_save.isEnabled() and all(a.isEnabled() for a in win.draw_type_actions.values()) \
    and b["save"].isEnabled() and not b["undo"].isEnabled() and not b["redo"].isEnabled() \
    and bool(win.title_bar.project.text())
# the types made again (their actions with them) and the project closed before the events turn: Novo again
win._types_signature = None
win._refresh_types()
win.doc.modified = False
closed = win.close_project() and win.no_project
pump(500)
none_dead = all(shiboken6.isValid(a) for a in win._enabled_no_project)
win.new_document()
pump(300)
again = not win.no_project and all(a.isEnabled() for a in win.draw_type_actions.values())
print("RESULTADO", len(dead), greyed, made, closed, none_dead, again, flush=True)
sys.stdout.flush()
os._exit(0 if (not dead and greyed and made and closed and none_dead and again) else 3)
"""

# (0.751) the theme changed: the views' tabs with it (they kept the colours of the one before) and the title bar. Not kept
# as the choice (theme.apply, not set_theme): the settings are the user's
THEMES = r"""
import os, sys
sys.path.insert(0, {root!r})
from PySide6 import QtCore
from arqbim.app import create_window
from arqbim.ui import theme

app, win = create_window()
win.show()


def pump(ms):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


pump(600)
win.new_document()
pump(300)
seen = []
for name in ("dark", "light", "bege", "light"):
    theme.apply(name)
    win._restyle()
    pump(200)
    tabs, own = (w.palette().window().color().name() for w in (win.view_bar, app))
    seen.append(tabs == own and theme.C["window"] in win.title_bar.styleSheet())
print("RESULTADO", *seen, flush=True)
os._exit(0 if all(seen) else 3)
"""


class StartAsTheProgram(unittest.TestCase):
    def said(self, script):
        home = tempfile.mkdtemp(prefix="arqsynth_arranque_")
        env = dict(os.environ, ARQSYNTH_HOME=home, QT_QPA_PLATFORM="offscreen", PYTHONIOENCODING="utf-8")
        done = subprocess.run([sys.executable, "-c", script.format(root=ROOT)], env=env, cwd=home,
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        self.assertEqual(done.returncode, 0, "\n" + done.stdout[-2000:] + "\n" + done.stderr[-3000:])
        return done.stdout

    def test_the_tabs_follow_the_theme(self):
        self.assertIn("RESULTADO True True True True", self.said(THEMES))

    def test_new_after_start(self):
        self.assertIn("RESULTADO 0 True True True True True", self.said(SCRIPT))


if __name__ == "__main__":
    unittest.main()
