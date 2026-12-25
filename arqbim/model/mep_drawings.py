"""(0.732) The installations' drawings (docs/ARQSYNTH_AUTOMEP.md §7-I; the request's §50): a plan of each network on each storey, its
vertical scheme (model/mep_schemes.py) and its isometric, made from the model each time they are drawn — nothing of them is kept but
their name, scale and place on the sheets (a detail view whose parent is one of KINDS).

`read` is what they all draw from: the pipes with the way their water goes, the stacks and risers with their names, the appliances.
Nothing is worked out here: the diameters, slopes and flows are model/water_calc's and model/drain_calc's, the state of each network
model/mep_size's, the stacks' air model/mep_sewer's. What is drawn — line, sign, word — is a core/mep/drawn.Picture, which finds each
word its place at the scale it is drawn at; the building under it is the storey's plan, in grey."""

import copy
import json
import math
import re
from dataclasses import dataclass, field, replace
from types import SimpleNamespace

import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from ..core.appliances import GARDEN_TAP, PUMP, RAIN_TANK, TANK
from ..core.mep import drawn as dw
from ..core.mep import graph as gr
from ..core.mep import states as st
from ..core.mep.pieces import COWL
from ..i18n import decimal_sep, t
from ..ifc.electrical import DATA
from ..ifc.systems import SYSTEMS
from . import drain_calc, drawings, mep, mep_gas, mep_rain, mep_reuse, mep_sewer, mep_size, water_calc
from . import mep_center as mc
from . import mep_electric as me
from .graphic_rules import PALETTE
from .kept import Kept
from .mep_commands import _system
from .mep_water import UNDER_ITS
from .water_calc import _fixture_kind

PLAN, SCHEME, ISO = "mep_plan", "mep_scheme", "mep_iso"
ROOF = "roof"                                   # the flat roof as a storey of its own, when something of a network of water is on it
WALL, CUT, DETAIL = "mep_wall", "mep_cut", "mep_detail"                 # (0.753) the networks together, from the side: model/mep_cuts.py
TOGETHER = (WALL, CUT, DETAIL)              # their parents: (kind, the room "|" and its wall's letter — none: its plan | the cut's number | what is joined)
KINDS = (PLAN, SCHEME, ISO, *TOGETHER)      # a detail view's parent: (kind, the network, "|" and the storey for a plan)
COLD, HOT, DRAINS, VENTS, RAIN, OUTLETS, LIGHTS, CIRCUITS = "cold", "hot", "drains", "vents", "rain", "outlets", "lights", "circuits"
GAS = "gas"                                 # (0.736) its pipes, taps, meters and what gives it: a plan, a scheme and an isometric, as the water
REUSE = "reuse"                             # (0.743) the rainwater kept, from its tank to the garden's taps
PIPED = (COLD, HOT, DRAINS, VENTS, RAIN, REUSE, GAS)
WIRED = (OUTLETS, LIGHTS, CIRCUITS)
TELECOM = "telecom"                         # (0.733) the telecommunications' star: plans only
HVAC = "hvac"                               # (0.734) the air conditioning's units, extracts, ducts and refrigerant pipes: plans only
SOLAR = "solar"                             # (0.735) the solar panels and collectors on the roofs, the inverter and the battery: plans only
SETS = PIPED + WIRED + (TELECOM, HVAC, SOLAR)
SET_OF = {"cold": COLD, "hot": HOT, "sewage": DRAINS, "waste": DRAINS, "rain": RAIN, "reuse": REUSE, "gas": GAS}
SCALE = 100
STAMP = "AutoMEPDesenho"                    # the building's: how the networks are drawn (JSON)
# (annexes II and XIII of DR 23/95: the lines and the stacks' letters; the colours are the program's)
STYLES = {COLD: ("#0b63b0", ""), HOT: ("#c62828", "dashdot"), DRAINS: ("#7b3f00", ""), VENTS: ("#2e7d32", "dashed"),
          RAIN: ("#00838f", "dashdot"), REUSE: ("#8a4fbf", "dashed"), "power": ("#000000", ""), "links": ("#555555", "hidden"), TELECOM: ("#6a1b9a", ""),
          HVAC: ("#d35400", ""), SOLAR: ("#b7791f", ""), GAS: ("#8f7a00", "dashdotdot")}
LETTERS = {COLD: "AF", HOT: "AQ", DRAINS: "D", VENTS: "V", RAIN: "P", REUSE: "NP", GAS: "G"}
SIGLAS = {"wc": "Br", "bath": "Ba", "bidet": "Bd", "shower": "Ch", "kitchen_sink": "Ll", "basin": "Lv", "hand_basin": "Lv",
          "dishwasher": "Ml", "washing_machine": "Mr", "urinal": "Mi", "tub": "Tq", "gas_hob": "Pg", GARDEN_TAP: "Tr"}
BOXED = {"gas_water_heater": ("box", "E"), "water_heater": ("disc", "TE"), "heat_pump_water_heater": ("disc", "BC"),
         TANK: ("box", "RES"), PUMP: ("pump", ""), "gas_bottles": ("box", "GB"), "gas_box": ("box", "CG"), "gas_meter": ("disc", "CT"),
         "roof_drain": ("disc", "R"), RAIN_TANK: ("box", "RAP")}       # (0.741, 0.743)
LAYERS = {COLD: "AGUA_FRIA", HOT: "AGUA_QUENTE", DRAINS: "AGUAS_RESIDUAIS", VENTS: "VENTILACAO", RAIN: "AGUAS_PLUVIAIS", REUSE: "AGUA_NAO_POTAVEL",
          "power": "ELETRICIDADE", "links": "LIGACOES", TELECOM: "TELECOMUNICACOES", HVAC: "CLIMATIZACAO", SOLAR: "ENERGIA_SOLAR", GAS: "GAS"}
WEIGHTS = (0.7, 1.0, 1.4)                   # thin, usual, thick
SAME_LINE = 0.03                            # m: two upright pipes this near in plan are one over the other
GAP = 0.45                                  # m of height between them, their fittings
PASSES = 0.05                               # m over and under a floor's level: a riser goes through it
LONG = 1.80                                 # m: a riser with one appliance is named when it is this long
ON_ROOF = 0.05                              # m: what stands no lower than this under the flat roof's top is on it
FLAT = 0.01                                 # m in plan: shorter, a pipe is only seen from above
STANDING, UPRIGHT_SIGN = 0.40, 0.035        # m (0.754): an upright pipe of the air conditioning no shorter than this has a sign, of this radius
HIDDEN = drawings.SERVICES + drawings.ELECTRICAL + ("IfcDistributionChamberElement", "IfcFlowMeter", "IfcValve", "IfcStackTerminal", drawings.TERRAIN_CLASS)
AIRED = ("refrigerant_liquid", "refrigerant_gas", "condensate", "supply_air", "return_air", "exhaust", "fresh_air")
_KEPT, _BASES, _WIRES, _AIRS = Kept(), Kept(), Kept(), Kept()


# ---------------------------------------------------------------- how they are drawn

def look(doc):
    """{"black": all of them black, "weight": WEIGHTS' index, "colours": {network: "#rrggbb"}, "dashes": {network: DASHES' key},
    "letters": {network: the letters its risers are told by}} as the project says."""
    building = mep._building(doc.ifc)
    raw = doc.ifc._params(building).get(STAMP) if building is not None else None
    try:
        found = json.loads(raw) if raw else {}
    except (TypeError, ValueError):
        found = {}
    return clean(found if isinstance(found, dict) else {})


def clean(found):
    """Only what is known, and as it may be."""
    out = {"black": found.get("black") is True, "weight": found.get("weight") if found.get("weight") in (0, 1, 2) else 1,
           "colours": {}, "dashes": {}, "letters": {}}
    for part, fine in (("colours", lambda v: re.fullmatch(r"#[0-9a-fA-F]{6}", v)), ("dashes", lambda v: v in dw.DASHES),
                       ("letters", lambda v: re.fullmatch(r"[A-Za-z]{1,4}", v))):
        given = found.get(part)
        for key, value in (given.items() if isinstance(given, dict) else ()):
            if key in STYLES and isinstance(value, str) and fine(value):
                out[part][key] = value.lower() if part == "colours" else value
    return out


def styles(doc):
    """{STYLES' key: drawn.Style} of the project."""
    now = look(doc)
    return {key: dw.Style("#000000" if now["black"] else now["colours"].get(key, colour), now["dashes"].get(key, dash), LAYERS[key])
            for key, (colour, dash) in STYLES.items()}


def ink(doc, colour):
    """A colour that is no network's, as the project draws: itself, or black."""
    return "#000000" if look(doc)["black"] else colour


def letters(doc):
    return {**LETTERS, **look(doc)["letters"]}


def pen(doc, mm):
    return dw.pen_of(mm, WEIGHTS[look(doc)["weight"]])


# ---------------------------------------------------------------- the networks, read once

@dataclass
class Pipe:
    id: str
    set: str                            # its network's: PIPED but VENTS
    a: tuple                            # its axis, drawn on to the middle of its fittings, the way its water goes when it is known
    b: tuple
    storey: str
    size: str = ""                      # «Ø25»
    mm: float = 0.0
    known: bool = False                 # the way its water goes
    role: str = ""                      # drain_calc's
    slope: float = None
    flow: float = 0.0                   # the design flow, l/s (l/min of a drain)
    fixtures: tuple = ()
    upright: bool = False
    column: object = None               # its Column, if it is one's piece
    net: int = 0                        # its network's place in Read.nets
    elbow: bool = False                 # (0.737) the short piece between a drain's two bends of 45°: part of the turn, nothing is said of it

    @property
    def vent(self):
        return self.role == "vent"


@dataclass
class Column:
    """Upright pipes one over another."""
    set: str
    at: tuple
    z0: float
    z1: float
    pipes: list
    mm: float = 0.0
    name: str = ""                      # «D1»; "": a piece that only goes down to an appliance
    vent: bool = False                  # it only brings air
    through: bool = False               # it goes through a floor
    open_z: float = None                # z it is open to the air at


@dataclass
class Thing:
    """An appliance, a heater, a tank, a pump on the pipes."""
    id: str
    name: str
    kind: str
    at: tuple                           # its middle in plan
    storey: str
    ports: dict = field(default_factory=dict)           # {(net, member): its port's place}

    @property
    def sigla(self):
        return SIGLAS.get(self.kind, "")


@dataclass
class Net:
    set: str
    members: tuple
    start: tuple = None                 # (member, its port's index): where its water comes in, or goes out
    calc: dict = None                   # water_calc's or drain_calc's
    state: str = st.NONE
    source: str = None                  # what its water leaves: a heater, a tank, a pump
    link: bool = False                  # a drain that goes on to the public network
    said: bool = True                   # False: nobody said where its water comes in, the program took a free end of it


