"""(0.668) The linked blocks' tables seen from the set (model/link_tables.py, ui/link_tables.py): the set's lines added
to its blocks', each saying its block; added up by type and by block; the quantities of material from the elements'
layers; the rooms and their areas; a link that does not bring its tables or its rooms left out (and said so); the
tables made in a block's own file; the dialog and what it exports. The real window: gui_smoke's linked_tables_flow."""

import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "/tmp"), "arqbim_test_cache"))

import numpy as np  # noqa: E402
from PySide6 import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim  # noqa: E402
from arqbim.model import link_tables as lt  # noqa: E402
from arqbim.model import project_links as pl  # noqa: E402
from arqbim.model import schedules  # noqa: E402
from arqbim.model.document import Document, ProjectLinksChange  # noqa: E402
from arqbim.ui import link_tables as ui_lt  # noqa: E402
from arqbim.ui import links_dialog  # noqa: E402

HOUSE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "exemplos", "casa_exemplo.ifc")
SET = "Conjunto"


def tearDownModule():
    for widget in QtWidgets.QApplication.topLevelWidgets():
        widget.close()
        widget.deleteLater()
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete.value)


def make_block(folder, name="blocoA"):
    """A block's file: the example house (4 walls, 2 doors, 4 windows, a slab), a room in it («Sala») and a table of
    its own («Paredes do bloco»)."""
    doc = Document()
    doc.open(HOUSE)
    bim.add_room(doc, (3.0, 2.0), "Sala")
    defn = schedules.ScheduleDef(name="Paredes do bloco", category="walls", fields=["name", "length"])
    doc.execute(schedules.SetScheduleDefs([], [defn], "Tabela"))
    path = os.path.join(folder, name + ".ifc")
    doc.save(path)
    doc.discard()
    return path


def read(path):
    opened, stamp = pl.read(path)
    return pl.adopt(path, opened, stamp)


def set_with(block, *links):
    """A set — a wall of its own — with links to the block's file."""
    doc = Document()
    doc.new()
    bim.add_wall(doc, np.array((0.0, -5.0, 0.0)), np.array((10.0, -5.0, 0.0)), catalog.BY_KEY["parede_alv_20"])
    doc.execute(ProjectLinksChange(doc.project_links, list(links), "vincular"))
    return doc


class _Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp()
        cls.block = make_block(cls.dir)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir, ignore_errors=True)

    def setUp(self):
        self.read, _old = read(self.block)
        self.a = pl.ProjectLink("Bloco A", self.block, prefix="A")
        self.b = pl.ProjectLink("Bloco B", self.block, (30.0, 0.0, 0.0), 90.0, prefix="B")
        self.doc = set_with(self.block, self.a, self.b)

    def tearDown(self):
        self.doc.discard()
        for doc in pl.forget_unused([]):
            doc.discard()

    def by(self, lines, key):
        return {line[key]: line for line in lines}


class AddedUp(_Base):
    def test_every_line_says_its_block(self):
        columns, lines = lt.table(self.doc, "doors", "rows", SET)
        self.assertEqual(columns[0], "block")
        self.assertEqual(columns[1:], tuple(schedules.CATEGORIES["doors"][1]))
        self.assertEqual([line["block"] for line in lines], ["Bloco A"] * 2 + ["Bloco B"] * 2)   # (the set: no doors)
        shown = lt.texts(columns, lines)
        self.assertEqual(shown[0][0], "Bloco A")
        self.assertIn("0,80 m", shown[0])

    def test_the_sets_own_lines_come_first(self):
        _columns, lines = lt.table(self.doc, "walls", "rows", SET)
        self.assertEqual([line["block"] for line in lines], [SET] + ["Bloco A"] * 4 + ["Bloco B"] * 4)

    def test_by_type_adds_the_blocks_together(self):
        columns, lines = lt.table(self.doc, "doors", "types", SET)
        self.assertEqual(columns, ("type", "count"))
        self.assertEqual({line["type"]: line["count"] for line in lines}, {"Porta 80×210": 2, "Porta 90×210": 2})
        columns, lines = lt.table(self.doc, "windows", "types", SET)
        self.assertEqual(lt.totals(columns, lines), {"count": 8})

    def test_by_block(self):
        columns, lines = lt.table(self.doc, "walls", "blocks", SET)
        self.assertEqual(columns, ("block", "count", "length", "area", "volume"))
        self.assertEqual([(line["block"], line["count"]) for line in lines],
                         [(SET, 1), ("Bloco A", 4), ("Bloco B", 4)])
        got = self.by(lines, "block")
        self.assertAlmostEqual(got[SET]["length"], 10.0, places=3)
        self.assertAlmostEqual(got["Bloco A"]["length"], 19.2, places=3)
        self.assertAlmostEqual(got["Bloco A"]["length"], got["Bloco B"]["length"], places=6)
        self.assertAlmostEqual(lt.totals(columns, lines)["length"], 48.4, places=3)

    def test_what_is_empty_is_empty(self):
        columns, lines = lt.table(self.doc, "roofs", "types", SET)
        self.assertEqual(lines, [])
        self.assertEqual(lt.totals(columns, lines), {})
        self.assertEqual(lt.counts(self.doc, SET)["doors"], 4)
        self.assertEqual(lt.counts(self.doc, SET)["roofs"], 0)


