"""(0.754) The air conditioning's pipes and ducts driven in the real window: the option in the Automation panel, the refrigerant pipes, the
condensate and the extract's duct drawn with the units, one chosen, one locked, one deleted, the Centro MEP, the plan, the sheet, and
without them — PASS / FAIL per step and a picture per step (tests/saida_gui/climatizacao_linhas). Off screen, with settings and a copy of
the example house of its own in a temporary folder (the owner's program, settings and files untouched):

    python tests/gui_mep_hvac_lines.py        (exits 1 when a step fails)"""

import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = tempfile.mkdtemp(prefix="arqsynth_linhas_")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["ARQBIM_RECENT_GROUP"] = "recentes_dos_testes"
for _name in ("XDG_CONFIG_HOME", "ARQSYNTH_HOME", "ARQBIM_CACHE_DIR"):
    os.environ[_name] = os.path.join(HOME, _name.lower())
    os.makedirs(os.environ[_name], exist_ok=True)
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "tests", "saida_gui", "climatizacao_linhas")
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
from arqbim.model import mep_hvac_lines as ln  # noqa: E402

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


def lines():
    """{(kind, unit): its pieces}."""
    out = {}
    for o in doc.objects.values():
        if getattr(o, "is_bim", False) and o.ifc_class in ln.CLASSES:
            of = ln.owner(doc.ifc, o.id)
            if of is not None:
                out.setdefault(of, []).append(o.id)
    return out


def near(guids, name, view="iso"):
    """A picture from near, with nothing chosen."""
    vp.set_selection([])
    vp.set_view(view)
    vp.zoom_extents(guids)
    pump(500)
    shot(name)


# ---- the rooms, the place
low = sorted(doc.storeys(), key=lambda s: s[2])[0][0]
rooms = sorted((r for r in mh.me.read(doc, None).rooms if r.use == "outro"), key=lambda r: (r.storey, -round(r.polygon.area, 1)))
down = [r.id for r in rooms if r.storey == 0]       # (by their size: their numbers change when the house is written again)
for g, name in ((down[0], "Sala"), (down[1], "Quarto"), (rooms[len(down)].id, "Quarto")):
    choose(g)
    win.props.on_edit("room_name", g, name)
    pump(300)
bim.set_site_location(doc, 38.72, -9.14)
auto.choose("native:configurar_instalacoes")
pump(300)
field("Calor no verão (°C)", 34)
field("Frio no inverno (°C)", 4)
auto.run_button.click()
pump(900)

# ---- the units with their lines
auto.choose("native:gerar_climatizacao")
pump(200)
check("o painel tem a opção de desenhar os tubos, ligada", "lines" in auto._editors and doc is not None, sorted(auto._editors))
undo = len(doc._undo)
auto.run_button.click()
pump(2500)
text = auto.result.toPlainText()
print(text[:3000])
made = lines()
pairs, drains = [k for k in made if k[0] == "pair"], [k for k in made if k[0] == "drain"]
check("tubos de cobre em cada par", len(pairs) == len(units(mh.INDOOR)) >= 2, (sorted(made), text[:300]))
check("e condensados", len(drains) >= 2, sorted(made))
check("num só passo de desfazer", len(doc._undo) == undo + 1, len(doc._undo) - undo)
check("diz os metros, o que atravessam e que nada foi furado", "Tubos de cobre de {} unidade(s)".format(len(pairs)) in text and "Nenhum furo foi feito no modelo" in text, text[:900])
check("e o que falta verificar", t("mep.hv.pending.lines") in text and t("mep.hv.pending.holes") in text, text)
graph = mep.graph(doc)
mine = {g for these in made.values() for g in these}
check("tudo ligado de ponta a ponta", all(len(n.equipment) == 2 and not n.free for n in graph.networks if (n.system or "").startswith("refrigerant")
                                          and set(n.members) & mine))
crossed = [c for c in mep.crossings(doc)[0] if {c.a, c.b} & mine and c.level != "note"]     # (a slab gone through is a note, for the engineer)
check("nada se atravessa", not crossed, crossed[:3])
win.open_view("3d", None)
pump(700)
for k, (kind, unit) in enumerate(sorted(pairs)):
    near(made[kind, unit] + made.get(("drain", unit), []) + [unit, mh.mate_of(doc.ifc, unit)], "1_par_{}".format(k + 1))
near([mh.mate_of(doc.ifc, sorted(pairs)[0][1])], "2_chegada_a_unidade_exterior")
undo = len(doc._undo)
text = run("gerar_climatizacao", 1500)
check("outra vez: nada muda", t("mep.data.hv_same").strip(": ") in text and len(doc._undo) == undo and set(lines()) == set(made), text[:300])

# ---- one chosen, one locked, one deleted
pipe = next(g for g in made[sorted(pairs)[0]] if doc.get(g).ifc_class == "IfcPipeSegment")
choose(pipe)
shot("3_tubo_escolhido")
check("o tubo escolhido diz o que é nas Propriedades", t("system." + doc.ifc.system_of(pipe)) in [
    b.currentText() for b in win.props.findChildren(QtWidgets.QComboBox)] and doc.ifc.system_of(pipe) in ("refrigerant_liquid", "refrigerant_gas"))
run("trancar_redes", 900)
gone = sorted(pairs)[1]
vp.set_selection(made[gone])
pump(400)
win.act_delete.trigger()
pump(600)
check("apagar os tubos de uma unidade", not [g for g in made[gone] if doc.get(g) is not None])
text = run("gerar_climatizacao", 1500)
now = lines()
check("os apagados não voltam, os outros ficam como estavam", set(now) == set(made) - {gone} and all(sorted(now[k]) == sorted(made[k]) for k in now), sorted(now))

# ---- the Centro MEP
panel = auto.show_mep_center()
pump(1000)
said = heads(panel.tree.invisibleRootItem(), [])
check("o Centro MEP diz os metros de tubo", any("de tubos de cobre desenhados" in s for s in said) and any(s.startswith("Condensados:") for s in said), said[:80])
panel.tree.expandAll()
shot("4_centro_mep")
panel.close()

# ---- the plan
win.open_view("plan", low)
pump(700)
shot("5_planta")
sheets = len(doc.sheets)
auto.choose("native:folhas_redes")
pump(200)
field("Redes", "Climatização")
auto.run_button.click()
pump(1800)
check("as plantas em folhas", len(doc.sheets) > sheets, auto.result.toPlainText()[:400])
win.open_sheet(len(doc.sheets) - 1)
pump(900)
shot("6_folha")

# ---- away, and without them
for _k in range(len(doc._undo)):
    win.act_undo.trigger()
pump(800)
check("desfazer tudo tira-os", not lines() and not units())
print("{} de {}".format(sum(results), len(results)), flush=True)
sys.stdout.flush()
os._exit(0 if all(results) else 1)
