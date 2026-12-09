"""(0.665) Which way a door opens, worked out — the architect places a door and it is already right: which of its
two rooms its leaf swings into, and which jamb its hinges are on.

- In housing (rule IN) a door opens INTO THE ROOM IT SERVES: from the passage into the room (from the corridor into
  the bedroom, from the bedroom into its bathroom), and the way in from outside opens inwards.
- Its hinges are on the jamb nearer a wall of the room it opens into, so the open leaf stands against that wall and
  not in the middle of the room.
- In a building open to the public (rule EXITS_OUT) the doors on the way out open the way people leave: a door to
  the outside opens outwards, and so do the doors of a room for more than CROWD people. The others as in housing.

Either can be turned by hand (Relation.opens / Relation.hinge) and then stays as it was put. Pure: no Qt, no IFC.
Nothing here is a check of fire safety or of accessibility — it is where a first design starts from."""

from dataclasses import dataclass, replace

from .data import EXTERIOR

IN, EXITS_OUT = "in", "exits_out"
RULES = (IN, EXITS_OUT)
LO, HI = "lo", "hi"
# a room for more people than this opens the way they leave (rule EXITS_OUT) — a starting value, to be confirmed
# against the fire safety regulation in force for the building; the program proves nothing with it
CROWD = 50
# how much a room is «a room one arrives at» (the higher, the more): a door opens from the lower into the higher
_PASSAGE = {"circulacao": 0, "entrada": 0, "escada": 0, "atendimento": 1, "estar": 1, "refeicoes": 1, "loja": 1}
_END = {"sanitario": 3, "arrumos": 3, "lavandaria": 3, "vestiario": 3, "tecnica": 3, "lixo": 3, "camara_frigorifica": 3,
        "armazem": 3, "cofre": 3}
_ROOM = 2


@dataclass(frozen=True)
class Swing:
    """A door's swing on its piece of boundary: the room it opens into (a room's uid, or EXTERIOR), the side of
    the boundary that room is on (−1: its west / south side, +1: its east / north side), the jamb its hinges are on
    (LO: the end of the door nearer the boundary's start, HI: the other) — and whether each was put by hand."""
    into: str
    sign: int
    hinge: str
    into_by_hand: bool = False
    hinge_by_hand: bool = False

    def token(self):
        """What it is, to tell whether it changed."""
        return "{}:{}".format(self.into, self.hinge)


def rule_of(concept, building=""):
    """The rule the Concept's doors follow: its profile's when it says one, else its typology's building's
    (`building`: a program_rules.BUILDING_TYPES key, housing when none is known)."""
    said = getattr(concept.profile, "door_swing", "")
    if said in RULES:
        return said
    return IN if (building or "habitacao").startswith("habitacao") else EXITS_OUT


def rank(space):
    """How much a room is one that is arrived at: 0 a passage, 1 a room others are reached through, 2 a room,
    3 a room at the end of the way (a bathroom, a store); −1 an outdoor space."""
    if space is None or space.exterior:
        return -1
    if space.use in _PASSAGE:
        return _PASSAGE[space.use]
    return _END.get(space.use, _ROOM)


def _doors_of(concept, uid):
    return sum(1 for r in concept.relations.values() if r.kind in ("access", "circulation") and uid in (r.a, r.b))


