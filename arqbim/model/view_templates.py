"""View templates (Phase 4, step 3): a named set of view settings — a plan's cut height, the IFC
classes not shown (furniture in a construction plan…), what the elements are coloured by, the
scale on sheets — given to several plans, sections and elevations at once, as professional BIM programs' view
templates. Changing the template changes all its views. Kept with the views in the .arqbim file.

A view without a template has its own properties (0.59: the Properties panel with nothing
selected), the same settings for that view alone: a dict of OWN_FIELDS, kept in the .arqbim file.
"""

import uuid
from dataclasses import dataclass, field

CUT_HEIGHT = 1.20
# which phases a view shows (a renovation project): the phases each choice hides — "" for the
# elements without a phase, taken as existing ones that stay
PHASE_FILTERS = {
    "all": (),                                        # everything (the changes: yellows and reds)
    "existing": ("NEW", "TEMPORARY"),                 # the building as it is, before the works
    "proposal": ("DEMOLISH",),                        # the building as it will be
    "new": ("EXISTING", "DEMOLISH", ""),              # only what is built
}


@dataclass
class ViewTemplate:
    name: str
    cut_height: float = CUT_HEIGHT       # m above the storey (plans)
    hidden: list = field(default_factory=list)     # IFC classes not shown
    rule: tuple = None                   # graphic rule key (model/graphic_rules), None: usual colours
    scale: int = None                    # N of 1:N on sheets, None: automatic
    uid: str = field(default_factory=lambda: uuid.uuid4().hex)
    phases: str = "all"                  # which phases are shown (PHASE_FILTERS)
    style: str = None                    # (0.315) the view style its views are drawn with (model/view_styles), None: theirs
    # (0.590) its views' graphic display options (display_of: with "shadows" too), as professional BIM programs' template carries them —
    # None: each view's own
    display: dict = None


# (0.590, the owner: «Preciso de opções de exibição gráfica» — professional BIM programs' Graphic Display Options) a view's display: the
# model's transparency (%), the edges' weight ("style": the view style's; "thin" / "medium" / "thick"), the lights —
# the sun, the ambient light and how dark the shadows are (0–100) —, where the sun is ("sun_when": a date and hour
# "YYYY-MM-DDTHH:MM" at the project's site, "utc" its clock's hours ahead of UTC; None: the view style's sun), the 3D
# view's background ("default": the program's; "colour": the sky's; "gradient": sky, horizon, ground)
DISPLAY_DEFAULTS = {"transparency": 0, "edge_weight": "style", "sun": 50, "ambient": 50, "shadow": 70,
                    "sun_when": None, "utc": 0.0, "background": "default", "sky": "#ffffff", "horizon": "#f9f0f4",
                    "ground": "#f9f0f4"}
EDGE_WEIGHTS = {"style": None, "thin": 1.0, "medium": 2.0, "thick": 3.5}
BACKGROUNDS = ("default", "colour", "gradient")


def _hex(value, default):
    return value.lower() if isinstance(value, str) and len(value) == 7 and value.startswith("#") and all(
        c in "0123456789abcdefABCDEF" for c in value[1:]) else default


def display_of(data):
    """(0.590) A view's display options as kept, cleaned: every key of DISPLAY_DEFAULTS (what is not understood: its
    default)."""
    out = dict(DISPLAY_DEFAULTS)
    if not isinstance(data, dict):
        return out
    for key in ("transparency", "sun", "ambient", "shadow"):
        try:
            if data.get(key) is not None:
                out[key] = int(max(0, min(100, round(float(data[key])))))
        except (TypeError, ValueError):
            pass
    if data.get("edge_weight") in EDGE_WEIGHTS:
        out["edge_weight"] = data["edge_weight"]
    if data.get("background") in BACKGROUNDS:
        out["background"] = data["background"]
    for key in ("sky", "horizon", "ground"):
        out[key] = _hex(data.get(key), DISPLAY_DEFAULTS[key])
    when = data.get("sun_when")
    if isinstance(when, str):
        import datetime
        try:
            out["sun_when"] = datetime.datetime.strptime(when, "%Y-%m-%dT%H:%M").strftime("%Y-%m-%dT%H:%M")
        except ValueError:
            pass
    try:
        out["utc"] = float(max(-12.0, min(14.0, float(data.get("utc", 0.0)))))
    except (TypeError, ValueError):
        pass
    return out


