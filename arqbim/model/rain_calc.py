"""(0.631) The rainwater's gutters and downpipes, checked by themselves (chapter F, step 5, of
docs/PLANO-RECURSOS-EM-FALTA.md). For each gutter: the roof's area that drains to it, the rain's flow off that area
(core/rainwater.py, the region chosen in the Verifier's settings, or the intensity said for the place), what its section
carries; and for each run of gutters joined at their corners (one gutter round the building): the flow of them all
against the downpipes it has.

(0.741) The water is followed over the roofs, plane by plane, to the eave it falls from (core/mep/rain.trace), and along
the gutters to the outlets there are — the gutters' own downpipes, and the outlets the rainwater's network starts from
(ifc/rain.py). An organic roof has no planes: its water is that of the faces that fall towards the gutter.

Read from the model as it is (the gutters' eave lines, the roofs' shapes): nothing is filled in. Read once per state of
the document."""

import math
from dataclasses import dataclass, field

import numpy as np
from shapely.geometry import Polygon
from shapely.ops import unary_union

from ..core import rainwater
from ..core.mep import rain as rn
from .kept import Kept

_KEPT = Kept()                              # {"roofs": …, ("gutters", a rain): …} until the document changes (model/kept.py)
FACING = 0.5                                # a face drains to a gutter when its fall is within 60° of the gutter's way out
SLOPING = 0.02                              # a face's least horizontal part of its normal: flat roofs drain otherwise
BEHIND = 0.6                                # m: a face this far outside the eave still counts (the roof's overhang)
STEEP = 0.02                                # a face whose normal's height is less than this is a side, not a roof
SPECK = 0.02                                # m²: a plane smaller than this is a rounding
BESIDE = 0.25                               # m: a gutter this near an eave's line in plan is that eave's
UNDER, OVER = 0.70, 0.35                    # m: …and no lower, no higher than this
MEET = 0.12                                 # m: two gutters whose ends are this near are one run
SAME_Z = 0.05                               # m: …at the same height
NEAR = 0.30                                 # m: an outlet this near a gutter's middle is in it
BARE = 0.50                                 # m: a longer piece of eave with no gutter is told


@dataclass
class Roofs:
    planes: list = field(default_factory=list)          # [rn.Plane]
    water: rn.Water = field(default_factory=rn.Water)
    eaves: list = field(default_factory=list)           # [rn.Eave]
    organic: list = field(default_factory=list)         # [(middle (3,), m² in plan, the way it falls (2,))] of the organic roofs' faces
    loose: list = field(default_factory=list)           # …the ids of those roofs


@dataclass
class Line:
    """A gutter along an eave."""
    guid: str                       # "": one that is not there yet
    a: tuple                        # (x, y, z) of the eave's line, its start and its end
    b: tuple
    out: tuple                      # (x, y) away from the roof
    width: float
    depth: float
    half: bool = False
    own: list = field(default_factory=list)             # [m from a] its own downpipes (set_gutter's)
    outlets: list = field(default_factory=list)         # [(m from a, GlobalId, the pipe's diameter)] the network's
    loads: list = field(default_factory=list)           # [(from, to, m²)] m from a

    @property
    def length(self):
        return math.dist(self.a[:2], self.b[:2])

    @property
    def area(self):
        return sum(w for _s, _e, w in self.loads)

    @property
    def carries(self):
        return rn.gutter_carries(self.width, self.depth, self.half)

    @property
    def head(self):
        return rn.head_of(self.width, self.depth, self.half)

    def at(self, s):
        """(x, y, z) on the eave's line, s m from its start."""
        k = s / max(self.length, 1e-9)
        return tuple(p + (q - p) * k for p, q in zip(self.a, self.b))


@dataclass
class Chain:
    """Gutters joined at their ends: one run."""
    order: list                     # [(place in the lines, from its a to its b, m along the run where it starts)]
    run: rn.Run = None

    def spot(self, lines, s):
        """(place in the lines, m from that gutter's a) of a place along the run."""
        for k, forward, start in reversed(self.order):
            if s >= start - 1e-9:
                on = min(max(s - start, 0.0), lines[k].length)
                return k, on if forward else lines[k].length - on
        return self.order[0][0], 0.0

    def along(self, lines, k, on):
        """m along the run of a place on one of its gutters."""
        forward, start = next((f, at) for j, f, at in self.order if j == k)
        return start + (on if forward else lines[k].length - on)


