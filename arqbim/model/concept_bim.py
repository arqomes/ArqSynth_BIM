"""(0.661) From the Concept to the model, and back (docs/CONCEPCAO-ARQUITETURA.md §5).

generate(doc) makes native elements from the Concept's regular plan — a wall for each run of boundaries (one wall
between two rooms, never two), a door for each relation of access, a room separator where two rooms are one open
space, a room (IfcSpace) for each compartment, the composition axes — in one undo step, each element knowing what
it came from (a Link in the Concept, and the property set ArqSynth_Concepcao in the IFC).

Generating again does not destroy: each element is compared three ways — what was generated then (the link's
`base`), what it is in the model now, what the Concept asks now — one property at a time (where it is, its type, its
height, its name). What only the Concept changed is brought to the model, in place (the element keeps its GlobalId,
its doors, what is dimensioned to it); what only the model changed stays as the architect left it; changed on both
sides, the model wins and the conflict is said. Nothing made by hand is ever removed in silence.

adopt(doc) is the way back: walls moved, types and names changed in the model are read into the Concept.

(0.662) Windows: for each room that wants natural light, in its walls to the outside, where the rules of
core/concept/windows put them — made, followed and left alone exactly as the doors are. They are a starting point
for the design, never a check of regulations or of comfort.

(0.663) What lies under the rooms: the floor slab of the whole plan (to the outer faces of the outside walls, its top
at the storey's level) and a floor finish in each room (between the faces of its walls), where the rules of
core/concept/floors put them — the program's own slab and floor finish, followed in place and left alone when
changed by hand as everything else is. No structure is designed."""

import math
from dataclasses import dataclass, field

import numpy as np

from ..core import rooms as rooms_core
from ..core.concept import axes as axes_core
from ..core.concept import data, library, spatial, topology, validate
from ..core.concept import doors as doors_core
from ..core.concept import floors as floors_core
from ..core.concept import windows as windows_core
from ..core.concept.data import EXTERIOR, Link
from ..core.concept.validate import ERROR, INFO, WARNING, Issue
from ..core.openings import clamp_s, fits
from ..core.walls import axis_crossing, can_join, find_joint, horizontal_dir, joint
from ..i18n import lang, t
from ..ifc import catalog
from . import concept_doc
from .document import GridAxis, IfcCommand

PSET = "ArqSynth_Concepcao"     # what an element generated from the Concept says of where it came from
RULE = "concept.generate"
TOL = 1e-3                      # m: nearer than this is the same place
STATES = ("associative", "manual", "locked", "independent", "deleted")
KINDS = ("walls", "doors", "windows", "separators", "spaces", "slabs", "floors", "axes")    # a Plan's lists, a
#                                                                                           report's parts
ELEMENTS = tuple(k for k in KINDS if k != "axes")       # those that are elements of the model (an axis is not)


# ---------------------------------------------------------------- what the catalogue says

def wall_spec(key):
    return catalog.BY_KEY.get(key) or next((s for s in catalog.types() if s.key == key and s.kind == "wall"), None)


def opening_spec(key):
    return catalog.OPENING_BY_KEY.get(key) or next((s for s in catalog.openings() if s.key == key), None)


def thickness_of(key):
    spec = wall_spec(key)
    return float(spec.thickness) if spec is not None else 0.20


def slab_spec(key):
    """(0.663) The slab type of this key, or None."""
    spec = catalog.BY_KEY.get(key) or next((s for s in catalog.types() if s.key == key), None)
    return spec if spec is not None and spec.kind == "slab" else None


def floor_finishes():
    """(0.663) The floor finishes the program has: [key] (ifc/coverings.FLOORINGS)."""
    from ..ifc.coverings import FLOORINGS
    return list(FLOORINGS)


def slabs_of(concept, topo=None):
    """(0.663) [core.concept.floors.Slab] of the Concept as it is now, with the project's wall thicknesses — []
    when the profile asks for no slab."""
    if not concept.profile.slab:
        return []
    return floors_core.slabs(concept, topo if topo is not None else _topo_of(concept), thickness_of)


def floors_of(concept, topo=None):
    """(0.663) ([core.concept.floors.Floor], [Issue]) of the Concept as it is now: each room's floor finish, between
    the faces of its walls. (0.700) A room given finishes whose profile lays a floor has none of these: its floor is
    the profile's, laid by AutoFinishing (model/concept_finish) — never two floors over each other."""
    floors, issues = floors_core.floors(concept, topo if topo is not None else _topo_of(concept), thickness_of)
    if any(s.finish for s in concept.spaces.values()):
        from . import concept_finish
        known = concept_finish.profiles()
        own = {uid for uid, s in concept.spaces.items() if concept_finish.floor_has_profile(concept, s, known)}
        floors = [f for f in floors if f.room not in own]
    return floors, issues


def _pack_w(concept, outline, holes=()):
    """An outline (and its holes) of the Concept's frame, packed in the project's coordinates."""
    to_plan = concept.frame.to_plan
    return floors_core.pack([to_plan(p) for p in outline], [[to_plan(p) for p in h] for h in holes])


def door_key(concept, rel):
    return concept.profile.exterior_door if rel.b == EXTERIOR else concept.profile.door


def door_width_of(concept):
    """fn(relation) -> the width its door will have (the relation's own, else its type's)."""
    def width(rel):
        if rel.width > 0:
            return float(rel.width)
        spec = opening_spec(door_key(concept, rel))
        return float(spec.width) if spec is not None else 0.80
    return width


def door_segs(concept, topo, rel, hosted=None):
    """(0.664) The pieces of boundary the door of a relation of access may be in — the walls between its two
    rooms, or (the way in from outside) the room's walls to the outside —, the longest first."""
    if rel.b == EXTERIOR:
        segs = [s for s in topo.segments if not s.shared and rel.a in (s.a, s.b)]
    else:
        segs = topo.of(rel.pair())
    return sorted((s for s in segs if topology.is_wall(topology.kind_of(concept, s)[0])
                   and (hosted is None or s.uid in hosted)), key=lambda s: (-round(s.length, 6), s.uid))


def door_place(concept, topo, rel, x, y):
    """(0.664) Where a point of the board puts a relation's door: (the piece of boundary nearest it of those the
    door may be in, how far along it 0…1), or None when it has no wall to be in."""
    best = None
    for seg in door_segs(concept, topo, rel):
        along, across = (y, x) if seg.orient == "v" else (x, y)
        near = min(max(along, seg.lo), seg.hi)
        rank = (round(math.hypot(along - near, across - seg.c), 6), seg.uid)
        if best is None or rank < best[0]:
            best = (rank, seg, near)
    if best is None:
        return None
    _rank, seg, near = best
    return seg, (round((near - seg.lo) / seg.length, 6) if seg.length > 1e-9 else 0.5)


def door_seat(concept, topo, rel, hosted=None):
    """Where the door of a relation of access goes: (its boundary, its type's key, its width, its middle along
    the boundary — None when the boundary is too short for it). None when it has no wall to be in, or its type
    is not known. hosted: only these boundaries (uids) have a wall."""
    if rel.kind not in ("access", "circulation") or rel.access != "door":
        return None
    segs = door_segs(concept, topo, rel, hosted)
    if not segs:
        return None
    # (0.664) the wall the architect chose for it on the board, while it is still there; else the longest
    seg = next((s for s in segs if s.uid == rel.seg), segs[0])
    key = door_key(concept, rel)
    spec = opening_spec(key)
    if spec is None:
        return None
    width, profile = float(spec.width), concept.profile
    if seg.length + 1e-9 < width + 2.0 * profile.door_clearance:
        return seg, key, width, None
    margin = min(profile.door_clearance + thickness_of(profile.exterior_wall) / 2.0, (seg.length - width) / 2.0)
    centre = seg.lo + seg.length * rel.position
    centre = min(max(centre, seg.lo + margin + width / 2.0), seg.hi - margin - width / 2.0)
    return seg, key, width, centre


def door_rule(concept):
    """(0.665) The rule the Concept's doors open by (core/concept/doors): its profile's, else its typology's kind
    of building — housing: into the rooms; a building open to the public: the ways out outwards."""
    building = ""
    try:
        from .concept_commands import _user_library
        found = library.typology(concept.typology or library.HOUSE.key, _user_library())
        building = found.building if found is not None else ""
    except Exception:                                   # noqa: BLE001 (a library that cannot be read: housing)
        building = ""
    return doors_core.rule_of(concept, building)


def door_swing(concept, topo, rel, seat=None, rule=None):
    """(0.665) Which way the door of a relation opens where it is now: a core.concept.doors.Swing, or None when it
    has no door. seat: its door_seat, when already worked out."""
    seat = seat if seat is not None else door_seat(concept, topo, rel)
    if seat is None or seat[3] is None:
        return None
    return doors_core.swing(concept, rel, seat[0], seat[3], seat[2], rule or door_rule(concept))


def door_spans(concept, topo):
    """[(boundary uid, middle along it, width)] of the doors the Concept's relations ask for: what a window has to
    keep clear of."""
    out = []
    for rel in sorted(concept.relations.values(), key=lambda r: r.uid):
        seat = door_seat(concept, topo, rel)
        if seat is not None and seat[3] is not None:
            out.append((seat[0].uid, float(seat[3]), float(seat[2])))
    return out


def window_size_of(concept):
    """fn(room) -> (type key, width, height, sill) of the windows of a room — its own type's, else the profile's
    —, or None when that is not a window type the project has."""
    def size(space):
        key = windows_core.type_key(concept, space)
        spec = opening_spec(key) if key else None
        if spec is None or spec.kind != "window":
            return None
        return key, float(spec.width), float(spec.height), float(spec.sill)
    return size


def _plain_type(name):
    """A door type's name without what says which hand it is hinged on («Porta 80 (à direita)» is «Porta 80»)."""
    from ..ifc.edit import RIGHT_HAND
    name = name or ""
    for suffix in RIGHT_HAND.values():
        if name.endswith(suffix):
            name = name[:-len(suffix)]
    return name


def _door_side(frame, want, level):
    """(0.665) The face of its wall a door is made from to open to where it is wanted: it opens to the other one
    (IfcModel.add_opening: from the first face it opens towards the second)."""
    across = frame.to_local(np.array((want["opens_w"][0], want["opens_w"][1], level)))[1]
    return -1 if across > (frame.y0 + frame.y1) / 2.0 else 1


def _turn_door(ifc, guid, want, level, language, side=True):
    """(0.665) A door of the model turned to open as wanted — to the other side of its wall and / or its hinges to
    the other jamb —, where it stands: the same door. One with no one side for its hinges (two leaves, sliding…)
    only changes side."""
    if side:
        st = ifc.filling_state(guid)
        if st["side"] != _door_side(st["frame"], want, level):
            ifc.flip_door(guid, False, True, language)
    found = ifc.door_hinge(guid)
    if found is None:
        return
    jamb = np.asarray(want["hinge_w"], dtype=float)
    hinge, other = (np.asarray(p, dtype=float)[:2] for p in found)
    if float(np.linalg.norm(jamb - hinge)) > float(np.linalg.norm(jamb - other)):
        ifc.flip_door(guid, True, False, language)


def _topo_of(concept):
    return topology.build(validate.boxes_of(concept), concept.profile.snap * 2.0)


