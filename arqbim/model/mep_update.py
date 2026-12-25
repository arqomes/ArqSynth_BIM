"""(0.728) AutoMEP brought up to date after the project changed (docs/ARQSYNTH_AUTOMEP.md §7-E; the request's §43).

`look` says what is behind — fixtures and appliances moved away from their pipes, networks and electrical points the
building as it is now asks to be otherwise —, `apply` puts it right and touches nothing else:

- a network the program made and may make again: only what changed of it (model/mep_patch);
- one the architect changed or drew on: only the branch of the fixture that moved, to the same network and with the
  diameter it had — when the program made that branch; the architect's own branches only when he asks for it;
- a locked one: nothing, it is told;
- (0.731) the inspection chambers the program put, by the buried pipes as they are after that;
- the electrical points and circuits, when the program made them, with the options they were made with;
- (0.733) what else it put one by one — the telecommunications… (model/mep_made.SYSTEMS) — the same way."""

import json
from dataclasses import dataclass, field

import ifcopenshell.util.element as ue
import numpy as np
from shapely.geometry import LineString, Point

from ..core.mep.graph import GAP
from ..i18n import lang
from ..ifc.edit import EditRefused
from ..ifc.sanitary import fixture_frame
from . import mep
from . import mep_electric as me
from . import mep_made as mm
from . import mep_patch as mp
from . import mep_gas, mep_hvac, mep_pieces, mep_rain, mep_sewer, mep_solar, mep_telecom  # noqa: F401  (the gas's, the rain's, the air's, the sun's, the telecommunications': of mep_made.SYSTEMS)
from . import mep_water as mw

MADE = ("hvac", "telecom", "solar", "gas", "rain", "pieces")                 # (0.733; 0.739: the networks' valves, after the networks) mep_made.SYSTEMS' keys, in the order they are looked at
WHAT = {"all": ("water", "electric", *MADE), "water": ("water", "pieces"), "electric": ("electric",), **{key: (key,) for key in MADE}}
# {a port's system: whose it is} the networks made again whole, by their own system (0.736, 0.741; 0.754: the air conditioning's lines)
WHOLE = {"gas": "gas", "rain": "rain", **{s: "hvac" for s in mep_hvac.ln.SYSTEMS}}
REMADE, BRANCH, MINE, LOCKED, ALONE, OTHER = "remade", "branch", "mine", "locked", "alone", "other"
AT_WALL = ("wc", "basin", "bidet", "urinal")            # fixtures that have a wall behind them
ROUNDS = 3                                              # …times the electrical points and what goes by them are looked at, at the most
OFF_WALL, NEAR_WALL = 0.05, 0.60    # m: from its back to the wall: more than this it is off it; …more than this it has none


@dataclass
class Moved:
    """A connection of a piece of equipment that is no longer where its pipe ends."""
    guid: str
    port: str                           # its port's name
    system: str
    gap: float
    state: str                          # REMADE: its network is made again where it changed | BRANCH: only its branch is |
    #                                     MINE: that branch is the architect's | LOCKED | ALONE: its pipe serves nothing else,
    #                                     there is no network to go back to | OTHER: not water nor drainage


@dataclass
class Found:
    moved: list = field(default_factory=list)           # [Moved]
    joints: int = 0                                     # joints between two pipes whose ends are apart
    water: list = field(default_factory=list)           # [mep_water.Plan] with something to be made
    electric: list = field(default_factory=list)        # [mep_electric.Plan] with something to be made
    made: bool = False                                  # the program made something here, and it is there
    old: bool = False                                   # its electricity is of 0.725–0.726: how it was asked is not known
    off_wall: list = field(default_factory=list)        # fixtures with their wall no longer behind them
    chambers: object = None                             # (0.731) the mep_sewer.Plan of the chambers, with something to be done
    others: list = field(default_factory=list)          # (0.733) [(mep_made.System, its plan)] with something to be made

    @property
    def idle(self):
        return not self.water and not self.electric and not any(m.state == BRANCH for m in self.moved) and self.chambers is None \
            and not self.others


