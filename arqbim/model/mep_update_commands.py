"""(0.728) `doc.mep.update` (docs/ARQSYNTH_AUTOMEP.md §7-E): what a change in the project left behind in the services put
right, and nothing else; what is not the program's to change is said."""

from ..core.mep import electrical as el
from ..i18n import t
from . import mep
from . import mep_electric as me
from . import mep_patch as mp
from . import mep_update as mu
from .commands import command
from .mep_commands import _n, _names


def _far_words(doc, these, most=6):
    far = mu.far(these)
    names = ["{} ({} cm)".format(getattr(doc.get(g), "name", "") or g, _n(100.0 * gap)) for g, gap in far.items()]
    return ", ".join(names[:most]) + (" " + t("mep.more", n=len(names) - most) if len(names) > most else "")


def _left_lines(doc, found, failed=()):
    """What is moved and not the program's to put right, by why."""
    out = []
    for state in (mu.MINE, mu.LOCKED, mu.ALONE, mu.OTHER):
        guids = list(dict.fromkeys(m.guid for m in found.moved if m.state == state))
        if guids:
            out.append(t("mep.up." + state, names=_names(doc, guids)))
    if failed:
        out.append(t("mep.up.failed", names=_names(doc, failed)))
    if found.joints:
        out.append(t("mep.up.joints", n=found.joints))
    if found.off_wall:
        out.append(t("mep.up.off_wall", names=_names(doc, found.off_wall)))
    if found.old:
        out.append(t("mep.up.old"))
    return out


def _check_lines(doc, what):
    """What is still to be looked at, in the model as it is now."""
    out = []
    if "water" in mu.WHAT[what]:
        loose = [f.elements[0] for f in mep.graph(doc).findings if f.code == "not_joined"]
        if loose:
            out.append(t("mep.up.loose", n=len(loose), names=_names(doc, loose)))
    if "electric" in mu.WHAT[what] and me._elements(doc):
        there = me.read(doc, None)
        off = [point for room in there.rooms for code, point, _over in el.faults(room) if code == "off"]
        if off:
            out.append(t("mep.el.fault.off", n=len(off), names=_names(doc, off)))
        if there.twins:
            out.append(t("mep.el.twins", names="; ".join("{} + {}".format(*pair) for pair in there.twins)))
        if there.no_room:
            out.append(t("mep.el.astray", n=len(there.no_room), names=_names(doc, there.no_room, 4)))
        bad = [r for r in (doc.ifc.circuit_report(g) for g, _name in doc.ifc.circuits()) if r["why"]]
        if bad:
            out.append(t("mep.up.circuits", names="; ".join("{} ({})".format(
                r["name"], ", ".join(t("circuit.why." + w) for w in r["why"])) for r in bad[:6])))
    return out


def _data(found):
    return {"moved": [{"element": m.guid, "port": m.port, "system": m.system, "gap_m": round(m.gap, 3), "how": m.state}
                      for m in found.moved],
            "joints_apart": found.joints, "off_wall": list(found.off_wall), "electricity_too_old": found.old}


def _nothing(found):
    return not found.made and not found.moved and not found.joints


def _preview(doc, p):
    found = mu.look(doc, p["what"], p["own"])
    if _nothing(found):
        return dict(_data(found), would_change=False, words=t("mep.data.up_none"), lines=_left_lines(doc, found))
    lines = [t("mep.up.moved", names=_far_words(doc, found.moved))] if found.moved else []
    for plan in found.water:
        change = mp.difference(plan)
        total = len(plan.read.pipes)
        lines.append(t("mep.up.would_water", n=len(change.gone) if change is not None else total, total=total))
    mine = list(dict.fromkeys(m.guid for m in found.moved if m.state == mu.BRANCH))
    if mine:
        lines.append(t("mep.up.would_branches", names=_names(doc, mine)))
    if found.chambers is not None and not found.water:  # (0.731; with pipes made again they follow them)
        lines.append(t("mep.up.would_chambers", n=len(found.chambers.new), gone=len(found.chambers.gone)))
    for plan in found.electric:
        lines.append(t("mep.up.would_electric", n=len(plan.layout.points) - len(plan.points),
                       circuits=len(plan.layout.circuits) - len(plan.circuits)))
    for system, plan in found.others:                   # (0.733)
        lines.append(t("mep.up.would_made", what=t("mep.made." + system.key), n=len(plan.items) - len(plan.same)))
    left = _left_lines(doc, found)
    return dict(_data(found), would_change=not found.idle, lines=lines + left,
                words=t("mep.data.up_would") if not found.idle else t("mep.data.up_left" if left else "mep.data.up_same"))


