"""(0.617) The water supply networks worked out (chapter F, step 1, of docs/PLANO-RECURSOS-EM-FALTA.md): from the model
as it is connected — fixture → pipe → bend → tee → main —, each cold and hot water network (the pipes and fittings joined
by their ports) with:

- its entry: the free end the water comes in by — the one marked «Entrada» on its pipe, else the lowest free end
  (then the first made);
- for each pipe: the fixtures it feeds (those on its far side from the entry), their accumulated flow Qa, the design
  flow Qc (core/water_supply.py: DR 23/95), its velocity, its head loss — and whether the velocity is within 0,5–2,0
  m/s;
- for each fixture: the head lost from the entry to it (the pipes on its path, the fittings as 20 % more length), and
  the height it stands above the entry.

Read from the model each time it is asked (kept until the document changes). A network that is not a tree (a ring), or
with no free end, is not worked out («sem entrada»).

(0.638) A water heater (core/appliances.HEATERS) joins the two: the hot network that leaves it has it for its entry
("source": the heater) — not a free end —, and on the cold network it is a fixture that takes what its hot network's
fixtures ask together. The hot networks are worked out first, for that. Each fixture also gets the length ("run") and
the water ("volume", litres) of the pipes from the entry to it: the wait for hot water.

(0.730) So do a tank and a pump (core/appliances.SUPPLY) on the cold water: what leaves by its outlet is a network of its
own, with it for its entry; on the one that comes to it, it is a "station" and not a fixture. A pump takes there what it
gives further on; a tank a steady flow — what fills it in the hours it is to be filled in —, whatever is being used. The
pressure of each network starts where its water does (`starts`): at the mains, at a tank's lowest water, at a pump."""

from dataclasses import dataclass, field

import ifcopenshell.util.element as ue

from ..core import hot_water as hw
from ..core import water_supply as ws
from ..core.appliances import HEATERS, PUMP, SUPPLY as STATIONS, TANK, tank_shape
from ..core.mep import pumping as pu
from ..core.mep import storage as so
from .kept import Kept

SYSTEMS = ("cold", "hot")
ENTRY = "Entrada"                   # a pipe's parameter: "start" | "end" — the water comes in by that end of it
# a pipe's inner diameter (mm) by its nominal outer one (mm): multilayer / PEX — else 80 % of it
INNER = {16: 12.0, 20: 16.0, 25: 20.0, 32: 26.0, 40: 32.0, 50: 40.8, 63: 51.4}
# (0.631) what was worked out last (model/kept.py: by the document itself and its IFC, not by id(doc) — an address is
# used again by a new document, whose revision may be the same: a new project took the networks of one already closed)
_KEPT = Kept()


def inner_diameter(outer):
    """m: the inner diameter of a pipe of outer diameter `outer` (m)."""
    mm = round(outer * 1000.0)
    return INNER.get(mm, outer * 1000.0 * 0.8) / 1000.0


def _outer(ifc, e, kept=None):
    """A pipe's outer diameter (m) — its type's Pset_PipeSegmentTypeCommon, read straight from the type (get_psets
    makes every set of the element into a dict: 0,3 ms a pipe), each type once (kept)."""
    type_ = next((rel.RelatingType for rel in getattr(e, "IsTypedBy", None) or ()), None)
    if type_ is None:
        return None
    if kept is not None and type_.id() in kept:
        return kept[type_.id()]
    found = None
    for pset in getattr(type_, "HasPropertySets", None) or ():
        if pset.is_a("IfcPropertySet"):
            for prop in pset.HasProperties or ():
                if prop.Name == "OuterDiameter" and prop.is_a("IfcPropertySingleValue") and prop.NominalValue:
                    found = float(prop.NominalValue.wrappedValue) * ifc.unit_scale
    if kept is not None:
        kept[type_.id()] = found
    return found


