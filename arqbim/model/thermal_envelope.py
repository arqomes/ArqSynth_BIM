"""(0.610) The thermal envelope, drawn by itself (chapter B, step 3, of docs/PLANO-RECURSOS-EM-FALTA.md): each wall, slab
and roof is part of it — and how — from the rooms on its sides and what they are used for (the Verifier's reader:
verify/reader.py), never drawn apart:

- "exterior": a useful room on one side, the outside on the other (a garden, a balcony, no room at all);
- "enu": a useful room on one side, a non-useful space on the other (espaço não útil: a garage, a common staircase,
  a store outside the dwelling) — its heat loss reduced by the REH's btr;
- "ground": a slab on the ground (the lowest storey's, at its level);
- None: not part of it (between two useful rooms, between two non-useful spaces).

A project with no rooms yet: its walls by IsExternal (outside or not), its roofs outside. The roofs are always on the
outside. Read each time it is asked (a rule shown, a drawing)."""

import numpy as np

KINDS = ("exterior", "enu", "ground")
# a room's use → what it is for the envelope (the others: useful)
OUTSIDE_USES = ("varanda", "patio")
UNHEATED_USES = ("garagem", "comum")


def _room_kind(facts, guid):
    room = facts.rooms.get(guid)
    if room is None:
        return "outside"
    if room.external or room.use in OUTSIDE_USES:
        return "outside"
    if room.use in UNHEATED_USES or (room.use == "arrumos" and guid not in facts.of_room):
        return "enu"
    return "useful"


def _rooms_by_storey(facts):
    """{storey: [(GlobalId, prepared shapely polygon)]} of the rooms read."""
    import shapely
    from shapely.geometry import Polygon
    out = {}
    for g, room in facts.rooms.items():
        try:
            poly = Polygon(room.outline, [h for h in room.holes or () if len(h) >= 3])
        except (ValueError, TypeError):
            continue
        if poly.is_empty or not poly.is_valid:
            poly = shapely.make_valid(poly)
        shapely.prepare(poly)
        out.setdefault(room.storey, []).append((g, poly))
    return out


def classify(doc, ids=None):
    """{GlobalId: "exterior" | "enu" | "ground" | None} of the walls, slabs and roofs among `ids` (all when None)."""
    import shapely
    from ..verify import reader
    ifc = doc.ifc
    objs = [o for o in doc.objects.values() if getattr(o, "is_bim", False)
            and (ids is None or o.id in ids)]
    out = {o.id: None for o in objs}
    walls = {o.id: o for o in objs if o.ifc_class in ("IfcWall", "IfcWallStandardCase", "IfcCurtainWall")}
    facts = reader.read(doc)
    if facts.rooms:
        rooms = _rooms_by_storey(facts)
        for storey in {o.storey for o in walls.values() if o.storey}:
            try:
                _union, sides = ifc._storey_rooms(storey)
            except (RuntimeError, ValueError, AttributeError, TypeError):
                continue
            mine = rooms.get(storey, [])
            for g, pairs in sides.items():
                if g not in walls:
                    continue
                found = None
                for pair in pairs:
                    kinds = set()
                    for x, y in pair:
                        room = next((r for r, poly in mine if shapely.contains_xy(poly, x, y)), None)
                        kinds.add(_room_kind(facts, room) if room is not None else "outside")
                    if "useful" in kinds and "outside" in kinds:
                        found = "exterior"
                        break
                    if "useful" in kinds and "enu" in kinds:
                        found = "enu"
                out[g] = found
    else:                                                   # (no rooms yet: what is outside is outside)
        external = ifc.property_values(list(walls), ("external",)) if walls else {}
        for g, value in external.items():
            out[g] = "exterior" if value else None
    levels = {g: z for g, _n, z in doc.storeys()}
    low = min(levels.values()) if levels else 0.0
    for o in objs:
        if o.ifc_class == "IfcRoof":
            out[o.id] = "exterior"
        elif o.ifc_class == "IfcSlab" and o.mesh is not None and o.mesh.bounds() is not None:
            level = levels.get(o.storey)
            top = float(np.asarray(o.mesh.bounds()[1])[2])
            if level is not None and abs(level - low) < 1e-6 and abs(top - level) < 0.35:
                out[o.id] = "ground"
    return out