@dataclass
class Valve:
    """(0.739) A piece that stands on a pipe (model/mep_pieces.py)."""
    id: str
    kind: str                           # core/mep/pieces.KINDS
    set: str
    pipe: str
    at: tuple
    way: tuple                          # the way the water goes in it
    side: tuple                         # …its handle looks, in plan
    storey: str


@dataclass
class Read:
    pipes: dict = field(default_factory=dict)           # id -> Pipe
    columns: list = field(default_factory=list)
    things: dict = field(default_factory=dict)          # id -> Thing
    nets: list = field(default_factory=list)
    nodes: dict = field(default_factory=dict)           # core/mep/graph's
    middles: dict = field(default_factory=dict)         # {fitting: its middle}
    chambers: list = field(default_factory=list)        # mep_sewer.Chamber, and (0.742) mep_rain_out.Box: `of_set` tells them apart
    rain_to: str = ""                                   # (0.742) where the project says the rainwater goes
    taps: list = field(default_factory=list)            # (0.736) [(id, (x, y, z), storey)] of the gas
    valves: list = field(default_factory=list)          # (0.739) [Valve] of the water, and the stacks' cleanouts
    gutters: list = field(default_factory=list)         # [(id, a, b, storey)]
    dry: set = field(default_factory=set)               # {id} of the gutters with no downpipe
    kept: dict = field(default_factory=dict)            # (0.743) {a tank of rainwater: (its four corners in plan, its name, its litres of use)}
    storeys: list = field(default_factory=list)         # [(guid, name, z)] from the lowest up — (ROOF, …) the last, if there is any on it
    roof: object = None                                 # the flat roof in plan (shapely)

    def boxes(self, which):
        """The chambers of a network's drawings."""
        return [c for c in self.chambers if getattr(c, "set", DRAINS) == which]

    def of(self, which):
        return [p for p in self.pipes.values() if p.set == which]


def _middle(o):
    box = o.mesh.bounds() if o is not None and getattr(o, "mesh", None) is not None else None
    return tuple(float(box[0][k] + box[1][k]) / 2.0 for k in range(3)) if box is not None else None


def read(doc):
    """The Read of the project, kept until it changes."""
    key = json.dumps(look(doc)["letters"], sort_keys=True)
    kept = _KEPT.get(doc, key)
    return kept if kept is not Kept.MISS else _KEPT.put(doc, _read(doc), key)


def _read(doc):
    ifc, found = doc.ifc, mep.graph(doc)
    out = Read(nodes=found.nodes, storeys=sorted(doc.storeys(), key=lambda s: s[2]))
    lines, out.middles = dw.axes(found.nodes)
    follow = {start[0]: (net, start) for net, start in mc.starts(doc, found.nodes) if start is not None}
    ways, _left = mc._runs(doc, SimpleNamespace(read=found))
    drains = drain_calc.networks(doc)
    rows = {g: row for net in water_calc.networks(doc) + drains for g, row in net["pipes"].items()}
    elbows = {g: below for net in drains for g, below in net["elbows"].items()}
    states = {g: net.calc for net in mep_size.report(doc).nets for g in net.pipes}
    gas = mep_gas.report(doc)                                # (0.736)
    rows.update((g, {"qc": pipe.flow}) for g, pipe in gas.pipes.items())
    out.taps = [(g, tuple(ifc.gas_params(g)["at"]), doc.get(g).storey) for g in gas.cocks]
    rain = mep_rain.report(doc)                              # (0.741)
    rows.update((g, {"qc": flow}) for g, flow in rain.pipes.items())
    rows.update((x.guid, {"qc": x.flow, "role": "link" if x.link else "collector", "slope": x.slope if x.laid else None}) for x in rain.out.rows)      # (0.742)
    elbows.update((x.guid, x.guid) for x in rain.out.rows if x.elbow)
    rows.update((x.guid, {"qc": x.flow, "role": "buried", "fixtures": tuple(range(x.taps))}) for x in rain.reuse.rows)       # (0.743)
    out.kept = {x.guid: ([tuple(map(float, q)) for q in mep_reuse.outline(x)], x.name, mep_reuse.litres_of(x)) for x in rain.reuse.tanks}
    for e in ifc.pipe_pieces():
        g = e.GlobalId
        p, which = ifc.piece_params(g), SET_OF.get(ifc.system_of(g))
        if p["pipe"] is not None and which is not None and p["kind"] != COWL and doc.get(g) is not None:
            out.valves.append(Valve(g, p["kind"], which, p["pipe"], tuple(map(float, p["at"])), tuple(map(float, p["way"])), tuple(map(float, p["handle"])),
                                    doc.get(g).storey))
    levels = {g: z for g, _n, z in out.storeys}
    roof = _roof(doc, found, out.storeys)
    for one in found.networks:
        which = SET_OF.get(one.system)
        if one.medium != "pipe" or which is None:
            continue
        k = len(out.nets)
        calc, start = next((follow[g] for g in one.members if g in follow), (None, None))
        net = Net(which, tuple(one.members), start, calc, next((states[g] for g in one.members if g in states), st.NONE),
                  calc.get("source") if calc else None)
        net.state = gas.state if which == GAS else rain.state if which in (RAIN, REUSE) else net.state
        net.said = calc is None or which not in (COLD, HOT) or bool(net.source) or which == COLD and mep_size.entry_said(doc, calc)
        out.nets.append(net)
        for g in one.members:
            node = found.nodes[g]
            if node.kind != "segment" or g not in lines:
                continue
            a, b = lines[g]
            if g in ways and math.dist(ways[g][0], node.ports[0].at) > math.dist(ways[g][0], node.ports[1].at):
                a, b = b, a
            mm, size = mc._width(ifc, ifc.by_guid(g), node)
            row = rows.get(g) or rows.get(elbows.get(g)) or {}
            size = "" if g in elbows else size
            rise, run = abs(b[2] - a[2]), math.hypot(b[0] - a[0], b[1] - a[1])
            home = doc.get(g).storey                        # (one far under the storey it is told to be on: on the one it is in)
            if max(a[2], b[2]) < levels.get(home, -math.inf) - UNDER_ITS:
                home = next((s for s, _n, z in reversed(out.storeys) if z <= max(a[2], b[2]) + 1e-6), out.storeys[0][0])
            if roof is not None and which in (COLD, HOT) and min(a[2], b[2]) > roof[1] - ON_ROOF:
                home = ROOF
            net.link = net.link or row.get("role") == "link"
            out.pipes[g] = Pipe(g, which, tuple(map(float, a)), tuple(map(float, b)), home, size, mm, g in ways,
                                row.get("role", ""), row.get("slope"), float(row.get("qc") or 0.0), tuple(row.get("fixtures") or ()),
                                rise > gr.UPRIGHT * run, None, k, g in elbows)
        for g, port, member in one.equipment:
            o = doc.get(g)
            if o is None:
                continue
            if g not in out.things:
                middle = _middle(o) or found.nodes[g].ports[port].at
                over = roof is not None and which != RAIN and float(o.mesh.bounds()[0][2]) > roof[1] - ON_ROOF if _middle(o) else False
                kind = _fixture_kind(ifc, g) or (ifc.gas_params(g) or {}).get("kind") or {
                    mep_rain.DRAIN: "roof_drain", mep_rain.OUTLET: "gutter_outlet"}.get((ifc.rain_params(g) or {}).get("kind")) or ""
                out.things[g] = Thing(g, o.name or "", kind, middle[:2], ROOF if over else o.storey)
            out.things[g].ports[(k, member)] = tuple(map(float, found.nodes[g].ports[port].at))
    if roof is not None and ROOF in {p.storey for p in out.pipes.values()} | {x.storey for x in out.things.values()}:
        out.storeys, out.roof = [*out.storeys, (ROOF, t("mep.dr.roof"), roof[1])], roof[0]
    _rain(doc, out)
    _columns(doc, out)
    out.chambers, out.rain_to = mep_sewer.chambers(doc) + rain.out.boxes, rain.out.to
    return out


def _roof(doc, found, storeys):
    """(the flat roof in plan, z of its top) when some network of water goes over it, or None."""
    from .mep_supply import flat_roof
    high = max((port.at[2] for net in found.networks if SET_OF.get(net.system) in (COLD, HOT) for g in net.members
                for port in found.nodes[g].ports), default=-math.inf)
    if not storeys or high < storeys[-1][2] + 2.0:
        return None
    roof = flat_roof(doc)
    return roof if roof is not None and high > roof[1] - ON_ROOF else None


def _rain(doc, out):
    """The gutters and their downpipes: a gutter is no pipe, its downpipes are joined to none."""
    try:
        found = doc.ifc.gutter_lines()
    except Exception:                                       # noqa: BLE001 (a file with none, or still being read)
        return
    from .rain_calc import gutters
    out.dry = {r["guid"] for r in gutters(doc) if not r["run_downpipes"]}       # (0.741: those of a run with none, its outlets counted)
    for g, a, b, *_cuts in found:
        o = doc.get(g)
        if o is None:
            continue
        out.gutters.append((g, tuple(map(float, a)), tuple(map(float, b)), o.storey))
        for _end, e in doc.ifc.downpipes_of(g):
            box = doc.get(e.GlobalId).mesh.bounds() if doc.get(e.GlobalId) is not None else None
            if box is None or e.GlobalId in out.pipes:
                continue
            lo, hi = box
            x, y, wide = float(lo[0] + hi[0]) / 2.0, float(lo[1] + hi[1]) / 2.0, 1000.0 * float(hi[0] - lo[0])
            out.pipes[e.GlobalId] = Pipe(e.GlobalId, RAIN, (x, y, float(hi[2])), (x, y, float(lo[2])), o.storey, "Ø{:.0f}".format(wide),
                                         wide, True, upright=True, net=-1)


def _stacked(pipes):
    """Upright pipes one over another: [[Pipe] from the lowest up]."""
    out = []
    for p in sorted(pipes, key=lambda p: (min(p.a[2], p.b[2]), p.id)):
        home = next((h for h in out if h[-1].net == p.net and math.dist(h[-1].a[:2], p.a[:2]) < SAME_LINE
                     and -PASSES < min(p.a[2], p.b[2]) - max(h[-1].a[2], h[-1].b[2]) < GAP), None)
        if home is None:
            out.append([p])
        else:
            home.append(p)
    return out