def _length(ifc, e):
    """A pipe's length (m): its base quantity, read straight from it."""
    for rel in getattr(e, "IsDefinedBy", None) or ():
        if rel.is_a("IfcRelDefinesByProperties"):
            q = rel.RelatingPropertyDefinition
            if q.is_a("IfcElementQuantity"):
                for one in q.Quantities or ():
                    if one.Name == "Length" and one.is_a("IfcQuantityLength"):
                        return float(one.LengthValue) * ifc.unit_scale
    return 0.0


def _ports(e):
    """An element's ports, as they come (not sorted by place: IfcModel.ports costs 0,5 ms an element)."""
    return [o for rel in (getattr(e, "IsNestedBy", None) or ()) for o in rel.RelatedObjects
            if o.is_a("IfcDistributionPort")]


def _run(ifc, start):
    """The pipes and fittings joined to `start` through their ports (IfcModel.run_of, with _ports)."""
    out, stack, seen = [], [start], {start}
    while stack:
        g = stack.pop()
        out.append(g)
        for port in _ports(ifc.by_guid(g)):
            other = ifc.connected(port)
            owner = ifc.owner_of(other) if other is not None else None
            if owner is not None and owner.GlobalId not in seen and (owner.is_a("IfcFlowSegment")
                                                                      or owner.is_a("IfcFlowFitting")):
                seen.add(owner.GlobalId)
                stack.append(owner.GlobalId)
    return out


def _fixture_kind(ifc, guid):
    kind = ifc.kind_of(guid)
    try:
        if kind == "fixture":
            return ifc.fixture_params(guid)["kind"]
        if kind == "appliance":
            return ifc.appliance_params(guid)["kind"]
    except Exception:                                   # noqa: BLE001
        pass
    return None


def networks(doc):
    """[{"system", "pipes": {guid: {...}}, "fixtures": {guid: {...}}, "stations": {tank or pump it brings water to: {...}},
    "entry": (pipe guid, port index) or None, "source": the heater, tank or pump it leaves, "also": [the others],
    "why": "" | "no_entry" | "ring"}] — every cold / hot water network of the model."""
    ifc = doc.ifc
    kept = _KEPT.get(doc)
    if kept is not Kept.MISS:
        return kept
    out = []
    try:
        seen, found = set(), []
        pipes = [o.id for o in doc.objects.values() if getattr(o, "is_bim", False)
                 and o.ifc_class in ("IfcPipeSegment", "IfcPipeFitting")]
        for start in pipes:
            if start in seen:
                continue
            system = ifc.system_of(start)
            if system not in SYSTEMS:
                seen.add(start)
                continue
            members = _run(ifc, start)
            seen.update(members)
            found.append((system, members))
        # (0.638) the hot networks first: what each heater's fixtures ask is what it takes from the cold one; (0.730) and
        # of the cold ones, each after those that leave the pumps on it
        found = [_gather(ifc, system, members) for system, members in found]
        out, takes = [None] * len(found), {}
        leaves = {ends.source[0]: k for k, ends in enumerate(found) if ends.system == "cold" and ends.source}

        def work(k, above=()):
            if out[k] is not None:
                return
            for station, (kind, _g, _z) in found[k].stations.items():
                if kind == PUMP and station in leaves and leaves[station] not in (*above, k):
                    work(leaves[station], (*above, k))
            net = out[k] = _network(doc, found[k], takes)
            if net["source"] and net["entry"]:
                before = takes.get(net["source"], (0.0, 0.0))
                takes[net["source"]] = (before[0] + sum(f["flow"] for f in net["fixtures"].values())
                                        + sum(s["qa"] for s in net["stations"].values()),
                                        before[1] + sum(s["steady"] for s in net["stations"].values()))
        for k in sorted(range(len(found)), key=lambda k: found[k].system != "hot"):
            work(k)
    except RuntimeError:                                  # (the IFC still being read)
        return []
    return _KEPT.put(doc, out)


