"""(0.667) The linked blocks' sheets seen from the set (model/link_sheets.py, ui/link_sheets.py): their numbers with
the link's prefix, what the navigator lists, a link that does not bring its sheets, the pages made with the block's
own Document (its drawings kept until it is read again), the PDF written, the window that shows one — on a stand-in
window. The real window, its navigator and the set's own sheets beside the blocks': gui_smoke's project_link_flow."""

import dataclasses
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "/tmp"), "arqbim_test_cache"))

from PySide6 import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

from arqbim.model import link_sheets as ls  # noqa: E402
from arqbim.model import project_links as pl  # noqa: E402
from arqbim.model import sheets as sheets_model  # noqa: E402
from arqbim.model.document import Document, ProjectLinksChange  # noqa: E402
from arqbim.ui import link_sheets as ui_ls  # noqa: E402
from arqbim.ui import pdf  # noqa: E402

HOUSE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "exemplos", "casa_exemplo.ifc")


def tearDownModule():
    for widget in QtWidgets.QApplication.topLevelWidgets():
        widget.close()
        widget.deleteLater()
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete.value)


def make_block(folder, name="blocoA", empty_sheet=True):
    """A block's file with sheets: a plan, the four elevations and (empty_sheet) one with nothing on it."""
    doc = Document()
    doc.open(HOUSE)
    ground = sorted(doc.storeys(), key=lambda s: s[2])[0][0]
    doc.make_sheets([("Planta do piso 0", [("plan", ground)]),
                     ("Alçados", [("elevation", "N"), ("elevation", "S")])], "A3", "full")
    if empty_sheet:
        doc.add_sheet()
    doc.set_title_block({"project": "Bloco A — habitação", "client": "Dono de obra"})
    path = os.path.join(folder, name + ".ifc")
    doc.save(path)
    doc.discard()
    return path


