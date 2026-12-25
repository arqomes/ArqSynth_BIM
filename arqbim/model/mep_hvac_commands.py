"""(0.734) AutoMEP's air conditioning in the one registry (docs/ARQSYNTH_AUTOMEP.md §7-K): `doc.mep.hvac.loads` (how much each room has
to be cooled and warmed by), `doc.mep.hvac.generate` (a unit to each room for its load, its outdoor one, an extractor to each bathroom with
no window; (0.754) their pipes and ducts, §7-Y) and `doc.mep.hvac.state`. `doc.mep.made.clear` takes them away and `doc.mep.electric.lock` locks them, as the others."""

from ..core.mep import electrical as el
from ..core.mep import hvac as hv
from ..core.mep import hvac_lines as hl
from ..core.mep import loads as ld
from ..i18n import t
from . import mep
from . import mep_hvac as mh
from . import mep_loads as ml
from .commands import CommandError, command
from .mep_commands import LINES_MOST, _n, _names, _short
from .mep_electric_commands import _rooms_words, _twin_lines, _where

NOTES = ("central", "low", "no_place", "no_outside", "no_ceiling")
FAULTS = ("short", "alone", "widow", "long", "unfed", "no_size", "dry")
NOT_CHECKED = ("product", "lines", "drain", "air", "holes", "noise", "structure")
REASONS = {hl.PAIR: ("no_way", "no_wall", "no_room"), hl.DRAIN: ("no_way", "no_room"), hl.DUCT: ("no_way", "low_void", "no_room")}
WANTING = ("summer", "latitude", "u_wall", "u_roof", "u_floor", "u_glass", "g")


def _kw(watts):
    return "{} kW".format(_n(ml.math_round(watts) / 1000.0, 2))


# ---------------------------------------------------------------- the loads

def load_words(row):
    """[words] of a room's load: its cooling with what it is made of; its heating, when it is worked out."""
    if row.cool.missing:
        cool = t("mep.hv.load.no_cool")
    else:
        parts = ", ".join("{} {}".format(t("mep.hv.part." + k), _n(w / 1000.0, 2)) for k, w in mh.parts_of(row.cool))
        cool = t("mep.hv.load.cool", kw=_kw(row.cool.watts), each=_n(row.cool.watts / max(row.made.area, 0.1), 0), hour=row.cool.hour,
                 month=t("mep.hv.month.{}".format(row.cool.month)), parts=parts)
    return [cool] + ([] if row.heat.missing else [t("mep.hv.load.heat", kw=_kw(row.heat.watts))])


def _load_line(read, row):
    return "  {}: {}".format(_where(read, row.room), "; ".join(load_words(row)))


def _size_words(u):
    return "{} kW".format(_n(u.size)) if u.size else t("mep.hv.size_later" if u.made else "mep.hv.size_unsaid")


def unit_words(u, row=None):
    """A unit by its name, with its class against what its room asks for, or its flow."""
    if u.kind == mh.EXTRACTOR:
        return t("mep.hv.is.one", name=u.name, size="{} m³/h".format(_n(u.flow, 0))) if u.flow else u.name
    size = _size_words(u)
    asked = mh.asks(row) if row is not None else None
    return t("mep.hv.is.one", name=u.name, size=size) + (t("mep.hv.asks", kw=_kw(asked)) if asked is not None else "")


def _missing_lines(doc, rows, codes=WANTING):
    """What is wanting for the loads, by what it is."""
    out = []
    for code in codes:
        these = [(row.room, guid) for row in rows for c, guid in row.cool.missing if c == code]
        if not these:
            continue
        if code in ("summer", "latitude"):
            out.append(t("mep.hv.miss." + code))
            continue
        named = list(dict.fromkeys(g for _r, g in these if g))
        if named:
            out.append(t("mep.hv.miss." + code, names=_names(doc, named)))
        bare = list(dict.fromkeys(r.name for r, g in these if not g))
        if bare:
            out.append(t("mep.hv.miss.{}.none".format("u_roof" if code == "u_roof" else "u_other"), names=", ".join(bare[:6])))
    return out


