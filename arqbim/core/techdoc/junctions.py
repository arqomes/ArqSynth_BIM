"""(0.701) ConstructionJunctionEngine (docs/ARQSYNTH_AUTODETAILS_AUTOSPEC.md §5): the junctions of a building
found from its elements — what meets what, where, made of what, exposed to what — and grouped by what makes their
construction the same (§28), so that twenty bathrooms built alike give one typical detail with twenty places.

Plain data in, plain data out (metres; plan x, y; z up). model/techdoc reads the project into Wall, Opening, Slab,
Column and Room; nothing here touches the model.

Not every intersection is a junction (§7): two walls are read as meeting only where an end of one is on the other
(within half the thicker one), a wall and a slab only where the wall stands on the slab's top or runs up under its
bottom inside its outline, a wall and a column only where the column's box overlaps the wall's band. What crosses
by mistake (a pipe through a beam) is the clash checker's, not a junction."""

import hashlib
import json
import math
from dataclasses import dataclass, field

from shapely.geometry import LineString, Point, Polygon

# the junction kinds (§7), with the library's category and the criticality (1 critical for watertightness, energy or
# structure; 2 important; 3 complementary) — what DetailRequirementAnalyzer weighs against the phase
KINDS = {
    "wall_type": ("alvenarias", 2),            # a wall's build-up (one per type of wall)
    "wall_wall": ("alvenarias", 3),            # two walls (L, T, X)
    "wall_column": ("estruturas", 2),
    "wall_floor": ("pavimentos", 3),           # a wall standing on a slab (inside)
    "wall_slab_edge": ("fachadas", 1),         # an outside wall where a floor slab meets the façade
    "wall_ground": ("fundacoes", 1),           # an outside wall at the lowest storey
    "window_jamb": ("portas_janelas", 1),
    "window_head": ("portas_janelas", 1),
    "window_sill": ("portas_janelas", 1),
    "door_threshold": ("portas_janelas", 1),   # an outside door
    "roof_parapet": ("coberturas", 1),         # a flat roof with a wall rising over it
    "roof_eaves": ("coberturas", 1),           # a pitched roof over an outside wall
    "roof_edge": ("coberturas", 1),            # a flat roof's edge over an outside wall, no parapet
    "wet_room": ("impermeabilizacoes", 1),
    "shower_drain": ("impermeabilizacoes", 1),
    "new_existing": ("reabilitacao", 1),       # a new element meeting an existing one
    "floor_finish": ("pavimentos", 3),         # (0.705) a room's floor finish, at its wall
    "wall_finish": ("revestimentos", 3),       # (0.705) a wall covering that is not a paint, at its top edge
    "false_ceiling": ("tetos_falsos", 2),      # (0.705) a room's false ceiling, at its wall
    "stair_flight": ("escadas", 2),            # (0.708) a stair's foot and first steps, cut along its first flight
    "stair_landing": ("escadas", 2),           # (0.712) a flight arriving at its landing, cut along it
    "stair_arrival": ("escadas", 2),           # (0.712) the last flight's top resting on the floor it reaches
    "railing": ("guardas", 1),                 # (0.708) a guard: its height and its fixing (falls: critical)
    "ramp": ("rampas", 2),                     # (0.708) a ramp's foot and slope, cut along it
}
COATING = 0.002                 # m: a wall finish this thin or thinner is a paint (no detail of its own)
EXPOSURES = ("exterior", "interior", "humida", "terreno")
NEAR = 0.02                     # m: levels this near are the same
MEET = 0.05                     # m: an end this near (over half the other's thickness) is on the other wall
PARAPET = 0.20                  # m: a wall rising this much over a flat roof's top is a parapet
WET_USES = ("instalacao_sanitaria", "tratamento_roupa", "cozinha", "sala_cozinha")
SHOWERS = ("duche", "base_duche", "banheira", "shower", "bath")


@dataclass(frozen=True)
class Layer:
    material: str               # its key in the catalogue ("" none known)
    name: str
    thickness: float            # m (0: not known)
    function: str = ""          # structure | substrate | thermal | finish1 | finish2 | ""
    category: str = ""          # the material's category (brick, concrete, insulation…)


