"""(0.700) AutoFinishing's conceptual mode (docs/ARQSYNTH_AUTOFINISHING.md §8, the request's §23): the rooms of the
Concept — still rectangles on the board — given their finishes before the BIM is generated, and looked at as they
would be: the floor's finish, its colour and its pattern, the dominant material, an accent wall, the areas estimated.

- What the architect chooses is kept by the room (Space.finish): the AutoFinishing profile (the program's or his
  own), a floor of its own over the profile's, an accent wall (a side of the room's rectangle and its finish).
- `survey` works the finishes out with the same zone engine as the BIM (core/finish/zones) on the room as the
  generation will make it: its outline between the faces of its walls, its doors and windows where they will be
  (model/concept_furnish.read), the equipment of its furniture study when it has an up-to-date one. The areas are an
  estimate of the study — the BIM works them out again from the real walls.
- After «Gerar BIM» the rooms generated from them are finished by doc.finish.rooms with what each room kept —
  nothing has to be chosen again —, and the areas of the model are set beside the estimate (concept_finish_commands).

Nothing here changes a wall, an opening or a room's limits; nothing is said of a material's performance."""

from ..core import covering_finishes as cf
from ..core.concept import floors as floors_core
from ..core.concept.data import COMPASS, SIDES
from ..core.concept.validate import INFO, WARNING, Issue
from ..core.finish import library as fl
from ..core.finish import profiles as pf
from ..core.finish import zones as zn
from ..i18n import lang
from . import concept_bim, concept_furnish

PROBE = 0.02                    # m: how far past a side of a room a wall is looked for
ON = 0.02                       # m: an opening's jamb this near a wall's side is on it
FLOOR_PATTERNS = ("ceramico", "pedra", "madeira", "continuo", "proprio")   # the finish groups a floor may be of
ACCENT_USUAL = "papel_parede"    # an accent wall's finish when only its side was chosen (the architect's to change)
NOT_FLOOR = ("pintura_branca", "reboco_pintado", "etics", "papel_parede", "gesso_cartonado")


def _name(pair):
    pair = list(pair or ()) + ["", ""]
    return pair[0 if lang() == "pt" else 1] or pair[0]


def finish_name(key):
    from .finish import finish_name as name
    return name(key)


def colour(key):
    """'#rrggbb' of a finish: its material's colour in the catalogue (grey when it has none)."""
    from ..ifc import catalog
    found = cf.FINISHES.get(key)
    spec = catalog.MATERIALS.get(found.material) if found is not None else None
    rgb = getattr(spec, "color", None) or (0.75, 0.75, 0.75)
    return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, int(round(float(c) * 255)))) for c in rgb[:3]))


def floor_finishes():
    """[key] of the finishes a floor may be laid with (the catalogue's, less paints, renders, boards, trims)."""
    return [k for k, f in cf.FINISHES.items() if f.group in FLOOR_PATTERNS and k not in NOT_FLOOR]


def wall_finishes():
    """[key] of the finishes an accent wall may have (the catalogue's, less the trims)."""
    return [k for k, f in cf.FINISHES.items() if f.group != "remate"]


def profiles():
    """{key: Profile}: the program's and the architect's (core/finish/library), the finishes of his own read."""
    cf.load_library()
    return fl.all_profiles()


# ---------------------------------------------------------------- the sides of a room

def side_dir(concept, side):
    """Degrees on the project's plan (from its +x, anticlockwise) where a room's side (data.SIDES) looks out."""
    return (pf.SIDES[side] + float(concept.frame.angle)) % 360.0


def side_wind(concept, side):
    """The wind a room's side looks to (data.COMPASS), from where north is on the site."""
    turn = (float(concept.site.north) - pf.SIDES[side]) % 360.0      # clockwise from north
    return COMPASS[int(round(turn / 45.0)) % len(COMPASS)]


