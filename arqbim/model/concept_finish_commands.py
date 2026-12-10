"""(0.700) AutoFinishing's conceptual mode as commands (model/commands.py): the Concept's rooms given their finishes
before any BIM is generated, looked at as an estimate, and taken on to the model — what the «Concepção» tab's
buttons, a saved automation or an AI run, the same way. Each change is one undo step; nothing of the model is made
here but by doc.finish.rooms, and no wall, opening or room limit is ever changed."""

from ..core import covering_finishes as cf
from ..core.concept.data import SIDES
from ..core.finish import profiles as pf
from ..i18n import t
from . import concept_doc, concept_finish
from .commands import CommandError, call, command

_UIDS = {"type": "array", "items": {"type": "string"}, "maxItems": 2000}
_FINISH = {"type": "string", "maxLength": 60}
_PARAMS = {"uids": _UIDS, "profile": {"type": "string", "maxLength": 60, "default": ""},
           "floor": _FINISH, "accent": _FINISH, "accent_side": {"type": "string", "enum": list(SIDES)}}
USE = "use"                     # a profile asked for: each room its use's
DIFFERS = 0.10                  # (a display rule, not a tolerance of any rule) the model's area this far from the
#                                 estimate: said beside the room — the model is what counts


def _wanted(doc, p):
    concept = doc.concept
    uids = list(p.get("uids") or ())
    for uid in uids:
        if uid not in concept.spaces:
            raise CommandError("not_found", t("concept.err.no_room", uid=uid))
    if not concept.spaces:
        raise CommandError("precondition", t("concept.err.no_rooms"))
    return uids


def _choices(doc, p):
    """({room uid: what it is to keep}, [rooms whose use has no profile], [rooms not regular indoor rooms]) — the
    choices of the command over what each room kept."""
    concept = doc.concept
    uids = _wanted(doc, p)
    known = concept_finish.profiles()
    asked = str(p.get("profile") or "")
    if asked and asked != USE and asked not in known:
        raise CommandError("invalid_params", t("finish.err.profile", name=asked))
    floor, accent, side = p.get("floor"), p.get("accent"), p.get("accent_side")
    if floor and floor != "profile" and floor not in cf.FINISHES:
        raise CommandError("invalid_params", t("finish.err.finish", name=floor))
    if accent and accent != pf.NONE and accent not in cf.FINISHES:
        raise CommandError("invalid_params", t("finish.err.finish", name=accent))
    keeps, without, skipped = {}, [], []
    for space in concept.ordered():
        if uids and space.uid not in uids:
            continue
        if not uids and not space.rect:                 # (all: the regular rooms only)
            continue
        if space.exterior or not space.rect:
            skipped.append(space.uid)
            continue
        kept = dict(space.finish or {})
        key = "" if asked == USE else (asked or kept.get("profile") or "")
        if not key:
            base = pf.for_use(space.use, known)
            key = base.key if base is not None else ""
        if not key:
            without.append({"room": space.uid, "name": space.name or space.uid, "use": space.use or ""})
            continue
        kept["profile"] = key
        if floor:
            kept["floor"] = "" if floor == "profile" else floor
        if accent:
            kept["accent"] = "" if accent == pf.NONE else accent
        if side:
            kept["accent_side"] = side
        if kept.get("accent") and kept.get("accent_side") not in SIDES:
            raise CommandError("invalid_params", t("finish.err.accent_side"))
        if not kept.get("accent"):
            kept.pop("accent_side", None)
        keeps[space.uid] = {k: v for k, v in kept.items() if v}
    if uids and not keeps and not without:
        raise CommandError("precondition", t("concept.furnish.err.regular"))
    return keeps, without, skipped


def _plain(said):
    """A room's survey as the command answers it: its lines and outline left out (the board's)."""
    out = {k: v for k, v in said.items() if k != "outline"}
    if out.get("accent"):
        out["accent"] = {k: v for k, v in out["accent"].items() if k != "lines"}
    return out


def _answer(doc, keeps, without, skipped, changed):
    concept = doc.concept
    found = concept_finish.survey(concept, set(keeps))
    rooms = [_plain(found[uid]) for uid in sorted(found)]
    return {"changed": changed, "rooms": rooms, "given": len(keeps), "totals": concept_finish.totals(found),
            "without_profile": without,
            "not_regular": [{"room": uid, "name": concept.spaces[uid].name or uid} for uid in skipped
                            if not concept.spaces[uid].exterior]}


def _preview(doc, p):
    keeps, without, skipped = _choices(doc, p)
    concept = doc.concept
    changed = [uid for uid, kept in keeps.items() if kept != (concept.spaces[uid].finish or {})]
    return {"changed": changed, "given": len(keeps), "without_profile": without}


@command("concept.finish", ("Acabamentos do estudo prévio", "Finishes of the concept"), "concept", params=_PARAMS,
         preview=_preview)
def _finish(doc, p, context):
    """The Concept's indoor regular rooms (uids: these) given their finishes before the BIM: an AutoFinishing
    profile (profile: this one; "use" each its use's; "" the one each room has, else its use's), a floor of their own over the profile's
    (floor: a finish; "profile" the profile's), an accent wall (accent: its finish, «none» none; accent_side: the
    side of the room's rectangle it is on, N +y, E +x, S -y, W -x of the board). Kept by each room and saved with
    the project; answered with the areas estimated room by room and finish by finish. Asked twice, nothing
    changes."""
    keeps, without, skipped = _choices(doc, p)
    draft = concept_doc.draft(doc)
    changed = []
    for uid, kept in keeps.items():
        if kept != (draft.spaces[uid].finish or {}):
            draft.spaces[uid].finish = dict(kept)
            changed.append(uid)
    if changed:
        concept_doc.apply(doc, "", draft)
    return _answer(doc, keeps, without, skipped, changed)


