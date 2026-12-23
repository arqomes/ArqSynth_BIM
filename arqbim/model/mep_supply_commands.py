"""(0.730) AutoMEP's tanks and pumps in the one registry (docs/ARQSYNTH_AUTOMEP.md §7-G): `doc.mep.supply.options` (the ways
there are of keeping and raising this building's water; changes nothing), `doc.mep.supply.place` (one of them put in the
model), `doc.mep.supply.data` (what one tank or pump holds: litres, the maker's curve) and `doc.mep.supply.state` (what the
ones there are do and what is missing; changes nothing).

How many people and how many days are asked, not made up. A pump is told by the flow and the head asked of it: without the
maker's curve there is no choosing it, and that is said. What stands on the structure is always told to need checking."""

import math

from ..core import water_supply as ws
from ..core.appliances import PUMP, TANK, UNITS
from ..core.mep import context as cx
from ..core.mep import pumping as pu
from ..core.mep import storage as so
from ..core.mep import supply as sy
from ..i18n import decimal_sep, t
from . import mep
from . import mep_supply as mu
from .commands import CommandError, command
from .mep_commands import CLEAR, KEEP, _n

NONE = "none"
_NUMBER = {"type": "number", "minimum": -1.0, "default": 0.0}           # (0: the project's stays; -1: clears it)
_SAID = {"occupants": {"type": "integer", "minimum": -1, "maximum": cx.OCCUPANTS_MOST, "default": 0},
         "days": dict(_NUMBER, maximum=cx.STORAGE["days"][1]), "litres": dict(_NUMBER, maximum=cx.STORAGE["litres"][1]),
         "reserve": dict(_NUMBER, maximum=cx.STORAGE["reserve"][1]), "growth": dict(_NUMBER, maximum=cx.STORAGE["growth"][1]),
         "fill_hours": dict(_NUMBER, maximum=cx.STORAGE["fill_hours"][1]),
         "water_side": {"type": "string", "enum": [KEEP, CLEAR] + list(cx.CHOICES["water_side"]), "default": KEEP}}
WHERE = {"type": "string", "enum": list(mu.LOWER), "default": mu.LOWER[0]}
LIMITS = {"reserve": "l", "growth": "%", "fill_hours": "h", "days": "", "litres": "l"}


# ---------------------------------------------------------------- words (the Centro MEP's too: model/mep_center.py)

def litres(value):
    """«1 880 l»."""
    return "{:,.0f}\u00a0l".format(float(value)).replace(",", "\u00a0")


def _kpa(value):
    """kPa with no «-0»."""
    return _n(value if abs(value) >= 0.5 else 0.0, 0)


def days_words(value):
    return ("{:.2f}".format(value).rstrip("0").rstrip(".") if value < 10 else "{:.0f}".format(value)).replace(".", decimal_sep())


def said(key, value):
    """A number of cx.STORAGE as it is told."""
    return litres(value) if key in ("litres", "reserve") else " ".join(x for x in (days_words(value), LIMITS[key]) if x)


def _shape_words(s):
    return {"litres": litres(s.litres), "w": _n(s.w, 2), "d": _n(s.d, 2), "h": _n(s.h, 2), "kn": _n(s.weight, 0 if s.weight >= 10 else 1),
            "t": _n(s.weight / pu.G, 1), "load": _n(s.load), "cells": s.cells}


def _values(p):
    """The place's data said with a command, as model/mep.settings keeps it."""
    out = {}
    if p.get("water_side"):
        out["water_side"] = "" if p["water_side"] == CLEAR else p["water_side"]
    if p.get("occupants"):
        out["occupants"] = max(0, int(p["occupants"]))
    for key, (least, most) in cx.STORAGE.items():
        value = float(p.get(key) or 0.0)
        if value:
            if 0 < value < least or value > most:
                unit = " " + LIMITS[key] if LIMITS[key] else ""
                raise CommandError("invalid_params", t("mep.supply.err.between", what=t("mep.field." + key),
                                                       least=days_words(least) + unit, most=days_words(most) + unit))
            out[key] = max(0.0, value)
    return out


