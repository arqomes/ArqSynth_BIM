"""(0.677) The intelligent objects (docs/ARQSYNTH_AUTOFURNISHING.md §3): what each piece the program can place is
*for* and what it needs round it — apart from its mesh, which the pieces' own modules draw (core/loose_furniture,
core/cabinets). The figures are recommendations to be confirmed (docs/VALORES-A-CONFIRMAR.md §17), none a rule of
law; the user's own objects, or these changed, are read from a file (`read`).

An object's frame: x across its width, y from its front (−d/2: where one uses it from) to its back (+d/2)."""

import copy
import json
from dataclasses import dataclass, field

from .envelopes import ACCESS, MOVE, SIDES, USE, Envelope

WALL = ("back", "free")         # its back against a wall | anywhere


@dataclass(frozen=True)
class SmartObject:
    key: str                    # its identifier, kept (the loose piece's key; "roupeiro")
    maker: str                  # "loose" (core/loose_furniture) | "cabinet" (core/cabinets) | "fixture" (ifc/sanitary)
    #                             | "appliance" (core/appliances, 0.680)
    piece: str                  # the maker's own key ("cama_casal"; "wardrobe")
    category: str               # "bed", "bedside", "wardrobe", "desk", "seat", "shelf", "sofa", "table"…
    names: tuple                # (pt, en)
    size: tuple                 # (width, depth, height) m — its real sizes; its height: its top over the floor
    widths: tuple = ()          # the widths its family allows (none: only its own) — never stretched past them
    uses: tuple = ()            # the rooms' uses it is for (model/program_rules.USES)
    wall: str = "back"
    light: bool = False         # moved with a hand (a chair): it may stand in a use space
    under: float = 0.0          # (0.678) m: how far a chair goes under its edge (a table, a desk); 0: not at all
    modes: tuple = ((),)        # ways of using it, each its envelopes; the first that is free is the one
    raised: float = 0.0         # (0.680) m: its underside over the floor (a wall unit, a hood) — what is lower may
    #                             stand under it
    housed: bool = False        # (0.680) set in another piece (a sink and a hob in a worktop, an oven in its
    #                             housing): over it, it is not a body of its own
    sill: bool = False          # (0.680) made to stand under a window (a kitchen's bench): lower than the sill, it
    #                             does not count against the place

    def envelopes(self, mode=0):
        return self.modes[mode] if self.modes else ()

    def sized(self, width=None):
        """Its (width, depth, height) at one of the widths its family allows; ValueError at any other."""
        w, d, h = self.size
        if width is None or abs(float(width) - w) < 1e-9:
            return (w, d, h)
        if not any(abs(float(width) - x) < 1e-9 for x in self.widths):
            raise ValueError("{}: a largura {} não é das autorizadas".format(self.key, width))
        return (float(width), d, h)


def _side(depth, trim=0.0):
    return (Envelope(USE, "left", depth, trim, label="lado"), Envelope(USE, "right", depth, trim, label="lado"))


