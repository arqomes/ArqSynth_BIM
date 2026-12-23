"""(0.674) An automation as data, and its validation (docs/ARQSYNTH_AUTOMATION_ROADMAP.md §4.2).

A flow is a list of steps. A step runs one registered command (by its id) with parameters; `needs` names the steps
that must have run before it — a plain sequence leaves it out (each step after the one before), a graph of nodes
fills it in. The same format serves both editors.

    {"format": "arqsynth-automation", "version": 1, "uid": "…", "name": "Cotar as plantas",
     "category": "dimension", "inputs": {"offset": {"type": "number", "default": 0.8, "title": "Afastamento"}},
     "steps": [{"id": "cotar", "command": "doc.dimensions.exterior",
                "params": {"view": {"$context": "view"}, "offset": {"$input": "offset"}}}]}

A parameter's value is written out, or taken from somewhere when the flow runs — an object with one of these keys:

    {"$input": "name"}                  the automation's own input (asked of whoever runs it; its default otherwise)
    {"$step": "id", "key": "created"}   what an earlier step gave back ("created" / "changed" / "removed", or a key of
                                        its data)
    {"$profile": "sheet.format"}        a value of the documentation profile in use (`default` when it has none)
    {"$context": "view"}                where it is run: "view", "storey", "storeys", "selection"

validate() says everything that is wrong before anything runs: a command that does not exist, a parameter the command
does not take, a step that needs one that is not there, a circle of steps, a reference to nothing. There is no step
kind that carries code: what is not a registered command cannot be asked for."""

import copy
import re
import time
import uuid
from dataclasses import dataclass, field

FORMAT = "arqsynth-automation"
VERSION = 1
MAX_STEPS = 200                 # steps in one flow (more is refused: not a limit of time, of sense)
ON_ERROR = ("stop", "skip")     # a step that fails: everything undone and stopped | that step left out, the rest goes on
# the groups of the «Automação» tab an automation is filed under (roadmap §3)
CATEGORIES = ("concept", "model", "structure", "mep", "furnishing", "finishing", "dimension", "annotation", "views", "schedules", "sheets", "coordination",
              "check",                                             # (0.737: «coordination» — AutoCoordination)
              "details", "specification", "visual",                # (0.701: «Documentação Técnica»; 0.713:
              "publish", "flows")                                  # AutoVisualSchedule)
CONTEXT_KEYS = ("view", "storey", "storeys", "selection")
REFS = ("$input", "$step", "$profile", "$context")
RESULT_LISTS = ("created", "changed", "removed")
OPS = ("eq", "ne", "gt", "ge", "lt", "le", "empty", "not_empty")
INPUT_TYPES = ("string", "integer", "number", "boolean", "array")
_INPUT_KINDS = {"string": (str,), "integer": (int,), "number": (int, float), "boolean": (bool,),
                "array": (list, tuple)}
_ID = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
_STEP_KEYS = {"id", "command", "version", "params", "needs", "when", "on_error", "label", "at"}
_FLOW_KEYS = {"format", "version", "uid", "name", "description", "category", "author", "revision", "created",
              "modified", "profile", "inputs", "steps", "program"}


class FlowError(ValueError):
    """A flow that cannot be read, kept or run: the words are for people."""


@dataclass
class Step:
    id: str
    command: str
    params: dict = field(default_factory=dict)
    needs: list = None              # ids of the steps before it; None: the step listed before (a sequence)
    when: dict = None               # a condition (see passes()); None: always
    on_error: str = "stop"
    version: int = 0                # the command's version it was written for (0: any)
    label: str = ""
    at: list = None                 # [x, y] on the node editor's board (kept, not used to run)

    def to_dict(self):
        out = {"id": self.id, "command": self.command}
        if self.version:
            out["version"] = self.version
        if self.params:
            out["params"] = copy.deepcopy(self.params)
        if self.needs is not None:
            out["needs"] = list(self.needs)
        if self.when:
            out["when"] = copy.deepcopy(self.when)
        if self.on_error != "stop":
            out["on_error"] = self.on_error
        if self.label:
            out["label"] = self.label
        if self.at:
            out["at"] = list(self.at)
        return out


