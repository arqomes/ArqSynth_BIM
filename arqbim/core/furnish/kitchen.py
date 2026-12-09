"""(0.680) A kitchen made for a room (docs/ARQSYNTH_AUTOFURNISHING.md §6): its bench — base units with the sink and
the hob set in the worktop over them, the oven housed under the hob, the dishwasher beside the sink, the fridge at
its end, wall units over it and a hood over the hob — laid along the walls that are free: in a line, in an L round
a corner of the room, or in a line with the fridge on another wall.

A kitchen is not a piece moved about the room: it is cut to the walls it stands against. So its alternatives are
*made for the room* — each a Unit with its one place (`at`), the best first — and each is then tried as any other
unit is, by the one test of the scene (scene.Scene.refuses) and the ways through (Scene.cut).

Along a bench, from its fridge's end: the fridge, a base unit to put things down on, the sink, the dishwasher, the
bench one prepares on, the hob, a base unit beyond it. The figures are recommendations to be confirmed
(docs/VALORES-A-CONFIRMAR.md §17), none a rule of law."""

import math

from shapely.geometry import Polygon

from .. import cabinets as core_cab
from . import objects as objs
from .programs import Part, Unit

DEPTH = objs.BENCH_DEPTH
FRIDGE, SINK, MACHINE, HOB = 0.60, 0.80, 0.60, 0.60     # m along the bench
PREP, PREP_LEAST, PREP_BEST = 0.60, 0.30, 0.90          # the bench between the sink and the hob
LANDING = 0.30                  # m: a base unit beyond the hob (a pan's handle, a wall)
BY_CORNER = 0.30                # m: between an L's corner unit and the hob round the corner, at least
RUN_MOST = 4.80                 # m: a bench in one line is no longer than this
HOT_MORE = 1.80                 # m: in an L, the base units beyond the hob are no more than this
NO_WALL = "no_wall"             # why a room has no bench: no free wall long enough for one
STRETCH_LEAST = SINK + PREP_LEAST + HOB                 # the shortest free wall a bench is made on
BLIND = core_cab.corner_blind(core_cab.Cabinet.of("base").overall_depth)    # a corner unit's closed front
CORNER = core_cab.corner_width(BLIND)                   # …and its width (1,00 m)
HOB_OFF, OVEN_OFF = 0.04, 0.03  # m: a hob's and an oven's back from the wall (the hob in the middle of the worktop)
TRIANGLE = (3.60, 6.60)         # m: the work triangle's three sides together (sink, hob, fridge), at its best
FRONT_GOOD = 1.20               # m: free in front of the bench, as good as any more
UPPER_BY_CORNER = objs.WALL_UNIT[2]                     # where an L's second row of wall units starts
MOST = 8                        # alternatives given back (each may stand: the first is the one, the others for
#                                 when a piece placed after it — never one of the programme — is in its way)
WEIGHTS = (("window", 0.25), ("triangle", 0.25), ("length", 0.20), ("door", 0.15), ("front", 0.15))
_WIDTHS = tuple(core_cab.WIDTHS)


def _angle(inward):
    """The angle of a piece whose back is against a side (its back, +y, to the wall)."""
    return math.degrees(math.atan2(float(inward[0]), -float(inward[1]))) % 360.0


def _polygons(geom):
    if geom is None or geom.is_empty:
        return []
    if geom.geom_type == "Polygon":
        return [geom]
    return [g for g in getattr(geom, "geoms", ()) if g.geom_type == "Polygon"]


def _merged(intervals):
    out = []
    for a, b in sorted(intervals):
        if out and a <= out[-1][1] + 1e-6:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def _along(side, geoms):
    """Where along a side these shapes are: [(from, to)] m from its start."""
    out = []
    for geom in geoms:
        for poly in _polygons(geom):
            if poly.area <= 1e-4:
                continue
            ts = [(x - side.p[0]) * side.along[0] + (y - side.p[1]) * side.along[1] for x, y in poly.exterior.coords]
            out.append((min(ts), max(ts)))
    return _merged(out)


