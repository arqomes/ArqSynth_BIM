"""(0.742) Where the rainwater goes, driven in the real window: the rain, the destination, the side and the depth written in the Automation
panel; the buried collectors and their chambers; a chamber's measures changed in the Properties and kept when it is run again; the Centro
MEP; all undone — PASS / FAIL per step and a picture per step (tests/saida_gui/pluviais_destino). Off screen, with settings and a copy of
the example house of its own in a temporary folder:

    python tests/gui_mep_rain_out.py        (exits 1 when a step fails)"""

import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = tempfile.mkdtemp(prefix="arqsynth_rainout_")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["ARQBIM_RECENT_GROUP"] = "recentes_dos_testes"
for _name in ("XDG_CONFIG_HOME", "ARQSYNTH_HOME", "ARQBIM_CACHE_DIR"):
    os.environ[_name] = os.path.join(HOME, _name.lower())
    os.makedirs(os.environ[_name], exist_ok=True)
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "tests", "saida_gui", "pluviais_destino")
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
from arqbim.model import clashes, mep  # noqa: E402
from arqbim.model import mep_rain as mr  # noqa: E402
from arqbim.model import mep_rain_out as mo  # noqa: E402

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


panel = win.props
# ---- (0.742) where the water goes
auto.choose("native:gerar_pluviais")
pump(200)
field("Chuva (mm/h)", 150)
field("A água da chuva vai para", "Rede pluvial pública")
field("Sai pelo", "Lado de baixo da planta")
field("Profundidade desse ponto (m)", 1.5)
undo = len(doc._undo)
auto.run_button.click()
pump(6000)
text = auto.result.toPlainText()
print(text[:2500])
boxes = mo.chambers(doc)
check("com o destino, faz os coletores e as caixas", boxes and mr.report(doc).out.rows and len(doc._undo) == undo + 1, (len(boxes), len(doc._undo) - undo))
check("diz para onde vai, a que profundidade e se lá chega", "rede pluvial pública" in text and "abaixo do piso térreo" in text, text[:1500])
check("nada por resolver nos coletores", not bad(), mr.report(doc).faults)
check("nenhuma água da chuva nos esgotos", all(set(n.systems) == {"rain"} for n, _s in mr.networks(doc)))
mine = {c.guid for c in boxes} | set(pipes())
check("sem conflitos novos", not [c for c in clashes.find(doc) if {c.a, c.b} & mine], [(doc.get(c.a).name, doc.get(c.b).name) for c in clashes.find(doc) if {c.a, c.b} & mine][:6])
win.open_view("3d", None)
pump(700)
vp.zoom_extents(sorted(mine))
shot("8_coletores_em_3d")
choose(boxes[0].guid)
lines = told(panel.tree.invisibleRootItem(), [])
check("a caixa diz as medidas e o que recebe", "chamber_deep" in panel.editors and any("tubo(s) de águas pluviais" in x or "Recebe" in x for x in lines), lines[-20:])
shot("9_caixa")
editor = panel.editors.get("chamber_deep")
if editor is not None:
    editor.setText("1,2")
    editor.editingFinished.emit()
    pump(1500)
check("a profundidade muda nas Propriedades", abs(doc.ifc.supply_data(boxes[0].guid)["deep"] - 1.2) < 1e-6, doc.ifc.supply_data(boxes[0].guid))
text = run("gerar_pluviais", 4000)
check("gerar outra vez respeita a caixa alterada", abs(doc.ifc.supply_data(boxes[0].guid)["deep"] - 1.2) < 1e-6 and not bad(), (text[:300], bad()))
center = auto.show_mep_center()
pump(1500)
said = told(center.tree.invisibleRootItem(), [])
check("o Centro MEP mostra os coletores e as caixas", any(s.startswith("No chão") for s in said) and any(s.startswith("Caixa pluvial") for s in said), said[:60])
center.close()
for _k in range(len(doc._undo)):
    win.act_undo.trigger()
pump(1200)
check("desfazer tudo tira os coletores", not mo.chambers(doc) and not pipes(), (len(mo.chambers(doc)), len(pipes())))
print("{} de {}".format(sum(results), len(results)), flush=True)
sys.stdout.flush()
os._exit(0 if all(results) else 1)