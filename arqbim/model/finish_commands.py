"""(0.684) AutoFinishing's commands in the one registry (docs/ARQSYNTH_AUTOFINISHING.md §5), run by the automation
engine as any other: `doc.finish.rooms` (each room finished with its use's profile — today bathrooms and kitchens),
`doc.finish.check` (whether what is there is what the profiles ask for now — it changes nothing),
`doc.finish.quantities` (what it takes, room by room and finish by finish — it changes nothing), `doc.finish.clear`
and `doc.finish.lock`. The rules are core/finish; the project's side model/finish.py.

None asks anything, opens a window or writes a file. Run again, `doc.finish.rooms` makes nothing twice: a zone that
is there as asked stays the element it is; what the architect locked, or gave another finish, stays his."""

from shapely.geometry import Polygon

from ..core import covering_finishes as cf
from ..core.finish import library as fl
from ..core.finish import material_sheet as ms
from ..core.finish import profiles as pf
from ..core.finish import tile_layout as tlay
from ..core.finish import zones as zn
from ..i18n import lang, t
from . import finish, furnish
from . import furnish_commands
from .commands import CommandError, command

_GUIDS = {"type": "array", "items": {"type": "string", "maxLength": 40}, "maxItems": 500}
_FINISH = {"type": "string", "maxLength": 60}
_OPTIONS = {"mode": {"type": "string", "enum": ["profile"] + list(pf.WALL_MODES), "default": "profile"},
            "wall_height": {"type": "number", "minimum": 0.3, "maximum": 6.0},
            "floor": _FINISH, "walls": _FINISH, "above": _FINISH, "ceiling": _FINISH, "skirting": _FINISH,
            "splash": _FINISH, "render": _FINISH, "behind": {"type": "boolean"},
            "profile": {"type": "string", "maxLength": 60}, "layers": {"type": "boolean"},
            "false_ceiling": {"type": "string", "maxLength": 40},
            "ceiling_height": {"type": "number", "minimum": 0.0, "maximum": 6.0},
            "layout": {"type": "string", "maxLength": 40},
            "accent": _FINISH, "accent_side": {"type": "string", "enum": list(pf.SIDES)},
            "accent_dir": {"type": "number", "minimum": 0.0, "maximum": 360.0}}
ISSUES_MOST = 40
SHARED_MOST = 0.01              # m²: two zones sharing more than this are over each other


def _name(pair):
    return pair[0 if lang() == "pt" else 1] or pair[0]


def _asked(doc, p):
    """(facts, [room GlobalId]) of what a command is asked to work on — as AutoFurnishing's (rooms, things standing
    in rooms, storeys, or everything), and a Revestimento of the program's chosen: the room it was made for."""
    if p.get("selected") and not p.get("rooms"):
        raise CommandError("precondition", t("finish.need_room"))
    wanted = []
    for guid in p.get("rooms") or ():
        e = doc.ifc.by_guid(guid)
        stamp = finish.stamp_of(doc.ifc, e) if e is not None and e.is_a("IfcCovering") else None
        wanted.append(stamp["room"] if stamp and stamp.get("room") else guid)
    return furnish_commands._asked(doc, dict(p, rooms=list(dict.fromkeys(wanted))))


def _options(p, profiles=None):
    """The architect's choices a command was given ({} none): finishes that exist, or «none»; (0.686) a profile
    of the program's or the architect's for the rooms asked («none»: back to the one of their use)."""
    out = {}
    chosen = str(p.get("profile") or "").strip()
    if chosen:
        if chosen == pf.NONE:
            out["profile"] = ""
        elif chosen not in (profiles or pf.PROFILES):
            raise CommandError("invalid_params", t("finish.err.profile", name=chosen))
        else:
            out["profile"] = chosen
    for key in ("floor", "walls", "above", "ceiling", "skirting", "splash", "render"):
        value = p.get(key)
        if not value:
            continue
        if value != pf.NONE and value not in cf.FINISHES:
            raise CommandError("invalid_params", t("finish.err.finish", name=value))
        out[key] = value
    if p.get("mode") in pf.WALL_MODES:
        out["mode"] = p["mode"]
    if p.get("wall_height"):
        out["wall_height"] = round(float(p["wall_height"]), 3)
    if p.get("behind") is not None:
        out["behind"] = bool(p["behind"])
    if p.get("layers") is False:                        # (0.689: without the profile's layers under the finishes)
        out["layers"] = False
    elif p.get("layers") is True:
        out["layers"] = True
    value = str(p.get("false_ceiling") or "")           # (0.697) a false ceiling system, or «none»; "profile": its
    if value and value != "profile":
        if value != pf.NONE and value not in pf.CEILING_SYSTEMS:
            raise CommandError("invalid_params", t("finish.err.false_ceiling", name=value))
        out["false_ceiling"] = value
    if p.get("ceiling_height"):
        if not 1.8 <= float(p["ceiling_height"]) <= 6.0:
            raise CommandError("invalid_params", t("finish.err.ceiling_height"))
        out["ceiling_height"] = round(float(p["ceiling_height"]), 3)
    value = str(p.get("layout") or "")                  # (0.698) where the tiles start; "profile": its
    if value and value != "profile":
        if value not in tlay.PRIORITIES:
            raise CommandError("invalid_params", t("finish.err.layout", name=value))
        out["layout"] = value
    value = str(p.get("accent") or "")                  # (0.700) an accent wall: its finish, the way its face looks
    if value:
        if value != pf.NONE and value not in cf.FINISHES:
            raise CommandError("invalid_params", t("finish.err.finish", name=value))
        side = p.get("accent_dir")
        if side is None and p.get("accent_side") in pf.SIDES:
            side = pf.SIDES[p["accent_side"]]
        if side is None and value != pf.NONE:
            raise CommandError("invalid_params", t("finish.err.accent_side"))
        out["accent"] = value
        out["accent_dir"] = round(float(side or 0.0) % 360.0, 3)
    return out


def profile_of(room, kept, profiles):
    """(0.686) (the profile a room is finished with, what it kept — None: start again) — the one chosen for it, if
    it is still there; else the one it was finished with while its use is still that profile's; else its use's."""
    options = (kept or {}).get("options") or {}
    chosen = options.get("profile")
    if chosen and chosen in profiles:                   # (chosen for it by the architect: it stays)
        return profiles[chosen], kept
    base = pf.for_use(room.use, profiles)               # (else its use's, as it is now — a profile of the
    if base is not None and kept and kept.get("profile") == base.key:      # architect's imported since wins)
        return base, kept
    return base, None


