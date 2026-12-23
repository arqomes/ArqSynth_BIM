"""(0.729) The networks' alternatives driven in the real window: compared from the Automation panel on the example house,
the drawings turned, the priorities moved, one kept with the project, one used, undone, the comparison given up half-way —
PASS / FAIL per step and pictures (tests/saida_gui/alternativas_redes). Off screen, with settings and a copy of the house
of its own in a temporary folder (the owner's program, settings and files untouched):

    python tests/gui_mep_options.py        (exits 1 when a step fails)"""

import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = tempfile.mkdtemp(prefix="arqsynth_alternativas_")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["ARQBIM_RECENT_GROUP"] = "recentes_dos_testes"
for _name in ("XDG_CONFIG_HOME", "ARQSYNTH_HOME", "ARQBIM_CACHE_DIR"):
    os.environ[_name] = os.path.join(HOME, _name.lower())
    os.makedirs(os.environ[_name], exist_ok=True)
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "tests", "saida_gui", "alternativas_redes")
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
from arqbim.model import commands, mep  # noqa: E402
from arqbim.model import mep_options as mo  # noqa: E402
from arqbim.model import mep_water as mw  # noqa: E402
from arqbim.ui import mep_options_window as ow  # noqa: E402

QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: QtWidgets.QMessageBox.StandardButton.Discard)
app, win = create_window()
for _font in ("segoeui.ttf", "segoeuib.ttf", "arial.ttf"):
    QtGui.QFontDatabase.addApplicationFont(os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", _font))
win.resize(1536, 860)
win.show()
results = []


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


def run(name, **params):
    result = commands.run(win.doc, name, params)
    if not result.ok:
        raise RuntimeError(result.message)
    return result.data


def pipes():
    return {g for members, _state in mw.made(win.doc) for g in members}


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

# ---- the priority among the generator's choices
auto.choose("native:gerar_aguas_esgotos")
pump(100)
check("«Prioridade» aparece em «Gerar águas e esgotos»", "profile" in auto._editors and "ways" not in auto._editors,
      sorted(auto._editors))
shot("1_prioridade")

# ---- given up half-way: as it was
before, undo = set(doc.objects), len(doc._undo)
real = QtWidgets.QProgressDialog.wasCanceled
seen = []
QtWidgets.QProgressDialog.wasCanceled = lambda self: seen.append(1) or len(seen) > 14
auto.choose("native:comparar_redes")
check("e os lados da água e dos esgotos na comparação", {"what", "water_side", "sewer_side"} == set(auto._editors), sorted(auto._editors))
auto.run_button.click()
pump(200)
QtWidgets.QProgressDialog.wasCanceled = real
check("interromper deixa o projeto como estava", auto.compared is None and set(doc.objects) == before
      and len(doc._undo) == undo and "interrompida" in auto.result.toPlainText(), auto.result.toPlainText()[:80])

# ---- the sides not said: told; said there: taken along
auto.trial_button.click()
check("sem os lados, diz o que falta", "Falta dizer por que lado" in auto.result.toPlainText(), auto.result.toPlainText()[-300:])
for _label_text in ("A água entra pelo", "Os esgotos saem pelo"):
    for _row in range(auto.inputs.rowCount()):
        _item = auto.inputs.itemAt(_row, QtWidgets.QFormLayout.ItemRole.LabelRole)
        if _item is not None and _item.widget().text().startswith(_label_text):
            _box = auto.inputs.itemAt(_row, QtWidgets.QFormLayout.ItemRole.FieldRole).widget()
            _box.setCurrentIndex(_box.findData("down"))

# ---- tried: told, no window
auto.trial_button.click()
check("«Ensaiar» diz tudo no painel, sem janela", auto.compared is None and "Recomendada" in auto.result.toPlainText()
      and set(doc.objects) == before, auto.result.toPlainText()[:120])

# ---- compared
told = []
doc.subscribe(lambda changed, removed: told.append((len(changed), len(removed))))
start = time.time()
auto.run_button.click()
took = time.time() - start
dialog = auto.compared
check("«Executar» abre a janela", dialog is not None and dialog.isVisible(), auto.result.toPlainText()[:200])
print("      {:.0f} s; avisos à vista: {}".format(took, told))
check("a vista não desenha os tubos experimentados", len(told) <= 2, told)
check("o projeto fica como estava", set(doc.objects) == before and len(doc._undo) == undo)
check("o texto também no painel", "Recomendada" in auto.result.toPlainText())
check("uma coluna por alternativa", len(dialog.columns) == len(dialog.found.cards) >= 2, len(dialog.columns))
check("cabe no ecrã", dialog.width() <= 1240 and dialog.height() <= 800, (dialog.width(), dialog.height()))
shot("2_lado_a_lado", dialog)
picture = dialog.columns[0]["picture"]
other = dialog.columns[1]["picture"].grab().toImage()
QtTest.QTest.mousePress(picture, QtCore.Qt.MouseButton.LeftButton, pos=QtCore.QPoint(60, 60))
QtTest.QTest.mouseMove(picture, QtCore.QPoint(130, 90))
QtTest.QTest.mouseRelease(picture, QtCore.Qt.MouseButton.LeftButton, pos=QtCore.QPoint(130, 90))
if dialog.turn.round == ow.VIEW[0]:                 # (off screen a move carries no button: turned as it does)
    dialog.turn.by(0.7, 0.3)
pump(100)
check("rodar um desenho roda todos", dialog.columns[1]["picture"].grab().toImage() != other)
shot("3_rodado", dialog)
dialog.turn.reset()

# ---- the architect's own priorities
check("sem prioridades não há nada escolhido", dialog.listed() is None and not dialog.use_listed.isEnabled())
dialog.sliders["pipe"].setValue(9)
check("mexer numa prioridade escolhe um traçado", dialog.listed() is not None and dialog.use_listed.isEnabled())
asked = dialog.inputs(dialog.listed()["recipe"], "custom", dialog.wants())
check("e leva os pesos", asked["wants"] == [9, 0, 0, 0] and asked["profile"] == "custom", asked)
shot("4_prioridades", dialog)

# ---- kept with the project, and forgotten
one = next(c["one"] for c in dialog.columns if mo.NOW not in c["one"].profiles)
rows = dialog.list.topLevelItemCount()
dialog.keep(one, "Estudo A")
check("guardar põe-na na lista", dialog.list.topLevelItemCount() == rows + 1 and [r["name"] for r in mo.kept(doc)] == ["Estudo A"])
check("guardar não faz tubos", not pipes())
dialog.list.setCurrentItem(dialog.list.topLevelItem(rows))
check("«Esquecer» só com uma guardada", dialog.forget_button.isEnabled())
shot("5_guardada", dialog)
dialog.forget_button.click()
check("esquecer tira-a", not mo.kept(doc) and dialog.list.topLevelItemCount() == rows)

# ---- used
undo = len(doc._undo)
quiet = next((c for c in dialog.columns if "performance" in c["one"].profiles), dialog.columns[-1])
quiet["use"].click()
pump(400)
check("aplicar fecha a janela e faz os tubos", len(pipes()) > 30, len(pipes()))
check("num só passo", len(doc._undo) == undo + 1, len(doc._undo) - undo)
place = mep.settings(doc)
check("a prioridade fica no projeto", place["profile"] == "performance" and place["velocity"] == 1.5, place)
check("e os lados também", (place["water_side"], place["sewer_side"]) == ("down", "down"), place)
check("o painel diz o que fez", "Elevado desempenho" in auto.result.toPlainText(), auto.result.toPlainText()[:300])
made = mo.survey(doc)
want = quiet["one"].made
check("saiu o que a comparação mostrou", abs(made.pipe - want.pipe) < 0.05 and made.joints == want.joints
      and abs(made.thick - want.thick) < 0.05, (made.pipe, want.pipe, made.joints, want.joints, made.thick, want.thick))
win.open_view("3d", None)
shot("6_aplicada")

# ---- compared again: what there is is one of the columns
auto.choose("native:comparar_redes")
auto.run_button.click()
dialog = auto.compared
first = [c for c in dialog.columns if mo.NOW in c["one"].profiles]
check("a que está feita é reconhecida", len(first) == 1 and "performance" in first[0]["one"].profiles
      and not first[0]["use"].isEnabled(), [c["one"].profiles for c in dialog.columns])
check("e continua feita", pipes() and abs(mo.survey(doc).pipe - want.pipe) < 0.05)
shot("7_outra_vez", dialog)
dialog.part.setCurrentIndex(dialog.part.findData("drains"))
only = dialog.inputs(dialog.columns[-1]["one"].recipe, "economy")
check("só os esgotos: nada diz das águas", only["what"] == "drains" and "ways" not in only and not only["profile"], only)
dialog.reject()
win.undo() if hasattr(win, "undo") else doc.undo()
pump(300)
check("desfazer tira tudo de uma vez", not pipes() and not mep.settings(doc)["profile"], len(pipes()))

print("\n{} / {}".format(sum(results), len(results)))
doc.modified = False
win.close()
sys.stdout.flush()
shutil.rmtree(HOME, ignore_errors=True)
os._exit(0 if all(results) else 1)
