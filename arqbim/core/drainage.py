"""(0.637) Waste water drainage sizing (chapter F, step 4, of docs/PLANO-RECURSOS-EM-FALTA.md), as Portugal's Decreto
Regulamentar 23/95 has it for a building's drains — pure numbers, no model:

- each fixture's discharge flow (caudal de descarga), l/min, and the least diameter of its own branch (ramal de
  descarga individual), mm;
- a pipe's accumulated flow Qa (the fixtures that drain through it) and its design flow Qc — the simultaneity curve,
  Qc = 7,3497 · Qa^0,5352, never more than Qa;
- a pipe laid to a fall (a branch of several fixtures, a collector): what it carries half full, by Manning–Strickler,
  Q = K · A · R^(2/3) · i^(1/2) — K by its material, i its slope, between 1 % and 4 %;
- a stack (tubo de queda): its diameter for a flow and an occupation rate ts (the share of its section the water
  takes), D = 4,4205 · Qc^(3/8) · ts^(−5/8) (D in mm, Qc in l/min), ts by the diameter (1/3 for a Ø50 down to 1/7 over
  Ø125, with no secondary ventilation).

Written from memory on 2026-11-17; read against the published text on 2026-12-20 (Annexes XIV, XVII and XVIII, arts. 213 to
232 and 246 to 249), nothing to correct. (0.731) The distances of Annex XVI are in core/mep/vents.py."""

import math

# fixture kind (ifc/sanitary.FIXTURES, the appliances) -> (its discharge l/min, the least diameter of its branch mm)
DISCHARGE = {"wc": (90.0, 90.0), "basin": (30.0, 40.0), "hand_basin": (30.0, 40.0), "bidet": (30.0, 40.0),
             "shower": (30.0, 40.0),
             "bath": (60.0, 40.0), "kitchen_sink": (30.0, 50.0), "washing_machine": (60.0, 50.0),
             "dishwasher": (60.0, 50.0)}
DISCHARGE_ELSE = (30.0, 40.0)
SLOPE_MIN, SLOPE_MAX = 0.01, 0.04           # a pipe laid to a fall: 10 to 40 mm a metre
STRICKLER = {"plastic": 120.0, "concrete": 75.0, "ceramic": 90.0, "metal": 90.0, "steel": 90.0}
STRICKLER_ELSE = 120.0
FILLING = 0.5                               # a collector runs half full
VERTICAL = 1.0                              # a pipe that falls more than its run (over 45°): upright, not laid
MIN_STACK = 50.0                            # mm: a stack's least diameter
MIN_COLLECTOR = 100.0                       # mm: a building collector's (what takes a stack's water away)
MIN_LINK = 125.0                            # mm: (0.731) the pipe's from the last chamber to the public network (art. 146 to 152)
# a stack's occupation rate by its inner diameter (mm, up to): no secondary ventilation
OCCUPATION = ((50.0, 1.0 / 3.0), (75.0, 1.0 / 4.0), (100.0, 1.0 / 5.0), (125.0, 1.0 / 6.0), (None, 1.0 / 7.0))


def discharge_of(kind):
    """(a fixture's discharge l/min, its branch's least diameter mm)."""
    return DISCHARGE.get(kind, DISCHARGE_ELSE)


def design_flow(qa):
    """Qc (l/min) of an accumulated discharge Qa (l/min): the simultaneity curve, at most Qa."""
    qa = float(qa)
    if qa <= 0:
        return 0.0
    return min(qa, 7.3497 * qa ** 0.5352)


def capacity(inner, slope, category=None, filling=FILLING):
    """What a pipe of inner diameter `inner` (m) laid at `slope` (m/m) carries (l/min), `filling` of its height full
    (0,5: half; 1: full) — Manning–Strickler."""
    if inner <= 0 or slope <= 0:
        return 0.0
    k = STRICKLER.get((category or "").lower(), STRICKLER_ELSE)
    theta = 2.0 * math.acos(1.0 - 2.0 * min(max(filling, 1e-6), 1.0))       # the wet arc's angle
    area = inner * inner / 8.0 * (theta - math.sin(theta))
    radius = area / (inner * theta / 2.0)
    return k * area * radius ** (2.0 / 3.0) * math.sqrt(slope) * 60000.0


def occupation(inner_mm):
    """A stack's occupation rate for its inner diameter (mm)."""
    for limit, rate in OCCUPATION:
        if limit is None or inner_mm <= limit + 1e-9:
            return rate
    return OCCUPATION[-1][1]


def stack_capacity(inner_mm):
    """What a stack of inner diameter `inner_mm` carries (l/min): D = 4,4205 · Q^(3/8) · ts^(−5/8) the other way
    round."""
    if inner_mm <= 0:
        return 0.0
    return (inner_mm / (4.4205 * occupation(inner_mm) ** (-5.0 / 8.0))) ** (8.0 / 3.0)
