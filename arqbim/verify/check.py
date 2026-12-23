"""(0.417) The whole check: the reader's facts, the subjects (rooms, dwellings, doors, the building) with what the
rules filter on, the rules of the project's laws evaluated on them — a Result: what fails, what passes, what could not
be measured; and each finding said in words («Sala (Fogo A): área 12,40 m² — CTE, art. 40.º e Anexo I: mínimo
14,00 m²»)."""

import weakref
from dataclasses import dataclass, field

import numpy as np

from ..i18n import decimal_sep, lang, t
from . import dwellings as dw
from . import measures as ms
from . import model_checks
from . import project
from . import reader
from . import rules as rules_mod
from . import uses


@dataclass
class Result:
    revision: int = -1
    findings: list = field(default_factory=list)
    packs: list = field(default_factory=list)       # [(Pack, own)]
    settings: dict = field(default_factory=dict)

    @property
    def failures(self):
        return [f for f in self.findings if f.failed]

    def count(self, severity):
        return sum(1 for f in self.findings if f.failed and f.rule.severity == severity)

    def counts(self):
        """{"error", "warning", "excepted", "ok", "unknown"}: how many of each."""
        return {"error": self.count("error"), "warning": self.count("warning"),
                "excepted": sum(1 for f in self.findings if f.excepted),
                "ok": sum(1 for f in self.findings if f.status == "ok"),
                "unknown": sum(1 for f in self.findings if f.status == "unknown")}

    def dwelling_of(self, finding, facts):
        """The dwelling a finding is about (its name), or None: a room's, a door's (of the room inside), its own."""
        s = finding.subject
        if s.kind == "dwelling":
            return s.id
        for g in s.elements:
            if g in facts.of_room:
                return facts.of_room[g]
        if s.kind == "door":
            for side in facts.sides.get(s.id, ()):
                if side in facts.of_room:
                    return facts.of_room[side]
        return None

    def of(self, element):
        """The findings about one room / door (its GlobalId) or dwelling (its name)."""
        return [f for f in self.findings if f.subject.id == element or element in f.subject.elements]


def _building_height(doc):
    try:
        levels = sorted(z for _g, _n, z in doc.storeys())
    except Exception:                                   # noqa: BLE001
        return None, 0
    if not levels:
        return None, 0
    top = levels[-1] + 3.0                               # (the top storey's own height, roughly, until a roof says)
    return round(top - levels[0], 2), len(levels)