def _method_lines(doc, read, rows):
    """What the loads were worked out from, how, and what they leave out."""
    climate, shut = ml.climate_of(doc), mep.settings(doc)["shades"] == "shut"
    out = []
    if climate.summer is not None and climate.latitude is not None:
        out.append(t("mep.hv.from.summer", out=_n(climate.summer, 0), inside=_n(ld.INSIDE_SUMMER, 0), lat=_n(climate.latitude, 1)))
        out.append(t("mep.hv.from.humidity", h=_n(climate.humidity, 0)) if climate.humidity else t("mep.hv.miss.humidity"))
        shaded = ml.read(doc, shut, read).shaded
        out.append(t("mep.hv.from.shades." + ("shut" if shut and shaded else "none" if shut else "open"), n=shaded))
    if climate.winter is not None:
        out.append(t("mep.hv.from.winter", out=_n(climate.winter, 0), inside=_n(ld.INSIDE_WINTER, 0)))
    else:
        out.append(t("mep.hv.miss.winter"))
    heat = [row for row in rows if row.heat.missing and climate.winter is not None and not row.cool.missing]
    if heat:                                                # (a floor on the ground is asked for the winter only)
        out.append(t("mep.hv.miss.heat", names=_rooms_words(read, [row.room for row in heat])))
    if ml.read(doc, shut, read).opaque > 0:
        out.append(t("mep.hv.from.doors", n=ml.read(doc, shut, read).opaque))
    return out + [t("mep.hv.method"), t("mep.hv.limits")]


def _unknown(read):
    return [r for r in read.rooms if r.use == "outro" and not el.left_alone(r)]


def _row_data(row):
    return {"room": row.room.id, "name": row.room.name, "storey": row.room.storey, "area": round(row.made.area, 2),
            "volume": round(row.made.area * row.made.height, 2), "people": ld.people_of(row.made),
            "cooling": None if row.cool.missing else round(row.cool.watts), "month": row.cool.month or None, "hour": row.cool.hour or None,
            "parts": {k: round(v) for k, v in row.cool.parts.items()}, "heating": None if row.heat.missing else round(row.heat.watts),
            "missing": [list(m) for m in dict.fromkeys(row.cool.missing + row.heat.missing)]}


@command("doc.mep.hvac.loads", ("Cargas térmicas", "Heat loads"), "mep", read_only=True)
def _loads(doc, p, context):
    """How much each room people stay in has to be cooled by, on the hottest hour of a design day, and warmed by on a cold one: by its
    windows (area, U, solar factor, the way they face, what shades them), its walls, roof and floor with their U, its people, its lights and
    equipment and its new air — never by its floor alone. The outside temperatures (doc.mep.configure: summer_out, winter_out, humidity_out)
    and the site's latitude are asked for: without them, or without an element's U, there is no load and the result says what is missing.

    An estimate for the concept, in steady state; the result says how it was worked out and what it leaves out. Changes nothing."""
    from . import mep_electric as me
    read = me.read(doc, None)
    if not read.rooms:
        raise CommandError("precondition", t("mep.el.no_rooms"))
    rows = ml.rows(doc, mep.settings(doc)["shades"] == "shut", read)
    done, warm = [r for r in rows if not r.cool.missing], [r for r in rows if not r.heat.missing]
    lines = _missing_lines(doc, rows) + (_short([_load_line(read, r) for r in rows], 3 * LINES_MOST) if done or warm else [])
    unknown = _unknown(read)
    if unknown:
        lines.append(t("mep.hv.no_use", names=_rooms_words(read, unknown)))
    lines += _method_lines(doc, read, rows) if rows else []
    cool, heat = sum(r.cool.watts for r in done), sum(r.heat.watts for r in warm)
    words = t("mep.data.hv_no_rooms") if not rows else t("mep.data.hv_no_loads", n=len(rows)) if not done else \
        t("mep.data.hv_loads" if warm else "mep.data.hv_loads_cool", n=len(done), of=len(rows), cool=_n(cool / 1000.0), heat=_n(heat / 1000.0))
    return {"rooms": [_row_data(r) for r in rows], "cooling": round(cool), "heating": round(heat), "state": "estimated" if done else "pending",
            "missing": sorted({c for r in rows for c, _g in r.cool.missing}), "words": words, "lines": lines}