@dataclass
class Flow:
    name: str = ""
    steps: list = field(default_factory=list)
    uid: str = ""
    description: str = ""
    category: str = "flows"
    author: str = ""
    revision: int = 1               # the automation's own version, one more at every change kept
    created: float = 0.0            # seconds since 1970 (0: not kept yet)
    modified: float = 0.0
    profile: str = ""               # the documentation profile it was made for ("": whichever is in use)
    inputs: dict = field(default_factory=dict)      # name -> {"type", "default", "title", "enum"?, "minimum"?…}
    native: bool = False            # the program's own (not a file: cannot be changed, can be duplicated)
    slug: str = ""                  # its file's name in the library ("" not kept; a native one: its key)
    unread: dict = field(default_factory=dict)      # keys of a newer program's file, kept as they came

    def step(self, step_id):
        for s in self.steps:
            if s.id == step_id:
                return s
        return None

    def commands(self):
        """The ids of the commands it runs, each once, in order."""
        seen = []
        for s in self.steps:
            if s.command not in seen:
                seen.append(s.command)
        return seen

    def to_dict(self):
        out = dict(self.unread)
        out.update({"format": FORMAT, "version": VERSION, "uid": self.uid, "name": self.name,
                    "description": self.description, "category": self.category, "author": self.author,
                    "revision": self.revision, "created": self.created, "modified": self.modified,
                    "profile": self.profile, "inputs": copy.deepcopy(self.inputs),
                    "steps": [s.to_dict() for s in self.steps]})
        return out


def new_uid():
    return uuid.uuid4().hex


def from_dict(data):
    """A Flow from what a file holds. FlowError when it is not one, or was made by a newer program. What is merely
    wrong in it (a command that does not exist, a circle) is read as it is: validate() says it."""
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise FlowError(_t("not_a_flow"))
    try:
        version = int(data.get("version") or 0)
    except (TypeError, ValueError):
        raise FlowError(_t("not_a_flow")) from None
    if version > VERSION:
        raise FlowError(_t("newer"))
    steps = []
    raw = data.get("steps")
    for k, item in enumerate(raw if isinstance(raw, list) else ()):
        if not isinstance(item, dict):
            raise FlowError(_t("bad_step", n=k + 1))
        needs = item.get("needs")
        steps.append(Step(
            id=str(item.get("id") or ""), command=str(item.get("command") or ""),
            params=copy.deepcopy(item["params"]) if isinstance(item.get("params"), dict) else {},
            needs=[str(n) for n in needs] if isinstance(needs, list) else None,
            when=copy.deepcopy(item["when"]) if isinstance(item.get("when"), dict) else None,
            on_error=str(item.get("on_error") or "stop"), version=_int(item.get("version")),
            label=str(item.get("label") or ""),
            at=list(item["at"])[:2] if isinstance(item.get("at"), (list, tuple)) else None))
        steps[-1].extra = sorted(k2 for k2 in item if k2 not in _STEP_KEYS)
    inputs = data.get("inputs")
    flow = Flow(name=str(data.get("name") or ""), steps=steps, uid=str(data.get("uid") or ""),
                description=str(data.get("description") or ""), category=str(data.get("category") or "flows"),
                author=str(data.get("author") or ""), revision=max(1, _int(data.get("revision")) or 1),
                created=_float(data.get("created")), modified=_float(data.get("modified")),
                profile=str(data.get("profile") or ""),
                inputs=copy.deepcopy(inputs) if isinstance(inputs, dict) else {})
    flow.unread = {k: copy.deepcopy(v) for k, v in data.items() if k not in _FLOW_KEYS}
    return flow


def _int(value):
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _float(value):
    try:
        return float(value or 0.0)
    except (TypeError, ValueError):
        return 0.0