def display_kept(display):
    """(0.590) What of a display is kept in the file: only what differs from the defaults — None when nothing does."""
    clean = display_of(display)
    kept = {k: v for k, v in clean.items() if v != DISPLAY_DEFAULTS[k]}
    return kept or None


@dataclass
class Settings:
    """What a view shows (its template's, or the defaults)."""
    cut_height: float = CUT_HEIGHT
    hidden: frozenset = frozenset()
    rule: tuple = None
    scale: int = None
    template: str = None                 # its template's name, or None
    hidden_phases: frozenset = frozenset()   # phases not shown ("" = elements without one)
    phases: str = "all"                  # the choice those come from (PHASE_FILTERS)
    # the 3D view's look (0.63): always its own (a template does not give it)
    style: str = "shaded"                # STYLES
    edges: bool = True
    grid: bool = True                    # the ground grid
    axonometric: bool = False            # seen without perspective
    box: tuple = None                    # its section box (0.64): (lowest, highest corner), or None
    # a plan's range and look (0.65): always its own too
    depth: float = 0.0                   # m below its storey's level: the storeys down to there are seen too
    underlay: str = None                 # "below" | "above": that storey drawn in grey under it
    crop: tuple = None                   # (x0, y0, x1, y1): only that rectangle drawn (on screen and paper)
    detail: str = "fine"                 # DETAILS: what is cut — solid ("coarse"), one hatch, its layers ("fine")
    home: dict = None                    # the 3D view's starting view (0.81): {"eye", "target"}, or None
    slopes: bool = False                 # (0.201) the terrains coloured by their slope — a plan on paper too
    labels: dict = None                  # (0.238) its labels moved by hand: {key: (dx, dy) m} — always its own
    # (0.315) the view style given to it (its own, or its template's), None: none — its drawings on paper as before
    # (lines, the cut by material), its 3D look the usual (`style`)
    drawn_style: str = None
    # (0.331) its hatches by element, as professional BIM programs' «Override graphics in view ▸ by element» — always its own: {GlobalId:
    # (cut foreground, cut background, surface foreground, surface background)}, each (pattern, colour) or None
    # (that one not changed: its category's, its materials'); None: none
    elements: dict = None
    # (0.464) where its levels' lines end, dragged by hand — a section's / an elevation's: (x0, x1) along its paper; a
    # 3D view's: the ring round the building (x0, y0, x1, y1) in plan —; None: by the model (always its own)
    levels: tuple = None
    # (0.585, the owner: «os símbolos de vistas… eu não o deixo visível na planta, então preciso ocultar para não
    # aparecer na impressão») what is hidden in this view alone, as professional BIM programs' «Hide in view»: elements' GlobalIds and the
    # views' symbols ("mark:section:<name>", "mark:elevation:<side>", "mark:detail:<uid>") — always its own; not drawn
    # on screen nor on paper
    hide: frozenset = frozenset()
    crop_off: bool = False               # (0.585) its crop region kept but not applied (Recortar vista off)
    crop_shown: bool = False             # (0.585) its crop region's rectangle drawn on screen (never on paper)
    crop_rect: tuple = None              # (0.585) the crop region kept, applied or not
    shadows: bool = False                # (0.585) a 3D view's shadows on, whatever its style says (0.590: any view's)
    sun_path: bool = False               # (0.585) a 3D view's sun path drawn round the model
    escape: bool = False                 # (0.624) the ways out drawn (model/escape_routes.py), on screen and paper
    pipe_sizes: bool = False             # (0.635) a plan's pipes with their diameter written beside them («Ø20»)
    display: dict = field(default_factory=lambda: dict(DISPLAY_DEFAULTS))     # (0.590) display_of
    display_by_template: bool = False    # (0.590) its display (and shadows) its template's


def mark_key(kind, ref):
    """(0.585) How a view's symbol is kept among what the view hides."""
    return "mark:{}:{}".format(kind, ref)


STYLES =("shaded", "hidden", "wire", "xray")         # (0.315: the first of view_styles.BUILTIN; the others there)
DETAILS = ("coarse", "medium", "fine")
UNDERLAYS = ("below", "above")
LOOK_FIELDS = ("style", "edges", "grid", "axonometric", "box", "home", "slopes")
PLAN_FIELDS = ("depth", "underlay", "crop", "detail")
NOTE_FIELDS = ("labels", "levels")      # (0.238; 0.464: the levels' ends)
ELEMENT_FIELDS = ("elements",)           # (0.331)
SHOW_FIELDS = ("hide", "crop_off", "crop_shown", "shadows", "sun_path",    # (0.585: the view control bar's)
               "display",                                                  # (0.590: the graphic display options)
               "escape",                                                   # (0.624: the ways out)
               "pipe_sizes")                                               # (0.635: the pipes' diameters)