def water_lines(place):
    """How much water: the people's, the days', what else — or what was not said."""
    if not place["occupants"]:
        return [t("mep.supply.need_people")]
    a_person = place["litres"] or so.LITRES
    out = [t("mep.supply.water", people=place["occupants"], litres=_n(a_person, 0),
             total=litres(so.daily(place["occupants"], a_person)),
             assumed="" if place["litres"] else t("mep.supply.assumed", litres=_n(a_person, 0)))]
    if not place["days"]:
        return out + [t("mep.supply.need_days")]
    more = [t("mep.supply.more.growth", p=_n(place["growth"], 0))] if place["growth"] else []
    more += [t("mep.supply.more.reserve", litres=litres(place["reserve"]))] if place["reserve"] else []
    total = so.volume(place["occupants"], place["days"], place["litres"], place["reserve"], place["growth"])
    return out + [t("mep.supply.volume", days=days_words(place["days"]), total=litres(total),
                    more=t("mep.supply.more", what=", ".join(more)) if more else "")]


def _refused(e):
    code, data = e.args
    words = dict(data)
    if code == "volume":
        words["what"] = ", ".join(t("mep.field." + key).lower() for key in data["what"])
    elif code == "too_much":
        words = {"litres": litres(data["litres"]), "most": litres(so.MOST)}
    elif code == "no_wall":
        words = {"side": t("mep.side." + data["side"]), "w": _n(data["w"]), "lot": t("mep.supply.err.in_lot") if data["lot"] else ""}
    elif "w" in data:
        words = {"w": _n(data["w"]), "d": _n(data["d"])}
    return CommandError("precondition", t("mep.supply.err." + code, **words))


# ---------------------------------------------------------------- the ways there are

def option_lines(doc, one, place):
    """What is certain of a scheme before it is made, then what is against it."""
    pressure = mep.pressure_of(doc)
    out = [t("mep.supply.way." + one.scheme)]
    out += [t("mep.supply.option.tank", where=t("mep.supply.at." + s.place), **{k: v for k, v in _shape_words(s).items()
                                                                                   if k not in ("load", "cells")})
            for _role, s in one.tanks]
    if one.outlet is not None:
        out.append(t("mep.supply.option.pump", q=_n(one.flow, 2), kpa=_n(one.outlet, 0)))
    if one.adds is not None:
        out.append(t("mep.supply.option.adds", q=_n(one.flow, 2), kpa=_n(one.adds, 0)))
    if one.gives is not None and one.adds is None:
        out.append(t("mep.supply.option.gives", kpa=_n(max(one.gives, 0.0), 0), least=_n(ws.P_MIN, 0)))
    if one.fill is not None and "own_fill" not in one.codes:
        out.append(t("mep.supply.option.fill", kpa=_n(one.fill, 0)))
    words = {"m": _n((ws.P_MIN - (one.gives or 0.0)) / pu.G), "kpa": _n(pressure or 0.0, 0), "litres": litres(so.MOST)}
    return out + [t("mep.supply.no." + code, **words) for code in one.codes]


def _suggestion(doc, place):
    code, data = mu.suggest(doc, place)
    words = {"kpa": _n(data.get("kpa", 0.0), 0), "need": _n(data.get("need", 0.0), 0),
             "name": t("mep.supply.scheme." + code) if code in sy.SCHEMES else ""}
    return code, t("mep.supply.suggest." + code, **words)


@command("doc.mep.supply.options", ("Estudar reservatório e bomba", "Study the tank and the pump"), "mep", read_only=True,
         params=dict(_SAID, where=dict(WHERE)))
