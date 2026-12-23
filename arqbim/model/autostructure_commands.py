"""(0.691) AutoStructure's commands in the one registry (docs/ARQSYNTH_AUTOSTRUCTURE.md §7), run by the automation
engine as any other: `doc.structure.strategy` (the project's intent, building context, span and sections),
`doc.structure.analyse` (what the generator reads of the architecture — it changes nothing), `doc.structure.zone`
(rooms closed or opened to columns), `doc.structure.generate` (columns and beams of every storey, made or made
again), `doc.structure.check` (whether what is there is what would be generated now, and what does not fit),
`doc.structure.continuity` (every column of the project: what is under it), `doc.structure.lock` and
`doc.structure.clear`. The generator is core/autostructure; the project's side model/autostructure.py.

None asks anything, opens a window, writes a file or calls anything outside the program. None sizes or verifies a
member: what they make is a conceptual proposal, and says so."""

from ..core.autostructure import layout as lay
from ..core.autostructure import strategy as st
from ..i18n import lang, t
from . import autostructure as au
from .commands import CommandError, command

_GUIDS = {"type": "array", "items": {"type": "string", "maxLength": 40}, "maxItems": 500}
_KEY = {"type": "string", "maxLength": 60}
_STRATEGY = {"intent": {"type": "string", "enum": [""] + list(st.INTENTS)},
             "context": {"type": "string", "enum": [""] + list(st.CONTEXTS)},
             "span": {"type": "number", "minimum": 0.0, "maximum": st.SPAN_MOST},
             "column": _KEY, "beam": _KEY, "slab": _KEY,
             "slabs": {"type": "string", "enum": [""] + list(st.SLABS)}}
ISSUES_MOST = 60
ALWAYS = ("soil", "regulation", "loads")        # what no project has said to AutoStructure yet (docs §8)


def _name(pair):
    return pair[0 if lang() == "pt" else 1] or pair[0]


def _spec_name(spec):
    return spec.name_pt if lang() == "pt" else spec.name_en


def _asked(doc, p):
    """The project's settings with what a command was given over them — checked."""
    found = au.settings(doc)
    values = {}
    if p.get("intent"):
        values["intent"] = p["intent"]
    if p.get("context"):
        values["context"] = p["context"]
    if p.get("span") is not None:
        span = float(p["span"])
        if span and not st.SPAN_LEAST <= span <= st.SPAN_MOST:
            raise CommandError("invalid_params", t("struct.bad_span", least=st.SPAN_LEAST, most=st.SPAN_MOST))
        values["span"] = span
    for key, kind in (("column", "column"), ("beam", "beam")):
        if p.get(key):
            if au.spec_of(p[key], kind) is None:
                raise CommandError("invalid_params", t("struct.bad_type", type=p[key]))
            values[key] = p[key]
    if p.get("slab"):                                   # (0.693)
        if au.slab_spec_of(p["slab"]) is None:
            raise CommandError("invalid_params", t("struct.bad_type", type=p["slab"]))
        values["slab"] = p["slab"]
    if p.get("slabs"):
        values["slabs"] = p["slabs"]
    return dict(found, **values), values


def _strategy_data(found):
    strategy = au.strategy_of(found)
    column = au.spec_of(strategy.column, "column") or au.spec_of(st.COLUMN, "column")
    beam = au.spec_of(strategy.beam, "beam") or au.spec_of(st.BEAM, "beam")
    intent, context = st.INTENTS[strategy.intent], st.CONTEXTS[strategy.context]
    state = found.get("state") or ""
    slab = au.slab_spec_of(found.get("slab")) or au.slab_spec_of(st.SLAB)
    mode = found.get("slabs") if found.get("slabs") in st.SLABS else st.SLABS[0]
    slab_name = _spec_name(slab) if slab is not None else ""
    return {"intent": strategy.intent, "intent_name": _name(intent.names), "context": strategy.context,
            "context_name": _name(context.names), "span": strategy.span,
            "column": column.key, "column_name": _spec_name(column), "beam": beam.key, "beam_name": _spec_name(beam),
            "slab": slab.key if slab is not None else "", "slab_name": slab_name, "slabs": mode,
            "slabs_name": t("struct.slabs." + mode),
            "notes": [t("struct.note." + code, span=strategy.span, intent_span=intent.span,
                        cap=context.cap or 0.0, slab=slab_name)
                      for code in ("phase",) + (("slabs",) if mode != "none" else ()) + strategy.notes],
            "needs": [t("struct.need." + code) for code in ALWAYS + strategy.needs],
            "state": state, "state_name": t("struct.state." + (state or "none"))}


