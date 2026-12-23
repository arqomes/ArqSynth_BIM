"""(0.725) AutoMEP's electrical points, boards and circuits on a project (docs/ARQSYNTH_AUTOMEP.md §7-C): the building read
as core/mep/electrical.py sees it — its rooms with their furniture and doors (model/furnish.py), the equipment that is
fed, what is there already —, the plan made with the points, lights, circuits and conduits the program already had
(ifc/electrical.py, circuits.py, conduits.py), and what the architect did kept.

Every point and circuit the program makes says how it was made. Made again: one still as it was made is the program's to
take and make anew; one the architect moved, changed or locked stays, and so does every point of a circuit he changed;
one he deleted is not made again. (0.728) A point or a circuit the new plan has again just as it is is not taken and made
anew but left where it is (`_still`). Nothing here is a calculation by an engineer."""

import hashlib
import json
import math
import weakref
from dataclasses import dataclass, field

import numpy as np
import shapely
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

from ..core.appliances import HEATERS
from ..core.mep import electrical as el
from ..core.mesh import TriMesh
from ..i18n import lang, t
from ..ifc import catalog
from ..ifc.circuits import POWERS, TYPES, VOLTAGE
from ..ifc.electrical import DATA, FIRE, POINTS
from . import mep
from . import mep_made as mm
from .mep_water import LOCK, _axis

STAMP = "AutoMEPEletrico"           # a point's, a circuit's, a conduit's: how the program made it (JSON); the building's:
#                                     what was last made (its signature; each point's place, those deleted since)
COMMANDS = "Comanda"                # a switch's: the lights it is for (their GlobalIds) — not the way of the cables
LUMENS = "FluxoLm"                  # a light's: the lumens the architect said it gives
WHAT = ("all", el.OUTLETS, el.LIGHTS)
KINDS = {"all": tuple(TYPES), el.LIGHTS: ("lighting",), el.OUTLETS: ("outlets", "kitchen", "appliance", "hvac")}
POINT_CLASSES = ("IfcOutlet", "IfcSwitchingDevice", "IfcLightFixture", "IfcJunctionBox", "IfcElectricDistributionBoard")
SEEN = POINT_CLASSES + ("IfcCommunicationsAppliance",)      # (0.733: the telecommunications' are on the same walls)
OVERHEAD = ("IfcBeam", "IfcDuctSegment", "IfcDuctFitting", "IfcAirTerminal", "IfcUnitaryEquipment", "IfcSensor",
            "IfcFireSuppressionTerminal", "IfcPipeSegment", "IfcPipeFitting", "IfcCableCarrierSegment")
LIGHT_DEEP = 0.06                   # m: a light's body over its face
MOVED = 0.005                       # m: a point this far from where it was made was moved
SAME = 0.002                        # m: a point this near where the plan has one is that one already (0.728)
COMMON = ""                         # the unit of the parts common to several dwellings
STAIRS = ("escada", "elevador", "ascensor", "stair", "lift", "elevator")
CONDUIT = "tubo_vd20"
BESIDES = {"double_bed": ("bed", 0), "bed": ("bed", 0), "sofa": ("sofa", 1), "basin": ("basin", 1),
           "shower": ("bathing", 0), "bath": ("bathing", 1)}       # (another program's: the reader's kind -> the
#                                     category, and which side of its box is its back: 0 a short one, 1 a long one)


@dataclass
class Read:
    rooms: list = field(default_factory=list)           # [el.Room]
    units: dict = field(default_factory=dict)           # unit -> its name in words
    boards: dict = field(default_factory=dict)          # unit -> [(id, (x, y), storey)] of the boards that stay
    storeys: list = field(default_factory=list)         # [(guid, name, level)]
    points: list = field(default_factory=list)          # the program's, free to be made again
    circuits: list = field(default_factory=list)
    conduits: list = field(default_factory=list)
    locked: int = 0                                     # its points and circuits that stay: locked…
    by_hand: int = 0                                    # …moved, changed
    old: int = 0                                        # points of the one-storey proposal there was before
    no_room: list = field(default_factory=list)         # points and equipment in no room
    dropped: list = field(default_factory=list)         # [(kind, storey guid, x, y)] the architect deleted
    kitchens: dict = field(default_factory=dict)        # unit -> its kitchens, when it has several
    twins: list = field(default_factory=list)           # (0.728) [(name, name)] of two rooms in one space: dealt with as one


@dataclass
class Plan:
    layout: el.Plan
    read: Read
    what: str
    options: dict
    sign: str = ""
    idle: bool = False
    heights: list = field(default_factory=list)         # the level of each light's face (0: not a light)
    points: dict = field(default_factory=dict)          # (0.728) {place in the layout's points: the one there already}
    circuits: dict = field(default_factory=dict)        # {place in the layout's circuits: the one there already}
    nothing: bool = False                               # nothing to be made, nothing free to be made again: it is all
    #                                                     locked or the architect's


@dataclass
class Made:
    points: list = field(default_factory=list)          # new ones
    circuits: list = field(default_factory=list)        # all, new or not
    conduits: list = field(default_factory=list)
    removed: list = field(default_factory=list)
    kept: list = field(default_factory=list)            # (0.728) points there were and stay as they are
    fresh: list = field(default_factory=list)           # the circuits made now
    resized: list = field(default_factory=list)         # circuits that stay and are given another breaker or section


# ---------------------------------------------------------------- the marks

def _json(raw):
    try:
        found = json.loads(raw) if raw else None
    except (TypeError, ValueError):
        return None
    return found if isinstance(found, dict) else None


def stamp_of(ifc, guid):
    e = ifc.by_guid(guid)
    return _json(ifc._params(e).get(STAMP)) if e is not None else None


def is_locked(ifc, guid):
    e = ifc.by_guid(guid)
    return bool(e is not None and ifc._params(e).get(LOCK))


def _kept(doc):
    building = mep._building(doc.ifc)
    return (_json(doc.ifc._params(building).get(STAMP)) if building is not None else None) or {}