def read(path):
    opened, stamp = pl.read(path)
    return pl.adopt(path, opened, stamp)


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp()
        cls.block = make_block(cls.dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def setUp(self):
        self.doc, _old = read(self.block)
        self.link = pl.ProjectLink("Bloco A", self.block, prefix="A")

    def tearDown(self):
        ls.forget()
        for doc in pl.forget_unused([]):
            doc.discard()


class Listed(_Base):
    def test_numbers_with_the_links_prefix(self):
        first, second, third = self.doc.sheets
        self.assertEqual(ls.number_of(self.link, self.doc, first), "A-01")
        self.assertEqual(ls.number_of(self.link, self.doc, third), "A-03")
        self.assertEqual(ls.title_of(self.link, self.doc, second), "A-02 · Alçados")
        bare = dataclasses.replace(self.link, prefix="")
        self.assertEqual(ls.number_of(bare, self.doc, first), "01")            # (as in the block)
        first.number = "ARQ.10"                                                 # (a number given by hand in the block)
        self.assertEqual(ls.number_of(self.link, self.doc, first), "A-ARQ.10")
        first.number = ""

    def test_the_navigators_list(self):
        twice = dataclasses.replace(self.link, uid="two", name="Bloco B", prefix="B")
        rows = ls.listing([self.link, twice])
        self.assertEqual([r[:2] for r in rows], [(self.link.uid, "Bloco A"), ("two", "Bloco B")])
        self.assertEqual([text for _uid, text in rows[0][2]],
                         ["A-01 · Planta do piso 0", "A-02 · Alçados", "A-03 · " + self.doc.sheets[2].name])
        self.assertEqual(rows[1][2][0][1], "B-01 · Planta do piso 0")           # (the same block, another prefix)
        hash(rows)                                                              # (the tree compares it)

    def test_a_link_that_does_not_bring_its_sheets(self):
        without = dataclasses.replace(self.link, brings=dict(self.link.brings, sheets=False))
        self.assertEqual(ls.brought([without]), [])
        self.assertEqual(ls.listing([without]), ())
        self.assertIsNone(ls.find([without], without.uid, self.doc.sheets[0].uid))
        gone = pl.ProjectLink("x", os.path.join(self.dir, "nada.ifc"))
        self.assertEqual(ls.brought([gone]), [])                                # (not read: nothing to show)

    def test_find_and_chosen(self):
        sheet = self.doc.sheets[1]
        self.assertEqual(ls.find([self.link], self.link.uid, sheet.uid), (self.link, self.doc, sheet))
        self.assertEqual(ls.find([self.link], self.link.uid), (self.link, self.doc, None))
        self.assertIsNone(ls.find([self.link], self.link.uid, "no such sheet"))
        self.assertIsNone(ls.find([self.link], "no such link", sheet.uid))
        self.assertEqual([s.name for _l, _d, s in ls.chosen([self.link])], ["Planta do piso 0", "Alçados"])
        self.assertEqual(ls.chosen([self.link], "another link"), [])


class Pages(_Base):
    def test_a_page_of_the_block(self):
        plan, elevations, _empty = self.doc.sheets
        self.assertEqual(len(ls.missing(self.link, self.doc, [plan, elevations])), 3)
        ls.keep(self.link, self.doc, ls.make(self.doc, ls.missing(self.link, self.doc, [plan])))
        self.assertEqual(len(ls.missing(self.link, self.doc, [plan, elevations])), 2)   # (the plan's is kept)
        asked = []

        def label(block, kind, ref):
            asked.append((block, kind))
            return "vista"

        sheet, placed, texts = ls.page(self.link, self.doc, plan, label)
        self.assertIs(sheet, plan)
        self.assertEqual(len(placed), 1)
        self.assertEqual(placed[0][2], "vista")
        self.assertEqual(asked, [(self.doc, "plan")])
        self.assertGreater(len(placed[0][0].lines), 10)                         # (the block's plan, drawn)
        self.assertEqual((texts["number"], texts["title"]), ("A-01", "Planta do piso 0"))
        self.assertEqual(texts["project"], "Bloco A — habitação")              # (the block's own title block)
        self.assertEqual(texts["count"], "3")
        self.assertIn(ls.COMPANY, texts)
        # a view not made is left out, not drawn wrong
        _s, placed, _t = ls.page(self.link, self.doc, elevations)
        self.assertEqual(placed, [])

    def test_made_again_when_the_block_is_read_again(self):
        plan = self.doc.sheets[0]
        ls.keep(self.link, self.doc, ls.make(self.doc, ls.missing(self.link, self.doc, [plan])))
        self.assertEqual(ls.missing(self.link, self.doc, [plan]), [])
        info = os.stat(self.block)
        os.utime(self.block, ns=(info.st_atime_ns, info.st_mtime_ns + 5_000_000_000))
        again, old = read(self.block)
        old.discard()
        self.assertEqual(len(ls.missing(self.link, again, [again.sheets[0]])), 1)

    def test_the_sets_own_page_carries_its_company(self):
        host = Document()
        page = ls.own_page(host, ("sheet", [], {"number": "01"}))
        self.assertEqual(page[2]["number"], "01")
        self.assertIn(ls.COMPANY, page[2])


class _Window(QtWidgets.QWidget):
    """What ui/link_sheets asks of the window."""

    def __init__(self, doc):
        super().__init__()
        self.doc, self.said, self.opened = doc, [], []

    def run_busy(self, fn, label):
        return fn()

    def message(self, text, warning=False, **_more):
        self.said.append((text, warning))

    def view_label(self, kind, ref, doc=None):
        return "{} de {}".format(kind, "outro" if doc is not None and doc is not self.doc else "este")

    def _sheet_pages(self, sheets):
        return []

    def open_path(self, path):
        self.opened.append(path)


class Shown(_Base):
    def setUp(self):
        super().setUp()
        self.host = Document()
        self.host.execute(ProjectLinksChange(self.host.project_links, [self.link], "Vincular"))
        self.win = _Window(self.host)

    def tearDown(self):
        shown = getattr(self.win, "_linked_sheet_window", None)
        if shown is not None:
            shown.close()
        self.win.deleteLater()
        super().tearDown()

    def test_pdf_of_a_block_and_of_one_sheet(self):
        path = os.path.join(self.dir, "bloco.pdf")
        self.assertEqual(ui_ls.export(self.win, self.link.uid, path=path), path)
        self.assertEqual(pdf.page_count(path), 2)                               # (the empty sheet is left out)
        self.assertFalse(self.win.said[-1][1])
        one = os.path.join(self.dir, "uma")
        self.assertEqual(ui_ls.export(self.win, self.link.uid, self.doc.sheets[1].uid, path=one), one + ".pdf")
        self.assertEqual(pdf.page_count(one + ".pdf"), 1)
        both = os.path.join(self.dir, "tudo.pdf")
        ui_ls.export(self.win, with_own=True, path=both)                         # (the set has no sheets: the blocks')
        self.assertEqual(pdf.page_count(both), 2)
        # the company title block in use is the set's again
        self.assertEqual(sheets_model.company(), sheets_model.use_company(self.host.title_block.get(
            sheets_model.COMPANY_KEY)))

    def test_nothing_to_export_is_said(self):
        empty = self.doc.sheets[2]
        self.assertIsNone(ui_ls.export(self.win, self.link.uid, empty.uid, path=os.path.join(self.dir, "x.pdf")))
        self.assertTrue(self.win.said[-1][1])
        self.assertIsNone(ui_ls.export(self.win, "no such link", path=os.path.join(self.dir, "x.pdf")))
        self.assertFalse(os.path.exists(os.path.join(self.dir, "x.pdf")))

    def test_the_window_that_shows_a_sheet(self):
        first, second, _empty = self.doc.sheets
        shown = ui_ls.open_sheet(self.win, self.link.uid, first.uid)
        self.assertIsNotNone(shown)
        self.assertTrue(shown.isVisible())
        self.assertIn("A-01", shown.windowTitle())
        self.assertIn("Bloco A", shown.windowTitle())
        self.assertEqual(shown.text().splitlines()[0], "A-01 Planta do piso 0")
        self.assertIn("plan de outro", shown.text())                           # (named by the block's own views)
        self.assertFalse(shown.previous_button.isEnabled())
        self.assertTrue(shown.next_button.isEnabled())
        image = shown.canvas.grab().toImage()
        self.assertFalse(image.isNull())
        colours = {image.pixelColor(x, y).name() for x in range(0, image.width(), 7)
                   for y in range(0, image.height(), 7)}
        self.assertIn("#ffffff", colours)                                       # (the paper)
        self.assertGreater(len(colours), 2)                                     # (and something drawn on it)
        shown.step(1)
        self.assertEqual(shown.sheet_uid, second.uid)
        self.assertEqual(shown.text().splitlines()[0], "A-02 Alçados")
        self.assertEqual(len(shown.text().splitlines()), 3)
        shown.canvas.zoom_at(2.0)
        self.assertGreater(shown.canvas.zoom, 1.5)
        shown.canvas.fit_all()
        self.assertEqual(shown.canvas.zoom, 1.0)
        shown.open_block()
        self.assertEqual(self.win.opened, [self.block])
        # the same window for another sheet; a sheet that is not there opens nothing
        self.assertIs(ui_ls.open_sheet(self.win, self.link.uid, first.uid), shown)
        self.assertIsNone(ui_ls.open_sheet(self.win, self.link.uid, "no such sheet"))

    def test_the_prefix_changed_and_the_link_removed(self):
        shown = ui_ls.open_sheet(self.win, self.link.uid, self.doc.sheets[0].uid)
        renamed = dataclasses.replace(self.link, prefix="T1")
        self.host.execute(ProjectLinksChange(self.host.project_links, [renamed], "Prefixo"))
        APP.processEvents()
        self.assertEqual(shown.text().splitlines()[0], "T1-01 Planta do piso 0")
        self.host.execute(ProjectLinksChange(self.host.project_links, [], "Remover"))
        APP.processEvents()
        self.assertFalse(shown.isVisible())                                     # (its sheet is gone with the link)

    def test_the_navigators_commands(self):
        self.assertIn("open_linked", ui_ls.ACTIONS)
        shown = ui_ls.action(self.win, "open_linked", self.link.uid, self.doc.sheets[0].uid)
        self.assertTrue(shown.isVisible())
        self.assertIsNone(ui_ls.action(self.win, "something else"))


class _WindowsOwn(_Window):
    """The stand-in with the real window's own methods for sheets (MainWindow's, read with this object): the names of
    the views, the set's own pages, the navigator's commands."""
    from arqbim.ui.main_window import MainWindow as _Main
    view_label = _Main.view_label
    _sheet_pages = _Main._sheet_pages
    make_drawings = _Main.make_drawings
    drawing_key = _Main.drawing_key
    title_block = _Main.title_block
    sheet_action = _Main.sheet_action
    publish_set = _Main.publish_set                     # (0.672)
    export_sheets = _Main.export_sheets
    _sheet_set_names = _Main._sheet_set_names
    del _Main

    def __init__(self, doc):
        super().__init__(doc)
        self._sheet_drawings = {}


class WithTheSetsOwn(_Base):
    """The set's own sheets and the blocks' in one file, with the window's own code for the set's."""

    def setUp(self):
        super().setUp()
        from arqbim.ifc import catalog
        from arqbim.model import bim
        self.host = Document()
        bim.add_wall(self.host, (0.0, 0.0, 0.0), (5.0, 0.0, 0.0), catalog.BY_KEY["parede_alv_20"])
        ground = sorted(self.host.storeys(), key=lambda s: s[2])[0]
        self.host.make_sheets([("Implantação", [("plan", ground[0])])], "A3", "full")
        self.host.execute(ProjectLinksChange(self.host.project_links, [self.link], "Vincular"))
        self.win = _WindowsOwn(self.host)
        self.ground = ground

    def tearDown(self):
        shown = getattr(self.win, "_linked_sheet_window", None)
        if shown is not None:
            shown.close()
        self.win.deleteLater()
        self.host.discard()
        super().tearDown()

    def test_views_named_by_their_own_project(self):
        block_ground = sorted(self.doc.storeys(), key=lambda s: s[2])[0]
        self.assertIn(self.ground[1], self.win.view_label("plan", self.ground[0]))
        self.assertIn(block_ground[1], self.win.view_label("plan", block_ground[0], self.doc))
        self.assertEqual(self.win.view_label("elevation", "N"), self.win.view_label("elevation", "N", self.doc))

    def test_all_the_sheets_in_one_pdf(self):
        path = os.path.join(self.dir, "conjunto e blocos.pdf")
        self.assertEqual(ui_ls.export(self.win, with_own=True, path=path), path)
        self.assertEqual(pdf.page_count(path), 3)                               # (the set's one, then the block's two)
        pages = ui_ls._all_pages(self.win, ls.chosen(self.host.project_links), True)
        self.assertEqual([p[2]["number"] for p in pages], ["01", "A-01", "A-02"])
        self.assertEqual([p[2]["title"] for p in pages], ["Implantação", "Planta do piso 0", "Alçados"])
        self.assertTrue(all(ls.COMPANY in p[2] for p in pages))
        self.assertEqual(len(pages[2][1]), 2)                                   # (the block's two elevations)

    def test_the_navigators_command_through_the_window(self):
        shown = self.win.sheet_action("open_linked", self.link.uid, self.doc.sheets[0].uid)
        self.assertTrue(shown.isVisible())
        self.assertEqual(shown.text().splitlines()[0], "A-01 Planta do piso 0")
        path = os.path.join(self.dir, "pelo navegador.pdf")
        import unittest.mock as mock
        with mock.patch.object(QtWidgets.QFileDialog, "getSaveFileName", return_value=(path, "")) as asked:
            self.win.sheet_action("export_linked", self.link.uid, None)
        self.assertIn("Bloco A", asked.call_args[0][2])                         # (the file named after the block)
        self.assertEqual(pdf.page_count(path), 2)


class Published(WithTheSetsOwn):
    """(0.672) A sheet set published from the set: its own sheets in it, then the blocks' sheets in a set of that name
    in their own files."""

    def setUp(self):
        super().setUp()
        self.host.sheets[0].sets = ["Licenciamento"]
        self.doc.sheets[1].sets = ["Licenciamento", "Execução"]       # (the block's elevations, as its file has them)

    def tearDown(self):
        self.doc.sheets[1].sets = []
        super().tearDown()

    def test_the_sets_there_are(self):
        self.assertEqual(ls.set_names(self.host), ["Execução", "Licenciamento"])
        self.assertEqual(self.win._sheet_set_names(), ["Execução", "Licenciamento"])
        self.assertEqual([s.name for _l, _d, s in ls.in_set(self.host.project_links, "Licenciamento")], ["Alçados"])
        self.assertEqual(ls.in_set(self.host.project_links, "Outro"), [])
        without = dataclasses.replace(self.link, brings=dict(self.link.brings, sheets=False))
        self.assertEqual(ls.in_set([without], "Licenciamento"), [])

    def test_published_with_the_blocks_sheets(self):
        path = os.path.join(self.dir, "licenciamento.pdf")
        self.assertEqual(ui_ls.publish(self.win, "Licenciamento", path=path), path)
        self.assertEqual(pdf.page_count(path), 2)                               # (the set's, then the block's)
        self.assertIn("Licenciamento", self.win.said[-1][0])
        folder = os.path.join(self.dir, "imagens")
        os.makedirs(folder, exist_ok=True)
        ui_ls.publish(self.win, "Licenciamento", "png", path=folder)
        self.assertEqual(len([f for f in os.listdir(folder) if f.endswith(".png")]), 2)

    def test_through_the_window(self):
        import unittest.mock as mock
        path = os.path.join(self.dir, "pela janela.pdf")
        with mock.patch.object(QtWidgets.QFileDialog, "getSaveFileName", return_value=(path, "")) as asked:
            self.win.publish_set("Execução")                                    # (only the block's sheet is in it)
        self.assertIn("Execução", asked.call_args[0][2])
        self.assertEqual(pdf.page_count(path), 1)
        self.doc.sheets[1].sets = []
        alone = os.path.join(self.dir, "so o conjunto.pdf")
        with mock.patch.object(QtWidgets.QFileDialog, "getSaveFileName", return_value=(alone, "")):
            self.win.publish_set("Licenciamento")                               # (no block's sheet: as always)
        self.assertEqual(pdf.page_count(alone), 1)


class Navigator(_Base):
    def test_a_group_for_each_block_in_the_sheets(self):
        from arqbim.ui import project_tree
        panel = project_tree.ProjectTree(None)
        asked = []
        panel.on_sheet = lambda *args: asked.append(args)
        try:
            panel.state_of = lambda ids, flag: False
            rows = ls.listing([self.link])
            panel.show_project(None, [], {"sheets": [("Implantação", [])], "linked": rows})
            text = panel.text()
            self.assertIn("Bloco A — folhas do bloco (3)", text)
            self.assertIn("A-01 · Planta do piso 0", text)
            self.assertIn("Folhas (1)", text)                                    # (the set's own, counted alone)
            sheet_uid = self.doc.sheets[0].uid
            item = panel.item_for(("linksheet", self.link.uid, sheet_uid))
            self.assertIsNotNone(item)
            self.assertTrue(panel.in_scope(("linksheets", self.link.uid)) or panel.scope != "sheets")
            panel._double_clicked(item, 0)
            panel._clicked(item, 0)                                              # (a click alone: nothing)
            APP.processEvents()
            self.assertEqual(asked, [("open_linked", self.link.uid, sheet_uid)])
            names = [a.text() for a in panel.menu_for(("linksheet", self.link.uid, sheet_uid), item).actions()]
            self.assertEqual(names[0], "Ver a folha")
            self.assertEqual(len(names), 3)
            group = [a.text() for a in panel.menu_for(("linksheets", self.link.uid)).actions()]
            self.assertEqual(len(group), 2)
            every = [a.text() for a in panel.menu_for(("views", "sheets")).actions()]
            self.assertTrue(any("com as dos blocos" in name for name in every))
            # the prefix changed: listed again; no blocks: the set's menu as it was
            other = ls.listing([dataclasses.replace(self.link, prefix="T")])
            panel.show_project(None, [], {"sheets": [("Implantação", [])], "linked": other})
            self.assertIn("T-01 · Planta do piso 0", panel.text())
            panel.show_project(None, [], {"sheets": [("Implantação", [])]})
            self.assertNotIn("folhas do bloco", panel.text())
            every = [a.text() for a in panel.menu_for(("views", "sheets")).actions()]
            self.assertFalse(any("com as dos blocos" in name for name in every))
        finally:
            panel.deleteLater()


class Ticked(_Base):
    def test_the_links_sheets_box(self):
        from arqbim.ui import links_dialog
        host = Document()
        host.execute(ProjectLinksChange(host.project_links, [self.link], "Vincular"))
        dialog = links_dialog.ProjectLinksDialog(None, host)
        try:
            box = dialog.brings_boxes["sheets"]
            self.assertTrue(box.isChecked())
            box.setChecked(False)
            self.assertFalse(host.project_links[0].wants("sheets"))
            self.assertEqual(ls.listing(host.project_links), ())
            self.assertFalse(dialog.brings_boxes["sheets"].isChecked())
            host.undo()
            self.assertTrue(host.project_links[0].wants("sheets"))
            self.assertEqual(len(ls.listing(host.project_links)[0][2]), 3)
            # kept with the set's file
            host.execute(ProjectLinksChange(host.project_links, [dataclasses.replace(
                self.link, brings=dict(self.link.brings, sheets=False))], "Folhas"))
            path = os.path.join(self.dir, "conjunto.ifc")
            host.save(path)
            again = Document()
            again.open(path)
            self.assertFalse(again.project_links[0].wants("sheets"))
            self.assertTrue(again.project_links[0].wants("tables"))
            again.discard()
        finally:
            dialog.deleteLater()
            host.discard()


if __name__ == "__main__":
    unittest.main()