def options_of(concept, kept):
    """The options doc.finish.rooms is given for a room that kept these choices: its profile, its floor, its
    accent wall (the way its face looks on the project's plan)."""
    out = {"profile": kept.get("profile") or ""}
    if kept.get("floor"):
        out["floor"] = kept["floor"]
    if kept.get("accent") and kept.get("accent_side") in SIDES:
        out["accent"] = kept["accent"]
        out["accent_dir"] = round(side_dir(concept, kept["accent_side"]), 3)
    return out


def profile_for(concept, kept, known=None):
    """(the profile a room's choices make — the profile with its floor and its accent wall —, the profile as it
    is) or (None, None): the profile is not there any more."""
    known = known if known is not None else profiles()
    base = known.get(kept.get("profile") or "")
    if base is None:
        return None, None
    options = options_of(concept, kept)
    options.pop("profile", None)
    return pf.with_options(base, options), base


def chosen(concept):
    """{room uid: what it kept} of the rooms given finishes."""
    return {uid: s.finish for uid, s in concept.spaces.items() if s.finish and s.finish.get("profile")}


def floor_has_profile(concept, space, known=None):
    """Whether a room's floor is its finishes' (the profile lays one): the Concept's own floor (0.663) is then not
    made for it — the profile's is laid by AutoFinishing, never two floors over each other."""
    kept = space.finish or {}
    if not kept.get("profile") or space.exterior:
        return False
    if kept.get("floor"):
        return kept["floor"] != pf.NONE
    profile, _base = profile_for(concept, kept, known)
    return bool(profile is not None and profile.floor)


# ---------------------------------------------------------------- the estimate

def _stretches(room, height):
    pts = [tuple(map(float, c)) for c in list(room.polygon.exterior.coords)[:-1]]    # (anticlockwise)
    return [zn.Stretch(k, pts[k], pts[(k + 1) % len(pts)], height) for k in range(len(pts))]


def _along(stretch, point):
    """How far along a stretch a point is, or None when it is not on it."""
    (ax, ay), (bx, by) = stretch.a, stretch.b
    length = stretch.length
    if length < 1e-9:
        return None
    ux, uy = (bx - ax) / length, (by - ay) / length
    dx, dy = point[0] - ax, point[1] - ay
    u = dx * ux + dy * uy
    if abs(-dx * uy + dy * ux) > ON or u < -ON or u > length + ON:
        return None
    return min(max(u, 0.0), length)


def _openings(room, stretches):
    """{stretch index: [(u0, u1, z0, z1)]} of the room's doors and windows on its walls."""
    out = {}
    for o in room.openings:
        for s in stretches:
            ua, ub = _along(s, o.a), _along(s, o.b)
            if ua is not None and ub is not None and abs(ub - ua) > 0.05:
                z0 = 0.0 if o.kind == "door" else float(o.sill)
                out.setdefault(s.index, []).append((min(ua, ub), max(ua, ub), z0, float(o.head)))
                break
    return out


def _things(concept, uid, states):
    """[zones.Thing] of a room's furniture study, when it has one up to date (its equipment: the zones it asks)."""
    space = concept.spaces[uid]
    if states.get(uid) != concept_furnish.CURRENT:
        return []
    x0, y0 = space.box()[:2]
    out = []
    for k, piece in enumerate(space.furnish.get("pieces") or ()):
        ring = tuple((x0 + float(p[0]), y0 + float(p[1])) for p in piece.get("ring") or ())
        if len(ring) < 3:
            continue
        base = float(piece.get("base") or 0.0)
        out.append(zn.Thing("p{}".format(k), str(piece.get("piece") or ""), ring, base,
                            base + float(piece.get("height") or 0.0), _name(piece.get("names"))))
    return out


