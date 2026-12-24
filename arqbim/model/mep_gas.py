"""(0.736) AutoMEP's gas on a project (docs/ARQSYNTH_AUTOMEP.md §7-M): the appliances that burn it as they stand, what gives it against an
outer wall, a meter by the door of each dwelling when there are several, the pipes laid by the water's own tree (core/mep/plumbing.py),
each appliance's pipe and tap, and the diameters by what they burn — made in one go with the program's own services.

One undo step makes it all: the pieces that stand by themselves are mep_made's (the architect's changes stay), the pipes carry the same
mark as the water's (a network he locked, changed or drew on stays whole and is gone on from). An appliance whose pipe finds no room is
left without it and told.

How the gas gets there, which it is, its pressure and what each appliance burns are given (doc.mep.configure, the options): without the
first nothing is made, without the others the pipes are laid and not sized. The project, the test and the approval of a gas installation
are for who is entitled to them."""

import hashlib
import json
import math
import re
from dataclasses import dataclass, field, replace

import numpy as np
import ifcopenshell.util.element as ue
from shapely.geometry import MultiPoint, Point

from ..core import appliances as core_app
from ..core.mep import electrical as el
from ..core.mep import entries
from ..core.mep import gas as gs
from ..core.mep import graph as gr
from ..core.mep import plumbing as pl
from ..core.mep import routes as rt
from ..core.mep import zones as zn
from ..core.mep.telecom import walls_of
from ..i18n import lang, t
from ..ifc import catalog
from ..ifc.edit import EditRefused
from ..ifc.gas import port_at
from ..ifc.sanitary import fixture_frame
from . import autostructure as au
from . import mep
from . import mep_electric as me
from . import mep_made as mm
from . import mep_patch as mp
from . import mep_water as mw
from .kept import Kept
from .water_calc import _ports

STAMP = "AutoMEPGas"                # an element's (model/mep_made.py), and the building's: what was last made
LAID = "AutoMEPGasRede"             # the building's: the pipes last laid (their signature, how many, how many ends joined)
CLASSES = ("IfcTank", "IfcValve", "IfcFlowMeter")
DEFAULTS = {"hob": 0.0, "heater": 0.0}      # kW of a gas hob, of a gas water heater: nobody said
KW = {"hob": (1.0, 30.0), "heater": (5.0, 60.0)}
POWER_OF = {"gas_hob": "hob", "gas_water_heater": "heater"}
SOURCE = "source"
UNSEEN = ("IfcSpace", "IfcSite", "IfcOpeningElement", "IfcAnnotation", "IfcGrid", "IfcVirtualElement", "IfcGeographicElement", "IfcRoof")
NEAR_COCK = 0.08                    # m: a tap this near a pipe that goes down is on it
_KEPT = Kept()


@dataclass
class Appliance:
    guid: str
    name: str
    kind: str                       # core/appliances' key, "": another program's
    at: tuple                       # the middle of its back, in plan
    out: tuple                      # the way it faces
    port: tuple                     # (x, y, z) of its connection
    port_name: str
    width: float
    room: object = None             # el.Room
    storey: int = None              # its place among the levels
    to: str = None                  # what it is joined to
    litres: float = None            # l/min of a water heater


@dataclass
class Stay:
    """A network of gas that stays as it is."""
    members: list
    state: str                      # "locked" | "by_hand" | "theirs"
    feed: str = None                # the source or the meter it comes from
    serves: list = field(default_factory=list)


@dataclass
class Read:
    shell: mw.Read
    el: me.Read
    index: dict = field(default_factory=dict)       # storey's GlobalId -> its place among the levels
    storeys: list = field(default_factory=list)     # the building's (core/structure: walls with their openings)
    appliances: list = field(default_factory=list)
    free: list = field(default_factory=list)        # the pipes and fittings that may be made again
    pipes: list = field(default_factory=list)       # …the pipes among them
    stay: list = field(default_factory=list)        # [Stay]


@dataclass
class Plan:
    read: Read
    there: mm.There
    options: dict
    place: dict
    layout: pl.Plan = field(default_factory=pl.Plan)
    items: list = field(default_factory=list)       # [mm.Item]
    roles: list = field(default_factory=list)       # what each is: SOURCE | "meter:<unit>" | "cock:<appliance>"
    standing: dict = field(default_factory=dict)    # {role: the GlobalId of one that is there and stays}
    drops: dict = field(default_factory=dict)       # {appliance's GlobalId | "meter:<unit>": gs.Drop}
    ports: dict = field(default_factory=dict)       # {the same: (x, y, z) of its connection}
    joins: list = field(default_factory=list)       # [(appliance, {pipes that stay in its room})]
    own: list = field(default_factory=list)         # [pl.Own]: pipes that stay and are gone on from
    left: dict = field(default_factory=dict)        # {appliance: why it gets no pipe}
    notes: list = field(default_factory=list)       # [(code, {…})]
    missing: list = field(default_factory=list)
    served: list = field(default_factory=list)      # the appliances it gives a pipe to
    units: list = field(default_factory=list)       # the dwellings with a meter each
    homes: dict = field(default_factory=dict)       # {"meter:<unit>": (the common room it is in, its storey's place)} of those to be got to
    same: dict = field(default_factory=dict)
    held: list = field(default_factory=list)        # its pieces that go with a network that stays
    sign: str = ""
    side: str = ""                                  # the side of the plan it was put on, when nobody said one
    idle: bool = False
    nothing: bool = False


@dataclass
class Made:
    points: list = field(default_factory=list)
    fresh: list = field(default_factory=list)       # what was made now: the pieces, the pipes, the fittings
    removed: list = field(default_factory=list)
    pipes: list = field(default_factory=list)
    sizes: dict = field(default_factory=dict)       # {catalogue's key: m of it}
    lost: dict = field(default_factory=dict)        # {appliance: mbar}
    loose: int = 0


class NoRoom(Exception):
    """An appliance's pipe does not go in: nothing of it stays."""

    def __init__(self, guid):
        super().__init__(guid)
        self.guid = guid


# ---------------------------------------------------------------- its elements

def kind_of(ifc, e):
    p = ifc.gas_params(e.GlobalId)
    return p["kind"] if p is not None else None


def place(doc, o, e):
    p = doc.ifc.gas_params(o.id)
    return (*map(float, p["at"]), p["turn"])


def _turn(way):
    """The degrees something against a wall is along, facing `way`."""
    return math.degrees(math.atan2(-way[0], way[1])) + 0.0


def _way(turn):
    a = math.radians(turn)
    return -math.sin(a), math.cos(a)


# ---------------------------------------------------------------- reading

