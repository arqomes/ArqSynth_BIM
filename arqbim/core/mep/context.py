"""(0.722) What is known of the place the installations are for (docs/ARQSYNTH_AUTOMEP.md §4): the water supply, the
drainage, the electrical supply, how many people, the sea. Each starts as «not said» — nothing is taken for granted: a
value nobody gave is told as missing, wherever it is needed.

The supply's pressure and the country are not here: the project already keeps them (verify/project.py), and there is one
place for each."""

UNKNOWN = ""
# field -> the values it takes ("" : not said)
CHOICES = {
    "water": ("continuous", "intermittent", "own"),     # the public network, always on | with cuts | none: a tank, a well
    "sewer": ("public", "own", "shared", "existing"),   # the public sewer | a septic tank, a plant | one of several owners
    #                                                     (0.731) | one already there; "": still to be decided
    "power": ("single", "three"),                       # single-phase | three-phase
    "marine": ("yes", "no"),                            # exposed to the sea's salt
    "water_side": ("up", "down", "left", "right"),      # (0.723) the side of the plan the water comes in by
    "sewer_side": ("up", "down", "left", "right"),      # …and the one the drains leave by
    "terrace": ("yes", "no"),                           # (0.731) whether people go on the flat roof
    "grid": ("yes", "no"),                              # (0.735) whether the network takes the electricity that is left over
    "gas": ("bottles", "tank", "network"),               # (0.736) how the gas gets here: bottles, a tank in the ground, the street
    "gas_kind": ("butane", "propane", "natural"),       # …which it is, and the side of the plan it comes in by
    "gas_side": ("up", "down", "left", "right"),
    "shades": ("open", "shut"),                         # (0.734) the windows' shutters and blinds when the sun is on them, for the heat
    "rain_to": ("public", "street", "ground", "existing"),      # (0.742) where the rainwater goes: the public rain network | the street's gutter |
    #                                                     it stays in the lot | a network already there; "": still to be decided
    "rain_side": ("up", "down", "left", "right"),       # …and the side of the plan it leaves by ("": the drains')
    "garden_kind": ("mixed", "lawn"),                   # (0.743) what the garden watered with the rain is: shrubs, flowers and grass | lawn
}
# (0.729) how the water and drainage were chosen to be laid (core/mep/plumbing.Choice; "": the usual), the profile they were
# chosen by, and the water's velocity the pipes are sized for, when a profile asks for less than the rule's (m/s; 0: the
# rule's). Chosen among the alternatives (core/mep/options.py), not asked in «Configurar instalações»
LAYOUT = {"stacks": ("own",), "ways": ("short", "walls", "away"),
          "profile": ("economy", "balanced", "simple", "maintenance", "performance", "custom")}
VELOCITY = (0.5, 2.0)
WANTS, WANTS_MOST = ("pipe", "work", "rooms", "hot"), 10    # the «custom» profile's own priorities (options.ADDS)
OCCUPANTS_MOST = 5000
RAIN = (10.0, 1000.0)               # mm/h: what may be given as the rain's intensity (0.724)
# (0.730) the water to be kept (core/mep/storage.py): how many days it is to last, the litres a person uses a day, the hours
# there are to fill it, what more is kept for what is to come (%) and for something else (l): 0, not said
STORAGE = {"days": (0.25, 60.0), "litres": (20.0, 500.0), "fill_hours": (0.5, 24.0), "growth": (1.0, 200.0),
           "reserve": (50.0, 500000.0)}
# (0.731) the drains' connection: how far from the wall the last chamber is, how deep the network they go to is there under the
# ground floor's level (m): 0, not said
SEWER = {"sewer_out": (0.5, 300.0), "sewer_depth": (0.2, 8.0)}
# (0.742) how deep what takes the rainwater is there under the ground floor's level (m) — a street's gutter is nearly at it: 0, not said
RAIN_OUT = {"rain_depth": (0.05, 8.0)}
RAIN_AWAY = ("public", "street", "existing")            # what of `rain_to` is past the last chamber
# (0.743) the rainwater kept to be used again (core/mep/reuse.py): the garden it waters and the paving it washes (m²), how many days it is to last
# with no rain, the rain of a year (mm), and — instead of all that — the litres of the tank: 0, not said
REUSE = {"reuse_garden": (1.0, 100000.0), "reuse_paving": (1.0, 100000.0), "reuse_days": (1.0, 180.0), "rain_year": (10.0, 12000.0),
         "reuse_litres": (1000.0, 100000.0)}
