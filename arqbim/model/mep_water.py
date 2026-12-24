"""(0.723) AutoMEP's water and drainage on a project (docs/ARQSYNTH_AUTOMEP.md, step 2): the building read as the layout
sees it (core/mep/plumbing.py) — its rooms with the fixtures not joined yet, its walls, columns, beams, stairs —, the
layout made into pipes of the project with the services that were already there (`add_segment`, `join_segments`,
`add_tee`, `connect_fixture`: IFC, joined port to port, in the drawings, read by the sizing), and made again without
doubling.

What the program made carries a mark (ArqSynth_Parametros.AutoMEPRede). A network the architect locked, changed or
drew on stays whole, and the fixtures that already have a pipe of their system in their room are joined to it. Nothing
is sized here: the pipes come with the program's usual diameters until «Dimensionar».

(0.728) A network is made of units — each run, each stack, the drains' branches of a storey on a stack —, each with a key
made from where it goes and what it serves. Made again, only the units whose key changed are (model/mep_patch.py)."""

import hashlib
import json
import math
from dataclasses import dataclass, field, replace

import ifcopenshell.util.element as ue
import numpy as np
import shapely
from shapely.geometry import LineString, MultiPoint, Point, Polygon, box
from shapely.ops import unary_union

from ..core.appliances import HEATERS, SUPPLY
from ..core.mep import entries
from ..core.mep import plumbing as pl
from ..core.mep import routes as rt
from ..core.mep import sewer as sw
from ..core.mep import zones as zn
from ..i18n import lang, t
from ..ifc import branches, catalog
from ..ifc.sanitary import fixture_frame
from ..ifc.services import elbow_round
from . import autostructure as au
from . import mep
from .drain_calc import LINK
from .water_calc import _fixture_kind

STAMP = "AutoMEPRede"               # a pipe's / fitting's: that the program made it, and a pipe's axis (JSON), (0.728)
#                                     the key of the unit it is in ("u"), whether it is a fixture's branch ("b"); the
#                                     building's: the layout last made (its signature, how many pipes, its units)
LOCK = "AutoMEPTrancado"            # a pipe / fitting of a network the architect locked
FOLLOWED = "AutoMEPSeguiu"          # (0.752) a fixture's whose pipes went after it (model/fixture_follow.py), JSON: where it was when they were
#                                     laid ("from": x, y, z, degrees), where it is ("at"), which of the layouts made that is of ("of")
STATE = "conceptual"                # (the request's §52: nothing here is sized or verified)
SYSTEMS = ("cold", "hot") + pl.DRAINS
WHAT = {"all": ("cold", "hot", "drains"), "water": ("cold", "hot"), "drains": ("drains",)}
CLASSES = ("IfcPipeSegment", "IfcPipeFitting")
MOVED = 0.01                        # m: a pipe whose axis is this far from where it was made was moved by hand
VENT = 0.50                         # m: a stack goes this much over the top level (its ventilation), with no roof in the model
STREET = 0.50                       # m: (0.731) a storey no lower than this is at the street's level, or over it
YARD_UNDER = 1.50                   # m: a slab outside, this much under it at the most, is the yard's ground
SILL = 0.60                         # m: an opening that starts lower than this over the floor stops a drain
OPENING = 0.12                      # m: a stack is kept this far from a door or window
ON_FLOOR = 0.10                     # m: a stack is in two at a floor with this much of it on each side
IN_ROOM = 0.10                      # m: a level pipe of the architect's this near a room is that room's
UNDER_ITS = 1.0                     # m: a pipe wholly this much under a storey's floor is on the one it is in (0.732)
THROUGH = 0.9                       # an upright pipe this much of a storey's height is a stack or a riser
ENTRIES, APART = 6, 0.30            # (0.749) so many places the water may come in at are looked at, this far from one another at the least (m)
SAME_ENTRY = 0.30                   # m: (0.752) the water goes on coming in where it does, or this near, while it can
LOWER = 0.80                        # m: a drain may go down this much more to find room on its stack (0.728; 0.40 until 0.749: under the floor, as a shower's)
SAME_HEIGHT = 0.03                  # m: …and this near the height of the program's own, a network goes on from it
STACK, PIPE = "tubo_100", "tubo_25"
FOOTING = 5.0                       # what a stack that comes down on a pad footing costs (a water pipe's: pl.PRICES)
# (0.731) a buried pipe, what a metre costs more: under the building, under a room people live in, along its walls — and a bend
# or a tee under it: each asks for a chamber, and a chamber inside a house is only where there is no other way
UNDER, UNDER_LIVING, ALONG, CORNER = 1.0, 1.0, 1.0, 4.0
BESIDE_WALL, YARD_WAY = 0.80, 1.00  # m from the wall: nearer than the first a pipe costs ALONG more, and there is no room for a
#                                     chamber; the second is a good line
FARTHER, OTHERS = 0.60, 4           # m: the last chamber this much farther, or along the wall, when the first place is not good
FROM_TANK = 1.00                    # m: a drain from a tank under the ground: what it leaks must not get to the water
FROM_PIT = 0.30                     # m: …and from a lift's shaft, that goes down into the ground (TO CONFIRM)
# what stands on the ground, or on a floor, and stays: no chamber opens under it; and what of it goes into the ground
STANDS = ("IfcWall", "IfcWallStandardCase", "IfcCurtainWall", "IfcColumn", "IfcStair", "IfcStairFlight", "IfcRamp", "IfcRampFlight",
          "IfcTransportElement")
DUG = ("IfcFooting", "IfcPile", "IfcColumn", "IfcTransportElement")
CORE = 0.35                         # m from the walls: the middle of a room
WAYS = ("circulacao", "entrada")
WET = ("sanitario", "cozinha", "copa", "lavandaria", "tecnica", "arrumos", "garagem", "vestiario")


@dataclass
class Read:
    levels: list = field(default_factory=list)          # [pl.Level]
    rooms: list = field(default_factory=list)           # [pl.Room] with the fixtures to be joined by the layout
    joins: list = field(default_factory=list)           # [(fixture, {pipes of the architect's in its room})]
    remove: list = field(default_factory=list)          # what the program made and may make again
    pipes: list = field(default_factory=list)           # …the pipes among it
    unended: list = field(default_factory=list)         # …its fittings with an end joined to nothing
    free: set = field(default_factory=set)              # {(fixture, system)} the connections that were joined to nothing
    locked: list = field(default_factory=list)          # [members] of each network of its that stays: locked…
    by_hand: list = field(default_factory=list)         # …changed or drawn on by hand
    ground: rt.Storey = field(default_factory=rt.Storey)
    footprint: object = None                            # the ground floor in plan
    doorways: list = field(default_factory=list)        # [polygon] its doors and windows
    closed: list = field(default_factory=list)          # [polygon] where no pipe may rise on it
    angle: float = 0.0
    outside: list = field(default_factory=list)         # fixtures in no room
    joined: int = 0                                     # connections made already, by what stays
    own: list = field(default_factory=list)             # [pl.Own] the water pipes that stay and a network can go on from
    apart: set = field(default_factory=set)             # systems with pipes that stay, none of them to go on from
    old: int = 0                                        # pipes of the one-storey proposal there was before
    chain: object = None                                # (0.730) the tanks and pumps on the way in (core/mep/supply.Chain)
    cover: sw.Cover = field(default_factory=sw.Cover)   # (0.731) what is over the building and round it
    lot: object = None                                  # …the lot (shapely), None: not drawn, or the building goes out of it
    prints: list = field(default_factory=list)          # …each storey in plan (shapely)
    taken: list = field(default_factory=list)           # …what stands on the lowest one and round it (shapely), to stay
    under: list = field(default_factory=list)           # …and what of it goes down into the ground
    tech: tuple = ()                                    # (0.746) (zones.Zone, …) of the building
    came_in: tuple = None                               # (0.752) (x, y) where the cold water that is to be laid again comes in from the street
    back: dict = field(default_factory=dict)            # (0.752) {fixture: 4x4} read where it was when its pipes were laid: they went after it


@dataclass
class Plan:
    layout: pl.Plan
    read: Read
    what: str
    entry: dict = None
    discharge: dict = None
    sign: str = ""
    idle: bool = False
    values: dict = field(default_factory=dict)          # the place's data asked with it
    read_own: set = field(default_factory=set)          # the pipes there are and stay
    keys: dict = field(default_factory=dict)            # (0.728) {unit: its key}, a unit ("run", index) | ("stack", index) |
    #                                                     ("drain", stack's index, storey)
    there: dict = None                                  # {key: [(pipe, whether a fixture's branch)]} of the units there are
    #                                                     and are whole; None: made before there were any
    stayed: bool = False                                # (0.752) the water comes in where it did, though another place would be nearer
    terrace: bool = True                                # (0.731) people may go on the flat roof, as far as is known


# ---------------------------------------------------------------- the marks

def stamp_of(ifc, element):
    raw = ifc._params(element).get(STAMP) if element is not None else None
    try:
        found = json.loads(raw) if raw else None
    except (TypeError, ValueError):
        return None
    return found if isinstance(found, dict) else None


def _axis(ifc, guid):
    """A pipe's line whatever its length: its direction and the foot of the origin on it (6 numbers)."""
    return axis_of(*ifc.segment_params(guid)[:2])


def axis_of(a, b):
    d = (b - a) / max(float(np.linalg.norm(b - a)), 1e-9)
    foot = a - d * float(np.dot(a, d))
    return [round(float(v), 4) + 0.0 for v in (*d, *foot)]


