"""(0.611) «Corrigir»: a finding fixed in one click when there is one answer (the plan's contract, §0.6). Each fix says
what it will do before it is done, and is one undo step:

    found = fix_for(doc, finding)      -> (words, do()) or None

Fixes so far: a wall whose U is over the REH's highest → the catalogue's wall type that passes, of the nearest
thickness (the ETICS or the cavity wall with insulation)."""

from ..i18n import lang, t
from ..ifc import catalog


def spec_u(spec):
    """A type's U (W/(m²·K)) by its layers (EN ISO 6946, as ifc_data.thermal_transmittance): None when a layer's
    material has no λ."""
    from ..ifc.ifc_data import FLOW, SURFACE
    flow = next((f for cls, f in FLOW if cls == "IfcWall"), None)
    resistance = sum(SURFACE[flow]) if flow is not None else 0.17
    for key, thickness in spec.layers or ():
        material = catalog.MATERIALS.get(key)
        if material is None or not material.conductivity or thickness <= 0:
            return None
        resistance += thickness / material.conductivity
    return 1.0 / resistance if resistance > 0 else None


def _wall_u(doc, finding):
    limit = finding.limit
    guid = finding.subject.id
    if limit is None or doc.get(guid) is None:
        return None
    try:
        thickness = doc.ifc.wall_params(guid)[2]
    except (ValueError, TypeError, AttributeError, RuntimeError):
        return None
    passing = [(s, spec_u(s)) for s in catalog.types() if s.kind == "wall" and not catalog.load_bearing_wall(s)]
    passing = [(s, u) for s, u in passing if u is not None and u <= float(limit) + 1e-9]
    if not passing:
        return None
    spec, u = min(passing, key=lambda p: (abs(p[0].thickness - thickness), p[1]))
    name = spec.name_pt if lang() == "pt" else spec.name_en

    def do():
        from ..model import bim
        bim.set_type(doc, guid, spec)

    return t("verify.fix.wall_type", name=name, u="{:.2f}".format(u).replace(".", ",")), do


def fix_for(doc, finding):
    """(words saying what it does, do()) for a failing finding with one answer, else None."""
    if finding is None or finding.status != "fail":
        return None
    rule = finding.rule
    if rule.measure == "u" and finding.subject.kind == "wall":
        return _wall_u(doc, finding)
    return None
