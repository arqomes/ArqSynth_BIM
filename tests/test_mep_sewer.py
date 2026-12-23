"""(0.731) The drains' way out: how high a stack opens, where the buried pipes get their inspection chambers and how big, whether
the drains get to the network by their own weight, what is missing for a network to be told as sized; on a project, the chambers
made with the drains, kept when the architect changed or locked them, and the state told (docs/ARQSYNTH_AUTOMEP.md §7-H)."""

import math
import os
import sys
import tempfile
import unittest

import numpy as np
from shapely.geometry import box

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from arqbim import i18n  # noqa: E402
from arqbim.core import drainage as dr  # noqa: E402
from arqbim.core.automation import native  # noqa: E402
from arqbim.core.mep import plumbing as pl  # noqa: E402
from arqbim.core.mep import routes as rt  # noqa: E402
from arqbim.core.mep import sewer as sw  # noqa: E402
from arqbim.core.mep import states as st  # noqa: E402
from arqbim.core.mep import vents  # noqa: E402
from arqbim.i18n import t  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import automation, bim, clashes, drain_calc, mep, mep_center, mep_size, networks_report  # noqa: E402
from arqbim.model import mep_sewer as ms  # noqa: E402
from arqbim.model.document import Document  # noqa: E402
from tests.test_mep_water import house, pipes, run  # noqa: E402

FLAT = [[(-20, -20, 6.0), (20, -20, 6.0), (20, 20, 6.0)], [(-20, -20, 6.0), (20, 20, 6.0), (-20, 20, 6.0)]]
STEEP = [[(-20, -20, 6.0), (20, -20, 6.0), (20, 20, 26.0)], [(-20, -20, 6.0), (20, 20, 26.0), (-20, 20, 26.0)]]
OUT = {"sewer": "public", "sewer_side": "down"}


def site(rooms=(), taken=(), under=(), footprint=None):
    return sw.Site(sw.Cover(street=0.0), 0.0, footprint, list(rooms), list(taken), list(under))


# ---------------------------------------------------------------- the rules

class Rules(unittest.TestCase):
    def test_how_high_a_stack_opens(self):
        for roof, terrace, want in ((FLAT, True, (8.0, "terrace")), (FLAT, False, (6.5, "roof")), (STEEP, True, (16.5, "roof"))):
            self.assertEqual(sw.opens_at(sw.Cover(np.array(roof, float)), (0.0, 0.0), 4.0, 9.0, terrace), want)
        self.assertEqual(sw.opens_at(sw.Cover(), (0.0, 0.0), 4.0, 9.0), (9.0, "none"))
        # a window near it, higher than the roof it comes out of
        near, far = ([(2.0, 0.0, 0.5, 8.2)], [(9.0, 0.0, 0.5, 8.2)])
        self.assertEqual(sw.opens_at(sw.Cover(np.array(FLAT, float), heads=near), (0.0, 0.0), 4.0, 9.0), (9.2, "opening"))
        self.assertEqual(sw.opens_at(sw.Cover(np.array(FLAT, float), heads=far), (0.0, 0.0), 4.0, 9.0), (8.0, "terrace"))

    def test_the_network_is_deep_enough_or_not(self):
        self.assertEqual(sw.fits(-1.0, 0.0, 1.5), 0.0)
        self.assertAlmostEqual(sw.fits(-1.0, 0.0, 0.6), 0.4)
        self.assertEqual(sw.fits(-1.0, 0.0, 0.98), 0.0)             # (a rounding is no fault)

    def test_a_chamber_as_wide_as_its_depth_asks(self):
        self.assertEqual([sw.side_for(d) for d in (0.40, 0.75, 0.95, 1.00, 2.45, 2.50)], [0.40, 0.60, 0.80, 1.00, 1.00, 1.25])

    def test_the_ventilation(self):
        self.assertFalse(vents.needs_column(34.0, 900.0) or vents.needs_column(40.0, 600.0))
        self.assertTrue(vents.needs_column(36.0, 701.0))
        self.assertAlmostEqual(vents.column(12.0, 100.0), 0.3901 * 12.0 ** 0.187 * 100.0, 6)
        reach = [vents.reach("basin", s) for s in (0.01, 0.02, 0.03, 0.04)]
        self.assertEqual(reach, sorted(reach, reverse=True))        # (the steeper, the sooner the trap is emptied)
        self.assertEqual([vents.cleanouts(n) for n in (1, 2, 4, 5)], [1, 2, 2, 3])


