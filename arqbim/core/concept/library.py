"""(0.661) The Concept's library: building typologies and their room templates — what a room of that kind usually
is (its use, its zone, an area to start from, its least width, what it usually sits next to), to drag into the
canvas. Every number here is a RECOMMENDED starting value, good practice for a first sketch: none is a legal
requirement, and the program never says it is one (a regulation's limits come only from a documented rule pack — the
Verifier's). The architect changes any of them, and adds typologies and templates of their own (user()).

The first version has single-family housing complete; the library takes any other typology as data."""

import json
import os
from dataclasses import dataclass, field

# zone kinds: key -> (Portuguese, English, colour)
ZONE_KINDS = {
    "social": ("Zona social", "Living zone", "#f2c66d"),
    "privada": ("Zona privada", "Private zone", "#8fb8de"),
    "servico": ("Zona de serviço", "Service zone", "#b9d6a3"),
    "circulacao": ("Circulação", "Circulation", "#d9d2c5"),
    "exterior": ("Zona exterior", "Outdoor zone", "#a8d5ba"),
    "tecnica": ("Zona técnica", "Plant zone", "#c9c9d6"),
    "administrativa": ("Zona administrativa", "Office zone", "#e3b5a4"),
}

# what a number of the library is (said beside it in the window): never «legal»
RECOMMENDED, PREFERRED, ARCHITECT, REGULATION = "recommended", "preferred", "architect", "regulation"


@dataclass(frozen=True)
class Template:
    key: str
    name_pt: str
    name_en: str
    use: str                        # model/program_rules.USES key
    zone: str                       # ZONE_KINDS key
    area: float = 0.0               # m² to start from (recommended)
    min_width: float = 0.0          # m (recommended)
    ratio: float = 0.0              # longer / shorter side preferred
    exterior: bool = False
    daylight: bool = False
    facade: bool = False
    privacy: int = 0
    count: int = 1                  # how many the typology's programme starts with (0: offered, not in it)
    code: str = ""
    # (other template's key, relation kind, required) usual for it — offered, never made without being asked
    relations: tuple = ()
    category: str = ""
    source: str = RECOMMENDED

    def name(self, lang="pt"):
        return self.name_pt if lang == "pt" else (self.name_en or self.name_pt)


@dataclass(frozen=True)
class Typology:
    key: str
    name_pt: str
    name_en: str
    building: str                   # model/program_rules.BUILDING_TYPES key
    templates: tuple = ()
    categories: tuple = ()          # (key, Portuguese, English), in the panel's order
    user: bool = False

    def name(self, lang="pt"):
        return self.name_pt if lang == "pt" else (self.name_en or self.name_pt)

    def template(self, key):
        return next((t for t in self.templates if t.key == key), None)


_HOUSE_CATEGORIES = (("social", "Social", "Living"), ("privada", "Privada", "Private"),
                     ("servico", "Serviço", "Service"), ("circulacao", "Circulação", "Circulation"),
                     ("exterior", "Exterior", "Outdoor"))

