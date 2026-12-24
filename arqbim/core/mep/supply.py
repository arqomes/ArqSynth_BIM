"""(0.730) The way the water takes through a building's tanks and pump, and where these stand (docs/ARQSYNTH_AUTOMEP.md §7-G).

Two things, both plan and height only, deterministic:

- `place_ground`, `place_inside`, `place_roof`: where a row of them goes — beside the wall the water comes in through, in a
  room with an outer wall, over the building — each with its back, where all the connections are, to a lane left for pipes;
- `feeds`: the runs that join what stands there, wherever the architect has it now: the mains to the first, each to the
  next, and where the house's own network starts from the last one (core/mep/plumbing.py goes on from there).

    scheme          the water's way
    "ground"        mains → tank below → pump → house
    "roof"          mains → tank over the building → house, by its height
    "roof_pump"     mains → tank over the building → pump beside it → house
    "both"          mains → tank below → pump → tank over the building → house
    "pump"          mains → pump → house

Nothing here is sized."""

import math
from dataclasses import dataclass, field, replace

import numpy as np
from shapely.geometry import Point, Polygon

from . import entries
from . import zones as zn
from . import plumbing as pl
from . import routes as rt

SCHEMES = {"ground": ("low", "pump"), "roof": ("high",), "roof_pump": ("high", "high_pump"),
           "both": ("low", "pump", "high"), "pump": ("pump",)}
LANE = 0.20                 # m: the pipes' axis from the wall, and from the connections: as far as a pipe goes before it turns
GAP = 2 * LANE              # m: a tank's or a pump's back from the wall
BETWEEN = 0.25              # m between two of them
ASIDE = 0.15                # m: from the last one's side to the pipe that goes into the house
FRONT = 0.60                # m free before them: to use, clean and take away
EDGE = 0.60                 # m: nothing on a roof nearer than this to its edge
DOOR = 0.90                 # m: kept free before a door or a window
UNDER = 0.40                # m under the ground: the pipes that cross it
FAR = 1.20                  # m: two connections outside farther than this are joined under the ground
OVER_ROOF = 0.15            # m: a pipe's axis over the roof
FEED_UNDER = 0.10           # m: the pipe that goes on to the roof runs this far under the cold water of the storey
RAISED = 1.80               # m over the ground: what stands higher, in no room, is on a roof
BESIDE = 0.25               # m: a riser from a stack
SPOT_STEP = 0.10            # m: the places tried along a wall
NEAR = 0.10                 # …and on a roof: this much a metre away from the middle of what it serves, against its supports


@dataclass
class Station:
    """A tank or a pump, as it stands."""
    id: str
    tank: bool
    cold: tuple                         # (x, y, z) where the water goes in
    outlet: tuple                       # …and comes out
    way: tuple                          # the way out of its back, where both are (2,)
    base: float                         # z of what it stands on
    storey: int = 0                     # the storey it is in — on a roof, the one under it
    raised: bool = False
    room: str = None
    ring: list = field(default_factory=list)        # its corners in plan
    cold_free: bool = True              # nothing that stays is joined there
    outlet_free: bool = True


@dataclass
class Chain:
    """What the runs between them find."""
    stations: list = field(default_factory=list)
    ground: rt.Storey = field(default_factory=rt.Storey)            # round the building, on its ground
    roof: rt.Storey = field(default_factory=rt.Storey)              # over it
    inside: dict = field(default_factory=dict)                      # {storey: rt.Storey near its floor}
    gates: dict = field(default_factory=dict)                       # what entries.place wants: footprint, rooms, openings, closed
    side: str = ""                                                  # the side the water comes in by, when said
    floor: float = 0.0                                              # z of the ground
    barred: object = None                                           # (0.746) the plan (shapely) the water does not come in through


def in_order(stations):
    """([Station] in the way of the water, [those left out: a second tank or pump at the same level])."""
    out, rest = [], []
    for raised, tank in ((False, True), (False, False), (True, True), (True, False)):
        mine = sorted((s for s in stations if s.raised == raised and s.tank == tank), key=lambda s: s.id)
        out += mine[:1]
        rest += mine[1:]
    return out, rest


