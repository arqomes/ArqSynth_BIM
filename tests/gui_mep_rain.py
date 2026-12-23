"""(0.741) The rainwater driven in the real window: asked for with no rain said (laid, and told that nothing is sized), the rain written in
the Automation panel, run again, a gutter's section changed in the Properties — its outlets and pipes with it —, an outlet's own lines, a
pipe locked, the state, the Centro MEP, the drawings on sheets, taken away — PASS / FAIL per step and a picture per step
(tests/saida_gui/pluviais). Off screen, with settings and a copy of the example house of its own in a temporary folder:

    python tests/gui_mep_rain.py        (exits 1 when a step fails)"""

import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = tempfile.mkdtemp(prefix="arqsynth_rain_")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["ARQBIM_RECENT_GROUP"] = "recentes_dos_testes"
for _name in ("XDG_CONFIG_HOME", "ARQSYNTH_HOME", "ARQBIM_CACHE_DIR"):
    os.environ[_name] = os.path.join(HOME, _name.lower())
    os.makedirs(os.environ[_name], exist_ok=True)
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "tests", "saida_gui", "pluviais")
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
from arqbim.i18n import t  # noqa: E402
from arqbim.model import mep, rain_calc  # noqa: E402
from arqbim.model import mep_rain as mr  # noqa: E402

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


# ---- with no rain said
auto.choose("native:gerar_pluviais")
pump(200)
check("o painel mostra as escolhas", {"rain", "shape", "rain_to", "rain_side", "rain_depth"} == set(auto._editors), sorted(auto._editors))
had = {g["guid"] for g in rain_calc.gutters(doc)}
undo = len(doc._undo)
auto.run_button.click()
pump(5000)
text = auto.result.toPlainText()
print(text[:3000])
check("faz as caleiras, os bocais e os tubos", pieces("gutter") and pieces("outlet") and pipes(), (len(pieces()), len(pipes())))
check("diz que falta a chuva e não dimensiona", t("mep.rw.no_rain") in text and mr.report(doc).state in ("none", "to_size"), mr.report(doc).state)
check("num só passo de desfazer", len(doc._undo) - undo == 1, len(doc._undo) - undo)
shot("1_sem_chuva")

# ---- the rain said
field("Chuva (mm/h)", 150)
auto.run_button.click()
pump(4000)
text = auto.result.toPlainText()
check("com a chuva, diz a água e o que cada tubo leva", "150 mm/h" in text and "l/s" in text, text[:500])
check("nada por resolver", not bad(), mr.report(doc).faults)
check("não se apresenta como projeto aprovado", t("mep.rw.concept") in text and t("mep.rw.pending.where") in text, text)
win.open_view("3d", None)
pump(700)
vp.zoom_extents(pieces() + pipes())
shot("2_em_3d")
undo = len(doc._undo)
text = run("gerar_pluviais", 2500)
check("outra vez: nada muda", len(doc._undo) == undo, text[:300])
text = run("estado_pluviais", 1200)
check("o estado diz a cobertura de cada tubo e o que falta", "m² de cobertura" in text and "Falta verificar" in text and ", 0 ponto(s) a rever" in text, text[:600])

# ---- a gutter's section in the Properties
panel = win.props
gutter = next(g for g in pieces("gutter") if any(doc.ifc.rain_params(o)["host"] == g for o in pieces("outlet")))
choose(gutter)
lines = told(panel.tree.invisibleRootItem(), [])
combo = panel.editors.get("gutter_size")
check("a caleira diz a secção e a água", combo is not None and combo.currentText() == "15 × 10" and any(x.startswith(t("mep.props.rain_flow")) and " l/s" in x for x in lines), lines[-20:])
shot("3_caleira")
if combo is not None:
    k = combo.findText("20 × 12,5")
    combo.setCurrentIndex(k)
    combo.activated.emit(k)
    pump(2500)
check("outra secção: os bocais e os tubos vão com ela", [round(v, 4) for v in doc.ifc.gutter_size(gutter)] == [0.2, 0.125] and not bad(), (doc.ifc.gutter_size(gutter), bad()))
check("os bocais ficam no fundo da caleira", all(abs(doc.ifc.rain_params(o)["at"][2] - doc.get(doc.ifc.rain_params(o)["host"]).mesh.bounds()[0][2]) < 0.004 for o in pieces("outlet")))
check("num só passo", len(doc._undo) == undo + 1, len(doc._undo) - undo)
shot("4_outra_seccao")
outlet = pieces("outlet")[0]
choose(outlet)
lines = told(panel.tree.invisibleRootItem(), [])
check("o bocal diz a caleira, o tubo e a cobertura que serve", all(any(x.startswith(w + " |") for x in lines) for w in (
    t("mep.rw.name.gutter"), t("mep.props.pipe_d"), t("mep.props.roof_area"), t("mep.props.rain_flow"))), lines)
shot("5_bocal")
win.act_undo.trigger()
pump(900)
check("desfazer volta à secção anterior", [round(v, 4) for v in doc.ifc.gutter_size(gutter)] == [0.15, 0.1] and not bad(), doc.ifc.gutter_size(gutter))

# ---- locked
one = pipes()[0]
choose(one)
text = run("trancar_redes")
check("trancar serve para os tubos de queda", any(state == "locked" for _n, state in mr.networks(doc)), text[:300])

# ---- the Centro MEP
center = auto.show_mep_center()
pump(1500)
said = told(center.tree.invisibleRootItem(), [])
check("o Centro MEP tem as águas pluviais", any(s.startswith("Águas pluviais (") for s in said), said[:60])
check("e cada bocal com a água que recebe", any(s.startswith("Bocal") and "l/s" in s for s in said), said[:80])
check("nenhum tubo dado como conflito com a sua caleira", not any("Calha" in s and "×" in s and "queda" in s for s in said), [s for s in said if "×" in s])
center.tree.expandAll()
shot("6_centro_mep")
center.close()

# ---- the drawings
sheets = len(doc.sheets)
auto.choose("native:folhas_redes")
pump(200)
field("Redes", "Esgotos e pluviais")
auto.run_button.click()
pump(3000)
check("a planta, o esquema e a isometria em folhas", len(doc.sheets) > sheets and any("pluviais" in s.name.lower() for s in doc.sheets), [s.name for s in doc.sheets])
for k, s in enumerate(doc.sheets):
    if "pluviais" in s.name.lower():
        win.open_sheet(k)
        pump(1500)
        shot("7_folha_{}".format(k))

# ---- away
auto.choose("native:tirar_outras")
pump(200)
field("O que tirar", "Águas pluviais")
auto.run_button.click()
pump(2000)
left = [state for _n, state in mr.networks(doc)]
check("tirar: só o tubo trancado fica, e as caleiras que já cá estavam", "free" not in left and not pieces("gutter") and had <= {g["guid"] for g in rain_calc.gutters(doc)}, (left, pieces()))
for _k in range(len(doc._undo)):
    win.act_undo.trigger()
pump(1200)
check("desfazer tudo tira-as", not pieces() and not pipes() and {g["guid"] for g in rain_calc.gutters(doc)} == had, (len(pieces()), len(pipes())))
print("{} de {}".format(sum(results), len(results)), flush=True)
sys.stdout.flush()
os._exit(0 if all(results) else 1)