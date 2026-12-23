"""(0.725) AutoMEP's electrical points and circuits (docs/ARQSYNTH_AUTOMEP.md §7-C): outlets where the furniture and the
equipment are used, a switch at the handle side of each door, the lights over the floor, one board to each dwelling, the
circuits by what they are for. Pure plan geometry and grouping, always the same for the same building; model/mep_electric.py
reads the project and makes them.

It sizes nothing: breakers and sections are ifc/circuits.py's, and what a calculation needs and nobody said is told. A
room with no furniture gets no guess of what will be in it: the outlet by its door, those along its walls when they are
asked for, and it is said. The figures are the program's to begin with (docs/VALORES-A-CONFIRMAR.md §23)."""

import copy
import math
from dataclasses import dataclass, field

import numpy as np
from shapely.geometry import LineString, Point, Polygon

# how many outlets there are besides those the furniture asks for: m of wall from any point of it to the nearest outlet
DENSITY = {"minimum": None, "usual": 4.0, "generous": 2.5}
HEIGHTS = {"outlet": 0.30, "bedside": 0.70, "desk": 0.90, "tv": 0.60, "counter": 1.10, "basin": 1.10, "switch": 1.10,
           "board": 1.50}                       # m over the floor, of its middle
HALF = {"outlet": 0.04, "outlet_double": 0.075, "outlet_counter": 0.04, "data_outlet": 0.04, "switch": 0.04,
        "switch_two_way": 0.04, "board": 0.20, "tv_outlet": 0.04, "telecom_cabinet": 0.20, "intercom": 0.08,
        "door_station": 0.06}                   # m: half of its width
FED, BY_CABINET = 1.50, 0.40    # m: (0.733) the farthest a telecommunications cabinet may be from a power outlet; where one is put for it
DATA = ("data_outlet", "tv_outlet", "wifi_point", "telecom_cabinet", "intercom", "door_station")    # (0.733) on no circuit
BESIDE = 0.15               # m: a switch, an outlet from a door's jamb
CORNER = 0.12               # m: …and from a corner
TALL = 0.12                 # m: what stands this near a wall hides the wall behind it
OFF_WALL = 0.04             # m: an outlet this far from its wall is off it (0.728)
LEAF = 0.15                 # m: …and an open door's leaf this near one, that wall
SWITCH_REACH = 1.20         # m: the farthest a switch goes from its door's jamb, round the corner too
WET = 0.60                  # m: from a bath or a shower, no outlet and no switch (the zone they must be kept out of)
SINK, HOB = 0.60, 0.30      # m: an outlet over a worktop from the sink's edge, from the hob's
WORKTOP = 1.20              # m of free worktop to each outlet
WORKTOP_LEAST = 0.30
TWO_WAY = 3.0               # m: two doors this far from each other have a switch each, both for the same lights
PANEL_USES = ("cozinha", "copa", "escritorio", "reunioes", "atendimento", "consulta", "tratamento", "laboratorio",
              "sala_aula", "biblioteca", "loja", "caixas", "talho", "padaria", "lavandaria", "tecnica", "ginasio",
              "garagem", "armazem", "esterilizacao", "farmacia")
LIGHT_EVERY = {"panel": 3.0, "downlight": 3.6}      # m between lights: the ceiling evenly covered, no lux worked out
LIGHT_WALL = 0.40           # m: a light from a wall
SAME = 0.05                 # m: a point this near where one is to go is that one
NO_POINTS = ("exterior", "recreio")
SHAFT = 1.0                 # m²: a room smaller than this is a shaft, a niche: no points
NO_OUTLETS = ("escada",)
ONE_BY_DOOR = ("circulacao", "entrada", "arrumos", "garagem", "tecnica", "lixo", "vestiario", "lavandaria")
WORK = ("escritorio", "reunioes", "atendimento", "consulta", "biblioteca", "laboratorio")
BOARD_USES = ("entrada", "circulacao", "arrumos", "tecnica", "lavandaria", "garagem", "escritorio", "estar", "cozinha")
OWN_CIRCUIT = 1500.0        # W: what takes this or more has a circuit of its own
VOLTAGE = 230.0
# the lights' estimate by the lumen method, when the architect says how much light a luminaire gives: the mean lux a use
# is to have, how much of the light gets to the working plane, and how much is left with dust and age. The program's own
LUX = {"circulacao": 100, "entrada": 100, "escada": 150, "arrumos": 100, "garagem": 75, "tecnica": 200, "lixo": 100,
       "quarto": 100, "estar": 150, "refeicoes": 200, "sanitario": 200, "cozinha": 300, "copa": 300, "lavandaria": 300,
       "vestiario": 200, "escritorio": 500, "reunioes": 500, "atendimento": 300, "consulta": 500, "tratamento": 500,
       "biblioteca": 500, "sala_aula": 500, "laboratorio": 500, "ginasio": 300, "loja": 300, "armazem": 200}
LUX_ELSE, REACHES, KEPT = 200, 0.50, 0.80
LIGHTS_MOST = 60            # in one room
OUTLETS, LIGHTS, WHAT = "outlets", "lights", ("all", "outlets", "lights")


@dataclass
class Thing:
    """Something in a room, as the points see it: its footprint, how high it is, what it is for (`category`: a library
    object's — "bed", "desk", "tv", "sofa", "kitchen"… — "" not known) and its frame."""
    id: str
    ring: list
    base: float = 0.0
    top: float = 1.0
    category: str = ""
    key: str = ""
    at: tuple = (0.0, 0.0)
    angle: float = 0.0
    size: tuple = (0.0, 0.0)
    light: bool = False                 # moved with a hand (a chair)

    @property
    def polygon(self):
        return Polygon(self.ring)


@dataclass
class Door:
    a: tuple                            # its jambs, on this room's side
    b: tuple
    hinge: tuple = None
    swing: str = "in"
    head: float = 2.0
    to: str = None                      # the room on its other side; None: outside, or no room
    outside: bool = False


@dataclass
class Window:
    a: tuple
    b: tuple
    sill: float = 0.9
    head: float = 2.1


