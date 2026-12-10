"""(0.683) AutoFurnishing's conceptual mode (docs/ARQSYNTH_AUTOFURNISHING.md, «Modo conceptual»): the rooms of the
Concept — still rectangles on the board, before any BIM is generated — read as furniture sees them and furnished
with the equipment programme of their use, so that a room that has the area wanted and yet no place for its bed and
its wardrobe with the ways through is known while it costs nothing to change.

- `read` gives each indoor regular room as a core.furnish.room.Room: its outline between the faces of its walls
  (the very rectangles the generation makes the walls on), its doors where the generation will put them and
  opening the way it will make them open, its windows where the rules (or the architect) have them.
- `study` furnishes them with the same engine as the BIM (core/furnish: hard constraints first, then the score)
  and gives what each room is to keep: schematic outlines of the pieces and of the spaces they are used from, in
  metres from the room's own corner — a room moved keeps its study; a room resized, or whose door or window
  moved, has it out of date (`state`), and it is said, never shown as if it were true.
- `issues` says, with the rest of the validation, which rooms have no place for what their function asks.

Nothing here changes a wall, an opening or a room's limits: what does not fit is said, with what could be looked
at. No regulation is checked. The study is kept by the room (Space.furnish) and saved with the project; the BIM
is furnished by doc.furnish.rooms, which reads the generated rooms themselves — the definitive dimensions."""

import hashlib
import json
import math

from ..core.concept import floors as floors_core
from ..core.concept import doors as doors_core
from ..core.concept import topology
from ..core.concept.validate import INFO, WARNING, Issue
from ..core.furnish import layout as layouts
from ..core.furnish import objects as objs
from ..core.furnish import programs
from ..core.furnish import scene as scenes
from ..core.furnish.room import Opening, Room
from ..i18n import lang
from . import concept_bim, furnish

ALGO = 1                        # what a study was made by: another number, and the studies kept are out of date
MIN_AREA = 0.5                  # m²: a room with less floor than this between its walls is not furnished
REACH = 0.60                    # m: an opening farther than this from a room's outline is not one of its own
DIGITS = 4
CURRENT, STALE, NONE = "current", "stale", ""


def _name(pair):
    pair = list(pair or ()) + ["", ""]
    return pair[0 if lang() == "pt" else 1] or pair[0]


def _ring(poly, at):
    """A polygon's outline as it is kept: [[x, y]…] in metres from the room's corner `at`."""
    return [[round(float(x) - at[0], DIGITS) + 0.0, round(float(y) - at[1], DIGITS) + 0.0]
            for x, y in list(poly.exterior.coords)[:-1]]


# ---------------------------------------------------------------- the rooms, read

def _outlines(concept, topo):
    """{room uid: shapely polygon} of the indoor regular rooms: each rectangle less the walls that stand on it."""
    from shapely.geometry import box
    from shapely.ops import unary_union
    walls = floors_core.bands(concept, topo, concept_bim.thickness_of)
    out = {}
    for space in concept.ordered():
        if not space.rect or space.exterior:
            continue
        x0, y0, x1, y1 = space.box()
        if x1 - x0 <= topology.EPS or y1 - y0 <= topology.EPS:
            continue
        near = [box(*b) for _run, b in walls if b[0] < x1 and b[2] > x0 and b[1] < y1 and b[3] > y0]
        clear = box(x0, y0, x1, y1)
        if near:
            clear = clear.difference(unary_union(near))
        parts = [g for g in (list(clear.geoms) if hasattr(clear, "geoms") else [clear])
                 if g.geom_type == "Polygon" and not g.is_empty]
        parts.sort(key=lambda g: (-round(g.area, 4), g.bounds))
        if parts and parts[0].area >= MIN_AREA:
            out[space.uid] = parts[0]
    return out


def _on(ring, point):
    """A point of a wall's axis brought to the room's side of that wall: (the point on the outline, how far)."""
    from shapely.geometry import Point
    here = Point(*point)
    found = ring.interpolate(ring.project(here))
    return (float(found.x), float(found.y)), float(found.distance(here))


def _span(seg, centre, width):
    lo, hi = centre - width / 2.0, centre + width / 2.0
    return ((seg.c, lo), (seg.c, hi)) if seg.orient == "v" else ((lo, seg.c), (hi, seg.c))


def _doors(concept, topo, rule):
    """[(relation, its boundary, its type's key, its width, its middle, its Swing)] of the doors as the generation
    will put them now."""
    out = []
    for rel in sorted(concept.relations.values(), key=lambda r: r.uid):
        try:
            seat = concept_bim.door_seat(concept, topo, rel)
        except Exception:                               # noqa: BLE001 (a door that cannot be worked out: not read)
            seat = None
        if seat is None or seat[3] is None:
            continue
        seg, key, width, centre = seat
        out.append((rel, seg, key, float(width), float(centre),
                    doors_core.swing(concept, rel, seg, centre, width, rule)))
    return out


