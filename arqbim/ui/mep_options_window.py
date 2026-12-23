"""(0.729) The alternatives of the water and drainage side by side (docs/ARQSYNTH_AUTOMEP.md §7-F; the request's §45,
§46): for each, its networks drawn in three dimensions over the building's plans — turned with the mouse, all together —,
what it takes, where it wins and loses, its checks; and under them the architect's own priorities, which choose at once
among the layouts already studied, and the list of those and of the ones kept with the project.

Nothing here works anything out: model/mep_options.py does, and what is accepted is made by the automation «Gerar águas e
esgotos», in one undo step, as if chosen there."""

import math

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from ..core.mep import options as op
from ..i18n import t
from ..ifc.systems import SYSTEMS
from ..model import commands
from ..model import mep_options as mo
from ..model import mep_options_commands as words
from ..model.mep_budget import written
from ..model.mep_commands import _n, _system
from . import theme

GENERATE = "native:gerar_aguas_esgotos"
KEY = QtCore.Qt.ItemDataRole.UserRole
COLUMN, NAMES, MOST_WIDTH, HEIGHT = 196, 128, 1240, 760     # px: a column and the rows' names at the least, the window at the most
PICTURE = 190                                   # px: a drawing's height
VIEW = (math.radians(-60.0), math.radians(28.0))        # where the drawings are first seen from: (round, up)
# the rows: (name, what it reads of an alternative, digits, whether less is better)
ROWS = (
    ("pipe", lambda a: a.made.pipe, 1),
    ("joints", lambda a: a.made.pieces, 0),
    ("cost", lambda a: a.made.cost, 2),          # (0.744: only when the pipes have their prices)
    ("stacks", lambda a: a.made.stacks, 0),
    ("walls", lambda a: a.made.clashes.get("partition", 0) + a.made.clashes.get("bearing_wall", 0), 0),
    ("slabs", lambda a: a.made.clashes.get("slab_passage", 0), 0),
    ("conflicts", lambda a: a.made.conflicts, 0),
    ("living", lambda a: a.candidate.numbers.living if a.candidate is not None else None, 1),
    ("needed", lambda a: a.made.needed, 0),
    ("wait", lambda a: a.made.wait, 0),
    ("thick", lambda a: a.made.thick or None, 1),
    ("unjoined", lambda a: a.made.unjoined, 0),
)
ALWAYS = ("pipe", "conflicts")                  # told also when they are none


class Turn(QtCore.QObject):
    """Where the drawings are seen from: the same for all."""
    changed = QtCore.Signal()

    def __init__(self):
        super().__init__()
        self.round, self.up = VIEW

    def by(self, dx, dy):
        self.round += dx
        self.up = min(max(self.up + dy, 0.05), math.pi / 2)
        self.changed.emit()

    def reset(self):
        self.round, self.up = VIEW
        self.changed.emit()

    def flat(self, points):
        """The points (n, 3) as seen, without perspective: (n, 3) across, down, depth."""
        p = np.asarray(points, dtype=float).reshape(-1, 3)
        c, s = math.cos(self.round), math.sin(self.round)
        x, y = p[:, 0] * c + p[:, 1] * s, -p[:, 0] * s + p[:, 1] * c
        u, v = math.sin(self.up), math.cos(self.up)
        return np.column_stack((x, -(y * u + p[:, 2] * v), -y * v + p[:, 2] * u))