def region_of(doc):
    from ..verify import project
    try:
        return project.settings(doc).get("rain_region") or rainwater.REGION
    except Exception:                                       # noqa: BLE001
        return rainwater.REGION


def intensity_of(doc):
    """(0.724) (the rain's intensity the gutters are checked for, mm/h; whose it is: "said" — the place's own, given
    with «Configurar instalações» —, "region" — that of the region chosen in the Verifier's settings — or "assumed": of
    region A, nobody having said)."""
    from . import mep
    said = mep.settings(doc)["rain"]
    if said:
        return float(said), "said"
    from ..verify import project
    try:
        chosen = project.settings(doc).get("rain_region")
    except Exception:                                       # noqa: BLE001
        chosen = None
    return rainwater.intensity(region_of(doc)), "region" if chosen else "assumed"


# ---------------------------------------------------------------- the roofs

def planes_of(o):
    """[rn.Plane] of a roof's upper faces: those of one plane that touch are one."""
    verts, tris = np.asarray(o.mesh.verts, dtype=float), np.asarray(o.mesh.tris, dtype=int)
    if not len(tris):
        return []
    a, b, c = (verts[tris[:, k]] for k in range(3))
    normal = np.cross(b - a, c - a)
    size = np.linalg.norm(normal, axis=1)
    groups = {}
    for k in np.flatnonzero((size > 1e-9) & (normal[:, 2] > STEEP * size)):
        n = normal[k] / size[k]
        groups.setdefault((*(round(float(v), 3) + 0.0 for v in n), round(float(n @ a[k]), 2)), []).append(k)
    out = []
    for ks in groups.values():
        whole = unary_union([Polygon([tuple(v[k][:2]) for v in (a, b, c)]).buffer(1e-4, join_style=2) for k in ks])
        n = (normal[ks] / size[ks][:, None]).mean(axis=0)
        k = max(ks, key=lambda k: size[k])
        out += [rn.plane(o.id, g.simplify(0.002), n, a[k]) for g in getattr(whole, "geoms", [whole])
                if g.geom_type == "Polygon" and g.area > SPECK]
    return out


def _faces(o):
    """[(middle, m² in plan, the way it falls)] of an organic roof's sloping faces that look up."""
    verts, tris = np.asarray(o.mesh.verts, dtype=float), np.asarray(o.mesh.tris, dtype=int)
    if not len(tris):
        return []
    a, b, c = verts[tris[:, 0]], verts[tris[:, 1]], verts[tris[:, 2]]
    normal = np.cross(b - a, c - a)
    size, flat = np.linalg.norm(normal, axis=1), np.linalg.norm(normal[:, :2], axis=1)
    return [((a[k] + b[k] + c[k]) / 3.0, float(normal[k, 2]) / 2.0, normal[k, :2] / flat[k])
            for k in np.flatnonzero((size > 1e-9) & (normal[:, 2] > 1e-9) & (flat > SLOPING * size))]


def _kept(doc):
    """What was worked out from the project as it is now, to be added to."""
    found = _KEPT.get(doc)
    return found if found is not Kept.MISS else _KEPT.put(doc, {})


def roofs(doc):
    """The Roofs of the project as they are, kept until it changes."""
    kept = _kept(doc)
    if "roofs" in kept:
        return kept["roofs"]
    out = Roofs()
    for o in sorted(doc.objects.values(), key=lambda o: str(o.id)):
        if getattr(o, "ifc_class", "") != "IfcRoof" or getattr(o, "mesh", None) is None:
            continue
        if doc.ifc.kind_of(o.id) == "organic_roof":
            out.organic += _faces(o)
            out.loose.append(o.id)
        else:
            out.planes += planes_of(o)
    out.water = rn.trace(out.planes)
    out.eaves = rn.eaves(out.water.leaves)
    kept["roofs"] = out
    return out


# ---------------------------------------------------------------- the gutters

