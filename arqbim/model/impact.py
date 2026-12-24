"""(0.745) AutoCoordination: what would happen if this were changed (docs/ARQSYNTH_AUTOCOORDINATION.md §4-C).

Nothing is guessed. The change is really made, inside a trial that is undone (Document.trial): what it says is what the program
does — the walls that stretch, the finishes laid again, the rooms' new areas, the dimensions' new values — and what the list of
what is out of date (model/coordination.py) would have that it does not have now. The project, its undo list and its journal are
left as they were.

`make` does it for good, with what is safe brought up to date after it if that is asked, in one undo step. What the change puts in
conflict is never accepted by itself: it is done only when whoever asks says those conflicts are accepted, and otherwise undone."""

import time
from dataclasses import dataclass, field, replace

import numpy as np

from ..core.coordination import levels as lv
from ..core.coordination import relations as rl
from ..core.coordination import watch as wt
from ..i18n import lang, t
from . import bim, controls
from . import coordination as co
from . import coordination_watch as cw
from . import relations as rs
from .commands import CommandError

MOVE, DELETE, TYPE = "move", "delete", "type"
KINDS = (MOVE, DELETE, TYPE)
SAME = 1e-4                 # m, m², m³: a shape this near another is the same
AREA = 0.005                # m²: a room's area this near is the same (two decimals are told)
LEAST = 1e-4                # m: a move shorter than this is none


@dataclass(frozen=True)
class Change:
    kind: str
    elements: tuple
    delta: tuple = (0.0, 0.0, 0.0)      # MOVE: metres along x, y, z
    type: str = ""                      # TYPE: the catalogue's key

    def words(self, doc):
        names = co._short([rs.name_of(doc, g) for g in self.elements])
        if self.kind == MOVE:
            way = ", ".join("{} {} m".format(axis, _number(v, 3, True)) for axis, v in zip("XYZ", self.delta) if abs(v) >= LEAST)
            return t("coord.im.move", names=names, way=way)
        if self.kind == TYPE:
            spec = _specs().get(self.type)
            return t("coord.im.type", names=names, type=_type_name(spec) if spec is not None else self.type)
        return t("coord.im.delete", names=names)


@dataclass
class Impact:
    """What a change does."""
    change: Change
    words: str = ""
    shaped: dict = field(default_factory=dict)      # {group: [(element, its name, its storey)]} changed by themselves
    gone: dict = field(default_factory=dict)        # …gone with it (the elements asked for are not told)
    made: dict = field(default_factory=dict)        # …made by it
    rooms: list = field(default_factory=list)       # [(room, name, m² before, m² after)]
    dimensions: list = field(default_factory=list)  # [(what it measures now, what it would, where)]
    worse: list = field(default_factory=list)       # [Row] the list would have that it does not have now
    solved: list = field(default_factory=list)      # [Row] it would not have any more
    review: list = field(default_factory=list)      # [Link] what nobody checks by itself and is to be looked at
    quantities: list = field(default_factory=list)  # [(what, unit, before, after)]
    sheets: list = field(default_factory=list)      # [Shown]
    notes: list = field(default_factory=list)       # what is to be said of the change itself
    did: dict = field(default_factory=dict)         # {module: words} brought up to date with it
    seconds: float = 0.0
    before: dict = field(default_factory=dict)      # {module: Asked} what the list said before
    state: object = None                            # the project's when it was tried (Document.state): good only while it is the same

    def conflicts(self):
        return [r for r in self.worse if r.level == lv.CONFLICT]

    def safe(self):
        """The modules that a command brings up to date after the change, in the order it does."""
        return [m for m in lv.MODULES if any(r.module == m and r.level == lv.SAFE for r in self.worse)]

    def to_dict(self):
        def things(groups):
            return {group: [{"element": g, "name": name, "storey": storey} for g, name, storey in rows] for group, rows in groups.items()}
        return {"change": {"kind": self.change.kind, "elements": list(self.change.elements), "delta": list(self.change.delta),
                           "type": self.change.type},
                "follows": things(self.shaped), "gone": things(self.gone), "made": things(self.made),
                "rooms": [{"room": g, "name": n, "before": round(a, 3), "after": round(b, 3)} for g, n, a, b in self.rooms],
                "dimensions": [{"before": round(a, 4), "after": round(b, 4), "view": v} for a, b, v in self.dimensions],
                "quantities": [{"what": a, "which": b, "unit": u, "before": round(x, 3), "after": round(y, 3)}
                               for a, b, u, x, y in self.quantities],
                "worse": [dict(r.to_dict(), key=row_key(r)) for r in self.worse], "solved": [r.to_dict() for r in self.solved],
                "to_look_at": [k.to_dict() for k in self.review],
                "sheets": [{"uid": s.uid, "number": s.number, "name": s.name, "sure": s.sure} for s in self.sheets],
                "safe": self.safe(), "conflicts": [row_key(r) for r in self.conflicts()], "notes": list(self.notes)}


