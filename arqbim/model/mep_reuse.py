"""(0.743) A project's rainwater kept to be used again (docs/ARQSYNTH_AUTOMEP.md §7-R; the request's §24): the buried tank by the last chamber of the
collectors, the pipe that fills it, and — never joined to the drinking water — the pipes from its pump to hose taps on the outer walls, for the
garden and the paving. Read from the project and made in it with the rest of the rainwater, in the same step (model/mep_rain.py).

It is laid when the place's data ask for it (doc.mep.configure's reuse_garden, reuse_paving, reuse_litres) and what takes the rainwater is said
(rain_to): a tank that is full has to let the rest go on. The pipe to the tank leaves the last chamber lower than the way out: the tank fills
first, and once it is full the water goes on to where it went.

A tank or a tap that is there and stays — moved, changed, locked, or the architect's — is gone to, not doubled. The pump is in the tank and is no
product: what it is asked to do is told. No WC, no tap in a room, no joint with the network of drinking water (art. 86.º of DR 23/95)."""

import math
from dataclasses import dataclass, field, replace

import numpy as np
import shapely

from ..core import appliances as ca
from ..core.mep import pieces as pc
from ..core.mep import plumbing as pl
from ..core.mep import rain_out as ro
from ..core.mep import reuse as ru
from ..core.mep import reuse_lay as rl
from ..core.mep import routes as rt
from ..core.mep import sewer as sw
from ..core.mep import zones as zn
from ..ifc.edit import EditRefused
from ..ifc.sanitary import fixture_frame
from ..ifc.services import COLLAR, MIN_PIECE, elbow_takes
from . import drain_calc as dc
from . import mep
from . import mep_made as mm
from . import mep_water as mw

TANK, TAP = ca.RAIN_TANK, ca.GARDEN_TAP
KINDS = (TANK, TAP)
SYSTEM = "reuse"                    # ifc/systems.SYSTEMS: the network that is not of drinking water
POTABLE = ("cold", "hot")
SAMPLE = 0.50                       # m along the walls between two places looked at for a tap
OFF_CORNER = 0.40                   # m: a tap from the building's corners, at the least
OFF_OPENING = 0.15                  # m: …from what is kept clear before a door or a window
OFF_PIPE = 0.35                     # m: …from a downpipe
FRONT = 1.00                        # m kept free in front of a tap
OFF_WALL = pc.TAP_OFF               # m: its pipe's axis from the wall
NEAR_THEIRS = 10.0                  # m: a tap this near one that stays is not wanted
LEVEL = 0.05                        # m: a tank's highest water this near the way out's is at it
SLACK = 0.05                        # m a new tank is filled lower than it needs to be: moved some metres by hand, its pipe still falls to it
BEFORE = (0.90, 0.40)               # m straight into a tank that stays, after a turn: room for that turn's chamber; else as much as there is
ASKEW = math.radians(15.0)          # …or at once from under the tee, when it is so near to straight: TO CONFIRM
SPARE_TEE = 0.06                    # m: of pipe left on each side of the tee that fills the tank
SIZES = {round(d, 4): key for key, d, _inner in ru.PIPES}


@dataclass
class Tap:
    """A tap to be, or one there."""
    foot: tuple                         # (x, y) under its connection
    z: float                            # of its connection
    at: tuple = None                    # (x, y, z of the ground) of the middle of its back; None: it is there
    degrees: float = 0.0
    guid: str = ""


@dataclass
class Found:
    """What is to be laid."""
    need: ru.Need
    area: float = 0.0                                   # m² of roof whose water gets there
    data: dict = None                                   # the new tank's (ru.FIRST), None: one there stays
    corners: list = field(default_factory=list)         # …its four in plan
    shape: ru.Shape = None
    at: tuple = None                                    # …the middle of its back
    degrees: float = 0.0
    off: float = 0.0                                    # m from the walls
    guid: str = ""                                      # the tank that stays
    kept: float = 0.0                                   # l of it
    fill: list = field(default_factory=list)            # [(x, y, z)] of the pipe that fills it, from the tee down and along
    size: tuple = None                                  # (the catalogue's key, m) of it
    outlet: tuple = None                                # (x, y, z) of the tank's pump's pipe
    out_way: tuple = None
    reach: float = rl.OUT                               # m that pipe goes straight out of the tank
    filled: bool = False                                # the rainwater gets to it
    taps: list = field(default_factory=list)            # [Tap]
    net: rl.Net = None
    pump: object = None                                 # pumping.Asked
    low: float = 0.0                                    # z of the least water
    storey: str = ""


# ---------------------------------------------------------------- what is there

@dataclass
class There:
    """A tank or a tap of the project."""
    guid: str
    kind: str
    name: str
    back: tuple
    angle: float
    data: dict
    state: str                                          # "free" | "by_hand" | "locked" | "own"
    ports: dict = field(default_factory=dict)           # {name: ((x, y, z), the way out (x, y, z), whether it is joined)}