def _options(doc, p, context):
    """The ways of keeping and raising this building's water, side by side: "ground" (mains → tank below → pump → house),
    "roof" (mains → tank on the roof → house), "roof_pump", "both" and "pump". Of each, what is certain before it is made:
    the litres and measures of its tanks and what they weigh full, the least its pump has to give or the most its height
    gives, the pressure the mains need to fill it — the losses in the pipes are not in it — and why it would not do here.

    occupants, days: how many people, how many days of water kept (without them, no volume); litres: a person a day (0:
    the project's, else 125, the program's starting value, told as such); reserve (l), growth (%), fill_hours. where: where
    the lower tank stands. Said here they are not kept: `doc.mep.supply.place` keeps them. Changes nothing."""
    place = cx.clean(dict(mep.settings(doc), **_values(p)))
    found = mu.options(doc, place, p["where"])
    lines = water_lines(place)
    if mu.highest(doc)[0] is None:
        lines.append(t("mep.supply.no_fixtures"))
    code, words = _suggestion(doc, place)
    lines.append(words)
    for one in found:
        lines.append(t("mep.supply.scheme." + one.scheme) + ":")
        lines += ["  " + line for line in [*option_lines(doc, one, place), t("mep.supply.use." + one.scheme)]]
    return {"options": [{"scheme": one.scheme, "tanks": [dict(_tank_data(s), role=role) for role, s in one.tanks],
                         "pump_flow_ls": round(one.flow, 3) if one.outlet is not None or one.adds is not None else None,
                         "pump_outlet_kpa_least": _r(one.outlet), "pump_adds_kpa_least": _r(one.adds),
                         "height_gives_kpa_most": _r(one.gives), "mains_kpa_least": _r(one.fill), "against": list(one.codes)}
                        for one in found], "suggestion": code, "place": place,
            "words": t("mep.data.supply_options", n=len(found)), "lines": lines + [t("mep.supply.how"), t("mep.supply.preliminary")]}


def _r(value, digits=2):
    return None if value is None else round(float(value), digits)


def _tank_data(s):
    return {"litres": round(s.litres), "place": s.place, "cells": s.cells, "size_m": [s.w, s.d, s.h],
            "weight_kn": round(s.weight, 2), "load_kn_m2": round(s.load, 2)}


# ---------------------------------------------------------------- one of them put in the model

def _plan(doc, p):
    try:
        return mu.plan(doc, p["scheme"], _values(p), p["where"], int(p["units"] or 0))
    except mu.Refused as e:
        raise _refused(e) from None


def _name(doc, one):
    o = doc.get(one.guid) if one.guid else None
    return getattr(o, "name", "") or mu.names(mu.ROLES[one.role])


def _what(one, room):
    if mu.ROLES[one.role] == PUMP:
        return t("mep.supply.at.roof" if one.role == "high_pump" else "mep.supply.at.inside" if room else "mep.supply.at.outside")
    s = mu.tank_shape(one.data)
    return "{}, {} × {} × {} m, {}".format(litres(s.litres), _n(s.w, 2), _n(s.d, 2), _n(s.h, 2), t("mep.supply.at." + s.place))


def _placed_lines(doc, found):
    lines = water_lines(found.place) if any(mu.ROLES[one.role] == TANK for one in found.ones) else []
    for one in found.ones:
        name = _name(doc, one)
        room = found.room if one.role in ("low", "pump") else ""
        lines.append(t("mep.supply.stays." + one.stays, name=name) if one.stays else
                     t("mep.supply.put", name=name, what=_what(one, room)) + (t("mep.supply.in_room", room=room) if room else ""))
    if any(mu.on_structure(one) or one.role in ("low", "pump") and found.room for one in found.ones):
        lines.append(t("mep.supply.structure") + ".")
    if found.scheme in sy.SCHEMES:
        lines.append(t("mep.supply.use." + found.scheme))
    return lines


