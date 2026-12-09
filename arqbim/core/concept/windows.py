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

(0.664) A room whose windows the architect put by hand on the board (Space.window_manual) is not given windows by
rules 4, 6 and 7: its windows are its `window_places`, each on the side of the room and as far along it as it was
put — moved only as much as building it asks: on a wall to the outside (rule 2), under the wall's top (rule 3),
HAND_CORNER clear of the wall across at each end and HAND_GAP clear of a door or of another window. The profile's
`window_corner` and `window_gap` are for what the rules place alone: by hand it is the architect who decides.

What cannot be met is said (an Issue), never hidden. This is a starting point for the design: it is not a check of
regulations, of daylight or of comfort."""

import math
from dataclasses import dataclass

from ..openings import EDGE_CLEARANCE
from . import topology
from .data import COMPASS, EXTERIOR, clean_places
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


def side_line(box, side):
    """(0.664) (orient, c, lo, hi) of a side (data.SIDES) of a room's rectangle: the line it is on and its span."""
    x0, y0, x1, y1 = box
    return {"N": ("h", y1, x0, x1), "S": ("h", y0, x0, x1), "E": ("v", x1, y0, y1), "W": ("v", x0, y0, y1)}[side]


def side_of(seg, uid):
    """(0.664) Which side of the room `uid` a boundary of it is on (a: the room on the west / south of the line)."""
    if seg.orient == "v":
        return "E" if seg.a == uid else "W"
    return "N" if seg.a == uid else "S"


def place_of(space, seg, along):
    """(0.664) [side, how far along it 0…1] of the point `along` a boundary of a room: how a window put by hand is
    kept (Space.window_places) — it goes with its room when the room is moved or stretched."""
    side = side_of(seg, space.uid)
    _orient, _c, lo, hi = side_line(space.box(), side)
    if hi - lo <= EPS:
        return [side, 0.5]
    return [side, round(min(1.0, max(0.0, (float(along) - lo) / (hi - lo))), 6)]


def places_now(concept, topo, windows, uid):
    """(0.664) The windows a room has now (`windows`: place()'s), as places put by hand, in their order: what they
    become the first time one of them is moved, added or taken out on the board."""
    space = concept.spaces[uid]
    out = []
    for window in sorted((w for w in windows if w.room == uid), key=lambda w: w.index):
        seg = topo.segment(window.seg)
        if seg is not None:
            out.append(place_of(space, seg, window.centre))
    return out


def nearest_facade(concept, topo, uid, x, y):
    """(0.664) (the façade of a room nearest a point, how far along it the point is — kept inside it), or None when
    the room has no wall to the outside."""
    best = None
    for seg in facades(concept, topo, uid):
        along, across = (y, x) if seg.orient == "v" else (x, y)
        near = min(max(along, seg.lo), seg.hi)
        rank = (round(math.hypot(along - near, across - seg.c), 6), seg.uid)
        if best is None or rank < best[0]:
            best = (rank, seg, near)
    return (best[1], best[2]) if best is not None else None


FIT_SLACK = 1e-3        # m: a place kept as a fraction of a side comes back this near where it was
HAND_CORNER = EDGE_CLEARANCE     # m: from the frame of a window put by hand to the face of the wall across, at least
HAND_GAP = 0.10         # m: left between a window put by hand and a door or another window in its wall, at least


def settled(concept, topo, found, uid, index):
    """(0.664) The place the window `index` of a room was given in `found` (place()'s windows) — where a window put
    by hand really stands once clear of the corners, the doors and the others —, as it is kept ([side, t]); None
    when it was not given one."""
    window = next((w for w in found if w.room == uid and w.index == index), None)
    seg = topo.segment(window.seg) if window is not None else None
    return place_of(concept.spaces[uid], seg, window.centre) if seg is not None else None


def _by_hand(concept, space, places, segs, margin, gap, taken, width, key, issues, last=None):
    """(0.664) A room's windows where the architect put them: each on its side of the room, as near where it was
    put as the wall allows — clear of the corners, of the doors and of the windows given their place before it
    (in their order; `last`: the one being moved now, which gives way to all the others). One that has no wall
    left to be in (that side is no longer a façade, or is full) is not made, and said."""
    out, used = [], {}
    box = space.box()
    for index in sorted(range(len(places)), key=lambda i: (i == last, i)):
        side, t = places[index]
        orient, c, lo, hi = side_line(box, side)
        want = lo + float(t) * (hi - lo)
        best = None
        for seg in segs:
            if seg.orient != orient or abs(seg.c - c) > 1e-6:
                continue
            for a, b in _free(seg, margin, list(taken.get(seg.uid, ())) + used.get(seg.uid, [])):
                if b - a + FIT_SLACK < width:
                    continue
                centre = min(max(want, a + width / 2.0), max(a + width / 2.0, b - width / 2.0))
                rank = (round(abs(centre - want), 6), seg.uid, round(a, 6))
                if best is None or rank < best[0]:
                    best = (rank, seg, centre)
        if best is None:
            continue
        _rank, seg, centre = best
        used.setdefault(seg.uid, []).append((centre - width / 2.0 - gap, centre + width / 2.0 + gap))
        out.append(Window(space.uid, index, seg.uid, seg.orient, float(seg.c), round(float(centre), 4), width, key,
                          facing(concept, seg, space.uid)))
    if len(out) < len(places):
        issues.append(Issue("window_place_lost", WARNING, "function", [space.uid], expected=len(places),
                            found=len(out), note=key, fix="move"))
    return sorted(out, key=lambda w: w.index)


def place(concept, topo, size_of, thickness=None, doors=(), by_hand=None, moving=None):
    """([Window], [Issue]) of a Concept as it is now. size_of(space) -> (type key, width, height, sill) of the
    windows of a room, or None when their type is not known (nothing is placed for it: who asks says so).
    thickness(wall type key) -> m. doors: [(boundary uid, middle along it, width)], the doors already given their
    place. by_hand (0.664): {room uid: places} tried in place of the rooms' own — a window being dragged on the
    board, shown where it would stand; moving: {room uid: the index of the one being moved}, which gives way to
    the room's other windows (they stay where they are)."""
    profile = concept.profile
    out, issues = [], []
    half = float(thickness(profile.exterior_wall) or 0.0) / 2.0 if thickness else 0.10
    margin = max(0.0, float(profile.window_corner)) + half
    gap = max(0.0, float(profile.window_gap))
    top = float(profile.wall_height) - EDGE_CLEARANCE
    taken, taken_hand = {}, {}                      # (by hand, 0.664: only what building it asks)
    for seg_uid, centre, width in doors:
        taken.setdefault(seg_uid, []).append((centre - width / 2.0 - gap, centre + width / 2.0 + gap))
        taken_hand.setdefault(seg_uid, []).append((centre - width / 2.0 - HAND_GAP,
                                                   centre + width / 2.0 + HAND_GAP))
    present = {u for seg in topo.segments for u in (seg.a, seg.b)}
    by_hand = by_hand or {}
    for space in concept.ordered():
        tried = space.uid in by_hand                    # (a room given a window on the board wants it, lit or not)
        if space.uid not in present or space.exterior or not type_key(concept, space) \
                or not (space.daylight or tried):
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
        if tried or space.window_manual:                # (0.664) put by hand: the rules place nothing here
            places = clean_places(by_hand[space.uid] if tried else space.window_places)
            out += _by_hand(concept, space, places, segs, half + HAND_CORNER, HAND_GAP, taken_hand, width, key,
                            issues, (moving or {}).get(space.uid))
            continue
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
