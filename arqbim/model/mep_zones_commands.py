"""(0.746) AutoMEP's technical zones in the one registry (docs/ARQSYNTH_AUTOMEP.md §7-T): `doc.mep.zones.list` (those there are), `doc.mep.zone.add`,
`doc.mep.zone.set` and `doc.mep.zone.remove` (the architect's), `doc.mep.zones.propose` (the courettes the building asks for) and
`doc.mep.zones.state` (the networks there are against them).

A zone reserves a place and says a rule; it builds nothing, opens no slab and moves no pipe: the networks follow it when they are generated again."""

from ..core.mep import zones as zn
from ..i18n import t
from ..ifc.edit import EditRefused
from . import mep_zones as mz
from .commands import CommandError, command
from .mep_commands import LINES_MOST, _n, _names, _short, _storeys

KEEP = ""
_POINT = {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 3}
_WHAT = {"kind": {"type": "string", "enum": [KEEP] + list(zn.KINDS), "default": KEEP}, "rule": {"type": "string", "enum": [KEEP] + list(zn.RULES), "default": KEEP},
         "span": {"type": "string", "enum": [KEEP] + list(zn.SPANS), "default": KEEP}, "name": {"type": "string", "default": ""},
         "groups": {"type": "array", "items": {"type": "string", "enum": list(zn.GROUPS)}},
         "low": {"type": "number", "minimum": -20.0, "maximum": 20.0}, "high": {"type": "number", "minimum": -20.0, "maximum": 20.0},
         "outline": {"type": "array", "items": _POINT}, "storey": {"type": "string", "default": ""}}


# ---------------------------------------------------------------- words

def groups_words(groups, all_=True):
    names = [t("mep.tz.group." + g).lower() for g in zn.GROUPS if g in groups]
    return ", ".join(names) if names else t("mep.tz.all_groups") if all_ else ""


def rule_words(zone):
    """«proibida», «reservada para: gás», «preferencial (água, esgotos)»."""
    rule = t("mep.tz.rule." + zone.rule).lower()
    if zone.rule == "reserved":
        return t("mep.tz.reserved_for", groups=groups_words(zone.groups))
    return "{} ({})".format(rule, groups_words(zone.groups)) if zone.groups else rule


def where_words(doc, zone, storeys=None):
    storeys = storeys if storeys is not None else _storeys(doc)
    if zone.span == "all":
        return t("mep.tz.span.all").lower()
    name = storeys.get(zone.storey, "")
    span = t("mep.tz.own_heights", low=_n(zone.own[0], 2), high=_n(zone.own[1], 2)) if zone.span == "own" else t("mep.tz.span." + zone.span).lower()
    return "{}, {}".format(name, span) if name else span


def zone_line(doc, zone, storeys=None):
    source = {"proposed": " — " + t("mep.tz.source.proposed"), "room": " — " + t("mep.tz.source.room")}.get(zone.source, "")
    return t("mep.tz.line", name=zone.name, kind=mz.kind_name(zone.kind).lower(), rule=rule_words(zone), where=where_words(doc, zone, storeys),
             area=_n(zone.polygon.area, 2)) + source


def fault_words(doc, f):
    """A Fault in one line."""
    d = f.data
    words = {"zone": f.zone.name, "group": t("mep.tz.group." + d["group"]) if d.get("group") else "", "m": _n(d.get("m", 0.0), 2 if d.get("m", 0.0) < 10 else 1),
             "p": _n(d.get("p", 0.0), 0), "n": d.get("n", 0), "least": _n(d.get("least", 0.0), 2), "names": _names(doc, f.elements, 4)}
    code = "mep.tz.fault." + f.code
    return t(code + ".one" if f.code == "slabs" and d.get("n") == 1 else code, **words)


