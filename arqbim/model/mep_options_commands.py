"""(0.729) AutoMEP's alternatives in the one registry (docs/ARQSYNTH_AUTOMEP.md §7-F): `doc.mep.alternatives` (the ways
the water and drainage can be organised, the few the profiles of conception prefer made in a trial and compared; changes
nothing), and `doc.mep.alternatives.keep` / `.forget` (one kept with the project by name: its recipe and what it measured,
no pipe). To use one, `doc.mep.water.generate` takes its profile, or its own stacks, ways and velocity.

The words of an alternative are written once here (Words), for the panel's text and for the window that puts them side by
side (ui/mep_options_window.py)."""

from ..core.mep import context as cx
from ..core.mep import options as op
from ..core.mep import plumbing as pl
from ..i18n import t
from . import mep_options as mo
from . import mep_water as mw
from .commands import CommandError, command
from .mep_budget import written
from .mep_commands import CLEAR, KEEP, _n, _system

WHAT = {"type": "string", "enum": list(mw.WHAT), "default": "all"}
WANTS = {"type": "array", "items": {"type": "integer", "minimum": 0, "maximum": op.MOST}, "minItems": len(op.WANTS),
         "maxItems": len(op.WANTS)}         # how much each of op.WANTS counts, in their order
NAME = {"type": "string", "maxLength": 60}
SIDES = {key: {"type": "string", "enum": [KEEP, CLEAR] + list(cx.CHOICES[key]), "default": KEEP}
         for key in ("water_side", "sewer_side")}   # (said for the comparison alone: kept with the project by the one used)
DIGITS = {"pipe": 1, "living": 1, "thick": 1}
OTHERS_MOST = 4


def wants_of(values):
    """{priority: how much} of the list a command takes, or None."""
    return dict(zip(op.WANTS, values)) if values else None


def sides_of(p):
    """The sides said with the comparison, as the place's data: of those not said, the project's hold."""
    return {key: "" if p[key] == CLEAR else p[key] for key in SIDES if p.get(key)}


# ---------------------------------------------------------------- an alternative in words

def profile_name(profile):
    return t("mep.opt.profile." + profile)


def title(one):
    return " · ".join(profile_name(p) for p in one.profiles)


def how(recipe, what="all"):
    """How it is organised, a line each."""
    out = []
    if "cold" in mw.WHAT[what]:
        out.append(t("mep.opt.ways." + (recipe.ways or "usual")))
    if "drains" in mw.WHAT[what]:
        out.append(t("mep.opt.stacks." + (recipe.stacks or "usual")))
    if recipe.velocity and "cold" in mw.WHAT[what]:
        out.append(t("mep.opt.velocity", v=_n(recipe.velocity)))
    return out


def brief(recipe, what="all"):
    """How it is organised, in a few words."""
    out = [t("mep.opt.brief.ways." + (recipe.ways or "usual"))] if "cold" in mw.WHAT[what] else []
    if "drains" in mw.WHAT[what]:
        out.append(t("mep.opt.brief.stacks." + (recipe.stacks or "usual")))
    if recipe.velocity and "cold" in mw.WHAT[what]:
        out.append("{} m/s".format(_n(recipe.velocity)))
    return " · ".join(out)


def numbers(made):
    """What it takes, measured on its pipes."""
    order = [s for s in mw.SYSTEMS if made.lengths.get(s)]
    sizes = {}
    for by_size in made.lengths.values():
        for mm, m in by_size.items():
            sizes[mm] = sizes.get(mm, 0.0) + m
    out = [t("mep.opt.pipe", m=_n(made.pipe), parts=", ".join(
        "{} {}".format(_system(s).lower(), _n(sum(made.lengths[s].values()))) for s in order))]
    out.append(t("mep.opt.sizes", sizes=", ".join("Ø{} {} m".format(mm, _n(m)) for mm, m in sorted(sizes.items()))))
    out.append(t("mep.opt.pieces", bends=made.joints.get("bend", 0), tees=made.joints.get("tee", 0), stacks=made.stacks))
    walls = made.clashes.get("partition", 0) + made.clashes.get("bearing_wall", 0)
    out.append(t("mep.opt.through", walls=walls, bearing=made.clashes.get("bearing_wall", 0),
                 slabs=made.clashes.get("slab_passage", 0)))
    out.append(t("mep.opt.conflicts", n=made.conflicts) if made.conflicts else t("mep.opt.no_conflicts"))
    if made.needed is not None:
        out.append(t("mep.opt.needed", kpa=_n(made.needed, 0)))
    if made.wait is not None:
        out.append(t("mep.opt.wait", s=_n(made.wait, 0)))
    if made.unjoined:
        out.append(t("mep.opt.unjoined", n=made.unjoined))
    if made.cost is not None:
        out.append(t("mep.opt.cost", v=written(made.cost, made.coin)))
    return out


