"""(0.729) Alternatives for the water and drainage (docs/ARQSYNTH_AUTOMEP.md §7-F; the request's §5, §45, §46): the ways a
building's networks can be organised (core/mep/plumbing.Choice), each measured on its layout, those that may not stand put
aside before anything is ranked, and — of the others — the one each profile of conception prefers.

A profile is only what a thing is worth against a metre of pipe (WEIGHTS): a bend, a hole in a wall, a metre over a
bedroom. It never makes a load-bearing wall, a beam or a fall cheaper, and it hides nothing: what cannot be measured here
(UNKNOWN: the cost, the energy, how long a pipe lasts, what is for sale nearby) is told as not judged, never marked. (0.744: the cost is
compared once the architect gave the pipes' prices — beside the profiles, not in them.)"""

import itertools
import math
from dataclasses import astuple, dataclass, field, fields

from shapely.geometry import LineString, Point, Polygon

from . import plumbing as pl
from .context import WANTS, WANTS_MOST as MOST      # the custom profile's own four priorities, 0 to MOST each

PROFILES = ("economy", "balanced", "simple", "maintenance", "performance")
CUSTOM = "custom"
UNKNOWN = ("cost", "energy", "durability", "supply")        # what the request asks for and nothing here measures
QUIET = 1.5                         # m/s: what «performance» sizes the water pipes for (the rule's most: 2.0)


@dataclass
class Numbers:
    """What a layout takes, measured on it. The drains' branches are straight from each fixture to its stack here: the pipes
    made are measured again."""
    pipe: float = 0.0                   # m of every pipe
    joints: float = 0.0                 # bends and tees
    walls: float = 0.0                  # times a pipe goes through a partition
    bearing: float = 0.0                # …a load-bearing wall
    slabs: float = 0.0                  # …a slab, the ground's and the roof
    living: float = 0.0                 # m over bedrooms and living rooms
    through: float = 0.0                # bedrooms and living rooms a stack goes through and does not serve
    wait: float = 0.0                   # m from what heats the water to the farthest room with hot water


CRITERIA = tuple(f.name for f in fields(Numbers))
STEP = {"pipe": 0.5, "living": 0.5, "wait": 0.5}           # two layouts nearer than this in a thing are the same in it

# metres of pipe each thing is worth, by profile (the program's own preferences, no price: TO CONFIRM, A74)
WEIGHTS = {
    "economy": Numbers(pipe=1.0, joints=0.5, walls=0.5, bearing=6.0, slabs=1.0),
    "balanced": Numbers(pipe=1.0, joints=0.5, walls=1.0, bearing=8.0, slabs=1.5, living=1.0, through=3.0, wait=0.25),
    "simple": Numbers(pipe=0.4, joints=1.5, walls=3.0, bearing=15.0, slabs=3.0),
    "maintenance": Numbers(pipe=0.2, joints=1.0, walls=0.5, bearing=6.0, slabs=0.5, living=3.0, through=6.0),
    "performance": Numbers(pipe=0.2, joints=0.5, walls=0.2, bearing=6.0, slabs=0.2, living=2.0, through=6.0, wait=2.0),
}
# …and what each of the custom profile's priorities adds at its most, over a little of everything
LEAST = Numbers(pipe=0.1, joints=0.05, walls=0.05, bearing=6.0, slabs=0.1, living=0.05, through=0.2, wait=0.05)
ADDS = {
    "pipe": Numbers(pipe=2.0, joints=0.3),
    "work": Numbers(joints=2.0, walls=4.0, bearing=10.0, slabs=4.0),
    "rooms": Numbers(living=5.0, through=10.0),
    "hot": Numbers(wait=5.0),
}


@dataclass
class Candidate:
    choice: pl.Choice
    layout: object                      # pl.Plan (or whatever the caller lays, with one in `layout`)
    numbers: Numbers
    unserved: int = 0                   # rooms a system does not get to, stacks with no collector
    refused: str = ""                   # "" | "unserved" | "bearing": why it may not stand
    efficient: bool = False             # no other is at least as good in everything and better in something


