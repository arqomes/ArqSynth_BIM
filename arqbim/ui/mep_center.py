"""(0.726) The «Centro MEP» panel (docs/ARQSYNTH_AUTOMEP.md §7-D; the request's §53): every network and circuit of the
project, what waits to be joined, the clashes and what is still to be checked, listed by network or by discipline, system,
storey, room, circuit, size, material or state; the elements chosen in the list isolated, hidden or seen through the
building; one of the results painted over the model.

It is a window on model/mep_center.py: it works nothing out, changes nothing in the project, and what it does to the view
is for now — closing it, or «Mostrar tudo», leaves the view as it was. It is at the foot of the window, beside the
Verifier's; it reads the project again by itself after a change when that is quick, else it says it is out of date."""

import time

from PySide6 import QtCore, QtGui, QtWidgets

from ..core.mep import graph as gr
from ..i18n import t
from ..model import mep_center as mc
from ..model.mep_commands import _n
from . import theme

KEY = QtCore.Qt.ItemDataRole.UserRole
QUICK = 1.2                 # s: a project read in less is read again by itself after a change
WAIT = 700                  # ms after the last change
COLUMNS = ("what", "n", "length", "state", "where")
OPEN = ("nets", "boards", "loose", "faults")            # the sections open at first
LEGEND_MOST = 12
HEIGHT = 250                # px, when it is first shown
CORNERS = ((QtCore.Qt.Corner.BottomLeftCorner, QtCore.Qt.DockWidgetArea.LeftDockWidgetArea),
           (QtCore.Qt.Corner.BottomRightCorner, QtCore.Qt.DockWidgetArea.RightDockWidgetArea))
LEVEL_COLOUR = {gr.ERROR: "fail", gr.WARNING: "attention"}


class Host:
    """What the panel asks of the window it is in: the project, and the view to choose, isolate and paint in."""

    def __init__(self, window):
        self.window = window

    @property
    def view(self):
        return self.window.viewport

    def doc(self):
        return self.window.doc

    def choose(self, ids):
        self.view.set_selection({g for g in ids if self.doc().get(g) is not None and self.view.is_shown(self.doc().get(g))})

    def go(self, ids):
        """The elements framed — a plan turned to their storey, when they are all on one that is not the plan's."""
        there = [self.doc().get(g) for g in ids if self.doc().get(g) is not None]
        storeys = {o.storey for o in there}
        if self.view.plan and len(storeys) == 1 and self.doc().active_storey not in storeys and None not in storeys:
            storey = storeys.pop()
            self.window.set_active_storey(storey)
            self.window.open_view("plan", storey)
        self.choose(ids)
        if there:
            self.view.zoom_extents({o.id for o in there})

    def only(self, ids):
        """These alone shown, for now (None: all) — the navigator's «Isolar»."""
        self.window._isolated = None if ids is None else set(ids)
        self.window._apply_controls()

    def all_ids(self):
        return {o.id for o in self.doc().objects.values() if getattr(o, "is_bim", False)}

    def paint(self, picture):
        """A result over the model (None: the colours the view had — the graphic rule's, when there is one)."""
        self.view.set_service_marks(picture)
        if picture is not None:
            self.view.set_colours(picture.colours)
        elif getattr(self.window, "rule", None) is not None:
            self.window.apply_rule(self.window.rule)
        else:
            self.view.set_colours({})

    def fade(self, ids):
        self.view.set_faded(ids)

    def update(self):
        """(0.728) «Atualizar instalações» run in the Automation panel, where it says what it did."""
        from . import mep_watch
        return mep_watch.update(self.window)

    def zones(self):
        """(0.746) The technical zones' panel, beside this one."""
        from . import mep_zones
        return mep_zones.show(self.window)


def corners(window, on, panel):
    """Between the side columns while a panel of the foot is open, not under them: the Automation keeps its height. (0.740)
    Closed: unless the other one is still open."""
    others = [getattr(window, name, None) for name in ("mep_center", "mep_zones", "coordination_panel")]
    on = on or any(p is not None and p is not panel and p.toggleViewAction().isChecked() for p in others)
    for corner, side in CORNERS:
        window.setCorner(corner, side if on else QtCore.Qt.DockWidgetArea.BottomDockWidgetArea)