def _columns(doc, out):
    """The upright pipes one over another, those told by a name named: a letter and a number, in the order one reads the plan —
    the same whatever they were made in."""
    levels = [z for _g, _n, z in out.storeys]
    tops, open_at = {}, {}
    for net in out.nets:
        if net.set == DRAINS and net.calc is not None:
            for top in mep_sewer.check(doc, net.calc).tops:
                tops[top.stack] = top
                if top.top is not None:
                    open_at[top.top] = top
    named = []
    stacks, tallest = _stacked([p for p in out.pipes.values() if p.upright]), {}
    for pieces in stacks:                                   # (0.741: the piece under a gutter's outlet is no downpipe: the network's tallest is)
        tall = max(pieces[-1].a[2], pieces[-1].b[2]) - min(pieces[0].a[2], pieces[0].b[2])
        tallest[pieces[0].net] = max(tallest.get(pieces[0].net, 0.0), tall)
    for pieces in stacks:
        first = pieces[0]
        one = Column(first.set, tuple(first.a[:2]), min(first.a[2], first.b[2]), max(pieces[-1].a[2], pieces[-1].b[2]), [p.id for p in pieces],
                     max([p.mm for p in pieces if p.role != "collector"] or [p.mm for p in pieces]))
        out.columns.append(one)
        for p in pieces:
            p.column = one
        crosses = one.through = any(one.z0 < z - PASSES and one.z1 > z + PASSES for z in levels[1:])
        if first.set == DRAINS:
            top = next((tops[p.id] for p in pieces if p.id in tops), None) or next((open_at[p.id] for p in pieces if p.id in open_at), None)
            one.vent = top is None and any(p.vent for p in pieces)      # (over one appliance's branch: it is there for the air)
            one.open_z = top.open_z if top is not None else one.z1 if one.vent and _is_open(out, pieces[-1]) else None
            keep = top is not None or one.vent and one.z1 - one.z0 >= LONG
            if top is not None:
                named.append((one, top.stack))
        else:
            keep = first.set == RAIN and one.z1 - one.z0 >= min(LONG, tallest[first.net]) or crosses and (one.z1 - one.z0 >= LONG or max(len(p.fixtures) for p in pieces) > 1)
        if keep and not any(c is one for c, _k in named):
            named.append((one, None))
    signs = letters(doc)
    for which in PIPED:
        mine = [(c, key) for c, key in named if (VENTS if c.vent else c.set) == which]
        mine.sort(key=lambda x: (-round(x[0].at[1], 1), round(x[0].at[0], 1), x[0].z0, x[0].pipes[0]))
        names = {}
        for c, key in mine:                             # (a stack's own air, moved aside on its way up: the stack's name)
            c.name = names.setdefault(key if key is not None else c.pipes[0], "{}{}".format(signs[which], len(names) + 1))


def _is_open(reads, p):
    """Is this upright pipe joined to nothing at its upper end?"""
    ports = reads.nodes[p.id].ports if p.id in reads.nodes else ()
    return bool(ports) and not max(ports, key=lambda q: q.at[2]).to


def stack_names(doc):
    """{the lowest pipe of a stack: its name on the drawings}: what the report tells it by."""
    return {p: c.name for c in read(doc).columns if c.name and c.set == DRAINS and not c.vent for p in c.pipes}


# ---------------------------------------------------------------- words

def _n(value, digits=1):
    text = "{:.{}f}".format(float(value), digits).replace(".", decimal_sep())
    return text


def slope_words(slope):
    return "{} %".format(_n(100.0 * slope, 1)).replace(decimal_sep() + "0 ", " ")


def pipe_words(p):
    """What is written along a pipe: its diameter, and the slope of a drain laid to one."""
    falls = p.set in (DRAINS, RAIN) and p.slope is not None and not p.upright and not p.vent and p.slope > 1e-4
    return "{}  {}".format(p.size, slope_words(p.slope)) if falls and p.size else p.size


def height_words(z):
    return "{}{}".format("+" if z >= 0 else "−", _n(abs(z), 2))


def _state_note(reads, which):
    """What state the calculation of these networks is in, and what the drawing is not."""
    found = [n.state for n in reads.nets if n.set == which]
    out = []
    if found:
        out.append(t("mep.dr.note.state", state=mc.state_words(st.worst(found))))
    out.append(t("mep.dr.note.concept"))
    return out


# ---------------------------------------------------------------- the ground: the storey's plan in grey

def base_plan(doc, storey):
    """The storey's plan with no installation in it, in grey, and nothing written on it: a copy to draw on."""
    kept = _BASES.get(doc)
    kept = _BASES.put(doc, {}) if kept is Kept.MISS else kept
    if storey not in kept:
        made = drawings.plan(doc, storey, "", underlay=False, links=False, hide=HIDDEN)
        for name in ("dims", "angles", "annotations", "grids", "marks", "rooms", "zones", "slopes", "pipe_sizes", "escape", "above", "points",
                     "contours", "platforms", "images", "faces", "surface_lines", "callouts", "slope_fills", "movable"):
            setattr(made, name, [])
        made.batters, made.underlay = np.zeros((0, 2, 2)), np.zeros((0, 2, 2))
        made.phase_legend = None
        made.north, made.faded = False, True
        kept[storey] = made
    return copy.copy(kept[storey])


def rooms_of(doc, storey):
    """[drawn.Room]: the storey's rooms' names, each to be put where there is room for it in its room."""
    out = []
    try:
        infos = doc.ifc.spaces(storey)
    except Exception:                                       # noqa: BLE001 (the IFC still being read)
        return out
    where = {name: at for at, name, _number, _area in drawings.room_labels(doc, storey)}
    for info in infos:
        poly = Polygon(info["outline"], info["holes"])
        if poly.is_valid and not poly.is_empty and info["name"]:
            at = where.get(info["name"])
            at = at if at is not None and poly.contains(Polygon([(at[0] + dx, at[1] + dy) for dx, dy in ((0, 0), (.01, 0), (0, .01))])) \
                else np.asarray(poly.representative_point().coords[0])
            out.append(dw.Room(tuple(map(float, at)), info["name"], poly))
    return out


# ---------------------------------------------------------------- a network's plan

def _span(reads, storey):
    """(the storey's level, the next one's or None, whether there is one under it)."""
    k = next(i for i, (g, _n, _z) in enumerate(reads.storeys) if g == storey)
    return reads.storeys[k][2], reads.storeys[k + 1][2] if k + 1 < len(reads.storeys) else None, k > 0


def _here(reads, column, storey):
    """(is this riser on this storey, does it go on up, does it go on down)."""
    z, above, under = _span(reads, storey)
    top = above if above is not None else math.inf
    if storey == ROOF:                                      # (only what does go over it)
        return column.z1 > z + 0.10, column.open_z is not None, column.z0 < z - 0.30
    return (column.z0 < top - 0.30 and column.z1 > z + 0.10 or not under and column.z1 > z - 1.0 and column.z0 < top - 0.30,
            above is not None and column.z1 > above + PASSES or column.open_z is not None,
            under and column.z0 < z - 0.30)


def storeys_of(doc, which):
    """[storey] that have something of a network on them, from the lowest up."""
    if which == TELECOM:
        there = {p.storey for p in wires(doc)[0].values() if p.kind in DATA}
    elif which == HVAC:
        there = {x.storey for x in _airs(doc)[0]} | {x[2] for x in _airs(doc)[1]}
    elif which == SOLAR:
        r = _sun(doc)
        there = ({ROOF} if r.panels else set()) | {doc.get(x.guid).storey for x in r.others}
    elif which in WIRED:
        there = {p.storey for p in wires(doc)[0].values() if p.kind != "board" and _wanted(which, p.kind)}
    else:
        reads = read(doc)
        there = {p.storey for p in _shown(reads, which)}
        there |= {g for g, _n, _z in reads.storeys if g != ROOF for c in _named(reads, which) if _here(reads, c, g)[0]}
        there |= {s for _g, _a, _b, s in reads.gutters} if which == RAIN else set()
    return [g for g, _n, _z in sorted(doc.storeys(), key=lambda s: s[2]) if g in there] + ([ROOF] if ROOF in there else [])


def _shown(reads, which):
    return [p for p in reads.pipes.values() if (p.set == DRAINS and p.vent if which == VENTS else p.set == which)]


def _named(reads, which):
    """The risers a network's plans tell by name: of its air, the stacks that are open too."""
    if which == VENTS:
        return [c for c in reads.columns if c.set == DRAINS and c.name and (c.vent or c.open_z is not None)]
    return [c for c in reads.columns if c.set == which and c.name]


def style_of(p):
    return VENTS if p.set == DRAINS and p.vent else p.set


def _flows(p):
    return p.known and not p.vent and p.set in (DRAINS, RAIN)


def _title(which):
    return t("mep.dr.set." + which)


def _plan(doc, which, storey, title):
    if which == TELECOM:
        return _telecom_plan(doc, storey, title)
    if which == HVAC:
        return _hvac_plan(doc, storey, title)
    if which == SOLAR:
        return _solar_plan(doc, storey, title)
    return _wired_plan(doc, which, storey, title) if which in WIRED else _piped_plan(doc, which, storey, title)


def _column_tag(c, top):
    """What a riser is told by: its name over its diameter — and, where it ends, where it is open."""
    out = [c.name, "Ø{:.0f}".format(c.mm)]
    if top and c.open_z is not None:
        out.append(t("mep.dr.open", z=height_words(c.open_z)))
    return tuple(out)


