"""(0.613) A window's thermal transmittance Uw, estimated by the simplified method of EN ISO 10077-1 (chapter B, step 4, of
docs/PLANO-RECURSOS-EM-FALTA.md):

    Uw = (Ag·Ug + Af·Uf + lg·ψg) / (Ag + Af)

from the Caixilho Studio's design (core/joinery.Design): the glass's area and the frame's (its pieces seen in
elevation), Ug by how thick the glazing is (single, double, triple), Uf by the frame's material, ψg the edge of the
glazing (its spacer) round each pane. ESTIMATES, the usual values of the standard's annexes — to replace by the
manufacturer's declared Uw (written by hand in the window's ThermalTransmittance, which the program then keeps)."""

from . import joinery

# Ug (W/(m²·K)) by the glazing's thickness (m): single glass, double (4/16/4, air), triple
GLASS_U = ((0.010, 5.8), (0.030, 2.8), (None, 1.8))
# Uf (W/(m²·K)) by the frame material's family: aluminium with a thermal break, PVC, wood, steel
FRAME_U = {"aluminium": 3.4, "plastic": 1.8, "wood": 2.0, "steel": 5.9, "metal": 5.9}
FRAME_U_ELSE = 3.4
# ψg (W/(m·K)) of the glazing's edge: an aluminium spacer — in a metal frame, in a PVC or wood one
PSI_METAL, PSI_OTHER = 0.08, 0.06


def glass_u(thickness):
    for limit, u in GLASS_U:
        if limit is None or thickness <= limit + 1e-9:
            return u
    return GLASS_U[-1][1]


def frame_u(category):
    return FRAME_U.get((category or "").lower(), FRAME_U_ELSE)


def uw(design, width, height, frame_category):
    """(Uw, its parts {"Ug", "Uf", "psi", "glass_area", "frame_area", "edge"}) of a window `width` × `height` (m) of this
    design, its frame of a material of this IFC category; None when it has no glass."""
    if width <= 0 or height <= 0:
        return None
    area = width * height
    glass = joinery.glazing_fraction(design, width, height) * area
    if glass <= 1e-6:
        return None
    frame = max(area - glass, 0.0)
    panes = [p for role, p, _a, _b in joinery.pieces(design, width, height, 0.0, 0.1) if role in ("glass", "frosted")]
    edge = 0.0
    for poly in panes:
        pts = list(poly) + [poly[0]]
        edge += sum(((x1 - x0) ** 2 + (z1 - z0) ** 2) ** 0.5 for (x0, z0), (x1, z1) in zip(pts, pts[1:]))
    ug, uf = glass_u(design.glass), frame_u(frame_category)
    psi = PSI_METAL if (frame_category or "").lower() in ("aluminium", "steel", "metal") else PSI_OTHER
    value = (glass * ug + frame * uf + edge * psi) / area
    return round(value, 2), {"Ug": ug, "Uf": uf, "psi": psi, "glass_area": glass, "frame_area": frame, "edge": edge}
