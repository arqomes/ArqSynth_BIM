"""(0.729) AutoMEP's alternatives on a project (docs/ARQSYNTH_AUTOMEP.md §7-F; the request's §5, §45, §46): the ways its
water and drainage can be organised laid one by one from one reading of the building, measured, those that may not stand
put aside, the one each profile of conception prefers told (core/mep/options.py) — and those few really made, sized and
measured on the pipes themselves, each in a trial that leaves the project as it was (Document.trial).

It has no engine of its own: the networks are model/mep_water.py's, their diameters model/mep_size.py's, the clashes
model/mep.py's. What it cannot measure — the cost, the energy, how long a pipe lasts — it says it does not judge.

An alternative may be kept with the project (its recipe and what it measured then, never its pipes) to be looked at or
used another day."""

import json
import math
from dataclasses import dataclass, field

from ..core.mep import budget as bq
from ..core.mep import options as op
from ..core.mep import plumbing as pl
from . import hot_water, mep, mep_budget, mep_size
from . import mep_water as mw
from .kept import Kept

STAMP = "AutoMEPAlternativas"       # the building's: the alternatives kept (JSON)
KEPT_MOST = 12
STACK = 1.5                         # m going up at a place: a stack, not a fixture's drop
WHAT = mw.WHAT
SYSTEMS = {k: tuple(s for w in v for s in (pl.DRAINS if w == "drains" else (w,))) for k, v in WHAT.items()}
NOW = "now"                         # the networks there are, as they are
CONFLICTS = ("member", "services", "in_slab")       # what has to be moved or agreed on, not only gone through
ONLY_CONS = ("thick",)              # (thin pipes are no merit of a layout: thick ones are its price)
_EXPLORED = Kept()


class Cancelled(Exception):
    """The architect gave up waiting."""


@dataclass(frozen=True)
class Recipe:
    """What makes an alternative again: how it is organised, and the water's velocity its pipes are sized for (0: the
    rule's)."""
    stacks: str = ""
    ways: str = ""
    velocity: float = 0.0

    @property
    def choice(self):
        return pl.Choice(self.stacks, self.ways)

    def values(self, what="all"):
        """The place's data it is written as (core/mep/context.LAYOUT): only of the part asked for."""
        out = {"stacks": self.stacks} if "drains" in WHAT[what] else {}
        return dict(out, ways=self.ways, velocity=self.velocity) if "cold" in WHAT[what] else out


@dataclass
class Explored:
    what: str
    place: dict                         # the place's data they were laid with
    read: object                        # mep_water.Read
    laid: int = 0                       # how many layouts were tried
    found: list = field(default_factory=list)       # [op.Candidate], the usual first; those that may not stand too
    signs: dict = field(default_factory=dict)       # {pl.Choice: its layout in one word} of every one tried

    @property
    def standing(self):
        return [c for c in self.found if not c.refused]

    def pick(self, profile, wants=None):
        return op.pick(self.found, op.weights(profile, wants)) if self.found else None

    def recipe(self, candidate, profile=""):
        velocity = op.velocity(profile) if "cold" in WHAT[self.what] else self.place["velocity"]
        return Recipe(candidate.choice.stacks, candidate.choice.ways, velocity)

    def of(self, choice):
        """The Candidate this choice lays — it or the one that takes the same —, or None."""
        return next((c for c in self.found if c.choice == choice), None) or next(
            (c for c in self.found if self.signs.get(c.choice) == self.signs.get(choice)), None)


def recipe_of(place):
    return Recipe(place.get("stacks") or "", place.get("ways") or "", float(place.get("velocity") or 0.0))


def explore(doc, what="all", values=None, step=None):
    """Every way this building's networks can be organised, measured and judged: Explored. step(done, of, what is done):
    told before each one; it may raise Cancelled. Kept until the document changes."""
    place = mw._sides(doc, values)
    key = (what, json.dumps(place, sort_keys=True))
    kept = _EXPLORED.get(doc, key)
    if kept is not Kept.MISS:
        return kept
    there = mw.read(doc, what)
    out = Explored(what, place, there)
    if not there.levels or not any(f.systems for r in there.rooms for f in r.fixtures):
        return _EXPLORED.put(doc, out, key)
    these = op.choices(there.rooms, there.levels, WHAT[what], mw.choice_of(place))
    for k, choice in enumerate(these):
        if step is not None:
            step(k, len(these), "explore")
        plan = mw.lay(there, what, dict(place, stacks=choice.stacks, ways=choice.ways), values)
        numbers, unserved = op.measure(plan.layout, there.rooms, there.levels, mw.VENT)
        out.found.append(op.Candidate(choice, plan, numbers, unserved))
        out.signs[choice] = mw._sign(plan)
    out.laid = len(these)
    out.found = op.judge(out.found)
    return _EXPLORED.put(doc, out, key)