def _piped_plan(doc, which, storey, title):
    reads, pic = read(doc), dw.Picture(title or _title(which), styles(doc), left_note=t("mep.dr.note.left"))
    last = storey == ROOF or [g for g, _n, _z in reads.storeys if g != ROOF][-1] == storey
    pipes = [p for p in _shown(reads, which) if p.storey == storey]
    risers = [(c, *_here(reads, c, storey)[1:]) for c in _named(reads, which) if _here(reads, c, storey)[0]]
    used, dots = set(), set()
    for g, a, b, home in reads.gutters if which == RAIN else ():
        if home == storey:
            pic.lines.append(dw.Line([a[:2], b[:2]], RAIN, 0.6, dash=""))
            used.add("gutter")
    chambers = reads.boxes(which) if reads.storeys and storey == reads.storeys[0][0] else []
    boxes = [_square(c) for c in chambers]
    parts = {p.id: _outside(p, boxes) for p in pipes if math.dist(p.a[:2], p.b[:2]) > FLAT}
    for p in sorted(pipes, key=lambda p: p.mm):
        style = style_of(p)
        if p.id in parts:
            pic.lines += [dw.Line([a, b], style, pen(doc, p.mm), _flows(p)) for a, b in parts[p.id]]
            used.add(style)
        elif not (p.column is not None and p.column.name) and (round(p.a[0], 2), round(p.a[1], 2)) not in dots:
            dots.add((round(p.a[0], 2), round(p.a[1], 2)))
            pic.marks.append(dw.Mark("dot", p.a[:2], style))
            used.add(style)
    for c, up, down in risers:
        style = VENTS if which == VENTS or c.vent else c.set
        pic.marks.append(dw.Mark("riser", c.at, style, up=up, down=down))
        pic.labels.append(dw.Label(_column_tag(c, last), style, c.at, size=dw.TAG, tag=True, must=True))
        used.add("riser_" + style if which != VENTS or c.vent else "air")
    for one in chambers:
        pic.marks.append(dw.Mark("chamber", one.at, which, one.angle, one.side))
        pic.labels.append(dw.Label((chamber_code(one), "h {}".format(_n(one.deep, 2))), which, one.at, size=dw.TAG, tag=True, must=True,
                                   inside=one.side, clear=0.71 * one.side))
        used.add("chamber")
    if which != VENTS:
        used |= _ends(reads, which, storey, pic)
        used |= _things(reads, which, storey, pic, doc)
        used |= _valves(reads, which, storey, pic)          # (0.739)
    for p in sorted(pipes, key=lambda p: (-math.dist(p.a[:2], p.b[:2]), p.id)):
        words = pipe_words(p)
        if words and parts.get(p.id):
            pic.labels.append(dw.Label((words,), style_of(p), along=sorted(parts[p.id], key=lambda s: -math.dist(*s))))
    pic.rooms = rooms_of(doc, storey) if storey != ROOF else []
    pic.legend = _piped_legend(doc, reads, which, used)
    if storey != ROOF:
        from .mep_cuts import marks_on
        marks_on(doc, which, storey, pic)                   # (0.753: where the cuts are taken)
    pic.notes = _state_note(reads, DRAINS if which == VENTS else which)
    dry = sum(1 for g, _a, _b, home in reads.gutters if home == storey and g in reads.dry) if which == RAIN else 0
    if dry:
        pic.notes.insert(0, t("mep.dr.note.dry" + (".one" if dry == 1 else ""), n=dry))
    if storey != ROOF:
        _zoned(doc, storey, pic, OF_ZONES[which])
    return _on_roof(doc, reads.roof, [x.id for x in reads.things.values() if x.storey == ROOF], pic, title) if storey == ROOF else \
        _on_ground(doc, storey, pic, title)


def _on_roof(doc, roof, ids, pic, title):
    """…over the outline of the flat roof, with what stands on it."""
    from .mep_electric import _hull
    shapes = [roof] + [_hull(doc.get(g)) for g in ids]
    for shape in shapes:
        for ring in [shape.exterior, *shape.interiors] if shape is not None and shape.geom_type == "Polygon" else ():
            points = [tuple(map(float, p[:2])) for p in ring.coords]
            pic.grey += list(zip(points, points[1:]))
            pic.walls.append(points)
    pic.north = True
    return alone(pic, title)


def _square(one):
    """A chamber's outline in plan (shapely)."""
    turn, half = math.radians(one.angle), one.side / 2.0
    c, s = math.cos(turn), math.sin(turn)
    return Polygon([(one.at[0] + x * c - y * s, one.at[1] + x * s + y * c) for x, y in ((-half, -half), (half, -half), (half, half), (-half, half))])


def _outside(p, boxes):
    """[(a, b)] of a pipe in plan, the way it goes: what of it is out of the chambers it runs through."""
    line = LineString([p.a[:2], p.b[:2]])
    near = [b for b in boxes if b.intersects(line)]
    if not near:
        return [(tuple(p.a[:2]), tuple(p.b[:2]))]
    left = line.difference(unary_union(near))
    out = [tuple(g.coords) for g in getattr(left, "geoms", [left]) if g.geom_type == "LineString" and g.length > FLAT]
    return [(x[0], x[-1]) if math.dist(x[0], p.a[:2]) <= math.dist(x[-1], p.a[:2]) else (x[-1], x[0]) for x in out]


def chamber_code(one):
    """«CV3» of «Caixa de visita 3»; the one the pipe to the street leaves: «CRL»; (0.737) the drains' last, with no street to go
    to: «CS»; another's whole name. (0.742) The rainwater's: «CP3»."""
    if getattr(one, "set", DRAINS) == RAIN:
        number = re.search(r"(\d+)\s*$", one.name or "")
        return t("mep.dr.code.rain") + number.group(1) if number else one.name or t("mep.dr.code.rain")
    if one.last in ("end", "out"):
        return t("mep.dr.code.last" if one.last == "end" else "mep.dr.code.out")
    number = re.search(r"(\d+)\s*$", one.name or "")
    return t("mep.dr.code.chamber") + number.group(1) if number else one.name or t("mep.dr.code.chamber")


def _ends(reads, which, storey, pic):
    """Where each network's water comes in, or goes out: an arrow, and what is there."""
    used = set()
    for net in reads.nets:
        if net.set != which or net.start is None or net.source is not None:
            continue
        p = reads.pipes.get(net.start[0])
        if p is None or p.storey != storey:
            continue
        drains = which in (DRAINS, RAIN)
        at, other = (p.b, p.a) if drains else (p.a, p.b)
        way = np.subtract(at, other)[:2] if drains else np.subtract(other, at)[:2]
        if math.hypot(*way) < FLAT:
            continue
        kind = "out" if drains else "in"
        pic.marks.append(dw.Mark(kind, at[:2], which, math.degrees(math.atan2(way[1], way[0]))))
        pic.labels.append(dw.Label((end_words(net, reads),), which, at[:2], off=4.5, must=True))
        used.add(kind)
    return used


def end_words(net, reads):
    """What a network's own end is: where its water comes in — to be confirmed, when nobody said it — or goes out."""
    if net.set == RAIN and reads.rain_to and any(p.set == RAIN and p.role in ("collector", "link") for p in (reads.pipes.get(net.start[0]),) if p):
        return t("mep.dr.end.rain." + reads.rain_to)        # (0.742)
    if net.set in (DRAINS, RAIN):
        return t("mep.dr.end." + ("link" if net.link else "out"))
    return t("mep.dr.end." + ("in" if net.said else "in_unsaid"))


def _things(reads, which, storey, pic, doc):
    """The letters of the appliances on a network, and the signs of what heats, keeps or lifts its water."""
    used, nets = set(), {k for k, net in enumerate(reads.nets) if net.set == which}
    for one in sorted(reads.things.values(), key=lambda x: x.id):
        if one.storey != storey or not nets & {k for k, _m in one.ports}:
            continue
        if one.id in reads.kept:                                # (0.743: as large as it is)
            corners, _name, litres = reads.kept[one.id]
            pic.lines += [dw.Line([a, b], which, pen(doc, 25), dash="") for a, b in zip(corners, corners[1:] + corners[:1])]
            pic.labels.append(dw.Label((BOXED[one.kind][1], "{} m³".format(_n(litres / 1000.0, 1))), which, one.at, size=dw.TAG, tag=True, must=True,
                                       clear=0.5 * math.dist(corners[0], corners[2]), ring=corners))
            used.add("thing_" + one.kind)
        elif one.kind in BOXED and which in (COLD, HOT, GAS, RAIN, REUSE):
            sign, words = BOXED[one.kind]
            pic.marks.append(dw.Mark(sign, one.at, which, text=words))
            used.add("thing_" + one.kind)
        elif one.sigla:
            pic.labels.append(dw.Label((one.sigla,), which, one.at, centre=True, must=True, bold=True))
            used.add("sigla_" + one.sigla)
    for _g, at, home in reads.taps if which == GAS else ():
        if home == storey:
            pic.marks.append(tap_mark(at))
            used.add("tap")
    return used


# (0.739) a valve's sign, in mm, along its pipe: (its lines, what is filled)
_TIPS = [[(0.0, 0.0), (s * 1.7, 1.0), (s * 1.7, -1.0)] for s in (-1.0, 1.0)]
_RING = [(1.6 * math.cos(k * math.pi / 10), 1.6 * math.sin(k * math.pi / 10)) for k in range(21)]
_SQUARE = [(-1.3, -1.3), (1.3, -1.3), (1.3, 1.3), (-1.3, 1.3), (-1.3, -1.3)]
SIGNS = {"shutoff": ([], _TIPS),
         "room_valve": ([((0.0, 0.0), (0.0, 1.9)), ((-0.9, 1.9), (0.9, 1.9))], _TIPS),
         "check": ([((1.3, -1.2), (1.3, 1.2))], [[(-1.4, 1.1), (-1.4, -1.1), (1.3, 0.0)]]),
         "safety": ([(a, b) for ring in _TIPS for a, b in zip(ring, ring[1:] + ring[:1])] +
                    [((0.0, 0.0), (0.0, 1.0)), ((0.0, 1.0), (0.6, 1.25)), ((0.6, 1.25), (-0.6, 1.65)), ((-0.6, 1.65), (0.6, 2.05)), ((0.6, 2.05), (0.0, 2.3))], []),
         "meter": (list(zip(_RING, _RING[1:])), [[(-0.35, 0.0), (0.35, 0.0), (0.0, 1.3)]]),
         "cleanout": (list(zip(_SQUARE, _SQUARE[1:])) + [((-1.3, -1.3), (1.3, 1.3)), ((-1.3, 1.3), (1.3, -1.3))], [])}
BESIDE, NEXT = 3.6, 4.2                     # mm: a sign beside an upright pipe's circle; from one sign to the next
OFF_END, BOX = 2.4, 2.6                     # mm: from a pipe's end to the middle of a sign on it; half an appliance's sign


def valve_mark(kind, which, places=None, angle=0.0, stub=None):
    """The sign of a valve. places: mm -> where its middle is (None: the legend's sample); stub: where a thin line to it starts (or mm -> where)."""
    turn = math.radians(angle)
    c, s = math.cos(turn), math.sin(turn)
    if s < -1e-6 and abs(c) < 0.5 or c < 0.0 and kind != "check":        # (its handle up, or to the left)
        flip = -1.0
    else:
        flip = 1.0

    def draw(mm):
        x, y = places(mm) if places is not None else (0.0, 0.0)

        def p(q):
            u, v = q[0], q[1] * flip
            return x + (u * c - v * s) * mm, y + (u * s + v * c) * mm
        lines, solids = SIGNS[kind]
        start = stub(mm) if callable(stub) else stub
        return [(p(a), p(b)) for a, b in lines] + ([(start, (x, y))] if start is not None else []), [[p(q) for q in ring] for ring in solids]
    return dw.Mark("symbol", places(0.0) if places is not None else (0.0, 0.0), which, draw=draw)


def _apart(ons, gap):
    """Places along a line, no two nearer than `gap`, moved as little as that takes."""
    order = sorted(range(len(ons)), key=lambda k: ons[k])
    out, last = list(ons), None
    for k in order:
        out[k] = ons[k] if last is None else max(ons[k], last + gap)
        last = out[k]
    back = (sum(out) - sum(ons)) / len(ons) if ons else 0.0
    return [v - back for v in out]


