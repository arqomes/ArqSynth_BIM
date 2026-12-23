"""(0.732) A network's vertical scheme laid out: each storey a band, the risers upright through them, the pipes on a storey a line with
what hangs from it, every appliance in a column of its own — so that no line goes over another but where a riser comes down, and
every pipe has a place for its diameter.

A network is a tree of Legs (what runs with one diameter) between Knots, from where its water comes in, or goes out. In a band the
heavier way goes on level and the lighter ones start up from it, one level higher; a riser takes the first place free in all the bands
it goes through. Everything is in mm on paper; `picture` turns it into a core/mep/drawn.Picture. No document, no Qt."""

from dataclasses import dataclass, field, replace

from . import drawn as dw

UNIT = 0.1                          # m in the drawing for a mm: a scheme has its own size at 1:100
WIDE = 360.0                        # mm: networks go on side by side up to this, the others under them
UNDER = 14.0                        # …so much under
SLOT = 12.0                         # the room an appliance takes across
STEP = 9.5                          # between a level and the next
FOOT = 11.0                         # from a floor's line to its first level: the risers' names and diameters
HEAD = 15.0                         # over the last level: the appliances' letters, their room's name
LEAF = 5.0                          # …from the last level to the letters' foot
BURIED = 8.0                        # over and under the levels of the band in the ground
ROOF = 15.0                         # the band over the last storey: where the stacks are open
AFTER = 10.0                        # beside a riser
BOX = 14.0                          # between two chambers on a line
CHAMBER = 7.0                       # a chamber's side
APART = 14.0                        # between two networks
NAMES = 26.0                        # left of all: the storeys' names
CUT = 13                            # letters of a room's name


@dataclass
class Leaf:
    """What a way ends at: "thing" (its letters, or the sign `mark`: (drawn.Mark's kind, its letters)), "vent" (open to the air: `text`
    where), "stop" (an end joined to nothing)."""
    kind: str
    text: str = ""
    mark: tuple = None
    room: str = ""


@dataclass
class Leg:
    """What runs with one diameter from a Knot to the next."""
    end: object = None                  # Knot
    size: str = ""
    mm: float = 0.0                     # the pipe's width
    style: str = ""
    row: int = 0
    column: object = None               # the riser it is a piece of (any key, the same for all its pieces); None: it runs on its storey
    chambers: list = field(default_factory=list)        # [name] on it, in order


@dataclass
class Knot:
    legs: list = field(default_factory=list)            # onwards
    leaf: Leaf = None
    chamber: str = ""


@dataclass
class Root:
    """Where a network starts."""
    leg: Leg
    mark: tuple                         # (drawn.Mark's kind, its letters): an arrow, a heater, a pump
    text: str = ""
    flow: str = ""


def _weigh(root):
    """{id(leg): the leaves past it}."""
    out, todo = {}, [(root, False)]
    while todo:
        leg, done = todo.pop()
        if done:
            out[id(leg)] = max(1, sum(out[id(x)] for x in leg.end.legs))
        else:
            todo.append((leg, True))
            todo += [(x, False) for x in leg.end.legs]
    return out


