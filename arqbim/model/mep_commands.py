"""(0.722) AutoMEP's commands in the one registry (docs/ARQSYNTH_AUTOMEP.md §8), run by the automation engine as any
other: `doc.mep.configure` (what is known of the place), `doc.mep.needs` (what the rooms and their equipment ask),
`doc.mep.connectivity` (the networks as one graph and what is wrong with them) and `doc.mep.clashes` (what each clash
with the structure, the other services and the walls asks for).

Only the first writes, and only the place's data. None sizes a network, drills or moves anything; each says so."""

from ..core.mep import context as cx
from ..core.mep import crossings as cr
from ..core.mep import graph as gr
from ..core.mep import needs as nd
from ..i18n import decimal_sep, lang, t
from ..ifc.systems import SYSTEMS
from . import mep
from .commands import CommandError, command

LINES_MOST = 12                         # of one kind in the words; the data has them all
KEEP, CLEAR = "", "unknown"             # a field left as it is | taken away
ELECTRICAL = ("no_board", "circuit_no_board", "not_wired", "loose")     # (electrical_check.problems: joints, not sizes)


def _choice(values):
    return {"type": "string", "enum": [KEEP, CLEAR] + list(values), "default": KEEP}


_CONFIGURE = dict({key: _choice(values) for key, values in cx.CHOICES.items()},
                  occupants={"type": "integer", "minimum": -1, "maximum": cx.OCCUPANTS_MOST, "default": 0},
                  pressure={"type": "number", "minimum": -1.0, "maximum": mep.PRESSURE[1], "default": 0.0},
                  rain={"type": "number", "minimum": -1.0, "maximum": cx.RAIN[1], "default": 0.0},
                  **{key: {"type": "number", "minimum": -1.0, "maximum": most, "default": 0.0} for key, (_least, most) in (*cx.SEWER.items(), *cx.RAIN_OUT.items(), *cx.REUSE.items())},
                  **{key: {"type": "number", "minimum": cx.CLEAR, "maximum": most, "default": 0.0} for key, (_least, most) in cx.CLIMATE.items()},
                  **{key: {"type": "number", "minimum": -1.0, "maximum": most, "default": 0.0} for key, (_least, most) in (*cx.ENERGY.items(), *cx.GAS.items())})


def _n(value, digits=1):
    return "{:.{}f}".format(float(value), digits).replace(".", decimal_sep())


def _system(key):
    if key is None:
        return t("mep.system.other")
    if key in ("power", "air", "condensate"):
        return t("mep.system." + key)
    names = SYSTEMS[key][2] if key in SYSTEMS else (key, key)
    return names[0 if lang() == "pt" else 1]


def _rank(key):
    """The systems in the order the program lists them (ifc/systems.py), the electricity and the unknown last."""
    return list(SYSTEMS).index(key) if key in SYSTEMS else len(SYSTEMS)


def _systems(keys):
    keys = sorted(keys, key=_rank)
    return ", ".join(_system(k) for k in keys) or t("mep.system.none")


def _short(lines, most=LINES_MOST):
    return lines if len(lines) <= most else lines[:most] + ["  " + t("mep.more", n=len(lines) - most)]


# ---------------------------------------------------------------- the place's data

