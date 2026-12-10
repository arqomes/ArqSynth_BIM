"""(0.661) The Concept's data model: a room here is a thing with an identity and an intent — the area wanted, its
least sizes, what it must be next to —, not a shape on the screen. Its sketch (the bubble as drawn) and its regular
geometry (the rectangle the engine proposes, the architect edits and the walls are made from) are kept apart, and
neither replaces the area wanted: intent and result can always be compared.

Everything is in the composition's own frame (Frame: an origin and an angle on the plan) in metres; with the usual
frame that is the plan itself.

to_dict / from_dict are the exchange format ("arqsynth-concept"): versioned, older versions migrated step by step,
and the keys this version does not know kept as they came (`extra`) so that reading and writing a newer file loses
nothing."""

import math
import uuid
from dataclasses import dataclass, field, fields

FORMAT = "arqsynth-concept"
VERSION = 1

SHAPES = ("rect", "ellipse", "free")
MODES = ("free", "dimensioned")
LOCKS = ("position", "width", "length", "area", "rotation")
ORIGINS = ("manual", "algorithm", "ai")
# what may be asked of a room as a must (an error when not met) rather than a wish (a warning)
MUSTS = ("min_area", "max_area", "min_width", "min_length", "facade", "inside_site")
# relation kinds: a door / opening between them; a shared boundary; near; kept apart; a route; one needs the other;
# one over the other (prepared: several storeys)
RELATION_KINDS = ("access", "adjacent", "near", "apart", "circulation", "depends", "vertical")
# boundary kinds made today…
BOUNDARY_MADE = ("wall", "door", "virtual")
# …and those kept in the data for later (asked for, not generated yet: validate says so)
BOUNDARY_LATER = ("opening", "glass", "furniture", "outdoor", "undefined")
BOUNDARY_KINDS = BOUNDARY_MADE + BOUNDARY_LATER
SIDES = ("N", "E", "S", "W")        # a rectangle's sides in its frame: +y, +x, -y, -x
LINK_KINDS = ("wall", "door", "window", "separator", "space", "axis", "slab", "floor")
COMPASS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")     # where a façade looks, clockwise from north
# a generated element: follows the Concept; follows it but was changed by hand; not to be touched; on its own
LINK_STATES = ("associative", "manual", "locked", "independent")
EXTERIOR = ""                       # the other end of a relation / boundary that is the outside


def new_uid():
    return uuid.uuid4().hex[:12]


def _num(value, default=0.0, least=None):
    try:
        out = float(value)
    except (TypeError, ValueError):
        return default
    if out != out or out in (float("inf"), float("-inf")):
        return default
    if least is not None and out < least:
        return default
    return out


def _known(cls):
    return {f.name for f in fields(cls)} - {"extra"}


def _rest(cls, data):
    """The keys of `data` this version's `cls` does not know (a newer file's): kept to be written back."""
    known = _known(cls)
    return {k: v for k, v in data.items() if k not in known}