class _Layout:
    def __init__(self, rows, names, styles, pens):
        self.rows, self.names, self.styles, self.pens = rows, names, styles, pens
        self.free = [0.0] * rows
        self.levels = [0] * rows
        self.used = [False] * rows
        self.lines, self.leaves, self.marks, self.words = [], [], [], []
        self.weight = {}
        self.open = [0] * rows                          # how many lines are still being drawn along each band

    def clear(self, row):
        """The level what comes to a band runs at: its first — over all there is while a line along it is still to go on."""
        return self.levels[row] + 1 if self.open[row] else 0

    # places are (x, row, level, mm over it); a level of None: the leaves' line of its band
    def line(self, a, b, leg, over=False):
        self.lines.append((a, b, leg, over))
        for _x, row, level, _up in (a, b):
            self.used[row] = True
            self.levels[row] = max(self.levels[row], level or 0)

    def on(self, a, b, leg):
        """A leg's diameter along a level piece of it: by its far end."""
        if leg.size:
            x = b[0] - min(SLOT, b[0] - a[0]) / 2.0 if b[0] > a[0] else (a[0] + b[0]) / 2.0
            self.words.append(((x, a[1], a[2], 0.9 + 0.65 * dw.WORD + leg.mm / 400.0), leg.size, 0.0, leg.style, False))

    def beside(self, x, row, level, up, leg):
        """…along an upright one."""
        if leg.size:
            self.words.append(((x - 0.9 - 0.6 * dw.WORD - leg.mm / 400.0, row, level, up), leg.size, 90.0, leg.style, False))

    def leaf(self, leaf, x, row, level, leg):
        self.line((x, row, level, 0.0), (x, row, None, 0.0), leg)
        self.leaves.append((x, row, leaf, leg.style))
        self.free[row] = max(self.free[row], x + SLOT)

    def place(self, column, at_least, row, rows):
        """The x of a riser: the first free in every band it goes through."""
        x = max([at_least] + [self.free[r] for r in rows if r != row])
        for r in rows:
            self.free[r] = max(self.free[r], x + AFTER)
        return x

    def run(self, leg, row, x, level, came=None):
        """What is past `leg`, which has come to (x, level) in its band: along the heavier way, the others up from it. came: "up" when it
        came from under that place, "down" from over it — nothing else goes on that side of it there —, None along the band."""
        self.open[row] += 1
        self._run(leg, row, x, level, came)
        self.open[row] -= 1

    def _run(self, leg, row, x, level, came):
        while True:
            knot = leg.end
            self.free[row] = max(self.free[row], x + SLOT)
            if knot.chamber:
                self.marks.append(((x, row, level, 0.0), "chamber", knot.chamber, leg.style))
            if knot.leaf is not None:
                if came == "down":
                    there = max(self.free[row], x + SLOT)
                    self.line((x, row, level, 0.0), (there, row, level, 0.0), leg)
                    x = there
                self.leaf(knot.leaf, x, row, level, leg)
                return
            risers = {}
            for one in knot.legs:
                if one.column is not None or one.row != row:
                    risers.setdefault(id(one) if one.column is None else one.column, []).append(one)
            level_ones = sorted((one for one in knot.legs if one.column is None and one.row == row), key=lambda k: self.weight[id(k)])
            at, first = x, True
            for legs in risers.values():
                there = self.riser(legs, row, level, at if first else self.free[row], came if first else None)
                if there > at:
                    self.line((at, row, level, 0.0), (there, row, level, 0.0), leg)
                at, first = there, False
            for one in level_ones[:-1]:
                there = at if first and came != "down" else self.free[row]
                if there > at:
                    self.line((at, row, level, 0.0), (there, row, level, 0.0), leg)
                at, first = there, False
                self.drop(one, row, at, level, bool(knot.chamber) and at == x)
            if not level_ones:
                return
            heavy = level_ones[-1]
            if first and len(knot.legs) == 1 and not heavy.chambers and not knot.chamber:
                there = at + SLOT
            else:
                there = max(self.free[row], at + SLOT)
            there = max(there, at + BOX * (len(heavy.chambers) + (1 if knot.chamber or heavy.end.chamber else 0)))
            a, b = (at, row, level, 0.0), (there, row, level, 0.0)
            self.line(a, b, heavy)
            self.on(a, b, heavy)
            for k, name in enumerate(heavy.chambers):
                self.marks.append(((at + (there - at) * (k + 1) / (len(heavy.chambers) + 1), row, level, 0.0), "chamber", name, heavy.style))
            leg, x, came = heavy, there, None

    def drop(self, leg, row, x, level, boxed=False):
        """A lighter way up from a level (boxed: from a chamber)."""
        self.line((x, row, level, 0.0), (x, row, level + 1, 0.0), leg)
        self.beside(x, row, level, (STEP + CHAMBER / 2.0) / 2.0 if boxed else STEP / 2.0, leg)
        there = x
        if leg.chambers:
            there = x + BOX * len(leg.chambers) + (BOX if leg.end.chamber else 0.0)
            self.line((x, row, level + 1, 0.0), (there, row, level + 1, 0.0), leg)
            for k, name in enumerate(leg.chambers):
                self.marks.append(((x + BOX * (k + 1), row, level + 1, 0.0), "chamber", name, leg.style))
        self.run(leg, row, there, level + 1, "up" if there == x else None)

    def riser(self, legs, row, level, at_least, came=None, first=False):
        """A riser from (row, level): its pieces up and down, what leaves it on each storey. Its x: at_least — a little on when what
        `came` there did it on the side the riser takes. first: the network starts at its foot, its words are under it."""
        if legs[0].column is None:                      # (a way straight on to another storey)
            leg = legs[0]
            rows = range(min(row, leg.row), max(row, leg.row) + 1)
            down = leg.row < row
            x = self.place(None, self.free[row] if came == ("up" if down else "down") else at_least, row, rows)
            to = self.clear(leg.row)
            self.line((x, row, level, 0.0), (x, leg.row, to, 0.0), leg, over=down)
            self.beside(x, leg.row + (1 if leg.row < row else 0), 0, -FOOT / 2.0, leg)
            self.run(leg, leg.row, x, to, "down" if down else "up")
            return x
        ways = []
        for leg in legs:
            stops, now = [], leg                        # [(the storey, the ways that leave there)] along it
            pieces = [leg]
            while True:
                knot = now.end
                on = next((k for k in knot.legs if k.column == leg.column), None)
                off = [k for k in knot.legs if k is not on]
                if off or knot.leaf is not None or on is None:
                    stops.append((off, knot, now))
                if on is None:
                    break
                now = on
                pieces.append(on)
            ways.append((stops, pieces))
        rows = {row}
        for stops, pieces in ways:
            rows |= {k.row for off, _knot, _now in stops for k in off} | {pieces[-1].row}
        rows = range(min(rows), max(rows) + 1)
        here = any(k.row == row for stops, _pieces in ways for off, _knot, _now in stops for k in off)
        if came == "up" and rows[0] < row or came == "down" and (rows[-1] > row or here):
            at_least = self.free[row]
        x = self.place(legs[0].column, at_least, row, rows)
        for stops, pieces in ways:
            self.stand(x, row, level, stops, pieces)
        name = self.names.get(legs[0].column)
        if name:                                        # (in the first band it goes up through)
            home = max(rows[0], 1) if len(rows) > 1 else rows[0]
            place = (x + 1.6, row, level, 2.5) if first else (x + 1.6, home, 0, -FOOT + 2.2)
            self.words.append((place, name[0], None, name[1], True))
        return x

    def stand(self, x, row, level, stops, pieces):
        """One way of a riser drawn: its line, the storeys it passes, what leaves it on each."""
        down = bool(stops) and _lowest(stops, pieces) < row
        by_row = {}
        for off, knot, now in stops:
            for one in off:
                by_row.setdefault(one.row, []).append((one, knot))
        last, leaf = pieces[-1], pieces[-1].end.leaf
        if down and leaf is not None and leaf.kind != "vent":     # (at the foot of one that goes down: aside, as any other way out of it)
            by_row.setdefault(last.row, []).append((Leg(Knot(leaf=leaf), "", last.mm, last.style, last.row), last.end))
            leaf = None
        spot, leg_at = (x, row, level, 0.0), {}
        for piece in pieces:
            leg_at.setdefault(piece.row, piece)
        order = sorted(by_row, reverse=down)
        tops = {}
        for r in _first_reached(by_row, order):
            ways = by_row[r] if not down else by_row[r][::-1]
            crowded = self.free[r] > x + SLOT + 0.01    # (something is there between the riser and the room left: over it)
            base = max(level + 1 if r == row else self.clear(r), self.levels[r] + 1 if crowded else 0)
            for k in reversed(range(len(ways))):        # (the highest first: the lower ones go on under it)
                one, _knot = ways[k]
                here = base + k
                there = max(self.free[r], x + SLOT) + BOX * len(one.chambers)
                a, b = (x, r, here, 0.0), (there, r, here, 0.0)
                self.line(a, b, one, over=crowded)
                self.on(a, b, one)
                for j, name in enumerate(one.chambers):
                    self.marks.append(((x + (there - x) * (j + 1) / (len(one.chambers) + 1), r, here, 0.0), "chamber", name, one.style))
                self.run(one, r, there, here)
            tops[r] = (base, base + len(ways) - 1)
        for r in order:                                 # its line, from storey to storey, each with its diameter
            to = (x, r, tops[r][0 if down else 1], 0.0)
            leg = leg_at.get(r) or pieces[0]
            self.line(spot, to, leg, over=down)
            if r != row:                                # (going down, it is in the foot of the storey over that one)
                self.beside(x, r + (1 if down else 0), 0, -FOOT / 2.0, leg)
            elif down:                                  # (what leaves it here is drawn over it: it goes down from where it comes in)
                continue
            spot = to
        if leaf is not None:
            if last.row != spot[1] and leaf.kind == "vent":
                self.line(spot, (x, last.row, 0, 0.0), last)
                if last.row == row or not order:
                    self.beside(x, row, level, STEP / 2.0, last)
                self.marks.append(((x, last.row, 0, 0.0), "vent", leaf.text, last.style))
            else:
                self.line(spot, (x, last.row, max(spot[2] if spot[1] == last.row else 0, 0), 0.0), last)
                if last.row != row and last.row not in order:
                    self.beside(x, last.row + (1 if last.row < row else 0), 0, -FOOT / 2.0, last)
                self.leaf(leaf, x, last.row, spot[2] if spot[1] == last.row else 0, last)