def _place_lines(doc, found, asked=("water", "sewer", "power")):
    pressure, country = mep.pressure_of(doc), mep.country_of(doc)
    from ..verify import project
    unknown, lines = t("mep.unknown"), []

    def line(field, value):
        lines.append("  {}: {}".format(t("mep.field." + field), value or unknown))
    line("country", project.country_name(country, lang()) if country else "")
    line("water", found["water"] and t("mep.water." + found["water"]))
    line("pressure", pressure and "{} kPa".format(_n(pressure, 0)))
    line("water_side", found["water_side"] and t("mep.side." + found["water_side"]))
    line("sewer", found["sewer"] and t("mep.sewer." + found["sewer"]))
    line("sewer_side", found["sewer_side"] and t("mep.side." + found["sewer_side"]))
    for key in cx.SEWER:                                # (0.731: told when it was said, or is asked for)
        if found[key] or key == "sewer_depth" and found["sewer"] in ("public", "shared", "existing"):
            line(key, found[key] and "{} m".format(_n(found[key], 2)))
    if found["terrace"]:
        line("terrace", t("mep.terrace." + found["terrace"]))
    line("power", found["power"] and t("mep.power." + found["power"]))
    line("occupants", found["occupants"] and str(found["occupants"]))
    rain = mep.rain_of(doc)
    line("rain", rain and "{} mm/h{}".format(_n(rain[0], 0), t("mep.rain.region") if rain[1] == "region" else ""))
    if found["rain_to"]:                                # (0.742: told when it was said)
        line("rain_to", t("mep.rain_to." + found["rain_to"]))
    if found["rain_side"]:
        line("rain_side", t("mep.side." + found["rain_side"]))
    if found["rain_depth"]:
        line("rain_depth", "{} m".format(_n(found["rain_depth"], 2)))
    for key in cx.REUSE:                                # (0.743)
        if found[key]:
            line(key, reuse_said(key, found[key]))
        if key == "reuse_garden" and found[key]:
            line("garden_kind", t("mep.garden_kind." + (found["garden_kind"] or "mixed")))
    line("marine", found["marine"] and t("mep.marine." + found["marine"]))
    for key, unit in (("summer_out", "°C"), ("humidity_out", "%"), ("winter_out", "°C")):       # (0.734: told when it was said)
        if found[key]:
            line(key, "{} {}".format(_n(found[key], 0 if abs(found[key] - round(found[key])) < 0.05 else 1), unit))
    if found["shades"]:
        line("shades", t("mep.shades." + found["shades"]))
    for key, unit in (("power_year", "kWh"), ("sun_year", "kWh/m²")):       # (0.735)
        if found[key]:
            line(key, "{} {}".format(_n(found[key], 0), unit))
    if found["grid"]:
        line("grid", t("mep.grid." + found["grid"]))
    for key, words in (("gas", "mep.gas."), ("gas_kind", "mep.gas_kind."), ("gas_side", "mep.side.")):       # (0.736)
        if found[key]:
            line(key, t(words + found[key]))
    if found["gas_pressure"]:
        line("gas_pressure", "{} mbar".format(_n(found["gas_pressure"], 0)))
    from . import mep_supply_commands as tanks
    for key in cx.STORAGE:                              # (0.730: what was said of the water to be kept, when it was)
        if found[key]:
            line(key, tanks.said(key, found[key]))
    from . import mep_options as mo
    recipe = mo.recipe_of(found)
    if found["profile"] or recipe != mo.Recipe():       # (0.729: how the networks are organised, when it was chosen)
        from . import mep_options_commands as words
        line("layout", (words.profile_name(found["profile"]) + ": " if found["profile"] else "") + words.brief(recipe))
    return lines + _asks_lines(doc, found, asked)


def reuse_said(key, value):
    """(0.743) What was said of the rainwater to be kept, with its unit."""
    if key == "reuse_litres":
        return "{} m³".format(_n(value / 1000.0, 1))
    return _n(value, 0) + {"reuse_days": "", "rain_year": " mm"}.get(key, " m²")


def reuse_values(p):
    """(0.743) {field: value to be kept} of what a command was given of the rainwater to be kept (context.REUSE), checked."""
    out = {}
    for key, (least, most) in cx.REUSE.items():
        if p.get(key):
            if 0 <= p[key] < least:
                if key == "reuse_litres":
                    raise CommandError("invalid_params", t("mep.err.reuse_litres", least=_n(least / 1000.0, 0), most=_n(most / 1000.0, 0)))
                raise CommandError("invalid_params", t("mep.supply.err.between", what=t("mep.field." + key), least=reuse_said(key, least), most=reuse_said(key, most)))
            out[key] = max(0.0, float(p[key]))
    return out


