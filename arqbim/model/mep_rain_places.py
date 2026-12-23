"""(0.741) Where a downpipe can go down on a building (docs/ARQSYNTH_AUTOMEP.md §7-P): against its walls, or against a column where
there is no wall; clear of doors and windows; not through a lower roof; by a balcony's slab only when there is nowhere else.

Read from the model once for each plan; nothing is changed here."""

import math
from dataclasses import dataclass, field

import numpy as np
from shapely import prepare
from shapely.geometry import LineString, Point
from shapely.ops import nearest_points, unary_union

from ..core.mep import rain as rn
from . import autostructure as au
from . import mep_water as mw
from . import rain_calc
from .kept import Kept

OPENING = 0.12                      # m: from a door or window to the pipe's axis, at the least
FRONT = 0.45                        # m: how far out of its wall an opening is kept clear
BESIDE = 0.30                       # m: …and around one that is in no straight wall
UNDER_FLOOR = 0.45                  # m: a pipe that goes back to a lower storey's face does it this much under its ceiling's level
HANGS = 3.0                         # what a storey costs where the pipe has no wall behind it
CROSSES = 6.0                       # …and a slab it goes through
ELSEWHERE = 1.0                     # …and being away from the building's corners
GLAZED = 4.0                        # …and a storey where it goes in front of glass
# what a pipe is not stopped by: what is looked at apart (walls, openings, slabs, roofs), what has no body, and the finishes of a wall
PASSED = ("IfcWall", "IfcCurtainWall", "IfcDoor", "IfcWindow", "IfcSlab", "IfcRoof", "IfcCovering", "IfcSpace", "IfcSpatialZone", "IfcSite", "IfcBuilding",
          "IfcGeographicElement", "IfcAnnotation", "IfcOpeningElement", "IfcVirtualElement", "IfcGrid", "IfcDistributionChamberElement", "IfcWasteTerminal")
LEAST_DOWN = 0.60                   # m: a shorter downpipe is none
_KEPT = Kept()


@dataclass
class Down:
    """A downpipe's way."""
    points: list                    # [(x, y, z)] from where it leaves its outlet to the ground
    cost: float = 0.0
    corner: bool = False            # it is beside a corner of the building, or a column
    shift: float = 0.0              # m: the most it moves aside
    crosses: list = field(default_factory=list)         # the slabs it goes through
    hangs: int = 0                  # storeys where it has nothing behind it


def _convex(poly):
    """The corners of a plan that stick out."""
    out = []
    for g in getattr(poly, "geoms", [poly]):
        if g.geom_type != "Polygon" or g.is_empty:
            continue
        ring = [np.asarray(p[:2]) for p in g.exterior.coords[:-1]]
        turn = 1.0 if g.exterior.is_ccw else -1.0
        for before, at, after in zip(ring[-1:] + ring[:-1], ring, ring[1:] + ring[:1]):
            u, v = at - before, after - at
            bend = float(u[0] * v[1] - u[1] * v[0]) * turn
            if bend > 0.5 * float(np.linalg.norm(u) * np.linalg.norm(v)):
                out.append(at)
    return np.asarray(out).reshape(-1, 2)


