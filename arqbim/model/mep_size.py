"""(0.724) AutoMEP's sizing on a project (docs/ARQSYNTH_AUTOMEP.md, step 3): every water and drainage network sized at
once and told how far along it is (core/mep/states.py).

It works nothing out of its own: the water is model/water_calc.py's, the drains model/drain_calc.py's, the heaters
model/hot_water.py's, the gutters model/rain_calc.py's — what the buttons «Dimensionar águas» and «Dimensionar esgotos»
use, so that they and this never say different things. What it adds: the pipes it leaves alone (a locked network's; the
architect's own, unless he says so), and what is missing for a result to stand."""

from dataclasses import dataclass, field

from ..core.mep import graph as gr
from ..core.mep import plumbing as pl
from ..core.mep import states as st
from . import bim, drain_calc, hot_water, mep, rain_calc, water_calc
from . import mep_water as mw

WHAT = mw.WHAT
LOCKED, OWN = "locked", "own"               # why a pipe is left as it is
MENDED = ("thin", "narrows", "full")        # a drain's faults (drain_calc.BAD) that its sizing mends, when it can


@dataclass
class Net:
    """One network, as it is now."""
    system: str
    pipes: list = field(default_factory=list)       # guids
    fixtures: list = field(default_factory=list)
    geometry: str = st.MODELLED
    joints: str = st.CHECKED
    calc: str = st.NONE
    locked: bool = False
    own: int = 0                                    # how many of its pipes are the architect's
    why: str = ""                                   # "no_entry" | "no_outlet" | "ring" | "apart"
    changes: int = 0                                # pipes the calculation would give another diameter
    errors: int = 0                                 # of its joints
    warnings: int = 0
    problems: list = field(default_factory=list)    # [(code, [guids])]
    missing: list = field(default_factory=list)     # codes
    notes: list = field(default_factory=list)       # [(code, [guids])]: worth knowing, wrong in nothing
    numbers: dict = field(default_factory=dict)     # length_m, dn_min, dn_max, v_max, fill_max, needed_kpa, least_kpa…


# ---------------------------------------------------------------- what stays as it is

def held(doc, own=False):
    """{pipe: LOCKED | OWN} the pipes the sizing leaves: every one of a network the architect locked and — but for `own`
    — those he drew himself, whatever network they are in."""
    out, read, ifc = {}, mep.graph(doc), doc.ifc
    for net in read.networks:
        if net.medium != "pipe":
            continue
        locked = any(ifc._params(ifc.by_guid(g)).get(mw.LOCK) for g in net.members)
        for g in net.members:
            if read.nodes[g].kind != "segment":
                continue
            if locked:
                out[g] = LOCKED
            elif not own and mw.stamp_of(ifc, ifc.by_guid(g)) is None:
                out[g] = OWN
    return out


@dataclass
class Plan:
    pipes: dict = field(default_factory=dict)       # {pipe: the spec it would have}
    heaters: dict = field(default_factory=dict)     # {water heater: the capacity it would have}
    left: dict = field(default_factory=dict)        # {pipe: LOCKED | OWN}: would have changed, and is left

    @property
    def idle(self):
        return not self.pipes and not self.heaters


def plan(doc, what="all", own=False, heaters=False):
    """What the sizing would change. what: "all" | "water" | "drains"; own: the architect's own pipes too; heaters: the
    capacity of the water heaters that are too small for what is asked of them too."""
    keep, out = held(doc, own), Plan()
    if "cold" in WHAT[what]:
        out.pipes.update(bim.water_sizes(doc, keep))
        out.left.update((g, keep[g]) for g in bim.water_sizes(doc) if g in keep)
    if "drains" in WHAT[what]:
        out.pipes.update(bim.drain_sizes(doc, keep))
        out.left.update((g, keep[g]) for g in bim.drain_sizes(doc) if g in keep)
    if heaters and "cold" in WHAT[what]:
        from ..core import hot_water as hw
        from ..core.appliances import HEATERS
        for h in hot_water.heaters(doc):
            if h["status"] == "small":
                best = hw.smallest(HEATERS[h["kind"]][1], h["needed"])
                if abs(best - h["capacity"]) > 1e-9:
                    out.heaters[h["guid"]] = best
    return out


