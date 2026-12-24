"""(0.742) Where a project's rainwater goes from the foot of its downpipes (docs/ARQSYNTH_AUTOMEP.md §7-Q; the request's §23): the buried
collectors, their chambers and what of the pipe to the public network is drawn (core/mep/rain_out.py), read from the project and made in it.

What takes the water is the architect's to say (doc.mep.configure's rain_to, rain_side, rain_depth). Nobody says it: nothing is buried, the
downpipes stop at the ground and it is told. No side said: the drains'. Never the sewers, never the neighbour's ground: with a lot drawn, no
pipe leaves it but the one to the public network, on the side that was said.

The chambers are the rainwater's own pieces (core/appliances.RAIN_CHAMBER; model/mep_made.py knows them for the program's): one there already
that takes in a place — moved, changed, locked, or the architect's — is not doubled. The collectors carry the pipes' mark, as the downpipes."""

import math
from dataclasses import dataclass, field, replace

import numpy as np
import shapely

from ..core import rainwater
from ..core.appliances import RAIN_CHAMBER
from ..core.mep import context as cx
from ..core.mep import entries
from ..core.mep import graph as gr
from ..core.mep import rain as rn
from ..core.mep import rain_out as ro
from ..core.mep import reuse as ru
from ..core.mep import sewer as sw
from ..core.mep import zones as zn
from ..i18n import t
from ..ifc.edit import EditRefused
from ..ifc.sanitary import fixture_frame
from . import drain_calc as dc
from . import mep
from . import mep_made as mm
from . import mep_reuse as mu
from . import mep_sewer as ms
from . import mep_water as mw

CHAMBER = RAIN_CHAMBER
IN_THE_GROUND = 0.03                # m under the ground: a pipe all of it lower than this is buried
UPRIGHT = 0.05                      # m in plan: a pipe that goes less is upright
SIZES = {round(d, 4): key for key, d in rn.PIPES + ro.PIPES}


@dataclass
class Found:
    """What is to be buried."""
    out: ro.Out
    to: str                             # context.CHOICES["rain_to"]
    side: str                           # …["rain_side"]
    storey: str = ""
    guessed: bool = False               # nobody said the side: it is the drains'
    asked: float = 0.0                  # m under the ground floor: where what takes it is, as was said; 0: nobody did
    theirs: int = 0                     # chambers there already where one is wanted
    short: float = 0.0                  # m it misses what takes it by
    depth: float = 0.0                  # m under the ground floor: where what is drawn ends


# ---------------------------------------------------------------- what is there

@dataclass
class Box:
    """A chamber of the rainwater's."""
    guid: str
    name: str
    at: tuple                           # its middle in plan
    angle: float                        # degrees
    top: float
    side: float
    deep: float
    state: str = "own"                  # "free" (the program's, as it was put) | "by_hand" | "locked" | "own"
    set: str = "rain"                   # (mep_drawings' network; the sewers' chambers are of another)
    last: str = ""                      # "end": the one the pipe to what takes the water leaves from | "out": the last, with no such pipe

    def holds(self, points):
        return sw.holds(self.side, self.deep, self.at, math.radians(self.angle), points)


def chambers(doc):
    """[Box] of the project, by name."""
    ifc, out, system = doc.ifc, [], mm.SYSTEMS["rain"]
    for e in ifc.file.by_type("IfcDistributionChamberElement"):
        if ifc._params(e).get("Aparelho") == CHAMBER and doc.get(e.GlobalId) is not None:
            p = ifc.appliance_params(e.GlobalId)
            side, deep = p["supply"]["side"], p["supply"]["deep"]
            middle = np.asarray(p["back"], float) + fixture_frame(p["back"], p["angle"])[:3, 1] * sw.outer(side, deep) / 2
            stamp = mm.stamp_of(ifc, e.GlobalId, system)
            out.append(Box(e.GlobalId, e.Name or "", tuple(map(float, middle[:2])), p["angle"], float(middle[2]), side, deep,
                           mm.state(doc, doc.get(e.GlobalId), e, system, stamp) if stamp is not None else "own"))
    return sorted(out, key=lambda c: (c.name, c.guid))


def buried(nodes, members, ground):
    """[pipe] of these that are in the ground."""
    return [g for g in members if nodes[g].kind == "segment" and len(nodes[g].ports) == 2
            and all(p.at[2] < ground(p.at) - IN_THE_GROUND for p in nodes[g].ports)]


