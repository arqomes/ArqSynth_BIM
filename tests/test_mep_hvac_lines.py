"""0.754 — the air conditioning's lines: the way found through a building in three dimensions (arqbim/core/mep/space.py), the rules of each kind
of line (core/mep/hvac_lines.py) and all of it on a project (model/mep_hvac_lines.py) — the refrigerant pipes joined at both ends and never
crossing, a condensate that always falls, a duct that is in no room, nothing through what is there, what has no way told and not drawn, and
what the architect locked, deleted or moved respected without the rest being touched."""

import math
import os
import sys
import tempfile
import unittest

import numpy as np
from shapely.geometry import box

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim.core.mep import hvac_lines as hl  # noqa: E402
from arqbim.core.mep import space as sp  # noqa: E402
from arqbim.i18n import t  # noqa: E402
from arqbim.model import bim, drawings, mep  # noqa: E402
from arqbim.model import mep_center as mc  # noqa: E402
from arqbim.model import mep_drawings as md  # noqa: E402
from arqbim.model import mep_hvac as mh  # noqa: E402
from arqbim.model import mep_hvac_lines as ln  # noqa: E402
from arqbim.model.document import Document  # noqa: E402
from test_mep_electric import _lift  # noqa: E402
from test_pipe_follow import move  # noqa: E402
from test_mep_hvac import CLEAR, GENERATE, SET, STATE, UPDATE, flat, run, units  # noqa: E402

LOCK = "doc.mep.water.lock"
SHUT = (sp.NEVER,) * 3
CLASSES = ("IfcPipeSegment", "IfcPipeFitting", "IfcDuctSegment", "IfcDuctFitting")


# ---------------------------------------------------------------- the way through a building

def length(points):
    return sum(math.dist(a, b) for a, b in zip(points, points[1:]))


def pieces_of(points):
    return [np.subtract(b, a) for a, b in zip(points, points[1:])]


def turned(p, angle):
    c, s = math.cos(angle), math.sin(angle)
    return (p[0] * c - p[1] * s, p[0] * s + p[1] * c, *p[2:])