class Chambers(unittest.TestCase):
    def spots(self, runs, where=None, angle=0.0):
        return sw.spots(sw.lines_of(runs), angle, where or site())

    def test_where_it_turns_meets_and_leaves(self):
        runs = [([(0, 0, -0.5), (0, -4, -0.58), (6, -4, -0.7)], None), ([(3, 0, -0.5), (3, -4, -0.58)], 0)]
        spots, faults = self.spots(runs)
        self.assertEqual(faults, [])
        self.assertEqual([s.kind for s in spots], ["end", "join", "turn", "turn", "turn"])      # (and the feet: they are outside)
        for s in spots:
            self.assertGreaterEqual(s.side, sw.side_for(s.deep))
            self.assertGreaterEqual(s.deep, sw.SUMP)

    def test_never_more_than_15_m_with_none(self):
        spots, _faults = self.spots([([(0, 0, -0.5), (40, 0, -1.3)], None)])
        at = sorted(s.at[0] for s in spots)
        self.assertEqual((at[0], at[-1]), (0.0, 40.0))
        self.assertLessEqual(max(b - a for a, b in zip(at, at[1:])), sw.EVERY + 1e-6)

    def test_two_that_would_touch_are_one(self):
        spots, _faults = self.spots([([(0, 0, -0.5), (6, 0, -0.62), (6, 0.5, -0.63), (12, 0.5, -0.75)], None)])
        self.assertEqual(len(spots), 3)                             # (the two bends in one, that takes both in)
        both = next(s for s in spots if s.kind == "turn" and s.at[0] > 1.0)
        self.assertTrue(sw.holds(both.side, both.deep, both.at, 0.0, [(6, 0), (6, 0.5)]))

    def test_none_in_a_bedroom_nor_under_a_wall(self):
        inside = box(0, 0, 10, 10)
        room = lambda use: site([(box(0.2, 0.2, 9.8, 9.8), use)], footprint=inside)        # noqa: E731
        runs = [([(2, 2, -0.5), (2, 5, -0.56), (-2, 5, -0.64)], None)]
        for use, faults in (("quarto", ["living"]), ("lavandaria", [])):
            spots, found = self.spots(runs, room(use))
            self.assertEqual([f.code for f in found], faults)
            self.assertEqual(any(s.sealed for s in spots), use != "quarto")
        wall = site([(box(0.2, 0.2, 9.8, 4.0), "lavandaria")], footprint=inside)
        self.assertIn("wall", [f.code for f in self.spots(runs, wall)[1]])

    def test_one_by_a_stacks_foot_where_it_opens(self):
        inside, runs = box(0, 0, 10, 10), [([(5, 5, -0.5), (5, -2, -0.64)], None)]
        laundry = [(box(0.2, 0.2, 9.8, 9.8), "lavandaria")]
        spots, faults = self.spots(runs, site(laundry, footprint=inside))
        near = next(s for s in spots if s.kind == "air")
        half = sw.outer(near.side, near.deep) / 2
        self.assertTrue(near.sealed and not faults)
        self.assertTrue(sw.BESIDE_FOOT - 1e-6 <= 5.0 - near.at[1] - half <= sw.FOOT)
        # not under a washing machine: past it, or nowhere
        spots, _f = self.spots(runs, site(laundry, [box(4, 3, 6, 4.8)], footprint=inside))
        self.assertNotIn("air", [s.kind for s in spots])
        spots, _f = self.spots(runs, site([(box(0.2, 0.2, 9.8, 9.8), "quarto")], footprint=inside))
        self.assertNotIn("air", [s.kind for s in spots])

    def test_one_that_does_not_open_is_told(self):
        runs = [([(0, 0, -0.5), (6, 0, -0.62)], None)]
        for where in (site(taken=[box(5.8, -1, 8, 1)]), site(under=[box(6.2, -1, 8, 1)])):
            self.assertIn("shut", [f.code for f in self.spots(runs, where)[1]])
        self.assertEqual(self.spots(runs, site(taken=[box(7, -1, 8, 1)]))[1], [])

    def test_at_an_angle_the_same(self):
        a = math.radians(27.0)
        c, s = math.cos(a), math.sin(a)
        runs = [([(0, 0, -0.5), (0, -4, -0.58), (6, -4, -0.7)], None), ([(3, 0, -0.5), (3, -4, -0.58)], 0)]
        turned = [([(x * c - y * s, x * s + y * c, z) for x, y, z in points], into) for points, into in runs]
        straight, _f = self.spots(runs)
        other, _f = self.spots(turned, angle=a)
        self.assertEqual(sorted((x.kind, x.side, x.deep) for x in straight), sorted((x.kind, x.side, x.deep) for x in other))


