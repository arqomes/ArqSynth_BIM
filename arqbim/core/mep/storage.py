"""(0.730) The storage of water (docs/ARQSYNTH_AUTOMEP.md §7-G; the request's §16): how much a building has to keep for the
days it is to live on it, and the tank that holds that — its measures, its least and highest water, what it weighs full,
what it asks for to be used, cleaned and kept.

How many people and how many days are the architect's to say: without them there is no volume. A day's water per person,
when nobody says it, is the program's starting point and is always told as such: 125 l, the middle step of those the
Portuguese regulation gives the public networks (DR 23/95, art. 13: 80 l in the smallest places to 175 l in the largest).
That regulation gives no volume for a building's own tank: it leaves its size, its place and its making to the water company,
which has to allow it (art. 108). The measures are a volume to foresee, not a product: the maker's or the engineer's count.

Pure Python. A tank's frame is an appliance's (core/appliances): x along its width from its left side, y out from its back,
z up from what it stands on (a buried one: from the ground); metres, litres."""

import math
from dataclasses import dataclass

PLACES = ("buried", "outside", "inside", "roof")        # under the ground | on it | in a room | over the building
LITRES = 125.0              # l a person a day, when nobody says it (TO CONFIRM)
LITRES_SAID = (20.0, 500.0)         # …and what may be said
DAYS_MOST = 60.0
RESERVE_MOST = 500000.0             # l
GROWTH_MOST = 200.0                 # %
FILL_HOURS = 8.0            # h: to fill the tank from empty, when nobody says it: the flow the pipe that fills it is for
LIFT_HOURS = 2.0            # h: …when it is a pump that fills it (the program's own rule: TO CONFIRM)
LEAST = 200.0               # l: no tank smaller than this
MOST = 200000.0             # l: …nor larger: that is a work of its own
CELLS_FROM = 3000.0         # l: from here on, two compartments: one is cleaned while the other serves
UPPER_DAYS = 1.0            # of two tanks, the upper one holds this many days at the most (what weighs over the building)
WALL = {"buried": 0.20, "outside": 0.06, "inside": 0.06, "roof": 0.06}          # m: its walls, floor and cover
WATER = {"buried": 1.80, "outside": 1.50, "inside": 1.30, "roof": 1.00}         # m: the most water over the outlet
DEEP = {"buried": 2.50, "outside": 2.00, "inside": 1.50, "roof": 2.00}          # m: the most from back to front, inside
NARROW = 0.60               # m: a compartment is this wide at the least: someone has to get in, or reach the bottom
LONGER = 1.5                # how much wider than deep
FREE = 0.20                 # m over the highest water: the air, the overflow, the inlet over it
DEAD = 0.14                 # m of water under the outlet's reach: what settles stays there
OVER_GROUND = 0.10          # m: a buried one's cover over the ground: no rain runs into it
UPSTAND = (0.70, 0.30)      # m: a buried one's way in: its side, how high over the cover's top it goes… to this over ground
OUTLET_Z = 0.15             # m: the outlet's axis over what it stands on (a buried one's: in its way in, over the ground)
CORNER = 0.20               # m: a pipe's axis from the tank's side
STEP = 0.05                 # m: its measures are rounded up to this
KN = 9.81 / 1000.0          # kN a litre
ACCESS = 0.60               # m to keep free before it and over it


@dataclass(frozen=True)
class Shape:
    """A tank's measures."""
    place: str
    cells: int
    w: float
    d: float
    h: float                # of its body, from its underside to its cover's top
    bottom: float           # z of its underside: 0, or under the ground
    cell: float             # a compartment's inner width
    wall: float
    low: float              # z of the least water that comes out
    top: float              # z of the highest water
    litres: float           # between the two: what it gives
    full: float             # l up to the overflow: what weighs

    @property
    def weight(self):
        """kN of the water in it, full; its own weight is its maker's to say."""
        return self.full * KN

    @property
    def load(self):
        """kN/m² of that water on what it stands on."""
        return self.weight / (self.w * self.d)


def daily(people, litres=0.0):
    """l a day of the building."""
    return float(people) * float(litres or LITRES)


def volume(people, days, litres=0.0, reserve=0.0, growth=0.0):
    """l to keep: the people's water for those days — `growth` % more, to grow into —, and a reserve besides."""
    return daily(people, litres) * float(days) * (1.0 + float(growth) / 100.0) + float(reserve)


def days_of(kept, people, litres=0.0, reserve=0.0):
    """How many days `kept` litres last, the reserve left untouched."""
    a_day = daily(people, litres)
    return max(float(kept) - float(reserve), 0.0) / a_day if a_day else 0.0


def split(total, a_day, reserve=0.0):
    """(the lower tank's litres, the upper one's) of a building with both: over it, a day's water at the most and no more
    than half; the rest — the reserve with it — down below, where it weighs on the ground."""
    upper = min(float(total) / 2.0, UPPER_DAYS * a_day)
    upper = min(max(upper, LEAST), max(float(total) - LEAST, LEAST))
    return max(float(total) - upper, LEAST), upper


