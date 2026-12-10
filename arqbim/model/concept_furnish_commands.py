"""(0.683) AutoFurnishing's conceptual mode as commands (model/commands.py): the Concept's rooms furnished as a
study before any BIM is generated — what the «Concepção» tab's button, a saved automation or an AI run, the same
way. Each is one undo step; nothing is made in the model, and no wall, opening or room limit is ever changed."""

from ..core.furnish import layout as layouts
from ..core.furnish import objects as objs
from ..i18n import t
from . import concept_doc, concept_furnish
from .commands import CommandError, call, command

_UIDS = {"type": "array", "items": {"type": "string"}, "maxItems": 2000}
_PARAMS = {"uids": _UIDS,
           "profile": {"type": "string", "enum": list(objs.PROFILES), "default": objs.DEFAULT_PROFILE},
           "objective": {"type": "string", "enum": list(layouts.OBJECTIVES), "default": layouts.DEFAULT_OBJECTIVE}}


def _wanted(doc, p):
    concept = doc.concept
    uids = list(p.get("uids") or ())
    for uid in uids:
        if uid not in concept.spaces:
            raise CommandError("not_found", t("concept.err.no_room", uid=uid))
    if not concept.spaces:
        raise CommandError("precondition", t("concept.err.no_rooms"))
    return uids


def _answer(concept, keeps, told, without, skipped, changed):
    return {"changed": changed, "rooms": told, "studied": len(told),
            "fit": sum(1 for r in told if r["fits"]), "unfit": sum(1 for r in told if not r["fits"]),
            "without_programme": [dict(w, name=w.get("name") or w["room"]) for w in without],
            "not_regular": [{"room": uid, "name": concept.spaces[uid].name or uid} for uid in skipped
                            if not concept.spaces[uid].exterior],
            "profile": next((k["profile"] for k in keeps.values() if k), None),
            "objective": next((k["objective"] for k in keeps.values() if k), None)}


def _study(doc, p):
    concept = doc.concept
    uids = _wanted(doc, p)
    keeps, told, without, skipped = concept_furnish.study(concept, uids or None, p["profile"], p["objective"])
    if uids and not told and not without:
        raise CommandError("precondition", t("concept.furnish.err.regular"))
    return keeps, told, without, skipped


def _preview(doc, p):
    keeps, told, without, skipped = _study(doc, p)
    concept = doc.concept
    changed = [uid for uid, kept in keeps.items() if (kept or {}) != (concept.spaces[uid].furnish or {})]
    return _answer(concept, keeps, told, without, skipped, changed)


@command("concept.furnish", ("Mobilar o estudo prévio", "Furnish the concept"), "concept", params=_PARAMS,
         preview=_preview)
def _furnish(doc, p, context):
    """The Concept's indoor regular rooms (uids: these) furnished as a study with the equipment programme of
    their use — schematic pieces and the spaces they are used from, kept by each room and drawn on the board —,
    so that a room with no place for what its function asks is known before the BIM is generated. Answers, room by
    room, whether it fits and what has no place and why. A room whose study is still good is not worked out again;
    asked twice, nothing changes."""
    keeps, told, without, skipped = _study(doc, p)
    draft = concept_doc.draft(doc)
    changed = []
    for uid, kept in keeps.items():
        if (kept or {}) != (draft.spaces[uid].furnish or {}):
            draft.spaces[uid].furnish = dict(kept or {})
            changed.append(uid)
    if changed:
        concept_doc.apply(doc, "", draft)
    return _answer(doc.concept, keeps, told, without, skipped, changed)


@command("concept.furnish.clear", ("Tirar o mobiliário do estudo prévio", "Remove the concept's furniture"),
         "concept", params={"uids": _UIDS})
def _clear(doc, p, context):
    """The furniture studies (of these rooms, or all) taken from the Concept. Nothing of the model is touched."""
    uids = _wanted(doc, p)
    draft = concept_doc.draft(doc)
    changed = []
    for uid, space in draft.spaces.items():
        if space.furnish and (not uids or uid in uids):
            space.furnish = {}
            changed.append(uid)
    if changed:
        concept_doc.apply(doc, "", draft)
    return {"changed": changed}


@command("concept.furnish.state", ("Estado do mobiliário do estudo prévio", "State of the concept's furniture"),
         "concept", read_only=True)
def _state(doc, p, context):
    """Each room's furniture study as it stands: whether it is still good for the room (a room, a door or a window
    changed since: out of date), whether its function's equipment fits, and where it goes on to in the BIM (the
    room generated from it, to be furnished and checked there with the definitive dimensions)."""
    concept = doc.concept
    states = concept_furnish.states(concept)
    made = concept_furnish.generated(doc, concept, set(states))
    rooms = []
    for uid, state in states.items():
        said = concept_furnish.account(concept, uid, concept.spaces[uid].furnish)
        rooms.append(dict(said, state=state, bim=made.get(uid, "")))
    return {"rooms": rooms, "current": sum(1 for r in rooms if r["state"] == concept_furnish.CURRENT),
            "stale": sum(1 for r in rooms if r["state"] == concept_furnish.STALE),
            "unfit": sum(1 for r in rooms if r["state"] == concept_furnish.CURRENT and not r["fits"])}


@command("concept.furnish.to_bim", ("Mobilar no BIM os compartimentos gerados", "Furnish the generated rooms in BIM"),
         "concept", params={"uids": _UIDS})
def _to_bim(doc, p, context):
    """The studies taken on to the model: each room generated from a room that keeps a good study (uids: of
    these) is furnished there by doc.furnish.rooms, with the study's profile and objective — which reads the
    generated room itself (its walls' real faces, its doors and windows as they were made) and verifies everything
    again with those definitive dimensions. Answers, room by room, whether the model agrees with the study (it
    fits in both, or in neither) — where it does not, it is said: the model is what counts."""
    concept = doc.concept
    uids = set(_wanted(doc, p))
    states = concept_furnish.states(concept)
    made = concept_furnish.generated(doc, concept, set(states))
    groups = {}
    for uid, guid in made.items():
        if states.get(uid) == concept_furnish.CURRENT and (not uids or uid in uids):
            kept = concept.spaces[uid].furnish
            groups.setdefault((kept.get("profile"), kept.get("objective")), []).append((uid, guid))
    if not groups:
        raise CommandError("precondition", t("concept.furnish.err.no_bim"))
    created, removed, rooms, objects = [], [], [], 0
    for (profile, objective), pairs in sorted(groups.items()):
        result = call(doc, "doc.furnish.rooms", {"rooms": [g for _u, g in pairs], "profile": profile,
                                                 "objective": objective}, context)
        created += list(result.created)
        removed += list(result.removed)
        objects += int(result.data.get("objects") or 0)
        by_guid = {r["room"]: r for r in result.data.get("rooms") or ()}
        for uid, guid in pairs:
            there = by_guid.get(guid)
            in_study = not concept_furnish.unfit(concept.spaces[uid].furnish)
            in_model = there is not None and not any(m["role"] == "programme" for m in there["missing"])
            rooms.append({"room": uid, "bim": guid, "name": concept.spaces[uid].name or uid,
                          "study_fits": in_study, "model_fits": in_model, "agrees": in_study == in_model,
                          "missing": [m["text"] for m in (there or {}).get("missing") or ()
                                      if m["role"] == "programme"]})
    return {"created": created, "removed": removed, "rooms": rooms, "objects": objects,
            "differs": [r["name"] for r in rooms if not r["agrees"]]}