def kind_of(ifc, e):
    """An electrical element's kind (ifc/electrical.POINTS', or "light"), or None: a fire one with no part in this."""
    kind = ifc._params(e).get("Ponto")
    if kind in POINTS:
        return kind if kind not in FIRE or kind == "emergency_light" else None
    if e.is_a("IfcLightFixture"):
        return "emergency_light" if (getattr(e, "PredefinedType", None) or "") == "SECURITYLIGHTING" else "light"
    if e.is_a("IfcSwitchingDevice"):
        return "switch"
    if e.is_a("IfcElectricDistributionBoard"):
        return "board"
    if e.is_a("IfcJunctionBox"):
        return "junction_box"
    if e.is_a("IfcCommunicationsAppliance"):            # (0.733: another program's: a router, an access point…)
        return "wifi_point" if (getattr(e, "PredefinedType", None) or "") in ("ROUTER", "REPEATER", "GATEWAY") else None
    return {"DATAOUTLET": "data_outlet", "COMMUNICATIONSOUTLET": "data_outlet", "TELEPHONEOUTLET": "data_outlet",
            "AUDIOVISUALOUTLET": "tv_outlet"}.get(getattr(e, "PredefinedType", None) or "", "outlet")


def _where(doc, o, e):
    """(x, y, height of its middle in the world, the way out of its wall or None) of a point."""
    ifc = doc.ifc
    if ifc.kind_of(o.id) == "electrical":
        p = ifc.point_params(o.id)
        turn = math.radians(p["angle"])
        return (float(p["back"][0]), float(p["back"][1]), float(p["back"][2]) + p["height"],
                (-math.sin(turn), math.cos(turn)))
    if e.is_a("IfcLightFixture") and ifc.kind_of(o.id) == "light":
        m = ifc._placement_si(e)
        return float(m[0, 3]), float(m[1, 3]), float(m[2, 3]), None
    lo, hi = (np.asarray(c, float) for c in o.mesh.bounds())
    return float(lo[0] + hi[0]) / 2, float(lo[1] + hi[1]) / 2, float(lo[2] + hi[2]) / 2, None


def _point_stamp(kind, at, level):
    return {"k": kind, "at": [round(float(v), 3) + 0.0 for v in at], "z": round(float(level), 4)}


def _levels(ifc):
    return {g: float(z) for g, _n, z in ifc.storeys()}


def _rise(ifc, guid, stamp):
    """How much the storey something was made on went up since (0.728): what is on it went with it, moved by nobody."""
    return _levels(ifc).get(ifc.storey_of(guid), stamp["z"]) - stamp["z"] if stamp.get("z") is not None else 0.0


def _circuit_state(doc, guid, stamp):
    """"locked" | "by_hand" | "free" of a circuit the program made."""
    ifc = doc.ifc
    if is_locked(ifc, guid):
        return "locked"
    circuit = ifc.by_guid(guid)
    params, inside = ifc._circuit_params(circuit), ifc.circuit_points(guid)
    if (circuit.Name or "") != stamp.get("name") or (params.get("Tipo") or "") != stamp.get("kind") \
            or (params.get("Quadro") or "") != stamp.get("board"):
        return "by_hand"
    mine = set(stamp.get("points") or ())
    for g in inside:
        e = ifc.by_guid(g)
        if e.is_a("IfcCableCarrierSegment") or e.is_a("IfcCableCarrierFitting"):
            made = stamp_of(ifc, g)
            if made is None or ("ax" in made and _gone(ifc, g, made["ax"], _rise(ifc, g, made))):
                return "by_hand"
        elif g not in mine:
            return "by_hand"
    there = set(inside)
    return "by_hand" if any(g not in there and ifc.by_guid(g) is not None for g in mine) else "free"


def _gone(ifc, guid, axis, rise=0.0):
    d, foot = np.array(axis[:3]), np.array(axis[3:]) + (0.0, 0.0, rise)
    foot = foot - d * float(np.dot(foot, d))
    try:
        now = _axis(ifc, guid)
    except Exception:                                   # noqa: BLE001 (changed for one we cannot read)
        return True
    return math.dist(now[:3], d) > 0.01 or math.dist(now[3:], foot) > 0.01


def _point_state(doc, o, e, kind, stamp):
    if is_locked(doc.ifc, o.id):
        return "locked"
    x, y, z, _way = _where(doc, o, e)
    z -= _rise(doc.ifc, o.id, stamp)
    return "by_hand" if kind != stamp.get("k") or math.dist((x, y, z), stamp.get("at") or (1e9, 0, 0)) > MOVED else "free"


# ---------------------------------------------------------------- reading the building

def _units(doc, facts, uses):
    """{room: its unit} and {unit: its name}: each dwelling — a house's rooms are all of its one —, the parts common to
    several; with no dwelling, each storey. A dwelling has a kitchen: rooms with no door to the rest are not one."""
    names = {facts.of_room.get(g) for g, use in uses.items() if use == "cozinha"} - {None}
    of, words = {}, {}
    storeys = {g: n for g, n, _z in doc.storeys()}
    for guid, room in facts.rooms.items():
        if len(names) == 1:
            of[guid] = next(iter(names))
        elif names:
            of[guid] = facts.of_room.get(guid) if facts.of_room.get(guid) in names else COMMON
        else:
            of[guid] = "@" + str(room.storey)
    for unit in set(of.values()):
        words[unit] = t("mep.el.common") if unit == COMMON else storeys.get(unit[1:], "") if unit.startswith("@") else unit
    return of, words


def _bounds(o):
    box = o.mesh.bounds() if getattr(o, "mesh", None) is not None else None
    return None if box is None else tuple(np.asarray(c, float) for c in box)


_HULLS = weakref.WeakKeyDictionary()    # (0.740) mesh -> its outline: an element's shape never changes, it gets another one


def _hull(o):
    if type(o.mesh) is TriMesh and o.mesh in _HULLS:
        return _HULLS[o.mesh]
    verts = np.asarray(o.mesh.verts, dtype=float)
    hull = shapely.convex_hull(shapely.multipoints(verts[:, :2])) if len(verts) >= 3 else None      # (0.744: all its points at once)
    hull = hull if hull is not None and hull.geom_type == "Polygon" else None
    if type(o.mesh) is TriMesh:
        _HULLS[o.mesh] = hull
    return hull


