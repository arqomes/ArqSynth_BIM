"""(0.734) What each room is made of against the heat and the cold, read from the project for core/mep/loads.py
(docs/ARQSYNTH_AUTOMEP.md §7-K): along each side of a room, what is on its other side — the outside, a space nobody heats, another room —
and the wall there with its U; its windows with their glass, the way they face and what shades them; what is over it and under it.

It reads the same rooms as the electrical points (model/mep_electric.read) and the U's, solar factors and shades the program already has
(ifc_data.thermal_transmittance, window_u, model/solar_gain.py): it works out none by itself, and says which it could not find."""

import math
from dataclasses import dataclass, field

import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from ..core import joinery, solar
from ..core.mep import electrical as el
from ..core.mep import loads as ld
from . import mep
from . import mep_electric as me
from .kept import Kept

STAY = ("quarto", "estar", "refeicoes", "escritorio", "reunioes", "atendimento", "sala_aula", "loja", "caixas", "biblioteca")
UNHEATED = ("garagem", "arrumos", "escada", "tecnica", "lixo", "elevador")        # (the uses nobody heats; and the common parts)
BEYOND = 0.75                       # m: another room this near a side is on its other side
LEAST = 0.30                        # m: a shorter stretch of a side is a corner, a wall's end
BARE = 0.5                          # m²: less than this with nothing over it is a wall's thickness
BED = 2                             # people in a bedroom with no bed drawn
_KEPT = Kept()


@dataclass
class Read:
    read: object = None             # me.Read
    climate: ld.Climate = None
    rooms: dict = field(default_factory=dict)       # room id -> ld.Room, those people stay in
    sides: dict = field(default_factory=dict)       # room id -> [(side's place in Room.sides, from, to)] to the outside
    opaque: int = 0                                 # doors to the outside that are not glass: counted as their wall
    shut: bool = False
    shaded: int = 0                 # …their windows with a shutter, a blind


def climate_of(doc):
    """The ld.Climate the project says: a thing nobody said is None."""
    found, site = mep.settings(doc), doc.ifc.site_location()
    lat = float(site[0]) if site and site[0] is not None else None
    return ld.Climate(lat, found["summer_out"] or None, found["winter_out"] or None, found["humidity_out"] or None)


def read(doc, shut=False, electric=None):
    """The rooms people stay in as `ld.cooling` takes them, kept until the document changes. shut: the windows' protections (shutters,
    blinds) taken as closed when the sun is on them. electric: me.read's, when it is at hand."""
    key = ("loads", bool(shut))
    kept = _KEPT.get(doc, key)
    if kept is not Kept.MISS:
        return kept
    out = Read(electric if electric is not None else me.read(doc, None), climate_of(doc), shut=bool(shut))
    found = _Reader(doc, out.read)
    for room in out.read.rooms:
        if room.use in STAY and room.polygon is not None and room.polygon.area > 1.0:
            out.rooms[room.id], out.sides[room.id] = found.room(room, shut)
    out.opaque = found.opaque
    out.shaded = sum(1 for made in out.rooms.values() for g in made.glass if g.id in found.shaded)
    return _KEPT.put(doc, out, key)


def people(read, room):
    """How many are in it: by its beds; a living room's and a dining room's, those who sleep in its dwelling. 0: by its floor."""
    if room.use == "quarto":
        beds = [2 if min(t.size) >= 1.2 or not min(t.size) else 1 for t in room.things if t.category == "bed"]
        return sum(beds) or BED
    if room.use in ("estar", "refeicoes"):
        return max(sum(people(read, r) for r in read.rooms if r.unit == room.unit and r.use == "quarto"), BED)
    return 0


def _parts(line):
    return [g for g in getattr(line, "geoms", [line]) if g.geom_type == "LineString" and not g.is_empty]