def read(concept, topo=None, only=None):
    """{room uid: core.furnish.room.Room} of the Concept's indoor regular rooms (`only`: these), in the Concept's
    own frame. A room with no door to get in by says so in its notes, as a room of the model does."""
    topo = topo if topo is not None else concept_bim._topo_of(concept)
    if topo is None:
        return {}
    floors = _outlines(concept, topo)
    if only is not None:
        floors = {uid: poly for uid, poly in floors.items() if uid in only}
    if not floors:
        return {}
    doors = _doors(concept, topo, concept_bim.door_rule(concept))
    try:
        windows = concept_bim.windows_of(concept, topo)[0]
    except Exception:                                   # noqa: BLE001
        windows = []
    size_of = concept_bim.window_size_of(concept)
    out = {}
    for uid, poly in floors.items():
        space = concept.spaces[uid]
        room = Room(uid, [(float(x), float(y)) for x, y in list(poly.exterior.coords)[:-1]], name=space.name or "",
                    use=space.use or "", height=float(space.height or concept.profile.wall_height or 2.6))
        ring = room.polygon.exterior
        for rel, seg, key, width, centre, swing in doors:
            if uid not in (seg.a, seg.b):
                continue
            (a, far_a), (b, far_b) = (_on(ring, p) for p in _span(seg, centre, width))
            if max(far_a, far_b) > REACH or math.hypot(b[0] - a[0], b[1] - a[1]) < 0.2:
                continue
            spec = concept_bim.opening_spec(key)
            operation = (getattr(spec, "operation", "") or "").upper()
            found = Opening("door", rel.uid, a, b, head=float(getattr(spec, "height", 2.0) or 2.0),
                            name=_name((getattr(spec, "name_pt", ""), getattr(spec, "name_en", ""))))
            if "SLIDING" in operation or "ROLLINGUP" in operation or "REVOLVING" in operation:
                found.swing = "slide"
            else:
                found.swing = "in" if swing.into == uid else "out"
                if "DOUBLE" not in operation:
                    hinge = doors_core.leaf(seg, centre, width, swing)[0]
                    found.hinge = a if math.hypot(hinge[0] - a[0], hinge[1] - a[1]) <= \
                        math.hypot(hinge[0] - b[0], hinge[1] - b[1]) else b
            room.openings.append(found)
        sized = size_of(space)
        for window in windows:
            if window.room != uid:
                continue
            (a, far_a), (b, far_b) = (_on(ring, p) for p in window.ends())
            if max(far_a, far_b) > REACH or math.hypot(b[0] - a[0], b[1] - a[1]) < 0.2:
                continue
            spec = concept_bim.opening_spec(window.key)
            sill = float(sized[3]) if sized is not None and sized[0] == window.key else \
                float(getattr(spec, "sill", 0.9) or 0.0)
            room.openings.append(Opening("window", window.source, a, b, sill=sill,
                                         head=sill + float(getattr(spec, "height", 1.1) or 1.1)))
        if not room.doors():
            room.notes.append(("no_door", uid))
        out[uid] = room
    return out


# ---------------------------------------------------------------- the study of a room

def _dining(concept):
    """A home with a dining room of its own: its living room has no dining table."""
    return any(s.use == "refeicoes" and not s.exterior for s in concept.spaces.values())


def _sign(room, at, programme, profile, objective):
    """What a study was made for, to tell whether it still is: the room's outline and openings from its own corner
    (a room moved is the same room), its use, its programme, the profile and the objective."""
    def rel(point):                                     # (to 0.1 mm: half a wall's thickness is often x.xxx5 m, and
        return [round(float(point[0]) - at[0], DIGITS) + 0.0,       # at the millimetre a room moved would round
                round(float(point[1]) - at[1], DIGITS) + 0.0]       # the other way and seem another room)
    said = {"v": ALGO, "use": room.use, "programme": programme.key if programme is not None else "",
            "profile": profile, "objective": objective,
            "outline": [rel(p) for p in list(room.polygon.exterior.coords)[:-1]],
            "openings": sorted([o.kind, rel(o.a), rel(o.b), o.swing, rel(o.hinge) if o.hinge else [],
                                round(float(o.sill), 3)] for o in room.openings)}
    return hashlib.sha1(json.dumps(said, sort_keys=True).encode("utf-8")).hexdigest()[:20]


