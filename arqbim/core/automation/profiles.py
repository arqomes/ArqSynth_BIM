"""(0.674) The documentation profiles (docs/ARQSYNTH_AUTOMATION_ROADMAP.md §2.3): what a set of drawings is like for
a phase of the project, a typology, an office or a client — read by the automations ({"$profile": "sheet.paper"}).

A profile has two things, never mixed:

- `settings`: preferences. A tree of values (which rows of dimensions, on what the dimensions are taken, the paper of
  the sheets…). The program's own profiles hold only these — and their values are the program's proposal, to be
  confirmed by the office, not a rule of anyone's.
- `rules`: what somebody requires. Each says what it is — `kind`: "regulation" (a law or a regulation),
  "recommendation" (good practice), "office" (the office's standard), "user" (one's own preference) — and, for a
  regulation, where it comes from: `source`, `jurisdiction`, `version`, `in_force` (the date) and `validated`
  (somebody checked it against the text). Only a validated regulation is `binding()`: nothing else is ever shown as
  a legal requirement.

The user's profiles are files in the suite's folder (`<suite>/perfis/<slug>.json`); the program's own are listed
with them and cannot be changed (they are duplicated). A key names one: "native:<key>" / "user:<slug>"."""

import copy
import json
import os
import re
import time
import unicodedata
import uuid
from dataclasses import dataclass, field

FORMAT = "arqsynth-doc-profile"
VERSION = 1
FOLDER = "perfis"
KINDS = ("phase", "typology", "organisation")
PHASES = ("estudo_previo", "anteprojeto", "licenciamento", "execucao", "especialidades", "telas_finais",
          "apresentacao")
RULE_KINDS = ("regulation", "recommendation", "office", "user")
_KEYS = {"format", "version", "uid", "name", "kind", "phase", "description", "settings", "rules", "revision",
         "created", "modified"}


class ProfileError(ValueError):
    """A profile that cannot be read or kept: the words are for people."""


@dataclass
class Rule:
    id: str
    text: str
    kind: str = "user"
    source: str = ""                # the law, the regulation, the office's manual it is written in
    jurisdiction: str = ""          # the country, the municipality it holds in
    version: str = ""
    in_force: str = ""              # since when (a date, as written in the source)
    validated: bool = False         # somebody checked it against the source's text
    setting: str = ""               # the setting it is about ("dimensions.rows"; "": none)

    def binding(self):
        """A legal requirement: a regulation with its source and jurisdiction, checked against the text. Anything
        else is a preference or a recommendation, and is shown as such."""
        return self.kind == "regulation" and self.validated and bool(self.source and self.jurisdiction)

    def to_dict(self):
        return {"id": self.id, "text": self.text, "kind": self.kind, "source": self.source,
                "jurisdiction": self.jurisdiction, "version": self.version, "in_force": self.in_force,
                "validated": self.validated, "setting": self.setting}


@dataclass
class Profile:
    name: str = ""
    kind: str = "phase"
    phase: str = ""
    description: str = ""
    settings: dict = field(default_factory=dict)
    rules: list = field(default_factory=list)
    uid: str = ""
    revision: int = 1
    created: float = 0.0
    modified: float = 0.0
    native: bool = False
    slug: str = ""
    unread: dict = field(default_factory=dict)

    @property
    def key(self):
        return ("native:" if self.native else "user:") + self.slug

    def get(self, path, default=None):
        here = self.settings
        for part in str(path).split("."):
            if not isinstance(here, dict) or part not in here:
                return default
            here = here[part]
        return here

    def to_dict(self):
        out = dict(self.unread)
        out.update({"format": FORMAT, "version": VERSION, "uid": self.uid, "name": self.name, "kind": self.kind,
                    "phase": self.phase, "description": self.description,
                    "settings": copy.deepcopy(self.settings), "rules": [r.to_dict() for r in self.rules],
                    "revision": self.revision, "created": self.created, "modified": self.modified})
        return out


def from_dict(data):
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ProfileError("não é um perfil de documentação do ArqSynth")
    try:
        version = int(data.get("version") or 0)
    except (TypeError, ValueError):
        raise ProfileError("não é um perfil de documentação do ArqSynth") from None
    if version > VERSION:
        raise ProfileError("perfil feito por uma versão mais nova do ArqSynth")
    rules = []
    for item in data.get("rules") if isinstance(data.get("rules"), list) else ():
        if not isinstance(item, dict):
            continue
        kind = str(item.get("kind") or "user")
        rules.append(Rule(id=str(item.get("id") or ""), text=str(item.get("text") or ""),
                          kind=kind if kind in RULE_KINDS else "user", source=str(item.get("source") or ""),
                          jurisdiction=str(item.get("jurisdiction") or ""), version=str(item.get("version") or ""),
                          in_force=str(item.get("in_force") or ""), validated=item.get("validated") is True,
                          setting=str(item.get("setting") or "")))
    settings = data.get("settings")
    kind = str(data.get("kind") or "phase")
    found = Profile(name=str(data.get("name") or ""), kind=kind if kind in KINDS else "organisation",
                    phase=str(data.get("phase") or ""), description=str(data.get("description") or ""),
                    settings=copy.deepcopy(settings) if isinstance(settings, dict) else {}, rules=rules,
                    uid=str(data.get("uid") or ""), revision=max(1, _int(data.get("revision"))),
                    created=_float(data.get("created")), modified=_float(data.get("modified")))
    found.unread = {k: copy.deepcopy(v) for k, v in data.items() if k not in _KEYS}
    return found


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


