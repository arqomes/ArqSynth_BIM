"""(0.723) The water and drainage of a whole building laid out (docs/ARQSYNTH_AUTOMEP.md, step 2): the stacks, shared by
the storeys, where the rooms with fixtures stand one over another; the cold water from where it comes in to every room,
the hot from what heats it; the collectors from the stacks' feet to where the building discharges.

Pure placement, from the rooms, their fixtures and what stands in the way; model/mep_water.py makes the pipes with the
services the program already had, and connects each fixture with them. Nothing here is sized. What is not known — where
the water comes in, where the drains go, what heats the water — is not made up: that part is left out and said."""

import math
from dataclasses import dataclass, field, replace

import numpy as np
from shapely.geometry import LineString, Point, Polygon

from . import routes as rt
from . import zones as zn
from .sewer import Cover, EARTH, Site, lines_of, spots

STACK_IN = 0.15             # m: a stack's axis from each wall of its corner
COLD_IN, HOT_IN = 0.10, 0.16        # m: the water pipes' axes from the wall
COLD_Z, HOT_Z = 2.40, 2.50  # m over the storey: under a usual ceiling's void, over the doors
UNDER_NEXT = 0.45           # m: …and at least this under the next storey's level
CORNER = 0.32               # m: a room's pipe ends this far from the corner (a stack may stand in it)
PAST = 0.20                 # m: …and goes this far past the last fixture on it (room for its tee)
SHORTEST = 0.60             # m: a room's pipe is this long at the least
SHARE = 0.60                # m: a stack this near a room (behind its wall) serves it too
ON_A_LINE, BESIDE, TURNED = 3.0, 0.055, 1.0    # (0.746) m: what an upright pipe in a courette costs for each pipe along a wall it would stand on
#                                                (0.747: this just beside it); how near that
                            # is; what it costs to be beside the middle of its rooms' pipes, not at an end of them
THROUGH, LEVEL_BY, NEXT_TO = 0.04, 0.03, 0.06       # (0.749) m: two pipes with their axes nearer than this go through one another; …of as many heights;
#                             this near where one leaves the other they are one
TAPS = 0.50, 1.10           # (0.749) m over the floor: the taps are between these
BEFORE = 0.09               # (0.749) m: …and not this near, along the wall, the taps of a fixture it goes up past
TRIES = 10                  # (0.749) …so many layouts are tried, each with what went through another in it somewhere else
SHUNNED = 1.5               # …an upright pipe where one did is worse than any one thing wrong
BY_WALL = 0.07              # (0.749) m: a pipe's end keeps this far from the wall it goes towards
FURTHER = 0.40              # (0.749) m: an upright pipe may stand this far past the end of a room's, on its line
AHEAD = 0.20                # (0.748) m: a pipe that goes straight on past an upright one is joined this far past it (room for its tee)
OWN_ROOM, PAST_ROOM, END_ROOM = 0.165, 0.05, 0.165      # (0.747) m: two tees nearer than this do not go in one pipe; a pipe leaving another this near one that comes down goes into it
BRANCH_BY = 0.08            # (0.746) m: …and how near the axis of a branch of the drains, going to its stack
ON_LINE, ON_BRANCH, INTO = 0.04, 0.05, 4.0      # (0.747) m: nearer than this to a pipe's axis, to a branch's (a WC's: BRANCH_BY), it goes into it: so many times dearer
REACH = 6.0                 # m: …when no farther from its WC than this
NEW_STACK = 2.0             # m: a stack more is worth this much more branch
OVER_ROOM = 3.0             # …and each metre of branch out into the room, away from the fixtures' wall, this many
AT_WALL = 0.40              # m: a stack this near the fixtures' wall has its branches along it
BY_DOOR = 8.0               # m: …and a branch that would go through a door costs this much more
SNAP = 0.12                 # m: a pipe's end this near a riser starts at it
NEAR = 0.60                 # m: …this near, it is joined to it straight
FOOT = 0.60                 # m: a stack's foot under the lowest floor (room for a floor drain's branch over its elbow, 0.737)
SLOPE = 0.02                # a collector falls this much (ifc/branches.DRAIN_SLOPE)
WALL_REACH = 0.35           # m: a stack this near a wall can be boxed in beside it
MIN_WATER, MIN_DRAIN = 0.12, 0.30   # m: the shortest straight run between two bends
CHAMBERS = 1.55             # m: (0.731) …and the buried ones' where there is room: each bend has its own chamber
WIDE = 1.25                 # m: the widest a chamber of ours is to be, and what one costs, in metres of pipe: for being there, for
CHAMBER_WORTH, WIDE_WORTH = 2.0, 12.0       # each metre it is wider (TO CONFIRM)
ABOUT = 1.5                 # m: …and a way with longer runs than it needs may be this much dearer than the usual one
GOOD_ENOUGH = 10.0          # m: a layout with good chambers this much dearer than the pipes of the first alone is looked no farther than
DRAIN_TEE = 0.35            # m: a collector's tee this far from its bends and other tees
# (0.731) the ways the buried pipes are grown: [(the least length of each run, what a tee asks for)], the first that finds one
GROWN = (((MIN_DRAIN, DRAIN_TEE),), ((CHAMBERS, DRAIN_TEE), (MIN_DRAIN, DRAIN_TEE)),
         ((CHAMBERS, CHAMBERS), (CHAMBERS, DRAIN_TEE), (MIN_DRAIN, DRAIN_TEE)), ((MIN_DRAIN, CHAMBERS), (MIN_DRAIN, DRAIN_TEE)))
UPRIGHT = 0.05              # m: …and a hot pipe's axis this far from a cold riser's
STACK_BOX = 0.10            # m: a water pipe's axis stays this far from a stack's
LIVING = ("quarto", "estar", "refeicoes", "escritorio", "sala_aula", "internamento", "consulta", "reunioes", "camarata")
DRAINS = ("sewage", "waste")
# (0.729) what a metre of water pipe costs where it goes, and a bend, against a metre of it (core/mep/routes): by the way a
# layout is asked to choose. A load-bearing wall, a beam and a stair are never cheaper than usual: that is no preference
PRICES = {
    "usual": {"partition": 4.0, "bearing": 14.0, "beam": 10.0, "stair": 6.0, "outside": 3.0, "core": 0.6, "living": 1.0,
              "bend": rt.BEND},
    "short": {"partition": 1.0, "bearing": 14.0, "beam": 10.0, "stair": 6.0, "outside": 3.0, "core": 0.0, "living": 0.0,
              "bend": 0.5},
    "walls": {"partition": 20.0, "bearing": 40.0, "beam": 14.0, "stair": 6.0, "outside": 3.0, "core": 0.3, "living": 0.5,
              "bend": 2.0},
    "away": {"partition": 4.0, "bearing": 14.0, "beam": 10.0, "stair": 6.0, "outside": 3.0, "core": 2.0, "living": 6.0,
             "bend": rt.BEND},
    # (0.736) the gas (core/mep/gas.py): along the walls where it is seen, never inside them, better not through a bedroom
    "gas": {"partition": 16.0, "bearing": 30.0, "beam": 14.0, "stair": 6.0, "outside": 3.0, "core": 0.0, "living": 1.0,
            "bend": rt.BEND},
}


@dataclass(frozen=True)
class Choice:
    """(0.729) How a layout is organised: what the alternatives of core/mep/options.py differ in."""
    stacks: str = ""                    # "": rooms on the two sides of a wall share one | "own": only rooms one over another
    ways: str = ""                      # "": PRICES["usual"] | "short" | "walls": few walls gone through | "away": from the
    #                                     bedrooms and living rooms


USUAL = Choice()


@dataclass
class Fixture:
    id: str
    at: tuple                           # its back's middle, in plan
    out: tuple                          # the way it faces
    systems: frozenset = frozenset()    # what it still has to be joined to
    kind: str = ""
    heats: bool = False                 # the hot water comes from it
    asks: frozenset = None              # all it has connections for, joined or not (None: what it still has to be)
    ends: dict = field(default_factory=dict, compare=False)     # (0.747) {"cold", "hot": where that water comes to it, in plan}, when it is known

    @property
    def drained(self):
        return (self.systems if self.asks is None else self.asks) & set(DRAINS)


@dataclass
class Room:
    id: str
    name: str
    storey: int
    outline: list
    use: str = "outro"
    fixtures: list = field(default_factory=list)


@dataclass
class Level:
    key: str
    z: float
    height: float = 3.0                 # to the next storey's level
    water: rt.Storey = field(default_factory=rt.Storey)         # what a water pipe finds under its ceiling
    solids: list = field(default_factory=list)  # [(polygon, cost)]: what a stack should not go through
    doors: list = field(default_factory=list)   # [polygon]: openings down to the floor, where no drain can pass
    zones: list = field(default_factory=list)   # (0.729) [(polygon, its kind in PRICES)]: priced into `water` by the Choice
    tech: tuple = ()                            # (0.746) (zones.Zone, …) of the whole building: the same in every storey


@dataclass
class Stack:
    at: tuple
    system: str                         # "sewage" (a WC on it) | "waste"
    top: int                            # the highest storey it serves
    rooms: list = field(default_factory=list)
    through: list = field(default_factory=list)     # rooms it goes through, down or up to the roof, and does not serve
    shaft: str = ""                     # (0.746) the courette (zones.Zone.id) it goes in


@dataclass
class Run:
    """A pipe laid in one go: water, from where it comes to where it goes; a drain, from the stack down."""
    system: str
    points: list                        # [(x, y, z)]
    start: tuple = ("open",)            # ("open",) | ("join", run) at its end | ("tee", run) on it at points[0] |
    #                                     (0.747) ("fork", run) at its end, where another goes up from: a tee, this one down |
    #                                     (0.748) ("head", run) at its start, the other way (the run the hot water begins in) |
    #                                     (0.730) ("port", id, name): a tank's or a pump's connection
    storey: int = 0
    rooms: list = field(default_factory=list)       # whose fixtures it is there for
    kind: str = "main"                  # "entry" | "main" | "riser" | "collector" | "feed" (0.730: core/mep/supply) |
    #                                     "link" (0.731: from the last chamber to the public network)
    into: int = None                    # a collector's: the one it ends on (None: it goes out of the building)
    to: tuple = None                    # (0.730) ("port", id, name) a feed ends at


@dataclass
class Own:
    """A pipe that is there and stays, a network may go on from: in a storey, at the height of its pipes."""
    system: str
    storey: int
    a: tuple
    b: tuple
    key: object = None                  # whatever the caller tells it by


@dataclass
class Plan:
    stacks: list = field(default_factory=list)
    runs: list = field(default_factory=list)
    stack_of: dict = field(default_factory=dict)    # room id -> its stack's index
    notes: list = field(default_factory=list)       # [(code, {…})]
    discharge_z: float = None           # the collector's height where it leaves
    discharge: dict = None              # (0.731) …where that is, of those it was given ({"at", "link"})
    ends_z: float = None                # …and where what is drawn of the drains ends: at the link's end, if there is one


def _ccw(outline):
    pts = [np.array(p[:2], float) for p in outline]
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1])) / 2
    return pts if area >= 0 else pts[::-1]


def _sides(outline):
    """[(start, direction, length, inward normal)] of a room, its sides in line taken as one."""
    pts = _ccw(outline)
    keep = []
    for k, p in enumerate(pts):
        a, b = p - pts[k - 1], pts[(k + 1) % len(pts)] - p
        la, lb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
        if la > 1e-6 and lb > 1e-6 and abs(a[0] * b[1] - a[1] * b[0]) / (la * lb) > 1e-3:
            keep.append(p)
    out = []
    for p, q in zip(keep, keep[1:] + keep[:1]):
        length = float(np.linalg.norm(q - p))
        d = (q - p) / length
        out.append((p, d, length, np.array((-d[1], d[0]))))
    return out