# single-family housing: the rooms of the request's list, each with a starting area that is a common first-sketch
# value (recommended, not a regulation's)
HOUSE = Typology("habitacao_unifamiliar", "Habitação unifamiliar", "Single-family house", "habitacao", (
    Template("sala_estar", "Sala de estar", "Living room", "estar", "social", 25.0, 3.6, 1.4, daylight=True,
             facade=True, code="SE", category="social",
             relations=(("sala_jantar", "access", False), ("circulacao", "access", False))),
    Template("sala_jantar", "Sala de jantar", "Dining room", "refeicoes", "social", 15.0, 3.0, 1.3, daylight=True,
             facade=True, code="SJ", category="social",
             relations=(("cozinha", "access", False), ("sala_estar", "access", False))),
    Template("cozinha", "Cozinha", "Kitchen", "cozinha", "servico", 14.0, 2.7, 1.4, daylight=True, facade=True,
             code="CZ", category="servico",
             relations=(("sala_jantar", "access", False), ("lavandaria", "adjacent", False),
                        ("despensa", "adjacent", False))),
    Template("quarto_individual", "Quarto individual", "Single bedroom", "quarto", "privada", 10.0, 2.6, 1.3,
             daylight=True, facade=True, privacy=3, count=0, code="QI", category="privada",
             relations=(("circulacao", "access", False),)),
    Template("quarto_duplo", "Quarto duplo", "Double bedroom", "quarto", "privada", 12.0, 2.8, 1.3, daylight=True,
             facade=True, privacy=3, count=2, code="Q", category="privada",
             relations=(("circulacao", "access", False), ("is_comum", "near", False))),
    Template("suite", "Suite", "Master bedroom", "quarto", "privada", 18.0, 3.2, 1.3, daylight=True, facade=True,
             privacy=3, code="ST", category="privada",
             relations=(("is_suite", "access", True), ("circulacao", "access", False), ("closet", "access", False))),
    Template("closet", "Closet", "Walk-in wardrobe", "arrumos", "privada", 5.0, 1.6, 1.6, privacy=3, count=0,
             code="CL", category="privada", relations=(("suite", "access", True),)),
    Template("is_suite", "I.S. da suite", "En-suite bathroom", "sanitario", "privada", 5.0, 1.6, 1.6, privacy=3,
             code="IS1", category="privada", relations=(("suite", "access", True),)),
    Template("is_comum", "Instalação sanitária", "Bathroom", "sanitario", "privada", 5.0, 1.6, 1.6, privacy=2,
             code="IS", category="privada", relations=(("circulacao", "access", False),)),
    Template("escritorio", "Escritório", "Study", "escritorio", "social", 9.0, 2.4, 1.3, daylight=True, facade=True,
             privacy=1, count=0, code="ES", category="social", relations=(("circulacao", "access", False),)),
    Template("lavandaria", "Lavandaria", "Laundry", "lavandaria", "servico", 6.0, 1.8, 1.6, code="LV",
             category="servico", relations=(("cozinha", "adjacent", False),)),
    Template("despensa", "Despensa", "Pantry", "arrumos", "servico", 3.0, 1.2, 1.8, count=0, code="DP",
             category="servico", relations=(("cozinha", "access", False),)),
    Template("arrumos", "Arrumos", "Storage", "arrumos", "servico", 4.0, 1.4, 1.8, count=0, code="AR",
             category="servico"),
    Template("garagem", "Garagem", "Garage", "garagem", "servico", 24.0, 3.0, 1.8, code="GR", category="servico",
             relations=(("circulacao", "access", False),)),
    Template("circulacao", "Circulação", "Circulation", "circulacao", "circulacao", 10.0, 1.1, 0.0, code="CI",
             category="circulacao"),
    Template("entrada", "Entrada", "Entrance hall", "entrada", "circulacao", 5.0, 1.5, 1.4, count=0, code="EN",
             category="circulacao", relations=(("circulacao", "access", False), ("sala_estar", "access", False))),
    Template("varanda", "Varanda", "Balcony", "exterior", "exterior", 6.0, 1.2, 0.0, exterior=True, count=0,
             code="VR", category="exterior"),
    Template("terraco", "Terraço", "Terrace", "exterior", "exterior", 12.0, 2.0, 0.0, exterior=True, count=0,
             code="TR", category="exterior"),
    Template("patio", "Pátio exterior", "Patio", "exterior", "exterior", 15.0, 2.5, 0.0, exterior=True, code="PT",
             category="exterior", relations=(("cozinha", "access", False),)),
    Template("jardim", "Jardim", "Garden", "exterior", "exterior", 40.0, 3.0, 0.0, exterior=True, count=0,
             code="JD", category="exterior"),
), _HOUSE_CATEGORIES)

# a typology with nothing in it: every room is the architect's own
CUSTOM = Typology("personalizada", "Tipologia personalizada", "Custom typology", "habitacao", (), ())

_BUILT_IN = (HOUSE, CUSTOM)
# the typologies of the request not in this version's library yet (docs/CONCEPCAO-ROTEIRO.md, stage E): said in
# the window as «a seguir», never offered as if they were ready
LATER = ("habitacao_coletiva", "educacao", "saude", "comercio", "industria_logistica", "hotelaria", "religioso",
         "administrativo")

