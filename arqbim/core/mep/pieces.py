"""(0.739) The networks' pieces with the shape of real ones (docs/ARQSYNTH_AUTOMEP.md §7-O; the request's §38 and §39): how a bend, a
tee, a wye or a reducer holds the pipes that come to it — a socket with its ring, a pressed sleeve, a soldered cup, a flange —, by what
the pipes are made of; and the pieces that stand on a pipe: the shut-off valves, a check valve, a safety valve, a meter, a cleanout, a
stack's cowl.

Pure numbers, no model. Lengths in metres; a pipe's `d` is its outer diameter. The sizes are the drawing's — near the usual pieces of each
kind, of no maker and from no catalogue: TO CONFIRM with the product chosen (docs/VALORES-A-CONFIRMAR.md)."""

import math
from dataclasses import dataclass

RING, GLUE, PRESS, SOLDER, THREAD, SLEEVE, FLANGE = "ring", "glue", "press", "solder", "thread", "sleeve", "flange"
JOINTS = (RING, GLUE, PRESS, SOLDER, THREAD, SLEEVE, FLANGE)
LEAST = 0.006                       # m: a socket shorter than this is not made
LIP = 0.030                         # m: a rectangular duct's flange stands out this much…
THICK = 0.010                       # m: …and is this thick on each side of the joint


def joint(kind, material="", category="", falls=None):
    """How pipes of this material are joined: one of JOINTS. kind: "pipe" | "duct" (a round one) | "conduit"; material, category: the
    pipe's material's; falls: whether it is a drain (None: not known)."""
    if kind == "duct":
        return SLEEVE
    if kind == "conduit":
        return GLUE
    name, category = (material or "").lower(), (category or "").lower()
    if any(word in name for word in ("pex", "multicamada", "multilayer")):
        return PRESS
    if category == "copper" or "cobre" in name or "copper" in name:
        return SOLDER
    if category in ("steel", "metal", "iron") or any(word in name for word in ("aço", "aco ", "steel", "ferro", "iron")):
        return THREAD
    return GLUE if falls is False else RING


def reach(how, d):
    """m: how far a socket goes over a pipe of this diameter."""
    if how in (RING, GLUE):
        return 0.014 + 0.32 * d
    if how == PRESS:
        return 0.012 + 0.65 * d
    if how == SOLDER:
        return 0.001 + 0.65 * d
    if how == THREAD:
        return 0.005 + 0.50 * d
    return 0.050


def socket(how, d, length, inner=None):
    """[(radius, along)] round a socket's section, for a pipe of diameter d that goes `length` into it: along is 0 where the pipe ends and
    grows over the pipe; under 0 it is over the fitting, which is of the radius `inner` there (None: the pipe's)."""
    r, L = d / 2.0, float(length)
    back = r if inner is None else float(inner)
    if how == RING:
        w, b = max(0.0025, 0.030 * d), min(max(0.0020, 0.025 * d), 0.09 * L)
        return [(back, -2 * w), (r + w, 0.0), (r + w, 0.42 * L), (r + w + b, 0.42 * L + 2 * b), (r + w + b, 0.80 * L), (r + w, 0.80 * L + 2 * b),
                (r + w, L), (r, L)]
    if how == PRESS:                                # (the stop's collar, the steel sleeve with the mark of the jaws)
        w = max(0.0018, 0.050 * d)
        return [(back, -2.2 * w), (r + 1.8 * w, -0.3 * w), (r + 1.8 * w, 0.12 * L), (r + w, 0.12 * L), (r + w, 0.44 * L), (r + 0.4 * w, 0.44 * L + 1.4 * w),
                (r + 0.4 * w, 0.68 * L - 1.4 * w), (r + w, 0.68 * L), (r + w, L), (r, L)] if L > 12 * w else [
                    (back, -2.2 * w), (r + 1.2 * w, 0.0), (r + 1.2 * w, L), (r, L)]
    if how == THREAD:
        w = max(0.0030, 0.090 * d)
        return [(back, -2 * w), (r + 0.8 * w, 0.0), (r + 0.8 * w, 0.55 * L), (r + 1.3 * w, 0.55 * L), (r + 1.3 * w, L), (r, L)]
    if how == SLEEVE:                               # (a round duct's: the bead where the two meet)
        w, b = 0.002, 0.006
        return [(back, -0.35 * L), (r + w, -0.35 * L), (r + w, -b), (r + b, -0.3 * b), (r + b, 0.3 * b), (r + w, b), (r + w, L), (r, L)]
    w = max(0.0010, 0.045 * d) if how == SOLDER else max(0.0015, 0.030 * d)
    return [(back, -2 * w), (r + w, 0.0), (r + w, L), (r, L)]


