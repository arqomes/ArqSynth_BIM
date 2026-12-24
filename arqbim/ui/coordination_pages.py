"""(0.745) Two tabs of the «Coordenação» panel (docs/ARQSYNTH_AUTOCOORDINATION.md §4-C; the request's §5, §31, §32), about the
element chosen in the view:

    «O que depende disto»   what hangs on it, straight or through others, and what it hangs on: a tree one walks through, and the
                            same in colours over the model — for now only, nothing of it is kept in the project;
    «Antes de mudar»        a change tried before it is made: what would happen, what to bring up to date with it, and the new
                            conflicts, each accepted by itself or the change is not made.

They work nothing out: model/relations.py and model/impact.py do. What is chosen in their own lists does not change the element
they speak of; what is chosen in the view does."""

import sys

from PySide6 import QtCore, QtGui, QtWidgets

from ..core.coordination import levels as lv
from ..core.coordination import relations as rl
from ..i18n import t
from ..model import commands
from ..model import coordination as co
from ..model import impact as im
from ..model import relations as rs
from . import theme

KEY = QtCore.Qt.ItemDataRole.UserRole
WAIT = 150                  # ms after the last choice in the view
MOST = 12                   # elements one asks about at once
FOLD = 6                    # a group with more things than this comes folded
STATES = ("root", "direct", "indirect", "locked", "conflict")
COLOUR = {"root": "accent", "direct": "ok", "indirect": "attention", "locked": "muted", "conflict": "fail"}


def mark(state):
    """A small mark for a state, told by its shape as well as by its colour: a disc (straight), a ring (through others), a
    square (locked), a triangle (in conflict)."""
    pix = QtGui.QPixmap(24, 24)
    pix.setDevicePixelRatio(2.0)
    pix.fill(QtCore.Qt.GlobalColor.transparent)
    p = QtGui.QPainter(pix)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    colour = theme.colour(COLOUR[state])
    if state == "indirect":
        p.setPen(QtGui.QPen(colour, 2))
        p.drawEllipse(QtCore.QRectF(3, 3, 6, 6))
    else:
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.setBrush(colour)
        if state == "locked":
            p.drawRect(QtCore.QRectF(2.5, 2.5, 7, 7))
        elif state == "conflict":
            p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(6, 1.5), QtCore.QPointF(11, 10.5), QtCore.QPointF(1, 10.5)]))
        else:
            p.drawEllipse(QtCore.QRectF(2, 2, 8, 8))
    p.end()
    return QtGui.QIcon(pix)


def heading(words):
    """A title of the text (in capitals there) as the panel writes it."""
    return words.capitalize()