def problems(profile):
    """What is wrong with a profile, in words ([] nothing): a regulation with no source or no jurisdiction (it would
    be a requirement nobody can check), a rule of a kind that does not exist, two rules with the same id."""
    out = []
    if not profile.name.strip():
        out.append("o perfil não tem nome")
    seen = set()
    for rule in profile.rules:
        if rule.id in seen:
            out.append("duas regras com o identificador «{}»".format(rule.id))
        seen.add(rule.id)
        if rule.kind not in RULE_KINDS:
            out.append("«{}»: tipo de regra desconhecido".format(rule.id))
        if rule.kind == "regulation" and not (rule.source and rule.jurisdiction):
            out.append("«{}»: uma regra regulamentar precisa da fonte e da jurisdição".format(rule.id))
    return out


# ---------------------------------------------------------------- the program's own

# The settings the automations read today (0.674). Their values are the program's proposal for each phase, to be
# confirmed with the owner (docs/VALORES-A-CONFIRMAR.md §16) — preferences, not rules:
#   dimensions.rows        the rows of outside dimensions, from the building out (model/auto_dims.ROWS)
#   dimensions.openings    how doors and windows are taken: "jambs" | "centres" | "none"
#   dimensions.preference  what is taken on the walls: "faces" | "core_faces" | "axis" | "core_axis"
#   dimensions.interior    whether the rooms are dimensioned inside
#   sheet.paper            the sheets' paper (model/sheets.PAPERS)
#   sheet.template         their title block ("full" | "compact" | "strip")
#   sheet.elevations / sheet.sections   whether a sheet of elevations / of sections is made
_ALL_ROWS = ["openings", "walls", "corners", "overall"]
_NATIVE = (
    ("estudo_previo", ("Estudo prévio", "Preliminary study"),
     ("Poucas cotas (só as gerais), folhas pequenas.", "Few dimensions (the overall ones), small sheets."),
     {"dimensions": {"rows": ["overall"], "openings": "none", "preference": "faces", "interior": False},
      "sheet": {"paper": "A3", "template": "compact", "elevations": True, "sections": False}}),
    ("anteprojeto", ("Anteprojeto", "Outline design"),
     ("Cotas gerais e dos cantos por fora, largura e profundidade dos compartimentos.",
      "Overall and corner dimensions outside, the rooms' width and depth."),
     {"dimensions": {"rows": ["corners", "overall"], "openings": "none", "preference": "faces", "interior": True},
      "sheet": {"paper": "A3", "template": "full", "elevations": True, "sections": True}}),
    ("licenciamento", ("Licenciamento", "Planning application"),
     ("As quatro filas de cotas por fora (vãos, paredes, cantos, total), compartimentos cotados por dentro.",
      "The four rows of outside dimensions (openings, walls, corners, overall), rooms dimensioned inside."),
     {"dimensions": {"rows": list(_ALL_ROWS), "openings": "jambs", "preference": "faces", "interior": True},
      "sheet": {"paper": "A2", "template": "full", "elevations": True, "sections": True}}),
    ("execucao", ("Projeto de execução", "Construction design"),
     ("Como o licenciamento, com as cotas tiradas às faces do núcleo das paredes (o tosco).",
      "As the planning application, the dimensions taken on the faces of the walls' core (the structure)."),
     {"dimensions": {"rows": list(_ALL_ROWS), "openings": "jambs", "preference": "core_faces", "interior": True},
      "sheet": {"paper": "A1", "template": "full", "elevations": True, "sections": True}}),
    ("especialidades", ("Projeto de especialidades", "Engineering design"),
     ("Cotas aos eixos das paredes, sem os vãos.", "Dimensions on the walls' axes, without the openings."),
     {"dimensions": {"rows": ["walls", "corners", "overall"], "openings": "none", "preference": "axis",
                     "interior": False},
      "sheet": {"paper": "A1", "template": "full", "elevations": False, "sections": True}}),
    ("telas_finais", ("Telas finais", "As-built drawings"),
     ("Como o licenciamento.", "As the planning application."),
     {"dimensions": {"rows": list(_ALL_ROWS), "openings": "jambs", "preference": "faces", "interior": True},
      "sheet": {"paper": "A2", "template": "full", "elevations": True, "sections": True}}),
    ("apresentacao", ("Apresentação comercial", "Sales presentation"),
     ("Só as cotas gerais, folhas com o carimbo em faixa.", "Only the overall dimensions, sheets with a strip title."),
     {"dimensions": {"rows": ["overall"], "openings": "none", "preference": "faces", "interior": False},
      "sheet": {"paper": "A3", "template": "strip", "elevations": True, "sections": False}}),
)
DEFAULT = "licenciamento"


