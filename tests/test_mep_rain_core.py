"""0.741 — the rainwater's arithmetic (arqbim/core/mep/rain.py, core/rainwater.py): what gutters and downpipes carry against the regulation's
formulas worked out by hand, where the water of each roof plane goes, the eaves, how many downpipes a run needs and where, a flat roof's
drains. No document, no Qt."""

import math
import os
import sys
import unittest

import numpy as np
from shapely.geometry import Polygon, box

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from arqbim.core import rainwater  # noqa: E402
from arqbim.core.mep import rain as rn  # noqa: E402


def slope(ring, way, degrees, low):
    """A Plane over `ring` falling `way`, its lowest point at `low`."""
    k = math.tan(math.radians(degrees))
    normal = np.array((way[0] * k, way[1] * k, 1.0))
    far = max(ring.exterior.coords, key=lambda p: p[0] * way[0] + p[1] * way[1])
    return rn.plane("r", ring, normal / np.linalg.norm(normal), (far[0], far[1], low))


def gable(w=10.0, d=6.0, degrees=25.0, low=3.0):
    return [slope(box(0, 0, w, d / 2), (0, -1), degrees, low), slope(box(0, d / 2, w, d), (0, 1), degrees, low)]


def hip(w=10.0, d=6.0, low=3.0):
    h = d / 2
    return [slope(Polygon([(0, 0), (w, 0), (w - h, h), (h, h)]), (0, -1), 25, low), slope(Polygon([(w, d), (0, d), (h, h), (w - h, h)]), (0, 1), 25, low),
            slope(Polygon([(0, d), (0, 0), (h, h)]), (-1, 0), 25, low), slope(Polygon([(w, 0), (w, d), (w - h, h)]), (1, 0), 25, low)]


class Carries(unittest.TestCase):

    def test_the_mouth_by_hand(self):
        d, h = 0.069, 0.07                                  # (75 mm outside; art. 231.º 4: (α + β·H/D)·π·D·H·√(2gH))
        by_hand = 1000 * (0.453 + 0.350 * h / d) * math.pi * d * h * math.sqrt(2 * 9.81 * h)
        self.assertAlmostEqual(rainwater.mouth_capacity(69.0, 70.0), by_hand, places=9)
        self.assertEqual((rainwater.mouth_capacity(0, 70), rainwater.mouth_capacity(69, 0)), (0.0, 0.0))
        self.assertAlmostEqual(rn.pipe_carries(0.075), 2.5e-4 * 0.25 ** (-1 / 6) * 69.0 ** (8 / 3) * 0.33 ** (5 / 3), places=6)
        self.assertEqual(rn.pipe_carries(0.075, 0.07), min(rn.pipe_carries(0.075), by_hand))
        self.assertLess(rn.pipe_carries(0.110, rn.OVER_DRAIN), rn.pipe_carries(0.110))         # (a wide pipe under little water: its mouth says)

    def test_the_gutters_water_is_seven_tenths_of_it(self):
        self.assertAlmostEqual(rn.gutter_section(0.15, 0.10), 150 * 70, places=6)
        self.assertAlmostEqual(rn.gutter_carries(0.15, 0.10), 0.9 * 3.48e-5 * 10500 ** 1.25, places=9)
        self.assertAlmostEqual(rn.gutter_section(0.15, 0, True, 1.0), math.pi * 75 ** 2 / 2, places=4)                      # (full: half a circle)
        r, d = 75.0, 52.5
        self.assertAlmostEqual(rn.gutter_section(0.15, 0, True), r * r * math.acos((r - d) / r) - (r - d) * math.sqrt(2 * r * d - d * d), places=6)
        self.assertAlmostEqual(rn.head_of(0.15, 0.10), 0.07)
        self.assertAlmostEqual(rn.head_of(0.15, 0.10, True), 0.0525)

    def test_the_smallest_pipe_that_does(self):
        self.assertEqual(rn.pipe_for(None), 0)
        most = [rn.pipe_carries(d, 0.14) for _k, d in rn.PIPES]
        self.assertEqual(most, sorted(most))
        self.assertEqual([rn.pipe_for(q - 0.01, 0.14) for q in most], list(range(len(most))))
        self.assertIsNone(rn.pipe_for(most[-1] + 1, 0.14))
        self.assertGreaterEqual(rn.PIPES[0][1], rn.LEAST_PIPE)                                 # (art. 232.º)


