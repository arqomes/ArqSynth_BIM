"""(0.417) «Regulamentos do projeto»: the country the project is built in (its laws), the building's use, the kind of work
(new or an intervention, levels I–IV as Cabo Verde's CTE art. 6.º), its height (automatic from the storeys, or
typed), and which laws are checked — the country's own and the supplementary ones (Cabo Verde: the Portuguese, CTE
art. 4.º)."""

from PySide6 import QtCore, QtWidgets

from ..i18n import decimal_sep, lang, t
from ..verify import check as check_mod
from ..verify import project
from ..verify import rules as rules_mod
from . import theme


class VerifySettings(QtWidgets.QDialog):
    def __init__(self, parent, settings, auto_height, lot=None, summary=None):
        super().__init__(parent)
        self.setWindowTitle(t("verify.settings.title"))
        self.setMinimumWidth(520)
        self.lot = lot
        self.summary = summary or {}
        language = lang()
        self.all_packs = rules_mod.packs()
        form = QtWidgets.QFormLayout()
        self.country = QtWidgets.QComboBox()
        self.country.addItem(t("verify.settings.no_country"), None)
        for key, _names in project.countries().items():         # (0.426: and those the architect added)
            self.country.addItem(project.country_name(key, language), key)
        self.country.setCurrentIndex(max(0, self.country.findData(settings.get("country"))))
        form.addRow(t("verify.settings.country"), self.country)
        self.use = QtWidgets.QComboBox()
        for key in project.BUILDING_USES:
            self.use.addItem(project.label(project.BUILDING_USES, key, language), key)
        self.use.setCurrentIndex(max(0, self.use.findData(settings.get("building_use"))))
        form.addRow(t("verify.settings.use"), self.use)
        self.work = QtWidgets.QComboBox()
        for key in project.WORKS:
            self.work.addItem(project.label(project.WORKS, key, language), key)
        self.work.setCurrentIndex(max(0, self.work.findData(settings.get("work"))))
        form.addRow(t("verify.settings.work"), self.work)
        # (0.609) the REH's climatic zones: the U and the solar factors the thermal rules ask for depend on them
        self.winter, self.summer = QtWidgets.QComboBox(), QtWidgets.QComboBox()
        for combo, table, key in ((self.winter, project.CLIMATE_WINTER, "climate_winter"),
                                  (self.summer, project.CLIMATE_SUMMER, "climate_summer")):
            for k in table:
                combo.addItem(project.label(table, k, language), k)
            combo.setCurrentIndex(max(0, combo.findData(settings.get(key) or "")))
            combo.setToolTip(t("verify.settings.climate_tip"))
        form.addRow(t("verify.settings.climate_winter"), self.winter)
        form.addRow(t("verify.settings.climate_summer"), self.summer)
        self.inertia = QtWidgets.QComboBox()              # (0.639) the REH's thermal inertia: the solar factor's limit
        for k in project.THERMAL_INERTIAS:
            self.inertia.addItem(project.label(project.THERMAL_INERTIAS, k, language), k)
        self.inertia.setCurrentIndex(max(0, self.inertia.findData(settings.get("thermal_inertia") or "")))
        self.inertia.setToolTip(t("verify.settings.thermal_inertia_tip"))
        form.addRow(t("verify.settings.thermal_inertia"), self.inertia)
        self.acoustic = QtWidgets.QComboBox()             # (0.622) the RRAE's zone: the façade's least insulation
        for k in project.ACOUSTIC_ZONES:
            self.acoustic.addItem(project.label(project.ACOUSTIC_ZONES, k, language), k)
        self.acoustic.setCurrentIndex(max(0, self.acoustic.findData(settings.get("acoustic_zone") or "")))
        self.acoustic.setToolTip(t("verify.settings.acoustic_tip"))
        form.addRow(t("verify.settings.acoustic_zone"), self.acoustic)
        self.rain = QtWidgets.QComboBox()                 # (0.631) the rain the gutters are checked for
        for k in project.RAIN_REGIONS:
            self.rain.addItem(project.label(project.RAIN_REGIONS, k, language), k)
        self.rain.setCurrentIndex(max(0, self.rain.findData(settings.get("rain_region") or "")))
        self.rain.setToolTip(t("verify.settings.rain_tip"))
        form.addRow(t("verify.settings.rain_region"), self.rain)
        self.pressure = QtWidgets.QLineEdit("" if not settings.get("water_pressure") else
                                            "{:.0f}".format(settings["water_pressure"]))      # (0.633)
        self.pressure.setPlaceholderText("300")
        self.pressure.setToolTip(t("verify.settings.water_pressure_tip"))
        form.addRow(t("verify.settings.water_pressure"), self.pressure)
        self.height = QtWidgets.QLineEdit("" if settings.get("height") is None else
                                          "{:.2f}".format(settings["height"]).replace(".", decimal_sep()))
        self.height.setPlaceholderText(t("verify.settings.height_auto", h=check_mod.number(auto_height, "m")))
        form.addRow(t("verify.settings.height"), self.height)
        self.packs = QtWidgets.QTreeWidget()
        self.packs.setHeaderHidden(True)
        self.packs.setRootIsDecorated(False)
        self.packs.setMinimumHeight(110)
        self.good_practice = QtWidgets.QCheckBox(t("verify.settings.good_practice"))      # (0.422)
        self.good_practice.setChecked(bool(settings.get("good_practice", True)))
        self.good_practice.toggled.connect(lambda _on: self._fill_packs())
        self.model_warnings = QtWidgets.QCheckBox(t("verify.settings.model_warnings"))    # (0.431)
        self.model_warnings.setToolTip(t("verify.settings.model_warnings_tip"))
        self.model_warnings.setChecked(bool(settings.get("model_warnings", True)))
        self.model_warnings.toggled.connect(lambda _on: self._fill_packs())
        laws = QtWidgets.QWidget()
        box = QtWidgets.QVBoxLayout(laws)
        box.addLayout(form)
        box.addWidget(QtWidgets.QLabel(t("verify.settings.packs")))
        box.addWidget(self.packs)
        under = QtWidgets.QHBoxLayout()
        under.addWidget(self.good_practice)
        under.addWidget(self.model_warnings)
        under.addStretch(1)
        self.edit_rules = QtWidgets.QPushButton(t("act.rules_editor"))      # (0.426)
        self.edit_rules.setToolTip(t("tip.rules_editor"))
        self.edit_rules.clicked.connect(self._edit_rules)
        under.addWidget(self.edit_rules)
        box.addLayout(under)
        note = QtWidgets.QLabel(t("verify.settings.note"))
        note.setWordWrap(True)
        note.setStyleSheet("color: %s;" % theme.C["note"])
        box.addWidget(note)
        self.tabs = QtWidgets.QTabWidget()                  # (0.423: the laws; the lot and the town plan)
        self.tabs.addTab(laws, t("verify.settings.packs"))
        self.tabs.addTab(self._plan_page(settings), t("verify.settings.plan"))
        outer = QtWidgets.QVBoxLayout(self)
        outer.addWidget(self.tabs)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok
                                             | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)
        self.country.currentIndexChanged.connect(lambda _k: self._fill_packs())
        self._fill_packs()

    # ------------------------------------------------------------ (0.423) the lot and the town plan
    def _plan_page(self, settings):
        page = QtWidgets.QWidget()
        box = QtWidgets.QVBoxLayout(page)
        s = self.summary
        if self.lot is None:
            text = t("verify.settings.lot_none")
        else:
            text = t("verify.settings.lot", a=check_mod.number(self.lot["area"], "m2"), n=len(self.lot["outline"]),
                     i=check_mod.number(s.get("area_implantacao"), "m2"),
                     c=check_mod.number(s.get("area_construcao"), "m2"),
                     p="{:g}".format(s.get("pisos_acima_solo") or 0))
        self.lot_label = QtWidgets.QLabel(text)
        self.lot_label.setWordWrap(True)
        box.addWidget(self.lot_label)
        self.fronts = QtWidgets.QListWidget()               # the sides: which face the street
        if self.lot is not None:
            from ..core import lot as core_lot
            chosen = set(self.lot["fronts"]) if self.lot.get("chosen") else set()
            for k, (a, b) in enumerate(core_lot.sides(self.lot["outline"])):
                item = QtWidgets.QListWidgetItem(t("verify.settings.side", k=k + 1,
                                                   l=check_mod.number(core_lot.side_length(a, b), "m")))
                item.setFlags(item.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(QtCore.Qt.CheckState.Checked if k in chosen else QtCore.Qt.CheckState.Unchecked)
                self.fronts.addItem(item)
            rows = max(1, min(self.fronts.count(), 6))          # (as tall as its sides, up to six)
            self.fronts.setFixedHeight(rows * self.fronts.sizeHintForRow(0) + 2 * self.fronts.frameWidth() + 4)
            box.addWidget(QtWidgets.QLabel(t("verify.settings.fronts")))
            box.addWidget(self.fronts)
            auto = QtWidgets.QLabel(t("verify.settings.front_auto"))
            auto.setStyleSheet("color: %s;" % theme.C["note"])
            box.addWidget(auto)
        else:
            self.fronts.hide()
        values = settings.get("pdm") or {}
        form = QtWidgets.QFormLayout()
        self.plan_name = QtWidgets.QLineEdit(values.get("name") or "")
        self.plan_name.setPlaceholderText(t("verify.settings.plan_name_hint"))
        form.addRow(t("verify.settings.plan_name"), self.plan_name)
        self.plan_fields = {}
        units = {"m": " (m)", "m2": " (m²)", "": ""}
        for key, measure, _side, unit in project.PLAN_FIELDS:
            edit = QtWidgets.QLineEdit("" if values.get(key) is None else
                                       "{:g}".format(float(values[key])).replace(".", decimal_sep()))
            edit.setPlaceholderText(t("verify.settings.plan_none"))
            now = s.get(measure)
            if now is not None:                             # (what the project has now, beside it)
                edit.setToolTip(t("verify.m." + measure) + ": " + check_mod.number(now, unit))
            self.plan_fields[key] = edit
            form.addRow(t("verify.plan.f." + key) + units.get(unit, ""), edit)
        box.addLayout(form)
        note = QtWidgets.QLabel(t("verify.settings.plan_note"))
        note.setWordWrap(True)
        note.setStyleSheet("color: %s;" % theme.C["note"])
        box.addWidget(note)
        box.addStretch(1)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        scroll.setWidget(page)
        return scroll

    def plan(self):
        """The town plan's values typed ({"name", key: value}; empty fields left out)."""
        from ..verify import expr
        out = {}
        name = self.plan_name.text().strip()
        if name:
            out["name"] = name
        for key, edit in self.plan_fields.items():
            text = edit.text().strip()
            if text:
                value = expr.try_evaluate(text)
                if value is not None:
                    out[key] = round(float(value), 4)
        return out

    def chosen_fronts(self):
        """The sides ticked as the front ([] none: automatic), or None (no lot)."""
        if self.lot is None:
            return None
        return [k for k in range(self.fronts.count())
                if self.fronts.item(k).checkState() == QtCore.Qt.CheckState.Checked]

    def _edit_rules(self):
        """(0.426) The rules editor; then the countries and the packs as it left them."""
        from . import rules_editor
        rules_editor.RulesEditor(self).exec()
        self.all_packs = rules_mod.packs()
        chosen = self.country.currentData()
        self.country.blockSignals(True)
        self.country.clear()
        self.country.addItem(t("verify.settings.no_country"), None)
        language = lang()
        for key in project.countries():
            self.country.addItem(project.country_name(key, language), key)
        self.country.setCurrentIndex(max(0, self.country.findData(chosen)))
        self.country.blockSignals(False)
        self._fill_packs()

    def _fill_packs(self):
        self.packs.clear()
        s = {"country": self.country.currentData(), "packs": None, "on": True,
             "good_practice": self.good_practice.isChecked() if hasattr(self, "good_practice") else True,
             "model_warnings": self.model_warnings.isChecked() if hasattr(self, "model_warnings") else True}
        for pack, own in project.active(s, self.all_packs):
            if pack.id == project.PLAN_PACK:                # (its own page)
                continue
            text = "{} — {} ({})".format(pack.short, pack.title, t("verify.settings.rules", n=len(pack.rules)))
            if not own:
                text += " — " + t("verify.settings.supplementary")
            item = QtWidgets.QTreeWidgetItem([text])
            item.setToolTip(0, "{}\n{}".format(pack.instrument, pack.source))
            self.packs.addTopLevelItem(item)

    def _pressure(self):
        """(0.633) The supply's pressure typed (kPa), or None (empty, or not a number above 0)."""
        text = self.pressure.text().strip().replace(",", ".")
        try:
            value = float(text)
        except ValueError:
            return None
        return value if value > 0 else None

    def values(self):
        from ..core.units import parse_length
        text = self.height.text().strip()
        height = parse_length(text) if text else None
        return {"country": self.country.currentData(), "building_use": self.use.currentData(),
                "work": self.work.currentData(), "height": height, "packs": None, "on": True,
                "good_practice": self.good_practice.isChecked(), "pdm": self.plan(),
                "model_warnings": self.model_warnings.isChecked(),                  # (0.431)
                "climate_winter": self.winter.currentData() or "",                  # (0.609)
                "acoustic_zone": self.acoustic.currentData() or "",                 # (0.622)
                "thermal_inertia": self.inertia.currentData() or "",                # (0.639)
                "rain_region": self.rain.currentData() or "",                       # (0.631)
                "water_pressure": self._pressure(),                                 # (0.633)
                "climate_summer": self.summer.currentData() or ""}


def ask(parent, settings, auto_height, lot=None, summary=None):
    """The dialog; (the settings chosen, the lot's front sides ticked — None: no lot), or None (cancelled)."""
    dialog = VerifySettings(parent, settings, auto_height, lot, summary)
    parent._verify_dialog = dialog                      # (the GUI test fills it in)
    try:
        if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return None
    finally:
        parent._verify_dialog = None
    QtCore.QSettings("ArqSynth", "ArqSynth BIM").setValue("verificacao/pais", dialog.values()["country"] or "")
    return dialog.values(), dialog.chosen_fronts()