class _Edge:
    """A side of the room as a bench sees it: where base units may stand along it (`free`), where nothing tall may
    (`windows`: in front of a window)."""

    def __init__(self, scene, side, standing):
        self.side, self.index, self.length = side, side.index, side.length
        p, a, n = side.p, side.along, side.inward
        strip = Polygon([tuple(p), tuple(p + a * side.length), tuple(p + a * side.length + n * DEPTH),
                         tuple(p + n * DEPTH)])
        bad = [strip.difference(scene.floor)]
        if scene.no_body is not None:
            bad.append(strip.intersection(scene.no_body))
        for s in standing:
            for (poly, _top, light, _label), base in zip(s.bodies, s.bases):
                if not light and base < objs.BENCH_TOP and poly.intersects(strip):
                    bad.append(strip.intersection(poly))
        self.windows = _along(side, [strip.intersection(z) for z, _o in scene.windows if z.intersects(strip)])
        for zone, opening in scene.windows:             # (a window lower than the bench: no bench under it)
            if opening.sill < objs.BENCH_TOP - 1e-6 and zone.intersects(strip):
                bad.append(strip.intersection(zone))
        taken = _along(side, bad)
        self.free, at = [], 0.0
        for a0, b0 in taken + [(side.length, side.length)]:
            if a0 - at >= 0.30:
                self.free.append((round(max(at, 0.0), 4), round(min(a0, side.length), 4)))
            at = max(at, b0)

    def tall_ok(self, u0, u1):
        return not any(u0 < b - 0.01 and u1 > a + 0.01 for a, b in self.windows)

    def clear_of_windows(self, u0, u1):
        """What of a stretch is not in front of a window: [(from, to, the end a window is at: -1, +1 or 0)]."""
        out, at = [], u0
        for a, b in self.windows:
            if b <= u0 + 0.01 or a >= u1 - 0.01:
                continue
            if a - at >= 0.30:
                out.append((at, a, +1))
            at = max(at, b)
        if u1 - at >= 0.30:
            out.append((at, u1, -1 if at > u0 else 0))
        return out

    def under_window(self, u0, u1):
        """How much of a stretch is under a window (0…1)."""
        over = sum(max(min(u1, b) - max(u0, a), 0.0) for a, b in self.windows)
        return float(min(over / max(u1 - u0, 1e-9), 1.0))

    def point(self, u, out=0.0):
        s = self.side
        return (float(s.p[0] + s.along[0] * u + s.inward[0] * out), float(s.p[1] + s.along[1] * u + s.inward[1] * out))


# ---------------------------------------------------------------- the rows

def _fill(length):
    """Usual module widths that fill a length (core/cabinets.fill): 60 cm ones, then the largest that fits."""
    return [round(w, 3) for w in core_cab.fill(max(length, 0.0))] if length >= _WIDTHS[0] - 1e-9 else []


def _rows(length, fridge, machine, prep_least, landing):
    """A bench in a line `length` long at most, from its fridge's end: its elements [(kind, width)] — the fridge,
    a base unit beside it (or none), the sink, the dishwasher, the bench between sink and hob (prep_least at
    least), the hob, a base unit beyond it (landing at least), then more base units. The longest that fit, with
    the unit beside the fridge of each width that keeps it so: [[(kind, width)…]]."""
    fixed = (FRIDGE if fridge else 0.0) + SINK + (MACHINE if machine else 0.0) + HOB
    rest = length - fixed
    if rest < prep_least + landing - 1e-9:
        return []
    found = []
    preps = [w for w in _WIDTHS if w >= prep_least - 1e-9]
    ends = [w for w in _WIDTHS if landing - 1e-9 <= w <= 0.60 + 1e-9] + ([0.0] if landing <= 1e-9 else [])
    besides = [0.0] + [w for w in _WIDTHS if w <= 0.60 + 1e-9] if fridge else [0.0]
    for prep in preps:
        for end in ends:
            for beside in besides:
                left = rest - prep - end - beside
                if left < -1e-9:
                    continue
                more = _fill(left) if end > 0.0 else []
                used = prep + end + beside + sum(more)
                found.append((round(used, 3), -abs(prep - PREP_BEST), -len(more), prep, end, beside, more))
    if not found:
        return []
    most = max(f[0] for f in found)
    out, seen = [], set()
    for used, _near, _count, prep, end, beside, more in sorted(found, key=lambda f: (-f[0], -f[1], -f[2], f[5])):
        if used < most - 0.051 or beside in seen:
            continue
        seen.add(beside)
        row = ([("fridge", FRIDGE)] if fridge else []) + ([("base", beside)] if beside else []) + [("sink", SINK)] + \
            ([("machine", MACHINE)] if machine else []) + [("base", prep), ("hob", HOB)] + \
            ([("base", end)] if end else []) + [("base", w) for w in more]
        out.append(row)
    return out


