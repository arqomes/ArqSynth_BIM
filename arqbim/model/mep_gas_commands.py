"""(0.736) AutoMEP's gas in the one registry (docs/ARQSYNTH_AUTOMEP.md §7-M): `doc.mep.gas.generate` (what gives the gas, the meters, the pipes
to the appliances that burn it, their taps, the diameters by what they burn) and `doc.mep.gas.state`. `doc.mep.made.clear` takes them away
and `doc.mep.electric.lock` locks them, as the others."""

from ..core.mep import context as cx
from ..core.mep import gas as gs
from ..i18n import t
from . import mep
from . import mep_gas as mg
from .commands import CommandError, command
from .mep_commands import CLEAR, LINES_MOST, _choice, _n, _names, _short

NOT_CHECKED = ("licence", "test", "air", "flue", "regulator", "electricity", "earth", "protection")
PLACE = ("gas", "gas_kind", "gas_side")


def _metres(value):
    return "{} m".format(_n(value, 2))


def _missing_lines(codes):
    order = ("gas", "gas_kind", "odd_kind", "gas_pressure", "hob", "heater", "other_power")
    return [t("mep.gs.miss." + code) for code in order if code in codes]


def _pending(place, meters, heaters):
    codes = [c for c in NOT_CHECKED if c != "flue" or heaters]
    out = [t("mep.el.pending")] + ["  " + t("mep.gs.pending." + c) for c in codes]
    if place["gas_pressure"] >= gs.MEDIUM:
        out.append("  " + t("mep.gs.pending.each"))
    return out + (["  " + t("mep.gs.pending.meter")] if meters else [])


def _method(place):
    """How the diameters were worked out: with the numbers used, the formula and what it is good for."""
    medium, gas = place["gas_pressure"] >= gs.MEDIUM, gs.GASES[place["gas_kind"]]
    return [t("mep.gs.method", kind=t("mep.gas_kind." + place["gas_kind"]).lower(), pressure=_n(place["gas_pressure"], 0), kwh=_n(gas.kwh),
              density=_n(gas.corrected, 2)),
            t("mep.gs.formula.medium" if medium else "mep.gs.formula.low"),
            t("mep.gs.limits", loss=_n(gs.LOSS[medium]), speed=_n(gs.FASTEST[medium], 0), extra=_n(100 * (gs.EXTRA - 1.0), 0)),
            t("mep.gs.at_once")]


def sizes_words(sizes):
    """«Ø15: 4,2 m, Ø22: 11 m» of {catalogue's key or a name: m}."""
    names = sorted(((int("".join(c for c in key.rsplit("_", 1)[-1] if c.isdigit()) or 0), v) for key, v in sizes.items()))
    return ", ".join("Ø{}: {} m".format(n, _n(v)) for n, v in names)


def _powers(found, options):
    out = []
    for kind, key in mg.POWER_OF.items():
        n = sum(1 for a in found if a.kind == kind)
        if n and options[key]:
            out.append(t("mep.gs.power." + key + (".one" if n == 1 else ""), n=n, kw=_n(options[key])))
    return out


# ---------------------------------------------------------------- making

def _summary(doc, plan):
    found, place = plan.read, plan.place
    names = {a.guid: a.name for a in found.appliances}
    lines = _missing_lines(plan.missing)
    if not found.appliances:
        lines.append(t("mep.gs.nothing_burns"))
    elif not plan.nothing:
        lines += _powers(found.appliances, plan.options)
    if plan.side:
        lines.append(t("mep.gs.side", side=t("mep.side." + plan.side).lower()))
    for code, d in plan.notes:
        lines.append(t("mep.gs.note." + code, **dict(d, **({"m": _n(d["m"], 2)} if "m" in d else {}),
                                                     **({"name": getattr(doc.get(d["name"]), "name", "")} if "name" in d else {}))))
    by_why = {}
    for g, why in plan.left.items():
        by_why.setdefault(why, []).append(names.get(g, ""))
    lines += [t("mep.gs.left." + why, names=", ".join(sorted(n for n in these if n))) for why, these in sorted(by_why.items())]
    if plan.units:
        lines.append(t("mep.gs.units", n=len(plan.units)))
    if plan.items and any(i.kind in (gs.BOTTLES, gs.BOX) for i in plan.items):
        lines.append(t("mep.gs.source." + place["gas"]))
    kept = plan.there
    lines += [t("mep.md.kept_locked", n=len(kept.locked))] if kept.locked else []
    by_hand = len(kept.by_hand) - len(plan.held)
    lines += [t("mep.md.kept_by_hand", n=by_hand)] if by_hand else []
    stays = sum(len(s.members) for s in found.stay if s.state != "theirs")
    lines += [t("mep.gs.stays", n=stays)] if stays else []
    return {"count": {k: sum(1 for i in plan.items if i.kind == k) for k in gs.KINDS}, "served": sorted(a.guid for a in plan.served),
            "left": [{"guid": g, "why": w} for g, w in sorted(plan.left.items())], "missing": plan.missing, "sized": not plan.missing,
            "notes": [dict(d, code=c) for c, d in plan.notes], "side": plan.side or place["gas_side"], "dwellings": len(plan.units),
            "kept_locked": len(kept.locked), "kept_by_hand": by_hand, "state": "conceptual", "lines": lines}


