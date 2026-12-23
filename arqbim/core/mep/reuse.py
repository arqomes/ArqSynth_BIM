"""(0.743) The rainwater kept to be used again (docs/ARQSYNTH_AUTOMEP.md §7-R; the request's §24): how much a building's garden and paving ask for,
how much of it the roofs give, the buried tank that holds it — its measures, its water's levels, its body — and what its pump is asked to do.

Only what the Portuguese regulation lets a network of non-potable water serve: the watering of gardens and the washing of paving (art. 86.º of DR
23/95). Never a WC, a tap in a room, nor any joint with the drinking water.

How much has to be kept is the architect's to say — how much garden, how much paving, how many days without rain —: what nobody says is the
program's starting point and is told as such. The sums are those of the Portuguese technical specification ETA 0701, as ADAPTIS-01 (University
of Coimbra) has them:

    what the roofs give in a year        Va = C · P · A · e                              (l; P mm a year, A m², C 0.8, e 0.9: the filter)
    what a tank of N days is worth       V = the lesser of 0.0015 · P · A · N and (what is used in a day) · N       (l)
    the whole of the tank                1.2 times V at the least

A monthly balance is what a tank for watering really asks for (the use is all in the dry months): it is told as still to be done.

Pure Python. A tank's frame is an appliance's (core/appliances): x along its width from its left side, y out from its back, z up from the ground
over it; metres, litres."""

import math
from dataclasses import dataclass

from . import pumping, storage
from .. import water_supply as ws

RUN_OFF, FILTER = 0.8, 0.9          # of the rain that falls on a roof, what comes off it; of that, what goes past the filter (ADAPTIS-01)
YEARLY = 0.0015                     # l kept for each mm a year, each m² and each day: 0.8 · 0.9 of a 365th part and a little less (ADAPTIS-01)
DAYS, DAYS_LONG = 30.0, 90.0        # how long it is to last when nobody says it; more than that and the water spoils (ADAPTIS-01)
GARDEN = {"mixed": 3.0, "lawn": 6.0}        # l/m² a day in the summer: 1.5 to 5 a mixed garden, 5 to 7 a lawn (ADAPTIS-01); the middle: TO CONFIRM
WASH = 5.0                          # l/m² of paving each time (ADAPTIS-01)
WASH_EVERY = 7.0                    # days from one washing to the next: TO CONFIRM
WHOLE = 1.2                         # the whole of the tank over what of it is of use (ADAPTIS-01)
LEAST, MOST = 1000.0, 100000.0      # l: no buried tank smaller; larger is a work of its own
WALL, WATER, DEEP = storage.WALL["buried"], storage.WATER["buried"], storage.DEEP["buried"]
DEAD = storage.DEAD                 # m of water under what the pump reaches
AIR = (0.10, 0.20)                  # m from the highest water to the cover: at the least, where there is room for it
UNDER_GROUND = 0.05                 # m: its cover is this much under the ground, at the least
RISER = 0.60                        # m: its way in, a square inside
RISER_WALL = 0.10
LID, PROUD = 0.03, 0.01             # m: the lid of it, and how much it stands over the ground round it
VENT = 0.60                         # m over the ground: its air pipe
CELLS_FROM = 20000.0                # l: from here on, two compartments (a public work of 100 m³ asks for them; so small a one: TO CONFIRM)
IN_CORNER = 0.30                    # m: a pipe's axis from the inner side of a wall
STEP = 0.05
TAP_FLOW = 0.45                     # l/s: a hose tap of 20 mm (annex IV of DR 23/95)
TAP_SIZE = 0.025                    # m: …and the pipe that comes to it
HOSE = 20.0                         # m a hose goes: a tap for every two of them round the house (TO CONFIRM)
TAP_HIGH = 0.60                     # m over the ground: TO CONFIRM
RESIDUAL = 150.0                    # kPa: what a tap is to have, open (art. 87.º: 150 to 300 to be comfortable)
PIPES = (("agua_25", 0.025, 0.020), ("agua_32", 0.032, 0.026), ("agua_40", 0.040, 0.032), ("agua_50", 0.050, 0.0408), ("agua_63", 0.063, 0.0514))
#                                     the catalogue's key, outside, inside (multilayer, as model/water_calc.py has them)
EFFICIENCY = 0.40                   # a small pump's and its motor's, for the order of its power: TO CONFIRM
SIDES = ("back", "front", "left", "right")


# ---------------------------------------------------------------- how much

