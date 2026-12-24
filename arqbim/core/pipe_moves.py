"""(0.750) A pipe moved by hand, and what is joined to it (docs/ARQSYNTH_AUTOMEP.md §7-U). Points and directions only: no model.

A pipe keeps its direction. Moved, it takes the ends joined to it along; each pipe there grows or shrinks along its own line when
that is enough — it stays where it is —, and only what of the move it cannot take that way shifts it, and goes on to the next. So a pipe
under the ceiling moved sideways only makes longer the ones that cross it, and one moved up takes the level ones joined to it up, until the
upright ones, which grow.

What is not a pipe — a fixture, a piece of equipment, a chamber — stays where it is. A pipe that ends on one cannot shift: it stays, and
the move is taken up by a short piece across, a jog, at its corner — or near its end, when it has no corner of its own.

A drain's branch goes straight from its fixture to its stack. When nothing else lets the move through, it swings: the end that is joined to
what moved goes with it, the other stays, and it still falls that way as much as it did — or enough, when it cannot be as much. With others
coming into it on the way, it swings as one, and they follow. So does a pipe that comes to its fixture at a slant.

A short piece between two corners — the step a pipe takes round another — that the move leaves with no length is put the other way round.
So (0.752) is the last piece of a pipe that comes to a fixture, when it is the fixture that moves: from the corner that stays to where the
fixture is now.

`solve` asks the network, as it goes, only for what the move reaches:

    net.line(pipe) -> (start, end)                      net.joint(pipe, side) -> Joint, or None (that end is free). side 0: its start
    net.jog(pipe) -> (the shortest jog there is room for in a pipe like this, how much of the pipe one takes near its end)
    net.falls(pipe) -> 0.0, or the least fall of a pipe that drains
    net.pivot(pipe, side) -> (3,), where its axis meets what it is joined to there, or None: it cannot turn about it
    net.corners(pipe) -> how far apart the corners at its two ends have to be, at least
    net.centre(joint) -> (3,), where the axes of a tee meet; None when it is not one
    net.drains_to(joint) -> True when the water goes to what is held there, not from it"""

from dataclasses import dataclass, field

import numpy as np

from .mep.graph import LEVEL_LEAST      # m: a level drain no longer than this is let be

EPS = 1e-6                          # m: less than this is no move
LEAST = 0.02                        # m: the shortest piece of pipe left between two joints
LEAN = 0.10                         # of a level move: the most a sloped pipe may go up or down with it, for its neighbours to stay
PUSHES = 40                         # joints in line pushed along, at most
ALONG = 0.5                         # a move this much along the pipe itself, or more, takes its ends along too
LEVEL = 0.35                        # a drain that falls less than this for its length may swing…
SWING = 0.55                        # …by this much at most (radians)
STEEPEST = 0.04                     # …and falls no more than this then, or than it did
FAR = 1.0                           # m: a longer move than this is not proposed

UP = np.array((0.0, 0.0, 1.0))


class Stuck(ValueError):
    """The move cannot be made. why: "short" (a pipe has no length for it), "held" (it is joined to something that stays, and there is no
    room for a jog), "rises" (a drain would go up, or not fall), "steep", "swing", "loop". pipe: which; at: the Joint; most: the part of the move
    there is room for (0 to 1), when known; least: m, a longer move there is room for, when known: for a jog, or for a short piece to be
    put the other way round."""

    def __init__(self, why, pipe=None, at=None, most=None, least=None):
        super().__init__(why)
        self.why, self.pipe, self.at, self.most, self.least = why, pipe, at, most, least


@dataclass(eq=False)
class Joint:
    """Where pipes meet: a bend, an elbow, a tee, a reducer, or two ends with nothing between them."""

    arms: list                                          # [(pipe, side)]
    items: list = field(default_factory=list)           # the fittings in it
    held: object = None                                 # what is joined there and stays
    move: object = None                                 # (3,): it is what is moved
    turns: bool = False                                 # it can be taken apart and made again: a bend, an elbow, two bare ends