@dataclass
class Made:
    water: list = field(default_factory=list)           # [(mep_water.Plan, mep_water.Made)]
    electric: list = field(default_factory=list)        # [(mep_electric.Plan, mep_electric.Made)]
    branches: list = field(default_factory=list)        # fixtures whose branch was made again
    pipes: list = field(default_factory=list)           # what was made of those
    removed: list = field(default_factory=list)
    failed: list = field(default_factory=list)          # …that found no way: left as they were
    chambers: tuple = ()                                # (0.731) ([made], [removed]) of the inspection chambers
    others: list = field(default_factory=list)          # (0.733) [(mep_made.System, its plan, what was made)]


# ---------------------------------------------------------------- what is behind

def chain(ifc, port):
    """(what goes from an equipment's port to the first tee, the tee), the tee None when it ends at nothing; None: there
    is another piece of equipment at its end."""
    out, other, seen = [], ifc.connected(port), set()
    while other is not None:
        owner = ifc.owner_of(other)
        if owner is None or owner.GlobalId in seen or not (owner.is_a("IfcPipeSegment") or owner.is_a("IfcPipeFitting")):
            return None
        seen.add(owner.GlobalId)
        on = [p for p in ifc.ports_of(owner) if p != other and ifc.connected(p) is not None]
        if len(on) > 1:
            return out, owner.GlobalId
        out.append(owner.GlobalId)
        other = ifc.connected(on[0]) if on else None
    return out, None


def _state(doc, port, joined, states, own, levels):
    ifc, state = doc.ifc, states.get(joined)
    if ifc.port_system(port) in WHOLE:                      # (0.736: its network is made again whole, or it is told)
        return {"free": REMADE, "locked": LOCKED}.get(state, OTHER)
    if ifc.port_system(port) not in mw.SYSTEMS or not ifc.by_guid(joined).is_a("IfcPipeSegment"):
        return OTHER
    if state == "free":
        return REMADE
    if state == "locked":
        return LOCKED
    found = chain(ifc, port)
    if found is None or found[1] is None:
        return ALONE
    for g in found[0]:
        stamp = mw.stamp_of(ifc, ifc.by_guid(g))
        if stamp is None or mw._moved(ifc, g, stamp, levels) and not mw.followed(ifc, g, stamp, levels):
            return BRANCH if own else MINE
    return BRANCH


def moved(doc, own=False):
    """([Moved], how many joints between pipes are apart)."""
    ifc, out, joints = doc.ifc, [], 0
    states = {g: state for members, state in mw.made(doc) for g in members}
    levels = {g: float(z) for g, _n, z in ifc.storeys()}
    for f in mep.graph(doc).findings:
        if f.code != "apart":
            continue
        guid = f.data.get("equipment")
        if guid is None:
            joints += 1
            continue
        for port in ifc.ports(guid):
            other = ifc.connected(port)
            owner = ifc.owner_of(other) if other is not None else None
            if owner is None:
                continue
            gap = float(np.linalg.norm(ifc._placement_si(port)[:3, 3] - ifc._placement_si(other)[:3, 3]))
            if gap > GAP:
                out.append(Moved(guid, port.Name, ifc.port_system(port) or "", gap,
                                 _state(doc, port, owner.GlobalId, states, own, levels)))
    return out, joints


def off_wall(doc):
    """The fixtures that go against a wall and have it no longer there: a little way off, or over them."""
    ifc, out, solid, walls = doc.ifc, [], None, {}
    levels = {g: float(z) for g, _n, z in doc.storeys()}
    for o in doc.objects.values():
        if not getattr(o, "is_bim", False) or o.storey not in levels or ifc.kind_of(o.id) != "fixture":
            continue
        p = ifc.fixture_params(o.id)
        if p["kind"] not in AT_WALL:
            continue
        if o.storey not in walls:
            solid = solid or me._Solid(doc)
            poly = solid.at(levels[o.storey])[0]
            walls[o.storey] = poly.buffer(-0.10) if poly is not None else None      # (they come 10 cm wider)
        poly = walls[o.storey]
        if poly is None or poly.is_empty:
            continue
        back, way = np.asarray(p["back"][:2], float), fixture_frame(p["back"], p["angle"])[:2, 1]
        behind = LineString([tuple(back), tuple(back - way * NEAR_WALL)])
        if poly.buffer(-OFF_WALL / 2).contains(Point(*back)) or poly.distance(Point(*back)) > OFF_WALL and behind.intersects(poly):
            out.append(o.id)
    return out


