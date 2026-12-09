"""(0.674) The ArqSynth Automation Engine on a document (docs/ARQSYNTH_AUTOMATION_ROADMAP.md §2): a flow
(core/automation/flow.py) run through the one registry of commands (model/commands.py).

    result = automation.run(doc, flow, inputs={"rows": ["overall"]}, context={"storeys": [...]})

- Checked first (flow.validate): a flow with anything wrong in it does not start.
- One undo step for the whole automation. A step that fails with `on_error: stop` (the default) undoes everything
  the automation had done — the document as it was — and the Run says which step and why; with `skip`, that step is
  left out (what it had done is undone by its own command) and the rest goes on.
- trial=True: it runs, and what it did is undone at once — the Run tells exactly what it would create, change and
  remove, the document, its redo list and its «changed» mark untouched. Commands that write files or print
  (Spec.external) are not run in a trial: they are said.
- cancelled(): asked before each step; True undoes everything and stops. max_seconds: the same when the time is up.
- progress(done, total, step, state): told before and after each step.

No command is ever run that is not registered, and nothing but registered commands can be asked for: a flow is data."""

import time
from dataclasses import dataclass, field

from ..core.automation import flow as flows
from ..core.automation import profiles
from . import commands
from .document import AUTOMATION_CHANGED, Command

MAX_SECONDS = 600.0             # a run longer than this is stopped between steps (None in run(): no limit)
STATES = ("done", "failed", "cancelled", "invalid", "trial", "timeout")
STEP_STATES = ("done", "failed", "skipped", "left_out", "not_run", "external")


@dataclass
class StepRun:
    id: str
    command: str
    state: str = "not_run"          # done | failed (it stopped the run) | skipped (failed, the run went on) |
    #                                 left_out (its condition was not met) | external (not run in a trial) | not_run
    ms: float = 0.0
    created: list = field(default_factory=list)
    changed: list = field(default_factory=list)
    removed: list = field(default_factory=list)
    data: dict = field(default_factory=dict)
    error: str = ""
    message: str = ""

    def to_dict(self):
        out = {"id": self.id, "command": self.command, "state": self.state, "ms": round(self.ms, 1),
               "created": len(self.created), "changed": len(self.changed), "removed": len(self.removed)}
        if self.error:
            out["error"] = self.error
        if self.message:
            out["message"] = self.message
        return out


@dataclass
class Run:
    """What one run of an automation did."""
    automation: str = ""            # the flow's uid
    name: str = ""
    state: str = "done"             # done | failed | cancelled | timeout | invalid (it did not start) | trial
    origin: str = "automation"
    started: float = 0.0            # seconds since 1970
    ms: float = 0.0
    inputs: dict = field(default_factory=dict)
    context: dict = field(default_factory=dict)
    profile: str = ""               # the profile's slug it read
    steps: list = field(default_factory=list)       # StepRun, in the order they ran
    problems: list = field(default_factory=list)    # flow.Problem: why it did not start, and the warnings
    undo_steps: int = 0             # 1 when it left a step to undo
    message: str = ""               # why it stopped, in words

    @property
    def ok(self):
        return self.state in ("done", "trial")

    def step(self, step_id):
        return next((s for s in self.steps if s.id == step_id), None)

    def total(self, what):
        """How many ids the steps that ran created / changed / removed."""
        return sum(len(getattr(s, what)) for s in self.steps if s.state == "done")

    def warnings(self):
        """What the person should know although it went on: the steps skipped, those not run in a trial, the flow's
        own warnings — [(step id, words)]."""
        out = [(p.step, p.text()) for p in self.problems if p.severity == "warning"]
        out += [(s.id, s.message or s.error) for s in self.steps if s.state in ("skipped", "external")]
        return out

    def to_dict(self):
        """For the history (core/automation/library.record): counts, not the ids."""
        out = {"automation": self.automation, "name": self.name, "state": self.state, "origin": self.origin,
               "time": self.started, "ms": round(self.ms, 1), "inputs": dict(self.inputs),
               "scope": {k: (len(v) if isinstance(v, (list, tuple)) else v) for k, v in self.context.items()},
               "profile": self.profile, "steps": [s.to_dict() for s in self.steps],
               "processed": sum(1 for s in self.steps if s.state == "done"),
               "created": self.total("created"), "changed": self.total("changed"),
               "removed": self.total("removed"),
               "skipped": [s.id for s in self.steps if s.state in ("skipped", "left_out", "external", "not_run")],
               "warnings": [w for _s, w in self.warnings()],
               "errors": [p.text() for p in self.problems if p.severity == "error"]
               + [s.message or s.error for s in self.steps if s.state == "failed"]}
        if self.message:
            out["message"] = self.message
        return out


class _Stop(Exception):
    """The run stopped half-way: everything it did is undone (the transaction's rollback)."""

    def __init__(self, state, message=""):
        super().__init__(message)
        self.state = state


def specs():
    """The registry as flow.validate wants it: {command id: {"version", "schema", "external", "read_only"}}."""
    return {s.id: {"version": s.version, "schema": s.schema(), "external": s.external, "read_only": s.read_only}
            for s in commands.all_commands()}


def validate(flow):
    """Everything wrong with a flow for this program: [flow.Problem] ([] it can run)."""
    return flows.validate(flow, specs(), commands.check_params)


def usable(flow):
    """Whether every command it needs exists here (an automation of another program, of a newer version: shown,
    not run)."""
    known = specs()
    return all(command in known for command in flow.commands())