def natives(lang="pt"):
    """The program's own profiles, one for each phase: [Profile]."""
    k = 0 if lang == "pt" else 1
    return [Profile(name=name[k], kind="phase", phase=key, description=about[k], settings=copy.deepcopy(settings),
                    uid="native-" + key, native=True, slug=key) for key, name, about, settings in _NATIVE]


def default(lang="pt"):
    return next(p for p in natives(lang) if p.slug == DEFAULT)


# ---------------------------------------------------------------- the user's

def folder():
    from arqsynth_templates.paths import suite_dir
    return os.path.join(suite_dir(), FOLDER)


def slug_of(name):
    text = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:60] or "perfil"


def _path(slug):
    return os.path.join(folder(), slug + ".json")


def _read(slug):
    try:
        with open(_path(slug), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as exc:
        raise ProfileError("não foi possível ler o perfil: {}".format(exc)) from None
    found = from_dict(data)
    found.slug = slug
    return found


def listing(lang="pt"):
    """Every profile: the program's own (by phase), then the user's by name."""
    mine = []
    try:
        names = sorted(os.listdir(folder()))
    except OSError:
        names = []
    for file in names:
        if file.endswith(".json"):
            try:
                mine.append(_read(file[:-5]))
            except ProfileError:
                continue
    return natives(lang) + sorted(mine, key=lambda p: p.name.lower())


def find(key, lang="pt"):
    """The profile of a key ("native:…" / "user:…"), or None."""
    kind, _sep, slug = str(key or "").partition(":")
    if kind == "native":
        return next((p for p in natives(lang) if p.slug == slug), None)
    if kind == "user" and re.match(r"^[a-z0-9_]+$", slug):
        try:
            return _read(slug)
        except ProfileError:
            return None
    return None


def save(profile, slug=None):
    """A profile kept in the user's library (`slug`: that one written over). Returns its slug. ProfileError when
    something is wrong with it (problems())."""
    wrong = problems(profile)
    if wrong:
        raise ProfileError("; ".join(wrong))
    os.makedirs(folder(), exist_ok=True)
    if slug is None:
        base, slug, k = slug_of(profile.name), slug_of(profile.name), 2
        while os.path.exists(_path(slug)):
            slug, k = "{}_{}".format(base, k), k + 1
    now = time.time()
    if not profile.uid or profile.uid.startswith("native-"):
        profile.uid = uuid.uuid4().hex
    if profile.created:
        profile.revision += 1
    else:
        profile.created = now
    profile.modified = now
    profile.native, profile.slug = False, slug
    temp = _path(slug) + ".tmp"
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(profile.to_dict(), f, ensure_ascii=False, indent=1)
    os.replace(temp, _path(slug))
    return slug


def duplicate(key, name=None):
    """A copy of a profile in the user's library, to change. Returns the copy's key."""
    source = find(key)
    if source is None:
        raise ProfileError("o perfil «{}» não existe".format(key))
    copy_ = from_dict(source.to_dict())
    copy_.name = name or "{} (cópia)".format(source.name)
    copy_.uid, copy_.created, copy_.modified, copy_.revision = "", 0.0, 0.0, 1
    return "user:" + save(copy_)


def delete(key):
    kind, _sep, slug = str(key).partition(":")
    if kind != "user":
        raise ProfileError("os perfis do programa não se apagam")
    try:
        os.remove(_path(slug))
    except OSError:
        pass


def export_to(key, path):
    source = find(key)
    if source is None:
        raise ProfileError("o perfil «{}» não existe".format(key))
    if not source.uid or source.native:
        source.uid = uuid.uuid4().hex
    with open(path, "w", encoding="utf-8") as f:
        json.dump(source.to_dict(), f, ensure_ascii=False, indent=1)


def import_from(path):
    """A profile's file brought into the library, as a new one. Returns its key."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as exc:
        raise ProfileError("não foi possível ler o ficheiro: {}".format(exc)) from None
    found = from_dict(data)
    if not found.name.strip():
        found.name = os.path.splitext(os.path.basename(path))[0]
    found.created, found.modified, found.revision = 0.0, 0.0, 1
    return "user:" + save(found)