def subjects(ctx):
    """{"room": [Subject], "dwelling": […], "door": […], "building": […]}."""
    facts, settings = ctx.facts, ctx.settings
    building_use = settings.get("building_use", "habitacao")
    language = lang()
    out = {"room": [], "dwelling": [], "door": [], "building": [], "stair": [], "ramp": [], "railing": [],
           "window": [], "wall": [], "slab": [], "roof": [], "lot": [], "element": [], "column": [], "beam": [],
           "pipe": [], "gutter": [], "fixture": [], "drain": [], "heater": [], "fire_floor": []}
    # (0.423) the lot, and the building on it — when there is one, or the town plan has values to check
    from ..core import lot as core_lot
    from . import urban
    lot = urban.lot_info(ctx)
    if lot is not None or project.plan_values(settings):
        roles = set((lot or {}).get("roles", {}).values())
        name = (lot or {}).get("name") or t("verify.kind.lot")
        out["lot"].append(ms.Subject("lot", "lot", name, [], props={
            "building_use": building_use, "work": settings.get("work", "nova"), "tem_lote": lot is not None,
            "tem_frente": core_lot.FRONT in roles, "tem_lateral": core_lot.SIDE in roles,
            "tem_posterior": core_lot.BACK in roles, "multifamiliar": len(facts.dwellings) > 1}))
    ranks = {}
    # (0.641) the fire equipment (model/fire_equipment.py): the extinguishers a storey with rooms outside the
    # dwellings asks for, and how far the nearest is from each of those rooms' doors
    from ..model import fire_equipment
    try:
        fire_far, fire_floors = fire_equipment.distances(ctx.doc), fire_equipment.floors(ctx.doc)
    except Exception:                                   # noqa: BLE001
        fire_far, fire_floors = {}, []
    for f in fire_floors:
        out["fire_floor"].append(ms.Subject(
            "fire_floor", f["storey"], f["name"] or t("verify.kind.fire_floor"), list(f["rooms"]), f["storey"],
            props={"building_use": building_use, "extintores": float(f["has"]),
                   "extintores_necessarios": float(f["needed"])}))
    for d in facts.dwellings:
        bedrooms = sorted((g for g in d.rooms if g in facts.rooms and uses.is_bedroom(facts.rooms[g].use)
                           and not facts.rooms[g].external), key=lambda g: -facts.rooms[g].area)
        for k, g in enumerate(bedrooms):
            ranks[g] = k + 1
        out["dwelling"].append(ms.Subject(
            "dwelling", d.name, "{} ({})".format(d.name, d.typology), list(d.rooms),
            props={"typology": d.typology, "building_use": building_use, "bedrooms": d.bedrooms,
                   "t3_ou_mais": "sim" if d.bedrooms >= 3 else "nao"}))
    for g, r in facts.rooms.items():
        d = facts.dwelling_of(g)
        name = r.name or uses.label(r.use, language)
        out["room"].append(ms.Subject(
            "room", g, "{} ({})".format(name, d.name) if d else name, [g], r.storey,
            props={"use": r.use, "external": r.external, "common": uses.is_common(r.use),
                   "typology": d.typology if d else None, "in_dwelling": d is not None,
                   "building_use": building_use, "bedroom_rank": ranks.get(g),
                   "outside": model_checks.outside(r),                    # (0.431: a balcony need not be closed)
                   # (0.622) the RRAE's façade: a bedroom or living area with a façade; the zone chosen in the
                   # settings (none chosen: mixed, the more demanding)
                   "protegido_ruido": ms.sound_protected(ctx, g),
                   "zona_acustica": settings.get("acoustic_zone") or "mista",
                   # (0.624) the SCIE's way out: with one way out (a dead end) or several
                   "saidas": _ways(ctx, g),
                   # (0.641) the SCIE's extinguishers: from its doors to the nearest one of its storey
                   "tem_extintores": fire_far.get(g) is not None, "distancia_extintor": fire_far.get(g),
                   # (0.628) the RTIEBT's volumes: a room with a bath or a shower
                   "tem_banho": any(kind in ("bath", "shower") for _id, kind in facts.inside.get(g, ()))}))
    sides = facts.sides or dw.door_sides(facts.rooms.values(), facts.doors)
    for door in facts.doors:
        a, b = sides.get(door.guid, (None, None))
        if a is None and b is None:
            continue
        ra, rb = facts.rooms.get(a), facts.rooms.get(b)
        role = "compartimento"
        if a is None or b is None:                       # (a «~place» in no room is inside: not an entrance)
            role = "entrada_edificio"
        elif uses.is_common(ra.use if ra else None) or uses.is_common(rb.use if rb else None):
            role = "acesso_comum"
        elif "arrumos" in (ra.use if ra else None, rb.use if rb else None):
            role = "secundaria"
        obj = ctx.doc.get(door.guid)
        inside = rb if ra is None else ra
        where = (inside.name or uses.label(inside.use, language)) if inside else ""
        name = "{} — {}".format(obj.name if obj is not None else t("verify.door"), where) if where else \
            (obj.name if obj is not None else t("verify.door"))
        out["door"].append(ms.Subject("door", door.guid, name, [door.guid], door.storey,
                                      props={"role": role, "building_use": building_use}))
    height, storeys = _building_height(ctx.doc)
    if settings.get("height") is not None:
        height = float(settings["height"])
    out["building"].append(ms.Subject("building", "building", t("verify.building"), [],
                                      props={"building_use": building_use, "height": height, "storeys": storeys,
                                             "work": settings.get("work", "nova")}))
    # (0.419) the corridors' length (a short one may be narrower: CTE art. 44.º n.º 2); a bedroom's area band (the
    # square it must hold: CTE art. 41.º c)
    for s in out["room"]:
        if s.props["use"] in ("corredor", "vestibulo"):
            length = ms.measure(ctx, s, "comprimento")
            s.props["curto"] = "sim" if length is not None and length <= 1.50 + 1e-6 else "nao"
        area = facts.rooms[s.id].area
        s.props["faixa_area"] = "menos_de_7" if area < 7.0 - 1e-6 else ("7_a_10.5" if area < 10.5 - 1e-6
                                                                        else "10.5_ou_mais")
        # (0.421) the RGEU's art. 69.º bands
        s.props["faixa_69"] = "menos_9.5" if area < 9.5 - 1e-6 else ("9.5_a_12" if area < 12.0 - 1e-6 else (
            "12_a_15" if area < 15.0 - 1e-6 else "15_ou_mais"))
    # (0.419) the stairs, ramps and railings: where they are — in a dwelling, or in common use
    band = "acima_28" if height is not None and height > 28.0 + 1e-6 else "ate_28"
    has_common = any(uses.is_common(r.use) for r in facts.rooms.values())
    locate = _locator(facts)
    for obj in list(ctx.doc.objects.values()):
        kind = {"IfcStair": "stair", "IfcRamp": "ramp", "IfcRailing": "railing"}.get(getattr(obj, "ifc_class", ""))
        if kind is None or getattr(obj, "mesh", None) is None:
            continue
        lo, hi = (np.asarray(c, dtype=float) for c in obj.mesh.bounds())
        room = locate(obj.storey, (lo[0] + hi[0]) / 2.0, (lo[1] + hi[1]) / 2.0)
        in_dwelling = room is not None and room in facts.of_room
        common = (room is not None and uses.is_common(facts.rooms[room].use)) or (has_common and not in_dwelling)
        props = {"common": common, "in_dwelling": in_dwelling, "height_band": band, "building_use": building_use}
        if kind == "ramp":                                   # (0.421: DL 163/2006, 2.5.4 — a short ramp)
            length = ms.measure(ctx, ms.Subject("ramp", obj.id, ""), "comprimento_lanco")
            props["rampa_curta"] = "sim" if length is not None and length <= 5.0 + 1e-6 else "nao"
        out[kind].append(ms.Subject(kind, obj.id, obj.name or t("verify.kind." + kind), [obj.id], obj.storey,
                                    props=props))
    # (0.422) the walls, slabs and roofs: what their layers touch, a double wall's outer leaf, a slab on the ground
    import ifcopenshell.util.element as ue
    try:
        storey_levels = {g: z for g, _n, z in ctx.doc.storeys()}
        low = min(storey_levels.values()) if storey_levels else 0.0
        lowest = {g for g, z in storey_levels.items() if abs(z - low) < 1e-6}
    except Exception:                                   # noqa: BLE001
        storey_levels, lowest = {}, set()
    work = settings.get("work", "nova")
    risk = risk_category(building_use, storey_levels)                # (0.614: the SCIE's)
    out["building"][0].props["categoria_risco"] = risk
    for obj in list(ctx.doc.objects.values()):
        cls = getattr(obj, "ifc_class", "")
        kind = "wall" if cls in ("IfcWall", "IfcWallStandardCase") else {"IfcSlab": "slab", "IfcRoof": "roof",
                                                                          "IfcColumn": "column",
                                                                          "IfcBeam": "beam"}.get(cls)
        if kind is None or getattr(obj, "mesh", None) is None:
            continue
        e = ctx.doc.ifc.by_guid(obj.id)
        if e is None:
            continue
        props = {"building_use": building_use, "work": work, "intervencao": "sim" if work != "nova" else "nao",
                 "tem_lote": lot is not None,                       # (0.424)
                 # (0.609) the REH: the project's climatic zones; what is demolished is not checked
                 "zona_inverno": settings.get("climate_winter") or "", "zona_verao": settings.get("climate_summer") or "",
                 "a_demolir": ctx.doc.status_of(obj.id) == "DEMOLISH",
                 "categoria_risco": risk}                                   # (0.614: the SCIE)
        if kind in ("wall", "slab"):                    # (0.621) what the RRAE asks of it, by the rooms on its sides
            props["separacao"] = ms.sound_kind(ctx, obj.id) or ""
        if kind == "slab":                              # (0.623) …and footsteps over a bedroom or living room
            props["percussao"] = ms.impact_kind(ctx, obj.id) or ""
        if kind == "wall":
            props["exterior"] = _is_external(e)
            props["estrutural"] = _load_bearing(e)
        elif kind == "slab":
            lo, hi = (np.asarray(c, dtype=float) for c in obj.mesh.bounds())
            level = storey_levels.get(obj.storey)
            props["on_ground"] = obj.storey in lowest and level is not None and abs(float(hi[2]) - level) < 0.35
        out[kind].append(ms.Subject(kind, obj.id, obj.name or t("verify.kind." + kind), [obj.id], obj.storey,
                                    props=props))
    # (0.420) the windows (and glazed doors) to the outside, of the rooms they light
    from . import measures as _ms
    from ..model import solar_gain
    language_ = lang()
    try:
        solar = solar_gain.windows(ctx.doc)
    except Exception:                                   # noqa: BLE001
        solar = {}
    for w in facts.windows:
        a, b = facts.window_sides.get(w.guid, (None, None))
        if (a is None) == (b is None) or _ms.glazing(ctx, w.guid) <= 1e-6:
            continue
        room = facts.rooms.get(a if b is None else b)
        if room is None:
            continue
        obj = ctx.doc.get(w.guid)
        name = "{} — {}".format(obj.name if obj is not None else "", room.name or uses.label(room.use, language_))
        sun = solar.get(w.guid)                             # (0.639) its solar factor against the REH's
        out["window"].append(ms.Subject("window", w.guid, name, [w.guid], w.storey,
                                        props={"habitable": uses.is_habitable(room.use),
                                               "in_dwelling": room.guid in facts.of_room,
                                               "use": room.use, "building_use": building_use,
                                               "tem_lote": lot is not None,           # (0.424)
                                               "sol_conta": sun is not None and sun["gt_max"] is not None,
                                               "fator_solar": sun["value"] if sun is not None else None,   # (0.640: gT · Fo · Ff)
                                               "fator_solar_maximo": sun["gt_max"] if sun is not None else None}))
    out["element"] = model_checks.subjects(ctx, building_use)       # (0.431: the elements repeated in one place)
    # (0.617) the cold and hot water pipes that feed fixtures: their velocity (model/water_calc.py)
    from ..model import water_calc
    try:
        nets = water_calc.networks(ctx.doc)
    except Exception:                                   # noqa: BLE001
        nets = []
    for net in nets:
        for guid, row in net["pipes"].items():
            obj = ctx.doc.get(guid)
            if row["qc"] <= 0 or row["v"] is None or obj is None:        # (0.730: what fills a tank too)
                continue
            out["pipe"].append(ms.Subject("pipe", guid, obj.name or t("verify.kind.pipe"), [guid], obj.storey,
                                          props={"rede": net["system"], "building_use": building_use,
                                                 "a_demolir": ctx.doc.status_of(guid) == "DEMOLISH",
                                                 "velocidade": row["v"]}))
    # (0.633) the fixtures on the water networks: the pressure the water reaches each with (its least, cold or hot)
    try:
        reached = water_calc.pressures(ctx.doc)
    except Exception:                                   # noqa: BLE001
        reached = []
    worst = {}
    for r in reached:
        if r["guid"] not in worst or r["pressure"] < worst[r["guid"]]:
            worst[r["guid"]] = r["pressure"]
    # (0.638) the hot water: what stands in the pipes between its heater and each fixture; each heater's capacity
    from ..model import hot_water
    try:
        waits = {r["guid"]: r for r in hot_water.waits(ctx.doc) if r["heater"]}
        heaters = hot_water.heaters(ctx.doc)
    except Exception:                                   # noqa: BLE001
        waits, heaters = {}, []
    for guid, pressure in worst.items():
        obj = ctx.doc.get(guid)
        if obj is None:
            continue
        out["fixture"].append(ms.Subject("fixture", guid, obj.name or t("verify.kind.fixture"), [guid], obj.storey,
                                         props={"building_use": building_use, "pressao": pressure,
                                                "a_demolir": ctx.doc.status_of(guid) == "DEMOLISH",
                                                "tem_equipamento_aq": guid in waits,
                                                "volume_agua_quente": waits[guid]["volume"] if guid in waits
                                                else None}))
    for h in heaters:
        obj = ctx.doc.get(h["guid"])
        if obj is None:
            continue
        out["heater"].append(ms.Subject(
            "heater", h["guid"], obj.name or t("verify.kind.heater"), [h["guid"]], obj.storey,
            props={"building_use": building_use, "a_demolir": ctx.doc.status_of(h["guid"]) == "DEMOLISH",
                   "tipo": h["how"], "sabe_necessidade": h["needed"] is not None,
                   "capacidade": h["capacity"], "capacidade_necessaria": h["needed"]}))
    # (0.637) the sewage and waste water pipes that fixtures drain through (model/drain_calc.py): their diameter
    # against the least asked, their slope, how full they run
    from ..model import drain_calc
    try:
        drains = drain_calc.networks(ctx.doc)
    except Exception:                                   # noqa: BLE001
        drains = []
    for net in drains:
        for guid, row in net["pipes"].items():
            obj = ctx.doc.get(guid)
            if row["qa"] <= 0 or not row["outer"] or obj is None:
                continue
            laid = not row["upright"] and not row["tail"]
            out["drain"].append(ms.Subject(
                "drain", guid, obj.name or t("verify.kind.pipe"), [guid], obj.storey,
                props={"rede": net["system"], "papel": row["role"], "building_use": building_use,
                       "a_demolir": ctx.doc.status_of(guid) == "DEMOLISH", "deitado": laid,
                       "tem_capacidade": row["capacity"] is not None,
                       "diametro": row["outer"] * 1000.0, "diametro_minimo": row["least"],
                       "inclinacao": 100.0 * row["slope"] if laid else None,
                       "enchimento": 100.0 * row["qc"] / row["capacity"] if row["capacity"] else None}))
    # (0.631) the rainwater's gutters: the roof's water against their section and their run's downpipes
    from ..model import rain_calc
    try:
        gutters = rain_calc.gutters(ctx.doc)
    except Exception:                                   # noqa: BLE001
        gutters = []
    for g in gutters:
        obj = ctx.doc.get(g["guid"])
        if obj is None:
            continue
        out["gutter"].append(ms.Subject(
            "gutter", g["guid"], obj.name or t("verify.kind.gutter"), [g["guid"]], obj.storey,
            props={"building_use": building_use, "a_demolir": ctx.doc.status_of(g["guid"]) == "DEMOLISH",
                   "tem_agua": g["run_flow"] > 1e-9,
                   "uso_caleira": 100.0 * g["flow"] / g["capacity"] if g["capacity"] > 0 else None,
                   "tubos_queda": float(g["run_downpipes"]), "tubos_necessarios": float(g["run_needed"])}))
    return out