class _Solid:
    """The walls by plan, storey by storey, at the height of the points: where there is no wall there is no outlet."""

    def __init__(self, doc):
        self.doc, self.all = doc, []
        for o in doc.objects.values():
            if not getattr(o, "is_bim", False) or not o.ifc_class.startswith("IfcWall"):
                continue
            box = _bounds(o)
            if box is None:
                continue
            strip = None
            if doc.ifc.kind_of(o.id) == "wall":
                a, b, thick = doc.ifc.wall_axis(o.id)
                d = (b - a)[:2] / max(float(np.linalg.norm((b - a)[:2])), 1e-9)
                n = np.array((-d[1], d[0])) * thick / 2
                strip = Polygon([tuple(p) for p in (a[:2] + n, b[:2] + n, b[:2] - n, a[:2] - n)])
            if strip is None or not strip.is_valid:     # (a curved one, another program's: its own shape)
                strip = _hull(o)
            if strip is not None:
                self.all.append((float(box[0][2]), float(box[1][2]), strip.buffer(0.10), o.id))

    def at(self, level):
        here = [(poly, guid) for lo, hi, poly, guid in self.all if lo <= level + 0.30 and hi >= level + 1.20]
        return unary_union([p for p, _g in here]) if here else None, [g for _p, g in here]


def _gaps(doc, walls):
    """[el.Window] of the walls' openings with nothing in them: a passage is as a door to what is on the wall."""
    ifc, out = doc.ifc, []
    for guid in walls:
        if ifc.kind_of(guid) != "wall":
            continue
        e = ifc.by_guid(guid)
        a, b, _thick = ifc.wall_axis(guid)
        along = (b - a) / max(float(np.linalg.norm(b - a)), 1e-9)
        frame = ifc._placement_si(e)
        for opening, x0, x1 in ifc._openings_along(e):
            if getattr(opening, "HasFillings", None) or x1 - x0 < 0.05 or ifc.is_structure_cut(opening):
                continue
            low, high = ifc._local_aabb(opening, frame)
            base = float(frame[2, 3])
            p, q = a + along * x0, a + along * x1
            out.append((el.Window(tuple(map(float, p[:2])), tuple(map(float, q[:2])), base + float(low[2]),
                                  base + float(high[2])), guid))
    return out


def _frame_of(ring, sides, long):
    """A box's middle, the angle it is turned and its size, its back the side of that kind nearest to a wall — for the
    furniture of another program: its frame is not known."""
    corners = [np.asarray(p, float) for p in list(Polygon(ring).minimum_rotated_rectangle.exterior.coords)[:4]]
    middle = sum(corners) / 4.0
    best = None
    lengths = [float(np.linalg.norm(corners[(k + 1) % 4] - corners[k])) for k in range(4)]
    for k in range(4):
        if (lengths[k] >= lengths[(k + 1) % 4] - 1e-6) != bool(long) and abs(lengths[k] - lengths[(k + 1) % 4]) > 0.02:
            continue
        mid = (corners[k] + corners[(k + 1) % 4]) / 2.0
        far = min((abs(float(np.dot(mid - s.p, s.inward))) for s in sides
                   if -0.3 <= float(np.dot(mid - s.p, s.along)) <= s.length + 0.3), default=9.0)
        if best is None or far < best[0] - 1e-6:
            best = (far, mid - middle, lengths[k], lengths[(k + 1) % 4])
    _far, back, w, d = best
    return tuple(map(float, middle)), math.degrees(math.atan2(-back[0], back[1])), (w, d)


def _things(room, inside, known):
    out = []
    kinds = dict(inside)
    for item in room.items:
        found = known.get(item.piece) if item.piece else None
        thing = el.Thing(item.key, list(item.ring), item.base, item.height, light=bool(found and found.light))
        if found is not None:
            thing.category, thing.key = found.category, found.key
            thing.at, thing.angle, thing.size = (item.x, item.y), item.angle, tuple(item.size[:2])
        elif kinds.get(item.key) in BESIDES:
            thing.category, long = BESIDES[kinds[item.key]]
            thing.at, thing.angle, thing.size = _frame_of(item.ring, room.sides(), long)
        elif kinds.get(item.key) == "sink":
            thing.category, thing.key = "kitchen", "lava_loica"
        elif kinds.get(item.key) == "kitchen_cabinet" and item.base < 0.5 and item.height < 1.1:
            thing.category, thing.key = "kitchen", "armario_base"
        out.append(thing)
    return out


def _elements(doc):
    """[(object, its IFC element, its kind)] of the electrical points and lights."""
    out = []
    for o in doc.objects.values():
        if getattr(o, "is_bim", False) and o.ifc_class in SEEN:
            e = doc.ifc.by_guid(o.id)
            kind = kind_of(doc.ifc, e) if e is not None else None
            if kind is not None and getattr(o, "mesh", None) is not None and o.mesh.bounds() is not None:
                out.append((o, e, kind))
    return out


def _states(doc, found, what):
    """What of the program's may be made again: fills `found` and says what stays: ({point: in a circuit}, boards kept)."""
    ifc, wired, keep_boards = doc.ifc, {}, set()
    for guid, _name in ifc.circuits():
        stamp = stamp_of(ifc, guid)
        kind = ifc._circuit_params(ifc.by_guid(guid)).get("Tipo") or "outlets"
        state = _circuit_state(doc, guid, stamp) if stamp is not None else "theirs"
        if state == "free" and kind in KINDS.get(what, ()):
            found.circuits.append(guid)
            found.conduits += [g for g in ifc.circuit_points(guid) if stamp_of(ifc, g) is not None
                               and ifc.by_guid(g).is_a() in ("IfcCableCarrierSegment", "IfcCableCarrierFitting")]
            continue
        if state == "locked":
            found.locked += 1
        elif state == "by_hand":
            found.by_hand += 1
        wired.update({g: guid for g in ifc.circuit_points(guid)})
        board = ifc._circuit_params(ifc.by_guid(guid)).get("Quadro")
        if board:
            keep_boards.add(board)
    return wired, keep_boards