def _appliance(doc, guid, node, k):
    ifc, o, e = doc.ifc, doc.get(guid), doc.ifc.by_guid(guid)
    port = _ports(e)[k]
    at, out, kind = mw._fixture_at(doc, o, e, [port])
    kind = kind if kind in core_app.APPLIANCES else ""
    if kind:
        width = core_app.size(kind)[0]
    else:                                               # (another program's: its body, seen from where its gas comes in)
        d, spots = np.array((-out[1], out[0])), np.asarray(o.mesh.verts, float)[:, :2]
        along, deep = spots @ d, spots @ np.asarray(out)
        width = float(along.max() - along.min())
        at = tuple(float(v) for v in d * (along.max() + along.min()) / 2 + np.asarray(out) * deep.min())
    found = Appliance(guid, o.name or e.is_a(), kind, tuple(at), tuple(out), tuple(map(float, node.ports[k].at)), port.Name or "", width)
    if kind in core_app.HEATERS:
        found.litres = float(ifc.appliance_params(guid).get("capacity") or 0.0) or None
    to = node.ports[k].to
    found.to = to[0] if to else None
    return found


def appliances(doc, rooms, index=None):
    """[Appliance] of the project: what has a connection the gas comes in by, each in its room."""
    out, plans = [], {}
    for r in rooms:
        plans.setdefault(r.storey, []).append((r.polygon.area, r.id, r))
    storeys = {g: k for k, (g, _n, _z) in enumerate(sorted(doc.storeys(), key=lambda s: s[2]))}
    for guid, node in mep.graph(doc).nodes.items():
        if node.kind != "equipment" or doc.ifc.gas_params(guid) is not None:
            continue
        for k, port in enumerate(node.ports):
            if port.system != "gas" or port.flow == "out":
                continue
            a = _appliance(doc, guid, node, k)
            here, storey = Point(a.at[0] + a.out[0] * 0.2, a.at[1] + a.out[1] * 0.2), doc.get(guid).storey
            holding = [(area, i, r) for area, i, r in plans.get(storeys.get(storey), ()) if r.polygon.contains(here)]
            a.room = min(holding, key=lambda h: h[:2])[2] if holding else None
            a.storey = (index or {}).get(storey)
            out.append(a)
            break
    return sorted(out, key=lambda a: a.guid)


def _feed(nodes, net):
    return next((g for g, k, _m in net.equipment if nodes[g].ports[k].flow == "out"), None)


def networks(doc):
    """([(gr.Network, "free" | "locked" | "by_hand" | "theirs")]) of the gas, whoever made them."""
    states = {members[0]: state for members, state in mw.made(doc)}
    return [(net, next((states[g] for g in net.members if g in states), "theirs")) for net in mep.graph(doc).networks if "gas" in net.systems]


def read(doc):
    found, building = me.read(doc, None), au.read(doc)
    out = Read(mw.Read(), found, storeys=building.storeys)
    if building.storeys:
        out.index = mw.shell(doc, out.shell, building)
    out.appliances = appliances(doc, found.rooms, out.index)
    nodes, mine = mep.graph(doc).nodes, {a.guid for a in out.appliances}
    for net, state in networks(doc):
        if state == "free":
            out.free += net.members
            out.pipes += [g for g in net.members if nodes[g].kind == "segment"]
        else:
            out.stay.append(Stay(list(net.members), state, _feed(nodes, net), [g for g, _k, _m in net.equipment if g in mine]))
    return out


# ---------------------------------------------------------------- the plan

def _hull(o):
    return MultiPoint(np.asarray(o.mesh.verts, float)[:, :2]).convex_hull


def _bodies(doc, storey, skip):
    """[(GlobalId, polygon)] of the fixtures and appliances of a storey: a pipe does not go down behind them."""
    return [(o.id, _hull(o)) for o in doc.objects.values() if getattr(o, "is_bim", False) and o.storey == storey and o.id not in skip
            and doc.ifc.kind_of(o.id) in ("fixture", "appliance") and getattr(o, "mesh", None) is not None and len(o.mesh.verts)]


def _uprights(doc, shell):
    """The upright pipes of the other systems put into the storeys: the gas goes round them."""
    for node in mep.graph(doc).nodes.values():
        if node.kind != "segment" or node.medium != "pipe" or len(node.ports) != 2 or node.system == "gas":
            continue
        a, b = node.ports[0].at, node.ports[1].at
        if math.dist(a[:2], b[:2]) > 0.02:
            continue
        for level in shell.levels:
            if min(a[2], b[2]) < level.z + gs.Z + 0.03 and max(a[2], b[2]) > level.z + gs.HOME_Z - 0.03:
                box = rt.square(a[:2], node.radius + 0.031, shell.angle)
                level.water.boxes.append(np.asarray(box, float))


def _z(level, line):
    """The height a tree's pipes run at on a storey, as pl._Water.z has it."""
    return level.z + min(line[1], max(level.height, 2.0) - pl.UNDER_NEXT + (line[1] - pl.COLD_Z))