def cells_for(litres):
    return 2 if litres >= CELLS_FROM else 1


def _up(value, step=STEP):
    return math.ceil(round(value / step, 6)) * step


def shape(litres, place="outside", cells=None):
    """The Shape of a tank that gives `litres`."""
    litres = min(max(float(litres), LEAST), MOST)
    place = place if place in PLACES else "outside"
    cells = min(max(int(cells or cells_for(litres)), 1), 4)
    wall, cubic = WALL[place], litres / 1000.0
    height = min(WATER[place], max(cubic ** (1.0 / 3.0), 0.60))
    area = cubic / height
    d = min(max(math.sqrt(area / LONGER), NARROW), DEEP[place])
    cell = max(area / (cells * d), NARROW)
    if place == "buried":                               # (its way in stands on each compartment)
        d, cell = max(d, UPSTAND[0]), max(cell, UPSTAND[0])
    d_out, w = _up(d + 2 * wall), _up(cells * cell + (cells + 1) * wall)
    d, cell = d_out - 2 * wall, (w - (cells + 1) * wall) / cells
    water = _up(cubic / (cells * cell * d), 0.01)
    h = wall + DEAD + water + FREE + wall
    bottom = OVER_GROUND - h if place == "buried" else 0.0
    low = bottom + wall + DEAD
    inside = cells * cell * d * 1000.0
    return Shape(place, cells, round(w, 4), round(d_out, 4), round(h, 4), round(bottom, 4), cell, wall, round(low, 4),
                 round(low + water, 4), inside * water, inside * (DEAD + water))


def _middles(s):
    """The middle, along its width, of each compartment."""
    return [s.wall + s.cell / 2 + k * (s.cell + s.wall) for k in range(s.cells)]


def boxes(s):
    """Its body as core/appliances.boxes gives an appliance's: its walls — hollow: a plan or a section that cuts it shows them, its
    compartments and its floor —, its cover, a lid and an air vent to each compartment."""
    top = s.bottom + s.h
    cells = [(middle - s.cell / 2, s.wall, middle + s.cell / 2, s.d - s.wall) for middle in _middles(s)]
    out = [(0.0, 0.0, s.bottom, s.w, s.d, top - s.wall, cells)]
    out += [(x0, y0, s.bottom, x1, y1, s.bottom + s.wall) for x0, y0, x1, y1 in cells]
    out.append((0.0, 0.0, top - s.wall, s.w, s.d, top))
    for middle in _middles(s):
        if s.place == "buried":
            half, up = UPSTAND[0] / 2, UPSTAND[1]
            out.append((middle - half, 0.0, top, middle + half, UPSTAND[0], up))
            out.append((middle - half - 0.03, 0.0, up, middle + half + 0.03, UPSTAND[0] + 0.03, up + 0.04))
            y, foot = s.d - 0.20, top
        else:
            half = min(0.25, s.cell / 2 - 0.02, s.d / 2 - 0.10)
            out.append((middle - half, s.d - 0.10 - 2 * half, top, middle + half, s.d - 0.10, top + 0.05))
            y, foot = 0.12, top
        out.append((middle - 0.03, y - 0.03, foot, middle + 0.03, y + 0.03, foot + 0.25, "round"))
    return out


def ports(s):
    """[(port, (x, y, z), its system)]: the water in over its highest level — it never runs back —, out over what settles."""
    if s.place == "buried":
        middles = _middles(s)
        return [("cold", (middles[0] - 0.20, 0.0, OUTLET_Z), "DOMESTICCOLDWATER"),
                ("outlet", (middles[-1] + 0.20, 0.0, OUTLET_Z), "DOMESTICCOLDWATER")]
    return [("cold", (CORNER, 0.0, round(s.top + FREE / 2, 4)), "DOMESTICCOLDWATER"),
            ("outlet", (s.w - CORNER, 0.0, OUTLET_Z), "DOMESTICCOLDWATER")]


def fill_flow(litres, hours=0.0):
    """l/s: the flow that fills it from empty in those hours."""
    return float(litres) / (float(hours or FILL_HOURS) * 3600.0)


# what a tank asks for, whatever its make: code by code, the words apart (core/mep/texts.py)
_ALWAYS = ("allowed", "potable", "float", "overflow", "purge", "vent", "cover", "valves", "clean")
_THERE = {"buried": ("tight", "drains"), "outside": ("base", "sun"), "inside": ("floor_drain", "structure", "room"),
          "roof": ("structure", "sun", "reach")}


def asks(place, cells=1, litres=0.0, marine=False):
    """What it asks for to be used, reached, cleaned, emptied, aired and protected: codes."""
    out = list(_ALWAYS) + list(_THERE[place])
    if cells == 1 and litres >= CELLS_FROM:
        out.append("cells")
    if marine:
        out.append("salt")
    return out
