"""(0.741) AutoMEP's rainwater in the one registry (docs/ARQSYNTH_AUTOMEP.md §7-P): `doc.mep.rain.generate` (the gutters, their outlets, the
downpipes to the ground, the flat roofs' drains) and `doc.mep.rain.state`. `doc.mep.made.clear` takes them away and
`doc.mep.electric.lock` locks them, as the others."""

from ..core import rainwater
from ..core.mep import context as cx
from ..core.mep import rain as rn
from ..i18n import t
from ..ifc.architecture import GUTTER_SHAPES
from . import mep
from . import mep_rain as mr
from .commands import CommandError, command
from .mep_commands import LINES_MOST, _n, _names, _short
from .mep_gas_commands import sizes_words

NOT_CHECKED = ("where", "falls", "openings", "leaves", "noise", "rule")
DIGITS = {"m2": 0, "m": 1, "flow": 2, "most": 2}


def _numbers(doc, d):
    """What a note or a fault says, in words."""
    out = {}
    for k, v in d.items():
        if k in DIGITS:
            out[k] = _n(v, DIGITS[k])
        elif k == "names":
            out[k] = _names(doc, v)
        elif k != "at":
            out[k] = v
    return out


def _rain_line(rain, whose):
    return t("mep.rw.no_rain") if whose == "assumed" else t("mep.rw.rain." + whose, mm=_n(rain, 0))


def _method():
    return [t("mep.rw.method"), t("mep.rw.formula.gutter"), t("mep.rw.formula.pipe"), t("mep.rw.formula.mouth")]


def _pending(flats):
    return [t("mep.el.pending")] + ["  " + t("mep.rw.pending." + c) for c in NOT_CHECKED if c != "falls" or flats]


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
    lines += [t("mep.rw.note." + code, **_numbers(doc, d)) for code, d in plan.notes]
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
    stays = sum(len(members) for members, state, _g in plan.stay if state != "theirs")
    lines += [t("mep.rw.stays", n=stays)] if stays else []
    return {"count": dict(kinds, pipes=len(plan.pipes)), "rain": plan.rain, "rain_of": plan.whose, "sized": plan.rain is not None,
            "notes": [dict({k: v for k, v in d.items()}, code=c) for c, d in plan.notes],
            "downpipes": [{"size": p.size, "area": round(p.area, 1), "at": [round(v, 3) for v in p.points[-1]], "by_corner": p.down.corner,
                           "shift": round(p.down.shift, 2), "crosses": p.down.crosses} for p in plan.pipes],
            "kept_locked": len(kept.locked), "kept_by_hand": by_hand, "state": "conceptual", "lines": lines}


_OPTIONS = {"rain": {"type": "number", "minimum": -1.0, "maximum": cx.RAIN[1], "default": 0.0},
            "shape": {"type": "string", "enum": ["", *GUTTER_SHAPES], "default": ""}}


def _values(p):
    """What is said of the place, checked: {field: value} to be kept."""
    if not p["rain"]:
        return {}
    if 0 <= p["rain"] < cx.RAIN[0]:
        raise CommandError("invalid_params", t("mep.err.rain", least=_n(cx.RAIN[0], 0), most=_n(cx.RAIN[1], 0)))
    return {"rain": max(0.0, float(p["rain"]))}


def _tail(plan):
    if not plan.pipes and not plan.items:
        return []
    return (_method() if plan.rain else []) + [t("mep.rw.concept")] + _pending(any(i.kind == "drain" for i in plan.items))


def _preview(doc, p):
    values = _values(p)
    found = mr.plan(doc, values, shape=p["shape"])
    out = _summary(doc, found)
    now = mep.settings(doc)
    out["lines"] += _tail(found)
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

    One undo step. Run again, only what changed is made; what the architect moved, changed, locked or deleted is respected. The pipes stop at the
    ground: where the water goes from there is not decided, and none is joined to the sewers. The result says what is still to be checked."""
    values = _values(p)
    if values:
        mep.set_settings(doc, values, False, t("mep.cmd.rain"))
    found = mr.plan(doc, None, shape=p["shape"])
    out = _summary(doc, found)
    if found.nothing:
        return dict(out, created=[], removed=[], settled=False, words=t("mep.data.sl_none"))
    made = mr.apply(doc, found, t("mep.cmd.rain"))
    if made.sizes:
        out["lines"].insert(2, t("mep.rw.laid", sizes=sizes_words(made.sizes)))
    out["lines"] += _tail(found)
    gutters = sum(1 for i in found.items if i.kind == "gutter")
    out.update(created=made.fresh, removed=made.removed, pipes=made.pipes, sizes={k: round(v, 2) for k, v in made.sizes.items()}, kept=len(found.same),
               settled=not found.idle, words=t("mep.data.sl_none") if found.idle and not found.items else t("mep.data.sl_same") if found.idle else
               t("mep.data.rw", gutters=gutters, pipes=len(found.pipes)))
    return out


# ---------------------------------------------------------------- as it is

def down_words(doc, s):
    """A downpipe of the report in one line."""
    name = getattr(doc.get(s.guid), "name", "") or ""
    return t("mep.rw.down", name=name, m2=_n(s.area, 0)) if s.flow is None or not s.d else \
        t("mep.rw.down_flow", name=name, m2=_n(s.area, 0), flow=_n(s.flow, 2), most=_n(s.carries, 2))


def fault_words(doc, code, guid, d):
    """A fault of the report in one line."""
    o = doc.get(guid)
    return t("mep.rw.fault." + code, name=o.name if o is not None else "", **_numbers(doc, d))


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
    lines += _short([fault_words(doc, *f) for f in r.faults], 2 * LINES_MOST)
    lines += (_method() if r.whose != "assumed" else []) + _pending(r.flats)
    return {"gutters": r.gutters, "downpipes": [{"guid": s.guid, "pipe": s.pipe, "area": round(s.area, 2), "flow": None if s.flow is None else round(s.flow, 3),
                                                 "carries": round(s.carries, 3), "diameter": round(1000 * s.d)} for s in r.downs],
            "flat_roofs": [{"guid": g, "area": round(a, 1), "drains": d} for g, a, d in r.flats], "lengths": {k: round(v, 2) for k, v in r.lengths.items()},
            "faults": [dict(d, code=c, element=g) for c, g, d in r.faults], "rain": r.rain, "rain_of": r.whose, "not_checked": list(NOT_CHECKED), "state": r.state,
            "missing": ["rain"] if r.whose == "assumed" else [],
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
