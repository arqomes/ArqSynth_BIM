"""(0.733) AutoMEP's telecommunications (docs/ARQSYNTH_AUTOMEP.md §7-J; the request's §34): where the data and television
outlets, the Wi-Fi access points, the intercoms and the cabinets go. Pure plan geometry over the rooms core/mep/electrical.py
reads, always the same for the same building; model/mep_telecom.py reads the project and makes them.

The network is a star: every point goes to its dwelling's cabinet, every cabinet to the building's. Nothing here is a
calculation of coverage, speed or signal: an access point is where the middle of its rooms is, and that is all it says. The
figures are the program's to begin with (docs/VALORES-A-CONFIRMAR.md §27)."""

import math
from dataclasses import dataclass, field

import numpy as np
from shapely.geometry import LineString, Point

from . import electrical as el

DENSITY = ("minimum", "usual", "generous")      # what the furniture asks for | …and one in each room to stay in | …and one more
STAY = ("quarto", "estar", "sala_aula", "loja", "caixas") + el.WORK     # rooms with an outlet though no furniture asks for it
MORE = STAY + ("cozinha", "refeicoes", "copa")                          # …with the one more
OFF = 0.20                  # m: a data outlet from the middle of the power outlets it goes with
TV_OFF = 0.40               # m: a television's outlet from the data outlet, the power outlet between them
GAP = 0.05                  # m clear between a telecommunications box and a power one
CABINET_GAP = 0.30          # …and between the cabinet and the electrical board
FED = el.FED                # m: a cabinet with no power outlet nearer than this has nothing to feed what goes in it
LINK_MOST = 90.0            # m: the longest a fixed link of copper cable is, from the cabinet to the outlet
OUTLETS_MOST = 24           # points on one cabinet: more, its size is to be decided
HEIGHTS = {"telecom_cabinet": 1.50, "intercom": 1.40, "door_station": 1.40}
FAVOURED = ("circulacao", "entrada", "estar", "escritorio", "reunioes", "atendimento", "sala_aula", "loja", "biblioteca")
NO_WIFI = ("sanitario", "arrumos", "garagem", "escada", "tecnica", "lixo", "lavandaria", "vestiario")
AWAY = 3.0                  # m farther an access point goes to be in a corridor, a living room, instead of any other room
FROM_LIGHT = 0.60           # m: …from a light
ENTRY_USES = ("entrada", "circulacao", "estar", "escritorio", "cozinha")
WALL_MOST = 0.90            # m: a wall thicker than this is not one to go through
HOME = "cozinha"            # a unit with this is a dwelling (core/mep/electrical reads them so)


@dataclass
class Plan(el.Plan):
    homes: dict = field(default_factory=dict)       # unit -> its cabinet: a place in points, or the id of one that is there
    links: list = field(default_factory=list)       # [(a place in points or an id, unit)]: what goes to that unit's cabinet
    main: str = None                                # the unit whose cabinet is the building's; None: there is one, or none is


def walls_of(room):
    """el.Walls with GAP more round the power points: the two kinds of box do not touch."""
    walls = el.Walls(room)
    walls.taken = [(np.asarray(p.at, float), el.HALF.get(p.kind, 0.04) + (0.0 if p.kind in el.DATA else GAP), p.height)
                   for p in room.there if p.kind not in ("light", "wifi_point")]
    return walls


def _side_of(room, at, inward=None):
    """(side, along) of a place on a room's wall, or None."""
    at = np.asarray(at, float)
    for side in room.sides:
        t = float(np.dot(at - side.p, side.along))
        if abs(float(np.dot(at - side.p, side.inward))) < 0.12 and -0.02 <= t <= side.length + 0.02 \
                and (inward is None or float(np.dot(inward, side.inward)) > 0.9):
            return side, t
    return None


# ---------------------------------------------------------------- the outlets

def _gone(plan, rooms, kind, reach=0.10):
    """How many of a kind the architect took away from these rooms: he wants that many fewer, not others elsewhere."""
    return sum(1 for k, storey, at in plan.dropped if k == kind and
               any(r.storey == storey and r.polygon.distance(Point(at)) <= reach for r in rooms))


