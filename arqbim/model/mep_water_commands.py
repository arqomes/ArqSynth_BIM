"""(0.723) AutoMEP's water and drainage in the one registry (docs/ARQSYNTH_AUTOMEP.md, step 2): `doc.mep.water.generate`
(the networks of the whole building, from where the water comes in to every fixture and from it to the discharge),
`doc.mep.water.lock` and `doc.mep.water.clear`.

What is made is a proposal: its pipes have the program's usual diameters, nothing is sized, nothing drilled, no wall, slab
or beam touched. What was not said — the side the water comes in by, the side the drains leave by — is not made up."""

import math

from ..core.mep import context as cx
from ..core.mep import plumbing as pl
from ..i18n import t
from . import mep_pieces, mep_sewer, mep_sewer_commands
from . import mep_water as mw
from .commands import CommandError, command
from .mep_commands import CLEAR, KEEP, _n, _names, _short, _storeys, _system

_GUIDS = {"type": "array", "items": {"type": "string"}}
_SIDE = {"type": "string", "enum": [KEEP, CLEAR] + list(cx.CHOICES["water_side"]), "default": KEEP}


USUAL = "usual"
_LAYOUT = {"profile": {"type": "string", "enum": [KEEP, CLEAR] + list(cx.LAYOUT["profile"]), "default": KEEP},
           "wants": {"type": "array", "items": {"type": "integer", "minimum": 0, "maximum": cx.WANTS_MOST},
                     "maxItems": len(cx.WANTS)},              # (none, or one for each)
           "stacks": {"type": "string", "enum": [KEEP, USUAL] + list(cx.LAYOUT["stacks"]), "default": KEEP},
           "ways": {"type": "string", "enum": [KEEP, USUAL] + list(cx.LAYOUT["ways"]), "default": KEEP},
           "velocity": {"type": "number", "minimum": -1.0, "maximum": cx.VELOCITY[1], "default": 0.0}}


def _values(doc, p):
    """(the place's data to be kept, the layouts studied or None): (0.729) with how the networks are to be organised, by a
    profile — which looks for the layout it prefers here — or said outright."""
    from . import mep_options as mo
    values = {key: "" if p[key] == CLEAR else p[key] for key in ("water_side", "sewer_side") if p.get(key)}
    what, profile, wants = p["what"], p.get("profile"), p.get("wants")
    if wants and len(wants) != len(cx.WANTS):
        raise CommandError("invalid_params", t("mep.opt.need_wants", n=len(cx.WANTS)))
    part, said, studied = mo.Recipe().values(what), {}, None
    for key in ("stacks", "ways"):
        if p.get(key) and key in part:
            said[key] = "" if p[key] == USUAL else p[key]
    if p.get("velocity") and "velocity" in part:
        if 0 < p["velocity"] < cx.VELOCITY[0]:
            raise CommandError("invalid_params", t("mep.opt.slow", least=_n(cx.VELOCITY[0])))
        said["velocity"] = max(p["velocity"], 0.0)
    if profile == CLEAR:
        values.update(part, profile="", wants={})
    elif profile:
        weights = dict(zip(cx.WANTS, wants or ()))
        if set(said) == set(part):                      # (the one already chosen among those compared)
            values.update(profile=profile, wants=weights)
        else:
            values, studied = mo.values_of(doc, what, values, profile, weights)
    elif said:                                          # (said by hand: no profile chose it)
        values.update(profile="", wants={})
    values.update(said)
    return values, studied


def _choice_lines(doc, found, studied):
    """(0.729) How it is organised, when that is not only the usual; and by whom it was chosen."""
    from . import mep_options as mo
    from . import mep_options_commands as words
    place = mw._sides(doc, found.values)
    recipe = mo.recipe_of(place)
    if not place["profile"] and recipe == mo.Recipe():
        return []
    out = [t("mep.opt.chosen", name=words.profile_name(place["profile"])) if place["profile"] else t("mep.opt.organised")]
    out += ["  " + line for line in words.how(recipe, found.what)]
    if studied is not None and len(studied.standing) == 1:
        out.append("  " + t("mep.opt.only_one", n=studied.laid))
    return out


def _lengths(found):
    """{system: metres of the pipes laid} — the fixtures' own branches apart."""
    out = {}
    for run in found.layout.runs:
        out[run.system] = out.get(run.system, 0.0) + sum(math.dist(a, b) for a, b in zip(run.points, run.points[1:]))
    return out


