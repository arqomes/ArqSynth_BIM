"""(0.684) The finish zone engine (docs/ARQSYNTH_AUTOFINISHING.md §3.2): a room's wall stretches, what stands
against them and a finish profile → the rectangles each finish goes on.

On each stretch the things standing against it (their footprint within NEAR of it) are projected on it; between
two of their ends the wall is one «recipe» from the floor up — made from the weakest rule to the strongest: the
room's (its walls' finish up to a height, what is above, a skirting), then each piece of equipment's (a shower
tray: tiles to the ceiling; a bench: tiles from its top to what hangs over it), then what stays bare behind the
fitted units. Neighbouring intervals with the same band are one rectangle: a Zone, which says the rule it comes
from and the pieces it depends on. In one layer the zones of a stretch never overlap.

(0.687) The joints: the walls' finishes stand on the floor's finish (what starts at the floor starts at its top; a
skirting keeps its own height over it) and stop under the ceiling's; where two stretches meet in a corner, `corners`
says how each zone's end is cut (an inside corner: the thinner finish butts against the thicker, only over the
heights where they meet) or carried on (an outside corner: the thicker covers the thinner's edge), so that no two
finishes take the same room and no gap is left.

Pure geometry (shapely, numpy): no window, no IFC."""

import math
from dataclasses import dataclass

import numpy as np
from shapely.geometry import LineString, Polygon

from .. import covering_finishes as cf
from . import profiles as pf

NEAR = 0.06                 # m: a thing this near a wall stands against it
MIN_RUN = 0.10              # m: …along at least this much of it
MIN_BAND = 0.02             # m: a band lower than this is not made
SNAP = 0.02                 # m: two ends of things nearer than this along a wall are one
STANDING = 0.05             # m: a thing whose underside is this near the floor stands on it
OVER = 0.05                 # m: what hangs over a bench: its underside at least this far over the bench's top
ROOM = "perfil"             # the rule of what the room's profile asks for itself (not a piece of equipment)


@dataclass(frozen=True)
class Stretch:
    """A side of a room along a wall's face: from a to b (plan), `height` from the floor to the ceiling."""
    index: int
    a: tuple
    b: tuple
    height: float
    host: str = ""

    @property
    def length(self):
        return math.hypot(self.b[0] - self.a[0], self.b[1] - self.a[1])

    def at(self, u):
        """The point (x, y) `u` along it."""
        k = u / self.length if self.length > 1e-9 else 0.0
        return self.a[0] + (self.b[0] - self.a[0]) * k, self.a[1] + (self.b[1] - self.a[1]) * k


@dataclass(frozen=True)
class Thing:
    """What stands in the room: its footprint, its underside and its top over the floor."""
    key: str
    piece: str                  # the furniture library's object it is, or "" (not known)
    ring: tuple
    base: float = 0.0
    top: float = 1.0
    name: str = ""


@dataclass(frozen=True)
class Zone:
    role: str                   # profiles.ROLES
    rule: str                   # ROOM, or the zone rule's key
    finish: str
    stretch: int = -1           # the stretch it is on (-1: the floor, the ceiling)
    u0: float = 0.0
    u1: float = 0.0
    z0: float = 0.0
    z1: float = 0.0
    sources: tuple = ()         # the things it depends on (their keys)

    @property
    def width(self):
        return self.u1 - self.u0

    @property
    def height(self):
        return self.z1 - self.z0

    @property
    def gross(self):
        """m²: its rectangle, the openings in it not taken off."""
        return self.width * self.height


def run_of(stretch, ring, side=0.0):
    """Where a footprint stands against a stretch: (u0, u1) along it — `side` further at each end — or None."""
    length = stretch.length
    if length < 1e-6 or len(ring) < 3:
        return None
    a = np.asarray(stretch.a, dtype=float)
    along = (np.asarray(stretch.b, dtype=float) - a) / length
    poly = Polygon(ring)
    if not poly.is_valid:
        poly = poly.buffer(0)
    line = LineString([stretch.a, stretch.b])
    if poly.is_empty or poly.distance(line) > NEAR:
        return None
    near = poly.intersection(line.buffer(NEAR + 0.02, cap_style=2))
    points = []
    for part in getattr(near, "geoms", [near]):
        if part.geom_type == "Polygon" and not part.is_empty:
            points += list(part.exterior.coords)
    if not points:
        return None
    us = (np.asarray(points, dtype=float) - a) @ along
    u0, u1 = max(float(us.min()), 0.0), min(float(us.max()), length)
    if u1 - u0 < MIN_RUN:
        return None
    return max(u0 - side, 0.0), min(u1 + side, length)