def _electric_runs(doc):
    """{what: how it was asked (None: not known)} of the electricity the program made."""
    return {what: r.get("o") for what, r in ((me._kept(doc).get("runs") or {}).items()) if what in me.WHAT}


def _electric_plan(doc, what, options):
    found = me.plan(doc, what, options["density"], options["panel"], options["downlight"], options["circuits"],
                    options["conduits"])
    there = found.read
    return found if there.points or there.circuits or there.locked or there.by_hand else None


def look(doc, what="all", own=False):
    """What is behind now. own: the architect's own branches are to be made again too."""
    out = Found()
    if "water" in WHAT[what]:
        out.moved, out.joints = moved(doc, own)
        # (0.736: what is not to be looked at now is not told as done)
        out.moved = [m for m in out.moved if m.system not in WHOLE or WHOLE[m.system] in WHAT[what]]
        out.off_wall = off_wall(doc)
        for each in mw._kept_settings(doc):
            if each in mw.WHAT:
                found = mw.plan(doc, each)
                if found.read.remove:                   # (it all went, or is all the architect's: nothing to go back to)
                    out.made = True
                    if not found.idle:
                        out.water.append(found)
        out.made = out.made or bool(mw.made(doc))
        if out.made:
            boxes = mep_sewer.plan(doc)
            out.chambers = None if boxes.idle else boxes
    if "electric" in WHAT[what]:
        for each, options in _electric_runs(doc).items():
            if options is None:
                out.old = out.made = True
                continue
            found = _electric_plan(doc, each, options)
            if found is not None:
                out.made = True
                if not found.idle and not found.nothing:
                    out.electric.append(found)
    for key in WHAT[what]:
        system = mm.SYSTEMS.get(key)
        options = mm.kept(doc, system).get("o") if system is not None else None
        if options is None:
            continue
        if mm.wanted(doc, system):                          # (all of it deleted: he does not want it)
            out.made, plan = True, system.plan(doc, options)
            if not plan.idle and not plan.nothing:
                out.others.append((system, plan))
    return out


# ---------------------------------------------------------------- one fixture's branch

class Unfit(Exception):
    """A fixture's branch does not go in: it stays as it is."""

    def __init__(self, guid):
        super().__init__(guid)
        self.guid = guid


def net_of(ifc, pipe):
    """The pipes of the network a pipe is in: up to the fixtures and the equipment, not through them."""
    seen, todo, out = {pipe}, [pipe], {pipe}
    while todo:
        for port in ifc.ports_of(ifc.by_guid(todo.pop())):
            other = ifc.connected(port)
            owner = ifc.owner_of(other) if other is not None else None
            if owner is None or owner.GlobalId in seen or not (owner.is_a("IfcPipeSegment") or owner.is_a("IfcPipeFitting")):
                continue
            seen.add(owner.GlobalId)
            todo.append(owner.GlobalId)
            if owner.is_a("IfcPipeSegment"):
                out.add(owner.GlobalId)
    return out


