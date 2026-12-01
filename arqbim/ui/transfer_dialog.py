"""(0.648) Gerenciar ▸ Transferir normas do projeto — the window, as in professional BIM programs: «Copiar de:» (the other projects open,
and a file on disk), the categories with their tick boxes — how many items each has there and how many this
project has already —, Marcar todos / Nenhum, OK. What is done is model/transfer_standards.py's."""

from PySide6 import QtCore, QtWidgets

from ..i18n import t
from ..model import transfer_standards as ts


class TransferDialog(QtWidgets.QDialog):
    def __init__(self, parent, target_name, target, sources, open_file=None):
        """target: the project in front (its Document); sources: [(name, the project)] of the other projects open
        (their parked Documents); open_file(): a file chosen and read — (its name, a transfer_standards.Source), or
        None — for «Ficheiro no disco…»."""
        super().__init__(parent)
        self.setWindowTitle(t("transfer.title"))
        self.target = target
        self.sources = list(sources)
        self._open_file = open_file
        box = QtWidgets.QVBoxLayout(self)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel(t("transfer.from")))
        self.source_box = QtWidgets.QComboBox()
        self.source_box.setMinimumWidth(260)
        row.addWidget(self.source_box, 1)
        self.file_button = QtWidgets.QPushButton(t("transfer.file"))
        self.file_button.clicked.connect(self.choose_file)
        self.file_button.setVisible(open_file is not None)
        row.addWidget(self.file_button)
        box.addLayout(row)
        self.what = QtWidgets.QLabel(t("transfer.what", f=target_name))
        self.what.setWordWrap(True)
        box.addWidget(self.what)
        self.list = QtWidgets.QListWidget()
        self.list.setMinimumSize(420, 300)
        for c in ts.CATEGORIES:
            item = QtWidgets.QListWidgetItem(t("transfer.cat." + c))
            item.setData(QtCore.Qt.ItemDataRole.UserRole, c)
            item.setFlags(item.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(QtCore.Qt.CheckState.Checked)
            self.list.addItem(item)
        box.addWidget(self.list, 1)
        marks = QtWidgets.QHBoxLayout()
        self.all_button = QtWidgets.QPushButton(t("transfer.all"))
        self.none_button = QtWidgets.QPushButton(t("transfer.no"))
        self.all_button.clicked.connect(lambda: self.check_all(True))
        self.none_button.clicked.connect(lambda: self.check_all(False))
        marks.addWidget(self.all_button)
        marks.addWidget(self.none_button)
        marks.addStretch(1)
        box.addLayout(marks)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok |
                                             QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.ok_button = buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok)
        box.addWidget(buttons)
        self._fill_sources()
        self.source_box.currentIndexChanged.connect(lambda _k: self._show_counts())
        self._show_counts()

    # ------------------------------------------------------------ the source

    def _fill_sources(self, current=0):
        blocked = self.source_box.blockSignals(True)
        self.source_box.clear()
        for name, _ifc in self.sources:
            self.source_box.addItem(name)
        self.source_box.setCurrentIndex(max(0, min(current, self.source_box.count() - 1)))
        self.source_box.blockSignals(blocked)

    def choose_file(self):
        """«Ficheiro no disco…»: an IFC read (not opened as a project) — another source, chosen."""
        found = self._open_file() if self._open_file is not None else None
        if found is not None:
            self.add_source(*found)

    def add_source(self, name, ifc):
        self.sources.append((name, ifc))
        self._fill_sources(len(self.sources) - 1)
        self._show_counts()

    def source_project(self):
        """The project chosen to copy from (a Document or a transfer_standards.Source), or None."""
        k = self.source_box.currentIndex()
        return self.sources[k][1] if 0 <= k < len(self.sources) else None

    def source_ifc(self):
        project = self.source_project()
        return ts._ifc(project) if project is not None else None

    def source_name(self):
        k = self.source_box.currentIndex()
        return self.sources[k][0] if 0 <= k < len(self.sources) else ""

    # ------------------------------------------------------------ the categories

    def _show_counts(self):
        src = self.source_project()
        for k in range(self.list.count()):
            item = self.list.item(k)
            c = item.data(QtCore.Qt.ItemDataRole.UserRole)
            name = t("transfer.cat." + c)
            if src is None:
                item.setText(name)
                continue
            found = ts.items(src, c)
            have = ts.existing(self.target, c)
            repeated = sum(it.name in have for it in found)
            if not found:
                item.setText(t("transfer.row_none", name=name))
            elif repeated:
                item.setText(t("transfer.row", name=name, n=len(found), r=repeated))
            else:
                item.setText(t("transfer.row_new", name=name, n=len(found)))
        self.ok_button.setEnabled(src is not None)

    def check_all(self, on):
        state = QtCore.Qt.CheckState.Checked if on else QtCore.Qt.CheckState.Unchecked
        for k in range(self.list.count()):
            self.list.item(k).setCheckState(state)

    def set_checked(self, categories):
        for k in range(self.list.count()):
            item = self.list.item(k)
            item.setCheckState(QtCore.Qt.CheckState.Checked if item.data(QtCore.Qt.ItemDataRole.UserRole) in categories
                               else QtCore.Qt.CheckState.Unchecked)

    def categories(self):
        return {self.list.item(k).data(QtCore.Qt.ItemDataRole.UserRole) for k in range(self.list.count())
                if self.list.item(k).checkState() == QtCore.Qt.CheckState.Checked}

    def rows(self):
        """The categories' lines as written (used by tests)."""
        return [self.list.item(k).text() for k in range(self.list.count())]
