"""(0.641) The fire safety equipment (chapter D, step 4, of docs/PLANO-RECURSOS-EM-FALTA.md):

- what is in the model (ifc/electrical.FIRE: extinguishers, hose reels, call points, sirens, smoke detectors,
  emergency lights, exit signs), by storey;
- what Portugal's RT-SCIE asks of the extinguishers, in the rooms that are not of a dwelling (a common area, a shop,
  an office, a garage — inside a dwelling nothing is asked): on each storey with such rooms one for each 200 m² of
  their floor or part of it, two at the least; and from each of those rooms' doors no more than 15 m, in a straight
  line, to the nearest one;
- the proposal for a storey (as the electrical one: made in one step, tagged, taken away whole): over each door out
  of those rooms an exit sign and an emergency light, an emergency light in the middle of each of them, an
  extinguisher beside each door out and then where they are furthest apart until the storey has what is asked. The
  call points, sirens, detectors and hose reels depend on the use-type and risk category: put by hand, with the tool.

VALUES TO CONFIRM (written from memory, 2026-11-17: RT-SCIE art. 163.º) — kept here as data.
Read once per state of the document (model/kept.py)."""

import math

from ..ifc.electrical import FIRE, FIRE_CLASSES
from .kept import Kept

PROPOSAL = "incendio"               # the tag the proposed equipment carries
PER_AREA = 200.0                    # m² of floor an extinguisher is for
LEAST = 2                           # extinguishers a storey, at the least
REACH = 15.0                        # m from a room's door to the nearest extinguisher, at the most
BESIDE = 0.35                       # m: an extinguisher this far from a door's edge, along the wall
OVER_SIGN = 2.45                    # m: an emergency light over an exit sign
STEP = 0.5                          # m: the walls are sampled this often for where another extinguisher goes
MOST = 12                           # extinguishers proposed for a storey, at the most
SAME = 0.6                          # m: equipment of a kind this near is the same one (not proposed again)
CEILING = "ceiling"                 # a proposed item's height: just under the ceiling over it
_KEPT = Kept()


def equipment(doc):
    """[{"guid", "kind", "storey", "at": (x, y), "name"}] — the fire equipment in the model."""
    kept = _KEPT.get(doc, "equipment")
    if kept is not Kept.MISS:
        return kept
    out = []
    try:
        ifc = doc.ifc
        for o in doc.objects.values():
            if not getattr(o, "is_bim", False) or o.ifc_class not in FIRE_CLASSES or ifc.kind_of(o.id) != "electrical":
                continue
            p = ifc.point_params(o.id)
            if p["kind"] in FIRE:
                out.append({"guid": o.id, "kind": p["kind"], "storey": o.storey, "name": o.name or "",
                            "at": (float(p["back"][0]), float(p["back"][1]))})
    except RuntimeError:                                    # (the IFC still being read)
        return []
    return _KEPT.put(doc, out, "equipment")


def _facts(doc):
    from ..verify import reader
    return reader.read(doc)


def _eligible(facts):
    """{room GlobalId: Room} of the rooms the fire rules ask equipment for: inside, of no dwelling."""
    return {g: r for g, r in facts.rooms.items() if not r.external and g not in facts.of_room}


def _doors_of(facts, room):
    return [d for d in facts.doors if room in (facts.sides or {}).get(d.guid, ())]


def floors(doc):
    """[{"storey", "name", "rooms": [GlobalIds], "area" (m²), "needed", "has" (extinguishers), "ok"}] — the storeys
    with rooms outside the dwellings, from the lowest up."""
    kept = _KEPT.get(doc, "floors")
    if kept is not Kept.MISS:
        return kept
    try:
        facts = _facts(doc)
    except RuntimeError:
        return []
    rooms = _eligible(facts)
    has = {}
    for e in equipment(doc):
        if e["kind"] == "extinguisher":
            has[e["storey"]] = has.get(e["storey"], 0) + 1
    out = []
    for storey, name, _z in sorted(doc.storeys(), key=lambda s: s[2]):
        mine = [g for g, r in rooms.items() if r.storey == storey]
        if not mine:
            continue
        area = sum(float(rooms[g].area or 0.0) for g in mine)
        needed = max(LEAST, int(math.ceil(area / PER_AREA - 1e-9)))
        out.append({"storey": storey, "name": name, "rooms": mine, "area": area, "needed": needed,
                    "has": has.get(storey, 0), "ok": has.get(storey, 0) >= needed})
    return _KEPT.put(doc, out, "floors")


