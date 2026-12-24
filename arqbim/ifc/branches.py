"""Connect to the network (0.142, Phase 6, step 3: «ligar à rede, ramal automático»): each free outlet of a sanitary
fixture (its drain, its cold and hot water) gets its branch to the nearest pipe of its system — a drain to the
collector or the stack (sewage or waste water), falling 2 %, ending on it with a tee; the water from the cold /
hot water pipe, up or down from it and across to the fixture. A short piece leaves the outlet the way it points
(into the wall, under the floor) before the branch turns. Its level run goes round the columns and pad footings on
its way, with square bends (0.199, core/routing) — a drain's are elbows (0.737: ifc/services.join_run)."""

import math

import ifcopenshell.util.element
import numpy as np

from ..core import branch_clear, routing
from ..core.appliances import RAIN_TANK
from . import catalog
from .services import COLLAR, GENTLE_DEG, LEAST_STRAIGHT, MIN_PIECE, SHORT, TIGHT, elbow, elbow_most, elbow_round, elbow_takes
from .systems import SYSTEMS

DRAIN_SLOPE = 0.02          # a drain branch falls this much towards the network
LEAST_FALL = 0.01           # (0.750, 0.752) …and one put again where it was, or that turned, no less than this: TO CONFIRM
OUT = 0.10                  # m: out of the outlet the way it points, before turning
CLEAR = 0.05                # m (0.199): between a branch and a column it goes round
LEAN = 1.2                  # (0.737) fall over run of the piece a drain goes down by where it has no room to go straight down
BESIDE = 0.08               # m (0.729): a water pipe nearer than this to an inlet leaves no room to come down and turn in to it
SPECS = {"sewage": "tubo_100", "waste": "tubo_50", "rain": "tubo_100", "cold": "tubo_25", "hot": "tubo_25",
         "gas": "gas_cobre_15",                                            # (gas: 0.198, a gas hob's)
         "reuse": "agua_25"}                                               # (0.743: a garden tap's)
WATER = ("cold", "hot")     # (0.749) the systems whose branches are laid clear of one another and of what stands by
UNDER_WATER = 0.40          # m (0.749): a drain that goes by under its fixture's taps may go down this much more to find room on its stack
AROUND = 0.04               # m (0.749): a pipe that ends in a fitting reaches this much into it
NETWORKS = {"sewage": ("sewage", "waste"), "waste": ("waste", "sewage"), "rain": ("rain",), "cold": ("cold",),
            "hot": ("hot",), "gas": ("gas",), "reuse": ("reuse",)}  # (the systems a branch of each may join, the first best)


