"""(0.677) Where the pieces go (docs/ARQSYNTH_AUTOFURNISHING.md §7). Deterministic: the same room gives the same
arrangement — nothing is drawn by lot.

For each need of the room's programme, in the programme's order, the unit's possible places are listed (its back
against each straight side of the room: at the corners, in the middle, beside what is already there, and every
STEP), those that break something that must hold are dropped (scene.Scene.refuses, and the ways: Scene.cut), and
the best few are tried in turn — going back when a choice leaves no place for a need that comes after. Whole
arrangements are then scored, each criterion kept with its figure so the choice can be explained."""

import math
from dataclasses import dataclass, field

from . import envelopes
from . import flow as flows
from . import programs
from . import scene as scenes
from .envelopes import Envelope

STEP = 0.25                     # m: a unit tried every this much along a side
BEAMS = (3, 8, 24)              # places tried for each alternative of a need: few, then more when nothing is found
APART = 0.50                    # m: two places of a beam on one side are at least this far from each other
MOST_LEAVES = 40                # whole arrangements looked at
MOST_SCORED = 6                 # …and scored in full (their ways measured)
MOST_NODES = 400
KEEP = 3                        # arrangements given back
NEAR_CORNER = 0.60              # m: a unit this far from its side's end is no longer «in the corner»
WIDE = 1.20                     # m: a way this wide is as good as any wider
AGAINST = 0.25                  # what each thing that counts against a place takes off its score
DEAD = "dead"                   # a strip beside a unit too narrow to stand in
DEAD_AREA = 0.05                # m²: a strip smaller than this is a joint, not a strip
DEAD_SHARE = 0.5                # …and dead when more than this much of it is out of everyone's way
CLEAR_ROUND = 1.20              # m: a free-standing unit with this much floor all round it is as well placed as can be

OBJECTIVES = {                  # what each asks for most: the criteria's weights
    "balanced": {"circulation": 0.25, "free": 0.20, "places": 0.30, "windows": 0.10, "extras": 0.10, "wanted": 0.05,
                 "relations": 0.20},
    "circulation": {"circulation": 0.50, "free": 0.20, "places": 0.15, "windows": 0.05, "extras": 0.05,
                    "wanted": 0.05, "relations": 0.15},
    "free": {"circulation": 0.20, "free": 0.50, "places": 0.15, "windows": 0.10, "extras": 0.0, "wanted": 0.05,
             "relations": 0.15},
}
DEFAULT_OBJECTIVE = "balanced"


@dataclass
class Layout:
    placed: list                                    # [scene.Standing] the units, in the order they were placed
    score: float = 0.0
    criteria: list = field(default_factory=list)    # [(key, value 0…1, weight, {figures})]
    metrics: dict = field(default_factory=dict)     # throat, free_area, occupied_area, objects
    skipped: list = field(default_factory=list)     # [Need] not placed


@dataclass
class Missing:
    need: object
    reasons: dict                                   # {scene.REASONS code: how many places it ruled out}
    alone: bool                                     # whether it fits the room with nothing of the programme's in it
    tried: int = 0


@dataclass
class Result:
    layouts: list = field(default_factory=list)     # the best first
    missing: list = field(default_factory=list)     # [Missing] of the best
    satisfied: list = field(default_factory=list)   # [(Need, item key)] met by what is already in the room
    tried: int = 0                                  # places examined
    programme: object = None


def _angle_of(inward):
    """The angle (degrees) of a unit whose back is against a side: its back (+y) towards the wall."""
    return math.degrees(math.atan2(float(inward[0]), -float(inward[1]))) % 360.0


def _span(poly, origin, along):
    xs = [(x - origin[0]) * along[0] + (y - origin[1]) * along[1] for x, y in poly.exterior.coords]
    return min(xs), max(xs)


def _positions(scene, side, width, standing):
    """Where along a side a unit `width` wide is tried: its ends, its middle, every STEP, and against whatever
    stands or opens on that side (m from the side's start to the unit's near edge)."""
    room = side.length - width
    if room < -1e-6:
        return []
    found = {0.0, max(room, 0.0), max(room, 0.0) / 2.0}
    k = 1
    while k * STEP < room:
        found.add(k * STEP)
        k += 1
    near = []
    for s in standing:
        near += [b[0] for b in s.bodies]
    near += [p for p, _o in scene.swings] + [p for p, _o in scene.windows]
    for poly in near:
        if poly.is_empty or poly.geom_type != "Polygon":
            continue
        ys = [(x - side.p[0]) * side.inward[0] + (y - side.p[1]) * side.inward[1] for x, y in poly.exterior.coords]
        if min(ys) > 1.0:                               # (not on this side)
            continue
        t0, t1 = _span(poly, side.p, side.along)
        found.update((t1, t0 - width, (t0 + t1) / 2.0 - width / 2.0))
    return sorted({round(s, 3) for s in found if -1e-6 <= s <= room + 1e-6})


