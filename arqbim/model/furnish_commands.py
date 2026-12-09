"""(0.677) AutoFurnishing's commands in the one registry (docs/ARQSYNTH_AUTOFURNISHING.md §9), run by the
automation engine as any other: `doc.furnish.check` (whether the furniture that is there works — it changes
nothing), `doc.furnish.rooms` (each room furnished with its use's programme) and `doc.furnish.clear` (the
program's own pieces taken away). The geometry is core/furnish; the document's side model/furnish.py.

None asks anything, opens a window or writes a file. Run again, `doc.furnish.rooms` does not pile furniture up: what
it would place the same stays the element it is; what the architect placed, moved or changed is never touched."""

import dataclasses

from ..core.furnish import check as checks
from ..core.furnish import layout as layouts
from ..core.furnish import objects as objs
from ..core.furnish import programs
from ..core.furnish import scene as scenes
from ..i18n import lang, t
from . import furnish
from .commands import CommandError, command

_GUIDS = {"type": "array", "items": {"type": "string", "maxLength": 40}, "maxItems": 500}
_PROFILE = {"type": "string", "enum": list(objs.PROFILES), "default": objs.DEFAULT_PROFILE}
ISSUES_MOST = 40                # issues said one by one in doc.furnish.check's result (all are counted)
ALTERNATIVES = layouts.MOST_SCORED      # (0.681) arrangements of a room to choose from, the best first
WALL_NEAR = 0.05                # m: a piece this near a wall is «against» it


def _name(pair):
    return pair[0 if lang() == "pt" else 1] or pair[0]


def _asked(doc, p):
    """(facts, [room GlobalId]) of what a command is asked to work on: `rooms` (rooms, or things standing in rooms —
    their rooms), else those of `storeys`, else every room. `selected`: asked for the rooms chosen, and none was."""
    from ..verify import reader
    facts = reader.read(doc)
    wanted = list(p.get("rooms") or ())
    known = {g for g, _n, _z in doc.storeys()}
    missing = [g for g in p.get("storeys") or () if g not in known]
    if missing:
        raise CommandError("not_found", "storey not found: {}".format(", ".join(missing)))
    rooms = None
    if wanted:
        rooms = [g for g in wanted if g in facts.rooms]
        inside = {key: room for room, things in (facts.inside or {}).items() for key, _kind in things}
        for g in wanted:                                # (a piece chosen: the room it stands in)
            if g in facts.rooms:
                continue
            room = inside.get(g) or _room_of(doc, facts, g)
            if room is not None and room not in rooms:
                rooms.append(room)
    if p.get("selected") and not rooms:
        raise CommandError("precondition", t("furnish.need_room"))
    return facts, furnish.rooms_of(doc, p.get("storeys") or None, rooms, facts)


def _room_of(doc, facts, guid):
    """The room an element stands in (the middle of its bounds), or None."""
    from shapely.geometry import Point, Polygon
    obj = doc.get(guid)
    if obj is None or getattr(obj, "mesh", None) is None or obj.mesh.bounds() is None:
        return None
    lo, hi = obj.mesh.bounds()
    here = Point(float(lo[0] + hi[0]) / 2.0, float(lo[1] + hi[1]) / 2.0)
    for g, room in facts.rooms.items():
        if room.storey == obj.storey and Polygon(room.outline).contains(here):
            return g
    return None


def _notes(room):
    return sorted({code for code, _key in room.notes})


# ---------------------------------------------------------------- check

@command("doc.furnish.check", ("Verificar o mobiliário", "Check the furniture"), "furnishing", read_only=True,
         params={"rooms": _GUIDS, "storeys": _GUIDS, "profile": _PROFILE, "selected": {"type": "boolean"},
                 "fail_on": {"type": "string", "enum": ["none", "hard"], "default": "none"}})