_OPTIONS = dict({key: _choice(cx.CHOICES[key]) for key in PLACE},
                gas_pressure={"type": "number", "minimum": -1.0, "maximum": cx.GAS["gas_pressure"][1], "default": 0.0},
                **{key: {"type": "number", "minimum": -1.0, "maximum": most, "default": 0.0} for key, (_least, most) in mg.KW.items()})


def _values(p):
    """What is said of the place, checked: {field: value} to be kept."""
    out = {key: "" if p[key] == CLEAR else p[key] for key in PLACE if p.get(key)}
    least, most = cx.GAS["gas_pressure"]
    if p["gas_pressure"]:
        if 0 < p["gas_pressure"] < least:
            raise CommandError("invalid_params", t("mep.supply.err.between", what=t("mep.field.gas_pressure"), least=_n(least, 0) + " mbar", most=_n(most, 0) + " mbar"))
        out["gas_pressure"] = max(0.0, float(p["gas_pressure"]))
    for key, (least, most) in mg.KW.items():
        if 0 < p[key] < least:
            raise CommandError("invalid_params", t("mep.supply.err.between", what=t("mep.gs.field." + key), least=_n(least, 0) + " kW", most=_n(most, 0) + " kW"))
    return out


def _tail(found):
    if not found.served and not found.items:
        return []
    kinds = {a.kind for a in found.read.appliances}
    return ([] if found.missing else _method(found.place)) + _pending(found.place, found.units, any(k != "gas_hob" for k in kinds)) + [t("mep.gs.concept")]


def _preview(doc, p):
    values = _values(p)
    found = mg.plan(doc, values, hob=p["hob"], heater=p["heater"])
    out = _summary(doc, found)
    now = mep.settings(doc)
    said = any(now[k] != v for k, v in values.items())
    n = len(found.items) - len(found.same)
    out["lines"] += _tail(found)
    words = t("mep.data.sl_none") if found.nothing else t("mep.data.sl_same") if found.idle and found.items else t("mep.data.sl_none") if found.idle else \
        t("mep.data.gs_would", n=n, served=len(found.served))
    return dict(out, would_change=said or not found.idle and not found.nothing, words=words)