class BranchMixin:
    keep_off = ()               # (0.728) [(the axis of an upright pipe (2,), its radius)] a branch being made goes round

    def _branch_target(self, key, start, storey, leave=(), only=None, drop=0.0, inlet=None):
        """The nearest point, with room for a tee, on a pipe of a network a branch of system `key` may join, from
        `start` (3,): (its GlobalId, the point (3,)) — a drain only to a point lower than it can fall to — or None.
        only (0.148): the pipes it may join (None: any). drop (0.728): how much lower than its own fall takes it a drain
        may come into a stack, where another one is in its way there: with just the room its tee needs. inlet (0.729): where
        a water branch goes in — not from right BESIDE it, whose drop would stop short of it (one right over it does): (0.752) a little
        farther along that pipe, while there is some of it."""
        drain = SYSTEMS[key][4]
        width = max(catalog.BY_KEY[SPECS[key]].profile[:2])
        tight = width / 2 + COLLAR + MIN_PIECE + 0.005 if drop else None
        best, lower = None, 0.0
        for rank, system in enumerate(NETWORKS.get(key, ())):
            for e in self.file.by_type("IfcPipeSegment"):
                g, lower = e.GlobalId, 0.0
                if g in leave or (only is not None and g not in only) or self.kind_of(g) != "pipe" \
                        or self.system_of(g) != system:
                    continue
                s, end, _z = self.segment_params(g)
                d = end - s
                length, run = float(np.linalg.norm(d)), float(np.linalg.norm(d[:2]))
                margin = max(self._size(e)) + 2 * COLLAR + MIN_PIECE
                if run < 1e-6:                                     # a stack: where the branch reaches it
                    gap = float(np.linalg.norm(s[:2] - start[:2]))
                    z = float(start[2]) - (DRAIN_SLOPE * gap if drain else 0.0)
                    lo, hi = sorted((float(s[2]), float(end[2])))
                    margin = tight or margin
                    if drain and hi - margin < z <= hi - margin + drop:
                        lower = z - (hi - margin)
                        if MIN_PIECE <= lower < _down(width) and z - _down(width) >= lo + margin:
                            lower = _down(width)                   # (0.737: enough to go down there by two elbows)
                        z -= lower
                    if not lo + margin <= z <= hi - margin:
                        continue
                    point = np.array((s[0], s[1], z))
                else:
                    if self.storey_of(g) != storey:
                        continue
                    k = float(np.dot(start[:2] - s[:2], d[:2])) / run ** 2
                    k = min(max(k, margin / length), 1.0 - margin / length)
                    if margin / length > 1.0 - margin / length:
                        continue                                   # (too short for a tee)
                    point = s + d * k
                    gap = float(np.linalg.norm(point[:2] - start[:2]))
                    if drain and float(point[2]) > float(start[2]) - 0.005:
                        continue                                   # (higher than the outlet: it cannot fall to it)
                    if inlet is not None and not drain and 0.005 < float(np.linalg.norm((point - inlet)[:2])) < BESIDE:
                        k = _beside(s, d, k, inlet, margin / length)
                        if k is None:
                            continue
                        point = s + d * k
                        gap = float(np.linalg.norm(point[:2] - start[:2]))
                key_ = (rank, round(gap, 6), lower)
                if best is None or key_ < best[0]:
                    best = (key_, g, point)
        return None if best is None else (best[1], best[2])

    def _same_place(self, key, out, point, only=None):
        """(0.752) (the pipe's GlobalId, the point) where a drain came into an upright pipe, while it still falls from `out` to it and there
        is room there — as well as for the two elbows it goes down by, when it is now much lower —; None."""
        width, run = max(catalog.BY_KEY[SPECS[key]].profile[:2]), math.dist(out[:2], point[:2])
        margin = width / 2 + COLLAR + MIN_PIECE + 0.005
        if float(out[2] - point[2]) < LEAST_FALL * run - 1e-6 or run < BESIDE \
                or MIN_PIECE <= float(out[2] - point[2]) - DRAIN_SLOPE * run < _down(width):
            return None
        for g in sorted(only) if only is not None else [e.GlobalId for e in self.file.by_type("IfcPipeSegment")]:
            if self.kind_of(g) != "pipe" or self.system_of(g) not in NETWORKS[key]:
                continue
            a, b, _z = self.segment_params(g)
            if float(np.linalg.norm((b - a)[:2])) < 1e-6 and math.dist(a[:2], point[:2]) < 0.005 \
                    and min(a[2], b[2]) + margin <= point[2] <= max(a[2], b[2]) - margin:
                return g, np.array((a[0], a[1], point[2]), float)
        return None

    def connect_fixture(self, guid, lang="pt", changed=None, only=None, split=None, drop=0.0, aims=None):
        """Each free outlet of the fixture `guid` with a system (drain, cold, hot) gets its branch to the network
        (see the module). changed: a list the pipes split by a tee are added to; only (0.148): a set of the pipes it
        may join (the pieces a tee splits off them join it); split (0.723): a dict told each piece split off -> the
        pipe it was part of; drop: _branch_target's; aims (0.752): {an outlet's name: where on its stack its drain came in}: there again,
        while it falls to it. Returns [(outlet's name, its system's key, the
        GlobalId of the pipe joined, or None: no network for it)]."""
        report = []
        if self.is_supply(guid) or self.gas_params(guid) is not None \
                or self._params(self.by_guid(guid)).get("Aparelho") == RAIN_TANK:      # (0.730: the water goes through a tank or a pump, in and out:
            return report                              #  it is no fixture to be hung on the nearest pipe; 0.743: nor is the rainwater's)
        storey = self.storey_of(guid)
        ports = [(p, self.port_system(p)) for p in self.ports(guid) if self.connected(p) is None and (p.PredefinedType or "") == "PIPE"]
        ports = sorted((v for v in ports if v[1] in SPECS), key=lambda v: (not SYSTEMS[v[1]][4], v[1], v[0].Name or ""))  # (its drain first: 0.749)
        places, aims = aims or {}, None
        for port, key in ports:
            at = self._placement_si(port)[:3, 3].copy()
            way = self.port_way(port)
            out = at + way * OUT
            if key in WATER and aims is None:
                aims = self._water_aims([v for v in ports if v[1] in WATER], storey, only)
            again = self._same_place(key, out, places[port.Name], only) if SYSTEMS[key][4] and port.Name in places else None
            target = aims[port.id()] if key in WATER else again or self._branch_target(key, out, storey, only=only, drop=drop, inlet=at)
            if target is not None and SYSTEMS[key][4] and self._by_its_water(guid, key, out, target[1]):
                under = out - (0.0, 0.0, _down(max(catalog.BY_KEY[SPECS[key]].profile[:2])) + 0.005)
                for more in sorted({drop, UNDER_WATER}):            # (as far down the stack as it takes, when others come in to it there)
                    lower = self._branch_target(key, under, storey, only=only, drop=more)
                    if lower is not None and math.dist(lower[1][:2], target[1][:2]) < 0.005:
                        target = lower
                        break
            if target is None:
                report.append((port.Name, key, None))
                continue
            main, point = target
            if changed is not None and main not in changed:
                changed.append(main)
            spec = catalog.BY_KEY[SPECS[key]]
            self._last_rest = None
            made = self._make_branch(spec, port, at, out, main, point, SYSTEMS[key][4], storey, lang)
            if made is None:                       # (0.728: no room for its tee: none is left loose, and it is told)
                report.append((port.Name, key, None))
                continue
            self.set_system(made, key, lang)
            if only is not None and getattr(self, "_last_rest", None):
                only.add(self._last_rest)              # (the piece its tee split off the main: still a main)
            if split is not None and getattr(self, "_last_rest", None):
                split[self._last_rest] = main
            report.append((port.Name, key, main))
        return report

    def _by_its_water(self, guid, key, out, point):
        """(0.749) Whether a fixture's drain, gone straight from its outlet to a stack right beside it, goes through where its own water comes in: it goes
        down in the wall first, and by under it."""
        a, b, radius = np.asarray(out, float), np.asarray(point, float), max(catalog.BY_KEY[SPECS[key]].profile[:2]) / 2
        for port in self.ports(guid):
            system = self.port_system(port)
            if system in WATER:
                at, there = self._placement_si(port)[:3, 3], self.connected(port)
                inlet = at, at - self.port_way(port) * OUT          # (the last of what comes in to it)
                pipe = self.owner_of(there) if there is not None else None
                if pipe is not None and pipe.is_a("IfcPipeSegment"):            # (0.752: it is there already: from the side it comes in by)
                    inlet = at, max(self.segment_params(pipe.GlobalId)[:2], key=lambda p: math.dist(p, at))
                if float(branch_clear.gaps(a, b, *inlet)) < radius + max(catalog.BY_KEY[SPECS[system]].profile[:2]) / 2 + branch_clear.HIT:
                    return True
        return False

    def _water_aims(self, ports, storey, only):
        """(0.749) Where each of the water branches of a fixture leaves its pipe: {port's id: (that pipe's GlobalId, the point (3,)) or None} — the
        nearest, or the nearest from where they go neither through one another nor through the pipes that stand by (core/branch_clear)."""
        aims, wants, whose = {}, [], []
        for port, key in ports:
            at = self._placement_si(port)[:3, 3].copy()
            aims[port.id()] = target = self._branch_target(key, at + self.port_way(port) * OUT, storey, only=only, inlet=at)
            if target is None:
                continue
            s, end, _z = self.segment_params(target[0])
            d, size = end - s, max(self._size(self.by_guid(target[0])))
            if float(np.linalg.norm(d[:2])) < 1e-6:                 # (from an upright one: at the inlet's height, no other place)
                continue
            wants.append(branch_clear.Want(at, target[1], d / float(np.linalg.norm(d)), max(catalog.BY_KEY[SPECS[key]].profile[:2]) / 2,
                                          beside=BESIDE))
            whose.append((port.id(), key, size + 2 * COLLAR + MIN_PIECE, {}))
        if not wants:
            return aims
        for g, system, (a, b), (c, d), r in self._pipes_beside(wants):
            for want, (_id, key, margin, mains) in zip(wants, whose):
                if system != key or abs(float(a[2] - b[2])) > 0.02 or abs(float(a[2] - want.point[2])) > 0.05:
                    want.pipes.append((c, d, r))
                    continue                                        # (its own pipe, and those of its system at that height: it leaves one of them —
                off = [v - want.point for v in (a, b)]              #  a piece of the same line, on the other side of another's tee, as good)
                if all(float(np.linalg.norm(v - want.way * float(np.dot(v, want.way)))) < 0.002 for v in off) \
                        and (only is None or g in only) and self.storey_of(g) == storey:
                    low, high = sorted(float(np.dot(v, want.way)) for v in off)
                    if low + margin <= high - margin:
                        mains[g] = low + margin, high - margin
                        want.spans.append(mains[g])
        for want, (port, _key, _margin, mains), move in zip(wants, whose, branch_clear.choose(wants)):
            if move:
                main = next(g for g, (low, high) in sorted(mains.items()) if low - 1e-9 <= move <= high + 1e-9)
                aims[port] = main, want.point + want.way * move
        return aims

    def _pipes_beside(self, wants):
        """(0.749) [(its GlobalId, its system, its ends, those with what it reaches into the fittings there, its radius)] of the pipes a branch could go
        through on its way."""
        reach = branch_clear.REACH + 0.15
        spots = np.array([p[:3] for w in wants for p in (w.at, w.point)], float)
        low, high, out = spots.min(0) - (reach, reach, 0.10), spots.max(0) + (reach, reach, 0.10), []
        for e in self.file.by_type("IfcPipeSegment"):
            if self.kind_of(e.GlobalId) != "pipe":
                continue
            a, b, _z = self.segment_params(e.GlobalId)
            if (np.maximum(a, b) < low).any() or (np.minimum(a, b) > high).any():
                continue
            way, ends = (b - a) / max(float(np.linalg.norm(b - a)), 1e-9), [self.connected(p) for p in self.ports(e.GlobalId)[:2]]
            into = [AROUND if p is not None and self.owner_of(p).is_a("IfcPipeFitting") else 0.0 for p in ends] + [0.0, 0.0]
            out.append((e.GlobalId, self.system_of(e.GlobalId), (a, b), (a - way * into[0], b + way * into[1]), max(self._size(e)) / 2))
        return out

    def _piece(self, spec, a, b, lang, storey, like=None):
        """One pipe a → b (3D)."""
        word = "Tubo" if lang == "pt" else "Pipe"
        name = "{} {}".format(word, self.count("IfcPipeSegment") + 1)
        return self.add_segment(spec, a[:2], b[:2], float(a[2]), name, lang, storey=storey, end_z=float(b[2]),
                                x_dir=self._across(like) if like else None).GlobalId

    def _make_branch(self, spec, port, at, out, main, point, drain, storey, lang):
        """The pieces of one branch, joined, its outlet's end connected, its network's end on `main` by a tee.
        A drain runs from the outlet to the network; water from the network to the outlet. Returns their ids
        (and their fittings'), or None: there was no room for the tee, and nothing of it is left."""
        made = []
        join = lambda a, b: made.extend(self.join_run(a, b, lang, drain))        # noqa: E731
        if drain:
            start = out
            reach = float(np.linalg.norm((point - out)[:2])) + routing.MAX_DETOUR     # (its run: no higher than this)
            lo, hi = float(point[2]), min(float(out[2]), float(point[2]) + DRAIN_SLOPE * reach)
            way, most = self._branch_way(spec, out, point, lo, hi, last_along=True, drain=True)
            way, point = self._wye_end(spec, way, main, point, lo, hi)
            gap = _length(way)
            low = float(point[2]) + DRAIN_SLOPE * gap               # (down there first, then at 2 % to it)
            pieces = [(at, out)]
            if float(out[2]) - low >= MIN_PIECE:
                start = np.array((out[0], out[1], low))
                size, first = max(spec.profile[:2]), np.asarray(way[1], float)[:2] - np.asarray(way[0], float)[:2]
                along = (float(out[2]) - low) / (LEAN - DRAIN_SLOPE)
                if float(np.linalg.norm((out - at)[:2])) < 1e-6:    # (0.737: an outlet that points down: one pipe down there)
                    pieces = [(at, start)]
                else:
                    if float(out[2]) - low < _down(size) and float(np.linalg.norm(first)) >= along + 2 * size + MIN_PIECE:
                        on = out[:2] + first / float(np.linalg.norm(first)) * along     # (too little for two elbows, one on the
                        start[:] = on[0], on[1], low - DRAIN_SLOPE * along              # other: down at a slant, the way it goes)
                        way = [on] + list(way[1:])
                    pieces.append((out, start))
            last = None
            for a, b in pieces:
                g = self._piece(spec, a, b, lang, storey, like=last)
                made.append(g)
                if last is None:
                    self.connect_to_port(g, port, at_end=False)
                else:
                    join(last, g)
                last = g
            if len(pieces) == 1:
                way = self._along_wall(spec, at, out, way, lo, hi)
                s, end, _z = self.segment_params(main)
                if float(np.linalg.norm((end - s)[:2])) < 1e-6:     # (its fall kept: a few millimetres lower on the stack)
                    point = np.array((point[0], point[1], float(point[2]) - DRAIN_SLOPE * max(_length(way) - gap, 0.0)))
            run, pieces = None, _level_run(way, start, point)
            for k, (a, b) in enumerate(pieces):
                piece = self._piece(spec, a, b, lang, storey, like=last)
                made.append(piece)
                limits = [] if run is None or most is None else [most]
                if k == len(pieces) - 1:
                    limits.append(self._before_tee(main, a, b))
                made.extend(self.join_run(last, piece, lang, drain, min(limits, default=None)))
                run = last = piece
            tee = self.add_tee(main, run, lang)
        else:                                      # (water: from the network down / up to the inlet's height, then
            pieces = []                            # straight in to it — 0.148: not through the wall)
            corner = np.array((point[0], point[1], at[2]))
            if abs(float(point[2]) - float(at[2])) >= MIN_PIECE:
                pieces.append((point, corner))
                start = corner
            else:
                start = np.array((point[0], point[1], point[2]))
            if float(np.linalg.norm((at - start)[:2])) >= MIN_PIECE or not pieces:
                way, _most = self._branch_way(spec, start, at, float(start[2]), float(at[2]), first_along=not pieces,
                                              last_along=True)       # (into the inlet head on)
                pieces.extend(_level_run(way, start, at))
            last = None
            for a, b in pieces:
                g = self._piece(spec, a, b, lang, storey, like=last)
                made.append(g)
                if last is not None:
                    join(last, g)
                last = g
            tee = self.add_tee(main, made[0], lang)
            if tee is not None:
                self.connect_to_port(last, port)
        made = [g for g in made if g]
        if tee is None:
            self.remove(made)
            return None
        return made + [tee]

    def _branch_way(self, spec, a, b, lo, hi, first_along=False, last_along=False, drain=False):
        """The way in plan (0.199) of a branch's level run a → b, between the heights lo and hi: round the columns
        and pad footings on the straight line (core/routing), with room for its bends — or straight. (The way, the most its
        elbows may take of each run, or None: as much as they do.)"""
        size = max(spec.profile[:2])
        near, short = size / 2 + CLEAR, 2 * size + MIN_PIECE

        def go(clear, least):
            boxes = self._branch_obstacles(min(lo, hi) - size / 2, max(lo, hi) + size / 2, clear)
            return routing.route(a[:2], b[:2], boxes, min_run=least, first_along=first_along, last_along=last_along) if boxes else None
        way, most = go(near, short), None
        if drain and way and len(way) > 2:                          # (0.737: an elbow cuts the corner it turns: farther round it,
            wide = go(elbow_round(size, CLEAR), 2 * elbow_takes(size) + MIN_PIECE)      # or a smaller one)
            way, most = (wide, None) if wide else (way, elbow_most(size, near))
        return way or [np.asarray(a, float)[:2], np.asarray(b, float)[:2]], most

    def _before_tee(self, main, a, b):
        """(0.737) m: what an elbow may take of a branch's last pipe a → b, for the tee it ends in on `main` to have its room."""
        s, end, _z = self.segment_params(main)
        long = float(np.linalg.norm(b - a))
        sine = float(np.linalg.norm(np.cross((b - a) / max(long, 1e-9), (end - s) / np.linalg.norm(end - s))))
        return long - (max(self._size(self.by_guid(main))) / 2 / max(sine, 0.1) + COLLAR) - MIN_PIECE - 1e-6

    def _along_wall(self, spec, at, out, way, lo, hi):
        """(0.737) A drain's way (plan) that leaves its outlet into the wall behind and comes back out to where it goes — a WC
        beside its stack — turning there too sharply for an elbow: along the wall first, then at 45° out of it, or as near to
        that as there is room for. Unchanged when the elbow goes in, or there is no room for this either."""
        size, d = max(spec.profile[:2]), (out - at)[:2]
        a, b = np.asarray(way[0], float)[:2], np.asarray(way[1], float)[:2]
        depth, long = float(np.linalg.norm(d)), float(np.linalg.norm(b - a))
        if depth < 1e-6 or long < 1e-6:
            return way
        d = d / depth
        turn = np.arccos(np.clip(float(np.dot(b - a, d)) / long, -1.0, 1.0))
        if np.degrees(turn) < 90.0 or elbow(size, float(turn), depth - SHORT, depth - SHORT) is not None:
            return way
        back = -float(np.dot(b - a, d))                             # (how far out of the wall it goes, and along it)
        side = b - a + d * back
        far = float(np.linalg.norm(side))
        if far < 1e-6:
            return way
        boxes = self._branch_obstacles(lo - size / 2, hi + size / 2, size / 2 + CLEAR)
        least = _down(size)
        for first in sorted({max(far - back, least), min(least, far), far}, key=lambda s: abs(far - back - s)):
            corner, leg = a + side / far * first, float(np.hypot(far - first, back))
            turn, half = float(np.arctan2(back, far - first)), (first - SHORT) / 2
            one = elbow(size, np.pi / 2, min(depth - SHORT, half), min(depth - SHORT, half))
            if first < 1e-6 or first > far + 1e-9 or one is None:
                continue
            on = min(first - one[2], leg)                           # (what is left for the other turn: an elbow, or a bend)
            room = min(first - one[2] - SHORT, (leg - SHORT) / 2)
            if np.degrees(turn) > GENTLE_DEG and elbow(size, turn, room, room) is None \
                    or np.degrees(turn) <= GENTLE_DEG and on - MIN_PIECE < size / 2 * np.tan(turn / 2):
                continue
            if not routing.blocked(a, corner, boxes) and not routing.blocked(corner, b, boxes):
                return [way[0], corner] + list(way[1:])
        return way

    def _wye_end(self, spec, way, main, point, lo, hi):
        """(0.200) A drain's way (plan) ending square on its main, made to end at 45° pointing down the main (a
        wye): the last run turns a leg (2 diameters + 5 cm) before the main and meets it that far downstream — or, a
        branch with one short run, goes at 45° all the way. Unchanged on a stack, with no room on the main, or an obstacle in the
        way. Returns (the way, the point on the main)."""
        sm, endm, _z = self.segment_params(main)
        d = endm - sm
        length, run = float(np.linalg.norm(d)), float(np.linalg.norm(d[:2]))
        if run < 1e-6:
            return way, point                                       # (a stack: square)
        dm = d / length
        flow = dm if float(endm[2]) <= float(sm[2]) + 1e-9 else -dm  # (down the main: its lower end, or as drawn)
        size = max(spec.profile[:2])
        leg, need = 2 * size + MIN_PIECE, elbow_takes(size) + size / 2 + MIN_PIECE       # (an elbow before it, a bend of 45° after)
        p, q = np.asarray(way[-1], float), np.asarray(way[-2], float)
        last = float(np.linalg.norm(p - q))
        if last - leg >= need:
            head = way[:-1] + [p + (q - p) / last * leg]
        elif len(way) == 2 and last >= need:
            leg, head = last, way[:-1]
        else:
            return way, point
        end = np.asarray(point, float) + flow * leg / float(np.linalg.norm(flow[:2]))
        k = float(np.dot(end - sm, dm))
        margin = max(self._size(self.by_guid(main))) + size / 2 / np.sin(np.radians(45.0)) + COLLAR + MIN_PIECE
        if not margin <= k <= length - margin:
            return way, point
        end = sm + dm * k
        boxes = self._branch_obstacles(lo - size / 2, hi + size / 2, size / 2 + CLEAR)
        if routing.blocked(head[-1], end[:2], boxes):
            return way, point
        return head + [end[:2]], end

    def _branch_obstacles(self, lo, hi, grow):
        """The boxes in plan (4 corners each, grown by `grow`) of the columns and pad footings between the heights
        lo and hi: what a branch goes round (0.199); (0.728) and the stacks it is told to keep off (keep_off)."""
        out = [_box(at, (1.0, 0.0), half + grow, half + grow) for at, half in getattr(self, "keep_off", None) or ()]
        for e in self.file.by_type("IfcColumn"):
            try:
                centre, x, (ha, hb), base, top = self.column_box(e.GlobalId)
            except Exception:                              # (one not made by this program: no section of ours)
                continue
            if base < hi and top > lo:
                out.append(_box(centre, x, ha + grow, hb + grow))
        for e in self.file.by_type("IfcFooting"):
            if ifcopenshell.util.element.get_predefined_type(e) != "PAD_FOOTING":     # (its type says)
                continue
            try:
                centre, x, length, width, top = self.footing_params(e.GlobalId)
            except Exception:
                continue
            if float(self.placement(e.GlobalId)[2, 3]) < hi and top > lo:
                out.append(_box(centre, x[:2], length / 2 + grow, width / 2 + grow))
        return out