# (0.734) the air outside on a design day: the summer's and the winter's temperature (°C), the humidity with the summer's (%): 0, not said
CLIMATE = {"summer_out": (15.0, 55.0), "winter_out": (-40.0, 24.0), "humidity_out": (10.0, 100.0)}
# (0.735) the electricity the building uses in a year (kWh), the sun its place gets in a year on the flat (kWh/m²): 0, not said
ENERGY = {"power_year": (50.0, 50000000.0), "sun_year": (600.0, 2800.0)}
# (0.736) the pressure the gas is given at, after its regulator (mbar): 0, not said
GAS = {"gas_pressure": (10.0, 4000.0)}
CLEAR = -99.0                       # what takes one of them away (-1 °C is a temperature)
NUMBERS = dict(STORAGE, rain=RAIN, velocity=VELOCITY, **SEWER, **RAIN_OUT, **REUSE, **CLIMATE, **ENERGY, **GAS)
DEFAULTS = dict({key: UNKNOWN for key in [*CHOICES, *LAYOUT]}, occupants=0, wants={}, **{key: 0.0 for key in NUMBERS})


def clean(values):
    """The context with what `values` says over the defaults — what it cannot be is left as not said."""
    out = dict(DEFAULTS)
    for key, choices in [*CHOICES.items(), *LAYOUT.items()]:
        if (values or {}).get(key) in choices:
            out[key] = values[key]
    try:
        n = int((values or {}).get("occupants") or 0)
    except (TypeError, ValueError):
        n = 0
    out["occupants"] = n if 0 < n <= OCCUPANTS_MOST else 0
    for key, (least, most) in NUMBERS.items():
        try:
            value = float((values or {}).get(key) or 0.0)
        except (TypeError, ValueError):
            value = 0.0
        out[key] = value if least <= value <= most else 0.0
    wants = (values or {}).get("wants")
    out["wants"] = clean_wants(wants) if out["profile"] == "custom" else {}
    return out


def clean_wants(wants):
    """{priority: 0 to WANTS_MOST} of what is given, those it does not say at 0."""
    out = {}
    for key in WANTS:
        value = wants.get(key) if isinstance(wants, dict) else None
        out[key] = min(max(int(value), 0), WANTS_MOST) if isinstance(value, (int, float)) and value == value else 0
    return out


def missing(found, pressure=None, asked=("water", "sewer", "power"), rain=False):
    """What nobody has said and the project needs: `asked` — what its equipment calls for («rain»: it has gutters) —,
    the pressure when there is water, the people. rain: its intensity is known by a region. Codes, in order."""
    out = [key for key in ("water", "sewer", "power") if key in asked and not found.get(key)]
    if "water" in asked:
        if not pressure:
            out.insert(1 if "water" in out else 0, "pressure")
        if not found.get("occupants"):
            out.append("occupants")
    if "sewer" in asked and found.get("sewer") in ("public", "shared", "existing") and not found.get("sewer_depth"):
        out.append("sewer_depth")                   # (0.731: whether they get there by their own weight)
    if "rain" in asked and not rain and not found.get("rain"):
        out.append("rain")
    if "rain" in asked:                                 # (0.742: where it goes, and whether it gets there by its own weight)
        if not found.get("rain_to"):
            out.append("rain_to")
        elif found["rain_to"] in RAIN_AWAY and not found.get("rain_depth"):
            out.append("rain_depth")
    if not found.get("marine"):
        out.append("marine")
    return out


def consequences(found, asked=("water", "sewer", "power")):
    """What the place's data asks of the installations — to be studied, not worked out here. Codes."""
    out = []
    if "water" in asked:
        if found.get("water") == "intermittent":
            out.append("storage")
        elif found.get("water") == "own":
            out.append("own_water")
    if "sewer" in asked and found.get("sewer") == "own":
        out.append("own_sewer")
    elif "sewer" in asked and found.get("sewer") in ("existing", "shared"):
        out.append(found["sewer"] + "_sewer")
    if found.get("marine") == "yes":
        out.append("corrosion")
    return out