class _Outlets:
    def __init__(self, plan, room, density, tv):
        self.plan, self.room, self.density, self.tv = plan, room, density, tv
        self.put = el.Outlets(plan, room, "minimum")
        self.put.walls = walls_of(room)

    def have(self, kind):
        return [x.at for x in self.plan.points if x.room == self.room.id and x.kind == kind] + \
            [x.at for x in self.room.there if x.kind == kind]

    def furniture(self):
        """Behind each television, over each desk: beside the power outlets that are there or will be."""
        for t in sorted((t for t in self.room.things if t.category in ("desk", "tv")), key=lambda t: (t.at, t.id)):
            got = self.put.walls.behind(t)
            if got is None:
                self.plan.notes.append(("no_place", {"room": self.room.id, "thing": t.id}))
                continue
            side, s = got
            reach = max(t.size[0] / 2.0, OFF)
            there = [np.asarray(p.at, float) - side.p for p in self.room.there if p.kind == "data_outlet"]
            done = any(abs(float(np.dot(d, side.inward))) < 0.12 and abs(float(np.dot(d, side.along)) - s) <= reach for d in there) or \
                self.put.put(side, s + OFF, "data_outlet", t.category, t.category, reach)       # (one there, at any height, does)
            if t.category == "tv" and self.tv:
                self.put.put(side, s + OFF - TV_OFF, "tv_outlet", "tv", "tv", reach)
            if not done:
                self.plan.notes.append(("no_place", {"room": self.room.id, "thing": t.id}))

    def fill(self):
        """What the furniture does not ask for, by how many there are to be."""
        use, wanted = self.room.use, 0
        if self.density != "minimum" and use in STAY:
            wanted = 1
        if self.density == "generous" and use in MORE:
            wanted += 1
        wanted -= _gone(self.plan, [self.room], "data_outlet")
        while len(self.have("data_outlet")) < wanted:
            if not self.one():
                break
        if use == "estar" and self.tv and self.density != "minimum" and not self.have("tv_outlet") \
                and not _gone(self.plan, [self.room], "tv_outlet"):
            power = [p.at for p in self.room.there if p.kind.startswith("outlet")]
            for at in self.have("data_outlet"):             # (by the data outlet: a television takes both)
                got = _side_of(self.room, at)
                spots = [] if got is None else sorted((got[1] - TV_OFF, got[1] + TV_OFF), key=lambda t: (
                    round(min((math.dist(el._p(got[0], t), q) for q in power), default=0.0), 3), t))
                if any(self.put.put(got[0], t, "tv_outlet", "outlet", "wall", 0.10) for t in spots):
                    break

    def one(self):
        """A data outlet on a free wall, by a power outlet when there is one, as far as it goes from the others and the doors."""
        walls, spots, high = self.put.walls, [], el.HEIGHTS["outlet"]
        for p in self.room.there:
            if p.kind in ("outlet", "outlet_double") and p.height < 1.0:
                got = _side_of(self.room, p.at, p.inward)
                for way in (1, -1) if got is not None else ():
                    spot = walls.near(got[0], got[1] + way * OFF, high, el.HALF["data_outlet"], 0.03)
                    if spot is not None:
                        spots.append((got[0], spot))
        if not spots:
            for side in self.room.sides:
                spots += [(side, (lo + hi) / 2.0) for lo, hi in walls.free(side, high, el.HALF["data_outlet"]) if hi - lo > 0.30]
        away = self.have("data_outlet") + [tuple(np.add(d.a, d.b) / 2.0) for d in self.room.doors]
        if not spots:
            self.plan.notes.append(("no_wall", {"room": self.room.id}))
            return False

        def rank(s):
            at = el._p(*s)
            return (-round(min((math.dist(at, q) for q in away), default=0.0), 2), round(float(at[0]), 3), round(float(at[1]), 3))
        side, t = min(spots, key=rank)
        n = len(self.plan.points)
        self.put.put(side, t, "data_outlet", "outlet", "wall", 0.03)
        return len(self.plan.points) > n                    # (one the architect took away is not made again)


# ---------------------------------------------------------------- the access points

def _middle_of(rooms):
    whole = sum(r.polygon.area for r in rooms)
    return np.sum([np.asarray(r.polygon.centroid.coords[0]) * r.polygon.area for r in rooms], axis=0) / max(whole, 1e-9)