def risk_category(building_use, levels):
    """(0.614) The SCIE's risk category of a dwelling building (utilização-tipo I): "1"…"4" by its height — the level
    of its highest storey over the reference plane (the storey at 0, the access the firemen have) — and the storeys
    below that plane (DL 220/2008, its table of the UT I: up to 9 m and 1 below, 28 m and 3, 50 m and 5, more).
    "" for another use (their categories go by how many people, not done yet). Values to confirm (regulamentos/PT)."""
    if building_use != "habitacao" or not levels:
        return ""
    zs = list(levels.values()) if isinstance(levels, dict) else list(levels)
    height = max([z for z in zs if z >= -1e-6] or [0.0])
    below = sum(1 for z in zs if z < -0.5)
    for k, (h, b) in enumerate(((9.0, 1), (28.0, 3), (50.0, 5)), 1):
        if height <= h + 1e-6 and below <= b:
            return str(k)
    return "4"


def _load_bearing(e):
    """(0.614) A wall's Pset_WallCommon.LoadBearing."""
    for rel in getattr(e, "IsDefinedBy", None) or ():
        if rel.is_a("IfcRelDefinesByProperties"):
            pset = rel.RelatingPropertyDefinition
            if pset.is_a("IfcPropertySet") and pset.Name == "Pset_WallCommon":
                for prop in pset.HasProperties or ():
                    if prop.Name == "LoadBearing" and prop.is_a("IfcPropertySingleValue"):
                        return bool(prop.NominalValue.wrappedValue) if prop.NominalValue is not None else False
    return False