def _plans(doc, p):
    """What `doc.finish.rooms` would do, nothing done: ([model/finish.Change], [what is said of each room], [rooms
    with no profile], how many rooms were passed over — `update`, and never finished)."""
    facts, rooms = _asked(doc, p)
    known, _wrong = furnish.library()
    cf.load_library()
    doc.ifc.load_custom_finishes()
    profiles = fl.all_profiles()
    given = _options(p, profiles)
    there = finish.existing(doc)
    ceilings = finish.existing_ceilings(doc)            # (0.697)
    over = finish.Over(doc)
    only = set(p.get("uses") or ())
    changes, told, without, passed, asked = [], [], [], 0, []
    for guid in rooms:
        found = finish.read(doc, guid, facts, known)
        if found is None:
            continue
        room = found.room
        if only and room.use not in only:
            continue
        kept = finish.room_stamp(doc, guid)
        if p.get("update") and kept is None:
            passed += 1
            continue
        if found.info.get("external"):                  # (0.685) an outdoor space: not a room's finishes
            without.append({"room": guid, "name": room.name, "use": room.use, "why": "external"})
            continue
        if given.get("profile"):                        # (0.686) a profile chosen now for these rooms
            base = profiles[given["profile"]]
            kept = kept if kept and kept.get("profile") == base.key else None
        elif "profile" in given:                        # («none»: back to the one of their use)
            base, kept = pf.for_use(room.use, profiles), None
        else:
            base, kept = profile_of(room, kept, profiles)
        if base is None:
            without.append({"room": guid, "name": room.name, "use": room.use, "why": "no_profile"})
            continue
        options = dict((kept or {}).get("options") or {}, **given)     # (what the room kept, what is asked now over it)
        asked.append((guid, found, base, options, pf.with_options(base, options)))
    datums = finish.FloorDatums(doc)                    # (0.688: the floors of a storey, one grid)
    for guid, found, base, options, profile in asked:
        laid, ceiling, meets = finish.false_ceiling(found, profile, over)       # (0.697)
        jobs, zones = finish.plan(found, laid, datums.get(found.info["storey"], profile.floor))
        change = finish.compare(guid, profile, options, jobs, there.get(guid, []))
        finish.compare_ceiling(change, ceiling, ceilings.get(guid, []))
        change.meets = meets
        changes.append(change)
        told.append(_told(doc, found, base, profile, change, zones))
    return changes, told, without, passed


def _told(doc, found, base, profile, change, zones):
    """What is said of a room: its profile, each zone with its rule and its areas, the sums by finish."""
    room = found.room
    state = {id(job): "new" for job in change.create}
    state.update({id(job): "changed" for _made, job in change.retile})
    state.update({id(job): "kept" for _made, job in change.kept})
    state.update({id(job): "by_hand" for _made, job in change.by_hand})
    names = {thing.key: thing.name or thing.piece for thing in found.things}
    rows, sums = [], {}
    for job in change.jobs:
        zone = job.zone
        hand = next((made.finish for made, j in change.by_hand if j is job), None)
        key = hand or zone.finish
        rows.append({"role": zone.role, "rule": zone.rule, "why": rule_words(base, profile, zone),
                     "finish": key, "finish_name": finish.finish_name(key), "host": job.host,
                     "net": job.net, "gross": job.gross, "width": finish.length_of(job.rect) or None,
                     "z0": zone.z0, "z1": zone.z1, "sources": [names.get(k, "?") for k in zone.sources],
                     "coat": list(job.coat) if job.coat else None,
                     "state": state.get(id(job), "new")})
        total = sums.setdefault((zone.role, key), {"role": zone.role, "finish": key,
                                                   "finish_name": finish.finish_name(key), "net": 0.0,
                                                   "gross": 0.0, "length": 0.0})
        total["net"] += job.net
        total["gross"] += job.gross
        if zone.role == pf.SKIRTING and zone.height > 1e-6:
            total["length"] += job.net / zone.height
    asked = {rule.key for rule in profile.zones if not rule.modes or zn.wall_mode(profile) in rule.modes}
    met = {zone.rule for zone in zones if zone.role == pf.ZONE}
    notes = []
    if asked and not met:
        notes.append("no_equipment")
    if found.open_sides:
        notes.append("open_sides")
    if not found.stretches:
        notes.append("no_walls")
    if profile.render:                                  # (0.685) where the render was laid, and where the wall had one
        roles = {pf.ABOVE: profile.above, pf.CEILING: profile.ceiling}
        painted = [job for job in change.jobs if job.zone.role in roles and roles[job.zone.role]]
        if any(job.zone.role == pf.ABOVE and finish.coated(job.coat) for job in painted):
            notes.append("coat_of_walls")
        if any(job.zone.finish == profile.render for job in painted):
            notes.append("render_laid")
    if room.use in (None, "", "outro"):                # (no use given, or «another»)
        notes.append("use_unknown")
    layers = []                                         # (0.689) the layers under the finishes: where, how much
    for layer in profile.under:
        on = [job for job in change.jobs if (layer.material, float(layer.thickness)) in job.under]
        if on:
            places = sorted({rule_place(profile, job.zone) for job in on})
            layers.append({"name": _name(layer.names) or layer.material, "material": layer.material,
                           "material_name": _material_name(layer.material), "thickness": layer.thickness,
                           "area": sum(job.net for job in on), "where": places})
    if layers:
        notes.append("layers_spec")
    false = None                                        # (0.697) its false ceiling, and what it meets
    if change.ceiling is not None:
        job = change.ceiling
        state = "new" if change.ceiling_create else "by_hand" if change.ceiling_by_hand else \
            "held" if change.ceiling_held else "kept"
        false = {"system": job.system.key, "name": finish.finish_name(job.system.key), "height": job.height,
                 "area": job.area, "plenum": job.plenum, "state": state,
                 "material": job.system.material, "material_name": _material_name(job.system.material)}
        notes.append("false_ceiling_support")
    meets = [dict(m, text=t("finish.issue." + m["code"], room=room.name or "?", **_meet_words(m["data"])))
             for m in change.meets]
    tiling = None                                       # (0.698) where the tiles start, as a priority chose
    if profile.layout:
        floor = next((job.chosen for job in change.jobs if job.zone.role == pf.FLOOR and job.chosen), None)
        walls = {}
        for job in change.jobs:
            if job.chosen and job.zone.role != pf.FLOOR:
                walls.setdefault((job.host, tuple(job.chosen["origin"])), job.chosen)
        tiling = {"priority": profile.layout, "name": _name(tlay.NAMES[profile.layout]), "floor": floor,
                  "walls": len(walls), "walls_aligned": sum(1 for w in walls.values()
                                                            if w["aligned"].get(w["used"], 0)),
                  "not_met": sum(1 for c in [floor] + list(walls.values()) if c and not c["restriction_met"])}
        if floor is not None and floor["used"] != floor["priority"]:
            notes.append("layout_fallback")
    accent = None                                       # (0.700) its accent wall: where, how much
    if profile.accent:
        ccw = Polygon(found.info["outline"]).exterior.is_ccw is not False
        walls = {s.index for s in found.stretches if zn.is_accent(profile, s, ccw)}
        on = [job for job in change.jobs if job.zone.stretch in walls and job.zone.finish == profile.accent]
        accent = {"finish": profile.accent, "finish_name": finish.finish_name(profile.accent),
                  "dir": profile.accent_dir, "walls": len(walls), "area": sum(job.net for job in on)}
        if not walls:
            notes.append("accent_none")
    return {"room": room.key, "false_ceiling": false, "meets": meets, "tiling": tiling, "accent": accent,
            "name": room.name, "use": room.use, "profile": base.key,
            "profile_name": _name(base.names), "profile_source": fl.source(base.key), "mode": zn.wall_mode(profile), "wall_height": profile.wall_height,
            "options": dict(change.options), "zones": rows,
            "areas": sorted(sums.values(), key=lambda s: (pf.ROLES.index(s["role"]), s["finish"])),
            "created": len(change.create), "changed": len(change.retile), "removed": len(change.remove),
            "unchanged": len(change.kept), "by_hand": len(change.by_hand),
            "locked": len(change.held) + sum(1 for made, _j in change.kept + change.by_hand if made.locked),
            "held": len(change.held), "open_sides": found.open_sides, "notes": notes, "layers": layers,
            "equipment": sorted({names.get(k, "?") for zone in zones for k in zone.sources})}