def _before(at, way):
    """The point a pipe turns at on its way out of a connection."""
    return (at[0] + way[0] * LANE, at[1] + way[1] * LANE)


def _clean(points):
    """The points with no two in one place, none in the middle of a straight run, and no run that goes back over itself."""
    out = []
    for p in points:
        p = tuple(float(v) for v in p)
        while len(out) > 1 and math.dist(out[-1], p) > 1e-6:
            u, v = np.subtract(out[-1], out[-2]), np.subtract(p, out[-1])
            if float(np.linalg.norm(np.cross(u, v))) > 1e-6 * float(np.linalg.norm(u)) * float(np.linalg.norm(v)):
                break
            out.pop()
        if not out or math.dist(out[-1], p) > 1e-6:
            out.append(p)
    return out


def _across(space, a, b, taken=()):
    """The way in plan from a to b (2,), or None."""
    if math.dist(a, b) < 1e-6:
        return [tuple(a)]
    found = rt.way(space, tuple(b), (), tuple(a), None, None, pl.MIN_WATER, taken)
    return [tuple(p) for p in found.points] if found is not None else None


def _between(space, a, za, b, zb, z=None, taken=()):
    """The points from over (or under) a at za to b at zb: across at height z (None: the lower of the two)."""
    way = _across(space, a, b, taken)
    if way is None:
        return None
    z = min(za, zb) if z is None else z
    return [(*a, za)] + [(*p, z) for p in way] + [(*b, zb)]


def _ceiling(level, under=0.0):
    return level.z + min(pl.COLD_Z, max(level.height, 2.0) - pl.UNDER_NEXT) - under