@dataclass
class Space:
    uid: str = field(default_factory=new_uid)
    name: str = ""
    code: str = ""
    template: str = ""              # library key it was made from ("" none)
    use: str = ""                   # model/program_rules.USES key
    category: str = ""
    storey: str = ""                # a storey's GlobalId ("" the Concept's)
    zone: str = ""                  # a Zone's uid
    color: str = ""                 # "#rrggbb" ("" the zone's, else the use's)
    # --- the sketch: the bubble as drawn (its box: centre and size; a free shape's points)
    shape: str = "rect"
    x: float = 0.0
    y: float = 0.0
    w: float = 0.0
    h: float = 0.0
    rotation: float = 0.0           # degrees in the frame (prepared: the angular mode)
    outline: list = field(default_factory=list)     # [[x, y]…] of a free shape, kept as drawn
    # --- the regular geometry: [x0, y0, x1, y1] in the frame (None: not regularised yet)
    rect: list = None
    # --- the intent
    target_area: float = 0.0        # m² wanted (0: not said) — never overwritten by a result
    min_area: float = 0.0
    max_area: float = 0.0
    min_width: float = 0.0          # the shorter side at least
    min_length: float = 0.0         # the longer side at least
    ratio: float = 0.0              # longer / shorter side preferred (0: any)
    height: float = 0.0             # ceiling height (0: the profile's)
    occupancy: int = 0
    daylight: bool = False          # wants natural light: windows are generated for it (core/concept/windows)
    ventilation: bool = False
    window: str = ""                # (0.662) its windows' type key ("" the profile's)
    window_count: int = 0           # (0.662) how many windows (0: worked out from its area)
    # (0.664) its windows put by hand on the board: where each one is — [side of the room (SIDES), how far along
    # that side, 0…1 from its west / south end] —, in the order they are numbered. With window_manual the rules
    # place nothing in this room: these are its windows, each as near where it was put as its wall allows
    window_manual: bool = False
    window_places: list = field(default_factory=list)
    orientation: str = ""           # "N", "NE"… preferred ("" any): where its windows look first
    floor: str = ""                 # (0.663) its floor finish ("": the profile's; "none": no floor is made for it)
    facade: bool = False            # must touch the outside
    privacy: int = 0                # 0 public … 3 private
    accessible: bool = False
    priority: int = 0               # the higher, the less the engine moves it
    must: list = field(default_factory=list)        # MUSTS keys that are requirements, not wishes
    locks: list = field(default_factory=list)       # LOCKS keys
    locked: bool = False            # the whole room
    approved: bool = False
    exterior: bool = False          # an outdoor space (a patio): no walls of its own
    origin: str = "manual"
    need: str = ""                  # the programme line's uid (model/room_program.Need) it answers
    show: list = field(default_factory=list)        # what its label hides ("area", "code"…)
    # (0.683) its furniture study (model/concept_furnish): the pieces of its use's equipment programme and the
    # spaces they are used from, as schematic outlines in metres from its corner, what has no place, and what the
    # study was made for (`sign`) — a room resized since has it out of date. {} none
    furnish: dict = field(default_factory=dict)
    # (0.700) its finishes as the architect chose them before the BIM (model/concept_finish): {"profile": the
    # AutoFinishing profile's key, "floor": a finish of its own over the profile's ("" the profile's), "accent": an
    # accent wall's finish, "accent_side": the side of its rectangle (SIDES) that wall is on}. {} none
    finish: dict = field(default_factory=dict)
    extra: dict = field(default_factory=dict)

    # the sketch -------------------------------------------------------------
    def sketch_box(self):
        return (self.x - self.w / 2.0, self.y - self.h / 2.0, self.x + self.w / 2.0, self.y + self.h / 2.0)

    def sketch_area(self):
        if self.shape == "ellipse":
            return math.pi * self.w * self.h / 4.0
        if self.shape == "free" and len(self.outline) >= 3:
            return abs(ring_area(self.outline))
        return self.w * self.h

    # the regular geometry ---------------------------------------------------
    def box(self):
        """The rectangle it stands for now: the regular one, else its sketch's box."""
        return tuple(self.rect) if self.rect else self.sketch_box()

    def area(self):
        x0, y0, x1, y1 = self.box()
        return max(0.0, x1 - x0) * max(0.0, y1 - y0)

    def is_locked(self, what):
        return self.locked or what in self.locks

    def area_gap(self):
        """How far its area is from the one wanted, as a fraction of it (0.1: 10 % more); None when none is said."""
        if self.target_area <= 0:
            return None
        return (self.area() - self.target_area) / self.target_area


@dataclass
class Zone:
    uid: str = field(default_factory=new_uid)
    name: str = ""
    kind: str = ""                  # library.ZONE_KINDS key ("" its own)
    color: str = ""
    parent: str = ""                # the zone it is part of
    locked: bool = False
    extra: dict = field(default_factory=dict)