def sequence(name, steps, **more):
    """A flow whose steps run one after the other. steps: [(id, command, params)] or [(id, command, params,
    {"when": …, "on_error": …, "label": …})]."""
    made = []
    for item in steps:
        extra = dict(item[3]) if len(item) > 3 else {}
        made.append(Step(id=item[0], command=item[1], params=copy.deepcopy(item[2] or {}), **extra))
    return Flow(name=name, steps=made, **more)


def stamp(flow, now=None):
    """Before it is kept: its uid and dates filled in, its revision one more when it was kept before."""
    now = time.time() if now is None else now
    if not flow.uid:
        flow.uid = new_uid()
    if flow.created:
        flow.revision += 1
    else:
        flow.created = now
    flow.modified = now
    return flow


# ---------------------------------------------------------------- what is wrong with it

@dataclass(frozen=True)
class Problem:
    code: str
    step: str = ""                  # the step's id ("": the flow itself)
    args: tuple = ()                # ((name, value)…) for the words
    severity: str = "error"         # "error": it does not run | "warning": it runs, said

    def text(self, lang="pt"):
        words = _t(self.code, lang, **dict(self.args))
        return "{}: {}".format(self.step, words) if self.step else words


def _p(code, step="", severity="error", **args):
    return Problem(code, step, tuple(sorted(args.items())), severity)


def needs_of(flow):
    """{step id: [the ids it needs]} with the sequence's rule filled in (None: the step listed before it)."""
    out, before = {}, None
    for s in flow.steps:
        out[s.id] = list(s.needs) if s.needs is not None else ([before] if before is not None else [])
        before = s.id
    return out


def order(flow):
    """The steps in an order that respects what each needs — as listed wherever that allows (the same flow always
    runs the same way). FlowError when they go round in a circle or need a step that is not there."""
    needs = needs_of(flow)
    for sid, ns in needs.items():
        for n in ns:
            if n not in needs:
                raise FlowError(_p("unknown_need", sid, need=n).text())
    done, out, left = set(), [], list(flow.steps)
    while left:
        ready = next((s for s in left if all(n in done for n in needs[s.id])), None)
        if ready is None:
            raise FlowError(_p("cycle", args_steps=", ".join(s.id for s in left)).text())
        out.append(ready)
        done.add(ready.id)
        left.remove(ready)
    return out


def _before(flow):
    """{step id: the ids of every step that will have run before it} (what it may read results of)."""
    needs = needs_of(flow)
    memo = {}

    def walk(sid, trail=()):
        if sid in memo:
            return memo[sid]
        if sid in trail or sid not in needs:
            return set()
        found = set()
        for n in needs[sid]:
            if n in needs:
                found.add(n)
                found |= walk(n, trail + (sid,))
        memo[sid] = found
        return found

    return {sid: walk(sid) for sid in needs}


def is_ref(value):
    """A parameter's value that is taken from somewhere when the flow runs."""
    return isinstance(value, dict) and any(k in value for k in REFS)


def refs_in(value):
    """Every reference inside a parameter's value (lists and objects walked)."""
    if is_ref(value):
        return [value]
    if isinstance(value, dict):
        return [r for v in value.values() for r in refs_in(v)]
    if isinstance(value, (list, tuple)):
        return [r for v in value for r in refs_in(v)]
    return []


