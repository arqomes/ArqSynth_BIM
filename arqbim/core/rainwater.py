"""(0.631) Rainwater off a roof (chapter F, step 5, of docs/PLANO-RECURSOS-EM-FALTA.md): how much falls, how much a
gutter and a downpipe carry. Pure numbers — VALUES TO CONFIRM (docs/VALORES-A-CONFIRMAR.md), written from memory in 0.631; those of
the DR 23/95 read at their source on 2026-12-23 (arts. 210.º, 211.º, 227.º and 231.º, Annexes IX and XIX), nothing to correct:

- the rain: its intensity curves (Anexo IX), I = a · t^b in mm/h for a rain of t minutes — a return period of
  5 years, t = 5 min (art. 210.º 2); the country in three regions (A, B, C);
- the flow off a roof: Q = C · I · A, C = 1 (a roof sheds all of it: art. 211.º), A its area in plan;
- a gutter running level: EN 12056-3's capacities by its section's area — a half-round one 2,78·10⁻⁵ · A^1,25 l/s (A in
  mm²), another shape 3,48·10⁻⁵ · A^1,25 —, 0,9 of it taken;
- a round downpipe: Wyly–Eaton's, Q = 2,5·10⁻⁴ · k^(−1/6) · d^(8/3) · f^(5/3) l/s (d in mm, k = 0,25 mm its roughness,
  f = 0,33 how full it runs);
- (0.741) what gets into its mouth under H of water (art. 231.º 4, Anexo XIX): Qc = (α + β·H/D)·π·D·H·√(2gH), m and m³/s,
  α = 0,453 for a mouth with a sharp edge (0,578 for a conical one), β = 0,350."""

import math

DURATION = 5.0                              # min: the rain's duration taken
# region -> (a, b) of I = a · t^b (mm/h; a return period of 5 years)
CURVES = {"A": (259.26, -0.562), "B": (207.41, -0.562), "C": (311.11, -0.562)}
REGION = "A"                                # the region taken when none is chosen (most of the mainland)
RUNOFF = 1.0
SAFETY = 0.9
ROUGHNESS, FILLING = 0.25, 0.33
SHARP, CONICAL, BETA, G = 0.453, 0.578, 0.350, 9.81


def intensity(region=None, minutes=DURATION):
    """The rain's intensity (mm/h, the same as l/h per m²) in a region."""
    a, b = CURVES.get(region or REGION, CURVES[REGION])
    return a * float(minutes) ** b


def flow(area, region=None, mm_h=None):
    """The flow (l/s) off `area` m² of roof (in plan) — (0.724) mm_h: with the place's own intensity, not a region's."""
    return RUNOFF * (intensity(region) if mm_h is None else float(mm_h)) * max(float(area), 0.0) / 3600.0


def gutter_capacity(section_mm2, half_round=False):
    """What a level gutter of this section (mm²) carries (l/s)."""
    if section_mm2 <= 0:
        return 0.0
    return SAFETY * (2.78e-5 if half_round else 3.48e-5) * float(section_mm2) ** 1.25


def downpipe_capacity(diameter_mm):
    """What a round downpipe of this inner diameter (mm) carries (l/s)."""
    if diameter_mm <= 0:
        return 0.0
    return 2.5e-4 * ROUGHNESS ** (-1.0 / 6.0) * float(diameter_mm) ** (8.0 / 3.0) * FILLING ** (5.0 / 3.0)


def mouth_capacity(diameter_mm, head_mm, alpha=SHARP):
    """(0.741) What gets into a downpipe of this inner diameter (mm) under `head_mm` of water (l/s)."""
    d, h = float(diameter_mm) / 1000.0, float(head_mm) / 1000.0
    if d <= 0 or h <= 0:
        return 0.0
    return 1000.0 * (alpha + BETA * h / d) * math.pi * d * h * math.sqrt(2.0 * G * h)


def downpipes_needed(litres_per_second, diameter_mm):
    """How many downpipes of this diameter a flow asks for (at least one for any flow)."""
    each = downpipe_capacity(diameter_mm)
    if litres_per_second <= 1e-9 or each <= 0:
        return 0
    return max(1, int(math.ceil(litres_per_second / each - 1e-9)))