class Site:
    """The building's faces, storey by storey."""

    def __init__(self, doc):
        building = au.read(doc)
        self.levels = [(s.key, float(s.level), float(s.height)) for s in building.storeys]
        self.faces, self.corners, self.openings, self.posts, self.glass = [], [], [], [], []
        self.slabs, self.things, self.roofs = [], [], []
        columns, others, holes, glass = [], {}, [], []
        index = {key: k for k, (key, _z, _h) in enumerate(self.levels)}
        from .mep_reuse import pieces
        ours = {p.guid for p in pieces(doc) if p.state == "free"}       # (0.743: made again with the downpipes)
        for o in sorted(doc.objects.values(), key=lambda o: str(o.id)):
            if not getattr(o, "is_bim", False) or getattr(o, "mesh", None) is None or not len(o.mesh.tris) or o.mesh.bounds() is None:
                continue
            lo, hi = o.mesh.bounds()
            if o.ifc_class == "IfcColumn":
                columns.append((float(lo[2]), float(hi[2]), mw._shadow(o.mesh)))
            if o.ifc_class in ("IfcDoor", "IfcWindow"):
                holes.append((float(lo[2]), float(hi[2]), o))
            elif o.ifc_class == "IfcCurtainWall":
                glass.append((float(lo[2]), float(hi[2]), o))
            if o.ifc_class == "IfcSlab":
                self.slabs.append((o.id, float(lo[2]), float(hi[2]), o))
            elif o.ifc_class == "IfcRoof":
                self.roofs.append((o.id, float(lo[2]), float(hi[2]), o))
            elif not o.ifc_class.startswith(PASSED) and not (o.ifc_class.startswith("IfcPipe") and _of_rain(doc.ifc, o.id)) and o.id not in ours:
                self.things.append((o.id, o))
            elif o.storey in index and (o.ifc_class == "IfcCurtainWall" or o.ifc_class.startswith("IfcWall") and doc.ifc.kind_of(o.id) != "wall"):
                others.setdefault(index[o.storey], []).append(mw._shadow(o.mesh))
            if o.storey in index and o.ifc_class.startswith(("IfcWall", "IfcCurtainWall")):     # (a wall of two storeys is a face of both)
                for k in range(index[o.storey] + 1, len(self.levels)):
                    if hi[2] > self.levels[k][1] + 1.0:
                        others.setdefault(k, []).append(mw._shadow(o.mesh))
        for k, s in enumerate(building.storeys):
            walls = [mw._strip(w, 0.0, math.dist(w.a, w.b), w.thickness / 2) for w in s.walls]
            whole = unary_union([*(g.buffer(0.01) for g in walls), *(mw._polygon(r.outline).buffer(0.01) for r in s.rooms), *others.get(k, ())])
            whole = whole.buffer(-0.01, join_style=2).simplify(0.01)
            posts = [g for z0, z1, g in columns if z0 < s.level + 1.0 and z1 > s.level + 1.5 and not whole.covers(g)]
            self.posts.append(unary_union(posts) if posts else None)
            self.corners.append(_convex(whole))
            self.faces.append(unary_union([whole, *posts]) if posts else whole)
            here = [mw._strip(w, x0, x1, w.thickness / 2 + FRONT) for w in s.walls for x0, x1 in w.openings]
            known, here = unary_union(here), list(here)
            for z0, z1, o in holes:                         # (those of a curved wall, and of whatever else the walls' own do not say)
                if z0 < s.level + s.height - 0.1 and z1 > s.level + 0.1:
                    shape = mw._shadow(o.mesh)
                    if not known.covers(shape.centroid):
                        here.append(shape.buffer(BESIDE))
            self.openings.append(here)
            self.glass.append([mw._shadow(o.mesh).buffer(FRONT) for z0, z1, o in glass if z0 < s.level + s.height - 0.1 and z1 > s.level + 0.1])
        for shape in (g for g in self.faces if not g.is_empty):
            prepare(shape)
        self.boxes = np.asarray([np.concatenate(o.mesh.bounds()) for _g, o in self.things], float).reshape(-1, 6)
        self.shadows, self.planes = {}, rain_calc.roofs(doc).planes
        self.cover = mw._cover(doc, [_Z(z) for _g, z, _h in self.levels], self.faces[0]) if self.levels else None

    @property
    def street(self):
        return self.cover.street if self.cover is not None else 0.0

    def level_of(self, z):
        """The place of the storey under an eave at this height, None: there is none."""
        return next((k for k in range(len(self.levels) - 1, -1, -1) if self.levels[k][1] < z - 1.0 and not self.faces[k].is_empty), None)

    def ground(self, at):
        found = self.cover.earth(at)
        return self.street if found is None else float(found)

    def walls_beside(self, z):
        """[(the walls of a storey a gutter at this height cannot be in, whether they go on up past it)]."""
        return [(face, base + tall > z + 0.30) for (_key, base, tall), face in zip(self.levels, self.faces)
                if base - 0.10 <= z and base + tall > z - 0.10 and not face.is_empty]

    def hit(self, k, at, way, most):
        """m from a point to the storey's face along `way`, None: nothing within `most`."""
        face, p = self.faces[k], Point(*at)
        if face.is_empty:
            return None
        if face.contains(p):
            return 0.0
        found = LineString([tuple(at), (at[0] + way[0] * most, at[1] + way[1] * most)]).intersection(face)
        return None if found.is_empty else float(p.distance(found))

    def by_corner(self, k, at):
        """Whether a point of a storey's face is beside a corner of the building, or on a column."""
        if self.posts[k] is not None and self.posts[k].distance(Point(*at)) < 0.02:
            return True
        return bool(len(self.corners[k])) and float(np.linalg.norm(self.corners[k] - np.asarray(at), axis=1).min()) <= rn.BY_CORNER

    def corner_spots(self, k, a, b, back):
        """[m from a] of the places on a line a → b that look, along `back`, just inside the corners of a storey's plan."""
        d = np.subtract(b[:2], a[:2])
        long = float(np.linalg.norm(d))
        d, out = d / long, []
        for p in self.corners[k]:
            v = p - np.asarray(a[:2])
            if -0.05 <= float(v @ np.asarray(back)) <= rn.MOST_OUT:
                out += [float(v @ d) - rn.OFF_CORNER, float(v @ d) + rn.OFF_CORNER]
        if self.posts[k] is not None:
            for g in getattr(self.posts[k], "geoms", [self.posts[k]]):
                v = np.asarray(g.centroid.coords[0]) - np.asarray(a[:2])
                if -0.05 <= float(v @ np.asarray(back)) <= rn.MOST_OUT:
                    out.append(float(v @ d))
        return out

    def _shadow(self, guid, o):
        if guid not in self.shadows:
            self.shadows[guid] = mw._shadow(o.mesh)
            prepare(self.shadows[guid])
        return self.shadows[guid]

    def down(self, top, back, turn_z, radius, roof=""):
        """The Down of a pipe that starts at `top` (x, y, z) and may go back towards `back` (x, y) under `turn_z`, or None: there is no way there.
        roof: the one it comes from."""
        k, at, back = self.level_of(top[2]), np.asarray(top[:2], float), np.asarray(back, float)
        if k is None:
            return None
        out, off, legs, high, glazed = Down([tuple(map(float, top))]), rn.OFF_WALL + radius, [], float(top[2]), 0
        for j in range(k, -1, -1):
            _key, z, tall = self.levels[j]
            if j < k and z + tall < self.street + 0.5:      # (under the ground)
                break
            dist = self.hit(j, at, back, rn.MOST_OUT + off)
            if dist is None:
                if j == k:
                    return None
                out.hangs += 1
            else:
                go = dist - off
                if go < -0.02:                              # (the building is wider there)
                    return None
                if go > rn.STRAIGHT:
                    turn = float(turn_z) if j == k else z + tall - UNDER_FLOOR
                    if j < k and (go > rn.SHIFT * 2 * radius or turn - go < z + 0.30):
                        out.hangs += 1
                    elif turn - go < z + 0.30:
                        return None
                    else:
                        there = at + back * go
                        legs.append((at, high, turn - go))
                        out.points += [(*map(float, at), turn), (*map(float, there), turn - go)]
                        out.shift, at, high = max(out.shift, go), there, turn
                if j == k:
                    out.corner = self.by_corner(j, at + back * off)
            if any(o.distance(Point(*at)) < OPENING for o in self.openings[j]):
                return None
            glazed += any(g.contains(Point(*at)) for g in self.glass[j])
        ground = self.ground(at)
        if out.points[-1][2] - ground < LEAST_DOWN:
            return None
        legs.append((at, high, ground))
        for at_, z1, z0 in legs:
            if not self._free(at_, z1, z0, radius, roof, out):
                return None
        out.points.append((*map(float, at), float(ground)))
        out.cost = out.hangs * HANGS + len(out.crosses) * CROSSES + glazed * GLAZED + (0.0 if out.corner else ELSEWHERE)
        return out

    def _free(self, at, high, low, radius, roof, out):
        """Whether a pipe may stand between two heights; the slabs it goes through are put down."""
        p = Point(*at)
        for plane in self.planes:                           # (a lower roof, or a lower part of its own)
            if plane.ring.distance(p) < radius and low + 0.10 < plane.height(at) < high - 0.30:
                return False
        for guid, z0, z1, o in self.roofs:
            if guid != roof and z0 < high - 0.30 and z1 > low + 0.10 and not any(q.roof == guid for q in self.planes) \
                    and self._shadow(guid, o).distance(p) < radius:
                return False
        b = self.boxes
        near = (b[:, 0] - radius < at[0]) & (b[:, 3] + radius > at[0]) & (b[:, 1] - radius < at[1]) & (b[:, 4] + radius > at[1]) \
            & (b[:, 2] < high) & (b[:, 5] > low + 0.02)
        if any(self._shadow(*self.things[k]).distance(p) < radius for k in np.flatnonzero(near)):
            return False
        out.crosses += [guid for guid, z0, z1, o in self.slabs if guid != roof and z0 > low + 0.05 and z1 < high and guid not in out.crosses
                        and self._shadow(guid, o).distance(p) < radius]
        return True