def read(doc, what="all", facts=None):
    """The building as the layout reads it. what None: everything there is stays (to look at it as it is)."""
    from ..verify import reader
    from . import furnish, program_rules
    from .electrical_proposal import PROPOSAL
    out, ifc = Read(), doc.ifc
    out.storeys = sorted(((g, n, float(z)) for g, n, z in doc.storeys()), key=lambda s: s[2])
    facts = facts if facts is not None else reader.read(doc)
    if not facts.rooms:
        return out
    index = {g: k for k, (g, _n, _z) in enumerate(out.storeys)}
    uses = program_rules.room_uses(doc, facts)
    of, out.units = _units(doc, facts, uses)
    kitchens = {}
    for guid, use in uses.items():
        if use == "cozinha":
            kitchens.setdefault(of[guid], []).append(guid)
    out.kitchens = {unit: len(found) for unit, found in kitchens.items() if len(found) > 1 and unit != COMMON
                    and not unit.startswith("@")}
    known, solid = furnish.library()[0], _Solid(doc)
    wired, keep_boards = _states(doc, out, what)
    walls = {g: solid.at(z) for g, _n, z in out.storeys}
    gaps = {g: _gaps(doc, guids) for g, (_poly, guids) in walls.items()}
    hanging = _hanging(doc)
    rooms, plans = {}, {}
    for guid in furnish.rooms_of(doc, facts=facts):
        fact = facts.rooms[guid]
        if fact.storey not in index:
            continue
        seen = furnish.read_room(doc, guid, facts, known)
        if seen is None:
            continue
        level = float(fact.level)
        use = seen.use
        if use == "escada" and fact.use == "comum" and not any(w in fact.name.lower() for w in STAIRS):
            use = "circulacao"                          # (a common hall is a way, not a stair)
        room = el.Room(guid, _room_name(facts.infos[guid]), use, index[fact.storey], seen.polygon, seen.sides(),
                       unit=of[guid], things=_things(seen, facts.inside.get(guid) or (), known))
        room.walls = walls[fact.storey][0]
        for o in seen.openings:
            if o.kind == "door":
                other = next((s for s in facts.sides.get(o.key, ()) if s != guid), None)
                external = other in facts.rooms and facts.rooms[other].external
                room.doors.append(el.Door(o.a, o.b, o.hinge, o.swing, o.head, other if other in facts.rooms else None,
                                          other is None or external))
            else:
                room.windows.append(el.Window(o.a, o.b, o.sill, o.head))
        room.windows += [el.Window(w.a, w.b, w.sill - level, w.head - level) for w, _wall in gaps[fact.storey]]
        z = level + _face(doc, seen.polygon, fact.storey, level) - 0.02
        room.overhead = [poly for lo, hi, poly in hanging if lo < z + LIGHT_DEEP + 0.04 and hi > z - 0.10
                         and poly.intersects(seen.polygon)]
        rooms[guid] = room
        plans.setdefault(fact.storey, []).append((seen.polygon.area, guid, seen.polygon.buffer(0.10)))
    _one_space(out, rooms, plans)

    def room_at(storey, x, y):
        here = Point(x, y)
        holding = [(area, g) for area, g, poly in plans.get(storey, ()) if poly.contains(here)]
        return rooms[min(holding)[1]] if holding else None
    for o, e, kind in _elements(doc):
        stamp = stamp_of(ifc, o.id)
        x, y, z, way = _where(doc, o, e)
        if ifc._params(e).get("Proposta") == PROPOSAL:
            out.old += 1
        state = _point_state(doc, o, e, kind, stamp) if stamp is not None else "theirs"
        if state == "free" and o.id not in wired and o.id not in keep_boards and el.asked(kind, what):
            out.points.append(o.id)
            continue
        if state == "locked":
            out.locked += 1
        elif state == "by_hand":
            out.by_hand += 1
        room = room_at(o.storey, x + (way[0] * 0.05 if way else 0.0), y + (way[1] * 0.05 if way else 0.0))
        if room is None and kind == "door_station" and way is not None:     # (0.733: on the outer face of its room's wall)
            room = next((r for r in (room_at(o.storey, x - way[0] * d, y - way[1] * d) for d in (0.25, 0.45, 0.70, 0.95)) if r is not None), None)
        if room is None:
            out.no_room.append(o.id)                    # (0.728: the program's too — the wall it was on went)
            continue
        level = out.storeys[room.storey][2]
        soft = kind in DATA and what is not None and mm.is_free(doc, o, e)      # (0.733: they follow the electrical points)
        room.there.append(el.There(o.id, kind, (x, y), z - level,
                                   o.id in wired or (what is not None and not el.asked(kind, what)), way, soft, stamp is not None))
        if kind == "board":
            out.boards.setdefault(room.unit, []).append((o.id, (x, y), room.storey))
        elif kind == "wifi_point" and what is not None and not soft:
            room.overhead.append(Point(x, y).buffer(0.15))
    if what != el.LIGHTS:
        _loads(doc, out, rooms, wired)
    for room in rooms.values():
        room.there.sort(key=lambda p: p.id)
        room.things.sort(key=lambda p: p.id)
        room.loads.sort(key=lambda p: p.id)
    for found in out.boards.values():
        found.sort()
    out.rooms = list({id(room): room for room in rooms.values()}.values())
    out.dropped = _dropped(doc, out)
    return out


def _one_space(out, rooms, plans):
    """Two rooms marked in one space — there is no wall between them any more —: one of them is dealt with, or everything
    in it would be made twice (0.728)."""
    for these in plans.values():
        these.sort(key=lambda x: x[:2])
        kept = []
        for area, guid, _poly in list(these):
            poly = rooms[guid].polygon
            twin = next((g for g in kept if poly.intersection(rooms[g].polygon).area
                         > 0.9 * poly.union(rooms[g].polygon).area), None)
            if twin is None:
                kept.append(guid)
                continue
            out.twins.append((rooms[twin].name, rooms[guid].name))
            rooms[guid] = rooms[twin]
            these.remove(next(x for x in these if x[1] == guid))


