"""(0.733) The telecommunications driven in the real window: generated after the electricity in the Automation panel, run again, one
locked and one deleted, their state, the Centro MEP, the ducts, the plan on a sheet, taken away — PASS / FAIL per step and a picture
per step (tests/saida_gui/telecomunicacoes). Off screen, with settings and a copy of the example house of its own in a temporary
folder (the owner's program, settings and files untouched):

    python tests/gui_mep_telecom.py        (exits 1 when a step fails)"""

import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = tempfile.mkdtemp(prefix="arqsynth_telecom_")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["ARQBIM_RECENT_GROUP"] = "recentes_dos_testes"
for _name in ("XDG_CONFIG_HOME", "ARQSYNTH_HOME", "ARQBIM_CACHE_DIR"):
    os.environ[_name] = os.path.join(HOME, _name.lower())
    os.makedirs(os.environ[_name], exist_ok=True)
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "tests", "saida_gui", "telecomunicacoes")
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
from arqbim.model import mep_telecom as mt  # noqa: E402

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


def kinds():
    out = {}
    for o, _e, kind in mt.points(doc):
        out.setdefault(kind, []).append(o.id)
    return out


def heads(item, out):
    for k in range(item.childCount()):
        out.append(item.child(k).text(0))
        heads(item.child(k), out)
    return out


run("gerar_eletricidade", 1500)
auto.choose("native:gerar_telecom")
pump(200)
check("o painel mostra as escolhas", {"density", "tv", "wifi", "intercom", "ducts"} == set(auto._editors), sorted(auto._editors))
shot("1_painel")
undo = len(doc._undo)
auto.run_button.click()
pump(1200)
text, had = auto.result.toPlainText(), kinds()
check("põe os pontos e o bastidor", len(had.get(mt.CABINET, ())) == 1 and len(had.get("wifi_point", ())) == 2 and had.get("intercom"), had)
check("num só passo de desfazer", len(doc._undo) == undo + 1, len(doc._undo) - undo)
check("diz que não calculou a cobertura", t("mep.tc.coverage") in text and t("mep.tc.concept") in text, text)
check("diz os ambientes sem uso conhecido", "uso que o programa não reconhece" in text, text)
shot("2_feito")
undo = len(doc._undo)
text = run("gerar_telecom")
check("outra vez: nada muda", t("mep.data.tc_same").strip(": ") in text and len(doc._undo) == undo, text[:300])
text = run("estado_telecom")
check("o estado diz o que falta verificar", "Bastidor" in text and "Falta verificar" in text, text[:400])
shot("3_estado")

# ---- one locked, one deleted
wifi, other = had["wifi_point"]
choose(wifi)
text = run("trancar_pontos")
check("trancar serve também para estes", "1" in text and t("mep.data.tc_same") not in text, text[:300])
choose(other)
shot("4_escolhido")
win.act_delete.trigger() if hasattr(win, "act_delete") else QtTest.QTest.keyClick(vp, QtCore.Qt.Key.Key_Delete)
pump(500)
check("apagar um ponto Wi-Fi", doc.get(other) is None)
text = run("gerar_telecom")
check("o apagado não volta, o trancado fica", kinds()["wifi_point"] == [wifi], (kinds().get("wifi_point"), text[:400]))

# ---- the Centro MEP
panel = auto.show_mep_center()
pump(800)
said = heads(panel.tree.invisibleRootItem(), [])
check("o Centro MEP tem as telecomunicações", any("elecomunica" in s for s in said) and any("Bastidor" in s for s in said), said[:60])
panel.tree.expandAll()
shot("5_centro_mep")
panel.close()

# ---- the plan and the sheet
low = next(s[0] for s in sorted(doc.storeys(), key=lambda s: s[2]))
win.open_view("plan", low)
pump(700)
vp.zoom_extents([g for v in kinds().values() for g in v])
shot("6_planta")
sheets = len(doc.sheets)
auto.choose("native:folhas_redes")
pump(200)
field("Redes", "Telecomunicações")
auto.run_button.click()
pump(1500)
check("a planta numa folha", len(doc.sheets) > sheets, auto.result.toPlainText()[:400])
win.open_sheet(len(doc.sheets) - 1) if hasattr(win, "open_sheet") else None
pump(800)
shot("7_folha")

# ---- the ducts
win.open_view("3d", None)
pump(500)
auto.choose("native:gerar_telecom")
pump(200)
field("Desenhar os tubos", True)
auto.run_button.click()
pump(1500)
free, _held, stay = mt.ducts(doc)
check("desenha os tubos", len(free) >= 6 and not stay, (len(free), auto.result.toPlainText()[:300]))
vp.zoom_extents(free or [wifi])
shot("8_tubos")
text = run("tirar_outras")
check("tirar: só o trancado fica", kinds() == {"wifi_point": [wifi]} and not mt.ducts(doc)[0], (kinds(), text[:300]))
shot("9_tirado")
for _k in range(len(doc._undo)):
    win.act_undo.trigger()
pump(600)
check("desfazer tudo tira-os", not kinds())
print("{} de {}".format(sum(results), len(results)), flush=True)
sys.stdout.flush()
os._exit(0 if all(results) else 1)
