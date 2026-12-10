"""(0.698) AutoTileLayout — where a tiled finish's pattern starts (docs/ARQSYNTH_AUTOFINISHING.md §4.11, pedido
§18.3–18.4): candidate starts made (a quarter of the repeat apart, centred on the surface — a joint or a piece's
middle on its axes —, and on what it is to be aligned with: a door's or a piece of equipment's axis, a door's
threshold), each laid by core/tiling and measured (whole pieces, cut pieces, the narrowest cut, the pieces to buy
and what is left over, how symmetric it is, what it is aligned with), the obligatory restriction checked first (no
cut narrower than the finish's minimum), then the best for the priority asked.

Pure geometry: no project here. A surface is a plane polygon; an anchor a plane point with the direction along
which it is to be aligned. Nothing is guessed about a product: the pieces to buy are whole pieces (a cut one counts
whole), as the quantities say — no breakage, no packs."""

import math
from dataclasses import dataclass, field

import numpy as np
from shapely.geometry import Polygon

from .. import tiling as tl

CONTINUITY = "continuidade"
PRIORITIES = (CONTINUITY, "desperdicio", "cortes", "simetrica", "porta", "equipamento", "visual")
ANCHORED = ("porta", "equipamento")
NAMES = {"continuidade": ("Continuidade entre compartimentos", "Continuity between rooms"),
         "desperdicio": ("Menor desperdício", "Least waste"),
         "cortes": ("Menor número de cortes", "Fewest cuts"),
         "simetrica": ("Paginação simétrica", "Symmetric layout"),
         "porta": ("Alinhada com as portas", "Aligned with the doors"),
         "equipamento": ("Alinhada com o equipamento", "Aligned with the equipment"),
         "visual": ("Melhor composição visual", "Best visual composition")}
TOLERANCE = 0.001               # m: a joint or a piece's middle this close to an axis is on it
PARALLEL = 0.999                # |cos|: an anchor's direction is one of the pattern's axes


@dataclass(frozen=True)
class Anchor:
    """Something a layout may be aligned with: the line through `point` across `along` (a door's axis, a
    washbasin's) on a joint or a piece's middle; `threshold`: also the line through it along `along` (a door's
    threshold) on a joint — a whole row starts there."""
    kind: str                   # "porta" | "equipamento"
    point: tuple
    along: tuple                # unit, in the plane
    name: str = ""
    threshold: bool = False


@dataclass
class Option:
    origin: tuple               # the pattern's origin (plane)
    pieces: int
    whole: int
    cut: int
    narrow: int                 # cut pieces narrower than the finish's minimum
    narrowest: float            # m (inf: no cut)
    laid: float                 # m²
    buy: float                  # m²: every piece whole
    symmetry: float             # m: how far the surface's centre lines are from a joint or a piece's middle (0: on)
    aligned: dict = field(default_factory=dict)     # kind → how many of its anchors it is aligned with
    sill: int = 0               # door thresholds with a joint on them
    centred: bool = False       # made as a centred start

    @property
    def waste(self):
        return max(0.0, self.buy - self.laid)

    def as_dict(self):
        return {"pieces": self.pieces, "whole": self.whole, "cut": self.cut, "narrow": self.narrow,
                "narrowest": None if math.isinf(self.narrowest) else round(self.narrowest, 4),
                "laid": round(self.laid, 4), "buy": round(self.buy, 4), "waste": round(self.waste, 4),
                "symmetry": round(self.symmetry, 4), "aligned": dict(self.aligned), "sill": self.sill,
                "origin": [round(float(c), 4) for c in self.origin]}


@dataclass
class Choice:
    option: Option
    priority: str               # the one asked
    used: str                   # the one it was chosen by (a door's asked with no door: «simetrica»)
    restriction_met: bool       # no cut narrower than the minimum (else: the best there was, said)
    anchors: int                # of the kind asked
    options: int                # how many starts were compared

    def as_dict(self):
        return dict(self.option.as_dict(), priority=self.priority, used=self.used,
                    restriction_met=self.restriction_met, anchors=self.anchors, compared=self.options)


def _off(value, size):
    """How far `value` is from a joint or a piece's middle of a row of pieces `size` long starting at 0."""
    half = size / 2.0
    r = value % half if half > 1e-12 else 0.0
    return min(r, half - r)


def _buy(result):
    out = 0.0
    for p in result.pieces:
        size = result.kinds.get(p.kind)
        if isinstance(size, (tuple, list)) and len(size) == 2:
            out += float(size[0]) * float(size[1])
        elif size:
            out += float(size)
        else:
            out += p.area
    return out