def _placed(edge, row, start, way):
    """A row's elements along a side from `start`, going `way` (+1 along it, −1 against): [(kind, edge, u0, u1)]."""
    out, t = [], 0.0
    for kind, width in row:
        u0, u1 = (start + t, start + t + width) if way > 0 else (start - t - width, start - t)
        out.append((kind, edge, round(u0, 4), round(u1, 4)))
        t += width
    return out


def _straight(edge, fridge, machine, prep_least, landing):
    """The benches in a line along a side's free stretches: [(shape, elements)], the fridge at either end."""
    out = []
    for a, b in edge.free:
        if b - a < STRETCH_LEAST - 1e-9:
            continue
        for row in _rows(min(b - a, RUN_MOST), fridge, machine, prep_least, landing):
            out.append(("line", _placed(edge, row, a, +1)))
            out.append(("line", _placed(edge, row, b, -1)))
    return out


def _corner(first, second, machine):
    """The benches in an L round the corner where side `first` ends and `second` starts: the sink's leg flush in
    the corner with a corner unit, the hob's leg butting against its front — the sink on either side."""
    out = []
    last = next((s for s in first.free if s[1] >= first.length - 0.02), None)
    start = next((s for s in second.free if s[0] <= 0.02), None)
    if last is None or start is None:
        return out
    room = {id(first): min(last[1] - last[0], RUN_MOST), id(second): min(start[1] - start[0], RUN_MOST)}
    for wet, hot in ((first, second), (second, first)):
        # (measured from the corner outwards: the wet leg's corner unit, more bench, the dishwasher, the sink, a
        # base unit, the fridge; the hot leg, past the corner unit's depth: a base unit, the hob, more)
        fixed = CORNER + SINK + (MACHINE if machine else 0.0) + FRIDGE
        left = room[id(wet)] - fixed
        along = room[id(hot)] - DEPTH - HOB
        if left < -1e-9 or along < BY_CORNER + LANDING - 1e-9:
            continue
        for beside in ([0.0] + [w for w in _WIDTHS if w <= 0.60 + 1e-9]):
            if beside > left + 1e-9:
                continue
            more = _fill(left - beside)
            if beside and sum(more) + beside < sum(_fill(left)) - 0.051:
                continue                                # (a shorter bench for a unit by the fridge: not that)
            wet_row = [("corner", CORNER)] + [("base", w) for w in more] + ([("machine", MACHINE)] if machine else []) \
                + [("sink", SINK)] + ([("base", beside)] if beside else []) + [("fridge", FRIDGE)]
            by = max((w for w in _WIDTHS if BY_CORNER - 1e-9 <= w <= 0.60 + 1e-9 and w + LANDING <= along + 1e-9),
                     default=None)
            if by is None:
                continue
            ends = _fill(min(along - by, HOT_MORE))
            if not ends:
                continue
            hot_row = [("base", by), ("hob", HOB)] + [("base", w) for w in ends]
            if wet is first:
                elements = _placed(first, wet_row, first.length, -1) + _placed(second, hot_row, DEPTH, +1)
            else:
                elements = _placed(second, wet_row, 0.0, +1) + _placed(first, hot_row, first.length - DEPTH, -1)
            out.append(("L", elements))
    return out