def _room_name(info):
    return " ".join(x for x in (info.get("number") or "", info.get("name") or "") if x) or "?"


def _hanging(doc):
    """[(bottom, top, footprint)] of what is up there with the lights: beams, ducts, air terminals, detectors, pipes."""
    out = []
    for o in doc.objects.values():
        if getattr(o, "is_bim", False) and o.ifc_class in OVERHEAD and _bounds(o) is not None:
            if stamp_of(doc.ifc, o.id) is not None or o.ifc_class == "IfcCableCarrierSegment" and mm.system_of(doc.ifc, o.id) is not None:
                # (the program's own conduits, and its telecommunications' ducts: 0.733)
                continue
            lo, hi = _bounds(o)
            poly = _hull(o)
            if poly is not None:
                out.append((float(lo[2]), float(hi[2]), poly.buffer(0.03)))
    return out


def _face(doc, poly, storey, level):
    """How high over the floor a light's face is in the middle of a room."""
    p = poly.representative_point()
    return light_z(doc, (p.x, p.y), storey, level) - level


def light_z(doc, at, storey, level):
    """The level of a light's face: set in the ceiling over it; with none, under the slab there; with neither, at the
    program's usual ceiling height."""
    from .bim import CEILING_HEIGHT, LIGHT_TRIM
    z = doc.ifc.ceiling_z_at(at, storey)
    if z is not None:
        return float(z) - LIGHT_TRIM
    here, best = Point(*at), None
    for o in doc.objects.values():
        if getattr(o, "is_bim", False) and o.ifc_class == "IfcSlab" and _bounds(o) is not None:
            lo, hi = _bounds(o)
            if level + 1.8 < lo[2] < level + 6.0 and lo[0] <= at[0] <= hi[0] and lo[1] <= at[1] <= hi[1] \
                    and hi[2] - lo[2] < 0.8 and (best is None or lo[2] < best):
                hull = _hull(o)
                if hull is not None and hull.contains(here):
                    best = float(lo[2])
    return best - LIGHT_DEEP - LIGHT_TRIM if best is not None else level + CEILING_HEIGHT - LIGHT_TRIM


def _loads(doc, out, rooms, wired):
    """The equipment that is fed, in its room — but for that in a circuit that stays."""
    for q in mep.needs(doc).equipment:
        if not q.electric or q.id in wired:
            continue
        room = rooms.get(q.room)
        lo, hi = _bounds(doc.get(q.id))
        at = (float(lo[0] + hi[0]) / 2, float(lo[1] + hi[1]) / 2)
        if room is None and q.group == "supply":        # (0.730: a pump outside or on the roof: fed from the nearest room)
            room = _nearest(out, rooms, doc.get(q.id).storey, at)
        if room is None:
            out.no_room.append(q.id)
            continue
        kind = "hvac" if q.group == "equipment" else q.kind
        room.loads.append(el.Load(q.id, kind, at, q.power, q.group in ("heater", "equipment", "supply") or q.kind in HEATERS))


def _nearest(out, rooms, storey, at):
    """The room of a storey nearest to a place — of the highest one under it, when that storey has none."""
    names = [g for g, _n, _z in out.storeys]
    top = names.index(storey) if storey in names else 0
    here = Point(*at)
    for k in range(top, -1, -1):
        mine = [(round(r.polygon.distance(here), 3), r.id, r) for r in rooms.values() if r.storey == k and not el.left_alone(r)]
        if mine:
            return min(mine, key=lambda m: m[:2])[2]
    return None


def _dropped(doc, found):
    """[(kind, storey, x, y)] of the points the program made and the architect deleted — but when he deleted them all:
    he starts again."""
    kept = _kept(doc)
    made = kept.get("made") or {}
    gone = [v for g, v in made.items() if doc.ifc.by_guid(g) is None]
    if made and len(gone) == len(made):
        return []
    return [tuple(v) for v in (kept.get("dropped") or [])] + [tuple(v) for v in gone]


# ---------------------------------------------------------------- the plan

def _types():
    """{circuit type: (points, W) it takes} — the program's usual breakers', as its own check has them."""
    out = {kind: (most, breaker * VOLTAGE) for kind, (breaker, _section, most, _enum) in TYPES.items()}
    return dict(out, appliance=(1, 1e9))


def plan(doc, what="all", density="usual", panel=0.0, downlight=0.0, circuits=True, conduits=False):
    """What generating the points would do now."""
    there = read(doc, what)
    options = {"density": density, "panel": float(panel or 0.0), "downlight": float(downlight or 0.0),
               "circuits": bool(circuits or conduits), "conduits": bool(conduits)}
    index = {g: k for k, (g, _n, _z) in enumerate(there.storeys)}
    dropped = [(k, index[s], (x, y)) for k, s, x, y in there.dropped if s in index]
    layout = el.layout(there.rooms, what, density, {"panel": options["panel"], "downlight": options["downlight"]},
                       _types(), POWERS, there.boards, dropped, options["circuits"])
    out = Plan(layout, there, what, options)
    out.heights = [light_z(doc, p.at, there.storeys[p.storey][0], there.storeys[p.storey][2]) if p.kind == "light" else 0.0
                   for p in layout.points]
    _still(doc, out)
    out.sign = _sign(out)
    kept = (_kept(doc).get("runs") or {}).get(what) or {}
    out.idle = kept.get("sign") == out.sign and kept.get("n") == len(there.points) + len(there.circuits) + len(there.conduits)
    out.nothing = not (layout.points or layout.circuits or there.points or there.circuits or there.conduits) and all(
        set((doc.ifc._params(doc.ifc.by_guid(x)).get(COMMANDS) or "").split(",")) == set(lit)
        for commands, lit in layout.groups for x in commands)
    return out