def pieces(doc):
    """[There] of the project, by name."""
    ifc, out, system = doc.ifc, [], mm.SYSTEMS["rain"]
    for cls in ("IfcTank", "IfcValve"):
        for e in ifc.file.by_type(cls):
            kind = ifc._params(e).get("Aparelho")
            if kind not in KINDS or doc.get(e.GlobalId) is None:
                continue
            p, stamp = ifc.appliance_params(e.GlobalId), mm.stamp_of(ifc, e.GlobalId, system)
            one = There(e.GlobalId, kind, e.Name or "", tuple(map(float, p["back"])), p["angle"], p.get("supply") or {},
                        mm.state(doc, doc.get(e.GlobalId), e, system, stamp) if stamp is not None else "own")
            for port in ifc.ports(e.GlobalId):
                m = ifc._placement_si(port)
                one.ports[port.Name] = tuple(map(float, m[:3, 3])), tuple(map(float, ifc.port_way(port))), ifc.connected(port) is not None
            out.append(one)
    return sorted(out, key=lambda c: (c.name, c.guid))


def held(doc, members):
    """[GlobalId] of the tanks and taps these pipes are joined to."""
    nodes, mine = mep.graph(doc).nodes, set(members)
    return [p.guid for p in pieces(doc) if p.guid in nodes and any(port.to and port.to[0] in mine for port in nodes[p.guid].ports)]


def goes_with(doc, members):
    """[GlobalId] of what goes when these pipes do, all their water with them: the program's own tank, its pipes and their taps."""
    put = {p.guid: p for p in pieces(doc)}
    out = [g for g in held(doc, members) if put[g].state == "free"]
    for net, state in networks(doc):
        with_ = held(doc, net.members)
        if state == "free" and any(g in out for g in with_):
            out += [*net.members, *(g for g in with_ if put[g].state == "free" and g not in out)]
    return out


def outline(one):
    """A tank's four corners in plan. one: a There."""
    return _corners(one.back, one.angle, ru.shape(one.data))


def litres_of(one):
    """A tank's litres of use."""
    return ru.shape(one.data).litres


def same_data(now, made):
    """Whether a tank still has what the program gave it."""
    if now is None:
        return False
    return all(now[k] == v if isinstance(v, (str, bool)) else abs(float(now[k]) - float(v)) < 1e-3 for k, v in made.items() if k in now)


def networks(doc):
    """[(gr.Network, "free" | "locked" | "by_hand" | "theirs")] of the water that is not for drinking."""
    states = {members[0]: state for members, state in mw.made(doc)}
    return [(net, next((states[g] for g in net.members if g in states), "theirs")) for net in mep.graph(doc).networks if SYSTEM in net.systems]


# ---------------------------------------------------------------- the plan

def _drop(main, d):
    """m from the axis of the way out down to that of the pipe to the tank: a tee looking down and an elbow of two bends of 45°."""
    return math.ceil(100.0 * (main / 2 + COLLAR + elbow_takes(d) + MIN_PIECE + 0.005)) / 100.0


def _tee(out):
    """(where along the way out the pipe to the tank leaves it (m from the last chamber's middle), how long the way out has to be for it, its
    diameter, the pipe to the tank's (key, m)). It leaves past what joins the two pipes."""
    trunk = out.runs[0]
    last = trunk.parts[-1]
    link = next((r for r in out.runs if r.foot is None), None)
    main = link.parts[0].diameter if link is not None else last.diameter
    a, b = trunk.points[-2], trunk.points[-1]
    along = np.subtract(b, a)[:2] / max(math.dist(a[:2], b[:2]), 1e-9)
    turned = float(np.dot(along, out.exit["way"])) < 0.99
    half = last.diameter / 2 + COLLAR
    on = (elbow_takes(main) if turned else 0.0) + (0.20 if main > last.diameter + 1e-6 else 0.0) + SPARE_TEE + half
    return round(on, 3), round(on + half + SPARE_TEE, 3), main, (last.size, last.diameter)


def to_fill(doc, free, pipes):
    """(x, y of where a tank that stays is filled, x, y of the way that connection looks); None: there is none, or its pipe stays too. free, pipes: [GlobalId] of what is made again."""
    for p in pieces(doc):
        if p.kind == TANK and p.guid not in free and "rain" in p.ports and not _is_joined(doc, p, "rain", pipes):
            at, way, _joined = p.ports["rain"]
            return (*at[:2], *way[:2])
    return None


