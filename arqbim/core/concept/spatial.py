"""(0.661) The spatial engine, levels 1 and 2 (docs/CONCEPCAO-ARQUITETURA.md §4): from the rooms as the architect
left them — rectangles to scale, bubbles, free shapes — to rectangles that make a plan: edges aligned, small overlaps
and gaps closed, inside the site, areas brought to the ones wanted where an edge is free to move. It moves as little
as it can, never a locked room, and never gives up a must in silence: what it could not put right comes back as
issues (validate), with the state of the result said plainly.

No AI and no chance in it: the rooms are always taken in the same order (Concept.ordered) and ties broken the same
way, so the same Concept always gives the same result."""

import math
import time
from dataclasses import dataclass, field

from . import data, topology, validate

ALGO = "ortogonal-1"            # the algorithm's name and version (kept with what is generated from it)
VALID, PARTIAL, INVALID, UNDETERMINED, CANCELLED = "valid", "partial", "invalid", "undetermined", "cancelled"
LEAST_SIZE = 0.30               # no room is made narrower than this by the engine (m)
ROUNDS = 6


@dataclass
class Solution:
    boxes: dict = field(default_factory=dict)       # uid -> [x0, y0, x1, y1] proposed
    status: str = VALID
    issues: list = field(default_factory=list)      # validate.Issue, of the proposal
    metrics: dict = field(default_factory=dict)     # what the proposal costs, each between 0 and about 1
    score: float = 0.0                              # the metrics weighed (the lower the closer to what was asked)
    notes: list = field(default_factory=list)       # (what the engine did, uid…): how the proposal came about
    topology: object = None
    algo: str = ALGO
    ms: float = 0.0

    def moved(self, concept):
        """{uid: (dx, dy, dw, dh)} of the rooms the proposal changes from what they are now."""
        out = {}
        for uid, new in self.boxes.items():
            old = concept.spaces[uid].box()
            if any(abs(a - b) > 1e-9 for a, b in zip(old, new)):
                out[uid] = ((new[0] + new[2] - old[0] - old[2]) / 2.0, (new[1] + new[3] - old[1] - old[3]) / 2.0,
                            (new[2] - new[0]) - (old[2] - old[0]), (new[3] - new[1]) - (old[3] - old[1]))
        return out


def _round(value, module):
    if module <= 0:
        return float(value)
    return round(round(float(value) / module) * module, 9)


def start_box(space):
    """The rectangle a room starts from: its regular one; else the one drawn; else — a bubble, a free shape — one of
    the area wanted (its own when none is said) with the proportion of the shape's box, about its centre. None when
    it has no size at all and no area wanted."""
    if space.rect:
        return [float(c) for c in space.rect]
    w, h, cx, cy = float(space.w), float(space.h), float(space.x), float(space.y)
    if space.shape == "free" and len(space.outline) >= 3:
        xs, ys = [p[0] for p in space.outline], [p[1] for p in space.outline]
        w, h = max(xs) - min(xs), max(ys) - min(ys)
        cx, cy = data.ring_centroid(space.outline)
    frozen = space.is_locked("position")
    if space.shape == "rect" and w > topology.EPS and h > topology.EPS:
        return [cx - w / 2.0, cy - h / 2.0, cx + w / 2.0, cy + h / 2.0]
    area = space.target_area if space.target_area > 0 and not space.is_locked("area") else space.sketch_area()
    if frozen and w > topology.EPS and h > topology.EPS:
        return [cx - w / 2.0, cy - h / 2.0, cx + w / 2.0, cy + h / 2.0]
    if area <= topology.EPS:
        return None
    aspect = (w / h) if w > topology.EPS and h > topology.EPS else 1.0
    aspect = min(2.5, max(0.4, aspect))
    w = math.sqrt(area * aspect)
    h = area / w
    if space.min_width > 0 and min(w, h) < space.min_width and area / space.min_width >= space.min_width:
        if w <= h:
            w, h = space.min_width, area / space.min_width
        else:
            w, h = area / space.min_width, space.min_width
    return [cx - w / 2.0, cy - h / 2.0, cx + w / 2.0, cy + h / 2.0]


