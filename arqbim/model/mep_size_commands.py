"""(0.724) AutoMEP's sizing in the one registry (docs/ARQSYNTH_AUTOMEP.md, step 3): `doc.mep.size` (the diameters of
every water and drainage network worked out at once) and `doc.mep.state` (how far along each network is; changes
nothing).

A network is only told as pre-sized when nothing it needs is missing: with the pressure, the entry, the discharge or the
rain not said, its diameters are worked out and that is what it says — with checks pending. Nothing here is a check by
an engineer."""

from ..core.mep import states as st
from ..core import water_supply as ws
from ..i18n import t
from . import hot_water, mep, mep_pieces, mep_size as ms
from .water_calc import KPA_PER_METRE as KPA
from .commands import command
from .mep_commands import _n, _names, _short, _system, consequences

WHAT = {"type": "string", "enum": list(ms.WHAT), "default": "all"}


def _title(doc, net):
    if net.stations and not net.fixtures:               # (0.730: it only takes the water to a tank or a pump)
        return t("mep.size.net_to", system=_system(net.system), names=_names(doc, net.stations, 3), state=t("mep.calc." + net.calc))
    return t("mep.size.net", system=_system(net.system), n=len(net.fixtures), state=t("mep.calc." + net.calc))


def _number_lines(doc, net, supply):
    d, out = net.numbers, []
    first = []
    if d.get("dn_min"):
        first.append("Ø{:.0f}".format(d["dn_min"]) if d["dn_min"] == d["dn_max"] else
                     t("mep.size.from_to", a="{:.0f}".format(d["dn_min"]), b="{:.0f}".format(d["dn_max"])))
    first.append("{} m".format(_n(d.get("length_m", 0.0))))
    if d.get("v_max") is not None:
        first.append(t("mep.size.velocity", v=_n(d["v_max"])))
    if d.get("stacks"):
        first.append(t("mep.size.stacks", n=d["stacks"]))
    if d.get("fill_max") is not None:
        first.append(t("mep.size.fill", p=_n(d["fill_max"], 0)))
    out.append(", ".join(first))
    if d.get("worst"):
        out.append(t("mep.size.worst", name=_names(doc, [d["worst"]]), loss=_n(KPA * d["loss_m"], 0),
                     rise=_n(d["rise_m"])))
        start = d.get("start", "mains")
        if start != "mains" and "least_kpa" not in d:   # (0.730: a pump whose curve nobody gave)
            out.append(t("mep.size.asked", kpa=_n(d["needed_kpa"], 0), least=_n(ws.P_MIN, 0)))
        elif start != "mains" and d["least_kpa"] <= 0:
            out.append(t("mep.size.unreached_" + start, m=_n((ws.P_MIN - d["least_kpa"]) / KPA)))
        elif start != "mains":
            out.append(t("mep.size.least_" + start, kpa=_n(d["least_kpa"], 0), least=_n(ws.P_MIN, 0)))
        elif supply is None:
            out.append(t("mep.size.needed", kpa=_n(d["needed_kpa"], 0), least=_n(ws.P_MIN, 0)))
        elif d["least_kpa"] <= 0:
            out.append(t("mep.size.unreached", supply=_n(supply, 0), kpa=_n(d["needed_kpa"], 0)))
        else:
            out.append(t("mep.size.least", kpa=_n(d["least_kpa"], 0), supply=_n(supply, 0), least=_n(ws.P_MIN, 0)))
    if d.get("fill_kpa"):                               # (0.730)
        out.append(t("mep.size.to_fill", kpa=_n(max(d["fill_kpa"], 0.0), 0)))
    return out


def _net_lines(doc, net, supply, states=False):
    """states: where it runs and its joints too."""
    out = [_title(doc, net)]
    if states:
        out.append(t("mep.size.geometry", state=t("mep.geo." + net.geometry)
                     + (t("mep.geo.locked") if net.locked else "")))
        out.append(t("mep.size.joints_ok") if net.joints == st.CHECKED else
                   t("mep.size.joints", e=net.errors, w=net.warnings))
    if net.why:
        out.append(t("mep.size.why." + net.why))
    else:
        out += _number_lines(doc, net, supply)
        if net.drains is not None:                      # (0.731: its air, its chambers, its way out)
            from . import mep_sewer_commands as sewer
            out += sewer.net_lines(doc, *net.drains) if states else sewer.exit_lines(doc, *net.drains)
    if net.changes and states:
        out.append(t("mep.size.changes", n=net.changes))
    out += [t("mep.size.bad." + code, n=len(guids), names=_names(doc, guids, 3)) for code, guids in net.problems]
    out += [t("mep.size.note." + code, n=len(guids)) for code, guids in net.notes]
    if net.missing:
        out.append(t("mep.size.pending", what=", ".join(t("mep.size.miss." + m) for m in net.missing)))
    return out[:1] + ["  " + line for line in out[1:]]


