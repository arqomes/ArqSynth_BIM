"""(0.754) The lines of the air conditioning (docs/ARQSYNTH_AUTOMEP.md §7-Y): the two refrigerant pipes between a unit and its outdoor one, the
pipe its condensate drains by, and the duct an extractor blows out by. Pure rules: what each may go through and what a metre of it costs
there, how it leaves a unit and how it gets into the other; the way between is core/mep/space.py's.

- The two refrigerant pipes go side by side, from the wall unit straight through its wall, along the façade or over the ceiling, and each
  into its own connection.
- The condensate falls all the way, by its own weight, to the foot of the façade. It joins no sewer: that takes a trap, which is for who
  signs the project to say.
- A duct goes over the false ceiling, out through a wall or up through the roof; never through a room.

What it does not do: size a refrigerant line (it is laid with the usual size for the unit's class), choose a fan, or make a hole in anything."""

import math
from dataclasses import dataclass, field

import numpy as np

from . import space as sp

PAIR, DRAIN, DUCT = "pair", "drain", "duct"
KINDS = (PAIR, DRAIN, DUCT)
HALF = 0.05                     # m: the two refrigerant pipes' axes are twice this apart, as the units' connections are
RADIUS = {PAIR: 0.0175, DRAIN: 0.0125, DUCT: 0.0625}
CLEAR = 0.02                    # m left between a line and whatever is beside it
LANES = {PAIR: (0.06, 0.12), DRAIN: (0.05, 0.12), DUCT: (0.03,)}        # m from a façade: a line's axis; the second is before what goes by the first
IN_ROOM = 0.11                  # m from a room's wall: the axis of what goes along it under the ceiling
UNDER = {PAIR: 0.06, DRAIN: 0.06, DUCT: 0.09}       # m under a slab
LEAST = {PAIR: 0.24, DRAIN: 0.16, DUCT: 0.30}       # m: the shortest piece between two bends
FIRST = {PAIR: 0.10, DRAIN: 0.10, DUCT: 0.1125}     # …the first one, from the unit
BEND = {PAIR: 1.0, DRAIN: 1.0, DUCT: 2.0}
N = sp.NEVER
# what a metre costs more. through: a wall, across it; up: inside one, upright; slab: through one
PRICE = {PAIR: {"through": 15.0, "bearing": 30.0, "up": 10.0, "slab": 40.0, "ceiling": 40.0, "roof": N},
         DRAIN: {"through": 15.0, "bearing": 30.0, "up": 10.0, "slab": 40.0, "ceiling": N, "roof": N},
         DUCT: {"through": 15.0, "bearing": 30.0, "up": N, "slab": 40.0, "ceiling": 10.0, "roof": 3.0}}
SEEN = {PAIR: 2.0, DRAIN: 4.0, DUCT: N}             # in a room, under its ceiling
LOW = {PAIR: 8.0, DRAIN: 8.0, DUCT: N}              # …lower than HIGH
LIVED = {PAIR: 3.0, DRAIN: 6.0, DUCT: N}            # …in a bedroom, a living room, besides
MIDDLE = 6.0                    # …and away from its walls
HIGH = 2.00                     # m over the floor
SECOND = 1.0                    # along a façade, but off it, before what goes on it
AIR = 8.0                       # outside, where there is nothing to be fixed to
NEAR_WALL = {PAIR: 0.09, DRAIN: 0.09, DUCT: 0.09}
FAR_WALL = 0.20                 # m
OVER_ROOF = 0.16                # m over a flat roof: what goes on it is under this
BEFORE = 0.45                   # m kept clear before a door or a window, and behind
BESIDE = 0.05                   # …and at its sides
ENDS = (0.10, 0.20)             # m from the outdoor unit's side: the two pipes come down there
OVER_PORTS = 0.35               # m over an outdoor unit's base: from here down each pipe goes to its own connection
FROM_BACK = 0.30                # m: on a roof, from here on
OFF_BACK = 0.60                 # m: an outdoor unit farther than this from a wall has none behind it
SLOPE = 0.01                    # the condensate's fall (docs/VALORES-A-CONFIRMAR.md §41)
END_UP = 0.12                   # m over the ground: where the condensate's pipe ends
CUT = 0.003                     # m each side of where a unit's condensate goes out: only what comes down right there gets by
JOIN = 0.03                     # m: a condensate pipe that comes down this near where another comes out takes it in
CONDENSATE, EXHAUST = "tubo_25", "conduta_d125"
FASTEST = 3.0                   # m/s in an extractor's duct (docs/VALORES-A-CONFIRMAR.md §41)
OUTLET_OFF = 0.30               # m from an opening: where a duct may blow out