@dataclass
class Wall:
    guid: str
    name: str
    storey: str
    a: tuple                    # its axis at its base, plan
    b: tuple
    thickness: float
    base: float                 # z of its base
    top: float
    layers: tuple = ()          # (Layer, …) outside → inside
    external: bool = False
    type_name: str = ""
    system: str = ""            # knowledge.SYSTEMS key
    status: str = ""            # "EXISTING" | "NEW" | "DEMOLISH" | "" (phases)

    @property
    def length(self):
        return math.dist(self.a, self.b)

    def direction(self):
        n = self.length or 1.0
        return ((self.b[0] - self.a[0]) / n, (self.b[1] - self.a[1]) / n)

    def at(self, s):
        d = self.direction()
        return (self.a[0] + d[0] * s, self.a[1] + d[1] * s)

    def band(self):
        return LineString([self.a, self.b]).buffer(self.thickness / 2.0, cap_style=2)


@dataclass
class Opening:
    guid: str
    kind: str                   # "door" | "window"
    wall: str
    s0: float                   # along the wall from its start (m)
    s1: float
    bottom: float               # z over the wall's base
    top: float
    name: str = ""
    material: str = ""          # its frame's material key ("" not known)
    category: str = ""
    system: str = ""
    status: str = ""


@dataclass
class Slab:
    guid: str
    name: str
    storey: str
    outline: tuple              # plan ((x, y), …)
    bottom: float
    top: float
    roof: bool = False
    pitched: bool = False
    layers: tuple = ()
    status: str = ""

    def plan(self):
        p = Polygon(self.outline)
        return p if p.is_valid else p.buffer(0)


@dataclass
class Column:
    guid: str
    name: str
    storey: str
    box: tuple                  # plan polygon
    base: float
    top: float
    material: str = ""
    status: str = ""


@dataclass
class Room:
    guid: str
    name: str
    use: str
    storey: str
    outline: tuple
    level: float = 0.0
    contents: tuple = ()        # the kinds of what stands in it ("duche", "lavatorio"…)


@dataclass
class Finish:
    """(0.705) A finish laid in a room (AutoFinishing's coverings and false ceilings): its role, its finish, its
    layers, where it is (its box)."""
    guid: str
    room: str
    storey: str
    role: str                   # "floor" | "walls" | "above" | "zone" | "skirting" | "ceiling" | "false_ceiling"
    finish: str                 # its finish's key (a false ceiling: its system's)
    name: str
    thickness: float            # m (0: not known)
    low: tuple                  # its box's lower corner (x, y, z)
    high: tuple
    layers: tuple = ()          # (Layer, …)

    def centre(self):
        return tuple((a + b) / 2.0 for a, b in zip(self.low, self.high))


@dataclass
class Stair:
    """(0.708) A stair: its foot (the middle of its first riser, at the floor), its first flight's way (plan), its
    steps as the model has them."""
    guid: str
    name: str
    storey: str
    foot: tuple                 # (x, y, z)
    direction: tuple            # (x, y), unit: up its first flight
    risers: int
    riser: float                # m
    going: float                # m
    waist: float                # m (0: none — a steel stair's treads on stringers)
    width: float
    form: str = "straight"
    material: str = ""          # its material's key in the catalogue ("" not known)
    steel: bool = False         # a steel stair (treads on stringers, no slab)
    status: str = ""
    # (0.712) its flights, world: ((x, y, z) foot — the middle of the first riser —, (dx, dy) way, risers) …; its
    #  landings, world: ((x, y) …) plan, z of its top
    flights: tuple = ()
    landings: tuple = ()


@dataclass
class Ramp:
    """(0.708) A straight ramp: its foot (the middle of its start, on the walking surface), its way, its sizes."""
    guid: str
    name: str
    storey: str
    start: tuple                # (x, y, z)
    direction: tuple            # (x, y), unit: up the ramp
    length: float
    width: float
    rise: float
    thickness: float
    material: str = ""
    status: str = ""

    @property
    def slope(self):
        return self.rise / self.length if self.length > 1e-9 else 0.0


@dataclass
class Railing:
    """(0.708) A guard along a path (level, or sloping with a stair or a ramp), of a type."""
    guid: str
    name: str
    storey: str
    path: tuple                 # ((x, y, z), …) its foot, world
    height: float
    type_key: str = ""
    type_name: str = ""
    infill: str = ""            # core/railing_types.INFILLS
    hand: bool = False          # it has a handrail beside it
    materials: tuple = ()       # its parts' materials' keys
    status: str = ""

    @property
    def length(self):
        return sum(math.dist(a[:2], b[:2]) for a, b in zip(self.path, self.path[1:]))


@dataclass
class Model:
    walls: list = field(default_factory=list)
    openings: list = field(default_factory=list)
    slabs: list = field(default_factory=list)
    columns: list = field(default_factory=list)
    rooms: list = field(default_factory=list)
    lowest: float = 0.0         # the lowest storey's level
    finishes: list = field(default_factory=list)     # (0.705) [Finish]
    stairs: list = field(default_factory=list)       # (0.708) [Stair]
    ramps: list = field(default_factory=list)        # (0.708) [Ramp]
    railings: list = field(default_factory=list)     # (0.708) [Railing]


