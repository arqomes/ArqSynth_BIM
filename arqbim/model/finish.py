"""(0.684) AutoFinishing on a project (docs/ARQSYNTH_AUTOFINISHING.md): a room read as the zone engine sees it —
its wall stretches with the face of the wall that looks into it, what stands in it —, the zones planned made into
the program's own Revestimentos (ifc/tiled_coverings: an IfcCovering with its type, its layers, tied to its wall or
its room, following its wall), each marked with the rule it comes from, and what there is compared with what the
profile asks for now.

Nothing here lays a piece or cuts a face by itself: the faces are model/covering_targets', the cutting
core/face_region's, the elements ifc/tiled_coverings'. What is new is knowing *what goes where, and why* — and
finding it again: run twice, nothing is made twice; what the architect locked or changed by hand stays."""

import json
import math
from dataclasses import dataclass, field

import numpy as np
from shapely.geometry import MultiPoint, Polygon

from ..core import covering_finishes as cf
from ..core import face_region
from ..core import tiling as tl
from ..core.finish import profiles as pf
from ..core.finish import tile_layout as tlay
from ..core.finish import zones as zn
from ..i18n import lang
from . import covering_targets as ct
from . import furnish

STAMP = "Acabar"                # the parameter a Revestimento of the program's says how it was made in; a room: with
#                                 which profile and options it was finished
LOCK = "AcabarTrancado"         # the parameter a Revestimento the architect locked says so in
KIND = "tiled_covering"
CEILING = "ceiling"             # (0.697) the program's ceilings (ifc/coverings): a false ceiling AutoFinishing makes
FALSE = "false_ceiling"         # …its role in what is said and stamped
CROSSING = ("IfcBeam", "IfcDuctSegment", "IfcPipeSegment", "IfcCableCarrierSegment", "IfcDuctFitting",
            "IfcPipeFitting", "IfcFlowSegment")     # (0.697) what a false ceiling must not cut through
TERMINALS = ("IfcLightFixture", "IfcAirTerminal", "IfcFireSuppressionTerminal", "IfcSensor", "IfcAlarm",
             "IfcFlowTerminal", "IfcCommunicationsAppliance")                     # …and what would be left hidden over it
MIN_AREA = 0.02                 # m²: a part of a zone smaller than this is not made
UNDER_TOP = 0.01                # m: a thing whose underside is this far under a worktop's top is under it
PSET = {pf.FLOOR: "FloorCovering", pf.WALLS: "WallCovering", pf.CEILING: "CeilingCovering"}
NONE, CURRENT, STALE = "none", "current", "stale"
COATED = ("plaster", "gypsum")  # (0.685) a face whose own layer is of these is rendered or boarded already: a paint only


def finish_name(key):
    found = cf.FINISHES.get(key)
    if found is None:
        system = pf.CEILING_SYSTEMS.get(key)            # (0.697) a false ceiling system
        return (system.names[0 if lang() == "pt" else 1] or system.names[0]) if system is not None else key
    return found.name_pt if lang() == "pt" else found.name_en


# ---------------------------------------------------------------- what is there

@dataclass
class Made:
    """A Revestimento AutoFinishing made, as it is now."""
    guid: str
    stamp: dict
    finish: str                 # its finish now (the architect may have changed it)
    locked: bool = False

    @property
    def by_hand(self):
        """Its finish is not the one it was made with: the architect's."""
        return self.finish != self.stamp.get("finish")


def stamp_of(ifc, element):
    raw = ifc._params(element).get(STAMP) if element is not None else None
    if not raw:
        return None
    try:
        found = json.loads(raw)
    except (TypeError, ValueError):
        return None
    return found if isinstance(found, dict) else None


def locked(doc, guid):
    e = doc.ifc.by_guid(guid)
    return bool(e is not None and doc.ifc._params(e).get(LOCK))


def existing(doc):
    """{room GlobalId: [Made]} of every Revestimento AutoFinishing made that is still there."""
    ifc = doc.ifc
    out = {}
    for e in ifc.file.by_type("IfcCovering"):
        params = ifc._params(e)
        if params.get("Elemento") != KIND or not params.get(STAMP):
            continue
        stamp = stamp_of(ifc, e)
        if not stamp or not stamp.get("room") or not stamp.get("id"):
            continue
        out.setdefault(stamp["room"], []).append(
            Made(e.GlobalId, stamp, str(params.get("Acabamento") or ""), bool(params.get(LOCK))))
    return out


def existing_ceilings(doc):
    """(0.697) {room GlobalId: [Made]} of every false ceiling AutoFinishing made that is still there (the program's
    ceilings, «Teto»): its finish the system it was made with while it keeps that system's style — another style,
    the architect's (by hand)."""
    ifc = doc.ifc
    out = {}
    for e in ifc.file.by_type("IfcCovering"):
        params = ifc._params(e)
        if params.get("Elemento") != CEILING or not params.get(STAMP):
            continue
        stamp = stamp_of(ifc, e)
        if not stamp or not stamp.get("room") or not stamp.get("id"):
            continue
        system = pf.CEILING_SYSTEMS.get(stamp.get("finish"))
        style = str(params.get("Estilo") or "continuous")
        now = stamp.get("finish") if system is not None and system.style == style else "estilo:" + style
        out.setdefault(stamp["room"], []).append(Made(e.GlobalId, stamp, now, bool(params.get(LOCK))))
    return out


def room_stamp(doc, guid):
    """With which profile and options a room was finished ({profile, options}), or None: it was not."""
    found = stamp_of(doc.ifc, doc.ifc.by_guid(guid))
    return found if found and found.get("profile") else None