def _still(doc, found):
    """(0.728) What of the plan is there already, free to be made again but just as it would be: the same point — kind,
    lamp, place, height, way — is that point; a circuit with the same points on the same board is that circuit."""
    from .electrical_proposal import angle_of
    ifc, layout, there, near = doc.ifc, found.layout, found.read, {}
    for g in there.points:
        o, e = doc.get(g), ifc.by_guid(g)
        near.setdefault((kind_of(ifc, e), o.storey), []).append((_where(doc, o, e), ifc._params(e).get("Luminaria"), g))
    taken = set()
    for i, (p, z) in enumerate(zip(layout.points, found.heights)):
        storey, _name, level = there.storeys[p.storey]
        turn = math.radians(angle_of(np.asarray(p.inward, float))) if p.kind != "light" else 0.0
        for (x, y, high, way), lamp, g in near.get((p.kind, storey), ()):
            if g not in taken and math.dist((x, y), p.at) <= SAME and abs(high - (z if p.kind == "light" else level + p.height)) \
                    <= SAME and (lamp == p.lamp if p.kind == "light" else way is not None and -math.sin(turn) * way[0]
                                 + math.cos(turn) * way[1] > 0.9999):
                found.points[i] = g
                taken.add(g)
                break
    ids = [found.points.get(i) for i in range(len(layout.points))]
    of = {}
    for g in there.circuits:
        stamp = stamp_of(ifc, g)
        of[stamp["kind"], tuple(stamp["points"]), stamp["board"]] = g
    for j, c in enumerate(layout.circuits):
        points, board = [ids[x] if isinstance(x, int) else x for x in c.points], el.board_of(layout, c)
        board = ids[board] if isinstance(board, int) else board or ""
        g = of.get((c.kind, tuple(sorted(points)), board)) if None not in points and board is not None else None
        if g is None:
            continue
        wires = [x for x in ifc.circuit_points(g) if x in set(there.conduits)]
        stamp = stamp_of(ifc, g)
        if len(wires) == (stamp.get("nc") or 0) and bool(wires) == bool(found.options["conduits"] and board) \
                and (not wires or stamp.get("up") == _climbs(ifc, points, board)):
            found.circuits[j] = g