def apply(doc, found):
    """The Plan made: one undo step (none when it changes nothing). A heater's capacity can only follow the hot
    network's flow, which no diameter changes: the order does not matter."""
    mark = doc.undo_mark()
    bim.set_pipe_types(doc, found.pipes)
    for guid, capacity in found.heaters.items():
        bim.set_heater_capacity(doc, guid, capacity)
    doc.join_since(mark)


# ---------------------------------------------------------------- how each network is

def _entry_said(doc, net):
    """Whether somebody said where the water comes into this cold network: its pipe marked, or the side of the plan (a
    network the program laid)."""
    pipe = doc.ifc.by_guid(net["entry"][0])
    if doc.ifc._params(pipe).get(water_calc.ENTRY):
        return True
    return bool(mep.settings(doc)["water_side"]) and mw.stamp_of(doc.ifc, pipe) is not None


def _common(doc, net, system, keep, changes):
    """The Net with what any network has: whose its pipes are, its joints, its lengths and diameters."""
    read = mep.graph(doc)
    out = Net(system, list(net["pipes"]), list(net["fixtures"]), why=net["why"])
    inside = next((n for n in read.networks if out.pipes and out.pipes[0] in n.members), None)
    if inside is None and net.get("entry"):
        inside = next((n for n in read.networks if net["entry"][0] in n.members), None)
    segments = [g for g in (inside.members if inside else out.pipes) if g in read.nodes and read.nodes[g].kind == "segment"]
    out.pipes = out.pipes or segments
    out.own = sum(1 for g in segments if mw.stamp_of(doc.ifc, doc.ifc.by_guid(g)) is None)
    out.geometry = st.geometry(len(segments) - out.own, out.own)
    out.locked = any(keep.get(g) == LOCKED for g in segments)
    members = set(inside.members) if inside else set(segments)
    for f in read.findings:
        if members & set(f.elements):
            out.errors += f.level == gr.ERROR
            out.warnings += f.level == gr.WARNING
            if f.code == "apart":               # (0.728: its lengths, falls and pressures are no longer those worked out)
                out.why = out.why or "apart"
    out.joints = st.joints(out.errors, out.warnings)
    out.changes = sum(1 for g in out.pipes if g in changes)
    sizes = [r["outer"] for r in net["pipes"].values() if r["outer"]]
    out.numbers["length_m"] = inside.length if inside else 0.0
    if sizes:
        out.numbers.update(dn_min=1000.0 * min(sizes), dn_max=1000.0 * max(sizes))
    if not out.changes:
        _add(out.problems, "tight_bend", _tight_bends(doc, read, members))
    return out


def _tight_bends(doc, read, members):
    """The bends thinner than the pipes they join: those pipes were given another diameter and there is no room between
    the bend and the next piece for one of theirs (ifc/services.refit_fitting)."""
    out = []
    for g in members:
        node = read.nodes.get(g)
        if node is None or node.kind != "fitting" or len(node.ports) != 2:
            continue
        beside = [read.nodes[p.to[0]] for p in node.ports if p.to and p.to[0] in read.nodes]
        widths = [2000.0 * n.radius for n in beside if n.kind == "segment"]
        if len(widths) != 2 or abs(widths[0] - widths[1]) > 0.5:
            continue                                # (a reducer)
        mine = doc.ifc.round_size(doc.ifc.by_guid(g))
        if mine and mine < widths[0] - 0.5:
            out.append(g)
    return out


def _add(rows, code, guids):
    if guids:
        rows.append((code, list(guids)))


