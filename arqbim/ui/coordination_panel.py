"""(0.740) The «Coordenação» panel (docs/ARQSYNTH_AUTOCOORDINATION.md §4-B; the request's §24, §25, §30): the list of what is out
of date always at hand, at the foot of the window beside the Verifier's. A line chosen chooses its elements; clicked twice,
the view goes to them, or opens the plan or the sheet it speaks of. Filters by weight, module and storey. The sheets that
show what changed.

(0.745) Two tabs more, about the element chosen in the view: ui/coordination_pages.py.

It is a window on model/coordination_watch.py: it works nothing out. After a change, once nobody touches the mouse or the
keyboard, the modules the change may have touched are read again, one at a time; one that takes long waits for «Verificar» and
is said to. It changes nothing in the project: «Atualizar o que é seguro» runs in the Automation panel, where it says what it
did, and a line's «Resolver» only takes there."""

import contextlib
import time
from types import SimpleNamespace

from PySide6 import QtCore, QtGui, QtWidgets

from ..core.coordination import levels as lv
from ..i18n import t
from ..model import coordination as co
from ..model import coordination_watch as cw
from . import coordination_pages as pages
from . import theme
from .mep_center import Host as ViewHost
from .mep_center import corners

KEY = QtCore.Qt.ItemDataRole.UserRole
OPEN = KEY + 1
REST = 1.0                  # s with nobody at the mouse or the keyboard before anything is read by itself
TICK = 250                  # ms between looks at whether it is so
HEIGHT = 280                # px, when it is first shown
COLUMNS = ("what", "module", "where", "solve")
LEVEL_COLOUR = {lv.CONFLICT: "fail", lv.REVIEW: "attention"}
OF_A_HAND = (QtCore.QEvent.Type.MouseMove, QtCore.QEvent.Type.MouseButtonPress, QtCore.QEvent.Type.MouseButtonRelease,
             QtCore.QEvent.Type.Wheel, QtCore.QEvent.Type.KeyPress, QtCore.QEvent.Type.KeyRelease)
NO_STOREY = ""
MANY = 4                    # more modules than this waiting: they are told in one line, folded — the rest of the list stays in sight


class Host(ViewHost):
    """What the panel asks of the window it is in (the same as the «Centro MEP»'s, and the views, the sheets, the
    automations)."""

    def choose(self, ids):
        rooms = cw.rooms_in(self.doc(), ids)
        super().choose(ids)
        if rooms or self.view.selected_rooms:
            self.view.select_rooms(set(rooms))

    def go(self, ids):
        """The elements — or the rooms, in their plan — chosen and framed."""
        rooms = cw.rooms_in(self.doc(), ids)
        if rooms and not any(self.doc().get(g) is not None for g in ids):
            storey = self.doc().ifc.space_storey(rooms[0])
            self.window._verify_goto(SimpleNamespace(subject=SimpleNamespace(elements=rooms, storey=storey)))
            return
        super().go(ids)

    def open(self, view):
        """A view ("plan", storey), ("section", name), ("elevation", side), ("detail", uid), ("3d", uid) or a sheet
        ("sheet", uid). False when it is not there."""
        doc, kind, ref = self.doc(), view[0], view[-1]
        if kind == "sheet":
            index = next((k for k, s in enumerate(doc.sheets) if s.uid == ref), None)
            if index is None:
                return False
            self.window.open_sheet(index)
            return True
        if kind == "plan":
            if not any(g == ref for g, _n, _z in doc.storeys()):
                return False
            self.window.set_active_storey(ref)
        if kind == "section":
            ref = next((k for k, s in enumerate(doc.sections) if s.name == ref), None)
            if ref is None:
                return False
        if kind not in ("plan", "section", "elevation", "detail", "3d"):
            return False
        self.window.open_view(kind, ref if len(view) > 1 else None)
        return True

    def colour(self, colours):
        """(0.745) These elements in these colours, for now ({element: colour}); None: the colours the view had — a graphic rule's,
        or the «Centro MEP»'s when it paints."""
        if colours is not None:
            self.view.set_colours(colours)
            return
        self.view.set_colours({})
        center = getattr(self.window, "mep_center", None)
        if center is not None and center._painted:
            center._paint()
        elif getattr(self.window, "rule", None) is not None:
            self.window.apply_rule(self.window.rule)

    def automation(self, key, run=False):
        """An automation shown in its panel — run there too, when it is asked."""
        panel = self.window.automation_panel
        if self.window.module != "automation" or not panel.isVisible() or panel.visibleRegion().isEmpty():
            self.window.set_module("automation")        # (in view already, asking for it would put it away)
        there = panel.choose("native:" + key)
        return panel.run_chosen() if there and run else there