@dataclass
class Relation:
    uid: str = field(default_factory=new_uid)
    a: str = ""                     # a Space's uid
    b: str = ""                     # another's, or EXTERIOR (a door to the outside)
    kind: str = "adjacent"
    required: bool = True           # a must (an error when not met) or a wish (a warning)
    priority: int = 0
    min_dist: float = 0.0           # apart: at least this far
    max_dist: float = 0.0           # near: at most this far (0: the profile's)
    directed: bool = False
    width: float = 0.0              # the door / passage's (0: the profile's)
    access: str = "door"            # "door" | "opening"
    position: float = 0.5           # where on the shared boundary (0…1)
    seg: str = ""                   # (0.664) the piece of boundary (Segment.uid) its door is in — the entrance's
    #                                 wall, chosen on the board; "" or one that is gone: the longest
    # (0.665) its door's swing turned by hand (core/concept/doors): the room it opens into — a uid, or EXTERIOR —
    # and the jamb its hinges are on ("lo": the end nearer the boundary's start, "hi"). "": worked out by the rules
    opens: str = ""
    hinge: str = ""
    note: str = ""
    extra: dict = field(default_factory=dict)

    def other(self, uid):
        return self.b if uid == self.a else self.a

    def pair(self):
        return pair_key(self.a, self.b)


@dataclass
class Site:
    """Where the building may stand: a rectangle in the frame (the first version's), and where north is."""
    rect: list = None               # [x0, y0, x1, y1]
    north: float = 90.0             # degrees from +x of the frame, anticlockwise (90: up)
    extra: dict = field(default_factory=dict)


@dataclass
class Frame:
    """The composition's own axes on the plan: its rectangles are square to them, not to the project's."""
    origin: list = field(default_factory=lambda: [0.0, 0.0])
    angle: float = 0.0              # degrees, anticlockwise
    extra: dict = field(default_factory=dict)

    def to_plan(self, point):
        c, s = math.cos(math.radians(self.angle)), math.sin(math.radians(self.angle))
        return (self.origin[0] + c * point[0] - s * point[1], self.origin[1] + s * point[0] + c * point[1])

    def from_plan(self, point):
        c, s = math.cos(math.radians(self.angle)), math.sin(math.radians(self.angle))
        dx, dy = point[0] - self.origin[0], point[1] - self.origin[1]
        return (c * dx + s * dy, -s * dx + c * dy)


@dataclass
class BoundaryRule:
    """What the architect said a boundary is (else it is worked out: topology.kind_of)."""
    kind: str = "wall"
    wall_type: str = ""             # a wall type's key ("" the profile's)
    locked: bool = False
    extra: dict = field(default_factory=dict)


@dataclass
class Profile:
    """How the Concept is regularised and turned into BIM."""
    exterior_wall: str = "parede_dupla_xps"
    interior_wall: str = "parede_alv_15"
    wall_height: float = 2.80
    door: str = "porta_80"
    exterior_door: str = "porta_exterior_90"
    convention: str = "axis"        # a boundary is its wall's axis
    geometry: str = "orthogonal"
    snap: float = 0.30              # edges this near become one alignment (m)…
    align_reach: float = 2.50       # …when they are no further than this from each other along the line (m)
    module: float = 0.05            # sizes rounded to this (m; 0: not rounded)
    overlap_fix: float = 0.60       # an overlap up to this deep is resolved; deeper is a conflict (m)
    min_shared: float = 0.60        # two rooms are adjacent when they share at least this much boundary (m)
    door_clearance: float = 0.10    # from a door's frame to the corner (m)
    # (0.665) which way the doors open (core/concept/doors): "in" into the room they serve (housing), "exits_out"
    # the ways out open outwards (a building open to the public); "": by the typology's kind of building
    door_swing: str = ""
    # (0.662) windows: a design starting point for the rooms that want natural light — nothing here is a check
    # of regulations or of comfort
    window: str = "janela_120"      # the window type ("" none are generated)
    window_ratio: float = 0.10      # opening area aimed at, as a fraction of the room's floor area (0: one window)
    window_corner: float = 0.40     # from a window's frame to the room's corner, at least (m)
    window_gap: float = 0.40        # between two windows, and from a window to a door in the same wall (m)
    window_orientation: str = ""    # where windows look first when the room does not say ("": its longest façade)
    # (0.663) the floor slab under the whole plan and a floor finish in each room: elements to go on working with —
    # no structure is designed here
    slab: str = "laje_15"           # the floor slab's type ("": none is generated)
    floor: str = "auto"             # the rooms' floor finish: "auto" by each room's use, a finish's key, "" none
    near_dist: float = 4.0          # «near» when not said in the relation (m)
    area_tolerance: float = 0.05    # an area within this fraction of the one wanted is met
    fit_areas: bool = True          # free edges moved to reach the areas wanted
    axis_min_length: float = 2.0    # an alignment shorter than this gets no axis (m)
    axis_extension: float = 1.5     # an axis runs this far past the building (m)
    weights: dict = field(default_factory=lambda: {"position": 1.0, "area": 1.0, "ratio": 0.5, "relations": 2.0,
                                                   "leftover": 1.0, "perimeter": 0.25})
    extra: dict = field(default_factory=dict)