def lay(doc, plan, place, there, site, turn, boxes, others, out=None, to="", feet=()):
    """What is kept of the rainwater put in a mep_rain.Plan: plan.reuse (a Found, None: nothing is), what is to be told in its notes, and — out: the
    ro.Out of its collectors, None: they stay as they are — the pipe that fills the tank in the collectors' lines, their chambers made again for it.
    place: the place's data; there: mep_sewer's reading; site: sewer.Site; boxes: [corners] what is in the ground, grown; others: [ro.Buried];
    feet: the downpipes', for the taps to be off them. Returns [mm.Item]."""
    note = lambda code, **data: plan.notes.append((code, data))                                 # noqa: E731
    free = set(plan.there.free)
    stay = [p for p in pieces(doc) if p.guid not in free]
    tank = min((p for p in stay if p.kind == TANK), key=lambda p: (round(math.dist(p.back[:2], out.exit["outside"]), 2) if out is not None else 0.0, p.name), default=None)
    if tank is None and any(d[0] == TANK for d in plan.there.dropped):
        note("tank_deleted")
        return []
    if out is None and tank is None:
        note("tank_out_stays")
        return []
    feet_in = {r.foot for r in out.runs} if out is not None else set()
    area = sum(p.area for k, p in enumerate(plan.pipes) if k in feet_in)
    found = Found(ru.need(place, area), area, storey=there.levels[0].key)
    items = []
    found.filled = tank is not None and _is_joined(doc, tank, "rain", plan.free)
    if out is not None and not found.filled:
        found.filled = _fill(doc, plan, found, tank, there, site, turn, boxes, others, out, to, note)
        if not found.filled and tank is None:
            return []
    boxes = [*boxes, *(ro.spare([s.at], turn, sw.outer(s.side, s.deep) / 2) for s in out.spots)] if out is not None else list(boxes)
    mine = [rl.Other(o.a, o.b, o.radius, o.water) for o in others]                              # (what is in the ground, and what is to be)
    mine += [rl.Other(a, b, p.diameter / 2) for r in (out.runs if out is not None else ()) for p in r.parts for a, b in zip(p.points, p.points[1:])]
    mine += [rl.Other(a, b, found.size[1] / 2) for a, b in zip(found.fill[1:], found.fill[2:])] if found.fill else []
    if tank is not None:
        found.guid, s = tank.guid, ru.shape(tank.data)
        found.kept, found.low = s.litres, tank.back[2] + s.low
        at, way, _joined = tank.ports["outlet"]
        found.outlet, found.out_way = at, way[:2]
        found.reach = _reach(at, way[:2], tank.back[2], mine, boxes)[1]
        if ru.wanted(place) and area and found.need.litres > 1.05 * s.litres:
            note("tank_small", litres=s.litres, need=found.need.litres)
    else:
        _outlet(found, there.footprint, mine, boxes)
        items.append(mm.Item(TANK, found.storey, tuple(float(round(v, 6)) for v in found.at), found.degrees, found.data))
    plan.reuse = found
    dug = _corners(tank.back, tank.angle, ru.shape(tank.data)) if tank is not None else found.corners
    if tank is None or not _is_joined(doc, tank, "outlet", plan.free):
        items += _to_taps(doc, plan, found, stay, there, site, turn, [*(ro.spare(c, turn, 0.10) for c in boxes), ro.spare(dug, turn, 0.10)], mine, feet, note,
                          ru.wanted(place))
    return items


def _is_joined(doc, tank, name, free):
    """Whether a connection of a tank that stays goes into a pipe that stays too."""
    port = next((p for p in doc.ifc.ports(tank.guid) if p.Name == name), None)
    other = doc.ifc.connected(port) if port is not None else None
    return other is not None and doc.ifc.owner_of(other).GlobalId not in set(free)


def _corners(back, degrees, s):
    """A tank's four in plan."""
    m = fixture_frame(np.asarray(back, float), degrees)
    return [tuple(map(float, (m[:3, 3] + m[:3, 0] * x + m[:3, 1] * y)[:2])) for x, y in ((-s.w / 2, 0), (s.w / 2, 0), (s.w / 2, s.d), (-s.w / 2, s.d))]


def _strips(runs, more):
    """[shapely] of the collectors in plan, `more` m each side."""
    return [shapely.LineString([p[:2] for p in part.points]).buffer(part.diameter / 2 + more, cap_style=2)
            for r in runs for part in r.parts if math.dist(part.points[0][:2], part.points[-1][:2]) > 0.02 or len(part.points) > 2]


