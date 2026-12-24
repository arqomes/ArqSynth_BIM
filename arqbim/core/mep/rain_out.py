"""(0.742) Where a building's rainwater goes from the foot of its downpipes (docs/ARQSYNTH_AUTOMEP.md §7-Q; the request's §23): the buried
collectors round the building to the last chamber, their heights, their diameters, their chambers and, when there is one, the pipe that goes
on to what the architect says takes the water. Pure geometry and numbers, nothing of the project's.

The collectors are a tree grown from the way out (core/mep/routes.py), never under the building and never out of the lot. One slope all
along; the whole of it is laid lower when it has to pass under another pipe — never lifted against its fall, nor given less slope to fit.
Each pipe is sized full (art. 246.º 5 of DR 23/95) for the water of the downpipes that come into it, never thinner than what it takes in.
The chambers are core/mep/sewer.spots', one by each downpipe among them.

What is of the regulation says its article; the rest is TO CONFIRM (docs/VALORES-A-CONFIRMAR.md §34)."""

import math
from dataclasses import dataclass, field, replace

import numpy as np
import shapely

from .. import drainage as dr
from . import plumbing as pl
from . import routes as rt
from . import sewer as sw

PIPES = (("esgoto_110", 0.110), ("esgoto_125", 0.125), ("esgoto_160", 0.160), ("esgoto_200", 0.200))   # none under 100 mm (art. 247.º)
LINK_LEAST = 0.125                  # m: the pipe to the public network is no thinner (art. 146.º)
SLOPE = 0.010                       # the fall they are laid to…
SLOPES = (0.005, 0.040)             # …and what the regulation lets it be (art. 246.º 2 and 3)
EARTH = 0.50                        # m from the ground to their axis, at the least: TO CONFIRM
EARTH_STREET = 0.20                 # m: …when they go to the street's gutter, protected from what goes over them (art. 236.º 3 b)): TO CONFIRM
AWAY = 0.90                         # m from the walls to the pipe that goes round them, off their footings: TO CONFIRM
NEAREST = 0.55                      # m: …and no nearer, when the last chamber is nearer
AGAINST_WALL = 30.0                 # what a metre nearer than that costs: straight away from the downpipe, and only along where there is no other way
CURVES = 0.15                       # m: how closely what goes round the house follows a round wall
APART = 0.30                        # m: two collectors nearer than this, side by side, are one trench: the one joins the other
ORDERS = 90                         # ways looked for to find a better order of joining the downpipes, at the most
ROOT = "root"
BEYOND = 50.0                       # m: the pipe to what takes the water goes on past what is drawn of it: none goes round its end
NO_WAY = 5000.0                     # a way that costs this goes through the house, or through another collector: it is none
INTO_GROUND = 0.06                  # m: a downpipe goes on whole this much under the ground
CLEAR = 0.10                        # m between a collector and another buried pipe it goes over or under: TO CONFIRM
BESIDE_WALL = 6.0                   # what a metre of pipe nearer the walls costs, in metres of it
TURN_BESIDE = 4.0                   # …and a bend there: its chamber would be dug by the footings
IN_THE_WAY = 0.15                   # m: kept from what is in the ground
STEP = (0.15, 0.60)                 # m: a downpipe steps out this much, over the ground, to go into it past a footing: at the least, at the most
STEP_UP = 0.20                      # m over the ground: where that step ends
BY_FOOTING = 0.05                   # m: between a pipe and a footing: TO CONFIRM
INTO_HOUSE = 0.01                   # m²: a chamber that takes more than this of the house's plan goes into it
DEEPER = 0.30                       # m: how much deeper than the least a collector is taken to be under a downpipe, before it is laid
LOOKED = 0.05                       # m: how finely a pipe is looked at for those it crosses
EXITS = 5                           # places it may leave by that are looked at
TO_TANK = 1.0                       # m from the last chamber's middle to a tank already there, at the least (0.743)
BOX_WORTH, DEEP_WORTH = 1.5, 3.0    # m of pipe a chamber is worth, and a metre deeper
WIDE_WORTH = 12.0                   # …and a metre a chamber is wider than its depth asks, for the places it takes in
BAD_WORTH, LOST_WORTH = 30.0, 1000.0        # …and a chamber that cannot be opened, a downpipe with no way
OUT_YARD = 2.00                     # m from the wall to the last chamber, with no lot drawn: TO CONFIRM
OUT_GROUND = 3.00                   # m …when the water stays in the lot: TO CONFIRM
BEFORE_IT, ROOM_FOR_IT = 0.35, 0.25  # m: a pipe gets thicker this much before the tee that brings more water, and what the piece between them takes
RUNS = ((0.70, 0.60), (0.50, 0.50))       # (the least length of each piece, what a tee asks for): the first that finds a way


