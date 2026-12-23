"""(0.735) Solar energy: where panels and hot water collectors go on the roofs, and how many are asked for (docs/ARQSYNTH_AUTOMEP.md
§7-L; the request's §37). Pure geometry and numbers: no model, no interface.

- How many: by the energy the building uses in a year and what each panel gives there — the sun of its place (core/mep/sky.Year), the way
  its roof faces and slopes, what shades it —, or as many as the architect says. Never by the room there is on the roof: the roof only says
  when they do not all fit.
- Where: on a pitched roof, lying on it, in rows along the eaves; on a flat one, tilted, facing the equator as near as the building's own
  directions let them, the rows far enough apart not to shade each other in the middle of the shortest day. Off the edges and off what
  stands there. The planes that give the most go first, those with room for a single panel and those that give little last; what loses too
  much light to what stands around is left out.

What a panel is — its power, its size — is the maker's: it is given, never made up. The losses (RATIO), a collector's yield and the share
of the hot water it is to warm are the program's, told with the result."""

import math
from dataclasses import dataclass, field, replace

import numpy as np
from shapely.affinity import affine_transform
from shapely.geometry import Polygon, box

from . import sky

PANEL, COLLECTOR, INVERTER, BATTERY = "pv_panel", "solar_collector", "inverter", "solar_battery"
SIZES = {PANEL: (1.13, 1.76), COLLECTOR: (1.10, 2.00)}      # m: the short side, the long one, when nobody says
EDGE = {False: 0.30, True: 0.80}    # m kept from the edge: of a pitched roof's plane, of a flat roof (one walks there)
CLEAR = 0.30                        # …from what stands on it
JOINT = 0.02                        # …between two panels side by side
SAME = 0.03                         # m: a panel that stays this near a place of the rows is in it
UP = 0.12                           # m: a pitched roof's panels over its plane (the tiles, the rails)
LIFT = 0.15                         # m: a flat roof's lower edge over it
WALK = 0.50                         # m clear between two rows on a flat roof, at the least
TILTS = (10, 15, 20, 25, 30, 35)    # degrees on a flat roof (flatter, they do not wash themselves; steeper, the wind)
HOURS = (10.0, 11.0, 12.0, 13.0, 14.0)      # solar time: when no row is to shade the next on the shortest day
LIT = 0.80                          # a place that loses more of the straight light than what this leaves is not used
POOR = 0.80                         # a plane that gives less than this of the best there is on that place goes last, and is told
ENOUGH = 0.95                       # …another plane is not started for what is left over this of what was asked for
RATIO = 0.75                        # what is left of the panels' power after heat, wires, inverter and dirt
YIELD = 0.40                        # how much of the sun on a collector goes to the water, on a year's average
FRACTION = 0.70                     # the share of a year's hot water that is asked of the collectors
WALL = {INVERTER: (0.45, 0.20, 0.55, 1.60), BATTERY: (0.65, 0.22, 0.75, 0.55)}      # m: along, out, high; its middle over the floor
WEIGHT = (12.0, 20.0)               # kg/m² of panel with what holds it, as it is told; ballast is not in it


@dataclass
class Face:
    """A plane of a roof, open to the sky."""
    id: str                         # the roof's GlobalId
    ring: Polygon                   # in plan
    at: tuple                       # a point on it (x, y, z)
    tilt: float = 0.0               # degrees
    azimuth: float = 180.0          # the way it falls: from the north by the east
    flat: bool = False
    blocked: list = field(default_factory=list)     # [polygon] of what stands on it, over it
    stay: list = field(default_factory=list)        # [Spot] (0.736) of the panels on it that are not to be touched: locked, moved, put by hand


@dataclass
class Spot:
    kind: str
    face: int
    at: tuple                       # the middle of its underside
    turn: float                     # degrees of its long rows from the red axis
    tilt: float
    azimuth: float
    size: tuple                     # along the row, up the slope
    row: int = 0
    lit: float = 1.0                # the share of the straight light it gets
    sun: float = 0.0                # kWh/m² in a year
    taken: bool = False             # (0.736: a panel that stays is there already)


@dataclass
class Plan:
    spots: list = field(default_factory=list)
    notes: list = field(default_factory=list)       # [(code, {…})]
    wanted: dict = field(default_factory=dict)      # {kind: how many were asked for, None: it cannot be said}
    room: dict = field(default_factory=dict)        # {kind: how many the roofs have room for}
    left_out: int = 0                               # places the architect took one away from


# ---------------------------------------------------------------- how many