def held(doc, members):
    """[its GlobalId] of the chambers these pipes go through."""
    nodes = mep.graph(doc).nodes
    at = [(np.array(nodes[g].ports[0].at, float), np.array(nodes[g].ports[1].at, float)) for g in members if nodes[g].kind == "segment" and len(nodes[g].ports) == 2]
    return [c.guid for c in chambers(doc) if any(c.holds([a + (b - a) * s]) for a, b in at for s in np.linspace(0.0, 1.0, max(int(math.dist(a, b) / 0.10), 1) + 1))]


def _others(doc, free, site, turn):
    """([ro.Buried] of the pipes and conduits in the ground that are not to be made again, [corners] of those that come up out of it)."""
    nodes, ifc, pipes, up = mep.graph(doc).nodes, doc.ifc, [], []
    ground, gone = lambda p: site.ground(p), set(free)                                         # noqa: E731
    for g in sorted(nodes):
        node = nodes[g]
        if node.kind != "segment" or g in gone or len(node.ports) != 2:
            continue
        a, b = (tuple(map(float, p.at)) for p in node.ports)
        if min(a[2], b[2]) > ground(a) - IN_THE_GROUND:
            continue
        d = max(ifc._size(ifc.by_guid(g)))
        if math.dist(a[:2], b[:2]) < UPRIGHT:
            up.append(ro.spare([a[:2]], turn, d / 2 + ro.IN_THE_WAY))
        else:
            pipes.append(ro.Buried(a, b, d / 2, node.system in ("cold", "hot", "fire")))
    return pipes, up


def footings(doc):
    """[(its polygon in plan, z of its top, z of its underside)] of the footings and piles."""
    out = []
    for o in sorted(doc.objects.values(), key=lambda o: str(o.id)):
        if getattr(o, "is_bim", False) and o.ifc_class in ("IfcFooting", "IfcPile") and getattr(o, "mesh", None) is not None and len(o.mesh.tris):
            lo, hi = o.mesh.bounds()
            out.append((mw._shadow(o.mesh), float(hi[2]), float(lo[2])))
    return out


# ---------------------------------------------------------------- the plan

def _past_footings(under, feet, low, turn, footprint):
    """({the place of a foot: (x, y) to go into the ground at instead}, {the places of those that cannot}) of the downpipes under which there is a
    footing their collector would go through. None is ever pierced: the pipe steps out past it, square to the building, or stops at the ground.
    low: {the place of a foot: (z of the collector's axis under it, its diameter)}."""
    moved, shut = {}, set()
    ways = [np.array((math.cos(turn + k * math.pi / 2), math.sin(turn + k * math.pi / 2))) for k in range(4)]
    for k, (z, d) in low.items():
        foot, r = feet[k], d / 2
        near = r + ro.BY_FOOTING
        there = [p for p, top, bottom in under if top > z - near and bottom < foot.ground and p.distance(shapely.Point(foot.at)) < near - 1e-6]
        if not there:
            continue
        best = None
        for way in ways:
            for go in np.arange(ro.STEP[0], ro.STEP[1] + 1e-9, 0.01):
                at = shapely.Point(np.asarray(foot.at, float) + way * go)
                if footprint.distance(at) >= r and all(p.distance(at) >= near for p in there):
                    if best is None or go < best[0] - 1e-6:
                        best = float(go), (float(at.x), float(at.y))
                    break
        if best is None:
            shut.add(k)
        else:
            moved[k] = best[1]
    return moved, shut


def places(there, side, to, feet):
    """entries.places' for the last chamber, each with its "link"."""
    out = ro.OUT_GROUND if to == "ground" else None if there.lot is not None else ro.OUT_YARD
    found = entries.places(side, there.angle, there.footprint, feet, water=False, out=out, lot=there.lot)
    for p in found:
        a, way = np.asarray(p["outside"], float), np.asarray(p["way"], float)
        p["link"] = None if to not in cx.RAIN_AWAY else tuple(p["limit"]) if p["limit"] is not None else tuple(map(float, a + way * sw.LINK))
    shut = zn.shut(there.tech, "rain", there.levels[0].z - zn.GROUND_DOWN, there.levels[0].z - 0.30)
    return [p for p in found if not shut.contains(shapely.Point(p["outside"]))] if not shut.is_empty else found        # (0.746)