def survey(concept, uids=None, topo=None):
    """{room uid: what its finishes are, estimated} of the rooms given finishes (these, or all) that are indoor
    regular rooms:
    {room, name, use, profile, profile_name, own (the architect's profile), other_use, floor {finish, name, colour,
    pattern, w, h, area} | None, areas [{role, finish, finish_name, net, length}], walls (m²), ceiling (m²),
    dominant {finish, name, colour}, accent {finish, name, colour, side, wind, walls, area, lines} | None, things,
    equipment (its zones estimated with a furniture study), outline, notes} — the outline in the Concept's frame.
    A room whose profile is not there any more: {room, name, profile, gone: True}."""
    wanted = chosen(concept)
    if uids is not None:
        wanted = {uid: k for uid, k in wanted.items() if uid in uids}
    if not wanted:
        return {}
    topo = topo if topo is not None else concept_bim._topo_of(concept)
    rooms = concept_furnish.read(concept, topo, set(wanted))
    walls = [box for _run, box in floors_core.bands(concept, topo, concept_bim.thickness_of)] if rooms else []
    states = concept_furnish.states(concept, topo) if any(concept.spaces[u].furnish for u in wanted) else {}
    known = profiles()
    out = {}
    for uid, kept in sorted(wanted.items()):
        space = concept.spaces[uid]
        room = rooms.get(uid)
        if room is None:
            continue
        profile, base = profile_for(concept, kept, known)
        if profile is None:
            out[uid] = {"room": uid, "name": space.name or uid, "profile": kept.get("profile"), "gone": True}
            continue
        out[uid] = _estimate(concept, uid, room, kept, profile, base, _things(concept, uid, states), walls)
    return out


def _faces(stretches, walls):
    """The stretches that are a wall's face: just past their middle, outwards, a wall stands (an open side — a
    boundary with no wall — has none: no wall's finish on it, as the BIM)."""
    out = []
    for s in stretches:
        (ax, ay), (bx, by) = s.a, s.b
        length = s.length
        if length < 1e-9:
            continue
        px = (ax + bx) / 2.0 + (by - ay) / length * PROBE      # (the room on the left: outwards is the right)
        py = (ay + by) / 2.0 - (bx - ax) / length * PROBE
        if any(x0 - 1e-9 <= px <= x1 + 1e-9 and y0 - 1e-9 <= py <= y1 + 1e-9 for x0, y0, x1, y1 in walls):
            out.append(s)
    return out


def _estimate(concept, uid, room, kept, profile, base, things, walls=None):
    space = concept.spaces[uid]
    height = float(room.height)
    if profile.false_height is not None and profile.false_height < height:
        height = float(profile.false_height)
    every = _stretches(room, height)
    stretches = _faces(every, walls) if walls is not None else every
    by_index = {s.index: s for s in stretches}
    holes = _openings(room, stretches)
    zones = zn.room_zones(profile, stretches, things)
    floor_area = float(room.polygon.area)
    sums, accent_walls = {}, set()
    for zone in zones:
        if zone.role in (pf.FLOOR, pf.CEILING):
            net = floor_area
        else:
            cut = 0.0
            for u0, u1, z0, z1 in holes.get(zone.stretch, ()):
                du = min(u1, zone.u1) - max(u0, zone.u0)
                dz = min(z1, zone.z1) - max(z0, zone.z0)
                if du > 0 and dz > 0:
                    cut += du * dz
            net = max(zone.gross - cut, 0.0)
            if profile.accent and zone.finish == profile.accent and zn.is_accent(profile, by_index[zone.stretch]):
                accent_walls.add(zone.stretch)
        row = sums.setdefault((zone.role, zone.finish), {"role": zone.role, "finish": zone.finish,
                                                         "finish_name": finish_name(zone.finish), "net": 0.0,
                                                         "length": 0.0})
        row["net"] += net
        if zone.role == pf.SKIRTING and zone.height > 1e-6:
            row["length"] += net / zone.height
    areas = sorted(sums.values(), key=lambda r: (pf.ROLES.index(r["role"]), r["finish"]))
    for row in areas:
        row["net"], row["length"] = round(row["net"], 3), round(row["length"], 3)
    walls = sum(r["net"] for r in areas if r["role"] not in (pf.FLOOR, pf.CEILING))
    ceiling = sum(r["net"] for r in areas if r["role"] == pf.CEILING)
    floor = None
    if profile.floor:
        f = cf.finish(profile.floor)
        floor = {"finish": profile.floor, "name": finish_name(profile.floor), "colour": colour(profile.floor),
                 "pattern": f.pattern, "w": float(f.w), "h": float(f.h), "area": round(floor_area, 3),
                 "own": bool(kept.get("floor"))}
    by_finish = {}
    for row in areas:
        by_finish[row["finish"]] = by_finish.get(row["finish"], 0.0) + row["net"]
    top = max(sorted(by_finish), key=lambda k: by_finish[k]) if by_finish else ""
    accent, notes = None, []
    if profile.accent:
        side = kept.get("accent_side")
        lines = [(by_index[k].a, by_index[k].b) for k in sorted(accent_walls)]
        accent = {"finish": profile.accent, "name": finish_name(profile.accent), "colour": colour(profile.accent),
                  "side": side, "wind": side_wind(concept, side) if side in SIDES else "",
                  "walls": len(accent_walls), "lines": lines,
                  "area": round(sum(r["net"] for r in areas if r["finish"] == profile.accent
                                    and r["role"] not in (pf.FLOOR, pf.CEILING)), 3)}
        if not accent_walls:
            notes.append("accent_none")
    if len(stretches) < len(every):
        notes.append("open_sides")                   # (its open sides: no wall's finish there)
    asked = {rule.key for rule in profile.zones if not rule.modes or zn.wall_mode(profile) in rule.modes}
    if asked and not things:
        notes.append("no_study")                        # (its equipment's zones: not estimated without a study)
    other = bool(base.uses) and (space.use or "") not in base.uses
    if other:
        notes.append("other_use")
    return {"room": uid, "name": space.name or uid, "use": space.use or "", "profile": base.key,
            "profile_name": _name(base.names), "own": fl.source(base.key) != "program", "other_use": other,
            "floor": floor, "areas": areas, "walls": round(walls, 3), "ceiling": round(ceiling, 3),
            "dominant": {"finish": top, "name": finish_name(top), "colour": colour(top)} if top else None,
            "accent": accent, "things": len(things), "equipment": bool(asked and things),
            "outline": [tuple(map(float, c)) for c in list(room.polygon.exterior.coords)[:-1]], "notes": notes}


