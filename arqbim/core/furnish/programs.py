"""(0.677) What each kind of room is furnished with (docs/ARQSYNTH_AUTOFURNISHING.md §6). A programme is a list of
needs; each need is met by a **unit** — one piece, or pieces that go together as one rigid thing (a bed with its
bedside tables, a desk with its chair) — offered in alternatives, the preferred first. «Of the programme» means the
programme asks for it: it is not a rule of law.

A unit's frame is its pieces' own: x across, y from its front (−) to its back (+), its origin the middle of what
its pieces cover."""

import math
from dataclasses import dataclass

from shapely.geometry import Polygon

from . import objects as objs
from .envelopes import PHYSICAL

ROLES = ("programme", "recommended", "optional")
GAP = 0.02                      # m: between a bed and its bedside table
TUCK = 0.15                     # m: a chair this far under its desk
DOUBLE_FROM = 10.5              # m²: a bedroom this large is furnished as a double one when its name does not say
PREFS = ("not_door_wall", "away_door", "near_door", "centred", "corner", "not_window_wall", "near_window",
         "long_wall")


@dataclass(frozen=True)
class Part:
    obj: str                    # objects.SmartObject.key
    slot: str                   # its place in the unit ("cama", "mesa_esq"): what it is in the arrangement
    x: float = 0.0              # the middle of its footprint, in the unit's frame
    y: float = 0.0
    angle: float = 0.0          # degrees, in the unit's frame (0: facing as the unit)
    width: float = None         # one of the widths its family allows (None: its own)
    mode: int = 0               # which of its ways of being used


@dataclass(frozen=True)
class Unit:
    key: str                    # "cama_casal+2"
    parts: tuple
    wall: str = "back"          # "back": its back against a wall | "free"
    prefs: tuple = ()           # ((PREFS name, weight), …): where it is better
    names: tuple = ("", "")

    def boxes(self, library):
        """Its pieces' footprints in its own frame: [(Part, object, (x0, y0, x1, y1) of the piece's frame, w, d, h)]."""
        out = []
        for part in self.parts:
            obj = library.get(part.obj)
            w, d, h = obj.sized(part.width)
            out.append((part, obj, w, d, h))
        return out

    def extent(self, library):
        """(x0, y0, x1, y1) of what its pieces cover, in its frame."""
        xs, ys = [], []
        for part, _obj, w, d, _h in self.boxes(library):
            for x, y in _corners(part.x, part.y, part.angle, (-w / 2, -d / 2, w / 2, d / 2)):
                xs.append(x)
                ys.append(y)
        return (min(xs), min(ys), max(xs), max(ys))

    def shapes(self, library, x, y, angle):
        """The unit at (x, y) — its origin — turned `angle` degrees, as plan polygons:
        (bodies [(Part, object, polygon, height)], envelopes [(Part, Envelope, polygon)])."""
        bodies, around = [], []
        for part, obj, w, d, h in self.boxes(library):
            def placed(rect, part=part):
                return Polygon([_turn(px, py, x, y, angle)
                                for px, py in _corners(part.x, part.y, part.angle, rect)])
            bodies.append((part, obj, placed((-w / 2, -d / 2, w / 2, d / 2)), h))
            for e in obj.envelopes(part.mode):
                around.append((part, e, placed(e.rect(w, d))))
        return bodies, around

    def places(self, library, x, y, angle):
        """Where each piece goes: [(Part, object, (x, y) the middle of its footprint, its angle in degrees, (w, d,
        h))] — what the document needs to make them."""
        out = []
        for part, obj, w, d, h in self.boxes(library):
            px, py = _turn(part.x, part.y, x, y, angle)
            out.append((part, obj, (px, py), (angle + part.angle) % 360.0, (w, d, h)))
        return out


def _corners(cx, cy, angle, rect):
    x0, y0, x1, y1 = rect
    return [_turn(u, v, cx, cy, angle) for u, v in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]


def _turn(u, v, cx, cy, angle):
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    return (cx + u * c - v * s, cy + u * s + v * c)


