"""0.742 — where the rainwater goes from the foot of the downpipes (arqbim/core/mep/rain_out.py, arqbim/model/mep_rain_out.py): the buried
collectors round the building with their fall, their diameters and chambers, under and over the pipes that are there, inside the lot; on a
project, told by nobody: nothing buried; said: laid, checked, drawn, changed by hand, locked, deleted, brought up to date."""

import math
import os
import sys
import unittest

import numpy as np
from shapely.geometry import LineString, Point, Polygon, box

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from arqbim import i18n  # noqa: E402
from arqbim.core.mep import entries  # noqa: E402
from arqbim.core.mep import rain_out as ro  # noqa: E402
from arqbim.core.mep import routes as rt  # noqa: E402
from arqbim.core.mep import sewer as sw  # noqa: E402
from arqbim.i18n import t  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, clashes, drawings, mep  # noqa: E402
from arqbim.model import mep_center as mc  # noqa: E402
from arqbim.model import mep_drawings as md  # noqa: E402
from arqbim.model import mep_rain as mr  # noqa: E402
from arqbim.model import mep_rain_out as mo  # noqa: E402
from arqbim.model import mep_sewer as ms  # noqa: E402
from arqbim.model.document import Document  # noqa: E402
from tests.test_mep_rain import CLEAR, GENERATE, LOCK_PIPES, STATE, UPDATE, faults, house, move, picture, pipes, run, things  # noqa: E402

CORNERS = [((0.12, -0.07), 2.0), ((9.88, -0.07), 2.0), ((9.88, 7.07), 2.0), ((0.12, 7.07), 2.0)]
HOUSE, LOT = box(0, 0, 10, 7), box(-5, -6, 15, 12)
OUT = {"rain": 150, "rain_to": "public", "rain_side": "down", "rain_depth": 1.5}


def lay(footprint=HOUSE, feet=CORNERS, lot=LOT, side="down", others=(), boxes=(), out=None, link=True, ground=0.0, **more):
    site = sw.Site(sw.Cover(street=0.0), 0.0, footprint)
    feet = [ro.Foot(p, ground, 0.075, q) for p, q in feet]
    exits = [dict(e, link=e["limit"] if link else None) for e in entries.places(side, 0.0, footprint, [f.at for f in feet], water=False, out=out, lot=lot)]
    return ro.lay(feet, ro.exits_of(exits, boxes, footprint), footprint, lot, site, 0.0, boxes, others, None, **more)


def falls(run):
    """The slopes of a run past its upright piece."""
    return [(a[2] - b[2]) / math.dist(a[:2], b[:2]) for a, b in zip(run.points[1:], run.points[2:])]


