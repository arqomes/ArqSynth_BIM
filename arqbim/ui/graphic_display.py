"""(0.590) «Opções de exibição gráfica» — professional BIM programs' Graphic Display Options, for the view shown.

The owner, 2026-11-15 (with a picture of programas BIM profissionais window): «quero ter ícone para ligar e desligar sol, não somente em 3D,
mas em plantas, alçados e cortes. Preciso de opções de exibição gráfica». Kept with the view (its own properties:
`style`, `edges`, `shadows`, `sun_path`, `display` — view_templates.display_of), or with its view template when the
template carries them. Each change is seen at once in the view; OK or Aplicar keep it (one undo step), Cancelar puts
the view back as it was.

Its parts, as in professional BIM programs: the model's display (the visual style, its edges, the transparency, the edges' weight), the
shadows (and the 3D view's sun path), the lighting (the sun from the view style or at a date and hour at the project's
site, the sun's, the ambient light's and the shadows' intensities), the 3D view's background (the program's, a colour,
a gradient of sky, horizon and ground)."""

from PySide6 import QtCore, QtWidgets

from ..i18n import t
from ..model import view_styles as view_styles_model
from ..model import view_templates as templates_model
from . import theme
from .material_editor import ColourButton


class _Section(QtWidgets.QWidget):
    """A part of the window under its title, folded or open by a click on it (as in professional BIM programs ▾)."""

    def __init__(self, title):
        super().__init__()
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(2)
        self.head = QtWidgets.QToolButton()
        self.head.setText(title)
        self.head.setCheckable(True)
        self.head.setChecked(True)
        self.head.setArrowType(QtCore.Qt.ArrowType.DownArrow)
        self.head.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.head.setAutoRaise(True)
        self.head.setStyleSheet("QToolButton { font-weight: bold; border: none; }")
        self.head.toggled.connect(self._fold)
        outer.addWidget(self.head)
        self.body = QtWidgets.QFrame()
        self.body.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        self.form = QtWidgets.QFormLayout(self.body)
        self.form.setLabelAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
        self.form.setContentsMargins(8, 6, 8, 6)
        outer.addWidget(self.body)

    def _fold(self, open_):
        self.body.setVisible(open_)
        self.head.setArrowType(QtCore.Qt.ArrowType.DownArrow if open_ else QtCore.Qt.ArrowType.RightArrow)


class _Level(QtWidgets.QWidget):
    """A 0–100 slider with its number beside it."""

    changed = QtCore.Signal()

    def __init__(self, value, name):
        super().__init__()
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self.slider.setRange(0, 100)
        self.slider.setObjectName("gd_" + name)
        self.spin = QtWidgets.QSpinBox()
        self.spin.setRange(0, 100)
        self.spin.setFixedWidth(60)
        self.slider.setValue(int(value))
        self.spin.setValue(int(value))
        self.slider.valueChanged.connect(self._from_slider)
        self.spin.valueChanged.connect(self._from_spin)
        row.addWidget(self.slider, 1)
        row.addWidget(self.spin)

    def _from_slider(self, v):
        if self.spin.value() != v:
            self.spin.setValue(v)
        self.changed.emit()

    def _from_spin(self, v):
        if self.slider.value() != v:
            self.slider.setValue(v)

    def value(self):
        return int(self.slider.value())

    def set_value(self, v):
        self.slider.setValue(int(v))