def _is_external(e):
    """(0.422) A wall's Pset_WallCommon.IsExternal, read straight from its relations (get_pset is slower)."""
    for rel in getattr(e, "IsDefinedBy", None) or ():
        if rel.is_a("IfcRelDefinesByProperties"):
            pset = rel.RelatingPropertyDefinition
            if pset.is_a("IfcPropertySet") and pset.Name == "Pset_WallCommon":
                for prop in pset.HasProperties or ():
                    if prop.Name == "IsExternal" and prop.is_a("IfcPropertySingleValue"):
                        return bool(prop.NominalValue.wrappedValue) if prop.NominalValue is not None else False
    return False


def _locator(facts):
    """room_at(storey, x, y): the room there (its GlobalId), or None."""
    from shapely.geometry import Point
    polys = [(r.storey, g, dw._polygon(r)) for g, r in facts.rooms.items()]

    def room_at(storey, x, y):
        here = Point(float(x), float(y))
        found = [(poly.area, g) for s, g, poly in polys if s == storey and poly.contains(here)]
        return min(found)[1] if found else None
    return room_at


_KEPT = weakref.WeakKeyDictionary()     # document -> (its IFC, key, Result) — (0.424) by the document itself and its
#                                         IFC, not by id(): a new document may have an old one's id and revision


