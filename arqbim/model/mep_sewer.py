"""(0.731) AutoMEP's chambers on the buried drains of a project (docs/ARQSYNTH_AUTOMEP.md §7-H; the request's §19 and §22): where
the regulation asks for one (core/mep/sewer.py: where they turn, where they meet, where they leave, every 15 m), read from the
pipes as they are — the ones the program laid or the architect's own.

A chamber is an appliance of the program like any other (core/appliances.CHAMBER: IfcDistributionChamberElement, INSPECTIONCHAMBER),
put by hand or by `apply`. It stands over its pipes, which go through it: it is joined to none. What the program put is marked
(ArqSynth_Parametros.AutoMEPCaixa) and is put again when the pipes change; what the architect put, moved, changed or locked stays."""

import json
import math
from dataclasses import dataclass, field

import numpy as np

from ..core.appliances import CHAMBER
from ..core.mep import sewer as sw
from ..core.mep import vents
from ..i18n import lang, t
from ..ifc.sanitary import fixture_frame
from . import drain_calc as dc
from . import mep
from . import mep_water as mw
from .kept import Kept
from .water_calc import _fixture_kind

STAMP = "AutoMEPCaixa"              # a chamber's: that the program put it: {"at": [x, y, z], "angle", "side", "deep", "last"}
LAST = ("end", "out")               # Chamber.last, sw.Spot.kind: where the drains leave
MOVED = 0.02                        # m: farther than this from where it was put, it was moved by hand
BURIED = 0.40                       # m under the lowest floor: a pipe laid to a fall lower than this is in the ground
STRAIGHT = math.radians(5.0)        # two pipes that meet with less than this between them go straight on
HELD = 0.10                         # m: how finely a pipe is looked at for the chambers it goes through
_KEPT, _SITE, _CHECKED = Kept(), Kept(), Kept()


# ---------------------------------------------------------------- the chambers there are

@dataclass
class Chamber:
    guid: str
    name: str
    at: tuple                           # its middle in plan
    angle: float                        # degrees
    top: float                          # z of its cover
    side: float                         # m inside
    deep: float
    state: str = "own"                  # "free" (the program's, as it was put) | "by_hand" | "locked" | "own"
    last: str = ""                      # "end": the one the pipe to the public network leaves from | "out": the last, with no such pipe

    def holds(self, points):
        return sw.holds(self.side, self.deep, self.at, math.radians(self.angle), points)


def _stamp(ifc, e):
    try:
        found = json.loads(ifc._params(e).get(STAMP) or "null")
    except (TypeError, ValueError):
        return None
    return found if isinstance(found, dict) else None


def chambers(doc):
    """[Chamber] of the project, by name."""
    ifc, out = doc.ifc, []
    for e in ifc.file.by_type("IfcDistributionChamberElement"):
        params = ifc._params(e)
        if params.get("Aparelho") != CHAMBER or doc.get(e.GlobalId) is None:
            continue
        p = ifc.appliance_params(e.GlobalId)
        side, deep = p["supply"]["side"], p["supply"]["deep"]
        middle = np.asarray(p["back"], float) + fixture_frame(p["back"], p["angle"])[:3, 1] * sw.outer(side, deep) / 2
        one = Chamber(e.GlobalId, e.Name or "", tuple(map(float, middle[:2])), p["angle"], float(middle[2]), side, deep)
        was = _stamp(ifc, e)
        if params.get(mw.LOCK):
            one.state = "locked"
        elif was is not None:
            one.last = str(was.get("last") or "")
            same = math.dist(was["at"], (*one.at, one.top)) < MOVED and abs(was["angle"] - one.angle) < 0.1 \
                and abs(was["side"] - side) < 1e-6 and abs(was["deep"] - deep) < 1e-6
            one.state = "free" if same else "by_hand"
        out.append(one)
    return sorted(out, key=lambda c: (c.name, c.guid))


# ---------------------------------------------------------------- the buried pipes there are

@dataclass
class Buried:
    """The buried pipes of one network of drains."""
    lines: sw.Lines
    net: dict                           # model/drain_calc's
    ours: bool = False                  # the program laid them, all or some
    locked: bool = False
    link: str = None                    # the pipe that goes on to the public network, if there is one


