"""(0.733) What AutoMEP puts one by one in the other installations — telecommunications points, air conditioning units, solar panels,
gas appliances' fittings — and how it is known for the program's (docs/ARQSYNTH_AUTOMEP.md §7-J).

One small engine for all of them: each element says how it was made (its stamp); made again, one still as it was made is the
program's to take and make anew, one the architect moved, changed or locked stays, one he deleted does not come back, and one the
new plan has again just as it is is left where it is. A System says what is of its own; the systems are registered here, so that
locking, unlocking, taking away and bringing up to date deal with any of them. (The electrical points, the pipes and the chambers
have theirs, model/mep_electric.py, mep_water.py and mep_sewer.py: they came before and carry circuits and networks.)"""

import json
import math
from dataclasses import dataclass, field

from . import mep
from .mep_water import LOCK

MOVED = 0.005                       # m: an element this far from where it was made was moved
TURNED = 0.5                        # degrees
SAME = 0.002                        # m: an element this near where the plan has one is that one already
SYSTEMS = {}                        # key -> System, in the order they were registered


@dataclass
class System:
    key: str
    stamp: str                      # the parameter its elements' stamp is kept in, and on the building what was last made
    classes: tuple                  # the IFC classes it is made of
    kind_of: object                 # (ifc, element) -> its kind, None: not of this system
    place: object                   # (doc, object, element) -> (x, y, z, degrees)
    plan: object = None             # (doc, options) -> its plan, with `.idle`; None: it is not brought up to date by itself
    apply: object = None            # (doc, plan, label) -> what was made
    more: object = None             # (doc, everything) -> [other elements of its own that go with them], None: it has none
    tidy: object = None             # (ifc) -> what is left to be put right when its elements went
    held: object = None             # (0.742) (doc) -> its elements that go with others that stay: clearing leaves them
    as_made: object = None          # (0.741) (ifc, element, stamp) -> whether what can be changed in place is as it was made


@dataclass
class Item:
    """An element a plan asks for."""
    kind: str
    storey: str                     # its storey's GlobalId
    at: tuple                       # (x, y, z) as System.place says it
    angle: float = 0.0
    data: dict = field(default_factory=dict)        # what else makes it what it is
    name: str = ""


@dataclass
class There:
    """What of a system is in the project."""
    free: dict = field(default_factory=dict)        # {id: (kind, storey, (x, y, z), degrees, data)}: as made, to be made again
    locked: list = field(default_factory=list)
    by_hand: list = field(default_factory=list)
    theirs: list = field(default_factory=list)      # the architect's own
    dropped: list = field(default_factory=list)     # [(kind, storey, x, y)] he deleted
    options: dict = None                            # how it was asked for last


def register(system):
    SYSTEMS[system.key] = system
    return system


def loads(raw):
    try:
        found = json.loads(raw) if raw else None
    except (TypeError, ValueError):
        return None
    return found if isinstance(found, dict) else None


def stamp_of(ifc, guid, system):
    e = ifc.by_guid(guid)
    return loads(ifc._params(e).get(system.stamp)) if e is not None else None


def system_of(ifc, guid):
    """The System an element was made for by the program, or None."""
    return next((s for s in SYSTEMS.values() if stamp_of(ifc, guid, s) is not None), None)


def kept(doc, system):
    building = mep._building(doc.ifc)
    return (loads(doc.ifc._params(building).get(system.stamp)) if building is not None else None) or {}


def turned(a, b):
    return abs((float(a) - float(b) + 180.0) % 360.0 - 180.0)