class Materials(_Base):
    def test_a_blocks_materials_from_its_layers(self):
        rows = self.by(lt.material_rows(self.read), "material")
        self.assertEqual(sorted(rows), ["Bloco cerâmico", "Concreto", "Reboco"])
        walls = sum(r["volume"] for r in schedules.rows(self.read, "walls"))
        # a wall's volume is its layers': block and the plaster of both faces
        self.assertAlmostEqual(rows["Bloco cerâmico"]["volume"] + rows["Reboco"]["volume"], walls, places=4)
        self.assertAlmostEqual(rows["Reboco"]["area"], 2 * rows["Bloco cerâmico"]["area"], places=4)
        self.assertEqual((rows["Bloco cerâmico"]["count"], rows["Reboco"]["count"], rows["Concreto"]["count"]),
                         (4, 4, 1))
        slab = sum(r["volume"] for r in schedules.rows(self.read, "slabs"))
        self.assertAlmostEqual(rows["Concreto"]["volume"], slab, places=4)

    def test_added_up_by_material_and_by_block(self):
        one = self.by(lt.material_rows(self.read), "material")
        own = self.by(lt.material_rows(self.doc), "material")
        columns, lines = lt.table(self.doc, lt.MATERIALS, "types", SET)
        self.assertEqual(columns, ("material", "count", "area", "volume"))
        got = self.by(lines, "material")
        self.assertAlmostEqual(got["Concreto"]["volume"], 2 * one["Concreto"]["volume"], places=4)
        self.assertEqual(got["Bloco cerâmico"]["count"], 2 * 4 + own["Bloco cerâmico"]["count"])
        self.assertAlmostEqual(got["Bloco cerâmico"]["volume"],
                               2 * one["Bloco cerâmico"]["volume"] + own["Bloco cerâmico"]["volume"], places=4)
        self.assertEqual(lt.totals(columns, lines, lt.MATERIALS), {"volume": sum(g["volume"] for g in lines)})
        columns, lines = lt.table(self.doc, lt.MATERIALS, "blocks", SET)
        self.assertEqual(columns, ("block", "volume"))          # (m² and elements of different materials: not added)
        self.assertEqual([line["block"] for line in lines], [SET, "Bloco A", "Bloco B"])
        self.assertAlmostEqual(self.by(lines, "block")["Bloco A"]["volume"], sum(r["volume"] for r in one.values()),
                               places=4)

    def test_line_by_line_a_material_a_block(self):
        columns, lines = lt.table(self.doc, lt.MATERIALS, "rows", SET)
        self.assertEqual(columns, ("block", "material", "count", "area", "volume"))
        self.assertEqual(sorted({line["block"] for line in lines}), ["Bloco A", "Bloco B", SET])
        self.assertIn("m³", lt.texts(columns, lines)[0][-1])


class Rooms(_Base):
    def test_the_areas_of_the_blocks_rooms(self):
        area = schedules.rows(self.read, "rooms")[0]["area"]
        self.assertGreater(area, 10.0)
        columns, lines = lt.table(self.doc, "rooms", "blocks", SET)
        self.assertEqual(columns, ("block", "count", "area"))
        self.assertEqual([(line["block"], line["count"]) for line in lines], [("Bloco A", 1), ("Bloco B", 1)])
        self.assertAlmostEqual(lt.totals(columns, lines)["area"], 2 * area, places=4)
        columns, lines = lt.table(self.doc, "rooms", "types", SET)             # (by the room's name)
        self.assertEqual(columns, ("name", "count", "area"))
        self.assertEqual([(line["name"], line["count"]) for line in lines], [("Sala", 2)])
        columns, lines = lt.table(self.doc, "rooms", "rows", SET)
        self.assertEqual([(line["block"], line["name"]) for line in lines], [("Bloco A", "Sala"), ("Bloco B", "Sala")])

    def test_a_link_that_does_not_bring_its_rooms(self):
        self.b.brings["rooms"] = False
        _columns, lines = lt.table(self.doc, "rooms", "blocks", SET)
        self.assertEqual([line["block"] for line in lines], ["Bloco A"])
        self.assertEqual(lt.left_out(self.doc, "rooms"), ["Bloco B"])
        self.assertEqual(lt.left_out(self.doc, "doors"), [])                   # (its tables still come)
        _columns, lines = lt.table(self.doc, "doors", "blocks", SET)
        self.assertEqual([line["block"] for line in lines], ["Bloco A", "Bloco B"])