@dataclass
class _Z:
    z: float


def site(doc):
    """The Site of the project as it is, kept until it changes."""
    kept = _KEPT.get(doc, "site")
    return kept if kept is not Kept.MISS else _KEPT.put(doc, Site(doc), "site")


def clear_of(site, eave, s0, s1):
    """([(from, to)] of a piece of an eave where a gutter can hang, m of it against a wall that goes on up, m of it inside the wall under it)."""
    d, out = np.subtract(eave.b, eave.a)[:2] / eave.length, np.asarray(eave.out)
    at = lambda s: tuple(np.asarray(eave.a[:2]) + d * s + out * 0.08)                          # noqa: E731
    left, lost = LineString([at(s0), at(s1)]), [0.0, 0.0]
    for face, goes_up in sorted(site.walls_beside(eave.a[2]), key=lambda w: not w[1]):
        now = left.difference(face)
        lost[0 if goes_up else 1] += left.length - now.length
        left = now
    found = []
    for g in getattr(left, "geoms", [left]):
        if not g.is_empty and g.length > 1e-6:
            spots = sorted(float((np.asarray(p[:2]) - np.asarray(at(0.0))) @ d) for p in (g.coords[0], g.coords[-1]))
            found.append((spots[0], spots[1]))
    return sorted(found), lost[0], lost[1]


def _of_rain(ifc, guid):
    return ifc.kind_of(guid) in ("gutter", "downpipe") or ifc.system_of(guid) in ("rain", "reuse")


def parapets(doc, ring, z):
    """The walls that stand on a flat roof, or go up past it by its edge (shapely), None: there are none."""
    around, out = ring.buffer(0.35), []
    for o in doc.objects.values():
        if getattr(o, "is_bim", False) and o.ifc_class.startswith("IfcWall") and getattr(o, "mesh", None) is not None and o.mesh.bounds() is not None:
            lo, hi = o.mesh.bounds()
            if lo[2] < z + 0.10 and hi[2] > z + 0.10:
                shape = mw._shadow(o.mesh)
                if around.intersects(shape):
                    out.append(shape)
    return unary_union(out) if out else None


def nearest(shape, at):
    """The point of a shape nearest to one."""
    return tuple(nearest_points(shape, Point(*at))[0].coords[0][:2])
