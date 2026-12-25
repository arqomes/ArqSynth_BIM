"""(0.746) The technical zones (docs/ARQSYNTH_AUTOMEP.md §7-T; the request's §11 and §13): a part of the building the
architect says something of for its installations — a courette, the void over a ceiling, a technical wall, a garden not to be
dug —, as an outline between two heights, with one rule and the networks it is for.

What a rule does to a network's way is said in the money the router already counts in (core/mep/routes: metres of pipe):

    allowed      the program's own reluctance (the middle of a room, a bedroom, a stair) is lifted in it
    preferred    the same, and every metre out of it costs PREFER more — on the storeys that have one for that network
    conditioned  a metre in it costs CONDITIONED more: only when the way round is longer than that; and it is always told
    forbidden    no pipe goes in
    reserved     preferred for the networks it is for, forbidden to the others
    must         the pipe that brings the network in goes through it

A courette (SHAFTS) gives upright pipes their place besides: a slot each, apart from one another, so that the first network
made does not take the room of the next. Nothing here changes the building; nothing here is a rule of law."""

import math
from dataclasses import dataclass, field, replace

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from . import routes as rt

RULES = ("preferred", "allowed", "conditioned", "forbidden", "reserved", "must")
SPANS = ("storey", "ceiling", "all", "ground", "own")
# what it is -> (the rule it starts with, how high it goes)
KINDS = {"shaft": ("preferred", "all"), "ceiling": ("preferred", "ceiling"), "wall": ("preferred", "storey"), "floor": ("preferred", "own"),
         "corridor": ("preferred", "ceiling"), "stairs": ("conditioned", "storey"), "plant": ("allowed", "storey"), "gallery": ("preferred", "storey"),
         "outside": ("allowed", "ground"), "access": ("conditioned", "own"), "fire": ("conditioned", "storey"), "protected": ("forbidden", "storey"),
         "via": ("must", "storey"), "other": ("conditioned", "storey")}
SHAFTS = ("shaft",)                 # what gives upright pipes a slot
GROUPS = ("water", "drains", "rain", "gas", "power", "telecom", "air")
GROUP_OF = {"cold": "water", "hot": "water", "sewage": "drains", "waste": "drains", "rain": "rain", "reuse": "rain", "gas": "gas",
            "power": "power", "telecom": "telecom", "refrigerant_liquid": "air", "refrigerant_gas": "air", "condensate": "air", "supply_air": "air",
            "return_air": "air", "exhaust": "air", "fresh_air": "air"}
APART = ("gas",)                    # never with the others in a closed courette unless it is said so
# m of pipe, all TO CONFIRM
PREFER = 1.5                        # a metre out of the preferred zones of its storey
CONDITIONED = 12.0                  # a metre in a conditioned one: about a load-bearing wall
UPRIGHT = 8.0                       # an upright pipe in a conditioned one
IN_ZONE = -3.0                      # …and in a preferred one that is no courette (a technical wall)
SHAFT_WORTH = 8.0                   # a stack goes to the courette when its branches are worth no more than this over the room's own corner
SHAFT_FAR = 6.0                     # m: from a courette to the rooms it serves, at the most
SHAFT_BY = 3.0                      # m: a stack so near a courette and out of it is told
SLOT_DRAIN, SLOT_WATER = 0.08, 0.05     # m: an upright pipe's axis from the courette's inner faces
GAPS = {("drains", "drains"): 0.20, ("drains", "water"): 0.15, ("water", "water"): 0.10}        # …and from each other
STEP = 0.025                        # m between two places looked at in it
LEAST = 0.02                        # m: a pipe in a zone for less than this is not in it
TOUCH = 0.01                        # m of height
CEILING, CEILING_LEAST = 2.30, 0.50     # m: the void over a ceiling starts so high, or so much under the next storey
GROUND_DOWN, GROUND_TOP = 2.00, 0.05    # m under the floor: what «in the ground» goes down to, and starts at
OVER_ROOF = 1.00                    # m: a zone of every storey goes this much over the last one


