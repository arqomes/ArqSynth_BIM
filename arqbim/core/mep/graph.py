"""(0.722) The installations as one graph (docs/ARQSYNTH_AUTOMEP.md §6): nodes — pipes, ducts, their fittings, the
equipment they serve — joined port to port. A network is what is joined without going through a piece of equipment: the
cold water into a heater is one network, the hot water out of it another.

`check` says what is wrong with them. It reads joints, systems and heights; it works out no flow and no diameter
(model/water_calc.py and model/drain_calc.py do), and a network with nothing wrong here is joined, not sized.

Which systems are drains, and which may run into one another, is given by the caller (ifc/systems.SYSTEMS,
ifc/branches.NETWORKS): the program has one table of each."""

import math
from dataclasses import dataclass, field

import numpy as np

ERROR, WARNING, NOTE = "error", "warning", "note"
LEVELS = (ERROR, WARNING, NOTE)
# what can be found, in the order it is told
CODES = ("mixed_potable", "mixed_cold_hot", "mixed", "wrong_port", "apart", "rising", "ring_drain", "overlap", "touching",
         "not_joined", "no_discharge", "no_entry", "orphan", "no_slope", "open_ends", "ring_water", "no_system")
POTABLE = ("cold", "hot")
UNFIT = ("reuse",)          # (0.743) water under pressure that is not for drinking
GAP = 0.010                 # m: two free ends this near are meant to be joined; two joined ones farther are apart
RISE = 0.002                # m: a drain higher than this at its lower end rises (less: rounding)
FLAT = 0.001                # a drain falling less than this (1 mm a metre) has no slope
LEVEL_LEAST = 0.30          # m: a level piece shorter than this is not said to have no slope
UPRIGHT = 5.0               # rise over run: steeper, a segment is upright (a stack)
OVERLAP = 0.05              # m: two pipes one over the other for less than this only meet
PARALLEL = 0.9995           # the cosine of the turn under which two segments run the same way


@dataclass
class Port:
    at: tuple                           # (x, y, z) m
    system: str = None                  # the system it is for (ifc/systems.SYSTEMS' key), None: not said
    flow: str = ""                      # "in" | "out" | "" — of the element | (0.743) "fill": it takes a drain's water and, full, lets the rest go on
    to: tuple = None                    # (node id, its port's index) it is joined to
    what: str = None                    # "air" | "condensate": what it is for, when no system of the program is it
    apart: float = 0.0                  # m from the end it is joined to (0.728: one of the two moved away), 0: together


@dataclass
class Node:
    id: str
    kind: str                           # "segment" | "fitting" | "equipment"
    medium: str = "pipe"                # "pipe" | "duct"
    system: str = None
    ports: list = field(default_factory=list)
    radius: float = 0.0                 # m: a segment's, half its smallest side


@dataclass
class Network:
    members: list                       # segment and fitting ids
    medium: str = "pipe"
    systems: list = field(default_factory=list)         # the systems of its members, the most used first
    equipment: list = field(default_factory=list)       # [(equipment id, its port's index, the member it is on)]
    free: list = field(default_factory=list)            # [(member id, port index)] joined to nothing
    ring: bool = False
    length: float = 0.0                 # m of pipe or duct

    @property
    def system(self):
        return self.systems[0] if self.systems else None


@dataclass
class Finding:
    code: str
    level: str
    elements: tuple
    data: dict = field(default_factory=dict)
    at: tuple = None


def _z(port):
    return float(port.at[2])


def networks(nodes):
    """The networks of `nodes` ({id: Node}), in the nodes' order."""
    out, seen = [], set()
    for start, node in nodes.items():
        if node.kind == "equipment" or start in seen:
            continue
        members, stack, links = [], [start], 0
        seen.add(start)
        net = Network(members, node.medium)
        while stack:
            g = stack.pop()
            members.append(g)
            here = nodes[g]
            if here.kind == "segment" and len(here.ports) == 2:
                net.length += math.dist(here.ports[0].at, here.ports[1].at)
            for k, port in enumerate(here.ports):
                other = nodes.get(port.to[0]) if port.to else None
                if other is None:
                    net.free.append((g, k))
                elif other.kind == "equipment":
                    net.equipment.append((other.id, port.to[1], g))
                else:
                    links += 1
                    if other.id not in seen:
                        seen.add(other.id)
                        stack.append(other.id)
        net.ring = links // 2 > len(members) - 1        # (each joint is met from both its sides)
        used = {}
        for g in members:
            if nodes[g].system:
                used[nodes[g].system] = used.get(nodes[g].system, 0) + 1
        net.systems = sorted(used, key=lambda s: (-used[s], s))
        out.append(net)
    return out