def checks(made):
    """What was worked out of its networks and what is still to be: a line for those of a system alike."""
    rows = {}
    for net in made.nets:
        said = t("mep.calc." + net.calc)
        if net.why:
            said += ": " + t("mep.size.why." + net.why)
        elif net.problems:
            said += ": " + ", ".join(t("mep.opt.problem." + code) for code, _g in net.problems)
        elif net.missing:
            said += " ({})".format(", ".join(t("mep.size.miss." + m) for m in net.missing))
        rows[net.system, said] = rows.get((net.system, said), 0) + 1
    return ["{}{}: {}".format(_system(s), " (×{})".format(n) if n > 1 else "", said) for (s, said), n in rows.items()]


def merits(one):
    """(its advantages, its drawbacks) in words."""
    def value(code, v):
        return written(v, one.made.coin) if code == "cost" else _n(v, DIGITS.get(code, 0))

    def said(sign, rows):
        return [t("mep.opt.{}.{}".format(sign, code), v=value(code, v), o=value(code, o)) for code, v, o in rows]
    return said("pro", one.pros), said("con", one.cons)


def reason(found):
    """Why the one recommended is."""
    if found.best is None:
        return []
    pros, cons = merits(found.best)
    name = profile_name(found.by)
    if found.explored.place["profile"] == found.by:
        name += t("mep.opt.best.its")                   # (chosen before: that is why, and it is said)
    out = [t("mep.opt.best", name=name, why=t("mep.opt.for." + found.by))]
    if pros:
        out.append("  " + t("mep.opt.gains", what="; ".join(pros)))
    if cons:
        out.append("  " + t("mep.opt.loses", what="; ".join(cons)))
    return out


def lacks(found):
    """What is missing in them all because the project does not say it, or has no such thing."""
    notes = found.explored.found[0].layout.layout.notes if found.explored.found else ()
    return [t("mep.opt.lacks", what=t("mep.water.note." + code)) for code, _data in notes
            if code in ("no_entry", "no_discharge", "no_heater")]


def against(candidate, usual, what="all"):
    """What a layout takes more or less than the usual one, estimated before its pipes are made."""
    a, b = candidate.numbers, usual.numbers
    if candidate is usual:
        parts = [t("mep.opt.than.none")]
    else:
        parts = []
        for code in ("pipe", "joints", "walls", "slabs"):
            gap = getattr(a, code) - getattr(b, code)
            if abs(gap) >= op.STEP.get(code, 0.5):
                parts.append(t("mep.opt.than." + code, n=("+" if gap > 0 else "−") + _n(abs(gap), DIGITS.get(code, 0))))
        parts = parts or [t("mep.opt.than.same")]
    if "cold" in mw.WHAT[what]:
        parts.append(t("mep.opt.than.living", m=_n(a.living)) if a.living >= 0.05 else t("mep.opt.than.living_none"))
    return ", ".join(parts)


def notes(found, what="all"):
    """What holds for them all: what was tried, what they do not differ in, what nobody can judge here."""
    x = found if isinstance(found, mo.Explored) else found.explored
    out = []
    if len(x.standing) == 1:
        out.append(t("mep.opt.only_one", n=x.laid))
    else:
        out.append(t("mep.opt.studied", n=x.laid, m=len(x.standing), k=sum(c.efficient for c in x.standing)))
    if len(x.found) > len(x.standing):
        out.append(t("mep.opt.refused", n=len(x.found) - len(x.standing)))
    if getattr(found, "stay", 0):
        out.append(t("mep.opt.stay", n=found.stay))
    out.append(t("mep.opt.fixed" if "drains" in mw.WHAT[what] else "mep.opt.fixed_water"))
    if getattr(found, "costed", False):                 # (0.744)
        out += [t("mep.opt.unknown_costed"), t("mep.opt.cost_note")]
        if found.unpriced:
            out.append(t("mep.opt.cost_left", what=_named(found.unpriced)))
    elif getattr(found, "unpriced", None):
        out += [t("mep.opt.unknown_costed"), t("mep.opt.cost_missing", what=_named(found.unpriced))]
    else:
        out.append(t("mep.opt.unknown"))
    return out