def windows_of(concept, topo=None, by_hand=None, moving=None):
    """([core.concept.windows.Window], [Issue]) of the Concept as it is now, with the project's own window types,
    wall thicknesses and doors: where its windows would go. A design starting point — it checks no regulation.
    by_hand (0.664): {room uid: places} tried in place of the rooms' own (a window being dragged on the board);
    moving: {room uid: the index of the one being moved} — it gives way to the room's others."""
    topo = topo if topo is not None else _topo_of(concept)
    return windows_core.place(concept, topo, window_size_of(concept), thickness_of, door_spans(concept, topo),
                              by_hand, moving)


def window_share(concept, space, found=None, topo=None):
    """(how many windows, their opening area in m², that area as a fraction of the room's clear floor area) of a
    room, as the rules put them now. Sizes only."""
    topo = topo if topo is not None else _topo_of(concept)
    found = found if found is not None else windows_of(concept, topo)[0]
    return windows_core.share(concept, topo, space, found, window_size_of(concept), thickness_of)


def storey_of(doc, concept=None):
    """The storey the Concept is on: its own when it is still there, else the one being worked on."""
    concept = concept if concept is not None else doc.concept
    known = [g for g, _n, _z in doc.ifc.storeys()]
    if concept.storey in known:
        return concept.storey
    return doc.active_storey if doc.active_storey in known else (known[0] if known else None)


def _level(doc, storey):
    return float(next((z for g, _n, z in doc.ifc.storeys() if g == storey), 0.0))


# ---------------------------------------------------------------- validation, with the project's rules

def check(doc, concept=None, topo=None, known=None):
    """Every issue of the Concept (core/concept/validate) checked with the project's own: the walls' real
    thicknesses, the doors' widths, the programme's lines not placed yet and its conflicting uses — and what has
    happened in the model to the elements generated from it."""
    concept = concept if concept is not None else doc.concept
    ifc = doc.ifc
    needs, conflict = None, None
    if hasattr(ifc, "room_program"):
        from . import program_rules
        try:
            building, rules = ifc.room_program_type(), ifc.room_program_rules()
            needs = [(n.uid, n.name, n.count) for n in ifc.room_program()
                     if any(s.need for s in concept.spaces.values())] or None
        except Exception:                               # noqa: BLE001 (a programme that cannot be read: none)
            building, rules = None, []

        def conflict(use_a, use_b):
            rule = program_rules.conflict_of(building, use_a, use_b, rules) if use_a and use_b else None
            return (rule[2] or "{} | {}".format(rule[0], rule[1])) if rule else None
    topo = topo if topo is not None else _topo_of(concept)
    issues = validate.check(concept, topo, thickness_of, door_width_of(concept), conflict, needs)
    issues += windows_of(concept, topo)[1]              # (0.662) the windows that could not be put where asked
    issues += floors_of(concept, topo)[1]               # (0.663) the rooms with no floor left between their walls
    if any(s.furnish for s in concept.spaces.values()):  # (0.683) the rooms whose function's equipment has no place
        from . import concept_furnish
        try:
            issues += concept_furnish.issues(concept, topo)
        except Exception:                               # noqa: BLE001 (a study that cannot be read: not said)
            pass
    if any(s.finish for s in concept.spaces.values()):   # (0.700) the finishes chosen: a profile gone, another use's
        from . import concept_finish
        try:
            issues += concept_finish.issues(concept, topo)
        except Exception:                               # noqa: BLE001 (finishes that cannot be read: not said)
            pass
    return validate.ordered(issues + link_issues(doc, concept, known))


# ---------------------------------------------------------------- reading the model

def _type_name(ifc, guid):
    import ifcopenshell.util.element as util
    element = ifc.by_guid(guid)
    found = util.get_type(element) if element is not None else None
    return (found.Name or "") if found is not None else ""


def _key_of_type(name, kind="wall"):
    """The catalogue key of a type by its name (the IFC keeps the name), or None."""
    specs = catalog.types() if kind == "wall" else catalog.openings()
    for spec in specs:
        if spec.kind == kind and name and name in (spec.name_pt, spec.name_en):
            return spec.key
    return None


def _wall_now(ifc, guid):
    s, e, _t = ifc.wall_axis(guid)
    _length, height, _thickness = ifc.wall_params(guid)
    return {"axis": [round(float(v), 5) for v in (s[0], s[1], e[0], e[1])], "type": _type_name(ifc, guid),
            "height": round(float(height), 5)}


def _door_now(ifc, guid):
    wall, at, _width = ifc.filling_place(guid)
    out = {"wall": wall, "at": [round(at[0], 5), round(at[1], 5)], "type": _type_name(ifc, guid)}
    swing = ifc.door_swing(guid) if hasattr(ifc, "door_swing") else None
    if swing is not None:                               # (0.665) a door's: the side it opens to and its hinges' hand
        out["swing"] = swing
    return out


def _space_now(ifc, guid):
    space = ifc.by_guid(guid)
    return {"name": space.LongName or ""}


def _slab_now(ifc, guid):
    info = ifc.slab_outline(guid)
    return {"shape": floors_core.pack(info["outline"], info["holes"]), "type": _type_name(ifc, guid)}


def _floor_now(ifc, guid):
    plan = ifc.ceiling_params(guid)                     # (a floor finish keeps its plan as a ceiling does)
    return {"shape": floors_core.pack(plan["outline"], plan["holes"]),
            "finish": str(ifc._params(ifc.by_guid(guid)).get("Acabamento") or "")}


def _near(a, b, tol=TOL):
    return a is not None and b is not None and len(a) == len(b) and all(abs(x - y) <= tol for x, y in zip(a, b))


def _alive(doc, link):
    if link.kind == "axis":
        return any(a.uid == link.guid for a in doc.grids)
    return doc.ifc.by_guid(link.guid) is not None


def differs(doc, link):
    """What of a generated element is no longer as it was generated: a set of "geometry", "type", "height",
    "name" — changed in the model since (by hand, or by another tool)."""
    base, out = link.base or {}, set()
    try:
        if link.kind == "wall":
            now = _wall_now(doc.ifc, link.guid)
            if not _near(now["axis"], base.get("axis")):
                out.add("geometry")
            if now["type"] != base.get("type"):
                out.add("type")
            if abs(now["height"] - float(base.get("height", now["height"]))) > TOL:
                out.add("height")
        elif link.kind in ("door", "window"):
            now = _door_now(doc.ifc, link.guid)
            if now["wall"] != base.get("wall") or not _near(now["at"], base.get("at")):
                out.add("geometry")
            if now["type"] != base.get("type"):
                out.add("type")
            # (0.665) turned by hand in the model. A door generated before 0.665 (nothing kept of how it stood) was
            # always made from its wall's first face with its type's own hand: turned, it is on the other face or
            # has the other hand's type
            if link.kind == "door" and "swing" in now:
                was = base.get("swing")
                if (now["swing"] != was) if was is not None else (
                        not now["swing"].startswith("-1") or now["type"] != base.get("type")):
                    out.add("swing")
        elif link.kind == "space":
            if _space_now(doc.ifc, link.guid)["name"] != base.get("name"):
                out.add("name")
        elif link.kind == "slab":
            now = _slab_now(doc.ifc, link.guid)
            if not floors_core.same(now["shape"], base.get("shape")):
                out.add("geometry")
            if now["type"] != base.get("type"):
                out.add("type")
        elif link.kind == "floor":
            now = _floor_now(doc.ifc, link.guid)
            if not floors_core.same(now["shape"], base.get("shape")):
                out.add("geometry")
            if now["finish"] != base.get("finish"):
                out.add("type")
        elif link.kind == "axis":
            axis = next(a for a in doc.grids if a.uid == link.guid)
            if not _near([*axis.start, *axis.end], base.get("ends")):
                out.add("geometry")
    except Exception:                                   # noqa: BLE001 (no longer what it was made as: changed)
        out.add("geometry")
    return out


def link_state(doc, link):
    """(state, what differs): "deleted" when the element is gone from the model; the architect's "locked" or
    "independent"; else "manual" when it was changed in the model since it was generated, "associative" when it
    is as generated."""
    if not _alive(doc, link):
        return "deleted", set()
    if link.state in ("locked", "independent"):
        return link.state, set()
    what = differs(doc, link)
    return ("manual" if what else "associative"), what


def states(doc, concept=None):
    """[(Link, state, what differs)] of every generated element."""
    concept = concept if concept is not None else doc.concept
    return [(link,) + link_state(doc, link) for link in concept.links]


def link_issues(doc, concept=None, known=None):
    """What the model did to the generated elements, as issues: those deleted by hand (never made again in
    silence) — the changed ones are not issues, they are the architect's. known: states(), when already read."""
    out = []
    for link, state, _what in (known if known is not None else states(doc, concept)):
        if state == "deleted":
            rooms = [] if link.kind in ("axis", "slab") else _rooms(
                (link.base or {}).get("rooms", "") if link.kind == "door" else link.source)
            out.append(Issue("bim_deleted", INFO if link.kind in ("separator", "axis") else WARNING, "bim",
                             rooms, element=link.guid,
                             relation=link.source if link.kind == "door" else "", found=link.kind, fix="restore",
                             note=link.source))
    return out


def _rooms(source):
    """The rooms a link's source names ("a|b+a|N", "a|b#1", a room's uid)."""
    out = []
    for key in str(source).split("+"):
        parts = key.split("#")[0].split("|")
        rooms = parts[:1] if len(parts) == 2 and parts[1] in data.SIDES else parts
        out += [r for r in rooms if r and r not in out]
    return out


def _hosted(ifc, guid):
    element = ifc.by_guid(guid)
    return [f.RelatedBuildingElement.GlobalId for rel in (getattr(element, "HasOpenings", None) or ())
            for f in (rel.RelatedOpeningElement.HasFillings or ())]


# ---------------------------------------------------------------- the plan of a generation

@dataclass
class Plan:
    """What generating now would do — worked out without touching anything (the preview)."""
    storey: str = ""
    level: float = 0.0
    revision: int = 0
    blocked: list = field(default_factory=list)         # the issues that stop it (nothing is generated)
    issues: list = field(default_factory=list)          # everything worth saying, the conflicts found included
    walls: list = field(default_factory=list)           # (mode, Link or None, Run or None, what): mode "new" |
    #                                                     "update" | "keep" | "remove" | "orphan" | "frozen" | "drop"
    doors: list = field(default_factory=list)           # (mode, Link or None, want or None, what)
    windows: list = field(default_factory=list)         # (0.662) the same, of the windows
    separators: list = field(default_factory=list)
    spaces: list = field(default_factory=list)
    slabs: list = field(default_factory=list)           # (0.663) the floor slab(s) of the whole plan
    floors: list = field(default_factory=list)          # (0.663) a floor finish for each room
    axes: list = field(default_factory=list)
    host: dict = field(default_factory=dict)            # boundary (Segment.uid) -> index in `walls` of its wall
    ends: dict = field(default_factory=dict)            # (0.663) a run's source -> (lo, hi): topology.wall_ends
    manual: dict = field(default_factory=dict)          # element id -> what the model had changed of it, before
    states: dict = field(default_factory=dict)          # element id -> (state, what differs), read once
    touched: set = field(default_factory=set)           # the elements the generation changed the shape of
    topo: object = None

    def state_of(self, doc, link):
        found = self.states.get(link.guid)
        if found is None:
            found = self.states[link.guid] = link_state(doc, link)
        return found

    def counts(self):
        out = {}
        for kind in KINDS:
            for mode, *_rest in getattr(self, kind):
                if mode in ("new", "update", "remove"):
                    out.setdefault(kind, {}).setdefault(mode, 0)
                    out[kind][mode] += 1
        return out

    def nothing_to_do(self):
        """Nothing to make, change or remove — and no link to an element that is gone to let go of."""
        return not self.counts() and not any(x[0] == "drop" for kind in KINDS for x in getattr(self, kind))


