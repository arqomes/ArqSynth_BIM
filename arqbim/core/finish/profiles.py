"""(0.684) Finish profiles (docs/ARQSYNTH_AUTOFINISHING.md §4): what a room of a use is finished with — its floor,
its walls (a finish, up to a height or to the ceiling) and what is above, its ceiling, its skirting, and the zones
its equipment asks for (a shower tray: tiles to the ceiling on the walls it stands against; a kitchen's bench: tiles
from its top to the wall units over it). Plain data: every finish is a core/covering_finishes key, every value a
project's default the architect changes — none is a legal requirement, none a confirmed technical recommendation.

The roles a zone has: FLOOR, WALLS (the room's wall finish), ABOVE (over the walls' height, or the whole wall where
the room has no wall finish), SKIRTING, CEILING, ZONE (asked for by a piece of equipment)."""

from dataclasses import dataclass, replace

FLOOR, WALLS, ABOVE, SKIRTING, CEILING, ZONE = "floor", "walls", "above", "skirting", "ceiling", "zone"
ROLES = (FLOOR, WALLS, ABOVE, SKIRTING, ZONE, CEILING)
HEIGHT, TO_CEILING, WET = "height", "ceiling", "wet"
WALL_MODES = (HEIGHT, TO_CEILING, WET)      # the walls' finish: up to a height, to the ceiling, in the wet zones only
NONE = "none"                               # an option's «nothing here»
WALL_HEIGHT = 2.10                          # m: tiles up to the doors' heads (the program's since 0.119)
SPLASH = 0.60                               # m: a bench's tiles over its top, where no wall unit hangs over it
BASIN_HEIGHT = 1.20                         # m: tiles behind a washbasin, where the walls are painted
BASIN_SIDE = 0.15                           # m: …and this far past its ends
WATERPROOFING = 0.002                       # m: (0.689) a bathroom's waterproofing under the floor and the shower's
#                                             walls — a membrane's usual thickness, the profile's (VALORES §18)
FALSE_CEILING_HEIGHT = 2.50                 # m: (0.697) a false ceiling's finished height over the floor, where the
#                                             profile names a system and no height — the project's default (VALORES §18)
SIDES = {"N": 90.0, "E": 0.0, "S": 270.0, "W": 180.0}     # (0.700) a wall's side: where its face looks, in degrees
#                                             from the plan's +x, anticlockwise (N: +y — the plan's, not the compass's)


@dataclass(frozen=True)
class CeilingSystem:
    """(0.697) A false ceiling system: the program's ceiling (ifc/coverings: a board, or its tiles on a 60 cm grid)
    with a material of the catalogue. What holds it up (hangers, profiles, their spacing) is the system's own: never
    drawn nor sized here."""
    key: str
    names: tuple                # (pt, en)
    style: str                  # core/ceilings.STYLES: "continuous" | "tiles"
    material: str               # ifc/catalog key
    thickness: float            # m: as ifc/coverings makes it (BOARD, TILE_THICKNESS)


CEILING_SYSTEMS = {s.key: s for s in (
    CeilingSystem("teto_gesso", ("Teto falso contínuo em gesso cartonado", "Continuous plasterboard false ceiling"),
                  "continuous", "gesso", 0.0125),
    CeilingSystem("teto_hidrofugo", ("Teto falso contínuo em gesso cartonado hidrófugo",
                                      "Continuous moisture-resistant plasterboard false ceiling"),
                  "continuous", "gesso_hidrofugo", 0.0125),
    CeilingSystem("teto_modular_60", ("Teto falso modular 60 × 60", "Modular false ceiling 60 × 60"), "tiles", "gesso",
                  0.015),
)}


@dataclass(frozen=True)
class ZoneRule:
    """What a piece of equipment asks of the wall it stands against."""
    key: str
    names: tuple                # (pt, en)
    pieces: tuple               # the furniture library's objects it is for (core/furnish/objects keys)
    finish: str = ""            # a finish key — "": the profile's wall finish; "splash": its splash finish
    base: str = "floor"         # from the "floor", or from the piece's "top"
    top: str = "ceiling"        # to the "ceiling"; to a "height" over the floor; "over": `height` over the piece's
    #                             top, or less — up to what hangs over it
    height: float = 0.0
    side: float = 0.0           # m past the piece's ends, along the wall
    modes: tuple = ()           # the wall modes it is for (() every one)