def _missing(doc, found, asked=("water", "sewer", "power")):
    """The place's data nobody has said (core/mep/context.missing); (0.724) the rain's when the project has gutters."""
    from . import rain_calc
    if rain_calc.gutters(doc):
        asked = tuple(asked) + ("rain",)
    return cx.missing(found, mep.pressure_of(doc), asked, mep.rain_of(doc) is not None)


def consequences(doc, found, asked):
    """What the place's data asks to be studied (core/mep/context.consequences); (0.730) the tank there is not asked for again."""
    codes = cx.consequences(found, asked)
    if not any(o.ifc_class == "IfcTank" and doc.ifc.is_supply(o.id) for o in doc.objects.values() if getattr(o, "is_bim", False)):
        return codes
    return [{"own_water": "own_quality"}.get(code, code) for code in codes if code != "storage"]


def _asks_lines(doc, found, asked):
    lines, missing = [], _missing(doc, found, asked)
    if missing:
        lines.append(t("mep.need_data", what=", ".join(t("mep.field." + m).lower() for m in missing)))
    lines += [t("mep.so." + code) for code in consequences(doc, found, asked)]
    if mep.country_of(doc) != "PT" and ("water" in asked or "sewer" in asked):
        lines.append(t("mep.so.portuguese"))
    return lines


@command("doc.mep.configure", ("Configurar instalações", "Set up the services"), "mep", params=_CONFIGURE)
def _configure(doc, p, context):
    """The place's data (§4): the water supply, the drainage, the electrical supply, the occupants, the sea, the
    supply's pressure (kPa, kept where the Verifier has it), (0.724) the rain's intensity (mm/h, of 5 minutes). (0.731) sewer_out:
    how far (m) from the wall the drains' last chamber is; sewer_depth: how deep (m, under the ground floor) the network they go to
    is there; terrace: whether people go on the flat roof. (0.742) rain_to: what takes the rainwater — "public" (the public rain network), "street"
    (the street's gutter), "ground" (it stays in the lot), "existing" (a network already there); rain_side: the side it leaves by; rain_depth:
    how deep (m, under the ground floor) what takes it is. (0.743) reuse_garden, reuse_paving: m² of garden to water and of paving to wash with the
    rainwater kept in a buried tank; garden_kind: "mixed" | "lawn"; reuse_days: how many days with no rain it is to last; rain_year: mm of rain in a
    year; reuse_litres: the tank's litres of use, instead of what those ask for. (0.734) summer_out, winter_out: the outside temperature (°C) of a design day,
    humidity_out: the humidity (%) with the summer's; shades: "open" | "shut", the windows' protections when the sun is on them. (0.735) power_year: the
    electricity the building uses in a year (kWh); sun_year: the sun its place gets in a year on the flat (kWh/m²); grid: whether the network
    takes what is left over. (0.736) gas: how it gets here; gas_kind; gas_pressure (mbar, after the regulator); gas_side. "" leaves a field as it is, "unknown" takes it away; for the numbers 0 and -1 — these three: 0 and -99, 0 °C being said as 0.1. One
    undo step; with nothing new, only says what is there."""
    values = {}
    for key in cx.CHOICES:
        if p.get(key):
            values[key] = "" if p[key] == CLEAR else p[key]
    if p.get("occupants"):
        values["occupants"] = max(0, int(p["occupants"]))
    if p.get("rain"):
        if 0 <= p["rain"] < cx.RAIN[0]:
            raise CommandError("invalid_params", t("mep.err.rain", least=_n(cx.RAIN[0], 0), most=_n(cx.RAIN[1], 0)))
        values["rain"] = max(0.0, float(p["rain"]))
    for key, (least, most) in (*cx.SEWER.items(), *cx.RAIN_OUT.items()):
        if p.get(key):
            if 0 <= p[key] < least:
                raise CommandError("invalid_params", t("mep.supply.err.between", what=t("mep.field." + key), least=_n(least, 2 if least < 0.1 else 1) + " m",
                                                       most=_n(most) + " m"))
            values[key] = max(0.0, float(p[key]))
    values.update(reuse_values(p))
    for key, (least, most) in (*cx.ENERGY.items(), *cx.GAS.items()):
        if p.get(key):
            if 0 <= p[key] < least:
                unit = {"sun_year": " kWh/m²", "gas_pressure": " mbar"}.get(key, " kWh")
                raise CommandError("invalid_params", t("mep.supply.err.between", what=t("mep.field." + key), least=_n(least, 0) + unit, most=_n(most, 0) + unit))
            values[key] = max(0.0, float(p[key]))
    for key, (least, most) in cx.CLIMATE.items():
        if p.get(key):
            if p[key] <= cx.CLEAR + 1e-6:
                values[key] = 0.0
            elif not least <= p[key] <= most:
                unit = " %" if key == "humidity_out" else " °C"
                raise CommandError("invalid_params", t("mep.supply.err.between", what=t("mep.field." + key), least=_n(least, 0) + unit, most=_n(most, 0) + unit))
            else:
                values[key] = float(p[key])
    pressure = False
    if p.get("pressure"):
        least, most = mep.PRESSURE
        if p["pressure"] < 0:
            pressure = None
        elif not least <= p["pressure"] <= most:
            raise CommandError("invalid_params", t("mep.err.pressure", least=_n(least, 0), most=_n(most, 0)))
        else:
            pressure = float(p["pressure"])
    changed = mep.set_settings(doc, values, pressure, t("mep.cmd.configure"))
    found = mep.settings(doc)
    return {"place": dict(found, pressure=mep.pressure_of(doc), country=mep.country_of(doc)), "settled": changed,
            "missing": _missing(doc, found),
            "words": t("mep.data.configured" if changed else "mep.data.configured_same"),
            "lines": _place_lines(doc, found)}