class Ways(unittest.TestCase):
    def test_nothing_comes_from_outside_to_the_last_chamber(self):
        ground = rt.Storey(corners=[(box(-50, -0.8, 50, 0), 1.0)])
        way = rt.way(ground, (4.0, 5.0), start=(0.0, -1.0), start_shut=(0.0, -1.0))
        self.assertGreaterEqual(way.points[1][1], -1.0 - 1e-6)

    def test_what_is_left_to_pay_is_never_overrated(self):
        """The same way with the estimate of the ground's search and with the plain one."""
        zones = [(box(1, 1, 6, 6), 1.5), (box(3, -1, 4, 4), 6.0)]
        boxes = [np.array([(5, 5), (7, 5), (7, 8), (5, 8)], float)]
        far = [(box(90, 90, 91, 91), 1.0)]                          # (a corner's price nowhere near: only the estimate changes)
        for goal in ((8.0, 3.0), (6.5, 9.0), (2.0, 7.5)):
            plain = rt.way(rt.Storey(boxes, zones), goal, start=(0.0, 0.0))
            ground = rt.way(rt.Storey(boxes, zones, corners=far), goal, start=(0.0, 0.0))
            self.assertAlmostEqual(plain.cost, ground.cost, 6)


# ---------------------------------------------------------------- on a project

def roofed(heater=False):
    """The house of the water's tests with its slabs: a flat roof."""
    doc = house(heater)
    slab = next(s for k, s in catalog.BY_KEY.items() if k.startswith("laje"))
    levels = sorted(doc.storeys(), key=lambda s: s[2])
    for z in (3.0, 6.0):
        doc.active_storey = levels[1][0]
        bim.add_slab(doc, np.array((0.0, 0.0, z)), 8.0, 5.0, slab)
    doc.active_storey = levels[0][0]
    return doc


def boxes_of(doc):
    return {c.guid: (c.at, c.side, c.deep, c.top, c.last) for c in ms.chambers(doc)}


def sewage(doc):
    return next(n for n in mep_size.report(doc, "drains").nets if n.system == "sewage")