def panel_energy(watts, sun):
    """kWh a year of a panel of that power (W) under that sun (kWh/m² a year on its plane)."""
    return watts / 1000.0 * sun * RATIO


def collector_energy(size, sun):
    return size[0] * size[1] * sun * YIELD


# ---------------------------------------------------------------- one roof plane

def frame(azimuth):
    """(along a row, up the slope) in plan, of what faces that way."""
    a = math.radians(azimuth)
    up = np.array((-math.sin(a), -math.cos(a)))
    return np.array((up[1], -up[0])), up


def facing(latitude, turn):
    """The way a flat roof's panels face: of the building's own directions, the nearest to the equator."""
    to = 180.0 if latitude >= 0 else 0.0
    base = (90.0 - math.degrees(turn)) % 90.0               # (a direction of its walls, from the north by the east)
    return min(((base + 90.0 * k) % 360.0 for k in range(4)), key=lambda a: (round(abs((a - to + 180.0) % 360.0 - 180.0), 6), a))


def pitch(latitude, azimuth, tilt, depth):
    """m in plan from a row to the next: no shade on it at HOURS of the shortest day, and room to go by."""
    month, worst = (12 if latitude >= 0 else 6), 0.0
    high = depth * math.sin(math.radians(tilt))
    for hour in HOURS:
        alt, way = sky.position(latitude, month, hour)
        if alt > 1.0:
            worst = max(worst, high * math.cos(math.radians(way - azimuth)) / math.tan(math.radians(alt)))
    return depth * math.cos(math.radians(tilt)) + max(worst, WALK)


def _spans(allowed, low, high, width):
    """[(from, to)] along a row between two heights where a panel `width` wide may be, whole."""
    a0, _b0, a1, _b1 = allowed.bounds
    bad = box(a0, low, a1, high).difference(allowed)
    taken = sorted((g.bounds[0], g.bounds[2]) for g in getattr(bad, "geoms", [bad]) if g.geom_type == "Polygon" and g.area > 1e-6)
    out, at = [], a0
    for lo, hi in [*taken, (a1, a1)]:
        if lo - at >= width - 1e-6:
            out.append((at, lo))
        at = max(at, hi)
    return out