# ---------------------------------------------------------------- a room's own pipes

def _taps(f):
    """(0.749) Where along its wall a fixture takes its water: its back's middle — or, when its taps are at one end of it (a bath's), between them."""
    if not f.ends:
        return f.at
    at = tuple(sum(p[k] for p in f.ends.values()) / len(f.ends) for k in (0, 1))
    return at if math.dist(at, f.at[:2]) > PAST else f.at


def main_line(outline, fixtures, inset, corner=CORNER):
    """(the pipe along the walls the fixtures are against — [(x, y)] —, the corners of the room it goes round), or
    (None, []) for a room with no wall long enough. Of the two ways round, the one that leaves out the longest stretch
    with no fixture."""
    sides = _sides(outline)
    if not sides or not fixtures:
        return None, []
    ends = np.cumsum([0.0] + [s[2] for s in sides])
    around, marks = float(ends[-1]), []
    for f in fixtures:
        p, out = np.asarray(_taps(f), float), np.asarray(f.out, float)
        best = None
        for k, (a, d, length, n) in enumerate(sides):
            s = min(max(float(np.dot(p - a, d)), 0.0), length)
            gap = float(np.linalg.norm(a + d * s - p)) + (0.0 if float(np.dot(n, out)) > 0.7 else 0.5)
            if best is None or gap < best[0] - 1e-9:
                best = (gap, k, s)
        marks.append((float(ends[best[1]]) + best[2], best[1], best[2]))
    marks.sort()
    gaps = [((marks[(k + 1) % len(marks)][0] - m[0]) % around if len(marks) > 1 else around, -k)
            for k, m in enumerate(marks)]
    widest = -max(gaps)[1]
    first, last = marks[(widest + 1) % len(marks)], marks[widest]

    def clamp(k, s):
        length = sides[k][2]
        return min(max(s, min(corner, length / 2)), max(length - corner, length / 2))
    s0, s1 = clamp(first[1], first[2] - PAST), clamp(last[1], last[2] + PAST)
    chain = [first[1]]
    while chain[-1] != last[1]:
        chain.append((chain[-1] + 1) % len(sides))
    if len(chain) == 1 and s1 < s0:                 # (all round, but for a stretch of one wall: never — one wall then)
        s0, s1 = min(s0, s1), max(s0, s1)
    if len(chain) == 1 and s1 - s0 < SHORTEST:
        middle = (s0 + s1) / 2
        s0, s1 = clamp(chain[0], middle - SHORTEST / 2), clamp(chain[0], middle + SHORTEST / 2)
        if s1 - s0 < 2 * rt.TEE_ROOM:               # (0.749: cut short by one corner, it grows the other way)
            s1 = clamp(chain[0], s0 + SHORTEST)
            s0 = clamp(chain[0], s1 - SHORTEST)
        if s1 - s0 < 2 * rt.TEE_ROOM:
            return None, []

    def on(k, s):
        a, d, _length, n = sides[k]
        return a + d * s + n * inset
    points, corners = [on(chain[0], s0)], []
    for k, k2 in zip(chain, chain[1:]):             # (the corner of the two walls' lines, each moved in)
        (a, d, length, n), (a2, d2, _l2, n2) = sides[k], sides[k2]
        p, q = a + n * inset, a2 + n2 * inset
        cross = d[0] * d2[1] - d[1] * d2[0]
        points.append(p + d * (((q - p)[0] * d2[1] - (q - p)[1] * d2[0]) / cross))
        corners.append(a + d * length)
    points.append(on(chain[-1], s1))
    clean = [points[0]]
    for p in points[1:]:
        if float(np.linalg.norm(p - clean[-1])) >= MIN_WATER:
            clean.append(p)
    return ([tuple(map(float, p)) for p in clean], corners) if len(clean) > 1 else (None, [])


def past_the_taps(line, system, fixtures, outline, storey=None):
    """(0.749) A room's pipe made longer at an end where a fixture has both its waters, this one's the nearer to the corner, and its tee would be on the
    near side of the other one: that would have to go through it. As it was when it has room, or there is something in the way."""
    line = [tuple(p) for p in line]
    walls = Polygon(outline).exterior
    for last in (False, True):
        a, b = (np.asarray(v, float) for v in ((line[-2], line[-1]) if last else (line[1], line[0])))
        way = (b - a) / max(float(np.linalg.norm(b - a)), 1e-9)
        end, to, least = float(np.dot(b, way)), None, 0.0
        for f in fixtures:
            if not {"cold", "hot"} <= set(f.ends) or math.dist(_foot(f.ends[system], [a, b]), f.ends[system]) > AT_WALL:
                continue
            mine, other = (float(np.dot(np.asarray(f.ends[s], float), way)) for s in (system, "hot" if system == "cold" else "cold"))
            if mine > other and end - END_ROOM < other + PAST_ROOM:
                to, least = max(to or 0.0, mine + END_ROOM - end), max(least, other + PAST_ROOM + END_ROOM - end)
        if to is None:
            continue
        there = LineString([b, b + way * (to + BY_WALL)]).intersection(walls)
        to = min(to, there.distance(Point(b)) - BY_WALL) if not there.is_empty else to      # (right over it, or as near to that as the wall lets it)
        p = tuple(map(float, b + way * to))
        if to < least - 1e-6 or storey is not None and rt_blocked(b, p, storey):
            continue
        line = line[:-1] + [p] if last else [p] + line[1:]
    return line


# ---------------------------------------------------------------- the stacks

def _corner_spots(outline):
    """[(the spot of a stack in this corner (2,), the corner)] for each corner of a room that is not a nose into it."""
    sides, out = _sides(outline), []
    for k, (a, d, _length, n) in enumerate(sides):
        _a0, d0, _l0, n0 = sides[k - 1]
        if d0[0] * d[1] - d0[1] * d[0] > 0.3:       # (turning in: a true corner)
            out.append((a + (n0 + n) * STACK_IN, a))
    return out


def _all_the_way(at, storey, rooms, polygons, levels):
    """What a stack at `at` costs on its way down from `storey` and, for its air, up over the roof: a room with fixtures
    under it helps, the middle of a room, a bedroom, the open air under it and a beam do not."""
    price, here = 0.0, Point(float(at[0]), float(at[1]))
    for polygon, cost in levels[storey].solids:
        if polygon.contains(here):
            price += cost
    for j in (j for j in range(len(levels)) if j != storey):
        under = [r for r in rooms if r.storey == j]
        for polygon, cost in levels[j].solids:
            if polygon.contains(here):
                price += cost
        if not under:
            continue
        inside = next((r for r in under if polygons[r.id].contains(here)), None)
        if inside is None:
            near = min(polygons[r.id].distance(here) for r in under)
            price += 0.5 if near <= WALL_REACH else 6.0 if j < storey else 0.0          # (above: over a roof)
        elif any(f.drained for f in inside.fixtures):
            price -= 1.5
        else:
            price += 1.0 + (1.0 if inside.use in LIVING else 0.0)
            if polygons[inside.id].exterior.distance(here) > WALL_REACH:
                price += 3.0
    return price


def _drained(room, every=False):
    return [f for f in room.fixtures if (f.drained if every else f.systems & set(DRAINS))]


def _branches_cost(at, fixtures, level):
    """What a stack here costs for the branches that would leave the wall their fixtures are on, over the room, or go
    through a door."""
    out = [max(float(np.dot(np.asarray(at, float) - np.asarray(f.at, float), np.asarray(f.out, float))) - AT_WALL, 0.0)
           for f in fixtures]
    ways = [LineString([f.at, at]) for f in fixtures if math.dist(f.at, at) > 1e-6]
    doors = sum(any(door.intersects(way) for door in level.doors) for way in ways)
    return (OVER_ROOM * sum(out) + BY_DOOR * doors) / len(out)


def _neat(at, angle):
    """(0.746) A place to the tenth of a millimetre in the building's own axes: the pipe out of it is then on one line with it, not a hair to a side."""
    if at is None:
        return None
    c, s = math.cos(angle), math.sin(angle)
    x, y = round(at[0] * c + at[1] * s, 4), round(at[1] * c - at[0] * s, 4)
    return x * c - y * s, x * s + y * c


def _wall_pipes(rooms):
    """(0.746) [LineString] where the cold and the hot water run, or will run, along the walls of these rooms: a stack in a courette keeps off them."""
    lines = [main_line(r.outline, [f for f in r.fixtures if system in (f.asks or f.systems)], inset)[0]
             for r in rooms for system, inset in (("cold", COLD_IN), ("hot", HOT_IN))]
    return [LineString(line) for line in lines if line is not None and len(line) > 1]


def _in_shaft(out, room, near, fixtures, levels, own, polygons, pipes=()):
    """(0.746) (the courette, where in it, its place among the stacks there are or None) a room's drains go to: the nearest its branches can get
    to for no more than SHAFT_WORTH over `own`, what the room's own corner costs; None: there is none. A room of the lowest storey goes to the one of
    those over it, when it is by it or they go there: alone it needs none."""
    best, plan = None, polygons[room.id]
    for zone in zn.shafts(levels[0].tech, "drains", levels[0].z, levels[room.storey].z + 2.0):
        k = next((k for k, s in enumerate(out) if s.shaft == zone.id), None)
        by = [p for p in pipes if p.distance(zone.polygon) < STACK_BOX]

        def price(p):                               # (what it goes through; the water along the walls: on it, or as far as it can be)
            far = [q.distance(Point(p)) for q in by]
            return _in_the_way(p, levels, range(len(levels))) + ON_A_LINE * sum(2.0 - d / STACK_BOX for d in far if d < STACK_BOX - 1e-6)
        at = out[k].at if k is not None else _neat(zn.slot(zone, "drains", near, (), price), levels[0].water.angle)
        if at is None or math.dist(at, near) > zn.SHAFT_FAR or not room.storey and (
                k is None or zone.polygon.distance(plan) > SHARE and not any(
                    plan.intersection(polygons[r]).area > 0.5 * min(plan.area, polygons[r].area) for r in out[k].rooms)):
            continue
        worth = math.dist(at, near) + _branches_cost(at, fixtures, levels[room.storey])
        if worth <= own + zn.SHAFT_WORTH and (best is None or worth < best[0] - 1e-9):
            best = (worth, zone, at, k)
    return None if best is None else best[1:]