class Ways(unittest.TestCase):

    def find(self, bodies=(), to=(3.0, 2.0, 1.0), start=(0.0, 0.0, 0.0), way=(1.0, 0.0, 0.0), goals=None, lines=(), **more):
        return sp.way(sp.Space(0.0, list(bodies), list(lines)), sp.Start(start, way), [sp.Goal(to)] if goals is None else goals, **more)

    def test_the_shortest_with_the_fewest_bends(self):
        got = self.find()
        self.assertAlmostEqual(length(got.points), 6.0, places=4)
        self.assertEqual(len(got.points), 4)                                       # (three ways to go: two bends)
        self.assertEqual((got.points[0], [round(v, 4) for v in got.points[-1]]), ((0.0, 0.0, 0.0), [3.0, 2.0, 1.0]))
        self.assertTrue(all(sum(abs(v) > 1e-6 for v in d) == 1 for d in pieces_of(got.points)))

    def test_it_goes_round_what_is_in_the_way(self):
        wall = sp.Body(box(1.0, -5.0, 1.5, 5.0), -9.0, 2.0, SHUT)
        got = self.find([wall], to=(3.0, 0.0, 0.0))
        self.assertGreater(max(p[2] for p in got.points), 2.0)                      # (over it: the nearest side)
        for a, b in zip(got.points, got.points[1:]):
            for k in np.linspace(0.0, 1.0, 50):
                x, _y, z = np.asarray(a) + np.subtract(b, a) * k
                self.assertFalse(1.0 < x < 1.5 and z < 2.0)

    def test_what_costs_more_is_gone_through_only_when_shorter(self):
        for price, through in ((1.0, True), (50.0, False)):
            got = self.find([sp.Body(box(1.0, -0.5, 1.5, 0.5), -5.0, 5.0, (price,) * 3)], to=(3.0, 0.0, 0.0), lines=[(0.0, 0.6)])
            self.assertEqual(len(got.points) == 2, through)

    def test_shut_in_there_is_none(self):
        around = box(2.0, 1.0, 4.0, 3.0).difference(box(2.9, 1.9, 3.1, 2.1))
        shell = [sp.Body(around, 0.0, 2.0, SHUT), sp.Body(box(2.0, 1.0, 4.0, 3.0), -0.5, 0.5, SHUT), sp.Body(box(2.0, 1.0, 4.0, 3.0), 1.5, 2.5, SHUT)]
        self.assertIsNone(self.find(shell))
        self.assertIsNone(self.find(goals=[]))

    def test_every_piece_has_room_for_its_bends(self):
        for to in ((0.6, 0.05, 0.0), (1.0, 0.9, 0.1), (0.5, 0.31, -0.33)):
            got = self.find(to=to, least=0.30)
            if got is not None:
                self.assertTrue(all(float(np.linalg.norm(d)) >= 0.30 - 1e-6 for d in pieces_of(got.points)[1:]), got.points)

    def test_what_falls_never_goes_up(self):
        step = sp.Body(box(-1.5, -1.5, 1.5, 1.5).difference(box(-1.0, -1.0, 1.0, 1.0)), -99.0, 0.5, SHUT)                 # (over it is the only way: up, so there is none)
        self.assertIsNotNone(self.find([step], to=(3.0, 0.0, -1.0)))
        self.assertIsNone(self.find([step], to=(3.0, 0.0, -1.0), falls=True))
        got = self.find(to=(3.0, 2.0, -1.0), falls=True)
        self.assertTrue(all(d[2] <= 1e-9 for d in pieces_of(got.points)))

    def test_anywhere_of_a_strip(self):
        got = self.find(goals=[sp.Goal(ring=box(4.0, -9.0, 4.2, 9.0), low=-2.0, high=-2.0, ways=((0.0, 0.0, -1.0),))], lines=[(4.1, 0.0)])
        self.assertTrue(4.0 < got.points[-1][0] < 4.2)
        self.assertAlmostEqual(got.points[-1][2], -2.0)
        self.assertAlmostEqual(float(pieces_of(got.points)[-1][2]), -2.0, places=4)

    def test_turned_with_the_building_the_same(self):
        wall = box(1.0, -5.0, 1.5, 5.0)
        plain = self.find([sp.Body(wall, -1.0, 2.0, SHUT)], to=(3.0, 1.0, 0.0))
        for angle in (0.4, 2.0, -0.9):
            from shapely import affinity
            space = sp.Space(angle, [sp.Body(affinity.rotate(wall, angle, origin=(0, 0), use_radians=True), -1.0, 2.0, SHUT)])
            got = sp.way(space, sp.Start((0.0, 0.0, 0.0), (math.cos(angle), math.sin(angle), 0.0)), [sp.Goal(turned((3.0, 1.0, 0.0), angle))])
            self.assertAlmostEqual(got.cost, plain.cost, places=3)
            for p, q in zip(got.points, plain.points):
                self.assertLess(math.dist(p, turned(q, angle)), 1e-3)

    def test_two_side_by_side_stay_so(self):
        half, count = 0.05, 0
        for to, side in (((3.0, 2.0, 1.0), (0.0, 1.0, 0.0)), ((3.0, -2.0, -1.0), (1.0, 0.0, 0.0)), ((-1.0, 2.0, 0.5), (0.0, 0.0, 1.0)), ((2.0, 0.0, -3.0), (0.0, 1.0, 0.0))):
            for first in ((0.0, 1.0, 0.0), (0.0, 0.0, 1.0), (0.0, -1.0, 0.0)):
                got = sp.way(sp.Space(), sp.Start((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), first), [sp.Goal(to, side=side)], half, 0.24)
                self.assertIsNotNone(got)
                a, b = sp.beside(got, half)
                near = [np.asarray(q) for p, r in zip(b, b[1:]) for q in np.linspace(p, r, 120)]
                least = min(float(np.linalg.norm(np.asarray(q) - w)) for p, r in zip(a, a[1:]) for q in np.linspace(p, r, 40) for w in near)
                self.assertGreater(least, 2 * half - 0.004, (to, first, a, b))      # (never nearer: they do not cross)
                for line in (a, b):                                                 # (square, and never back on itself)
                    self.assertTrue(all(sum(abs(v) > 1e-6 for v in d) == 1 for d in pieces_of(line)), line)
                    self.assertTrue(all(float(np.dot(d, e)) > -1e-9 for d, e in zip(pieces_of(line), pieces_of(line)[1:])), line)
                count += 1
        self.assertEqual(count, 12)

    def test_it_does_not_go_through_itself(self):
        found = sp.Way([(0.0, 0.0, 0.0), (2.0, 0.0, 0.0), (2.0, 1.0, 0.0), (1.0, 1.0, 0.0), (1.0, -1.0, 0.0)], [], 0.0, 0)
        knot = sp._knot(sp.Space(), found, 0.0, 0.03)
        self.assertTrue(knot.ring.covers(box(0.9, -0.01, 1.1, 0.01)) and knot.price[1] == sp.NEVER and knot.price[0] == 0.0)
        self.assertIsNone(sp._knot(sp.Space(), sp.Way(found.points[:4], [], 0.0, 0), 0.0, 0.03))

    def test_the_same_every_time(self):
        bodies = [sp.Body(box(1.0, -5.0, 1.5, 0.5), -1.0, 2.0, SHUT), sp.Body(box(2.0, 0.0, 2.4, 5.0), -1.0, 2.0, (9.0,) * 3)]
        self.assertEqual(self.find(bodies), self.find(list(reversed(bodies))))

    def test_a_fall_takes_from_what_goes_down(self):
        got = sp.fallen([(0.0, 0.0, 3.0), (2.0, 0.0, 3.0), (2.0, 0.0, 0.1)], 0.01)
        self.assertEqual([round(p[2], 6) for p in got], [3.0, 2.98, 0.1])           # (its foot is where it was to be)


