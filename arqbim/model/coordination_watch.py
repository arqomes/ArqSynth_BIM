"""(0.740) AutoCoordination that goes along with the work (docs/ARQSYNTH_AUTOCOORDINATION.md §4-B): the list of what is out of
date kept, and only what a change may have touched asked again.

`Watch` is told of every change (it only takes note: it runs inside the document's own notification) and says which module
is to be read next; whoever has it — the «Coordenação» panel — reads them one at a time, when the program is at rest. A
module whose reading takes long is never read by itself: it is told as not checked since the change, never as up to date.
It also keeps what changed since it began, for the sheets that show it. It changes nothing in the project."""

import time
import weakref

from ..core.coordination import levels as lv
from ..core.coordination import watch as wt
from . import coordination as co
from . import schedules
from .document import ALL_MARKERS, AUTOMATION_CHANGED

QUICK = 0.4                 # s: a module read in less is read again by itself
COLD = 2.0                  # s: …and once more, the first time it took up to this: a first reading is always slower
HOW_DIMS = "dims"           # Document.automation's key with how the plans were dimensioned: the dimensions' alone


class Shown:
    """A sheet that shows what changed."""

    def __init__(self, uid, number, name, sure):
        self.uid, self.number, self.name, self.sure = uid, number, name, sure


