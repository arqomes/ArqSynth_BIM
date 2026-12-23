"""(0.734) AutoMEP's air conditioning on a project (docs/ARQSYNTH_AUTOMEP.md §7-K): each room's load (model/mep_loads.py), the layout of
core/mep/hvac.py made with the program's units (ifc/equipment.py) and air terminals (ifc/terminals.py), an indoor unit and its outdoor one
told of each other, and what the architect did kept (model/mep_made.py).

A unit's class is what its room asks for: the product, its lines, its drain and the noise it makes are the engineer's and the maker's to
say. Nothing here says that a room will be comfortable."""

import math
import re
from dataclasses import dataclass, field

import numpy as np
from shapely.geometry import Point, Polygon

from ..core.mep import electrical as el
from ..core.mep import hvac as hv
from ..i18n import t
from ..ifc.equipment import EQUIPMENT
from ..ifc.terminals import FACE, NECK
from . import mep
from . import mep_electric as me
from . import mep_loads as ml
from . import mep_made as mm

STAMP = "AutoMEPClima"
CLASSES = ("IfcUnitaryEquipment", "IfcAirTerminal")
INDOOR, OUTDOOR, EXTRACTOR, VALVE = "split_wall", "outdoor_unit", "extractor", "extract_valve"
SIZE, LOAD, HEAT, FLOW, MATE = "PotenciaFrio", "CargaFrio", "CargaCalor", "Caudal", "Par"      # kept on the element: kW, W, W, m³/h, a GlobalId
FEET = 0.10                         # m: an outdoor unit stands this high on its supports
UP = (1.95, 2.45)                   # m over the floor: what hangs between these is in a wall unit's way
STANDS = 1.50                       # m over the ground, the roof: what stands lower than this is in an outdoor unit's way
SHORT = 1.05                        # a unit's class this much under its room's load is told
ROOMS = {"all": ml.STAY, "living": ("estar", "refeicoes"), "bedrooms": ("quarto",),
         "homes": ("estar", "refeicoes", "quarto", "escritorio")}
DEFAULTS = {"rooms": "all", "where": "auto", "extract": True}


@dataclass
class Plan:
    layout: hv.Plan
    read: me.Read
    there: mm.There
    options: dict
    loads: list = field(default_factory=list)       # [ml.Row] of the rooms people stay in
    items: list = field(default_factory=list)
    same: dict = field(default_factory=dict)
    idle: bool = False
    nothing: bool = False
    by_heat: int = 0                                # units whose class is the winter's
    uncovered: list = field(default_factory=list)   # el.Room: with an extractor and no false ceiling for its duct


@dataclass
class Made:
    points: list = field(default_factory=list)
    fresh: list = field(default_factory=list)
    removed: list = field(default_factory=list)


# ---------------------------------------------------------------- its elements

def kind_of(ifc, e):
    params = ifc._params(e)
    if e.is_a("IfcAirTerminal"):
        return EXTRACTOR if params.get("Terminal") == VALVE else None
    return params.get("Equipamento") if params.get("Equipamento") in EQUIPMENT else None


def place(doc, o, e):
    if o.ifc_class == "IfcAirTerminal":
        x, y, z = doc.ifc._placement_si(e)[:3, 3]
        return float(x), float(y), float(z), 0.0
    p = doc.ifc.equipment_params(o.id)
    return (*map(float, p["base"]), p["angle"])


def back_of(kind, base, angle):
    """(the middle of a unit's back in plan, the way out of its wall)."""
    a, half = math.radians(angle), EQUIPMENT[kind][1][1] / 2.0
    out = np.array((math.sin(a), -math.cos(a)))
    return np.asarray(base[:2], float) - out * half, out


def number(ifc, guid, key):
    """What is kept on an element as a number, or None."""
    e = ifc.by_guid(guid)
    try:
        value = float(ifc._params(e).get(key)) if e is not None else 0.0
    except (TypeError, ValueError):
        return None
    return value or None