class Rules(unittest.TestCase):

    def test_every_system_has_its_name(self):
        """What the Properties and the pipe tool list."""
        from arqbim.ifc import systems
        for key, (_kind, _type, names, *_rest) in systems.SYSTEMS.items():
            self.assertEqual(t("system." + key), names[0])

    def test_the_speed_in_a_duct(self):
        self.assertAlmostEqual(hl.speed(110.0), 110.0 / 3600.0 / (math.pi * 0.0625 ** 2))
        self.assertGreater(hl.speed(140.0), hl.FASTEST)
        self.assertLess(hl.speed(110.0), hl.FASTEST)

    def test_into_an_outdoor_unit_each_pipe_by_its_own_way(self):
        ports = {"liquid": (0.425, 0.10, 0.20), "gas": (0.425, 0.05, 0.28)}
        for arrival in (hl.arrival_down((0.425, 0.0), (1.0, 0.0), (0.0, 1.0), 0.0, 0.36), hl.arrival_on((0.425, 0.0), (1.0, 0.0), (0.0, 1.0), 0.32, 3.0)):
            goal = arrival.goals[0]
            way, side = np.asarray(goal.ways[0]), np.asarray(goal.side)
            got = {}
            for name, sign in (("liquid", 1.0), ("gas", -1.0)):
                end = np.asarray(goal.at) + side * sign * hl.HALF
                port = tuple(np.add(ports[name], (0.0, 0.0, 0.0 if arrival.roof is None else 3.1)))
                line = hl.into_unit([tuple(end - way), tuple(end)], arrival, port)
                self.assertEqual(line[-1], port)
                self.assertTrue(all(sum(abs(v) > 1e-6 for v in d) <= 1 for d in pieces_of(line)), line)
                got[name] = line
            a, b = (np.array([q for p, r in zip(line, line[1:]) for q in np.linspace(p, r, 60)]) for line in got.values())
            self.assertGreater(float(np.sqrt(((a[:, None] - b[None]) ** 2).sum(-1)).min()), 0.04)


# ---------------------------------------------------------------- on a project

def lines_of(doc):
    """{(kind, unit): its pieces}, those of the automation."""
    out = {}
    for o in doc.objects.values():
        if getattr(o, "is_bim", False) and o.ifc_class in CLASSES:
            of = ln.owner(doc.ifc, o.id)
            if of is not None:
                out.setdefault(of, set()).add(o.id)
    return out


def pieces(doc):
    return {g for these in lines_of(doc).values() for g in these}


def spots(doc):
    """Where each piece is, whatever it is called."""
    return sorted((doc.ifc.system_of(g), doc.get(g).ifc_class, *(round(float(v) + 1.3e-4, 3) for v in np.r_[doc.get(g).mesh.verts.min(0), doc.get(g).mesh.verts.max(0)]))
                  for g in pieces(doc))


def back_to(doc, mark):
    while len(doc._undo) > mark:
        doc.undo()


def ceilings(doc, height=2.4):
    """A false ceiling in each bathroom."""
    for r in mh.me.read(doc, None).rooms:
        if r.use == "sanitario":
            bim.add_ceiling(doc, list(r.polygon.exterior.coords)[:-1], height)