def _centred(key, parts, library, **more):
    """A unit of these parts, moved so its origin is the middle of what they cover."""
    unit = Unit(key, tuple(parts), **more)
    x0, y0, x1, y1 = unit.extent(library)
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    moved = tuple(Part(p.obj, p.slot, p.x - cx, p.y - cy, p.angle, p.width, p.mode) for p in parts)
    return Unit(key, moved, **more)


# ---------------------------------------------------------------- the units

def bed(library, key, tables="both", use=None, prefs=()):
    """A bed with its bedside tables at its head ("both", "left", "right", "none"), their backs in line with its
    own. A single bed is used from one side (`use`: "left" / "right" — the side of its table when it has one)."""
    obj = library.get(key)
    w, d, _h = obj.size
    table = library.get("mesa_cabeceira")
    tw, td, _th = table.size
    mode = 0
    if len(obj.modes) > 1:
        side = use or (tables if tables in ("left", "right") else "left")
        mode = 0 if side == "left" else 1
    parts = [Part(key, "cama", mode=mode)]
    at = w / 2 + GAP + tw / 2
    if tables in ("both", "left"):
        parts.append(Part("mesa_cabeceira", "mesa_esq", -at, d / 2 - td / 2))
    if tables in ("both", "right"):
        parts.append(Part("mesa_cabeceira", "mesa_dir", at, d / 2 - td / 2))
    count = {"both": 2, "left": 1, "right": 1, "none": 0}[tables]
    tag = "{}+{}".format(key, count)                    # ("cama_casal+2", "cama_solteiro+1e", "cama_solteiro+0D")
    if tables in ("left", "right"):
        tag += "e" if tables == "left" else "d"
    elif len(obj.modes) > 1:
        tag += "E" if mode == 0 else "D"
    names = tuple("{}{}".format(n, ("", " + mesa de cabeceira", " + 2 mesas de cabeceira")[count] if k == 0 else
                                ("", " + bedside table", " + 2 bedside tables")[count])
                  for k, n in enumerate(obj.names))
    return _centred(tag, parts, library, prefs=tuple(prefs), names=names)


def wardrobe(library, width, prefs=()):
    obj = library.get("roupeiro")
    names = tuple("{} de {:.2f} m".format(obj.names[0], width).replace(".", ",") if k == 0 else
                  "{} {:.2f} m".format(obj.names[1], width) for k in range(2))
    return _centred("roupeiro_{:.0f}".format(width * 100), [Part("roupeiro", "roupeiro", width=width)], library,
                    prefs=tuple(prefs), names=names)


def desk(library, prefs=()):
    """A desk with its chair, tucked TUCK under it, facing it."""
    obj, chair = library.get("secretaria"), library.get("cadeira")
    d, cd = obj.size[1], chair.size[1]
    parts = [Part("secretaria", "secretaria"),
             Part("cadeira", "cadeira", 0.0, -d / 2 - cd / 2 + TUCK, 180.0)]
    return _centred("secretaria+cadeira", parts, library, prefs=tuple(prefs),
                    names=("Secretária com cadeira", "Desk with its chair"))


def single(library, key, prefs=(), wall=None):
    obj = library.get(key)
    return _centred(key, [Part(key, key)], library, prefs=tuple(prefs), names=obj.names,
                    wall=wall or obj.wall)


# ---------------------------------------------------------------- the programmes

@dataclass(frozen=True)
class Need:
    slot: str                   # "cama", "roupeiro", "secretaria": its name in the programme
    role: str                   # ROLES
    category: str               # the objects' category that meets it when one is already in the room
    units: tuple                # the alternatives, the preferred first
    names: tuple = ("", "")


@dataclass(frozen=True)
class Programme:
    key: str
    names: tuple
    use: str                    # the room's use it furnishes (model/program_rules.USES)
    needs: tuple
    match: tuple = ()           # words: a room of this use with one of them in its name is furnished with this one