def _place_preview(doc, p):
    found = _plan(doc, p)
    names = ", ".join(_name(doc, one) for one in found.ones if not one.stays)
    words = t("mep.data.supply_same") if found.idle else t("mep.data.supply_would", names=names) if names else \
        t("mep.data.supply_would_go", n=len(found.remove))
    return {"would_change": not found.idle, "words": words, "lines": _placed_lines(doc, found)}


@command("doc.mep.supply.place", ("Pôr reservatório e bomba", "Put the tank and the pump"), "mep", preview=_place_preview,
         params=dict({"scheme": {"type": "string", "enum": [*sy.SCHEMES, NONE]}, "where": dict(WHERE),
                      "units": {"type": "string", "enum": [KEEP, *map(str, UNITS)], "default": KEEP}}, **_SAID), required=("scheme",))
def _place(doc, p, context):
    """The tanks and the pump of a scheme (`doc.mep.supply.options`) put in the model, the size the people and the days ask
    for: below, beside the wall the water comes in by — outside on the ground, buried, or in a technical room, garage,
    storage room or laundry —; over the building, on its flat slab, near a wall or a beam and over a room with water. The
    pipes are not made here: `doc.mep.water.generate` takes the water through them.

    scheme "none" takes away those the program put. What the architect put, moved or locked stays, and serves. The people, the
    days and the rest are kept with the project (0: as they were; -1: cleared). units: pumps in one ("2": a spare). Run again
    with other data they change, where they were, and keep their names. One undo step; with nothing to change, none.
    Refused, saying why, when a tank has no people or days to be worked out from, or there is no place for it: never put on a
    sloping roof, in a bedroom or before a door. On the structure, it is told to need an engineer's check."""
    found = _plan(doc, p)
    done, gone = mu.apply(doc, found, t("mep.cmd.supply"))
    lines = _placed_lines(doc, found)
    names = ", ".join(_name(doc, one) for one in found.ones)
    words = t("mep.data.supply_same") if found.idle else t("mep.data.supply", names=names) if found.ones else \
        t("mep.data.supply_gone", n=len(gone))
    return {"created": done, "removed": gone, "settled": not found.idle, "elements": [one.guid for one in found.ones],
            "place": found.place, "words": words, "lines": lines}


@command("doc.mep.supply.data", ("Dados do reservatório ou da bomba", "The tank's or the pump's data"), "mep",
         params={"element": {"type": "string"}, "litres": {"type": "number", "minimum": so.LEAST, "maximum": so.MOST},
                 "cells": {"type": "integer", "minimum": 1, "maximum": 4}, "units": {"type": "integer", "enum": list(UNITS)},
                 "maker": {"type": "string", "maxLength": 80}, "model": {"type": "string", "maxLength": 80},
                 "curve": {"type": "string", "maxLength": 1000}, "power": {"type": "number", "minimum": 0.0, "maximum": 100000.0}},
         required=("element",))
def _set(doc, p, context):
    """What one tank or pump holds. A tank: litres, cells (compartments). A pump: units, its maker and model, its power (W, of
    one, for the electrical circuit) and its curve from the maker's sheet — «m³/h:m» points apart by «;», each with the efficiency
    (%) and the NPSH (m) after them when the sheet gives them: "0:45; 1:43; 2:38:41:1.5"; "" takes it away. One undo step;
    nothing new: none."""
    guid = p["element"]
    if doc.get(guid) is None or not mu.is_supply(doc, guid):
        raise CommandError("precondition", t("mep.supply.err.which"))
    values = {k: p[k] for k in ("litres", "cells", "units", "maker", "model", "curve", "power") if p.get(k) is not None}
    if "curve" in values:
        try:
            values["curve"] = pu.written(pu.parse(values["curve"]))
        except pu.BadCurve as e:
            raise CommandError("invalid_params", t("mep.supply.err." + e.args[0])) from None
    changed = mu.set_data(doc, guid, values, t("mep.cmd.supply_data"))
    lines = [line for one, lines in element_lines(doc, mu.report(doc)) if one.guid == guid for line in lines]
    if changed and any(f.code == "apart" and guid in f.elements for f in mep.graph(doc).findings):
        lines.insert(0, t("mep.supply.pipes_apart"))
    return {"settled": changed, "data": doc.ifc.supply_data(guid),
            "words": t("mep.data.supply_set" if changed else "mep.data.supply_same"), "lines": lines}


