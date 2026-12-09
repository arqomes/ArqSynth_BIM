"""(0.617) Water supply sizing (chapter F of docs/PLANO-RECURSOS-EM-FALTA.md), as Portugal's Decreto Regulamentar 23/95
(Regulamento Geral dos Sistemas Públicos e Prediais de Distribuição de Água e de Drenagem de Águas Residuais) has it for
a building's network — pure numbers, no model:

- each fixture's instantaneous flow (caudal instantâneo, Anexo IV), l/s;
- a stretch's accumulated flow Qa (the sum of the fixtures it feeds) and its design flow Qc — the simultaneity curve
  of Anexo V for a medium level of comfort, never more than Qa itself (one or two fixtures run together);
- the velocity in a pipe of an inner diameter, between 0,5 and 2,0 m/s (art. 94.º);
- the head loss by Flamant's formula, J = 4 b v^(7/4) D^(−5/4) (m/m; b by the pipe's material).

VALUES TO CONFIRM against the published text (written from memory, 2026-11-16) — kept here as data."""

# fixture kind (ifc/sanitary.FIXTURES, the appliances) -> l/s of cold (and of hot) water
FLOWS = {"wc": 0.10, "basin": 0.10, "hand_basin": 0.10, "bidet": 0.10, "shower": 0.15, "bath": 0.25,
         "kitchen_sink": 0.20, "washing_machine": 0.20, "dishwasher": 0.15}
FLOW_ELSE = 0.15
# (0.633) the pressure at a fixture (kPa): the least and the most the regulation allows (DR 23/95, art. 87.º: 50 to
# 600 kPa; 150 to 300 recommended) — to confirm
P_MIN, P_MAX = 50.0, 600.0
V_MIN, V_MAX = 0.5, 2.0             # m/s
# Flamant's b by the material's IFC category
FLAMANT = {"plastic": 0.000134, "copper": 0.000152, "steel": 0.00023, "metal": 0.00023}
FLAMANT_ELSE = 0.000134
FITTINGS = 1.20                     # the fittings' losses: the pipes' lengths 20 % longer (the usual estimate)


def flow_of(kind):
    return FLOWS.get(kind, FLOW_ELSE)


def design_flow(qa):
    """Qc (l/s) of an accumulated flow Qa (l/s): Anexo V's curve (medium comfort), at most Qa."""
    qa = float(qa)
    if qa <= 0:
        return 0.0
    if qa <= 3.5:
        qc = 0.5469 * qa ** 0.5137
    elif qa <= 25.0:
        qc = 0.5226 * qa ** 0.5364
    else:
        qc = 0.2525 * qa ** 0.7587
    return min(qa, qc)


def velocity(qc, inner):
    """m/s of Qc (l/s) in a pipe of inner diameter `inner` (m)."""
    area = 3.141592653589793 * inner * inner / 4.0
    return (qc / 1000.0) / area if area > 0 else 0.0


def head_loss(v, inner, category=None):
    """J (m of water per m of pipe) by Flamant."""
    if v <= 0 or inner <= 0:
        return 0.0
    b = FLAMANT.get((category or "").lower(), FLAMANT_ELSE)
    return 4.0 * b * v ** 1.75 * inner ** -1.25


def smallest(qc, inners):
    """The smallest of the inner diameters (m) in which Qc flows at V_MAX or less — None when none is big enough."""
    for d in sorted(inners):
        if velocity(qc, d) <= V_MAX + 1e-9:
            return d
    return None