def _read(doc):
    """The building as the drains' layout reads it (mep_water.Read), kept until the project changes."""
    kept = _SITE.get(doc)
    return kept if kept is not Kept.MISS else _SITE.put(doc, mw.read(doc, "drains"))


def _site(doc):
    """(the sw.Site of the project, its axis in radians, z of its lowest storey), or None: nothing to stand on."""
    there = _read(doc)
    return (mw.site_of(there), there.angle, there.levels[0].z) if there.levels else None


def _meet(ends):
    """The point where these pipes' axes meet: ends [(its end there, its far end, whether it is upright)]."""
    upright = next((a for a, _b, up in ends if up), None)
    if upright is not None:
        return float(upright[0]), float(upright[1])
    for k, (a, b, _up) in enumerate(ends):
        for c, d, _up in ends[k + 1:]:
            u, v = np.subtract(b, a)[:2], np.subtract(d, c)[:2]
            cross = float(u[0] * v[1] - u[1] * v[0])
            if abs(cross) > math.sin(STRAIGHT) * math.hypot(*u) * math.hypot(*v):
                w = np.subtract(c, a)[:2]
                s = float(w[0] * v[1] - w[1] * v[0]) / cross
                return float(a[0] + u[0] * s), float(a[1] + u[1] * s)
    middle = np.mean([a[:2] for a, _b, _up in ends], axis=0)
    return float(middle[0]), float(middle[1])


def _bent(ends):
    (a, b, _u), (c, d, _v) = ends
    u, v = np.subtract(b, a)[:2], np.subtract(d, c)[:2]
    cos = float(np.dot(u, v)) / max(math.hypot(*u) * math.hypot(*v), 1e-9)
    return math.acos(max(-1.0, min(1.0, -cos))) > STRAIGHT


def _lines(doc, net, floor):
    """The sw.Lines of a network's buried pipes — each place told by the fittings there, each pipe by its GlobalId — and the pipe
    that goes on to the public network."""
    ifc, rows, parent = doc.ifc, net["pipes"], net["parent"]
    ends, link = {}, None
    for g, row in rows.items():
        a, b, _z = ifc.segment_params(g)
        ends[g] = (np.asarray(a, float), np.asarray(b, float))
        if row["role"] == "link":
            link = g
    buried = [g for g in net["order"] if g in rows and not rows[g]["upright"] and rows[g]["role"] != "link"
              and max(ends[g][0][2], ends[g][1][2]) < floor - BURIED]
    under = set(buried)
    children = {}
    for g, p in parent.items():
        children.setdefault(p, []).append(g)

    def place(g, way):
        """The fittings one after another from a pipe's end, down or up, and the pipes round them: (its key, [pipe])."""
        first = [parent.get(g)] if way == "down" else children.get(g, [])
        first = [f for f in first if f is not None]
        if not first:
            return ("open", g, way), [g]
        if all(f in rows for f in first):               # (a pipe straight on to another)
            other = first[0]
            return ("joint", *((g, other) if way == "down" else (other, g))), [g, other]
        fittings, todo, pipes = set(), [f for f in first if f not in rows], []
        while todo:
            f = todo.pop()
            if f in fittings:
                continue
            fittings.add(f)
            for n in children.get(f, []) + [parent.get(f)]:
                if n is None:
                    continue
                if n in rows:
                    pipes.append(n)
                else:
                    todo.append(n)
        return min(fittings), pipes
    out, index = sw.Lines(), {}

    def node(key, pipes, g):
        if key in index:
            return index[key]
        about = []
        for p in sorted(set(pipes), key=lambda p: (p != g, p)):
            a, b = ends[p]
            near = ends[g][0] if key[0] == "open" and len(pipes) == 1 else None
            if near is None:
                other = [q for r in pipes if r != p for q in ends[r]]
                near = min((a, b), key=lambda q: min((float(np.linalg.norm(q - o)) for o in other), default=0.0))
            about.append((near, b if near is a else a, rows[p]["upright"]))
        if key[0] == "open":                            # (its lower end when the water leaves by it, the higher one else)
            a, b = sorted(ends[g], key=lambda q: q[2])
            at, kind = (a, "end") if key[2] == "down" else (b, "foot")
            index[key] = len(out.nodes)
            out.nodes.append(sw.Node(tuple(map(float, at)), kind, None))
            return index[key]
        flat = [e for e, p in zip(about, sorted(set(pipes), key=lambda p: (p != g, p))) if not e[2]]
        low = min(float(e[0][2]) for e in flat) if flat else 0.0
        kind = "end" if link is not None and link in pipes else "foot" if len(flat) < len(about) else \
            "join" if len(flat) > 2 or any(p not in under for p in pipes) else "turn" if len(flat) == 2 and _bent(flat) else "through"
        index[key] = len(out.nodes)
        out.nodes.append(sw.Node((*_meet(about), low), kind, key))
        return index[key]
    for g in buried:
        up, down = place(g, "up"), place(g, "down")
        i, j = node(*up, g), node(*down, g)
        if i != j:
            out.pipes.append((i, j, g))
    return out, link


