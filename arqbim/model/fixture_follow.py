"""(0.752) A fixture moved, and its pipes with it (docs/ARQSYNTH_AUTOMEP.md §7-V).

A washbasin moved along its wall takes its waste and its water along, in the same step. Two ways, for each connection:

- its own branch follows as pipes moved by hand do (core/pipe_moves.py): they stay the same pipes, only longer, shorter or beside where they
  were. Accepted when nothing but that branch goes elsewhere: the pipe it comes from only gets longer or shorter;
- when that does not serve — a drain that went straight to its stack goes there from another angle now, another's tee is in the way — and
  the branch is one the program made, it is made again up to the pipe it was on, with the diameter it had (model/mep_update._Branches).

What goes through something that it did not go through before is made again too, and is told when there is no other way: joined and told is
better than broken off. A pipe the architect drew or moved is never made again: it follows, or it stays. A locked network stays. The fixture
itself always goes where it was put: what could not follow stays where it was and `Result` says why; «Atualizar instalações» is there for the
rest.

Only the fixture's own connections are looked at, and what is by them: it costs the same in a big building. Water and drains; tanks, pumps,
gas, ducts and the refrigerant's pipes stay as they were (told, as before)."""

import json
from dataclasses import dataclass, field

import numpy as np

from ..core import pipe_moves as pm
from ..core.appliances import RAIN_TANK
from ..core.mep.graph import GAP
from ..i18n import lang, t
from ..ifc.edit import EditRefused
from . import clashes
from . import mep_patch as mp
from . import mep_water as mw

MANY = 20                           # more fixtures than this moved at once: their pipes wait for «Atualizar instalações»
THROUGH = ("IfcSlab",)              # what a branch goes through anyway
ACROSS = 1.0                        # m: water that goes farther than this along a wall at the height of the taps is told: TO CONFIRM
BY_THE_TAPS = 0.40                  # m: that height, over and under them


@dataclass
class Result:
    done: list = field(default_factory=list)            # fixtures all of whose pipes went along
    behind: dict = field(default_factory=dict)          # {fixture: why, in words} something of it stayed where it was
    crossed: dict = field(default_factory=dict)         # {fixture: what its pipes go through now, or how they go, in words}


@dataclass(eq=False)
class _Port:
    """A connection of a fixture that is no longer where its pipe ends."""
    name: str
    system: str
    pipe: str
    side: int
    gap: np.ndarray
    own: list                                           # its branch: what goes from it up to the first tee
    tee: str                                            # that tee, None: it serves nothing else
    why: object = None                                  # why it stayed: an exception, or the key of its text
    goes: bool = False                                  # made again it does get there, only through something
    touched: set = field(default_factory=set)           # what was changed and made for it
    through: list = field(default_factory=list)         # [Clash] what of that goes through what it did not before
    low: float = 0.0                                    # m: how far its water goes at the height of the taps, when that is new and too far


class _Crossed(Exception):
    """The branch made again goes through something."""

    def __init__(self, name):
        super().__init__(name)
        self.name = name


def is_equipment(ifc, guid):
    e = ifc.by_guid(guid)
    return e is not None and e.is_a("IfcDistributionElement") and not e.is_a("IfcFlowSegment") and not e.is_a("IfcFlowFitting") \
        and not e.is_a("IfcDistributionChamberElement") and not ifc.is_supply(guid) and ifc._params(e).get("Aparelho") != RAIN_TANK


def away(ifc, guid):
    """[_Port] of a fixture's connections to water and drains whose pipe does not reach them any more."""
    from .mep_update import chain
    out = []
    for port in ifc.ports(guid):
        other = ifc.connected(port) if ifc.port_system(port) in mw.SYSTEMS else None
        owner = ifc.owner_of(other) if other is not None else None
        if owner is None or not owner.is_a("IfcPipeSegment"):
            continue
        gap = ifc._placement_si(port)[:3, 3] - ifc._placement_si(other)[:3, 3]
        found = chain(ifc, port) if float(np.linalg.norm(gap)) > GAP else None
        if found is not None:
            out.append(_Port(port.Name, ifc.port_system(port), owner.GlobalId, ifc.ports(owner.GlobalId).index(other), gap, *found))
    return out


