"""(0.730) Pumping (docs/ARQSYNTH_AUTOMEP.md §7-G; the request's §17): what a pump is asked to do — how much water, how high,
what comes to it, the power the water itself takes — and whether a pump the architect gives the maker's curve of does it.

A pump is never told by its nominal power, nor chosen without a curve: with none, there is only what is asked of it. What
the curve does not say (its efficiency, the head it needs at its inlet) is told as missing and nothing is worked out of it.

    head        H = (p needed at its outlet − p at its inlet) / 9.81 + the height between them            (m)
    power       P = 9.81 · Q · H                                                                          (W, Q in l/s)
    at its shaft P / efficiency
    the network H(Q) = what it climbs and the pressure it leaves + its losses · (Q / Q asked) ^ 1.75       (Flamant's)
    NPSH there is = 10.33 − 0.24 + p at its inlet / 9.81   (sea level, water at 20 °C)                    (m)

Pure Python; pressures in kPa over the air's, flows in l/s, heads in metres of water."""

import re
from dataclasses import dataclass, field

G = 9.81                    # kPa a metre of water
EXPONENT = 1.75             # the losses grow with the flow to this (Flamant: core/water_supply.head_loss)
AIR = 10.33                 # m of water: the air's pressure at sea level (a metre and a bit less at 1 000 m up)
VAPOUR = 0.24               # m of water: at 20 °C
NPSH_SPARE = 0.50           # m the inlet has over what the pump needs (TO CONFIRM)
POINTS_MOST = 30
FLOW_MOST, HEAD_MOST = 500.0, 500.0     # m³/h, m: a curve is not read past these


class BadCurve(ValueError):
    """A curve that cannot be read. args[0]: "few" | "number" | "order" | "range"."""


@dataclass(frozen=True)
class Point:
    """A point of a maker's curve."""
    flow: float                         # l/s
    head: float                         # m
    efficiency: float = None            # 0 to 1
    npsh: float = None                  # m the pump needs at its inlet


@dataclass
class Asked:
    """What a pump is asked to do."""
    flow: float                         # l/s
    head: float                         # m
    climb: float                        # m of it that no flow changes: the height, and the pressure left where it goes
    inlet: float                        # kPa at its inlet

    @property
    def power(self):
        """W the water takes: the pump asks its shaft for more."""
        return G * self.flow * max(self.head, 0.0)

    @property
    def npsh(self):
        return AIR - VAPOUR + self.inlet / G


@dataclass
class Duty:
    """What a pump of a given curve would do there."""
    head: float = None                  # m it gives at the flow asked (None: its curve does not go that far)
    flow: float = None                  # l/s where its curve meets the network's (None: they do not meet on it)
    at: float = None                    # m, there
    efficiency: float = None            # …and there
    needs: float = None                 # m its inlet needs, there
    shaft: float = None                 # W at its shaft, there
    shut: float = None                  # m with no water taken
    codes: list = field(default_factory=list)       # what is wrong or cannot be told

    @property
    def fits(self):
        return not set(self.codes) & {"short", "past", "inlet"}


def head_between(outlet_kpa, inlet_kpa, rise=0.0):
    """m a pump adds to go from the pressure at its inlet to that at its outlet, `rise` m over it."""
    return (outlet_kpa - inlet_kpa) / G + rise


def energy(litres, head, efficiency):
    """kWh to raise those litres that high, at the shaft."""
    return G * litres / 1000.0 * head / 3600.0 / efficiency