def _in_scope(only, source):
    return only is None or any(r in only for r in _rooms(source))


def _point(concept, x, y, z):
    px, py = concept.frame.to_plan((x, y))
    return np.array((float(px), float(py), float(z)))


def _three_way(plan, doc, link, wanted, groups, kind, rooms=()):
    """One generated element compared three ways. groups: {property: (the key in the link's base of what was
    wanted then, what is wanted now)}. Returns (mode, the properties to bring to the model)."""
    state, changed_in_model = plan.state_of(doc, link)
    if state == "deleted":
        return "frozen", set()
    if state in ("locked", "independent"):
        return "frozen", set()
    plan.manual[link.guid] = set(changed_in_model)
    todo = set()
    for prop, (key, now) in groups.items():
        was = (link.base or {}).get(key)
        same = _near(was, now) if isinstance(now, (list, tuple)) else (
            abs(float(was) - float(now)) <= TOL if isinstance(now, float) and was is not None else was == now)
        if same:
            continue
        if prop in changed_in_model:                    # changed on both sides: the model wins, and it is said
            plan.issues.append(Issue("bim_conflict", WARNING, "bim", list(rooms), element=link.guid, found=kind,
                                     note=prop, fix="adopt"))
        else:
            todo.add(prop)
    return ("update" if todo else "keep"), todo