# ---------------------------------------------------------------- the pieces that stand on a pipe

SHUTOFF, ROOM, CHECK, SAFETY, METER, CLEANOUT, COWL = "shutoff", "room_valve", "check", "safety", "meter", "cleanout", "cowl"
KINDS = (SHUTOFF, ROOM, CHECK, SAFETY, METER, CLEANOUT, COWL)
WATER = (SHUTOFF, ROOM, CHECK, SAFETY, METER)       # what goes on a pipe of water
DRAIN = (CLEANOUT, COWL)                            # …on a drain
SHUTS = (SHUTOFF, ROOM)                # …those that shut the water by hand


TAP = "garden_tap"                                   # (0.743) a tap for a hose, on a wall: no piece on a pipe, but of the same parts
TAP_OFF, TAP_OUT = 0.040, 0.115                     # m from the wall: the pipe that comes up to it, the middle of its spout


def tap(d, up):
    """(0.743) [Solid] of a garden tap, its frame an appliance's: X along the wall, Y out of it, Z up. d: the pipe that comes up to it, whose end is
    `up` m over the ground: its plate on the wall, its body, the spout a hose goes on, the key that opens it — one that comes off — and, over it,
    the sign that says the water is not for drinking."""
    r, z = d / 2.0, up + 0.030
    body = 0.55 * d + 0.004
    at = (0.0, 0.0, z)
    return [_rod(0.034, 0.0, 0.006, at, Y, "brass"), _rod(body, 0.006, TAP_OUT, at, Y, "brass"),
            _push(_regular(6, body + 0.004), (0.0, TAP_OFF + 0.030, z), Y, 0.016, "brass"),
            _turn([(0.0, 0.0), (r + 0.006, 0.0), (r + 0.006, 0.022), (body, 0.030), (0.0, 0.030)], (0.0, TAP_OFF, up), Z, "brass"),
            _turn([(0.0, -0.062), (0.0095, -0.062), (0.0095, -0.040), (0.0135, -0.040), (0.0135, -0.026), (0.0110, -0.022), (0.0110, 0.0), (0.0, 0.0)],
                  (0.0, TAP_OUT - 0.012, z), Z, "brass"),
            _turn([(0.0, 0.0), (0.0110, 0.0), (0.0110, body + 0.016), (0.0050, body + 0.022), (0.0050, body + 0.038), (0.0, body + 0.038)], (0.0, 0.080, z), Z, "brass"),
            _push([(-0.030, -0.006), (0.030, -0.006), (0.034, 0.0), (0.030, 0.006), (-0.030, 0.006), (-0.034, 0.0)], (0.0, 0.080, z + body + 0.034), Z, 0.008, "purple"),
            _push([(-0.070, -0.045), (0.070, -0.045), (0.070, 0.045), (-0.070, 0.045)], (0.0, 0.0, up + 0.250), Y, 0.003, "purple"),
            _push([(-0.062, -0.037), (0.062, -0.037), (0.062, 0.037), (-0.062, 0.037)], (0.0, 0.003, up + 0.250), Y, 0.001, "white")]


def half(kind, d):
    """m: half of what a piece takes along the pipe; a cowl's: what it covers of the pipe's end."""
    if kind == CLEANOUT:
        return 0.80 * d + 0.030
    if kind == COWL:
        return 0.030 + 0.30 * d
    if kind == METER:
        return 0.080 + 0.50 * d
    if kind in (CHECK, SAFETY):
        return 0.018 + 0.85 * d
    return 0.020 + 0.90 * d


@dataclass
class Solid:
    """One of a piece's parts, in the piece's axes: Z along the pipe, the way the water goes; Y towards its handle.
    form "turn": `outline` [(radius, along)] turned round `way` from `at`; "push": `outline` [(across, up)] pushed `long` along `way`."""
    form: str
    outline: list
    at: tuple
    way: tuple
    side: tuple                         # the outline's first axis
    look: str                           # a key of LOOKS
    long: float = 0.0