def _wifi(plan, rooms, common):
    for unit in sorted({r.unit for r in rooms} - {common}):
        for storey in sorted({r.storey for r in rooms if r.unit == unit}):
            mine = [r for r in rooms if r.unit == unit and r.storey == storey and not el.left_alone(r)]
            if any(p.kind == "wifi_point" for r in mine for p in r.there) or _gone(plan, mine, "wifi_point"):
                continue
            able = [r for r in mine if r.use not in NO_WIFI and r.polygon.area >= 3.0]
            if not able:
                continue
            middle, best = _middle_of(mine), None
            for room in able:
                spot = _overhead(room, middle)
                if spot is None:
                    continue
                price = (round(math.dist(spot, middle) + (0.0 if room.use in FAVOURED else AWAY), 2), room.id)
                if best is None or price < best[0]:
                    best = (price, room, spot)
            if best is None:
                plan.notes.append(("no_wifi", {"unit": unit, "storey": storey}))
                continue
            _price, room, spot = best
            inward = tuple(float(v) for v in room.sides[0].inward)
            plan.add(el.Made("wifi_point", room.id, room.storey, tuple(map(float, spot)), inward, 0.0, "wifi", "", unit))


def _overhead(room, middle):
    """The place of a room's ceiling nearest to `middle`, off the walls, the lights and what hangs; None: none."""
    inside = room.polygon.buffer(-0.5)
    inside = inside if not inside.is_empty else room.polygon.buffer(-0.25)
    if inside.is_empty:
        return None
    here = Point(*middle)
    if not inside.contains(here):
        parts = list(getattr(inside, "geoms", [inside]))
        near = min(parts, key=lambda g: (round(g.distance(here), 6), g.bounds)).exterior
        here = near.interpolate(near.project(here))
    over = list(room.overhead) + [Point(*p.at).buffer(FROM_LIGHT) for p in room.there if p.kind in ("light", "emergency_light")]
    u = np.asarray(room.sides[0].along, float)
    got = el._clear_of(np.array((here.x, here.y)), over, inside, 0.10, u, np.array((-u[1], u[0])))
    return None if got is None else tuple(float(v) for v in got)


# ---------------------------------------------------------------- the intercoms

def _entries(rooms, unit, unit_of, common):
    """[(room, door)] one comes into a unit by, the likeliest first: from the common parts, then from outside, in the hall or
    the corridor before the living room."""
    out = []
    for room in rooms:
        if room.unit != unit or el.left_alone(room) or room.use not in ENTRY_USES:
            continue
        for d in room.doors:
            to = unit_of.get(d.to)
            if d.to is not None and to == unit and not d.outside:
                continue
            out.append(((0 if to == common and d.to is not None and not d.outside else 1, room.storey, ENTRY_USES.index(room.use),
                         tuple(np.round(np.add(d.a, d.b) / 2.0, 3)), room.id), room, d))
    return [(room, d) for _rank, room, d in sorted(out, key=lambda x: x[0])]


def outside_of(room, door):
    """(the place of a door's station on the outer face of its wall, the way out of it) beside the handle, or None."""
    if room.walls is None:
        return None
    solid, half = room.walls.buffer(-0.10), el.HALF["door_station"]      # (they come with 10 cm more all round)
    for side in room.sides:
        got = el._on(side, door.a, door.b)
        if got is None:
            continue
        ends = [(got[0] - el.BESIDE - half, door.a), (got[1] + el.BESIDE + half, door.b)]
        if door.hinge is not None:
            ends.sort(key=lambda e: -min(math.dist(el._p(side, e[0]), door.hinge), 9.0))
        for t, _jamb in ends:
            p = el._p(side, t)
            ray = LineString([tuple(p + side.inward * 0.02), tuple(p - side.inward * WALL_MOST)]).intersection(solid)
            if ray.is_empty:
                continue
            line = min(getattr(ray, "geoms", [ray]), key=lambda g: g.distance(Point(*p)))
            deep = [float(np.dot(np.asarray(c) - p, -side.inward)) for c in line.coords]
            if min(deep) > 0.10 or not 0.04 < max(deep) < WALL_MOST - 0.02:
                continue
            return tuple(float(v) for v in p - side.inward * max(deep)), tuple(float(v) for v in -side.inward)
    return None