def _ways(ctx, room_guid):
    from ..model import escape_routes
    return escape_routes.ways(ms.escape_route(ctx, room_guid))


def _elements(doc, circulation=False):
    """Whether there are stairs, ramps or railings to check (a project with no rooms yet may have them) — (0.609) or
    walls, slabs, roofs, columns and beams (their U, their fire resistance); circulation: only the first."""
    classes = ("IfcStair", "IfcRamp", "IfcRailing") if circulation else \
        ("IfcStair", "IfcRamp", "IfcRailing", "IfcWall", "IfcWallStandardCase", "IfcSlab", "IfcRoof", "IfcColumn",
         "IfcBeam", "IfcPipeSegment")
    return any(getattr(o, "ifc_class", "") in classes for o in doc.objects.values())


def check(doc, settings=None, all_packs=None, default_country=None, force=False):
    """The Result for the document as it is now (kept until it changes)."""
    job = steps(doc, settings, all_packs, default_country, force)
    while True:
        try:
            next(job)
        except StopIteration as done:
            return done.value


def steps(doc, settings=None, all_packs=None, default_country=None, force=False):
    """(0.424) The check in steps — a generator that stops after the reading and after each rule, its Result the
    value it returns: the watcher goes on with it between the window's events (a big model checked without the
    window standing still); check() runs it through."""
    revision = getattr(doc, "revision", 0)
    settings = settings if settings is not None else project.settings(doc, default_country)
    key = (revision, repr(sorted(settings.items())), rules_mod.GENERATION[0])     # (0.426: a pack changed: again)
    kept = _KEPT.get(doc)
    if kept is not None and kept[0]() is getattr(doc, "ifc", None) and kept[1] == key and not force:
        return kept[2]
    facts = reader.read(doc)
    chosen = project.active(settings, all_packs)
    rules = project.active_rules(settings, all_packs)
    ctx = ms.Context(doc, facts, settings)
    from . import urban
    lot_or_plan = project.plan_values(settings) or urban.lot_info(ctx) is not None
    something = facts.rooms or _elements(doc) or lot_or_plan
    if not (facts.rooms or _elements(doc, circulation=True) or lot_or_plan):
        # (0.614) only walls, slabs and roofs, no rooms yet (a drawing being started): only what is about the elements
        # themselves — their U, their fire resistance —, not the rooms' and facades' rules (they would warn of a
        # «facade» 1 m from another while the plan is being drawn)
        rules = [r for r in rules if (r.topic or "").startswith(("termica.", "fogo.", "aguas."))
                 or r.pack in (project.MODEL_PACK, "BOAS-PRATICAS")]          # (the model's own, the materials')
    findings = []
    if rules and something:
        found = subjects(ctx)
        yield
        for rule in rules:
            findings += rules_mod.run(ctx, [rule], found)
            yield
    result = Result(revision, findings, chosen, settings)
    exceptions = settings.get("exceptions") or {}
    for f in result.findings:                            # (0.418: what the architect accepted, with why)
        if f.status == "fail" and f.key in exceptions:
            f.excepted = dict(exceptions[f.key])
    ifc = getattr(doc, "ifc", None)
    _KEPT[doc] = (weakref.ref(ifc) if ifc is not None else (lambda: None), key, result)
    return result


