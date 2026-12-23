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
from .sewer import Cover, EARTH, Site, lines_of, spots

STACK_IN = 0.15             # m: a stack's axis from each wall of its corner
COLD_IN, HOT_IN = 0.10, 0.16        # m: the water pipes' axes from the wall
COLD_Z, HOT_Z = 2.40, 2.50  # m over the storey: under a usual ceiling's void, over the doors
UNDER_NEXT = 0.45           # m: …and at least this under the next storey's level
CORNER = 0.32               # m: a room's pipe ends this far from the corner (a stack may stand in it)
PAST = 0.20                 # m: …and goes this far past the last fixture on it (room for its tee)
SHORTEST = 0.60             # m: a room's pipe is this long at the least
SHARE = 0.60                # m: a stack this near a room (behind its wall) serves it too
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


@dataclass
class Stack:
    at: tuple
    system: str                         # "sewage" (a WC on it) | "waste"
    top: int                            # the highest storey it serves
    rooms: list = field(default_factory=list)
    through: list = field(default_factory=list)     # rooms it goes through, down or up to the roof, and does not serve


@dataclass
class Run:
    """A pipe laid in one go: water, from where it comes to where it goes; a drain, from the stack down."""
    system: str
    points: list                        # [(x, y, z)]
    start: tuple = ("open",)            # ("open",) | ("join", run) at its end | ("tee", run) on it at points[0] |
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
        p, out = np.asarray(f.at, float), np.asarray(f.out, float)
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


def stacks(rooms, levels, every=False, choice=USUAL):
    """([Stack], {room id: the index of its stack}): from the highest storey down, each room with drains takes the stack
    that already comes down in it or behind its wall (not behind it, when the Choice is of its own), else a new one in its
    best corner. every: for the drains that are joined already too — which rooms stand one over another, whatever is there
    to be made."""
    polygons = {r.id: Polygon(r.outline) for r in rooms}
    out, of = [], {}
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
        if shared is not None and (best is None or shared[0] <= best[3] + NEW_STACK + 1e-9):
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
        s.through = [r.id for r in rooms if r.id not in s.rooms and polygons[r.id].contains(Point(s.at))]
    return out, of


def _blocked(at, level):
    here = Point(float(at[0]), float(at[1]))
    return any(cost >= rt.FORBIDDEN and polygon.contains(here) for polygon, cost in level.solids)


# ---------------------------------------------------------------- the water

class _Water:
    """One system's tree being laid (cold, or the hot of one heater)."""

    def __init__(self, plan, system, levels, inset, height, own=(), bend=rt.BEND):
        self.plan, self.system, self.levels, self.inset, self.height = plan, system, levels, inset, height
        self.bend = bend
        self.laid = {}                              # storey -> [rt.Laid], their key the run's index
        self.of = {}                                # a riser's index -> the runs that leave it
        self.rooms = {}                             # storey -> [(room id, the pieces of its pipe, its fixtures' places)]
        for pipe in own:                            # (what is there already: it goes on from it)
            if pipe.system == system:
                self.laid.setdefault(pipe.storey, []).append(rt.Laid(tuple(pipe.a), tuple(pipe.b), [], ("own", pipe.key)))

    def z(self, storey):
        level = self.levels[storey]
        return level.z + min(self.height, max(level.height, 2.0) - UNDER_NEXT + (self.height - COLD_Z))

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
        for a, b in zip(at, at[1:]):
            if math.dist(a[:2], b[:2]) > 1e-6:
                self.laid.setdefault(storey, []).append(rt.Laid(a[:2], b[:2], [], index, drops))
        return index

    def others(self, storey, room=None):
        """What is, or will be, along the walls of this storey, but for one room's own: a way may cross it, not lie on
        it."""
        return [piece for name, pieces, _places in self.rooms.get(storey, ()) if name != room for piece in pieces]

    def reach(self, options, storey, start=None, start_way=None, taken=()):
        """The cheapest way to one of the lines `options` ([[(2,)…]]): (its points and the line's after it, the run it
        leaves or None), or None."""
        best = None
        for line in options:
            onward = np.asarray(line[1], float) - np.asarray(line[0], float) if len(line) > 1 else None
            if onward is not None:
                onward = onward / float(np.linalg.norm(onward))
            others = [s for s in taken if not (len(line) > 1 and _same(s, line))]
            found = rt.way(self.levels[storey].water, line[0], self.laid.get(storey, ()) if start is None else (),
                           start, start_way, onward, MIN_WATER, others, bend=self.bend)
            if found is not None and (best is None or found.cost < best[0] - 1e-9):
                best = (found.cost, list(found.points) + [tuple(p) for p in line[1:]], found.laid)
        return None if best is None else (_straight(best[1]), best[2].key if best[2] is not None else None)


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


def _attached(at, line, storey):
    """`line` starting from the riser at `at` (2,): from it, or straight to it — None when it is too far for that."""
    gap = math.dist(at, line[0])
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


