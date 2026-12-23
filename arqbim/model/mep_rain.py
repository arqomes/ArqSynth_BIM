"""(0.741) AutoMEP's rainwater on a project (docs/ARQSYNTH_AUTOMEP.md §7-P; the request's §23): the gutters of the eaves that have none, joined
round the corners; the outlets where they are needed, by the building's corners and clear of doors and windows; the downpipes against the
walls to the ground; and, on a flat roof, its drains with their way out to the front — all of it worked out from the roofs as they are
(model/rain_calc.py, core/mep/rain.py) and made in one undo step.

The gutters, outlets and drains are mep_made's: the architect's changes stay, and what he deleted does not come back. The downpipes carry the
pipes' own mark (model/mep_water.py): one he locked, changed or drew on stays. His own gutters and drains are gone on from: they get the
outlets and the pipes they have not.

The rain's intensity is the place's (doc.mep.configure) or that of the region chosen in the Verifier's settings. With neither, the gutters
and pipes are laid by the distances only and are said to be sized by nothing. Where the water goes from the foot of the pipes is the architect's
to say: (0.742) once it is said, the buried collectors, their chambers and the way out come with the rest (model/mep_rain_out.py); until then
they stop at the ground. No pipe of rain is ever joined to the sewers."""

import hashlib
import json
import math
import re
from dataclasses import dataclass, field, replace

import numpy as np

from ..core import rainwater
from ..core.mep import graph as gr
from ..core.mep import plumbing as pl
from ..core.mep import rain as rn
from ..i18n import lang, t
from ..ifc.architecture import GUTTER_DROP, GUTTER_JOIN, GUTTER_SHAPES
from ..ifc.edit import EditRefused
from ..ifc.rain import DRAIN, OUTLET, drain_port, outlet_port
from . import mep
from . import mep_made as mm
from . import mep_rain_out as mo
from . import mep_rain_places as places_
from . import mep_reuse as mu
from . import mep_water as mw
from . import rain_calc
from .kept import Kept
from .water_calc import _ports

STAMP = "AutoMEPPluvial"            # an element's (model/mep_made.py), and the building's: what was last made
LAID = "AutoMEPPluvialRede"         # the building's: the downpipes last laid (their signature, how many, how many ends joined)
CLASSES = ("IfcPipeSegment", "IfcWasteTerminal", "IfcDistributionChamberElement", "IfcTank", "IfcValve")
GUTTER = "gutter"
KINDS = (GUTTER, OUTLET, DRAIN, mo.CHAMBER, *mu.KINDS)
PUT = (mo.CHAMBER, *mu.KINDS)       # what stands in the ground, or by a wall, by itself
DEFAULTS = {"shape": ""}            # the new gutters' section: "" — as those there are, or a box
DROPPED = 0.60                      # m: a place this near one he deleted is the same place
FROM_EDGE = 0.25                    # m: a flat roof's drain is no nearer than this to its edge…
OFF_PARAPET = 0.18                  # m: …nor than this to a parapet
MOST_IN = 1.20                      # m: …nor farther than this from the edge its pipe goes out by
JOIN_FROM = 3.00                    # m: a drain of the architect's this near an edge is joined; farther in, its pipe is his
BY_THE_EDGE = 1.00                  # m: how near each other the places looked at along a flat roof's edge are
OFF_CORNER = 0.60                   # m: …and from its corners
BY_CORNERS = 2.5                    # m: how much farther the water may run for the pipe to go down by a corner of the building
FAR_FROM_GROUND = 0.30              # m: a downpipe that ends higher than this over the ground ends in the air
_KEPT = Kept()


@dataclass
class Pipe:
    """A downpipe to be laid."""
    role: str                       # "o<place of its outlet among the items>" | the GlobalId of an outlet or a drain that is there
    points: list
    size: str                       # the catalogue's key
    area: float                     # m² of roof
    down: places_.Down = None
    way: tuple = None               # the way an architect's drain with no connection gets one


@dataclass
class Plan:
    there: mm.There
    options: dict
    site: places_.Site = None
    rain: float = None              # mm/h, None: nobody said
    whose: str = "assumed"
    lines: list = field(default_factory=list)       # [rain_calc.Line]: those that stay and those to be made
    chains: list = field(default_factory=list)
    items: list = field(default_factory=list)       # [mm.Item]
    of: list = field(default_factory=list)          # what each is: ("gutter", place in `lines`) | ("outlet", line) | ("drain", roof)
    cuts: dict = field(default_factory=dict)        # {place in `lines`: (the way of the gutter it meets at its a, at its b)}
    pipes: list = field(default_factory=list)       # [Pipe]
    notes: list = field(default_factory=list)       # [(code, {…})]
    free: list = field(default_factory=list)        # the pipes and fittings that may be made again
    free_pipes: list = field(default_factory=list)
    stay: list = field(default_factory=list)        # [(members, "locked" | "by_hand" | "theirs", [the outlets it comes from])]
    held: list = field(default_factory=list)        # its outlets and chambers that go with a network that stays
    out: mo.Found = None                            # (0.742) what is buried, None: the downpipes stop at the ground
    reuse: mu.Found = None                          # (0.743) what is kept to be used again, None: nothing is
    stay_reuse: list = field(default_factory=list)  # …the members of its networks that stay, but for the architect's own
    same: dict = field(default_factory=dict)
    sign: str = ""
    idle: bool = False
    nothing: bool = False


# ---------------------------------------------------------------- what is there

def kind_of(ifc, e):
    if e.is_a("IfcFlowSegment"):
        return GUTTER if ifc.kind_of(e.GlobalId) == "gutter" else None
    if e.is_a("IfcDistributionChamberElement"):             # (0.742)
        return mo.CHAMBER if ifc._params(e).get("Aparelho") == mo.CHAMBER else None
    if e.is_a("IfcTank") or e.is_a("IfcValve"):             # (0.743)
        kind = ifc._params(e).get("Aparelho")
        return kind if kind in mu.KINDS else None
    p = ifc.rain_params(e.GlobalId)
    return p["kind"] if p is not None else None


def place(doc, o, e):
    m = doc.ifc._placement_si(e)
    return (*map(float, m[:3, 3]), math.degrees(math.atan2(m[1, 0], m[0, 0])))


def as_made(ifc, e, stamp):
    """Whether a gutter still has the section the program gave it, and a chamber its measures."""
    data = stamp.get("d") or {}
    if stamp.get("k") == GUTTER:
        w, h = ifc.gutter_size(e.GlobalId)
        return abs(w - data.get("w", w)) < 1e-4 and abs(h - data.get("h", h)) < 1e-4 and ifc.gutter_shape(e.GlobalId) == data.get("shape") \
            and not ifc.downpipes_of(e.GlobalId)
    if stamp.get("k") == mo.CHAMBER:
        now = ifc.supply_data(e.GlobalId)
        return all(abs(now[k] - data.get(k, now[k])) < 1e-6 for k in ("side", "deep")) and now["sealed"] == bool(data.get("sealed"))
    if stamp.get("k") == mu.TANK:
        return mu.same_data(ifc.supply_data(e.GlobalId), data)
    return True