OWN_FIELDS = ("cut_height", "hidden", "rule", "scale", "phases") + LOOK_FIELDS + PLAN_FIELDS + NOTE_FIELDS + \
    ELEMENT_FIELDS + SHOW_FIELDS


def settings_of(template, own=None):
    """What a view shows: its template's settings when it has one, else its own properties
    (a dict of OWN_FIELDS; what is not there is the default). The look is always its own."""
    own = own or {}
    box, crop = own.get("box"), own.get("crop")
    look = (own.get("style", "shaded"), own.get("edges", True), own.get("grid", True), own.get("axonometric", False),
            (tuple(box[0]), tuple(box[1])) if box else None,
            float(own.get("depth", 0.0)), own.get("underlay"), tuple(crop) if crop else None, own.get("detail", "fine"),
            own.get("home"), bool(own.get("slopes", False)))
    labels = {str(k): (float(v[0]), float(v[1])) for k, v in (own.get("labels") or {}).items()} or None
    elements = element_hatches(own.get("elements"))                   # (0.331)
    levels = tuple(float(c) for c in own["levels"]) if own.get("levels") else None     # (0.464)
    drawn = own.get("style")
    if template is not None and getattr(template, "style", None):      # (0.315: a template's style is its views')
        drawn = template.style
        look = (drawn,) + look[1:]
    # (0.585) what the view control bar sets: what is hidden in it, its crop on or off and shown, its sun
    crop_off = bool(own.get("crop_off", False))
    shown = dict(hide=frozenset(own.get("hide") or ()), crop_off=crop_off, crop_shown=bool(own.get("crop_shown", False)),
                 crop_rect=look[7], shadows=bool(own.get("shadows", False)), sun_path=bool(own.get("sun_path", False)),
                 display=display_of(own.get("display")), escape=bool(own.get("escape", False)),
                 pipe_sizes=bool(own.get("pipe_sizes", False)))
    if template is not None and getattr(template, "display", None) is not None:      # (0.590: the template's)
        shown.update(display=display_of(template.display), shadows=bool(template.display.get("shadows", False)),
                     display_by_template=True)
    if crop_off:
        look = look[:7] + (None,) + look[8:]
    if template is None:
        phases = own.get("phases", "all")
        return Settings(float(own.get("cut_height", CUT_HEIGHT)), frozenset(own.get("hidden", ())),
                        tuple(own["rule"]) if own.get("rule") else None, own.get("scale") or None, None,
                        frozenset(PHASE_FILTERS.get(phases, ())), phases, *look, labels=labels, drawn_style=drawn,
                        elements=elements, levels=levels, **shown)
    return Settings(template.cut_height, frozenset(template.hidden), tuple(template.rule) if template.rule else None,
                    template.scale, template.name, frozenset(PHASE_FILTERS.get(template.phases, ())),
                    template.phases, *look, labels=labels, drawn_style=drawn, elements=elements, levels=levels,
                    **shown)


def _layer(value):
    """(0.331) A hatch's layer as kept — (pattern, colour) — or None."""
    if isinstance(value, (list, tuple)) and len(value) == 2 and isinstance(value[0], str) and value[0] \
            and isinstance(value[1], str) and len(value[1]) == 7 and value[1].startswith("#"):
        return str(value[0]), str(value[1])
    return None


def element_hatches(data):
    """(0.331) A view's hatches by element as kept ({GlobalId: four layers}), cleaned: each layer (pattern, colour) or
    None, an element with none left out. None when there are none."""
    found = {}
    if isinstance(data, dict):
        for guid, layers in data.items():
            if isinstance(guid, str) and guid and isinstance(layers, (list, tuple)) and len(layers) == 4:
                entry = tuple(_layer(x) for x in layers)
                if any(entry):
                    found[guid] = entry
    return found or None


def own_to_dict(own):
    return {k: list(v) if isinstance(v, (tuple, list, set, frozenset)) else v for k, v in own.items()}


