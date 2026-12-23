"""(0.741) AutoMEP's rainwater in the one registry (docs/ARQSYNTH_AUTOMEP.md §7-P, §7-Q): `doc.mep.rain.generate` (the gutters, their outlets, the
downpipes, the flat roofs' drains; 0.742: the buried collectors, their chambers and the way out) and `doc.mep.rain.state`. `doc.mep.made.clear` takes them away and
`doc.mep.electric.lock` locks them, as the others."""

import math

from ..core import rainwater
from ..core.mep import context as cx
from ..core.mep import rain as rn
from ..core.mep import rain_out as ro
from ..core.mep import reuse as ru
from ..i18n import t
from ..ifc.architecture import GUTTER_SHAPES
from . import mep
from . import mep_rain as mr
from . import mep_rain_out as mo
from . import mep_reuse as mu
from .commands import CommandError, command
from .mep_commands import LINES_MOST, _n, _names, _short, reuse_values
from .mep_gas_commands import sizes_words

NOT_CHECKED = ("where", "falls", "openings", "leaves", "noise", "rule")
REUSE_OPEN = tuple("reuse_" + c for c in ("filter", "quality", "balance", "overflow", "ground", "top_up", "signs"))        # (0.743)
DIGITS = {"m2": 0, "m": 1, "flow": 2, "most": 2, "at_": 2, "depth": 2, "pc": 2, "d": 0, "asked": 0, "cm": 0}
FINE = ("lowered", "too_deep", "near_wall", "short")    # told to the centimetre


def _m3(litres):
    return _n(litres / 1000.0, 1)


def _numbers(doc, d, code=""):
    """What a note or a fault says, in words."""
    out = {}
    for k, v in d.items():
        if k in ("litres", "need"):                         # (0.743)
            out[k] = _m3(v)
        elif k in DIGITS:
            out[k] = _n(v, 2 if k == "m" and code in FINE else DIGITS[k])
        elif k == "side":
            out[k] = t("mep.side." + v)
        elif k == "what":
            out[k] = t("mep.rw.fault.{}.{}".format(code, v))
        elif k == "names":
            out[k] = _names(doc, v)
        elif k != "at":
            out[k] = v
    return out


def _rain_line(rain, whose):
    return t("mep.rw.no_rain") if whose == "assumed" else t("mep.rw.rain." + whose, mm=_n(rain, 0))


def _method(buried=False):
    return [t("mep.rw.method"), t("mep.rw.formula.gutter"), t("mep.rw.formula.pipe"), t("mep.rw.formula.mouth")] + ([t("mep.rw.formula.collector")] if buried else [])


def _reuse_method(pump=True):
    """(0.743) pump: whether there is one to size."""
    return [t("mep.rw.formula.reuse_need", mixed=_n(ru.GARDEN["mixed"], 0), lawn=_n(ru.GARDEN["lawn"], 0), wash=_n(ru.WASH, 0)), t("mep.rw.formula.reuse_rain")] + ([t("mep.rw.formula.reuse_pump")] if pump else [])


def open_codes(place, flats, buried, reuse=False):
    """What nobody has checked, by what is said of where the water goes: codes of mep.rw.pending. reuse (0.743): some of it is kept."""
    to = place["rain_to"]
    where = ["where"] if not to else [to] + (["side"] if not (place["rain_side"] or place["sewer_side"]) else []) + \
        (["depth"] if to in cx.RAIN_AWAY and not place["rain_depth"] else [])
    return where + (["cover"] if buried else []) + (list(REUSE_OPEN) if reuse else []) + [c for c in NOT_CHECKED if c not in ("where", "falls") or c == "falls" and flats]


def _pending(place, flats, buried, reuse=False):
    return [t("mep.el.pending")] + ["  " + t("mep.rw.pending." + c) for c in open_codes(place, flats, buried, reuse)]


# ---------------------------------------------------------------- making