def proposal_lines(p, made=True):
    """What is told of one Proposal."""
    rooms = ", ".join("{} ({})".format(n, s) for n, s in p.rooms[:4]) + (" " + t("mep.more", n=len(p.rooms) - 4) if len(p.rooms) > 4 else "")
    size = "{} × {} cm".format(_n(100 * p.size[0], 0), _n(100 * p.size[1], 0))
    if p.outline is None:
        out = [t("mep.tz.no_room" + (".power" if p.what == "power" else ""), rooms=rooms, size=size)]
        for storey, what, m in p.hits[:4]:
            out.append("  " + t("mep.tz.hit", storey=storey, what=t("mep.tz.in_way." + what) if what in IN_WAY else what, cm=_n(max(100 * m, 1.0), 0)))
        return out + ["  " + t("mep.tz.adapt")]
    out = [t("mep.tz.made" if made else "mep.tz.would", name=p.name, size=size, n=p.storeys, rooms=rooms) if p.what == "water" else
           t("mep.tz.made.power" if made else "mep.tz.would.power", name=p.name, size=size, n=p.storeys)]
    if p.through:
        out.append("  " + t("mep.tz.through", rooms=", ".join("{} ({})".format(what, storey) for storey, what in p.through)))
    return out


IN_WAY = ("wall", "door", "window", "fixture", "column", "beam", "stair", "shaft")


def _refused(e):
    return CommandError("precondition", t("refuse." + e.code))


def _data(zone):
    return {"guid": zone.id, "name": zone.name, "kind": zone.kind, "rule": zone.rule, "groups": sorted(zone.groups, key=zn.GROUPS.index), "storey": zone.storey,
            "span": zone.span, "low": round(zone.low, 3), "high": round(zone.high, 3), "source": zone.source, "area": round(zone.polygon.area, 3),
            "outline": [[round(x, 4), round(y, 4)] for x, y in zone.outline]}


# ---------------------------------------------------------------- those there are

@command("doc.mep.zones.list", ("Zonas técnicas", "Technical zones"), "mep", read_only=True)
def _list(doc, p, context):
    """The technical zones of the project: the architect's, the courettes proposed and the rooms that are one by their name; each with its rule, the
    networks it is for, where it is and its heights. Changes nothing."""
    found, storeys = mz.zones(doc), _storeys(doc)
    return {"zones": [_data(z) for z in found], "words": t("mep.data.tz_list", n=len(found)) if found else t("mep.data.tz_none"),
            "lines": [zone_line(doc, z, storeys) for z in found] or [t("mep.tz.how")]}


def _outline(doc, p):
    """(the outline asked, its storey): said, or the room's."""
    if p.get("room"):
        info = doc.ifc.space_info(p["room"]) if doc.ifc.by_guid(p["room"]) is not None else None
        if info is None:
            raise CommandError("invalid_params", t("mep.tz.err.room"))
        return mz.ring_of(info["outline"]), info["storey"]
    ring = mz.ring_of(p.get("outline"))
    if ring is None:
        raise CommandError("invalid_params", t("mep.tz.err.outline"))
    return ring, p.get("storey") or doc.active_storey


def _own(p, span, before=(0.0, 2.0)):
    """The heights said for a zone of heights of its own; None: they are of no use there."""
    if span != "own":
        return None
    low = p["low"] if p.get("low") is not None else before[0]
    high = p["high"] if p.get("high") is not None else before[1]
    if high - low < 0.05:
        raise CommandError("invalid_params", t("mep.tz.err.heights"))
    return low, high