def _align(boxes, frozen, snap, reach, module, axis, notes):
    """The edges across `axis` (0: the x of the W and E sides; 1: the y of the S and N sides) that are within `snap`
    of each other, and no further than `reach` apart along the line, brought to one line — and those joined to
    them the same way, so that a façade of many rooms is one line —: a frozen room's where it is, else their mean
    weighed by how long each edge is, on the module. Two edges that are near in one direction but far apart in the
    plan are two alignments, each left where it is."""
    lo_i, hi_i = axis, axis + 2
    entries = []
    for uid in sorted(boxes):
        b = boxes[uid]
        s0, s1 = b[1 - axis], b[3 - axis]               # the edge's own span (along the other axis)
        entries.append((b[lo_i], uid, lo_i, s1 - s0, uid in frozen, s0, s1))
        entries.append((b[hi_i], uid, hi_i, s1 - s0, uid in frozen, s0, s1))
    entries.sort(key=lambda e: (e[0], e[1], e[2]))
    group = list(range(len(entries)))

    def find(i):
        while group[i] != i:
            group[i] = group[group[i]]
            i = group[i]
        return i

    for i, a in enumerate(entries):
        for j in range(i + 1, len(entries)):
            b = entries[j]
            if b[0] - a[0] > snap:
                break
            if max(a[5], b[5]) - min(a[6], b[6]) <= reach:
                ra, rb = find(i), find(j)
                if ra != rb:
                    group[max(ra, rb)] = min(ra, rb)
    found = {}
    for i, entry in enumerate(entries):
        found.setdefault(find(i), []).append(entry)
    clusters = [found[k] for k in sorted(found)]
    new = {uid: list(b) for uid, b in boxes.items()}
    for cluster in clusters:
        if len(cluster) < 2:
            if not cluster[0][4]:
                new[cluster[0][1]][cluster[0][2]] = _round(cluster[0][0], module)
            continue
        anchors = sorted({round(e[0], 9) for e in cluster if e[4]})
        if not anchors:
            weight = sum(max(e[3], 1e-6) for e in cluster)
            target = _round(sum(e[0] * max(e[3], 1e-6) for e in cluster) / weight, module)
            anchors = [target]
        for value, uid, index, _length, fixed, _s0, _s1 in cluster:
            if fixed:
                continue
            new[uid][index] = min(anchors, key=lambda a: (abs(a - value), a))
    for uid in sorted(new):                             # (a room never squeezed away by its own two edges)
        if uid in frozen:
            new[uid] = list(boxes[uid])
            continue
        was, now = boxes[uid][hi_i] - boxes[uid][lo_i], new[uid][hi_i] - new[uid][lo_i]
        if now < max(LEAST_SIZE, 0.5 * was):
            moved_lo = abs(new[uid][lo_i] - boxes[uid][lo_i])
            moved_hi = abs(new[uid][hi_i] - boxes[uid][hi_i])
            if moved_lo >= moved_hi:
                new[uid][lo_i] = boxes[uid][lo_i]
            else:
                new[uid][hi_i] = boxes[uid][hi_i]
            if new[uid][hi_i] - new[uid][lo_i] < max(LEAST_SIZE, 0.5 * was):
                new[uid] = list(boxes[uid])
        if any(abs(a - b) > 1e-9 for a, b in zip(new[uid], boxes[uid])):
            notes.append(("aligned", uid))
    return new


def _keep_sizes(concept, before, boxes, frozen, axis):
    """The rooms whose size along `axis` is locked given it back after an alignment changed it: the edge that was
    brought to a line stays, the other follows. Returns the rooms put right (to be held still from now on)."""
    lock, lo_i, hi_i = ("width", "length")[axis], axis, axis + 2
    held = set()
    for uid in sorted(boxes):
        space = concept.spaces[uid]
        if uid in frozen or lock not in space.locks:
            continue
        size = before[uid][hi_i] - before[uid][lo_i]
        if abs((boxes[uid][hi_i] - boxes[uid][lo_i]) - size) <= 1e-9:
            continue
        if abs(boxes[uid][hi_i] - before[uid][hi_i]) > abs(boxes[uid][lo_i] - before[uid][lo_i]):
            boxes[uid][lo_i] = boxes[uid][hi_i] - size
        else:
            boxes[uid][hi_i] = boxes[uid][lo_i] + size
        held.add(uid)
    return held