def _fill(doc, plan, found, tank, there, site, turn, boxes, others, out, to, note):
    """The tank's place, unless one stays, and the pipe that fills it; the chambers looked for again. Whether it is filled."""
    one = out.exit
    p0, way = np.asarray(one["outside"], float), np.asarray(one["way"], float)
    on, long, main, (size, d) = _tee(out)
    link = next((r for r in out.runs if r.foot is None), None)
    slope = ro.SLOPE
    z = out.leaves - slope * on
    start = (*map(float, p0 + way * on), z)
    if link is None:                                    # (it ends in the last chamber: as much more as the tee takes)
        end = (*map(float, p0 + way * long), out.leaves - slope * long)
        stub = ro.Run([(*map(float, p0), out.leaves), end], None, [ro.Part([(*map(float, p0), out.leaves), end], size, d, out.runs[0].parts[-1].flow)])
    elif math.dist(link.points[0][:2], link.points[1][:2]) < long - 1e-6:
        note("tank_no_tee")
        return False
    drop, high = _drop(main, d) + (SLACK if tank is None else 0.0), z - dc.inner_diameter(main) / 2
    ground = lambda p: site.top(p)                                                              # noqa: E731
    lines = out.lines
    # the last chamber as it is to be, before the tank's place is looked for
    base = (list(lines.nodes), list(lines.pipes))
    end_at = min(range(len(lines.nodes)), key=lambda i: math.dist(lines.nodes[i].at[:2], p0))
    tee, low = len(lines.nodes), (*start[:2], z - drop)
    lines.nodes += [sw.Node(start, "join")]
    lines.pipes += [(end_at, tee, None)]
    lines.nodes += [sw.Node(low, "turn")]
    lines.pipes += [(tee, tee + 1, None)]
    spots, _faults = sw.spots(lines, turn, site)
    last = min(spots, key=lambda s: math.dist(s.at, start[:2]))
    chamber = shapely.Polygon(ro.spare([last.at], turn, sw.outer(last.side, last.deep) / 2))
    rest = [shapely.Polygon(ro.spare([s.at], turn, sw.outer(s.side, s.deep) / 2)) for s in spots if s is not last]
    away = [shapely.LineString([p0, ro._beyond(one)]).buffer(main / 2, cap_style=2)] if link is not None else []
    trunk = _strips([r for r in out.runs if r.foot is not None], 0.0)
    pipes = [shapely.LineString([o.a[:2], o.b[:2]]).buffer(max(o.radius, 0.01)) for o in others if math.dist(o.a[:2], o.b[:2]) > 0.05]
    things = [shapely.Polygon(b) for b in boxes] + list(site.under)
    here = shapely.Point(start[:2]).buffer(0.55)        # (where it leaves: the other pipes that meet there do not stop it)
    solid = shapely.union_all([*rest, chamber, *away, *trunk, *pipes, *things])
    others_ = shapely.union_all([*rest, *(g.difference(here) for g in [*trunk, *away]), *pipes, *things])
    ways = [tuple(map(float, v)) for v in ((way[1], -way[0]), (-way[1], way[0]))] + ([tuple(map(float, way))] if link is None else [])
    if tank is None:
        got = _place(found, there, turn, start, ways, solid, others_, high, z - drop, ground, last)
        if got is None:
            lines.nodes, lines.pipes = base
            note("tank_no_room", litres=found.need.litres)
            return False
        points, bottom = got, z - drop
    else:
        points, bottom = _to_tank(there, tank, turn, start, boxes, [*trunk, *away], others, out, z - drop, note, high, d)
        if points is None:
            lines.nodes, lines.pipes = base
            return False
    if link is None:
        out.runs.append(stub)
        out.ends = min(out.ends, stub.points[-1][2])
    far, fill = 0.0, [start, (*start[:2], bottom)]
    for a, b in zip(points, points[1:]):
        far += math.dist(a[:2], b[:2])
        fill.append((*map(float, b[:2]), bottom - slope * far))
    found.fill, found.size = fill, (size, d)
    # its chambers: where it turns, and in the last one
    lines.nodes[tee + 1] = sw.Node(fill[1], "turn")
    for k, p in enumerate(fill[2:]):
        lines.nodes.append(sw.Node(p, "turn" if k + 3 < len(fill) else "through"))
        lines.pipes.append((len(lines.nodes) - 2 if k else tee + 1, len(lines.nodes) - 1, None))
    dug = shapely.Polygon(found.corners) if tank is None else shapely.Polygon(_corners(tank.back, tank.angle, ru.shape(tank.data)))
    out.spots, out.faults = sw.spots(lines, turn, replace(site, under=[*site.under, dug]))
    return True


def _place(found, there, turn, start, ways, solid, pipes, high, bottom, ground, last):
    """The new tank's place and measures: [(x, y)] of the pipe that fills it, or None."""
    under = last.top - high
    data = dict(ru.FIRST, litres=round(found.need.litres / 100.0) * 100.0, under=round(under, 3), air=round(ru.air_for(under), 3), cells=ru.cells_for(found.need.litres))
    house = there.footprint
    yard = there.lot.buffer(-rl.FROM_LIMIT, join_style=2) if there.lot is not None else house.buffer(rl.FARTHEST + 6.0, join_style=2)
    yard = yard.difference(house).difference(zn.shut(there.tech, "rain", there.levels[0].z - zn.GROUND_DOWN, there.levels[0].z - 0.30))     # (0.746)
    top = high + data["air"] + ru.WALL                  # (its cover, everywhere under the ground)
    shapes = []
    for turned in (False, True):
        s = ru.shape(dict(data, turned=turned))
        shapes += [s] if not shapes or (s.w, s.d) != (shapes[0].w, shapes[0].d) else []
    got = rl.place(start[:2], ways, shapes, yard, house, solid, pipes, turn, lambda corners: all(ground(c) >= top - 1e-6 for c in corners))
    if got is None:
        return None
    middle = np.mean(np.asarray(got.corners), axis=0)
    z = float(ground(middle))
    far = sum(math.dist(a, b) for a, b in zip(got.way, got.way[1:]))
    data.update(turned=got.turned, inlet=round(got.inlet, 4), under=round(z - high, 4), inlet_z=round(high - (bottom - ro.SLOPE * far), 4))
    found.data, found.at, found.degrees = data, (*got.back, z), got.degrees
    found.off, found.corners = got.off, got.corners
    return got.way


def _reach(at, way, ground, mine, boxes):
    """(whether a pipe may leave a tank's outlet with nothing in its way, down or up to where the taps' pipes are, how far straight out it goes)."""
    for reach in rl.REACHES:
        p, q = tuple(map(float, at)), (float(at[0] + way[0] * reach), float(at[1] + way[1] * reach), float(at[2]))
        if rl.clear(p, q, ru.TAP_SIZE / 2, mine, boxes) and rl.clear(q, (*q[:2], ground - rl.DEEP), ru.TAP_SIZE / 2, mine, boxes):
            return True, reach
    return False, rl.OUT


