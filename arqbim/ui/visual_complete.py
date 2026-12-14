"""(0.719) «Completar ficha» — pedido AutoVisualSchedule §6 and §15: what the model does not say about a component (its
finish, colour, maker, reference, price, edges, tolerances, fixings, notes) typed by hand for its code, each field
beside what the model gives (greyed: «do modelo: …», or «por definir»). Kept by the code, so every equal piece and
every map showing it take it; one undo step for all the fields changed. An empty field gives the model's value back."""

from PySide6 import QtCore, QtWidgets

from ..core.visual import fields as fl
from ..i18n import t
from . import theme

LONG = ("notes", "tolerances", "fixings")     # (several lines)


class CompleteCardDialog(QtWidgets.QDialog):
    """The fields of a ficha typed by hand. `given`: {field: (text, origin)} as the map shows it now; `typed`:
    {field: text} entered before. `changes()` after OK: {field: text} of the fields changed («» = back to the
    model)."""

    def __init__(self, parent, code, title, given, typed, extra=()):
        super().__init__(parent)
        self.setWindowTitle(t("vis.complete.title", code=code))
        self.setObjectName("visualComplete")
        self.typed = dict(typed or {})
        self.edits = {}
        outer = QtWidgets.QVBoxLayout(self)
        head = QtWidgets.QLabel("<b>{}</b> — {}".format(code, title))
        head.setWordWrap(True)
        outer.addWidget(head)
        about = QtWidgets.QLabel(t("vis.complete.about"))
        about.setWordWrap(True)
        about.setStyleSheet("color: {};".format(theme.colour("muted")))
        outer.addWidget(about)
        form = QtWidgets.QFormLayout()
        form.setFieldGrowthPolicy(QtWidgets.QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        for key in fl.MANUAL:
            text, origin = (given or {}).get(key, ("", "missing"))
            if origin in ("model", "computed", "documentation") and text and text != "—":
                hint = t("vis.complete.from_model", value=text)
            else:
                hint = t("vis.complete.undefined")
            if key in LONG:
                edit = QtWidgets.QPlainTextEdit()
                edit.setPlainText(self.typed.get(key, ""))
                edit.setPlaceholderText(hint)
                edit.setFixedHeight(int(edit.fontMetrics().lineSpacing() * 3.4))
                edit.setTabChangesFocus(True)
            else:
                edit = QtWidgets.QLineEdit(self.typed.get(key, ""))
                edit.setPlaceholderText(hint)
                edit.setClearButtonEnabled(True)
            edit.setObjectName("vis_" + key)
            self.edits[key] = edit
            form.addRow(t("vis.field." + key), edit)
        for label in extra:                             # (0.720) the fields of its maps' models' own
            edit = QtWidgets.QLineEdit(self.typed.get("custom." + label, ""))
            edit.setPlaceholderText(t("vis.complete.undefined"))
            edit.setClearButtonEnabled(True)
            self.edits["custom." + label] = edit
            form.addRow(label, edit)
        outer.addLayout(form)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok |
                                             QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)
        self.resize(520, self.sizeHint().height())

    def value(self, key):
        edit = self.edits[key]
        text = edit.toPlainText() if isinstance(edit, QtWidgets.QPlainTextEdit) else edit.text()
        return text.strip()

    def set_value(self, key, text):
        edit = self.edits[key]
        if isinstance(edit, QtWidgets.QPlainTextEdit):
            edit.setPlainText(text)
        else:
            edit.setText(text)

    def changes(self):
        return {k: self.value(k) for k in self.edits if self.value(k) != (self.typed.get(k) or "").strip()}
