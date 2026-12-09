"""(0.677) A room with what stands in it, and the one test of whether a thing may stand somewhere
(docs/ARQSYNTH_AUTOFURNISHING.md §3–§5) — the same for a position the program is trying (layout.py) and for the
furniture the architect placed (check.py): its body inside the room, off the doors' zones, not over another body,
not taller than a window's sill in front of it; the space it is used from inside the room and free; and everyone
still getting from the doors to everything."""

import math
from dataclasses import dataclass, field

from shapely.ops import unary_union

from . import envelopes as env
from . import flow as flows
from .programs import Part, Unit

EDGE = 0.005                    # m: a body this far into a wall is against it
AREA = 1e-3                     # m²: two things this much over each other are not (10 cm²)
HIGH = 1.90                     # m: something whose underside is this high is not on the floor (a wall unit)
LEVEL = 0.03                    # m: (0.680) two things this much into each other's height are still one over the other
HOSTED = 0.5                    # a thing set in another (a sink): this much of it over its host, it is no body of its own

# why a position will not do — the codes the words are made from
OUTSIDE, DOOR, CLOSED, WINDOW, COLLIDES, BLOCKS_USE, USE_OUTSIDE, USE_BLOCKED, PATH, TURNING = (
    "outside", "door", "closed", "window", "collides", "blocks_use", "use_outside", "use_blocked", "path",
    "turning")
RELATION = "relation"           # (0.678) not where its relation to another piece asks (a TV not facing the sofa)
REASONS = (OUTSIDE, DOOR, CLOSED, WINDOW, COLLIDES, BLOCKS_USE, RELATION, USE_OUTSIDE, USE_BLOCKED, PATH, TURNING)


@dataclass
class Standing:
    """A unit, or something already in the room, where it stands."""
    key: str                                    # the need's slot, or the item's identifier
    bodies: list                                # [(polygon, height, light, label)]
    around: list = field(default_factory=list)  # [(Envelope, polygon, label)]
    fixed: bool = False                         # already in the room: not the program's to move
    unit: Unit = None
    need: object = None
    x: float = 0.0
    y: float = 0.0
    angle: float = 0.0
    side: int = None                            # the room's side its back is against
    along: float = 0.0                          # …and how far along it
    score: float = 0.0                          # how good the place is for it (0…1), and why
    why: list = field(default_factory=list)
    soft: list = field(default_factory=list)    # [(code, label, share)] what counts against it
    item: object = None
    cores: list = None                          # (0.678) of each body, what no chair may enter (None: all of it)
    bases: list = None                          # (0.680) of each body, its underside over the floor (None: 0)
    sills: list = None                          # (0.680) of each body, whether it is made to stand under a window

    def __post_init__(self):
        self.hull = unary_union([b[0] for b in self.bodies]) if self.bodies else None
        if self.cores is None:
            self.cores = [None] * len(self.bodies)
        if self.bases is None:
            self.bases = [0.0] * len(self.bodies)
        if self.sills is None:
            self.sills = [False] * len(self.bodies)

    def levels(self):
        """Of each body, (its underside, its top) over the floor."""
        return [(base, body[1]) for base, body in zip(self.bases, self.bodies)]

    def hard(self):
        return [(e, poly, label) for e, poly, label in self.around
                if not e.soft and env.together(env.PHYSICAL, e.kind) == env.NEVER]

    def used_from(self):
        """Where it is used from: its use spaces that are needed (what the ways must reach)."""
        return [poly for e, poly, _label in self.around if e.kind == env.USE and not e.soft]


def _over(a, b):
    return a.intersects(b) and a.intersection(b).area > AREA


def _core(poly, obj):
    """Of a body, what no chair may enter: all of it (None), or — a table, a desk: a chair goes `under` its edge —
    what is left of it that far in."""
    return poly.buffer(-obj.under, join_style=2) if obj is not None and obj.under > 0.0 else None


def _collide(a, a_light, a_core, b, b_light, b_core, a_level=None, b_level=None):
    """Whether two bodies are in each other's place. A chair pushed under the edge of a table is not in its;
    (0.680) nor is a wall unit in that of the base unit under it (their levels: (underside, top))."""
    if not _over(a, b):
        return False
    if a_level is not None and b_level is not None and (
            a_level[0] >= b_level[1] - LEVEL or b_level[0] >= a_level[1] - LEVEL):
        return False
    if a_light and not b_light and b_core is not None:
        return _over(a, b_core)
    if b_light and not a_light and a_core is not None:
        return _over(b, a_core)
    return True