class _Feeds:
    def __init__(self, plan, chain, rooms, levels, stacks):
        self.plan, self.chain, self.rooms, self.levels, self.stacks = plan, chain, rooms, levels, stacks
        self.roof = replace(chain.roof, boxes=list(chain.roof.boxes) + [        # (the stacks go up through it, for their air)
            rt.square(s, pl.STACK_BOX, chain.roof.angle) for s in stacks])
        self.polygons = {r.id: Polygon(r.outline) for r in rooms}
        self.risen = []                                 # [(where a pipe goes up through the building (2,), from, to)]
        self.used = {}                                  # {a place outside: [((2,), (2,))] the pipes laid across it}
        self.order = in_order(chain.stations)[0]

    def add(self, points, start, storey, to=None, kind="feed"):
        self.plan.runs.append(pl.Run("cold", _clean(points), start, storey, [], kind, to=to))
        return len(self.plan.runs) - 1

    @staticmethod
    def place(station):
        return "roof" if station.raised else "ground" if station.room is None else station.storey

    def taken(self, station, but=()):
        """The pipes a new one keeps off where the station is: those laid there, and those that go from each to the next."""
        place, out = self.place(station), list(self.used.get(self.place(station), ()))
        for a, b in zip(self.order, [*self.order[1:], None]):
            if self.place(a) == place and a.id not in but:
                start = _before(a.outlet, a.way)
                out.append((start, _before(b.cold, b.way) if b is not None and self.place(b) == place else start))
        return out

    def use(self, station, points):
        flat = [tuple(p[:2]) for p in points or ()]
        self.used.setdefault(self.place(station), []).extend((a, b) for a, b in zip(flat, flat[1:]) if math.dist(a, b) > 1e-6)

    def space(self, station):
        return self.roof if station.raised else self.chain.ground if station.room is None else \
            self.chain.inside.get(station.storey) or rt.Storey()

    def gate(self, at, side=None):
        """Where the pipe that comes from `at` (outside, 2,) goes into the house: (by the wall, inside) or None."""
        sides = [side or self.chain.side] if side or self.chain.side else list(entries.SIDES)
        best = None
        for one in sides:
            found = next(iter(zn.clear_of(entries.places(one, self.chain.ground.angle, towards=[at], **self.chain.gates), self.chain.barred)), None)
            if found is not None:
                n = entries.outward(one, self.chain.ground.angle)
                by = np.asarray(found["outside"]) - n * (entries.OUT_WATER - LANE)
                price = math.dist(by, at)
                if best is None or price < best[0] - 1e-9:
                    best = (price, tuple(map(float, by)), found["inside"])
        return best[1:] if best is not None else None

    def into(self, station):
        """From a station on the ground into the building: ([points] up to the place it rises to the ceiling from, that
        place (2,), its storey), or None."""
        out = _before(station.outlet, station.way)
        z = station.outlet[2]
        if station.room is not None:
            return [station.outlet, (*out, z)], out, station.storey
        gate = self.gate(out)
        if gate is None:
            return None
        by, inside = gate
        high = self.levels[0].z + entries.HEIGHT
        deep = self.chain.floor - UNDER if math.dist(out, by) > FAR else None
        way = _between(self.chain.ground, out, z, by, high, deep, self.taken(station, (station.id,)))
        if way is None:
            return None
        self.use(station, way)
        return _clean([station.outlet, *way, (*inside, high)]), inside, 0

    def riser_spot(self, at, storey, towards):
        """Where the pipe to the roof goes up through the storeys: the corner of a room with fixtures, or right where it is."""
        top = len(self.levels) - 1
        tries = [tuple(at)]
        for room in self.rooms:
            if room.fixtures and room.storey >= storey:
                tries += [tuple(map(float, spot)) for spot, _corner in pl._corner_spots(room.outline)]
        best = None
        for spot in tries:
            if any(math.dist(spot, s) < BESIDE for s in self.stacks) or any(
                    pl._blocked(spot, self.levels[k]) for k in range(storey, top + 1)):
                continue
            price = math.dist(spot, at) + 0.5 * math.dist(spot, towards) + pl._in_the_way(spot, self.levels, range(storey, top + 1))
            for k in range(storey, top + 1):            # (in a bedroom, or away from the walls: seen, and in the way)
                inside = next((r for r in self.rooms if r.storey == k and self.polygons[r.id].contains(Point(spot))), None)
                if inside is not None:
                    price += (4.0 if inside.use in pl.LIVING else 0.0) + (
                        4.0 if self.polygons[inside.id].exterior.distance(Point(spot)) > pl.WALL_REACH else 0.0)
            if best is None or price < best[0] - 1e-9:
                best = (price, spot)
        return best[1] if best is not None else None

    def lift(self, points, at, storey, start, to):
        """The water already at `at` (2,), near the floor of a storey, taken up through the building to a station over it."""
        roof = _before(to.cold, to.way)
        spot, low = self.riser_spot(at, storey, roof), _ceiling(self.levels[storey], FEED_UNDER)
        high = to.base + OVER_ROOF
        over = _between(self.roof, spot, high, roof, to.cold[2], None, self.taken(to)) if spot is not None else None
        lines = [piece for r in self.rooms if r.storey == storey for piece in self._line(r)]
        across = _across(self.levels[storey].water, at, spot, lines) if over is not None else None
        if across is None:
            self.plan.notes.append(("no_lift", {"station": to.id}))
            return
        self.use(to, over)
        rest, end = [*over, to.cold], ("port", to.id, "cold")
        self.risen.append((spot, low, high))
        if len(across) < 2:                             # (it goes up right there)
            self.add([*points, (*at, low), *rest], start, storey, end)
            return
        index = self.add([*points, *((*p, low) for p in across)], start, storey)
        self.add([(*spot, low), *rest], ("join", index), len(self.levels) - 1, end)

    def _line(self, room):
        wanted = [f for f in room.fixtures if "cold" in f.systems]
        line, _corners = pl.main_line(room.outline, wanted, pl.COLD_IN)
        return list(zip(line, line[1:])) if line is not None else []

    # ------------------------------------------------------------ the pieces of the chain

    def mains(self, first, entry):
        """From the street to the first of them."""
        if not first.cold_free:
            return
        to, by, z = ("port", first.id, "cold"), _before(first.cold, first.way), first.cold[2]
        if first.raised:
            if entry is None:
                self.plan.notes.append(("no_entry", {}))
                return
            points = [tuple(p) for p in entry["points"]]
            self.lift(points[:-1], points[-1][:2], entry["storey"], ("open",), first)
            return
        if first.room is None:
            self.add([(*by, self.chain.floor - UNDER), (*by, z), first.cold], ("open",), 0, to)
            return
        # (in a room: straight through the wall behind it, or by the side the water comes in by)
        height, out = self.levels[first.storey].z + entries.HEIGHT, None
        for k in range(1, 16):
            p = (by[0] + first.way[0] * 0.1 * k, by[1] + first.way[1] * 0.1 * k)
            if not self.chain.gates["footprint"].contains(Point(p)):
                out = (p[0] + first.way[0] * entries.OUT_WATER, p[1] + first.way[1] * entries.OUT_WATER)
                break
        if out is not None:
            self.add([(*out, height), (*by, height), (*by, z), first.cold], ("open",), first.storey, to)
            return
        low = _ceiling(self.levels[first.storey], FEED_UNDER)
        way = _across(self.levels[first.storey].water, entry["points"][-1][:2], by) \
            if entry is not None and entry["storey"] == first.storey else None
        if way is None:
            self.plan.notes.append(("no_mains", {"station": first.id}))
            return
        self.add([*entry["points"][:-1], *((*p, low) for p in way), (*by, z), first.cold], ("open",), first.storey, to)

    def link(self, a, b):
        """From one to the next."""
        if not (a.outlet_free and b.cold_free):
            return
        start, to = ("port", a.id, "outlet"), ("port", b.id, "cold")
        if b.raised and not a.raised:
            found = self.into(a)
            if found is None:
                self.plan.notes.append(("no_gate", {"station": a.id}))
            else:
                self.lift(*found, start, b)
            return
        out, by, way = _before(a.outlet, a.way), _before(b.cold, b.way), None
        if a.raised == b.raised and (a.room is None) == (b.room is None) and a.storey == b.storey:
            deep = self.chain.floor - UNDER if a.room is None and not a.raised and math.dist(out, by) > FAR else None
            way = _between(self.space(a), out, a.outlet[2], by, b.cold[2], deep, self.taken(a, (a.id,)))
        if way is None:
            self.plan.notes.append(("no_link_supply", {"stations": [a.id, b.id]}))
            return
        self.use(a, way)
        self.add([a.outlet, *way, b.cold], start, a.storey, to)

    def house(self, last):
        """Where the house's own network starts: the entry of its tree, or None."""
        start = ("port", last.id, "outlet")
        if not last.raised:
            found = self.into(last)
            if found is None:
                self.plan.notes.append(("no_gate", {"station": last.id}))
                return None
            points, at, storey = found
            return {"points": [*points, (*at, points[-1][2])], "storey": storey, "start": start}
        out, storey, high = _before(last.outlet, last.way), last.storey, last.outlet[2]
        level, tries = self.levels[storey], [out]
        for room in self.rooms:
            if room.storey == storey:
                tries += [tuple(p) for piece in self._line(room) for p in piece]
        best = None
        for spot in tries:
            room = next((r for r in self.rooms if r.storey == storey and self.polygons[r.id].contains(Point(spot))), None)
            if room is None or pl._blocked(spot, level) or any(math.dist(spot, s) < pl.STACK_BOX + 0.02 for s in self.stacks) \
                    or any(math.dist(spot, r[0]) < BESIDE for r in self.risen):
                continue
            price = math.dist(out, spot) + pl._in_the_way(spot, self.levels, [storey])
            if self.polygons[room.id].exterior.distance(Point(spot)) > pl.WALL_REACH:
                price += 3.0 + (2.0 if room.use in pl.LIVING else 0.0)
            if best is None or price < best[0] - 1e-9:
                best = (price, spot)
        way = _between(self.roof, out, high, best[1], high, None, self.taken(last, (last.id,))) if best is not None else None
        if way is None:
            self.plan.notes.append(("no_drop", {"station": last.id}))
            return None
        return {"points": [last.outlet, *way, (*best[1], high)], "storey": storey, "start": start}