@command("concept.finish.clear", ("Tirar os acabamentos do estudo prévio", "Remove the concept's finishes"),
         "concept", params={"uids": _UIDS})
def _clear(doc, p, context):
    """The finishes chosen (of these rooms, or all) taken from the Concept. Nothing of the model is touched."""
    uids = _wanted(doc, p)
    draft = concept_doc.draft(doc)
    changed = []
    for uid, space in draft.spaces.items():
        if space.finish and (not uids or uid in uids):
            space.finish = {}
            changed.append(uid)
    if changed:
        concept_doc.apply(doc, "", draft)
    return {"changed": changed}


@command("concept.finish.survey", ("Acabamentos do estudo prévio — estimativa", "Concept's finishes — estimate"),
         "concept", read_only=True, params={"uids": _UIDS})
def _survey(doc, p, context):
    """The finishes of the rooms that were given them (these, or all), estimated on the rooms as the generation
    will make them: the floor (its finish, colour, pattern, area), the walls' and the ceiling's areas finish by
    finish (the openings taken off), the skirting's length, the dominant material, the accent wall; and the totals
    of the study. An estimate of the study: the BIM works the areas out again from its real walls. It changes
    nothing."""
    concept = doc.concept
    uids = set(_wanted(doc, p)) or None
    found = concept_finish.survey(concept, uids)
    rooms = [_plain(found[uid]) for uid in sorted(found)]
    made = concept_finish.generated_floors(doc, concept, set(found)) if found else {}
    from .concept_furnish import generated
    bim = generated(doc, concept, set(found)) if found else {}
    for room in rooms:
        room["bim"] = bim.get(room["room"], "")
        room["study_floor"] = room["room"] in made
    return {"rooms": rooms, "totals": concept_finish.totals(found),
            "gone": [r["room"] for r in rooms if r.get("gone")]}


def _sums(told):
    """(floor m², walls m²) of a room as doc.finish.rooms answered it."""
    floor = sum(a["net"] for a in told.get("areas") or () if a["role"] == pf.FLOOR)
    walls = sum(a["net"] for a in told.get("areas") or () if a["role"] not in (pf.FLOOR, pf.CEILING))
    return floor, walls


def _far(estimate, real):
    return abs(real - estimate) > DIFFERS * max(estimate, 1e-6) if estimate > 0 or real > 0 else False


@command("concept.finish.to_bim", ("Acabar no BIM os compartimentos gerados", "Finish the generated rooms in BIM"),
         "concept", params={"uids": _UIDS})
def _to_bim(doc, p, context):
    """The finishes chosen taken on to the model: each room generated from a room given finishes (uids: of these)
    is finished there by doc.finish.rooms with what the room kept — its profile, its floor, its accent wall: nothing
    is chosen again —, on its real walls, doors and windows. Answers, room by room, the areas of the model beside
    the estimate of the study (where they are far apart it is said: the model is what counts). A room whose own
    floor of the study (0.663) is still in the model is left as it is until the BIM is generated again (never two
    floors over each other)."""
    concept = doc.concept
    uids = set(_wanted(doc, p))
    found = concept_finish.survey(concept, uids or None)
    from .concept_furnish import generated
    made = generated(doc, concept, set(found))
    floors = concept_finish.generated_floors(doc, concept, set(made))
    groups, waiting = {}, []
    for uid, guid in sorted(made.items()):
        said = found[uid]
        if said.get("gone"):
            continue
        if uid in floors:
            waiting.append({"room": uid, "name": said["name"]})
            continue
        options = concept_finish.options_of(concept, concept.spaces[uid].finish)
        groups.setdefault(tuple(sorted(options.items())), []).append((uid, guid))
    if not groups:
        if waiting:
            raise CommandError("precondition", t("concept.finish.err.regenerate",
                                                 rooms=", ".join(w["name"] for w in waiting[:4])))
        raise CommandError("precondition", t("concept.finish.err.no_bim"))
    created, removed, rooms = [], [], []
    for options, pairs in sorted(groups.items()):
        result = call(doc, "doc.finish.rooms", dict(options, rooms=[g for _u, g in pairs]), context)
        created += list(result.created)
        removed += list(result.removed)
        by_guid = {r["room"]: r for r in result.data.get("rooms") or ()}
        for uid, guid in pairs:
            said, there = found[uid], by_guid.get(guid)
            floor, walls = _sums(there) if there is not None else (0.0, 0.0)
            est_floor = said["floor"]["area"] if said.get("floor") else 0.0
            rooms.append({"room": uid, "bim": guid, "name": said["name"], "profile": said["profile"],
                          "profile_name": said["profile_name"], "finished": there is not None,
                          "floor_estimate": est_floor, "floor_model": round(floor, 3),
                          "walls_estimate": said["walls"], "walls_model": round(walls, 3),
                          "differs": there is not None and (_far(est_floor, floor) or _far(said["walls"], walls)),
                          "notes": list((there or {}).get("notes") or ()),
                          "meets": [m["text"] for m in (there or {}).get("meets") or ()]})
    return {"created": created, "removed": removed, "rooms": rooms, "waiting": waiting,
            "differs": [r["name"] for r in rooms if r["differs"]]}
