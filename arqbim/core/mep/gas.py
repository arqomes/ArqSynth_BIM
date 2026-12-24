"""(0.736) The gas of a building (docs/ARQSYNTH_AUTOMEP.md §7-M): where the pipe goes down to each appliance and where its tap is,
where what gives the gas stands against the outer wall, where each dwelling's meter goes, and the pipes' diameters by what the
appliances burn.

Pure placement and arithmetic; the pipes are laid by the program's own tree (plumbing.tree) and made by its services. The formulas
are Renouard's, as they are taught for gas networks in buildings; every figure is in docs/VALORES-A-CONFIRMAR.md §30. What nobody said
— the gas, its pressure, what an appliance burns — is not made up: without it no pipe is said to be sized. Nothing here says that an
installation is safe: that is for who is allowed to design, test and approve it."""

import math
from dataclasses import dataclass, field, replace

import numpy as np
from shapely.geometry import Point, Polygon

from . import plumbing as pl
from . import routes as rt
from . import zones as zn

BOTTLES, BOX, METER, COCK = "gas_bottles", "gas_box", "gas_meter", "gas_cock"
KINDS = (BOTTLES, BOX, METER, COCK)
SOURCES = ("bottles", "tank", "network")        # what gives it: bottles by the wall | a tank in the ground outside | the street's network
SIZES = {BOTTLES: (0.90, 0.45, 1.35), BOX: (0.35, 0.20, 0.49), METER: (0.34, 0.20, 0.42), COCK: (0.05, 0.05, 0.08)}     # m: w, d, h
BASE = {BOTTLES: 0.0, BOX: 0.60, METER: 1.20}   # m over the floor, the ground: its underside
INLET = 0.09                # m: a dwelling's meter takes the gas this far to one side of its middle, and gives it as far to the other
IN, Z, CORNER = 0.04, 2.30, 0.12    # m: the pipes' axis from the wall, over the floor (under the water's, over the doors), from a corner
HOME_Z = 2.22               # m: …from a dwelling's meter on: under what goes by to the others
LINE, HOME = (IN, Z, CORNER), (IN, HOME_Z, CORNER)
BESIDE = 0.06               # m: the pipe goes down this far beside its appliance
UNDER, OVER = 0.15, 0.12    # m: …to this much under its connection, or — straight over it — stops this much above
STRAIGHT = 0.10             # m: nearer than this to its connection along the wall, it comes down over it
OFF_WALL = 0.30             # m: an appliance farther than this from any wall is in the middle of the room
APART = 0.25                # m between two pipes that go down
COCK_Z, COCK_LEAST, COCK_MOST, COCK_REACH = 1.20, 1.00, 1.40, 0.80      # m over the floor: the tap's height, its least and its most;
#                                                                         from its appliance, the farthest
OFF_OPENING = 1.00          # m from what gives the gas to a door or a window, its frame counted: nearer, it is told (TO CONFIRM)
CLEAR = (OFF_OPENING + 0.12, 0.50, 0.15)    # …and to the hole in the wall, when it is put: as much as there can be
METER_REACH = 2.50          # m: from a dwelling's door to its meter
WALL_MOST = 1.00            # m: what stands farther than this from the building is not on its wall
OPEN_LEAST = 100.0          # cm²: a ventilation opening, told (it is not in the model)
WET, ASLEEP = ("sanitario",), ("quarto", "internamento", "camarata")
KEEP_OUT = ("garagem", "lixo")      # rooms no gas pipe should go through (with the lifts' shafts)
MIDDLE, IN_MIDDLE = 0.30, 6.0  # m from the walls on: the middle of a room, and what a metre through it costs more
IN_COMMON = 8.0             # what a metre of a dwelling's own pipe costs in the common parts: it goes in by the shortest way
BELOW = 0.50                # m: a floor this much under the street is below the ground

# ---------------------------------------------------------------- what is burnt


@dataclass(frozen=True)
class Gas:
    """A gas: the heat of a cubic metre (kWh, the lower), its density against the air's, and the one Renouard's formulas take."""
    kwh: float
    density: float
    corrected: float

    @property
    def heavy(self):
        return self.density > 1.0