def _outlet(found, house, mine, boxes):
    """The side of the new tank its pump's pipe leaves by, with nothing in its way: the one that looks to the house, else the nearest to it — never
    the back's own corner. mine: [rl.Other] what is in the ground; boxes: [corners] what is dug."""
    m = fixture_frame(np.asarray(found.at, float), found.degrees)
    best = None
    for side in ru.SIDES:
        s = ru.shape(dict(found.data, outlet=side))
        p = m[:3, 3] + m[:3, :3] @ (np.asarray(s.outlet, float) - np.array((s.w / 2, 0.0, 0.0)))
        w = m[:3, :3] @ np.array((*s.out_way, 0.0))
        off = shapely.Point(p[:2] + w[:2] * rl.OUT).distance(house) + (0.5 if side == "back" else 0.0)
        free, reach = _reach(p, w, found.at[2], mine, boxes)
        if best is None or (not free, off) < (best[0][0], best[0][1] - 1e-6):
            best = ((not free, off), side, s, p, w, reach)
    _off, side, s, p, w, found.reach = best
    found.data["outlet"] = side
    found.shape, found.outlet, found.out_way = s, tuple(map(float, p)), tuple(float(v) for v in w[:2])
    found.kept, found.low = s.litres, found.at[2] + s.low


def _to_tank(there, tank, turn, start, boxes, own, others, out, lowest, note, high, d):
    """([(x, y)] of the pipe to the tank that stays, z it starts along at), (None, None): it cannot be filled from there."""
    at, way, _joined = tank.ports["rain"]
    s, boxes = ru.shape(tank.data), [b for b in boxes if not shapely.Polygon(b).contains(shapely.Point(at[:2]))]       # (all but its own)
    off = np.subtract(start[:2], at[:2])
    along, aside = float(off @ np.asarray(way[:2])), abs(float(off[0] * way[1] - off[1] * way[0]))
    theirs, axis = [rl.Other(o.a, o.b, o.radius, o.water) for o in others], np.asarray(out.exit["way"], float)
    straight = along >= BEFORE[1] and aside <= along * math.tan(ASKEW) and abs(float(off @ axis)) < 0.5 * float(np.linalg.norm(off)) \
        and rl.clear((*start[:2], lowest), at, d / 2, theirs, boxes)
    for before in BEFORE:
        points = [tuple(map(float, start[:2])), tuple(map(float, at[:2]))] if straight else _way_to(there, tank, s, turn, start, boxes, own, others, out, before)
        if points is not None:
            break
    if points is None:
        note("tank_no_way", names=[tank.guid])
        return None, None
    z = at[2] + ro.SLOPE * sum(math.dist(a, b) for a, b in zip(points, points[1:]))
    if z > lowest + 1e-3:
        note("tank_high", names=[tank.guid], cm=max(math.ceil(100.0 * (z - lowest) - 1e-6), 1))
        return None, None
    level = tank.back[2] + s.high - high
    if abs(level) > LEVEL:
        note("tank_over" if level > 0 else "tank_under", names=[tank.guid], m=abs(level))
    return points, z


def _zones(there):
    """(0.746) The technical zones as the pipes in the ground round the house find them."""
    return zn.extra(there.tech, "rain", there.levels[0].z - zn.GROUND_DOWN, there.levels[0].z - 0.30)[0]


def _way_to(there, tank, s, turn, start, boxes, own, others, out, last):
    """[(x, y)] from under the tee to a tank that stays, the `last` m straight into it; None: there is no way."""
    at, way, _joined = tank.ports["rain"]
    before = tuple(float(at[k] + way[k] * last) for k in range(2))
    dug = [ro.spare(_corners(tank.back, tank.angle, s), turn, 0.10)]
    ground = ro.ground_of(there.footprint, there.lot, turn, [b for b in boxes if not shapely.Polygon(b).contains(shapely.Point(before))] + dug, 0.60, _zones(there))
    closed = [(r.points[k][:2], r.points[k + 1][:2]) for r in out.runs for k in range(1 if r.foot is not None else 0, len(r.points) - 1)]
    found = rt.way(ground, before, (), start[:2], out.exit["way"], (-way[0], -way[1]), 0.40, [(o.a[:2], o.b[:2]) for o in others if math.dist(o.a[:2], o.b[:2]) > 0.05],
                   closed=closed, crossing=rt.CROSSING)
    return None if found is None or found.cost > ro.NO_WAY else pl._straight([*found.points, at[:2]])


# ---------------------------------------------------------------- the taps

