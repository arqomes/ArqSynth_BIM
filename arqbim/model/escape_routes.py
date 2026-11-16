"""(0.624) The ways out, found by themselves (chapter D, step 3, of docs/PLANO-RECURSOS-EM-FALTA.md): from the farthest
corner of each room, the shortest way on foot to a way out of its storey — through the doors, round the corners of the
rooms it crosses (and of the places between walls that are no room yet: a corridor not made one) — with its length.

A way out of a storey: a door to the outside; on a storey with none (an upper floor, a basement), the stairs that serve
it (the way goes on down them: the distance is counted to the stairs, as the fire regulations count it).

Read from the Verifier's reader (the rooms, the doors and what is on each side of them): nothing is drawn apart. Read
once per state of the document."""

import heapq
import math
from dataclasses import dataclass, field

import numpy as np

from .kept import Kept

STEPS = (0.12, 0.2, 0.3, 0.45, 0.65)        # m from a door's middle, across it: the first that is inside the room
STAIR_REACH = 2.5                           # m: a stair's middle this near a room is reached from it
MANY = 60                                   # corners: a room with more is simplified before its corners are joined
SPACING, MOST_STARTS = 0.75, 240            # m between the points along a room's walls a way may start from; how many
_KEPT = Kept()                              # {room GlobalId: Route}, until the document changes (model/kept.py)


@dataclass
class Route:
    room: str                               # the room it leaves
    storey: str
    points: list = field(default_factory=list)      # [(x, y)] from the room's farthest corner to the way out
    length: float = None                    # m; None: no way out found (a room with no door)
    exit: str = None                        # the GlobalId of the door or stair it ends at
    kind: str = None                        # "door" | "stair"
    exits: int = 0                          # how many ways out can be reached from the room
    reach: tuple = ()                       # (0.632) …which: ((GlobalId, "door" | "stair"), …)


def _reflex(ring):
    """The corners of a ring the shortest ways bend round: those that point into the room."""
    pts = list(ring.coords)[:-1]
    if len(pts) < 3:
        return []
    sign = 1.0 if ring.is_ccw else -1.0
    out = []
    for k, p in enumerate(pts):
        a, b = pts[k - 1], pts[(k + 1) % len(pts)]
        cross = (p[0] - a[0]) * (b[1] - p[1]) - (p[1] - a[1]) * (b[0] - p[0])
        if cross * sign < -1e-9:
            out.append((float(p[0]), float(p[1])))
    return out


def _corners(poly):
    """(the corners the ways bend round, the points a way may start from) of a room's polygon."""
    if len(poly.exterior.coords) > MANY:
        poly = poly.simplify(0.05)
        if poly.geom_type != "Polygon" or poly.is_empty:
            return [], []
    bends = _reflex(poly.exterior)
    for hole in poly.interiors:                         # (a hole's corners point into the room the other way round)
        pts = list(hole.coords)[:-1]
        sign = 1.0 if hole.is_ccw else -1.0
        for k, p in enumerate(pts):
            a, b = pts[k - 1], pts[(k + 1) % len(pts)]
            cross = (p[0] - a[0]) * (b[1] - p[1]) - (p[1] - a[1]) * (b[0] - p[0])
            if cross * sign > 1e-9:
                bends.append((float(p[0]), float(p[1])))
    # where a way may start: the corners, and along the walls every SPACING (the farthest point of a room with a door
    # at each end is the middle of its far wall, not a corner)
    starts = [(float(x), float(y)) for x, y in list(poly.exterior.coords)[:-1]]
    ring = poly.exterior
    count = min(int(ring.length / SPACING), MOST_STARTS)
    for k in range(count):
        point = ring.interpolate(ring.length * (k + 0.5) / max(count, 1))
        starts.append((float(point.x), float(point.y)))
    return bends, starts