def _apart(edges, elements):
    """Where a fridge may stand on its own for a bench without one: at the ends of the free stretches, the two
    nearest the sink — [(kind, edge, u0, u1)]."""
    sink = next(e for e in elements if e[0] == "sink")
    here = sink[1].point((sink[2] + sink[3]) / 2.0, DEPTH)
    taken = {}
    for _kind, edge, u0, u1 in elements:
        taken.setdefault(id(edge), []).append((u0, u1))
    found = []
    for edge in edges:
        for a, b in edge.free:
            for u0 in {round(a, 4), round(b - FRIDGE, 4)}:
                u1 = u0 + FRIDGE
                if u0 < a - 1e-9 or u1 > b + 1e-9 or not edge.tall_ok(u0, u1):
                    continue
                if any(u0 < t1 - 1e-6 and u1 > t0 + 1e-6 for t0, t1 in taken.get(id(edge), ())):
                    continue
                at = edge.point((u0 + u1) / 2.0, 0.65)
                found.append((round(math.hypot(at[0] - here[0], at[1] - here[1]), 3), edge.index, u0, edge))
    return [("fridge", edge, u0, round(u0 + FRIDGE, 4)) for _d, _i, u0, edge in sorted(found, key=lambda f: f[:3])[:3]]


# ---------------------------------------------------------------- from elements to a unit

def _tile(length):
    """Usual widths that cover the most of a length with the fewest modules (three at most)."""
    best = (0.0, 0, [])
    options = [0.0] + list(_WIDTHS)
    for a in options:
        for b in options:
            for c in options:
                row = [w for w in (a, b, c) if w]
                total = sum(row)
                if total <= length + 1e-9 and (total, -len(row)) > (best[0], -best[1]):
                    best = (total, len(row), sorted(row, reverse=True))
    return best[2]


def _parts(shape, elements, upper):
    """The pieces of a bench: [Part] in the room's own frame (the unit's origin is the room's)."""
    parts = []
    counts = {}

    def slot(name):
        counts[name] = counts.get(name, 0) + 1
        return "{}_{}".format(name, counts[name])

    def at(edge, u0, u1, depth, off=0.0):
        return edge.point((u0 + u1) / 2.0, off + depth / 2.0)

    def base(edge, u0, u1, mode=0, make=()):
        x, y = at(edge, u0, u1, DEPTH)
        width = round(u1 - u0, 3)
        doors = (("doors", 2 if width - dict(make).get("blind", 0.0) >= 0.60 else 1),)
        parts.append(Part("armario_base", slot("base"), x, y, _angle(edge.side.inward), width, mode,
                          tuple(make) + doors))

    hot_edge = next((e[1] for e in elements if e[0] == "hob"), None)
    corner = next((e for e in elements if e[0] == "corner"), None)
    for kind, edge, u0, u1 in elements:
        angle = _angle(edge.side.inward)
        if kind == "fridge":
            x, y = at(edge, u0, u1, 0.65)
            parts.append(Part("frigorifico", "frigorifico", x, y, angle))
        elif kind == "base":
            base(edge, u0, u1)
        elif kind == "corner":                          # (its closed part to the corner: at its side's end, or start)
            at_end = u1 >= edge.length - 0.02
            base(edge, u0, u1, 1, (("blind", round(BLIND, 4)), ("corner_side", "right" if at_end else "left")))
        elif kind == "sink":
            base(edge, u0, u1)
            x, y = at(edge, u0, u1, 0.60)
            parts.append(Part("lava_loica", "lava_loica", x, y, angle))
        elif kind == "machine":
            x, y = at(edge, u0, u1, 0.55)
            parts.append(Part("maquina_loica", "maquina_loica", x, y, angle))
        elif kind == "hob":                             # (an open base unit: the oven's housing)
            base(edge, u0, u1, 0, (("fronts", "open"), ("shelves", 0)))
            x, y = at(edge, u0, u1, 0.55, OVEN_OFF)
            parts.append(Part("forno", "forno", x, y, angle))
            x, y = at(edge, u0, u1, 0.52, HOB_OFF)
            parts.append(Part("placa", "placa", x, y, angle))
            x, y = at(edge, u0, u1, 0.50)
            parts.append(Part("exaustor", "exaustor", x, y, angle))
    if upper:
        for edge, u0, u1 in _upper(shape, elements, hot_edge, corner):
            x, y = at(edge, u0, u1, objs.WALL_UNIT[2])
            width = round(u1 - u0, 3)
            parts.append(Part("armario_parede", slot("parede"), x, y, _angle(edge.side.inward), width, 0,
                              (("doors", 2 if width >= 0.60 else 1),)))
    return parts