@dataclass(frozen=True)
class Zone:
    id: str
    name: str
    kind: str
    rule: str
    outline: tuple                      # ((x, y), …)
    low: float                          # z
    high: float
    groups: frozenset = frozenset()     # the networks it is for (none: all of them)
    storey: str = ""                    # the storey it was drawn on
    span: str = "storey"
    source: str = "drawn"               # "drawn" | "proposed" (by the program, nobody changed it) | "room" (a room called so)
    own: tuple = (0.0, 0.0)             # the heights over its storey said by hand (span "own")
    memo: dict = field(default_factory=dict, compare=False, hash=False, repr=False)     # (its polygon, once made)

    @property
    def polygon(self):
        if "polygon" not in self.memo:
            poly = Polygon(self.outline) if len(self.outline) > 2 else Polygon()
            self.memo["polygon"] = poly if poly.is_valid else poly.buffer(0)
        return self.memo["polygon"]

    @property
    def shaft(self):
        return self.kind in SHAFTS and self.rule in ("preferred", "reserved", "allowed")

    def takes(self, group):
        """Whether it is for this network: in a courette the gas only when it is named."""
        return group in self.groups if self.groups or (self.kind in SHAFTS and group in APART) else True

    def rule_for(self, group):
        """What it is for a network: RULES but "reserved", or None: it says nothing of it."""
        if self.rule == "reserved":
            return "preferred" if group in self.groups else "forbidden"
        if self.takes(group):
            return self.rule
        # (a courette for some networks: the others are not to go down in it, though nobody forbade them)
        return "conditioned" if self.kind in SHAFTS and self.rule == "preferred" else None

    def between(self, z0, z1):
        """Whether it is, somewhere, between two heights."""
        return self.low < z1 - TOUCH and self.high > z0 + TOUCH


def band(span, level, height, lowest, top, own=(0.0, 0.0)):
    """(low, high) of a zone drawn on a storey at `level`, `height` m to the next: lowest, top: the first storey's level and the last one's
    ceiling; own: its two heights over the storey."""
    if span == "ceiling":
        return level + min(CEILING, max(height - CEILING_LEAST, 0.0)), level + height
    if span == "all":
        return lowest - GROUND_DOWN, top + OVER_ROOF
    if span == "ground":                                    # (under the lowest storey, whichever it was drawn on)
        return lowest - GROUND_DOWN, lowest - GROUND_TOP
    if span == "own":
        low, high = sorted((float(own[0]), float(own[1])))
        return level + low, level + (high if high - low > TOUCH else low + 0.10)
    return level, level + height


# ---------------------------------------------------------------- the ways

def _all_round(polygons, more=60.0):
    x0, y0, x1, y1 = unary_union(polygons).bounds
    return box(x0 - more, y0 - more, x1 + more, y1 + more)


def extra(zones, group, z0, z1):
    """([(polygon, m of pipe a metre in it costs more)], [the preferred polygons]) for this network between two heights."""
    more, liked = [], []
    for z in zones:
        if not z.between(z0, z1) or z.polygon.is_empty:
            continue
        rule = z.rule_for(group)
        if rule == "forbidden":
            more.append((z.polygon, rt.FORBIDDEN))
        elif rule == "conditioned":
            more.append((z.polygon, CONDITIONED))
        elif rule == "preferred" and z.kind not in SHAFTS:      # (a courette is gone up in, not along)
            liked.append(z.polygon)
    if liked:
        more.append((_all_round(liked).difference(unary_union(liked)), PREFER))
    return more, liked


def priced(storey, zones, group, z0, z1):
    """What a run of this network finds between two heights (rt.Storey) with the zones there: `storey` itself when none says anything of it."""
    more, liked = extra(zones, group, z0, z1)
    lines = [p for polygon in liked for p in _good_lines(polygon, storey.angle)]
    return replace(storey, zones=list(storey.zones) + more, lines=list(storey.lines) + lines) if more else storey


def shut(zones, group, z0, z1):
    """The plan (shapely) nothing of this network may be in between two heights."""
    return unary_union([z.polygon for z in zones if z.between(z0, z1) and z.rule_for(group) == "forbidden"])


def no_gear(zones, group, z0, z1):
    """[polygon] a tank, a pump or a gas cabinet of this network is not stood in: the forbidden zones and what is to be left clear."""
    return [z.polygon for z in zones if z.between(z0, z1) and (z.rule_for(group) == "forbidden" or z.kind == "access")]


