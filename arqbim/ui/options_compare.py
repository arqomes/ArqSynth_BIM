"""(0.643) «Comparar lado a lado» (Gerenciar ▸ Variantes; chapter E, step 2, of docs/PLANO-RECURSOS-EM-FALTA.md): a
set's design options side by side — for each one the view as it is now, drawn with that option shown (the camera,
the style and everything else the same), what it would take to build (its elements, its walls' length, its areas and
volume: model/design_options.compare_rows) and the Verifier's failures on its own elements; and «Aceitar esta opção»
under it (the others are deleted, one undo step).

The pictures are of the view at the time: turned or changed, «Atualizar imagens» draws them again. The view itself is
left as it was (the option shown, the selection)."""

from PySide6 import QtCore, QtGui, QtWidgets

from ..i18n import decimal_sep, t
from ..model import design_options as options_model

WIDTH = 440                         # px: a picture's width with two options (narrower with more)
ROW = 1180                          # px: the pictures' widths together, at the most


class CompareOptions(QtWidgets.QDialog):
    def __init__(self, window, set_name=None):
        super().__init__(window)
        self._win = window                  # (the main window — never «self.window»: QWidget.window() is needed)
        self.setWindowTitle(t("optcmp.title"))
        self.cards = {}                     # option GlobalId -> {"name", "image": QLabel, "numbers", "check", "accept"}
        layout = QtWidgets.QVBoxLayout(self)
        top = QtWidgets.QHBoxLayout()
        top.addWidget(QtWidgets.QLabel(t("optcmp.set")))
        self.sets = QtWidgets.QComboBox()
        names = sorted(options_model.sets(self.doc))
        self.sets.addItems(names)
        if set_name in names:
            self.sets.setCurrentIndex(names.index(set_name))
        self.sets.currentIndexChanged.connect(lambda _i: self.refresh())
        top.addWidget(self.sets)
        top.addStretch(1)
        layout.addLayout(top)
        self.row = QtWidgets.QHBoxLayout()
        layout.addLayout(self.row)
        note = QtWidgets.QLabel(t("optcmp.note"))
        note.setWordWrap(True)
        layout.addWidget(note)
        bottom = QtWidgets.QHBoxLayout()
        self.again = QtWidgets.QPushButton(t("optcmp.again"))
        self.again.clicked.connect(lambda _c=False: self.refresh())
        bottom.addWidget(self.again)
        self.scenes = QtWidgets.QPushButton(t("optcmp.scenes"))    # (0.644: a scene of the presentation an option)
        self.scenes.setToolTip(t("optcmp.scenes_tip"))
        self.scenes.clicked.connect(lambda _c=False: self._scenes())
        bottom.addWidget(self.scenes)
        bottom.addStretch(1)
        close = QtWidgets.QPushButton(t("optcmp.close"))
        close.clicked.connect(self.reject)
        bottom.addWidget(close)
        layout.addLayout(bottom)
        self.refresh()

    @property
    def doc(self):
        return self._win.doc

    def set_name(self):
        return self.sets.currentText() or None

    # ------------------------------------------------------------ shown
    def refresh(self):
        """The cards made again: a picture, the numbers and the check of each option of the set chosen."""
        while self.row.count():
            item = self.row.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        self.cards = {}
        options = options_model.sets(self.doc).get(self.set_name() or "", ())
        if not options:
            return
        lines = {(r["set_name"], r["name"]): r for r in options_model.compare_rows(self.doc)}
        checked = options_model.verification(self.doc)
        width = int(min(WIDTH, ROW / len(options)))
        pictures = self._pictures([g for g, *_r in options], width)
        for guid, name, main, _elements in options:
            # (a plain column on the window's own ground — a white card hid its button, light on the theme's ground)
            card = QtWidgets.QWidget()
            box = QtWidgets.QVBoxLayout(card)
            title = QtWidgets.QLabel(("★ " if main else "") + name + ("  — " + t("optcmp.main") if main else ""))
            font = title.font()
            font.setBold(True)
            font.setPointSizeF(font.pointSizeF() + 1.5)
            title.setFont(font)
            box.addWidget(title)
            image = QtWidgets.QLabel()
            image.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            image.setMinimumWidth(width)
            if pictures.get(guid) is not None:
                image.setPixmap(pictures[guid])
            else:
                image.setText(t("optcmp.no_picture"))
            box.addWidget(image, 1)
            numbers = QtWidgets.QLabel(self._numbers(lines.get((self.set_name(), name))))
            numbers.setWordWrap(True)
            box.addWidget(numbers)
            check = QtWidgets.QLabel(self._check(checked, guid))
            check.setWordWrap(True)
            box.addWidget(check)
            accept = QtWidgets.QPushButton(t("options.accept"))
            accept.setToolTip(t("options.tip.accept"))
            accept.clicked.connect(lambda _c=False, g=guid: self._accept(g))
            box.addWidget(accept)
            self.row.addWidget(card)
            self.cards[guid] = {"name": name, "image": image, "numbers": numbers, "check": check, "accept": accept}

    def _pictures(self, options, width):
        """{option: QPixmap or None} — the view drawn once with each option shown; then as it was."""
        viewport = self._win.viewport
        out = {}
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            for guid in options:
                try:
                    viewport.set_option_hidden(options_model.hidden_for(self.doc, guid))
                    rgba = viewport.render_image(width * 2)             # (drawn at twice the size: sharp when shown)
                    h, w = rgba.shape[:2]
                    image = QtGui.QImage(rgba.tobytes(), w, h, 4 * w, QtGui.QImage.Format.Format_RGBA8888).copy()
                    out[guid] = QtGui.QPixmap.fromImage(image).scaledToWidth(
                        width, QtCore.Qt.TransformationMode.SmoothTransformation)
                except Exception:                           # noqa: BLE001 (no graphics here: the numbers still)
                    out[guid] = None
        finally:
            viewport.set_option_hidden(options_model.hidden(self.doc))
            QtWidgets.QApplication.restoreOverrideCursor()
        return out

    @staticmethod
    def _numbers(line):
        if line is None:
            return ""
        number = lambda v, d=2: "{:.{}f}".format(v, d).replace(".", decimal_sep())      # noqa: E731
        parts = [t("options.n", n=line["count"])]
        if line.get("length"):
            parts.append(t("optcmp.walls", m=number(line["length"])))
        if line.get("area"):
            parts.append("{} m²".format(number(line["area"])))
        if line.get("volume"):
            parts.append("{} m³".format(number(line["volume"], 3)))
        return "  ·  ".join(parts)

    @staticmethod
    def _check(checked, guid):
        if checked is None:
            return t("optcmp.check_none")
        errors, warnings = checked.get(guid, (0, 0))
        if not errors and not warnings:
            return "✓ " + t("optcmp.check_ok")
        return ("✗ " if errors else "⚠ ") + t("optcmp.check_fail", e=errors, w=warnings)

    # ------------------------------------------------------------ acting
    def _scenes(self):
        """«Criar uma cena por opção»: the set's options each a scene of the presentation, with the view's camera."""
        name = self.set_name()
        return self._win.option_scenes(name) if name else []

    def _accept(self, option, ask=True):
        if ask:
            answer = QtWidgets.QMessageBox.question(self, t("options.accept"), t("options.ask_accept"))
            if answer != QtWidgets.QMessageBox.StandardButton.Yes:
                return None
        n = options_model.accept(self.doc, option)
        self._win.edit_option(getattr(self.doc, "active_option", None))
        self._win.message(t("options.info_accept", n=n))
        self.accept()
        return n