def own_from_dict(data):
    """A view's own properties as read from the .arqbim file (what is not understood is left out)."""
    own = {}
    if not isinstance(data, dict):
        return own
    try:
        if data.get("cut_height") is not None:
            own["cut_height"] = float(data["cut_height"])
        if data.get("hidden"):
            own["hidden"] = sorted(str(c) for c in data["hidden"])
        if data.get("rule"):
            own["rule"] = tuple(data["rule"])
        if data.get("scale"):
            own["scale"] = int(data["scale"])
        if data.get("phases") in PHASE_FILTERS:
            own["phases"] = data["phases"]
        if isinstance(data.get("style"), str) and 0 < len(data["style"]) <= 64:   # (0.315: a project style's uid too)
            own["style"] = data["style"]
        for key in ("edges", "grid", "axonometric", "slopes"):
            if isinstance(data.get(key), bool):
                own[key] = data[key]
        box = data.get("box")
        if box and len(box) == 2 and all(len(c) == 3 for c in box):
            lo, hi = ([float(v) for v in c] for c in box)
            if all(a < b for a, b in zip(lo, hi)):
                own["box"] = [lo, hi]
        if data.get("depth") is not None and float(data["depth"]) > 0:
            own["depth"] = float(data["depth"])
        if data.get("underlay") in UNDERLAYS:
            own["underlay"] = data["underlay"]
        crop = data.get("crop")
        if crop and len(crop) == 4:
            x0, y0, x1, y1 = (float(v) for v in crop)
            if x0 < x1 and y0 < y1:
                own["crop"] = [x0, y0, x1, y1]
        if data.get("detail") in DETAILS:
            own["detail"] = data["detail"]
        home = data.get("home")
        if isinstance(home, dict) and all(len(home.get(k) or ()) == 3 for k in ("eye", "target")):
            own["home"] = {k: [float(v) for v in home[k]] for k in ("eye", "target")}
        labels = data.get("labels")                                  # (0.238)
        if isinstance(labels, dict):
            moved = {str(k): [float(v[0]), float(v[1])] for k, v in labels.items()
                     if isinstance(v, (list, tuple)) and len(v) == 2}
            if moved:
                own["labels"] = moved
        elements = element_hatches(data.get("elements"))             # (0.331)
        if elements:
            own["elements"] = elements
        levels = data.get("levels")                                  # (0.464) the levels' ends dragged
        if isinstance(levels, (list, tuple)) and len(levels) in (2, 4):
            values = [float(v) for v in levels]
            half = len(values) // 2
            if all(values[k] < values[k + half] for k in range(half)):
                own["levels"] = values
        hide = data.get("hide")                                      # (0.585) hidden in this view
        if isinstance(hide, (list, tuple)):
            kept = sorted({str(h) for h in hide if isinstance(h, str) and 0 < len(h) <= 200})
            if kept:
                own["hide"] = kept
        for key in ("crop_off", "crop_shown", "shadows", "sun_path", "escape", "pipe_sizes"):
            if data.get(key) is True:
                own[key] = True
        display = display_kept(data.get("display")) if isinstance(data.get("display"), dict) else None     # (0.590)
        if display:
            own["display"] = display
    except (TypeError, ValueError):
        pass
    return own


def phase_templates(label):
    """The three templates of a renovation project, made at once: label(key) -> name."""
    from .graphic_rules import STATUS
    return [ViewTemplate(label("existing"), phases="existing"),
            ViewTemplate(label("proposal"), phases="proposal"),
            ViewTemplate(label("changes"), phases="all", rule=STATUS)]


def to_dict(template):
    return {"name": template.name, "cut_height": template.cut_height, "hidden": list(template.hidden),
            "rule": list(template.rule) if template.rule else None, "scale": template.scale, "uid": template.uid,
            "phases": template.phases, "style": template.style,
            **({"display": dict(template.display)} if template.display is not None else {})}


def template_display(display, shadows):
    """(0.590) A template's display as kept: the options that differ from the defaults, and its shadows."""
    out = dict(display_kept(display) or {})
    out["shadows"] = bool(shadows)
    return out


def from_dict(data):
    try:
        rule = data.get("rule")
        phases = data.get("phases", "all")
        style = data.get("style")
        display = data.get("display")
        if isinstance(display, dict):                          # (0.590) its views' display options
            display = template_display(display, display.get("shadows") is True)
        else:
            display = None
        return ViewTemplate(str(data["name"]), float(data.get("cut_height", CUT_HEIGHT)),
                            [str(c) for c in data.get("hidden", ())], tuple(rule) if rule else None,
                            int(data["scale"]) if data.get("scale") else None, str(data.get("uid") or uuid.uuid4().hex),
                            phases if phases in PHASE_FILTERS else "all",
                            str(style) if isinstance(style, str) and style else None, display)
    except (KeyError, TypeError, ValueError):
        return None
