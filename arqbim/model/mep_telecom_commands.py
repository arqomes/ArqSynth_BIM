"""(0.733) AutoMEP's telecommunications in the one registry (docs/ARQSYNTH_AUTOMEP.md §7-J): `doc.mep.telecom.generate` and
`doc.mep.telecom.state`; and `doc.mep.made.clear`, for every installation whose elements are put one by one (model/mep_made.py):
`doc.mep.electric.lock` locks them."""

from ..core.mep import telecom as tc
from ..i18n import t
from . import mep_made as mm
from . import mep_telecom as mt
from .commands import CommandError, command
from .mep_commands import LINES_MOST, _n, _names, _short
from .mep_electric_commands import _rooms_words, _twin_lines

SHOWN = ("data_outlet", "tv_outlet", "wifi_point", "intercom", "door_station", "telecom_cabinet")
NOTES = ("no_cabinet_place", "cabinet_dropped", "many", "no_wifi", "no_entry", "no_intercom", "no_gate", "no_station", "no_wall", "no_place", "no_use")
FAULTS = ("off", "wet", "hidden", "power")
NOT_CHECKED = ("operator", "coverage", "rules", "tests")
WHICH = ("hvac", "telecom", "solar", "gas", "rain", "pieces")


def _counted(kinds):
    return ", ".join(t("mep.tc.n." + k, n=kinds.count(k)) for k in SHOWN if k in kinds)


def _note_lines(doc, plan):
    read, rooms, out = plan.read, {r.id: r for r in plan.read.rooms}, []
    storeys = [name for _g, name, _z in read.storeys]
    for code in NOTES:
        data = [d for c, d in plan.layout.notes if c == code]
        if not data:
            continue
        if code == "no_place":
            words = _names(doc, [d["thing"] for d in data])
        elif "room" in data[0]:
            words = _rooms_words(read, [rooms[d["room"]] for d in data])
        else:
            words = ", ".join((read.units.get(d["unit"], "") or t("mep.el.common")) +
                              (" ({})".format(storeys[d["storey"]]) if "storey" in d else "") for d in data)
        out.append(t("mep.tc.note." + code, names=words, n=max((d.get("n", 0) for d in data), default=0)))
    return out


def _kept_lines(plan):
    found, out = plan.there, []
    if found.locked:
        out.append(t("mep.md.kept_locked", n=len(found.locked)))
    if found.by_hand:
        out.append(t("mep.md.kept_by_hand", n=len(found.by_hand)))
    if plan.layout.left_out:
        out.append(t("mep.md.kept_dropped", n=plan.layout.left_out))
    return out + _twin_lines(plan.read)


def _unit_lines(plan):
    """What each dwelling, or each storey, gets."""
    out = []
    for unit in sorted({p.unit for p in plan.layout.points}):
        kinds = [p.kind for p in plan.layout.points if p.unit == unit]
        out.append("  {}: {}".format(plan.read.units.get(unit) or t("mep.el.common"), _counted(kinds)))
    return _short(out, 2 * LINES_MOST)


def _summary(doc, plan):
    kinds = [p.kind for p in plan.layout.points]
    return {"points": [{"kind": p.kind, "room": p.room, "storey": plan.read.storeys[p.storey][0], "at": [round(v, 3) for v in p.at],
                        "why": p.why, "unit": plan.read.units.get(p.unit, "")} for p in plan.layout.points],
            "count": {k: kinds.count(k) for k in SHOWN}, "notes": [dict(d, code=code) for code, d in plan.layout.notes],
            "deleted_before": plan.layout.left_out, "kept_locked": len(plan.there.locked), "kept_by_hand": len(plan.there.by_hand),
            "state": "conceptual", "lines": _unit_lines(plan) + _note_lines(doc, plan) + _kept_lines(plan)}


def _plan(doc, p):
    found = mt.plan(doc, **{k: p[k] for k in mt.DEFAULTS})
    if not found.read.rooms:
        raise CommandError("precondition", t("mep.el.no_rooms"))
    return found


def _preview(doc, p):
    found = _plan(doc, p)
    out = _summary(doc, found)
    out["lines"] = out["lines"] + [t("mep.tc.coverage"), t("mep.tc.concept")]
    words = t("mep.data.tc_same") if found.idle else t("mep.data.tc_none") if found.nothing else \
        t("mep.data.tc_would", n=len(found.items) - len(found.same)) if len(found.items) > len(found.same) else t("mep.data.tc_would_right")
    return dict(out, would_change=not found.idle and not found.nothing, words=words)


@command("doc.mep.telecom.generate", ("Gerar telecomunicações", "Generate telecommunications"), "mep", preview=_preview,
         params={"density": {"type": "string", "enum": list(tc.DENSITY), "default": "usual"},
                 "tv": {"type": "boolean", "default": True}, "wifi": {"type": "boolean", "default": True},
                 "intercom": {"type": "boolean", "default": True}, "ducts": {"type": "boolean", "default": False}})