def _by_line(signs, a, way):
    """[(how far along a line, how far off it)] of the appliances' signs."""
    return [((x - a[0]) * way[0] + (y - a[1]) * way[1], abs((x - a[0]) * way[1] - (y - a[1]) * way[0])) for x, y in signs]


def _on_line(ons, length, mm, signs=()):
    """Where on a pipe this long (m) its signs go: each where its valve is, no two over one another, clear of the pipe's ends — of the arrow
    the water comes in by — and of the appliances' signs (_by_line's); in its middle when there is no room for that."""
    low, high = OFF_END * mm, length - OFF_END * mm
    for on, off in signs:
        if off < (BOX + 1.1) * mm and -BOX * mm < on < length + BOX * mm:
            low, high = (max(low, on + (BOX + 2.1) * mm), high) if on < length / 2.0 else (low, min(high, on - (BOX + 2.1) * mm))
    out = _apart(ons, NEXT * mm)
    if high - low < max(out) - min(out):
        shift = (low + high) / 2.0 - (min(out) + max(out)) / 2.0
    else:
        shift = max(low - min(out), 0.0) or min(high - max(out), 0.0)
    return [v + shift for v in out]


def _past(signs, at, way, mm):
    """(where the first sign beside an upright pipe goes, where the line to it starts): m from the pipe, past the signs of the appliances that
    are in the way."""
    first, start = BESIDE * mm, 0.0
    for sign in signs:
        dx, dy = sign[0] - at[0], sign[1] - at[1]
        on, off = dx * way[0] + dy * way[1], abs(dx * way[1] - dy * way[0])
        if off < (BOX + 1.1) * mm and on + BOX * mm > 0.0 and on - BOX * mm < first + 1.7 * mm:
            first, start = max(first, on + (BOX + 2.1) * mm), max(start, on + BOX * mm if off < BOX * mm else 0.0)
    return first, start


def _valves(reads, which, storey, pic):
    """The valves of a plan: on the pipes that lie; beside those that go up, one after another the way their handles look."""
    used, upright, lying = set(), {}, {}
    signs = sorted((m.at for m in pic.marks if m.kind in ("box", "disc", "pump")), key=lambda p: (round(p[0], 3), round(p[1], 3)))
    for one in reads.valves:
        if one.set != which or one.storey != storey:
            continue
        used.add("valve_" + one.kind)
        if math.hypot(*one.way[:2]) > 0.5:
            lying.setdefault(one.pipe, []).append(one)
        else:
            upright.setdefault((round(one.at[0], 1), round(one.at[1], 1)), []).append(one)
    for g, these in lying.items():
        p = reads.pipes.get(g)
        a, b = (p.a[:2], p.b[:2]) if p is not None else (these[0].at[:2], these[0].at[:2])
        length = math.dist(a, b)
        way = ((b[0] - a[0]) / length, (b[1] - a[1]) / length) if length > FLAT else (0.0, 0.0)
        ons = [(v.at[0] - a[0]) * way[0] + (v.at[1] - a[1]) * way[1] for v in these]
        near = _by_line(signs, a, way)
        for k, one in enumerate(these):
            pic.marks.append(valve_mark(one.kind, which, lambda mm, k=k, a=a, way=way, ons=ons, length=length, near=near: tuple(
                a[j] + way[j] * _on_line(ons, length, mm, near)[k] for j in (0, 1)), math.degrees(math.atan2(one.way[1], one.way[0]))))
    for these in upright.values():
        for k, one in enumerate(sorted(these, key=lambda v: (v.at[2], v.id))):
            size = math.hypot(*one.side[:2]) or 1.0
            way = (one.side[0] / size, one.side[1] / size) if math.hypot(*one.side[:2]) > 0.1 else (1.0, 0.0)

            def beside(mm, at=one.at, way=way, k=k):
                far = _past(signs, at, way, mm)[0] + k * NEXT * mm
                return at[0] + way[0] * far, at[1] + way[1] * far

            def start(mm, at=one.at, way=way):
                far = _past(signs, at, way, mm)[1]
                return at[0] + way[0] * far, at[1] + way[1] * far
            pic.marks.append(valve_mark(one.kind, which, beside, math.degrees(math.atan2(way[1], way[0])), start))
    return used


def tap_mark(at):
    """(0.736) A tap on a pipe: two triangles, tip to tip."""
    def draw(mm):
        x, y = (0.0, 0.0) if at is None else at[:2]
        w, h = 1.7 * mm, 1.0 * mm
        return [], [[(x, y), (x + s * w, y + h), (x + s * w, y - h)] for s in (-1.0, 1.0)]
    return dw.Mark("symbol", (0.0, 0.0) if at is None else tuple(map(float, at[:2])), GAS, draw=draw)


def _thing_words(kind):
    if kind == "roof_drain":                                # (0.741)
        return t("mep.rw.name.drain")
    return t("mep.gs.name." + kind) if kind.startswith(("gas_bottles", "gas_box", "gas_meter")) else t("appliance." + kind)


def _piped_legend(doc, reads, which, used, plan=True):
    """The legend of what was drawn. plan: seen from above — a riser is a circle there, a line with its name elsewhere."""
    signs, out = letters(doc), []
    middle = {COLD: 25, HOT: 25, DRAINS: 75, VENTS: 75, RAIN: 75, REUSE: 25, GAS: 22}
    for key in PIPED:
        if key in used:
            out.append(dw.Legend(("line", key, pen(doc, middle[key]), None), t("mep.dr.line." + key + ("_way" if plan and key == DRAINS else ""))))
        if "riser_" + key in used:
            out.append(dw.Legend(("mark", dw.Mark("riser", (0.0, 0.0), key)) if plan else ("word", signs[key] + "n", key),
                                 t("mep.dr.riser." + key, code=signs[key] + "n") if plan else t("mep.dr.riser." + key, code="").lstrip(": ").capitalize()))
    if "air" in used:                                       # (on the plan of the air: a stack that is open itself)
        out.append(dw.Legend(("mark", dw.Mark("riser", (0.0, 0.0), VENTS)), t("mep.dr.riser.air", code=signs[DRAINS] + "n")))
    if "gutter" in used:
        out.append(dw.Legend(("line", RAIN, 0.6, ""), t("mep.dr.line.gutter")))
    if "chamber" in used:
        out.append(dw.Legend(("mark", dw.Mark("chamber", (0.0, 0.0), which)), t("mep.dr.chamber" + ("_rain" if which == RAIN else "") + ("_deep" if plan else ""))))
        said = {chamber_code(one): one.name or t("mep.out.last." + one.last) for one in reads.boxes(DRAINS) if one.last in ("end", "out")} if which == DRAINS else {}
        out += [dw.Legend(("word", code, DRAINS), name) for code, name in sorted(said.items())]
    for key in ("in", "out"):
        if key in used:
            out.append(dw.Legend(("mark", dw.Mark(key, (0.0, 0.0), which)), t("mep.dr.arrow." + key)))
    for kind, (sign, words) in BOXED.items():
        if "thing_" + kind in used:
            out.append(dw.Legend(("mark", dw.Mark(sign, (0.0, 0.0), which, text=words)), _thing_words(kind)))
    if "tap" in used:
        out.append(dw.Legend(("mark", tap_mark(None)), t("mep.gs.name.gas_cock")))
    for kind in SIGNS:                                      # (0.739)
        if "valve_" + kind in used:
            out.append(dw.Legend(("mark", valve_mark(kind, which)), t("mep.pc.kind." + kind)))
    for sigla in sorted(x[6:] for x in used if x.startswith("sigla_")):
        out.append(dw.Legend(("word", sigla, which), t("mep.dr.sigla." + sigla)))
    return out


# ---------------------------------------------------------------- the electrical plans

def _wanted(which, kind):
    lighting = kind.startswith(("light", "switch")) or kind == "emergency_light"
    outlets = kind.startswith("outlet") or kind == "fed"
    if kind == "board":
        return True
    return lighting if which == LIGHTS else outlets or kind in ("data_outlet", "tv_outlet", "junction_box") if which == OUTLETS else lighting or outlets


@dataclass
class Wire:
    """An electrical point: what it is, where, the circuits it is in."""
    id: str
    kind: str
    symbol: tuple                       # (kind, back, angle) as a plan draws it
    storey: str
    circuits: list = field(default_factory=list)
    commands: tuple = ()                # a switch's: the lights it is for

    @property
    def at(self):
        return float(self.symbol[1][0]), float(self.symbol[1][1])


def wires(doc):
    """({id: Wire}, [(board's id, circuit_report + "guid", "ids")] by their name's number), kept until the project changes."""
    kept = _WIRES.get(doc)
    if kept is not Kept.MISS:
        return kept
    ifc, points = doc.ifc, {}
    found = [(o, e, kind) for o, e, kind in me._elements(doc)]
    symbols = ifc.point_symbols([o.id for o, _e, _k in found]) if found else {}
    for o, e, kind in found:
        if o.id in symbols:
            points[o.id] = Wire(o.id, kind, symbols[o.id], o.storey,
                                commands=tuple(x for x in str(ifc._params(e).get(me.COMMANDS) or "").replace(",", " ").split() if x))
    rows = []
    for guid, _name in ifc.circuits():
        row = dict(ifc.circuit_report(guid), guid=guid, ids=ifc.circuit_points(guid))
        rows.append(row)
        for g in row["ids"]:
            if g not in points:                             # (an appliance or a unit wired straight to its circuit)
                middle = _middle(doc.get(g))
                if middle is None:
                    continue
                points[g] = Wire(g, "fed", ("fed", middle, 0.0), doc.get(g).storey)
            points[g].circuits.append(row["name"])
    return _WIRES.put(doc, (points, rows))