def _on_side(scene, side, points):
    """Whether one of these plan points is on a side (a door's, a window's middle)."""
    for x, y in points:
        t = (x - side.p[0]) * side.along[0] + (y - side.p[1]) * side.along[1]
        off = abs((x - side.p[0]) * side.inward[0] + (y - side.p[1]) * side.inward[1])
        if -0.05 <= t <= side.length + 0.05 and off < 0.30:
            return True
    return False


def _nearest(points, x, y):
    return min((math.hypot(px - x, py - y) for px, py in points), default=None)


def _sights(scene):
    """What is seen straight through each door, standing at it: a strip as wide as the door, across the room."""
    found = getattr(scene, "_sights", None)
    if found is None:
        from shapely.geometry import Polygon
        found = []
        for o in scene.room.doors():
            mid = ((o.a[0] + o.b[0]) / 2.0, (o.a[1] + o.b[1]) / 2.0)
            side = next((s for s in scene.sides if _on_side(scene, s, [mid])), None)
            if side is None:
                continue
            n = side.inward * scene.diagonal
            strip = Polygon([o.a, o.b, (o.b[0] + n[0], o.b[1] + n[1]), (o.a[0] + n[0], o.a[1] + n[1])])
            if strip.is_valid and strip.area > 1e-6:
                found.append(strip.intersection(scene.floor))
        scene._sights = found
    return found


def _wet(scene, standing):
    """The footprints of what has water among what stands (objects.WET): the fixtures a new one likes to be by."""
    from . import objects as objs
    out = []
    for s in standing:
        if s.unit is not None:
            out += [poly for (poly, _h, _l, _n), (_p, obj, _at, _a, _sz) in
                    zip(s.bodies, s.unit.places(scene.library, s.x, s.y, s.angle)) if obj.category in objs.WET]
        elif s.item is not None and s.item.piece:
            obj = scene.library.get(s.item.piece)
            if obj is not None and obj.category in objs.WET:
                out += [b[0] for b in s.bodies]
    return out


def place_score(scene, thing, side, width, standing=()):
    """How good a place is for a unit, by what its programme prefers: (0…1, [(preference, value, weight)])."""
    why = []
    longest = max((s.length for s in scene.sides), default=1.0)
    for name, weight in thing.unit.prefs:
        value = 0.5
        if name == "wet_wall" and side is not None:
            # (0.679) on the wall the other fixtures are on: 1; else the nearer to them the better, up to a half
            wet = _wet(scene, standing)
            if wet:
                from shapely.geometry import LineString
                wall = LineString([tuple(side.p[:2]), tuple(side.q[:2])])
                if any(poly.distance(wall) < 0.05 for poly in wet):
                    value = 1.0
                else:
                    near = min(poly.distance(thing.hull) for poly in wet)
                    value = 0.5 * (1.0 - min(near / (scene.diagonal * 0.6), 1.0))
        elif name == "out_of_sight":
            # (0.679) not what one sees through the open door: the share of it out of the door's sight
            sights = _sights(scene)
            if sights and thing.hull is not None and thing.hull.area > 1e-9:
                seen = max(thing.hull.intersection(strip).area for strip in sights)
                value = 1.0 - min(seen / thing.hull.area, 1.0)
        elif name == "not_door_wall" and side is not None:
            value = 0.0 if _on_side(scene, side, scene.doors) else 1.0
        elif name == "not_window_wall" and side is not None:
            value = 0.0 if _on_side(scene, side, scene.lights) else 1.0
        elif name in ("away_door", "near_door"):
            d = _nearest(scene.doors, thing.x, thing.y)
            if d is not None:
                value = min(d / (scene.diagonal * 0.6), 1.0)
                value = value if name == "away_door" else 1.0 - value
        elif name == "near_window":
            d = _nearest(scene.lights, thing.x, thing.y)
            if d is not None:
                value = 1.0 - min(d / (scene.diagonal * 0.6), 1.0)
        elif name == "centred" and side is not None:
            half = side.length / 2.0
            value = 1.0 - min(abs(thing.along + width / 2.0 - half) / max(half, 1e-6), 1.0)
        elif name == "corner" and side is not None:
            end = min(thing.along, side.length - width - thing.along)
            value = 1.0 - min(max(end, 0.0) / NEAR_CORNER, 1.0)
        elif name == "long_wall" and side is not None:
            value = side.length / longest
        why.append((name, round(value, 3), weight))
    total = sum(w for _n, _v, w in why)
    score = sum(v * w for _n, v, w in why) / total if total > 0 else 0.5
    against = sum(share for _code, _label, share in thing.soft)
    return max(score - AGAINST * against, 0.0), why