def into(concept, rel, seg, rule=IN):
    """(the room a relation's door in the boundary `seg` opens into — a uid, or EXTERIOR —, by hand?)."""
    sides = (seg.a, seg.b)
    if rel.opens and rel.opens in sides:
        return rel.opens, True
    a, b = (concept.spaces.get(u) if u != EXTERIOR else None for u in sides)
    outside = [u for u, s in zip(sides, (a, b)) if s is None or s.exterior]
    indoor = [u for u, s in zip(sides, (a, b)) if s is not None and not s.exterior]
    if outside and indoor:                              # the way in from outside, or out to a patio
        return (outside[0] if rule == EXITS_OUT else indoor[0]), False
    if a is None or b is None:
        return sides[0], False
    if rule == EXITS_OUT:
        crowded = [s for s in (a, b) if int(s.occupancy or 0) > CROWD]
        if len(crowded) == 1:                           # out of the room the many people are in
            return (b.uid if crowded[0] is a else a.uid), False
        if len(crowded) == 2:                           # both: towards the passage, the way out
            return min((a, b), key=lambda s: (rank(s), s.uid)).uid, False
    # into the room that is arrived at; two alike: the one with fewer doors (the end of the way), the smaller one
    best = max((a, b), key=lambda s: (rank(s), -_doors_of(concept, s.uid), -round(s.area(), 4), s.uid))
    return best.uid, False


def hinge(concept, rel, seg, centre, width, room):
    """(the jamb the hinges are on, by hand?): the one nearer a wall of the room the door opens into — along the
    boundary, the nearer end of that room —, so the open leaf stands against the wall."""
    if rel.hinge in (LO, HI):
        return rel.hinge, True
    space = concept.spaces.get(room) if room != EXTERIOR else None
    if space is None or space.exterior:                 # it opens outwards: against the walls of the room it leaves
        inside = next((concept.spaces.get(u) for u in (seg.a, seg.b)
                       if u != EXTERIOR and u in concept.spaces and not concept.spaces[u].exterior), None)
        space = inside if inside is not None else space
    lo, hi = seg.lo, seg.hi
    if space is not None:
        box = space.box()
        lo, hi = (box[1], box[3]) if seg.orient == "v" else (box[0], box[2])
    before, after = (centre - width / 2.0) - lo, hi - (centre + width / 2.0)
    return (LO if before <= after + 1e-9 else HI), False


def swing(concept, rel, seg, centre, width, rule=IN):
    """The Swing of a relation's door, `width` wide with its middle at `centre` along the boundary `seg`."""
    room, by_hand = into(concept, rel, seg, rule)
    jamb, jamb_by_hand = hinge(concept, rel, seg, centre, width, room)
    return Swing(room, 1 if room == seg.b else -1, jamb, by_hand, jamb_by_hand)


def other_side(seg, room):
    """The room on the other side of a boundary (a uid, or EXTERIOR)."""
    return seg.a if room == seg.b else seg.b


def leaf(seg, centre, width, found):
    """A door's leaf on the plan, in the Concept's frame: (the hinge's point, the other jamb's — the leaf shut —,
    the end of the leaf open square to the wall)."""
    at_hinge = centre - width / 2.0 if found.hinge == LO else centre + width / 2.0
    at_latch = centre + width / 2.0 if found.hinge == LO else centre - width / 2.0
    if seg.orient == "v":
        return (seg.c, at_hinge), (seg.c, at_latch), (seg.c + found.sign * width, at_hinge)
    return (at_hinge, seg.c), (at_latch, seg.c), (at_hinge, seg.c + found.sign * width)


def flipped(concept, rel, seg, centre, width, rule, what):
    """The (opens, hinge) a relation gets when its door is turned by hand: what "side" — it opens into the other
    room (its hinges, when not put by hand, against the nearer wall of that one) —, "hinge" — its hinges to the
    other jamb —, "auto" — both as the rules have them."""
    if what == "auto":
        return "", ""
    now = swing(concept, rel, seg, centre, width, rule)
    if what == "side":
        opens, jamb = other_side(seg, now.into), rel.hinge
    else:
        opens, jamb = rel.opens, (HI if now.hinge == LO else LO)
    # turned back to what the rules do anyway: it is the rules' again (and follows them when the door is moved)
    if opens == into(concept, replace(rel, opens="", hinge=""), seg, rule)[0]:
        opens = ""
    there = replace(rel, opens=opens, hinge="")
    if jamb == hinge(concept, there, seg, centre, width, into(concept, there, seg, rule)[0])[0]:
        jamb = ""
    return opens, jamb