def _named(lines):
    names = list(dict.fromkeys(x.words for x in lines))
    said = ", ".join(names[:OTHERS_MOST])
    return t("mep.opt.and_more", what=said, n=len(names) - OTHERS_MOST) if len(names) > OTHERS_MOST else said


def kept_line(row, explored=None):
    recipe = mo.recipe_of(row)
    said = "«{}»: {}".format(row["name"], brief(recipe, row["what"]))
    if (row.get("measured") or {}).get("pipe"):
        said += ", {} m".format(_n(row["measured"]["pipe"]))
    if explored is not None:
        said += ". " + t("mep.opt.still" if mo.still(explored, row) else "mep.opt.changed")
    return said


# ---------------------------------------------------------------- compared

def _measured(made):
    return {"pipe": round(made.pipe, 1), "joints": made.pieces, "conflicts": made.conflicts,
            "needed_kpa": None if made.needed is None else round(made.needed, 1),
            "wait_s": None if made.wait is None else round(made.wait, 1), **({} if made.cost is None else {"cost": made.cost})}


def _row(one):
    out = {"profiles": list(one.profiles), "stacks": one.recipe.stacks, "ways": one.recipe.ways,
           "velocity": one.recipe.velocity}
    if one.made is not None:
        m = one.made
        out.update(_measured(m), lengths_m={s: {str(mm): round(v, 2) for mm, v in sorted(by.items())} for s, by in m.lengths.items()},
                   bends=m.joints.get("bend", 0), tees=m.joints.get("tee", 0), uprights=m.stacks, clashes=dict(m.clashes),
                   unjoined=m.unjoined, checks=[{"system": n.system, "calculation": n.calc, "missing": n.missing,
                                                 "problems": [c for c, _g in n.problems]} for n in m.nets])
    if one.candidate is not None:
        out["over_rooms_m"] = round(one.candidate.numbers.living, 1)
    return dict(out, advantages=[c for c, _v, _o in one.pros], drawbacks=[c for c, _v, _o in one.cons])


def text(found, what="all", kept=()):
    """The whole comparison as lines."""
    lines, usual = [], found.explored.found[0]
    for one in found.cards:
        lines.append(title(one) + (" — " + t("mep.opt.recommended") if one is found.best else ""))
        lines += ["  " + line for line in how(one.recipe, what) + numbers(one.made) + checks(one.made)]
        pros, cons = merits(one)
        lines += ["  + " + line for line in pros] + ["  − " + line for line in cons]
        if "simple" in one.profiles:
            lines.append("  " + t("mep.opt.simple"))
    lines += reason(found) + lacks(found)
    made = {id(a.candidate) for a in found.cards}
    others = [c for c in found.explored.standing if c.efficient and id(c) not in made]
    if others:
        lines.append(t("mep.opt.others"))
        lines += ["  {}: {}".format(brief(mo.Recipe(c.choice.stacks, c.choice.ways), what), against(c, usual, what))
                  for c in others[:OTHERS_MOST]]
    if kept:
        lines.append(t("mep.opt.kept"))
        lines += ["  " + kept_line(r, found.explored if r["what"] == what else None) for r in kept]
    return lines + notes(found, what) + [t("mep.opt.how_to_use")]


@command("doc.mep.alternatives", ("Comparar alternativas das redes", "Compare the networks' alternatives"), "mep",
         read_only=True, params=dict({"what": dict(WHAT), "wants": dict(WANTS)}, **SIDES))
