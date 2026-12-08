"""(0.661) What is wrong, or worth a look, in a Concept: Issues — of its geometry (rooms over each other, outside the
site, spaces left over), of its sizes (areas and widths against what was asked) and of its function (relations not
met, rooms nobody can get into). Each says what it is about, what was expected and what was found, and how grave it
is: an error stops the generation of BIM, a warning does not.

Nothing here is a regulation: the limits checked are the ones the architect gave the rooms. A must (Space.must) not
met is an error; a wish, a warning. The texts are the window's (by the issue's code): this module has no words."""

from dataclasses import dataclass, field

from . import topology
from .data import BOUNDARY_LATER, EXTERIOR, ring_crosses_itself

ERROR, WARNING, INFO, SUGGESTION = "error", "warning", "info", "suggestion"
_ORDER = {ERROR: 0, WARNING: 1, INFO: 2, SUGGESTION: 3}


@dataclass
class Issue:
    code: str
    severity: str = WARNING
    category: str = "geometry"      # "geometry" | "size" | "function" | "data" | "bim"
    spaces: list = field(default_factory=list)      # the rooms it is about (uids)
    relation: str = ""
    boundary: str = ""
    element: str = ""               # a BIM element's GlobalId
    need: str = ""                  # a programme line's uid
    expected: object = None
    found: object = None
    unit: str = ""
    fix: str = ""                   # the code of what could put it right ("" none known)
    note: str = ""

    def key(self):
        where = self.note if self.code.startswith("leftover_") else ""      # (a leftover is known by its outline)
        return (self.code, tuple(self.spaces), self.relation, self.boundary, self.element, self.need, where)


def ordered(issues):
    """The issues gravest first, then always in the same order."""
    return sorted(issues, key=lambda i: (_ORDER.get(i.severity, 9), i.category, i.code, tuple(i.spaces), i.relation,
                                         i.boundary, i.element, i.need, str(i.note)))


def blocking(issues):
    return [i for i in issues if i.severity == ERROR]


def boxes_of(concept):
    """{uid: its rectangle now} of the rooms that have one (a size in both directions)."""
    out = {}
    for space in concept.spaces.values():
        box = space.box()
        if box[2] - box[0] > topology.EPS and box[3] - box[1] > topology.EPS:
            out[space.uid] = box
    return out


def net_box(concept, topo, uid, box, thickness):
    """A room's clear rectangle once its walls are there: its box drawn in by half the thickness of the thickest
    wall on each side (the boundaries are the walls' axes). thickness(wall type key) -> m."""
    grow = {"W": 0.0, "E": 0.0, "S": 0.0, "N": 0.0}
    for seg in topo.segments:
        if uid not in (seg.a, seg.b):
            continue
        kind, wall_type = topology.kind_of(concept, seg)
        if not topology.is_wall(kind):
            continue
        if seg.orient == "v":
            side = "E" if seg.a == uid else "W"
        else:
            side = "N" if seg.a == uid else "S"
        grow[side] = max(grow[side], float(thickness(wall_type) or 0.0) / 2.0)
    return (box[0] + grow["W"], box[1] + grow["S"], box[2] - grow["E"], box[3] - grow["N"])


def relation_state(concept, topo, boxes, rel, door_width=0.8):
    """Whether a relation is met by the geometry: (met, expected, found, unit). None for a kind not checked in
    this version (vertical) or when a room of it has no geometry."""
    if rel.a not in boxes or (rel.b != EXTERIOR and rel.b not in boxes):
        return None
    profile = concept.profile
    if rel.b == EXTERIOR:
        if rel.kind not in ("access", "circulation"):
            return None
        need = (rel.width or door_width) + 2.0 * profile.door_clearance
        best = 0.0
        for seg in topo.segments:
            if rel.a not in (seg.a, seg.b):
                continue
            other = concept.spaces.get(seg.b if seg.a == rel.a else seg.a)
            if seg.shared and not (other is not None and other.exterior):
                continue
            if topology.is_wall(topology.kind_of(concept, seg)[0]):
                best = max(best, seg.length)
        return best + topology.EPS >= need, need, best, "m"
    key = rel.pair()
    shared = max((s.length for s in topo.of(key)), default=0.0)
    if rel.kind in ("access", "circulation"):
        seg = max(topo.of(key), key=lambda s: s.length, default=None)
        kind = topology.kind_of(concept, seg)[0] if seg is not None else "wall"
        need = (rel.width or door_width) + (0.0 if kind == "virtual" else 2.0 * profile.door_clearance)
        return shared + topology.EPS >= need, need, shared, "m"
    if rel.kind == "adjacent":
        return shared + topology.EPS >= profile.min_shared, profile.min_shared, shared, "m"
    gap = topology.distance(boxes[rel.a], boxes[rel.b])
    if rel.kind in ("near", "depends"):
        most = rel.max_dist or profile.near_dist
        return gap <= most + topology.EPS, most, gap, "m"
    if rel.kind == "apart":
        least = rel.min_dist
        return shared <= topology.EPS and gap + topology.EPS >= least, least, gap, "m"
    return None