class NetPicture(QtWidgets.QWidget):
    """Networks drawn as lines, in their systems' colours, as thick as their pipes; the rooms of each storey under them
    in grey; a ring where something conflicts. Dragging turns it (and the others); a double click puts it back."""

    def __init__(self, turn, read, made, parent=None):
        super().__init__(parent)
        self.turn, self.made, self._from = turn, made, None
        self.setMinimumSize(120, PICTURE)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
        self.setCursor(QtCore.Qt.CursorShape.OpenHandCursor)
        self.setToolTip(t("mep.opt.ui.tip.turn"))
        heights = [v.z for v in read.levels]
        self.rooms = [np.array([(float(x), float(y), heights[r.storey]) for x, y in r.outline]) for r in read.rooms]
        ends = [p for a, b, _s, _mm in made.lines for p in (a, b)] + [p for room in self.rooms for p in room]
        box = np.array(ends if ends else [(0.0, 0.0, 0.0), (1.0, 1.0, 1.0)], dtype=float)
        self.middle = (box.min(0) + box.max(0)) / 2.0
        low, high = box.min(0), box.max(0)
        self.corners = np.array([[x, y, z] for x in (low[0], high[0]) for y in (low[1], high[1])
                                 for z in (low[2], high[2])]) - self.middle
        turn.changed.connect(self.update)

    def mousePressEvent(self, event):
        self._from = event.position()

    def mouseMoveEvent(self, event):
        if self._from is not None and event.buttons() & QtCore.Qt.MouseButton.LeftButton:
            step, self._from = event.position() - self._from, event.position()
            self.turn.by(-0.01 * step.x(), 0.01 * step.y())

    def mouseReleaseEvent(self, _event):
        self._from = None

    def mouseDoubleClickEvent(self, _event):
        self.turn.reset()

    def wheelEvent(self, event):
        event.ignore()                              # (the window scrolls)

    def paintEvent(self, _event):
        paint = QtGui.QPainter(self)
        paint.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        area = QtCore.QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        paint.setPen(QtGui.QPen(QtGui.QColor("#c9ccd1"), 1.0))
        paint.setBrush(QtGui.QColor("#ffffff"))
        paint.drawRect(area)
        seen = self.turn.flat(self.corners)
        low, high = seen[:, :2].min(0), seen[:, :2].max(0)
        scale = min((area.width() - 16) / max(high[0] - low[0], 0.1), (area.height() - 16) / max(high[1] - low[1], 0.1))
        centre = np.array([area.center().x(), area.center().y()]) - (low + high) / 2.0 * scale

        def on(points):
            return self.turn.flat(np.asarray(points, dtype=float).reshape(-1, 3) - self.middle)

        def at(p):
            return QtCore.QPointF(p[0] * scale + centre[0], p[1] * scale + centre[1])
        paint.setPen(QtGui.QPen(QtGui.QColor("#c3c7cd"), 0.8))
        paint.setBrush(QtGui.QColor(120, 130, 145, 14))
        for room in self.rooms:
            paint.drawPolygon(QtGui.QPolygonF([at(p) for p in on(room)]))
        paint.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        lines = []
        for a, b, system, mm in self.made.lines:
            p, q = on([a, b])
            lines.append((p[2] + q[2], p, q, system, mm))
        for _depth, p, q, system, mm in sorted(lines, key=lambda x: x[0]):
            pen = QtGui.QPen(QtGui.QColor(SYSTEMS[system][3]), min(max(mm / 25.0, 1.0), 3.6))
            pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
            paint.setPen(pen)
            paint.drawLine(at(p), at(q))
        paint.setPen(QtGui.QPen(QtGui.QColor("#d64545"), 1.6))
        for spot in self.made.spots:
            paint.drawEllipse(at(on([spot])[0]), 5.0, 5.0)
        paint.end()


def _label(text="", name="", bold=False, muted=False):
    label = QtWidgets.QLabel(text)
    label.setWordWrap(True)
    label.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
    label.setAlignment(QtCore.Qt.AlignmentFlag.AlignTop | QtCore.Qt.AlignmentFlag.AlignLeft)
    if name:
        label.setObjectName(name)
    style = ("font-weight: 600;" if bold else "") + ("color: %s;" % theme.qcolor(theme.C["muted"]).name() if muted else "")
    if style:
        label.setStyleSheet(style)
    return label