@dataclass(frozen=True)
class Layer:
    """(0.689) A layer laid under a finish where a profile says — a waterproofing, a primer, an underlay: its
    material (ifc/catalog), its thickness, where (roles — FLOOR, WALLS… — and zone rules' keys). The profile's
    specification, said as such: never a guarantee of what it does (a waterproofing is not watertightness)."""
    material: str
    thickness: float
    where: tuple
    names: tuple = ("", "")


@dataclass(frozen=True)
class Profile:
    key: str
    names: tuple                # (pt, en)
    uses: tuple                 # the rooms' uses it is for (model/program_rules)
    floor: str = ""             # finish keys — "": none
    walls: str = ""
    mode: str = WET             # WALL_MODES: how far the walls' finish goes
    wall_height: float = WALL_HEIGHT
    above: str = ""             # over the walls' finish, and the whole wall where there is none
    ceiling: str = ""
    skirting: str = ""          # at the foot of the walls that have no finish from the floor
    splash: str = ""            # a bench's
    zones: tuple = ()           # [ZoneRule], the first the weakest
    bare: tuple = ()            # the pieces behind which nothing is applied (fitted units, built-in appliances)
    behind: bool = False        # True: finished behind them too
    render: str = ""            # (0.685) where the face is bare (block, concrete — not plaster nor board): the coat laid
    #                             instead of a paint of `above` or `ceiling` (a render with its paint); "": the paint
    under: tuple = ()           # (0.689) [Layer]: what is laid under the finishes, where
    false_ceiling: str = ""     # (0.697) a CEILING_SYSTEMS key: a false ceiling under the slab ("": none)
    ceiling_height: float = 0.0  # m: its underside over the floor (0: FALSE_CEILING_HEIGHT)
    layout: str = ""            # (0.698) where the tiles start (core/finish/tile_layout.PRIORITIES): "" continuity —
    #                             one grid a wall, one a storey's floors (0.688) — or a priority room by room
    accent: str = ""            # (0.700) an accent wall's finish ("": none) — the main finish of the walls whose
    accent_dir: float = -1.0    # face looks this way (degrees from the plan's +x, anticlockwise; < 0: none)

    @property
    def false_height(self):
        """(0.697) m over the floor of its false ceiling's underside, or None: it has none."""
        if self.false_ceiling not in CEILING_SYSTEMS:
            return None
        return float(self.ceiling_height or FALSE_CEILING_HEIGHT)

    def finish_of(self, rule):
        """The finish a zone rule lays: its own, the profile's splash, or the walls'."""
        if rule.finish == "splash":
            return self.splash
        return rule.finish or self.walls


GENERAL_USES = ("estar", "quarto", "copa", "refeicoes", "entrada", "circulacao", "escada", "arrumos", "escritorio",
                "reunioes", "atendimento", "sala_aula", "biblioteca", "camarata", "outro", "")
#   (0.685) the uses the general profile is for: the ordinary rooms, and those whose use is not known ("") — a render
#   and a paint is no specialised system. Not: wet or technical rooms, outdoor spaces, garages, the specialised rooms
#   of a hospital, a laboratory, a shop's cold room… — those are said, not finished.

_WET_PIECES = ("base_duche", "banheira")
_BENCH = ("armario_base", "maquina_loica", "forno", "lava_loica", "placa")
_FITTED = ("armario_base", "armario_parede", "roupeiro", "frigorifico", "maquina_loica", "forno")

