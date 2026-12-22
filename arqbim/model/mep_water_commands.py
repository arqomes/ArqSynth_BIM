"""(0.723) AutoMEP's water and drainage in the one registry (docs/ARQSYNTH_AUTOMEP.md, step 2): `doc.mep.water.generate`
(the networks of the whole building, from where the water comes in to every fixture and from it to the discharge),
`doc.mep.water.lock` and `doc.mep.water.clear`.

What is made is a proposal: its pipes have the program's usual diameters, nothing is sized, nothing drilled, no wall, slab
or beam touched. What was not said — the side the water comes in by, the side the drains leave by — is not made up."""

import math

from ..core.mep import context as cx
from ..core.mep import plumbing as pl
from ..i18n import t
from . import mep_water as mw
from .commands import CommandError, command
from .mep_commands import CLEAR, KEEP, _n, _names, _short, _storeys, _system

_GUIDS = {"type": "array", "items": {"type": "string"}}
_SIDE = {"type": "string", "enum": [KEEP, CLEAR] + list(cx.CHOICES["water_side"]), "default": KEEP}


def _values(p):
    return {key: "" if p[key] == CLEAR else p[key] for key in ("water_side", "sewer_side") if p.get(key)}


def _lengths(found):
    """{system: metres of the pipes laid} — the fixtures' own branches apart."""
    out = {}
    for run in found.layout.runs:
        out[run.system] = out.get(run.system, 0.0) + sum(math.dist(a, b) for a, b in zip(run.points, run.points[1:]))
    return out


def _summary(doc, found, made=None):
    layout, read = found.layout, found.read
    storeys, keys = _storeys(doc), [v.key for v in read.levels]
    rooms = {r.id: r for r in read.rooms}

    def room(guid):
        r = rooms.get(guid)
        name = storeys.get(keys[r.storey], "") if r is not None and len(keys) > 1 else ""
        return "" if r is None else "{} ({})".format(r.name or "?", name) if name else r.name or "?"
    fixtures = sum(1 for r in read.rooms for f in r.fixtures if f.systems)
    lines, wanted = [], mw.WHAT[found.what]
    lengths = _lengths(found)
    if layout.runs or layout.stacks:
        lines.append(t("mep.water.laid"))
        for k, stack in enumerate(layout.stacks if "drains" in wanted else ()):
            lines.append("  " + t("mep.water.stack", n=k + 1, system=_system(stack.system).lower(),
                                  rooms=", ".join(room(g) for g in stack.rooms)))
            if stack.through:
                lines.append("    " + t("mep.water.through", rooms=", ".join(room(g) for g in stack.through)))
        lines += ["  " + t("mep.water.length", system=_system(s), m=_n(lengths[s])) for s in mw.SYSTEMS if lengths.get(s)]
    if found.entry:
        lines.append(t("mep.water.entry", side=t("mep.side." + mw._sides(doc, found.values)["water_side"])))
    if layout.discharge_z is not None:
        lines.append(t("mep.water.discharge", side=t("mep.side." + mw._sides(doc, found.values)["sewer_side"]),
                       slope=_n(100.0 * pl.SLOPE, 0), z=_n(read.levels[0].z - layout.discharge_z, 2)))
    told = []
    for code, data in layout.notes:
        if code == "through":
            continue
        words = {"rooms": ", ".join(room(g) for g in data.get("rooms", [data["room"]] if "room" in data else [])),
                 "system": _system(data.get("system")).lower() if data.get("system") else "",
                 "n": data.get("stack", 0) + 1}
        told.append(t("mep.water.note." + code, **words))
    if read.outside:
        told.append(t("mep.water.outside", names=_names(doc, read.outside)))
    if made is not None:
        if made.unjoined:
            told.append(t("mep.water.unjoined", names=", ".join(dict.fromkeys(
                "{} ({})".format(getattr(doc.get(g), "name", "") or g, _system(s).lower()) for g, _p, s in made.unjoined))))
        if made.loose:
            told.append(t("mep.water.loose", n=made.loose))
        if made.theirs:
            told.append(t("mep.water.theirs", n=made.theirs))
    elif read.joins:
        told.append(t("mep.water.theirs", n=len(read.joins)))
    apart = {"drains" if s in pl.DRAINS else s for s in read.apart} & {"drains" if r.system in pl.DRAINS else r.system
                                                                        for r in layout.runs}
    if apart:
        told.append(t("mep.water.apart", system=", ".join(
            t("mep.water.drains") if s == "drains" else _system(s).lower() for s in sorted(apart))))
    if read.locked:
        told.append(t("mep.water.locked", n=len(read.locked)))
    if read.by_hand:
        told.append(t("mep.water.by_hand", n=len(read.by_hand)))
    if read.old:
        told.append(t("mep.water.old"))
    lines += _short(told)
    if layout.runs or layout.stacks:
        lines.append(t("mep.water.not_sized"))
    return {"fixtures": fixtures, "stacks": [{"at": [round(v, 3) for v in s.at], "system": s.system, "rooms": s.rooms,
                                              "through": s.through} for s in layout.stacks],
            "lengths_m": {k: round(v, 2) for k, v in lengths.items()},
            "notes": [{"code": code, **data} for code, data in layout.notes], "outside": list(read.outside),
            "discharge_z": layout.discharge_z, "kept_locked": len(read.locked), "kept_by_hand": len(read.by_hand),
            "state": mw.STATE, "lines": lines}