def _discharge(nodes, net):
    """Where a drain empties: the member and port joined to equipment that takes it in, else its lowest free end."""
    for guid, k, member in net.equipment:
        if nodes[guid].ports[k].flow == "in":
            return member, next(i for i, p in enumerate(nodes[member].ports) if p.to == (guid, k))
    if not net.free:
        return None
    return min(net.free, key=lambda e: (_z(nodes[e[0]].ports[e[1]]), e))


def fills(nodes, start):
    """(0.743) {the segments between what is filled on a drain's way to its discharge `start` — a tank for rainwater — and the drain}: their water
    goes away from the discharge."""
    came, kids, stack, ends = {start[0]: None}, {}, [start], []
    while stack:
        g, near = stack.pop()
        for k, port in enumerate(nodes[g].ports):
            other = nodes.get(port.to[0]) if port.to and k != near else None
            if other is None:
                continue
            if other.kind == "equipment":
                if other.ports[port.to[1]].flow == "fill":
                    ends.append(g)
                else:
                    kids[g] = kids.get(g, 0) + 1
            elif other.id not in came:
                came[other.id] = g
                kids[g] = kids.get(g, 0) + 1
                stack.append((other.id, port.to[1]))
    out = set()
    for g in ends:
        while g is not None and (not kids.get(g) or g in out or kids[g] == 1 and any(p.to and p.to[0] in out for p in nodes[g].ports)):
            out.add(g)
            g = came[g]
    return {g for g in out if nodes[g].kind == "segment"}


def ways(nodes, start):
    """[(segment id, the index of its port towards `start`)] of a network that is a tree, followed from `start` (a member,
    its port's index): (0.726) the way its water goes, from an entry, or against it, from a discharge. (0.743) What only fills a tank on a
    drain's way (fills) has the index of its port towards the tank: its water goes there."""
    away = fills(nodes, start)
    return [(g, 1 - near if g in away else near) for g, near in _ways(nodes, start)]


def _ways(nodes, start):
    out, seen, stack = [], {start[0]}, [start]
    while stack:
        g, near = stack.pop()
        node = nodes[g]
        if node.kind == "segment" and len(node.ports) == 2:
            out.append((g, near))
        for k, port in enumerate(node.ports):
            other = nodes.get(port.to[0]) if port.to and k != near else None
            if other is not None and other.kind != "equipment" and other.id not in seen:
                seen.add(other.id)
                stack.append((other.id, port.to[1]))
    return out


def _falls(nodes, net, start):
    """[(segment id, the height of its end towards the discharge, that of the other, its run in plan)] of a drain that
    is a tree, followed up from its discharge."""
    out = []
    for g, down in ways(nodes, start):
        a, b = nodes[g].ports[down], nodes[g].ports[1 - down]
        out.append((g, _z(a), _z(b), math.dist(a.at[:2], b.at[:2])))
    return out


def _is_vent(nodes, g, k):
    """The free top of an upright pipe: a stack's vent, not an end left open."""
    node = nodes[g]
    if node.kind != "segment" or len(node.ports) != 2:
        return False
    here, other = node.ports[k], node.ports[1 - k]
    rise, run = _z(here) - _z(other), math.dist(here.at[:2], other.at[:2])
    return rise > 0 and rise > UPRIGHT * run