@dataclass
class Foot:
    """Where a downpipe goes into the ground."""
    at: tuple                       # (x, y)
    ground: float                   # z of the ground there
    size: float                     # m: its diameter
    flow: float = None              # l/s; None: nobody said the rain


@dataclass
class Buried:
    """Another pipe in the ground."""
    a: tuple                        # (x, y, z) of its axis
    b: tuple
    radius: float
    water: bool = False             # drinking water: the rain goes under it, never over


@dataclass
class Part:
    """A length of a pipe of one diameter."""
    points: list                    # [(x, y, z)], the way the water goes
    size: str                       # the catalogue's key
    diameter: float
    flow: float = 0.0               # l/s


@dataclass
class Run:
    """A pipe, from where its water comes in."""
    points: list                    # [(x, y, z)]: from under a downpipe, down and along to where it ends
    into: int = None                # the place among the runs of the one it ends on; None: at the last chamber, or past it
    parts: list = field(default_factory=list)       # [Part]: one going on from the other, each thicker than the one before it
    foot: int = None                # the place of its downpipe among the feet; None: the pipe past the last chamber


@dataclass
class Out:
    """The whole of it."""
    runs: list = field(default_factory=list)            # [Run]: each after the one it ends on, the pipe past the last chamber the last
    spots: list = field(default_factory=list)           # [sewer.Spot]
    faults: list = field(default_factory=list)          # [sewer.Fault]
    lost: list = field(default_factory=list)            # the feet with no way
    leaves: float = 0.0                                 # z of the axis at the last chamber
    ends: float = 0.0                                   # …and where what is drawn ends
    lowered: float = 0.0                                # m it went lower for the pipes it crosses
    crossed: dict = field(default_factory=dict)         # {the place among the others of one it crosses: "under" | "over"}
    exit: dict = None                                   # the place it leaves by
    too_much: bool = False                              # the thickest pipe does not carry the water of some of it
    worth: float = 0.0
    lines: object = None                                # the sewer.Lines the chambers were found by


def carries(diameter, slope=SLOPE, inner=None):
    """l/s a buried pipe of this diameter (m, outside) carries full."""
    return dr.capacity(inner(diameter) if inner is not None else 0.94 * diameter, slope, "plastic", 1.0) / 60.0


def size_for(flow, least=0.0, inner=None, slope=SLOPE):
    """((the catalogue's key, its diameter), whether it carries the flow) of the thinnest pipe no thinner than `least` that does; None: not known."""
    able = [p for p in PIPES if p[1] >= least - 1e-6] or [PIPES[-1]]
    if flow is None:
        return able[0], True
    found = next((p for p in able if carries(p[1], slope, inner) >= flow - 1e-9), None)
    return (found, True) if found is not None else (able[-1], False)


def ground_of(footprint, lot, angle, boxes, away=AWAY, more=()):
    """What the collectors find round a building (rt.Storey). footprint, lot: shapely, or None; boxes: [corners] what is dug or stands there, grown;
    more (0.746): [(polygon, what a metre in it costs more)] the technical zones."""
    if footprint is None or footprint.is_empty:
        return rt.Storey(list(boxes), list(more), angle, [])
    footprint = footprint.simplify(0.01)
    beside, against = footprint.buffer(away - 0.02, join_style=2), footprint.buffer(min(NEAREST, away) - 0.02, join_style=2)
    zones = [(footprint, rt.FORBIDDEN), (beside.difference(footprint), BESIDE_WALL), (against.difference(footprint), AGAINST_WALL - BESIDE_WALL)]
    if lot is not None:
        inside = lot.union(footprint.buffer(0.10, join_style=2))
        zones.append((shapely.box(*inside.buffer(20.0).bounds).difference(inside), rt.FORBIDDEN))
    round_ = footprint.buffer(away, join_style=2).simplify(CURVES)
    lines = [tuple(p[:2]) for g in getattr(round_, "geoms", [round_]) for p in g.exterior.coords[:-1]]
    return rt.Storey(list(boxes), zones + list(more), angle, lines, [(beside, TURN_BESIDE)])


