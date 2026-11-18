"""(0.647) The projects open as tabs over the views' tabs, as a browser's (docs/PLANO-PROJETOS-ABERTOS.md, step 3 — the
owner's choice): each its name (its file's, else «sem título 2»…), a * while it has changes not saved, its file's
path as its tip; a click brings it to the front, its × closes it («Guardar?» when it changed), its right button
closes it or the others. Shown while two projects or more are open (one alone: its name in the header, the 3D
view as tall as ever). The window does the switching and the closing."""

from PySide6 import QtCore, QtWidgets

from ..i18n import t
from . import theme


def style():
    """The bar in the theme's colours — its own (the views' tabs take the system's, whose text was white on white in
    Windows' light look)."""
    c = theme.C
    return ("QTabBar#project_bar {{ background: {bar}; border: none; border-bottom: 1px solid {line}; }}"
            "QTabBar#project_bar::tab {{ color: {muted}; background: transparent; padding: 3px 8px 3px 10px;"
            " border: none; border-right: 1px solid {line}; border-top: 2px solid transparent; }}"
            "QTabBar#project_bar::tab:hover:!selected {{ background: {hover}; color: {text}; }}"
            "QTabBar#project_bar::tab:selected {{ background: {soft}; color: {text}; font-weight: 600;"
            " border-top: 2px solid {accent}; }}").format(
        bar=c["bar"], line=c["line"], muted=c["muted"], text=c["text"], hover=c["button_hover"],
        soft=c["select_soft"], accent=c["accent"])


class ProjectTabs(QtCore.QObject):
    def __init__(self, bar, window):
        """bar: its QTabBar; window: the main window (its projects, project_label, switch_project, close_project,
        close_project_behind)."""
        super().__init__(bar)
        self.bar, self.window = bar, window
        self.slots = []                    # per tab, its project's slot
        bar.setObjectName("project_bar")
        bar.setTabsClosable(True)
        bar.setMovable(False)
        bar.setDocumentMode(True)
        bar.setExpanding(False)
        bar.setUsesScrollButtons(True)
        bar.setElideMode(QtCore.Qt.TextElideMode.ElideMiddle)
        bar.setDrawBase(False)
        bar.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        bar.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        bar.setStyleSheet(style())
        bar.tabBarClicked.connect(self._clicked)
        bar.tabCloseRequested.connect(self._close)
        bar.customContextMenuRequested.connect(self._menu)
        bar.hide()

    def restyle(self):
        self.bar.setStyleSheet(style())

    def refresh(self):
        """The tabs as the projects open are now: added, taken away, named again, the one in front chosen."""
        w = self.window
        projects = w.projects
        slots = [] if w.no_project else list(projects.slots)
        blocked = self.bar.blockSignals(True)
        if slots != self.slots:
            while self.bar.count():
                self.bar.removeTab(0)
            for _slot in slots:
                self.bar.addTab("")
            self.slots = slots
        for k, slot in enumerate(slots):
            text = w.project_label(slot) + (" *" if slot.modified(w.doc) else "")
            if self.bar.tabText(k) != text:
                self.bar.setTabText(k, text)
            tip = slot.path(w.doc) or t("ptabs.not_saved")
            if self.bar.tabToolTip(k) != tip:
                self.bar.setTabToolTip(k, tip)
        if projects.front in slots and self.bar.currentIndex() != slots.index(projects.front):
            self.bar.setCurrentIndex(slots.index(projects.front))
        self.bar.blockSignals(blocked)
        # (shown with two projects or more: one alone is named in the header, and the 3D view keeps its height)
        self.bar.setVisible(len(slots) > 1)

    def text(self):
        """The tabs as written, the one in front marked «[…]» (used by tests)."""
        return " | ".join(("[{}]" if k == self.bar.currentIndex() else "{}").format(self.bar.tabText(k))
                          for k in range(self.bar.count()))

    def _clicked(self, k):
        if 0 <= k < len(self.slots) and self.slots[k] is not self.window.projects.front:
            slot = self.slots[k]
            # (after the click is over: the bar is made again by the switch)
            QtCore.QTimer.singleShot(0, lambda s=slot: self.window.switch_project(s))

    def _close(self, k):
        if 0 <= k < len(self.slots):
            slot = self.slots[k]
            QtCore.QTimer.singleShot(0, lambda s=slot: self.window.close_project_behind(s))

    def _menu(self, pos):
        k = self.bar.tabAt(pos)
        if not 0 <= k < len(self.slots):
            return
        slot = self.slots[k]
        menu = QtWidgets.QMenu(self.bar)
        menu.addAction(t("ptabs.close"), lambda: self.window.close_project_behind(slot))
        others = menu.addAction(t("ptabs.close_others"), lambda: self.window.close_other_projects(slot))
        others.setEnabled(len(self.slots) > 1)
        menu.exec(self.bar.mapToGlobal(pos))
