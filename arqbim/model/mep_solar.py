"""(0.735) AutoMEP's solar energy on a project (docs/ARQSYNTH_AUTOMEP.md §7-L): the roofs' planes as they are, what stands on them and what
shades them, the layout of core/mep/panels.py made with the program's elements (ifc/solar.py), and what the architect did kept
(model/mep_made.py).

The energy the building uses, the sun of its place and the panel's power are given (doc.mep.configure, the options): without them there is
no number of panels, unless the architect says one. The inverter, the strings, their protections, the fixings and the leave to feed the
network are the engineer's."""

import math
import re
from dataclasses import dataclass, field

import numpy as np
from shapely.geometry import LineString, MultiPoint, Point, Polygon
from shapely.ops import unary_union

from ..core.mep import electrical as el
from ..core.mep import panels as pn
from ..core.mep import sky
from ..i18n import lang, t
from . import mep
from . import mep_electric as me
from . import mep_made as mm
from .kept import Kept

STAMP = "AutoMEPSolar"
CLASSES = ("IfcSolarDevice", "IfcTransformer", "IfcElectricFlowStorageDevice")
STEEP = 60.0                        # degrees: a steeper plane is a wall
LEVEL = 3.0                         # …a flatter one is a flat roof
LARGE = 3.0                         # m²: a thing larger than this in plan is taken by its own shape
LEAST = 3.0                         # m²: a smaller plane holds no panel
OVER, SKIN = 0.20, 0.02              # m over a plane: what is higher than the first stands on it, with all it has over the second
NEAR = 0.35                         # m: a panel farther than this from every roof is on none
UNSEEN = ("IfcSpace", "IfcSite", "IfcOpeningElement", "IfcAnnotation", "IfcGrid", "IfcVirtualElement", "IfcGeographicElement", "IfcCovering",
          "IfcFooting", "IfcReinforcingBar", "IfcFurniture", "IfcCableCarrierSegment", "IfcCableCarrierFitting")
WHAT = ("panels", "collectors", "both")
WALL_USES = ("tecnica", "garagem", "arrumos", "lavandaria", "entrada", "circulacao", "estar", "cozinha")    # where the inverter may be, in order
DEFAULTS = {"what": "panels", "panels": 0, "cover": 100.0, "power": 0.0, "width": 0.0, "length": 0.0, "collectors": 0, "battery": 0.0,
            "inverter": True}
USUAL = {"power": 0.0, "width": pn.SIZES[pn.PANEL][0], "length": pn.SIZES[pn.PANEL][1], "battery": 0.0}     # …when nobody said, ever
_KEPT, _LIT = Kept(), Kept()


@dataclass
class Plan:
    layout: pn.Plan
    read: me.Read
    there: mm.There
    options: dict
    faces: list = field(default_factory=list)
    latitude: float = None
    sun: float = None                               # kWh/m² a year on the flat
    use: float = None                               # kWh a year
    water: float = None                             # kWh a year of hot water; None: not known
    items: list = field(default_factory=list)
    spots: list = field(default_factory=list)       # [pn.Spot or None (what goes on a wall)] of each item
    same: dict = field(default_factory=dict)
    missing: list = field(default_factory=list)     # what is wanting: "latitude", "sun", "use", "power", "water", "roof"
    notes: list = field(default_factory=list)
    kept_energy: dict = field(default_factory=dict)         # {kind: kWh a year of those that stay}
    terrace: bool = False                           # a flat roof left out: people go on it
    held: list = field(default_factory=list)        # [guid] of those that stay as they are: how many are needed cannot be said now
    idle: bool = False
    nothing: bool = False


@dataclass
class Made:
    points: list = field(default_factory=list)
    fresh: list = field(default_factory=list)
    removed: list = field(default_factory=list)


# ---------------------------------------------------------------- its elements

def kind_of(ifc, e):
    p = ifc.solar_params(e.GlobalId)
    return p["kind"] if p is not None else None


