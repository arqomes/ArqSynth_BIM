"""(0.745) The two tabs of the «Coordenação» panel about the element chosen, driven in the real window on the example house: what
hangs on a wall told as soon as it is clicked, walked through, painted on the model and put back; a change tried — the project as
it was —, made for good with what is safe, taken back with one «Desfazer»; one that makes a conflict not made until the conflict
is accepted; one refused, said why — PASS / FAIL per step and a picture per step (tests/saida_gui/coordenacao_mudar). Off screen,
with settings and a copy of the house of its own (the owner's program, settings and files untouched):

    python tests/gui_coordination_change.py        (exits 1 when a step fails)"""

import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = tempfile.mkdtemp(prefix="arqsynth_mudar_")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["ARQBIM_RECENT_GROUP"] = "recentes_dos_testes"
for _name in ("XDG_CONFIG_HOME", "ARQSYNTH_HOME", "ARQBIM_CACHE_DIR"):
    os.environ[_name] = os.path.join(HOME, _name.lower())
    os.makedirs(os.environ[_name], exist_ok=True)
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "tests", "saida_gui", "coordenacao_mudar")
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


def quiet():
    return not panel.timer.isActive() and not panel.watch.asked and not panel.watch.due


def items(tree):
    out, stack = [], [tree.topLevelItem(k) for k in reversed(range(tree.topLevelItemCount()))]
    while stack:
        item = stack.pop()
        out.append(item)
        stack += [item.child(k) for k in reversed(range(item.childCount()))]
    return out


def lines(page):
    """[(item, its elements)] of a tab's lines."""
    return [(i, page.of(i)[0]) for i in items(page.tree) if i.data(0, pages.KEY) is not None]


def click(tree, item, twice=False):
    parent = item.parent()
    while parent is not None:
        parent.setExpanded(True)
        parent = parent.parent()
    tree.scrollToItem(item)
    at = tree.visualItemRect(item).center()
    at.setX(tree.visualItemRect(item).left() + 40)
    QtTest.QTest.mouseClick(tree.viewport(), Left, QtCore.Qt.KeyboardModifier.NoModifier, at)
    if twice:
        QtTest.QTest.mouseDClick(tree.viewport(), Left, QtCore.Qt.KeyboardModifier.NoModifier, at)
    pump(250)


def tick(tree, item):
    """The mouse on a line's box."""
    tree.scrollToItem(item)
    option = QtWidgets.QStyleOptionViewItem()
    option.initFrom(tree)
    option.rect = tree.visualItemRect(item)
    option.features |= QtWidgets.QStyleOptionViewItem.ViewItemFeature.HasCheckIndicator
    box = tree.style().subElementRect(QtWidgets.QStyle.SubElement.SE_ItemViewItemCheckIndicator, option, tree)
    QtTest.QTest.mouseClick(tree.viewport(), Left, QtCore.Qt.KeyboardModifier.NoModifier, box.center())
    pump(200)


def pick(guid):
    """An element chosen in the view, as a click there does."""
    vp.set_selection({guid})
    pump(500)


def press(button):
    QtTest.QTest.mouseClick(button, Left)
    pump(200)


def picture():
    """How the project is: what a trial must leave as it was."""
    return (len(doc._undo), len(doc._redo), doc.modified, len(doc.objects), len(doc.command_log),
            round(sum(float(np.asarray(o.mesh.verts).sum()) for o in doc.objects.values() if o.is_bim), 6))


copy = os.path.join(HOME, "casa.ifc")
shutil.copy(os.path.join(ROOT, "exemplos", "Casa de teste completa.ifc"), copy)
win.open_path(copy)
for _k in range(600):
    pump(50)
    if not win.doc.loading and len(win.doc.objects) > 50:
        break
doc = win.doc
run("doc.dimensions.exterior")
run("doc.dimensions.interior")
run("doc.finish.rooms")
index = doc.add_sheet()
doc.rename_sheet(index, "Planta")
doc.sheets[index].views.append(Placed("plan", doc.active_storey))
pump(300)

from arqbim.ui import coordination_pages as pages  # noqa: E402
from arqbim.ui import coordination_panel as cp  # noqa: E402

cw.QUICK = cw.COLD = 60.0
cp.REST = 0.2

# ---- opened from the automation, on its tab
win.set_module("automation")
pump(300)
auto = win.automation_panel
auto.choose("native:dependencias_do_elemento")
size = win.size()
press(auto.center_button)
panel = win.coordination_panel
rel, chg = panel.related, panel.change
check("abre no separador das dependências", panel.tabs.currentWidget() is rel and rel.isVisible())
check("sem nada escolhido, diz o que fazer", rel.summary.text() == t("coord.pn.rel.none") and not lines(rel), rel.summary.text())
check("a janela não cresce", win.size() == size, win.size())
wait(quiet, 60)
check("a lista tem altura para se ler", rel.tree.height() >= 90, rel.tree.height())