SIDE_OF_BED = 0.60              # m: beside a bed, to get in and to make it
FOOT_OF_BED = 0.60              # m: at its foot — wanted, not needed
HEAD_OF_BED = 0.45              # m: at its head the bedside table stands, not the person
WARDROBE_DOORS = 0.50           # m: its doors opened
WARDROBE_FRONT = 0.70           # m: standing in front of it
DESK_SEAT = 0.75                # m: the chair pulled out
SHELF_FRONT = 0.60
SOFA_FRONT = 0.45               # m: the legs of who sits
TABLE_ROUND = 0.60              # m: round a dining table, its chairs pulled out
SEAT_UNDER = 0.30               # m: how far a chair goes under the edge of a table or a desk
# (0.679) sanitary fixtures — the program's own (ifc/sanitary.FIXTURES: their sizes and the free zone drawn dashed
# in front of each, 0,80 × 0,70 m; tests/test_furnish_doc.py holds the two together)
FIXTURE_FRONT = 0.70            # m: in front of a fixture, where one stands to use it
FIXTURE_ZONE = 0.80             # m: …and how wide, centred on it (a WC, a bidet: one sits; a washbasin: its own width)
WC_SIDE = 0.21                  # m: kept clear at each side of a WC or a bidet (its axis 0,40 m from a wall or a fixture)
BATH_ACCESS = 0.90              # m: of a bath's length, what is kept free in front of it to get in (an end, or its middle)
WET = ("wc", "basin", "bidet", "bathing")     # the categories with water: they like one wall (one stack of pipes)
# (0.680) kitchens — the program's own base and wall units (core/cabinets), appliances (core/appliances) and sink
BENCH_FRONT = 0.90              # m: in front of a kitchen's bench, a fridge, a dishwasher — where one works
BENCH_DEPTH = 0.60              # m: a base unit with its fronts and the worktop over them (0,581 + 0,02)
BENCH_TOP = 0.87                # m: a base unit's top (the worktop on it: 0,90)
WALL_UNIT = (1.45, 2.17, 0.35)  # m: a wall unit's underside, its top, its depth with its fronts
KITCHEN_WIDTHS = (0.30, 0.40, 0.45, 0.50, 0.60, 0.80, 0.90, 1.00, 1.20)    # (core/cabinets.WIDTHS)


def _fixture(width, sides=False):
    """A fixture's front, where one stands; a WC's and a bidet's as wide as who sits, and a clearance at each side —
    kept clear (ACCESS), not a place one must get to: with a bidet beside a WC nobody stands between them."""
    if not sides:
        return (Envelope(USE, "front", FIXTURE_FRONT, label="frente"),)
    front = Envelope(USE, "front", FIXTURE_FRONT, label="frente", wider=max((FIXTURE_ZONE - width) / 2.0, 0.0))
    return (front,) + tuple(Envelope(ACCESS, s, WC_SIDE, label="folga") for s in ("left", "right"))


def _bath(width):
    """A bath is got into from BATH_ACCESS of its front: an end, the other, or its middle."""
    less = (BATH_ACCESS - width) / 2.0
    return tuple((Envelope(USE, "front", FIXTURE_FRONT, label="entrada", wider=less, shift=k * less),)
                 for k in (1.0, -1.0, 0.0))


_SHOWER = tuple((Envelope(USE, side, FIXTURE_FRONT, label="entrada"),) for side in ("front", "left", "right"))

_FOOT = Envelope(USE, "front", FOOT_OF_BED, soft=True, label="pés")
# (0.678) a dining table: its chairs pulled out all round — or, its back against a wall, on the three other sides
_TABLE = (tuple(Envelope(USE, s, TABLE_ROUND, label="cadeiras") for s in SIDES),
          tuple(Envelope(USE, s, TABLE_ROUND, label="cadeiras") for s in ("front", "left", "right")))