def _moved(ifc, guid, stamp, levels=None, now=None):
    """Whether a pipe is no longer where it was made: by hand — not (0.728) when its whole storey went up or down with
    it. levels: {storey: its level}; now: its axis, when it is not the one it has."""
    was = stamp.get("ax")
    if not isinstance(was, list) or len(was) != 6:
        return False
    try:
        now = _axis(ifc, guid) if now is None else now
    except Exception:                                   # noqa: BLE001 (its section changed for one we cannot read)
        return True
    rise = (levels or {}).get(ifc.storey_of(guid), 0.0) - stamp["z"] if levels and "z" in stamp else 0.0
    d, foot = np.array(was[:3]), np.array(was[3:])
    foot[2] += rise
    foot = foot - d * float(np.dot(foot, d))            # (the line's own foot again)
    turned = float(np.dot(now[:3], d)) < 0.0            # (0.748: from its other end — the program turns a fixture's own — it lies where it did)
    return math.dist(now[:3], -d if turned else d) > MOVED or math.dist(now[3:], foot) > MOVED


def followed(ifc, guid, stamp, levels=None, now=None):
    """(0.750) Whether a pipe of the program's is where it went behind another one, moved by hand (model/pipe_follow.mark): it is still
    the program's."""
    there = stamp.get("f")
    return isinstance(there, dict) and isinstance(there.get("ax"), list) and not _moved(ifc, guid, there, levels, now)


def _resized(ifc, guid, stamp):
    """(0.736) Whether a pipe whose diameter the program worked out as it made it (the gas's) was given another by hand."""
    type_ = ue.get_type(ifc.by_guid(guid)) if stamp.get("s") else None
    spec = catalog.BY_KEY.get(stamp.get("s"))
    return type_ is not None and spec is not None and type_.Name not in (spec.name_pt, spec.name_en)


def _kept_settings(doc):
    return _kept(doc.ifc)


def _kept(ifc):
    building = mep._building(ifc)
    raw = ifc._params(building).get(STAMP) if building is not None else None
    try:
        found = json.loads(raw) if raw else {}
    except (TypeError, ValueError):
        found = {}
    return found if isinstance(found, dict) else {}


def made(doc):
    """[(members, "locked" | "by_hand" | "free")] of each network with something the program made in it."""
    ifc, out, seen = doc.ifc, [], set()
    nodes, levels = mep.graph(doc), {g: float(z) for g, _n, z in doc.ifc.storeys()}
    for net in nodes.networks:
        stamps = {g: stamp_of(ifc, ifc.by_guid(g)) for g in net.members}
        if not any(stamps.values()):
            continue
        seen.update(net.members)
        pipes = [g for g in net.members if nodes.nodes[g].kind == "segment"]
        if any(ifc._params(ifc.by_guid(g)).get(LOCK) for g in net.members):
            state = "locked"
        elif any(stamps[g] is None or _moved(ifc, g, stamps[g], levels) or _resized(ifc, g, stamps[g]) for g in pipes):
            state = "by_hand"
        else:
            state = "free"
        out.append((list(net.members), state))
    return out


# ---------------------------------------------------------------- a fixture its pipes went after (0.752)

def place_of(m):
    """[x, y, z, degrees] of a fixture's 4x4."""
    return [round(float(v), 7) + 0.0 for v in m[:3, 3]] + [round(math.degrees(math.atan2(m[1, 0], m[0, 0])), 6) + 0.0]


def where(ifc, guid):
    return place_of(ifc._placement_si(ifc.by_guid(guid)))


def mark_followed(ifc, guid, was, through=False):
    """A fixture whose pipes went after it: its networks were laid with it at `was` ([x, y, z, degrees]), if no earlier mark says so.
    through: they go through something there: asked to be made again until they do not."""
    of = [what for what, v in _kept(ifc).items() if isinstance(v, dict) and v.get("sign")]
    if of:
        mark = _mark(ifc, guid)
        new = {"from": mark["from"] if mark else was, "at": where(ifc, guid), "of": of, **({"through": True} if through else {})}
        ifc._set_params(ifc.by_guid(guid), {FOLLOWED: json.dumps(new, sort_keys=True)})


def _mark(ifc, guid):
    raw = ifc._params(ifc.by_guid(guid)).get(FOLLOWED)
    try:
        found = json.loads(raw) if raw else None
    except (TypeError, ValueError):
        return None
    good = isinstance(found, dict) and all(isinstance(found.get(k), list) and len(found[k]) == 4 for k in ("from", "at"))
    return found if good else None


def _as_laid(ifc, guid, what):
    """4x4 from where a fixture is to where it was when the layout of `what` was made — its pipes went after it since —, or None."""
    mark = _mark(ifc, guid)
    if mark is None or mark.get("through") or what not in (mark.get("of") or ()):
        return None
    now = where(ifc, guid)
    if math.dist(now[:3], mark["at"][:3]) > 0.002 or abs((now[3] - mark["at"][3] + 180.0) % 360.0 - 180.0) > 0.1:
        return None                                     # (moved again, and they stayed)
    return fixture_frame(mark["from"][:3], mark["from"][3]) @ np.linalg.inv(fixture_frame(now[:3], now[3]))


def forget_followed(ifc, what):
    """The layout of `what` was made for where the fixtures are now."""
    for cls in ("IfcSanitaryTerminal", "IfcElectricAppliance", "IfcBurner", "IfcFlowTerminal", "IfcEnergyConversionDevice", "IfcFlowStorageDevice"):
        for e in ifc.file.by_type(cls):
            mark = _mark(ifc, e.GlobalId)
            if mark is not None:
                of = [w for w in mark.get("of") or () if w != what and "all" not in (w, what)]
                ifc._set_params(e, {FOLLOWED: json.dumps(dict(mark, of=of), sort_keys=True) if of else ""})


def recount(ifc, keys, more):
    """The units with these keys counted again, some of their pipes having been made again; more: how many more pipes there are now."""
    kept, pipes = _kept(ifc), []
    for e in ifc.file.by_type(CLASSES[0]):
        key = (stamp_of(ifc, e) or {}).get("u")
        if key in keys:
            pipes.append((key, sum(ifc.connected(p) is not None for p in ifc.ports(e.GlobalId))))
    now, changed = _count_units(pipes), False
    for of in kept.values():
        units = of.get("units") if isinstance(of, dict) else None
        if units and any(key in units for key in keys):
            units.update({key: n for key, n in now.items() if key in units})
            of["pipes"], changed = of.get("pipes", 0) + more, True
    if changed:
        ifc._set_params(mep._building(ifc), {STAMP: json.dumps(kept, sort_keys=True)})


# ---------------------------------------------------------------- reading the building

def _polygon(outline, holes=()):
    poly = Polygon(outline, holes)
    return poly if poly.is_valid else poly.buffer(0)


def _strip(wall, x0, x1, half):
    a, b = np.asarray(wall.a, float), np.asarray(wall.b, float)
    d = b - a
    d = d / max(float(np.linalg.norm(d)), 1e-9)
    return rt.rectangle(a + d * x0, a + d * x1, half)


def _beams(doc):
    """[(strip in plan, bottom, top)] of the beams the program can read."""
    out = []
    for o in doc.objects.values():
        if getattr(o, "is_bim", False) and o.ifc_class == "IfcBeam":
            try:
                a, b, top, width, height = doc.ifc.beam_params(o.id)
            except Exception:                           # noqa: BLE001 (another program's)
                continue
            if math.dist(a[:2], b[:2]) > 0.05:
                out.append((rt.rectangle(a[:2], b[:2], float(width) / 2), float(top) - float(height), float(top)))
    return out


def _fixture_at(doc, o, e, ports):
    """Where a fixture is in plan and the way it faces: ((x, y), (x, y))."""
    ifc, kind = doc.ifc, doc.ifc.kind_of(o.id)
    if kind in ("fixture", "appliance"):
        p = ifc.fixture_params(o.id) if kind == "fixture" else ifc.appliance_params(o.id)
        m = fixture_frame(p["back"], p["angle"])
        return tuple(map(float, p["back"][:2])), tuple(map(float, m[:2, 1])), p["kind"]
    spots = np.array([ifc._placement_si(p)[:3, 3] for p in ports])
    box_ = o.mesh.bounds()
    middle = (np.asarray(box_[0], float) + np.asarray(box_[1], float)) / 2.0
    at = spots.mean(axis=0)[:2]
    d = middle[:2] - at
    length = float(np.linalg.norm(d))
    return tuple(map(float, at)), tuple(map(float, d / length)) if length > 0.02 else (0.0, 1.0), ""


def _fixtures(doc, wanted, removed, free=None):
    """[(object, its IFC element, its node, its ports' systems still to be joined, how many are joined to what stays)].
    free: a set the connections joined to nothing now are added to."""
    ifc, read, out = doc.ifc, mep.graph(doc), []
    for guid, node in read.nodes.items():
        if node.kind != "equipment" or _fixture_kind(ifc, guid) in SUPPLY:       # (0.730: not where water is used)
            continue
        todo, done = set(), 0
        for port in node.ports:
            if port.system in wanted:
                if port.to is None or port.to[0] in removed:
                    todo.add(port.system)
                    if free is not None and port.to is None:
                        free.add((guid, port.system))
                else:
                    done += 1
        if any(port.system in SYSTEMS for port in node.ports):
            out.append((doc.get(guid), ifc.by_guid(guid), node, frozenset(todo), done))
    return out


def _own_pipes(doc, removed):
    """[(pipe, system, storey, its line in plan, bottom, top)] of the pipes that stay."""
    ifc, read, out = doc.ifc, mep.graph(doc), []
    for guid, node in read.nodes.items():
        if node.kind != "segment" or node.medium != "pipe" or node.system not in SYSTEMS or guid in removed:
            continue
        a, b = (p.at for p in node.ports[:2]) if len(node.ports) >= 2 else (None, None)
        if a is None:
            continue
        flat = math.dist(a[:2], b[:2]) > 0.02
        out.append((guid, node.system, ifc.storey_of(guid) if flat else None,
                    LineString([a[:2], b[:2]]) if flat else Point(a[:2]), min(a[2], b[2]), max(a[2], b[2])))
    return out