def _n(value, digits=2):
    """A number as it is written in the language (0.692: 6,00 m, not 6.0 m)."""
    text = "{:.{}f}".format(float(value), digits)
    return text.replace(".", ",") if lang() == "pt" else text


def _issue(read, conflict):
    storey = read.storeys[conflict.storey].name if conflict.storey < len(read.storeys) else "?"
    x, y = conflict.xy or (0.0, 0.0)
    code = conflict.code
    if code in ("planted", "transfer"):
        code = code + "_" + conflict.data.get("under", lay.CLEAR)
    data = dict(conflict.data)
    for key in ("column", "thickness"):
        if key in data:
            data[key] = _n(float(data[key]) * 100.0, 1)
    for key in ("span", "limit", "distance", "area", "length"):
        if key in data:
            data[key] = _n(data[key])
    under = read.storeys[data["storey_under"]].name if "storey_under" in data else ""
    return {"code": conflict.code, "level": conflict.level, "storey": read.keys[conflict.storey],
            "storey_name": storey, "x": round(float(x), 3), "y": round(float(y), 3), "data": conflict.data,
            "text": t("struct.issue." + code, storey=storey, x=_n(x), y=_n(y),
                      under=under, **{k: v for k, v in data.items() if k not in ("under", "storey_under")})}


def _tank_issues(doc):
    """(0.730) The water tanks that stand on the building (model/mep_supply.loads): what each weighs, for whoever sizes it."""
    if not any(getattr(o, "is_bim", False) and o.ifc_class == "IfcTank" for o in doc.objects.values()):
        return []
    from .mep_supply import loads
    return [{"code": "tank", "level": "warning", "element": guid, "data": {"kn": round(weight, 2), "kn_m2": round(load, 2)},
             "text": t("mep.supply.for_structure", name=name, where=t("mep.supply.at." + where), kn=_n(weight, 1), load=_n(load, 1))}
            for guid, name, _litres, weight, load, where in loads(doc) if where != "ground"]


def _summary(doc, found, made=((), (), (), ())):
    layout, read = found.layout, found.read
    issues = _tank_issues(doc) + [_issue(read, c) for c in layout.conflicts]
    counts = {level: sum(1 for i in issues if i["level"] == level) for level in ("error", "warning", "note")}
    storeys = []
    for k, storey in enumerate(read.storeys):
        bays = [b for b in layout.bays if b.storey == k]
        storeys.append({"storey": storey.key, "name": storey.name,
                        "columns": sum(1 for c in layout.columns if c.storey == k),
                        "beams": sum(1 for b in layout.beams if b.storey == k),
                        "slabs": sum(1 for s, _a in found.slab_areas if s == k),
                        "slab_area": round(sum(a for s, a in found.slab_areas if s == k), 2),
                        "openings": sum(1 for s, _key in found.slab_voids if s == k),
                        "lines": len(layout.lines.get(k, ())),
                        "inner_lines": sum(1 for _w, why in layout.lines.get(k, ()) if why == "bay"),
                        "bays": len(bays), "widest": max((b.span for b in bays), default=0.0)})
    standing = {why: sum(1 for s in read.standing if s.why == why) for why in ("existing", "locked", "by_hand")}
    columns, beams, removed, slabs = made
    voids = {v.key: v for v in read.voids}
    openings = [{"storey": read.storeys[s].key, "storey_name": read.storeys[s].name, "element": key,
                 "kind": voids[key].kind, "name": voids[key].name}
                for s, key in sorted(found.slab_voids) if key in voids]
    return {"created": list(columns) + list(beams) + list(slabs), "removed": list(removed),
            "columns": len(layout.columns), "beams": len(layout.beams),
            "slabs": len(found.slab_areas), "slab_area": round(sum(a for _s, a in found.slab_areas), 2),
            "slabs_standing": found.slabs_standing, "openings": openings,
            "made_columns": len(found.columns), "made_beams": len(found.beams), "made_slabs": len(found.slabs),
            "taken": len(found.remove),
            "kept": len(found.kept) + found.kept_beams + found.kept_slabs, "standing": standing,
            "stacks": layout.stacks, "continuous": layout.continuous, "transfers": layout.transfers,
            "storeys": storeys,
            "issues": issues[:ISSUES_MOST], "more": max(0, len(issues) - ISSUES_MOST),
            "errors": counts["error"], "warnings": counts["warning"], "notes": counts["note"],
            "unread": read.unread}