class Watch:
    def __init__(self, doc):
        self.doc = doc
        self.reset()

    # ---- what is known
    def reset(self):
        """Another project, or a start: nothing is known, everything is to be read."""
        doc = self.doc
        self.uid = getattr(doc, "uid", None)
        self.known = {}                         # module -> Asked
        self.due = set(lv.MODULES)              # modules to be read again
        self.asked = set()                      # …those asked for by hand: read however long they take
        self.seconds = {}                       # module -> its last two readings' times
        self._noted = frozenset()               # the modules touched since they were last settled
        self._changes = self._whole = self._automated = False
        self._things = {}                       # element -> (its class, its storey), as it was last seen
        self._settings = self._automation = None
        self.start_over()
        if not getattr(doc, "loading", False):
            self._look()

    def start_over(self):
        """What changed is counted from now on."""
        self.since = time.time()
        self._base = self._mark(self.doc.last_command())
        self.steps = []                         # [(its command, {element: (its class, its storeys)})]

    @staticmethod
    def _mark(cmd):
        return weakref.ref(cmd) if cmd is not None else (lambda: None)

    def _look(self):
        self._things = {o.id: (o.ifc_class, o.storey) for o in self.doc.objects.values() if getattr(o, "is_bim", False)}
        self._settings, self._automation = self._settings_now(), dict(self.doc.automation)

    def _settings_now(self):
        """The storeys and what the project, its site and its buildings keep of the program's: where every module keeps how
        it was asked. (Text, compared as it is.)"""
        ifc = self.doc.ifc
        kept = [tuple(sorted((k, str(v)) for k, v in ifc._params(e).items()))
                for c in ("IfcProject", "IfcSite", "IfcBuilding") for e in ifc.file.by_type(c)]
        return ifc.storeys(), kept

    # ---- told of a change
    def changed(self, changed, removed):
        """(the document's listener: quick) Takes note of a change. True when the project is another one."""
        doc = self.doc
        if getattr(doc, "uid", None) != self.uid:
            self.reset()
            return True
        if getattr(doc, "loading", False):
            self._whole = True
            return False
        if getattr(doc, "told_as_before", False):       # (0.745: a trial undone: what was read is still so)
            return False
        ids = {g for g in changed if isinstance(g, str) and g not in ALL_MARKERS} | {g for g in removed if isinstance(g, str)}
        marks = {g for g in changed if isinstance(g, str) and g in ALL_MARKERS}
        sketches = any(not isinstance(g, str) for g in changed) or any(not isinstance(g, str) for g in removed)
        self._changes = True
        self._automated = self._automated or AUTOMATION_CHANGED in marks    # (what of it changed: seen once it is quiet)
        step = {}
        for g in ids:
            was, o = self._things.get(g), doc.get(g)
            now = (o.ifc_class, o.storey) if o is not None and getattr(o, "is_bim", False) else None
            seen = now or was
            step[g] = (seen[0] if seen else None, tuple({x[1] for x in (was, now) if x and x[1] is not None}))
            if now is not None:
                self._things[g] = now
        if step or sketches or marks != {AUTOMATION_CHANGED}:       # (each change by itself: a silent one is of everything)
            self._noted |= wt.touched({c for c, _s in step.values()}, sketches, marks - {AUTOMATION_CHANGED})
        self._keep(step)
        return False

    def _keep(self, step):
        """The change put on the list of those since the start — or, when it is an undo, what was undone taken off it."""
        top, n = self.doc.last_command(), len(self.steps)
        if top is self._base():
            self.steps = []
            return
        while self.steps and not self._stands(self.steps[-1][0]()):
            self.steps.pop()
        if len(self.steps) < n:
            return
        if self.steps and self.steps[-1][0]() is top:
            self.steps[-1][1].update(step)      # (the same step told again)
        elif step:
            self.steps.append((self._mark(top), step))

    def _stands(self, cmd):
        """Whether a command is still done: on the undo list, by itself or joined with others in one step."""
        def has(c):
            return c is cmd or any(has(x) for x in getattr(c, "commands", ()))
        return cmd is not None and any(has(c) for c in reversed(self.doc._undo))

    def settle(self):
        """What was noted turned into the modules to be read again. Returns them."""
        doc = self.doc
        if getattr(doc, "loading", False):
            return frozenset()
        if not self._changes and not self._whole:
            return frozenset()
        out, automation, settings = self._noted, dict(doc.automation), self._settings_now()
        if self._automated:
            before = self._automation or {}
            differ = {k for k in {*automation, *before} if automation.get(k) != before.get(k)}
            out |= {"dimensions"} if differ <= {HOW_DIMS} else wt.ALL       # (how the plans were dimensioned: nobody else's)
        if self._whole or self._settings is None or settings != self._settings:
            out = wt.ALL
        if self._whole:
            self._look()
        self._settings, self._automation = settings, automation
        self._noted, self._changes, self._whole, self._automated = frozenset(), False, False, False
        for g in [g for g in self._things if doc.get(g) is None]:
            del self._things[g]
        self.due |= out
        return out

    # ---- reading
    def ask(self, modules=None):
        """These (all) asked for by hand: read whatever they take."""
        self.settle()
        these = set(modules or lv.MODULES)
        self.due |= these
        self.asked |= these

    def slow(self, module):
        """Whether a module takes too long to be read without being asked for. One never read in this project: nobody knows."""
        times = self.seconds.get(module)
        if not times:
            return True
        return times[0] > COLD if len(times) == 1 else min(times) > QUICK

    def next(self):
        """The module to be read now: those asked for by hand first, then those that are quick; None: nothing."""
        for these in (self.asked & self.due, {m for m in self.due if not self.slow(m)}):
            for module in lv.MODULES:
                if module in these:
                    return module
        return None

    def read(self, module):
        """A module read: what it says is the project's as it is now. (Its own checks are commands: they are not put in the
        journal of what the architect ran.)"""
        doc = self.doc
        log = getattr(doc, "command_log", None)
        before = list(log) if log is not None else None
        start = time.perf_counter()
        try:
            self.known[module] = co.read(doc, (module,))
        finally:
            if before is not None:
                log[:] = before
        self.seconds[module] = (self.seconds.get(module, []) + [time.perf_counter() - start])[-2:]
        self.due.discard(module)
        self.asked.discard(module)

    def take(self, read):
        """(0.745) {module: Asked} read of the project as it is now by somebody else (a change tried): not read twice."""
        self.settle()
        for module, asked in read.items():
            self.known[module] = asked
            self.due.discard(module)
            self.asked.discard(module)

    # ---- what it says
    def all(self):
        """Everything known, in one Asked — the rows of what is to be read again are as they were before the change."""
        out = co.Asked()
        for module in lv.MODULES:
            found = self.known.get(module)
            if found is not None:
                out.modules += found.modules
                out.rows += found.rows
        return out

    def behind(self):
        """The modules to be read again that are to be told, in order: those with something in the project, those never read,
        and those that had nothing but take too long to be looked at by themselves (nobody would know there is something now)."""
        return [m for m in lv.MODULES if m in self.due and (m not in self.known or self.known[m].modules or self.slow(m))]

    def fresh(self):
        """The modules up to date: read since the last change, and nothing to say of them."""
        found = self.all()
        states = lv.states(found.modules, found.rows)
        return [m for m in found.modules if m not in self.due and states[m] == lv.FRESH]

    # ---- the sheets
    def changes(self):
        """[(element, its class, its storeys)] of what changed since the start, each once."""
        out = {}
        for _cmd, step in self.steps:
            for g, (cls, storeys) in step.items():
                out[g] = (cls or (out.get(g) or (None,))[0], {*(out[g][1] if g in out else ()), *storeys})
        return [(g, cls, tuple(storeys)) for g, (cls, storeys) in out.items()]

    def sheets(self):
        """[Shown] the sheets that show something of what changed since the start, or may: those sure first."""
        return sheets_showing(self.doc, self.changes())