# ---------------------------------------------------------------- the change

def _specs():
    from ..ifc import catalog
    return {**{s.key: s for s in catalog.types()}, **{s.key: s for s in catalog.openings()}}


def _type_name(spec):
    return spec.name_pt if lang() == "pt" else spec.name_en


def types_for(doc, guid):
    """[(key, name)] the catalogue's types an element can be changed to (its own kind's), () when it has none."""
    o = doc.get(guid)
    if o is None or not o.is_bim:
        return ()
    kind = {"IfcDoor": "door", "IfcWindow": "window"}.get(o.ifc_class) or doc.ifc.kind_of(guid)
    kind = "wall" if kind == "curved_wall" else kind
    if kind == "steel_member":                          # (a steel piece: any steel section)
        return tuple((k, _type_name(s)) for k, s in _specs().items() if getattr(s, "section", None))
    return tuple((k, _type_name(s)) for k, s in _specs().items() if s.kind == kind)


def check(doc, change):
    """Whether the change can be asked of the project at all: CommandError when not."""
    if change.kind not in KINDS:
        raise CommandError("invalid", t("coord.im.err.kind"))
    if not change.elements:
        raise CommandError("nothing", t("coord.im.err.none"))
    for g in change.elements:
        o, e = doc.get(g), doc.ifc.by_guid(g)
        if o is None and e is not None and e.is_a("IfcSpace"):
            raise CommandError("room", t("coord.im.err.room", name=rs.name_of(doc, g)))
        if o is None or not getattr(o, "is_bim", False):
            raise CommandError("missing", t("coord.im.err.missing", name=str(g)))
    held = [g for g in change.elements if controls.has(doc, g, "locked")]
    if held:
        raise CommandError("locked", t("coord.im.err.locked", names=co._short([rs.name_of(doc, g) for g in held])))
    if change.kind == MOVE and max(abs(float(v)) for v in change.delta) < LEAST:
        raise CommandError("nothing", t("coord.im.err.still"))
    if change.kind == TYPE:
        spec = _specs().get(change.type)
        for g in change.elements:
            if spec is None or change.type not in {k for k, _n in types_for(doc, g)}:
                raise CommandError("invalid", t("coord.im.err.type", name=rs.name_of(doc, g)))


def _do(doc, change):
    """The change itself, as the hand would do it: ValueError (with why) when the program refuses."""
    ids = list(change.elements)
    if change.kind == DELETE:
        bim.delete(doc, ids)
        return
    if change.kind == TYPE:
        spec = _specs()[change.type]
        for g in ids:
            if doc.get(g) is not None:
                bim.set_type(doc, g, spec)
        return
    delta = np.asarray(change.delta, dtype=float)
    fillings = [g for g in ids if bim.is_filling(doc, g)]
    others = [g for g in ids if g not in fillings]
    if others:
        matrix = np.eye(4)
        matrix[:3, 3] = delta
        bim.transform_objects(doc, others, matrix, t("coord.im.cmd"))
    for g in fillings:                                  # (one whose wall goes too has already gone with it)
        if doc.ifc.host_wall(g) not in others:
            bim.slide_filling(doc, g, delta)


def refusal(exc):
    """Why the program would not do it, in words."""
    try:
        from .dim_locks import LockRefused
    except ImportError:                                 # pragma: no cover
        LockRefused = ()
    if isinstance(exc, LockRefused):
        return str(exc) or t("coord.im.err.dimension")
    return str(exc) or type(exc).__name__