def mate_of(ifc, guid):
    """The unit another works with, still there, or None."""
    e = ifc.by_guid(guid)
    other = ifc._params(e).get(MATE) if e is not None else None
    return other if other and ifc.by_guid(other) is not None else None


def asks(row):
    """W a room asks a unit for: the more of its cooling and its heating; None: not worked out."""
    if row.cool.missing:
        return None
    return row.cool.watts if row.heat.missing else max(row.cool.watts, row.heat.watts)


def by_lines(doc):
    """{unit: the one it works with} of those joined by refrigerant pipes that are drawn."""
    out = {}
    for net in mep.graph(doc).networks:
        if (net.system or "").startswith("refrigerant"):
            ends = {g: kind_of(doc.ifc, doc.ifc.by_guid(g)) for g, _port, _member in net.equipment
                    if doc.get(g) is not None and doc.get(g).ifc_class == "IfcUnitaryEquipment"}
            inside, outside = [g for g, k in ends.items() if k != OUTDOOR], [g for g, k in ends.items() if k == OUTDOOR]
            if len(outside) == 1:
                out.update({g: outside[0] for g in inside})
                out[outside[0]] = inside[0] if len(inside) == 1 else None
    return {g: other for g, other in out.items() if other}


# ---------------------------------------------------------------- the plan

def _busy(doc, room, low, high, skip):
    """[polygon] of what hangs in a room between two levels."""
    out = []
    for o in doc.objects.values():
        if not getattr(o, "is_bim", False) or o.id in skip or o.ifc_class not in me.OVERHEAD + ("IfcCommunicationsAppliance",) or me._bounds(o) is None:
            continue
        lo, hi = me._bounds(o)
        if lo[2] < high and hi[2] > low:
            hull = me._hull(o)
            if hull is not None and hull.intersects(room.polygon):
                out.append(hull)
    return out


def _over(doc, room, z, skip):
    """[polygon] of what is in a room's ceiling: what hangs there, and the lights but for the program's, which are put off this."""
    lights = []
    for p in room.there:
        if p.kind in ("light", "emergency_light"):
            stamp = me.stamp_of(doc.ifc, p.id)
            if stamp is None or me._point_state(doc, doc.get(p.id), doc.ifc.by_guid(p.id), p.kind, stamp) != "free":
                lights.append(Point(*p.at).buffer(0.25))
    return _busy(doc, room, z - 0.10, z + 0.06, skip) + lights


def _valve_level(doc, room, storey, level):
    """(how high over the floor an extractor's face is, whether a false ceiling hides its duct): with none, it hangs under the slab with
    room for its neck — nothing goes into the slab."""
    p = room.polygon.representative_point()
    z = doc.ifc.ceiling_z_at((p.x, p.y), storey)
    if z is not None:
        return float(z) - level, True
    from .bim import LIGHT_TRIM
    return me.light_z(doc, (p.x, p.y), storey, level) + me.LIGHT_DEEP + LIGHT_TRIM - FACE - NECK - 0.01 - level, False


def _openings(read):
    """[(polygon, the way out)] of the ground floor's doors and windows, and the middles of the doors one comes in by."""
    keep, entrance = [], []
    for room in read.rooms:
        if room.storey != 0 or not room.sides:
            continue
        for d in [*(d for d in room.doors if d.outside), *room.windows]:
            a, b = np.asarray(d.a, float), np.asarray(d.b, float)
            side = min(room.sides, key=lambda s: abs(float(np.dot((a + b) / 2 - s.p, s.inward))) + (0.0 if abs(float(np.dot(b - a, s.inward))) < 0.05 else 9.0))
            way = -np.asarray(side.inward, float)
            keep.append((Polygon([tuple(p) for p in (a, b, b + way * 0.5, a + way * 0.5)]).buffer(1e-3), tuple(map(float, way))))
            if hasattr(d, "outside") and room.use in ("entrada", "circulacao", "estar", "refeicoes"):
                entrance.append(tuple(map(float, (a + b) / 2 + way * 0.3)))
    return keep, entrance