def clear_of(places, polygon):
    """Of entries.places', those whose way into the building does not cross this plan (shapely) — all of them, when every one does: what is drawn
    there is told."""
    if polygon is None or polygon.is_empty:
        return places
    return [p for p in places if not LineString([p["outside"], p["inside"]]).intersects(polygon)] or places


def _good_lines(polygon, angle):
    """Points whose square lines are good to run along in a zone: its middle and, when it is wide, near its sides."""
    x0, y0, x1, y1 = shapely.transform(polygon, lambda c: rt._turn(c, angle)).bounds
    turned = [((x0 + x1) / 2, (y0 + y1) / 2)]
    if min(x1 - x0, y1 - y0) > 0.30:
        turned += [(x0 + 0.12, y0 + 0.12), (x1 - 0.12, y1 - 0.12)]
    return [tuple(map(float, p)) for p in rt._turn(turned, -angle)]


SOFT = ("living", "core", "stair")      # what the program would rather not go through, in pl.Level.zones


def for_levels(levels, zones, group, line):
    """The storeys (pl.Level) as this network finds them, its pipes `line` (the lowest, the highest axis over a storey's floor): ways, upright
    pipes and what is lifted. The same list when no zone says anything of it."""
    if not any(z.rule_for(group) not in (None, "must") for z in zones):
        return levels
    out = []
    for level in levels:
        z0, z1 = level.z + min(line[0], level.height - 0.60), level.z + min(line[1], level.height - 0.20)
        water = priced(level.water, zones, group, z0 - 0.05, z1 + 0.05)
        here = [z for z in zones if z.between(level.z + 0.10, level.z + level.height - 0.10) and not z.polygon.is_empty]
        solids, freed = list(level.solids), []
        for z in here:
            rule = z.rule_for(group)
            if rule == "forbidden":
                solids.append((z.polygon, rt.FORBIDDEN))
            elif rule == "conditioned":
                solids.append((z.polygon, UPRIGHT))
            elif rule in ("allowed", "preferred"):
                if z.between(z0, z1):
                    freed.append(z.polygon)
                if rule == "preferred" and z.kind not in SHAFTS:
                    solids.append((z.polygon, IN_ZONE))
        kinds = level.zones
        if freed:
            whole = unary_union(freed)
            kinds = [(p, kind) if kind not in SOFT else (p.difference(whole), kind) for p, kind in kinds]
            kinds = [(p, kind) for p, kind in kinds if not p.is_empty]
        out.append(replace(level, water=water, solids=solids, zones=kinds))
    return out


# ---------------------------------------------------------------- the courettes

def shafts(zones, group, low, high):
    """The courettes this network may go up in, all the way between two heights."""
    return [z for z in zones if z.shaft and z.takes(group) and z.low <= low + 0.35 and z.high >= high - 0.35]


def slot(zone, group, near, taken=(), price=None, axes=()):
    """(x, y) of an upright pipe of this network in a courette: of the places apart from the ones there ([((x, y), group)]), the one that costs least
    (price: a function of a place; rt.FORBIDDEN: it may not be there), then the nearest to `near`; None: it does not go in. axes: lines (shapely)
    whose places in it are looked at too: a pipe there goes straight on."""
    group = group if group == "drains" else "water"
    margin = SLOT_DRAIN if group == "drains" else SLOT_WATER
    inner = zone.polygon.buffer(-margin, join_style=2)
    if inner.is_empty:
        return None
    parts, spots = getattr(inner, "geoms", [inner]), []
    for part in parts:
        ring = part.exterior
        n = max(int(math.ceil(ring.length / STEP)), 4)
        spots += [ring.interpolate(k / n, normalized=True) for k in range(n)] + [Point(p) for p in ring.coords[:-1]]
        spots.append(part.representative_point())
        if part.contains(Point(near[:2])):
            spots.append(Point(near[:2]))
        for axis in axes:
            for piece in getattr(part.intersection(axis), "geoms", [part.intersection(axis)]):
                if piece.length > 1e-6:
                    n = max(int(math.ceil(piece.length / STEP)), 1)
                    spots += [piece.interpolate(k / n, normalized=True) for k in range(n + 1)]
    best = None
    for p in spots:
        at = (float(p.x), float(p.y))
        if any(math.dist(at, q) < GAPS[tuple(sorted((group, g if g == "drains" else "water")))] - 1e-6 for q, g in taken):
            continue
        cost = price(at) if price is not None else 0.0
        if cost >= rt.FORBIDDEN:
            continue
        rank = (round(cost, 3), round(math.dist(at, near[:2]), 4), round(at[0], 4), round(at[1], 4))
        if best is None or rank < best[0]:
            best = (rank, at)
    return None if best is None else best[1]


