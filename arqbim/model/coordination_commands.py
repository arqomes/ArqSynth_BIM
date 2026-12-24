"""(0.738) AutoCoordination's commands in the one registry (docs/ARQSYNTH_AUTOCOORDINATION.md): `doc.coord.pending` (one list
of what no longer goes with the model; changes nothing) and `doc.coord.update` (what can be brought up to date without
touching a decision, in one undo step). (0.745) `doc.coord.related` (what hangs on an element, and what it hangs on),
`doc.coord.impact` (what would happen if it were changed: tried and undone) and `doc.coord.change` (the change, for good).

Every result carries "words" (one line) and "lines" (the rest), in the program's language, for the panel."""

from ..core.coordination import levels as lv
from ..i18n import t
from . import coordination as co
from . import impact as im
from . import relations as rs
from .commands import CommandError, command

_MODULES = {"type": "array", "items": {"type": "string", "enum": list(lv.MODULES)}, "maxItems": len(lv.MODULES)}


def _data(asked):
    return {"rows": [r.to_dict() for r in asked.rows], "counts": lv.count(asked.rows),
            "modules": lv.states(asked.modules, asked.rows)}


@command("doc.coord.pending", ("O que está desatualizado", "What is out of date"), "coordination", read_only=True,
         params={"modules": dict(_MODULES)})
def _pending(doc, p, context):
    """Everything in the project that no longer goes with the model, in one list: finishes, furniture, structure, the
    installations («services»: what `doc.mep.update` would make again; then water and drainage, electricity,
    telecommunications, air conditioning, solar energy and gas, each by its own state), automatic dimensions and
    dimensions whose element is gone, the list of details, the written documents, the visual maps, sheets with a view that is gone. Each module is asked by its own check; one with
    nothing in the project is not asked, and one that cannot answer is told as not checked.

    Each row has a level: "conflict" (it cannot be as it is), "review" (a decision or a calculation to look at),
    "safe" (`doc.coord.update` solves it), "unknown"; its place, its elements and the automation that solves it.
    modules: only these. Not in it: the Verifier (doc.check.run) and the general clash window. Up to date never means
    calculated, verified or approved. Changes nothing."""
    asked = co.read(doc, p.get("modules"))
    return dict(_data(asked), words=co.words(asked), lines=co.lines(asked))


def _preview(doc, p):
    asked = co.read(doc, p.get("modules"))
    mine = [m for m in asked.modules if m in co.SAFELY and asked.of(m, lv.SAFE)]
    return {"would_change": bool(mine), "modules": mine, "words": t("coord.data.would", names=", ".join(
        co.module_name(m) for m in mine)) if mine else t("coord.data.nothing"),
            "lines": co.lines(asked)}


@command("doc.coord.update", ("Atualizar o que é seguro", "Update what is safe"), "coordination", preview=_preview,
         params={"modules": dict(_MODULES)})
def _update(doc, p, context):
    """What `doc.coord.pending` tells as «safe» brought up to date, in one undo step and in the order one thing follows
    from another: the finishes of the rooms finished before, the automatic dimensions as they were asked, the list of
    details, the visual maps not issued. Never touched: furniture, structure and networks (a decision or a calculation),
    what is locked, placed or changed by hand, reviewed, approved or issued — those are said. If one of them fails nothing
    is changed. Nothing to do: no undo step. The result has what is left to look at. modules: only these."""
    did, created, changed, removed, known = co.update(doc, p.get("modules"), context)
    asked = co.read(doc, p.get("modules"), known)
    n = lv.count(asked.rows)
    words = t("coord.data.updated", names=", ".join(co.module_name(m).lower() for m in did)) if did \
        else t("coord.data.nothing")
    if n["conflict"] or n["review"]:
        words += t("coord.data.left", conflict=n["conflict"], review=n["review"])
    return dict(_data(asked), created=created, changed=changed, removed=removed, updated=list(did), words=words,
                lines=list(did.values()) + co.lines(asked))


# ---------------------------------------------------------------- (0.745) what hangs on an element, and what a change would do

