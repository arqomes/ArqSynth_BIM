"""(0.668) Tabelas do conjunto e dos blocos (docs/PLANO-VINCULO-DE-PROJETOS.md, step 3): the set's tables added up
with its linked blocks' — doors, windows, the quantities of material, rooms and areas, walls, slabs… — line by line
with the block of each, added up by type or added up by block; and the tables each block already has in its own
file, as they are there. Read-only: a block's elements are changed in the block's file. Exported as the program's
other tables (XLSX, CSV, JSON).

The numbers are model/link_tables'. A link counts in a table when it brings it («Tabelas», «Ambientes e áreas» in
Projetos vinculados) and is read; those left out are named under the table."""

import os

from PySide6 import QtCore, QtWidgets

from ..i18n import decimal_sep, t
from ..model import link_tables, schedules

NUMERIC = schedules.NUMBERS | schedules.SUMMED | set(schedules.COUNTS) | {"count"}


def category_label(category):
    return t("ltables.cat.materials") if category == link_tables.MATERIALS else t("sched.cat." + category)


def column_label(column, category=None):
    if column == "block":
        return t("ltables.col.block")
    if column == "count" and category == link_tables.MATERIALS:     # (how many elements have the material)
        return t("ltables.col.elements")
    return t("sched.col." + column)


class LinkedTablesDialog(QtWidgets.QDialog):
    def __init__(self, parent, doc, set_name):
        super().__init__(parent)
        self.setWindowTitle(t("ltables.title"))
        self.doc, self.set_name = doc, set_name
        self.on_export = None           # (title, columns or None, headings, rows) -> None: the window writes the file
        self.shown = None               # what the grid shows: (title, columns or None, headings, rows as shown, values)
        layout = QtWidgets.QVBoxLayout(self)
        intro = QtWidgets.QLabel(t("ltables.intro"))
        intro.setWordWrap(True)
        layout.addWidget(intro)
        top = QtWidgets.QHBoxLayout()
        top.addWidget(QtWidgets.QLabel(t("ltables.what")))
        self.what_box = QtWidgets.QComboBox()
        self.what_box.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToContents)
        top.addWidget(self.what_box)
        top.addSpacing(12)
        top.addWidget(QtWidgets.QLabel(t("ltables.mode")))
        self.mode_box = QtWidgets.QComboBox()
        for mode in link_tables.MODES:
            self.mode_box.addItem(t("ltables.mode." + mode), mode)
        self.mode_box.setCurrentIndex(link_tables.MODES.index("types"))
        top.addWidget(self.mode_box)
        top.addStretch(1)
        layout.addLayout(top)
        self.grid = QtWidgets.QTableWidget()
        self.grid.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.grid.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.grid.setAlternatingRowColors(True)
        self.grid.verticalHeader().setVisible(False)
        layout.addWidget(self.grid, 1)
        self.totals_label = QtWidgets.QLabel()
        self.totals_label.setWordWrap(True)
        self.totals_label.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.totals_label)
        self.note = QtWidgets.QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        buttons = QtWidgets.QHBoxLayout()
        self.export_button = QtWidgets.QPushButton(t("ltables.export"))
        self.export_button.clicked.connect(self._export)
        close = QtWidgets.QPushButton(t("elprop.close"))
        close.clicked.connect(self.accept)
        buttons.addWidget(self.export_button)
        buttons.addStretch(1)
        buttons.addWidget(close)
        layout.addLayout(buttons)
        self._fill_list()
        self.what_box.currentIndexChanged.connect(lambda _k: self.refresh())
        self.mode_box.currentIndexChanged.connect(lambda _k: self.refresh())
        self.resize(860, 560)
        self.refresh()

    # ------------------------------------------------------------ what there is

    def _fill_list(self):
        """The tables offered: the added-up ones (how many lines each has), then those made in each block."""
        counts = link_tables.counts(self.doc, self.set_name)
        first = None
        for category in link_tables.CATEGORIES:
            self.what_box.addItem("{} ({})".format(category_label(category), counts[category]), ("sum", category))
            if first is None and counts[category]:
                first = self.what_box.count() - 1
        own = link_tables.own_tables(self.doc)
        if own:
            self.what_box.insertSeparator(self.what_box.count())
        for link, _block, defn in own:
            self.what_box.addItem(t("ltables.own", block=link.name, name=defn.name), ("own", link.uid, defn.uid))
        self.what_box.setCurrentIndex(first or 0)

    def choose(self, what, mode=None):
        """(tests, the window) The table chosen: a category's key, or ("own", link uid, table uid); and how it is
        seen."""
        want = ("sum", what) if isinstance(what, str) else tuple(what)
        for k in range(self.what_box.count()):
            if self.what_box.itemData(k) == want:
                self.what_box.setCurrentIndex(k)
                break
        else:
            return False
        if mode is not None:
            self.mode_box.setCurrentIndex(link_tables.MODES.index(mode))
        self.refresh()
        return True

    def refresh(self):
        what = self.what_box.currentData()
        decimal = decimal_sep()
        if what is None:
            return
        if what[0] == "own":
            self._show_own(what[1], what[2], decimal)
            return
        category, mode = what[1], self.mode_box.currentData()
        self.mode_box.setEnabled(True)
        columns, lines = link_tables.table(self.doc, category, mode, self.set_name)
        headings = [column_label(c, category) for c in columns]
        shown = link_tables.texts(columns, lines, decimal)
        self._fill(headings, shown, [c in NUMERIC for c in columns])
        sums = link_tables.totals(columns, lines, category)
        self.totals_label.setText(t("ltables.total", t="   ".join(
            "{}: {}".format(column_label(c, category), schedules.text_of(c, v, decimal)) for c, v in sums.items()))
            if sums else t("ltables.empty"))
        blocks = len(link_tables.sources(self.doc, category, self.set_name)) - 1
        note = t("ltables.counted", n=blocks)
        out = link_tables.left_out(self.doc, category)
        if out:
            note += "  " + t("ltables.left_out", f=", ".join(out),
                             w=t("links.brings." + link_tables.brings_key(category)))
        self.note.setText(note)
        title = "{} — {}".format(category_label(category), t("ltables.mode." + mode))
        self.shown = (title, list(columns), headings, shown, link_tables.values(columns, lines))
        self.export_button.setEnabled(bool(lines))

    def _show_own(self, link_uid, table_uid, decimal):
        self.mode_box.setEnabled(False)
        found = next(((link, block, defn) for link, block, defn in link_tables.own_tables(self.doc)
                      if link.uid == link_uid and defn.uid == table_uid), None)
        made = link_tables.own_table(found[1], found[2], column_label, decimal) if found is not None else None
        if made is None:
            self._fill([], [], [])
            self.totals_label.setText(t("ltables.empty"))
            self.note.setText("")
            self.shown = None
            self.export_button.setEnabled(False)
            return
        title, headings, rows, sums = made
        self._fill(headings, rows, [False] * len(headings))
        self.totals_label.setText(t("ltables.total", t=sums) if sums else "")
        self.note.setText(t("ltables.own_note", block=found[0].name))
        self.shown = ("{} — {}".format(found[0].name, title), None, list(headings), rows, rows)
        self.export_button.setEnabled(bool(rows))

    def _fill(self, headings, rows, numeric):
        self.grid.clear()
        self.grid.setColumnCount(len(headings))
        self.grid.setRowCount(len(rows))
        self.grid.setHorizontalHeaderLabels(list(headings))
        right = QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter
        for r, row in enumerate(rows):
            for c, text in enumerate(row):
                item = QtWidgets.QTableWidgetItem(str(text))
                if c < len(numeric) and numeric[c]:
                    item.setTextAlignment(right)
                self.grid.setItem(r, c, item)
        self.grid.resizeColumnsToContents()

    def text(self):
        """(tests) What the grid shows: its headings, then a line per row, cells joined by « | »."""
        heads = [self.grid.horizontalHeaderItem(c).text() for c in range(self.grid.columnCount())]
        lines = [" | ".join(heads)]
        for r in range(self.grid.rowCount()):
            lines.append(" | ".join(self.grid.item(r, c).text() for c in range(self.grid.columnCount())))
        return "\n".join(lines)

    def _export(self):
        if self.shown is not None and self.on_export is not None:
            title, columns, headings, _shown, values = self.shown
            self.on_export(title, columns, headings, values)