def _plan(doc, p):
    found, values = _asked(doc, p)
    planned = au.plan(doc, found)
    if not planned.read.storeys:
        raise CommandError("precondition", t("struct.no_walls"))
    return found, values, planned


# ---------------------------------------------------------------- strategy

@command("doc.structure.strategy", ("Configurar a estratégia estrutural", "Set the structural strategy"),
         "structure", params=dict(_STRATEGY))
def _strategy(doc, p, context):
    """The project's structural strategy, kept in it: intent (what is wanted of the structure — it sets the span
    between supports and how much a column standing free in a room counts against a place), context (where it is
    built: under limited control of quality the span is kept shorter and the missing tests are said — no safety
    factor is changed), span (m, by hand over both; 0: the intent's), column and beam (types of the catalogue or of
    the project the layout is drawn with: not a design), slab (0.693: the slabs' type — its thickness is the
    type's) and slabs (which are made: "all", "floors" — not the roof's —, "none"). What is not given stays. One
    undo step; nothing changes: none. Nothing is generated."""
    found, values = _asked(doc, p)
    changed = au.set_settings(doc, values, t("struct.cmd_strategy")) if values else False
    return dict(_strategy_data(au.settings(doc)), changed_strategy=changed)


# ---------------------------------------------------------------- analysis

@command("doc.structure.analyse", ("Analisar a arquitetura", "Analyse the architecture"), "structure",
         read_only=True, params=dict(_STRATEGY))
def _analyse(doc, p, context):
    """What the generator reads of the architecture, every storey together — it changes nothing: the storeys and
    their heights; the straight walls (external, inner, loose ones that close nothing; the curved and the low ones
    are not read); where columns are wanted (the junctions of walls), where they may not stand (doors and windows,
    ways through, stairs, garages, the rooms the architect closed) and what is there and stays (the architect's
    columns, the locked ones); the support lines and the bays of slab with their shorter span; (0.694) the stairs
    and the elevators that go through the slab over each storey; the data that is missing before anything can be
    called verified."""
    found, _values, planned = _plan(doc, p)
    layout, read = planned.layout, planned.read
    storeys = []
    for k, storey in enumerate(read.storeys):
        fact = layout.facts[k]
        bays = [b for b in layout.bays if b.storey == k]
        storeys.append({"storey": storey.key, "name": storey.name, "level": round(storey.level, 3),
                        "height": round(storey.height, 3), "walls": fact["walls"], "external": fact["external"],
                        "inner": fact["walls"] - fact["external"] - fact["loose"], "loose": fact["loose"],
                        "unread": fact["unread"], "places": fact["nodes"], "openings": fact["openings"],
                        "rooms": fact["rooms"], "clear": fact["clear"], "contour": fact["contour"],
                        "lines": fact["lines"], "bays": len(bays),
                        "widest": max((b.span for b in bays), default=0.0),
                        "over": sum(1 for b in bays if b.over),
                        "slab_area": round(sum(s.area for s in layout.slabs if s.storey == k), 2),
                        "through": list(fact.get("through") or ())})
    return {"storeys": storeys, "strategy": _strategy_data(found),
            "standing": {why: sum(1 for s in read.standing if s.why == why)
                         for why in ("existing", "locked", "by_hand")},
            "made": sum(1 for m in read.made), "unread": read.unread}


# ---------------------------------------------------------------- zones

@command("doc.structure.zone", ("Definir zonas estruturais", "Set structural zones"), "structure",
         params={"rooms": _GUIDS, "selected": {"type": "boolean"},
                 "kind": {"type": "string", "enum": ["forbidden", "allowed", "auto"], "default": "forbidden"}})