def _put(bands, z0, z1, finish, role, rule, source=None):
    """A band laid over what is there from z0 to z1 (finish None: bare). The same band asked again (two units of
    one bench): one band, depending on both."""
    if z1 - z0 < MIN_BAND:
        return bands
    for k, (b0, b1, f, r, rule_, s) in enumerate(bands):
        if abs(b0 - z0) < 1e-9 and abs(b1 - z1) < 1e-9 and (f, r, rule_) == (finish, role, rule):
            if source and source not in s:
                bands = list(bands)
                bands[k] = (b0, b1, f, r, rule_, tuple(sorted(s + (source,))))
            return bands
    out = []
    for b0, b1, f, r, k, s in bands:
        if b1 <= z0 + 1e-9 or b0 >= z1 - 1e-9:
            out.append((b0, b1, f, r, k, s))
            continue
        if b0 < z0 - 1e-9:
            out.append((b0, z0, f, r, k, s))
        if b1 > z1 + 1e-9:
            out.append((z1, b1, f, r, k, s))
    out.append((z0, z1, finish, role, rule, (source,) if source else ()))
    return sorted(out)


def thickness(finish):
    """m: how far a finish stands off the face it is laid on — its piece and its bed (0: none, not known)."""
    if not finish:
        return 0.0
    try:
        f = cf.finish(finish)
    except (KeyError, ValueError):
        return 0.0
    return max(float(f.thickness) + float(f.bed or 0.0), 0.0)


def _room_bands(profile, height, base=0.0):
    """What the room's own rules ask of a wall, from the floor's finish (`base` over the floor) to the ceiling's
    (`height`)."""
    if profile.walls and profile.mode == pf.TO_CEILING:
        return [(base, height, profile.walls, pf.WALLS, ROOM, ())]
    if profile.walls and profile.mode == pf.HEIGHT:
        top = min(float(profile.wall_height), height)
        bands = [(base, top, profile.walls, pf.WALLS, ROOM, ())]
        if height - top >= MIN_BAND:
            bands.append((top, height, profile.above or None, pf.ABOVE, ROOM, ()))
        return bands
    foot = min(base + cf.finish(profile.skirting).h, height) if profile.skirting else base
    bands = [(base, foot, profile.skirting, pf.SKIRTING, ROOM, ())] if foot - base >= MIN_BAND else []
    bands.append((foot if bands else base, height, profile.above or None, pf.ABOVE, ROOM, ()))
    return bands


def wall_mode(profile):
    """How far the walls' finish goes — WET where the profile has none."""
    return profile.mode if profile.walls else pf.WET