def stacks(rooms, levels, every=False, choice=USUAL):
    """([Stack], {room id: the index of its stack}): from the highest storey down, each room with drains takes the stack
    that already comes down in it or behind its wall (not behind it, when the Choice is of its own), else a new one in its
    best corner. every: for the drains that are joined already too — which rooms stand one over another, whatever is there
    to be made. (0.746) A courette near it comes before both: one stack in it for all the rooms it serves."""
    levels = zn.for_levels(levels, levels[0].tech, "drains", (COLD_Z, COLD_Z)) if levels and levels[0].tech else levels
    polygons = {r.id: Polygon(r.outline) for r in rooms}
    out, of = [], {}
    pipes = _wall_pipes(rooms) if levels and any(z.shaft for z in levels[0].tech) else []
    for room in sorted((r for r in rooms if _drained(r, every)), key=lambda r: (-r.storey, -round(Polygon(r.outline).area, 3),
                                                                                   _where(r), r.id)):
        fixtures = _drained(room, every)
        reference = next((f for f in fixtures if "sewage" in (f.drained if every else f.systems)), fixtures[0])
        near = np.asarray(reference.at, float)
        reach = polygons[room.id].buffer(0.0 if choice.stacks == "own" else SHARE)
        shared = [(float(np.linalg.norm(np.asarray(s.at) - near)), k) for k, s in enumerate(out)
                  if reach.contains(Point(s.at)) and _blocked(s.at, levels[room.storey]) is False]
        level = levels[room.storey]
        shared = min(((d + _branches_cost(out[k].at, fixtures, level), k) for d, k in shared if d <= REACH), default=None)
        _line, corners = main_line(room.outline, room.fixtures, COLD_IN)
        best = None
        for i, (spot, corner) in enumerate(_corner_spots(room.outline)):
            own = float(np.linalg.norm(spot - near)) + _branches_cost(spot, fixtures, level)
            price = own + _all_the_way(spot, room.storey, rooms, polygons, levels)
            if any(float(np.linalg.norm(corner - c)) < 1e-6 for c in corners):
                price += 2.0                        # (the water pipe turns in that corner)
            if best is None or price < best[0] - 1e-9:
                best = (price, i, spot, own)
        there = _in_shaft(out, room, near, fixtures, levels, best[3] if best is not None else math.inf, polygons, pipes) if level.tech else None
        if there is not None:
            zone, at, k = there
            if k is None:
                out.append(Stack(at, "waste", room.storey, shaft=zone.id))
                k = len(out) - 1
        elif shared is not None and (best is None or shared[0] <= best[3] + NEW_STACK + 1e-9):
            k = shared[1]
        elif best is not None:
            out.append(Stack(tuple(map(float, best[2])), "waste", room.storey))
            k = len(out) - 1
        else:
            continue
        out[k].rooms.append(room.id)
        of[room.id] = k
        if any("sewage" in f.systems for f in fixtures):
            out[k].system = "sewage"
    for s in out:
        s.through = [r.id for r in rooms if r.id not in s.rooms and not s.shaft and polygons[r.id].contains(Point(s.at))]
    return out, of


def _blocked(at, level):
    here = Point(float(at[0]), float(at[1]))
    return any(cost >= rt.FORBIDDEN and polygon.contains(here) for polygon, cost in level.solids)


# ---------------------------------------------------------------- the water

class _Water:
    """One system's tree being laid (cold, or the hot of one heater)."""

    def __init__(self, plan, system, levels, inset, height, own=(), bend=rt.BEND, shun=()):
        self.plan, self.system, self.levels, self.inset, self.height = plan, system, levels, inset, height
        self.bend = bend
        self.shun = shun                            # (0.749) [(system, (x, y))] where no upright pipe is to stand
        self.laid = {}                              # storey -> [rt.Laid], their key the run's index
        self.of = {}                                # a riser's index -> the runs that leave it
        self.rooms = {}                             # storey -> [(room id, the pieces of its pipe, its fixtures' places)]
        self.taken = {}                             # (0.747) room id -> [(a place on its pipe, how near it nothing else can leave it)]
        self.led = {}                               # (0.746) storey -> [pieces] of the pipe on its way to where it must go through: nothing leaves it
        self.stands = {}                            # (0.748) a run's index -> the upright pipe that goes on from its end
        for pipe in own:                            # (what is there already: it goes on from it)
            if pipe.system == system:
                self.laid.setdefault(pipe.storey, []).append(rt.Laid(tuple(pipe.a), tuple(pipe.b), [], ("own", pipe.key)))

    def z(self, storey):
        level = self.levels[storey]
        return level.z + min(self.height, max(level.height, 2.0) - UNDER_NEXT + (self.height - COLD_Z))

    def longer(self, room, line, lines):
        """(0.749) A room's pipe made longer at one of its ends."""
        lines[room.id] = [tuple(p) for p in line]
        self.rooms[room.storey] = [(name, list(zip(line, line[1:])) if name == room.id else pieces, places) for name, pieces, places in self.rooms[room.storey]]

    def add(self, points, storey, start, rooms=(), kind="main", heights=None):
        z = self.z(storey)
        at = [(float(p[0]), float(p[1]), z if heights is None else heights[k]) for k, p in enumerate(points)]
        self.plan.runs.append(Run(self.system, at, start, storey, list(rooms), kind))
        index = len(self.plan.runs) - 1
        if start[0] == "tee":
            for run in self.laid.get(storey, ()):
                if run.key == start[1] and _on(run, points[0]):
                    run.tees.append(tuple(points[0]))
        drops = [p for name, _pieces, places in self.rooms.get(storey, ()) if name in rooms for p in places]
        taken = [p for name in rooms for p in self.taken.get(name, ())]
        for a, b in zip(at, at[1:]):
            if math.dist(a[:2], b[:2]) > 1e-6:
                self.laid.setdefault(storey, []).append(rt.Laid(a[:2], b[:2], [], index, drops, taken))
        if kind == "main" and math.dist(at[-1][:2], at[-2][:2]) > 1e-6:
            self.laid[storey][-1].ahead["b"] = MIN_WATER, True                  # (0.748: another may go on from its end)
        return index

    def piece(self, index, first=False):
        """(0.748) The last (or the first) piece of a run laid on a storey, or None: nothing leaves that one (`led`)."""
        mine = [r for r in self.laid.get(self.plan.runs[index].storey, ()) if r.key == index]
        return mine[0 if first else -1] if mine else None

    def stand(self, index, riser, ways=1, shaft=None):
        """(0.748) An upright pipe goes on from the end of a run: another may still go straight on past it — not when it goes up and down (there is no
        tee for four), nor out of a courette."""
        piece = self.piece(index) if self.plan.runs[index].kind == "main" else None
        if piece is None:
            return
        self.stands[index] = riser
        if ways == 1 and shaft is None:
            piece.ahead["b"] = AHEAD + MIN_WATER, False
        else:
            piece.ahead.pop("b", None)

    def leave(self, start, points, grows=True):
        """(0.748) What leaves (`start`: ("tee" | "join" | "head", a run)) begins at points[0]: where it does, the run it goes on from made ready for
        it — longer (grows), when an upright pipe goes on from its end: that one leaves it by a tee."""
        kind, index = start
        if kind not in ("join", "head") or not isinstance(index, int) or self.plan.runs[index].kind != "main":
            return points
        piece, side = self.piece(index, kind == "head"), "a" if kind == "head" else "b"
        if piece is None or side not in piece.ahead:
            return points
        del piece.ahead[side]
        if kind == "join" and index in self.stands and grows:
            run, way = self.plan.runs[index], np.asarray(points[1], float) - np.asarray(points[0], float)
            at = tuple(map(float, np.asarray(points[0], float) + way / float(np.linalg.norm(way)) * AHEAD))
            piece.tees.append(tuple(piece.b))
            run.points[-1], piece.b = (*at, run.points[-1][2]), at
            self.plan.runs[self.stands.pop(index)].start = ("tee", index)
            return [at] + list(points[1:])
        return points

    def others(self, storey, room=None):
        """What is, or will be, along the walls of this storey, but for one room's own: a way may cross it, not lie on
        it."""
        return [piece for name, pieces, _places in self.rooms.get(storey, ()) if name != room for piece in pieces] + self.led.get(storey, [])

    def reach(self, options, storey, start=None, start_way=None, taken=(), start_shut=None):
        """The cheapest way to one of the lines `options` ([[(2,)…]]): (its points and the line's after it, how it leaves what is laid —
        ("tee" | "join" | "head", the run) or None —, which of the options), or None."""
        best = None
        for n, line in enumerate(options):
            onward = np.asarray(line[1], float) - np.asarray(line[0], float) if len(line) > 1 else None
            if onward is not None:
                onward = onward / float(np.linalg.norm(onward))
            others = [s for s in taken if not (len(line) > 1 and _same(s, line))]
            found = rt.way(self.levels[storey].water, line[0], self.laid.get(storey, ()) if start is None else (),
                           start, start_way, onward, MIN_WATER, others, bend=self.bend, start_shut=start_shut)
            if found is not None and len(line) > 1 and not LineString(list(found.points) + [tuple(p) for p in line[1:]]).is_simple:
                # (0.746: it would go through its own room's pipe to get to where that begins: round it, when there is a way)
                round_it = rt.way(self.levels[storey].water, line[0], self.laid.get(storey, ()) if start is None else (), start, start_way, onward,
                                  MIN_WATER, others + list(zip(line, line[1:])), bend=self.bend, start_shut=start_shut)
                found = round_it if round_it is not None and round_it.cost < rt.FORBIDDEN else found
            if found is not None and (best is None or found.cost < best[0] - 1e-9):
                best = (found.cost, list(found.points) + [tuple(p) for p in line[1:]], found, n)
        if best is None:
            return None
        found = best[2]
        return _straight(best[1]), None if found.laid is None else ({"b": "join", "a": "head"}.get(found.end, "tee"), found.laid.key), best[3]


def _same(segment, line):
    return any(math.dist(segment[0], a) < 1e-6 and math.dist(segment[1], b) < 1e-6
               or math.dist(segment[0], b) < 1e-6 and math.dist(segment[1], a) < 1e-6 for a, b in zip(line, line[1:]))


def _on(run, p):
    a, b, p = (np.asarray(v, float)[:2] for v in (run.a, run.b, p))
    d = b - a
    k = min(max(float(np.dot(p - a, d)) / max(float(np.dot(d, d)), 1e-12), 0.0), 1.0)
    return float(np.linalg.norm(a + d * k - p)) < 1e-6


def _foot(at, line):
    """Where on the line a fixture's own pipe comes to it: the nearest point (2,)."""
    best = None
    for a, b in zip(line, line[1:]):
        a, d = np.asarray(a, float), np.asarray(b, float) - np.asarray(a, float)
        k = min(max(float(np.dot(np.asarray(at, float) - a, d)) / max(float(np.dot(d, d)), 1e-12), 0.0), 1.0)
        p = a + d * k
        gap = float(np.linalg.norm(p - np.asarray(at, float)))
        if best is None or gap < best[0] - 1e-9:
            best = (gap, (float(p[0]), float(p[1])))
    return None if best is None else best[1]


def _leaves_at(tap, line):
    """(0.749) Where on the line a fixture's own pipe leaves it by a tee: the nearest point, with room for it at the ends (END_ROOM)."""
    p = _foot(tap, line)
    for a, b in ((line[0], line[1]), (line[-1], line[-2])):
        long, off = math.dist(a, b), math.dist(a, p)
        if off < END_ROOM and off + math.dist(p, b) < long + 1e-6:
            k = min(END_ROOM / long, 0.5)
            return a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k
    return p


def _straight(points):
    """The points with those in the middle of a straight run left out."""
    out = [tuple(points[0])]
    for p, q in zip(points[1:], list(points[2:]) + [None]):
        a, b = np.asarray(out[-1], float), np.asarray(p, float)
        if float(np.linalg.norm(b - a)) < 1e-6:
            continue
        if q is not None:
            c = np.asarray(q, float)
            u, v = b - a, c - b
            nu, nv = float(np.linalg.norm(u)), float(np.linalg.norm(v))
            if nv > 1e-6 and abs(u[0] * v[1] - u[1] * v[0]) / (nu * nv) < 1e-6 and float(np.dot(u, v)) > 0:
                continue
        out.append(tuple(p))
    return out


def _attached(at, line, storey, shut=None):
    """`line` starting from the riser at `at` (2,): from it, or straight to it — None when it is too far for that. shut (0.746): the direction (2,)
    it may not start in."""
    gap = math.dist(at, line[0])
    if shut is not None:
        first = np.asarray(line[1 if gap < SNAP else 0], float) - np.asarray(at, float)
        if float(np.dot(first, shut)) > 0.3 * float(np.linalg.norm(first)):
            return None
    if gap < SNAP:
        return [tuple(at)] + [tuple(p) for p in line[1:]]
    if gap > NEAR or rt_blocked(at, line[0], storey):
        return None
    u, v = np.asarray(line[0], float) - np.asarray(at, float), np.asarray(line[1], float) - np.asarray(line[0], float)
    if float(np.dot(u, v)) < -0.2 * float(np.linalg.norm(u)) * float(np.linalg.norm(v)):
        return None
    return _straight([tuple(at)] + [tuple(p) for p in line])