def _intercom(plan, rooms, common):
    unit_of = {r.id: r.unit for r in rooms}
    homes = sorted({r.unit for r in rooms if r.use == HOME} - {common})
    stations, there = set(), {(r.unit, p.kind) for r in rooms for p in r.there}
    gates = [e for e in _entries(rooms, common, unit_of, common) if e[1].outside or e[1].to is None] if len(homes) > 1 else []
    for unit in homes:
        ways = _entries(rooms, unit, unit_of, common)
        if not ways:
            plan.notes.append(("no_entry", {"unit": unit}))
            continue
        room, door = ways[0]
        if (unit, "intercom") not in there and not _gone(plan, [r for r in rooms if r.unit == unit], "intercom"):
            got = el.beside(walls_of(room), door, HEIGHTS["intercom"], el.HALF["intercom"])
            if got is None:
                plan.notes.append(("no_intercom", {"unit": unit}))
            else:
                side, t = got
                plan.add(el.Made("intercom", room.id, room.storey, tuple(map(float, el._p(side, t))), tuple(map(float, side.inward)),
                                 HEIGHTS["intercom"], "door", "", unit))
        inside = door.to is not None and not door.outside
        gate = gates[0] if inside and gates else (room, door) if not inside else None
        if gate is None:
            plan.notes.append(("no_gate", {"unit": unit}))
            continue
        room, door = gate
        key = (room.id, tuple(np.round(door.a, 3)))
        if key in stations or (room.unit, "door_station") in there or _gone(plan, [room], "door_station", WALL_MOST + 0.10):
            continue
        stations.add(key)
        got = outside_of(room, door)
        if got is None:
            plan.notes.append(("no_station", {"room": room.id}))
            continue
        plan.add(el.Made("door_station", room.id, room.storey, got[0], got[1], HEIGHTS["door_station"], "door", "", room.unit))


# ---------------------------------------------------------------- the cabinets

def cabinet_place(rooms, common=False):
    """(room, side, along) of a unit's cabinet: in the board's room and near it, CABINET_GAP clear of it; with no board, by the
    way in — of the common parts, in a technical room first."""
    best, half = None, el.HALF["telecom_cabinet"]
    uses = (("tecnica", "arrumos") + el.BOARD_USES) if common else el.BOARD_USES
    boards = {r.id: p for r in rooms for p in r.there if p.kind == "board"}
    for room in rooms:
        if room.use not in uses:
            continue
        walls, under, board = walls_of(room), el.Walls(room), boards.get(room.id)
        under.taken = []                                    # (what is on the wall under it is in nobody's way)
        if board is not None:
            walls.taken.append((np.asarray(board.at, float), el.HALF["board"] + CABINET_GAP, HEIGHTS["telecom_cabinet"]))
        outer = [d for d in room.doors if d.outside or d.to is None] or room.doors
        gate = np.asarray(board.at, float) if board is not None else \
            np.mean([np.add(d.a, d.b) / 2.0 for d in outer], axis=0) if outer else np.array(room.polygon.centroid.coords[0])
        for side in room.sides:
            free, at = [], 0.0
            for lo, hi in sorted(walls.blocked(side, HEIGHTS["telecom_cabinet"], half + 0.05, True) + under.blocked(side, 0.60, half + 0.05)):
                if lo > at + 1e-6:
                    free.append((at, min(lo, side.length)))
                at = max(at, hi)
            for lo, hi in free:
                t = min(max(float(np.dot(gate - side.p, side.along)), lo), hi)
                price = (room.storey, 0 if board is not None else 1, uses.index(room.use), round(math.dist(el._p(side, t), gate), 3), room.id)
                if best is None or price < best[0]:
                    best = (price, room, side, t)
    return best[1:] if best else None