_BED = (("not_door_wall", 1.0), ("not_window_wall", 0.8), ("away_door", 0.5))
_WARDROBE = (("corner", 1.0), ("not_window_wall", 0.6), ("near_door", 0.4))
_DESK = (("near_window", 1.0), ("corner", 0.3))
_SHELF = (("corner", 0.8), ("not_window_wall", 0.6))


def own(library=None):
    """The program's own programmes: {key: Programme}."""
    lib = library or objs.own()
    double = tuple(bed(lib, "cama_casal", t, prefs=_BED + (("centred", 0.6),))
                   for t in ("both", "left", "right", "none"))
    alone = tuple(bed(lib, "cama_solteiro", t, prefs=_BED + (("corner", 0.6),)) for t in ("left", "right")) + \
        tuple(bed(lib, "cama_solteiro", "none", use=u, prefs=_BED + (("corner", 0.6),)) for u in ("left", "right"))
    wide = tuple(wardrobe(lib, w, _WARDROBE) for w in (2.00, 1.80, 1.50, 1.20, 1.00))
    narrow = tuple(wardrobe(lib, w, _WARDROBE) for w in (1.50, 1.20, 1.00, 0.80))
    work = (desk(lib, _DESK),)
    shelf = (single(lib, "estante", _SHELF),)
    n_bed, n_wardrobe = ("Cama", "Bed"), ("Roupeiro", "Wardrobe")
    n_desk, n_shelf = ("Secretária", "Desk"), ("Estante", "Bookcase")
    found = (
        Programme("quarto_casal", ("Quarto de casal", "Double bedroom"), "quarto", (
            Need("cama", "programme", "bed", double, n_bed),
            Need("roupeiro", "programme", "wardrobe", wide, n_wardrobe),
            Need("secretaria", "optional", "desk", work, n_desk))),
        Programme("quarto_individual", ("Quarto individual", "Single bedroom"), "quarto", (
            Need("cama", "programme", "bed", alone, n_bed),
            Need("roupeiro", "programme", "wardrobe", narrow, n_wardrobe),
            Need("secretaria", "recommended", "desk", work, n_desk))),
        Programme("escritorio", ("Escritório", "Home office"), "escritorio", (
            Need("secretaria", "programme", "desk", work, n_desk),
            Need("estante", "recommended", "shelf", shelf, n_shelf))),
    )
    return {p.key: p for p in found}


_DOUBLE_WORDS = ("casal", "suite", "suíte", "principal", "master", "double")
_SINGLE_WORDS = ("individual", "solteiro", "single", "criança", "crianca", "filho", "filha", "hóspede", "hospede")


def for_room(use, name="", area=0.0, bedroom="auto", programmes=None):
    """The programme a room of this use is furnished with: (Programme or None, why — a code for the words). A
    bedroom: as its name says (casal, suite; individual, solteiro), else by its area (DOUBLE_FROM), unless
    `bedroom` says ("casal" / "individual")."""
    found = programmes or own()
    words = " {} ".format((name or "").lower())
    for programme in found.values():                    # (a programme made for rooms called so: the user's own)
        if programme.use == use and any(w and w.lower() in words for w in programme.match):
            return programme, "name"
    if use == "quarto":
        if bedroom in ("casal", "individual"):
            return found.get("quarto_" + bedroom), "asked"
        if any(w in words for w in _DOUBLE_WORDS):
            return found.get("quarto_casal"), "name"
        if any(w in words for w in _SINGLE_WORDS):
            return found.get("quarto_individual"), "name"
        return found.get("quarto_casal" if area >= DOUBLE_FROM - 1e-9 else "quarto_individual"), "area"
    chosen = None                                       # (the last one of the use: the user's over the program's)
    for programme in found.values():
        if programme.use == use and not programme.match and not programme.key.startswith("quarto_"):
            chosen = programme
    return (chosen, "use") if chosen is not None else (None, "none")


# ---------------------------------------------------------------- the user's own programmes

FORMAT = "arqsynth-furnish-programmes"