def lay(feet, exits, footprint, lot, site, angle, boxes=(), others=(), inner=None, link_least=0.0, earth=EARTH, towards=None, more=()):
    """The Out of these feet by the best of these exits: entries.places' ({"outside", "wall", "way"} and "link": where the pipe past the last
    chamber ends, or None); None: there is nothing to lay. site: sewer.Site; others: [Buried]; inner: a pipe's inner diameter from its outer;
    link_least: m, the pipe to the public network's; earth: m over the axis, at the least; towards: the tank already there that it fills (0.743:
    exits_of's), or None; more (0.746): the technical zones, as ground_of's."""
    found = searches(feet, exits, footprint, lot, site, angle, boxes, others, inner, link_least, earth, towards, more)
    return found[0].better() if found else None


def searches(feet, exits, footprint, lot, site, angle, boxes=(), others=(), inner=None, link_least=0.0, earth=EARTH, towards=None, more=()):
    """(0.743) What `lay` finds by each of these exits, the best first: `better()` of each gives its Out."""
    out = []
    for k, one in enumerate(exits[:EXITS]):
        away = math.dist(one["outside"], one["wall"])
        away = away if NEAREST <= away <= AWAY + 0.40 else AWAY
        ground = ground_of(footprint, lot, angle, boxes, away, more)
        found = _Search(feet, one, ground, site, angle, others, inner, link_least, away, earth)
        if found.out is not None:
            out.append((round(found.out.worth + (_square_on(one["outside"], towards) if towards is not None else 0.0), 9), k, found))
    return [found for _worth, _k, found in sorted(out, key=lambda f: f[:2])]


def _square_on(a, b):
    """m of pipe from a to b, square to the axes."""
    return float(abs(a[0] - b[0]) + abs(a[1] - b[1]))


def exits_of(places, boxes=(), house=None, towards=None):
    """Of entries.places', the best and those farthest from the ones before it along that side: EXITS of them to be looked at — the first the
    nearest to the tank already there, `towards` (x, y of where it is filled, the way its connection looks), then the nearest in front of it —,
    those with nothing dug or standing (`boxes`, as lay's) between the house and the last chamber, nor (`house`, its plan, too) straight on from
    there when the water goes away, while there are any."""
    dug = [shapely.Polygon(b).buffer(-1e-3) for b in boxes]
    on = [*dug, house.buffer(-1e-3)] if house is not None else dug
    free = [p for p in places if not any(shapely.LineString([p["outside"], p.get("link") or p["outside"], _gate(p, AWAY)]).intersects(b) for b in dug)]
    places = [p for p in free if p.get("link") is None or not any(shapely.LineString([p["outside"], _beyond(p)]).intersects(b) for b in on)] or free or list(places)
    out = list(places[:1])
    if towards is not None:                             # (0.743: first the nearest to the tank there, with room between them for a chamber)
        near = lambda some: sorted(some, key=lambda p: _square_on(p["outside"], towards))[:1]                    # noqa: E731
        before = [p for p in places if sum((p["outside"][k] - towards[k]) * towards[2 + k] for k in range(2)) >= TO_TANK]
        first = near([p for p in places if _square_on(p["outside"], towards) >= TO_TANK] or places) + near(before)
        out = [p for k, p in enumerate(first + out) if not any(p is q for q in (first + out)[:k])]
    while len(out) < min(EXITS, len(places)):
        far, k = max((min(math.dist(p["outside"], q["outside"]) for q in out), -k) for k, p in enumerate(places))
        if far < 0.5:
            break
        out.append(places[-k])
    return out


def _beyond(one):
    """Where the pipe past the last chamber goes on to, straight, far past what is drawn of it."""
    return tuple(float(p + v * BEYOND) for p, v in zip(one["outside"], one["way"]))


def _gate(one, away):
    """Where the pipe from the last chamber gets to the one that goes round the house."""
    return tuple(float(w + v * away) for w, v in zip(one["wall"], one["way"]))