def distances(doc):
    """{room GlobalId: (m from its furthest door — its middle, with no door — to the nearest extinguisher of its
    storey, in a straight line; None with none on the storey)} for the rooms outside the dwellings."""
    kept = _KEPT.get(doc, "distances")
    if kept is not Kept.MISS:
        return kept
    try:
        facts = _facts(doc)
    except RuntimeError:
        return {}
    by_storey = {}
    for e in equipment(doc):
        if e["kind"] == "extinguisher":
            by_storey.setdefault(e["storey"], []).append(e["at"])
    out = {}
    for g, room in _eligible(facts).items():
        near = by_storey.get(room.storey)
        if not near:
            out[g] = None
            continue
        starts = [d.middle for d in _doors_of(facts, g)]
        if not starts:
            xs, ys = [p[0] for p in room.outline], [p[1] for p in room.outline]
            starts = [(sum(xs) / len(xs), sum(ys) / len(ys))]
        out[g] = max(min(math.dist(s, a) for a in near) for s in starts)
    return _KEPT.put(doc, out, "distances")


def propose(doc, storey=None):
    """The equipment proposed for a storey: [(kind, (x, y) its back on a wall's inner face, (x, y) the way into the
    room, its height or None: its usual)] — nothing where the same kind is already (within SAME)."""
    from shapely.geometry import Point, Polygon
    storey = storey or doc.active_storey
    facts = _facts(doc)
    rooms = {g: r for g, r in _eligible(facts).items() if r.storey == storey}
    if not rooms:
        return []
    polys = {}
    for g, r in rooms.items():
        poly = Polygon(r.outline, [h for h in r.holes or () if len(h) >= 3])
        polys[g] = poly if poly.is_valid else poly.buffer(0)
    there = {}
    for e in equipment(doc):
        if e["storey"] == storey:
            there.setdefault(e["kind"], []).append(e["at"])
    out = []

    def add(kind, at, inward, height=None):
        at = (float(at[0]), float(at[1]))
        if any(math.dist(at, p) < SAME for p in there.get(kind, ())):
            return False
        there.setdefault(kind, []).append(at)
        out.append((kind, at, (float(inward[0]), float(inward[1])), height))
        return True

    def on_wall(room, point):
        """(the point of the room's wall line nearest `point`, the way in from there)."""
        ring = polys[room].exterior
        q = ring.interpolate(ring.project(Point(point)))
        inside = polys[room].representative_point()
        best = None
        for sign in (1.0, -1.0):                            # (square to the wall there: the side that is in the room)
            a, b = ring.interpolate(max(ring.project(q) - 0.05, 0.0)), ring.interpolate(ring.project(q) + 0.05)
            tx, ty = b.x - a.x, b.y - a.y
            size = math.hypot(tx, ty) or 1.0
            n = (-ty / size * sign, tx / size * sign)
            if polys[room].contains(Point(q.x + n[0] * 0.05, q.y + n[1] * 0.05)):
                best = n
                break
        if best is None:
            dx, dy = inside.x - q.x, inside.y - q.y
            size = math.hypot(dx, dy) or 1.0
            best = (dx / size, dy / size)
        return (q.x, q.y), best

    doors = [d for d in facts.doors if d.storey == storey]
    places = []                                             # (the room, its door's place on its wall, the way in, the door)
    for d in doors:
        a, b = (facts.sides or {}).get(d.guid, (None, None))
        mine = [x for x in (a, b) if x in rooms]
        if not mine:
            continue
        out_of_doors = (a is None) != (b is None)
        at, inward = on_wall(mine[0], d.middle)
        places.append((not out_of_doors, mine[0], at, inward, d))
    for _inner, room, at, inward, d in sorted(places, key=lambda p: p[0]):
        if _inner:
            continue
        add("exit_sign", at, inward)                        # over the door out: the sign, the light over it
        add("emergency_light", at, inward, OVER_SIGN)
    for g, poly in polys.items():                           # an emergency light in the middle of each room: on its
        middle = poly.representative_point()                # ceiling (its back there, turned any way) — beside the
        at = (middle.x, middle.y)                           # room's name on a plan, not over it
        for dx, dy in ((0.0, 0.9), (0.0, -0.9), (0.9, 0.0), (-0.9, 0.0)):
            if poly.buffer(-0.3).contains(Point(middle.x + dx, middle.y + dy)):
                at = (middle.x + dx, middle.y + dy)
                break
        add("emergency_light", at, (0.0, 1.0), CEILING)

    def beside(room, at, inward, door):
        """A place for an extinguisher on the room's wall, beside the door there — or None."""
        tx, ty = -inward[1], inward[0]
        reach = door.width / 2.0 + BESIDE
        for sign in (1.0, -1.0):
            p = (at[0] + tx * reach * sign, at[1] + ty * reach * sign)
            if polys[room].exterior.distance(Point(p)) < 0.03:
                return on_wall(room, p)
        return None

    needed = max(LEAST, int(math.ceil(sum(float(r.area or 0.0) for r in rooms.values()) / PER_AREA - 1e-9)))
    for _inner, room, at, inward, d in sorted(places, key=lambda p: p[0]):       # (the doors out first)
        if len(there.get("extinguisher", ())) >= needed:
            break
        found = beside(room, at, inward, d)
        if found is not None:
            add("extinguisher", found[0], found[1])
    # then where they are furthest from the ones there, along the rooms' walls — until the storey has what is asked
    # and every door is within reach
    samples = []
    for g, poly in polys.items():
        ring = poly.exterior
        for k in range(int(ring.length / STEP)):
            p = ring.interpolate((k + 0.5) * STEP)
            if all(math.dist((p.x, p.y), d.middle) > d.width / 2.0 + 0.3 for d in doors):
                samples.append((g, (p.x, p.y)))

    def far_doors():
        placed = there.get("extinguisher", ())
        return [pl for pl in places if not placed or min(math.dist(pl[4].middle, a) for a in placed) > REACH]

    while samples and len(there.get("extinguisher", ())) < MOST and \
            (len(there.get("extinguisher", ())) < needed or far_doors()):
        placed = there.get("extinguisher", ())
        if placed:
            room, p = max(samples, key=lambda s: min(math.dist(s[1], a) for a in placed))
        else:
            room, p = samples[0]
        at, inward = on_wall(room, p)
        if not add("extinguisher", at, inward):
            samples = [s for s in samples if math.dist(s[1], p) > SAME]
            continue
    return out