# ---------------------------------------------------------------- the sheets that show a change

def sheets_showing(doc, changes):
    """[Shown] the sheets that show something of `changes` ([(element, its class, its storeys)]), or may: those sure first."""
    out = []
    if not changes:
        return out
    from .sheets import number_of
    for sheet in doc.sheets:
        how = max((_shown(doc, v, changes) for v in sheet.views), default=wt.NO)
        if how:
            out.append(Shown(sheet.uid, number_of(doc.sheets, sheet, doc.title_block), sheet.name, how == wt.SURE))
    return sorted(out, key=lambda s: not s.sure)


def _shown(doc, view, changes):
    kind, ref = view.kind, view.ref
    if kind == "detail":                                # (a piece of another view: as that one)
        detail = doc.detail(ref)
        if detail is None or not detail.parent:
            return wt.MAY
        if detail.parent[0] == "plan":
            return min(wt.MAY, wt.shown("detail", ref, changes, _drawn(doc, detail.parent[1])))
        return wt.MAY
    if kind in wt.OF_STOREY:
        return wt.shown(kind, ref, changes, _drawn(doc, ref))
    if kind == "schedule":
        return wt.shown(kind, ref, changes, classes=_classes(doc, ref))
    return wt.shown(kind, ref, changes)


def _drawn(doc, storey):
    """The storeys a plan draws: its own, and the one under it when the view asks for it."""
    out, under = [storey], getattr(doc.view_settings(("plan", storey)), "underlay", None)
    levels = [g for g, _n, _z in doc.storeys()]
    if under and storey in levels:
        k = levels.index(storey) + (-1 if under == "below" else 1)
        if 0 <= k < len(levels):
            out.append(levels[k])
    return tuple(out)


def _classes(doc, ref):
    if str(ref).startswith("def:"):
        own = next((d for d in doc.schedule_defs if "def:" + d.uid == ref), None)
        ref = own.category if own is not None else None
    found = schedules.CATEGORIES.get(ref)
    return found[0] if found else None


# ---------------------------------------------------------------- where a line is

def storeys_of(doc, row):
    """The storeys (GlobalIds, the lowest first) a line speaks of; () when it is of none in particular."""
    out = {row.view[1]} if row.view and row.view[0] == "plan" else set()
    for g in row.elements:
        o = doc.get(g)
        out.add(o.storey if o is not None and getattr(o, "is_bim", False) else _space_storey(doc, g))
    return tuple(g for g, _n, _z in doc.storeys() if g in out)


def _space_storey(doc, guid):
    e = doc.ifc.by_guid(guid)
    return doc.ifc.space_storey(guid) if e is not None and e.is_a("IfcSpace") else None


def rooms_in(doc, ids):
    """Those of these that are rooms (they are not elements of the view: they are chosen and framed by their outline)."""
    return [g for g in ids if doc.get(g) is None and (e := doc.ifc.by_guid(g)) is not None and e.is_a("IfcSpace")]