# ---- a wall with a door in it: what hangs on it
doors = [o for o in doc.objects.values() if o.ifc_class == "IfcDoor" and o.storey == doc.active_storey]
hosts = [doc.ifc.host_wall(o.id) for o in doors]
inside = [w for w in dict.fromkeys(hosts) if w and len([g for g in doc.ifc._params(doc.ifc.by_guid(w))]) and doc.ifc.kind_of(w) == "wall"]
wall = next(w for w in inside if doc.ifc.joined_walls([w]))
door = next(o.id for o in doors if doc.ifc.host_wall(o.id) == wall)
win.open_view("plan", doc.active_storey)
pump(400)
pick(wall)
check("escolher uma parede na vista mostra logo o que depende dela", panel.roots == [wall] and any(e == [door] for _i, e in lines(rel)),
      (panel.roots == [wall], rel.summary.text()))
check("diz que a porta acompanha sozinha", [i.text(1) for i, e in lines(rel) if e == [door]] == [t("coord.how.follows")],
      [i.text(1) for i, e in lines(rel) if e == [door]])
check("diz a folha e o piso", any(rel.of(i)[1][:1] == ("sheet",) for i, _e in lines(rel)) and any(
    rel.of(i)[1][:1] == ("plan",) for i, _e in lines(rel)))
shot("1_parede")
click(rel.tree, next(i for i, e in lines(rel) if e == [door]))
check("um clique na linha escolhe a porta na vista", vp.selection == {door}, vp.selection)
pump(400)
check("e a lista continua a ser a da parede", panel.roots == [wall])
press(rel.from_here)
check("«Ver a partir deste» passa para a porta", panel.roots == [door] and any(e == [wall] for _i, e in lines(rel)))
shot("2_porta")
press(rel.back)
check("«Voltar» volta à parede", panel.roots == [wall] and not rel.back.isEnabled())

# ---- painted, and put back
kept = {g: e.GlobalId for g, e in ((g, doc.ifc.by_guid(g)) for g in list(doc.objects)[:5]) if e is not None}
before, painted = picture(), dict(vp.colours)
rel.colours.click()
pump(300)
check("mostra em cores a parede e o que depende dela", vp.colours.get(wall) and vp.colours.get(door) and vp.colours[wall] != vp.colours[door],
      len(vp.colours))
check("com a legenda à vista", all(w.isVisible() for w in rel._legend))


def cut_colours():
    """The colours the walls cut by the plan are filled with."""
    fills = [w for w in vp._hatch_objects if hasattr(w.geometry, "indices") and w.geometry.indices is not None]
    return {tuple(np.round(c[:3], 2)) for w in fills for c in np.asarray(w.geometry.colors.data)}


from arqbim.render.viewport import gfx, physical  # noqa: E402
from arqbim.ui import theme  # noqa: E402

chosen = tuple(np.round(physical(np.array([gfx.Color(theme.colour("accent").name()).rgb[:3]]))[0], 2))
vp.set_selection(set())
pump(200)
check("a parede cortada pela planta vê-se na cor", chosen in cut_colours(), (chosen, sorted(cut_colours())[:12]))
vp.set_selection(set())
vp.zoom_extents({wall, door})
shot("3_cores")
panel.tabs.setCurrentIndex(0)
pump(200)
check("noutro separador, o modelo fica como estava", vp.colours == painted and chosen not in cut_colours(), len(vp.colours))
panel.tabs.setCurrentWidget(rel)
pump(300)
check("de volta, outra vez em cores", vp.colours.get(wall))
rel.colours.click()
pump(200)
check("sem o visto, como estava, e o projeto igual", vp.colours == painted and picture() == before, (len(vp.colours), picture(), before))

# ---- a change tried
press(rel.try_it)
check("«Antes de mudar…» leva ao separador", panel.tabs.currentWidget() is chg and panel.roots == [wall])
check("sem ensaio não se faz", not chg.make.isEnabled() and chg.test.isEnabled())
across = bim.wall_frame(doc, wall)
box = np.ptp(np.asarray(doc.get(wall).mesh.verts), axis=0)
axis = "y" if box[0] > box[1] else "x"
chg.by[axis].setValue(0.20)
wait(quiet, 60)
before = picture()
press(chg.test)
found = chg.tried
check("ensaia", found is not None, chg.summary.text())
check("e o projeto fica exatamente como estava", picture() == before, (picture(), before))
check("diz os compartimentos com nova área", len(found.rooms) >= 1 and any("→" in i.text(0) and "m²" in i.text(0) for i in items(chg.tree)))
check("diz a porta que vai com a parede", door in {g for v in found.shaped.values() for g, _n, _s in v})
check("diz as cotas e a folha", found.dimensions and found.sheets, (len(found.dimensions), len(found.sheets)))
shot("4_ensaio")
check("a lista do que está desatualizado não se perde com o ensaio", not panel.watch.due, sorted(panel.watch.due))
undo = doc.undo_mark()
safe = chg._ticks("safe")
check("o que é seguro vem com visto", safe[0] and not safe[1], safe)
chg.by[axis].setValue(0.10)
check("mudar um número pede outro ensaio", chg.tried is None and not chg.make.isEnabled())
press(chg.test)
found = chg.tried
if chg._ticks("conflict")[1]:
    check("com conflitos novos, não deixa fazer", not chg.make.isEnabled())
    for item in [i for i in items(chg.tree) if (chg._checks.get(i.data(0, pages.KEY)) or ("",))[0] == "conflict"]:
        tick(chg.tree, item)