class CoordinationPanel(QtWidgets.QDockWidget):
    def __init__(self, parent, host):
        super().__init__(t("coord.pn.title"), parent)
        self.setObjectName("coordination_panel")
        self.host = host
        self.watch = cw.Watch(host.doc())
        self._rows = {}                         # line -> what it is: a Row, a module's key, a Shown
        self._folds = {}                        # section -> whether the architect left it open
        self._chosen = frozenset()              # what was last chosen in the view, by the hand or by the panel itself
        self._touched_at = 0.0                  # when a hand was last at the mouse or the keyboard
        self._listening = self._filling = self._reading = False
        self._steps = 0                         # how many changes the list of sheets was made with
        body = QtWidgets.QWidget()
        column = QtWidgets.QVBoxLayout(body)
        column.setContentsMargins(6, 4, 6, 4)
        column.setSpacing(4)
        row = QtWidgets.QHBoxLayout()
        self.level, self.module, self.storey = (self._combo(k) for k in ("level", "module", "storey"))
        for box in (self.level, self.module, self.storey):
            row.addWidget(box)
        self.buttons = {}
        for name, act in (("check", self.check), ("update", self.update_safe), ("solve", self.solve), ("restart", self.restart)):
            b = QtWidgets.QPushButton(t("coord.pn." + name))
            b.setObjectName("coordination_" + name)
            b.setToolTip(t("coord.pn.tip." + name))
            b.clicked.connect(lambda _on=False, act=act: act())
            row.addWidget(b)
            self.buttons[name] = b
        self.summary = QtWidgets.QLabel()       # (beside them: the list has the height)
        self.summary.setObjectName("coordination_summary")
        self.summary.setWordWrap(True)
        self.summary.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
        self.summary.setMinimumWidth(180)
        row.addSpacing(6)
        row.addWidget(self.summary, 1)
        column.addLayout(row)
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setObjectName("coordination_tree")
        self.tree.setHeaderLabels([t("coord.pn.col." + c) for c in COLUMNS])
        self.tree.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.setToolTip(t("coord.pn.tip.list"))
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)     # (the words take what is left)
        self.tree.setExpandsOnDoubleClick(False)
        self.tree.itemSelectionChanged.connect(self._chosen_changed)
        self.tree.itemDoubleClicked.connect(lambda item, _c: self._go(item))
        self.tree.itemExpanded.connect(lambda item: self._folded(item, True))
        self.tree.itemCollapsed.connect(lambda item: self._folded(item, False))
        column.addWidget(self.tree, 1)
        self.tabs = QtWidgets.QTabWidget()
        self.tabs.setObjectName("coordination_tabs")
        self.tabs.setDocumentMode(True)
        self.tabs.addTab(body, t("coord.pn.tab.list"))
        self.setWidget(self.tabs)
        self.roots, self._mine = [], False      # (0.745) the elements the other tabs speak of; whether a choice is the panel's own
        self.later = QtCore.QTimer(self)
        self.later.setSingleShot(True)
        self.later.setInterval(pages.WAIT)
        self.later.timeout.connect(self._follow)
        self.related, self.change = pages.RelatedPage(self), pages.ChangePage(self)
        self._page = body
        self._old = set()                       # the tabs that speak of the project, or of an element, of before
        for page, name in ((self.related, "related"), (self.change, "change")):
            self.tabs.addTab(page, t("coord.pn.tab." + name))
            self.tabs.setTabToolTip(self.tabs.count() - 1, t("coord.pn.tip.tab." + name))
        self.tabs.currentChanged.connect(lambda _k: self._turned())
        for heard in (host.view.selection_listeners, host.view.rooms_listeners):
            heard.append(lambda _ids: self._picked())
        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(TICK)
        self.timer.timeout.connect(self._tick)
        self.looks = QtCore.QTimer(self)        # (another theme: its colours in the list)
        self.looks.setSingleShot(True)
        self.looks.timeout.connect(self._restyle)
        self.visibilityChanged.connect(self._shown)
        self.toggleViewAction().toggled.connect(lambda on: corners(host.window, on, self))      # (from the menu too)
        self._combos()
        self._list()

    def _combo(self, what):
        box = QtWidgets.QComboBox()
        box.setObjectName("coordination_by_" + what)
        box.setToolTip(t("coord.pn.tip." + what))
        box.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToContents)
        box.currentIndexChanged.connect(lambda _k: None if self._filling else self._list())
        return box

    # ---- told of a change
    def changed(self, changed, removed):
        """(the document's listener) Takes note; what is read again is read later, at rest."""
        if self.watch.changed(changed, removed):        # (another project: nothing of the one before)
            self._combos()
            self._list()
            self.roots, self.related.back_to = [], []
            self._speak()
        elif not getattr(self.host.doc(), "told_as_before", False):
            self._old = {self.related, self.change}
            self.later.start()
        self._wait()

    def _shown(self, on):
        if on:
            self._wait()
            self._picked()
        else:
            self.related.left()

    # ---- (0.745) the element the other tabs speak of
    @contextlib.contextmanager
    def by_itself(self):
        """What is chosen in the view here is the panel's doing: the element it speaks of stays."""
        before, self._mine = self._mine, True
        try:
            yield
        finally:
            self._mine = before
            self._chosen = self._now()

    def _now(self):
        """The elements chosen in the view — or the rooms, when there are none."""
        view = self.host.view
        return frozenset(g for g in view.selection if isinstance(g, str)) or frozenset(view.selected_rooms)

    def _picked(self):
        """Something chosen in the view (or let go: what it spoke of stays)."""
        if not self._mine and self.isVisible() and self.tabs.currentIndex() > 0:
            self.later.start()

    def _follow(self):
        """At rest after a choice or a change: the tab in sight says what is so now."""
        page, doc = self.tabs.currentWidget(), self.host.doc()
        if not self.isVisible() or page not in (self.related, self.change) or getattr(doc, "loading", False):
            return
        chosen = self._now()
        if chosen and chosen != self._chosen:
            self._chosen = chosen
            if chosen != frozenset(self.roots):
                self.related.back_to = []
                self.speak_of(sorted(chosen), choose=False)
        if page in self._old:
            self._old.discard(page)
            if self.keep_roots():
                page.subject_changed()
            else:
                page.project_changed()

    def keep_roots(self):
        """Those it speaks of that are gone left out. Whether any was."""
        there = [g for g in self.roots if self.host.doc().ifc.by_guid(g) is not None]
        gone, self.roots = len(there) != len(self.roots), there
        return gone

    def speak_of(self, ids, choose=True):
        """These are the elements the tabs speak of now — chosen in the view too."""
        self.roots = list(ids)
        if choose:
            with self.by_itself():
                self.host.choose(self.roots)
        self._speak()

    def _speak(self):
        self._old = {self.related, self.change}
        page = self.tabs.currentWidget()
        if page in self._old:
            self._old.discard(page)
            page.subject_changed()

    def _turned(self):
        """Another tab in sight."""
        if self._page is self.related:
            self.related.left()
        self._page = self.tabs.currentWidget()
        if self._page in (self.related, self.change):
            if self._page in self._old:
                self._old.discard(self._page)
                self.keep_roots()
                self._page.subject_changed()
            self._follow()
            self.related.paint()

    def _restyle(self):
        self._list()
        self.related.restyle()

    def _wait(self):
        """From here on it looks at whether the program is at rest."""
        if self.isVisible() and not self.timer.isActive():
            self._listen(True)
            self.timer.start()

    def _listen(self, on):
        """The hand at the mouse and the keyboard is followed only while something waits to be read."""
        app = QtWidgets.QApplication.instance()
        if on and not self._listening:
            self._touched_at = time.perf_counter()
            app.installEventFilter(self)
        elif not on and self._listening:
            app.removeEventFilter(self)
        self._listening = on

    def eventFilter(self, _obj, event):
        if event.type() in OF_A_HAND:
            self._touched_at = time.perf_counter()
        return False

    def _busy(self):
        app = QtWidgets.QApplication
        return bool(app.mouseButtons() != QtCore.Qt.MouseButton.NoButton or app.activePopupWidget() or app.activeModalWidget()
                    or time.perf_counter() - self._touched_at < REST)

    def _stop(self):
        self.timer.stop()
        self._listen(False)

    def _tick(self):
        """One module read, when the program is at rest (one asked for by hand: at once)."""
        if self._reading or getattr(self.host.doc(), "loading", False):
            return
        if not self.isVisible():
            self._stop()
            return
        if QtWidgets.QApplication.mouseButtons() == QtCore.Qt.MouseButton.NoButton:
            before = self.watch.behind(), len(self.watch.steps)
            self.watch.settle()
            if (self.watch.behind(), len(self.watch.steps)) != before or self._steps != len(self.watch.steps):
                self._list()                    # (said as not checked at once, long before it is read)
        if not self.watch.asked and self._busy():
            return
        module = self.watch.next()
        if module is None:
            self._stop()
            self._list()
            return
        self._read(module)

    def _read(self, module):
        self._reading = True
        by_hand = module in self.watch.asked
        if by_hand:
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            self.watch.read(module)
        except RuntimeError:                    # (the IFC still being read)
            self.watch.due.add(module)
        finally:
            if by_hand:
                QtWidgets.QApplication.restoreOverrideCursor()
            self._reading = False
        self._combos()
        self._list()
        if by_hand and self.watch.asked:        # (the next one, after the window is drawn)
            QtCore.QTimer.singleShot(0, self._tick)

    def check(self, modules=None):
        """«Verificar»: the lines of what is waiting that are chosen, or else everything that is not checked — when all is
        checked, everything again."""
        chosen = [m for m in (self._rows.get(i.data(0, KEY)) for i in self.tree.selectedItems()) if isinstance(m, str)]
        self.watch.settle()
        self.watch.ask(modules or chosen or self.watch.due or None)
        self._list()
        self._wait()
        QtCore.QTimer.singleShot(0, self._tick)

    # ---- the list
    def _combos(self):
        """The filters' choices: the weights, the modules and the storeys there are; what was chosen stays."""
        doc, found = self.host.doc(), self.watch.all()
        levels = [] if getattr(doc, "loading", False) else doc.storeys()
        storeys = [(n or "?", g) for g, n, _z in reversed(levels)] + [(t("coord.pn.no_storey"), NO_STOREY)]
        self._filling = True
        for box, every, items in (
                (self.level, "coord.pn.every_level", [(t("coord.pn.level." + lv.NAMES[k]), k) for k in lv.ORDER]),
                (self.module, "coord.pn.every_module", [(co.module_name(m), m) for m in found.modules]),
                (self.storey, "coord.pn.every_storey", storeys)):
            kept, now = box.currentData(), [(t(every), None), *items]
            if [(box.itemText(k), box.itemData(k)) for k in range(box.count())] != now:
                box.clear()
                for words, data in now:
                    box.addItem(words, data)
                box.setCurrentIndex(max(0, box.findData(kept)) if kept is not None else 0)
        self._filling = False

    def _passes(self, row):
        level, module, storey = (b.currentData() for b in (self.level, self.module, self.storey))
        if level is not None and row.level != level or module is not None and row.module != module:
            return False
        if storey is None:
            return True
        where = cw.storeys_of(self.host.doc(), row)
        return storey in where if storey != NO_STOREY else not where

    def _list(self):
        self._filling = True
        kept = {i.data(0, KEY) for i in self.tree.selectedItems()}
        bar = self.tree.verticalScrollBar()
        at = bar.value()
        self.tree.clear()
        self._rows = {}
        found, behind = self.watch.all(), self.watch.behind()
        never = not self.watch.known
        if behind and not never:
            top = self._section("behind", t("coord.pn.behind", n=len(behind)), "attention", len(behind) <= MANY)
            for m in behind:
                read = m in self.watch.known
                self._line(top, ("behind", m), m, (co.module_name(m), "", "", t(
                    "coord.pn.waiting" if m in self.watch.asked or not self.watch.slow(m) else "coord.pn.by_hand" if read
                    else "coord.pn.not_read")), kept)
        for level in lv.ORDER:
            rows = [r for r in found.rows if r.level == level and self._passes(r)]
            if not rows:
                continue
            top = self._section(lv.NAMES[level], t("coord.level." + lv.NAMES[level], n=len(rows)), LEVEL_COLOUR.get(level))
            for k, r in enumerate(rows):
                name = co._solve_name(r.solve) if r.solve else ""
                self._line(top, (r.module, r.level, r.code, r.place, k), r, (r.text, co.module_name(r.module), r.place, name), kept,
                           muted=r.module in behind)
        fresh = self.watch.fresh()
        if fresh and self.level.currentData() is None and self.storey.currentData() is None:
            fresh = [m for m in fresh if self.module.currentData() in (None, m)]
            if fresh:
                top = self._section("fresh", t("coord.fresh", names=", ".join(map(co.module_name, fresh))), "ok")
        self._steps, sheets = len(self.watch.steps), self.watch.sheets()
        if sheets:
            top = self._section("sheets", t("coord.pn.sheets", n=len(sheets), at=time.strftime("%H:%M", time.localtime(
                self.watch.since))))
            for s in sheets:
                self._line(top, ("sheet", s.uid), s, (" ".join(x for x in (s.number, s.name) if x), co.module_name("sheets"), "",
                                                      t("coord.pn.shows" if s.sure else "coord.pn.may_show")), kept)
        for col, most in ((1, 200), (2, 240), (3, 300)):
            self.tree.resizeColumnToContents(col)
            self.tree.setColumnWidth(col, min(self.tree.columnWidth(col) + 12, most))
        bar.setValue(at)
        self._filling = False
        self._say(found, behind, never)
        self._buttons()

    def _folded(self, item, is_open):
        if not self._filling:
            self._folds[item.data(0, KEY)] = is_open

    def _section(self, key, words, colour=None, is_open=True):
        item = QtWidgets.QTreeWidgetItem(self.tree.invisibleRootItem(), [words])
        item.setData(0, KEY, key)
        item.setFirstColumnSpanned(True)
        item.setToolTip(0, words)
        item.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled)
        font = item.font(0)
        font.setBold(True)
        item.setFont(0, font)
        if colour:
            item.setForeground(0, QtGui.QBrush(theme.qcolor(theme.C[colour])))
        item.setData(0, OPEN, self._folds.get(key, is_open))
        return item

    def _line(self, top, key, what, words, kept, muted=False):
        self._rows[key] = what
        item = QtWidgets.QTreeWidgetItem(top, list(words))
        item.setData(0, KEY, key)
        tip = words[0] + ("\n" + t("coord.pn.before") if muted else "")
        for col in range(len(words)):
            item.setToolTip(col, tip if col == 0 else words[col])
            if muted:                           # (as it was before the change: not what the project is now)
                item.setForeground(col, QtGui.QBrush(theme.qcolor(theme.C["muted"])))
        top.setExpanded(top.data(0, OPEN))
        item.setSelected(key in kept)

    def _say(self, found, behind, never):
        n, colour = lv.count(found.rows), None
        if self.watch.asked:
            left = [m for m in lv.MODULES if m in self.watch.asked and m in self.watch.due]
            words = t("coord.pn.reading", name=co.module_name(left[0]), n=len(left)) if left else ""
        elif never:
            words, colour = t("coord.pn.never"), "attention"
        elif not found.modules and not behind:
            words = co.words(found).lstrip(": ")
            words = words[:1].upper() + words[1:]
        else:
            words = co.words(found).lstrip(": ")
            words = words[:1].upper() + words[1:]
            if behind:
                words += t("coord.pn.behind_too", n=len(behind))
            colour = "fail" if n["conflict"] else "attention" if n["review"] or behind else None
        self.summary.setText(words)
        self.summary.setToolTip(words)
        self.summary.setStyleSheet("color: %s;" % theme.qcolor(theme.C[colour]).name() if colour else "")

    def _buttons(self):
        chosen = [self._rows.get(i.data(0, KEY)) for i in self.tree.selectedItems()]
        self.buttons["update"].setEnabled(any(r.level == lv.SAFE for r in self.watch.all().rows))
        self.buttons["solve"].setEnabled(len(chosen) == 1 and isinstance(chosen[0], lv.Row) and bool(chosen[0].solve))
        self.buttons["restart"].setEnabled(bool(self.watch.steps))

    def _chosen_changed(self):
        if self._filling:
            return
        self._buttons()
        rows = [r for r in (self._rows.get(i.data(0, KEY)) for i in self.tree.selectedItems()) if isinstance(r, lv.Row)]
        ids = list(dict.fromkeys(g for r in rows for g in r.elements))
        if ids:
            self.host.choose(ids)

    def _go(self, item):
        what = self._rows.get(item.data(0, KEY))
        if isinstance(what, str):               # (a module that waits: it is read now)
            self.check([what])
        elif isinstance(what, cw.Shown):
            self.host.open(("sheet", what.uid))
        elif isinstance(what, lv.Row):
            if what.view:
                self.host.open(what.view)
            elif what.elements:
                self.host.go(what.elements)

    # ---- what it asks to be done elsewhere
    def update_safe(self):
        """«Atualizar o que é seguro» run in the Automation panel, where its result is read. Returns the Run."""
        return self.host.automation("atualizar_o_seguro", run=True)

    def solve(self):
        """The automation that solves the line chosen shown in its panel — not run: the architect says so there."""
        chosen = [self._rows.get(i.data(0, KEY)) for i in self.tree.selectedItems()]
        if len(chosen) == 1 and isinstance(chosen[0], lv.Row) and chosen[0].solve:
            return self.host.automation(chosen[0].solve)
        return False

    def restart(self):
        """The sheets that show what changed: counted from now on."""
        self.watch.start_over()
        self._list()

    # ---- the window
    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QtCore.QEvent.Type.StyleChange:
            self.looks.start(0)

    def closeEvent(self, event):
        self._stop()
        self.related.left()
        super().closeEvent(event)


def show(window, tab="list"):
    """The panel of a window shown, made the first time it is asked for: at the foot, beside the Verifier's. The first time in
    a project everything is read, a module at a time. tab (0.745): "list", "related" or "change"."""
    panel = getattr(window, "coordination_panel", None)
    first = panel is None
    if first:
        panel = window.coordination_panel = CoordinationPanel(window, Host(window))
        window.addDockWidget(QtCore.Qt.DockWidgetArea.BottomDockWidgetArea, panel)
        beside = getattr(window, "verify_panel", None)
        if beside is not None:
            window.tabifyDockWidget(beside, panel)
        window.doc.subscribe(panel.changed)
        if hasattr(window, "panels_menu"):
            window.panels_menu.addAction(panel.toggleViewAction())
        corners(window, True, panel)
    panel.show()
    panel.raise_()
    if first:
        window.resizeDocks([panel], [HEIGHT], QtCore.Qt.Orientation.Vertical)
    panel.tabs.setCurrentIndex(("list", "related", "change").index(tab))
    if not panel.watch.known:
        panel.check()
    return panel
