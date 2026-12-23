"""(0.736) The gas driven in the real window: a gas hob and a gas water heater put with their own tool in the plan, the pipes asked for with
nothing said (and what is missing told), how the gas gets here, its kind, its pressure and the powers written in the Automation panel, all
of it made, run again, the bottles locked, the hob moved and the notice that asks for the update, the state, the Centro MEP, the drawings on
a sheet, taken away — PASS / FAIL per step and a picture per step (tests/saida_gui/gas). Off screen, with settings and a copy of the example
house of its own in a temporary folder (the owner's program, settings and files untouched):

    python tests/gui_mep_gas.py        (exits 1 when a step fails)"""

import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = tempfile.mkdtemp(prefix="arqsynth_gas_")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["ARQBIM_RECENT_GROUP"] = "recentes_dos_testes"
for _name in ("XDG_CONFIG_HOME", "ARQSYNTH_HOME", "ARQBIM_CACHE_DIR"):
    os.environ[_name] = os.path.join(HOME, _name.lower())
    os.makedirs(os.environ[_name], exist_ok=True)
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "tests", "saida_gui", "gas")
os.makedirs(OUT, exist_ok=True)

import numpy as np  # noqa: E402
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
from arqbim.model import bim, mep  # noqa: E402
from arqbim.model import mep_gas as mg  # noqa: E402
from arqbim.tools.base import LEFT  # noqa: E402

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
    return [o.id for o, _e, k in mg.mm.elements(doc, mg.SYSTEM) if kind is None or k == kind]


def pipes():
    nodes = mep.graph(doc).nodes
    return [g for net, _s in mg.networks(doc) for g in net.members if nodes[g].kind == "segment"]


def heads(item, out):
    for k in range(item.childCount()):
        out.append(item.child(k).text(0))
        heads(item.child(k), out)
    return out


# ---- the appliances, with their tool
ground = min(doc.storeys(), key=lambda s: s[2])[0]
win.set_module("project") if hasattr(win, "set_module") else None
win.open_view("plan", ground)
pump(900)
vp.zoom_extents([o.id for o in doc.objects.values() if o.ifc_class == "IfcSanitaryTerminal"])
pump(500)
for kind, at in (("gas_hob", (7.7, 0.06, 0.0)), ("gas_water_heater", (11.94, 3.6, 0.0))):      # (on the wall itself)
    win.set_tool("appliance")
    pump(150)
    choice = next(o for o in win.tool.options() if o.key == "kind")
    check("a ferramenta tem «{}»".format(t("appliance." + kind)), kind in [c[0] for c in choice.choices])
    win.tool.set_option("kind", kind)
    x, y = vp.project(np.array(at))[:2]
    win.tool.pointer_down(x, y, LEFT, frozenset())
    pump(400)
win.set_tool("select")
found = [(s.a.kind, s.a.room.use if s.a.room is not None else None) for s in mg.report(doc).appliances]
check("a placa e o esquentador ficam na cozinha", sorted(found) == [("gas_hob", "cozinha"), ("gas_water_heater", "cozinha")], found)
shot("0_aparelhos")
win.set_module("automation")
pump(300)

# ---- with nothing said
text = run("gerar_gas", 1500)
check("sem dados não faz nada, e diz o que falta", not pieces() and not pipes() and t("mep.gs.miss.gas") in text, text[:600])
shot("1_sem_dados")