@dataclass
class Link:
    """A BIM element made from the Concept: what it came from, by which rule and version, and what was generated
    then (`base`) — the middle term when the Concept and the BIM have both changed since."""
    guid: str = ""
    kind: str = "wall"
    source: str = ""                # a wall: its boundaries' keys joined by "+"; a door: its relation's uid; a
    #                                 space: its room's uid; a separator: its boundary's key; an axis: "x:3.250"
    rule: str = ""
    algo: str = ""
    revision: int = 0
    state: str = "associative"
    base: dict = field(default_factory=dict)
    extra: dict = field(default_factory=dict)


@dataclass
class Variant:
    """A layout kept to come back to: each room's geometry as it was."""
    uid: str = field(default_factory=new_uid)
    name: str = ""
    spaces: dict = field(default_factory=dict)      # room uid -> {"x", "y", "w", "h", "rect"}
    extra: dict = field(default_factory=dict)


@dataclass
class Concept:
    version: int = VERSION
    typology: str = ""              # library key ("" not chosen)
    mode: str = "dimensioned"
    storey: str = ""                # the storey it is on ("" the active one)
    frame: Frame = field(default_factory=Frame)
    site: Site = field(default_factory=Site)
    profile: Profile = field(default_factory=Profile)
    spaces: dict = field(default_factory=dict)      # uid -> Space, in the order made
    zones: dict = field(default_factory=dict)
    relations: dict = field(default_factory=dict)
    boundaries: dict = field(default_factory=dict)  # boundary key -> BoundaryRule
    links: list = field(default_factory=list)
    variants: list = field(default_factory=list)
    revision: int = 0               # how many times BIM was generated from it
    extra: dict = field(default_factory=dict)

    def empty(self):
        return not (self.spaces or self.zones or self.relations or self.links or self.site.rect
                    or self.typology or self.variants or self.boundaries or self.extra)

    def ordered(self):
        """The rooms in the order the algorithms take them: the highest priority first, then by uid — the same
        whatever order they were drawn or read in."""
        return sorted(self.spaces.values(), key=lambda s: (-int(s.priority), s.uid))

    def relations_of(self, uid):
        return [r for r in self.relations.values() if uid in (r.a, r.b)]

    def zone_spaces(self, zone_uid, deep=True):
        """The rooms of a zone — and of the zones inside it (deep)."""
        zones = {zone_uid}
        if deep:
            grew = True
            while grew:
                grew = False
                for z in self.zones.values():
                    if z.parent in zones and z.uid not in zones:
                        zones.add(z.uid)
                        grew = True
        return [s for s in self.spaces.values() if s.zone in zones]

    def link_of(self, kind, source):
        return next((k for k in self.links if k.kind == kind and k.source == source), None)

    def programmed_area(self):
        return sum(s.target_area for s in self.spaces.values())

    def placed_area(self):
        return sum(s.area() for s in self.spaces.values())


# ---------------------------------------------------------------- keys and small geometry

def pair_key(a, b):
    """The key of the boundary (or the pair) between two rooms, whichever is said first."""
    return "|".join(sorted((a, b)))


def side_key(uid, side):
    """The key of a room's boundary with the outside on one of its SIDES."""
    return "{}|{}".format(uid, side)


def clean_places(places):
    """(0.664) A room's windows put by hand as they are kept: [[side, how far along it 0…1]…] — what is not one
    left out."""
    out = []
    for place in places or ():
        if isinstance(place, (list, tuple)) and len(place) >= 2 and place[0] in SIDES:
            out.append([place[0], round(min(1.0, max(0.0, _num(place[1], 0.5))), 6)])
    return out