def run(doc, flow, inputs=None, context=None, origin="automation", trial=False, progress=None, cancelled=None,
        max_seconds=MAX_SECONDS, profile=None):
    """The flow run on the document: a Run. Never raises for a flow refused or a step failed.

    inputs: the automation's own parameters (its defaults for those left out). context: where it runs —
    {"view", "storey", "storeys", "selection"}, for the parameters written {"$context": …}. profile: the settings
    of the documentation profile to read (None: the project's — profile_of(doc))."""
    started = time.perf_counter()
    out = Run(automation=flow.uid, name=flow.name, origin=origin, started=time.time(), context=dict(context or {}))
    out.problems = validate(flow)
    if profile is None:
        chosen = profile_of(doc)
        out.profile, profile = chosen.key, chosen.settings
    try:
        out.inputs = flows.input_values(flow, inputs)
    except flows.FlowError as exc:
        out.state, out.message = "invalid", str(exc)
        return _finish(out, started)
    if any(p.severity == "error" for p in out.problems):
        out.state = "invalid"
        out.message = "; ".join(p.text() for p in out.problems if p.severity == "error")
        return _finish(out, started)
    order = flows.order(flow)
    out.steps = [StepRun(s.id, s.command) for s in order]
    known = specs()
    before = doc.undo_mark()
    try:
        if trial:
            with doc.trial():
                _steps(doc, flow, order, out, known, profile, origin, True, progress, cancelled, max_seconds,
                       started)
            out.state = "trial"
        else:
            with commands.transaction(doc, flow.name):
                _steps(doc, flow, order, out, known, profile, origin, False, progress, cancelled, max_seconds,
                       started)
            out.undo_steps = 1 if doc.undo_mark() > before else 0
    except _Stop as stop:
        out.state, out.message = stop.state, str(stop)
        for s in out.steps:                             # (what had been done is undone: said as not done)
            if s.state == "done":
                s.state = "not_run"
                s.created, s.changed, s.removed = [], [], []
    return _finish(out, started)


def _steps(doc, flow, order, out, known, profile, origin, trial, progress, cancelled, max_seconds, started):
    results = {}
    total = len(order)
    for k, step in enumerate(order):
        record = out.steps[k]
        if cancelled is not None and cancelled():
            raise _Stop("cancelled", flows._t("cancelled"))
        if max_seconds is not None and time.perf_counter() - started > max_seconds:
            raise _Stop("timeout", flows._t("timeout", seconds=int(max_seconds)))
        if progress is not None:
            progress(k, total, step, "running")
        if not flows.passes(step.when, out.inputs, results, profile):
            record.state = "left_out"
        elif trial and known[step.command]["external"]:
            record.state, record.message = "external", flows._t("external")
        else:
            params = {key: value for key, value in
                      flows.resolve(step.params, out.inputs, results, profile, out.context).items()
                      if value is not None}
            result = commands.run(doc, step.command, params, origin=origin)
            record.ms = result.ms
            if result.ok:
                record.state = "done"
                record.created, record.changed, record.removed = result.created, result.changed, result.removed
                record.data = result.data
                results[step.id] = {"created": result.created, "changed": result.changed,
                                    "removed": result.removed, "data": result.data}
            else:
                record.error, record.message = result.error, result.message
                if step.on_error == "skip":
                    record.state = "skipped"
                else:
                    record.state = "failed"
                    raise _Stop("failed", "{}: {}".format(step.label or step.id, result.message or result.error))
        if progress is not None:
            progress(k + 1, total, step, record.state)


def _finish(out, started):
    out.ms = (time.perf_counter() - started) * 1000.0
    return out


# ---------------------------------------------------------------- where it runs

def context_of(doc, view=None, selection=()):
    """The place a flow runs on, from the document: the storey being worked on, every storey (from the lowest), the
    view in front (("plan", storey guid)…: as a list, for JSON) and what is chosen."""
    try:
        levels = sorted(doc.storeys(), key=lambda s: s[2])
    except Exception:                                   # noqa: BLE001  (the IFC still being read)
        levels = []
    out = {"storeys": [g for g, _n, _z in levels], "selection": [s for s in selection if isinstance(s, str)]}
    active = getattr(doc, "active_storey", None)
    if view is not None and len(view) > 1 and view[0] == "plan":
        active = view[1]
    if active is not None:
        out["storey"] = active
    if view is not None:
        out["view"] = [str(part) for part in view]
    return out


# ---------------------------------------------------------------- the project's profile

class AutomationChange(Command):
    """The project's automation settings replaced (Document.automation), one undo step."""

    def __init__(self, label, before, after):
        self.label = label
        self.before, self.after = dict(before), dict(after)

    def do(self, doc):
        doc.automation = dict(self.after)
        doc._changed.add(AUTOMATION_CHANGED)

    def undo(self, doc):
        doc.automation = dict(self.before)
        doc._changed.add(AUTOMATION_CHANGED)


def set_profile(doc, slug, label=""):
    """The documentation profile the project uses (its key in the library, "native:…" / "user:…"; "": none
    chosen — the program's default). One undo step; nothing when it is the one it has."""
    slug = str(slug or "")
    if slug == str(doc.automation.get("profile") or ""):
        return None
    after = dict(doc.automation)
    if slug:
        after["profile"] = slug
    else:
        after.pop("profile", None)
    return doc.execute(AutomationChange(label or "Perfil de documentação", doc.automation, after))


def profile_of(doc):
    """The project's documentation profile (core/automation/profiles.Profile): the one it chose; when that one is
    no longer in the library, or none was chosen, the program's first."""
    return profiles.find(str(getattr(doc, "automation", {}).get("profile") or "")) or profiles.default()