def _columns(rows, width, line=()):
    """The rows' places on one set of columns — the one that holds the most, those of the panels that stay (`line`, their middles) before
    others as good: {row: [the middles]}."""
    step, best = width + JOINT, None
    whole = [(hi - lo, lo, hi) for spans in rows for lo, hi in spans]
    phases = []
    for length, lo, hi in sorted(whole, key=lambda s: (-round(s[0], 3), s[1])):
        n = int((length + JOINT + 1e-6) // step)
        phase = ((lo + hi) / 2.0 - (n - 1) * step / 2.0) % step
        if not any(min(abs(phase - p), step - abs(phase - p)) < 0.01 for p in phases):
            phases.append(phase)
    near = lambda a, b: min(abs(a - b), step - abs(a - b)) < 0.01       # noqa: E731
    first = [next((p for p in phases if near(p, at % step)), at % step) for at in line]
    phases = list(dict.fromkeys(first + phases))
    for phase in phases[:12]:
        found = []
        for spans in rows:
            row = []
            for lo, hi in spans:
                k = math.ceil((lo + width / 2.0 - phase) / step - 1e-6)
                while phase + k * step + width / 2.0 <= hi + 1e-6:
                    row.append(phase + k * step)
                    k += 1
            found.append(row)
        if best is None or sum(map(len, found)) > sum(map(len, best)):
            best = found
    return best or [[] for _ in rows]


def _grid(allowed, size, deep, step, line=()):
    """([each row's lower edge], [its places' middles]) of the rows that hold the most in what is allowed (the red axis along the rows).
    line: [(along, up)] the middles of the panels that stay, to go on from."""
    _a0, b0, _a1, b1 = allowed.bounds
    if b1 - b0 < deep:
        return [], []
    best, spare = None, (b1 - b0 - deep) % step
    starts = [0.0, spare / 2.0, spare, spare / 4.0, 3.0 * spare / 4.0]          # (from the top, in the middle, from the eave)
    near = lambda a, b: min(abs(a - b), step - abs(a - b)) < 0.005      # noqa: E731
    wanted = [(b1 - deep / 2.0 - up) % step for _along, up in line]
    for start in dict.fromkeys([next((s for s in starts if near(s, w)), w) for w in wanted] + starts):
        lows = np.arange(b1 - start - deep, b0 - 1e-6, -step)
        found = _columns([_spans(allowed, float(low), float(low) + deep, size[0]) for low in lows], size[0], [a for a, _up in line])
        if best is None or sum(map(len, found)) > sum(map(len, best[1])):
            best = (lows, found)
    return best


def cells(face, size, latitude, tilt=None, azimuth=None, kind=None):
    """[row: [(the middle in plan (2,), whether a panel that stays is there)]] of the places for a panel (along, up the slope) on a face, the
    highest row first. (0.736) A panel that stays keeps its place in the rows when it is in one, so that the others keep theirs; out of
    them, the rows go on from it, as near to it as to each other."""
    tilt, azimuth = face.tilt if tilt is None else tilt, face.azimuth if azimuth is None else azimuth
    along, up = frame(azimuth)
    inside = face.ring.buffer(-EDGE[face.flat], join_style=2)
    for b in face.blocked:
        inside = inside.difference(b.buffer(CLEAR, join_style=2))
    stay = []                                               # [(along, up, half its width, half its depth, whether of this very size)]
    for s in face.stay:
        if s.kind == kind and abs((s.azimuth - azimuth + 180.0) % 360.0 - 180.0) < 1.0 and abs(s.tilt - tilt) < 1.0:
            p = seat(face, s)
            stay.append((float(p @ along), float(p @ up), s.size[0] / 2.0, s.size[1] / 2.0 * math.cos(math.radians(s.tilt)),
                         max(abs(a - b) for a, b in zip(s.size, size)) < 0.01))
        else:                                               # (turned another way, or of another kind: as anything that stands there)
            inside = inside.difference(outline(s, seat(face, s)).buffer(CLEAR, join_style=2))
    if inside.is_empty:
        return []
    allowed = affine_transform(inside, (along[0], along[1], up[0], up[1], 0.0, 0.0))
    deep = size[1] * math.cos(math.radians(tilt))
    step = pitch(latitude, azimuth, tilt, size[1]) if face.flat else deep + JOINT
    line = []
    while True:
        lows, found = _grid(allowed, size, deep, step, line)
        places = [(low + deep / 2.0, a) for low, row in zip(lows, found) for a in row]
        out = [s for s in stay if not (s[4] and any(math.hypot(s[0] - a, s[1] - b) < SAME for b, a in places))]
        if not out:
            break
        stay = [s for s in stay if s not in out]
        line += [s[:2] for s in out if s[4]]
        for a, b, w, d, _same in out:                       # (out of the rows: they keep off it as off each other)
            w, d = w + JOINT - 0.002, d + step - deep - 0.002
            allowed = allowed.difference(box(a - w, b - d, a + w, b + d))
        if allowed.is_empty:
            return []
    return [[(along * a + up * (low + deep / 2.0), any(math.hypot(s[0] - a, s[1] - low - deep / 2.0) < SAME for s in stay)) for a in row]
            for low, row in zip(lows, found) if row]


def _spots(k, face, kind, size, latitude, yearly):
    """The best way of putting the panels on a face — upright or lying —: [Spot], the highest row first."""
    tilt, azimuth = face.tilt, face.azimuth
    ways = [size, size[::-1]]
    if face.flat:
        azimuth = face.azimuth
        tilt, ways = sky.best_tilt(latitude, yearly, azimuth, TILTS), [size[::-1]]          # (lying: lower, less wind)
    free = lambda rows: sum(not taken for row in rows for _p, taken in row)             # noqa: E731
    way, rows = max(((way, cells(face, way, latitude, tilt, azimuth, kind)) for way in ways),
                    key=lambda x: (any(taken for row in x[1] for _p, taken in row), free(x[1])))        # (as those that stay in the rows)
    along, up = frame(azimuth)
    slope, out = math.radians(tilt), []
    normal = np.array((*(-up * math.sin(slope)), math.cos(slope)))
    for row, places in enumerate(rows):
        for p, taken in places:
            if face.flat:
                at = np.array((*p, face.at[2] + LIFT + way[1] / 2.0 * math.sin(slope)))
            else:
                at = np.array((*p, face.at[2] + float(np.dot(p - np.asarray(face.at[:2]), up)) * math.tan(slope))) + normal * UP
            out.append(Spot(kind, k, tuple(map(float, at)), math.degrees(math.atan2(along[1], along[0])) + 0.0, float(tilt), float(azimuth), way, row, taken=taken))
    return out


# ---------------------------------------------------------------- which of them

def pick(spots, n):
    """n of a face's free places: as few rows as hold them, the panels shared by the rows and in the middle of them — those that stay in
    the rows counted among them."""
    rows, ask, n = {}, n, n + sum(s.taken for s in spots)
    for s in spots:
        rows.setdefault(s.row, []).append(s)
    order, chosen, room = sorted(rows), [], 0
    for r in order:
        if room >= n:
            break
        chosen.append(r)
        room += len(rows[r])
    n, quota = min(n, room), dict.fromkeys(chosen, 0)
    while sum(quota.values()) < n:
        for r in chosen:
            if quota[r] < len(rows[r]) and sum(quota.values()) < n:
                quota[r] += 1
    if not chosen:
        return []
    along = np.array((math.cos(math.radians(spots[0].turn)), math.sin(math.radians(spots[0].turn))))
    at = lambda s: float(np.dot(s.at[:2], along))                       # noqa: E731
    narrow = min(chosen, key=lambda r: (len(rows[r]), r))
    middle = float(np.mean([at(s) for s in rows[narrow]]))
    out = []
    for r in chosen:
        out += sorted(sorted(rows[r], key=lambda s: (round(abs(at(s) - middle), 3), at(s)))[:quota[r]], key=at)
    out = [s for s in out if not s.taken]
    if len(out) > ask:                                      # (one that stays is not among them: the farthest from the middle is too many)
        some = sorted(out, key=lambda s: (s.row, round(abs(at(s) - middle), 3), at(s)))[:ask]
        out = [s for s in out if s in some]
    return out


def _fill(plan, faces, kind, size, latitude, yearly, shade, energy, target, count, dropped, there=0.0):
    """The panels of a kind on the faces: as many as `count`, or as give `target` kWh a year (None both: none) besides the `there` kWh of
    those that stay."""
    by_face, best, dark = [], 0.0, {}
    places = [(k, face, _spots(k, face, kind, size, latitude, yearly)) for k, face in enumerate(faces)]
    every = [s.at for _k, _face, spots in places for s in spots if not s.taken]
    slack = (1.0 - ENOUGH) * ((target or 0.0) + there) + 1e-6
    light = iter(shade(every) if shade is not None and every else [None] * len(every))         # (all of them at once: it is what takes long)
    for k, face, spots in places:
        if all(s.taken for s in spots):
            continue
        year = sky.Year(latitude, yearly, spots[0].tilt, spots[0].azimuth)
        straight = sum(year.beam.values()) or 1.0
        for s in spots:
            seen = None if s.taken else next(light)
            s.sun = year.total(seen)
            s.lit = 1.0 if seen is None else sum(v * seen.get(key, 1.0) for key, v in year.beam.items()) / straight
        good = [s for s in spots if s.lit >= LIT]
        if len(good) < len(spots):
            dark[k] = len(spots) - len(good)
        if not all(s.taken for s in good):
            by_face.append((float(np.mean([s.sun for s in good if not s.taken])), k, good))
    way = 180.0 if latitude >= 0 else 0.0
    top = sky.Year(latitude, yearly, sky.best_tilt(latitude, yearly, way, TILTS), way).total()
    by_face.sort(key=lambda x: (x[0] < POOR * top, len(x[2]) < 2, -round(x[0] / 50.0), -len(x[2]), x[1]))    # (as good as each other: the one with more room)
    plan.room[kind] = sum(not s.taken for x in by_face for s in x[2])
    left, wanted, made = target, count, []
    for sun, _k, good in by_face:
        best = max(best, sun)
        if count is not None:
            got = pick(good, count - len(made))
        elif target is not None and left > slack:
            free = sum(not s.taken for s in good)
            n = max(1, min(free, math.ceil(left / max(energy(size, max(s.sun for s in good)), 1e-6) - 1e-9)))
            got = pick(good, n)
            while sum(energy(size, s.sun) for s in got) < left - 1e-6 and n < free:
                n += 1
                got = pick(good, n)
            left -= sum(energy(size, s.sun) for s in got)
        else:
            break
        made += got
    if count is None and target is not None:
        short = left > slack
        wanted = len(made) + (math.ceil(left / max(energy(size, best), 1e-6) - 1e-6) if short and best else 0)
        if short and not best:
            wanted = None
    plan.wanted[kind] = wanted
    used = {s.face for s in made}                           # (of the planes used — or of all, when the panels do not all fit)
    plan.notes += [("shaded", {"roof": faces[k].id, "n": n, "kind": kind}) for k, n in dark.items()
                   if k in used or wanted is None and target or wanted is not None and wanted > len(made)]
    if wanted is not None and wanted > len(made):
        plan.notes.append(("no_room", {"kind": kind, "n": len(made), "of": wanted}))
    for k in dict.fromkeys(s.face for s in made):
        mine = [s.sun for s in made if s.face == k]
        if float(np.mean(mine)) < POOR * top:
            plan.notes.append(("poor", {"roof": faces[k].id, "n": len(mine), "kind": kind, "less": round(100 - 100 * float(np.mean(mine)) / top)}))
    kept = []
    for s in made:
        if any(kind == d[0] and math.dist(s.at[:2], d[1]) < 0.40 for d in dropped):
            plan.left_out += 1
        else:
            kept.append(s)
    plan.spots += kept
    return kept


def layout(faces, latitude, yearly, asked, shade=None, dropped=()):
    """The Plan of the roofs. asked: [(kind, size, energy: (size, sun) -> kWh a year, target kWh or None, count or None[, the kWh of those that
    stay])] in the order they choose; shade: ([(x, y, z)]) -> [{(month, hour): the share of the light}]; dropped: [(kind, (x, y))] the architect took away.
    yearly: kWh/m² on the flat, or None — then the planes are chosen as under an even sky of the place's own clearness."""
    plan, faces = Plan(), [replace(f, blocked=list(f.blocked)) for f in faces]
    even = yearly if yearly else 0.55 * sum(h * n for h, n in zip(sky.above(latitude), sky.LONG))
    for kind, size, energy, target, count, *there in asked:
        made = _fill(plan, faces, kind, size, latitude, even, shade, energy, target, count, dropped, *there)
        for s in made:                                      # (the next kind keeps off these)
            faces[s.face].blocked.append(outline(s, seat(faces[s.face], s)))
    return plan


def seat(face, spot):
    """Where a panel is on its plane, in plan: on a pitched roof it stands over it, square to it, and so a little down the slope."""
    p = np.asarray(spot.at[:2], float)
    return p if face.flat else p + frame(spot.azimuth)[1] * UP * math.sin(math.radians(spot.tilt))


def outline(spot, at=None):
    """A panel's outline in plan (shapely); at: its middle, where it is unless told."""
    along, up = frame(spot.azimuth)
    w, d = spot.size[0] / 2.0, spot.size[1] / 2.0 * math.cos(math.radians(spot.tilt))
    p = np.asarray(spot.at[:2] if at is None else at, float)
    return Polygon([tuple(p + along * a * w + up * b * d) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))])