def _water(doc, net, keep, changes, reached, supply):
    out = _common(doc, net, net["system"], keep, changes)
    if out.why:
        return out
    from ..core import water_supply as ws
    fed = {g: r for g, r in net["pipes"].items() if r["qa"] > 0 and r["v"] is not None}
    if fed:
        out.numbers["v_max"] = max(r["v"] for r in fed.values())
    if not out.changes:                         # (before it is sized, what is wrong is that it is not sized)
        _add(out.problems, "fast", [g for g, r in fed.items() if r["v"] > ws.V_MAX + 1e-9])
        _add(out.notes, "slow", [g for g, r in fed.items() if r["v"] < ws.V_MIN - 1e-9])
    if net["system"] == "hot":
        if not net["source"]:
            out.missing.append("heater")
    elif not _entry_said(doc, net):
        out.missing.append("entry")
    mine = [r for r in reached if r["system"] == net["system"] and r["guid"] in net["fixtures"]]
    if mine:                                    # (with 0 kPa at the entry: what is lost and climbed to each)
        worst = mine[0]
        out.numbers.update(worst=worst["guid"], loss_m=worst["loss"], rise_m=worst["rise"],
                           needed_kpa=ws.P_MIN - worst["pressure"])
    if supply is None:
        out.missing.append("pressure")
    elif mine:
        out.numbers["least_kpa"] = supply + mine[0]["pressure"]
        if not out.changes:
            _add(out.problems, "low", [r["guid"] for r in mine if supply + r["pressure"] < ws.P_MIN - 1e-6])
            _add(out.problems, "high", [r["guid"] for r in mine if supply + r["pressure"] > ws.P_MAX + 1e-6])
    return out


def _drains(doc, net, keep, changes):
    out = _common(doc, net, net["system"], keep, changes)
    if out.why:
        return out
    fills = [r["qc"] / r["capacity"] for r in net["pipes"].values() if r["capacity"] and r["qa"] > 0]
    if fills:
        out.numbers["fill_max"] = 100.0 * max(fills)
    out.numbers["stacks"] = len({r["stack"] for r in net["pipes"].values() if r["stack"]})
    for code in drain_calc.BAD:
        guids = [g for g, r in net["pipes"].items() if r["status"] == code]
        if code in MENDED and out.changes:
            continue                            # (the sizing mends them; the falls it does not)
        _add(out.problems, code, guids)
    if net["pipes"][net["outlet"][0]]["upright"] and out.fixtures:
        out.missing.append("discharge")         # (it ends at a stack's foot: nothing takes the water away)
    return out


@dataclass
class Report:
    nets: list = field(default_factory=list)            # [Net]
    heaters: list = field(default_factory=list)         # hot_water.heaters
    waits: list = field(default_factory=list)           # hot_water.waits that are long
    gutters: list = field(default_factory=list)         # rain_calc.gutters
    rain: tuple = (0.0, "assumed")                      # (mm/h, whose it is)
    supply: float = None                                # kPa at the entry, or None: nobody said


def report(doc, what="all", own=False):
    """How every network is now. own: the architect's own pipes counted as to be sized too."""
    keep = held(doc, own)
    out = Report(supply=mep.pressure_of(doc))
    if "cold" in WHAT[what]:
        changes = set(bim.water_sizes(doc, keep))
        reached = water_calc.pressures(doc, 0.0)
        out.nets += [_water(doc, net, keep, changes, reached, out.supply) for net in water_calc.networks(doc)]
        out.heaters, out.waits = hot_water.heaters(doc), [w for w in hot_water.waits(doc) if w["status"] == "long"]
    if "drains" in WHAT[what]:
        changes = set(bim.drain_sizes(doc, keep))
        out.nets += [_drains(doc, net, keep, changes) for net in drain_calc.networks(doc)]
        out.gutters, out.rain = rain_calc.gutters(doc), rain_calc.intensity_of(doc)
    for net in out.nets:
        net.calc = st.calculation(net.why, net.changes, net.problems, net.missing)
    order = {s: k for k, s in enumerate(("cold", "hot") + pl.DRAINS)}
    out.nets.sort(key=lambda n: (order.get(n.system, len(order)), -len(n.fixtures), -n.numbers.get("length_m", 0.0)))
    return out


def gutter_faults(gutters):
    """[(code, [gutters])]: too small for their water, their run short of downpipes."""
    out = []
    _add(out, "small_gutter", [g["guid"] for g in gutters if g["flow"] > g["capacity"] + 1e-9])
    _add(out, "few_pipes", [g["guid"] for g in gutters if g["run_flow"] > 1e-9 and g["run_downpipes"] < g["run_needed"]])
    return out