def dead_gaps(scene, thing, standing, width, depth):
    """The strips left beside a unit that nobody can stand in — narrower than a person, between it and a wall or
    another thing: how many of its two sides have one (0, 1, 2). Where it is used from is never one (it is as wide
    as the use asks, and free)."""
    if thing.hull is None:
        return 0
    from .room import rectangle
    reach = scene.profile.passage
    free = scene.free(standing + [thing])
    swept = None
    dead = 0
    for x0, x1 in ((-width / 2.0 - reach, -width / 2.0), (width / 2.0, width / 2.0 + reach)):
        strip = rectangle(thing.x, thing.y, thing.angle, x0, -depth / 2.0, x1, depth / 2.0).intersection(free)
        if strip.is_empty or strip.area < DEAD_AREA:
            continue
        if swept is None:
            from shapely.ops import unary_union
            swept = unary_union(flows.Flow(free, reach).parts)
        lost = strip.difference(swept).area             # (what of it no person passing ever stands on)
        if lost > DEAD_AREA and lost > DEAD_SHARE * strip.area:
            dead += 1
    return dead


def _front(angle):
    """The way a piece turned `angle` degrees faces (its front is its −y), and its own x."""
    a = math.radians(angle)
    return (math.sin(a), -math.cos(a)), (math.cos(a), math.sin(a))


def anchor_of(scene, standing, category):
    """(0.678) The piece of a category among what stands — the one a relation is to: (x, y, angle, width, depth,
    the hull of the unit it is part of), or None."""
    for s in standing:
        if s.unit is not None:
            for _part, obj, (px, py), angle, (w, d, _h) in s.unit.places(scene.library, s.x, s.y, s.angle):
                if obj.category == category:
                    return (px, py, angle, w, d, s.hull)
        elif s.item is not None and s.item.piece and s.item.size is not None:
            obj = scene.library.get(s.item.piece)
            if obj is not None and obj.category == category:
                return (s.item.x, s.item.y, s.item.angle, s.item.size[0], s.item.size[1], s.hull)
    return None


def _facing(scene, relation, anchor, thing, width, depth):
    """Whether a thing stands in front of the piece it is to face, turned to it: (how well 0…1, the strip between
    them — to be kept clear), or None."""
    from shapely.geometry import MultiPoint
    ax, ay, a_angle, _aw, ad, hull = anchor
    f, x_dir = _front(a_angle)
    g, tx_dir = _front(thing.angle)
    if f[0] * g[0] + f[1] * g[1] > -math.cos(math.radians(programs.VIEW_TURN)):
        return None                                     # (not turned to it)
    c = (ax + f[0] * ad / 2.0, ay + f[1] * ad / 2.0)                    # (the middle of the other's front)
    t = (thing.x + g[0] * depth / 2.0, thing.y + g[1] * depth / 2.0)   # (…and of its own)
    v = (t[0] - c[0], t[1] - c[1])
    along = v[0] * f[0] + v[1] * f[1]
    aside = v[0] * x_dir[0] + v[1] * x_dir[1]
    if not relation.least - 1e-6 <= along <= relation.most + 1e-6 or abs(aside) > relation.off + 1e-6:
        return None
    # the strip between them, from what stands in front of the other (its coffee table) to this one
    parts = [] if hull is None else [hull] if hull.geom_type == "Polygon" else list(getattr(hull, "geoms", ()))
    reach = max(((px - ax) * f[0] + (py - ay) * f[1] for part in parts for px, py in part.exterior.coords),
                default=ad / 2.0)
    start = min(max(reach - ad / 2.0, 0.0) + 0.02, along)
    half = min(programs.VIEW_WIDTH, width) / 2.0
    near = (c[0] + f[0] * start, c[1] + f[1] * start)
    strip = MultiPoint([(near[0] - x_dir[0] * half, near[1] - x_dir[1] * half),
                        (near[0] + x_dir[0] * half, near[1] + x_dir[1] * half),
                        (t[0] - tx_dir[0] * half, t[1] - tx_dir[1] * half),
                        (t[0] + tx_dir[0] * half, t[1] + tx_dir[1] * half)]).convex_hull
    centred = 1.0 - abs(aside) / max(relation.off, 1e-6)
    far = 1.0 - min(abs(along - programs.VIEW_BEST) / max(relation.most - relation.least, 1e-6), 1.0)
    return 0.7 * centred + 0.3 * far, (strip if strip.geom_type == "Polygon" and strip.area > 1e-3 else None)