def totals(found):
    """[{role, finish, finish_name, net, length}] of the rooms surveyed together, finish by finish."""
    sums = {}
    for said in found.values():
        for row in said.get("areas") or ():
            total = sums.setdefault((row["role"], row["finish"]), dict(row, net=0.0, length=0.0))
            total["net"] += row["net"]
            total["length"] += row["length"]
    rows = sorted(sums.values(), key=lambda r: (pf.ROLES.index(r["role"]), r["finish"]))
    for row in rows:
        row["net"], row["length"] = round(row["net"], 3), round(row["length"], 3)
    return rows


def issues(concept, topo=None):
    """What the finishes chosen say to the validation: a room whose profile is not there any more (a warning), a
    profile made for other uses than the room's, an accent wall on a side with no wall (informations)."""
    out = []
    for uid, said in survey(concept, topo=topo).items():
        if said.get("gone"):
            out.append(Issue("finish_profile_gone", WARNING, "function", [uid], note=str(said.get("profile") or "")))
            continue
        if said["other_use"]:
            out.append(Issue("finish_other_use", INFO, "function", [uid], note=said["profile_name"]))
        if "accent_none" in said["notes"]:
            out.append(Issue("finish_accent_none", INFO, "function", [uid]))
    return out


def shown(concept, topo=None):
    """What the board draws, room by room: the survey (its outline, its floor's colour and pattern, its accent
    wall's lines)."""
    return {uid: said for uid, said in survey(concept, topo=topo).items() if not said.get("gone")}


def generated_floors(doc, concept, uids):
    """{room uid: the GlobalId of the Concept's own floor (0.663) still in the model} of these rooms: a floor laid
    before the room was given finishes — the BIM is to be generated again first, never two floors."""
    out = {}
    for link in concept.links:
        if link.kind == "floor" and link.source.endswith("#f"):
            uid = link.source[:-2]
            if uid in uids and doc.ifc.by_guid(link.guid) is not None:
                out[uid] = link.guid
    return out