def _meet_words(data):
    """(0.697) The figures of what a false ceiling meets, written as the texts want them."""
    out = dict(data)
    for key in ("h", "room_h", "z", "head", "top"):
        if key in out:
            out[key] = _m(out[key])
    return out


def rule_place(profile, zone):
    """(0.689) Where a zone is, in a word: «pavimento», «paredes», the zone's own name."""
    if zone.role == pf.ZONE:
        rule = next((r for r in profile.zones if r.key == zone.rule), None)
        return _name(rule.names) if rule is not None else zone.rule
    return t("finish.place." + zone.role)


def rule_words(base, profile, zone):
    """The rule a zone comes from, in words."""
    if zone.role == pf.ZONE:
        rule = next((r for r in profile.zones if r.key == zone.rule), None)
        return t("finish.why.zone", zone=_name(rule.names) if rule is not None else zone.rule)
    if zone.role == pf.WALLS and profile.mode == pf.HEIGHT:
        return t("finish.why.walls_height", profile=_name(base.names), h=_m(profile.wall_height))
    return t("finish.why." + zone.role, profile=_name(base.names))


def _material_name(key):
    from ..ifc import catalog
    m = catalog.MATERIALS.get(key)
    return (getattr(m, "name_pt" if lang() == "pt" else "name_en", None) or key) if m is not None else key


def _sheets(doc):
    """(0.695) {material key: its technical sheet} of the project's materials that have one."""
    import ifcopenshell.util.element
    from . import project_types
    out = {}
    for m in doc.ifc.file.by_type("IfcMaterial"):
        sheet = ms.from_props(ifcopenshell.util.element.get_psets(m).get(ms.PSET) or {})
        if sheet:
            out[project_types.material_key(m.Name)] = sheet
    return out


def _priced(row, sheet, amounts):
    """(0.695) A row of the quantities with what the material's sheet gives: the product consumed (by its yield)
    and the estimated cost (by its unit price) — each None, with what is missing, when the sheet does not say."""
    used = ms.consumption(sheet, amounts.get("m2_laid")) if row.get("seamless") or row.get("layer") else None
    if used is not None:
        amounts = dict(amounts, **{used[1]: used[0]})
    row["consumption"] = {"amount": used[0], "unit": used[1], "coats": used[2]} if used is not None else None
    row["cost"] = ms.cost(sheet, {k: v for k, v in amounts.items() if k != "m2_laid"})
    row["sheet"] = bool(sheet)
    return row


def _m(value):
    return ("{:.2f}".format(float(value or 0.0))).replace(".", ",")


def _summary(changes, told, without, passed, made=(), gone=(), retiled=()):
    return {"created": list(made), "removed": list(gone), "changed": list(retiled), "rooms": told,
            "finished": len(told), "new": sum(len(c.create) for c in changes),
            "retiled": sum(len(c.retile) for c in changes), "taken": sum(len(c.remove) for c in changes),
            "unchanged": sum(len(c.kept) for c in changes), "by_hand": sum(len(c.by_hand) for c in changes),
            "locked": sum(r["locked"] for r in told),
            "false_ceilings": sum(1 for c in changes if c.ceiling is not None),       # (0.697)
            "false_ceilings_new": sum(1 for c in changes if c.ceiling_create),
            "meets": sum(len(r.get("meets") or ()) for r in told),
            "coverings": sum(len(c.create) + len(c.retile) + len(c.kept) + len(c.by_hand) + len(c.held)
                             for c in changes),
            "area": sum(row["net"] for r in told for row in r["zones"]),
            "without_profile": without, "not_finished_before": passed}


# ---------------------------------------------------------------- finish

def _preview(doc, p):
    changes, told, without, passed = _plans(doc, p)
    return dict(_summary(changes, told, without, passed), would_change=any(not c.idle for c in changes))


@command("doc.finish.rooms", ("Aplicar acabamentos", "Apply finishes"), "finishing", preview=_preview,
         params=dict({"rooms": _GUIDS, "storeys": _GUIDS, "selected": {"type": "boolean"},
                      "uses": {"type": "array", "items": {"type": "string"}},
                      "update": {"type": "boolean", "default": False}}, **_OPTIONS))