class CompareNetworks(QtWidgets.QDialog):
    def __init__(self, parent, doc, found, what, use, sides=None):
        """found: mo.Compared; use(inputs): what is accepted made — the automation's own inputs; its Run. sides: {"water_side",
        "sewer_side"} said for the comparison, taken along with what is accepted."""
        super().__init__(parent)
        self.sides = {k: v for k, v in (sides or {}).items() if v}
        self.doc, self.found, self.what, self.use = doc, found, what, use
        self.turn = Turn()
        self.setObjectName("mep_options")
        self.setWindowTitle(t("mep.opt.ui.title"))
        column = QtWidgets.QVBoxLayout(self)
        column.setContentsMargins(10, 8, 10, 8)
        self.grid_host = QtWidgets.QWidget()
        self.grid = QtWidgets.QGridLayout(self.grid_host)
        self.grid.setContentsMargins(0, 0, 6, 0)
        self.grid.setHorizontalSpacing(12)
        self.grid.setVerticalSpacing(4)
        self.columns = []                           # [{"one", "picture", "values": {row: QLabel}, "use", "keep"}]
        self._fill_grid()
        self.area = QtWidgets.QScrollArea()
        self.area.setObjectName("mep_options_area")
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.area.setWidget(self.grid_host)
        column.addWidget(self.area, 3)
        self.why = _label("\n".join(words.reason(found) + words.lacks(found)), "mep_options_why")
        column.addWidget(self.why)
        column.addLayout(self._own_row(), 1)
        self.notes = _label(" ".join(words.notes(found, what)), "mep_options_notes", muted=True)
        column.addWidget(self.notes)
        bottom = QtWidgets.QHBoxLayout()
        self.part = QtWidgets.QComboBox()           # (the whole, or the water or the drainage alone)
        self.part.setObjectName("mep_options_part")
        for key in ("all", "water", "drains") if what == "all" else (what,):
            self.part.addItem(t("mep.opt.ui.part." + key), key)
        self.part.setToolTip(t("mep.opt.ui.tip.part"))
        bottom.addWidget(QtWidgets.QLabel(t("mep.opt.ui.part")))
        bottom.addWidget(self.part)
        bottom.addStretch(1)
        close = QtWidgets.QPushButton(t("mep.opt.ui.close"))
        close.setObjectName("mep_options_close")
        close.clicked.connect(self.reject)
        bottom.addWidget(close)
        column.addLayout(bottom)
        self._fill_list()
        n = len(self.columns)
        self.resize(MOST_WIDTH if n > 3 else 900 + 120 * (n - 2) if n > 2 else 900, HEIGHT)

    # ---- the alternatives, a column each
    def _fill_grid(self):
        grid, cards = self.grid, self.found.cards
        names = [name for name, value, _d in ROWS if name in ALWAYS or any(value(a) for a in cards)]
        rows = ["how", "gains", "loses"] + names + ["sizes", "checks"]
        for r, name in enumerate(rows):
            grid.addWidget(_label(t("mep.opt.ui.row." + name), muted=True), 3 + r, 0)
        grid.setColumnMinimumWidth(0, NAMES)
        best = {}
        for name, value, digits in ROWS:
            values = [value(a) for a in cards]
            if name in names and all(v is not None for v in values):
                shown = [round(v, digits) for v in values]
                best[name] = min(shown) if min(shown) < max(shown) else None
        for k, one in enumerate(cards, 1):
            head = words.title(one)
            top = _label(("★ " if one is self.found.best else "") + head, "mep_options_name", bold=True)
            if one is self.found.best:
                top.setToolTip(t("mep.opt.recommended"))
            grid.addWidget(top, 0, k)
            picture = NetPicture(self.turn, self.found.explored.read, one.made)
            grid.addWidget(picture, 1, k)
            values = {"how": _label("\n".join(words.how(one.recipe, self.what)))}
            for name, value, digits in ROWS:
                if name not in names:
                    continue
                v = value(one)
                good = best.get(name) is not None and v is not None and round(v, digits) == best[name]
                values[name] = _label("—" if v is None else t("mep.opt.ui.unit." + name, v=written(v, one.made.coin) if name == "cost" else _n(v, digits)), bold=good)
            sizes = {}
            for by in one.made.lengths.values():
                for mm, m in by.items():
                    sizes[mm] = sizes.get(mm, 0.0) + m
            values["sizes"] = _label(", ".join("Ø{} {} m".format(mm, _n(m, 0)) for mm, m in sorted(sizes.items())))
            values["sizes"].setToolTip("\n".join("{}: {}".format(_system(s), ", ".join(
                "Ø{} {} m".format(mm, _n(m)) for mm, m in sorted(by.items()))) for s, by in one.made.lengths.items()))
            values["checks"] = _label("\n".join(words.checks(one.made)))
            for row, those in (("gains", one.pros), ("loses", one.cons)):
                values[row] = _label(", ".join(t("mep.opt.ui.in." + code) for code, _v, _o in those) or "—")
                values[row].setToolTip("\n".join(words.merits(one)[row == "loses"]))
            for r, name in enumerate(rows):
                grid.addWidget(values[name], 3 + r, k)
            buttons = QtWidgets.QHBoxLayout()
            use = QtWidgets.QPushButton(t("mep.opt.ui.use"))
            use.setObjectName("mep_options_use_{}".format(k))
            use.clicked.connect(lambda _on=False, one=one: self.accept_one(one))
            use.setEnabled(mo.NOW not in one.profiles)
            keep = QtWidgets.QPushButton(t("mep.opt.ui.keep"))
            keep.setToolTip(t("mep.opt.ui.tip.keep"))
            keep.clicked.connect(lambda _on=False, one=one: self.keep(one))
            buttons.addWidget(use, 3)
            buttons.addWidget(keep, 2)
            grid.addLayout(buttons, 2, k)
            grid.setColumnStretch(k, 1)
            grid.setColumnMinimumWidth(k, COLUMN)
            self.columns.append({"one": one, "picture": picture, "values": values, "use": use, "keep": keep})
        grid.setRowStretch(4 + len(rows), 1)

    # ---- the architect's own priorities, and everything studied
    def _own_row(self):
        row = QtWidgets.QHBoxLayout()
        box = QtWidgets.QGroupBox(t("mep.opt.ui.own"))
        form = QtWidgets.QFormLayout(box)
        self.sliders = {}
        wants = self.found.explored.place.get("wants") or {}
        for key in op.WANTS:
            if key != "work" and "cold" not in mo.WHAT[self.what]:
                continue                            # (the drainage alone: only the holes and the pipe are its)
            slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
            slider.setObjectName("mep_options_want_" + key)
            slider.setRange(0, op.MOST)
            slider.setValue(int(wants.get(key, 0)))
            slider.setMinimumWidth(120)
            slider.setToolTip(t("mep.opt.ui.tip.want." + key))
            slider.valueChanged.connect(lambda _v: self._weighed())
            form.addRow(t("mep.opt.ui.want." + key), slider)
            self.sliders[key] = slider
        row.addWidget(box, 2)
        side = QtWidgets.QVBoxLayout()
        self.list = QtWidgets.QTreeWidget()
        self.list.setObjectName("mep_options_list")
        self.list.setRootIsDecorated(False)
        self.list.setHeaderLabels([t("mep.opt.ui.col." + c) for c in ("layout", "against", "who")])
        self.list.setMinimumHeight(96)
        self.list.currentItemChanged.connect(lambda _a, _b: self._listed())
        side.addWidget(self.list, 1)
        under = QtWidgets.QHBoxLayout()
        self.slow = QtWidgets.QCheckBox(t("mep.opt.ui.slow", v=_n(op.QUIET)))
        self.slow.setObjectName("mep_options_slow")
        self.slow.setToolTip(t("mep.opt.ui.tip.slow"))
        self.slow.setVisible("cold" in mo.WHAT[self.what])
        under.addWidget(self.slow, 1)
        self.forget_button = QtWidgets.QPushButton(t("mep.opt.ui.forget"))
        self.forget_button.setObjectName("mep_options_forget")
        self.forget_button.clicked.connect(lambda _on=False: self.forget())
        under.addWidget(self.forget_button)
        self.use_listed = QtWidgets.QPushButton(t("mep.opt.ui.use_listed"))
        self.use_listed.setObjectName("mep_options_use_listed")
        self.use_listed.clicked.connect(lambda _on=False: self.accept_listed())
        under.addWidget(self.use_listed)
        side.addLayout(under)
        row.addLayout(side, 5)
        return row

    def wants(self):
        return {key: self.sliders[key].value() if key in self.sliders else 0 for key in op.WANTS}

    def _fill_list(self):
        """The layouts studied that may stand, and the alternatives kept: {"recipe", "name", "candidate"} each."""
        x = self.found.explored
        self.list.blockSignals(True)
        self.list.clear()
        who = {}
        for one in self.found.cards:
            for c in x.standing:
                if one.candidate is c:
                    who.setdefault(id(c), []).extend(p for p in one.profiles if p != mo.NOW)
        for c in x.standing:
            recipe = mo.Recipe(c.choice.stacks, c.choice.ways)
            item = QtWidgets.QTreeWidgetItem([words.brief(recipe, self.what), words.against(c, x.found[0], self.what),
                                              ", ".join(words.profile_name(p) for p in dict.fromkeys(who.get(id(c), ())))])
            item.setData(0, KEY, {"recipe": recipe, "candidate": c})
            if not c.efficient:
                item.setToolTip(1, t("mep.opt.ui.beaten"))
            self.list.addTopLevelItem(item)
        for row in mo.kept(self.doc):
            if row["what"] != self.what:
                continue
            said = row.get("measured") or {}
            item = QtWidgets.QTreeWidgetItem([
                "«{}»: {}".format(row["name"], words.brief(mo.recipe_of(row), self.what)),
                ", ".join(([t("mep.opt.ui.unit.pipe", v=_n(said["pipe"]))] if said.get("pipe") else [])
                          + [t("mep.opt.still" if mo.still(x, row) else "mep.opt.changed")]), t("mep.opt.ui.kept")])
            item.setData(0, KEY, {"recipe": mo.recipe_of(row), "name": row["name"], "profile": row.get("profile") or ""})
            self.list.addTopLevelItem(item)
        for c in range(3):
            self.list.resizeColumnToContents(c)
        self.list.setColumnWidth(0, min(self.list.columnWidth(0) + 8, 330))
        self.list.setColumnWidth(1, min(self.list.columnWidth(1) + 8, 400))
        self.list.blockSignals(False)
        self._weighed() if any(self.wants().values()) else self._listed()

    def _weighed(self):
        """The priorities moved: the layout they prefer chosen in the list (none moved: none chosen)."""
        if not any(self.wants().values()):
            self.list.setCurrentItem(None)
            self._listed()
            return
        best = self.found.explored.pick(op.CUSTOM, self.wants())
        for k in range(self.list.topLevelItemCount()):
            item = self.list.topLevelItem(k)
            if item.data(0, KEY).get("candidate") is best:
                self.list.setCurrentItem(item)
                self.list.scrollToItem(item)
        self._listed()

    def listed(self):
        item = self.list.currentItem()
        return item.data(0, KEY) if item is not None else None

    def _listed(self):
        row = self.listed()
        self.use_listed.setEnabled(row is not None)
        self.forget_button.setEnabled(bool(row and row.get("name")))
        if row and row.get("name"):
            self.slow.setChecked(bool(row["recipe"].velocity))

    # ---- used, kept
    def inputs(self, recipe, profile="", wants=None):
        """The automation's inputs that make this alternative. Only a part of it taken: no profile is told — the other part
        is organised as it was."""
        what = self.part.currentData()
        if what != self.what:
            profile, wants = "", None
        out = {"what": what, **self.sides, "profile": profile or "", "wants": [wants[k] for k in op.WANTS] if wants else []}
        if "drains" in mo.WHAT[what]:
            out["stacks"] = recipe.stacks or "usual"
        if "cold" in mo.WHAT[what]:
            out.update(ways=recipe.ways or "usual", velocity=recipe.velocity or -1.0)
        return out

    def accept_one(self, one):
        chosen = self.found.by if one is self.found.best else next((p for p in one.profiles if p != mo.NOW), "")
        return self._use(self.inputs(one.recipe, chosen, self.wants() if chosen == op.CUSTOM else None))

    def accept_listed(self):
        row = self.listed()
        if row is None:
            return None
        recipe = mo.Recipe(row["recipe"].stacks, row["recipe"].ways, op.QUIET if self.slow.isChecked() else 0.0)
        own = any(self.wants().values()) and row.get("candidate") is not None \
            and row["candidate"] is self.found.explored.pick(op.CUSTOM, self.wants())
        return self._use(self.inputs(recipe, op.CUSTOM if own else row.get("profile", ""), self.wants() if own else None))

    def _use(self, inputs):
        run = self.use(inputs)
        if run is not None and run.ok:
            self.accept()
        return run

    def keep(self, one, name=None):
        if name is None:
            name, ok = QtWidgets.QInputDialog.getText(self, t("mep.opt.ui.keep"), t("mep.opt.ui.ask_name"),
                                                      text=words.title(one))
            if not ok:
                return None
        r = one.recipe
        done = commands.run(self.doc, "doc.mep.alternatives.keep", {
            "name": str(name), "what": self.what, "stacks": r.stacks, "ways": r.ways, "velocity": r.velocity,
            "profile": next((p for p in one.profiles if p != mo.NOW), ""), "measured": words._measured(one.made), **self.sides})
        return self._listed_again(done)

    def forget(self):
        row = self.listed()
        if row is None or not row.get("name"):
            return None
        return self._listed_again(commands.run(self.doc, "doc.mep.alternatives.forget", {"name": row["name"]}))

    def _listed_again(self, done):
        if done.ok:
            self._fill_list()
        else:
            QtWidgets.QMessageBox.warning(self, t("mep.opt.ui.title"), done.message)
        return done