class Drawn(unittest.TestCase):
    """Two flats with false ceilings in their bathrooms, once: nothing here changes them."""

    @classmethod
    def setUpClass(cls):
        cls.doc = flat(m=2)
        ceilings(cls.doc)
        cls.undo = len(cls.doc._undo)
        cls.first = run(cls.doc, GENERATE)
        cls.graph = mep.graph(cls.doc)

    def nets(self, *systems):
        return [n for n in self.graph.networks if n.system in systems]

    def test_each_pair_joined_by_its_two_pipes(self):
        ifc, inside = self.doc.ifc, units(self.doc, mh.INDOOR)
        nets = self.nets("refrigerant_liquid", "refrigerant_gas")
        self.assertEqual((len(inside), len(nets)), (4, 8))
        for net in nets:
            (a, _k, _m), (b, _j, _n) = net.equipment
            self.assertEqual((mh.mate_of(ifc, a), net.free), (b, []))
        for g in inside + units(self.doc, mh.OUTDOOR):
            self.assertTrue(all(ifc.connected(p) is not None for p in ifc.ports(g) if p.Name in ("liquid", "gas")))
            self.assertAlmostEqual(ln.states(self.doc)[g].pair, max(n.length for n in nets if g in [e[0] for e in n.equipment]), places=6)

    def test_the_pipes_are_those_of_the_unit_s_class(self):
        from arqbim.core.mep import hvac as hv
        for (kind, unit), these in lines_of(self.doc).items():
            if kind != hl.PAIR:
                continue
            sizes = dict(zip(("refrigerant_liquid", "refrigerant_gas"), hv.PIPES[mh.number(self.doc.ifc, unit, mh.SIZE)]))
            from arqbim.ifc import catalog
            for g in these:
                if self.doc.get(g).ifc_class == "IfcPipeSegment":
                    lo, hi = self.doc.get(g).mesh.verts.min(0), self.doc.get(g).mesh.verts.max(0)
                    wide = sorted(hi - lo)[1] if max(hi - lo) > 0.06 else None
                    if wide is not None:
                        self.assertAlmostEqual(float(wide), max(catalog.BY_KEY[sizes[self.doc.ifc.system_of(g)]].profile[:2]), delta=0.002)

    def test_the_condensate_always_falls_to_the_foot_of_the_facade(self):
        nets = self.nets("condensate")
        self.assertEqual(sum(len(n.equipment) for n in nets), 4)
        for net in nets:
            self.assertEqual(len(net.free), 1)
            level = [n for n in net.members if self.graph.nodes[n].kind == "segment"]
            for g in level:
                a, b = (np.asarray(p, float) for p in self.doc.ifc.segment_params(g)[:2])
                run_, fall = math.dist(a[:2], b[:2]), float(a[2] - b[2])
                self.assertGreaterEqual(fall, hl.SLOPE * run_ - 1e-6, self.doc.get(g).name)
            low = min(float(self.doc.get(g).mesh.verts[:, 2].min()) for g in level)
            self.assertAlmostEqual(low, hl.END_UP, delta=0.01)

    def test_no_bend_of_90_in_the_condensate(self):
        for net in self.nets("condensate"):
            for g in net.members:
                node = self.graph.nodes[g]
                if node.kind == "fitting" and len(node.ports) == 2:
                    ways = [np.asarray(self.doc.ifc.port_way(p), float) for p in self.doc.ifc.ports(g)]
                    self.assertAlmostEqual(abs(float(np.dot(*ways))), math.cos(math.radians(45.0)), delta=0.02)

    def test_the_ducts_open_outside_and_are_in_no_room(self):
        for g in units(self.doc, mh.EXTRACTOR):
            state = ln.states(self.doc)[g]
            self.assertTrue(state.out and 0.3 < state.duct < 12.0, state)
        for net in self.nets("exhaust"):
            for g in net.members:
                verts = self.doc.get(g).mesh.verts
                inside = (verts[:, 0] > 0.1) & (verts[:, 0] < 17.9) & (verts[:, 1] > 0.1) & (verts[:, 1] < 8.9)
                self.assertTrue((verts[inside, 2] > 2.4).all())

    def test_nothing_of_theirs_goes_through_anything(self):
        mine = pieces(self.doc)
        self.assertEqual([c for c in mep.crossings(self.doc)[0] if {c.a, c.b} & mine], [])
        self.assertEqual([f.code for f in self.graph.findings if set(f.elements) & mine and f.code != "not_joined"], [])

    def test_what_was_drawn_is_told(self):
        drawn = self.first["drawn"]
        self.assertEqual({k: sum(d["kind"] == k for d in drawn) for k in hl.KINDS}, {hl.PAIR: 4, hl.DRAIN: 4, hl.DUCT: 2})
        self.assertEqual(self.first["not_drawn"], [])
        said = " ".join(self.first["lines"])
        for words in ("Tubos de cobre de 4 unidade(s)", "Condensados de 4 unidade(s)", "Condutas Ø125 de 2 extração(ões)", "Nenhum furo foi feito no modelo"):
            self.assertIn(words, said)
        for row in run(self.doc, STATE)["units"]:
            if row["kind"] == mh.INDOOR:
                self.assertTrue(row["piped"] and row["drain"], row)
            elif row["kind"] == mh.EXTRACTOR:
                self.assertTrue(row["duct"], row)

    def test_nothing_was_cut_in_the_building(self):
        ifc = self.doc.ifc
        made = {self.doc.get(g).name for g in pieces(self.doc)}
        self.assertFalse([e for e in ifc.file.by_type("IfcOpeningElement") if (e.Name or "") in made])
        fresh = flat(m=2)
        self.assertEqual(len(ifc.file.by_type("IfcOpeningElement")), len(fresh.ifc.file.by_type("IfcOpeningElement")))

    def test_run_again_nothing_changes(self):
        mark, now = len(self.doc._undo), pieces(self.doc)
        self.assertEqual(run(self.doc, GENERATE)["words"], t("mep.data.hv_same"))
        self.assertEqual(run(self.doc, UPDATE)["words"], t("mep.data.up_same"))
        self.assertEqual((pieces(self.doc), len(self.doc._undo)), (now, mark))

    def test_the_centre_has_them(self):
        rows = {r.key: r for r in mc.rows(self.doc, mc.read(self.doc))}
        said = [s.title for r in rows["air"].rows for s in r.rows]
        for key, n in (("mep.ce.air.piped", 4), ("mep.ce.air.drain", 4), ("mep.ce.air.duct", 2)):
            word = t(key, name="", m="").split(" m")[-1].strip(": ") if key == "mep.ce.air.piped" else t(key, name="", m="").split(":")[0]
            self.assertEqual(sum(word in s for s in said), n, (key, said))

    def test_the_plan_shows_them(self):
        low = sorted(self.doc.storeys(), key=lambda s: s[2])[0][0]
        plan = drawings.of_view(self.doc, md.PLAN, "hvac|" + low, "x").net
        self.assertGreaterEqual(len(plan.lines), 12)
        self.assertGreaterEqual(len(plan.legend), 4)

    def test_the_file_is_sound(self):
        self.assertEqual(self.doc.ifc.validate(express_rules=True), [])