def _to_the_floor(ifc, wall, z):
    """[(x0, x1)] of a wall's openings a drain cannot go under the sill of (doors, tall windows), along its axis."""
    element, out = ifc.by_guid(wall.key), []
    frame = ifc._placement_si(element)
    for opening, x0, x1 in ifc._openings_along(element):
        if x1 - x0 > 0.05 and not ifc.is_structure_cut(opening):
            low, _high = ifc._local_aabb(opening, frame)
            if float(frame[2, 3]) + float(low[2]) < z + SILL:
                out.append((max(0.0, x0), min(math.dist(wall.a, wall.b), x1)))
    return out


def _level(doc, storey, rooms, beams, voids, angle, footprint):
    """What the layout finds on a storey (a pl.Level)."""
    ifc = doc.ifc
    level = pl.Level(storey.key, float(storey.level), float(storey.height))
    z = level.z + min(pl.COLD_Z, max(level.height, 2.0) - pl.UNDER_NEXT)
    radius = max(catalog.BY_KEY[PIPE].profile[:2]) / 2
    water, solids, zones = level.water, level.solids, level.zones
    water.angle = angle
    water.boxes = [np.asarray(b) for b in ifc._branch_obstacles(z - radius, z + 0.10 + radius, radius + branches.CLEAR)]
    for wall in storey.walls:
        whole = _strip(wall, 0.0, math.dist(wall.a, wall.b), wall.thickness / 2)
        bearing = mep._bearing(doc, wall.key)
        zones.append((whole.buffer(0.04), "bearing" if bearing else "partition"))
        solids.append((whole, rt.FORBIDDEN if bearing else 4.0))
        for x0, x1 in wall.openings:
            solids.append((_strip(wall, x0 - OPENING, x1 + OPENING, wall.thickness / 2 + 0.30), 4.0))
        level.doors += [_strip(wall, x0, x1, wall.thickness / 2 + 0.30) for x0, x1 in _to_the_floor(ifc, wall, level.z)]
    for strip, bottom, top in beams:
        if bottom < z + 0.10 + radius and top > z - radius:
            zones.append((strip, "beam"))
        if bottom < level.z + level.height and top > level.z:
            solids.append((strip.buffer(0.06), rt.FORBIDDEN))
    for corners in ifc._branch_obstacles(level.z, level.z + level.height, 0.06):
        solids.append((Polygon(corners), rt.FORBIDDEN))
    for void in voids:
        if void.base < level.z + level.height and void.top > level.z:
            for ring in void.rings:
                poly = _polygon(ring)
                solids.append((poly, rt.FORBIDDEN))
                if void.kind == "elevator":
                    water.boxes.append(np.asarray(ring, float))
                else:
                    zones.append((poly, "stair"))
    for room in rooms:
        poly = _polygon(room.outline)
        if room.use in pl.LIVING:
            zones.append((poly, "living"))
        core = poly.buffer(-CORE)
        if room.use not in WAYS + WET and not core.is_empty:
            zones.append((core, "core"))
        x0, y0, x1, y1 = _turned(poly, angle).bounds
        turned = [(x0 + 0.12, y0 + 0.12), (x1 - 0.12, y1 - 0.12)]
        if room.use in WAYS:
            turned.append(((x0 + x1) / 2, (y0 + y1) / 2))
        water.lines += [tuple(p) for p in rt._turn(turned, -angle)]
    if footprint is not None and not footprint.is_empty:
        x0, y0, x1, y1 = footprint.bounds
        zones.append((box(x0 - 10, y0 - 10, x1 + 10, y1 + 10).difference(footprint), "outside"))
    return level


def _room_name(doc, room):
    info = doc.ifc.space_info(room.key) or {}
    return " ".join(x for x in (info.get("number") or "", info.get("name") or room.name or "") if x) or "?"


def _turned(poly, angle):
    import shapely
    return shapely.transform(poly, lambda c: rt._turn(c, angle))


def read(doc, what="all", as_laid=False):
    """The building as the layout reads it. as_laid (0.752): the fixtures whose pipes went after them where they were when those were laid."""
    out, ifc = Read(), doc.ifc
    wanted = set(WHAT[what][:2]) if what != "drains" else set()
    if what != "water":
        wanted |= set(pl.DRAINS)
    removed = set()
    nodes = mep.graph(doc).nodes
    for members, state in made(doc):
        systems = {nodes[g].system for g in members}
        if not systems & wanted:
            continue
        if state == "free":
            out.remove += members
            out.pipes += [g for g in members if nodes[g].kind == "segment"]
            out.unended += [g for g in members if nodes[g].kind == "fitting" and any(p.to is None for p in nodes[g].ports)]
        else:
            (out.locked if state == "locked" else out.by_hand).append(members)
    removed = set(out.remove)
    from .water_proposal import PROPOSAL
    from .bim import WATER_CLASSES
    out.old = len(ifc.tagged(PROPOSAL, None, classes=WATER_CLASSES))
    building = au.read(doc)                             # (its storeys, with their walls, their openings, their rooms)
    storeys = building.storeys
    if not storeys:
        return out
    index = shell(doc, out, building)
    ground = storeys[0]
    # a buried pipe: round the pad footings, out of the building by the shortest way
    low = ground.level - pl.FOOT
    for corners in ifc._branch_obstacles(low - 1.0, ground.level, 0.06):       # (a stack beside a footing, not in it)
        out.levels[0].solids.append((Polygon(corners), FOOTING))
    out.ground = zn.priced(_ground(doc, ground, out.footprint, out.angle, low), out.tech, "drains", low - 1.0, low + 0.10)
    if "drains" in WHAT[what]:
        out.cover = _cover(doc, out.levels, out.footprint)
        out.taken, out.under = _standing(doc, ground.level, out.footprint)
    _place_fixtures(doc, out, wanted, removed, index, what if as_laid else None)
    if "cold" in wanted:
        out.came_in = _came_in(doc, out, nodes)
        from . import mep_supply
        out.chain = mep_supply.chain(doc, out, storeys, removed)
    return out


def _came_in(doc, out, nodes):
    """(0.752) (x, y) where the cold water that is to be laid again comes in from the street: the open end of its pipe, out of the building; None."""
    if out.footprint is None or out.footprint.is_empty:
        return None
    for g in sorted(out.pipes):
        if nodes[g].system == "cold" and any(p.to is None for p in nodes[g].ports):
            for port, end in zip(doc.ifc.ports(g), doc.ifc.segment_params(g)[:2]):
                if doc.ifc.connected(port) is None and not out.footprint.contains(Point(end[:2])):
                    return float(end[0]), float(end[1])
    return None


def shell(doc, out, building):
    """(0.736: the gas reads it too) The building itself put into a Read: its storeys as the layout finds them, its rooms, the ground
    floor's plan, doors, windows and lot. {a storey's GlobalId: its place}."""
    ifc, storeys = doc.ifc, building.storeys
    index = {s.key: k for k, s in enumerate(storeys)}
    from . import mep_zones
    out.angle = rt.axis_of([[tuple(w.a), tuple(w.b)] for s in storeys for w in s.walls])
    out.tech = mep_zones.zones(doc, building)           # (0.746)
    beams, prints = _beams(doc), []
    for s in storeys:
        prints.append(unary_union([_strip(w, 0.0, math.dist(w.a, w.b), w.thickness / 2).buffer(0.01) for w in s.walls]
                                  + [_polygon(r.outline).buffer(0.01) for r in s.rooms]))
        out.levels.append(replace(_level(doc, s, s.rooms, beams, building.voids, out.angle, prints[-1]), tech=out.tech))
        out.rooms += [pl.Room(r.key, _room_name(doc, r), index[s.key], [tuple(p) for p in r.outline], r.use) for r in s.rooms]
    ground = storeys[0]
    out.footprint, out.prints = prints[0], prints
    out.doorways = [_strip(w, x0, x1, w.thickness / 2) for w in ground.walls for x0, x1 in w.openings]
    out.closed = [_polygon(ring) for v in building.voids for ring in v.rings] + \
                 [Polygon(c) for c in ifc._branch_obstacles(ground.level, ground.level + pl.COLD_Z, 0.05)]
    out.lot = _lot(doc, prints[0])
    return index


def _ground(doc, storey, footprint, angle, low):
    """What a buried pipe finds, `low` its height: out of the building by a short way, straight, then round it."""
    round_it = elbow_round(max(catalog.BY_KEY[STACK].profile[:2]), 0.05)        # (0.737: an elbow cuts the corner it turns)
    boxes = [np.asarray(c) for c in doc.ifc._branch_obstacles(low - 1.0, low + 0.06, round_it)]
    for o in doc.objects.values():                      # (0.731: a tank under the ground, a lift's pit)
        if getattr(o, "is_bim", False) and o.ifc_class in ("IfcTank", "IfcTransportElement") and o.mesh.bounds() is not None:
            lo, hi = o.mesh.bounds()
            pit = o.ifc_class == "IfcTransportElement"
            if (lo[2] < low + 0.06 or pit and lo[2] < storey.level + 0.5) and hi[2] > low - 1.0:
                boxes.append(dug_box(o))
    if footprint is None or footprint.is_empty:
        return rt.Storey(boxes, [], angle, [])
    footprint = footprint.simplify(1e-4)                # (points in a line give the corners of what is round it nothing to turn on)
    beside = footprint.buffer(BESIDE_WALL, join_style=2)
    zones = [(footprint, UNDER), (beside.difference(footprint), ALONG)]
    zones += [(_polygon(r.outline), UNDER_LIVING) for r in storey.rooms if r.use in pl.LIVING]
    round_ = footprint.buffer(YARD_WAY, join_style=2)
    lines = [tuple(p[:2]) for g in getattr(round_, "geoms", [round_]) for p in g.exterior.coords[:-1]]
    return rt.Storey(boxes, zones, angle, lines, [(beside, CORNER)])