def values_of(doc, what, values, profile, wants=None):
    """The place's data with the organisation this profile prefers here, for the part asked for: what generating with a
    profile writes. (values, Explored)"""
    found = explore(doc, what, values)
    best = found.pick(profile, wants)
    out = dict(values or {}, profile=profile, wants=dict(wants or {}) if profile == op.CUSTOM else {})
    if best is not None:
        out.update(found.recipe(best, profile).values(what))
    return out, found


# ---------------------------------------------------------------- an alternative made

@dataclass
class Made:
    """What the networks take, measured on their pipes: those the program made and the architect's together."""
    lengths: dict = field(default_factory=dict)     # {system: {diameter mm: m}}
    joints: dict = field(default_factory=dict)      # {"bend" | "tee" | "other": how many}
    stacks: int = 0                                 # places a drain comes down at
    clashes: dict = field(default_factory=dict)     # {core/mep/crossings code: how many}
    nets: list = field(default_factory=list)        # [mep_size.Net]
    unjoined: int = 0                               # fixtures with a connection left over
    needed: float = None                            # kPa at the entry — or at the tank or pump — for the farthest fixture
    wait: float = None                              # s of hot water at the fixture that waits the longest
    lines: list = field(default_factory=list)       # [(from, to, system, diameter mm)] to draw them by
    spots: list = field(default_factory=list)       # where a pipe goes into a beam, a column or another service
    bill: list = field(default_factory=list)        # (0.744) [core/mep/budget.Priced] of its pipes and their work, once the project has prices
    cost: float = None                              # what they come to over the same articles as the others; None: not to be compared
    coin: str = ""

    @property
    def pipe(self):
        return sum(m for sizes in self.lengths.values() for m in sizes.values())

    @property
    def pieces(self):
        return sum(self.joints.values())

    @property
    def conflicts(self):
        return sum(self.clashes.get(code, 0) for code in CONFLICTS)

    @property
    def thick(self):
        """The mean diameter of the water pipes (mm), weighed by their length; 0: none."""
        sizes = [(mm, m) for s in ("cold", "hot") for mm, m in self.lengths.get(s, {}).items()]
        total = sum(m for _mm, m in sizes)
        return sum(mm * m for mm, m in sizes) / total if total else 0.0


def survey(doc, what="all"):
    """The project's networks of these systems as they are now: Made."""
    read, out, wanted = mep.graph(doc), Made(), SYSTEMS[what]
    mine, upright = set(), {}                       # upright: (a drain?, its place) -> m that go up there
    for guid, node in read.nodes.items():
        if node.system not in wanted or node.kind not in ("segment", "fitting"):
            continue
        mine.add(guid)
        if node.kind == "fitting":
            kind = {2: "bend", 3: "tee"}.get(len(node.ports), "other")
            out.joints[kind] = out.joints.get(kind, 0) + 1
            continue
        a, b = (tuple(p.at) for p in node.ports[:2])
        run, mm = math.dist(a, b), round(2000.0 * node.radius)
        sizes = out.lengths.setdefault(node.system, {})
        sizes[mm] = sizes.get(mm, 0.0) + run
        out.lines.append((a, b, node.system, mm))
        if math.dist(a[:2], b[:2]) < 0.01:
            key = node.system in pl.DRAINS, round(a[0], 1), round(a[1], 1)
            upright[key] = upright.get(key, 0.0) + run
    out.stacks = sum(1 for (drain, *_at), m in upright.items() if drain and m > STACK)
    for c in mep.crossings(doc, walls=True)[0]:
        if c.a in mine or c.b in mine:
            out.clashes[c.code] = out.clashes.get(c.code, 0) + 1
            if c.code in CONFLICTS:
                out.spots.append(c.at)
    report = mep_size.report(doc, what)
    out.nets = report.nets
    needed = [n.numbers["needed_kpa"] for n in report.nets if n.numbers.get("needed_kpa") is not None]
    out.needed = max(needed) if needed else None
    waits = [w["wait"] for w in hot_water.waits(doc) if w["wait"] is not None] if "hot" in wanted else []
    out.wait = max(waits) if waits else None
    out.unjoined = sum(1 for n in read.nodes.values() if n.kind == "equipment"
                       and any(p.system in wanted and p.to is None for p in n.ports))
    if mep_budget.data(doc)["prices"]:
        out.bill, out.coin = mep_budget.laid(doc), mep_budget.currency(doc)
    return out