@dataclass
class Ends:
    """What a network of pipes is joined to."""
    system: str
    members: list
    links: dict = field(default_factory=dict)           # element -> [(neighbour guid or None, is it no pipe)]
    fixtures: dict = field(default_factory=dict)        # fixture guid -> the member it hangs from
    taps: dict = field(default_factory=dict)            # (0.633) fixture guid -> the height of its connection
    free: set = field(default_factory=set)              # the members with a free port
    heaters: set = field(default_factory=set)           # (0.638) the water heaters on it
    source: tuple = None                                # …(what its water comes out of, the member joined to that)
    also: list = field(default_factory=list)            # (0.730) others its water comes out of too
    stations: dict = field(default_factory=dict)        # …{tank or pump it brings water to: (kind, member, height)}


def _gather(ifc, system, members):
    out, inside = Ends(system, members, {g: [] for g in members}), set(members)
    for g in members:
        for port in _ports(ifc.by_guid(g)):
            other = ifc.connected(port)
            owner = ifc.owner_of(other) if other is not None else None
            if owner is None:
                out.free.add(g)
                out.links[g].append((None, False))
            elif owner.GlobalId in inside:
                out.links[g].append((owner.GlobalId, False))
            else:
                out.links[g].append((owner.GlobalId, True))
                kind = _fixture_kind(ifc, owner.GlobalId)
                gives = kind in HEATERS and system == "hot"     # (the hot water comes out of it: not one of its fixtures)
                if kind in STATIONS:
                    gives = (getattr(other, "FlowDirection", None) or "") == "SOURCE"
                    if not gives:
                        out.stations.setdefault(owner.GlobalId, (kind, g, float(ifc._placement_si(other)[2, 3])))
                        continue
                elif kind in HEATERS:
                    out.heaters.add(owner.GlobalId)
                if gives:
                    if out.source is None:
                        out.source = (owner.GlobalId, g)
                    elif owner.GlobalId != out.source[0]:
                        out.also.append(owner.GlobalId)
                    continue
                out.fixtures.setdefault(owner.GlobalId, g)
                out.taps.setdefault(owner.GlobalId, float(ifc._placement_si(other)[2, 3]))
    return out


def _steady(doc, guid, pumped):
    """l/s that fill a tank in the hours it is to be filled in."""
    from . import mep
    hours = so.LIFT_HOURS if pumped else mep.settings(doc)["fill_hours"]
    return so.fill_flow(tank_shape(doc.ifc.supply_data(guid)).litres, hours)