class Afterwards(unittest.TestCase):
    """What the architect does with them."""

    @classmethod
    def setUpClass(cls):
        cls.doc = flat(m=2)
        run(cls.doc, GENERATE)
        cls.mark, cls.was = len(cls.doc._undo), spots(cls.doc)

    def tearDown(self):
        back_to(self.doc, self.mark)
        self.assertEqual(spots(self.doc), self.was)

    def one_of_each(self):
        return [next(k for k in sorted(lines_of(self.doc)) if k[0] == kind) for kind in (hl.PAIR, hl.DRAIN)]

    def test_locked_the_others_stay_where_they_are(self):
        for of in self.one_of_each():
            run(self.doc, LOCK, elements=[min(lines_of(self.doc)[of])], locked=True)
            self.assertEqual(run(self.doc, GENERATE)["words"], t("mep.data.hv_same"))
            self.assertEqual(spots(self.doc), self.was)

    def test_deleted_it_does_not_come_back_and_the_others_stay(self):
        for of in self.one_of_each():
            bim.delete(self.doc, sorted(lines_of(self.doc)[of]))
            left = pieces(self.doc)
            got = run(self.doc, GENERATE)
            self.assertEqual(pieces(self.doc), left)
            self.assertIn(t("mep.hv.ln.gone", n=1), got["lines"])
            self.assertEqual(run(self.doc, UPDATE)["words"], t("mep.data.up_same"))
            back_to(self.doc, self.mark)

    def test_a_piece_deleted_the_line_is_whole_again(self):
        of = self.one_of_each()[0]
        others = pieces(self.doc) - lines_of(self.doc)[of]
        bim.delete(self.doc, [next(g for g in sorted(lines_of(self.doc)[of]) if self.doc.get(g).ifc_class == "IfcPipeSegment")])
        run(self.doc, UPDATE)
        self.assertEqual(spots(self.doc), self.was)
        self.assertTrue(others <= pieces(self.doc))

    def test_a_locked_one_stays_when_all_changes(self):
        of = self.one_of_each()[0]
        kept = lines_of(self.doc)[of]
        run(self.doc, LOCK, elements=[min(kept)], locked=True)
        run(self.doc, SET, summer_out=46.0)
        run(self.doc, GENERATE)
        self.assertTrue(kept <= pieces(self.doc))
        self.assertEqual(run(self.doc, GENERATE)["words"], t("mep.data.hv_same"))
        self.assertEqual([c for c in mep.crossings(self.doc)[0] if {c.a, c.b} & pieces(self.doc)], [])

    def test_a_pipe_moved_by_hand_stays_where_it_was_put(self):
        of = (hl.PAIR, units(self.doc, mh.INDOOR)[-1])
        tall = lambda g: abs(float(np.subtract(*self.doc.ifc.segment_params(g)[:2])[2]))         # noqa: E731
        pipe = max((g for g in sorted(lines_of(self.doc)[of]) if self.doc.get(g).ifc_class == "IfcPipeSegment"), key=tall)
        move(self.doc, [pipe], (0.04, 0.0, 0.0))
        there, homes = np.round(self.doc.ifc.segment_params(pipe)[0], 4), {g: self.doc.get(g).mesh.verts.mean(0) for g in units(self.doc)}
        for name in (GENERATE, UPDATE, GENERATE):
            run(self.doc, name)
            np.testing.assert_allclose(self.doc.ifc.segment_params(pipe)[0], there, atol=2e-4)
        self.assertTrue(all(np.allclose(self.doc.get(g).mesh.verts.mean(0), at) for g, at in homes.items()))
        self.assertEqual([c for c in mep.crossings(self.doc)[0] if {c.a, c.b} & pieces(self.doc)], [])

    def test_a_unit_moved_takes_its_lines(self):
        unit = units(self.doc, mh.INDOOR)[0]
        _lift(self.doc, unit, -0.15)
        self.assertTrue([f for f in mep.graph(self.doc).findings if f.code == "apart" and unit in f.elements])
        run(self.doc, UPDATE)
        self.assertFalse([f for f in mep.graph(self.doc).findings if f.code != "not_joined" and set(f.elements) & (pieces(self.doc) | {unit})])
        state = ln.states(self.doc)[unit]
        self.assertTrue(state.pair and state.drain)
        self.assertEqual(run(self.doc, UPDATE)["words"], t("mep.data.up_same"))

    def test_taken_away_with_the_units_and_not_with_the_water(self):
        now = pieces(self.doc)
        run(self.doc, "doc.mep.water.clear")
        self.assertEqual(pieces(self.doc), now)
        run(self.doc, CLEAR, what="hvac")
        self.assertEqual((pieces(self.doc), ln.laid(self.doc.ifc)), (set(), {}))

    def test_without_them_when_asked(self):
        run(self.doc, CLEAR, what="hvac")
        got = run(self.doc, GENERATE, lines=False)
        self.assertEqual((pieces(self.doc), got["drawn"]), (set(), []))
        self.assertEqual(run(self.doc, UPDATE)["words"], t("mep.data.up_same"))     # (…and so it stays)
        run(self.doc, GENERATE)
        self.assertEqual(spots(self.doc), self.was)

    def test_a_project_from_before_gets_none_by_itself(self):
        run(self.doc, CLEAR, what="hvac")
        run(self.doc, GENERATE, lines=False)
        kept = mh.mm.kept(self.doc, mh.SYSTEM)
        options = {k: v for k, v in kept["o"].items() if k != "lines"}              # (as 0.753 wrote them)
        self.assertFalse(mh.plan(self.doc, **{**mh.BEFORE, **options}).lines.lines)

    def test_one_that_does_not_go_in_is_told_and_not_tried_for_ever(self):
        run(self.doc, CLEAR, what="hvac")
        keep, tries = ln.lay, []

        def lay(ifc, plan, ids, language):
            tries.append(len(plan.lines))
            if len(tries) == 1:
                raise ln.NoRoom((plan.lines[0].kind, plan.lines[0].unit))
            return keep(ifc, plan, ids, language)
        ln.lay = lay
        try:
            got = run(self.doc, GENERATE)
        finally:
            ln.lay = keep
        self.assertEqual((tries, [d["why"] for d in got["not_drawn"] if d["kind"] == hl.PAIR]), ([8, 7], ["no_room"]))
        self.assertEqual(run(self.doc, GENERATE)["words"], t("mep.data.hv_same"))
        self.assertEqual(run(self.doc, UPDATE)["words"], t("mep.data.up_same"))

    def test_saved_and_opened(self):
        path = os.path.join(tempfile.mkdtemp(), "t.ifc")
        self.doc.save(path)
        doc = Document()
        doc.open(path)
        self.assertEqual(spots(doc), self.was)
        self.assertFalse(run(doc, GENERATE)["settled"])
        self.assertEqual(run(doc, UPDATE)["words"], t("mep.data.up_same"))

    def test_with_no_ceiling_the_ducts_are_not_drawn_and_it_is_told(self):
        got = run(self.doc, GENERATE, preview=True)
        self.assertEqual([(d["kind"], d["why"]) for d in got["not_drawn"]], [(hl.DUCT, "no_void")] * 2)