# ---------------------------------------------------------------- the units

def _unit_lines(plan):
    """What each room gets."""
    read, units, out = plan.read, plan.layout.units, []
    rooms, axis = {r.id: r for r in read.rooms}, el.axis_of(read.rooms)
    for room in read.rooms:
        mine = [(k, u) for k, u in enumerate(units) if u.room == room.id and u.kind == mh.INDOOR]
        if not mine:
            continue
        _k, u = mine[0]
        size = "{} kW".format(_n(u.size)) if u.size else t("mep.hv.size_later")
        words = ("{} × ".format(len(mine)) if len(mine) > 1 else "") + size
        if u.size:
            words += t("mep.hv.asks", kw=_kw(u.load * len(mine)))
        if u.mate is not None:
            line = max(_length(plan, k, axis) for k, u in mine if u.mate is not None)
            on = {units[u.mate].roof for _k, u in mine if u.mate is not None}
            words += t("mep.hv.with." + ("both" if len(on) > 1 else "roof" if True in on else "ground") + (".many" if len(mine) > 1 else ""), m=_n(line, 0))
        out.append("  {}: {}".format(_where(read, room), words))
    out = _short(out, 2 * LINES_MOST)
    aired = [u for u in units if u.kind == mh.EXTRACTOR]
    if aired:
        out.append(t("mep.hv.extract", names=", ".join("{} {} m³/h".format(_where(read, rooms[u.room]), _n(u.flow, 0)) for u in aired[:8])
                     + (" " + t("mep.more", n=len(aired) - 8) if len(aired) > 8 else "")))
    return out


def _length(plan, k, axis):
    """m of pipe of a unit of the plan to its outdoor one: as it is drawn, else what is expected of it."""
    drawn = next((line.length for line in plan.lines.lines if line.kind == hl.PAIR and line.unit == k), None)
    units, items = plan.layout.units, plan.items
    mate = units[k].mate
    return drawn if drawn is not None else hv.line_length(units[k].at, units[mate].at, items[mate].at[2] - items[k].at[2], axis)


def _line_lines(doc, plan):
    """(0.754) The pipes and ducts drawn, what they go through, and those that are not, with why."""
    if not plan.options["lines"]:
        return []
    out, found = [], plan.lines
    of = {kind: [line for line in found.lines if line.kind == kind] for kind in hl.KINDS}
    if of[hl.PAIR]:
        out.append(t("mep.hv.ln.pair", n=len(of[hl.PAIR]), m=_n(sum(x.length for x in of[hl.PAIR])), most=_n(max(x.length for x in of[hl.PAIR]))))
    if of[hl.DRAIN]:
        out.append(t("mep.hv.ln.drain", n=len(of[hl.DRAIN]), slope=_n(100.0 * hl.SLOPE, 0)))
    if of[hl.DUCT]:
        out.append(t("mep.hv.ln.duct", n=len(of[hl.DUCT]), m=_n(sum(x.length for x in of[hl.DUCT]))))
    if found.crossed:
        parts = [t("mep.hv.ln.holes." + k, n=found.crossed[k]) for k in ("walls", "bearing", "slabs") if found.crossed.get(k)]
        out.append(t("mep.hv.ln.holes", parts="; ".join(parts)))
    ends, rooms = {e.key: e for e in plan.ends}, {r.id: r for r in plan.read.rooms}
    units = plan.layout.units

    def names(keys):
        mine = [rooms[units[k].room] for k in keys if not isinstance(k, str) and units[k].room in rooms]
        return ", ".join(x for x in (_rooms_words(plan.read, mine) if mine else "", _names(doc, [k for k in keys if isinstance(k, str)])) if x)

    fast = [line.unit for line in of[hl.DUCT] if hl.speed(ends[line.unit].flow) > hl.FASTEST]
    if fast:
        out.append(t("mep.hv.ln.fast", v=_n(hl.FASTEST, 0), names=names(fast)))
    for kind in hl.KINDS:
        for why in REASONS[kind]:
            these = [(k, data) for (what, k), (code, data) in found.left.items() if what == kind and code == why]
            if these:
                data = these[0][1]
                more = {"have": _n(100.0 * min(d["have"] for _k, d in these), 0), "need": _n(100.0 * data["need"], 0)} if "need" in data else {}
                out.append(t("mep.hv.ln.no.{}.{}".format(kind, why), names=names([k for k, _d in these]), **more))
    gone = sum(1 for why, _d in found.left.values() if why == "gone")
    return out + ([t("mep.hv.ln.gone", n=gone)] if gone else [])