def _upper(shape, elements, hot_edge, corner):
    """Where the wall units go: over each base unit, the sink and the dishwasher — not over the hob (its hood),
    not by the fridge, not in front of a window. In an L, the hob's leg's first ones start at the depth of the
    wall units round the corner, not of the base units': [(edge, u0, u1)]."""
    out = []
    first_hot = None
    if shape == "L" and corner is not None and hot_edge is not None:
        row = sorted((e for e in elements if e[1] is hot_edge and e[0] == "base"),
                     key=lambda e: e[2] if corner[3] >= corner[1].length - 0.02 else -e[3])
        first_hot = row[0] if row else None
    for element in elements:
        kind, edge, u0, u1 = element
        if kind in ("fridge", "hob"):
            continue
        if element is first_hot:                        # (from the wall units' own depth to the hood)
            if u0 <= DEPTH + 1e-6:                      # (its leg leaves the corner along the side)
                spans, at = _tile(u1 - UPPER_BY_CORNER), UPPER_BY_CORNER
                for w in spans:
                    if edge.tall_ok(at, at + w):
                        out.append((edge, round(at, 4), round(at + w, 4)))
                    at += w
            else:                                       # (…or comes to it)
                end = edge.length - UPPER_BY_CORNER
                spans, at = _tile(end - u0), end
                for w in spans:
                    if edge.tall_ok(at - w, at):
                        out.append((edge, round(at - w, 4), round(at, 4)))
                    at -= w
            continue
        if edge.tall_ok(u0, u1):
            out.append((edge, u0, u1))
            continue
        for a, b, window in edge.clear_of_windows(u0, u1):      # (beside a window: what fits of usual widths)
            at = a if window > 0 else b
            for w in _tile(b - a):
                span = (at, at + w) if window > 0 else (at - w, at)
                out.append((edge, round(span[0], 4), round(span[1], 4)))
                at = span[1] if window > 0 else span[0]
    return out


def _front(element):
    """The middle of an element's front, on the floor."""
    _kind, edge, u0, u1 = element
    return edge.point((u0 + u1) / 2.0, DEPTH)


def _merit(scene, standing, elements):
    """How good a bench is where it is (0…1), why ((name, value, weight)…) and what is said of it."""
    sink = next(e for e in elements if e[0] == "sink")
    hob = next(e for e in elements if e[0] == "hob")
    fridge = next((e for e in elements if e[0] == "fridge"), None)
    s, h = _front(sink), _front(hob)
    f = _front(fridge) if fridge is not None else None
    values = {"window": sink[1].under_window(sink[2], sink[3])}
    triangle = None
    if f is not None:
        triangle = math.dist(s, h) + math.dist(h, f) + math.dist(f, s)
        lo, hi = TRIANGLE
        values["triangle"] = 1.0 if lo <= triangle <= hi else max(1.0 - (lo - triangle if triangle < lo
                                                                         else triangle - hi) / 2.0, 0.0)
    else:
        values["triangle"] = 0.0
    length = sum(u1 - u0 for kind, _e, u0, u1 in elements if kind != "fridge")
    values["length"] = min(length / 3.60, 1.0)
    if scene.doors and f is not None:                   # (what is stored by the way in, what burns away from it)
        near = lambda p: min(math.dist(p, d) for d in scene.doors)      # noqa: E731
        values["door"] = 1.0 if near(f) <= near(h) else 0.0
    else:
        values["door"] = 0.5
    side = sink[1].side
    a, b = sink[1].point(sink[2], DEPTH), sink[1].point(sink[3], DEPTH)
    out = (float(side.inward[0]) * FRONT_GOOD, float(side.inward[1]) * FRONT_GOOD)
    front = Polygon([a, b, (b[0] + out[0], b[1] + out[1]), (a[0] + out[0], a[1] + out[1])])
    blocked = front.difference(scene.floor).area + sum(
        front.intersection(poly).area for st in standing for poly, _t, light, _l in st.bodies
        if not light and poly.intersects(front))
    values["front"] = 1.0 if blocked <= 1e-3 else 0.0
    why = tuple((name, round(values[name], 3), weight) for name, weight in WEIGHTS)
    merit = sum(v * w for _n, v, w in why) / sum(w for _n, _v, w in why)
    return round(merit, 4), why, triangle, length