def _summary(doc, plan):
    lines = []
    kinds = {k: sum(1 for i in plan.items if i.kind == k) for k in mr.KINDS}
    if plan.nothing:
        lines.append(t("mep.rw.nothing"))
    else:
        if plan.items or plan.pipes:
            lines.append(_rain_line(plan.rain, plan.whose))
            lines.append(t("mep.rw.count", gutters=kinds["gutter"], outlets=kinds["outlet"], drains=kinds["drain"], pipes=len(plan.pipes)))
    for w, h, shape in sorted({(i.data["w"], i.data["h"], i.data["shape"]) for i in plan.items if i.kind == "gutter"}):
        cm = lambda v: _n(100 * v, 0 if abs(100 * v - round(100 * v)) < 0.05 else 1)            # noqa: E731
        lines.append(t("mep.rw.section_half", size=cm(w)) if shape == GUTTER_SHAPES[1] else t("mep.rw.section", size="{} × {}".format(cm(w), cm(h))))
    worst = max(plan.pipes, key=lambda p: p.area, default=None)
    if worst is not None and plan.rain:
        flat = worst.role in {"o{}".format(k) for k, i in enumerate(plan.items) if i.kind == "drain"}
        gutter = next((v for v in plan.lines if not v.guid), plan.lines[0] if plan.lines else None)
        head = rn.OVER_DRAIN if flat or gutter is None else gutter.head
        lines.append(t("mep.rw.each", m2=_n(worst.area, 0), flow=_n(rainwater.flow(worst.area, mm_h=plan.rain), 2), most=_n(rn.pipe_carries(dict(rn.PIPES)[worst.size], head), 2)))
    lines += _out_lines(plan) + _reuse_lines(doc, plan)
    lines += [t("mep.rw.note." + code, **_numbers(doc, d, code)) for code, d in plan.notes]
    downs = [p.down for p in plan.pipes]
    crossing = sum(1 for d in downs if d.crosses)
    drains = kinds["drain"]
    lines += [t("mep.rw.crosses", n=crossing)] if crossing else []
    lines += [t("mep.rw.through", n=drains)] if drains else []
    far = [p for p in plan.pipes if p.down.shift > rn.SHIFT * dict(rn.PIPES)[p.size] + 1e-6]
    lines += [t("mep.rw.shift", n=len(far), m=_n(max(p.down.shift for p in far), 2))] if far else []
    hangs = sum(1 for d in downs if d.hangs)
    lines += [t("mep.rw.hangs", n=hangs)] if hangs else []
    kept = plan.there
    by_hand = len(kept.by_hand) - len(plan.held)
    lines += [t("mep.md.kept_locked", n=len(kept.locked))] if kept.locked else []
    lines += [t("mep.md.kept_by_hand", n=by_hand)] if by_hand else []
    stays = sum(len(members) for members, state, _f in plan.stay if state != "theirs") + sum(1 for g in plan.held if g in {c.guid for c in mo.chambers(doc) + mu.pieces(doc)}) + len(plan.stay_reuse)
    lines += [t("mep.rw.stays", n=stays)] if stays else []
    return {"count": dict(kinds, pipes=len(plan.pipes)), "rain": plan.rain, "rain_of": plan.whose, "sized": plan.rain is not None,
            "notes": [dict({k: v for k, v in d.items()}, code=c) for c, d in plan.notes],
            "downpipes": [{"size": p.size, "area": round(p.area, 1), "at": [round(v, 3) for v in p.points[-1]], "by_corner": p.down.corner,
                           "shift": round(p.down.shift, 2), "crosses": p.down.crosses} for p in plan.pipes],
            "out": _out_data(plan), "reuse": _reuse_data(plan), "kept_locked": len(kept.locked), "kept_by_hand": by_hand, "state": "conceptual", "lines": lines}


def _metres(out):
    return sum(math.dist(a, b) for r in out.runs for p in r.parts for a, b in zip(p.points, p.points[1:]))