def stretch_zones(stretch, things, profile, floor=0.0, ceiling=0.0):
    """The zones of one stretch, from its start to its end and from the floor up — (0.687) from the floor's finish
    (`floor`: its thickness) to the ceiling's (`ceiling`)."""
    length, height = stretch.length, float(stretch.height) - max(float(ceiling), 0.0)
    base = max(float(floor), 0.0)
    if length < MIN_RUN or height - base < MIN_BAND:
        return []
    mode = wall_mode(profile)
    stands, asks = [], []
    for thing in things:
        run = run_of(stretch, thing.ring)
        if run is None:
            continue
        stands.append((run, thing))
        for order, rule in enumerate(profile.zones):
            if thing.piece in rule.pieces and (not rule.modes or mode in rule.modes):
                wide = run_of(stretch, thing.ring, rule.side) if rule.side else run
                asks.append((order, wide, rule, thing))
    cuts = [0.0, length]
    for (u0, u1), _thing in stands:
        cuts += [u0, u1]
    for _order, (u0, u1), _rule, _thing in asks:
        cuts += [u0, u1]
    ends = []
    for u in sorted(cuts):
        if not ends or u - ends[-1] > SNAP:
            ends.append(u)
    if length - ends[-1] <= SNAP and len(ends) > 1:     # (the last one is the stretch's end, never a sliver before it)
        ends[-1] = length
    elif ends[-1] < length:
        ends.append(length)
    zones, open_ = [], {}
    for u0, u1 in zip(ends, ends[1:]):
        mid = (u0 + u1) / 2.0
        here = [thing for (s0, s1), thing in stands if s0 - 1e-6 <= mid <= s1 + 1e-6]
        bands = _room_bands(profile, height, base)
        for _order, (s0, s1), rule, thing in sorted(asks, key=lambda q: q[0]):
            if not (s0 - 1e-6 <= mid <= s1 + 1e-6):
                continue
            finish = profile.finish_of(rule)
            if not finish:
                continue
            z0 = base if rule.base == "floor" else max(float(thing.top), base)
            if rule.top == "height":
                z1 = float(rule.height)
            elif rule.top == "over":
                hanging = [other.base for other in here if other.base >= thing.top + OVER]
                z1 = min([thing.top + float(rule.height)] + hanging)
            else:
                z1 = height
            bands = _put(bands, z0, min(z1, height), finish, pf.ZONE, rule.key, thing.key)
        if not profile.behind:
            for thing in here:
                if thing.piece in profile.bare:
                    z0 = 0.0 if thing.base < STANDING else float(thing.base)
                    bands = _put(bands, z0, min(float(thing.top), height), None, "", "", None)
        seen = {}
        for z0, z1, finish, role, rule, sources in bands:
            if not finish or z1 - z0 < MIN_BAND:
                continue
            key = (round(z0, 3), round(z1, 3), finish, role, rule)
            if key in open_:
                start, had = open_[key]
                seen[key] = (start, tuple(sorted(set(had) | set(sources))))
            else:
                seen[key] = (u0, tuple(sources))
        for key, (start, sources) in open_.items():
            if key not in seen:
                zones.append(_zone(stretch, key, start, u0, sources))
        open_ = seen
    for key, (start, sources) in open_.items():
        zones.append(_zone(stretch, key, start, length, sources))
    return sorted(zones, key=lambda z: (z.u0, z.z0, z.role, z.rule))


def _zone(stretch, key, u0, u1, sources):
    z0, z1, finish, role, rule = key
    return Zone(role, rule, finish, stretch.index, round(u0, 4), round(u1, 4), z0, z1, tuple(sources))


def floor_top(profile):
    """(0.687, 0.689) m: how far over the floor its finish stands — the finish and the layers under it."""
    under = pf.layers_for(profile, Zone(pf.FLOOR, ROOM, profile.floor)) if profile.floor else ()
    return thickness(profile.floor) + sum(t for _m, t in under)


ACCENT_SPREAD = 30.0        # degrees: (0.700) a wall whose face looks this near the accent's way is the accent wall


def looks(stretch, ccw=True):
    """(0.700) Degrees (from the plan's +x, anticlockwise) where a stretch's face looks into the room from — the way
    out of the room through it: the room on its left when its outline runs anticlockwise."""
    dx, dy = stretch.b[0] - stretch.a[0], stretch.b[1] - stretch.a[1]
    out = (dy, -dx) if ccw else (-dy, dx)
    return math.degrees(math.atan2(out[1], out[0])) % 360.0


def is_accent(profile, stretch, ccw=True):
    """(0.700) Whether a stretch is on the profile's accent wall."""
    if not profile.accent or profile.accent_dir < 0 or stretch.length < 1e-9:
        return False
    turn = abs((looks(stretch, ccw) - profile.accent_dir + 180.0) % 360.0 - 180.0)
    return turn <= ACCENT_SPREAD + 1e-9


def room_zones(profile, stretches, things, ceiling=None, joints=True, ccw=True):
    """Every zone of a room: its floor, its walls' (stretch by stretch) — standing on the floor's finish and under
    the ceiling's (`ceiling`: the finish laid there, if not the profile's; joints False: from the floor to the
    ceiling, as the rules alone ask) —, its ceiling. (0.700) The walls on the accent's side (`ccw`: how the
    stretches run round the room) have its finish as their main one (profiles.accented)."""
    zones = []
    if profile.floor:
        zones.append(Zone(pf.FLOOR, ROOM, profile.floor))
    up = floor_top(profile) if joints else 0.0
    laid = profile.ceiling if ceiling is None else ceiling
    under = pf.layers_for(profile, Zone(pf.CEILING, ROOM, laid)) if laid else ()
    down = thickness(laid) + sum(t for _m, t in under) if joints else 0.0
    accent = pf.accented(profile)
    for stretch in stretches:
        zones += stretch_zones(stretch, things, accent if is_accent(profile, stretch, ccw) else profile, up, down)
    if profile.ceiling:
        zones.append(Zone(pf.CEILING, ROOM, profile.ceiling))
    return zones


