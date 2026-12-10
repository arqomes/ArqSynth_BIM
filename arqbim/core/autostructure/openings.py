"""(0.694) What a slab is opened for: the plan of a stair's flights and of an elevator's shaft, in the element's own
frame, and which slabs each goes through. Pure geometry: the model (model/autostructure.py) reads the stairs and
the elevators of the project and puts these plans where they are; the generator (layout.py) takes them out of the
slabs.

A stair opens the slab it reaches: its flights and the landings between them — the whole of its plan, so that
nobody walks up into the slab —, the last flight only up to its last riser (past it the flight rests on the
slab). The headroom under the slab is not measured: the opening is not made shorter where there would be room
to stand (docs/ARQSYNTH_AUTOSTRUCTURE.md §5.3, a value to confirm)."""

from shapely.geometry import Polygon
from shapely.ops import unary_union

from .. import stairs as core_stairs

STRINGER = 0.10                 # m: the room of a steel stair's stringer (a channel's flange) at each side
REACH = 0.05                    # m: a stair whose top is this near a slab's level reaches that slab
ABOVE = 0.50                    # m: a slab this far over where a stair or a shaft starts is gone through by it
CLOSE = 0.08                    # m: the pieces of a stair this near each other are opened as one (a U's well)
LEAST = 0.01                    # m²: an opening smaller than this in a slab is none


def stair_rings(form, rise, width, going, turn="left", side=0.0):
    """Plan rings [((x, y), …)] in the stair's own frame (its foot at 0, 0, going along +x) of what the slab it
    reaches is opened for. side: more room at each side of its flights (a steel stair's stringers)."""
    out = []
    for piece in core_stairs.layout(form, rise, width, going, turn):
        if piece[0] != "flight":
            out.append(tuple((float(x), float(y)) for x, y in core_stairs.footprint([piece], width, going)[0]))
            continue
        _kind, (ox, oy), (dx, dy), n, h, z = piece
        last = z + n * h > rise - 1e-6                  # (the flight that reaches the floor above)
        length = (n - 1) * going + (0.0 if last else core_stairs.BEARING)
        if length <= 0.0:
            continue
        lx, ly, w = -dy, dx, width / 2.0 + side
        out.append(((ox + lx * w, oy + ly * w), (ox - lx * w, oy - ly * w),
                    (ox - lx * w + dx * length, oy - ly * w + dy * length),
                    (ox + lx * w + dx * length, oy + ly * w + dy * length)))
    return out


def shaft_ring(width, depth, wall):
    """An elevator shaft's outer outline in its own frame (its inside's front left corner at 0, 0)."""
    return ((-wall, -wall), (width + wall, -wall), (width + wall, depth + wall), (-wall, depth + wall))


def goes_through(void, level):
    """Whether what starts at void.base and reaches void.top goes through a slab whose top is at `level`."""
    return void.base + ABOVE < level and void.top > level - REACH


def region(void):
    """The plan a slab is opened for (a shapely polygon, or several), its pieces as one and with no island left
    inside; None when there is none."""
    parts = []
    for ring in void.rings:
        if len(ring) < 3:
            continue
        part = Polygon(ring)
        part = part if part.is_valid else part.buffer(0)
        if not part.is_empty:
            parts.append(part)
    if not parts:
        return None
    whole = unary_union(parts).buffer(CLOSE, join_style="mitre", mitre_limit=5.0) \
        .buffer(-CLOSE, join_style="mitre", mitre_limit=5.0)
    filled = unary_union([Polygon(g.exterior) for g in getattr(whole, "geoms", [whole])
                          if g.geom_type == "Polygon" and not g.is_empty])
    return None if filled.is_empty else filled