def lay(doc, plan, values=None):
    """What takes the water of a mep_rain.Plan's downpipes put in it: `plan.out` (a Found, None: nothing is buried), the downpipes gone on into
    the ground, the chambers among its items — and, in its notes, what is to be told. (0.743) With what is kept of it, `plan.reuse` (mep_reuse).
    Returns the mm.Items of them all."""
    place, free = mw._sides(doc, values), set(plan.there.free)
    to, side = place["rain_to"], place["rain_side"] or place["sewer_side"]
    keeps = ru.wanted(place) or any(p.kind == mu.TANK and p.guid not in free for p in mu.pieces(doc))
    note = lambda code, **data: plan.notes.append((code, data))                                 # noqa: E731
    nodes = mep.graph(doc).nodes
    stays = any(buried(nodes, members, plan.site.ground) for members, state, _f in plan.stay if state != "theirs")
    if not to:
        if plan.pipes and ru.wanted(place):
            note("reuse_to")
        return []
    if not plan.pipes and not (stays and keeps):
        return []
    if not side and not stays:
        note("no_side")
        return []
    if stays:
        if plan.pipes:
            note("out_stays", n=len(plan.pipes))                # (what goes round the building is as the architect left it: his to go on from)
        if not keeps:
            return []
    there = ms._read(doc)
    if not there.levels or there.footprint is None or there.footprint.is_empty:
        return []
    feet = [ro.Foot(tuple(p.points[-1][:2]), p.points[-1][2], dict(rn.PIPES)[p.size], rainwater.flow(p.area, mm_h=plan.rain) if plan.rain else None) for p in plan.pipes]
    exits = places(there, side, to, [f.at for f in feet]) if not stays else ()
    if not exits and not stays:
        note("no_yard", side=side)
        return []
    turn = there.angle
    others, up = _others(doc, plan.free, plan.site, turn)
    theirs = [c for c in ms.chambers(doc)]
    squares = [shapely.Polygon(ro.spare([c.at], math.radians(c.angle), sw.outer(c.side, c.deep) / 2)) for c in theirs]
    # (0.743: the tank and the taps to be made again are in nobody's way; the pipes go near a tank that stays, not round all the ground dug for it)
    kept = mu.pieces(doc)
    tanks, hulls = [mw.dug_box(doc.get(p.guid)) for p in kept if p.kind == mu.TANK], [mw.hull_of(doc.get(p.guid)) for p in kept if p.guid in free]
    dug_up = [b for b in there.ground.boxes if not any(b.shape == g.shape and np.allclose(b, g, atol=1e-6) for g in tanks)]
    dug_up += [ro.spare(mu.outline(p), turn, ro.IN_THE_WAY) for p in kept if p.kind == mu.TANK and p.guid not in free]
    boxes = [*dug_up, *up, *(ro.spare([c.at], math.radians(c.angle), sw.outer(c.side, c.deep) / 2 + ro.IN_THE_WAY) for c in theirs)]
    more, _liked = zn.extra(there.tech, "rain", there.levels[0].z - zn.GROUND_DOWN, there.levels[0].z - 0.30)          # (0.746)
    site = mw.site_of(there)
    site = replace(site, under=[*site.under, *squares], taken=[g for g in site.taken if not any(g.equals(h) for h in hulls)])
    under = footings(doc)                               # (those of the walls are the house's: what goes round it is off them; the others are gone round)
    boxes += [ro.spare(np.asarray(p.convex_hull.exterior.coords)[:, :2], turn, ro.IN_THE_WAY) for p, _top, _low in under
              if p.convex_hull.geom_type == "Polygon" and p.distance(there.footprint) > 0.05]
    stay = [c for c in chambers(doc) if c.guid not in free]
    dug = [*boxes, *(ro.spare([c.at], math.radians(c.angle), sw.outer(c.side, c.deep) / 2 + 0.05) for c in stay)]      # (0.743: to the tank and its pipes)
    if stays:
        return mu.lay(doc, plan, place, there, site, turn, dug, others)
    earth = ro.EARTH_STREET if to == "street" else ro.EARTH
    towards = mu.to_fill(doc, free, plan.free) if keeps else None
    # (a downpipe over a footing steps out past it: as deep as its collector is likely to be there, and again if it comes out deeper)
    out, shut, stepped, low = None, set(), [], {k: (f.ground - earth - ro.DEEPER, ro.size_for(f.flow, f.size, dc.inner_diameter)[0][1]) for k, f in enumerate(feet)}
    while True:
        moved, more = _past_footings(under, feet, low, turn, there.footprint)
        shut |= more
        for k, at in moved.items():
            points = plan.pipes[k].points
            (x, y, _z), go, ground = points[-1], math.dist(points[-1][:2], at), float(plan.site.ground(at))
            points[-1:] = [(x, y, ground + ro.STEP_UP + go), (*at, ground + ro.STEP_UP), (*at, ground)]
            feet[k] = replace(feet[k], at=at, ground=ground)
            stepped.append(go)
        if out is not None and not moved and not more:
            break
        able = [k for k in range(len(feet)) if k not in shut]
        ways = ro.searches([feet[k] for k in able], ro.exits_of(exits, boxes, there.footprint, towards), there.footprint, there.lot, site, turn, boxes, others,
                           dc.inner_diameter, ro.LINK_LEAST if to == "public" else 0.0, earth, towards, more) if able else []
        out = ways[0].better() if ways else None
        if out is None:
            break
        low = _lows(out, able, moved)
    if stepped:
        note("past_footing", n=len(stepped), cm=100.0 * max(stepped))
    if shut:
        note("over_footing", n=len(shut))
    if out is None:
        if able:
            note("no_way_out", n=len(able))
        return []
    _by_pipe(out, able)
    items = []
    if keeps:                                           # (0.743: the tank and its chambers with it — by another way out, when it does not go well by the best)
        told, best, lost = len(plan.notes), None, len(out.lost)
        for k, one in enumerate(ways):
            trial = one.better() if k else out
            if k:
                if any(_past_footings(under, feet, _lows(trial, able, ()), turn, there.footprint)):
                    continue
                _by_pipe(trial, able)
            shuts = lambda one: sum(f.code == "shut" for f in one.faults)                       # noqa: E731
            before, plan.reuse = shuts(trial), None
            items = mu.lay(doc, plan, place, there, site, turn, dug, others, trial, to, [f.at for f in feet])
            wrong = (max(len(trial.lost) - lost, 0), plan.reuse is None, plan.reuse is not None and not plan.reuse.filled, max(shuts(trial) - before, 0))
            if best is None or wrong < best[0]:
                best = wrong, trial, items, plan.reuse, plan.notes[told:]
            del plan.notes[told:]
            if not any(wrong) or any(d[0] == mu.TANK for d in plan.there.dropped) and plan.reuse is None:
                break
        _wrong, out, items, plan.reuse, more = best
        plan.notes += more
    plan.out = found = Found(out, to, side, there.levels[0].key, not place["rain_side"], place["rain_depth"] if to in cx.RAIN_AWAY else 0.0,
                             depth=there.cover.street - out.ends)
    for k, pipe in enumerate(plan.pipes):
        if k not in out.lost and k not in shut:
            pipe.points[-1] = (*pipe.points[-1][:2], pipe.points[-1][2] - ro.INTO_GROUND)
    _tell(found, there, note)
    # the chambers, but where one is that stays
    for spot in out.spots:
        points = [out.lines.nodes[i].at for i in spot.nodes] or [(*spot.at, spot.top - spot.deep + sw.SUMP)]
        left = [p for p in points if not any(c.holds([p]) for c in stay)]
        if len(left) < len(points):
            found.theirs += 1
            if not left:
                continue
            spot = sw.around(left, turn, site, spot.kind, spot.sealed)
        degrees = math.degrees(turn)
        way = fixture_frame((0.0, 0.0, 0.0), degrees)[:2, 1]
        back = np.asarray(spot.at, float) - way * sw.outer(spot.side, spot.deep) / 2
        items.append(mm.Item(CHAMBER, found.storey, (*(float(round(v, 6)) for v in back), float(round(spot.top, 6))), degrees,
                          {"side": round(spot.side, 3), "deep": round(spot.deep, 3), "sealed": bool(spot.sealed)}))
    return items