def _zone(doc, p, context):
    """Rooms closed to columns standing free in them (forbidden: no column of a storey above comes down into
    them), opened to them (allowed: over what their use says — a hall where a column is accepted), or back to what
    their use says (auto: ways through, entrances, stairs and garages are kept clear; the others take a column,
    said). Columns inside the walls round a room are not a matter of its zone. One undo step. Nothing is
    generated: run `doc.structure.generate` after."""
    rooms = [g for g in p.get("rooms") or () if doc.ifc.by_guid(g) is not None
             and doc.ifc.by_guid(g).is_a("IfcSpace")]
    if not rooms:
        raise CommandError("precondition", t("struct.need_room"))
    kind = "" if p["kind"] == "auto" else p["kind"]
    changed = au.set_zone(doc, rooms, kind, t("struct.cmd_zone"))
    names = [(doc.ifc.space_info(g) or {}).get("name") or "?" for g in rooms]
    return {"changed": changed, "kind": p["kind"], "rooms": len(rooms), "names": names}


# ---------------------------------------------------------------- generate

def _preview(doc, p):
    _found, _values, planned = _plan(doc, p)
    return dict(_summary(doc, planned), would_change=not planned.idle, strategy=_strategy_data(_found))


@command("doc.structure.generate", ("Gerar a estrutura automática", "Generate the structure"), "structure",
         preview=_preview, params=dict(_STRATEGY))
def _generate(doc, p, context):
    """The columns and the beams of a framed structure, for every storey together, from the walls: the external
    walls and the inner walls needed to keep the slabs' bays under the span are the support lines; a column at
    each end of a line and as few more as keep the beams under the span, at the walls' junctions first, never in a
    door or a window; a column chosen on a storey goes down through every storey under it — where it would stand
    free in a room that is said; where it may not stand (a door or a window, a way through, a closed room) it
    stops and starts on a transfer beam of the storey under it — the line's own beam over the door, or a beam
    from wall to wall with a column at each end —, said as a warning: a transfer beam is the engineer's to design
    (no beam can be proposed: an error); a beam between the columns next to each other along each line; (0.693)
    a slab over each storey, on its footprint out to the outer face of the façades' beams, its top at the level
    of the storey above (the roof's at the top of the highest one), of the type asked — where a slab of the
    architect's is there already, his stands; (0.694) it is opened where a stair of the project reaches it and
    where an elevator's shaft goes through it; the ground floor's own slab is not made. Columns,
    beams and slabs are the
    project's own (IFC, tied, in the drawings, read by the analysis). No wall, door, window or room is changed.

    intent, context, span, column, beam: over the project's strategy, and kept in it. One undo step. Run again
    it is made again without doubling: what is the same stays the element it is, what the architect placed,
    moved, gave another section or locked stays and the layout goes round it. The result is a conceptual proposal:
    nothing is sized, nothing verified. With preview: what would be made, nothing made."""
    found, values, planned = _plan(doc, p)
    made = au.apply(doc, planned, values, t("struct.cmd_generate"))
    return dict(_summary(doc, planned, made), strategy=_strategy_data(au.settings(doc)))


# ---------------------------------------------------------------- check

def _continuity_rows(doc):
    found, count = au.continuity(doc)
    rows = []
    for f in found:
        name = getattr(doc.get(f.key), "name", "") or "?"
        beam = getattr(doc.get(f.data.get("beam")), "name", "") or "?" if f.data.get("beam") else ""
        rows.append({"element": f.key, "name": name, "code": f.code, "level": f.level,
                     "text": t("struct.continuity." + f.code, name=name, beam=beam,
                               span=_n(f.data.get("span", 0.0)),
                               cm="{:.0f}".format(f.data.get("distance", 0.0) * 100.0))})
    return rows, count


@command("doc.structure.check", ("Verificar conflitos da estrutura", "Check the structure's conflicts"),
         "structure", read_only=True,
         params={"fail_on": {"type": "string", "enum": ["none", "error", "stale"], "default": "none"}})