class Chosen(_Base):
    def test_a_link_that_does_not_bring_its_tables(self):
        self.a.brings["tables"] = False
        _columns, lines = lt.table(self.doc, "doors", "blocks", SET)
        self.assertEqual([(line["block"], line["count"]) for line in lines], [("Bloco B", 2)])
        self.assertEqual(lt.left_out(self.doc, "doors"), ["Bloco A"])
        self.assertEqual(lt.left_out(self.doc, lt.MATERIALS), ["Bloco A"])
        self.assertEqual(lt.left_out(self.doc, "rooms"), [])                   # (its rooms still come)
        self.assertEqual([link.name for link, _block, _defn in lt.own_tables(self.doc)], ["Bloco B"])

    def test_a_block_whose_file_is_gone(self):
        gone = pl.ProjectLink("Bloco C", os.path.join(self.dir, "nao_existe.ifc"), prefix="C")
        self.doc.execute(ProjectLinksChange(self.doc.project_links, [self.a, gone], "vincular"))
        _columns, lines = lt.table(self.doc, "doors", "blocks", SET)
        self.assertEqual([line["block"] for line in lines], ["Bloco A"])
        self.assertEqual(lt.left_out(self.doc, "doors"), ["Bloco C"])

    def test_a_set_without_links_is_its_own_table(self):
        self.doc.execute(ProjectLinksChange(self.doc.project_links, [], "desvincular"))
        columns, lines = lt.table(self.doc, "walls", "rows", SET)
        self.assertEqual([line["block"] for line in lines], [SET])
        self.assertEqual(lt.own_tables(self.doc), [])

    def test_the_boxes_of_the_dialog(self):
        dialog = links_dialog.ProjectLinksDialog(None, self.doc)
        self.assertEqual(tuple(dialog.brings_boxes), ("sheets", "tables", "rooms"))
        self.assertTrue(all(box.isChecked() for box in dialog.brings_boxes.values()))
        dialog.brings_boxes["tables"].setChecked(False)
        first = self.doc.project_links[0]
        self.assertEqual((first.wants("tables"), first.wants("rooms"), first.wants("sheets")), (False, True, True))
        self.assertEqual(lt.left_out(self.doc, "doors"), ["Bloco A"])
        self.doc.undo()
        self.assertTrue(self.doc.project_links[0].wants("tables"))
        dialog.close()


class OwnTables(_Base):
    def test_the_tables_made_in_each_block(self):
        own = lt.own_tables(self.doc)
        self.assertEqual([(link.name, defn.name) for link, _block, defn in own],
                         [("Bloco A", "Paredes do bloco"), ("Bloco B", "Paredes do bloco")])
        link, block, defn = own[0]
        title, headings, rows, _sums = lt.own_table(block, defn, lambda c: c)
        self.assertEqual((title, list(headings)), ("Paredes do bloco", ["name", "length"]))
        self.assertEqual(len(rows), 4)