def _lows(out, able, but):
    """{downpipe: (z its collector starts at, its diameter)}, but those of `but`."""
    return {able[r.foot]: (r.points[1][2], r.parts[0].diameter) for r in out.runs if r.foot is not None and able[r.foot] not in but}


def _by_pipe(out, able):
    """An Out of some of the downpipes told by their places among all of them."""
    out.lost = [able[k] for k in out.lost]
    for run in out.runs:
        run.foot = able[run.foot] if run.foot is not None else None


def _tell(found, there, note):
    """What the architect has to know of it."""
    out = found.out
    if out.lost:
        note("lost", n=len(out.lost))
    if out.too_much:
        note("out_too_much")
    if out.lowered > 0.005:
        note("lowered", m=out.lowered, n=sum(1 for v in out.crossed.values() if v == "under"))
    if out.faults:
        note("shut", n=len(out.faults))
    if found.asked:
        found.short = sw.fits(out.ends, there.cover.street, found.asked)
        if found.short:
            note("too_deep", m=found.short, at_=found.depth, depth=found.asked)
    wall = math.dist(out.exit["outside"], out.exit["wall"])
    if found.to == "ground" and wall < ro.OUT_GROUND - 0.05:
        note("near_wall", m=wall, asked=ro.OUT_GROUND)