# ---- all of it
auto.choose("native:gerar_gas")
pump(200)
check("o painel mostra as escolhas", {"gas", "gas_kind", "gas_pressure", "gas_side", "hob", "heater"} == set(auto._editors), sorted(auto._editors))
field("Como chega o gás", "Garrafas")
field("Tipo de gás", "Butano")
field("Pressão do gás (mbar)", 28)
field("Potência da placa a gás (kW)", 7)
field("Potência do esquentador (kW)", 25)
shot("2_antes")
undo = len(doc._undo)
auto.run_button.click()
pump(3500)
text = auto.result.toPlainText()
print(text[:2600])
r = mg.report(doc)
check("chega aos dois aparelhos, com torneira", len(r.appliances) == 2 and all(s.fed and s.cock for s in r.appliances), [(s.a.name, s.fed, s.cock) for s in r.appliances])
check("umas garrafas no exterior e duas torneiras", [len(pieces(k)) for k in ("gas_bottles", "gas_cock", "gas_meter")] == [1, 2, 0], pieces())
check("os diâmetros calculados e dentro do limite", all(s.lost is not None and s.lost <= 1.5 for s in r.appliances) and "Ø" in text, [s.lost for s in r.appliances])
check("nada por resolver", not r.faults, r.faults)
check("não se apresenta como projeto aprovado", t("mep.gs.concept") in text and t("mep.gs.pending.test") in text and t("mep.gs.pending.air") in text, text)
check("guarda os dados do local", [mep.settings(doc)[k] for k in ("gas", "gas_kind", "gas_pressure")] == ["bottles", "butane", 28.0])
steps = len(doc._undo) - undo
check("num só passo de desfazer", steps == 1, steps)
win.open_view("3d", None)
pump(700)
vp.zoom_extents(pieces() + pipes())
shot("3_em_3d")
undo = len(doc._undo)
text = run("gerar_gas", 1500)
check("outra vez: nada muda", len(doc._undo) == undo, text[:300])
text = run("estado_gas", 1200)
check("o estado diz quanto perde cada aparelho e o que falta", "perde" in text and "Falta verificar" in text and "0 problema" in text, text[:600])

# ---- locked, and the hob moved
bottles = pieces("gas_bottles")[0]
choose(bottles)
shot("4_escolhido")
text = run("trancar_pontos")
check("trancar serve também para as garrafas", "1" in text, text[:300])
hob = next(s.a.guid for s in mg.report(doc).appliances if s.a.kind == "gas_hob")
move = np.eye(4)
move[0, 3] = 0.6
bim.transform_objects(doc, [hob], move, "Mover")
pump(700)
check("o estado dá pela placa que se moveu", any(f[0] in ("loose", "unfed") for f in mg.report(doc).faults) or mg.report(doc).any, mg.report(doc).faults)
run("atualizar_instalacoes", 2500)
r = mg.report(doc)
check("atualizar leva o tubo até ela", all(s.fed and s.cock for s in r.appliances) and not r.faults, (auto.result.toPlainText()[:500], r.faults))
check("as garrafas trancadas não mudaram", pieces("gas_bottles") == [bottles])

# ---- the Centro MEP
panel = auto.show_mep_center()
pump(1000)
said = heads(panel.tree.invisibleRootItem(), [])
check("o Centro MEP tem o gás", any(s.startswith("Gás") for s in said), said[:60])
check("e cada aparelho com o que perde", any("mbar" in s for s in said) or any("Placa a gás" in s for s in said), said[:80])
panel.tree.expandAll()
shot("5_centro_mep")
panel.close()

# ---- the drawings
sheets = len(doc.sheets)
auto.choose("native:folhas_redes")
pump(200)
field("Redes", "Gás")
auto.run_button.click()
pump(2000)
check("a planta, o esquema e a isometria em folhas", len(doc.sheets) > sheets, auto.result.toPlainText()[:400])
win.open_sheet(len(doc.sheets) - 1) if hasattr(win, "open_sheet") else None
pump(1200)
shot("6_folha")

# ---- away
auto.choose("native:tirar_outras")
pump(200)
field("O que tirar", "Gás")
auto.run_button.click()
pump(1500)
check("tirar: só as garrafas trancadas ficam", pieces() == [bottles] and not pipes(), (pieces(), len(pipes()), auto.result.toPlainText()[:300]))
for _k in range(len(doc._undo)):
    win.act_undo.trigger()
pump(800)
check("desfazer tudo tira-as", not pieces() and not pipes())
print("{} de {}".format(sum(results), len(results)), flush=True)
sys.stdout.flush()
os._exit(0 if all(results) else 1)
