"""(0.620) The sound separations, found by themselves (chapter C, step 2, of docs/PLANO-RECURSOS-EM-FALTA.md): what the
RRAE (DL 129/2002, as DL 96/2008 has it, art. 5.º) asks of each wall, slab and roof, from the rooms on its sides, what
they are used for and whose dwelling they are in (the Verifier's reader: verify/reader.py) — never drawn apart. The one
protected is always a bedroom or a living area of a dwelling (quartos e zonas de estar); on its other side:

- "commerce": a shop, an office (comércio, indústria, serviços, diversão);
- "dwellings": a room of another dwelling (entre fogos);
- "garage": a garage that is not the dwelling's own, in a building of several dwellings (garagem de parqueamento);
- "common": a common circulation (átrio, escada, corredor comuns);
- "facade": the outside (a street, a garden, a balcony, a terrace above it);
- None: nothing asked (within one dwelling, a bathroom against the neighbour's bathroom, a garage's own walls).

Where a wall has more than one along it, the most demanding. A project with no rooms yet: its walls by IsExternal.
Read each time it is asked (a rule shown, a drawing). The decibels asked (REQUIRED) were written from memory: to
confirm (docs/VALORES-A-CONFIRMAR.md)."""

import numpy as np

KINDS = ("commerce", "dwellings", "garage", "common", "facade")        # (the most demanding first)
# what is asked, in dB: DnT,w between rooms (the least), D2m,nT,w of the façade (the least: in a mixed zone; 28 dB in
# a sensitive one) — to confirm in the RRAE's art. 5.º
REQUIRED = {"commerce": 58, "dwellings": 50, "garage": 50, "common": 48, "facade": 33}
FACADE_SENSITIVE = 28
RECEIVERS = ("sala", "quarto", "sala_cozinha", "refeicoes", "escritorio")      # quartos e zonas de estar
OUTSIDE_USES = ("varanda", "patio")
COMMERCE_USES = ("comercio", "servicos")
OUT = ("out", None, False)
OVERLAP = 0.5                               # m²: two rooms one above the other share at least this much of a slab


def required():
    """(0.621) {what is asked: dB}: as the RRAE's pack of the Verifier has them (arqbim/regulamentos/PT/rrae.json, or
    the user's own copy of it — the values are changed there), REQUIRED where it says nothing; "facade" in a mixed
    zone, "facade_sensitive" in a sensitive one."""
    out = dict(REQUIRED, facade_sensitive=FACADE_SENSITIVE)
    try:
        from ..verify import rules
        pack = rules.find("PT-RRAE")
        for rule in (pack.rules if pack is not None else ()):
            kind = (rule.where or {}).get("separacao")
            value = (rule.limit or {}).get("min")
            if kind in out and rule.subject == "wall" and isinstance(value, (int, float)):
                out[kind] = int(value) if float(value).is_integer() else float(value)
            table = ((rule.limit or {}).get("min_table") or {}).get("values") or {}
            if rule.measure == "d2mntw":                    # (0.622) the façade's, by the zone
                out["facade"] = table.get("mista", out["facade"])
                out["facade_sensitive"] = table.get("sensivel", out["facade_sensitive"])
    except Exception:                                       # noqa: BLE001 (the packs not read: the defaults)
        pass
    return out


def _side(facts, guid, many):
    """What is on one side: (what, its dwelling, a bedroom or living area?) — what: "out", "home", "common",
    "garage", "commerce" or "other". many: a building of several dwellings."""
    room = facts.rooms.get(guid) if guid is not None else None
    if room is None or room.external or room.use in OUTSIDE_USES:
        return OUT
    if room.use == "comum":
        return ("common", None, False)
    if room.use in COMMERCE_USES:
        return ("commerce", None, False)
    home = facts.of_room.get(guid)
    if room.use == "garagem" and home is None:
        return ("garage" if many else "other", None, False)
    if home is None:
        return ("other", None, False)
    return ("home", home, room.use in RECEIVERS)


def _asked(mine, other):
    """What is asked to protect `mine` from `other`, or None (only a bedroom or living area of a dwelling is
    protected)."""
    if mine[0] != "home" or not mine[2]:
        return None
    if other[0] == "out":
        return "facade"
    if other[0] == "home":
        return "dwellings" if other[1] != mine[1] else None
    return other[0] if other[0] in ("common", "garage", "commerce") else None


def _between(a, b):
    """What is asked between two sides (the most demanding of the two ways), or None."""
    return _worst({_asked(a, b), _asked(b, a)})


def _worst(kinds):
    return next((k for k in KINDS if k in kinds), None)


def classify(doc, ids=None):
    """{GlobalId: "commerce" | "dwellings" | "garage" | "common" | "facade" | None} of the walls, slabs and roofs among
    `ids` (all when None)."""
    return {g: _worst({kind for kind, _room, _shared in found}) for g, found in read(doc, ids).items()}


def _shared_wall(ifc, guid, poly):
    """The area (m²) a straight wall shares with a room: its length along the room by its height; None for another
    wall (curved, a curtain wall)."""
    from shapely.geometry import LineString
    try:
        a, b, thickness = ifc.wall_axis(guid)
        height = float(ifc.wall_params(guid)[1])
    except (KeyError, ValueError, TypeError, AttributeError, RuntimeError):
        return None
    line = LineString([tuple(np.asarray(a, dtype=float)[:2]), tuple(np.asarray(b, dtype=float)[:2])])
    length = float(line.intersection(poly.buffer(float(thickness) / 2.0 + 0.15)).length)
    return length * height if length > 0.05 and height > 0 else None