def validate(flow, specs, check_params=None):
    """Everything wrong with the flow, before anything runs: [Problem] ([] it can run).

    specs: {command id: {"version": int, "schema": the JSON schema of its parameters}} — the registry of the
    program that will run it. check_params(params, schema): raises ValueError naming what is wrong (the program's
    own check; None: only the names are checked)."""
    out = []
    if not flow.name.strip():
        out.append(_p("no_name"))
    if flow.category not in CATEGORIES:
        out.append(_p("bad_category", category=flow.category))
    if not flow.steps:
        out.append(_p("no_steps"))
    if len(flow.steps) > MAX_STEPS:
        out.append(_p("too_many", most=MAX_STEPS))
    out += _check_inputs(flow)
    ids = [s.id for s in flow.steps]
    for sid in sorted({i for i in ids if ids.count(i) > 1}):
        out.append(_p("duplicate_id", sid))
    known = set(ids)
    try:
        order(flow)
        before = _before(flow)
    except FlowError:
        before = {sid: set() for sid in ids}
        needs = needs_of(flow)
        missing = False
        for sid, ns in needs.items():
            for n in ns:
                if n not in known:
                    out.append(_p("unknown_need", sid, need=n))
                    missing = True
        if not missing and len(known) == len(ids):         # (two steps with one id already said: not a circle)
            out.append(_p("cycle", args_steps=", ".join(ids)))
    for s in flow.steps:
        if not _ID.match(s.id):
            out.append(_p("bad_id", s.id or "?"))
        for key in getattr(s, "extra", ()):
            out.append(_p("unknown_key", s.id, key=key))
        if s.on_error not in ON_ERROR:
            out.append(_p("bad_on_error", s.id, value=s.on_error))
        spec = specs.get(s.command)
        if spec is None:
            out.append(_p("unknown_command", s.id, command=s.command or "?"))
            continue
        if s.version and s.version > int(spec.get("version") or 1):
            out.append(_p("newer_command", s.id, command=s.command, version=s.version))
        elif s.version and s.version < int(spec.get("version") or 1):
            out.append(_p("older_command", s.id, "warning", command=s.command, version=s.version))
        out += _check_params(flow, s, spec.get("schema") or {}, before.get(s.id, set()), check_params)
        if s.when is not None:
            out += _check_when(flow, s, before.get(s.id, set()))
    return out


def _check_inputs(flow):
    out = []
    for name, prop in flow.inputs.items():
        if not _ID.match(str(name)) or not isinstance(prop, dict):
            out.append(_p("bad_input", name=str(name)))
            continue
        if prop.get("type") not in INPUT_TYPES:
            out.append(_p("bad_input_type", name=name, type=str(prop.get("type"))))
    return out


def _check_ref(flow, step, ref, before):
    """A reference's own mistakes (what it points at must exist)."""
    kinds = [k for k in REFS if k in ref]
    if len(kinds) != 1:
        return [_p("bad_ref", step.id)]
    kind = kinds[0]
    target = ref[kind]
    extra = set(ref) - {kind, "key", "default"}
    if extra or not isinstance(target, str):
        return [_p("bad_ref", step.id)]
    if kind == "$input" and target not in flow.inputs:
        return [_p("unknown_input", step.id, name=target)]
    if kind == "$context" and target not in CONTEXT_KEYS:
        return [_p("unknown_context", step.id, name=target)]
    if kind == "$step":
        if target not in before:
            return [_p("ref_not_before", step.id, need=target)]
        if not isinstance(ref.get("key", "created"), str):
            return [_p("bad_ref", step.id)]
    if kind == "$profile" and not target.strip():
        return [_p("bad_ref", step.id)]
    return []


def _check_params(flow, step, schema, before, check_params):
    out = []
    props = schema.get("properties") or {}
    for key in step.params:
        if key not in props and schema.get("additionalProperties") is False:
            out.append(_p("unknown_param", step.id, param=key, command=step.command))
    for ref in refs_in(step.params):
        out += _check_ref(flow, step, ref, before)
    if out:
        return out
    # what is written out is checked now as the command will check it; what comes from somewhere else, when it runs
    literal = {k: v for k, v in step.params.items() if not refs_in(v)}
    partial = dict(schema, required=[k for k in schema.get("required") or () if k in literal])
    if check_params is not None:
        try:
            check_params(literal, partial)
        except ValueError as exc:
            out.append(_p("bad_params", step.id, why=str(exc)))
    for key in schema.get("required") or ():
        if key not in step.params:
            out.append(_p("missing_param", step.id, param=key, command=step.command))
    return out