def reach(concept, topo, boxes, door_width=0.8):
    """The groups of rooms one can walk between — through the relations of access that are met and across the
    virtual boundaries: [sorted uids], the largest first. A room alone is a group of one."""
    parent = {uid: uid for uid in boxes}

    def find(u):
        while parent[u] != u:
            parent[u] = parent[parent[u]]
            u = parent[u]
        return u

    def join(u, v):
        ru, rv = find(u), find(v)
        if ru != rv:
            parent[max(ru, rv)] = min(ru, rv)

    for rel in concept.relations.values():
        if rel.kind in ("access", "circulation") and rel.b != EXTERIOR:
            state = relation_state(concept, topo, boxes, rel, door_width)
            if state and state[0]:
                join(rel.a, rel.b)
    for seg in topo.segments:
        if seg.shared and seg.a in boxes and seg.b in boxes and seg.length >= concept.profile.min_shared - 1e-9:
            kind = topology.kind_of(concept, seg)[0]
            if kind == "virtual" or (kind == "door" and topology.access_between(concept, seg.a, seg.b) is None):
                join(seg.a, seg.b)
    groups = {}
    for uid in sorted(boxes):
        groups.setdefault(find(uid), []).append(uid)
    return sorted(groups.values(), key=lambda g: (-len(g), g))