@dataclass
class Junction:
    kind: str
    elements: tuple             # GlobalIds, the main one first
    storey: str
    where: tuple                # (x, y, z): the point the detail is cut through
    normal: tuple               # (x, y): the plan direction the section looks across (a wall's: across it)
    exposure: str
    complexity: int             # 1..3 (more materials, more layers, outside: more)
    data: dict = field(default_factory=dict)     # what the detail is drawn from (all from the model)
    materials: tuple = ()
    signature: str = ""
    room: str = ""              # the room it belongs to (a wet room's)

    @property
    def category(self):
        return KINDS[self.kind][0]

    @property
    def criticality(self):
        return KINDS[self.kind][1]


def mark_exterior(model):
    """Which walls are outside, by the geometry: per storey, the walls' bands (with the rooms) filled into the
    building's plan; a wall with a face looking out of it is outside. Where a storey's walls close nothing (a lone
    wall, a garden wall), the wall's own IsExternal stays. Changes the walls in place; returns how many changed."""
    changed = 0
    by_storey = {}
    for w in model.walls:
        by_storey.setdefault(w.storey, []).append(w)
    plans = building_plans(model)
    for storey, walls in by_storey.items():
        filled = plans.get(storey)
        if filled is None:                              # (nothing enclosed: the walls' own flag stays)
            continue
        for w in walls:
            n = _normal(w)
            outside = False
            for side in (1.0, -1.0):
                off = w.thickness / 2.0 + 0.05
                samples = [w.at(w.length * f) for f in (0.3, 0.4, 0.5, 0.6, 0.7)]
                out = sum(1 for x, y in samples if not filled.contains(Point(x + side * n[0] * off,
                                                                                y + side * n[1] * off)))
                if out >= 3:
                    outside = True
            if outside != w.external:
                w.external = outside
                changed += 1
    return changed


def building_plans(model):
    """{storey: the building's plan on it} — its walls' bands with its rooms, filled; None for a storey whose walls
    close nothing (a lone wall, a garden wall)."""
    from shapely.ops import unary_union
    walls, rooms = {}, {}
    for w in model.walls:
        if w.length > 1e-6:
            walls.setdefault(w.storey, []).append(w.band())
    for r in model.rooms:
        if len(r.outline) >= 3:
            p = Polygon(r.outline)
            rooms.setdefault(r.storey, []).append(p if p.is_valid else p.buffer(0))
    out = {}
    for storey, bands in walls.items():
        joined = unary_union(bands + rooms.get(storey, []))
        parts = getattr(joined, "geoms", [joined])
        filled = unary_union([Polygon(p.exterior) for p in parts if hasattr(p, "exterior")])
        out[storey] = filled if filled.area >= 1.2 * sum(b.area for b in bands) else None
    return out


def exposure_at(plans, storey, point):
    """(0.708) "exterior" where a point (plan) is out of its storey's building (plans: building_plans), else
    "interior" (and where the storey's walls close nothing: not known, read as inside)."""
    plan = plans.get(storey)
    if plan is None:
        return "interior"
    return "interior" if plan.buffer(0.01).contains(Point(point[0], point[1])) else "exterior"


# ---------------------------------------------------------------- signature (§28)

def _layers_key(layers):
    return [[l.material or l.name, round(l.thickness * 1000.0), l.function] for l in layers]


