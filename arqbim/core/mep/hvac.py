"""(0.734) Where the air conditioning goes and how big it has to be (docs/ARQSYNTH_AUTOMEP.md §7-K). Pure rules: rooms as the electrical
points see them (core/mep/electrical.Room), and how many watts each has to be cooled by (core/mep/loads.py).

- A room gets a unit for what it takes to cool it, never for its floor: with no load worked out, the unit is put and its power stays to
  be worked out. The sizes are the classes such units are sold in, not anybody's product.
- The unit hangs high on a wall, over no window or door, off the wardrobes; on an outer wall when there is one — its water goes out by
  its own weight and its pipes are short — and with the room before it.
- Each has its outdoor unit: on the flat roof, in rows, when there is one nobody goes on and the pipes are not too long; else on the ground
  against the building, off doors and windows, away from the way in, one by another; with room before it to work and to breathe.
- A bathroom with no window gets an extractor.

What it does not do: choose a product, size a duct, a refrigerant line or a central system, or say how loud any of it is. (0.754) The pipes and
ducts between them are core/mep/hvac_lines.py's; here a unit is only put where they can get to it."""

import math
from dataclasses import dataclass, field

import numpy as np
from shapely.geometry import LineString, Point, Polygon

from . import electrical as el

SIZES = (2.0, 2.5, 3.5, 5.0, 7.1)   # kW of cooling: the classes room units are sold in
UNITS_MOST = 3                      # …of the biggest in one room: more is a central system's
INDOOR = (0.90, 0.22, 0.30)         # m: a wall unit (as ifc/equipment.EQUIPMENT)
OUTDOOR = (0.85, 0.33, 0.60)
BASE = 2.10                         # m over the floor: the wall unit's bottom
OVER = 0.05                         # m free over it
APART = 2.50                        # m between two in the same room
STEP = 0.25                         # m: the places tried along a wall, a façade, a roof
THROW = 3.00                        # m the air should have before it
WEIGHTS = {"inner": 2.0, "short": 1.0, "bed": 1.0, "off": 0.15}         # …what a place loses for: not on an outer wall, each metre
#                                     short of THROW, being over a bed, each metre off the middle of its wall
WALL_GAP = 0.10                     # m: an outdoor unit's back from the wall
FRONT = 0.60                        # m free before it
BESIDE = 0.30                       # m between two of them
KEEP = 0.60                         # m: from a door, a window
EDGE = 0.80                         # m: from a roof's edge
CONNECTED = 0.25                    # m (0.754): along its wall, from a wall unit's middle to where its pipes leave it
PIPED = 0.15                        # …and from an outdoor unit's side to where they come down to it
FOR_PIPES = 0.25                    # …where nothing else is to be
SIDESTEP = 0.25                     # …and the least two bends may be apart: nearer to one straight line than this, and not on it, the pipes go round
TOGETHER, APART_MOST = 0.5, 4.0     # …and for each metre it is away from the nearest of the others, up to so many
ENTRANCE = 4.0                      # m farther an outdoor unit goes, not to be on the side one comes in by
LINE_FREE, LINE_MOST = 5.0, 15.0    # m of refrigerant line: what a small unit usually comes ready for | the longest one usually takes
WHERE = ("auto", "roof", "ground", "none")
RENEWALS, FLOW_LEAST = 4.0, 45.0    # an hour, m³/h: what an extractor takes out of a bathroom
EXTRACTED = ("sanitario",)
# the refrigerant lines' sizes by class: (liquid, gas), ifc/catalog's keys
PIPES = {2.0: ("cobre_14", "cobre_38"), 2.5: ("cobre_14", "cobre_38"), 3.5: ("cobre_14", "cobre_38"), 5.0: ("cobre_14", "cobre_12"),
         7.1: ("cobre_38", "cobre_58")}
POWER_SHARE = 0.40                  # W of electricity for each W of cooling: to give it a circuit, until the product is chosen


@dataclass
class Unit:
    """A unit to be put."""
    kind: str                       # "split_wall" | "outdoor_unit" | "extractor"
    room: str                       # the room it serves
    storey: int
    at: tuple                       # the middle of its back (an extractor's: of its face), in plan
    out: tuple                      # the way out of its wall
    unit: str = ""
    size: float = 0.0               # kW: its class; 0: still to be worked out
    load: float = 0.0               # W it has to take
    flow: float = 0.0               # m³/h
    mate: int = None                # an indoor unit's outdoor one: its place in Plan.units
    outer: bool = False             # on an outer wall
    roof: bool = False              # an outdoor unit on the roof