def check(concept, topo=None, thickness=None, door_width=None, conflict=None, needs=None):
    """Every Issue of a Concept as it is now. thickness(wall type key) -> m: with it the areas checked are the
    clear ones the walls will leave (else the rectangles'). door_width(relation) -> m. conflict(use, use) -> why or
    None: the building's zones that must not open into each other. needs: the programme's lines, [(uid, name, how
    many)], to say what is not placed yet."""
    issues = []
    boxes = boxes_of(concept)
    topo = topo if topo is not None else topology.build(boxes, concept.profile.snap * 2.0)
    width_of = door_width or (lambda rel: 0.8)

    # ---- geometry
    for space in concept.ordered():
        if space.uid not in boxes:
            issues.append(Issue("no_geometry", ERROR, "geometry", [space.uid], fix="resize"))
        if space.shape == "free" and len(space.outline) >= 4 and ring_crosses_itself(space.outline):
            issues.append(Issue("sketch_crosses_itself", WARNING, "geometry", [space.uid], fix="regularise"))
    for a, b, area, _dx, _dy in topo.overlaps:
        issues.append(Issue("overlap", ERROR, "geometry", [a, b], expected=0.0, found=round(area, 3), unit="m²",
                            fix="regularise"))
    site = concept.site.rect
    if site:
        for uid in sorted(boxes):
            box = boxes[uid]
            out = max(site[0] - box[0], site[1] - box[1], box[2] - site[2], box[3] - site[3])
            if out > topology.EPS:
                issues.append(Issue("outside_site", ERROR, "geometry", [uid], expected=0.0, found=round(out, 3),
                                    unit="m", fix="move"))
    for outline, area, what in topo.leftovers:
        issues.append(Issue("leftover_" + what, WARNING, "geometry", expected=0.0, found=round(area, 3), unit="m²",
                            note=";".join("{:.3f},{:.3f}".format(x, y) for x, y in outline), fix="resize"))
    later = set()
    for seg in topo.segments:
        kind = topology.kind_of(concept, seg)[0]
        if kind in BOUNDARY_LATER and seg.uid not in later:
            later.add(seg.uid)
            issues.append(Issue("boundary_not_made", WARNING if kind == "undefined" else INFO, "geometry",
                                [u for u in (seg.a, seg.b) if u != EXTERIOR], boundary=seg.uid, found=kind,
                                fix="classify"))

    # ---- sizes
    for space in concept.ordered():
        if space.uid not in boxes:
            continue
        box = boxes[space.uid]
        clear = net_box(concept, topo, space.uid, box, thickness) if thickness and not space.exterior else box
        w, h = max(0.0, clear[2] - clear[0]), max(0.0, clear[3] - clear[1])
        area, short, long_ = w * h, min(w, h), max(w, h)
        basis = "net" if thickness and not space.exterior else "regular"

        def sized(code, wanted, got, unit, least=True):
            bad = got + 1e-6 < wanted if least else got - 1e-6 > wanted
            if wanted > 0 and bad:
                must = code in space.must
                issues.append(Issue(code, ERROR if must else WARNING, "size", [space.uid], expected=round(wanted, 3),
                                    found=round(got, 3), unit=unit, note=basis, fix="resize"))

        sized("min_area", space.min_area, area, "m²")
        sized("max_area", space.max_area, area, "m²", least=False)
        sized("min_width", space.min_width, short, "m")
        sized("min_length", space.min_length, long_, "m")
        if space.target_area > 0:
            gap = (area - space.target_area) / space.target_area
            if abs(gap) > concept.profile.area_tolerance + 1e-9:
                issues.append(Issue("area_off", INFO, "size", [space.uid], expected=round(space.target_area, 3),
                                    found=round(area, 3), unit="m²", note=basis, fix="resize"))
        if space.facade and not space.exterior and topo.outside_length(space.uid) <= topology.EPS \
                and not any(concept.spaces[o].exterior for o in topo.neighbours(space.uid) if o in concept.spaces):
            issues.append(Issue("no_facade", ERROR if "facade" in space.must else WARNING, "function", [space.uid],
                                fix="move"))

    # ---- function
    unmet = set()
    for rel in sorted(concept.relations.values(), key=lambda r: r.uid):
        ends = [u for u in (rel.a, rel.b) if u != EXTERIOR]
        state = relation_state(concept, topo, boxes, rel, width_of(rel))
        if state is None:
            if rel.kind == "vertical":
                issues.append(Issue("relation_not_checked", INFO, "function", ends, relation=rel.uid, found=rel.kind))
            continue
        met, expected, found, unit = state
        if not met:
            unmet.add(rel.uid)
            issues.append(Issue("relation_" + rel.kind, ERROR if rel.required else WARNING, "function", ends,
                                relation=rel.uid, expected=round(expected, 3), found=round(found, 3), unit=unit,
                                fix="move"))
        elif conflict and rel.kind in ("access", "circulation") and rel.b != EXTERIOR:
            why = conflict(concept.spaces[rel.a].use, concept.spaces[rel.b].use)
            if why:
                issues.append(Issue("conflicting_uses", WARNING, "function", ends, relation=rel.uid, note=why))
    groups = reach(concept, topo, boxes, 0.8)
    indoor = [g for g in groups if any(not concept.spaces[u].exterior for u in g)]
    has_access = any(r.kind in ("access", "circulation") for r in concept.relations.values())
    if has_access and len(indoor) > 1:
        for group in indoor[1:]:
            rooms = [u for u in group if not concept.spaces[u].exterior]
            issues.append(Issue("no_access", WARNING, "function", rooms, fix="relate"))

    # ---- the programme
    if needs:
        placed = {}
        for space in concept.spaces.values():
            if space.need:
                placed[space.need] = placed.get(space.need, 0) + 1
        for uid, name, count in needs:
            if placed.get(uid, 0) < count:
                issues.append(Issue("not_placed", INFO, "function", expected=int(count), found=placed.get(uid, 0),
                                    note=str(name), need=str(uid), fix="place"))
    return ordered(issues)


def counts(issues):
    out = {ERROR: 0, WARNING: 0, INFO: 0, SUGGESTION: 0}
    for issue in issues:
        out[issue.severity] = out.get(issue.severity, 0) + 1
    return out
