"""(0.739) The networks' pieces in the one registry (docs/ARQSYNTH_AUTOMEP.md §7-O): `doc.mep.pieces.generate` (the fittings with what holds their
pipes, the valves, the stacks' cleanouts and cowls), `doc.mep.pieces.add` (one put by hand on a pipe) and `doc.mep.pieces.state`.
`doc.mep.made.clear` takes away what was put and `doc.mep.electric.lock` locks it, as the others."""

from ..core.mep import pieces as pc
from ..i18n import t
from . import mep_pieces as mp
from .commands import CommandError, command
from .mep_commands import LINES_MOST, _n, _names, _short

WHYS = ("general", "room", "fixture", "heater", "pump", "tank")
NOT_CHECKED = ("rule", "product", "pressure", "access")


def _what(p):
    return "all" if p["valves"] and p["cleanouts"] else "water" if p["valves"] else "drains" if p["cleanouts"] else "none"


def _counted(kinds):
    return ", ".join(t("mep.pc.n." + k + (".one" if kinds.count(k) == 1 else ""), n=kinds.count(k)) for k in pc.KINDS if k in kinds)


def _where(doc, d):
    """What a piece serves, in words: the fixtures, or the room."""
    if d.get("room"):
        info = next((i for g, i in _infos(doc).items() if g == d["room"]), None)
        if info is not None and info.get("name"):
            return info["name"]
    return _names(doc, d.get("serves") or [], 3)


def _infos(doc):
    from ..verify import reader
    return reader.read(doc).infos


def _note_lines(doc, plan):
    out, by = [], {}
    for code, d in plan.notes:
        by.setdefault(code, []).append(d)
    for code in ("net_no_entry", "net_ring", "no_general", "no_place", "no_room", "no_clean", "no_top", "high", "yours"):
        these = by.get(code)
        if not these:
            continue
        if code == "yours":
            out.append(t("mep.pc.note.yours", n=these[0]["n"]))
            continue
        names = "; ".join(dict.fromkeys(w for w in (_where(doc, d) for d in these) if w))
        out.append(t("mep.pc.note." + code, n=len(these), names=names, m=_n(max((d.get("m", 0.0) for d in these), default=0.0))))
    return out


def _why_lines(plan):
    """Why each valve: «Antes de cada autoclismo ou máquina: 4»."""
    out = []
    for why in WHYS:
        n = sum(1 for i in plan.items if i.data.get("w") == why)
        if n:
            out.append("  " + t("mep.pc.why." + why, n=n))
    return out


def _tail(plan):
    return ([t("mep.el.pending")] + ["  " + t("mep.pc.pending." + c) for c in NOT_CHECKED]) if plan.items else []


def _summary(doc, plan):
    lines = []
    if not plan.networks:
        lines.append(t("mep.pc.no_networks"))
    if plan.items:
        lines += [t("mep.pc.asks", what=_counted([i.kind for i in plan.items]))] + _why_lines(plan)
    lines += _note_lines(doc, plan)
    lines += [t("mep.md.kept_locked", n=len(plan.there.locked))] if plan.there.locked else []
    lines += [t("mep.md.kept_by_hand", n=len(plan.there.by_hand))] if plan.there.by_hand else []
    return {"count": {k: sum(1 for i in plan.items if i.kind == k) for k in pc.KINDS if any(i.kind == k for i in plan.items)},
            "notes": [dict(d, code=c) for c, d in plan.notes], "kept_locked": len(plan.there.locked), "kept_by_hand": len(plan.there.by_hand),
            "state": "conceptual", "lines": lines}


_PARAMS = {"sockets": {"type": "boolean", "default": True}, "valves": {"type": "boolean", "default": True}, "cleanouts": {"type": "boolean", "default": True}}


def _changes(doc, p, plan):
    """How many fittings get, or lose, their sockets."""
    now = doc.ifc.pieces_detailed()
    return sum(1 for e in doc.ifc.file.by_type("IfcFlowFitting") if doc.ifc.kind_of(e.GlobalId) == "fitting") if now is not bool(p["sockets"]) else 0


def _preview(doc, p):
    plan = mp.plan(doc, what=_what(p))
    out, fittings = _summary(doc, plan), _changes(doc, p, plan)
    new, gone = len(plan.items) - len(plan.same), len(plan.there.free) - len(plan.same)
    if fittings:
        out["lines"].insert(0, t("mep.pc.would_sockets" if p["sockets"] else "mep.pc.would_plain", n=fittings))
    out["lines"] += _tail(plan)
    return dict(out, would_change=bool(fittings or new or gone),
                words=t("mep.data.pc_same") if not (fittings or new or gone) else t("mep.data.pc_would", n=new, gone=gone, fittings=fittings))