# ------------------------------------------------------------------ said in words

def number(value, unit):
    if value is None:
        return "—"
    if unit == "min":                                   # (0.614: a fire resistance, in whole minutes)
        return "{:.0f} min".format(float(value))
    if unit == "dB":                                    # (0.620: a sound insulation, in whole decibels)
        return "{:.0f} dB".format(float(value))
    if unit == "kPa":                                   # (0.633: a pressure)
        return "{:.0f} kPa".format(float(value))
    if unit in ("l", "l/min"):                          # (0.638: a tank's litres, a heater's litres a minute)
        return "{:.0f} {}".format(float(value), unit) if unit == "l/min" or float(value) >= 10 \
            else "{:.1f} l".format(float(value)).replace(".", decimal_sep())
    if unit == "mm":                                    # (0.637: a pipe's diameter)
        return "{:.0f} mm".format(float(value))
    if unit == "m/s":                                   # (0.617: a velocity)
        return "{:.2f} m/s".format(float(value)).replace(".", decimal_sep())
    text = "{:.2f}".format(float(value)).replace(".", decimal_sep())
    return {"m": text + " m", "m2": text + " m²", "%": text + " %",
            "W/m2K": text + " W/m²K",                                      # (0.609: a U)
            "x": text + " ×"}.get(unit, text)                              # (0.612: so many times)


def message(finding, packs_by_id=None):
    """«Sala (Fogo A): área útil 12,40 m² — CTE, art. 40.º e Anexo I: mínimo 14,00 m²»."""
    rule, s = finding.rule, finding.subject
    if rule.pack == project.MODEL_PACK:                  # (0.431) a model's warning: what it is, and how much
        amount = number(finding.value, rule.unit) if rule.unit and finding.value else ""
        return t("verify.model_message", subject=s.name, title=rule.title,
                 amount=" ({})".format(amount) if amount else "")
    pack = (packs_by_id.get(rule.pack) if packs_by_id is not None else None) or rules_mod.find(rule.pack)
    short = pack.short if pack is not None else rule.pack
    side = "min" if any(k.startswith("min") for k in rule.limit) else "max"
    text = t("verify.message", subject=s.name, measure=t("verify.m." + rule.measure),
             value=number(finding.value, rule.unit), law=short, article=rule.article,
             side=t("verify.side." + side), limit=number(finding.limit, rule.unit))
    if not rule.confirmed:
        text += t("verify.unconfirmed")
    return text