def _outside(doc, read, skip):
    """(the hv.Outside of the project, the roof's level or None)."""
    from . import mep_supply as su
    from . import mep_water as mw
    there = mw.read(doc)
    out, level = hv.Outside(), read.storeys[0][2]
    ring = there.footprint
    if ring is not None and not ring.is_empty:
        out.ring = max(getattr(ring, "geoms", [ring]), key=lambda g: g.area).simplify(0.01)
        out.standing = [p for p in su._standing(doc, level + 0.05, level + STANDS, skip) if not ring.buffer(0.05).contains(p.centroid)]
    out.keep, out.entrance = _openings(read)
    out.lot, out.turn, out.terrace = there.lot, there.angle, mep.settings(doc)["terrace"] == "yes"
    roof = su.flat_roof(doc)
    if roof is not None:
        out.roof = roof[0]
        out.on_roof = su._standing(doc, roof[1] + 0.05, roof[1] + STANDS, skip)
    return out, None if roof is None else float(roof[1])


def _pairs(doc, there):
    """What goes with a unit the architect moved, changed or locked stays as it is too."""
    held = set(there.locked) | set(there.by_hand)
    for g in list(there.free):
        if mate_of(doc.ifc, g) in held:
            del there.free[g]
            there.by_hand.append(g)


def plan(doc, rooms="all", where="auto", extract=True):
    """What generating the air conditioning would do now."""
    options = {"rooms": rooms, "where": where, "extract": bool(extract)}
    ifc, read, there = doc.ifc, me.read(doc, None), mm.there(doc, SYSTEM)
    _pairs(doc, there)
    out = Plan(None, read, there, options)
    if not read.rooms:
        out.layout, out.nothing = hv.Plan(), True
        return out
    shut = mep.settings(doc)["shades"] == "shut"
    out.loads = ml.rows(doc, shut, read)
    watts, winter = {}, set()
    for r in out.loads:
        watts[r.room.id] = asks(r)                          # (it warms the room too: the class is for the more it asks)
        if watts[r.room.id] is not None and watts[r.room.id] > r.cool.watts:
            winter.add(r.room.id)
    index = {g: k for k, (g, _n, _z) in enumerate(read.storeys)}
    by_id = {r.id: r for r in read.rooms}
    served, extracted, taken, held, stay, inside, outdoors = set(), set(), [], [], {}, set(), set()
    ours = {*there.locked, *there.by_hand}                  # (0.736: the program's that stay: each is one of those asked for)
    for o, e, kind in mm.elements(doc, SYSTEM):
        if o.id in there.free:
            continue
        x, y, _z, angle = place(doc, o, e)
        if kind == OUTDOOR:
            back, way = back_of(kind, (x, y), angle)
            (held if o.id in ours else taken).append((hv._box(back, np.array((way[1], -way[0])), way, hv.OUTDOOR[0] + hv.BESIDE, 0.0, hv.OUTDOOR[1] + hv.FRONT).buffer(-0.01),
                                                      float(me._bounds(o)[0][2]) > read.storeys[0][2] + 2.0))
            outdoors |= {o.id} & ours
            continue
        room = _room_at(read, index.get(o.storey), x, y)
        if room is not None and kind == INDOOR and o.id in ours:
            stay.setdefault(room.id, []).append(tuple(map(float, back_of(kind, (x, y), angle)[0])))
            inside.add(o.id)
        elif room is not None:
            (extracted if kind == EXTRACTOR else served).add(room.id)
    supplied, taken_out = _by_terminals(doc, read, index)
    served, extracted = served | supplied, extracted | taken_out
    skip = set(there.free)
    site, roof = _outside(doc, read, skip | outdoors)
    levels = [z for _g, _n, z in read.storeys]
    serve, sides = ROOMS[rooms], ml.read(doc, shut, read).sides
    made = {r.room.id: r.made.height for r in out.loads}
    asked = [r for r in read.rooms if r.use in serve or r.use in hv.EXTRACTED]
    heights = {r.id: made.get(r.id) or me._face(doc, r.polygon, read.storeys[r.storey][0], levels[r.storey]) for r in asked if r.use in serve}
    valves = {r.id: _valve_level(doc, r, read.storeys[r.storey][0], levels[r.storey]) for r in asked if r.use in hv.EXTRACTED}
    heights.update({g: high for g, (high, _hidden) in valves.items()})
    dropped = [(k, index[s], (x, y)) for k, s, x, y in there.dropped if s in index]
    out.layout = hv.layout(asked, watts, levels + [roof if roof is not None else levels[-1] + 3.0], site, serve, sides, heights, served, taken,
                           {r.id: _busy(doc, r, levels[r.storey] + UP[0], levels[r.storey] + UP[1], skip | inside) for r in asked if r.use in serve},
                           where, options["extract"], extracted, el.axis_of(read.rooms), dropped,
                           {r.id: _over(doc, r, levels[r.storey] + heights[r.id], skip) for r in asked if r.use in hv.EXTRACTED}, stay, held)
    out.by_heat = sum(1 for u in out.layout.units if u.kind == INDOOR and u.room in winter)
    out.uncovered = [by_id[u.room] for u in out.layout.units if u.kind == EXTRACTOR and not valves[u.room][1]]
    out.items = [_item(doc, out, u, by_id[u.room], roof, heights) for u in out.layout.units]
    out.same = mm.match(there, out.items)
    out.nothing = not out.items and not there.free
    if len(out.same) == len(out.items) and len(there.free) == len(out.same) and there.options == options:
        out.idle = all(mate_of(ifc, out.same[k]) == (out.same[u.mate] if u.mate is not None else None)
                       for k, u in enumerate(out.layout.units) if u.kind == INDOOR)
    return out


