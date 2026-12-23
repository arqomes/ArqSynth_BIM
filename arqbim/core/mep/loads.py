"""(0.734) How much a room has to be cooled and heated (docs/ARQSYNTH_AUTOMEP.md §7-K). Pure numbers, no model: a Room says what it is made
of — its glass, its walls, its roof, its people, its lights —, a Climate how it is outside, and `cooling` and `heating` say the watts and
where they come from.

The method, in steady state, hour by hour of the 21st of the three hottest months:

    glass, sun      Ag · g · Fo · (Ib + Id)              Fo on what comes straight from the sun only
    glass, heat     A · Uw · (Te - Ti)
    wall, roof      A · U · (Te - Ti + a · I / he)       the sun warms its outer face (sol-air temperature)
    not heated      A · U · b · (Te - Ti)                a garage, a common stair on the other side
    people          n · (sensible + latent)
    lights, things  W/m² · floor, by the room's use
    new air         0,34 · V · (Te - Ti)  +  latent      1,2 · 2501 · V / 3,6 · (we - wi), only when the humidity outside is known

What it leaves out is on the safe side or said: the mass of the building (it would take from the peak), the thermal bridges, the moisture
of the new air when nobody gave the humidity. A room some of whose U is not known has no load: it says which is missing. Nothing is
taken for a value nobody gave — the temperatures outside are asked for, never guessed."""

import math
from dataclasses import dataclass, field

from . import sky

INSIDE_SUMMER, INSIDE_WINTER = 25.0, 20.0           # °C: the temperatures the room is kept at
INSIDE_HUMIDITY = 50.0                              # %
ABSORBED = 0.60                                     # how much of the sun a wall or a roof takes in, of a middling colour
OUTER = 25.0                                        # W/m²K: how fast its outer face gives heat to the air
UNHEATED = 0.60                                     # b: how far a space nobody heats goes with the outside
GROUND = 0.45                                       # …and the ground under a floor, against the cold
AIR = 0.34                                          # Wh/m³K
PERSON = (70.0, 50.0)                               # W: a person sitting (sensible, latent)
HOURS = tuple(range(7, 20))
# a room's use -> (m² a person, W/m² of light, W/m² of what is plugged in, m³/h of new air a person; 0: by the volume)
USES = {"quarto": (0.0, 5.0, 3.0, 0.0), "estar": (0.0, 6.0, 5.0, 0.0), "refeicoes": (0.0, 6.0, 3.0, 0.0),
        "escritorio": (10.0, 8.0, 12.0, 30.0), "reunioes": (2.5, 8.0, 6.0, 30.0), "atendimento": (6.0, 8.0, 8.0, 30.0),
        "sala_aula": (2.0, 8.0, 4.0, 28.0), "loja": (5.0, 12.0, 8.0, 30.0), "caixas": (6.0, 8.0, 12.0, 30.0),
        "biblioteca": (4.0, 8.0, 4.0, 30.0)}
OTHER = (10.0, 8.0, 5.0, 30.0)
RENEWALS = 0.60                                     # an hour: the new air of a dwelling's rooms


@dataclass
class Glass:
    """A window or a glazed door to the outside."""
    id: str
    area: float                     # m²: the whole opening
    u: float = None                 # W/m²K
    g: float = None                 # its glass's solar factor (with its protection shut, when it is taken so)
    glass: float = 1.0              # how much of it is glass
    azimuth: float = 0.0
    shade: float = 1.0              # Fo · Ff


@dataclass
class Face:
    """A wall, a roof or a floor."""
    id: str
    kind: str                       # "wall" | "roof" | "floor"
    area: float
    u: float = None
    azimuth: float = None           # a wall's
    beyond: str = "exterior"        # "exterior" | "enu" | "ground"


@dataclass
class Room:
    id: str
    name: str = ""
    use: str = "outro"
    area: float = 0.0
    height: float = 0.0
    people: float = 0.0             # 0: by its use
    glass: list = field(default_factory=list)
    faces: list = field(default_factory=list)


@dataclass
class Climate:
    latitude: float = None
    summer: float = None            # °C outside, on a design day
    winter: float = None
    humidity: float = None          # % outside, in the summer