@dataclass
class Plan:
    units: list = field(default_factory=list)
    notes: list = field(default_factory=list)       # [(code, {…})]
    dropped: list = field(default_factory=list)     # [(kind, storey, (x, y))] the architect took away
    left_out: int = 0


def choose(watts):
    """(how many units, their class in kW) for a load, or None: more than room units are for."""
    for n in range(1, UNITS_MOST + 1):
        size = next((s for s in SIZES if s * 1000.0 >= watts / n - 1e-6), None)
        if size is not None:
            return n, size
    return None


def flow_of(room, height):
    return max(math.ceil(RENEWALS * room.polygon.area * height / 5.0) * 5.0, FLOW_LEAST)


# ---------------------------------------------------------------- the indoor units

def _throw(room, at, inward):
    """How far the air goes before a wall."""
    a = np.asarray(at, float) + inward * 0.05
    ray = LineString([tuple(a), tuple(a + inward * 30.0)]).intersection(room.polygon)
    first = min(getattr(ray, "geoms", [ray]), key=lambda g: g.distance(Point(*a)), default=None)
    return float(first.length) if first is not None and not first.is_empty else 0.0


def indoor_places(room, outside=(), busy=()):
    """[(price, (x, y), inward, on an outer wall)] where a wall unit can go in a room, the best first. outside: [(side, from, to)] of its
    sides that have the outside behind them; busy: footprints of what is up there already."""
    walls, half, out = el.Walls(room), INDOOR[0] / 2.0 + 0.05, []
    walls.taken = []
    beds = [t.polygon for t in room.things if t.category == "bed"]
    for k, side in enumerate(room.sides):
        blocked = walls.blocked(side, BASE + 0.15, half) + walls.blocked(side, BASE - 0.15, half)
        at = 0.0
        for lo, hi in sorted(blocked) + [(side.length, side.length)]:
            if lo > at + 1e-6:
                end = min(lo, side.length)
                n = max(int((end - at) / STEP), 1)
                for j in range(n + 1):
                    t = at + (end - at) * j / n
                    p = el._p(side, t)
                    ring = Polygon([tuple(p + side.along * a + side.inward * b) for a, b in ((-half, 0.0), (half, 0.0), (half, INDOOR[1]),
                                                                                             (-half, INDOOR[1]))])
                    if any(b.intersects(ring) for b in busy):
                        continue
                    outer = any(i == k and a - 0.05 <= t - half and t + half <= b + 0.05 for i, a, b in outside)
                    reach = Polygon([tuple(p + side.along * a + side.inward * b) for a, b in ((-half, 0.0), (half, 0.0), (half, 0.6), (-half, 0.6))])
                    price = (0.0 if outer else WEIGHTS["inner"]) + WEIGHTS["short"] * max(THROW - _throw(room, p, side.inward), 0.0) \
                        + (WEIGHTS["bed"] if any(b.intersects(reach) for b in beds) else 0.0) + WEIGHTS["off"] * abs(t - side.length / 2.0)
                    out.append((round(price, 4), tuple(np.round(p, 3)), tuple(map(float, side.inward)), outer, p))
            at = max(at, hi)
    return [(price, tuple(map(float, p)), inward, outer) for price, _at, inward, outer, p in sorted(out, key=lambda x: x[:4])]


# ---------------------------------------------------------------- the outdoor units

@dataclass
class Outside:
    """What there is outside for the outdoor units."""
    ring: Polygon = None            # the building in plan, on the ground
    keep: list = field(default_factory=list)        # [(polygon of an opening, the way out)] of every storey's doors and windows by the ground
    entrance: list = field(default_factory=list)    # [(x, y)] of the doors one comes in by
    standing: list = field(default_factory=list)    # what stands out there
    lot: Polygon = None
    roof: Polygon = None            # the flat roof
    on_roof: list = field(default_factory=list)     # what stands on it
    turn: float = 0.0               # the building's own axis (radians)
    terrace: bool = False           # people go on the roof
    pipes: bool = False             # (0.754) the pipes are drawn: there is room for them beside each unit
    aims: list = field(default_factory=list)        # …[(x, y)] where the indoor units' leave their walls: one straight under them is best


def _along(way):
    """A unit's length, the way its connections are counted along (ifc/equipment.py's x), from the way out of its wall."""
    return np.array((-way[1], way[0]), float)


def leaves_at(at, out):
    """(0.754) (x, y) in its wall's face where a wall unit's refrigerant pipes leave it."""
    return tuple(map(float, np.asarray(at, float)[:2] - _along(out) * CONNECTED))