# ---------------------------------------------------------------- opened

def compare(parent, doc, what="all", progress=True, sides=None):
    """The comparison worked out with a progress window: mo.Compared, or None (given up; nothing to compare)."""
    dialog = None
    if progress:
        dialog = QtWidgets.QProgressDialog(t("mep.opt.ui.title"), t("auto.cancel"), 0, 100, parent)
        dialog.setWindowTitle(t("mep.opt.ui.title"))
        dialog.setWindowModality(QtCore.Qt.WindowModality.WindowModal)
        dialog.setMinimumDuration(0)
        dialog.setAutoClose(False)
        dialog.setAutoReset(False)

    def step(done, of, doing, profile):
        if dialog is None:
            return
        if dialog.wasCanceled():
            raise mo.Cancelled()
        dialog.setMaximum(max(of, 1))
        dialog.setValue(done)
        if doing:
            dialog.setLabelText(t("mep.opt.ui.doing." + doing, k=done + 1,
                                  name=words.profile_name(profile) if profile else ""))
        QtWidgets.QApplication.processEvents()
        if dialog.wasCanceled():
            raise mo.Cancelled()
    try:
        return mo.compare(doc, what, words.sides_of(sides or {}), step=step, label=t("mep.cmd.water"))
    except mo.Cancelled:
        return None
    finally:
        if dialog is not None:
            dialog.close()
            dialog.deleteLater()