def _reach(leg):
    """The storeys what is past a leg is on."""
    out, todo = set(), [leg]
    while todo:
        one = todo.pop()
        out.add(one.row)
        todo += one.end.legs
    return out


def _first_reached(by_row, order):
    """The storeys of a riser in the order what leaves it there is drawn: one that another's own risers come to before that other, for
    those to find their place past what is there; the farthest one, when each comes to the others."""
    reach = {r: set().union(*(_reach(one) for one, _knot in ways)) - {r} for r, ways in by_row.items()}
    out, left = [], list(order)
    while left:
        r = next((r for r in left if not reach[r] & set(left) - {r}), left[-1])
        left.remove(r)
        out.append(r)
    return out


def _lowest(stops, pieces):
    return min([one.row for off, _k, _n in stops for one in off] + [pieces[-1].row])


def lay(roots, rows, names, pens):
    """The _Layout of some networks side by side. rows: how many bands — the first in the ground, the last over the roof. names: {a
    riser: (its name, the style it is written in)}; pens: width in mm -> its pen."""
    out = _Layout(rows, names, None, pens)
    for root in roots:
        out.weight.update(_weigh(root.leg))
        row = root.leg.row
        x = max(out.free) + (APART if any(out.free) else 0.0)
        out.free = [x] * rows
        start, first = (x, row, 0, 0.0), x + SLOT + BOX * (len(root.leg.chambers) + (1 if root.leg.end.chamber else 0)) - (
            BOX if root.leg.end.chamber else 0.0)
        if root.leg.column is not None:                 # (it goes up straight from where it starts)
            out.marks.append((start, root.mark[0], root.mark[1], root.leg.style))
            _root_words(out, root, start)
            out.riser([root.leg], row, 0, x + 1e-6, first=True)
            continue
        first = max(first, x + dw.width_of(root.text, dw.WORD) + 2.0)
        if min(_reach(root.leg)) < row:                 # (it goes down: clear of the words under where it starts)
            first = max(first, x + max(dw.width_of(w, dw.WORD) for w in (root.text, root.flow)) + 5.0)
        end = (first, row, 0, 0.0)
        out.line(start, end, root.leg)
        out.on(start, end, root.leg)
        for k, name in enumerate(root.leg.chambers):
            out.marks.append(((x + (first - x) * (k + 1) / (len(root.leg.chambers) + 1), row, 0, 0.0), "chamber", name, root.leg.style))
        out.marks.append((start, root.mark[0], root.mark[1], root.leg.style))
        _root_words(out, root, start)
        out.run(root.leg, row, first, 0)
    return out


