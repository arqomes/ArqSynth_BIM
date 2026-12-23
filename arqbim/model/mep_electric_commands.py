"""(0.725) AutoMEP's electricity in the one registry (docs/ARQSYNTH_AUTOMEP.md §7-C): `doc.mep.electric.generate` (outlets,
switches, lights, boards, circuits and conduits of the whole building), `doc.mep.electric.state` (how it is and what is
still to be checked; changes nothing), `doc.mep.electric.lock` and `doc.mep.electric.clear`.

A proposal to begin the project with: the breakers and sections are the program's estimate, and each result says which
checks cannot be made from the model. None of it says the installation is safe."""

from ..core.mep import electrical as el
from ..i18n import t
from . import mep, mep_made
from . import mep_electric as me
from .commands import CommandError, command
from .mep_commands import LINES_MOST, _n, _names, _short

_GUIDS = {"type": "array", "items": {"type": "string"}, "default": []}
_LUMENS = {"type": "number", "minimum": 0.0, "maximum": 100000.0, "default": 0.0}
SHOWN = ("outlet", "outlet_double", "outlet_counter", "data_outlet", "switch", "switch_two_way", "light", "board")
NOTES = ("no_board_place", "board_dropped", "no_door", "no_switch", "no_bench", "no_counter", "wet_basin", "no_furniture", "no_place")
# what the program does not check, and what only a test on site can say
NOT_CHECKED = ("short", "ampacity", "protection", "earth")


def _counted(kinds):
    return ", ".join(t("mep.el.n." + k, n=kinds.count(k)) for k in SHOWN if k in kinds)


def _where(found, room):
    storeys = found.storeys
    return "{} ({})".format(room.name, storeys[room.storey][1]) if len(storeys) > 1 else room.name


def _rooms_words(found, rooms):
    return ", ".join(_where(found, r) for r in rooms[:6]) + (" " + t("mep.more", n=len(rooms) - 6) if len(rooms) > 6 else "")


def _note_lines(doc, plan):
    found, rooms, out = plan.read, {r.id: r for r in plan.read.rooms}, []
    for code in NOTES:
        data = [d for c, d in plan.layout.notes if c == code]
        if not data:
            continue
        if code in ("no_board_place", "board_dropped"):
            out.append(t("mep.el.note." + code, names=", ".join(found.units.get(d["unit"], "") or "?" for d in data)))
        elif code == "no_place":
            out.append(t("mep.el.note." + code, names=_names(doc, [d["thing"] for d in data])))
        else:
            out.append(t("mep.el.note." + code, names=_rooms_words(found, [rooms[d["room"]] for d in data])))
    return out


def _twin_lines(found):
    return [t("mep.el.twins", names="; ".join("{} + {}".format(*pair) for pair in found.twins))] if found.twins else []


def _kept_lines(doc, plan):
    found, out = plan.read, []
    for unit, n in sorted(found.kitchens.items()):
        out.append(t("mep.el.kitchens", name=found.units.get(unit, unit), n=n))
    if found.locked:
        out.append(t("mep.el.kept_locked", n=found.locked))
    if found.by_hand:
        out.append(t("mep.el.kept_by_hand", n=found.by_hand))
    if plan.layout.left_out:
        out.append(t("mep.el.kept_dropped", n=plan.layout.left_out))
    if found.old:
        out.append(t("mep.el.old", n=found.old))
    out += _twin_lines(found)
    if found.no_room:
        out.append(t("mep.el.no_room", n=len(found.no_room), names=_names(doc, found.no_room, 3)))
    return out


def _supply_lines(doc):
    power = mep.settings(doc).get("power")
    return [t("mep.el.supply_" + (power or "unknown"))]


def _room_lines(plan):
    out = []
    for room in plan.read.rooms:
        kinds = [p.kind for p in plan.layout.points if p.room == room.id]
        if kinds:
            out.append("  {}: {}".format(_where(plan.read, room), _counted(kinds)))
    return _short(out, 2 * LINES_MOST)