def _wired_plan(doc, which, storey, title):
    points, rows = wires(doc)
    pic = dw.Picture(title or _title(which), styles(doc), left_note=t("mep.dr.note.left"))
    here = {g: p for g, p in points.items() if p.storey == storey and _wanted(which, p.kind)}
    if which == CIRCUITS:
        _links(doc, pic, points, rows, storey)
    elif which == LIGHTS:
        _switched(pic, points, here)
    kinds = {}
    for p in sorted(here.values(), key=lambda p: p.id):
        kind, back, angle = p.symbol
        pic.marks.append(dw.Mark("symbol", p.at, "power", draw=lambda mm, s=(kind, back, angle): _symbol(*s, mm)))
        kinds.setdefault(kind, p)
        if p.kind == "board":
            pic.labels.append(dw.Label((doc.get(p.id).name or t("mep.dr.board"),), "power", p.at, size=dw.TAG, tag=True, must=True, bold=True))
        elif p.circuits and which != CIRCUITS:
            pic.labels.append(dw.Label((", ".join(p.circuits),), "power", _in_front(p), off=1.2))
    pic.rooms = rooms_of(doc, storey)
    for kind in sorted(kinds, key=lambda k: (k != "board", k)):
        pic.legend.append(dw.Legend(("mark", dw.Mark("symbol", (0.0, 0.0), "power", draw=lambda mm, k=kind: _symbol(k, (0.0, 0.0, 0.0), 0.0, mm))),
                                    t("mep.dr.point." + kind)))
    if which == LIGHTS and any(line.style == "links" for line in pic.lines):
        pic.legend.append(dw.Legend(("line", "links", 0.18, None), t("mep.dr.line.command")))
    here_names = {name for p in here.values() for name in p.circuits}
    if which == CIRCUITS:
        pic.legend += [dw.Legend(("line", "c" + r["guid"], 0.35, None), circuit_words(r)) for r in rows if r["name"] in here_names]
    elif here_names:
        pic.legend += [dw.Legend(("word", r["name"], "power"), circuit_words(r, False)) for r in rows if r["name"] in here_names]
    pic.notes = [t("mep.dr.note.wires")] if which == CIRCUITS and any(x.style.startswith("c") for x in pic.lines) else []
    if any(not p.circuits for p in here.values() if p.kind not in ("board", "junction_box") and p.kind not in DATA):
        pic.notes.append(t("mep.dr.note.loose"))
    pic.notes.append(t("mep.dr.note.electric"))
    _zoned(doc, storey, pic, "power")
    return _on_ground(doc, storey, pic, title)


def _telecom_plan(doc, storey, title):
    """(0.733) The telecommunications of a storey: each point's symbol, a line from it to its cabinet — along its duct when that is
    drawn —, or its cabinet's name when that is on another storey."""
    from . import mep_telecom as mt
    ifc, points = doc.ifc, {g: p for g, p in wires(doc)[0].items() if p.kind in DATA}
    here = {g: p for g, p in points.items() if p.storey == storey}
    pic = dw.Picture(title or _title(TELECOM), styles(doc), left_note=t("mep.dr.note.left"))
    home, name = {g: ifc.telecom_of(g) for g in points}, lambda g: doc.get(g).name or t("mep.dr.point.telecom_cabinet")
    ducts = {}
    for g in mt.ducts(doc)[0] + mt.ducts(doc)[2]:
        if doc.get(g).ifc_class == "IfcCableCarrierSegment":
            a, b, _z = ifc.segment_params(g)
            ducts.setdefault(mt.mm.stamp_of(ifc, g, mt.SYSTEM).get("to"), []).append((a[:2], b[:2]))
    kinds, straight = {}, False
    for g, p in sorted(here.items()):
        pic.marks.append(dw.Mark("symbol", p.at, TELECOM, draw=lambda mm, s=p.symbol: _symbol(*s, mm)))
        kinds.setdefault(p.kind, p)
        for a, b in ducts.get(g, ()):
            if math.dist(a, b) > FLAT:
                pic.lines.append(dw.Line([tuple(map(float, a)), tuple(map(float, b))], TELECOM, 0.18))
        to = points.get(home[g]) if home[g] != g else None
        if p.kind == mt.CABINET:
            pic.labels.append(dw.Label((name(g),), TELECOM, p.at, size=dw.TAG, tag=True, must=True, bold=True))
        if to is None:
            continue
        if to.storey != storey:
            if p.kind != mt.CABINET:
                pic.labels.append(dw.Label((name(to.id),), TELECOM, _in_front(p), off=1.2))
        elif g not in ducts:
            pic.lines.append(dw.Line([p.at, to.at], TELECOM, 0.35 if p.kind == mt.CABINET else 0.13, dash="hidden"))
            straight = True
    pic.rooms = rooms_of(doc, storey)
    for kind in sorted(kinds, key=lambda k: (k != mt.CABINET, k)):
        pic.legend.append(dw.Legend(("mark", dw.Mark("symbol", (0.0, 0.0), TELECOM, draw=lambda mm, k=kind: _symbol(k, (0.0, 0.0, 0.0), 0.0, mm))),
                                    t("mep.dr.point." + kind)))
    if straight:
        pic.legend.append(dw.Legend(("line", TELECOM, 0.13, "hidden"), t("mep.dr.line.telecom")))
    if any(g in ducts for g in here):
        pic.legend.append(dw.Legend(("line", TELECOM, 0.18, None), t("mep.dr.line.telecom_duct")))
    for g in sorted((g for g, p in points.items() if p.kind == mt.CABINET and (g in here or g in {home[x] for x in here})), key=name):
        n = sum(1 for x, h in home.items() if h == g and points[x].kind != mt.CABINET)
        to = home[g] if home[g] in points and home[g] != g else None
        pic.legend.append(dw.Legend(("word", "→", TELECOM), t("mep.dr.cabinet" + (".to" if to else ""), name=name(g), n=n, to=name(to) if to else "")))
    pic.notes = [t("mep.dr.note.star")] if straight else []
    if any(p.kind != mt.CABINET and home[g] is None for g, p in here.items()):
        pic.notes.append(t("mep.dr.note.no_cabinet"))
    pic.notes += [t("mep.dr.note.telecom"), t("mep.dr.note.concept")]
    _zoned(doc, storey, pic, "telecom")
    return _on_ground(doc, storey, pic, title)


@dataclass
class Air:
    """A unit of the air conditioning, or an extract: what a plan says of it."""
    id: str
    kind: str                           # ifc/equipment.EQUIPMENT's, "extractor"
    storey: str
    at: tuple
    ring: list                          # its outline in plan
    tag: str                            # «UI 3», or its name
    unit: object                        # mep_hvac.Unit


def _airs(doc):
    """([Air], [(points, what: a system's key, storey, id)] the ducts' outlines and the refrigerant's lines), kept until the project changes."""
    kept = _AIRS.get(doc)
    if kept is not Kept.MISS:
        return kept
    from . import mep_hvac as mh
    from .mep_supply import flat_roof
    ifc, found, roof = doc.ifc, mep.graph(doc), flat_roof(doc)
    units = []
    for u in mh.report(doc).units:
        o = doc.get(u.guid)
        hull = me._hull(o)
        if hull is None or hull.geom_type != "Polygon":
            continue
        over = roof is not None and float(me._bounds(o)[0][2]) > roof[1] - ON_ROOF and roof[0].contains(hull.centroid)
        tail = re.fullmatch(re.escape(t("mep.hv.name." + u.kind)) + r" (\d+)", u.name) if u.kind in (mh.INDOOR, mh.OUTDOOR, mh.EXTRACTOR) else None
        units.append(Air(u.guid, u.kind, ROOF if over else o.storey, (hull.centroid.x, hull.centroid.y), [tuple(map(float, c[:2])) for c in hull.exterior.coords],
                         t("mep.dr.hv.tag." + u.kind, n=tail.group(1)) if tail else u.name or t("mep.dr.hv." + ("extractor" if u.kind == mh.EXTRACTOR else "unit")), u))
    lines, runs = dw.axes(found.nodes)[0], []
    for one in found.networks:
        if one.system in AIRED or one.medium == "duct":
            for g in one.members:
                o, node = doc.get(g), found.nodes[g]
                if o is None or node.kind not in ("segment", "fitting"):
                    continue
                if one.medium == "duct":
                    hull = me._hull(o)
                    if hull is not None and hull.geom_type == "Polygon":
                        runs.append(([tuple(map(float, c[:2])) for c in hull.exterior.coords], one.system or "supply_air", o.storey, g))
                elif g in lines:
                    a, b = lines[g][0], lines[g][-1]
                    level = math.dist(a[:2], b[:2]) > FLAT
                    if not level and abs(a[2] - b[2]) < STANDING:   # (0.754: one that comes down a façade is a small circle)
                        continue
                    over = roof is not None and min(a[2], b[2]) > roof[1] - ON_ROOF and roof[0].contains(Point(a[0], a[1]))
                    runs.append(([tuple(map(float, p[:2])) for p in (lines[g] if level else lines[g][:1])], one.system, ROOF if over else o.storey, g))
    return _AIRS.put(doc, (units, runs))


def _air_sign(kind, ring, at, mm):
    """(lines, solids) of a unit in plan: its outline — the outdoor one's with its fan, an extract a crossed circle."""
    def circle(r, n=25):
        pts = [(at[0] + r * math.cos(a), at[1] + r * math.sin(a)) for a in np.linspace(0.0, 2 * math.pi, n)]
        return list(zip(pts, pts[1:]))
    if kind == "extractor":
        r, k = max(0.08, 1.5 * mm), math.sqrt(0.5)
        return circle(r) + [((at[0] - s * r * k, at[1] - r * k), (at[0] + s * r * k, at[1] + r * k)) for s in (1, -1)], []
    lines = list(zip(ring, ring[1:]))
    if kind == "outdoor_unit":
        lines += circle(0.36 * min(math.dist(*x) for x in lines if math.dist(*x) > 0.05))
    return lines, []


