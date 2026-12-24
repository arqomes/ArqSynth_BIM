"""(0.744) The networks' budget driven in the real window: the table opened from the side panel on the example house with its
water, its power and its pieces made, prices typed with the keyboard (Enter, Tab, a wrong one, undone), the percentages in
the summary, a line shown in the model, the table exported and its prices brought back, both on a sheet, the budget as an
automation and in the «Centro MEP», the alternatives with their cost — PASS / FAIL per step and a picture per step
(tests/saida_gui/orcamento_redes). Off screen, with settings and a copy of the house of its own in a temporary folder (the
owner's program, settings and files untouched):

    python tests/gui_mep_budget.py        (exits 1 when a step fails)"""

import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = tempfile.mkdtemp(prefix="arqsynth_orcamento_")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["ARQBIM_RECENT_GROUP"] = "recentes_dos_testes"
for _name in ("XDG_CONFIG_HOME", "ARQSYNTH_HOME", "ARQBIM_CACHE_DIR"):
    os.environ[_name] = os.path.join(HOME, _name.lower())
    os.makedirs(os.environ[_name], exist_ok=True)
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "tests", "saida_gui", "orcamento_redes")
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
from arqbim.model import commands, mep  # noqa: E402
from arqbim.model import mep_budget as mb  # noqa: E402