class Dialog(_Base):
    def setUp(self):
        super().setUp()
        self.dialog = ui_lt.LinkedTablesDialog(None, self.doc, SET)
        self.sent = []
        self.dialog.on_export = lambda *args: self.sent.append(args)

    def tearDown(self):
        self.dialog.close()
        super().tearDown()

    def items(self):
        return [self.dialog.what_box.itemText(k) for k in range(self.dialog.what_box.count())]

    def test_what_it_lists(self):
        items = self.items()
        self.assertEqual(items[:4], ["Portas (4)", "Janelas (8)", "Materiais: quantidades (8)",       # (3 a block, the set's wall: 2)
                                     "Ambientes: quadro de áreas (2)"])
        self.assertIn("Bloco A · Paredes do bloco (tabela do bloco)", items)
        self.assertIn("Bloco B · Paredes do bloco (tabela do bloco)", items)
        self.assertEqual(self.dialog.what_box.currentData(), ("sum", "doors"))     # (the first with lines)
        self.assertEqual(self.dialog.mode_box.currentData(), "types")

    def test_added_up_by_block(self):
        self.assertTrue(self.dialog.choose("walls", "blocks"))
        lines = self.dialog.text().splitlines()
        self.assertEqual(lines[0], "Bloco | Quantidade | Comprimento | Área | Volume")
        self.assertEqual([line.split(" | ")[:3] for line in lines[1:]],
                         [[SET, "1", "10,00 m"], ["Bloco A", "4", "19,20 m"], ["Bloco B", "4", "19,20 m"]])
        self.assertIn("Quantidade: 9", self.dialog.totals_label.text())
        self.assertIn("Comprimento: 48,40 m", self.dialog.totals_label.text())
        self.assertIn("2 bloco(s)", self.dialog.note.text())
        self.assertNotIn("Fora desta conta", self.dialog.note.text())

    def test_says_who_is_left_out(self):
        self.b.brings["rooms"] = False
        self.dialog.choose("rooms", "blocks")
        self.assertIn("Fora desta conta: Bloco B", self.dialog.note.text())
        self.assertIn("«Ambientes e áreas»", self.dialog.note.text())
        self.assertEqual(self.dialog.text().splitlines()[1].split(" | ")[:2], ["Bloco A", "1"])

    def test_an_empty_table_says_so(self):
        self.dialog.choose("roofs", "types")
        self.assertEqual(self.dialog.grid.rowCount(), 0)
        self.assertIn("Sem linhas", self.dialog.totals_label.text())
        self.assertFalse(self.dialog.export_button.isEnabled())

    def test_a_blocks_own_table(self):
        link, _block, defn = lt.own_tables(self.doc)[0]
        self.assertTrue(self.dialog.choose(("own", link.uid, defn.uid)))
        self.assertFalse(self.dialog.mode_box.isEnabled())
        lines = self.dialog.text().splitlines()
        self.assertEqual(lines[0], "Nome | Comprimento")
        self.assertEqual(len(lines), 5)
        self.assertIn("«Bloco A»", self.dialog.note.text())
        self.dialog.choose("doors")
        self.assertTrue(self.dialog.mode_box.isEnabled())

    def test_what_it_exports(self):
        self.dialog.choose(lt.MATERIALS, "types")
        self.dialog.export_button.click()
        (title, columns, headings, rows), = self.sent
        self.assertEqual(title, "Materiais: quantidades — Somado por tipo")
        self.assertEqual(columns, ["material", "count", "area", "volume"])
        self.assertEqual(headings, ["Material", "Elementos", "Área", "Volume"])
        self.assertEqual(sorted(row[0] for row in rows), ["Bloco cerâmico", "Concreto", "Reboco"])
        self.assertTrue(all(isinstance(row[3], float) for row in rows))       # (numbers, for another program)
        path = os.path.join(self.dir, "materiais.json")
        schedules.write_table(path, headings, rows, ",", title, columns, "Conjunto")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["formato"], "arqsynth-tabela")
        self.assertEqual([c["unidade"] for c in data["colunas"]], ["", "un", "m2", "m3"])
        self.assertEqual(len(data["linhas"]), 3)
        self.assertAlmostEqual(data["totais"]["volume"], sum(row[3] for row in rows), places=4)
        book = os.path.join(self.dir, "materiais.xlsx")
        schedules.write_table(book, headings, rows, ",", title, columns, "Conjunto")
        self.assertGreater(os.path.getsize(book), 1000)


