"""(0.732) The networks' vertical schemes and isometrics (docs/ARQSYNTH_AUTOMEP.md §7-I), drawn from model/mep_drawings.read.

A scheme is the network as a tree — from where its water comes in, or goes out, through every pipe — laid out by core/mep/scheme.py,
storey over storey, to no scale. An isometric is its pipes where they are, seen from above at an angle, at the drawing's scale."""

import math

import numpy as np

from ..core.mep import drawn as dw
from ..core.mep import scheme as sc
from ..i18n import t
from . import mep
from . import mep_drawings as md

BURIED = 0.05                               # m under the lowest floor: a collector there is in the ground
LOOK = 0.25                                 # m: how finely a pipe is looked at for the chambers it goes through


# ---------------------------------------------------------------- the scheme

def _held(reads, which):
    """{a fitting or a pipe: the chamber it is in}: each chamber on one of them, a fitting where the ways part before any other."""
    out = {}
    if not reads.boxes(which):
        return out
    main = {g for g, p in reads.pipes.items() if p.role in ("collector", "link")}
    drains = {g for net in reads.nets if net.set == which for g in net.members}
    for one in reads.boxes(which):
        found = []                                      # (what the collector goes by before a branch that only crosses it)
        for g in drains:
            node, p = reads.nodes[g], reads.pipes.get(g)
            if node.kind == "fitting" and g in reads.middles and one.holds([reads.middles[g]]):
                found.append((0 if any(q.to and q.to[0] in main for q in node.ports) else 1, 0 if sum(1 for q in node.ports if q.to) > 2 else 1, g))
            elif p is not None and not p.upright:
                a, b = np.asarray(p.a), np.asarray(p.b)
                n = max(2, int(math.dist(p.a, p.b) / LOOK) + 1)
                if any(one.holds([a + (b - a) * s]) for s in np.linspace(0.0, 1.0, n)):
                    found.append((0 if g in main else 1, 2, g))
        for _main, _rank, g in sorted(found):
            if g not in out:
                out[g] = md.chamber_code(one)
                break
    return out


def _tree(reads, net, rows, held, rooms):
    """The sc.Leg a network starts with: all of it past that."""
    nodes, inside, ground = reads.nodes, set(net.members), reads.storeys[0][2]

    def facts(p):
        """What a leg is told apart by: (width, line, riser, storey)."""
        column = p.column if p.column is not None and (p.column.name or p.column.through) else None
        buried = p.role in ("collector", "link", "buried") and max(p.a[2], p.b[2]) < ground - BURIED
        return round(p.mm, 1), md.style_of(p), id(column) if column is not None else None, 0 if buried else rows.get(p.storey, 1)

    first = sc.Leg()
    todo, seen = [(net.start[0], net.start[1], first, None)], {net.start[0]}
    while todo:                                         # (a member, the port it is come to by, the leg it goes on, its facts so far)
        g, near, leg, now = todo.pop()
        longest = 0.0
        while True:
            node, p = nodes[g], reads.pipes.get(g)
            p = None if p is not None and p.elbow else p        # (0.737: part of the turn, as its bends)
            if p is not None:
                what = facts(p)
                if now is not None and what != now:     # (it goes on otherwise: another diameter, another storey)
                    leg.end = sc.Knot()
                    new = sc.Leg()
                    leg.end.legs.append(new)
                    leg, longest = new, 0.0
                now = what
                leg.mm, leg.style, leg.column, leg.row = what
                long = math.dist(p.a, p.b)
                if long >= longest:
                    longest, leg.size = long, p.size
            outs, leaves = [], []
            for k, port in enumerate(node.ports):
                if k == near:
                    continue
                other = nodes.get(port.to[0]) if port.to else None
                if other is None:
                    leaves.append(_open(reads, net, g, port, p))
                elif other.kind == "equipment":
                    if other.id != net.source:
                        leaves.append(_thing(reads, other.id, rooms))
                elif other.id in inside and other.id not in seen:
                    seen.add(other.id)
                    outs.append((other.id, port.to[1]))
            if len(outs) == 1 and not leaves:
                if g in held:
                    leg.chambers.append(held[g])
                g, near = outs[0]
                continue
            leg.end = sc.Knot(chamber=held.get(g, ""))
            if not outs and len(leaves) == 1:
                leg.end.leaf = leaves[0]
                break
            for leaf in leaves:
                leg.end.legs.append(sc.Leg(sc.Knot(leaf=leaf), "", leg.mm, leg.style, leg.row))
            for other, port in outs:
                new = sc.Leg()
                leg.end.legs.append(new)
                todo.append((other, port, new, None))
            if not leg.end.legs:
                leg.end.leaf = sc.Leaf("stop")
            break
    _settle(first)
    return first