def choices(rooms, levels, wanted=("cold", "hot", "drains"), fixed=pl.USUAL):
    """The Choices worth laying in a building, the usual first. fixed: what what is not `wanted` is organised by (only the
    water asked for: the stacks stay as they are)."""
    drains, water = "drains" in wanted, "cold" in wanted or "hot" in wanted
    stacks = [fixed.stacks]
    if drains:
        stacks = [""]
        spots = [sorted(s.at for s in pl.stacks(rooms, levels, choice=pl.Choice(s))[0]) for s in ("", "own")]
        if spots[0] != spots[1]:
            stacks.append("own")
    ways = ["", "short", "walls", "away"] if water else [fixed.ways]
    return [pl.Choice(*c) for c in itertools.product(stacks, ways)]


def _length(points):
    return sum(math.dist(a, b) for a, b in zip(points, points[1:]))


def _along(points, p):
    """How far along a run the place on it nearest to p is."""
    best, gone = (math.inf, 0.0), 0.0
    for a, b in zip(points, points[1:]):
        length = math.dist(a, b)
        if length > 1e-9:
            k = min(max(sum((q - s) * (e - s) for q, s, e in zip(p, a, b)) / length ** 2, 0.0), 1.0)
            best = min(best, (math.dist(p, [s + (e - s) * k for s, e in zip(a, b)]), gone + k * length))
        gone += length
    return best[1]


def _farthest_hot(plan, rooms):
    """m of pipe from what heats the water to the end of the farthest room's own."""
    by_id, far, starts = {r.id: r for r in rooms}, 0.0, {}      # starts: {run: (how far it is where the water comes into it, where that is along it)}
    for k, run in enumerate(plan.runs):             # (what a run leaves is laid before it)
        if run.system != "hot":
            continue
        length, source = _length(run.points), None
        if run.start[0] == "open":
            z = run.points[0][2]
            source = next((_along(run.points, (*f.at, z)) for i in run.rooms if i in by_id for f in by_id[i].fixtures if f.heats),
                          0.0)
            starts[k] = (0.0, source or 0.0)
            far = max(far, source, length - source)
            continue
        before = starts.get(run.start[1])
        if before is None:
            starts[k] = (0.0, 0.0)
            continue
        at = _along(plan.runs[run.start[1]].points, run.points[0])
        gone = before[0] + abs(at - before[1])
        starts[k] = (gone, 0.0)
        if run.rooms:
            far = max(far, gone + length)
    return far


def _joined(plan, run):
    """How many pieces join a run to what it leaves: none when it goes straight on from its end (0.748), or its start."""
    kind = run.start[0]
    if kind not in ("join", "head"):
        return int(kind == "tee")
    before = plan.runs[run.start[1]].points
    before = before[1::-1] if kind == "head" else before[-2:]
    u, v = ([q - p for p, q in zip(a, b)] for a, b in (before, run.points[:2]))
    long = math.hypot(*u) * math.hypot(*v)
    return int(long < 1e-9 or sum(p * q for p, q in zip(u, v)) < 0.999 * long)