@dataclass
class Load:
    """A piece of equipment that is fed: it brings its own connection, no outlet is made for it."""
    id: str
    kind: str
    at: tuple
    power: float = 0.0
    own: bool = False                   # a circuit of its own whatever its power (what heats water, an HVAC unit)


@dataclass
class There:
    """A point there is already and stays."""
    id: str
    kind: str
    at: tuple
    height: float = 0.3
    circuit: bool = False               # in a circuit that stays
    inward: tuple = None                # out of its wall
    soft: bool = False                  # (0.733) it is made again after these, off them: it is in nobody's way
    ours: bool = False                  # (0.736) the program put it and the architect locked or moved it: one of those it would put, not another


@dataclass
class Room:
    id: str
    name: str
    use: str
    storey: int
    polygon: Polygon = None
    sides: list = field(default_factory=list)       # core/furnish/room.Side
    doors: list = field(default_factory=list)
    windows: list = field(default_factory=list)
    things: list = field(default_factory=list)
    loads: list = field(default_factory=list)
    there: list = field(default_factory=list)       # [There]
    unit: str = ""                                  # the dwelling (or the part of the building) it is of
    overhead: list = field(default_factory=list)    # [polygon] what no light goes under: beams, ducts, air terminals
    walls: object = None                            # the walls in plan: no point where there is none (None: not known)


@dataclass
class Made:
    """A point to be made."""
    kind: str                           # ifc/electrical.POINTS' key, or "light"
    room: str
    storey: int
    at: tuple
    inward: tuple = None                # out of its wall (None: a light)
    height: float = 0.0
    why: str = ""                       # "bed" | "desk" | "tv" | "sofa" | "counter" | "basin" | "door" | "wall" | "light"
    lamp: str = ""                      # a light's: "panel" | "downlight"
    unit: str = ""


@dataclass
class Circuit:
    kind: str                           # ifc/circuits.TYPES' key
    unit: str
    points: list = field(default_factory=list)      # places in Plan.points, or ids of what is there
    storey: int = 0
    rooms: list = field(default_factory=list)


@dataclass
class Plan:
    points: list = field(default_factory=list)      # [Made]
    boards: dict = field(default_factory=dict)      # unit -> a place in points, or the id of one that is there
    circuits: list = field(default_factory=list)
    groups: list = field(default_factory=list)      # [(switches, lights)]: places in points or ids
    notes: list = field(default_factory=list)       # [(code, {…})]
    dropped: list = field(default_factory=list)     # [(kind, storey, (x, y))] the architect took away: not made again
    left_out: int = 0

    def gone(self, kind, storey, at):
        """Whether the architect took away the one there was here."""
        return any(k.split("_")[0] == kind.split("_")[0] and s == storey and math.dist(p, at) < 0.05 for k, s, p in self.dropped)

    def add(self, made):
        """A point to be made: its place in `points`; None: the architect took this one away."""
        if self.gone(made.kind, made.storey, made.at):
            return None
        self.points.append(made)
        return len(self.points) - 1


# ---------------------------------------------------------------- a room's walls

def _p(side, t):
    return side.p + side.along * t


def _hit(side, poly, reach=TALL):
    """The stretch of a side with this footprint in front of it, (from, to), or None."""
    strip = Polygon([tuple(side.p), tuple(side.q), tuple(side.q + side.inward * reach), tuple(side.p + side.inward * reach)])
    if not poly.is_valid:
        poly = poly.buffer(0)
    got = poly.intersection(strip)
    if got.is_empty or got.area < 1e-5:
        return None
    if hasattr(got, "geoms"):
        coords = [c for g in got.geoms if hasattr(g, "exterior") for c in g.exterior.coords]
    else:
        coords = list(got.exterior.coords)
    along = [float(np.dot(np.asarray(c[:2]) - side.p, side.along)) for c in coords]
    return (min(along), max(along)) if along else None