# ---------------------------------------------------------------- reading

@dataclass
class Read:
    """A room as the zone engine sees it."""
    room: object                # core/furnish/room.Room (its use, its openings, its items)
    info: dict                  # ifc.space_info
    stretches: list = field(default_factory=list)       # [zones.Stretch]
    faces: dict = field(default_factory=dict)           # {stretch index: (outline, holes, normal) of the wall's face}
    things: list = field(default_factory=list)          # [zones.Thing]
    open_sides: int = 0         # sides of the room with no wall behind them (nothing is laid there)
    coats: dict = field(default_factory=dict)           # (0.685) {stretch index: (category, name) of the wall's own
    #                                                     layer on the room's side, or None: not known}
    ceiling_coat: tuple = None  # …and of the slab over the room: its underside's layer, or None (no slab found)


def _worktops(doc, level):
    """[(footprint, top over the floor)] of the worktops: what stands under one has its top."""
    out = []
    for guid in list(doc.ifc.worktops()) if hasattr(doc.ifc, "worktops") else ():
        obj = doc.get(guid)
        mesh = getattr(obj, "mesh", None)
        if mesh is None or mesh.bounds() is None or len(mesh.verts) < 3:
            continue
        hull = MultiPoint([(float(x), float(y)) for x, y in np.asarray(mesh.verts, dtype=float)[:, :2]]).convex_hull
        if hull.geom_type == "Polygon" and hull.area > 1e-4:
            out.append((hull, float(mesh.bounds()[1][2]) - level))
    return out


def _things(doc, room, level):
    tops = _worktops(doc, level)
    out = []
    for item in room.items:
        ring = tuple((float(x), float(y)) for x, y in item.ring)
        top = float(item.height)
        if len(ring) >= 3 and tops:
            poly = Polygon(ring)
            for hull, over in tops:
                if item.base < over - UNDER_TOP and poly.area > 1e-6 \
                        and poly.intersection(hull).area >= 0.5 * poly.area:
                    top = over                           # (a base unit, a sink, a hob, a dishwasher: the bench's top)
        out.append(zn.Thing(item.key, item.piece or "", ring, float(item.base), top, item.name or ""))
    return out


def _coat_of(ifc, element, normal):
    """(category, name) of an element's material layer on the side `normal` looks out of — its own plaster, its
    block, its concrete —, or of its one material; None: not known."""
    if element is None:
        return None
    spans = ifc._layer_spans(element) if hasattr(ifc, "_layer_spans") else None
    if spans:
        n = np.asarray(spans[0][1], dtype=float)
        layer = max(spans, key=lambda s: s[3]) if float(np.dot(n, normal)) > 0.0 else min(spans, key=lambda s: s[2])
        material = layer[0]
    else:
        import ifcopenshell.util.element
        material = ifcopenshell.util.element.get_material(element, should_skip_usage=True)
        if material is None or not material.is_a("IfcMaterial"):
            return None
    return (str(getattr(material, "Category", "") or ""), str(material.Name or ""))


def _ceiling_coat(doc, info):
    """The coat of the slab over a room (its underside's layer), or None: no slab found over it."""
    poly = Polygon(info["outline"]).buffer(0)
    if poly.is_empty:
        return None
    c = poly.representative_point()
    at = float(info["level"]) + float(info["height"])
    for e in doc.ifc.file.by_type("IfcSlab"):
        obj = doc.get(e.GlobalId)
        bounds = getattr(getattr(obj, "mesh", None), "bounds", lambda: None)()
        if bounds is None:
            continue
        (x0, y0, z0), (x1, y1, _z1) = bounds
        if abs(float(z0) - at) < 0.06 and x0 <= c.x <= x1 and y0 <= c.y <= y1:
            return _coat_of(doc.ifc, e, np.array((0.0, 0.0, -1.0)))
    return None


def coated(coat):
    """A face already rendered or boarded (its own layer is plaster or board): only a paint goes on it."""
    return coat is not None and coat[0] in COATED


def read(doc, guid, facts=None, known=None):
    """A room read for AutoFinishing (Read), or None: not a room."""
    room = furnish.read_room(doc, guid, facts, known)
    info = doc.ifc.space_info(guid)
    if room is None or info is None:
        return None
    found = Read(room, info)
    height = float(info["height"])
    for index, a, b, host, face in ct.room_faces(doc.ifc, info):
        if host is None:
            found.open_sides += 1
            continue
        found.stretches.append(zn.Stretch(index, (float(a[0]), float(a[1])), (float(b[0]), float(b[1])), height,
                                          host))
        found.faces[index] = face
        found.coats[index] = _coat_of(doc.ifc, doc.ifc.by_guid(host), np.asarray(face[2], dtype=float))
    found.things = _things(doc, room, float(info["level"]))
    found.ceiling_coat = _ceiling_coat(doc, info)
    return found


# ---------------------------------------------------------------- planning