# ---------------------------------------------------------------- the needs

def _storeys(doc):
    return {g: name for g, name, _z in doc.ifc.storeys()}


def _room_words(room, storeys):
    name = storeys.get(room.storey, "")
    return "{} ({})".format(room.name, name) if name and len(storeys) > 1 else room.name


def _names(doc, guids, most=6):
    names = [(doc.get(g).name if doc.get(g) is not None else "") or g for g in guids]
    return ", ".join(names[:most]) + (" " + t("mep.more", n=len(names) - most) if len(names) > most else "")


def _row_words(row):
    parts = ["{} {}/{}".format(_system(s).lower(), joined, n) for s, (n, joined) in
             sorted(row.systems.items(), key=lambda i: _rank(i[0]))]
    if row.appliances:
        parts.append(t("mep.need.appliances", n=row.appliances, fed=row.fed))
    if row.outlets:
        parts.append(t("mep.need.outlets", n=row.outlets))
    if row.lights:
        parts.append(t("mep.need.lights", n=row.lights))
    return ", ".join(parts)


@command("doc.mep.needs", ("Analisar necessidades técnicas", "Analyse the services needed"), "mep", read_only=True)
def _needs(doc, p, context):
    """What the building asks of its installations (§5): room by room, the connections of the equipment in it, joined
    or not, its appliances, outlets and lights; what is missing; the place's data nobody has said. Changes nothing."""
    found, storeys = mep.needs(doc), _storeys(doc)
    if not found.rooms and not found.equipment:
        return {"rooms": [], "missing": [], "words": t("mep.data.needs_none"), "lines": []}
    totals, asking = nd.totals(found.rows), [r for r in found.rows if r.asks]
    joints = {k: v for k, v in totals.items() if k != "power"}
    lines = []
    if totals:
        lines.append(t("mep.need.total"))
        lines += ["  {}: {} / {}".format(_system(s), joined, n) for s, (n, joined) in
                  sorted(totals.items(), key=lambda i: _rank(i[0]))]
    power = sum(r.power for r in found.rows)
    if power:
        lines.append("  " + t("mep.need.power", kw=_n(power / 1000.0)))
    if totals.get("power") or any(r.outlets or r.lights for r in found.rows):
        lines.append("  " + t("mep.need.boards", n=found.boards))
    if asking:
        lines.append(t("mep.need.rooms"))
        lines += ["  {}: {}".format(_room_words(r.room, storeys) if r.room else t("mep.no_room"), _row_words(r))
                  for r in asking]
    empty = [_room_words(r.room, storeys) for r in found.rows if r.room is not None and not r.asks and not r.room.external]
    if empty:
        lines.append(t("mep.need.empty_rooms", names=", ".join(dict.fromkeys(empty))))
    dark = [m for m in found.missing if m.code == "no_light"]
    told = []
    for m in found.missing:
        if m.code != "no_light":
            told.append("  " + t("mep.missing." + m.code, names=_names(doc, m.elements),
                                 room=_room_words(found.rooms[m.room], storeys) if m.room else ""))
    if dark:
        told.append("  " + t("mep.missing.no_light", names=", ".join(_room_words(found.rooms[m.room], storeys)
                                                                      for m in dark)))
    if told:
        lines += [t("mep.need.missing")] + _short(told, 2 * LINES_MOST)
    asked = nd.asked(found.rows)
    if asked:
        lines += _asks_lines(doc, mep.settings(doc), asked)
    return {"rooms": [{"guid": r.room.id if r.room else None, "name": r.room.name if r.room else "",
                       "use": r.room.use if r.room else "", "storey": r.room.storey if r.room else None,
                       "systems": {s: {"asked": n, "joined": j} for s, (n, j) in r.systems.items()},
                       "appliances": r.appliances, "in_circuit": r.fed, "power_w": r.power, "outlets": r.outlets,
                       "lights": r.lights, "equipment": r.equipment} for r in found.rows],
            "totals": {s: {"asked": n, "joined": j} for s, (n, j) in totals.items()},
            "missing": [{"code": m.code, "room": m.room, "elements": list(m.elements)} for m in found.missing],
            "boards": found.boards, "asked": list(asked),
            "words": t("mep.data.needs", rooms=len(found.rooms), asking=sum(1 for r in asking if r.room),
                       n=sum(v[0] for v in joints.values()), joined=sum(v[1] for v in joints.values()),
                       k=len(found.missing)),
            "lines": lines}