def _plan(doc, p):
    values = _values(p)
    found = mw.plan(doc, p["what"], values)
    if not found.read.levels:
        raise CommandError("precondition", t("mep.water.no_building"))
    return found, values


def _empty_words(found):
    """Why there is nothing to make: no fixture, or none of them in a room."""
    return t("mep.data.water_outside", n=len(found.read.outside)) if found.read.outside else t("mep.data.water_nothing")


def _nothing(found):
    return not found.layout.runs and not found.layout.stacks and not found.read.joins


def _preview(doc, p):
    found, _values_ = _plan(doc, p)
    n = sum(1 for r in found.read.rooms for f in r.fixtures if f.systems) + len(found.read.joins)
    words = _empty_words(found) if _nothing(found) and not found.read.remove else \
        t("mep.data.water_same") if found.idle else t("mep.data.water_would", n=n)
    return dict(_summary(doc, found), would_change=not found.idle, words=words)


@command("doc.mep.water.generate", ("Gerar águas e esgotos", "Generate water and drainage"), "mep", preview=_preview,
         params={"what": {"type": "string", "enum": list(mw.WHAT), "default": "all"}, "water_side": dict(_SIDE),
                 "sewer_side": dict(_SIDE)})
def _generate(doc, p, context):
    """The water and drainage networks of every storey together, from the rooms and the fixtures in them: a stack where
    the rooms with drains stand one over another, in the corner nearest the WC; the cold water from the side it comes
    in by to each of those rooms and up to the storeys over; the hot from what heats it; the collectors under the
    ground floor from the stacks to the side the drains leave by, falling 2 %; every fixture joined. The ways go square
    to the building, by the corridors and along the walls, round the columns, and through a load-bearing wall or under
    a beam only when there is no other.

    what: "all" | "water" | "drains". water_side, sewer_side: the side of the plan ("up", "down", "left", "right"), kept
    in the project; "" leaves the project's, "unknown" takes it away — with none, the network starts at an open end and
    the stacks have no collector: that is said, not made up. One undo step. Run again it is made again without doubling;
    a network the architect locked, moved or drew on stays whole, and a fixture with a pipe of the architect's in its
    room is joined to that one. With no fixture nothing is made. The result is a conceptual proposal: no diameter is
    worked out, nothing drilled. With preview: what would be made, nothing made."""
    found, values = _plan(doc, p)
    if _nothing(found) and not found.read.remove:
        changed = mw.apply_values(doc, values, t("mep.cmd.water"))
        return dict(_summary(doc, found), created=[], removed=[], settled=changed, words=_empty_words(found))
    made = mw.apply(doc, found, values, t("mep.cmd.water"))
    out = _summary(doc, found, made)
    out.update(created=made.pipes + made.fittings, removed=made.removed, unjoined=[
        {"fixture": g, "port": name, "system": s} for g, name, s in made.unjoined], loose=made.loose)
    n = out["fixtures"]
    short = len({g for g, _p, _s in made.unjoined})
    told = {"n": n + made.theirs, "joined": n - short + made.theirs, "pipes": len(made.pipes), "kept": made.kept}
    out["words"] = t("mep.data.water_same") if found.idle else t("mep.data.water", **told) if made.whole else \
        t("mep.data.water_mended", **told)
    return out


@command("doc.mep.water.lock", ("Trancar ou destrancar redes", "Lock or unlock networks"), "mep",
         params={"elements": _GUIDS, "locked": {"type": "boolean", "default": True}, "selected": {"type": "boolean"}})
def _lock(doc, p, context):
    """The whole networks the selected pipes are in, of those AutoMEP made, locked as they are (locked false: unlocked):
    generating again leaves them and `doc.mep.water.clear` too. The architect's own pipes need no lock: they are never
    touched. One undo step; nothing to change: none."""
    changed, ours, other = mw.set_locked(doc, p.get("elements") or (), bool(p["locked"]),
                                         t("mep.cmd.lock" if p["locked"] else "mep.cmd.unlock"))
    if not ours:
        raise CommandError("precondition", t("mep.water.lock_need"))
    code = ("mep.data.locked" if p["locked"] else "mep.data.unlocked") if changed else "mep.data.lock_same"
    return {"networks": ours, "settled": changed, "other": other, "words": t(code, n=changed or ours), "lines": []}


@command("doc.mep.water.clear", ("Tirar as redes automáticas", "Remove the automatic networks"), "mep",
         params={"everything": {"type": "boolean", "default": False}})
def _clear(doc, p, context):
    """The water and drainage networks AutoMEP made, taken away. Those the architect locked, moved or drew on stay
    (everything true: AutoMEP's part of them goes too). A pipe of the architect's is never touched. One undo step."""
    removed, kept = mw.clear(doc, t("mep.cmd.clear"), bool(p["everything"]))
    return {"removed": removed, "objects": len(removed), "kept": kept,
            "words": t("mep.data.cleared", n=len(removed)) if removed else t("mep.data.cleared_none"),
            "lines": [t("mep.water.kept", n=kept)] if kept else []}