class Project(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        i18n.set_language("pt")
        cls.doc = roofed()
        run(cls.doc, "doc.mep.configure", OUT)
        cls.made = run(cls.doc, "doc.mep.water.generate", {"what": "drains"})
        cls.base = len(cls.doc._undo)

    def tearDown(self):
        while len(self.doc._undo) > self.base:
            self.doc.undo()

    def test_made_with_the_drains_in_one_step(self):
        self.assertEqual(self.made.undo_steps, 1)
        found = ms.chambers(self.doc)
        self.assertEqual({c.guid for c in found}, set(self.made.data["chambers"]))
        self.assertEqual([c.name for c in found if c.last == "end"], [t("mep.out.last.end")])
        self.assertTrue(all(c.state == "free" for c in found))
        checked = ms.check(self.doc, next(n for n in drain_calc.networks(self.doc) if n["fixtures"]))
        self.assertEqual(checked.problems, [])

    def test_again_nothing(self):
        before = boxes_of(self.doc)
        for name, params in (("doc.mep.water.generate", {"what": "drains"}), ("doc.mep.sewer.chambers", {}), ("doc.mep.update", {})):
            again = run(self.doc, name, params)
            self.assertEqual((again.undo_steps, boxes_of(self.doc)), (0, before), name)
        run(self.doc, "doc.mep.size", {"what": "drains"})
        self.assertTrue(ms.plan(self.doc).idle)                     # (sizing moves none)

    def test_what_is_there_is_not_the_whole_of_it(self):
        """Joined from end to end and sized, it is told as sized only when where it goes is known."""
        doc = self.doc
        run(doc, "doc.mep.size", {"what": "drains"})
        net = sewage(doc)
        self.assertEqual((net.calc, net.missing), (st.PENDING, ["sewer_depth"]))
        run(doc, "doc.mep.configure", {"sewer_depth": 2.0})
        self.assertEqual((sewage(doc).calc, sewage(doc).missing), (st.SIZED, []))
        run(doc, "doc.mep.configure", {"sewer_depth": 0.4})
        net = sewage(doc)
        self.assertEqual((net.calc, [c for c, _g in net.problems]), (st.PROBLEMS, ["too_deep"]))
        lines = run(doc, "doc.mep.sewer.state").data["lines"]
        self.assertTrue(any(t("mep.out.study") in line for line in lines))
        run(doc, "doc.mep.configure", {"sewer": "own"})             # (no tank is designed here: never sized)
        self.assertEqual((sewage(doc).calc, sewage(doc).missing), (st.PENDING, ["treatment"]))
        self.assertIn(t("mep.out.to.own"), run(doc, "doc.mep.sewer.state").data["lines"])
        run(doc, "doc.mep.configure", {"sewer": "unknown"})
        self.assertEqual(sewage(doc).missing, ["sewer"])

    def test_a_shallow_network_takes_no_slope_away(self):
        doc = self.doc
        before = {g: doc.ifc.segment_params(g) for g in pipes(doc) if doc.get(g).ifc_class == "IfcPipeSegment"}
        run(doc, "doc.mep.configure", {"sewer_depth": 0.4})
        run(doc, "doc.mep.water.generate", {"what": "drains"})
        for net in drain_calc.networks(doc):
            for row in net["pipes"].values():
                self.assertTrue(row["upright"] or row["tail"] or row["slope"] >= dr.SLOPE_MIN - 1e-6)
        self.assertEqual(set(before), {g for g in pipes(doc) if doc.get(g).ifc_class == "IfcPipeSegment"})

    def test_the_stacks_open_over_the_terrace(self):
        net = next(n for n in drain_calc.networks(self.doc) if n["fixtures"])
        top = max(hi for _lo, hi in (self.doc.get(g).mesh.bounds() for g in pipes(self.doc)) for hi in [hi[2]])
        for one in ms.check(self.doc, net).tops:
            self.assertEqual(one.why, "terrace")
            self.assertAlmostEqual(one.open_z, one.asked, 2)
            self.assertLess(abs(one.open_z - top), 0.05)
        run(self.doc, "doc.mep.configure", {"terrace": "no"})       # (nobody goes there: half a metre does)
        run(self.doc, "doc.mep.water.generate", {"what": "drains"})
        net = next(n for n in drain_calc.networks(self.doc) if n["fixtures"])
        self.assertEqual({one.why for one in ms.check(self.doc, net).tops}, {"roof"})

    def test_a_pipe_cut_short_does_not_reach_the_air(self):
        doc = self.doc
        net = next(n for n in drain_calc.networks(doc) if n["fixtures"])
        top = ms.check(doc, net).tops[0].top
        bim.delete(doc, [top])
        net = next(n for n in drain_calc.networks(doc) if n["fixtures"])
        self.assertIn(ms.check(doc, net).problems[0][0], ("no_top", "low_top"))

    def test_the_architects_measures_stay(self):
        doc = self.doc
        guid = next(c.guid for c in ms.chambers(doc) if not c.last)
        at = next(c.at for c in ms.chambers(doc) if c.guid == guid)
        done = run(doc, "doc.mep.sewer.chamber", {"element": guid, "side": 1.2, "deep": 1.4})
        self.assertEqual((done.undo_steps, done.data["fits"]), (1, True))
        now = next(c for c in ms.chambers(doc) if c.guid == guid)
        self.assertLess(math.dist(now.at, at), 1e-3)                # (its middle does not move)
        self.assertEqual((now.side, now.deep, now.state), (1.2, 1.4, "by_hand"))
        run(doc, "doc.mep.water.generate", {"what": "drains"})
        self.assertIn(guid, boxes_of(doc))
        self.assertEqual(run(doc, "doc.mep.sewer.chamber", {"element": guid, "side": 1.2}).undo_steps, 0)
        small = run(doc, "doc.mep.sewer.chamber", {"element": guid, "deep": 0.4})
        self.assertFalse(small.data["fits"])
        net = next(n for n in drain_calc.networks(doc) if n["fixtures"])
        self.assertIn(("small_chamber", [guid]), ms.check(doc, net).problems)

    def test_one_taken_away_comes_back_and_one_locked_stays(self):
        doc, before = self.doc, boxes_of(self.doc)
        first = next(iter(before))
        bim.delete(doc, [first])
        run(doc, "doc.mep.update")
        self.assertEqual(sorted(boxes_of(doc).values()), sorted(before.values()))
        guid = next(iter(boxes_of(doc)))
        run(doc, "doc.mep.water.lock", {"elements": [guid], "locked": True})
        self.assertEqual(next(c.state for c in ms.chambers(doc) if c.guid == guid), "locked")
        run(doc, "doc.mep.configure", {"sewer_side": "up"})
        run(doc, "doc.mep.water.generate", {"what": "drains"})
        self.assertIn(guid, boxes_of(doc))

    def test_cleared_with_the_drains(self):
        run(self.doc, "doc.mep.water.clear")
        self.assertEqual((boxes_of(self.doc), pipes(self.doc)), ({}, set()))

    def test_the_drains_go_through_a_chamber(self):
        mine = set(boxes_of(self.doc))
        self.assertFalse([c for c in clashes.find(self.doc) if c.a in mine or c.b in mine
                          and self.doc.get(c.a).ifc_class.startswith("IfcPipe")])
        self.assertNotIn("services", [c.code for c in mep.crossings(self.doc)[0]])

    def test_in_the_centre_and_in_the_report(self):
        rows = []

        def walk(these):
            for r in these:
                rows.append(r.title)
                walk(r.rows)
        walk(mep_center.rows(self.doc, mep_center.read(self.doc)))
        self.assertIn(t("mep.ce.chambers", n=len(ms.chambers(self.doc))), rows)
        html = networks_report.report_html(self.doc)
        for text in (t("nrep.h.out"), t("mep.out.to.public")):
            self.assertIn(text, html)
        self.assertNotRegex(html, r"mep\.out|mep\.size|nrep\.")

    def test_kept_in_the_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "casa.ifc")
            self.doc.save(path)
            other = Document()
            other.open(path)
            self.assertEqual(sorted(boxes_of(other).values()), sorted(boxes_of(self.doc).values()))
            self.assertEqual(len(other.ifc.file.by_type("IfcDistributionChamberElement")), len(boxes_of(self.doc)))
            self.assertTrue(ms.plan(other).idle)

    def test_only_a_chamber_has_a_chambers_measures(self):
        from arqbim.model import commands
        wrong = commands.run(self.doc, "doc.mep.sewer.chamber", {"element": next(iter(pipes(self.doc))), "deep": 1.0})
        self.assertEqual((wrong.ok, wrong.message), (False, t("mep.out.err.which")))
        for values in ({"sewer_out": 0.1}, {"sewer_depth": 0.05}, {"sewer_depth": 40}):
            self.assertFalse(commands.run(self.doc, "doc.mep.configure", values).ok, values)

    def test_the_automation(self):
        doc = self.doc
        for lang in ("pt", "en"):
            flow = native.get("esgotos_rua", lang)
            self.assertEqual([s.command for s in flow.steps], ["doc.mep.configure", "doc.mep.water.generate", "doc.mep.sewer.chambers",
                                                               "doc.mep.size", "doc.mep.sewer.state"])
        done = automation.run(doc, native.get("esgotos_rua"), {"sewer": "public", "sewer_side": "left", "sewer_depth": 2.5},
                              automation.context_of(doc))
        self.assertEqual((done.state, done.undo_steps), ("done", 1))
        self.assertEqual(sewage(doc).calc, st.SIZED)


