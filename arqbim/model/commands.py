"""(0.661) The command engine (docs/CONCEPCAO-ARQUITETURA.md §2): the program's commands by a name that does not
change — "concept.space.create", "bim.walls.create" —, each with its version, the parameters it takes (a schema,
checked before it runs), what must be true for it to run, and a result that says what it made, changed and removed.
The window, an algorithm, a saved automation and an AI all run a command the same way:

    result = commands.run(doc, "concept.space.create", {"name": "Sala", "target_area": 25.0}, origin="manual")

What it does to the document is one undo step; if it fails half-way, what it had done is undone (a transaction) and
the result says why. `preview=True` checks everything and says what it would do, the document untouched. Every run
is written in the document's journal with where it came from (ORIGINS).

This sits on top of Document.execute: the commands made the old way (IfcCommand…) go on working as they did, and are
what a registered command's function executes."""

import contextlib
import json
import logging
import os
import time
from dataclasses import dataclass, field

# where a run came from
ORIGINS = ("manual", "rule", "spatial", "macro", "automation", "event", "local_language", "ai_cache", "ai_external")
JOURNAL_MOST = 5000             # runs kept in a document's journal (the oldest dropped)
JOURNAL_ENV = "ARQSYNTH_DIARIO"  # a file path: every run also written there, a JSON line each (off unless set)

_TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": (list, tuple),
          "object": dict}


class CommandError(ValueError):
    """A command refused or failed: `code` for programs ("invalid_params", "precondition", "unknown_command"…),
    the message for people."""

    def __init__(self, code, message=""):
        super().__init__(message or code)
        self.code = code


@dataclass(frozen=True)
class Spec:
    """A registered command. run(doc, params, context) does it and returns a dict — "created" / "changed" /
    "removed" (ids) go to the result's lists, the rest to its data. check(doc, params) returns why it cannot run now
    (a text) or None. preview(doc, params) returns what it would do, changing nothing."""
    id: str
    run: object
    name: tuple = ("", "")          # (Portuguese, English)
    category: str = ""
    version: int = 1
    params: dict = field(default_factory=dict)      # JSON-schema properties
    required: tuple = ()
    check: object = None
    preview: object = None
    read_only: bool = False
    external: bool = False          # (0.674) it writes files, prints or sends something out of the document: what an
    #                                 undo does not take back — an automation's trial run leaves it out

    def schema(self):
        return {"type": "object", "properties": dict(self.params), "required": list(self.required),
                "additionalProperties": False}


@dataclass
class Result:
    ok: bool
    command: str
    version: int = 1
    origin: str = "manual"
    created: list = field(default_factory=list)
    changed: list = field(default_factory=list)
    removed: list = field(default_factory=list)
    data: dict = field(default_factory=dict)
    error: str = ""                 # the code of what went wrong ("" none)
    message: str = ""               # …and its words
    undo_steps: int = 0             # 1 when it left a step to undo
    preview: bool = False
    ms: float = 0.0

    def to_dict(self):
        out = {"ok": self.ok, "command": self.command, "version": self.version, "origin": self.origin}
        for key in ("created", "changed", "removed", "data", "error", "message"):
            if getattr(self, key):
                out[key] = getattr(self, key)
        if self.preview:
            out["preview"] = True
        return out


@dataclass
class Context:
    """What a command's function is told of the run it is in."""
    origin: str = "manual"
    depth: int = 0                  # 0: run by the caller; 1…: by another command


_REGISTRY = {}


def register(spec, replace=False):
    if spec.id in _REGISTRY and not replace:
        raise ValueError("command registered twice: {}".format(spec.id))
    _REGISTRY[spec.id] = spec
    return spec


def command(command_id, name=("", ""), category="", version=1, params=None, required=(), check=None, preview=None,
            read_only=False, external=False):
    """Decorator: the function run(doc, params, context) registered as `command_id`."""
    def wrap(fn):
        register(Spec(command_id, fn, tuple(name), category, version, dict(params or {}), tuple(required), check,
                      preview, read_only, external))
        return fn
    return wrap