def _rooms(doc, p, context):
    """Each room (these, those of these storeys, or all) finished with the profile of its use — today bathrooms
    and kitchens: its floor, its walls (a finish up to a height, to the ceiling, or in the wet zones only — mode,
    wall_height — and what is above), the zones its equipment asks for (a shower tray or a bath: the walls' finish
    to the ceiling where it stands; a kitchen's bench: its splash finish from its top to the wall units), its
    skirting where the wall has no finish from the floor, its ceiling. Each zone is one of the program's
    Revestimentos on the face of the wall that looks into the room, its openings taken off, following its wall.
    One undo step; asked twice, nothing changes.

    floor, walls, above, ceiling, skirting, splash: a finish of the catalogue over the profile's, or "none";
    behind: finished behind the fitted units too. What a room was asked is kept by it: asked again with nothing
    said, it stays as it was chosen. update: only the rooms finished before, each as it was asked — what changed
    since (a shower tray moved, a bench longer) made again, the rest left the elements they are. What the architect
    locked, or gave another finish, stays. A room whose use has no profile is said, not finished. With preview: the
    zones and their areas, nothing made."""
    changes, told, without, passed = _plans(doc, p)
    made, gone, retiled = finish.apply(doc, changes, t("finish.cmd")) if changes else ([], [], [])
    return _summary(changes, told, without, passed, made, gone, retiled)


# ---------------------------------------------------------------- check

@command("doc.finish.check", ("Verificar os acabamentos", "Check the finishes"), "finishing", read_only=True,
         params={"rooms": _GUIDS, "storeys": _GUIDS, "selected": {"type": "boolean"},
                 "fail_on": {"type": "string", "enum": ["none", "stale"], "default": "none"}})
def _check(doc, p, context):
    """The finishes of each room (these, those of these storeys, or all) set against what its profile asks for
    now: up to date, or not (a piece of equipment moved, the room changed) and what would be made, taken away or
    changed; zones over each other; a locked one over what the profile asks for now; rooms never finished; rooms
    whose use has no profile. It changes nothing. fail_on "stale": the command fails when a room is not up to
    date."""
    facts, rooms = _asked(doc, p)
    known, _wrong = furnish.library()
    cf.load_library()
    doc.ifc.load_custom_finishes()
    there = finish.existing(doc)
    ceilings = finish.existing_ceilings(doc)            # (0.697) the false ceilings, and what they meet
    over = finish.Over(doc)
    profiles = fl.all_profiles()
    datums = finish.FloorDatums(doc)                    # (0.688: the floors of a storey, one grid)
    told, issues = [], []
    counts = {finish.CURRENT: 0, finish.STALE: 0, finish.NONE: 0}
    without = 0

    def issue(room, code, level, elements=(), **data):
        issues.append({"room": room.key, "room_name": room.name, "code": code, "level": level,
                       "elements": list(elements), "data": data,
                       "text": t("finish.issue." + code, room=room.name or "?", **data)})

    for guid in rooms:
        found = finish.read(doc, guid, facts, known)
        if found is None:
            continue
        room, made = found.room, there.get(guid, [])
        kept = finish.room_stamp(doc, guid)
        base = profile_of(room, kept, profiles)[0] if kept else None    # (another one now: stale, said)
        if base is None:
            if found.info.get("external"):              # (0.685) an outdoor space: nothing to say
                told.append({"room": guid, "name": room.name, "state": finish.NONE, "coverings": len(made)})
                continue
            if pf.for_use(room.use, profiles) is None:
                without += 1
                issue(room, "no_profile", "info")
            else:
                counts[finish.NONE] += 1
                issue(room, "unfinished", "info")
            told.append({"room": guid, "name": room.name, "state": finish.NONE, "coverings": len(made)})
            continue
        profile = pf.with_options(base, kept.get("options") or {})
        laid, ceiling, meets = finish.false_ceiling(found, profile, over)
        jobs, _zones = finish.plan(found, laid, datums.get(found.info["storey"], profile.floor))
        change = finish.compare(guid, profile, kept.get("options") or {}, jobs, made)
        finish.compare_ceiling(change, ceiling, ceilings.get(guid, []))
        state = finish.CURRENT if change.idle else finish.STALE
        counts[state] += 1
        told.append({"room": guid, "name": room.name, "state": state, "profile": base.key,
                     "profile_name": _name(base.names), "coverings": len(made), "new": len(change.create),
                     "gone": len(change.remove), "changed": len(change.retile), "by_hand": len(change.by_hand),
                     "locked": sum(1 for m in made if m.locked)})
        if state == finish.STALE:
            issue(room, "stale", "warning", [m.guid for m in change.remove + change.ceiling_remove],
                  new=len(change.create) + int(change.ceiling_create),
                  gone=len(change.remove) + len(change.ceiling_remove), changed=len(change.retile))
        for m in meets:                                 # (0.697) what its false ceiling meets: said, never solved
            issue(room, m["code"], "warning", m["elements"], **_meet_words(m["data"]))
        if change.ceiling_held and ceiling is not None and not change.ceiling_kept and not change.ceiling_by_hand:
            issue(room, "false_ceiling_held", "info", [m.guid for m in change.ceiling_held])
        if found.open_sides:
            issue(room, "open_sides", "info", n=found.open_sides)
        ids = {}
        for m in made:
            ids.setdefault(m.stamp["id"], []).append(m.guid)
        for same in ids.values():
            if len(same) > 1:
                issue(room, "duplicate", "error", same, n=len(same))
        for m in change.held:                           # (a locked one that is no zone of the plan any more)
            over = sum(finish.shared(m.stamp.get("rect") or (), job.rect) for job in jobs if job.host)
            if over > SHARED_MOST:
                issue(room, "locked_over", "warning", [m.guid], area=_m(over))
    sheets, used = _sheets(doc), {}                     # (0.695) the materials of these finishes with no sheet
    for guid in rooms:
        for m in there.get(guid, []):
            params = doc.ifc.tiled_params(m.guid)             # (0.696: the material it has now)
            used.setdefault(params["material"], []).append(m.guid)
            for material, _depth in params.get("under") or ():
                used.setdefault(material, []).append(m.guid)
    for material, guids in sorted(used.items()):
        if material not in sheets:
            issues.append({"room": "", "room_name": "", "code": "material_unspecified", "level": "info",
                           "elements": list(dict.fromkeys(guids)), "data": {"material": material},
                           "text": t("finish.issue.material_unspecified", material=_material_name(material))})
    levels = {level: sum(1 for i in issues if i["level"] == level) for level in ("error", "warning", "info")}
    if p["fail_on"] == "stale" and counts[finish.STALE]:
        raise CommandError("failed_check", t("finish.check_failed", n=counts[finish.STALE]))
    return {"rooms": told, "checked": len(told), "current": counts[finish.CURRENT], "stale": counts[finish.STALE],
            "unfinished": counts[finish.NONE], "without_profile": without, "errors": levels["error"],
            "warnings": levels["warning"], "infos": levels["info"], "issues": issues[:ISSUES_MOST]}


