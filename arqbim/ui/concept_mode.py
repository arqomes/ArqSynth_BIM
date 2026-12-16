"""(0.661) The «Concepção» tab (docs/CONCEPCAO-ARQUITETURA.md §6): the drawing board in the middle
(ui/concept_canvas.py), the typology's programme and library on the left, what is chosen and what the validation
found on the right, its tools on the parameters' bar and how the Concept stands on the footer.

Nothing here changes the Concept or the model by itself: every button, field and drag runs a command by its name
(model/commands.run, origin "manual") — the same commands an automation or an AI runs, checked the same way. What a
command refuses is said in the balloon over the board."""

from PySide6 import QtCore, QtGui, QtWidgets

from ..core.concept import doors as doors_core
from ..core.concept import floors as floors_core
from ..core.concept import library, sketching, validate
from ..core.concept.data import COMPASS, EXTERIOR, LINK_KINDS, RELATION_KINDS
from ..i18n import _STRINGS, lang, t
from ..model import commands, concept_bim, concept_commands
from . import theme
from .concept_canvas import MIME, ConceptCanvas, number

LEFT_WIDTH = 270                # the BIM's left column (tests/gui_smoke: paineis_cabem_nas_colunas)
RIGHT_WIDTH = 300
STATE_ORDER = ("deleted", "manual", "locked", "independent", "associative")
MUST_SIZES = ("min_area", "max_area", "min_width", "min_length")
BOUNDARY_OFFERED = ("auto", "wall", "virtual")     # what this version generates (the others: a later stage)
PERCENT = ("window_ratio",)     # the profile's numbers written as a percentage (kept as a fraction)
WINDOW_COUNTS = 6               # a room's windows: «automatic», or 1 … this many


def _parse(text):
    """A number as typed («12,5», «12.5», empty: 0). None when it is not one."""
    text = str(text or "").strip().replace(" ", "").replace("m²", "").replace("m", "")
    if not text:
        return 0.0
    try:
        value = float(text.replace(",", "."))
    except ValueError:
        return None
    return value if value >= 0 else None


def _shown(value, places=2):
    """A number for a field: empty when it is nothing said."""
    return "" if not value else number(value, places)


def _narrow(box):
    box.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    box.setMinimumContentsLength(5)
    return box


def _button(text, tip, call):
    button = QtWidgets.QPushButton(text)
    button.setToolTip(tip)
    button.setMinimumWidth(40)
    button.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)
    button.clicked.connect(lambda _on=False: call())
    return button


def _form(parent=None):
    form = QtWidgets.QFormLayout(parent)
    form.setRowWrapPolicy(QtWidgets.QFormLayout.RowWrapPolicy.WrapLongRows)
    form.setContentsMargins(6, 6, 6, 6)
    form.setVerticalSpacing(4)
    return form


def _scrolled(page):
    scroll = QtWidgets.QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
    scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    scroll.setWidget(page)
    return scroll