def set_name_of(doc):
    """What the set's own lines say in the «Bloco» column: the set's file's name, «Conjunto» while it has none."""
    return os.path.splitext(os.path.basename(doc.path))[0] if doc.path else t("ltables.set")


def export(window, title, columns, headings, rows, path=None):
    """A table shown written as the program's other tables: asked where (XLSX, CSV, JSON). Returns the path."""
    doc = window.doc
    if path is None:
        from .main_window import _documents_dir
        base = os.path.splitext(doc.path)[0] if doc.path else os.path.join(_documents_dir(), "tabela")
        path = window._table_path(t("sched.export"), "{} - {}.xlsx".format(base, title.replace(":", "")))
        if path is None:
            return None
    if not window._write_table(path, headings, rows, title, columns):
        return None
    window.message(t("info.schedule_exported", f=os.path.basename(path)))
    return path


def show(window):
    """Inserir ▸ Vincular ▸ Tabelas dos blocos…: the dialog (kept in window._linked_tables_dialog while open)."""
    dialog = LinkedTablesDialog(window, window.doc, set_name_of(window.doc))
    dialog.on_export = lambda title, columns, headings, rows: export(window, title, columns, headings, rows)
    window._linked_tables_dialog = dialog
    dialog.exec()
    window._linked_tables_dialog = None
    return dialog
