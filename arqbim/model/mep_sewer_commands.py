"""(0.731) The drains' way out in the one registry (docs/ARQSYNTH_AUTOMEP.md §7-H): `doc.mep.sewer.chambers` (the inspection
chambers the buried pipes ask for put on them), `doc.mep.sewer.chamber` (one of them given other measures) and
`doc.mep.sewer.state` (where each stack opens to the air, the chambers, where the drains go and what is missing; changes nothing).

A network joined from end to end is not told as complete: its air, its chambers and where it goes are looked at apart. What the
drains cannot do by their own weight is said, with what there is to study — no pipe is raised and no slope taken away."""

import math

from ..core.mep import sewer as sw
from ..i18n import t
from . import drain_calc, mep
from . import mep_sewer as ms
from . import mep_water as mw
from .commands import CommandError, command
from .mep_commands import _n, _names, _short, _system

SIDE, DEEP = (sw.SMALLEST, 3.0), (sw.SMALLEST, 8.0)     # m: what a chamber's measures may be


# ---------------------------------------------------------------- words (the Centro MEP's and the report's too)

def why_words(why):
    """Why a stack opens as high as it does (core/mep/sewer.opens_at's)."""
    m = {"roof": sw.OVER_ROOF, "terrace": sw.OVER_TERRACE, "opening": sw.OVER_HEAD}.get(why)
    return t("mep.out.why." + why, m=_n(m).replace(",0", "").replace(".0", "") if m is not None else "")


def _rooms(doc, guids):
    """The rooms of these fixtures, by name."""
    needed = mep.needs(doc)
    homes = {e.id: e.room for e in needed.equipment}
    return list(dict.fromkeys(needed.rooms[homes[g]].name for g in guids if homes.get(g) in needed.rooms))


def top_line(doc, net, k, one, street):
    """«Prumada D1 (WC, Cozinha), 156 l/min: abre a 8,1 m, 2 m acima do terraço»: called as on the drawings (0.732)."""
    from .mep_drawings import stack_names
    rooms = _rooms(doc, net["pipes"][one.stack]["fixtures"])
    head = t("mep.out.stack", n=stack_names(doc).get(one.stack) or k + 1, rooms=", ".join(rooms[:4]) + (", …" if len(rooms) > 4 else "") if rooms else _names(doc, [one.stack]),
             flow=_n(one.flow, 0))
    z, asked = one.open_z, one.asked
    words = {"z": _n(z - street) if z is not None else "", "asked": _n(asked - street) if asked is not None else "",
             "why": why_words(one.why)}
    code = ("open" if z is not None else "shut") + ("_blind" if asked is None else "_low" if z is not None and z < asked - sw.UNDER else "")
    out = "{}: {}".format(head, t("mep.out." + code, **words))
    return out if one.column is None else out + ". " + t("mep.out.column", mm=_n(math.ceil(one.column), 0))


def chamber_line(c):
    return t("mep.out.chamber", name=c.name, side=_n(c.side, 2), deep=_n(c.deep, 2)) + (
        t("mep.out.kept." + c.state) if c.state in ("by_hand", "locked") else "")


def exit_lines(doc, net, found):
    """Where the drains leave, how deep, and whether they get by their own weight to where they go."""
    out, place = [], mep.settings(doc)
    if found.ends is not None:
        link = next((r for r in net["pipes"].values() if r["role"] == "link"), None)
        if link is not None:
            out.append(t("mep.out.link", mm=_n(1000.0 * (link["outer"] or 0.0), 0), m=_n(link["length"])))
        words = {"m": _n(found.ends, 2), "depth": _n(found.depth, 2), "short": _n(found.short, 2)}
        out.append(t("mep.out.short" if found.short else "mep.out.fits" if found.depth and place["sewer"] in sw.TO_THE_LIMIT else
                     "mep.out.ends", **words))
        if found.short:
            out.append(t("mep.out.study"))
    if "lift" in found.missing:
        out.append(t("mep.out.lift"))
    return out


def net_lines(doc, net, found, most=12):
    """What a network of drains has beside its diameters: its air, its chambers, its way out. net: drain_calc's; found: its Checked."""
    street = ms._read(doc).cover.street
    out = [top_line(doc, net, k, one, street) for k, one in enumerate(found.tops)]
    out = out if len(out) <= most else _short(out, most)
    if found.chambers:
        out.append(t("mep.out.chambers", n=len(found.chambers), deep=_n(max(c.deep for c in found.chambers), 2)))
    return out + exit_lines(doc, net, found)


def destination_lines(doc):
    """Where the drains go, as was said, and what that asks for."""
    return [t("mep.out.to." + (mep.settings(doc)["sewer"] or "open"))]


