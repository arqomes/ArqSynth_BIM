"""(0.731) The drains out of the building, their chambers and their air (docs/ARQSYNTH_AUTOMEP.md §7-H; the request's §19 to
§22): how far out the last chamber stands, how high a stack has to open over the roof, where the buried pipes need a chamber
and how big it is, whether the water gets to the public network by its own weight.

The rules are the Portuguese regulation's (DR 23/95: arts. 158, 203, 205, 233, 235, 246 to 250 and 261); the program's own
values say so (TO CONFIRM). Nothing here lifts a pipe against its fall nor takes slope away from it to make it fit: what does
not fit is said, with what there is to study.

Pure Python: plan geometry, metres. The project is read by model/mep_sewer.py."""

import math
from dataclasses import dataclass, field

import numpy as np
import shapely

OVER_ROOF = 0.50            # m: a stack opens this much over a roof (art. 233 n.º 5)
OVER_TERRACE = 2.00         # m: …over a flat one
OVER_HEAD = 1.00            # m: …and over the lintel of any door or window
HEAD_NEAR = 4.00            # m: …nearer than this
FLAT = 0.06                 # a roof that slopes less than this is a terrace (TO CONFIRM)
ROOF_LEAST = 1.80           # m over a storey's level: lower than this, what is over a stack is not its roof
EARTH = 0.40                # m: a buried pipe's axis under the ground outside, at the least (TO CONFIRM)
TO_LIMIT = 0.90             # m: the last chamber's middle from the lot's limit (TO CONFIRM)
YARD_LEAST = 1.50           # m from the wall to the lot's limit: less, and no chamber goes between them (TO CONFIRM)
LINK = 1.00                 # m drawn of the pipe from the last chamber to the public network, when there is no lot to end it
TO_THE_LIMIT = ("public", "shared", "existing")     # what the drains go to that is at the limit of the lot
EVERY = 15.0                # m between two chambers, at the most (art. 246)
MERGE = 0.80                # m: two places that ask for a chamber, nearer than this, share it (TO CONFIRM)
APART = 0.20                # m between two chambers' walls: less, and they are one (TO CONFIRM)
SUMP = 0.10                 # m: a chamber's floor under the pipe's axis
SPARE = 0.15                # m: …and its walls from the pieces that turn or meet in it
STEP = 0.05                 # m: its measures are rounded up to this
SMALLEST = 0.40             # m inside, whatever the depth (TO CONFIRM)
COVER, BASE = 0.08, 0.10    # m thick
PROUD = 0.01                # m: the cover over the ground, and its lid over the cover: never flush with what is round it
DEEP, DEEPER = 1.00, 2.50   # m: from this depth on someone goes down into it (art. 261, 158)
FAR_FOOT = 10.0             # times the stack's diameter: from its foot to the first chamber (art. 236 n.º 2)
FOOT = FAR_FOOT * 0.075     # m: …of a stack of 75 mm, whatever it turns out to be: its chamber does not move when it is sized
BESIDE_FOOT = 0.06          # m: a chamber's wall from the stack's axis, at the least
UNDER = 0.05                # m: rounding, when two heights are compared
SAME = 0.02                 # m: two ends this near are one place
OPENS_IN = ("sanitario", "cozinha", "copa", "lavandaria", "tecnica", "arrumos", "garagem", "vestiario", "circulacao", "entrada",
            "outro")        # the rooms a chamber may open in, with a sealed cover: never one people live or work in


# ---------------------------------------------------------------- the ground and the roof