def dug_box(o):
    """The corners in plan of what a buried pipe goes round of a tank under the ground, a lift's pit."""
    hull = hull_of(o).buffer(FROM_PIT if o.ifc_class == "IfcTransportElement" else FROM_TANK, join_style=2)
    return np.asarray(hull.minimum_rotated_rectangle.exterior.coords[:-1], float)


def hull_of(o):
    return MultiPoint(np.asarray(o.mesh.verts, float)[:, :2]).convex_hull


def _standing(doc, z, footprint):
    """(0.731) ([polygon] of what stands on a floor and round the building to stay: no chamber opens under it — a chair is moved,
    these are not —, [polygon] of what of it goes into the ground). The walls of the building itself are in its plan."""
    taken, under = [], []
    for o in sorted(doc.objects.values(), key=lambda o: str(o.id)):
        if not getattr(o, "is_bim", False) or getattr(o, "mesh", None) is None or o.mesh.bounds() is None or not len(o.mesh.tris):
            continue
        lo, hi = o.mesh.bounds()
        stands = o.ifc_class in STANDS and lo[2] < z + 1.0 and hi[2] > z + 0.05
        if stands and "Wall" in o.ifc_class and footprint is not None and footprint.covers(box(lo[0], lo[1], hi[0], hi[1])):
            stands = False
        if o.ifc_class in DUG and lo[2] < z + 0.5 and hi[2] > z - 1.5:
            under.append(_shadow(o.mesh))
        if stands:
            taken.append(_shadow(o.mesh))
        elif lo[2] < z + 1.0 and hi[2] > z + 0.05 and o.ifc_class != "IfcDistributionChamberElement" \
                and doc.ifc.kind_of(o.id) in ("fixture", "appliance", "cabinet"):
            taken.append(hull_of(o))
    return taken, under


def _shadow(mesh):
    """What a mesh covers in plan (shapely)."""
    triangles = shapely.polygons(np.asarray(mesh.verts, float)[np.asarray(mesh.tris, int)][:, :, :2])
    return unary_union(triangles[shapely.area(triangles) > 1e-6])


def _lot(doc, footprint):
    """The lot (shapely), when one is drawn and the building is in it."""
    try:
        info = doc.ifc.lot()
        lot = _polygon(info["outline"]) if info else None
    except Exception:                                   # noqa: BLE001 (no lot that can be read)
        return None
    if lot is None or lot.is_empty or lot.geom_type != "Polygon" or footprint is None or footprint.is_empty:
        return None
    return lot if footprint.difference(lot).area < 0.05 * footprint.area else None


def _cover(doc, levels, footprint):
    """(0.731) The sw.Cover of a building: its slabs and roofs, the ground outside, the doors' and windows' lintels."""
    roofs, ground, heads = [], [], []
    street = next((v.z for v in levels if v.z >= -STREET), levels[0].z)
    around = footprint.buffer(0.02) if footprint is not None and not footprint.is_empty else None
    for o in sorted(doc.objects.values(), key=lambda o: str(o.id)):
        if not getattr(o, "is_bim", False) or getattr(o, "mesh", None) is None:
            continue
        box_ = o.mesh.bounds()
        if box_ is None or not len(o.mesh.tris):
            continue
        lo, hi = box_
        if o.ifc_class in ("IfcSlab", "IfcRoof"):
            triangles = np.asarray(o.mesh.verts, float)[np.asarray(o.mesh.tris, int)]
            roofs.append(triangles)
            if street - YARD_UNDER < hi[2] < street + 0.10 and around is not None \
                    and not around.contains(box(lo[0], lo[1], hi[0], hi[1])):
                ground.append(triangles)
        elif o.ifc_class == "IfcGeographicElement":
            ground.append(np.asarray(o.mesh.verts, float)[np.asarray(o.mesh.tris, int)])
        elif o.ifc_class in ("IfcDoor", "IfcWindow"):
            heads.append((float(lo[0] + hi[0]) / 2, float(lo[1] + hi[1]) / 2, float(math.dist(lo[:2], hi[:2])) / 2, float(hi[2])))
    none = np.zeros((0, 3, 3))
    return sw.Cover(np.concatenate(roofs) if roofs else none, np.concatenate(ground) if ground else none, heads, street)


def _place_fixtures(doc, out, wanted, removed, index, as_laid=None):
    """Each fixture in its room: to be joined by the layout, or to a pipe of the architect's that is there. as_laid (0.752): read's, of what."""
    plans = {}
    for room in out.rooms:
        plans.setdefault(room.storey, []).append((_polygon(room.outline), room))
    from . import mep_supply
    own, spans, feeding = _own_pipes(doc, removed), {}, mep_supply.feeding(doc)
    for _g, _system, on, line, low, high in own:        # (a stack, a riser: in pieces, one over another)
        if on is None:
            at = (round(line.x, 2), round(line.y, 2))
            spans[at] = (min(low, spans.get(at, (low,))[0]), max(high, spans.get(at, (0.0, high))[1]))
    for guid, system, on, line, low, high in own:
        if on is None:                                  # (upright: the water goes round it)
            for level in out.levels:
                if low < level.z + level.height and high > level.z:
                    level.water.boxes.append(np.array(rt.square((line.x, line.y), pl.STACK_BOX, level.water.angle)))
        elif guid not in feeding and on in index and system in ("cold", "hot") and system in wanted:
            level = out.levels[index[on]]
            z = level.z + min(pl.COLD_Z, max(level.height, 2.0) - pl.UNDER_NEXT) + (pl.HOT_Z - pl.COLD_Z) * (system == "hot")
            if abs(low - z) < SAME_HEIGHT and abs(high - z) < SAME_HEIGHT:
                a, b = line.coords
                out.own.append(pl.Own(system, index[on], tuple(a), tuple(b), guid))
    own = [pipe for pipe in own if pipe[0] not in feeding]          # (0.730: what fills a tank is no pipe to take from)
    out.apart = {system for _g, system, _s, _l, _a, _b in own if system in wanted} - {o.system for o in out.own}
    for o, e, node, todo, done in _fixtures(doc, wanted, removed, out.free):
        out.joined += done
        ports = [p for p in doc.ifc.ports(o.id)]
        at, way, kind = _fixture_at(doc, o, e, ports)
        back = _as_laid(doc.ifc, o.id, as_laid) if as_laid else None
        if back is not None:
            out.back[o.id] = back
            at, way = (tuple(round(float(c), 6) + 0.0 for c in (back @ (*v, 0.0, last))[:2]) for v, last in ((at, 1.0), (way, 0.0)))
        here = Point(at[0] + way[0] * 0.2, at[1] + way[1] * 0.2)
        storey = index.get(o.storey)
        holding = [(poly.area, room.id, poly, room) for poly, room in plans.get(storey, ()) if poly.contains(here)]
        if not holding:
            if todo:
                out.outside.append(o.id)
            continue
        _a, _i, poly, room = min(holding, key=lambda h: h[:2])
        level, near, inside = out.levels[storey], poly.buffer(pl.SHARE), poly.buffer(IN_ROOM)
        there = {}                                      # system -> the pipes of the architect's it can be joined to
        for guid, system, on, line, low, high in own:
            if on is not None:
                good = on == o.storey and inside.intersects(line)
            else:                                       # (one that goes through the storey, not a tap's own drop)
                span = spans[(round(line.x, 2), round(line.y, 2))]
                good = span[1] - span[0] > THROUGH * level.height and high > level.z - 0.2 and low < level.z + 1.0 \
                    and (near if system in pl.DRAINS else inside).intersects(line)
            if good:
                there.setdefault(system, set()).add(guid)
        use, left = set(), set()
        for system in todo:
            pipes = there.get(system, set()) | (there.get("sewage", set()) if system == "waste" else set())
            if pipes:
                use |= pipes
            else:
                left.add(system)
        if use:
            out.joins.append((o.id, use))
        asks = frozenset(p.system for p in node.ports if p.system in SYSTEMS)
        ends = {p.system: tuple(map(float, _back(out, o.id, p.at)[:2])) for p in node.ports if p.system in ("cold", "hot")}
        room.fixtures.append(pl.Fixture(o.id, at, way, frozenset(left), kind, kind in HEATERS, asks, ends))
    for room in out.rooms:
        room.fixtures.sort(key=lambda f: (round(f.at[0], 2), round(f.at[1], 2), f.id))        # (0.749: by place — two equal houses, equal networks)


def _back(there, guid, at):
    """(0.752) Where a point of a fixture is as it was read."""
    return np.round((there.back[guid] @ (*at, 1.0))[:3], 6) if guid in there.back else at        # (no less than they were: _sign rounds them)


# ---------------------------------------------------------------- the plan

def _sides(doc, values):
    found = mep.settings(doc)
    found.update({k: v for k, v in (values or {}).items() if v is not None})
    return found


def choice_of(place):
    """(0.729) How the networks are to be organised, by the place's data."""
    return pl.Choice(place.get("stacks") or "", place.get("ways") or "")


def plan(doc, what="all", values=None):
    """What generating the networks would do now. values: the place's data to be kept with it. (0.752) Fixtures that were moved and
    whose pipes went after them ask for nothing: idle, when nothing else changed."""
    if any(_as_laid(doc.ifc, e.GlobalId, what) is not None for cls in ("IfcSanitaryTerminal", "IfcElectricAppliance", "IfcFlowTerminal")
           for e in doc.ifc.file.by_type(cls)):
        out = _planned(doc, read(doc, what, True), what, values)
        if out.idle:
            return out
    return _planned(doc, read(doc, what), what, values)