@dataclass
class Job:
    """A zone (or a part of one, where an opening cuts it in two) to be made a Revestimento."""
    zone: object                # zones.Zone
    ident: str                  # what it is found again by
    outline: object
    holes: list
    normal: object
    host: str = ""              # the wall it is on ("": the room's floor or ceiling)
    point: object = None
    stretch: tuple = None       # (a, b, height) of its rectangle on the wall's face (world)
    net: float = 0.0            # m²: what is covered (the openings taken off)
    gross: float = 0.0          # m²: its rectangle, the openings not taken off (an opening from its foot to its top
    #                             cuts a zone in two parts: each its share of the rectangle, by what it covers)
    rect: tuple = ()            # (ax, ay, bx, by, z0, z1) over the room's floor: where it is, to compare
    coat: tuple = None          # (0.685) the wall's or the slab's own layer under it ((category, name), None: not known)
    ends: tuple = ()            # (0.687) its ends at the room's corners: ((end, depth, z0, z1), …) — face_region
    under: tuple = ()           # (0.689) ((material, thickness), …) laid under its finish (the profile's layers)
    datum: tuple = None         # (0.688) where its pattern starts (x, y, z in the world) — shared with the zones of its
    #                             wall (and the floors of its storey) of the same finish; None: its own (continuous)
    chosen: dict = None         # (0.698) that start as a priority chose it (tile_layout.Choice.as_dict), None: by
    #                             continuity


def _flat_area(outline, holes):
    frame = tl.face_frame(outline)
    return float(Polygon(tl.to_plane(outline, frame), [tl.to_plane(h, frame) for h in holes]).buffer(0).area)


_STARTS, STARTS_MOST = {}, 4000      # (0.740) the starts already worked out: trying the sixteen is most of the time a check of
#                                     the finishes takes, and a change leaves nearly all the walls as they were


def auto_start(points, finish_key):
    """(0.688) Where a finish's pattern starts best over a polygon [(x, y)…] (its plane): the start «auto» picks —
    no narrow strips. None: a continuous finish (paint, render), or not one that can be laid there. (0.740) The same polygon
    and the same pattern: the answer it had."""
    try:
        f = cf.finish(finish_key)
    except (KeyError, ValueError):
        return None
    if f.pattern == "continuo":
        return None
    d = dict(f.layout(), origin="auto")
    key = (tuple((float(p[0]), float(p[1])) for p in points), repr(sorted(d.items())))
    if key not in _STARTS:
        try:
            start = tuple(float(v) for v in tl.lay(list(points), d).origin)
        except (tl.LayoutError, ValueError):
            start = None
        if len(_STARTS) >= STARTS_MOST:
            _STARTS.clear()
        _STARTS[key] = start
    return _STARTS[key]


class FloorDatums:
    """(0.688) Where the floors of one finish start on a storey: one grid for all of them, so that the joints go on
    from a room into the next through the doors — the grid that suits best the storey's largest room (the main
    one). It depends on the plan only, never on which rooms are finished: finishing or clearing one leaves the
    others' as they are. `get(storey, finish)` → (x, y), or None (a continuous finish, no room)."""

    def __init__(self, doc):
        self.doc, self._largest, self._starts = doc, {}, {}

    def get(self, storey, finish_key):
        if not finish_key:
            return None
        if storey not in self._largest:
            rooms = [i for i in self.doc.ifc.spaces(storey) if not i.get("external") and len(i["outline"]) >= 3]
            self._largest[storey] = max(rooms, key=lambda i: (round(Polygon(i["outline"]).buffer(0).area, 4),
                                                              i["guid"]), default=None)
        largest = self._largest[storey]
        key = (storey, finish_key)
        if key not in self._starts:
            start = auto_start(largest["outline"], finish_key) if largest is not None else None
            self._starts[key] = (round(start[0], 4), round(start[1], 4)) if start is not None else None
        return self._starts[key]


EQUIPMENT = ("lavatorio", "lava_maos", "sanita", "bide", "base_duche", "banheira", "lava_loica", "placa")
ALONG_WALL = 0.80               # m: (0.698) a piece of equipment this close to a wall's face is against it


def _unit(a, b):
    v = np.asarray(b, dtype=float)[:2] - np.asarray(a, dtype=float)[:2]
    n = float(np.linalg.norm(v))
    return tuple(v / n) if n > 1e-9 else None


def floor_anchors(found):
    """(0.698) What a room's floor may be aligned with: its doors (their axis, and their threshold: a whole row
    from it) and its sanitary and kitchen equipment (its axis along its longer side)."""
    out = []
    for o in found.room.openings:
        along = _unit(o.a, o.b)
        if o.kind == "door" and along is not None:
            mid = ((o.a[0] + o.b[0]) / 2.0, (o.a[1] + o.b[1]) / 2.0)
            out.append(tlay.Anchor("porta", mid, along, o.name or "", True))
    for thing in found.things:
        if thing.piece not in EQUIPMENT or len(thing.ring) < 3:
            continue
        env = Polygon(thing.ring).minimum_rotated_rectangle
        pts = list(env.exterior.coords)[:4] if env.geom_type == "Polygon" else []
        if len(pts) < 4:
            continue
        sides = [(pts[i], pts[i + 1]) for i in range(2)]
        a, b = max(sides, key=lambda q: math.dist(q[0], q[1]))
        along = _unit(a, b)
        c = Polygon(thing.ring).centroid
        if along is not None:
            out.append(tlay.Anchor("equipamento", (c.x, c.y), along, thing.name or thing.piece))
    return out