def _settle(first):
    """The legs a fitting was the end of (no pipe on them) given the storey and the line of what comes before them."""
    todo = [first]
    while todo:
        leg = todo.pop()
        for one in leg.end.legs:
            if not one.style:
                one.style, one.mm, one.row = leg.style, leg.mm, leg.row
            todo.append(one)


def _open(reads, net, g, port, p):
    """An end joined to nothing: where a stack is open to the air, or one that was left so."""
    if p is not None and p.vent and p.upright and port.at[2] >= max(p.a[2], p.b[2]) - 0.05:
        z = p.column.open_z if p.column is not None and p.column.open_z is not None else port.at[2]
        return sc.Leaf("vent", t("mep.dr.open", z=md.height_words(z)))
    return sc.Leaf("stop")


def _thing(reads, guid, rooms):
    one = reads.things.get(guid)
    if one is None:
        return sc.Leaf("stop")
    if one.kind in md.BOXED:
        return sc.Leaf("thing", mark=md.BOXED[one.kind], room=rooms.get(guid, "") if one.storey != md.ROOF else "")
    if one.kind == "gutter_outlet":                         # (0.741)
        return sc.Leaf("thing", t("mep.dr.line.gutter"))
    return sc.Leaf("thing", one.sigla or (one.name[:6] or "?"), room=rooms.get(guid, ""))


def _flow(net, reads):
    """The design flow where a network starts, as it is written."""
    p = reads.pipes.get(net.start[0])
    if p is None or not p.flow:
        return ""
    if net.set == md.GAS:                               # (0.736)
        return t("mep.dr.flow_gas", q=md._n(p.flow, 2))
    return t("mep.dr.flow_min" if net.set == md.DRAINS else "mep.dr.flow", q=md._n(p.flow, 0 if net.set == md.DRAINS else 2))