def _on(side, a, b, near=0.35):
    """An opening's stretch of a side, or None: not on it."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    if max(abs(float(np.dot(p - side.p, side.inward))) for p in (a, b)) > near:
        return None
    lo, hi = sorted(float(np.dot(p - side.p, side.along)) for p in (a, b))
    return (lo, hi) if hi > 0.01 and lo < side.length - 0.01 else None


class Walls:
    """Where on a room's walls a point may go, and what is taken as they are put."""

    def __init__(self, room):
        self.room = room
        self.wet = [t.polygon for t in room.things if t.category == "bathing"]
        self.taken = [(np.asarray(t.at, float), HALF.get(t.kind, 0.04), t.height) for t in room.there
                      if t.kind != "light" and not t.soft]
        self.leaves = [poly for d in room.doors for poly in _leaves(room, d)]

    def blocked(self, side, height, half, leaves=False):
        """[(from, to)] of a side where a point `half` wide at this height cannot be: doors, windows, what stands in
        front of it (what is lower or higher does not), the wet zone. leaves: nor where an open leaf covers it."""
        out = [(-1e9, CORNER + half), (side.length - CORNER - half, 1e9)]
        for d in self.room.doors:
            got = _on(side, d.a, d.b)
            if got:
                out.append((got[0] - BESIDE + 0.04 - half, got[1] + BESIDE - 0.04 + half))
        for w in self.room.windows:
            got = _on(side, w.a, w.b)
            if got and w.sill < height + 0.10 and w.head > height - 0.10:
                out.append((got[0] - 0.05 - half, got[1] + 0.05 + half))
        for t in self.room.things:
            if t.light or not t.base < height + 0.05 or not t.top > height - 0.05:
                continue
            got = _hit(side, t.polygon)
            if got:
                out.append((got[0] - half, got[1] + half))
        if self.room.walls is not None:
            line = LineString([tuple(side.p), tuple(side.q)]).intersection(self.room.walls)
            at = 0.0
            for a, b in sorted(sorted(float(np.dot(np.asarray(c) - side.p, side.along)) for c in (g.coords[0], g.coords[-1]))
                               for g in getattr(line, "geoms", [line]) if g.geom_type == "LineString" and not g.is_empty):
                if a > at + 0.01:
                    out.append((at - half, a + half))
                at = max(at, b)
            if at < side.length - 0.01:
                out.append((at - half, side.length + half))
        for poly in self.leaves if leaves else ():
            got = _hit(side, poly)
            if got:
                out.append((got[0] - half, got[1] + half))
        for poly in self.wet:
            zone = poly.buffer(WET).intersection(LineString([tuple(side.p), tuple(side.q)]))
            for g in getattr(zone, "geoms", [zone]):
                if not g.is_empty and g.length > 1e-6:
                    along = [float(np.dot(np.asarray(c) - side.p, side.along)) for c in g.coords]
                    out.append((min(along) - half, max(along) + half))
        for at, wide, high in self.taken:
            if abs(high - height) < 0.12 and abs(float(np.dot(at - side.p, side.inward))) < 0.12:
                t = float(np.dot(at - side.p, side.along))
                out.append((t - wide - half - 0.02, t + wide + half + 0.02))
        return out

    def without(self, points):
        """These walls with none of these points (There) on them."""
        out = copy.copy(self)
        out.taken = [x for x in self.taken if not any(math.dist(x[0], p.at) < 1e-6 and abs(x[2] - p.height) < 1e-6 for p in points)]
        return out

    def free(self, side, height, half, **how):
        """[(from, to)] of a side where the middle of such a point may be."""
        out, at = [], 0.0
        for lo, hi in sorted(self.blocked(side, height, half, **how)):
            if lo > at + 1e-6:
                out.append((at, min(lo, side.length)))
            at = max(at, hi)
        if at < side.length - 1e-6:
            out.append((at, side.length))
        return [(a, b) for a, b in out if b - a > -1e-9]

    def near(self, side, t, height, half, reach, **how):
        """The free place of a side nearest to `t`, `reach` m away at the most; None: none."""
        best = None
        for lo, hi in self.free(side, height, half, **how):
            spot = min(max(t, lo), hi)
            if abs(spot - t) <= reach + 1e-9 and (best is None or abs(spot - t) < abs(best - t) - 1e-9):
                best = spot
        return best

    def take(self, side, t, kind, height):
        at = _p(side, t)
        self.taken.append((at, HALF[kind], height))
        return tuple(float(v) for v in at), tuple(float(v) for v in side.inward)

    def behind(self, thing, reach=0.35):
        """(the side a thing has its back to, how far along it its middle is), or None: in the middle of the room."""
        turn = math.radians(thing.angle)
        back = np.array((-math.sin(turn), math.cos(turn)))
        at = np.asarray(thing.at, float)
        best = None
        for side in self.room.sides:
            if float(np.dot(back, -side.inward)) < 0.94:
                continue
            gap = float(np.dot(at + back * thing.size[1] / 2.0 - side.p, side.inward))
            t = float(np.dot(at - side.p, side.along))
            if -0.10 <= gap <= reach and -0.05 <= t <= side.length + 0.05 and (best is None or gap < best[0]):
                best = (gap, side, t)
        return best[1:] if best else None


# ---------------------------------------------------------------- the outlets