@command("doc.mep.gas.generate", ("Gerar rede de gás", "Generate the gas pipes"), "mep", preview=_preview, params=_OPTIONS)
def _generate(doc, p, context):
    """The gas pipes: what gives the gas (bottles, or the cut-off box where it comes in from the ground's tank or the street) against an outer
    wall, clear of doors and windows; the pipes along the walls under the ceilings to every appliance of the project that burns gas; each one's
    tap; a meter by the door of each dwelling when there are several; and the diameters, by the flow, the speed and the pressure lost.

    gas: "bottles" | "tank" | "network" — how it gets here; gas_kind: "butane" | "propane" | "natural"; gas_pressure: mbar after the regulator;
    gas_side: the side of the plan it comes in by. These are the place's, kept as doc.mep.configure does ("" and 0: as they are; "unknown" and
    -1: taken away). hob, heater: kW of a gas hob and of a gas water heater, the makers' (0: as it was said the last time, -1: not known).
    Without `gas` nothing is made; without the rest the pipes are laid and not sized, and the result says what is missing.

    One undo step. Run again, only what changed is made; what the architect moved, changed or locked stays and is gone on from. The project of
    a gas installation, its test and its approval are for who is entitled to them: the result says what is still to be checked."""
    values = _values(p)
    if values:
        mep.set_settings(doc, values, False, t("mep.cmd.gas"))
    found = mg.plan(doc, None, hob=p["hob"], heater=p["heater"])
    if found.nothing:
        return dict(_summary(doc, found), created=[], removed=[], settled=False, words=t("mep.data.sl_none"))
    made, found = mg.apply(doc, found, t("mep.cmd.gas"))
    out = _summary(doc, found)
    if made.sizes:
        out["lines"].append(t("mep.gs.sized" if not found.missing else "mep.gs.laid", sizes=sizes_words(made.sizes)))
    if made.lost:
        worst = max(made.lost, key=lambda g: (made.lost[g], g))
        medium = found.place["gas_pressure"] >= gs.MEDIUM
        out["lines"].append(t("mep.gs.worst", name=getattr(doc.get(worst), "name", ""), mbar=_n(made.lost[worst], 2 if made.lost[worst] < 1 else 1),
                              most=_n(gs.LOSS[medium])))
        if made.lost[worst] > gs.LOSS[medium] + 1e-6:
            out["lines"].append(t("mep.gs.too_long"))
    if made.loose:
        out["lines"].append(t("mep.gs.loose_ends", n=made.loose))
    out["lines"] += _tail(found)
    out.update(created=made.fresh, removed=made.removed, pipes=made.pipes, sizes={k: round(v, 2) for k, v in made.sizes.items()},
               lost={g: round(v, 3) for g, v in made.lost.items()}, kept=len(found.same), settled=not found.idle,
               words=t("mep.data.sl_none") if found.idle and not found.items else t("mep.data.sl_same") if found.idle else
               t("mep.data.gs", n=len(made.fresh), served=len(found.served)))
    return out


# ---------------------------------------------------------------- as it is

def fault_words(doc, code, guid, d):
    """A fault of the report in one line."""
    o = doc.get(guid)
    digits = {"m": 2, "mbar": 2, "most": 1, "speed": 1, "litres": 0, "least": 1, "kw": 1}
    return t("mep.gs.fault." + code, name=o.name if o is not None else "", **{k: _n(v, digits[k]) if k in digits else v for k, v in d.items()})


@command("doc.mep.gas.state", ("Estado da rede de gás", "State of the gas pipes"), "mep", read_only=True)
def _state(doc, p, context):
    """The gas as it is now, whoever drew it: the appliances and whether it gets to them, the pipes by diameter, the pressure each loses,
    the taps, and what is not as it should be; then what the model cannot say. Changes nothing."""
    r = mg.report(doc)
    if not r.any:
        return {"appliances": [], "words": t("mep.data.gs_state_none"), "lines": []}
    lines = _missing_lines(r.missing) + _powers([s.a for s in r.appliances], r.options)
    told = []
    for s in r.appliances:
        where = " ({})".format(s.a.room.name) if s.a.room is not None and s.a.room.name else ""
        told.append("  " + s.a.name + where + ": " + (t("mep.gs.fed") if s.fed else t("mep.gs.not_fed")) +
                    (", " + t("mep.gs.loses", mbar=_n(s.lost, 2 if s.lost < 1 else 1)) if s.lost is not None else ""))
    lines += _short(told, 2 * LINES_MOST)
    if r.lengths:
        lines.append(t("mep.gs.sized" if not r.missing else "mep.gs.laid", sizes=sizes_words(r.lengths)))
    if r.meters:
        lines.append(t("mep.gs.meters", n=len(r.meters), names=_names(doc, r.meters)))
    lines += _short([fault_words(doc, *f) for f in r.faults], 2 * LINES_MOST)
    lines += [] if r.missing or not r.lengths else _method(r.place)
    lines += _pending(r.place, r.meters, any(s.a.kind != "gas_hob" for s in r.appliances))
    return {"appliances": [{"guid": s.a.guid, "name": s.a.name, "kind": s.a.kind, "room": s.a.room.id if s.a.room is not None else None, "kw": s.kw, "fed": s.fed,
                            "lost": round(s.lost, 3) if s.lost is not None else None, "tap": s.cock} for s in r.appliances],
            "sources": r.sources, "meters": r.meters, "taps": r.cocks, "lengths": {k: round(v, 2) for k, v in r.lengths.items()},
            "speed": {g: round(v, 2) for g, v in r.speed.items()}, "missing": r.missing, "faults": [dict(d, code=c, element=g) for c, g, d in r.faults],
            "not_checked": list(NOT_CHECKED), "state": r.state, "words": t("mep.data.gs_state", n=len(r.appliances), problems=len(r.faults)), "lines": lines}
