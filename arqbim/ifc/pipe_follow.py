"""(0.750) Pipes, ducts and conduits moved by hand, what is joined to them going along — mixed into IfcModel (core/pipe_moves.py;
docs/ARQSYNTH_AUTOMEP.md §7-U).

`follow_move` / `follow_stretch` work out what becomes of the network, changing nothing: a Follow, whose `changed` says which elements it
touches. `apply_follow` does it. The fittings keep their angles, so they only move; where a pipe that ends on a fixture or a piece of
equipment would have to shift, a short piece across is put in, with a bend at each end — a drain's with its two bends of 45° at each. Where
a pipe turned, or a short piece was put the other way round, what joins it is made again."""

from dataclasses import dataclass

import ifcopenshell.api as api
import ifcopenshell.util.element as ue
import numpy as np

from ..core import pipe_moves as pm
from . import catalog
from .pieces import ALONG, PIPE
from ..core import classify
from .services import COLLAR, FITTING, GENTLE_DEG, IN_LINE_DEG, LEAST_STRAIGHT, SHORT, TIGHT, elbow_takes

MARGIN = 0.005                      # m: over the least an elbow needs
SLANT = 0.9998                      # (cosine of about 1°) a pipe further than this from the way of the outlet it is on came to it at a slant
FALL = 0.01                         # the least fall of a drain's jog: TO CONFIRM (the same 1 % the networks are laid by)
APART = 1e-3                        # m: two joined ends further than this are apart