def rows(doc):
    """«Segurança contra incêndio: equipamentos» — a line a kind and storey: dicts with "guid" None, "kind"
    "fire_equipment", "floor_name", "item" (what it is), "count", "asked" («≥ 2» for the extinguishers of a storey
    with rooms outside the dwellings, else ""), "status"."""
    from ..i18n import t
    names = {g: n for g, n, _z in doc.storeys()}
    levels = {g: float(z) for g, _n, z in doc.storeys()}
    counts = {}
    for e in equipment(doc):
        counts[(e["storey"], e["kind"])] = counts.get((e["storey"], e["kind"]), 0) + 1
    asked = {f["storey"]: f for f in floors(doc)}
    for storey in asked:                                    # (a storey that asks for extinguishers and has none)
        counts.setdefault((storey, "extinguisher"), 0)
    out = []
    for (storey, kind), n in sorted(counts.items(), key=lambda c: (levels.get(c[0][0], 0.0), FIRE.index(c[0][1]))):
        floor = asked.get(storey) if kind == "extinguisher" else None
        out.append({"guid": None, "kind": "fire_equipment", "name": t("point." + kind), "type": t("point." + kind),
                    "storey": "", "floor_name": names.get(storey, ""), "item": t("point." + kind), "count": n,
                    "asked": "≥ {}".format(floor["needed"]) if floor else "",
                    "status": "" if floor is None else t("sound.ok") if floor["ok"] else t("sound.fail")})
    return out