def _circuit_words(r):
    head = "{} ({}): {}".format(r["name"], t("circuit." + r["kind"]), t(
        "mep.el.circuit", n=r["points"], w=_n(r["power"], 0), a=_n(r["current"]), breaker=_n(r["breaker"], 0),
        section=_n(r["section"], 1)))
    if r["why"]:
        return head + " — " + ", ".join(t("circuit.why." + w) for w in r["why"])
    if r["drop"] is None:
        return head + t("mep.el.no_length")
    return head + (t("mep.el.drop", p=_n(r["drop"])) if r["wired"] else
                   t("mep.el.drop_expected", p=_n(r["drop"]), m=_n(r["expected"], 0)))


def _summary(doc, plan):
    layout, kinds = plan.layout, [p.kind for p in plan.layout.points]
    lines = _room_lines(plan) + _note_lines(doc, plan) + _kept_lines(doc, plan)
    return {"points": [{"kind": p.kind, "room": p.room, "storey": plan.read.storeys[p.storey][0], "at": [round(v, 3) for v in p.at],
                        "height": round(p.height, 3), "why": p.why} for p in layout.points],
            "circuits": [{"kind": c.kind, "unit": plan.read.units.get(c.unit, ""), "points": len(c.points), "rooms": c.rooms}
                         for c in layout.circuits],
            "notes": [dict(d, code=code) for code, d in layout.notes], "deleted_before": layout.left_out,
            "kept_locked": plan.read.locked, "kept_by_hand": plan.read.by_hand, "state": "conceptual",
            "count": {k: kinds.count(k) for k in SHOWN}, "lines": lines}


def _plan(doc, p):
    found = me.plan(doc, p["what"], p["density"], p["panel"], p["downlight"], p["circuits"], p["conduits"])
    if not found.read.rooms:
        raise CommandError("precondition", t("mep.el.no_rooms"))
    return found


def _nothing(found):
    return not found.layout.points and not found.layout.circuits


def _preview(doc, p):
    found = _plan(doc, p)
    n = len(found.layout.points)
    words = t("mep.data.el_same") if found.idle else t("mep.data.el_none") if _nothing(found) else \
        t("mep.data.el_would", n=n, circuits=len(found.layout.circuits))
    out = _summary(doc, found)
    out["lines"] = out["lines"] + _supply_lines(doc) + [t("mep.el.concept")]
    return dict(out, would_change=not found.idle and not (_nothing(found) and not found.read.points and not found.read.circuits),
                words=words)


@command("doc.mep.electric.generate", ("Gerar eletricidade e luz", "Generate electricity and lighting"), "mep", preview=_preview,
         params={"what": {"type": "string", "enum": list(me.WHAT), "default": "all"},
                 "density": {"type": "string", "enum": list(el.DENSITY), "default": "usual"},
                 "panel": dict(_LUMENS), "downlight": dict(_LUMENS),
                 "circuits": {"type": "boolean", "default": True}, "conduits": {"type": "boolean", "default": False}})