def _summary(doc, found, made=None, studied=None, put=None):
    """put (0.731): the mep_sewer.Plan of the chambers made now."""
    layout, read = found.layout, found.read
    storeys, keys = _storeys(doc), [v.key for v in read.levels]
    rooms = {r.id: r for r in read.rooms}

    def room(guid):
        r = rooms.get(guid)
        name = storeys.get(keys[r.storey], "") if r is not None and len(keys) > 1 else ""
        return "" if r is None else "{} ({})".format(r.name or "?", name) if name else r.name or "?"
    fixtures = sum(1 for r in read.rooms for f in r.fixtures if f.systems)
    lines, wanted = [], mw.WHAT[found.what]
    called = mep_sewer_commands.laid_names(doc, found, made is not None)      # (0.732)
    lengths = _lengths(found)
    if layout.runs or layout.stacks:
        lines += _choice_lines(doc, found, studied)
        lines.append(t("mep.water.laid"))
        for k, stack in enumerate(layout.stacks if "drains" in wanted else ()):
            lines.append("  " + t("mep.water.stack", n=called[k], system=_system(stack.system).lower(),
                                  rooms=", ".join(room(g) for g in stack.rooms)))
            if stack.through:
                lines.append("    " + t("mep.water.through", rooms=", ".join(room(g) for g in stack.through)))
        lines += ["  " + t("mep.water.length", system=_system(s), m=_n(lengths[s])) for s in mw.SYSTEMS if lengths.get(s)]
    if read.chain is not None and "cold" in wanted:     # (0.730)
        from . import mep_supply
        lines.append(t("mep.water.chain", way=mep_supply.way_words(doc, read.chain)))
    if found.entry:
        lines.append(t("mep.water.entry", side=t("mep.side." + mw._sides(doc, found.values)["water_side"])))
    if layout.discharge_z is not None:
        lines.append(t("mep.water.discharge", side=t("mep.side." + mw._sides(doc, found.values)["sewer_side"]),
                       slope=_n(100.0 * pl.SLOPE, 0), z=_n(read.levels[0].z - layout.discharge_z, 2)))
    if layout.stacks and "drains" in wanted:            # (0.731)
        spots, faults = mep_sewer.laid(found)
        lines += mep_sewer_commands.laid_lines(found, spots, faults if put is None else put.faults, called)
    told = []
    for code, data in layout.notes:
        if code == "through":
            continue
        things = data.get("stations") or ([data["station"]] if "station" in data else [])
        words = {"rooms": ", ".join(room(g) for g in data.get("rooms", [data["room"]] if "room" in data else [])),
                 "names": _names(doc, things),
                 "system": _system(data.get("system")).lower() if data.get("system") else "",
                 "n": data.get("stack", 0) + 1, "m": _n(data.get("m", 0.0)), "asked": _n(data.get("asked", 0.0)),
                 "zone": data.get("zone", ""), "group": t("mep.tz.group." + data["group"]).lower() if data.get("group") else
                 _system(data["system"]).lower() if data.get("system") else "",         # (0.746)
                 **{k: _n(data.get(k, 0.0), 2) for k in ("at", "depth", "short")}}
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
    values, studied = _values(doc, p)
    found = mw.plan(doc, p["what"], values)
    if not found.read.levels:
        raise CommandError("precondition", t("mep.water.no_building"))
    return found, values, studied


def _empty_words(found):
    """Why there is nothing to make: no fixture, or none of them in a room."""
    return t("mep.data.water_outside", n=len(found.read.outside)) if found.read.outside else t("mep.data.water_nothing")


def _nothing(found):
    return not found.layout.runs and not found.layout.stacks and not found.read.joins


def _preview(doc, p):
    found, _values_, studied = _plan(doc, p)
    n = sum(1 for r in found.read.rooms for f in r.fixtures if f.systems) + len(found.read.joins)
    same = found.idle and ("drains" not in mw.WHAT[p["what"]] or mep_sewer.plan(doc).idle)      # (0.731: a chamber taken away)
    words = _empty_words(found) if _nothing(found) and not found.read.remove else \
        t("mep.data.water_same") if same else t("mep.data.water_would", n=n)
    return dict(_summary(doc, found, studied=studied), would_change=not same, words=words)


@command("doc.mep.water.generate", ("Gerar águas e esgotos", "Generate water and drainage"), "mep", preview=_preview,
         params=dict({"what": {"type": "string", "enum": list(mw.WHAT), "default": "all"}, "water_side": dict(_SIDE),
                      "sewer_side": dict(_SIDE)}, **_LAYOUT))