def _note_lines(plan):
    rooms, out = {r.id: r for r in plan.read.rooms}, []
    for code in NOTES:
        these = list(dict.fromkeys(d["room"] for c, d in plan.layout.notes if c == code))
        if these:
            out.append(t("mep.hv.note." + code, names=_rooms_words(plan.read, [rooms[g] for g in these])))
    unknown = _unknown(plan.read)
    if unknown:
        out.append(t("mep.hv.no_use", names=_rooms_words(plan.read, unknown)))
    return out


def _kept_lines(plan):
    found, out = plan.there, []
    if found.locked:
        out.append(t("mep.md.kept_locked", n=len(found.locked)))
    if found.by_hand:
        out.append(t("mep.md.kept_by_hand", n=len(found.by_hand)))
    if plan.layout.left_out:
        out.append(t("mep.md.kept_dropped", n=plan.layout.left_out))
    return out + _twin_lines(plan.read)


def _long_lines(plan):
    units, axis = plan.layout.units, el.axis_of(plan.read.rooms)
    rooms = {r.id: r for r in plan.read.rooms}
    far = [rooms[u.room] for k, u in enumerate(units) if u.mate is not None and _length(plan, k, axis) > hv.LINE_MOST]
    return [t("mep.hv.far", names=_rooms_words(plan.read, far), m=_n(hv.LINE_MOST, 0))] if far else []


def _summary(doc, plan):
    units = plan.layout.units
    rows = [r for r in plan.loads if r.room.use in mh.ROOMS[plan.options["rooms"]]]
    lines = _missing_lines(doc, rows) + _unit_lines(plan)
    if plan.by_heat:
        lines.append(t("mep.hv.by_heat", n=plan.by_heat))
    if any(u.kind == mh.INDOOR and not u.outer for u in units):
        lines.append(t("mep.hv.inner", n=sum(1 for u in units if u.kind == mh.INDOOR and not u.outer)))
    if any(u.roof for u in units):
        lines.append(t("mep.hv.on_roof", n=sum(1 for u in units if u.roof)))
    if plan.uncovered:
        lines.append(t("mep.hv.uncovered", names=_rooms_words(plan.read, plan.uncovered)))
    return {"units": [{"kind": u.kind, "room": u.room, "storey": plan.read.storeys[u.storey][0], "at": [round(v, 3) for v in plan.items[k].at],
                       "size": u.size or None, "load": round(u.load) or None, "flow": u.flow or None, "mate": u.mate} for k, u in enumerate(units)],
            "count": {kind: sum(1 for u in units if u.kind == kind) for kind in (mh.INDOOR, mh.OUTDOOR, mh.EXTRACTOR)},
            "missing": sorted({c for r in rows for c, _g in r.cool.missing}),
            "notes": [dict(d, code=code) for code, d in plan.layout.notes], "deleted_before": plan.layout.left_out,
            "kept_locked": len(plan.there.locked), "kept_by_hand": len(plan.there.by_hand), "state": "conceptual",
            "drawn": [{"kind": x.kind, "unit": x.unit, "length": round(x.length, 2), "pipes": [
                {"system": p.system, "type": p.spec, "points": [[round(v, 3) for v in q] for q in p.points]} for p in x.pipes]} for x in plan.lines.lines],
            "not_drawn": [dict(data, kind=kind, unit=k, why=why) for (kind, k), (why, data) in plan.lines.left.items()],
            "lines": lines + _line_lines(doc, plan) + _long_lines(plan) + _note_lines(plan) + _kept_lines(plan)}