@dataclass
class Alternative:
    recipe: Recipe
    profiles: list                      # the profiles that prefer it; NOW among them: it is what the project has
    candidate: object = None            # op.Candidate
    made: Made = None
    pros: list = field(default_factory=list)        # [(code, its value, the worst of the others)]
    cons: list = field(default_factory=list)        # [(code, its value, the best of the others)]


@dataclass
class Compared:
    explored: Explored
    alternatives: list = field(default_factory=list)
    now: Alternative = None             # the networks there are: one of the alternatives, or apart
    best: Alternative = None            # the one recommended, and by which profile
    by: str = ""
    stay: int = 0                       # networks locked or changed by hand: as they are in them all
    unpriced: list = field(default_factory=list)    # (0.744) [core/mep/budget.Line] with no price, once the project has some

    @property
    def costed(self):
        """Whether what they cost was compared."""
        return any(a.made is not None and a.made.cost is not None for a in self.cards)

    @property
    def cards(self):
        """All there is to show, the project's own first."""
        apart = [self.now] if self.now is not None and self.now not in self.alternatives else []
        return apart + self.alternatives


def _try(doc, those, what, values, label, tell):
    """The alternatives of one layout — they differ in what their pipes are sized for — laid once, in a trial, and each
    sized and measured there: what generating it and sizing it give."""
    with doc.trial():
        values = dict(values or {}, **those[0].recipe.values(what))
        tell("make", those[0])
        mw.apply(doc, mw.plan(doc, what, values), values, label)
        if "drains" in WHAT[what]:                      # (0.731: with their chambers, as generating it puts them)
            from . import mep_sewer
            mep_sewer.follow(doc, label)
        for one in those:
            tell("size", one)
            with doc.trial():
                mep.set_settings(doc, one.recipe.values(what), label=label)
                mep_size.apply(doc, mep_size.plan(doc, what))
                one.made = survey(doc, what)


def compare(doc, what="all", values=None, profiles=op.PROFILES, wants=None, step=None, label=""):
    """The alternatives the profiles prefer, each made in a trial and measured: Compared. The networks there are now, when
    the program made some, are measured as they are. step(done, of, what is done, the profile): told before each part of
    the work; it may raise Cancelled — the project is then as it was."""
    place, count = mw._sides(doc, values), [0, 0]

    def exploring(k, n, _what):
        count[:] = [k + 1, n]
        if step is not None:
            step(k, n + 2 * len(profiles) + 1, "explore", "")       # (how many are to be made is not known yet)
    found = explore(doc, what, values, exploring)
    out, by_recipe = Compared(found), {}
    for profile in profiles:
        best = found.pick(profile, wants)
        if best is not None:
            by_recipe.setdefault(found.recipe(best, profile), (best, []))[1].append(profile)
    out.alternatives = [Alternative(r, who, c) for r, (c, who) in by_recipe.items()]
    choices = list(dict.fromkeys(a.recipe.choice for a in out.alternatives))
    networks = [(members, state) for members, state in mw.made(doc)
                if any(doc.ifc.system_of(g) in SYSTEMS[what] for g in members)]
    there, out.stay = bool(networks), sum(state != "free" for _members, state in networks)
    total = count[1] + there + len(choices) + len(out.alternatives)

    def tell(doing, one=None):
        if step is not None:
            step(count[0], total, doing, one.profiles[0] if one is not None else "")
        count[0] += 1
    if there:
        tell("now")
        recipe = recipe_of(mep.settings(doc))
        out.now = Alternative(recipe, [NOW], found.of(recipe.choice), survey(doc, what))
    with doc.trial(unseen=True):                    # (the view is not told of pipes that are only to be measured)
        for choice in choices:
            _try(doc, [a for a in out.alternatives if a.recipe.choice == choice], what, values, label, tell)
    if step is not None:
        step(total, total, "", "")
    _EXPLORED.put(doc, found, (what, json.dumps(place, sort_keys=True)))        # (as it was: the trials left nothing)
    if out.now is not None:                         # (one of them is what the project has already)
        same = next((a for a in out.alternatives if a.recipe == out.now.recipe and _equal(a.made, out.now.made)), None)
        if same is not None:
            same.profiles.append(NOW)
            out.now = same
    bills = [a.made for a in out.cards if a.made is not None]
    if any(made.bill for made in bills):
        costs, out.unpriced = bq.compare([made.bill for made in bills])
        for made, cost in zip(bills, costs or ()):
            made.cost = cost
    weigh_up(out.alternatives)
    profile = place["profile"] if place["profile"] in profiles else "balanced" if "balanced" in profiles else ""
    out.best = next((a for a in out.alternatives if profile in a.profiles), None)
    out.by = profile if out.best is not None else ""
    return out