def _to_taps(doc, plan, found, stay, there, site, turn, boxes, mine, feet, note, more):
    """The taps and the pipes that go to them: [mm.Item] of the new ones. mine: [rl.Other] the pipes in the ground; more: whether new ones are
    asked for."""
    if any(state != "free" for _net, state in networks(doc) if state != "theirs"):
        note("reuse_stays")
        return []
    theirs = [p for p in stay if p.kind == TAP]
    taps = [Tap(tuple(p.ports[SYSTEM][0][:2]), p.ports[SYSTEM][0][2], guid=p.guid) for p in theirs if SYSTEM in p.ports]
    spots, whole = _spots(doc, plan, there, feet, boxes, found.outlet[:2]) if more else ([], 0.0)
    wanted = max(ru.taps_for(whole) - len(taps), 0 if taps else 1)
    spots = [s for s in spots if all(math.dist(s[0], t.foot) > NEAR_THEIRS for t in taps)
             and rl.clear((*s[0], s[2] - rl.DEEP), (*s[0], s[2]), ru.TAP_SIZE / 2, mine)] if wanted else []
    new = [spots[k] for k in rl.spread([s[0] for s in spots], wanted, found.outlet[:2])]
    short = max(wanted - len(new), 0) if more else 0
    gone = [d for d in plan.there.dropped if d[0] == TAP]
    for d in gone[:len(new)]:                           # (one he deleted does not come back)
        new.remove(min(new, key=lambda s: math.dist(s[0], d[2:4])))
    if not new and not taps:
        if more:
            note("taps_deleted" if gone else "no_tap")
        return []
    if short:
        note("few_taps", n=len(new) + len(taps), asked=ru.taps_for(whole))
    taps += [Tap(p, z + ru.TAP_HIGH, (*face, z), degrees) for p, face, z, degrees in new]
    ground = rl.ground_of(there.footprint, there.lot, turn, boxes, _zones(there))
    d = ru.PIPES[0][1]
    level = min(site.top(t.foot) for t in taps)
    heights = [level - rl.DEEP]
    if mine:                                            # (under all of them, when they are too near the ground to go over)
        heights.append(min(min(o.a[2], o.b[2]) - o.radius for o in mine) - rl.UNDER_WATER - d / 2)
    heights = [found.outlet[2] if abs(z - found.outlet[2]) < rl.RISE else z for z in heights]
    net = rl.network(found.outlet[:2], found.out_way, [t.foot for t in taps], ground, mine, list(dict.fromkeys(heights)), d / 2, found.reach)
    if net.lost:
        note("tap_no_way", n=len(net.lost))
    if not net.runs:
        return []
    found.net, found.taps = net, taps
    up = max(t.z for t in taps) - net.z
    lost, _way = rl.longest(net, up)
    found.pump = ru.pump_for(len(net.runs), max(t.z for t in taps) - found.low, lost)
    return [mm.Item(TAP, found.storey, tuple(float(round(v, 6)) for v in t.at), t.degrees, {}) for k, t in enumerate(taps) if t.at is not None and k not in net.lost]


def _spots(doc, plan, there, feet, boxes, start):
    """([((x, y) under the tap, (x, y) of the wall's face, z of the ground, its degrees)] where a tap may be, m round the house).
    start: (x, y) of the tank's outlet: straight before it is one of them."""
    where = plan.site
    face = where.faces[0]
    parts = [g for g in getattr(face, "geoms", [face]) if g.geom_type == "Polygon" and g.area > 1.0]
    if not parts:
        return [], 0.0
    from .mep_rain_out import footings
    dug = [shapely.Polygon(b) for b in boxes]
    under = [(p, top) for p, top, _low in footings(doc)]
    openings, out, whole = where.openings[0], [], 0.0
    lot = there.lot
    r = ru.TAP_SIZE / 2
    for g in sorted(parts, key=lambda g: -g.area):
        ring = [np.asarray(p[:2], float) for p in g.exterior.coords]
        side = 1.0 if g.exterior.is_ccw else -1.0
        for a, b in zip(ring, ring[1:]):
            long = float(np.linalg.norm(b - a))
            if long > 2 * OFF_CORNER:
                d = (b - a) / long
                n = np.array((d[1], -d[0])) * side
                before_it = float(np.dot(np.asarray(start, float) - a, d))
                for s in sorted({*np.linspace(OFF_CORNER, long - OFF_CORNER, max(int((long - 2 * OFF_CORNER) / SAMPLE), 1) + 1),
                                 *([before_it] if OFF_CORNER <= before_it <= long - OFF_CORNER else [])}):
                    at = a + d * s
                    foot = at + n * OFF_WALL
                    front = shapely.box(-0.30, 0.02, 0.30, FRONT)
                    front = shapely.transform(front, lambda c: at + np.outer(c[:, 0], d) + np.outer(c[:, 1], n))        # noqa: B023
                    point = shapely.Point(foot)
                    if front.intersects(face) or lot is not None and not lot.contains(front) or any(o.distance(point) < OFF_OPENING for o in openings) \
                            or any(math.dist(f[:2], foot) < OFF_PIPE for f in feet) or any(q.distance(point) < 0.05 for q in dug):
                        continue
                    z = where.ground(tuple(foot))
                    if any(top > z - rl.DEEP - 0.10 and p.distance(point) < r + 0.03 for p, top in under) or _taken(where, front, z):
                        continue
                    x = np.array((n[1], -n[0]))
                    out.append((tuple(map(float, foot)), tuple(map(float, at)), float(z), math.degrees(math.atan2(x[1], x[0]))))
            whole += long
    return out, whole


def _taken(where, front, z):
    """Whether something stands in front of a tap."""
    x0, y0, x1, y1 = front.bounds
    b = where.boxes
    near = (b[:, 0] < x1) & (b[:, 3] > x0) & (b[:, 1] < y1) & (b[:, 4] > y0) & (b[:, 2] < z + 1.20) & (b[:, 5] > z + 0.05)
    return any(where._shadow(*where.things[k]).intersects(front) for k in np.flatnonzero(near))


def guids_of(plan, guids):
    """{TANK: its GlobalId, the place of a tap among those of plan.reuse: its} — guids: those of the plan's items, as made."""
    found, put = plan.reuse, {TANK: plan.reuse.guid}
    new = iter([k for k, t in enumerate(found.taps) if t.at is not None and k not in found.net.lost] if found.net is not None else ())
    for item, g in zip(plan.items, guids):
        if item.kind == TANK:
            put[TANK] = g
        elif item.kind == TAP:
            put[next(new)] = g
    put.update((k, t.guid) for k, t in enumerate(found.taps) if t.guid)
    return put