# ---------------------------------------------------------------- what an element is, to be compared

def signature(mesh):
    """A shape in a few numbers — its box, its faces' area, middle and spread —: two meshes of the same thing have the same
    ones, however they are cut into triangles."""
    verts, tris = np.asarray(getattr(mesh, "verts", ()), dtype=float), np.asarray(getattr(mesh, "tris", ()), dtype=int)
    if not len(verts) or not len(tris):
        return np.zeros(13)
    a, b, c = (verts[tris[:, k]] for k in range(3))
    areas = np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2.0
    total = float(areas.sum())
    middle = (areas[:, None] * (a + b + c) / 3.0).sum(axis=0) / (total or 1.0)
    # (∫x² over a triangle: the mean of the squares of its sides' middles)
    spread = sum(((p + q) / 2.0 - middle) ** 2 for p, q in ((a, b), (b, c), (c, a))) / 3.0
    spread = np.sqrt((areas[:, None] * spread).sum(axis=0) / (total or 1.0))
    return np.concatenate((verts.min(axis=0), verts.max(axis=0), (total,), middle, spread))


def _things(doc):
    return {o.id: (o.name, o.ifc_class, o.storey, o.mesh) for o in doc.objects.values() if getattr(o, "is_bim", False)}


def _rooms(doc):
    return {r["guid"]: (co._room(doc, r["guid"]) or t("coord.rel.room"), float(r["area"]))
            for g, _n, _z in doc.storeys() for r in doc.ifc.spaces(g)}


def _dims(doc):
    """[(the dimension, what it measures now)] of those that hang on something."""
    from . import dim_edit
    out = []
    for d in doc.dimensions:
        if any(d.refs):
            try:
                out.append((d, dim_edit.measured(doc, d)))
            except (ValueError, KeyError, TypeError):
                continue
    return out


COUNTED = ("walls", "slabs", "roofs", "columns", "doors", "windows")
UNIT = {"length": "m", "area": "m²", "projected": "m²", "volume": "m³"}


def _quantities(doc):
    """{(what, which): (unit, how much)} as the project's own tables tell it."""
    from . import schedules
    out = {}
    for category in COUNTED:
        rows = schedules.rows(doc, category)
        if not rows:
            continue
        name = t("sched.cat." + category)
        for column, value in schedules.totals(rows, category).items():
            if column == "count":
                out[name, t("coord.im.count")] = ("", float(value))
            elif column in UNIT and value is not None:
                out[name, t("sched.col." + column).lower()] = (UNIT[column], float(value))
    for r in schedules.covering_rows(doc):
        for column, unit in (("area", "m²"), ("pieces", "")):
            if r[column] and (column != "pieces" or r["pieces"] > 1):     # (a coat of paint is not counted in pieces)
                key = (r["finish_type"] or r["name"], t("sched.col." + column).lower())
                out[key] = (unit, out.get(key, (unit, 0.0))[1] + float(r[column]))
    return out


def _number(value, digits=2, sign=False):
    text = ("{:+.{}f}" if sign else "{:.{}f}").format(value, digits)
    return text.replace(".", ",") if lang() == "pt" else text


def _told(doc, things, elements):
    """{group: [(element, its name, its storey's name)]} of these, in the order the groups are told."""
    out = {}
    for g in elements:
        name, cls, storey, _mesh = things[g]
        out.setdefault(rl.group_of(cls), []).append((g, name or cls[3:], co._storey_name(doc, storey)))
    return {group: sorted(out[group], key=lambda x: (x[2], x[1])) for group in rl.GROUPS if group in out}


# ---------------------------------------------------------------- the trial

class _Quiet:
    """The project's journal of commands left as it was: what is asked of the modules here is not something the architect ran."""

    def __init__(self, doc):
        self.doc = doc

    def __enter__(self):
        self.before = list(getattr(self.doc, "command_log", None) or ())

    def __exit__(self, *_exc):
        log = getattr(self.doc, "command_log", None)
        if log is not None:
            log[:] = self.before


def _read(doc, modules, known=None, say=None):
    out = {}
    for m in lv.MODULES:
        if m in modules:
            if say is not None:
                say(co.module_name(m))
            out[m] = (known or {}).get(m) or co.read(doc, (m,))
    return out


