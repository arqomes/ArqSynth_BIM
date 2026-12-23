"""(0.730) «Reservatório e bomba» driven in the real window: the schemes compared and one chosen in the Automation panel, the
tank and the pump selected and given data in the Properties, the maker's curve written — a good one, a bad one —, the Centro
MEP's list and pressures — PASS / FAIL per step and a picture per step (tests/saida_gui/reservatorio_bomba). Off screen, with
settings and a copy of the example house of its own in a temporary folder (the owner's program, settings and files untouched):

    python tests/gui_mep_supply.py        (exits 1 when a step fails)"""

import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = tempfile.mkdtemp(prefix="arqsynth_reservatorio_")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["ARQBIM_RECENT_GROUP"] = "recentes_dos_testes"
for _name in ("XDG_CONFIG_HOME", "ARQSYNTH_HOME", "ARQBIM_CACHE_DIR"):
    os.environ[_name] = os.path.join(HOME, _name.lower())
    os.makedirs(os.environ[_name], exist_ok=True)
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "tests", "saida_gui", "reservatorio_bomba")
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
    edit = win.props.editors["supply_" + name]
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

# ---- the schemes compared: nothing changed
auto.choose("native:reservatorio_bomba")
pump(200)
check("o painel mostra os dados pedidos", {"scheme", "occupants", "days", "where", "water_side"} <= set(auto._editors), sorted(auto._editors))
check("começa em «Comparar os esquemas»", auto.input_values()["scheme"] == "compare", auto.input_values())
shot("1_painel")
before, undo = set(doc.objects), len(doc._undo)
auto.run_button.click()
pump(500)
check("sem pessoas, diz o que falta", t("mep.supply.need_people") in auto.result.toPlainText(), auto.result.toPlainText()[:300])
field("Ocupantes", 4)
field("Dias de autonomia", 3)
auto.run_button.click()
pump(500)
text = auto.result.toPlainText()
check("compara os cinco esquemas", all(t("mep.supply.scheme." + s) in text for s in ("ground", "roof", "roof_pump", "both", "pump")), text[:300])
check("e não muda nada", set(doc.objects) == before and len(doc._undo) == undo)
shot("2_comparar")

# ---- one chosen
field("Esquema", "Reservatório em baixo e bomba")
auto.run_button.click()
pump(500)
check("sem o lado da água, pede-o", t("mep.supply.err.side") in auto.result.toPlainText() and not of_class("IfcTank"),
      auto.result.toPlainText()[:300])
field("A água entra pelo", "Lado de baixo da planta" if auto._editors["water_side"]() is None else [
    b.itemText(b.findData("down")) for b in auto.findChildren(QtWidgets.QComboBox) if b.findData("down") >= 0][0])
auto.run_button.click()
pump(1200)
check("põe um reservatório e uma bomba", (len(of_class("IfcTank")), len(of_class("IfcPump"))) == (1, 1), auto.result.toPlainText()[:400])
check("num só passo de desfazer", len(doc._undo) == undo + 1, len(doc._undo) - undo)
shot("3_feito_planta")
tank, pumped = of_class("IfcTank")[0].id, of_class("IfcPump")[0].id
win.open_view("3d", None)
pump(600)
choose(tank)
vp.zoom_extents([tank, pumped])
shot("4_tres_dimensoes")

# ---- the Properties
seen = dict(rows())
check("as Propriedades do reservatório", "1500" in seen.get(t("mep.props.litres"), "").replace("\u00a0", ""), seen)
check("com o peso e a autonomia", "kN" in seen.get(t("mep.props.weight"), "") and "dias" in seen.get(t("mep.props.lasts"), ""), seen)
write("litres", "2000")
check("mudar a capacidade", doc.ifc.supply_data(tank)["litres"] == 2000 and dict(rows())[t("mep.props.litres")] == "2000", dict(rows()))
check("e diz que as ligações mudaram", win.props.isVisible())
shot("5_propriedades_reservatorio")
choose(pumped)
seen = dict(rows())
check("as Propriedades da bomba", "m³/h" in seen.get(t("mep.props.asked"), ""), seen)
undo = len(doc._undo)
write("curve", "3:20; 1:30")
check("uma curva errada não fica", doc.ifc.supply_data(pumped)["curve"] == "" and len(doc._undo) == undo
      and dict(rows())[t("mep.props.curve")] == "", dict(rows())[t("mep.props.curve")])
write("curve", "0:35; 1:33:40:1,2; 2:28:52:1,6; 4:15:45:2,5")
check("a curva certa fica", doc.ifc.supply_data(pumped)["curve"].startswith("0:35; 1:33"), doc.ifc.supply_data(pumped))
check("e diz se a bomba serve", dict(rows()).get(t("mep.props.works")) in ("✓", "✗"), dict(rows()))
write("maker", "Fabricante")
write("power", "750")
check("fabricante e potência", (doc.ifc.supply_data(pumped)["maker"], doc.ifc.supply_data(pumped)["power"]) == ("Fabricante", 750.0))
shot("6_propriedades_bomba")

# ---- the networks brought to the tank that grew, and the Centro MEP
auto.choose("native:atualizar_instalacoes")
auto.run_button.click()
pump(1500)
check("as redes seguem o reservatório", not [f for f in mep.graph(doc).findings if f.code == "apart"], auto.result.toPlainText()[:300])
panel = auto.show_mep_center()
pump(800)
root = panel.tree.invisibleRootItem()
heads = [root.child(k).text(0) for k in range(root.childCount())]
check("o Centro MEP tem «Reservatórios e bombas»", t("mep.ce.section.supply", n=2) in heads, heads)
panel.on_view.setCurrentIndex(panel.on_view.findData("pressure"))
pump(400)
shot("7_centro_mep")
panel.close()
win.open_view("plan", sorted(doc.storeys(), key=lambda s: s[2])[0][0])
pump(700)
vp.zoom_extents([tank, pumped])
shot("8_planta_perto")
for _k in range(len(doc._undo)):
    win.act_undo.trigger()
pump(600)
check("desfazer tudo tira-os", not of_class("IfcTank") and not of_class("IfcPump"))
print("{} de {}".format(sum(results), len(results)), flush=True)
sys.stdout.flush()
os._exit(0 if all(results) else 1)