def _by_terminals(doc, read, index):
    """({rooms whose air comes by a diffuser}, {those whose air a grille takes out}): the architect's own, and the ducts'."""
    ifc, out = doc.ifc, {"supply": set(), "return": set()}
    for o in doc.objects.values():
        if getattr(o, "is_bim", False) and o.ifc_class == "IfcAirTerminal" and kind_of(ifc, ifc.by_guid(o.id)) is None:
            x, y = ifc._placement_si(ifc.by_guid(o.id))[:2, 3]
            room = _room_at(read, index.get(o.storey), x, y)
            if room is not None:
                out[ifc.terminal_params(o.id)["air"]].add(room.id)
    return out["supply"], out["return"]


def _room_at(read, storey, x, y):
    here = Point(float(x), float(y))
    holding = [(r.polygon.area, r.id, r) for r in read.rooms if r.storey == storey and r.polygon.buffer(0.10).contains(here)]
    return min(holding, key=lambda h: h[:2])[2] if holding else None


def _item(doc, found, u, room, roof, heights):
    storeys = found.read.storeys
    guid, _name, level = storeys[u.storey]
    if u.kind == EXTRACTOR:
        return mm.Item(u.kind, guid, (float(u.at[0]), float(u.at[1]), level + heights[room.id]), 0.0, {"flow": u.flow})
    way = np.asarray(u.out, float)
    turn = math.degrees(math.atan2(way[0], -way[1])) + 0.0
    at = np.asarray(u.at, float) + way * EQUIPMENT[u.kind][1][1] / 2.0
    if u.kind == INDOOR:
        base = level + hv.BASE
    elif u.roof:
        base = roof + FEET
        guid = next((g for g, _n, z in reversed(storeys) if z <= roof + 0.30), guid)
    else:
        base = storeys[0][2] + FEET
        guid = storeys[0][0]
    row = next((r for r in found.loads if r.room.id == u.room), None)
    data = {"kw": u.size, "w": ml.math_round(u.load)}
    if u.kind == INDOOR and row is not None and not row.heat.missing:
        data["heat"] = ml.math_round(row.heat.watts * u.load / max(row.cool.watts, row.heat.watts, 1.0)) if u.load else 0.0
    return mm.Item(u.kind, guid, (float(at[0]), float(at[1]), float(base)), turn, data)