def rt_blocked(a, b, storey):
    from ..routing import blocked
    return blocked(a, b, storey.boxes)


def _along(plan, system, rooms, lines):
    """(0.746) {storey: [(the room whose own pipe of this system it is or None, LineString)]} what runs, or will run, along the walls of the rooms
    there: an upright pipe in a courette keeps off it."""
    out = {}
    for room in rooms:
        mine = [(room.id, lines.get(room.id))]
        if system == "cold":                        # (the hot is laid after it)
            mine.append((None, main_line(room.outline, [f for f in room.fixtures if "hot" in f.systems], HOT_IN)[0]))
        out.setdefault(room.storey, []).extend((r, LineString(m)) for r, m in mine if m is not None and len(m) > 1)
    for r in plan.runs:
        if r.system != system:
            out.setdefault(r.storey, []).extend((None, LineString([a[:2], b[:2]])) for a, b in zip(r.points, r.points[1:]) if math.dist(a[:2], b[:2]) > 1e-6)
    return out


def _off(p, line):
    """(0.746) How badly a pipe from `p` goes on along `line` from one of its ends: 0.0 straight on, or turning once with room for it; 0.5 a few
    centimetres to a side of it; 1.0 it would have to turn back."""
    worst = 1.0
    for way in (line, line[::-1]):
        u, v = np.asarray(way[0], float) - np.asarray(p, float), np.asarray(way[1], float) - np.asarray(way[0], float)
        if float(np.dot(u, v)) >= -0.2 * float(np.linalg.norm(u)) * float(np.linalg.norm(v)):
            aside = abs(float(u[0] * v[1] - u[1] * v[0])) / max(float(np.linalg.norm(v)), 1e-9)
            worst = min(worst, 0.5 if 1e-3 < aside < MIN_WATER else 0.0)
    return worst


def _up_to(p, line, storey):
    """(0.746) A room's pipe made longer, or turned round, to end at `p`, when that is where it would go on straight from one of its ends; or None."""
    for way in (line, line[::-1]):
        a, b, p_ = (np.asarray(v, float) for v in (way[-2], way[-1], p))
        gap, along = float(np.linalg.norm(p_ - b)), (b - a) / max(float(np.linalg.norm(b - a)), 1e-9)
        if gap < 1e-6:
            return [tuple(q) for q in way[:-1]] + [tuple(p)]
        if gap <= NEAR and float(np.linalg.norm(p_ - b - along * gap)) < 1e-3 and not rt_blocked(b, p_, storey):
            return [tuple(q) for q in way[:-1]] + [tuple(p)]
    return None


def _near(far, by, into):
    """(0.747) What passing `far` from a pipe's axis costs an upright one, in ON_A_LINE: nothing from `by` on, more the nearer, much more when it goes into it."""
    return 0.0 if far >= by else 2.0 - far / by + (INTO if far < into else 0.0)


def _one_over(rooms, group_of):
    """(0.749) group_of, with the rooms no drain leaves — a heater's — in the group of what stands over or under them: one upright pipe serves them."""
    out, plans = dict(group_of), {r.id: Polygon(r.outline).buffer(0) for r in rooms}
    for room in rooms:
        if room.id in out:
            continue
        mine = plans[room.id]
        near = [(r.id not in out, abs(r.storey - room.storey), _where(r), r.id) for r in rooms if r.storey != room.storey
                and mine.intersection(plans[r.id]).area > 0.5 * min(mine.area, plans[r.id].area)]
        if near:
            out[room.id] = out.setdefault(min(near)[3], room.id)
    return out


def _inside(p, line):
    """(0.749) Whether a pipe that comes up (or down) at `p` comes to the middle of a room's pipe, or a few centimetres beside it: it would have to go
    to an end of it and back over itself."""
    foot = _foot(p, line)
    return math.dist(p, foot) < MIN_WATER and min(math.dist(foot, line[0]), math.dist(foot, line[-1])) > SNAP


def _tee_room(p, line, taken):
    """(0.749) Whether another pipe can leave a room's there: on it, away from its ends and corners and from what leaves it for the fixtures."""
    if any(math.dist(p, q) < near for q, near in taken):
        return False
    return any(math.dist(p, _foot(p, (a, b))) < 1e-6 and min(math.dist(p, a), math.dist(p, b)) >= rt.TEE_ROOM for a, b in zip(line, line[1:]))


def _drain_ways(plan, rooms):
    """(0.749) [(storey, the way a fixture's drain goes to its stack, how near its axis nothing may stand)]: from in the wall behind it, or from the floor."""
    out = []
    for s in plan.stacks:
        for room in (r for r in rooms if r.id in s.rooms):
            for f in _drained(room):
                a = _outlet(f) if f.kind in ("shower", "bath") else tuple(np.asarray(f.at, float) - np.asarray(f.out, float) * 0.10)
                if math.dist(a, s.at) > 1e-6:
                    out.append((room.storey, LineString([a, s.at]), BRANCH_BY if "sewage" in f.drained else ON_BRANCH))
    return out


def _crossed(p, ways, low, high):
    """(0.749) How many drains an upright pipe at `p` stands in the way of, from over the floor of a storey up to the next ones."""
    return sum(way.distance(Point(p)) < near for k, way, near in ways if low < k <= high)


def _goes_through(p, low, high, a, b):
    """(0.749) Whether an upright pipe at `p` (2,), from one height to another, goes through a level one, a → b (3,)."""
    return math.dist(a[:2], b[:2]) > 1e-6 and low + LEVEL_BY < a[2] < high - LEVEL_BY and LineString([a[:2], b[:2]]).distance(Point(p)) < THROUGH


def clashes(plan, rooms, levels):
    """(0.749) [the index of the upright run to stand somewhere else, or None] of each place where the water pipes of a Plan go through one another or
    through themselves, stand on one another, or stand in the way of a drain or before the taps of a fixture."""
    runs = [(k, r) for k, r in enumerate(plan.runs) if r.system in ("cold", "hot")]
    ways, out = _drain_ways(plan, rooms), []
    upright, level = [], []
    for k, r in runs:
        for i, (a, b) in enumerate(zip(r.points, r.points[1:])):
            if math.dist(a[:2], b[:2]) < 1e-6:
                upright.append((k, a[:2], min(a[2], b[2]), max(a[2], b[2])))
            elif abs(a[2] - b[2]) < LEVEL_BY:
                level.append((k, i, a, b))

    def comes_from(k):
        """The upright run that goes on from the end of a level one — it had to end there —, or the one that it leaves, over others or not."""
        on = next((n for n, r in runs if r.kind == "riser" and r.start == ("join", k)), None)
        if on is not None:
            return on
        while plan.runs[k].start[0] in ("join", "tee", "fork", "head") and isinstance(plan.runs[k].start[1], int):
            k = plan.runs[k].start[1]
            if plan.runs[k].kind in ("riser", "entry"):
                return k
        return None
    for n, (k, p, low, high) in enumerate(upright):
        for j, i, a, b in level:
            mine = j != k and i == 0 and plan.runs[j].start[0] != "open" and plan.runs[j].start[1] == k and math.dist(a[:2], p) < 1e-6
            if j != k and not mine and _goes_through(p, low, high, a, b):
                out.append(k)
        out += [k for j, q, low_, high_ in upright[:n] if math.dist(p, q) < THROUGH and min(high, high_) - max(low, low_) > LEVEL_BY]
        out += [k for storey, way, near in ways if low < levels[storey].z < high and way.distance(Point(p)) < near]
        for room in rooms:
            z = levels[room.storey].z
            if low < z + TAPS[1] and high > z + TAPS[0]:
                out += [k for f in room.fixtures for q in f.ends.values() if _before_it(p, q, f.out)]
    by_id = {r.id: r for r in rooms}
    for k, r in runs:                               # (where another leaves a room's pipe, the fixture there would have no room for its own)
        if r.start[0] == "tee" and isinstance(r.start[1], int) and plan.runs[r.start[1]].kind == "main":
            main, p = plan.runs[r.start[1]], r.points[0][:2]
            line = [q[:2] for q in main.points]
            for f in (f for i in main.rooms if i in by_id for f in by_id[i].fixtures if main.system in f.ends):
                q = _leaves_at(f.ends[main.system], line)
                if math.dist(p, q) < OWN_ROOM - 1e-3 and math.dist(_foot(f.ends[main.system], line), f.ends[main.system]) < 0.25:
                    out.append(next((n for n, _p, _l, _h in upright if plan.runs[n].start[-1] == r.start[1]), None))
    by_run = {}
    for k, _i, a, b in level:
        by_run.setdefault(k, []).append((a, b))
    shapes = {k: LineString([segments[0][0][:2], *(b[:2] for _a, b in segments)]) for k, segments in by_run.items()}
    for k, shape in shapes.items():
        parts = [LineString([a[:2], b[:2]]) for a, b in by_run[k]]
        if any(p.distance(q) < THROUGH for n, p in enumerate(parts) for q in parts[n + 2:]):        # (over itself, or by where it began)
            out.append(comes_from(k))
        for j, other in shapes.items():
            if j < k and abs(by_run[k][0][0][2] - by_run[j][0][0][2]) < LEVEL_BY and shape.distance(other) < THROUGH:
                joint = Point(by_run[k][0][0][:2]).buffer(NEXT_TO if _joined(plan.runs, k, j) else 0.0)
                if other.buffer(THROUGH).intersection(shape).difference(joint).length > 0.01:
                    out.append(comes_from(k))
    return out


def _joined(runs, k, j):
    """(0.749) Whether one of two runs leaves the other, or both the same one, or one goes on from the upright pipe at the other's end."""
    def from_(i):
        return runs[i].start[1] if len(runs[i].start) > 1 and isinstance(runs[i].start[1], int) else None
    one, other = from_(k), from_(j)
    return one == j or other == k or one is not None and (one == other or from_(one) == j) or other is not None and from_(other) == k


def _before_it(p, tap, way):
    """(0.749) Whether an upright pipe at `p` stands before where the water comes in to a fixture that faces `way`."""
    d, n = np.asarray(p, float) - np.asarray(tap, float), np.asarray(way, float)[:2]
    n = n / max(float(np.linalg.norm(n)), 1e-9)
    return abs(float(d[0] * n[1] - d[1] * n[0])) < BEFORE and -0.05 < float(np.dot(d, n)) < 0.25


def _first(p, served, lines, storey):
    """(0.749) Of the rooms an upright pipe at `p` serves on a storey, the one it comes to."""
    return min((r for r in served if r.storey == storey), default=None,
               key=lambda r: (round(min(math.dist(e, p) for e in _ends(lines[r.id])), 6), _where(r)))


