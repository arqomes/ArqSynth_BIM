"""(0.638) Domestic hot water (chapter F, step 3, of docs/PLANO-RECURSOS-EM-FALTA.md) — pure numbers, no model:

- a dwelling's occupants by its bedrooms, as the Portuguese REH counts them (T0 and T1: 2; Tn: n + 1);
- its daily consumption at 60 °C: 40 litres an occupant (REH's reference), and the useful energy that takes in a year
  (the water heated 35 °C, 365 days);
- what is asked of a heater: a tank (an electric storage heater, a heat pump's), a day's consumption; one that heats
  as the water runs (a gas one), the hot network's design flow in litres a minute (they are rated heating the water
  25 °C: from the mains' to a shower's);
- the wait at a tap: the water standing in the pipes between the heater and it runs out cold first — its volume, and
  the seconds that takes at the tap's flow; over 3 litres a return (circulation) pipe is the practice.

VALUES TO CONFIRM (written from memory, 2026-11-17: the REH's 40 l and 35 °C; the 3 litres of the German DVGW W 551,
a practice — no Portuguese rule here) — kept as data."""

import math

DAILY = 40.0                # l an occupant a day, at 60 °C
DELTA_T = 35.0              # °C the water is heated (REH)
DAYS = 365.0
HEAT = 4.187                # kJ/(kg·°C)
RETURN_VOLUME = 3.0         # l standing between the heater and a tap: over it, a return


def occupants(bedrooms):
    """A dwelling's conventional occupants: 2 with one bedroom or none, else its bedrooms and one."""
    return 2 if int(bedrooms) <= 1 else int(bedrooms) + 1


def daily(people):
    """l a day at 60 °C."""
    return DAILY * float(people)


def energy(people):
    """kWh a year: the useful energy to heat that consumption."""
    return daily(people) * HEAT * DELTA_T * DAYS / 3600.0


def needed(how, people=None, flow=None):
    """What is asked of a heater: "storage" — litres, a day's consumption of its `people` —; "instant" — litres a
    minute, its hot network's design `flow` (l/s). None when that is not known."""
    if how == "storage":
        return None if people is None else daily(people)
    return None if flow is None else float(flow) * 60.0


def smallest(sizes, asked):
    """The least of `sizes` that is `asked` or more — the largest when none is."""
    enough = [s for s in sorted(sizes) if s >= asked - 1e-9]
    return enough[0] if enough else max(sizes)


def pipe_volume(inner, length):
    """l: the water in `length` m of a pipe of inner diameter `inner` (m)."""
    return math.pi * inner * inner / 4.0 * length * 1000.0


def wait(volume, flow):
    """s: how long the cold water standing in the pipes (`volume` l) takes to run out at a tap's `flow` (l/s)."""
    return volume / flow if flow > 0 else None