def _generate(doc, p, context):
    """The telecommunications of the whole building at once, a star: data outlets over the desks and behind the televisions, one in
    each room to stay in, a television's outlet beside them, one Wi-Fi access point in the middle of each dwelling's storey (or of
    each storey), an intercom by each dwelling's door with its station outside, a cabinet to each dwelling by its electrical board
    and one for the building when there are several.

    density: "minimum" (what the furniture asks for) | "usual" (and one in each room to stay in) | "generous" (and one more, for
    what is to come). ducts: each point's own duct from its cabinet drawn too, lower than the electrical conduits.

    The data outlets there are — the electricity's, the architect's — are used, not doubled. One undo step; run again, only what
    changed is made; what the architect moved, changed or locked stays and what he deleted does not come back. No Wi-Fi coverage is
    worked out and no operator's or country's rule is taken for granted: the result says so."""
    found = _plan(doc, p)
    out = _summary(doc, found)
    if found.nothing:
        return dict(out, created=[], removed=[], settled=False, words=t("mep.data.tc_none"))
    made = mt.apply(doc, found, t("mep.cmd.telecom"))
    if found.same and not found.idle:
        out["lines"] = out["lines"] + [t("mep.tc.unchanged", n=len(found.same))]
    now = mt.report(doc)
    out["lines"] = out["lines"] + _cabinet_lines(now) + ([t("mep.tc.unfed_do", names=_names(doc, now.unfed))] if now.unfed else []) + [
        t("mep.tc.coverage"), t("mep.tc.concept")]
    out.update(created=made.fresh + made.ducts, removed=made.removed, kept=len(found.same), settled=not found.idle,
               words=t("mep.data.tc_same") if found.idle else t("mep.data.tc", n=len(made.fresh)) if made.fresh else
               t("mep.data.tc_ducts" if made.ducts else "mep.data.tc_right"))
    return out


def _cabinet_lines(r):
    out = []
    for b in r.cabinets:
        most = max((m for _g, _k, m in b.points), default=0.0)
        out.append(t("mep.tc.cabinet", name=b.name, n=len(b.points), m=_n(most, 0)) if b.points else t("mep.tc.cabinet_empty", name=b.name))
        if b.homes:
            out.append("  " + t("mep.tc.main", n=len(b.homes), m=_n(max(m for _g, m in b.homes), 0)))
    return _short(out, 2 * LINES_MOST)


@command("doc.mep.telecom.state", ("Estado das telecomunicações", "State of the telecommunications"), "mep", read_only=True)
def _state(doc, p, context):
    """The telecommunications as they are now, whoever made them: each cabinet with its points and the longest cable it is expected to
    have, points that go to none, cables over 90 m, points behind furniture, in a shower's zone, with no wall behind them or too
    close to a power outlet, cabinets with no outlet by them, rooms to stay in with no data outlet, and what the model cannot say.
    Changes nothing."""
    r = mt.report(doc)
    n = sum(r.count.values())
    if not n:
        return {"cabinets": [], "words": t("mep.data.tc_state_none"), "lines": []}
    lines = _cabinet_lines(r)
    if not r.cabinets:
        lines.append(t("mep.tc.no_cabinet"))
    elif r.loose:
        lines.append(t("mep.tc.loose", n=len(r.loose), names=_names(doc, r.loose, 4)))
    if r.far:
        lines.append(t("mep.tc.far", n=len(r.far), m=_n(max(m for _g, m in r.far), 0), most=_n(tc.LINK_MOST, 0)))
    for code in FAULTS:
        these = [g for c, g in r.faults if c == code]
        if these:
            lines.append(t("mep.tc.fault." + code, n=len(these), names=_names(doc, these)))
    if r.unfed:
        lines.append(t("mep.tc.unfed", names=_names(doc, r.unfed)))
    if r.bare:
        lines.append(t("mep.tc.bare", names=_rooms_words(r.read, r.bare)))
    lines += [t("mep.el.pending")] + ["  " + t("mep.tc.pending." + code) for code in NOT_CHECKED]
    problems = len(r.faults) + len(r.far) + len(r.unfed) + len(r.loose)
    return {"cabinets": [{"guid": b.guid, "name": b.name, "unit": b.unit, "to": b.to, "cabinets": len(b.homes),
                          "points": [{"guid": g, "kind": kind, "length": round(m, 1)} for g, kind, m in b.points]} for b in r.cabinets],
            "loose": r.loose, "far": [g for g, _m in r.far], "faults": [{"code": code, "point": g} for code, g in r.faults],
            "unfed": r.unfed, "bare": [room.id for room in r.bare], "count": r.count, "not_checked": list(NOT_CHECKED), "state": "pending",
            "words": t("mep.data.tc_state", n=n, cabinets=len(r.cabinets), problems=problems), "lines": lines}


# ---------------------------------------------------------------- of any of them

@command("doc.mep.made.clear", ("Tirar outras instalações automáticas", "Remove the other automatic services"), "mep",
         params={"what": {"type": "string", "enum": ["all", *WHICH], "default": "all"}, "everything": {"type": "boolean", "default": False}})
def _clear(doc, p, context):
    """What AutoMEP put of these installations taken away ("all", or one of them). What the architect locked, moved or changed stays
    (everything true: that too); nothing of his is ever touched. One undo step."""
    systems = [s for key, s in mm.SYSTEMS.items() if p["what"] in ("all", key)]
    removed, stay = mm.clear(doc, systems, t("mep.cmd.md_clear"), bool(p["everything"]))
    return {"removed": removed, "kept": stay, "settled": bool(removed),
            "words": t("mep.data.md_cleared", n=len(removed)) if removed else t("mep.data.md_cleared_none"),
            "lines": [t("mep.el.stay", n=stay)] if stay else []}