def _hvac_plan(doc, storey, title):
    """(0.734) The air conditioning of a storey (or of the flat roof): each unit with its class, a line to its outdoor one — or where that
    is —, the extracts with their flow, the ducts and the refrigerant pipes that are drawn; the legend tells what each room asks for."""
    from . import mep_hvac as mh
    units, runs = _airs(doc)
    pic = dw.Picture(title or _title(HVAC), styles(doc), left_note=t("mep.dr.note.left"))
    here, by_id = [x for x in units if x.storey == storey], {x.id: x for x in units}
    names = {**{g: name for g, name, _z in doc.storeys()}, ROOF: t("mep.dr.roof")}
    of = {x.unit.mate: x for x in units if x.kind == mh.INDOOR and x.unit.mate}
    size = lambda x: "{} kW".format(_n(x.unit.size)) if x.unit.size else None               # noqa: E731
    kinds, paired, systems = {}, False, {}
    for points, system, home, g in runs:
        if home != storey:
            continue
        duct = SYSTEMS[system][0] == "duct"
        name = "air_" + system
        pic.styles.setdefault(name, dw.Style("#000000" if look(doc)["black"] else SYSTEMS[system][3], "" if duct else "dashed" if system == "condensate" else "dashdot",
                                             "CLIMA_" + system.upper()))
        pic.lines += [dw.Line([a, b], name, 0.25 if duct else 0.35) for a, b in zip(points, points[1:]) if math.dist(a, b) > FLAT]
        systems[system] = name
        if len(points) == 1:
            at = points[0]
            ring = [(at[0] + UPRIGHT_SIGN * math.cos(a), at[1] + UPRIGHT_SIGN * math.sin(a)) for a in np.linspace(0.0, 2 * math.pi, 13)]
            pic.lines += [dw.Line([a, b], name, 0.25, dash="") for a, b in zip(ring, ring[1:])]
            continue
        node = mep.graph(doc).nodes[g]
        if node.kind == "segment":
            _mm, words = mc._width(doc.ifc, doc.ifc.by_guid(g), node)
            ends = sorted(zip(points, points[1:]), key=lambda s: -math.dist(*s))
            if words and math.dist(*ends[0]) > 0.6:
                pic.labels.append(dw.Label((words,), name, along=ends[:2]))
    for x in sorted(here, key=lambda x: (x.kind, x.id)):
        pic.marks.append(dw.Mark("symbol", x.at, HVAC, draw=lambda mm, x=x: _air_sign(x.kind, x.ring, x.at, mm)))
        kinds.setdefault(x.kind, x)
        if x.kind == mh.EXTRACTOR:
            words = (x.tag,) + ((t("mep.dr.hv.flow", flow=_n(x.unit.flow, 0)),) if x.unit.flow else ())
            pic.labels.append(dw.Label(words, HVAC, x.at, size=dw.TAG, tag=True, must=True, clear=0.10))
            continue
        words, mate = [x.tag, size(x) or t("mep.dr.hv.later")], by_id.get(x.unit.mate)
        if x.kind == mh.INDOOR and mate is not None:
            if mate.storey == storey and x.unit.piped:      # (0.754: its pipes are drawn)
                pass
            elif mate.storey == storey:
                pic.lines.append(dw.Line([x.at, mate.at], HVAC, 0.13, dash="hidden"))
                paired = True
            else:
                words.append(t("mep.dr.hv.to", tag=mate.tag, where=names.get(mate.storey, "")))
        elif x.id in of and of[x.id].storey != storey:
            words.append(t("mep.dr.hv.of", tag=of[x.id].tag, where=names.get(of[x.id].storey, "")))
        pic.labels.append(dw.Label(tuple(words), HVAC, x.at, size=dw.TAG, tag=True, must=True, ring=x.ring))
    pic.rooms = rooms_of(doc, storey) if storey != ROOF else []
    order = (mh.INDOOR, mh.OUTDOOR, mh.EXTRACTOR)
    for kind in sorted(kinds, key=lambda k: (order.index(k) if k in order else len(order), k)):
        x = kinds[kind]
        pic.legend.append(dw.Legend(("mark", dw.Mark("symbol", (0.0, 0.0), HVAC, draw=lambda mm, x=x: _air_sign(x.kind, x.ring, x.at, mm))),
                                    t("mep.hv.name." + kind) if kind in order else doc.get(x.id).name or t("mep.dr.hv.unit")))
    if paired:
        pic.legend.append(dw.Legend(("line", HVAC, 0.13, "hidden"), t("mep.dr.line.hvac")))
    for system in sorted(systems):
        pic.legend.append(dw.Legend(("line", systems[system], 0.35, None), _system(system)))
    rows = {r.room.id: r for r in mh.report(doc).loads}
    told = [x for x in here if x.kind not in (mh.OUTDOOR, mh.EXTRACTOR) and x.unit.room is not None and x.unit.room.id in rows]
    for x in sorted(told, key=lambda x: (mh._n(x.unit.name), x.tag)):
        row = rows[x.unit.room.id]
        cool = None if row.cool.missing else _n(mh.ml.math_round(row.cool.watts) / 1000.0, 2)
        heat = None if row.heat.missing else _n(mh.ml.math_round(row.heat.watts) / 1000.0, 2)
        pic.legend.append(dw.Legend(("word", x.tag, HVAC), "{}: {}".format(x.unit.room.name, ", ".join(
            [t("mep.dr.hv.cool", kw=cool) if cool else t("mep.hv.load.no_cool")] + ([t("mep.dr.hv.heat", kw=heat)] if heat else [])))))
    pic.notes = [t("mep.dr.note.pairs")] if paired else []
    if any(rows[x.unit.room.id].cool.missing for x in told):
        pic.notes.append(t("mep.dr.note.no_loads"))
    elif told:
        pic.notes.append(t("mep.dr.note.loads"))
    pic.notes.append(t("mep.dr.note.concept"))
    if storey == ROOF:
        from .mep_supply import flat_roof
        return _on_roof(doc, flat_roof(doc)[0], [], pic, title)
    return _on_ground(doc, storey, pic, title)


def _sun(doc):
    from . import mep_solar as ms
    return ms.report(doc)


