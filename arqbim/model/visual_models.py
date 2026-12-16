"""(0.720) The office's own ficha models (pedido AutoVisualSchedule §15: «modelos reutilizáveis»), kept in the ArqSynth
suite's folder beside the company's title block (arqsynth_templates.paths.suite_dir()/modelos_fichas/<key>.json), so
every project — and the suite's other programs — can use them. A map keeps a copy of the model it was made with, so a
project opened on another computer keeps its fichas as they were."""

import json
import os
import re
import unicodedata

from ..core.visual import models as vm

FOLDER = "modelos_fichas"


def _folder():
    from arqsynth_templates.paths import suite_dir
    return os.path.join(suite_dir(), FOLDER)


def key_of(name):
    """A model's key from its name: «Ficha da obra X» → «ficha_da_obra_x»."""
    plain = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "_", plain).strip("_") or "modelo"


def own():
    """{key: model} of the office's models (those that do not read are left out)."""
    out = {}
    folder = _folder()
    if not os.path.isdir(folder):
        return out
    for name in sorted(os.listdir(folder)):
        if not name.lower().endswith(".json"):
            continue
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                model = vm.load(f.read())
        except (OSError, ValueError, TypeError, KeyError):
            continue
        out[os.path.splitext(name)[0]] = model
    return out


def save(model, key=None):
    """A model kept for every project (checked first). Returns its key."""
    model = vm.check(model)
    key = key or key_of(model.get("name") if isinstance(model.get("name"), str) else (model.get("name") or [""])[0])
    if key in vm.BUILTIN:
        key += "_proprio"
    folder = _folder()
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, key + ".json"), "w", encoding="utf-8") as f:
        f.write(vm.dump(model))
    return key


def remove(key):
    try:
        os.remove(os.path.join(_folder(), key + ".json"))
        return True
    except OSError:
        return False


def choices(lang="pt"):
    """[(key, name)]: the given models, then the office's."""
    out = vm.names(lang)
    for key, model in own().items():
        name = model.get("name")
        out.append((key, name if isinstance(name, str) else (name or [key])[0 if lang == "pt" else -1]))
    return out


def get(key, kept=None):
    """The model `key` names: the office's, a given one, else the copy the map kept (`kept`); None for «»."""
    if not key:
        return None
    mine = isinstance(kept, dict) and kept.get("key") == key
    if mine and kept.get("edited"):                     # (0.721: changed on the map's own sheet — the map's own)
        return dict(vm.check(kept), key=key, edited=True)
    found = vm.get(key, own())
    if found is None and mine:
        found = kept
    if found is None:
        return None
    return dict(vm.check(found), key=key)
