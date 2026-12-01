"""(0.615) The «Variantes» panel (Gerenciar ▸ Variantes; chapter E of docs/PLANO-RECURSOS-EM-FALTA.md): the project's
design options as in professional BIM programs — each set with its options, the main one marked ★, the one being edited in bold — and what
to do with them, in plain buttons:

- Novo conjunto…: a set («Cozinha») with its options A and B; what is selected goes in A, the main one;
- Nova opção: one more in the set chosen;
- Editar esta opção / Terminar: while an option is edited it is shown instead of its set's main one and what is drawn
  goes in it (the footer says so);
- Pôr a seleção nesta opção / Tirar a seleção das opções;
- Tornar principal: the one every view shows;
- Aceitar esta opção: it stays, the set's other options are deleted;
- (0.643) Comparar lado a lado…: the set's options each in a picture of the view, with their numbers and their check
  (ui/options_compare.py).

Every change is one undo step (model/design_options.py)."""

from PySide6 import QtCore, QtWidgets

from ..i18n import t
from ..model import design_options as options_model

GUID = QtCore.Qt.ItemDataRole.UserRole


class OptionsPanel(QtWidgets.QDockWidget):
    def __init__(self, window):
        super().__init__(t("options.title"), window)
        self.setObjectName("options_panel")
        self._win = window                  # (the main window — never «self.window»: QWidget.window() is needed)
        body = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(body)
        hint = QtWidgets.QLabel(t("options.hint"))
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.currentItemChanged.connect(lambda *_a: self._buttons())
        self.tree.itemDoubleClicked.connect(lambda item, _c: self._edit())
        layout.addWidget(self.tree, 1)
        grid = QtWidgets.QGridLayout()
        self.buttons = {}
        for k, (key, fn) in enumerate((("new_set", self._new_set), ("new_option", self._new_option),
                                       ("edit", self._edit), ("finish", self._finish),
                                       ("put", self._put), ("take_out", self._take_out),
                                       ("main", self._main), ("accept", self._accept),
                                       ("compare", self._compare))):               # (0.643: side by side)
            button = QtWidgets.QPushButton(t("options." + key))
            button.setToolTip(t("options.tip." + key))
            button.clicked.connect(lambda _c=False, f=fn: f())
            grid.addWidget(button, k // 2, k % 2)
            self.buttons[key] = button
        layout.addLayout(grid)
        self.setWidget(body)

    # ------------------------------------------------------------ shown
    @property
    def doc(self):
        return self._win.doc

    def refresh(self):
        keep = self.current()
        self.tree.clear()
        active = getattr(self.doc, "active_option", None)
        current = None
        for name, opts in sorted(options_model.sets(self.doc).items()):
            top = QtWidgets.QTreeWidgetItem([name])
            top.setData(0, GUID, ("set", name))
            font = top.font(0)
            font.setBold(True)
            top.setFont(0, font)
            self.tree.addTopLevelItem(top)
            for guid, option, main, elements in opts:
                text = "{}{}  ({})".format("★ " if main else "", option, t("options.n", n=len(elements)))
                if guid == active:
                    text += "  — " + t("options.editing")
                leaf = QtWidgets.QTreeWidgetItem([text])
                leaf.setData(0, GUID, ("option", guid))
                if guid == active:
                    f = leaf.font(0)
                    f.setBold(True)
                    leaf.setFont(0, f)
                top.addChild(leaf)
                if keep == ("option", guid):
                    current = leaf
            top.setExpanded(True)
        if current is not None:
            self.tree.setCurrentItem(current)
        self._buttons()

    def current(self):
        item = self.tree.currentItem()
        return item.data(0, GUID) if item is not None else None

    def _option(self):
        found = self.current()
        return found[1] if found and found[0] == "option" else None

    def _set_name(self):
        found = self.current()
        if not found:
            return None
        if found[0] == "set":
            return found[1]
        return options_model.set_of_option(self.doc, found[1])

    def _selection(self):
        return [i for i in self._win.viewport.selection if self.doc.get(i) is not None and self.doc.get(i).is_bim]

    def _buttons(self):
        option = self._option()
        editing = getattr(self.doc, "active_option", None)
        self.buttons["new_option"].setEnabled(self._set_name() is not None)
        self.buttons["compare"].setEnabled(bool(options_model.sets(self.doc)))
        for key in ("edit", "main", "accept"):
            self.buttons[key].setEnabled(option is not None)
        self.buttons["put"].setEnabled(option is not None)
        self.buttons["finish"].setEnabled(editing is not None)

    # ------------------------------------------------------------ acting
    def _new_set(self):
        name, ok = QtWidgets.QInputDialog.getText(self, t("options.new_set"), t("options.ask_set"),
                                                  text=t("options.default_set"))
        if not ok or not name.strip():
            return
        try:
            options_model.new_set(self.doc, name.strip(), elements=self._selection())
        except ValueError:
            self._win.message(t("options.err_set"), warning=True)
            return
        self._win.message(t("options.info_set", name=name.strip()))
        self.refresh()

    def _new_option(self):
        set_name = self._set_name()
        if set_name is None:
            return
        count = len(options_model.sets(self.doc).get(set_name, ()))
        name, ok = QtWidgets.QInputDialog.getText(self, t("options.new_option"), t("options.ask_option"),
                                                  text=chr(ord("A") + count) if count < 26 else "")
        if ok and name.strip():
            options_model.new_option(self.doc, set_name, name.strip())
            self.refresh()

    def _edit(self):
        option = self._option()
        if option is not None:
            self._win.edit_option(option)

    def _finish(self):
        self._win.edit_option(None)

    def _put(self):
        option, chosen = self._option(), self._selection()
        if option is None:
            return
        if not chosen:
            self._win.message(t("info.select_first"), warning=True)
            return
        options_model.put_in(self.doc, chosen, option)
        self.refresh()

    def _take_out(self):
        chosen = self._selection()
        if chosen:
            options_model.take_out(self.doc, chosen)
            self.refresh()

    def _main(self):
        option = self._option()
        if option is not None:
            options_model.make_main(self.doc, option)
            self.refresh()

    def _compare(self):
        self._win.compare_options(self._set_name())
        self.refresh()

    def _accept(self):
        option = self._option()
        if option is None:
            return
        answer = QtWidgets.QMessageBox.question(self, t("options.accept"), t("options.ask_accept"))
        if answer != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        n = options_model.accept(self.doc, option)
        self._win.edit_option(getattr(self.doc, "active_option", None))
        self._win.message(t("options.info_accept", n=n))
        self.refresh()


def dock(window):
    """In the right column as a tab with the Properties (not under them: the column is not made taller — the window
    does not grow, the gui_smoke's «janela_nao_cresce»)."""
    panel = OptionsPanel(window)
    window.addDockWidget(QtCore.Qt.DockWidgetArea.RightDockWidgetArea, panel)
    props = getattr(window, "props", None)
    if props is not None:
        window.tabifyDockWidget(props, panel)
    panel.hide()
    return panel