def _cabinets(plan, rooms, common, wanted):
    units = sorted({r.unit for r in rooms})
    points = {unit: [k for k, p in enumerate(plan.points) if p.unit == unit] +
              [p.id for r in rooms if r.unit == unit for p in r.there if p.kind in el.DATA and p.kind != "telecom_cabinet"] for unit in units}
    busy = [u for u in units if points[u]]
    if len(busy) > 1 and common in units and common not in busy:
        busy.append(common)                                 # (several dwellings: the building's own cabinet)
    for unit in sorted(busy):
        mine = [r for r in rooms if r.unit == unit and not el.left_alone(r)]
        there = sorted(p.id for r in mine for p in r.there if p.kind == "telecom_cabinet")
        if there:
            plan.homes[unit] = there[0]
        elif wanted and _gone(plan, mine, "telecom_cabinet"):
            plan.notes.append(("cabinet_dropped", {"unit": unit}))
        elif wanted:
            got = cabinet_place(mine, unit == common or unit.startswith("@"))
            if got is None:
                plan.notes.append(("no_cabinet_place", {"unit": unit}))
                continue
            room, side, t = got
            plan.homes[unit] = plan.add(el.Made("telecom_cabinet", room.id, room.storey, tuple(map(float, el._p(side, t))),
                                                tuple(map(float, side.inward)), HEIGHTS["telecom_cabinet"], "board", "", unit))
    plan.links = [(x, unit) for unit in busy if unit in plan.homes for x in points[unit]]
    if len(plan.homes) > 1:
        lowest = {r.unit: r.storey for r in sorted(rooms, key=lambda r: -r.storey)}
        plan.main = common if common in plan.homes else min((u for u in plan.homes if u.startswith("@")), key=lambda u: (lowest[u], u), default=None)
    for unit, home in plan.homes.items():
        n = sum(1 for _x, u in plan.links if u == unit)
        if n > OUTLETS_MOST:
            plan.notes.append(("many", {"unit": unit, "n": n}))


# ---------------------------------------------------------------- all of it

def layout(rooms, density="usual", tv=True, wifi=True, intercom=True, cabinet=True, dropped=(), common=""):
    """The Plan of a building's telecommunications. rooms: every el.Room, with what is in it and stays; dropped: Plan.dropped;
    common: the unit of the parts common to several dwellings."""
    plan = Plan(dropped=list(dropped))
    plan.left_out = len(plan.dropped)
    for room in rooms:
        if el.left_alone(room) or room.use in el.NO_OUTLETS:
            continue
        if room.use == "outro" and density != "minimum":
            plan.notes.append(("no_use", {"room": room.id}))
        made = _Outlets(plan, room, density, tv)
        made.furniture()
        made.fill()
    if wifi:
        _wifi(plan, rooms, common)
    if intercom:
        _intercom(plan, rooms, common)
    _cabinets(plan, rooms, common, cabinet)
    return plan


# ---------------------------------------------------------------- what is there

def near_power(room):
    """[(a telecommunications point's id, the power point's)] of the boxes on one wall with less than GAP between them, or than
    CABINET_GAP between a cabinet and a board."""
    out = []
    for p in room.there:
        if p.kind not in el.DATA or p.kind == "wifi_point" or p.inward is None:
            continue
        for q in room.there:
            if q.kind in el.DATA or q.kind == "light" or q.inward is None or float(np.dot(p.inward, q.inward)) < 0.9:
                continue
            d, along = np.subtract(q.at, p.at), np.array((p.inward[1], -p.inward[0]))
            tall = {"board": 0.25, "telecom_cabinet": 0.25, "intercom": 0.10, "door_station": 0.11}
            if abs(float(np.dot(d, p.inward))) > 0.12 or abs(p.height - q.height) > tall.get(p.kind, 0.04) + tall.get(q.kind, 0.04):
                continue
            clear = abs(float(np.dot(d, along))) - el.HALF.get(p.kind, 0.04) - el.HALF.get(q.kind, 0.04)
            least = CABINET_GAP if (p.kind, q.kind) == ("telecom_cabinet", "board") else GAP
            if clear < least - 0.005:
                out.append((p.id, q.id))
                break
    return out


def unfed(room):
    """The cabinets of a room with no power outlet within FED."""
    power = [q.at for q in room.there if q.kind.startswith("outlet")]
    return [p.id for p in room.there if p.kind == "telecom_cabinet" and not any(math.dist(p.at, q) <= FED for q in power)]


def link_length(point, cabinet, level_up, axis):
    """The length (m) a link's cable is expected to have: up from the cabinet to the level the conduits run at — the point's
    storey's, or its own when that is higher —, across square to the building, and to the point. point, cabinet: (x, y, z)."""
    d, ax = np.subtract(point[:2], cabinet[:2]), np.asarray(axis, float)
    return abs(level_up - cabinet[2]) + abs(float(d @ ax)) + abs(float(d[0] * ax[1] - d[1] * ax[0])) + abs(level_up - point[2])