def sign(found):
    """What is laid, for the plan's word of itself."""
    r = lambda q: [round(float(v), 3) for v in q]                                               # noqa: E731
    return [found.guid, found.size and found.size[0], [r(p) for p in found.fill], found.net and [round(found.net.z, 3), [[r(p) for p in run.points] for run in found.net.runs]]]


# ---------------------------------------------------------------- making it

def run_points(found, n):
    """[(x, y, z)] of a run: out of the tank at its outlet's height, then at the network's, then up to its tap."""
    net, run = found.net, found.net.runs[n]
    points = [(*p, net.z) for p in run.points]
    if run.into is None:
        z = found.outlet[2]
        points = [(*run.points[0], z)] + ([(*_out(found), z), (*_out(found), net.z)] if abs(net.z - z) > 1e-6 else []) + points[1:]
    points.append((*run.points[-1], found.taps[run.tap].z))
    return [p for k, p in enumerate(points) if not k or math.dist(p, points[k - 1]) > 1e-4]


def _out(found):
    return tuple(float(p + w * found.reach) for p, w in zip(found.outlet[:2], found.out_way))


def size_of(run):
    """The catalogue's key of a run: the thickest it needs, all along."""
    return ru.size_for(run.taps[0][1])[0]


def make(ifc, maker, found, guids, storey):
    """The pipe that fills the tank and those to the taps, joined. guids: {TANK: its GlobalId, the place of a tap among found.taps: its}. Returns
    ([the pipes that fill it], {pipe: the place of its run} of the others); what of the way out is past the tee is in its group (maker.groups)."""
    port = lambda g, name: next((p for p in ifc.ports(g) if p.Name == name), None)             # noqa: E731

    def laid(points, size, system, key):
        pipes = [maker.pipe(size, p, q, storey, system) for p, q in zip(points, points[1:])]
        maker.groups[key] = set(pipes)
        for first, second in zip(pipes, pipes[1:]):
            maker.join_ends(first, second, system)
        return pipes

    def joined(pipe, guid, name, at_end):
        found_ = port(guid, name)
        if found_ is not None and ifc.connected(found_) is None:
            ifc.connect_to_port(pipe, found_, at_end)
    if found.fill:
        way_out = maker.groups[max((k for k in maker.groups if isinstance(k, tuple) and k[0] == "rain"), key=lambda k: k[1])]
        pipes = laid(found.fill, found.size[0], "rain", (SYSTEM, "fill"))
        if not maker.tee(way_out, found.fill[0], pipes[0], "rain"):
            raise EditRefused("not_editable")
        for g in way_out:                                   # (past the tee it is still the way out)
            ifc._set_params(ifc.by_guid(g), {mw.LINK: "1"})
        joined(pipes[-1], guids[TANK], "rain", True)
    runs = found.net.runs if found.net is not None else ()
    for n, run in enumerate(runs):
        pipes = laid(run_points(found, n), size_of(run), SYSTEM, (SYSTEM, n))
        if run.into is None:
            joined(pipes[0], guids[TANK], "outlet", False)
        elif not maker.tee(maker.groups[(SYSTEM, run.into)], (*run.points[0], found.net.z), pipes[0], SYSTEM):
            raise EditRefused("not_editable")
        joined(pipes[-1], guids[run.tap], SYSTEM, True)
    return sorted(maker.groups.get((SYSTEM, "fill"), ())), {g: n for n in range(len(runs)) for g in maker.groups[(SYSTEM, n)]}


# ---------------------------------------------------------------- as it is

@dataclass
class Row:
    """A pipe of the water that is not for drinking, as it is."""
    guid: str
    d: float
    length: float
    taps: int = 0                       # how many it serves
    flow: float = 0.0                   # l/s


@dataclass
class Now:
    """What is kept of a project's rainwater, as it is."""
    tanks: list = field(default_factory=list)           # [There]
    taps: list = field(default_factory=list)            # [There]
    rows: list = field(default_factory=list)            # [Row]
    lengths: dict = field(default_factory=dict)         # {«Ø25»: m}
    litres: float = 0.0
    need: ru.Need = None                                # what the place's data ask for, by the roofs that get there
    area: float = 0.0
    pump: object = None                                 # pumping.Asked of the tank's
    faults: list = field(default_factory=list)          # [(code, GlobalId, {…})]
    asked: bool = False                                 # the place's data ask for it

    @property
    def any(self):
        return bool(self.tanks or self.taps or self.rows)


FAULTS = ("cross", "tap_potable", "tank_dry", "tank_over", "tank_small", "tap_loose", "no_taps")
BAD = FAULTS[:4]                    # those that make it wrong, whatever else is still to be said


