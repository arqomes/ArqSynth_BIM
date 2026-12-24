"""(0.750) Pipes moved by hand in the real window: a small house with its water and its drains, a pipe taken with «Mover» and the mouse, its
height and its length typed in the Properties, the stack moved with the drains that come to it, what is said when it cannot be, undone —
PASS / FAIL per step and a picture per step (tests/saida_gui/tubos). Off screen, with settings of its own in a temporary folder (the owner's
program, settings and files untouched):

    python tests/gui_pipe_move.py        (exits 1 when a step fails)"""

import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = tempfile.mkdtemp(prefix="arqsynth_tubos_")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["ARQBIM_RECENT_GROUP"] = "recentes_dos_testes"
for _name in ("XDG_CONFIG_HOME", "ARQSYNTH_HOME", "ARQBIM_CACHE_DIR"):
    os.environ[_name] = os.path.join(HOME, _name.lower())
    os.makedirs(os.environ[_name], exist_ok=True)
sys.path[:0] = [ROOT, os.path.join(ROOT, "tests")]
OUT = os.path.join(ROOT, "tests", "saida_gui", "tubos")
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


def panel_set(name, text):
    edit = win.props.editors[name]
    edit.setText(text)
    edit.editingFinished.emit()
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
line = lambda g: np.array(ifc.segment_params(g)[:2])        # noqa: E731
pipes = lambda system: [e.GlobalId for e in ifc.file.by_type("IfcPipeSegment") if ifc.system_of(e.GlobalId) == system and not ifc.is_elbow(e.GlobalId)]     # noqa: E731
size = lambda g: float(np.linalg.norm(np.subtract(*line(g))))        # noqa: E731
fixtures = lambda: {e.Name: ifc._placement_si(e) for c in ("IfcSanitaryTerminal", "IfcElectricAppliance") for e in ifc.file.by_type(c)}      # noqa: E731
still = fixtures()
said = lambda: ([f["text"] for f in commands.run(doc, "doc.mep.connectivity", {}).data["findings"]], commands.run(doc, "doc.mep.clashes", {}).data["crossings"])      # noqa: E731
quiet = said()
check("sem nada por ligar nem cruzamentos", quiet == ([], []), quiet)
cold = max((g for g in pipes("cold") if abs(np.subtract(*line(g))[2]) < 0.01), key=size)

# ---- «Mover», with the mouse and the distance typed
win.open_view("plan", doc.active_storey)
pump(900)
vp.set_selection([cold])
pump(400)
was, undo = {g: line(g) for g in pipes("cold")}, len(doc._undo)
win.tool_actions["move"].trigger()
pump(250)
middle = line(cold).mean(axis=0)
to(vp.project(middle))
click()
to(np.array(vp.project(middle + (0.0, 0.6, 0.0))))
type_value("0,1")
QtTest.QTest.keyClick(canvas, Qt.Key.Key_Escape)
pump(300)
gone = float(line(cold)[0][1] - was[cold][0][1])
check("com Mover e 0,1 anda 10 cm para o lado", abs(gone - 0.1) < 1e-4, (gone, win.last_message))
check("os tubos ligados acompanham, num só passo de desfazer", len(doc._undo) == undo + 1 and said()[0] == [] and sum(
    not np.allclose(line(g), was[g], atol=1e-4) for g in was if ifc.by_guid(g) is not None) > 2, (len(doc._undo) - undo, said()[0]))
check("as louças ficam no sítio", all(np.allclose(fixtures()[k], still[k], atol=1e-9) for k in still))
check("e nada fica por cima de nada", said()[1] == [], said()[1])
shot("1_movido_na_planta")

# ---- its height and its length, in the Properties
win.open_view("3d", None)
pump(700)
walls = [o.id for o in doc.objects.values() if o.is_bim and not o.ifc_class.startswith(("IfcPipe", "IfcValve", "IfcStack", "IfcSanitary", "IfcElectric"))]
vp.set_hidden_elements(set(walls))
vs = np.concatenate([doc.get(g).mesh.verts for g in pipes("cold") if doc.get(g) is not None])
eye = (vs.min(axis=0) + vs.max(axis=0)) / 2
vp.look_at(eye + np.array((-2.2, 4.4, 1.6)), eye)
shot("2_antes")
z = float(line(cold)[0][2])
others = {g: line(g) for s in ("hot", "sewage", "waste") for g in pipes(s)}
vp.set_selection([cold])
pump(500)
panel_set("segment_z", "{:.2f}".format(z + 0.2).replace(".", ","))
check("a cota do eixo nas Propriedades: sobe 20 cm", abs(float(line(cold)[0][2]) - round(z + 0.2, 2)) < 1e-4, (z, line(cold)[0][2], win.last_message))
check("só a água fria se mexe", all(np.allclose(line(g), others[g], atol=1e-6) for g in others) and all(
    np.allclose(fixtures()[k], still[k], atol=1e-9) for k in still))
check("continua tudo ligado", said()[0] == [], said()[0])
shot("3_mais_alto")
panel_set("segment_z", "0,56")               # (just over the outlets: no room for a bend)
check("à altura das saídas: diz o que o impede e nada muda", "Não foi possível" in win.last_message and "«Tubo" in win.last_message and abs(
    float(line(cold)[0][2]) - round(z + 0.2, 2)) < 1e-4, (win.last_message, line(cold)[0][2]))
vp.set_selection([cold])
pump(400)
length = size(cold)
panel_set("segment_length", "{:.2f}".format(length + 0.1).replace(".", ","))
check("o comprimento nas Propriedades", abs(size(cold) - round(length + 0.1, 2)) < 1e-4 and said()[0] == [], (length, size(cold), win.last_message, said()[0]))

# ---- the stack, with the drains
stack = max((g for g in pipes("sewage") if abs(np.subtract(*line(g))[2]) > 0.9 * size(g)), key=size)
win.open_view("plan", doc.active_storey)
vp.set_hidden_elements(set())
pump(700)
vp.set_selection([stack])
pump(400)
before = line(stack)[0].copy()
win.tool_actions["move"].trigger()
pump(250)
foot = line(stack)[0]
to(vp.project(foot))
click()
to(np.array(vp.project(foot + (0.7, 0.0, 0.0))))
type_value("0,1")
QtTest.QTest.keyClick(canvas, Qt.Key.Key_Escape)
pump(300)
check("o tubo de queda anda e os ramais rodam com ele", abs(float(np.linalg.norm((line(stack)[0] - before)[:2])) - 0.1) < 1e-4 and said()[0] == [], (line(stack)[0] - before, win.last_message, said()[0]))
check("as louças continuam no sítio", all(np.allclose(fixtures()[k], still[k], atol=1e-9) for k in still))
win.open_view("3d", None)
vp.set_hidden_elements(set(walls))
pump(500)
vp.look_at(eye + np.array((-2.2, 4.4, 1.6)), eye)
shot("4_tubo_de_queda")
check("o IFC continua válido", ifc.validate(express_rules=True) == [])
while len(doc._undo) > undo:
    win.act_undo.trigger()
    pump(250)
check("desfazer põe tudo como estava", all(np.allclose(line(g), was[g], atol=1e-9) for g in was))
print("{} de {}".format(sum(results), len(results)), flush=True)
sys.stdout.flush()
os._exit(0 if all(results) else 1)