def _resolve_overlaps(concept, boxes, frozen, profile, notes):
    """The rooms that lie a little over each other parted at the middle of the overlap (at the frozen one's edge when
    one is frozen). A deep overlap — or one room inside the other — is left: it is a conflict, said by validate."""
    for _round_n in range(ROUNDS):
        changed = False
        for ua, ub, _area, _dx, _dy in topology.overlaps(boxes):
            a, b = boxes[ua], boxes[ub]
            dx, dy = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
            if dx <= topology.EPS or dy <= topology.EPS:
                continue
            inside = dx >= min(a[2] - a[0], b[2] - b[0]) - 1e-9 and dy >= min(a[3] - a[1], b[3] - b[1]) - 1e-9
            depth, axis = (dx, 0) if dx <= dy else (dy, 1)
            if inside or depth > profile.overlap_fix + 1e-9:
                continue
            lo_i, hi_i = axis, axis + 2
            low, high = (ua, ub) if (a[lo_i] + a[hi_i], ua) <= (b[lo_i] + b[hi_i], ub) else (ub, ua)
            lock = ("width", "length")[axis]
            low_fixed = low in frozen or lock in concept.spaces[low].locks
            high_fixed = high in frozen or lock in concept.spaces[high].locks
            if low_fixed and high_fixed:
                continue
            if low_fixed:
                split = boxes[low][hi_i]
            elif high_fixed:
                split = boxes[high][lo_i]
            else:
                split = _round((boxes[low][hi_i] + boxes[high][lo_i]) / 2.0, profile.module)
            if split - boxes[low][lo_i] < LEAST_SIZE or boxes[high][hi_i] - split < LEAST_SIZE:
                continue
            boxes[low][hi_i] = split
            boxes[high][lo_i] = split
            notes.append(("overlap_resolved", low, high))
            changed = True
        if not changed:
            return


def _into_site(concept, boxes, frozen, site, profile, notes):
    """A room that sticks out of the site by no more than the snap brought in (its edge moved; the whole room when
    that size is locked)."""
    if not site:
        return
    for uid in sorted(boxes):
        if uid in frozen:
            continue
        box, space, did = boxes[uid], concept.spaces[uid], False
        for axis in (0, 1):
            lo_i, hi_i, lock = axis, axis + 2, ("width", "length")[axis]
            under, over = site[lo_i] - box[lo_i], box[hi_i] - site[hi_i]
            if topology.EPS < under <= profile.snap + 1e-9:
                if lock in space.locks:
                    box[hi_i] += under
                box[lo_i] = site[lo_i]
                did = True
            if topology.EPS < over <= profile.snap + 1e-9:
                if lock in space.locks:
                    box[lo_i] -= over
                box[hi_i] = site[hi_i]
                did = True
        if did:
            notes.append(("into_site", uid))


def _touching(boxes, uid, side):
    """Whether another room lies against a room's side."""
    b = boxes[uid]
    for other, o in boxes.items():
        if other == uid:
            continue
        if side in ("E", "W"):
            line = b[2] if side == "E" else b[0]
            there = o[0] if side == "E" else o[2]
            if abs(there - line) <= topology.EPS and min(b[3], o[3]) - max(b[1], o[1]) > topology.EPS:
                return True
        else:
            line = b[3] if side == "N" else b[1]
            there = o[1] if side == "N" else o[3]
            if abs(there - line) <= topology.EPS and min(b[2], o[2]) - max(b[0], o[0]) > topology.EPS:
                return True
    return False


def _in_line(boxes, uid, side):
    """Whether a room's side is on a line another room has an edge on: part of an alignment of the plan (a façade,
    a run of walls), not to be broken for a room's area."""
    b = boxes[uid]
    line = {"E": b[2], "W": b[0], "N": b[3], "S": b[1]}[side]
    pair = (0, 2) if side in ("E", "W") else (1, 3)
    return any(abs(o[i] - line) <= topology.EPS for other, o in boxes.items() if other != uid for i in pair)


def _wall_room(concept, boxes, thickness):
    """{uid: (m taken by walls across x, across y)} of the rooms as they are in `boxes` — what the walls will take
    from each room's rectangle (half the thickness of the wall on each side). Zeros without `thickness`."""
    if thickness is None:
        return {uid: (0.0, 0.0) for uid in boxes}
    proposal = data.copy(concept)
    for uid, box in boxes.items():
        proposal.spaces[uid].rect = list(box)
    topo = topology.build(boxes)
    out = {}
    for uid, box in boxes.items():
        if concept.spaces[uid].exterior:
            out[uid] = (0.0, 0.0)
            continue
        net = validate.net_box(proposal, topo, uid, box, thickness)
        out[uid] = ((box[2] - box[0]) - (net[2] - net[0]), (box[3] - box[1]) - (net[3] - net[1]))
    return out