def _swatch(colour, size=12):
    pm = QtGui.QPixmap(size, size)
    pm.fill(QtCore.Qt.GlobalColor.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
    p.setPen(QtGui.QPen(theme.colour("line"), 1.0))
    p.setBrush(QtGui.QColor(colour) if QtGui.QColor(colour).isValid() else theme.colour("card"))
    p.drawRoundedRect(QtCore.QRectF(0.5, 0.5, size - 1, size - 1), 2, 2)
    p.end()
    return QtGui.QIcon(pm)


def _dot(key, size=10):
    pm = QtGui.QPixmap(size, size)
    pm.fill(QtCore.Qt.GlobalColor.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
    p.setPen(QtCore.Qt.PenStyle.NoPen)
    p.setBrush(theme.colour(key))
    p.drawEllipse(QtCore.QRectF(1, 1, size - 2, size - 2))
    p.end()
    return QtGui.QIcon(pm)


def finish_name(key):
    """(0.663) A floor finish in words (its key when the program has no name for it)."""
    return t("flooring." + key) if "flooring." + key in _STRINGS else key


def furnish_words(concept, space, drawn):
    """(0.683) What a room's furniture study says, for its properties: it fits (how many pieces, the narrowest
    way), it does not (what has no place), or it is out of date. [] when the room keeps none."""
    if drawn is None or not space.furnish:
        return []
    if drawn["state"] != "current":
        return [t("concept.ui.room.furnish_stale")]
    from ..i18n import lang
    from ..model import concept_furnish
    kept = space.furnish

    def names(found):
        return ", ".join((list(m.get("names") or ()) + ["", ""])[0 if lang() == "pt" else 1]
                         or (m.get("names") or [""])[0] for m in found)
    left = concept_furnish.unfit(kept)
    lines = [t("concept.ui.room.furnish_unfit", what=names(left))] if left else \
        [t("concept.ui.room.furnish_fits", n=len(kept.get("pieces") or ()), throat=number(kept.get("throat") or 0.0))]
    others = [m for m in kept.get("missing") or () if m.get("role") != "programme"]
    if others:
        lines.append(t("concept.ui.room.furnish_left", what=names(others)))
    return lines


def finish_words(space, said):
    """(0.700) What a room's finishes come to, for its properties: its profile, its floor, its walls and ceiling,
    the dominant material, its accent wall — estimated on the room as the generation will make it. [] none."""
    if not (space.finish or {}).get("profile"):
        return []
    if said is None:
        return [t("concept.ui.room.finish_not_regular")]
    if said.get("gone"):
        return [t("concept.ui.room.finish_gone", profile=said.get("profile") or "")]
    lines = [t("concept.ui.room.finish_now", name=said["profile_name"])]
    if said.get("floor"):
        lines.append(t("concept.ui.room.finish_floor_now", name=said["floor"]["name"],
                       area=number(said["floor"]["area"])))
    walls = [r for r in said["areas"] if r["role"] not in ("floor", "ceiling", "skirting")]
    if walls:
        lines.append(t("concept.ui.room.finish_walls_now", area=number(said["walls"]),
                       what="; ".join("{} {} m²".format(r["finish_name"], number(r["net"])) for r in walls)))
    for row in said["areas"]:
        if row["role"] == "skirting":
            lines.append(t("concept.ui.room.finish_skirting_now", name=row["finish_name"],
                           length=number(row["length"])))
        elif row["role"] == "ceiling":
            lines.append(t("concept.ui.room.finish_ceiling_now", name=row["finish_name"], area=number(row["net"])))
    if said.get("dominant"):
        lines.append(t("concept.ui.room.finish_dominant", name=said["dominant"]["name"]))
    accent = said.get("accent")
    if accent and accent["walls"]:
        lines.append(t("concept.ui.room.finish_accent_now", name=accent["name"],
                       side=t("concept.compass." + accent["wind"]) if accent["wind"] else "?",
                       area=number(accent["area"])))
    for note in said.get("notes") or ():
        lines.append(t("concept.ui.room.finish_note_" + note))
    lines.append(t("concept.ui.room.finish_estimate"))
    return lines


class FinishSurveyDialog(QtWidgets.QDialog):
    """(0.700) The estimate of the study's finishes: room by room, then the totals finish by finish."""

    def __init__(self, data, parent=None):
        super().__init__(parent)
        self.setObjectName("concept_finish_survey")
        self.setWindowTitle(t("concept.survey.title"))
        layout = QtWidgets.QVBoxLayout(self)
        note = QtWidgets.QLabel(t("concept.survey.note"))
        note.setWordWrap(True)
        layout.addWidget(note)
        rows = []
        for room in data.get("rooms") or ():
            if room.get("gone"):
                rows.append((room["name"], t("concept.ui.room.finish_gone", profile=room.get("profile") or ""), "", ""))
                continue
            for row in room["areas"]:
                rows.append((room["name"], t("concept.survey.role." + row["role"]), row["finish_name"],
                             number(row["length"]) + " m" if row["role"] == "skirting" else number(row["net"]) + " m²"))
        for row in data.get("totals") or ():
            rows.append((t("concept.survey.total"), t("concept.survey.role." + row["role"]), row["finish_name"],
                         number(row["length"]) + " m" if row["role"] == "skirting" else number(row["net"]) + " m²"))
        table = QtWidgets.QTableWidget(len(rows), 4)
        table.setObjectName("concept_finish_survey_table")
        table.setHorizontalHeaderLabels([t("concept.survey.col." + c) for c in ("room", "role", "finish", "qty")])
        table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        table.verticalHeader().setVisible(False)
        for r, values in enumerate(rows):
            for c, value in enumerate(values):
                item = QtWidgets.QTableWidgetItem(value)
                if c == 3:
                    item.setTextAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
                if values[0] == t("concept.survey.total"):
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                table.setItem(r, c, item)
        header = table.horizontalHeader()
        fit = QtWidgets.QHeaderView.ResizeMode.ResizeToContents
        for column in (0, 1, 3):                        # (the finish's name takes what is left: the quantity seen)
            header.setSectionResizeMode(column, fit)
        header.setSectionResizeMode(2, QtWidgets.QHeaderView.ResizeMode.Stretch)
        layout.addWidget(table)
        buttons = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.resize(720, 460)


def link_rooms(link):
    """The rooms a generated element stands for (a door's: the two it joins)."""
    if link.kind == "axis":
        return []
    if link.kind == "slab":                             # (0.663) the rooms it lies under
        return [u for u in str((link.base or {}).get("rooms", "")).split("|") if u]
    return concept_bim._rooms((link.base or {}).get("rooms", "") if link.kind == "door" else link.source)


# ---------------------------------------------------------------- the left column

class ConceptPanel(QtWidgets.QDockWidget):
    """The typology, the mode, the programme and its library, the zones."""

    def __init__(self, mode, parent):
        super().__init__(t("mod.concept"), parent)
        self.mode = mode
        self.setObjectName("concept_panel")
        self.setFeatures(QtWidgets.QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        self._filling = False
        page = QtWidgets.QWidget()
        column = QtWidgets.QVBoxLayout(page)
        column.setContentsMargins(4, 4, 4, 4)
        column.setSpacing(6)
        form = _form()
        form.setContentsMargins(0, 0, 0, 0)
        self.typology_box = _narrow(QtWidgets.QComboBox())
        self.typology_box.setObjectName("concept_typology")
        self.typology_box.setToolTip(t("concept.ui.typology_later"))
        self.typology_box.activated.connect(lambda _i: self._typology_chosen())
        self.storey_box = _narrow(QtWidgets.QComboBox())
        self.storey_box.setObjectName("concept_storey")
        self.storey_box.activated.connect(lambda _i: self._storey_chosen())
        form.addRow(t("concept.ui.typology") + ":", self.typology_box)
        form.addRow(t("concept.ui.storey") + ":", self.storey_box)
        column.addLayout(form)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(2)
        self.mode_buttons = {}
        group = QtWidgets.QButtonGroup(self)
        for key in ("free", "dimensioned"):
            button = QtWidgets.QToolButton()
            button.setObjectName("concept_mode_" + key)
            button.setText(t("concept.ui.mode." + key))
            button.setToolTip(t("concept.ui.mode_tip." + key))
            button.setCheckable(True)
            button.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)
            button.clicked.connect(lambda _on=False, k=key: self.mode.run("concept.setup", {"mode": k}))
            group.addButton(button)
            row.addWidget(button, 1)
            self.mode_buttons[key] = button
        column.addLayout(row)
        self.hint = QtWidgets.QLabel(t("concept.ui.library_hint"))
        self.hint.setWordWrap(True)
        column.addWidget(self.hint)
        self.tree = LibraryTree()
        self.tree.setObjectName("concept_library")
        self.tree.setDragEnabled(True)
        self.tree.setDragDropMode(QtWidgets.QAbstractItemView.DragDropMode.DragOnly)
        self.tree.setColumnCount(3)
        self.tree.setHeaderLabels([t("concept.ui.col.room"), t("concept.ui.col.area"), t("concept.ui.col.placed")])
        self.tree.headerItem().setToolTip(2, t("concept.ui.col.placed_tip"))
        self.tree.setRootIsDecorated(False)
        self.tree.setMinimumWidth(150)
        self.tree.setIndentation(8)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        for col in (1, 2):
            self.tree.header().setSectionResizeMode(col, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        self.tree.itemClicked.connect(lambda item, _c: self._clicked(item))
        column.addWidget(self.tree, 3)
        self.totals = QtWidgets.QLabel("")
        self.totals.setWordWrap(True)
        column.addWidget(self.totals)
        self.note = QtWidgets.QLabel(t("concept.ui.recommended"))
        self.note.setWordWrap(True)
        column.addWidget(self.note)
        # the zones: what the rooms are grouped in (their colour on the board)
        self.zone_box = QtWidgets.QGroupBox(t("concept.ui.zones"))
        zones = QtWidgets.QVBoxLayout(self.zone_box)
        zones.setContentsMargins(4, 4, 4, 4)
        self.zones = QtWidgets.QTreeWidget()
        self.zones.setObjectName("concept_zones")
        self.zones.setColumnCount(2)
        self.zones.setHeaderHidden(True)
        self.zones.setRootIsDecorated(False)
        self.zones.setMinimumWidth(150)
        self.zones.setMaximumHeight(118)
        self.zones.header().setStretchLastSection(False)
        self.zones.header().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.zones.header().setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        self.zones.itemChanged.connect(self._zone_renamed)
        self.zones.itemSelectionChanged.connect(self._zone_buttons)
        zones.addWidget(self.zones)
        self.zone_new = QtWidgets.QToolButton()
        self.zone_new.setObjectName("concept_zone_new")
        self.zone_new.setText(t("concept.ui.zone_new"))
        self.zone_new.setToolTip(t("concept.ui.zone_new_tip"))
        self.zone_new.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        self.zone_new.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)
        menu = QtWidgets.QMenu(self.zone_new)
        for kind, names in library.ZONE_KINDS.items():
            menu.addAction(_swatch(names[2]), names[0 if lang() == "pt" else 1],
                           lambda k=kind: self.mode.run("concept.zone.create", {"kind": k}))
        menu.addSeparator()
        menu.addAction(t("concept.ui.zone_own"), self._zone_own)
        self.zone_new.setMenu(menu)
        self.zone_assign = _button(t("concept.ui.zone_assign"), t("concept.ui.zone_assign_tip"), self._zone_assign)
        self.zone_colour = _button(t("concept.ui.zone_colour"), t("concept.ui.zone_colour_tip"), self._zone_colour)
        self.zone_delete = _button(t("concept.ui.zone_delete"), t("concept.ui.zone_delete_tip"), self._zone_delete)
        self.zone_pick = _button(t("concept.ui.zone_pick"), t("concept.ui.zone_pick_tip"), self._zone_pick)
        grid = QtWidgets.QGridLayout()
        grid.setSpacing(4)
        for k, w in enumerate((self.zone_new, self.zone_assign, self.zone_colour, self.zone_delete)):
            grid.addWidget(w, k // 2, k % 2)
        grid.addWidget(self.zone_pick, 2, 0, 1, 2)
        zones.addLayout(grid)
        column.addWidget(self.zone_box)
        self.setWidget(_scrolled(page))
        self.restyle()

    def restyle(self):
        for label in (self.hint, self.note):
            label.setStyleSheet("QLabel { color: %s; }" % theme.C["note"])
        self.refresh()

    # ------------------------------------------------------------ what is shown

    def typology(self):
        concept = self.mode.concept
        return library.typology(concept.typology or library.HOUSE.key, concept_commands._user_library()) \
            or library.HOUSE

    def refresh(self):
        self._filling = True
        try:
            self._fill()
        finally:
            self._filling = False

    def _fill(self):
        concept, language = self.mode.concept, lang()
        typ = self.typology()
        self.typology_box.clear()
        for found in library.typologies(concept_commands._user_library()):
            self.typology_box.addItem(found.name(language), found.key)
        self.typology_box.setCurrentIndex(max(0, self.typology_box.findData(typ.key)))
        self.storey_box.clear()
        self.storey_box.addItem(t("concept.ui.storey_active"), "")
        for guid, name, _z in self.mode.doc.ifc.storeys():
            self.storey_box.addItem(name, guid)
        self.storey_box.setCurrentIndex(max(0, self.storey_box.findData(concept.storey or "")))
        for key, button in self.mode_buttons.items():
            button.setChecked(concept.mode == key)
        rows = {r.key: r for r in sketching.programme_state(concept, typ, language)}
        self.tree.clear()
        groups = {}
        names = {key: (pt if language == "pt" else en) for key, pt, en in typ.categories}
        bold = QtGui.QFont(self.tree.font())
        bold.setBold(True)
        in_hand = self.mode.canvas.template
        for tmpl in typ.templates:
            parent = groups.get(tmpl.category)
            if parent is None:
                parent = groups[tmpl.category] = QtWidgets.QTreeWidgetItem(
                    self.tree, [names.get(tmpl.category, tmpl.category or t("concept.ui.own")), "", ""])
                parent.setFont(0, bold)
                parent.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled)
                parent.setFirstColumnSpanned(True)
            row = rows.get(tmpl.key)
            placed, wanted = (row.placed, row.wanted) if row is not None else (0, int(tmpl.count))
            item = QtWidgets.QTreeWidgetItem(parent, [tmpl.name(language), number(tmpl.area, 1),
                                                      "{}/{}".format(placed, wanted) if wanted else
                                                      (str(placed) if placed else "—")])
            item.setData(0, QtCore.Qt.ItemDataRole.UserRole, tmpl.key)
            item.setIcon(0, _swatch(library.colour_of(tmpl.zone)))
            item.setToolTip(0, t("concept.ui.template_tip", name=tmpl.name(language), area=number(tmpl.area, 1),
                                 width=number(tmpl.min_width, 2)))
            for col in (1, 2):
                item.setTextAlignment(col, QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
            if wanted and placed < wanted:              # (still to place: said in the accent's colour)
                item.setForeground(2, theme.colour("attention"))
            elif wanted:
                item.setForeground(2, theme.colour("good"))
            if tmpl.key == in_hand:
                item.setSelected(True)
        own = rows.get("")
        if own is not None:
            item = QtWidgets.QTreeWidgetItem(self.tree, [t("concept.ui.own"), number(own.placed_area, 1),
                                                         str(own.placed)])
            item.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled)
            for col in (1, 2):
                item.setTextAlignment(col, QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
        self.tree.expandAll()
        totals = sketching.programme_totals(list(rows.values()))
        self.totals.setText(t("concept.ui.totals", placed=totals["placed"], wanted=totals["wanted"],
                              area=number(totals["placed_area"], 1), wanted_area=number(totals["wanted_area"], 1)))
        self.zones.clear()
        for zone in concept.zones.values():
            count = sum(1 for s in concept.spaces.values() if s.zone == zone.uid)
            item = QtWidgets.QTreeWidgetItem(self.zones, [zone.name, str(count)])
            item.setData(0, QtCore.Qt.ItemDataRole.UserRole, zone.uid)
            item.setIcon(0, _swatch(zone.color))
            item.setFlags(item.flags() | QtCore.Qt.ItemFlag.ItemIsEditable)
            item.setTextAlignment(1, QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
        self._zone_buttons()

    def chosen_zone(self):
        item = self.zones.currentItem()
        uid = item.data(0, QtCore.Qt.ItemDataRole.UserRole) if item is not None else None
        return uid if uid in self.mode.concept.zones else ""

    def _zone_buttons(self):
        zone = self.chosen_zone()
        self.zone_assign.setEnabled(bool(self.mode.canvas.rooms))
        self.zone_colour.setEnabled(bool(zone))
        self.zone_delete.setEnabled(bool(zone))
        self.zone_pick.setEnabled(bool(zone) and any(s.zone == zone for s in self.mode.concept.spaces.values()))

    # ------------------------------------------------------------ what is done here

    def _typology_chosen(self):
        if not self._filling:
            self.mode.run("concept.setup", {"typology": self.typology_box.currentData()})

    def _storey_chosen(self):
        if not self._filling:
            self.mode.run("concept.setup", {"storey": self.storey_box.currentData() or ""})

    def _clicked(self, item):
        key = item.data(0, QtCore.Qt.ItemDataRole.UserRole)
        if key:
            self.mode.take(key)

    def _zone_renamed(self, item, column):
        if self._filling or column != 0:
            return
        uid = item.data(0, QtCore.Qt.ItemDataRole.UserRole)
        zone = self.mode.concept.zones.get(uid)
        name = item.text(0).strip()
        if zone is None or not name or name == zone.name:
            self.mode.refresh_soon()                   # (nothing written: its name as it was)
            return
        self.mode.run("concept.zone.update", {"uid": uid, "name": name})

    def _zone_own(self):
        name, ok = QtWidgets.QInputDialog.getText(self, t("concept.ui.zone_new"), t("concept.ui.zone_name") + ":")
        if ok and name.strip():
            self.mode.run("concept.zone.create", {"name": name.strip()})

    def _zone_assign(self):
        """The rooms chosen put in the zone chosen (none chosen: taken out of their zones)."""
        rooms = list(self.mode.canvas.rooms)
        if rooms:
            self.mode.run("concept.zone.assign", {"zone": self.chosen_zone(), "spaces": rooms})

    def _zone_pick(self):
        """The chosen zone's rooms chosen on the board: one dragged, they all move together (what relates them
        goes with them)."""
        zone = self.chosen_zone()
        rooms = [s.uid for s in self.mode.concept.spaces.values() if zone and s.zone == zone]
        if rooms:
            canvas = self.mode.canvas
            canvas.set_tool("select")
            canvas.select(rooms)
            canvas.show_rooms(rooms)
            canvas.setFocus()

    def _zone_colour(self):
        zone = self.mode.concept.zones.get(self.chosen_zone())
        if zone is None:
            return
        colour = QtWidgets.QColorDialog.getColor(QtGui.QColor(zone.color or "#d0d0d0"), self, zone.name)
        if colour.isValid():
            self.mode.run("concept.zone.update", {"uid": zone.uid, "color": colour.name()})

    def _zone_delete(self):
        if self.chosen_zone():
            self.mode.run("concept.zone.delete", {"uid": self.chosen_zone()})


class LibraryTree(QtWidgets.QTreeWidget):
    """The library's list: a room dragged out of it carries its template's key to the board (concept_canvas.MIME)."""

    def mimeTypes(self):
        return [MIME]

    def mimeData(self, items):
        keys = [item.data(0, QtCore.Qt.ItemDataRole.UserRole) for item in items]
        keys = [key for key in keys if key]
        if not keys:
            return None
        data = QtCore.QMimeData()
        data.setData(MIME, str(keys[0]).encode("utf-8"))
        return data


# ---------------------------------------------------------------- the right column

class ConceptSide(QtWidgets.QDockWidget):
    """What is chosen on the board (a room, several, a relation, a boundary — nothing: the generation's profile),
    what the validation found and what was generated."""

    def __init__(self, mode, parent):
        super().__init__(t("concept.ui.side"), parent)
        self.mode = mode
        self.setObjectName("concept_side")
        self.setFeatures(QtWidgets.QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        self._filling = False
        self._links = []                        # the generated elements listed: (Link, state)
        page = QtWidgets.QWidget()
        column = QtWidgets.QVBoxLayout(page)
        column.setContentsMargins(4, 4, 4, 4)
        column.setSpacing(6)
        self.box = QtWidgets.QGroupBox("")
        self.box.setObjectName("concept_props")
        inside = QtWidgets.QVBoxLayout(self.box)
        inside.setContentsMargins(0, 0, 0, 0)
        self.pages = QtWidgets.QStackedWidget()
        inside.addWidget(self.pages)
        self.page_of = {}
        for name, build in (("profile", self._build_profile), ("room", self._build_room),
                            ("rooms", self._build_rooms), ("relation", self._build_relation),
                            ("boundary", self._build_boundary), ("window", self._build_window)):
            widget = QtWidgets.QWidget()
            build(widget)
            self.page_of[name] = self.pages.addWidget(widget)
        column.addWidget(self.box)
        # what the validation found
        self.checks_box = QtWidgets.QGroupBox(t("concept.ui.checks"))
        checks = QtWidgets.QVBoxLayout(self.checks_box)
        checks.setContentsMargins(4, 4, 4, 4)
        self.checks_summary = QtWidgets.QLabel("")
        self.checks_summary.setWordWrap(True)
        checks.addWidget(self.checks_summary)
        self.checks = QtWidgets.QListWidget()
        self.checks.setObjectName("concept_checks")
        self.checks.setWordWrap(True)
        self.checks.setTextElideMode(QtCore.Qt.TextElideMode.ElideNone)
        self.checks.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.checks.setMinimumWidth(150)
        self.checks.setMinimumHeight(90)
        self.checks.itemClicked.connect(self._issue_clicked)
        checks.addWidget(self.checks, 1)
        column.addWidget(self.checks_box, 2)
        # what was generated, and how each element stands against the Concept
        self.made_box = QtWidgets.QGroupBox(t("concept.ui.made"))
        made = QtWidgets.QVBoxLayout(self.made_box)
        made.setContentsMargins(4, 4, 4, 4)
        self.made_summary = QtWidgets.QLabel("")
        self.made_summary.setWordWrap(True)
        made.addWidget(self.made_summary)
        self.made = QtWidgets.QTreeWidget()
        self.made.setObjectName("concept_made")
        self.made.setColumnCount(2)
        self.made.setHeaderLabels([t("concept.ui.col.element"), t("concept.ui.col.state")])
        self.made.setRootIsDecorated(False)
        self.made.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.ExtendedSelection)
        self.made.setMinimumWidth(150)
        self.made.setMinimumHeight(90)
        self.made.header().setStretchLastSection(False)
        self.made.header().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.made.header().setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        self.made.itemSelectionChanged.connect(self._made_buttons)
        made.addWidget(self.made, 1)
        self.state_buttons = {}
        grid = QtWidgets.QGridLayout()
        grid.setSpacing(4)
        for k, state in enumerate(("locked", "independent", "associative", "forget")):
            button = _button(t("concept.ui.link." + state), t("concept.ui.link_tip." + state),
                             lambda s=state: self._set_state(s))
            button.setObjectName("concept_link_" + state)
            grid.addWidget(button, k // 2, k % 2)
            self.state_buttons[state] = button
        made.addLayout(grid)
        column.addWidget(self.made_box, 2)
        self.setWidget(_scrolled(page))
        self.restyle()

    def restyle(self):
        for label in (self.profile_note, self.window_note, self.floor_note, self.room_info, self.relation_state,
                      self.boundary_info, self.window_info, self.relation_drag, self.checks_summary,
                      self.made_summary):
            label.setStyleSheet("QLabel { color: %s; }" % theme.C["note"])
        self.refresh()

    # ------------------------------------------------------------ the pages, built

    def _edit(self, name, call):
        edit = QtWidgets.QLineEdit()
        edit.setObjectName("concept_" + name)
        edit.setMinimumWidth(60)
        edit.editingFinished.connect(lambda: None if self._filling else call())
        return edit

    def _check(self, name, text, call, tip=""):
        box = QtWidgets.QCheckBox(text)
        box.setObjectName("concept_" + name)
        box.setToolTip(tip)
        box.clicked.connect(lambda on: None if self._filling else call(bool(on)))
        return box

    def _combo(self, name, call):
        box = _narrow(QtWidgets.QComboBox())
        box.setObjectName("concept_" + name)
        box.activated.connect(lambda _i: None if self._filling else call(box.currentData()))
        return box

    def _build_profile(self, page):
        form = _form(page)
        self.profile_note = QtWidgets.QLabel(t("concept.ui.nothing"))
        self.profile_note.setWordWrap(True)
        form.addRow(self.profile_note)
        self.profile_boxes = {}
        for key in ("exterior_wall", "interior_wall", "door", "exterior_door"):
            box = self._combo("profile_" + key, lambda value, k=key: self.mode.run("concept.profile.set", {k: value}))
            form.addRow(t("concept.ui.profile." + key) + ":", box)
            self.profile_boxes[key] = box
        self.profile_edits = {}
        for key in ("wall_height", "snap", "module"):
            edit = self._edit("profile_" + key, lambda k=key: self._profile_number(k))
            edit.setToolTip(t("concept.ui.profile_tip." + key))
            form.addRow(t("concept.ui.profile." + key) + ":", edit)
            self.profile_edits[key] = edit
        self.fit_areas = self._check("profile_fit_areas", t("concept.ui.profile.fit_areas"),
                                     lambda on: self.mode.run("concept.profile.set", {"fit_areas": on}),
                                     t("concept.ui.profile_tip.fit_areas"))
        form.addRow(self.fit_areas)
        # (0.662) the windows of the rooms that want natural light
        self.profile_window = self._combo("profile_window",
                                          lambda value: self.mode.run("concept.profile.set", {"window": value or ""}))
        self.profile_window.setToolTip(t("concept.ui.profile_tip.window"))
        form.addRow(t("concept.ui.profile.window") + ":", self.profile_window)
        for key in ("window_ratio", "window_corner", "window_gap"):
            edit = self._edit("profile_" + key, lambda k=key: self._profile_number(k))
            edit.setToolTip(t("concept.ui.profile_tip." + key))
            form.addRow(t("concept.ui.profile." + key) + ":", edit)
            self.profile_edits[key] = edit
        self.profile_orientation = self._combo(
            "profile_window_orientation",
            lambda value: self.mode.run("concept.profile.set", {"window_orientation": value or ""}))
        self._compass_into(self.profile_orientation)
        self.profile_orientation.setToolTip(t("concept.ui.profile_tip.window_orientation"))
        form.addRow(t("concept.ui.profile.window_orientation") + ":", self.profile_orientation)
        self.window_note = QtWidgets.QLabel(t("concept.ui.window_note"))
        self.window_note.setWordWrap(True)
        form.addRow(self.window_note)
        # (0.665) which way the doors open: into the rooms (housing), or the ways out outwards (open to the public)
        self.profile_door_swing = self._combo(
            "profile_door_swing", lambda value: self.mode.run("concept.profile.set", {"door_swing": value or ""}))
        for key in ("", "in", "exits_out"):
            self.profile_door_swing.addItem(t("concept.ui.door_swing." + (key or "auto")), key)
        self.profile_door_swing.setToolTip(t("concept.ui.profile_tip.door_swing"))
        form.addRow(t("concept.ui.profile.door_swing") + ":", self.profile_door_swing)
        # (0.663) the floor slab under the plan and the rooms' floor finishes
        self.profile_slab = self._combo("profile_slab",
                                        lambda value: self.mode.run("concept.profile.set", {"slab": value or ""}))
        self.profile_slab.setToolTip(t("concept.ui.profile_tip.slab"))
        form.addRow(t("concept.ui.profile.slab") + ":", self.profile_slab)
        self.profile_floor = self._combo("profile_floor",
                                         lambda value: self.mode.run("concept.profile.set", {"floor": value or ""}))
        self.profile_floor.setToolTip(t("concept.ui.profile_tip.floor"))
        form.addRow(t("concept.ui.profile.floor") + ":", self.profile_floor)
        self.floor_note = QtWidgets.QLabel(t("concept.ui.floor_note"))
        self.floor_note.setWordWrap(True)
        form.addRow(self.floor_note)
        self.north = QtWidgets.QSpinBox()
        self.north.setObjectName("concept_north")
        self.north.setRange(-180, 360)
        self.north.setSuffix("°")
        self.north.setToolTip(t("concept.ui.north_tip"))
        self.north.editingFinished.connect(self._north_set)
        form.addRow(t("concept.ui.north") + ":", self.north)
        self.site_remove = _button(t("concept.ui.site_remove"), t("concept.ui.site_remove_tip"),
                                   lambda: self.mode.run("concept.site.set", {"rect": False}))
        form.addRow(self.site_remove)

    def _build_room(self, page):
        form = _form(page)
        self.room_name = self._edit("room_name", lambda: self._room_text("name", self.room_name))
        form.addRow(t("concept.ui.room.name") + ":", self.room_name)
        self.room_zone = self._combo("room_zone", lambda value: self._rooms_set({"zone": value or ""}))
        form.addRow(t("concept.ui.room.zone") + ":", self.room_zone)
        self.room_edits = {}
        for key in ("target_area", "min_area", "max_area", "min_width"):
            edit = self._edit("room_" + key, lambda k=key: self._room_number(k))
            form.addRow(t("concept.ui.room." + key) + ":", edit)
            self.room_edits[key] = edit
        self.room_w = self._edit("room_w", self._room_size)
        self.room_h = self._edit("room_h", self._room_size)
        form.addRow(t("concept.ui.room.w") + ":", self.room_w)
        form.addRow(t("concept.ui.room.h") + ":", self.room_h)
        self.room_must = self._check("room_must", t("concept.ui.room.must"), self._room_must,
                                     t("concept.ui.room.must_tip"))
        self.room_facade = self._check("room_facade", t("concept.ui.room.facade"),
                                       lambda on: self._rooms_set({"facade": on}))
        self.room_exterior = self._check("room_exterior", t("concept.ui.room.exterior"),
                                         lambda on: self._rooms_set({"exterior": on}),
                                         t("concept.ui.room.exterior_tip"))
        self.room_locked = self._check("room_locked", t("concept.ui.room.locked"),
                                       lambda on: self._rooms_set({"locked": on}), t("concept.ui.room.locked_tip"))
        for box in (self.room_must, self.room_facade, self.room_exterior, self.room_locked):
            form.addRow(box)
        # (0.662) its windows
        self.room_daylight = self._check("room_daylight", t("concept.ui.room.daylight"),
                                         lambda on: self._rooms_set({"daylight": on}), t("concept.ui.room.daylight_tip"))
        form.addRow(self.room_daylight)
        self.room_window = self._combo("room_window", lambda value: self._rooms_set({"window": value or ""}))
        self.room_window_label = QtWidgets.QLabel(t("concept.ui.room.window") + ":")
        form.addRow(self.room_window_label, self.room_window)
        self.room_window_count = self._combo("room_window_count",
                                             lambda value: self._rooms_set({"window_count": int(value or 0)}))
        self.room_window_count.addItem(t("concept.ui.room.window_auto"), 0)
        for n in range(1, WINDOW_COUNTS + 1):
            self.room_window_count.addItem(str(n), n)
        self.room_window_count.setToolTip(t("concept.ui.room.window_count_tip"))
        self.room_window_count_label = QtWidgets.QLabel(t("concept.ui.room.window_count") + ":")
        form.addRow(self.room_window_count_label, self.room_window_count)
        self.room_orientation = self._combo("room_orientation",
                                            lambda value: self._rooms_set({"orientation": value or ""}))
        self._compass_into(self.room_orientation, t("concept.ui.orient.profile"))
        self.room_orientation.setToolTip(t("concept.ui.room.orientation_tip"))
        self.room_orientation_label = QtWidgets.QLabel(t("concept.ui.room.orientation") + ":")
        form.addRow(self.room_orientation_label, self.room_orientation)
        # (0.664) its windows put by hand on the board: given back to the rules at a click
        self.room_windows_auto = _button(t("concept.ui.window.auto"), t("concept.ui.window.auto_tip"),
                                         self._windows_auto)
        self.room_windows_auto.setObjectName("concept_room_windows_auto")
        form.addRow(self.room_windows_auto)
        # (0.665) how many people it is for — asked only where the doors of the ways out open outwards (a room
        # for many opens the way they leave)
        self.room_occupancy = self._edit("room_occupancy", self._room_occupancy)
        self.room_occupancy.setToolTip(t("concept.ui.room.occupancy_tip"))
        self.room_occupancy_label = QtWidgets.QLabel(t("concept.ui.room.occupancy") + ":")
        form.addRow(self.room_occupancy_label, self.room_occupancy)
        # (0.663) its floor finish
        self.room_floor = self._combo("room_floor", lambda value: self._rooms_set({"floor": value or ""}))
        self.room_floor.setToolTip(t("concept.ui.room.floor_tip"))
        self.room_floor_label = QtWidgets.QLabel(t("concept.ui.room.floor") + ":")
        form.addRow(self.room_floor_label, self.room_floor)
        # (0.700) its finishes: AutoFinishing's profile, a floor of its own, an accent wall
        self.room_finish = self._combo("room_finish", self._room_finish)
        self.room_finish.setToolTip(t("concept.ui.room.finish_tip"))
        self.room_finish_label = QtWidgets.QLabel(t("concept.ui.room.finish") + ":")
        form.addRow(self.room_finish_label, self.room_finish)
        self.room_finish_floor = self._combo("room_finish_floor",
                                             lambda value: self._finish_set({"floor": value or "profile"}))
        self.room_finish_floor.setToolTip(t("concept.ui.room.finish_floor_tip"))
        self.room_finish_floor_label = QtWidgets.QLabel(t("concept.ui.room.finish_floor") + ":")
        form.addRow(self.room_finish_floor_label, self.room_finish_floor)
        self.room_accent = self._combo("room_accent", self._room_accent)
        self.room_accent.setToolTip(t("concept.ui.room.accent_tip"))
        self.room_accent_label = QtWidgets.QLabel(t("concept.ui.room.accent") + ":")
        form.addRow(self.room_accent_label, self.room_accent)
        self.room_accent_finish = self._combo("room_accent_finish",
                                              lambda value: self._finish_set({"accent": value}) if value else None)
        self.room_accent_finish_label = QtWidgets.QLabel(t("concept.ui.room.accent_finish") + ":")
        form.addRow(self.room_accent_finish_label, self.room_accent_finish)
        self.room_info = QtWidgets.QLabel("")
        self.room_info.setWordWrap(True)
        form.addRow(self.room_info)
        form.addRow(_button(t("concept.ui.delete"), t("concept.ui.delete_tip"), self.mode.delete))

    def _build_rooms(self, page):
        form = _form(page)
        self.rooms_count = QtWidgets.QLabel("")
        self.rooms_count.setWordWrap(True)
        form.addRow(self.rooms_count)
        self.rooms_zone = self._combo("rooms_zone", lambda value: self._rooms_set({"zone": value or ""}))
        form.addRow(t("concept.ui.room.zone") + ":", self.rooms_zone)
        self.rooms_locked = self._check("rooms_locked", t("concept.ui.room.locked"),
                                        lambda on: self._rooms_set({"locked": on}), t("concept.ui.room.locked_tip"))
        form.addRow(self.rooms_locked)
        self.rooms_finish = self._combo("rooms_finish", self._room_finish)     # (0.700) their finishes, at once
        self.rooms_finish.setToolTip(t("concept.ui.room.finish_tip"))
        form.addRow(t("concept.ui.room.finish") + ":", self.rooms_finish)
        form.addRow(_button(t("concept.ui.regularise_these"), t("concept.ui.regularise_these_tip"),
                            lambda: self.mode.regularise(only=True)))
        form.addRow(_button(t("concept.ui.delete"), t("concept.ui.delete_tip"), self.mode.delete))

    def _build_relation(self, page):
        form = _form(page)
        self.relation_title = QtWidgets.QLabel("")
        self.relation_title.setWordWrap(True)
        form.addRow(self.relation_title)
        self.relation_kind = self._combo("relation_kind", lambda value: self._relation_set({"kind": value}))
        for kind in RELATION_KINDS:
            self.relation_kind.addItem(t("concept.rel." + kind), kind)
        form.addRow(t("concept.ui.rel.kind") + ":", self.relation_kind)
        self.relation_required = self._check("relation_required", t("concept.ui.rel.required"),
                                             lambda on: self._relation_set({"required": on}),
                                             t("concept.ui.rel.required_tip"))
        form.addRow(self.relation_required)
        self.relation_access = self._combo("relation_access", lambda value: self._relation_set({"access": value}))
        for key in ("door", "opening"):
            self.relation_access.addItem(t("concept.ui.rel.access." + key), key)
        self.relation_access_label = QtWidgets.QLabel(t("concept.ui.rel.access") + ":")
        form.addRow(self.relation_access_label, self.relation_access)
        self.relation_width = self._edit("relation_width", lambda: self._relation_number("width", self.relation_width))
        self.relation_width.setPlaceholderText(t("concept.ui.rel.width_auto"))
        self.relation_width_label = QtWidgets.QLabel(t("concept.ui.rel.width") + ":")
        form.addRow(self.relation_width_label, self.relation_width)
        self.relation_position = QtWidgets.QSpinBox()
        self.relation_position.setObjectName("concept_relation_position")
        self.relation_position.setRange(0, 100)
        self.relation_position.setSuffix(" %")
        self.relation_position.setSingleStep(5)
        self.relation_position.setToolTip(t("concept.ui.rel.position_tip"))
        self.relation_position.editingFinished.connect(self._relation_position)
        self.relation_position_label = QtWidgets.QLabel(t("concept.ui.rel.position") + ":")
        form.addRow(self.relation_position_label, self.relation_position)
        self.relation_drag = QtWidgets.QLabel(t("concept.ui.rel.drag"))     # (0.664) the door is dragged on the board
        self.relation_drag.setWordWrap(True)
        form.addRow(self.relation_drag)
        # (0.665) which way the door opens: said, and turned with a click (the same as the two arrows on the board)
        self.relation_swing = QtWidgets.QLabel("")
        self.relation_swing.setObjectName("concept_relation_swing")
        self.relation_swing.setWordWrap(True)
        form.addRow(self.relation_swing)
        flips = QtWidgets.QHBoxLayout()
        flips.setSpacing(3)
        self.door_flips = {}
        for what in ("side", "hinge", "auto"):
            button = _button(t("concept.ui.door.flip_" + what), t("concept.ui.door.flip_" + what + "_tip"),
                             lambda w=what: self._door_flip(w))
            button.setObjectName("concept_door_flip_" + what)
            flips.addWidget(button)
            self.door_flips[what] = button
        self.relation_flips = QtWidgets.QWidget()
        self.relation_flips.setLayout(flips)
        flips.setContentsMargins(0, 0, 0, 0)
        self.relation_flips_label = QtWidgets.QLabel(t("concept.ui.door.flip") + ":")
        form.addRow(self.relation_flips_label, self.relation_flips)
        self.relation_dist = self._edit("relation_dist", self._relation_distance)
        self.relation_dist_label = QtWidgets.QLabel("")
        form.addRow(self.relation_dist_label, self.relation_dist)
        self.relation_state = QtWidgets.QLabel("")
        self.relation_state.setWordWrap(True)
        form.addRow(self.relation_state)
        form.addRow(_button(t("concept.ui.delete"), t("concept.ui.delete_tip"), self.mode.delete))

    def _build_boundary(self, page):
        form = _form(page)
        self.boundary_title = QtWidgets.QLabel("")
        self.boundary_title.setWordWrap(True)
        form.addRow(self.boundary_title)
        # (0.664) every wall, the outside ones or the inside ones chosen at a click: one type given to them all
        pick = QtWidgets.QHBoxLayout()
        pick.setSpacing(3)
        self.wall_picks = {}
        for which in ("all", "exterior", "interior"):
            button = _button(t("concept.ui.walls." + which), t("concept.ui.walls_tip." + which),
                             lambda w=which: self.mode.canvas.select_walls(w))
            button.setObjectName("concept_walls_" + which)
            pick.addWidget(button)
            self.wall_picks[which] = button
        form.addRow(t("concept.ui.walls.pick") + ":", pick)
        self.boundary_kind = self._combo("boundary_kind", lambda _value: self._boundary_set("kind"))
        for kind in BOUNDARY_OFFERED:
            self.boundary_kind.addItem(t("concept.ui.bkind." + kind), kind)
        form.addRow(t("concept.ui.rel.kind") + ":", self.boundary_kind)
        self.boundary_type = self._combo("boundary_type", lambda _value: self._boundary_set("type"))
        self.boundary_type_label = QtWidgets.QLabel(t("concept.ui.wall_type") + ":")
        form.addRow(self.boundary_type_label, self.boundary_type)
        self.boundary_info = QtWidgets.QLabel("")
        self.boundary_info.setWordWrap(True)
        form.addRow(self.boundary_info)

    def _build_window(self, page):
        """(0.664) A window chosen on the board: whose it is, and what can be done with it."""
        form = _form(page)
        self.window_title = QtWidgets.QLabel("")
        self.window_title.setWordWrap(True)
        form.addRow(self.window_title)
        self.window_info = QtWidgets.QLabel("")
        self.window_info.setWordWrap(True)
        form.addRow(self.window_info)
        self.window_room = _button(t("concept.ui.window.room"), t("concept.ui.window.room_tip"),
                                   self._window_room)
        self.window_room.setObjectName("concept_window_room")
        form.addRow(self.window_room)
        self.window_auto = _button(t("concept.ui.window.auto"), t("concept.ui.window.auto_tip"), self._windows_auto)
        self.window_auto.setObjectName("concept_window_auto")
        form.addRow(self.window_auto)
        remove = _button(t("concept.ui.window.remove"), t("concept.ui.delete_tip"), self.mode.delete)
        remove.setObjectName("concept_window_remove")
        form.addRow(remove)

    # ------------------------------------------------------------ what is shown

    def refresh(self):
        self._filling = True
        try:
            self._fill()
            self._fill_checks()
            self._fill_made()
        finally:
            self._filling = False

    @staticmethod
    def _types(box, specs, value, first=None):
        box.clear()
        if first is not None:
            box.addItem(first, "")
        language = lang()
        for spec in specs:
            box.addItem(spec.name_pt if language == "pt" else (spec.name_en or spec.name_pt), spec.key)
        if box.findData(value) < 0 and value:           # (a type no longer in the project: still said)
            box.addItem(value, value)
        box.setCurrentIndex(max(0, box.findData(value)))

    @staticmethod
    def _finishes(box, value, first=(), last=()):
        """(0.663) The floor finishes in a list: the choices in words (label, value) before and after them."""
        box.clear()
        for label, key in first:
            box.addItem(label, key)
        for key in concept_bim.floor_finishes():
            box.addItem(finish_name(key), key)
        for label, key in last:
            box.addItem(label, key)
        if box.findData(value) < 0:                     # (a finish the program no longer has: still said)
            box.addItem(value, value)
        box.setCurrentIndex(max(0, box.findData(value)))

    @staticmethod
    def _compass_into(box, first=None):
        """Where windows look first: «the longest façade» (or `first`), then the eight winds."""
        box.addItem(first or t("concept.ui.orient.any"), "")
        for wind in COMPASS:
            box.addItem(t("concept.compass." + wind), wind)

    def _zones_into(self, box, value):
        box.clear()
        box.addItem(t("concept.ui.zone_none"), "")
        for zone in self.mode.concept.zones.values():
            box.addItem(_swatch(zone.color), zone.name, zone.uid)
        box.setCurrentIndex(box.findData(value) if value is not None else -1)

    def _fill(self):
        from ..ifc import catalog
        concept, canvas = self.mode.concept, self.mode.canvas
        rooms = [concept.spaces[u] for u in canvas.rooms if u in concept.spaces]
        rel = concept.relations.get(canvas.relation)
        seg = canvas.segment()
        window = canvas.window_chosen()
        if window is not None and window.room in concept.spaces and not rooms:
            # (0.664) a window chosen on the board: whose it is, how it stands, what can be done with it
            space = concept.spaces[window.room]
            self.box.setTitle(t("concept.ui.window"))
            self.pages.setCurrentIndex(self.page_of["window"])
            spec = concept_bim.opening_spec(window.key)
            name = (spec.name_pt if lang() == "pt" else (spec.name_en or spec.name_pt)) if spec else window.key
            self.window_title.setText(t("concept.ui.window.title", room=space.name, n=window.index + 1))
            lines = [name, t("concept.ui.window.facing", wind=t("concept.compass." + window.facing))]
            lines.append(t("concept.ui.window.by_hand" if space.window_manual else "concept.ui.window.by_rule"))
            lines.append(t("concept.ui.window.how"))
            self.window_info.setText("\n".join(lines))
            self.window_auto.setVisible(bool(space.window_manual))
        elif len(rooms) == 1:
            space = rooms[0]
            self.box.setTitle(t("concept.room"))
            self.pages.setCurrentIndex(self.page_of["room"])
            self.room_name.setText(space.name)
            self._zones_into(self.room_zone, space.zone)
            for key, edit in self.room_edits.items():
                edit.setText(_shown(getattr(space, key)))
            box = space.box()
            self.room_w.setText(number(box[2] - box[0]))
            self.room_h.setText(number(box[3] - box[1]))
            self.room_must.setChecked(any(k in space.must for k in MUST_SIZES))
            self.room_facade.setChecked(bool(space.facade))
            self.room_exterior.setChecked(bool(space.exterior))
            self.room_locked.setChecked(bool(space.locked))
            for w in (self.room_w, self.room_h):
                w.setEnabled(not space.locked)
            lines = [t("concept.ui.room.regular" if space.rect else "concept.ui.room.not_regular"),
                     t("concept.ui.room.area_now", area=number(space.area()))]
            clear = self.mode.measured.get(space.uid)
            if clear is not None:
                lines.append(t("concept.ui.room.area_model", area=number(clear)))
            # (0.662) its windows: asked for, of which type, how many — and what the rules give it now
            windows = [s for s in catalog.openings() if s.kind == "window"]
            self.room_daylight.setChecked(bool(space.daylight))
            self.room_daylight.setEnabled(not space.exterior)
            self._types(self.room_window, windows, space.window, t("concept.ui.wall_type_profile"))
            index = self.room_window_count.findData(int(space.window_count))
            if index < 0:                               # (more than the list offers, read from a file: still said)
                self.room_window_count.addItem(str(int(space.window_count)), int(space.window_count))
                index = self.room_window_count.count() - 1
            self.room_window_count.setCurrentIndex(index)
            self.room_orientation.setCurrentIndex(max(0, self.room_orientation.findData(space.orientation)))
            lit = bool(space.daylight and not space.exterior)
            by_hand = bool(lit and space.window_manual)     # (0.664) put on the board: no count, no side to look to
            for w in (self.room_window, self.room_window_label):
                w.setVisible(lit)
            for w in (self.room_window_count, self.room_window_count_label, self.room_orientation,
                      self.room_orientation_label):
                w.setVisible(lit and not by_hand)
            self.room_windows_auto.setVisible(by_hand)
            if lit:
                count, opening, part = canvas.window_share(space)
                if by_hand:
                    lines.append(t("concept.ui.room.windows_by_hand", n=len(space.window_places)))
                if count:
                    lines.append(t("concept.ui.room.windows_now", n=count, area=number(opening),
                                   part=number(part * 100.0, 0)))
                elif concept.profile.window or space.window:
                    lines.append(t("concept.ui.room.windows_none"))
                else:
                    lines.append(t("concept.ui.room.windows_off"))
            crowds = canvas._door_rule == doors_core.EXITS_OUT and not space.exterior     # (0.665)
            self.room_occupancy.setVisible(crowds)
            self.room_occupancy_label.setVisible(crowds)
            self.room_occupancy.setText(str(int(space.occupancy)) if space.occupancy else "")
            # (0.663) its floor finish: the profile's (outdoors: none), none, or one of its own — and what it gets
            self._finishes(self.room_floor, space.floor, [
                (t("concept.ui.room.floor_outdoor" if space.exterior else "concept.ui.wall_type_profile"), ""),
                (t("concept.ui.room.floor_none"), floors_core.NONE)])
            floor = canvas.floor_of(space)
            if floor is not None:
                lines.append(t("concept.ui.room.floor_now", finish=finish_name(floor.finish),
                               area=number(floor.area)))
            self._finishes_shown(space)                 # (0.700) its finishes: chosen, and what they come to
            lines += furnish_words(concept, space, canvas.furniture_of(space.uid))     # (0.683) its furniture study
            lines += finish_words(space, canvas.finish_of(space.uid))
            self.room_info.setText("\n".join(lines))
        elif len(rooms) > 1:
            self.box.setTitle(t("concept.ui.selection"))
            self.pages.setCurrentIndex(self.page_of["rooms"])
            self.rooms_count.setText(t("concept.ui.n_rooms", n=len(rooms),
                                       area=number(sum(s.area() for s in rooms), 1)))
            zones = {s.zone for s in rooms}
            self._zones_into(self.rooms_zone, zones.pop() if len(zones) == 1 else None)
            self.rooms_locked.setChecked(all(s.locked for s in rooms))
            kinds = {(s.finish or {}).get("profile", "") for s in rooms}      # (0.700) their profile, if one
            self._profiles_into(self.rooms_finish, kinds.pop() if len(kinds) == 1 else None)
        elif rel is not None:
            self.box.setTitle(t("concept.ui.relation"))
            self.pages.setCurrentIndex(self.page_of["relation"])
            a = concept.spaces[rel.a].name if rel.a in concept.spaces else rel.a
            b = t("concept.outside") if rel.b == EXTERIOR else (
                concept.spaces[rel.b].name if rel.b in concept.spaces else rel.b)
            self.relation_title.setText("{} ↔ {}".format(a, b))
            self.relation_kind.setCurrentIndex(max(0, self.relation_kind.findData(rel.kind)))
            self.relation_required.setChecked(bool(rel.required))
            passage = rel.kind in ("access", "circulation")
            for w in (self.relation_access, self.relation_access_label, self.relation_width,
                      self.relation_width_label, self.relation_position, self.relation_position_label):
                w.setVisible(passage)
            self.relation_drag.setVisible(passage and rel.access == "door")
            swing = canvas.swing_chosen() if passage and rel.access == "door" else None
            self.relation_swing.setVisible(swing is not None)
            self.relation_flips.setVisible(swing is not None)
            self.relation_flips_label.setVisible(swing is not None)
            if swing is not None:                       # (0.665) which way its door opens, and by whose choice
                _rel, found, _seg = swing
                room = concept.spaces[found.into].name if found.into in concept.spaces else t("concept.outside")
                by_hand = found.into_by_hand or found.hinge_by_hand
                self.relation_swing.setText(
                    t("concept.ui.door.opens", room=room) + "\n" + t(
                        "concept.ui.door.by_hand" if by_hand else "concept.ui.door.by_rule."
                        + canvas._door_rule))
                self.door_flips["auto"].setEnabled(by_hand)
            self.relation_access.setCurrentIndex(max(0, self.relation_access.findData(rel.access)))
            self.relation_width.setText(_shown(rel.width))
            self.relation_position.setValue(int(round(rel.position * 100)))
            far = rel.kind in ("near", "depends", "apart")
            self.relation_dist.setVisible(far)
            self.relation_dist_label.setVisible(far)
            self.relation_dist_label.setText(t("concept.ui.rel.min_dist" if rel.kind == "apart"
                                               else "concept.ui.rel.max_dist") + ":")
            self.relation_dist.setText(_shown(rel.min_dist if rel.kind == "apart" else rel.max_dist))
            found = canvas.relation_met(rel)
            if found is None:
                self.relation_state.setText(t("concept.ui.rel.unknown"))
            elif found[0]:
                self.relation_state.setText(t("concept.ui.rel.met"))
            else:
                self.relation_state.setText(t("concept.ui.rel.not_met", expected=number(found[1]),
                                              found=number(found[2]), unit=found[3]))
        elif seg is not None:
            self.box.setTitle(t("concept.ui.boundary"))
            self.pages.setCurrentIndex(self.page_of["boundary"])
            segs = canvas.segments()
            walls = [s for s in catalog.types() if s.kind == "wall"]
            if len(segs) > 1:
                # (0.664) several walls chosen: what they have in common shown, what is chosen given to them all
                rules = [concept.boundaries.get(s.key) for s in segs]
                self.boundary_title.setText(t("concept.ui.n_walls", n=len(segs),
                                              length=number(sum(s.length for s in segs))))
                kinds = {r.kind if r is not None else "auto" for r in rules}
                types = {r.wall_type if r is not None else "" for r in rules}
                said = kinds.pop() if len(kinds) == 1 else None
                if said is not None and self.boundary_kind.findData(said) < 0:
                    self.boundary_kind.addItem(said, said)
                self.boundary_kind.setCurrentIndex(self.boundary_kind.findData(said) if said is not None else -1)
                self._types(self.boundary_type, walls, types.pop() if len(types) == 1 else "",
                            t("concept.ui.wall_type_profile"))
                if types:                               # (not all of one type: none shown as theirs)
                    self.boundary_type.setCurrentIndex(-1)
                self.boundary_type.setVisible(True)
                self.boundary_type_label.setVisible(True)
                self.boundary_info.setText(t("concept.ui.walls_info"))
            else:
                names = [concept.spaces[u].name if u in concept.spaces else t("concept.outside")
                         for u in (seg.a, seg.b)]
                self.boundary_title.setText("{} | {}".format(*names))
                rule = concept.boundaries.get(seg.key)
                kind, wall_type = canvas.kind_of(seg)
                said = rule.kind if rule is not None else "auto"
                if self.boundary_kind.findData(said) < 0:    # (a kind of a later stage, read from a file: still said)
                    self.boundary_kind.addItem(said, said)
                self.boundary_kind.setCurrentIndex(self.boundary_kind.findData(said))
                self._types(self.boundary_type, walls, rule.wall_type if rule is not None else "",
                            t("concept.ui.wall_type_profile"))
                wall = said in ("auto", "wall")
                self.boundary_type.setVisible(wall)
                self.boundary_type_label.setVisible(wall)
                self.boundary_info.setText(
                    t("concept.ui.boundary_info", length=number(seg.length),
                      kind=t("concept.ui.bkind." + kind) if kind in BOUNDARY_OFFERED + ("door",) else kind)
                    + "\n" + t("concept.ui.walls_how"))
        else:
            self.box.setTitle(t("concept.ui.profile"))
            self.pages.setCurrentIndex(self.page_of["profile"])
            profile = concept.profile
            walls = [s for s in catalog.types() if s.kind == "wall"]
            doors = [s for s in catalog.openings() if s.kind == "door"]
            for key, box in self.profile_boxes.items():
                self._types(box, walls if key.endswith("wall") else doors, getattr(profile, key))
            for key, edit in self.profile_edits.items():
                value = float(getattr(profile, key))
                edit.setText(number(value * 100.0, 0) if key in PERCENT else number(value))
            self.fit_areas.setChecked(bool(profile.fit_areas))
            self._types(self.profile_window, [s for s in catalog.openings() if s.kind == "window"], profile.window,
                        t("concept.ui.window_none"))
            self.profile_orientation.setCurrentIndex(
                max(0, self.profile_orientation.findData(profile.window_orientation)))
            self.profile_door_swing.setCurrentIndex(max(0, self.profile_door_swing.findData(profile.door_swing)))
            self._types(self.profile_slab, [s for s in catalog.types() if s.kind == "slab"], profile.slab,
                        t("concept.ui.slab_none"))
            self._finishes(self.profile_floor, profile.floor, [(t("concept.ui.floor_auto"), floors_core.AUTO)],
                           [(t("concept.ui.floor_none"), "")])
            self.north.setValue(int(round(concept.site.north)))
            self.site_remove.setVisible(bool(concept.site.rect))

    def _fill_checks(self):
        concept, issues = self.mode.concept, self.mode.issues
        self.checks.clear()
        counts = validate.counts(issues)
        if not concept.spaces:
            self.checks_summary.setText(t("concept.ui.checks_empty"))
        elif not issues:
            self.checks_summary.setText(t("concept.ui.checks_none"))
        else:
            self.checks_summary.setText(t("concept.ui.checks_summary", e=counts["error"], w=counts["warning"],
                                          i=counts["info"] + counts.get("suggestion", 0)))
        colours = {validate.ERROR: "fail", validate.WARNING: "attention"}
        for issue in issues:
            item = QtWidgets.QListWidgetItem(_dot(colours.get(issue.severity, "neutral")),
                                             concept_commands.issue_text(issue, concept))
            item.setData(QtCore.Qt.ItemDataRole.UserRole, issue)
            item.setToolTip(t("concept.ui.severity." + issue.severity))
            self.checks.addItem(item)

    def _fill_made(self):
        concept, canvas = self.mode.concept, self.mode.canvas
        chosen = set(canvas.rooms)
        was = {item.data(0, QtCore.Qt.ItemDataRole.UserRole) for item in self.made.selectedItems()}
        self.made.clear()
        self._links = []
        tally = {}
        for link, state, _what in self.mode.known:
            tally[state] = tally.get(state, 0) + 1
        if not concept.links:
            self.made_summary.setText(t("concept.ui.made_none"))
        else:
            words = [t("concept.ui.made_summary", n=len(concept.links), rev=concept.revision)]
            words += ["{} {}".format(tally[s], t("concept.state." + s)) for s in STATE_ORDER[:4] if tally.get(s)]
            if chosen:
                words.append(t("concept.ui.made_of_selection"))
            self.made_summary.setText(" · ".join(words))
        colours = {"deleted": "fail", "manual": "attention", "locked": "accent", "independent": "neutral",
                   "associative": "good"}
        rows = []
        for link, state, _what in self.mode.known:
            rooms = link_rooms(link)
            if chosen and not chosen.intersection(rooms):
                continue
            where = ", ".join(concept.spaces[u].name if u in concept.spaces else u for u in rooms) \
                or str(link.source)
            if link.kind == "slab":                     # (0.663) under the whole plan: how many rooms, not their names
                where = t("concept.ui.slab_rooms", n=len(rooms))
            rows.append((STATE_ORDER.index(state) if state in STATE_ORDER else 9,
                         LINK_KINDS.index(link.kind) if link.kind in LINK_KINDS else 9,
                         where, link, state))
        for _a, _b, where, link, state in sorted(rows, key=lambda r: r[:3] + (r[3].guid,)):
            item = QtWidgets.QTreeWidgetItem(self.made, ["{} — {}".format(t("concept.kind." + link.kind), where),
                                                         t("concept.state." + state)])
            item.setData(0, QtCore.Qt.ItemDataRole.UserRole, link.guid)
            item.setIcon(0, _dot(colours.get(state, "neutral")))
            item.setToolTip(0, where)
            if link.guid in was:
                item.setSelected(True)
            self._links.append((link, state))
        self._made_buttons()

    def _made_buttons(self):
        any_chosen = bool(self.made.selectedItems())
        for button in self.state_buttons.values():
            button.setEnabled(any_chosen)

    # ------------------------------------------------------------ what is done here

    def _rooms_set(self, values):
        rooms = list(self.mode.canvas.rooms)
        if rooms:
            self.mode.run("concept.space.update", dict(values, uids=rooms))

    # (0.700) the rooms' finishes -------------------------------------------------

    def _finish_set(self, values):
        rooms = list(self.mode.canvas.rooms)
        if rooms:
            self.mode.run("concept.finish", dict(values, uids=rooms))

    def _room_finish(self, value):
        """A profile chosen for the rooms chosen («use»: each its use's; "": no finishes)."""
        rooms = list(self.mode.canvas.rooms)
        if not rooms:
            return
        if not value:
            self.mode.run("concept.finish.clear", {"uids": rooms})
        else:
            self.mode.run("concept.finish", {"uids": rooms, "profile": value})

    def _room_accent(self, value):
        """An accent wall on a side of the room (its finish kept, else the usual one), or none."""
        space = self._room()
        if space is None:
            return
        if not value:
            self._finish_set({"accent": "none"})
            return
        from ..model import concept_finish
        self._finish_set({"accent_side": value,
                          "accent": (space.finish or {}).get("accent") or concept_finish.ACCENT_USUAL})

    def _profiles_into(self, box, value):
        """The finish profiles in a list: none, each room its use's, the program's and the architect's."""
        from ..model import concept_finish
        box.clear()
        box.addItem(t("concept.ui.room.finish_none"), "")
        box.addItem(t("concept.ui.room.finish_use"), "use")
        for key, profile in concept_finish.profiles().items():
            box.addItem(concept_finish._name(profile.names), key)
        if value and box.findData(value) < 0:           # (a profile no longer there: still said)
            box.addItem(t("concept.ui.room.finish_gone", profile=value), value)
        box.setCurrentIndex(box.findData(value) if value is not None else -1)

    def _finishes_shown(self, space):
        """The finish fields of one room: its profile; its floor and its accent wall once it has one (the
        Concept's own floor then none: the profile's floor is laid instead)."""
        from ..model import concept_finish
        kept = space.finish or {}
        indoor = not space.exterior
        has = bool(indoor and kept.get("profile"))
        self._profiles_into(self.room_finish, kept.get("profile", ""))
        for w in (self.room_finish, self.room_finish_label):
            w.setVisible(indoor)
        for w in (self.room_finish_floor, self.room_finish_floor_label, self.room_accent, self.room_accent_label):
            w.setVisible(has)
        accent = bool(has and kept.get("accent"))
        for w in (self.room_accent_finish, self.room_accent_finish_label):
            w.setVisible(accent)
        own_floor = has and concept_finish.floor_has_profile(self.mode.concept, space)
        for w in (self.room_floor, self.room_floor_label):
            w.setVisible(not own_floor)
        if not has:
            return
        profile, _base = concept_finish.profile_for(self.mode.concept, dict(kept, floor=""))
        box = self.room_finish_floor
        box.clear()
        box.addItem(t("concept.ui.room.finish_floor_profile",
                      name=concept_finish.finish_name(profile.floor) if profile is not None and profile.floor
                      else t("concept.ui.room.floor_none")), "")
        for key in concept_finish.floor_finishes():
            box.addItem(_swatch(concept_finish.colour(key)), concept_finish.finish_name(key), key)
        if kept.get("floor") and box.findData(kept["floor"]) < 0:
            box.addItem(kept["floor"], kept["floor"])
        box.setCurrentIndex(max(0, box.findData(kept.get("floor") or "")))
        box = self.room_accent
        box.clear()
        box.addItem(t("concept.ui.room.accent_none"), "")
        for side in ("N", "E", "S", "W"):
            box.addItem(t("concept.ui.room.accent_side", side=t("concept.compass." + concept_finish.side_wind(
                self.mode.concept, side))), side)
        box.setCurrentIndex(max(0, box.findData(kept.get("accent_side") or "") if accent else 0))
        box = self.room_accent_finish
        box.clear()
        for key in concept_finish.wall_finishes():
            box.addItem(_swatch(concept_finish.colour(key)), concept_finish.finish_name(key), key)
        box.setCurrentIndex(max(0, box.findData(kept.get("accent") or "")))

    def _room(self):
        concept, rooms = self.mode.concept, self.mode.canvas.rooms
        return concept.spaces.get(rooms[0]) if len(rooms) == 1 else None

    def _room_text(self, key, edit):
        space = self._room()
        text = edit.text().strip()
        if space is not None and text and text != getattr(space, key):
            self.mode.run("concept.space.update", {"uid": space.uid, key: text})
        elif space is not None:
            edit.setText(getattr(space, key))

    def _bad(self, edit):
        self.mode.win.message(t("err.bad_value", t=edit.text()), warning=True)
        self.mode.refresh_soon()

    def _room_number(self, key):
        space, edit = self._room(), self.room_edits[key]
        value = _parse(edit.text())
        if space is None:
            return
        if value is None:
            self._bad(edit)
        elif abs(value - float(getattr(space, key))) > 1e-9:
            self.mode.run("concept.space.update", {"uid": space.uid, key: value})

    def _room_size(self):
        """A width or a depth written: the room that size, its south-west corner where it was."""
        space = self._room()
        w, h = _parse(self.room_w.text()), _parse(self.room_h.text())
        if space is None:
            return
        if not w or not h:
            self._bad(self.room_w if not w else self.room_h)
            return
        box = space.box()
        if abs(w - (box[2] - box[0])) > 1e-4 or abs(h - (box[3] - box[1])) > 1e-4:
            self.mode.run("concept.space.resize", {"uid": space.uid, "box": [box[0], box[1], box[0] + w, box[1] + h]})

    def _room_must(self, on):
        space = self._room()
        if space is not None:
            kept = [k for k in space.must if k not in MUST_SIZES]
            self.mode.run("concept.space.update", {"uid": space.uid,
                                                   "must": kept + (list(MUST_SIZES) if on else [])})

    def _relation_set(self, values):
        uid = self.mode.canvas.relation
        if uid in self.mode.concept.relations:
            self.mode.run("concept.relation.update", dict(values, uid=uid))

    def _room_occupancy(self):
        """(0.665) How many people the room chosen is for (nothing written: not said)."""
        space, text = self._room(), self.room_occupancy.text().strip()
        if space is None:
            return
        if text and not text.isdigit():
            self._bad(self.room_occupancy)
        elif int(text or 0) != int(space.occupancy or 0):
            self.mode.run("concept.space.update", {"uid": space.uid, "occupancy": int(text or 0)})

    def _door_flip(self, what):
        """(0.665) The door of the relation chosen turned: to the other side, its hinges to the other jamb, or
        both as the rules have them again."""
        uid = self.mode.canvas.relation
        if uid in self.mode.concept.relations:
            self.mode.run("concept.door.flip", {"relation": uid, "what": what})

    def _relation_number(self, key, edit):
        rel = self.mode.concept.relations.get(self.mode.canvas.relation)
        value = _parse(edit.text())
        if rel is None:
            return
        if value is None:
            self._bad(edit)
        elif abs(value - float(getattr(rel, key))) > 1e-9:
            self._relation_set({key: value})

    def _relation_distance(self):
        rel = self.mode.concept.relations.get(self.mode.canvas.relation)
        if rel is not None:
            self._relation_number("min_dist" if rel.kind == "apart" else "max_dist", self.relation_dist)

    def _relation_position(self):
        rel = self.mode.concept.relations.get(self.mode.canvas.relation)
        if self._filling or rel is None:
            return
        # (0.664) only when the number shown was changed: a door dragged on the board stands between two whole
        # per cents, and leaving the box untouched must not bring it to the nearest one
        if self.relation_position.value() != int(round(rel.position * 100)):
            self._relation_set({"position": self.relation_position.value() / 100.0})

    def _boundary_set(self, what="kind"):
        canvas = self.mode.canvas
        if len(canvas.segments()) > 1:
            # (0.664) several walls chosen. A type: given to those that are walls, each staying the kind it is
            # («the profile's»: their own type taken back). A kind: given to them all
            if what == "type":
                keys = canvas.boundary_keys(walls_only=True)
                if keys:
                    self.mode.run("concept.boundary.set", {"keys": keys, "kind": "keep",
                                                           "wall_type": self.boundary_type.currentData() or ""})
                return
            kind = self.boundary_kind.currentData()
            if kind:
                self.mode.run("concept.boundary.set", {"keys": canvas.boundary_keys(), "kind": kind})
            return
        key = canvas.boundary_key()
        if not key:
            return
        kind = self.boundary_kind.currentData()
        params = {"key": key, "kind": kind}
        if kind == "wall" and self.boundary_type.currentData():
            params["wall_type"] = self.boundary_type.currentData()
        elif kind == "auto" and self.boundary_type.currentData():
            # (a wall type chosen for a boundary left to the program: it is a wall of that type from now on)
            params.update(kind="wall", wall_type=self.boundary_type.currentData())
        self.mode.run("concept.boundary.set", params)

    def _window_room(self):
        """(0.664) From the window chosen to its room (its type, its natural light…)."""
        window = self.mode.canvas.window_chosen()
        if window is not None:
            self.mode.canvas.select([window.room])

    def _windows_auto(self):
        """(0.664) The windows of the room chosen (or of the window chosen's room) given back to the rules."""
        canvas = self.mode.canvas
        window = canvas.window_chosen()
        uids = [window.room] if window is not None and not canvas.rooms else list(canvas.rooms)
        if uids:
            self.mode.run("concept.window.auto", {"uids": uids})

    def _profile_number(self, key):
        edit = self.profile_edits[key]
        value = _parse(edit.text().replace("%", ""))
        if value is not None and key in PERCENT:
            value = value / 100.0
        if value is None:
            self._bad(edit)
        elif abs(value - float(getattr(self.mode.concept.profile, key))) > 1e-9:
            if not self.mode.run("concept.profile.set", {key: value}).ok:
                self.mode.refresh_soon()

    def _north_set(self):
        if not self._filling and self.north.value() != int(round(self.mode.concept.site.north)):
            self.mode.run("concept.site.set", {"north": float(self.north.value())})

    def _issue_clicked(self, item):
        issue = item.data(QtCore.Qt.ItemDataRole.UserRole)
        canvas, concept = self.mode.canvas, self.mode.concept
        rooms = [u for u in issue.spaces if u in concept.spaces]
        if issue.relation in concept.relations and not issue.code.startswith("bim_"):
            canvas.select(relation=issue.relation)
        elif rooms:
            canvas.select(rooms)
        canvas.show_rooms(rooms)
        canvas.setFocus()

    def _set_state(self, state):
        guids = [item.data(0, QtCore.Qt.ItemDataRole.UserRole) for item in self.made.selectedItems()]
        if not guids:
            return
        if state == "forget":
            self.mode.run("concept.link.forget", {"guids": guids})
        else:
            self.mode.run("concept.link.state", {"guids": guids, "state": state})


# ---------------------------------------------------------------- the tools on the parameters' bar

class ToolStrip(QtWidgets.QWidget):
    """The board's tools side by side, the one in hand lit — and, for the relation's, which kind it draws."""

    def __init__(self, mode):
        super().__init__()
        self.mode = mode
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(2)
        self.buttons = {}
        for tool in ("select", "room", "free", "relation", "door", "window", "site"):
            button = QtWidgets.QToolButton(self)
            button.setObjectName("concept_tool_" + tool)
            button.setText(t("concept.tool." + tool))
            button.setToolTip(t("concept.tool_tip." + tool))
            button.setCheckable(True)
            button.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
            button.clicked.connect(lambda _on=False, name=tool: self.mode.set_tool(name))
            row.addWidget(button)
            self.buttons[tool] = button
        self.kind = QtWidgets.QComboBox(self)
        self.kind.setObjectName("concept_relation_tool_kind")
        self.kind.setToolTip(t("concept.tool_tip.relation_kind"))
        self.kind.setFocusPolicy(QtCore.Qt.FocusPolicy.ClickFocus)
        for kind in RELATION_KINDS:
            self.kind.addItem(t("concept.rel." + kind), kind)
        self.kind.activated.connect(lambda _i: self.mode.set_relation_kind(self.kind.currentData()))
        row.addWidget(self.kind)
        self.show_tool("select")

    def show_tool(self, tool):
        for name, button in self.buttons.items():
            button.setChecked(name == tool and not (tool == "room" and self.mode.canvas.template))
        self.kind.setVisible(tool == "relation")


# ---------------------------------------------------------------- the tab itself

class ConceptMode(QtCore.QObject):
    """What the «Concepção» tab is: its board, its two columns, its tools, and what each one asks of the commands."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.active = False
        self.came_from = None               # the view it was opened from: shown again when it is put away
        self.confirm = None                 # (tests) fn(text) -> bool in place of the question's window
        self.issues = []                    # what the validation found, as last worked out
        self.known = []                     # [(Link, state, what differs)] of what was generated
        self.measured = {}                  # room uid -> its clear area in the model (m²)
        self._put_aside = None              # the BIM's panels hidden while the tab is in front, and their widths
        self._aside_widths = None
        self._hint_before = None
        self._footer_aside = []
        self._stale = True
        self.canvas = ConceptCanvas(win.doc, win.centralWidget())
        win._central_add(self.canvas, 1)
        self.canvas.hide()
        self.panel = ConceptPanel(self, win)
        self.side = ConceptSide(self, win)
        win.addDockWidget(QtCore.Qt.DockWidgetArea.LeftDockWidgetArea, self.panel)
        win.addDockWidget(QtCore.Qt.DockWidgetArea.RightDockWidgetArea, self.side)
        self.panel.hide()
        self.side.hide()
        self.status = QtWidgets.QLabel("")
        self.status.setObjectName("concept_status")
        win.statusBar().addPermanentWidget(self.status)             # (the first of them: the footer's are added after)
        self.status.hide()
        self.tools = ToolStrip(self)
        self.act_tools = QtWidgets.QWidgetAction(self)             # (kept: the bar only borrows its widget)
        self.act_tools.setDefaultWidget(self.tools)
        self.act_regularise = self._act("regularise", self.regularise)
        self.act_validate = self._act("validate", self.validate)
        self.act_generate = self._act("generate", self.generate)
        self.act_generate_selection = self._act("generate_selection", lambda: self.generate(only=True))
        self.act_adopt = self._act("adopt", self.adopt)
        self.act_3d = self._act("show3d", self.show_3d)
        # (0.683) AutoFurnishing's conceptual mode: the rooms furnished as a study, before the BIM
        self.act_furnish = self._act("furnish", self.furnish)
        self.act_furnish_clear = self._act("furnish_clear", self.furnish_clear)
        self.act_furnish_bim = self._act("furnish_bim", self.furnish_bim)
        self.act_furniture = self._act("show_furniture", self._toggle_furniture)
        self.act_furniture.setCheckable(True)
        self.act_furniture.setChecked(True)
        # (0.700) AutoFinishing's conceptual mode: the rooms' finishes chosen in the study, looked at, on to the BIM
        self.act_finish = self._act("finish", self.finish)
        self.act_finish_survey = self._act("finish_survey", self.finish_survey)
        self.act_finish_bim = self._act("finish_bim", self.finish_bim)
        self.act_finish_clear = self._act("finish_clear", self.finish_clear)
        self.act_finishes = self._act("show_finishes", self._toggle_finishes)
        self.act_finishes.setCheckable(True)
        self.act_finishes.setChecked(True)
        self.act_sample =self._act("sample", lambda: self.run("concept.sample.load", {"sketch": True}))
        self.act_clear = self._act("clear", self.clear)
        self.act_variant = self._act("variant_save", lambda: self.run("concept.variant.save", {}))
        self.act_fit = self._act("fit", self.canvas.fit)
        self.act_relations = self._act("show_relations", self._toggle_relations)
        self.act_relations.setCheckable(True)
        self.act_relations.setChecked(True)
        self.act_grid = self._act("show_grid", self._toggle_grid)
        self.act_grid.setCheckable(True)
        self.act_grid.setChecked(True)
        self.more = QtWidgets.QToolButton()
        self.more.setObjectName("concept_more")
        self.more.setText(t("concept.act.more"))
        self.more.setPopupMode(QtWidgets.QToolButton.ToolButtonPopupMode.InstantPopup)
        self.more.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.more_menu = QtWidgets.QMenu(self.more)
        self.more_menu.aboutToShow.connect(self._fill_more)
        self.more.setMenu(self.more_menu)
        self.act_more = QtWidgets.QWidgetAction(self)
        self.act_more.setDefaultWidget(self.more)
        self.canvas.asked.connect(self.run)
        self.canvas.dragged_in.connect(self.take)
        self.canvas.selection_changed.connect(self._selection_changed)
        self.canvas.hint.connect(self._hint)
        self.canvas.tool_changed.connect(self._tool_changed)
        self._later = QtCore.QTimer(self)                           # (several changes in a row: worked out once)
        self._later.setSingleShot(True)
        self._later.setInterval(0)
        self._later.timeout.connect(self._refresh_now)

    def _act(self, name, call):
        act = QtGui.QAction(t("concept.act." + name), self.win)
        act.setObjectName("concept_act_" + name)
        act.setToolTip(t("concept.act_tip." + name))
        act.triggered.connect(lambda _on=False: call())
        return act

    # ------------------------------------------------------------ what it reads

    @property
    def doc(self):
        return self.win.doc

    @property
    def concept(self):
        return self.win.doc.concept

    # ------------------------------------------------------------ in front, put away

    def enter(self):
        """The tab in front: the board in the middle, the Concept's columns instead of the BIM's (their widths
        kept), its tools on the parameters' bar, how it stands on the footer."""
        win = self.win
        if not self.active:
            left = QtCore.Qt.DockWidgetArea.LeftDockWidgetArea
            right = QtCore.Qt.DockWidgetArea.RightDockWidgetArea
            bottom = QtCore.Qt.DockWidgetArea.BottomDockWidgetArea
            shown = [d for d in win.findChildren(QtWidgets.QDockWidget)
                     if d.isVisible() and d not in (self.panel, self.side) and not d.isFloating()
                     and win.dockWidgetArea(d) in (left, right, bottom)]
            widths = {area: max([d.width() for d in shown if win.dockWidgetArea(d) == area] or [0])
                      for area in (left, right)}
            self._put_aside = shown
            self._aside_widths = [(d, d.width()) for d in shown if win.dockWidgetArea(d) in (left, right)]
            for d in shown:
                d.hide()
            self.active = True
            self.panel.show()
            self.side.show()
            win.resizeDocks([self.panel, self.side], [widths[left] or LEFT_WIDTH, widths[right] or RIGHT_WIDTH],
                            QtCore.Qt.Orientation.Horizontal)
            self._hint_before = win.hint_label.text()
            # the footer's measurements box is the 3D tools': away while the board is in front (its room for the hint)
            self._footer_aside = [w for w in (getattr(win, "vcb_title", None), getattr(win, "vcb", None))
                                  if w is not None and w.isVisible()]
            for w in self._footer_aside:
                w.hide()
            self._stray_bars()
            QtCore.QTimer.singleShot(0, self._stray_bars)
        self.canvas.doc = win.doc
        self.canvas.show()
        self.status.show()
        self.canvas.refresh()
        self._refresh_now()
        self._hint(self.canvas._tool_hint())
        win.refresh_context_bar()
        if hasattr(win, "_program_module"):
            win._program_module("concept", True)
        self.canvas.setFocus()

    def leave(self):
        """Another tab: the BIM's columns again as they were."""
        if not self.active:
            return
        win = self.win
        self.active = False
        self.canvas.set_tool("select")
        self.canvas.hide()
        self.status.hide()
        self.panel.hide()
        self.side.hide()
        for d in self._put_aside or ():
            d.show()
        self._put_aside = None
        widths = [(d, w) for d, w in self._aside_widths or () if d.isVisible()]
        self._aside_widths = None
        if widths:
            win.resizeDocks([d for d, _w in widths], [w for _d, w in widths], QtCore.Qt.Orientation.Horizontal)
        for w in self._footer_aside:
            w.show()
        self._footer_aside = []
        if self._hint_before is not None:
            win.set_hint(self._hint_before)
            self._hint_before = None
        win.refresh_context_bar()
        if hasattr(win, "_program_module"):
            win._program_module("concept", False)

    def _stray_bars(self):
        """The tabs of the BIM's panels that share a place (Propriedades | Variantes): Qt leaves their bar shown when
        the panels are hidden — over the board. Hidden while the tab is in front (shown again with their panels)."""
        if not self.active:
            return
        for bar in self.win.findChildren(QtWidgets.QTabBar, options=QtCore.Qt.FindChildOption.FindDirectChildrenOnly):
            if bar is not self.win.view_bar and bar.isVisible():
                bar.hide()

    def reset(self):
        """Another project: nothing chosen, the board framed again."""
        self.came_from = None
        self.issues, self.known, self.measured = [], [], {}
        self.canvas.doc = self.win.doc
        self.canvas.rooms, self.canvas.relation, self.canvas.boundary, self.canvas.pane = [], "", "", ""
        self.canvas._fitted = False
        self.canvas.set_tool("select")
        self._stale = True
        if self.active:
            self.refresh()

    def restyle(self):
        self.panel.restyle()
        self.side.restyle()
        self.canvas.update()

    # ------------------------------------------------------------ kept in step with the document

    def refresh(self, changed=None, removed=None):
        """The project changed: the board again at once (cheap), the columns and the validation a moment later."""
        if not self.active or self.doc.loading:
            self._stale = True
            return
        self.canvas.doc = self.win.doc
        self.canvas.refresh()
        self._later.start()

    def refresh_soon(self):
        if self.active:
            self._later.start()

    def _refresh_now(self):
        if not self.active:
            return
        self._stale = False
        doc, concept = self.doc, self.concept
        try:
            self.known = concept_bim.states(doc, concept) if concept.links else []
            self.issues = concept_bim.check(doc, concept, known=self.known) if not concept.empty() else []
            self.measured = concept_bim.measured(doc, concept) if concept.links else {}
        except Exception as exc:                        # noqa: BLE001 (a model half read: said, never in the way)
            self.known, self.issues, self.measured = [], [], {}
            self.win.statusBar().showMessage(str(exc), 6000)
        marks = {}
        order = {state: k for k, state in enumerate(STATE_ORDER)}
        for link, state, _what in self.known:
            for uid in link_rooms(link) if link.kind in ("space", "wall", "door", "window", "floor") else ():
                if uid not in marks or order.get(state, 9) < order.get(marks[uid], 9):
                    marks[uid] = state
        self.canvas.set_issues(self.issues, marks)
        self.panel.refresh()
        self.side.refresh()
        self._show_status()
        self._enable()

    def _show_status(self):
        concept = self.concept
        if not concept.spaces:
            self.status.setText(t("concept.status.empty"))
            return
        counts = validate.counts(self.issues)
        words = [t("concept.status.rooms", n=len(concept.spaces), area=number(concept.placed_area(), 1))]
        if concept.programmed_area() > 0:
            words.append(t("concept.status.target", area=number(concept.programmed_area(), 1)))
        pending = sum(1 for s in concept.spaces.values() if not s.rect)
        if pending:
            words.append(t("concept.status.pending", n=pending))
        words.append(t("concept.status.issues", e=counts["error"], w=counts["warning"]))
        if concept.links:
            words.append(t("concept.status.bim", rev=concept.revision, n=len(concept.links)))
        self.status.setText("  ·  ".join(words))

    def _enable(self):
        concept = self.concept
        rooms = bool(concept.spaces)
        self.act_regularise.setEnabled(rooms)
        self.act_validate.setEnabled(rooms)
        self.act_generate.setEnabled(rooms)
        self.act_generate_selection.setEnabled(bool(self.canvas.rooms))
        self.act_furnish.setEnabled(any(s.rect and not s.exterior for s in concept.spaces.values()))
        studied = any(s.furnish for s in concept.spaces.values())
        self.act_furnish_clear.setEnabled(studied)
        self.act_furnish_bim.setEnabled(studied and any(k.kind == "space" for k in concept.links))
        self.act_finish.setEnabled(any(s.rect and not s.exterior for s in concept.spaces.values()))   # (0.700)
        finished = any(s.finish for s in concept.spaces.values())
        self.act_finish_survey.setEnabled(finished)
        self.act_finish_clear.setEnabled(finished)
        self.act_finish_bim.setEnabled(finished and any(k.kind == "space" for k in concept.links))
        self.act_adopt.setEnabled(bool(concept.links))
        self.act_sample.setEnabled(not rooms)
        self.act_clear.setEnabled(not concept.empty())
        self.act_variant.setEnabled(rooms)

    def _selection_changed(self):
        self.side.refresh()
        self.panel._zone_buttons()
        self._enable()

    def _hint(self, text):
        if self.active:
            self.win.set_hint(text)

    def _tool_changed(self, tool):
        self.tools.show_tool(tool)
        if not self.canvas.template:
            self.canvas.ghost = None
            self.panel.tree.clearSelection()

    # ------------------------------------------------------------ the parameters' bar

    def context_items(self):
        from . import icons
        return [("title", t("mod.concept"), icons.module_icon("concept")), ("action", self.act_tools),
                ("separator",), ("action", self.act_regularise), ("action", self.act_validate),
                ("action", self.act_furnish), ("action", self.act_generate), ("separator",), ("action", self.act_3d),
                ("spacer",), ("action", self.act_more)]

    def _fill_more(self):
        menu = self.more_menu
        menu.clear()
        menu.addAction(self.act_generate_selection)
        menu.addAction(self.act_adopt)
        menu.addSeparator()
        menu.addAction(self.act_furnish_bim)            # (0.683) the furniture study: on to the BIM, shown, removed
        menu.addAction(self.act_furniture)
        menu.addAction(self.act_furnish_clear)
        menu.addSeparator()
        menu.addAction(self.act_finish)                 # (0.700) the finishes of the study: given, estimated, on to
        menu.addAction(self.act_finish_survey)          # the BIM, shown, removed
        menu.addAction(self.act_finish_bim)
        menu.addAction(self.act_finishes)
        menu.addAction(self.act_finish_clear)
        menu.addSeparator()
        menu.addAction(self.act_variant)
        variants = menu.addMenu(t("concept.act.variant_restore"))
        variants.setEnabled(bool(self.concept.variants))
        for variant in self.concept.variants:
            entry = variants.addMenu(variant.name)
            entry.addAction(t("concept.act.variant_use"),
                            lambda u=variant.uid: self.run("concept.variant.restore", {"uid": u}))
            entry.addAction(t("concept.act.variant_delete"),
                            lambda u=variant.uid: self.run("concept.variant.delete", {"uid": u}))
        menu.addSeparator()
        menu.addAction(self.act_fit)
        menu.addAction(self.act_relations)
        menu.addAction(self.act_grid)
        menu.addSeparator()
        menu.addAction(self.act_sample)
        menu.addAction(self.act_clear)

    def _toggle_relations(self):
        self.canvas.show_relations = self.act_relations.isChecked()
        self.canvas.update()

    def _toggle_grid(self):
        self.canvas.show_grid = self.act_grid.isChecked()
        self.canvas.update()

    def _toggle_furniture(self):
        self.canvas.show_furniture = self.act_furniture.isChecked()
        self.canvas.update()

    def _toggle_finishes(self):
        self.canvas.show_finishes = self.act_finishes.isChecked()
        self.canvas.update()

    # ------------------------------------------------------------ the tools

    def set_tool(self, tool):
        self.canvas.ghost = None
        self.canvas.set_tool("select" if tool == self.canvas.tool and not self.canvas.template else tool)
        self.canvas.setFocus()

    def set_relation_kind(self, kind):
        self.canvas.relation_kind = kind
        self.canvas.setFocus()

    def take(self, template_key):
        """A room of the library in hand: the next click on the board places it (again and again, until Esc)."""
        typ = self.panel.typology()
        tmpl = typ.template(template_key)
        if tmpl is None:
            return
        area = tmpl.area if tmpl.area > 0 else 12.0
        ratio = tmpl.ratio if tmpl.ratio > 0 else 1.25
        w = (area * ratio) ** 0.5
        self.canvas.set_tool("room", template=template_key)
        self.canvas.ghost = (w, area / w)
        self.tools.show_tool("room")
        self.canvas.setFocus()

    # ------------------------------------------------------------ the commands

    def run(self, command, params=None):
        """A command run as the architect's own (model/commands): what it refuses said in the balloon over the
        board. What it made is chosen (a room placed, a relation drawn)."""
        result = commands.run(self.doc, command, dict(params or {}), origin="manual")
        if not result.ok:
            self.win.message(result.message or result.error, warning=True)
            self.refresh_soon()                         # (a field written in vain: its value again)
            return result
        if command == "concept.space.create" and result.created:
            self.canvas.select(result.created[:1])
        elif command == "concept.relation.create" and result.created:
            self.canvas.select(relation=result.created[0])
        elif command == "concept.door.place" and result.data.get("relation"):       # (0.664) what was put: chosen
            self.canvas.select(relation=result.data["relation"])
        elif command == "concept.window.place" and result.data.get("window"):
            self.canvas.select(window=result.data["window"])
        elif command == "concept.site.set":
            self.canvas.fit()
        elif command in ("concept.sample.load", "concept.variant.restore"):
            self.canvas.fit()
        return result

    def _busy(self, command, params):
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            return self.run(command, params)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()

    def _ask(self, text):
        if self.confirm is not None:
            return bool(self.confirm(text))
        buttons = QtWidgets.QMessageBox.StandardButton
        return QtWidgets.QMessageBox.question(self.win, t("mod.concept"), text, buttons.Yes | buttons.No,
                                              buttons.No) == buttons.Yes

    def delete(self):
        """What is chosen on the board, deleted (a boundary: what was said of it taken back)."""
        self.canvas.delete_chosen()                     # (its commands come back through `run`: canvas.asked)

    def regularise(self, only=False):
        params = {"only": list(self.canvas.rooms)} if only and self.canvas.rooms else {}
        result = self._busy("concept.regularise", params)
        if result.ok:
            self.canvas.fit()
            self.win.message(t("concept.msg.regularised", n=len(result.changed), e=result.data.get("errors", 0),
                               w=result.data.get("warnings", 0)), warning=bool(result.data.get("errors")))
        return result

    def validate(self):
        result = self.run("concept.validate", {})
        if result.ok:
            self.win.message(t("concept.msg.validated", e=result.data["errors"], w=result.data["warnings"],
                               i=result.data["infos"]), warning=bool(result.data["errors"]))
        return result

    def generate(self, only=False):
        """BIM generated from the Concept (all of it, or the rooms chosen). Asked first only when elements made
        before would be removed from the model."""
        params = {"only": list(self.canvas.rooms)} if only and self.canvas.rooms else {}
        ahead = commands.run(self.doc, "concept.generate", dict(params), origin="manual", preview=True)
        if ahead.ok and not ahead.data.get("blocked"):
            will = ahead.data.get("will") or {}
            gone = {kind: will.get(kind, {}).get("remove", 0) for kind in concept_bim.ELEMENTS}
            if any(gone.values()) and not self._ask(t("concept.ask.remove", walls=gone["walls"],
                                                      doors=gone["doors"], windows=gone["windows"],
                                                      spaces=gone["spaces"], slabs=gone["slabs"],
                                                      floors=gone["floors"])):
                return None
        result = self._busy("concept.generate", params)
        if not result.ok:
            return result
        data = result.data
        made = sum(data[kind].get("created", 0) for kind in concept_bim.KINDS)
        if not (result.created or result.changed or result.removed):
            self.win.message(t("concept.msg.generated_nothing"))
        else:
            text = t("concept.msg.generated", rev=data.get("revision", 0), walls=data["walls"].get("created", 0),
                     doors=data["doors"].get("created", 0), windows=data["windows"].get("created", 0),
                     spaces=data["spaces"].get("created", 0), slabs=data["slabs"].get("created", 0),
                     floors=data["floors"].get("created", 0),
                     changed=len(result.changed), removed=len(result.removed))
            if data.get("refused"):
                text += " " + t("concept.msg.refused", n=len(data["refused"]))
            self.win.message(text, action=self.act_3d if made else None)
        return result

    def furnish(self):
        """(0.683) The rooms (those chosen, or all) furnished as a study: schematic pieces on the board, and where
        the function's equipment has no place said — nothing of the model, no wall, no opening is touched."""
        params = {"uids": list(self.canvas.rooms)} if self.canvas.rooms else {}
        result = self._busy("concept.furnish", params)
        if not result.ok:
            return result
        data = result.data
        if not data.get("studied"):
            self.win.message(t("concept.msg.furnished_none"), warning=True)
            return result
        if not self.act_furniture.isChecked():          # (asked for: shown)
            self.act_furniture.setChecked(True)
            self._toggle_furniture()
        text = t("concept.msg.furnished", fit=data.get("fit", 0))
        unfit = [r["name"] for r in data["rooms"] if not r["fits"]]
        if unfit:
            text += t("concept.msg.furnished_unfit", n=len(unfit), rooms=", ".join(unfit[:4]))
        if data.get("without_programme"):
            text += t("concept.msg.furnished_without", n=len(data["without_programme"]))
        if data.get("not_regular"):
            text += t("concept.msg.furnished_irregular", n=len(data["not_regular"]))
        self.win.message(text + ".", warning=bool(unfit))
        return result

    def furnish_clear(self):
        params = {"uids": list(self.canvas.rooms)} if self.canvas.rooms else {}
        result = self.run("concept.furnish.clear", params)
        if result.ok:
            self.win.message(t("concept.msg.furnish_cleared", n=len(result.changed)) if result.changed
                             else t("concept.msg.furnish_cleared_none"))
        return result

    def furnish_bim(self):
        """(0.683) The studies taken on to the model: the rooms generated from the rooms studied, furnished there
        with real pieces and verified again with the model's own dimensions."""
        params = {"uids": list(self.canvas.rooms)} if self.canvas.rooms else {}
        result = self._busy("concept.furnish.to_bim", params)
        if result.ok:
            text = t("concept.msg.furnish_bim", n=len(result.data["rooms"]), objects=result.data.get("objects", 0))
            if result.data.get("differs"):
                text += t("concept.msg.furnish_bim_differs", rooms=", ".join(result.data["differs"][:4]))
            self.win.message(text, warning=bool(result.data.get("differs")), action=self.act_3d)
        return result

    def finish(self):
        """(0.700) The rooms (those chosen, or all regular ones) given the finishes of their use's profile — the
        ones that have a profile keep it —, shown on the board with their estimate; nothing of the model touched."""
        params = {"uids": list(self.canvas.rooms)} if self.canvas.rooms else {}
        result = self._busy("concept.finish", params)
        if not result.ok:
            return result
        data = result.data
        if not data.get("given"):
            self.win.message(t("concept.msg.finished_none"), warning=True)
            return result
        if not self.act_finishes.isChecked():           # (asked for: shown)
            self.act_finishes.setChecked(True)
            self._toggle_finishes()
        floor = sum(r["net"] for r in data.get("totals") or () if r["role"] == "floor")
        walls = sum(r["net"] for r in data.get("totals") or () if r["role"] not in ("floor", "ceiling"))
        text = t("concept.msg.finished", n=data["given"], floor=number(floor, 1), walls=number(walls, 1))
        if data.get("without_profile"):
            text += t("concept.msg.finished_without", n=len(data["without_profile"]))
        self.win.message(text, action=self.act_finish_survey)
        return result

    def finish_clear(self):
        params = {"uids": list(self.canvas.rooms)} if self.canvas.rooms else {}
        result = self.run("concept.finish.clear", params)
        if result.ok:
            self.win.message(t("concept.msg.finish_cleared", n=len(result.changed)) if result.changed
                             else t("concept.msg.finish_cleared_none"))
        return result

    def finish_survey(self):
        """(0.700) The estimate of the study's finishes, room by room and in total, in a window of its own."""
        result = commands.run(self.doc, "concept.finish.survey", {}, origin="manual")
        if not result.ok:
            self.win.message(result.message or result.error, warning=True)
            return result
        if self.confirm is None:                        # (the tests read the answer: no window)
            FinishSurveyDialog(result.data, self.win).exec()
        return result

    def finish_bim(self):
        """(0.700) The finishes chosen taken on to the model: the rooms generated from them finished there by
        AutoFinishing, with the areas of the model beside the estimate."""
        params = {"uids": list(self.canvas.rooms)} if self.canvas.rooms else {}
        result = self._busy("concept.finish.to_bim", params)
        if result.ok:
            data = result.data
            text = t("concept.msg.finish_bim", n=len(data["rooms"]), made=len(result.created))
            if data.get("differs"):
                text += t("concept.msg.finish_bim_differs", rooms=", ".join(data["differs"][:4]))
            if data.get("waiting"):
                text += t("concept.msg.finish_bim_waiting", rooms=", ".join(w["name"] for w in data["waiting"][:4]))
            self.win.message(text, warning=bool(data.get("differs") or data.get("waiting")), action=self.act_3d)
        return result

    def adopt(self):
        result = self._busy("concept.adopt", {})
        if result.ok:
            data = result.data
            if not result.changed and not data.get("left"):
                self.win.message(t("concept.msg.adopt_nothing"))
            else:
                text = t("concept.msg.adopted", moved=len(data["moved"]), types=len(data["types"]),
                         doors=len(data["doors"]), names=len(data["names"]))
                if data.get("left"):
                    text += " " + t("concept.msg.adopt_left", n=len(data["left"]))
                self.win.message(text, warning=bool(data.get("left")))
        return result

    def clear(self):
        if self._ask(t("concept.ask.clear")):
            return self.run("concept.clear", {})
        return None

    def show_3d(self):
        """The model in the 3D view (the tab stays: the left bar's icon comes back to it)."""
        self.win.views.open(self.win._live_3d())