def laid_names(doc, found, made):
    """What each stack of a layout is told by: its name on the drawings once it is in the model, till then its place in the layout."""
    names = {}
    if made:
        from .mep_drawings import DRAINS, read
        names = {k: c.name for c in read(doc).columns if c.name and c.set == DRAINS
                 for k, s in enumerate(found.layout.stacks) if math.dist(c.at, s.at) < 0.05}
    return [names.get(k) or str(k + 1) for k in range(len(found.layout.stacks))]


def laid_lines(found, spots, faults, names, made=None):
    """The words of a layout (mep_water.Plan): where its stacks open, its chambers, the pipe to the public network. made: how many
    chambers were put now; None: nothing was."""
    out, street = [], found.read.cover.street
    groups = {}
    for k in range(len(found.layout.stacks)):
        groups.setdefault(mw.stack_top(found, k), []).append(names[k])
    for (z, why), these in groups.items():
        out.append(t("mep.out.opens" if len(groups) > 1 or len(found.layout.stacks) == 1 else "mep.out.opens_all", n=", ".join(these),
                     z=_n(z - street), why=why_words(why)))
    if spots:
        out.append(t("mep.out.chambers", n=len(spots), deep=_n(max(s.deep for s in spots), 2)))
    link = next((r for r in found.layout.runs if r.kind == "link"), None)
    if link is not None:
        out.append(t("mep.out.link_laid", m=_n(math.dist(link.points[0], link.points[-1]))))
    return out + fault_lines(faults)


def fault_lines(faults):
    count = {}
    for f in faults:
        count[f.code] = count.get(f.code, 0) + 1
    return [t("mep.out.fault." + code, n=n) for code, n in sorted(count.items())]


# ---------------------------------------------------------------- the commands

def _nothing(doc, own):
    """Why there is no chamber to put, as a text's key: no buried pipe, or only the architect's."""
    there = ms.buried(doc)
    if not there:
        return "mep.data.chambers_none"
    return None if own or any(b.ours for b in there) else "mep.data.chambers_own"


def _preview(doc, p):
    found = ms.plan(doc, p["own"])
    why = _nothing(doc, p["own"])
    words = t(why) if why and found.idle else t("mep.data.chambers_same") if found.idle else \
        t("mep.data.chambers_would", n=len(found.new), gone=len(found.gone))
    return {"would_change": not found.idle, "words": words, "lines": _plan_lines(found)}


def _plan_lines(found):
    out = fault_lines(found.faults)
    if found.theirs:
        out.append(t("mep.out.theirs", n=found.theirs))
    return out


@command("doc.mep.sewer.chambers", ("Pôr caixas de visita", "Put the inspection chambers"), "mep", preview=_preview,
         params={"own": {"type": "boolean", "default": False}})
def _chambers(doc, p, context):
    """The inspection chambers the buried drains ask for (DR 23/95 arts. 158, 246 to 250, 261): where they turn, where they meet,
    where they leave the building and every 15 m, each as wide as its depth asks, read from the pipes as they are. own: on the
    pipes the architect drew too. The program's own are put again when the pipes changed; one the architect put, moved, changed or
    locked stays and counts. None goes in a bedroom, a living room or under a wall: that is said. The ground is not dug and nothing
    is cut. One undo step; nothing to change: none. `doc.mep.water.generate` does it by itself for the pipes it lays."""
    found, made, gone = ms.follow(doc, t("mep.cmd.chambers"), p["own"])
    why = _nothing(doc, p["own"])
    words = t(why) if why and not made and not gone else t("mep.data.chambers_same") if not made and not gone else \
        t("mep.data.chambers", n=len(made), gone=len(gone), kept=len(found.stay))
    lines = _short([chamber_line(c) for c in ms.chambers(doc) if c.guid in made])
    return {"created": made, "removed": gone, "kept": found.stay, "settled": bool(made or gone), "words": words,
            "faults": [{"code": f.code, "at": [round(float(v), 3) for v in f.at]} for f in found.faults],
            "lines": lines + _plan_lines(found)}


@command("doc.mep.sewer.chamber", ("Medidas da caixa de visita", "The chamber's measures"), "mep",
         params={"element": {"type": "string"}, "side": {"type": "number", "minimum": SIDE[0], "maximum": SIDE[1]},
                 "deep": {"type": "number", "minimum": DEEP[0], "maximum": DEEP[1]}, "sealed": {"type": "boolean"}},
         required=("element",))