def place(doc, o, e):
    p = doc.ifc.solar_params(o.id)
    return (*map(float, p["at"]), p["turn"])


def climate_of(doc):
    """(the latitude, kWh/m² a year on the flat, kWh a year the building uses), each None when nobody said."""
    found, site = mep.settings(doc), doc.ifc.site_location()
    lat = float(site[0]) if site and site[0] is not None else None
    return lat, found["sun_year"] or None, found["power_year"] or None


def odd_sun(latitude, sun):
    """Whether no place at that latitude gets that much sun, or that little."""
    return not pn.sky.CLEAR[0] <= sky.clearness(latitude, sun) <= pn.sky.CLEAR[1]


# ---------------------------------------------------------------- the roofs

def _planes(o):
    """[(the plane's polygon in plan, a point on it, tilt, azimuth)] of a roof's upper planes."""
    verts, tris = np.asarray(o.mesh.verts, float), np.asarray(o.mesh.tris, int)
    if not len(tris):
        return []
    a, b, c = (verts[tris[:, k]] for k in range(3))
    normal = np.cross(b - a, c - a)
    size = np.linalg.norm(normal, axis=1)
    groups = {}
    for k in np.flatnonzero((size > 1e-9) & (normal[:, 2] > math.cos(math.radians(STEEP)) * size)):
        n = normal[k] / size[k]
        groups.setdefault((*(round(float(v), 2) + 0.0 for v in n), round(float(n @ a[k]), 2)), []).append(k)
    out = []
    for ks in groups.values():
        whole = unary_union([Polygon([tuple(v[k][:2]) for v in (a, b, c)]).buffer(1e-4, join_style=2) for k in ks])
        n = (normal[ks] / size[ks][:, None]).mean(axis=0)
        for g in getattr(whole, "geoms", [whole]):
            if g.geom_type == "Polygon" and g.area >= LEAST:
                k = max(ks, key=lambda k: size[k])
                tilt = math.degrees(math.acos(min(1.0, float(n[2] / np.linalg.norm(n)))))
                out.append((g.simplify(0.002), tuple(map(float, a[k])), tilt, math.degrees(math.atan2(n[0], n[1])) % 360.0))
    return out


def _things(doc, skip=()):
    """[(its GlobalId if it is a panel or goes with them, its vertices (N, 3), its triangles)] of what may stand on a roof or shade it."""
    out = []
    for o in doc.objects.values():
        if getattr(o, "is_bim", False) and o.id not in skip and o.ifc_class not in UNSEEN and getattr(o, "mesh", None) is not None and me._bounds(o) is not None:
            out.append((o.id if o.ifc_class in CLASSES else "", np.asarray(o.mesh.verts, float).reshape(-1, 3), np.asarray(o.mesh.tris, int).reshape(-1, 3)))
    return out


def _print(verts, tris, high):
    """The ground a thing takes in plan where it is over a plane: its hull — or, of a large one, its own shape: a parapet or a railing that
    goes all round the roof leaves the middle free."""
    hull = MultiPoint([tuple(p) for p in verts[high][:, :2]]).convex_hull.buffer(0.01)
    if hull.area < LARGE:
        return hull
    parts = []
    for tri in verts[tris[high[tris].any(axis=1)]][:, :, :2]:
        flat = Polygon([tuple(p) for p in tri])
        parts.append(flat.buffer(0.01, join_style=2) if flat.area > 1e-6 else LineString([tuple(p) for p in (*tri, tri[0])]).buffer(0.01))
    return unary_union(parts) if parts else hull


def _height(face, points):
    """How high each point is over a face's plane."""
    _along, up = pn.frame(face.azimuth)
    d = np.asarray(points, float) - np.asarray(face.at)
    return d[:, 2] - (d[:, :2] @ up) * math.tan(math.radians(face.tilt))