_OWN = (
    SmartObject("cama_casal", "loose", "cama_casal", "bed", ("Cama de casal", "Double bed"), (1.70, 2.10, 0.95),
                uses=("quarto",), modes=(_side(SIDE_OF_BED, HEAD_OF_BED) + (_FOOT,),)),
    SmartObject("cama_solteiro", "loose", "cama_solteiro", "bed", ("Cama de solteiro", "Single bed"),
                (1.00, 2.05, 0.85), uses=("quarto",),
                modes=((_side(SIDE_OF_BED, HEAD_OF_BED)[0], _FOOT), (_side(SIDE_OF_BED, HEAD_OF_BED)[1], _FOOT))),
    SmartObject("mesa_cabeceira", "loose", "mesa_cabeceira", "bedside", ("Mesa de cabeceira", "Bedside table"),
                (0.45, 0.40, 0.50), uses=("quarto",)),
    SmartObject("roupeiro", "cabinet", "wardrobe", "wardrobe", ("Roupeiro", "Wardrobe"), (1.00, 0.60, 2.40),
                widths=(2.00, 1.80, 1.50, 1.20, 1.00, 0.80), uses=("quarto", "entrada"),
                modes=((Envelope(MOVE, "front", WARDROBE_DOORS, label="portas"),
                        Envelope(USE, "front", WARDROBE_FRONT, label="frente")),)),
    SmartObject("secretaria", "loose", "secretaria", "desk", ("Secretária", "Desk"), (1.20, 0.60, 0.75),
                uses=("quarto", "escritorio"), modes=((Envelope(USE, "front", DESK_SEAT, label="cadeira"),),), under=SEAT_UNDER),
    SmartObject("cadeira", "loose", "cadeira", "seat", ("Cadeira", "Chair"), (0.45, 0.50, 0.85),
                uses=("quarto", "escritorio", "refeicoes", "estar"), wall="free", light=True),
    SmartObject("estante", "loose", "estante", "shelf", ("Estante", "Bookcase"), (0.80, 0.35, 1.80),
                uses=("escritorio", "estar", "quarto"), modes=((Envelope(USE, "front", SHELF_FRONT, label="frente"),),)),
    SmartObject("sofa_3", "loose", "sofa_3", "sofa", ("Sofá de 3 lugares", "Three-seat sofa"), (2.20, 0.90, 0.85),
                uses=("estar",), modes=((Envelope(USE, "front", SOFA_FRONT, label="frente"),),)),
    SmartObject("sofa_2", "loose", "sofa_2", "sofa", ("Sofá de 2 lugares", "Two-seat sofa"), (1.60, 0.90, 0.85),
                uses=("estar",), modes=((Envelope(USE, "front", SOFA_FRONT, label="frente"),),)),
    SmartObject("poltrona", "loose", "poltrona", "armchair", ("Poltrona", "Armchair"), (0.85, 0.85, 0.85),
                uses=("estar", "quarto"), wall="free",
                modes=((Envelope(USE, "front", SOFA_FRONT, label="frente"),),)),
    SmartObject("mesa_centro", "loose", "mesa_centro", "coffee_table", ("Mesa de centro", "Coffee table"),
                (1.10, 0.60, 0.40), uses=("estar",), wall="free"),
    SmartObject("movel_tv", "loose", "movel_tv", "tv", ("Móvel de TV", "TV unit"), (1.80, 0.45, 0.50),
                uses=("estar",)),
    SmartObject("mesa_jantar_6", "loose", "mesa_jantar_6", "dining_table",
                ("Mesa de jantar (6 lugares)", "Dining table (6 seats)"), (1.80, 0.90, 0.75),
                uses=("refeicoes", "estar"), wall="free", modes=_TABLE, under=SEAT_UNDER),
    SmartObject("mesa_jantar_4", "loose", "mesa_jantar_4", "dining_table",
                ("Mesa de jantar (4 lugares)", "Dining table (4 seats)"), (1.20, 0.80, 0.75),
                uses=("refeicoes", "estar"), wall="free", modes=_TABLE, under=SEAT_UNDER),
    SmartObject("planta", "loose", "planta", "plant", ("Planta em vaso", "Potted plant"), (0.45, 0.45, 1.20),
                wall="free"),
    # (0.679) the sanitary fixtures: the program's own, with their connections (drain, cold and hot water)
    SmartObject("banheira", "fixture", "bath", "bathing", ("Banheira", "Bath"), (1.70, 0.75, 0.55),
                uses=("sanitario",), modes=_bath(1.70)),
    SmartObject("base_duche", "fixture", "shower", "bathing", ("Base de duche", "Shower tray"), (0.80, 0.80, 0.05),
                uses=("sanitario",), modes=_SHOWER),
    SmartObject("sanita", "fixture", "wc", "wc", ("Sanita", "WC"), (0.38, 0.70, 0.80),
                uses=("sanitario",), modes=(_fixture(0.38, sides=True),)),
    SmartObject("lavatorio", "fixture", "basin", "basin", ("Lavatório", "Washbasin"), (0.60, 0.45, 0.85),
                uses=("sanitario",), modes=(_fixture(0.60),)),
    SmartObject("lava_maos", "fixture", "hand_basin", "basin", ("Lava-mãos", "Hand basin"), (0.45, 0.32, 0.85),
                uses=("sanitario",), modes=(_fixture(0.45),)),
    SmartObject("bide", "fixture", "bidet", "bidet", ("Bidé", "Bidet"), (0.38, 0.55, 0.40),
                uses=("sanitario",), modes=(_fixture(0.38, sides=True),)),
    # (0.680) the kitchen: base units (one works in front of them — or, in a corner, not), wall units over them,
    # what is set in the worktop or housed under it, the machines
    SmartObject("armario_base", "cabinet", "base", "kitchen", ("Móvel inferior", "Base unit"),
                (0.60, BENCH_DEPTH, BENCH_TOP), widths=KITCHEN_WIDTHS, uses=("cozinha",), sill=True,
                modes=((Envelope(USE, "front", BENCH_FRONT, label="frente"),), ())),
    SmartObject("armario_parede", "cabinet", "wall", "kitchen_wall", ("Móvel superior", "Wall unit"),
                (0.60, WALL_UNIT[2], WALL_UNIT[1]), widths=KITCHEN_WIDTHS, uses=("cozinha",), raised=WALL_UNIT[0]),
    SmartObject("lava_loica", "fixture", "kitchen_sink", "kitchen", ("Lava-loiça", "Kitchen sink"),
                (0.80, 0.60, 0.90), uses=("cozinha",), housed=True),
    SmartObject("placa", "appliance", "hob", "kitchen", ("Placa", "Hob"), (0.59, 0.52, 0.905),
                uses=("cozinha",), raised=0.855, housed=True),
    SmartObject("forno", "appliance", "oven", "oven", ("Forno", "Oven"), (0.595, 0.55, 0.815),
                uses=("cozinha",), raised=0.22, housed=True),
    SmartObject("exaustor", "appliance", "hood", "hood", ("Exaustor", "Cooker hood"), (0.60, 0.50, 1.95),
                uses=("cozinha",), raised=1.55),
    SmartObject("maquina_loica", "appliance", "dishwasher", "dishwasher",
                ("Máquina de lavar loiça", "Dishwasher"), (0.598, 0.55, 0.85), uses=("cozinha",), sill=True,
                modes=((Envelope(USE, "front", BENCH_FRONT, label="frente"),),)),
    SmartObject("frigorifico", "appliance", "fridge", "fridge", ("Frigorífico", "Fridge"), (0.60, 0.65, 1.85),
                uses=("cozinha",), modes=((Envelope(USE, "front", BENCH_FRONT, label="frente"),),)),
)


