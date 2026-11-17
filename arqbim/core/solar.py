"""(0.639) The solar factor of a glazed opening (chapter B, step 4, of docs/PLANO-RECURSOS-EM-FALTA.md), as Portugal's REH
asks it in summer — pure numbers, no model:

- the glass's own solar factor g⊥ by how thick the glazing is (single, double, triple) — an estimate, replaced by the
  maker's when written;
- a sun protection's (a roller shutter, louvred shutters, an awning outside; a curtain, a blind, shutters inside): the
  factor of the opening with it shut over the reference glass, by its colour (light, medium, dark) — gT = g⊥ ·
  gTvc / 0,75 (0,85 over single glass);
- the most the regulation allows, gT,max, by the building's thermal inertia and the summer zone, for the openings not
  facing the north quadrant of a room whose openings are over 5 % of its floor — and less, in proportion, when they
  are over 15 % of it: gT,max · 0,15 / (Aenv / Apav).

(0.640) What is compared with that limit is gT · Fo · Ff: Fo the shading of the overhang over the opening, by the
angle it is seen under from the opening's middle (0°, 30°, 45°, 60° — between them, in proportion) and the way the
opening faces. Ff, of what stands beside it, is still 1: its table is to be given (FINS) — the safe side.

VALUES TO CONFIRM against the published text (written from memory, 2026-11-17: Portaria 138-I/2021 and the
Despacho's table of protections) — kept here as data."""

# g⊥ of the glass by the glazing's thickness (m): single, double, triple — clear glass
GLASS_G = ((0.010, 0.85), (0.030, 0.75), (None, 0.65))
REFERENCE = {"single": 0.85, "double": 0.75}        # the reference glass the protections' factors are given over
TONES = ("light", "medium", "dark")
# protection -> (it is outside, its factor over double glass by tone, over single glass by tone)
PROTECTIONS = {
    "roller": (True, (0.04, 0.07, 0.09), (0.07, 0.10, 0.13)),             # persiana de réguas (o estore)
    "louvres": (True, (0.04, 0.05, 0.06), (0.05, 0.08, 0.10)),            # portadas de lâminas
    "shutters": (True, (0.03, 0.05, 0.06), (0.04, 0.07, 0.09)),           # portadas opacas
    "venetian": (True, (0.09, 0.09, 0.09), (0.14, 0.14, 0.14)),           # estore veneziano exterior
    "awning": (True, (0.04, 0.06, 0.08), (0.07, 0.09, 0.12)),             # toldo de lona opaca
    "curtain": (False, (0.37, 0.46, 0.55), (0.33, 0.44, 0.54)),           # cortina opaca interior
    "sheer": (False, (0.38, 0.48, 0.58), (0.36, 0.46, 0.56)),             # cortina ligeiramente transparente
    "blind": (False, (0.47, 0.59, 0.69), (0.45, 0.56, 0.65)),             # estore interior de lâminas
    "inner_shutters": (False, (0.35, 0.46, 0.58), (0.30, 0.40, 0.50)),    # portadas interiores
}
INERTIAS = ("fraca", "media", "forte")
# gT,max by thermal inertia and summer zone
LIMITS = {"fraca": {"V1": 0.15, "V2": 0.10, "V3": 0.10},
          "media": {"V1": 0.56, "V2": 0.56, "V3": 0.50},
          "forte": {"V1": 0.56, "V2": 0.56, "V3": 0.50}}
SMALL, LARGE = 0.05, 0.15           # the openings' area over the room's floor: none asked up to 5 %; less over 15 %
NORTH = 45.0                        # ° either side of north: the north quadrant (north-west to north-east), exempt


# (0.640) Fo in summer, by the way the opening faces (N; NE and NW; E and W; SE and SW; S), at 30°, 45° and 60°
OVERHANG_ANGLES = (30.0, 45.0, 60.0)
OVERHANG = {"N": (0.98, 0.97, 0.94), "NE": (0.86, 0.78, 0.70), "E": (0.75, 0.64, 0.55),
            "SE": (0.68, 0.57, 0.50), "S": (0.63, 0.55, 0.52)}
SECTORS = ("N", "NE", "E", "SE", "S", "SE", "E", "NE")      # every 45° from the north round by the east
FINS = {}                           # Ff by facing and side: not given yet — 1


def sector(degrees):
    """"N" | "NE" (and NW) | "E" (and W) | "SE" (and SW) | "S" — or None."""
    if degrees is None:
        return None
    return SECTORS[int(round((degrees % 360.0) / 45.0)) % 8]


def overhang_factor(angle, degrees):
    """Fo: how much of the summer sun an overhang seen under `angle` (°, from the opening's middle) lets on to an
    opening facing `degrees` — 1 with none (or no direction), the table's between its angles in proportion, the 60°
    one beyond."""
    values = OVERHANG.get(sector(degrees))
    if values is None or angle is None or angle <= 0:
        return 1.0
    xs, ys = (0.0,) + OVERHANG_ANGLES, (1.0,) + values
    for k in range(1, len(xs)):
        if angle <= xs[k]:
            return round(ys[k - 1] + (ys[k] - ys[k - 1]) * (angle - xs[k - 1]) / (xs[k] - xs[k - 1]), 3)
    return ys[-1]


def fin_factor(left, right, degrees):
    """Ff: of what stands beside the opening — 1 until its table is given (FINS)."""
    return 1.0


def glass_g(thickness):
    for limit, g in GLASS_G:
        if limit is None or thickness <= limit + 1e-9:
            return g
    return GLASS_G[-1][1]


def is_single(thickness):
    return thickness <= GLASS_G[0][0] + 1e-9


def tone_of(colour):
    """"light" | "medium" | "dark" by a colour (r, g, b in 0…1): how bright it is."""
    r, g, b = (float(c) for c in colour[:3])
    bright = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return "light" if bright > 0.6 else "medium" if bright > 0.3 else "dark"


def total(g, protection=None, tone="light", single=False):
    """gT: the opening's solar factor with its protection shut — the glass's g alone with none."""
    if not protection or protection not in PROTECTIONS:
        return round(float(g), 3)
    _outside, double, alone = PROTECTIONS[protection]
    k = TONES.index(tone) if tone in TONES else 0
    factor, reference = (alone[k], REFERENCE["single"]) if single else (double[k], REFERENCE["double"])
    return round(float(g) * factor / reference, 3)


def azimuth(normal):
    """° from the north (the plan's +Y) round by the east, of an outward normal in plan: 0 north, 90 east, 180 south,
    270 west; None for no direction."""
    import math
    x, y = float(normal[0]), float(normal[1])
    if abs(x) < 1e-9 and abs(y) < 1e-9:
        return None
    return math.degrees(math.atan2(x, y)) % 360.0


def faces_north(degrees):
    """In the north quadrant (north-west to north-east)?"""
    if degrees is None:
        return False
    away = min(degrees % 360.0, 360.0 - degrees % 360.0)
    return away <= NORTH + 1e-6


def limit(inertia, zone, ratio):
    """gT,max for an opening of a room whose openings are `ratio` of its floor (0…1), or None: nothing asked (no
    summer zone chosen, openings of 5 % of the floor or less)."""
    most = LIMITS.get(inertia or "media", LIMITS["media"]).get(zone or "")
    if most is None or ratio is None or ratio <= SMALL + 1e-9:
        return None
    if ratio > LARGE + 1e-9:
        return round(most * LARGE / ratio, 3)
    return most