def parse(text):
    """[Point] of a curve written down from the maker's sheet: a point for each pair «m³/h : m», with the efficiency (%) and
    the head its inlet needs (m) after them when the sheet gives them — «0:45; 1:43; 2:38:41:1,5». Points apart by «;», a
    space or a new line; a decimal comma or point. Empty: []. Raises BadCurve."""
    out = []
    for word in re.split(r"[;\s]+", re.sub(r"\s*:\s*", ":", str(text or "").strip())):
        if not word:
            continue
        parts = word.split(":")
        if not 2 <= len(parts) <= 4:
            raise BadCurve("number")
        try:
            numbers = [float(p.replace(",", ".")) if p else None for p in parts]
        except ValueError:
            raise BadCurve("number") from None
        flow, head, efficiency, npsh = numbers + [None] * (4 - len(numbers))
        if flow is None or head is None:
            raise BadCurve("number")
        if not 0.0 <= flow <= FLOW_MOST or not 0.0 <= head <= HEAD_MOST or efficiency is not None and not 0.0 <= efficiency < 100.0 \
                or npsh is not None and not 0.0 <= npsh <= 50.0:
            raise BadCurve("range")
        out.append(Point(flow / 3.6, head, efficiency / 100.0 if efficiency else None, npsh))
    if out and (len(out) < 2 or len(out) > POINTS_MOST):
        raise BadCurve("few")
    if any(b.flow <= a.flow + 1e-9 or b.head > a.head + 0.1 * max(a.head, 1.0) for a, b in zip(out, out[1:])):
        raise BadCurve("order")
    return out


def written(points):
    """The curve as `parse` reads it."""
    def n(value):
        return "{:.4g}".format(value).replace(".", ",")
    out = []
    for p in points:
        words = [n(3.6 * p.flow), n(p.head)]
        if p.efficiency is not None or p.npsh is not None:
            words.append(n(100.0 * p.efficiency) if p.efficiency is not None else "")
        if p.npsh is not None:
            words.append(n(p.npsh))
        out.append(":".join(words))
    return "; ".join(out)


def _along(points, flow, what):
    """What the curve gives at that flow, straight between its points; None past its ends or where it does not say."""
    for a, b in zip(points, points[1:]):
        if a.flow - 1e-9 <= flow <= b.flow + 1e-9:
            va, vb = getattr(a, what), getattr(b, what)
            if va is None or vb is None:
                return None
            return va + (vb - va) * (flow - a.flow) / (b.flow - a.flow)
    return None


def at_flow(points, flow):
    """m it gives at that flow (before its first point, what it gives there), or None: no curve, or not on it."""
    return _along(points, max(flow, points[0].flow), "head") if points else None


def network_head(asked, flow):
    """m the network asks at another flow."""
    lost = max(asked.head - asked.climb, 0.0)
    return asked.climb + lost * (flow / asked.flow) ** EXPONENT if asked.flow > 0 else asked.climb


def duty(points, asked, most_kpa=None):
    """The Duty of a pump of this curve where `asked` is. most_kpa: the pressure at its outlet, with no water taken, that would
    be too much for what it feeds."""
    out = Duty(shut=points[0].head if points[0].flow < 1e-9 else None)
    out.head = at_flow(points, asked.flow)
    if out.head is None:
        out.codes.append("past")
    elif out.head < asked.head - 1e-6:
        out.codes.append("short")
    out.flow, out.at = _meeting(points, asked)
    if out.flow is not None:
        out.efficiency, out.needs = _along(points, out.flow, "efficiency"), _along(points, out.flow, "npsh")
    if out.efficiency:
        out.shaft = G * out.flow * out.at / out.efficiency
    else:
        out.codes.append("no_efficiency")
    if out.needs is None:
        out.codes.append("no_npsh")
    elif asked.npsh < out.needs + NPSH_SPARE:
        out.codes.append("inlet")
    if most_kpa is not None and out.shut is not None and asked.inlet + G * out.shut > most_kpa:
        out.codes.append("over")
    return out


def _meeting(points, asked):
    """(the flow, the head) where the pump's curve meets the network's, or (None, None): not on the curve given."""
    def spare(flow):
        return _along(points, flow, "head") - network_head(asked, flow)
    low, high = points[0].flow, points[-1].flow
    if spare(low) < 0.0 or spare(high) > 0.0:
        return None, None
    for _k in range(60):
        middle = (low + high) / 2
        low, high = (middle, high) if spare(middle) >= 0.0 else (low, middle)
    return low, _along(points, low, "head")