def _chamber(doc, p, context):
    """One inspection chamber given another inner side (m), depth (m, from its cover to its floor) or cover (sealed: for inside a
    building); its middle stays where it is. From then on it is the architect's: generating again leaves it. One undo step;
    nothing new: none. (0.742) The rainwater's chambers too."""
    guid = p["element"]
    if facts_of(doc, guid) is None:
        raise CommandError("precondition", t("mep.out.err.which"))
    changed = ms.set_data(doc, guid, {k: p[k] for k in ("side", "deep", "sealed") if p.get(k) is not None}, t("mep.cmd.chamber"))
    now = facts_of(doc, guid)
    return {"settled": changed, "data": doc.ifc.supply_data(guid), "fits": now.fits,
            "words": t("mep.data.chamber_set" if changed else "mep.data.chamber_same"), "lines": facts_lines(now)}


def facts_of(doc, guid):
    """The mep_sewer.Facts of a chamber, of the drains or (0.742) of the rainwater; None: it is neither."""
    from . import mep_rain_out
    return ms.facts(doc, guid) or mep_rain_out.facts(doc, guid)


def facts_lines(facts):
    """What a chamber has to be, by the pipes it takes; or that it is on none."""
    if facts.low is None:
        return [t("mep.rw.alone" if facts.system == "rain" else "mep.out.alone")]
    out = [t("mep.out.takes", n=facts.pipes, system=_system(facts.system).lower(), m=_n(facts.low, 2))]
    return out if facts.fits else out + [t("mep.out.too_small", side=_n(facts.side, 2), deep=_n(facts.deep, 2))]


def closing_lines():
    return [t("mep.out.traps"), t("mep.out.how"), t("mep.out.limits")]


def _data(net, found):
    return {"system": net["system"], "outlet": net["outlet"][0], "problems": [{"code": c, "elements": g} for c, g in found.problems],
            "missing": list(found.missing), "notes": [{"code": c, "elements": g} for c, g in found.notes],
            "stacks": [{"pipe": s.stack, "at": [round(v, 3) for v in s.at], "flow_lmin": round(s.flow, 1), "storeys": s.storeys,
                        "opens_z": s.open_z, "asked_z": s.asked, "why": s.why, "column_mm": s.column and math.ceil(s.column)} for s in found.tops],
            "chambers": [{"element": c.guid, "name": c.name, "side": c.side, "deep": c.deep, "state": c.state} for c in found.chambers],
            "ends_m": found.ends, "network_m": found.depth or None, "short_m": found.short, "cleanouts": found.cleanouts}


@command("doc.mep.sewer.state", ("Estado da saída dos esgotos", "State of the drains' way out"), "mep", read_only=True)
def _state(doc, p, context):
    """Each network of drains looked at beyond its diameters (DR 23/95): how high every stack opens to the air and how high it has
    to, by the roof, the terrace and the windows round it; whether it asks for a ventilation column and how wide; the inspection
    chambers, those missing, far apart or too small; how deep the drains leave and whether they get by their own weight to the
    network they go to; what the destination asks for; what nobody has said. Changes nothing, and nothing of it is a check by an
    engineer."""
    nets = [(net, ms.check(doc, net)) for net in drain_calc.networks(doc) if net["fixtures"]]
    if not nets:
        return {"networks": [], "words": t("mep.data.out_none"), "lines": []}
    lines, bad, open_ = [], 0, 0
    for net, found in nets:
        lines.append(t("mep.out.net", system=_system(net["system"]), n=len(net["fixtures"])))
        if net["why"]:
            lines.append("  " + t("mep.size.why." + net["why"]))
            bad += 1
            continue
        mine = net_lines(doc, net, found) + _short([chamber_line(c) for c in found.chambers])
        mine += [t("mep.size.bad." + code, n=len(guids), names=_names(doc, guids, 3)) for code, guids in found.problems]
        mine += [t("mep.size.note." + code, n=len(guids)) for code, guids in found.notes]
        if found.cleanouts:
            mine.append(t("mep.out.cleanouts", n=found.cleanouts, there=sum(        # (0.739: they are drawn)
                1 for e in doc.ifc.pipe_pieces() if e.is_a("IfcPipeFitting") and doc.ifc.piece_params(e.GlobalId)["pipe"] in net["pipes"])))
        if found.missing:
            mine.append(t("mep.size.pending", what=", ".join(t("mep.size.miss." + m) for m in found.missing)))
        lines += ["  " + line for line in mine]
        bad += bool(found.problems)
        open_ += bool(found.missing) and not found.problems
    lines += destination_lines(doc) + closing_lines() + [t("mep.size.approval")]
    return {"networks": [_data(net, found) for net, found in nets], "sewer": mep.settings(doc)["sewer"],
            "words": t("mep.data.out", nets=len(nets), bad=bad, open=open_, chambers=sum(len(f.chambers) for _n_, f in nets)),
            "lines": lines}