def _out_lines(plan):
    """(0.742) What is buried, and where it goes."""
    found = plan.out
    if found is None:
        return []
    boxes = sum(1 for i in plan.items if i.kind == mo.CHAMBER)
    lines = [t("mep.rw.out", boxes=boxes, m=_n(_metres(found.out), 0), fall=_n(100.0 * ro.SLOPE, 0))]
    lines += [t("mep.rw.out_theirs", n=found.theirs)] if found.theirs else []
    lines.append(t("mep.rw.out_to", to=t("mep.rain_to." + found.to), side=t("mep.side." + found.side), m=_n(found.depth, 2)))
    lines += [t("mep.rw.out_side")] if found.guessed else []
    lines += [t("mep.rw.out_fits", depth=_n(found.asked, 2))] if found.asked and not found.short else []
    return lines


def _out_data(plan):
    found = plan.out
    if found is None:
        return None
    return {"to": found.to, "side": found.side, "side_guessed": found.guessed, "depth": round(found.depth, 3), "short": round(found.short, 3), "lost": len(found.out.lost),
            "lowered": round(found.out.lowered, 3), "fall": ro.SLOPE, "metres": round(_metres(found.out), 2),
            "collectors": [{"size": p.size, "flow": round(p.flow, 3), "points": [[round(v, 3) for v in q] for q in p.points]} for r in found.out.runs for p in r.parts]}


def _reuse_lines(doc, plan):
    """(0.743) What is kept of it: the tank and why it is as big as it is, the taps, the pump."""
    found = plan.reuse
    if found is None:
        return []
    need, lines = found.need, []
    if found.guid:
        lines.append(t("mep.rw.keep_there" if found.filled else "mep.rw.keep_dry", name=doc.get(found.guid).name, m3=_m3(found.kept)))
    else:
        s = found.shape
        lines.append(t("mep.rw.keep", m3=_m3(s.litres), w=_n(s.w, 2), d=_n(s.d, 2), h=_n(s.dug, 2), off=_n(found.off, 1)))
    lines += [t("mep.rw.keep_first")] if found.filled else []
    if need.daily and not found.guid:
        lines += [t("mep.rw.keep_days", days=_n(need.days, 0))] if not need.days_said and not need.said else []
    if need.daily:
        what = [t("mep.rw.keep_use." + k, n=_n(v, 0)) for k, v in (("garden", need.garden), ("wash", need.wash)) if v]
        lines.append(t("mep.rw.keep_use", daily=_n(need.daily, 0), what=", ".join(what), days=_n(found.kept / need.daily, 0)))
    if found.area and not found.guid:
        lines.append(t("mep.rw.keep_gives", m2=_n(found.area, 0), m3=_n(need.yields / 1000.0, 0)) if need.yields is not None else t("mep.rw.keep_no_year"))
        lines += [t("mep.rw.keep." + c, asked=_m3(need.asked)) for c in need.codes]
    if found.net is not None and found.net.runs:
        lines.append(t("mep.rw.keep_taps", n=len(found.net.runs), m=_n(_reuse_metres(found), 0)))
        lines.append(t("mep.rw.keep_pump", flow=_n(found.pump.flow, 2), head=_n(found.pump.head, 0)))
    return lines


def _reuse_metres(found):
    return sum(math.dist(a, b) for run in found.net.runs for a, b in zip(run.points, run.points[1:]))


def _reuse_data(plan):
    found = plan.reuse
    if found is None:
        return None
    need, runs = found.need, found.net.runs if found.net is not None else []
    return {"tank": found.guid or None, "litres": round(found.kept, 1), "size": None if found.shape is None else [found.shape.w, found.shape.d, round(found.shape.dug, 2)],
            "from_house": round(found.off, 2), "daily": round(need.daily, 1), "days": need.days, "days_said": need.days_said, "asked": round(need.asked, 1),
            "yields": None if need.yields is None else round(need.yields, 0), "limits": list(need.codes), "roof": round(found.area, 1), "filled": found.filled,
            "taps": len(runs), "metres": round(_reuse_metres(found), 2) if runs else 0.0,
            "pump": None if found.pump is None else {"flow": round(found.pump.flow, 3), "head": round(found.pump.head, 2)}}