def _water(plan, system, rooms, levels, root, entry=None, groups=None, own=(), choice=USUAL, line=None):
    """The tree of one system over the storeys. rooms: those it has to get to (the heater's, for the hot, first: `root` its
    id); root None and an `entry` ({"points": [(x, y, z)…], "storey"}): from there; neither: it starts, open, at the
    first room of the lowest storey. groups: ([Stack], {room id: index}) which rooms stand one over another; own: [Own]
    pipes of the system there are: it goes on from them (no root, no entry). line (0.736): how far from the wall its pipes run, how
    high, and how far from a corner they stop; None: as this system's."""
    over, group_of = groups or (plan.stacks, plan.stack_of)
    inset, height, corner = line or ((COLD_IN, COLD_Z) if system == "cold" else (HOT_IN, HOT_Z)) + (CORNER,)
    tree = _Water(plan, system, levels, inset, height, own, PRICES[choice.ways or "usual"]["bend"])
    lines = {}
    for room in rooms:
        wanted = [f for f in room.fixtures if system in f.systems]
        line, _corners = main_line(room.outline, wanted, inset, corner)
        if line is None:
            plan.notes.append(("no_line", {"room": room.id, "system": system}))
        else:
            lines[room.id] = line
    rooms = sorted((r for r in rooms if r.id in lines), key=lambda r: (r.storey, _where(r), r.id))
    if not rooms:
        return
    for room in rooms:
        line = [tuple(p) for p in lines[room.id]]
        tree.rooms.setdefault(room.storey, []).append((room.id, list(zip(line, line[1:])), [
            p for p in (_foot(f.at, line) for f in room.fixtures if system in f.systems) if p is not None]))
    by_id = {r.id: r for r in rooms}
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
    items, coupled, rooted = [], {}, None
    for (_name, group, up), members in sorted(risers.items(), key=lambda i: (
            (0, i[0][1]) if isinstance(i[0][1], int) else (1, min(_where(r) for r in i[1])), not i[0][2])):
        under = [r for r in rooms if r.storey == ground and group_of.get(r.id, r.id) == group]
        # (of the ground's rooms it could go on from, the one nearest to those it serves)
        here = min(under, default=None, key=lambda r: (round(sum(min(math.dist(a, b) for a in _ends(lines[r.id])
                                                                     for b in _ends(lines[m.id])) for m in members), 2), _where(r)))
        top = min(members, key=lambda r: (-r.storey if up else r.storey, _where(r), r.id))
        model = here or top
        ends = [lines[model.id][0], lines[model.id][-1]]
        spans = range(min(ground, top.storey), max(ground, top.storey) + 1)
        stack = over[group_of[model.id]].at if model.id in group_of else ends[0]
        # (away from the stack: the drains going to it are not crossed; not before a window, nor in a beam)
        ends.sort(key=lambda e: (_in_the_way(e, levels, spans), -math.dist(e, stack)))
        at = ends[0 if (up or here is None or (_name, group, True) not in risers) else 1]     # (two: one at each end)
        if here is not None and here.id != root and (here.id, not up) not in coupled:
            coupled[(here.id, up)] = (at, members, up)      # (it goes up from the end of that room's own pipe)
        elif here is not None and here is first and not tree.laid and rooted is None:
            rooted = (at, members, up)                      # (…of the heater's own)
        else:
            items.append(("riser", str(group) + ("+" if up else "-"), [[at]], (at, members, up)))
    for room in rooms:
        if room.storey != ground or room is first:
            continue
        line = lines[room.id]
        pair = coupled.get((room.id, True)) or coupled.get((room.id, False))
        options = [line, line[::-1]]
        if pair is not None:
            options = [o for o in options if math.dist(o[-1], pair[0]) < 1e-6]
        items.append(("room", room.id, options, pair))

    taken = tree.others(ground)
    origin, begin = None, None
    if tree.laid.get(ground):
        run = tree.laid[ground][0]
        origin = tuple((np.asarray(run.a) + np.asarray(run.b)) / 2)
    elif first is not None:
        line = lines[first.id]
        if rooted is not None and math.dist(line[-1], rooted[0]) > 1e-6:
            line = line[::-1]
        index = tree.add(line, ground, ("open",), [first.id])
        origin = line[0]
        if rooted is not None:
            _riser(tree, plan, lines, ("join", index), rooted, ground)
    elif entry is not None:
        points = [tuple(p) for p in entry["points"]]
        origin = points[-1][:2]
        near = [i for i in items if i[3] is not None and i[3][2] and ground == entry["storey"]
                and math.dist(i[3][0], origin) <= PAST + NEAR]
        if near:                                    # (it goes on up from there, and serves what stands over it)
            kind, name, _options, (_at, members, _up) = min(near, key=lambda i: (round(math.dist(i[3][0], origin), 6),
                                                                                 _spot(i[3][0]), i[1]))
            items = [i for i in items if (i[0], i[1]) != (kind, name)]
            serves = members + ([by_id[name]] if kind == "room" else [])
            top = max(r.storey for r in serves)
            points[-1] = (*origin, tree.z(top))
            plan.runs.append(Run(system, points, entry.get("start", ("open",)), top, [], "entry"))
            begin = (len(plan.runs) - 1, origin, "tee")
            _serve(tree, plan, lines, begin[0], origin, serves, True)
            if tree.laid.get(ground):               # (the others leave from the ground room's pipe)
                begin = None
        else:
            points[-1] = (*origin, tree.z(ground))
            points = [p for k, p in enumerate(points) if not k or math.dist(p, points[k - 1]) > 1e-6]     # (0.736: in at that height already)
            plan.runs.append(Run(system, points, entry.get("start", ("open",)), ground, [], "entry"))
            begin = (len(plan.runs) - 1, origin, "join")
    else:                                           # (no entry said: the ground's biggest room starts it)
        head = min((i for i in items if i[0] == "room"), key=lambda i: (-len(by_id[i[1]].fixtures), _where(by_id[i[1]]), i[1]))
        items.remove(head)
        index = tree.add(head[2][0], ground, ("open",), [head[1]])
        origin = head[2][0][0]
        if head[3] is not None:
            _riser(tree, plan, lines, ("join", index), head[3], ground)
    for kind, name, options, up in sorted(items, key=lambda i: (round(min(math.dist(origin, o[0]) for o in i[2]), 6), _spot(i[2][0][0]), i[1])):
        straight = [_attached(begin[1], o, levels[ground].water) for o in options if len(o) > 1] if begin else []
        found = next(((points, None) for points in straight if points is not None), None) \
            or tree.reach(options, ground, begin[1] if begin else None, None, taken)
        if found is None:
            plan.notes.append(("no_way", {"system": system, "rooms": [name] if kind == "room" else
                                          [r.id for r in up[1]]}))
            continue
        points, leaves = found
        start = (begin[2], begin[0]) if begin else ("tee", leaves)
        if len(points) < 2:                         # (the riser stands where the water comes in)
            index = begin[0]
        else:
            index = tree.add(points, ground, start, [name] if kind == "room" else [])
            begin = None
        if up is not None:
            _riser(tree, plan, lines, ("join", index), up, ground)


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