def _generate(doc, p, context):
    """The electrical points of every room of the building at once: outlets where the furniture and the worktops are used
    (each side of a bed, over a desk, behind a TV, over the free worktop, off the sink, the hob, the bath and the shower)
    and along the walls; a switch at the handle's side of the door one comes in by — a second one when another door is far —
    with the lights it is for; the lights in an even grid, off the beams and what hangs from the ceiling; one board to each
    dwelling; and the circuits by what they are for, how many points and how much power they take.

    what: "all" | "outlets" | "lights" (lights and switches). density: the outlets besides the furniture's — "minimum"
    (none), "usual", "generous". panel, downlight: the lumens of a 60 × 60 panel and of a round downlight; with them the
    lights are as many as the lumen method asks for, without them only evenly spaced. circuits: the boards and circuits,
    their sections by the length expected; conduits: each circuit wired from its board too (slow in a big building).

    One undo step. Run again nothing doubles: what the architect made, moved, changed or locked stays and is counted, what
    he deleted does not come back. Appliances are fed directly, with no outlet of their own. A conceptual proposal: the
    breakers and sections are the program's estimate and the result says what is still to be checked. With preview: what
    would be made, nothing made."""
    found = _plan(doc, p)
    if _nothing(found) and not found.read.points and not found.read.circuits:
        out = _summary(doc, found)
        return dict(out, created=[], removed=[], settled=False, words=t("mep.data.el_none"))
    made = me.apply(doc, found, t("mep.cmd.electric"))
    after = mep_made.follow(doc, "telecom", t("mep.cmd.electric")) if not found.idle else None      # (0.733: they go by these)
    out = _summary(doc, found)
    if made.kept:
        out["lines"] = out["lines"] + [t("mep.el.unchanged", n=len(made.kept), circuits=len(made.circuits) - len(made.fresh))]
    if made.resized:
        out["lines"] = out["lines"] + [t("mep.el.resized", names=", ".join(doc.ifc.by_guid(g).Name for g in made.resized))]
    guids = made.circuits if not found.idle else [g for g, _name in doc.ifc.circuits() if me.stamp_of(doc.ifc, g)]
    axis = el.axis_of(found.read.rooms)
    circuits = [me.circuit_facts(doc.ifc, g, axis) for g in guids]
    lines = out["lines"] + ([t("mep.up.made", what=t("mep.made.telecom"), n=len(after[1].fresh), kept=len(after[0].same))] if after else [])
    if circuits:
        lines = lines + [t("mep.el.circuits", n=len(circuits))] + _short(["  " + _circuit_words(r) for r in circuits], 2 * LINES_MOST)
        lines += _supply_lines(doc)
    out.update(created=made.points + made.conduits, removed=made.removed, circuits_made=made.fresh, kept=len(made.kept),
               settled=not found.idle, lines=lines + [t("mep.el.concept")],
               words=t("mep.data.el_same") if found.idle else t("mep.data.el", n=len(made.points), circuits=len(made.fresh)))
    return out


FAULTS = ("off", "wet", "leaf", "hidden")


def _board_lines(found, b):
    circuits = b["circuits"]
    name = t("mep.el.board", name=b["name"], where=_where(found, b["room"]) if b["room"] is not None else t("mep.no_room")) \
        if b["guid"] else t("mep.el.no_board")
    kw = _n(sum(r["power"] for r in circuits) / 1000.0)
    return [t("mep.el.board_line", board=name, n=len(circuits), kw=kw)] + _short(["  " + _circuit_words(r) for r in circuits],
                                                                                2 * LINES_MOST)


def _state_lines(doc, r):
    found, out = r.read, []
    for b in r.boards:
        out += _board_lines(found, b)
    for code in FAULTS:
        these = [point for c, _room, point, _over in r.faults if c == code]
        if these:
            out.append(t("mep.el.fault." + code, n=len(these), names=_names(doc, these)))
    if r.unfed:
        out.append(t("mep.el.unfed", n=len(r.unfed), names=_names(doc, r.unfed)))
    out += _twin_lines(found)
    if found.no_room:
        out.append(t("mep.el.astray", n=len(found.no_room), names=_names(doc, found.no_room, 4)))
    if r.loose:
        out.append(t("mep.el.loose", n=len(r.loose), names=_names(doc, r.loose, 4)))
    if r.dark:
        out.append(t("mep.el.dark", names=_rooms_words(found, r.dark)))
    if r.no_switch:
        out.append(t("mep.el.no_switch", names=_rooms_words(found, r.no_switch)))
    if r.lux:
        out.append(t("mep.el.lux_title"))
        out += _short(["  " + t("mep.el.lux", room=_where(found, room), lx=_n(lx, 0), aim=aim) for room, lx, aim in r.lux],
                      2 * LINES_MOST)
        out.append("  " + t("mep.el.lux_method", uf=_n(el.REACHES, 2), mf=_n(el.KEPT, 2)))
    if r.unknown_lux:
        out.append(t("mep.el.no_lumens", n=r.unknown_lux))
    return out