# ---------------------------------------------------------------- quantities

_SUMS = ("net", "gross", "buy", "joints_m", "glue_kg", "grout_kg", "length")
_COUNTS = ("coverings", "pieces", "whole", "cut")


@command("doc.finish.quantities", ("Quantidades dos acabamentos", "Finish quantities"), "finishing",
         read_only=True, params={"rooms": _GUIDS, "storeys": _GUIDS, "selected": {"type": "boolean"}})
def _quantities(doc, p, context):
    """What the finishes AutoFinishing made take, room by room and finish by finish, and together: the area laid
    (net: the openings taken off), the zones' rectangles (gross), the area to buy (every cut piece a whole one — no
    breakage margin, no packs), the pieces whole and cut, the joints, the glue and the grout (by a generic figure,
    not a product's yield), a skirting's length. A seamless finish (paint, render): its area only — what it takes
    depends on the product's yield, which the material does not have: it is said not known, never guessed.
    (0.695) Where the material's technical sheet gives a yield, the product consumed (a paint's, a layer's); where
    it gives a unit price and a unit, the estimated cost — the price times the quantity in that unit (m² to buy,
    m of skirting, pieces, kg or l consumed); otherwise not known, and said. It changes nothing."""
    from . import bim
    _facts, rooms = _asked(doc, p)
    there = finish.existing(doc)
    told, totals, under = [], {}, {}
    for guid in rooms:
        made = there.get(guid, [])
        if not made:
            continue
        each, _total = bim.covering_quantities(doc, [m.guid for m in made])
        for m in made:                                  # (0.689) the layers under them: their area, by material
            for material, depth in doc.ifc.tiled_params(m.guid).get("under") or ():
                row = under.setdefault((material, round(depth, 5)), {
                    "material": material, "material_name": _material_name(material), "thickness": depth,
                    "area": 0.0, "coverings": 0, "consumption": None, "layer": True})
                row["area"] += float(doc.ifc.tiled_face(m.guid)[1].area)
                row["coverings"] += 1
        for m in made:                                  # (laid: the face covered — the pieces and their joints)
            if m.guid in each:
                each[m.guid]["face"] = float(doc.ifc.tiled_face(m.guid)[1].area)
        rows = {}
        for m in made:
            q = each.get(m.guid)
            if q is None:
                continue
            fin = cf.finish(m.finish)
            seamless = doc.ifc.tiled_params(m.guid)["layout"]["pattern"] == "continuo"
            role = m.stamp.get("role") or ""
            for key, into in (((role, m.finish), rows), (m.finish, totals)):
                row = into.setdefault(key, dict({k: 0.0 for k in _SUMS}, **{k: 0 for k in _COUNTS}))
                material = doc.ifc.tiled_params(m.guid)["material"]     # (0.696: a replaced one: the new)
                row.update(finish=m.finish, finish_name=finish.finish_name(m.finish), seamless=seamless,
                           material=material, material_name=_material_name(material))
                if into is rows:
                    row["role"] = role
                row["coverings"] += 1
                row["net"] += q["face"]
                row["gross"] += float(m.stamp.get("gross") or 0.0)
                if seamless:
                    continue
                row["buy"] += q["buy_area"]
                for k in ("joints_m", "glue_kg", "grout_kg"):
                    row[k] += q[k]
                for k in ("pieces", "whole", "cut"):
                    row[k] += q[k]
                if role == pf.SKIRTING and fin.h > 1e-6:
                    row["length"] += q["face"] / fin.h
        info = doc.ifc.space_info(guid) or {}
        told.append({"room": guid, "name": info.get("name") or "",
                     "rows": sorted(rows.values(), key=lambda r: (pf.ROLES.index(r["role"]) if r["role"] in pf.ROLES
                                                                  else 9, r["finish"]))})
    total_rows = sorted(totals.values(), key=lambda r: r["finish"])
    sheets = _sheets(doc)                               # (0.695) what the materials' sheets say
    for row in total_rows + [r for room in told for r in room["rows"]]:
        if row["seamless"]:                             # (no yield: not known — never a guess)
            for k in ("buy", "pieces", "whole", "cut", "joints_m", "glue_kg", "grout_kg"):
                row[k] = None
            _priced(row, sheets.get(row["material"], ()), {"m2": row["net"], "m2_laid": row["net"]})
            continue
        amounts = {"m2": row["buy"], "un": row["pieces"], "m2_laid": row["net"]}
        if row.get("length"):
            amounts["m"] = row["length"]
        _priced(row, sheets.get(row["material"], ()), amounts)
    layers = sorted(under.values(), key=lambda r: (r["material"], r["thickness"]))
    for row in layers:
        _priced(row, sheets.get(row["material"], ()), {"m2": row["area"], "m2_laid": row["area"]})
    ceilings = _ceiling_rows(doc, rooms)                # (0.697) the false ceilings, by system
    for row in ceilings:
        amounts = {"m2": row["buy"] if row["buy"] is not None else row["area"]}
        if row["pieces"] is not None:
            amounts["un"] = row["pieces"]
        _priced(row, sheets.get(row["material"], ()), amounts)
    priced = [r for r in total_rows + layers + ceilings if r["cost"]["cost"] is not None]
    notes = []
    if any((r.get("seamless") or r.get("layer")) and r["consumption"] is None for r in total_rows + layers):
        notes.append("yield_missing")               # (a paint's, a layer's consumption: its product's — not known)
    if any(not r["seamless"] and (r["glue_kg"] or r["grout_kg"]) for r in total_rows):
        notes.append("generic_figures")
    if priced:
        notes.append("estimated_cost")
    return {"rooms": told, "totals": total_rows, "counted": len(told), "layers": layers, "ceilings": ceilings,
            "net": sum(r["net"] for r in total_rows), "gross": sum(r["gross"] for r in total_rows),
            "coverings": sum(r["coverings"] for r in total_rows), "notes": notes,
            "cost": sum(r["cost"]["cost"] for r in priced) if priced else None,
            "cost_rows": len(priced), "unpriced": [r["material_name"] for r in total_rows + layers + ceilings
                                                   if r["cost"]["cost"] is None]}


