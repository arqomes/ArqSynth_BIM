"""(0.735) AutoMEP's solar energy in the one registry (docs/ARQSYNTH_AUTOMEP.md §7-L): `doc.mep.solar.generate` (photovoltaic panels by
what the building uses in a year, collectors by its hot water, the inverter and the battery) and `doc.mep.solar.state`.
`doc.mep.made.clear` takes them away and `doc.mep.electric.lock` locks them, as the others."""

import math

from ..core.mep import panels as pn
from ..i18n import t
from . import mep
from . import mep_solar as ms
from .commands import CommandError, command
from .mep_commands import LINES_MOST, _n, _names, _short

WAYS = ("n", "ne", "e", "se", "s", "sw", "w", "nw")
NOT_CHECKED = ("strings", "protections", "grid", "structure", "fixing", "access")
WATER_OPEN = ("tank", "heat")                   # …and of the collectors
FAULTS = ("shaded", "loose", "no_inverter")
SIZE = {"width": (0.40, 2.00), "length": (0.80, 2.60)}      # m
POWER = (50.0, 1000.0)                          # W of a panel


def way_words(azimuth, one=False):
    return t("mep.sl.way.one" if one else "mep.sl.way", way=t("mep.sl.way." + WAYS[int(((azimuth + 22.5) % 360.0) // 45.0)]))


def _kwh(value):
    """Energy as it is told: it is no more exact than two or three figures."""
    step = 10.0 if value < 1000 else 50.0 if value < 10000 else 100.0
    return "{} kWh".format(_n(round(value / step) * step, 0))


def _roof(doc, guid):
    o = doc.get(guid) if guid else None
    return (o.name if o is not None else "") or t("mep.sl.roof")


def group_words(doc, kind, n, roof, tilt, azimuth, energy=None):
    """«8 painéis na Cobertura 1, virados a sul, 25°: 5 900 kWh por ano»."""
    flat = tilt < 0.5
    words = t("mep.sl.group." + kind + (".one" if n == 1 else ""), n=n, roof=_roof(doc, roof), tilt=_n(tilt, 0),
              way=t("mep.sl.level") if flat else way_words(azimuth, n == 1))
    return words + (t("mep.sl.gives", kwh=_kwh(energy)) if energy else "")


def _missing_lines(codes):
    return [t("mep.sl.miss." + code) for code in ("latitude", "odd_sun", "sun", "use", "power", "water", "roof") if code in codes]


def _weight_lines(doc, sizes):
    """What the structure is to be told of each roof: sizes [(roof, its panels' m²)]."""
    out, by_roof = [], {}
    for roof, area in sizes:
        by_roof[roof] = by_roof.get(roof, 0.0) + area
    for roof, area in sorted(by_roof.items(), key=lambda x: -x[1]):
        least, most = (int(math.ceil(area * w / 10.0) * 10) for w in pn.WEIGHT)
        out.append(t("mep.sl.weight.one", roof=_roof(doc, roof), least=least, most=most, area=_n(area, 0)))
    return [t("mep.sl.weight", roofs="; ".join(out[:8]))] if out else []


def _grid_line(doc):
    return t("mep.sl.grid." + (mep.settings(doc)["grid"] or "unknown"))


def _pending(kinds):
    codes = (NOT_CHECKED if pn.PANEL in kinds else ("structure", "fixing", "access")) + (WATER_OPEN if pn.COLLECTOR in kinds else ())
    return [t("mep.el.pending")] + ["  " + t("mep.sl.pending." + c) for c in codes]


def _balance_lines(doc, kinds, energy, use, water, sun):
    """What it all gives against what is used, and how it was worked out. energy: {kind: kWh a year or None}."""
    out = []
    if energy.get(pn.PANEL) and use:
        out.append(t("mep.sl.share", kwh=_kwh(energy[pn.PANEL]), use=_kwh(use), share=_n(100.0 * energy[pn.PANEL] / use, 0)))
    if energy.get(pn.COLLECTOR) and water:
        out.append(t("mep.sl.water", kwh=_kwh(energy[pn.COLLECTOR]), use=_kwh(water), share=_n(min(100.0 * energy[pn.COLLECTOR] / water, 100.0), 0)))
    if any(energy.get(k) for k in kinds) and sun:
        out.append(t("mep.sl.method", sun=_n(sun, 0), ratio=_n(100 * pn.RATIO, 0)) if pn.PANEL in kinds else t("mep.sl.method.water", sun=_n(sun, 0)))
        if pn.COLLECTOR in kinds:
            out.append(t("mep.sl.yield", share=_n(100 * pn.YIELD, 0), part=_n(100 * pn.FRACTION, 0)))
        out.append(t("mep.sl.limits"))
    if pn.PANEL in kinds:
        out.append(_grid_line(doc))
    return out


# ---------------------------------------------------------------- making

def _spots_by(plan, kind):
    """[([core spots], face)] of what the plan makes of a kind."""
    out = {}
    for s in plan.spots:
        if s is not None and s.kind == kind:
            out.setdefault(s.face, []).append(s)
    return [(those, plan.faces[k]) for k, those in sorted(out.items(), key=lambda x: (-len(x[1]), x[0]))]


def _made_energy(plan, kind):
    """kWh a year of the plan's, with those that stay; None: not known."""
    power = plan.options["power"]
    if not plan.sun or kind == pn.PANEL and not power:
        return None
    each = (lambda s: pn.panel_energy(power, s.sun)) if kind == pn.PANEL else (lambda s: pn.collector_energy(s.size, s.sun))
    return sum(each(s) for s in plan.spots if s is not None and s.kind == kind) + plan.kept_energy.get(kind, 0.0)


def _summary(doc, plan):
    lines, kinds, power = _missing_lines(plan.missing), [], plan.options["power"]
    for kind in (pn.COLLECTOR, pn.PANEL):
        for those, face in _spots_by(plan, kind):
            kinds += [kind] if kind not in kinds else []
            known = plan.sun and (kind == pn.COLLECTOR or power)
            energy = sum(pn.panel_energy(power, s.sun) if kind == pn.PANEL else pn.collector_energy(s.size, s.sun) for s in those) if known else None
            lines.append("  " + group_words(doc, kind, len(those), face.id, those[0].tilt, those[0].azimuth, energy))
    n = sum(1 for s in plan.spots if s is not None and s.kind == pn.PANEL)
    if n and power:
        lines.append(t("mep.sl.power", kw=_n(n * power / 1000.0, 2), n=n, each=_n(power, 0)))
    told = set()
    for code, d in plan.layout.notes:
        if code == "shaded" and d["roof"] in told:              # (the same places, for the other kind)
            continue
        told |= {d["roof"]} if code == "shaded" else set()
        words = {"kind": t("mep.sl.many." + d["kind"])} if "kind" in d else {}
        lines.append(t("mep.sl.note." + code, **{**d, **words, "roof": _roof(doc, d.get("roof"))}))
    lines += [t("mep.sl.note." + code) for code, _d in plan.notes] + ([t("mep.sl.note.terrace")] if plan.terrace else [])
    energy = {k: _made_energy(plan, k) for k in kinds}
    lines += _balance_lines(doc, kinds, energy, plan.use, plan.water, plan.sun)
    if any(i.kind == pn.BATTERY for i in plan.items):
        lines.append(t("mep.sl.battery", kwh=_n(plan.options["battery"])))
    if any(i.kind == pn.INVERTER for i in plan.items):
        lines.append(t("mep.sl.inverter"))
    lines += _weight_lines(doc, [(plan.faces[s.face].id, s.size[0] * s.size[1]) for s in plan.spots if s is not None])
    found = plan.there
    lines += [t("mep.md.kept_locked", n=len(found.locked))] if found.locked else []
    by_hand = len(found.by_hand) - len(plan.held)
    lines += [t("mep.sl.held", n=len(plan.held))] if plan.held else []
    lines += [t("mep.md.kept_by_hand", n=by_hand)] if by_hand else []
    lines += [t("mep.md.kept_dropped", n=plan.layout.left_out)] if plan.layout.left_out else []
    return {"count": {k: sum(1 for i in plan.items if i.kind == k) for k in ms.pn.SIZES | ms.pn.WALL},
            "wanted": dict(plan.layout.wanted), "room": dict(plan.layout.room), "energy": {k: round(v) for k, v in energy.items() if v},
            "missing": plan.missing, "notes": [dict(d, code=c) for c, d in plan.layout.notes + plan.notes], "state": "conceptual",
            "deleted_before": plan.layout.left_out, "kept_locked": len(found.locked), "kept_by_hand": by_hand, "held": len(plan.held), "lines": lines}, kinds


_OPTIONS = {"what": {"type": "string", "enum": list(ms.WHAT), "default": "panels"},
            "panels": {"type": "integer", "minimum": 0, "maximum": 2000, "default": 0},
            "cover": {"type": "number", "minimum": 1.0, "maximum": 300.0, "default": 100.0},
            "power": {"type": "number", "minimum": 0.0, "maximum": POWER[1], "default": 0.0},
            "width": {"type": "number", "minimum": 0.0, "maximum": SIZE["width"][1], "default": 0.0},
            "length": {"type": "number", "minimum": 0.0, "maximum": SIZE["length"][1], "default": 0.0},
            "collectors": {"type": "integer", "minimum": 0, "maximum": 500, "default": 0},
            "battery": {"type": "number", "minimum": -1.0, "maximum": 5000.0, "default": 0.0},
            "inverter": {"type": "boolean", "default": True}}


def _plan(doc, p):
    for key, (least, most), unit, digits in (("power", POWER, " W", 0), ("width", SIZE["width"], " m", 2), ("length", SIZE["length"], " m", 2)):
        if 0 < p[key] < least:
            raise CommandError("invalid_params", t("mep.supply.err.between", what=t("mep.sl.field." + key), least=_n(least, digits) + unit, most=_n(most, digits) + unit))
    return ms.plan(doc, **{k: p[k] for k in ms.DEFAULTS})


def _preview(doc, p):
    found = _plan(doc, p)
    out, kinds = _summary(doc, found)
    fresh = len(found.items) - len(found.same)
    out["lines"] += _pending(kinds) + [t("mep.sl.concept")] if found.items else []
    words = t("mep.data.sl_same") if found.idle and found.items else t("mep.data.sl_none") if found.nothing or found.idle else \
        t("mep.data.sl_would", n=fresh) if fresh else t("mep.data.sl_right")
    return dict(out, would_change=not found.idle and not found.nothing, words=words)


@command("doc.mep.solar.generate", ("Gerar energia solar", "Generate solar energy"), "mep", preview=_preview, params=_OPTIONS)
def _generate(doc, p, context):
    """Solar panels on the roofs: as many as give `cover` % of the electricity the building uses in a year — by the sun of the place, the way
    each roof plane faces and slopes, and what shades it — on the planes that give the most, in rows, off the edges and off what stands
    there; hot water collectors by what the water heaters of the project use; the inverter, and a battery, on a wall near the board.

    what: "panels" | "collectors" | "both". panels, collectors: how many, 0 being by what is used. power: W of a panel (the maker's), width
    and length: its size (m). battery: kWh. Of these 0 is what was said the last time (a battery: -1 takes it away). The electricity used a year (power_year), the sun a year on the flat (sun_year) and
    whether the network takes what is left over (grid) are doc.mep.configure's; the latitude is the site's. Without them, and with no number
    given, nothing is made and the result says what is missing: the number is never taken from the room there is on the roof.

    One undo step. Run again, only what changed is made; what the architect moved, changed or locked stays and counts, and what he deleted
    does not come back. No product is chosen, no string, cable or protection is sized: the result says what is still to be checked."""
    found = _plan(doc, p)
    out, kinds = _summary(doc, found)
    if found.nothing:
        return dict(out, created=[], removed=[], settled=False, words=t("mep.data.sl_none"))
    made = ms.apply(doc, found, t("mep.cmd.solar"))
    if found.same and not found.idle:
        out["lines"].append(t("mep.hv.unchanged", n=len(found.same)))
    out["lines"] += _pending(kinds) + [t("mep.sl.concept")] if found.items else []
    out.update(created=made.fresh, removed=made.removed, kept=len(found.same), settled=not found.idle,
               words=t("mep.data.sl_none") if found.idle and not found.items else t("mep.data.sl_same") if found.idle else
               t("mep.data.sl", n=len(made.fresh)) if made.fresh else t("mep.data.sl_right"))
    return out


# ---------------------------------------------------------------- as it is

@command("doc.mep.solar.state", ("Estado da energia solar", "State of the solar energy"), "mep", read_only=True)
def _state(doc, p, context):
    """The solar energy as it is now, whoever put it: the panels and collectors of each roof plane with what they are expected to give in a
    year against what the building uses; panels in the shade or on no roof; no inverter; the weight on each roof; and what the model cannot
    say. Changes nothing."""
    r = ms.report(doc)
    if not r.panels and not r.others:
        return {"panels": [], "words": t("mep.data.sl_state_none"), "lines": []}
    lines, kinds = [t("mep.sl.miss.water.state") if c == "water" else _missing_lines([c])[0] for c in r.missing], [k for k in (pn.COLLECTOR, pn.PANEL) if r.of(k)]
    told = []
    for kind in kinds:
        for those, tilt, azimuth, roof in ms.groups(r, kind):
            energy = sum(x.energy for x in those) if all(x.energy is not None for x in those) else None
            told.append("  " + group_words(doc, kind, len(those), roof, tilt, azimuth, energy))
    lines += _short(told, 2 * LINES_MOST)
    if r.power:
        lines.append(t("mep.sl.power.all", kw=_n(r.power, 2), n=len(r.of(pn.PANEL))))
    lines += ["  " + (x.name + (": {} kWh".format(_n(x.p["capacity"])) if x.p["capacity"] else "")) for x in r.others]
    for code in FAULTS:
        these = [g for c, g in r.faults if c == code]
        if these:
            lines.append(t("mep.sl.fault." + code, n=len(these), names=_names(doc, [g for g in these if g]), most=_n(100 - 100 * pn.LIT, 0)))
    lines += _balance_lines(doc, kinds, {k: r.energy(k) for k in kinds}, r.use, r.water, r.sun)
    lines += _weight_lines(doc, [(x.roof, x.p["size"][0] * x.p["size"][1]) for x in r.panels if x.roof]) + _pending(kinds)
    return {"panels": [{"guid": x.guid, "name": x.name, "kind": x.kind, "roof": x.roof or None, "tilt": round(x.p["tilt"], 1), "azimuth": round(x.p["azimuth"]),
                        "power": x.p["power"], "light": round(x.lit, 3), "energy": round(x.energy) if x.energy is not None else None} for x in r.panels],
            "others": [{"guid": x.guid, "name": x.name, "kind": x.kind, "capacity": x.p["capacity"]} for x in r.others],
            "power": r.power, "energy": {k: round(r.energy(k)) for k in kinds if r.energy(k) is not None}, "missing": r.missing,
            "faults": [{"code": c, "panel": g or None} for c, g in r.faults], "not_checked": list(NOT_CHECKED), "state": "pending",
            "words": t("mep.data.sl_state", n=len(r.panels), problems=len(r.faults)), "lines": lines}