class OnTheGround(unittest.TestCase):
    """The example house: its outdoor units are in the garden, by the pipes that come down the façades."""

    def test_a_line_locked_moves_no_unit_of_another(self):
        doc = Document()
        doc.open(os.path.join(os.path.dirname(__file__), "..", "exemplos", "Casa de teste completa.ifc"))
        rooms = sorted((r for r in mh.me.read(doc, None).rooms if r.use == "outro"), key=lambda r: (r.storey, -round(r.polygon.area, 1)))
        down = [r.id for r in rooms if r.storey == 0]       # (by their size: their numbers change when the house is written again)
        for g, name in ((down[0], "Sala"), (down[1], "Quarto"), (rooms[len(down)].id, "Quarto")):
            bim.set_room(doc, g, name=name)
        bim.set_site_location(doc, 38.72, -9.14)
        mep.set_settings(doc, {"summer_out": 34.0, "winter_out": 4.0}, label="x")
        run(doc, GENERATE)
        mark, now, made = len(doc._undo), set(doc.objects), lines_of(doc)
        self.assertEqual(len(made), 6)
        for of in sorted(made):
            run(doc, LOCK, elements=[min(made[of])], locked=True)
            self.assertEqual((run(doc, GENERATE)["words"], set(doc.objects)), (t("mep.data.hv_same"), now), of)
            back_to(doc, mark)