class _Search:
    """The collectors to one way out: grown foot by foot, the best of the orders tried — the nearest foot first, the farthest, whose pipe goes by
    the others, and, for the way out that is taken, the others `better` looks at. out: the Out, or None; order: its feet's."""

    def __init__(self, feet, one, ground, site, angle, others, inner, link_least, away, earth):
        self.feet, self.one, self.ground, self.more = feet, one, ground, (site, angle, others, inner, link_least, away, earth)
        self.taken = [(o.a[:2], o.b[:2]) for o in others if math.dist(o.a[:2], o.b[:2]) > 0.05]
        gate = _gate(one, away)                         # (straight to the house from the last chamber, then round it)
        self.gate = gate if math.dist(gate, one["outside"]) > RUNS[-1][0] else tuple(one["outside"])
        self.closed = [(one["outside"], _beyond(one))] if one.get("link") is not None else []
        self.house = next((z for z, price in ground.zones if price == rt.FORBIDDEN), None)
        self.kept, self.known, self.looked, self.out, self.order = {}, {}, 0, None, ()
        alone = [self.way((), k, []) for k in range(len(feet))]
        order = sorted(range(len(feet)), key=lambda k: (-alone[k].cost if alone[k] is not None else 0.0, k))
        for each in (order, order[::-1]) if len(feet) > 1 else (order,):
            self.tried(tuple(each))

    def way(self, before, k, laid):
        """The rt.Way to the foot `k` with those of `before` laid, in that order (`laid`: their runs), looked for once."""
        if (before, k) not in self.kept:
            found, root = None, [rt.Laid(tuple(self.one["outside"]), self.gate, [], ROOT)] if not laid and self.gate != tuple(self.one["outside"]) else []
            # (the first: from the gate, or from anywhere on the straight way to it; 0.743: when there is no way near them, all round the house)
            for least, room, whole in [(*r, False) for r in RUNS] + [(*RUNS[-1], True)]:
                self.looked += 1
                found = rt.way(self.ground, self.feet[k].at, laid or root, None if laid else self.gate, None, None, least, self.taken, RUNS[-1][1] if root else room,
                               start_shut=self.one["way"], apart=APART, crossing=rt.FORBIDDEN, closed=self.closed, whole=whole)
                found = found if found is not None and found.cost < NO_WAY else None
                if found is not None:
                    break
            self.kept[before, k] = found, found.laid.key if found is not None and found.laid is not None else None
        found, on = self.kept[before, k]
        return found if on in (None, ROOT) else replace(found, laid=next(r for r in laid if r.key == on))       # (its runs are made anew for each order)

    def tried(self, order):
        """Whether it is better with the feet reached in this order; kept if so."""
        grown, lost, cost = _grow(self, order)
        found = _made(self.feet, self.one, grown, lost, cost, self.known, self.house, *self.more) if grown else None
        if found is None or self.out is not None and found.worth > self.out.worth - 1e-6:
            return False
        self.out, self.order = found, order
        return True

    def better(self):
        """The Out with each foot joined sooner or later than it was, as long as that makes it better and ORDERS last."""
        most, again = self.looked + ORDERS, len(self.feet) > 2
        while again:
            order = self.order
            others = ((*rest[:m], order[n], *rest[m:]) for n in range(len(order)) for rest in (order[:n] + order[n + 1:],) for m in range(len(order)) if m != n)
            again = next((True for each in others if self.looked < most and self.tried(each)), False)
        return self.out


def _grow(search, order):
    """([(foot, points from the way out, the place of the one it joins, how far from the way out it does)], [the feet with no way], what it costs):
    the collectors grown from the last chamber, straight to the `gate` by the house, then to each foot in this order."""
    end, gate, grown, lost = tuple(search.one["outside"]), search.gate, [], []
    root = [end, gate] if math.dist(end, gate) > 1e-6 else [end]
    laid, cost = [], 0.0
    for n, k in enumerate(order):
        found = search.way(order[:n], k, laid)
        if found is None:
            lost.append(k)
            continue
        cost += found.cost
        parent, before, points = None, 0.0, pl._straight(found.points)
        if found.laid is not None and laid:
            parent, before = found.laid.key[0], found.laid.key[1] + math.dist(found.laid.a, points[0])
            found.laid.tees.append(points[0])
        else:
            cost += math.dist(end, points[0])
            points = pl._straight((root[:-1] if found.laid is None else [end]) + points)
        index, far = len(grown), before
        for a, b in zip(points, points[1:]):
            laid.append(rt.Laid(a, b, [], (index, far)))
            far += math.dist(a, b)
        grown.append((k, points, parent, before))
    return grown, lost, cost


