"""(0.753) The networks' technical elevations, cuts and details driven in the real window: asked for in the Automation panel, opened with a
double-click in the navigator, a fixture moved and its elevation after it, a slab taken away and its cut saying so, the cuts' places on the
plans, a PDF — PASS / FAIL per step and a picture per step (tests/saida_gui/cortes_redes). Off screen, with settings and a copy of the
example house of its own in a temporary folder (the owner's program, settings and files untouched):

    python tests/gui_mep_cuts.py        (exits 1 when a step fails)"""
import os
import shutil
import sys
import tempfile
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = tempfile.mkdtemp(prefix="arqsynth_cortes_")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["ARQBIM_RECENT_GROUP"] = "recentes_dos_testes"
for _name in ("XDG_CONFIG_HOME", "ARQSYNTH_HOME", "ARQBIM_CACHE_DIR"):
    os.environ[_name] = os.path.join(HOME, _name.lower())
    os.makedirs(os.environ[_name], exist_ok=True)
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "tests", "saida_gui", "cortes_redes")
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
from arqbim.ui import project_tree  # noqa: E402
from arqbim.model import commands  # noqa: E402
from arqbim.model import mep_drawings as md  # noqa: E402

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
        elif isinstance(box, QtWidgets.QCheckBox):
            box.setChecked(value)
        elif isinstance(box, QtWidgets.QLineEdit):
            box.setText(value)
            box.editingFinished.emit()
        else:
            box.setValue(value)
        return
    raise KeyError(name)


def play(slug, **values):
    """An automation of the library chosen, its form filled in as a hand does, run: what the panel says."""
    auto.choose("native:" + slug)
    pump(200)
    for name, value in values.items():
        field(name.replace("_", " "), value)
    auto.run_button.click()
    pump(900)
    return auto.result.toPlainText()


def sheet_picture():
    """The sheet that is in front, as it is on screen."""
    pump(700)
    return win.sheet_window.grab().toImage().convertToFormat(QtGui.QImage.Format.Format_RGB32)


def branch(*key):
    """An item of the navigator by its key."""
    tree = win.tree_panel.tree
    todo = [tree.topLevelItem(k) for k in range(tree.topLevelItemCount())]
    while todo:
        item = todo.pop(0)
        if item.data(0, project_tree.KEY) == key:
            return item
        todo += [item.child(k) for k in range(item.childCount())]
    return None


copy = os.path.join(HOME, "casa.ifc")
shutil.copy(os.path.join(ROOT, "exemplos", "Casa de teste completa.ifc"), copy)
win.open_path(copy)
for _k in range(600):
    pump(100)
    if not win.doc.loading and len(win.doc.objects) > 50:
        break
doc = win.doc
for name, params in (("doc.mep.configure", {"water": "continuous", "water_side": "down", "sewer": "public", "sewer_side": "down", "power": "single"}),
                     ("doc.mep.water.generate", {"what": "all"}), ("doc.mep.sewer.chambers", {"own": True}), ("doc.mep.size", {"what": "all"})):
    made = commands.run(doc, name, params)
    assert made.ok, made.message
pump(800)
win.set_module("automation")
pump(300)
auto = win.automation_panel

from arqbim.model import bim, drawings  # noqa: E402
from arqbim.model import mep_cuts as mc  # noqa: E402

FORM = "folhas_redes"


def of(kind, ref=None):
    """The project's detail views of a kind of drawing."""
    return [d for d in doc.details if d.parent[0] == kind and (ref is None or d.parent[1] == ref)]


def open_it(view):
    """Its sheet in front, by a double-click on it in the navigator."""
    win.set_module("project")
    pump(300)
    win.tree_panel._double_clicked(branch("view", "detail", view.uid), 0)
    pump(900)
    home = next(s for s in doc.sheets if any(v.ref == view.uid for v in s.views))
    return win.sheet_shown() and win.views.current() == ("sheet", home.uid)


# ---- asked for one kind at a time
auto.choose("native:" + FORM)
pump(200)
box = next(auto.inputs.itemAt(row, QtWidgets.QFormLayout.ItemRole.FieldRole).widget() for row in range(auto.inputs.rowCount())
           if auto.inputs.itemAt(row, QtWidgets.QFormLayout.ItemRole.LabelRole) is not None
           and auto.inputs.itemAt(row, QtWidgets.QFormLayout.ItemRole.LabelRole).widget().text().rstrip(":") == "Desenhos")
