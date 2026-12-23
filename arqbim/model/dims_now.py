"""(0.737) Whether the automatic dimensions of the plans are still those the program would make
(docs/ARQSYNTH_AUTOCOORDINATION.md §4) — a wall moved takes its dimensions along, but a window more, a wall more or a room
divided are not in them until they are placed again.

What is compared is what they MEASURE: string by string (a row of a side, a room's width or depth), the points along the
line. Where the line stands, its type and its words are not — a string dragged elsewhere is not outdated.

Never counted, never touched:
- a string the architect changed (a witness line taken off, a piece added), dragged for one room or one side with the
  one-click tool, or deleted: it is his;
- one placed before 0.737, when how it was asked was not kept, and that is not what the project's profile would make now:
  the program cannot tell — «unknown», said so."""

from dataclasses import dataclass, field

import numpy as np

from . import auto_dims, dims_again
from . import dimensions as dims_model

CURRENT, STALE, UNKNOWN = "current", "stale", "unknown"
NEAR = 0.002                    # m: two points measured this near are the same


@dataclass
class Plan:
    """The automatic dimensions of one kind in one plan, as they stand."""
    storey: str
    kind: str                   # "exterior" | "interior:size" | "interior:walls"
    state: str = CURRENT
    new: list = field(default_factory=list)         # names (tag, row) of the strings the program would add,
    gone: list = field(default_factory=list)        # …take away,
    changed: list = field(default_factory=list)     # …make otherwise
    remove: list = field(default_factory=list)      # the dimensions to take away and to add (dims_again.merge)
    add: list = field(default_factory=list)
    lost: int = 0               # things the architect did to them that could not be kept
    asked: dict = field(default_factory=dict)       # how they were asked, as it is kept

    @property
    def rooms(self):
        """How many rooms (or sides) differ."""
        return len({tag for tag, _row in self.new + self.gone + self.changed})


def kind_of(dim):
    """The kind of automatic dimension one is, or None: drawn by hand, or made by something else."""
    tag = dim.tag or ""
    if tag.startswith(auto_dims.EXTERIOR_TAGS):
        return "exterior"
    if tag.startswith("int:walls:"):
        return "interior:walls"
    return "interior:size" if tag.startswith(("int:size:", "room:")) else None


def _make(doc, storey, kind, asked):
    from .doc_commands import _scale
    scale = _scale(doc, ("plan", storey))
    if kind == "exterior":
        return auto_dims.exterior(doc, storey, asked["preference"], tuple(asked["rows"]), asked["openings"], scale,
                                  style=asked.get("style"))
    return auto_dims.interior(doc, storey, None, asked["preference"], kind.split(":")[1], asked["directions"],
                              asked["openings"], scale, asked.get("style"), every=True)


def _ways(doc, kind):
    """How they may have been asked when it was not kept: as the project's profile says, and as the tool does."""
    from . import automation
    said = (automation.profile_of(doc).settings or {}).get("dimensions") or {}
    own = {"preference": "faces", "openings": "jambs", "rows": list(auto_dims.ROWS), "directions": "both"}
    out = []
    for way in (dict(own, **{k: said[k] for k in own if said.get(k)}), own):
        if way not in out:
            out.append(way)
    return out


def _stops(doc, pieces):
    """What a string measures: (its direction (2,), the points along it, in order)."""
    way = np.asarray(pieces[0].direction, dtype=float)[:2]
    if way[0] < -1e-9 or (abs(way[0]) <= 1e-9 and way[1] < 0):
        way = -way
    found = sorted(float(np.asarray(p, dtype=float)[:2] @ way) for d in pieces for p in dims_model.ends(doc, d))
    return way, [x for k, x in enumerate(found) if k == 0 or x - found[k - 1] > NEAR]


def _same(doc, old, fresh):
    (u, a), (v, b) = _stops(doc, old), _stops(doc, fresh)
    return abs(float(u[0] * v[1] - u[1] * v[0])) < 1e-3 and len(a) == len(b) \
        and all(abs(x - y) <= NEAR for x, y in zip(a, b))