def _network(doc, ends, takes=None):
    ifc, system, members, links = doc.ifc, ends.system, ends.members, ends.links
    fixtures, taps, free, heaters, source = ends.fixtures, ends.taps, ends.free, ends.heaters, ends.source
    net = {"system": system, "pipes": {}, "fixtures": {}, "stations": {}, "entry": None, "why": "", "source": None,
           "also": list(ends.also)}
    segments = {g for g in members if ifc.by_guid(g).is_a("IfcPipeSegment")}
    entry = None
    if source is not None and source[1] in segments:    # (0.638) the heater's pipe, by its end on the heater
        for k, port in enumerate(ifc.ports(source[1])):
            other = ifc.connected(port)
            owner = ifc.owner_of(other) if other is not None else None
            if owner is not None and owner.GlobalId == source[0]:
                entry, net["source"] = (source[1], k), source[0]
    # (the free ends with their port's place in the pipe — 0 its start, 1 its end —: only these few are sorted)
    loose = [(g, k) for g in sorted(free & segments) for k, port in enumerate(ifc.ports(g))
             if ifc.connected(port) is None]
    entry = entry or _entry(doc, loose)
    if entry is None:
        net["why"] = "no_entry"
        return net
    net["entry"] = entry
    # the tree from the entry: each member's parent
    parent, order, stack = {entry[0]: None}, [], [entry[0]]
    while stack:
        g = stack.pop()
        order.append(g)
        for other, is_fixture in links[g]:
            if other is None or is_fixture:
                continue
            if other in parent:
                if parent[g] != other and parent.get(other) != g:
                    net["why"] = "ring"
                continue
            parent[other] = g
            stack.append(other)
    if net["why"] == "ring":
        return net
    # the fixtures each member feeds: its own, and its children's
    fed = {g: [] for g in members}
    for guid, at in [*fixtures.items(), *((g, s[1]) for g, s in ends.stations.items())]:
        fed[at].append(guid)
    for g in reversed(order):
        if parent.get(g) is not None:
            fed[parent[g]] += fed[g]
    # (0.638: a heater on the cold network takes what the fixtures of its hot network ask; 0.730: a pump what it gives
    # further on, a tank what fills it)
    takes = takes or {}
    pumped = net["source"] is not None and _fixture_kind(ifc, net["source"]) == PUMP
    flows = {f: takes.get(f, (0.0, 0.0))[0] if f in heaters else ws.flow_of(_fixture_kind(ifc, f)) for f in fixtures}
    steady = {}
    for g, (kind, _at, _z) in ends.stations.items():
        flows[g], steady[g] = takes.get(g, (0.0, 0.0)) if kind == PUMP else (0.0, _steady(doc, g, pumped))
    z_entry = _free_point(ifc, entry)[2]
    loss, outers = {}, {}
    run, water = {}, {}                                  # (0.638) the pipes' length and water down to each, m and l
    for g in order:                                      # (from the entry outwards: the head lost down to each)
        before = loss.get(parent.get(g), 0.0) if parent.get(g) is not None else 0.0
        run[g], water[g] = run.get(parent.get(g), 0.0), water.get(parent.get(g), 0.0)
        e = ifc.by_guid(g)
        if not e.is_a("IfcPipeSegment"):
            loss[g] = before
            continue
        outer = _outer(ifc, e, outers)
        qa = sum(flows[f] for f in fed[g])
        qc = ws.design_flow(qa) + sum(steady.get(f, 0.0) for f in fed[g])
        row = {"fixtures": [f for f in fed[g] if f in fixtures], "stations": [f for f in fed[g] if f in ends.stations],
               "qa": qa, "qc": qc, "outer": outer, "inner": None, "v": None, "j": None, "ok": None, "length": None,
               "category": None}
        if outer:
            inner = inner_diameter(outer)
            material = ue.get_material(e, should_skip_usage=True)
            category = None
            if material is not None and material.is_a("IfcMaterialProfileSet") and material.MaterialProfiles:
                category = getattr(material.MaterialProfiles[0].Material, "Category", None)
            v = ws.velocity(qc, inner)
            length = _length(ifc, e)
            j = ws.head_loss(v, inner, category)
            row.update(inner=inner, v=v, j=j, length=length, category=category,
                       ok=(ws.V_MIN - 1e-9 <= v <= ws.V_MAX + 1e-9) if qc > 0 else None)
            loss[g] = before + j * length * ws.FITTINGS
            run[g] += length
            water[g] += hw.pipe_volume(inner, length)
        else:
            loss[g] = before
        net["pipes"][g] = row
    for fixture, at in fixtures.items():                 # (0.633: its rise to its connection, not to its floor)
        net["fixtures"][fixture] = {"flow": flows[fixture], "loss": loss.get(at, 0.0),
                                    "rise": float(taps.get(fixture, z_entry)) - float(z_entry),
                                    "run": run.get(at, 0.0), "volume": water.get(at, 0.0),
                                    "heater": fixture in heaters}
    for guid, (kind, at, z) in ends.stations.items():
        net["stations"][guid] = {"kind": kind, "qa": flows[guid], "steady": steady[guid],
                                 "flow": ws.design_flow(flows[guid]) + steady[guid], "loss": loss.get(at, 0.0),
                                 "rise": z - float(z_entry)}
    return net


# (0.633) the pressure the water arrives with (VALUES TO CONFIRM): the supply's at the network's entry when the project
# says none — a usual one, to be asked of the water company —, and a metre of water in kPa
SUPPLY = 300.0                      # kPa
KPA_PER_METRE = 9.81
# (0.724) for the pressure's sake a pipe grows this many sizes over the one its velocity asks, no more: a house's main
# made a Ø63 to do without a pump is no solution (the program's own rule: TO CONFIRM)
GROW_MOST = 2
AS_MUCH = 1.02                      # …and the pipes there are stay when they serve with no more pipe than this many times


