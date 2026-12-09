"""(0.677) The spaces an object takes besides its own body, and which may lie over which
(docs/ARQSYNTH_AUTOFURNISHING.md §3). An envelope is a rectangle on one side of the object's footprint, in the
object's own frame: x across its width (−w/2 … w/2), y from its front (−d/2, where one uses it from) to its back
(+d/2). The room's own zones (a door's swing, the way up to it, the front of a window) are envelopes too."""

from dataclasses import dataclass

PHYSICAL = "physical"           # what the object is
USE = "use"                     # where the person using it is
MOVE = "movement"               # what its moving parts sweep (a wardrobe's doors, a drawer)
UPKEEP = "maintenance"          # reaching it to clean, to mend
ACCESS = "access"               # the profile's approach and turning
DOOR_SWING = "door_swing"       # what a door's leaf sweeps
DOOR_APPROACH = "door_approach"  # the way up to a door, inside the room
WINDOW = "window"               # the front of a window
PATH = "path"                   # a way that must stay free
FORBIDDEN = "forbidden"         # a zone the architect closed

KINDS = (PHYSICAL, USE, MOVE, UPKEEP, ACCESS)
ZONES = (DOOR_SWING, DOOR_APPROACH, WINDOW, PATH, FORBIDDEN)
SIDES = ("front", "back", "left", "right")

NEVER, AVOID, OK = "never", "avoid", "ok"

# what may lie over what: (a, b) -> NEVER | AVOID | OK, either way round. A body over a window: by their heights
# (together_at). What is not here: OK (two use spaces not used at once, a use space over a door's swing).
_MATRIX = {
    (PHYSICAL, PHYSICAL): NEVER,
    (PHYSICAL, USE): NEVER,
    (PHYSICAL, MOVE): NEVER,
    (PHYSICAL, UPKEEP): AVOID,
    (PHYSICAL, ACCESS): NEVER,
    (PHYSICAL, DOOR_SWING): NEVER,
    (PHYSICAL, DOOR_APPROACH): NEVER,
    (PHYSICAL, PATH): NEVER,
    (PHYSICAL, FORBIDDEN): NEVER,
    (MOVE, MOVE): AVOID,
    (MOVE, DOOR_SWING): AVOID,
}


def together(a, b):
    """Whether an envelope of kind `a` may lie over one of kind `b`: NEVER, AVOID (it counts against the
    arrangement, and is said) or OK."""
    return _MATRIX.get((a, b)) or _MATRIX.get((b, a)) or OK


def over_window(height, sill, light=False):
    """A body `height` m tall in front of a window whose sill is `sill` m over the floor: taller than the sill, it
    shuts the window (NEVER); lower, it is in the way of opening and cleaning it (AVOID). A light thing one moves
    with a hand (a chair): OK."""
    if light:
        return OK
    return NEVER if height > sill + 1e-6 else AVOID


@dataclass(frozen=True)
class Envelope:
    kind: str                   # USE, MOVE, UPKEEP, ACCESS
    side: str                   # the side of the footprint it is on (SIDES)
    depth: float                # m out from that side
    trim: float = 0.0           # m left out at the back end of a left / right one (a bed's head, where its table is)
    soft: bool = False          # wanted, not needed: something in it counts against, it does not forbid
    label: str = ""             # what it is, for the words ("lado", "pés", "portas")
    wider: float = 0.0          # (0.679) m: a front / back one this much wider than the object at each end (a WC's
    #                             front, 80 cm for a 38 cm pan) — or, negative, narrower (a bath: 90 cm of its length)
    shift: float = 0.0          # (0.679) m: …and moved this much along the object's x (the bath's end one gets in at)

    def rect(self, width, depth):
        """(x0, y0, x1, y1) in the frame of an object `width` × `depth`."""
        a, b = width / 2.0, depth / 2.0
        if self.side == "front":
            return (-a - self.wider + self.shift, -b - self.depth, a + self.wider + self.shift, -b)
        if self.side == "back":
            return (-a - self.wider + self.shift, b, a + self.wider + self.shift, b + self.depth)
        if self.side == "left":
            return (-a - self.depth, -b, -a, b - self.trim)
        return (a, -b, a + self.depth, b - self.trim)