class Water(unittest.TestCase):

    def test_two_waters(self):
        w = rn.trace(gable())
        self.assertAlmostEqual(sum(x.area for x in w.leaves), 60.0, places=3)
        found = sorted(rn.eaves(w.leaves), key=lambda e: e.a[1])
        self.assertEqual([(round(e.length, 3), round(e.area, 2), e.level) for e in found], [(10.0, 30.0, True), (10.0, 30.0, True)])
        self.assertEqual([tuple(np.round(e.out, 6) + 0.0) for e in found], [(0.0, -1.0), (0.0, 1.0)])
        for e in found:                                     # (the outside is on its right)
            d = np.subtract(e.b, e.a)[:2] / e.length
            self.assertAlmostEqual(float(d[1] * e.out[0] - d[0] * e.out[1]), 1.0, places=6)

    def test_a_hip_gives_each_eave_its_own(self):
        found = sorted(rn.eaves(rn.trace(hip()).leaves), key=lambda e: round(e.area, 3))
        self.assertEqual([round(e.area, 2) for e in found], [9.0, 9.0, 21.0, 21.0])
        one = found[-1]
        run = rn.Run(one.length, one.loads)
        self.assertAlmostEqual(run.upto(5.0), 10.5, places=1)                       # (half of it before the middle…)
        self.assertLess(run.upto(1.0), 2.1)                                         # (…and little by its corner)

    def test_a_lower_roof_takes_the_upper_ones_water(self):
        upper, lower = slope(box(0, 3, 10, 6), (0, -1), 25, 5.0), slope(box(0, 0, 10, 3), (0, -1), 10, 5.0 - 3 * math.tan(math.radians(10)))
        found = rn.eaves(rn.trace([upper, lower]).leaves)
        self.assertEqual([(round(e.area, 2), round(e.a[1], 3)) for e in found], [(60.0, 0.0)])

    def test_a_level_valley_holds_its_water(self):
        w = rn.trace([slope(box(0, 0, 10, 3), (0, 1), 10, 3.0), slope(box(0, 3, 10, 6), (0, -1), 10, 3.0)])
        self.assertAlmostEqual(sum(a for _p, a, _r in w.held), 60.0, places=2)
        self.assertFalse(w.leaves)

    def test_a_valley_that_falls_brings_it_to_the_eaves(self):
        k = math.tan(math.radians(25.0))                    # (an L of two gables, 6 m wide each)
        ring_a = [Polygon([(0, 0), (12, 0), (12, 3), (3, 3)]), Polygon([(3, 3), (12, 3), (12, 6), (6, 6)])]
        ring_b = [Polygon([(0, 0), (3, 3), (3, 12), (0, 12)]), Polygon([(3, 3), (6, 6), (6, 12), (3, 12)])]
        low = 3.0
        planes = [slope(ring_a[0], (0, -1), 25, low), slope(ring_a[1], (0, 1), 25, low), slope(ring_b[0], (-1, 0), 25, low), slope(ring_b[1], (1, 0), 25, low)]
        self.assertAlmostEqual(planes[1].height((6, 6)), planes[3].height((6, 6)), places=6)
        self.assertAlmostEqual(planes[1].height((3, 3)), low + 3 * k, places=6)
        w = rn.trace(planes)
        self.assertAlmostEqual(sum(x.area for x in w.leaves), sum(p.ring.area for p in planes), places=2)
        self.assertFalse(w.held)

    def test_flat_is_told_apart(self):
        w = rn.trace([rn.plane("r", box(0, 0, 8, 5), (0, 0, 1), (0, 0, 3))])
        self.assertEqual((len(w.flat), w.leaves, w.held), (1, [], []))
        top, side = rn.plane("r", box(0, 2, 10, 4), (0, 0, 1), (0, 2, 4)), slope(box(0, 0, 10, 2), (0, -1), 30, 4 - 2 * math.tan(math.radians(30)))
        w = rn.trace([top, side])                           # (a flat top over a slope: its water goes down it)
        self.assertEqual((w.flat, round(sum(x.area for x in w.leaves), 2)), ([], 40.0))


