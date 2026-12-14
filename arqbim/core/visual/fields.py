"""(0.713) A component's information as a ficha shows it (pedido §6, §16, §26): each value with where it came from —
the model (read in the IFC), calculated (from its geometry, or from its material's data), entered by hand (the
architect, in the map), from technical documentation, or not available — never invented; the four documentation
levels and what each needs; the checks before a map is published; the observations it carries.

Pure Python: the values are given; nothing here reads a model."""

from dataclasses import dataclass, field

ORIGINS = ("model", "computed", "manual", "documentation", "missing",
           "na")                    # (0.717) not applicable to this piece (a railing has no thickness): not shown
LEVELS = (1, 2, 3, 4)               # 1 visual (client), 2 informative (supplier), 3 technical (contractor), 4 fabrication
PURPOSES = {                         # what a map is for → its level and its columns (§3, §16, §19)
    "client": 1, "catalogue": 1, "supplier": 2, "quote": 2, "installation": 3, "technical": 3, "fabrication": 4}
SEVERITIES = ("error", "warning", "recommendation", "info")
# the observations a ficha may carry (§26): key → when it applies (the program says it only when it is so)
NOTES = ("confirm_on_site", "material_approval", "preliminary", "details_open", "quote_only", "not_for_fabrication")
DEFAULT_NOTES = ("confirm_on_site", "material_approval", "preliminary", "details_open", "quote_only",
                 "not_for_fabrication")
# the fields a ficha shows, in order, and from which level (§16)
FIELDS = (("code", 1), ("mark", 1), ("description", 1), ("category", 2), ("type", 2), ("opening_size", 1),
          ("operation", 2), ("sill", 2), ("nominal", 1),
          ("section", 1), ("grade", 2), ("cut_length", 1), ("run", 1), ("guard_height", 1),     # (0.717) metalwork
          ("sizes", 1), ("shape", 3),
          ("thickness", 2), ("cutouts", 3), ("pieces", 3), ("composition", 2), ("parts", 3), ("hardware", 3),
          ("cut_list", 4),
          ("material", 1), ("finish", 2), ("colour", 2),
          ("quantity", 1),
          ("unit", 2), ("location", 2), ("install_height", 3), ("plan_area", 3), ("volume", 3), ("weight", 3),
          ("paint", 3),
          ("manufacturer", 2), ("reference", 2), ("price", 2), ("edges", 4), ("tolerances", 4), ("fixings", 4),
          ("notes", 1))
MANUAL = ("description", "finish", "colour", "manufacturer", "reference", "price", "edges", "tolerances", "fixings",
          "notes", "material")
# what a fabrication ficha needs defined (§16 level 4): without them it is not «pronto para fabrico»
FABRICATION_NEEDS = ("sizes", "thickness", "material", "finish", "edges", "tolerances", "fixings")


OPTIONAL = ("pieces", "composition", "parts", "hardware", "mark", "opening_size", "operation", "sill", "nominal",
            "section", "grade", "cut_length", "run", "guard_height", "cut_list", "paint")
# (what only some pieces have: a ficha has no line of «por definir» for it when its piece has none)


@dataclass
class Value:
    value: object = None
    origin: str = "missing"
    unit: str = ""

    @property
    def known(self):
        return self.origin != "missing" and self.value not in (None, "")


def known(value, origin, unit=""):
    """A Value: `origin` when there is something, else missing."""
    if value is None or value == "" or value == ():
        return Value(None, "missing", unit)
    return Value(value, origin, unit)


def with_manual(values, manual):
    """The values with the architect's entered over them (§6: «completar propriedades em falta»): a manual value
    counts as «manual»; an empty one leaves the model's."""
    out = dict(values)
    for key, text in (manual or {}).items():
        if key in MANUAL and str(text).strip():
            out[key] = Value(str(text).strip(), "manual")
    return out


def shown(level):
    """The fields a ficha of this level shows, in order."""
    return [k for k, lv in FIELDS if lv <= int(level)]


def fabrication_missing(values):
    """What a fabrication ficha still lacks (§16): [field] — empty: ready to be checked by the fabricator (never more)."""
    return [k for k in FABRICATION_NEEDS if not (values.get(k) and (values[k].known or values[k].origin == "na"))]


def not_applicable(unit=""):
    """(0.717) A field that does not apply to the piece (a railing's thickness): not shown, never asked for."""
    return Value(None, "na", unit)


@dataclass
class Finding:
    severity: str
    what: str                       # its key (texts: «vis.check.<what>»)
    code: str = ""                  # the component's code, "" the map's
    detail: dict = field(default_factory=dict)


def check(groups, level, outdated=(), duplicates=()):
    """The checks before publishing (§26) of groups [{"code", "values" {field: Value}, "count", "rooms", "sizes_ok",
    "handed", "mirror_of"}] at a level: [Finding], errors first."""
    out = []
    for g in groups:
        code, v = g.get("code") or "", g.get("values") or {}
        if not code:
            out.append(Finding("error", "no_code"))
        if not g.get("sizes_ok", True):
            out.append(Finding("error", "bad_sizes", code))
        if not (v.get("material") and v["material"].known):
            out.append(Finding("warning", "no_material", code))
        if not g.get("rooms"):
            out.append(Finding("warning", "no_location", code))
        if int(level) >= 2:
            for k in ("manufacturer", "reference", "finish"):
                if not (v.get(k) and v[k].known):
                    out.append(Finding("recommendation", "missing_field", code, {"field": k}))
        if int(level) >= 4:
            missing = fabrication_missing(v)
            if missing:
                out.append(Finding("error", "not_fabrication_ready", code, {"fields": missing}))
        if g.get("mirror_of"):
            out.append(Finding("info", "mirrored", code, {"other": g["mirror_of"]}))
    for code in outdated:
        out.append(Finding("warning", "outdated", code))
    for code in duplicates:
        out.append(Finding("error", "duplicate_code", code))
    order = {s: k for k, s in enumerate(SEVERITIES)}
    return sorted(out, key=lambda f: (order[f.severity], f.code, f.what))


def notes_of(values, level, purpose, enabled=DEFAULT_NOTES, issued=False):
    """The observations a ficha carries — only those that are true of it (§26: «corresponder ao estado real»):
    [key]."""
    out = []
    if "confirm_on_site" in enabled and int(level) >= 2:
        out.append("confirm_on_site")
    material = values.get("material")
    if "material_approval" in enabled and material is not None and material.origin != "manual":
        out.append("material_approval")
    if "preliminary" in enabled and not issued:
        out.append("preliminary")
    if "details_open" in enabled and int(level) >= 3 and fabrication_missing(values):
        out.append("details_open")
    if "quote_only" in enabled and purpose == "quote":
        out.append("quote_only")
    if "not_for_fabrication" in enabled and int(level) < 4:
        out.append("not_for_fabrication")
    return out