def faces(doc, latitude, turn, skip=()):
    """([pn.Face] of the roofs open to the sky, whether a flat one was left out for people going on it)."""
    from .mep_supply import flat_roof
    out, walked, terrace = [], mep.settings(doc)["terrace"] == "yes", False
    found = [(o.id, *p) for o in doc.objects.values() if getattr(o, "ifc_class", "") == "IfcRoof" and getattr(o, "mesh", None) is not None
             and doc.ifc.kind_of(o.id) != "organic_roof" for p in _planes(o)]
    slab = flat_roof(doc)
    if slab is not None and not any(tilt < LEVEL and ring.intersection(slab[0]).area > 0.5 * slab[0].area for _g, ring, _at, tilt, _az in found):
        p = slab[0].representative_point()
        owner = [o.id for o in doc.objects.values() if getattr(o, "is_bim", False) and o.ifc_class in ("IfcSlab", "IfcRoof") and me._bounds(o) is not None
                 and abs(float(me._bounds(o)[1][2]) - slab[1]) < 0.03 and me._hull(o) is not None and me._hull(o).contains(p)]
        found.append((min(owner) if owner else "", slab[0], (p.x, p.y, float(slab[1])), 0.0, 180.0))
    for guid, ring, at, tilt, azimuth in found:
        flat = tilt < LEVEL
        if flat and walked:
            terrace = True
            continue
        out.append(pn.Face(guid, ring, at, 0.0 if flat else tilt, pn.facing(latitude, turn) if flat else azimuth, flat))
    things = _things(doc, skip)
    for face in out:
        x0, y0, x1, y1 = face.ring.bounds
        for ours, verts, tris in things:
            if verts[:, 0].max() < x0 or verts[:, 0].min() > x1 or verts[:, 1].max() < y0 or verts[:, 1].min() > y1:
                continue
            high = _height(face, verts)
            p = doc.ifc.solar_params(ours) if ours and high.max() > SKIN else None
            if p is not None and p["kind"] in (pn.PANEL, pn.COLLECTOR) and _on(face, p):
                face.stay.append(pn.Spot(p["kind"], -1, tuple(p["at"]), 0.0, p["tilt"], p["azimuth"], tuple(p["size"])))
                continue
            if high.max() > (SKIN if ours else OVER):       # (a panel lies lower than anything else)
                there = _print(verts, tris, high > SKIN)
                if there.intersects(face.ring):
                    face.blocked.append(there)
    return [f for f in out if f.ring.area >= LEAST], terrace


def _triangles(doc, over, skip=()):
    """(N, 3, 3) of what may shade what is over a height: the project's elements and its sketched volumes (a neighbour, a hill)."""
    out = []
    for o in doc.objects.values():
        if o.id in skip or getattr(o, "ifc_class", "") in UNSEEN + CLASSES or getattr(o, "mesh", None) is None:
            continue
        if not getattr(o, "is_bim", False):                 # (a sketch: its polygons, in its own axes)
            tris = np.asarray(o.mesh.triangulate()[0], int).reshape(-1, 3)
            if len(tris):
                verts = np.asarray(o.mesh.verts, float).reshape(-1, 3) @ o.matrix[:3, :3].T + o.matrix[:3, 3]
                out += [verts[tris]] if verts[:, 2].max() > over else []
            continue
        b = me._bounds(o)
        if b is not None and b[1][2] > over:
            tris = np.asarray(o.mesh.tris, int).reshape(-1, 3)
            out.append(np.asarray(o.mesh.verts, float).reshape(-1, 3)[tris])
    return np.concatenate(out) if out else np.zeros((0, 3, 3))


def _shader(doc, latitude, low, skip=()):
    """([(x, y, z)]) -> [{(month, hour): 1.0 | 0.0}], of what the project has."""
    ways, body = sky.suns(latitude), _triangles(doc, low, skip)

    def shade(points):
        seen = pn.lit(np.asarray(points, float) + (0.0, 0.0, 0.05), [w for _k, w in ways], body)
        return [{key: float(row[j]) for j, (key, _w) in enumerate(ways)} for row in seen]
    return shade