@command("doc.mep.zone.add", ("Criar zona técnica", "Make a technical zone"), "mep", params=dict(_WHAT, room={"type": "string", "default": ""}))
def _add(doc, p, context):
    """A technical zone: an outline in plan [[x, y], …] (m) on a storey — or the outline of a room —, what it is (shaft, ceiling, wall, floor, corridor,
    stairs, plant, gallery, outside, access, fire, protected, via, other), its rule (allowed, preferred, conditioned, forbidden, reserved, must) and the
    networks it is for (none: all). span: storey, ceiling, all (every storey), ground, own (low and high over the storey's floor). What is not said is as
    is usual for its kind. The networks follow it when they are generated again. One undo step."""
    outline, storey = _outline(doc, p)
    kind = p.get("kind") or "shaft"
    rule, span, groups = p.get("rule") or zn.KINDS[kind][0], p.get("span") or zn.KINDS[kind][1], p.get("groups") or ()
    if rule == "reserved" and not groups:
        raise CommandError("invalid_params", t("mep.tz.err.reserved"))
    if storey not in _storeys(doc):
        raise CommandError("invalid_params", t("mep.tz.err.storey"))
    try:
        guid = mz.add(doc, outline, kind, rule, groups, p.get("name") or None, storey, span, _own(p, span) or (0.0, 0.0))
    except EditRefused as e:
        raise _refused(e) from e
    zone = mz.by_id(doc, guid)
    return {"created": [guid], "zone": _data(zone), "words": t("mep.data.tz_added", name=zone.name), "lines": [zone_line(doc, zone), t("mep.tz.again")]}


@command("doc.mep.zone.set", ("Mudar zona técnica", "Change a technical zone"), "mep", params=dict(_WHAT, zone={"type": "string"}))
def _set(doc, p, context):
    """What is said of a zone changed; what is not said stays. One the program proposed becomes the architect's. One undo step; nothing to change: none."""
    zone = mz.by_id(doc, p["zone"])
    if zone is None or zone.source == "room":
        raise CommandError("invalid_params", t("mep.tz.err.zone"))
    outline = None
    if p.get("outline"):
        outline = mz.ring_of(p["outline"])
        if outline is None:
            raise CommandError("invalid_params", t("mep.tz.err.outline"))
    rule, groups = p.get("rule") or zone.rule, p["groups"] if p.get("groups") is not None else zone.groups
    if rule == "reserved" and not groups:
        raise CommandError("invalid_params", t("mep.tz.err.reserved"))
    if p.get("storey") and p["storey"] not in _storeys(doc):
        raise CommandError("invalid_params", t("mep.tz.err.storey"))
    span = p.get("span") or zone.span
    changed = mz.change(doc, zone.id, outline, p.get("name") or None, p.get("storey") or None, kind=p.get("kind") or None, rule=p.get("rule") or None,
                        groups=p.get("groups"), span=p.get("span") or None, own=_own(p, span, zone.own if zone.own[1] > zone.own[0] else (0.0, 2.0)))
    zone = mz.by_id(doc, zone.id)
    return {"zone": _data(zone), "settled": changed, "words": t("mep.data.tz_changed" if changed else "mep.data.tz_same", name=zone.name),
            "lines": [zone_line(doc, zone)] + ([t("mep.tz.again")] if changed else [])}


@command("doc.mep.zone.remove", ("Tirar zonas técnicas", "Remove technical zones"), "mep",
         params={"zones": {"type": "array", "items": {"type": "string"}}, "proposed": {"type": "boolean", "default": False}})
def _remove(doc, p, context):
    """These zones taken away — proposed: those the program proposed and nobody changed. Rooms and networks are left as they are. One undo step."""
    which = [z.id for z in mz.mine(doc) if z.source == "proposed"] if p["proposed"] else list(p.get("zones") or ())
    n = mz.remove(doc, which)
    return {"removed": which if n else [], "settled": bool(n), "words": t("mep.data.tz_removed", n=n) if n else t("mep.data.tz_none_removed"), "lines": []}


# ---------------------------------------------------------------- the courettes

def _propose_lines(found, made):
    out = []
    for p in found.made:
        out += proposal_lines(p, made)
    out += [t("mep.tz.already", names=", ".join(z.name for z in found.already))] if found.already else []
    if found.ground_only and found.storeys > 1:
        out.append(t("mep.tz.ground_only", n=found.ground_only))
    if found.fits:
        out += [t("mep.tz.pending"), t("mep.tz.again")]
    return out


