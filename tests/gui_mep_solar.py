"""(0.735) The solar energy driven in the real window: asked for with nothing said (and what is missing told), the place's sun and the year's
electricity written in the Automation panel, the panels generated, run again, one locked and one deleted, their state, the Centro MEP, the
roof's plan on a sheet, taken away — PASS / FAIL per step and a picture per step (tests/saida_gui/energia_solar). Off screen, with settings
and a copy of the example house of its own in a temporary folder (the owner's program, settings and files untouched):

    python tests/gui_mep_solar.py        (exits 1 when a step fails)"""

import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = tempfile.mkdtemp(prefix="arqsynth_solar_")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["ARQBIM_RECENT_GROUP"] = "recentes_dos_testes"
for _name in ("XDG_CONFIG_HOME", "ARQSYNTH_HOME", "ARQBIM_CACHE_DIR"):
    os.environ[_name] = os.path.join(HOME, _name.lower())
    os.makedirs(os.environ[_name], exist_ok=True)
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "tests", "saida_gui", "energia_solar")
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
from arqbim.model import bim, mep  # noqa: E402
from arqbim.model import mep_solar as ms  # noqa: E402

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


def panels(kind="pv_panel"):
    return [o.id for o, _e, k in ms.mm.elements(doc, ms.SYSTEM) if kind is None or k == kind]


def heads(item, out):
    for k in range(item.childCount()):
        out.append(item.child(k).text(0))
        heads(item.child(k), out)
    return out


# ---- with nothing said
text = run("gerar_solar", 1500)
check("sem dados não põe nenhum, e diz o que falta", not panels(None) and all(t("mep.sl.miss." + c) in text for c in ("latitude", "sun", "use", "power")), text[:600])
shot("1_sem_dados")

# ---- the place
bim.set_site_location(doc, 38.72, -9.14)
auto.choose("native:configurar_instalacoes")
pump(300)
field("Eletricidade por ano (kWh)", 4000)
field("Sol por ano (kWh/m²)", 1750)
field("A rede aceita a energia a mais", "Sim")
shot("2_dados_do_local")
auto.run_button.click()
pump(900)
found = mep.settings(doc)
check("guarda-os no projeto", (found["power_year"], found["sun_year"], found["grid"]) == (4000.0, 1750.0, "yes"), found)

# ---- the panels
auto.choose("native:gerar_solar")
pump(200)
check("o painel mostra as escolhas", {"what", "power", "panels", "cover", "width", "length", "collectors", "battery"} == set(auto._editors), sorted(auto._editors))
field("Potência de cada painel (W)", 440)
field("Bateria (kWh)", 5)
shot("3_antes")
undo = len(doc._undo)
auto.run_button.click()
pump(2500)
text = auto.result.toPlainText()
print(text[:2600])
r = ms.report(doc)
check("os painéis que o consumo pede", len(panels()) == 7 and 3800 <= r.energy("pv_panel") <= 4700, (len(panels()), r.energy("pv_panel")))
check("o inversor e a bateria", (len(panels("inverter")), len(panels("solar_battery"))) == (1, 1))
check("num só passo de desfazer", len(doc._undo) == undo + 1, len(doc._undo) - undo)
check("não se apresenta como dimensionada", t("mep.sl.concept") in text and t("mep.sl.pending.structure") in text and t("mep.sl.grid.yes") in text, text)
check("nenhum à sombra nem fora de uma cobertura", not r.faults, r.faults)
win.open_view("3d", None)
pump(700)
vp.zoom_extents(panels())
shot("4_em_3d")
undo = len(doc._undo)
text = run("gerar_solar", 1500)
check("outra vez: nada muda", len(doc._undo) == undo, text[:300])
text = run("estado_solar", 1200)
check("o estado diz cada cobertura, o peso e o que falta", "Cobertura 1" in text and "kg" in text and "Falta verificar" in text, text[:600])

# ---- one locked, one deleted
mine = sorted(panels(), key=lambda g: doc.get(g).name)       # (the project's own order changes from one opening to another)
at = {g: tuple(doc.ifc.solar_params(g)["at"]) for g in mine}
mine = [mine[4], *mine[:4], *mine[5:]]                       # (one in the middle of a row)
choose(mine[0])
shot("5_escolhido")
text = run("trancar_pontos")
check("trancar serve também para estes", "1" in text, text[:300])
choose(mine[-1])
win.act_delete.trigger() if hasattr(win, "act_delete") else QtTest.QTest.keyClick(vp, QtCore.Qt.Key.Key_Delete)
pump(500)
check("apagar um painel", doc.get(mine[-1]) is None)
run("gerar_solar", 1800)
now = [tuple(doc.ifc.solar_params(g)["at"]) for g in panels()]
check("o trancado fica, o apagado não volta, e os outros não saem do sítio", mine[0] in panels() and len(now) == 6
      and all(min(sum(abs(a - b) for a, b in zip(p, q)) for q in at.values()) < 0.005 for p in now), (len(now), now, at))

# ---- the Centro MEP
panel = auto.show_mep_center()
pump(1000)
said = heads(panel.tree.invisibleRootItem(), [])
check("o Centro MEP tem a energia solar", any(s.startswith("Energia solar (") for s in said) and any("painéis em Cobertura 1" in s for s in said), said[:60])
check("e diz quanto sol recebe cada um", any("do sol direto do ano" in s for s in said), said[:80])
panel.tree.expandAll()
shot("6_centro_mep")
panel.close()

# ---- the plans
sheets = len(doc.sheets)
auto.choose("native:folhas_redes")
pump(200)
field("Redes", "Energia solar")
auto.run_button.click()
pump(2000)
check("as plantas em folhas", len(doc.sheets) > sheets, auto.result.toPlainText()[:400])
win.open_sheet(len(doc.sheets) - 1) if hasattr(win, "open_sheet") else None
pump(1200)
shot("7_folha")

# ---- away
auto.choose("native:tirar_outras")
pump(200)
field("O que tirar", "Energia solar")
auto.run_button.click()
pump(1200)
check("tirar: só o trancado fica", panels(None) == [mine[0]], (panels(None), auto.result.toPlainText()[:300]))
for _k in range(len(doc._undo)):
    win.act_undo.trigger()
pump(800)
check("desfazer tudo tira-os", not panels(None))
print("{} de {}".format(sum(results), len(results)), flush=True)
sys.stdout.flush()
os._exit(0 if all(results) else 1)