_KEEP = ["", "unknown"]                 # as it is | taken away
_OPTIONS = {"rain": {"type": "number", "minimum": -1.0, "maximum": cx.RAIN[1], "default": 0.0},
            "shape": {"type": "string", "enum": ["", *GUTTER_SHAPES], "default": ""},
            "rain_to": {"type": "string", "enum": _KEEP + list(cx.CHOICES["rain_to"]), "default": ""},
            "rain_side": {"type": "string", "enum": _KEEP + list(cx.CHOICES["rain_side"]), "default": ""},
            "rain_depth": {"type": "number", "minimum": -1.0, "maximum": cx.RAIN_OUT["rain_depth"][1], "default": 0.0},
            "garden_kind": {"type": "string", "enum": _KEEP + list(cx.CHOICES["garden_kind"]), "default": ""},           # (0.743)
            **{key: {"type": "number", "minimum": -1.0, "maximum": most, "default": 0.0} for key, (_least, most) in cx.REUSE.items()}}


def _values(p):
    """What is said of the place, checked: {field: value} to be kept."""
    values = {k: "" if p[k] == "unknown" else p[k] for k in ("rain_to", "rain_side", "garden_kind") if p[k]}
    values.update(reuse_values(p))
    if p["rain_depth"]:
        least, most = cx.RAIN_OUT["rain_depth"]
        if 0 <= p["rain_depth"] < least:
            raise CommandError("invalid_params", t("mep.supply.err.between", what=t("mep.field.rain_depth"), least=_n(least, 2) + " m", most=_n(most) + " m"))
        values["rain_depth"] = max(0.0, float(p["rain_depth"]))
    if not p["rain"]:
        return values
    if 0 <= p["rain"] < cx.RAIN[0]:
        raise CommandError("invalid_params", t("mep.err.rain", least=_n(cx.RAIN[0], 0), most=_n(cx.RAIN[1], 0)))
    return dict(values, rain=max(0.0, float(p["rain"])))


def _again(p):
    """(0.743) Whether the rainwater to be kept is asked for in these words: a tank he had deleted comes back."""
    return any(p[k] > 0 for k in ("reuse_garden", "reuse_paving", "reuse_litres"))


def _tail(doc, plan, values):
    if not plan.pipes and not plan.items:
        return []
    place, buried, kept = dict(mep.settings(doc), **values), plan.out is not None, plan.reuse is not None
    return (_method(buried) if plan.rain else []) + (_reuse_method(plan.reuse.pump is not None) if kept else []) + [t("mep.rw.concept_out" if buried else "mep.rw.concept")] + \
        ([t("mep.rw.concept_reuse")] if kept else []) + _pending(place, any(i.kind == "drain" for i in plan.items), buried, kept)


def _preview(doc, p):
    values = _values(p)
    found = mr.plan(doc, values, _again(p), shape=p["shape"])
    out = _summary(doc, found)
    now = mep.settings(doc)
    out["lines"] += _tail(doc, found, values)
    words = t("mep.data.sl_none") if found.nothing else t("mep.data.sl_same") if found.idle and found.items else t("mep.data.sl_none") if found.idle else \
        t("mep.data.rw_would", n=len(found.items) - len(found.same), pipes=len(found.pipes))
    return dict(out, would_change=any(now[k] != v for k, v in values.items()) or not found.idle and not found.nothing, words=words)