# ---------------------------------------------------------------- (0.687) corners

INSIDE, OUTSIDE = "inside", "outside"
TURN = 0.02                 # sin of the least angle two stretches meet at to be a corner (else: one straight wall)


def corner_kind(first, second, ccw=True):
    """How the end of `first` meets the start of `second` (a room's ring, ccw or not): INSIDE (the two faces look
    at each other: their finishes meet in the corner), OUTSIDE (they turn their backs: a pier, a column's corner),
    or None (they do not meet there, or go on straight)."""
    if math.hypot(first.b[0] - second.a[0], first.b[1] - second.a[1]) > SNAP:
        return None
    d1 = np.array((first.b[0] - first.a[0], first.b[1] - first.a[1])) / max(first.length, 1e-9)
    d2 = np.array((second.b[0] - second.a[0], second.b[1] - second.a[1])) / max(second.length, 1e-9)
    turn = float(d1[0] * d2[1] - d1[1] * d2[0]) * (1.0 if ccw else -1.0)
    if abs(turn) < TURN:
        return None
    return INSIDE if turn > 0 else OUTSIDE


def corners(zones, stretches, ccw=True, thick=None):
    """{zone: [(end, depth, z0, z1)]}: how each wall zone's ends are cut (depth > 0) or carried on past the corner
    (depth < 0) — `end` "a" its start, "b" its end; z0, z1 over the floor, only where it meets the zone round the
    corner. An inside corner: the thinner finish butts against the thicker one's face (the same thickness: the
    second one, in the room's ring, against the first); an outside corner: the thicker is carried on over the
    thinner's edge (the same: the first). Over the heights where only one of them has a finish, nothing is cut.
    `thick(zone)`: how thick a zone's finish stands off its face (by default its finish's piece and bed)."""
    thick = thick or (lambda zone: thickness(zone.finish))
    by_stretch = {}
    for zone in zones:
        if zone.stretch >= 0:
            by_stretch.setdefault(zone.stretch, []).append(zone)
    ordered = sorted(stretches, key=lambda s: s.index)
    out = {}
    pairs = list(zip(ordered, ordered[1:] + ordered[:1])) if len(ordered) > 1 else []
    for first, second in pairs:
        kind = corner_kind(first, second, ccw)
        if kind is None:
            continue
        ends = [z for z in by_stretch.get(first.index, ()) if first.length - z.u1 <= SNAP]
        starts = [z for z in by_stretch.get(second.index, ()) if z.u0 <= SNAP]
        for zi in ends:
            for zj in starts:
                z0, z1 = max(zi.z0, zj.z0), min(zi.z1, zj.z1)
                if z1 - z0 < MIN_BAND:
                    continue
                ti, tj = thick(zi), thick(zj)
                if ti <= 1e-6 and tj <= 1e-6:
                    continue
                if kind == INSIDE:
                    if tj <= ti:
                        out.setdefault(zj, []).append(("a", round(ti, 5), z0, z1))
                    else:
                        out.setdefault(zi, []).append(("b", round(tj, 5), z0, z1))
                elif ti >= tj:
                    out.setdefault(zi, []).append(("b", -round(tj, 5), z0, z1))
                else:
                    out.setdefault(zj, []).append(("a", -round(ti, 5), z0, z1))
    return {zone: sorted(cuts) for zone, cuts in out.items()}


def overlap(first, second):
    """m²: how much two zones of the same stretch share (0: none — as it must be in one layer)."""
    if first.stretch != second.stretch or first.stretch < 0:
        return 0.0
    du = min(first.u1, second.u1) - max(first.u0, second.u0)
    dz = min(first.z1, second.z1) - max(first.z0, second.z0)
    return du * dz if du > 1e-6 and dz > 1e-6 else 0.0