def _trouble(p, tree, what, lines, rooms, ground, ways, held=()):
    """(0.749) What is wrong with an upright pipe there: how many rooms' pipes it comes to the middle of, how many drains it stands in the way of,
    how many others (`held`) it stands on, whether it goes up just before the taps of a fixture."""
    served = what.serves[True] + what.serves[False]
    floors = sorted({r.storey for r in served})
    low, high = min(ground, floors[0]), max(ground, floors[-1])
    out = _crossed(p, ways, low, high) + sum(math.dist(p, q) < MIN_WATER for q in held)
    out += SHUNNED * sum(system == tree.system and math.dist(p, q) < MIN_WATER for system, q in tree.shun)
    out += sum(_goes_through(p, tree.z(low), tree.z(high), a, b) for r in tree.plan.runs if r.system != tree.system
               for a, b in zip(r.points, r.points[1:]))
    past = [r for r in rooms if low < r.storey <= high]
    out += any(math.dist(p, q) < BEFORE for r in past for q, _near in tree.taken.get(r.id, ()))
    out += sum(math.dist(p, _foot(p, lines[r.id])) < ON_LINE for r in past if r is not _first(p, served, lines, r.storey))
    out += sum(_inside(p, lines[_first(p, served, lines, k).id]) for k in floors)
    for room in (r for r in rooms if r.storey == ground):
        line = lines[room.id]                       # (on the pipe of a room it leaves from: a tee with room for it, or its very end, or on from there)
        if math.dist(p, _foot(p, line)) < MIN_WATER and not _tee_room(p, line, tree.taken.get(room.id, ())) \
                and _up_to(p, line, tree.levels[ground].water) is None:
            out += 1
    return out


def _place(tree, what, lines, rooms, ground, ways, held):
    """(0.749) Where an upright pipe goes up (or down) from the ground's: where it was to (`what.at`), when that does for every storey — or, when it
    would come to the middle of a room's pipe there, or stand in the way of a drain, by an end of one of theirs, as near as can be."""
    served = what.serves[True] + what.serves[False]
    floors = sorted({r.storey for r in served})
    low, high = min(ground, floors[0]), max(ground, floors[-1])
    spans, here = range(low, high + 1), [r for r in rooms if r.storey == ground]
    boxes = [Polygon(b) for k in spans for b in tree.levels[k].water.boxes]

    def first(p, storey):
        return _first(p, served, lines, storey)

    def trouble(p):
        return _trouble(p, tree, what, lines, rooms, ground, ways, held)

    def way(p, line, storey):
        ends = [o for o in (line, line[::-1]) if _attached(p, o, tree.levels[storey].water) is not None]
        return min((math.dist(p, o[0]) for o in ends), default=2.0 * tree.bend + min(math.dist(p, e) for e in _ends(line)))

    def cost(p):
        there = [0.0 if _tee_room(p, lines[r.id], tree.taken.get(r.id, ())) else way(p, lines[r.id], ground) for r in here]
        return _in_the_way(p, tree.levels, spans) + min(there, default=0.0) + sum(way(p, lines[first(p, k).id], k) for k in floors)

    now = trouble(what.at)
    if not now:
        return what.at
    spots = []
    for line in [lines[r.id] for r in (*served, *here)]:
        for a, b in ((line[0], line[1]), (line[-1], line[-2])):
            out = (np.asarray(a, float) - np.asarray(b, float)) / math.dist(a, b)
            for k in range(int(round(FURTHER / 0.05)) + 1):
                p = tuple(map(float, np.asarray(a, float) + out * 0.05 * k))
                if k and any(rt_blocked(a, p, tree.levels[j].water) for j in spans):
                    break
                if not any(box.contains(Point(p)) for box in boxes):
                    spots.append((trouble(p), round(cost(p), 4), _spot(p), p))
    best = min(spots, default=None)
    return best[3] if best is not None and best[0] < now else what.at


def _outlet(fixture):
    """Where a fixture's drain leaves it, in plan, near enough: a shower's and a bath's from the floor in the middle of it."""
    far = 0.40 if fixture.kind in ("shower", "bath") else 0.0
    return tuple(np.asarray(fixture.at, float) + np.asarray(fixture.out, float) * far)


def _in_shafts(plan, tree, risers, faces, lines, along, source=None):
    """(0.746) {a group's key: ((x, y) of its upright pipe in a courette, the courette's id)} of the groups of rooms ({key: rooms})
    whose water goes up or down in one: to the one their drains go down in, else one near; one pipe of the system in it for all of them. faces:
    {key: (the room it is nearest to, the group's Stack or None, the storeys it goes through)}; lines: the rooms' pipes; along: _along's. (0.747: one
    for what goes up and what goes down.) source: (x, y) where the water of the system comes from: of two places as good, the one on that side, so that its
    pipe leaves the others free."""
    levels, group_, wanted, out, held = tree.levels, zn.GROUP_OF.get(tree.system, "water"), {}, {}, []
    for key in risers:
        model, over, spans = faces[key]
        best = None
        for zone in zn.shafts(levels[0].tech, group_, levels[spans[0]].z, levels[spans[-1]].z + COLD_Z):
            far, theirs = min(zone.polygon.distance(Point(e)) for e in _ends(lines[model.id])), over is not None and over.shaft == zone.id
            if far <= (zn.SHAFT_FAR if theirs else zn.SHAFT_BY) and (best is None or (not theirs, round(far, 3), zone.id) < best[0]):
                best = (not theirs, round(far, 3), zone.id), zone
        if best is not None:
            wanted.setdefault(best[1].id, (best[1], []))[1].append(key)
    taken = [(s.at, "drains") for s in plan.stacks] + [(s.at, "drains") for s in {id(f[1]): f[1] for f in faces.values() if f[1] is not None}.values()]
    taken += [(a[:2], "water") for r in plan.runs for a, b in zip(r.points, r.points[1:]) if math.dist(a[:2], b[:2]) < 1e-6]
    for shaft, (zone, keys) in wanted.items():
        served = {r.id: r for key in keys for r in (*risers[key], faces[key][0])}
        spans = range(min(faces[k][2][0] for k in keys), max(faces[k][2][-1] for k in keys) + 1)
        ways = [(r.storey, LineString([_outlet(f), s.at]), BRANCH_BY if "sewage" in f.drained else ON_BRANCH)      # (the branches')
                for s in plan.stacks for r in tree.wet if r.id in s.rooms for f in _drained(r)]
        ends = [e for r in served for e in _ends(lines[r])]

        def price(p):
            here = Point(p)
            if any(Polygon(b).contains(here) for k in spans for b in levels[k].water.boxes):
                return rt.FORBIDDEN
            beside = sum(_near(m.distance(here), BESIDE, ON_LINE) for k in spans for r, m in along.get(k, ()) if r not in served)
            crossed = sum(_near(way.distance(here), BRANCH_BY, on) for k, way, on in ways if k > spans[0])
            return _in_the_way(p, levels, spans) + TURNED * sum(_off(p, lines[r]) for r in served) / len(served) + ON_A_LINE * (beside + crossed)
        axes = [LineString([a - (b - a) * 9 / max(math.dist(a, b), 1e-9), a + (b - a) * 9 / max(math.dist(a, b), 1e-9)])
                for r in served for a, b in (np.asarray(lines[r][:2], float), np.asarray(lines[r][:-3:-1], float))]
        near = source or min(ends, key=lambda e: (round(zone.polygon.distance(Point(e)), 6), _spot(e)))
        at = zn.slot(zone, group_, near, taken + held, price, axes)
        if at is not None:
            held.append((at, "water"))
            out.update({key: (at, shaft) for key in keys})
    return out


def _through(tree, plan, system, ground, begin):
    """(0.746) The pipe that brings the water in taken through the places it must go through, the nearest first: where the network begins then.
    begin: (its run, where it is, "join" | "tee")."""
    levels = tree.levels
    level, group = levels[ground], zn.GROUP_OF.get(system, "water")
    todo = [z for z in level.tech if z.rule == "must" and (not z.groups or group in z.groups) and z.between(level.z, level.z + level.height)]
    while todo:
        at = begin[1]
        zone = min(todo, key=lambda z: (round(z.polygon.distance(Point(at)), 3), z.id))
        todo.remove(zone)
        if zone.polygon.buffer(0.01).contains(Point(at)):
            continue
        goal = zone.polygon.centroid if zone.polygon.contains(zone.polygon.centroid) else zone.polygon.representative_point()
        goal, back = (float(goal.x), float(goal.y)), begin[3] if len(begin) > 3 else None
        found = rt.way(level.water, goal, (), at, None, None, MIN_WATER, tree.others(ground), bend=tree.bend, start_shut=back)
        if found is None or found.cost >= rt.FORBIDDEN:
            plan.notes.append(("no_via", {"system": system, "zone": zone.name}))
            continue
        points, z = _straight(found.points), tree.z(ground)
        plan.runs.append(Run(system, [(*p, z) for p in points], (begin[2], begin[0]), ground, [], "main"))
        tree.led.setdefault(ground, []).extend(zip(points, points[1:]))
        way = np.asarray(points[-2], float) - np.asarray(points[-1], float)
        begin = (len(plan.runs) - 1, goal, "join", tuple(way / float(np.linalg.norm(way))))
    return begin