def _related(scene, need, thing, standing, width, depth):
    """A thing against its need's "facing" relations: None — it will not do —, or how well it does (0…1; 1.0 with
    no relation to anything in the room). The strip to keep clear is added to what the thing needs round it."""
    score = 1.0
    for relation in getattr(need, "relations", ()) or ():
        if relation.kind != "facing":
            continue
        anchor = anchor_of(scene, standing, relation.category)
        if anchor is None:
            continue
        found = _facing(scene, relation, anchor, thing, width, depth)
        if found is None:
            return None
        score = min(score, found[0])
        if found[1] is not None:
            thing.around.append((Envelope(envelopes.USE, "front", 0.0, label="ver"), found[1], "ver"))
    return score


def _refused(scene, need, thing, standing, width, depth, tally):
    """The one gate of a place tried: False — it may stand there (its relation's score in thing.score) —, else
    True, the reason counted."""
    related = _related(scene, need, thing, standing, width, depth)
    why = scenes.RELATION if related is None else scene.refuses(thing, standing)
    if why is not None:
        if tally is not None:
            tally[why] = tally.get(why, 0) + 1
        return True
    thing.score = related
    return False


def candidates(scene, need, unit, standing, tally=None):
    """The places a unit may stand among what is there, the best first: [Standing] — each with its place's score,
    the ways not yet looked at. `tally`: {reason: count} of what ruled the others out, added to."""
    x0, y0, x1, y1 = unit.extent(scene.library)
    width, depth = x1 - x0, y1 - y0
    out = []
    if unit.at is not None:                             # (0.680) made for one place of this room: tried there
        x, y, angle, side, along = unit.at
        thing = scene.standing(unit, x, y, angle, need, side, along)
        if _refused(scene, need, thing, standing, width, depth, tally):
            return []
        thing.why = list(unit.why)
        thing.score = max((unit.merit if unit.merit is not None else thing.score)
                          - AGAINST * sum(share for _c, _l, share in thing.soft), 0.0)
        return [thing]
    spots = [(relation, anchor_of(scene, standing, relation.category))
             for relation in getattr(need, "relations", ()) or () if relation.kind == "at"]
    spots = [(relation, anchor) for relation, anchor in spots if anchor is not None]
    facing = any(r.kind == "facing" and anchor_of(scene, standing, r.category) is not None
                 for r in getattr(need, "relations", ()) or ())
    # (0.679) a WC's clearances at its sides are strips nobody stands in by design: not counted against its place
    fixture = any(e.kind == envelopes.ACCESS and e.side in ("left", "right")
                  for p in unit.parts if scene.library.get(p.obj) is not None
                  for e in scene.library.get(p.obj).envelopes(p.mode))
    if spots:                                           # (0.678) by another piece: only at its spots
        for relation, (ax, ay, a_angle, _aw, _ad, _hull) in spots:
            c, s = math.cos(math.radians(a_angle)), math.sin(math.radians(a_angle))
            for k, (dx, dy, turn) in enumerate(relation.spots):
                thing = scene.standing(unit, ax + dx * c - dy * s, ay + dx * s + dy * c, (a_angle + turn) % 360.0,
                                       need)
                if _refused(scene, need, thing, standing, width, depth, tally):
                    continue
                thing.score, thing.why = 1.0 - 0.05 * k, [("at", 1.0, 1.0)]
                thing.score = max(thing.score - AGAINST * sum(share for _c, _l, share in thing.soft), 0.0)
                out.append(thing)
    elif unit.wall == "back":
        for side in scene.sides:
            angle = _angle_of(side.inward)
            for s in _positions(scene, side, width, standing):
                centre = side.p + side.along * (s + width / 2.0) + side.inward * (depth / 2.0)
                thing = scene.standing(unit, float(centre[0]), float(centre[1]), angle, need, side.index, s)
                if _refused(scene, need, thing, standing, width, depth, tally):
                    continue
                related = thing.score
                gaps = 0 if fixture else dead_gaps(scene, thing, standing, width, depth)
                if gaps:
                    thing.soft.append((DEAD, "", float(gaps)))
                thing.score, thing.why = place_score(scene, thing, side, width, standing)
                if facing:                              # (where its relation puts it counts most)
                    thing.score = 0.3 * thing.score + 0.7 * related
                    thing.why = thing.why + [("facing", round(related, 3), 0.7)]
                out.append(thing)
    else:
        # a unit that stands free (a dining table with its chairs): tried on a grid, square to the room's longest
        # side and across it; the best place is the middle of the largest room left — the most floor all round
        from shapely.geometry import Point
        from shapely.prepared import prep
        from .room import rectangle
        bx0, by0, bx1, by1 = scene.floor.bounds
        longest = max(scene.sides, key=lambda s: s.length, default=None)
        base = math.degrees(math.atan2(longest.along[1], longest.along[0])) if longest is not None else 0.0
        middle_of = scene.floor.centroid                    # (the grid goes through the middle of the room)
        ox = middle_of.x - math.ceil((middle_of.x - bx0) / STEP) * STEP
        oy = middle_of.y - math.ceil((middle_of.y - by0) / STEP) * STEP
        nx, ny = int((bx1 - ox) / STEP) + 1, int((by1 - oy) / STEP) + 1
        free = scene.free(standing)
        room_left = prep(free)
        edge = free.boundary
        for angle in (base % 360.0, (base + 90.0) % 360.0):
            for i in range(nx + 1):
                for j in range(ny + 1):
                    x, y = ox + i * STEP, oy + j * STEP
                    box = rectangle(x, y, angle, x0, y0, x1, y1)
                    if not room_left.contains(box):         # (through a wall or over something: not looked at)
                        if tally is not None:
                            code = scenes.OUTSIDE if not scene.inside.contains(box) else scenes.COLLIDES
                            tally[code] = tally.get(code, 0) + 1
                        continue
                    thing = scene.standing(unit, x, y, angle, need)
                    if _refused(scene, need, thing, standing, width, depth, tally):
                        continue
                    liked, thing.why = place_score(scene, thing, None, width)
                    round_it = min(edge.distance(box) / CLEAR_ROUND, 1.0)
                    middle = min(edge.distance(Point(x, y)) / max(scene.diagonal / 4.0, 1e-6), 1.0)
                    thing.why = thing.why + [("clear_round", round(round_it, 3), 0.4), ("middle", round(middle, 3), 0.4)]
                    thing.score = max(0.2 * liked + 0.4 * round_it + 0.4 * middle, 0.0)
                    out.append(thing)
    out.sort(key=lambda t: (-round(t.score, 6), t.side if t.side is not None else -1, round(t.along, 3),
                            round(t.x, 3), round(t.y, 3), t.angle))
    return out


