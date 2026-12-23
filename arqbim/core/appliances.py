"""Kitchen and laundry appliances (0.171, Phase 10, step 1): a hob (electric or gas) and a sink set in the worktop,
an oven in a base unit, a dishwasher and a washing machine under the worktop, a fridge, a microwave, a hood over the
hob — their usual sizes (the ones the cabinets are made for), where they stand (on the floor, in the worktop, hung),
their IFC class and type, their connections (cold water, drain, gas, power) and the cut-out a worktop needs for
them.

Pure Python: an appliance's frame as a cabinet's — x along its width from its left side, y out of the wall (its back
at 0), z up from the floor; metres."""

import numpy as np

from . import cabinets as core_cab
from . import kitchens
from .mep import pieces, reuse, sewer, storage

WORKTOP_TOP = 0.90              # m: where a hob and a sink sit (the base units' worktop)

# key -> (IFC class, PredefinedType, ObjectType when USERDEFINED, (width, depth, height), its underside over the floor,
#         its cut-out in the worktop (w, d) or None, [(port, (x, y, z) in its frame, IfcDistributionSystemEnum)])
APPLIANCES = {
    "hob": ("IfcElectricAppliance", "ELECTRICCOOKER", None, (0.59, 0.52, 0.05), WORKTOP_TOP - 0.045, (0.56, 0.49),
            []),
    "gas_hob": ("IfcBurner", "USERDEFINED", "GASHOB", (0.59, 0.52, 0.06), WORKTOP_TOP - 0.045, (0.56, 0.49),
                [("gas", (0.10, 0.0, WORKTOP_TOP - 0.10), "GAS")]),
    "oven": ("IfcElectricAppliance", "ELECTRICCOOKER", None, (0.595, 0.55, 0.595), 0.22, None, []),
    # (0.242) an oven in a tall unit's housing, at eye level (put there with it: ifc/cabinets.follow_ovens)
    "oven_column": ("IfcElectricAppliance", "ELECTRICCOOKER", None, (0.595, 0.55, 0.595), core_cab.OVEN_SILL, None,
                    []),
    "dishwasher": ("IfcElectricAppliance", "DISHWASHER", None, (0.598, 0.55, 0.82), 0.03, None,
                   [("cold", (0.10, 0.0, 0.10), "DOMESTICCOLDWATER"), ("drain", (0.45, 0.0, 0.10), "WASTEWATER")]),
    "washing_machine": ("IfcElectricAppliance", "WASHINGMACHINE", None, (0.60, 0.58, 0.85), 0.0, None,
                        [("cold", (0.10, 0.0, 0.70), "DOMESTICCOLDWATER"),
                         ("drain", (0.45, 0.0, 0.60), "WASTEWATER")]),
    "fridge": ("IfcElectricAppliance", "FRIDGE_FREEZER", None, (0.60, 0.65, 1.85), 0.0, None, []),
    "microwave": ("IfcElectricAppliance", "MICROWAVE", None, (0.50, 0.38, 0.30), WORKTOP_TOP, None, []),
    "hood": ("IfcElectricAppliance", "USERDEFINED", "COOKERHOOD", (0.60, 0.50, 0.40), 1.55, None, []),
    # (0.638) hot water: an electric storage heater hung on the wall, a gas instantaneous one, a heat pump with its
    # tank on the floor — the cold water in, the hot water out (the hot network's source), gas
    "water_heater": ("IfcElectricAppliance", "FREESTANDINGWATERHEATER", None, (0.45, 0.47, 0.90), 1.10, None,
                     [("hot", (0.165, 0.0, 1.05), "DOMESTICHOTWATER"), ("cold", (0.285, 0.0, 1.05), "DOMESTICCOLDWATER")]),
    "gas_water_heater": ("IfcBurner", "USERDEFINED", "GASWATERHEATER", (0.35, 0.22, 0.60), 1.30, None,
                         [("hot", (0.08, 0.0, 1.25), "DOMESTICHOTWATER"), ("cold", (0.27, 0.0, 1.25), "DOMESTICCOLDWATER"),
                          ("gas", (0.175, 0.0, 1.25), "GAS")]),
    "heat_pump_water_heater": ("IfcElectricAppliance", "USERDEFINED", "HEATPUMPWATERHEATER", (0.62, 0.64, 1.75), 0.0,
                               None, [("hot", (0.21, 0.0, 1.20), "DOMESTICHOTWATER"),
                                      ("cold", (0.41, 0.0, 0.25), "DOMESTICCOLDWATER")]),
    # (0.730) what keeps the water and what raises it (core/mep/storage.py, core/mep/pumping.py): a tank's measures are its
    # litres' — these are the first one's —, a pump's body is the room a small one takes, no maker's
    "water_tank": ("IfcTank", "STORAGE", None, (1.35, 0.95, 1.44), 0.0, None, storage.ports(storage.shape(1000.0, "inside"))),
    "water_pump": ("IfcPump", "NOTDEFINED", None, (0.60, 0.45, 0.70), 0.0, None,
                   [("cold", (0.15, 0.0, storage.OUTLET_Z), "DOMESTICCOLDWATER"),
                    ("outlet", (0.45, 0.0, 0.60), "DOMESTICCOLDWATER")]),
    # (0.731) an inspection chamber on the buried drains (core/mep/sewer.py): its measures are its own — these are the first one's —,
    # its pipes go through it
    "inspection_chamber": ("IfcDistributionChamberElement", "INSPECTIONCHAMBER", None, (0.80, 0.80, 0.80), 0.0, None, []),
    # (0.742) …and one on the rainwater's, which are no drains of the sewers: the same body, never the same chamber
    "rain_chamber": ("IfcDistributionChamberElement", "INSPECTIONCHAMBER", None, (0.80, 0.80, 0.80), 0.0, None, []),
    # (0.743) the buried tank of the rainwater that is used again (core/mep/reuse.py), and a tap for a hose on an outer wall: neither has anything to do
    # with the drinking water, so neither is of SUPPLY nor a fixture to be joined to the nearest pipe
    "rain_tank": ("IfcTank", "STORAGE", None, (2.50, 1.80, 2.95), 0.0, None, reuse.ports()),
    "garden_tap": ("IfcValve", "FAUCET", None, (0.14, pieces.TAP_OUT, 0.30), reuse.TAP_HIGH, None,
                   [("reuse", (0.07, pieces.TAP_OFF, reuse.TAP_HIGH), "WATERSUPPLY", (0.0, 0.0, -1.0))]),
}
CHAMBER, RAIN_CHAMBER = CHAMBERS = ("inspection_chamber", "rain_chamber")
CHAMBER_FIRST = {"side": 0.60, "deep": 0.70, "sealed": False}       # m inside, m from its cover to its floor
# (0.730) what the water goes through on its way in, not where it is used: its "cold" port takes it in, its "outlet" gives it
SUPPLY = ("water_tank", "water_pump")
TANK, PUMP = SUPPLY
TANK_FIRST = {"litres": 1000.0, "place": "inside", "cells": 1}
PUMP_FIRST = {"units": 1, "maker": "", "model": "", "curve": "", "power": 0.0}
RAIN_TANK, GARDEN_TAP = REUSE = ("rain_tank", "garden_tap")         # (0.743) of the water that is not for drinking
OWN_DATA = SUPPLY + CHAMBERS + (RAIN_TANK,)             # the kinds that keep data of their own
UNITS = (1, 2)              # pumps in one: the second for when the first stops
# (0.638) the hot water heaters: key -> (how it heats: "storage" — a tank, its capacity in litres — or "instant" — as
# the water runs, its capacity in litres a minute heated 25 °C —, the capacities to choose among, the one it comes with)
HEATERS = {"water_heater": ("storage", (50, 80, 100, 150, 200), 100),
           "gas_water_heater": ("instant", (11, 14, 17, 20, 24, 27), 14),
           "heat_pump_water_heater": ("storage", (150, 200, 270, 300), 200)}