def _made(feet, one, grown, lost, cost, known, house, site, angle, others, inner, link_least, away, earth):
    out = Out(lost=sorted(lost), exit=one)
    # the plan: each run from its foot, how far from the way out each of its points is
    fars = []
    for k, points, parent, before in grown:
        far, at = before, []
        for a, b in zip(points, points[1:] + [None]):
            at.append((tuple(map(float, a[:2])), far))
            far += math.dist(a, b) if b is not None else 0.0
        fars.append(at[::-1])
        out.runs.append(Run([], parent, foot=k))
    sizes = _sizes(out, feet, fars, inner)
    # the heights
    out.leaves = _under_earth(fars, site, earth, known)
    out.lowered = _under_others(out, fars, sizes, others)
    for run, at, told in zip(out.runs, fars, sizes):
        foot = feet[run.foot]
        run.points = [(*foot.at, foot.ground - INTO_GROUND)] + [(*p, out.leaves + SLOPE * far) for p, far in at]
        run.parts = _parts(run.points, at, told, out.leaves)
    out.ends = out.leaves
    out.lines = _lines(out.runs, away)
    out.spots, out.faults = sw.spots(out.lines, angle, site)
    for s in out.spots:                                 # (dug with its walls into the house, or into what is there: as one that cannot be opened)
        body, at = shapely.Polygon(spare([s.at], angle, sw.outer(s.side, s.deep) / 2)), (*s.at, s.top)
        if (house is not None and house.intersection(body).area > INTO_HOUSE or any(u.intersects(body) for u in site.under)) \
                and not any(f.code == "shut" and f.at == at for f in out.faults):
            out.faults.append(sw.Fault("shut", at, {}))
    if one.get("link") is not None:
        a, b, last = one["outside"], one["link"], out.runs[0].parts[-1]
        out.ends = out.leaves - SLOPE * math.dist(a, b)
        points = [(*map(float, a[:2]), out.leaves), (*map(float, b[:2]), out.ends)]
        (size, d), _enough = size_for(None, max(last.diameter, link_least), inner)
        out.runs.append(Run(points, None, [Part(points, size, d, last.flow)]))
    out.worth = cost + BOX_WORTH * len(out.spots) + BAD_WORTH * len(out.faults) + LOST_WORTH * len(lost) + DEEP_WORTH * out.lowered \
        + WIDE_WORTH * sum(s.side - sw.side_for(s.deep) for s in out.spots)
    return out


def _sizes(out, feet, fars, inner):
    """[[(how far from the way out it starts to be of it, size, diameter, l/s)]] of each run, from its foot down: thicker from a little before
    each place where more water comes in, when the one before does not carry it."""
    comes = {i: [] for i in range(len(out.runs))}       # what comes into each run on its way: [(how far from the way out, l/s, diameter)]
    sizes = [None] * len(out.runs)
    for i in reversed(range(len(out.runs))):
        run, foot = out.runs[i], feet[out.runs[i].foot]
        flow, told = foot.flow, []
        (size, d), enough = size_for(flow, foot.size, inner)
        told.append([fars[i][0][1], size, d, flow or 0.0])
        out.too_much = out.too_much or not enough
        for far, more, least in sorted(comes[i], reverse=True):
            flow = None if flow is None or more is None else flow + more
            (size, thick), enough = size_for(flow, max(d, least), inner)
            out.too_much = out.too_much or not enough
            if thick <= d + 1e-6:
                told[-1][3] = flow or 0.0
                continue
            above = [f for _p, f in fars[i] if f > far + 1e-6]              # (where the pipe that comes to it turned last)
            start = far + BEFORE_IT if above and min(above) > far + BEFORE_IT + ROOM_FOR_IT and told[-1][0] > far + BEFORE_IT + ROOM_FOR_IT else None
            while start is None and told and told[-1][0] < min(above, default=math.inf) - 1e-6:
                told.pop()                              # (no room for the piece between them: thick from its last turn on)
            d = thick
            if start is None:
                told = [[fars[i][0][1], size, d, flow or 0.0]]
            else:
                told.append([start, size, d, flow or 0.0])
        sizes[i] = [tuple(v) for v in told]
        if run.into is not None:
            comes[run.into].append((fars[i][-1][1], flow, d))
    return sizes


