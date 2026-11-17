"""(0.611) «Corrigir»: a finding fixed in one click when there is one answer (the plan's contract, §0.6). Each fix says
what it will do before it is done, and is one undo step:

    found = fix_for(doc, finding)      -> (words, do()) or None

Fixes so far: a wall whose U is over the REH's highest → the catalogue's wall type that passes, of the nearest
thickness (the ETICS or the cavity wall with insulation); (0.621) a wall short of the RRAE's DnT,w → the catalogue's
wall type that reaches it."""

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


def spec_rw(spec):
    """(0.621) A wall type's Rw (dB) as the program estimates it (ifc_data.sound_reduction): the catalogue's tested
    value, else by its mass — two heavy leaves with wool between them a little more. None when a layer has no
    density."""
    from ..core import acoustics
    if spec.key in catalog.SOUND:
        return float(catalog.SOUND[spec.key])
    masses = []
    for key, thickness in spec.layers or ():
        material = catalog.MATERIALS.get(key)
        if material is None or not material.density or thickness <= 0:
            return None
        masses.append((thickness * material.density, thickness, material.name_pt))
    rw = acoustics.mass_law(sum(m for m, _t, _n in masses))
    if rw is None:
        return None
    for k, (_m, thickness, name) in enumerate(masses):
        if thickness >= acoustics.CAVITY - 1e-9 and acoustics.absorbent(name) and \
                sum(m for m, _t, _n in masses[:k]) >= acoustics.LEAF and \
                sum(m for m, _t, _n in masses[k + 1:]) >= acoustics.LEAF:
            rw += acoustics.CAVITY_BONUS
            break
    return float(int(round(rw)))


def _wall_sound(doc, finding):
    """(0.621) A wall between dwellings (or against a common area, a garage, a shop) short of the RRAE's DnT,w: the
    catalogue's wall type that reaches it, of the nearest thickness — not a load-bearing one (that is the
    engineer's)."""
    guid = finding.subject.id
    if finding.limit is None or finding.value is None or doc.get(guid) is None:
        return None
    e = doc.ifc.by_guid(guid)
    now = doc.ifc.sound_reduction(e) if e is not None else None
    if now is None:
        return None
    needed = now[0] + float(finding.limit) - float(finding.value)
    try:
        thickness = doc.ifc.wall_params(guid)[2]
    except (ValueError, TypeError, AttributeError, RuntimeError, KeyError):
        return None
    passing = [(s, spec_rw(s)) for s in catalog.types() if s.kind == "wall" and not catalog.load_bearing_wall(s)]
    passing = [(s, rw) for s, rw in passing if rw is not None and rw >= needed - 1e-9]
    if not passing:
        return None
    spec, rw = min(passing, key=lambda p: (abs(p[0].thickness - thickness), -p[1]))
    name = spec.name_pt if lang() == "pt" else spec.name_en

    def do():
        from ..model import bim
        bim.set_type(doc, guid, spec)

    return t("verify.fix.wall_sound", name=name, rw="{:.0f}".format(rw)), do


def _fire(doc, finding):
    """(0.614) The fire resistance the SCIE asks for written on the element's type — all its elements have it — (or on
    the element, with no type): R for a column or a beam, REI for a slab or a wall."""
    import ifcopenshell.util.element as ue
    from ..model import bim
    guid = finding.subject.id
    if finding.limit is None or doc.get(guid) is None:
        return None
    value = "{} {:.0f}".format("R" if finding.subject.kind in ("column", "beam") else "REI", float(finding.limit))
    e = doc.ifc.by_guid(guid)
    type_ = ue.get_type(e) if e is not None else None
    if type_ is not None:
        def do():
            bim.set_type_entity_property(doc, type_.GlobalId, "FireRating", value)
        return t("verify.fix.fire_type", value=value, name=type_.Name or ""), do
    pset = "Pset_{}Common".format(e.is_a()[3:])

    def do_one():
        bim.set_property(doc, guid, pset, "FireRating", value)
    return t("verify.fix.fire_element", value=value), do_one


def _pipe(doc, finding):
    """(0.617) A water pipe too fast or too slow: the catalogue's diameter for its design flow."""
    from ..model import bim, water_calc
    guid = finding.subject.id
    row, _net = water_calc.of_pipe(doc, guid)
    if row is None or row["qa"] <= 0:
        return None
    spec = bim.water_size_for(row["qc"])
    if spec is None or (row["outer"] is not None and abs(row["outer"] - spec.profile[0]) < 1e-6):
        return None                                     # (the best the catalogue has already)

    def do():
        bim.size_water(doc, pipes=[guid])
    return t("verify.fix.pipe", d="{:.0f}".format(spec.profile[0] * 1000.0)), do