def _storage_lines(doc, found):
    """(0.730) The tanks and pumps, what is wrong with them or missing; the rest is `doc.mep.supply.state`'s."""
    if found.storage is None or not (found.storage.tanks or found.storage.pumps):
        return []
    from . import mep_supply_commands as words
    return words.brief_lines(doc, found.storage)


def _heater_lines(found):
    out = []
    for h in found.heaters:
        have, need = hot_water.capacity_text(h["how"], h["capacity"]), hot_water.capacity_text(h["how"], h["needed"])
        if h["status"] in ("", "small"):
            out.append(t("mep.size.heater" + ("" if not h["status"] else "_small"), name=h["name"], have=have, need=need,
                         people=h["people"] or "—"))
        else:
            out.append(t("mep.size.heater_open", name=h["name"], have=have, why=t("hot." + h["status"])))
    if found.waits:
        out.append(t("mep.size.long", n=len(found.waits)))
    return out


def _rain_lines(found):
    if not found.gutters:
        return []
    out = [t("mep.size.gutters", n=len(found.gutters))]
    if found.rain[1] == "assumed":
        return out + ["  " + t("mep.size.no_rain")]
    out.append("  " + t("mep.size.rain_" + found.rain[1], mm=_n(found.rain[0], 0)))
    faults = ms.gutter_faults(found.gutters)
    out += ["  " + t("mep.size.bad." + code, n=len(guids), names="") for code, guids in faults]
    return out if faults else out + ["  " + t("mep.size.gutters_ok")]


def _data(found):
    return {"networks": [{"system": n.system, "calculation": n.calc, "geometry": n.geometry, "joints": n.joints,
                          "locked": n.locked, "own_pipes": n.own, "why": n.why, "pipes": n.pipes, "fixtures": n.fixtures,
                          "stations": n.stations, "changes": n.changes, "missing": n.missing,
                          "problems": [{"code": c, "elements": g} for c, g in n.problems],
                          "notes": [{"code": c, "elements": g} for c, g in n.notes],
                          "numbers": {k: round(v, 3) if isinstance(v, float) else v for k, v in n.numbers.items()}}
                         for n in found.nets],
            "state": st.worst([n.calc for n in found.nets]),
            "heaters": [{k: h[k] for k in ("guid", "capacity", "needed", "people", "status")} for h in found.heaters],
            "gutters": [{"guid": g["guid"], "flow_ls": round(g["flow"], 3), "capacity_ls": round(g["capacity"], 3)}
                        for g in found.gutters],
            "rain": {"mm_h": round(found.rain[0], 1), "from": found.rain[1]}, "supply_kpa": found.supply}


def _count(found):
    """The words' numbers: how many networks, and of them pre-sized and with checks pending."""
    calc = [n.calc for n in found.nets]
    return {"nets": len(calc), "ok": calc.count(st.SIZED), "pending": calc.count(st.PENDING),
            "bad": len(calc) - calc.count(st.SIZED) - calc.count(st.PENDING)}


def _closing(doc, found):
    """What holds for them all: the regulation the numbers are of, what the program does not count, whose word is
    missing."""
    asked = tuple(dict.fromkeys("water" if n.system in ("cold", "hot") else "sewer" for n in found.nets))
    out = [t("mep.so." + code) for code in consequences(doc, mep.settings(doc), asked)] if asked else []
    if asked and mep.country_of(doc) != "PT":
        out.append(t("mep.so.portuguese"))
    if "water" in asked:
        velocity = mep.settings(doc)["velocity"]
        if velocity:                                    # (0.729: the alternative chosen asks for less than the rule's)
            out.append(t("mep.size.quiet", v=_n(velocity), most=_n(ws.V_MAX)))
        out.append(t("mep.size.not_counted"))
    return out + [t("mep.size.approval")]


def _left_lines(left):
    out = []
    for why in (ms.LOCKED, ms.OWN):
        n = sum(1 for w in left.values() if w == why)
        if n:
            out.append(t("mep.size.left_" + why, n=n))
    return out


def _by_size(pipes):
    """«40 para Ø16, 12 para Ø20»."""
    count = {}
    for spec in pipes.values():
        mm = round(1000.0 * spec.profile[0])
        count[mm] = count.get(mm, 0) + 1
    return ", ".join(t("mep.size.to", n=n, mm=mm) for mm, n in sorted(count.items()))


