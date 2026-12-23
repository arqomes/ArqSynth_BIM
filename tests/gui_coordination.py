"""(0.740) The «Coordenação» panel driven in the real window: opened from the Automation panel's button on the example house with its
dimensions, finishes, furniture and a sheet made; everything read a module at a time; a change read by itself once nobody is
at the mouse, and not before; one that takes long told as not checked; a line chosen, gone to, solved; the filters; the
sheets that show what changed; another project — PASS / FAIL per step and a picture per step (tests/saida_gui/coordenacao).
Off screen, with settings and a copy of the house of its own in a temporary folder (the owner's program, settings and files
untouched):

    python tests/gui_coordination.py        (exits 1 when a step fails)"""

import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = tempfile.mkdtemp(prefix="arqsynth_coordenacao_")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["ARQBIM_RECENT_GROUP"] = "recentes_dos_testes"
for _name in ("XDG_CONFIG_HOME", "ARQSYNTH_HOME", "ARQBIM_CACHE_DIR"):
    os.environ[_name] = os.path.join(HOME, _name.lower())
    os.makedirs(os.environ[_name], exist_ok=True)
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "tests", "saida_gui", "coordenacao")
os.makedirs(OUT, exist_ok=True)

import numpy as np  # noqa: E402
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
from arqbim.core.coordination import levels as lv  # noqa: E402
from arqbim.i18n import t  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, commands  # noqa: E402
from arqbim.model import coordination_watch as cw  # noqa: E402
from arqbim.model.sheets import Placed  # noqa: E402

QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: QtWidgets.QMessageBox.StandardButton.Discard)
app, win = create_window()
for _font in ("segoeui.ttf", "segoeuib.ttf", "segoeuii.ttf", "arial.ttf"):
    QtGui.QFontDatabase.addApplicationFont(os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", _font))
win.resize(1536, 860)
win.show()
vp, results = win.viewport, []
Left = QtCore.Qt.MouseButton.LeftButton


def pump(ms=200):
    end = time.time() + ms / 1000
    while time.time() < end:
        app.processEvents()
        time.sleep(0.004)


def shot(name):
    pump(300)
    win.grab().save(os.path.join(OUT, name + ".png"))


def check(name, ok, more=""):
    results.append(bool(ok))
    print("{}  {}{}".format("PASS" if ok else "FAIL", name, "" if ok else "  <- {}".format(more)), flush=True)


def run(name, **params):
    result = commands.run(win.doc, name, params)
    if not result.ok:
        raise RuntimeError(result.message)
    return result.data


def wait(ready, seconds=20):
    end = time.time() + seconds
    while time.time() < end and not ready():
        pump(50)
    return ready()


def still():
    """All there was to read by itself is read."""
    return not panel.timer.isActive() and not panel.watch.asked


def quiet():
    return still() and not panel.watch.due


def lines(kind=None):
    """[(the item, what it is)] of the panel's lines."""
    out = []
    for k in range(panel.tree.topLevelItemCount()):
        top = panel.tree.topLevelItem(k)
        for j in range(top.childCount()):
            what = panel._rows.get(top.child(j).data(0, cp.KEY))
            if kind is None or isinstance(what, kind):
                out.append((top.child(j), what))
    return out


def of(module):
    return [(i, r) for i, r in lines(lv.Row) if r.module == module]


def click(item, twice=False):
    """The mouse on a line, as the owner does."""
    panel.tree.scrollToItem(item)
    at = panel.tree.visualItemRect(item).center()
    at.setX(40)
    QtTest.QTest.mouseClick(panel.tree.viewport(), Left, QtCore.Qt.KeyboardModifier.NoModifier, at)
    if twice:
        QtTest.QTest.mouseDClick(panel.tree.viewport(), Left, QtCore.Qt.KeyboardModifier.NoModifier, at)
    pump(200)


copy = os.path.join(HOME, "casa.ifc")
shutil.copy(os.path.join(ROOT, "exemplos", "Casa de teste completa.ifc"), copy)
win.open_path(copy)
for _k in range(600):
    pump(50)
    if not win.doc.loading and len(win.doc.objects) > 50:
        break
doc = win.doc
run("doc.dimensions.exterior")
run("doc.finish.rooms")
index = doc.add_sheet()
doc.rename_sheet(index, "Planta")
doc.sheets[index].views.append(Placed("plan", doc.active_storey))
pump(300)

from arqbim.ui import coordination_panel as cp  # noqa: E402

cw.QUICK = cw.COLD = 60.0       # (how fast this computer is now is not what is looked at here; the slow ones: further on)

# ---- opened as the owner does
win.set_module("automation")
pump(300)
auto = win.automation_panel
auto.choose("native:o_que_esta_desatualizado")
check("o botão aparece com a coordenação", auto.center_button.isVisible() and auto.center_button.text() == t("coord.pn.open"))
size = win.size()
QtTest.QTest.mouseClick(auto.center_button, Left)
panel = win.coordination_panel
pump(60)
check("diz o que está a verificar", panel.summary.text().startswith("A verificar"), panel.summary.text())
check("e verifica tudo", wait(quiet), sorted(panel.watch.due))
check("a janela não cresce", win.size() == size, win.size())
check("a lista tem altura para se ler", panel.tree.height() >= 100, panel.tree.height())
check("as cotas estão em dia", "dimensions" in panel.watch.fresh(), panel.watch.fresh())
check("parado, não olha para o rato", not panel.timer.isActive() and not panel._listening)
shot("1_aberto")
check("abrir outra vez é o mesmo painel", auto.show_coordination() is panel)
auto.choose("native:estado_redes")
pump(100)
check("o botão das instalações continua a ser o delas", auto.center_button.text() == t("mep.ce.open"))
auto.choose("native:mobilar")
pump(100)
check("sem botão nas outras", not auto.center_button.isVisible())

# ---- a change: nothing read while there is a hand at the mouse; then by itself
win.open_view("plan", doc.active_storey)
pump(400)
outside = max((o for o in doc.objects.values() if o.is_bim and o.ifc_class == "IfcWall" and o.storey == doc.active_storey),
              key=lambda o: float(np.ptp(np.asarray(o.mesh.bounds()), axis=0).max()))
frame = bim.wall_frame(doc, outside.id)
bim.add_opening(doc, outside.id, catalog.OPENING_BY_KEY["janela_120"], frame, frame.x0 + 0.5, -1)
pump(100)
for _k in range(12):
    QtTest.QTest.mouseMove(win.canvas, QtCore.QPoint(200 + _k * 9, 200))
    app.sendEvent(win.canvas, QtGui.QMouseEvent(QtCore.QEvent.Type.MouseMove, QtCore.QPointF(200 + _k * 9, 200),
                                                QtCore.QPointF(200 + _k * 9, 200), QtCore.Qt.MouseButton.NoButton,
                                                QtCore.Qt.MouseButton.NoButton, QtCore.Qt.KeyboardModifier.NoModifier))
    pump(150)
check("com a mão no rato não lê nada", not of("dimensions") and panel.timer.isActive())
check("mas diz logo que mudou", "dimensions" in [m for _i, m in lines(str)] and "não foi verificado" in panel.summary.text(),
      panel.summary.text())
check("e lê sozinho quando se para", wait(quiet) and of("dimensions"), sorted(panel.watch.due))
check("diz que as cotas se atualizam em segurança", of("dimensions") and of("dimensions")[0][1].level == lv.SAFE)
check("a folha da planta mostra o que mudou", [(s.name, s.sure) for _i, s in lines(cw.Shown)] == [("Planta", True)],
      [(s.name, s.sure) for _i, s in lines(cw.Shown)])
shot("2_depois_da_janela")
cp.REST = 0.2                   # (how long it waits is seen: not waited for every time)

# ---- a line: chosen, gone to; its sheet opened
rooms = [(i, r) for i, r in lines(lv.Row) if r.elements and cw.rooms_in(doc, r.elements)]
things = [(i, r) for i, r in lines(lv.Row) if any(doc.get(g) is not None for g in r.elements)]
if rooms:
    click(rooms[0][0])
    check("um clique escolhe o compartimento", vp.selected_rooms == set(cw.rooms_in(doc, rooms[0][1].elements)), vp.selected_rooms)
    target = rooms[0][1]
    item = next(i for i, r in lines(lv.Row) if r is target)
    before = np.array(vp.camera.world.position)
    click(item, twice=True)
    pump(400)
    check("dois cliques aproximam a planta dele", vp.plan and not np.allclose(before, np.array(vp.camera.world.position)))
if things:
    target = things[0][1]
    click(next(i for i, r in lines(lv.Row) if r is target))
    check("um clique escolhe os elementos", vp.selection and vp.selection <= set(target.elements), (len(vp.selection), target.text))
check("há linhas para experimentar", rooms or things)
click(lines(cw.Shown)[0][0], twice=True)
pump(700)
check("dois cliques abrem a folha", win.sheet_shown() and win.sheet_window.sheet is doc.sheets[index])
shot("3_folha")
click(of("dimensions")[0][0], twice=True)
pump(700)
check("dois cliques nas cotas abrem a planta", not win.sheet_shown() and vp.plan)

# ---- the filters
panel.module.setCurrentIndex(panel.module.findData("dimensions"))
pump(100)
check("filtrar por módulo", {r.module for _i, r in lines(lv.Row)} == {"dimensions"})
panel.module.setCurrentIndex(0)
panel.level.setCurrentIndex(panel.level.findData(lv.SAFE))
pump(100)
check("filtrar por peso", {r.level for _i, r in lines(lv.Row)} == {lv.SAFE})
panel.level.setCurrentIndex(0)
storeys = [g for g, _n, _z in doc.storeys()]
panel.storey.setCurrentIndex(panel.storey.findData(doc.active_storey))
pump(100)
check("filtrar por piso", lines(lv.Row) and all(doc.active_storey in cw.storeys_of(doc, r) for _i, r in lines(lv.Row)))
panel.storey.setCurrentIndex(0)
pump(100)

# ---- what solves a line shown, not run; what is safe brought up to date
mark = doc.undo_mark()
click(of("dimensions")[0][0])
check("«Ver como se resolve» pronto", panel.buttons["solve"].isEnabled())
QtTest.QTest.mouseClick(panel.buttons["solve"], Left)
pump(300)
check("mostra a automação sem a executar", auto.current() == "native:cotar_exterior" and doc.undo_mark() == mark and auto.isVisible(),
      (auto.current(), doc.undo_mark() - mark))
QtTest.QTest.mouseClick(panel.buttons["update"], Left)
pump(300)
check("«Atualizar o que é seguro» num só passo", doc.undo_mark() == mark + 1 and auto.current() == "native:atualizar_o_seguro",
      (doc.undo_mark() - mark, auto.current()))
check("e a lista fica sem nada seguro por fazer", wait(quiet) and not any(
    r.level == lv.SAFE for _i, r in lines(lv.Row)) and not panel.buttons["update"].isEnabled(),
    [r.text for _i, r in lines(lv.Row) if r.level == lv.SAFE])
shot("4_atualizado")

# ---- one that takes long: told, never as up to date, read when asked for
cw.QUICK = cw.COLD = 0.0
bim.add_opening(doc, outside.id, catalog.OPENING_BY_KEY["janela_120"], frame, frame.x0 + 2.6, -1)
check("o que demora fica à espera", wait(still) and "dimensions" in panel.watch.behind()
      and "dimensions" not in panel.watch.fresh(), panel.watch.behind())
check("muitos à espera: numa só linha, fechada", not panel.tree.topLevelItem(0).isExpanded() and len(panel.watch.behind()) > cp.MANY)
shot("5_a_espera")
panel.tree.topLevelItem(0).setExpanded(True)
panel._list()
waits = [i for i, m in lines(str) if m == "dimensions"]
check("aberta, fica aberta", panel.tree.topLevelItem(0).isExpanded())
check("e é dito que não foi verificado", waits and waits[0].text(3) == t("coord.pn.by_hand") and "não foi verificado" in panel.summary.text(),
      panel.summary.text())
shot("5_a_espera_aberta")
click(waits[0], twice=True)
check("dois cliques verificam só esse", wait(lambda: "dimensions" not in panel.watch.due) and of("dimensions"), panel.watch.due)
QtTest.QTest.mouseClick(panel.buttons["check"], Left)
check("«Verificar» verifica o resto", wait(quiet), sorted(panel.watch.due))

# ---- undone; counted from now on
cw.QUICK = cw.COLD = 60.0
QtTest.QTest.mouseClick(panel.buttons["restart"], Left)
pump(100)
check("«Contar a partir de agora» esvazia as folhas", not lines(cw.Shown) and not panel.buttons["restart"].isEnabled())
win.act_undo.trigger()
check("desfazer também muda", wait(quiet) and lines(cw.Shown))
win.act_redo.trigger()
check("e refazer volta ao ponto de partida", wait(quiet) and not lines(cw.Shown))

# ---- the other theme, the panel closed, another project
from arqbim.ui import theme  # noqa: E402

wait(quiet)
kept = [r.text for _i, r in lines(lv.Row)]
if hasattr(win, "set_theme"):
    win.set_theme("dark")
    pump(500)
    shot("6_escuro")
    check("no tema escuro a mesma lista", [r.text for _i, r in lines(lv.Row)] == kept)
    win.set_theme("light")
    pump(300)
LeftArea, BottomArea = QtCore.Qt.DockWidgetArea.LeftDockWidgetArea, QtCore.Qt.DockWidgetArea.BottomDockWidgetArea
corner, tall = QtCore.Qt.Corner.BottomLeftCorner, auto.height()
panel.close()
pump(200)
check("fechado, devolve o canto", win.corner(corner) == BottomArea)
bim.delete(doc, [outside.id])
pump(300)
check("fechado não lê nem olha para o rato", not panel.timer.isActive() and not panel._listening)
win.act_undo.trigger()
pump(300)
panel.toggleViewAction().trigger()
pump(300)
check("aberto outra vez, volta a ler", panel.isVisible() and wait(quiet), sorted(panel.watch.due))
check("e não tira altura à Automação", win.corner(corner) == LeftArea and abs(auto.height() - tall) <= 2, (auto.height(), tall))
win.act_new.trigger()
pump(1200)
check("outro projeto: nada do primeiro", not lines() and panel.summary.text() == t("coord.pn.never"), (len(lines()), panel.summary.text()))
QtTest.QTest.mouseClick(panel.buttons["check"], Left)
check("e diz que não há nada para verificar", wait(quiet) and "ainda não tem" in panel.summary.text(),
      panel.summary.text())
shot("7_outro_projeto")
check("a janela não cresceu", win.size() == size, win.size())

print("{} de {}".format(sum(results), len(results)), flush=True)
sys.stdout.flush()
os._exit(0 if all(results) else 1)