def buried(doc):
    """[Buried] of every network of drains with pipes in the ground."""
    kept = _KEPT.get(doc)
    if kept is not Kept.MISS:
        return kept
    site, out, ifc = _site(doc), [], doc.ifc
    if site is None:
        return _KEPT.put(doc, out)
    for net in dc.networks(doc):
        if net["why"]:
            continue
        lines, link = _lines(doc, net, site[2])
        if not lines.pipes:
            continue
        elements = [ifc.by_guid(g) for g in net["pipes"]]
        out.append(Buried(lines, net, any(mw.stamp_of(ifc, e) is not None for e in elements),
                          any(ifc._params(e).get(mw.LOCK) for e in elements), link))
    return _KEPT.put(doc, out)


# ---------------------------------------------------------------- the chambers there are to be

@dataclass
class Plan:
    new: list = field(default_factory=list)             # [sw.Spot]
    gone: list = field(default_factory=list)            # GlobalIds
    stay: list = field(default_factory=list)            # …of those of the program's that are as they should
    theirs: int = 0                                     # chambers of the architect's that are where one is wanted
    faults: list = field(default_factory=list)          # [sw.Fault]
    angle: float = 0.0                                  # radians
    storey: str = None

    @property
    def idle(self):
        return not self.new and not self.gone


def wanted(doc, one, fixed=()):
    """([sw.Spot], [sw.Fault]) of a Buried, as if there were no chambers but these."""
    site, angle, _floor = _site(doc)
    found, faults = sw.spots(one.lines, angle, site, [c.holds for c in fixed])
    for spot in found:
        if spot.kind == "end" and one.link is None:
            spot.kind = "out"
    return found, faults


def laid(found):
    """wanted's, of the buried pipes of a layout (mep_water.Plan) not made yet."""
    runs, index = [], {}
    for k, run in enumerate(found.layout.runs):
        if run.kind == "collector":
            index[k] = len(runs)
            runs.append((run.points, run.into))
    if not runs:
        return [], []
    return sw.spots(sw.lines_of([(points, index.get(into)) for points, into in runs]), found.read.angle, mw.site_of(found.read))


def plan(doc, own=False):
    """What putting the chambers would do now. own: on the pipes the architect laid too."""
    out, site = Plan(), _site(doc)
    there = chambers(doc)
    free, fixed = [c for c in there if c.state == "free"], [c for c in there if c.state != "free"]
    if site is None:
        out.gone = [c.guid for c in free]
        return out
    out.angle = site[1]
    levels = sorted((float(z), g) for g, _n, z in doc.ifc.storeys())
    out.storey = next((g for z, g in levels if abs(z - site[2]) < 1e-6), levels[0][1] if levels else None)
    spots = []
    for one in buried(doc):
        found, faults = wanted(doc, one, fixed)
        if one.locked:                                  # (its chambers stay with it)
            points = [n.at for n in one.lines.nodes]
            held = [c for c in free if any(c.holds([p]) for p in points)]
            out.stay += [c.guid for c in held]
            free = [c for c in free if c not in held]
            continue
        if not one.ours and not own:                    # (his: those the program put there when he asked stay while they fit)
            fits = [c for c in free if any(_same(c, s, out.angle) for s in found)]
            out.stay += [c.guid for c in fits]
            free = [c for c in free if c not in fits]
            continue
        out.faults += faults
        for spot in found:
            points = [one.lines.nodes[i].at for i in spot.nodes] or [spot.at]
            left = [p for p in points if not any(c.holds([p]) for c in fixed)]
            if len(left) < len(points):
                out.theirs += 1
                if not left:
                    continue
                spot = sw.around(left, out.angle, site[0], spot.kind, spot.sealed)
            spots.append(spot)
    for spot in spots:
        same = next((c for c in free if _same(c, spot, out.angle)), None)
        if same is None:
            out.new.append(spot)
        else:
            free.remove(same)
            out.stay.append(same.guid)
    out.gone = [c.guid for c in free]
    return out