GAP, EDGE, ROUND = 0.05, 0.05, 0.05     # m: between two pipes in a courette, from them to its faces; its sizes go by (TO CONFIRM)


def sizes(pipes):
    """[(along the wall, out from it)] m, inside, of the courettes these pipes ([their outer diameter with the insulation]) go in: side by side, then
    — three or more — in two rows."""
    if not pipes:
        return []
    up = lambda v: round(math.ceil(round(v / ROUND, 6)) * ROUND, 3)             # noqa: E731
    row = lambda some: sum(some) + GAP * (len(some) - 1) + 2 * EDGE             # noqa: E731
    order = sorted(pipes, reverse=True)
    out = [(up(row(order)), up(order[0] + 2 * EDGE))]
    if len(order) > 2:
        rows = [[order[0]], []]
        for d in order[1:]:                                 # (each to the row with less in it)
            min(rows, key=sum).append(d)
        out.append((up(max(row(r) for r in rows)), up(sum(max(r) for r in rows) + GAP + 2 * EDGE)))
    return out


def filled(zone, pipes):
    """How much of a courette its pipes take (0…): each the square of its diameter and the room round it."""
    area = zone.polygon.area
    return sum((d + GAP) ** 2 for d in pipes) / area if area > 1e-9 else math.inf


# ---------------------------------------------------------------- where a courette goes

@dataclass
class Spot:
    """A place found for a courette."""
    outline: list
    hits: list = field(default_factory=list)            # [(storey, what it meets, m it is short of)]
    through: list = field(default_factory=list)         # [(storey, what)] it goes through and may
    cost: float = 0.0

    @property
    def fits(self):
        return not self.hits


def _corners_in(polygon):
    """[(the corner, the way along one side, the way along the other)] of a room that turn in."""
    ring = [np.asarray(p, float) for p in shapely.geometry.polygon.orient(polygon.simplify(0.005)).exterior.coords[:-1]]
    out = []
    for k, p in enumerate(ring):
        a, b = ring[k - 1] - p, ring[(k + 1) % len(ring)] - p
        la, lb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
        if la < 0.05 or lb < 0.05:
            continue
        a, b = a / la, b / lb
        if a[0] * b[1] - a[1] * b[0] < -0.3 and abs(float(np.dot(a, b))) < 0.2:
            out.append((p, b, a, lb, la))
    return out


def _across(shape):
    """m across a shape (shapely), the narrow way: what a rectangle with it in would have to move, about."""
    parts = [g for g in getattr(shape, "geoms", [shape]) if g.geom_type == "Polygon" and g.area > 1e-9]
    if not parts:
        return 0.0
    ring = np.asarray(unary_union(parts).minimum_rotated_rectangle.exterior.coords, float)
    return float(min(np.linalg.norm(ring[1] - ring[0]), np.linalg.norm(ring[2] - ring[1])))