def scheme(doc, which, title):
    """The vertical scheme of a network's every tree, or None: there is none that can be followed."""
    reads = md.read(doc)
    nets = [net for net in reads.nets if net.set == which and net.start is not None]
    if not nets or not reads.storeys:
        return None
    names = {info["guid"]: info["name"] for g, _n, _z in doc.storeys() for info in doc.ifc.spaces(g)}
    storeys = [s for s in reads.storeys if s[0] != md.ROOF or any(p.set == which and p.storey == md.ROOF for p in reads.pipes.values())]
    rooms = {e.id: names.get(e.room, "") for e in mep.needs(doc).equipment}
    rows = {g: k + 1 for k, (g, _n, _z) in enumerate(storeys)}
    held = _held(reads, which) if which in (md.DRAINS, md.RAIN) else {}
    roots, last = [], len(rows) + 1
    for net in sorted(nets, key=lambda n: (-len(n.members), n.members[0])):
        leg = _tree(reads, net, rows, held, rooms)
        _to_the_roof(leg, last)
        if net.source is not None:
            kind = reads.things[net.source].kind if net.source in reads.things else ""
            mark, text = md.BOXED.get(kind, ("dot", "")), ""
        elif which in (md.DRAINS, md.RAIN):
            mark, text = ("out", ""), md.end_words(net, reads)
        else:
            mark, text = ("in", ""), md.end_words(net, reads)
        roots.append(sc.Root(leg, mark, text, _flow(net, reads)))
    names = {id(c): (c.name, md.VENTS if c.vent else c.set) for c in reads.columns if c.name}
    levels = [(name, md.height_words(z)) for _g, name, z in storeys]
    pic = sc.stacked([sc.picture(laid, levels, md.styles(doc), t("mep.dr.buried"))
                      for laid in sc.blocks(roots, last + 1, names, lambda mm: md.pen(doc, mm))])
    pic.title = title or md.name_of(doc, md.SCHEME, which)
    used = {x.style for x in pic.lines}
    used |= {"riser_" + (md.VENTS if c.vent else c.set) for c in reads.columns if c.name and c.set == which}
    used |= {"chamber"} if held else set()
    used |= {"sigla_" + x.sigla for x in reads.things.values() if x.sigla and any(reads.nets[k].set == which for k, _m in x.ports)}
    used |= {"thing_" + x.kind for x in reads.things.values() if x.kind in md.BOXED and any(reads.nets[k].set == which for k, _m in x.ports)}
    pic.legend = md._piped_legend(doc, reads, which, used, plan=False)
    pic.notes = [t("mep.dr.note.scheme")] + md._state_note(reads, which)
    if any(v.set == which for v in reads.valves):           # (0.739)
        pic.notes.append(t("mep.dr.note.valves"))
    lost = sum(1 for net in reads.nets if net.set == which and net.start is None)
    if lost:
        pic.notes.insert(1, t("mep.dr.note.lost", n=lost))
    return md.alone(pic, title, unscaled=True)


def _to_the_roof(first, last):
    """A riser that ends open to the air goes on over the last storey."""
    todo = [first]
    while todo:
        leg = todo.pop()
        if leg.end.leaf is not None and leg.end.leaf.kind == "vent" and leg.column is not None:
            leg.row = last
        todo += leg.end.legs


# ---------------------------------------------------------------- the isometric

COS, SIN = math.cos(math.radians(30.0)), math.sin(math.radians(30.0))
CROSS = 0.01                                # m: farther from the eye than another by this, a pipe goes behind it
BREAK = 0.11                                # m on each side of that place left out of it
SIGN = 0.18                                 # m past an appliance's end: where its letters are


def _axis(reads, pipes):
    """The way (radians) most of the pipes run in plan, for the axes of the drawing to go along it."""
    c = s = 0.0
    for p in pipes:
        dx, dy = p.b[0] - p.a[0], p.b[1] - p.a[1]
        long = math.hypot(dx, dy)
        if long > md.FLAT:
            turn = 4.0 * math.atan2(dy, dx)
            c, s = c + long * math.cos(turn), s + long * math.sin(turn)
    return math.atan2(s, c) / 4.0 if math.hypot(c, s) > 1e-9 else 0.0