def breathe():
    """The system told the program is alive during a long piece of work done here (nothing of the window's own is let in: it could
    read the project half way through a trial)."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        ctypes.windll.user32.PeekMessageW(ctypes.byref(wintypes.MSG()), None, 0, 0, 0)


class Page(QtWidgets.QWidget):
    """What the two tabs share: the elements they speak of, a line of words, a tree whose lines are chosen and gone to."""

    def __init__(self, panel, name, columns):
        super().__init__()
        self.panel, self.host = panel, panel.host
        self._what = {}                         # line -> (its elements, its view)
        self._filling = False
        self.setObjectName("coordination_page_" + name)
        self.column = QtWidgets.QVBoxLayout(self)
        self.column.setContentsMargins(6, 4, 6, 4)
        self.column.setSpacing(4)
        self.row = QtWidgets.QHBoxLayout()
        self.column.addLayout(self.row)
        self.summary = QtWidgets.QLabel()
        self.summary.setObjectName("coordination_{}_summary".format(name))
        self.summary.setWordWrap(True)
        self.summary.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setObjectName("coordination_{}_tree".format(name))
        self.tree.setHeaderLabels([t(c) for c in columns])
        self.tree.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.setToolTip(t("coord.pn.tip.list"))
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.tree.setExpandsOnDoubleClick(False)
        self.tree.itemSelectionChanged.connect(self._chosen_changed)
        self.tree.itemDoubleClicked.connect(lambda item, _c: self._go(item))
        self.column.addWidget(self.summary)
        self.column.addWidget(self.tree, 1)

    def button(self, name, act):
        b = QtWidgets.QPushButton(t("coord.pn." + name))
        b.setObjectName("coordination_" + name)
        b.setToolTip(t("coord.pn.tip." + name))
        b.clicked.connect(lambda _on=False: act())
        self.row.addWidget(b)
        return b

    def say(self, words, colour=None):
        self.summary.setText(words)
        self.summary.setStyleSheet("color: %s;" % theme.colour(colour).name() if colour else "")

    # ---- the tree
    def clear(self):
        self._filling = True
        self.tree.clear()
        self._what = {}
        self._filling = False

    def section(self, parent, words, colour=None, is_open=True):
        item = QtWidgets.QTreeWidgetItem(parent or self.tree.invisibleRootItem(), [words])
        item.setFirstColumnSpanned(True)
        item.setToolTip(0, words)
        item.setFlags(QtCore.Qt.ItemFlag.ItemIsEnabled)
        if parent is None:
            font = item.font(0)
            font.setBold(True)
            item.setFont(0, font)
        if colour:
            item.setForeground(0, QtGui.QBrush(theme.colour(colour)))
        item.setData(0, KEY + 1, is_open)
        return item

    def line(self, parent, words, elements=(), view=(), icon=None):
        item = QtWidgets.QTreeWidgetItem(parent, list(words))
        n = len(self._what)
        self._what[n] = (list(elements), tuple(view))
        item.setData(0, KEY, n)
        for col, text in enumerate(words):
            item.setToolTip(col, text)
        if icon is not None:
            item.setIcon(0, icon)
        return item

    def settle(self, widths):
        """After it is filled: opened as each section says, the columns as wide as they need up to what is given."""
        stack = [self.tree.topLevelItem(k) for k in range(self.tree.topLevelItemCount())]
        while stack:
            item = stack.pop()
            if item.childCount():
                item.setExpanded(item.data(0, KEY + 1) is not False)
                stack += [item.child(k) for k in range(item.childCount())]
        for col, most in widths:
            self.tree.resizeColumnToContents(col)
            self.tree.setColumnWidth(col, min(self.tree.columnWidth(col) + 12, most))

    def of(self, item):
        return self._what.get(item.data(0, KEY), ([], ()))

    def _chosen_changed(self):
        if self._filling:
            return
        ids = list(dict.fromkeys(g for i in self.tree.selectedItems() for g in self.of(i)[0]))
        if ids:
            with self.panel.by_itself():
                self.host.choose(ids)
        self.chosen(ids)

    def _go(self, item):
        elements, view = self.of(item)
        with self.panel.by_itself():
            if view:
                self.host.open(view)
            elif elements:
                self.host.go(elements)

    def chosen(self, ids):
        pass

    # ---- told by the panel
    def subject_changed(self):
        """Another element is spoken of."""

    def project_changed(self):
        """The project is another than when it was read."""

    def left(self):
        """Another tab, or the panel closed."""

    def restyle(self):
        pass


class RelatedPage(Page):
    def __init__(self, panel):
        super().__init__(panel, "related", ("coord.pn.rel.col.what", "coord.pn.rel.col.how", "coord.pn.col.where", "coord.pn.rel.col.by"))
        self.found = None
        self.back_to = []                       # the elements it spoke of before
        self.back = self.button("back", self.go_back)
        self.from_here = self.button("from_here", self.see_from)
        self.colours = QtWidgets.QCheckBox(t("coord.pn.colours"))
        self.colours.setObjectName("coordination_colours")
        self.colours.setToolTip(t("coord.pn.tip.colours"))
        self.colours.toggled.connect(lambda _on: self.paint())
        self.row.addWidget(self.colours)
        self.legend = QtWidgets.QHBoxLayout()   # (beside it, only while the model is painted)
        self.legend.setSpacing(3)
        self.row.addLayout(self.legend)
        self._legend = []
        for state in STATES:
            icon, words = QtWidgets.QLabel(), QtWidgets.QLabel(t("coord.pn.state." + state))
            for w in (icon, words):
                self.legend.addWidget(w)
                self._legend.append(w)
        self.row.addStretch(1)
        self.try_it = self.button("try_it", lambda: panel.tabs.setCurrentWidget(panel.change))
        self._painted = False
        self.restyle()
        self.refresh()

    # ---- what it says
    def refresh(self):
        """Read again for the elements the panel speaks of."""
        doc, roots = self.host.doc(), self.panel.roots
        self.found = None
        self.clear()
        if getattr(doc, "loading", False):
            self.say(t("mep.ce.loading"))
        elif not roots:
            self.say(t("coord.pn.rel.none"))
        elif len(roots) > MOST:
            self.say(t("coord.pn.rel.many", n=len(roots), most=MOST), "attention")
        else:
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
            try:
                self.found = rs.Found(doc, roots)
            except RuntimeError:                # (the IFC still being read)
                self.say(t("mep.ce.loading"))
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
        if self.found is not None:
            self.say(rs.words(self.found))
            self._list()
        self.paint()
        self._buttons()

    def states(self):
        """{element: its state} — in conflict before locked, locked before straight or through others."""
        if self.found is None:
            return {}
        out = {s.link.guid: "indirect" for s in self.found.indirect}
        out.update({k.guid: "direct" for k in self.found.direct})
        out.update(dict.fromkeys(self.found.locked & set(out), "locked"))
        wrong = {g for r in self.panel.watch.all().rows if r.level == lv.CONFLICT for g in r.elements}
        out.update(dict.fromkeys(wrong & set(out), "conflict"))
        out.update(dict.fromkeys(self.found.guids, "root"))
        return out

    def _list(self):
        self._filling = True
        found, states, icons = self.found, self.states(), {s: mark(s) for s in STATES}

        def add(title, links, through=None, marked=False, is_open=True):
            if not links:
                return
            top = self.section(None, "{} ({})".format(heading(t("coord.rel.title." + title)), len(links)), is_open=is_open)
            groups = {}
            for k in links:
                groups.setdefault(k.group, []).append(k)
            for group in [g for g in rl.GROUPS if g in groups]:
                these = groups[group]
                node = self.section(top, "{} ({})".format(t("coord.group." + group), len(these)), is_open=len(these) <= FOLD)
                for k in sorted(these, key=lambda k: (rl.HOWS.index(k.how), k.text)):
                    state = states.get(k.guid) if marked else None
                    how = t("coord.how." + k.how) + (" · " + t("coord.pn.state." + state) if state in ("locked", "conflict") else "")
                    self.line(node, (k.text, how, k.place, (through or {}).get(k.guid, "")), k.elements, k.view, icons.get(state))

        add("direct", found.direct, marked=True)
        add("indirect", [s.link for s in found.indirect], found.through, marked=True, is_open=False)
        add("papers", found.papers)
        add("up", found.up)
        self.settle(((1, 260), (2, 180), (3, 220)))
        self._filling = False

    def chosen(self, _ids):
        self._buttons()

    def _buttons(self):
        items = self.tree.selectedItems()
        doc = self.host.doc()
        there = [g for i in items for g in self.of(i)[0]] if len(items) == 1 else []
        self.from_here.setEnabled(len(there) == 1 and doc.ifc.by_guid(there[0]) is not None)
        self.back.setEnabled(bool(self.back_to))
        self.try_it.setEnabled(self.found is not None and all(doc.get(g) is not None for g in self.found.guids))

    # ---- walking through
    def see_from(self):
        """The line chosen is now the element spoken of."""
        items = self.tree.selectedItems()
        if len(items) == 1 and len(self.of(items[0])[0]) == 1:
            self.back_to.append(list(self.panel.roots))
            self.panel.speak_of(self.of(items[0])[0])

    def go_back(self):
        doc = self.host.doc()
        while self.back_to:
            ids = [g for g in self.back_to.pop() if doc.ifc.by_guid(g) is not None]
            if ids:
                self.panel.speak_of(ids)
                return
        self._buttons()

    # ---- the model painted, for now
    def paint(self):
        on = self.colours.isChecked() and self.found is not None and self.panel.tabs.currentWidget() is self and self.panel.isVisible()
        for w in self._legend:
            w.setVisible(self.colours.isChecked())
        if on:
            self.host.colour({g: theme.colour(COLOUR[s]).name() for g, s in self.states().items()})
        elif self._painted:
            self.host.colour(None)
        self._painted = on

    def subject_changed(self):
        self.refresh()

    def project_changed(self):
        self.refresh()

    def left(self):
        self.paint()

    def restyle(self):
        for state, icon in zip(STATES, self._legend[::2]):
            icon.setPixmap(mark(state).pixmap(12, 12))
        if self.found is not None:
            self.clear()
            self._list()
            self.paint()


class ChangePage(Page):
    def __init__(self, panel):
        super().__init__(panel, "change", ("coord.pn.im.col.what", "coord.pn.im.col.more", "coord.pn.col.where"))
        self.tried = None                       # the Impact shown
        self.stale = False                      # whether the project changed after it was tried
        self._did = None                        # the project's state when this tab itself changed it: what it said of that stays
        self._checks = {}                       # line -> ("safe", module) | ("conflict", key)
        self.kind = QtWidgets.QComboBox()
        self.kind.setObjectName("coordination_change")
        for kind in im.KINDS:
            self.kind.addItem(t("coord.pn.im." + kind), kind)
        self.kind.setToolTip(t("coord.pn.tip.change"))
        self.kind.currentIndexChanged.connect(lambda _k: self._edited())
        self.row.addWidget(self.kind)
        self.by = {}
        for axis in "xyz":
            box = QtWidgets.QDoubleSpinBox()
            box.setObjectName("coordination_d" + axis)
            box.setRange(-1000.0, 1000.0)
            box.setDecimals(3)
            box.setSingleStep(0.05)
            box.setPrefix(axis.upper() + "  ")
            box.setSuffix(" m")
            box.setToolTip(t("coord.pn.tip.d" + axis))
            box.valueChanged.connect(lambda _v: self._edited())
            self.row.addWidget(box)
            self.by[axis] = box
        self.type = QtWidgets.QComboBox()
        self.type.setObjectName("coordination_type")
        self.type.setToolTip(t("coord.pn.tip.type"))
        self.type.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.type.currentIndexChanged.connect(lambda _k: self._edited())
        self.row.addWidget(self.type)
        self.test = self.button("test", self.try_it)
        self.make = self.button("make", self.do_it)
        self.drop = self.button("drop", self.forget)
        self.row.addStretch(1)
        self.tree.itemChanged.connect(self._ticked)
        self.subject_changed()

    def _subject(self):
        return co._short([rs.name_of(self.host.doc(), g) for g in self.panel.roots])

    # ---- what is asked
    def subject_changed(self):
        doc, roots = self.host.doc(), self.panel.roots
        self._filling = True
        kept = self.type.currentData()
        self.type.clear()
        if roots and not getattr(doc, "loading", False):
            each = [im.types_for(doc, g) for g in roots[:MOST]]
            for key, name in each[0]:
                if all(key in dict(types) for types in each[1:]):
                    self.type.addItem(name, key)
            self.type.setCurrentIndex(max(0, self.type.findData(kept)))
        self._filling = False
        self.forget()

    def change(self):
        """The change as it is asked now."""
        kind = self.kind.currentData()
        delta = tuple(self.by[a].value() for a in "xyz") if kind == im.MOVE else (0.0, 0.0, 0.0)
        return im.Change(kind, tuple(self.panel.roots), delta, (self.type.currentData() or "") if kind == im.TYPE else "")

    def _edited(self):
        if not self._filling:
            self.forget()

    def forget(self):
        """Nothing tried: what was said is of another change."""
        self.tried, self.stale = None, False
        self.clear()
        self._checks = {}
        self._say()
        self._buttons()

    def project_changed(self):
        """What was tried is of the project before: it is tried again before it is made."""
        if self._did == self.host.doc().state():
            return
        self.stale = self.tried is not None
        self._say()
        self._buttons()

    # ---- tried
    def try_it(self):
        """«Ensaiar». Returns the Impact, or None when it cannot be."""
        doc, watch = self.host.doc(), self.panel.watch
        self.forget()
        if getattr(doc, "loading", False):
            self.say(t("mep.ce.loading"))
            return None
        watch.settle()
        name = self._subject()

        def told(module):
            self.say(t("coord.pn.im.trying", name=name, module=module))
            self.summary.repaint()
            breathe()

        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            told(t("coord.pn.im.model"))
            self.tried = im.impact(doc, self.change(), {m: a for m, a in watch.known.items() if m not in watch.due}, told)
        except commands.CommandError as exc:
            self.say(_sentence(str(exc)), "attention")
            self._buttons()
            return None
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        watch.take(self.tried.before)
        self._list()
        self._say()
        self._buttons()
        return self.tried

    def _list(self):
        self.clear()
        self._filling = True
        self._checks = {}
        found = self.tried
        titles = {lv.CONFLICT: "fail", lv.REVIEW: "attention"}
        for level in lv.ORDER:
            rows = [r for r in found.worse if r.level == level]
            if not rows:
                continue
            words = heading(t("coord.im.worse." + lv.NAMES[level]))
            if level == lv.CONFLICT:
                words += " — " + t("coord.pn.im.accept")
            elif level == lv.SAFE:
                words += " — " + t("coord.pn.im.with_it")
            top = self.section(None, "{} ({})".format(words, len(rows)), titles.get(level))
            for r in rows:
                item = self.line(top, (r.text, co.module_name(r.module), r.place), r.elements, r.view)
                if level in (lv.CONFLICT, lv.SAFE):
                    item.setFlags(item.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
                    item.setCheckState(0, QtCore.Qt.CheckState.Checked if level == lv.SAFE else QtCore.Qt.CheckState.Unchecked)
                    self._checks[item.data(0, KEY)] = ("safe", r.module) if level == lv.SAFE else ("conflict", im.row_key(r))
        if found.review:
            top = self.section(None, "{} ({})".format(heading(t("coord.im.review")), len(found.review)), "attention")
            for k in found.review:
                self.line(top, (k.text, t("coord.group." + k.group), k.place), k.elements, k.view)
        if found.solved:
            top = self.section(None, "{} ({})".format(heading(t("coord.im.solved")), len(found.solved)), "ok")
            for r in found.solved:
                self.line(top, (r.text, co.module_name(r.module), r.place), r.elements, r.view)
        for title, groups in (("gone", found.gone), ("shaped", found.shaped), ("made", found.made)):
            n = sum(len(v) for v in groups.values())
            if n:
                top = self.section(None, "{} ({})".format(heading(t("coord.im." + title)), n))
                for group, things in groups.items():
                    node = self.section(top, "{} ({})".format(t("coord.group." + group), len(things)), is_open=len(things) <= FOLD)
                    for g, name, storey in things:
                        self.line(node, (name, "", storey), [g] if title != "made" else [])
        if found.rooms:
            top = self.section(None, "{} ({})".format(heading(t("coord.im.rooms")), len(found.rooms)))
            for x in found.rooms:
                self.line(top, (im.room_line(x), "", ""), [x[0]])
        for title, texts in (("dimensions", im.dimension_lines(found.dimensions)), ("quantities", [im.quantity_line(x) for x in found.quantities])):
            if texts:
                top = self.section(None, "{} ({})".format(heading(t("coord.im." + title)), len(texts)), is_open=len(texts) <= FOLD)
                for text in texts:
                    self.line(top, (text, "", ""))
        if found.sheets:
            top = self.section(None, "{} ({})".format(heading(t("coord.im.sheets")), len(found.sheets)))
            for s in found.sheets:
                self.line(top, (im.sheet_line(s), "", ""), (), ("sheet", s.uid))
        self.settle(((1, 260), (2, 200)))
        self._filling = False

    # ---- what the architect ticks
    def _ticks(self, kind):
        """([ticked], [not]) of the safe modules or of the conflicts."""
        out = {True: [], False: []}
        stack = [self.tree.topLevelItem(k) for k in range(self.tree.topLevelItemCount())]
        while stack:
            item = stack.pop()
            stack += [item.child(k) for k in range(item.childCount())]
            what = self._checks.get(item.data(0, KEY)) if item.data(0, KEY) is not None else None
            if what is not None and what[0] == kind:
                out[item.checkState(0) == QtCore.Qt.CheckState.Checked].append(what[1])
        return out[True], out[False]

    def _ticked(self, _item, _column):
        if not self._filling and self.tried is not None:
            self._say()
            self._buttons()

    def _say(self):
        if self.tried is None:
            self.say(t("coord.pn.im.none") if not self.panel.roots else t("coord.pn.im.ask", name=self._subject()))
            return
        left = self._ticks("conflict")[1]
        if self.stale:
            self.say(t("coord.pn.im.stale"), "attention")
        elif left:
            self.say(" ".join([im.summary(self.tried), *self.tried.notes, t("coord.pn.im.left", n=len(left))]), "fail")
        else:
            self.say(" ".join([im.summary(self.tried), *self.tried.notes]))

    def _buttons(self):
        kind = self.kind.currentData()
        for box in self.by.values():
            box.setVisible(kind == im.MOVE)
        self.type.setVisible(kind == im.TYPE)
        self.test.setEnabled(bool(self.panel.roots) and (kind != im.TYPE or self.type.count() > 0))
        self.make.setEnabled(self.tried is not None and not self.stale and not self._ticks("conflict")[1])
        self.drop.setEnabled(self.tried is not None)

    # ---- for good
    def do_it(self):
        """«Fazer esta alteração»: the change and what is ticked to go with it, in one undo step. Returns the Result."""
        if self.tried is None or self.stale:
            return None
        doc, c = self.host.doc(), self.tried.change
        params = {"elements": list(c.elements), "change": c.kind, "dx": c.delta[0], "dy": c.delta[1], "dz": c.delta[2],
                  "update": self._ticks("safe")[0], "accept": self._ticks("conflict")[0]}
        if c.type:
            params["type"] = c.type
        self.say(t("coord.pn.im.making", name=self._subject()))
        self.summary.repaint()
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.CursorShape.WaitCursor)
        try:
            result = commands.run(doc, "doc.coord.change", params)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self._did = doc.state()
        if not result.ok:
            self.stale = result.error == "conflicts"    # (it would make one that was not told: tried again)
            self._buttons()
            self.say(_sentence(result.message), "fail")
            return result
        with self.panel.by_itself():
            self.panel.keep_roots()
        self.forget()
        done, left = result.data["updated"], sum(1 for r in result.data["worse"] if r["level"] in ("conflict", "review"))
        self.say(" ".join(x for x in (result.data["change"]["kind"] and t("coord.im.done"), t("coord.pn.im.updated", names=", ".join(
            co.module_name(m).lower() for m in done)) if done else "", t("coord.pn.im.to_review", n=left) if left else "") if x), "ok")
        return result


def _sentence(text):
    text = text.strip()
    return text[:1].upper() + text[1:] + ("" if text.endswith(".") else ".")
