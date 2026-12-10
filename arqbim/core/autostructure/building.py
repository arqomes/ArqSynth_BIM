"""(0.691) A building as AutoStructure's generator reads it: its storeys from the lowest, each with its straight
walls (axis, thickness, openings along it), its rooms (outline, use) and the columns that are there. Plain data."""

from dataclasses import dataclass, field

# the uses a column may not stand free in: ways through, stairs, where cars move (docs §4 — configurable later)
KEPT_CLEAR = ("circulacao", "entrada", "escada", "garagem")


@dataclass
class Wall:
    key: str
    a: tuple                    # axis start (x, y)
    b: tuple                    # axis end (x, y)
    thickness: float
    external: bool = False
    openings: tuple = ()        # ((s0, s1) m along the axis from a, …): doors and windows


@dataclass
class Room:
    key: str
    name: str
    use: str
    outline: tuple              # ((x, y), …)
    zone: str = ""              # the architect's word over the use's: "forbidden" (no column free in it) | "allowed"


@dataclass
class Standing:
    """A column that is there and stays where it is: the architect's own, a locked one, one moved by hand."""
    key: str
    xy: tuple
    storey: int
    x_dir: tuple = (1.0, 0.0)
    why: str = "existing"       # "existing" | "locked" | "by_hand"


@dataclass
class Zone:
    """A zone drawn or given by the architect: where no column goes ("forbidden"), or where one is wanted
    ("preferred"). storey: its index, or None (every storey)."""
    kind: str
    outline: tuple
    storey: int = None


@dataclass
class Void:
    """(0.694) What goes up through the slabs: a stair (its flights, in plan), an elevator's shaft."""
    key: str
    kind: str                   # "stair" | "elevator"
    name: str
    rings: tuple                # (((x, y), …), …): the plan the slabs it goes through are opened for
    base: float                 # m: where it starts
    top: float                  # m: where it reaches


@dataclass
class Storey:
    key: str
    name: str
    level: float
    height: float
    walls: list = field(default_factory=list)
    rooms: list = field(default_factory=list)
    unread: int = 0             # walls not read: curved ones, low ones