def isometric(doc, which, title):
    """A network as it is in space: its pipes along three axes, upright ones upright, each to the drawing's scale along its axis."""
    reads = md.read(doc)
    pipes = [p for p in reads.pipes.values() if p.set == which]
    if not pipes:
        return None
    turn = _axis(reads, pipes)
    c, s = math.cos(turn), math.sin(turn)

    def seen(q):
        """(x, y) on the drawing, and how near the eye."""
        u, v = q[0] * c + q[1] * s, -q[0] * s + q[1] * c
        return ((u - v) * COS, (u + v) * SIN + q[2]), -(u + v) * COS + q[2] * SIN * 2.0
    pic, used = dw.Picture(title or md.name_of(doc, md.ISO, which), md.styles(doc), left_note=t("mep.dr.note.left")), set()
    ends = {p.id: (seen(p.a), seen(p.b)) for p in pipes}
    drawn_ones = [p for p in sorted(pipes, key=lambda p: p.id) if math.dist(ends[p.id][0][0], ends[p.id][1][0]) >= md.FLAT]
    whole = _behind([ends[p.id] for p in drawn_ones])
    for p, parts in zip(drawn_ones, whole):
        style = md.style_of(p)
        longest = max(parts, key=lambda s: math.dist(*s), default=None)
        pic.lines += [dw.Line(list(part), style, md.pen(doc, p.mm), md._flows(p) and part is longest) for part in parts]
        used.add(style)
    for one in reads.columns:
        if one.set != which or not one.name:
            continue
        style = md.VENTS if one.vent else one.set
        low, high = seen((*one.at, one.z0))[0], seen((*one.at, one.z1))[0]
        pic.labels.append(dw.Label((one.name, "Ø{:.0f}".format(one.mm)), style, ((low[0] + high[0]) / 2.0, low[1] + 0.62 * (high[1] - low[1])),
                                   size=dw.TAG, tag=True, must=True, clear=1e-6))
        used.add("riser_" + style)
        if one.open_z is not None:
            pic.marks.append(dw.Mark("vent", high, md.VENTS))
            pic.labels.append(dw.Label((t("mep.dr.open", z=md.height_words(one.open_z)),), md.VENTS, high, off=1.8))
    if which in (md.DRAINS, md.RAIN):
        for one in reads.boxes(which):
            corners = [tuple(map(float, q)) for q in np.array(md._square(one).exterior.coords)[:4]]
            ring = [seen((x, y, one.top))[0] for x, y in corners]
            far = min(range(4), key=lambda k: seen((*corners[k], one.top))[1])
            foot = [seen((x, y, one.top - one.deep))[0] for x, y in corners]
            sides = [(ring[k], foot[k]) for k in range(4) if k != far] + [(foot[k], foot[(k + 1) % 4]) for k in range(4) if far not in (k, (k + 1) % 4)]
            pic.marks.append(dw.Mark("box", tuple(np.mean(ring, axis=0)), which, draw=_lines(list(zip(ring, ring[1:] + ring[:1])) + sides)))
            pic.labels.append(dw.Label((md.chamber_code(one),), which, tuple(np.mean(ring, axis=0)), centre=True, must=True, bold=True))
            used.add("chamber")
    used |= _iso_ends(reads, which, seen, pic)
    for p in sorted(pipes, key=lambda p: (-math.dist(seen(p.a)[0], seen(p.b)[0]), p.id)):
        words = md.pipe_words(p)
        a, b = seen(p.a)[0], seen(p.b)[0]
        if words and math.dist(a, b) > md.FLAT and not (p.column is not None and p.column.name):
            pic.labels.append(dw.Label((words,), md.style_of(p), along=[(a, b)]))
    pic.legend = md._piped_legend(doc, reads, which, used, plan=False)
    pic.notes = [t("mep.dr.note.iso")] + md._state_note(reads, which)
    return md.alone(pic, title)


def _lines(lines):
    return lambda _mm: (lines, [])


