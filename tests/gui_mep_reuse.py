"""(0.743) The rainwater kept to be used again, driven in the real window: the garden, the year's rain and where the rest goes written in the
Automation panel; the buried tank, its purple pipes and its garden taps; the tank's volume changed in the Properties and kept when it is run
again; the tank moved by hand and gone to; the Centro MEP; all undone — PASS / FAIL per step and a picture per step
(tests/saida_gui/pluviais_reservatorio). Off screen, with settings and a copy of the example house of its own in a temporary folder:

    python tests/gui_mep_reuse.py        (exits 1 when a step fails)"""

import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = tempfile.mkdtemp(prefix="arqsynth_reuse_")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["ARQBIM_RECENT_GROUP"] = "recentes_dos_testes"
for _name in ("XDG_CONFIG_HOME", "ARQSYNTH_HOME", "ARQBIM_CACHE_DIR"):
    os.environ[_name] = os.path.join(HOME, _name.lower())
    os.makedirs(os.environ[_name], exist_ok=True)
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "tests", "saida_gui", "pluviais_reservatorio")
os.makedirs(OUT, exist_ok=True)

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

_Settings = QtCore.QSettings


class _Own(_Settings):
    """The settings of this run alone, whatever name they are asked by."""

    def __init__(self, *_a):
        super().__init__(os.path.join(HOME, "definicoes.ini"), _Settings.Format.IniFormat)


QtCore.QSettings = _Own

from arqbim import i18n  # noqa: E402

i18n.set_language("pt")
from arqbim.app import create_window  # noqa: E402
from arqbim.model import bim, clashes, mep  # noqa: E402
from arqbim.model import mep_drawings as md  # noqa: E402
from arqbim.model import mep_rain as mr  # noqa: E402
from arqbim.model import mep_rain_out as mo  # noqa: E402
from arqbim.model import mep_reuse as mu  # noqa: E402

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


def shot(name, widget=None):
    pump(300)
    (widget or win).grab().save(os.path.join(OUT, name + ".png"))


def check(name, ok, more=""):
    results.append(bool(ok))
    print("{}  {}{}".format("PASS" if ok else "FAIL", name, "" if ok else "  <- {}".format(more)), flush=True)


def field(name, value):
    """An input of the panel set as a hand does."""
    for row in range(auto.inputs.rowCount()):
        label = auto.inputs.itemAt(row, QtWidgets.QFormLayout.ItemRole.LabelRole)
        if label is None or label.widget() is None or label.widget().text().rstrip(":") != name:
            continue
        box = auto.inputs.itemAt(row, QtWidgets.QFormLayout.ItemRole.FieldRole).widget()
        if isinstance(box, QtWidgets.QComboBox):
            box.setCurrentIndex(box.findText(value))
        elif isinstance(box, QtWidgets.QAbstractButton):
            box.setChecked(value)
        else:
            box.setValue(value)
        return
    raise KeyError(name)


def choose(guid):
    vp.set_selection([guid])
    pump(400)


copy = os.path.join(HOME, "casa.ifc")
shutil.copy(os.path.join(ROOT, "exemplos", "Casa de teste completa.ifc"), copy)
win.open_path(copy)
for _k in range(600):
    pump(100)
    if not win.doc.loading and len(win.doc.objects) > 50:
        break
doc = win.doc
win.set_module("automation")
pump(300)
auto = win.automation_panel


def run(key, ms=900):
    """An automation chosen in the panel and its button pressed: the words it answers."""
    auto.choose("native:" + key)
    pump(150)
    auto.run_button.click()
    pump(ms)
    return auto.result.toPlainText()


def pieces(kind=None):
    return [o.id for o, _e, k in mr.mm.elements(doc, mr.SYSTEM) if (kind is None or k == kind) and mr.mm.stamp_of(doc.ifc, o.id, mr.SYSTEM)]


def pipes():
    nodes = mep.graph(doc).nodes
    return [g for net, _s in mr.networks(doc) for g in net.members if nodes[g].kind == "segment"]


def told(item, out):
    """Every line of a tree, both its columns."""
    for k in range(item.childCount()):
        out.append((item.child(k).text(0) + " | " + item.child(k).text(1)) if item.columnCount() > 1 else item.child(k).text(0))
        told(item.child(k), out)
    return out


def bad():
    return [f for f in mr.report(doc).faults if f[0] not in ("bare", "far")]


def tank():
    return next((p for p in mu.pieces(doc) if p.kind == mu.TANK), None)


def taps():
    return [p for p in mu.pieces(doc) if p.kind == mu.TAP]


def mine():
    nodes = mep.graph(doc).nodes
    out = {c.guid for c in mo.chambers(doc)} | {p.guid for p in mu.pieces(doc)}
    return out | {g for net, _s in mr.networks(doc) + mu.networks(doc) for g in net.members if nodes[g].kind != "equipment"}