# ---------------------------------------------------------------- the plan

def water_energy(doc):
    """kWh a year of the hot water the project's water heaters are for, or None: no heater, or nobody knows for how many people."""
    from . import hot_water
    found = [h["energy"] for h in hot_water.heaters(doc)]
    return float(sum(found)) if found and all(found) else None


def _wall_place(read, skip, kinds):
    """(room, the middle of the back (2,), the way out of the wall) for the inverter, and the battery under it, near the electrical board."""
    half = max(pn.WALL[k][0] for k in kinds) / 2.0 + 0.05
    boards = [(r, p) for r in read.rooms for p in r.there if p.kind == "board"]
    gate = (boards[0][0], np.asarray(boards[0][1].at, float)) if boards else None
    best = None
    for room in read.rooms:
        if room.use not in WALL_USES or not room.sides or el.left_alone(room):
            continue
        from ..core.mep.telecom import walls_of
        walls, under = walls_of(room), el.Walls(room)
        for side in room.sides:
            free, at, taken = [], 0.0, []
            for k in kinds:
                middle = pn.WALL[k][3]
                taken += walls.blocked(side, middle, half, True) + under.blocked(side, middle, half)
            for lo, hi in sorted(taken) + [(side.length - half, side.length)]:
                lo_free = max(at, half)
                if lo > lo_free + 1e-6:
                    free.append((lo_free, min(lo, side.length - half)))
                at = max(at, hi)
            for lo, hi in free:
                if hi < lo:
                    continue
                s = min(max(float(np.dot((gate[1] if gate else np.array(room.polygon.centroid.coords[0])) - side.p, side.along)), lo), hi)
                p = side.p + side.along * s
                price = (abs(room.storey - gate[0].storey) if gate else room.storey, WALL_USES.index(room.use) if room.use in WALL_USES[:4] else 9,
                         round(math.dist(p, gate[1]), 3) if gate else 0.0, room.id)
                if best is None or price < best[0]:
                    best = (price, room, p, side.inward)
    return best[1:] if best else None