def feeds(plan, chain, rooms, levels, stacks, entry, wants=True):
    """The runs of `chain` added to the plan. entry: where the water comes in from the street, when it is known; wants:
    there is a house network to be fed. Returns (that network's entry — None: it does not start here —, [(where a pipe goes
    up through the building (2,), from, to)] for the others to keep out of)."""
    extra = in_order(chain.stations)[1]
    if extra:
        plan.notes.append(("extra_station", {"stations": [s.id for s in extra]}))
    made = _Feeds(plan, chain, rooms, levels, stacks)
    order = made.order
    made.mains(order[0], entry)
    for a, b in zip(order, order[1:]):
        made.link(a, b)
    house = None
    if wants and order[-1].outlet_free:
        house = made.house(order[-1])
    elif wants:
        plan.notes.append(("supply_taken", {"station": order[-1].id}))
    return house, made.risen


# ---------------------------------------------------------------- where they stand

@dataclass
class Item:
    """A tank or a pump to be put somewhere."""
    key: str                            # "low" | "pump" | "high" | "high_pump"
    w: float
    d: float
    h: float
    cold: float                         # x of its connections, from its left side
    outlet: float
    deep: float = 0.0                   # m under the ground: how deep it goes


@dataclass
class Spot:
    key: str
    back: tuple                         # the middle of its back, in plan
    angle: float                        # degrees