# ---------------------------------------------------------------- the connectivity

def _place_of(doc, guids, storeys, rooms):
    """Where a finding is: its first element's room when it is in one, and the storey."""
    first = doc.get(guids[0]) if guids else None
    if first is None:
        return ""
    name = storeys.get(first.storey, "") if len(storeys) > 1 else ""
    return ", ".join(x for x in (rooms.get(guids[0], ""), name) if x)


def _finding_words(f):
    d = f.data
    code = "apart_pipes" if f.code == "apart" and not d.get("equipment") else f.code
    return t("mep.find." + code, systems=_systems(d.get("systems") or ()), n=d.get("n", 0),
             asked=_system(d.get("asked")), system=_system(d.get("system")), cm=_n(100.0 * d.get("rise", d.get("gap", 0.0))),
             m=_n(d.get("length", 0.0), 2), text=d.get("text", ""))


OF_A_NETWORK = ("mixed_potable", "mixed_cold_hot", "mixed", "ring_drain", "ring_water", "orphan", "no_discharge",
                "no_entry", "no_slope", "open_ends", "no_system")


def _code_rank(code):
    return gr.CODES.index(code) if code in gr.CODES else len(gr.CODES)


def _finding_line(doc, f, nets, storeys, rooms):
    words = _finding_words(f)
    if f.code in OF_A_NETWORK:
        net = next((n for n in nets if f.elements[0] in n.members), None)
        what = t("mep.net" if net.systems else "mep.net_length", system=_systems(net.systems), n=len(net.members),
                 m=_n(net.length)) if net else ""
    elif f.code in ("unread", "electrical"):
        what = ""
    else:
        named = f.elements[:1] if f.data.get("equipment") else f.elements       # (moved away from its pipes: it alone)
        what = " × ".join((doc.get(g).name if doc.get(g) is not None else "") or g for g in named)
    where = _place_of(doc, f.elements, storeys, rooms) if f.code != "unread" else ""
    return "  " + " — ".join(x for x in (words, what, where) if x)