def supply_of(doc):
    """The pressure (kPa) at the networks' entry: the project's (the Verifier's settings, «water_pressure»), else
    SUPPLY."""
    from ..verify import project
    try:
        value = project.settings(doc).get("water_pressure")
    except Exception:                                       # noqa: BLE001
        value = None
    return float(value) if isinstance(value, (int, float)) and value > 0 else SUPPLY


MAINS = "mains"


@dataclass
class Start:
    """(0.730) What a cold network's water starts with, at its entry."""
    of: str = MAINS                     # MAINS | TANK | PUMP
    guid: str = None                    # that tank or pump
    kpa: float = None                   # None: not known (nobody said the mains' pressure)
    asked: bool = False                 # it is what the pump is asked for, no curve of its there to say what it gives
    mains: bool = False                 # it changes with the mains' pressure
    # a pump's: what comes to it, what everything it feeds needs of it, the flow, and what no flow changes of its head
    inlet: float = None                 # kPa
    needed: float = 0.0                 # kPa
    flow: float = 0.0                   # l/s
    over: float = 0.0                   # m: its outlet over its inlet
    lost: float = 0.0                   # m, before it and after it to the worst
    worst: str = None                   # …of what it feeds
    points: list = field(default_factory=list)          # its curve (core/mep/pumping.Point)


def _on(nets):
    """{a heater, a tank or a pump: (the place of the cold network that comes to it, its row there)}"""
    out = {}
    for n, net in enumerate(nets):
        if net["system"] == "cold":
            out.update((g, (n, f)) for g, f in net["fixtures"].items() if f.get("heater"))
            out.update((g, (n, s)) for g, s in net["stations"].items())
    return out


def _reaches(nets, n, on):
    """[(guid, m lost, m climbed from its entry)] of all that a cold network has to get to: its fixtures, what is on the
    hot ones of its heaters, its tanks and pumps."""
    net = nets[n]
    out = [(g, f["loss"], f["rise"]) for g, f in [*net["fixtures"].items(), *net["stations"].items()]]
    for hot in nets:
        if hot["system"] == "hot" and on.get(hot["source"], (None,))[0] == n:
            before = on[hot["source"]][1]
            out += [(g, before["loss"] + f["loss"], before["rise"] + f["rise"]) for g, f in hot["fixtures"].items()]
    return out


def starts(doc, supply=None):
    """(0.730) {the place of a cold network in networks(): its Start}. supply: the mains' pressure (kPa), None: not known.
    A tank's is its lowest water's over its outlet, whatever the mains'. A pump's is what it gives at the flow asked by
    the curve that was written down for it; with none, what it is asked for: P_MIN at the worst of what it feeds."""
    nets = networks(doc)
    on, out = _on(nets), {}

    def of(n, above=()):
        if n in out or n in above:
            return out.get(n) or Start(mains=True)
        net = nets[n]
        source = net["source"]
        kind = _fixture_kind(doc.ifc, source) if source else None
        if kind == TANK:
            shape = tank_shape(doc.ifc.supply_data(source))
            found = Start(TANK, source, KPA_PER_METRE * (shape.low - so.OUTLET_Z))
        elif kind == PUMP:
            found = _pumped(doc, net, source, _reaches(nets, n, on))
            m, row = on.get(source, (None, None))
            if m is not None:
                before = of(m, (*above, n))
                found.lost += row["loss"]
                found.mains = before.mains
                if before.kpa is not None:
                    found.inlet = before.kpa - KPA_PER_METRE * (row["loss"] + row["rise"])
            head = pu.at_flow(found.points, found.flow)
            if head is not None and found.inlet is not None:
                found.kpa = found.inlet + KPA_PER_METRE * (head - found.over)
            elif head is None:
                found.kpa, found.asked, found.mains = found.needed, True, False
        else:
            found = Start(MAINS, None, supply, mains=True)
        out[n] = found
        return found
    for n, net in enumerate(nets):
        if net["system"] == "cold" and not net["why"]:
            of(n)
    return out