def _pending():
    return [t("mep.el.pending")] + ["  " + t("mep.hv.pending." + code) for code in NOT_CHECKED]


def _plan(doc, p):
    found = mh.plan(doc, **{k: p[k] for k in mh.DEFAULTS})
    if not found.read.rooms:
        raise CommandError("precondition", t("mep.el.no_rooms"))
    return found


def _preview(doc, p):
    found = _plan(doc, p)
    out = _summary(doc, found)
    out["lines"] = out["lines"] + _pending() + [t("mep.hv.concept")]
    fresh = len(found.items) - len(found.same)
    words = t("mep.data.hv_same") if found.idle else t("mep.data.hv_none") if found.nothing else t("mep.data.hv_would", n=fresh) if fresh else \
        t("mep.data.hv_right")
    words += _piped(found) if not found.idle and not found.nothing else ""
    return dict(out, would_change=not found.idle and not found.nothing, words=words)


def _piped(found):
    n = len(found.lines.lines) - len(found.lines.kept)
    return t("mep.hv.ln.n", n=n) if n else ""


@command("doc.mep.hvac.generate", ("Gerar climatização e extração", "Generate air conditioning and extraction"), "mep", preview=_preview,
         params={"rooms": {"type": "string", "enum": list(mh.ROOMS), "default": "all"},
                 "where": {"type": "string", "enum": list(hv.WHERE), "default": "auto"}, "extract": {"type": "boolean", "default": True},
                 "lines": {"type": "boolean", "default": True}})
def _generate(doc, p, context):
    """A wall unit to each room people stay in, of the class its load asks for (doc.mep.hvac.loads) — the winter's when that is the greater
    —, high on a free wall, on an outer one when it can be, off windows, doors, wardrobes and the bed; its outdoor unit; and an extract
    point in the ceiling of each bathroom with no window.

    rooms: "all" (every room to stay in) | "homes" (living rooms, bedrooms, studies) | "living" | "bedrooms". where: the outdoor units —
    "auto" (the flat roof when nobody goes on it and the pipes are not too long, else the ground) | "roof" | "ground" | "none".

    With no load — the outside temperature, the latitude or a U not said — the unit is put and its power stays to be worked out; it is never
    taken from the floor area. The electricity the program made gets the units' circuits in the same undo step. Run again, only what changed
    is made; what the architect moved, changed or locked stays and what he deleted does not come back.

    lines (0.754): the two refrigerant pipes from each unit to its outdoor one, its condensate's pipe down to the foot of the façade and each
    extract's duct to the outside, round what is there: "drawn" says each one's way, "not_drawn" those that found none and why. No hole is
    made in a wall or a slab. No product is chosen, no pipe is sized, nothing is said to be enough: the result says what is still to be
    checked."""
    found = _plan(doc, p)
    if found.nothing:
        return dict(_summary(doc, found), created=[], removed=[], settled=False, words=t("mep.data.hv_none"))
    made = mh.apply(doc, found, t("mep.cmd.hvac"))
    out = _summary(doc, found)                              # (after it: a line that did not go in is out of the plan)
    if found.same and not found.idle:
        out["lines"] = out["lines"] + [t("mep.hv.unchanged", n=len(found.same))]
    after = None
    if not found.idle:
        from . import mep_update as mu
        after = mu.settle(doc, t("mep.cmd.hvac"))
        out["lines"] = out["lines"] + _after_lines(doc, after, made)
    out["lines"] = out["lines"] + _pending() + [t("mep.hv.concept")]
    more = [g for _plan_, m in after.electric for g in m.points if doc.get(g) is not None] if after is not None else []
    out.update(created=made.fresh + more, removed=made.removed, kept=len(found.same), settled=not found.idle,
               words=t("mep.data.hv_same") if found.idle else (t("mep.data.hv", n=len(made.fresh) - len(made.lines)) if len(made.fresh) > len(made.lines)
                                                              else t("mep.data.hv_right")) + _piped(found))
    return out


