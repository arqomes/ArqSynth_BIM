"""(0.662) Where the windows of a Concept go: for each indoor room that wants natural light, on the boundaries it has
with the outside — how many, of which type, and where along the wall. Rules only: the same Concept always gives the
same windows. No IFC, no window of the program, no words (the texts are the window's, by the issue's code).

The rules, in the order they are applied to a room:

 1. it wants natural light (Space.daylight) and there is a window type: its own, else the profile's;
 2. its façades are the boundaries between it and the outside (or an outdoor space) that are walls;
 3. its type has to fit under the wall's top (its sill and height are its type's);
 4. how many: the room's own count, else as many as it takes for their opening area to reach the profile's fraction
    of the room's floor area (one at least; the fraction is met as an area wanted is, within the profile's tolerance);
 5. where they may stand in a façade: `window_corner` clear of the walls across at its ends, `window_gap` clear of
    a door in it;
 6. which façade first: the one that looks where the room (else the profile) prefers, then the one with the
    longest free stretch; what does not fit in one goes to the next;
 7. along a façade: spread evenly in its free length, never nearer each other than `window_gap`.

What cannot be met is said (an Issue), never hidden. This is a starting point for the design: it is not a check of
regulations, of daylight or of comfort."""

import math
from dataclasses import dataclass

from ..openings import EDGE_CLEARANCE
from . import topology
from .data import COMPASS, EXTERIOR
from .validate import INFO, WARNING, Issue, net_box

EPS = 1e-9


@dataclass
class Window:
    room: str
    index: int                  # its number in the room, from 0: with the room, what it is known by (`source`)
    seg: str                    # the boundary (Segment.uid) it is in
    orient: str                 # that boundary's: "v" (on x = c) | "h" (on y = c)
    c: float
    centre: float               # its middle along the boundary
    width: float
    key: str                    # its type's key
    facing: str                 # where it looks: one of COMPASS

    @property
    def source(self):
        return "{}#w{}".format(self.room, self.index)

    def at(self):
        """Its middle, on the boundary (the wall's axis), in the Concept's frame."""
        return (self.c, self.centre) if self.orient == "v" else (self.centre, self.c)

    def ends(self):
        lo, hi = self.centre - self.width / 2.0, self.centre + self.width / 2.0
        return ((self.c, lo), (self.c, hi)) if self.orient == "v" else ((lo, self.c), (hi, self.c))


def wants(concept, space):
    """Whether windows are to be made for a room: an indoor one that wants natural light, with a type to make them
    of."""
    return bool(space.daylight and not space.exterior and (space.window or concept.profile.window))


def type_key(concept, space):
    return space.window or concept.profile.window


def facing(concept, seg, uid):
    """Where the room `uid` looks through its boundary `seg`: one of COMPASS."""
    if seg.orient == "v":
        angle = 0.0 if seg.a == uid else 180.0          # (a: the room on the west / south side of the line)
    else:
        angle = 90.0 if seg.a == uid else 270.0
    turn = (float(concept.site.north) - angle) % 360.0  # clockwise from north
    return COMPASS[int(round(turn / 45.0)) % 8]


def turn(a, b):
    """How far apart two of COMPASS are: 0 (the same) … 4 (opposite)."""
    d = abs(COMPASS.index(a) - COMPASS.index(b)) % 8
    return min(d, 8 - d)


def facades(concept, topo, uid):
    """The boundaries a room has with the outside, or with an outdoor space, that are walls: where a window of it
    can be."""
    out = []
    for seg in topo.segments:
        if uid not in (seg.a, seg.b):
            continue
        other = seg.b if seg.a == uid else seg.a
        if other != EXTERIOR:
            neighbour = concept.spaces.get(other)
            if neighbour is None or not neighbour.exterior:
                continue
        if topology.is_wall(topology.kind_of(concept, seg)[0]):
            out.append(seg)
    return out


def floor_area(concept, topo, space, thickness=None):
    """A room's floor area: the clear one its walls will leave when their thicknesses are known, else its
    rectangle's."""
    box = space.box()
    if thickness:
        box = net_box(concept, topo, space.uid, box, thickness)
    return max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1])


def count_wanted(concept, space, area, width, height):
    """How many windows a room is to have: its own count, else enough for the profile's fraction of its floor —
    met as an area wanted is (within the profile's tolerance: 1,44 m² of window is enough for 14,5 m² at 10 %)."""
    if space.window_count > 0:
        return int(space.window_count)
    ratio = float(concept.profile.window_ratio)
    if ratio <= 0.0 or width * height <= 0.0:
        return 1
    aim = ratio * area * (1.0 - max(0.0, float(concept.profile.area_tolerance)))
    return max(1, int(math.ceil(aim / (width * height) - 1e-9)))