def _electrical(doc):
    """What the electrical check the program already had finds missing in the wiring (sizes apart)."""
    from . import electrical_check
    return [gr.Finding("electrical", gr.WARNING, tuple(guids), {"text": text, "what": what})
            for what, text, guids in electrical_check.problems(doc) if what in ELECTRICAL]


@command("doc.mep.connectivity", ("Verificar conectividade", "Check the connections"), "mep", read_only=True)
def _connectivity(doc, p, context):
    """Every network as one graph (§6): what is joined to what it should not be, drains that rise or have no slope or
    no discharge, ends that touch and are not joined, pipes made twice, equipment with connections left over; and the
    electrical points in no circuit, the circuits with no board or no conduit. Changes nothing, sizes nothing."""
    read = mep.graph(doc)
    findings = list(read.findings) + _electrical(doc)
    if read.unread:
        findings.append(gr.Finding("unread", gr.NOTE, tuple(read.unread), {"n": len(read.unread)}))
    if not read.nodes and not findings:
        return {"networks": [], "findings": [], "words": t("mep.data.connectivity_none"), "lines": []}
    storeys, needed = _storeys(doc), mep.needs(doc)
    rooms = {e.id: needed.rooms[e.room].name for e in needed.equipment if e.room}
    lines, count = [], {}
    for level in gr.LEVELS:
        these = [f for f in findings if f.level == level]
        count[level] = len(these)
        if these:
            lines.append(t("mep.level." + level, n=len(these)))
            told = [(_code_rank(f.code), _finding_line(doc, f, read.networks, storeys, rooms)) for f in these]
            lines += _short([line for _rank_, line in sorted(told)], 2 * LINES_MOST)
    lines.append(t("mep.not_sized"))
    return {"networks": [{"systems": n.systems, "medium": n.medium, "members": n.members, "length_m": round(n.length, 3),
                          "equipment": list(dict.fromkeys(g for g, _k, _m in n.equipment)), "ring": n.ring}
                         for n in read.networks],
            "findings": [{"code": f.code, "level": f.level, "elements": list(f.elements),
                          "at": list(f.at) if f.at else None, "text": _finding_words(f)} for f in findings],
            "words": t("mep.data.connectivity", n=len(read.networks), e=count[gr.ERROR], w=count[gr.WARNING],
                       k=count[gr.NOTE]),
            "lines": lines}


# ---------------------------------------------------------------- the clashes

@command("doc.mep.clashes", ("Verificar incompatibilidades", "Check the clashes"), "mep", read_only=True,
         params={"walls": {"type": "boolean", "default": False}})
def _clashes(doc, p, context):
    """The installations against the structure and against each other (walls: against the walls too), each clash told by
    what it asks for (§7): a passage through a slab, a pipe run inside one, a beam or a column not to be drilled without
    the engineer. Those the architect approved in the clash window are left out. Changes nothing."""
    found, approved = mep.crossings(doc, bool(p.get("walls")))
    storeys, lines = _storeys(doc), []

    def name(guid):
        o = doc.get(guid)
        return (o.name if o is not None else "") or guid
    for code in cr.CODES:
        these = [c for c in found if c.code == code]
        if these:
            lines.append(t("mep.clash." + code, n=len(these)))
            lines += _short(sorted("  " + " — ".join(x for x in (
                "{} × {}".format(name(c.a), name(c.b)), _place_of(doc, (c.a,), storeys, {}),
                "({})".format("; ".join(_n(v, 2) for v in c.at))) if x) for c in these))
    if approved:
        lines.append(t("mep.clash.approved", n=approved))
    if not p.get("walls"):
        lines.append(t("mep.clash.no_walls"))
    count = {level: sum(1 for c in found if c.level == level) for level in gr.LEVELS}
    return {"crossings": [{"code": c.code, "level": c.level, "service": c.a, "element": c.b,
                           "at": [round(v, 3) for v in c.at]} for c in found], "approved": approved,
            "words": t("mep.data.clashes", n=len(found), e=count[gr.ERROR], w=count[gr.WARNING], k=count[gr.NOTE])
            if found else t("mep.data.clashes_none"), "lines": lines}