class GraphicDisplay(QtWidgets.QDialog):
    """The view's graphic display options. `win`: the main window (its preview_graphics / apply_graphics)."""

    def __init__(self, win, view):
        super().__init__(win)
        self.win, self.view = win, tuple(view)
        doc = win.doc
        s = doc.view_settings(self.view)
        self.is_3d = self.view[0] == "3d"
        self.template = doc.template_of(self.view)
        self.by_template = s.display_by_template
        self.style_by_template = self.template is not None and bool(getattr(self.template, "style", None))
        self.setWindowTitle(t("gd.title", view=win._view_tab_label(self.view)))
        self.setObjectName("graphic_display")
        self.setMinimumWidth(380)
        outer = QtWidgets.QVBoxLayout(self)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll = scroll
        inner = QtWidgets.QWidget()
        column = QtWidgets.QVBoxLayout(inner)
        column.setContentsMargins(0, 0, 4, 0)
        scroll.setWidget(inner)
        outer.addWidget(scroll, 1)
        d = templates_model.display_of(s.display)

        # the model's display
        part = _Section(t("gd.model"))
        self.style = QtWidgets.QComboBox()
        self.style.setObjectName("gd_style")
        if not self.is_3d:
            self.style.addItem(t("props.view_style.none"), None)
        for vs in view_styles_model.all_styles(doc.view_styles):
            self.style.addItem(view_styles_model.label(vs, t), vs.uid)
        current = s.style if self.is_3d else s.drawn_style
        self.style.setCurrentIndex(max(0, self.style.findData(current)))
        self.style.setEnabled(not self.style_by_template)
        part.form.addRow(t("gd.style"), self.style)
        self.edges = QtWidgets.QCheckBox(t("gd.edges"))
        self.edges.setObjectName("gd_edges")
        self.edges.setChecked(bool(s.edges) if self.is_3d else True)
        self.edges.setEnabled(self.is_3d)
        part.form.addRow("", self.edges)
        self.transparency = _Level(d["transparency"], "transparency")
        part.form.addRow(t("gd.transparency"), self.transparency)
        self.weight = QtWidgets.QComboBox()
        self.weight.setObjectName("gd_weight")
        for key in templates_model.EDGE_WEIGHTS:
            self.weight.addItem(t("gd.weight." + key), key)
        self.weight.setCurrentIndex(max(0, self.weight.findData(d["edge_weight"])))
        part.form.addRow(t("gd.weight"), self.weight)
        column.addWidget(part)

        # the shadows
        part = _Section(t("gd.shadows"))
        self.shadows = QtWidgets.QCheckBox(t("gd.cast_shadows"))
        self.shadows.setObjectName("gd_shadows")
        self.shadows.setChecked(bool(s.shadows))
        part.form.addRow("", self.shadows)
        self.sun_path = QtWidgets.QCheckBox(t("foot.sun.path"))
        self.sun_path.setObjectName("gd_sun_path")
        self.sun_path.setChecked(bool(s.sun_path) and self.is_3d)
        self.sun_path.setEnabled(self.is_3d)
        self.sun_path.setToolTip("" if self.is_3d else t("gd.sun_path_3d"))
        part.form.addRow("", self.sun_path)
        column.addWidget(part)
        self._display_parts = [part]

        # the lighting
        part = _Section(t("gd.lighting"))
        self.sun_from = QtWidgets.QComboBox()
        self.sun_from.setObjectName("gd_sun_from")
        self.sun_from.addItem(t("gd.sun_style"), "style")
        self.sun_from.addItem(t("gd.sun_when"), "when")
        self.sun_from.setCurrentIndex(1 if d["sun_when"] else 0)
        part.form.addRow(t("gd.sun_setting"), self.sun_from)
        self.when = QtWidgets.QDateTimeEdit()
        self.when.setObjectName("gd_when")
        self.when.setCalendarPopup(True)
        self.when.setDisplayFormat("dd/MM/yyyy  HH:mm")
        moment = QtCore.QDateTime.fromString(d["sun_when"], "yyyy-MM-ddTHH:mm") if d["sun_when"] else \
            QtCore.QDateTime(QtCore.QDate(QtCore.QDate.currentDate().year(), 6, 21), QtCore.QTime(15, 0))
        self.when.setDateTime(moment)
        part.form.addRow(t("gd.when"), self.when)
        self.utc = QtWidgets.QDoubleSpinBox()
        self.utc.setObjectName("gd_utc")
        self.utc.setRange(-12.0, 14.0)
        self.utc.setSingleStep(1.0)
        self.utc.setDecimals(1)
        self.utc.setPrefix("UTC ")
        self.utc.setValue(float(d["utc"]))
        self.utc.setToolTip(t("gd.utc_tip"))
        part.form.addRow(t("gd.utc"), self.utc)
        buttons = QtWidgets.QHBoxLayout()
        site = QtWidgets.QPushButton(t("foot.sun.site"))
        site.clicked.connect(self._site)
        styles = QtWidgets.QPushButton(t("gd.sun_styles"))
        styles.setToolTip(t("gd.sun_styles_tip"))
        styles.clicked.connect(self._styles)
        buttons.addWidget(site)
        buttons.addWidget(styles)
        part.form.addRow("", buttons)
        self.sun = _Level(d["sun"], "sun")
        part.form.addRow(t("gd.sun"), self.sun)
        self.ambient = _Level(d["ambient"], "ambient")
        part.form.addRow(t("gd.ambient"), self.ambient)
        self.shadow = _Level(d["shadow"], "shadow")
        self.shadow.setToolTip(t("gd.shadow_tip"))
        part.form.addRow(t("gd.shadow"), self.shadow)
        column.addWidget(part)
        self._display_parts.append(part)

        # the background
        part = _Section(t("gd.background"))
        self.background = QtWidgets.QComboBox()
        self.background.setObjectName("gd_background")
        for key in templates_model.BACKGROUNDS:
            self.background.addItem(t("gd.background." + key), key)
        self.background.setCurrentIndex(max(0, self.background.findData(d["background"])))
        part.form.addRow(t("gd.background"), self.background)
        self.sky = ColourButton(t("gd.sky"), d["sky"])
        self.horizon = ColourButton(t("gd.horizon"), d["horizon"])
        self.ground = ColourButton(t("gd.ground"), d["ground"])
        for key, button in (("gd.sky", self.sky), ("gd.horizon", self.horizon), ("gd.ground", self.ground)):
            part.form.addRow(t(key), button)
        if not self.is_3d:
            part.body.setEnabled(False)
            part.body.setToolTip(t("gd.background_3d"))
        column.addWidget(part)
        self._display_parts.append(part)
        self._background_part = part
        column.addStretch(1)

        if self.by_template:                       # (the template's: seen here, changed in the template)
            for part in self._display_parts:
                part.body.setEnabled(False)
            self.transparency.setEnabled(False)
            self.weight.setEnabled(False)
            note = QtWidgets.QLabel(t("gd.by_template", name=self.template.name))
            note.setWordWrap(True)
            note.setStyleSheet("color: {};".format(theme.C["link"]))
            outer.addWidget(note)

        row = QtWidgets.QHBoxLayout()
        self.save_template = QtWidgets.QPushButton(t("gd.save_template"))
        self.save_template.setObjectName("gd_save_template")
        self.save_template.clicked.connect(self._save_template)
        reset = QtWidgets.QPushButton(t("gd.reset"))
        reset.setObjectName("gd_reset")
        reset.setToolTip(t("gd.reset_tip"))
        reset.clicked.connect(self.reset)
        reset.setEnabled(not self.by_template)
        row.addWidget(self.save_template)
        row.addWidget(reset)
        row.addStretch(1)
        outer.addLayout(row)
        box = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                         | QtWidgets.QDialogButtonBox.StandardButton.Cancel
                                         | QtWidgets.QDialogButtonBox.StandardButton.Apply)
        box.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setText(t("gd.ok"))
        box.button(QtWidgets.QDialogButtonBox.StandardButton.Cancel).setText(t("gd.cancel"))
        box.button(QtWidgets.QDialogButtonBox.StandardButton.Apply).setText(t("gd.apply"))
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        box.button(QtWidgets.QDialogButtonBox.StandardButton.Apply).clicked.connect(self.apply)
        outer.addWidget(box)
        self.buttons = box

        for widget in (self.style, self.weight, self.sun_from, self.background):
            widget.currentIndexChanged.connect(self._changed)
        for widget in (self.edges, self.shadows, self.sun_path):
            widget.toggled.connect(self._changed)
        for widget in (self.transparency, self.sun, self.ambient, self.shadow, self.sky, self.horizon, self.ground):
            widget.changed.connect(self._changed)
        self.when.dateTimeChanged.connect(self._changed)
        self.utc.valueChanged.connect(self._changed)
        self._sync()
        screen = (win.screen() or QtWidgets.QApplication.primaryScreen()).availableGeometry()
        # (as wide as its parts ask — the numbers beside the sliders seen whole —, the scroll bar's room too)
        wide = inner.sizeHint().width() + scroll.verticalScrollBar().sizeHint().width() + 24
        scroll.setMinimumWidth(inner.sizeHint().width() + scroll.verticalScrollBar().sizeHint().width() + 4)
        self.resize(min(max(440, wide), screen.width() - 80), min(760, screen.height() - 80))

    # ------------------------------------------------------------ what it says

    def values(self):
        """{"style", "edges", "shadows", "sun_path", "display"} as the window says now."""
        display = {"transparency": self.transparency.value(), "edge_weight": self.weight.currentData(),
                   "sun": self.sun.value(), "ambient": self.ambient.value(), "shadow": self.shadow.value(),
                   "sun_when": self.when.dateTime().toString("yyyy-MM-ddTHH:mm")
                   if self.sun_from.currentData() == "when" else None,
                   "utc": float(self.utc.value()), "background": self.background.currentData(),
                   "sky": self.sky.colour, "horizon": self.horizon.colour, "ground": self.ground.colour}
        return {"style": self.style.currentData(), "edges": self.edges.isChecked(),
                "shadows": self.shadows.isChecked(), "sun_path": self.sun_path.isChecked() and self.is_3d,
                "display": templates_model.display_of(display)}

    def _sync(self):
        """What is not used greyed: the date and hour with the view style's sun, the colours by the background."""
        when = self.sun_from.currentData() == "when"
        editable = not self.by_template
        self.when.setEnabled(when and editable)
        self.utc.setEnabled(when and editable)
        kind = self.background.currentData()
        self.sky.setEnabled(kind in ("colour", "gradient") and self.is_3d and editable)
        for button in (self.horizon, self.ground):
            button.setEnabled(kind == "gradient" and self.is_3d and editable)

    def _changed(self, *_args):
        self._sync()
        self.win.preview_graphics(self.view, self.values())

    # ------------------------------------------------------------ its buttons

    def reset(self):
        """The defaults again (the window's: kept only with OK / Aplicar)."""
        d = templates_model.DISPLAY_DEFAULTS
        widgets = (self.transparency, self.sun, self.ambient, self.shadow, self.weight, self.sun_from,
                   self.background, self.sky, self.horizon, self.ground, self.utc)
        for w in widgets:
            w.blockSignals(True)
        self.transparency.set_value(d["transparency"])
        self.sun.set_value(d["sun"])
        self.ambient.set_value(d["ambient"])
        self.shadow.set_value(d["shadow"])
        self.weight.setCurrentIndex(max(0, self.weight.findData(d["edge_weight"])))
        self.sun_from.setCurrentIndex(0)
        self.background.setCurrentIndex(max(0, self.background.findData(d["background"])))
        self.sky.set_colour(d["sky"])
        self.horizon.set_colour(d["horizon"])
        self.ground.set_colour(d["ground"])
        self.utc.setValue(d["utc"])
        for w in widgets:
            w.blockSignals(False)
        for level in (self.transparency, self.sun, self.ambient, self.shadow):
            level.spin.setValue(level.value())
        self._changed()

    def apply(self):
        self.win.apply_graphics(self.view, self.values())

    def accept(self):
        self.apply()
        super().accept()

    def reject(self):
        self.win.preview_graphics(self.view, None)          # (the view as it was)
        super().reject()

    def _save_template(self):
        """Kept with the view, then a view template made of it (the display too)."""
        self.apply()
        if self.win.save_view_template(self.view) is not None:
            super().accept()

    def _site(self):
        self.win.site_location()
        self._changed()

    def _styles(self):
        self.win.edit_view_styles()
        self._changed()