def _behind(ends):
    """[[(a, b)]] the pieces drawn of each pipe — ends: [((its place on the drawing, how near the eye), the same of its other end)] —
    left open where it goes behind another."""
    a = np.array([e[0][0] for e in ends], float).reshape(-1, 2)
    d = np.array([e[1][0] for e in ends], float).reshape(-1, 2) - a
    near, more = np.array([e[0][1] for e in ends], float), np.array([e[1][1] - e[0][1] for e in ends], float)
    long, out = np.hypot(d[:, 0], d[:, 1]), []
    for i in range(len(ends)):
        cross = d[i, 0] * d[:, 1] - d[i, 1] * d[:, 0]
        fine = np.abs(cross) > 1e-9
        safe = np.where(fine, cross, 1.0)
        w = a - a[i]
        s, r = (w[:, 0] * d[:, 1] - w[:, 1] * d[:, 0]) / safe, (w[:, 0] * d[i, 1] - w[:, 1] * d[i, 0]) / safe
        over = fine & (s > 1e-6) & (s < 1.0 - 1e-6) & (r > 1e-6) & (r < 1.0 - 1e-6) & (near + more * r > near[i] + more[i] * s + CROSS)
        parts, at = [], 0.0
        for x in sorted(s[over]):                       # (the open pieces, one after another along it)
            if x - BREAK / long[i] > at:
                parts.append((at, x - BREAK / long[i]))
            at = max(at, x + BREAK / long[i])
        if at < 1.0:
            parts.append((at, 1.0))
        out.append([(tuple(map(float, a[i] + d[i] * u)), tuple(map(float, a[i] + d[i] * v))) for u, v in parts])
    return out


def _iso_ends(reads, which, seen, pic):
    """The appliances' letters and signs where their pipes end, where each network starts."""
    used = set()
    for one in sorted(reads.things.values(), key=lambda x: x.id):
        ports = [at for (k, _m), at in sorted(one.ports.items()) if reads.nets[k].set == which]
        if not ports:
            continue
        at = seen(ports[0])[0]
        if one.kind in md.BOXED:
            sign, words = md.BOXED[one.kind]
            pic.marks.append(dw.Mark(sign, (at[0], at[1] + SIGN), which, text=words))
            used.add("thing_" + one.kind)
        elif one.sigla:
            pic.labels.append(dw.Label((one.sigla,), which, at, off=0.9, must=True, bold=True))
            used.add("sigla_" + one.sigla)
    for _g, at, _home in reads.taps if which == md.GAS else ():
        pic.marks.append(md.tap_mark(seen(at)[0]))
        used.add("tap")
    on = {}
    for one in reads.valves:                                # (0.739) on their pipe, no two over one another
        if one.set == which and one.pipe in reads.pipes:
            on.setdefault(one.pipe, []).append(one)
            used.add("valve_" + one.kind)
    signs = [m.at for m in pic.marks if m.kind in ("box", "disc", "pump")]
    for pipe, these in sorted(on.items()):
        a, b = seen(reads.pipes[pipe].a)[0], seen(reads.pipes[pipe].b)[0]
        long = math.dist(a, b)
        if long < md.FLAT:
            continue
        way = ((b[0] - a[0]) / long, (b[1] - a[1]) / long)
        ons = [(seen(v.at)[0][0] - a[0]) * way[0] + (seen(v.at)[0][1] - a[1]) * way[1] for v in these]
        near = md._by_line(signs, a, way)
        for k, one in enumerate(these):
            ahead = seen(tuple(p + q for p, q in zip(one.at, one.way)))[0]
            turn = math.degrees(math.atan2(ahead[1] - seen(one.at)[0][1], ahead[0] - seen(one.at)[0][0]))
            pic.marks.append(md.valve_mark(one.kind, which, lambda mm, k=k, a=a, way=way, ons=ons, long=long, near=near: tuple(
                a[j] + way[j] * md._on_line(ons, long, mm, near)[k] for j in (0, 1)), turn))
    for net in reads.nets:
        p = reads.pipes.get(net.start[0]) if net.set == which and net.start is not None and net.source is None else None
        if p is None:
            continue
        drains = which in (md.DRAINS, md.RAIN)
        at, other = (seen(p.b)[0], seen(p.a)[0]) if drains else (seen(p.a)[0], seen(p.b)[0])
        way = np.subtract(at, other) if drains else np.subtract(other, at)
        kind = "out" if drains else "in"
        pic.marks.append(dw.Mark(kind, at, which, math.degrees(math.atan2(way[1], way[0]))))
        pic.labels.append(dw.Label((md.end_words(net, reads),), which, at, off=4.5, must=True))
        used.add(kind)
    return used