# ---------------------------------------------------------------- making

def apply(doc, found, label):
    """A plan made in the project in one undo step; none when it is there already. Returns Made."""
    out = Made()
    if found.idle or found.nothing:
        out.points = [found.same[k] for k in sorted(found.same)]
        return out
    units, numbers = found.layout.units, {}

    def build(ifc, item, k):
        if item.kind not in numbers:
            numbers[item.kind] = max((int(m.group(1)) for cls in CLASSES for e in ifc.file.by_type(cls) if kind_of(ifc, e) == item.kind
                                      for m in [re.search(r"(\d+)$", e.Name or "")] if m), default=0)
        numbers[item.kind] += 1
        name = "{} {}".format(t("mep.hv.name." + item.kind), numbers[item.kind])
        if item.kind == EXTRACTOR:
            e = ifc.add_air_terminal(item.at[:2], item.at[2], VALVE, name, storey=item.storey)
            ifc._set_params(e, {FLOW: item.data["flow"]})
            return e
        e = ifc.add_equipment(np.asarray(item.at, float), item.angle, item.kind, name, storey=item.storey)
        ifc._set_params(e, {k: v for k, v in ((SIZE, item.data.get("kw")), (LOAD, item.data.get("w")), (HEAT, item.data.get("heat"))) if v})
        return e

    def after(ifc, guids):
        fresh = {g for k, g in enumerate(guids) if k not in found.same}
        for k, u in enumerate(units):
            if u.kind != INDOOR:
                continue
            a, b = guids[k], guids[u.mate] if u.mate is not None else ""
            for g, other in ((a, b), (b, a)):
                if g and (ifc._params(ifc.by_guid(g)).get(MATE) or "") != other:
                    ifc._set_params(ifc.by_guid(g), {MATE: other})
            if b in fresh:                                  # (a pair, one number)
                tail = re.search(r"(\d+)$", ifc.by_guid(a).Name or "")
                if tail:
                    ifc.by_guid(b).Name = "{} {}".format(t("mep.hv.name." + OUTDOOR), tail.group(1))
    out.points, out.fresh, out.removed = mm.make(doc, SYSTEM, found.there, found.items, found.options, label, build, after)
    return out


# ---------------------------------------------------------------- as it is

@dataclass
class Unit:
    guid: str
    name: str
    kind: str
    room: object = None             # el.Room
    size: float = None              # kW, as it was chosen
    mate: str = None
    line: float = 0.0               # m to its outdoor unit, estimated
    fed: bool = False               # in a circuit
    flow: float = None
    outer: bool = True              # its back on an outer wall
    made: bool = False              # the program's


@dataclass
class Report:
    read: me.Read
    loads: list = field(default_factory=list)           # [ml.Row]
    missing: list = field(default_factory=list)         # what is wanting for them (core/mep/loads.py's codes)
    units: list = field(default_factory=list)           # [Unit]
    faults: list = field(default_factory=list)          # [(code, id)]
    bare: list = field(default_factory=list)            # rooms to stay in with no unit
    stuffy: list = field(default_factory=list)          # bathrooms with neither a window nor an extractor
    load: float = 0.0                                   # W: the rooms' greatest loads, added
    heat: float = 0.0