def _rows(read):
    return [r for asked in read.values() for r in asked.rows]


def _type_of(doc, guid):
    import ifcopenshell.util.element as ue
    type_ = ue.get_type(doc.ifc.by_guid(guid))
    return type_.GlobalId if type_ is not None else None


def _differs(before, after):
    return before[2] != after[2] or not np.allclose(signature(before[3]), signature(after[3]), rtol=0, atol=SAME)


def impact(doc, change, known=None, say=None):
    """What the change would do: Impact. CommandError when it cannot be made — with the program's own reason — or would change
    nothing. known: {module: Asked} already read of the project as it is now (the panel's): not read again. say(text): told what
    is being looked at (this takes seconds)."""
    check(doc, change)
    start = time.perf_counter()
    asked = set(change.elements)
    out = Impact(change, change.words(doc))
    with _Quiet(doc):
        relations = rs.of(doc)
        links = [k for g in change.elements for k in (*relations.down(g), *relations.papers(g)) if k.guid not in asked]
        things, rooms, dims, quantities = _things(doc), _rooms(doc), _dims(doc), _quantities(doc)
        types = {g: _type_of(doc, g) for g in asked} if change.kind == TYPE else {}
        with doc.trial(unseen=True):
            doc.fixtures_followed = None
            try:
                _do(doc, change)
            except (ValueError, RuntimeError, KeyError) as exc:
                raise CommandError("refused", t("coord.im.err.refused", why=refusal(exc)))
            touched, removed = (set(v) for v in doc._unseen)
            now = _things(doc)
            ids = {g for g in touched | removed if g in things or g in now}
            shaped = [g for g in ids if g in things and g in now and g not in asked and _differs(things[g], now[g])]
            if not shaped and all(g in now and not _differs(things[g], now[g]) and (g not in types or types[g] == _type_of(doc, g))
                                  for g in asked):
                raise CommandError("nothing", t("coord.im.err.same") + (t("coord.im.err.along") if change.kind == MOVE and any(
                    bim.is_filling(doc, g) for g in asked) else ""))
            if change.kind == MOVE:
                out.notes = _short_of(doc, change, things, now) + _pipes_of(doc)
            gone, made = [g for g in things if g not in now and g not in asked], [g for g in now if g not in things]
            changed = [*shaped, *gone, *made, *asked]
            out.shaped, out.gone, out.made = _told(doc, now, shaped), _told(doc, things, gone), _told(doc, now, made)
            for g, (name, area) in _rooms(doc).items():
                before = rooms.pop(g, None)
                if before is None or abs(before[1] - area) >= AREA:
                    out.rooms.append((g, name, before[1] if before else 0.0, area))
            out.rooms += [(g, name, area, 0.0) for g, (name, area) in rooms.items()]
            _measures(doc, dims, out)
            for key, (unit, value) in _quantities(doc).items():
                before = quantities.pop(key, (unit, 0.0))[1]
                if abs(value - before) >= AREA:
                    out.quantities.append((*key, unit, before, value))
            out.quantities += [(*key, unit, value, 0.0) for key, (unit, value) in quantities.items() if value]
            marks = {g for g in touched if isinstance(g, str) and g not in things and g not in now}
            classes = {(now.get(g) or things.get(g))[1] for g in ids | asked}
            modules = wt.touched(classes, any(not isinstance(g, str) for g in touched), marks & cw.ALL_MARKERS)
            after = _read(doc, modules, say=say)
        out.before = _read(doc, modules, known, say)
        out.worse, out.solved = rl.compare(_rows(out.before), _rows(after))
        held = [rs.name_of(doc, g) for g in (*shaped, *gone) if rs.locked(doc, g)]
        if held:                                        # (the program does it when the change is made by hand too: it is said)
            out.notes.append(t("coord.im.note.locked", names=co._short(held)))
        out.review = _unchecked(doc, change, links, out, set(changed))
        places = [(g, x[1], tuple({y[2] for y in (things.get(g), now.get(g)) if y and y[2]})) for g in changed
                  if (x := now.get(g) or things.get(g))]
        out.sheets = cw.sheets_showing(doc, places)
    out.seconds, out.state = time.perf_counter() - start, doc.state()
    doc._tried = out                                    # (`make`, right after: not tried twice)
    return out


