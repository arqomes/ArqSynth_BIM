"""(0.726) The «Centro MEP» driven in the real window: opened from the Automation panel's button on the example house with
its water and circuits made, a network chosen, isolated, hidden, gone to, the building seen through, every result painted
in the plan and in 3D, a change read again by itself, another project — PASS / FAIL per step and a picture per step
(tests/saida_gui/centro_mep). Off screen, with settings and a copy of the house of its own in a temporary folder (the
owner's program, settings and files untouched):

    python tests/gui_mep_center.py        (exits 1 when a step fails)"""

import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = tempfile.mkdtemp(prefix="arqsynth_centro_mep_")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["ARQBIM_RECENT_GROUP"] = "recentes_dos_testes"
for _name in ("XDG_CONFIG_HOME", "ARQSYNTH_HOME", "ARQBIM_CACHE_DIR"):
    os.environ[_name] = os.path.join(HOME, _name.lower())
    os.makedirs(os.environ[_name], exist_ok=True)
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "tests", "saida_gui", "centro_mep")
os.makedirs(OUT, exist_ok=True)

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtGui, QtTest, QtWidgets  # noqa: E402

_Settings = QtCore.QSettings


class _Own(_Settings):
    """The settings of this run alone, whatever name they are asked by."""

    def __init__(self, *_a):
        super().__init__(os.path.join(HOME, "definicoes.ini"), _Settings.Format.IniFormat)


QtCore.QSettings = _Own

from arqbim import i18n  # noqa: E402

i18n.set_language("pt")
from arqbim.app import create_window  # noqa: E402
from arqbim.i18n import t  # noqa: E402
from arqbim.model import commands  # noqa: E402
from arqbim.model import mep_center as mc  # noqa: E402

QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: QtWidgets.QMessageBox.StandardButton.Discard)
app, win = create_window()
for _font in ("segoeui.ttf", "segoeuib.ttf", "arial.ttf"):
    QtGui.QFontDatabase.addApplicationFont(os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", _font))
win.resize(1536, 860)
win.show()
vp, results = win.viewport, []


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


def run(name, **params):
    result = commands.run(win.doc, name, params)
    if not result.ok:
        raise RuntimeError(result.message)
    return result.data


def picture(kind):
    panel.on_view.setCurrentIndex(panel.on_view.findData(kind))
    pump(150)


copy = os.path.join(HOME, "casa.ifc")
shutil.copy(os.path.join(ROOT, "exemplos", "Casa de teste completa.ifc"), copy)
win.open_path(copy)
for _k in range(600):
    pump(100)
    if not win.doc.loading and len(win.doc.objects) > 50:
        break
doc = win.doc
run("doc.mep.configure", pressure=300, power="single")
run("doc.mep.water.generate", water_side="down", sewer_side="down")
run("doc.mep.size")
run("doc.mep.electric.generate")
pump(500)

# (a project read slowly is not read again by itself, by the panel's own rule: how fast this computer is now is not what is looked at here)
from arqbim.ui import mep_center as centre_ui  # noqa: E402

centre_ui.QUICK = 60.0

# ---- opened as the owner does
win.set_module("automation")
pump(300)
auto = win.automation_panel
auto.choose("native:estado_redes")
check("o botão aparece com as automações de instalações", auto.center_button.isVisible())
QtTest.QTest.mouseClick(auto.center_button, QtCore.Qt.MouseButton.LeftButton)
pump(500)
panel = win.mep_center
check("o painel abre em baixo, já lido", panel.isVisible() and not panel.stale and panel.center.pieces)
check("a janela não cresce", win.width() == 1536, win.width())
check("a lista tem altura para se ler", panel.tree.height() >= 100, panel.tree.height())
shot("1_aberto")
again = auto.show_mep_center()
check("abrir outra vez é o mesmo painel", again is panel)
auto.choose("native:mobilar")
pump(100)
check("o botão só com as instalações", not auto.center_button.isVisible())

# ---- a network chosen
item = panel.tree.invisibleRootItem().child(0).child(0)
item.setSelected(True)
pump(200)
net = set(panel.chosen())
check("escolher na lista escolhe na vista", net and vp.selection == net, (len(net), len(vp.selection)))
win.open_view("3d", None)
pump(500)
panel.buttons["only"].click()
pump(300)
others = [o.id for o in doc.objects.values() if o.is_bim and o.id not in net]
check("isolar mostra só a rede", all(vp.is_shown(doc.get(g)) for g in net) and not any(vp.is_shown(doc.get(g)) for g in others))
picture("flow")
lines = [line for line in vp.service_marks.lines if line[1] in net]
drawn = sum(len(o.geometry.positions.data) for o in vp._service_objects)
check("e o sentido da água só dela", len(lines) * 2 <= drawn <= len(lines) * 6, (len(lines), drawn))
shot("2_isolada")
panel.buttons["hide"].click()
pump(300)
check("ocultar esconde só a rede", not any(vp.is_shown(doc.get(g)) for g in net) and all(vp.is_shown(doc.get(g)) for g in others))
panel.buttons["all"].click()
pump(300)
check("mostrar tudo", all(vp.is_shown(doc.get(g)) for g in (*net, *others)) and vp.service_marks is None and not vp.colours)
panel.tree.clearSelection()
panel.buttons["fade"].click()
pump(300)
check("transparente: tudo menos as instalações", vp.faded_ids == {o.id for o in doc.objects.values() if o.is_bim}
      - set(panel.center.pieces))
picture("state")
shot("3_transparente")

# ---- the results, in the plan
win.open_view("plan", doc.active_storey)
pump(600)
check("a planta tem as cores do mapa", vp.colours == vp.service_marks.colours and vp.colours)
pts = np.array([p.at for g in panel.center.nets[1][1].members for p in panel.center.read.nodes[g].ports])
vp.set_view("top", center=(pts.min(0) + pts.max(0)) / 2, radius=5.5)
for kind in mc.PICTURES[1:]:
    picture(kind)
    found = vp.service_marks
    check("mapa: " + t("mep.ce.pic." + kind), found is not None and found.kind == kind and vp._service_objects)
    shot("4_" + kind)

# ---- (0.728) a fixture moved away from its pipes: said at once, put right with one click
import math  # noqa: E402
from unittest import mock  # noqa: E402

from arqbim.model import bim, fixture_follow  # noqa: E402
from arqbim.model import mep_update as mu  # noqa: E402

picture("none")
wc = sorted(o.id for o in doc.objects.values() if o.is_bim and doc.ifc.kind_of(o.id) == "fixture"
            and doc.ifc.fixture_params(o.id)["kind"] == "wc")[0]
check("nada fora do sítio: sem botão", not panel.update_button.isVisible())


def move(dx, alone=True):
    """alone (0.752): its pipes stay where they were, as those that cannot go after it."""
    turn = math.radians(doc.ifc.fixture_params(wc)["angle"])
    m = np.eye(4)
    m[:2, 3] = dx * math.cos(turn), dx * math.sin(turn)
    if alone:
        with mock.patch.object(fixture_follow, "follow", return_value=None):
            bim.transform_objects(doc, [wc], m, "Mover")
    else:
        bim.transform_objects(doc, [wc], m, "Mover")


def quiet():
    for _k in range(200):
        pump(100)
        if not panel.stale:
            break
    pump(500)


undone = len(doc._undo)
move(0.1, alone=False)
quiet()
check("os tubos vão com a louça: nada fora do sítio, sem botão", mu.behind(doc) == 0 and not panel.update_button.isVisible(), mu.behind(doc))
while len(doc._undo) > undone:
    doc.undo()
quiet()
move(0.15)
quiet()
check("o aviso diz a louça que saiu do sítio", doc.get(wc).name in win.notice.shown_text()
      and win.notice.action_button.isVisible(), win.notice.shown_text())
check("e o painel tem o botão", panel.update_button.isVisible())
vp.set_view("top", center=np.array([*doc.ifc.fixture_params(wc)["back"][:2], 0.0]), radius=3.0)
shot("6_fora_do_sitio")
pipes = {o.id for o in doc.objects.values() if o.is_bim and o.ifc_class == "IfcPipeSegment"}
QtTest.QTest.mouseClick(win.notice.action_button, QtCore.Qt.MouseButton.LeftButton)
quiet()
now = {o.id for o in doc.objects.values() if o.is_bim and o.ifc_class == "IfcPipeSegment"}
check("o botão do aviso refaz só o que mudou", mu.behind(doc) == 0 and len(pipes & now) > len(pipes) / 3 and now - pipes,
      (mu.behind(doc), len(pipes & now), len(pipes)))
check("a Automação mostra o que fez", auto.isVisible() and doc.get(wc).name in auto.result.toPlainText(), auto.result.toPlainText())
check("sem botão outra vez", not panel.update_button.isVisible())
shot("7_atualizado")
move(-0.15)
quiet()
QtTest.QTest.mouseClick(panel.update_button, QtCore.Qt.MouseButton.LeftButton)
quiet()
check("o botão do painel faz o mesmo", mu.behind(doc) == 0 and auto.isVisible())

# ---- a free 3D sketch in the project: its plans open (they did not, 0.725-0.726)
from arqbim.model.document import SketchObject  # noqa: E402

sketch = SketchObject("Desenho livre", np.eye(4), doc.get(wc).mesh.copy())
doc.objects[sketch.id] = sketch
try:
    vp._show_rooms()
    ok, more = bool(vp._rooms_here()), "sem ambientes"
except Exception as exc:                                # noqa: BLE001
    ok, more = False, repr(exc)
check("a planta abre com um desenho livre em 3D", ok, more)
del doc.objects[sketch.id]

# ---- a change, another project
picture("clashes")
before = panel.center
run("doc.mep.water.clear")
check("uma alteração fica por ler", panel.stale)
for _k in range(200):
    pump(100)
    if not panel.stale:
        break
check("e é lida sozinha", not panel.stale and panel.center is not before)
check("sem marcas de tubos que já não há", all(doc.get(m[1]) is not None for m in vp.service_marks.lines))
item = panel.tree.invisibleRootItem().child(0)
panel._go(item)
pump(300)
win.act_new.trigger()
pump(1500)
check("outro projeto: nada do primeiro", vp.service_marks is None and not vp.faded_ids and not vp.colours)
check("e o painel diz que não há instalações", panel.summary.text() == t("mep.ce.empty"), panel.summary.text())
shot("5_outro_projeto")
panel.close()
pump(200)
check("fechado", not panel.isVisible() and win._isolated is None)

print("{} de {}".format(sum(results), len(results)), flush=True)
sys.stdout.flush()
os._exit(0 if all(results) else 1)