def _fit_areas(concept, boxes, frozen, site, profile, notes, thickness=None):
    """The rooms whose area is off the one wanted brought to it by moving one edge that is free — nothing lies
    against it and it is on no alignment of the plan —, the one that leaves the room closest to the proportion
    wanted, when that takes it over no other room, out of the site or under its least width. With `thickness` the
    area brought to the one wanted is the clear one, inside the walls."""
    walls = _wall_room(concept, boxes, thickness)
    for space in concept.ordered():
        uid = space.uid
        if uid not in boxes or uid in frozen or space.target_area <= 0 or "area" in space.locks:
            continue
        box = boxes[uid]
        w, h = box[2] - box[0], box[3] - box[1]
        tx, ty = walls.get(uid, (0.0, 0.0))
        if abs((w - tx) * (h - ty) - space.target_area) <= profile.area_tolerance * space.target_area:
            continue
        wanted = space.ratio if space.ratio > 0 else max(w, h) / max(min(w, h), 1e-9)
        options = []
        for order, side in enumerate(("E", "N", "W", "S")):
            axis = 0 if side in ("E", "W") else 1
            if ("width", "length")[axis] in space.locks or _touching(boxes, uid, side) \
                    or _in_line(boxes, uid, side):
                continue
            clear = (h - ty) if axis == 0 else (w - tx)
            if clear <= LEAST_SIZE:
                continue
            size = space.target_area / clear + (tx if axis == 0 else ty)
            new = list(box)
            if side == "E":
                new[2] = _round(box[0] + size, profile.module)
            elif side == "W":
                new[0] = _round(box[2] - size, profile.module)
            elif side == "N":
                new[3] = _round(box[1] + size, profile.module)
            else:
                new[1] = _round(box[3] - size, profile.module)
            nw, nh = new[2] - new[0], new[3] - new[1]
            if min(nw, nh) < max(LEAST_SIZE, space.min_width) or (space.min_length > 0
                                                                 and max(nw, nh) < space.min_length):
                continue
            if site and (new[0] < site[0] - topology.EPS or new[1] < site[1] - topology.EPS
                         or new[2] > site[2] + topology.EPS or new[3] > site[3] + topology.EPS):
                continue
            if any(min(new[2], o[2]) - max(new[0], o[0]) > topology.EPS
                   and min(new[3], o[3]) - max(new[1], o[1]) > topology.EPS
                   for other_uid, o in boxes.items() if other_uid != uid):
                continue
            ratio = max(nw, nh) / max(min(nw, nh), 1e-9)
            options.append((round(abs(ratio - wanted), 6), order, new))
        if options:
            boxes[uid] = min(options)[2]
            notes.append(("area_fitted", uid))


def regularise(concept, only=None, thickness=None, door_width=None, conflict=None, needs=None, time_limit=None,
               cancelled=None):
    """The Concept's rooms as a regular plan: a Solution (the proposal: nothing is changed here). only: the rooms to
    work on (uids) — the others stay exactly as they are, as if locked: a change to two rooms does not move the
    house. The other arguments are validate.check's. time_limit (s): past it the engine stops where it is and says
    so (PARTIAL: what it has is geometry, not finished). cancelled(): asked between steps; True stops it
    (CANCELLED, nothing to use)."""
    started = time.perf_counter()
    profile, sol = concept.profile, Solution()
    boxes, missing = {}, []
    for space in concept.ordered():
        box = start_box(space)
        if box is None or box[2] - box[0] <= topology.EPS or box[3] - box[1] <= topology.EPS:
            missing.append(space.uid)
            continue
        boxes[space.uid] = box
    frozen = {uid for uid in boxes if concept.spaces[uid].is_locked("position")}
    if only is not None:
        frozen |= {uid for uid in boxes if uid not in set(only)}
    site = list(concept.site.rect) if concept.site.rect else None
    unfinished = False

    def stop():
        nonlocal unfinished
        if cancelled is not None and cancelled():
            return True
        if time_limit is not None and time.perf_counter() - started > time_limit:
            unfinished = True
            return True
        return False

    steps = []
    for axis in (0, 1):
        def align(axis=axis):
            nonlocal boxes
            before = boxes
            boxes = _align(before, frozen, profile.snap, profile.align_reach, profile.module, axis, sol.notes)
            held = _keep_sizes(concept, before, boxes, frozen, axis)
            if held:                                    # (the others come to the rooms whose size is locked)
                boxes = _align(boxes, frozen | held, profile.snap, profile.align_reach, profile.module, axis,
                               sol.notes)
        steps.append(align)
    steps.append(lambda: _resolve_overlaps(concept, boxes, frozen, profile, sol.notes))
    steps.append(lambda: _into_site(concept, boxes, frozen, site, profile, sol.notes))
    if profile.fit_areas:
        steps.append(lambda: _fit_areas(concept, boxes, frozen, site, profile, sol.notes, thickness))
    for step in steps:
        if stop():
            break
        step()
    if cancelled is not None and cancelled():
        sol.status, sol.ms = CANCELLED, (time.perf_counter() - started) * 1000.0
        return sol

    sol.boxes = {uid: [round(c, 9) for c in boxes[uid]] for uid in sorted(boxes)}
    proposal = data.copy(concept)
    for uid, box in sol.boxes.items():
        proposal.spaces[uid].rect = list(box)
    sol.topology = topology.build(sol.boxes, profile.snap * 2.0)
    sol.issues = validate.check(proposal, sol.topology, thickness, door_width, conflict, needs)
    sol.metrics = metrics(concept, proposal, sol.topology, sol.issues, thickness)
    weights = profile.weights
    sol.score = round(sum(float(weights.get(k, 0.0)) * v for k, v in sol.metrics.items()), 6)
    if unfinished:
        sol.status = PARTIAL
        sol.notes.append(("time_limit",))
    elif validate.blocking(sol.issues):
        sol.status = INVALID
    elif missing:
        sol.status = PARTIAL
    else:
        sol.status = VALID
    sol.ms = (time.perf_counter() - started) * 1000.0
    return sol