def sign(found):
    """What is buried, for the plan's word of itself."""
    return [[[p.size, [[round(float(v), 3) for v in q] for q in p.points]] for p in run.parts] for run in found.out.runs]


# ---------------------------------------------------------------- making it

def make(ifc, maker, found, feet):
    """The collectors, joined to each other and to the last piece of each downpipe — feet: {the place of the foot: that piece}. Returns
    {pipe: the place of its run}."""
    out, names = found.out, {}
    for i, run in enumerate(out.runs):
        before = {e.GlobalId for e in ifc.file.by_type("IfcPipeSegment")}
        pieces = []
        for part in run.parts:
            points = [p for k, p in enumerate(part.points) if not k or math.dist(p, part.points[k - 1]) > 0.005]
            pieces += [maker.pipe(part.size, a, b, found.storey, "rain") for a, b in zip(points, points[1:])]
        group = maker.groups[("rain", i)] = set(pieces)
        for first, second in zip(pieces, pieces[1:]):
            maker.join_ends(first, second, "rain")
        if run.foot is not None:
            maker.join_ends(feet[run.foot], pieces[0], "rain")
        elif i:                                                 # (from the last chamber on)
            trunk = out.runs[0].points
            maker.join_ends(maker.end_pipe(maker.groups[("rain", 0)], trunk[-2], trunk[-1]), pieces[0], "rain")
            for g in group:
                ifc._set_params(ifc.by_guid(g), {mw.LINK: "1"})
        if run.into is not None:
            last = maker.end_pipe(group, run.points[-2], run.points[-1])
            if not maker.tee(maker.groups[("rain", run.into)], run.points[-1], last, "rain"):
                raise EditRefused("not_editable")
        for e in ifc.file.by_type("IfcPipeSegment"):
            if e.GlobalId not in before:
                names[e.GlobalId] = i
    return names


def add_piece(ifc, item, name, storey, language):
    """A chamber; (0.743) a tank or a tap of what is kept of it."""
    return ifc.add_appliance(np.asarray(item.at, float), item.angle, item.kind, name, language, storey, dict(item.data) or None)


# ---------------------------------------------------------------- as it is

@dataclass
class Row:
    """A buried pipe as it is now."""
    guid: str
    d: float                            # m
    length: float
    slope: float                        # the way the water goes; < 0: it rises
    flow: float = 0.0                   # l/s
    carries: float = 0.0
    upright: bool = False
    elbow: bool = False                 # the short piece between two bends of 45°: part of the turn, laid to no fall
    link: bool = False                  # past the last chamber

    @property
    def laid(self):
        return not self.upright and not self.elbow


@dataclass
class Now:
    """The collectors of a project as they are."""
    rows: list = field(default_factory=list)            # [Row]
    boxes: list = field(default_factory=list)           # [Box]
    faults: list = field(default_factory=list)          # [(code, GlobalId, {…})]
    lengths: dict = field(default_factory=dict)         # {«Ø110»: m}
    ends: float = None                                  # m under the ground floor: where the lowest of them ends
    to: str = ""
    missing: list = field(default_factory=list)         # what of it nobody said


FAULTS = ("rises", "flat", "full", "thin", "no_box", "far_boxes", "small_box", "short")


