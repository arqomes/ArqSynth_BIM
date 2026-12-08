"""(0.661) The composition axes of a regular plan: one for each line its walls stand on — the outside ones, and the
inside ones long enough to order the plan —, not one for every small piece of wall. They are architecture's axes
(where the plan is aligned), not a structure's: nothing here says a column or a beam goes on them."""

from dataclasses import dataclass

from . import topology

COMPOSITION, REFERENCE = "composition", "reference"


@dataclass
class Axis:
    orient: str                 # "v": the line x = c (runs along y); "h": the line y = c
    c: float
    lo: float                   # where it starts and ends along its line (the building's extent, extended)
    hi: float
    kind: str = COMPOSITION
    length: float = 0.0         # how much wall stands on it
    outside: bool = False

    @property
    def source(self):
        return "{}:{:.3f}".format("x" if self.orient == "v" else "y", self.c)

    def ends(self):
        if self.orient == "v":
            return (self.c, self.lo), (self.c, self.hi)
        return (self.lo, self.c), (self.hi, self.c)


def axes(concept, topo, reference=False):
    """[Axis] of a topology, those along y (x = c) from left to right, then those along x from bottom to top. An
    alignment with less wall on it than the profile's axis_min_length gets none (reference: it gets one of the
    REFERENCE kind); two nearer than the profile's snap are one (the one with more wall)."""
    profile = concept.profile
    found = {}
    for seg in topo.segments:
        kind, _type = topology.kind_of(concept, seg)
        if not topology.is_wall(kind):
            continue
        entry = found.setdefault((seg.orient, seg.c), [0.0, False])
        entry[0] += seg.length
        entry[1] = entry[1] or not seg.shared
    if not found:
        return []
    xs = [s.c for s in topo.segments if s.orient == "v"] + [v for s in topo.segments if s.orient == "h"
                                                            for v in (s.lo, s.hi)]
    ys = [s.c for s in topo.segments if s.orient == "h"] + [v for s in topo.segments if s.orient == "v"
                                                            for v in (s.lo, s.hi)]
    ext = max(0.0, profile.axis_extension)
    span = {"v": (min(ys) - ext, max(ys) + ext), "h": (min(xs) - ext, max(xs) + ext)}
    out = []
    for orient in ("v", "h"):
        kept = []
        for (o, c), (length, outside) in sorted(found.items()):
            if o != orient:
                continue
            kind = COMPOSITION if outside or length + 1e-9 >= profile.axis_min_length else REFERENCE
            if kind == REFERENCE and not reference:
                continue
            axis = Axis(orient, c, span[orient][0], span[orient][1], kind, round(length, 6), outside)
            if kept and c - kept[-1].c < profile.snap - 1e-9:
                # too near the one before: the one with more to say stays (outside first, then the longer)
                if (axis.outside, axis.length) > (kept[-1].outside, kept[-1].length):
                    kept[-1] = axis
                continue
            kept.append(axis)
        out += kept
    return out