def wall_anchors(found, stretch):
    """(0.698) What a wall's tiles may be aligned with, along it (u from its start): its doors and windows (their
    axis) and the equipment against it (its axis)."""
    a = np.asarray(stretch.a, dtype=float)
    d = np.asarray(_unit(stretch.a, stretch.b) or (1.0, 0.0))
    n = np.array((-d[1], d[0]))
    out = []

    def on_wall(point, reach):
        p = np.asarray(point, dtype=float)[:2] - a
        u = float(p @ d)
        return u if abs(float(p @ n)) <= reach and -1e-3 <= u <= stretch.length + 1e-3 else None

    for o in found.room.openings:
        mid = ((o.a[0] + o.b[0]) / 2.0, (o.a[1] + o.b[1]) / 2.0)
        u = on_wall(mid, 0.30)
        if u is not None:
            out.append(tlay.Anchor("porta", (u, 0.0), (1.0, 0.0), o.name or o.kind))
    for thing in found.things:
        if thing.piece not in EQUIPMENT or len(thing.ring) < 3:
            continue
        c = Polygon(thing.ring).centroid
        u = on_wall((c.x, c.y), ALONG_WALL)
        if u is not None:
            out.append(tlay.Anchor("equipamento", (u, 0.0), (1.0, 0.0), thing.name or thing.piece))
    return out


def floor_choice(found, finish_key, priority):
    """(0.698) The start a priority chooses for a room's floor of a finish (tile_layout.Choice), or None."""
    try:
        d = tl.layout(cf.finish(finish_key).layout())
    except (KeyError, ValueError):
        return None
    info = found.info
    try:
        surface = tlay.Surface(info["outline"], d, [h for h in info["holes"] if len(h) >= 3], floor_anchors(found))
        return tlay.choose(surface, priority)
    except (tl.LayoutError, ValueError):
        return None


def _on_coat(profile, zone, coat):
    """(0.685) The zone as laid on a face of that coat: a paint of the walls or the ceiling, on a face that is not
    rendered nor boarded (block, concrete, not known), becomes the profile's render (with its paint)."""
    from dataclasses import replace
    paint = {pf.ABOVE: profile.above, pf.CEILING: profile.ceiling}.get(zone.role)
    if profile.render and paint and zone.finish == paint and not coated(coat):
        return replace(zone, finish=profile.render)
    return zone