def networks(doc):
    """[(gr.Network, "free" | "locked" | "by_hand" | "theirs")] of the rainwater, whoever made them."""
    states = {members[0]: state for members, state in mw.made(doc)}
    return [(net, next((states[g] for g in net.members if g in states), "theirs")) for net in mep.graph(doc).networks if "rain" in net.systems]


def _feeds(nodes, net):
    return [g for g, k, _m in net.equipment if nodes[g].ports[k].flow == "out"]


# ---------------------------------------------------------------- the plan

def plan(doc, values=None, again=False, **options):
    """What generating the rainwater would do now. values: the place's data to be kept with it; again (0.743): the tank and the taps he deleted are
    asked for again."""
    there = mm.there(doc, SYSTEM)
    if again:
        there.dropped = [d for d in there.dropped if d[0] not in mu.KINDS]
    before = there.options or {}
    options = {"shape": options.get("shape") or before.get("shape") or ""}
    out = Plan(there, options)
    rain, out.whose = rain_calc.intensity_of(doc)
    said = (values or {}).get("rain")
    if said is not None:
        rain, out.whose = (float(said), "said") if said else (rain, "region" if out.whose == "region" else "assumed")
    out.rain = rain if out.whose != "assumed" else None
    nodes = mep.graph(doc).nodes
    for net, state in networks(doc):
        if state == "free":
            out.free += net.members
            out.free_pipes += [g for g in net.members if nodes[g].kind == "segment"]
        else:
            out.stay.append((list(net.members), state, _feeds(nodes, net)))
    for net, state in mu.networks(doc):                                        # (0.743)
        if state == "free":
            out.free += net.members
            out.free_pipes += [g for g in net.members if nodes[g].kind == "segment"]
        elif state != "theirs":
            out.stay_reuse += net.members
    fed = {g for _m, _s, these in out.stay for g in these}
    fixed = [g for members, _s, _f in out.stay for g in members]
    boxed = {*mo.held(doc, fixed), *mu.held(doc, fixed + out.stay_reuse)} if fixed or out.stay_reuse else set()
    for g in [g for g in there.free if g in fed or g in boxed]:                 # (it goes with a pipe that stays)
        there.free.pop(g)
        there.by_hand.append(g)
        out.held.append(g)
    roofs = rain_calc.roofs(doc)
    flats = _flats(doc, roofs)
    out.site = places_.site(doc)
    if not (roofs.eaves or flats or roofs.loose or roofs.water.held) or not out.site.levels:
        out.nothing = not there.free and not out.free
        if out.nothing:
            return out
    else:
        _Builder(doc, out, roofs, flats, fed).run()
        for item in mo.lay(doc, out, values):               # (0.742: where the water goes from there)
            out.items.append(item)
            out.of.append((item.kind, None))
    out.same = mm.match(there, out.items)
    out.sign = _sign(out)
    apart = {g for f in mep.graph(doc).findings if f.code == "apart" for g in f.elements}
    still = _laid(doc.ifc) == dict(_count(doc.ifc, out.free_pipes), sign=out.sign) if out.free_pipes or out.pipes else True
    out.idle = still and not apart & set(out.free) and len(out.same) == len(out.items) and len(there.free) == len(out.same) \
        and (there.options == options or not out.items and there.options is None)
    return out


def _flats(doc, roofs):
    """[(id, rn.Plane, z of its underside)] of the flat roofs: those that are roofs, and the last storey's slab when nothing covers it."""
    out = []
    for plane in roofs.water.flat:
        o = doc.get(plane.roof)
        out.append((plane.roof, plane, float(o.mesh.bounds()[0][2])))
    if out or roofs.planes or roofs.loose:
        return out
    from .mep_supply import flat_roof
    found = flat_roof(doc)
    if found is None:
        return out
    ring, z = found
    slab = next((o for o in sorted(doc.objects.values(), key=lambda o: str(o.id)) if getattr(o, "ifc_class", "") == "IfcSlab"
                 and o.mesh.bounds() is not None and abs(float(o.mesh.bounds()[1][2]) - z) < 0.011
                 and mw._shadow(o.mesh).intersects(ring.representative_point())), None)
    if slab is not None:
        out.append((slab.id, rn.Plane(slab.id, ring, (0.0, 0.0, float(z))), float(slab.mesh.bounds()[0][2])))
    return out


def _angle(way):
    return math.degrees(math.atan2(way[1], way[0]))