def comes_to(at, out):
    """…and where they come down to an outdoor unit, before its back."""
    return tuple(map(float, np.asarray(at, float)[:2] + _along(out) * (OUTDOOR[0] / 2 + PIPED)))


def _box(p, along, out, w, d0, d1):
    return Polygon([tuple(p + along * a + out * b) for a, b in ((-w / 2, d0), (w / 2, d0), (w / 2, d1), (-w / 2, d1))])


def ground_places(place):
    """[((x, y) of the middle of its back, the way out, on the side one comes in by)] round the building."""
    if place.ring is None or place.ring.is_empty:
        return []
    ring = np.asarray(place.ring.exterior.coords, float)[:, :2]
    if place.ring.exterior.is_ccw:
        ring = ring[::-1]                                   # (clockwise: the outside is on the left)
    out, w, d = [], OUTDOOR[0], OUTDOOR[1]
    for a, b in zip(ring, ring[1:]):
        length = float(np.linalg.norm(b - a))
        lead = 0.10 if not place.pipes else 0.05 + FOR_PIPES        # (0.754: its connections look back along the side)
        if length < w + 0.10 + lead:
            continue
        along = (b - a) / length
        way = np.array((-along[1], along[0]))
        gate = any(abs(float(np.dot(np.asarray(g) - a, way))) < 0.6 and -0.5 < float(np.dot(np.asarray(g) - a, along)) < length + 0.5
                   for g in place.entrance)
        n = int((length - w - 0.10 - lead) / STEP)
        spots = [lead + w / 2 + (length - w - 0.10 - lead) * j / max(n, 1) for j in range(n + 1)]
        if place.pipes:                                 # (right under the pipes first: a place almost there is no better)
            under = [float(np.dot(np.asarray(q, float) - a, along)) + w / 2 + PIPED for q in place.aims]
            under = [t for t in under if lead + w / 2 <= t <= length - w / 2 - 0.10]
            spots = under + [t for t in spots if all(abs(t - s) > 0.01 for s in under)]
        for t in spots:
            p = a + along * t + way * WALL_GAP
            whole = _box(p, along, way, w, -0.02, d + FRONT)
            if place.pipes:
                whole = whole.union(_box(p - along * (w + FOR_PIPES) / 2, along, way, FOR_PIPES, -0.02, d))
            if whole.intersects(place.ring.buffer(-0.01)) or any(o.intersects(whole) for o in place.standing) \
                    or any(o.distance(whole) < KEEP and float(np.dot(np.asarray(n_, float), way)) > 0.5 for o, n_ in place.keep) \
                    or place.lot is not None and not place.lot.contains(whole):
                continue
            out.append((tuple(map(float, p)), tuple(map(float, way)), gate))
    return out


def roof_places(place):
    """[((x, y) of the middle of its back, the way out)] on the flat roof."""
    if place.roof is None:
        return []
    inside = place.roof.buffer(-EDGE)
    if inside.is_empty:
        return []
    c, s = math.cos(place.turn), math.sin(place.turn)
    x, y = np.array((c, s)), np.array((-s, c))
    corners = np.asarray(inside.convex_hull.exterior.coords, float)[:, :2]
    u, v, out = corners @ x, corners @ y, []
    for a in np.arange(float(u.min()) + OUTDOOR[0] / 2, float(u.max()), OUTDOOR[0] + BESIDE):       # (in rows, whichever are taken)
        for b in np.arange(float(v.min()), float(v.max()), OUTDOOR[1] + FRONT + 0.07):
            p = x * a + y * b
            whole = _box(p, x, y, OUTDOOR[0], 0.0, OUTDOOR[1] + FRONT)
            if inside.contains(whole) and not any(o.distance(whole) < 0.20 for o in place.on_roof):
                out.append((tuple(map(float, p)), tuple(map(float, y))))
    return out


def line_length(indoor, outdoor, rise, axis):
    """m of refrigerant line expected from a unit to its outdoor one: along the building's axes, and up or down."""
    d, ax = np.subtract(indoor[:2], outdoor[:2]), np.asarray(axis, float)
    return abs(float(np.dot(d, ax))) + abs(float(d[0] * ax[1] - d[1] * ax[0])) + abs(rise)