def get(command_id):
    _load()
    return _REGISTRY.get(command_id)


def all_commands():
    """Every registered command, by id."""
    _load()
    return [_REGISTRY[k] for k in sorted(_REGISTRY)]


_LOADED = [False]


def _load():
    """The modules that register commands, imported the first time one is asked for (they import this one)."""
    if _LOADED[0]:
        return
    _LOADED[0] = True
    from . import concept_commands     # noqa: F401  (registers the Concept's and the BIM commands it uses)
    from . import doc_commands         # noqa: F401  (0.674: the documentation's — dimensions, marks, sheets, checks)
    from . import furnish_commands     # noqa: F401  (0.677: AutoFurnishing's — check, furnish, clear)
    from . import concept_furnish_commands     # noqa: F401  (0.683: …and its conceptual mode, on the Concept)
    from . import concept_finish_commands      # noqa: F401  (0.700: AutoFinishing's conceptual mode, on the Concept)
    from . import finish_commands    # noqa: F401  (0.684: AutoFinishing)
    from . import autostructure_commands  # noqa: F401  (0.691: AutoStructure)
    from . import techdoc_commands   # noqa: F401  (0.701: AutoDetails and AutoSpecification)
    from . import visual_commands    # noqa: F401  (0.713: AutoVisualSchedule)
    from . import mep_commands       # noqa: F401  (0.722: AutoMEP)
    from . import mep_water_commands  # noqa: F401  (0.723: …its water and drainage)
    from . import mep_size_commands  # noqa: F401  (0.724: …their sizing and state)
    from . import mep_supply_commands  # noqa: F401  (0.730: …its tanks and pumps)
    from . import mep_sewer_commands  # noqa: F401  (0.731: …the drains' way out)
    from . import mep_electric_commands, mep_center  # noqa: F401  (0.725: …its electricity and lighting)
    from . import mep_telecom_commands  # noqa: F401  (0.733: …its telecommunications)
    from . import mep_hvac_commands  # noqa: F401  (0.734: …its air conditioning)
    from . import mep_solar_commands  # noqa: F401  (0.735: …its solar energy)
    from . import mep_gas_commands  # noqa: F401  (0.736: …its gas)
    from . import mep_rain_commands  # noqa: F401  (0.741: …its rainwater)
    from . import mep_pieces_commands  # noqa: F401  (0.739: …the networks' pieces)
    from . import mep_update_commands  # noqa: F401  (0.728: …what changed, and only that)
    from . import mep_options_commands  # noqa: F401  (0.729: …the networks' alternatives)
    from . import mep_sheets_commands  # noqa: F401  (0.732: …their drawings on sheets)
    from . import mep_budget_commands  # noqa: F401  (0.744: …their measurements and budget)
    from . import mep_zones_commands  # noqa: F401  (0.746: …its technical zones)
    from . import coordination_commands  # noqa: F401  (0.738: AutoCoordination)


# ---------------------------------------------------------------- parameters

def check_params(params, schema, path=""):
    """`params` against a schema, before a command runs: a copy with the defaults filled in. Raises CommandError
    ("invalid_params") naming the first thing wrong — a key the command does not take, a required one missing, a
    value of the wrong kind or out of its range. Never a command that runs and quietly leaves something out."""
    if not isinstance(params, dict):
        raise CommandError("invalid_params", "{}: an object is expected".format(path or "params"))
    props = schema.get("properties") or {}
    if schema.get("additionalProperties") is False:
        unknown = sorted(k for k in params if k not in props)
        if unknown:
            raise CommandError("invalid_params", "unknown parameter{}: {} (it takes: {})".format(
                "s" if len(unknown) > 1 else "", ", ".join(path + k for k in unknown), ", ".join(sorted(props))))
    out = dict(params)
    for key, prop in props.items():
        if out.get(key) is None and "default" in prop:
            out[key] = _copy(prop["default"])
    missing = [k for k in schema.get("required") or () if out.get(k) is None]
    if missing:
        raise CommandError("invalid_params", "missing: {}".format(", ".join(path + k for k in missing)))
    for key, value in out.items():
        prop = props.get(key)
        if prop is None or value is None:
            continue
        out[key] = _check_value(value, prop, path + key)
    return out