QtWidgets.QMessageBox.question = staticmethod(lambda *a, **k: QtWidgets.QMessageBox.StandardButton.Discard)
app, win = create_window()
for _font in ("segoeui.ttf", "segoeuib.ttf", "arial.ttf"):
    QtGui.QFontDatabase.addApplicationFont(os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", _font))
win.resize(1536, 860)
win.show()
vp, results, said = win.viewport, [], []
Key = QtCore.Qt.Key


def pump(ms=200):
    end = time.time() + ms / 1000
    while time.time() < end:
        app.processEvents()
        time.sleep(0.004)
    for _k in range(3):                                 # (a cell is written by one event, its price kept by the next: a slow computer too)
        done = []
        QtCore.QTimer.singleShot(0, lambda done=done: done.append(1))
        while not done:
            app.processEvents()


def shot(name, widget=None):
    pump(400)
    (widget or win).grab().save(os.path.join(OUT, name + ".png"))


def check(name, ok, more=""):
    results.append(bool(ok))
    print("{}  {}{}".format("PASS" if ok else "FAIL", name, "" if ok else "  <- {}".format(more)), flush=True)


def run(name, **params):
    result = commands.run(win.doc, name, params)
    if not result.ok:
        raise RuntimeError(result.message)
    return result.data


_message = win.message


def _heard(text, warning=False, action=None):
    said.append((text, warning))
    return _message(text, warning, action)


win.message = _heard
if win.schedules_panel.on_message is not None:
    win.schedules_panel.on_message = lambda text, warning=True: _heard(text, warning)

copy = os.path.join(HOME, "casa.ifc")
shutil.copy(os.path.join(ROOT, "exemplos", "Casa de teste completa.ifc"), copy)
win.open_path(copy)
for _k in range(600):
    pump(100)
    if not win.doc.loading and len(win.doc.objects) > 50:
        break
doc = win.doc
run("doc.mep.configure", pressure=300, power="single")
run("doc.mep.water.generate", water_side="down", sewer_side="down")
run("doc.mep.size")
run("doc.mep.pieces.generate")
run("doc.mep.electric.generate", conduits=True)
pump(500)

# ---- opened as the owner does
win.set_module("quantities")
pump(500)
side, page = win.tables_panel, win.schedules_panel
item = side.item_for("mep_quantities")
check("o quadro está na lista das tabelas, ainda por medir", item is not None and item.text(0) == t("sched.cat.mep_quantities"),
      item and item.text(0))
side.tree.setCurrentItem(item)
side._open(item)
pump(500)
table = page.table


def at(article, column):
    columns = page._columns
    for r in range(table.rowCount()):
        cell = table.item(r, columns.index("article"))
        if cell is not None and cell.text() == article:
            return table.item(r, columns.index(column))
    raise KeyError(article)


def click(cell):
    win.activateWindow()                                # (off screen, nobody gives the window its focus back once a file has been opened)
    table.scrollToItem(cell)
    pump(60)
    QtTest.QTest.mouseClick(table.viewport(), QtCore.Qt.MouseButton.LeftButton, pos=table.visualItemRect(cell).center())
    pump(120)


def typed(text, end=Key.Key_Return):
    """Typed as a hand does: the first key opens the cell, the rest go to what it opened."""
    for letter in text:
        QtTest.QTest.keyClicks(app.focusWidget(), letter)
    QtTest.QTest.keyClick(app.focusWidget(), end)
    pump(250)


check("abre num separador, por cima da tela", win.table_shown() and win.views.current() == ("table", "mep_quantities"), win.views.current())
check("a janela não cresce", win.width() == 1536, win.width())
check("tem artigos e nenhum custo", table.rowCount() > 40 and all(not table.item(r, page._columns.index("line_cost")).text() for r in range(table.rowCount())),
      table.rowCount())
check("no pé diz o que falta", t("mep.bq.foot_hint") in page.totals.text(), page.totals.text())
pump(300)
check("a lista já diz quantos artigos são", str(table.rowCount()) in side.item_for("mep_quantities").text(0), side.item_for("mep_quantities").text(0))
shot("1_quadro")

# ---- typed with the keyboard
pipe = next(x.code for x in mb.read(doc).lines if x.chapter == "cold" and x.code.startswith("TUBO."))
steps = len(doc._undo)
click(at(pipe, "price_material"))
row = table.currentRow()
typed("1,85")
check("Enter guarda o preço", mb.data(doc)["prices"] == {pipe: [1.85, None]}, mb.data(doc)["prices"])
check("e desce para o artigo seguinte, na mesma coluna", (table.currentRow(), table.currentColumn()) == (row + 1, page._columns.index("price_material")),
      (table.currentRow(), table.currentColumn(), row))
typed("2,4")
check("o seguinte escreve-se logo", len(mb.data(doc)["prices"]) == 2, mb.data(doc)["prices"])
click(at(pipe, "price_labour"))
typed("6", Key.Key_Tab)
check("a mão de obra também", mb.data(doc)["prices"][pipe] == [1.85, 6.0], mb.data(doc)["prices"])
check("cada preço é um passo", len(doc._undo) == steps + 3, len(doc._undo) - steps)
metres = sum(x.quantity for x in mb.read(doc).lines if x.code == pipe)
check("o custo é quantidade vezes preço", at(pipe, "line_cost").text() not in ("", "0,00")
      and abs(sum(x.cost for x in mb.priced(doc) if x.line.code == pipe) - metres * 7.85) < 0.02, at(pipe, "line_cost").text())
check("o pé soma e diz quantos faltam", mb.money(doc, mb.sums(doc).net) in page.totals.text(), page.totals.text())
if table.currentItem() is not None and table.indexWidget(table.currentIndex()) is not None:
    QtTest.QTest.keyClick(table.indexWidget(table.currentIndex()), Key.Key_Escape)
click(at(pipe, "price_material"))
said.clear()
typed("caro")
check("o que não é um preço é recusado e dito", said and said[-1][1] and mb.data(doc)["prices"][pipe] == [1.85, 6.0], said[-1:])
check("e a célula fica como estava", at(pipe, "price_material").text() == "1,85", at(pipe, "price_material").text())
said.clear()
click(at(pipe, "price_material"))
typed("1.250")
check("um valor duvidoso é perguntado", said and said[-1][1] and "1250" in said[-1][0] and "1,25" in said[-1][0], said[-1:])
shot("2_precos")
win.undo() if hasattr(win, "undo") else doc.undo()
pump(300)
check("Ctrl+Z tira o último", mb.data(doc)["prices"][pipe] == [1.85, None] and at(pipe, "price_labour").text() == "", mb.data(doc)["prices"][pipe])
doc.redo()
pump(300)

# ---- by chapter
page.act_grouped.trigger()
pump(300)
check("por capítulo", table.rowCount() == len({x.chapter for x in mb.read(doc).lines}), table.rowCount())
shot("3_por_capitulo")
page.act_grouped.trigger()
pump(300)

# ---- the model
click(at("SANITA", "article"))
pump(300)
wcs = {o.id for o in doc.objects.values() if o.is_bim and doc.ifc.kind_of(o.id) == "fixture" and doc.ifc.fixture_params(o.id)["kind"] == "wc"}
check("uma linha escolhe o que mede no modelo", set(vp.selection) == wcs, (len(vp.selection), len(wcs)))

# ---- the summary
run("doc.mep.budget.price", element="SANITA", part="material", price="140")
run("doc.mep.budget.price", element="SANITA", part="labour", price="45")
pump(300)
item = side.item_for("mep_budget")
side.tree.setCurrentItem(item)
side._open(item)
pump(500)


def rate(key):
    return next(table.item(r, page._columns.index("percent")) for r in range(table.rowCount()) if table.item(r, 0).text() == t("mep.bq.rate." + key))


for key, value in (("waste", "8"), ("contingency", "5"), ("vat", "15")):
    click(rate(key))
    typed(value)
check("as percentagens escrevem-se no resumo", mb.data(doc)["rates"] == {"waste": 8.0, "contingency": 5.0, "vat": 15.0}, mb.data(doc)["rates"])
s = mb.sums(doc)
check("e entram no total", abs(s.total - round((s.net + s.waste) * 1.05 * 1.15, 2)) < 0.03 and s.waste > 0, (s.net, s.waste, s.contingency, s.vat, s.total))
check("o total está na tabela", any(table.item(r, page._columns.index("sum_cost")).text().replace("\u00a0", "").replace(" ", "")
                                    == "{:.2f}".format(s.total).replace(".", ",") for r in range(table.rowCount())),
      [table.item(r, page._columns.index("sum_cost")).text() for r in range(table.rowCount())])
shot("4_resumo")

# ---- out to a spreadsheet and back
path = os.path.join(HOME, "precos.xlsx")
QtWidgets.QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (path, "XLSX (*.xlsx)"))
QtWidgets.QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (path, ""))
win.export_table("mep_quantities")
pump(600)
check("exporta para folha de cálculo", os.path.isfile(path) and os.path.getsize(path) > 4000)
kept = mb.data(doc)["prices"]
for code, pair in list(kept.items()):
    for part, value in zip(("material", "labour"), pair):
        if value is not None:
            run("doc.mep.budget.price", element=code, part=part, price="")