def _check_network(nodes, net, drains, joins):
    out, everything = [], tuple(net.members)
    systems = net.systems
    drained = [s for s in systems if s in drains]
    if any(s in POTABLE for s in systems) and (drained or any(s in UNFIT for s in systems)):
        out.append(Finding("mixed_potable", ERROR, everything, {"systems": systems}))
    elif all(s in systems for s in POTABLE):
        out.append(Finding("mixed_cold_hot", ERROR, everything, {"systems": systems}))
    elif any(b not in joins.get(a, (a,)) for a in systems for b in systems if a != b):
        out.append(Finding("mixed", ERROR, everything, {"systems": systems}))
    if not systems:
        out.append(Finding("no_system", NOTE, everything, {"n": len(net.members), "medium": net.medium}))
        return out
    for guid, k, member in net.equipment:
        asked = nodes[guid].ports[k].system
        has = nodes[member].system or net.system
        if asked and asked != has and has not in joins.get(asked, (asked,)):
            out.append(Finding("wrong_port", ERROR, (guid, member), {"asked": asked, "system": has},
                               nodes[guid].ports[k].at))
    if not net.equipment:
        out.append(Finding("orphan", WARNING, everything, {"systems": systems, "length": net.length}))
    if len(drained) == len(systems):
        out += _check_drain(nodes, net, everything)
    elif net.system in POTABLE and not drained:
        fed = any(nodes[g].ports[k].flow == "out" for g, k, _m in net.equipment)
        if net.ring:
            out.append(Finding("ring_water", NOTE, everything, {"systems": systems}))
        if not net.free and not fed:
            out.append(Finding("no_entry", WARNING, everything, {"systems": systems}))
        loose = len(net.free) - (0 if fed else 1)
        if loose > 0:
            out.append(Finding("open_ends", NOTE, tuple(dict.fromkeys(g for g, _k in net.free)),
                               {"systems": systems, "n": loose}))
    return out


def _check_drain(nodes, net, everything):
    out, data = [], {"systems": net.systems}
    if net.ring:
        out.append(Finding("ring_drain", ERROR, everything, data))
    start = _discharge(nodes, net)
    if start is None:
        out.append(Finding("no_discharge", WARNING, everything, data))
        return out
    if not net.ring:
        rising, flat = [], []
        for g, z_down, z_up, run in _falls(nodes, net, start):
            if z_down > z_up + RISE:
                rising.append((g, z_down - z_up))
            elif run > LEVEL_LEAST and z_up - z_down < FLAT * run:
                flat.append(g)
        for g, rise in rising:
            out.append(Finding("rising", ERROR, (g,), dict(data, rise=rise), nodes[g].ports[0].at))
        if flat:
            out.append(Finding("no_slope", WARNING, tuple(flat), dict(data, n=len(flat))))
    open_ends = [(g, k) for g, k in net.free if (g, k) != start and not _is_vent(nodes, g, k)]
    if open_ends:
        out.append(Finding("open_ends", NOTE, tuple(dict.fromkeys(g for g, _k in open_ends)),
                           dict(data, n=len(open_ends))))
    return out


def _agree(a, b, joins):
    return a is None or b is None or a == b or b in joins.get(a, (a,)) or a in joins.get(b, (b,))


def _touching(nodes, joins):
    """Free ends that lie on another free end, or on the middle of a pipe, without being joined to it."""
    free = [(g, k, np.asarray(p.at, float), p.system or n.system) for g, n in nodes.items()
            for k, p in enumerate(n.ports) if not (p.to and p.to[0] in nodes)]
    out, done, cells = [], set(), {}

    def said(a, b, at, system):
        pair = tuple(sorted((a, b)))
        if a != b and pair not in done:
            done.add(pair)
            out.append(Finding("touching", WARNING, (a, b), {"systems": [system] if system else []},
                               tuple(float(x) for x in at)))

    for item in free:
        cell = tuple(int(math.floor(x / GAP)) for x in item[2])
        for near in np.ndindex(3, 3, 3):
            for g, _k, at, system in cells.get(tuple(c + n - 1 for c, n in zip(cell, near)), ()):
                if np.linalg.norm(at - item[2]) <= GAP and nodes[g].medium == nodes[item[0]].medium \
                        and _agree(system, item[3], joins):
                    said(g, item[0], at, system or item[3])
        cells.setdefault(cell, []).append(item)
    segments = [n for n in nodes.values() if n.kind == "segment" and len(n.ports) == 2]
    if not segments or not free:
        return out
    a = np.array([n.ports[0].at for n in segments], float)
    d = np.array([n.ports[1].at for n in segments], float) - a
    long = np.linalg.norm(d, axis=1)
    keep = long > 2 * GAP
    segments, a, d, long = [n for n, ok in zip(segments, keep) if ok], a[keep], d[keep], long[keep]
    if not segments:
        return out
    d /= long[:, None]
    radius = np.array([n.radius for n in segments])
    for g, _k, at, system in free:
        along = np.einsum("ij,ij->i", at - a, d)
        away = np.linalg.norm(at - a - d * along[:, None], axis=1)
        for i in np.flatnonzero((away <= radius + GAP) & (along > radius + GAP) & (along < long - radius - GAP)):
            other = segments[i]
            if other.id != g and other.medium == nodes[g].medium and _agree(system, other.system, joins):
                said(g, other.id, at, system or other.system)
    return out