class _Branches(mp.Mender, mw.Sharing):
    """The branches of the fixtures that moved made again, each to the network it was on."""

    def __init__(self, ifc, changed, nets):
        self.ifc, self.language, self.changed = ifc, lang(), changed
        self.nets = nets                                # {(fixture, port's name): the pipes of its network}
        self.was = {}                                   # {(fixture, port's name): (its pipe's spec, whether the program's)}
        self.unit, self.where = {}, {}                  # (0.752) {…: the unit it is in (mep_water.unit_keys)}, {…: where it came in}
        self.made = []

    def became(self, goes, stays):
        for net in self.nets.values():
            if goes in net:
                net.discard(goes)
                net.add(stays)

    def port(self, guid, name):
        return next((p for p in self.ifc.ports(guid) if p.Name == name), None)

    def cut(self, guid, name):
        """A branch taken away, up to the tee it goes to; the pipe it was on closed again."""
        ifc = self.ifc
        found = chain(ifc, self.port(guid, name))
        if found is None or found[1] is None:
            raise Unfit(guid)
        pieces, tee = found
        first = ifc.by_guid(pieces[0]) if pieces else None
        self.was[guid, name] = (mp.spec_of(ue.get_type(first)) if first is not None else None,
                                all(mw.stamp_of(ifc, ifc.by_guid(g)) is not None for g in pieces))
        centre = ifc._placement_si(ifc.by_guid(tee))[:3, 3].copy()
        self.unit[guid, name] = next((s["u"] for s in (mw.stamp_of(ifc, ifc.by_guid(g)) for g in pieces) if s and s.get("u") and s.get("b")), None)
        self.where[guid, name] = centre
        sides = {n: side for n, side in self.sides(tee).items() if side[0] not in pieces}
        ifc.remove(pieces + [tee])
        for net in self.nets.values():
            net.difference_update(pieces)
        if "1" in sides and "2" in sides:
            self.heal(sides["1"][0], sides["2"][0])
        elif len(sides) == 2:                           # (what went was the end of the pipe: it turns there now)
            (a, a_end), (b, b_end) = sides.values()
            if a_end == b_end:                          # (0.752: both start there, or both end: one is taken from its other end)
                if ifc.is_drain(a):
                    raise Unfit(guid)                   # (a drain runs down to it, or away from it)
                ifc.turn_segment(b)
                self.touch(b)
                b_end = not a_end
            for g, at_end in ((a, a_end), (b, b_end)):
                self.stretch(g, **{"end" if at_end else "start": centre})
            self.even(a, b)
            system = ifc.system_of(a if a_end else b)
            made = ifc.join_run(*((a, b) if a_end else (b, a)), self.language)
            if made and system:
                ifc.set_system(made, system, self.language)
            theirs = [mw.stamp_of(ifc, ifc.by_guid(g)) for g in (a, b)]     # (0.752: what they turn by is of the branch there still is)
            if made and all(theirs):
                like = next((s for s in theirs if s.get("b")), theirs[0])
                self.stamp(made, True, bool(like.get("b")), like.get("u"))

    def join(self, guid, names):
        """The free connections of a fixture joined to the networks they were on."""
        ifc, only, split = self.ifc, set(), {}
        for name in names:
            only |= {g for g in self.nets[guid, name] if ifc.by_guid(g) is not None}
        before = {e.GlobalId for c in mw.CLASSES for e in ifc.file.by_type(c)}
        # (0.752: as the networks were laid — to the pipes the rooms are fed by and the stacks, where it was on its stack; or to another
        # drain on its way there; or lower on the stack; to any pipe there is, only when that is all there is)
        own, aims = {g for g in only if (mw.stamp_of(ifc, ifc.by_guid(g)) or {}).get("b")}, {n: self.where[guid, n] for n in names}
        trunk = only - own
        self._connect(guid, trunk, split, 0.0, aims)
        for name in self.free(guid, names):
            system, home, at = ifc.port_system(self.port(guid, name)), ifc.storey_of(guid), aims[name]
            pool = {g: ifc.system_of(g) for g in own if ifc.by_guid(g) is not None and ifc.storey_of(g) == home} if system in mw.pl.DRAINS else {}
            if pool:
                self.share(guid, [system], pool, split, at)
        if self.free(guid, names):
            self._connect(guid, trunk, split, mw.LOWER, aims)
        if self.free(guid, names):
            self._connect(guid, {g for g in only | trunk if ifc.by_guid(g) is not None}, split, mw.LOWER, aims)
        if self.free(guid, names):
            raise Unfit(guid)
        new = {e.GlobalId for c in mw.CLASSES for e in ifc.file.by_type(c)} - before
        for rest, main in split.items():                # (the piece a tee split off a pipe is that pipe's)
            for net in self.nets.values():
                if main in net:
                    net.add(rest)
            stamp = mw.stamp_of(ifc, ifc.by_guid(main))
            if stamp is not None:
                ifc._set_params(ifc.by_guid(rest), {mw.STAMP: json.dumps(stamp, sort_keys=True)})
        for name in names:
            spec, ours = self.was[guid, name]
            pieces, tee = chain(ifc, self.port(guid, name)) or ([], None)
            pipes = [g for g in pieces if ifc.by_guid(g).is_a("IfcPipeSegment")]
            if spec is not None:
                other = [g for g in pipes if mp.spec_of(ue.get_type(ifc.by_guid(g))) is not spec]
                if other:
                    self.retype(other, spec)
            self.stamp(pieces + [tee], ours, True, self.unit.get((guid, name)))
            self.nets[guid, name] |= set(pipes)
        self.made += sorted(new)
        for g in new:
            for port in ifc.ports(g):
                other = ifc.connected(port)
                if other is not None and float(np.linalg.norm(
                        ifc._placement_si(port)[:3, 3] - ifc._placement_si(other)[:3, 3])) > mp.OFF:
                    raise Unfit(guid)

    def _connect(self, guid, only, split, drop, aims):
        if only:
            self.ifc.connect_fixture(guid, self.language, self.changed, only, split, drop, aims)

    def free(self, guid, names):
        """Of these connections of a fixture, those joined to nothing."""
        return [name for name in names if self.ifc.connected(self.port(guid, name)) is None]

    def stamp(self, guids, ours, branch=False, unit=None):
        ifc = self.ifc
        levels = {g: float(z) for g, _n, z in ifc.storeys()}
        for g in guids:
            e = ifc.by_guid(g) if g else None
            if e is None or not ours:
                continue
            stamp = {"state": mw.STATE}
            if e.is_a("IfcPipeSegment"):
                stamp.update({"ax": mw._axis(ifc, g), "z": round(levels.get(ifc.storey_of(g), 0.0), 4)}, **(
                    {"b": 1} if branch else {}), **({"u": unit} if unit else {}))
            ifc._set_params(e, {mw.STAMP: json.dumps(stamp, sort_keys=True)})