def _frame(n):
    """(x, y) of things whose back is to a wall that faces n."""
    return np.array((n[1], -n[0])), np.asarray(n, float)


def _ring(origin, x, y, x0, x1, y0, y1):
    return [tuple(map(float, origin + x * a + y * b)) for a, b in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]


def _row(items, end):
    """[(item, x of its left side)] of the items side by side, the last one's right side at `end`."""
    out = []
    for item in reversed(items):
        out.append((item, end - item.w))
        end = out[-1][1] - BETWEEN
    return out[::-1]


def _turned(x):
    return math.degrees(math.atan2(float(x[1]), float(x[0])))


def _spots(placed, origin, x, y, gaps):
    return [Spot(item.key, tuple(map(float, origin + x * (left + item.w / 2) + y * gaps[item.key])), _turned(x))
            for item, left in placed]


def _faces(openings, n, reach):
    """The openings' own places and what is before them on the side n (polygons)."""
    out = []
    for polygon in openings:
        corners = [np.asarray(p, float) for p in polygon.exterior.coords[:-1]]
        out.append(Polygon([*corners]).union(Polygon([p + np.asarray(n, float) * reach for p in corners])).convex_hull)
    return out


def place_ground(items, sides, angle, towards, footprint, rooms, openings, closed, obstacles=(), lot=None, every=()):
    """[Spot] of the items in a row outside, beside the place the water goes into the building by — on the first of `sides` where
    there is room —, or None. every: the openings of all the storeys over there; lot: its polygon. What goes under the
    ground stands as far from the building as it goes deep: its hole does not reach what the building stands on."""
    for side in sides:
        n = entries.outward(side, angle)
        x, y = _frame(n)
        keep = _faces([*openings, *every], n, DOOR)
        for found in entries.places(side, angle, footprint, towards, rooms, openings, closed):
            wall = np.asarray(found["outside"], float) - n * entries.OUT_WATER
            placed = _row(items, -ASIDE)
            gaps = {i.key: max(GAP, i.deep) for i in items}
            rings = [Polygon(_ring(wall, x, y, left, left + i.w, gaps[i.key], gaps[i.key] + i.d + FRONT)) for i, left in placed]
            lane = Polygon(_ring(wall, x, y, placed[0][1], 0.0, 0.03, GAP))
            if any(r.intersects(footprint) for r in rings) or any(k.intersects(r) for k in keep for r in (*rings, lane)) \
                    or any(o.intersects(r) for o in obstacles for r in (*rings, lane)) \
                    or lot is not None and not all(lot.contains(r) for r in rings):
                continue
            return _spots(placed, wall, x, y, gaps)
    return None