@command("doc.mep.update", ("Atualizar instalações", "Update the installations"), "mep", preview=_preview,
         params={"what": {"type": "string", "enum": list(mu.WHAT), "default": "all"},
                 "own": {"type": "boolean", "default": False}})
def _update(doc, p, context):
    """After a fixture, an appliance, a wall or a storey changed: the pipes, points and circuits that no longer fit made
    again, and only those — what did not change keeps its element, its diameter and what was written on it. Of a network the
    architect changed or drew on, only the branch of the fixture that moved, back to the same network and as thick as it
    was; nothing of a locked one.

    what: "all" | "water" (water and drainage) | "electric" | "telecom" (0.733) | "hvac" (0.734: the loads worked out again) |
    "solar" (0.735: the roofs, their shade and the number of panels looked at again) | "gas" (0.736: its pipes, taps and diameters).
    own: a fixture moved away from a branch the architect drew is given a new one too (without it, it is told). Only what the program generated in this project is looked at again: with
    nothing generated, nothing is. One undo step; nothing behind: none. The result says what was made again, what stayed,
    what is left to the architect and why, and what is still to be checked. It sizes nothing: `doc.mep.size` does. With
    preview: what would be made again, nothing made."""
    found = mu.look(doc, p["what"], p["own"])
    if _nothing(found):
        return dict(_data(found), created=[], removed=[], settled=False, words=t("mep.data.up_none"),
                    lines=_left_lines(doc, found) + _check_lines(doc, p["what"]))
    made = mu.apply(doc, found, p["what"], p["own"], t("mep.cmd.update"))
    lines = [t("mep.up.moved", names=_far_words(doc, found.moved))] if found.moved else []
    count, kept, created, removed = 0, 0, [], []
    for _plan, m in made.water:
        lines.append(t("mep.up.water_whole" if m.whole else "mep.up.water", pipes=len(m.pipes), kept=m.kept))
        count, kept = count + len(m.pipes), kept + m.kept
        created, removed = created + m.pipes + m.fittings, removed + m.removed
    if made.branches:
        lines.append(t("mep.up.branches", names=_names(doc, made.branches)))
        pipes = [g for g in made.pipes if doc.get(g).ifc_class == "IfcPipeSegment"]
        count, created, removed = count + len(pipes), created + made.pipes, removed + made.removed
    if count:
        lines.append(t("mep.up.diameters"))
    if made.chambers:                                   # (0.731)
        lines.append(t("mep.up.chambers", n=len(made.chambers[0]), gone=len(made.chambers[1])))
        count, created, removed = count + len(made.chambers[0]), created + made.chambers[0], removed + made.chambers[1]
    if made.electric:                                   # (0.733: more than once, when something else went by them)
        of = [m for _plan, m in made.electric]
        points, last = [g for m in of for g in m.points if doc.get(g) is not None], {plan.what: len(m.kept) for plan, m in made.electric}
        lines.append(t("mep.up.electric", points=len(points), circuits=sum(1 for m in of for g in m.fresh if doc.ifc.by_guid(g) is not None),
                       kept=sum(last.values())))
        resized = [g for g in dict.fromkeys(g for m in of for g in m.resized) if doc.ifc.by_guid(g) is not None]
        if resized:
            lines.append(t("mep.el.resized", names=", ".join(doc.ifc.by_guid(g).Name for g in resized)))
        count, kept = count + len(points), kept + sum(last.values())
        created, removed = created + points + [g for m in of for g in m.conduits if doc.get(g) is not None], removed + [g for m in of for g in m.removed]
    for key in dict.fromkeys(system.key for system, _plan, _m in made.others):      # (0.733)
        of = [(plan, m) for system, plan, m in made.others if system.key == key]
        fresh = [g for _plan, m in of for g in m.fresh if doc.get(g) is not None]
        lines.append(t("mep.up.made", what=t("mep.made." + key), n=len(fresh), kept=len(of[-1][0].same)))
        count, kept = count + len(fresh), kept + len(of[-1][0].same)
        created, removed = created + fresh, removed + [g for _plan, m in of for g in m.removed]
    left = _left_lines(doc, found, made.failed)
    done = bool(made.water or made.branches or made.electric or made.chambers or made.others)
    words = t("mep.data.up", n=len(mu.far(found.moved)), made=count, kept=kept) if done else t(
        "mep.data.up_left" if left else "mep.data.up_same")
    return dict(_data(found), created=created, removed=removed, branches=made.branches, failed=made.failed, settled=done,
                made=count, kept=kept, words=words, lines=lines + left + _check_lines(doc, p["what"]))