def _after_lines(doc, after, made):
    if after.electric:
        return [t("mep.hv.circuits")]
    waiting = [g for g in made.points if doc.get(g) is not None and doc.get(g).ifc_class == "IfcUnitaryEquipment"
               and not doc.ifc.fed_by_its_pair(g) and doc.ifc.circuit_of(g) is None]
    return [t("mep.hv.no_circuits")] if waiting else []


# ---------------------------------------------------------------- as it is

def _state_lines(doc, r):
    out, names = [], {u.guid: u.name for u in r.units}
    rows = {row.room.id: row for row in r.loads}
    for u in r.units:
        if u.kind == mh.OUTDOOR:
            continue
        room = _where(r.read, u.room) if u.room is not None else t("mep.no_room")
        if u.kind == mh.EXTRACTOR:
            out.append("  " + t("mep.hv.is.extractor", name=u.name, room=room, flow=_n(u.flow or 0.0, 0)))
            continue
        words = t("mep.hv.is.unit", name=u.name, room=room, size=_size_words(u))
        row = rows.get(u.room.id) if u.room is not None else None
        if row is not None and mh.asks(row) is not None:
            words += t("mep.hv.asks", kw=_kw(mh.asks(row)))
        if u.mate is not None:
            words += t("mep.hv.is.pair" + (".piped" if u.piped else ""), name=names.get(u.mate, ""), m=_n(u.line, 1 if u.piped else 0))
        out.append("  " + words)
    return _short(out, 3 * LINES_MOST)


@command("doc.mep.hvac.state", ("Estado da climatização", "State of the air conditioning"), "mep", read_only=True)
def _state(doc, p, context):
    """The air conditioning as it is now, whoever put it: each unit with its room, its class against the load the room asks for now, its
    outdoor unit and the length its pipes are expected to have; units too small, alone, too far, in no circuit, with their drain to be
    studied; rooms to stay in with none; bathrooms with neither a window nor an extract; and what the model cannot say. Changes nothing."""
    r = mh.report(doc)
    if not r.units:
        lines = [t("mep.hv.stuffy", names=_rooms_words(r.read, r.stuffy))] if r.stuffy else []
        return {"units": [], "words": t("mep.data.hv_state_none"), "lines": lines}
    lines = _state_lines(doc, r)
    for code in FAULTS:
        these = [g for c, g in r.faults if c == code]
        if these:
            lines.append(t("mep.hv.fault." + code, n=len(these), names=_names(doc, these), m=_n(hv.LINE_MOST, 0)))
    inside, valves = [u for u in r.units if u.kind == mh.INDOOR], [u for u in r.units if u.kind == mh.EXTRACTOR]
    for key, those, those_with in (("pair", inside, [u for u in inside if u.piped]), ("drain", inside, [u for u in inside if u.drain is not None]),
                                   ("duct", valves, [u for u in valves if u.duct is not None])):
        if those_with:                                      # (0.754)
            lines.append(t("mep.hv.state." + key, n=len(those_with), of=len(those)))
    if r.bare:
        lines.append(t("mep.hv.bare", names=_rooms_words(r.read, r.bare)))
    if r.stuffy:
        lines.append(t("mep.hv.stuffy", names=_rooms_words(r.read, r.stuffy)))
    wanting = [row for row in r.loads if row.cool.missing]
    lines += _missing_lines(doc, wanting) + _pending()
    problems = sum(1 for code, _g in r.faults if code != "dry") + len(r.stuffy)
    return {"units": [{"guid": u.guid, "name": u.name, "kind": u.kind, "room": u.room.id if u.room is not None else None, "size": u.size,
                       "mate": u.mate, "line": round(u.line, 1) or None, "circuit": u.fed, "flow": u.flow, "piped": u.piped,
                       "drain": None if u.drain is None else round(u.drain, 1), "duct": None if u.duct is None else round(u.duct, 1)} for u in r.units],
            "faults": [{"code": code, "unit": g} for code, g in r.faults], "bare": [room.id for room in r.bare],
            "stuffy": [room.id for room in r.stuffy], "missing": r.missing, "not_checked": list(NOT_CHECKED), "state": "pending",
            "words": t("mep.data.hv_state", n=sum(1 for u in r.units if u.kind != mh.OUTDOOR), problems=problems), "lines": lines}