def follow(doc, moves, label):
    """After these elements were moved — [(GlobalId, 4x4)] —: the pipes of the fixtures among them brought to where they are now, each in
    commands of its own (the caller makes them one undo step with the move). A Result."""
    out, ifc = Result(), doc.ifc
    with ifc.remembering():
        old = dict(doc.objects)
        work = [_Fixture(doc, g, np.asarray(m, float), label, old) for g, m in moves if is_equipment(ifc, g)]
    work = [w for w in work if w.ports]
    if len(work) > MANY:
        out.behind = {w.guid: t("pipe.fixture.many") for w in work}
        return out
    keeping, doc._keeping_locks = getattr(doc, "_keeping_locks", False), True        # (a pipe that follows moves no locked dimension)
    try:
        for w in work:                                  # (all of them first: two fixtures moved together do not get in each other's way)
            w.stretch()
        for w in work:
            w.settle()
        _mark(doc, [w for w in work if not w.left and w.was is not None], label)
    finally:
        doc._keeping_locks = keeping
    for w in work:
        if w.left:
            out.behind[w.guid] = w.words()
        else:
            out.done.append(w.guid)
        if w.crossed or w.low:
            out.crossed[w.guid] = t("pipe.fixture.and").join(
                ([t("pipe.fixture.through", what=", ".join(w.crossed))] if w.crossed else [])
                + ([t("pipe.fixture.low", far=_metres(w.low))] if w.low else []))
    return out


def _mark(doc, work, label):
    """What the program laid and went after its fixtures is still what it laid: it asks for nothing (mep_water._as_laid) — unless it goes
    through something."""
    from .document import IfcCommand
    work = [w for w in work if w.laid]
    if work:
        def action(ifc):
            for w in work:
                mw.mark_followed(ifc, w.guid, w.was, w.still_through())
        doc.execute(IfcCommand(label, action, touched=[w.guid for w in work], plan=False, rooms=False))