# ---------------------------------------------------------------- how they are

def tank_lines(doc, one):
    s = one.shape
    where = t("mep.supply.at." + ("roof" if one.raised else "inside" if one.room else s.place if s.place == "buried" else "outside"))
    words = _shape_words(s)
    out = [t("mep.supply.tank", name=one.name, where=where, **{k: words[k] for k in ("litres", "cells", "w", "d", "h")})]
    if one.fill:
        out.append(t("mep.supply.fill", q=_n(one.fill, 2)))
    if one.level is not None:
        out.append(t("mep.supply.level", kpa=_kpa(one.level)) if one.level > -0.5 else t("mep.supply.level_under", m=_n(-one.level / pu.G)))
    out.append(t("mep.supply.weight", kn=words["kn"], t=words["t"], load=words["load"]))
    out += [t("mep.supply.structure" if code == "structure" else "mep.supply.code." + code) for code in one.codes]
    asked = so.asks("roof" if one.raised else "inside" if one.room else s.place, s.cells, s.litres, mep.settings(doc)["marine"] == "yes")
    return out + [t("mep.supply.asks", what="; ".join(t("mep.supply.ask." + code) for code in asked if code != "structure"))]


def duty_faults(one):
    d = one.duty
    if d is None:
        return []
    words = {"h": _n(d.head or 0.0), "have": _n(one.asked.npsh), "need": _n(d.needs or 0.0), "spare": _n(pu.NPSH_SPARE),
             "kpa": _n(one.asked.inlet + pu.G * (d.shut or 0.0), 0), "most": _n(ws.P_MAX, 0)}
    return [t("mep.supply.bad." + code, **words) for code in d.codes]


def pump_lines(doc, one, a_day=0.0):
    q = one.start.flow if one.start is not None else 0.0
    if one.asked is None:
        out = [t("mep.supply.pump_open", name=one.name)]
    else:
        out = [t("mep.supply.pump", name=one.name, q=_n(q, 2), m3=_n(3.6 * q), h=_n(one.asked.head), kpa=_n(pu.G * one.asked.head, 0)),
               t("mep.supply.inlet" if one.asked.inlet > -1.0 else "mep.supply.inlet_under", kpa=_kpa(one.asked.inlet),
                 m=_n(-one.asked.inlet / pu.G), w=_n(one.asked.power, 0)),
               t("mep.supply.npsh", m=_n(one.asked.npsh))]
    d = one.duty
    if d is not None:
        model = " ".join(x for x in (one.data["maker"], one.data["model"]) if x) or t("mep.supply.this_pump")
        if d.flow is not None:
            out.append(t("mep.supply.duty", model=model, q=_n(d.flow, 2), m3=_n(3.6 * d.flow), h=_n(d.at)) + (
                t("mep.supply.duty_power", p=_n(100.0 * d.efficiency, 0), w=_n(d.shaft, 0)) if d.efficiency else ""))
            if d.efficiency and a_day:
                out.append(t("mep.supply.energy", kwh=_n(pu.energy(a_day, d.at, d.efficiency), 2), litres=litres(a_day)))
        out += ([t("mep.supply.fits")] if d.fits else []) + duty_faults(one)
    codes = [code for code in one.codes if one.duty is None or code not in one.duty.codes]
    out += [t("mep.supply.spec" if code == "no_curve" else "mep.supply.code." + code) for code in codes]
    if one.data["units"] > 1:
        out.append(t("mep.supply.two"))
    return out + [t("mep.supply.also_asks")]


def wrong(one):
    """Whether something is against a tank or a pump, or missing for it to be worked out."""
    return bool(set(one.codes) - {"one", "structure"})