def _check(doc, p, context):
    """The furniture there is in each room (these, those of these storeys, or all), checked: pieces over each other,
    in a door's way or shutting a window, a piece with no room to be used, a place nobody reaches with the profile's
    width, no room to turn. It changes nothing. fail_on "hard": the command fails when something breaks."""
    facts, rooms = _asked(doc, p)
    known, _wrong = furnish.library()
    profile = objs.PROFILES[p["profile"]]
    issues, checked, empty, tight = [], [], 0, None
    for guid in rooms:
        room = furnish.read_room(doc, guid, facts, known)
        if room is None:
            continue
        if not room.items:
            empty += 1
            continue
        report = checks.check(scenes.Scene(room, known, profile))
        checked.append({"room": guid, "name": room.name, "things": report.things, "throat": report.throat,
                        "free_area": report.free_area, "walk_area": report.walk_area, "notes": _notes(room),
                        "hard": len(report.hard()), "soft": len(report.issues) - len(report.hard())})
        if report.throat is not None:
            tight = report.throat if tight is None else min(tight, report.throat)
        for issue in report.issues:
            issues.append({"room": guid, "room_name": room.name, "code": issue.code, "object": issue.key,
                           "name": issue.name, "hard": issue.hard, "data": issue.data,
                           "text": issue_text(issue, room.name, profile)})
    hard = sum(1 for i in issues if i["hard"])
    if p["fail_on"] == "hard" and hard:
        raise CommandError("failed_check", t("furnish.check_failed", n=hard))
    return {"rooms": checked, "checked": len(checked), "without_furniture": empty, "hard": hard,
            "soft": len(issues) - hard, "issues": issues[:ISSUES_MOST], "throat": tight, "profile": profile.key}


def issue_text(issue, room_name, profile):
    """An issue in words, for the person."""
    what = issue.name or t("furnish.the_room")
    key = "furnish.issue." + issue.code + ("" if issue.hard else ".soft")
    if issue.code == scenes.PATH and not issue.key:
        key = "furnish.issue.path.doors"
    words = t(key, what=what, room=room_name or "?", width=_m(issue.data.get("width", profile.passage)),
              diameter=_m(issue.data.get("diameter", profile.turning)), part=issue.data.get("what", ""))
    return words


def _m(value):
    return ("{:.2f}".format(float(value or 0.0))).replace(".", ",")


# ---------------------------------------------------------------- furnish

@command("doc.furnish.rooms", ("Mobilar", "Furnish"), "furnishing",
         params={"rooms": _GUIDS, "storeys": _GUIDS, "profile": _PROFILE, "selected": {"type": "boolean"},
                 "objective": {"type": "string", "enum": list(layouts.OBJECTIVES),
                               "default": layouts.DEFAULT_OBJECTIVE},
                 "bedroom": {"type": "string", "enum": ["auto", "casal", "individual"], "default": "auto"},
                 "bath": {"type": "string", "enum": ["auto", "banheira", "duche"], "default": "auto"},
                 "upper": {"type": "boolean", "default": True},
                 "alternative": {"type": "string", "enum": ["keep", "best", "next", "previous"], "default": "keep"},
                 "choice": {"type": "integer", "minimum": 1, "maximum": 50},
                 "uses": {"type": "array", "items": {"type": "string"}}})
def _rooms(doc, p, context):
    """Each room (these, those of these storeys, or all) furnished with the programme of its use — today bedrooms,
    living and dining rooms, home offices, bathrooms and (0.680) kitchens — upper: with wall units over the bench —
    (0.679: uses keeps it to the rooms of these uses) —, the pieces placed where their use, the doors, the windows and the ways through allow, in one
    undo step. What the architect placed or moved stays and counts; what the program placed before and would place
    the same stays the element it is. A room whose use has no programme yet is said, not furnished.

    (0.681) Each room is told with its arrangements to choose from (options, the best first). alternative: "keep" —
    the one chosen before for the room, else the best —, "next" / "previous" — the one after / before it, round —,
    "best" — the first again; choice: that one (1 = the best). What is chosen is kept by the room, in the same undo
    step: asked again with "keep" it stays."""
    facts, rooms = _asked(doc, p)
    known, wrong = furnish.library()
    own, wrong_programmes = furnish.programmes(known)
    wrong = list(wrong) + list(wrong_programmes)
    profile = objs.PROFILES[p["profile"]]
    levels = {g: z for g, _n, z in doc.storeys()}
    told, changes, without, choices = [], [], [], {}
    from . import program_rules                         # (0.678) a home with a dining room: its living room has
    dining = "refeicoes" in set(program_rules.room_uses(doc, facts).values())     # no dining table of its own
    only = set(p.get("uses") or ())
    for guid in rooms:
        room = furnish.read_room(doc, guid, facts, known)
        if room is None:
            continue
        fact = facts.rooms[guid]
        if only and room.use not in only:               # (0.679: «only the bathrooms» — the others are not its)
            continue
        programme, why = programs.for_room(room.use, room.name, room.area, p["bedroom"], own, dining)
        if programme is not None and p["bath"] != "auto":   # (a bath only, a shower only: the one asked for)
            programme = programs.narrowed(programme, "bathing",
                                          ("banheira",) if p["bath"] == "banheira" else ("base_duche",))
        if programme is None:
            without.append({"room": guid, "name": room.name, "use": room.use})
            continue
        # what is the architect's stays, and so does what the program placed for a need the architect has since
        # met in his own way (his bed moved: its bedside tables are not taken from him)
        mine = [i for i in room.items if i.fixed]
        met = {n.slot for n in programme.needs
               if any(i.piece and known.get(i.piece) is not None and known.get(i.piece).category == n.category
                      for i in mine)}
        ours = [i for i in room.items if not i.fixed and i.auto.get("need") not in met]
        kept_with = [i for i in room.items if not i.fixed and i.auto.get("need") in met]
        scene = scenes.Scene(dataclasses.replace(room, items=mine + kept_with), known, profile)
        scene.options["upper"] = bool(p["upper"])
        result = layouts.arrange(scene, programme, p["objective"], keep=ALTERNATIVES)
        kept_choice = furnish.choice_of(doc, guid)
        index, mark = _pick(result.layouts, kept_choice, p["alternative"], p.get("choice"))
        best = result.layouts[index] if result.layouts else None
        if mark is not None and mark != kept_choice:    # (what the architect chooses now: kept by the room)
            choices[guid] = mark
        wanted = furnish.pieces_of(scene, best, guid) if best is not None else []
        changes.append((guid, fact.storey, float(levels.get(fact.storey, fact.level)), ours, wanted))
        told.append(_told(scene, programme, why, result, best, len(mine), index))
    made, gone, kept = furnish.apply(doc, changes, t("furnish.cmd"), choices) if changes else ([], [], 0)
    missing = sum(1 for r in told for m in r["missing"] if m["role"] == "programme")
    return {"created": made, "removed": gone, "rooms": told, "furnished": sum(1 for r in told if r["placed"]),
            "objects": len(made) + kept, "unchanged": kept, "without_programme": without,
            "missing": missing, "profile": profile.key, "objective": p["objective"], "library_problems": wrong}