def _tier(elements, apart):
    """How much of a whole kitchen a bench is: the lower the more (the dishwasher first, then the fridge with it,
    then a bench to prepare on, then a base unit beyond the hob)."""
    kinds = [e[0] for e in elements]
    by_edge = {}
    for kind, edge, u0, u1 in elements:
        by_edge.setdefault(id(edge), []).append((u0, kind, u1 - u0))
    sink = next(e for e in elements if e[0] == "sink")
    hob = next(e for e in elements if e[0] == "hob")
    if sink[1] is hob[1]:                               # (the bench between them, on one wall)
        lo, hi = sorted((sink[2], hob[2]))
        prep = sum(w for u0, kind, w in by_edge[id(sink[1])] if kind == "base" and lo < u0 < hi)
    else:
        prep = PREP
    row = sorted(by_edge[id(hob[1])])
    k = next(i for i, e in enumerate(row) if e[1] == "hob")
    landing = (k > 0 and row[k - 1][1] in ("base", "corner")) and (k + 1 < len(row) and row[k + 1][1] == "base")
    return (0 if "machine" in kinds else 2) + (1 if apart else 0) + (4 if prep < PREP - 1e-9 else 0) + \
        (0 if landing else 8)


def _number(value):
    return "{:.2f}".format(value).replace(".", ",")


def _names(shape, elements, apart, upper, length):
    kinds = [e[0] for e in elements]
    pt = {"line": "Bancada em linha", "L": "Bancada em L"}[shape] + " de {} m".format(_number(length))
    en = {"line": "Bench in a line", "L": "L-shaped bench"}[shape] + ", {:.2f} m".format(length)
    with_pt, with_en = ["lava-loiça"], ["sink"]
    if "machine" in kinds:
        with_pt.append("máquina de lavar loiça")
        with_en.append("dishwasher")
    with_pt.append("placa, forno e exaustor")
    with_en.append("hob, oven and hood")
    if upper:
        with_pt.append("móveis superiores")
        with_en.append("wall units")
    with_pt.append("frigorífico noutra parede" if apart else "frigorífico")
    with_en.append("fridge on another wall" if apart else "fridge")
    return ("{} ({})".format(pt, ", ".join(with_pt)), "{} ({})".format(en, ", ".join(with_en)))


def _unit(scene, standing, shape, elements, apart, upper):
    library = scene.library
    parts = _parts(shape, elements, upper)
    merit, why, triangle, length = _merit(scene, standing, elements)
    first = elements[0]
    tag = "cozinha_{}_{}".format(shape, "_".join("{}{}.{:.0f}".format(e[0][0], e[1].index, e[2] * 100)
                                                  for e in elements))
    # (0.681) which bench it is, to tell one alternative from another: its shape, the wall the sink, the hob and
    # the fridge are each on, and the end the sink is at (before or after the hob, the fridge) — not a base unit
    # 10 cm wider, nor the sink one module along
    main = {e[0]: e for e in elements if e[0] in ("fridge", "sink", "hob")}
    place = "{}_{}".format(shape, "_".join(
        "{}{}{}".format(kind[0], e[1].index,
                        "" if kind == "sink" or e[1].index != main["sink"][1].index
                        else "<" if e[2] < main["sink"][2] else ">")
        for kind, e in sorted(main.items())))
    unit = Unit(tag + ("_a" if apart else "") + ("_s" if upper else ""), tuple(parts),
                names=_names(shape, elements, apart, upper, length), tier=_tier(elements, apart), tag=place,
                at=(0.0, 0.0, 0.0, first[1].index, float(first[2])), merit=merit, why=why,
                facts=(("shape", shape), ("length", round(length, 2)),
                       ("triangle", None if triangle is None else round(triangle, 2)),
                       ("dishwasher", any(e[0] == "machine" for e in elements)), ("fridge_apart", bool(apart)),
                       # (0.681) …and the side of the room each of the three is on, to tell one bench from another
                       ("walls", tuple((e[0], e[1].index) for e in elements if e[0] in ("sink", "hob", "fridge")))))
    return unit if _sound(unit, library) else None