class Outlets:
    def __init__(self, plan, room, density):
        self.plan, self.room, self.walls = plan, room, Walls(room)
        self.reach = DENSITY[density]
        self.generous = density == "generous"
        self.missed = []
        self.used = set()                       # what is there and does for what the furniture or a door asks
        inside = room.polygon.buffer(0.10)      # (where there was one the architect took away: none comes near it)
        self.ghosts = [at for kind, storey, at in plan.dropped if kind.startswith("outlet") and storey == room.storey
                       and inside.contains(Point(*at))]

    def put(self, side, t, kind, where, why, reach=0.30):
        """A point of this kind near `t`, and whether there was a place for it."""
        height = HEIGHTS[where]
        # (one there is already does)
        for x in self.room.there if why != "wall" else ():
            d = np.asarray(x.at, float) - side.p
            if (x.kind == kind or x.kind.startswith("outlet") and kind.startswith("outlet")) and abs(x.height - height) < 0.35 \
                    and abs(float(np.dot(d, side.inward))) < 0.12 and abs(float(np.dot(d, side.along)) - t) < 0.40:
                self.used.add(x.id)
                return True
        spot = self.walls.near(side, t, height, HALF[kind], reach)
        if spot is None:
            return False
        at, inward = self.walls.take(side, spot, kind, height)
        self.plan.add(Made(kind, self.room.id, self.room.storey, at, inward, height, why, unit=self.room.unit))
        return True

    def furniture(self):
        for t in sorted(self.room.things, key=lambda t: (t.at, t.id)):
            made = getattr(self, "_" + t.category, None)
            if made is not None:
                made(t)

    def _bed(self, t):
        got = self.walls.behind(t)
        if got is None:
            self.missed.append(t.id)
            return
        side, s = got
        off = t.size[0] / 2.0 + 0.22                        # (over the middle of a bedside table)
        spots = (s - off, s + off)
        done = [self.put(side, x, "outlet", "bedside", "bed", 0.20) for x in spots if 0.0 < x < side.length]
        if not any(done):                                   # (a table's top too high there: low, at its side)
            done = [self.put(side, x, "outlet", "outlet", "bed", 0.45) for x in spots]
        if not any(done):
            self.missed.append(t.id)

    def _desk(self, t):
        got = self.walls.behind(t)
        if got is None:
            self.missed.append(t.id)
            return
        side, s = got
        ok = self.put(side, s, "outlet_double", "desk", "desk", t.size[0] / 2.0)
        self.put(side, s + 0.20, "data_outlet", "desk", "desk", t.size[0] / 2.0)
        if not ok:
            self.missed.append(t.id)

    def _tv(self, t):
        got = self.walls.behind(t)
        if got is None:
            self.missed.append(t.id)
            return
        side, s = got
        ok = self.put(side, s, "outlet_double", "tv", "tv", t.size[0] / 2.0)
        self.put(side, s + 0.20, "data_outlet", "tv", "tv", t.size[0] / 2.0)
        if not ok:
            self.missed.append(t.id)

    def _sofa(self, t):
        got = self.walls.behind(t)
        if got is None:                                     # (in the middle of the room: the walls' own do)
            return
        side, s = got
        off = t.size[0] / 2.0 + 0.12
        if not self.put(side, s + off, "outlet", "outlet", "sofa", 0.30):
            self.put(side, s - off, "outlet", "outlet", "sofa", 0.30)

    def basin(self):
        for t in sorted((t for t in self.room.things if t.category == "basin"), key=lambda t: (t.at, t.id)):
            got = self.walls.behind(t)
            if got is None:
                continue
            side, s = got
            off = t.size[0] / 2.0 + 0.12
            if self.put(side, s + off, "outlet", "basin", "basin", 0.10) \
                    or self.put(side, s - off, "outlet", "basin", "basin", 0.10) \
                    or self.put(side, s, "outlet", "basin", "basin", off + 0.25):
                return
            self.plan.notes.append(("wet_basin", {"room": self.room.id, "thing": t.id}))
            return

    def counter(self):
        """Over the worktops: one to each WORKTOP m of it, off the sink and the hob."""
        tops = [t for t in self.room.things if t.category in ("kitchen", "dishwasher") and t.key in
                ("armario_base", "maquina_loica", "")]
        sinks = [t for t in self.room.things if t.key == "lava_loica"]
        hobs = [t for t in self.room.things if t.key == "placa"]
        any_ = False
        for side in self.room.sides:
            got = sorted(g for g in (_hit(side, t.polygon, 0.15) for t in tops) if g)
            runs = []
            for lo, hi in got:
                if runs and lo <= runs[-1][1] + 0.05:
                    runs[-1][1] = max(runs[-1][1], hi)
                else:
                    runs.append([lo, hi])
            off = [(g[0] - SINK, g[1] + SINK) for g in (_hit(side, t.polygon, 0.70) for t in sinks) if g]
            off += [(g[0] - HOB, g[1] + HOB) for g in (_hit(side, t.polygon, 0.70) for t in hobs) if g]
            for lo, hi in runs:
                free, at = [], lo
                for a, b in sorted(off):
                    if a > at:
                        free.append((at, min(a, hi)))
                    at = max(at, b)
                if at < hi:
                    free.append((at, hi))
                for a, b in free:
                    if b - a < WORKTOP_LEAST:
                        continue
                    n = max(1, int(round((b - a) / WORKTOP)))
                    for k in range(n):
                        any_ |= self.put(side, a + (b - a) * (k + 0.5) / n, "outlet_counter", "counter", "counter",
                                         (b - a) / n / 2.0)
        if tops and not any_:
            self.plan.notes.append(("no_counter", {"room": self.room.id}))
        elif not tops:
            self.plan.notes.append(("no_bench", {"room": self.room.id}))

    def by_door(self, door):
        """One by the door, under its switch: the vacuum cleaner's."""
        got = beside(self.walls, door, HEIGHTS["outlet"], HALF["outlet"], leaves=False)
        return got is not None and self.put(got[0], got[1], "outlet", "outlet", "door", 0.05)

    def cabinet(self):
        """(0.733) One by each telecommunications cabinet, for what goes in it."""
        for c in self.room.there:
            if c.kind != "telecom_cabinet" or c.inward is None:
                continue
            power = [x.at for x in self.plan.points if x.room == self.room.id and x.kind.startswith("outlet")] + \
                [x.at for x in self.room.there if x.kind.startswith("outlet")]
            if any(math.dist(c.at, at) <= FED for at in power):
                continue
            for side in self.room.sides:
                d = np.asarray(c.at, float) - side.p
                if abs(float(np.dot(d, side.inward))) < 0.12 and float(np.dot(c.inward, side.inward)) > 0.9 \
                        and -0.02 <= float(np.dot(d, side.along)) <= side.length + 0.02:
                    self.put(side, float(np.dot(d, side.along)) + BY_CABINET, "outlet", "outlet", "cabinet", FED - 0.60)
                    break

    def along(self):
        """Those along the walls: no free point of a wall farther than `reach` from an outlet (as one walks along it). (0.736) One of these
        that the architect locked is still one of these, and one he took away was: the others stay where they are."""
        if self.reach is None:
            return
        mine = [x for x in self.room.there if x.ours and x.kind.startswith("outlet") and x.id not in self.used] \
            + [There(k, "outlet", at, HEIGHTS["outlet"]) for k, at in enumerate(self.ghosts)]            # (at whatever height he put it)
        while True:
            places = self._along(mine)
            moved = [x for x in mine if not any(math.dist(x.at, _p(side, t)) < SAME for side, t in places)]
            if not moved:
                break
            mine = [x for x in mine if x not in moved]      # (he put it elsewhere: the others go by it)
        for side, t in places:
            if not any(math.dist(x.at, _p(side, t)) < SAME for x in mine):
                self.put(side, t, "outlet", "outlet", "wall", 0.05)

    def _along(self, mine):
        """[(side, how far along it)] of those along the walls, as if these (There) were not there yet."""
        walls, out, starts, total = self.walls.without(mine), [], [], 0.0
        mine = {x.id for x in mine}
        for side in self.room.sides:
            starts.append(total)
            total += side.length
        if total <= 0:
            return out

        def where():
            found = []
            for at in [x.at for x in self.plan.points if x.room == self.room.id and x.kind.startswith("outlet")] + \
                    [x.at for x in self.room.there if x.kind.startswith("outlet") and x.id not in mine] + \
                    [at for k, at in enumerate(self.ghosts) if k not in mine] + [_p(side, t) for side, t in out]:
                for k, side in enumerate(self.room.sides):
                    d = np.asarray(at, float) - side.p
                    if abs(float(np.dot(d, side.inward))) < 0.12 and -0.01 <= float(np.dot(d, side.along)) <= side.length + 0.01:
                        found.append(starts[k] + float(np.dot(d, side.along)))
                        break
            return found
        for _one in range(40):
            have = where()
            best = None
            for k, side in enumerate(self.room.sides):
                for lo, hi in walls.free(side, HEIGHTS["outlet"], HALF["outlet"]):
                    n = max(int((hi - lo) / 0.25), 1)
                    for j in range(n + 1):
                        t = lo + (hi - lo) * j / n
                        s = starts[k] + t
                        far = min((min(abs(s - h), total - abs(s - h)) for h in have), default=total)
                        if best is None or far > best[0] + 1e-6:
                            best = (far, side, t)
            if best is None or best[0] <= self.reach + 1e-6:
                break
            spot = walls.near(best[1], best[2], HEIGHTS["outlet"], HALF["outlet"], 0.05)
            if spot is None:
                break
            walls.take(best[1], spot, "outlet", HEIGHTS["outlet"])
            out.append((best[1], spot))
        return out