def _solar_sign(kind, ring):
    """(lines, solids) in plan: a panel with its middle lines, a collector with a diagonal; the inverter's outline with one, the battery's with two."""
    lines = list(zip(ring, ring[1:]))
    if len(ring) == 5 and kind == "pv_panel":
        half = [((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0) for a, b in lines]
        lines += [(half[0], half[2]), (half[1], half[3])]
    elif len(ring) == 5 and kind == "solar_collector":
        lines.append((ring[0], ring[2]))
    elif kind in ("inverter", "solar_battery"):
        x0, y0, x1, y1 = (f(p[k] for p in ring) for f, k in ((min, 0), (min, 1), (max, 0), (max, 1)))
        lines += [((x0, y0), (x1, y1))] if kind == "inverter" else [((x0, y0), (x1, y1)), ((x0, y1), (x1, y0))]
    return lines, []


def _solar_ring(doc, x):
    """The outline in plan of a panel as it stands, or of what is on a wall."""
    from ..core.mep import panels as pn
    if x.kind in pn.SIZES:
        ring = pn.outline(pn.Spot(x.kind, 0, tuple(x.p["at"]), x.p["turn"], x.p["tilt"], x.p["azimuth"], tuple(x.p["size"])))
        return [tuple(map(float, p[:2])) for p in ring.exterior.coords]
    hull = me._hull(doc.get(x.guid))
    return [tuple(map(float, c[:2])) for c in hull.exterior.coords] if hull is not None else []


def _solar_plan(doc, storey, title):
    """(0.735) The roofs seen from above with the panels and the collectors on them, those of a plane told together: how many, their slope, the
    way they face; or the storey of the inverter and the battery."""
    from . import mep_solar as ms
    from .mep_solar_commands import way_words
    r, pic = _sun(doc), dw.Picture(title or _title(SOLAR), styles(doc), left_note=t("mep.dr.note.left"))
    kinds = {}

    def sign(x):
        ring = _solar_ring(doc, x)
        at = tuple(np.mean(np.asarray(ring[:-1]), axis=0)) if ring else tuple(map(float, x.p["at"][:2]))
        if ring:
            pic.marks.append(dw.Mark("symbol", at, SOLAR, draw=lambda _mm, ring=ring: _solar_sign(x.kind, ring)))
            kinds.setdefault(x.kind, [(px - at[0], py - at[1]) for px, py in ring])
        return at, ring
    if storey == ROOF:
        for kind in ("solar_collector", "pv_panel"):
            for those, tilt, azimuth, _roof_id in ms.groups(r, kind):
                places = [sign(x) for x in those]
                middle = np.mean([at for at, _ring in places], axis=0)
                at, ring = min(places, key=lambda p: (round(math.dist(p[0], middle), 3), p[0]))
                watts = {x.p["power"] for x in those}
                words = [t("mep.dr.sl.tag." + kind, n=len(those)), t("mep.dr.sl.way", tilt=_n(tilt, 0), way=way_words(azimuth, len(those) == 1))
                         if tilt >= 1 else t("mep.sl.level")]
                if kind == "pv_panel" and len(watts) == 1 and watts != {None} and watts != {0.0}:
                    words[0] += " × {} W".format(_n(watts.pop(), 0))
                pic.labels.append(dw.Label(tuple(words), SOLAR, at, size=dw.TAG, tag=True, must=True, ring=ring or None))
    else:
        pic.rooms = rooms_of(doc, storey)
        for x in r.others:
            if doc.get(x.guid).storey == storey:
                at, ring = sign(x)
                words = (x.name,) + (("{} kWh".format(_n(x.p["capacity"])),) if x.p["capacity"] else ())
                pic.labels.append(dw.Label(words, SOLAR, at, size=dw.TAG, tag=True, must=True, ring=ring or None))
    for kind in ("pv_panel", "solar_collector", "inverter", "solar_battery"):
        if kind in kinds:
            pic.legend.append(dw.Legend(("mark", dw.Mark("symbol", (0.0, 0.0), SOLAR, draw=lambda _mm, k=kind: _solar_sign(k, _to_scale(kinds[k])))),
                                        t("mep.sl.name." + kind)))
    if storey == ROOF:
        n, m = (len(r.of(k)) for k in ("pv_panel", "solar_collector"))
        pic.notes += [t("mep.dr.sl.total", n=n, kw=_n(r.power, 2))] if n and r.power else []
        pic.notes += [t("mep.dr.sl.gives", kwh=_n(round(r.energy("pv_panel") / 50.0) * 50.0, 0))] if n and r.energy("pv_panel") else []
        pic.notes += [t("mep.dr.sl.collectors", n=m)] if m else []
    pic.notes.append(t("mep.dr.note.concept"))
    return _over_roofs(doc, pic, title) if storey == ROOF else _on_ground(doc, storey, pic, title)


def _to_scale(ring, most=0.7):
    """An outline round the origin no larger than a legend's sample at 1:100."""
    size = max(max(abs(v) for v in p) for p in ring) or 1.0
    k = min(1.0, most / 2.0 / size)
    return [(x * k, y * k) for x, y in ring]


def _over_roofs(doc, pic, title):
    """A Picture over the outlines of all the roofs, plane by plane, with what stands on them."""
    from . import mep_solar as ms
    from .mep_supply import flat_roof
    shapes = []
    for o in doc.objects.values():
        if getattr(o, "ifc_class", "") == "IfcRoof" and getattr(o, "mesh", None) is not None and len(o.mesh.verts):
            planes = [p[0] for p in ms._planes(o)] if doc.ifc.kind_of(o.id) != "organic_roof" else []
            shapes += planes or [me._hull(o)]
    slab = flat_roof(doc)
    shapes += [slab[0]] if slab is not None else []
    mine = {o.id for o, _e, _k in ms.mm.elements(doc, ms.SYSTEM)}
    for face in ms.faces(doc, 0.0, 0.0, mine)[0]:
        shapes += [g for b in face.blocked for g in getattr(b.intersection(face.ring), "geoms", [b.intersection(face.ring)])]
    for shape in shapes:
        for ring in [shape.exterior, *shape.interiors] if shape is not None and shape.geom_type == "Polygon" else ():
            points = [tuple(map(float, p[:2])) for p in ring.coords]
            pic.grey += list(zip(points, points[1:]))
            pic.walls.append(points)
    pic.north = True
    return alone(pic, title)


def _symbol(kind, back, angle, mm):
    if kind == "fed":                                       # (a circle with a dot: where the circuit ends on the appliance)
        ring = [(back[0] + r * mm * math.cos(a), back[1] + r * mm * math.sin(a)) for r in (1.4, 0.5) for a in np.linspace(0.0, 2 * math.pi, 17)]
        return list(zip(ring[:17], ring[1:17])), [ring[17:]]
    from ..ifc.electrical import point_symbol
    return point_symbol(kind, back, angle, mm)


def _in_front(p):
    """A place just out of a point's symbol, on the room's side of its wall."""
    if p.kind.startswith(("light", "fed")):
        return p.at
    turn = math.radians(p.symbol[2])
    return p.at[0] - math.sin(turn) * 0.20, p.at[1] + math.cos(turn) * 0.20


def circuit_words(r, named=True):
    """«C4: Tomadas, 16 A, 4 mm², 8 pontos»."""
    words = t("mep.dr.circuit" if r["points"] != 1 else "mep.dr.circuit.one", kind=t("circuit." + r["kind"]), a=_n(r["breaker"], 0),
              s=_n(r["section"], 1).replace(decimal_sep() + "0", ""), n=r["points"])
    return "{}: {}".format(r["name"], words) if named else words


def _switched(pic, points, here):
    """What each switch commands: a dashed arc from it to the nearest of its lights, from that to the next."""
    done = set()
    for p in sorted(here.values(), key=lambda p: p.id):
        left, at = [points[g].at for g in p.commands if g in here], p.at
        group = frozenset(left)
        if left and group in done:                      # (another switch for the same lights: to the nearest of them only)
            left = [min(left, key=lambda q: (math.dist(at, q), q))]
        done.add(group)
        while left:
            near = min(left, key=lambda q: (math.dist(at, q), q))
            left.remove(near)
            pic.lines.append(dw.Line(_arc(at, near), "links", 0.18))
            at = near


def _arc(a, b, bow=0.14, n=9):
    a, b = np.asarray(a, float), np.asarray(b, float)
    side = np.array((-(b - a)[1], (b - a)[0])) * 4.0 * bow
    return [tuple(map(float, a + (b - a) * s + side * s * (1.0 - s))) for s in np.linspace(0.0, 1.0, n)]


def _links(doc, pic, points, rows, storey):
    """The circuits' lines on a storey: along their conduits where they are drawn, else from the board to each point in turn, the
    nearest first — the order of the points, not the way of the cables."""
    now = look(doc)
    for k, r in enumerate(rows):
        name = "c" + r["guid"]
        colour = "#000000" if now["black"] else PALETTE[k % len(PALETTE)]
        pic.styles[name] = dw.Style(colour, ("", "dashed", "dashdot", "hidden")[k // len(PALETTE) % 4 if not now["black"] else k % 4],
                                    "CIRCUITO_" + re.sub(r"\W+", "_", r["name"] or str(k + 1)))
        drawn_ones = [g for g in doc.ifc.circuit_conduits(r["guid"]) if doc.get(g) is not None and doc.get(g).storey == storey]
        for g in drawn_ones:
            try:
                a, b, _z = doc.ifc.segment_params(g)
            except Exception:                               # noqa: BLE001 (a bend)
                continue
            if math.dist(a[:2], b[:2]) > FLAT:
                pic.lines.append(dw.Line([tuple(map(float, a[:2])), tuple(map(float, b[:2]))], name, 0.25))
        spots = {points[g].at for g in r["ids"] if g in points and points[g].storey == storey}
        board = points.get(r["board"])
        if not drawn_ones and spots:
            left, first = sorted(spots), None
            at = board.at if board is not None and board.storey == storey else None
            if at is None:
                at = first = min(left, key=lambda q: math.dist(q, board.at) if board is not None else q[0] + q[1])
                left.remove(first)
                pic.marks.append(dw.Mark("dot", first, name))
            for _ in range(len(left)):
                near = min(left, key=lambda q: (math.dist(at, q), q))
                left.remove(near)
                pic.lines.append(dw.Line([at, near], name, 0.25))
                at = near
        mine = [x for x in pic.lines if x.style == name]
        if mine:
            longest = sorted(mine, key=lambda x: -math.dist(x.points[0], x.points[-1]))
            pic.labels.append(dw.Label((r["name"],), name, along=[(x.points[0], x.points[-1]) for x in longest[:4]], must=True, bold=True))
        elif spots:
            pic.labels.append(dw.Label((r["name"],), name, sorted(spots)[0], off=2.5, must=True, bold=True))


# ---------------------------------------------------------------- on paper

ZONED = ("shaft", "plant", "gallery", "access")             # (0.746) the technical zones that are spaces to be built or left clear; the rules are the program's alone
OF_ZONES = {COLD: "water", HOT: "water", DRAINS: "drains", VENTS: "drains", RAIN: "rain", REUSE: "rain", GAS: "gas"}


def _zoned(doc, storey, pic, group):
    """(0.746) The courettes and technical spaces of this network on its storey's plan, dashed and named. (One that is a room has its walls and its name
    there already.)"""
    from . import mep_zones as mz
    levels = sorted((z, g) for g, _n, z in doc.storeys())
    k = next((k for k, s in enumerate(levels) if s[1] == storey), None)
    if k is None:
        return
    low, high = levels[k][0] + 0.10, (levels[k + 1][0] if k + 1 < len(levels) else levels[k][0] + 2.60) - 0.10
    found = [z for z in mz.zones(doc) if z.kind in ZONED and z.source != "room" and z.takes(group) and z.between(low, high)]
    if not found:
        return
    pic.styles = dict(pic.styles, zone=dw.Style("#4a4a4a", "dashed", "ZONAS_TECNICAS"))
    for z in found:
        ring = [tuple(map(float, p)) for p in z.outline]
        pic.lines.append(dw.Line([*ring, ring[0]], "zone", 0.25))
        at = z.polygon.representative_point()
        pic.labels.append(dw.Label((z.name,), "zone", (float(at.x), float(at.y)), size=dw.TAG, tag=True, must=True, ring=ring))
    pic.legend.append(dw.Legend(("line", "zone", 0.25, None), t("mep.dr.line.zone")))


def _on_ground(doc, storey, pic, title):
    """A Picture over its storey's plan: the drawings.Drawing of it."""
    out = base_plan(doc, storey)
    out.title, out.net = title, pic
    pic.north = True
    return framed(out, SCALE, title)


def alone(pic, title, unscaled=False):
    """A Picture that is a drawing by itself (a scheme, an isometric)."""
    out = drawings.Drawing(title, net=pic)
    out.unscaled = unscaled
    return framed(out, SCALE, title)


def framed(base, scale, title):
    """A copy of an installation's drawing with the room it takes on paper at this scale, its tags and legend counted."""
    out = copy.copy(base)
    out.frame = None
    rings = base.cut if getattr(base, "outline", None) is None else base.outline
    out.net = replace(base.net, walls=[[*map(tuple, np.asarray(r, float)[:, :2]), tuple(map(float, r[0][:2]))] for r in rings] or base.net.walls)
    mm = float(scale or SCALE) / 1000.0
    if out.net.chains:                                      # (0.753: as far from what they measure on paper at any scale)
        strings, shut = _strings(out.net.chains, mm)
        out.dims, out.net.shut = [d for d in base.dims if len(d) < 7 or not d[6].get("net")] + strings, shut
    box, lines = out.bounds(), out.net.bounds()
    corners = [tuple(map(float, c)) for c in box] if box is not None else []
    corners += [(x + way * max(max(dw.width_of(name, dw.WORD), dw.width_of(height, dw.WORD)) + 3.0 - dw.EDGE, 0.0) * mm, y)
                for x, y, name, height, way in out.net.floors]
    corners += [lines[:2], lines[2:]] if lines is not None else []
    if not corners:
        corners = [(0.0, 0.0), (1.0, 1.0)]
    whole = (min(c[0] for c in corners), min(c[1] for c in corners), max(c[0] for c in corners), max(c[1] for c in corners))
    out.frame, out.net_place = dw.frame(out.net, whole, mm)
    out.title = title
    return out


def _strings(chains, mm):
    """(the drawing's dimensions, the rooms they take) of drawn.Picture.chains, `mm` metres to a millimetre of paper."""
    dims, shut = [], []
    for places, edge, way, upright, key in chains:
        line, kept = edge + way * dw.DIMS * mm, []
        for x in sorted(round(v, 2) for v in places):       # (as they are written elsewhere: the figures add up)
            if not kept or x - kept[-1] > 0.004:
                kept.append(x)
        for p, q in zip(kept, kept[1:]):
            ends = [np.array((edge, z) if upright else (z, edge)) for z in (p, q)]
            lines = [np.array((line, z) if upright else (z, line)) for z in (p, q)]
            dims.append((*ends, *lines, _n(q - p, 2), None, {"chain": key, "net": True}))
        if len(kept) > 1:
            near, far = sorted((edge + way * 0.5 * mm, line + way * dw.DIMS_ROOM * mm))
            low, high = kept[0] - 8.0 * mm, kept[-1] + 8.0 * mm
            shut.append((near, low, far, high) if upright else (low, near, high, far))
    return dims, shut


def views(doc):
    """[(kind, ref)] of every drawing there is something for, network by network: its plans from the lowest storey up, its scheme, its
    isometric; (0.753) then those of them all together: the rooms' walls, the cuts, the details."""
    from . import mep_cuts
    nets, out = read(doc).nets, []
    for which in SETS:
        out += [(PLAN, "{}|{}".format(which, g)) for g in storeys_of(doc, which)]
        if any(net.set == which and net.start is not None for net in nets):
            out.append((SCHEME, which))
        if any(net.set == which for net in nets):
            out.append((ISO, which))
    return out + mep_cuts.refs(doc)


def of_view(doc, kind, ref, title):
    """The drawing of one of KINDS, or None when there is nothing of it (any more)."""
    if kind in TOGETHER:
        from . import mep_cuts
        return mep_cuts.of_view(doc, kind, ref, title)
    which, _bar, storey = str(ref or "").partition("|")
    if which not in SETS:
        return None
    if kind == PLAN:
        return _plan(doc, which, storey, title) if storey in storeys_of(doc, which) else None
    if (kind, which) not in views(doc):
        return None
    from . import mep_schemes
    return mep_schemes.scheme(doc, which, title) if kind == SCHEME else mep_schemes.isometric(doc, which, title) if kind == ISO else None


def name_of(doc, kind, which, storey=None):
    """What a drawing is called: «Água fria — Piso 1», «Esquema vertical — Esgotos»."""
    if kind in TOGETHER:                                    # (0.753)
        from . import mep_cuts
        return mep_cuts.name_of(doc, kind, "{}|{}".format(which, storey or "") if kind == WALL else which)
    if kind == PLAN:
        level = t("mep.dr.roof") if storey == ROOF else next((name for g, name, _z in doc.storeys() if g == storey), "")
        return "{} — {}".format(_title(which), level)
    return "{} — {}".format(t("mep.dr.kind." + kind), _title(which))