class Surface:
    """A plane polygon to be tiled with layout `d`, the anchors it may be aligned with; `fixed_v`: the rows' start
    across (a wall's: from the floor) — only the start along the rows is chosen."""

    def __init__(self, outline, d, holes=(), anchors=(), fixed_v=None):
        self.d = tl.layout(d)
        self.poly = Polygon(outline, [list(h) for h in holes]).buffer(0)
        if self.poly.geom_type == "MultiPolygon":
            self.poly = max(self.poly.geoms, key=lambda g: g.area)
        self.outline = [tuple(c) for c in list(self.poly.exterior.coords)[:-1]]
        self.holes = [[tuple(c) for c in list(h.coords)[:-1]] for h in self.poly.interiors]
        self.anchors = list(anchors)
        self.fixed_v = fixed_v
        (self.ux, self.uy), (self.vx, self.vy) = tl.pattern_axes(self.d)
        self.pw, self.ph = tl.kinds_of(self.d)["A"]
        self.rw, self.rh = tl.repeat(self.d)
        pts = np.asarray(self.poly.exterior.coords, dtype=float)
        us, vs = pts @ (self.ux, self.uy), pts @ (self.vx, self.vy)
        self.lo, self.hi = (float(us.min()), float(vs.min())), (float(us.max()), float(vs.max()))
        # (its box's middle, in the pattern's frame: what makes the sides' cuts equal — not the centroid)
        self.centre = ((self.lo[0] + self.hi[0]) / 2.0, (self.lo[1] + self.hi[1]) / 2.0)
        self._done = {}

    @property
    def tileable(self):
        return self.d["pattern"] != "continuo" and not self.poly.is_empty and self.poly.area > 1e-4

    def _uv(self, point):
        return (point[0] * self.ux + point[1] * self.uy, point[0] * self.vx + point[1] * self.vy)

    def _axis(self, along):
        """0: `along` is the rows' direction (u), 1: across (v), None: neither."""
        if abs(along[0] * self.ux + along[1] * self.uy) >= PARALLEL:
            return 0
        if abs(along[0] * self.vx + along[1] * self.vy) >= PARALLEL:
            return 1
        return None

    def _starts(self):
        """The candidate origins (u, v) in the pattern's frame."""
        us = {self.lo[0] + self.rw * i / 4.0 for i in range(4)}
        vs = {self.lo[1] + self.rh * j / 4.0 for j in range(4)}
        centred_u = {self.centre[0], self.centre[0] - self.pw / 2.0}
        centred_v = {self.centre[1], self.centre[1] - self.ph / 2.0}
        us |= centred_u
        vs |= centred_v
        for a in self.anchors:
            axis = self._axis(a.along)
            if axis is None:
                continue
            p = self._uv(a.point)
            size = (self.pw, self.ph)[axis]
            (us if axis == 0 else vs).update({p[axis], p[axis] - size / 2.0})
            if a.threshold:                         # (a whole row from the door's threshold)
                (vs if axis == 0 else us).add(p[1 - axis])
        if self.fixed_v is not None:
            vs = {self.fixed_v}
        out, seen = [], set()
        for u in sorted(us):
            for v in sorted(vs):
                key = (round(u % self.rw, 5), round(v % self.rh, 5))
                if key not in seen:
                    seen.add(key)
                    out.append((u, v, u in centred_u and (v in centred_v or self.fixed_v is not None)))
        return out

    def measure(self, u, v, centred=False):
        key = (round(u % self.rw, 5), round(v % self.rh, 5))
        if key in self._done:
            return self._done[key]
        origin = (u * self.ux + v * self.vx, u * self.uy + v * self.vy)
        r = tl.lay_from(self.outline, self.d, origin, self.holes)
        s = r.summary(self.d["min_cut"])
        sym = _off(self.centre[0] - u, self.pw)
        if self.fixed_v is None:
            sym += _off(self.centre[1] - v, self.ph)
        aligned, sill = {}, 0
        for a in self.anchors:
            axis = self._axis(a.along)
            if axis is None:
                continue
            p = self._uv(a.point)
            size = (self.pw, self.ph)[axis]
            if _off(p[axis] - (u, v)[axis], size) < TOLERANCE:
                aligned[a.kind] = aligned.get(a.kind, 0) + 1
            if a.threshold:
                other, osize = 1 - axis, (self.pw, self.ph)[1 - axis]
                r_ = (p[other] - (u, v)[other]) % osize
                if min(r_, osize - r_) < TOLERANCE:
                    sill += 1
        o = Option(origin, s["pieces"], s["whole"], s["cut"], s["narrow"], float(s["narrowest"]), float(s["area"]),
                   _buy(r), sym, aligned, sill, centred)
        self._done[key] = o
        return o

    def options(self):
        return [self.measure(u, v, c) for u, v, c in self._starts()]


def _key(priority, pw):
    if priority == "desperdicio":
        return lambda o: (round(o.buy, 4), o.cut, -min(o.narrowest, 1e9), round(o.symmetry, 4))
    if priority == "cortes":
        return lambda o: (o.cut, round(o.buy, 4), -min(o.narrowest, 1e9), round(o.symmetry, 4))
    if priority == "simetrica":
        return lambda o: (round(o.symmetry, 4), -min(o.narrowest, 1e9), o.cut)
    if priority in ANCHORED:
        return lambda o: (-o.aligned.get(priority, 0), -o.sill, round(o.symmetry, 4), -min(o.narrowest, 1e9), o.cut)
    # visual: no sliver (a cut under a third of a piece), symmetric, the cuts as wide as can be, then fewer cuts
    return lambda o: (min(o.narrowest, 1e9) < pw / 3.0, round(o.symmetry, 4), -min(o.narrowest, pw / 2.0), o.cut)


def choose(surface, priority):
    """The best start of a surface for a priority (Choice), or None: nothing to choose (a seamless finish)."""
    if priority not in PRIORITIES or priority == CONTINUITY or not surface.tileable:
        return None
    options = surface.options()
    if not options:
        return None
    met = [o for o in options if o.narrow == 0]
    pool = met or options                           # (the obligatory restriction first; none meets it: said)
    used = priority
    anchors = sum(1 for a in surface.anchors if a.kind == priority and surface._axis(a.along) is not None)
    if priority in ANCHORED and not anchors:
        used = "simetrica"                          # (nothing of that kind to align with: symmetric, said)
    best = min(pool, key=_key(used, min(surface.pw, surface.ph)))
    return Choice(best, priority, used, bool(met), anchors, len(options))


def compare(surface):
    """{priority: Choice} for every priority but continuity — the alternatives side by side."""
    return {p: choose(surface, p) for p in PRIORITIES if p != CONTINUITY}