def _receivers(a, b, room_a, room_b):
    """The rooms protected between two sides: [(what is asked, the room)]."""
    return [(kind, room) for kind, room in ((_asked(a, b), room_a), (_asked(b, a), room_b)) if kind is not None]


def read(doc, ids=None):
    """{GlobalId: [(what is asked, the room protected, the area shared with it in m² or None)]} of the walls, slabs
    and roofs among `ids` (all when None) — [] where nothing is asked. No rooms yet: an outer wall («facade», no
    room)."""
    return read_all(doc, ids)[0]


def impact(doc, ids=None):
    """(0.623) The floors that have to keep footsteps from the room under them: {slab GlobalId: [(what is asked —
    "dwellings", "common" or "commerce", by what is over it —, the room protected under it, the room over it, the area
    they share in m²)]} — only the slabs with some."""
    return read_all(doc, ids)[1]


def read_all(doc, ids=None):
    """(read(), impact()) read together: the same rooms, the same slabs."""
    import shapely
    from ..verify import reader
    from .thermal_envelope import _rooms_by_storey
    ifc = doc.ifc
    objs = [o for o in doc.objects.values() if getattr(o, "is_bim", False) and (ids is None or o.id in ids)]
    out = {o.id: [] for o in objs}
    walls = {o.id: o for o in objs if o.ifc_class in ("IfcWall", "IfcWallStandardCase", "IfcCurtainWall")}
    facts = reader.read(doc)
    if not facts.rooms:                                     # (no rooms yet: what is outside is a façade)
        external = ifc.property_values(list(walls), ("external",)) if walls else {}
        for g, value in external.items():
            out[g] = [("facade", None, None)] if value else []
        return out, {}
    many = len(facts.dwellings) >= 2
    rooms = _rooms_by_storey(facts)
    for storey in {o.storey for o in walls.values() if o.storey}:
        try:
            _union, sides = ifc._storey_rooms(storey)
        except (RuntimeError, ValueError, AttributeError, TypeError):
            continue
        mine = rooms.get(storey, [])
        polys = dict(mine)
        for g, pairs in sides.items():
            if g not in walls:
                continue
            found = {}
            for pair in pairs:
                room_a, room_b = (next((r for r, poly in mine if shapely.contains_xy(poly, x, y)), None)
                                  for x, y in pair)
                for kind, room in _receivers(_side(facts, room_a, many), _side(facts, room_b, many), room_a, room_b):
                    if (kind, room) not in found:
                        found[(kind, room)] = _shared_wall(ifc, g, polys[room])
            out[g] = [(kind, room, shared) for (kind, room), shared in found.items()]
    # the slabs and roofs: the rooms above against the rooms below, where they share its plan
    levels = sorted(((z, g) for g, _n, z in doc.storeys()))
    steps = {}
    for o in objs:
        roof = o.ifc_class == "IfcRoof"
        if not roof and o.ifc_class != "IfcSlab":
            continue
        bounds = o.mesh.bounds() if o.mesh is not None else None
        if bounds is None:
            continue
        lo, hi = np.asarray(bounds[0], dtype=float), np.asarray(bounds[1], dtype=float)
        upper = None if roof else min((s for s in levels if abs(s[0] - hi[2]) < 0.6),
                                      key=lambda s: abs(s[0] - hi[2]), default=None)
        ceiling = upper[0] if upper is not None else float(lo[2])
        lower = max((s for s in levels if s[0] < ceiling - 1.0), default=None)
        if lower is None:                                   # (on the ground: nobody under it)
            continue
        box = shapely.box(float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1]))
        above = [(r, poly) for r, poly in rooms.get(upper[1], [])] if upper is not None else []
        found = {}

        def add(kind, room, area):
            if (kind, room) not in found or area > (found[(kind, room)] or 0.0):
                found[(kind, room)] = area

        for under, poly in rooms.get(lower[1], []):
            part = poly.intersection(box)
            if part.is_empty or part.area < OVERLAP:
                continue
            below = _side(facts, under, many)
            covered = []
            for over, top in above:
                shared = part.intersection(top)
                if shared.is_empty or shared.area < OVERLAP:
                    continue
                covered.append(top)
                up = _side(facts, over, many)
                for kind, room in _receivers(up, below, over, under):
                    add(kind, room, float(shared.area))
                heard = _asked(below, up)                   # (0.623) footsteps over a bedroom or living room
                if heard is not None and heard != "facade":
                    steps.setdefault(o.id, []).append(("common" if heard == "garage" else heard, under, over,
                                                       float(shared.area)))
            bare = part.difference(shapely.unary_union(covered)).area if covered else part.area
            if bare > max(1.0, 0.3 * part.area):            # (nothing over it: the outside)
                for kind, room in _receivers(OUT, below, None, under):
                    add(kind, room, float(bare))
        out[o.id] = [(kind, room, shared) for (kind, room), shared in found.items()]
    return out, steps