class _Net:
    """The network as core/pipe_moves reads it, each part looked at once, when it is asked for."""

    def __init__(self, ifc, moved):
        self.ifc, self.moved, self._lines, self._joints = ifc, moved, {}, {}
        self.made = {}                                  # what is made as the others follow: {it: the pipe it goes with}

    def is_line(self, guid):
        return self.ifc.kind_of(guid) in FITTING and not self.ifc.is_elbow(guid)

    def line(self, guid):
        if guid not in self._lines:
            self._lines[guid] = self.ifc.segment_params(guid)[:2]
        return self._lines[guid]

    def joint(self, guid, side):
        if (guid, side) not in self._joints:
            ports = self.ifc.ports(guid)
            other = self.ifc.connected(ports[side]) if len(ports) == 2 else None
            if other is None:
                self._joints[guid, side] = None
            else:
                self._gather(self.ifc.owner_of(other), other, pm.Joint([(guid, side)]))
        return self._joints[guid, side]

    def joint_of(self, guid):
        """The joint a fitting — or the piece of an elbow — is in."""
        return next((j for j in self._joints.values() if j is not None and guid in j.items), None) \
            or self._gather(self.ifc.by_guid(guid), None, pm.Joint([]))

    def _gather(self, owner, came, joint):
        ifc, todo = self.ifc, [(owner, came)]
        while todo:
            owner, came = todo.pop()
            if owner is None:
                continue
            g = owner.GlobalId
            if self.is_line(g):
                ports = ifc.ports(g)
                if len(ports) == 2 and (g, ports.index(came)) not in joint.arms:
                    joint.arms.append((g, ports.index(came)))
            elif ifc.kind_of(g) == "fitting" or ifc.kind_of(g) in FITTING:
                if g in joint.items:
                    continue
                joint.items.append(g)
                for port in ifc.ports(g):
                    other = ifc.connected(port) if port != came else None
                    if other is not None:
                        todo.append((ifc.owner_of(other), other))
            else:
                joint.held = g
        joint.move = next((self.moved[g] for g in [*joint.items, joint.held] if g in self.moved), None)
        joint.turns = len(joint.arms) == 2 and all(ue.get_predefined_type(ifc.by_guid(g)) == "BEND" or ifc.kind_of(g) in FITTING for g in joint.items)
        for arm in joint.arms:
            self._joints[arm] = joint
        return joint

    def tee(self, guid, side):
        """The tee a pipe is the branch of, at that end, or None."""
        ports = self.ifc.ports(guid)
        other = self.ifc.connected(ports[side]) if len(ports) == 2 else None
        e = self.ifc.owner_of(other) if other is not None else None
        return e.GlobalId if e is not None and self.ifc.kind_of(e.GlobalId) == "fitting" and other.Name == "3" \
            and ue.get_predefined_type(e) == "JUNCTION" else None

    def centre(self, joint):
        """Where the axes of a tee meet; None: the joint is not one tee and no more."""
        if len(joint.items) != 1 or len(joint.arms) != 3 or ue.get_predefined_type(self.ifc.by_guid(joint.items[0])) != "JUNCTION":
            return None
        return self.ifc._placement_si(self.ifc.by_guid(joint.items[0]))[:3, 3].copy()

    def pivot(self, guid, side):
        joint = self.joint(guid, side)
        if joint is None:
            return None
        if joint.held is not None:                      # (at a slant to the outlet it is on: it may be at another)
            other, ends = self.ifc.connected(self.ifc.ports(guid)[side]), self.line(guid)
            way = self.ifc._placement_si(other)[:3, 2]
            straight = abs(float(np.dot(pm.unit(way), pm.unit(ends[1] - ends[0])))) > SLANT
            return None if joint.items or straight else np.array(ends[side], float)
        tee = self.tee(guid, side)
        if tee is not None:
            return self.ifc._placement_si(self.ifc.by_guid(tee))[:3, 3].copy()
        if not joint.turns or not joint.items:
            return None
        return pm._Solver(self, {}).corner(joint)

    # ------------------------------------------------------------ room

    def size(self, guid):
        return max(self.ifc._size(self.ifc.by_guid(guid)))

    def jog(self, guid):
        d = self.size(guid)
        if self.ifc.is_drain(guid):
            takes = elbow_takes(d, radius=TIGHT * d, piece=LEAST_STRAIGHT) + MARGIN
            return 2 * takes + SHORT, takes + SHORT
        return d + SHORT, d + SHORT                     # (a bend's radius: a diameter; half of one where there is no more room)

    def corners(self, guid):
        """How far apart the corners at a pipe's two ends have to be for it to be made again between them."""
        d, out = self.size(guid), SHORT + MARGIN / 5
        for side in (0, 1):
            mains = [p for p, _s in self.joint(guid, side).arms if p != guid] if self.tee(guid, side) is not None else []
            out += max(self.size(p) for p in mains) / 2 + COLLAR if mains else d / 2
        return out

    def falls(self, guid):
        return FALL if self.ifc.is_drain(guid) else 0.0

    def drains_to(self, joint):
        """Into a chamber or a tank by the lower end of a pipe; out of it by the higher one, as out of a fixture."""
        if joint is None or joint.held is None or not joint.arms:
            return False
        pipe, side = joint.arms[0]
        ends = self.line(pipe)
        return float(ends[side][2]) < float(ends[1 - side][2]) - pm.EPS


@dataclass
class Follow:
    net: _Net
    moves: pm.Moves

    @property
    def changed(self):
        """The elements there are that it touches."""
        out = list(self.moves.ends)
        for joint, _w in self.moves.joints:
            out += joint.items
        for joint, _w, _corner in self.moves.remade:        # (a tee made again: the pipes in line end elsewhere)
            out += [*joint.items, *(p for p, _s in joint.arms)]
        for jog in self.moves.jogs:
            out += [jog.stays, jog.goes, *(jog.joint.items if jog.joint is not None else ())]
        return list(dict.fromkeys(out))


@dataclass
class _Tee:
    guid: str
    branch: str
    side: int                                           # the branch's end that is on it
    at: np.ndarray                                      # where the axes meet
    way: np.ndarray                                     # along the pipe it is on, from its first port to its second
    beside: list                                        # what those two are joined to
    flows: list


