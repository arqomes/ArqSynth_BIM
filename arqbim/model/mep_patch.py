"""(0.728) AutoMEP's networks made again only where they changed (docs/ARQSYNTH_AUTOMEP.md §7-E; the request's §43).

A network is made of units (model/mep_water.unit_keys). `difference` says which of those of a new plan are there already,
the same; `Patch` takes the others' pipes away and lays the new ones among those that stay:

- a tee whose branch went is closed: the two pieces of the pipe it was on are one again;
- a pipe that stays and was joined to one that went gets its end back where the plan has it, and is joined to the new one;
- a room's pipe cut at its last tee is given its end back when something new leaves it past there.

What stays keeps its GlobalId, its diameter and all that was written on it — but for a pipe that now turns into a thicker
one: a bend is of one size, the thicker; sizing the network puts it right. Whatever does not fit raises NoRoom: the
transaction is thrown away and the caller makes the whole network again, as it always did."""

import math
from dataclasses import dataclass, field

import ifcopenshell.api as api
import ifcopenshell.util.element as ue
import numpy as np

from ..ifc import catalog
from ..ifc.services import IN_LINE_DEG
from . import mep_water as mw

OFF = 0.002                         # m: a pipe's end is on its line, two joined ends are in one place, this near


class NoRoom(Exception):
    """The new pipes do not go in among those that stay."""


@dataclass
class Difference:
    gone: set = field(default_factory=set)              # pipes to be taken away
    unended: list = field(default_factory=list)         # …and fittings with an end that already joins nothing
    fresh: set = field(default_factory=set)             # units to be made
    kept: dict = field(default_factory=dict)            # {unit: [(pipe, whether a fixture's branch)]}


def difference(found):
    """What of a plan is not there yet, and what is there and no longer in it: a Difference, or None when nothing of what
    is there can stay (or it was made before there were units)."""
    there, keys = found.there, found.keys
    if not there or len(set(keys.values())) != len(keys):
        return None
    kept = {unit: there[key] for unit, key in keys.items() if key in there}
    for unit in [u for u in kept if u[0] == "drain" and ("stack", u[1]) not in kept]:
        del kept[unit]                                  # (a stack made again: its branches with it)
    if not kept:
        return None
    stay = {g for pipes in kept.values() for g, _branch in pipes}
    return Difference(set(found.read.pipes) - stay, list(found.read.unended), set(keys) - set(kept), kept)


def spec_of(type_):
    """The catalogue's own spec of an IFC type, or None: another program's."""
    return next((s for s in catalog.BY_KEY.values() if type_ is not None and type_.Name in (s.name_pt, s.name_en)), None)