def _outdoor(inside, first, levels, place, where, axis, spots):
    """(its spot, on the roof, the room it takes) of the outdoor unit of an indoor one (Unit), or None: there is no room for one. first: whether
    the room's other one is on the roof, or None. The place it takes is taken from then on."""
    best = {}
    for roof in (False, True):
        for spot in spots[roof] if where in ("auto", "roof" if roof else "ground") else ():
            p, way = np.asarray(spot[0], float), np.asarray(spot[1], float)
            box = _box(p, np.array((way[1], -way[0])), way, OUTDOOR[0] + BESIDE, 0.0, OUTDOOR[1] + FRONT)
            if any(box.intersects(o) for o in spots["taken"][roof]):
                continue
            rise = (levels[-1] if roof else levels[0]) - levels[inside.storey] - BASE
            line = line_length(inside.at, spot[0], rise, axis) if not place.pipes else \
                line_length(leaves_at(inside.at, inside.out), comes_to(spot[0], way), rise, axis)
            price = line + (ENTRANCE if not roof and spot[2] else 0.0)
            if place.pipes and not roof and float(np.dot(inside.out, way)) > 0.99 \
                    and 0.002 < abs(float(np.dot(np.subtract(leaves_at(inside.at, inside.out), comes_to(spot[0], way)), _along(way)))) < SIDESTEP:
                price += 2 * SIDESTEP
            if not roof and spots["ground"]:                # (one by another, not all round the building)
                price += TOGETHER * min(min(math.dist(spot[0], q) for q in spots["ground"]), APART_MOST)
            key = (round(price, 3), tuple(np.round(p, 3)))
            if roof not in best or key < best[roof][0]:
                best[roof] = (key, spot, box, line)
    order = [r for r in ((False, True) if place.terrace else (True, False)) if r in best]
    if not order:
        return None
    order.sort(key=lambda r: r is not first if first is not None else False)        # (a room's units together)
    roof = next((r for r in order if best[r][3] <= LINE_MOST), min(order, key=lambda r: best[r][3]))
    _key, spot, box, _line = best[roof]
    spots["taken"][roof].append(box.buffer(-0.01))
    if not roof:
        spots["ground"].append(spot[0])
    return spot, roof, box


def _outdoors(plan, line, levels, place, where, axis, taken, held):
    """The outdoor units. line: [(Unit, its place in plan.units, or None: it is there already, or the architect took it away)] every indoor one
    asked for, in the order they always go. Each gets its place as if none were there, and then those that are missing are put: so one that
    stays or was taken away moves none of the others. taken, held: footprints [(polygon, on the roof)] of the architect's, and of the program's
    that stay."""
    spots = {False: ground_places(place), True: roof_places(place), "taken": {r: [p for p, roof in taken if roof == r] for r in (False, True)}}
    spots["ground"] = [tuple(p.centroid.coords[0]) for p in spots["taken"][False]]
    found, roofs = [], {}
    for u, _k in line:
        got = _outdoor(u, roofs.get(u.room), levels, place, where, axis, spots)
        found.append(got)
        if got is not None:
            roofs.setdefault(u.room, got[1])
    for p, roof in held:
        spots["taken"][roof].append(p)
        spots["ground"] += [] if roof else [tuple(p.centroid.coords[0])]
    for (u, k), got in zip(line, found):
        if k is None:
            continue
        if got is not None and any(kind == "outdoor_unit" and math.dist(at, got[0][0]) <= 0.60 for kind, _storey, at in plan.dropped):
            continue
        if got is not None and any(roof == got[1] and p.intersects(got[2]) for p, roof in held):        # (one was moved to where this one goes)
            got = _outdoor(u, got[1], levels, place, where, axis, spots)
        if got is None:
            plan.notes.append(("no_outside", {"room": u.room}))
            continue
        (at, way, *_more), roof, _box_ = got
        inside = plan.units[k]
        inside.mate = len(plan.units)
        plan.units.append(Unit("outdoor_unit", u.room, len(levels) - 2 if roof else 0, at, way, inside.unit, inside.size, inside.load, roof=roof))


# ---------------------------------------------------------------- the extractors

def extract_place(room, over=()):
    """(x, y) of a bathroom's extract in its ceiling: over the bath or the shower, else as far as can be from the door, off what is there
    (over: [polygon]); None: no room for it."""
    inside = next((g for g in (room.polygon.buffer(-0.30), room.polygon.buffer(-0.15)) if not g.is_empty), None)
    if inside is None or not room.sides:
        return None
    inside = max(getattr(inside, "geoms", [inside]), key=lambda g: g.area)
    wet = sorted((t for t in room.things if t.category == "bathing"), key=lambda t: t.id)
    doors = [np.add(d.a, d.b) / 2.0 for d in room.doors]
    if wet:
        here = wet[0].polygon.centroid
    elif doors:
        here = Point(max((tuple(np.round(c[:2], 3)) for c in inside.exterior.coords), key=lambda c: (round(min(math.dist(c, d) for d in doors), 2), c)))
    else:
        here = room.polygon.centroid
    if not inside.contains(here):
        here = inside.exterior.interpolate(inside.exterior.project(here))
    u = np.asarray(room.sides[0].along, float)
    got = el._clear_of(np.array((here.x, here.y)), list(over), inside, 0.12, u, np.array((-u[1], u[0])))
    return None if got is None else tuple(float(v) for v in got)