def _sound(unit, library):
    """Whether a bench does not get in its own way: no piece in the place of another, none where another is used
    from (the scene tests a unit against the others in the room, not against itself)."""
    from . import envelopes as env
    from .scene import AREA, LEVEL
    bodies, around = unit.shapes(library, 0.0, 0.0, 0.0)
    for i, (part, obj, poly, top) in enumerate(bodies):
        for other, obj2, poly2, top2 in bodies[i + 1:]:
            if obj.raised >= top2 - LEVEL or obj2.raised >= top - LEVEL:
                continue
            if poly.intersects(poly2) and poly.intersection(poly2).area > AREA:
                return False
    for part, e, zone in around:
        if e.soft or env.together(env.PHYSICAL, e.kind) != env.NEVER:
            continue
        for other, _obj, poly, _top in bodies:
            if other is not part and poly.intersects(zone) and poly.intersection(zone).area > AREA:
                return False
    return True


def units(scene, need, standing=None):
    """The benches a room can have, the best first: [Unit], each with its one place. Only those that may stand
    among what is already in the room (the scene's one test) are given."""
    standing = list(scene.fixed if standing is None else standing)
    upper = bool(scene.options.get("upper", True))
    edges = [_Edge(scene, side, standing) for side in scene.sides]
    plans = []                                          # (tier, shape, elements, apart)
    for machine in (True, False):
        for k, edge in enumerate(edges):                # (an L round each corner where two sides meet)
            after = edges[(k + 1) % len(edges)]
            if len(edges) > 2 and math.dist(tuple(edge.side.q), tuple(after.side.p)) < 1e-6:
                cross = edge.side.along[0] * after.side.along[1] - edge.side.along[1] * after.side.along[0]
                if cross > 0.5:                         # (a square corner of the room, the room inside it)
                    plans += [(shape, elements, False) for shape, elements in _corner(edge, after, machine)]
        for prep_least, landing in ((PREP, LANDING), (PREP_LEAST, LANDING), (PREP_LEAST, 0.0)):
            for edge in edges:
                plans += [(shape, elements, False)
                          for shape, elements in _straight(edge, True, machine, prep_least, landing)]
                for shape, elements in _straight(edge, False, machine, prep_least, landing):
                    for fridge in _apart(edges, elements):
                        plans.append((shape, elements + [fridge], True))
    found, seen, tally = [], set(), {}
    for shape, elements, apart in plans:
        signature = tuple((e[0], e[1].index, e[2], e[3]) for e in elements)
        if signature in seen:
            continue
        seen.add(signature)
        if not all(e[1].tall_ok(e[2], e[3]) for e in elements if e[0] in ("fridge", "hob")):
            continue                                    # (a fridge, a hood in front of a window)
        unit = _unit(scene, standing, shape, elements, apart, upper)
        if unit is not None:
            found.append((_tier(elements, apart), -unit.merit, unit.key, unit))
        else:
            tally["blocks_use"] = tally.get("blocks_use", 0) + 1
    found.sort(key=lambda f: f[:3])
    out, places = [], set()
    for _tier_, _merit_, _key, unit in found:
        if unit.tag in places:                          # (0.681: the better one of that place is already given)
            continue
        x, y, angle, side, along = unit.at
        thing = scene.standing(unit, x, y, angle, need, side, along)
        why = scene.refuses(thing, standing) or scene.cut(standing + [thing])
        if why is None:
            out.append(unit)
            places.add(unit.tag)
            if len(out) >= MOST:
                break
        else:
            tally[why] = tally.get(why, 0) + 1
    if not out:                                         # (why there is none: said with the need left out)
        scene.fit_tally[need.slot] = tally or {NO_WALL: 1}
    return out