def lines_of(doc, skip=()):
    """[Line] of the project's gutters, with the downpipes and outlets they have; skip: elements not to be counted."""
    from ..ifc.architecture import DOWNPIPE_IN
    ifc = doc.ifc
    try:
        found = ifc.gutter_lines()
    except Exception:                                       # noqa: BLE001 (the IFC still being read)
        return []
    out = []
    for guid, a, b, outward, _ca, _cb in found:
        a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
        along = (b - a)[:2]
        length = float(np.linalg.norm(along))
        if guid in skip or length < 1e-6:
            continue
        along = along / length
        way = np.asarray(outward, dtype=float)[:2]
        way = way - float(way @ along) * along
        way = way / max(float(np.linalg.norm(way)), 1e-9)
        width, _depth = ifc.gutter_size(guid)
        line = Line(guid, tuple(map(float, a)), tuple(map(float, b)), tuple(map(float, way)), width, ifc.gutter_depth(guid),
                    ifc.gutter_shape(guid) == "meia_cana")
        line.own = [DOWNPIPE_IN if end == "inicio" else length - DOWNPIPE_IN for end, _e in ifc.downpipes_of(guid)]
        out.append(line)
    hang_outlets(ifc, out, skip)
    return out


def hang_outlets(ifc, lines, skip=()):
    """The outlets there are, each on its gutter — or on the one it is under, when its own is not among these lines."""
    for line in lines:
        line.outlets = []
    for e in ifc.file.by_type("IfcWasteTerminal") if lines else ():
        p = ifc.rain_params(e.GlobalId) if e.GlobalId not in skip else None
        if p is None or p["kind"] != "outlet":
            continue
        at = p["at"]
        line = min((v for v in lines if v.guid and v.guid == p["host"]), key=lambda v: _off(v, at), default=None) \
            or min(lines, key=lambda v: (round(_off(v, at), 4), v.guid))
        if _off(line, at) <= NEAR:
            line.outlets.append((_on(line, at), e.GlobalId, p["d"] or rn.PIPES[0][1]))


def _on(line, at):
    d = np.subtract(line.b, line.a)[:2] / line.length
    return float(np.clip(np.subtract(at[:2], line.a[:2]) @ d, 0.0, line.length))


def _off(line, at):
    """m from a point to the middle of a gutter's bottom."""
    p = np.asarray(line.at(_on(line, at)))
    return math.dist((*(p[:2] + np.asarray(line.out) * line.width / 2), p[2] - line.depth), tuple(map(float, at)))


def share(found, lines):
    """The roofs' water given to the gutters under their eaves. [(rn.Eave, from, to, m²)] of the eaves with none."""
    bare = []
    for line in lines:
        line.loads = []
    for eave in found.eaves:
        d, out, level = np.subtract(eave.b, eave.a)[:2] / eave.length, np.asarray(eave.out), eave.a[2]
        mine = []
        for line in lines:
            way = np.subtract(line.b, line.a)[:2] / line.length
            if float(np.dot(line.out, out)) < 0.9 or abs(float(way[0] * d[1] - way[1] * d[0])) > 0.05:
                continue
            zero, other = (float(np.subtract(p[:2], eave.a[:2]) @ d) for p in (line.a, line.b))
            s0, s1 = min(zero, other), max(zero, other)
            middle = np.add(line.a, line.b) / 2
            over = float(middle[2]) - (level + (eave.b[2] - eave.a[2]) * min(max((s0 + s1) / 2 / eave.length, 0.0), 1.0))
            if abs(float((middle[:2] - np.asarray(eave.a[:2])) @ out)) <= BESIDE and -UNDER <= over <= OVER and min(s1, eave.length) - max(s0, 0.0) > 0.01:
                mine.append([s0, s1, line, zero])
        mine.sort(key=lambda m: (m[0], m[1]))
        till, gaps = 0.0, []
        for m in mine:                                      # (two over the same piece: the first has its water)
            m[0], m[1] = max(m[0], till), max(m[1], till)
            if m[0] > till:
                gaps.append((till, m[0]))
            till = max(till, m[1])
        if till < eave.length:
            gaps.append((till, eave.length))
        for s0, s1, w in eave.loads:
            if s1 - s0 < 1e-6:                              # (a valley's: the gutter there, or the nearest)
                m = min(mine, key=lambda m: max(m[0] - s0, s0 - m[1], 0.0), default=None)
                if m is not None and max(m[0] - s0, s0 - m[1], 0.0) <= NEAR:
                    m[2].loads.append(_mine(m, s0, s0, w))
                continue
            for m in mine:
                x0, x1 = max(s0, m[0]), min(s1, m[1])
                if x1 - x0 > 1e-9:
                    m[2].loads.append(_mine(m, x0, x1, w * (x1 - x0) / (s1 - s0)))
        for s0, s1 in gaps:
            if s1 - s0 > 1e-3:
                bare.append((eave, s0, s1, sum(w * max(min(e, s1) - max(s, s0), 0.0) / (e - s) if e - s > 1e-6 else w * (s0 - 1e-6 <= s <= s1 + 1e-6)
                                               for s, e, w in eave.loads)))
    for line in lines if found.organic else ():
        a, along, way = np.asarray(line.a), np.subtract(line.b, line.a)[:2] / line.length, np.asarray(line.out)
        area = 0.0
        for middle, plan, fall in found.organic:
            d = middle[:2] - a[:2]
            if float(fall @ way) >= FACING and -1e-6 <= float(d @ along) <= line.length + 1e-6 and float(d @ way) <= BEHIND \
                    and middle[2] >= min(line.a[2], line.b[2]) - 0.5:
                area += plan
        if area:
            line.loads.append((0.0, line.length, area))
    return bare