def _same(chamber, spot, angle):
    turn = (chamber.angle - math.degrees(angle) + 45.0) % 90.0 - 45.0
    return math.dist(chamber.at, spot.at) < MOVED and abs(chamber.top - spot.top) < MOVED and abs(turn) < 0.1 \
        and abs(chamber.side - spot.side) < 1e-6 and abs(chamber.deep - spot.deep) < 1e-6 \
        and chamber.last == (spot.kind if spot.kind in LAST else "")


def apply(doc, found, label):
    """A Plan made in one undo step (nothing to do: none). ([made], [removed])."""
    from .document import IfcCommand
    if found.idle:
        return [], []
    language, made = lang(), []
    names = {c.name for c in chambers(doc) if c.guid not in found.gone}
    cmd = IfcCommand(label, None, changed=[], plan=False)

    def action(ifc):
        if found.gone:
            ifc.remove(list(found.gone))
        n = 0
        for spot in found.new:
            if spot.kind in LAST and t("mep.out.last." + spot.kind) not in names:
                name = t("mep.out.last." + spot.kind)
            else:
                n += 1
                while "{} {}".format(t("appliance." + CHAMBER), n) in names:
                    n += 1
                name = "{} {}".format(t("appliance." + CHAMBER), n)
            names.add(name)
            degrees = math.degrees(found.angle)
            way = fixture_frame((0.0, 0.0, 0.0), degrees)[:2, 1]
            back = (*(np.asarray(spot.at, float) - way * sw.outer(spot.side, spot.deep) / 2), spot.top)
            e = ifc.add_appliance(np.asarray(back, float), degrees, CHAMBER, name, language, found.storey,
                                  {"side": spot.side, "deep": spot.deep, "sealed": spot.sealed})
            ifc._set_params(e, {STAMP: json.dumps(dict(
                {"at": [round(float(v), 4) for v in (*spot.at, spot.top)], "angle": degrees, "side": spot.side, "deep": spot.deep},
                **({"last": spot.kind} if spot.kind in LAST else {})), sort_keys=True)})
            made.append(e.GlobalId)
    cmd.action = action
    doc.execute(cmd)
    return made, list(found.gone)


def follow(doc, label, own=False):
    """The program's chambers put where the pipes there are now ask for them. (the Plan, [made], [removed])."""
    found = plan(doc, own)
    return (found, *apply(doc, found, label))


def set_locked(doc, guids, on, label):
    """These chambers, of those the program put, locked as they are or unlocked. (how many changed, how many are its)."""
    from .document import IfcCommand
    mine = [c for c in chambers(doc) if c.guid in set(guids) and _stamp(doc.ifc, doc.ifc.by_guid(c.guid)) is not None]
    change = [c.guid for c in mine if (c.state == "locked") != bool(on)]
    if change:
        def action(ifc):
            for g in change:
                ifc._set_params(ifc.by_guid(g), {mw.LOCK: "1" if on else ""})
        doc.execute(IfcCommand(label, action, touched=change, plan=False))
    return len(change), len(mine)


def set_data(doc, guid, values, label):
    """A chamber given another side, depth or cover, its middle where it was. One undo step; nothing new: none."""
    from .document import IfcCommand
    ifc = doc.ifc
    p = ifc.appliance_params(guid)
    was = p["supply"]
    after = dict(was, **values)
    if after == was:
        return False
    way = fixture_frame(p["back"], p["angle"])[:3, 1]
    back = np.asarray(p["back"], float) + way * (sw.outer(was["side"], was["deep"]) - sw.outer(after["side"], after["deep"])) / 2
    doc.execute(IfcCommand(label, lambda ifc_: ifc_.set_supply(guid, values, back), touched=[guid], plan=False))
    return True


