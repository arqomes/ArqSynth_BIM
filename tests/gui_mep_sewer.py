"""(0.731) «Esgotos até à rua» driven in the real window: the drains taken to the public network in the Automation panel, a
network too shallow and one deep enough, an inspection chamber selected and changed in the Properties, the Centro MEP and the
networks' report — PASS / FAIL per step and a picture per step (tests/saida_gui/esgotos_rua). Off screen, with settings and a
copy of the example house of its own in a temporary folder (the owner's program, settings and files untouched):

    python tests/gui_mep_sewer.py        (exits 1 when a step fails)"""

import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = tempfile.mkdtemp(prefix="arqsynth_esgotos_")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["ARQBIM_RECENT_GROUP"] = "recentes_dos_testes"
for _name in ("XDG_CONFIG_HOME", "ARQSYNTH_HOME", "ARQBIM_CACHE_DIR"):
    os.environ[_name] = os.path.join(HOME, _name.lower())
    os.makedirs(os.environ[_name], exist_ok=True)
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "tests", "saida_gui", "esgotos_rua")
os.makedirs(OUT, exist_ok=True)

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
from arqbim.model import mep  # noqa: E402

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
        else:
            box.setValue(value)
        return
    raise KeyError(name)


def of_class(cls):
    return sorted((o for o in doc.objects.values() if o.is_bim and o.ifc_class == cls), key=lambda o: o.name)


def rows():
    tree = win.props.tree
    out = []

    def walk(item):
        for k in range(item.childCount()):
            child = item.child(k)
            box = tree.itemWidget(child, 1)
            out.append((child.text(0), box.text() if isinstance(box, QtWidgets.QLineEdit) else box.currentText() if isinstance(
                box, QtWidgets.QComboBox) else child.text(1)))
            walk(child)
    walk(tree.invisibleRootItem())
    return out


def choose(guid):
    vp.set_selection([guid])
    pump(400)


def write(name, text):
    """Typed in a row of the Properties, Enter."""
    edit = win.props.editors["chamber_" + name]
    edit.setFocus()
    edit.selectAll()
    QtTest.QTest.keyClicks(edit, text)
    QtTest.QTest.keyClick(edit, QtCore.Qt.Key.Key_Return)
    pump(500)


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

# ---- the drains to the street
CHAMBER = "IfcDistributionChamberElement"
auto.choose("native:esgotos_rua")
pump(200)
check("o painel mostra os dados pedidos", {"sewer", "sewer_side", "sewer_out", "sewer_depth", "terrace", "own"} == set(auto._editors),
      sorted(auto._editors))
shot("1_painel")
undo = len(doc._undo)
field("Esgotos", "Rede pública")
field("Os esgotos saem pelo", "Lado de baixo da planta")
auto.run_button.click()
pump(1200)
text = auto.result.toPlainText()
made = of_class(CHAMBER)
check("põe as caixas de visita", len(made) >= 2 and t("mep.out.last.end") in [o.name for o in made], text[:600])
check("num só passo de desfazer", len(doc._undo) == undo + 1, len(doc._undo) - undo)
check("pede a profundidade da rede", t("mep.size.miss.sewer_depth") in text, text[-900:])
check("diz por onde as prumadas respiram", "piso térreo" in text and "Prumada D1" in text, text[-900:])
shot("2_feito")
field("Profundidade da rede (m)", 0.5)
auto.run_button.click()
pump(900)
text = auto.result.toPlainText()
check("rede alta demais: diz quanto falta e o que estudar", t("mep.out.study") in text, text[-1500:])
shot("3_rede_alta")
field("Profundidade da rede (m)", 2)
auto.run_button.click()
pump(900)
text = auto.result.toPlainText()
check("rede funda: chegam por gravidade", "chegam lá por gravidade" in text and t("mep.out.study") not in text, text[-1500:])

last = next(o for o in of_class(CHAMBER) if o.name == t("mep.out.last.end"))
other = next(o for o in of_class(CHAMBER) if o.id != last.id)
win.open_view("3d", None)
pump(600)
choose(last.id)
vp.zoom_extents([o.id for o in of_class(CHAMBER)])
shot("4_tres_dimensoes")

# ---- a chamber in the Properties
seen = dict(rows())
check("as Propriedades da caixa", {t("mep.props.chamber_side"), t("mep.props.chamber_deep"), t("mep.props.chamber_cover")} <= set(seen), seen)
check("sem as de um reservatório", t("mep.props.litres") not in seen, seen)
shot("5_propriedades")
choose(other.id)
was, undo = doc.ifc.supply_data(other.id), len(doc._undo)
write("deep", "1,75")
check("mudar a profundidade", doc.ifc.supply_data(other.id)["deep"] == 1.75 and len(doc._undo) == undo + 1, doc.ifc.supply_data(other.id))
write("deep", "50")
check("uma profundidade impossível não fica", doc.ifc.supply_data(other.id)["deep"] == 1.75 and len(doc._undo) == undo + 1
      and dict(rows())[t("mep.props.chamber_deep")] == "1,75", dict(rows())[t("mep.props.chamber_deep")])
shot("6_propriedades_mudadas")
auto.choose("native:atualizar_instalacoes")
auto.run_button.click()
pump(1200)
check("a que mudou fica", doc.get(other.id) is not None and doc.ifc.supply_data(other.id)["deep"] == 1.75, auto.result.toPlainText()[:300])

# ---- the Centro MEP, the report
panel = auto.show_mep_center()
pump(800)


def heads(item, out):
    for k in range(item.childCount()):
        out.append(item.child(k).text(0))
        heads(item.child(k), out)
    return out


said = heads(panel.tree.invisibleRootItem(), [])
check("o Centro MEP tem as caixas da rede", t("mep.ce.chambers", n=len(of_class(CHAMBER))) in said, said[:60])
panel.tree.expandAll()
shot("7_centro_mep")
panel.close()
from arqbim.model import networks_report  # noqa: E402

html = networks_report.report_html(doc)
check("a memória das redes fala da saída", t("nrep.h.out") in html, html[:200])
win.open_view("plan", next(s[0] for s in sorted(doc.storeys(), key=lambda s: s[2])))
pump(700)
vp.zoom_extents([o.id for o in of_class(CHAMBER)])
shot("8_planta")
vp.zoom_extents([last.id])
shot("9_planta_perto")
for _k in range(len(doc._undo)):
    win.act_undo.trigger()
pump(600)
check("desfazer tudo tira-as", not of_class(CHAMBER))
print("{} de {}".format(sum(results), len(results)), flush=True)
sys.stdout.flush()
os._exit(0 if all(results) else 1)