def _pick(found, kept, how, number):
    """(0.681) Which of a room's arrangements is made — (its index, what the room is to keep of it: its signature,
    "" for the best, None for «as it is»): the one the architect chose before, the next or the previous one, the
    best again, or the one of a number."""
    if not found:
        return 0, None
    marks = [layouts.signature(lay.placed) for lay in found]
    now = marks.index(kept) if kept in marks else 0
    if number:
        index = min(int(number), len(found)) - 1
    elif how == "best":
        index = 0
    elif how == "next":
        index = (now + 1) % len(found)
    elif how == "previous":
        index = (now - 1) % len(found)
    else:
        return now, None                                # («keep» writes nothing: asked again, no undo step)
    return index, marks[index] if index else ""


def _side_name(scene, index):
    """A side of the room in a word of the plan: the wall at the top, at the bottom, on the left, on the right."""
    side = next((s for s in scene.sides if s.index == index), None)
    if side is None:
        return t("furnish.at.free")
    ix, iy = float(side.inward[0]), float(side.inward[1])
    if abs(iy) >= abs(ix):
        return t("furnish.at.top") if iy < 0 else t("furnish.at.bottom")
    return t("furnish.at.right") if ix < 0 else t("furnish.at.left")


def _wall(scene, thing):
    """Where a unit stands, in words of the plan: against which wall — a kitchen's bench: where its sink, its hob
    and its fridge are —, or free in the room."""
    walls = dict(thing.unit.facts).get("walls") if thing.unit.facts else None
    if walls:
        return ", ".join("{} {}".format(t("furnish.at." + kind), _side_name(scene, index)) for kind, index in walls)
    if thing.side is not None:
        return _side_name(scene, thing.side)
    from shapely.geometry import LineString             # (placed beside another piece: the wall its back is on)
    near = None
    for side in scene.sides:
        line = LineString([tuple(side.p), tuple(side.q)])
        gap = min((poly.distance(line) for poly, _h, _light, _label in thing.bodies), default=9.0)
        if gap < WALL_NEAR and (near is None or gap < near[0]):
            near = (gap, side.index)
    return _side_name(scene, near[1]) if near is not None else t("furnish.at.free")


def _short(thing):
    """What a unit is, in a few words: a bench made for the room by its shape and length, the others by their
    need."""
    name = _name(thing.unit.names) if thing.unit.facts else _name(thing.need.names)
    return name.split(" (")[0]


