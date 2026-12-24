"""0.749 — where the water branches of one fixture leave their pipes so that they go through nothing, by itself (arqbim/core/branch_clear.py)."""

import os
import random
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from arqbim.core import branch_clear as bc  # noqa: E402

R = 0.0125
WAY = np.array((1.0, 0.0, 0.0))


def want(x, y=0.0, z=1.0, over=2.4, line=0.1, spans=((-1.0, 1.0),), pipes=(), right=None):
    """An inlet at (x, y, z), its pipe along x over it, `line` from the wall; right: where on that pipe the branch leaves it (over the inlet)."""
    return bc.Want(np.array((x, y, z)), np.array((x if right is None else right, line, over)), WAY, R, list(spans), list(pipes))


def post(x, y=0.1, low=0.0, high=3.0, radius=R):
    return np.array((x, y, low)), np.array((x, y, high)), radius


class Gaps(unittest.TestCase):

    def test_by_hand(self):
        v = lambda *p: np.array(p, float)       # noqa: E731
        for a, b, c, d, gap in ((v(0, 0, 0), v(1, 0, 0), v(0.5, 1, -1), v(0.5, 1, 1), 1.0), (v(0, 0, 0), v(1, 0, 0), v(0.5, 0, -1), v(0.5, 0, 1), 0.0),
                                (v(0, 0, 0), v(1, 0, 0), v(3, 0, 0), v(4, 0, 0), 2.0), (v(0, 0, 0), v(1, 0, 0), v(0, 2, 0), v(1, 2, 0), 2.0),
                                (v(0, 0, 0), v(1, 0, 0), v(4, 4, 0), v(4, 9, 0), 5.0), (v(1, 1, 1), v(1, 1, 1), v(1, 1, 3), v(1, 1, 3), 2.0)):
            self.assertAlmostEqual(float(bc.gaps(a, b, c, d)), gap)
            self.assertAlmostEqual(float(bc.gaps(c, d, a, b)), gap)

    def test_as_many_points_say(self):
        rnd, k = random.Random(4), np.linspace(0.0, 1.0, 201)[:, None]
        for _n in range(60):
            a, b, c, d = (np.array([rnd.uniform(-1, 1) for _i in range(3)]) for _p in range(4))
            near = np.linalg.norm((a + k * (b - a))[:, None] - (c + k * (d - c))[None], axis=-1).min()
            gap = float(bc.gaps(a, b, c, d))
            self.assertLessEqual(gap, near + 1e-9)
            self.assertGreater(gap, near - 0.02)


class Choose(unittest.TestCase):

    def free(self, wants, moves):
        """m free between everything, with the branches there."""
        out = [bc._free(w, [m])[0] for w, m in zip(wants, moves)]
        out += [bc._between(wants[0], [moves[0]], wants[1], [moves[1]])[0, 0]] if len(wants) == 2 else []
        return min(out)

    def test_nothing_there_nothing_moves(self):
        self.assertEqual(bc.choose([]), [])
        self.assertEqual(bc.choose([want(0.0)]), [0.0])
        self.assertEqual(bc.choose([want(0.0), want(0.16)]), [0.0, 0.0])
        self.assertEqual(bc.choose([want(0.0, pipes=[post(0.05)])]), [0.0])             # (tight, but through nothing: left as it was)

    def test_one_goes_round_what_stands_there(self):
        for x in (-0.01, 0.0, 0.02):
            w = want(0.0, pipes=[post(x)])
            self.assertLess(bc._free(w, [0.0])[0], bc.HIT)
            move = bc.choose([w])[0]
            self.assertGreaterEqual(bc._free(w, [move])[0], bc.LEAST - 1e-9)
            self.assertLess(abs(move), 0.12)

    def test_the_cold_that_came_down_behind_the_hot_ones_inlet(self):
        """(the cold's tee has no room but a hand further on, where the hot water goes in)"""
        cold = want(0.0, right=0.16, spans=[(0.0, 0.6)])
        hot = want(0.16, line=0.16, over=2.5)
        self.assertLess(bc._between(cold, [0.0], hot, [0.0])[0, 0], bc.HIT)
        moves = bc.choose([cold, hot])
        self.assertGreaterEqual(self.free([cold, hot], moves), bc.LEAST - 1e-9)
        self.assertTrue(0.0 <= moves[0] <= 0.6)

    def test_only_where_there_is_room_for_a_tee(self):
        w = want(0.0, spans=[(0.21, 0.30)], pipes=[post(0.0)])
        self.assertAlmostEqual(bc.choose([w])[0], 0.21)
        self.assertEqual(bc.choose([want(0.0, spans=[], pipes=[post(0.0)])]), [0.0])    # (nowhere: as it was)

    def test_whatever_stands_there_the_best_there_is(self):
        rnd = random.Random(7)
        for _n in range(40):
            posts = [post(rnd.uniform(-0.3, 0.5), rnd.uniform(0.0, 0.2)) for _i in range(rnd.randrange(4))]
            wants = [want(0.0, right=rnd.choice((0.0, 0.1, 0.17)), pipes=posts), want(rnd.uniform(0.1, 0.2), line=0.16, over=2.5, pipes=posts)]
            before, moves = self.free(wants, [0.0, 0.0]), bc.choose(wants)
            if before >= bc.HIT:
                self.assertEqual(moves, [0.0, 0.0])
                continue
            hits = lambda m: sum(bc._free(w, [s])[0] < bc.LEAST for w, s in zip(wants, m)) + (bc._between(wants[0], [m[0]], wants[1], [m[1]])[0, 0] < bc.LEAST)  # noqa
            self.assertLessEqual(hits(moves), hits([0.0, 0.0]))
            self.assertEqual(moves, bc.choose(wants))

    def test_a_third_one_keeps_clear_of_the_two(self):
        make = lambda: [want(0.0), want(0.2), want(0.4, line=0.1, right=0.2)]       # noqa: E731
        self.assertLess(bc._between(make()[1], [0.0], make()[2], [0.0])[0, 0], bc.HIT)
        moves = bc.choose(make())
        self.assertEqual(moves[:2], [0.0, 0.0])
        self.assertGreaterEqual(bc._between(make()[1], [0.0], make()[2], [moves[2]])[0, 0], bc.LEAST - 1e-9)

    def test_the_building_turned_the_same(self):
        for degrees in (30.0, 90.0, 217.0):
            a = np.radians(degrees)
            turn = np.array(((np.cos(a), -np.sin(a), 0), (np.sin(a), np.cos(a), 0), (0, 0, 1)))
            plain = [want(0.0, right=0.16, spans=[(0.0, 0.6)], pipes=[post(-0.1)]), want(0.16, line=0.16, over=2.5, pipes=[post(-0.1)])]
            other = [bc.Want(turn @ w.at, turn @ w.point, turn @ w.way, w.radius, list(w.spans), [(turn @ p, turn @ q, r) for p, q, r in w.pipes])
                     for w in plain]
            self.assertEqual(bc.choose(plain), bc.choose(other))


if __name__ == "__main__":
    unittest.main()