def _planned(doc, there, what, values):
    """The Plan of a building read, against what there is. (0.752) One made with the water coming in by the best place is as good as one where it
    stayed."""
    out = settle(doc, lay(there, what, _sides(doc, values), values))
    if out.stayed and not out.idle:
        best = settle(doc, lay(replace(there, came_in=None), what, _sides(doc, values), values))
        if best.idle:
            return best
    return out


def settle(doc, out):
    """A Plan laid (lay) against what the project has now: its units, whether it is what is there already."""
    there, what = out.read, out.what
    if not there.levels:
        return out
    out.sign = _sign(out)
    out.read_own = {g for g, *_rest in _own_pipes(doc, set(there.remove))}
    kept = _kept_settings(doc).get(what) or {}
    out.keys, out.there = unit_keys(doc, out), units_there(doc, there.pipes, kept.get("units"))
    out.idle = not there.joins and kept.get("sign") == out.sign and kept.get("pipes") == len(there.pipes) \
        and not _apart(doc, there.remove) and (out.there is None or set(out.there) == set(out.keys.values()))
    return out


def lay(there, what, place, values=None):
    """The Plan of a building already read, with the place's data (0.729: apart, for one reading and many layouts). It reads
    nothing of the project: whether it is what there is already is not known here."""
    out, choice = Plan(pl.Plan(), there, what, values=dict(values or {})), choice_of(place)
    if not there.levels:
        return out
    wanted = WHAT[what]
    ground, level = [r for r in there.rooms if r.storey == 0], there.levels[0]
    plans = [(r.id, _polygon(r.outline), r.use) for r in ground]
    wet = [r for r in there.rooms if any(f.systems for f in r.fixtures)]
    lowest = min((r.storey for r in wet), default=0)
    if "cold" in wanted and place.get("water_side"):
        towards, over = [], []                          # (best of all: where a room's own pipe begins)
        for room in wet:
            line, _corners = pl.main_line(room.outline, [f for f in room.fixtures if "cold" in f.systems], pl.COLD_IN)
            if line is not None and any("cold" in f.systems for f in room.fixtures):
                (towards if room.storey == lowest else over).extend((line[0], line[-1]))
        was = [there.came_in] if there.came_in is not None else []
        found = entries.places(place["water_side"], there.angle, there.footprint, towards, plans, there.doorways, there.closed, also=was) if towards else []
        barred = zn.shut(there.tech, "water", level.z, level.z + pl.COLD_Z)     # (0.746: it does not come in through a forbidden zone)
        found = zn.clear_of(found, barred)
        if was and found:                               # (0.752: where it comes in already, while it can: a basin moved does not change that)
            near = min(found, key=lambda p: math.dist(p["outside"], was[0]))
            if math.dist(near["outside"], was[0]) <= SAME_ENTRY:
                out.stayed = near is not found[0]
                found = [near] + [p for p in found if p is not near]
        if found:
            z, places = level.z + entries.HEIGHT, [found[0]]
            # (0.749: …and some others, for when the pipes would go through one another from there: under where those of a storey over begin, then farther)
            under = zn.clear_of(entries.places(place["water_side"], there.angle, there.footprint, over, plans, there.doorways, there.closed), barred)[
                :len(over)] if over else []
            for one, apart in [(p, pl.MIN_WATER / 2) for p in under] + [(p, APART) for p in found]:
                if len(places) < ENTRIES and all(math.dist(one["inside"], p["inside"]) > apart for p in places):
                    places.append(one)
            points = [[(*p["outside"], z), (*p["inside"], z), (*p["inside"], z)] for p in places]
            out.entry = {"points": points[0], "storey": 0, "others": points[1:]}
    out.terrace, told, ground = place.get("terrace") != "no", [], there.ground
    if "drains" in wanted and place.get("sewer_side"):
        stacks, _of = pl.stacks(there.rooms, there.levels, choice=choice)
        if stacks:
            out.discharge, ground, told = _way_out(there, place, [s.at for s in stacks])
    if there.chain is not None and "cold" in wanted:    # (0.730: what it goes through first)
        there.chain.side = place.get("water_side") or ""
    elif any(o.system == "cold" for o in there.own):    # (it goes on from the pipes that are there)
        out.entry = None
    out.layout = pl.layout(there.rooms, there.levels, wanted, out.entry, out.discharge, ground, level.z, there.own,
                           choice, there.chain if "cold" in wanted else None, site_of(there))
    out.discharge = out.layout.discharge or out.discharge
    if out.layout.stacks and "drains" in wanted:
        out.layout.notes += told + _drain_notes(out, place)
    return out


def site_of(there):
    """(0.731) The sw.Site of a building read."""
    return sw.Site(there.cover, there.levels[0].z if there.levels else 0.0, there.footprint,
                   [(_polygon(r.outline), r.use) for r in there.rooms if r.storey == 0], there.taken, there.under)


def _way_out(there, place, stacks):
    """(0.731) ({"at": where the last chamber stands, "link": where what is drawn of the pipe to the public network ends, or
    None, "others": others it may be}, what a buried pipe finds, the notes): on the side that was said, as far as was said — or,
    when they go to what is at the limit of the lot and one is drawn, up to it; else beside the building."""
    far, goes, told, lot = place.get("sewer_out") or 0.0, place.get("sewer") or "", [], there.lot
    out = far or (None if lot is not None and goes in sw.TO_THE_LIMIT else entries.OUT_DRAIN)
    side = (place["sewer_side"], there.angle, there.footprint, stacks)
    places = entries.places(*side, water=False, out=out, lot=lot) if lot is not None else []
    if not places:
        if lot is not None:                             # (the building is at its limit there: no yard for a chamber)
            told.append(("no_yard", {}))
        places, lot = entries.places(*side, water=False, out=far or entries.OUT_DRAIN), None
    if not places:
        return None, there.ground, told
    shut = zn.shut(there.tech, "drains", there.levels[0].z - zn.GROUND_DOWN, there.levels[0].z - zn.GROUND_TOP)
    if not shut.is_empty:                               # (0.746: no last chamber in a forbidden zone, while there is another place)
        places = [p for p in places if not shut.contains(Point(p["outside"]))] or places

    def one(found, more=0.0):
        a, way = np.asarray(found["outside"], float), np.asarray(found["way"], float)
        limit = found["limit"] and np.asarray(found["limit"], float)
        a = a + way * (more if limit is None else min(more, max(math.dist(a, limit) - sw.TO_LIMIT, 0.0)))
        link = (limit if limit is not None else a + way * sw.LINK) if goes == "public" else None
        return {"at": tuple(map(float, a)), "link": link if link is None else tuple(map(float, link)), "way": tuple(map(float, way))}
    first, others = places[0], []
    if out is not None and not far:                     # (nobody said how far: a little more, when it makes good chambers)
        others.append(one(first, FARTHER))
    for found in places[1:]:
        if len(others) < OTHERS and all(math.dist(found["outside"], p["at"]) > FARTHER for p in [one(first)] + others):
            others.append(one(found))
    if far and math.dist(first["outside"], first["wall"]) < far - 0.05:
        told.append(("nearer", {"m": math.dist(first["outside"], first["wall"]), "asked": far}))
    ground = there.ground
    if lot is not None:
        area = box(*lot.union(there.footprint).buffer(20.0).bounds).difference(lot.union(there.footprint.buffer(0.01)))
        ground = replace(ground, zones=list(ground.zones) + [(area, rt.FORBIDDEN)])
    return dict(one(first), others=[p for p in others if p["at"] != one(first)["at"]]), ground, told


def _drain_notes(found, place):
    """(0.731) What the drains laid do not do by their own weight, or in the open air."""
    layout, there, out = found.layout, found.read, []
    street, rooms = there.cover.street, {r.id: r for r in there.rooms}
    below = [r for s in layout.stacks for r in s.rooms if r in rooms and there.levels[rooms[r].storey].z < street - sw.UNDER]
    if below:
        out.append(("below_street", {"rooms": below}))
    if layout.ends_z is not None and place.get("sewer_depth"):
        short = sw.fits(layout.ends_z, street, place["sewer_depth"])
        if short:
            length = (there.levels[0].z - pl.FOOT - layout.ends_z) / pl.SLOPE
            out.append(("too_deep", {"short": short, "at": street - layout.ends_z, "depth": place["sewer_depth"], "length": length}))
    return out


def _apart(doc, members):
    """Whether something joined to these pipes was moved away from them."""
    members = set(members)
    return any(f.code == "apart" and members & set(f.elements) for f in mep.graph(doc).findings)


# ---------------------------------------------------------------- the units (0.728)

def stack_top(found, k):
    """(0.731) (the height the plan's stack `k` opens at, why: core/mep/sewer.opens_at)."""
    stack = found.layout.stacks[k]
    return open_at(found.read, stack.at, stack.top, found.terrace)


def open_at(there, at, storey, terrace):
    """(0.731) stack_top's, of a stack anywhere in the building: `storey` the highest it serves."""
    last = max([storey] + [i for i, p in enumerate(there.prints) if p.distance(Point(at[:2])) < 0.05])
    return sw.opens_at(there.cover, at, there.levels[last].z + sw.ROOF_LEAST,
                       there.levels[-1].z + there.levels[-1].height + VENT, terrace)


def _stack_ends(found, k):
    """(its pipes' system, the height of its top, of its foot) of the plan's stack `k`."""
    layout, levels = found.layout, found.read.levels
    stack, run = layout.stacks[k], next((r for r in layout.runs if r.kind == "collector" and r.start[1] == k), None)
    return (run.system if run is not None and stack.system == "sewage" else stack.system,
            stack_top(found, k)[0], run.points[0][2] if run is not None else levels[0].z - pl.FOOT)