@command("doc.mep.pieces.generate", ("Detalhar as peças das redes", "Detail the networks' pieces"), "mep", preview=_preview, params=_PARAMS)
def _generate(doc, p, context):
    """The networks' pieces as real ones. sockets: every bend, tee, wye and reducer — of pipes, ducts and conduits — with what holds the pipes
    that come to it (a socket with its ring, a pressed sleeve, a soldered cup, a flange), by their material; false: plain. valves: on the water,
    where it comes in, at each room's entry, before cisterns, washing machines, heaters, tanks and pumps — with a check and a safety valve at a
    storage heater. cleanouts: on the stacks, with a cowl on their open tops. What is said false and the program had put is taken away.

    They stand on the pipes and follow them; the networks, their sizes and calculations do not change. One undo step. Run again, only what
    changed is made; what the architect moved, changed or locked stays, and what he deleted does not come back. The shapes are the drawing's,
    of no maker, and the rule for the places is the program's: the result says what is still to be checked."""
    plan = mp.plan(doc, what=_what(p))
    fresh, gone, fittings = mp.apply(doc, plan, t("mep.cmd.pieces"), sockets=bool(p["sockets"]))
    out = _summary(doc, plan)
    if fittings:
        out["lines"].insert(0, t("mep.pc.sockets" if p["sockets"] else "mep.pc.plain", n=fittings))
    out["lines"] += _tail(plan)
    changed = bool(fresh or gone or fittings)
    out.update(created=fresh, removed=gone, fittings=fittings, kept=len(plan.same), settled=changed,
               words=t("mep.data.pc", n=len(fresh), gone=len(gone), fittings=fittings) if changed else t("mep.data.pc_same"))
    return out


@command("doc.mep.pieces.add", ("Pôr uma peça num tubo", "Put a piece on a pipe"), "mep", required=("kind",), params={
    "pipe": {"type": "array", "items": {"type": "string"}, "default": []}, "element": {"type": "string", "default": ""}, "kind": {"type": "string", "enum": list(pc.KINDS)},
    "on": {"type": "number", "minimum": 0.0, "default": 0.0}, "selected": {"type": "boolean", "default": False}})
def _add(doc, p, context):
    """A piece put on a pipe: shutoff | room_valve | check | safety | meter (water), cleanout | cowl (drains). pipe: [its GlobalId] — several: one
    on each —, or element; on: metres from its start (0: half way). It is the architect's: the automation goes by it and never takes it away."""
    ifc, pipes = doc.ifc, []
    for g in dict.fromkeys([*p["pipe"], p["element"]]):
        if ifc.by_guid(g) is not None and ifc.kind_of(g) == "pipe":
            pipes.append(g)
    if not pipes:
        raise CommandError("nothing", t("mep.pc.err.pipe"))
    for g in pipes:
        key = ifc.system_of(g)
        if key is not None and p["kind"] not in mp.for_system(key):
            raise CommandError("invalid_params", t("mep.pc.err.system", piece=t("mep.pc.kind." + p["kind"]), system=mp.system_name(key)))
    made = [mp.add(doc, p["kind"], g, t("mep.cmd.piece_add"), on=p["on"] or None) for g in pipes]
    return {"created": made, "settled": True, "words": t("mep.data.pc_added", what=_counted([p["kind"]] * len(made))), "lines": []}


def fault_words(doc, code, guids):
    return t("mep.pc.fault." + code, n=len(guids), names=_names(doc, guids, 4))


@command("doc.mep.pieces.state", ("Peças das redes", "The networks' pieces"), "mep", read_only=True)
def _state(doc, p, context):
    """The networks' pieces as they are, whoever put them: how many bends, tees, wyes and reducers of each size; the valves and the other
    pieces; and what is missing — a fixture that cannot be shut off, a storage heater with no safety valve, a stack with no cleanout, a piece off
    its pipe. Changes nothing."""
    r = mp.report(doc)
    lines = []
    for row in r.fittings:
        lines.append("  {}: {} {} — {}".format(row["system_name"], row["count"], row["piece"].lower(), row["dn"]))
    lines = ([t("mep.pc.fittings", n=sum(row["count"] for row in r.fittings))] + _short(lines, 3 * LINES_MOST)) if lines else []
    if r.pieces:
        lines.append(t("mep.pc.there", what=_counted([x["kind"] for x in r.pieces])))
        lines += _short(["  " + x["name"] + (": " + t("mep.pc.closes", names=_names(doc, x["closes"], 4)) if x["closes"] else "") for x in r.pieces], 3 * LINES_MOST)
    lines += [fault_words(doc, code, guids) for code, guids in r.faults]
    if r.pieces:
        lines += [t("mep.el.pending")] + ["  " + t("mep.pc.pending." + c) for c in NOT_CHECKED]
    n = sum(row["count"] for row in r.fittings)
    return {"fittings": r.fittings, "pieces": r.pieces, "faults": [{"code": c, "elements": g} for c, g in r.faults], "detailed": r.detailed,
            "not_checked": list(NOT_CHECKED), "state": "conceptual", "lines": lines,
            "words": t("mep.data.pc_state", fittings=n, n=len(r.pieces), problems=len(r.faults)) if n or r.pieces else t("mep.data.pc_state_none")}