def mend(doc, these, label):
    """The branches of these Moved made again in one undo step. (fixtures done, pieces made, removed, fixtures left as
    they were: their branch does not go in)."""
    from .document import IfcCommand
    left, failed = {}, []
    for m in these:
        left.setdefault(m.guid, []).append(m.port)
    while left:
        nets = {}
        for guid, names in left.items():
            for port in doc.ifc.ports(guid):
                if port.Name in names:
                    nets[guid, port.Name] = net_of(doc.ifc, doc.ifc.owner_of(doc.ifc.connected(port)).GlobalId)
        cmd, made, at = IfcCommand(label, None, changed=[], plan=False, rooms=False), [], [None]
        there = {o.id for o in doc.objects.values() if getattr(o, "is_bim", False) and o.ifc_class in mw.CLASSES}

        def action(ifc):
            work = _Branches(ifc, cmd.changed, nets)
            for guid, names in left.items():
                at[0] = guid
                for name in names:
                    work.cut(guid, name)
            for guid, names in left.items():
                at[0] = guid
                work.join(guid, names)
            mw._name_apart(ifc, there)
            made.extend(work.made)
        cmd.action = action
        try:
            doc.execute(cmd)
        except (Unfit, mp.NoRoom, EditRefused) as exc:  # (nothing of it stays: again, without this one)
            guid = getattr(exc, "guid", None) or at[0]
            failed.append(guid)
            del left[guid]
            continue
        return list(left), [g for g in made if doc.get(g) is not None], [g for g in there if doc.get(g) is None], failed
    return [], [], [], failed


# ---------------------------------------------------------------- putting it right