def _beam(scene, found, standing, count, tally=None):
    """The best `count` of some places that leave every way open, no two of them close together on one side.
    (0.678) The best place of each side of the room first, then the next best ones: with three places to try, a
    sofa is tried against three walls — not three times against the one it likes most (the TV that must face it
    may only have its wall on another)."""
    kept, later, sides = [], [], set()

    def take(thing):
        if any(k.side == thing.side and thing.side is not None and abs(k.along - thing.along) < APART or
               thing.side is None and math.hypot(k.x - thing.x, k.y - thing.y) < APART and k.angle == thing.angle
               for k in kept):
            return
        why = scene.cut(standing + [thing])
        if why is not None:
            if tally is not None:
                tally[why] = tally.get(why, 0) + 1
            return
        kept.append(thing)
        sides.add(thing.side)

    for thing in found:
        if len(kept) >= count:
            break
        if count > 1 and thing.side is not None and thing.side in sides:
            later.append(thing)
        else:
            take(thing)
    for thing in later:
        if len(kept) >= count:
            break
        take(thing)
    kept.sort(key=lambda t: -round(t.score, 6))         # (stable: the best first, as they were found)
    return kept


def _fitted(scene, need):
    """(0.680) A need whose alternatives are made for each room (a kitchen's bench, kitchen.py), with those of
    this one; any other need, as it is."""
    if getattr(need, "fit", "") == "kitchen":
        import dataclasses
        from . import kitchen
        return dataclasses.replace(need, units=tuple(kitchen.units(scene, need)))
    return need