class MepCenter(QtWidgets.QDockWidget):
    def __init__(self, parent, host):
        super().__init__(t("mep.ce.title"), parent)
        self.setObjectName("mep_center")
        self.host = host
        self.center = None
        self.took = 0.0                         # s: the last reading
        self.stale = True
        self._rows = {}                         # key -> Row
        self._opened = set(OPEN)                # the lines left open
        self._uid = None                        # the project read (the window may show another)
        self._isolates = False                  # whether the panel isolated or hid something
        self._painted = False
        self._filling = False
        body = QtWidgets.QWidget()
        column = QtWidgets.QVBoxLayout(body)
        column.setContentsMargins(6, 4, 6, 4)
        column.setSpacing(4)
        row = QtWidgets.QHBoxLayout()
        self.by_label, self.by = QtWidgets.QLabel(t("mep.ce.by")), self._combo("by", mc.BY)
        self.on_label, self.on_view = QtWidgets.QLabel(t("mep.ce.on_view")), self._combo("pic", mc.PICTURES)
        self.on_view.setToolTip(t("mep.ce.tip.on_view"))
        self.by.currentIndexChanged.connect(lambda _k: self._list())
        self.on_view.currentIndexChanged.connect(lambda _k: self._paint())
        for w in (self.by_label, self.by, self.on_label, self.on_view):
            row.addWidget(w)
        self.buttons = {}
        for name, act in (("only", self.isolate), ("hide", self.hide_chosen), ("fade", self.fade), ("all", self.show_all),
                          ("refresh", self.refresh)):
            b = QtWidgets.QPushButton(t("mep.ce." + name))
            b.setObjectName("mep_center_" + name)
            if name != "refresh":
                b.setToolTip(t("mep.ce.tip." + name))
            b.clicked.connect(lambda _on=False, act=act: act())
            row.addWidget(b)
            self.buttons[name] = b
        self.zones_button = QtWidgets.QPushButton(t("mep.zp.open"))        # (0.746)
        self.zones_button.setObjectName("mep_center_zones")
        self.zones_button.setToolTip(t("mep.zp.tip.open"))
        self.zones_button.clicked.connect(lambda _on=False: self.host.zones())
        row.addWidget(self.zones_button)
        self.update_button = QtWidgets.QPushButton(t("mep.ce.update"))     # (0.728: only while something is out of place)
        self.update_button.setObjectName("mep_center_update")
        self.update_button.clicked.connect(lambda _on=False: self.host.update())
        self.update_button.setVisible(False)
        row.addWidget(self.update_button)
        self.summary = QtWidgets.QLabel()       # (beside them: the list has the height)
        self.summary.setObjectName("mep_center_summary")
        self.summary.setWordWrap(True)
        self.summary.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
        self.summary.setMinimumWidth(180)
        row.addSpacing(6)
        row.addWidget(self.summary, 1)
        column.addLayout(row)
        self.legend = QtWidgets.QLabel()        # (the picture's colours and what it does not cover)
        self.legend.setObjectName("mep_center_legend")
        self.legend.setWordWrap(True)
        self.legend.setVisible(False)
        column.addWidget(self.legend)
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setObjectName("mep_center_tree")
        self.tree.setHeaderLabels([t("mep.ce.col." + c) for c in COLUMNS])
        self.tree.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tree.setToolTip(t("mep.ce.tip.list"))
        self.tree.header().setStretchLastSection(True)
        self.tree.itemSelectionChanged.connect(self._chosen_changed)
        self.tree.itemDoubleClicked.connect(lambda item, _c: self._go(item))
        self.tree.itemExpanded.connect(lambda item: self._opened.add(item.data(0, KEY)))
        self.tree.itemCollapsed.connect(lambda item: self._opened.discard(item.data(0, KEY)))
        self.tree.setExpandsOnDoubleClick(False)
        column.addWidget(self.tree, 1)
        self.setWidget(body)
        self.timer = QtCore.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(WAIT)
        self.timer.timeout.connect(self._again)
        self.looks = QtCore.QTimer(self)        # (another theme: its colours in the list and the legend)
        self.looks.setSingleShot(True)
        self.looks.timeout.connect(self.restyle)
        self.visibilityChanged.connect(lambda shown: self.refresh() if shown and self.stale else None)
        self._buttons()

    def _combo(self, what, keys):
        box = QtWidgets.QComboBox()
        box.setObjectName("mep_center_" + what)
        for key in keys:
            box.addItem(t("mep.ce.{}.{}".format(what, key)), key)
        return box

    # ---- read
    def changed(self):
        """The project changed: what is shown is of before it — another project's: gone."""
        self.stale = True
        if self._uid is not None and getattr(self.host.doc(), "uid", None) != self._uid:
            self._uid = self.center = None
            self.took = 0.0                     # (how long the other one took says nothing of this one: read, not «changed since»)
            self._isolates = False
            self.show_all(mine=True)
            self.tree.clear()
            self._rows = {}
            self._say("")
            self._buttons()
        if self.isVisible():
            self.timer.start()

    def _again(self):
        """After a change, once it is quiet: read again when that is quick; else said, and nothing painted that is no longer
        so."""
        if not self.stale or not self.isVisible():
            return
        if self.took <= QUICK:
            self.refresh()
            return
        self.on_view.setCurrentIndex(0)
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
            self.center = mc.read(doc)
        except RuntimeError:                    # (the IFC still being read)
            self.center = None
            self._say(t("mep.ce.loading"))
            self.timer.start()
            return
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.took, self.stale, self._uid = time.perf_counter() - start, False, getattr(doc, "uid", None)
        self._list()
        self._paint()

    def _say(self, words, colour=None):
        self.summary.setText(words)
        self.summary.setToolTip(words)
        self.summary.setStyleSheet("color: %s;" % theme.qcolor(theme.C[colour]).name() if colour else "")

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QtCore.QEvent.Type.StyleChange and self.center is not None:
            self.looks.start(0)

    def restyle(self):
        """The theme changed: the colours of the list and of what is painted."""
        if self.center is not None:
            self._list()
            self._paint()

    # ---- the list
    def _list(self):
        if self.center is None:
            return
        kept = {item.data(0, KEY) for item in self.tree.selectedItems()}
        self._filling = True
        self.tree.clear()
        self._rows = {}
        some = bool(self.center.pieces)
        self._say(mc.summary(self.center) if some else t("mep.ce.empty"))
        for row in mc.rows(self.host.doc(), self.center, self.by.currentData()) if some else ():
            self._item(self.tree.invisibleRootItem(), row, kept)
        for col, most in ((0, 520), (1, 80), (2, 110), (3, 280)):
            self.tree.resizeColumnToContents(col)
            self.tree.setColumnWidth(col, min(self.tree.columnWidth(col) + 12, most))
        self._filling = False
        self._buttons()

    def _item(self, parent, row, kept):
        self._rows[row.key] = row
        item = QtWidgets.QTreeWidgetItem(parent, [
            row.title, "" if row.n is None else str(row.n), "" if not row.length else "{} m".format(_n(row.length)),
            mc.state_words(row.state) if row.state else "", row.storey])
        item.setData(0, KEY, row.key)
        item.setToolTip(0, row.title)
        item.setTextAlignment(1, QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
        item.setTextAlignment(2, QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
        if parent is self.tree.invisibleRootItem():
            font = item.font(0)
            font.setBold(True)
            item.setFont(0, font)
        if row.level in LEVEL_COLOUR:
            item.setForeground(0, QtGui.QBrush(theme.qcolor(theme.C[LEVEL_COLOUR[row.level]])))
        if row.state:
            item.setIcon(3, _dot(mc.STATE_COLOURS[row.state]))
        for child in row.rows:
            self._item(item, child, kept)
        item.setExpanded(row.key in self._opened)
        item.setSelected(row.key in kept)

    def chosen(self):
        """The elements of the lines chosen, each once."""
        out = {}
        for item in self.tree.selectedItems():
            row = self._rows.get(item.data(0, KEY))
            out.update(dict.fromkeys(row.ids if row is not None else ()))
        return list(out)

    def _chosen_changed(self):
        self._buttons()
        if not self._filling and self.chosen():
            self.host.choose(self.chosen())

    def _go(self, item):
        row = self._rows.get(item.data(0, KEY))
        if row is not None and row.ids:
            self.host.go(row.ids)

    def _buttons(self):
        some = bool(self.chosen())
        self.buttons["only"].setEnabled(some)
        self.buttons["hide"].setEnabled(some)
        self.buttons["fade"].setEnabled(self.center is not None and bool(self.center.pieces))
        away = self.center.apart if self.center is not None else 0
        self.update_button.setVisible(bool(away))
        self.update_button.setToolTip(t("mep.ce.tip.update", n=away))
        self.update_button.setStyleSheet("QPushButton { color: %s; font-weight: 600; }" % theme.qcolor(theme.C["attention"]).name())

    # ---- the view, for now
    def isolate(self):
        ids = self.chosen()
        if ids:
            self._isolates = True
            self.host.only(ids)

    def hide_chosen(self):
        ids = self.chosen()
        if ids:
            self._isolates = True
            self.host.only(self.host.all_ids() - set(ids))

    def fade(self):
        """All but the elements chosen (none: but the installations) seen through."""
        if self.center is not None:
            self.host.fade(self.host.all_ids() - set(self.chosen() or self.center.pieces))

    def show_all(self, mine=False):
        """The view as it was: no result, nothing seen through, all shown (mine: unless it was isolated elsewhere)."""
        self.on_view.setCurrentIndex(0)
        self.host.fade(())
        if self._isolates or not mine:
            self._isolates = False
            self.host.only(None)

    def _paint(self):
        """The result chosen over the model, its colours told under the summary."""
        kind = self.on_view.currentData()
        if kind == "none" or self.center is None:
            self.legend.setVisible(False)
            if self._painted:
                self._painted = False
                self.host.paint(None)
            return
        picture = mc.picture(self.host.doc(), self.center, kind)
        self.legend.setText(_legend_html(picture))
        self.legend.setVisible(bool(picture.legend or picture.said))
        if picture.empty:
            if self._painted:
                self._painted = False
                self.host.paint(None)
            return
        self._painted = True
        self.host.paint(picture)

    def take_corners(self, on):
        corners(self.host.window, on, self)

    def closeEvent(self, event):
        self.show_all(mine=True)
        self.take_corners(False)
        super().closeEvent(event)


def _dot(colour):
    """A small round mark of a colour (the state's)."""
    pix = QtGui.QPixmap(24, 24)
    pix.setDevicePixelRatio(2.0)
    pix.fill(QtCore.Qt.GlobalColor.transparent)
    p = QtGui.QPainter(pix)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    p.setPen(QtCore.Qt.PenStyle.NoPen)
    p.setBrush(QtGui.QColor(colour))
    p.drawEllipse(QtCore.QRectF(2, 2, 8, 8))
    p.end()
    return QtGui.QIcon(pix)


def _legend_html(picture):
    import html
    parts = ['<span style="color:{};">&#9632;</span>&nbsp;{}'.format(colour, html.escape(words).replace(" ", "&nbsp;"))
             for colour, words in picture.legend[:LEGEND_MOST]]
    if len(picture.legend) > LEGEND_MOST:
        parts.append(html.escape(t("mep.more", n=len(picture.legend) - LEGEND_MOST)))
    muted = theme.qcolor(theme.C["muted"]).name()
    said = " ".join(html.escape(s if s.endswith(".") else s + ".") for s in picture.said)
    return "&nbsp;&nbsp; ".join(parts) + ('{}<span style="color:{};">{}</span>'.format("<br>" if parts else "", muted, said)
                                          if said else "")


def show(window):
    """The panel of a window shown, made the first time it is asked for: at the foot, beside the Verifier's."""
    panel = getattr(window, "mep_center", None)
    first = panel is None
    if first:
        panel = window.mep_center = MepCenter(window, Host(window))
        window.addDockWidget(QtCore.Qt.DockWidgetArea.BottomDockWidgetArea, panel)
        beside = getattr(window, "verify_panel", None)
        if beside is not None:
            window.tabifyDockWidget(beside, panel)
        window.doc.subscribe(lambda changed, removed: panel.changed())
        if hasattr(window, "panels_menu"):
            window.panels_menu.addAction(panel.toggleViewAction())
    panel.take_corners(True)
    panel.show()
    panel.raise_()
    if first:
        window.resizeDocks([panel], [HEIGHT], QtCore.Qt.Orientation.Vertical)
    if panel.stale:
        panel.refresh()
    return panel