def unit_keys(doc, found):
    """{unit: its key}: two units with the same key are the same pipes, serving the same things in the same places."""
    layout, levels, nodes = found.layout, found.read.levels, mep.graph(doc).nodes
    rooms, out = {r.id: r for r in found.read.rooms}, {}

    def at(p):
        return [round(float(v), 3) + 0.0 for v in p]

    def served(ids, systems):
        return sorted([f.id, at(f.out), sorted([p.system] + at(_back(found.read, f.id, p.at)) for p in nodes[f.id].ports
                                               if p.system in systems and p.system in f.systems)]
                      for i in ids if i in rooms for f in rooms[i].fixtures if f.systems & set(systems))

    def key(*body):
        return hashlib.sha1(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()[:10]
    for index, run in enumerate(layout.runs):           # (0.730: with the tank or the pump at each end)
        out["run", index] = key(run.kind, run.system, levels[run.storey].key, [at(p) for p in run.points],
                                served(run.rooms, (run.system,)), *([_ports_of(run)] if _ports_of(run) else []))
    for k, stack in enumerate(layout.stacks):
        system, top, foot = _stack_ends(found, k)
        out["stack", k] = key("stack", system, at(stack.at), at((top, foot)))
        for storey in sorted({rooms[r].storey for r in stack.rooms if r in rooms}):
            ids = [r for r in stack.rooms if r in rooms and rooms[r].storey == storey]
            out["drain", k, storey] = key("drain", at(stack.at), levels[storey].key, served(ids, pl.DRAINS))
    return out


def _count_units(pipes):
    """{key: [how many pipes, how many of their ends are joined]} of [(key, joined ends)]."""
    out = {}
    for key, joined in pipes:
        n = out.setdefault(key, [0, 0])
        n[0] += 1
        n[1] += joined
    return out


def units_there(doc, pipes, counted):
    """{key: [(pipe, whether it is a fixture's branch)]} of the units among these pipes that are whole — as many pipes,
    joined as they were made (counted) —, or None: some pipe has no unit (made by an earlier version)."""
    ifc, nodes, out, ends = doc.ifc, mep.graph(doc).nodes, {}, []
    for g in pipes:
        stamp = stamp_of(ifc, ifc.by_guid(g)) or {}
        if not stamp.get("u"):
            return None
        out.setdefault(stamp["u"], []).append((g, bool(stamp.get("b"))))
        ends.append((stamp["u"], sum(p.to is not None for p in nodes[g].ports)))
    now = _count_units(ends)
    return {key: these for key, these in out.items() if (counted or {}).get(key) == now[key]}


def _ports_of(run):
    """The tanks' and pumps' connections at a run's ends (0.730)."""
    return [list(end) for end in (run.start, run.to) if end is not None and end[0] == "port"]


def _sign(found):
    """The layout in one word: the same layout, the same word."""
    body = [[r.system, r.kind, r.storey, list(map(str, r.start)), r.into, [[round(v, 3) for v in p] for p in r.points],
             *([list(r.to)] if r.to else [])] for r in found.layout.runs]
    body.append([[s.system, s.top, [round(v, 3) for v in s.at]] for s in found.layout.stacks])
    body.append(sorted([f.id, sorted(f.systems)] for r in found.read.rooms for f in r.fixtures if f.systems))
    return hashlib.sha1(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------- making it

class Sharing:
    """Drains that come into one another on their way to a stack. The class it is part of has `ifc`, `language` and `changed`."""

    def share(self, guid, systems, pool, split, at):
        """A drain that found no room on the stack — another comes into it at that height — joined to a branch already
        going there, where it can fall to it at the slope it needs; a WC never on a thinner pipe than its own. Not to one
        on the other side of the stack (0.728): it would go through it."""
        ifc, stack = self.ifc, Point(float(at[0]), float(at[1]))
        half = max(catalog.BY_KEY[STACK].profile[:2]) / 2
        ifc.keep_off = [(tuple(at), half)]
        try:
            self._share(guid, systems, pool, split, stack.buffer(3 * half))         # (0.749: nor by the mouth of its tee)
        finally:
            ifc.keep_off = ()

    def _share(self, guid, systems, pool, split, stack):
        ifc = self.ifc
        for port in list(ifc.ports(guid)):
            key = ifc.port_system(port)
            if key not in systems or key not in pl.DRAINS or ifc.connected(port) is not None:
                continue
            out = ifc._placement_si(port)[:3, 3] + ifc.port_way(port) * branches.OUT
            good = set()
            for g, system in pool.items():
                if system != key and key == "sewage" or ifc.by_guid(g) is None:
                    continue
                target = ifc._branch_target(key, out, ifc.storey_of(guid), only={g})
                if target is not None and float(out[2] - target[1][2]) >= branches.DRAIN_SLOPE * math.dist(
                        out[:2], target[1][:2]) - 1e-6 and math.dist(out[:2], target[1][:2]) > 0.05 \
                        and not LineString([out[:2], target[1][:2]]).intersects(stack):
                    good.add(g)
            if good:
                ifc.connect_fixture(guid, self.language, self.changed, good, split)


class _Maker(Sharing):
    """A Plan made into pipes, in one transaction."""

    def __init__(self, ifc, found, language, changed):
        self.ifc, self.found, self.language, self.changed = ifc, found, language, changed
        self.groups, self.stacks = {}, {}       # a run's / a stack's index -> the pipes it is now
        self.loose = []                         # [(run index)] a run that could not be joined to where it leaves from
        self.unjoined = []                      # [(fixture, port's name, system)]
        self.theirs = 0                         # fixtures joined to the architect's own pipes
        self.skip = set()                       # what was made and is not to be marked: pieces of the architect's pipes
        self.branches = {}                      # (stack, storey) -> the drains' branches made there: {pipe: system}
        for own in found.read.own:
            self.groups[("own", own.key)] = {own.key}

    def pipe(self, spec, a, b, storey, system):
        g = self.ifc._piece(catalog.BY_KEY[spec], np.asarray(a, float), np.asarray(b, float), self.language, storey)
        self.ifc.set_system([g], system, self.language)
        return g

    def system(self, guid, system):
        if guid:
            self.ifc.set_system([guid], system, self.language)

    def on(self, group, point):
        """The pipe of a group that goes through this point."""
        best, p = None, np.asarray(point, float)
        for g in sorted(group):
            a, b, _z = self.ifc.segment_params(g)
            d = b - a
            k = min(max(float(np.dot(p - a, d)) / max(float(np.dot(d, d)), 1e-12), 0.0), 1.0)
            gap = float(np.linalg.norm(a + d * k - p))
            if best is None or gap < best[0]:
                best = (gap, g)
        return best[1] if best is not None and best[0] < 0.05 else None

    def tee(self, group, point, branch, system):
        """`branch` joined with a tee to the pipe of the group that goes through the point. Whether it was."""
        main = self.on(group, point)
        if main is None:
            return False
        self.ifc._last_rest = None
        ours = stamp_of(self.ifc, self.ifc.by_guid(main)) is not None or main not in self.found.read_own
        made = self.ifc.add_tee(main, branch, self.language)
        if made is None:
            return False
        rest = self.ifc._last_rest
        group.add(rest)
        if not ours:                                    # (his pipe in two, and the tee between: his)
            self.skip |= {rest, made}
            self.found.read_own.add(rest)
        if main in self.found.read_own and main not in self.changed:
            self.changed.append(main)
        return True

    def spec_of_run(self, run):
        return STACK if run.kind in ("collector", "link") else PIPE

    def run(self, index, run):
        """A run's pipes, joined to each other. The first one's id."""
        levels = self.found.read.levels
        storey = levels[run.storey].key
        spec = self.spec_of_run(run)
        points = [np.asarray(p, float) for p in run.points]
        pieces = [(a, b) for a, b in zip(points, points[1:]) if float(np.linalg.norm(b - a)) > 1e-6]
        guids = []
        for a, b in pieces:                             # (0.732: what comes in far under the storey its run goes on in is not on it)
            low = [v for v in levels if v.z <= max(a[2], b[2]) + 1e-6] or levels[:1]
            under = max(a[2], b[2]) < levels[run.storey].z - UNDER_ITS
            guids.append(self.pipe(spec, a, b, low[-1].key if under else storey, run.system))
        self.groups[index] = set(guids)
        for first, second in zip(guids, guids[1:]):
            self.join_ends(first, second, run.system)
        return guids[0]

    def end_pipe(self, group, a, b, last=True):
        """Of a group's pipes along the line a → b, the last one (last False: the first)."""
        a, b, best = np.asarray(a, float), np.asarray(b, float), None
        way = (b - a) / max(float(np.linalg.norm(b - a)), 1e-9)
        for g in sorted(group):
            s, e, _z = self.ifc.segment_params(g)
            here = e if last else s
            along = float(np.dot(here - a, way))
            if float(np.linalg.norm(here - a - way * along)) > 0.005 \
                    or float(np.dot(e - s, way)) < 0.999 * float(np.linalg.norm(e - s)):
                continue
            if best is None or (along > best[0] if last else along < best[0]):
                best = (along, g)
        return best[1] if best is not None else None

    def last(self, index):
        points = self.found.layout.runs[index].points
        return self.end_pipe(self.groups[index], points[-2], points[-1])

    def first(self, index):
        points = self.found.layout.runs[index].points
        return self.end_pipe(self.groups[index], points[0], points[1], False)

    def is_open(self, guid, end):
        """Whether a pipe's start (0) or end (1) is joined to nothing."""
        ports = self.ifc.ports(guid) if guid else []
        return len(ports) == 2 and self.ifc.connected(ports[end]) is None

    def join_ends(self, first, second, system):
        """`second` going on from the end of `first`: what was put between them. (0.737: an elbow's piece is of the pipe
        that goes on.)"""
        made = self.ifc.join_run(first, second, self.language)
        for g in made:
            self.system(g, system)
        pipes = {g for g in made if self.ifc.by_guid(g).is_a("IfcPipeSegment")}
        for group in self.groups.values():
            if second in group:
                group |= pipes
        return made

    def drains(self):
        """The stacks and the collectors — but those that are there already —, each joined to what it comes from and
        goes to."""
        layout, levels = self.found.layout, self.found.read.levels
        for k, stack in enumerate(layout.stacks):
            if k not in self.stacks:
                system, top, foot = _stack_ends(self.found, k)
                self.stacks[k] = {self.pipe(STACK, (*stack.at, top), (*stack.at, foot), levels[0].key, system)}
        for index, run in enumerate(layout.runs):
            if run.kind != "collector":
                continue
            if index not in self.groups:
                self.run(index, run)
            k, first = run.start[1], self.first(index)
            if self.is_open(first, 0):
                _system, top, foot = _stack_ends(self.found, k)
                at = layout.stacks[k].at
                self.join_ends(self.end_pipe(self.stacks[k], (*at, top), (*at, foot)), first, layout.stacks[k].system)
            last = self.last(index)
            if run.into is not None and self.is_open(last, 1) \
                    and not self.tee(self.groups[run.into], run.points[-1], last, run.system):
                self.loose.append(index)
        for index, run in enumerate(layout.runs):       # (0.731: from the last chamber on)
            if run.kind == "link":
                first = self.first(index) if index in self.groups else self.run(index, run)
                if self.is_open(first, 0):
                    self.join_ends(self.last(run.start[1]), first, run.system)
                for g in self.groups[index]:
                    self.ifc._set_params(self.ifc.by_guid(g), {LINK: "1"})

    def by_storey(self):
        """The stacks in the storeys they go through: in two at each floor where no branch comes in, each piece in its
        own storey — a plan shows what is in its storey, and so do the quantities."""
        ifc, levels = self.ifc, self.found.read.levels
        for group in self.stacks.values():
            for level in levels[1:]:
                for g in sorted(group):
                    a, b, _z = ifc.segment_params(g)
                    if a[2] - level.z < ON_FLOOR or level.z - b[2] < ON_FLOOR:
                        continue
                    group.add(ifc.split_segment(g, float(a[2]) - level.z, self.language))
            for g in sorted(group):
                a, b, _z = ifc.segment_params(g)
                own = [v for v in levels if v.z <= (a[2] + b[2]) / 2 + 1e-6] or levels[:1]
                if ifc.storey_of(g) != own[-1].key:
                    ifc.move_to_storey(g, own[-1].key)

    def water(self):
        """The runs of water — but those that are there already —, each joined to the one it leaves."""
        runs = self.found.layout.runs
        forks = {run.start[1] for run in runs if run.start[0] == "fork"}
        for index, run in enumerate(runs):
            if run.kind in ("collector", "link"):
                continue
            made = index not in self.groups
            first = self.run(index, run) if made else self.first(index)
            if run.kind == "riser" and run.start[0] == "join" and run.start[1] in forks:
                pass                                    # (0.747: it waits for the one that goes down from there)
            elif run.start[0] == "fork":
                up = next(k for k, r in enumerate(runs) if r.kind == "riser" and r.start == ("join", run.start[1]))
                if (self.is_open(first, 0) or self.is_open(self.first(up), 0)) \
                        and not self.fork(self.last(run.start[1]), self.first(up), first, run.system):
                    self.join_ends(self.last(run.start[1]), self.first(up), run.system)
                    self.loose.append(index)
            elif run.start[0] == "join" and self.is_open(first, 0):
                self.join_ends(self.last(run.start[1]), first, run.system)
            elif run.start[0] == "head" and self.is_open(first, 0):
                self.join_heads(self.first(run.start[1]), first, run.system)
            elif run.start[0] == "tee" and self.is_open(first, 0) \
                    and not self.tee(self.groups[run.start[1]], run.points[0], first, run.system):
                self.loose.append(index)
            elif run.start[0] == "port" and self.is_open(first, 0):     # (0.730: out of a tank or a pump)
                self.port(first, run.start, False)
            if run.to is not None and self.is_open(self.last(index), 1):
                self.port(self.last(index), run.to, True)
            if made and run.start[0] == "open" and run.kind in ("entry", "feed"):   # (the water comes in here: water_calc.ENTRY)
                from .water_calc import ENTRY
                self.ifc._set_params(self.ifc.by_guid(first), {ENTRY: "start"})

    def join_heads(self, first, second, system):
        """(0.748) `second` going on from the start of `first`, the other way: what was put between them."""
        if first is not None:                           # (joined as if it ended there, and turned back)
            self.ifc.turn_segment(first)
        made = self.join_ends(first, second, system)
        if first is not None:
            self.ifc.turn_segment(first)
        return made

    def fork(self, main, up, down, system):
        """(0.747) The pipe that goes up and the one that goes down from the end of `main` joined to it, with a tee. Whether they were."""
        made = self.ifc.fork(main, up, down, self.language)
        return made is not None

    def port(self, pipe, end, at_end):
        """A pipe joined to the connection ("port", id, name) of a tank or a pump."""
        port = next((p for p in self.ifc.ports(end[1]) if p.Name == end[2]), None)
        if port is not None and self.ifc.connected(port) is None:
            self.ifc.connect_to_port(pipe, port, at_end)

    def fixtures(self):
        """Each fixture joined to its own room's pipes and stack."""
        layout, wanted = self.found.layout, WHAT[self.found.what]
        missing = {"hot"} if any(code in ("no_heater", "no_link") for code, _d in layout.notes) else set()
        of_room = {}                                    # (with nothing to heat the water: said once, not at each tap)
        for index, run in enumerate(layout.runs):
            for room in run.rooms:
                of_room.setdefault(room, []).append(self.groups.get(index, set()))
        for room in sorted(self.found.read.rooms, key=lambda r: (r.storey, pl._where(r), r.id)):       # (0.749: by place)
            fixtures = [f for f in room.fixtures if f.systems]
            groups, place = list(of_room.get(room.id, [])), None
            if room.id in layout.stack_of and "drains" in wanted:
                k = layout.stack_of[room.id]
                groups.append(self.stacks[k])
                place, at = (k, room.storey), layout.stacks[k].at
                fixtures.sort(key=lambda f: (-round(math.dist(f.at, at), 3), f.id))      # (the farthest falls most)
            fixtures.sort(key=lambda f: not f.heats)    # (0.749: what heats the water first — both its waters come to it, side by side)
            for fixture in fixtures:
                self.join(fixture.id, groups, fixture.systems - missing, place)

    def join(self, guid, groups, systems, place=None):
        only, split, ifc = set().union(*groups) if groups else set(), {}, self.ifc
        before = {e.id() for e in ifc.file.by_type("IfcPipeSegment")} if place else ()
        left = [(name, system) for name, system, main in ifc.connect_fixture(guid, self.language, self.changed, only, split)
                if main is None and system in systems]
        if place:
            pool = self.branches.setdefault(place, {})
            self.share(guid, [s for _n, s in left], pool, split, self.found.layout.stacks[place[0]].at)
            still = [(name, s) for name, s in left if any(
                p.Name == name and ifc.connected(p) is None for p in ifc.ports(guid))]
            if any(s in pl.DRAINS for _n, s in still):  # (nor on another branch: lower on the stack)
                ifc.connect_fixture(guid, self.language, self.changed, only, split, LOWER)
            left = [(name, s) for name, s in still if any(
                p.Name == name and ifc.connected(p) is None for p in ifc.ports(guid))]
            for e in ifc.file.by_type("IfcPipeSegment"):
                if e.id() not in before and e.GlobalId not in only:
                    system = ifc.system_of(e.GlobalId)
                    if system in pl.DRAINS:
                        pool[e.GlobalId] = system
        self.unjoined += [(guid, name, system) for name, system in left]
        for rest, main in split.items():                # (in the order they were split)
            for group in groups:
                if main in group:
                    group.add(rest)

    def trim(self):
        """What is left of each water run past its last tee taken away: the last fixture is fed by a bend, not off a dead
        end — and (0.732) before the first one of what the heater's own pipe starts with: water comes in there only for the
        cold."""
        for index, run in enumerate(self.found.layout.runs):
            if run.kind == "main":
                self.bend_end(self.groups[index], run.points[-1], run.system)
                if run.system == "hot" and run.start[0] == "open":
                    self.bend_end(self.groups[index], run.points[0], run.system)

    def bend_end(self, group, point, system):
        ifc = self.ifc
        end = self.on(group, point)
        joined = [ifc.connected(port) for port in ifc.ports(end)] if end else []
        if len(joined) != 2 or (joined[0] is None) == (joined[1] is None):
            return
        tee = ifc.owner_of(joined[0] or joined[1])
        around = ifc.ports(tee.GlobalId) if tee.is_a("IfcPipeFitting") else []
        if len(around) != 3:                            # (a bend or a reducer: nothing leaves the run there)
            return
        others = [ifc.owner_of(port) for port in map(ifc.connected, around) if port is not None]
        others = [e.GlobalId for e in others if e.GlobalId != end and e.is_a("IfcPipeSegment")]
        if len(others) != 2:
            return
        centre = ifc._placement_si(tee)[:3, 3].copy()
        coming, leaving = [], []                        # (the one that ends at the tee; the one that starts from it)
        for g in others:
            a, b, _z = ifc.segment_params(g)
            (coming if float(np.linalg.norm(b - centre)) < float(np.linalg.norm(a - centre)) else leaving).append(g)
        if len(coming) != 1:                            # (both the same way round: the fixture's own pipe turned)
            turned = next((g for g in others if g not in group), others[1])
            ifc.turn_segment(turned)
            coming, leaving = ([g for g in others if g != turned], [turned]) if coming else ([turned], [g for g in others if g != turned])
        main, branch = coming[0], leaving[0]
        a, _a1, _z = ifc.segment_params(main)
        _b, b1, _z = ifc.segment_params(branch)
        ifc.remove([end, tee.GlobalId])
        group.discard(end)
        ifc._set_length(main, float(np.linalg.norm(centre - a)))
        element = ifc.by_guid(branch)
        matrix = ifc._placement_si(element)
        matrix[:3, 3] = centre
        ifc._place(element, matrix)
        ifc._set_length(branch, float(np.linalg.norm(b1 - centre)))
        self.system(ifc.join_segments(main, branch, self.language), system)

    def units(self, pipes):
        """{pipe: (its unit, whether it is a fixture's branch)} of the runs' and stacks' pipes there are now, and of
        `pipes`: a branch is of the run it leaves, or of the drains of its storey on the stack it goes to."""
        ifc, index = self.ifc, {v.key: k for k, v in enumerate(self.found.read.levels)}
        out = {g: (("run", i), False) for i, group in self.groups.items() if not isinstance(i, tuple) for g in group}
        out.update((g, (("stack", k), False)) for k, group in self.stacks.items() for g in group)
        for start in pipes:
            if start in out:
                continue
            seen, stack, found = {start}, [start], None
            while stack and found is None:
                for port in ifc.ports(stack.pop()):
                    other = ifc.connected(port)
                    owner = ifc.owner_of(other) if other is not None else None
                    if owner is None or owner.GlobalId in seen or not (owner.is_a("IfcPipeSegment")
                                                                       or owner.is_a("IfcPipeFitting")):
                        continue
                    seen.add(owner.GlobalId)
                    if owner.GlobalId in out:
                        found = out[owner.GlobalId][0]
                        break
                    stack.append(owner.GlobalId)
            if found is None:
                continue
            if found[0] == "stack":
                found = ("drain", found[1], index.get(ifc.storey_of(start), 0))
            out.update((g, (found, True)) for g in seen if g not in out and ifc.by_guid(g).is_a("IfcPipeSegment"))
        return out

    def own(self):
        """The fixtures with a pipe of the architect's in their room joined to it, as «Ligar à rede» does."""
        for guid, pipes in self.found.read.joins:
            groups = [self.groups.get(("own", g), {g}) for g in sorted(pipes)]      # (as the network's tees left it)
            before = len(self.unjoined)
            there = {e.GlobalId for c in CLASSES for e in self.ifc.file.by_type(c)}
            systems = {s for g in pipes for s in (self.ifc.system_of(g),)}
            self.join(guid, groups, systems | ({"waste"} if "sewage" in systems else set()))
            self.theirs += len(self.unjoined) == before
            if any(stamp_of(self.ifc, self.ifc.by_guid(g)) is None for g in pipes):
                self.skip |= {e.GlobalId for c in CLASSES for e in self.ifc.file.by_type(c)} - there


@dataclass
class Made:
    pipes: list = field(default_factory=list)           # GlobalIds made
    fittings: list = field(default_factory=list)
    removed: list = field(default_factory=list)
    unjoined: list = field(default_factory=list)
    loose: int = 0
    theirs: int = 0
    kept: int = 0                                       # (0.728) pipes there were and stay as they are
    whole: bool = True                                  # all made again, not only what changed


def apply_values(doc, values, label):
    """Only the place's data kept (nothing to lay): one undo step, none when nothing changes. Whether it changed."""
    return mep.set_settings(doc, values, False, label) if values else False


def apply(doc, found, values, label):
    """A plan made in the project in one undo step (none when there is nothing to do and the place's data is as it was):
    what the program had made and was free to make again goes, the new pipes come — (0.728) only of the units that
    changed, when the rest can stay. Returns Made."""
    from . import mep_patch
    now = mep.settings(doc)
    after = mep.cx.clean(dict(now, **{k: v for k, v in (values or {}).items() if v is not None}))
    if found.idle and after == now:
        return Made()
    change = None if found.idle else mep_patch.difference(found)
    if change is not None:
        try:
            return _make(doc, found, after if after != now else None, label, change)
        except mep_patch.NoRoom:                        # (nothing of it stays: the transaction is thrown away)
            pass
    return _make(doc, found, after if after != now else None, label)


def _make(doc, found, after, label, change=None):
    """after: the place's data to be written, or None; change: a mep_patch.Difference — only that —, None: all of it."""
    from . import mep_patch
    from .document import IfcCommand
    out, language = Made(whole=change is None), lang()
    cmd = IfcCommand(label, None, changed=[], plan=False)

    def action(ifc):
        building = mep._building(ifc)
        if after is not None and building is not None:
            ifc._set_params(building, {mep.STAMP: json.dumps(after, sort_keys=True, ensure_ascii=False)})
        if found.idle:
            return
        if change is None:
            if found.read.remove:
                ifc.remove(list(found.read.remove))
            before = {e.GlobalId for c in CLASSES for e in ifc.file.by_type(c)}
            maker = _Maker(ifc, found, language, cmd.changed)
        else:
            before = {e.GlobalId for c in CLASSES for e in ifc.file.by_type(c)}
            maker = mep_patch.Patch(ifc, found, language, cmd.changed, change)
        if "drains" in WHAT[found.what]:
            maker.drains()
        maker.water()
        maker.own()                                     # (what a pipe of the architect's gets is his: unmarked)
        maker.fixtures()
        maker.by_storey()
        maker.trim()
        if change is not None:
            maker.check()
        _name_apart(ifc, before)
        new = [e.GlobalId for e in ifc.file.by_type(CLASSES[0]) if e.GlobalId not in before and e.GlobalId not in maker.skip]
        units, levels = maker.units(new), {g: float(z) for g, _n, z in ifc.storeys()}
        for cls, into in zip(CLASSES, (out.pipes, out.fittings)):
            for e in ifc.file.by_type(cls):
                if e.GlobalId in before or e.GlobalId in maker.skip:
                    continue
                into.append(e.GlobalId)
                stamp = {"state": STATE}
                if into is out.pipes:
                    stamp.update(ax=_axis(ifc, e.GlobalId), z=round(levels.get(ifc.storey_of(e.GlobalId), 0.0), 4))
                    unit, branch = units.get(e.GlobalId, (None, False))
                    if unit in found.keys:
                        stamp.update({"u": found.keys[unit]}, **({"b": 1} if branch else {}))
                ifc._set_params(e, {STAMP: json.dumps(stamp, sort_keys=True)})
        there = {e.GlobalId for c in CLASSES for e in ifc.file.by_type(c)}
        if not found.read.back:
            forget_followed(ifc, found.what)
        out.removed = [g for g in found.read.remove if g not in there]
        out.unjoined, out.loose, out.theirs = maker.unjoined, len(maker.loose), maker.theirs
        mine = out.pipes + [g for g in found.read.pipes if g in there]
        out.kept = len(mine) - len(out.pipes)
        if building is not None:
            kept = _kept_settings(doc)
            kept = {k: v for k, v in kept.items() if k == found.what} if found.what == "all" else \
                {k: v for k, v in kept.items() if k != "all"}
            counted = _count_units([((stamp_of(ifc, ifc.by_guid(g)) or {}).get("u"), sum(
                ifc.connected(p) is not None for p in ifc.ports(g))) for g in mine])
            counted.pop(None, None)
            kept[found.what] = {"sign": found.sign, "pipes": len(mine), "units": counted}
            ifc._set_params(building, {STAMP: json.dumps(kept, sort_keys=True)})
    cmd.action = action
    doc.execute(cmd)
    return out


def _name_apart(ifc, before):
    """(0.728) What was made now with a name something that stayed has already is given the next number."""
    for cls in CLASSES:
        elements = ifc.file.by_type(cls)
        used = {e.Name for e in elements if e.GlobalId in before}
        if not used:
            continue
        head = lambda n: (n or "").rstrip("0123456789")                # noqa: E731
        top = max(int((e.Name or "")[len(head(e.Name)):] or 0) for e in elements)
        for e in elements:
            if e.GlobalId not in before:
                if e.Name in used:
                    top += 1
                    e.Name = "{}{}".format(head(e.Name), top)
                used.add(e.Name)


def clear(doc, label, everything=False):
    """The networks of water and drainage the program made taken away — those locked, changed or drawn on by hand stay (everything:
    those too, but never a pipe of the architect's). One undo step; nothing to take: none. (removed, networks kept)."""
    from .document import IfcCommand
    remove, kept, nodes = [], 0, mep.graph(doc).nodes
    for members, state in made(doc):
        if not any(nodes[g].system in SYSTEMS for g in members):       # (0.736: the gas goes with its taps: model/mep_gas.py)
            continue
        if state != "free" and not everything:
            kept += 1
            continue
        remove += [g for g in members if state == "free" or stamp_of(doc.ifc, doc.ifc.by_guid(g)) is not None]
    if not remove:
        return [], kept

    def action(ifc):
        ifc.remove(list(remove))
        building = mep._building(ifc)
        if building is not None:
            ifc._set_params(building, {STAMP: ""})
    doc.execute(IfcCommand(label, action))
    return remove, kept


def set_locked(doc, guids, on, label):
    """The whole networks these pipes are in, of those the program made, locked as they are or unlocked. One undo step.
    (networks changed, networks of its among them, elements that are not its)."""
    from .document import IfcCommand
    nets, other = [], 0
    everything = made(doc)
    for guid in dict.fromkeys(guids):
        net = next((members for members, _state in everything if guid in members), None)
        if net is None:
            other += 1
        elif net not in nets:
            nets.append(net)
    change = [net for net in nets
              if any(bool(doc.ifc._params(doc.ifc.by_guid(g)).get(LOCK)) != bool(on) for g in net)]
    if change:
        touched = [g for net in change for g in net]

        def action(ifc):
            for g in touched:
                ifc._set_params(ifc.by_guid(g), {LOCK: "1" if on else ""})
        doc.execute(IfcCommand(label, action, touched=touched, plan=False))
    return len(change), len(nets), other