def plan(found, profile, floor_datum=None):
    """([Job], [zones.Zone]) of a room for a profile: every zone the engine asks for, cut to the wall's face as it
    is (its openings taken off). A zone the face leaves nothing of (all of it an opening) makes no job. (0.688)
    Where each pattern starts: on a wall, one grid for all its zones of a finish, its rows from the finished floor
    (or from where the zone starts, a bench's splash); the floor from `floor_datum` (x, y: the storey's, from
    floor_datums), else the start that suits the room. (0.697) A profile with a false ceiling (one that fits — see
    false_ceiling): the room as under it — its walls' zones up to its underside, the ceiling's finish on it (a
    board: its paint only)."""
    false = profile.false_height
    if false is not None and false < float(found.info["height"]):
        from dataclasses import replace
        system = pf.CEILING_SYSTEMS[profile.false_ceiling]
        found = replace(found, info=dict(found.info, height=false),
                        stretches=[replace(s, height=false) for s in found.stretches],
                        ceiling_coat=("gypsum", system.material))
    else:
        false = None
    info = found.info
    level = float(info["level"])
    up = zn.floor_top(profile)
    starts = {}

    def wall_datum(stretch, zone):
        base = up if zone.z0 <= up + 1e-6 else zone.z0
        key = (stretch.index, zone.finish, round(base, 4))
        if key not in starts:
            starts[key] = None
            try:
                d = tl.layout(cf.finish(zone.finish).layout())
                rw, rh = tl.repeat(d)
            except (KeyError, ValueError):
                d, rw, rh = None, 0.0, 0.0
            length = stretch.length
            start = None
            if profile.layout and d is not None and rh > 0 and zone.z1 - base > 0.05:     # (0.698) by a priority
                try:
                    surface = tlay.Surface([(0.0, 0.0), (length, 0.0), (length, zone.z1 - base),
                                            (0.0, zone.z1 - base)], d, (), wall_anchors(found, stretch), fixed_v=0.0)
                    choice = tlay.choose(surface, profile.layout)
                except (tl.LayoutError, ValueError):
                    choice = None
                if choice is not None:
                    start = choice.option.origin
                    chosen[key] = choice.as_dict()
            if start is None:
                start = auto_start([(0.0, 0.0), (length, 0.0), (length, rh), (0.0, rh)], zone.finish) \
                    if rh > 0 else None
            if start is not None:
                u = float(start[0]) % rw if rw > 1e-9 else 0.0      # (along the wall from its start; the rows
                (x, y) = stretch.at(min(u, length))                  # from `base`)
                starts[key] = (round(x, 4), round(y, 4), round(level + base, 4))
        return starts[key]
    chosen = {}                                         # (0.698) the starts a priority chose, by wall key
    ceiling = None
    if profile.ceiling:                                 # (0.687: the walls stop under the ceiling's finish as laid)
        ceiling = _on_coat(profile, zn.Zone(pf.CEILING, zn.ROOM, profile.ceiling), found.ceiling_coat).finish
    ccw = Polygon(info["outline"]).exterior.is_ccw is not False
    zones = zn.room_zones(profile, found.stretches, found.things, ceiling, ccw=ccw)
    joints = zn.corners(zones, found.stretches, ccw,
                        lambda z: zn.thickness(_on_coat(profile, z, found.coats.get(z.stretch)).finish)   # (as laid,
                        + sum(t for _m, t in pf.layers_for(profile, z)))                               # 0.689 its layers)
    by_index = {s.index: s for s in found.stretches}
    jobs = []
    for zone in zones:
        if zone.role == pf.FLOOR:
            outline, holes = ct.room_floor(info)
            area = _flat_area(outline, holes)
            choice = floor_choice(found, zone.finish, profile.layout) if profile.layout else None     # (0.698)
            start = choice.option.origin if choice is not None else \
                (floor_datum or auto_start(info["outline"], zone.finish))
            datum = (round(float(start[0]), 4), round(float(start[1]), 4), round(level, 4)) if start else None
            ident = "floor" if datum is None else "floor:o{:.3f},{:.3f}".format(datum[0], datum[1])
            under = pf.layers_for(profile, zone)
            jobs.append(Job(zone, ident + _under_words(under), outline, holes, np.array((0.0, 0.0, 1.0)), net=area,
                            gross=area, under=under, datum=datum,
                            chosen=choice.as_dict() if choice is not None else None))
            continue
        if zone.role == pf.CEILING:
            outline, holes = ct.room_ceiling(info)
            area = _flat_area(outline, holes)
            under = pf.layers_for(profile, zone)
            ident = "ceiling" if false is None else "ceiling@{:.3f}".format(false)     # (0.697: on a false one)
            jobs.append(Job(_on_coat(profile, zone, found.ceiling_coat), ident + _under_words(under), outline,
                            holes, np.array((0.0, 0.0, -1.0)), net=area, gross=area, coat=found.ceiling_coat,
                            under=under))
            continue
        stretch = by_index[zone.stretch]
        coat = found.coats.get(zone.stretch)
        laid_zone = _on_coat(profile, zone, coat)
        outline, holes, normal = found.faces[zone.stretch]
        (ax, ay), (bx, by) = stretch.at(zone.u0), stretch.at(zone.u1)
        a = np.array((ax, ay, level + zone.z0))
        b = np.array((bx, by, level + zone.z0))
        along = (b - a) / max(float(np.linalg.norm(b - a)), 1e-9)
        ends = tuple((end, depth, c0 - zone.z0, c1 - zone.z0) for end, depth, c0, c1 in joints.get(zone, ()))
        parts = [(o, h, _flat_area(o, h))
                 for o, h in face_region.clip_to_stretch(outline, holes, a, b, zone.height, ends)]
        parts = [q for q in parts if q[2] >= MIN_AREA]
        laid = sum(q[2] for q in parts)
        for part_outline, part_holes, net in parts:
            pa, pb = a, b
            if len(parts) > 1:                              # (an opening from the floor up cut it in two: each part
                us = (np.asarray(part_outline, dtype=float) - a) @ along      # its own stretch, to follow by itself)
                lo, hi = float(us.min()), float(us.max())
                reach = {e: max([abs(q[1]) for q in ends if q[0] == e] + [0.0]) + 0.005 for e in "ab"}
                pa = a if lo <= reach["a"] else a + along * lo  # (the part at a corner: its end the stretch's, its
                pb = b if float(np.linalg.norm(b - a)) - hi <= reach["b"] else a + along * hi    # joint kept)
            frame = tl.face_frame(part_outline)
            c = Polygon(tl.to_plane(part_outline, frame)).representative_point()
            point = tl.to_space([(c.x, c.y)], frame)[0]
            width = float(np.linalg.norm(pb - pa))
            here = tuple(q for q in ends if (q[0] == "a" and pa is a) or (q[0] == "b" and pb is b))
            mid = (pa + pb) / 2.0
            ident = "{}:{}:{:.2f},{:.2f}:{:.2f}:{:.2f}-{:.2f}".format(zone.role, zone.rule, mid[0], mid[1], width,
                                                                      zone.z0, zone.z1)
            if ends:                                    # (0.687: its corners' joints — another joint, another one)
                ident += ":" + ",".join("{}{:+.3f}@{:.2f}-{:.2f}".format(*q) for q in ends)
            datum = wall_datum(stretch, zone)
            if datum is not None:                       # (0.688: its grid — another start, another one)
                ident += ":o{:.3f},{:.3f},{:.3f}".format(*datum)
            under = pf.layers_for(profile, zone)
            ident += _under_words(under)
            base = up if zone.z0 <= up + 1e-6 else zone.z0
            jobs.append(Job(laid_zone, ident, part_outline, part_holes, np.asarray(normal, dtype=float), stretch.host,
                            point, (pa, pb, float(zone.height)), net, zone.gross * net / laid,
                            (round(float(pa[0]), 3), round(float(pa[1]), 3), round(float(pb[0]), 3),
                             round(float(pb[1]), 3), round(zone.z0, 3), round(zone.z1, 3)), coat, here, under, datum,
                            chosen.get((stretch.index, zone.finish, round(base, 4)))))
    return jobs, zones


# ---------------------------------------------------------------- the false ceiling (0.697)

@dataclass
class CeilingJob:
    """A room's false ceiling as its profile asks: the program's ceiling (ifc/coverings) over the room's outline
    (its columns and shafts left out), its underside `height` over the floor."""
    system: object              # profiles.CeilingSystem
    height: float               # m over the floor: its underside
    z: float                    # its underside's level (world)
    outline: list               # [(x, y)…]
    holes: list
    area: float
    plenum: float               # m: from its top to the slab's underside (the room's height)
    ident: str = ""