@dataclass(frozen=True)
class Profile:
    """Who goes through the room: the widths asked of its ways (m). Recommendations, to be confirmed."""
    key: str
    names: tuple
    passage: float              # from a door to each thing one uses, and between doors
    door_approach: float        # the way up to a door kept free, into the room
    window_front: float         # in front of a window: nothing taller than its sill
    turning: float = 0.0        # a free circle of this diameter reached from the door (0: not asked)


PROFILES = {
    "adulto": Profile("adulto", ("Adulto", "Adult"), 0.60, 0.80, 0.50),
    "confortavel": Profile("confortavel", ("Adulto, com folga", "Adult, roomy"), 0.80, 0.90, 0.60),
    "cadeira_rodas": Profile("cadeira_rodas", ("Cadeira de rodas", "Wheelchair"), 0.90, 1.20, 0.60, turning=1.50),
}
DEFAULT_PROFILE = "adulto"


@dataclass
class Library:
    objects: dict = field(default_factory=dict)         # key -> SmartObject

    def get(self, key):
        return self.objects.get(key)

    def of_piece(self, maker, piece):
        """The object a piece of a maker's is ("loose", "cama_casal"), or None: one the library does not know."""
        return next((o for o in self.objects.values() if o.maker == maker and o.piece == piece), None)

    def of_category(self, category):
        return [o for o in self.objects.values() if o.category == category]