class _Fixture:
    def __init__(self, doc, guid, matrix, label, old):
        self.doc, self.guid, self.label, self.old = doc, guid, label, old
        self.turned = not np.allclose(matrix[:3, :3], np.eye(3), atol=1e-9)
        self.ports, self.left = away(doc.ifc, guid), []
        self.crossed, self.low = [], 0.0                # what its pipes go through now; how far its water goes at the height of the taps
        self.was_low = {p.name: self._low(p.name) for p in self.ports}
        self.was = self._was(matrix)
        self.laid = any((mw.stamp_of(doc.ifc, doc.ifc.by_guid(g)) or {}).get("u") for p in self.ports for g in p.own)
        # what its branches were made of, and what each piece was joined to
        self.own = {g: clashes._neighbours(doc, g) for p in self.ports for g in p.own}

    def _was(self, matrix):
        """[x, y, z, degrees] of the fixture when its pipes reached it; None: not known."""
        ifc, gaps = self.doc.ifc, [p.gap for p in self.ports]
        now, back = ifc._placement_si(ifc.by_guid(self.guid)), np.linalg.inv(matrix)
        here = {port.Name: ifc._placement_si(port)[:3, 3] for port in ifc.ports(self.guid)}
        if all(float(np.linalg.norm((back @ (*here[p.name], 1.0))[:3] - here[p.name] + p.gap)) <= GAP for p in self.ports):
            return mw.place_of(back @ now)
        if self.turned or any(float(np.linalg.norm(g - gaps[0])) > GAP for g in gaps):
            return None
        was = now.copy()                                # (it was away from them already: they had stayed)
        was[:3, 3] -= gaps[0]
        return mw.place_of(was)

    def words(self):
        """Why something stayed."""
        from . import pipe_follow
        told = []
        for p in self.left:
            if isinstance(p.why, pm.Stuck):
                told.append(str(pipe_follow.refusal(self.doc, p.why, 0.0)))
            elif isinstance(p.why, _Crossed) and p.why.name:
                told.append(t("pipe.fixture.cross", what=p.why.name))
            else:
                told.append(t("pipe.fixture." + (p.why if isinstance(p.why, str) else "room")))
        return "; ".join(dict.fromkeys(told))

    def still_through(self):
        """Whether its pipes go through something now — also what an earlier move of it took them through."""
        mark = mw._mark(self.doc.ifc, self.guid)
        if self.crossed or self.low or mark is None or not mark.get("through"):
            return bool(self.crossed or self.low)
        from .mep_update import chain
        ifc = self.doc.ifc
        if max(self._low(p.Name) for p in ifc.ports(self.guid)) > ACROSS:
            return True
        found = [chain(ifc, port) for port in ifc.ports(self.guid) if ifc.port_system(port) in mw.SYSTEMS and ifc.connected(port) is not None]
        return bool(clashes.find(self.doc, of={g for f in found if f is not None for g in f[0]}, skip=THROUGH))

    # ---------------------------------------------------------------- the same pipes

    def stretch(self):
        """Each branch taken along, those that can."""
        ifc = self.doc.ifc
        for p in self.ports:
            if any(ifc._params(ifc.by_guid(g)).get(mw.LOCK) for g in p.own):
                p.why = "locked"
            elif self.turned:                           # (its bends are for the way it pointed)
                p.why = "turned"
            else:
                try:
                    self._stretch(p)
                    continue
                except (pm.Stuck, EditRefused) as exc:
                    p.why = exc
            self.left.append(p)

    def _stretch(self, p):
        from ..ifc import pipe_follow as pf
        from .document import IfcCommand
        ifc = self.doc.ifc
        with ifc.remembering():
            net = pf._Net(ifc, {})
            joint = net.joint(p.pipe, p.side)
            joint.move = p.gap
            found = pf.Follow(net, pm.solve(net, {}, [joint]))
            self._only_its_own(p, found)

        def action(ifc):
            pipes = _count(ifc)
            ifc.apply_follow(found, lang())
            _restamp(ifc, found, _count(ifc) - pipes)
        self.doc.execute(IfcCommand(self.label, action, changed=found.changed, plan=False, rooms=False))
        p.touched = {*found.changed, *net.made}

    def _only_its_own(self, p, found):
        """Stuck, when something else than its branch would go elsewhere — what it comes from may get longer or shorter."""
        ifc, moves, own = self.doc.ifc, found.moves, {*p.own, p.tee}
        for g, (a, b) in moves.ends.items():
            old = found.net.line(g)
            way = pm.unit(old[1] - old[0])
            if g not in own and max(pm.size_of(pm.across(n - o, way)) for n, o in zip((a, b), old)) > pm.EPS or self._is_end(ifc, g, found):
                raise pm.Stuck("loop", g)
        others = [*moves.swung, *(g for j in moves.jogs for g in (j.stays, j.goes)),
                  *(g for j, _w in moves.joints for g in j.items), *(g for j, _w, _c in moves.remade for g in j.items)]
        beyond = next((g for g in others if g not in own), None)
        if beyond is not None:
            raise pm.Stuck("loop", beyond)

    def _is_end(self, ifc, guid, found):
        """Whether a pipe the water comes in by, or goes out by, would have its free end elsewhere."""
        from .drain_calc import LINK
        from .water_calc import ENTRY
        params = ifc._params(ifc.by_guid(guid))
        if not params.get(ENTRY) and not params.get(LINK):
            return False
        old, new = found.net.line(guid), found.moves.ends[guid]
        return any(found.net.joint(guid, s) is None and pm.size_of(new[s] - old[s]) > pm.EPS for s in (0, 1))

    # ---------------------------------------------------------------- its branch made again

    def settle(self):
        """What did not follow, or goes through something now, made again; what cannot be stays, and is told."""
        went = [p for p in self.ports if p not in self.left]
        found = self._through(set().union(*(p.touched for p in went))) if went else []
        for p in went:
            p.through = [c for c in found if {c.a, c.b} & p.touched]
        again = [p for p in self.ports if p in self.left or p.through]
        if not again:
            return
        for these in ([again] if len(again) == len(self.ports) else [again, self.ports]):
            if self._again(these):
                return
        for p in again:                                 # (not all of them together: one by one)
            if len(again) > 1:
                self._again([p])
        # (joined, through something, and told: better than broken off — «Atualizar instalações» finds them another way)
        still = [p for p in self.left if p.goes]
        for these in ([still] if len(still) > 1 else []) + [[p] for p in still]:
            if all(p in self.left for p in these):
                self._again(these, True)
        self.low = max((p.low for p in self.ports if p not in self.left), default=0.0)
        if any(p.through for p in self.ports if p not in self.left):        # (asked again: a piece may have been changed for another since)
            now = self._through(set().union(*(p.touched for p in self.ports if p not in self.left)))
            self.crossed = sorted({self._other(c) for c in now}, key=lambda name: (name[0] != "«", name))

    def _again(self, these, anyhow=False):
        """The branches of these connections made again, in one command, when they go through nothing they did not — or anyhow. Whether
        they were."""
        from . import mep_update as mu
        from .document import IfcCommand
        doc, ifc = self.doc, self.doc.ifc
        for p in these:                                 # (as it is now: another of its connections may have changed a bend of it for another)
            port = next(q for q in ifc.ports(self.guid) if q.Name == p.name)
            p.own, p.tee = (mu.chain(ifc, port) if ifc.connected(port) is not None else None) or (p.own, None)
        if any(p.why == "locked" or p.tee is None or not _ours(ifc, p.own) for p in these):
            return False
        names = [p.name for p in these]
        nets = {(self.guid, p.name): mu.net_of(ifc, p.pipe) for p in these}
        there = {e.GlobalId for c in mw.CLASSES for e in ifc.file.by_type(c)}
        cmd = IfcCommand(self.label, None, changed=[], plan=False, rooms=False)

        def action(ifc):
            pipes = _count(ifc)
            work = mu._Branches(ifc, cmd.changed, nets)
            for name in names:
                work.cut(self.guid, name)
            work.join(self.guid, names)
            mw._name_apart(ifc, there)
            units = {u for u in work.unit.values() if u} | {(mw.stamp_of(ifc, ifc.by_guid(g)) or {}).get("u") for g in cmd.changed
                                                           if ifc.by_guid(g) is not None}
            mw.recount(ifc, units - {None}, _count(ifc) - pipes)
        cmd.action, mark = action, doc.undo_mark()
        try:
            doc.execute(cmd)
            touched = {*cmd.changed, *(e.GlobalId for c in mw.CLASSES for e in ifc.file.by_type(c) if e.GlobalId not in there)}
            found = self._through(touched)
            low = {p.name: far for p in these for far in [self._low(p.name)] if far > max(ACROSS, self.was_low[p.name] + GAP)}
            if (found or low) and not anyhow:
                raise _Crossed(self._other(found[0]) if found else "")
        except (mu.Unfit, mp.NoRoom, EditRefused, pm.Stuck, _Crossed) as exc:
            doc.rollback_to(mark)
            for p in these:
                p.goes |= isinstance(exc, _Crossed)
                if not isinstance(p.why, pm.Stuck) or isinstance(exc, _Crossed):
                    p.why = exc
            return False
        for p in these:
            p.touched, p.through, p.low = touched, found, low.get(p.name, 0.0)
        self.left = [p for p in self.left if p not in these]
        return True

    # ---------------------------------------------------------------- what is in the way

    def _low(self, name):
        """m: the longest level piece of one of its water branches at about the height of the taps (0: none, or no water)."""
        from .mep_update import chain
        ifc = self.doc.ifc
        port = next(p for p in ifc.ports(self.guid) if p.Name == name)
        if ifc.port_system(port) not in ("cold", "hot") or ifc.connected(port) is None:
            return 0.0
        z, long = float(ifc._placement_si(port)[2, 3]), [0.0]
        for g in (chain(ifc, port) or ((), None))[0]:
            if ifc.by_guid(g).is_a("IfcPipeSegment"):
                a, b, _z = ifc.segment_params(g)
                if abs(float(a[2] - b[2])) < 0.02 and abs(float(a[2]) - z) < BY_THE_TAPS:
                    long.append(float(np.linalg.norm((b - a)[:2])))
        return max(long)

    def _through(self, ids):
        """[Clash] of these pieces with what they did not go through before the fixture moved (model/clashes: what «Verificar cruzamentos»
        tells)."""
        found = clashes.find(self.doc, of={g for g in ids if g in self.doc.objects}, skip=THROUGH)
        return [c for c in found if not self._was_through(c, ids)]

    def _was_through(self, c, ids):
        old = self.old
        mine = [g for g in (c.a, c.b) if g in self.own or g not in old]
        if len(mine) != 1:                              # (two of its own; or two that are not)
            return c.a in old and c.b in old and _meet(old[c.a], old[c.b])
        other = c.b if mine[0] == c.a else c.a          # (a piece of its branch: any of them went through it — of a pipe that was split: that)
        came = {} if mine[0] in self.own else {g: () for g in ids if g in old and g not in self.own and self._part_of(mine[0], g)}
        return any(g in old and g != other and other not in beside and _meet(old[g], old[other]) for g, beside in (came or self.own).items())

    def _part_of(self, new, was):
        """Whether a pipe that was not there is a length of one that was."""
        new, was = self.doc.objects[new], self.old[was]
        if not new.ifc_class == was.ifc_class == "IfcPipeSegment":
            return False
        (lo, hi), (low, high) = new.mesh.bounds(), was.mesh.bounds()
        return bool((np.asarray(lo) >= np.asarray(low) - GAP).all() and (np.asarray(hi) <= np.asarray(high) + GAP).all())

    def _other(self, c):
        """What a branch goes through, in words."""
        e = next((e for e in map(self.doc.ifc.by_guid, (c.a, c.b)) if e.GlobalId in self.old and e.GlobalId not in self.own), None)
        return "«{}»".format(e.Name or e.is_a()) if e is not None else t("pipe.fixture.other")


