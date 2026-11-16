"""(0.623) «Acústica: verificação (RRAE)» — the acoustic sheet as a table (chapter C, step 5, of
docs/PLANO-RECURSOS-EM-FALTA.md): a line for each thing the RRAE asks of the building, with the estimate and what is
asked beside it —

- each wall and slab between a bedroom or living room and another dwelling, a common area, a shared garage, a shop:
  its Rw and the DnT,w it gives the room;
- each bedroom's and living room's façade: its D2m,nT,w (for the acoustic zone chosen in the Verifier's settings);
- each floor over a bedroom or living room of another dwelling (or under a shop): the footsteps' L'nT,w.

The numbers are the Verifier's own measures (verify/measures.py): the table and the Verifier never disagree. It lists
what there is whatever the country's packs chosen. Read once per state of the document."""

import weakref

_KEPT = weakref.WeakKeyDictionary()         # document -> ((revision, language, zone), rows)


def _name(doc, guid, fallback=""):
    obj = doc.get(guid)
    return (getattr(obj, "name", None) or fallback) if obj is not None else fallback


def _status(value, bound, least):
    from ..i18n import t
    if value is None or bound is None:
        return t("sound.unknown")
    ok = value >= bound - 1e-6 if least else value <= bound + 1e-6
    return t("sound.ok") if ok else t("sound.fail")


def rows(doc):
    """Dicts with "guid" (the wall, slab or room to go to), "kind" "sound", "name", "type" and "separation" (what it
    is: «Entre fogos»…), "protected" (the room), "rw" (dB, the element's; None for a façade), "index" («DnT,w»…),
    "value_db" (the estimate, dB), "required_db" («≥ 50 dB»), "status" — the airborne separations, the façades, the
    footsteps, in that order."""
    from ..i18n import lang, t
    from ..verify import measures as ms
    from ..verify import project, reader
    from . import sound_separations as sound
    try:
        settings = project.settings(doc)
    except Exception:                                       # noqa: BLE001 (no IFC yet)
        settings = {}
    zone = settings.get("acoustic_zone") or "mista"
    key = (getattr(doc, "revision", 0), lang(), zone)
    kept = _KEPT.get(doc)
    if kept is not None and kept[0] == key:
        return kept[1]
    out = []
    try:
        facts = reader.read(doc)
    except RuntimeError:                                    # (the IFC still being read)
        return out
    if facts.rooms:
        ctx = ms.Context(doc, facts, settings)
        asked = sound.required()
        asked.update(impact(asked))
        words = lambda kind: t("sound.kind." + kind)        # noqa: E731

        def room_name(guid):
            room = facts.rooms.get(guid)
            home = facts.of_room.get(guid)
            name = (room.name if room is not None else "") or ""
            return "{} ({})".format(name, home) if home else name

        def line(guid, kind, protected, rw, index, value, bound, least, storey=""):
            sign = "≥" if least else "≤"
            out.append({"guid": guid, "kind": "sound", "name": _name(doc, guid, room_name(guid)),
                        "type": words(kind), "storey": storey, "separation": words(kind),
                        "protected": room_name(protected), "rw": rw, "index": index, "value_db": value,
                        "required_db": "{} {:g} dB".format(sign, bound), "status": _status(value, bound, least)})

        airborne, steps = ms.sound_all(ctx)
        for guid, found in airborne.items():                # the walls and slabs between rooms
            for kind in sorted({k for k, _r, _s in found if k != "facade"}, key=sound.KINDS.index):
                rw = ms.sound_rw(ctx, guid)
                for what, room, _shared in found:
                    if what == kind:
                        one = _one_room(ctx, guid, kind, room)
                        line(guid, kind, room, rw, "DnT,w", one, asked[kind], True)
        for guid, room in facts.rooms.items():              # the façades, by room
            if ms.sound_protected(ctx, guid):
                bound = asked["facade_sensitive"] if zone == "sensivel" else asked["facade"]
                line(guid, "facade", guid, None, "D2m,nT,w", ms.facade_d2m(ctx, guid), bound, True)
        for guid, found in steps.items():                   # the floors over them
            for commerce in (True, False):
                rooms_under = sorted({under for what, under, _o, _s in found if (what == "commerce") == commerce})
                if rooms_under:
                    kind = "commerce" if commerce else "dwellings"
                    value = ms.sound_lntw(ctx, guid, "commerce" if commerce else None)
                    bound = asked["impact_commerce"] if commerce else asked["impact"]
                    line(guid, "impact_" + kind, rooms_under[0], None, "L'nT,w", value, bound, False)
    _KEPT[doc] = (key, out)
    return out


def _one_room(ctx, guid, kind, room_guid):
    """The DnT,w a wall or slab gives this one room (measures.sound_dntw is the least over them all)."""
    from ..core import acoustics
    from ..verify import measures as ms
    rw = ms.sound_rw(ctx, guid)
    room = ctx.facts.rooms.get(room_guid)
    if rw is None or room is None:
        return None
    shared = next((s for what, r, s in ms.sound_read(ctx).get(guid) or () if what == kind and r == room_guid), None)
    height = ms._height_measure(ctx, room, 0.8) or ms.ROOM_HEIGHT
    import math
    return float(math.floor(acoustics.dntw(rw, float(room.area) * height, shared) + 1e-9))    # (as the Verifier's)


IMPACT = {"impact": 60, "impact_commerce": 50}          # dB, the most: the pack's when it says (to confirm)


def impact(asked=None):
    """{"impact": dB, "impact_commerce": dB}: the most footsteps' level the RRAE's pack allows (the user's own values
    when changed there), IMPACT otherwise."""
    out = dict(IMPACT)
    try:
        from ..verify import rules
        pack = rules.find("PT-RRAE")
        for rule in (pack.rules if pack is not None else ()):
            value = (rule.limit or {}).get("max")
            if rule.measure == "lntw" and isinstance(value, (int, float)):
                out["impact_commerce" if (rule.where or {}).get("percussao") == "commerce" else "impact"] = value
    except Exception:                                       # noqa: BLE001 (the packs not read: the defaults)
        pass
    return out
