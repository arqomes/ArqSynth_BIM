"""(0.610) The thermal envelope, drawn by itself (chapter B, step 3, of docs/PLANO-RECURSOS-EM-FALTA.md): each wall, slab
and roof is part of it — and how — from the rooms on its sides and what they are used for (the Verifier's reader:
verify/reader.py), never drawn apart:

- "exterior": a useful room on one side, the outside on the other (a garden, a balcony, no room at all);
- "enu": a useful room on one side, a non-useful space on the other (espaço não útil: a garage, a common staircase,
  a store outside the dwelling) — its heat loss reduced by the REH's btr;
- "ground": a slab on the ground (the lowest storey's, at its level);
- (0.626) a slab between storeys: "exterior" with a useful room on one side and nothing on the other (a terrace over a
  room, a room over an open passage), "enu" between a useful room and a non-useful space (a room over a garage);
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


OVERLAP = 0.5                               # m²: two rooms one over the other share at least this much of a slab


def slab_sides(o, levels, rooms):
    """(0.626) What a slab (or roof) has over and under it: [(the room over it or None, the room under it or None, the
    area in plan they share within its box, m²)] — None: no room there (the outside, or the ground). levels: the
    storeys [(level, GlobalId)] in order; rooms: _rooms_by_storey. [] for a slab on the ground with no room over it."""
    import shapely
    bounds = o.mesh.bounds() if getattr(o, "mesh", None) is not None else None
    if bounds is None:
        return []
    lo, hi = np.asarray(bounds[0], dtype=float), np.asarray(bounds[1], dtype=float)
    roof = o.ifc_class == "IfcRoof"
    upper = None if roof else min((s for s in levels if abs(s[0] - hi[2]) < 0.6),
                                  key=lambda s: abs(s[0] - hi[2]), default=None)
    ceiling = upper[0] if upper is not None else float(lo[2])
    lower = max((s for s in levels if s[0] < ceiling - 1.0), default=None)
    box = shapely.box(float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1]))
    above = [(r, poly.intersection(box)) for r, poly in rooms.get(upper[1], [])] if upper is not None else []
    above = [(r, part) for r, part in above if not part.is_empty and part.area >= OVERLAP]
    below = [(r, poly.intersection(box)) for r, poly in rooms.get(lower[1], [])] if lower is not None else []
    below = [(r, part) for r, part in below if not part.is_empty and part.area >= OVERLAP]
    out = []
    for under, part in below:
        covered = []
        for over, top in above:
            shared = part.intersection(top)
            if not shared.is_empty and shared.area >= OVERLAP:
                covered.append(top)
                out.append((over, under, float(shared.area)))
        bare = part.difference(shapely.unary_union(covered)).area if covered else part.area
        if bare > max(1.0, 0.3 * part.area):                # (nothing over it)
            out.append((None, under, float(bare)))
    for over, part in above:                                # (a room with nothing under it)
        under_it = [low for _r, low in below if not part.intersection(low).is_empty]
        bare = part.difference(shapely.unary_union(under_it)).area if under_it else part.area
        if bare > max(1.0, 0.3 * part.area):
            out.append((over, None, float(bare)))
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
    ordered = sorted((float(z), g) for g, z in levels.items())
    rooms = _rooms_by_storey(facts) if facts.rooms else {}
    for o in objs:
        if o.ifc_class == "IfcRoof":
            out[o.id] = "exterior"
        elif o.ifc_class == "IfcSlab" and o.mesh is not None and o.mesh.bounds() is not None:
            level = levels.get(o.storey)
            top = float(np.asarray(o.mesh.bounds()[1])[2])
            if level is not None and abs(level - low) < 1e-6 and abs(top - level) < 0.35:
                out[o.id] = "ground"
            elif rooms:                                     # (0.626) between storeys: by the rooms over and under it
                found = set()
                for over, under in ((a, b) for a, b, _area in slab_sides(o, ordered, rooms)):
                    kinds = {_room_kind(facts, over) if over is not None else "outside",
                             _room_kind(facts, under) if under is not None else "outside"}
                    if "useful" in kinds and "outside" in kinds:
                        found.add("exterior")               # (a terrace over a room, a room over an open passage)
                    elif "useful" in kinds and "enu" in kinds:
                        found.add("enu")                    # (a room over a garage)
                out[o.id] = "exterior" if "exterior" in found else "enu" if "enu" in found else None
    return out