def _copy(value):
    return json.loads(json.dumps(value)) if isinstance(value, (list, dict)) else value


def _check_value(value, prop, where):
    wanted = prop.get("type")
    if wanted:
        kinds = wanted if isinstance(wanted, list) else [wanted]
        ok = any(isinstance(value, _TYPES[k]) and not (k in ("integer", "number") and isinstance(value, bool))
                 for k in kinds if k in _TYPES)
        if not ok:
            raise CommandError("invalid_params", "{} must be {}".format(where, " or ".join(kinds)))
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if value != value or value in (float("inf"), float("-inf")):
            raise CommandError("invalid_params", "{} must be a finite number".format(where))
        if "minimum" in prop and value < prop["minimum"]:
            raise CommandError("invalid_params", "{} must be at least {}".format(where, prop["minimum"]))
        if "maximum" in prop and value > prop["maximum"]:
            raise CommandError("invalid_params", "{} must be at most {}".format(where, prop["maximum"]))
        if "exclusiveMinimum" in prop and value <= prop["exclusiveMinimum"]:
            raise CommandError("invalid_params", "{} must be more than {}".format(where, prop["exclusiveMinimum"]))
    if "enum" in prop and value not in prop["enum"]:
        raise CommandError("invalid_params", "{} must be one of: {}".format(
            where, ", ".join(str(v) for v in prop["enum"])))
    if isinstance(value, str) and "maxLength" in prop and len(value) > prop["maxLength"]:
        raise CommandError("invalid_params", "{} is longer than {} characters".format(where, prop["maxLength"]))
    if isinstance(value, (list, tuple)):
        if "minItems" in prop and len(value) < prop["minItems"]:
            raise CommandError("invalid_params", "{} needs at least {} items".format(where, prop["minItems"]))
        if "maxItems" in prop and len(value) > prop["maxItems"]:
            raise CommandError("invalid_params", "{} takes at most {} items".format(where, prop["maxItems"]))
        items = prop.get("items")
        if items:
            value = [_check_value(v, items, "{}[{}]".format(where, i)) for i, v in enumerate(value)]
    if isinstance(value, dict) and prop.get("properties") is not None:
        value = check_params(value, prop, where + ".")
    return value


# ---------------------------------------------------------------- transactions

@contextlib.contextmanager
def transaction(doc, label=None):
    """What is executed on the document inside becomes one undo step (`label`: its name) — and if anything raises,
    it is all undone, as if nothing had been started, and the error goes on."""
    mark = doc.undo_mark()
    try:
        yield mark
    except BaseException:
        doc.rollback_to(mark)
        raise
    doc.join_since(mark, label)


# ---------------------------------------------------------------- running