@dataclass
class Pipe:
    """One pipe or duct of a line."""
    system: str
    spec: str                       # the catalogue's key
    points: list                    # [(x, y, z)]
    start: tuple = None             # (a unit's key, its connection's name)
    end: tuple = None
    into: int = None                # the line it runs into (a condensate's into another)


@dataclass
class Line:
    kind: str
    unit: object                    # the key of the indoor unit, of the extractor
    pipes: list = field(default_factory=list)
    length: float = 0.0


def length_of(points):
    return sum(math.dist(a, b) for a, b in zip(points, points[1:]))


def speed(flow, mm=125.0):
    """m/s of so many m³/h in a round duct."""
    return flow / 3600.0 / (math.pi * (mm / 2000.0) ** 2)


# ---------------------------------------------------------------- the ends

def _unit(v):
    v = np.asarray(v, float)
    return v / max(float(np.linalg.norm(v)), 1e-9)


def pair_start(liquid, gas, way):
    """The sp.Start of the two pipes from a wall unit's connections, that look `way` (3D)."""
    a, b = np.asarray(liquid, float), np.asarray(gas, float)
    return sp.Start(tuple((a + b) / 2), tuple(way), tuple(_unit(a - b)), FIRST[PAIR])


@dataclass
class Arrival:
    """How the two pipes get into an outdoor unit: the goals of their middle, and what each does from there."""
    goals: list
    side: tuple                     # out of the unit's side where the connections are
    face: tuple                     # a point of that side
    roof: float = None              # z of the axes on the roof; None: they come down a wall
    back: tuple = None              # from the unit to the wall behind it


def arrival_down(face, side, back, base, wall):
    """An outdoor unit against a wall: `face` the middle of its side (x, y), `side` out of it, `back` towards the wall, `base` its z, `wall` m
    from `face` to the wall's face."""
    face, side, back = (np.asarray(v, float)[:2] for v in (face, side, back))
    at = face + side * sum(ENDS) / 2 + back * (wall - LANES[PAIR][0])
    goal = sp.Goal((float(at[0]), float(at[1]), base + OVER_PORTS), ways=((0.0, 0.0, -1.0),), side=(*map(float, side), 0.0))
    return Arrival([goal], tuple(map(float, side)), tuple(map(float, face)), None, tuple(map(float, back)))


def arrival_on(face, side, back, depth, roof):
    """…or on a roof (`roof`: its z): from behind it or from before it, along the roof. depth: the unit's."""
    face, side, back = (np.asarray(v, float)[:2] for v in (face, side, back))
    z, goals = roof + LANES[PAIR][0], []
    for sign in (1.0, -1.0):
        at = face + side * sum(ENDS) / 2 + back * sign * (depth / 2 + FROM_BACK)
        way = -back * sign
        goals.append(sp.Goal((float(at[0]), float(at[1]), z), ways=((float(way[0]), float(way[1]), 0.0),), side=(*map(float, side), 0.0)))
    return Arrival(goals, tuple(map(float, side)), tuple(map(float, face)), z, tuple(map(float, back)))


def into_unit(line, arrival, port):
    """A refrigerant pipe's points, `line` as it comes to where its unit is, gone on into its connection (x, y, z)."""
    side, back, face = (np.asarray(v, float) for v in (arrival.side, arrival.back, arrival.face))
    end, port = np.asarray(line[-1], float), np.asarray(port, float)
    out = float(np.dot(end[:2] - face, side))
    deep = float(np.dot(port[:2] - face, back))
    foot = face + side * out + back * deep                  # (before its connection, at the pipe's own distance)
    if arrival.roof is None:
        here = [(float(end[0]), float(end[1]), float(port[2])), (float(foot[0]), float(foot[1]), float(port[2]))]
    else:
        here = [(float(foot[0]), float(foot[1]), float(arrival.roof)), (float(foot[0]), float(foot[1]), float(port[2]))]
    return list(line[:-1]) + here + [tuple(map(float, port))]