SET_IN_WORKTOP = ("hob", "gas_hob")
# (0.198) an electric appliance's power for the circuits' working out (W) — the program's usual values — and where
# its supply comes to it: its back's middle, this high over its own base
POWERS = {"hob": 7000.0, "oven": 3500.0, "oven_column": 3500.0, "dishwasher": 2200.0, "washing_machine": 2200.0,
          "fridge": 300.0, "microwave": 1200.0, "hood": 250.0,
          "water_heater": 1500.0, "heat_pump_water_heater": 700.0}                      # (0.638)
HOUSED = ("oven_column",)       # (0.242) put in a cabinet by the program, not by hand
POWER_PORT_UP = 0.05


def tank_shape(data=None):
    """(0.730) A tank's storage.Shape, from what is kept of it."""
    data = dict(TANK_FIRST, **(data or {}))
    return storage.shape(data["litres"], data["place"], data["cells"])


def size(kind, data=None):
    """(width, depth, height); data (0.730): a tank's own."""
    if kind == TANK:
        s = tank_shape(data)
        return s.w, s.d, s.h
    if kind == RAIN_TANK:
        s = reuse.shape(data)
        return s.w, s.d, s.dug
    if kind in CHAMBERS:
        data = dict(CHAMBER_FIRST, **(data or {}))
        w = sewer.outer(data["side"], data["deep"])
        return w, w, data["deep"]
    return APPLIANCES[kind][3]


def elevation(kind):
    return APPLIANCES[kind][4]


def cutout(kind):
    return APPLIANCES[kind][5]


def ports(kind, data=None):
    """[(port, (x, y, z), IfcDistributionSystemEnum)]; (0.743) with a fourth thing for one that does not look out of its back: the way it does."""
    return storage.ports(tank_shape(data)) if kind == TANK else reuse.ports(data) if kind == RAIN_TANK else APPLIANCES[kind][6]