def check(doc, nets, nodes, site, ways, flows):
    """The Now of the rain's networks: nets as mep_rain.networks', ways: {place among the nets: (mep_rain._ways')}, flows: {pipe: l/s}."""
    out, ifc, place = Now(), doc.ifc, mep.settings(doc)
    out.boxes, out.to = chambers(doc), place["rain_to"]
    ground = site.ground
    for k, (net, _state) in enumerate(nets):
        mine = buried(nodes, net.members, ground)
        if not mine:
            continue
        paths, end = ways[k]
        low = _low(nodes, paths, end)
        rows = {}
        for g in mine:
            a, b = (nodes[g].ports[j].at for j in ((1 - low[g], low[g]) if g in low else (0, 1)))
            flat, d = math.dist(a[:2], b[:2]), float(max(ifc._size(ifc.by_guid(g))))
            row = rows[g] = Row(g, d, math.dist(a, b), (a[2] - b[2]) / flat if flat > UPRIGHT else math.inf, flows.get(g, 0.0),
                                upright=flat <= UPRIGHT, elbow=ifc.is_elbow(g), link=bool(ifc._params(ifc.by_guid(g)).get(mw.LINK)))
            out.rows.append(row)
            name = "Ø{:.0f}".format(1000.0 * d)
            out.lengths[name] = out.lengths.get(name, 0.0) + row.length
            if d < ro.PIPES[0][1] - 0.011:
                out.faults.append(("thin", g, {"d": 1000.0 * d}))
            if not row.laid:
                continue
            if row.slope < -1e-4:
                out.faults.append(("rises", g, {}))
            elif row.slope < ro.SLOPES[0] - 1e-4:
                out.faults.append(("flat", g, {"pc": 100.0 * row.slope}))
            else:
                row.carries = ro.carries(d, row.slope, dc.inner_diameter)
                if row.flow > row.carries + 1e-6:
                    out.faults.append(("full", g, {"flow": row.flow, "most": row.carries}))
        if end is not None and end[0] in rows:
            z = nodes[end[0]].ports[end[1]].at[2]
            depth = site.street - z
            out.ends = depth if out.ends is None else max(out.ends, depth)
            if place["rain_to"] in cx.RAIN_AWAY and place["rain_depth"]:
                short = sw.fits(z, site.street, place["rain_depth"])
                if short:
                    out.faults.append(("short", end[0], {"m": short}))
        _boxes(out, doc, nodes, net, rows, low, end)
    if out.rows or nets:
        out.missing = [] if out.to and (place["rain_side"] or place["sewer_side"]) and (out.to not in cx.RAIN_AWAY or place["rain_depth"]) else \
            [m for m, there in (("rain_to", out.to), ("rain_side", place["rain_side"] or place["sewer_side"]), ("rain_depth", out.to not in cx.RAIN_AWAY or place["rain_depth"])) if not there]
    return out


def _low(nodes, paths, end):
    """{pipe: which of its ends the water leaves by} of those on the way of some outlet."""
    if end is None:
        return {}
    out, todo, seen = {}, [end], set()
    while todo:
        g, k = todo.pop()
        if g in seen:
            continue
        seen.add(g)
        if nodes[g].kind == "segment":
            out[g] = k
        todo += [(p.to[0], p.to[1]) for j, p in enumerate(nodes[g].ports) if j != k and p.to and p.to[0] in nodes and nodes[p.to[0]].kind != "equipment"]
    for g in gr.fills(nodes, end):                      # (0.743: what only fills a tank)
        out[g] = 1 - out[g]
    return out