def _check_when(flow, step, before):
    when = step.when
    if not isinstance(when, dict) or when.get("op") not in OPS:
        return [_p("bad_when", step.id)]
    if set(when) - {"op", "value", "step", "key", "input", "profile"}:
        return [_p("bad_when", step.id)]
    if sum(1 for k in ("step", "input", "profile") if k in when) != 1:
        return [_p("bad_when", step.id)]
    if "profile" in when and not (isinstance(when["profile"], str) and when["profile"].strip()):
        return [_p("bad_when", step.id)]
    if "step" in when and when["step"] not in before:
        return [_p("ref_not_before", step.id, need=str(when["step"]))]
    if "input" in when and when["input"] not in flow.inputs:
        return [_p("unknown_input", step.id, name=str(when["input"]))]
    if when["op"] not in ("empty", "not_empty") and "value" not in when:
        return [_p("bad_when", step.id)]
    return []


# ---------------------------------------------------------------- when it runs

def input_values(flow, given=None):
    """The automation's inputs for one run: what was given, the defaults for the rest. FlowError for one that is
    not an input of it, or one with no default left out."""
    given = dict(given or {})
    unknown = sorted(k for k in given if k not in flow.inputs)
    if unknown:
        raise FlowError(_t("unknown_input", name=", ".join(unknown)))
    out = {}
    for name, prop in flow.inputs.items():
        if given.get(name) is not None:
            value = given[name]
            kinds = _INPUT_KINDS.get(prop.get("type"))
            wrong = kinds is not None and (not isinstance(value, kinds)
                                           or (isinstance(value, bool) and bool not in kinds))
            if wrong or ("enum" in prop and value not in prop["enum"]):
                raise FlowError(_t("bad_input_value", name=name))
            out[name] = value
        elif "default" in prop:
            out[name] = copy.deepcopy(prop["default"])
        else:
            raise FlowError(_t("missing_input", name=name))
    return out


def lookup(tree, path, default=None):
    """tree["a"]["b"] for the path "a.b"; `default` where there is none."""
    here = tree
    for part in str(path).split("."):
        if not isinstance(here, dict) or part not in here:
            return default
        here = here[part]
    return here


def result_value(result, key):
    """What a step that ran gave back under `key`: its lists of ids, or a key of its data (None: nothing)."""
    if result is None:
        return None
    if key in RESULT_LISTS:
        return list(result.get(key) or ())
    return lookup(result.get("data") or {}, key)