names = [box.itemText(k) for k in range(box.count())]
check("o painel deixa escolher os três desenhos novos", sum(1 for x in names if x.startswith(("Só alçados", "Só cortes", "Só pormenores"))) == 3, names)
shot("1_painel")
undo = len(doc._undo)
text = play(FORM, Desenhos="Só alçados das paredes com louças")
rooms = {d.parent[1].partition("|")[0] for d in of(md.WALL)}
check("alçados: uma folha ou mais por compartimento com louças", len(rooms) >= 2 and len(doc.sheets) >= len(rooms) and len(doc._undo) == undo + 1, (rooms, text[:300]))
check("diz a escala de cada folha", "1:25" in text or "1:50" in text, text[:400])
shot("2_alcados_feitos")
text = play(FORM, Desenhos="Só cortes pelos tubos verticais")
check("cortes: um desenho por corte", len(of(md.CUT)) == len(mc.found(doc).cuts) > 0, text[:300])
text = play(FORM, Desenhos="Só pormenores de ligação")
check("pormenores: um por tipo de louça e a caixa", {"wc", "basin", "chamber"} <= {d.parent[1] for d in of(md.DETAIL)}, text[:300])
n = len(doc.sheets)
text = play(FORM, Desenhos="Só pormenores de ligação")
check("outra vez: nada muda", len(doc.sheets) == n and "Nada mudou" in text, text[:300])

# ---- looked at
f = mc.found(doc)
room, letter = next((r, k) for r, walls in f.walls.items() for k, (_s, stands) in walls.items() if any(s.kind == "basin" for s in stands))
wall = of(md.WALL, room + "|" + letter)[0]
check("o duplo clique abre a folha do alçado", open_it(wall), win.views.current())
before = sheet_picture()
shot("3_alcado")
check("a folha não está vazia", before.pixelColor(before.width() // 2, before.height() // 2).isValid() and len(drawings.of_view(doc, "detail", wall.uid, "x").dims) > 1)

# ---- a fixture moved: the sheet in front follows
basin = next(s for s in f.walls[room][letter][1] if s.kind == "basin")
was = [q[4] for q in drawings.of_view(doc, "detail", wall.uid, "x").dims]
m = np.eye(4)
m[:3, 3] = np.array((*basin.way, 0.0)) * 0.10
bim.transform_objects(doc, [basin.id], m, "Mover")
pump(900)
now = [q[4] for q in drawings.of_view(doc, "detail", wall.uid, "x").dims]
button = win.sheet_window.act_refresh
check("a folha aberta diz que o modelo mudou", "o modelo mudou" in button.text(), button.text())
button.trigger()
after = sheet_picture()
shot("4_lavatorio_mudado")
check("o lavatório mudou 10 cm: as cotas do alçado também", now != was, (was, now))
check("um clique em Atualizar desenhos mostra-o", after != before and "o modelo mudou" not in button.text(), button.text())
win.act_undo.trigger()
pump(600)
check("desfazer: as cotas de antes", [q[4] for q in drawings.of_view(doc, "detail", wall.uid, "x").dims] == was)

# ---- the cut
cut = of(md.CUT)[0]
check("o duplo clique abre a folha do corte", open_it(cut), win.views.current())
shot("5_corte")
rows = [x.text for x in drawings.of_view(doc, "detail", cut.uid, "x").net.legend]
check("diz as alturas em que atravessa a laje", any(x.startswith("Laje") and " de " in x and " a " in x for x in rows), rows)
detail = next(d for d in of(md.DETAIL) if d.parent[1] == "wc")
check("o duplo clique abre a folha do pormenor", open_it(detail), win.views.current())
shot("6_pormenores")

# ---- the cuts' places on the plans
win.set_module("automation")
pump(300)
text = play(FORM, Desenhos="Só plantas", Redes="Esgotos e pluviais")
storey = next(d.parent[1] for d in of(md.PLAN) if d.parent[1].startswith("drains|"))
plan = of(md.PLAN, storey)[0]
check("a planta dos esgotos abre", open_it(plan), win.views.current())
shot("7_planta_com_cortes")
eyes = [x.text for d in of(md.PLAN) for x in drawings.of_view(doc, "detail", d.uid, "x").net.marks if x.kind == "eye"]
check("as plantas mostram por onde passam os cortes", any(x.startswith("T") for x in eyes), eyes)

# ---- the files
path = os.path.join(OUT, "cortes.pdf")
QtWidgets.QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (path, ""))
win.export_sheets(list(doc.sheets))
pump(500)
check("todas num PDF", os.path.getsize(path) > 100000, os.path.getsize(path))

# ---- what they were made of taken away
win.set_module("project")
bim.remove_rooms(doc, [room])
pump(900)
check("sem o ambiente: a folha aberta não rebenta", win.sheet_window is not None)
win.set_module("automation")
pump(300)
text = play(FORM, Redes="Todas as que há", Desenhos="Só alçados das paredes com louças")
check("o alçado dele sai das folhas", not of(md.WALL, room + "|" + letter) and "retirados das folhas" in text, text[:400])
check("as louças sem alçado são ditas", "sem alçado" in text, text[:600])
shot("8_sem_o_ambiente")
for _k in range(len(doc._undo)):
    win.act_undo.trigger()
pump(600)
check("desfazer tudo tira-as", not doc.sheets and not doc.details, (len(doc.sheets), len(doc.details)))
print("{} de {}".format(sum(results), len(results)), flush=True)
sys.stdout.flush()
os._exit(0 if all(results) else 1)