pump(300)
check("sem preços outra vez", not mb.data(doc)["prices"])
steps = len(doc._undo)
check("«Trazer preços…» está na barra", any(a is page.act_prices for a in win.context_bar.actions()), [a.text() for a in win.context_bar.actions()])
page.act_prices.trigger()
pump(500)
check("os preços voltam do ficheiro, num só passo", mb.data(doc)["prices"] == kept and len(doc._undo) == steps + 1, mb.data(doc)["prices"])
check("e no rodapé diz quantos", said and not said[-1][1] and str(len(kept)) in said[-1][0], said[-1:])

# ---- on a sheet
for ref in ("mep_quantities", "mep_budget"):
    win.open_table(ref)
    pump(300)
    page.put_on(None if ref == "mep_quantities" else len(doc.sheets) - 1)
    pump(900)
views = [(v.kind, v.ref) for v in doc.sheets[-1].views]
check("as duas numa folha", views == [("schedule", "mep_quantities"), ("schedule", "mep_budget")], views)
shot("5_folha")

# ---- as an automation, and in the Centre
win.set_module("automation")
pump(300)
auto = win.automation_panel
auto.choose("native:orcamento_redes")
pump(200)
auto.run_button.click()
pump(900)
text = auto.result.toPlainText()
check("a automação diz os capítulos e o que falta", mb.money(doc, mb.sums(doc).total) in text and "mep." not in text, text[:500])
shot("6_automacao")
auto.show_mep_center()
pump(800)
rows = []


def told(item):
    for k in range(item.childCount()):
        rows.append(item.child(k).text(0))
        told(item.child(k))


told(win.mep_center.tree.invisibleRootItem())
check("o Centro diz os artigos sem preço", any(mb.money(doc, mb.sums(doc).net) in r for r in rows), [r for r in rows if "preço" in r])
shot("7_centro")

# ---- the alternatives, with their cost: a small house (this one takes longer)
from tests.test_mep_budget import small  # noqa: E402

little = os.path.join(HOME, "pequena.ifc")
small().save(little)
doc.modified = False
win.open_path(little)
for _k in range(300):
    pump(100)
    if not win.doc.loading and 5 < len(win.doc.objects) < 40:
        break
doc = win.doc
every = {"TUBO.{}.{}".format(what, mm): [mm / 10.0, 4.0] for what in ("MULTI", "PVC") for mm in (16, 20, 25, 32, 40, 50, 63, 75, 90, 100, 110, 125, 160)}
run("doc.mep.budget.prices", prices=every)
pump(200)
win.set_module("automation")
auto = win.automation_panel
auto.choose("native:comparar_redes")
for r in range(auto.inputs.rowCount()):
    box = auto.inputs.itemAt(r, QtWidgets.QFormLayout.ItemRole.FieldRole)
    box = box.widget() if box is not None else None
    if isinstance(box, QtWidgets.QComboBox) and box.findText("Lado de baixo da planta") >= 0:
        box.setCurrentIndex(box.findText("Lado de baixo da planta"))
pump(200)
auto.run_button.click()
pump(1500)
dialog = getattr(auto, "compared", None)
check("as alternativas abrem", dialog is not None and dialog.isVisible(), auto.result.toPlainText()[:300])
if dialog is not None:
    words = " | ".join(w.text() for w in dialog.findChildren(QtWidgets.QLabel))
    costs = [c["one"].made.cost for c in dialog.columns]
    check("cada uma com o seu custo", all(costs) and all(mb.money(doc, c) in words for c in costs), (costs, words[:600]))
    check("e avisa que o mais barato não é o melhor", t("mep.opt.cost_note") in words, words[-600:])
    shot("8_alternativas", dialog)
    dialog.reject()

print("\n{} / {}".format(sum(results), len(results)), flush=True)
doc.modified = False
QtCore.QTimer.singleShot(0, win.close)                  # (out by the way the program goes: cut short, Windows calls it a crash)
QtCore.QTimer.singleShot(3000, app.quit)
app.exec()
shutil.rmtree(HOME, ignore_errors=True)
sys.exit(0 if all(results) else 1)