def _parts(points, at, told, leaves):
    """The Parts of a run: its points cut where it gets thicker."""
    out = []
    for n, (start, size, d, flow) in enumerate(told):
        end = told[n + 1][0] if n + 1 < len(told) else at[-1][1]
        mine = [points[0]] if n == 0 else [_at(at, start, leaves)]
        mine += [q for q, (_p, far) in zip(points[1:], at) if (far <= start + 1e-9 if n == 0 else far < start - 1e-6) and far > end + 1e-6]
        out.append(Part(mine + [_at(at, end, leaves)], size, d, flow))
    return out


def _at(at, far, leaves):
    """(x, y, z) of a run where it is this far from the way out."""
    for (a, far_a), (b, far_b) in zip(at, at[1:]):
        if far_a >= far >= far_b - 1e-9:
            s = (far_a - far) / max(far_a - far_b, 1e-9)
            return a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s, leaves + SLOPE * far
    return (*at[-1][0], leaves + SLOPE * at[-1][1])


def _under_earth(fars, site, earth, known):
    """The highest the collectors may leave at to be `earth` m under the ground all the way. known: {place: z of the ground there}, filled in."""
    out = math.inf
    for at in fars:
        for (a, far_a), (b, far_b) in zip(at, at[1:]):
            for s in np.linspace(0.0, 1.0, max(int(math.ceil(math.dist(a, b))), 1) + 1):
                p = (a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s)
                key = (round(p[0], 3), round(p[1], 3))
                if key not in known:
                    known[key] = site.earth(p)
                z = known[key]
                out = min(out, (site.cover.street if z is None else z) - earth - SLOPE * (far_a + (far_b - far_a) * float(s)))
    return out


def _under_others(out, fars, sizes, others):
    """m the collectors go lower for the pipes they meet; `leaves` with it, and which they go over and under."""
    first, met = out.leaves, []                         # [(the other's place, its z, the run's fall there, what has to be between the axes)]
    for told, at in zip(sizes, fars):
        thick = max(d for _far, _size, d, _flow in told)
        for (a, far_a), (b, far_b) in zip(at, at[1:]):
            n = max(int(math.dist(a, b) / LOOKED), 1)
            s = np.linspace(0.0, 1.0, n + 1)[:, None]
            p = np.asarray(a) + (np.asarray(b) - np.asarray(a)) * s
            up = SLOPE * (far_a + (far_b - far_a) * s[:, 0])
            for k, o in enumerate(others):
                u, w = np.asarray(o.a, float), np.asarray(o.b, float)
                d = (w - u)[:2]
                t = np.clip((p - u[:2]) @ d / max(float(d @ d), 1e-12), 0.0, 1.0) if float(d @ d) > 1e-9 else np.zeros(len(p))
                need = thick / 2 + o.radius + CLEAR
                near = np.linalg.norm(p - (u[:2] + d * t[:, None]), axis=1) < need
                met += [(k, float(u[2] + (w[2] - u[2]) * t[i]), float(up[i]), need) for i in np.flatnonzero(near)]
    for _k in range(40):                                # (lower for one, it may meet the next: down until it meets none)
        now = out.leaves
        for k, z, up, need in met:
            mine = now + up
            if mine <= z - need + 1e-9 or mine >= z + need - 1e-9 and not others[k].water:
                continue
            out.leaves = min(out.leaves, z - need - up)
        if out.leaves > now - 1e-9:
            break
    out.crossed = {k: "under" if out.leaves + up < z else "over" for k, z, up, _need in met}
    return first - out.leaves


def _lines(runs, away):
    """The sewer.Lines the chambers are found by: a place on each run by its downpipe, off the walls, with one of its own."""
    told = []
    for run in runs:
        at = list(run.points[1:])                       # (what goes straight down is no place for one)
        if len(at) > 1 and math.dist(at[0][:2], at[1][:2]) > away + 0.40:
            a, b = np.asarray(at[0], float), np.asarray(at[1], float)
            at.insert(1, tuple(map(float, a + (b - a) * away / math.dist(at[0][:2], at[1][:2]))))
        told.append((at, run.into))
    lines = sw.lines_of(told)
    lines.nodes = [replace(n, kind="through") if n.kind == "foot" else n for n in lines.nodes]
    return lines


def spare(corners, angle, more):
    """What is dug or stands on the ground, as a box square to the building and grown by `more` m, to be gone round."""
    turned = sw._turn(corners, angle)
    lo, hi = turned.min(axis=0) - more, turned.max(axis=0) + more
    return sw._turn([(lo[0], lo[1]), (hi[0], lo[1]), (hi[0], hi[1]), (lo[0], hi[1])], -angle)