def check(doc, nodes, areas):
    """The Now of a project. areas: {what gives its water to a rain network (GlobalId): m² of roof}."""
    out, ifc, place = Now(), doc.ifc, mep.settings(doc)
    found = pieces(doc)
    out.tanks, out.taps = [p for p in found if p.kind == TANK], [p for p in found if p.kind == TAP]
    out.asked = ru.wanted(place)
    nets = networks(doc)
    if not found and not nets:
        return out
    of = {g: net for net in mep.graph(doc).networks for g in net.members}
    joined = lambda guid, name: next((of.get(p.to[0]) for p in (nodes[guid].ports if guid in nodes else ()) if p.system == name and p.to), None)       # noqa: E731
    for tank in out.tanks:
        s = ru.shape(tank.data)
        out.litres += s.litres
        rain = joined(tank.guid, "rain")
        mine = sum(areas.get(g, 0.0) for g in {g for g, _p, _m in rain.equipment}) if rain is not None else 0.0
        out.area += mine
        if rain is None or "rain" not in rain.systems or not mine:
            out.faults.append(("tank_dry", tank.guid, {}))
        else:
            # (the pipe that comes to it has to leave its network lower than the water goes on from there)
            ends = [nodes[g].ports[k].at[2] for g, k in rain.free if nodes[g].kind == "segment"]
            if ends and tank.back[2] + s.high < min(ends) - 0.50 - LEVEL or ends and tank.back[2] + s.high > max(p.at[2] for g in rain.members for p in nodes[g].ports):
                out.faults.append(("tank_over", tank.guid, {}))
    if out.asked:
        out.need = ru.need(place, out.area)
        if out.tanks and out.need.litres > 1.05 * out.litres:
            out.faults.append(("tank_small", out.tanks[0].guid, {"litres": out.litres, "need": out.need.litres}))
    for net, _state in nets:
        if any(s in POTABLE for s in net.systems):
            out.faults.append(("cross", next(g for g in net.members if nodes[g].kind == "segment"), {}))
    for tap in out.taps:
        net = joined(tap.guid, SYSTEM)
        if net is None:
            out.faults.append(("tap_loose", tap.guid, {}))
        elif SYSTEM not in net.systems and any(s in POTABLE for s in net.systems):
            out.faults.append(("tap_potable", tap.guid, {}))
    if out.tanks and not any(joined(t.guid, SYSTEM) is not None for t in out.taps):
        out.faults.append(("no_taps", out.tanks[0].guid, {}))
    _flows(doc, out, nodes, nets)
    out.faults.sort(key=lambda f: (FAULTS.index(f[0]), str(f[1])))
    return out


def ways(nodes, tank):
    """{(member): (the taps past it, m from the tank to its far end, the losses so far in m)} following the pipes from a tank's outlet; {}: nothing is joined."""
    port = next((p for p in nodes[tank].ports if p.system == SYSTEM and p.to), None) if tank in nodes else None
    if port is None:
        return {}, []
    out, order, todo = {}, [], [(port.to[0], port.to[1], None)]
    while todo:
        g, k, parent = todo.pop()
        if g in out or g not in nodes or nodes[g].kind == "equipment":
            continue
        out[g] = [parent, k, set()]
        order.append(g)
        for j, p in enumerate(nodes[g].ports):
            if j != k and p.to and p.to[0] in nodes:
                if nodes[p.to[0]].kind == "equipment":
                    out[g][2].add(p.to[0])
                else:
                    todo.append((p.to[0], p.to[1], g))
    for g in reversed(order):
        if out[g][0] is not None:
            out[out[g][0]][2] |= out[g][2]
    return out, order


def _flows(doc, out, nodes, nets):
    """What goes in each pipe, by the taps past it, and what the pump is asked for."""
    from .water_calc import inner_diameter
    ifc, taps, told = doc.ifc, {t.guid: t for t in out.taps}, {}
    for tank in out.tanks:
        found, order = ways(nodes, tank.guid)
        lost, served = {}, set()
        for g in order:
            parent, _k, mine = found[g]
            n = len([x for x in mine if x in taps])
            before = lost.get(parent, 0.0)
            if nodes[g].kind == "segment":
                d = float(max(ifc._size(ifc.by_guid(g))))
                long, flow = math.dist(nodes[g].ports[0].at, nodes[g].ports[1].at), ru.flow_for(n)
                told[g] = Row(g, d, long, n, flow)
                before += ru.losses([(long, inner_diameter(d), n)]) if n else 0.0
            lost[g] = before
            served |= {(x, before) for x in mine if x in taps and any(p.to and p.to[0] == x for p in nodes[g].ports)}
        if served:
            low = tank.back[2] + ru.shape(tank.data).low
            rise = max(taps[x].ports[SYSTEM][0][2] for x, _l in served) - low
            asked = ru.pump_for(len(served), rise, max(v for _x, v in served))
            out.pump = asked if out.pump is None or asked.head > out.pump.head else out.pump
    for net, _state in nets:
        for g in net.members:
            if nodes[g].kind == "segment" and len(nodes[g].ports) == 2:
                row = told.get(g) or Row(g, float(max(ifc._size(ifc.by_guid(g)))), math.dist(nodes[g].ports[0].at, nodes[g].ports[1].at))
                out.rows.append(row)
                name = "Ø{:.0f}".format(1000.0 * row.d)
                out.lengths[name] = out.lengths.get(name, 0.0) + row.length


def starts(doc, nodes):
    """[({…}, (the pipe that leaves the tank, that end of it))], as mep_center.starts wants them: the way its water goes."""
    out = []
    for p in pieces(doc):
        port = next((q for q in nodes[p.guid].ports if q.system == SYSTEM and q.to), None) if p.kind == TANK and p.guid in nodes else None
        if port is not None and port.to[0] in nodes and nodes[port.to[0]].kind == "segment":
            out.append(({"system": SYSTEM, "entry": port.to, "source": p.guid, "why": "", "pipes": {}, "fixtures": {}, "elbows": {}}, tuple(port.to)))
    return out