def _beside(s, d, k, inlet, least):
    """(0.752) How far along a pipe — from s, d its length; 0…1, `least` from its ends — the nearest to k that is BESIDE or more from the inlet in plan;
    None: nowhere on it."""
    run = float(np.linalg.norm(d[:2]))
    way, off = d[:2] / run, (s - inlet)[:2]
    foot = -float(np.dot(off, way))                                 # (m along it, by the inlet)
    across = float(np.linalg.norm(off + way * foot))
    away = math.sqrt(max(BESIDE ** 2 - across ** 2, 0.0)) + 0.001
    found = [v for v in ((foot - away) / run, (foot + away) / run) if least <= v <= 1.0 - least]
    return min(found, key=lambda v: abs(v - k), default=None)


def _box(centre, x, half_x, half_y):
    """The 4 corners in plan of a box centred on `centre`, its x direction `x`."""
    x = np.asarray(x, float)[:2]
    x = x / np.linalg.norm(x)
    y = np.array((-x[1], x[0]))
    c = np.asarray(centre, float)[:2]
    return np.array([c + x * i * half_x + y * j * half_y for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))])


def _down(size):
    """(0.737) m: the least fall a drain of this diameter goes straight down by: an elbow at each end of it, as small as can be."""
    return 2 * elbow_takes(size, radius=TIGHT * size, piece=LEAST_STRAIGHT) + SHORT + 0.002


def _length(way):
    return sum(float(np.linalg.norm(np.asarray(q) - np.asarray(p))) for p, q in zip(way, way[1:]))


def _level_run(way, start, end):
    """The pieces (a, b) 3D of a run along `way` (plan) from `start` to `end`: its height going from one's to the
    other's evenly along it (a drain's slope)."""
    total = _length(way)
    if total < 1e-9:
        return [(np.asarray(start, float), np.asarray(end, float))]
    z0, z1 = float(start[2]), float(end[2])
    pieces, done = [], 0.0
    for p, q in zip(way, way[1:]):
        step = float(np.linalg.norm(np.asarray(q) - np.asarray(p)))
        a = np.array((p[0], p[1], z0 + (z1 - z0) * done / total))
        done += step
        b = np.array((q[0], q[1], z0 + (z1 - z0) * done / total))
        pieces.append((a, b))
    pieces[0] = (np.asarray(start, float), pieces[0][1])
    pieces[-1] = (pieces[-1][0], np.asarray(end, float))
    return pieces
