"""(0.746) The «Zonas técnicas» panel (docs/ARQSYNTH_AUTOMEP.md §7-T; the request's §11 and §13): the places the networks may, should or may not go
through — drawn in the plan, or a room's outline —, the courettes the program proposes, and what the networks there are do against them.

A window on model/mep_zones.py, beside the «Centro MEP» at the foot. On the left the zones, what is to be looked at and what the program goes by with
no zone at all; on the right what the next zone is to be — or, with one chosen in the list, what it is: changed there, it changes at once. While it is
open the zones are seen over the model, each in its rule's colour; closed, the view is as it was."""

import time

from PySide6 import QtCore, QtGui, QtWidgets

from ..core.mep import zones as zn
from ..i18n import t
from ..ifc.edit import EditRefused
from ..model import commands, mep_zones as mz
from ..model.mep_commands import _n
from ..model.mep_zones_commands import fault_words, rule_words, where_words
from ..render.tech_zones import Shape
from ..tools import tech_zone as tool
from . import theme
from .mep_center import HEIGHT, KEY, QUICK, WAIT, Host, _dot, corners

COLUMNS = ("name", "rule", "where", "inside")
FORM = 470                      # px: the form's width
WIDEST = 3                      # networks on a line of it
ZONE, FAULT, SEEN, TOLD = "zone:", "fault:", "seen", "told"