def _water(plan, system, rooms, levels, root, entry=None, groups=None, own=(), choice=USUAL, line=None, wet=(), shun=()):
    """The tree of one system over the storeys. rooms: those it has to get to (the heater's, for the hot, first: `root` its
    id); root None and an `entry` ({"points": [(x, y, z)…], "storey"}): from there; neither: it starts, open, at the
    first room of the lowest storey. groups: ([Stack], {room id: index}) which rooms stand one over another; own: [Own]
    pipes of the system there are: it goes on from them (no root, no entry). line (0.736): how far from the wall its pipes run, how
    high, and how far from a corner they stop; None: as this system's."""
    over, group_of = groups or (plan.stacks, plan.stack_of)
    inset, height, corner = line or ((COLD_IN, COLD_Z) if system == "cold" else (HOT_IN, HOT_Z)) + (CORNER,)
    tree = _Water(plan, system, levels, inset, height, own, PRICES[choice.ways or "usual"]["bend"], shun)
    tree.wet = wet or rooms                         # (every room there are drains in: what goes down beside an upright pipe)
    lines = {}
    for room in rooms:
        wanted = [f for f in room.fixtures if system in f.systems]
        line, _corners = main_line(room.outline, wanted, inset, corner)
        if line is None:
            plan.notes.append(("no_line", {"room": room.id, "system": system}))
        else:
            lines[room.id] = past_the_taps(line, system, wanted, room.outline, levels[room.storey].water) if system in ("cold", "hot") else line
    rooms = sorted((r for r in rooms if r.id in lines), key=lambda r: (r.storey, _where(r), r.id))
    if not rooms:
        return
    for room in rooms:
        line = [tuple(p) for p in lines[room.id]]
        tree.rooms.setdefault(room.storey, []).append((room.id, list(zip(line, line[1:])), [
            p for p in (_foot(_taps(f), line) for f in room.fixtures if system in f.systems) if p is not None]))
        # (0.747: where a fixture's own comes in, and — the hot runs over the cold — where its hot water comes down past it)
        tree.taken[room.id] = [(_leaves_at(f.ends[s], line) if s == system else _foot(f.ends[s], line), near) for f in room.fixtures
                               for s, near in ((system, OWN_ROOM), ("hot", PAST_ROOM)) if s in f.ends and (s == system or system == "cold")]
    by_id = {r.id: r for r in rooms}
    group_of = _one_over(rooms, group_of)
    first = by_id.get(root)
    if tree.laid:
        ground = min(tree.laid, key=lambda k: (min(abs(k - r.storey) for r in rooms), k))
    else:
        ground = first.storey if first is not None else entry["storey"] if entry else min(r.storey for r in rooms)
    # the risers: one for the rooms of a stack that are over the ground's, one for those under it
    risers = {}
    for room in rooms:
        if room.storey != ground:
            group = group_of.get(room.id, room.id)
            risers.setdefault((str(group), group, room.storey > ground), []).append(room)
    risers = dict(sorted(risers.items(), key=lambda i: (
        (0, i[0][1]) if isinstance(i[0][1], int) else (1, min(_where(r) for r in i[1])), not i[0][2])))

    def face(group, members):
        """(the ground's room a group's upright pipe could go on from or None, (the room it is nearest to, their Stack or None, its storeys))."""
        under = [r for r in rooms if r.storey == ground and group_of.get(r.id, r.id) == group]
        # (of the ground's rooms it could go on from, the one nearest to those it serves)
        here = min(under, default=None, key=lambda r: (round(sum(min(math.dist(a, b) for a in _ends(lines[r.id])
                                                                     for b in _ends(lines[m.id])) for m in members), 2), _where(r)))
        model, storeys = here or min(members, key=lambda r: (-abs(r.storey - ground), _where(r), r.id)), [ground, *(r.storey for r in members)]
        stack = group_of.get(model.id)
        return here, (model, over[stack] if isinstance(stack, int) else None, range(min(storeys), max(storeys) + 1))
    faces = {key: face(key[1], members)[1] for key, members in risers.items()}
    heats = next((f for f in first.fixtures if f.heats), None) if first is not None else None
    source = tuple(heats.at[:2]) if heats is not None else tuple(entry["points"][-1][:2]) if entry and not tree.laid else None
    spots = _in_shafts(plan, tree, risers, faces, lines, _along(plan, system, rooms, lines), source) if levels[0].tech else {}
    # (0.747) one pipe goes both ways: up to the rooms over the ground's and down to those under it, from the same end of the same pipe
    upright, in_shaft = [], {}                      # [(its name, group, whether it goes up, whether another of the group does, what)]
    for (name, group, up), members in risers.items():
        spot, shaft = spots.get((name, group, up), (None, None))
        other = (name, group, True) in risers and not up
        if shaft in in_shaft:                       # (0.746: in the courette, whatever room is under it: one for all it serves)
            in_shaft[shaft].serves[up].extend(members)
        elif shaft is None and other and (name, group, True) not in spots:
            upright[-1][-1].serves[up].extend(members)
        else:
            upright.append((str(group) + ("+" if up else "-"), group, up, other, _Upright(spot, {True: [], False: []}, shaft)))
            upright[-1][-1].serves[up].extend(members)
            if shaft is not None:
                in_shaft[shaft] = upright[-1][-1]
    items, coupled, rooted = [], {}, None
    drains, on_it, held = _drain_ways(plan, tree.wet), {}, []       # on_it (0.749): a room of the ground -> the upright pipes that leave its own along it
    for name, group, up, other, what in upright:
        if what.shaft is not None:
            longer = sorted(((round(math.dist(line[-1], line[-2]), 6), _where(r), r.id, line) for r in rooms if r.storey == ground and r.id not in coupled
                             for line in [_up_to(what.at, lines[r.id], levels[ground].water)] if line is not None), key=lambda f: f[:2])
            root_too = not tree.laid and rooted is None
            longer = next((f for f in longer if root_too or f[2] != root), None)
            if longer is None:
                items.append(("riser", name, [[what.at]], what))
            else:                                   # (it goes up from the end of the pipe of a room that ends just there)
                lines[longer[2]] = longer[3]
                if longer[2] == root:
                    rooted = what
                else:
                    coupled[longer[2]] = what
            continue
        here, (model, stack, spans) = face(group, what.serves[True] + what.serves[False])
        ends = [lines[model.id][0], lines[model.id][-1]]
        stack = stack.at if stack is not None else ends[0]
        # (away from the stack: the drains going to it are not crossed; not before a window, nor in a beam)
        ends.sort(key=lambda e: (_in_the_way(e, levels, spans), -math.dist(e, stack)))
        what.at, what.apart = ends if not other or here is None else ends[::-1]     # (the ones up in a courette, it not: the other end)
        if not other:
            was, what.at = what.at, _place(tree, what, lines, rooms, ground, drains, held)
            if what.at != was:
                what.apart = max(ends, key=lambda e: math.dist(e, what.at))
        held.append(what.at)
        on = next((r for r in rooms if r.storey == ground and _tee_room(what.at, lines[r.id], tree.taken.get(r.id, ()))
                   and not (what.serves[True] and what.serves[False])), None)
        if on is not None and not tree.laid:        # (it stands on the pipe of a room there: a tee in it, and up)
            on_it.setdefault(on.id, []).append(what)
            continue
        if here is None or min(math.dist(e, what.at) for e in _ends(lines[here.id])) > 1e-6:
            # (…or it goes up from the end of that pipe, made as long as it takes)
            longer = [(round(math.dist(what.at, _foot(what.at, lines[r.id])), 6), _where(r), r, line) for r in rooms if r.storey == ground
                      and r.id not in coupled and (rooted is None or r is not first) for line in [_up_to(what.at, lines[r.id], levels[ground].water)]
                      if line is not None]
            here = min(longer, default=(None,) * 4, key=lambda f: f[:2])[2] if longer else None
            if here is not None:
                tree.longer(here, next(f[3] for f in longer if f[2] is here), lines)
        if here is None and levels[0].tech:         # (0.746: the rooms under it go to a courette, it does not: from the end of the pipe that is there)
            here = min((r for r in rooms if r.storey == ground and any(math.dist(e, what.at) < 1e-6 for e in _ends(lines[r.id]))), default=None, key=_where)
        if here is not None and here.id != root and here.id not in coupled:
            coupled[here.id] = what                 # (it goes up from the end of that room's own pipe)
        elif here is not None and here is first and not tree.laid and rooted is None:
            rooted = what                           # (…of the heater's own)
        else:
            items.append(("riser", name, [[what.at]], what))
    for room in rooms:
        if room.storey != ground or room is first:
            continue
        line = lines[room.id]
        pair = coupled.get(room.id)
        options = [line, line[::-1]]
        if pair is not None:
            options = [o for o in options if math.dist(o[-1], pair.at) < 1e-6]
        items.append(("room", room.id, options, pair))

    taken = tree.others(ground)
    origin, begin = None, None
    if tree.laid.get(ground):
        run = tree.laid[ground][0]
        origin = tuple((np.asarray(run.a) + np.asarray(run.b)) / 2)
    elif first is not None:
        line = lines[first.id]
        if rooted is not None and math.dist(line[-1], rooted.at) > 1e-6:
            line = line[::-1]
        index = tree.add(line, ground, ("open",), [first.id])
        tree.piece(index, True).ahead["a"] = MIN_WATER, True                    # (0.748: the water begins in it: on from its start too)
        origin = line[0]
        if rooted is not None:
            _riser(tree, plan, lines, ("join", index), rooted, ground)
        for what in on_it.pop(first.id, ()):
            _riser(tree, plan, lines, ("tee", index), what, ground)
    elif entry is not None:
        points = _squared([tuple(p) for p in entry["points"]], list(lines.values()))
        origin = points[-1][:2]
        near = [i for i in items if i[3] is not None and i[3].serves[True] and ground == entry["storey"] and i[3].shaft is None
                and math.dist(i[3].at, origin) <= PAST + NEAR and (math.dist(i[3].at, origin) < 1e-6 or i[3].serves[False]
                    or _trouble(origin, tree, i[3], lines, rooms, ground, drains) <= _trouble(i[3].at, tree, i[3], lines, rooms, ground, drains))]
        if near:                                    # (it goes on up from there, and serves what stands over it)
            kind, name, _options, what = min(near, key=lambda i: (round(math.dist(i[3].at, origin), 6), _spot(i[3].at), i[1]))
            items = [i for i in items if (i[0], i[1]) != (kind, name)]
            if what.serves[False]:                  # (what goes down does not go where the water comes in: from the other end)
                items.append(("riser", str(name) + "-", [[what.apart]], _Upright(what.apart, {True: [], False: what.serves[False]})))
            serves = what.serves[True] + ([by_id[name]] if kind == "room" else [])
            top = max(r.storey for r in serves)
            points[-1] = (*origin, tree.z(top))
            plan.runs.append(Run(system, points, entry.get("start", ("open",)), top, [], "entry"))
            begin = (len(plan.runs) - 1, origin, "tee")
            _serve(tree, plan, lines, begin[0], origin, serves, True)
            if tree.laid.get(ground):               # (the others leave from the ground room's pipe)
                begin = None
            for up in on_it.pop(name, ()) if kind == "room" else ():
                index = next((r.key for r in tree.laid.get(ground, ()) if _on(r, up.at)), None)
                if index is None:
                    items.append(("riser", str(name) + "+", [[up.at]], up))
                else:
                    _riser(tree, plan, lines, ("tee", index), up, ground)
        else:
            points[-1] = (*origin, tree.z(ground))
            points = [p for k, p in enumerate(points) if not k or math.dist(p, points[k - 1]) > 1e-6]     # (0.736: in at that height already)
            plan.runs.append(Run(system, points, entry.get("start", ("open",)), ground, [], "entry"))
            begin = (len(plan.runs) - 1, origin, "join")
        if begin is not None and levels[0].tech:    # (0.746)
            begin = _through(tree, plan, system, ground, begin)
            origin, taken = begin[1], tree.others(ground)
    else:                                           # (no entry said: the ground's biggest room starts it)
        head = min((i for i in items if i[0] == "room"), key=lambda i: (-len(by_id[i[1]].fixtures), _where(by_id[i[1]]), i[1]))
        items.remove(head)
        index = tree.add(head[2][0], ground, ("open",), [head[1]])
        origin = head[2][0][0]
        if head[3] is not None:
            _riser(tree, plan, lines, ("join", index), head[3], ground)
        for what in on_it.pop(head[1], ()):
            _riser(tree, plan, lines, ("tee", index), what, ground)
    for kind, name, options, up in sorted(items, key=lambda i: (round(min(math.dist(origin, o[0]) for o in i[2]), 6), _spot(i[2][0][0]), i[1])):
        back, whole = begin[3] if begin and len(begin) > 3 else None, len(options)
        straight = [_attached(begin[1], o, levels[ground].water, back) for o in options if len(o) > 1] if begin else []
        if kind == "room" and up is not None and up.shaft is None and not (up.serves[True] and up.serves[False]):
            options = options + _past(options, up.at, levels[ground].water)
        found = next(((points, None, 0) for points in straight if points is not None), None) \
            or tree.reach(options, ground, begin[1] if begin else None, None, taken, back)
        if found is None:
            plan.notes.append(("no_way", {"system": system, "rooms": [name] if kind == "room" else
                                          [r.id for way in (True, False) for r in up.serves[way]]}))
            continue
        points, leaves, n = found
        start = (begin[2], begin[0]) if begin else leaves
        if len(points) < 2:                         # (the riser stands where the water comes in)
            index = begin[0]
        else:
            index = tree.add(tree.leave(start, points, not begin), ground, start, [name] if kind == "room" else [])
            begin = None
        if up is not None:
            _riser(tree, plan, lines, ("tee" if n >= whole else "join", index), up, ground)
        for what in on_it.pop(name, ()) if kind == "room" else ():
            _riser(tree, plan, lines, ("tee", index), what, ground)


def tree(plan, system, rooms, levels, entry, groups, own=(), choice=USUAL, line=None):
    """(0.736) One more tree of pipes in a Plan, as the water's, for another system (the gas: core/mep/gas.py): the storeys `priced` already."""
    _water(plan, system, rooms, levels, None, entry, groups, own, choice, line)


def _where(room):
    """A room's place: its lowest corner, whatever point its outline starts at."""
    return min(_spot(p) for p in room.outline)


def _ends(line):
    return line[0], line[-1]


def _spot(p):
    """A place to tell two equal choices apart by: the same building drawn again gives the same network."""
    return round(float(p[0]), 3), round(float(p[1]), 3)