check("pronto a fazer", chg.make.isEnabled(), chg.summary.text())
was = np.asarray(doc.get(wall).mesh.verts)[:, 0 if axis == "x" else 1].min()
press(chg.make)
pump(500)
now = np.asarray(doc.get(wall).mesh.verts)[:, 0 if axis == "x" else 1].min()
check("faz a alteração", abs(now - was - 0.10) < 1e-6, now - was)
check("num só passo de desfazer", doc.undo_mark() == undo + 1, doc.undo_mark() - undo)
check("diz que está feita e o que atualizou", chg.summary.text().startswith("Alteração feita") and "Atualizado junto" in chg.summary.text(),
      chg.summary.text())
shot("5_feita")
check("as cotas ficam em dia", wait(quiet, 60) and "dimensions" in panel.watch.fresh(), panel.watch.fresh())
win.act_undo.trigger()
pump(500)
check("«Desfazer» uma vez volta atrás", abs(np.asarray(doc.get(wall).mesh.verts)[:, 0 if axis == "x" else 1].min() - was) < 1e-6)

# ---- tried, and then the project changes
wait(quiet, 60)
press(chg.test)
other = next(g for g in inside if g != wall) if len(inside) > 1 else door
bim.rename(doc, other, "Outro nome") if hasattr(bim, "rename") else bim.delete(doc, [other])
wait(lambda: chg.stale, 5)
check("se o projeto mudar depois, pede outro ensaio", not chg.make.isEnabled() and chg.summary.text() == t("coord.pn.im.stale"),
      chg.summary.text())
win.act_undo.trigger()
pump(400)

# ---- a door against its wall: refused, with the reason
pick(door)
check("escolher outro elemento na vista muda o assunto", panel.roots == [door] and chg.tried is None)
for a in "xyz":
    chg.by[a].setValue(0.0)
chg.by[axis].setValue(0.30)
press(chg.test)
check("uma porta contra a parede: diz que nada mudaria", chg.tried is None and "só desliza" in chg.summary.text(), chg.summary.text())
shot("6_recusado")

# ---- its type
chg.kind.setCurrentIndex(chg.kind.findData("type"))
pump(100)
check("os tipos são só os de porta", chg.type.isVisible() and chg.type.count() > 1 and not chg.by["x"].isVisible(), chg.type.count())
shot("7_tipo")

# ---- a conflict accepted by itself
from arqbim.model import impact as im  # noqa: E402

pick(wall)
chg.kind.setCurrentIndex(chg.kind.findData("delete"))
press(chg.test)
if not chg.tried.conflicts():               # (none in this house: one put in by hand, to see what is asked)
    chg.tried.worse.insert(0, lv.Row("structure", lv.CONFLICT, "prova", "um conflito de prova", "", [door]))
    doc._tried = chg.tried
    chg._list()
    chg._say()
    chg._buttons()
    pump(100)
wrong = [i for i in items(chg.tree) if (chg._checks.get(i.data(0, pages.KEY)) or ("",))[0] == "conflict"]
check("um conflito novo não deixa fazer", wrong and not chg.make.isEnabled() and "falta aceitar" in chg.summary.text(), chg.summary.text())
shot("8_conflito")
result = commands.run(doc, "doc.coord.change", {"elements": [wall], "change": "delete"})
check("nem por outro caminho", not result.ok and result.error == "conflicts" and doc.get(wall) is not None, result.message)
for item in wrong:
    tick(chg.tree, item)
check("aceite um a um, já deixa", chg.make.isEnabled(), chg.summary.text())
mark = doc.undo_mark()
press(chg.drop)
check("«Esquecer» não muda nada", chg.tried is None and doc.undo_mark() == mark and doc.get(wall) is not None)

# ---- dark, closed, another project
panel.tabs.setCurrentWidget(rel)
rel.colours.setChecked(True)
pump(300)
if hasattr(win, "set_theme"):
    win.set_theme("dark")
    pump(600)
    shot("9_escuro")
    win.set_theme("light")
    pump(300)
panel.close()
pump(200)
check("fechado, o modelo fica como estava", vp.colours == painted)
panel.toggleViewAction().trigger()
pump(300)
win.act_new.trigger()
pump(1200)
check("outro projeto: nada do primeiro", not lines(rel) and not panel.roots and rel.summary.text() == t("coord.pn.rel.none"),
      (len(lines(rel)), rel.summary.text()))
check("a janela não cresceu", win.size() == size, win.size())

print("{} de {}".format(sum(results), len(results)), flush=True)
sys.stdout.flush()
os._exit(0 if all(results) else 1)