class _Reader:
    def __init__(self, doc, read):
        self.doc, self.ifc, self.read = doc, doc.ifc, read
        self.solid = me._Solid(doc).all
        self.curtains = [(o.id, me._hull(o), *(float(b[2]) for b in me._bounds(o))) for o in doc.objects.values()
                         if getattr(o, "is_bim", False) and o.ifc_class == "IfcCurtainWall" and me._bounds(o) is not None and me._hull(o) is not None]
        self.plates = [(o.id, me._hull(o), float(me._bounds(o)[0][2]), float(me._bounds(o)[1][2]), o.ifc_class) for o in doc.objects.values()
                       if getattr(o, "is_bim", False) and o.ifc_class in ("IfcSlab", "IfcRoof") and me._bounds(o) is not None
                       and me._hull(o) is not None]
        self.us, self.opaque, self.shaded = {}, 0, set()
        self.windows = self._windows()

    def _windows(self):
        """{room: [(the wall they are in, ld.Glass)]}"""
        from . import solar_gain
        out = {}
        for guid, r in solar_gain.windows(self.doc).items():
            e = self.ifc.by_guid(guid)
            s = self.ifc.unit_scale
            try:
                share = joinery.glazing_fraction(self.ifc.opening_design(e), float(e.OverallWidth or 0.0) * s, float(e.OverallHeight or 0.0) * s)
            except Exception:                               # noqa: BLE001 (another program's: all of it)
                share = 1.0
            if r["protection"] not in (None, "", "none"):
                self.shaded.add(guid)
            out.setdefault(r["room"], []).append((self.ifc.host_wall(guid), ld.Glass(
                guid, r["area"], self.u(guid, True), r["g"], share, r["azimuth"], r["fo"] * r["ff"]), r["gt"]))
        return out

    def u(self, guid, window=False):
        """An element's U: the one in its Properties, else by its layers — a window's, by its frame and glass."""
        if guid not in self.us:
            from .thermal_table import _written_u
            e = self.ifc.by_guid(guid)
            value = _written_u(self.ifc, e) if e is not None else None
            if value is None and e is not None:
                value = self.ifc.window_u(e) if window else self.ifc.thermal_transmittance(e)
            self.us[guid] = value
        return self.us[guid]

    # ------------------------------------------------------------ one room

    def room(self, room, shut):
        level = self.read.storeys[room.storey][2]
        high = max(me._face(self.doc, room.polygon, self.read.storeys[room.storey][0], level), 2.0)
        out = ld.Room(room.id, room.name, room.use, float(room.polygon.area), high, people(self.read, room))
        sides = []
        for k, side in enumerate(room.sides):
            for lo, hi, beyond in self._beyond(room, side):
                sides += [(k, lo, hi)] if beyond == "exterior" else []
                self._wall(out, room, side, lo, hi, beyond, level, high)
        for wall, glass, gt in self.windows.get(room.id, ()):
            glass = ld.Glass(**dict(vars(glass), g=gt if shut else glass.g))
            out.glass.append(glass)
            mine = [f for f in out.faces if f.kind == "wall" and f.id == wall] or [f for f in out.faces if f.kind == "wall" and f.beyond == "exterior"]
            if mine:                                        # (its hole is not wall)
                biggest = max(mine, key=lambda f: f.area)
                biggest.area = max(biggest.area - glass.area, 0.0)
        self.opaque += sum(1 for d in room.doors if d.outside) - sum(1 for _w, g, _gt in self.windows.get(room.id, ()) if self.ifc.by_guid(g.id).is_a("IfcDoor"))
        self._over(out, room, level, high)
        self._under(out, room, level)
        out.faces = _joined(out.faces)
        out.glass.sort(key=lambda g: g.id)
        return out, sides

    def _beyond(self, room, side):
        """[(from, to, what is beyond)] of a side — those with a room people live in on the other side left out."""
        line = LineString([tuple(side.p), tuple(side.q)])
        strip = Polygon([tuple(p) for p in (side.p, side.q, side.q - side.inward * BEYOND, side.p - side.inward * BEYOND)])
        spans = []
        for other in self.read.rooms:
            if other is room or other.storey != room.storey or not other.polygon.intersects(strip):
                continue
            part = other.polygon.intersection(strip)
            for g in getattr(part, "geoms", [part]):
                if g.geom_type != "Polygon" or g.area < 0.01:
                    continue
                at = [float(np.dot(np.asarray(c[:2]) - side.p, side.along)) for c in g.exterior.coords]
                cold = other.use in UNHEATED or other.unit == me.COMMON and room.unit != me.COMMON
                spans.append((max(min(at), 0.0), min(max(at), side.length), "outside" if other.use in el.NO_POINTS else "enu" if cold else ""))
        out, at = [], 0.0
        for lo, hi, what in sorted(s for s in spans if s[2] != "outside"):
            if lo > at + LEAST:
                out.append((at, lo, "exterior"))
            if what and hi - max(lo, at) > LEAST:
                out.append((max(lo, at), hi, what))
            at = max(at, hi)
        if side.length > at + LEAST and line.length > LEAST:
            out.append((at, side.length, "exterior"))
        return out

    def _wall(self, out, room, side, lo, hi, beyond, level, high):
        middle = side.p + side.along * (lo + hi) / 2.0
        azimuth = solar.azimuth(-side.inward)
        inside = Point(*(middle - side.inward * 0.06))
        for guid, hull, z0, z1 in self.curtains:            # (a glazed front: all glass)
            if z0 < level + 1.0 < z1 and hull.distance(Point(*middle)) < 0.30:
                e = self.ifc.by_guid(guid)
                from ..ifc.ifc_data import own_values
                g = own_values(e, "Pset_DoorWindowGlazingType").get("SolarHeatGainTransmittance")
                out.glass.append(ld.Glass(guid, (hi - lo) * min(high, z1 - level), self.u(guid), float(g) if isinstance(g, (int, float)) and g > 0
                                          else solar.GLASS_G[1][1], 1.0, azimuth))
                return
        found = [(hull.area, guid) for z0, z1, hull, guid in self.solid if z0 < level + 1.2 < z1 and hull.contains(inside)]
        if not found and beyond == "exterior":              # (nothing there: a room open to the outside)
            return
        guid = min(found)[1] if found else ""
        out.faces.append(ld.Face(guid, "wall", (hi - lo) * high, self.u(guid) if guid else None, azimuth, beyond))

    def _rooms_at(self, storey):
        return [r for r in self.read.rooms if r.storey == storey and r.use not in el.NO_POINTS]

    def _plate(self, at, low, high):
        """The slab or the roof over (or under) a place, between two heights: the nearest to the room."""
        here = Point(*at)
        found = [(z0, guid) for guid, hull, z0, z1, _cls in self.plates if low <= z0 and z1 >= low and z0 <= high and hull.contains(here)]
        return min(found)[1] if found else ""

    def _over(self, out, room, level, high):
        above = [r.polygon.buffer(0.35) for r in self._rooms_at(room.storey + 1)]
        bare = room.polygon.difference(unary_union(above)) if above else room.polygon
        if bare.area < max(BARE, 0.05 * room.polygon.area):
            return
        p = max(getattr(bare, "geoms", [bare]), key=lambda g: g.area).representative_point()
        guid = self._plate((p.x, p.y), level + max(high - 0.6, 1.5), level + 9.0)
        out.faces.append(ld.Face(guid, "roof", float(bare.area), self.u(guid) if guid else None))

    def _under(self, out, room, level):
        p = room.polygon.representative_point()
        found = [(abs(z1 - level), guid) for guid, hull, z0, z1, cls in self.plates if cls == "IfcSlab" and abs(z1 - level) < 0.35 and hull.contains(p)]
        guid = min(found)[1] if found else ""
        u = self.u(guid) if guid else None
        if room.storey == 0:
            out.faces.append(ld.Face(guid, "floor", float(room.polygon.area), u, None, "ground"))
            return
        below = self._rooms_at(room.storey - 1)
        cold = [r.polygon.buffer(0.35) for r in below if r.use in UNHEATED or r.unit == me.COMMON and room.unit != me.COMMON]
        warm = [r.polygon.buffer(0.35) for r in below if not (r.use in UNHEATED or r.unit == me.COMMON and room.unit != me.COMMON)]
        left = room.polygon.difference(unary_union(warm)) if warm else room.polygon
        over = left.intersection(unary_union(cold)) if cold else Polygon()
        for part, beyond in ((over, "enu"), (left.difference(over), "exterior")):
            if part.area > max(BARE, 0.05 * room.polygon.area):
                out.faces.append(ld.Face(guid, "floor", float(part.area), u, None, beyond))


def _joined(faces):
    """The stretches of the same wall that face the same way, one."""
    out = {}
    for f in faces:
        key = (f.kind, f.id, f.beyond, None if f.azimuth is None else round(f.azimuth, 0) % 360.0)
        if key in out:
            out[key].area += f.area
        else:
            out[key] = f
    return sorted((f for f in out.values() if f.area > 0.01), key=lambda f: (f.kind, f.beyond, f.id, f.azimuth or 0.0))


# ---------------------------------------------------------------- the loads

@dataclass
class Row:
    room: object                    # el.Room
    made: ld.Room
    cool: ld.Load
    heat: ld.Load


def rows(doc, shut=False, electric=None):
    """[Row] of the rooms people stay in, storey by storey."""
    found = read(doc, shut, electric)
    by_id = {r.id: r for r in found.read.rooms}
    out = [Row(by_id[g], made, ld.cooling(made, found.climate), ld.heating(made, found.climate)) for g, made in found.rooms.items()]
    return sorted(out, key=lambda r: (r.room.storey, r.room.name, r.room.id))


def math_round(watts, step=50.0):
    """A load as it is said and kept: to the 50 W over it — it is no more exact than that."""
    return math.ceil(watts / step - 1e-6) * step