def clear(doc, label, everything=False):
    """The chambers the program put taken away, once its pipes went: those on a network that stays (locked, drawn on by hand) stay
    with it, and the locked and the changed too (everything: they go, but never the architect's)."""
    held = [] if everything else [n.at for one in buried(doc) if one.ours for n in one.lines.nodes]
    gone = [c.guid for c in chambers(doc) if (c.state == "free" or everything and _stamp(doc.ifc, doc.ifc.by_guid(c.guid)) is not None)
            and not any(c.holds([p]) for p in held)]
    if gone:
        from .document import IfcCommand
        doc.execute(IfcCommand(label, lambda ifc: ifc.remove(list(gone))))
    return gone


# ---------------------------------------------------------------- what the drains have, and lack, beside their diameters

@dataclass
class Top:
    """A stack and the air it has."""
    stack: str                          # its foot's pipe
    at: tuple                           # (x, y)
    foot: float
    flow: float                         # l/min
    storeys: int                        # it takes water from
    open_z: float = None                # z it is open to the air at; None: it is not
    top: str = None                     # the pipe that is
    asked: float = None                 # z it has to be open at; None: the model has no roof over it
    why: str = "none"                   # sewer.opens_at's
    column: float = None                # mm: the least inner diameter of the ventilation column it has to have


@dataclass
class Checked:
    """A network of drains looked at for its air, its chambers and where it goes."""
    problems: list = field(default_factory=list)        # [(code, [guids])]
    missing: list = field(default_factory=list)         # codes
    notes: list = field(default_factory=list)           # [(code, [guids])]
    tops: list = field(default_factory=list)            # [Top]
    vents: list = field(default_factory=list)           # [Top] (0.739) the open ends of ventilating pipes that are no stack's
    chambers: list = field(default_factory=list)        # [Chamber]
    ends: float = None                  # m under the ground floor where what is drawn of them ends
    depth: float = 0.0                  # m the network they go to is at there, as was said; 0: nobody said
    short: float = 0.0                  # m they miss it by
    cleanouts: int = 0                  # the stacks ask for, not drawn
    chambers_wanted: int = 0            # places on the pipes with none


def _tops(doc, net, there, terrace):
    """([Top] of a network's stacks, [Top] of its other open pipes) — an upright pipe of one fixture's is a stack too, when it rises more than
    a branch may."""
    ifc, rows, parent, out, others = doc.ifc, net["pipes"], net["parent"], [], []
    ends = {g: sorted((tuple(map(float, p)) for p in ifc.segment_params(g)[:2]), key=lambda p: p[2])
            for g, r in rows.items() if r["upright"]}
    groups = []                                         # the pieces one over another, from the foot up
    for g in net["order"]:
        if g in ends and rows[g]["fixtures"]:
            below = _pipe_under(rows, parent, g)
            home = next((h for h in groups if below in h and math.dist(ends[h[0]][0][:2], ends[g][0][:2]) < 0.05), None)
            if home is None:
                groups.append([g])
            else:
                home.append(g)
    leaves = set(rows) - {parent.get(g) for g in parent} - {_pipe_under(rows, parent, g) for g in rows}
    open_ = {}                                          # a stack's first piece -> [(z, the pipe open there)]
    for g in leaves:
        if g not in ends or rows[g]["role"] != "vent":
            continue
        below = _pipe_under(rows, parent, g)
        while below is not None and not (below in ends and rows[below]["fixtures"]):
            below = _pipe_under(rows, parent, below)
        home = next((h for h in groups if below in h), None)
        if home is not None:
            open_.setdefault(home[0], []).append((ends[g][1][2], g))
    levels = [v.z for v in there.levels]
    for pieces in groups:
        low, high = min(ends[g][0][2] for g in pieces), max(ends[g][1][2] for g in pieces)
        first = pieces[0]
        stack = any(rows[g]["role"] == "stack" for g in pieces) or high - low > vents.RISE_MOST
        if not stack and first not in open_:
            continue
        fed = {doc.get(f).storey for f in rows[first]["fixtures"] if doc.get(f) is not None}
        at = tuple(ends[first][0][:2])
        one = Top(first, at, low, rows[first]["qc"], max(len(fed), 1))
        if first in open_:
            one.open_z, one.top = max(open_[first])
            at = tuple(ends[one.top][1][:2])
        storey = max((k for k, z in enumerate(levels) if z <= high + 0.05), default=0)
        asked, one.why = mw.open_at(there, at, storey, terrace)
        one.asked = None if one.why == "none" else asked
        if not stack:
            others.append(one)
            continue
        height = (one.open_z if one.open_z is not None else high) - low
        if vents.needs_column(height, one.flow):
            one.column = vents.column(height, 1000.0 * (rows[first]["inner"] or 0.0))
        out.append(one)
    return out, others


