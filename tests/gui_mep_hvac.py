"""(0.734) The air conditioning driven in the real window: the heat loads asked for with nothing said (and what is missing told), the
rooms named in the Properties, the place's temperatures written in the Automation panel, the units generated, run again, one locked and one
deleted, their state, the Centro MEP, the plans on a sheet, taken away — PASS / FAIL per step and a picture per step
(tests/saida_gui/climatizacao). Off screen, with settings and a copy of the example house of its own in a temporary folder (the owner's
program, settings and files untouched):

    python tests/gui_mep_hvac.py        (exits 1 when a step fails)"""

import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = tempfile.mkdtemp(prefix="arqsynth_clima_")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["ARQBIM_RECENT_GROUP"] = "recentes_dos_testes"
for _name in ("XDG_CONFIG_HOME", "ARQSYNTH_HOME", "ARQBIM_CACHE_DIR"):
    os.environ[_name] = os.path.join(HOME, _name.lower())
    os.makedirs(os.environ[_name], exist_ok=True)
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "tests", "saida_gui", "climatizacao")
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
from arqbim.model import mep_hvac as mh  # noqa: E402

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


def units(kind=None):
    """The automation's (the house has a pair of the architect's own)."""
    return [o.id for o, _e, k in mh.mm.elements(doc, mh.SYSTEM) if (kind is None or k == kind) and mh.mm.stamp_of(doc.ifc, o.id, mh.SYSTEM) is not None]


def heads(item, out):
    for k in range(item.childCount()):
        out.append(item.child(k).text(0))
        heads(item.child(k), out)
    return out


# ---- with nothing said
text = run("cargas_termicas", 1500)
check("sem quartos nem salas com nome, di-lo", t("mep.data.hv_no_rooms").strip(": ") in text and "uso que o programa não reconhece" in text, text[:400])

# ---- the rooms named, as in the Properties
low, high = (s[0] for s in sorted(doc.storeys(), key=lambda s: s[2])[:2])
rooms = sorted((r for r in mh.me.read(doc, None).rooms if r.use == "outro"), key=lambda r: (r.storey, -round(r.polygon.area, 1)))
down = [r.id for r in rooms if r.storey == 0]       # (by their size: their numbers change when the house is written again)
for g, name in ((down[0], "Sala"), (down[1], "Quarto"), (rooms[len(down)].id, "Quarto")):
    choose(g)
    win.props.on_edit("room_name", g, name)
    pump(300)
uses = sorted(r.use for r in mh.me.read(doc, None).rooms)
check("o nome dado nas Propriedades diz o uso", uses.count("quarto") == 2 and "estar" in uses, uses)
text = run("cargas_termicas", 1500)
check("sem dados do local não inventa", t("mep.data.hv_no_loads", n=3).strip(": ") in text and t("mep.hv.miss.summer") in text, text[:500])
shot("1_sem_dados")

# ---- the place
bim.set_site_location(doc, 38.72, -9.14)
auto.choose("native:configurar_instalacoes")
pump(300)
field("Calor no verão (°C)", 34)
field("Humidade no verão (%)", 45)
field("Frio no inverno (°C)", 4)
shot("2_dados_do_local")
auto.run_button.click()
pump(900)
found = mep.settings(doc)
check("guarda as temperaturas no projeto", (found["summer_out"], found["humidity_out"], found["winter_out"]) == (34.0, 45.0, 4.0), found)
text = run("cargas_termicas", 1500)
check("calcula as cargas com o que são", "W/m²" in text and t("mep.hv.method") in text and t("mep.hv.limits") in text, text[:600])
print(text[:1500])
shot("3_cargas")

# ---- the units
run("gerar_eletricidade", 1500)
auto.choose("native:gerar_climatizacao")
pump(200)
check("o painel mostra as escolhas", {"rooms", "where", "extract", "lines"} == set(auto._editors), sorted(auto._editors))
undo = len(doc._undo)
auto.run_button.click()
pump(2000)
text = auto.result.toPlainText()
print(text[:1800])
check("unidades nos quartos, com a exterior; a sala fica com a do arquiteto", len(units(mh.INDOOR)) == len(units(mh.OUTDOOR)) == 3
      and "2 × " in text and "4 Sala (Térreo):" not in text, (units(), text[:500]))
check("num só passo de desfazer", len(doc._undo) == undo + 1, len(doc._undo) - undo)
check("não se apresenta como verificada", t("mep.hv.concept") in text and t("mep.hv.pending.product") in text, text)
check("com o seu circuito", all(doc.ifc.circuit_of(g) for g in units(mh.INDOOR)))
win.open_view("3d", None)
pump(700)
vp.zoom_extents(units())
shot("4_em_3d")
undo = len(doc._undo)
text = run("gerar_climatizacao")
check("outra vez: nada muda", t("mep.data.hv_same").strip(": ") in text and len(doc._undo) == undo, text[:300])
text = run("estado_climatizacao")
check("o estado diz cada unidade e o que falta", "Unidade interior 2" in text and "Equipamento 1" in text and "Falta verificar" in text, text[:400])

# ---- one locked, one deleted
inside = units(mh.INDOOR)
choose(inside[0])
shot("5_escolhida")
text = run("trancar_pontos")
check("trancar serve também para estas", "1" in text, text[:300])
gone = mh.mate_of(doc.ifc, inside[1])
choose(gone)
win.act_delete.trigger() if hasattr(win, "act_delete") else QtTest.QTest.keyClick(vp, QtCore.Qt.Key.Key_Delete)
pump(500)
check("apagar uma unidade exterior", doc.get(gone) is None)
run("gerar_climatizacao", 1500)
check("a apagada não volta, a trancada fica", len(units(mh.OUTDOOR)) == 2 and inside[0] in units(mh.INDOOR), units())

# ---- the Centro MEP
panel = auto.show_mep_center()
pump(1000)
said = heads(panel.tree.invisibleRootItem(), [])
check("o Centro MEP tem a climatização", any(s.startswith("Climatização e extração") for s in said) and any("Unidade interior" in s for s in said), said[:60])
check("e diz a que ficou sem par", t("mep.ce.air.alone") in said, said[:80])
panel.tree.expandAll()
shot("6_centro_mep")
panel.close()

# ---- the plans
win.open_view("plan", low)
pump(700)
shot("7_planta")
sheets = len(doc.sheets)
auto.choose("native:folhas_redes")
pump(200)
field("Redes", "Climatização")
auto.run_button.click()
pump(1800)
check("as plantas em folhas", len(doc.sheets) > sheets, auto.result.toPlainText()[:400])
win.open_sheet(len(doc.sheets) - 1) if hasattr(win, "open_sheet") else None
pump(900)
shot("8_folha")

# ---- away
auto.choose("native:tirar_outras")
pump(200)
field("O que tirar", "Climatização e extração")
auto.run_button.click()
pump(1200)
check("tirar: só a trancada fica", units() == [inside[0]] or set(units()) == {inside[0], mh.mate_of(doc.ifc, inside[0])}, (units(), auto.result.toPlainText()[:300]))
shot("9_tirada")
for _k in range(len(doc._undo)):
    win.act_undo.trigger()
pump(800)
check("desfazer tudo tira-as", not units())
print("{} de {}".format(sum(results), len(results)), flush=True)
sys.stdout.flush()
os._exit(0 if all(results) else 1)