def blocks(roots, rows, names, pens, most=WIDE):
    """[_Layout] of many networks — each dwelling's hot water —: as many side by side as go in `most` mm, the others in another under
    it."""
    out, now = [], []
    for root in roots:
        if now and max(lay([*now, root], rows, names, pens).free) > most:
            out.append(now)
            now = []
        now.append(root)
    return [lay(some, rows, names, pens) for some in out + [now] if some]


def stacked(pictures):
    """One Picture of some, one under another."""
    out, low = pictures[0], None
    for one in pictures:
        x0, y0, _x1, y1 = one.bounds()
        way = (0.0, 0.0) if low is None else (0.0, low - UNDER * UNIT - y1)
        low = y0 + way[1]
        if one is out:
            continue

        def move(p, way=way):
            return p[0] + way[0], p[1] + way[1]
        out.lines += [replace(line, points=[move(p) for p in line.points]) for line in one.lines]
        out.marks += [replace(mark, at=move(mark.at)) for mark in one.marks]
        out.labels += [replace(label, at=move(label.at)) for label in one.labels]
        out.grey += [(move(a), move(b)) for a, b in one.grey]
        out.grey_words += [(move(at), text, size, align) for at, text, size, align in one.grey_words]
    return out


def _root_words(out, root, start):
    lines = [w for w in (root.text, root.flow) if w]
    for k, words in enumerate(lines):
        out.words.append(((start[0] - 1.0, start[1], start[2], -4.2 - 3.0 * k), words, None, root.leg.style, words == root.text))