@dataclass
class Load:
    watts: float = 0.0
    parts: dict = field(default_factory=dict)       # {"sun", "glass", "faces", "people", "lights", "things", "air", "moist"}: W
    month: int = 0
    hour: int = 0
    missing: list = field(default_factory=list)     # [(code, id)]: without them there is no load


def moisture(celsius, humidity):
    """kg of water in a kg of dry air at the sea's level (Tetens)."""
    pressure = 0.6108 * math.exp(17.27 * celsius / (celsius + 237.3)) * humidity / 100.0       # kPa
    return 0.622 * pressure / (101.325 - pressure)


def people_of(room):
    """How many are in it: those said, else by its floor."""
    each = USES.get(room.use, OTHER)[0]
    return room.people or (math.ceil(room.area / each - 1e-9) if each else 0.0)


def new_air(room):
    """m³/h of new air."""
    each = USES.get(room.use, OTHER)[3]
    return people_of(room) * each if each else RENEWALS * room.area * room.height


def _missing(room, sun):
    out = [("u_glass", g.id) for g in room.glass if g.u is None] + [("u_" + f.kind, f.id) for f in room.faces if f.u is None and
                                                                    f.beyond != "ground"]
    return out + [("g", g.id) for g in room.glass if g.g is None] if sun else out


def at(room, climate, month, hour):
    """{part: W} the room takes in at an hour of a day."""
    warmer = climate.summer - INSIDE_SUMMER
    lat = climate.latitude
    parts = dict.fromkeys(("sun", "glass", "faces", "people", "lights", "things", "air", "moist"), 0.0)
    for w in room.glass:
        beam, rest = sky.on_plane(lat, month, hour, 90.0, w.azimuth)
        parts["sun"] += w.area * w.glass * w.g * (beam * w.shade + rest)
        parts["glass"] += w.area * w.u * warmer
    for f in room.faces:
        if f.beyond == "ground":
            continue                                        # (the ground takes heat, it does not give it)
        if f.beyond == "enu":
            parts["faces"] += f.area * f.u * UNHEATED * warmer
            continue
        sun = 0.0
        if f.kind == "roof":
            sun = sum(sky.on_plane(lat, month, hour, 0.0, 0.0))
        elif f.kind == "wall" and f.azimuth is not None:
            sun = sum(sky.on_plane(lat, month, hour, 90.0, f.azimuth))
        parts["faces"] += f.area * f.u * (warmer + ABSORBED * sun / OUTER)
    n, use = people_of(room), USES.get(room.use, OTHER)
    parts["people"] = n * sum(PERSON)
    parts["lights"], parts["things"] = room.area * use[1], room.area * use[2]
    flow = new_air(room)
    parts["air"] = AIR * flow * warmer
    if climate.humidity:
        wetter = moisture(climate.summer, climate.humidity) - moisture(INSIDE_SUMMER, INSIDE_HUMIDITY)
        parts["moist"] = max(1.2 * 2501.0 / 3.6 * flow * wetter, 0.0)
    return parts


def cooling(room, climate):
    """The Load of the hour it is highest; with something missing, no watts."""
    out = Load(missing=_missing(room, True))
    out.missing += [("summer", "")] if climate.summer is None else []
    out.missing += [("latitude", "")] if climate.latitude is None else []
    if out.missing:
        return out
    for month in sky.hot_months(climate.latitude):
        for hour in HOURS:
            parts = at(room, climate, month, hour)
            watts = sum(parts.values())
            if watts > out.watts:
                out.watts, out.parts, out.month, out.hour = watts, parts, month, hour
    return out


def heating(room, climate):
    """The Load against the cold outside: what gets out by the envelope and the new air, nothing taken off for the sun or the people."""
    out = Load(missing=_missing(room, False))
    out.missing += [("winter", "")] if climate.winter is None else []
    if out.missing:
        return out
    colder = max(INSIDE_WINTER - climate.winter, 0.0)
    parts = {"glass": sum(w.area * w.u for w in room.glass) * colder, "air": AIR * new_air(room) * colder, "faces": 0.0}
    for f in room.faces:
        if f.u is None:                                     # (a floor on the ground whose layers are not known: said with the others)
            out.missing.append(("u_floor", f.id))
            continue
        parts["faces"] += f.area * f.u * colder * {"enu": UNHEATED, "ground": GROUND}.get(f.beyond, 1.0)
    if out.missing:
        return out
    out.parts, out.watts = parts, sum(parts.values())
    return out