def _areas(doc, facts):
    """{key: (storey, polygon)} of the rooms and of the places between walls the doors open to."""
    from shapely.geometry import Polygon
    from ..core import rooms as core_rooms
    out = {}
    for g, room in facts.rooms.items():
        try:
            poly = Polygon(room.outline, [h for h in room.holes or () if len(h) >= 3])
        except (ValueError, TypeError):
            continue
        if not poly.is_valid:
            poly = poly.buffer(0)
        if poly.geom_type == "Polygon" and not poly.is_empty:
            out[g] = (room.storey, poly)
    places = {x for pair in (facts.sides or {}).values() for x in pair if isinstance(x, str) and x.startswith("~")}
    found = {}
    for key in places:
        _empty, storey, index = key.split("~")
        if storey not in found:
            try:
                found[storey] = core_rooms.regions(doc.ifc.storey_obstacles(storey, separators=True))
            except Exception:                           # noqa: BLE001
                found[storey] = []
        if int(index) < len(found[storey]) and found[storey][int(index)].geom_type == "Polygon":
            out[key] = (storey, found[storey][int(index)])
    return out


def _stairs(doc):
    """[(GlobalId, (x, y) its middle, {the storeys it serves})]: a stair serves the storey it leaves and the one it
    arrives at."""
    levels = [(g, float(z)) for g, _n, z in doc.storeys()]
    out = []
    for o in doc.objects.values():
        if getattr(o, "ifc_class", "") not in ("IfcStair", "IfcStairFlight") or getattr(o, "mesh", None) is None:
            continue
        bounds = o.mesh.bounds()
        if bounds is None:
            continue
        lo, hi = np.asarray(bounds[0], dtype=float), np.asarray(bounds[1], dtype=float)
        serves = {g for g, z in levels if abs(z - lo[2]) < 0.6 or abs(z - hi[2]) < 0.6}
        if serves:
            out.append((o.id, (float(lo[0] + hi[0]) / 2.0, float(lo[1] + hi[1]) / 2.0), serves))
    return out


def routes(doc):
    """{room GlobalId: Route} of the rooms that are inside (not a balcony, a courtyard)."""
    kept = _KEPT.get(doc)
    if kept is not Kept.MISS:
        return kept
    from ..verify import reader
    try:
        facts = reader.read(doc)
    except RuntimeError:                                    # (the IFC still being read)
        return {}
    out = _routes(doc, facts) if facts.rooms else {}
    return _KEPT.put(doc, out)


RULE = "distancia_saida"                    # the Verifier's measure of a way out's length
WAYS = ("uma", "varias")                    # a room with one way out (a dead end), with several


def ways(route):
    """"uma" (one way out: a dead end), "varias" (several) or "" (none found) — what the fire rules' table goes by."""
    if route is None or route.length is None:
        return ""
    return "varias" if route.exits >= 2 else "uma"


def limits(doc):
    """{room GlobalId: the longest way out the fire rules checked in this project allow it (m)} — by the rule of the
    Verifier's packs that measures it (its table by one or several ways out), for the rooms it is for (those in no
    dwelling: a common area, a shop, an office, a garage). {} when no such rule is checked."""
    from ..verify import project, reader
    try:
        settings = project.settings(doc)
        rule = next((r for r in project.active_rules(settings) if r.measure == RULE and r.subject == "room"), None)
        facts = reader.read(doc)
    except Exception:                                       # noqa: BLE001
        return {}
    if rule is None:
        return {}
    table = ((rule.limit or {}).get("max_table") or {}).get("values") or {}
    wants = rule.where or {}
    out = {}
    for g, route in routes(doc).items():
        most = table.get(ways(route))
        if most is None or (wants.get("in_dwelling") is False and g in facts.of_room):
            continue
        out[g] = float(most)
    return out