def place(plans, within, met, along, deep, towards):
    """[Spot] of a courette `along` × `deep` (m) in the corners of these plans (shapely), the best first. within: {storey: the plan it may stand in
    there}; met: {storey: [(polygon, what it is, what it costs, whether it stops it)]}; towards: [[(x, y)]] what
    is to be reached from it, each by the nearest of its points: the less there is to all of them the better."""
    out, seen = [], set()
    for plan in plans:
        for part in getattr(plan, "geoms", [plan]):
            if part.geom_type != "Polygon" or part.area < along * deep:
                continue
            for corner, d, e, ld, le in _corners_in(part):
                for u, v, lu, lv in ((d, e, ld, le), (e, d, le, ld)):
                    if lu < along - 1e-6 or lv < deep - 1e-6:
                        continue
                    ring = [corner, corner + u * along, corner + u * along + v * deep, corner + v * deep]
                    key = tuple(round(float(c), 2) for c in (*np.mean(ring, axis=0), abs(u[0])))
                    if key in seen:
                        continue
                    seen.add(key)
                    rect, hits, through, cost = Polygon(ring), [], [], 0.0
                    if rect.area < 1e-6 or not rect.is_valid:
                        rect = rect.buffer(0)
                    for other, there in sorted(within.items()):
                        out_of = rect.difference(there)
                        if _across(out_of) > 0.005:
                            hits.append((other, "wall", _across(out_of)))
                            cost += 10.0 + 20.0 * out_of.area / rect.area
                    for other, things in sorted(met.items()):
                        for polygon, what, price, stops in things:
                            m = _across(rect.intersection(polygon))
                            if m > 0.005:
                                if stops:
                                    hits.append((other, what, m))
                                else:
                                    through.append((other, what))
                                cost += price
                    middle = np.mean(ring, axis=0)
                    cost += sum(min(math.dist(middle, p) for p in one) for one in towards)
                    outline = [tuple(round(float(c), 4) for c in p) for p in ring]
                    out.append((round(cost, 6), len(out), Spot(outline, hits, through, cost)))
    return [s for _c, _k, s in sorted(out, key=lambda f: (bool(f[2].hits), f[0], f[1]))]


# ---------------------------------------------------------------- what goes where

@dataclass
class Passes:
    """Something of a network in a zone."""
    zone: Zone
    id: object
    group: str
    rule: str                           # Zone.rule_for's
    length: float                       # m of it in there


def passes(lines, zones):
    """[Passes] of these straight pieces ([(id, group, a, b)], in space) in the zones that say something of their networks, but for the ones
    they go beside: more than LEAST in it."""
    out = []
    for z in zones:
        poly = z.polygon
        if poly.is_empty:
            continue
        x0, y0, x1, y1 = poly.bounds
        for name, group, a, b in lines:
            rule = z.rule_for(group)
            if rule is None or max(a[0], b[0]) < x0 or min(a[0], b[0]) > x1 or max(a[1], b[1]) < y0 or min(a[1], b[1]) > y1:
                continue
            a, b = np.asarray(a, float), np.asarray(b, float)
            low, high = min(a[2], b[2]), max(a[2], b[2])
            if high < z.low or low > z.high:
                continue
            whole = float(np.linalg.norm(b - a))
            if math.dist(a[:2], b[:2]) < 0.01:
                inside = min(high, z.high) - max(low, z.low) if poly.contains(Point(a[:2])) else 0.0
            else:
                t0, t1 = 0.0, 1.0
                if high - low > 1e-9:                       # (the part of it between the zone's heights)
                    cut = sorted(((z.low - a[2]) / (b[2] - a[2]), (z.high - a[2]) / (b[2] - a[2])))
                    t0, t1 = max(t0, cut[0]), min(t1, cut[1])
                if t1 <= t0:
                    continue
                p, q = a + (b - a) * t0, a + (b - a) * t1
                got = LineString([p[:2], q[:2]]).intersection(poly.buffer(-1e-6))
                inside = got.length / max(math.dist(p[:2], q[:2]), 1e-9) * (t1 - t0) * whole
            if inside > LEAST:
                out.append(Passes(z, name, group, rule, float(inside)))
    return out


def totals(found):
    """{(zone's id, group, rule): m} of these Passes."""
    out = {}
    for f in found:
        key = f.zone.id, f.group, f.rule
        out[key] = out.get(key, 0.0) + f.length
    return out


def not_passed(zones, lines):
    """[(zone, group)] of the places a network must go through and has pipes and does not. lines: as `passes` takes."""
    out, groups = [], sorted({g for _n, g, _a, _b in lines}, key=GROUPS.index)
    through = {(f.zone.id, f.group) for f in passes(lines, [z for z in zones if z.rule == "must"])}
    for z in zones:
        if z.rule == "must":
            out += [(z, g) for g in groups if (g in z.groups or not z.groups) and (z.id, g) not in through]
    return out