GASES = {"natural": Gas(10.0, 0.65, 0.62), "propane": Gas(24.5, 1.55, 1.16), "butane": Gas(32.0, 2.00, 1.44)}      # (TO CONFIRM)
OF_SOURCE = {"bottles": ("butane", "propane"), "tank": ("propane",), "network": ("natural", "propane")}
PIPES = (("gas_cobre_15", 13.0), ("gas_cobre_18", 16.0), ("gas_cobre_22", 20.0), ("gas_cobre_28", 25.0), ("gas_cobre_35", 32.0),
         ("gas_cobre_42", 39.0), ("gas_cobre_54", 50.0))        # (the catalogue's, mm inside)
TRUNK, BRANCH = "gas_cobre_22", "gas_cobre_15"      # …what they are laid with while they cannot be sized
AIR = 1.01325               # bar
MEDIUM = 50.0               # mbar: from this on, the medium pressure's formula, loss and velocity
LOSS = {False: 1.5, True: 30.0}         # mbar: the most that may be lost to an appliance, at low and at medium pressure (TO CONFIRM)
FASTEST = {False: 10.0, True: 15.0}     # m/s (TO CONFIRM)
EXTRA = 1.2                 # the bends and tees count as so much more pipe
LIFT = 0.1293               # mbar lost or won with each metre climbed, by how much heavier or lighter than the air it is
HEATS = 25.0                # °C: what a water heater's litres a minute are given for (core/appliances.HEATERS)


def flow(gas, kw):
    """m³/h of a gas for so many kW."""
    return kw / GASES[gas].kwh


def heater_least(litres):
    """kW: the least a water heater of so many litres a minute burns — what the water takes, with nothing lost."""
    return litres * 4.186 * HEATS / 60.0


def loss(gas, length, m3h, inner, pressure):
    """mbar lost along `length` m of pipe `inner` mm wide by m3h m³/h, coming in at `pressure` mbar (Renouard)."""
    if m3h <= 0.0 or length <= 0.0:
        return 0.0
    part = GASES[gas].corrected * EXTRA * length * m3h ** 1.82 / inner ** 4.82
    if pressure < MEDIUM:
        return 23200.0 * part
    into = pressure / 1000.0 + AIR
    left = into * into - 48.6 * part
    return 1000.0 * (into - math.sqrt(left)) if left > 0.0 else pressure


def climb(gas, height):
    """mbar lost going up `height` m (won, when negative)."""
    return LIFT * (GASES[gas].density - 1.0) * height


def velocity(m3h, inner, pressure):
    return 354.0 * m3h / (inner * inner * (pressure / 1000.0 + AIR))


@dataclass
class Pipe:
    length: float
    rise: float                     # m: how much higher its far end is
    flow: float                     # m³/h
    size: int = 0                   # its place in PIPES
    fixed: bool = False             # …that is not to change


def lost(gas, pipes, path, pressure):
    """mbar lost along a path ([id])."""
    return sum(loss(gas, pipes[g].length, pipes[g].flow, PIPES[pipes[g].size][1], pressure) + climb(gas, pipes[g].rise) for g in path)


def size(gas, pipes, paths, pressure):
    """The pipes ({id: Pipe}) given their diameters: the smallest with which none is too fast and no appliance loses more than it may —
    `paths` {appliance: [id] from where the gas comes in} —, none thinner than what comes after it. {appliance: mbar lost}."""
    medium = pressure >= MEDIUM
    longest = max((sum(pipes[g].length for g in path) for path in paths.values()), default=0.0)
    each = LOSS[medium] / max(longest, 1e-6)
    last = len(PIPES) - 1
    for p in pipes.values():
        if not p.fixed:
            p.size = next((k for k, (_n, inner) in enumerate(PIPES) if velocity(p.flow, inner, pressure) <= FASTEST[medium]
                           and loss(gas, p.length, p.flow, inner, pressure) <= each * p.length + 1e-9), last)
    for _turn in range(last * len(pipes) + 1):
        worst = max(paths, key=lambda a: (round(lost(gas, pipes, paths[a], pressure), 9), str(a)), default=None)
        if worst is None or lost(gas, pipes, paths[worst], pressure) <= LOSS[medium] + 1e-9:
            break
        wider = [g for g in paths[worst] if not pipes[g].fixed and pipes[g].size < last]
        if not wider:
            break
        most = max(wider, key=lambda g: (loss(gas, pipes[g].length, pipes[g].flow, PIPES[pipes[g].size][1], pressure), str(g)))
        pipes[most].size += 1
    for path in paths.values():
        after = 0
        for g in reversed(path):
            if not pipes[g].fixed:
                pipes[g].size = max(pipes[g].size, after)
            after = max(after, pipes[g].size)
    return {a: lost(gas, pipes, path, pressure) for a, path in paths.items()}