def plan(doc, only=None, with_axes=True, concept=None):
    """The Plan of generating from the document's Concept now. only: the rooms (uids) to generate for — what
    touches none of them is left exactly as it is."""
    concept = concept if concept is not None else doc.concept
    only = set(only) if only is not None else None
    out = Plan(storey=storey_of(doc, concept) or "", revision=int(concept.revision) + 1)
    out.level = _level(doc, out.storey)
    rough = [s.uid for s in concept.ordered() if not s.rect and (s.w > 0 or s.outline or s.target_area > 0)]
    boxes = {s.uid: tuple(s.rect) for s in concept.spaces.values() if s.rect}
    out.topo = topo = topology.build(boxes, concept.profile.snap * 2.0)
    regular = data.copy(concept)
    for uid in rough:
        del regular.spaces[uid]
    regular.relations = {k: r for k, r in regular.relations.items() if r.a not in rough and r.b not in rough}
    known = states(doc, concept)                        # (each element read once: a wall of many doors is slow)
    out.states = {link.guid: (state, what) for link, state, what in known}
    out.issues = check(doc, regular, topo, known)
    if rough:
        out.issues.append(Issue("not_regular", ERROR, "bim", rough, fix="regularise"))
    if not out.storey:
        out.issues.append(Issue("no_storey", ERROR, "bim"))
    if not boxes:
        out.issues.append(Issue("nothing_to_generate", ERROR, "bim", fix="place"))
    for key in sorted({concept.profile.exterior_wall, concept.profile.interior_wall}
                      | {r.wall_type for r in concept.boundaries.values() if r.wall_type}):
        if wall_spec(key) is None:
            out.issues.append(Issue("unknown_type", ERROR, "bim", found=key, fix="profile"))
    for key in sorted({concept.profile.door, concept.profile.exterior_door}):
        if opening_spec(key) is None:
            out.issues.append(Issue("unknown_type", ERROR, "bim", found=key, fix="profile"))
    window_size = window_size_of(regular)
    for key in sorted({windows_core.type_key(regular, s) for s in regular.spaces.values()
                       if windows_core.wants(regular, s) and window_size(s) is None}):
        out.issues.append(Issue("unknown_type", ERROR, "bim", found=key, fix="profile"))
    if concept.profile.slab and slab_spec(concept.profile.slab) is None:        # (0.663)
        out.issues.append(Issue("unknown_type", ERROR, "bim", found=concept.profile.slab, fix="profile"))
    known_finishes = set(floor_finishes())
    for key in sorted({floors_core.finish_of(regular, s) for s in regular.spaces.values()} - known_finishes - {""}):
        out.issues.append(Issue("unknown_type", ERROR, "bim", found=key, fix="profile"))
    out.issues = validate.ordered(out.issues)
    out.blocked = [i for i in out.issues if i.severity == ERROR and (i.category == "bim" or only is None or any(
        u in only for u in i.spaces) or not i.spaces)]
    if out.blocked:
        return out
    profile, level = concept.profile, out.level

    # ---- walls: each run of boundaries against the walls generated before, by the boundaries they share
    runs = topology.wall_runs(regular, topo)
    out.ends = {run.source: ends for run, ends in zip(runs, topology.wall_ends(runs, thickness_of))}
    old = [k for k in concept.links if k.kind == "wall"]
    pairs = []
    for i, link in enumerate(old):
        keys = set(link.source.split("+"))
        for j, run in enumerate(runs):
            shared = len(keys & set(run.keys))
            if shared:
                pairs.append((-shared, i, j))
    of_link, of_run = {}, {}
    for _shared, i, j in sorted(pairs):
        if i not in of_link and j not in of_run:
            of_link[i], of_run[j] = j, i
    for j, run in enumerate(runs):
        if not _in_scope(only, run.source):
            if j in of_run:
                out.walls.append(("frozen", old[of_run[j]], run, set()))
                for key in run.keys:
                    out.host[key] = len(out.walls) - 1
            continue
        a, b = run.ends()
        wanted = {"run": [round(float(v), 6) for v in (*_point(regular, *a, level)[:2], *_point(regular, *b, level)[:2])],
                  "key": run.wall_type, "height_w": float(profile.wall_height)}
        if j in of_run:
            link = old[of_run[j]]
            mode, what = _three_way(out, doc, link, wanted, {"geometry": ("run", wanted["run"]),
                                                             "type": ("key", wanted["key"]),
                                                             "height": ("height_w", wanted["height_w"])},
                                    "wall", _rooms(run.source))
            out.walls.append((mode, link, run, what))
        else:
            out.walls.append(("new", None, run, set()))
        for key in run.keys:
            out.host[key] = len(out.walls) - 1
    gone = []
    for i, link in enumerate(old):
        if i in of_link:
            continue
        state, what = out.state_of(doc, link)
        if state == "deleted":
            out.walls.append(("drop", link, None, set()))       # gone from the model and from the Concept
        elif not _in_scope(only, link.source) or state in ("locked", "independent"):
            out.walls.append(("frozen", link, None, set()))
        else:
            gone.append((link, state))
    doors_of = {k.guid: k for k in concept.links if k.kind in ("door", "window")}
    for link, state in gone:
        theirs = [g for g in _hosted(doc.ifc, link.guid)]
        touched = [g for g in theirs if g not in doors_of or out.state_of(doc, doors_of[g])[0] != "associative"]
        if state == "manual" or touched:                # changed by hand, or holding what the architect put in it
            out.walls.append(("orphan", link, None, set()))
            out.issues.append(Issue("bim_orphan", WARNING, "bim", _rooms(link.source), element=link.guid,
                                    found="wall", note="hosted" if touched and state != "manual" else "manual",
                                    fix="detach"))
        else:
            out.walls.append(("remove", link, None, set()))
    removed_walls = {w[1].guid for w in out.walls if w[0] == "remove"}

    # ---- doors: one for each relation of access across a boundary that is a wall
    wants, rule = {}, door_rule(regular)
    for rel in sorted(regular.relations.values(), key=lambda r: r.uid):
        seat = door_seat(regular, topo, rel, out.host)
        if seat is None:
            continue
        seg, key, width, centre = seat
        if centre is None:
            out.issues.append(Issue("door_no_room", WARNING, "bim", [u for u in (rel.a, rel.b) if u],
                                    relation=rel.uid, expected=round(width + 2.0 * profile.door_clearance, 3),
                                    found=round(seg.length, 3), unit="m", fix="resize"))
            continue
        at = (seg.c, centre) if seg.orient == "v" else (centre, seg.c)
        # (0.665) which way it opens: a point on the side it opens to and its hinges' jamb, as the rules (or the
        # architect) have them — core/concept/doors
        found = doors_core.swing(regular, rel, seg, centre, width, rule)
        jamb, _latch, opened = doors_core.leaf(seg, centre, width, found)
        wants[rel.uid] = {"source": rel.uid, "seg": seg.uid, "key": key,
                          "at_w": [round(float(v), 6) for v in _point(regular, *at, level)[:2]],
                          "rooms": [u for u in (rel.a, rel.b) if u], "swing_w": found.token(),
                          "hinge_w": [round(float(v), 6) for v in _point(regular, *jamb, level)[:2]],
                          "opens_w": [round(float(v), 6) for v in _point(regular, *opened, level)[:2]]}
    seen = set()
    for link in [k for k in concept.links if k.kind == "door"]:
        want = wants.get(link.source)
        scope = _in_scope(only, "|".join(want["rooms"])) if want else _in_scope(
            only, "|".join(_rooms((link.base or {}).get("rooms", ""))))
        state, what = out.state_of(doc, link)
        lost = state != "deleted" and (link.base or {}).get("wall") in removed_walls
        if want is not None:
            seen.add(link.source)
        if state == "deleted" and not lost:
            out.doors.append(("frozen" if want is not None else "drop", link, want, set()))
        elif lost:                                      # its wall goes: the door with it; made again if still wanted
            out.doors.append(("remove", link, None, set()))
            if want is not None and scope:
                out.doors.append(("new", None, want, set()))
        elif not scope or state in ("locked", "independent"):
            out.doors.append(("frozen", link, want, set()))
        elif want is None:
            if state == "manual":
                out.doors.append(("orphan", link, None, set()))
                out.issues.append(Issue("bim_orphan", WARNING, "bim", _rooms((link.base or {}).get("rooms", "")),
                                        element=link.guid, found="door", note="manual", fix="detach"))
            else:
                out.doors.append(("remove", link, None, set()))
        else:
            mode, todo = _three_way(out, doc, link, want, {"geometry": ("at_w", want["at_w"]),
                                                           "type": ("key", want["key"]),
                                                           "swing": ("swing_w", want["swing_w"])},
                                    "door", want["rooms"])
            out.doors.append((mode, link, want, todo))
    for uid in sorted(wants):
        if uid not in seen and _in_scope(only, "|".join(wants[uid]["rooms"])):
            out.doors.append(("new", None, wants[uid], set()))

    # ---- windows (0.662): where core/concept/windows puts them, in the walls to the outside of the rooms that
    # want natural light — clear of every door asked for, in or out of what is being generated now
    found, _said = windows_core.place(regular, topo, window_size, thickness_of, door_spans(regular, topo))
    wants = {}
    for win in found:
        if win.seg not in out.host:
            continue
        box = regular.spaces[win.room].box()
        wants[win.source] = {"source": win.source, "seg": win.seg, "key": win.key, "rooms": [win.room],
                             "at_w": [round(float(v), 6) for v in _point(regular, *win.at(), level)[:2]],
                             "inside_w": [round(float(v), 6) for v in _point(
                                 regular, (box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0, level)[:2]]}
    seen = set()
    for link in [k for k in concept.links if k.kind == "window"]:
        want = wants.get(link.source)
        rooms = _rooms(link.source)
        scope = _in_scope(only, link.source)
        state, what = out.state_of(doc, link)
        lost = state != "deleted" and (link.base or {}).get("wall") in removed_walls
        if want is not None:
            seen.add(link.source)
        if state == "deleted" and not lost:             # taken out by hand: never made again in silence
            out.windows.append(("frozen" if want is not None else "drop", link, want, set()))
        elif lost:                                      # its wall goes: the window with it; made again if still wanted
            out.windows.append(("remove", link, None, set()))
            if want is not None and scope:
                out.windows.append(("new", None, want, set()))
        elif not scope or state in ("locked", "independent"):
            out.windows.append(("frozen", link, want, set()))
        elif want is None:
            if state == "manual":
                out.windows.append(("orphan", link, None, set()))
                out.issues.append(Issue("bim_orphan", WARNING, "bim", rooms, element=link.guid, found="window",
                                        note="manual", fix="detach"))
            else:
                out.windows.append(("remove", link, None, set()))
        else:
            mode, todo = _three_way(out, doc, link, want, {"geometry": ("at_w", want["at_w"]),
                                                           "type": ("key", want["key"])}, "window", rooms)
            out.windows.append((mode, link, want, todo))
    for source in sorted(wants):
        if source not in seen and _in_scope(only, source):
            out.windows.append(("new", None, wants[source], set()))

    # ---- separators: where two indoor rooms are one open space
    wants = {}
    for seg in topo.segments:
        a, b = regular.spaces.get(seg.a), regular.spaces.get(seg.b)
        if seg.shared and a is not None and b is not None and not a.exterior and not b.exterior \
                and topology.kind_of(regular, seg)[0] == "virtual":
            p, q = seg.ends()
            wants[seg.uid] = {"source": seg.uid, "ends": [round(float(v), 6) for v in (
                *_point(regular, *p, level)[:2], *_point(regular, *q, level)[:2])]}
    seen = set()
    for link in [k for k in concept.links if k.kind == "separator"]:
        want, alive = wants.get(link.source), _alive(doc, link)
        if want is not None:
            seen.add(link.source)
        if not _in_scope(only, link.source) or link.state in ("locked", "independent"):
            out.separators.append(("frozen", link, want, set()))
        elif not alive:
            out.separators.append(("frozen" if want is not None else "drop", link, want, set()))
        elif want is None:
            out.separators.append(("remove", link, None, set()))
        elif _near(want["ends"], (link.base or {}).get("ends")):
            out.separators.append(("keep", link, want, set()))
        else:
            out.separators.append(("update", link, want, {"geometry"}))
    for uid in sorted(wants):
        if uid not in seen and _in_scope(only, uid):
            out.separators.append(("new", None, wants[uid], set()))

    # ---- rooms
    wants = {}
    for space in regular.ordered():
        if space.exterior or not space.rect:
            continue
        x0, y0, x1, y1 = space.rect
        wants[space.uid] = {"source": space.uid, "name_w": space.name or space.code or space.uid,
                            "seed_w": [round(float(v), 6) for v in _point(regular, (x0 + x1) / 2.0, (y0 + y1) / 2.0,
                                                                          level)[:2]],
                            "use": space.use, "need": space.need}
    seen = set()
    for link in [k for k in concept.links if k.kind == "space"]:
        want = wants.get(link.source)
        state, what = out.state_of(doc, link)
        if want is not None:
            seen.add(link.source)
        if state == "deleted":
            out.spaces.append(("frozen" if want is not None else "drop", link, want, set()))
        elif not _in_scope(only, link.source) or state in ("locked", "independent"):
            out.spaces.append(("frozen", link, want, set()))
        elif want is None:
            out.spaces.append(("remove", link, None, set()))    # (a room's name changed by hand goes with the room)
        else:
            mode, todo = _three_way(out, doc, link, want, {"name": ("name_w", want["name_w"]),
                                                           "seed": ("seed_w", want["seed_w"])}, "space",
                                    [link.source])
            out.spaces.append((mode, link, want, todo))
    for uid in wants:
        if uid not in seen and _in_scope(only, uid):
            out.spaces.append(("new", None, wants[uid], set()))

    # ---- (0.663) the floor slab (the whole plan's: not made for a part of it) and each room's floor finish
    def lying(kind, links, wants, whole):
        """The slabs or the floor finishes generated before against those wanted now, as the doors are: in place
        when only the Concept changed, left when changed by hand, never made again when deleted by hand."""
        rows, seen = [], set()
        for link in links:
            want = wants.get(link.source)
            rooms = [] if whole else _rooms(link.source)
            scope = only is None if whole else _in_scope(only, link.source)
            state, _what = out.state_of(doc, link)
            if want is not None:
                seen.add(link.source)
            if state == "deleted":                      # taken out by hand: never made again in silence
                rows.append(("frozen" if want is not None or not scope else "drop", link, want, set()))
            elif not scope or state in ("locked", "independent"):
                rows.append(("frozen", link, want, set()))
            elif want is None:
                if state == "manual":
                    rows.append(("orphan", link, None, set()))
                    out.issues.append(Issue("bim_orphan", WARNING, "bim", rooms, element=link.guid, found=kind,
                                            note="manual", fix="detach"))
                else:
                    rows.append(("remove", link, None, set()))
            else:
                if floors_core.same((link.base or {}).get("shape_w"), want["shape_w"]):
                    want["shape_w"] = list(link.base["shape_w"])        # (the same outline, written another way)
                mode, todo = _three_way(out, doc, link, want, {"geometry": ("shape_w", want["shape_w"]),
                                                               "type": ("key", want["key"])}, kind, rooms)
                rows.append((mode, link, want, todo))
        for source in sorted(wants):
            if source not in seen and (only is None if whole else _in_scope(only, source)):
                rows.append(("new", None, wants[source], set()))
        return rows

    wants = {}
    if only is None:
        for part in slabs_of(regular, topo):
            wants[part.source] = {"source": part.source, "key": profile.slab, "rooms": list(part.rooms),
                                  "shape_w": _pack_w(regular, part.outline, part.holes)}
    out.slabs = lying("slab", [k for k in concept.links if k.kind == "slab"], wants, True)
    wants = {}
    for floor in floors_of(regular, topo)[0]:
        wants[floor.source] = {"source": floor.source, "key": floor.finish, "rooms": [floor.room],
                               "shape_w": _pack_w(regular, floor.outline)}
    out.floors = lying("floor", [k for k in concept.links if k.kind == "floor"], wants, False)

    # ---- composition axes (the whole plan's: not made for a part of it)
    if with_axes and only is None:
        wants = {}
        for axis in axes_core.axes(regular, topo):
            p, q = axis.ends()
            wants[axis.source] = {"source": axis.source, "numbered": axis.orient == "v",
                                  "ends": [round(float(v), 6) for v in (*_point(regular, *p, level)[:2],
                                                                        *_point(regular, *q, level)[:2])]}
        seen = set()
        for link in [k for k in concept.links if k.kind == "axis"]:
            want = wants.get(link.source)
            state, what = out.state_of(doc, link)
            if want is not None:
                seen.add(link.source)
            if state == "deleted":
                out.axes.append(("frozen" if want is not None else "drop", link, want, set()))
            elif state in ("locked", "independent", "manual"):
                out.axes.append(("frozen", link, want, set()))  # (an axis moved by hand is the architect's)
            elif want is None:
                out.axes.append(("remove", link, None, set()))
            elif _near(want["ends"], (link.base or {}).get("ends")):
                out.axes.append(("keep", link, want, set()))
            else:
                out.axes.append(("update", link, want, {"geometry"}))
        for source in wants:
            if source not in seen:
                out.axes.append(("new", None, wants[source], set()))
    else:
        out.axes = [("frozen", k, None, set()) for k in concept.links if k.kind == "axis"]
    out.issues = validate.ordered(out.issues)
    return out


# ---------------------------------------------------------------- doing it

def _reset_axis(ifc, guid, start, end):
    """A wall brought to the axis start -> end (the same way it runs), its ends square and let go of their joints
    — to be joined again where it is now. Raises EditRefused before anything is changed when a door or window in
    it would be left outside."""
    from ..ifc.edit import EditRefused
    s, e, _t = ifc.wall_axis(guid)
    d, want = horizontal_dir(s, e), horizontal_dir(start, end)
    if d is None or want is None or float(np.dot(d[:2], want[:2])) < 0.999:
        raise EditRefused("turned")
    at_start = float((s - start)[:2].dot(d[:2]))
    at_end = float((end - e)[:2].dot(d[:2]))
    if abs(at_start) > 1e-9 or abs(at_end) > 1e-9:
        ifc.resize_wall(guid, at_start=at_start, at_end=at_end)
    for rel, through, through_end, _butt, butt_end in ifc.wall_joints(guid):
        if (through_end if through == guid else butt_end) != "path":
            ifc.file.remove(rel)
    s, _e, _t = ifc.wall_axis(guid)
    move = np.asarray(start, dtype=float) - s
    if float(np.linalg.norm(move[:2])) > 1e-9:
        m = np.eye(4)
        m[:2, 3] = move[:2]
        ifc.transform(guid, m)
    ifc.set_wall_cuts(guid, start=180.0, end=0.0)


def _meeting(point, direction, known, thickness):
    """core.walls.find_joint for the walls of a generation — with a third wall at a corner already made (0.663):
    where a wall's end comes to the end of two walls joined there, one of them already runs through the corner (it
    was made longer, to the other's far face); the third stops on that one's face, as at a T, instead of making
    the corner again with it — which pulled its end back and left a notch in the corner, on the side of the
    thicker wall. Tells them apart by the axes alone: the wall that runs through has its axis past the crossing."""
    found = find_joint(point, direction, known, thickness)
    if found is None or found[1] == "mid":
        return found
    p = np.asarray(point, dtype=float)
    for guid, s, e, t_wall in known:
        s, e = np.asarray(s, dtype=float), np.asarray(e, dtype=float)
        d = horizontal_dir(s, e)
        if abs(s[2] - p[2]) > 1e-4 or d is None or not can_join(direction, d):
            continue
        c = axis_crossing(p, direction, s, d)
        if c is None:
            continue
        sin = abs(float(direction[0] * d[1] - direction[1] * d[0]))
        if float(np.linalg.norm((c - p)[:2])) > max(t_wall, thickness) / 2.0 / sin + 1e-4:
            continue
        along, length = float((c - s)[:2].dot(d[:2])), float(np.linalg.norm((e - s)[:2]))
        if 1e-3 < along < length - 1e-3:
            return guid, "mid", d, t_wall
    return found


def _in_line(point, inward, known, reach=1.0):
    """(0.663) Where a wall's end has to stop short of `point` because a wall in line with it — coming from the
    other side — already goes past there (it was made longer to fill the corner the two share with the walls
    across): that wall's own end, or None. inward: from the end into the wall's own length. Without this the two
    stood one over the other in the corner."""
    p = np.asarray(point, dtype=float)
    for _guid, s, e, _t in known:
        s, e = np.asarray(s, dtype=float), np.asarray(e, dtype=float)
        d = horizontal_dir(s, e)
        if d is None or abs(s[2] - p[2]) > 1e-4 or abs(float(inward[0] * d[1] - inward[1] * d[0])) > 1e-6:
            continue                                    # another level, or not along the same way
        w = (p - s)[:2]
        if abs(float(w[0] * d[1] - w[1] * d[0])) > 1e-4:
            continue                                    # beside it, not in line
        ahead = sorted((float((tip - p)[:2].dot(inward[:2])), k) for k, tip in enumerate((s, e)))
        (far, _k0), (near, k1) = ahead                  # how far each of its ends is into this wall's side
        if far < -1e-4 and 1e-4 < near <= reach:
            return (s, e)[k1].copy()
    return None


def _join_end(ifc, guid, my_end, known, changed):
    """An existing wall's end joined to the wall it ends on (a corner, a T) as a new wall's is (bim._make_wall):
    the other runs through, this one stops at its face. True when joined."""
    s, e, thickness = ifc.wall_axis(guid)
    d = horizontal_dir(s, e)
    others = [k for k in known if k[0] != guid]
    stop = _in_line(s if my_end == "start" else e, d if my_end == "start" else -d, others)
    if stop is not None:                                # (0.663) a wall in line already fills the corner
        ifc.set_wall_end(guid, my_end, stop, 180.0 if my_end == "start" else 0.0)
        return True
    found = _meeting(s if my_end == "start" else e, d, others, thickness)
    if found is None or not can_join(d, found[2]):
        return False
    other, where = found[0], found[1]
    other_end = "path" if where == "mid" else where
    os_, oe, other_thickness = ifc.wall_axis(other)
    result = joint((os_, oe), other_thickness, other_end, (s, e), thickness, my_end)
    if result is None:
        return False
    ifc.set_wall_end(guid, my_end, *result["butt"])
    if result["through"] is not None:
        ifc.set_wall_end(other, other_end, *result["through"])
        if other not in changed:
            changed.append(other)
    ifc.connect_walls(other, other_end, guid, my_end)
    return True


def _free_regions(ifc, storey):
    """The enclosed regions between a storey's walls, columns and room separators — every room's at once."""
    return rooms_core.regions(ifc.storey_obstacles(storey, separators=True))


def _taken(ifc, wall, frame, s, width, but=None):
    """Whether the stretch s … s + width of a wall (along it, in its frame) runs into a door or window already in
    it — one put there by hand, most likely. but: the opening being moved itself."""
    for guid in _hosted(ifc, wall):
        if guid == but:
            continue
        try:
            _wall, at, other = ifc.filling_place(guid)
        except Exception:                               # noqa: BLE001 (not a door or window in a straight wall)
            continue
        middle = float(frame.to_local(np.array((at[0], at[1], frame.z0)))[0])
        if middle - other / 2.0 < s + width - TOL and middle + other / 2.0 > s + TOL:
            return True
    return False


def _retype_window(ifc, guid, st, spec, s, language):
    """A window brought to another type, its sill that type's, its left edge at `s`: by the steps that fit in the
    wall at each one (the type is changed with the left edge and the sill it has; a larger one would not fit
    where a smaller did). Raises EditRefused before anything is changed when it cannot be as asked."""
    from ..ifc.edit import EditRefused
    frame = st["frame"]
    if not fits(frame, spec.width, spec.height, spec.sill):
        raise EditRefused("no_room")
    if spec.width > st["width"] + 1e-9:
        ifc.move_filling(guid, s=s)
    if spec.height > st["height"] + 1e-9:
        ifc.move_filling(guid, sill=spec.sill)
    ifc.set_filling_type(guid, spec, language)
    ifc.move_filling(guid, s=s, sill=spec.sill)


def _stamp(ifc, guid, source, revision):
    """Where a generated element came from, written in it (it goes with the IFC to any other program)."""
    for prop, value in (("Origem", source), ("Regra", RULE), ("Algoritmo", spatial.ALGO), ("Revisao", int(revision))):
        ifc.set_property(guid, PSET, prop, value)


def generate(doc, only=None, with_axes=True, label=None):
    """BIM generated (or generated again) from the document's Concept, in one undo step. Returns the report:
    {"ok", "issues" (validate.Issue), "walls" / "doors" / "separators" / "spaces" / "axes": {"created",
    "updated", "removed", "kept": [ids]}, "refused": [(kind, id, why)], "created" / "changed" / "removed": [ids]}.
    With issues that block (ok False) nothing is touched."""
    from ..core import outline_loops
    from ..ifc.edit import PARAM_PSET, EditRefused
    from . import bim, commands
    todo = plan(doc, only, with_axes)
    report = {"ok": not todo.blocked, "issues": todo.issues, "refused": [], "created": [], "changed": [],
              "removed": [], "revision": doc.concept.revision}
    for kind in KINDS:
        report[kind] = {"created": [], "updated": [], "removed": [], "kept": []}
    if todo.blocked:
        return report
    if todo.nothing_to_do():                            # (the model is as the Concept asks: no step to undo)
        for kind in KINDS:
            report[kind]["kept"] = [x[1].guid for x in getattr(todo, kind) if x[1] is not None]
        return report
    concept, storey, level = doc.concept, todo.storey, todo.level
    language, revision = lang(), todo.revision
    label = label or t("cmd.concept_generate")
    height = float(concept.profile.wall_height)
    known = [k for k in bim.wall_axes(doc)]
    wall_guid = {}                                      # index in todo.walls -> the wall's GlobalId
    made = {kind: {} for kind in ELEMENTS}              # index in the plan's list -> GlobalId
    cmd = IfcCommand(label, None)

    def ends_of(run):
        a, b = run.ends()
        return _point(concept, *a, level), _point(concept, *b, level)

    def refresh(guid, ifc):
        for k, item in enumerate(known):
            if item[0] == guid:
                known[k] = (guid,) + tuple(ifc.wall_axis(guid))
                return
        known.append((guid,) + tuple(ifc.wall_axis(guid)))

    def release(ifc, wall, index):
        """(0.663) The generated doors and windows of a wall that the Concept is moving anyway, or that belong to
        another wall now (not those moved by hand), taken out of it, to be made again where they go once the walls
        are in place — so that a wall made shorter is not held back by a window whose room went elsewhere. True
        when any was taken out."""
        hosted, freed = set(_hosted(ifc, wall)), False
        for kind in ("doors", "windows"):
            rows = getattr(todo, kind)
            for i, (mode, link, want, what) in enumerate(rows):
                if mode in ("update", "keep") and want is not None and link.guid in hosted \
                        and ("geometry" in what or todo.host.get(want["seg"]) != index) \
                        and "geometry" not in todo.manual.get(link.guid, ()):
                    ifc.remove([link.guid])
                    report[kind]["removed"].append(link.guid)
                    rows[i] = ("new", None, want, set())
                    freed = True
        return freed

    def action(ifc):
        # 1. what is no longer in the Concept, and was not touched by hand, goes
        gone = [x[1].guid for kind in ("doors", "windows", "walls", "separators", "spaces", "slabs", "floors")
                for x in getattr(todo, kind)
                if x[0] == "remove" or (x[0] == "update" and kind == "separators")]
        gone = [g for g in gone if ifc.by_guid(g) is not None]
        if gone:
            ifc.remove(gone)
            known[:] = [k for k in known if k[0] not in gone]
        # 2. the walls the Concept moved, in place: to their new axis, their joints let go
        reset = []
        for index, (mode, link, run, what) in enumerate(todo.walls):
            if link is not None and mode in ("update", "keep", "frozen", "orphan") and ifc.by_guid(link.guid) is not None:
                wall_guid[index] = link.guid
            if mode != "update":
                continue
            guid = link.guid
            try:
                if "type" in what:
                    ifc.set_element_type(guid, wall_spec(run.wall_type), language)
                if "height" in what:
                    ifc.resize_wall(guid, height=height, detach=False)
                if "geometry" in what:
                    try:
                        _reset_axis(ifc, guid, *ends_of(run))
                    except EditRefused:                 # (0.663) a door or window would be left outside it:
                        if not release(ifc, guid, index):   # those the Concept moves anyway are made again after
                            raise
                        _reset_axis(ifc, guid, *ends_of(run))
                    reset.append(index)
            except EditRefused as exc:                  # (left as it is, to be tried again: its link is not touched)
                report["refused"].append(("wall", guid, exc.code))
                todo.walls[index] = ("refused", link, run, set())
                continue
            refresh(guid, ifc)
            cmd.changed.append(guid)
            report["walls"]["updated"].append(guid)
        # 3. the new walls, those the others meet first (topology.wall_runs' order)
        prefix = t("elem.wall")
        loose = []                                      # (guid, end) of the new walls' ends that met nothing
        for index, (mode, _link, run, _what) in enumerate(todo.walls):
            if mode != "new":
                continue
            start, end = ends_of(run)
            direction = horizontal_dir(start, end)
            spec = wall_spec(run.wall_type)
            # (0.663) where a wall in line already fills the corner this one stops at its end, joined to nothing;
            # where one already runs through the corner this one meets its face (_meeting)
            stop_s, stop_e = _in_line(start, direction, known), _in_line(end, -direction, known)
            ahead = float(((stop_e if stop_e is not None else end)
                           - (stop_s if stop_s is not None else start))[:2].dot(direction[:2]))
            if ahead < 0.05:                            # (nothing would be left of it: made as the boundary runs)
                stop_s = stop_e = None
            start = stop_s if stop_s is not None else start
            end = stop_e if stop_e is not None else end
            sj = None if stop_s is not None else _meeting(start, direction, known, spec.thickness)
            ej = None if stop_e is not None else _meeting(end, direction, known, spec.thickness)
            guid = bim._make_wall(ifc, start, end, spec, height, None, None, sj and sj[:3], ej and ej[:3], storey,
                                  language, prefix, cmd.changed)
            for k, item in enumerate(known):            # (the walls it joined were trimmed / extended)
                if item[0] in cmd.changed:
                    known[k] = (item[0],) + tuple(ifc.wall_axis(item[0]))
            known.append((guid,) + tuple(ifc.wall_axis(guid)))
            wall_guid[index] = made["walls"][index] = guid
            _stamp(ifc, guid, run.source, revision)
            report["walls"]["created"].append(guid)
            loose += [(guid, where) for where, joint_, stop in (("start", sj, stop_s), ("end", ej, stop_e))
                      if joint_ is None and stop is None]
        # (0.663) an end that met no wall when it was made, and now stands on one made after it (the longer wall
        # ending on the side of a shorter one): it stops at that wall's face, as if made after it
        for guid, where in loose:
            if any(where == (j[2] if j[1] == guid else j[4]) for j in ifc.wall_joints(guid)):
                continue                                # (a wall made after it joined that end already)
            if _join_end(ifc, guid, where, known, cmd.changed):
                refresh(guid, ifc)
        # 4. the moved walls joined again where they are now; those joined to them follow
        for index in reset:
            guid = todo.walls[index][1].guid
            for end in ("start", "end"):
                if any(end == (j[2] if j[1] == guid else j[4]) for j in ifc.wall_joints(guid)):
                    continue                            # (0.663) a new wall made the joint at that end already
                _join_end(ifc, guid, end, known, cmd.changed)
            refresh(guid, ifc)
        updated = [todo.walls[i][1].guid for i in range(len(todo.walls)) if todo.walls[i][0] == "update"]
        if updated:
            before = {k[0]: tuple(map(tuple, k[1:3])) for k in known}
            ifc.rejoin(updated)
            for item in list(known):
                now = tuple(ifc.wall_axis(item[0]))
                if tuple(map(tuple, now[:2])) != before[item[0]]:
                    refresh(item[0], ifc)
                    if item[0] not in cmd.changed:
                        cmd.changed.append(item[0])
        # 4b. (0.663) every generated wall's ends where the one rule of the corners puts them (topology.wall_ends),
        # whatever the order the walls were made and joined in: none over another, no corner left open — and the
        # floors, drawn by the same rule, against their faces. A wall moved by hand is the architect's.
        for index, (mode, _link, run, _what) in enumerate(todo.walls):
            guid = wall_guid.get(index)
            if guid is None or run is None or mode not in ("new", "update", "keep") \
                    or run.source not in todo.ends or "geometry" in todo.manual.get(guid, ()):
                continue
            lo, hi = todo.ends[run.source]
            a, b = ((run.c, lo), (run.c, hi)) if run.orient == "v" else ((lo, run.c), (hi, run.c))
            a, b = _point(concept, *a, level), _point(concept, *b, level)
            s, e, _t = ifc.wall_axis(guid)
            if float((e - s)[:2].dot((b - a)[:2])) < 0.0:
                a, b = b, a
            moved = False
            for end, now, want, cut in (("start", s, a, 180.0), ("end", e, b, 0.0)):
                if float(np.linalg.norm((now - want)[:2])) > 1e-4:
                    try:
                        ifc.set_wall_end(guid, end, want, cut)
                        moved = True
                    except EditRefused:                 # (a door or window put there by hand would be left out)
                        pass
            if moved:
                refresh(guid, ifc)
                if mode != "new" and guid not in cmd.changed:
                    cmd.changed.append(guid)
        # 5. room separators
        for index, (mode, link, want, _what) in enumerate(todo.separators):
            if mode not in ("new", "update"):
                continue
            e = want["ends"]
            name = "{} {}".format(t("elem.separator"), ifc.count("IfcVirtualElement") + 1)
            guid = ifc.add_separator((e[0], e[1]), (e[2], e[3]), name, storey).GlobalId
            made["separators"][index] = guid
            _stamp(ifc, guid, want["source"], revision)
            report["separators"]["created" if mode == "new" else "updated"].append(guid)
        # 6. doors
        for index, (mode, link, want, what) in enumerate(todo.doors):
            if mode not in ("new", "update"):
                continue
            host = wall_guid.get(todo.host.get(want["seg"]))
            spec = opening_spec(want["key"])
            point = np.array((want["at_w"][0], want["at_w"][1], level))
            if mode == "update":
                try:
                    st = ifc.filling_state(link.guid)
                    if "type" in what:
                        ifc.set_filling_type(link.guid, spec, language)
                    if "geometry" in what and st["wall"] == host:
                        frame = st["frame"]
                        ifc.move_filling(link.guid, s=clamp_s(frame, frame.to_local(point)[0] - spec.width / 2.0,
                                                              spec.width))
                    elif "geometry" in what:            # on another wall now: this one goes, a new one is made
                        ifc.remove([link.guid])
                        report["doors"]["removed"].append(link.guid)
                        mode = "new"
                    if mode == "update" and "swing" in what:    # (0.665) turned where it stands: the same door
                        _turn_door(ifc, link.guid, want, level, language)
                except (EditRefused, ValueError) as exc:
                    report["refused"].append(("door", link.guid, getattr(exc, "code", str(exc))))
                    todo.doors[index] = ("refused", link, want, set())
                    continue
                if mode == "update":
                    cmd.changed += [g for g in (link.guid, st["wall"]) if g not in cmd.changed]
                    report["doors"]["updated"].append(link.guid)
                    continue
            if host is None or ifc.by_guid(host) is None:
                report["refused"].append(("door", want["source"], "no_wall"))
                todo.doors[index] = ("skip", link, want, set())
                continue
            frame = ifc.element_frame(host)
            if not fits(frame, spec.width, spec.height, spec.sill):
                report["refused"].append(("door", want["source"], "no_room"))
                todo.doors[index] = ("skip", link, want, set())
                continue
            s = clamp_s(frame, frame.to_local(point)[0] - spec.width / 2.0, spec.width)
            name = "{} {}".format(t("elem.door"), ifc.count("IfcDoor") + 1)
            guid = ifc.add_opening(host, spec, frame, s, _door_side(frame, want, level), name, language).GlobalId
            _turn_door(ifc, guid, want, level, language, side=False)        # (0.665: its hinges where they go)
            made["doors"][index] = guid
            if host not in cmd.changed:
                cmd.changed.append(host)
            _stamp(ifc, guid, want["source"], revision)
            report["doors"]["created"].append(guid)
            todo.doors[index] = ("new", None, want, set())
        # 6b. (0.662) windows, their outer side (the sill's) to the outside
        for index, (mode, link, want, what) in enumerate(todo.windows):
            if mode not in ("new", "update"):
                continue
            host = wall_guid.get(todo.host.get(want["seg"]))
            spec = opening_spec(want["key"])
            point = np.array((want["at_w"][0], want["at_w"][1], level))
            if mode == "update":
                try:
                    st = ifc.filling_state(link.guid)
                    frame = st["frame"]
                    by_hand = "geometry" in todo.manual.get(link.guid, ())
                    if st["wall"] != host and "geometry" in what:   # on another wall now: this one goes, a new one
                        ifc.remove([link.guid])
                        report["windows"]["removed"].append(link.guid)
                        mode = "new"
                    else:
                        width = spec.width if "type" in what else st["width"]
                        middle = st["s"] + st["width"] / 2.0 if by_hand else frame.to_local(point)[0]
                        s = clamp_s(frame, middle - width / 2.0, width)
                        if _taken(ifc, st["wall"], frame, s, width, link.guid):
                            raise EditRefused("occupied")
                        if "type" in what:
                            _retype_window(ifc, link.guid, st, spec, s, language)
                        else:
                            ifc.move_filling(link.guid, s=s)
                except (EditRefused, ValueError) as exc:
                    report["refused"].append(("window", link.guid, getattr(exc, "code", str(exc))))
                    todo.windows[index] = ("refused", link, want, set())
                    continue
                if mode == "update":
                    cmd.changed += [g for g in (link.guid, st["wall"]) if g not in cmd.changed]
                    report["windows"]["updated"].append(link.guid)
                    continue
            if host is None or ifc.by_guid(host) is None:
                report["refused"].append(("window", want["source"], "no_wall"))
                todo.windows[index] = ("skip", link, want, set())
                continue
            frame = ifc.element_frame(host)
            s = clamp_s(frame, frame.to_local(point)[0] - spec.width / 2.0, spec.width)
            why = "no_room" if not fits(frame, spec.width, spec.height, spec.sill) else (
                "occupied" if _taken(ifc, host, frame, s, spec.width) else "")
            if why:
                report["refused"].append(("window", want["source"], why))
                todo.windows[index] = ("skip", link, want, set())
                continue
            inside = frame.to_local(np.array((want["inside_w"][0], want["inside_w"][1], level)))[1]
            side = -1 if inside > (frame.y0 + frame.y1) / 2.0 else 1     # the face away from the room
            name = "{} {}".format(t("elem.window"), ifc.count("IfcWindow") + 1)
            guid = ifc.add_opening(host, spec, frame, s, side, name, language).GlobalId
            made["windows"][index] = guid
            if host not in cmd.changed:
                cmd.changed.append(host)
            _stamp(ifc, guid, want["source"], revision)
            report["windows"]["created"].append(guid)
            todo.windows[index] = ("new", None, want, set())
        # 7. rooms, each from a point inside it, between the walls now there
        number, free = None, None
        needs = {n.uid: n for n in ifc.room_program()} if hasattr(ifc, "room_program") else {}
        for index, (mode, link, want, what) in enumerate(todo.spaces):
            if mode == "update":
                if "seed" in what:
                    ifc.set_property(link.guid, PARAM_PSET, "SalaX", float(want["seed_w"][0]))
                    ifc.set_property(link.guid, PARAM_PSET, "SalaY", float(want["seed_w"][1]))
                    ifc.update_space(link.guid)
                if "name" in what:
                    ifc.set_space_data(link.guid, name=want["name_w"])
                if link.guid not in cmd.changed:
                    cmd.changed.append(link.guid)
                report["spaces"]["updated"].append(link.guid)
            if mode != "new":
                continue
            if number is None:                          # (the walls joined once for all the rooms, not once for each)
                number = int(ifc.next_space_number(storey))
                free = _free_regions(ifc, storey)
            seed = tuple(want["seed_w"])
            region = rooms_core.region_at(free, seed)
            space = ifc.add_space(storey, seed, want["name_w"], number, language, polygon=region) \
                if region is not None else None
            if space is None:                           # (not closed in: an open side with nothing said of it)
                report["refused"].append(("space", want["source"], "not_enclosed"))
                todo.spaces[index] = ("skip", None, want, set())
                continue
            number += 1
            guid = space.GlobalId
            need = needs.get(want["need"]) if want["need"] else None
            if need is not None:
                ifc.set_room_need(guid, need)
                ifc.set_space_data(guid, name=want["name_w"])
            elif want["use"]:
                from . import program_rules
                use = program_rules.verifier_use(want["use"])
                if use:
                    ifc.set_space_use(guid, use)
            made["spaces"][index] = guid
            _stamp(ifc, guid, want["source"], revision)
            report["spaces"]["created"].append(guid)
        # 8. (0.663) the floor slab: its top at the storey's level, its edge the outer faces of the outside walls
        for index, (mode, link, want, what) in enumerate(todo.slabs):
            if mode not in ("new", "update"):
                continue
            spec = slab_spec(want["key"])
            outline, holes = floors_core.unpack(want["shape_w"])
            if mode == "update":
                try:
                    if "geometry" in what:
                        ifc.set_slab_outline(link.guid, outline, holes=holes)
                    if "type" in what:
                        ifc.set_element_type(link.guid, spec, language)
                except EditRefused as exc:              # (left as it is, to be tried again: its link is not touched)
                    report["refused"].append(("slab", link.guid, exc.code))
                    todo.slabs[index] = ("refused", link, want, set())
                    continue
                if link.guid not in cmd.changed:
                    cmd.changed.append(link.guid)
                report["slabs"]["updated"].append(link.guid)
                continue
            name = "{} {}".format(t("elem.slab"), ifc.count("IfcSlab") + 1)
            guid = ifc.add_slab_outline(spec, outline, level - float(spec.thickness), name, language, storey=storey,
                                        holes=holes).GlobalId
            made["slabs"][index] = guid
            _stamp(ifc, guid, want["source"], revision)
            report["slabs"]["created"].append(guid)
        # 9. (0.663) each room's floor finish, laid on the level between the faces of its walls
        for index, (mode, link, want, what) in enumerate(todo.floors):
            if mode not in ("new", "update"):
                continue
            outline, _holes = floors_core.unpack(want["shape_w"])
            if mode == "update":
                try:
                    if "type" in what:
                        ifc.set_flooring(link.guid, want["key"], language)
                    if "geometry" in what:
                        ifc.set_covering_outline(link.guid, outline_loops.plain([outline]))
                except EditRefused as exc:
                    report["refused"].append(("floor", link.guid, exc.code))
                    todo.floors[index] = ("refused", link, want, set())
                    continue
                if link.guid not in cmd.changed:
                    cmd.changed.append(link.guid)
                report["floors"]["updated"].append(link.guid)
                continue
            name = "{} {}".format(t("elem.flooring"), bim._coverings(ifc, "FLOORING") + 1)
            try:
                guid = ifc.add_flooring(outline, level, name, want["key"], (), language, storey=storey).GlobalId
            except EditRefused as exc:
                report["refused"].append(("floor", want["source"], exc.code))
                todo.floors[index] = ("skip", None, want, set())
                continue
            made["floors"][index] = guid
            _stamp(ifc, guid, want["source"], revision)
            report["floors"]["created"].append(guid)
        # what was made here is new, not changed: only the elements that were there before follow as changed
        todo.touched = set(cmd.changed)
        new = {g for kind in made.values() for g in kind.values()}
        cmd.changed[:] = [g for g in cmd.changed if g not in new]
        return report

    cmd.action = action

    def after(_result):
        return data.to_dict(_linked(doc, todo, made, wall_guid, report))

    grids = None
    if any(x[0] in ("new", "update", "remove") for x in todo.axes):
        grids = _grids(doc, todo, report)
    with commands.transaction(doc, label):
        doc.execute(concept_doc.ConceptChange(label, data.to_dict(doc.concept), after, cmd))
        if grids is not None:
            bim.set_grid(doc, grids, label)
    for kind in ELEMENTS:
        report[kind]["removed"] += [x[1].guid for x in getattr(todo, kind) if x[0] == "remove"]
        report[kind]["kept"] = [x[1].guid for x in getattr(todo, kind)
                                if x[0] in ("keep", "frozen", "orphan") and x[1] is not None]
        report["created"] += report[kind]["created"]
        report["changed"] += report[kind]["updated"]
        report["removed"] += report[kind]["removed"]
    report["created"] += report["axes"]["created"]
    report["removed"] += report["axes"]["removed"]
    report["revision"] = doc.concept.revision
    return report


def _grids(doc, todo, report):
    """The document's grid with the plan's axes put in it and taken out: the new [GridAxis]. The axes made are
    written in the plan (their uid is their id)."""
    from . import bim
    leaving = {x[1].guid for x in todo.axes if x[0] in ("remove", "update")}
    grids = [a for a in doc.grids if a.uid not in leaving]
    report["axes"]["removed"] += sorted(x[1].guid for x in todo.axes if x[0] == "remove")
    for index, (mode, link, want, what) in enumerate(todo.axes):
        if mode not in ("new", "update"):
            continue
        e = want["ends"]
        axis = GridAxis(bim.next_grid_tag(grids, want["numbered"]), (e[0], e[1]), (e[2], e[3]))
        if mode == "update":
            old = next((a for a in doc.grids if a.uid == link.guid), None)
            if old is not None:
                axis.tag, axis.uid = old.tag, old.uid   # (the same axis, moved: its tag and what is tied to it)
        grids.append(axis)
        todo.axes[index] = (mode, link, dict(want, uid=axis.uid), what)
        report["axes"]["created" if mode == "new" else "updated"].append(axis.uid)
    return grids


def _linked(doc, todo, made, wall_guid, report):
    """The Concept after a generation: its links as they are now — the new elements', the kept ones' with what
    was generated this time (what the model changed by hand keeps what it was generated as, so that it goes on
    being seen as changed)."""
    ifc = doc.ifc
    concept = data.copy(doc.concept)
    concept.revision = todo.revision
    concept.storey = todo.storey
    links = []

    def link(kind, guid, source, base):
        return Link(guid=guid, kind=kind, source=source, rule=RULE, algo=spatial.ALGO, revision=todo.revision,
                    state="associative", base=base)

    def merged(old, wanted, now, groups):
        """An element kept: each property the model had not changed (before this generation) takes what is wanted
        and what is there now; the ones it had changed keep what they were generated as."""
        changed = todo.manual.get(old.guid, set())
        base = dict(old.base or {})
        for prop, keys in groups.items():
            if prop in changed:
                continue
            for key in keys:
                if key in wanted:
                    base[key] = wanted[key]
                elif key in now:
                    base[key] = now[key]
        old.base = base
        old.state = "manual" if changed else "associative"
        return old

    for index, (mode, old, run, _what) in enumerate(todo.walls):
        if mode in ("remove", "drop"):
            continue
        if mode == "new":
            guid = made["walls"].get(index)
            if guid is None:
                continue
            a, b = run.ends()
            wanted = {"run": [round(float(v), 6) for v in (*_point(concept, *a, todo.level)[:2],
                                                           *_point(concept, *b, todo.level)[:2])],
                      "key": run.wall_type, "height_w": float(concept.profile.wall_height)}
            links.append(link("wall", guid, run.source, dict(wanted, **_wall_now(ifc, guid))))
            continue
        if run is not None and mode in ("update", "keep"):
            a, b = run.ends()
            wanted = {"run": [round(float(v), 6) for v in (*_point(concept, *a, todo.level)[:2],
                                                           *_point(concept, *b, todo.level)[:2])],
                      "key": run.wall_type, "height_w": float(concept.profile.wall_height)}
            old.source = run.source
            try:
                now = _wall_now(ifc, old.guid)
            except Exception:                           # noqa: BLE001
                now = {}
            old = merged(old, wanted, now, {"geometry": ("run", "axis"), "type": ("key", "type"),
                                            "height": ("height_w", "height")})
        links.append(old)
    for index, (mode, old, want, _what) in enumerate(todo.doors):
        if mode in ("remove", "drop", "skip"):
            continue
        if mode == "new":
            guid = made["doors"].get(index)
            if guid is not None:
                base = {"at_w": want["at_w"], "key": want["key"], "rooms": "|".join(want["rooms"]),
                        "swing_w": want["swing_w"]}
                links.append(link("door", guid, want["source"], dict(base, **_door_now(ifc, guid))))
            continue
        if want is not None and mode in ("update", "keep"):
            now = {}
            if mode == "update" or (old.base or {}).get("wall") in todo.touched:
                try:
                    now = _door_now(ifc, old.guid)
                except Exception:                       # noqa: BLE001
                    now = {}
            old = merged(old, {"at_w": want["at_w"], "key": want["key"], "swing_w": want["swing_w"]}, now,
                         {"geometry": ("at_w", "at", "wall"), "type": ("key", "type"),
                          "swing": ("swing_w", "swing")})
        links.append(old)
    for index, (mode, old, want, _what) in enumerate(todo.windows):
        if mode in ("remove", "drop", "skip"):
            continue
        if mode == "new":
            guid = made["windows"].get(index)
            if guid is not None:
                base = {"at_w": want["at_w"], "key": want["key"], "rooms": "|".join(want["rooms"])}
                links.append(link("window", guid, want["source"], dict(base, **_door_now(ifc, guid))))
            continue
        if want is not None and mode in ("update", "keep"):
            now = {}
            if mode == "update" or (old.base or {}).get("wall") in todo.touched:
                try:
                    now = _door_now(ifc, old.guid)
                except Exception:                       # noqa: BLE001
                    now = {}
            old = merged(old, {"at_w": want["at_w"], "key": want["key"]}, now,
                         {"geometry": ("at_w", "at", "wall"), "type": ("key", "type")})
        links.append(old)
    for index, (mode, old, want, _what) in enumerate(todo.separators):
        if mode in ("remove", "drop"):
            continue
        if mode in ("new", "update"):
            guid = made["separators"].get(index)
            if guid is not None:
                links.append(link("separator", guid, want["source"], {"ends": want["ends"]}))
            continue
        links.append(old)
    for index, (mode, old, want, _what) in enumerate(todo.spaces):
        if mode in ("remove", "drop", "skip"):
            continue
        if mode == "new":
            guid = made["spaces"].get(index)
            if guid is not None:
                info = ifc.space_info(guid) or {}
                base = {"name_w": want["name_w"], "seed_w": want["seed_w"], "area": round(float(info.get("area", 0.0)), 4)}
                links.append(link("space", guid, want["source"], dict(base, **_space_now(ifc, guid))))
            continue
        if want is not None and mode in ("update", "keep"):
            old = merged(old, {"name_w": want["name_w"], "seed_w": want["seed_w"]}, _space_now(ifc, old.guid),
                         {"name": ("name_w", "name"), "seed": ("seed_w",)})
            info = ifc.space_info(old.guid) or {}
            old.base["area"] = round(float(info.get("area", old.base.get("area", 0.0))), 4)
        links.append(old)
    for kind, one, read, groups in (                    # (0.663) the floor slab and the floor finishes
            ("slabs", "slab", _slab_now, {"geometry": ("shape_w", "shape"), "type": ("key", "type")}),
            ("floors", "floor", _floor_now, {"geometry": ("shape_w", "shape"), "type": ("key", "finish")})):
        for index, (mode, old, want, _what) in enumerate(getattr(todo, kind)):
            if mode in ("remove", "drop", "skip"):
                continue
            if mode == "new":
                guid = made[kind].get(index)
                if guid is not None:
                    base = {"shape_w": want["shape_w"], "key": want["key"], "rooms": "|".join(want["rooms"])}
                    links.append(link(one, guid, want["source"], dict(base, **read(ifc, guid))))
                continue
            if want is not None and mode in ("update", "keep"):
                now = {}
                if mode == "update":
                    try:
                        now = read(ifc, old.guid)
                    except Exception:                   # noqa: BLE001
                        now = {}
                old = merged(old, {"shape_w": want["shape_w"], "key": want["key"]}, now, groups)
                old.base["rooms"] = "|".join(want["rooms"])
            links.append(old)
    for mode, old, want, _what in todo.axes:
        if mode in ("remove", "drop"):
            continue
        if mode in ("new", "update") and want is not None and want.get("uid"):
            links.append(link("axis", want["uid"], want["source"], {"ends": want["ends"]}))
            continue
        links.append(old)
    concept.links = links
    return concept


# ---------------------------------------------------------------- what was generated, afterwards

def measured(doc, concept=None):
    """{room uid: the clear area (m²) of its room in the model}, for the rooms generated and still there."""
    concept = concept if concept is not None else doc.concept
    out = {}
    for link in concept.links:
        if link.kind == "space" and doc.ifc.by_guid(link.guid) is not None:
            info = doc.ifc.space_info(link.guid)
            if info is not None:
                out[link.source] = float(info["area"])
    return out


def set_state(doc, guids, state, label=None):
    """The architect's word on generated elements: "locked" (never touched by a generation), "independent" (no
    longer follows the Concept), "associative" (follows it again, as it is now: what it is in the model becomes
    what it was generated as). One undo step. How many were changed."""
    if state not in ("locked", "independent", "associative"):
        raise ValueError("state")
    wanted = set(guids)
    concept = concept_doc.draft(doc)
    count = 0
    for link in concept.links:
        if link.guid not in wanted or not _alive(doc, link):
            continue
        if state == "associative":
            link.state = "associative"
            link.base = dict(link.base or {}, **_now(doc, link))
        else:
            link.state = state
        count += 1
    if count:
        concept_doc.apply(doc, label or t("cmd.concept_link_state"), concept)
    return count


def forget(doc, guids, label=None):
    """Links forgotten: the elements (those still there) stay in the model as they are, on their own; what they
    came from is generated again next time. How many."""
    wanted = set(guids)
    concept = concept_doc.draft(doc)
    before = len(concept.links)
    concept.links = [k for k in concept.links if k.guid not in wanted]
    if len(concept.links) != before:
        concept_doc.apply(doc, label or t("cmd.concept_link_forget"), concept)
    return before - len(concept.links)


def _now(doc, link):
    try:
        if link.kind == "wall":
            return _wall_now(doc.ifc, link.guid)
        if link.kind in ("door", "window"):
            return _door_now(doc.ifc, link.guid)
        if link.kind == "space":
            return _space_now(doc.ifc, link.guid)
        if link.kind == "slab":
            return _slab_now(doc.ifc, link.guid)
        if link.kind == "floor":
            return _floor_now(doc.ifc, link.guid)
        if link.kind == "axis":
            axis = next(a for a in doc.grids if a.uid == link.guid)
            return {"ends": [float(v) for v in (*axis.start, *axis.end)]}
    except Exception:                                   # noqa: BLE001
        pass
    return {}


def adopt(doc, label=None):
    """The model read back into the Concept (one undo step; the model is not touched): a generated wall moved
    sideways moves the rooms' sides it stands on; its type changed becomes its boundaries' rule; a door moved
    along its wall, its relation's position; a room renamed, its compartment's name. What cannot be read back (a
    wall turned, or only made longer) is said and left as a change made by hand. Returns {"moved": [guid],
    "types": [guid], "doors": [guid], "names": [guid], "left": [(guid, why)], "issues": [Issue]}."""
    concept = concept_doc.draft(doc)
    frame = concept.frame
    report = {"moved": [], "types": [], "doors": [], "names": [], "left": [], "issues": []}
    boxes = {s.uid: list(s.rect) for s in concept.spaces.values() if s.rect}
    topo = topology.build({u: tuple(b) for u, b in boxes.items()})
    edge_of = {"E": 2, "W": 0, "N": 3, "S": 1}
    for link, state, what in states(doc, concept):
        if state != "manual":
            continue
        if link.kind == "wall":
            now = _wall_now(doc.ifc, link.guid)
            if "type" in what:
                key = _key_of_type(now["type"])
                if key is None:
                    report["left"].append((link.guid, "unknown_type"))
                else:
                    for seg_uid in link.source.split("+"):
                        rule = concept.boundaries.get(seg_uid) or data.BoundaryRule(kind="wall")
                        if rule.kind not in ("wall", "door"):
                            continue
                        seg = topo.segment(seg_uid)
                        if seg is not None and topology.kind_of(concept, seg)[0] == "door" \
                                and seg_uid not in concept.boundaries:
                            rule.kind = "door"
                        rule.wall_type = key
                        concept.boundaries[seg_uid] = rule
                    link.base = dict(link.base, key=key, type=now["type"])
                    report["types"].append(link.guid)
            if "height" in what:
                report["left"].append((link.guid, "height"))
            if "geometry" in what:
                was, axis = link.base.get("axis") or [], now["axis"]
                s, e = frame.from_plan(axis[:2]), frame.from_plan(axis[2:])
                ws, we = (frame.from_plan(was[:2]), frame.from_plan(was[2:])) if len(was) == 4 else (None, None)
                if ws is None:
                    report["left"].append((link.guid, "geometry"))
                    continue
                along = 1 if abs(ws[0] - we[0]) <= TOL else 0       # the axis it runs along (1: a line x = c)
                if abs(s[1 - along] - e[1 - along]) > TOL:
                    report["left"].append((link.guid, "turned"))
                    continue
                old_c, new_c = ws[1 - along], round((s[1 - along] + e[1 - along]) / 2.0, 6)
                if abs(new_c - old_c) <= TOL:
                    report["left"].append((link.guid, "length"))    # only its ends: nothing of the rooms to move
                    continue
                for seg_uid in link.source.split("+"):
                    key = seg_uid.split("#")[0]
                    parts = key.split("|")
                    if len(parts) == 2 and parts[1] in data.SIDES and parts[0] in boxes:
                        boxes[parts[0]][edge_of[parts[1]]] = new_c
                        continue
                    seg = topo.segment(seg_uid)
                    if seg is None:
                        continue
                    low_i, high_i = (2, 0) if seg.orient == "v" else (3, 1)
                    if seg.a in boxes:
                        boxes[seg.a][low_i] = new_c
                    if seg.b in boxes:
                        boxes[seg.b][high_i] = new_c
                report["moved"].append(link.guid)
        elif link.kind == "window":                     # (0.662) a window has no place of its own in the Concept:
            report["left"].append((link.guid, "window"))    # moved or changed by hand, it stays the architect's
        elif link.kind in ("slab", "floor"):            # (0.663) nor has the slab's edge or a room's floor: what
            report["left"].append((link.guid, link.kind))   # was changed by hand stays as it is
        elif link.kind == "space" and "name" in what:
            space = concept.spaces.get(link.source)
            if space is not None:
                space.name = _space_now(doc.ifc, link.guid)["name"]
                link.base = dict(link.base, name=space.name, name_w=space.name)
                report["names"].append(link.guid)
    for uid, box in boxes.items():
        if box[2] - box[0] < spatial.LEAST_SIZE or box[3] - box[1] < spatial.LEAST_SIZE:
            report["issues"].append(Issue("adopt_too_small", ERROR, "bim", [uid]))
        concept.spaces[uid].rect = [float(v) for v in box]
    new_topo = topology.build({u: tuple(b) for u, b in boxes.items()})
    for a, b, area, _dx, _dy in new_topo.overlaps:
        report["issues"].append(Issue("overlap", ERROR, "geometry", [a, b], found=round(area, 3), unit="m²"))
    if validate.blocking(report["issues"]):
        return report
    # the doors moved along their walls: where on the boundary they are now
    for link, state, what in states(doc, concept):
        if link.kind != "door" or state != "manual" or "geometry" not in what:
            continue
        rel = concept.relations.get(link.source)
        now = _door_now(doc.ifc, link.guid)
        if rel is None or now["wall"] != link.base.get("wall"):
            report["left"].append((link.guid, "rehosted"))
            continue
        at = frame.from_plan(now["at"])
        segs = [s for s in (new_topo.of(rel.pair()) if rel.b != EXTERIOR else
                            [s for s in new_topo.segments if not s.shared and rel.a in (s.a, s.b)])
                if abs((at[0] if s.orient == "v" else at[1]) - s.c) <= 0.5 and s.length > TOL]
        if not segs:
            report["left"].append((link.guid, "off_boundary"))
            continue
        seg = min(segs, key=lambda s: abs((at[0] if s.orient == "v" else at[1]) - s.c))
        along = at[1] if seg.orient == "v" else at[0]
        rel.position = round(min(1.0, max(0.0, (along - seg.lo) / seg.length)), 4)
        rel.seg = seg.uid                               # (0.664: and which of its walls, for the way in from outside)
        link.base = dict(link.base, at=now["at"], at_w=now["at"])
        report["doors"].append(link.guid)
    # (0.665) the doors turned by hand in the model — and those moved, which stay as they open there (where the
    # rules alone would now put the leaf against the other wall): which room they open into and where their
    # hinges are, kept in the relation only where it is not what the rules would do anyway
    rule = door_rule(concept)
    moved = set(report["doors"])
    for link, state, what in states(doc, concept):
        if link.kind != "door" or not (link.guid in moved or (state == "manual" and "swing" in what)):
            continue
        rel = concept.relations.get(link.source)
        seat = door_seat(concept, new_topo, rel) if rel is not None else None
        if seat is None or seat[3] is None:
            report["left"].append((link.guid, "off_boundary"))
            continue
        seg, _key, width, centre = seat
        try:
            opens, jamb = doc.ifc.door_swing_points(link.guid)
            now = _door_now(doc.ifc, link.guid)
        except Exception:                               # noqa: BLE001 (not in a wall any more)
            report["left"].append((link.guid, "rehosted"))
            continue
        opens = frame.from_plan(opens)
        rel.opens, rel.hinge = "", ""
        usual = doors_core.swing(concept, rel, seg, centre, width, rule)
        room = seg.b if (opens[0] if seg.orient == "v" else opens[1]) > seg.c else seg.a
        if room != usual.into:
            rel.opens = room
        if jamb is not None:
            jamb = frame.from_plan(jamb)
            side = doors_core.LO if (jamb[1] if seg.orient == "v" else jamb[0]) < centre else doors_core.HI
            if side != doors_core.swing(concept, rel, seg, centre, width, rule).hinge:
                rel.hinge = side
        base = dict(link.base, swing=now.get("swing"),
                    swing_w=doors_core.swing(concept, rel, seg, centre, width, rule).token())
        if _plain_type(now["type"]) == _plain_type(base.get("type")):    # (the same type, hinged on the other side)
            base["type"] = now["type"]
        link.base = base
        if link.guid not in report["doors"]:
            report["doors"].append(link.guid)
    # the walls that are now where the Concept says are as generated again
    level = _level(doc, storey_of(doc, concept))
    runs = {run.source: run for run in topology.wall_runs(concept, new_topo)}
    for link in concept.links:
        if link.kind != "wall" or link.guid not in report["moved"]:
            continue
        run = next((r for r in runs.values() if set(r.keys) & set(link.source.split("+"))), None)
        if run is None:
            continue
        a, b = run.ends()
        link.base = dict(link.base, run=[round(float(v), 6) for v in (*_point(concept, *a, level)[:2],
                                                                      *_point(concept, *b, level)[:2])],
                         **{k: v for k, v in _wall_now(doc.ifc, link.guid).items() if k == "axis"})
    if report["moved"]:                                 # (the walls joined to those moved stretched with them)
        for link in concept.links:
            if link.kind == "wall" and link.guid not in report["moved"] and _alive(doc, link) \
                    and link.state == "associative":
                run = next((r for r in runs.values() if set(r.keys) & set(link.source.split("+"))), None)
                if run is None:
                    continue
                now = _wall_now(doc.ifc, link.guid)
                a, b = run.ends()
                want = [*_point(concept, *a, level)[:2], *_point(concept, *b, level)[:2]]
                if _near(now["axis"], want, 0.5) and differs(doc, link) == {"geometry"}:
                    link.base = dict(link.base, run=[round(float(v), 6) for v in want], axis=now["axis"])
    concept_doc.apply(doc, label or t("cmd.concept_adopt"), concept)
    return report