def ring_area(points):
    """Signed area of a closed ring of (x, y)."""
    total = 0.0
    n = len(points)
    for i in range(n):
        x0, y0 = points[i][0], points[i][1]
        x1, y1 = points[(i + 1) % n][0], points[(i + 1) % n][1]
        total += x0 * y1 - x1 * y0
    return total / 2.0


def ring_centroid(points):
    """Centroid of a ring's area (its points' mean when it has none)."""
    a = ring_area(points)
    n = len(points)
    if abs(a) < 1e-12:
        return (sum(p[0] for p in points) / n, sum(p[1] for p in points) / n) if n else (0.0, 0.0)
    cx = cy = 0.0
    for i in range(n):
        x0, y0 = points[i][0], points[i][1]
        x1, y1 = points[(i + 1) % n][0], points[(i + 1) % n][1]
        cross = x0 * y1 - x1 * y0
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    return (cx / (6.0 * a), cy / (6.0 * a))


def ring_crosses_itself(points):
    """Whether two sides of a ring that are not neighbours cross."""
    n = len(points)

    def ccw(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    for i in range(n):
        a, b = points[i], points[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            c, d = points[j], points[(j + 1) % n]
            if ccw(a, b, c) * ccw(a, b, d) < 0 and ccw(c, d, a) * ccw(c, d, b) < 0:
                return True
    return False


# ---------------------------------------------------------------- the exchange format

def _plain(obj):
    """A dataclass as a dict of its fields, the keys it did not know put back; what is as a new one has it (its
    usual values) left out — reading puts them back."""
    out, usual = {}, type(obj)()
    for f in fields(obj):
        if f.name == "extra":
            continue
        value = getattr(obj, f.name)
        if f.name != "uid" and value == getattr(usual, f.name):
            continue
        out[f.name] = value
    out.update(obj.extra or {})
    return out


def to_dict(concept):
    """The Concept as plain data (JSON): the file's «concept» part and the exchange with other programs."""
    out = {"format": FORMAT, "version": int(concept.version), "mode": concept.mode}
    if concept.typology:
        out["typology"] = concept.typology
    if concept.storey:
        out["storey"] = concept.storey
    if concept.revision:
        out["revision"] = int(concept.revision)
    out["frame"] = dict({"origin": [float(c) for c in concept.frame.origin], "angle": float(concept.frame.angle)},
                        **(concept.frame.extra or {}))
    site = dict(concept.site.extra or {})
    if concept.site.rect:
        site["rect"] = [float(c) for c in concept.site.rect]
    site["north"] = float(concept.site.north)
    out["site"] = site
    profile = {f.name: getattr(concept.profile, f.name) for f in fields(Profile) if f.name != "extra"}
    profile["weights"] = dict(profile["weights"])
    profile.update(concept.profile.extra or {})
    out["profile"] = profile
    out["spaces"] = [_plain(s) for s in concept.spaces.values()]
    out["zones"] = [_plain(z) for z in concept.zones.values()]
    out["relations"] = [_plain(r) for r in concept.relations.values()]
    out["boundaries"] = {key: _plain(rule) for key, rule in concept.boundaries.items()}
    out["links"] = [_plain(k) for k in concept.links]
    out["variants"] = [_plain(v) for v in concept.variants]
    out.update(concept.extra or {})
    return out


def _take(cls, data, problems, what):
    """An object of `cls` from a dict, each value brought to its field's kind; the unknown keys kept."""
    if not isinstance(data, dict):
        problems.append("{}: not an object, left out".format(what))
        return None
    obj = cls()
    for f in fields(cls):
        if f.name == "extra" or f.name not in data:
            continue
        value, now = data[f.name], getattr(obj, f.name)
        if isinstance(now, bool):
            value = bool(value)
        elif isinstance(now, int):
            value = int(_num(value, now))
        elif isinstance(now, float):
            value = _num(value, now)
        elif isinstance(now, str):
            value = "" if value is None else str(value)
        elif isinstance(now, list):
            value = list(value) if isinstance(value, (list, tuple)) else []
        elif isinstance(now, dict):
            value = dict(value) if isinstance(value, dict) else {}
        setattr(obj, f.name, value)
    obj.extra = _rest(cls, data)
    return obj


def _rect(value):
    """[x0, y0, x1, y1] with x0 < x1 and y0 < y1, or None when it is not a rectangle."""
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        return None
    try:
        x0, y0, x1, y1 = (float(c) for c in value)
    except (TypeError, ValueError):
        return None
    if any(c != c or abs(c) == float("inf") for c in (x0, y0, x1, y1)):
        return None
    x0, x1 = min(x0, x1), max(x0, x1)
    y0, y1 = min(y0, y1), max(y0, y1)
    if x1 - x0 < 1e-9 or y1 - y0 < 1e-9:
        return None
    return [x0, y0, x1, y1]


def _migrate(data):
    """An older file's data brought to this version, a step at a time."""
    version = int(_num(data.get("version"), 1))
    while version < VERSION:
        step = _MIGRATIONS.get(version)
        if step is None:
            break
        data = step(dict(data))
        version += 1
        data["version"] = version
    return data


# version n -> the function that makes its data version n + 1's
_MIGRATIONS = {}


def from_dict(data, problems=None):
    """The Concept a dict holds (to_dict's, or another program's). Never raises for bad data: what cannot be read
    is left out and said in `problems` (a list of texts, when given); an empty Concept for None."""
    problems = problems if problems is not None else []
    concept = Concept()
    if not data:
        return concept
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        problems.append("not an {} document".format(FORMAT))
        return concept
    version = int(_num(data.get("version"), 1))
    if version < VERSION:
        data = _migrate(data)
    elif version > VERSION:
        problems.append("made by a newer version ({}): what this one does not know is kept as it is".format(version))
    concept.version = max(version, VERSION)
    concept.typology = str(data.get("typology") or "")
    concept.mode = data.get("mode") if data.get("mode") in MODES else "dimensioned"
    concept.storey = str(data.get("storey") or "")
    concept.revision = int(_num(data.get("revision"), 0))

    frame = data.get("frame") if isinstance(data.get("frame"), dict) else {}
    origin = frame.get("origin")
    if isinstance(origin, (list, tuple)) and len(origin) >= 2:
        concept.frame.origin = [_num(origin[0]), _num(origin[1])]
    concept.frame.angle = _num(frame.get("angle"), 0.0)
    concept.frame.extra = {k: v for k, v in frame.items() if k not in ("origin", "angle")}

    site = data.get("site") if isinstance(data.get("site"), dict) else {}
    concept.site.rect = _rect(site.get("rect"))
    if site.get("rect") is not None and concept.site.rect is None:
        problems.append("site: not a rectangle, left out")
    concept.site.north = _num(site.get("north"), 90.0)
    concept.site.extra = {k: v for k, v in site.items() if k not in ("rect", "north")}

    profile = data.get("profile") if isinstance(data.get("profile"), dict) else {}
    made = _take(Profile, profile, problems, "profile")
    if made is not None:
        usual = Profile()
        for name in ("wall_height", "snap", "align_reach", "overlap_fix", "min_shared", "near_dist", "area_tolerance",
                     "axis_min_length", "axis_extension"):
            if getattr(made, name) <= 0:
                setattr(made, name, getattr(usual, name))
        made.module = max(0.0, made.module)
        made.window_ratio = min(1.0, max(0.0, made.window_ratio))
        made.window_corner, made.window_gap = max(0.0, made.window_corner), max(0.0, made.window_gap)
        if made.window_orientation not in COMPASS:
            made.window_orientation = ""
        made.weights = {k: _num(made.weights.get(k), v, least=0.0) for k, v in usual.weights.items()}
        concept.profile = made

    for item in data.get("spaces") or ():
        space = _take(Space, item, problems, "space")
        if space is None:
            continue
        if not space.uid or space.uid in concept.spaces:
            old, space.uid = space.uid, new_uid()
            problems.append("space «{}»: id {} given a new one".format(space.name, "missing," if not old
                                                                    else "used twice,"))
        if space.shape not in SHAPES:
            space.shape = "rect"
        space.w, space.h = abs(space.w), abs(space.h)
        outline = []
        for p in space.outline:
            if isinstance(p, (list, tuple)) and len(p) >= 2:
                outline.append([_num(p[0]), _num(p[1])])
        space.outline = outline
        if space.rect is not None:
            space.rect = _rect(space.rect)
        for name in ("target_area", "min_area", "max_area", "min_width", "min_length", "ratio", "height"):
            if getattr(space, name) < 0:
                problems.append("space «{}»: negative {} taken as not said".format(space.name, name))
                setattr(space, name, 0.0)
        space.window_count = max(0, space.window_count)
        space.window_places = clean_places(space.window_places)
        if space.orientation not in COMPASS:
            space.orientation = ""
        space.locks = [k for k in space.locks if k in LOCKS]
        space.must = [k for k in space.must if k in MUSTS]
        if space.origin not in ORIGINS:
            space.origin = "manual"
        concept.spaces[space.uid] = space

    for item in data.get("zones") or ():
        zone = _take(Zone, item, problems, "zone")
        if zone is None:
            continue
        if not zone.uid or zone.uid in concept.zones:
            zone.uid = new_uid()
        concept.zones[zone.uid] = zone
    for zone in concept.zones.values():                 # (a zone inside itself, or in one that is gone: on its own)
        seen, at = {zone.uid}, zone.parent
        while at:
            if at in seen or at not in concept.zones:
                zone.parent = ""
                break
            seen.add(at)
            at = concept.zones[at].parent
    for space in concept.spaces.values():
        if space.zone and space.zone not in concept.zones:
            problems.append("space «{}»: its zone is gone".format(space.name))
            space.zone = ""

    for item in data.get("relations") or ():
        rel = _take(Relation, item, problems, "relation")
        if rel is None:
            continue
        if rel.a not in concept.spaces or (rel.b != EXTERIOR and rel.b not in concept.spaces) or rel.a == rel.b:
            problems.append("relation {}: a room it joins is gone, left out".format(rel.uid))
            continue
        if rel.kind not in RELATION_KINDS:
            problems.append("relation {}: kind «{}» unknown, left out".format(rel.uid, rel.kind))
            continue
        if not rel.uid or rel.uid in concept.relations:
            rel.uid = new_uid()
        rel.position = min(1.0, max(0.0, rel.position))
        concept.relations[rel.uid] = rel

    bounds = data.get("boundaries") if isinstance(data.get("boundaries"), dict) else {}
    for key, item in bounds.items():
        rule = _take(BoundaryRule, item, problems, "boundary")
        if rule is None:
            continue
        if rule.kind not in BOUNDARY_KINDS:
            problems.append("boundary {}: kind «{}» unknown, taken as not defined".format(key, rule.kind))
            rule.kind = "undefined"
        concept.boundaries[str(key)] = rule

    for item in data.get("links") or ():
        link = _take(Link, item, problems, "link")
        if link is None or not link.guid or link.kind not in LINK_KINDS:
            continue
        if link.state not in LINK_STATES:
            link.state = "associative"
        concept.links.append(link)

    for item in data.get("variants") or ():
        variant = _take(Variant, item, problems, "variant")
        if variant is not None:
            concept.variants.append(variant)

    known = {"format", "version", "typology", "mode", "storey", "revision", "frame", "site", "profile", "spaces",
             "zones", "relations", "boundaries", "links", "variants"}
    concept.extra = {k: v for k, v in data.items() if k not in known}
    return concept


def copy(concept):
    """A Concept of its own with the same in it."""
    return from_dict(to_dict(concept))


def shifted(data, dx, dy):
    """to_dict's data with its frame moved by (dx, dy) on the plan — a project whose model origin changed since it
    was saved. The rooms are in the frame: they move with it."""
    if not data or not isinstance(data.get("frame"), dict) or (abs(dx) < 1e-12 and abs(dy) < 1e-12):
        return data
    out = dict(data)
    frame = dict(out["frame"])
    origin = frame.get("origin") or [0.0, 0.0]
    frame["origin"] = [_num(origin[0]) + dx, _num(origin[1]) + dy]
    out["frame"] = frame
    return out