def _in_the_way(at, levels, storeys):
    """What an upright pipe here costs, for what it goes through on these storeys (doors, windows, beams, walls)."""
    here = Point(float(at[0]), float(at[1]))
    return round(sum(cost for k in storeys for polygon, cost in levels[k].solids if polygon.contains(here)), 3)


@dataclass
class _Upright:
    """(0.747) An upright pipe to be laid: from the ground's storey up, down, or both ways from one place."""
    at: tuple                           # (x, y), or None: not chosen yet
    serves: dict                        # {True: [the rooms over the ground's], False: [those under it]}
    shaft: str = None                   # the courette (zones.Zone.id) it goes in
    apart: tuple = None                 # the other end of the pipe it stands at


def _past(options, at, storey):
    """(0.748) The lines that end at `at`, where an upright pipe goes on, the other way round: past it first (it leaves them by a tee there). None
    where something stands there."""
    out = []
    for line in options:
        if len(line) > 1 and math.dist(line[-1], at) < 1e-6:
            way = np.asarray(line[-1], float) - np.asarray(line[-2], float)
            past = tuple(map(float, np.asarray(at, float) + way / float(np.linalg.norm(way)) * AHEAD))
            if not rt_blocked(at, past, storey):
                out.append([past, *(tuple(p) for p in line[::-1])])
    return out


def _squared(points, lines):
    """(0.748) The way the water comes in ending just on the line of the room's pipe that begins there, when it comes in square to it: that pipe
    lies along its wall, not a few centimetres askew."""
    at = points[-1][:2]
    before = next((p[:2] for p in reversed(points) if math.dist(p[:2], at) > 1e-6), None)
    ends = [(math.dist(e[0], at), e[0], e[1]) for line in lines if len(line) > 1 for e in (line, line[::-1])]
    gap, end, on = min(ends, default=(math.inf, None, None), key=lambda e: (round(e[0], 6), _spot(e[1])))
    if before is None or not 1e-6 < gap < SNAP:
        return points
    way, along = np.asarray(at, float) - np.asarray(before, float), np.asarray(on, float) - np.asarray(end, float)
    way, along = way / float(np.linalg.norm(way)), along / float(np.linalg.norm(along))
    if abs(float(np.dot(way, along))) > 0.02:
        return points
    there = np.asarray(at, float) + way * float(np.dot(np.asarray(end, float) - np.asarray(at, float), way))
    if float(np.dot(there - np.asarray(before, float), way)) < MIN_WATER:
        return points
    return [(float(there[0]), float(there[1]), *p[2:]) if math.dist(p[:2], at) < 1e-6 else p for p in points]


def _riser(tree, plan, lines, start, what, ground):
    """The upright pipe and what leaves it on each storey. (0.747: up and down from the end of one pipe, a tee there.)"""
    if start[0] == "join":
        tree.stand(start[1], len(plan.runs), sum(bool(v) for v in what.serves.values()), what.shaft)
    else:                                           # (0.748: the pipe goes past it)
        next(r for r in tree.laid[ground] if r.key == start[1] and _on(r, what.at)).tees.append(tuple(what.at))
    for up in (True, False):
        if what.serves[up]:
            last = max((r.storey if up else -r.storey) for r in what.serves[up]) * (1 if up else -1)
            plan.runs.append(Run(tree.system, [(*what.at, tree.z(ground)), (*what.at, tree.z(last))], start, last, [], "riser"))
            _serve(tree, plan, lines, len(plan.runs) - 1, what.at, what.serves[up], up)
            start = ("fork", start[1])


def _serve(tree, plan, lines, riser, at, members, up):
    """The pipes of the rooms an upright pipe (the run `riser`) serves, each leaving it at its own storey."""
    def far(room):                                  # (of two on a storey, first the one whose pipe starts here)
        return min(round(math.dist(p, at), 6) for p in (lines[room.id][0], lines[room.id][-1]))
    members = sorted(members, key=lambda r: (r.storey if up else -r.storey, -far(r), _spot(lines[r.id][0]), r.id))
    last, ended = members[-1].storey, False
    for room in reversed(members):                  # (from its far end: that room's pipe goes on from it)
        end = room.storey == last and not ended
        served = [r for r in tree.laid.get(room.storey, ()) if r.key in tree.of.get(riser, ())]
        options = [lines[room.id], lines[room.id][::-1]]
        options.sort(key=lambda o: math.dist(o[0], at))
        points, begin = None, ("join", riser) if end else ("tee", riser)
        taken = tree.others(room.storey, room.id) + [
            (run.a, run.b) for run in tree.laid.get(room.storey, ()) if run not in served]
        if not served:
            points = _attached(at, options[0], tree.levels[room.storey].water)
            if points is None:
                found = tree.reach(options, room.storey, at, None, taken)
                points = found[0] if found is not None else None
        else:                                       # (a second room of the storey: from the first one's pipe)
            keep = tree.laid[room.storey]
            tree.laid[room.storey] = served
            found = tree.reach(options, room.storey, None, None, taken)
            tree.laid[room.storey] = keep
            if found is not None:
                points, begin = tree.leave(found[1], found[0]), found[1]
        if points is None:
            plan.notes.append(("no_way", {"system": tree.system, "rooms": [room.id]}))
            continue
        index = tree.add(points, room.storey, begin, [room.id])
        tree.of.setdefault(riser, []).append(index)
        ended = ended or end


# ---------------------------------------------------------------- the collectors

def _earth_over(grown, earth):
    """The highest the pipes may leave at to be EARTH under the ground all the way."""
    out = math.inf
    for _k, points, _parent, far in grown:
        for a, b in zip(points, points[1:]):
            length = math.dist(a, b)
            for s in np.linspace(0.0, length, max(int(math.ceil(length)), 1) + 1):
                z = earth(tuple(np.asarray(a, float) + (np.asarray(b, float) - np.asarray(a, float)) * s / length))
                if z is not None:
                    out = min(out, z - EARTH - SLOPE * (far + float(s)))
            far += length
    return out


def _grow(plan, ground, discharge, runs, most=math.inf):
    """([(stack, points from the discharge's side, parent, how far)], {index: its length}, [the stacks with no way], what it all
    costs): the tree of buried pipes grown from the discharge, the nearest stack first. runs: [(the least length of each run,
    what a tee asks for)], the first that finds a way. None: it costs more than `most`, whatever comes after. (0.746) discharge "through":
    [(x, y)] the places the trunk goes through on its way out, from the last chamber in: no other pipe joins it before the farthest of them."""
    trunk, back, led, cost = [tuple(discharge["at"])], discharge.get("way"), [], 0.0
    for at in discharge.get("through") or ():
        found = next((f for f in (rt.way(ground, at, (), trunk[-1], None, None, least, led, start_shut=back) for least, _room in runs)
                      if f is not None and f.cost < rt.FORBIDDEN), None)
        if found is not None:                           # (no way there: it is told when what was made is looked at)
            led += list(zip(found.points, found.points[1:]))
            trunk, cost = trunk + [tuple(p) for p in found.points[1:]], cost + found.cost
            way_in = np.asarray(trunk[-2], float) - np.asarray(trunk[-1], float)
            back = tuple(way_in / float(np.linalg.norm(way_in)))
    todo = sorted(range(len(plan.stacks)), key=lambda k: (math.dist(plan.stacks[k].at, trunk[-1]), k))
    laid, grown, lengths, lost = [], [], {}, []

    def way(k, least, room):
        return rt.way(ground, plan.stacks[k].at, laid, trunk[-1] if not laid else None, None, None, least, led, tee_room=room, start_shut=back)
    for k in todo:
        found = None
        for least, room in runs:                    # (longer runs than the usual are for its chambers' sake, not a way about)
            found = way(k, least, room)
            if found is not None and len(found.points) > 3 and (least, room) != runs[-1]:
                usual = way(k, *runs[-1])
                if usual is not None and usual.cost + ABOUT < found.cost:
                    found = usual
            if found is not None:
                break
        if found is None:
            lost.append(k)
            continue
        cost += found.cost
        if cost > most:
            return None
        points, parent, before = _straight(found.points), None, 0.0
        if found.laid is not None:
            parent, before = found.laid.key[0], found.laid.key[1] + math.dist(found.laid.a, points[0])
            found.laid.tees.append(points[0])
        index, far, joined = len(grown), before, points
        if not laid:                                    # (0.746: nothing joins the trunk before the places it must go through)
            far, joined = sum(math.dist(p, q) for p, q in zip(trunk, trunk[1:])), _straight(trunk[:-1] + points)
        for a, b in zip(points, points[1:]):
            laid.append(rt.Laid(a, b, [], (index, far)))
            far += math.dist(a, b)
        grown.append((k, joined, parent, before))
        lengths[index] = far
    return grown, lengths, lost, cost


def _leaves(grown, lengths, floor, site):
    """z of the pipes where they leave: with their fall from the stack that is farthest, and under the ground all the way."""
    return min(floor - FOOT - SLOPE * max(lengths.values()), _earth_over(grown, site.earth))


def _awkward(grown, angle, leaves, site):
    """(what the chambers of a tree of pipes are worth in metres of pipe, whether they are as they should): how many, those that
    would be too big because its bends and its joints are neither together nor apart, those that cannot be where they fall."""
    runs = []
    for _k, points, parent, before in grown:
        at, far = [], before
        for a, b in zip(points, points[1:] + [None]):
            at.append((*a, leaves + SLOPE * far))
            far += math.dist(a, b) if b is not None else 0.0
        runs.append((at[::-1], parent))
    found, faults = spots(lines_of(runs), angle, site)
    wide = sum(max(0.0, s.side - WIDE) for s in found)
    return CHAMBER_WORTH * len(found) + WIDE_WORTH * (wide + len(faults)), not wide and not faults


def _collectors(plan, levels, ground, discharge, floor, site=None):
    """The buried pipes from the stacks to the discharge ({"at": (x, y)}): a tree grown from it, the nearest stack first;
    then its heights, from the stack that needs the most fall. Each run from its stack down. (0.731) discharge "link": where
    the pipe that goes on from there, to the public network, is drawn to; "way": out of the building, where nothing comes from;
    "others": other such discharges it may be, when the
    chambers are not good at the first; site: the building over them and the ground beside it (sewer.Site)."""
    site, tried = site if site is not None else Site(Cover(street=floor), floor), []

    def look(one, runs):
        """Whether the pipes grown so have all their chambers as they should, for a fair price."""
        best = min((f[1] for f in tried if not f[0]), default=math.inf)
        found = _grow(plan, ground, one, runs, best - CHAMBER_WORTH)
        if found is None:                           # (not better than one there is already, whatever its chambers)
            return False
        worth, neat = _awkward(found[0], ground.angle, _leaves(*found[:2], floor, site), site) if found[0] else (0.0, True)
        tried.append((len(found[2]), found[3] + worth, len(tried), one, found))
        return neat and not found[2] and (len(tried) == 1 or tried[-1][1] <= tried[0][4][3] + GOOD_ENOUGH)
    # (the usual way at each place, until its chambers are all good; if at none, the other ways at the best of them)
    if not any(look(one, GROWN[0]) for one in [discharge] + list(discharge.get("others") or ())):
        best = min(tried, key=lambda f: f[:3])[3]
        any(look(best, runs) for runs in GROWN[1:])
    _lost, _worth, _k, discharge, (grown, lengths, lost, _cost) = min(tried, key=lambda f: f[:3])
    plan.discharge = {"at": discharge["at"], "link": discharge.get("link")}
    plan.notes += [("no_collector", {"stack": k}) for k in lost]
    if not grown:
        return
    leaves = _leaves(grown, lengths, floor, site)
    plan.discharge_z = plan.ends_z = leaves
    index_of, dirty = {}, {index: plan.stacks[g[0]].system == "sewage" for index, g in enumerate(grown)}
    for index in reversed(range(len(grown))):       # (what a WC drains into is sewage from there on)
        if dirty[index] and grown[index][2] is not None:
            dirty[grown[index][2]] = True
    for index, (k, points, parent, before) in enumerate(grown):
        far, at = before, []
        for a, b in zip(points, points[1:] + [None]):
            at.append((float(a[0]), float(a[1]), leaves + SLOPE * far))
            far += math.dist(a, b) if b is not None else 0.0
        plan.runs.append(Run("sewage" if dirty[index] else "waste", at[::-1], ("stack", k), 0, [], "collector",
                             index_of[parent] if parent is not None else None))
        index_of[index] = len(plan.runs) - 1
    if discharge.get("link"):
        a, b, trunk = discharge["at"], discharge["link"], index_of[0]
        plan.ends_z = leaves - SLOPE * math.dist(a, b)
        plan.runs.append(Run(plan.runs[trunk].system, [(float(a[0]), float(a[1]), leaves), (float(b[0]), float(b[1]), plan.ends_z)],
                             ("join", trunk), 0, [], "link"))