_ELEMENTS = {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 200}
_CHANGE = {"elements": dict(_ELEMENTS), "change": {"type": "string", "enum": list(im.KINDS), "default": im.MOVE},
           "dx": {"type": "number", "default": 0.0}, "dy": {"type": "number", "default": 0.0},
           "dz": {"type": "number", "default": 0.0}, "type": {"type": "string"}}


@command("doc.coord.related", ("O que depende do elemento", "What hangs on the element"), "coordination", read_only=True,
         params={"elements": dict(_ELEMENTS)}, required=("elements",))
def _related(doc, p, context):
    """What hangs on these elements (or rooms), straight («direct») or through others («indirect», with the one it goes
    through), the dimensions, details, documents, maps, schedules, sheets, notes and circuits they are in («documents»), and what
    they hang on themselves («depends_on»).

    Each has how it is tied: "follows" (it changes by itself with it), "update" (a command brings it up to date), "review" (to be
    looked at), "reads" (it reads the model: nothing to do), "beside" (only told). Changes nothing."""
    guids = list(dict.fromkeys(p["elements"]))
    for g in guids:
        e = doc.ifc.by_guid(g)
        if e is None or not e.is_a("IfcProduct"):
            raise CommandError("missing", t("coord.im.err.missing", name=g))
    found = rs.Found(doc, guids)
    return dict(found.to_dict(), words=rs.words(found), lines=rs.lines(found))


def _asked(p):
    return im.Change(p["change"], tuple(dict.fromkeys(p["elements"])), (float(p["dx"]), float(p["dy"]), float(p["dz"])),
                     p.get("type") or "")


@command("doc.coord.impact", ("O que acontece se mudar", "What happens if it changes"), "coordination", read_only=True,
         params=dict(_CHANGE), required=("elements",))
def _impact(doc, p, context):
    """What a change would do before it is made: it is tried for real and undone, nothing of it stays. change: "move" (dx, dy,
    dz, metres), "delete" or "type" (type: a catalogue key of the same kind of element).

    The result has what would change by itself, what would go, the rooms' areas, the dimensions' values and the quantities before
    and after, what the list of what is out of date would have that it does not have now («worse», each with its level and key;
    «conflicts»: the keys of the new conflicts), what no module checks by itself («to_look_at»), the sheets that show it and the
    modules a command brings up to date after it («safe»). Refused — a locked element, a locked dimension, a change that does
    nothing — with the reason. Takes seconds in a large project."""
    found = im.impact(doc, _asked(p))
    return dict(found.to_dict(), words=im.summary(found), lines=im.lines(found))


def _would(doc, p):
    found = im.impact(doc, _asked(p))
    return {"would_change": True, "words": im.summary(found), "lines": im.lines(found), "conflicts": [
        im.row_key(r) for r in found.conflicts()], "safe": found.safe()}


@command("doc.coord.change", ("Alterar e atualizar", "Change and update"), "coordination", preview=_would,
         params=dict(_CHANGE, update={"type": "array", "items": {"type": "string", "enum": sorted(co.SAFELY)}, "default": []},
                     accept={"type": "array", "items": {"type": "string"}, "default": []}), required=("elements",))
def _change(doc, p, context):
    """The change of `doc.coord.impact` made for good and, after it, these modules (update: of its «safe» ones) brought up to
    date, all in one undo step. A change that would put something new in conflict is not made — nothing is changed — unless every
    one of those conflicts is accepted by its key (accept: the keys `doc.coord.impact` gives); there is no accepting them all at
    once. What is to be reviewed is said, never done."""
    found = im.make(doc, _asked(p), p["update"], p["accept"], context, getattr(doc, "_tried", None))
    done = [t("coord.im.done")] + list(found.did.values())
    return dict(found.to_dict(), changed=list(found.change.elements) if found.change.kind != im.DELETE else [],
                removed=list(found.change.elements) if found.change.kind == im.DELETE else [], updated=list(found.did),
                words=im.summary(found), lines=done + im.lines(found))