def _check(doc, p, context):
    """The structure AutoStructure made set against the architecture as it is now — it changes nothing: up to date
    or not (a wall moved, a door placed, a storey added: what would be made and taken away), and what does not
    fit: a column that cannot go down, one standing free in a room, one in a door or a window, a beam or a bay of
    slab over the span, columns too near each other or wider than their wall. Geometry only: no member is sized
    or verified here. fail_on "error": the command fails when there is an error; "stale": when the structure is
    not up to date."""
    found = au.settings(doc)
    planned = au.plan(doc, found)
    if not planned.read.storeys:
        raise CommandError("precondition", t("struct.no_walls"))
    made = planned.read.made
    state = "none" if not made else ("current" if planned.idle else "stale")
    out = dict(_summary(doc, planned), state_of_model=state, strategy=_strategy_data(found),
               made={"columns": sum(1 for m in made if m.kind == "column"),
                     "beams": sum(1 for m in made if m.kind == "beam"),
                     "slabs": sum(1 for m in made if m.kind == "slab"),
                     "locked": sum(1 for m in made if m.locked),
                     "by_hand": sum(1 for m in made if m.by_hand)})
    out.pop("created"), out.pop("removed")
    if p["fail_on"] == "error" and out["errors"]:
        raise CommandError("check_failed", t("struct.check_failed", n=out["errors"]))
    if p["fail_on"] == "stale" and state == "stale":
        raise CommandError("check_failed", t("struct.check_stale"))
    return out


@command("doc.structure.continuity", ("Verificar a continuidade vertical", "Check vertical continuity"),
         "structure", read_only=True,
         params={"fail_on": {"type": "string", "enum": ["none", "error"], "default": "none"}})
def _continuity(doc, p, context):
    """Every column of the project — whoever made it — that does not start at the lowest level: what is under it.
    A column in place under it, or a wall marked load-bearing: nothing to say; a column under it out of place:
    how far (a warning); a beam: it starts on a transfer beam (a warning: the engineer's to design); nothing: an
    error — it needs a transfer beam, or a column under it. It changes nothing and sizes nothing. fail_on
    "error": the command fails when a column has nothing under it."""
    rows, count = _continuity_rows(doc)
    planted = sum(1 for r in rows if r["code"] == "planted")
    if p["fail_on"] == "error" and planted:
        raise CommandError("check_failed", t("struct.check_failed", n=planted))
    return {"columns": count, "issues": rows[:ISSUES_MOST], "planted": planted,
            "offset": sum(1 for r in rows if r["code"] == "offset"),
            "on_beam": sum(1 for r in rows if r["code"] == "on_beam")}


# ---------------------------------------------------------------- lock, clear

@command("doc.structure.lock", ("Trancar a estrutura", "Lock structure"), "structure",
         params={"elements": _GUIDS, "locked": {"type": "boolean", "default": True},
                 "selected": {"type": "boolean"}})
def _lock(doc, p, context):
    """Columns, beams and (0.693) slabs AutoStructure made locked as they are (locked false: unlocked): generating
    again leaves them and goes round them, `doc.structure.clear` leaves them. One the architect placed or moved
    needs no lock: it is never touched — said, not changed. One undo step; nothing to change: none."""
    on = bool(p["locked"])
    ours, by_hand, other = [], 0, 0
    for guid in dict.fromkeys(p.get("elements") or ()):
        e = doc.ifc.by_guid(guid)
        if e is None or not (e.is_a("IfcColumn") or e.is_a("IfcBeam") or e.is_a("IfcSlab")):
            other += 1
        elif au.stamp_of(doc.ifc, e) is None:
            by_hand += 1
        else:
            ours.append(guid)
    if not ours and not by_hand:
        raise CommandError("precondition", t("struct.lock.need" if on else "struct.lock.need_unlock"))
    changed = au.set_locked(doc, ours, on, t("struct.cmd_lock" if on else "struct.cmd_unlock"))
    return {"changed": changed, "locked": on, "elements": len(ours), "already": len(ours) - len(changed),
            "by_hand": by_hand, "other": other}


@command("doc.structure.clear", ("Tirar a estrutura automática", "Remove the automatic structure"), "structure",
         params={"everything": {"type": "boolean", "default": False}})
def _clear(doc, p, context):
    """The columns, beams and slabs AutoStructure made, taken away. Those the architect locked or changed by hand stay
    (everything true: those too). The architect's own are never touched. One undo step; nothing to take: none."""
    removed, locked, by_hand = au.clear(doc, t("struct.cmd_clear"), bool(p["everything"]))
    return {"removed": removed, "objects": len(removed), "kept_locked": locked, "kept_changed": by_hand}
