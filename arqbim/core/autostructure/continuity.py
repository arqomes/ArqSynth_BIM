"""(0.691) The vertical continuity of a structure as it is (docs/ARQSYNTH_AUTOSTRUCTURE.md §6): whichever way its
columns were made — by AutoStructure, by the proposal from the walls, one by one —, each column that does not
start at the lowest level must have under it a column, or a load-bearing wall. Geometry only: what holds a column
up is not sized here."""

import math
from dataclasses import dataclass, field

ALIGNED = 0.05          # m: columns this near in plan are one over the other
NEAR = 0.60             # m: this near, it is the same line of columns, out of place (said: how much)
JOINT = 0.60            # m: from a column's foot down to the top of what holds it (a slab's and a beam's depth)


@dataclass
class Standing:
    key: str
    xy: tuple
    base: float
    top: float


@dataclass
class Under:
    """A wall that may hold a column: its axis, thickness, levels, and whether it is load-bearing."""
    a: tuple
    b: tuple
    thickness: float
    base: float
    top: float
    bearing: bool = False


@dataclass
class Found:
    key: str
    code: str                   # "planted": nothing under it | "offset": a column under it, out of place
    level: str
    data: dict = field(default_factory=dict)


def _on_wall(xy, wall):
    ax, ay = wall.a
    dx, dy = wall.b[0] - ax, wall.b[1] - ay
    length = math.hypot(dx, dy)
    if length < 1e-9:
        return False
    along = ((xy[0] - ax) * dx + (xy[1] - ay) * dy) / length
    across = abs((xy[0] - ax) * dy - (xy[1] - ay) * dx) / length
    return -ALIGNED <= along <= length + ALIGNED and across <= wall.thickness / 2 + ALIGNED


def check(columns, walls=()):
    """[Found] of the columns with nothing, or nothing in place, under them — those standing at the lowest level
    of all are the foundation's (not looked at here)."""
    if not columns:
        return []
    lowest = min(c.base for c in columns)
    out = []
    for column in sorted(columns, key=lambda c: (c.base, c.xy, c.key)):
        if column.base <= lowest + ALIGNED:
            continue
        under = [c for c in columns if c is not column and c.base < column.base - ALIGNED
                 and column.base - JOINT <= c.top <= column.base + ALIGNED]
        nearest = min((math.dist(c.xy, column.xy) for c in under), default=None)
        if nearest is not None and nearest <= ALIGNED:
            continue
        if any(w.bearing and w.base < column.base - ALIGNED and column.base - JOINT <= w.top <= column.base + ALIGNED
               and _on_wall(column.xy, w) for w in walls):
            continue
        if nearest is not None and nearest <= NEAR:
            out.append(Found(column.key, "offset", "warning", {"distance": round(nearest, 3)}))
        else:
            out.append(Found(column.key, "planted", "error", {}))
    return out