def state(doc, o, e, system, stamp):
    """"locked" | "by_hand" | "free" of an element the program made."""
    ifc = doc.ifc
    if ifc._params(e).get(LOCK):
        return "locked"
    x, y, z, angle = system.place(doc, o, e)
    if stamp.get("z") is not None:                          # (its storey went up: it with it, moved by nobody)
        level = next((float(v) for g, _n, v in ifc.storeys() if g == ifc.storey_of(o.id)), stamp["z"])
        z -= level - stamp["z"]
    fine = system.kind_of(ifc, e) == stamp.get("k") and math.dist((x, y, z), stamp.get("at") or (1e9, 0, 0)) <= MOVED \
        and turned(angle, stamp.get("a") or 0.0) <= TURNED and (system.as_made is None or system.as_made(ifc, e, stamp))
    return "free" if fine else "by_hand"


def any_of(found):
    """Whether there is anything the program made in a There."""
    return bool(found.free or found.locked or found.by_hand)


def wanted(doc, system):
    """Whether the program's are there to be kept up to date — (0.739) or went away with what they stood on, deleted by nobody."""
    return any_of(there(doc, system)) or bool(kept(doc, system).get("away"))


def is_free(doc, o, e):
    """Whether an element is one the program made for one of the systems and may make again."""
    system = system_of(doc.ifc, o.id)
    return system is not None and state(doc, o, e, system, stamp_of(doc.ifc, o.id, system)) == "free"


def follow(doc, key, label):
    """A system made again, as it was asked for, after what it goes by changed: (its plan, what was made), or None — there is none of
    the program's, or nothing changed."""
    system = SYSTEMS[key]
    options, found = kept(doc, system).get("o"), None
    if options is not None and wanted(doc, system):
        found = system.plan(doc, options)
    made = None if found is None or found.idle or found.nothing else system.apply(doc, found, label)
    return None if made is None or found.idle else (found, made)      # (0.754: idle after all, when what was to be made does not go in)


def elements(doc, system):
    """[(object, element, kind)] of a system, whoever made them."""
    out = []
    for o in doc.objects.values():
        if getattr(o, "is_bim", False) and o.ifc_class in system.classes and getattr(o, "mesh", None) is not None:
            e = doc.ifc.by_guid(o.id)
            kind = system.kind_of(doc.ifc, e) if e is not None else None
            if kind is not None:
                out.append((o, e, kind))
    return out


def there(doc, system):
    """The There of a system now."""
    out, was = There(), kept(doc, system)
    for o, e, kind in elements(doc, system):
        stamp = stamp_of(doc.ifc, o.id, system)
        if stamp is None:
            out.theirs.append(o.id)
            continue
        how = state(doc, o, e, system, stamp)
        if how == "free":
            x, y, z, angle = system.place(doc, o, e)
            out.free[o.id] = (kind, o.storey, (x, y, z), angle, stamp.get("d") or {})
        else:
            (out.locked if how == "locked" else out.by_hand).append(o.id)
    out.options = was.get("o")
    made = was.get("made") or {}
    gone = [v for g, v in made.items() if doc.ifc.by_guid(g) is None]
    if not (made and len(gone) == len(made)):               # (all of them deleted: he starts again)
        out.dropped = [tuple(v) for v in (was.get("dropped") or [])] + [tuple(v) for v in gone]
    return out


def match(found, items):
    """{place in items: the element there already, just as it would be made}."""
    out, taken, near = {}, set(), {}
    for g, (kind, storey, at, angle, data) in found.free.items():
        near.setdefault((kind, storey), []).append((g, at, angle, data))
    for k, item in enumerate(items):
        for g, at, angle, data in near.get((item.kind, item.storey), ()):
            if g not in taken and math.dist(at, item.at) <= SAME and turned(angle, item.angle) <= TURNED and data == item.data:
                out[k] = g
                taken.add(g)
                break
    return out