class PipeFollowMixin:
    def is_run(self, guid):
        """Whether an element is a pipe, a duct, a conduit or a fitting between them, made by this program."""
        return self.kind_of(guid) in FITTING or self.kind_of(guid) == "fitting"

    def follow_move(self, moved):
        """What becomes of the networks when these elements — {GlobalId: (3,), metres} — are moved: a Follow. What is not a pipe or
        a fitting among them says only that it goes too. Raises core.pipe_moves.Stuck."""
        net = _Net(self, {g: np.asarray(v, float) for g, v in moved.items()})
        lines, joints = {}, []
        for g, v in net.moved.items():
            if not self.is_run(g):
                continue
            if net.is_line(g):
                lines[g] = v
            else:
                joint = net.joint_of(g)
                if joint not in joints:
                    joints.append(joint)
        return Follow(net, pm.solve(net, lines, joints))

    def follow_stretch(self, guid, by):
        """What becomes of its network when a pipe is made this much longer: at its end — or, that being on something that stays, at
        its start."""
        net = _Net(self, {})
        far = net.joint(guid, 1)
        side = 0 if far is not None and far.held is not None else 1
        return Follow(net, pm.stretch(net, guid, side, by))

    def apply_follow(self, follow, lang="pt"):
        """Does what follow_move / follow_stretch worked out."""
        moves, net = follow.moves, follow.net
        standing = self._standing_on(moves.ends)
        stubs = {}
        branches = [next((arm for arm in joint.arms if net.tee(*arm) is not None), None) for joint, _w, corner in moves.remade if corner is None]
        tees = [self._take_tee(net, *arm) for arm in branches if arm is not None]
        for joint, _w, corner in moves.remade:
            if corner is not None:
                self.remove(joint.items)
        for jog in moves.jogs:
            if jog.split:
                stubs[id(jog)] = self._stub(net, jog, lang)
            elif jog.joint.items:
                self.remove(jog.joint.items)
            else:
                api.system.disconnect_port(self.file, port=self.ports(jog.stays)[jog.side])
        for g, (start, end) in moves.ends.items():
            before = net.line(g)
            self._lie(g, start, end)
            slid = float(np.dot(start - before[0], pm.unit(before[1] - before[0])))
            for e in standing.get(g, ()):               # (a valve stays at the height it had, not as far from the pipe's start)
                self._set_params(e, {ALONG: round(float(self._params(e).get(ALONG) or 0.0) - slid, 4)})
        for g, (start, end) in moves.swung.items():
            self._place(self.by_guid(g), classify.segment_placement(start, end, self._across(g))[0])
            self._set_length(g, pm.size_of(end - start))
        gone = {tee.guid for tee in tees}
        for joint, w in [*moves.joints, *((j, w) for j, w, corner in moves.remade if corner is None)]:
            matrix = np.eye(4)
            matrix[:3, 3] = w
            for g in joint.items:
                if g not in gone:
                    self.transform(g, matrix)
        for tee in tees:
            self._put_tee(tee, next(w for j, w, _c in moves.remade if tee.guid in j.items), lang, net)
        corners = [joint.arms for joint, _w, corner in moves.remade if corner is not None]
        shares = {}                                     # {pipe: the most a bend takes of it, for the one at its other end to fit too}
        for g in moves.swung if not any(net.falls(g) for g in moves.swung) else ():
            meets = sum(p == g for arms in corners for p, _s in arms)
            shares[g] = (pm.size_of(np.subtract(*self.segment_params(g)[:2])) - SHORT) / max(meets, 1)
        turned = set()                                  # (those whose start is their end now)
        for arms in corners:
            self._corner_again(*arms, lang, shares, turned, net)
        for jog in moves.jogs:
            self._put_jog(net, jog, stubs.get(id(jog), jog.stays), lang, turned)
        for g in dict.fromkeys([*moves.ends, *moves.swung, *(j.goes for j in moves.jogs), *(j.stays for j in moves.jogs)]):
            for port in self.ports(g):
                other = self.connected(port)
                if other is not None and pm.size_of(self._placement_si(port)[:3, 3] - self._placement_si(other)[:3, 3]) > APART:
                    raise pm.Stuck("loop", g)
        return follow.changed

    def _standing_on(self, pipes):
        """{pipe: [the pieces that stand on it]} of these."""
        out = {}
        for e in self.pipe_pieces():
            pipe = self._params(e).get(PIPE)
            if pipe in pipes:
                out.setdefault(pipe, []).append(e)
        return out

    def _stub(self, net, jog, lang):
        """The piece of a pipe that stays on what holds its end, cut from it: joined there in its place. The pipe itself goes on to
        be the one that moves."""
        ends, held = net.line(jog.goes), jog.goes_side
        port = self.ports(jog.goes)[held]
        beyond = self.connected(port)
        api.system.disconnect_port(self.file, port=port)
        stub = self._segment_like(jog.goes, *((ends[0], jog.a) if held == 0 else (jog.a, ends[1])), lang).GlobalId
        mine = self.ports(stub)[held]
        self._connect(*((beyond, mine) if held == 0 else (mine, beyond)))
        self._go_with(jog.goes, [stub], lang, net)
        return stub

    def _go_with(self, like, made, lang, net):
        """What was made put in the system — and in the circuit, a conduit's — of the pipe it goes with."""
        net.made.update(dict.fromkeys(made, like))
        system = self.system_of(like)
        if system is not None:
            self.set_system(made, system, lang)
        groups = lambda g: [r.RelatingGroup for r in self.by_guid(g).HasAssignments or () if r.is_a("IfcRelAssignsToGroup")]    # noqa: E731
        for group in groups(like):
            new = [self.by_guid(g) for g in made if group not in groups(g)] if group.is_a("IfcSystem") else []
            if new:
                api.system.assign_system(self.file, products=new, system=group)

    # ------------------------------------------------------------ a drain that swung: what it is joined to made again

    def _take_tee(self, net, branch, side):
        """The tee a pipe is the branch of taken away: a _Tee, to be put again."""
        guid = net.tee(branch, side)
        e = self.by_guid(guid)
        frame, ports = self._placement_si(e), {p.Name: p for p in self.ports(guid)}
        out = _Tee(guid, branch, side, frame[:3, 3].copy(), frame[:3, 2] / np.linalg.norm(frame[:3, 2]),
                   [self.connected(ports[n]) for n in "12"], [ports[n].FlowDirection for n in "123"])
        self.remove([guid])
        return out

    def _put_tee(self, tee, w, lang, net):
        """A tee put where it goes for its branch as it is now, the branch and the pipes in line made to meet it."""
        ends = self.segment_params(tee.branch)[:2]
        mains = [self.owner_of(p) for p in tee.beside if p is not None]
        mains = [e.GlobalId for e in mains if self.kind_of(e.GlobalId) in FITTING]
        if not mains:
            raise pm.Stuck("swing", tee.branch)
        main = max(mains, key=lambda g: max(self._size(self.by_guid(g))))
        at, dm = tee.at + w, pm.unit(np.subtract(*self.segment_params(main)[:2]))   # (what it is on may have turned too)
        dm = dm if float(np.dot(dm, tee.way)) > 0 else -dm
        out = pm.unit(ends[1 - tee.side] - at)
        sine = float(np.linalg.norm(np.cross(out, dm)))
        if sine < 0.25:
            raise pm.Stuck("swing", tee.branch)
        half = max(self._size(self.by_guid(tee.branch))) / 2 / sine + COLLAR
        stub = max(self._size(self.by_guid(main))) / 2 / sine + COLLAR
        if pm.size_of(ends[1] - ends[0]) - stub < pm.LEAST:
            raise pm.Stuck("swing", tee.branch)
        near = at + out * stub
        self._lie(tee.branch, *((near, ends[1]) if tee.side == 0 else (ends[0], near)))
        for port, sign in zip(tee.beside, (-1.0, 1.0)):
            e = self.owner_of(port) if port is not None else None
            if e is not None and self.kind_of(e.GlobalId) in FITTING:
                a, b, _z = self.segment_params(e.GlobalId)
                end, first = at + dm * sign * half, self.ports(e.GlobalId)[0] == port
                far = b if first else a
                if float(np.dot(far - end, dm)) * sign < min(pm.LEAST, pm.size_of(b - a)) - 1e-6:
                    raise pm.Stuck("swing", tee.branch)
                self._lie(e.GlobalId, *((end, b) if first else (a, end)))
        new, ports = self._new_tee(main, tee.branch, at, dm, out, half, stub, lang, tee.flows, sine)
        for port, other in zip(ports, [*tee.beside, self.ports(tee.branch)[tee.side]]):
            if other is not None:
                self._connect(*((port, other) if port.FlowDirection == "SOURCE" else (other, port)))
        self._go_with(main, [new.GlobalId], lang, net)

    def _corner_again(self, one, other, lang, shares, turned, net):
        """Two pipes whose ends meet in a corner joined there again, by what turns there: a bend, a drain's two."""
        (p, s), (q, r) = ((g, 1 - side if g in turned else side) for g, side in (one, other))
        if s == r:
            self.turn_segment(p)
            turned ^= {p}
            s = 1 - s
        first, last = (p, q) if s == 1 else (q, p)
        self._same_type(p, q, lang)
        ways = [pm.unit(np.subtract(*self.segment_params(g)[:2])) for g in (first, last)]
        turn = np.degrees(np.arccos(np.clip(float(np.dot(*ways)), -1.0, 1.0)))
        most = [shares[g] for g in (first, last) if g in shares]
        if most:
            made = [g for g in (self.join_segments(first, last, lang, most=min(most), leave=SHORT),) if g]
        else:
            made = self.join_run(first, last, lang)
        if turn > IN_LINE_DEG and len(made) != (3 if turn > GENTLE_DEG and self.is_drain(first) else 1):
            raise pm.Stuck("swing", last)
        self._go_with(first, made, lang, net)

    def _put_jog(self, net, jog, stays, lang, turned):
        goes, side = jog.goes, 1 - jog.side if stays in turned else jog.side
        if side == (1 - jog.goes_side if goes in turned else jog.goes_side):    # (the two start there, or end there: one after the other)
            self.turn_segment(stays)
            turned ^= {stays}
            side = 1 - side
        self._same_type(stays, goes, lang)
        ends = (jog.a, jog.b) if side == 1 else (jog.b, jog.a)
        across = self._segment_like(goes, *ends, lang).GlobalId
        first, last = (stays, goes) if side == 1 else (goes, stays)
        made = [across]
        if self.is_drain(goes):
            for one, two in ((first, across), (across, last)):
                put = self.join_run(one, two, lang, drain=True)
                if len(put) != 3:                       # (no room for its two bends of 45°)
                    raise pm.Stuck("held", goes, least=net.jog(goes)[0])
                made += put
        else:
            lengths = [pm.size_of(np.subtract(*self.segment_params(g)[:2])) for g in (first, last)]
            most = min((pm.size_of(jog.b - jog.a) - SHORT) / 2, *(n - pm.LEAST for n in lengths))
            for one, two in ((first, across), (across, last)):
                bend = self.join_segments(one, two, lang, most=most, leave=0.0)
                if bend is None:
                    raise pm.Stuck("held", goes, least=net.jog(goes)[0])
                made.append(bend)
        self._go_with(goes, made, lang, net)

    def _same_type(self, one, other, lang):
        """Two pipes about to be joined given the thicker one's type: a bend is of one size."""
        types = [ue.get_type(self.by_guid(g)) for g in (one, other)]
        if types[0] == types[1]:
            return
        sizes = [max(self._size(self.by_guid(g))) for g in (one, other)]
        thin, type_ = (other, types[0]) if sizes[0] >= sizes[1] else (one, types[1])
        spec = next((s for s in catalog.BY_KEY.values() if type_ is not None and type_.Name in (s.name_pt, s.name_en)), None)
        if spec is None:
            raise pm.Stuck("held", thin)
        self.set_element_type(thin, spec, lang)