class Storeys(unittest.TestCase):

    def test_one_over_the_other_the_condensates_run_together(self):
        doc = flat(n=2)
        mark = len(doc._undo)
        run(doc, GENERATE, where="ground")
        nets = [n for n in mep.graph(doc).networks if n.system == "condensate"]
        self.assertEqual(sorted(len(n.equipment) for n in nets), [2, 2])
        self.assertEqual([c for c in mep.crossings(doc)[0] if {c.a, c.b} & pieces(doc)], [])
        lower = next(g for g in units(doc, mh.INDOOR) if doc.get(g).mesh.verts[:, 2].min() < 3.0)
        bim.delete(doc, sorted(lines_of(doc)[hl.DRAIN, lower]))                     # (the one from over it is mended, and not left in two)
        run(doc, UPDATE)
        nets = [n for n in mep.graph(doc).networks if n.system == "condensate"]
        self.assertEqual((sorted(len(n.equipment) for n in nets), [len(n.free) for n in nets]), ([1, 2], [1, 1]))
        self.assertEqual(run(doc, UPDATE)["words"], t("mep.data.up_same"))
        back_to(doc, mark)
        self.assertEqual(pieces(doc), set())                                       # (all in one step)

    def test_each_piece_is_in_its_own_storey(self):
        doc = flat(n=2)
        run(doc, GENERATE, where="ground")
        levels = {g: z for g, _n, z in doc.storeys()}
        for g in pieces(doc):
            if doc.get(g).ifc_class == "IfcPipeSegment":
                middle = float(doc.get(g).mesh.verts[:, 2].mean())
                own = max((z for z in levels.values() if z <= middle + 0.06), default=0.0)
                self.assertAlmostEqual(levels[doc.ifc.storey_of(g)], own, msg=doc.get(g).name)


if __name__ == "__main__":
    unittest.main()
