"""(0.732) «Folhas das redes» driven in the real window: the sheets made in the Automation panel, their group in the navigator and a
double-click on one of their drawings, the sheet looked at, the networks' look changed (all black, another colour, other letters), a
drawing put on another sheet, a PDF of them all, the networks taken away — PASS / FAIL per step and a picture per step
(tests/saida_gui/folhas_redes). Off screen, with settings and a copy of the example house of its own in a temporary folder (the
owner's program, settings and files untouched):

    python tests/gui_mep_sheets.py        (exits 1 when a step fails)"""

import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = tempfile.mkdtemp(prefix="arqsynth_folhas_")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["ARQBIM_RECENT_GROUP"] = "recentes_dos_testes"
for _name in ("XDG_CONFIG_HOME", "ARQSYNTH_HOME", "ARQBIM_CACHE_DIR"):
    os.environ[_name] = os.path.join(HOME, _name.lower())
    os.makedirs(os.environ[_name], exist_ok=True)
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "tests", "saida_gui", "folhas_redes")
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


def coloured(image):
    """How many of a picture's dots are blue: the cold water's."""
    import numpy as np
    dots = np.frombuffer(image.constBits(), dtype=np.uint8).reshape(image.height(), image.bytesPerLine())[:, :image.width() * 4]
    dots = dots.reshape(image.height(), image.width(), 4).astype(int)
    return int(((dots[..., 0] - dots[..., 2]) > 45).sum())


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
                     ("doc.mep.water.generate", {"what": "all"}), ("doc.mep.sewer.chambers", {"own": True}), ("doc.mep.size", {"what": "all"}),
                     ("doc.mep.electric.generate", {})):
    made = commands.run(doc, name, params)
    assert made.ok, made.message
pump(800)
win.set_module("automation")
pump(300)
auto = win.automation_panel

# ---- the sheets
auto.choose("native:folhas_redes")
pump(200)
check("o painel mostra os dados pedidos", {"what", "drawings", "scale", "paper", "vents", "tables", "again"} == set(auto._editors), sorted(auto._editors))
shot("1_painel")
undo = len(doc._undo)
text = play("folhas_redes")
n = len(doc.sheets)
check("faz as folhas", n >= 8 and "{} folhas feitas".format(n) in text, text[:400])
check("num só passo de desfazer", len(doc._undo) == undo + 1, len(doc._undo) - undo)
check("diz o que há em cada folha", all(s.name in text for s in doc.sheets), text[-900:])
shot("2_feito")
text = play("folhas_redes")
check("outra vez: nada muda", len(doc.sheets) == n and "Nada mudou" in text, text[:300])

# ---- the navigator, a sheet
win.set_module("project")
pump(500)
group = branch("views", "networks")
drawn = [d for d in doc.details if d.parent[0] in md.KINDS]
check("grupo próprio no Navegador", group is not None and group.childCount() == len(drawn), group and group.childCount())
check("não ficam nos Pormenores", branch("views", "details") is None)
plan = next(d for d in drawn if d.parent[0] == md.PLAN and d.parent[1].startswith("cold"))
item = branch("view", "detail", plan.uid)
win.tree_panel._double_clicked(item, 0)
pump(900)
home = next(s for s in doc.sheets if any(v.ref == plan.uid for v in s.views))
check("o duplo clique abre a folha dele", win.sheet_shown() and win.views.current() == ("sheet", home.uid), win.views.current())
before = sheet_picture()
shot("3_folha")
check("a água fria desenha-se a azul", coloured(before) > 300, coloured(before))

# ---- how they are drawn
win.set_module("automation")
pump(300)
undo = len(doc._undo)
text = play("aspeto_redes", Tinta="Só a preto", Espessura_das_linhas="Grossas")
after = sheet_picture()
shot("4_so_preto")
check("só a preto: a folha aberta muda logo", coloured(after) < 30 and len(doc._undo) == undo + 1, (coloured(after), text[:300]))
win.act_undo.trigger()
check("desfazer: a folha volta às cores", coloured(sheet_picture()) > 300)
win.act_redo.trigger()
check("refazer: outra vez a preto", coloured(sheet_picture()) < 30)
text = play("aspeto_redes", Repor_o_habitual=True)
check("repor o habitual: volta às cores", coloured(sheet_picture()) > 300, text[:300])
check("diz que o resto do quadro não contou", "não conta" in text, text[:300])
text = play("aspeto_redes", Repor_o_habitual=False, Tinta="A cores", Espessura_das_linhas="Habituais", Rede_a_mudar="Água fria", Cor="Verde", Linha="Tracejada", Letras_das_prumadas="F")
check("outra cor, outra linha", md.styles(doc)["cold"].colour == "#2e7d32" and coloured(sheet_picture()) < 30, md.look(doc))
shot("5_verde")
text = play("aspeto_redes", Rede_a_mudar="Nenhuma")
check("cor sem rede: diz o que falta", "rede" in text.lower() and "mep." not in text, text[:300])

# ---- a drawing on another sheet, the files
win.sheet_action("put", None, "detail", plan.uid)
pump(800)
check("o mesmo desenho noutra folha", len(doc.sheets) == n + 1 and doc.sheets[-1].views[0].ref == plan.uid)
shot("6_outra_folha")
path = os.path.join(OUT, "folhas.pdf")
QtWidgets.QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (path, ""))
win.export_sheets(list(doc.sheets))
pump(500)
check("todas num PDF", os.path.getsize(path) > 100000, os.path.getsize(path))

# ---- the networks taken away
made = commands.run(doc, "doc.mep.water.clear", {"everything": True})
pump(900)
check("sem redes: a folha aberta não rebenta", made.ok and win.sheet_window is not None)
shot("7_sem_redes")
text = play("folhas_redes")
left = {d.parent[1].partition("|")[0] for d in doc.details if d.parent[0] in md.KINDS}
check("as folhas do que já não há saem", left <= {"outlets", "lights", "circuits", "rain", "hvac"} and "retirados das folhas" in text, (left, text[:300]))
shot("8_so_eletricidade")
for _k in range(len(doc._undo)):
    win.act_undo.trigger()
pump(600)
check("desfazer tudo tira-as", not doc.sheets and not doc.details, (len(doc.sheets), len(doc.details)))
print("{} de {}".format(sum(results), len(results)), flush=True)
sys.stdout.flush()
os._exit(0 if all(results) else 1)
