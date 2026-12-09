"""(0.677) Where the pieces go (docs/ARQSYNTH_AUTOFURNISHING.md §7). Deterministic: the same room gives the same
arrangement — nothing is drawn by lot.

For each need of the room's programme, in the programme's order, the unit's possible places are listed (its back
against each straight side of the room: at the corners, in the middle, beside what is already there, and every
STEP), those that break something that must hold are dropped (scene.Scene.refuses, and the ways: Scene.cut), and
the best few are tried in turn — going back when a choice leaves no place for a need that comes after. Whole
arrangements are then scored, each criterion kept with its figure so the choice can be explained."""

import math
from dataclasses import dataclass, field

from . import flow as flows
from . import scene as scenes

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

OBJECTIVES = {                  # what each asks for most: the criteria's weights
    "balanced": {"circulation": 0.25, "free": 0.20, "places": 0.30, "windows": 0.10, "extras": 0.10, "wanted": 0.05},
    "circulation": {"circulation": 0.50, "free": 0.20, "places": 0.15, "windows": 0.05, "extras": 0.05,
                    "wanted": 0.05},
    "free": {"circulation": 0.20, "free": 0.50, "places": 0.15, "windows": 0.10, "extras": 0.0, "wanted": 0.05},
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


def place_score(scene, thing, side, width):
    """How good a place is for a unit, by what its programme prefers: (0…1, [(preference, value, weight)])."""
    why = []
    longest = max((s.length for s in scene.sides), default=1.0)
    for name, weight in thing.unit.prefs:
        value = 0.5
        if name == "not_door_wall" and side is not None:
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


def candidates(scene, need, unit, standing, tally=None):
    """The places a unit may stand among what is there, the best first: [Standing] — each with its place's score,
    the ways not yet looked at. `tally`: {reason: count} of what ruled the others out, added to."""
    x0, y0, x1, y1 = unit.extent(scene.library)
    width, depth = x1 - x0, y1 - y0
    out = []
    if unit.wall == "back":
        for side in scene.sides:
            angle = _angle_of(side.inward)
            for s in _positions(scene, side, width, standing):
                centre = side.p + side.along * (s + width / 2.0) + side.inward * (depth / 2.0)
                thing = scene.standing(unit, float(centre[0]), float(centre[1]), angle, need, side.index, s)
                why = scene.refuses(thing, standing)
                if why is not None:
                    if tally is not None:
                        tally[why] = tally.get(why, 0) + 1
                    continue
                gaps = dead_gaps(scene, thing, standing, width, depth)
                if gaps:
                    thing.soft.append((DEAD, "", float(gaps)))
                thing.score, thing.why = place_score(scene, thing, side, width)
                out.append(thing)
    else:
        bx0, by0, bx1, by1 = scene.floor.bounds
        longest = max(scene.sides, key=lambda s: s.length, default=None)
        base = math.degrees(math.atan2(longest.along[1], longest.along[0])) if longest is not None else 0.0
        nx, ny = int((bx1 - bx0) / STEP) + 1, int((by1 - by0) / STEP) + 1
        for angle in (base % 360.0, (base + 90.0) % 360.0):
            for i in range(nx + 1):
                for j in range(ny + 1):
                    thing = scene.standing(unit, bx0 + i * STEP, by0 + j * STEP, angle, need)
                    why = scene.refuses(thing, standing)
                    if why is not None:
                        if tally is not None:
                            tally[why] = tally.get(why, 0) + 1
                        continue
                    thing.score, thing.why = place_score(scene, thing, None, width)
                    c = scene.floor.centroid                # (free units: nearer the middle of the room first)
                    thing.score = max(thing.score - 0.3 * math.hypot(thing.x - c.x, thing.y - c.y) /
                                      scene.diagonal, 0.0)
                    out.append(thing)
    out.sort(key=lambda t: (-round(t.score, 6), t.side if t.side is not None else -1, round(t.along, 3),
                            round(t.x, 3), round(t.y, 3), t.angle))
    return out


def _beam(scene, found, standing, count, tally=None):
    """The best `count` of some places that leave every way open, no two of them close together on one side."""
    kept = []
    for thing in found:
        if any(k.side == thing.side and thing.side is not None and abs(k.along - thing.along) < APART or
               thing.side is None and math.hypot(k.x - thing.x, k.y - thing.y) < APART and k.angle == thing.angle
               for k in kept):
            continue
        why = scene.cut(standing + [thing])
        if why is not None:
            if tally is not None:
                tally[why] = tally.get(why, 0) + 1
            continue
        kept.append(thing)
        if len(kept) >= count:
            break
    return kept


def _met_by(scene, need):
    """What already in the room meets a need: an object of the need's category (its Standing), or None."""
    for s in scene.fixed:
        item = s.item
        obj = scene.library.get(item.piece) if item is not None and item.piece else None
        if obj is not None and obj.category == need.category:
            return s
    return None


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
        for unit in need.units:
            budget[0] -= 1
            for thing in _beam(scene, candidates(scene, need, unit, standing), standing, beam):
                go(i + 1, placed + [thing], skipped)
                if len(leaves) >= MOST_LEAVES or budget[0] <= 0:
                    return
            # the preferred alternative that leads somewhere: that one. (Tried and taken back, 0.677: going on to
            # the smaller ones whenever a recommended piece was left out — in rooms where the desk fits with no
            # wardrobe at all it gave 80 cm wardrobes and beds without their tables, for more free floor.)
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
    wanted = [share for s in placed for code, _l, share in s.soft if code != scenes.WINDOW]
    out.append(("wanted", 1.0 - min(sum(wanted) / max(len(placed), 1), 1.0), weights["wanted"],
                {"against": [(s.key, s.soft) for s in placed if s.soft]}))
    total = sum(w for _k, _v, w, _d in out)
    score = sum(v * w for _k, v, w, _d in out) / total if total > 0 else 0.0
    return round(score, 4), [(k, round(v, 3), w, d) for k, v, w, d in out], metrics


def _signature(placed):
    """What makes two arrangements different ones: a unit on another side of the room (or, a free one, elsewhere)
    — not the same one moved a little."""
    return tuple((s.key, s.side) if s.side is not None else (s.key, round(s.x / APART), round(s.y / APART))
                 for s in placed)


def why_not(scene, need, standing):
    """Why a need has no place among what stands: Missing — what ruled its places out, how many, and whether it
    would fit the room with only what the architect put there."""
    tally, tried = {}, 0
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
    budget = [MOST_NODES]
    leaves = []
    for relaxed in (False, True):
        for beam in BEAMS:
            leaves = _search(scene, needs, beam, relaxed, budget)
            if leaves:
                break
        if leaves:
            break
    result.tried = MOST_NODES - budget[0]
    if not leaves:
        return result
    # what the programme asks for comes before any score, then what it recommends: an arrangement is not better
    # for leaving the wardrobe out to keep the floor free (the optional pieces are the score's to weigh)
    for role in ("programme", "recommended"):
        most = max(sum(1 for n in needs if n.role == role and n not in skipped) for _p, skipped in leaves)
        leaves = [(p, s) for p, s in leaves if sum(1 for n in needs if n.role == role and n not in s) == most]
    rough = []
    for placed, skipped in leaves:
        score, criteria, metrics = _criteria(scene, placed, skipped, needs, objective, False)
        rough.append((score, placed, skipped))
    rough.sort(key=lambda r: (-r[0], _signature(r[1])))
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
    layouts.sort(key=lambda l: (-l.score, _signature(l.placed)))
    result.layouts = layouts[:keep]
    if result.layouts:
        best = result.layouts[0]
        standing = scene.fixed + best.placed
        for need in best.skipped:
            found = why_not(scene, need, standing)
            if found is not None:
                result.missing.append(found)
    return result