def _boxes(out, doc, nodes, net, rows, low, end):
    """What the chambers of a network lack: one where they turn, where they meet, where they leave and every 15 m (art. 249.º 2)."""
    lines, index = sw.Lines(), {}
    seen = {}                                           # a fitting -> the group of fittings it is of, one next to the other

    def group(g):
        if g not in seen:
            these, todo = set(), [g]
            while todo:
                n = todo.pop()
                if n in these:
                    continue
                these.add(n)
                todo += [p.to[0] for p in nodes[n].ports if p.to and p.to[0] in nodes and nodes[p.to[0]].kind not in ("segment", "equipment")]
            for n in these:
                seen[n] = (min(these), these)
        return seen[g]

    def node(g, k):
        port = nodes[g].ports[k]
        if (g, k) == tuple(end or ()):
            key, pipes = ("end",), [(g, k)]
        elif not port.to or port.to[0] not in nodes:
            key, pipes = ("open", g, k), [(g, k)]
        elif nodes[port.to[0]].kind == "segment":
            key, pipes = ("joint", *sorted([(g, k), tuple(port.to)])), [(g, k), tuple(port.to)]
        else:
            name, these = group(port.to[0])
            key, pipes = ("piece", name), [tuple(p.to) for n in sorted(these) for p in nodes[n].ports if p.to and p.to[0] in nodes and nodes[p.to[0]].kind == "segment"]
        if key not in index:
            flat = [(p, j) for p, j in pipes if p in rows and not rows[p].upright]
            ends = [(np.array(nodes[p].ports[j].at, float), np.array(nodes[p].ports[1 - j].at, float), False) for p, j in flat]
            kind = "end" if key == ("end",) else "through" if key[0] == "open" or len(flat) < 2 else \
                "join" if len(flat) > 2 else "turn" if ms._bent(ends) else "through"
            at = (*ms._meet(ends), min(float(e[0][2]) for e in ends)) if len(ends) > 1 else nodes[g].ports[k].at
            index[key] = len(lines.nodes)
            lines.nodes.append(sw.Node(tuple(map(float, at)), kind, g))
        return index[key]
    links = {g for g in rows if rows[g].link}            # (0.743: two, where the pipe to a tank leaves it: the first of them)
    after = {p.to[0] for g in links if g in low for h in [nodes[g].ports[low[g]].to] if h and h[0] in nodes
             for p in (nodes[h[0]].ports if nodes[h[0]].kind != "segment" else ()) if p.to and p.to[0] != g}
    link = next((g for g in sorted(links) if g not in after), None)
    for g in rows:
        if rows[g].upright or g not in low or g in links:
            continue
        i, j = node(g, 1 - low[g]), node(g, low[g])
        if i != j:
            lines.pipes.append((i, j, g))
    if link is not None and link in low:                # (they leave where it begins)
        lines.nodes[node(link, 1 - low[link])].kind = "end"
    if not lines.pipes:
        return
    for n in lines.nodes:
        if n.kind in ("end", "join", "turn") and not any(c.holds([n.at]) for c in out.boxes):
            out.faults.append(("no_box", n.piece, {"what": n.kind}))
        elif n.kind == "end":
            next(c for c in out.boxes if c.holds([n.at])).last = "end" if link is not None else "out"
    out.faults += [("far_boxes", g, {"m": m}) for m, g in ms._gaps(lines, out.boxes)]
    for c in out.boxes:
        mine = [n.at[2] for n in lines.nodes if c.holds([n.at])]
        if mine and (c.side < sw.side_for(c.deep) - 1e-6 or min(mine) < c.top - c.deep - sw.UNDER):
            out.faults.append(("small_box", c.guid, {}))


def facts(doc, guid):
    """What a chamber of the rainwater's has to be, by the pipes it takes (mep_sewer.Facts); None: it is none."""
    from . import mep_rain
    from . import mep_rain_places as places_
    box = next((c for c in chambers(doc) if c.guid == guid), None)
    if box is None:
        return None
    lows, pipes, site, nodes = [], 0, places_.site(doc), mep.graph(doc).nodes
    for net, _state in mep_rain.networks(doc) if site.levels else ():
        for g in buried(nodes, net.members, site.ground):
            a, b = (np.array(p.at, float) for p in nodes[g].ports)
            inside = [z for s in np.linspace(0.0, 1.0, max(int(math.dist(a, b) / 0.05), 1) + 1) for p in [a + (b - a) * s] if box.holds([p]) for z in [float(p[2])]]
            if inside and math.dist(a[:2], b[:2]) > UPRIGHT:
                pipes += 1
                lows.append(min(inside))
    if not lows:
        return ms.Facts("rain")
    out = ms.Facts("rain", pipes, box.top - min(lows))
    out.deep = sw._up(max(out.low + sw.SUMP, sw.SMALLEST))
    out.side = sw.side_for(max(box.deep, out.deep))
    out.fits = box.deep >= out.low + sw.SUMP - sw.UNDER and box.side >= out.side - 1e-6
    return out


def name_of(kind):
    return t("appliance." + kind) if kind in (CHAMBER, *mu.KINDS) else t("mep.rw.name." + kind)
