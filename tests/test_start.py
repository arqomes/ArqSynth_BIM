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
from PySide6 import QtCore, QtWidgets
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
greyed = win.no_project and not any(a.isEnabled() for a in types) and not win.act_save.isEnabled() \
    and win.act_new.isEnabled() and win.act_open.isEnabled()
win.new_document()                           # Novo
pump(300)
made = not win.no_project and win.act_save.isEnabled() and all(a.isEnabled() for a in win.draw_type_actions.values())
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


class StartAsTheProgram(unittest.TestCase):
    def test_new_after_start(self):
        home = tempfile.mkdtemp(prefix="arqsynth_arranque_")
        env = dict(os.environ, ARQSYNTH_HOME=home, QT_QPA_PLATFORM="offscreen", PYTHONIOENCODING="utf-8")
        done = subprocess.run([sys.executable, "-c", SCRIPT.format(root=ROOT)], env=env, cwd=home,
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        self.assertEqual(done.returncode, 0, "\n" + done.stdout[-2000:] + "\n" + done.stderr[-3000:])
        self.assertIn("RESULTADO 0 True True True True True", done.stdout)


if __name__ == "__main__":
    unittest.main()
