"""(0.728) A fixture or an appliance moved away from the pipes it was joined to: said at once, in the balloon over the view,
with the button that puts it right («Atualizar instalações», docs/ARQSYNTH_AUTOMEP.md §7-E). Only what changed is looked at —
its own connections —: it costs nothing in a big building.

(0.752) Its pipes go after it by themselves (model/fixture_follow.py): what is told is what could not, and why."""

from PySide6 import QtCore, QtGui

from ..i18n import t
from ..model import mep_update as mu
from ..model.mep_commands import _names

WAIT = 250                  # ms after the last change
MANY = 400                  # more things changed at once than this: a project opened, not a fixture moved
FLOW = "native:atualizar_instalacoes"


def update(window):
    """The automation run as if it were chosen in its panel, where its result is read. Returns the Run."""
    panel = window.automation_panel
    if window.module != "automation" or not panel.isVisible() or panel.visibleRegion().isEmpty():
        window.set_module("automation")                 # (in view already, asking for it would put it away)
    panel.choose(FLOW)
    return panel.run_chosen()


class Watch(QtCore.QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self._ids, self._told = set(), set()    # changed since it last looked; told already, and still away
        self.act = QtGui.QAction(t("mep.cmd.update"), self)
        self.act.triggered.connect(lambda _on=False: update(window))
        self.timer = QtCore.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(WAIT)
        self.timer.timeout.connect(self.look)
        window.doc.subscribe(self._changed)

    def _changed(self, changed, removed):
        doc = self.window.doc
        if getattr(doc, "loading", False) or len(changed) > MANY:
            self._ids.clear()
            return
        self._ids |= {g for g in changed if isinstance(g, str)}
        if self._ids:
            self.timer.start()

    def look(self):
        doc, ids = self.window.doc, self._ids
        self._ids = set()
        if getattr(doc, "loading", False):
            return
        away = mu.left_behind(doc, ids | self._told)
        fresh = [g for g in away if g not in self._told]
        self._told = set(away)
        got, doc.fixtures_followed = doc.fixtures_followed, None
        behind = {g: why for g, why in got.behind.items() if g in away} if got is not None else {}
        crossed = {g: what for g, what in got.crossed.items() if g in ids and doc.get(g) is not None} if got is not None else {}
        if behind:                                      # (moved now: told again, as why it is may be another)
            text = t("mep.watch.why", names=_names(doc, list(behind), 3), why="; ".join(dict.fromkeys(behind.values())))
            through = [what for g, what in crossed.items() if g in behind]          # (part of its pipes went, through something)
            if through:
                text += ". " + t("mep.watch.through", what=", ".join(dict.fromkeys(through)))
        elif crossed:
            text = t("mep.watch.cross", names=_names(doc, list(crossed), 3), what=", ".join(dict.fromkeys(crossed.values())))
        elif fresh:
            text = t("mep.watch", names=_names(doc, away, 3))
        else:
            return
        self.act.setText(t("mep.cmd.update"))
        self.window.message(text, True, self.act)