def paths(nodes, start):
    """{(equipment, its port's index): [segments]} from `start` (a member of a network, the index of the port the gas comes in by), a
    network that is a tree."""
    out, seen, stack = {}, {start[0]}, [(start[0], start[1], [])]
    while stack:
        g, near, before = stack.pop()
        node = nodes[g]
        way = before + ([g] if node.kind == "segment" else [])
        for k, port in enumerate(node.ports):
            other = nodes.get(port.to[0]) if port.to and k != near else None
            if other is None:
                continue
            if other.kind == "equipment":
                out[port.to] = way
            elif other.id not in seen:
                seen.add(other.id)
                stack.append((other.id, port.to[1], way))
    return out


# ---------------------------------------------------------------- an appliance's own pipe

@dataclass
class Drop:
    """Where the pipe of an appliance goes down."""
    at: tuple                       # its axis in plan
    foot: tuple                     # …where it is before its connection, along the wall
    way: tuple                      # out of the wall
    straight: bool                  # it comes down over the connection


def _wall(outline, at, out):
    """((start, direction, length, inward normal), m along it) of the wall an appliance is against, or None."""
    best = None
    for a, d, length, n in pl._sides(outline):
        if float(np.dot(n, out)) < 0.7:
            continue
        s = float(np.dot(np.asarray(at, float) - a, d))
        gap = abs(float(np.dot(np.asarray(at, float) - a, n)))
        if gap <= OFF_WALL and -0.05 <= s <= length + 0.05 and (best is None or gap < best[0] - 1e-9):
            best = (gap, (a, d, length, n), s)
    return best[1:] if best is not None else None


def drop(outline, at, out, port, width, price, taken=()):
    """The Drop of an appliance with the middle of its back at `at`, facing `out`, its connection at `port` (x, y), `width` wide; price(x, y):
    what a place on the wall costs; taken: [(x, y)] the other pipes that go down. None: it is against no wall, or there is no room."""
    found = _wall(outline, at, out)
    if found is None:
        return None
    (a, d, length, n), s = found
    here = float(np.dot(np.asarray(port, float) - a, d))
    ends = CORNER + pl.PAST - 0.06          # (room for its tee before the pipe's end)
    tries = [(s - width / 2 - BESIDE, 0.0), (s + width / 2 + BESIDE, 0.0), (here, 3.0)]
    best = None
    for k, (t, more) in enumerate(tries):
        if not ends <= t <= length - ends:
            continue
        spot = a + d * t + n * IN
        if any(math.dist(spot, p) < APART for p in taken):
            continue
        cost = more + price(tuple(spot)) + abs(t - here)
        if best is None or cost < best[0] - 1e-9:
            best = (cost, k, t, spot)
    if best is None:
        return None
    straight = abs(best[2] - here) < STRAIGHT
    foot = a + d * (best[2] if straight else here) + n * IN
    return Drop(tuple(map(float, best[3])), tuple(map(float, foot)), tuple(map(float, n)), straight)


def way_down(drop_, top, port):
    """[(x, y, z)] of an appliance's pipe: from the one along the wall at the height `top` down beside it, along the wall under its
    connection and up into it — or down over it."""
    x, y, z = port
    if math.dist(drop_.foot, (x, y)) < 0.005:           # (a meter's: right under it)
        return [(*drop_.at, top), (x, y, z)]
    if drop_.straight:
        return [(*drop_.at, top), (*drop_.at, z + OVER), (x, y, z)]
    return [(*drop_.at, top), (*drop_.at, z - UNDER), (*drop_.foot, z - UNDER), (x, y, z)]


