"""(0.746) The technical zones over the model while their panel is open (ui/mep_zones.py): in a plan, those of its storey — a light fill, a dashed
outline, the name on it —; in 3D every one of them, from its foot to its top. Nothing of the project: they go with the panel."""

from dataclasses import dataclass

import numpy as np
import pygfx as gfx
import shapely

LIFT = 0.012                        # m over the floor (the rooms' fill under it)
UNDER = 0.05


@dataclass(frozen=True)
class Shape:
    """A zone as it is drawn."""
    id: str
    outline: tuple
    low: float
    high: float
    colour: str                     # "#rrggbb"
    words: str
    chosen: bool = False


def on_storey(shape, level, top, lowest):
    """Whether a plan of the storey between these two heights shows it: what is under the ground, the lowest storey's plan."""
    return shape.low < top - UNDER and shape.high > level + UNDER or lowest and shape.high <= level + UNDER


def objects(shapes, plan, z, mat, f32, ink, overlay):
    """[gfx objects] of these shapes; plan: flat at `z`, else as boxes. mat, f32, ink, overlay: the viewport's own ways of making them."""
    out = []
    for s in shapes:
        poly = shapely.Polygon(s.outline).buffer(0)
        poly = max(getattr(poly, "geoms", [poly]), key=lambda g: g.area)
        if poly.is_empty:
            continue
        ring = [np.asarray(p[:2], float) for p in poly.exterior.coords[:-1]]
        at = lambda p, h: (float(p[0]), float(p[1]), h)                            # noqa: E731
        tris = [list(g.exterior.coords)[:3] for g in shapely.constrained_delaunay_triangles(poly).geoms]
        faces, segs = [], []
        for h in ((z,) if plan else (s.low, s.high)):
            faces += [at(p, h) for tri in tris for p in tri]
            segs += [at(p, h) for a, b in zip(ring, ring[1:] + ring[:1]) for p in (a, b)]
        if not plan:
            segs += [at(p, h) for p in ring for h in (s.low, s.high)]
            for a, b in zip(ring, ring[1:] + ring[:1]):
                faces += [at(a, s.low), at(b, s.low), at(b, s.high), at(a, s.low), at(b, s.high), at(a, s.high)]
        n = len(faces) // 3
        over = overlay if plan else dict(depth_write=False)
        fill = gfx.Mesh(gfx.Geometry(positions=f32(faces), indices=np.arange(n * 3, dtype=np.int32).reshape(n, 3)), mat(
            gfx.MeshBasicMaterial, color=s.colour, opacity=0.34 if s.chosen else 0.16, alpha_mode="blend", side="both", **over))
        fill.render_order = 1
        out.append(fill)
        out.append(gfx.Line(gfx.Geometry(positions=f32(segs)), mat(
            gfx.LineSegmentMaterial, thickness=3.0 if s.chosen else 1.8, color=s.colour, aa=True, dash_pattern=() if s.chosen else (6, 4), **overlay)))
        if s.words:
            middle = poly.centroid if poly.contains(poly.centroid) else poly.representative_point()
            small = plan and min(poly.minimum_rotated_rectangle.bounds[2] - poly.minimum_rotated_rectangle.bounds[0], 9.0) < 1.5
            top = max(p[1] for p in ring)
            label = gfx.Text(text=s.words, font_size=12, screen_space=True, anchor="bottom-center" if small or not plan else "middle-center",
                             anchor_offset=4, material=mat(gfx.TextMaterial, color=ink(s.colour), weight_offset=200, **overlay))
            label.local.position = (float(middle.x), float(top if small else middle.y), z if plan else s.high)
            label.render_order = 2
            out.append(label)
    return out