class Laid(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.found = lay(link_least=ro.LINK_LEAST)

    def test_every_foot_reaches_the_way_out(self):
        out = self.found
        self.assertEqual((out.lost, out.faults, sorted(r.foot for r in out.runs[:-1]), out.runs[-1].foot), ([], [], [0, 1, 2, 3], None))
        for k, run in enumerate(out.runs):
            if run.into is None:
                continue
            self.assertLess(run.into, k)
            trunk, at = out.runs[run.into].points, np.array(run.points[-1])                  # (it ends on the axis of the one it joins)
            near = min(_far(at, np.array(a), np.array(b)) for a, b in zip(trunk[1:], trunk[2:]))
            self.assertLess(near, 1e-6)

    def test_always_down_at_one_slope(self):
        for run in self.found.runs:
            self.assertTrue(all(abs(s - ro.SLOPE) < 1e-9 for s in falls(run)), falls(run))

    def test_round_the_building_and_in_the_lot(self):
        for run in self.found.runs:
            line = LineString([p[:2] for p in run.points])
            self.assertFalse(line.crosses(HOUSE) or line.within(HOUSE))
            self.assertTrue(LOT.buffer(1e-6).contains(line))
        limit = self.found.runs[-1].points[-1]
        self.assertAlmostEqual(limit[1], -6.0, places=6)                                        # (the pipe to the public network, to the limit)

    def test_deep_enough_all_the_way(self):
        for run in self.found.runs:
            self.assertLessEqual(max(p[2] for p in run.points[1:]), -ro.EARTH + 1e-9)

    def test_a_chamber_at_each_turn_joint_and_way_out_and_every_15_m(self):
        spots, lines = self.found.spots, self.found.lines
        for n in lines.nodes:
            if n.kind in ("end", "join", "turn"):
                self.assertTrue(any(sw.holds(s.side, s.deep, s.at, 0.0, [n.at]) for s in spots), n)
        self.assertTrue(any(s.kind == "end" for s in spots))
        for s in spots:
            self.assertGreaterEqual(s.side, sw.side_for(s.deep) - 1e-9)

    def test_thicker_for_more_water_and_never_thinner(self):
        for rain in (0.5, 4.0, 9.0):
            out = lay(feet=[(p, rain) for p, _q in CORNERS], link_least=ro.LINK_LEAST)
            for run in out.runs:
                sizes = [p.diameter for p in run.parts]
                self.assertEqual(sizes, sorted(sizes))
                self.assertGreaterEqual(sizes[0], 0.110)
                for part in run.parts:
                    self.assertTrue(out.too_much or part.flow <= ro.carries(part.diameter) + 1e-9)
                if run.into is not None:
                    self.assertGreaterEqual(out.runs[run.into].parts[-1].diameter, sizes[-1])
            self.assertAlmostEqual(out.runs[-1].parts[0].flow, 4 * rain)
            self.assertGreaterEqual(out.runs[-1].parts[0].diameter, ro.LINK_LEAST)
        self.assertTrue(lay(feet=[(p, 30.0) for p, _q in CORNERS]).too_much)

    def test_full_by_hand(self):
        d, i = 0.94 * 0.110, 0.01                       # (Manning–Strickler, full: K · A · (d/4)^(2/3) · √i, in l/s)
        self.assertAlmostEqual(ro.carries(0.110), 1000 * 120 * math.pi * d * d / 4 * (d / 4) ** (2 / 3) * math.sqrt(i), places=6)
        self.assertEqual(ro.size_for(None), (ro.PIPES[0], True))
        self.assertEqual(ro.size_for(1000.0), (ro.PIPES[-1], False))

    def test_never_across_each_other_nor_side_by_side(self):
        shape = Polygon([(0, 0), (12, 0), (12, 8), (0, 8)]).union(box(-6.8, 1, -1.8, 6)).union(Polygon([(14.5 + 2.1 * math.cos(a / 16 * math.pi), 4 + 2.1 * math.sin(a / 16 * math.pi)) for a in range(32)]))
        feet = [((0.12, 8.07), 1.4), ((5.98, -0.07), 1.4), ((-6.7, 6.07), 0.8), ((-1.73, 1.07), 0.8), ((15.3, 6.05), 0.6)]
        for side in ("down", "up", "left", "right"):                                        # (a house, a garage beside it, a round tower on the other side)
            out = lay(shape, feet, box(-12, -8, 22, 16), side)
            self.assertEqual((out.lost, out.faults), ([], []), side)
            lines = [LineString([p[:2] for p in r.points[1:]]) for r in out.runs[:-1]]
            self.assertFalse(any(one.crosses(LineString([p[:2] for p in out.runs[-1].points])) for one in lines))
            for i, one in enumerate(lines):
                self.assertTrue(one.is_simple, (side, i))
                self.assertLess(one.intersection(shape.buffer(0.5)).length, 1.7, (side, i))     # (straight away from the walls)
                for j, other in enumerate(lines[:i]):
                    self.assertLessEqual(one.intersection(other).length, 1e-6)
                    self.assertFalse(one.crosses(other) and one.intersection(other).distance(Point(one.coords[-1])) > 1e-6 and out.runs[i].into == j, (side, i, j))
                    side_by_side = one.buffer(ro.APART - 0.02, cap_style="flat").intersection(other).length
                    self.assertLess(side_by_side, 1.0, (side, i, j))

    def test_the_same_twice(self):
        again = lay(link_least=ro.LINK_LEAST)
        self.assertEqual([r.points for r in again.runs], [r.points for r in self.found.runs])


def _far(p, a, b):
    s = float(np.clip((p - a) @ (b - a) / max(float((b - a) @ (b - a)), 1e-12), 0.0, 1.0))
    return float(np.linalg.norm(p - a - (b - a) * s))


class Ways(unittest.TestCase):
    """(0.742) What a collector asks of routes.way that a water pipe does not."""
    TRUNK = rt.Laid((0.0, 0.0), (10.0, 0.0))

    def test_never_through_one_of_its_own(self):
        link = ((-2.0, 2.0), (12.0, 2.0))                                                   # (between the trunk and where it has to get)
        for crossing, across in ((rt.CROSSING, True), (rt.FORBIDDEN, False)):
            way = rt.way(rt.Storey(), (5.0, 4.0), [self.TRUNK], crossing=crossing, closed=[link])
            self.assertEqual(LineString(way.points).crosses(LineString(link)), across, way.points)
            self.assertLess(way.cost, rt.FORBIDDEN)

    def test_nothing_leaves_a_closed_one(self):
        shut = ((0.0, 3.0), (10.0, 3.0))                                                    # (nearer than the trunk, on the other side)
        way = rt.way(rt.Storey(), (12.0, 4.0), [self.TRUNK], crossing=rt.FORBIDDEN, closed=[shut])
        self.assertEqual(way.laid, self.TRUNK)
        self.assertFalse(LineString(way.points).intersects(LineString(shut)))

    def test_as_far_from_the_others_as_asked(self):
        for apart in (0.05, 0.30):
            way = rt.way(rt.Storey(lines=[(0.0, 0.2)]), (8.0, 0.2), start=(-3.0, 0.2), taken=[((0.0, 0.0), (6.0, 0.0))], apart=apart)
            near = LineString(way.points).intersection(box(0, -0.29, 6, 0.29)).length
            (self.assertGreater if apart < 0.2 else self.assertLess)(near, 3.0, (apart, way.points))

    def test_a_round_wall_has_few_lines(self):
        """A tower of the owner's house gave 181 of them, and 17 s."""
        self.assertLess(len(ro.ground_of(Point(0, 0).buffer(2.1, 32), None, 0.0, []).lines), 20)


class Among(unittest.TestCase):
    """What is there already."""

    def test_under_the_sewer_it_meets(self):
        there = ro.Buried((5, 1, -0.70), (5, -6, -0.77), 0.055)
        out = lay(others=[there])
        free = lay()
        self.assertGreater(out.lowered, 0.1)
        self.assertEqual(out.crossed, {0: "under"})
        self.assertLess(out.leaves, free.leaves)
        self.assertTrue(all(abs(s - ro.SLOPE) < 1e-9 for r in out.runs for s in falls(r)))
        for run in out.runs:
            for a, b in zip(run.points[1:], run.points[2:]):
                if (a[0] - 5) * (b[0] - 5) < 0 and a[1] < 1:                                    # (the sewer goes from y = 1 to y = -6)
                    z, zs = a[2] + (b[2] - a[2]) * (5 - a[0]) / (b[0] - a[0]), there.a[2] + (there.b[2] - there.a[2]) * (1 - a[1]) / 7
                    self.assertGreaterEqual(zs - z, 0.055 + 0.055 + ro.CLEAR - 1e-6)

    def test_over_one_far_below_but_never_over_drinking_water(self):
        deep = ((5, 1, -1.60), (5, -6, -1.60), 0.055)
        out = lay(others=[ro.Buried(*deep)])
        self.assertEqual((out.lowered, set(out.crossed.values())), (0.0, {"over"} if out.crossed else set()))
        out = lay(others=[ro.Buried(*deep, water=True)])
        self.assertEqual(out.crossed, {0: "under"})
        self.assertLess(out.leaves, -1.6)

    def test_round_what_stands_there(self):
        tank = [(2.0, -1.6), (4.0, -1.6), (4.0, -0.3), (2.0, -0.3)]
        out = lay(boxes=[tank])
        self.assertEqual(out.lost, [])
        for run in out.runs:
            self.assertFalse(LineString([p[:2] for p in run.points]).crosses(Polygon(tank).buffer(-0.01)))

    def test_a_foot_with_no_way_is_told(self):
        ring = box(0, 0, 12, 12).difference(box(4, 4, 8, 8))
        out = lay(ring, [((0.12, -0.07), 1.0), ((5.0, 4.07), 1.0)], box(-5, -5, 17, 17))
        self.assertEqual((out.lost, len(out.runs)), ([1], 2))

    def test_an_L_shaped_house(self):
        shape = Polygon([(0, 0), (12, 0), (12, 5), (6, 5), (6, 9), (0, 9)])
        out = lay(shape, [((0.12, -.07), 1.5), ((11.88, -.07), 1.5), ((6.07, 8.8), 1.5), ((-.07, 8.8), 1.5), ((6.3, 5.07), 1.5)], box(-3, -5, 14, 12), "right")
        self.assertEqual((out.lost, out.faults), ([], []))
        for run in out.runs:
            self.assertFalse(LineString([p[:2] for p in run.points]).crosses(shape.buffer(-0.01)))

    def test_no_deeper_than_the_street_asks(self):
        deep, street = lay(), lay(earth=ro.EARTH_STREET)
        self.assertAlmostEqual(street.leaves - deep.leaves, ro.EARTH - ro.EARTH_STREET, delta=0.05)


# ---------------------------------------------------------------- on a project

class Project(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.doc = house(storeys=2)
        cls.first = run(cls.doc, GENERATE, **OUT).data

    def test_laid_joined_and_right(self):
        doc = self.doc
        self.assertEqual((faults(doc), self.first["settled"], self.first["out"]["short"]), ([], True, 0.0))
        self.assertEqual(len(mr.networks(doc)), 1)                                              # (all of it one network, with one way out)
        self.assertEqual([f.code for f in mep.graph(doc).findings], [])
        self.assertEqual(clashes.find(doc), [])
        self.assertEqual(doc.ifc.validate(express_rules=True), [])
        self.assertEqual(len(mo.chambers(doc)), self.first["count"]["rain_chamber"])
        r = mr.report(doc)
        self.assertEqual((r.out.to, r.out.missing, r.state), ("public", [], "pending"))
        self.assertAlmostEqual(r.out.ends, self.first["out"]["depth"], delta=0.01)
        whole = sum(s.flow for s in r.downs)
        self.assertAlmostEqual(max(x.flow for x in r.out.rows), whole, places=6)               # (the last carries them all)

    def test_no_bend_of_90_under_the_ground(self):
        for a, b in pipes(self.doc).values():
            flat, up = math.dist(a[:2], b[:2]), abs(a[2] - b[2])
            self.assertTrue(flat < 0.005 or up / flat < 0.05 or 0.9 < up / flat < 1.1, (a, b))

    def test_run_again_nothing_changes(self):
        doc = house(storeys=2)
        steps = len(doc._undo)
        run(doc, GENERATE, **OUT)
        self.assertEqual(len(doc._undo), steps + 1)
        before = picture(doc)
        self.assertEqual((run(doc, GENERATE).data["settled"], picture(doc), len(doc._undo)), (False, before, steps + 1))
        run(doc, UPDATE)
        self.assertEqual((picture(doc), len(doc._undo)), (before, steps + 1))
        doc.undo()
        self.assertEqual((things(doc), pipes(doc), mep.settings(doc)["rain_to"]), ([], {}, ""))

    def test_what_is_told(self):
        text = "\n".join(self.first["lines"] + run(self.doc, STATE).data["lines"])
        for key in ("formula.collector", "concept_out", "pending.public", "pending.cover"):
            self.assertIn(t("mep.rw." + key), text)
        for key in ("pending.where", "pending.depth", "pending.side", "out_side"):
            self.assertNotIn(t("mep.rw." + key), text)
        self.assertNotIn("mep.", text)
        self.assertNotIn("{", text)

    def test_in_the_centre(self):
        doc, center = self.doc, mc.read(self.doc)
        boxes = {c.guid for c in mo.chambers(doc)}
        self.assertTrue(boxes and boxes <= set(center.pieces))
        self.assertEqual({center.pieces[g].systems for g in boxes}, {("rain",)})
        rows = {r.key: r for r in {r.key: r for r in mc._sections(doc, center)}["rain"].rows}
        self.assertEqual({r.ids[0] for r in rows["rain|out"].rows if r.key.startswith("rain|chamber")}, boxes)
        self.assertNotIn("rain_to", center.missing)

    def test_on_paper(self):
        doc, found = self.doc, md.read(self.doc)
        self.assertEqual((len(found.boxes(md.RAIN)), found.boxes(md.DRAINS)), (len(mo.chambers(doc)), []))
        self.assertEqual({round(c.mm) for c in found.columns if c.name}, {75})                 # (a downpipe is told by its own size)
        said = {}
        for kind, ref in [v for v in md.views(doc) if v[1].startswith("rain")]:
            pic = drawings.of_view(doc, kind, ref, "x").net
            said.setdefault(kind, set()).update(line for x in pic.labels for line in x.lines)
            said[kind] |= {x.text for x in pic.legend}
        for kind in (md.PLAN, md.SCHEME, md.ISO):
            self.assertTrue(any(s.startswith(t("mep.dr.chamber_rain")[:4]) for s in said[kind]), (kind, said[kind]))
            self.assertIn(t("mep.dr.end.rain.public"), said[kind])
        self.assertTrue(any("1 %" in s for s in said[md.PLAN]), said[md.PLAN])

    def test_in_the_descriptive_report(self):
        from arqbim.model import networks_report
        page = networks_report.report_html(self.doc)
        self.assertIn(t("mep.rw.out_title"), page)
        self.assertIn(t("mep.rw.concept_out"), page)
        for c in mo.chambers(self.doc):
            self.assertIn(c.name, page)
        self.assertNotIn("mep.rw", page)

    def test_a_chambers_measures(self):
        doc = house(storeys=2)
        run(doc, GENERATE, **OUT)
        one = mo.chambers(doc)[0]
        facts = mo.facts(doc, one.guid)
        self.assertEqual((facts.system, facts.fits, facts.pipes > 0, ms.facts(doc, one.guid)), ("rain", True, True, None))
        got = run(doc, "doc.mep.sewer.chamber", element=one.guid, side=1.0, deep=1.2).data
        self.assertEqual((got["settled"], got["fits"]), (True, True))
        run(doc, GENERATE)
        now = next(c for c in mo.chambers(doc) if c.guid == one.guid)                           # (his from then on)
        self.assertEqual((now.side, now.deep, faults(doc)), (1.0, 1.2, []))
        run(doc, "doc.mep.sewer.chamber", element=one.guid, deep=0.45)
        self.assertIn("small_box", faults(doc) + (["small_box"] if "no_box" in faults(doc) else []))


class Said(unittest.TestCase):
    """What the architect says, or does not."""

    def test_nobody_says_where(self):
        doc = house()
        got = run(doc, GENERATE, rain=150).data
        self.assertEqual((got["out"], mo.chambers(doc), run(doc, STATE).data["missing"]), (None, [], ["rain_to", "rain_side"]))
        self.assertIn(t("mep.rw.pending.where"), "\n".join(got["lines"]))
        run(doc, GENERATE, rain_to="street", rain_side="right")
        self.assertEqual((faults(doc), run(doc, STATE).data["missing"], len(mr.networks(doc))), ([], ["rain_depth"], 1))
        low = min(p[2] for ends in pipes(doc).values() for p in ends)
        self.assertGreater(low, -0.75)                                                          # (to the street's gutter: near the ground)
        run(doc, GENERATE, rain_to="unknown")
        self.assertEqual((mo.chambers(doc), len(mr.networks(doc)) > 1), ([], True))             # (back to the ground)
        self.assertAlmostEqual(min(p[2] for ends in pipes(doc).values() for p in ends), 0.0, places=3)

    def test_no_side(self):
        doc = house()
        got = run(doc, GENERATE, rain=150, rain_to="public").data
        self.assertEqual((got["out"], [n["code"] for n in got["notes"]]), (None, ["no_side"]))
        run(doc, "doc.mep.configure", sewer_side="left")                                        # (the drains': told)
        got = run(doc, GENERATE).data
        self.assertEqual((got["out"]["side"], got["out"]["side_guessed"]), ("left", True))
        self.assertIn(t("mep.rw.out_side"), got["lines"])

    def test_deeper_than_what_takes_it(self):
        doc = house()
        got = run(doc, GENERATE, **dict(OUT, rain_depth=0.4)).data
        self.assertGreater(got["out"]["short"], 0.2)
        self.assertIn("too_deep", [n["code"] for n in got["notes"]])
        self.assertEqual((faults(doc), mr.report(doc).state), (["short"], "problems"))
        self.assertTrue(all(abs(x.slope - ro.SLOPE) < 0.002 for x in mr.report(doc).out.rows if x.laid))      # (never flatter to get there)

    def test_it_stays_in_the_lot(self):
        doc = house()
        got = run(doc, GENERATE, rain=150, rain_to="ground", rain_side="down").data
        self.assertEqual(faults(doc), [])
        self.assertIn(t("mep.rw.pending.ground"), "\n".join(got["lines"]))
        lowest = min((p for ends in pipes(doc).values() for p in ends), key=lambda p: p[2])
        self.assertAlmostEqual(lowest[1], -0.1 - ro.OUT_GROUND, delta=0.15)                     # (3 m from the wall, no pipe past the last chamber)
        doc.ifc.set_lot([(-3, -1.8), (13, -1.8), (13, 10), (-3, 10)])
        got = run(doc, GENERATE).data
        self.assertIn("near_wall", [n["code"] for n in got["notes"]])

    def test_the_lot(self):
        doc = house()
        doc.ifc.set_lot([(-3, -4), (13, -4), (13, 10), (-3, 10)])
        run(doc, GENERATE, **OUT)
        self.assertEqual(faults(doc), [])
        lot = box(-3, -4, 13, 10).buffer(0.01)
        for a, b in pipes(doc).values():
            self.assertTrue(lot.contains(LineString([a[:2], b[:2]])) if math.dist(a[:2], b[:2]) > 1e-3 else True, (a, b))
        doc.ifc.set_lot([(-3, -0.2), (13, -0.2), (13, 10), (-3, 10)])                          # (the building at the limit on that side)
        got = run(doc, GENERATE).data
        self.assertEqual((got["out"], [n["code"] for n in got["notes"]]), (None, ["no_yard"]))

    def test_numbers_out_of_bounds(self):
        doc = house()
        for bad in ({"rain_depth": 0.01}, {"rain_to": "sewer"}, {"rain_depth": 50}):
            with self.assertRaises(AssertionError):
                run(doc, GENERATE, rain=150, **bad)

    def test_in_english(self):
        i18n.set_language("en")
        try:
            doc = house()
            text = "\n".join(run(doc, GENERATE, **OUT).data["lines"] + run(doc, STATE).data["lines"])
            self.assertIn("collector", text.lower())
            for word in ("coletor", "caixa", "mep."):
                self.assertNotIn(word, text.lower())
        finally:
            i18n.set_language("pt")


class ByHand(unittest.TestCase):

    def setUp(self):
        self.doc = house(storeys=2)
        run(self.doc, GENERATE, **OUT)

    def test_a_chamber_moved_stays(self):
        doc = self.doc
        one = max(mo.chambers(doc), key=lambda c: c.side)
        move(doc, [one.guid], dx=0.03, dy=0.02)
        run(doc, GENERATE)
        now = next(c for c in mo.chambers(doc) if c.guid == one.guid)
        np.testing.assert_allclose(now.at, (one.at[0] + 0.03, one.at[1] + 0.02), atol=1e-6)
        self.assertEqual(faults(doc), [])
        self.assertFalse(run(doc, GENERATE).data["settled"])
        run(doc, CLEAR, what="rain")
        self.assertEqual(([c.guid for c in mo.chambers(doc)], pipes(doc)), ([one.guid], {}))

    def test_locked_they_all_stay(self):
        doc = self.doc
        run(doc, LOCK_PIPES, elements=[next(iter(pipes(doc)))])
        before = picture(doc)
        got = run(doc, GENERATE, rain=400, rain_side="right").data
        self.assertEqual([x for x in picture(doc) if x[0] != "gutter"], [x for x in before if x[0] != "gutter"])
        self.assertEqual(got["out"], None)
        run(doc, CLEAR, what="rain")
        self.assertEqual(len(mo.chambers(doc)), sum(1 for x in before if x[0] == mo.CHAMBER))

    def test_a_collector_drawn_on_by_hand_is_not_laid_again(self):
        doc = self.doc
        row = max((x for x in mr.report(doc).out.rows if x.laid), key=lambda x: x.length)
        move(doc, [row.guid], dz=-0.05)
        before = picture(doc)
        got = run(doc, GENERATE).data
        self.assertTrue(any(line.endswith(t("mep.rw.stays", n=1)[-20:]) for line in got["lines"]), got["lines"])
        self.assertEqual((got["settled"], picture(doc)), (False, before))
        self.assertEqual({state for _n, state in mr.networks(doc)}, {"by_hand"})

    def test_the_other_side(self):
        doc, steps = self.doc, len(self.doc._undo)
        run(doc, GENERATE, rain_side="up")
        self.assertEqual((faults(doc), len(doc._undo), len(mr.networks(doc))), ([], steps + 1, 1))
        self.assertGreater(min((p for ends in pipes(doc).values() for p in ends), key=lambda p: p[2])[1], 7.0)

    def test_never_with_the_sewers(self):
        """The drains laid after the rain, in its way: the rain goes under them."""
        doc = self.doc
        level = min(doc.storeys(), key=lambda s: s[2])
        doc.active_storey = level[0]
        bim.add_room(doc, (5.0, 3.0), "WC")
        for x, kind in ((4.0, "wc"), (5.2, "basin")):
            bim.add_fixture(doc, np.array((x, 0.11, level[2])), kind, 0.0)
        run(doc, "doc.mep.water.generate", what="drains", sewer_side="down")
        run(doc, UPDATE)
        self.assertEqual(faults(doc), [])
        nodes = mep.graph(doc)
        self.assertEqual([f.code for f in nodes.findings if f.code in ("mixed_potable", "mixed")], [])
        for net, _s in mr.networks(doc):
            self.assertEqual(set(net.systems), {"rain"})
        chambers = {c.guid for c in mo.chambers(doc)} | {c.guid for c in ms.chambers(doc)}
        self.assertTrue(ms.chambers(doc))
        between = [c for c in clashes.find(doc) if {doc.ifc.system_of(c.a), doc.ifc.system_of(c.b)} & {"rain"} or {c.a, c.b} <= chambers]
        self.assertEqual([(doc.get(c.a).name, doc.get(c.b).name) for c in between], [])


class Footings(unittest.TestCase):
    """No footing is pierced: the pipe steps out past it, or stops at the ground (§40)."""

    def on(self, *places, spec):
        doc = house()
        for place in places or [bim.footing_place(doc, o.id, spec) for o in list(doc.objects.values()) if o.ifc_class.startswith("IfcWall")]:
            bim.add_footing(doc, place, spec)
        return doc, run(doc, GENERATE, **OUT).data, [o.id for o in doc.objects.values() if o.ifc_class == "IfcFooting"]

    def through(self, doc, strips):
        return [(doc.get(c.a).name, doc.get(c.b).name) for c in clashes.find(doc) if {c.a, c.b} & set(strips) and {c.a, c.b} & ({*pipes(doc)} | {c.guid for c in mo.chambers(doc)})]

    def test_the_foot_of_the_pipe_steps_past_it(self):
        doc, got, strips = self.on(spec=catalog.BY_KEY["sapata_corrida_50"])
        self.assertEqual((len(strips), self.through(doc, strips), faults(doc)), (4, [], []))
        self.assertTrue(any(t("mep.rw.note.past_footing", n=len(got["downpipes"]), cm="|").split("|")[0] in line for line in got["lines"]), got["lines"])
        self.assertTrue(got["settled"])
        for ends in pipes(doc).values():                                                # (always two bends of 45°, never one of 90°)
            down = abs(ends[0][2] - ends[1][2]) / math.dist(ends[0], ends[1])
            self.assertTrue(down < 0.02 or down > 0.70, (ends, down))
        before = picture(doc)
        run(doc, GENERATE)
        self.assertEqual(picture(doc), before)

    def test_a_raft_is_told_and_never_pierced(self):
        doc, got, strips = self.on(((5.0, 3.5), (1.0, 0.0), 12.0, 9.0, 0.0), spec=catalog.BY_KEY["sapata_80"])    # (1 m out of the walls all round)
        self.assertEqual((self.through(doc, strips), mo.chambers(doc), got["settled"]), ([], [], True))
        self.assertTrue(any(line.startswith(t("mep.rw.note.over_footing", n=len(got["downpipes"]))) for line in got["lines"]), got["lines"])

    def test_one_standing_alone_is_gone_round(self):
        doc, _got, strips = self.on(*(((x, 3.5), (1.0, 0.0), 0.8, 0.8, 0.0) for x in (-0.9, 10.9)), spec=catalog.BY_KEY["sapata_80"])
        self.assertEqual((len(strips), self.through(doc, strips), faults(doc)), (2, [], []))


class Shared(unittest.TestCase):

    def test_a_gutter_deleted_the_rest_goes_on(self):
        doc = house(form="gable")
        run(doc, GENERATE, **OUT)
        self.assertEqual((len(mr.networks(doc)), len(things(doc, "outlet"))), (1, len(mr.report(doc).downs)))
        before, steps = picture(doc), len(doc._undo)
        bim.delete(doc, [things(doc, "gutter")[0]])
        self.assertEqual((len(doc._undo), len(mr.networks(doc)), faults(doc)), (steps + 1, 1, ["bare"]))
        self.assertLess(len(things(doc, "outlet")), sum(1 for x in before if x[0] == "outlet"))
        self.assertEqual([f.code for f in mep.graph(doc).findings], [])
        doc.undo()
        self.assertEqual(picture(doc), before)

    def test_nothing_to_drain(self):
        doc = Document()
        self.assertEqual(run(doc, GENERATE, **OUT).data["out"], None)


if __name__ == "__main__":
    unittest.main()