def signature(kind, exposure, data):
    """What makes two junctions the same construction: the kind, the exposure and the facts of `data` that are not
    places nor sizes along (a window's width is not in a sill's signature; its wall's build-up is). Two that look
    alike but differ in a layer or a material are not the same."""
    keep = {k: v for k, v in data.items() if k not in ("length", "width", "room_name", "level", "storey_name",
                                                      "plenum")}
    text = json.dumps([kind, exposure, keep], sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def _wall_data(wall):
    return {"wall_layers": _layers_key(wall.layers), "wall_thickness": round(wall.thickness * 1000.0),
            "wall_system": wall.system, "wall_external": bool(wall.external)}


def _complexity(layers, external, extra=0):
    n = len([l for l in layers if l.thickness > 0])
    return max(1, min(3, (1 if n <= 1 else 2 if n <= 3 else 3) + (1 if external else 0) + extra - 1))


def _make(kind, elements, storey, where, normal, exposure, data, layers, extra=0, room=""):
    materials = tuple(dict.fromkeys(l.material or l.name for l in layers if l.material or l.name))
    j = Junction(kind, tuple(elements), storey, tuple(round(c, 4) + 0.0 for c in where),
                 tuple(round(c, 6) + 0.0 for c in normal), exposure,
                 _complexity(layers, exposure == "exterior", extra), data, materials, room=room)
    j.signature = signature(kind, exposure, data)
    return j


# ---------------------------------------------------------------- finding them

def _normal(wall):
    d = wall.direction()
    return (-d[1], d[0])


def _wall_types(model):
    out, seen = [], {}
    for w in model.walls:
        data = _wall_data(w)
        key = signature("wall_type", "exterior" if w.external else "interior", data)
        if key in seen:
            seen[key].append(w.guid)
            continue
        mid = w.at(w.length / 2.0)
        j = _make("wall_type", (w.guid,), w.storey, (mid[0], mid[1], w.base + (w.top - w.base) / 2.0),
                  _normal(w), "exterior" if w.external else "interior", data, w.layers)
        seen[key] = [w.guid]
        out.append(j)
    return out


def _wall_wall(model):
    out = []
    walls = model.walls
    for i, w in enumerate(walls):
        for end in (w.a, w.b):
            for k, other in enumerate(walls):
                if k == i or other.storey != w.storey or abs(other.base - w.base) > 0.5:
                    continue
                d0, d1 = w.direction(), other.direction()
                if abs(d0[0] * d1[1] - d0[1] * d1[0]) < 0.17:       # (parallel, a wall going on: not a junction)
                    continue
                # (on the other's line — not its segment: walls joined at a corner are cut short of it)
                rx, ry = end[0] - other.a[0], end[1] - other.a[1]
                s = rx * d1[0] + ry * d1[1]
                if abs(rx * d1[1] - ry * d1[0]) > other.thickness / 2.0 + MEET:
                    continue
                reach = w.thickness / 2.0 + MEET
                if s < -reach or s > other.length + reach:
                    continue
                at_end = s < other.thickness / 2.0 + reach or s > other.length - other.thickness / 2.0 - reach
                if at_end and i > k:            # (an L is found from both walls' ends: kept once)
                    continue
                shape = "L" if at_end else "T"
                external = w.external or other.external
                data = dict(_wall_data(w), shape=shape, other_layers=_layers_key(other.layers),
                            other_system=other.system, other_external=bool(other.external))
                exposure = "exterior" if external else "interior"
                new_old = {w.status, other.status} >= {"EXISTING", "NEW"}
                out.append(_make("new_existing" if new_old else "wall_wall", (w.guid, other.guid), w.storey,
                                 (end[0], end[1], w.base + 1.0), w.direction(), exposure, data,
                                 w.layers + other.layers))
    return out


def _openings(model):
    walls = {w.guid: w for w in model.walls}
    out = []
    for o in model.openings:
        w = walls.get(o.wall)
        if w is None:
            continue
        mid = (o.s0 + o.s1) / 2.0
        p = w.at(mid)
        exposure = "exterior" if w.external else "interior"
        base = dict(_wall_data(w), frame_system=o.system, frame_material=o.material)
        if o.kind == "window":
            if not w.external:
                continue                        # (an inner window: no weather to keep out)
            jamb = w.at(o.s0)
            out.append(_make("window_jamb", (o.guid, w.guid), w.storey,
                             (jamb[0], jamb[1], w.base + (o.bottom + o.top) / 2.0), w.direction(), exposure,
                             dict(base), w.layers))
            out.append(_make("window_head", (o.guid, w.guid), w.storey, (p[0], p[1], w.base + o.top), _normal(w),
                             exposure, dict(base), w.layers))
            out.append(_make("window_sill", (o.guid, w.guid), w.storey, (p[0], p[1], w.base + o.bottom),
                             _normal(w), exposure, dict(base, sill_height=round(o.bottom * 100.0)), w.layers))
        elif o.kind == "door" and w.external:
            out.append(_make("door_threshold", (o.guid, w.guid), w.storey, (p[0], p[1], w.base + o.bottom),
                             _normal(w), exposure, dict(base), w.layers))
    return out


def _wall_slabs(model):
    out, seen = [], set()
    for w in model.walls:
        band = w.band()
        for s in model.slabs:
            plan = s.plan()
            if plan.is_empty or not plan.intersects(band):
                continue
            inside = band.intersection(plan).area > 0.2 * max(band.area, 1e-9)
            mid = w.at(w.length / 2.0)
            slab_data = {"slab_thickness": round((s.top - s.bottom) * 1000.0), "slab_layers": _layers_key(s.layers)}
            if s.roof:
                if w.external and w.top > s.top + PARAPET and not s.pitched:
                    key = ("roof_parapet", w.guid, s.guid)
                    if key not in seen:
                        seen.add(key)
                        out.append(_make("roof_parapet", (s.guid, w.guid), w.storey, (mid[0], mid[1], s.top),
                                         _normal(w), "exterior", dict(_wall_data(w), **slab_data,
                                                                      parapet_height=round((w.top - s.top) * 100.0)),
                                         w.layers + s.layers, 1))
                elif w.external and abs(w.top - s.bottom) < 0.6:
                    kind = "roof_eaves" if s.pitched else "roof_edge"
                    out.append(_make(kind, (s.guid, w.guid), w.storey, (mid[0], mid[1], w.top),
                                     _normal(w), "exterior", dict(_wall_data(w), **slab_data), w.layers + s.layers))
                continue
            if not inside and not w.external:
                continue
            if abs(w.base - s.top) < NEAR + 0.05 or (s.bottom - NEAR <= w.base <= s.top + NEAR):
                if w.external and abs(w.base - model.lowest) > 0.3:
                    out.append(_make("wall_slab_edge", (w.guid, s.guid), w.storey, (mid[0], mid[1], s.top),
                                     _normal(w), "exterior", dict(_wall_data(w), **slab_data), w.layers + s.layers))
                elif not w.external:
                    out.append(_make("wall_floor", (w.guid, s.guid), w.storey, (mid[0], mid[1], s.top),
                                     _normal(w), "interior", dict(_wall_data(w), **slab_data), w.layers + s.layers))
    return out


def _wall_ground(model):
    out = []
    for w in model.walls:
        if w.external and abs(w.base - model.lowest) <= 0.3:
            mid = w.at(w.length / 2.0)
            out.append(_make("wall_ground", (w.guid,), w.storey, (mid[0], mid[1], w.base), _normal(w), "terreno",
                             _wall_data(w), w.layers))
    return out


def _wall_columns(model):
    out = []
    for c in model.columns:
        box = Polygon(c.box)
        if not box.is_valid or box.is_empty:
            continue
        for w in model.walls:
            if w.storey != c.storey and not (c.base - NEAR <= w.base <= c.top):
                continue
            band = w.band()
            if not box.buffer(MEET).intersects(band):
                continue
            centre = box.centroid
            data = dict(_wall_data(w), column_material=c.material,
                        column_size=[round(v * 1000.0) for v in _box_size(box)])
            exposure = "exterior" if w.external else "interior"
            kind = "new_existing" if {w.status, c.status} >= {"EXISTING", "NEW"} else "wall_column"
            out.append(_make(kind, (c.guid, w.guid), w.storey, (centre.x, centre.y, w.base + 1.0), w.direction(),
                             exposure, data, w.layers + (Layer(c.material, c.material, 0.0, "structure"),)))
    return out


def _box_size(box):
    x0, y0, x1, y1 = box.bounds
    return sorted((x1 - x0, y1 - y0))


def _wet(model):
    out = []
    walls_by_storey = {}
    for w in model.walls:
        walls_by_storey.setdefault(w.storey, []).append(w)
    for r in model.rooms:
        if r.use not in WET_USES or len(r.outline) < 3:
            continue
        plan = Polygon(r.outline)
        plan = plan if plan.is_valid else plan.buffer(0)
        near = [w for w in walls_by_storey.get(r.storey, ()) if w.band().distance(plan.exterior) < 0.05]
        wall = max(near, key=lambda w: w.length) if near else None
        c = plan.representative_point()
        layers = wall.layers if wall is not None else ()
        data = dict(_wall_data(wall) if wall is not None else {}, use=r.use)
        out.append(_make("wet_room", (r.guid,) + ((wall.guid,) if wall else ()), r.storey, (c.x, c.y, r.level),
                         _normal(wall) if wall else (1.0, 0.0), "humida", data, layers, room=r.guid))
        if any(k in SHOWERS for k in r.contents):
            out.append(_make("shower_drain", (r.guid,) + ((wall.guid,) if wall else ()), r.storey,
                             (c.x, c.y, r.level), _normal(wall) if wall else (1.0, 0.0), "humida", dict(data),
                             layers, 1, room=r.guid))
    return out


def _room_wall(walls, plan):
    """The longest of the walls round a room's outline (None: none)."""
    near = [w for w in walls if w.length > 1e-6 and w.band().distance(plan.exterior) < 0.05]
    return max(near, key=lambda w: w.length) if near else None


def _host(walls, f):
    """The wall a wall finish is laid on: the one whose band its middle is nearest (within 10 cm)."""
    c = Point(f.centre()[:2])
    best = min(((w.band().distance(c), w) for w in walls if w.length > 1e-6), key=lambda dw: dw[0], default=None)
    return best[1] if best is not None and best[0] < 0.10 else None


def _finishes(model):
    """(0.705) The finishes' junctions, a room at a time: its floor at its longest wall (with its skirting and the
    slab under it), each wall covering that is not a paint at its top edge (on the wall it is laid on; the same
    finish once a room), its false ceiling at its longest wall."""
    out = []
    if not model.finishes:
        return out
    walls_by_storey, by_room = {}, {}
    for w in model.walls:
        walls_by_storey.setdefault(w.storey, []).append(w)
    for f in model.finishes:
        by_room.setdefault(f.room, []).append(f)
    for r in model.rooms:
        laid = by_room.get(r.guid)
        if not laid or len(r.outline) < 3:
            continue
        plan = Polygon(r.outline)
        plan = plan if plan.is_valid else plan.buffer(0)
        walls = walls_by_storey.get(r.storey, [])
        wall = _room_wall(walls, plan)
        c = plan.representative_point()
        exposure = "humida" if r.use in WET_USES else "interior"
        floors = [f for f in laid if f.role == "floor"]
        if floors and wall is not None:
            floor = max(floors, key=lambda f: (f.high[0] - f.low[0]) * (f.high[1] - f.low[1]))
            skirting = next((f for f in laid if f.role == "skirting"), None)
            slab = next((s for s in model.slabs if not s.roof and s.plan().contains(c)
                         and abs(s.top - floor.low[2]) < 0.1), None)
            data = dict(_wall_data(wall), floor_finish=floor.finish, floor_layers=_layers_key(floor.layers),
                        skirting=skirting.finish if skirting is not None else "",
                        slab_layers=_layers_key(slab.layers) if slab is not None else [], use=r.use)
            elements = (floor.guid, wall.guid) + ((skirting.guid,) if skirting is not None else ()) \
                + ((slab.guid,) if slab is not None else ())
            out.append(_make("floor_finish", elements, r.storey, (c.x, c.y, floor.low[2]), _normal(wall), exposure,
                             data, floor.layers + (slab.layers if slab is not None else ()), room=r.guid))
        ceiling_z = min([f.low[2] for f in laid if f.role in ("ceiling", "false_ceiling")], default=None)
        done = set()
        for f in sorted((f for f in laid if f.role in ("walls", "above", "zone") and f.thickness > COATING),
                        key=lambda f: -max(f.high[0] - f.low[0], f.high[1] - f.low[1])):
            host = _host(walls, f)
            if host is None or f.finish in done:
                continue
            done.add(f.finish)
            full = ceiling_z is not None and f.high[2] >= ceiling_z - 0.02
            d = host.direction()
            mid = f.centre()
            s = (mid[0] - host.a[0]) * d[0] + (mid[1] - host.a[1]) * d[1]
            p = host.at(min(max(s, 0.0), host.length))
            data = dict(_wall_data(host), wall_finish=f.finish, finish_layers=_layers_key(f.layers),
                        top="teto" if full else "parcial", use=r.use)
            out.append(_make("wall_finish", (f.guid, host.guid), r.storey, (p[0], p[1], f.high[2]), _normal(host),
                             exposure, data, f.layers + host.layers, room=r.guid))
        ceilings = [f for f in laid if f.role == "false_ceiling"]
        if ceilings and wall is not None:
            ceiling = ceilings[0]
            slab_over = next((s for s in model.slabs if s.plan().contains(c) and s.bottom > ceiling.high[2]), None)
            data = {"system": ceiling.finish, "ceiling_layers": _layers_key(ceiling.layers),
                    "wall_system": wall.system,
                    "plenum": round(((slab_over.bottom if slab_over is not None else ceiling.high[2])
                                     - ceiling.high[2]) * 100.0)}
            elements = (ceiling.guid, wall.guid) + ((slab_over.guid,) if slab_over is not None else ())
            out.append(_make("false_ceiling", elements, r.storey, (c.x, c.y, ceiling.low[2]), _normal(wall),
                             exposure, data, ceiling.layers, room=r.guid))
    return out


def _slab_under(model, point, z, near=0.12):
    """The floor slab whose top is at z (within `near`) under a point (plan); None if none."""
    p = Point(point[0], point[1])
    found = [s for s in model.slabs if not s.roof and abs(s.top - z) <= near and s.plan().buffer(0.05).contains(p)]
    return min(found, key=lambda s: abs(s.top - z)) if found else None


def _stairs(model, plans):
    """(0.708) A stair's foot and first steps: cut along its first flight, through its middle; the slab it starts on
    with it. Two stairs of the same steps (riser, going, waist, material) are one detail."""
    out = []
    for s in model.stairs:
        d = s.direction
        mid = (s.foot[0] + d[0] * s.going * s.risers / 2.0, s.foot[1] + d[1] * s.going * s.risers / 2.0)
        slab = _slab_under(model, s.foot[:2], s.foot[2]) or _slab_under(model, (s.foot[0] - d[0] * 0.3,
                                                                                 s.foot[1] - d[1] * 0.3), s.foot[2])
        data = {"stair": "steel" if s.steel else "slab", "material": s.material,
                "riser": round(s.riser * 1000.0), "going": round(s.going * 1000.0),
                "waist": round(s.waist * 1000.0), "form": s.form, "width": round(s.width * 100.0),
                "length": s.risers}             # (how many risers: not in the signature)
        layers = (Layer(s.material, s.material, s.waist, "structure"),)
        out.append(_make("stair_flight", (s.guid,) + ((slab.guid,) if slab is not None else ()), s.storey, s.foot,
                         (-d[0], -d[1]), exposure_at(plans, s.storey, mid), data, layers))
    return out


def _step_data(s):
    return {"stair": "steel" if s.steel else "slab", "material": s.material, "riser": round(s.riser * 1000.0),
            "going": round(s.going * 1000.0), "waist": round(s.waist * 1000.0), "form": s.form}


def _flight_top(s, flight):
    """(0.712) A flight's last riser, at its top ((x, y, z), world) and its way."""
    (x, y, z), d, n = flight
    run = s.going * (n - 1)
    return (x + d[0] * run, y + d[1] * run, z + s.riser * n), d


def _landings(model, plans):
    """(0.712) A flight arriving at its landing: cut along the first flight through its last riser, the landing as
    deep as the model has it. Stairs of the same steps and form are one detail (the landing's depth is a size)."""
    out = []
    for s in model.stairs:
        if not s.landings or len(s.flights) < 2:
            continue
        top, d = _flight_top(s, s.flights[0])
        ring, _z = s.landings[0]
        depth = max((p[0] - top[0]) * d[0] + (p[1] - top[1]) * d[1] for p in ring)
        if depth <= 0.05:
            continue
        data = dict(_step_data(s), width=round(depth * 100.0))
        mid = (top[0] + d[0] * depth / 2.0, top[1] + d[1] * depth / 2.0)
        layers = (Layer(s.material, s.material, s.waist, "structure"),)
        out.append(_make("stair_landing", (s.guid,), s.storey, top, (-d[0], -d[1]),
                         exposure_at(plans, s.storey, mid), data, layers))
    return out


def _arrivals(model, plans):
    """(0.712) The last flight's top resting on the floor it reaches (its slab with it): cut along that flight
    through its last riser. None where no floor slab is found at its top (a stair to nowhere is not detailed)."""
    from ..stairs import BEARING
    out = []
    for s in model.stairs:
        if not s.flights:
            continue
        top, d = _flight_top(s, s.flights[-1])
        slab = None
        for ahead in (BEARING + 0.05, BEARING + 0.3):
            slab = _slab_under(model, (top[0] + d[0] * ahead, top[1] + d[1] * ahead), top[2])
            if slab is not None:
                break
        if slab is None:
            continue
        data = dict(_step_data(s), slab=round((slab.top - slab.bottom) * 1000.0))
        layers = (Layer(s.material, s.material, s.waist, "structure"),) + tuple(slab.layers)
        out.append(_make("stair_arrival", (s.guid, slab.guid), s.storey, top, (-d[0], -d[1]),
                         exposure_at(plans, s.storey, top[:2]), data, layers))
    return out


def _ramps(model, plans):
    """(0.708) A ramp's foot and slope: cut along it, through its middle; the slab it starts on with it. Ramps of
    the same slope (to 0,1 %), thickness and material are one detail."""
    out = []
    for r in model.ramps:
        d = r.direction
        mid = (r.start[0] + d[0] * r.length / 2.0, r.start[1] + d[1] * r.length / 2.0)
        slab = _slab_under(model, (r.start[0] - d[0] * 0.3, r.start[1] - d[1] * 0.3), r.start[2])
        data = {"slope": round(r.slope * 1000.0) / 10.0, "thickness": round(r.thickness * 1000.0),
                "material": r.material, "width": round(r.width * 100.0), "length": round(r.length * 100.0)}
        layers = (Layer(r.material, r.material, r.thickness, "structure"),)
        out.append(_make("ramp", (r.guid,) + ((slab.guid,) if slab is not None else ()), r.storey, r.start,
                         (-d[0], -d[1]), exposure_at(plans, r.storey, mid), data, layers))
    return out


def _on_ramp(model, point, z):
    for r in model.ramps:
        d = r.direction
        rx, ry = point[0] - r.start[0], point[1] - r.start[1]
        s, q = rx * d[0] + ry * d[1], -rx * d[1] + ry * d[0]
        if -0.05 <= s <= r.length + 0.05 and abs(q) <= r.width / 2.0 + 0.3 \
                and abs(z - (r.start[2] + r.slope * min(max(s, 0.0), r.length))) < 0.3:
            return r
    return None


def _on_stair(model, point, z):
    for s in model.stairs:
        d = s.direction
        rx, ry = point[0] - s.foot[0], point[1] - s.foot[1]
        along, q = rx * d[0] + ry * d[1], -rx * d[1] + ry * d[0]
        run = s.going * s.risers
        if -0.4 <= along <= run + 0.4 and abs(q) <= s.width / 2.0 + 0.3 \
                and s.foot[2] - 0.3 <= z <= s.foot[2] + s.riser * s.risers + 0.3:
            return s
    return None


def _railings(model, plans):
    """(0.708) A guard, cut across its longest stretch, at its middle: what it stands on (a slab, a stair, a ramp —
    its support with it), its height and its type. Guards of the same type, height and support are one detail."""
    out = []
    for g in model.railings:
        if len(g.path) < 2:
            continue
        a, b = max(zip(g.path, g.path[1:]), key=lambda ab: math.dist(ab[0][:2], ab[1][:2]))
        size = math.dist(a[:2], b[:2])
        if size < 1e-3:
            continue
        d = ((b[0] - a[0]) / size, (b[1] - a[1]) / size)
        mid = tuple((a[k] + b[k]) / 2.0 for k in range(3))
        support, on = None, "laje"
        ramp = _on_ramp(model, mid[:2], mid[2])
        stair = _on_stair(model, mid[:2], mid[2]) if ramp is None else None
        if ramp is not None:
            support, on = ramp.guid, "rampa"
        elif stair is not None and abs(b[2] - a[2]) > 0.05:
            support, on = stair.guid, "escada"
        else:
            slab = _slab_under(model, mid[:2], mid[2], 0.2)
            support = slab.guid if slab is not None else None
        data = {"railing_type": g.type_key, "infill": g.infill, "height": round(g.height * 100.0), "on": on,
                "hand": bool(g.hand), "length": round(g.length * 100.0)}
        layers = tuple(Layer(m, m, 0.0) for m in g.materials)
        out.append(_make("railing", (g.guid,) + ((support,) if support else ()), g.storey, mid, (-d[1], d[0]),
                         exposure_at(plans, g.storey, mid), data, layers))
    return out


def find(model):
    """Every junction of the model, in a fixed order (kind, then place)."""
    out = (_wall_types(model) + _wall_wall(model) + _wall_columns(model) + _wall_slabs(model) + _wall_ground(model)
           + _openings(model) + _wet(model) + _finishes(model))
    if model.stairs or model.ramps or model.railings:   # (0.708)
        plans = building_plans(model)
        out += _stairs(model, plans) + _landings(model, plans) + _arrivals(model, plans) + _ramps(model, plans) \
            + _railings(model, plans)
    order = list(KINDS)
    out.sort(key=lambda j: (order.index(j.kind), j.storey, j.where, j.elements))
    return out


# ---------------------------------------------------------------- grouping (§28)

@dataclass
class Group:
    """Junctions built alike: one detail (a typical one when more than one place) for all of them."""
    kind: str
    signature: str
    exposure: str
    junctions: list = field(default_factory=list)
    variant: int = 0            # 0 the first of its kind; 1, 2… the others of the same kind (another build-up)

    @property
    def first(self):
        return self.junctions[0]

    @property
    def count(self):
        return len(self.junctions)

    @property
    def elements(self):
        return tuple(dict.fromkeys(e for j in self.junctions for e in j.elements))

    @property
    def storeys(self):
        return tuple(dict.fromkeys(j.storey for j in self.junctions))


def group(junctions):
    """[Group] by signature, in order of first appearance; groups of one kind with different signatures are
    numbered as variants (the first is 0)."""
    by_sig, out = {}, []
    for j in junctions:
        g = by_sig.get(j.signature)
        if g is None:
            g = by_sig[j.signature] = Group(j.kind, j.signature, j.exposure)
            out.append(g)
        g.junctions.append(j)
    seen = {}
    for g in out:
        g.variant = seen.get(g.kind, 0)
        seen[g.kind] = g.variant + 1
    return out