X, Y, Z = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)
LOOKS = {"brass": "latao", "steel": "aco", "cold": "tinta_azul", "hot": "tinta_vermelha", "dark": "aco_preto", "plastic": "pvc", "white": "tinta_branca", "purple": "tinta_roxa"}


def _turn(outline, at, way, look):
    return Solid("turn", outline, at, way, X if way != X else Y, look)


def _push(outline, at, way, long, look, side=None):
    return Solid("push", outline, at, way, side or (X if way != X else Y), look, long)


def _regular(n, radius, turned=0.0):
    return [(radius * math.cos(turned + 2 * math.pi * k / n), radius * math.sin(turned + 2 * math.pi * k / n)) for k in range(n)]


def _rod(radius, low, high, at, way, look):
    return _turn([(0.0, low), (radius, low), (radius, high), (0.0, high)], at, way, look)


def _ends(h, d, look="brass"):
    """The two nuts the pipe goes into, one at each end: (them, how long each is, their radius)."""
    long, radius = 0.008 + 0.35 * d, 0.0055 + 0.66 * d
    six = _regular(6, radius)
    return [_push(six, (0.0, 0.0, -h), Z, long, look), _push(six, (0.0, 0.0, h - long), Z, long, look)], long, radius


def solids(kind, d, hot=False):
    """[Solid] of a piece on a pipe of diameter d. hot: hot water (its handle is red)."""
    r, h = d / 2.0, half(kind, d)
    if kind == CLEANOUT:                            # (a sleeve on the stack, its mouth, the cap that is screwed on)
        w = max(0.0025, 0.030 * d)
        b, mouth, out = w + 0.004, 0.40 * d, r + 0.024 + 0.12 * d
        sleeve = [(r, -h), (r + b, -h), (r + b, -h + 0.018), (r + w, -h + 0.026), (r + w, h - 0.026), (r + b, h - 0.018), (r + b, h), (r, h)]
        return [_turn(sleeve, (0.0, 0.0, 0.0), Z, "plastic"),
                _turn([(0.0, 0.3 * r), (mouth, 0.3 * r), (mouth, out - 0.012), (0.0, out - 0.012)], (0.0, 0.0, 0.0), Y, "plastic"),
                _push(_regular(12, mouth + 0.008), (0.0, out - 0.012, 0.0), Y, 0.012, "plastic"),
                _push([(-0.6 * mouth, -0.006), (0.6 * mouth, -0.006), (0.6 * mouth, 0.006), (-0.6 * mouth, 0.006)], (0.0, out, 0.0), Y, 0.008, "plastic")]
    if kind == COWL:                                # (its collar over the pipe's end, the hat held over it by its feet)
        w, gap, hat = max(0.0025, 0.030 * d), 0.25 * d + 0.010, 0.85 * d + 0.010
        feet = [_push(_regular(4, 0.004), ((r + w / 2) * math.cos(a), (r + w / 2) * math.sin(a), 0.0), Z, gap + 0.004, "plastic")
                for a in (math.pi / 6 + k * 2 * math.pi / 3 for k in range(3))]
        return [_turn([(r, -h), (r + w, -h), (r + w, 0.0), (r, 0.0)], (0.0, 0.0, 0.0), Z, "plastic"), *feet,
                _turn([(0.0, gap), (hat, gap - 0.010), (hat, gap - 0.004), (0.35 * hat, gap + 0.28 * hat), (0.0, gap + 0.32 * hat)], (0.0, 0.0, 0.0), Z, "plastic")]
    out, nut, wide = _ends(h, d)
    a = h - nut
    if kind == METER:                               # (its body, the works with their face, the lid open)
        body, works = 0.030 + 0.55 * d, 0.036 + 0.20 * d
        top = body + 0.034
        out += [_turn([(r, -a), (r + 0.006, -a), (0.80 * body, -0.55 * a), (0.80 * body, 0.55 * a), (r + 0.006, a), (r, a)], (0.0, 0.0, 0.0), Z, "brass"),
                _turn([(0.0, 0.0), (works, 0.0), (works, top - 0.006), (0.92 * works, top), (0.0, top)], (0.0, 0.0, 0.0), Y, "brass"),
                _rod(0.84 * works, top, top + 0.003, (0.0, 0.0, 0.0), Y, "white"),
                _push([(-0.18 * works, -0.10 * works), (0.18 * works, -0.10 * works), (0.18 * works, 0.10 * works), (-0.18 * works, 0.10 * works)],
                      (0.0, top + 0.003, 0.25 * works), Y, 0.0015, "dark")]
        return out
    bulge = (0.78 if kind in (SHUTOFF, ROOM) else 0.70) * d + 0.006
    out.append(_turn([(r, -a), (0.90 * wide, -a), (bulge, -0.45 * a), (bulge, 0.45 * a), (0.90 * wide, a), (r, a)], (0.0, 0.0, 0.0), Z, "brass"))
    handle = "hot" if hot else "cold"
    if kind == CHECK:                               # (which way the water goes: an arrow on two of its sides)
        q, s = min(0.80 * a, 0.045), min(0.30 * bulge, 0.010)
        arrow = [(-0.4 * s, -q / 2), (0.4 * s, -q / 2), (0.4 * s, 0.05 * q), (s, 0.05 * q), (0.0, q / 2), (-s, 0.05 * q), (-0.4 * s, 0.05 * q)]
        # (an outline's second axis is way × side: against Z when way is Y and side is X)
        return out + [_push([(x, -y) for x, y in arrow], (0.0, bulge - 0.002, 0.0), Y, 0.004, "dark"),
                      _push(arrow, (bulge - 0.002, 0.0, 0.0), X, 0.004, "dark", Y)]
    stem = bulge + 0.010 + 0.10 * d
    if kind == SAFETY:                              # (its spring's bonnet, its knob, where it lets the water out)
        bonnet, tall = 0.40 * d + 0.007, 0.030 + 0.55 * d
        spout = 0.26 * d + 0.004
        return out + [_turn([(0.0, 0.0), (bonnet, 0.0), (bonnet, bulge + tall), (0.72 * bonnet, bulge + tall + 0.006), (0.0, bulge + tall + 0.006)],
                            (0.0, 0.0, 0.0), Y, "brass"),
                      _push(_regular(10, 0.95 * bonnet), (0.0, bulge + tall + 0.006, 0.0), Y, 0.016, "hot"),
                      _turn([(0.0, 0.0), (spout, 0.0), (spout, bulge + 0.014), (1.35 * spout, bulge + 0.014), (1.35 * spout, bulge + 0.022), (0.0, bulge + 0.022)],
                            (0.0, bulge + 0.35 * tall, 0.0), X, "brass")]
    out.append(_rod(0.0035 + 0.14 * d, 0.0, stem, (0.0, 0.0, 0.0), Y, "brass"))
    if kind == ROOM:                                # (its bonnet and its wheel)
        bonnet, wheel = 0.38 * d + 0.006, 0.016 + 0.80 * d
        spokes = [_push([(-wheel + 0.004, -0.0030), (wheel - 0.004, -0.0030), (wheel - 0.004, 0.0030), (-wheel + 0.004, 0.0030)],
                        (0.0, stem - 0.001, 0.0), Y, 0.004, handle, side) for side in (X, Z)]
        return out + [_turn([(0.0, 0.0), (bonnet, 0.0), (bonnet, bulge + 0.004), (0.6 * bonnet, bulge + 0.008), (0.0, bulge + 0.008)], (0.0, 0.0, 0.0), Y, "brass"),
                      _turn([(wheel - 0.007, stem - 0.002), (wheel - 0.002, stem - 0.004), (wheel, stem), (wheel, stem + 0.004), (wheel - 0.002, stem + 0.008),
                             (wheel - 0.007, stem + 0.006)], (0.0, 0.0, 0.0), Y, handle),
                      _rod(0.0055 + 0.14 * d, stem - 0.002, stem + 0.006, (0.0, 0.0, 0.0), Y, handle), *spokes]
    broad, long = 0.0045 + 0.11 * d, 0.045 + 1.9 * d    # (a ball valve's lever, along the pipe: open)
    return out + [_push([(-broad, 0.8 * broad), (broad, 0.8 * broad), (broad, -0.45 * long), (-broad, -0.45 * long)], (0.0, stem - 0.001, 0.0), Y, 0.003, "steel"),
                  _push([(-1.2 * broad, -0.32 * long), (1.2 * broad, -0.32 * long), (1.2 * broad, -long), (-1.2 * broad, -long)], (0.0, stem - 0.003, 0.0), Y, 0.007,
                        handle),
                  _push(_regular(6, 0.0045 + 0.10 * d), (0.0, stem + 0.002, 0.0), Y, 0.0035, "steel")]