def _meet(one, other):
    """Whether two elements, as they were, go into each other."""
    boxes = one.mesh.bounds(), other.mesh.bounds()
    return all(b is not None for b in boxes) and clashes.core_clash.boxes_overlap(*boxes) and \
        clashes.core_clash.clash((one.mesh.verts, one.mesh.tris), (other.mesh.verts, other.mesh.tris)) is not None


def _metres(value):
    return ("{:.1f}".format(value)).replace(".", "," if lang() == "pt" else ".")


def _count(ifc):
    return len(ifc.file.by_type("IfcPipeSegment"))


def _ours(ifc, pieces):
    """Whether a branch is the program's: made by it, and by nobody moved."""
    levels = {g: float(z) for g, _n, z in ifc.storeys()}
    for g in pieces:
        stamp = mw.stamp_of(ifc, ifc.by_guid(g)) if ifc.by_guid(g) is not None else None
        if stamp is None or ifc.by_guid(g).is_a("IfcPipeSegment") and mw._moved(ifc, g, stamp, levels) and not mw.followed(ifc, g, stamp, levels):
            return False
    return True


def _restamp(ifc, found, more):
    """The program's own pipes that went after a fixture: laid where they are now. One the architect had moved stays his. more: how many
    more pipes there are than before."""
    from .pipe_follow import went
    levels, net = {g: float(z) for g, _n, z in ifc.storeys()}, found.net

    def write(g, stamp):
        kept = {k: v for k, v in stamp.items() if k != "f"}
        if ifc.by_guid(g).is_a("IfcPipeSegment"):
            kept.update(ax=mw._axis(ifc, g), z=round(levels.get(ifc.storey_of(g), 0.0), 4))
        ifc._set_params(ifc.by_guid(g), {mw.STAMP: json.dumps(kept, sort_keys=True)})
    units = set()
    for g, was in went(ifc, found).items():
        stamp = mw.stamp_of(ifc, ifc.by_guid(g))
        if stamp is not None and (not mw._moved(ifc, g, stamp, levels, was) or mw.followed(ifc, g, stamp, levels, was)):
            write(g, stamp)
    for g, like in net.made.items():
        stamp = mw.stamp_of(ifc, ifc.by_guid(like))
        if ifc.by_guid(g) is not None and stamp is not None:
            write(g, stamp if ifc.by_guid(g).is_a("IfcPipeSegment") else {"state": mw.STATE})
            units |= {stamp.get("u")}
    if units - {None}:
        mw.recount(ifc, units - {None}, more)