def brief_lines(doc, found):
    """Each of them in a line, with what is wrong or missing."""
    out = []
    for one in found.tanks:
        out.append(tank_lines(doc, one)[0])
        out += ["  " + t("mep.supply.structure" if code == "structure" else "mep.supply.code." + code) for code in one.codes]
    for one in found.pumps:
        lines = pump_lines(doc, one)
        words = {t("mep.supply.spec" if code == "no_curve" else "mep.supply.code." + code) for code in one.codes
                 if one.duty is None or code not in one.duty.codes}
        out += lines[:1] + ["  " + line for line in lines[1:] if line in words]
        out += ["  " + line for line in duty_faults(one)]
    return out


def element_lines(doc, found):
    """[(mep_supply.Tank or Pump, its lines, the first its title)]"""
    return [(one, tank_lines(doc, one)) for one in found.tanks] + [(one, pump_lines(doc, one, found.daily)) for one in found.pumps]


def total_lines(doc, found):
    """How long what is kept lasts, against what is wanted."""
    if not found.tanks:
        return []
    out = water_lines(mep.settings(doc))
    if found.lasts is not None:
        out.append(t("mep.supply.lasts", kept=litres(found.kept), days=days_words(math.floor(found.lasts * 10.0 + 1e-6) / 10.0)))
    if "little" in found.codes:
        out.append(t("mep.supply.little", days=days_words(found.days), wanted=litres(found.wanted), short=litres(found.wanted - found.kept)))
    return out


@command("doc.mep.supply.state", ("Estado do reservatório e da bomba", "State of the tank and the pump"), "mep", read_only=True)
def _state(doc, p, context):
    """Every tank and pump of the project as it is now. A tank: what it holds and how many days that lasts, the flow it is filled
    with, the pressure its water leaves with, what it weighs, whether it stands on the structure, what it asks for. A pump: the
    flow and the head the networks ask of it with the pipes as they are, what comes to its inlet, the power the water takes, the
    NPSH there is; with its maker's curve, where it would run and whether it does. Changes nothing."""
    found = mu.report(doc)
    if not found.tanks and not found.pumps:
        return {"tanks": [], "pumps": [], "words": t("mep.data.supply_none"), "lines": []}
    lines = total_lines(doc, found)
    for _one, mine in element_lines(doc, found):
        lines += mine[:1] + ["  " + line for line in mine[1:]]
    return {"tanks": [dict(_tank_data(o.shape), guid=o.guid, name=o.name, raised=o.raised, fill_ls=_r(o.fill, 4), outlet_kpa=_r(o.level),
                           codes=list(o.codes)) for o in found.tanks],
            "pumps": [dict(guid=o.guid, name=o.name, flow_ls=_r(o.asked.flow, 4) if o.asked else None,
                           head_m=_r(o.asked.head) if o.asked else None, inlet_kpa=_r(o.asked.inlet) if o.asked else None,
                           water_power_w=_r(o.asked.power, 1) if o.asked else None, npsh_m=_r(o.asked.npsh) if o.asked else None,
                           duty=None if o.duty is None else {"flow_ls": _r(o.duty.flow, 4), "head_m": _r(o.duty.at),
                                                             "efficiency": _r(o.duty.efficiency, 3), "shaft_w": _r(o.duty.shaft, 1),
                                                             "fits": o.duty.fits}, codes=list(o.codes)) for o in found.pumps],
            "people": found.people, "days_wanted": found.days, "litres_a_day": _r(found.daily, 1), "litres_wanted": _r(found.wanted, 1),
            "litres_kept": _r(found.kept, 1), "days_kept": _r(found.lasts), "codes": list(found.codes),
            "words": t("mep.data.supply_state", tanks=len(found.tanks), pumps=len(found.pumps)),
            "lines": lines + [t("mep.supply.how"), t("mep.supply.preliminary")]}