def _equal(a, b):
    return a.joints == b.joints and abs(a.pipe - b.pipe) < 0.1 and abs(a.thick - b.thick) < 0.05


# ---------------------------------------------------------------- one against the others

def _facts(one):
    """What they are told apart by: {code: (its value, the least difference worth telling)}."""
    made, laid = one.made, one.candidate.numbers
    clashes = made.clashes
    return {
        "pipe": (made.pipe, max(2.0, 0.03 * made.pipe)),
        "joints": (made.pieces, max(3.0, 0.05 * made.pieces)),
        "walls": (clashes.get("partition", 0) + clashes.get("bearing_wall", 0), 3.0),
        "slabs": (clashes.get("slab_passage", 0), 1.0),
        "conflicts": (made.conflicts, 1.0),
        "living": (laid.living, 2.0),
        "through": (laid.through, 1.0),
        "stacks": (made.stacks, 1.0),
        "needed": (made.needed, 5.0),
        "wait": (made.wait, 2.0),
        "thick": (made.thick, 1.0),
        "unjoined": (made.unjoined, 1.0),
        "cost": (made.cost, max(1.0, 0.02 * (made.cost or 0.0))),
    }


def weigh_up(alternatives):
    """The advantages and drawbacks of each: where it is as good as the best of them, or as bad as the worst, in what
    they really differ."""
    rows = [_facts(a) for a in alternatives]
    for code in rows[0] if len(rows) > 1 else ():
        values = [r[code][0] for r in rows]
        if any(v is None for v in values):
            continue
        low, high, least = min(values), max(values), max(r[code][1] for r in rows)
        if high - low < least:
            continue
        for one, value in zip(alternatives, values):
            if value - low < least / 2 and code not in ONLY_CONS:
                one.pros.append((code, value, high))
            elif high - value < least / 2:
                one.cons.append((code, value, low))


# ---------------------------------------------------------------- those kept with the project

def kept(doc):
    """[{"name", "what", "stacks", "ways", "velocity", "profile", "pipe", "joints", "sign"}] the alternatives kept."""
    building = mep._building(doc.ifc)
    raw = doc.ifc._params(building).get(STAMP) if building is not None else None
    try:
        rows = json.loads(raw) if raw else []
    except (TypeError, ValueError):
        rows = []
    return [r for r in rows if isinstance(r, dict) and r.get("name") and r.get("what") in WHAT] \
        if isinstance(rows, list) else []


def write_kept(doc, rows, label):
    from .document import IfcCommand

    def action(ifc):
        building = mep._building(ifc)
        if building is not None:
            ifc._set_params(building, {STAMP: json.dumps(rows, sort_keys=True, ensure_ascii=False) if rows else ""})
    doc.execute(IfcCommand(label, action, plan=False))


def still(explored, row):
    """Whether a kept alternative would be laid today as it was when it was kept: nothing it depends on has changed.
    explored: of the same part of the networks."""
    sign = explored.signs.get(pl.Choice(row.get("stacks") or "", row.get("ways") or ""))
    return sign is not None and sign == row.get("sign")