def _leaves(room, door):
    """[polygon] where a door's leaves are when they are open into the room: square to its wall and flat against it — no
    switch goes behind either."""
    if door.swing not in ("in", "unknown"):
        return []
    a, b = np.asarray(door.a, float), np.asarray(door.b, float)
    width = float(np.linalg.norm(b - a))
    if width < 0.1:
        return []
    side = next((s for s in room.sides if _on(s, door.a, door.b)), None)
    if side is None:
        return []
    if door.hinge is not None:
        ends, leaf = [(a, b) if math.dist(door.a, door.hinge) <= math.dist(door.b, door.hinge) else (b, a)], width
    else:                                                   # (two leaves; or one, its hinges not known: either way)
        ends, leaf = [(a, b), (b, a)], width if door.swing == "unknown" else width / 2.0
    out, n = [], side.inward
    for hinge, other in ends:
        away = (hinge - other) / width
        out.append(Polygon([tuple(p) for p in (hinge, hinge + away * leaf, hinge + away * leaf + n * LEAF,
                                               hinge + n * LEAF)]))
        out.append(Polygon([tuple(p) for p in (hinge + away * LEAF, hinge, hinge + n * leaf,
                                               hinge + away * LEAF + n * leaf)]))
    return out


def _walk(sides, k, t, way, reach):
    """[(side, from, to)] the wall from `t` along the side k on, `way` 1 as the outline goes or −1 back, `reach` m of it,
    round the room's own corners — not round one that turns away."""
    out = []
    for _turn in range(3):
        side = sides[k]
        end = side.length if way > 0 else 0.0
        far = min(abs(end - t), reach)
        out.append((side, t, t + way * far))
        reach -= abs(end - t)
        nxt = sides[(k + way) % len(sides)]
        joint = (side.q, nxt.p) if way > 0 else (side.p, nxt.q)
        first, then = (side.along, nxt.along) if way > 0 else (nxt.along, side.along)
        if reach <= 0 or float(np.linalg.norm(joint[0] - joint[1])) > 0.35 or first[0] * then[1] - first[1] * then[0] < 0.1:
            break
        k, t = (k + way) % len(sides), 0.0 if way > 0 else nxt.length
    return out


def beside(walls, door, height, half, leaves=True):
    """(side, along) of a point beside a door: at its handle's side first — an open leaf never covers it —, the nearest
    free place to the jamb, round the corner when the wall is too short; then at the hinges'. None: no place."""
    sides = walls.room.sides
    for k, side in enumerate(sides):
        got = _on(side, door.a, door.b)
        if got is None:
            continue
        jamb = {float(np.dot(np.asarray(p, float) - side.p, side.along)): p for p in (door.a, door.b)}
        ends = [(got[0], -1), (got[1], 1)]
        if door.hinge is not None:
            ends.sort(key=lambda e: -math.dist(jamb[min(jamb, key=lambda x: abs(x - e[0]))], door.hinge))
        for t, way in ends:
            for wall, lo, hi in _walk(sides, k, min(max(t, 0.0), side.length), way, SWITCH_REACH):
                best = None
                for a, b in walls.free(wall, height, half, leaves=leaves):
                    a, b = max(a, min(lo, hi)), min(b, max(lo, hi))
                    if b >= a - 1e-9:
                        spot = a if way > 0 else b
                        if best is None or abs(spot - lo) < abs(best - lo):
                            best = spot
                if best is not None:
                    return wall, best
        return None
    return None


# ---------------------------------------------------------------- the lights and their switches

def lamp_of(use):
    return "panel" if use in PANEL_USES else "downlight"


def _frame(poly):
    """A room's own axes: those of its smallest rectangle, the first along its longer side."""
    ring = list(poly.minimum_rotated_rectangle.exterior.coords)[:4]
    a, b, c = (np.asarray(p, float) for p in ring[:3])
    u, v = b - a, c - b
    if np.linalg.norm(u) < np.linalg.norm(v):
        a, u, v = b, v, -u
    lu, lv = float(np.linalg.norm(u)), float(np.linalg.norm(v))
    return a, u / max(lu, 1e-9), v / max(lv, 1e-9), lu, lv


def needed(room, lumens):
    """How many luminaires of this many lumens the room's mean lux asks for (the lumen method); 0: not said."""
    if not lumens or lumens <= 0:
        return 0
    return int(math.ceil(LUX.get(room.use, LUX_ELSE) * room.polygon.area / (float(lumens) * REACHES * KEPT) - 1e-9))


def lux(lumens, area):
    """The mean lux of this many lumens over an area, by the same method."""
    return float(lumens) * REACHES * KEPT / area if area > 1e-6 else 0.0


def lights(room, lumens=0.0):
    """[(x, y)] of a room's lights: an even grid square to it, one to each LIGHT_EVERY m or less — and as many as its lux
    asks for when the luminaires' lumens are said —, moved off what hangs from the ceiling, never outside it."""
    poly, every = room.polygon, LIGHT_EVERY[lamp_of(room.use)]
    origin, u, v, lu, lv = _frame(poly)
    nu, nv = max(1, int(math.ceil(lu / every - 0.15))), max(1, int(math.ceil(lv / every - 0.15)))
    if room.use == "escada":
        nu = nv = 1
    least = min(needed(room, lumens), LIGHTS_MOST)
    out = _grid(room, origin, u, v, lu, lv, nu, nv)
    while len(out) < least and nu * nv < 2 * LIGHTS_MOST:
        if lu / nu >= lv / nv:
            nu += 1
        else:
            nv += 1
        more = _grid(room, origin, u, v, lu, lv, nu, nv)
        if len(more) <= len(out) and nu * nv > 4 * least:   # (no room for more)
            break
        out = max(out, more, key=len)
    return out