class OnASheet(_Base):
    """(0.671) A table of the set with its blocks put on one of its sheets: a view of kind "schedule" whose ref says
    which table and how it is seen; made again whenever the sheet is drawn."""

    def test_the_refs(self):
        self.assertEqual(lt.sheet_ref("doors", "types"), "links:sum:doors:types")
        self.assertEqual(lt.parse_ref("links:sum:doors:types"), ("sum", "doors", "types"))
        self.assertEqual(lt.parse_ref(lt.sheet_ref(("own", "L1", "T1"))), ("own", "L1", "T1"))
        for bad in ("doors", "def:abc", "links:sum:nada:types", "links:sum:doors:nada", "links:own:x"):
            self.assertIsNone(lt.parse_ref(bad))

    def test_an_added_up_table_on_a_sheet(self):
        title, headings, rows, total = lt.sheet_table(self.doc, lt.sheet_ref("walls", "blocks"))
        self.assertEqual(title, "Paredes — conjunto e blocos, Somado por bloco")
        self.assertEqual(headings, ["Bloco", "Quantidade", "Comprimento", "Área", "Volume"])
        self.assertEqual([row[:2] for row in rows], [["Conjunto", "1"], ["Bloco A", "4"], ["Bloco B", "4"]])
        self.assertIn("Comprimento: 48,40 m", total)

    def test_a_blocks_own_table_on_a_sheet(self):
        link, _block, defn = lt.own_tables(self.doc)[0]
        title, headings, rows, _total = lt.sheet_table(self.doc, lt.sheet_ref(("own", link.uid, defn.uid)))
        self.assertEqual(title, "Bloco A · Paredes do bloco (tabela do bloco)")
        self.assertEqual(list(headings), ["Nome", "Comprimento"])
        self.assertEqual(len(rows), 4)
        self.assertIsNone(lt.sheet_table(self.doc, lt.sheet_ref(("own", "gone", defn.uid))))

    def test_drawn_on_the_sheet_and_put_by_the_dialog(self):
        from arqbim.model import drawings
        dialog = ui_lt.LinkedTablesDialog(None, self.doc, SET)
        dialog.choose("doors", "types")
        placed = dialog.to_sheet(None)                       # (a new sheet)
        self.assertIsNotNone(placed)
        sheet = self.doc.sheets[placed[0]]
        view = sheet.views[placed[1]]
        self.assertEqual((view.kind, view.ref), ("schedule", "links:sum:doors:types"))
        self.assertIn("posta na folha", dialog.note.text())
        made = drawings.of_view(self.doc, view.kind, view.ref, "")
        self.assertEqual(made.header, ["Tipo", "Quantidade"])
        self.assertEqual(sorted(row[0] for row in made.rows), ["Porta 80×210", "Porta 90×210"])
        self.b.visible = True
        self.b.brings["tables"] = False                       # (the sheet follows what the block brings)
        made = drawings.of_view(self.doc, view.kind, view.ref, "")
        self.assertEqual(sorted(row[1] for row in made.rows), ["1", "1"])
        self.assertEqual(dialog.to_sheet(placed[0]), placed)   # (not put twice)
        dialog.close()

    def test_in_the_tables_panel(self):
        from arqbim.ui.tables_panel import TablesPanel
        panel = TablesPanel(None)
        asked = []
        panel.on_links = asked.append
        panel.on_open = lambda ref: self.fail("opened as a project's table: " + ref)
        panel.show_document(self.doc)
        text = panel.text()
        self.assertIn("Conjunto e blocos vinculados (2)\n  Portas\n  Janelas\n  Materiais: quantidades", text)
        item = panel.item_for("links:sum:doors:types")
        panel.tree.setCurrentItem(item)
        self.assertFalse(panel.export_button.isEnabled())       # (exported from its own window)
        panel._open(item)
        self.assertEqual(asked, ["links:sum:doors:types"])
        alone = Document()
        alone.new()
        panel.show_document(alone)
        self.assertNotIn("Conjunto e blocos", panel.text())
        alone.discard()
        panel.close()

    def test_the_dialog_opened_on_a_table(self):
        class Window(QtWidgets.QWidget):
            pass

        window = Window()
        window.doc = self.doc
        seen = {}
        QtCore.QTimer.singleShot(0, lambda: (seen.update(what=window._linked_tables_dialog.what_box.currentData(),
                                                          mode=window._linked_tables_dialog.mode_box.currentData()),
                                             window._linked_tables_dialog.accept()))
        ui_lt.show(window, "links:sum:walls:blocks")
        self.assertEqual(seen, {"what": ("sum", "walls"), "mode": "blocks"})
        window.close()


class Exported(_Base):
    """ui_lt.export with a stand-in window that borrows the real window's writer."""

    def test_written_through_the_window(self):
        from arqbim.ui.main_window import MainWindow

        class Window(QtWidgets.QWidget):
            _write_table = MainWindow._write_table

            def __init__(self, doc):
                super().__init__()
                self.doc, self.said = doc, []

            def message(self, text):
                self.said.append(text)

        window = Window(self.doc)
        columns, lines = lt.table(self.doc, "doors", "types", SET)
        path = os.path.join(self.dir, "portas.csv")
        got = ui_lt.export(window, "Portas — Somado por tipo", list(columns),
                           [ui_lt.column_label(c) for c in columns], lt.values(columns, lines), path=path)
        self.assertEqual(got, path)
        with open(path, encoding="utf-8-sig") as f:
            text = f.read().splitlines()
        self.assertEqual(text[0], "Tipo;Quantidade")
        self.assertEqual(sorted(text[1:]), ["Porta 80×210;2", "Porta 90×210;2"])
        self.assertIn("portas.csv", window.said[-1])
        window.close()


if __name__ == "__main__":
    unittest.main()