def _routes(doc, facts):
    from shapely.geometry import LineString, Point
    from shapely.prepared import prep
    from ..verify import dwellings as dw
    areas = _areas(doc, facts)
    prepared = {key: prep(poly.buffer(1e-6)) for key, (_s, poly) in areas.items()}
    nodes, within = [], {key: [] for key in areas}          # node: (x, y); within: area -> [node indices]
    edges = {}                                              # node index -> [(other, metres)]
    exits = {}                                              # node index -> (GlobalId, "door" | "stair", (x, y) its end)

    def add(point, key=None):
        nodes.append((float(point[0]), float(point[1])))
        if key is not None:
            within[key].append(len(nodes) - 1)
        return len(nodes) - 1

    def join(a, b, metres=None):
        metres = math.dist(nodes[a], nodes[b]) if metres is None else metres
        edges.setdefault(a, []).append((b, metres))
        edges.setdefault(b, []).append((a, metres))

    sides = facts.sides or dw.door_sides(facts.rooms.values(), facts.doors)
    for door in facts.doors:                                # each door: a point just inside each of its sides
        a, b = sides.get(door.guid, (None, None))
        middle = np.asarray(door.middle, dtype=float)
        normal = np.asarray(door.normal, dtype=float)
        normal = normal / max(float(np.linalg.norm(normal)), 1e-9)
        made = []
        for key in (a, b):
            if key is None or key not in areas:
                continue
            poly = areas[key][1]
            found = next((middle + normal * d * s for d in STEPS for s in (1.0, -1.0)
                          if poly.contains(Point(*(middle + normal * d * s)))), None)
            if found is not None:
                made.append(add(found, key))
        if len(made) == 2:
            join(made[0], made[1])
        elif len(made) == 1 and (a is None or b is None):   # (its other side the outside: a way out)
            exits[made[0]] = (door.guid, "door", (float(middle[0]), float(middle[1])))
    with_door = {areas[key][0] for index in exits for key in areas if index in within[key]}
    for guid, middle, serves in _stairs(doc):               # the stairs: the way out of a storey with no door out
        for storey in serves - with_door:
            here = Point(*middle)
            best = min(((poly.distance(here), key) for key, (s, poly) in areas.items() if s == storey), default=None)
            if best is None or best[0] > STAIR_REACH:
                continue
            poly = areas[best[1]][1]
            at = middle if best[0] < 1e-9 else poly.exterior.interpolate(poly.exterior.project(here)).coords[0]
            exits[add(at, best[1])] = (guid, "stair", (float(at[0]), float(at[1])))
    starts = {}
    for key, (_storey, poly) in areas.items():              # within each room: what sees what
        bends, corners = _corners(poly)
        starts[key] = corners
        mine = within[key] + [add(p, key) for p in bends]
        covers = prepared[key].covers
        for i, a in enumerate(mine):
            for b in mine[i + 1:]:
                if nodes[a] != nodes[b] and covers(LineString([nodes[a], nodes[b]])):
                    join(a, b)
    # the shortest way from every point to a way out; and which ways out each point reaches
    far = [math.inf] * len(nodes)
    towards = [None] * len(nodes)
    queue = []
    for index, (_guid, _kind, end) in exits.items():
        far[index] = math.dist(nodes[index], end)
        heapq.heappush(queue, (far[index], index))
    while queue:
        metres, index = heapq.heappop(queue)
        if metres > far[index] + 1e-12:
            continue
        for other, step in edges.get(index, ()):
            if metres + step < far[other] - 1e-12:
                far[other], towards[other] = metres + step, index
                heapq.heappush(queue, (far[other], other))
    group = list(range(len(nodes)))

    def root(k):
        while group[k] != k:
            group[k] = group[group[k]]
            k = group[k]
        return k
    for a, others in edges.items():
        for b, _step in others:
            group[root(a)] = root(b)
    reached = {}
    for index, (guid, kind, _end) in exits.items():
        reached.setdefault(root(index), set()).add((guid, kind))
    out = {}
    for g, room in facts.rooms.items():
        if g not in areas or room.external:
            continue
        covers = prepared[g].covers
        best = None                                         # (metres, the corner, the node it walks to first)
        for corner in starts[g]:
            near = None
            for index in within[g]:
                if far[index] < math.inf and (nodes[index] == corner or covers(LineString([corner, nodes[index]]))):
                    metres = far[index] + math.dist(corner, nodes[index])
                    if near is None or metres < near[0]:
                        near = (metres, corner, index)
            if near is not None and (best is None or near[0] > best[0]):
                best = near
        if best is None:
            out[g] = Route(g, room.storey)
            continue
        metres, corner, index = best
        points = [corner]
        while index is not None:
            if nodes[index] != points[-1]:
                points.append(nodes[index])
            last, index = index, towards[index]
        guid, kind, end = exits[last]
        if end != points[-1]:
            points.append(end)
        ways_out = tuple(sorted(reached.get(root(last), ())))
        out[g] = Route(g, room.storey, points, round(metres, 2), guid, kind, len(ways_out), ways_out)
    return out