def _grid(room, origin, u, v, lu, lv, nu, nv):
    poly = room.polygon
    inside = poly.buffer(-LIGHT_WALL)
    if inside.is_empty:
        inside = poly.buffer(-min(lu, lv) * 0.3)
    if inside.is_empty:
        inside = poly
    half = 0.32 if lamp_of(room.use) == "panel" else 0.10
    out = []
    for j in range(nv):
        for k in range(nu):
            p = origin + u * lu * (k + 0.5) / nu + v * lv * (j + 0.5) / nv
            here = Point(*p)
            if not inside.contains(here):
                if not poly.contains(here) and nu * nv > 1:
                    continue                                # (an L's missing corner)
                parts = list(getattr(inside, "geoms", [inside]))
                near = min(parts, key=lambda g: g.distance(here)).exterior
                here = near.interpolate(near.project(here))
            spot = _clear_of(np.array((here.x, here.y)), room.overhead, inside, half, u, v)
            if spot is not None and all(math.dist(spot, q) > max(0.8, 2.2 * half) for q in out):
                out.append(tuple(float(x) for x in spot))
    if not out:
        rep = inside.representative_point()
        out.append((float(rep.x), float(rep.y)))
    return out


def _clear_of(p, overhead, inside, half, u, v):
    """`p`, or the nearest place 10 cm by 10 cm along the room where nothing hangs; None: none within a metre."""
    def free(q):
        body = Point(*q).buffer(half, cap_style=3)
        return inside.buffer(1e-6).contains(Point(*q)) and not any(o.intersects(body) for o in overhead)
    if free(p):
        return p
    for step in range(1, 11):
        for way in (u, -u, v, -v):
            q = p + way * 0.10 * step
            if free(q):
                return q
    return p if inside.buffer(1e-6).contains(Point(*p)) else None


def command_doors(room, uses):
    """The doors with a switch: that which one comes in by — from the circulation, or from outside — and, when it is far
    from it, the farthest other one."""
    doors = [d for d in room.doors if not d.outside or len(room.doors) == 1 or room.use in ("entrada", "circulacao", "estar")]
    doors = doors or list(room.doors)
    if not doors:
        return []

    def rank(d):
        use = uses.get(d.to, "")
        return ({"circulacao": 0, "entrada": 0, "escada": 1, "estar": 2}.get(use, 3 if d.to else 2 if not d.outside else 4),
                tuple(np.round((np.asarray(d.a) + np.asarray(d.b)) / 2.0, 3)))
    doors.sort(key=rank)
    first = doors[0]
    mid = lambda d: ((d.a[0] + d.b[0]) / 2.0, (d.a[1] + d.b[1]) / 2.0)          # noqa: E731
    others = [d for d in doors[1:] if math.dist(mid(d), mid(first)) >= TWO_WAY
              and (uses.get(d.to, "") in ("circulacao", "entrada", "escada", "estar") or room.use in ("circulacao", "escada"))]
    if not others:
        return [first]
    return [first, max(others, key=lambda d: math.dist(mid(d), mid(first)))]


# ---------------------------------------------------------------- the boards

def board_place(rooms, points=()):
    """(room, side, along) for a unit's board: by the way in, in the entrance or the corridor before any other room, on
    a wall 60 cm of it free from the floor up; never in a bathroom or on a stair. points: [Made] those that come with it."""
    best = None
    for room in rooms:
        if room.use not in BOARD_USES:
            continue
        walls = Walls(room)
        close = [p for p in points if p.room == room.id] + [p for p in room.there if not p.soft and p.kind != "board"]      # (those there too: 0.736)
        walls.taken += [(np.asarray(p.at, float), HALF.get(p.kind, 0.04), h) for p in close if p.inward is not None
                        for h in (HEIGHTS["board"], 0.60)]
        outer = [d for d in room.doors if d.outside or d.to is None] or room.doors
        gate = np.mean([np.add(d.a, d.b) / 2.0 for d in outer], axis=0) if outer else np.array(room.polygon.centroid.coords[0])
        for side in room.sides:
            blocks = walls.blocked(side, HEIGHTS["board"], 0.30, True) + walls.blocked(side, 0.60, 0.30)
            free, at = [], 0.0
            for lo, hi in sorted(blocks):
                if lo > at + 1e-6:
                    free.append((at, min(lo, side.length)))
                at = max(at, hi)
            for lo, hi in free:
                t = min(max(float(np.dot(gate - side.p, side.along)), lo), hi)
                price = (room.storey, BOARD_USES.index(room.use) // 2, round(float(np.linalg.norm(_p(side, t) - gate)), 3),
                         room.id)
                if best is None or price < best[0]:
                    best = (price, room, side, t)
    return best[1:] if best else None


# ---------------------------------------------------------------- the circuits

def _order(rooms, start):
    """The rooms from the nearest to `start` on, each the nearest to the one before; storey by storey."""
    out = []
    for storey in sorted({r.storey for r in rooms}):
        left, here = [r for r in rooms if r.storey == storey], np.asarray(start, float)
        while left:
            nxt = min(left, key=lambda r: (round(float(np.linalg.norm(np.asarray(r.polygon.centroid.coords[0]) - here)), 3), r.id))
            left.remove(nxt)
            here = np.asarray(nxt.polygon.centroid.coords[0])
            out.append(nxt)
    return out


def _pack(chunks, most, limit, watts):
    """[[(room, points)]] rooms' points kept together, in circuits of `most` points and `limit` W at the most: as even as
    they come, never one storey with another. watts: {point: W}."""
    out, by_storey = [], {}
    for room, points in chunks:
        piece, load = [], 0.0
        whole = sum(watts.get(x, 0.0) for x in points)
        even = math.ceil(len(points) / max(1, math.ceil(len(points) / most), math.ceil(whole / limit - 1e-9)))
        for x in points:
            w = watts.get(x, 0.0)
            if piece and (len(piece) >= even or load + w > limit + 1e-6):
                by_storey.setdefault(room.storey, []).append((room, piece, load))
                piece, load = [], 0.0
            piece.append(x)
            load += w
        if piece:
            by_storey.setdefault(room.storey, []).append((room, piece, load))
    for storey in sorted(by_storey):
        rows = by_storey[storey]
        count, power = sum(len(p) for _r, p, _w in rows), sum(w for _r, _p, w in rows)
        target = count / max(1, math.ceil(count / most), math.ceil(power / limit - 1e-9))
        now, n, load = [], 0, 0.0
        for room, points, w in rows:
            if now and (n + len(points) > most or load + w > limit + 1e-6 or n >= target - 1e-9):
                out.append(now)
                now, n, load = [], 0, 0.0
            now.append((room, points))
            n, load = n + len(points), load + w
        if now:
            out.append(now)
    return out


