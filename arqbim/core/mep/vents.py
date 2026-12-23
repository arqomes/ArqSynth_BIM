"""(0.731) The air of the drains (docs/ARQSYNTH_AUTOMEP.md §7-H; the request's §21): how far a trap may be from the air that keeps
the water in it, when a stack needs a ventilation column of its own and how wide, how many cleanouts a stack asks for.

The Portuguese regulation's (DR 23/95: arts. 203, 214, 217, 231, 235, 236, 238 to 241, Annexes XVI and XXI). Annex XVI is a chart:
its curves are kept as points read off it. Pure numbers, no model."""

import numpy as np

# Annex XVI: [(m from the trap to the ventilated section, the steepest a full branch that long may be, mm/m)]
_SMALL = ((1.5, 40.0), (1.6, 28.5), (1.7, 22.0), (1.75, 20.0), (1.9, 15.3), (2.1, 12.2), (2.3, 10.7), (2.5, 10.0))
_LARGE = ((1.5, 40.0), (1.6, 30.0), (1.7, 24.5), (1.8, 20.7), (1.9, 18.0), (2.1, 14.8), (2.3, 13.0), (2.5, 12.0), (2.7, 11.3),
          (2.9, 10.6), (3.1, 10.1), (3.2, 10.0))
_LONG = ((1.5, 40.0), (1.7, 31.5), (1.9, 26.5), (2.1, 23.8), (2.3, 22.3), (2.5, 21.0), (2.7, 20.2), (2.9, 20.0), (3.2, 20.0))
REACH = {"wc": _LARGE, "bath": _LONG, "washing_machine": _LONG, "dishwasher": _LONG, "laundry_tub": _LONG}      # (else: _SMALL)
SOAPY = ("basin", "hand_basin", "bidet", "shower", "bath", "washing_machine", "dishwasher", "laundry_tub")
WC = ("wc",)
RISE_MOST = 2.0                     # m: a branch is never upright for more than this (art. 217)
COLUMN_HEIGHT, COLUMN_FLOW = 35.0, 700.0        # m, l/min: a stack over both has a ventilation column (art. 231)
CLEAN_EVERY = 3                     # storeys: a cleanout at least this often on a stack (art. 235)


def reach(kind, slope):
    """m: the farthest a fixture's trap may be from the ventilated section, for its own branch — laid at `slope` (m/m) — to run
    full; farther, the branch runs half full, as a shared one."""
    points = REACH.get(kind, _SMALL)
    distances, steepest = np.array(points).T
    mm = min(max(1000.0 * float(slope), 10.0), 40.0)
    if mm <= steepest[-1]:
        return float(distances[-1])
    return float(np.interp(-mm, -steepest, distances))


def needs_column(height, flow):
    """Whether a stack this high (m), that takes this flow (l/min), has to have a ventilation column."""
    return height > COLUMN_HEIGHT and flow > COLUMN_FLOW


def column(height, stack_mm):
    """mm: the least inner diameter of a ventilation column this high (m) for a stack this wide (mm): Annex XXI."""
    return 0.3901 * max(float(height), 0.0) ** 0.187 * float(stack_mm)


def cleanouts(storeys):
    """How many cleanouts a stack that takes water from this many storeys asks for: at its foot, by its highest branch and at
    least every CLEAN_EVERY storeys between them."""
    return 1 + max(-(-(int(storeys) - 1) // CLEAN_EVERY), 1) if storeys > 1 else 1