def place_inside(items, rooms, height, angle, sides, footprint, openings, closed):
    """([Spot], the room) of the items in a row against an outer wall of one of these rooms ([(id, polygon)], the best first), or
    None. sides: of the plan, the best first; height: m free in the room."""
    if any(i.h + 0.30 > height for i in items):
        return None
    ways = [entries.outward(side, angle) for side in sides]
    keep = [o.buffer(0.02) for o in openings]
    for name, polygon in rooms:
        tries = []
        for a, d, length, n in pl._sides(list(polygon.exterior.coords[:-1])):
            middle = a + d * length / 2
            if footprint.contains(Point(middle - n * entries.THICK)):
                continue                                # (a wall between two rooms)
            rank = min(range(len(ways)), key=lambda k: -float(np.dot(ways[k], -n)), default=0)
            tries.append((rank, a, d, length, n))
        for _rank, a, d, length, n in sorted(tries, key=lambda t: (t[0], tuple(np.round(t[1], 3)))):
            x, y = _frame(n)
            before = _faces(openings, n, DOOR)
            for k in range(int(length / SPOT_STEP) + 1):
                placed = _row(items, k * SPOT_STEP)
                if placed[0][1] < 0.10 or k * SPOT_STEP > length - 0.10:
                    continue
                rings = [Polygon(_ring(a, x, y, left, left + i.w, 0.02, GAP + i.d + FRONT)) for i, left in placed]
                through = Polygon(_ring(a, x, y, placed[0][1] + items[0].cold - 0.10, placed[0][1] + items[0].cold + 0.10, -0.8, 0.1))
                if not all(polygon.buffer(0.01).contains(r) for r in rings) \
                        or any(o.intersects(r) for o in before for r in rings) or any(o.intersects(through) for o in keep) \
                        or any(c.intersects(r) for c in closed for r in rings):
                    continue
                return _spots(placed, np.asarray(a, float), x, y, {i.key: GAP for i in items}), name
    return None


def place_roof(items, drops, area, obstacles, supports, angle):
    """[Spot] of the items over the building, so that the water comes out of the last of them over one of `drops` [(x, y)] — or
    None. area: the flat roof's polygon; supports: [polygon] what bears it (walls, beams, columns): the nearer the tank the
    better."""
    inside, best = area.buffer(-EDGE), None
    if inside.is_empty or not drops:
        return None
    middle = np.mean([np.asarray(d, float) for d in drops], axis=0)
    for drop in drops:
        for turn in range(4):
            a = angle + turn * math.pi / 2
            y = np.array((-math.sin(a), math.cos(a)))
            x, y = _frame(y)
            placed = _row(items, items[-1].w)
            origin = np.asarray(drop, float) + y * LANE - x * items[-1].outlet      # (its back's line, its last one's left side)
            rings = [Polygon(_ring(origin, x, y, left, left + i.w, 0.0, i.d)) for i, left in placed]
            whole = Polygon(_ring(origin, x, y, placed[0][1], items[-1].w, -LANE - 0.05, max(i.d for i in items)))
            if not all(inside.contains(r) for r in rings) or any(o.intersects(whole) for o in obstacles):
                continue
            tank = max(rings, key=lambda r: r.area).centroid
            price = min((s.distance(tank) for s in supports), default=0.0) + NEAR * math.dist(drop, middle)
            if best is None or price < best[0] - 1e-6:
                best = (price, _spots(placed, origin, x, y, {i.key: 0.0 for i in items}))
    return best[1] if best is not None else None