def circuits(plan, rooms, unit, start, types, powers):
    """A unit's circuits: each big piece of equipment its own, then the kitchens' outlets, the others, the lights, the
    emergency lights — a room's points together, by how many points and how much power a circuit takes. types: {kind:
    (points at the most, W at the most)}; powers: {a point's kind: W}."""
    chunks = {"kitchen": [], "outlets": [], "lighting": [], "emergency": []}
    watts = {k: powers.get(p.kind, 0.0) for k, p in enumerate(plan.points)}
    for room in _order([r for r in rooms if r.unit == unit], start):
        here = [(k, p.kind) for k, p in enumerate(plan.points) if p.room == room.id and p.kind != "board"]
        here += [(t.id, t.kind) for t in room.there if not t.circuit and t.kind != "board"]
        watts.update({t.id: powers.get(t.kind, 0.0) for t in room.there})
        small = []
        for x in room.loads:
            watts[x.id] = x.power
            if x.own or x.power >= OWN_CIRCUIT:
                plan.circuits.append(Circuit("hvac" if x.kind == "hvac" else "appliance", unit, [x.id], room.storey, [room.id]))
            else:
                small.append(x.id)
        lit = [k for k, kind in here if kind == "light" or kind.startswith("switch")]
        top = [k for k, kind in here if kind == "outlet_counter"]
        low = [k for k, kind in here if kind in ("outlet", "outlet_double", "junction_box")]
        if room.use in ("cozinha", "copa"):             # (a kitchen's outlets are the kitchen's, all of them)
            top, low, small = top + low + small, [], []
        for kind, points in (("kitchen", top), ("outlets", low + small), ("lighting", lit),
                             ("emergency", [k for k, kind in here if kind == "emergency_light"])):
            if points:
                chunks[kind].append((room, points))
    for kind, rows in chunks.items():
        real = "lighting" if kind == "emergency" else kind
        for some in _pack(rows, *types[real], watts):
            if not all(watts.get(x, 0.0) <= 0.0 for _r, points in some for x in points):    # (switches alone: no load)
                plan.circuits.append(Circuit(real, unit, [x for _r, points in some for x in points], some[0][0].storey,
                                             [r.id for r, _p in some]))


# ---------------------------------------------------------------- all of it

def layout(rooms, what="all", density="usual", lumens=None, types=None, powers=None, boards=None, dropped=(), wiring=True):
    """The Plan of a building's electrical points. rooms: every Room, with what is in it and stays; density: DENSITY's key;
    lumens: {"panel": lm, "downlight": lm} of a luminaire, when the architect says; types, powers: `circuits`'; boards:
    {unit: [(a board's id, its (x, y), its storey)]} of those that stay; dropped: Plan.dropped; wiring: the boards and the
    circuits too."""
    plan, uses = Plan(dropped=list(dropped)), {r.id: r.use for r in rooms}
    plan.left_out = sum(1 for kind, _storey, _at in dropped if asked(kind, what))
    for room in rooms:
        if left_alone(room):
            continue
        walls = Walls(room)
        if what in ("all", LIGHTS):
            _light(plan, room, walls, uses, lumens or {})
        if what in ("all", OUTLETS) and room.use not in NO_OUTLETS:
            _outlets(plan, room, walls, uses, density)
    if wiring:
        _wire(plan, rooms, types, powers or {}, boards or {})
    return plan


def asked(kind, what):
    """Whether a point of this kind is of what is being made ("all" | OUTLETS | LIGHTS; None: nothing is)."""
    light = kind == "light" or kind.startswith("switch")
    return what == "all" or (what is not None and (kind == "board" or light == (what == LIGHTS)))


def left_alone(room):
    """Whether a room gets no points: outside, or too small to be one."""
    return room.use in NO_POINTS or not room.sides or room.polygon.area < SHAFT


def still(there, places):
    """(0.736) The places in the list that none of those there (points, the program's own that stay) is for: each is for the nearest one no
    other took."""
    left, taken, given = set(range(len(places))), set(), sorted((math.dist(p, at), k, i) for k, p in enumerate(there) for i, at in enumerate(places))
    for _far, k, i in given:
        if k not in taken and i in left:
            taken.add(k)
            left.discard(i)
    return sorted(left)


def _light(plan, room, walls, uses, lumens):
    """A room's lights and their switches. The architect's own light: the room is lit as he wants it, and so its switches. (0.736) One of the
    program's that he locked or moved is one of those it puts there: the others stay."""
    lamps, handles = [t for t in room.there if t.kind == "light"], [t for t in room.there if t.kind.startswith("switch")]
    lit, commands = [t.id for t in lamps], [t.id for t in handles]
    if all(t.ours for t in lamps):
        lamp = lamp_of(room.use)
        places = [at for at in lights(room, lumens.get(lamp, 0.0)) if not (lamps and plan.gone("light", room.storey, at))]
        for k in still([x.at for x in lamps], places):
            lit.append(plan.add(Made("light", room.id, room.storey, places[k], None, 0.0, "light", lamp, room.unit)))
        lit = [k for k in lit if k is not None]
    if all(t.ours for t in handles) and lit:
        doors, spots = command_doors(room, uses), []
        waiting = doors
        if handles:
            where = [(door, beside(walls, door, HEIGHTS["switch"], HALF["switch"])) for door in doors]
            where = [(door, tuple(_p(*got))) for door, got in where if got is not None]
            waiting = [where[k][0] for k in still([x.at for x in handles], [at for _door, at in where])]
        for door in waiting:
            got = beside(walls, door, HEIGHTS["switch"], HALF["switch"])
            if got is not None:
                spots.append(walls.take(got[0], got[1], "switch", HEIGHTS["switch"]))
        kind = "switch_two_way" if len(spots) + len(handles) > 1 else "switch"
        for at, inward in spots:
            commands.append(plan.add(Made(kind, room.id, room.storey, at, inward, HEIGHTS["switch"], "door", "", room.unit)))
        if not spots and not handles:
            plan.notes.append(("no_switch" if doors else "no_door", {"room": room.id}))
        commands = [k for k in commands if k is not None]
    if lit and commands:
        plan.groups.append((commands, lit))