def plan(doc, **options):
    """What generating the solar energy would do now."""
    options = {k: type(v)(options.get(k, v)) for k, v in DEFAULTS.items()}
    ifc, read, there = doc.ifc, me.read(doc, None), mm.there(doc, SYSTEM)
    before = (there.options or {}) if mm.any_of(there) else {}
    for k, usual in USUAL.items():                          # (0: as it was said the last time)
        options[k] = max(0.0, options[k] or float(before.get(k) or usual))
    lat, sun, use = climate_of(doc)
    out = Plan(pn.Plan(), read, there, options, latitude=lat, sun=sun, use=use)
    panels, collectors = options["what"] in ("panels", "both"), options["what"] in ("collectors", "both")
    out.missing += ["latitude"] if lat is None else ["odd_sun"] if sun and odd_sun(lat, sun) else []
    if "odd_sun" in out.missing:
        sun = out.sun = None
    if panels and not options["panels"]:
        out.missing += [k for k, v in (("sun", sun), ("use", use), ("power", options["power"])) if not v]
    if collectors:
        out.water = water_energy(doc)
        if not options["collectors"]:
            out.missing += [k for k, v in (("sun", sun), ("water", out.water)) if not v and k not in out.missing]
    from . import mep_water as mw
    if panels and not options["panels"] and (lat is None or not (sun and use and options["power"])):
        out.held += [g for g, made in there.free.items() if made[0] == pn.PANEL]
    if collectors and not options["collectors"] and (lat is None or not (sun and out.water)) or lat is None:
        out.held += [g for g, made in there.free.items() if made[0] == pn.COLLECTOR]
    out.held += [g for g, made in there.free.items() if lat is None and made[0] == pn.PANEL and g not in out.held]
    for g in out.held:                                      # (not taken away for want of a number)
        there.free.pop(g)
        there.by_hand.append(g)
    skip = set(there.free)
    asked = []
    if lat is not None:
        turn = mw.read(doc).angle if read.rooms else 0.0
        out.faces, out.terrace = faces(doc, lat, turn, skip)
        if not out.faces:
            out.missing.append("roof")
        stay = {pn.PANEL: [], pn.COLLECTOR: []}
        for o, _e, kind in mm.elements(doc, SYSTEM):
            if o.id not in skip and kind in stay:
                stay[kind].append(ifc.solar_params(o.id))
        low = min((f.at[2] for f in out.faces), default=0.0) - 5.0
        shade = _shader(doc, lat, low, skip) if out.faces else None
        for kind, those in stay.items():
            out.kept_energy[kind] = sum(energy_of(kind, p, year) for p, year in zip(those, _years(lat, sun, those, shade))) if those and sun and shade else 0.0
        if collectors and (options["collectors"] or sun and out.water):
            n = max(options["collectors"] - len(stay[pn.COLLECTOR]), 0) if options["collectors"] else None
            target = None if n is not None else max(pn.FRACTION * out.water - out.kept_energy[pn.COLLECTOR], 0.0)
            asked.append((pn.COLLECTOR, pn.SIZES[pn.COLLECTOR], pn.collector_energy, target, n, out.kept_energy[pn.COLLECTOR]))
        size = tuple(sorted((options["width"], options["length"])))
        if panels and (options["panels"] or sun and use and options["power"]):
            n = max(options["panels"] - len(stay[pn.PANEL]), 0) if options["panels"] else None
            target = None if n is not None else max(use * options["cover"] / 100.0 - out.kept_energy[pn.PANEL], 0.0)
            asked.append((pn.PANEL, size, lambda _size, s: pn.panel_energy(options["power"], s), target, n, out.kept_energy[pn.PANEL]))
        if out.faces and asked:
            dropped = [(k, (x, y)) for k, _s, x, y in there.dropped]
            out.layout = pn.layout(out.faces, lat, sun, asked, shade, dropped)
    levels = [(g, z) for g, _n, z in read.storeys] or [(g, float(z)) for g, _n, z in ifc.storeys()]
    for s in out.layout.spots:
        home = next((g for g, z in reversed(levels) if z <= s.at[2] + 0.30), levels[0][0])
        data = {"tilt": round(s.tilt, 2), "size": [round(v, 3) for v in s.size], "legs": out.faces[s.face].flat}
        if s.kind == pn.PANEL and options["power"]:
            data["w"] = options["power"]
        out.items.append(mm.Item(s.kind, home, s.at, s.turn, data))
        out.spots.append(s)
    _on_walls(doc, out, skip)
    out.same = mm.match(there, out.items)
    out.nothing = not out.items and not there.free
    out.idle = len(out.same) == len(out.items) and len(there.free) == len(out.same) and there.options == options
    return out


def _on_walls(doc, out, skip):
    """The inverter and the battery, when there are panels: each once in the project."""
    has = {kind for o, _e, kind in mm.elements(doc, SYSTEM) if o.id not in skip}
    if not any(i.kind == pn.PANEL for i in out.items) and pn.PANEL not in has:
        return
    kinds = [k for k, on in ((pn.INVERTER, out.options["inverter"]), (pn.BATTERY, out.options["battery"] > 0)) if on and k not in has]
    kinds = [k for k in kinds if not any(d[0] == k for d in out.there.dropped)]
    if not kinds or not out.read.rooms:
        return
    got = _wall_place(out.read, skip, kinds)
    if got is None:
        out.notes.append(("no_wall", {}))
        return
    room, at, way = got
    guid, _name, level = out.read.storeys[room.storey]
    turn = math.degrees(math.atan2(-way[0], way[1])) + 0.0
    for k in kinds:
        out.items.append(mm.Item(k, guid, (float(at[0]), float(at[1]), float(level)), turn, {"kwh": out.options["battery"]} if k == pn.BATTERY else {}))
        out.spots.append(None)