def _over(triangles, at):
    """[(height, slope)] of the triangles ((n, 3, 3)) over the plan point `at`."""
    p = np.asarray(triangles, float).reshape(-1, 3, 3)
    if not len(p):
        return []
    x, y = float(at[0]), float(at[1])
    a, b, c = p[:, 0], p[:, 1], p[:, 2]
    det = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
    ok = np.abs(det) > 1e-12
    det = np.where(ok, det, 1.0)
    k = ((b[:, 1] - c[:, 1]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (y - c[:, 1])) / det
    m = ((c[:, 1] - a[:, 1]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (y - c[:, 1])) / det
    n = 1.0 - k - m
    out = []
    for i in np.flatnonzero(ok & (k >= -1e-9) & (m >= -1e-9) & (n >= -1e-9)):
        way = np.cross(b[i] - a[i], c[i] - a[i])
        slope = math.hypot(way[0], way[1]) / max(abs(way[2]), 1e-12)
        out.append((float(k[i] * a[i, 2] + m[i] * b[i, 2] + n[i] * c[i, 2]), slope))
    return out


@dataclass
class Cover:
    """What is over a building and round it: what its stacks have to open over, what its buried pipes are under."""
    roofs: object = field(default_factory=lambda: np.zeros((0, 3, 3)))      # (n, 3, 3): the slabs' and roofs' triangles
    ground: object = field(default_factory=lambda: np.zeros((0, 3, 3)))     # …the terrain's and the slabs' outside
    heads: list = field(default_factory=list)       # [(x, y, half its width, z of the lintel)] of the doors and windows
    street: float = 0.0                             # z the depths are counted from: the ground floor's level

    def roof(self, at, over):
        """(the height of the highest surface over the point and over the height `over`, its slope), or None."""
        found = [f for f in _over(self.roofs, at) if f[0] > over]
        return max(found) if found else None

    def earth(self, at):
        """The ground's height at a point outside, or None: the model does not have it."""
        found = [z for z, _slope in _over(self.ground, at)]
        return max(found) if found else None


@dataclass
class Site:
    """Where the buried pipes run: the building over them and the ground beside it."""
    cover: Cover
    floor: float                                    # z of the lowest storey
    footprint: object = None                        # shapely
    rooms: list = field(default_factory=list)       # [(shapely polygon, use)] of the lowest storey
    taken: list = field(default_factory=list)       # [shapely polygon] what stands on the ground or that floor: no lid opens under it
    under: list = field(default_factory=list)       # …and what goes down into the ground: no chamber is dug there

    def where(self, at):
        """"" outside | "room": where a chamber may be opened | "living" | "wall"."""
        p = shapely.Point(at[:2])
        if self.footprint is None or not self.footprint.intersects(p):
            return ""
        use = next((use for room, use in self.rooms if room.contains(p)), None)
        return "wall" if use is None else "room" if use in OPENS_IN else "living"

    def opens(self, at, side, angle):
        """Whether a chamber `side` m wide may be there: its lid can be lifted — none of it under a wall nor under what stands
        there — and it is dug through no footing, column or shaft."""
        def square(half):
            return shapely.Polygon(_turn([(-half, -half), (half, -half), (half, half), (-half, half)], -angle) + np.asarray(at[:2], float))
        lid, body = square(min(0.60, side) / 2), square(side / 2)
        return all(self.where(p) in ("", "room") for p in lid.exterior.coords[:-1]) and not any(t.intersects(lid) for t in self.taken) \
            and not any(u.intersects(body) for u in self.under)

    def earth(self, at):
        """The ground's height outside; None in the building, or where the model does not have it."""
        return None if self.where(at) else self.cover.earth(at)

    def top(self, at):
        """z of what a chamber there is closed at: the ground's, the floor's; the street's level when the ground is not known."""
        if self.where(at):
            return self.floor
        found = self.cover.earth(at)
        return self.cover.street if found is None else found


def opens_at(cover, at, over, least, terrace=True):
    """(the height a stack at `at` opens at, why): "roof" | "terrace" | "opening" (a door or window near it) | "none" — no
    roof over it in the model: `least`, over the last storey. over: only what is higher than this is its roof; terrace: a flat
    roof is one people may go on (False: the architect says not)."""
    found = cover.roof(at, over) if cover is not None else None
    if found is None:
        return least, "none"
    flat = found[1] < FLAT
    z, why = found[0] + (OVER_TERRACE if flat and terrace else OVER_ROOF), "terrace" if flat and terrace else "roof"
    near = [head for x, y, half, head in cover.heads if math.dist((x, y), at[:2]) - half < HEAD_NEAR]
    if near and max(near) + OVER_HEAD > z:
        z, why = max(near) + OVER_HEAD, "opening"
    return round(z, 3), why


def fits(z_end, street, depth):
    """How much (m) the drains miss the network they go to, `depth` under the ground floor: 0 when they fall to it."""
    short = (street - depth) - z_end
    return short if short > UNDER else 0.0


# ---------------------------------------------------------------- the buried pipes

@dataclass
class Node:
    """A place on the buried pipes."""
    at: tuple                           # (x, y, z of the axis)
    kind: str                           # "foot" (a stack comes down) | "turn" | "join" | "end" (where they leave) | "way"
    #                                     (nothing changes there: one more, for the distance) | "through"
    piece: object = None                # whatever the caller tells it by


@dataclass
class Lines:
    nodes: list = field(default_factory=list)
    pipes: list = field(default_factory=list)       # [(node, node, whatever the caller tells it by)], the way the water goes


def lines_of(runs):
    """The Lines of a layout's collectors: runs [(points (x, y, z) from the stack down, the index of the run it ends on or
    None)]."""
    out, index = Lines(), {}

    def node(p, kind):
        key = tuple(round(float(v), 3) for v in p[:2])
        if key not in index:
            index[key] = len(out.nodes)
            out.nodes.append(Node(tuple(map(float, p)), kind))
        elif kind in ("join", "end"):
            out.nodes[index[key]].kind = kind
        return index[key]
    ends = {k: [r[0][-1] for r in runs if r[1] == k] for k in range(len(runs))}
    for k, (points, into) in enumerate(runs):
        chain = []
        for a, b in zip(points, points[1:]):
            on = sorted((math.dist(a[:2], p[:2]), p) for p in ends[k] if _between(a, b, p))
            chain += [(a, None)] + [(p, "join") for _d, p in on]
        chain.append((points[-1], "join" if into is not None else "end"))
        at = [node(p, kind or ("foot" if i == 0 else "turn")) for i, (p, kind) in enumerate(chain)]
        out.pipes += [(i, j, None) for i, j in zip(at, at[1:]) if i != j]
    return out


def _between(a, b, p):
    d, length = np.subtract(b[:2], a[:2]), math.dist(a[:2], b[:2])
    if length < 1e-9:
        return False
    along = float(np.dot(np.subtract(p[:2], a[:2]), d)) / length
    away = abs(float(d[0] * (p[1] - a[1]) - d[1] * (p[0] - a[0]))) / length
    return away < SAME and SAME < along < length - SAME


# ---------------------------------------------------------------- the chambers

def side_for(deep):
    """m: the least inner side of a chamber `deep` m from its cover to its floor (art. 261; from 1 m on, art. 158)."""
    if deep >= DEEPER:
        return 1.25
    if deep >= DEEP:
        return 1.00
    return _up(max(SMALLEST, 0.8 * deep))


def _up(value, step=STEP):
    return round(math.ceil(round(value / step, 6)) * step, 4)


def wall_of(deep):
    """m: how thick its walls are (TO CONFIRM)."""
    return 0.10 if deep < DEEP else 0.15


def outer(side, deep):
    return round(side + 2 * wall_of(deep), 4)


def boxes(side, deep):
    """A chamber's body as core/appliances.boxes gives an appliance's (its frame: x along its width, y out from its back, z up
    from the ground): its walls, hollow, its floor, its cover and the lid that is lifted."""
    wall, w = wall_of(deep), outer(side, deep)
    hole = (wall, wall, w - wall, w - wall)
    lid = min(0.60, side) / 2
    return [(0.0, 0.0, -deep - BASE, w, w, -COVER, [hole]), (*hole[:2], -deep - BASE, *hole[2:], -deep),
            (0.0, 0.0, -COVER, w, w, PROUD), (w / 2 - lid, w / 2 - lid, PROUD, w / 2 + lid, w / 2 + lid, 2 * PROUD)]


@dataclass
class Spot:
    """A chamber there has to be."""
    at: tuple                           # its middle in plan
    top: float                          # z of the ground there
    deep: float                         # m from its cover to its floor
    side: float                         # m inside
    nodes: list = field(default_factory=list)       # the places it takes in
    kind: str = "turn"                  # "end" | "join" | "turn" | "way" | "air" (by a stack's foot): why it is there
    sealed: bool = False                # in the building: with a sealed cover


@dataclass
class Fault:
    code: str                           # "living" | "wall": one is wanted there and does not go there | "far": too far from
    #                                     the last one | "shut": there, but it cannot be opened, or is dug into something
    at: tuple = None
    data: dict = field(default_factory=dict)


_RANK = {"end": 0, "join": 1, "turn": 2, "way": 3, "air": 4}


def spots(lines, angle, site, fixed=()):
    """([Spot], [Fault]) of the buried pipes `lines` (a tree, the way the water goes): one where they turn, where they meet,
    where they leave, and none farther than EVERY from the next — the foot of a stack inside the building has a cleanout
    instead (art. 235), and one near it where its lid can be lifted: the collector gets its air there (art. 236 n.º 2). angle: the
    building's axis; fixed: [whether it takes in these places] of the chambers that stay whatever is found."""
    place_at = site.where
    nodes, pipes, faults = list(lines.nodes), list(lines.pipes), []
    into = {i: [] for i in range(len(nodes))}
    for a, b, _key in pipes:
        into[b].append(a)
    where = [place_at(n.at) for n in nodes]
    wants = [n.kind in _RANK or n.kind == "foot" and not where[i] for i, n in enumerate(nodes)]
    for i, n in enumerate(nodes):
        if wants[i] and where[i] in ("living", "wall"):
            wants[i] = False
            faults.append(Fault(where[i], n.at, {"node": i}))
    # one more wherever the last access is farther than EVERY
    last, extra = {}, []                            # node -> how far the farthest access up from it is
    for i in _down(len(nodes), pipes):
        last[i] = 0.0 if wants[i] or nodes[i].kind == "foot" else max((last[a] + _length(nodes, a, i) for a in into[i]), default=0.0)
        for _a, b, key in [p for p in pipes if p[0] == i]:
            length, before = _length(nodes, i, b), last[i]
            count = max(math.ceil(round((before + length) / EVERY, 6)) - 1, 0)
            for k in range(1, count + 1):
                s = (before + length) * k / (count + 1) - before
                if s < MERGE:
                    continue
                p = tuple(float(u + (v - u) * s / length) for u, v in zip(nodes[i].at, nodes[b].at))
                kind = place_at(p)
                if kind in ("living", "wall"):
                    faults.append(Fault("far", p, {"length": before + length}))
                else:
                    extra.append(Node(p, "way", key))
    nodes += extra
    where += [place_at(n.at) for n in extra]
    wants += [True] * len(extra)

    def spot(group):
        kind = min((nodes[i].kind for i in group), key=lambda k: _RANK.get(k, 2))
        one = around([nodes[i].at for i in group], angle, site, "turn" if kind == "foot" else kind, bool(where[group[0]]))
        one.nodes = sorted(i for i in group if i < len(lines.nodes) or nodes[i].kind == "air")
        return one

    def joined(out):
        while True:                                 # (the nearest two that would share a wall, first)
            near = min(((math.dist(a.at, b.at), i, j) for i, a in enumerate(out) for j, b in enumerate(out)
                        if i < j and a.sealed == b.sealed and _one(a, b, angle)), default=None)
            if near is None:
                return out
            _d, i, j = near
            both = out[i].nodes + out[j].nodes
            out = [s for k, s in enumerate(out) if k not in (i, j)] + [spot(both)]
    out = joined([spot([i]) for i in range(len(nodes)) if wants[i]])
    for i, n in enumerate(lines.nodes):             # a stack's foot in the building, far from any
        if n.kind != "foot" or wants[i]:
            continue
        held = [lambda p, s=s: holds(s.side, s.deep, s.at, angle, [p]) for s in out] + [lambda p, f=f: f([p]) for f in fixed]
        far = down_to(lines, i, lambda p: any(h(p) for h in held))
        if far is not None and far <= FOOT:
            continue
        p = _by_foot(lines, i, angle, site)
        if p is not None:
            nodes.append(Node(p, "air"))
            where.append(place_at(p))
            out = joined(out + [spot([len(nodes) - 1])])
    for s in out:
        s.nodes = [i for i in s.nodes if i < len(lines.nodes)]
        if not site.opens(s.at, s.side, angle):
            faults.append(Fault("shut", (*s.at, s.top), {}))
    return sorted(out, key=lambda s: (_RANK[s.kind], s.at)), faults


def down_to(lines, start, held, step=0.02):
    """m along the pipes from a node down to the first place `held` says a chamber takes in; None: none does."""
    far, at = 0.0, start
    for _k in range(len(lines.nodes) + 1):
        if held(lines.nodes[at].at):
            return far
        to = next((j for i, j, _g in lines.pipes if i == at), None)
        if to is None:
            return None
        a, b = np.array(lines.nodes[at].at), np.array(lines.nodes[to].at)
        length = float(np.linalg.norm(b - a))
        hit = next((s for s in np.arange(0.0, length, step) if held(a + (b - a) * s / max(length, 1e-9))), None)
        if hit is not None:
            return far + float(hit)
        far, at = far + length, to
    return None


def _by_foot(lines, foot, angle, site):
    """Where on the pipe that leaves a stack's foot a chamber can be, beside the stack and no farther than FOOT; None: nowhere."""
    base, at, far = np.array(lines.nodes[foot].at), foot, 0.0
    while far < FOOT + 1.0:
        to = next((j for i, j, _g in lines.pipes if i == at), None)
        if to is None:
            return None
        a, b = np.array(lines.nodes[at].at), np.array(lines.nodes[to].at)
        length = float(np.linalg.norm(b - a))
        for s in np.arange(0.0, length, STEP):
            p = a + (b - a) * s / max(length, 1e-9)
            if site.where(p) not in ("", "room"):
                continue
            one = around([p], angle, site)
            half = outer(one.side, one.deep) / 2
            off = np.abs(_turn([base[:2] - p[:2]], angle)[0]).max() - half      # (from the stack to the chamber's wall)
            if off > FOOT:
                return None
            if off >= BESIDE_FOOT and site.opens(p, one.side, angle):
                return tuple(float(v) for v in p)
        far, at = far + length, to
    return None


def _one(a, b, angle):
    """Whether two chambers are so near that they are to be one."""
    if math.dist(a.at, b.at) < MERGE:
        return True
    dx, dy = np.abs(_turn([np.subtract(a.at, b.at)], angle)[0])
    return bool(max(dx, dy) < (outer(a.side, a.deep) + outer(b.side, b.deep)) / 2 + APART)


def around(points, angle, site, kind="turn", sealed=False):
    """The Spot of a chamber round these places [(x, y, z of the pipe's axis)]."""
    turned = _turn([p[:2] for p in points], angle)
    lo, hi = turned.min(axis=0), turned.max(axis=0)
    at = tuple(float(v) for v in _turn([(lo + hi) / 2], -angle)[0])
    top, low = float(site.top(at)), min(p[2] for p in points)
    deep = _up(max(top - low + SUMP, SMALLEST))
    side = max(side_for(deep), _up(float(max(hi - lo)) + 2 * SPARE) if len(points) > 1 else 0.0)
    return Spot(at, top, deep, round(side, 4), [], kind, sealed)


def _turn(points, angle):
    c, s = math.cos(-angle), math.sin(-angle)
    return np.asarray(points, float).reshape(-1, 2) @ np.array(((c, s), (-s, c)))


def _length(nodes, a, b):
    return math.dist(nodes[a].at, nodes[b].at)


def _down(n, pipes):
    """The nodes from the stacks down: each after those that run into it."""
    left = {i: 0 for i in range(n)}
    for _a, b, _key in pipes:
        left[b] += 1
    out, ready = [], [i for i in range(n) if not left[i]]
    while ready:
        i = ready.pop(0)
        out.append(i)
        for a, b, _key in pipes:
            if a == i:
                left[b] -= 1
                if not left[b]:
                    ready.append(b)
    return out


def holds(side, deep, at, angle, points):
    """Whether a chamber — its inner side, its depth, its middle, its angle (radians) — takes in all these places (x, y)."""
    d = _turn([np.subtract(p[:2], at[:2]) for p in points], angle)
    return bool((np.abs(d) <= outer(side, deep) / 2 + 1e-6).all())