class Over:
    """(0.697) What stands in the project that a false ceiling meets, a storey at a time — read once a command:
    beams, ducts and pipes (CROSSING), the lights, diffusers and detectors (TERMINALS), the ceilings made by hand.
    `get(storey)` → [(kind, guid, name, footprint, z0, z1)] — kind "crossing", "terminal" or "ceiling"."""

    def __init__(self, doc):
        self.doc, self._by_storey = doc, {}

    def get(self, storey):
        if storey in self._by_storey:
            return self._by_storey[storey]
        ifc, out, seen = self.doc.ifc, [], set()
        for kind, classes in (("crossing", CROSSING), ("terminal", TERMINALS), ("ceiling", ("IfcCovering",))):
            for cls in classes:
                try:
                    found = ifc.file.by_type(cls)
                except RuntimeError:                    # (a class the schema does not have)
                    continue
                for e in found:
                    if e.GlobalId in seen or ifc.storey_of(e.GlobalId) != storey:
                        continue                        # (a subtype found by its supertype too: once)
                    seen.add(e.GlobalId)
                    if kind == "ceiling":
                        params = ifc._params(e)
                        if params.get("Elemento") != CEILING or params.get(STAMP):
                            continue                    # (only the ceilings made by hand)
                    obj = self.doc.get(e.GlobalId)
                    mesh = getattr(obj, "mesh", None)
                    bounds = mesh.bounds() if mesh is not None else None
                    if bounds is None or len(mesh.verts) < 3:
                        continue
                    hull = MultiPoint([(float(x), float(y))
                                       for x, y in np.asarray(mesh.verts, dtype=float)[:, :2]]).convex_hull
                    out.append((kind, e.GlobalId, str(e.Name or ""), hull, float(bounds[0][2]),
                                float(bounds[1][2])))
        self._by_storey[storey] = out
        return out


def false_ceiling(found, profile, over=None):
    """(0.697) (the profile to plan the room with, its CeilingJob or None, [what the false ceiling meets]) — a
    profile with no false ceiling: as it is, None, []. One that does not fit under the slab (its top over the
    room's height), or a room with a ceiling made by hand over it: the profile without it (the walls up to the slab,
    as before), None, and why. Nothing is moved, cut or lowered: what it meets is said — a beam, a duct or a pipe it
    would cut through, a door or a window whose head is over it, a piece taller than it, a light or a detector left
    over it."""
    from dataclasses import replace
    height = profile.false_height
    if height is None:
        return profile, None, []
    system = pf.CEILING_SYSTEMS[profile.false_ceiling]
    info = found.info
    room_h, level = float(info["height"]), float(info["level"])
    plenum = room_h - height - system.thickness
    if plenum < -1e-6:
        return replace(profile, false_ceiling=""), None, [{"code": "false_ceiling_high", "elements": [],
                                                           "data": {"h": height, "room_h": room_h}}]
    poly = Polygon(info["outline"], [h for h in info["holes"] if len(h) >= 3]).buffer(0)
    seen = []
    bottom, top = level + height, level + height + system.thickness
    for kind, guid, name, hull, z0, z1 in (over.get(info["storey"]) if over is not None else ()):
        if poly.is_empty or hull.is_empty or poly.intersection(hull).area < 0.01:
            continue
        if kind == "ceiling":
            seen.append({"code": "false_ceiling_by_hand", "elements": [guid], "data": {"name": name or "?"}})
        elif kind == "crossing" and z0 < top - 1e-3 and z1 > bottom + 1e-3:
            seen.append({"code": "false_ceiling_crossing", "elements": [guid],
                         "data": {"name": name or "?", "z": z0 - level}})
        elif kind == "terminal" and z0 > top - 1e-3:
            seen.append({"code": "false_ceiling_terminal", "elements": [guid],
                         "data": {"name": name or "?", "z": z0 - level}})
    if any(s["code"] == "false_ceiling_by_hand" for s in seen):
        return replace(profile, false_ceiling=""), None, [s for s in seen if s["code"] == "false_ceiling_by_hand"]
    for o in found.room.openings:
        if float(o.head) > height + 1e-3:
            seen.append({"code": "false_ceiling_opening", "elements": [o.key],
                         "data": {"name": o.name or o.kind, "head": float(o.head)}})
    for item in found.room.items:
        if float(item.height) > height + 1e-3:
            seen.append({"code": "false_ceiling_item", "elements": [item.key],
                         "data": {"name": item.name or item.piece or "?", "top": float(item.height)}})
    if poly.is_empty or poly.area < 0.05:
        return replace(profile, false_ceiling=""), None, seen
    part = max(getattr(poly, "geoms", [poly]), key=lambda g: g.area)
    outline = [(round(x, 4), round(y, 4)) for x, y in list(part.exterior.coords)[:-1]]
    holes = [[(round(x, 4), round(y, 4)) for x, y in list(h.coords)[:-1]] for h in part.interiors]
    x0, y0, x1, y1 = part.bounds
    ident = "{}@{:.3f}:{:.3f}:{:.2f},{:.2f},{:.2f},{:.2f}".format(system.key, height, part.area, x0, y0, x1, y1)
    return profile, CeilingJob(system, height, level + height, outline, holes, float(part.area), plenum, ident), seen


def compare_ceiling(change, job, there):
    """(0.697) A room's false ceiling there set against what is asked, into the Change: kept (as asked — or the
    architect's, by hand), made, taken away; a locked one stays, and nothing is made over it."""
    change.ceiling = job
    left = list(there)
    match = next((m for m in left if job is not None and m.stamp.get("id") == job.ident), None)
    if match is not None:
        left.remove(match)
        (change.ceiling_by_hand if match.by_hand else change.ceiling_kept).append(match)
    for made in left:
        (change.ceiling_held if made.locked else change.ceiling_remove).append(made)
    change.ceiling_create = job is not None and match is None and not change.ceiling_held
    return change