@command("doc.mep.rain.generate", ("Gerar águas pluviais", "Generate the rainwater"), "mep", preview=_preview, params=_OPTIONS)
def _generate(doc, p, context):
    """The rainwater of the project's roofs: a gutter along each eave that has none, joined round the corners; the outlets where they are needed,
    by the building's corners and clear of doors and windows; the downpipes against the walls to the ground, with bends of 45°; on a flat roof,
    its drains and their pipes out to the front. The architect's own gutters and drains stay and are gone on from.

    rain: the place's intensity in mm/h of a rain of 5 minutes, kept as doc.mep.configure does (0: as it is, -1: taken away); with none, that of
    the region chosen in the Verifier. With neither, the pieces are laid by the distances only and are not sized: the result says so.
    shape: the new gutters' section, "caixa" | "meia_cana" ("": as those there are).
    (0.742) rain_to: what takes the water — "public" (the public rain network), "street" (the street's gutter), "ground" (it stays in the lot),
    "existing" (a network already there); rain_side: the side of the plan it leaves by, "up" | "down" | "left" | "right" (nobody says it: the
    drains'); rain_depth: how deep (m, under the ground floor) what takes it is. All kept as doc.mep.configure does ("" and 0: as they are;
    "unknown" and -1: taken away). With them, buried collectors go round the building from the foot of each downpipe to the last chamber, falling
    1 %, with a chamber at each turn, joint and way out and every 15 m; with no rain_to the pipes stop at the ground.
    (0.743) reuse_garden, reuse_paving: m² of garden to water and of paving to wash with the rainwater; garden_kind: "mixed" | "lawn"; reuse_days: how
    many days with no rain the tank is to last; rain_year: mm of rain in a year; reuse_litres: the tank's litres of use, instead of what those ask
    for. All kept as the others. With a garden, a paving or litres, and rain_to said, a buried tank is put by the last chamber, off the house and
    filled before the water goes on; from it, taps on the outer walls and their pipes in the ground, never joined to the drinking water.

    One undo step. Run again, only what changed is made; what the architect moved, changed, locked or deleted is respected. No pipe is joined to
    the sewers, goes under the building or into a neighbour's ground. The result says what is still to be checked."""
    values = _values(p)
    if values:
        mep.set_settings(doc, values, False, t("mep.cmd.rain"))
    found = mr.plan(doc, None, _again(p), shape=p["shape"])
    out = _summary(doc, found)
    if found.nothing:
        return dict(out, created=[], removed=[], settled=False, words=t("mep.data.sl_none"))
    made = mr.apply(doc, found, t("mep.cmd.rain"))
    if made.sizes:
        out["lines"].insert(2, t("mep.rw.laid", sizes=sizes_words(made.sizes)))
    if made.buried:
        out["lines"].insert(3, t("mep.rw.out_sizes", sizes=sizes_words(made.buried)))
    if made.kept:                                           # (0.743)
        out["lines"].insert(4, t("mep.rw.keep_sizes", sizes=sizes_words(made.kept)))
    out["lines"] += _tail(doc, found, {})
    gutters = sum(1 for i in found.items if i.kind == "gutter")
    out.update(created=made.fresh, removed=made.removed, pipes=made.pipes, sizes={k: round(v, 2) for k, v in made.sizes.items()}, kept=len(found.same),
               settled=not found.idle, words=t("mep.data.sl_none") if found.idle and not found.items else t("mep.data.sl_same") if found.idle else
               t("mep.data.rw_keep", boxes=out["count"][mo.CHAMBER], m3=_m3(found.reuse.kept), taps=out["reuse"]["taps"]) if found.reuse is not None else
               t("mep.data.rw", gutters=gutters, pipes=len(found.pipes)) if found.out is None else
               t("mep.data.rw_out", gutters=gutters, pipes=len(found.pipes), boxes=out["count"][mo.CHAMBER], m=_n(_metres(found.out.out), 0)))
    return out


@command("doc.mep.rain.tank", ("Volume do reservatório de água da chuva", "The rainwater tank's volume"), "mep",
         params={"element": {"type": "string"}, "m3": {"type": "number", "minimum": cx.REUSE["reuse_litres"][0] / 1000.0, "maximum": cx.REUSE["reuse_litres"][1] / 1000.0}},
         required=["element", "m3"])