@dataclass
class Need:
    """What is to be kept, and why."""
    daily: float = 0.0                  # l used in a day of summer
    garden: float = 0.0                 # …of it, by the garden
    wash: float = 0.0                   # …and by the paving
    days: float = DAYS
    days_said: bool = False
    asked: float = 0.0                  # l: daily · days
    yields: float = None                # l the roofs give in a year; None: nobody said how much it rains
    limit: float = None                 # l: what the rain of the place makes worth keeping for those days
    litres: float = 0.0                 # l of use of the tank
    said: bool = False                  # the architect said the litres
    codes: tuple = ()                   # "long" | "rain_limits" | "most" | "least"

    @property
    def lasts(self):
        """Days the tank lasts with no rain; None: nobody said what it is for."""
        return self.litres / self.daily if self.daily > 0 else None


def wanted(place):
    """Whether the place's data ask for the rainwater to be kept."""
    return bool(place.get("reuse_garden") or place.get("reuse_paving") or place.get("reuse_litres"))


def yearly(rain, area):
    """l the roofs give in a year."""
    return RUN_OFF * FILTER * float(rain) * float(area)


def need(place, area):
    """The Need of a place's data (core/mep/context.py) with `area` m² of roof."""
    out, codes = Need(), []
    out.garden = float(place.get("reuse_garden") or 0.0) * GARDEN[place.get("garden_kind") or "mixed"]
    out.wash = float(place.get("reuse_paving") or 0.0) * WASH / WASH_EVERY
    out.daily = out.garden + out.wash
    out.days_said = bool(place.get("reuse_days"))
    out.days = float(place.get("reuse_days") or DAYS)
    out.asked = out.daily * out.days
    if place.get("rain_year"):
        out.yields, out.limit = yearly(place["rain_year"], area), YEARLY * float(place["rain_year"]) * area * out.days
    out.litres = out.asked
    if place.get("reuse_litres"):
        out.litres, out.said = float(place["reuse_litres"]), True
    elif out.limit is not None and out.limit < out.asked - 1e-6:
        out.litres = out.limit
        codes.append("rain_limits")
    if out.litres > MOST:
        out.litres = MOST
        codes.append("most")
    elif out.litres < LEAST:
        out.litres = LEAST
        codes.append("least")
    if out.lasts is not None and out.lasts > DAYS_LONG + 1e-6 and "least" not in codes:
        codes.append("long")
    out.codes = tuple(codes)
    return out


# ---------------------------------------------------------------- the tank

FIRST = {"litres": 5000.0, "under": 0.90, "air": AIR[1], "cells": 1, "turned": False, "inlet": 0.70, "inlet_z": 0.40, "outlet": "front"}


@dataclass(frozen=True)
class Shape:
    """A buried tank's measures: z from the ground over it."""
    cells: int
    turned: bool                        # its compartments are one behind the other, not side by side: it is longer than wide
    w: float
    d: float
    top: float                          # its cover's upper side
    bottom: float                       # its underside
    cell: float                         # a compartment's inner size, along the tank's length…
    deep: float                         # …and across it
    high: float                         # the highest water
    low: float                          # the least the pump reaches
    air: float
    litres: float                       # between the two: what is of use
    whole: float                        # l inside it, up to the cover
    inlet: tuple                        # (x, y, z) of the pipe that fills it, on its back
    outlet: tuple                       # …of the one that goes from its pump
    out_way: tuple                      # (x, y) the way that one leaves it

    @property
    def dug(self):
        """m under the ground."""
        return -self.bottom


def _up(value, step=STEP):
    return math.ceil(round(value / step, 6)) * step


def cells_for(litres):
    return 2 if litres >= CELLS_FROM else 1


def air_for(under):
    """m from the highest water, `under` m under the ground, to the cover: as much as there is room for."""
    return min(max(under - UNDER_GROUND - WALL, AIR[0]), AIR[1])


def shape(data=None, water=WATER):
    """The Shape of a tank: data as FIRST. water: m, the most water in it over what the pump reaches."""
    data = dict(FIRST, **(data or {}))
    litres, cells, air = min(max(float(data["litres"]), LEAST), MOST), min(max(int(data["cells"]), 1), 2), float(data["air"])
    water = min(float(data.get("water") or water), max((litres / 1000.0) ** (1.0 / 3.0), 0.80))
    dead = max(DEAD, (WHOLE - 1.0) * water - air)           # (the whole is 1.2 times what is of use)
    area = litres / 1000.0 / water
    across = min(max(math.sqrt(area / storage.LONGER), RISER + 0.40), DEEP)
    along = max(area / (cells * across), RISER + 0.40)
    short, long = _up(across + 2 * WALL), _up(cells * along + (cells + 1) * WALL)
    across, along = short - 2 * WALL, (long - (cells + 1) * WALL) / cells
    water = _up(litres / 1000.0 / (cells * along * across), 0.001)
    high = -float(data["under"])
    top, low = high + air + WALL, high - water
    bottom = low - dead - WALL
    turned = bool(data["turned"])
    w, d = (short, long) if turned else (long, short)
    x = min(max(float(data["inlet"]), WALL + IN_CORNER), w - WALL - IN_CORNER)
    z_in = high - float(data["inlet_z"])
    z_out = high + air / 2
    middle = {"back": (w / 2, 0.0, (0.0, -1.0)), "front": (w / 2, d, (0.0, 1.0)), "left": (0.0, d / 2, (-1.0, 0.0)), "right": (w, d / 2, (1.0, 0.0))}
    side = data["outlet"] if data["outlet"] in middle else "front"
    ox, oy, way = middle[side]
    if side == "back":                                      # (as far from the pipe that comes in as it may be)
        ox = WALL + IN_CORNER if x > w / 2 else w - WALL - IN_CORNER
    inside = cells * along * across * 1000.0
    return Shape(cells, turned, round(w, 4), round(d, 4), round(top, 4), round(bottom, 4), along, across, round(high, 4), round(low, 4), air,
                 inside * water, inside * (dead + water + air), (round(x, 4), 0.0, round(z_in, 4)), (round(ox, 4), round(oy, 4), round(z_out, 4)), way)