class Asked:
    """What a study is made with: the objects and the programmes the program knows (the user's own over them), the
    circulation profile and the objective."""

    def __init__(self, concept, profile=objs.DEFAULT_PROFILE, objective=layouts.DEFAULT_OBJECTIVE):
        self.known, wrong = furnish.library()
        self.own, wrong_programmes = furnish.programmes(self.known)
        self.wrong = list(wrong) + list(wrong_programmes)
        self.profile = profile if profile in objs.PROFILES else objs.DEFAULT_PROFILE
        self.objective = objective if objective in layouts.OBJECTIVES else layouts.DEFAULT_OBJECTIVE
        self.dining = _dining(concept)

    def programme(self, room):
        return programs.for_room(room.use, room.name, room.area, "auto", self.own, self.dining)

    def sign(self, concept, room):
        at = concept.spaces[room.key].box()[:2]
        return _sign(room, at, self.programme(room)[0], self.profile, self.objective)


def furnished(concept, room, asked):
    """One room furnished as a study: (what the room keeps — None when its use has no programme —, what is said of
    it: furnish_commands' own account of a room, the same as the BIM's)."""
    from . import furnish_commands
    programme, why = asked.programme(room)
    if programme is None:
        return None, {"room": room.key, "name": room.name, "use": room.use}
    at = concept.spaces[room.key].box()[:2]
    scene = scenes.Scene(room, asked.known, objs.PROFILES[asked.profile])
    scene.options["upper"] = True
    result = layouts.arrange(scene, programme, asked.objective, keep=furnish_commands.ALTERNATIVES)
    best = result.layouts[0] if result.layouts else None
    told = furnish_commands._told(scene, programme, why, result, best, 0, 0)
    pieces, uses = [], []
    for thing in (best.placed if best is not None else ()):
        bodies, around = thing.unit.shapes(scene.library, thing.x, thing.y, thing.angle)
        slot = thing.need.slot if thing.need is not None else thing.key
        for _part, obj, poly, height in bodies:         # (named in both languages: the project may change hands)
            pieces.append({"need": slot, "piece": obj.key,
                           "names": [obj.names[0], obj.names[1] or obj.names[0]], "ring": _ring(poly, at),
                           "height": round(float(height), 3), "base": round(float(obj.raised or 0.0), 3)})
        for _part, envelope, poly in around:
            if poly is not None and not poly.is_empty and poly.geom_type == "Polygon":
                uses.append({"need": slot, "kind": envelope.kind, "soft": bool(envelope.soft),
                             "ring": _ring(poly, at)})
    by_slot = {n.slot: n for n in programme.needs}
    missing = [{"need": m["need"], "names": list(by_slot[m["need"]].names) if m["need"] in by_slot else [m["name"]],
                "role": m["role"], "reasons": dict(m["reasons"]), "alone": bool(m["alone"])}
               for m in told["missing"]]
    kept = {"v": ALGO, "sign": _sign(room, at, programme, asked.profile, asked.objective),
            "programme": programme.key, "why": why, "profile": asked.profile, "objective": asked.objective,
            "pieces": pieces, "uses": uses, "missing": missing, "options": len(result.layouts),
            "score": round(float(best.score), 4) if best is not None else 0.0,
            "throat": round(float(best.metrics.get("throat") or 0.0), 3) if best is not None else 0.0,
            "free_area": round(float(best.metrics.get("free_area") or 0.0), 3) if best is not None else 0.0,
            "notes": sorted({code for code, _key in room.notes})}
    return kept, told


def unfit(kept):
    """What of a room's programme has no place in its study: [{need, names, role, reasons, alone}] — the pieces
    the function asks for (role «programme»), not the recommended or optional ones."""
    return [m for m in (kept or {}).get("missing") or () if m.get("role") == "programme"]


def study(concept, uids=None, profile=objs.DEFAULT_PROFILE, objective=layouts.DEFAULT_OBJECTIVE, topo=None):
    """The rooms (these, or all) furnished as a study: ({room uid: what it is to keep — None: nothing, its use has
    no programme —}, [what is said of each room furnished], [the rooms whose use has no programme], [the rooms
    asked for that are not regular indoor rooms yet]). A room whose study is still the one asked for is not worked
    out again: it is said as it was kept."""
    topo = topo if topo is not None else concept_bim._topo_of(concept)
    wanted = list(uids) if uids else [s.uid for s in concept.ordered()]
    rooms = read(concept, topo, set(wanted))
    asked = Asked(concept, profile, objective)
    keeps, told, without, skipped = {}, [], [], []
    for uid in wanted:
        room = rooms.get(uid)
        if room is None:
            skipped.append(uid)
            continue
        before = concept.spaces[uid].furnish or {}
        if before and before.get("sign") == asked.sign(concept, room):
            keeps[uid] = before
            told.append(account(concept, uid, before, asked.own))
            continue
        kept, said = furnished(concept, room, asked)
        keeps[uid] = kept
        if kept is None:
            without.append(said)
        else:
            told.append(account(concept, uid, kept, asked.own))
    return keeps, told, without, skipped