def ceiling_quantities(doc, guid):
    """(0.697) What a false ceiling takes: {area (m², its flat part and its bulkhead), perimeter (m: its edge along
    the walls and round its holes — where a trim goes), tiles: pieces, whole, cut (a modular one; None: a board),
    material (its key)}. The boards' size, the hangers and the profiles are the system's: not counted."""
    import ifcopenshell.util.element
    from ..core import ceilings as core_ceilings
    from . import project_types
    ifc = doc.ifc
    e = ifc.by_guid(guid)
    p, poly, band, _drop = ifc._ceiling_shapes(e)
    whole = Polygon(p["local"], p["local_holes"]).buffer(0)
    out = {"area": float(poly.area + (band.area if band is not None else 0.0)), "perimeter": float(whole.length),
           "pieces": None, "whole": None, "cut": None}
    if p["style"] == "tiles":
        full = (core_ceilings.TILE - core_ceilings.JOINT) ** 2
        areas = []
        for part in getattr(poly, "geoms", [poly]):
            for ring in core_ceilings.tiles(list(part.exterior.coords)[:-1],
                                            holes=[list(h.coords)[:-1] for h in part.interiors]):
                areas.append(Polygon(ring).area)
        out["pieces"] = len(areas)
        out["whole"] = sum(1 for a in areas if a >= full - 1e-4)
        out["cut"] = out["pieces"] - out["whole"]
    material = ifcopenshell.util.element.get_material(e)
    out["material"] = project_types.material_key(material.Name) if material is not None and \
        material.is_a("IfcMaterial") else ""
    return out


def _ceiling_stamp(room, profile, job):
    return json.dumps({"room": room, "profile": profile.key, "role": FALSE, "id": job.ident,
                       "finish": job.system.key, "height": round(job.height, 4), "gross": round(job.area, 4)},
                      sort_keys=True)


def _under_words(under):
    """(0.689) Its layers in its identity: other layers, another zone."""
    return (":u" + "+".join("{}{:.4f}".format(m, t) for m, t in under)) if under else ""


def _stamp(room, profile, job):
    data = {"room": room, "profile": profile.key, "role": job.zone.role, "rule": job.zone.rule, "id": job.ident,
            "finish": job.zone.finish, "sources": list(job.zone.sources), "gross": round(job.gross, 4),
            "rect": list(job.rect)}
    if job.datum is not None:                           # (0.688: where its pattern starts)
        data["datum"] = list(job.datum)
    if job.under:                                       # (0.689: the layers under it)
        data["under"] = [[m, round(float(t), 5)] for m, t in job.under]
    if job.ends:                                        # (0.687: its joints at the room's corners)
        data["ends"] = [[end, round(float(d), 5), round(float(c0), 4), round(float(c1), 4)]
                        for end, d, c0, c1 in job.ends]
    return json.dumps(data, sort_keys=True)


@dataclass
class Change:
    """What a room needs done to be as its profile asks."""
    room: str
    profile: object
    options: dict
    create: list = field(default_factory=list)          # [Job]
    retile: list = field(default_factory=list)          # [(Made, Job)]: the same zone, another finish
    remove: list = field(default_factory=list)          # [Made]
    kept: list = field(default_factory=list)            # [(Made, Job)]: as asked
    by_hand: list = field(default_factory=list)         # [(Made, Job)]: the architect's finish on it — it stays
    held: list = field(default_factory=list)            # [Made]: locked, and no zone of the plan is it any more
    jobs: list = field(default_factory=list)
    ceiling: object = None                              # (0.697) its false ceiling asked (CeilingJob), or None
    ceiling_create: bool = False
    ceiling_remove: list = field(default_factory=list)  # [Made] of the program's ceilings
    ceiling_kept: list = field(default_factory=list)
    ceiling_by_hand: list = field(default_factory=list)
    ceiling_held: list = field(default_factory=list)
    meets: list = field(default_factory=list)           # what the false ceiling meets (false_ceiling)

    @property
    def idle(self):
        return not (self.create or self.retile or self.remove or self.ceiling_create or self.ceiling_remove)


def compare(room, profile, options, jobs, there):
    """What is there set against what is asked (a Change)."""
    change = Change(room, profile, dict(options), jobs=list(jobs))
    left = {made.stamp["id"]: made for made in there}
    for job in jobs:
        made = left.pop(job.ident, None)
        if made is None:
            change.create.append(job)
        elif made.locked or made.by_hand:
            (change.kept if made.finish == job.zone.finish else change.by_hand).append((made, job))
        elif made.finish == job.zone.finish:
            change.kept.append((made, job))
        else:
            change.retile.append((made, job))
    for made in left.values():
        (change.held if made.locked else change.remove).append(made)
    return change


def room_words(profile, jobs):
    """What a room's Pset_SpaceCoveringRequirements says: its floor's, its walls' and its ceiling's finishes, the
    largest first."""
    by_role = {}
    for job in jobs:
        role = pf.WALLS if job.zone.role in (pf.WALLS, pf.ABOVE, pf.ZONE) else job.zone.role
        if role in PSET:
            areas = by_role.setdefault(role, {})
            areas[job.zone.finish] = areas.get(job.zone.finish, 0.0) + job.net
    return {PSET[role]: " + ".join(finish_name(k) for k, _a in sorted(areas.items(), key=lambda q: -q[1]))
            for role, areas in by_role.items()}