def _set_lines(doc, found, todo, text):
    how = {h["guid"]: h["how"] for h in found.heaters}
    return [t(text, name=_names(doc, [g]), to=hot_water.capacity_text(how.get(g), c)) for g, c in todo.heaters.items()]


def _nothing(found):
    return not found.nets and not found.gutters and not found.heaters


def _preview(doc, p):
    found = ms.report(doc, p["what"], p["own"])
    if _nothing(found):
        return {"would_change": False, "words": t("mep.data.size_none"), "lines": []}
    todo = ms.plan(doc, p["what"], p["own"], p["heaters"])
    lines = []
    for net in found.nets:
        mine = {g: todo.pipes[g] for g in net.pipes if g in todo.pipes}
        lines.append(t("mep.size.would_net", system=_system(net.system), n=len(mine), sizes=_by_size(mine)) if mine else
                     _title(doc, net))
        if net.missing:
            lines.append("  " + t("mep.size.pending", what=", ".join(t("mep.size.miss." + m) for m in net.missing)))
    lines += _set_lines(doc, found, todo, "mep.size.would_heater")
    return {"would_change": not todo.idle, "pipes_changed": len(todo.pipes), "heaters_changed": list(todo.heaters),
            "words": t("mep.data.size_would", n=len(todo.pipes)) if not todo.idle else t("mep.data.size_same_would"),
            "lines": _short(lines, 40) + _left_lines(todo.left) + [t("mep.size.approval")]}


@command("doc.mep.size", ("Pré-dimensionar redes", "Pre-size the networks"), "mep", preview=_preview,
         params={"what": dict(WHAT), "own": {"type": "boolean", "default": False},
                 "heaters": {"type": "boolean", "default": False}})
def _size(doc, p, context):
    """Every cold water, hot water and drainage network given its diameters at once, each by the calculation the program
    already had: the water by its design flow at 2.0 m/s or less — and, when the project says the pressure at the entry,
    thicker where the farthest fixture would be left with under 50 kPa —, the drains by their fixtures, falls and
    filling. Then each network's state: pre-sized, worked out with checks pending (and what is missing), with problems
    no diameter solves, or not worked out (and why). The heaters' capacity and the gutters are checked.

    what: "all" | "water" | "drains". own: the pipes the architect drew too (without it they are left as they are and
    counted as they are). heaters: a water heater too small for what is asked of it given the next capacity that is
    enough. A locked network is never touched. One undo step; with nothing to change, none. With preview: what would
    change. Nothing missing is made up: without the pressure at the entry it says the least it would have to be."""
    found = ms.report(doc, p["what"], p["own"])
    if _nothing(found):
        return {"changed": [], "settled": False, "networks": [], "words": t("mep.data.size_none"), "lines": []}
    todo = ms.plan(doc, p["what"], p["own"], p["heaters"])
    if not todo.idle:
        ms.apply(doc, todo)
        mep_pieces.follow(doc, t("mep.cmd.size"))           # (0.739: the valves where they go with these diameters)
        found = ms.report(doc, p["what"], p["own"])
    lines = []
    for net in found.nets:
        lines += _net_lines(doc, net, found.supply)
    lines += _set_lines(doc, found, todo, "mep.size.heater_set")
    lines += _storage_lines(doc, found) + _heater_lines(found) + _rain_lines(found) + _left_lines(todo.left)
    if todo.pipes:
        lines.append(t("mep.size.recheck"))
    lines += _closing(doc, found)
    return dict(_data(found), changed=list(todo.pipes) + list(todo.heaters), pipes_changed=len(todo.pipes),
                heaters_changed=list(todo.heaters), settled=not todo.idle,
                left={why: [g for g, w in todo.left.items() if w == why] for why in (ms.LOCKED, ms.OWN)},
                words=t("mep.data.size" if todo.pipes or todo.heaters else "mep.data.size_same", n=len(todo.pipes),
                        **_count(found)), lines=lines)


@command("doc.mep.state", ("Estado das redes", "State of the networks"), "mep", read_only=True)
def _state(doc, p, context):
    """How far along each water and drainage network is, read from the model as it is now: where it runs (laid by the
    program, drawn by the architect, locked), its joints, its calculation with its numbers and what is missing. A
    network whose pipes no longer fit what it serves is told as to be sized, whatever it was before. Changes nothing."""
    found = ms.report(doc)
    if _nothing(found):
        return {"networks": [], "words": t("mep.data.size_none"), "lines": []}
    lines = []
    for net in found.nets:
        lines += _net_lines(doc, net, found.supply, states=True)
    lines += _storage_lines(doc, found) + _heater_lines(found) + _rain_lines(found) + _closing(doc, found)
    return dict(_data(found), words=t("mep.data.state", **_count(found)), lines=lines)
