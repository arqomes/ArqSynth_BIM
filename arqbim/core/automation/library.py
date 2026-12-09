"""(0.674) The library of automations kept on this computer (docs/ARQSYNTH_AUTOMATION_ROADMAP.md §1.7): outside any
project, in the suite's folder — `<suite>/automacoes/<slug>.json`, one file each in the format of flow.py — so every
project, and every program of the suite, finds them. The program's own automations (native.py) are listed with them:
they are not files, cannot be changed or deleted, and can be duplicated into the user's.

    <suite>/automacoes/<slug>.json      an automation of the user's
    <suite>/automacoes/estado.json      {"favorites": [keys]}
    <suite>/automacoes/historico.jsonl  what was run, a line each (the last HISTORY_MOST)

A key names one: "native:<key>" or "user:<slug>"."""

import json
import os
import re
import unicodedata

from . import flow as flows
from . import native

FOLDER = "automacoes"
STATE = "estado.json"
HISTORY = "historico.jsonl"
HISTORY_MOST = 500


def folder():
    from arqsynth_templates.paths import suite_dir
    return os.path.join(suite_dir(), FOLDER)


def _ensure():
    os.makedirs(folder(), exist_ok=True)
    return folder()


def slug_of(name):
    text = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:60] or "automacao"


def _path(slug):
    return os.path.join(folder(), slug + ".json")


def _free_slug(name):
    base, slug, k = slug_of(name), slug_of(name), 2
    while os.path.exists(_path(slug)):
        slug, k = "{}_{}".format(base, k), k + 1
    return slug


def key_of(flow):
    return ("native:" if flow.native else "user:") + flow.slug


def _read(slug):
    try:
        with open(_path(slug), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as exc:
        raise flows.FlowError("não foi possível ler a automação: {}".format(exc)) from None
    found = flows.from_dict(data)
    found.slug = slug
    return found


def load(key):
    """The automation of a key ("native:…" / "user:…"). FlowError where there is none, or it cannot be read."""
    kind, _sep, name = str(key).partition(":")
    if kind == "native":
        found = native.get(name)
        if found is None:
            raise flows.FlowError("a automação «{}» não existe".format(name))
        return found
    if kind != "user" or not re.match(r"^[a-z0-9_]+$", name):
        raise flows.FlowError("a automação «{}» não existe".format(key))
    return _read(name)


def listing(lang="pt"):
    """Every automation — the program's own first, then the user's by name: [Flow]. A user's file that cannot be
    read is left out (unreadable() lists them)."""
    out = native.all_flows(lang)
    mine = []
    try:
        names = sorted(os.listdir(folder()))
    except OSError:
        names = []
    for file in names:
        if not file.endswith(".json") or file == STATE:
            continue
        try:
            mine.append(_read(file[:-5]))
        except flows.FlowError:
            continue
    return out + sorted(mine, key=lambda f: f.name.lower())


def unreadable():
    """The files of the folder that are not automations this program can read: [(file name, why)]."""
    out = []
    try:
        names = sorted(os.listdir(folder()))
    except OSError:
        return out
    for file in names:
        if file.endswith(".json") and file != STATE:
            try:
                _read(file[:-5])
            except flows.FlowError as exc:
                out.append((file, str(exc)))
    return out


def save(flow, slug=None):
    """An automation kept (a new one: its file named after it; `slug`: that one written over). Its uid, dates and
    revision are stamped. Returns its slug. FlowError when it has no name."""
    if not flow.name.strip():
        raise flows.FlowError("dê um nome à automação")
    _ensure()
    slug = slug or _free_slug(flow.name)
    if os.path.exists(_path(slug)):
        try:
            old = _read(slug)
            flow.uid, flow.created = old.uid, old.created or flow.created
            flow.revision = max(flow.revision, old.revision)
        except flows.FlowError:
            pass
    flows.stamp(flow)
    flow.native, flow.slug = False, slug
    temp = _path(slug) + ".tmp"
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(flow.to_dict(), f, ensure_ascii=False, indent=1)
    os.replace(temp, _path(slug))                       # (never half a file in the library)
    return slug


def delete(key):
    """A user's automation gone from the library (and from the favourites). The program's own cannot be."""
    kind, _sep, slug = str(key).partition(":")
    if kind != "user":
        raise flows.FlowError("as automações do programa não se apagam")
    try:
        os.remove(_path(slug))
    except OSError:
        pass
    set_favorite(key, False)


def duplicate(key, name=None):
    """A copy of an automation (the program's own or the user's) in the user's library, to change. Returns the
    copy's key."""
    source = load(key)
    copy = flows.from_dict(source.to_dict())
    copy.name = name or "{} (cópia)".format(source.name)
    copy.uid, copy.created, copy.modified, copy.revision = "", 0.0, 0.0, 1
    return "user:" + save(copy)


def rename(key, name):
    kind, _sep, slug = str(key).partition(":")
    if kind != "user":
        raise flows.FlowError("as automações do programa não mudam de nome: duplique-a")
    found = _read(slug)
    found.name = str(name).strip()
    save(found, slug)
    return key


def export_to(key, path):
    """An automation written to a file to share (the program's own too)."""
    found = load(key)
    if not found.uid:
        found.uid = flows.new_uid()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(found.to_dict(), f, ensure_ascii=False, indent=1)


def import_from(path):
    """An automation's file brought into the library, as a new one. Returns its key. FlowError when the file is
    not an automation. It is not checked against this program's commands here: listed, it says what it lacks."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as exc:
        raise flows.FlowError("não foi possível ler o ficheiro: {}".format(exc)) from None
    found = flows.from_dict(data)
    if not found.name.strip():
        found.name = os.path.splitext(os.path.basename(path))[0]
    found.created, found.modified = 0.0, 0.0
    return "user:" + save(found)


# ---------------------------------------------------------------- favourites

def _state():
    try:
        with open(os.path.join(folder(), STATE), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_state(state):
    _ensure()
    with open(os.path.join(folder(), STATE), "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)


def favorites():
    """The keys of the favourite automations, in the order they were made so."""
    found = _state().get("favorites")
    return [str(k) for k in found] if isinstance(found, list) else []


def set_favorite(key, on=True):
    state = _state()
    keys = [k for k in favorites() if k != key]
    if on:
        keys.append(key)
    if keys == favorites():
        return
    state["favorites"] = keys
    _write_state(state)


# ---------------------------------------------------------------- history

def record(entry):
    """A run written in the history (model/automation.Run.to_dict(); `key` and `project` added by who ran it). The
    oldest lines are dropped past HISTORY_MOST. A disk that cannot be written is not an error of the run."""
    try:
        _ensure()
        path = os.path.join(folder(), HISTORY)
        lines = []
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                lines = [line for line in f.read().splitlines() if line.strip()]
        lines.append(json.dumps(entry, ensure_ascii=False, default=str))
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines[-HISTORY_MOST:]) + "\n")
    except OSError:
        return False
    return True


def history(most=50, key=None):
    """The runs, the newest first: [dict]. key: only that automation's."""
    path = os.path.join(folder(), HISTORY)
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return out
    for line in reversed(lines):
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if not isinstance(entry, dict) or (key is not None and entry.get("key") != key):
            continue
        out.append(entry)
        if len(out) >= most:
            break
    return out


def clear_history():
    try:
        os.remove(os.path.join(folder(), HISTORY))
    except OSError:
        pass