def _generate(doc, p, context):
    """The water and drainage networks of every storey together, from the rooms and the fixtures in them: a stack where
    the rooms with drains stand one over another, in the corner nearest the WC; the cold water from the side it comes
    in by to each of those rooms and up to the storeys over; the hot from what heats it; the collectors under the
    ground floor from the stacks to the side the drains leave by, falling 2 %; every fixture joined. The ways go square
    to the building, by the corridors and along the walls, round the columns, and through a load-bearing wall or under
    a beam only when there is no other.

    what: "all" | "water" | "drains". water_side, sewer_side: the side of the plan ("up", "down", "left", "right"), kept
    in the project; "" leaves the project's, "unknown" takes it away — with none, the network starts at an open end and
    the stacks have no collector: that is said, not made up. profile (0.729): "economy" | "balanced" | "simple" |
    "maintenance" | "performance" | "custom" (with `wants`: how much pipe, ease of building, keeping off bedrooms and living
    rooms, and soon hot water count, 0 to 10 each): the ways this building's networks can be organised are studied and the
    one that profile prefers is made; "unknown": the usual one again. stacks ("usual" | "own"), ways ("usual" | "short" |
    "walls" | "away") and velocity (m/s the water is sized for; -1: the rule's) say it outright — what
    `doc.mep.alternatives` compared. It is kept with the project: updating follows it. One undo step. Run again it is made
    again without doubling;
    a network the architect locked, moved or drew on stays whole, and a fixture with a pipe of the architect's in its
    room is joined to that one. With no fixture nothing is made. (0.731) Every stack goes up to open over the roof, the terrace or
    the windows near it; the buried pipes get their inspection chambers; to a public network the pipe that goes on to it is
    begun; what cannot get there by its own weight is said. The result is a conceptual proposal: no diameter is
    worked out, nothing drilled. With preview: what would be made, nothing made."""
    found, values, studied = _plan(doc, p)
    if _nothing(found) and not found.read.remove:
        changed = mw.apply_values(doc, values, t("mep.cmd.water"))
        return dict(_summary(doc, found, studied=studied), created=[], removed=[], settled=changed, words=_empty_words(found))
    made, put, boxes, gone = mw.apply(doc, found, values, t("mep.cmd.water")), None, [], []
    if "drains" in mw.WHAT[p["what"]]:                  # (0.731)
        put, boxes, gone = mep_sewer.follow(doc, t("mep.cmd.water"))
    valves, off = mep_pieces.follow(doc, t("mep.cmd.water"))         # (0.739: on the pipes as they are now)
    out = _summary(doc, found, made, studied, put)
    if valves or off:
        out["lines"].append(t("mep.pc.followed", n=len(valves), gone=len(off)))
    out.update(created=made.pipes + made.fittings + boxes + valves, removed=made.removed + gone + off, chambers=boxes, unjoined=[
        {"fixture": g, "port": name, "system": s} for g, name, s in made.unjoined], loose=made.loose)
    n = out["fixtures"]
    short = len({g for g, _p, _s in made.unjoined})
    told = {"n": n + made.theirs, "joined": n - short + made.theirs, "pipes": len(made.pipes), "kept": made.kept}
    out["words"] = t("mep.data.water_same") if found.idle and not boxes and not gone else t("mep.data.chambers", n=len(boxes), gone=len(gone), kept=len(
        put.stay)) if found.idle else t("mep.data.water", **told) if made.whole else t("mep.data.water_mended", **told)
    return out


@command("doc.mep.water.lock", ("Trancar ou destrancar redes", "Lock or unlock networks"), "mep",
         params={"elements": _GUIDS, "locked": {"type": "boolean", "default": True}, "selected": {"type": "boolean"}})
def _lock(doc, p, context):
    """The whole networks the selected pipes are in, of those AutoMEP made, locked as they are (locked false: unlocked):
    generating again leaves them and `doc.mep.water.clear` too. (0.731) An inspection chamber selected is locked by itself; those on
    a locked network stay with it. The architect's own pipes need no lock: they are never touched. One undo step; nothing to
    change: none."""
    label, these = t("mep.cmd.lock" if p["locked"] else "mep.cmd.unlock"), list(p.get("elements") or ())
    changed, ours, other = mw.set_locked(doc, these, bool(p["locked"]), label)
    boxes, mine = mep_sewer.set_locked(doc, these, bool(p["locked"]), label)
    changed, ours, other = changed + boxes, ours + mine, other - mine
    if not ours:
        raise CommandError("precondition", t("mep.water.lock_need"))
    code = ("mep.data.locked" if p["locked"] else "mep.data.unlocked") if changed else "mep.data.lock_same"
    return {"networks": ours, "settled": changed, "other": other, "words": t(code, n=changed or ours), "lines": []}


@command("doc.mep.water.clear", ("Tirar as redes automáticas", "Remove the automatic networks"), "mep",
         params={"everything": {"type": "boolean", "default": False}})
def _clear(doc, p, context):
    """The water and drainage networks AutoMEP made, taken away, with their inspection chambers. Those the architect locked, moved
    or drew on stay (everything true: AutoMEP's part of them goes too). A pipe of the architect's is never touched. One undo
    step."""
    removed, kept = mw.clear(doc, t("mep.cmd.clear"), bool(p["everything"]))
    removed = removed + mep_sewer.clear(doc, t("mep.cmd.clear"), bool(p["everything"]))       # (0.731)
    return {"removed": removed, "objects": len(removed), "kept": kept,
            "words": t("mep.data.cleared", n=len(removed)) if removed else t("mep.data.cleared_none"),
            "lines": [t("mep.water.kept", n=kept)] if kept else []}