def new_clashes():
    ids = mine()
    return [(doc.get(c.a).name, doc.get(c.b).name) for c in clashes.find(doc) if {c.a, c.b} & ids]


panel = win.props
# ---- the rainwater and where it goes, then (0.743) the garden
auto.choose("native:gerar_pluviais")
pump(200)
field("Chuva (mm/h)", 150)
field("A água da chuva vai para", "Rede pluvial pública")
field("Sai pelo", "Lado de baixo da planta")
field("Profundidade desse ponto (m)", 2)
auto.run_button.click()
pump(5000)
check("sem jardim, não há reservatório", mo.chambers(doc) and not mu.pieces(doc), mu.pieces(doc))
auto.choose("native:aproveitar_chuva")
pump(200)
field("Jardim a regar (m²)", 200)
field("Chuva por ano (mm)", 700)
undo = len(doc._undo)
shot("1_painel")
auto.run_button.click()
pump(6000)
text = auto.result.toPlainText()
print(text[:2600])
one = tank()
check("faz o reservatório, enche-o e leva a água às torneiras", one is not None and taps() and all(j for p in mu.pieces(doc) for _a, _w, j in p.ports.values())
      and len(doc._undo) == undo + 1, (mu.pieces(doc), len(doc._undo) - undo))
check("diz o volume, o consumo e a bomba", all(x in text for x in ("Reservatório de água da chuva:", "Num dia de verão", "A bomba, dentro do reservatório")), text[:1500])
check("diz que não é potável e o que falta verificar", "só para rega e lavagem" in text and "o filtro antes do reservatório" in text, text[-1500:])
check("nada por resolver", not bad(), mr.report(doc).faults)
check("a água guardada não toca na potável", all(set(n.systems) == {"reuse"} for n, _s in mu.networks(doc)) and not [f for f in mep.graph(doc).findings if f.code.startswith("mixed")])
check("sem conflitos novos", not new_clashes(), new_clashes()[:6])
win.open_view("3d", None)
pump(700)
vp.zoom_extents(sorted(mine()))
shot("2_reservatorio_em_3d")
choose(one.guid)
lines = told(panel.tree.invisibleRootItem(), [])
check("o reservatório diz o volume e as medidas", "rain_tank_m3" in panel.editors and any("Medidas por fora" in x for x in lines), lines[-20:])
shot("3_reservatorio")
editor = panel.editors.get("rain_tank_m3")
if editor is not None:
    editor.setText("6")
    editor.editingFinished.emit()
    pump(6000)
check("o volume muda nas Propriedades", abs(mu.litres_of(tank()) - 6000) < 40 and not bad() and not new_clashes(), (mu.litres_of(tank()), bad(), new_clashes()[:4]))
run("aproveitar_chuva", 5000)
check("gerar outra vez mantém o volume", abs(mu.litres_of(tank()) - 6000) < 40 and not bad(), (mu.litres_of(tank()), bad()))
choose(taps()[0].guid)
lines = told(panel.tree.invisibleRootItem(), [])
check("a torneira diz que a água não é potável", any("não potável" in x for x in lines), lines[-12:])
shot("4_torneira")
# ---- moved by hand: it stays there and the pipes go to it
import numpy as np  # noqa: E402

one = tank()
m = np.eye(4)
m[:3, 3] = 0.5, -0.4, 0.0
bim.transform_objects(doc, [one.guid], m, "Mover")
pump(800)
at = tank().back
text = run("aproveitar_chuva", 6000)
check("movido à mão, fica onde o puseram e os tubos vão ter com ele", tank().back == at and all(j for _a, _w, j in tank().ports.values()) and not bad() and not new_clashes(),
      (tank().ports, bad(), new_clashes()[:4], text[:600]))
center = auto.show_mep_center()
pump(1500)
said = told(center.tree.invisibleRootItem(), [])
check("o Centro MEP mostra a água guardada", any(s.startswith("Água da chuva guardada") for s in said) and any(s.startswith("Torneira de rega") for s in said), said[:60])
center.close()
kinds = [v for v in md.views(doc) if v[1].startswith("reuse")]
check("a água não potável tem planta, esquema e isometria", {k for k, _r in kinds} == {md.PLAN, md.SCHEME, md.ISO}, kinds)
for _k in range(len(doc._undo)):
    win.act_undo.trigger()
pump(1200)
check("desfazer tudo tira o reservatório", not mu.pieces(doc) and not mo.chambers(doc) and not pipes(), (mu.pieces(doc), len(pipes())))
print("{} de {}".format(sum(results), len(results)), flush=True)
sys.stdout.flush()
os._exit(0 if all(results) else 1)