def _drain(doc, finding):
    """(0.637) A drain pipe too thin or too full: its network sized («Dimensionar esgotos», for its pipes only) — when
    that changes this pipe."""
    from ..ifc import catalog
    from ..model import bim, drain_calc
    guid = finding.subject.id
    row, net = drain_calc.of_pipe(doc, guid)
    if row is None or net["why"]:
        return None
    specs = [(catalog.BY_KEY[k].profile[0], catalog.BY_KEY[k]) for k in drain_calc.SIZES if k in catalog.BY_KEY]
    if guid not in drain_calc.sizes(net, specs):
        return None                                     # (the best the catalogue has already)
    pipes = set(net["pipes"])

    def do():
        bim.size_drains(doc, pipes=pipes)
    return t("verify.fix.drains"), do


def _fire_equipment(doc, finding):
    """(0.641) A storey short of extinguishers, or a room's door too far from one: the fire proposal for that storey
    (model/fire_equipment.propose) — when it has something to put."""
    from ..model import bim
    storey = finding.subject.storey
    items = bim.propose_fire(doc, storey)
    if not any(kind == "extinguisher" for kind, _p, _i, _h in items):
        return None

    def do():
        bim.apply_fire_proposal(doc, bim.propose_fire(doc, storey), storey)
    return t("verify.fix.fire"), do


def _solar(doc, finding):
    """(0.639) A glazed opening over the REH's solar factor: a light roller shutter outside, said on this window —
    when that is enough."""
    from ..core import solar
    from ..model import bim, solar_gain
    guid = finding.subject.id
    r = solar_gain.of_window(doc, guid)
    if r is None or r["gt_max"] is None or r["protection"] == "roller":
        return None
    e = doc.ifc.by_guid(guid)
    single = solar.is_single(doc.ifc.opening_design(e).glass)
    if solar.total(r["g"], "roller", "light", single) * r["fo"] * r["ff"] > r["gt_max"] + 1e-6:
        return None

    def do():
        bim.set_solar_protection(doc, guid, "roller", "light")
    return t("verify.fix.solar"), do


def _heater(doc, finding):
    """(0.638) A water heater too small: the least capacity of its kind that is what is asked."""
    from ..core import hot_water as hw
    from ..core.appliances import HEATERS
    from ..model import bim, hot_water
    guid = finding.subject.id
    h = hot_water.of_heater(doc, guid)
    if h is None or h["needed"] is None:
        return None
    best = hw.smallest(HEATERS[h["kind"]][1], h["needed"])
    if best <= h["capacity"] + 1e-9:
        return None                                     # (its kind has none larger)

    def do():
        bim.size_heater(doc, guid)
    return t("verify.fix.heater", c=hot_water.capacity_text(h["how"], best)), do


def _downpipes(doc, finding):
    """(0.631) A run of gutters with too few downpipes (or none): this gutter given one at each end — when it has not
    both already."""
    from ..model import bim
    guid = finding.subject.id
    try:
        now = doc.ifc.gutter_downpipes(guid)
    except Exception:                                   # noqa: BLE001
        return None
    if now == "ambos":
        return None

    def do():
        bim.set_gutter(doc, guid, downpipes="ambos")
    return t("verify.fix.downpipes"), do


def fix_for(doc, finding):
    """(words saying what it does, do()) for a failing finding with one answer, else None."""
    if finding is None:
        return None
    rule = finding.rule
    if finding.status == "fail" and rule.measure == "u" and finding.subject.kind == "wall":
        return _wall_u(doc, finding)
    if finding.status == "fail" and rule.measure == "dntw" and finding.subject.kind == "wall":      # (0.621)
        return _wall_sound(doc, finding)
    if finding.status == "fail" and rule.measure == "tubos_queda" and finding.subject.kind == "gutter":   # (0.631)
        return _downpipes(doc, finding)
    if finding.status == "fail" and rule.measure in ("extintores", "distancia_extintor"):                 # (0.641)
        return _fire_equipment(doc, finding)
    if finding.status == "fail" and rule.measure == "fator_solar" and finding.subject.kind == "window":   # (0.639)
        return _solar(doc, finding)
    if finding.status == "fail" and rule.measure == "capacidade" and finding.subject.kind == "heater":   # (0.638)
        return _heater(doc, finding)
    if finding.status == "fail" and rule.measure in ("diametro", "enchimento") and finding.subject.kind == "drain":
        return _drain(doc, finding)                                                                   # (0.637)
    if finding.status == "fail" and rule.measure == "velocidade" and finding.subject.kind == "pipe":
        return _pipe(doc, finding)
    # (0.614) a fire resistance short or not given: the one asked for, recorded
    if rule.measure == "resistencia_fogo" and finding.status in ("fail", "unknown"):
        return _fire(doc, finding)
    return None