def _overlaps(nodes):
    """Straight segments of one system running one over the other (made twice)."""
    segments = [n for n in nodes.values() if n.kind == "segment" and len(n.ports) == 2 and n.radius > 0]
    if len(segments) < 2:
        return []
    a = np.array([n.ports[0].at for n in segments], float)
    b = np.array([n.ports[1].at for n in segments], float)
    r = np.array([n.radius for n in segments])
    d = b - a
    long = np.linalg.norm(d, axis=1)
    d = d / np.where(long > 1e-9, long, 1.0)[:, None]
    lo, hi = np.minimum(a, b) - r[:, None], np.maximum(a, b) + r[:, None]
    out = []
    for i, n in enumerate(segments[:-1]):
        rest = slice(i + 1, None)
        near = np.all(lo[rest] < hi[i], axis=1) & np.all(hi[rest] > lo[i], axis=1) \
            & (np.abs(d[rest] @ d[i]) > PARALLEL) & (long[rest] > OVERLAP)
        for j in np.flatnonzero(near) + i + 1:
            m = segments[j]
            if m.system != n.system or m.medium != n.medium or long[i] <= OVERLAP:
                continue
            s0, s1 = sorted((float((a[j] - a[i]) @ d[i]), float((b[j] - a[i]) @ d[i])))
            shared = min(s1, long[i]) - max(s0, 0.0)
            away = float(np.linalg.norm(a[j] - a[i] - d[i] * ((a[j] - a[i]) @ d[i])))
            if shared > OVERLAP and away < 0.5 * (r[i] + r[j]):
                middle = a[i] + d[i] * (max(s0, 0.0) + shared / 2)
                out.append(Finding("overlap", ERROR, (n.id, m.id),
                                   {"systems": [n.system] if n.system else [], "length": shared},
                                   tuple(float(x) for x in middle)))
    return out


def _apart(nodes):
    """(0.728) The joints whose two ends are no longer in one place: what was moved, and left its pipes where they were.
    One finding for each piece of equipment, one for each joint between pipes; the ports are told how far (Port.apart)."""
    moved, out = {}, []
    for g, node in nodes.items():
        for k, port in enumerate(node.ports):
            other = nodes.get(port.to[0]) if port.to else None
            gap = math.dist(port.at, other.ports[port.to[1]].at) if other is not None else 0.0
            port.apart = gap if gap > GAP else 0.0
            if not port.apart:
                continue
            if node.kind == "equipment":
                moved.setdefault(g, []).append(port)
            elif other.kind != "equipment" and (g, k) < tuple(port.to):
                out.append(Finding("apart", ERROR, (g, other.id), {"systems": [node.system] if node.system else [], "gap": gap},
                                   tuple(float(x) for x in port.at)))
    for g, ports in moved.items():
        out.append(Finding("apart", ERROR, tuple(dict.fromkeys([g] + [p.to[0] for p in ports])), {
            "systems": list(dict.fromkeys(p.system or p.what for p in ports if p.system or p.what)),
            "gap": max(p.apart for p in ports), "equipment": g}, tuple(float(x) for x in ports[0].at)))
    return out


def check(nodes, drains=("sewage", "waste", "rain"), joins=None):
    """(the networks, [Finding] — errors first): `nodes` {id: Node}; `drains`: the systems that fall; `joins`: {system:
    the systems one of it may run into}."""
    joins = joins or {}
    nets = networks(nodes)
    found = []
    for net in nets:
        found += _check_network(nodes, net, drains, joins)
    for node in nodes.values():                         # the equipment with connections joined to nothing
        if node.kind == "equipment":
            loose = [p for p in node.ports if not (p.to and p.to[0] in nodes)]
            if loose:
                found.append(Finding("not_joined", WARNING, (node.id,),
                                     {"systems": list(dict.fromkeys(p.system or p.what for p in loose))}, loose[0].at))
    found += _apart(nodes) + _touching(nodes, joins) + _overlaps(nodes)
    return nets, sorted(found, key=lambda f: (LEVELS.index(f.level), CODES.index(f.code)))