def _tank(doc, p, context):
    """(0.743) The program's tank of rainwater given another volume of use, m³: kept as the project's (reuse_litres), and the tank, what fills it and the
    pipes to its taps made again for it. One he locked, moved or changed is left as it is, and it is said. One undo step."""
    one = next((x for x in mu.pieces(doc) if x.guid == p["element"] and x.kind == mu.TANK), None)
    if one is None:
        raise CommandError("invalid_params", t("mep.rw.err.tank"))
    if one.state != "free":
        raise CommandError("precondition", t("mep.rw.err.tank_stays", name=one.name))
    if not mep.settings(doc)["rain_to"]:
        raise CommandError("precondition", t("mep.rw.note.reuse_to"))
    return _generate(doc, {**{k: v["default"] for k, v in _OPTIONS.items()}, "reuse_litres": round(1000.0 * p["m3"], 1)}, context)


# ---------------------------------------------------------------- as it is

def down_words(doc, s):
    """A downpipe of the report in one line."""
    name = getattr(doc.get(s.guid), "name", "") or ""
    return t("mep.rw.down", name=name, m2=_n(s.area, 0)) if s.flow is None or not s.d else \
        t("mep.rw.down_flow", name=name, m2=_n(s.area, 0), flow=_n(s.flow, 2), most=_n(s.carries, 2))


def fault_words(doc, code, guid, d):
    """A fault of the report in one line."""
    o = doc.get(guid)
    return t("mep.rw.fault." + code, name=o.name if o is not None else "", **_numbers(doc, d, code))


def out_words(r):
    """(0.742) What the report says of the collectors: [line]."""
    now = r.out
    if not now.rows:
        return []
    flat = [x for x in now.rows if x.laid]
    lines = [t("mep.rw.out_now", boxes=len(now.boxes), sizes=sizes_words(now.lengths))]
    if flat:
        worst = max(flat, key=lambda x: x.flow / x.carries if x.carries else 0.0)
        falls = [100.0 * x.slope for x in flat]
        lines.append(t("mep.rw.out_falls", least=_n(min(falls), 1), most=_n(max(falls), 1)))
        if worst.carries and worst.flow:
            lines.append(t("mep.rw.out_worst", flow=_n(worst.flow, 2), most=_n(worst.carries, 2)))
    if now.to and now.ends is not None:
        lines.append(t("mep.rw.out_goes", to=t("mep.rain_to." + now.to), m=_n(now.ends, 2)))
    return lines


def reuse_words(doc, r):
    """(0.743) What the report says of the rainwater that is kept: [line]."""
    now = r.reuse
    if not now.any:
        return []
    lines = [t("mep.rw.keep_now", n=len(now.tanks), m3=_m3(now.litres), taps=len(now.taps))]
    lines += [t("mep.rw.keep_sizes", sizes=sizes_words(now.lengths))] if now.lengths else []
    if now.need is not None and now.tanks:
        lines += [t("mep.rw.keep_asks", m3=_m3(now.need.litres))]
        if now.need.daily:
            what = [t("mep.rw.keep_use." + k, n=_n(v, 0)) for k, v in (("garden", now.need.garden), ("wash", now.need.wash)) if v]
            lines.append(t("mep.rw.keep_use", daily=_n(now.need.daily, 0), what=", ".join(what), days=_n(now.litres / now.need.daily, 0)))
    if now.tanks and now.area:
        lines.append(t("mep.rw.keep_gives", m2=_n(now.area, 0), m3=_n(now.need.yields / 1000.0, 0)) if now.need is not None and now.need.yields is not None else t("mep.rw.keep_no_year"))
    lines += [t("mep.rw.keep_pump", flow=_n(now.pump.flow, 2), head=_n(now.pump.head, 0))] if now.pump is not None else []
    return lines