def _riser(tree, plan, lines, start, what, ground):
    """The upright pipe and what leaves it on each storey."""
    at, members, up = what
    last = max((r.storey if up else -r.storey) for r in members) * (1 if up else -1)
    plan.runs.append(Run(tree.system, [(*at, tree.z(ground)), (*at, tree.z(last))], start, last, [], "riser"))
    _serve(tree, plan, lines, len(plan.runs) - 1, at, members, up)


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
                points, begin = found[0], ("tee", found[1])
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
    what a tee asks for)], the first that finds a way. None: it costs more than `most`, whatever comes after."""
    todo = sorted(range(len(plan.stacks)), key=lambda k: (math.dist(plan.stacks[k].at, discharge["at"]), k))
    laid, grown, lengths, lost, cost = [], [], {}, [], 0.0

    def way(k, least, room):
        return rt.way(ground, plan.stacks[k].at, laid, tuple(discharge["at"]) if not laid else None, None, None, least, tee_room=room,
                      start_shut=discharge.get("way"))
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
        points = _straight(found.points)
        parent, before = None, 0.0
        if found.laid is not None:
            parent, before = found.laid.key[0], found.laid.key[1] + math.dist(found.laid.a, points[0])
            found.laid.tees.append(points[0])
        index, far = len(grown), before
        for a, b in zip(points, points[1:]):
            laid.append(rt.Laid(a, b, [], (index, far)))
            far += math.dist(a, b)
        grown.append((k, points, parent, before))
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
    goes through on its way in (core/mep/supply.Chain); site (0.731): the building and its ground (core/mep/sewer.Site)."""
    plan = Plan()
    levels = priced(levels, choice)
    groups = stacks(rooms, levels, every=True, choice=choice)
    if "drains" in wanted:
        plan.stacks, plan.stack_of = stacks(rooms, levels, choice=choice)
    wet = [r for r in rooms if any(f.systems for f in r.fixtures)]
    angle = levels[0].water.angle
    around = [rt.square(at, STACK_BOX, angle) for at in sorted({s.at for s in plan.stacks + groups[0]})]
    levels = [replace(v, water=replace(v.water, boxes=list(v.water.boxes) + around)) for v in levels]   # (the stacks)
    if "drains" in wanted and plan.stacks:
        if discharge is None:
            plan.notes.append(("no_discharge", {}))
        else:
            _collectors(plan, levels, ground or rt.Storey(), discharge, floor if floor is not None else levels[0].z, site)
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
            _water(plan, "cold", cold, levels, None, None if there else entry, groups, there, choice)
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
                   groups, there, choice)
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
                _water(plan, "hot", [heater] + served[heater.id], levels, heater.id, None, groups, (), choice)
    for k, stack in enumerate(plan.stacks):
        if stack.through and "drains" in wanted:
            plan.notes.append(("through", {"stack": k, "rooms": stack.through}))
    return plan