class _Builder:
    """A Plan worked out."""

    def __init__(self, doc, out, without):
        self.doc, self.out, self.read, self.shell, self.without = doc, out, out.read, out.read.shell, without
        self.rooms = {r.id: r for r in self.shell.rooms}
        self.seen = {r.id: r for r in self.read.el.rooms}
        self.taken = {}                             # storey -> [(x, y)] the pipes that go down
        self.bodies = {}

    # ---- each appliance's own pipe

    def price(self, storey, guid):
        key, level = self.shell.levels[storey].key, self.shell.levels[storey]
        if storey not in self.bodies:
            self.bodies[storey] = _bodies(self.doc, key, ())

        def of(p):
            here = Point(*p)
            return sum(min(cost, 50.0) for polygon, cost in level.solids if polygon.contains(here)) + \
                sum(2.0 for g, body in self.bodies[storey] if g != guid and body.distance(here) < 0.02)
        return of

    def drop(self, a):
        if a.room is None or a.room.id not in self.rooms or a.storey is None:
            return "astray"
        gas = gs.GASES.get(self.out.place["gas_kind"])
        if gas is not None and gas.heavy and self.shell.levels[a.storey].z < self.street() - gs.BELOW:
            return "below"
        outline, taken = self.rooms[a.room.id].outline, self.taken.setdefault(a.storey, [])
        if gs._wall(outline, a.at, a.out) is None:
            return "island"
        got = gs.drop(outline, a.at, a.out, a.port[:2], a.width, self.price(a.storey, a.guid), taken)
        if got is None:
            return "no_spot"
        taken.append(got.at)
        self.out.drops[a.guid], self.out.ports[a.guid] = got, a.port
        return ""

    def street(self):
        return next((v.z for v in self.shell.levels if v.z >= -mw.STREET), self.shell.levels[0].z)

    def with_fixtures(self, wanted):
        """[pl.Room] with these — [(its room's id, its key, its Drop)] — as what is to be got to."""
        by_room = {}
        for room, key, drop in wanted:
            by_room.setdefault(room, []).append(pl.Fixture(key, drop.at, drop.way, frozenset({"gas"})))
        return [replace(self.rooms[r], fixtures=sorted(these, key=lambda f: f.id)) for r, these in sorted(by_room.items())]

    # ---- what stays, and is gone on from

    def go_on(self, stays, wanted, line):
        """([pl.Own] of these networks that stay at the height of a tree's pipes, [what of `wanted` has one of their pipes in its room])."""
        own, near, nodes = [], {}, mep.graph(self.doc).nodes
        for stay in stays:
            for g in stay.members:
                node, k = nodes[g], self.read.index.get(self.doc.ifc.storey_of(g))
                if node.kind != "segment" or len(node.ports) != 2 or k is None:
                    continue
                a, b = node.ports[0].at, node.ports[1].at
                if math.dist(a[:2], b[:2]) < 0.05:
                    continue
                z = _z(self.shell.levels[k], line)
                if max(abs(a[2] - z), abs(b[2] - z)) < mw.SAME_HEIGHT:
                    own.append(pl.Own("gas", k, tuple(a[:2]), tuple(b[:2]), g))
                middle = Point((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                for x in wanted:
                    if x.storey == k and x.room.polygon.buffer(0.02).contains(middle) and math.dist(a, b) > 0.25:
                        near.setdefault(x.guid, set()).add(g)
        return own, near

    # ---- what gives it

    def doorways(self, k):
        return [mw._strip(w, x0, x1, w.thickness / 2) for w in self.read.storeys[k].walls for x0, x1 in w.openings]

    def _standing(self, print_, z):
        """[polygon] of what stands outside against the building, at the height of what gives the gas."""
        out, inside = [], print_.buffer(0.03)
        skip = set(self.out.there.free) | set(self.read.free)
        for o in self.doc.objects.values():
            if not getattr(o, "is_bim", False) or o.id in skip or o.ifc_class in UNSEEN or getattr(o, "mesh", None) is None or not len(o.mesh.verts):
                continue
            lo, hi = o.mesh.bounds()
            if lo[2] < z + gs.SIZES[gs.BOTTLES][2] and hi[2] > z + 0.05:
                hull = _hull(o)
                if hull.distance(print_) < 0.60 and hull.difference(inside).area > 0.001:
                    out.append(hull)
        return out

    def source(self, rooms, commons, shut):
        """The entry ({"points", "storey", "start"}) of the pipes from what gives the gas — the one that stays, or a new one put where it may
        be —, or None: there is no place for it."""
        out, shell, levels = self.out, self.shell, self.shell.levels
        street = next(k for k, v in enumerate(levels) if v.z >= self.street() - 1e-6)
        lowest = min(r.storey for r in rooms)
        towards = lambda k: [p for r in rooms for line in (self.line_of(r),) if line and (r.storey == k or k == street != lowest) for p in (line[0], line[-1])]   # noqa: E731
        plans = lambda k: [(r.id, mw._polygon(r.outline), r.use) for r in shell.rooms if r.storey == k and r.use not in gs.KEEP_OUT      # noqa: E731
                           and (commons is None or r.id in commons)]
        there = out.standing.get(SOURCE)
        if there is not None:
            p = self.doc.ifc.gas_params(there)
            way, outlet = _way(p["turn"]), port_at(p["kind"], "outlet", p["at"], p["turn"])
            for k in dict.fromkeys((max(lowest, street), street)):
                got = gs.through(p["at"][:2], way, [(g, poly) for g, poly, _u in plans(k)])
                if got is not None:
                    return self.entry(outlet, got[0], got[1], k)
            out.notes.append(("source_far", {"name": there}))
            return None
        kind = gs.BOTTLES if out.place["gas"] == "bottles" else gs.BOX
        dropped = [(x, y) for what, _s, x, y in out.there.dropped if what in (gs.BOTTLES, gs.BOX)]
        ground, sides = mw._cover(self.doc, levels, shell.prints[0]).earth, [out.place["gas_side"]] if out.place["gas_side"] else list(entries.SIDES)
        standing, openings = self._standing(shell.prints[street], levels[street].z), self.doorways(street)
        standing += zn.no_gear(shell.tech, "gas", levels[street].z + 0.05, levels[street].z + gs.SIZES[gs.BOTTLES][2])
        lines = [line for r in rooms for line in (self.line_of(r),) if line]
        for k in dict.fromkeys((max(lowest, street), street)):
            closed = shell.closed + [p for j, p in shut if j == k]
            under = [(shell.prints[j], self.doorways(j)) for j in range(street, k)]
            best = None
            for side in sides:
                places = entries.places(side, shell.angle, shell.prints[k], towards(k), plans(k), self.doorways(k), closed, into=gs.IN, clear=gs.IN)
                places = zn.clear_of(places, zn.shut(shell.tech, "gas", levels[street].z, levels[k].z + 1.0))
                found = gs.stands(places, kind, shell.prints[k], openings, standing, shell.lot, dropped, lines if k == lowest else (), under)
                if found:
                    s = found[0]
                    # (clear of doors and windows first, and only then the shorter way)
                    cost = (sum(1 for least in gs.CLEAR if s.clear is not None and s.clear < least),
                            round(min((sum(abs(a - b) for a, b in zip(s.inside, p)) for p in towards(k)), default=0.0), 6))
                    if best is None or cost < best[0]:
                        best = (cost, side, s)
            if best is None:
                continue
            _cost, side, s = best
            out.side = "" if out.place["gas_side"] else side
            earth = ground(tuple(np.asarray(s.back) + np.asarray(s.way) * 0.25))
            z = levels[street].z
            z = earth if earth is not None and z - mw.YARD_UNDER <= earth <= z + 0.30 else z
            at, turn = (*s.back, float(z)), _turn(s.way)
            self.add(SOURCE, mm.Item(kind, levels[street].key, at, turn))
            if s.clear is not None and s.clear < gs.OFF_OPENING:
                out.notes.append(("near_opening", {"m": round(s.clear, 2)}))
            return self.entry(port_at(kind, "outlet", at, turn), s.outside, s.inside, k)
        out.notes.append(("no_stand", {"side": out.place["gas_side"]}))
        return None

    def entry(self, outlet, outside, inside, k):
        z = _z(self.shell.levels[k], gs.LINE)
        return {"points": [outlet, (*outside, z), (*inside, z), (*inside, z)], "storey": k, "start": ("port", SOURCE, "outlet")}

    def line_of(self, room, line=gs.LINE):
        return pl.main_line(room.outline, room.fixtures, line[0], line[2])[0]

    def add(self, role, item):
        self.out.items.append(item)
        self.out.roles.append(role)

    # ---- the meters

    def doors(self, unit):
        """[(the common room, the middle of a door of the dwelling to it)], the one of its hall first."""
        out = []
        for r in self.seen.values():
            if r.unit == unit:
                out += [(r.use not in ("entrada", "circulacao"), r.id, d.to, tuple((np.asarray(d.a[:2], float) + np.asarray(d.b[:2], float)) / 2))
                        for d in r.doors if d.to in self.seen and self.seen[d.to].unit == me.COMMON and d.to in self.rooms]
        return [(self.seen[to], at) for _hall, _id, to, at in sorted(out)]

    def meters(self, units):
        """The meters of these dwellings, each by its door in the common parts: {unit: (its room there, (x, y, z of its floor), turn)}, or None
        when one of them has no place."""
        found, walls = {}, {}
        half, high = gs.SIZES[gs.METER][0] / 2 + 0.04, gs.BASE[gs.METER] + gs.SIZES[gs.METER][2] / 2
        for unit in units:
            there = self.out.standing.get("meter:" + unit)
            if there is not None:
                p = self.doc.ifc.gas_params(there)
                room = next((r for r in self.seen.values() if r.unit == me.COMMON and r.id in self.rooms and self.read.el.storeys[r.storey][0] ==
                             self.doc.ifc.storey_of(there) and r.polygon.buffer(0.05).contains(Point(*p["at"][:2]))), None)
                if room is None:
                    return None
                found[unit] = (room, tuple(map(float, p["at"])), p["turn"])
                continue
            best = None
            for room, door in self.doors(unit):
                on = walls.setdefault(room.id, walls_of(room))
                for side in room.sides:
                    mid = float(np.dot(np.asarray(door) - side.p, side.along))
                    for lo, hi in on.free(side, high, half, leaves=True):
                        for s in {min(max(mid, lo), hi)}:
                            p = np.asarray(side.p) + np.asarray(side.along) * s
                            gap = math.dist(p, door)
                            if gap <= gs.METER_REACH and hi - lo > -1e-9 and (best is None or gap < best[0] - 1e-6):
                                best = (gap, room, p, side.inward)
                if best is not None:
                    break
            if best is None:
                return None
            _gap, room, p, inward = best
            walls[room.id].taken.append((np.asarray(p, float), half, high))
            level = self.shell.levels[self.level_of(room)]
            found[unit] = (room, (float(p[0]), float(p[1]), level.z), _turn(inward))
        return found

    def level_of(self, room):
        return self.read.index.get(self.read.el.storeys[room.storey][0])

    # ---- all of it

    def shut(self, keep):
        """[(storey, polygon)] of the rooms these pipes are not to go through: `keep`(a room as the electricity reads it) says which they may."""
        return [(self.level_of(r), r.polygon) for r in self.seen.values() if self.level_of(r) is not None and not keep(r)]

    def along(self, keep):
        """[(storey, outline)] of the rooms a tree of pipes may go along the walls of."""
        return [(r.storey, r.outline) for r in self.shell.rooms if r.id in self.seen and keep(self.seen[r.id])]

    def run(self):
        out, read = self.out, self.read
        wanted, joined = [], {g for s in read.stay for g in s.serves}
        for a in sorted(read.appliances, key=lambda a: (a.storey if a.storey is not None else 99, round(a.at[0], 3), round(a.at[1], 3), a.guid)):
            if a.guid in joined:
                continue
            why = "no_way_in" if a.guid in self.without else self.drop(a)
            if why:
                out.left[a.guid] = why
            else:
                wanted.append(a)
        _uprights(self.doc, self.shell)
        units = sorted({a.room.unit for a in read.appliances if a.room is not None and a.room.unit and not a.room.unit.startswith("@")})
        meters = None
        if len(units) > 1:
            meters = self.meters(units)
            if meters is None:
                out.notes.append(("no_meters", {"n": len(units)}))
            else:
                out.units = units
        used = {a.room.id for a in read.appliances if a.room is not None}
        trees = self.by_dwelling(wanted, meters, used) if meters is not None else self.together(wanted, used)
        out.layout = gs.lay(trees, self.shell.levels)
        got = {room for r in out.layout.runs for room in r.rooms}
        for a in wanted:
            if a.room.id in got or any(g == a.guid for g, _p in out.joins):
                out.served.append(a)
            else:
                out.left.setdefault(a.guid, "no_way")
        out.homes = {role: where for role, where in out.homes.items() if where[0] in got}
        if SOURCE in out.roles and not any(r.start == ("port", SOURCE, "outlet") for r in out.layout.runs):
            k = out.roles.index(SOURCE)
            del out.roles[k], out.items[k]
        self.cocks()

    def together(self, wanted, used):
        """The one tree of a building that is of one: from what gives the gas to every appliance."""
        out = self.out
        fine = lambda r: r.use not in gs.KEEP_OUT or r.id in used                               # noqa: E731
        shut, along = self.shut(fine), self.along(fine)
        own, near = self.go_on(self.read.stay, wanted, gs.LINE)
        out.joins = [(a.guid, near[a.guid]) for a in wanted if a.guid in near]
        rooms = self.with_fixtures([(a.room.id, a.guid, out.drops[a.guid]) for a in wanted if a.guid not in near])
        if not rooms:
            return []
        if own:
            out.own = own
            return [gs.Tree(rooms, None, gs.LINE, shut, own, along)]
        if any(s.feed is not None and s.feed == out.standing.get(SOURCE) for s in self.read.stay):
            out.notes.append(("apart", {}))         # (its pipes stay as they are, at a height of their own)
            return []
        entry = self.source(rooms, None, shut)
        return [gs.Tree(rooms, entry, gs.LINE, shut, [], along)] if entry is not None else []

    def by_dwelling(self, wanted, meters, used):
        """The common pipes to each dwelling's meter, and from each the dwelling's own."""
        out, trees, asked = self.out, [], []
        homes = lambda r: r.unit in meters                                                      # noqa: E731
        commons = {r.id for r in self.seen.values() if not homes(r)}
        nodes, held = mep.graph(self.doc).nodes, {g for s in self.read.stay for g in s.members}
        for unit, (room, at, turn) in meters.items():
            role, way = "meter:" + unit, _way(turn)
            if role not in out.standing:
                self.add(role, mm.Item(gs.METER, self.shell.levels[self.level_of(room)].key, at, turn, {"unit": unit}))
            inlet = port_at(gs.METER, "inlet", at, turn)
            if not any(p.flow == "in" and p.to and p.to[0] in held for p in getattr(nodes.get(out.standing.get(role)), "ports", ())):
                out.drops[role], out.ports[role] = gs.Drop(inlet[:2], inlet[:2], way, False), inlet
                out.homes[role] = (room.id, self.level_of(room))
                asked.append((room.id, role, out.drops[role]))
        fine = lambda r: not homes(r) and (r.use not in gs.KEEP_OUT or r.id in used)              # noqa: E731
        shut = self.shut(fine)
        rooms = self.with_fixtures(asked)
        mains = [s for s in self.read.stay if s.feed is not None and s.feed == out.standing.get(SOURCE)]
        if rooms:
            own, _near = self.go_on(mains, [], gs.LINE)
            entry = None if own or mains else self.source(rooms, commons, shut)
            if own or entry is not None:
                trees.append(gs.Tree(rooms, entry, gs.LINE, shut, own, self.along(fine)))
                out.own += own
            elif mains:
                out.notes.append(("apart", {}))
        for unit, (room, at, turn) in meters.items():
            mine = [a for a in wanted if a.room.unit == unit]
            role = "meter:" + unit
            stays = [s for s in self.read.stay if s.feed is not None and s.feed == out.standing.get(role) or any(
                a.guid in s.serves and a.room is not None and a.room.unit == unit for a in self.read.appliances)]
            own, near = self.go_on(stays, mine, gs.HOME)
            out.joins += [(a.guid, near[a.guid]) for a in mine if a.guid in near]
            rooms = self.with_fixtures([(a.room.id, a.guid, out.drops[a.guid]) for a in mine if a.guid not in near])
            if not rooms:
                continue
            shut = self.shut(lambda r: r.unit == unit and (r.use not in gs.KEEP_OUT or r.id in used) or not homes(r) and r.use not in gs.KEEP_OUT)
            entry = None
            if not own:
                if any(s.feed is not None and s.feed == out.standing.get(role) for s in stays):
                    out.notes.append(("apart", {}))
                    continue
                outlet, k = port_at(gs.METER, "outlet", at, turn), self.level_of(room)
                z = _z(self.shell.levels[k], gs.HOME)
                entry = {"points": [outlet, (*outlet[:2], z), (*outlet[:2], z)], "storey": k, "start": ("port", role, "outlet")}
            out.own += own
            dear = [(self.level_of(r), r.polygon) for r in self.seen.values() if not homes(r) and self.level_of(r) is not None]
            trees.append(gs.Tree(rooms, entry, gs.HOME, shut, own, self.along(lambda r: r.unit == unit), dear))
        return trees

    def cocks(self):
        out = self.out
        for a in out.served:
            if any(g == a.guid for g, _p in out.joins) or "cock:" + a.guid in out.standing:
                continue
            drop, level = out.drops[a.guid], self.shell.levels[a.storey]
            top = _z(level, gs.HOME if out.units else gs.LINE) - level.z
            low = a.port[2] - level.z + (gs.OVER if drop.straight else -gs.UNDER)
            z = level.z + gs.cock_height(low, top)
            if any(what == gs.COCK and s == level.key and math.dist((x, y), drop.at) < 0.25 for what, s, x, y in out.there.dropped):
                continue                            # (he took it away: it is told)
            self.add("cock:" + a.guid, mm.Item(gs.COCK, level.key, (*drop.at, z), _turn(drop.way), {"for": a.guid}))


def _roles_standing(doc, out):
    """What stays of the pieces, by its role; those that go with a network that stays, though the program may make them again."""
    ifc, there, read = doc.ifc, out.there, out.read
    feeds = {s.feed for s in read.stay} | {g for net, state in networks(doc) if state != "free" for g, _k, _m in net.equipment}
    served = {g for s in read.stay for g in s.serves}
    for g, (kind, _s, _at, _a, data) in list(there.free.items()):
        if g in feeds or kind == gs.COCK and data.get("for") in served:
            there.free.pop(g)
            there.by_hand.append(g)
            out.held.append(g)
    appliances_ = {a.guid: a for a in read.appliances}
    for g in there.locked + there.by_hand + there.theirs:
        p = ifc.gas_params(g)
        data = (mm.stamp_of(ifc, g, SYSTEM) or {}).get("d") or {}
        if p["kind"] in (gs.BOTTLES, gs.BOX):
            out.standing.setdefault(SOURCE, g)
        elif p["kind"] == gs.METER and data.get("unit"):
            out.standing.setdefault("meter:" + data["unit"], g)
        elif p["kind"] == gs.COCK:
            a = appliances_.get(data.get("for")) or min((a for a in read.appliances if ifc.storey_of(g) == doc.get(a.guid).storey),
                                                        key=lambda a: math.dist(a.at, p["at"][:2]), default=None)
            if a is not None and math.dist(a.at, p["at"][:2]) <= a.width / 2 + gs.COCK_REACH:
                out.standing.setdefault("cock:" + a.guid, g)


def missing_of(place_, kinds, options):
    """What nobody has said and the diameters need: codes. kinds: the appliances'."""
    out = [k for k in ("gas", "gas_kind", "gas_pressure") if not place_[k]]
    if place_["gas"] and place_["gas_kind"] and place_["gas_kind"] not in gs.OF_SOURCE[place_["gas"]]:
        out.append("odd_kind")
    out += [key for kind, key in POWER_OF.items() if kind in kinds and not options[key]]
    return out + (["other_power"] if any(k not in POWER_OF for k in kinds) else [])


def plan(doc, values=None, without=(), **options):
    """What generating the gas would do now. values: the place's data to be kept with it."""
    there = mm.there(doc, SYSTEM)
    before = there.options or {}
    options = {k: float(options.get(k, v)) for k, v in DEFAULTS.items()}
    options = {k: 0.0 if v < 0 else v or float(before.get(k) or 0.0) for k, v in options.items()}      # (0: as it was said the last time)
    place_ = mep.cx.clean(dict(mep.settings(doc), **{k: v for k, v in (values or {}).items() if v is not None}))
    out = Plan(read(doc), there, options, place_)
    found = out.read
    out.missing = missing_of(place_, {a.kind for a in found.appliances}, options) if found.appliances else []
    if not found.appliances and not there.free and not found.free or found.appliances and (not place_["gas"] or not found.shell.levels):
        out.nothing = True                          # (nothing burns gas, or nobody said how it gets here: what is there stays)
        return out
    if found.appliances:
        _roles_standing(doc, out)
        _Builder(doc, out, set(without)).run()
    out.same = mm.match(there, out.items)
    out.sign = _sign(out)
    kept = _laid(doc.ifc)
    apart = {g for f in mep.graph(doc).findings if f.code == "apart" for g in f.elements}
    still = kept == dict(_count(doc.ifc, found.pipes), sign=out.sign) if found.pipes or out.layout.runs else True
    out.idle = still and not out.joins and not apart & (set(found.free) | {a.guid for a in found.appliances}) \
        and len(out.same) == len(out.items) and len(there.free) == len(out.same) and there.options == options
    return out


def _sign(out):
    """The pipes in one word: the same pipes, of the same diameters, the same word."""
    body = [[r.kind, r.storey, list(map(str, r.start)), [[round(float(v), 3) for v in p] for p in r.points]] for r in out.layout.runs]
    body += [[a.guid, [round(float(v), 3) for v in (*out.drops[a.guid].at, *a.port)]] for a in out.served]
    body += [[out.place[k] for k in ("gas_kind", "gas_pressure")], sorted(out.options.items())]
    return hashlib.sha1(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def _laid(ifc):
    building = mep._building(ifc)
    return (mm.loads(ifc._params(building).get(LAID)) if building is not None else None) or {}


def _count(ifc, pipes):
    return {"pipes": len(pipes), "ends": sum(ifc.connected(p) is not None for g in pipes for p in _ports(ifc.by_guid(g)))}


# ---------------------------------------------------------------- what flows

def flows(nodes, source, loads, gas):
    """({pipe: gs.Pipe}, {appliance: [its pipes from the source]}) of what a source feeds, through the dwellings' meters. loads: {appliance:
    kW}; gas: None — nobody said which: no flow."""
    pipes, ways, todo, been = {}, {}, [(source, [])], set()
    while todo:
        guid, before = todo.pop()
        been.add(guid)
        for port in nodes[guid].ports:
            start = port.to if port.flow == "out" and port.system == "gas" else None
            if not start or start[0] not in nodes or nodes[start[0]].kind == "equipment":
                continue
            near = dict(gr.ways(nodes, start))
            for (g, _k), path in gs.paths(nodes, start).items():
                for s in path:
                    if s not in pipes:
                        a, b = nodes[s].ports[near[s]].at, nodes[s].ports[1 - near[s]].at
                        pipes[s] = gs.Pipe(math.dist(a, b), float(b[2] - a[2]), 0.0)
                if any(p.flow == "out" and p.system == "gas" for p in nodes[g].ports):
                    todo += [(g, before + path)] if g not in been else []
                else:
                    ways[g] = before + path
    for g, path in ways.items():
        for s in path if gas and loads.get(g) else ():
            pipes[s].flow += gs.flow(gas, loads[g])
    return pipes, ways


def starts(doc, nodes):
    """[(what gives it — the bottles, the box, a meter —, (the first member of its network, the port it comes in by))] of every network of
    gas there is. nodes: mep.graph's."""
    return [(g, port.to) for g, node in sorted(nodes.items()) if node.kind == "equipment" and doc.ifc.gas_params(g) is not None
            for port in node.ports if port.flow == "out" and port.system == "gas" and port.to and port.to[0] in nodes]


def _nodes(ifc, start):
    """{id: gr.Node} of what is joined to an element, as the file has it now (inside a command: mep.graph reads the project after it)."""
    nodes, todo, held = {}, [start], {}
    while todo:
        g = todo.pop()
        if g in nodes:
            continue
        e = ifc.by_guid(g)
        kind = "segment" if e.is_a("IfcFlowSegment") else "fitting" if e.is_a("IfcFlowFitting") else "equipment"
        ports = [p for p in _ports(e) if (p.PredefinedType or "") == "PIPE" and (kind != "equipment" or ifc.port_system(p) == "gas")]
        nodes[g] = gr.Node(g, kind, system="gas")
        held[g] = ports
        for p in ports:
            other = ifc.connected(p)
            owner = ifc.owner_of(other) if other is not None else None
            nodes[g].ports.append(gr.Port(tuple(map(float, ifc._placement_si(p)[:3, 3])), "gas", {"SOURCE": "out", "SINK": "in"}.get(
                p.FlowDirection or "", "") if kind == "equipment" else "", (owner.GlobalId, other) if owner is not None else None))
            if owner is not None and (kind != "equipment" or g == start or ifc.gas_params(g) is not None):
                todo.append(owner.GlobalId)
    for node in nodes.values():
        for port in node.ports:
            if port.to is not None:
                g, other = port.to
                port.to = (g, held[g].index(other)) if g in held and other in held[g] else None
    return nodes


def size_of(ifc, guid):
    """The place in gs.PIPES of a pipe's diameter, None: another's."""
    spec = mp.spec_of(ue.get_type(ifc.by_guid(guid)))
    return next((k for k, (key, _inner) in enumerate(gs.PIPES) if spec is not None and spec.key == key), None)


def loads_of(found, options):
    """{appliance: kW, None: nobody said} of [Appliance]."""
    return {a.guid: options.get(POWER_OF.get(a.kind, ""), 0.0) or None for a in found}


# ---------------------------------------------------------------- making

@dataclass
class _Found:
    """What mep_water._Maker goes by."""
    read: mw.Read
    layout: pl.Plan
    read_own: set


class _Layer(mp.Mender, mw._Maker):
    """The plan's pipes, in the transaction its pieces are made in."""

    def __init__(self, ifc, plan_, ids, language, changed):
        shell = replace(plan_.read.shell, own=plan_.own)
        mw._Maker.__init__(self, ifc, _Found(shell, plan_.layout, {g for s in plan_.read.stay for g in s.members}), language, changed)
        self.plan, self.ids, self.branches_ = plan_, ids, set()

    def spec_of_run(self, run):
        return gs.TRUNK

    def port(self, pipe, end, at_end):
        super().port(pipe, (end[0], self.ids[end[1]], end[2]), at_end)

    def hang(self, key, room, storey, line, guid, port_name):
        """An appliance's own pipe, or a meter's: off its room's, down beside it and in."""
        drop, spot, levels = self.plan.drops[key], self.plan.ports[key], self.found.read.levels
        points = gs.way_down(drop, _z(levels[storey], line), spot)
        points = [p for k, p in enumerate(points) if not k or math.dist(p, points[k - 1]) > 0.01]
        pieces = [self.pipe(gs.TRUNK, a, b, levels[storey].key, "gas") for a, b in zip(points, points[1:])]
        for first, second in zip(pieces, pieces[1:]):
            self.join_ends(first, second, "gas")
        groups = [self.groups[k] for k, run in enumerate(self.found.layout.runs) if room in run.rooms and abs(run.points[-1][2] - points[0][2]) < 0.01]
        if not any(self.tee(group, points[0], pieces[0], "gas") for group in groups):
            raise NoRoom(key)
        port = next((p for p in self.ifc.ports(guid) if p.Name == port_name and self.ifc.port_system(p) == "gas"), None)
        if port is None or self.ifc.connected(port) is not None:
            raise NoRoom(key)
        self.ifc.connect_to_port(pieces[-1], port)
        self.branches_ |= set(pieces)

    def by_theirs(self):
        """The appliances with a pipe of a network that stays in their room, joined to it as «Ligar à rede» does."""
        for guid, pipes in self.plan.joins:
            if any(main is None for _n, system, main in self.ifc.connect_fixture(guid, self.language, self.changed, set(pipes)) if system == "gas"):
                raise NoRoom(guid)

    def give_sizes(self, new):
        """Their diameters: by what flows in them, when it is known, else the usual ones."""
        plan_, ifc = self.plan, self.ifc
        chosen, lost = {g: gs.BRANCH if g in self.branches_ else gs.TRUNK for g in new}, {}
        gas, pressure = plan_.place["gas_kind"], plan_.place["gas_pressure"]
        source = self.ids.get(SOURCE)
        if source is not None and not plan_.missing:
            pipes, ways = flows(_nodes(ifc, source), source, loads_of(plan_.read.appliances, plan_.options), gas)
            for g, pipe in pipes.items():
                if g not in new:                        # (what stays is as it is)
                    pipe.fixed, pipe.size = True, size_of(ifc, g) or 0
            if ways:
                lost = gs.size(gas, pipes, ways, pressure)
                chosen.update({g: gs.PIPES[pipe.size][0] for g, pipe in pipes.items() if g in new})
        fittings = ifc.fittings_of(sorted(new))
        for g in sorted(new):
            if chosen[g] != gs.TRUNK:
                ifc.set_element_type(g, catalog.BY_KEY[chosen[g]], self.language)
        for fitting in fittings:
            ifc.refit_fitting(fitting, self.language, self.changed)
        return chosen, lost


def _number(ifc, kind):
    return max((int(m.group(1)) for cls in CLASSES for e in ifc.file.by_type(cls) if kind_of(ifc, e) == kind
                for m in [re.search(r"(\d+)$", e.Name or "")] if m), default=0)


def apply(doc, found, label, values=None):
    """A plan made in the project in one undo step; none when it is there already. An appliance whose pipe does not go in is left without it,
    and the plan made again (it is the one given back). (Made, the plan)."""
    without = set()
    while True:
        try:
            return _make(doc, found, label), found
        except NoRoom as exc:
            if exc.guid.startswith("meter:") or exc.guid in without:
                raise EditRefused("mep_gas_no_room") from exc
            without.add(exc.guid)
            found = plan(doc, values, without, **found.options)


def _make(doc, found, label):
    out, language = Made(), "pt" if lang() == "pt" else "en"
    if found.idle or found.nothing:
        out.points = [found.same[k] for k in sorted(found.same)]
        return out
    numbers, changed = {}, []

    def build(ifc, item, k):
        numbers.setdefault(item.kind, _number(ifc, item.kind))
        numbers[item.kind] += 1
        return ifc.add_gas(item.kind, item.at, item.angle, "{} {}".format(t("mep.gs.name." + item.kind), numbers[item.kind]), item.storey, language)

    def after(ifc, guids):
        changed.clear()
        before = {e.GlobalId for c in mw.CLASSES for e in ifc.file.by_type(c)}
        ids = dict(found.standing, **dict(zip(found.roles, guids)))
        layer = _Layer(ifc, found, ids, language, changed)
        layer.water()
        out.loose = len(layer.loose)
        for a in found.served:
            if all(g != a.guid for g, _p in found.joins):
                layer.hang(a.guid, a.room.id, a.storey, gs.HOME if found.units else gs.LINE, a.guid, a.port_name)
        for role, (room, storey) in found.homes.items():
            layer.hang(role, room, storey, gs.LINE, ids[role], "inlet")
        layer.by_theirs()
        layer.trim()
        new = {e.GlobalId for e in ifc.file.by_type(mw.CLASSES[0])} - before - layer.skip
        chosen, out.lost = layer.give_sizes(new)
        mw._name_apart(ifc, before)
        levels = {g: float(z) for g, _n, z in ifc.storeys()}
        out.pipes, out.sizes, fittings = sorted(new), {}, []
        for g in new:
            a, b, _z_ = ifc.segment_params(g)
            out.sizes[chosen[g]] = out.sizes.get(chosen[g], 0.0) + float(np.linalg.norm(b - a))
            stamp = {"state": mw.STATE, "ax": mw._axis(ifc, g), "z": round(levels.get(ifc.storey_of(g), 0.0), 4), "s": chosen[g]}
            ifc._set_params(ifc.by_guid(g), {mw.STAMP: json.dumps(dict(stamp, **({"b": 1} if g in layer.branches_ else {})), sort_keys=True)})
        for e in ifc.file.by_type(mw.CLASSES[1]):
            if e.GlobalId not in before and e.GlobalId not in layer.skip:
                fittings.append(e.GlobalId)
                ifc._set_params(e, {mw.STAMP: json.dumps({"state": mw.STATE})})
        out.fresh = out.pipes + fittings
        building = mep._building(ifc)
        if building is not None:
            ifc._set_params(building, {LAID: json.dumps(dict(_count(ifc, out.pipes), sign=found.sign), sort_keys=True)})
    out.points, fresh, out.removed = mm.make(doc, SYSTEM, found.there, found.items, found.options, label, build, after, found.read.free, (), changed)
    out.fresh = fresh + out.fresh
    return out


# ---------------------------------------------------------------- as it is

@dataclass
class State:
    """An appliance as it is now."""
    a: Appliance
    kw: float = None
    fed: bool = False                               # the gas gets to it from what gives it
    lost: float = None                              # mbar; None: not known
    cock: str = None


@dataclass
class Report:
    place: dict = field(default_factory=dict)
    options: dict = field(default_factory=dict)
    appliances: list = field(default_factory=list)          # [State]
    sources: list = field(default_factory=list)             # GlobalIds
    meters: list = field(default_factory=list)
    cocks: list = field(default_factory=list)
    pipes: dict = field(default_factory=dict)               # {pipe: gs.Pipe}, its flow and size as they are
    speed: dict = field(default_factory=dict)               # {pipe: m/s}
    lengths: dict = field(default_factory=dict)             # {diameter as it is told: m}
    faults: list = field(default_factory=list)              # [(code, GlobalId, {…})]
    missing: list = field(default_factory=list)
    clear: float = None                                     # m from what gives it to the nearest door or window
    state: str = "none"                                     # "none" | "to_size" | "problems" | "pending"

    @property
    def any(self):
        return bool(self.appliances or self.sources or self.meters or self.cocks or self.lengths)


def report(doc):
    """The gas as it is now, whoever put it, kept until the project changes. Changes nothing."""
    kept = _KEPT.get(doc, "report")
    if kept is not Kept.MISS:
        return kept
    ifc, nodes = doc.ifc, mep.graph(doc).nodes
    out = Report(mep.settings(doc), dict(DEFAULTS, **(mm.kept(doc, SYSTEM).get("o") or {})))
    lists = {gs.BOTTLES: out.sources, gs.BOX: out.sources, gs.METER: out.meters, gs.COCK: out.cocks}
    for o, _e, kind in mm.elements(doc, SYSTEM):
        lists[kind].append(o.id)
    rooms = me.read(doc, None).rooms if any(p.system == "gas" for n in nodes.values() for p in n.ports) else []
    found = appliances(doc, rooms)
    if not found and not any(lists.values()) and not networks(doc):
        return _KEPT.put(doc, out, "report")
    out.missing = missing_of(out.place, {a.kind for a in found}, out.options) if found else []
    loads, gas, pressure = loads_of(found, out.options), out.place["gas_kind"], out.place["gas_pressure"]
    out.appliances = [State(a, loads[a.guid]) for a in found]
    by_guid = {s.a.guid: s for s in out.appliances}
    known = gas and pressure and "odd_kind" not in out.missing
    for source in out.sources:
        if source not in nodes:
            continue
        pipes, ways = flows(nodes, source, loads, gas)
        for g, pipe in pipes.items():
            pipe.size = size_of(ifc, g)
        out.pipes.update(pipes)
        for g, path in ways.items():
            if g not in by_guid:
                continue
            by_guid[g].fed = True
            if known and all(loads.values()) and all(pipes[s].size is not None for s in path):
                by_guid[g].lost = gs.lost(gas, pipes, path, pressure)
                if by_guid[g].lost > gs.LOSS[pressure >= gs.MEDIUM] + 1e-6:
                    out.faults.append(("too_much", g, {"mbar": by_guid[g].lost, "most": gs.LOSS[pressure >= gs.MEDIUM]}))
        if known and all(loads.values()):
            for g, pipe in pipes.items():
                if pipe.size is not None:
                    out.speed[g] = gs.velocity(pipe.flow, gs.PIPES[pipe.size][1], pressure)
                    if out.speed[g] > gs.FASTEST[pressure >= gs.MEDIUM] + 1e-6:
                        out.faults.append(("too_fast", g, {"speed": out.speed[g], "most": gs.FASTEST[pressure >= gs.MEDIUM]}))
    for net, _state in networks(doc):
        for g in net.members:
            if nodes[g].kind == "segment" and len(nodes[g].ports) == 2:
                key = size_of(ifc, g)
                name = "Ø{:.0f}".format(1000.0 * max(ifc._size(ifc.by_guid(g)))) if key is None else "Ø" + gs.PIPES[key][0].rsplit("_", 1)[1]
                out.lengths[name] = out.lengths.get(name, 0.0) + math.dist(nodes[g].ports[0].at, nodes[g].ports[1].at)
    _look(doc, out, rooms, nodes)
    if out.lengths:
        out.state = "to_size" if out.missing else "problems" if any(c in ("too_much", "too_fast", "loose", "unfed") for c, _g, _d in out.faults) else "pending"
    out.faults.sort(key=lambda f: (FAULTS.index(f[0]), str(f[1])))
    return _KEPT.put(doc, out, "report")


FAULTS = ("loose", "unfed", "below", "in_wet", "asleep", "no_air", "no_cock", "cock_height", "keep_out", "near_opening", "weak", "too_much", "too_fast")


def _look(doc, out, rooms, nodes):
    """What of it is not as it should be, as far as the model says."""
    ifc, gas = doc.ifc, gs.GASES.get(out.place["gas_kind"])
    storeys = sorted(((g, float(z)) for g, _n, z in doc.storeys()), key=lambda s: s[1])
    level = dict(storeys)
    street = next((z for _g, z in storeys if z >= -mw.STREET), storeys[0][1] if storeys else 0.0)
    cocks = {g: ifc.gas_params(g)["at"] for g in out.cocks}
    for s in out.appliances:
        a, floor = s.a, level.get(doc.get(s.a.guid).storey, 0.0)
        if a.to is None or a.to not in nodes:
            out.faults.append(("loose", a.guid, {}))
        elif not s.fed:
            out.faults.append(("unfed", a.guid, {}))
        near = [(math.dist((*a.at, a.port[2]), at), g) for g, at in cocks.items() if math.dist(a.at, at[:2]) <= a.width / 2 + gs.COCK_REACH
                and floor - 0.05 <= at[2] <= floor + 3.0]
        if near:
            s.cock = min(near)[1]
            high = float(cocks[s.cock][2]) - floor
            if not gs.COCK_LEAST - 0.005 <= high <= gs.COCK_MOST + 0.005:
                out.faults.append(("cock_height", s.cock, {"m": high}))
        elif s.fed:
            out.faults.append(("no_cock", a.guid, {}))
        if a.room is not None:
            if not a.room.windows and not any(d.outside for d in a.room.doors):
                out.faults.append(("no_air", a.guid, {"room": a.room.name}))
            if a.kind == "gas_water_heater":
                if a.room.use in gs.WET:
                    out.faults.append(("in_wet", a.guid, {"room": a.room.name}))
                elif a.room.use in gs.ASLEEP:
                    out.faults.append(("asleep", a.guid, {"room": a.room.name}))
        if gas is not None and gas.heavy and floor < street - gs.BELOW:
            out.faults.append(("below", a.guid, {}))
        if a.litres and s.kw and s.kw < gs.heater_least(a.litres) - 0.05:
            out.faults.append(("weak", a.guid, {"litres": a.litres, "least": gs.heater_least(a.litres), "kw": s.kw}))
    away = [(r, r.polygon.buffer(-0.02)) for r in rooms if r.use in gs.KEEP_OUT and all(s.a.room is not r for s in out.appliances)]
    for net, _state in networks(doc):
        for g in net.members if away else ():
            if nodes[g].kind == "segment" and len(nodes[g].ports) == 2:
                a, b = (p.at for p in nodes[g].ports)
                middle = Point((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                room = next((r for r, poly in away if poly.contains(middle) and storeys[r.storey][1] - 0.1 <= (a[2] + b[2]) / 2 <= storeys[r.storey][1] + 3.0), None)
                if room is not None:
                    out.faults.append(("keep_out", g, {"room": room.name}))
    for g in out.sources:
        p = ifc.gas_params(g)
        ring, high = gs.footprint_of(p["kind"], p["at"][:2], _way(p["turn"])), float(p["at"][2]) + gs.SIZES[p["kind"]][2]
        gaps = [ring.distance(_hull(o)) for o in doc.objects.values() if getattr(o, "is_bim", False) and o.ifc_class in ("IfcDoor", "IfcWindow")
                and getattr(o, "mesh", None) is not None and len(o.mesh.verts) and o.mesh.bounds()[0][2] < high and o.mesh.bounds()[1][2] > p["at"][2]]
        clear = min(gaps, default=None)
        out.clear = clear if out.clear is None else min(out.clear, clear if clear is not None else out.clear)
        if clear is not None and clear < gs.OFF_OPENING - 0.005:
            out.faults.append(("near_opening", g, {"m": clear}))


# ---------------------------------------------------------------- with the others

def _more(doc, everything):
    """The pipes that go with the pieces when the gas is taken away."""
    out = []
    for net, state in networks(doc):
        if state == "free" or everything and state != "theirs":
            out += [g for g in net.members if state == "free" or mw.stamp_of(doc.ifc, doc.ifc.by_guid(g)) is not None]
    return out


def _tidy(ifc):
    building = mep._building(ifc)
    if building is not None and ifc._params(building).get(LAID):
        ifc._set_params(building, {LAID: ""})


SYSTEM = mm.register(mm.System("gas", STAMP, CLASSES, kind_of, place, lambda doc, options: plan(doc, **options),
                               lambda doc, found, label: apply(doc, found, label)[0], _more, _tidy))