class _Builder:
    def __init__(self, doc, out, roofs, flats, fed):
        self.doc, self.ifc, self.out, self.roofs, self.flats, self.fed = doc, doc.ifc, out, roofs, flats, fed
        self.site, self.skip = out.site, set(out.there.free)
        self.feet = {}                                      # {(roof, eave's height): z of the eave's lower edge}

    def note(self, code, **data):
        self.out.notes.append((code, data))

    def run(self):
        out = self.out
        out.lines = rain_calc.lines_of(self.doc, self.skip)
        self.shape = out.options["shape"] or next((GUTTER_SHAPES[1] if v.half else GUTTER_SHAPES[0] for v in out.lines), GUTTER_SHAPES[0])
        self.new_gutters(rain_calc.share(self.roofs, out.lines))
        rain_calc.hang_outlets(self.ifc, out.lines, self.skip)      # (one that stays, on a gutter that is made again)
        rain_calc.share(self.roofs, out.lines)
        out.chains = rain_calc.chains(out.lines)
        for chain in out.chains:
            self.chain(chain)
        self.make_gutters()
        for flat in self.flats:
            self.flat(*flat)
        low = []                                            # [[a place of a level low line, the m² that run to it from its two sides]]
        for at, area, _roof in self.roofs.water.held:
            same = next((v for v in low if math.dist(v[0], at[:2]) < 0.5), None)
            if same is None:
                low.append([tuple(at[:2]), area])
            else:
                same[1] += area
        for at, area in low:
            if area > 1.0:
                self.note("valley", m2=area, at=at)
        if self.roofs.loose:
            self.note("organic", names=list(self.roofs.loose))

    def dropped(self, kind, at):
        return any(d[0] == kind and math.dist(d[2:4], at[:2]) < DROPPED for d in self.out.there.dropped)

    # ---------------------------------------- gutters

    def new_gutters(self, bare):
        """A gutter along each piece of eave that has none."""
        out, half = self.out, self.shape == GUTTER_SHAPES[1]
        near = [v for v in out.lines]
        width, depth = rn.SECTIONS[0]
        sloped = against = inside = 0.0
        for eave, s0, s1, area in bare:
            if s1 - s0 < rain_calc.BARE or area <= rn.LEAST_WATER:
                continue
            if not eave.level:
                sloped += area
                continue
            free, high, within = places_.clear_of(self.site, eave, s0, s1)
            free = [(a, b) for a, b in free if b - a >= rain_calc.BARE]
            against += area * high / (s1 - s0) if high > 0.05 else 0.0
            inside += area * within / (s1 - s0) if within > 0.05 else 0.0
            d = np.subtract(eave.b, eave.a) / eave.length
            for a, b in free:
                p, q = (tuple(float(c) for c in np.asarray(eave.a) + d * s) for s in (a, b))
                line = rain_calc.Line("", p, q, eave.out, width, width / 2 if half else depth, half)
                x, _y, start, _length, _f = self.ifc._gutter_frame(np.asarray(p), np.asarray(q), (*eave.out, 0.0))
                if self.dropped(GUTTER, start):
                    self.note("deleted", m=b - a)
                    continue
                near.append(line)
        out.lines = near
        if sloped:
            self.note("sloped", m2=sloped)
        if against:
            self.note("against", m2=against)
        if inside:
            self.note("inside", m2=inside)

    def foot(self, line):
        """z of the eave's lower edge over a gutter: a pipe goes back under it."""
        middle = np.asarray(line.at(line.length / 2))
        d = np.subtract(line.b, line.a)[:2] / line.length
        best = float(middle[2])
        for guid, z0, z1, o in self.site.roofs:
            if not z0 - 0.05 <= middle[2] <= z1 + 0.05:
                continue
            v = np.asarray(o.mesh.verts, float)
            off = np.abs((v[:, :2] - middle[:2]) @ np.asarray(line.out))
            along = np.abs((v[:, :2] - middle[:2]) @ d)
            on = (off < rain_calc.BESIDE) & (along < line.length / 2 + 0.05) & (v[:, 2] < middle[2] + 0.05) & (v[:, 2] > middle[2] - 1.0)
            if on.any():
                best = min(best, float(v[on, 2].min()))
        return best

    def spot(self, line, on, size):
        """(where the outlet of a gutter is, the Down of its pipe) at a place on it, or None. size: the pipe's diameter."""
        p, out = line.at(on), line.out
        at = (p[0] + out[0] * line.width / 2, p[1] + out[1] * line.width / 2, p[2] - GUTTER_DROP - line.depth)
        top = outlet_port(at, size)
        key = id(line)
        if key not in self.feet:
            self.feet[key] = self.foot(line)
        turn = min(self.feet[key] - rn.UNDER_EAVE - size / 2, top[2] - 0.12)
        down = self.site.down(top, (-out[0], -out[1]), turn, size / 2, "")
        return None if down is None else (at, down)

    def places(self, chain, lines, size):
        """[rn.Place] where a run may have a downpipe."""
        found = []
        for k, _forward, start in chain.order:
            line = lines[k]
            length = line.length
            level = self.site.level_of(line.a[2] - GUTTER_DROP - line.depth)
            if level is None or length < 2 * rn.IN_END:
                continue
            ends = [rn.IN_END, rn.IN_END]
            for j, _f, _s in chain.order:                   # (at an inner corner the two gutters share the piece by it)
                for n, p in enumerate((line.a, line.b)):
                    if j != k and any(math.dist(p[:2], q[:2]) <= rain_calc.MEET for q in (lines[j].a, lines[j].b)):
                        way = np.subtract(lines[j].b, lines[j].a)[:2] * (1 if math.dist(p[:2], lines[j].a[:2]) <= rain_calc.MEET else -1)
                        if float(way @ np.asarray(line.out)) > 0.1 * lines[j].length:
                            ends[n] = max(ends[n], line.width + size)
            back = (-line.out[0], -line.out[1])
            n = max(int(math.ceil((length - ends[0] - ends[1]) / rn.GRID)), 1)
            spots = [ends[0] + (length - ends[0] - ends[1]) * i / n for i in range(n + 1)] if length > ends[0] + ends[1] else [length / 2]
            spots += [min(max(s, ends[0]), length - ends[1]) for s in self.site.corner_spots(level, line.a, line.b, back)
                      if -0.6 <= s <= length + 0.6 and length > ends[0] + ends[1]]
            seen = []
            for s in sorted(spots):
                if seen and s - seen[-1] < 0.02:
                    continue
                seen.append(s)
                got = self.spot(line, s, size)
                if got is not None and not self.dropped(OUTLET, got[0]):
                    found.append(rn.Place(chain.along(lines, k, s), got[1].cost, (k, s)))
        return found

    # ---------------------------------------- a run

    def chain(self, chain):
        """Its gutters' section, its outlets and their pipes."""
        out, lines = self.out, self.out.lines
        mine = [k for k, _f, _s in chain.order]
        fixed = rain_calc.outlets_of(chain, lines)
        area = sum(lines[k].area for k in mine)
        if area < rn.LEAST_WATER and not fixed:
            return
        stays = [lines[k] for k in mine if lines[k].guid]
        half = lines[mine[0]].half if not stays else stays[0].half
        sizes = [(v.width, v.depth) for v in stays[:1]] or [(w, w / 2 if half else h) for w, h in rn.SECTIONS]
        found = self.best(chain, sizes, half, fixed)
        if found is None:
            self.note("no_place", m=chain.run.length, names=[v.guid for v in stays])
            self.pipes_of_fixed(chain, fixed)
            return
        size, (key, across), outlets, told = found
        for k in mine:
            if not lines[k].guid:
                lines[k].width, lines[k].depth, lines[k].half = *size, half
        for code in told:
            self.note(code, m=outlets.reach, names=[v.guid for v in stays])
        shares = dict(zip([p.s for p in outlets.places], outlets.areas))
        for p in outlets.places:
            if p.cost < 0:
                continue
            k, on = p.data
            got = self.spot(lines[k], on, across)
            if got is None:
                got = self.spot(lines[k], on, rn.PIPES[0][1])
            at, down = got
            out.pipes.append(Pipe("o{}".format(len(out.items)), down.points, key, shares[p.s], down))
            self.item(OUTLET, at, _angle(lines[k].out), {"d": key}, k)
        self.pipes_of_fixed(chain, fixed, shares, key)

    def best(self, chain, sizes, half, fixed):
        """((its section), (a pipe of rn.PIPES), rn.Outlets, [what it cannot do]) for a run: the fewest downpipes, then the smallest section, then
        the thinnest pipe; None: there is no place for one."""
        lines, rain = self.out.lines, self.out.rain
        known, mine = {}, [k for k, _f, _s in chain.order]

        def places(w, h):
            if (w, h) not in known:
                now = [replace(v, width=w, depth=h, half=half) if not v.guid else v for v in lines]
                known[w, h] = self.places(chain, now, rn.PIPES[0][1]) if any(k in mine for k in range(len(now))) else []
            return known[w, h]
        ends = [s for s, _d, _g in fixed]
        if not places(*sizes[0]) and not ends:
            return None
        for reach, told in ((rn.REACH, []), (2 * rn.REACH, ["far"]), (1e6, ["far"])):
            least = rn.outlets(chain.run, places(*sizes[0]), None, None, None, reach, ends)
            if least is None:
                continue
            best = None
            for w, h in sizes if rain is not None else sizes[:1]:
                side, head = rn.gutter_carries(w, h, half), rn.head_of(w, h, half)
                side = min([side, *(lines[k].carries for k in mine if lines[k].guid)])
                for n, (key, d) in enumerate(rn.PIPES):
                    if d > w - 0.03:
                        break
                    got = rn.outlets(chain.run, places(w, h), rain, side, rn.pipe_carries(d, head), reach, ends)
                    if got is not None and (best is None or len(got.places) < len(best[2].places)):
                        best = ((w, h), rn.PIPES[n], got, told)
                    if best is not None and len(best[2].places) <= len(least.places):
                        return best
            if best is not None:
                return best
            if reach > 1e5:
                return sizes[-1], next(p for p in reversed(rn.PIPES) if p[1] <= sizes[-1][0] - 0.03), least, told + ["too_much"]
        return None

    def pipes_of_fixed(self, chain, fixed, shares=None, key=None):
        """The pipes of the outlets that are there and have none that stays."""
        for s, d, guid in fixed:
            if not guid or guid in self.fed:
                continue
            k, on = chain.spot(self.out.lines, s)
            line = self.out.lines[k]
            port = next((p for p in self.ifc.ports(guid) if self.ifc.port_system(p) == "rain"), None)
            if port is None or self.ifc.connected(port) is not None and not self.ours(port):
                continue
            size = next((v for v in rn.PIPES if abs(v[1] - d) < 0.004), None)
            got = self.spot(line, on, d)
            if size is None or got is None:
                self.note("no_way", names=[guid])
                continue
            down = got[1]
            down.points[0] = tuple(map(float, self.ifc._placement_si(port)[:3, 3]))
            down.points[1] = (*down.points[0][:2], down.points[1][2])
            self.out.pipes.append(Pipe(guid, down.points, size[0], (shares or {}).get(s, 0.0), down))

    def ours(self, port):
        """Whether what an outlet is joined to is to be made again."""
        owner = self.ifc.owner_of(self.ifc.connected(port))
        return owner is not None and owner.GlobalId in self.out.free

    # ---------------------------------------- what is made

    def item(self, kind, at, angle, data, host):
        k = self.site.level_of(at[2] + 0.05)
        self.out.items.append(mm.Item(kind, self.site.levels[k if k is not None else 0][0], tuple(float(round(v, 6)) for v in at), angle, data))
        self.out.of.append((kind, host))

    def make_gutters(self):
        """The new gutters, each cut at the corners where it meets another; and those that stay, where they meet a new one."""
        out, lines = self.out, self.out.lines
        for k, line in enumerate(lines):
            way = np.subtract(line.b, line.a)[:2] / line.length
            ends = [None, None]
            for j, other in enumerate(lines):
                if j == k:
                    continue
                along = np.subtract(other.b, other.a)[:2] / other.length
                if abs(float(way[0] * along[1] - way[1] * along[0])) < 0.1:
                    continue
                for n, p in enumerate((line.a, line.b)):
                    if any(math.dist(p[:2], q[:2]) < GUTTER_JOIN and abs(p[2] - q[2]) < 0.05 for q in (other.a, other.b)):
                        ends[n] = other.out
            out.cuts[k] = tuple(ends)
        for k, line in enumerate(lines):
            if line.guid:
                continue
            x, _y, start, length, _flipped = self.ifc._gutter_frame(np.asarray(line.a), np.asarray(line.b), (*line.out, 0.0))
            data = {"w": line.width, "h": line.depth, "shape": GUTTER_SHAPES[1] if line.half else GUTTER_SHAPES[0], "l": round(length, 3),
                    "c": [None if c is None else [round(float(v), 3) + 0.0 for v in c] for c in out.cuts[k]]}
            self.item(GUTTER, (start[0], start[1], start[2] - GUTTER_DROP), _angle(x), data, k)

    # ---------------------------------------- a flat roof

    def flat(self, guid, plane, low):
        """Its drains, each with its way out to the front and down."""
        out, ring, z = self.out, plane.ring, plane.height(plane.ring.representative_point().coords[0])
        walls = places_.parapets(self.doc, ring, z)
        there, joins = [], []
        for o, e, kind in mm.elements(self.doc, SYSTEM):
            if kind != DRAIN or o.id in self.skip:
                continue
            p = self.ifc.rain_params(o.id)
            if ring.buffer(0.05).contains(places_.Point(*p["at"][:2])) and abs(float(p["at"][2]) - z) < 0.30:
                there.append(tuple(map(float, p["at"][:2])))
                joins.append(o.id)
        spots, size = self.edges(ring, z, low, walls, rn.PIPES[0][1]), None
        least = rn.TWO if walls is not None and ring.area >= rn.TWO_FROM else 1
        usual, best = [(s["at"], s["down"].cost * BY_CORNERS) for s in spots], None
        for reach in (rn.FLAT_REACH, 1e6):
            fewest = rn.drains(ring, usual, None, None, least, reach, there)
            if fewest is None:
                continue
            for key, d in rn.PIPES:
                got = rn.drains(ring, usual, out.rain, rn.pipe_carries(d, rn.OVER_DRAIN), least, reach, there)
                if got is not None and (best is None or len(got[0]) < len(best[1][0])):
                    best = ((key, d), got)
                if best is not None and len(best[1][0]) <= len(fewest[0]) or out.rain is None and best is not None:
                    break
            if best is None:
                continue
            if reach > 1e5:
                self.note("flat_far", m=best[1][2], names=[guid])
            break
        if best is None:
            if spots or there:
                self.note("flat_too_much", names=[guid], m2=ring.area)
            else:
                self.note("flat_no_place", names=[guid], m2=ring.area)
            return
        size, (chosen, areas, _far) = best
        for n, k in enumerate(chosen):
            spot = spots[k]
            if size[1] != rn.PIPES[0][1]:
                spot = self.edge(ring, z, low, walls, size[1], spot["edge"], spot["out"]) or spot
            out.pipes.append(Pipe("o{}".format(len(out.items)), spot["points"], size[0], areas[len(there) + n], spot["down"]))
            self.item(DRAIN, (*spot["at"], z), _angle(spot["out"]), {"d": size[0], "r": guid}, guid)
        for at, g, area in zip(there, joins, areas):
            self.join_drain(ring, z, low, walls, at, g, area, size)
        if walls is not None:
            self.note("overflow", names=[guid])

    def edges(self, ring, z, low, walls, d):
        """The places along a flat roof's edge where a drain may be."""
        out = []
        for p, q, way in rn._edges(ring):
            long = math.dist(p, q)
            if long < 2 * FROM_EDGE:
                continue
            n = max(int(long / BY_THE_EDGE), 1)
            for s in sorted({min(OFF_CORNER, long / 2), max(long - OFF_CORNER, long / 2), *(long * (i + 0.5) / n for i in range(n))}):
                edge = (p[0] + (q[0] - p[0]) * s / long, p[1] + (q[1] - p[1]) * s / long)
                got = self.edge(ring, z, low, walls, d, edge, way)
                if got is not None and not self.dropped(DRAIN, got["at"]):
                    if min(s, long - s) <= OFF_CORNER + 0.01:
                        got["down"].cost = max(got["down"].cost - places_.ELSEWHERE, 0.0) if not got["down"].corner else got["down"].cost
                    out.append(got)
        return out

    def edge(self, ring, z, low, walls, d, edge, way, at=None):
        """A drain by a place of the edge — or at `at` — and its pipe: {at, out, edge, points, down}, or None."""
        Point = places_.Point
        if at is None:
            at = next((p for t_ in np.arange(FROM_EDGE, MOST_IN + 1e-6, 0.05) for p in [(edge[0] - way[0] * t_, edge[1] - way[1] * t_)]
                       if ring.contains(Point(*p)) and ring.exterior.distance(Point(*p)) >= FROM_EDGE - 0.01
                       and (walls is None or walls.distance(Point(*p)) >= OFF_PARAPET)), None)
        if at is None:
            return None
        k = self.site.level_of(z)
        if k is None:
            return None
        shapes = [g for g in (ring, walls, self.site.faces[k]) if g is not None and not g.is_empty]
        far = 3.0
        start = (edge[0] + way[0] * far, edge[1] + way[1] * far)
        ray = places_.LineString([start, at])
        hits = [Point(*start).distance(ray.intersection(g)) for g in shapes if ray.intersects(g)]
        gap = min(hits, default=far) - rn.OFF_WALL - d / 2
        if gap < 0.05:                                      # (another building stands there)
            return None
        x = (start[0] - way[0] * gap, start[1] - way[1] * gap)
        port = drain_port((*at, z), way, d)
        long = math.dist(x, port[:2])
        turn = (*x, port[2] - rn.STUB_FALL * long)
        down = self.site.down(turn, (-way[0], -way[1]), min(low - rn.UNDER_EAVE - d / 2, turn[2] - 0.30), d / 2, "")
        return None if down is None else {"at": tuple(map(float, at)), "out": tuple(map(float, way)), "edge": edge, "points": [port, *down.points], "down": down}

    def join_drain(self, ring, z, low, walls, at, guid, area, size):
        """A drain of the architect's joined to a downpipe, when it is near enough to the edge."""
        ports = [p for p in self.ifc.ports(guid) if self.ifc.port_system(p) == "rain"]
        if guid in self.fed or ports and self.ifc.connected(ports[0]) is not None and not self.ours(ports[0]):
            return
        d = self.ifc.rain_params(guid)["d"]
        size = next((v for v in rn.PIPES if d and abs(v[1] - d) < 0.004), size)
        if ports:                                           # (it has its way out)
            m = self.ifc._placement_si(ports[0])
            ways = [tuple(map(float, m[:2, 2] / max(float(np.linalg.norm(m[:2, 2])), 1e-9)))]
        else:
            edge = places_.nearest(ring.exterior, at)
            away = max(math.dist(edge, at), 1e-9)
            ways = [tuple((edge[i] - at[i]) / away for i in range(2))] if away > 0.02 else []
            ways += [(math.cos(math.radians(a)), math.sin(math.radians(a))) for a in np.arange(0.0, 360.0, 22.5)]
        best = None
        for way in ways:
            out = ring.exterior.intersection(places_.LineString([at, (at[0] + way[0] * JOIN_FROM, at[1] + way[1] * JOIN_FROM)]))
            if out.is_empty:
                continue
            edge = places_.nearest(out, at)
            one = self.edge(ring, z, low, walls, size[1], edge, way, at)
            cost = math.dist(edge, at) + (one["down"].cost if one is not None else 0.0)
            if one is not None and (best is None or cost < best[0] - 0.05):
                best = (cost, one)
        got = best[1] if best is not None else None
        if got is None:
            self.note("drain_inside", names=[guid])
            return
        if ports:
            got["points"][0] = tuple(map(float, self.ifc._placement_si(ports[0])[:3, 3]))
        self.out.pipes.append(Pipe(guid, got["points"], size[0], area, got["down"], got["out"]))