class Outlets(unittest.TestCase):

    def places(self, length, corners=(0.3,), step=1.0):
        spots = [k * step for k in range(int(length / step) + 1)] + list(corners)
        return [rn.Place(s, 0.0 if s in corners else 1.0) for s in spots]

    def test_the_fewest_by_the_corners(self):
        run = rn.Run(10.0, [(0.0, 10.0, 30.0)])
        got = rn.outlets(run, self.places(10.0), 100.0, 10.0, 10.0)
        self.assertEqual(([p.s for p in got.places], [round(a, 6) for a in got.areas]), ([0.3], [30.0]))
        self.assertAlmostEqual(got.sides[0], 30.0 * 9.7 / 10)
        self.assertAlmostEqual(got.reach, 9.7)

    def test_more_water_more_pipes(self):
        run = rn.Run(10.0, [(0.0, 10.0, 120.0)])
        counts = []
        for rain in (60, 120, 180, 240):
            most = rn.pipe_carries(0.075, 0.07)
            got = rn.outlets(run, self.places(10.0, (0.3, 9.7)), rain, None, most)
            self.assertAlmostEqual(sum(got.areas), 120.0, places=6)
            self.assertLessEqual(max(rainwater.flow(a, mm_h=rain) for a in got.areas), most + 1e-6)
            counts.append(len(got.places))
        self.assertEqual(counts, sorted(counts))
        self.assertGreater(counts[-1], counts[0])
        self.assertIsNone(rn.outlets(run, self.places(10.0)[:1], 240, None, rn.pipe_carries(0.075, 0.07)))

    def test_no_rain_known_only_the_reach(self):
        run = rn.Run(30.0, [(0.0, 30.0, 1000.0)])
        got = rn.outlets(run, self.places(30.0, (0.3, 29.7)))
        self.assertEqual(len(got.places), 2)
        self.assertLessEqual(got.reach, rn.REACH + 15 - 12 + 1e-6)
        self.assertLessEqual(got.reach, 15.0)

    def test_round_and_round(self):
        run = rn.Run(32.0, [(0, 10, 21), (10, 16, 9), (16, 26, 21), (26, 32, 9)], closed=True)
        got = rn.outlets(run, self.places(31.0, (0.2, 9.8, 16.2, 25.8)), 150, 5.0, 5.0)
        self.assertEqual(len(got.places), 2)
        self.assertAlmostEqual(sum(got.areas), 60.0, places=6)
        self.assertTrue(all(p.cost == 0 for p in got.places))
        self.assertLessEqual(got.reach, rn.REACH)

    def test_those_there_are_counted(self):
        run = rn.Run(10.0, [(0.0, 10.0, 30.0)])
        got = rn.outlets(run, self.places(10.0), 100.0, 10.0, 10.0, fixed=[5.0])
        self.assertEqual([p.s for p in got.places], [5.0])


class Flat(unittest.TestCase):

    def test_its_drains(self):
        ring = box(0, 0, 14, 9)
        spots = [((x, y), 0.0 if x in (0.6, 13.4) and y in (0.6, 8.4) else 1.0) for x in (0.6, 4, 7, 10, 13.4) for y in (0.6, 8.4)]
        chosen, areas, far = rn.drains(ring, spots, 150, rn.pipe_carries(0.075, rn.OVER_DRAIN), 2)
        self.assertEqual(len(chosen), 2)
        self.assertAlmostEqual(sum(areas), ring.area, delta=0.01)
        a, b = (spots[k][0] for k in chosen)
        self.assertTrue(a[0] != b[0] and a[1] != b[1], (a, b))                                  # (corners across from each other)
        self.assertLessEqual(far, rn.FLAT_REACH)
        self.assertIsNone(rn.drains(ring, spots, 150, 0.01, 1))
        chosen, _areas, _far = rn.drains(ring, spots, None, None, 1, 1e6, [(0.6, 0.6)])         # (one there already is enough)
        self.assertEqual(chosen, [])

    def test_shares(self):
        areas, far = rn.flat_shares(box(0, 0, 10, 4), [(2.5, 2), (7.5, 2)])
        self.assertEqual([round(a, 3) for a in areas], [20.0, 20.0])
        self.assertLess(far, math.hypot(2.5, 2) + 1e-6)
        self.assertEqual(rn.flat_shares(box(0, 0, 1, 1), []), ([], 0.0))


if __name__ == "__main__":
    unittest.main()