def layout_at(frame, datum):
    """(0.688) The layout keys that start a pattern at a point of the world (datum) on a face's plane (frame (4, 4)
    of ifc/tiled_coverings.face_frame_and_shape): its pattern from that point, a joint on it. None: its own."""
    if datum is None:
        return None
    m = np.asarray(frame, dtype=float)
    d = np.asarray(datum, dtype=float) - m[:3, 3]
    return {"origin": "ponto", "point": (round(float(d @ m[:3, 0]), 5), round(float(d @ m[:3, 1]), 5)),
            "align": "junta", "dx": 0.0, "dy": 0.0}


def apply(doc, changes, label):
    """Changes made in the project, in one undo step: (made [GlobalId], gone [GlobalId], retiled [GlobalId]).
    Nothing to do in any room: no step."""
    from ..ifc.tiled_coverings import face_frame_and_shape
    from .document import IfcCommand
    language = lang()
    marks = {}
    for change in changes:
        text = json.dumps({"profile": change.profile.key, "options": change.options}, sort_keys=True)
        had = doc.ifc._params(doc.ifc.by_guid(change.room)).get(STAMP) or ""
        if text != had or not change.idle:
            marks[change.room] = (text, room_words(change.profile, change.jobs))
    work = [c for c in changes if not c.idle]
    if not work and not marks:
        return [], [], []
    remove = [made.guid for c in work for made in c.remove + c.ceiling_remove]
    for change in changes:                              # (0.697) the room says it has a false ceiling
        if change.room in marks and change.ceiling is not None and (change.ceiling_create or change.ceiling_kept
                                                                     or change.ceiling_by_hand):
            text, words = marks[change.room]
            under = words.get(PSET[pf.CEILING])
            name = finish_name(change.ceiling.system.key)
            marks[change.room] = (text, dict(words, **{PSET[pf.CEILING]: name + (" + " + under if under else "")}))
    retile = [(made.guid, job.zone.finish, _stamp(c.room, c.profile, job)) for c in work for made, job in c.retile]
    names = {c.room: (doc.ifc.space_info(c.room) or {}).get("name") or "" for c in work}

    def action(ifc):
        for guid, (text, words) in marks.items():
            ifc._set_params(ifc.by_guid(guid), {STAMP: text})
            if words:
                ifc.set_space_data(guid, finishes=words)
        if remove:
            ifc.remove(list(remove))
        for guid, finish, stamp in retile:
            ifc.set_tiled_covering(guid, finish=finish, lang=language)
            ifc._set_params(ifc.by_guid(guid), {STAMP: stamp})
        made = []
        for change in work:
            for job in change.create:
                frame, face = face_frame_and_shape(job.outline, job.holes)
                if face.is_empty or face.area < MIN_AREA:
                    continue
                name = "{} — {}".format(finish_name(job.zone.finish), names[change.room] or "?")
                more = {"under": [list(q) for q in job.under]} if job.under else {}
                e = ifc.add_tiled_covering(frame, face, job.zone.finish, name, layout_at(frame, job.datum),
                                           job.host or change.room, language, storey=ifc.space_storey(change.room),
                                           **more)
                if job.host:
                    ifc.remember_face(e.GlobalId, job.host, job.point, job.normal, job.stretch, job.ends)
                ifc.cover_space(e.GlobalId, change.room)
                ifc._set_params(e, {STAMP: _stamp(change.room, change.profile, job)})
                made.append(e.GlobalId)
            job = change.ceiling                        # (0.697) its false ceiling: the program's ceiling
            if change.ceiling_create and job is not None:
                name = "{} — {}".format(finish_name(job.system.key), names[change.room] or "?")
                e = ifc.add_ceiling(job.outline, job.z, name, job.system.style, job.holes, language,
                                    storey=ifc.space_storey(change.room), material=ifc.swapped(job.system.material))
                ifc.cover_space(e.GlobalId, change.room)
                ifc._set_params(e, {STAMP: _ceiling_stamp(change.room, change.profile, job)})
                made.append(e.GlobalId)
        return made

    made = doc.execute(IfcCommand(label, action, changed=[g for g, _f, _s in retile], touched=list(marks))).result or []
    return list(made), list(remove), [g for g, _f, _s in retile]


def set_locked(doc, guids, on, label):
    """Revestimentos locked or unlocked, in one undo step (none: nothing to change). Those changed."""
    from .document import IfcCommand
    change = [g for g in guids if doc.ifc.by_guid(g) is not None and locked(doc, g) != bool(on)]
    if not change:
        return []

    def action(ifc):
        for guid in change:
            ifc._set_params(ifc.by_guid(guid), {LOCK: "1" if on else ""})

    doc.execute(IfcCommand(label, action, touched=list(change), plan=False))
    return change


# ---------------------------------------------------------------- comparing rectangles

def shared(first, second):
    """m²: how much two zones' rectangles (a Made's stamp «rect») share on one wall face — 0 when they are not on
    the same line."""
    if len(first) != 6 or len(second) != 6:
        return 0.0
    a = np.array(first[:2], dtype=float)
    d = np.array(first[2:4], dtype=float) - a
    length = float(np.linalg.norm(d))
    if length < 1e-6:
        return 0.0
    d /= length
    normal = np.array((-d[1], d[0]))
    us = []
    for q in (second[:2], second[2:4]):
        v = np.array(q, dtype=float) - a
        if abs(float(v @ normal)) > 0.03:
            return 0.0
        us.append(float(v @ d))
    du = min(length, max(us)) - max(0.0, min(us))
    dz = min(first[5], second[5]) - max(first[4], second[4])
    return du * dz if du > 0.01 and dz > 0.01 else 0.0


def length_of(rect):
    return math.hypot(rect[2] - rect[0], rect[3] - rect[1]) if len(rect) == 6 else 0.0