def cock_height(low, high):
    """m over the floor of the tap on a pipe that goes down from `high` to `low`: where it is reached and seen; as near to it as can be."""
    return min(max(COCK_Z, low + 0.08), high - 0.10)


# ---------------------------------------------------------------- what gives it

@dataclass
class Stand:
    """Where what gives the gas is put."""
    back: tuple                     # the middle of its back, on the wall
    way: tuple                      # out of the wall
    outside: tuple                  # its pipe's axis there
    inside: tuple                   # …and inside
    room: str
    clear: float                    # m to the nearest door or window; None: there is none


def footprint_of(kind, back, way):
    """What it covers in plan (shapely)."""
    w, deep, _h = SIZES[kind]
    a, n = np.asarray(back, float), np.asarray(way, float)
    t = np.array((-n[1], n[0]))
    return Polygon([tuple(a + t * i * w / 2 + n * j * deep) for i, j in ((-1, 0), (1, 0), (1, 1), (-1, 1))])


def stands(places, kind, building, openings=(), standing=(), lot=None, dropped=(), lines=(), under=()):
    """[Stand] of `places` (entries.places of a pipe that comes in IN from the wall's two faces), the best first: flat against the wall, with
    nothing in its way, in the lot, as far from a door or window as there can be (CLEAR), and not where one was taken away.
    openings: [polygon]; standing: [polygon]; lines: [[(x, y)]] the rooms' own pipes, not to be met in the middle;
    under: [(polygon of a storey under the one it goes in at, [its openings])]: the pipe goes up along its wall."""
    good = []
    for place in places:
        out, into = np.asarray(place["outside"], float), np.asarray(place["inside"], float)
        n = out - into
        n = n / max(float(np.linalg.norm(n)), 1e-9)
        back = out - n * IN
        ring = footprint_of(kind, back, n)
        t = np.array((-n[1], n[0])) * SIZES[kind][0] / 2
        if any(building.distance(Point(*(back + t * i))) > 0.03 for i in (-1.0, 1.0)) or building.intersects(ring.buffer(-0.02)):
            continue
        if any(ring.intersects(p) for p in standing) or lot is not None and not lot.buffer(0.02).covers(ring):
            continue
        if any(math.dist(back, p) < 1.0 for p in dropped) or any(_met(into, line) for line in lines):
            continue
        rise = Point(*out).buffer(0.10)
        if any(poly.distance(Point(*out)) > IN + 0.03 or poly.contains(Point(*out)) or any(rise.intersects(o) for o in holes)
               for poly, holes in under):
            continue
        clear = min((ring.distance(o) for o in openings), default=None)
        good.append(Stand(tuple(map(float, back)), tuple(map(float, n)), tuple(map(float, out)), tuple(map(float, into)), place["room"], clear))
    for least in CLEAR:
        fine = [s for s in good if s.clear is None or s.clear >= least]
        if fine:
            return fine
    return good


def _met(p, line):
    """Whether a pipe that comes in here meets a room's own in its middle."""
    for a, b in zip(line, line[1:]):
        a, b = np.asarray(a, float), np.asarray(b, float)
        length = float(np.linalg.norm(b - a))
        d = (b - a) / max(length, 1e-9)
        s = float(np.dot(p - a, d))
        if float(np.linalg.norm(p - a - d * s)) < 0.06 and pl.SNAP < s < length - pl.SNAP:
            return True
    return False


def through(back, way, rooms):
    """((x, y) of the pipe outside, inside, the room) of something somebody put on an outer wall himself, or None: no room behind it.
    rooms: [(id, polygon)]."""
    a, n = np.asarray(back, float), np.asarray(way, float)
    from shapely.geometry import LineString
    ray = LineString([tuple(a + n * 0.05), tuple(a - n * (WALL_MOST + 0.5))])
    hits = [(d, k) for k, (_g, poly) in enumerate(rooms) for d in (_first(ray, poly),) if d is not None]
    if not hits:
        return None
    depth, k = min(hits)
    if depth - 0.05 > WALL_MOST:
        return None
    return tuple(map(float, a + n * IN)), tuple(map(float, a - n * (depth - 0.05 + IN))), rooms[k][0]