def _free(seg, margin, blocked):
    """The stretches of a boundary a window may stand in: [(lo, hi)] along it."""
    spans = [(seg.lo + margin, seg.hi - margin)]
    for lo, hi in sorted(blocked):
        left = []
        for a, b in spans:
            if hi <= a or lo >= b:
                left.append((a, b))
                continue
            if lo > a:
                left.append((a, lo))
            if hi < b:
                left.append((hi, b))
        spans = left
    return [(a, b) for a, b in spans if b - a > EPS]


def _room_for(length, width, gap):
    """How many windows `width` wide, `gap` apart, a free stretch holds."""
    if length + 1e-6 < width:
        return 0
    return 1 + int((length - width + 1e-6) // (width + gap))


def _spread(lo, hi, count, width, gap):
    """The middles of `count` windows spread evenly in a stretch: each in the middle of its share of it — but never
    nearer each other than `gap` (then they stand `gap` apart, in the middle of the stretch)."""
    length = hi - lo
    between = max(gap, length / count - width) if count > 1 else 0.0
    used = count * width + (count - 1) * between
    start = lo + (length - used) / 2.0
    return [start + width / 2.0 + i * (width + between) for i in range(count)]


def place(concept, topo, size_of, thickness=None, doors=()):
    """([Window], [Issue]) of a Concept as it is now. size_of(space) -> (type key, width, height, sill) of the
    windows of a room, or None when their type is not known (nothing is placed for it: who asks says so).
    thickness(wall type key) -> m. doors: [(boundary uid, middle along it, width)], the doors already given their
    place."""
    profile = concept.profile
    out, issues = [], []
    half = float(thickness(profile.exterior_wall) or 0.0) / 2.0 if thickness else 0.10
    margin = max(0.0, float(profile.window_corner)) + half
    gap = max(0.0, float(profile.window_gap))
    top = float(profile.wall_height) - EDGE_CLEARANCE
    taken = {}
    for seg_uid, centre, width in doors:
        taken.setdefault(seg_uid, []).append((centre - width / 2.0 - gap, centre + width / 2.0 + gap))
    present = {u for seg in topo.segments for u in (seg.a, seg.b)}
    for space in concept.ordered():
        if space.uid not in present or not wants(concept, space):
            continue
        size = size_of(space)
        if size is None:
            continue
        key, width, height, sill = size[0], float(size[1]), float(size[2]), float(size[3])
        if sill + height > top + EPS:
            issues.append(Issue("window_too_tall", WARNING, "function", [space.uid], expected=round(top, 3),
                                found=round(sill + height, 3), unit="m", note=key, fix="profile"))
            continue
        segs = facades(concept, topo, space.uid)
        if not segs:
            if not space.facade:                        # (a room that must touch the outside: validate says it)
                issues.append(Issue("window_no_facade", WARNING, "function", [space.uid], fix="move"))
            continue
        prefer = space.orientation or profile.window_orientation
        ranked = []
        for seg in segs:
            spans = _free(seg, margin, taken.get(seg.uid, ()))
            looks = facing(concept, seg, space.uid)
            ranked.append((turn(looks, prefer) if prefer in COMPASS else 0,
                           -round(max((b - a for a, b in spans), default=0.0), 6), seg.uid, seg, spans, looks))
        ranked.sort(key=lambda r: r[:3])
        want = count_wanted(concept, space, floor_area(concept, topo, space, thickness), width, height)
        placed, left = [], want
        for _turn, _length, _uid, seg, spans, looks in ranked:
            if left <= 0:
                break
            centres = []
            for a, b in sorted(spans, key=lambda s: (-round(s[1] - s[0], 6), s[0])):
                count = min(left - len(centres), _room_for(b - a, width, gap))
                if count > 0:
                    centres += _spread(a, b, count, width, gap)
            for centre in sorted(centres):
                placed.append(Window(space.uid, len(placed), seg.uid, seg.orient, float(seg.c),
                                     round(float(centre), 4), width, key, looks))
            left -= len(centres)
        out += placed
        if not placed:
            best = max((b - a for r in ranked for a, b in r[4]), default=0.0)
            issues.append(Issue("window_no_room", WARNING, "function", [space.uid], expected=round(width, 3),
                                found=round(best, 3), unit="m", note=key, fix="resize"))
        elif left > 0:                                  # (asked for by the architect: a warning; worked out: a note)
            issues.append(Issue("window_fewer", WARNING if space.window_count > 0 else INFO, "function",
                                [space.uid], expected=int(want), found=len(placed), note=key, fix="resize"))
    return out, issues


def share(concept, topo, space, windows, size_of, thickness=None):
    """What a room's windows come to: (how many, their opening area in m², that area as a fraction of the room's
    floor area) — sizes only: it says nothing of light, of regulations or of comfort."""
    mine = [w for w in windows if w.room == space.uid]
    size = size_of(space) if mine else None
    if not mine or size is None:
        return 0, 0.0, 0.0
    opening = len(mine) * float(size[1]) * float(size[2])
    floor = floor_area(concept, topo, space, thickness)
    return len(mine), opening, (opening / floor if floor > EPS else 0.0)