def picture(laid, storeys, styles, buried=""):
    """The drawn.Picture of a _Layout. storeys: [(its name, its level as written)] of the bands between the first and the last."""
    out = dw.Picture(styles=styles)
    rows, base, height = laid.rows, [], []
    y = 0.0
    seen = [r for r in range(rows) if laid.used[r]] or [1]
    for r in range(rows):
        base.append(y)
        if r == 0:
            tall = 2 * BURIED + STEP * laid.levels[0] if laid.used[0] else 0.0
        elif r == rows - 1:
            tall = ROOF if laid.used[r] else 0.0
        else:
            tall = FOOT + STEP * laid.levels[r] + HEAD if min(seen) <= r <= max(seen) else 0.0
        height.append(tall)
        y += tall

    def put(p):
        x, r, level, up = p
        foot = BURIED if r == 0 else FOOT if r < rows - 1 else ROOF / 2.0
        high = STEP * laid.levels[r] + LEAF if level is None else STEP * level
        return x * UNIT, (base[r] + foot + high + up) * UNIT
    right = max([p[0] for a, b, _l, _o in laid.lines for p in (a, b)] + [40.0]) + SLOT
    for r in range(1, rows):
        if (height[r] or r == rows - 1 and height[r - 1]) and r - 1 < len(storeys) + 1:
            out.grey.append(((-NAMES * UNIT, base[r] * UNIT), (right * UNIT, base[r] * UNIT)))
        if height[r] and r - 1 < len(storeys):
            name, level = storeys[r - 1]
            out.grey_words.append(((-NAMES * UNIT, (base[r] + 5.0) * UNIT), name, dw.WORD, "left"))
            out.grey_words.append(((-NAMES * UNIT, (base[r] + 1.8) * UNIT), level, dw.WORD * 0.9, "left"))
    if height[0] and buried:
        out.grey_words.append(((-NAMES * UNIT, (base[0] + height[0] / 2.0) * UNIT), buried, dw.WORD, "left"))
    for a, b, leg, over in sorted(laid.lines, key=lambda s: s[3]):
        pa, pb = put(a), put(b)
        if pa != pb:
            out.lines.append(dw.Line([pa, pb], leg.style, laid.pens(leg.mm), over=over))
    for at, kind, text, style in laid.marks:
        p = put(at)
        if kind == "chamber":
            out.marks.append(dw.Mark("chamber", p, style, 0.0, CHAMBER * UNIT))
            out.labels.append(dw.Label((text,), style, p, fixed=True, bold=True))
        elif kind == "vent":
            out.marks.append(dw.Mark("vent", p, style))
            if text:
                out.labels.append(dw.Label((text,), style, (p[0], p[1] + 3.4 * UNIT), fixed=True))
        else:
            out.marks.append(dw.Mark(kind, p, style, 0.0 if kind == "in" else 180.0 if kind == "out" else 0.0, text=text))
    for x, r, leaf, style in laid.leaves:
        p = put((x, r, None, 0.0))
        if leaf.kind == "vent":
            out.marks.append(dw.Mark("vent", p, style))
        elif leaf.kind == "stop":
            out.marks.append(dw.Mark("stop", p, style, 90.0))
        elif leaf.mark is not None:
            out.marks.append(dw.Mark(leaf.mark[0], (p[0], p[1] + 2.1 * UNIT), style, text=leaf.mark[1]))
        else:
            out.labels.append(dw.Label((leaf.text,), style, (p[0], p[1] + 1.8 * UNIT), fixed=True, bold=True))
    _rooms(out, laid, put)
    for at, text, angle, style, bold in laid.words:
        p = put(at)
        if angle is None:                               # (from its left end)
            p, angle = (p[0] + dw.width_of(text, dw.TAG if bold else dw.WORD) / 2.0 * UNIT, p[1]), 0.0
        out.labels.append(dw.Label((text,), style, p, fixed=True, angle=angle, bold=bold, size=dw.TAG if bold else dw.WORD))
    return out


def _rooms(out, laid, put):
    """The rooms' names over their appliances, once for those side by side."""
    by_row = {}
    for x, r, leaf, _style in laid.leaves:
        by_row.setdefault(r, []).append((x, leaf.room if leaf.kind == "thing" else ""))
    for r, row in by_row.items():
        row.sort()
        groups = []
        for x, room in row:
            if groups and groups[-1][0] == room and x - groups[-1][2] < SLOT * 1.6:
                groups[-1][2] = x
            else:
                groups.append([room, x, x])
        for room, x0, x1 in groups:
            if room:
                most = int((x1 - x0 + SLOT) / (dw.LETTER * dw.NOTE))
                text = room if len(room) <= max(most, 4) else room[:max(most, 4) - 1] + "…"
                p = put(((x0 + x1) / 2.0, r, None, 6.6))
                out.grey_words.append((p, text, dw.NOTE, "centre"))
                if x1 > x0:                             # (several: a line over them all says whose they are)
                    a, b = put((x0, r, None, 5.0)), put((x1, r, None, 5.0))
                    out.grey.append(((a[0] - 3.0 * UNIT, a[1]), (b[0] + 3.0 * UNIT, b[1])))