def _met_by(scene, need):
    """What already in the room meets a need: an object of the need's category (its Standing) — or (0.682) a piece
    the program placed for that need in this room and the architect locked: its whole unit stays as it is (a bed
    with its bedside tables, a kitchen's bench), whichever of its pieces has the lock —, or None."""
    for s in scene.fixed:
        item = s.item
        obj = scene.library.get(item.piece) if item is not None and item.piece else None
        if obj is not None and obj.category == need.category:
            return s
    for s in scene.fixed:
        item = s.item
        if item is not None and item.locked and locked_for(item, scene.room.key) == need.slot:
            return s
    return None


def locked_for(item, room_key):
    """(0.682) The need of the programme a locked piece was placed for in this room ("" none: not locked, placed by
    hand, or the program's of another room)."""
    made = item.auto or {}
    return str(made.get("need") or "") if item.locked and made.get("room") == room_key else ""


def _search(scene, needs, beam, relaxed, budget):
    """Whole arrangements of the needs, in the order they are found: [(placed [Standing], skipped [Need])]."""
    leaves = []

    def go(i, placed, skipped):
        if len(leaves) >= MOST_LEAVES or budget[0] <= 0:
            return
        if i == len(needs):
            leaves.append((list(placed), list(skipped)))
            return
        need = needs[i]
        before = len(leaves)
        standing = scene.fixed + placed
        # (0.678) what the programme asks for is tried in several places; what it recommends in two; an optional
        # piece in its best place only — the arrangements differ by where the main pieces are, not the plant
        wide = beam if need.role == "programme" else min(beam, 2) if need.role == "recommended" else 1
        fitted, led, tier = bool(need.fit), 0, None
        for unit in need.units:
            if tier is not None and unit.tier != tier:  # (0.681: …and no lesser one beside those that do)
                break
            budget[0] -= 1
            here = len(leaves)
            for thing in _beam(scene, candidates(scene, need, unit, standing), standing, wide):
                go(i + 1, placed + [thing], skipped)
                if len(leaves) >= MOST_LEAVES or budget[0] <= 0:
                    return
            # the preferred alternative that leads somewhere: that one. (Tried and taken back, 0.677: going on to
            # the smaller ones whenever a recommended piece was left out — in rooms where the desk fits with no
            # wardrobe at all it gave 80 cm wardrobes and beds without their tables, for more free floor.)
            if len(leaves) > before and not fitted:
                return
            # (0.681) the units of a need made for the room are places of the one thing — a kitchen's bench on this
            # wall, on that one, round a corner —, not smaller things: as many as a beam, of those as whole
            if len(leaves) > here:
                led, tier = led + 1, unit.tier
                if led >= wide:
                    return
        if len(leaves) > before:
            return
        if need.role != "programme" or relaxed:         # (it has no place here: the arrangement without it)
            go(i + 1, placed, skipped + [need])

    go(0, [], [])
    return leaves