def _cells(s):
    """[(x0, y0, x1, y1)] inside of each compartment."""
    out = []
    for k in range(s.cells):
        a = WALL + k * (s.cell + WALL)
        out.append((WALL, a, WALL + s.deep, a + s.cell) if s.turned else (a, WALL, a + s.cell, WALL + s.deep))
    return out


def boxes(data=None):
    """Its body as core/appliances.boxes gives an appliance's: hollow walls, floor and cover — a plan or a section that cuts it shows them —, a way in
    to each compartment, up to the ground, with its lid, and an air pipe."""
    s = shape(data)
    cells, half = _cells(s), RISER / 2
    under = s.top - WALL
    ways = [((x0 + x1) / 2, (y0 + y1) / 2) for x0, y0, x1, y1 in cells]
    holes = [(x - half, y - half, x + half, y + half) for x, y in ways]
    out = [(0.0, 0.0, s.bottom, s.w, s.d, under, cells)]
    out += [(x0, y0, s.bottom, x1, y1, s.bottom + WALL) for x0, y0, x1, y1 in cells]
    out.append((0.0, 0.0, under, s.w, s.d, s.top, holes))
    for (x, y), hole, (x0, y0, x1, y1) in zip(ways, holes, cells):
        wall = half + RISER_WALL
        out.append((x - wall, y - wall, s.top, x + wall, y + wall, PROUD, [hole]))
        out.append((x - wall + 0.02, y - wall + 0.02, PROUD, x + wall - 0.02, y + wall - 0.02, PROUD + LID))
        vx, vy = (x, y1 - 0.12) if y1 - y0 > x1 - x0 else (x1 - 0.12, y)
        out.append((vx - 0.04, vy - 0.04, s.top, vx + 0.04, vy + 0.04, VENT, "round"))
        out.append((vx - 0.07, vy - 0.07, VENT, vx + 0.07, vy + 0.07, VENT + 0.05, "round"))
    return out


def ports(data=None):
    """[(port, (x, y, z), its system, the way out of the tank there (x, y))]."""
    s = shape(data)
    return [("rain", s.inlet, "RAINWATER", (0.0, -1.0)), ("outlet", s.outlet, "WATERSUPPLY", s.out_way)]


# ---------------------------------------------------------------- the network that is not of drinking water

def taps_for(perimeter):
    """How many taps for a hose of HOSE m to go all round a house."""
    return max(int(math.ceil(perimeter / (2 * HOSE) - 1e-6)), 1)


def flow_for(taps, flow=TAP_FLOW):
    """l/s in a pipe that serves this many taps: the regulation's curve (annex V), and no less than one of them asks for."""
    return max(flow, ws.design_flow(taps * flow)) if taps else 0.0


def size_for(taps):
    """(the catalogue's key, outside, inside) of the thinnest pipe the water of this many taps goes through at V_MAX or less."""
    q = flow_for(taps)
    return next((p for p in PIPES if ws.velocity(q, p[2]) <= ws.V_MAX + 1e-9), PIPES[-1])


def losses(lengths, category="plastic"):
    """m of water lost along [(m, inside diameter, taps it serves)], its bends and tees too (a fifth more)."""
    return ws.FITTINGS * sum(long * ws.head_loss(ws.velocity(flow_for(n), inner), inner, category) for long, inner, n in lengths)


def pump_for(taps, rise, lost):
    """What the pump in the tank is asked to do (pumping.Asked): `rise` m from the least water to the highest tap, `lost` m in the pipes."""
    head = rise + RESIDUAL / pumping.G + lost
    return pumping.Asked(flow_for(taps), head, rise + RESIDUAL / pumping.G, 0.0)