PROFILES = {p.key: p for p in (
    Profile("is_residencial", ("Instalação sanitária residencial", "Home bathroom"), ("sanitario",),
            floor="porcelanico_60x60", walls="azulejo_30x60", mode=HEIGHT, above="pintura_branca",
            ceiling="pintura_branca", skirting="rodape_ceramico", render="reboco_pintado",
            zones=(ZoneRule("lavatorio", ("Lavatório", "Washbasin"), ("lavatorio", "lava_maos"), top="height",
                            height=BASIN_HEIGHT, side=BASIN_SIDE, modes=(WET,)),
                   ZoneRule("duche", ("Zona de duche", "Shower zone"), _WET_PIECES)),
            under=(Layer("tela", WATERPROOFING, (FLOOR, "duche"), ("Impermeabilização", "Waterproofing")),)),
    Profile("cozinha_residencial", ("Cozinha residencial", "Home kitchen"), ("cozinha",),
            floor="porcelanico_60x60", walls="", mode=WET, above="pintura_branca", ceiling="pintura_branca",
            skirting="rodape_ceramico", splash="metro_10x20", render="reboco_pintado",
            zones=(ZoneRule("bancada", ("Zona de bancada", "Bench zone"), _BENCH, finish="splash", base="top",
                            top="over", height=SPLASH),),
            bare=_FITTED),
    Profile("geral", ("Compartimento corrente — reboco e pintura", "Ordinary room — render and paint"),
            GENERAL_USES, floor="porcelanico_60x60", walls="", mode=WET, above="pintura_branca",
            ceiling="pintura_branca", skirting="rodape_ceramico", render="reboco_pintado", bare=_FITTED),
)}
OPTIONS = ("floor", "walls", "mode", "wall_height", "above", "ceiling", "skirting", "splash", "behind", "render",
           "layers", "false_ceiling", "ceiling_height", "layout")


def for_use(use, profiles=None):
    """The profile of a room's use, or None: no profile for it. A use some profile names gets that one (the last one
    naming it: a profile of the architect's, read after the program's, wins); a use no profile names, or one not
    known (""), the general profile if its uses list it — never a specialised one by guess."""
    use = use or ""
    found = None
    for profile in (profiles or PROFILES).values():
        if use in profile.uses and (use or found is None):
            found = profile
    return found


def with_options(profile, options):
    """A profile with the architect's own choices over it: {floor, walls, above, ceiling, skirting, splash: a finish
    key, or NONE; mode: WALL_MODES; wall_height: m; behind: bool} — what is not given, or given empty, stays the
    profile's."""
    changes = {}
    for key in ("floor", "walls", "above", "ceiling", "skirting", "splash", "render"):
        value = options.get(key)
        if value:
            changes[key] = "" if value == NONE else str(value)
    if options.get("mode") in WALL_MODES:
        changes["mode"] = options["mode"]
    if options.get("wall_height"):
        changes["wall_height"] = float(options["wall_height"])
    if options.get("behind") is not None:
        changes["behind"] = bool(options["behind"])
    if options.get("layers") is False and profile.under:   # (0.689: without the layers under the finishes)
        changes["under"] = ()
    value = options.get("false_ceiling")                # (0.697) a false ceiling system, or «none»
    if value == NONE:
        changes["false_ceiling"] = ""
    elif value in CEILING_SYSTEMS:
        changes["false_ceiling"] = value
    if options.get("ceiling_height"):
        changes["ceiling_height"] = float(options["ceiling_height"])
    from .tile_layout import CONTINUITY, PRIORITIES      # (0.698) the tiles' start: continuity, or a priority
    if options.get("layout") in PRIORITIES:
        changes["layout"] = "" if options["layout"] == CONTINUITY else options["layout"]
    if options.get("accent") and options.get("accent_dir") is not None:     # (0.700) an accent wall
        changes["accent"] = "" if options["accent"] == NONE else str(options["accent"])
        changes["accent_dir"] = float(options["accent_dir"]) % 360.0 if changes["accent"] else -1.0
    return replace(profile, **changes) if changes else profile


def accented(profile):
    """(0.700) The profile on an accent wall: its main finish the accent's — the walls' where they go to the
    ceiling, else what is over the walls' finish (the paint over a skirting or over the tiles)."""
    if not profile.accent:
        return profile
    if profile.walls and profile.mode == TO_CEILING:
        return replace(profile, walls=profile.accent)
    return replace(profile, above=profile.accent)


def layers_for(profile, zone):
    """(0.689) ((material, thickness), …) laid under a zone's finish: the profile's layers that name its role, or
    (a zone of equipment) its rule — closest to the face first."""
    out = []
    for layer in profile.under:
        if zone.role in layer.where or (zone.role == ZONE and zone.rule in layer.where):
            out.append((layer.material, float(layer.thickness)))
    return tuple(out)


def finishes_of(profile):
    """Every finish key a profile may lay."""
    keys = {profile.floor, profile.walls, profile.above, profile.ceiling, profile.skirting, profile.splash,
            profile.render, profile.accent}
    keys |= {rule.finish for rule in profile.zones if rule.finish not in ("", "splash")}
    return sorted(k for k in keys if k)