def _ceiling_rows(doc, rooms):
    """(0.697) The false ceilings AutoFinishing made in these rooms, a row a system and material: the area, the
    perimeter (its trim), a modular one's tiles whole and cut and the area to buy (a cut tile a whole one)."""
    from ..core import ceilings as core_ceilings
    there = finish.existing_ceilings(doc)
    rows = {}
    for guid in rooms:
        for m in there.get(guid, []):
            q = finish.ceiling_quantities(doc, m.guid)
            key = (m.stamp.get("finish") or "", q["material"])
            row = rows.setdefault(key, {"finish": key[0], "finish_name": finish.finish_name(key[0]),
                                        "material": key[1], "material_name": _material_name(key[1]),
                                        "ceilings": 0, "area": 0.0, "perimeter": 0.0, "pieces": None,
                                        "whole": None, "cut": None, "buy": None, "seamless": False})
            row["ceilings"] += 1
            row["area"] += q["area"]
            row["perimeter"] += q["perimeter"]
            if q["pieces"] is not None:
                for k in ("pieces", "whole", "cut"):
                    row[k] = (row[k] or 0) + q[k]
                row["buy"] = (row["buy"] or 0.0) + q["pieces"] * core_ceilings.TILE ** 2
    return sorted(rows.values(), key=lambda r: (r["finish"], r["material"]))


# ---------------------------------------------------------------- comparing where the tiles start (0.698)

@command("doc.finish.tiling", ("Comparar paginações", "Compare tile layouts"), "finishing", read_only=True,
         params={"rooms": _GUIDS, "storeys": _GUIDS, "selected": {"type": "boolean"}})
def _tiling(doc, p, context):
    """For each room's floor (these rooms, those of these storeys, or all; its finish as laid, else its profile's),
    where the tiles would start by each priority — continuity (the storey's grid), least waste, fewest cuts,
    symmetric, aligned with the doors, with the equipment, best visual composition — and what each gives: whole
    and cut pieces, the narrowest cut, the area to buy and what is left over, how symmetric, what it is aligned with.
    The cuts narrower than the finish's minimum are left out first. It changes nothing: to use one, «Aplicar
    acabamentos» with that «Paginação»."""
    from ..core import tiling as tl
    facts, rooms = _asked(doc, p)
    known, _wrong = furnish.library()
    cf.load_library()
    doc.ifc.load_custom_finishes()
    profiles = fl.all_profiles()
    there = finish.existing(doc)
    datums = finish.FloorDatums(doc)
    told = []
    for guid in rooms:
        found = finish.read(doc, guid, facts, known)
        if found is None or found.info.get("external"):
            continue
        laid = next((m.finish for m in there.get(guid, []) if m.stamp.get("role") == pf.FLOOR), None)
        kept = finish.room_stamp(doc, guid)
        base = profile_of(found.room, kept, profiles)[0] if kept else pf.for_use(found.room.use, profiles)
        key = laid or (pf.with_options(base, (kept or {}).get("options") or {}).floor if base else "")
        if not key or key not in cf.FINISHES or cf.finish(key).pattern == "continuo":
            continue
        info = found.info
        try:
            surface = tlay.Surface(info["outline"], tl.layout(cf.finish(key).layout()),
                                   [h for h in info["holes"] if len(h) >= 3], finish.floor_anchors(found))
        except (tl.LayoutError, ValueError):
            continue
        rows = []
        start = datums.get(info["storey"], key) or finish.auto_start(info["outline"], key)
        if start is not None:                           # (continuity: the storey's grid, as it is laid now)
            u = start[0] * surface.ux + start[1] * surface.uy
            v = start[0] * surface.vx + start[1] * surface.vy
            rows.append(dict(surface.measure(u, v).as_dict(), priority=tlay.CONTINUITY, used=tlay.CONTINUITY,
                             name=_name(tlay.NAMES[tlay.CONTINUITY])))
        for priority, choice in tlay.compare(surface).items():
            if choice is not None:
                rows.append(dict(choice.as_dict(), name=_name(tlay.NAMES[priority])))
        told.append({"room": guid, "name": found.room.name, "finish": key, "finish_name": finish.finish_name(key),
                     "options": rows, "anchors": {k: sum(1 for a in surface.anchors if a.kind == k)
                                                  for k in tlay.ANCHORED}})
    return {"rooms": told, "compared": len(told)}


# ---------------------------------------------------------------- replacing a material (0.696)

_MATERIAL = {"type": "string", "maxLength": 120}
_COVERING_KEYS = (("Material", "material"), ("MaterialCama", "bed_material"), ("Junta", "grout"))


def material_key(text):
    """A material of the project by its key or its name (either language, case and spaces ignored); None."""
    from ..ifc import catalog
    text = " ".join(str(text or "").split())
    if text in catalog.MATERIALS:
        return text
    low = text.lower()
    return next((k for k, m in catalog.MATERIALS.items()
                 if low and low in (" ".join((m.name_pt or "").split()).lower(),
                                    " ".join((m.name_en or "").split()).lower())), None)


def _coverings(ifc):
    from ..ifc.tiled_coverings import KIND
    return [e.GlobalId for e in ifc.file.by_type("IfcCovering") if ifc._params(e).get("Elemento") == KIND]


def _covering_change(ifc, guid, old, new):
    """What set_tiled_covering is given to make a Revestimento's `old` material `new` ({} : it has none of it)."""
    params = ifc.tiled_params(guid)
    out = {}
    for _raw, key in _COVERING_KEYS:
        if params.get(key) == old:
            out[key] = new
    under = params.get("under") or []
    if any(m == old for m, _t in under):
        out["under"] = [(new if m == old else m, t) for m, t in under]
    return out


def _sheet_kind(key):
    from ..ifc import catalog
    m = catalog.MATERIALS.get(key)
    return ms.as_dict(getattr(m, "sheet", ())).get("kind") if m is not None else None