def _criteria(scene, placed, skipped, needs, objective, full):
    weights = OBJECTIVES.get(objective, OBJECTIVES[DEFAULT_OBJECTIVE])
    standing = scene.fixed + placed
    free = scene.free(standing)
    flow = flows.Flow(free, scene.profile.passage)
    area = scene.room.area
    occupied = area - float(free.area)
    out, metrics = [], {"free_area": round(float(free.area), 2), "occupied_area": round(occupied, 2),
                        "objects": sum(len(s.bodies) for s in placed), "walk_area": round(flow.largest(), 2)}
    throat = scene.throat(standing) if full else None
    if throat is not None:
        metrics["throat"] = throat
        lo = scene.profile.passage
        out.append(("circulation", min(max((throat - lo) / max(WIDE - lo, 1e-6), 0.0), 1.0),
                    weights["circulation"], {"throat": throat, "passage": lo}))
    else:
        out.append(("circulation", 0.5, weights["circulation"], {}))
    out.append(("free", min(flow.largest() / max(area, 1e-6), 1.0), weights["free"],
                {"walk_area": round(flow.largest(), 2), "area": round(area, 2)}))
    if placed:
        out.append(("places", sum(s.score for s in placed) / len(placed), weights["places"],
                    {"why": [(s.key, s.why) for s in placed]}))
    low = sum(1 for s in placed for code, _l, _share in s.soft if code == scenes.WINDOW)
    windows = len(scene.windows)
    out.append(("windows", 1.0 - min(low / windows, 1.0) if windows else 1.0, weights["windows"],
                {"low_in_front": low, "windows": windows}))
    extras = [n for n in needs if n.role != "programme"]
    if extras:
        got = sum(1 for n in extras if n not in skipped)
        out.append(("extras", got / len(extras), weights["extras"], {"placed": got, "of": len(extras)}))
    related = [(s.key, value) for s in placed for name, value, _w in s.why if name == "facing"]
    if related:                                         # (0.678) how squarely what faces another piece faces it
        out.append(("relations", sum(v for _k, v in related) / len(related), weights.get("relations", 0.0),
                    {"facing": related}))
    wanted = [share for s in placed for code, _l, share in s.soft if code != scenes.WINDOW]
    out.append(("wanted", 1.0 - min(sum(wanted) / max(len(placed), 1), 1.0), weights["wanted"],
                {"against": [(s.key, s.soft) for s in placed if s.soft]}))
    total = sum(w for _k, _v, w, _d in out)
    score = sum(v * w for _k, v, w, _d in out) / total if total > 0 else 0.0
    return round(score, 4), [(k, round(v, 3), w, d) for k, v, w, d in out], metrics


def _signature(placed):
    """What makes two arrangements different ones: a unit on another side of the room (or, a free one, elsewhere)
    — not the same one moved a little."""
    return tuple((s.key, s.unit.tag) if getattr(s.unit, "tag", "")      # (0.681: a bench made for the room: which)
                 else (s.key, s.side) if s.side is not None else (s.key, round(s.x / APART), round(s.y / APART))
                 for s in placed)


def signature(placed):
    """(0.681) An arrangement's signature as text: what a room keeps of the one the architect chose."""
    return ";".join(":".join(str(v) for v in part) for part in _signature(placed))


def missing_of(scene, layout):
    """(0.681) Why each need an arrangement leaves out has no place in it: [Missing]."""
    standing = scene.fixed + layout.placed
    return [m for m in (why_not(scene, need, standing) for need in layout.skipped) if m is not None]


def why_not(scene, need, standing):
    """Why a need has no place among what stands: Missing — what ruled its places out, how many, and whether it
    would fit the room with only what the architect put there."""
    tally, tried = {}, 0
    if not need.units and getattr(need, "fit", ""):     # (0.680) made for the room, and none could be
        tally = dict(scene.fit_tally.get(need.slot) or {})
        return Missing(need, tally, False, sum(tally.values()))
    for unit in need.units:
        found = candidates(scene, need, unit, standing, tally)
        tried += len(found) + 0
        kept = _beam(scene, found, standing, 1, tally)
        if kept:
            return None
    alone = False
    for unit in need.units:
        if _beam(scene, candidates(scene, need, unit, scene.fixed), scene.fixed, 1):
            alone = True
            break
    return Missing(need, tally, alone, sum(tally.values()))