def energy_of(kind, p, sun):
    """kWh a year of a panel (0: nobody said its power) or a collector as it is, under that sun on its plane."""
    return pn.panel_energy(p["power"] or 0.0, sun) if kind == pn.PANEL else pn.collector_energy(p["size"], sun)


def _years(latitude, sun, those, shade):
    """[kWh/m² a year] on the plane of each panel as it stands (solar_params), what shades it counted."""
    if not those:
        return []
    out, lit = [], shade([tuple(p["at"]) for p in those])
    for p, there in zip(those, lit):
        out.append(sky.Year(latitude, sun, p["tilt"], p["azimuth"]).total(there))
    return out


# ---------------------------------------------------------------- making

def _names(ifc, kind):
    return max((int(m.group(1)) for cls in CLASSES for e in ifc.file.by_type(cls) if kind_of(ifc, e) == kind
                for m in [re.search(r"(\d+)$", e.Name or "")] if m), default=0)


def apply(doc, found, label):
    """A plan made in the project in one undo step; none when it is there already. Returns Made."""
    out = Made()
    if found.idle or found.nothing:
        out.points = [found.same[k] for k in sorted(found.same)]
        return out
    numbers, tongue = {}, "pt" if lang() == "pt" else "en"

    def build(ifc, item, k):
        numbers.setdefault(item.kind, _names(ifc, item.kind))
        numbers[item.kind] += 1
        name = "{} {}".format(t("mep.sl.name." + item.kind), numbers[item.kind])
        return ifc.add_solar(item.kind, item.at, item.angle, name, item.data.get("tilt", 0.0), item.data.get("size"), item.data.get("legs", False),
                             item.storey, tongue, item.data.get("w", 0.0), item.data.get("kwh", 0.0))

    def after(ifc, _guids):
        _system(ifc)
    out.points, out.fresh, out.removed = mm.make(doc, SYSTEM, found.there, found.items, found.options, label, build, after)
    return out


def _system(ifc):
    """What makes electricity in one system, whoever put it."""
    ifc.set_solar_system([e.GlobalId for cls in CLASSES for e in ifc.file.by_type(cls) if kind_of(ifc, e) not in (None, pn.COLLECTOR)],
                         "pt" if lang() == "pt" else "en")


# ---------------------------------------------------------------- as it is

@dataclass
class Panel:
    guid: str
    name: str
    kind: str
    p: dict                         # solar_params
    roof: str = ""                  # the roof it is on; "": none
    lit: float = 1.0
    sun: float = None               # kWh/m² a year on it; None: not known
    energy: float = None            # kWh a year; None: not known


@dataclass
class Report:
    latitude: float = None
    sun: float = None
    use: float = None
    water: float = None
    panels: list = field(default_factory=list)      # [Panel]: panels and collectors
    others: list = field(default_factory=list)      # …the inverters and batteries
    faults: list = field(default_factory=list)      # [(code, guid)]
    missing: list = field(default_factory=list)

    def of(self, kind):
        return [x for x in self.panels if x.kind == kind]

    def energy(self, kind):
        """kWh a year of a kind; None: not known of them all."""
        those = self.of(kind)
        return sum(x.energy for x in those) if those and all(x.energy is not None for x in those) else None

    @property
    def power(self):
        """kW of the panels; None: nobody said of them all."""
        those = self.of(pn.PANEL)
        return sum(x.p["power"] for x in those) / 1000.0 if those and all(x.p["power"] for x in those) else None