def _replace_plan(doc, p):
    """(old, new, where, [covering GlobalId], [other element GlobalId], remember) — or a CommandError."""
    import ifcopenshell.util.element
    from . import project_types
    from ..ifc import catalog
    old, new = material_key(p.get("old")), material_key(p.get("new"))
    for asked, found in ((p.get("old"), old), (p.get("new"), new)):
        if found is None:
            raise CommandError("invalid_params", t("matswap.err.unknown", name=asked or "?"))
    if old == new:
        raise CommandError("invalid_params", t("matswap.err.same", name=_material_name(old)))
    where = p.get("where") or "all"
    only = None
    if p.get("rooms") or p.get("selected"):            # (the Revestimentos of these rooms, or these Revestimentos)
        if not p.get("rooms"):
            raise CommandError("precondition", t("matswap.need_selection"))
        only = set()
        there = finish.existing(doc)
        for guid in p["rooms"]:
            e = doc.ifc.by_guid(guid)
            if e is not None and e.is_a("IfcCovering"):
                only.add(guid)
            only.update(m.guid for m in there.get(guid, []))
        where = "finishes"
    coverings = [g for g in _coverings(doc.ifc) if (only is None or g in only)
                 and _covering_change(doc.ifc, g, old, new)]
    others = []
    if where == "all" and only is None:
        found = project_types.find_material(doc.ifc, catalog.MATERIALS[old])
        if found is not None:
            skip = set(coverings)
            others = sorted({e.GlobalId for e in ifcopenshell.util.element.get_elements_by_material(
                doc.ifc.file, found) if getattr(e, "GlobalId", None) in doc.objects and e.GlobalId not in skip})
    return old, new, where, coverings, others, only is None


def _replace_summary(doc, old, new, where, coverings, others, remember):
    notes = []
    kind = _sheet_kind(new)
    if kind is None:
        notes.append("new_unspecified")
    elif kind == "generico":
        notes.append("new_generic")
    return {"old": old, "old_name": _material_name(old), "new": new, "new_name": _material_name(new),
            "where": where, "coverings": len(coverings), "elements": len(others), "remembered": remember,
            "changed": list(coverings) + list(others), "notes": notes}


def _replace_preview(doc, p):
    old, new, where, coverings, others, remember = _replace_plan(doc, p)
    return dict(_replace_summary(doc, old, new, where, coverings, others, remember),
                would_change=bool(coverings or others or (remember and doc.ifc.material_swaps().get(old) !=
                                                          (new, where))))


@command("doc.material.replace", ("Substituir materiais", "Replace materials"), "finishing",
         preview=_replace_preview, required=("old", "new"),
         params={"old": _MATERIAL, "new": _MATERIAL,
                 "where": {"type": "string", "enum": ["all", "finishes"], "default": "all"},
                 "rooms": _GUIDS, "selected": {"type": "boolean"}})
def _replace(doc, p, context):
    """A material of the project replaced by another (by key or name) — a generic one of the study by a product,
    for instance: where "all", in every element that has it (the layers of the types and of the elements, the
    Revestimentos, the shapes' colours) and in every one made from now on; "finishes", in the Revestimentos only
    (those there and those AutoFinishing makes from now on); rooms (or Revestimentos) given, in theirs only, now
    only. The quantities, the costs and the checks then read the new one's sheet. One undo step; nothing to do: no
    step. The old material stays in the project (the Materials panel can remove it once nothing uses it)."""
    from .document import IfcCommand
    from ..ifc import catalog
    from . import project_types
    old, new, where, coverings, others, remember = _replace_plan(doc, p)
    swap_now = remember and doc.ifc.material_swaps().get(old) != (new, where)
    out = _replace_summary(doc, old, new, where, coverings, others, remember)
    if not coverings and not others and not swap_now:
        out["changed"] = []
        return dict(out, nothing=True)
    language = lang()
    changes = {g: _covering_change(doc.ifc, g, old, new) for g in coverings}

    def action(ifc):
        if remember:
            ifc.set_material_swap(old, new, where)
        for guid, change in changes.items():
            ifc.set_tiled_covering(guid, lang=language, **change)
        if remember and where == "all":                 # (the types too, those with no element yet)
            was = project_types.find_material(ifc, catalog.MATERIALS[old])
            if was is not None:
                ifc.replace_material_refs(was, ifc._material(new, language))
        if others:
            ifc.fill_ifc_data(list(others))                 # (their U and the like, from the new one's data)

    doc.execute(IfcCommand(t("matswap.cmd"), action, changed=list(coverings) + list(others)))
    return out


# ---------------------------------------------------------------- the finish plans (0.690)

@command("doc.finish.plans", ("Plantas de acabamentos", "Finish plans"), "finishing",
         params={"storeys": _GUIDS, "paper": {"type": "string", "default": "A3", "maxLength": 8},
                 "template": {"type": "string", "default": "full", "maxLength": 20}})
def _plans_sheets(doc, p, context):
    """The finish plan of each storey with rooms AutoFinishing finished (the storeys given, or all) — the plan with
    the rooms filled by their floor's finish, each room's codes (P floor, Rd skirting, R walls, T ceiling), the
    floors' legend — on a sheet of its own, and the finishes schedule (a row a code: the finish and its
    thickness, the rooms, the area laid) on another. A sheet already there is not made again; a plan already made
    gets its rectangle brought up to date. One undo step. Fails when no room was finished."""
    from . import finish_plans
    from . import sheets as sheets_model
    if p["paper"] not in sheets_model.PAPERS:
        raise CommandError("invalid_params", "paper must be one of: {}".format(", ".join(sheets_model.PAPERS)))
    if p["template"] not in sheets_model.TEMPLATES:
        raise CommandError("invalid_params", "template must be one of: {}".format(", ".join(sheets_model.TEMPLATES)))
    there = finish.existing(doc)
    finished = {doc.ifc.space_storey(room) for room in there}
    wanted = set(p.get("storeys") or ())
    storeys = [(g, n) for g, n, _z in sorted(doc.storeys(), key=lambda s: s[2])
               if g in finished and (not wanted or g in wanted)]
    if not storeys:
        raise CommandError("precondition", t("finish.plan.none"))
    made = finish_plans.make(doc, storeys, p["paper"], p["template"])
    table = finish_plans.codes(doc, there)
    per_room = finish_plans.room_codes(doc, there, table)
    names = {}
    for room in there:
        info = doc.ifc.space_info(room) or {}
        names[room] = info.get("name") or "?"
    rows = []
    for (g, key), code in sorted(table.items(), key=lambda kv: (finish_plans.GROUPS.index(kv[0][0]),
                                                                int(kv[1][len(kv[0][0]):]))):
        rooms = sorted({names[r] for r, groups in per_room.items() if code in groups.get(g, ())})
        rows.append({"code": code, "group": g, "finish": key, "finish_name": finish.finish_name(key),
                     "rooms": rooms})
    return dict(made, storeys=[n for _g, n in storeys], codes=rows,
                rooms={names.get(r, "?"): finish_plans.tag_words(groups) for r, groups in per_room.items()})