def _pumped(doc, net, guid, ends):
    data = doc.ifc.supply_data(guid)
    try:
        points = pu.parse(data["curve"])
    except pu.BadCurve:
        points = []
    out = Start(PUMP, guid, points=points, flow=net["pipes"][net["entry"][0]]["qc"])
    heights = {(p.Name or ""): float(doc.ifc._placement_si(p)[2, 3]) for p in _ports(doc.ifc.by_guid(guid))}
    out.over = heights.get("outlet", 0.0) - heights.get("cold", 0.0)
    if ends:
        out.worst, out.lost, rise = max(ends, key=lambda e: (round(e[1] + e[2], 9), str(e[0])))
        out.needed = ws.P_MIN + KPA_PER_METRE * (out.lost + rise)
    return out


def pressures(doc, supply=None):
    """(0.633) The pressure the water reaches each fixture with: [{"guid", "name", "system", "loss" (m of head lost
    along the pipes, fittings counted), "rise" (m it is above the entry), "pressure" (kPa)}] — a fixture on the cold
    and the hot network: a line each —, the least first. The supply's pressure less what the pipes take and the
    height: p = supply − 9,81 · (loss + rise). (0.730) After a tank or a pump, its own (starts) in the supply's place; "of":
    where it starts, "asked": it is what a pump with no curve is asked for, "mains": it changes with the supply's."""
    supply = supply_of(doc) if supply is None else float(supply)
    out = []
    nets = networks(doc)
    on, begin = _on(nets), starts(doc, supply)
    for n, net in enumerate(nets):
        # (0.638) a heater's hot network starts where the cold water reaches it: what was lost and climbed down to it
        m, before = on.get(net["source"], (None, None)) if net["system"] == "hot" else (n, None)
        start = begin.get(m) or Start(MAINS, None, supply, mains=True)
        lost, risen = (before["loss"], before["rise"]) if before else (0.0, 0.0)
        for guid, f in net["fixtures"].items():
            obj = doc.get(guid)
            loss, rise = f["loss"] + lost, f["rise"] + risen
            out.append({"guid": guid, "name": getattr(obj, "name", "") or "", "system": net["system"],
                        "loss": loss, "rise": rise, "pressure": start.kpa - KPA_PER_METRE * (loss + rise), "net": n,
                        "of": start.of, "asked": start.asked, "mains": start.mains})
    return sorted(out, key=lambda r: (r["pressure"], r["name"]))


def _heads(doc, nets, supply):
    """[m there are to spend on the way, by network, or None: not known — or a pump's, that is asked for what it takes]."""
    every = networks(doc)
    begin, on = starts(doc, supply or None), _on(every)
    place = {id(net): n for n, net in enumerate(every)}
    out = []
    for net in nets:
        n = place[id(net)] if net["system"] == "cold" else on.get(net["source"], (None,))[0]
        start = begin.get(n) or Start(MAINS, None, supply or None, mains=True)
        out.append((start.kpa - ws.P_MIN) / KPA_PER_METRE if start.kpa is not None and start.of != PUMP else None)
    return out


def sizes(doc, specs, supply=None, keep=(), fastest=None):
    """(0.724; the first part as «Dimensionar águas» had it since 0.617) {pipe guid: the spec to give it} for the
    networks that can be worked out — `specs` the catalogue's pipes [(outer m, spec)] —: the thinnest in which its
    design flow runs at V_MAX or less.

    supply: the pressure (kPa) at the entry, when somebody said it. Where the water would then reach a fixture with less
    than P_MIN, the pipes on its way grow — the one that loses most a metre first, none thicker than the one that feeds
    it, GROW_MOST sizes at the most — until it does; a fixture that would still not serve makes none grow: that asks for
    pumping. The pipes there are stay when they do all that with no more pipe. keep: pipes that stay as they are,
    counted as they are. fastest (0.729): the velocity (m/s) not to go over, when less than V_MAX is wanted."""
    specs = sorted(specs, key=lambda s: s[0])
    nets = [net for net in networks(doc) if not net["why"]]
    if not specs or not nets:
        return {}
    inners, chosen = [inner_diameter(outer) for outer, _s in specs], {}
    fastest = min(fastest or ws.V_MAX, ws.V_MAX)
    for net in nets:
        for guid, row in net["pipes"].items():
            if guid not in keep:
                chosen[guid] = next((k for k, d in enumerate(inners) if ws.velocity(row["qc"], d) <= fastest + 1e-9),
                                    len(specs) - 1)
    heads = _heads(doc, nets, supply)
    if any(head is not None for head in heads):
        _grow(nets, chosen, specs, inners, heads)
    return {guid: specs[k][1] for guid, k in chosen.items()}