def _none_words(found):
    code = "no_building" if not found.storeys else "one_storey" if found.storeys == 1 and found.any else "no_wet" if not found.any else "nothing"
    return t("mep.data.tz_" + code)


def _propose_preview(doc, p):
    found = mz.proposals(doc)
    return {"would_change": bool(found.fits), "words": t("mep.data.tz_would", n=len(found.fits)) if found.made else _none_words(found),
            "lines": _propose_lines(found, False)}


@command("doc.mep.zones.propose", ("Propor courettes", "Propose the courettes"), "mep", preview=_propose_preview)
def _propose(doc, p, context):
    """The courettes the building asks for (§13): one for each group of rooms with drains one over another on two storeys or more, big enough for the stack,
    the water pipes with their insulation and one more, in a corner clear of doors, windows, fixtures, columns and beams on every storey it goes through; and,
    where several dwellings share the stairs, one for the electricity and telecommunications in the common circulation. One that does not go in is not
    made: what is in its way and by how much is told. They are zones — a place reserved: no wall is drawn, no slab opened. Run again, the program's own
    that nobody changed are made again; the architect's stay. One undo step."""
    found = mz.proposals(doc)
    try:
        made = mz.apply(doc, found) if found.fits else []
    except EditRefused as e:
        raise _refused(e) from e
    short = [q for q in found.made if q.outline is None]
    words = _none_words(found) if not found.made else t("mep.data.tz_same_ones") if found.fits and not made else \
        t("mep.data.tz_proposed", n=len(found.fits), short=len(short)) if short else t("mep.data.tz_proposed_all", n=len(found.fits))
    return {"created": made, "proposals": [{"what": q.what, "name": q.name, "size": list(q.size), "storeys": q.storeys, "rooms": [n for n, _s in q.rooms],
                                            "outline": q.outline, "in_the_way": [{"storey": s, "what": w, "m": round(m, 3)} for s, w, m in q.hits]}
                                           for q in found.made],
            "settled": bool(made), "words": words, "lines": _propose_lines(found, True)}


# ---------------------------------------------------------------- the networks against them

@command("doc.mep.zones.state", ("Verificar zonas técnicas", "Check the technical zones"), "mep", read_only=True)
def _state(doc, p, context):
    """The networks there are, whoever drew them, against the technical zones: what goes through a forbidden one or one reserved for another, what goes through a
    conditioned one and is to be confirmed, the places they had to go through and do not, the stacks out of the courettes, how much of each courette is taken,
    what stands in a maintenance space, the columns and beams in a courette, the height left under a ceiling. Changes nothing."""
    r = mz.report(doc)
    if not r.zones:
        return {"zones": [], "faults": [], "words": t("mep.data.tz_none"), "lines": [t("mep.tz.how")]}
    lines = [fault_words(doc, f) for f in r.faults]
    lines = _short(lines, 2 * LINES_MOST)
    for z in r.zones:
        if z.id in r.filled:
            lines.append(t("mep.tz.filled" + (".one" if r.upright[z.id] == 1 else ""), zone=z.name, n=r.upright[z.id], p=_n(100 * r.filled[z.id], 0)))
    if not r.pieces:
        lines.append(t("mep.tz.no_networks"))
    lines.append(t("mep.tz.not_checked"))
    n = len(r.problems)
    return {"zones": [dict(_data(z), inside={g: round(m, 2) for g, m in r.inside.get(z.id, {}).items()}, uprights=r.upright.get(z.id, 0),
                           filled=round(r.filled[z.id], 3) if z.id in r.filled else None) for z in r.zones],
            "faults": [dict({k: v for k, v in f.data.items()}, code=f.code, level=f.level, zone=f.zone.id, elements=f.elements) for f in r.faults],
            "state": "conceptual", "words": t("mep.data.tz_fine", n=len(r.zones)) if not n else t("mep.data.tz_state" + (".one" if n == 1 else ""), n=n,
                                                                                                zones=len(r.zones)), "lines": lines}