@command("doc.mep.rain.state", ("Estado das águas pluviais", "State of the rainwater"), "mep", read_only=True)
def _state(doc, p, context):
    """The rainwater as it is now, whoever drew it: the rain it is checked for, the roof each downpipe serves and what it carries, the pipes by
    diameter, and what is not as it should be; then what the model cannot say. Changes nothing."""
    r = mr.report(doc)
    if not r.any:
        return {"gutters": [], "downpipes": [], "words": t("mep.data.rw_state_none"), "lines": []}
    lines, told = [_rain_line(r.rain, r.whose)], []
    for s in r.downs:
        told.append("  " + down_words(doc, s))
    lines += _short(told, 2 * LINES_MOST)
    if r.lengths:
        lines.append(t("mep.rw.laid", sizes=sizes_words(r.lengths)))
    lines += out_words(r) + reuse_words(doc, r)
    lines += _short([fault_words(doc, *f) for f in r.faults], 2 * LINES_MOST)
    place, buried, kept = mep.settings(doc), bool(r.out.rows), bool(r.reuse.tanks)
    lines += (_method(buried) if r.whose != "assumed" else []) + (_reuse_method(r.reuse.pump is not None) if kept else []) + _pending(place, r.flats, buried, kept)
    return {"gutters": r.gutters, "downpipes": [{"guid": s.guid, "pipe": s.pipe, "area": round(s.area, 2), "flow": None if s.flow is None else round(s.flow, 3),
                                                 "carries": round(s.carries, 3), "diameter": round(1000 * s.d)} for s in r.downs],
            "flat_roofs": [{"guid": g, "area": round(a, 1), "drains": d} for g, a, d in r.flats], "lengths": {k: round(v, 2) for k, v in r.lengths.items()},
            "faults": [dict(d, code=c, element=g) for c, g, d in r.faults], "rain": r.rain, "rain_of": r.whose, "not_checked": open_codes(place, r.flats, buried, kept), "state": r.state,
            "reuse": None if not r.reuse.any else {
                "tanks": [x.guid for x in r.reuse.tanks], "taps": [x.guid for x in r.reuse.taps], "pipes": [x.guid for x in r.reuse.rows], "litres": round(r.reuse.litres, 1),
                "asked": None if r.reuse.need is None else round(r.reuse.need.litres, 1), "roof": round(r.reuse.area, 1), "lengths": {k: round(v, 2) for k, v in r.reuse.lengths.items()},
                "pump": None if r.reuse.pump is None else {"flow": round(r.reuse.pump.flow, 3), "head": round(r.reuse.pump.head, 2)}},
            "collectors": [{"guid": x.guid, "diameter": round(1000 * x.d), "length": round(x.length, 2), "fall": round(x.slope, 4) if x.laid else None,
                            "flow": round(x.flow, 3), "carries": round(x.carries, 3)} for x in r.out.rows],
            "chambers": [c.guid for c in r.out.boxes], "leaves_at": None if r.out.ends is None else round(r.out.ends, 3),
            "missing": (["rain"] if r.whose == "assumed" else []) + r.out.missing,
            "words": t("mep.data.rw_state", gutters=len(r.gutters), pipes=len(r.downs), problems=len(r.faults)), "lines": lines}


# ---------------------------------------------------------------- one gutter

@command("doc.mep.rain.gutter", ("Secção da caleira", "The gutter's section"), "mep",
         params={"element": {"type": "string"}, "width": {"type": "number", "minimum": 5.0, "maximum": 100.0, "default": 15.0},
                 "depth": {"type": "number", "minimum": 5.0, "maximum": 100.0, "default": 10.0}}, required=["element"])
def _gutter(doc, p, context):
    """A gutter given another section: its width and its depth, cm (a half-round one's depth is half its width). Its outlets and pipes stay
    where they are, and the calculation follows. One undo step."""
    from . import bim
    if doc.ifc.by_guid(p["element"]) is None or doc.ifc.kind_of(p["element"]) != "gutter":
        raise CommandError("invalid_params", t("mep.rw.err.gutter"))
    size = (p["width"] / 100.0, p["depth"] / 100.0)
    if all(abs(a - b) < 1e-6 for a, b in zip(size, doc.ifc.gutter_size(p["element"]))):
        return {"settled": False, "words": t("mep.data.sl_same")}
    bim.set_gutter(doc, p["element"], size=size)
    row = next((g for g in mr.report(doc).gutters if g["guid"] == p["element"]), None)
    return {"settled": True, "capacity": round(row["capacity"], 2) if row else None,
            "words": t("mep.data.rw_gutter", most=_n(row["capacity"], 2)) if row else ""}