@dataclass
class Jog:
    """A piece across: from `a`, where the pipe that stays ends, to `b`, where the one that moved begins."""

    stays: object                                       # the pipe that stays…
    side: int                                           # …and its end there
    goes: object                                        # the pipe that moved (split: the same pipe, beyond the cut)
    goes_side: int
    a: np.ndarray
    b: np.ndarray
    joint: object = None                                # the joint it takes the place of
    split: bool = False                                 # the pipe is cut there first


@dataclass
class Moves:
    ends: dict                                          # {pipe: (start, end)} of those that change
    joints: list                                        # [(Joint, (3,))] of those that move
    jogs: list
    shifted: int = 0                                    # pipes that are on another line now
    swung: dict = field(default_factory=dict)           # {pipe: (start, end)} of those that turned, their ends where the axes meet
    remade: list = field(default_factory=list)          # [(Joint, (3,), the corner or None)] of those to be made again: a pipe there turned


def unit(v):
    return np.asarray(v, float) / float(np.linalg.norm(v))


def across(v, d):
    """What of v is square to d."""
    return v - d * float(np.dot(v, d))


def size_of(v):
    return float(np.linalg.norm(v))


class _Solver:
    def __init__(self, net, moved, only=None, swing=False, slides=True, ahead=False):
        self.net, self.swing, self.slides, self.ahead = net, swing, slides, ahead
        self.swung, self.over = {}, set()               # {pipe: its two ends, or None: its pivots}; those of them put the other way round
        self.stay = []                                  # [(pipe, joint)]: where a line of several that swings has to stay
        self.moved, self.travel, self.saw = {g: np.asarray(v, float) for g, v in moved.items()}, 0.0, set()    # saw: what else could be tried
        self.shift, self.at = {}, {}                    # {pipe: how much its line moves}, {(pipe, side): how much that end does}
        self.done, self.jogs, self.queue = {}, [], []   # done: {id(joint): (joint, its move)}
        self.only = only                                # (pipe, side): only that end is moved, along the pipe

    def way(self, pipe):
        a, b = self.net.line(pipe)
        return unit(b - a)

    # ------------------------------------------------------------ the move, from pipe to pipe

    def run(self, joints=()):
        self.travel = max(size_of(v) for v in [*self.moved.values(), *(np.asarray(j.move, float) for j in joints)])
        for pipe, v in self.moved.items():
            self.shift[pipe] = across(v, self.way(pipe))
        for joint in joints:
            self.settle(joint)
        for pipe in self.moved:
            self.leave(pipe)
        while self.queue:
            self.leave(self.queue.pop(0))
        self.push()
        self.level()
        return self.result()

    def leave(self, pipe):
        for side in (0, 1):
            if (pipe, side) in self.at or self.only is not None and pipe == self.only[0] and side != self.only[1]:
                continue
            joint = self.net.joint(pipe, side)
            if joint is None:
                self.at[pipe, side] = self.shift[pipe] + (self.along(pipe) if pipe in self.moved else 0.0)
            else:
                self.settle(joint, pipe)

    def along(self, pipe):
        """How much a pipe that is moved goes along itself: nothing, when it is moved across (a sloped one goes up straight)."""
        d, v = self.way(pipe), self.moved[pipe]
        k = float(np.dot(v, d))
        return d * k if abs(k) > max(ALONG * size_of(v), EPS) else np.zeros(3)

    def slide(self, joint):
        """How much what is moved goes along itself there: the ends joined to it go too."""
        return next((self.along(p) for p, _s in joint.arms if p in self.moved and size_of(self.along(p)) > EPS), np.zeros(3)) \
            if self.slides else np.zeros(3)

    def meet(self, joint):
        """Where a joint goes: on the lines of the pipes whose move is known, where the others have to shift least. (its move, that of
        a pipe moved along itself left out)"""
        known = [(p, self.way(p)) for p, _s in joint.arms if p in self.shift]
        free = [self.way(p) for p, _s in joint.arms if p not in self.shift and p not in self.swung]
        rows = [np.eye(3) - np.outer(d, d) for _p, d in known]
        want = [self.shift[p] for p, _d in known]
        w = np.linalg.lstsq(np.concatenate(rows), np.concatenate(want), rcond=1e-9)[0]
        if any(size_of(across(w, d) - self.shift[p]) > 10 * EPS for p, d in known):
            raise Stuck("loop", known[-1][0], joint)
        d = known[0][1]
        if free and all(size_of(np.cross(d, e)) < 1e-6 for _p, e in known):         # (it may go along them)
            rows = np.concatenate([(np.eye(3) - np.outer(e, e)) @ d for e in free])
            want = np.concatenate([-across(w, e) for e in free])
            if float(np.dot(rows, rows)) > 1e-9:
                w = w + d * float(np.dot(rows, want) / np.dot(rows, rows))
            w = self.look_ahead(joint, w, d)
            branch = [(p, s) for p, s in joint.arms if p not in self.shift and size_of(np.cross(d, self.way(p))) > 1e-6]
            if self.swing and abs(float(d[2])) > 0.99 and len(branch) == 1 and self.net.falls(branch[0][0]) and self.can_swing(*branch[0]) \
                    and size_of(across(w, self.way(branch[0][0]))) > EPS:
                w = self.as_steep(*branch[0], w)
        return w

    def look_ahead(self, joint, w, d):
        """w slid along d for the one pipe that shifts there to go only the way the next one can take, by growing."""
        shifts = [(p, s) for p, s in joint.arms if p not in self.shift and p not in self.swung and size_of(across(w, self.way(p))) > EPS]
        far = self.net.joint(shifts[0][0], 1 - shifts[0][1]) if len(shifts) == 1 else None
        if far is None or far.held is not None or len(far.arms) != 2:
            return w
        pipe = shifts[0][0]
        beyond = next(p for p, _s in far.arms if p != pipe)
        n = np.cross(self.way(pipe), self.way(beyond))
        if beyond in self.shift or size_of(n) < 0.1 or abs(float(np.dot(unit(n), d))) < 0.2 or abs(float(np.dot(unit(n), w))) <= EPS:
            return w
        self.saw.add("ahead")
        return w - d * (float(np.dot(n, w)) / float(np.dot(n, d))) if self.ahead else w

    def line_of(self, pipe, side):
        """What swings with a pipe about its other end: ([(pipe, its side this way)], the joints of the tees between them, the place that
        stays) — the pipe alone, or a drain in one line with it through the tees on it —, or None."""
        out, tees, d = [(pipe, side)], [], self.way(pipe)
        if self.net.pivot(pipe, side) is None or self.net.falls(pipe) and abs(float(d[2])) >= LEVEL:
            return None
        while len(out) < PUSHES:
            p, s = out[-1]
            far = self.net.joint(p, 1 - s)
            if p in self.moved or p in self.shift or p in self.swung or far is None:
                return None
            place = self.net.pivot(p, 1 - s)
            if place is not None:
                return (out, tees, place) if self.net.falls(p) or far.held is not None else None
            on = [(q, r) for q, r in far.arms if q != p and size_of(np.cross(self.way(q), d)) < 1e-3]
            if not self.net.falls(p) or len(on) != 1 or far.move is not None or id(far) in self.done or self.net.centre(far) is None:
                return None
            tees.append(far)
            out.append(on[0])
        return None

    def can_swing(self, pipe, side):
        if self.line_of(pipe, side) is None:
            return False
        self.saw.add("swing")
        return self.swing

    def swing_it(self, pipe, side, w):
        """A pipe — and those in line with it — turned about its other end, this one going w along; what comes in on the way follows."""
        line, tees, still = self.line_of(pipe, side)
        if not tees:
            self.swung[pipe] = None
            return
        places = [self.net.pivot(pipe, side), *(self.net.centre(j) for j in tees), still]
        for (p, s), near, far in zip(line, places, places[1:]):
            self.swung[p] = (near, far) if s == 0 else (far, near)
        last, s = line[-1]
        self.stay.append((last, self.net.joint(last, 1 - s)))
        for joint, at in zip(tees, places[1:]):
            part = w * (size_of(at - still) / size_of(places[0] - still))
            self.done[id(joint)] = (joint, part)
            self.carry(joint, part)

    def as_steep(self, pipe, side, w):
        """w along an upright pipe so that a branch that swings there falls as it did."""
        here, there = self.net.pivot(pipe, side), self.line_of(pipe, side)[2]
        was, now = size_of((here - there)[:2]), size_of((here + w - there)[:2])
        return np.array((w[0], w[1], float(here[2] - there[2]) * (now / was - 1.0)))

    def settle(self, joint, by=None):
        if id(joint) in self.done:
            return
        if joint.move is not None:
            w = np.asarray(joint.move, float)
        elif joint.held is not None:
            w = np.zeros(3)
            for pipe, side in joint.arms:
                if pipe in self.shift and size_of(self.shift[pipe]) > EPS and self.cut(joint, pipe, side):
                    self.done[id(joint)] = (joint, w)
                    return
        else:
            w = self.meet(joint)
            slid = w + self.slide(joint)
            tied = [p for p, s in joint.arms if p not in self.shift and self.stands(p, s)
                    and not (size_of(across(w, self.way(p))) > EPS and self.can_swing(p, s))]
            if all(size_of(across(slid, self.way(p))) <= EPS for p in tied):
                w = slid
            elif len(joint.arms) == 2 and joint.turns and size_of(across(w, self.way(tied[0]))) > EPS:
                self.jog(joint, tied[0])
                return
        self.done[id(joint)] = (joint, w)
        self.carry(joint, w)

    def carry(self, joint, w):
        """What is joined at a joint that goes w goes along."""
        for pipe, side in joint.arms:
            if (pipe, side) in self.at or pipe in self.swung:
                continue
            t = across(w, self.way(pipe))
            if pipe not in self.shift and size_of(t) > EPS and self.can_swing(pipe, side):
                self.swing_it(pipe, side, w)
                continue
            self.at[pipe, side] = w
            if pipe in self.shift:
                if size_of(t - self.shift[pipe]) > 10 * EPS:
                    raise Stuck("loop", pipe, joint)
            else:
                self.shift[pipe] = t
                if size_of(t) > EPS:
                    self.queue.append(pipe)

    def stands(self, pipe, side):
        """Whether the other end of a pipe is on something that stays."""
        far = self.net.joint(pipe, 1 - side)
        return far is not None and far.held is not None and far.move is None

    # ------------------------------------------------------------ jogs

    def fall(self, pipe, joint, a, b, held_first, stays=None):
        """(a, b) for the jog a → b of a drain to fall: b lowered or raised along the pipe that goes on from it — or, that being level, a
        along the one that stays."""
        least = self.net.falls(pipe)
        if not least:
            return a, b
        run, drop = size_of((b - a)[:2]), float(a[2] - b[2])
        sign = 1.0 if held_first else -1.0              # (from what is held to the pipe that moved, or the other way)
        if run < EPS:
            if drop * sign < 0:
                raise Stuck("rises", pipe, joint)
            return a, b
        d, e = self.way(pipe), self.way(pipe if stays is None else stays)
        lacks = sign * least * run - drop
        if lacks * sign <= 1e-9:
            return a, b
        if abs(float(d[2])) >= 0.5:
            return a, b - d * (lacks / float(d[2]))
        if abs(float(e[2])) >= 0.5:
            return a + e * (lacks / float(e[2])), b
        raise Stuck("rises", pipe, joint)

    def jog(self, joint, stays):
        """At the corner of two pipes, one that moved and one that stands on something: a piece across between them."""
        (goes, goes_side), = [arm for arm in joint.arms if arm[0] != stays]
        (stays, side), = [arm for arm in joint.arms if arm[0] == stays]
        d, far = self.way(stays), self.net.joint(stays, 1 - side)
        corner = self.corner(joint)
        t = self.straight(goes)
        a, b = self.fall(goes, far, corner + d * float(np.dot(t, d)), corner + t, not self.net.drains_to(far), stays)
        self.room(stays, far, a, b)
        self.jogs.append(Jog(stays, side, goes, goes_side, a, b, joint))
        self.done[id(joint)] = (joint, np.zeros(3))
        self.shift[stays] = np.zeros(3)
        self.at[stays, side] = a - self.net.line(stays)[side]
        self.at[goes, goes_side] = b - self.net.line(goes)[goes_side]

    def straight(self, pipe):
        """How far a pipe shifts, for the piece across to be upright or level: not square to a sloped pipe, a little off it."""
        t, d = self.shift[pipe], self.way(pipe)
        run = float(np.dot(d[:2], d[:2]))
        return t - d * (float(np.dot(t[:2], d[:2])) / run) if run > 0.5 else t

    def room(self, pipe, far, a, b):
        least, there = self.net.jog(pipe)[0], size_of(b - a)
        if there < least - 1e-9:                        # (it is only a part of the move, when that is at a slant to the pipe)
            raise Stuck("held", pipe, far, least=self.travel * least / there if there * FAR > self.travel * least else None)

    # ------------------------------------------------------------ those that swing, or are put the other way round

    def moved_by(self, joint):
        return self.done[id(joint)][1] if id(joint) in self.done else np.zeros(3)

    def swings(self):
        """({pipe: (start, end)}, the joints to be made again) of the pipes that turned."""
        out, joints = {}, {}
        for pipe, joint in self.stay:
            if size_of(self.moved_by(joint)) > EPS:
                raise Stuck("loop", pipe, joint)
        for pipe, places in self.swung.items():
            pivots = places or [self.net.pivot(pipe, s) for s in (0, 1)]
            at = [self.net.joint(pipe, s) for s in (0, 1)]
            if any(j is jog.joint for jog in self.jogs for j in at):
                raise Stuck("loop", pipe)
            new = [p + self.moved_by(j) for p, j in zip(pivots, at)]
            was, now = pivots[1] - pivots[0], new[1] - new[0]
            if pipe not in self.over and (size_of(now) < LEAST or float(np.dot(unit(was), unit(now))) < np.cos(SWING)):
                raise Stuck("swing", pipe)
            if self.net.falls(pipe):
                old, slope = float(was[2]) / size_of(was[:2]), float(now[2]) / max(size_of(now[:2]), EPS)
                sign = 1.0 if old >= 0 else -1.0
                if slope * sign < min(abs(old), self.net.falls(pipe)) - 1e-5:
                    raise Stuck("rises", pipe)
                if slope * sign > max(abs(old), STEEPEST) + 1e-5:
                    raise Stuck("steep", pipe)
            out[pipe] = tuple(new)
            for j in at:
                joints[id(j)] = j
        made = []
        for j in joints.values():
            corner = self.corner(j) if len(j.arms) == 2 and j.turns else None
            w = self.moved_by(j)
            made.append((j, w, None if corner is None else corner + w))
            for pipe, side in j.arms if corner is not None else ():
                if pipe not in self.swung:
                    self.at[pipe, side] = corner + w - self.net.line(pipe)[side]
        return out, made

    def turn_over(self, pipe):
        """A short piece between two corners, made again where those go — the other way round, if so it is; (0.752) or between a corner and
        the fixture it goes to, that is what is moved. (True, None); (False, m of a move that would leave them far enough apart, or None)."""
        joints = [self.net.joint(pipe, s) for s in (0, 1)]
        if pipe in self.moved or pipe in self.over or self.net.falls(pipe) or any(j is None for j in joints):
            return False, None
        on = [j.held is not None and j.move is not None and not j.items for j in joints]
        if all(on) or any(not one and (j.held is not None or j.move is not None) for one, j in zip(on, joints)):
            return False, None
        pivots = [np.array(self.net.line(pipe)[s], float) if on[s] else self.net.pivot(pipe, s) for s in (0, 1)]
        if any(p is None for p in pivots):
            return False, None
        d, went = self.way(pipe), self.moved_by(joints[1]) - self.moved_by(joints[0])
        was, by = float(np.dot(pivots[1] - pivots[0], d)), float(np.dot(went, d))
        least = self.net.corners(pipe)
        if (size_of(pivots[1] - pivots[0] + went) if any(on) else abs(was + by)) < least:
            return False, self.travel * (was + least) / -by if by < -EPS else None
        self.swung[pipe] = tuple(pivots) if any(on) else None
        self.over.add(pipe)
        for side in (0, 1):
            self.at.pop((pipe, side), None)
        return True, None

    def corner(self, joint):
        """Where the lines of a joint's two pipes meet; in line: its middle."""
        (p, s), (q, r) = joint.arms
        a, b, d, e = self.net.line(p)[s], self.net.line(q)[r], self.way(p), self.way(q)
        k = float(np.dot(d, e))
        if 1.0 - k * k < 1e-6:
            return (a + b) / 2
        w = b - a
        return a + d * ((float(np.dot(w, d)) - k * float(np.dot(w, e))) / (1.0 - k * k))

    def cut(self, joint, pipe, side):
        """A pipe that shifts and ends on something that stays: cut near that end, the piece there stays. False: it need not."""
        ends = self.net.line(pipe)
        d = unit(ends[1 - side] - ends[side])           # (away from what is held)
        t, stub = self.straight(pipe), self.net.jog(pipe)[1]
        if size_of(ends[1] - ends[0]) < 2 * stub:
            raise Stuck("held", pipe, joint)
        a = ends[side] + d * stub
        a, b = self.fall(pipe, joint, a, a + t, not self.net.drains_to(joint))
        self.room(pipe, joint, a, b)
        self.jogs.append(Jog(pipe, 1 - side, pipe, side, a, b, None, True))
        self.at[pipe, side] = b - ends[side]
        return True

    # ------------------------------------------------------------ is there room

    def new_ends(self, pipe):
        a, b = self.net.line(pipe)
        out = []
        for side, p in enumerate((a, b)):
            if (pipe, side) in self.at:
                out.append(p + self.at[pipe, side])
            else:                                       # (what is joined there does not move)
                out.append(p + (self.shift[pipe] if pipe in self.shift else 0.0))
        return out

    def least(self, pipe):
        a, b = self.net.line(pipe)
        return min(size_of(b - a), LEAST)

    def lacks(self, pipe):
        """m a pipe is too short by, or 0."""
        a, b = self.new_ends(pipe)
        lack = self.least(pipe) - float(np.dot(b - a, self.way(pipe)))
        return lack if lack > 1e-9 else 0.0

    def push(self):
        """A pipe left too short pushes the joint in line at its other end along: a reducer, two pieces of one pipe."""
        for _turn in range(PUSHES):
            short = next((p for p in dict.fromkeys(p for p, _s in self.at) if self.lacks(p)), None)
            if short is None:
                return
            for side in (0, 1):
                joint = self.net.joint(short, side)
                if joint is None or joint.held is not None or joint.move is not None or len(joint.arms) != 2:
                    continue
                other, other_side = next(arm for arm in joint.arms if arm[0] != short)
                d = self.way(short) * (1.0 if side else -1.0)
                if size_of(np.cross(d, self.way(other))) > 1e-6 or id(joint) in self.done and other in self.moved:
                    continue
                a, b = self.net.line(other)
                if size_of(b - a) - self.least(other) < self.lacks(short) and self.net.joint(other, 1 - other_side) is None:
                    continue
                w = self.at.get((short, side), self.shift.get(short, np.zeros(3))) + d * self.lacks(short)
                self.done[id(joint)] = (joint, w)
                self.at[short, side] = self.at[other, other_side] = w
                self.shift.setdefault(other, across(w, self.way(other)))
                break
            else:
                done, least = self.turn_over(short)
                if not done:
                    raise Stuck("short", short, most=self.most(), least=least)
        raise Stuck("short", short, most=self.most())

    def level(self):
        """The short level piece from a fixture to its drain does not grow into a level drain. (One that was a level drain already, or whose
        own length is being changed, is the architect's.)"""
        for pipe in dict.fromkeys(p for p, _s in self.at):
            falls = self.net.falls(pipe)
            if pipe in self.swung or self.only is not None and pipe == self.only[0] or not falls or abs(float(self.way(pipe)[2])) > falls / 2:
                continue
            was, now = (size_of(np.subtract(*ends)) for ends in (self.net.line(pipe), self.new_ends(pipe)))
            if was <= LEVEL_LEAST + EPS < now:
                raise Stuck("rises", pipe, most=max(LEVEL_LEAST - was, 0.0) / (now - was))

    def most(self):
        """The part of the move every pipe has the length for."""
        out = 1.0
        for pipe in dict.fromkeys(p for p, _s in self.at):
            a, b = self.net.line(pipe)
            was, now = size_of(b - a), float(np.dot(np.subtract(*self.new_ends(pipe)[::-1]), self.way(pipe)))
            if now < was - EPS:
                out = min(out, (was - self.least(pipe)) / (was - now))
        return max(out, 0.0)

    def result(self):
        ends = {}
        swung, remade = self.swings()
        again = {id(j) for j, _w, _c in remade}
        for pipe in dict.fromkeys([*(p for p, _s in self.at), *self.shift]):
            if pipe in swung:
                continue
            new = self.new_ends(pipe)
            if any(size_of(n - o) > EPS for n, o in zip(new, self.net.line(pipe))):
                ends[pipe] = tuple(new)
        return Moves(ends, [(j, w) for j, w in self.done.values() if j.items and size_of(w) > EPS and id(j) not in again], self.jogs,
                     sum(size_of(t) > EPS for t in self.shift.values()), swung, remade)


