"""(0.752) A fixture moved by hand in the real window: a small house with its water and its drains, the basin taken with «Mover» and the mouse and
its pipes going with it, one step to undo, what is said when they go through something or are locked, and the button that lays them again —
PASS / FAIL per step and a picture per step (tests/saida_gui/loucas). Off screen, with settings of its own in a temporary folder (the owner's
program, settings and files untouched):

    python tests/gui_fixture_move.py        (exits 1 when a step fails)"""

import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = tempfile.mkdtemp(prefix="arqsynth_loucas_")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["ARQBIM_RECENT_GROUP"] = "recentes_dos_testes"
for _name in ("XDG_CONFIG_HOME", "ARQSYNTH_HOME", "ARQBIM_CACHE_DIR"):
    os.environ[_name] = os.path.join(HOME, _name.lower())
    os.makedirs(os.environ[_name], exist_ok=True)
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
OUT = os.path.join(ROOT, "tests", "saida_gui", "loucas")
os.makedirs(OUT, exist_ok=True)

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtGui, QtTest, QtWidgets  # noqa: E402

_Settings = QtCore.QSettings
Qt = QtCore.Qt


class _Own(_Settings):
    """The settings of this run alone, whatever name they are asked by."""

    def __init__(self, *_a):
        super().__init__(os.path.join(HOME, "definicoes.ini"), _Settings.Format.IniFormat)


QtCore.QSettings = _Own

from arqbim import i18n  # noqa: E402

i18n.set_language("pt")
from arqbim.app import create_window  # noqa: E402
from arqbim.model import commands  # noqa: E402
from arqbim.model import mep_water as mw  # noqa: E402
from test_mep_crossings import SIDES, house  # noqa: E402

QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: QtWidgets.QMessageBox.StandardButton.Discard)
app, win = create_window()
for _font in ("segoeui.ttf", "segoeuib.ttf", "arial.ttf"):
    QtGui.QFontDatabase.addApplicationFont(os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", _font))
win.resize(1536, 860)
win.show()
vp, canvas, results, mouse = win.viewport, win.canvas, [], [0.0, 0.0]


def pump(ms=200):
    end = time.time() + ms / 1000
    while time.time() < end:
        app.processEvents()
        time.sleep(0.004)


def shot(name):
    pump(400)
    win.grab().save(os.path.join(OUT, name + ".png"))


def check(name, ok, more=""):
    results.append(bool(ok))
    print("{}  {}{}".format("PASS" if ok else "FAIL", name, "" if ok else "  <- {}".format(more)), flush=True)


def deliver():
    if hasattr(canvas, "_process_events"):
        canvas._process_events()


def to(p, steps=4):
    start = np.array(mouse)
    for i in range(1, steps + 1):
        mouse[:] = start + (np.array(p) - start) * i / steps
        point = QtCore.QPoint(int(round(mouse[0])), int(round(mouse[1])))
        target = getattr(canvas, "_subwidget", canvas)
        QtWidgets.QApplication.sendEvent(target, QtGui.QMouseEvent(QtCore.QEvent.Type.MouseMove, QtCore.QPointF(point), QtCore.QPointF(
            target.mapToGlobal(point)), Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
        pump(30)
        deliver()


def click():
    for what in (QtTest.QTest.mousePress, QtTest.QTest.mouseRelease):
        what(canvas, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QtCore.QPoint(int(round(mouse[0])), int(round(mouse[1]))))
        pump(50)
        deliver()


def type_value(text):
    QtTest.QTest.keyClicks(canvas, text)
    pump(80)
    QtTest.QTest.keyClick(canvas, Qt.Key.Key_Return)
    pump(700)


made = house([[(4.4, "wc"), (5.4, "basin"), (7.4, "kitchen_sink"), (8.2, "water_heater")]])
path = os.path.join(HOME, "casa.ifc")
made.ifc.save(path) if hasattr(made.ifc, "save") else made.save(path)
win.open_path(path)
for _k in range(400):
    pump(100)
    if not win.doc.loading and len(win.doc.objects) > 8:
        break
doc = win.doc
check("as águas e os esgotos gerados", commands.run(doc, "doc.mep.water.generate", SIDES).ok)
pump(1500)
ifc = doc.ifc
told, say = [], win.message
win.message = lambda text, *a, **k: (told.append((text, k.get("action") or next((x for x in a if hasattr(x, "text")), None))), say(text, *a, **k))[1]
line = lambda g: np.array(ifc.segment_params(g)[:2])        # noqa: E731
every = lambda: {e.GlobalId: line(e.GlobalId) for e in ifc.file.by_type("IfcPipeSegment")}      # noqa: E731
said = lambda: ([f["text"] for f in commands.run(doc, "doc.mep.connectivity", {}).data["findings"]], commands.run(doc, "doc.mep.clashes", {}).data["crossings"])      # noqa: E731
basin = next(e.GlobalId for e in ifc.file.by_type("IfcSanitaryTerminal") if e.Name.startswith("Lavat"))
at = lambda g: ifc._placement_si(ifc.by_guid(g))[:3, 3].copy()      # noqa: E731
free = lambda g: [p.Name for p in ifc.ports(g) if ifc.port_system(p) in ("cold", "hot", "waste", "sewage") and ifc.connected(p) is None]      # noqa: E731
notice = lambda: [text for text, _b in told if "acompanha" in text]      # noqa: E731
same = lambda one, other: one.keys() == other.keys() and all(np.allclose(one[g], other[g], atol=1e-9) for g in one)      # noqa: E731
check("sem nada por ligar nem cruzamentos", said() == ([], []) and free(basin) == [], (said(), free(basin)))


def went(d):
    """Whether the basin went the distance typed, the way of the mouse (d: that distance along it, (3,)) — a few degrees off, as a hand does."""
    d, by = np.array(d, float), at(basin) - start
    far = float(np.linalg.norm(d))
    return abs(float(np.linalg.norm(by)) - far) < 1e-4 and float(np.dot(by, d)) / far ** 2 > 0.98


seen = []                                           # (whether a warning's balloon was there after each move)


def carry(d, text, name=""):
    """The basin taken with «Mover»: a click on it, the mouse the way of d (3,), and the distance typed."""
    vp.set_selection([basin])
    pump(400)
    win.tool_actions["move"].trigger()
    pump(250)
    spot = at(basin)
    to(vp.project(spot))
    click()
    to(np.array(vp.project(spot + np.array(d, float))))
    type_value(text)
    pump(1500)                                      # (the watch of the networks looks a moment later)
    seen.append(any(type(w).__name__ == "Notice" and w.isVisible() and w.kind == "warning" for w in win.findChildren(QtWidgets.QWidget)))
    if name:
        shot(name)
    QtTest.QTest.keyClick(canvas, Qt.Key.Key_Escape)
    pump(700)


# ---- along its wall: the pipes go with it, and there is nothing to say
win.open_view("plan", doc.active_storey)
pump(900)
start, was, undo, here = at(basin), every(), len(doc._undo), len(doc._redo)
del told[:]
carry((0.7, 0.0, 0.0), "0,1")
check("com Mover e 0,1 o lavatório anda 10 cm ao longo da parede", went((0.1, 0, 0)), (at(basin) - start, win.last_message))
check("os tubos dele acompanham: nada por ligar", free(basin) == [] and said()[0] == [], (free(basin), said()[0]))
check("sem passar por dentro de nada", said()[1] == [], said()[1])
check("os outros ramais ficam onde estavam", sum(g in every() and np.allclose(every()[g], was[g], atol=1e-6) for g in was) >= len(was) - 14, len(was))
check("é um só passo de desfazer", len(doc._undo) == undo + 1, len(doc._undo) - undo)
check("e não aparece aviso nenhum", notice() == [], notice())
shot("1_ao_longo_da_parede")
win.act_undo.trigger()
pump(700)
check("desfazer põe a louça e os tubos onde estavam", same(every(), was) and np.allclose(at(basin), start, atol=1e-9))
win.act_redo.trigger()
pump(700)
check("refazer volta a levá-los", went((0.1, 0, 0)) and free(basin) == [] and said() == ([], []), (free(basin), said()))
win.act_undo.trigger()
pump(700)

# ---- away from the wall: joined, but the short way across, and said, with the button
del told[:]
came_in = mw.read(doc).came_in
carry((0.0, 0.7, 0.0), "0,2", "2_para_fora_com_aviso")
check("20 cm para fora da parede: continua ligado", went((0, 0.2, 0)) and free(basin) == [], (at(basin) - start, free(basin)))
check("e diz por onde os tubos passam, num balão à vista", len(notice()) == 1 and "mas" in notice()[0] and seen[-1], (notice(), seen))
button = next((b for text, b in told if "acompanha" in text), None)
check("com o botão «Atualizar instalações»", button is not None and button.text() == "Atualizar instalações", button)
if button is not None:
    button.trigger() if hasattr(button, "trigger") else button.click()
    pump(3000)
check("o botão volta a traçar: ligado e sem cruzamentos", free(basin) == [] and said() == ([], []), (free(basin), said(), win.last_message))
check("a água continua a entrar no mesmo sítio", came_in is not None and np.allclose(mw.read(doc).came_in, came_in, atol=1e-3), (came_in, mw.read(doc).came_in))
shot("3_depois_de_atualizar")
while len(doc._undo) > undo:
    win.act_undo.trigger()
    pump(500)
check("desfazer põe tudo como estava", same(every(), was) and np.allclose(at(basin), start, atol=1e-9))

# ---- a locked network: the fixture moves, its pipes stay, and why
check("a rede trancada", commands.run(doc, "doc.mep.water.lock", {"elements": sorted(was), "locked": True}).ok)
pump(500)
del told[:]
carry((0.7, 0.0, 0.0), "0,1", "4_rede_trancada")
check("com a rede trancada nenhum tubo se mexe", same(every(), was) and went((0.1, 0, 0)))
check("e diz porquê, num balão à vista", len(notice()) == 1 and "trancada" in notice()[0] and seen[-1], (notice(), seen))
while len(doc._undo) > undo:
    win.act_undo.trigger()
    pump(500)
check("desfazer põe tudo como estava, outra vez", same(every(), was) and np.allclose(at(basin), start, atol=1e-9))
check("o IFC continua válido", ifc.validate(express_rules=True) == [])
print("{} de {}".format(sum(results), len(results)), flush=True)
sys.stdout.flush()
os._exit(0 if all(results) else 1)