def _first(ray, shape):
    met = ray.intersection(shape)
    return None if met.is_empty else float(Point(ray.coords[0]).distance(met))


# ---------------------------------------------------------------- the pipes

def over_one_another(rooms):
    """([pl.Stack], {room: its place there}): the rooms that stand one over another share an upright pipe."""
    stacks, of, plans = [], {}, []
    for room in sorted(rooms, key=lambda r: (r.storey, pl._where(r), r.id)):
        poly = Polygon(room.outline).buffer(0)
        k = next((k for k, (storey, other) in enumerate(plans) if storey < room.storey and other.intersection(poly).area > 0.5), None)
        if k is None:
            at = poly.representative_point()
            stacks.append(pl.Stack((float(at.x), float(at.y)), "gas", room.storey))
            plans.append((room.storey, poly))
            k = len(stacks) - 1
        else:
            plans[k] = (room.storey, poly)
            stacks[k].top = room.storey
        stacks[k].rooms.append(room.id)
        of[room.id] = k
    return stacks, of


@dataclass
class Tree:
    """One lay of pipes: from what gives the gas, or from a dwelling's meter."""
    rooms: list                                     # [pl.Room], their fixtures at their pipes' feet
    entry: dict = None                              # {"points", "storey", "start"}; None: it goes on from `own`
    line: tuple = LINE
    shut: list = field(default_factory=list)        # [(storey, polygon)] rooms of others: not through them
    own: list = field(default_factory=list)         # [pl.Own]
    along: list = field(default_factory=list)       # [(storey, outline)] rooms along whose walls it is good to go, as near as it does
    dear: list = field(default_factory=list)        # [(storey, polygon)] rooms it may go through and is to leave at once


def lay(trees, levels):
    """The pl.Plan of these trees, one after another over the same storeys (each keeps off the uprights of those before)."""
    plan, ways = pl.Plan(), pl.Choice(ways="gas")
    if levels and levels[0].tech:                   # (0.746: the technical zones, as the gas finds them)
        levels = zn.for_levels(levels, levels[0].tech, "gas", (HOME_Z, Z))
    # (a pipe along a wall is on the edge of where it counts as in it)
    levels = pl.priced([replace(v, zones=[(z.buffer(-0.01) if kind in ("partition", "bearing") else z, kind) for z, kind in v.zones]) for v in levels], ways)
    angle = levels[0].water.angle if levels else 0.0
    for tree in trees:
        up = [(min(a[2], b[2]), max(a[2], b[2]), rt.square(a, 0.06, angle)) for r in plan.runs for a, b in zip(r.points, r.points[1:])
              if math.dist(a[:2], b[:2]) < 1e-6]
        here = []
        for k, v in enumerate(levels):
            shut = [p for storey, p in tree.shut if storey == k]
            boxes = [box for low, high, box in up if low < v.z + v.height and high > v.z]
            rooms = [Polygon(outline).buffer(0) for storey, outline in tree.along if storey == k]
            near = [p.buffer(-tree.line[0], join_style=2) for p in rooms]
            beside = [tuple(p[:2]) for n in near for g in getattr(n, "geoms", [n]) if not g.is_empty for p in g.exterior.coords[:-1]]
            zones = [(p, rt.FORBIDDEN) for p in shut] + [(p, IN_COMMON) for storey, p in tree.dear if storey == k]
            zones += [(g, IN_MIDDLE) for g in (p.buffer(-MIDDLE) for p in rooms) if not g.is_empty]
            here.append(replace(v, solids=list(v.solids) + [(p, rt.FORBIDDEN) for p in shut] + [(Polygon(b), rt.FORBIDDEN) for b in boxes],
                                water=replace(v.water, lines=list(v.water.lines) + beside, boxes=list(v.water.boxes) + boxes,
                                              zones=list(v.water.zones) + zones)))
        pl.tree(plan, "gas", tree.rooms, here, tree.entry, over_one_another(tree.rooms), tree.own, ways, tree.line)
    return plan