# ---------------------------------------------------------------- all of it

def _gone(plan, room, kind, rooms):
    """[where] the architect took away one of this kind in a room (and not in the one behind the wall)."""
    out = []
    for k, storey, at in plan.dropped:
        if k == kind and storey == room.storey:
            far = room.polygon.distance(Point(at))
            if far <= 0.40 and all(r.storey != storey or r.polygon.distance(Point(at)) >= far - 1e-9 for r in rooms):
                out.append(at)
    return out


def layout(rooms, loads, levels, place, serve=(), outside=None, heights=None, served=(), taken=(), busy=None, where="auto", extract=True,
           extracted=(), axis=(1.0, 0.0), dropped=(), over=None, stay=None, held=()):
    """The Plan of a building's air conditioning.

    rooms: every el.Room; loads: {room: W, or None when it could not be worked out}; levels: each storey's, and the roof's last; place:
    the Outside; serve: the rooms' uses that get a unit; outside: {room: [(side, from, to)]}; heights: {room: m under its ceiling};
    served: rooms with a unit of the architect's; taken: footprints of his outdoor units [(polygon, on the roof)]; busy: {room: what
    hangs in it}; where: WHERE; extracted: rooms with an extractor that stays; dropped: Plan.dropped; over: {room: what is in its ceiling};
    stay, held: (0.736) those of the program's that stay, each one of those asked for — {room: [(x, y) the middle of its back]} of the indoor
    ones, and the footprints of the outdoor ones as in `taken`."""
    plan, line = Plan(dropped=list(dropped)), []
    plan.left_out = len(plan.dropped)
    outside, heights, busy, stay = outside or {}, heights or {}, busy or {}, stay or {}
    for room in rooms:
        if room.use not in serve or room.id in served or el.left_alone(room):
            continue
        gone, here = _gone(plan, room, "split_wall", rooms), list(stay.get(room.id, ()))
        there = len(gone) + len(here)
        watts = loads.get(room.id)
        found = choose(watts) if watts is not None else (1, 0.0)
        if found is None:
            if not there:
                plan.notes.append(("central", {"room": room.id, "watts": watts}))
            continue
        n, size = found
        if there < n and heights.get(room.id, 9.0) < BASE + INDOOR[2] + OVER:
            plan.notes.append(("low", {"room": room.id}))
            continue
        places, asked = indoor_places(room, outside.get(room.id, ()), busy.get(room.id, ())), []
        for _price, at, inward, outer in places:
            if len(asked) < n and all(math.dist(at, q[0]) >= APART for q in asked):
                asked.append((at, inward, outer))
        new = el.still([*here, *gone], [q[0] for q in asked])
        put = [asked[k] for k in new]
        if any(math.dist(q[0], p) < APART - 0.01 for q in put for p in here):           # (one was moved to near where another goes)
            put = []
            for _price, at, inward, outer in places:
                if len(put) < len(new) and all(math.dist(at, p) >= APART for p in [*here, *(q[0] for q in put)]):
                    put.append((at, inward, outer))
        if len(put) + there < n:
            plan.notes.append(("no_place", {"room": room.id, "n": n}))
            continue
        for k, (at, inward, _outer) in enumerate(asked):
            line.append((Unit("split_wall", room.id, room.storey, at, inward), len(plan.units) + new.index(k) if k in new else None))
        for at, inward, outer in put:
            plan.units.append(Unit("split_wall", room.id, room.storey, at, inward, room.unit, size, (watts or 0.0) / n, outer=outer))
    if where != "none":
        if place.pipes:
            place.aims = [leaves_at(u.at, u.out) for u, _k in line]
        _outdoors(plan, line, levels, place, where, axis, taken, held)
    for room in rooms if extract else ():
        if room.use not in EXTRACTED or room.windows or room.id in extracted or el.left_alone(room) or _gone(plan, room, "extractor", rooms):
            continue
        spot = extract_place(room, (over or {}).get(room.id, ()))
        if spot is None:
            plan.notes.append(("no_ceiling", {"room": room.id}))
            continue
        plan.units.append(Unit("extractor", room.id, room.storey, tuple(map(float, spot)), tuple(map(float, room.sides[0].inward)), room.unit,
                               flow=flow_of(room, heights.get(room.id, 2.6))))
    return plan