def _mine(m, x0, x1, w):
    """A load of an eave, along the gutter that has it: m from the gutter's own start, that is at m[3] along the eave."""
    s0, s1 = sorted(min(abs(x - m[3]), m[2].length) for x in (x0, x1))
    return s0, s1, w


def chains(lines):
    """[Chain] of gutters whose ends meet, each with the water along it."""
    free, out = set(range(len(lines))), []

    def meets(k, end, j):
        p = lines[k].b if end else lines[k].a
        for other, q in ((0, lines[j].a), (1, lines[j].b)):
            if math.dist(p[:2], q[:2]) <= MEET and abs(p[2] - q[2]) < SAME_Z:
                return other
        return None

    def go(k, end):
        """[(gutter, from its a to its b)] on from an end of one."""
        path = []
        while True:
            found = next(((j, other) for j in sorted(free) for other in [meets(k, end, j)] if other is not None), None)
            if found is None:
                return path
            j, other = found
            free.discard(j)
            path.append((j, other == 0))
            k, end = j, 1 - other
    for first in range(len(lines)):
        if first not in free:
            continue
        free.discard(first)
        after = go(first, 1)
        before = go(first, 0)
        path = [(k, not forward) for k, forward in reversed(before)] + [(first, True)] + after
        order, at = [], 0.0
        for k, forward in path:
            order.append((k, forward, at))
            at += lines[k].length
        (k0, f0, _s0), (k1, f1, _s1) = order[0], order[-1]
        start, end = lines[k0].a if f0 else lines[k0].b, lines[k1].b if f1 else lines[k1].a
        closed = len(order) > 2 and math.dist(start[:2], end[:2]) <= MEET and abs(start[2] - end[2]) < SAME_Z
        loads = []
        for k, forward, s in order:
            loads += [(s + x0, s + x1, w) if forward else (s + lines[k].length - x1, s + lines[k].length - x0, w) for x0, x1, w in lines[k].loads]
        out.append(Chain(order, rn.Run(at, loads, closed)))
    return out


def outlets_of(chain, lines):
    """[(m along the run, its diameter, the outlet's GlobalId or "")] of a run's downpipes, in order."""
    from ..ifc.architecture import DOWNPIPE
    out = []
    for k, _forward, _s in chain.order:
        out += [(chain.along(lines, k, on), DOWNPIPE, "") for on in lines[k].own]
        out += [(chain.along(lines, k, on), d, guid) for on, guid, d in lines[k].outlets]
    return sorted(out)


def shares(chain, found):
    """rn.Outlets of the downpipes a run has: what comes to each."""
    return rn._shares(chain.run, [rn.Place(s, 0.0, (d, guid)) for s, d, guid in found]) if found else None