def run(doc, command_id, params=None, origin="manual", preview=False):
    """The command `command_id` run on the document with `params`. Never raises for a command refused or failed:
    the Result says it (ok False, error, message) and the document is as it was."""
    started = time.perf_counter()
    spec = get(command_id)
    depth = getattr(doc, "_command_depth", 0)
    if origin not in ORIGINS:
        return _log(doc, Result(False, command_id, origin=str(origin), error="invalid_origin",
                                message="origin must be one of: " + ", ".join(ORIGINS)), started, params, depth)
    if spec is None:
        return _log(doc, Result(False, command_id, origin=origin, error="unknown_command",
                                message="unknown command: {}".format(command_id)), started, params, depth)
    result = Result(True, spec.id, spec.version, origin, preview=bool(preview))
    try:
        clean = check_params(params if params is not None else {}, spec.schema())
        why = spec.check(doc, clean) if spec.check else None
        if why:
            raise CommandError("precondition", why)
        if preview:
            result.data = dict(spec.preview(doc, clean) or {}) if spec.preview else {"params": clean}
            return _log(doc, result, started, params, depth)
        context = Context(origin, depth)
        doc._command_depth = depth + 1
        try:
            if spec.read_only:
                made = spec.run(doc, clean, context)
            else:
                before = doc.undo_mark()
                with transaction(doc, _label(spec)):
                    made = spec.run(doc, clean, context)
                result.undo_steps = 1 if doc.undo_mark() > before else 0
        finally:
            doc._command_depth = depth
        made = dict(made or {})
        for key in ("created", "changed", "removed"):
            setattr(result, key, list(made.pop(key, ()) or ()))
        result.data = made
    except CommandError as exc:
        result.ok, result.error, result.message = False, exc.code, str(exc)
    except Exception as exc:                            # noqa: BLE001 (a failed command is a result, not a crash)
        code = getattr(exc, "code", None)
        result.ok, result.error, result.message = False, (code if isinstance(code, str) else "failed"), str(exc)
        if not isinstance(exc, ValueError):             # (a refusal is said; anything else is a defect: logged)
            logging.getLogger("arqbim").exception("command %s", command_id)
    return _log(doc, result, started, params, depth)


def call(doc, command_id, params, context):
    """A command run by another, inside its transaction: its Result when it went well; when it did not, the
    CommandError that undoes the outer one too (a command made of others is all or nothing)."""
    result = run(doc, command_id, params, origin=context.origin)
    if not result.ok:
        raise CommandError(result.error or "failed", result.message)
    return result


def _label(spec):
    from ..i18n import lang
    return spec.name[0 if lang() == "pt" else 1] or spec.name[0] or spec.id


def _log(doc, result, started, params, depth):
    result.ms = (time.perf_counter() - started) * 1000.0
    entry = {"n": 0, "time": time.time(), "command": result.command, "version": result.version,
             "origin": result.origin, "ok": result.ok, "ms": round(result.ms, 2), "depth": depth,
             "created": len(result.created), "changed": len(result.changed), "removed": len(result.removed)}
    if result.error:
        entry["error"] = result.error
    if result.preview:
        entry["preview"] = True
    log = getattr(doc, "command_log", None)
    if log is None:
        log = doc.command_log = []
    entry["n"] = (log[-1]["n"] + 1) if log else 1
    log.append(entry)
    if len(log) > JOURNAL_MOST:
        del log[:len(log) - JOURNAL_MOST]
    path = os.environ.get(JOURNAL_ENV)
    if path:
        try:
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(dict(entry, params=params or {}), ensure_ascii=False, default=str) + "\n")
        except OSError:
            pass
    return result


def journal(doc):
    """The document's runs so far, oldest first: [{n, time, command, version, origin, ok, ms, depth, created,
    changed, removed, error?, preview?}]."""
    return list(getattr(doc, "command_log", None) or ())


def origin_counts(doc, top_only=True):
    """{origin: how many runs that changed or tried to change the document} — the ones another command ran left out
    (top_only), and the previews."""
    out = {}
    for entry in journal(doc):
        if entry.get("preview") or (top_only and entry.get("depth")):
            continue
        out[entry["origin"]] = out.get(entry["origin"], 0) + 1
    return out


def describe(command_id=None):
    """The registered commands as data (for an AI, a macro editor, the tests): [{id, name, category, version,
    schema, read_only}], or the one asked for."""
    found = [get(command_id)] if command_id else all_commands()
    return [{"id": s.id, "name": list(s.name), "category": s.category, "version": s.version, "schema": s.schema(),
             "read_only": s.read_only, "external": s.external} for s in found if s is not None]