def apply(doc, found, what="all", own=False, label=""):
    """What `look` found put right (inside a command: one undo step). Returns Made."""
    out = Made()
    for k, plan in enumerate(found.water):
        if k:                                           # (the first may have changed what this one read)
            plan = mw.plan(doc, plan.what)
        if not plan.idle:
            out.water.append((plan, mw.apply(doc, plan, {}, label)))
    if "water" in WHAT[what]:
        now = moved(doc, own)[0] if out.water else found.moved
        these = [m for m in now if m.state == BRANCH]
        if these:
            out.branches, out.pipes, out.removed, out.failed = mend(doc, these, label)
        if out.water or out.branches or found.chambers is not None:
            _plan, made, gone = mep_sewer.follow(doc, label)
            out.chambers = (made, gone) if made or gone else ()
    _points(doc, found, what, out, label)
    return out


def _points(doc, found, what, out, label):
    """(0.733) The electrical points, then what goes by them — a cabinet by its board, an outlet by its cabinet —, until nothing
    changes any more."""
    electric = [(plan.what, plan.options) for plan in found.electric]
    others, ready = [system.key for system, _plan in found.others], not (out.water or out.branches)
    if not ready and "pieces" not in others:                # (0.739: on the pipes just made)
        others.append("pieces")
    for turn in range(ROUNDS):
        done = False
        for k, (each, options) in enumerate(electric):
            plan = found.electric[k] if ready and not turn and not k else _electric_plan(doc, each, options)
            if plan is not None and not plan.idle and not plan.nothing:
                out.electric.append((plan, me.apply(doc, plan, label)))
                done = True
        if done:
            others = [key for key in WHAT[what] if key in mm.SYSTEMS]
        electric = []
        for key in others:
            got = mm.follow(doc, key, label)
            if got is not None:
                out.others.append((mm.SYSTEMS[key], *got))
                electric = [x for x in _electric_runs(doc).items() if x[1] is not None] if "electric" in WHAT[what] else []
        others = []
        if not electric:
            # (0.754: the air conditioning's lines go round what was made after them)
            if "hvac" in WHAT[what] and any(s.key != "hvac" for s, *_rest in out.others) and mm.kept(doc, mm.SYSTEMS["hvac"]).get("o", {}).get("lines"):
                got = mm.follow(doc, "hvac", label)
                if got is not None:
                    out.others.append((mm.SYSTEMS["hvac"], *got))
            return


def settle(doc, label):
    """(0.734) What goes by a thing just made — the circuits of the units, the cabinets by the boards — brought up to date in the same
    undo step (inside a command), when the program made it. Returns Made."""
    out, found = Made(), Found()
    for each, options in _electric_runs(doc).items():
        plan = _electric_plan(doc, each, options) if options is not None else None
        if plan is not None and not plan.idle and not plan.nothing:
            found.electric.append(plan)
    if found.electric:
        _points(doc, found, "all", out, label)
    return out


def left_behind(doc, ids):
    """Of these elements, the equipment a water, drainage or gas pipe (0.754: or one of the air conditioning's) no longer reaches (their own connections looked at alone)."""
    ifc, out = doc.ifc, []
    for g in sorted(ids):
        o, e = doc.get(g), ifc.by_guid(g) if doc.get(g) is not None and getattr(doc.get(g), "is_bim", False) else None
        if o is None or e is None or not e.is_a("IfcDistributionElement") or e.is_a("IfcPipeSegment") or e.is_a("IfcPipeFitting"):
            continue
        for port in ifc.ports(g):
            other = ifc.connected(port)
            if other is not None and ifc.port_system(port) in (*mw.SYSTEMS, *WHOLE) and float(np.linalg.norm(
                    ifc._placement_si(port)[:3, 3] - ifc._placement_si(other)[:3, 3])) > GAP:
                out.append(g)
                break
    return out


def behind(doc):
    """How many pieces of equipment are away from their pipes (quick: for the panels)."""
    return len({f.data["equipment"] for f in mep.graph(doc).findings if f.code == "apart" and f.data.get("equipment")})


def far(these):
    """{fixture: how far (m) it is from its pipes} of [Moved]."""
    out = {}
    for m in these:
        out[m.guid] = max(out.get(m.guid, 0.0), m.gap)
    return out