class Scene:
    def __init__(self, room, library, profile):
        self.room, self.library, self.profile = room, library, profile
        self.floor = room.polygon
        self.inside = self.floor.buffer(EDGE)
        zones = room.zones(profile)
        self.swings = [(z.polygon, z.opening) for z in zones if z.kind in (env.DOOR_SWING, env.DOOR_APPROACH)]
        self.closed = [z.polygon for z in zones if z.kind in (env.FORBIDDEN, env.PATH)]
        self.windows = [(z.polygon, z.opening) for z in zones if z.kind == env.WINDOW]
        self.approaches = [z.polygon for z in zones if z.kind == env.DOOR_APPROACH]
        self.no_body = unary_union([p for p, _o in self.swings] + self.closed) if (self.swings or self.closed) \
            else None
        self.sides = room.sides()
        x0, y0, x1, y1 = self.floor.bounds
        self.diagonal = max(math.hypot(x1 - x0, y1 - y0), 1e-6)
        self.doors = [((o.a[0] + o.b[0]) / 2.0, (o.a[1] + o.b[1]) / 2.0) for o in room.doors()]
        self.lights = [((o.a[0] + o.b[0]) / 2.0, (o.a[1] + o.b[1]) / 2.0) for o in room.windows()]
        self.options = {}                               # (0.680) what the command was asked ("upper": wall units)
        self.fit_tally = {}                             # …and why a need made for the room has no alternative
        hosts = [i.polygon for i in room.items if not self._housed(i)]
        self.fixed = [s for s in (self._of_item(item) for item in room.items
                                  if not (self._housed(item) and self._hosted(item, hosts))) if s is not None]

    # ------------------------------------------------------------ what is already there

    def _housed(self, item):
        obj = self.library.get(item.piece) if item.piece else None
        return obj is not None and obj.housed

    @staticmethod
    def _hosted(item, hosts):
        """(0.680) Whether a thing set in another is over one (a sink over its base unit): not a body of its own."""
        poly = item.polygon
        if not poly.is_valid:
            poly = poly.buffer(0)
        return poly.area > 0.0 and any(poly.intersection(h).area >= HOSTED * poly.area for h in hosts
                                       if h.is_valid and h.intersects(poly))

    def _of_item(self, item):
        """Something in the room as a Standing: a piece the library knows, with the spaces it is used from (the
        first of its ways of use that is inside the room); anything else, its footprint alone. None: off the floor
        (a wall unit), or outside this room."""
        if item.base >= HIGH:
            return None
        poly = item.polygon
        if not poly.is_valid:
            poly = poly.buffer(0)
        if poly.is_empty or not poly.intersects(self.floor):
            return None
        ways = self.ways_of(item, poly)
        for found in ways:
            if all(p.difference(self.floor).area <= AREA for _e, p, _l in found.hard()):
                return found
        return ways[0]

    def ways_of(self, item, poly=None):
        """An item as a Standing in each of the ways it may be used (a single bed from its left, from its right):
        [Standing], at least one — an item the library does not know, its footprint alone."""
        from .room import rectangle
        poly = item.polygon if poly is None else poly
        obj = self.library.get(item.piece) if item.piece else None
        if obj is None or item.size is None:
            return [Standing(item.key, [(poly, item.height, False, item.name or item.key)], fixed=True, item=item,
                             bases=[max(float(item.base), 0.0)])]
        w, d, h = item.size
        out = []
        for mode in range(max(len(obj.modes), 1)):
            around = [(e, rectangle(item.x, item.y, item.angle, *e.rect(w, d)), e.label)
                      for e in obj.envelopes(mode)]
            out.append(Standing(item.key, [(poly, h, obj.light, item.name or obj.names[0])], around, fixed=True,
                                item=item, cores=[_core(poly, obj)], bases=[max(float(item.base), obj.raised)],
                                sills=[obj.sill]))
        return out

    def standing(self, unit, x, y, angle, need=None, side=None, along=0.0):
        """A unit at (x, y) turned `angle`, as a Standing."""
        bodies, around = unit.shapes(self.library, x, y, angle)
        return Standing(need.slot if need is not None else unit.key,
                        [(poly, h, obj.light, obj.names[0]) for _part, obj, poly, h in bodies],
                        [(e, poly, e.label) for _part, e, poly in around],
                        unit=unit, need=need, x=x, y=y, angle=angle, side=side, along=along,
                        cores=[_core(poly, obj) for _part, obj, poly, _h in bodies],
                        bases=[obj.raised for _part, obj, _poly, _h in bodies],
                        sills=[obj.sill for _part, obj, _poly, _h in bodies])

    # ------------------------------------------------------------ may it stand there

    def refuses(self, thing, others):
        """Why a Standing cannot be where it is among `others` — the first reason's code (REASONS, without the ways:
        those are `cut`) —, or None. What only counts against it is left in thing.soft."""
        thing.soft = []
        for (poly, height, light, label), sill in zip(thing.bodies, thing.sills):
            if poly.difference(self.inside).area > AREA:
                return OUTSIDE
            # (0.678: a chair too — light things may stand where something is used from, not in a door's way)
            if self.no_body is not None and _over(poly, self.no_body):
                return DOOR if any(_over(poly, p) for p, _o in self.swings) else CLOSED
            for zone, opening in self.windows:
                if _over(poly, zone):
                    verdict = env.over_window(height, opening.sill, light)
                    if verdict == env.NEVER:
                        return WINDOW
                    if verdict == env.AVOID and not sill:   # (0.680: a kitchen's bench is made for there)
                        thing.soft.append((WINDOW, label, 1.0))
        for other in others:
            if other is thing or other.hull is None:
                continue
            if thing.hull.intersects(other.hull):
                for (poly, _h, light, _label), core, level in zip(thing.bodies, thing.cores, thing.levels()):
                    for (theirs, _h2, light2, _label2), core2, level2 in zip(other.bodies, other.cores,
                                                                              other.levels()):
                        if _collide(poly, light, core, theirs, light2, core2, level, level2):
                            return COLLIDES
            for e, zone, _label in other.hard():
                if any(not light and _over(poly, zone) for poly, _h, light, _l in thing.bodies):
                    return BLOCKS_USE
        for e, zone, label in thing.around:
            hard = not e.soft and env.together(env.PHYSICAL, e.kind) == env.NEVER
            outside = zone.difference(self.floor).area
            blocked = sum(zone.intersection(poly).area for other in others if other is not thing
                          for poly, _h, light, _l in other.bodies if not light and zone.intersects(poly))
            if hard:
                if outside > AREA:
                    return USE_OUTSIDE
                if blocked > AREA:
                    return USE_BLOCKED
            elif outside + blocked > AREA:
                thing.soft.append((e.kind, label, min((outside + blocked) / max(zone.area, 1e-9), 1.0)))
        for other in others:                            # (what it does to the others' wanted spaces)
            if other is thing:
                continue
            for e, zone, label in other.around:
                if e.soft and any(not light and _over(poly, zone) for poly, _h, light, _l in thing.bodies):
                    thing.soft.append((e.kind, label, 0.5))
        return None

    # ------------------------------------------------------------ the ways

    def free(self, standing):
        return flows.free_floor(self.floor, [poly for s in standing for poly, _h, light, _l in s.bodies
                                             if not light])

    def places(self, standing):
        """What the ways must join: each door's approach and each place something is used from."""
        return list(self.approaches) + [p for s in standing for p in s.used_from()]

    def cut(self, standing, width=None):
        """What the things standing leave cut off: PATH when a person `width` wide (the profile's passage) no
        longer gets from the doors to every place something is used from, TURNING when the profile asks for room to
        turn and there is none reached from a door; None: every way is there."""
        width = self.profile.passage if width is None else width
        places = self.places(standing)
        free = self.free(standing)
        if len(places) > 1:
            flow = flows.Flow(free, width)
            together = None
            for place in places:
                reached = flow.reaching(place)
                together = reached if together is None else together & reached
                if not together:
                    return PATH
        if self.profile.turning and self.approaches:
            if not any(flows.turning(free, self.profile.turning, width, a) for a in self.approaches):
                return TURNING
        return None

    def throat(self, standing):
        """The widest a person can be and still get from the doors to everything (m; flows.MOST: wider than is
        looked for; 0.0: not even the least) — None with nothing to join."""
        places = self.places(standing)
        if len(places) < 2:
            return None
        free = self.free(standing)

        def all_joined(width):
            flow = flows.Flow(free, width)
            together = None
            for place in places:
                reached = flow.reaching(place)
                together = reached if together is None else together & reached
                if not together:
                    return False
            return True

        if not all_joined(flows.LEAST):
            return 0.0
        if all_joined(flows.MOST):
            return flows.MOST
        lo, hi = flows.LEAST, flows.MOST
        while hi - lo > flows.FINE:
            mid = (lo + hi) / 2.0
            if all_joined(mid):
                lo = mid
            else:
                hi = mid
        return round(lo, 2)


__all__ = ["Scene", "Standing", "REASONS", "Part"]