def resolve(value, inputs, results, profile=None, context=None):
    """A parameter's value with every reference replaced by what it points at now. results: {step id: {"created",
    "changed", "removed", "data"}} of the steps that ran (one left out or failed: not there — None)."""
    if is_ref(value):
        if "$input" in value:
            return copy.deepcopy(inputs.get(value["$input"]))
        if "$context" in value:
            found = (context or {}).get(value["$context"])
            return copy.deepcopy(found) if found is not None else value.get("default")
        if "$profile" in value:
            return copy.deepcopy(lookup(profile or {}, value["$profile"], value.get("default")))
        found = result_value(results.get(value["$step"]), value.get("key", "created"))
        return found if found is not None else value.get("default")
    if isinstance(value, dict):
        return {k: resolve(v, inputs, results, profile, context) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [resolve(v, inputs, results, profile, context) for v in value]
    return value


def passes(when, inputs, results, profile=None):
    """A step's condition: {"step": id, "key": "created", "op": "not_empty"}, {"input": name, "op": "ge",
    "value": 3} or {"profile": "dimensions.interior", "op": "eq", "value": true}. None: always."""
    if not when:
        return True
    if "input" in when:
        left = inputs.get(when["input"])
    elif "profile" in when:
        left = lookup(profile or {}, when["profile"])
    else:
        left = result_value(results.get(when["step"]), when.get("key", "created"))
    op, right = when["op"], when.get("value")
    if op == "empty":
        return left is None or left == "" or (hasattr(left, "__len__") and len(left) == 0)
    if op == "not_empty":
        return not passes(dict(when, op="empty"), inputs, results, profile)
    if op == "eq":
        return left == right
    if op == "ne":
        return left != right
    try:
        return {"gt": left > right, "ge": left >= right, "lt": left < right, "le": left <= right}[op]
    except TypeError:               # (a number against a text, something against nothing: not true)
        return False


# ---------------------------------------------------------------- the words

_WORDS = {
    "not_a_flow": ("não é uma automação do ArqSynth", "not an ArqSynth automation"),
    "newer": ("automação feita por uma versão mais nova do ArqSynth",
              "automation made by a newer version of ArqSynth"),
    "bad_step": ("o passo {n} não se consegue ler", "step {n} cannot be read"),
    "no_name": ("a automação não tem nome", "the automation has no name"),
    "bad_category": ("grupo desconhecido: {category}", "unknown group: {category}"),
    "no_steps": ("a automação não tem passos", "the automation has no steps"),
    "too_many": ("mais de {most} passos", "more than {most} steps"),
    "duplicate_id": ("dois passos com o mesmo identificador", "two steps with the same id"),
    "bad_id": ("identificador de passo inválido (letras minúsculas, algarismos e «_», a começar por letra)",
               "invalid step id (lower-case letters, digits and «_», starting with a letter)"),
    "unknown_key": ("campo que o programa não conhece: {key}", "a field the program does not know: {key}"),
    "bad_on_error": ("«{value}» não é uma forma de tratar um erro (stop ou skip)",
                     "«{value}» is not a way to handle an error (stop or skip)"),
    "unknown_command": ("o comando «{command}» não existe neste programa",
                        "the command «{command}» does not exist in this program"),
    "newer_command": ("pede a versão {version} do comando «{command}», mais nova do que a deste programa",
                      "asks for version {version} of the command «{command}», newer than this program's"),
    "older_command": ("foi escrito para a versão {version} do comando «{command}», que entretanto mudou",
                      "was written for version {version} of the command «{command}», which has changed since"),
    "unknown_need": ("precisa do passo «{need}», que não existe", "needs the step «{need}», which is not there"),
    "cycle": ("os passos dependem uns dos outros em círculo ({args_steps})",
              "the steps depend on each other in a circle ({args_steps})"),
    "bad_input": ("parâmetro da automação mal definido: {name}", "automation input badly defined: {name}"),
    "bad_input_type": ("o parâmetro «{name}» tem um tipo desconhecido ({type})",
                       "the input «{name}» has an unknown type ({type})"),
    "bad_ref": ("uma referência mal escrita", "a reference badly written"),
    "unknown_input": ("a automação não tem o parâmetro «{name}»", "the automation has no input «{name}»"),
    "missing_input": ("falta o parâmetro «{name}»", "the input «{name}» is missing"),
    "bad_input_value": ("o valor dado ao parâmetro «{name}» não serve", "the value given to «{name}» does not fit"),
    "unknown_context": ("«{name}» não é um lugar de execução (vista, piso, pisos, seleção)",
                        "«{name}» is not a place to run on (view, storey, storeys, selection)"),
    "ref_not_before": ("usa o resultado do passo «{need}», que não corre antes dele",
                       "uses the result of the step «{need}», which does not run before it"),
    "unknown_param": ("o comando «{command}» não tem o parâmetro «{param}»",
                      "the command «{command}» takes no parameter «{param}»"),
    "missing_param": ("falta o parâmetro «{param}» do comando «{command}»",
                      "the parameter «{param}» of the command «{command}» is missing"),
    "bad_params": ("parâmetros recusados pelo comando: {why}", "parameters refused by the command: {why}"),
    "bad_when": ("condição mal escrita", "condition badly written"),
    "cancelled": ("cancelada; nada foi alterado", "cancelled; nothing was changed"),
    "timeout": ("passou o tempo limite ({seconds} s); nada foi alterado",
                "the time limit ({seconds} s) was passed; nothing was changed"),
    "external": ("não corre num ensaio: escreve ficheiros ou imprime",
                 "not run in a trial: it writes files or prints"),
}


def _t(code, lang="pt", **args):
    pt, en = _WORDS.get(code, (code, code))
    try:
        return (pt if lang == "pt" else en).format(**args)
    except (KeyError, IndexError):
        return pt if lang == "pt" else en