def report(doc, read=None):
    """The rooms' loads and the air conditioning as they are now, whoever put it. Changes nothing."""
    ifc, read = doc.ifc, read if read is not None else me.read(doc, None)
    out = Report(read)
    if not read.rooms:
        return out
    shut = mep.settings(doc)["shades"] == "shut"
    out.loads = ml.rows(doc, shut, read)
    out.missing = sorted({code for r in out.loads for code, _what in r.cool.missing})
    out.load, out.heat = sum(r.cool.watts for r in out.loads), sum(r.heat.watts for r in out.loads)
    index, axis = {g: k for k, (g, _n, _z) in enumerate(read.storeys)}, el.axis_of(read.rooms)
    sides, where, by_room, aired = ml.read(doc, shut, read).sides, {}, {}, set()
    found, joined = mm.elements(doc, SYSTEM), by_lines(doc)
    for o, e, kind in found:
        where[o.id] = place(doc, o, e)
    for o, e, kind in found:
        x, y, z, angle = where[o.id]
        room = _room_at(read, index.get(o.storey), x, y) if kind != OUTDOOR else None
        unit = Unit(o.id, o.name or "", kind, room, number(ifc, o.id, SIZE), mate_of(ifc, o.id) or joined.get(o.id), flow=number(ifc, o.id, FLOW),
                    fed=ifc.circuit_of(o.id) is not None, made=mm.stamp_of(ifc, o.id, SYSTEM) is not None)
        out.units.append(unit)
        if kind == EXTRACTOR:
            aired.add(room.id if room is not None else None)
            continue
        if kind == INDOOR and room is not None:
            back, _way = back_of(kind, (x, y), angle)
            unit.outer = any(a - 0.10 <= float(np.dot(back - s.p, s.along)) <= b + 0.10 and abs(float(np.dot(back - s.p, s.inward))) < 0.15
                             for k, a, b in sides.get(room.id, ()) for s in (room.sides[k],))
        if kind != OUTDOOR and room is not None:
            by_room.setdefault(room.id, []).append(unit)
        if kind == INDOOR and unit.mate in where:
            m = where[unit.mate]
            unit.line = hv.line_length((x, y), m[:2], m[2] - z, axis)
    paired = {u.mate for u in out.units if u.kind == INDOOR and u.mate}
    fed = {u.guid for u in out.units if u.fed}
    for u in out.units:
        if u.kind == INDOOR:
            out.faults += [("alone", u.guid)] if u.mate is None else [("long", u.guid)] if u.line > hv.LINE_MOST else []
            out.faults += [("dry", u.guid)] if not u.outer else []
            out.faults += [("no_size", u.guid)] if u.size is None and u.made else []       # (what the architect puts, he sizes)
        elif u.kind == OUTDOOR and u.mate not in where and u.guid not in paired:
            out.faults.append(("widow", u.guid))
        if u.kind != EXTRACTOR and not u.fed and u.mate not in fed and not (u.kind == OUTDOOR and u.mate in where):
            out.faults.append(("unfed", u.guid))
    loads = {r.room.id: r for r in out.loads}
    for g, units in by_room.items():
        row, sizes = loads.get(g), [u.size for u in units]
        if row is not None and asks(row) is not None and all(sizes) and asks(row) > sum(sizes) * 1000.0 * SHORT:
            out.faults.append(("short", units[0].guid))
    supplied, taken_out = _by_terminals(doc, read, index)
    aired |= taken_out
    for room in read.rooms:
        if el.left_alone(room):
            continue
        if room.use in ml.STAY and room.id not in by_room and room.id not in supplied:
            out.bare.append(room)
        if room.use in hv.EXTRACTED and not room.windows and room.id not in aired:
            out.stuffy.append(room)
    out.units.sort(key=lambda u: (u.kind != INDOOR, u.kind != OUTDOOR, _n(u.name), u.name, u.guid))
    return out


def _n(name):
    tail = re.search(r"(\d+)$", name or "")
    return int(tail.group(1)) if tail else 0


def parts_of(load, most=3):
    """[(what, W)] of the most of a load, the greatest first."""
    return [(k, w) for k, w in sorted(load.parts.items(), key=lambda p: (-p[1], p[0])) if w >= 1.0][:most]


SYSTEM = mm.register(mm.System("hvac", STAMP, CLASSES, kind_of, place, lambda doc, options: plan(doc, **dict(DEFAULTS, **options)), apply))