def boxes(kind, data=None):
    """The appliance's body as boxes (x0, y0, z0, x1, y1, z1) in its frame: its casing, and what tells it at a
    glance — a hob's burners' plate, an oven's and a dishwasher's door, a fridge's two doors, a hood's chimney.
    (0.638) One with a seventh item "round" is an upright cylinder in that box (a water heater's tank, a flue); (0.730) with
    a list there, it is hollow: [(x0, y0, x1, y1)] what it leaves empty from top to bottom."""
    if kind == TANK:
        return storage.boxes(tank_shape(data))
    if kind in CHAMBERS:
        data = dict(CHAMBER_FIRST, **(data or {}))
        return sewer.boxes(data["side"], data["deep"])
    if kind == RAIN_TANK:
        return reuse.boxes(data)
    w, d, h = size(kind)
    z0 = elevation(kind)
    out = []
    if kind == PUMP:                                     # (0.730: its base, its pumps, the pressure vessel, its board)
        units = int((data or {}).get("units") or 1)
        out = [(0.0, 0.0, 0.0, w, d, 0.10), (0.36, 0.08, 0.10, 0.58, 0.30, h, "round"), (0.05, 0.34, 0.10, 0.32, d, 0.50)]
        return out + [(0.04 + 0.16 * k, 0.12, 0.10, 0.18 + 0.16 * k, 0.26, 0.45, "round") for k in range(units)]
    if kind == "water_heater":                           # (its tank, 2 cm off the wall on its bracket)
        return [(0.0, d - w, z0, w, d, z0 + h, "round"), (w / 2 - 0.10, 0.0, z0 + h - 0.25, w / 2 + 0.10, d - w + 0.06,
                                                           z0 + h - 0.19)]
    if kind == "gas_water_heater":                       # (its casing, its flue)
        return [(0.0, 0.0, z0, w, d, z0 + h), (w / 2 - 0.055, d / 2 - 0.055, z0 + h, w / 2 + 0.055, d / 2 + 0.055,
                                               z0 + h + 0.25, "round")]
    if kind == "heat_pump_water_heater":                 # (its tank, the heat pump on top of it)
        return [(0.0, d - w, z0, w, d, z0 + 1.35, "round"), (0.03, d - w + 0.03, z0 + 1.35, w - 0.03, d - 0.03, z0 + h,
                                                             "round")]
    if kind in ("hob", "gas_hob"):
        out.append((0.0, 0.0, z0 + 0.04, w, d, z0 + 0.045))                       # (the glass, flush on the top)
        out.append((0.015, 0.015, z0, w - 0.015, d - 0.015, z0 + 0.04))          # (the box, in the cut-out)
        if kind == "gas_hob":
            for cx, cy in ((0.15, 0.13), (0.44, 0.13), (0.15, 0.39), (0.44, 0.39)):
                out.append((cx - 0.04, cy - 0.04, z0 + 0.045, cx + 0.04, cy + 0.04, z0 + h))   # (the burners)
        return out
    if kind == "hood":
        out.append((0.0, 0.0, z0, w, d, z0 + 0.08))                              # (the canopy)
        out.append((w / 2 - 0.13, 0.0, z0 + 0.08, w / 2 + 0.13, 0.25, z0 + h + 0.60))   # (the chimney)
        return out
    inset = 0.02 if kind in HOUSED else 0.0             # (0.242: a housed one's casing between its unit's sides,
    out.append((inset, 0.0, z0, w - inset, d - 0.02, z0 + h))      # its door over them)            (the casing)
    if kind == "fridge":
        split = z0 + h * 0.62
        out.append((0.005, d - 0.02, z0 + 0.005, w - 0.005, d, split - 0.005))   # (the freezer's door below)
        out.append((0.005, d - 0.02, split + 0.005, w - 0.005, d, z0 + h - 0.005))
    else:
        out.append((0.005, d - 0.02, z0 + 0.005, w - 0.005, d, z0 + h - 0.005))  # (its door / front)
    return out


SINK = ((0.80, 0.60), (0.76, 0.46))        # a kitchen sink fixture's (0.140) plan, and its cut-out


def sink_ring(back_mid, angle):
    """The plan rectangle a worktop is cut by for a kitchen sink (ifc/sanitary "kitchen_sink")."""
    (w, d), cut = SINK
    return _ring(back_mid, angle, w, d, cut)


def cutout_ring(kind, back_mid, angle):
    """The plan rectangle a worktop is cut by for an appliance set in it (4 corners), or None."""
    cut = cutout(kind)
    if cut is None:
        return None
    w, d, _h = size(kind)
    return _ring(back_mid, angle, w, d, cut)


def _ring(back_mid, angle, w, d, cut):
    cw, cd = cut
    rect = kitchens.footprint(back_mid, angle, w, d)
    o, x_end, _far, y_end = (np.asarray(p, dtype=float) for p in rect)
    x = (x_end - o) / max(np.linalg.norm(x_end - o), 1e-12)
    y = (y_end - o) / max(np.linalg.norm(y_end - o), 1e-12)
    a = o + x * (w - cw) / 2 + y * (d - cd) / 2
    return [a, a + x * cw, a + x * cw + y * cd, a + y * cd]