class MepZones(QtWidgets.QDockWidget):
    def __init__(self, parent, host):
        super().__init__(t("mep.zp.title"), parent)
        self.setObjectName("mep_zones")
        self.host = host
        self.report = None
        self.took = 0.0                         # s: the last reading
        self.stale = True
        self.zone = None                        # the chosen zone's GlobalId; None: the form is of the next one
        self._told = []                         # what «Propor courettes» said, until something changes
        self._faults = []
        self._folded = {SEEN: False}            # the groups left open or closed
        self._uid = None
        self._filling = self._mine = False
        body = QtWidgets.QWidget()
        column = QtWidgets.QVBoxLayout(body)
        column.setContentsMargins(6, 4, 6, 4)
        column.setSpacing(4)
        row = QtWidgets.QHBoxLayout()
        self.buttons = {}
        for name, act in (("rect", lambda: self.draw("rect")), ("poly", lambda: self.draw("poly")), ("room", lambda: self.draw("room")), (None, None),
                          ("outline", self.outline), ("remove", self.remove), (None, None), ("propose", self.propose), ("check", self.refresh)):
            if name is None:
                row.addSpacing(8)
                continue
            b = QtWidgets.QPushButton(t("mep.zp." + name))
            b.setObjectName("mep_zones_" + name)
            b.setToolTip(t("mep.zp.tip." + name))
            b.clicked.connect(lambda _on=False, act=act: act())
            row.addWidget(b)
            self.buttons[name] = b
        self.summary = QtWidgets.QLabel()
        self.summary.setObjectName("mep_zones_summary")
        self.summary.setWordWrap(True)
        self.summary.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
        self.summary.setMinimumWidth(120)
        row.addSpacing(6)
        row.addWidget(self.summary, 1)
        column.addLayout(row)
        both = QtWidgets.QHBoxLayout()
        both.setSpacing(8)
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setObjectName("mep_zones_tree")
        self.tree.setHeaderLabels([t("mep.zp.col." + c) for c in COLUMNS])
        self.tree.header().setStretchLastSection(True)
        self.tree.setExpandsOnDoubleClick(False)
        self.tree.itemSelectionChanged.connect(self._chosen_changed)
        self.tree.itemDoubleClicked.connect(lambda item, _c: self._go(item))
        self.tree.itemExpanded.connect(lambda item: self._folded.__setitem__(item.data(0, KEY), True))
        self.tree.itemCollapsed.connect(lambda item: self._folded.__setitem__(item.data(0, KEY), False))
        both.addWidget(self.tree, 1)
        both.addWidget(self._form())
        column.addLayout(both, 1)
        self.setWidget(body)
        self.timer = QtCore.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(WAIT)
        self.timer.timeout.connect(self._again)
        self.looks = QtCore.QTimer(self)        # (another theme: its colours in the list)
        self.looks.setSingleShot(True)
        self.looks.timeout.connect(self._list)
        self.visibilityChanged.connect(self._shown)
        self.toggleViewAction().toggled.connect(lambda on: (corners(host.window, on, self), None if on else self._closed()))
        self.span.setCurrentIndex(self.span.findData(zn.KINDS[self.kind.currentData()][1]))        # (as is usual for the first kind)
        self._fill()

    # ---- the form
    def _form(self):
        box = QtWidgets.QScrollArea()
        box.setWidgetResizable(True)
        box.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        box.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        box.setFixedWidth(FORM)
        inner = QtWidgets.QWidget()
        grid = QtWidgets.QGridLayout(inner)
        grid.setContentsMargins(0, 0, 8, 0)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(4)
        self.title = QtWidgets.QLabel()
        self.title.setObjectName("mep_zones_title")
        font = self.title.font()
        font.setBold(True)
        self.title.setFont(font)
        grid.addWidget(self.title, 0, 0, 1, 4)
        self.kind, self.rule, self.span = (self._combo(what, keys) for what, keys in (("kind", zn.KINDS), ("rule", zn.RULES), ("span", zn.SPANS)))
        for k, key in enumerate(zn.RULES):
            self.rule.setItemIcon(k, _dot(mz.COLOURS[key]))
            self.rule.setItemData(k, t("mep.tz.tip." + key), QtCore.Qt.ItemDataRole.ToolTipRole)
        self.name = QtWidgets.QLineEdit()
        self.name.setObjectName("mep_zones_name")
        self.name.setPlaceholderText(t("mep.zp.name_auto"))
        self.name.editingFinished.connect(self._name_done)
        self.low, self.high = self._height("low", 0.0), self._height("high", 2.0)
        self.low_label, self.high_label = QtWidgets.QLabel(t("mep.zp.low")), QtWidgets.QLabel(t("mep.zp.high"))
        heights = QtWidgets.QHBoxLayout()
        for w in (self.low_label, self.low, self.high_label, self.high):
            heights.addWidget(w)
        heights.addStretch(1)
        for label, w, line, col, wide in (("kind", self.kind, 1, 0, 1), ("rule", self.rule, 1, 2, 1), ("span", self.span, 2, 0, 1), ("name", self.name, 3, 0, 3)):
            grid.addWidget(QtWidgets.QLabel(t("mep.zp." + label)), line, col)
            grid.addWidget(w, line, col + 1, 1, wide)
        grid.addLayout(heights, 2, 2, 1, 2)
        grid.addWidget(QtWidgets.QLabel(t("mep.zp.for")), 4, 0, QtCore.Qt.AlignmentFlag.AlignTop)
        self.groups = {}
        inside = QtWidgets.QGridLayout()
        inside.setHorizontalSpacing(10)
        inside.setVerticalSpacing(2)
        for k, g in enumerate(zn.GROUPS):
            check = QtWidgets.QCheckBox(t("mep.tz.group." + g))
            check.setObjectName("mep_zones_for_" + g)
            check.toggled.connect(lambda _on: self._edited("groups"))
            inside.addWidget(check, k // WIDEST, k % WIDEST, 1, 2 if g == "air" else 1)
            self.groups[g] = check
        self.every = QtWidgets.QLabel("({})".format(t("mep.zp.none_all")))
        inside.addWidget(self.every, len(zn.GROUPS) // WIDEST, WIDEST - 1)
        grid.addLayout(inside, 4, 1, 1, 3)
        self.said = QtWidgets.QLabel()          # (what the rule does)
        self.said.setObjectName("mep_zones_said")
        self.said.setWordWrap(True)
        grid.addWidget(self.said, 5, 0, 1, 4)
        grid.setRowStretch(6, 1)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        box.setWidget(inner)
        self.form = inner
        return box

    def _combo(self, what, keys):
        box = QtWidgets.QComboBox()
        box.setObjectName("mep_zones_" + what)
        box.setMinimumWidth(120)
        box.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        for key in keys:
            box.addItem(t("mep.tz.{}.{}".format(what, key)), key)
        box.currentIndexChanged.connect(lambda _k: self._edited(what))
        return box

    def _height(self, what, value):
        spin = QtWidgets.QDoubleSpinBox()
        spin.setObjectName("mep_zones_" + what)
        spin.setRange(-10.0, 20.0)
        spin.setDecimals(2)
        spin.setSingleStep(0.10)
        spin.setSuffix(" m")
        spin.setValue(value)
        spin.setKeyboardTracking(False)
        spin.valueChanged.connect(lambda _v: self._edited("own"))
        return spin

    def data(self):
        """What the form says: {kind, rule, span, groups, own}."""
        return {"kind": self.kind.currentData(), "rule": self.rule.currentData(), "span": self.span.currentData(),
                "groups": [g for g, c in self.groups.items() if c.isChecked()],
                "own": (self.low.value(), self.high.value()) if self.span.currentData() == "own" else (0.0, 0.0)}

    def _chosen(self):
        doc = self.host.doc()
        return mz.by_id(doc, self.zone) if self.zone and not getattr(doc, "loading", False) else None

    def _fill(self):
        """The form as the chosen zone is; with none, as it was."""
        zone = self._chosen()
        if zone is None:
            self.zone = None
        self._filling = True
        room = zone is not None and zone.source == "room"
        self.title.setText(t("mep.zp.new") if zone is None else "{} {}".format(t("mep.zp.chosen"), zone.name))
        if zone is not None:
            for box, value in ((self.kind, zone.kind), (self.rule, zone.rule), (self.span, zone.span)):
                box.setCurrentIndex(box.findData(value))
            for g, check in self.groups.items():
                check.setChecked(g in zone.groups)
            if zone.span == "own":
                self.low.setValue(zone.own[0])
                self.high.setValue(zone.own[1])
        self.name.setText("" if zone is None else zone.name)
        self._filling = False
        for w in (self.kind, self.rule, self.span, self.name, self.low, self.high, *self.groups.values()):
            w.setEnabled(not room)              # (a room called courette: changed as a room)
        self.buttons["outline"].setEnabled(zone is not None and not room)
        self.buttons["remove"].setEnabled(zone is not None and not room)
        self._looks()

    def _looks(self):
        own = self.span.currentData() == "own"
        for w in (self.low_label, self.low, self.high_label, self.high):
            w.setVisible(own)
        self.every.setVisible(self.rule.currentData() != "reserved")
        zone = self._chosen()
        self.said.setText(t("mep.zp.is_room") if zone is not None and zone.source == "room" else t("mep.tz.tip." + self.rule.currentData()))
        self.said.setStyleSheet("color: %s;" % theme.qcolor(theme.C["muted"]).name())

    def _edited(self, what):
        """Something of the form changed by hand: of the zone chosen, its own; else only what the next one will be."""
        if self._filling:
            return
        if what == "kind":                      # (its usual rule and height come with it)
            self._filling = True
            rule, span = zn.KINDS[self.kind.currentData()]
            self.rule.setCurrentIndex(self.rule.findData(rule))
            self.span.setCurrentIndex(self.span.findData(span))
            self._filling = False
        self._looks()
        self._apply()

    def _apply(self, name=None):
        zone, data = self._chosen(), self.data()
        if data["rule"] == "reserved" and not data["groups"]:
            self._say(t("mep.zp.need_groups"), "attention")
            return False
        if data["span"] == "own" and data["own"][1] - data["own"][0] < 0.05:
            self._say(t("mep.tz.err.heights"), "attention")
            return False
        if zone is None or zone.source == "room":
            self._words()
            return False
        return self._do(lambda: mz.change(self.host.doc(), zone.id, name=name, **data))

    def _name_done(self):
        zone, name = self._chosen(), self.name.text().strip()
        if zone is not None and name and name != zone.name:
            self._apply(name)

    # ---- what is done
    def _do(self, act):
        """A change of the project from here: listed at once."""
        self._mine = True
        try:
            out = act()
        except EditRefused as e:
            self.host.window.message(t("refuse." + e.code), warning=True)
            return None
        finally:
            self._mine = False
        self.refresh()
        return out

    def draw(self, shape):
        """The next zone drawn: in the plan of the storey in use."""
        window = self.host.window
        if not self.host.doc().storeys():
            return
        if not self.host.view.plan:
            window.set_plan(True)
        if not self.host.view.plan:
            window.message(t("mep.zp.need_plan"), warning=True)
            return
        tool.start(window, shape, self.make)

    def make(self, outline, room=None):
        """What the drawing tool gives: a zone made as the form says. Returns its GlobalId, or None."""
        doc, data, window = self.host.doc(), self.data(), self.host.window
        ring = mz.ring_of(outline)
        wrong = "mep.tz.err.outline" if ring is None else "mep.zp.need_groups" if data["rule"] == "reserved" and not data["groups"] else \
            "mep.tz.err.heights" if data["span"] == "own" and data["own"][1] - data["own"][0] < 0.05 else None
        if wrong:
            window.message(t(wrong), warning=True)
            return None
        storey = doc.ifc.space_info(room)["storey"] if room else None
        name = self.name.text().strip() if self._chosen() is None else ""
        guid = self._do(lambda: mz.add(doc, ring, name=name or None, storey=storey, **data))
        if guid:
            self.choose(guid)
            window.message(t("mep.zp.made", name=mz.by_id(doc, guid).name))
        return guid

    def outline(self):
        zone = self._chosen()
        if zone is not None and zone.source != "room":
            window = self.host.window
            if not self.host.view.plan or zone.span != "all" and zone.storey != self.host.doc().active_storey:
                self._to(zone)
            tool.edit(window, zone.id)

    def remove(self):
        zone = self._chosen()
        if zone is not None and zone.source != "room":
            self._do(lambda: mz.remove(self.host.doc(), [zone.id]))

    def propose(self):
        """«Propor courettes» run by the program's one engine of commands; what it says stays in the list until something changes."""
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            self._mine = True
            done = commands.run(self.host.doc(), "doc.mep.zones.propose", {})
        finally:
            self._mine = False
            QtWidgets.QApplication.restoreOverrideCursor()
        self._told = list(done.data.get("lines") or ()) if done.ok else []
        words = str(done.data.get("words") or "").lstrip(": ") if done.ok else done.message        # (after an automation's name: «: 1 …»)
        self.host.window.message(words[:1].upper() + words[1:], warning=not done.ok)
        self.refresh()
        if done.created:
            self.choose(done.created[0])
        return done

    # ---- read
    def changed(self):
        """The project changed: read again — another one's: nothing of the one before."""
        self.stale = True
        if self._uid is not None and getattr(self.host.doc(), "uid", None) != self._uid:
            self._uid = self.report = self.zone = None
            self.took, self._told, self._faults = 0.0, [], []
            self.tree.clear()
            self._say("")
            self._show_over(())
            self._fill()
        elif not self._mine:
            self._told = []
        if self.isVisible() and not self._mine:
            self.timer.start()

    def _again(self):
        if not self.stale or not self.isVisible():
            return
        if self.took <= QUICK:
            self.refresh()
            return
        self._say(t("mep.ce.stale"), "attention")

    def refresh(self):
        doc = self.host.doc()
        self.timer.stop()
        if getattr(doc, "loading", False):
            self._say(t("mep.ce.loading"))
            self.timer.start()
            return
        start = time.perf_counter()
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            self.report, self._seen = mz.report(doc), mz.seen(doc)
        except RuntimeError:                    # (the IFC still being read)
            self.report = None
            self.timer.start()
            return
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.took, self.stale, self._uid = time.perf_counter() - start, False, getattr(doc, "uid", None)
        self._list()
        self._fill()

    def _say(self, words, colour=None):
        self.summary.setText(words)
        self.summary.setToolTip(words)
        self.summary.setStyleSheet("color: %s;" % theme.qcolor(theme.C[colour]).name() if colour else "")

    def _words(self):
        """The line beside the buttons."""
        if self.report is None:
            return
        n, wrong = len(self.report.zones), len(self.report.problems)
        if not n:
            self._say(t("mep.zp.empty"))
            return
        count = lambda key, k: t(key + (".one" if k == 1 else ""), n=k)            # noqa: E731
        told = count("mep.zp.faults", wrong) if wrong else t("mep.zp.fine" if self.report.pieces else "mep.zp.waiting")
        self._say("{}, {}".format(count("mep.zp.summary", n), told), "attention" if wrong else None)

    # ---- the list
    def _list(self):
        r, doc = self.report, self.host.doc()
        if r is None:
            return
        kept = self.tree.currentItem().data(0, KEY) if self.tree.currentItem() is not None and self.tree.selectedItems() else None
        kept = ZONE + self.zone if self.zone else kept
        self._filling = True
        self.tree.clear()
        root = self.tree.invisibleRootItem()
        storeys = {s[0]: s[1] for s in doc.storeys()}
        for zone in r.zones:
            item = self._item(root, ZONE + zone.id, [zone.name, rule_words(zone), where_words(doc, zone, storeys), self._inside(zone)], kept)
            item.setIcon(0, _dot(mz.COLOURS[zone.rule]))
        self._faults = list(r.faults)
        colour = {"error": "fail", "warning": "attention"}
        for key, title, lines in ((TOLD, t("mep.zp.propose"), [(w.strip(), None) for w in self._told]),
                                  ("faults", t("mep.zp.wrong"), [(fault_words(doc, f), colour.get(f.level)) for f in r.faults]),
                                  (SEEN, t("mep.zp.seen"), [(t("mep.zp.seen." + what, n=n), None) for what, n in self._seen])):
            if not lines:
                continue
            group = self._item(root, key, [title], None, bold=True)
            for k, (words, ink) in enumerate(lines):
                item = self._item(group, (FAULT if key == "faults" else key + ":") + str(k), [words], kept)
                item.setFirstColumnSpanned(True)
                if ink:
                    item.setForeground(0, QtGui.QBrush(theme.qcolor(theme.C[ink])))
            group.setFirstColumnSpanned(True)
            group.setExpanded(self._folded.get(key, True))
        for col, most in ((0, 260), (1, 240), (2, 240)):
            self.tree.resizeColumnToContents(col)
            self.tree.setColumnWidth(col, min(max(self.tree.columnWidth(col) + 12, 110), most))
        self._filling = False
        self._words()
        self._show_over(r.zones)

    def _item(self, parent, key, words, kept, bold=False):
        item = QtWidgets.QTreeWidgetItem(parent, words)
        item.setData(0, KEY, key)
        for k, w in enumerate(words):
            item.setToolTip(k, w)
        if bold:
            font = item.font(0)
            font.setBold(True)
            item.setFont(0, font)
        if key == kept:
            self.tree.setCurrentItem(item)
        return item

    def _inside(self, zone):
        """«Água 2,3 m, Esgotos 6 m» — of a courette, how many go up in it and how much of it they take."""
        r = self.report
        if zone.id in r.filled:
            n = r.upright.get(zone.id, 0)
            return t("mep.zp.in_shaft" + (".one" if n == 1 else ""), n=n, p=_n(100 * r.filled[zone.id], 0))
        return ", ".join("{} {} m".format(t("mep.tz.group." + g), _n(m, 1 if m >= 1 else 2)) for g, m in r.inside.get(zone.id, {}).items() if m >= zn.LEAST)

    def _key(self, item):
        return str(item.data(0, KEY) or "")

    def _fault(self, item):
        key = self._key(item)
        k = int(key[len(FAULT):]) if key.startswith(FAULT) else -1
        return self._faults[k] if 0 <= k < len(self._faults) else None

    def _chosen_changed(self):
        if self._filling:
            return
        item = next(iter(self.tree.selectedItems()), None)
        key, fault = (self._key(item), self._fault(item)) if item is not None else ("", None)
        self.zone = key[len(ZONE):] if key.startswith(ZONE) else fault.zone.id if fault is not None else None
        if fault is not None:
            self.host.choose(fault.elements)
        self._fill()
        self._show_over(self.report.zones if self.report is not None else ())

    def choose(self, guid):
        """A zone chosen in the list, as with a click (None: none)."""
        self.zone = guid
        self._list()
        self._fill()
        self._show_over(self.report.zones if self.report is not None else ())

    def _go(self, item):
        """Two clicks: the zone — or what is wrong with it — framed."""
        fault = self._fault(item)
        if fault is not None and fault.elements:
            self.host.go(fault.elements)
        elif self._chosen() is not None:
            self._to(self._chosen())

    def _to(self, zone):
        doc, window, view = self.host.doc(), self.host.window, self.host.view
        if zone.span != "all" and zone.storey and zone.storey != doc.active_storey:
            window.set_active_storey(zone.storey)
            window.open_view("plan", zone.storey)
        elif not view.plan:
            window.set_plan(True)
        x0, y0, x1, y1 = zone.polygon.buffer(1.5).bounds
        level = next((s[2] for s in doc.storeys() if s[0] == doc.active_storey), 0.0)
        view.zoom_box(((x0, y0, level), (x1, y1, level + 0.1)))

    # ---- over the model
    def _show_over(self, zones):
        self.host.view.set_tech_zones(tuple(Shape(z.id, z.outline, z.low, z.high, mz.COLOURS[z.rule], z.name, z.id == self.zone) for z in zones)
                                      if self.isVisible() or self._opening() else None)

    def _opening(self):
        return self.toggleViewAction().isChecked()          # (behind another of the foot's tabs: still open)

    def _shown(self, on):
        if on and self.stale:
            self.refresh()
        elif on and self.report is not None:
            self._show_over(self.report.zones)

    def _closed(self):
        """The view as it was, and no drawing tool left in the hand."""
        self.host.view.set_tech_zones(None)
        window = self.host.window
        if getattr(window.tool, "name", None) in (tool.TOOL, tool.EDIT):
            window.set_tool("select")

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QtCore.QEvent.Type.StyleChange and self.report is not None:
            self.looks.start(0)
            self._looks()


def show(window):
    """The panel of a window shown, made the first time it is asked for: at the foot, beside the «Centro MEP»."""
    panel = getattr(window, "mep_zones", None)
    first = panel is None
    if first:
        panel = window.mep_zones = MepZones(window, Host(window))
        window.addDockWidget(QtCore.Qt.DockWidgetArea.BottomDockWidgetArea, panel)
        beside = next((p for p in (getattr(window, n, None) for n in ("mep_center", "verify_panel")) if p is not None), None)
        if beside is not None:
            window.tabifyDockWidget(beside, panel)
        window.doc.subscribe(lambda changed, removed: panel.changed())
        if hasattr(window, "panels_menu"):
            window.panels_menu.addAction(panel.toggleViewAction())
    corners(window, True, panel)
    panel.show()
    panel.raise_()
    if first:
        window.resizeDocks([panel], [HEIGHT], QtCore.Qt.Orientation.Vertical)
    if panel.stale:
        panel.refresh()
    return panel