def _pipe_under(rows, parent, g):
    """The next pipe down the way the water goes, its fittings skipped."""
    g = parent.get(g)
    while g is not None and g not in rows:
        g = parent.get(g)
    return g


def _gaps(lines, chambers):
    """[(m, the pipe)] of the ways with no access — a chamber, a stack's foot — longer than the regulation lets them be."""
    nodes, reached, out = lines.nodes, {}, []
    for i in sw._down(len(nodes), lines.pipes):
        here = 0.0 if nodes[i].kind == "foot" or any(c.holds([nodes[i].at]) for c in chambers) else reached.get(i, 0.0)
        for _i, j, g in [p for p in lines.pipes if p[0] == i]:
            a, b = np.array(nodes[i].at), np.array(nodes[j].at)
            length, far, longest = float(np.linalg.norm(b - a)), here, here
            for s in np.arange(HELD, length + HELD, HELD):
                far = 0.0 if any(c.holds([a + (b - a) * min(s, length) / max(length, 1e-9)]) for c in chambers) else far + HELD
                longest = max(longest, far)
            reached[j] = max(reached.get(j, 0.0), far)
            if longest > sw.EVERY + 2 * HELD:
                out.append((longest, g))
    return out


def check(doc, net):
    """The Checked of one of drain_calc.networks'."""
    kept = _CHECKED.get(doc)
    kept = _CHECKED.put(doc, {}) if kept is Kept.MISS else kept
    key = net["outlet"][0] if net["outlet"] else None
    if key not in kept:
        kept[key] = _check(doc, net)
    return kept[key]


def _check(doc, net):
    out, there, rows = Checked(), _read(doc), net["pipes"]
    if net["why"] or not net["fixtures"] or not there.levels:
        return out
    ifc, place = doc.ifc, mep.settings(doc)

    def add(into, code, guids):
        guids = [g for g in dict.fromkeys(guids) if g is not None]
        if guids:
            into.append((code, guids))
    # its air
    out.tops, out.vents = _tops(doc, net, there, place["terrace"] != "no")
    add(out.problems, "no_top", [s.stack for s in out.tops if s.open_z is None])
    add(out.problems, "low_top", [s.top for s in out.tops if s.open_z is not None and s.asked is not None
                                  and s.open_z < s.asked - sw.UNDER])
    add(out.problems, "column", [s.stack for s in out.tops if s.column])
    kinds = {f: _fixture_kind(ifc, f) for f in net["fixtures"]}
    add(out.problems, "wc_soap", [g for g, r in rows.items() if r["role"] == "branch" and any(kinds[f] in vents.WC for f in r["fixtures"])
                                  and any(kinds[f] in vents.SOAPY for f in r["fixtures"])])
    add(out.notes, "long", [r["fixtures"][0] for r in rows.values() if r.get("long")])
    if any(s.asked is None for s in out.tops):
        out.missing.append("roof")
    out.cleanouts = sum(vents.cleanouts(s.storeys) for s in out.tops)
    levels = {g: float(z) for g, _n, z in ifc.storeys()}
    below = [f for f in net["fixtures"] if doc.get(f) is not None
             and levels.get(doc.get(f).storey, 0.0) < there.cover.street - sw.UNDER]
    if below:
        out.missing.append("lift")
    # in the ground
    one = next((b for b in buried(doc) if b.net is net), None)
    if one is None:
        return out
    every = chambers(doc)
    nodes = one.lines.nodes
    about = {i: [] for i in range(len(nodes))}
    for i, j, g in one.lines.pipes:
        about[i].append(g)
        about[j].append(g)
    out.chambers = [c for c in every if any(c.holds([n.at]) for n in nodes) or _on(c, one.lines)]
    found, faults = wanted(doc, one)
    lacking, last = [], []
    for spot in found:
        left = [i for i in spot.nodes if not any(c.holds([nodes[i].at]) for c in out.chambers)]
        if left:
            (last if spot.kind in LAST and any(nodes[i].kind == "end" for i in left) else lacking).append(about[left[0]][0])
    out.chambers_wanted = len(lacking) + len(last)
    add(out.problems, "no_chamber", lacking)
    add(out.problems, "no_last", last)
    add(out.problems, "no_place", [about[f.data["node"]][0] for f in faults if "node" in f.data
                                   and not any(c.holds([nodes[f.data["node"]].at]) for c in out.chambers)])
    add(out.problems, "far_chambers", [g for _m, g in _gaps(one.lines, out.chambers)])
    small = []
    for c in out.chambers:
        low = min((n.at[2] for n in nodes if c.holds([n.at])), default=None)
        if c.side < sw.side_for(c.deep) - 1e-6 or low is not None and low < c.top - c.deep - sw.UNDER:
            small.append(c.guid)
    add(out.problems, "small_chamber", small)
    site = _site(doc)[0]
    add(out.problems, "shut_chamber", [c.guid for c in out.chambers if not site.opens(c.at, c.side, math.radians(c.angle))])
    first = {i: sw.down_to(one.lines, i, lambda p: any(c.holds([p]) for c in out.chambers), HELD) for i, n in enumerate(nodes)
             if n.kind == "foot"}
    feet, far = {s.stack: rows[s.stack]["outer"] or 0.0 for s in out.tops}, []
    for i, n in enumerate(nodes):
        near = min(out.tops, key=lambda s: math.dist(s.at, n.at[:2]), default=None)
        if n.kind != "foot" or near is None or math.dist(near.at, n.at[:2]) >= 0.30 or first[i] is None:
            continue                                    # (none on its way: no_last tells it)
        if first[i] > sw.FAR_FOOT * feet[near.stack] + HELD:
            far.append(near.stack)
    if far:
        add(out.notes, "far_foot", far)
        out.missing.append("far_foot")
    # where it goes
    out.ends, out.depth = there.cover.street - net["outlet"][1], place["sewer_depth"]
    if not place["sewer"]:
        out.missing.append("sewer")
    elif place["sewer"] == "own":
        out.missing.append("treatment")
    elif place["sewer"] in sw.TO_THE_LIMIT:
        if not out.depth:
            out.missing.append("sewer_depth")
        else:
            out.short = sw.fits(net["outlet"][1], there.cover.street, out.depth)
            if out.short:
                add(out.problems, "too_deep", [net["outlet"][0]])
    return out