# ---------------------------------------------------------------- the shade

def lit(points, ways, triangles):
    """(points × ways) True where the light comes straight: nothing of the triangles (N, 3, 3) is between a point and the sun (each way:
    (3,), up positive)."""
    points, triangles = np.asarray(points, float).reshape(-1, 3), np.asarray(triangles, float).reshape(-1, 3, 3)
    out = np.ones((len(points), len(ways)), bool)
    triangles = triangles[triangles[:, :, 2].max(axis=1) > points[:, 2].min() + 0.02] if len(points) and len(triangles) else triangles
    if not len(points) or not len(triangles):
        return out
    corners = [[np.ascontiguousarray(triangles[:, k, m]) for m in range(3)] for k in range(3)]
    for j, way in enumerate(ways):
        slip = np.array(way[:2], float) / float(way[2])         # (all brought to the ground along the light)
        here = points[:, :2] - slip * points[:, 2:]
        near, flat = np.ones(len(triangles), bool), []
        for m in range(2):                                      # (only what is over one of the points, along it)
            v = [corners[k][m] - slip[m] * corners[k][2] for k in range(3)]
            near &= np.maximum(np.maximum(v[0], v[1]), v[2]) >= here[:, m].min()
            near &= np.minimum(np.minimum(v[0], v[1]), v[2]) <= here[:, m].max()
            flat.append(v)
        if not near.any():
            continue
        a, b, c = (np.stack([flat[0][k][near], flat[1][k][near]], axis=1) for k in range(3))
        za, zb, zc = (corners[k][2][near] for k in range(3))
        det = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
        fine = np.abs(det) > 1e-10
        a, b, c, za, zb, zc, det = (x[fine] for x in (a, b, c, za, zb, zc, det))
        if not len(a):
            continue
        dx, dy = here[:, None, 0] - a[None, :, 0], here[:, None, 1] - a[None, :, 1]
        u = (dx * (c[:, 1] - a[:, 1]) - dy * (c[:, 0] - a[:, 0])) / det
        v = (dy * (b[:, 0] - a[:, 0]) - dx * (b[:, 1] - a[:, 1])) / det
        z = za + u * (zb - za) + v * (zc - za)
        out[:, j] = ~np.any((u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9) & (z > points[:, None, 2] + 0.02), axis=1)
    return out