# ---------------------------------------------------------------- the interior elevations (0.699)

@command("doc.finish.elevations", ("Alçados interiores", "Interior elevations"), "finishing",
         params={"rooms": _GUIDS, "storeys": _GUIDS, "selected": {"type": "boolean"},
                 "paper": {"type": "string", "default": "A3", "maxLength": 8},
                 "template": {"type": "string", "default": "full", "maxLength": 20}})
def _elevations_sheets(doc, p, context):
    """The interior elevations of each room AutoFinishing finished (these rooms, those of these storeys, or all):
    an elevation of each wall, seen from inside (lettered A, B, C… from the one facing south), with its finishes
    in their codes' colours, their codes, the heights where they change — on a sheet of the room's with its
    finishes table; their marks on the room's finish plan. A sheet already there is not made again; elevations
    already made are brought up to date. One undo step. Fails when no room was finished."""
    from . import finish_elevations
    from . import sheets as sheets_model
    if p["paper"] not in sheets_model.PAPERS:
        raise CommandError("invalid_params", "paper must be one of: {}".format(", ".join(sheets_model.PAPERS)))
    if p["template"] not in sheets_model.TEMPLATES:
        raise CommandError("invalid_params", "template must be one of: {}".format(", ".join(sheets_model.TEMPLATES)))
    _facts, rooms = _asked(doc, p)
    there = finish.existing(doc)
    rooms = [r for r in rooms if there.get(r)]
    made = finish_elevations.make(doc, rooms, p["paper"], p["template"]) if rooms else None
    if not made or not made["rooms"]:
        raise CommandError("precondition", t("finish.elev.none"))
    return made


# ---------------------------------------------------------------- clear

@command("doc.finish.clear", ("Tirar os acabamentos automáticos", "Remove the automatic finishes"), "finishing",
         params={"rooms": _GUIDS, "storeys": _GUIDS, "selected": {"type": "boolean"}})
def _clear(doc, p, context):
    """The Revestimentos AutoFinishing made, taken away (these rooms, these storeys, or all). Those the architect
    locked, or gave another finish, stay. One undo step; nothing to take: none."""
    from .document import IfcCommand
    _facts, rooms = _asked(doc, p)
    there = finish.existing(doc)
    ceilings = finish.existing_ceilings(doc)            # (0.697) its false ceilings too
    remove, kept_changed, kept_locked, marks = [], 0, 0, []
    for guid in rooms:
        made = there.get(guid, []) + ceilings.get(guid, [])
        for m in made:
            if m.locked:
                kept_locked += 1
            elif m.by_hand:
                kept_changed += 1
            else:
                remove.append(m.guid)
        if finish.room_stamp(doc, guid) is not None:
            marks.append((guid, not any(m.locked or m.by_hand for m in made)))
    if remove or marks:
        def action(ifc):
            for guid, bare in marks:
                ifc._set_params(ifc.by_guid(guid), {finish.STAMP: ""})
                if bare:
                    ifc.set_space_data(guid, finishes={key: "" for key in finish.PSET.values()})
            if remove:
                ifc.remove(list(remove))

        doc.execute(IfcCommand(t("finish.cmd_clear"), action, touched=[g for g, _b in marks], plan=False))
    return {"removed": remove, "objects": len(remove), "kept_changed": kept_changed, "kept_locked": kept_locked,
            "rooms": len(marks)}


# ---------------------------------------------------------------- lock

@command("doc.finish.lock", ("Trancar acabamentos", "Lock finishes"), "finishing",
         params={"elements": _GUIDS, "locked": {"type": "boolean", "default": True},
                 "selected": {"type": "boolean"}})
def _lock(doc, p, context):
    """Revestimentos AutoFinishing made locked as they are (locked false: unlocked): `doc.finish.rooms` leaves
    them — whatever the profile asks for after — and `doc.finish.clear` leaves them. elements: the Revestimentos —
    or rooms: every one of the program's in them. One made by hand needs no lock: it is never touched — said, not
    changed. One undo step; nothing to change: none."""
    on = bool(p["locked"])
    ours, by_hand, other = lock_targets(doc, p.get("elements") or ())
    if not ours and not by_hand:
        raise CommandError("precondition", t("finish.lock.need" if on else "finish.lock.need_unlock"))
    changed = finish.set_locked(doc, ours, on, t("finish.cmd_lock" if on else "finish.cmd_unlock"))
    return {"changed": changed, "locked": on, "coverings": len(ours), "already": len(ours) - len(changed),
            "by_hand": len(by_hand), "other": other,
            "names": [getattr(doc.get(g), "name", "") or "?" for g in changed]}


def lock_targets(doc, elements):
    """What a lock asked of these elements is for: ([the program's Revestimentos], [Revestimentos made by hand:
    they need none], how many are something else). A room among them: every one the program made for it."""
    wanted = list(dict.fromkeys(elements or ()))
    ours, by_hand, other = [], [], 0
    there = None
    for guid in wanted:
        e = doc.ifc.by_guid(guid)
        if e is None:
            other += 1
        elif e.is_a("IfcSpace"):
            if there is None:
                there = finish.existing(doc)
                for room, made in finish.existing_ceilings(doc).items():      # (0.697) its false ceiling too
                    there.setdefault(room, []).extend(made)
            ours += [m.guid for m in there.get(guid, []) if m.guid not in ours]
        elif e.is_a("IfcCovering") and doc.ifc._params(e).get("Elemento") in (finish.KIND, finish.CEILING):
            if finish.stamp_of(doc.ifc, e) is None:
                by_hand.append(guid)
            elif guid not in ours:
                ours.append(guid)
        else:
            other += 1
    return ours, by_hand, other