def _leans(net, moved):
    """The moves up or down that let a sloped pipe, moved level, stay joined to what is at one of its ends without shifting it."""
    out = []
    v = next(iter(moved.values()))
    if abs(float(v[2])) > EPS or size_of(v) < EPS or any(size_of(w - v) > EPS for w in moved.values()):
        return out
    for pipe in moved:
        a, b = net.line(pipe)
        d = unit(b - a)
        if abs(float(d[2])) < 1e-6 or abs(float(d[2])) > 0.5:
            continue
        for side in (0, 1):
            joint = net.joint(pipe, side)
            others = [unit(np.subtract(*net.line(p)[::-1])) for p, _s in joint.arms if p not in moved] if joint is not None else []
            if not others:
                continue
            rows = np.concatenate([np.stack((across(UP, e), across(d, e)), axis=1) for e in others])
            want = np.concatenate([-across(v, e) for e in others])
            lean = float(np.linalg.lstsq(rows, want, rcond=1e-9)[0][0])
            if 1e-7 < abs(lean) <= LEAN * size_of(v):
                out.append(UP * lean)
    return out


def solve(net, moved, joints=()):
    """What becomes of a network when these pipes are moved — moved: {pipe: (3,)} — and these joints (their `move` set): Moves. A sloped
    pipe moved level goes up or down the little it takes for its neighbours to stay on their own slopes. Raises Stuck."""
    moved = {g: np.asarray(v, float) for g, v in moved.items()}
    leans = [np.zeros(3), *(_leans(net, moved) if moved and not joints else ())]
    best, stuck, saw = None, None, set()                # (stuck: the reason to be told, and how good a one it is)
    for slides in (True, False):                        # (moved along itself and nothing gives: only its free end goes)
        for swing, ahead in ((False, False), (False, True), (True, False), (True, True)):
            if best is not None and not best[0][0]:
                break
            if swing and "swing" not in saw or ahead and "ahead" not in saw:
                continue
            for lean in leans:
                solver = _Solver(net, {g: v + lean for g, v in moved.items()}, swing=swing, slides=slides, ahead=ahead)
                solver.saw = saw
                try:
                    found = solver.run(joints)
                    if not slides and not found.ends:
                        continue
                except Stuck as exc:
                    good = (exc.why == "short", exc.least is not None or exc.most is not None, slides, swing)
                    if stuck is None or good > stuck[0]:
                        stuck = (good, exc)
                    continue
                key = (len(found.jogs), len(found.swung), found.shifted, size_of(lean))
                if best is None or key < best[0]:
                    best = (key, found)
        if best is not None:
            return best[1]
    raise stuck[1]


def stretch(net, pipe, side, by):
    """What becomes of a network when a pipe is made longer by this much at one of its ends (side 1: its end). Raises Stuck."""
    a, b = net.line(pipe)
    d = unit(b - a) * (1.0 if side else -1.0)
    solver = _Solver(net, {pipe: d * by}, only=(pipe, side))
    if size_of(b - a) + by < LEAST:
        raise Stuck("short", pipe, most=max((size_of(b - a) - LEAST) / -by, 0.0))
    joint = net.joint(pipe, side)
    if joint is not None and joint.held is not None:
        raise Stuck("held", pipe, joint)
    return solver.run()