def measure(plan, rooms, levels, over=0.5):
    """(the Numbers of a pl.Plan, how much it leaves unserved). over: m a stack goes over the last storey's ceiling."""
    out, by_id = Numbers(), {r.id: r for r in rooms}
    walls = [[(z, kind) for z, kind in v.zones if kind in ("partition", "bearing")] for v in levels]
    living = [[Polygon(r.outline) for r in rooms if r.storey == k and r.use in pl.LIVING] for k in range(len(levels))]

    def through(storey, a, b):
        line = LineString([a, b])
        for polygon, kind in walls[storey]:
            if line.crosses(polygon):
                if kind == "bearing":
                    out.bearing += 1
                else:
                    out.walls += 1
        return line
    for run in plan.runs:
        out.pipe += _length(run.points)
        out.joints += len(run.points) - 2 + _joined(plan, run) + (run.into is not None)
        if run.kind == "collector":
            continue
        for a, b in zip(run.points, run.points[1:]):
            if math.dist(a[:2], b[:2]) < 1e-6:
                low, high = sorted((a[2], b[2]))
                out.slabs += sum(1 for v in levels[1:] if low < v.z < high)
                continue
            line = through(run.storey, a[:2], b[:2])
            out.living += sum(line.intersection(room).length for room in living[run.storey])
    top, foot = levels[-1].z + levels[-1].height + over, levels[0].z - pl.FOOT
    for stack in plan.stacks:
        out.pipe += top - foot
        out.slabs += len(levels) + 1
        out.through += sum(1 for r in stack.through if by_id[r].use in pl.LIVING)
    for room in rooms:
        if room.id not in plan.stack_of:
            continue
        stack = plan.stacks[plan.stack_of[room.id]]
        for f in room.fixtures:
            if f.systems & set(pl.DRAINS) and math.dist(f.at, stack.at) > 1e-6:
                out.pipe += math.dist(f.at, stack.at)
                through(room.storey, f.at, stack.at)
    out.wait = _farthest_hot(plan, rooms)
    unserved = sum(max(len(data.get("rooms", ())), 1) for code, data in plan.notes
                   if code in ("no_way", "no_line", "no_collector", "in_forbidden"))      # (0.746: a stack in a forbidden zone)
    return out, unserved


def same(a, b):
    """Whether two layouts take the same, to what the eye would tell apart."""
    return all(abs(getattr(a, c) - getattr(b, c)) < STEP.get(c, 0.5) for c in CRITERIA)


def _beats(a, b):
    """Whether `a` is at least as good as `b` in everything and better in something."""
    better = False
    for c in CRITERIA:
        gap = getattr(b, c) - getattr(a, c)
        if gap <= -STEP.get(c, 0.5):
            return False
        better = better or gap >= STEP.get(c, 0.5)
    return better


def judge(found):
    """The Candidates with what may not stand put aside — one that leaves out something another serves, or goes through
    more load-bearing walls than the usual layout (the first): no preference is worth that — and, of the others, the
    efficient ones (Pareto) marked. Two that take the same: only the first is kept."""
    least = min(c.unserved for c in found)
    allowed = found[0].numbers.bearing if found[0].unserved == least else min(
        c.numbers.bearing for c in found if c.unserved == least)
    out = []
    for c in found:
        c.refused = "unserved" if c.unserved > least else "bearing" if c.numbers.bearing > allowed else ""
        if c.refused or not any(not o.refused and same(o.numbers, c.numbers) for o in out):
            out.append(c)
    standing = [c for c in out if not c.refused]
    for c in standing:
        c.efficient = not any(_beats(o.numbers, c.numbers) for o in standing if o is not c)
    return out


def weights(profile, wants=None):
    """The Numbers a profile weighs a layout by. wants: the custom one's {priority: 0 to MOST}."""
    if profile != CUSTOM:
        return WEIGHTS[profile]
    total = list(astuple(LEAST))
    for key in WANTS:
        share = min(max(float((wants or {}).get(key) or 0.0), 0.0), MOST) / MOST
        total = [a + share * b for a, b in zip(total, astuple(ADDS[key]))]
    return Numbers(*total)


def score(numbers, by):
    """What a layout takes, in metres of pipe, by these weights: the less the better."""
    return sum(a * b for a, b in zip(astuple(numbers), astuple(by)))


def pick(found, by):
    """The Candidate of those that may stand with the least score (of equals, the first: the nearest to the usual)."""
    standing = [c for c in found if not c.refused]
    return min(standing, key=lambda c: round(score(c.numbers, by), 3)) if standing else None


def velocity(profile):
    """The water's velocity (m/s) a profile has the pipes sized for; 0: the rule's own."""
    return QUIET if profile == "performance" else 0.0