class Mender:
    """Pipes that stay made good where others were taken from them. The class it is part of has `ifc`, `language` and
    `changed` (the pipes that are given another shape)."""

    def touch(self, guid):
        if guid not in self.changed:
            self.changed.append(guid)

    def stretch(self, guid, start=None, end=None):
        """A pipe given another start or end on its own line."""
        a, b, _z = self.ifc.segment_params(guid)
        start, end = (a if start is None else np.asarray(start, float)), (b if end is None else np.asarray(end, float))
        way = (b - a) / float(np.linalg.norm(b - a))
        for p in (start, end):
            if float(np.linalg.norm(p - a - way * float(np.dot(p - a, way)))) > OFF:
                raise NoRoom("line")
        if float(np.dot(end - start, way)) < 0.01:
            raise NoRoom("length")
        if float(np.linalg.norm(start - a)) > 1e-9:
            element = self.ifc.by_guid(guid)
            matrix = self.ifc._placement_si(element)
            matrix[:3, 3] = start
            self.ifc._place(element, matrix)
        self.ifc._set_length(guid, float(np.linalg.norm(end - start)))
        self.touch(guid)

    def sides(self, fitting):
        """{port's name: (the pipe joined there, whether by its end)} of a fitting."""
        ifc, out = self.ifc, {}
        for port in ifc.ports(fitting):
            other = ifc.connected(port)
            owner = ifc.owner_of(other) if other is not None else None
            if owner is not None and owner.is_a("IfcPipeSegment"):
                ends = ifc.ports(owner.GlobalId)
                out[port.Name] = (owner.GlobalId, len(ends) == 2 and ends[1] == other)
        return out

    def became(self, goes, stays):
        """Two pieces are one: this one goes, that one is both."""

    def heal(self, first, second):
        """Two pieces of one pipe, the second going on from the first, one again: the thicker one stays."""
        ifc = self.ifc
        (a, _b, _z), (_c, d, _w) = ifc.segment_params(first), ifc.segment_params(second)
        whole = max(ifc._size(ifc.by_guid(first))) >= max(ifc._size(ifc.by_guid(second))) - 1e-6
        stays, goes, end = (first, second, 1) if whole else (second, first, 0)
        port = ifc.ports(goes)[end]
        beyond = ifc.connected(port)
        if beyond is not None:
            api.system.disconnect_port(ifc.file, port=port)
        self.became(goes, stays)
        ifc.remove([goes])
        if goes in self.changed:
            self.changed.remove(goes)
        self.stretch(stays, **({"end": d} if whole else {"start": a}))
        if beyond is not None:
            mine = ifc.ports(stays)[end]
            ifc._connect(*((mine, beyond) if whole else (beyond, mine)))

    def even(self, first, second):
        """Two pipes about to be joined given the same type, the thicker one's: a bend is of one size."""
        ifc = self.ifc
        types = [ue.get_type(ifc.by_guid(g)) for g in (first, second)]
        if types[0] == types[1]:
            return
        size = [max(ifc._size(ifc.by_guid(g))) for g in (first, second)]
        thin, type_ = (second, types[0]) if size[0] >= size[1] else (first, types[1])
        spec = spec_of(type_)
        if spec is None:
            raise NoRoom("type")
        self.retype([thin], spec)

    def retype(self, pipes, spec):
        """These pipes given this type, and their fittings made to fit it."""
        ifc = self.ifc
        for g in pipes:
            ifc.set_element_type(g, spec, self.language)
            self.touch(g)
        for fitting in ifc.fittings_of(list(pipes)):
            ifc.refit_fitting(fitting, self.language, self.changed)
            self.touch(fitting)