def _told(scene, programme, why, result, best, by_hand, index=0):
    """What is said of a room furnished: its programme and why that one, what was placed, the figures, what has no
    place and why, how many other arrangements there were — and (0.681) each of them, to choose from."""
    room = scene.room
    out = {"room": room.key, "name": room.name, "programme": programme.key, "programme_name": _name(programme.names),
           "why": why, "placed": [], "missing": [], "satisfied": [_name(n.names) for n, _k in result.satisfied],
           "by_hand": by_hand, "notes": _notes(room), "alternatives": max(len(result.layouts) - 1, 0),
           "score": None, "throat": None, "free_area": None, "criteria": [],
           "alternative": index + 1 if result.layouts else 0, "of": len(result.layouts), "chosen": index > 0,
           "options": [{"n": k + 1, "score": lay.score, "throat": lay.metrics.get("throat"),
                        "free_area": lay.metrics.get("free_area"),
                        "placed": [_name(s.unit.names) for s in lay.placed],
                        "left_out": [_name(n.names) for n in lay.skipped],
                        "where": [{"need": s.need.slot, "name": _short(s), "at": _wall(scene, s)}
                                  for s in lay.placed]}
                       for k, lay in enumerate(result.layouts)]}
    if best is not None:
        out["placed"] = [_name(s.unit.names) for s in best.placed]
        out["score"] = best.score
        out["throat"] = best.metrics.get("throat")
        out["free_area"] = best.metrics.get("free_area")
        out["criteria"] = [{"key": k, "value": v, "weight": w} for k, v, w, _d in best.criteria]
        out["against"] = sorted({(code, label) for s in best.placed for code, label, _share in s.soft})
        facts = next((dict(s.unit.facts) for s in best.placed if s.unit.facts), None)
        if facts:                                       # (0.680) a kitchen: its bench's length, its work triangle
            out["kitchen"] = facts
        # (why_not is the best one's; another one chosen: what it leaves out, looked at in it)
        missing = {id(m.need): m for m in (result.missing if index == 0 else layouts.missing_of(scene, best))}
        for need in best.skipped:
            found = missing.get(id(need))
            reasons = dict(found.reasons) if found is not None else {}
            out["missing"].append({"need": need.slot, "name": _name(need.names), "role": need.role,
                                   "reasons": reasons, "alone": bool(found.alone) if found is not None else False,
                                   "text": missing_text(need, reasons, found.alone if found is not None else False)})
    else:
        for need in programme.needs:
            if need.role == "programme" and not any(need is n for n, _k in result.satisfied):
                out["missing"].append({"need": need.slot, "name": _name(need.names), "role": need.role,
                                       "reasons": {}, "alone": False, "text": missing_text(need, {}, False)})
    return out


def missing_text(need, reasons, alone):
    """Why a need of the programme has no place, in words, and what can be done — proposals, never done unasked."""
    name = _name(need.names)
    if not reasons:
        return t("furnish.missing.none", what=name)
    main = max(sorted(reasons), key=lambda k: reasons[k])
    if main == "no_wall":                               # (0.680) a kitchen's bench with no free wall for it
        return t("furnish.missing.no_wall", what=name)
    words = t("furnish.missing", what=name, n=sum(reasons.values()), why=t("furnish.reason." + main))
    return words + " " + t("furnish.missing.alone" if alone else "furnish.missing.room")


# ---------------------------------------------------------------- clear

@command("doc.furnish.clear", ("Tirar o mobiliário automático", "Remove the automatic furniture"), "furnishing",
         params={"rooms": _GUIDS, "storeys": _GUIDS, "selected": {"type": "boolean"}})
def _clear(doc, p, context):
    """The pieces AutoFurnishing placed that are still as it put them, taken away (these rooms, these storeys, or
    all). Those the architect moved or changed, and those placed by hand, stay."""
    facts, rooms = _asked(doc, p)
    known, _wrong = furnish.library()
    levels = {g: z for g, _n, z in doc.storeys()}
    changes, kept, choices = [], 0, {}
    for guid in rooms:
        room = furnish.read_room(doc, guid, facts, known)
        if room is None:
            continue
        ours = [i for i in room.items if not i.fixed]
        kept += sum(1 for i in room.items if i.fixed and i.auto is not None)
        if ours:
            fact = facts.rooms[guid]
            changes.append((guid, fact.storey, float(levels.get(fact.storey, fact.level)), ours, []))
            if furnish.choice_of(doc, guid):            # (0.681: …and with them the arrangement chosen for the room)
                choices[guid] = ""
    _made, gone, _kept = furnish.apply(doc, changes, t("furnish.cmd_clear"), choices) if changes else ([], [], 0)
    return {"removed": gone, "objects": len(gone), "kept_changed": kept}