FORMAT, VERSION = "arqsynth-concept-library", 1


def typologies(user_path=None):
    """Every typology: the program's, then the user's own (read from `user_path`, a JSON file, when given)."""
    return list(_BUILT_IN) + (user(user_path) if user_path else [])


def typology(key, user_path=None):
    return next((t for t in typologies(user_path) if t.key == key), None)


def template(typology_key, key, user_path=None):
    found = typology(typology_key, user_path)
    return found.template(key) if found else None


def programme(typ):
    """The rooms a typology's programme starts with: [(Template, how many)], in the library's order."""
    return [(t, t.count) for t in typ.templates if t.count > 0]


def colour_of(zone_kind):
    return ZONE_KINDS.get(zone_kind, ("", "", "#d0d0d0"))[2]


def _template_from(data):
    relations = tuple((str(r[0]), str(r[1]), bool(r[2]) if len(r) > 2 else False)
                      for r in data.get("relations") or () if isinstance(r, (list, tuple)) and len(r) >= 2)
    return Template(str(data["key"]), str(data.get("name_pt") or data.get("name") or data["key"]),
                    str(data.get("name_en") or ""), str(data.get("use") or "outro"), str(data.get("zone") or ""),
                    max(0.0, float(data.get("area") or 0.0)), max(0.0, float(data.get("min_width") or 0.0)),
                    max(0.0, float(data.get("ratio") or 0.0)), bool(data.get("exterior")),
                    bool(data.get("daylight")), bool(data.get("facade")), int(data.get("privacy") or 0),
                    max(0, int(data.get("count", 1))), str(data.get("code") or ""), relations,
                    str(data.get("category") or ""), ARCHITECT)


def user(path):
    """The user's own typologies, kept in a JSON file ({"format", "version", "typologies": [...]}); [] when there
    is none or it cannot be read."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        return []
    out, taken = [], {t.key for t in _BUILT_IN}
    for item in data.get("typologies") or ():
        try:
            key = str(item["key"])
            if key in taken:
                continue
            templates = tuple(_template_from(t) for t in item.get("templates") or ())
            categories = tuple((str(c[0]), str(c[1]), str(c[2] if len(c) > 2 else c[1]))
                               for c in item.get("categories") or ())
            out.append(Typology(key, str(item.get("name_pt") or item.get("name") or key),
                                str(item.get("name_en") or ""), str(item.get("building") or "habitacao"), templates,
                                categories, True))
            taken.add(key)
        except (KeyError, TypeError, ValueError):
            continue
    return out


def save_user(path, typs):
    """The user's typologies written to their file."""
    data = {"format": FORMAT, "version": VERSION, "typologies": [
        {"key": t.key, "name_pt": t.name_pt, "name_en": t.name_en, "building": t.building,
         "categories": [list(c) for c in t.categories],
         "templates": [{"key": m.key, "name_pt": m.name_pt, "name_en": m.name_en, "use": m.use, "zone": m.zone,
                        "area": m.area, "min_width": m.min_width, "ratio": m.ratio, "exterior": m.exterior,
                        "daylight": m.daylight, "facade": m.facade, "privacy": m.privacy, "count": m.count,
                        "code": m.code, "relations": [list(r) for r in m.relations], "category": m.category}
                       for m in t.templates]} for t in typs]}
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def with_template(typs, typology_key, tmpl, name_pt=""):
    """The user's typologies with a template added to (or replaced in) one of them — the typology made when it is
    not there. Returns the new list."""
    out, done = [], False
    for t in typs:
        if t.key == typology_key:
            kept = tuple(m for m in t.templates if m.key != tmpl.key) + (tmpl,)
            out.append(Typology(t.key, t.name_pt, t.name_en, t.building, kept, t.categories, True))
            done = True
        else:
            out.append(t)
    if not done:
        out.append(Typology(typology_key, name_pt or typology_key, "", "habitacao", (tmpl,), (), True))
    return out