def _pipes_of(doc):
    """(0.752) What is to be said of the pipes of the fixtures moved: those that would stay, and why; what the others would go through."""
    got = doc.fixtures_followed
    if got is None:
        return []
    return [t("mep.watch.why", names=rs.name_of(doc, g), why=why) + "." for g, why in got.behind.items()] \
        + [t("mep.watch.cross", names=rs.name_of(doc, g), what=what) + "." for g, what in got.crossed.items()]


def _short_of(doc, change, things, now):
    """What is to be said of a door or a window that did not go as far as it was asked: it only slides along its wall, up to its
    end."""
    out, asked = [], float(np.linalg.norm(change.delta))
    for g in change.elements:
        if g in now and bim.is_filling(doc, g) and doc.ifc.host_wall(g) not in change.elements:
            went = float(np.linalg.norm(signature(now[g][3])[:3] - signature(things[g][3])[:3]))
            if _number(went) != _number(asked):
                out.append(t("coord.im.note.along", name=things[g][0], went=_number(went), asked=_number(asked)))
    return out


def _unchecked(doc, change, links, out, changed):
    """[Link] what is tied straight to the elements, is to be looked at, and no module looks at by itself."""
    def reads(*modules):
        return any(m in out.before and out.before[m].modules for m in modules)

    told, seen, moved = {g for r in out.worse for g in r.elements} | changed, {}, {x[0] for x in out.rooms}
    services = any(rl.group_of(doc.get(g).ifc_class) == "services" for g in change.elements)
    for k in links:
        if k.guid in (changed if k.group == "rooms" else told):
            continue
        if k.group == "rooms":                          # (a wall gone: the program keeps the rooms on its two sides as they are)
            keep = change.kind == DELETE and k.how == rl.FOLLOWS and k.guid not in moved
        elif k.how != rl.REVIEW:
            keep = False
        elif k.group == "furniture":
            keep = not reads("furniture")
        elif k.group == "services":
            made = any(str(key).startswith("AutoMEP") for key in doc.ifc._params(doc.ifc.by_guid(k.guid)))
            keep = not (made and reads("services")) and not (services and reads("networks"))
        elif k.group == "sets":
            keep = not reads("electricity")
        else:
            keep = k.group == "notes" or bool(k.guid)
        if keep:
            seen.setdefault(k.key(), k)
    return sorted(seen.values(), key=lambda k: rl.GROUPS.index(k.group))


def _measures(doc, dims, out):
    from . import dim_edit
    here = {id(d) for d in doc.dimensions}
    for d, before in dims:
        if id(d) not in here or before is None:
            continue
        try:
            after = dim_edit.measured(doc, d)
        except (ValueError, KeyError, TypeError):
            after = None
        if after is not None and abs(after - before) >= 1e-3:
            out.dimensions.append((before, after, _view_name(doc, d.view)))


def _view_name(doc, view):
    if view[0] == "plan":
        return next((n for g, n, _z in doc.storeys() if g == view[1]), "")
    return getattr(doc.detail(view[-1]), "name", "") if view[0] == "detail" else str(view[-1])


# ---------------------------------------------------------------- for good

def make(doc, change, update=(), accept=(), context=None, tried=None):
    """The change made, and these modules (of the safe ones) brought up to date after it: the Impact, with what was done. To be
    called inside a transaction (commands): whatever is raised, nothing is left of it. accept: the keys (row_key) of the new
    conflicts the architect accepts, one by one; any other, and the change is not made. tried: the Impact already worked out,
    used when the project has not changed since."""
    if tried is None or tried.change != change or tried.state != doc.state():
        tried = impact(doc, change)
    _accepted(tried.conflicts(), accept)
    try:
        _do(doc, change)
    except (ValueError, RuntimeError, KeyError) as exc:
        raise CommandError("refused", t("coord.im.err.refused", why=refusal(exc)))
    modules = [m for m in tried.safe() if m in update]
    if modules:
        did = co.update(doc, modules, context)[0]
        with _Quiet(doc):
            left, solved = rl.compare(_rows(tried.before), _rows(_read(doc, set(tried.before))))
        tried = replace(tried, did=did, worse=left, solved=solved)
        _accepted(tried.conflicts(), accept)            # (one that bringing up to date would make: not accepted either)
    return tried