@command("doc.mep.electric.state", ("Estado da eletricidade", "State of the electricity"), "mep", read_only=True)
def _state(doc, p, context):
    """The electrical installation as it is now: board by board, the power on it and each circuit's current, breaker,
    section and voltage drop; the outlets and switches that are where they should not be (in a bath's or shower's zone,
    behind an open door, behind furniture), whoever made them; equipment and points in no circuit; rooms with no light or
    no switch; the mean lux by the lumen method where the lumens were said; and the checks the model cannot make. Never
    says the installation is right. Changes nothing."""
    r = me.report(doc)
    circuits = [c for b in r.boards for c in b["circuits"]]
    points = [x for room in r.read.rooms for x in room.there] + r.read.no_room
    if not points and not circuits and not r.unfed:
        return {"boards": [], "words": t("mep.data.el_state_none"), "lines": []}
    problems = len(r.faults) + len(r.unfed) + len(r.loose) + len(r.read.no_room) + sum(1 for c in circuits if c["why"])
    lines = _state_lines(doc, r)
    if circuits:
        lines += _supply_lines(doc)
    lines += [t("mep.el.pending")] + ["  " + t("mep.el.pending." + code) for code in NOT_CHECKED] + [t("mep.el.approval")]
    return {"boards": [{"guid": b["guid"], "name": b["name"], "unit": b["unit"], "circuits": [
        {k: c[k] for k in ("guid", "name", "kind", "points", "power", "current", "breaker", "section", "drop", "drop_limit",
                           "wired", "expected", "ok", "why")} for c in b["circuits"]]} for b in r.boards],
            "faults": [{"code": code, "room": room.id, "point": point, "over": over} for code, room, point, over in r.faults],
            "unfed": r.unfed, "loose": r.loose, "no_room": list(r.read.no_room), "dark": [room.id for room in r.dark], "no_switch": [x.id for x in r.no_switch],
            "lux": [{"room": room.id, "lux": round(lx, 1), "aim": aim} for room, lx, aim in r.lux],
            "not_checked": list(NOT_CHECKED), "state": "pending",
            "words": t("mep.data.el_state", boards=sum(1 for b in r.boards if b["guid"]), circuits=len(circuits), n=problems),
            "lines": lines}


@command("doc.mep.electric.lock", ("Trancar ou destrancar pontos e equipamentos", "Lock or unlock points and equipment"), "mep",
         params={"elements": _GUIDS, "locked": {"type": "boolean", "default": True}, "whole": {"type": "boolean", "default": False},
                 "selected": {"type": "boolean"}})
def _lock(doc, p, context):
    """The selected points and lights AutoMEP made, locked as they are (locked false: unlocked); whole: the circuits they
    are in too, with every point of them. (0.733) So are the elements of the other installations it put one by one
    (model/mep_made.py). Generating again, `doc.mep.electric.clear` and `doc.mep.made.clear` leave them. The architect's own
    need no lock. One undo step; nothing to change: none."""
    asked, label = p.get("elements") or (), t("mep.cmd.el_lock" if p["locked"] else "mep.cmd.el_unlock")
    changed, ours, other = me.set_locked(doc, asked, bool(p["locked"]), bool(p["whole"]), label)
    more, mine, _left = mep_made.set_locked(doc, asked, bool(p["locked"]), label)
    changed, ours, other = changed + more, ours + mine, other - mine
    if not ours:
        raise CommandError("precondition", t("mep.el.lock_need"))
    code = ("mep.data.el_locked" if p["locked"] else "mep.data.el_unlocked") if changed else "mep.data.pt_lock_same"
    return {"locked": ours, "settled": bool(changed), "other": other, "words": t(code, n=changed or ours), "lines": []}


@command("doc.mep.electric.clear", ("Tirar a eletricidade automática", "Remove the automatic electricity"), "mep",
         params={"everything": {"type": "boolean", "default": False}})
def _clear(doc, p, context):
    """The points, lights, circuits and conduits AutoMEP made, taken away. Those the architect locked, moved or changed
    stay (everything true: those too). Nothing of the architect's is ever touched. What he had deleted may come back the
    next time. One undo step."""
    removed, circuits, kept = me.clear(doc, t("mep.cmd.el_clear"), bool(p["everything"]))
    return {"removed": removed, "circuits": circuits, "kept": kept,
            "words": t("mep.data.el_cleared", n=len(removed), circuits=len(circuits)) if removed or circuits
            else t("mep.data.el_cleared_none"), "lines": [t("mep.el.stay", n=kept)] if kept else []}