def _ways(nets):
    """{(a network's place, a fixture): ([the pipes the water takes to it, from the entry], how much it climbs)} — a
    hot one's from where the cold water comes in, through its heater."""
    ways = {}
    for n, net in enumerate(nets):
        for guid, row in net["pipes"].items():
            for fixture in [*row["fixtures"], *row["stations"]]:
                ways.setdefault((n, fixture), []).append(guid)
    heads = {f: (ways.get((n, f), []), one["rise"]) for n, net in enumerate(nets) if net["system"] == "cold"
             for f, one in net["fixtures"].items() if one.get("heater")}
    out = {}
    for (n, fixture), way in ways.items():
        before, risen = heads.get(nets[n].get("source"), ([], 0.0)) if nets[n]["system"] == "hot" else ([], 0.0)
        out[(n, fixture)] = (before + way, (nets[n]["fixtures"].get(fixture) or nets[n]["stations"][fixture])["rise"] + risen)
    return out


def _grow(nets, chosen, specs, inners, heads):
    """`chosen` {pipe: its place in specs} grown until each fixture that can be is reached with the m there are to spend on
    the way (heads, by network: the losses and the climb)."""
    rows = {guid: row for net in nets for guid, row in net["pipes"].items()}
    order = {guid: k for k, guid in enumerate(rows)}
    least = dict(chosen)
    top = {guid: min(k + GROW_MOST, len(inners) - 1) for guid, k in chosen.items()}

    def lost(guid, place):
        row = rows[guid]
        inner = inners[place] if place is not None else row["inner"]
        if not inner or not row["length"]:
            return 0.0
        return ws.head_loss(ws.velocity(row["qc"], inner), inner, row["category"]) * row["length"] * ws.FITTINGS

    ways, room, users = {}, {}, {}
    for key, (way, rise) in _ways(nets).items():
        head = heads[key[0]]
        if head is not None and sum(lost(g, top.get(g)) for g in way) <= head - rise + 1e-9:        # (it can be served)
            ways[key], room[key] = way, head - rise
            for g in way:
                users.setdefault(g, []).append(key)
    now = {g: lost(g, chosen.get(g)) for g in users}
    total = {key: sum(now[g] for g in way) for key, way in ways.items()}
    while total:
        worst = max(total, key=lambda key: (round(total[key] - room[key], 9), -order[ways[key][-1]]))
        if total[worst] <= room[worst] + 1e-9:
            break
        way = ways[worst]
        pick = max((g for g in way if g in chosen and chosen[g] < top[g]), default=None,
                   key=lambda g: (round(now[g] / max(rows[g]["length"], 1e-9), 9), -order[g]))
        if pick is None:
            break
        wanted = chosen[pick] + 1                           # (what feeds it, first: no thinner than it will be)
        grown = next(g for g in way if g in chosen and (g == pick or chosen[g] < min(wanted, top[g])))
        chosen[grown] += 1
        after = lost(grown, chosen[grown])
        for key in users[grown]:
            total[key] += after - now[grown]
        now[grown] = after
    if chosen == least:
        return
    # (the bends of a thicker pipe take some of it: its length, and so all this, is not quite the same worked out again)
    outer = {round(1000.0 * s[0]): k for k, s in enumerate(specs)}
    there = {g: outer.get(round(1000.0 * (rows[g]["outer"] or 0.0))) for g in chosen}
    if all(k is not None and least[g] <= k <= top[g] for g, k in there.items()) and \
            all(sum(lost(g, there.get(g)) for g in way) <= room[key] + 1e-9 for key, way in ways.items()):
        def pipe(places):
            return sum((rows[g]["length"] or 0.0) * specs[k][0] for g, k in places.items())
        if pipe(there) <= AS_MUCH * pipe(chosen):
            chosen.update(there)