class Patch(Mender, mw._Maker):
    """The units of a Difference made among those that stay, in one transaction."""

    def __init__(self, ifc, found, language, changed, change):
        super().__init__(ifc, found, language, changed)
        self.change, self.mended = change, set()        # mended: the stacks something was done to
        for unit, pipes in change.kept.items():
            own = {g for g, branch in pipes if not branch}
            if unit[0] == "run":
                self.groups[unit[1]] = own
            elif unit[0] == "stack":
                self.stacks[unit[1]] = own
        self.mended |= {unit[1] for unit in change.fresh if unit[0] in ("stack", "drain")}
        self.untrim()
        self.cut(change.gone, change.unended)

    # ------------------------------------------------------------ the pipes that stay

    def cut(self, gone, unended=()):
        """These pipes taken away, with the fittings on them; what they were joined to and stays made good."""
        ifc = self.ifc
        elbows = set(ifc.elbows_by(sorted(gone))) - set(gone)      # (0.737: half an elbow is none: it goes with the pipe)
        for group in list(self.groups.values()) + list(self.stacks.values()):
            group -= elbows
        gone = set(gone) | elbows
        for fitting in dict.fromkeys(ifc.fittings_of(sorted(gone)) + list(unended)):
            sides = {name: side for name, side in self.sides(fitting).items() if side[0] not in gone}
            ifc.remove([fitting])
            if "1" in sides and "2" in sides and (sides["1"][1] or sides["2"][1]):
                self.heal(sides["1"][0], sides["2"][0])
            else:                                       # (0.747: two that both start there, one up and one down, are not one pipe)
                for guid, at_end in sides.values():
                    self.stretch(guid, **{"end" if at_end else "start": self.place(guid, at_end)})
        ifc.remove(sorted(gone))

    def became(self, goes, stays):
        self.mended |= {k for k, group in self.stacks.items() if goes in group}
        for group in list(self.groups.values()) + list(self.stacks.values()):
            if goes in group:
                group.discard(goes)
                group.add(stays)
        self.found.read_own.discard(goes)               # (the architect's pipe, in two for a tee of ours: whole again)

    def place(self, guid, at_end):
        """Where the plan has the end (or start) of a pipe that stays."""
        run = next((i for i, group in self.groups.items() if guid in group and not isinstance(i, tuple)), None)
        if run is not None:
            return self.found.layout.runs[run].points[-1 if at_end else 0]
        k = next((k for k, group in self.stacks.items() if guid in group), None)
        if k is None:
            raise NoRoom("place")
        _system, top, foot = mw._stack_ends(self.found, k)
        return (*self.found.layout.stacks[k].at, foot if at_end else top)

    def untrim(self):
        """The rooms' pipes that stay, cut at their last tee (mw._Maker.trim), given their end back where something new
        leaves them past there."""
        runs = self.found.layout.runs
        for unit in sorted(u for u in self.change.fresh if u[0] == "run"):
            start = runs[unit[1]].start
            if start[0] not in ("join", "tee", "fork", "head") or start[1] not in self.groups or isinstance(start[1], tuple) \
                    or runs[start[1]].kind != "main":
                continue
            if start[0] != "tee" or self.on(self.groups[start[1]], runs[unit[1]].points[0]) is None:
                self.whole_again(start[1], start[0] == "head")
            points = runs[start[1]].points              # (0.748: the pipe the hot water begins in is cut at both its ends)
            if start[0] == "tee" and runs[start[1]].start[0] == "open" and self.on(self.groups[start[1]], runs[unit[1]].points[0]) is None \
                    and math.dist(runs[unit[1]].points[0], points[0]) < math.dist(runs[unit[1]].points[0], points[-1]):
                self.whole_again(start[1], True)

    def whole_again(self, index, head=False):
        """The end — head (0.748): the start — of a run given back to it."""
        ifc, run, end = self.ifc, self.found.layout.runs[index], self.first(index) if head else self.last(index)
        if end is None:
            raise NoRoom("end")
        a, b, _z = ifc.segment_params(end)
        point, side = np.asarray(run.points[0 if head else -1], float), 0 if head else 1
        if self.is_open(end, side):
            if float(np.linalg.norm((a if head else b) - point)) > OFF:
                self.stretch(end, **{"start" if head else "end": point})
            return
        bend = ifc.owner_of(ifc.connected(ifc.ports(end)[side]))
        if not bend.is_a("IfcPipeFitting"):
            return                                      # (0.748: another goes straight on from there)
        sides = self.sides(bend.GlobalId)
        others = [one for one in sides.values() if one[0] != end]
        if len(sides) != 2 or len(others) != 1:
            return                                      # (its end is on a tee: nothing was cut there)
        branch, at_end = others[0]
        c, d, _z = ifc.segment_params(branch)
        corner = _meet(a, b, c, d)
        if corner is not None and float(np.linalg.norm(corner - point)) < 0.02:
            return                                      # (it turns there because the plan does)
        if corner is None or at_end != head:            # (what fed the cut start of a run was turned to end there: _Maker.bend_end)
            raise NoRoom("corner")
        ifc.remove([bend.GlobalId])
        self.stretch(end, **{"start" if head else "end": point})
        self.stretch(branch, **{"end" if head else "start": corner})
        if head:
            ifc.turn_segment(branch)
        if not self.tee(self.groups[index], corner, branch, run.system):
            raise NoRoom("tee")

    # ------------------------------------------------------------ the new ones among them

    def join_ends(self, first, second, system):
        if first is None or second is None:
            raise NoRoom("join")
        self.even(first, second)
        ways = [(lambda a, b, _z: (b - a) / float(np.linalg.norm(b - a)))(*self.ifc.segment_params(g)) for g in (first, second)]
        turn = math.degrees(math.acos(float(np.clip(np.dot(*ways), -1.0, 1.0))))
        made = super().join_ends(first, second, system)
        if not made and turn >= IN_LINE_DEG:
            raise NoRoom("bend")
        self.touch(first)
        self.touch(second)
        return made

    def tee(self, group, point, branch, system):
        main = self.on(group, point)
        if not super().tee(group, point, branch, system):
            raise NoRoom("tee")
        self.touch(main)
        self.touch(branch)
        return True

    def fork(self, main, up, down, system):
        if main is None or up is None or down is None:
            raise NoRoom("fork")
        ifc = self.ifc
        if not self.is_open(main, 1):                   # (one of the two was there: it left by a bend, or went on in line)
            joint = ifc.owner_of(ifc.connected(ifc.ports(main)[1]))
            sides = self.sides(joint.GlobalId) if joint.is_a("IfcPipeFitting") else {}
            if len(sides) != 2 or {guid for guid, _end in sides.values()} not in ({main, up}, {main, down}):
                raise NoRoom("fork")
            ifc.remove([joint.GlobalId])
            for guid, at_end in sides.values():
                self.stretch(guid, **{"end" if at_end else "start": self.place(guid, at_end)})
        if not super().fork(main, up, down, system):
            raise NoRoom("fork")
        for guid in (main, up, down):
            self.touch(guid)
        return True

    def join(self, guid, groups, systems, place=None):
        ifc = self.ifc
        if any(ifc.connected(p) is None and ifc.port_system(p) in systems for p in ifc.ports(guid)):
            super().join(guid, groups, systems, place)

    def by_storey(self):
        every = self.stacks
        self.stacks = {k: group for k, group in every.items() if k in self.mended}
        super().by_storey()
        for k, group in self.stacks.items():
            for g in group:
                self.touch(g)
        self.stacks = every

    def bend_end(self, group, point, system):
        before = {g: self.ifc.segment_params(g) for g in group}
        super().bend_end(group, point, system)
        for g in group & set(before):
            if any(float(np.linalg.norm(x - y)) > 1e-6 for x, y in zip(self.ifc.segment_params(g)[:2], before[g][:2])):
                self.touch(g)

    def check(self):
        """NoRoom unless every pipe is joined as the plan has it and every joint has its two ends in one place."""
        ifc, layout = self.ifc, self.found.layout
        if self.loose or any((guid, system) not in self.found.read.free for guid, _name, system in self.unjoined):
            raise NoRoom("unjoined")                    # (what was not joined before either: told, as ever)
        for index, run in enumerate(layout.runs):
            if (run.kind == "collector" or run.start[0] != "open") and self.is_open(self.first(index), 0) \
                    or (run.into is not None or run.to is not None) and self.is_open(self.last(index), 1):
                raise NoRoom("open")
        for guid in {e.GlobalId for e in ifc.file.by_type("IfcPipeSegment")} & (
                set(self.changed) | {g for group in list(self.groups.values()) + list(self.stacks.values()) for g in group}):
            for port in ifc.ports(guid):
                other = ifc.connected(port)
                if other is not None and float(np.linalg.norm(
                        ifc._placement_si(port)[:3, 3] - ifc._placement_si(other)[:3, 3])) > OFF:
                    raise NoRoom("apart")


def _meet(a, b, c, d):
    """Where the line a → b passes nearest the line c → d (3D), or None when they do not cross."""
    u, v = (b - a) / float(np.linalg.norm(b - a)), (d - c) / float(np.linalg.norm(d - c))
    k = float(np.dot(u, v))
    if abs(k) > 0.999:
        return None
    w = c - a
    along = (float(np.dot(w, u)) - k * float(np.dot(w, v))) / (1.0 - k * k)
    back = (k * float(np.dot(w, u)) - float(np.dot(w, v))) / (1.0 - k * k)
    p, q = a + u * along, c + v * back
    return p if float(np.linalg.norm(p - q)) < 2 * OFF else None