def _sign(out):
    """The downpipes in one word: the same pipes, of the same diameters, the same word."""
    body = [[p.role if not p.role.startswith("o") else "", p.size, [[round(float(v), 3) for v in q] for q in p.points]] for p in out.pipes]
    body.append({str(k): [None if c is None else [round(float(v), 3) for v in c] for c in cuts] for k, cuts in out.cuts.items() if out.lines[k].guid})
    if out.out is not None:
        body.append(mo.sign(out.out))
    if out.reuse is not None:
        body.append(mu.sign(out.reuse))
    return hashlib.sha1(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def _laid(ifc):
    building = mep._building(ifc)
    return (mm.loads(ifc._params(building).get(LAID)) if building is not None else None) or {}


def _count(ifc, pipes):
    return {"pipes": len(pipes), "ends": sum(ifc.connected(p) is not None for g in pipes for p in _ports(ifc.by_guid(g)))}


# ---------------------------------------------------------------- making

@dataclass
class Made:
    points: list = field(default_factory=list)
    fresh: list = field(default_factory=list)
    removed: list = field(default_factory=list)
    pipes: list = field(default_factory=list)
    sizes: dict = field(default_factory=dict)       # {catalogue's key: m of the downpipes of it}
    buried: dict = field(default_factory=dict)      # …of the collectors
    kept: dict = field(default_factory=dict)        # (0.743) …of the pipes to the taps


@dataclass
class _Found:
    """What mep_water._Maker goes by."""
    read: mw.Read
    layout: pl.Plan
    read_own: set


def _number(ifc, kind):
    return max((int(m.group(1)) for cls in CLASSES for e in ifc.file.by_type(cls) if kind_of(ifc, e) == kind
                for m in [re.search(r"(\d+)$", e.Name or "")] if m), default=0)


def apply(doc, found, label):
    """A plan made in the project in one undo step; none when it is there already."""
    out, language = Made(), "pt" if lang() == "pt" else "en"
    if found.idle or found.nothing:
        out.points = [found.same[k] for k in sorted(found.same)]
        return out
    numbers, changed = {}, []

    def build(ifc, item, k):
        numbers.setdefault(item.kind, _number(ifc, item.kind))
        numbers[item.kind] += 1
        name, (_kind, host) = "{} {}".format(mo.name_of(item.kind), numbers[item.kind]), found.of[k]
        if item.kind in PUT:
            return mo.add_piece(ifc, item, name, item.storey, language)
        if item.kind == GUTTER:
            line = found.lines[host]
            wide = lambda c: None if c is None else (*c, 0.0)                                   # noqa: E731
            return ifc.add_gutter(line.a, line.b, (*line.out, 0.0), name, item.storey, language, *(wide(c) for c in found.cuts[host]),
                                  shape=item.data["shape"], size=(line.width, line.depth))
        d = dict(rn.PIPES)[item.data["d"]]
        if item.kind == DRAIN:
            return ifc.add_side_drain(item.at, item.angle, d, host, name, item.storey, language)
        return ifc.add_gutter_outlet(item.at, item.angle, d, "", name, item.storey, language)

    def after(ifc, guids):
        changed.clear()
        before = {e.GlobalId for c in mw.CLASSES for e in ifc.file.by_type(c)}
        gutter = {host: g for (kind, host), g in zip(found.of, guids) if kind == GUTTER}
        for (kind, host), g in zip(found.of, guids):
            if kind == OUTLET:
                ifc._set_params(ifc.by_guid(g), {"Calha": found.lines[host].guid or gutter[host]})
        for k, line in enumerate(found.lines):              # (an outlet that stays, its gutter made again)
            for _on, g, _d in line.outlets if not line.guid else ():
                ifc._set_params(ifc.by_guid(g), {"Calha": gutter[k]})
        now = {g: (ca, cb) for g, _a, _b, _o, ca, cb in ifc.gutter_lines()}
        for k, line in enumerate(found.lines):              # (a gutter that stays, where a new one meets it or one that went did)
            if not line.guid:
                continue
            same = all((w is None) == (c is None) and (w is None or float(np.dot(w, c[:2])) > 0.999) for w, c in zip(found.cuts[k], now[line.guid]))
            if not same:
                ifc.set_gutter_cuts(line.guid, *(None if c is None else np.array((*c, 0.0)) for c in found.cuts[k]))
                changed.append(line.guid)
        levels = [pl.Level(key, z, tall) for key, z, tall in found.site.levels]
        maker = mw._Maker(ifc, _Found(mw.Read(levels=levels), pl.Plan(), set()), language, changed)
        last = lambda name: max((int(m.group(1)) for e in ifc.file.by_type(mw.CLASSES[0]) for m in [re.match(re.escape(name) + r" (\d+)", e.Name or "")] if m), default=0)     # noqa: E731
        names, start, ends = {}, last(t("mep.rw.name.pipe")), {}
        laid = {e.GlobalId for e in ifc.file.by_type(mw.CLASSES[0])}
        for n, pipe in enumerate(found.pipes):
            guid = guids[int(pipe.role[1:])] if pipe.role.startswith("o") and pipe.role[1:].isdigit() else pipe.role
            if pipe.way is not None and not any(ifc.port_system(p) == "rain" for p in ifc.ports(guid)):
                ifc.give_drain_port(guid, pipe.way, dict(rn.PIPES)[pipe.size], language)
            storey = lambda z: next((v.key for v in reversed(levels) if v.z <= z + 1e-6), levels[0].key)        # noqa: E731
            points = [p for i, p in enumerate(pipe.points) if not i or math.dist(p, pipe.points[i - 1]) > 0.005]
            pieces = [maker.pipe(pipe.size, a, b, storey((a[2] + b[2]) / 2), "rain") for a, b in zip(points, points[1:])]
            maker.stacks[n] = {g for g, a, b in zip(pieces, points, points[1:]) if math.dist(a[:2], b[:2]) < 1e-6 and a[2] - b[2] > 1.0}
            port = next((p for p in ifc.ports(guid) if ifc.port_system(p) == "rain"), None)
            if port is None or ifc.connected(port) is not None:
                raise EditRefused("not_editable")
            ifc.connect_to_port(pieces[0], port, False)
            for first, second in zip(pieces, pieces[1:]):
                maker.join_ends(first, second, "rain")
            ends[n] = points[-2:]
            maker.groups[("down", n)] = set(pieces)
            for e in ifc.file.by_type(mw.CLASSES[0]):
                if e.GlobalId not in laid:
                    laid.add(e.GlobalId)
                    names[e.GlobalId] = n
        maker.by_storey()
        for e in ifc.file.by_type(mw.CLASSES[0]):           # (a stack cut at a floor: the piece below is of the same pipe)
            if e.GlobalId not in laid:
                names[e.GlobalId] = next(n for n, group in maker.stacks.items() if e.GlobalId in group)
        for g, n in names.items():
            ifc.by_guid(g).Name = "{} {}".format(t("mep.rw.name.pipe"), start + n + 1)
        under = {}
        if found.out is not None:                           # (0.742: what is in the ground, gone on from the foot of each)
            start = last(t("mep.rw.name.collector"))
            feet = {n: maker.end_pipe(maker.stacks[n] | maker.groups[("down", n)], *ends[n]) for n in ends if n not in found.out.out.lost}
            under = mo.make(ifc, maker, found.out, feet)
            for g, n in under.items():
                ifc.by_guid(g).Name = "{} {}".format(t("mep.rw.name.collector"), start + n + 1)
        net = {}
        if found.reuse is not None:                         # (0.743: the tank, what fills it, and the pipes to the taps)
            first = last(t("mep.rw.name.collector"))
            fill, net = mu.make(ifc, maker, found.reuse, mu.guids_of(found, guids), found.reuse.storey)
            more = {g: start + k[1] + 1 for k, group in maker.groups.items() if k[0] == "rain" for g in group if g not in under}       # (the way out, in two)
            for g, n in {**more, **{g: first + 1 for g in fill}}.items():
                ifc.by_guid(g).Name = "{} {}".format(t("mep.rw.name.collector"), n)
            fill = {**more, **{g: 0 for g in fill}}
            start = last(t("mep.rw.name.reuse"))
            for g, n in net.items():
                ifc.by_guid(g).Name = "{} {}".format(t("mep.rw.name.reuse"), start + n + 1)
            under = {**under, **fill}
        names = {**names, **under, **net}
        out.pipes, out.sizes, out.buried, out.kept = sorted(names), {}, {}, {}
        heights = {g: float(z) for g, _n, z in ifc.storeys()}
        for g, n in names.items():
            a, b, _z = ifc.segment_params(g)
            d = round(max(ifc._size(ifc.by_guid(g))), 4)
            key = mu.SIZES[d] if g in net else mo.SIZES[d] if g in under else found.pipes[n].size
            into = out.kept if g in net else out.buried if g in under else out.sizes
            into[key] = into.get(key, 0.0) + float(np.linalg.norm(b - a))
            ifc._set_params(ifc.by_guid(g), {mw.STAMP: json.dumps({"state": mw.STATE, "ax": mw._axis(ifc, g), "s": key,
                                                                    "z": round(heights.get(ifc.storey_of(g), 0.0), 4)}, sort_keys=True)})
        fittings = [e for e in ifc.file.by_type(mw.CLASSES[1]) if e.GlobalId not in before]
        for e in fittings:
            ifc._set_params(e, {mw.STAMP: json.dumps({"state": mw.STATE})})
        out.fresh = out.pipes + [e.GlobalId for e in fittings]
        building = mep._building(ifc)
        if building is not None:
            ifc._set_params(building, {LAID: json.dumps(dict(_count(ifc, out.pipes), sign=found.sign), sort_keys=True)})
    out.points, fresh, out.removed = mm.make(doc, SYSTEM, found.there, found.items, found.options, label, build, after, found.free, (), changed)
    out.fresh = fresh + out.fresh
    return out


# ---------------------------------------------------------------- as it is

@dataclass
class State:
    """A downpipe as it is now."""
    guid: str                       # its outlet's, its drain's — or its gutter's, when the pipe is the gutter's own
    pipe: str                       # its first piece, "": it has none
    area: float
    d: float
    flow: float = None              # l/s; None: nobody said the rain
    carries: float = 0.0
    roof: str = ""                  # of a flat roof: which


@dataclass
class Report:
    rain: float = 0.0
    whose: str = "assumed"
    gutters: list = field(default_factory=list)         # rain_calc.gutters
    downs: list = field(default_factory=list)           # [State]
    flats: list = field(default_factory=list)           # [(roof, m², [its drains])]
    pipes: dict = field(default_factory=dict)           # {pipe: l/s} — the flow with the rain said, else 0
    lengths: dict = field(default_factory=dict)         # {«Ø75»: m} of the downpipes
    out: mo.Now = field(default_factory=mo.Now)         # (0.742) what is in the ground, and where it goes
    reuse: mu.Now = field(default_factory=mu.Now)       # (0.743) what is kept of it to be used again
    faults: list = field(default_factory=list)          # [(code, GlobalId, {…})]
    state: str = "none"                                 # "none" | "to_size" | "problems" | "pending"

    @property
    def any(self):
        return bool(self.gutters or self.downs or self.lengths or self.reuse.any)


FAULTS = ("sewer", *mu.FAULTS[:2], "no_pipe", "loose", "over_pipe", "small_gutter", "narrows", *mo.FAULTS, *mu.FAULTS[2:], "flat_none", "bare", "far", "high_end")
TELL_BARE = 1.0                     # m² of roof: less than this off an eave with no gutter is not told


def _by_name(doc, guid):
    """What puts elements in the order of their names' numbers."""
    name = getattr(doc.get(guid), "name", "") or ""
    return [(0, int(v), "") if v.isdigit() else (1, 0, v) for v in re.split(r"(\d+)", name) if v], guid


def _ways(nodes, net):
    """{(member, port): the way — [segment] — from it to where the network empties}, following the pipes back from its lowest free end."""
    end = min(net.free, key=lambda f: nodes[f[0]].ports[f[1]].at[2], default=None)
    if end is None:
        return {}, None
    out, todo, seen = {}, [(end[0], end[1], [])], set()
    while todo:
        g, k, path = todo.pop()
        if g in seen:
            continue
        seen.add(g)
        path = path + [g] if nodes[g].kind == "segment" else path
        for j, port in enumerate(nodes[g].ports):
            if j == k or not port.to or port.to[0] not in nodes:
                continue
            if nodes[port.to[0]].kind == "equipment":
                if nodes[port.to[0]].ports[port.to[1]].flow != "fill":          # (0.743: a tank gives it no water)
                    out[port.to[0]] = path
            else:
                todo.append((port.to[0], port.to[1], path))
    return out, end


def starts(doc, nodes):
    """[({…}, (the pipe it goes out by, that end of it))] of the rain's networks that some outlet or drain is joined to, as
    mep_center.starts wants them."""
    out = []
    for net, _state in networks(doc):
        ways, end = _ways(nodes, net)
        if ways and nodes[end[0]].kind == "segment":
            out.append(({"system": "rain", "outlet": end, "why": "", "pipes": {}, "fixtures": {}, "elbows": {}}, end))
    return out + mu.starts(doc, nodes)                      # (0.743)


def report(doc):
    """The rainwater as it is now, whoever drew it, kept until the project changes. Changes nothing."""
    kept = _KEPT.get(doc, "report")
    if kept is not Kept.MISS:
        return kept
    ifc, out = doc.ifc, Report()
    out.rain, out.whose = rain_calc.intensity_of(doc)
    known = out.whose != "assumed"
    flow = lambda area: rainwater.flow(area, mm_h=out.rain) if known else None                   # noqa: E731
    out.gutters = rain_calc.gutters(doc)
    drains = {o.id: ifc.rain_params(o.id) for o, _e, kind in mm.elements(doc, SYSTEM) if kind == DRAIN}
    nets = networks(doc)
    if not out.gutters and not drains and not nets and not mu.pieces(doc) and not mu.networks(doc):
        return _KEPT.put(doc, out, "report")
    nodes, roofs = mep.graph(doc).nodes, rain_calc.roofs(doc)
    first = lambda g: next((p.to[0] for p in nodes[g].ports if p.system == "rain" and p.to), "") if g in nodes else ""       # noqa: E731
    lines = rain_calc.lines_of(doc)
    bare = rain_calc.share(roofs, lines)
    for chain in rain_calc.chains(lines):
        found = rain_calc.outlets_of(chain, lines)
        got = rain_calc.shares(chain, found)
        head = min(lines[k].head for k, _f, _s in chain.order)
        if got is None and sum(lines[k].area for k, _f, _s in chain.order) > rn.LEAST_WATER:
            out.faults += [("no_pipe", lines[k].guid, {}) for k, _f, _s in chain.order]
        for (s, d, guid), area in zip(found, got.areas if got is not None else ()):
            host = guid or lines[chain.spot(lines, s)[0]].guid
            out.downs.append(State(host, first(guid) if guid else host, area, d, flow(area), rn.pipe_carries(d, head)))
        if got is not None and got.reach > rn.REACH + 0.05:
            out.faults.append(("far", lines[chain.order[0][0]].guid, {"m": got.reach}))
    if known:
        out.faults += [("small_gutter", g["guid"], {"flow": g["side"], "most": g["capacity"]}) for g in out.gutters if g["side"] > g["capacity"] + 1e-6]
    fell = {}
    for eave, s0, s1, area in bare:
        if area >= TELL_BARE:
            m, m2 = fell.get(eave.roofs[0], (0.0, 0.0))
            fell[eave.roofs[0]] = (m + s1 - s0, m2 + area)
    out.faults += [("bare", g, {"m": m, "m2": m2}) for g, (m, m2) in sorted(fell.items())]
    for guid, plane, _low in _flats(doc, roofs):
        z = plane.height(plane.ring.representative_point().coords[0])
        mine = [g for g, p in sorted(drains.items(), key=lambda v: _by_name(doc, v[0])) if plane.ring.buffer(0.05).contains(places_.Point(*p["at"][:2])) and abs(float(p["at"][2]) - z) < 0.30]
        out.flats.append((guid, plane.ring.area, mine))
        if not mine and doc.get(guid).ifc_class == "IfcRoof":
            out.faults.append(("flat_none", guid, {}))
        areas, _far = rn.flat_shares(plane.ring, [drains[g]["at"] for g in mine])
        for g, area in zip(mine, areas):
            d = drains[g]["d"] or 0.0
            out.downs.append(State(g, first(g), area, d, flow(area), rn.pipe_carries(d, rn.OVER_DRAIN) if d else 0.0, guid))
    for s in out.downs:
        if not s.pipe:
            out.faults.append(("loose", s.guid, {}))
        if s.flow is not None and s.d and s.flow > s.carries + 1e-6:
            out.faults.append(("over_pipe", s.guid, {"flow": s.flow, "most": s.carries}))
    _pipes(doc, out, nodes, nets)
    out.reuse = mu.check(doc, nodes, {s.guid: s.area for s in out.downs})       # (0.743)
    out.faults += out.reuse.faults
    out.downs.sort(key=lambda s: _by_name(doc, s.guid))
    if out.any:
        bad = {"sewer", "no_pipe", "loose", "over_pipe", "small_gutter", "narrows", *mo.FAULTS, *mu.BAD}
        out.state = "problems" if any(f[0] in bad for f in out.faults) and (known or any(f[0] in ("sewer", *mu.BAD) for f in out.faults)) else \
            "to_size" if not known else "pending"
    out.faults.sort(key=lambda f: (FAULTS.index(f[0]), str(f[1])))
    return _KEPT.put(doc, out, "report")


def _pipes(doc, out, nodes, nets):
    """What goes in each pipe, and how the pipes end."""
    ifc, flows = doc.ifc, {s.guid: s.flow or 0.0 for s in out.downs}
    site = places_.site(doc) if nets else None
    whole = [_ways(nodes, net) for net, _state in nets]
    under = {g for net, _state in nets for g in mo.buried(nodes, net.members, site.ground)} if site is not None and site.levels else set()
    for (net, _state), (ways, end) in zip(nets, whole):
        if len(net.systems) > 1 and any(s in ("sewage", "waste") for s in net.systems):
            out.faults.append(("sewer", next(g for g in net.members if nodes[g].kind == "segment"), {}))
        for g in net.members:
            if nodes[g].kind == "segment" and len(nodes[g].ports) == 2:
                out.pipes.setdefault(g, 0.0)
                if g in under:
                    continue
                name = "Ø{:.0f}".format(1000.0 * max(ifc._size(ifc.by_guid(g))))
                out.lengths[name] = out.lengths.get(name, 0.0) + math.dist(nodes[g].ports[0].at, nodes[g].ports[1].at)
        for guid, path in ways.items():
            size = None
            for g in reversed(path):                        # (from the outlet down)
                out.pipes[g] = out.pipes.get(g, 0.0) + flows.get(guid, 0.0)
                now = max(ifc._size(ifc.by_guid(g)))
                if size is not None and now < size - 1e-4:
                    out.faults.append(("narrows", g, {}))
                size = now
        for g in gr.fills(nodes, end) if end is not None else ():               # (0.743: until it is full, all of it goes to the tank)
            out.pipes[g] = out.pipes.get(end[0], 0.0)
        if end is not None and site is not None and site.levels and ways:
            at = nodes[end[0]].ports[end[1]].at
            over = at[2] - site.ground(at)
            if over > FAR_FROM_GROUND:
                out.faults.append(("high_end", end[0], {"m": over}))
    if site is not None and site.levels:                    # (0.742)
        out.out = mo.check(doc, nets, nodes, site, whole, out.pipes)
        out.faults += out.out.faults


# ---------------------------------------------------------------- a gutter changed by hand

def outlets_of(doc, gutters):
    """[its GlobalId] of the outlets the program put in these gutters."""
    return [o.id for o, e, kind in mm.elements(doc, SYSTEM) if kind == OUTLET and mm.stamp_of(doc.ifc, o.id, SYSTEM) is not None
            and doc.ifc.rain_params(o.id)["host"] in gutters]


def in_a_run_of_ours(doc, guid):
    """Whether a gutter is in a run the program put something in: a gutter, an outlet."""
    lines = rain_calc.lines_of(doc)
    k = next((k for k, v in enumerate(lines) if v.guid == guid), None)
    if k is None:
        return False
    run = next((c for c in rain_calc.chains(lines) if k in [n for n, _f, _s in c.order]), None)
    mine = [lines[n].guid for n, _f, _s in run.order] if run is not None else [guid]
    return any(mm.stamp_of(doc.ifc, g, SYSTEM) is not None for g in mine) or bool(outlets_of(doc, mine))


def goes_with(doc, gutters):
    """What the program hung from these gutters: their outlets and the pipes those go into, but for what the architect locked or changed. (0.742:
    of a network that serves others too, only what is of these alone; model/bim.py has it made again.)"""
    out = set(outlets_of(doc, gutters)) - {o.id for o, e, _k in mm.elements(doc, SYSTEM) if not mm.is_free(doc, o, e)}
    nodes, pipes = mep.graph(doc).nodes, []
    for net, state in networks(doc):
        feeds = set(_feeds(nodes, net))
        mine = feeds & out
        if state != "free" or not mine:
            continue
        if mine == feeds:
            pipes += net.members + mo.held(doc, net.members) + mu.goes_with(doc, net.members)
        else:
            ways, _end = _ways(nodes, net)
            others = {g for start, path in ways.items() if start not in mine for g in path}
            pipes += [g for start in sorted(mine) for g in ways.get(start, ()) if g not in others]
    return sorted(out) + list(dict.fromkeys(pipes))


def shared(doc, gutters):
    """(0.742) Whether what the program hung from these gutters goes on with others' water: taken away, the rest is laid again."""
    mine, nodes = set(outlets_of(doc, gutters)), mep.graph(doc).nodes
    return any(state == "free" and 0 < len({*_feeds(nodes, net)} & mine) < len({*_feeds(nodes, net)}) for net, state in networks(doc))


# ---------------------------------------------------------------- with the others

def _more(doc, everything):
    """The pipes that go with the pieces when the rainwater is taken away."""
    out = []
    for net, state in networks(doc) + mu.networks(doc):
        if state == "free" or everything and state != "theirs":
            out += [g for g in net.members if state == "free" or mw.stamp_of(doc.ifc, doc.ifc.by_guid(g)) is not None]
    return out


def _held(doc):
    """(0.742) The chambers of the networks that stay, and (0.743) the tank and the taps they are joined to."""
    stay = [g for net, state in networks(doc) if state != "free" for g in net.members]
    return mo.held(doc, stay) + mu.held(doc, stay + [g for net, state in mu.networks(doc) if state != "free" for g in net.members])


def _tidy(ifc):
    building = mep._building(ifc)
    if building is not None and ifc._params(building).get(LAID):
        ifc._set_params(building, {LAID: ""})


SYSTEM = mm.register(mm.System("rain", STAMP, CLASSES, kind_of, place, lambda doc, options: plan(doc, **options),
                               lambda doc, found, label: apply(doc, found, label), _more, _tidy, _held, as_made))