def _compare(doc, plan, strings, theirs, names, asked, known):
    """The plan's strings against those the program would make asked so: the plan filled in."""
    fresh = dims_again.as_named([d for pieces in strings + theirs for d in pieces],
                                _make(doc, plan.storey, plan.kind, asked), names)
    made = dims_again.names_of(fresh)

    def name(pieces):
        tag, _view, row = dims_again._name(pieces, names)
        return tag, row
    there = {}
    for pieces in strings:
        there.setdefault(name(pieces), []).append(pieces)
    left = {name(pieces) for pieces in theirs}
    if known:                                           # (made before and not there: the architect deleted them)
        left |= {(names.get(tag, tag), row) for tag, row in asked.get("made") or ()} - set(there)
    wanted = {name(pieces): pieces for pieces in dims_again._strings(fresh)}
    wanted = {k: v for k, v in wanted.items() if k not in left}
    plan.new = sorted(k for k in wanted if k not in there)
    plan.gone = sorted(k for k in there if k not in wanted)
    plan.changed = sorted(k for k in wanted if k in there and (len(there[k]) > 1 or not _same(doc, there[k][0], wanted[k])))
    plan.asked = dict({k: v for k, v in asked.items() if k != "made"}, made=made)
    differ = {tag for tag, _row in plan.new + plan.gone + plan.changed}
    plan.state = STALE if differ else CURRENT
    if differ:                                          # (the whole side, the whole room: its rows stand one after another)
        old = [d for k, found in there.items() if k[0] in differ for pieces in found for d in pieces]
        now = [d for k, pieces in wanted.items() if k[0] in differ for d in pieces]
        plan.remove, plan.add, told = dims_again.merge(doc, old, now, names)
        plan.lost = told["lost"]
    return plan


def _plan(doc, storey, kind, dims):
    strings, theirs, older = [], [], False
    for pieces in dims_again._strings(dims):
        if any((d.auto or {}).get("one") for d in pieces) or dims_again._recut(doc, pieces):
            theirs.append(pieces)
        else:
            strings.append(pieces)
            older = older or any(d.auto is None or d.direction is None for d in pieces)
    if not strings:
        return None                                     # (all of them his)
    if older:
        return Plan(storey, kind, UNKNOWN)
    names = auto_dims.names_now(doc, storey, dims) if kind != "exterior" else {}
    asked = dims_again.asked_of(doc, storey, kind)
    if asked is not None:
        return _compare(doc, Plan(storey, kind), strings, theirs, names, asked, True)
    for way in _ways(doc, kind):
        found = _compare(doc, Plan(storey, kind), strings, theirs, names, way, False)
        if found.state == CURRENT:
            return found
    return Plan(storey, kind, UNKNOWN)


def check(doc):
    """The automatic dimensions of every plan that has some: [Plan], from the lowest storey. Changes nothing."""
    by = {}
    for d in doc.dimensions:
        kind = kind_of(d)
        if kind is not None and d.view[0] == "plan":
            by.setdefault((d.view[1], kind), []).append(d)
    levels = [g for g, _n, _z in sorted(doc.storeys(), key=lambda s: s[2])]
    out = [_plan(doc, storey, kind, by[(storey, kind)]) for storey in levels
           for kind in ("exterior", "interior:size", "interior:walls") if (storey, kind) in by]
    return [p for p in out if p is not None]


def again(doc, plan, label):
    """An outdated plan's strings that differ made again as they were asked, the others left the ones they are. One undo
    step."""
    doc.execute(dims_again.PlaceAutomatic(plan.remove, plan.add, label, plan.storey, plan.kind, plan.asked))


def _gone(doc, ref):
    return ref is not None and doc.get(ref[0]) is None and dims_model._placed(doc, ref[0])[0] is None


def lost(doc, but=()):
    """The dimensions, whoever made them, with an end on an element that is no longer in the project — it stays where it
    was drawn and measures nothing that exists —, string by string: [[Dimension]]. but: dimensions left out (those about
    to be made again)."""
    out = {id(d) for d in but}
    found = [d for d in doc.dimensions if id(d) not in out and any(_gone(doc, r) for r in list(d.refs) + [d.vertex_ref])]
    return dims_again._strings(found)