def arrange(scene, programme, objective=DEFAULT_OBJECTIVE, keep=KEEP):
    """The room of a Scene furnished with a programme: Result — its best arrangements (the best first, different
    from each other), each scored and explained; what of the programme has no place, and why; what was already
    there. With what the programme asks for not all fitting, the arrangement with the most of it."""
    result = Result(programme=programme)
    needs = []
    for need in programme.needs:
        there = _met_by(scene, need)
        if there is not None:
            result.satisfied.append((need, there.key))
        elif not (objective == "free" and need.role == "optional"):
            needs.append(need)
    order = {role: k for k, role in enumerate(("programme", "recommended", "optional"))}
    needs.sort(key=lambda n: order.get(n.role, 9))      # (stable: the programme's own order within a role)
    needs = [_fitted(scene, need) for need in needs]    # (0.680) a kitchen's bench: made for this room
    # (0.678) what faces another piece is placed right after it, whatever its role: the strip between a sofa and
    # its TV is taken before the dining table looks for the middle of the room. (Going back still gives the table
    # its place when the TV would leave it none: a piece not of the programme is left out on that branch.)
    for need in [n for n in needs if any(r.kind == "facing" for r in n.relations)]:
        to = {r.category for r in need.relations if r.kind == "facing"}
        first = next((k for k, n in enumerate(needs) if n.category in to), None)
        if first is not None and needs.index(need) > first + 1:
            needs.remove(need)
            needs.insert(first + 1, need)
    budget = [MOST_NODES]
    leaves = []
    for beam in BEAMS:
        leaves = _search(scene, needs, beam, False, budget)
        if leaves:
            break
    result.tried = MOST_NODES - budget[0]
    if not leaves:
        # (0.679) what the programme asks for does not all fit: the arrangement with the most of it, and of two
        # with as much, the one that keeps what comes first in the programme (the WC before the washbasin) — the
        # needs left out one at a time from the last, then two… each time with every alternative of the others
        # (a bath that leaves no room for the WC gives way to a shower before the WC is given up)
        from itertools import combinations
        asked = [k for k, n in enumerate(needs) if n.role == "programme"]
        for count in range(1, len(asked) + 1):
            for out in sorted(combinations(asked, count), key=lambda c: tuple(-k for k in reversed(c))):
                budget = [MOST_NODES // 2]
                kept = [n for k, n in enumerate(needs) if k not in out]
                for beam in BEAMS[:2]:
                    leaves = _search(scene, kept, beam, False, budget)
                    if leaves:
                        break
                result.tried += MOST_NODES // 2 - budget[0]
                if leaves:
                    left = [needs[k] for k in out]
                    leaves = [(placed, left + skipped) for placed, skipped in leaves]
                    break
            if leaves:
                break
    if not leaves:
        return result
    # what the programme asks for comes before any score, then what it recommends: an arrangement is not better
    # for leaving the wardrobe out to keep the floor free (the optional pieces are the score's to weigh)
    for role in ("programme", "recommended"):
        most = max(sum(1 for n in needs if n.role == role and n not in skipped) for _p, skipped in leaves)
        leaves = [(p, s) for p, s in leaves if sum(1 for n in needs if n.role == role and n not in s) == most]

    # (0.679) …and of what the programme asks for, the preferred alternative of each, in the programme's order: a
    # washbasin where one fits with the WC somewhere else, not a hand basin for the WC's first place
    def rank(placed):
        by = {id(s.need): s.unit for s in placed}
        return tuple((by[id(n)].tier if id(n) in by else 99) if n.fit      # (0.681: of a bench, how whole it is)
                     else next((k for k, u in enumerate(n.units) if u is by.get(id(n))), len(n.units))
                     for n in needs if n.role == "programme")
    first = min(rank(p) for p, _s in leaves)
    leaves = [(p, s) for p, s in leaves if rank(p) == first]

    # (0.681) …and a bench made for the room by its own merit first (the sink under the window, the work triangle):
    # the arrangement with the best bench is the one given, those with the next ones are its alternatives
    def made(placed):
        by = {id(s.need): s.unit for s in placed}
        return tuple(next((k for k, u in enumerate(n.units) if u is by.get(id(n))), len(n.units))
                     for n in needs if n.fit)
    rough = []
    for placed, skipped in leaves:
        score, criteria, metrics = _criteria(scene, placed, skipped, needs, objective, False)
        rough.append((score, placed, skipped))
    rough.sort(key=lambda r: (made(r[1]), -r[0], _signature(r[1])))
    seen, layouts = set(), []
    for _score, placed, skipped in rough:
        sig = _signature(placed)
        if sig in seen:
            continue
        seen.add(sig)
        score, criteria, metrics = _criteria(scene, placed, skipped, needs, objective, True)
        layouts.append(Layout(placed, score, criteria, metrics, skipped))
        if len(layouts) >= MOST_SCORED:
            break
    layouts.sort(key=lambda l: (made(l.placed), -l.score, _signature(l.placed)))
    result.layouts = layouts[:keep]
    if result.layouts:
        best = result.layouts[0]
        standing = scene.fixed + best.placed
        for need in best.skipped:
            found = why_not(scene, need, standing)
            if found is not None:
                result.missing.append(found)
    return result
