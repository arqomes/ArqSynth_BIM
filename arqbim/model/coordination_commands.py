"""(0.737) AutoCoordination's commands in the one registry (docs/ARQSYNTH_AUTOCOORDINATION.md): `doc.coord.pending` (one list
of what no longer goes with the model; changes nothing) and `doc.coord.update` (what can be brought up to date without
touching a decision, in one undo step).

Every result carries "words" (one line) and "lines" (the rest), in the program's language, for the panel."""

from ..core.coordination import levels as lv
from ..i18n import t
from . import coordination as co
from .commands import command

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