def most_in(chain, lines, k, found):
    """m² of roof whose water goes by the fullest place of a gutter of a run, on its way to the nearest outlet."""
    run = chain.run
    if not found:
        return lines[k].area
    start = next(s for j, _f, s in chain.order if j == k)
    lo, hi, best = start, start + lines[k].length, 0.0
    spots = [s for s, _d, _g in found]
    n = len(spots)
    for i, s in enumerate(spots):
        if run.closed:
            before = (s - spots[i - 1]) % run.length if n > 1 else run.length
            after = (spots[(i + 1) % n] - s) % run.length if n > 1 else run.length
            a, b = s - before / 2, s + after / 2
        else:
            a = 0.0 if i == 0 else (spots[i - 1] + s) / 2
            b = run.length if i == n - 1 else (spots[i + 1] + s) / 2
        for turn in (-run.length, 0.0, run.length) if run.closed else (0.0,):
            l0, l1 = lo + turn, hi + turn
            if l1 > a + 1e-6 and l0 < s - 1e-6:             # (what comes from before the outlet, by the end of this gutter)
                best = max(best, run.area(a % run.length, a % run.length + min(l1, s) - a) if run.closed else run.area(a, min(l1, s)))
            if l0 < b - 1e-6 and l1 > s + 1e-6:             # (…and from after it)
                x = max(l0, s)
                best = max(best, run.area(x % run.length, x % run.length + b - x) if run.closed else run.area(x, b))
    return best


def gutters(doc):
    """[{"guid", "name", "length" m, "area" m² of roof draining to it, "flow" l/s, "side" l/s: the most that goes along it
    to a downpipe (its own flow, with none), "capacity" l/s of its section with the water no higher than 0,7 of it,
    "downpipes" (its own), "run" (the index of its run of joined gutters), "run_flow" l/s, "run_downpipes",
    "run_needed" (how many the run's flow asks for), "diameter" mm inside of the run's thinnest downpipe}] of the
    project's gutters."""
    rain = intensity_of(doc)[0]
    kept = _kept(doc)
    if ("gutters", rain) in kept:
        return kept["gutters", rain]
    from ..ifc.architecture import DOWNPIPE
    lines = lines_of(doc)
    if lines:
        share(roofs(doc), lines)
    out = []
    for index, chain in enumerate(chains(lines)):
        pipes = outlets_of(chain, lines)
        total = rainwater.flow(sum(lines[k].area for k, _f, _s in chain.order), mm_h=rain)
        thin = min((d for _s, d, _g in pipes), default=DOWNPIPE)
        head = min(lines[k].head for k, _f, _s in chain.order)
        each = rn.pipe_carries(thin, head)
        for k, _forward, _s in chain.order:
            line, obj = lines[k], doc.get(lines[k].guid)
            out.append({"guid": line.guid, "name": getattr(obj, "name", "") or "", "length": line.length, "area": line.area,
                        "flow": rainwater.flow(line.area, mm_h=rain), "side": rainwater.flow(most_in(chain, lines, k, pipes), mm_h=rain),
                        "capacity": line.carries, "downpipes": len(line.own) + len(line.outlets), "run": index, "run_flow": total,
                        "run_downpipes": len(pipes), "diameter": thin * rn.BORE * 1000.0,
                        "run_needed": int(math.ceil(total / each - 1e-9)) if total > 0 else 0})
    order = {line.guid: k for k, line in enumerate(lines)}
    out.sort(key=lambda g: order[g["guid"]])
    kept["gutters", rain] = out
    return out


def rows(doc):
    """«Águas pluviais: caleiras» — a line a gutter: dicts with "guid", "kind" "rain", "name", "type", "storey",
    "roof_area" (m²), "rain_flow" (l/s), "gutter_cap" (l/s), "pipes" («2 de 1» — those of its run, of those needed),
    "status"."""
    from ..i18n import t
    out = []
    for g in gutters(doc):
        why = []
        if g["side"] > g["capacity"] + 1e-9:
            why.append(t("rain.small_gutter"))
        if g["run_flow"] > 1e-9 and g["run_downpipes"] < g["run_needed"]:
            why.append(t("rain.few_pipes") if g["run_downpipes"] else t("rain.no_pipes"))
        out.append({"guid": g["guid"], "kind": "rain", "name": g["name"], "type": "", "storey": "",
                    "roof_area": g["area"], "rain_flow": g["flow"], "gutter_cap": g["capacity"],
                    "pipes": t("rain.pipes", n=g["run_downpipes"], need=g["run_needed"]),
                    "status": "; ".join(why) if why else t("water.ok")})
    return out