def report(doc):
    """The solar energy as it is now, whoever put it, kept until the project changes. Changes nothing."""
    kept = _KEPT.get(doc, "report")
    if kept is not Kept.MISS:
        return kept
    out = Report(*climate_of(doc))
    for o, _e, kind in mm.elements(doc, SYSTEM):
        p = doc.ifc.solar_params(o.id)
        (out.others if kind in pn.WALL else out.panels).append(Panel(o.id, o.name or "", kind, p))
    if not out.panels and not out.others:
        return _KEPT.put(doc, out, "report")
    out.panels.sort(key=lambda x: (x.kind, _tail(x.name), x.name, x.guid))
    out.water = water_energy(doc) if out.of(pn.COLLECTOR) else None
    lat = out.latitude
    if lat is not None and out.sun and odd_sun(lat, out.sun):
        out.missing.append("odd_sun")
        out.sun = None
    out.missing += [k for k, v in (("latitude", lat), ("sun", out.sun)) if not v and not (k == "sun" and "odd_sun" in out.missing)]
    if out.of(pn.PANEL):
        out.missing += ["use"] if not out.use else []
        out.missing += ["power"] if out.power is None else []
    if out.of(pn.COLLECTOR) and not out.water:
        out.missing.append("water")
    mine = [x.guid for x in out.panels]
    planes = faces(doc, lat if lat is not None else 0.0, 0.0, set(mine))[0] if mine else []
    planes += _walked(doc, planes) if mine else []
    for x in out.panels:
        x.roof = _roof_under(x, planes)
        out.faults += [("loose", x.guid)] if not x.roof else []
    if lat is not None and mine:
        shade = _shader(doc, lat, min(float(x.p["at"][2]) for x in out.panels) - 0.5)
        for x, there in zip(out.panels, shade([tuple(x.p["at"]) for x in out.panels])):
            year = sky.Year(lat, out.sun or 0.55 * sum(h * n for h, n in zip(sky.above(lat), sky.LONG)), x.p["tilt"], x.p["azimuth"])
            straight = sum(year.beam.values()) or 1.0
            x.lit = sum(v * there.get(key, 1.0) for key, v in year.beam.items()) / straight
            if x.lit < pn.LIT:
                out.faults.append(("shaded", x.guid))
            if out.sun:
                x.sun = year.total(there)
                x.energy = energy_of(x.kind, x.p, x.sun) if x.kind == pn.COLLECTOR or x.p["power"] else None
    if out.of(pn.PANEL) and not any(x.kind == pn.INVERTER for x in out.others):
        out.faults.append(("no_inverter", ""))
    return _KEPT.put(doc, out, "report")


def _walked(doc, planes):
    """The flat roof people go on, which `faces` leaves out: a panel there is on a roof all the same."""
    from .mep_supply import flat_roof
    slab = flat_roof(doc)
    if slab is None or mep.settings(doc)["terrace"] != "yes":
        return []
    p = slab[0].representative_point()
    return [pn.Face("terrace", slab[0], (p.x, p.y, float(slab[1])), 0.0, 180.0, True)]


def _on(face, p):
    """Whether a panel as it is (solar_params) lies on a roof's plane."""
    at = np.asarray(p["at"], float)
    high = float(_height(face, at[None, :])[0])
    most = pn.LIFT + p["size"][1] * math.sin(math.radians(p["tilt"])) + NEAR if face.flat else NEAR
    return face.ring.buffer(0.05).contains(Point(*at[:2])) and -0.05 <= high <= most


def _roof_under(x, planes):
    return next((f.id or "roof" for f in planes if _on(f, x.p)), "")


def _tail(name):
    tail = re.search(r"(\d+)$", name or "")
    return int(tail.group(1)) if tail else 0


def groups(found, kind):
    """[([Panel], tilt, azimuth, roof)] of a kind: those on the same roof that face the same way, the most first."""
    out = {}
    for x in found.of(kind):
        out.setdefault((x.roof, round(x.p["tilt"]), round(x.p["azimuth"]) % 360), []).append(x)
    return sorted(((those, tilt, azimuth, roof) for (roof, tilt, azimuth), those in out.items()), key=lambda g: (-len(g[0]), g[3], g[2]))


SYSTEM = mm.register(mm.System("solar", STAMP, CLASSES, kind_of, place, lambda doc, options: plan(doc, **options), apply, tidy=_system))