def _outlets(plan, room, walls, uses, density):
    made = Outlets(plan, room, density)
    made.walls = walls
    made.furniture()
    if room.use in ("cozinha", "copa"):
        made.counter()
    if room.use == "sanitario" or any(t.category in ("bathing", "basin") for t in room.things):
        made.basin()
    else:
        doors = command_doors(room, uses)
        if doors:
            made.by_door(doors[0])
        if room.use not in ONE_BY_DOOR:
            made.along()
        made.cabinet()
        if room.use in ("quarto", "estar", "refeicoes") + WORK and not any(t.category for t in room.things):
            plan.notes.append(("no_furniture", {"room": room.id}))
    for thing in made.missed:
        plan.notes.append(("no_place", {"room": room.id, "thing": thing}))


def _wire(plan, rooms, types, powers, boards):
    for unit in sorted({r.unit for r in rooms}):
        mine = [r for r in rooms if r.unit == unit]
        if not any(p.unit == unit for p in plan.points) and \
                not any(r.loads or [t for t in r.there if not t.circuit and t.kind not in DATA] for r in mine):
            continue
        there = boards.get(unit) or []
        if there:
            start = there[0][1]
            plan.boards[unit] = [(guid, storey) for guid, _at, storey in there]
        else:
            got = board_place(mine, plan.points)
            if got is None:
                plan.notes.append(("no_board_place", {"unit": unit}))
                start = tuple(mine[0].polygon.centroid.coords[0])
            else:
                room, side, t = got
                at = tuple(float(v) for v in _p(side, t))
                k = plan.add(Made("board", room.id, room.storey, at, tuple(float(v) for v in side.inward),
                                  HEIGHTS["board"], "board", "", unit))
                start = at
                if k is not None:
                    plan.boards[unit] = [(k, room.storey)]
                else:
                    plan.notes.append(("board_dropped", {"unit": unit}))
        circuits(plan, rooms, unit, start, types, powers)


def axis_of(rooms):
    """The building's own direction in plan: that of its longest wall."""
    sides = [s for r in rooms for s in r.sides]
    return tuple(float(v) for v in max(sides, key=lambda s: round(s.length, 3)).along) if sides else (1.0, 0.0)


def expected_length(start, points, axis):
    """The length (m) a circuit's conduit is expected to have, with none drawn: from `start` (x, y, z) to each of `points`
    [((x, y, z), the level the conduits run at there)] in turn, the nearest not yet reached first — up to that level,
    across square to the building (`axis`: longer than straight across, never less) and down."""
    left, here, total = list(points), start, 0.0
    ax = np.asarray(axis, float)
    while left:
        nxt = min(left, key=lambda q: (round(math.dist(q[0][:2], here[:2]), 6), q))
        left.remove(nxt)
        to, level = nxt
        d = np.subtract(to[:2], here[:2])
        total += abs(level - here[2]) + abs(float(d @ ax)) + abs(float(d[0] * ax[1] - d[1] * ax[0])) + abs(level - to[2])
        here = to
    return total


def board_of(plan, circuit):
    """The board a circuit is on: its unit's on its own storey, else the first; None: it has none."""
    found = plan.boards.get(circuit.unit) or []
    return next((b for b, storey in found if storey == circuit.storey), found[0][0] if found else None)


# ---------------------------------------------------------------- those that are there

def _off(room, point):
    """Whether there is no wall behind a point that is on one: it is in the air, or inside the wall."""
    if room.walls is None or point.inward is None:
        return False
    walls, at = room.walls.buffer(-0.10), Point(*point.at)      # (they come with 10 cm more all round)
    return walls.distance(at) > OFF_WALL or walls.buffer(-OFF_WALL / 2).contains(at)


def faults(room, kinds=("outlet", "outlet_double", "outlet_counter", "switch", "switch_two_way")):
    """[(code, point id, what is over it)] of the outlets and switches in a room (kinds: 0.733), whoever made them: "off"
    (0.728) — with its wall no longer behind it —, "leaf" — a switch an open door covers —, "hidden" — behind something that
    stands in front of it —, "wet" — in a bath's or shower's zone."""
    walls, out = Walls(room), []
    for t in room.there:
        if t.kind not in kinds:
            continue
        at = np.asarray(t.at, float)
        side = next((s for s in room.sides if abs(float(np.dot(at - s.p, s.inward))) < 0.12
                     and -0.02 <= float(np.dot(at - s.p, s.along)) <= s.length + 0.02
                     and (t.inward is None or float(np.dot(t.inward, s.inward)) > 0.9)), None)
        if (side is None or abs(float(np.dot(at - side.p, side.inward))) > OFF_WALL) and _off(room, t):
            out.append(("off", t.id, None))
            continue
        if side is None:
            continue
        x = float(np.dot(at - side.p, side.along))

        def over(poly, reach=TALL):
            got = _hit(side, poly, reach)
            return got is not None and got[0] + 0.01 < x < got[1] - 0.01
        thing = next((g for g in room.things if not g.light and g.base < t.height + 0.05 and g.top > t.height - 0.05
                      and over(g.polygon)), None)
        if thing is not None:
            out.append(("hidden", t.id, thing.id))
        elif t.kind.startswith("switch") and any(over(p) for p in walls.leaves):
            out.append(("leaf", t.id, None))
        if any(p.distance(Point(*at)) < WET - 0.01 for p in walls.wet):
            out.append(("wet", t.id, None))
    return out