class Own(unittest.TestCase):
    """The drains the architect drew."""

    def test_only_when_asked(self):
        i18n.set_language("pt")
        doc = roofed()
        run(doc, "doc.mep.configure", OUT)
        run(doc, "doc.mep.water.generate", {"what": "drains"})
        run(doc, "doc.mep.water.lock", {"elements": sorted(pipes(doc)), "locked": True})
        held = boxes_of(doc)
        run(doc, "doc.mep.sewer.chambers")
        self.assertEqual(boxes_of(doc), held)                       # (a locked network keeps its own)
        self.assertEqual(run(doc, "doc.mep.water.clear").undo_steps, 0)
        self.assertEqual(boxes_of(doc), held)


class Difficult(unittest.TestCase):
    def test_no_roof_no_street_and_no_drains(self):
        i18n.set_language("pt")
        doc = house(False)                                          # (no slab at all: nothing to tell the height by)
        self.assertEqual(run(doc, "doc.mep.sewer.state").data["words"], t("mep.data.out_none"))
        run(doc, "doc.mep.water.generate", {"what": "drains"})      # (the side not said: no collector, no chamber)
        self.assertEqual(ms.chambers(doc), [])
        self.assertEqual(run(doc, "doc.mep.sewer.chambers").data["words"], t("mep.data.chambers_none"))
        run(doc, "doc.mep.water.generate", {"what": "drains", "sewer_side": "down"})
        self.assertIn("roof", sewage(doc).missing)
        empty = Document()
        self.assertEqual(run(empty, "doc.mep.sewer.state").data["networks"], [])
        self.assertEqual(run(empty, "doc.mep.sewer.chambers").undo_steps, 0)

    def test_a_wall_outside(self):
        """No chamber where one could not be opened: under a garden wall."""
        i18n.set_language("pt")
        doc = roofed()
        bim.add_wall(doc, np.array((-3.0, -1.2, 0.0)), np.array((3.4, -1.2, 0.0)), catalog.BY_KEY["parede_alv_15"])
        run(doc, "doc.mep.configure", OUT)
        run(doc, "doc.mep.water.generate", {"what": "drains"})
        net = next(n for n in drain_calc.networks(doc) if n["fixtures"])
        self.assertNotIn("shut_chamber", [c for c, _g in ms.check(doc, net).problems])

    def test_a_lot(self):
        """The last chamber is in the lot; with no room for it there, it is told."""
        i18n.set_language("pt")
        doc = roofed()
        doc.ifc.set_lot([(-3, -4), (11, -4), (11, 8), (-3, 8)])
        run(doc, "doc.mep.configure", OUT)
        made = run(doc, "doc.mep.water.generate", {"what": "drains"})
        self.assertNotIn(t("mep.water.note.no_yard"), made.data["lines"])
        last = next(c for c in ms.chambers(doc) if c.last)
        self.assertTrue(-4.0 < last.at[1] < 0.0)
        doc.ifc.set_lot([(-3, -0.4), (11, -0.4), (11, 8), (-3, 8)])     # (the building at the limit on that side)
        run(doc, "doc.mep.water.clear")
        made = run(doc, "doc.mep.water.generate", {"what": "drains"})
        self.assertIn(t("mep.water.note.no_yard"), " ".join(made.data["lines"]))
        self.assertTrue(all(c.at[1] < 0.0 for c in ms.chambers(doc) if c.last))        # (outside, never in the house)