def _accepted(rows, accept):
    left = [r for r in rows if row_key(r) not in accept]
    if left:
        raise CommandError("conflicts", t("coord.im.err.conflicts", n=len(left), what="; ".join(
            r.text + (" ({})".format(r.place) if r.place else "") for r in left[:co.TOLD])))


def row_key(row):
    """What a conflict is known by when it is accepted: its module, its kind, its place and what it says — two conflicts of a kind
    in one place are two to accept."""
    return "{}:{}:{}:{}".format(row.module, row.code, row.place, row.text)


# ---------------------------------------------------------------- in words

def lines(found):
    """The impact for people: what cannot be first, then what is to be looked at, then what goes by itself."""
    out = list(found.notes)

    def told(title, texts):
        if texts:
            out.append(title)
            out.extend("  " + x for x in texts)

    def row(r):
        return "{} — {}{}".format(co.module_name(r.module), r.text, " ({})".format(r.place) if r.place else "")

    for level in lv.ORDER:
        told(t("coord.im.worse." + lv.NAMES[level]), [row(r) for r in found.worse if r.level == level])
    told(t("coord.im.review"), group_lines({link.group: [k for k in found.review if k.group == link.group] for link in found.review}))
    told(t("coord.im.solved"), [row(r) for r in found.solved])
    told(t("coord.im.gone"), group_lines(found.gone))
    told(t("coord.im.shaped"), group_lines(found.shaped))
    told(t("coord.im.made"), group_lines(found.made))
    told(t("coord.im.rooms"), [room_line(x) for x in found.rooms])
    told(t("coord.im.dimensions"), dimension_lines(found.dimensions))
    told(t("coord.im.quantities"), [quantity_line(x) for x in found.quantities])
    told(t("coord.im.sheets"), [sheet_line(s) for s in found.sheets])
    return out


def group_lines(groups):
    """«Paredes: Parede 2, Parede 4» of {group: [(element, name, storey)] or [Link]}."""
    return ["{}: {}".format(t("coord.group." + group), co._short([getattr(x, "text", None) or x[1] for x in things]))
            for group, things in groups.items()]


def room_line(x):
    _g, name, before, after = x
    before, after = round(before, 2), round(after, 2)
    if not after:
        return t("coord.im.room_gone", name=name, before=_number(before))
    return t("coord.im.room", name=name, before=_number(before), after=_number(after), by=_number(after - before, 2, True))


def dimension_lines(dims):
    """The same values once, with how many dimensions have them."""
    count = {}
    for before, after, place in dims:
        key = (_number(before), _number(after), place)
        count[key] = count.get(key, 0) + 1
    return [t("coord.im.dimension", before=b, after=a) + (" ({})".format(p) if p else "") + (" × {}".format(n) if n > 1 else "")
            for (b, a, p), n in count.items()]


def quantity_line(x):
    what, which, unit, before, after = x
    digits = 2 if unit else 0
    before, after = round(before, digits), round(after, digits)         # (the difference is of the numbers told)
    unit = " " + unit if unit else ""
    return "{} — {}: {} → {}{} ({})".format(what, which, _number(before, digits), _number(after, digits), unit,
                                            _number(after - before, digits, True))


def sheet_line(s):
    text = " ".join(x for x in (s.number, s.name) if x)
    return text if s.sure else t("coord.im.sheet_may", name=text)


def summary(found):
    """One line: what weighs."""
    n = {name: sum(1 for r in found.worse if r.level == level) for level, name in lv.NAMES.items()}
    follow = sum(len(v) for part in (found.shaped, found.gone, found.made) for v in part.values())
    out = [found.words]
    if n["conflict"]:
        out.append(t("coord.im.sum.conflict", n=n["conflict"]))
    if n["review"]:
        out.append(t("coord.im.sum.review", n=n["review"]))
    if n["safe"]:
        out.append(t("coord.im.sum.safe", n=n["safe"]))
    out.append(t("coord.im.sum.follow", n=follow) if follow else t("coord.im.sum.alone"))
    return " ".join(out)