def make(doc, system, found, items, options, label, build, after=None, drop=(), touched=(), changed=()):
    """The items made in one undo step: what the program had made and is not asked for any more goes, what is the same stays.
    build(ifc, item, k) -> the IFC element; after(ifc, [every item's GlobalId]) — what joins them —; drop: other elements to go;
    touched: elements whose data changes; changed (0.736): a list `after` adds those whose shape does to.
    ([every item's GlobalId], those made now, those removed)."""
    from .document import IfcCommand
    same, out, fresh = match(found, items), [], []
    gone = [g for g in found.free if g not in same.values()] + [g for g in drop if doc.ifc.by_guid(g) is not None]

    def action(ifc):
        levels = {g: float(z) for g, _n, z in ifc.storeys()}
        if gone:
            ifc.remove(list(gone))
        for k, item in enumerate(items):
            if k in same:
                out.append(same[k])
                continue
            e = build(ifc, item, k)
            stamp = {"k": item.kind, "at": [round(float(v), 4) + 0.0 for v in item.at], "a": round(float(item.angle), 3) + 0.0,
                     "z": round(levels.get(item.storey, 0.0), 4), "d": item.data}
            ifc._set_params(e, {system.stamp: json.dumps(stamp, sort_keys=True)})
            out.append(e.GlobalId)
            fresh.append(e.GlobalId)
        if after is not None:
            after(ifc, out)
            cmd.changed += [g for g in changed if g not in cmd.changed]
        remember(ifc, system, found, items, out, options)
    cmd = IfcCommand(label, action, touched=list(dict.fromkeys([*same.values(), *touched])), plan=False)
    doc.execute(cmd)
    doc.schedules_changed()
    return out, fresh, gone


def remember(ifc, system, found, items, guids, options):
    building = mep._building(ifc)
    if building is None:
        return
    made = {g: [i.kind, i.storey, round(float(i.at[0]), 3), round(float(i.at[1]), 3)] for g, i in zip(guids, items)}
    for g in found.locked + found.by_hand:                  # (still the program's to remember when they are deleted)
        old = (loads(ifc._params(building).get(system.stamp)) or {}).get("made") or {}
        if g in old:
            made[g] = old[g]
    ifc._set_params(building, {system.stamp: json.dumps(
        {"o": options, "made": made, "dropped": [list(v) for v in found.dropped]}, sort_keys=True)})


def clear(doc, systems, label, everything=False):
    """What the program made of these systems taken away in one undo step — what is locked or changed by hand stays (everything:
    that too). ([removed], how many of its stay)."""
    from .document import IfcCommand
    gone, stay = [], 0
    for system in systems:
        found = there(doc, system)
        with_others = set(system.held(doc)) if system.held is not None and not everything else set()
        mine = [g for g in found.free if g not in with_others] + (found.locked + found.by_hand if everything else [])
        stay += 0 if everything else len(found.locked) + len(found.by_hand) + len(with_others & set(found.free))
        gone += mine + list(system.more(doc, everything) if system.more is not None else ())
    gone = [g for g in dict.fromkeys(gone) if doc.ifc.by_guid(g) is not None]
    if not gone:
        return [], stay

    def action(ifc):
        ifc.remove(list(gone))
        building = mep._building(ifc)
        for system in systems if building is not None else ():
            if ifc._params(building).get(system.stamp):
                ifc._set_params(building, {system.stamp: ""})
        for system in systems:
            if system.tidy is not None:
                system.tidy(ifc)
    doc.execute(IfcCommand(label, action, plan=False))
    doc.schedules_changed()
    return gone, stay


def set_locked(doc, guids, on, label):
    """Those of the elements the program made for one of the systems locked as they are, or unlocked. One undo step. (how many
    changed, how many of its were among them, how many were not its)."""
    from .document import IfcCommand
    ifc, mine, other = doc.ifc, [], 0
    for guid in dict.fromkeys(guids):
        if ifc.by_guid(guid) is not None and system_of(ifc, guid) is not None:
            mine.append(guid)
        else:
            other += 1
    change = [g for g in mine if bool(ifc._params(ifc.by_guid(g)).get(LOCK)) != bool(on)]
    if change:
        def action(model):
            for g in change:
                model._set_params(model.by_guid(g), {LOCK: "1" if on else ""})
        doc.execute(IfcCommand(label, action, touched=change, plan=False))
    return len(change), len(mine), other