def needed_supply(doc):
    """(0.724) The least pressure (kPa) at the entry for the water to reach every fixture with P_MIN, the pipes as they
    are: (kPa, that fixture's line of pressures()) or (None, None) with no network worked out. Assumes nothing. (0.730) Of
    what the mains reach by themselves: what comes after a tank or a pump is theirs to bring."""
    found = [r for r in pressures(doc, 0.0) if r["mains"]]
    return (ws.P_MIN - found[0]["pressure"], found[0]) if found else (None, None)


def pressure_rows(doc):
    """«Águas: pressão nos aparelhos» — a line a fixture and network, the worst first: dicts with "guid", "kind"
    "water_pressure", "name", "system_name", "head_loss_m" (m), "rise_m" (m), "pressure" (kPa), "status"."""
    from ..i18n import lang, t
    from ..ifc.systems import SYSTEMS as names
    out = []
    for r in pressures(doc):
        label = names[r["system"]][2][0 if lang() == "pt" else 1]
        status = t("water.pressure_low") if r["pressure"] < ws.P_MIN - 1e-9 else \
            t("water.pressure_high") if r["pressure"] > ws.P_MAX + 1e-9 else t("water.ok")
        out.append({"guid": r["guid"], "kind": "water_pressure", "name": r["name"], "type": label, "storey": "",
                    "system_name": label, "head_loss_m": r["loss"], "rise_m": r["rise"], "pressure": r["pressure"],
                    "status": status})
    return out


def _free_point(ifc, entry):
    start, end, _z = ifc.segment_params(entry[0])
    return start if entry[1] == 0 else end


def _entry(doc, ends):
    """The free end the water comes in by, of `ends` [(pipe, port index)] — marked, else the lowest, then the first
    made. (Not by the pipes' diameters: «Dimensionar» changes them, and the entry would jump to the other end.)"""
    ifc = doc.ifc
    if not ends:
        return None
    for g, k in ends:
        marked = ifc._params(ifc.by_guid(g)).get(ENTRY)
        if marked in ("start", "end") and k == (0 if marked == "start" else 1):
            return g, k

    def rank(end):
        g, k = end
        return (round(float(_free_point(ifc, end)[2]), 3), ifc.by_guid(g).id(), k)
    return min(ends, key=rank)


def rows(doc):
    """(0.617) «Águas: dimensionamento» — a line a pipe that feeds fixtures, by network from its entry outwards: dicts
    with "guid", "kind" "water", "name", "system_name", "fixtures_n", "qa", "qc" (l/s), "dn" («Ø20»), "velocity"
    (m/s), "head_loss" (m/m), "status" («OK», «lento», «rápido»)."""
    from ..i18n import lang, t
    from ..ifc.systems import SYSTEMS as names
    out = []
    for net in networks(doc):
        label = names[net["system"]][2][0 if lang() == "pt" else 1]
        for guid, r in net["pipes"].items():
            if r["qc"] <= 0:
                continue
            obj = doc.get(guid)
            if r["ok"] is None:
                status = "—"
            elif r["ok"]:
                status = t("water.ok")
            else:
                status = t("water.slow") if r["v"] < ws.V_MIN else t("water.fast")
            out.append({"guid": guid, "kind": "water", "name": obj.name if obj is not None else "", "type": label,
                        "storey": "", "system_name": label, "fixtures_n": len(r["fixtures"]), "qa": r["qa"],
                        "qc": r["qc"], "dn": "Ø{:.0f}".format(r["outer"] * 1000.0) if r["outer"] else "—",
                        "velocity": r["v"], "head_loss": r["j"], "status": status})
    return out


def of_pipe(doc, guid):
    """A pipe's row (see _network) and its network, or (None, None)."""
    for net in networks(doc):
        if guid in net["pipes"]:
            return net["pipes"][guid], net
    return None, None