def show(panel, inputs, window=True):
    """The window over the Automation panel's own, for its document; what is accepted runs there. The dialog, or None:
    given up, nothing to compare — said in the panel —, or only the panel's text wanted (window false)."""
    doc, what = panel.doc(), inputs.get("what") or "all"
    sides = {k: inputs[k] for k in words.SIDES if inputs.get(k)}
    if doc is None or getattr(doc, "loading", False):
        panel.message(t("auto.loading"), True)
        return None
    found = compare(panel.window(), doc, what, panel.show_progress, sides)
    if found is None:
        panel.result.setPlainText(t("mep.opt.ui.given_up"))
        return None
    if not found.alternatives:
        there = found.explored.read
        name = t("mep.opt.ui.title")
        panel.result.setPlainText(name + (t("mep.data.water_outside", n=len(there.outside)) if there.outside else
                                          t("mep.data.water_nothing")))
        return None
    panel.result.setPlainText("\n".join([t("mep.opt.ui.title") + t(
        "mep.data.alternatives", n=len(found.alternatives), laid=found.explored.laid)] + words.text(found, what, mo.kept(doc))))
    if not window:
        return None
    dialog = CompareNetworks(panel.window(), doc, found, what, lambda inputs: panel._run(
        GENERATE, dict(inputs, size=True), panel.context(), False), sides)
    dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.setWindowModality(QtCore.Qt.WindowModality.WindowModal)
    dialog.open()
    return dialog