def own():
    """The program's own objects."""
    return Library({o.key: o for o in _OWN})


def _envelope(data):
    kind, side = str(data.get("kind") or USE), str(data.get("side") or "front")
    depth = float(data.get("depth") or 0.0)
    if kind not in (USE, MOVE, "maintenance", "access") or side not in SIDES or not 0.0 < depth <= 5.0:
        raise ValueError("envelope inválido: {}".format(data))
    return Envelope(kind, side, depth, float(data.get("trim") or 0.0), bool(data.get("soft")),
                    str(data.get("label") or ""), float(data.get("wider") or 0.0), float(data.get("shift") or 0.0))


def from_dict(data, base=None):
    """An object from what a file says of it — a new one, or one of the program's with some of it changed (`base`).
    ValueError for what makes no object."""
    if not isinstance(data, dict) or not str(data.get("key") or "").strip():
        raise ValueError("um objeto precisa de «key»")
    got = {} if base is None else {f: copy.deepcopy(getattr(base, f)) for f in base.__dataclass_fields__}
    got["key"] = str(data["key"]).strip()
    for name in ("maker", "piece", "category", "wall"):
        if name in data:
            got[name] = str(data[name])
    if "raised" in data:
        got["raised"] = max(float(data["raised"]), 0.0)
    for name in ("housed", "sill"):
        if name in data:
            got[name] = bool(data[name])
    if "names" in data:
        names = data["names"]
        got["names"] = (str(names[0]), str(names[-1])) if isinstance(names, (list, tuple)) else (str(names),) * 2
    if "size" in data:
        got["size"] = tuple(float(v) for v in data["size"])
    if "widths" in data:
        got["widths"] = tuple(float(v) for v in data["widths"])
    if "uses" in data:
        got["uses"] = tuple(str(v) for v in data["uses"])
    if "light" in data:
        got["light"] = bool(data["light"])
    if "under" in data:
        got["under"] = max(float(data["under"]), 0.0)
    if "modes" in data:
        got["modes"] = tuple(tuple(_envelope(e) for e in mode) for mode in data["modes"]) or ((),)
    missing = [f for f in ("maker", "piece", "category", "names", "size") if f not in got]
    if missing:
        raise ValueError("{}: falta {}".format(got["key"], ", ".join(missing)))
    if got["maker"] not in ("loose", "cabinet", "fixture", "appliance") or got.get("wall", "back") not in WALL:
        raise ValueError("{}: «maker» ou «wall» desconhecido".format(got["key"]))
    if len(got["size"]) != 3 or not all(0.05 <= v <= 6.0 for v in got["size"]):
        raise ValueError("{}: dimensões fora do que é um móvel".format(got["key"]))
    return SmartObject(**got)


def read(path, library=None):
    """The program's objects with the user's file over them ({"objects": [...]}: new ones, and the program's with
    what the file changes). Returns (Library, [what the file has wrong, in words]) — a wrong entry is left out and
    said, the rest stands; no file: the program's own."""
    library = library or own()
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return library, []
    except (OSError, ValueError) as e:
        return library, ["{}: {}".format(path, e)]
    wrong = []
    items = data.get("objects") if isinstance(data, dict) else None
    for item in items if isinstance(items, list) else ():
        try:
            key = str(item.get("key") or "") if isinstance(item, dict) else ""
            library.objects[key or "?"] = from_dict(item, library.objects.get(key))
        except (ValueError, TypeError, IndexError) as e:
            library.objects.pop("?", None)
            wrong.append(str(e))
    return library, wrong