def metrics(concept, proposal, topo, issues, thickness=None):
    """What a proposal costs, each term without units and about 0…1 so they can be weighed together: how far the
    rooms went from where they were drawn (in room sizes), how far the areas are from the ones wanted (the clear
    areas, with `thickness`), the proportions from the ones preferred, the share of relations not met, of space
    left over, and how much longer the outline is than a square's of the same area."""
    rooms = [s for s in proposal.ordered() if s.rect]
    if not rooms:
        return {"position": 0.0, "area": 0.0, "ratio": 0.0, "relations": 0.0, "leftover": 0.0, "perimeter": 0.0}
    total = sum(s.area() for s in rooms)
    scale = math.sqrt(total / len(rooms)) or 1.0
    moved = []
    for s in rooms:
        drawn = concept.spaces[s.uid]
        if drawn.shape == "free" and len(drawn.outline) >= 3:
            cx, cy = data.ring_centroid(drawn.outline)
        else:
            cx, cy = drawn.x, drawn.y
        if drawn.w <= 0 and drawn.h <= 0 and not drawn.outline:
            continue                                    # (never drawn: placed by its numbers)
        moved.append(math.hypot((s.rect[0] + s.rect[2]) / 2.0 - cx, (s.rect[1] + s.rect[3]) / 2.0 - cy) / scale)
    gaps = []
    for s in rooms:
        if s.target_area <= 0:
            continue
        if thickness is None or s.exterior:
            gaps.append(abs(s.area_gap()))
        else:
            net = validate.net_box(proposal, topo, s.uid, s.rect, thickness)
            clear = max(0.0, net[2] - net[0]) * max(0.0, net[3] - net[1])
            gaps.append(abs(clear - s.target_area) / s.target_area)
    ratios = []
    for s in rooms:
        if s.ratio > 0:
            w, h = s.rect[2] - s.rect[0], s.rect[3] - s.rect[1]
            ratios.append(abs(max(w, h) / max(min(w, h), 1e-9) - s.ratio) / s.ratio)
    relations = [r for r in proposal.relations.values() if r.kind != "vertical"]
    unmet = {i.relation for i in issues if i.code.startswith("relation_") and i.code != "relation_not_checked"}
    left = sum(area for _o, area, _w in topo.leftovers)
    outside = sum(s.length for s in topo.segments if not s.shared)
    return {
        "position": round(sum(moved) / len(moved), 6) if moved else 0.0,
        "area": round(sum(gaps) / len(gaps), 6) if gaps else 0.0,
        "ratio": round(sum(ratios) / len(ratios), 6) if ratios else 0.0,
        "relations": round(len(unmet) / len(relations), 6) if relations else 0.0,
        "leftover": round(left / total, 6) if total > 0 else 0.0,
        "perimeter": round(max(0.0, outside / (4.0 * math.sqrt(total)) - 1.0), 6) if total > 0 else 0.0,
    }


def rectangle_of(points, target_area=0.0):
    """A free shape's rectangle (the first version's reading of a hand-drawn room): its box square to the frame,
    brought to the area wanted when one is given. (x0, y0, x1, y1), or None for less than three points."""
    if len(points) < 3:
        return None
    space = data.Space(shape="free", outline=[[float(p[0]), float(p[1])] for p in points],
                       target_area=float(target_area or 0.0))
    box = start_box(space)
    return tuple(box) if box else None