def _alternatives(doc, p, context):
    """The ways this building's water and drainage can be organised (§45, §46): each laid and measured, those that leave
    something unserved or go through more load-bearing walls put aside, the efficient ones (Pareto) told; then the one
    each profile of conception prefers — economy, balanced, easy to build, easy to maintain, high performance — made and
    sized in a trial: its pipes by system and diameter, bends and tees, stacks, walls and slabs gone through, conflicts,
    the pressure it needs, the wait for hot water, its checks done and pending, its advantages and drawbacks against the
    others; and the one recommended (by the project's profile, else the balanced one) and why. The networks there are now
    are measured too. The energy and the durability are told as not judged: the project has no data for them; so is the cost, unless the
    architect gave the pipes' prices (doc.mep.budget.price): it is then compared, and never what one is recommended for.

    wants: [pipe, easy to build, away from bedrooms and living rooms, hot water soon], 0 to 10 each: the architect's own
    priorities, one alternative more. water_side, sewer_side: where the water comes in and the drains leave, for this
    comparison (left out: the project's); without them the networks have no entry and no collector. Changes nothing. It takes some seconds to a minute or two."""
    what, wants = p["what"], wants_of(p.get("wants"))
    profiles = op.PROFILES + ((op.CUSTOM,) if wants else ())
    found = mo.compare(doc, what, sides_of(p), profiles, wants, label=t("mep.cmd.water"))
    if not found.explored.found:
        there = found.explored.read
        return {"alternatives": [], "words": t("mep.data.water_outside", n=len(there.outside)) if there.outside else
                t("mep.data.water_nothing"), "lines": []}
    return {"alternatives": [_row(a) for a in found.cards], "recommended": found.by,
            "studied": found.explored.laid, "efficient": sum(c.efficient for c in found.explored.standing),
            "not_judged": [x for x in op.UNKNOWN if x != "cost" or not found.costed], "kept": mo.kept(doc),
            "words": t("mep.data.alternatives", n=len(found.alternatives), laid=found.explored.laid),
            "lines": text(found, what, mo.kept(doc))}


# ---------------------------------------------------------------- kept by name

@command("doc.mep.alternatives.keep", ("Guardar uma alternativa", "Keep an alternative"), "mep", required=("name",),
         params={"name": dict(NAME), "what": dict(WHAT), "profile": {"type": "string", "enum": [""] + list(op.PROFILES) + [op.CUSTOM],
                                                                     "default": ""},
                 "stacks": {"type": "string", "enum": [""] + list(cx.LAYOUT["stacks"]), "default": ""},
                 "ways": {"type": "string", "enum": [""] + list(cx.LAYOUT["ways"]), "default": ""},
                 "velocity": {"type": "number", "minimum": 0.0, "maximum": cx.VELOCITY[1], "default": 0.0},
                 "measured": {"type": "object"}, **SIDES})
def _keep(doc, p, context):
    """An alternative kept with the project under a name — how it is organised and what it measured, not its pipes: the
    networks do not change. The same name again: the new one takes its place. One undo step."""
    name = p["name"].strip()
    if not name:
        raise CommandError("invalid_params", t("mep.opt.need_name"))
    rows = [r for r in mo.kept(doc) if r["name"] != name]
    if len(rows) >= mo.KEPT_MOST:
        raise CommandError("precondition", t("mep.opt.too_many", n=mo.KEPT_MOST))
    explored = mo.explore(doc, p["what"], sides_of(p))
    sign = explored.signs.get(pl.Choice(p["stacks"], p["ways"]))
    rows.append({"name": name, "what": p["what"], "profile": p["profile"], "stacks": p["stacks"], "ways": p["ways"],
                 "velocity": p["velocity"], "sign": sign, "measured": dict(p.get("measured") or {})})
    mo.write_kept(doc, rows, t("mep.cmd.keep_option"))
    return {"kept": rows, "words": t("mep.data.option_kept", name=name), "lines": [kept_line(rows[-1])]}


@command("doc.mep.alternatives.forget", ("Esquecer uma alternativa guardada", "Forget a kept alternative"), "mep",
         required=("name",), params={"name": dict(NAME)})
def _forget(doc, p, context):
    """A kept alternative taken off the project's list. The networks do not change. One undo step."""
    rows = mo.kept(doc)
    left = [r for r in rows if r["name"] != p["name"].strip()]
    if len(left) == len(rows):
        raise CommandError("precondition", t("mep.opt.no_such", name=p["name"]))
    mo.write_kept(doc, left, t("mep.cmd.forget_option"))
    return {"kept": left, "words": t("mep.data.option_forgotten", name=p["name"]), "lines": []}