def _sign(found):
    """The plan in one word: the same plan, the same word."""
    def at(p):
        return [round(float(v), 3) + 0.0 for v in p]
    body = [[p.kind, p.room, at(p.at), at(p.inward or ()), p.height, p.lamp, round(z, 3)]
            for p, z in zip(found.layout.points, found.heights)]
    body.append(sorted([x.id, x.power] for r in found.read.rooms for x in r.loads))
    body += [[c.kind, c.unit, c.storey, list(map(str, c.points)), str(el.board_of(found.layout, c))] for c in found.layout.circuits]
    body += [[list(map(str, a)), list(map(str, b))] for a, b in found.layout.groups] + [sorted(found.options.items())]
    return hashlib.sha1(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------- making

def apply(doc, found, label):
    """A plan made in the project in one undo step (none when it is there already): what the program had made and was
    free to make again goes, the new comes, what is the same stays (0.728). Returns Made."""
    from .document import IfcCommand
    out = Made()
    if found.idle:
        return out
    there, layout, language = found.read, found.layout, lang()
    out.kept = list(found.points.values())
    stay = set(out.kept) | set(found.circuits.values())
    conduits = [g for c in there.circuits if c not in stay for g in doc.ifc.circuit_points(c) if g in set(there.conduits)]
    gone = conduits + [g for g in there.points if g not in stay]
    touched = out.kept + [x for c in layout.circuits for x in c.points if not isinstance(x, int)]
    touched += [x for commands, _lit in layout.groups for x in commands if not isinstance(x, int)]
    cmd = IfcCommand(label, None, touched=list(dict.fromkeys(touched)), plan=False)

    def action(ifc):
        names, top = {}, _highest(n for _g, n in ifc.circuits())       # (a circuit made again keeps its number)
        for guid in there.circuits:
            if guid not in stay:
                names.setdefault(stamp_of(ifc, guid)["kind"], []).append(ifc.by_guid(guid).Name)
                ifc.remove_circuit(guid)
        ifc.remove(list(gone))
        real = _make_points(ifc, found)

        def guid_of(x):
            return real[x] if isinstance(x, int) else x
        for commands, lit in layout.groups:
            lights = ",".join(guid_of(x) for x in lit)
            for x in commands:
                ifc._set_params(ifc.by_guid(guid_of(x)), {COMMANDS: lights})
        out.points = [g for g in real if g not in stay]
        for j, c in enumerate(layout.circuits):
            if j in found.circuits:
                out.circuits.append(found.circuits[j])
                if _again(ifc, found.circuits[j], el.axis_of(there.rooms)):
                    out.resized.append(found.circuits[j])
                continue
            if names.get(c.kind):
                name = names[c.kind].pop(0)
            else:
                top += 1
                name = "C{}".format(top)
            out.circuits.append(_make_circuit(ifc, found, c, guid_of, language, out, name))
            out.fresh.append(out.circuits[-1])
        _remember(doc, ifc, found, real, sum(1 for g in there.conduits if g not in gone) + len(out.conduits))
    cmd.action = action
    doc.execute(cmd)
    out.removed = gone
    doc.schedules_changed()
    return out


def _highest(names):
    """The highest number these names end with."""
    return max((int(n[len(n.rstrip("0123456789")):] or 0) for n in (n or "" for n in names)), default=0)


def _last(ifc, classes):
    """The number the last thing of these classes has in its name, no less than how many there are."""
    names = [e.Name for c in classes for e in ifc.file.by_type(c)]
    return max(_highest(names), len(names))


def _make_points(ifc, found):
    """The layout's points made, but for those there are already. Returns their GlobalIds, all of them in order."""
    from .electrical_proposal import angle_of
    layout, out = found.layout, []
    lights = _last(ifc, ("IfcLightFixture",))
    others = _last(ifc, [c for c in POINT_CLASSES if c != "IfcLightFixture"])
    boards = ifc.count("IfcElectricDistributionBoard")
    for i, (p, z) in enumerate(zip(layout.points, found.heights)):
        storey, _name, level = found.read.storeys[p.storey]
        if i in found.points:
            e = ifc.by_guid(found.points[i])
            if p.kind == "light" and found.options.get(p.lamp):
                ifc._set_params(e, {LUMENS: found.options[p.lamp]})
            out.append(e.GlobalId)
            continue
        if p.kind == "light":
            lights += 1
            e = ifc.add_light(p.at, z, p.lamp, "{} {}".format(t("elem.light"), lights), storey=storey)
            at, extra = (p.at[0], p.at[1], z), {}
            if found.options.get(p.lamp):
                extra[LUMENS] = found.options[p.lamp]
        else:
            others += 1
            name = "{} {}".format(t("elem.point." + p.kind), others)
            if p.kind == "board":
                boards += 1
                whose = found.read.units.get(p.unit) if len(found.read.units) > 1 else ""
                name = t("elem.point.board") + (" ({})".format(whose) if whose else " {}".format(boards))
            e = ifc.add_point(np.array((p.at[0], p.at[1], level)), angle_of(np.asarray(p.inward, float)), p.kind, name,
                              storey=storey, height=p.height)
            at, extra = (p.at[0], p.at[1], level + p.height), {}
        ifc._set_params(e, dict(extra, **{STAMP: json.dumps(_point_stamp(p.kind, at, level), sort_keys=True)}))
        out.append(e.GlobalId)
    return out


def _make_circuit(ifc, found, c, guid_of, language, out, name=None):
    from ..ifc.conduits import CONDUIT_Z
    points, board = [guid_of(x) for x in c.points], el.board_of(found.layout, c)
    guid, made = ifc.add_circuit(c.kind, points, guid_of(board) if board is not None else None, name), []
    if found.options["conduits"] and board is not None:
        level = found.read.storeys[c.storey][2]
        made = ifc.route_circuit(guid, catalog.BY_KEY[CONDUIT], level + CONDUIT_Z, language)
        for g in made:
            stamp = {"ax": _axis(ifc, g), "z": round(level, 4)} if ifc.by_guid(g).is_a("IfcCableCarrierSegment") else {"c": 1}
            ifc._set_params(ifc.by_guid(g), {STAMP: json.dumps(stamp, sort_keys=True)})
        out.conduits += made
    axis = el.axis_of(found.read.rooms)
    _size(ifc, guid, axis)
    circuit = ifc.by_guid(guid)
    ifc._set_params(circuit, {STAMP: json.dumps({"kind": c.kind, "name": circuit.Name or "", "points": sorted(points),
                                                 "board": ifc._circuit_params(circuit).get("Quadro") or "", "nc": len(made),
                                                 "for": _load_of(ifc, guid, axis), "up": _climbs(
                                                     ifc, points, ifc._circuit_params(circuit).get("Quadro"))}, sort_keys=True)})
    return guid


def _climbs(ifc, points, board):
    """How far over its board's storey each storey with points of a circuit is: what its conduits go up."""
    levels, home = _levels(ifc), ifc.storey_of(board) if board else None
    return sorted({round(levels.get(ifc.storey_of(g), 0.0) - levels.get(home, 0.0), 3) + 0.0 for g in points})


def _load_of(ifc, guid, axis):
    """What a circuit's breaker and section were worked out for: its current (A) and its conduits' length (m)."""
    r = ifc.circuit_report(guid)
    return [round(r["current"], 2), round(r["conduit"] if r["conduit"] > 1e-6 else _expected(ifc, guid, axis), 1)]


def _again(ifc, guid, axis):
    """(0.728) A circuit that stays worked out again when its load or its length is another; otherwise its breaker and
    section stay, the architect's too. Whether they changed."""
    stamp, now = stamp_of(ifc, guid), _load_of(ifc, guid, axis)
    if stamp.get("for") == now:
        return False
    before = ifc.circuit_report(guid)
    _size(ifc, guid, axis)
    after = ifc.circuit_report(guid)
    ifc._set_params(ifc.by_guid(guid), {STAMP: json.dumps(dict(stamp, **{"for": now}), sort_keys=True)})
    return (before["breaker"], before["section"]) != (after["breaker"], after["section"])


def _expected(ifc, guid, axis):
    """The length (m) a circuit's conduits are expected to have (none drawn); 0: on no board."""
    from ..ifc.circuits import LOADS
    from ..ifc.conduits import CONDUIT_Z
    board = ifc._circuit_params(ifc.by_guid(guid)).get("Quadro") or None
    if board is None or ifc.by_guid(board) is None:
        return 0.0
    levels = {g: float(z) for g, _n, z in ifc.storeys()}
    points = [(tuple(map(float, ifc._wire_point(g)[1])), levels.get(ifc.storey_of(g), 0.0) + CONDUIT_Z)
              for g in ifc.circuit_points(guid) if ifc.by_guid(g).is_a() in LOADS]
    return el.expected_length(tuple(map(float, ifc._wire_point(board)[1])), points, axis)


def _size(ifc, guid, axis):
    """A circuit's breaker and section for its current and its conduits' length — the expected one when none are drawn."""
    from ..ifc.circuits import sized
    r = ifc.circuit_report(guid)
    breaker, section = sized(r["kind"], r["current"], r["conduit"] if r["conduit"] > 1e-6 else _expected(ifc, guid, axis))
    if abs(breaker - r["breaker"]) > 1e-9 or abs(section - r["section"]) > 1e-9:
        ifc.edit_circuit(guid, breaker=breaker, section=section)


def circuit_facts(ifc, guid, axis):
    """ifc.circuit_report, and with no conduit drawn: the expected length, and the voltage drop over it (`expected`)."""
    from ..ifc.circuits import voltage_drop
    r = dict(ifc.circuit_report(guid), guid=guid, wired=bool(ifc.circuit_conduits(guid)), expected=0.0)
    if r["drop"] is None:
        r["expected"] = _expected(ifc, guid, axis)
        if r["expected"] > 1e-6:
            r["drop"] = voltage_drop(r["current"], r["expected"], r["section"])
            if r["drop"] > r["drop_limit"] + 1e-9:
                r["why"], r["ok"] = r["why"] + ["drop"], False
    return r


def _remember(doc, ifc, found, points, conduits):
    """On the building: what was made and how it was asked (for the next time, 0.728), each point's place, those the
    architect took away."""
    building = mep._building(ifc)
    if building is None:
        return
    kept = _json(ifc._params(building).get(STAMP)) or {}
    runs = {} if found.what == "all" else {k: v for k, v in (kept.get("runs") or {}).items() if k != "all"}
    runs[found.what] = {"sign": found.sign, "n": len(points) + len(found.layout.circuits) + conduits, "o": found.options}
    made = {g: v for g, v in (kept.get("made") or {}).items() if ifc.by_guid(g) is not None}
    for g, p in zip(points, found.layout.points):
        made[g] = [p.kind, found.read.storeys[p.storey][0], round(p.at[0], 3), round(p.at[1], 3)]
    ifc._set_params(building, {STAMP: json.dumps({"runs": runs, "made": made, "dropped": [list(v) for v in found.read.dropped]},
                                                 sort_keys=True)})


# ---------------------------------------------------------------- as it is

@dataclass
class Report:
    read: Read
    boards: list = field(default_factory=list)          # [{"guid", "name", "unit", "room", "circuits": [circuit_report…]}]
    faults: list = field(default_factory=list)          # [(code, room, point, what is over it)]
    unfed: list = field(default_factory=list)           # equipment in no circuit
    loose: list = field(default_factory=list)           # points in no circuit
    dark: list = field(default_factory=list)            # rooms with no light
    no_switch: list = field(default_factory=list)       # …with lights and no switch
    lux: list = field(default_factory=list)             # [(room, mean lux by the lumen method, the program's aim)]
    unknown_lux: int = 0                                # rooms with a light whose lumens nobody said


def report(doc):
    """The electrical installation as it is now: read from the model each time, nothing changed."""
    ifc, found = doc.ifc, read(doc, None)
    out = Report(found)
    home = {p.id: room for room in found.rooms for p in room.there}
    by_board, axis = {}, el.axis_of(found.rooms)
    for guid, _name in ifc.circuits():
        r = circuit_facts(ifc, guid, axis)
        by_board.setdefault(r["board"] if doc.get(r["board"]) is not None else "", []).append(r)
    boards = sorted((o.id for o, _e, kind in _elements(doc) if kind == "board"),
                    key=lambda g: (home[g].storey if g in home else 0, doc.get(g).name, g))
    for guid in boards + [""]:
        circuits = by_board.get(guid, [])
        if guid or circuits:
            room = home.get(guid)
            out.boards.append({"guid": guid, "name": doc.get(guid).name if guid else "", "circuits": circuits,
                               "unit": found.units.get(room.unit, "") if room is not None else "", "room": room})
    for room in found.rooms:
        out.faults += [(code, room, point, over) for code, point, over in el.faults(room)]
        out.unfed += [x.id for x in room.loads]
        out.loose += [p.id for p in room.there if not p.circuit and p.kind != "board" and p.kind not in DATA]
        lights = [p.id for p in room.there if p.kind == "light"]
        if el.left_alone(room):
            continue
        if not lights:
            out.dark.append(room)
            continue
        if not any(p.kind.startswith("switch") for p in room.there):
            out.no_switch.append(room)
        lumens = [float(ifc._params(ifc.by_guid(g)).get(LUMENS) or 0.0) for g in lights]
        if all(v > 0 for v in lumens):
            out.lux.append((room, el.lux(sum(lumens), room.polygon.area), el.LUX.get(room.use, el.LUX_ELSE)))
        else:
            out.unknown_lux += 1
    return out


def clear(doc, label, everything=False):
    """The points, circuits and conduits the program made taken away — those locked or changed by hand stay (everything:
    those too), and nothing of the architect's ever goes. One undo step; nothing to take: none. (elements removed,
    circuits removed, how many of its stay)."""
    from .document import IfcCommand
    ifc = doc.ifc
    if everything:
        circuits = [g for g, _n in ifc.circuits() if stamp_of(ifc, g) is not None]
        points = [o.id for o, _e, _k in _elements(doc) if stamp_of(ifc, o.id) is not None]
        inside = {g for c in circuits for g in ifc.circuit_points(c)}
        conduits = [g for g in inside if stamp_of(ifc, g) is not None and ifc.by_guid(g).is_a() in
                    ("IfcCableCarrierSegment", "IfcCableCarrierFitting")]
        stay = 0
    else:
        found = read(doc, "all")
        circuits, points, conduits, stay = found.circuits, found.points, found.conduits, found.locked + found.by_hand
    if not circuits and not points:
        return [], [], stay
    remove = sorted(set(conduits)) + list(points)

    def action(model):
        for guid in circuits:
            model.remove_circuit(guid)
        model.remove(list(remove))
        for e in model.file.by_type("IfcSwitchingDevice"):          # (a switch that stays forgets the lights that went)
            lit = [g for g in (model._params(e).get(COMMANDS) or "").split(",") if g]
            left = [g for g in lit if model.by_guid(g) is not None]
            if len(left) != len(lit):
                model._set_params(e, {COMMANDS: ",".join(left)})
        building = mep._building(model)
        if building is not None:
            model._set_params(building, {STAMP: ""})
    doc.execute(IfcCommand(label, action, plan=False))
    doc.schedules_changed()
    return remove, list(circuits), stay


def set_locked(doc, guids, on, whole, label):
    """The selected points the program made locked as they are, or unlocked — whole: the circuits they are in too. One
    undo step. (how many changed, how many of its were among them, how many were not its)."""
    from .document import IfcCommand
    ifc, targets, other = doc.ifc, [], 0
    for guid in dict.fromkeys(guids):
        e = ifc.by_guid(guid)
        if e is None or stamp_of(ifc, guid) is None:
            other += 1
            continue
        if e.is_a() in POINT_CLASSES:
            targets.append(guid)
        circuit = ifc.circuit_of(guid) if whole or e.is_a() not in POINT_CLASSES else None
        if circuit is not None and stamp_of(ifc, circuit) is not None:
            targets.append(circuit)
    targets = list(dict.fromkeys(targets))
    change = [g for g in targets if is_locked(ifc, g) != bool(on)]
    if change:
        def action(model):
            for g in change:
                model._set_params(model.by_guid(g), {LOCK: "1" if on else ""})
        doc.execute(IfcCommand(label, action, touched=[g for g in change if doc.get(g) is not None], plan=False))
    return len(change), len(targets), other