def _on(chamber, lines):
    """Whether a pipe goes through a chamber with none of its ends in it."""
    for i, j, _g in lines.pipes:
        a, b = np.array(lines.nodes[i].at), np.array(lines.nodes[j].at)
        d = (b - a)[:2]
        k = float(np.dot(np.subtract(chamber.at, a[:2]), d)) / max(float(np.dot(d, d)), 1e-12)
        if 0.0 < k < 1.0 and chamber.holds([a + (b - a) * k]):
            return True
    return False


@dataclass
class Facts:
    """What a chamber has to be, by the pipes it takes."""
    system: str = ""                    # of the network it is on; "": on none
    pipes: int = 0                      # that end or pass in it
    low: float = None                   # m from its cover to the axis of the lowest of them
    deep: float = None                  # m it has to be deep, at the least
    side: float = None                  # …and wide
    fits: bool = True


def facts(doc, guid):
    """The Facts of a chamber; None: it is none of the program's kind."""
    c = next((c for c in chambers(doc) if c.guid == guid), None)
    if c is None:
        return None
    for one in buried(doc):
        nodes = one.lines.nodes
        held = [i for i, n in enumerate(nodes) if c.holds([n.at])]
        inside = [(i, j) for i, j, _g in one.lines.pipes if i in held or j in held]
        lows = [nodes[i].at[2] for i in held]
        if not held:
            if not _on(c, one.lines):
                continue
            inside = [(i, j) for i, j, g in one.lines.pipes if _on(c, sw.Lines(nodes, [(i, j, g)]))]
            lows = [min(nodes[i].at[2], nodes[j].at[2]) for i, j in inside]
        out = Facts(one.net["system"], len(inside), c.top - min(lows))
        out.deep = sw._up(max(out.low + sw.SUMP, sw.SMALLEST))
        out.side = sw.side_for(max(c.deep, out.deep))
        out.fits = c.deep >= out.low + sw.SUMP - sw.UNDER and c.side >= out.side - 1e-6
        return out
    return Facts()
