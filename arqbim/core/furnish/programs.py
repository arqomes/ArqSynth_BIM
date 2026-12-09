"""(0.677) What each kind of room is furnished with (docs/ARQSYNTH_AUTOFURNISHING.md §6). A programme is a list of
needs; each need is met by a **unit** — one piece, or pieces that go together as one rigid thing (a bed with its
bedside tables, a desk with its chair) — offered in alternatives, the preferred first. «Of the programme» means the
programme asks for it: it is not a rule of law.

A unit's frame is its pieces' own: x across, y from its front (−) to its back (+), its origin the middle of what
its pieces cover."""

import dataclasses
import math
from dataclasses import dataclass

from shapely.geometry import Polygon

from . import objects as objs
from .envelopes import PHYSICAL

ROLES = ("programme", "recommended", "optional")
GAP = 0.02                      # m: between a bed and its bedside table
TUCK = 0.15                     # m: a chair this far under its desk
DOUBLE_FROM = 10.5              # m²: a bedroom this large is furnished as a double one when its name does not say
# (0.678) living and dining rooms
SOFA_TABLE = objs.SOFA_FRONT    # m: between a sofa and its coffee table (the legs of who sits)
VIEW_LEAST, VIEW_MOST = 1.80, 4.50      # m: from a sofa's front to the TV it faces
VIEW_BEST = 3.00                # m: …and the distance preferred
VIEW_OFF = 0.60                 # m: how far off the sofa's axis the TV's middle may be
VIEW_TURN = 20.0                # degrees: how far from squarely facing it
VIEW_WIDTH = 1.00               # m: the strip between them kept clear (nothing stands between a sofa and its TV)
ARMCHAIR_GAP = 0.45             # m: between an armchair and the coffee table it is turned to
COMMON_FROM = 18.0              # m²: a living room this large, in a home with no dining room, has the dining table too
DINING_MOST = 30.0              # m²: a dining room larger than this is not a home's (a canteen: no programme yet)
# (0.679) bathrooms
BESIDE = 0.25                   # m: between a WC and the bidet beside it
SERVICE_UNDER = 2.5             # m²: a sanitary room smaller than this has a WC and a washbasin only
# (0.680) kitchens
KITCHEN_TABLE_FROM = 12.0       # m²: a kitchen this large has a table for meals too, when there is room for it
FITS = ("kitchen",)             # the needs whose alternatives are made for each room
RELATIONS = ("facing", "at")
PREFS = ("wet_wall", "out_of_sight", "not_door_wall", "away_door", "near_door", "centred", "corner", "not_window_wall", "near_window",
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
    make: tuple = ()            # (0.680) ((name, value), …) what its maker is told besides (a base unit's fronts)


@dataclass(frozen=True)
class Unit:
    key: str                    # "cama_casal+2"
    parts: tuple
    wall: str = "back"          # "back": its back against a wall | "free"
    prefs: tuple = ()           # ((PREFS name, weight), …): where it is better
    names: tuple = ("", "")
    at: tuple = None            # (0.680) (x, y, angle, side, along): a unit made for one place of one room (a
    #                             kitchen, core/furnish/kitchen.py) — tried there only
    merit: float = None         # …how good it is there (0…1), and why ((name, value, weight), …)
    why: tuple = ()
    facts: tuple = ()           # …and what is said of it ((name, value), …: its length, its work triangle)
    tier: int = 0               # (0.681) …how much of the whole it is (0: all of it): of two, the lower comes first
    tag: str = ""               # (0.681) …and which place of the room it is, whatever its options (wall units or not)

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
            if not obj.housed:                          # (0.680: a sink, a hob: in the unit they are set in)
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


def single(library, key, prefs=(), wall=None, mode=0):
    """One piece. `mode`: which of its ways of use (a shower tray got into from its front, its left, its right)."""
    obj = library.get(key)
    return _centred(key if not mode else "{}~{}".format(key, mode), [Part(key, key, mode=mode)], library,
                    prefs=tuple(prefs), names=obj.names, wall=wall or obj.wall)


def beside_spots(library, anchor="sanita", key="bide", gap=None):
    """(0.679) Where a piece stands beside another, their backs in line (a bidet beside a WC), in the other's
    frame: at its left, at its right."""
    a, b = library.get(anchor), library.get(key)
    x = a.size[0] / 2.0 + (BESIDE if gap is None else gap) + b.size[0] / 2.0
    y = a.size[1] / 2.0 - b.size[1] / 2.0
    return ((-x, y, 0.0), (x, y, 0.0))


def narrowed(programme, category, objects):
    """A programme with the alternatives of its needs of a category kept to those of these objects (a bathroom
    with a shower only): the same programme when that leaves a need with none."""
    needs = []
    for need in programme.needs:
        if need.category == category:
            units = tuple(u for u in need.units if u.parts and u.parts[0].obj in objects)
            need = dataclasses.replace(need, units=units) if units else need
        needs.append(need)
    return dataclasses.replace(programme, needs=tuple(needs))


def sofa(library, key, table=True, prefs=()):
    """(0.678) A sofa, its back to a wall, with its coffee table SOFA_TABLE in front of it."""
    obj = library.get(key)
    parts = [Part(key, "sofa")]
    names = obj.names
    if table:
        low = library.get("mesa_centro")
        parts.append(Part("mesa_centro", "mesa_centro", 0.0, -obj.size[1] / 2 - SOFA_TABLE - low.size[1] / 2))
        names = (obj.names[0] + " + mesa de centro", obj.names[1] + " + coffee table")
    return _centred(key + ("+mesa" if table else ""), parts, library, prefs=tuple(prefs), names=names)


def dining(library, key, ends=True, wall=False, prefs=()):
    """(0.678) A dining table with its chairs tucked TUCK under it: two at each long side and, with `ends`, one at
    each end (1,80 m: 6 seats; 1,20 m without ends: 4). `wall`: a long side against a wall — two chairs at the
    other and one at each end (4 seats)."""
    obj, chair = library.get(key), library.get("cadeira")
    w, d, _h = obj.size
    cd = chair.size[1]
    parts = [Part(key, "mesa", mode=1 if wall else 0)]
    out = d / 2 + cd / 2 - TUCK
    for k, x in enumerate((-w / 4, w / 4)):
        parts.append(Part("cadeira", "cadeira_f{}".format(k + 1), x, -out, 180.0))
        if not wall:
            parts.append(Part("cadeira", "cadeira_t{}".format(k + 1), x, out, 0.0))
    if ends or wall:
        at = w / 2 + cd / 2 - TUCK
        parts.append(Part("cadeira", "cadeira_e", -at, 0.0, 90.0))
        parts.append(Part("cadeira", "cadeira_d", at, 0.0, 270.0))
    seats = len(parts) - 1
    tag = "{}+{}{}".format(key, seats, "p" if wall else "")
    names = ("Mesa de jantar com {} cadeiras{}".format(seats, " (encostada)" if wall else ""),
             "Dining table with {} chairs{}".format(seats, " (against a wall)" if wall else ""))
    return _centred(tag, parts, library, prefs=tuple(prefs), names=names, wall="back" if wall else "free")


def armchair_spots(library):
    """Where an armchair stands by a sofa, in the sofa's frame: at either end of the coffee table, turned to it."""
    seat, low, long_ = library.get("poltrona"), library.get("mesa_centro"), library.get("sofa_3")
    x = low.size[0] / 2 + ARMCHAIR_GAP + seat.size[1] / 2
    y = -(long_.size[1] / 2 + SOFA_TABLE + max(low.size[1], seat.size[0]) / 2)
    return ((-x, y, 90.0), (x, y, 270.0))


# ---------------------------------------------------------------- the programmes

@dataclass(frozen=True)
class Need:
    slot: str                   # "cama", "roupeiro", "secretaria": its name in the programme
    role: str                   # ROLES
    category: str               # the objects' category that meets it when one is already in the room
    units: tuple                # the alternatives, the preferred first
    names: tuple = ("", "")
    relations: tuple = ()       # (Relation, …): where it stands by another piece of the room
    fit: str = ""               # (0.680) "kitchen": its alternatives are made for each room (core/furnish/kitchen.py)


@dataclass(frozen=True)
class Relation:
    """(0.678) How a need stands by another piece: "facing" — in front of it, turned to it, between `least` and
    `most` from its front, its middle no more than `off` from the other's axis, the strip between them kept clear;
    "at" — at one of these spots of the other's own frame ((dx, dy, angle), …: an armchair by a sofa). With no
    piece of that category in the room, the need is placed as any other."""
    kind: str                   # RELATIONS
    category: str               # the other piece's category ("sofa")
    least: float = 0.0
    most: float = 0.0
    off: float = 0.0
    spots: tuple = ()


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
_SOFA = (("long_wall", 0.8), ("not_door_wall", 0.8), ("centred", 0.5), ("away_door", 0.4), ("not_window_wall", 0.3))
_PLANT = (("corner", 1.0), ("near_window", 0.6))
_TABLE_WALL = (("not_door_wall", 1.0), ("centred", 0.5), ("near_window", 0.3))
# (0.679) a bathroom: the bath or the shower at the far end, in a corner; the WC out of the door's sight; the basin
# the first thing reached; all of them on one wall when they fit (one stack of pipes)
_BATHING = (("corner", 1.0), ("away_door", 0.8), ("not_door_wall", 0.4))
_WC = (("out_of_sight", 1.0), ("wet_wall", 0.8), ("away_door", 0.3))
_BASIN = (("wet_wall", 0.8), ("near_door", 0.6), ("not_window_wall", 0.5))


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
    # (0.678) the living room: the sofa with its coffee table, the TV in front of it, an armchair at the table's
    # end; the dining room: the table with its chairs — both in a living room large enough, with no dining room
    seat = Need("sofa", "programme", "sofa",
                (sofa(lib, "sofa_3", True, _SOFA), sofa(lib, "sofa_2", True, _SOFA), sofa(lib, "sofa_3", False, _SOFA),
                 sofa(lib, "sofa_2", False, _SOFA)), ("Sofá", "Sofa"))
    tv = Need("tv", "recommended", "tv", (single(lib, "movel_tv"),), ("Móvel de TV", "TV unit"),
              (Relation("facing", "sofa", VIEW_LEAST, VIEW_MOST, VIEW_OFF),))
    armchair = Need("poltrona", "optional", "armchair", (single(lib, "poltrona"),), ("Poltrona", "Armchair"),
                    (Relation("at", "sofa", spots=armchair_spots(lib)),))
    plant = Need("planta", "optional", "plant", (single(lib, "planta", _PLANT, wall="back"),), ("Planta", "Plant"))
    books = Need("estante", "optional", "shelf", shelf, n_shelf)
    table = Need("mesa", "programme", "dining_table",
                 (dining(lib, "mesa_jantar_6"), dining(lib, "mesa_jantar_4", ends=False),
                  dining(lib, "mesa_jantar_4", wall=True, prefs=_TABLE_WALL)), ("Mesa de jantar", "Dining table"))
    # (0.679) the bathroom: where one washes (a bath; a shower tray when it does not fit), the WC, the washbasin,
    # a bidet beside the WC when there is room; a small sanitary room: the WC and the washbasin (a hand basin when
    # that is what fits)
    bathing = Need("banho", "programme", "bathing",
                   (single(lib, "banheira", _BATHING, mode=0), single(lib, "banheira", _BATHING, mode=1),
                    single(lib, "banheira", _BATHING, mode=2), single(lib, "base_duche", _BATHING, mode=0),
                    single(lib, "base_duche", _BATHING, mode=1), single(lib, "base_duche", _BATHING, mode=2)),
                   ("Banheira ou base de duche", "Bath or shower"))
    wc = Need("sanita", "programme", "wc", (single(lib, "sanita", _WC),), ("Sanita", "WC"))
    basin = Need("lavatorio", "programme", "basin", (single(lib, "lavatorio", _BASIN),), ("Lavatório", "Washbasin"))
    # (in the small one a hand basin where the washbasin does not fit; in a bathroom it is the bath that gives way)
    small = Need("lavatorio", "programme", "basin",
                 (single(lib, "lavatorio", _BASIN), single(lib, "lava_maos", _BASIN)),
                 ("Lavatório ou lava-mãos", "Washbasin or hand basin"))
    bidet = Need("bide", "optional", "bidet", (single(lib, "bide"),), ("Bidé", "Bidet"),
                 (Relation("at", "wc", spots=beside_spots(lib)),))
    # (0.680) the kitchen: its bench — base units with the sink and the hob in the worktop, the oven under the
    # hob, the dishwasher, the fridge, the wall units and the hood — made for the room (kitchen.py); a large one: a
    # table for meals when it fits
    bench = Need("bancada", "programme", "kitchen", (), ("Bancada de cozinha", "Kitchen bench"), fit="kitchen")
    meals = Need("mesa", "optional", "dining_table",
                 (dining(lib, "mesa_jantar_4", ends=False), dining(lib, "mesa_jantar_4", wall=True, prefs=_TABLE_WALL)),
                 ("Mesa de refeições", "Table for meals"))
    found = (
        Programme("cozinha", ("Cozinha", "Kitchen"), "cozinha", (bench,)),
        Programme("cozinha_refeicoes", ("Cozinha com mesa", "Kitchen with a table"), "cozinha", (bench, meals)),
        Programme("is_banho", ("Casa de banho", "Bathroom"), "sanitario", (bathing, wc, basin, bidet)),
        Programme("is_servico", ("Instalação sanitária de serviço", "Cloakroom"), "sanitario", (wc, small)),
        Programme("sala_estar", ("Sala de estar", "Living room"), "estar", (seat, tv, armchair, books, plant)),
        Programme("sala_comum", ("Sala de estar e jantar", "Living and dining room"), "estar",
                  (seat, table, tv, armchair, books, plant)),
        Programme("sala_jantar", ("Sala de jantar", "Dining room"), "refeicoes", (table, plant)),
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
_DINING_WORDS = ("jantar", "refeiç", "refeic", "comum", "dining")
_SERVICE_WORDS = ("lavabo", "serviço", "servico", "social", "visitas", "cloak")
_BATH_WORDS = ("banho", "suite", "suíte", "completa", "bath")
_RULED = ("quarto_casal", "quarto_individual", "sala_estar", "sala_comum", "sala_jantar", "is_banho",
          "is_servico", "cozinha", "cozinha_refeicoes")     # (chosen by the rules here)


def for_room(use, name="", area=0.0, bedroom="auto", programmes=None, dining_elsewhere=False):
    """The programme a room of this use is furnished with: (Programme or None, why — a code for the words). A
    bedroom: as its name says (casal, suite; individual, solteiro), else by its area (DOUBLE_FROM), unless
    `bedroom` says ("casal" / "individual"). (0.678) A living room: with the dining table too when its name says
    so (jantar, comum), or when it is COMMON_FROM or more and the home has no dining room (`dining_elsewhere`
    False). A dining room: a home's (up to DINING_MOST; a canteen has no programme yet)."""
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
        if programme.use == use and not programme.match and programme.key not in _RULED:
            chosen = programme
    if chosen is not None:
        return chosen, "use"
    if use == "estar":
        if any(w in words for w in _DINING_WORDS) and "sala_comum" in found:
            return found["sala_comum"], "name"
        if not dining_elsewhere and area >= COMMON_FROM - 1e-9 and "sala_comum" in found:
            return found["sala_comum"], "area"
        if "sala_estar" in found:
            return found["sala_estar"], "use"
    if use == "refeicoes" and area <= DINING_MOST + 1e-9 and "sala_jantar" in found:
        return found["sala_jantar"], "use"
    if use == "sanitario" and "is_banho" in found and "is_servico" in found:
        # (0.679) by its name (lavabo, serviço; banho, suite), else by its area: a small one has no bath or shower
        if any(w in words for w in _SERVICE_WORDS):
            return found["is_servico"], "name"
        if any(w in words for w in _BATH_WORDS):
            return found["is_banho"], "name"
        return found["is_servico" if area < SERVICE_UNDER - 1e-9 else "is_banho"], "area"
    if use == "cozinha" and "cozinha" in found:         # (0.680) a large one: with a table for meals
        if area >= KITCHEN_TABLE_FROM - 1e-9 and "cozinha_refeicoes" in found:
            return found["cozinha_refeicoes"], "area"
        return found["cozinha"], "use"
    return None, "none"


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
    if kind == "sofa":
        if library.get(raw.get("object")) is None:
            raise ValueError("unknown object: {!r}".format(raw.get("object")))
        return sofa(library, raw["object"], bool(raw.get("table", True)), prefs)
    if kind == "dining":
        if library.get(raw.get("object")) is None:
            raise ValueError("unknown object: {!r}".format(raw.get("object")))
        return dining(library, raw["object"], bool(raw.get("ends", True)), bool(raw.get("wall", False)), prefs)
    key = raw.get("object")
    if library.get(key) is None:
        raise ValueError("unknown object: {!r}".format(key))
    if kind == "bed":
        tables = raw.get("tables", "both")
        if tables not in ("both", "left", "right", "none"):
            raise ValueError("tables must be both, left, right or none")
        return bed(library, key, tables, raw.get("use"), prefs)
    if kind == "single":
        return single(library, key, prefs, raw.get("wall"), int(raw.get("mode") or 0))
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
                fit = str(need.get("fit") or "")            # (0.680: "kitchen" — its units are made for each room)
                if fit and fit not in FITS:
                    raise ValueError("fit must be one of: " + ", ".join(FITS))
                if not need.get("slot") or not (units or fit):
                    raise ValueError("a need has its slot and at least one unit")
                names = tuple(need.get("names") or (need["slot"], need["slot"]))
                category = need.get("category") or (fit if fit else lib.get(units[0].parts[0].obj).category)
                relations = []
                for rel in need.get("relations") or ():
                    if rel.get("kind") not in RELATIONS or not rel.get("category"):
                        raise ValueError("a relation has its kind ({}) and the other's category".format(
                            ", ".join(RELATIONS)))
                    relations.append(Relation(
                        rel["kind"], str(rel["category"]), float(rel.get("least", VIEW_LEAST)),
                        float(rel.get("most", VIEW_MOST)), float(rel.get("off", VIEW_OFF)),
                        tuple((float(s[0]), float(s[1]), float(s[2])) for s in rel.get("spots") or ())))
                needs.append(Need(str(need["slot"]), role, str(category), units, (names + names)[:2],
                                  tuple(relations), fit))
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