class Words(unittest.TestCase):
    def test_in_english_too(self):
        doc = roofed()
        i18n.set_language("en")
        try:
            run(doc, "doc.mep.configure", OUT)
            said = run(doc, "doc.mep.water.generate", {"what": "drains"}).data["lines"]
            for values in ({}, {"sewer_depth": 0.4}, {"sewer_depth": 2.0}, {"sewer": "shared"}, {"sewer": "own"}, {"sewer": "existing"}):
                run(doc, "doc.mep.configure", values)
                said += run(doc, "doc.mep.sewer.state").data["lines"]
            told = " ".join(said)
            self.assertNotRegex(told, r"mep\.|\{|\}")
            self.assertNotRegex(told, r"\b(rede|caixa|esgotos|prumada|tampa|cobertura)\b")
        finally:
            i18n.set_language("pt")

    def test_every_fault_and_every_place_has_words(self):
        for code in ("living", "wall", "far", "shut"):
            t("mep.out.fault." + code, n=1)
        for code in ("no_top", "low_top", "column", "wc_soap", "no_chamber", "no_last", "no_place", "far_chambers", "small_chamber",
                     "shut_chamber", "too_deep"):
            t("mep.size.bad." + code, n=1, names="")
            t("mep.opt.problem." + code)
        for code in ("sewer", "sewer_depth", "treatment", "lift", "roof", "far_foot"):
            t("mep.size.miss." + code)
        self.assertEqual(pl.MIN_DRAIN < pl.CHAMBERS, True)


if __name__ == "__main__":
    unittest.main()