def _prefs(raw):
    out = []
    for item in raw or ():
        name, weight = (item[0], item[1]) if isinstance(item, (list, tuple)) and len(item) == 2 else (item, 1.0)
        if name not in PREFS:
            raise ValueError("unknown preference: {!r} (one of: {})".format(name, ", ".join(PREFS)))
        out.append((name, float(weight)))
    return tuple(out)


def _unit_of(raw, library):
    """A unit from its description: {"kind": "bed", "object", "tables", "use"} | {"kind": "wardrobe", "width"} |
    {"kind": "desk"} | {"kind": "single", "object", "wall"} — each with "prefs": [[preference, weight]…]."""
    kind, prefs = raw.get("kind", "single"), _prefs(raw.get("prefs"))
    if kind == "wardrobe":
        library.get("roupeiro").sized(float(raw["width"]))          # (ValueError: not a width of its family)
        return wardrobe(library, float(raw["width"]), prefs)
    if kind == "desk":
        return desk(library, prefs)
    key = raw.get("object")
    if library.get(key) is None:
        raise ValueError("unknown object: {!r}".format(key))
    if kind == "bed":
        tables = raw.get("tables", "both")
        if tables not in ("both", "left", "right", "none"):
            raise ValueError("tables must be both, left, right or none")
        return bed(library, key, tables, raw.get("use"), prefs)
    if kind == "single":
        return single(library, key, prefs, raw.get("wall"))
    raise ValueError("unknown kind of unit: {!r}".format(kind))


def from_dict(data, library=None, base=None):
    """Programmes described in data ({"programmes": [{key, names, use, match, needs: [{slot, role, category, names,
    units: […]}]}]}) over `base` (the program's own): ({key: Programme}, [what is wrong, in words]). One with the
    key of another takes its place; a wrong one is said and left out — the others stand."""
    lib = library or objs.own()
    found = dict(base if base is not None else own(lib))
    wrong = []
    for k, raw in enumerate((data or {}).get("programmes") or ()):
        key = raw.get("key") if isinstance(raw, dict) else None
        try:
            if not key or not raw.get("use"):
                raise ValueError("a programme needs its key and the use of the rooms it furnishes")
            needs = []
            for need in raw.get("needs") or ():
                role = need.get("role", "programme")
                if role not in ROLES:
                    raise ValueError("role must be one of: " + ", ".join(ROLES))
                units = tuple(_unit_of(u, lib) for u in need.get("units") or ())
                if not need.get("slot") or not units:
                    raise ValueError("a need has its slot and at least one unit")
                names = tuple(need.get("names") or (need["slot"], need["slot"]))
                category = need.get("category") or lib.get(units[0].parts[0].obj).category
                needs.append(Need(str(need["slot"]), role, str(category), units, (names + names)[:2]))
            if not needs:
                raise ValueError("a programme has at least one need")
            names = tuple(raw.get("names") or (key, key))
            found[str(key)] = Programme(str(key), (names + names)[:2], str(raw["use"]), tuple(needs),
                                        tuple(str(w) for w in raw.get("match") or ()))
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            wrong.append("programme {}: {}".format(key or k + 1, exc))
    return found, wrong


def read(path, library=None, base=None):
    """The programmes of a file over the program's own: ({key: Programme}, [what is wrong]). No file: the own."""
    import json
    import os
    lib = library or objs.own()
    start = dict(base if base is not None else own(lib))
    if not path or not os.path.isfile(path):
        return start, []
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as exc:
        return start, ["{}: {}".format(os.path.basename(path), exc)]
    return from_dict(data, lib, start)


def bodies_of(unit, library, x, y, angle):
    """A unit's bodies only, as (polygon, height, light, Part): what stands on the floor."""
    return [(poly, h, obj.light, part) for part, obj, poly, h in unit.shapes(library, x, y, angle)[0]]


__all__ = ["Part", "Unit", "Need", "Programme", "own", "for_room", "bed", "wardrobe", "desk", "single", "PHYSICAL"]