# ---------------------------------------------------------------- the whole

def priced(levels, choice=USUAL):
    """The storeys with what each metre of water pipe costs in their zones, by the way the Choice asks for."""
    prices = PRICES[choice.ways or "usual"]
    return [replace(v, water=replace(v.water, zones=list(v.water.zones) + [(z, prices[kind]) for z, kind in v.zones]))
            if v.zones else v for v in levels]


def layout(rooms, levels, wanted=("cold", "hot", "drains"), entry=None, discharge=None, ground=None, floor=None, own=(),
           choice=USUAL, chain=None, site=None):
    """The Plan of a building's water and drainage. rooms: every Room, with the fixtures still to be joined; levels: [Level],
    lowest first (a room's `storey` its index); entry: where the cold water comes in ({"points", "storey"}); discharge:
    where the drains leave ({"at"}); ground: what a buried pipe finds (rt.Storey); floor: the lowest floor's height; own:
    [Own] the water pipes that are there and stay; choice: how it is organised; chain (0.730): the tanks and pumps the water
    goes through on its way in (core/mep/supply.Chain); site (0.731): the building and its ground (core/mep/sewer.Site). (0.746) The
    technical zones are the levels' own (Level.tech). (0.749) Where its water pipes go through one another or through a drain, the best of a few
    more, with what went through it standing somewhere else, or the water coming in at another place (the entry's "others": more "points")."""
    best, shun, places = None, (), [entry] + [dict(entry, points=points) for points in (entry or {}).get("others", ())]
    drained = _drains_of(rooms, levels, wanted, discharge, ground, floor, choice, site)
    for _n in range(TRIES):
        plan = _layout(rooms, drained, wanted, places[0], floor, own, choice, chain, shun)
        wrong = clashes(plan, rooms, levels)
        lost = sum(code == "no_way" for code, _d in plan.notes)
        if best is None or (lost, len(wrong)) < best[0]:
            best = (lost, len(wrong)), plan
        if not wrong:
            break
        moved = {(plan.runs[k].system, tuple(plan.runs[k].points[-1][:2])) for k in wrong if k is not None and plan.runs[k].kind == "riser"}
        moved = tuple(sorted(m for m in moved if m not in shun))
        if any(k is not None and plan.runs[k].kind == "entry" for k in wrong) and len(places) > 1:
            places, shun = places[1:], ()
        elif moved:
            shun += moved
        else:
            break
    return best[1]


def _drains_of(rooms, levels, wanted, discharge, ground, floor, choice, site):
    """(0.749: apart — one for all the tries) (a Plan with the stacks and the collectors, the groups of rooms one over another, the levels as the water
    finds them): _layout's."""
    plan, tech = Plan(), levels[0].tech if levels else ()
    groups = stacks(rooms, levels, every=True, choice=choice)
    if "drains" in wanted:
        plan.stacks, plan.stack_of = stacks(rooms, levels, choice=choice)
    levels = priced(zn.for_levels(levels, tech, "water", (COLD_Z, HOT_Z)) if tech else levels, choice)
    angle = levels[0].water.angle
    around = [rt.square(at, STACK_BOX, angle) for at in sorted({s.at for s in plan.stacks + groups[0]})]
    levels = [replace(v, water=replace(v.water, boxes=list(v.water.boxes) + around)) for v in levels]   # (the stacks)
    if "drains" in wanted and plan.stacks:
        if discharge is None:
            plan.notes.append(("no_discharge", {}))
        else:
            if tech:
                discharge = _led_out(tech, levels[0], discharge)
            _collectors(plan, levels, ground or rt.Storey(), discharge, floor if floor is not None else levels[0].z, site)
    return plan, groups, levels


def _layout(rooms, drained, wanted, entry, floor, own, choice, chain, shun=()):
    """(0.749: apart) The Plan with the water laid over the drains there are (`drained`: _drains_of's), once. shun: [(system, (x, y))] where no upright
    pipe of it is to stand. The others: layout's."""
    plan, groups, levels = drained
    plan, tech, angle = replace(plan, runs=list(plan.runs), notes=list(plan.notes)), levels[0].tech, levels[0].water.angle
    wet = [r for r in rooms if any(f.systems for f in r.fixtures)]
    if "cold" in wanted:
        cold = [r for r in wet if any("cold" in f.systems for f in r.fixtures)]
        there = [o for o in own if o.system == "cold"]
        if chain is not None and chain.stations:
            from . import supply
            entry, risen = supply.feeds(plan, chain, rooms, levels, sorted({s.at for s in plan.stacks + groups[0]}), entry,
                                        bool(cold) and not there)
            for at, low, high in risen:             # (the others keep out of the way of what goes up through the storeys)
                box = rt.square(at, STACK_BOX, angle)
                levels = [replace(v, water=replace(v.water, boxes=list(v.water.boxes) + [box]), solids=list(v.solids) + [
                    (Polygon(box), rt.FORBIDDEN)]) if low < v.z + v.height and high > v.z else v for v in levels]
        if cold:
            if entry is None and not there and not (chain is not None and chain.stations):
                plan.notes.append(("no_entry", {}))
            _water(plan, "cold", cold, levels, None, None if there else entry, groups, there, choice, wet=rooms, shun=shun)
    if "hot" in wanted:
        # (the hot runs over the cold, but not through its uprights)
        uprights = [(min(a[2], b[2]), max(a[2], b[2]), rt.square(a, UPRIGHT, angle)) for r in plan.runs
                    if r.system == "cold" for a, b in zip(r.points, r.points[1:]) if math.dist(a[:2], b[:2]) < 1e-6]
        levels = [replace(v, water=replace(v.water, boxes=list(v.water.boxes) + [
            box for low, high, box in uprights if low < v.z + v.height and high > v.z])) for v in levels]
        hot = [r for r in wet if any("hot" in f.systems and not f.heats for f in r.fixtures)]
        heaters = [r for r in wet if any(f.heats and "hot" in f.systems for f in r.fixtures)]
        there = [o for o in own if o.system == "hot"]
        if hot and there:
            _water(plan, "hot", sorted(hot + [h for h in heaters if h not in hot], key=lambda r: r.id), levels, None, None,
                   groups, there, choice, wet=rooms, shun=shun)
        elif hot and not heaters:                   # (what heats it is on a network of its own, or there is nothing)
            joined = any(f.heats for r in rooms for f in r.fixtures)
            plan.notes.append(("no_link", {"system": "hot", "rooms": [r.id for r in hot]}) if joined else ("no_heater", {}))
        elif hot:
            served = {h.id: [] for h in heaters}
            for room in hot:                        # (each room the hot water of the nearest heater: a storey is 3 m)
                near = min(heaters, key=lambda h: (h.id != room.id, round(3.0 * abs(h.storey - room.storey) + Polygon(
                    h.outline).distance(Polygon(room.outline)), 6), _where(h), h.id))
                if near.id != room.id:
                    served[near.id].append(room)
            for heater in sorted(heaters, key=lambda h: (h.storey, _where(h), h.id)):
                _water(plan, "hot", [heater] + served[heater.id], levels, heater.id, None, groups, (), choice, wet=rooms, shun=shun)
    for k, stack in enumerate(plan.stacks):
        if stack.through and "drains" in wanted:
            plan.notes.append(("through", {"stack": k, "rooms": stack.through}))
    if tech:
        plan.notes += _in_zones(plan, levels, tech, floor if floor is not None else levels[0].z)
    return plan


def _led_out(tech, level, discharge):
    """(0.746) A discharge, and the others it may be, with the places the drains must go through on their way to it, the nearest first."""
    spots = [z.polygon.representative_point() for z in tech
             if z.rule == "must" and (not z.groups or "drains" in z.groups) and z.between(level.z - zn.GROUND_DOWN, level.z + level.height)]
    spots = [(float(p.x), float(p.y)) for p in spots]
    if not spots:
        return discharge

    def led(one):
        todo, here, out = list(spots), tuple(one["at"]), []
        while todo:
            here = min(todo, key=lambda p: (round(math.dist(p, here), 3), p))
            todo.remove(here)
            out.append(here)
        return dict(one, through=out)
    return dict(led(discharge), others=[led(one) for one in discharge.get("others") or ()])


def lines_in(plan, levels, floor):
    """(0.746) [(what it is, its network, a, b)] of everything a Plan lays, as zones.passes takes it: a run's place, a stack's."""
    out = [(("run", k), zn.GROUP_OF.get(run.system, "water"), a, b) for k, run in enumerate(plan.runs) for a, b in zip(run.points, run.points[1:])]
    for k, stack in enumerate(plan.stacks):
        out.append((("stack", k), "drains", (*stack.at, floor - FOOT), (*stack.at, levels[-1].z + levels[-1].height)))
    return out


def _in_zones(plan, levels, tech, floor):
    """(0.746) The notes of what was laid against the technical zones: what had no other way than a forbidden or a conditioned one, the stacks out of
    the courettes, the places not gone through."""
    lines, out = lines_in(plan, levels, floor), []
    for rule in ("forbidden", "conditioned"):
        by_zone = {}
        for f in zn.passes(lines, tech):
            if f.rule == rule:
                key = f.zone.id, f.group
                by_zone[key] = (f.zone, f.group, by_zone.get(key, (0, 0, 0.0))[2] + f.length)
        out += [("in_" + rule, {"zone": zone.name, "group": group, "m": m, "id": zone.id}) for zone, group, m in by_zone.values()]
    able = [z for z in tech if z.shaft and z.takes("drains")]
    far = lambda z, s: z.polygon.distance(Point(s.at))          # noqa: E731
    for k, stack in enumerate(plan.stacks):                     # (one of the lowest storey alone needs no courette)
        near = min((z for z in able if z.between(levels[stack.top].z, levels[stack.top].z + 1.0)), key=lambda z: (far(z, stack), z.id), default=None)
        if near is not None and not stack.shaft and stack.top > 0 and far(near, stack) <= zn.SHAFT_BY:
            out.append(("off_shaft", {"stack": k, "zone": near.name, "m": far(near, stack), "id": near.id}))
    used = {s.shaft for s in plan.stacks} | {d["id"] for c, d in out if c == "off_shaft"}
    if any(s.top > 0 for s in plan.stacks):
        out += [("no_use", {"zone": z.name, "id": z.id}) for z in able if z.id not in used]
    told = {(d["system"], d["zone"]) for code, d in plan.notes if code == "no_via"}
    out += [("no_via", {"system": None, "group": group, "zone": zone.name}) for zone, group in zn.not_passed(tech, lines)
            if not any(name == zone.name and zn.GROUP_OF.get(system) == group for system, name in told)]
    return out