def account(concept, uid, kept, programmes=None):
    """A room's study in a few figures and words: what the command answers and the window says."""
    from . import furnish_commands
    space = concept.spaces[uid]
    programmes = programmes if programmes is not None else furnish.programmes(furnish.library()[0])[0]
    programme = programmes.get(kept.get("programme"))
    left = unfit(kept)
    by_slot = {n.slot: n for n in programme.needs} if programme is not None else {}
    texts = []
    for m in kept.get("missing") or ():
        need = by_slot.get(m["need"])
        if need is not None:
            texts.append(furnish_commands.missing_text(need, dict(m.get("reasons") or {}), bool(m.get("alone"))))
    floor = sorted({p["need"] for p in kept.get("pieces") or ()})
    return {"room": uid, "name": space.name or uid, "programme": kept.get("programme") or "",
            "programme_name": _name(programme.names) if programme is not None else kept.get("programme") or "",
            "why": kept.get("why") or "", "fits": not left, "placed": len(floor),
            "pieces": len(kept.get("pieces") or ()),
            "unfit": [_name(m.get("names")) for m in left],
            "left_out": [_name(m.get("names")) for m in kept.get("missing") or () if m.get("role") != "programme"],
            "missing": texts, "score": kept.get("score"), "throat": kept.get("throat"),
            "free_area": kept.get("free_area"), "options": kept.get("options") or 0,
            "notes": list(kept.get("notes") or ())}


# ---------------------------------------------------------------- what is kept, looked at

def studied(concept):
    """Whether any room of the Concept keeps a furniture study."""
    return any(s.furnish for s in concept.spaces.values())


def states(concept, topo=None):
    """{room uid: CURRENT | STALE} of the rooms that keep a study: STALE — the room, its door or its window is not
    as it was when the study was made (or the room is not regular any more); what is kept is then not to be read
    as true."""
    uids = {s.uid for s in concept.spaces.values() if s.furnish}
    if not uids:
        return {}
    rooms = read(concept, topo, uids)
    known = {}
    out = {}
    for uid in sorted(uids):
        kept, room = concept.spaces[uid].furnish, rooms.get(uid)
        if room is None:
            out[uid] = STALE
            continue
        key = (kept.get("profile"), kept.get("objective"))
        if key not in known:
            known[key] = Asked(concept, *key)
        out[uid] = CURRENT if kept.get("v") == ALGO and kept.get("sign") == known[key].sign(concept, room) else STALE
    return out


def issues(concept, topo=None):
    """What the furniture studies kept say to the validation: a room whose function's equipment has no place with
    its use spaces and the ways through (a warning — a proposal to look at its size, its door, its window: nothing
    is changed), and a study that is out of date (an information)."""
    out = []
    for uid, state in states(concept, topo).items():
        kept = concept.spaces[uid].furnish
        if state == STALE:
            out.append(Issue("furnish_stale", INFO, "function", [uid]))
            continue
        left = unfit(kept)
        if left:
            out.append(Issue("furnish_unfit", WARNING, "function", [uid], found=len(left),
                             note=", ".join(_name(m.get("names")) for m in left)))
    return out


def shown(concept, topo=None):
    """What the board draws: {room uid: {"at": the room's corner now, "state", "pieces": [{names, ring, base}],
    "uses": [{kind, soft, ring}], "unfit": bool}} — the rings in metres from `at`."""
    out = {}
    for uid, state in states(concept, topo).items():
        space = concept.spaces[uid]
        kept = space.furnish
        out[uid] = {"at": tuple(space.box()[:2]), "state": state, "pieces": list(kept.get("pieces") or ()),
                    "uses": list(kept.get("uses") or ()), "unfit": bool(unfit(kept))}
    return out


def generated(doc, concept=None, uids=None):
    """{room uid: the GlobalId of the room generated from it that is still in the model} — where a study goes on
    to in the BIM (doc.furnish.rooms reads those rooms themselves: the definitive dimensions)."""
    concept = concept if concept is not None else doc.concept
    out = {}
    for link in concept.links:
        if link.kind == "space" and link.source in concept.spaces and (uids is None or link.source in uids) \
                and doc.ifc.by_guid(link.guid) is not None:
            out[link.source] = link.guid
    return out
