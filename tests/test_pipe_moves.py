"""(0.750) core/pipe_moves.py: a pipe moved and what is joined to it, points only — who grows, who shifts, where a piece across is needed,
when it cannot be, and, on networks made at random, that nothing comes apart and nothing that stays is moved."""

import math
import random
import unittest

import numpy as np

from arqbim.core import pipe_moves as pm

WIDE = 0.025                        # m: the pipes' diameter here


class Net:
    """A network said by its joints. pipes: {name: (start, end)}; joints: Joint, their arms (pipe, side)."""

    def __init__(self, pipes, joints, drains=(), wide=WIDE, slanted=()):
        self.pipes = {k: (np.array(a, float), np.array(b, float)) for k, (a, b) in pipes.items()}
        self.at = {arm: j for j in joints for arm in j.arms}
        self.joints, self.drains, self.wide, self.slanted, self.asked = joints, set(drains), wide, set(slanted), set()

    def line(self, p):
        self.asked.add(p)
        return self.pipes[p]

    def joint(self, p, side):
        return self.at.get((p, side))

    def jog(self, _p):
        return self.wide + 0.02, self.wide + 0.02

    def corners(self, _p):
        return self.wide + 0.021

    def falls(self, p):
        return 0.01 if p in self.drains else 0.0

    def drains_to(self, joint):
        return False

    def centre(self, joint):
        return np.array(joint.at, float) if joint.items == ["tee"] and len(joint.arms) == 3 and hasattr(joint, "at") else None

    def pivot(self, p, side):
        joint = self.at.get((p, side))
        if joint is None or joint.held is not None and p not in self.slanted or getattr(joint, "through", None) in ((p, 0), (p, 1)):
            return None
        return self.pipes[p][side].copy()


def bend(*arms):
    return pm.Joint(list(arms), ["bend"], turns=True)


def tee(*arms):
    return pm.Joint(list(arms), ["tee"])


def fixture(*arms, name="WC"):
    return pm.Joint(list(arms), held=name)


def under_the_ceiling(**more):
    """A pipe along x at 2,40 m between two along y, the second with an upright one down to a fixture."""
    return Net({"left": ((0, -2, 2.4), (0, 0, 2.4)), "main": ((0, 0, 2.4), (4, 0, 2.4)), "right": ((4, 0, 2.4), (4, 1, 2.4)),
                "down": ((4, 1, 2.4), (4, 1, 0.5)), "to": ((4, 1, 0.5), (4, 1.3, 0.5))},
               [bend(("left", 1), ("main", 0)), bend(("main", 1), ("right", 0)), bend(("right", 1), ("down", 0)), bend(("down", 1), ("to", 0)),
                fixture(("to", 1))], **more)


def ends(net, found, pipe):
    return np.round(found.ends.get(pipe, net.pipes[pipe]), 6).tolist()


class Follow(unittest.TestCase):
    def test_sideways_those_across_only_grow(self):
        net = under_the_ceiling()
        found = pm.solve(net, {"main": (0, 0.2, 0)})
        self.assertEqual(set(found.ends), {"left", "main", "right"})
        self.assertEqual(ends(net, found, "left"), [[0, -2, 2.4], [0, 0.2, 2.4]])
        self.assertEqual(ends(net, found, "main"), [[0, 0.2, 2.4], [4, 0.2, 2.4]])
        self.assertEqual(ends(net, found, "right"), [[4, 0.2, 2.4], [4, 1, 2.4]])
        self.assertEqual((found.jogs, found.shifted), ([], 1))
        self.assertNotIn("down", net.asked)                     # (what the move does not reach is not even looked at)

    def test_up_the_level_ones_go_too_and_the_upright_one_grows(self):
        net = under_the_ceiling()
        found = pm.solve(net, {"main": (0, 0, 0.25)})
        self.assertEqual({round(float(z), 6) for p in ("left", "main", "right") for z in np.array(found.ends[p])[:, 2]}, {2.65})
        self.assertEqual(ends(net, found, "down"), [[4, 1, 2.65], [4, 1, 0.5]])
        self.assertNotIn("to", found.ends)

    def test_the_next_one_is_left_to_grow_when_it_can(self):
        """A branch at a slant moved across: the short upright pipe there goes the way the one on the fixture can take."""
        net = Net({"to": ((0, 1, 1), (0, 0, 1)), "down": ((0, 0, 1), (0, 0, 0.8)), "slant": ((0, 0, 0.8), (3, 1, 0.8))},
                  [fixture(("to", 0)), bend(("to", 1), ("down", 0)), bend(("down", 1), ("slant", 0))])
        found = pm.solve(net, {"slant": (0, -0.3, 0)})
        self.assertEqual((ends(net, found, "to"), ends(net, found, "down")[1]), ([[0, 1, 1], [0, -0.3, 1]], [0, -0.3, 0.8]))
        self.assertEqual(found.jogs, [])

    def test_a_joint_moved_takes_its_pipes(self):
        net = under_the_ceiling()
        joint = net.joint("main", 1)
        joint.move = np.array((0.3, 0.2, 0.0))
        found = pm.solve(net, {}, [joint])
        self.assertEqual(ends(net, found, "main"), [[0, 0.2, 2.4], [4.3, 0.2, 2.4]])
        self.assertEqual(ends(net, found, "right")[0], [4.3, 0.2, 2.4])

    def test_along_itself_its_corners_go(self):
        net = Net({"a": ((0, 0, 0), (0, 2, 0)), "b": ((0, 2, 0), (3, 2, 0)), "c": ((3, 2, 0), (3, 0, 0))}, [bend(("a", 1), ("b", 0)), bend(("b", 1), ("c", 0))])
        found = pm.solve(net, {"b": (0.4, 0, 0)})
        self.assertEqual([ends(net, found, p)[0][0] for p in "abc"], [0.4, 0.4, 3.4])

    def test_a_tee_slides_along_what_it_is_on(self):
        pipes = {"up": ((0, 0, 3), (0, 0, 1.05)), "down": ((0, 0, 0.95), (0, 0, -1)), "branch": ((0.1, 0, 1), (2, 0, 1))}
        net = Net(pipes, [tee(("up", 1), ("down", 0), ("branch", 0))])
        found = pm.solve(net, {"branch": (0, 0, 0.2)})
        self.assertEqual((ends(net, found, "up")[1][2], ends(net, found, "down")[0][2], found.shifted), (1.25, 1.15, 1))
        found = pm.solve(net, {"branch": (0, 0.2, 0)})          # (across what it is on: that goes too)
        self.assertEqual((ends(net, found, "up")[0][1], ends(net, found, "down")[1][1]), (0.2, 0.2))

    def test_what_is_in_line_between_is_pushed_along(self):
        reducer = pm.Joint([("mid", 1), ("low", 0)], ["reducer"])
        net = Net({"up": ((0, 0, 3), (0, 0, 1.05)), "mid": ((0, 0, 0.95), (0, 0, 0.85)), "low": ((0, 0, 0.8), (0, 0, -1)), "branch": ((0.1, 0, 1), (2, 0, 1))},
                  [tee(("up", 1), ("mid", 0), ("branch", 0)), reducer])
        found = pm.solve(net, {"branch": (0, 0, -0.3)})
        self.assertAlmostEqual(pm.size_of(np.subtract(*found.ends["mid"])), pm.LEAST)
        pushed = next(w for j, w in found.joints if j is reducer)
        np.testing.assert_allclose(found.ends["low"][0], (0, 0, 0.8 + pushed[2]), atol=1e-9)
        self.assertAlmostEqual(float(pushed[2]), -0.22)

    def test_a_sloped_pipe_moved_level_leaves_its_neighbours_on_their_slope(self):
        net = Net({"a": ((0, 0, 1), (3, 0, 0.94)), "b": ((3, 0, 0.94), (3, 4, 0.86)), "stack": ((3, 4, 0.86), (3, 4, -1))},
                  [bend(("a", 1), ("b", 0)), bend(("b", 1), ("stack", 0))], drains=("a", "b", "stack"))
        found = pm.solve(net, {"a": (0, 0.5, 0)})
        self.assertEqual(found.shifted, 1)
        np.testing.assert_allclose(found.ends["b"], ((3, 0.5, 0.93), (3, 4, 0.86)), atol=1e-6)
        self.assertAlmostEqual(float(found.ends["a"][0][2] - found.ends["a"][1][2]), 0.06, places=4)


class Stays(unittest.TestCase):
    def test_a_fixture_stays_and_a_piece_goes_across(self):
        net = under_the_ceiling()
        found = pm.solve(net, {"down": (0.3, 0, 0)})
        jog, = found.jogs
        self.assertEqual((jog.stays, jog.goes, jog.split), ("to", "down", False))
        np.testing.assert_allclose((jog.a, jog.b), ((4, 1, 0.5), (4.3, 1, 0.5)), atol=1e-9)
        self.assertNotIn("to", found.ends)
        self.assertEqual(ends(net, found, "down"), [[4.3, 1, 2.4], [4.3, 1, 0.5]])

    def test_both_ways_at_once_it_grows_one_way_and_goes_across_the_other(self):
        net = under_the_ceiling()
        found = pm.solve(net, {"down": (0.3, -0.2, 0)})
        jog, = found.jogs
        np.testing.assert_allclose((jog.a, jog.b), ((4, 0.8, 0.5), (4.3, 0.8, 0.5)), atol=1e-9)
        self.assertEqual(ends(net, found, "to"), [[4, 0.8, 0.5], [4, 1.3, 0.5]])

    def test_with_no_room_for_it_it_is_said_how_much_is_needed(self):
        with self.assertRaises(pm.Stuck) as told:
            pm.solve(under_the_ceiling(), {"down": (0.02, 0, 0)})
        self.assertEqual((told.exception.why, told.exception.pipe, told.exception.at.held), ("held", "to", "WC"))
        self.assertAlmostEqual(told.exception.least, WIDE + 0.02)

    def test_a_pipe_straight_onto_a_fixture_is_cut_near_it(self):
        net = Net({"p": ((0, 0, 0.5), (0, 0, 2.4)), "q": ((0, 0, 2.4), (3, 0, 2.4))}, [fixture(("p", 0)), bend(("p", 1), ("q", 0))])
        found = pm.solve(net, {"p": (0.3, 0, 0)})
        jog, = found.jogs
        self.assertEqual((jog.stays, jog.goes, jog.split, jog.goes_side), ("p", "p", True, 0))
        np.testing.assert_allclose((jog.a, jog.b), ((0, 0, 0.545), (0.3, 0, 0.545)), atol=1e-9)
        self.assertEqual(ends(net, found, "q")[0], [0.3, 0, 2.4])
        with self.assertRaises(pm.Stuck):                       # (one too short to be cut)
            pm.solve(under_the_ceiling(), {"to": (0, 0, 0.02)})

    def test_along_itself_only_its_free_end_goes_when_the_other_stays(self):
        net = Net({"p": ((0, 0, 0.5), (0, 0, 2.4))}, [fixture(("p", 0))])
        found = pm.solve(net, {"p": (0, 0, 0.3)})
        self.assertEqual(ends(net, found, "p"), [[0, 0, 0.5], [0, 0, 2.7]])

    def test_too_far_says_how_far(self):
        net = under_the_ceiling()
        with self.assertRaises(pm.Stuck) as told:
            pm.solve(net, {"main": (0, 0.97 + 0.02, 0)})
        self.assertEqual((told.exception.why, told.exception.pipe), ("short", "right"))
        far = 0.99 * told.exception.most
        self.assertAlmostEqual(far, 1.0 - pm.LEAST)
        self.assertEqual(set(pm.solve(net, {"main": (0, far - 1e-6, 0)}).ends), {"left", "main", "right"})
        self.assertAlmostEqual(told.exception.least, 1.0 + net.corners("right"))

    def test_beyond_that_the_piece_between_two_corners_goes_the_other_way_round(self):
        net = under_the_ceiling()
        found = pm.solve(net, {"main": (0, 1.2, 0)})
        self.assertEqual(np.round(found.swung["right"], 6).tolist(), [[4, 1.2, 2.4], [4, 1, 2.4]])
        self.assertEqual((set(found.ends), len(found.remade)), ({"left", "main"}, 2))
        net = Net({"a": ((0, 0, 0), (3, 0, 0)), "b": ((3, 0, 0), (3, 0.3, 0)), "c": ((3, 0.3, 0), (6, 0.3, 0))},
                  [bend(("a", 1), ("b", 0)), pm.Joint([("b", 1), ("c", 0)], held="tank")])
        with self.assertRaises(pm.Stuck):                       # (not one that ends on something: that has its own way)
            pm.solve(net, {"a": (0, 0.8, 0)})


class Drains(unittest.TestCase):
    def net(self, slope=0.02):
        """A basin's branch, straight to a stack: an upright piece from the basin, the branch, the stack in two."""
        high = 0.4 + 2 * slope
        return Net({"basin": ((0, 0, 0.7), (0, 0, high)), "branch": ((0, 0, high), (2, 0, 0.4)), "up": ((2, 0, 3), (2, 0, 0.45)), "low": ((2, 0, 0.35), (2, 0, -1))},
                   [fixture(("basin", 0), name="basin"), bend(("basin", 1), ("branch", 0)), tee(("up", 1), ("low", 0), ("branch", 1))],
                   drains=("basin", "branch", "up", "low"))

    def test_a_branch_swings_and_falls_as_it_did(self):
        net = self.net()
        found = pm.solve(net, {"up": (0, 0.4, 0)})
        self.assertEqual((set(found.swung), found.jogs), ({"branch"}, []))
        a, b = found.swung["branch"]
        np.testing.assert_allclose(a, (0, 0, 0.44), atol=1e-9)
        np.testing.assert_allclose(b[:2], (2, 0.4), atol=1e-9)
        self.assertAlmostEqual(float(a[2] - b[2]) / pm.size_of((b - a)[:2]), 0.02)
        self.assertEqual({round(float(p[1]), 6) for g in ("up", "low") for p in found.ends[g]}, {0.4})

    def test_not_more_than_so_much(self):
        found = pm.solve(self.net(), {"up": (0, 2.0, 0)})       # (then a piece across, under the basin)
        self.assertEqual((found.swung, len(found.jogs)), ({}, 1))

    def two(self):
        """Another branch, from a bidet, comes into the basin's half way."""
        half = tee(("one", 1), ("two", 0), ("in", 1))
        half.at, half.through = (1, 0, 0.42), ("one", 1)
        half2 = {("two", 0)}
        net = Net({"basin": ((0, 0, 0.7), (0, 0, 0.44)), "one": ((0, 0, 0.44), (1, 0, 0.42)), "two": ((1, 0, 0.42), (2, 0, 0.4)),
                   "in": ((1, 1.5, 0.45), (1, 0, 0.42)), "bidet": ((1, 1.5, 0.7), (1, 1.5, 0.45)), "up": ((2, 0, 3), (2, 0, 0.4)), "low": ((2, 0, 0.4), (2, 0, -1))},
                  [fixture(("basin", 0), name="basin"), bend(("basin", 1), ("one", 0)), half, tee(("up", 1), ("low", 0), ("two", 1)),
                   bend(("bidet", 1), ("in", 0)), fixture(("bidet", 0), name="bidet")], drains=("basin", "one", "two", "in", "bidet", "up", "low"))
        old = net.pivot
        net.pivot = lambda p, side: None if (p, side) in half2 else old(p, side)
        return net

    def test_two_in_line_swing_as_one_and_what_comes_in_follows(self):
        net = self.two()
        found = pm.solve(net, {"up": (0, 0.3, 0)})
        self.assertEqual((set(found.swung), found.jogs), ({"one", "two", "in"}, []))
        self.assertEqual(np.round(found.swung["one"], 5).tolist()[0], [0, 0, 0.44])
        np.testing.assert_allclose(found.swung["one"][1], found.swung["two"][0], atol=1e-9)
        np.testing.assert_allclose(found.swung["two"][0][:2], (1, 0.15), atol=1e-9)
        np.testing.assert_allclose(found.swung["in"][1], found.swung["two"][0], atol=1e-9)
        for p in ("one", "two"):
            a, b = found.swung[p]
            self.assertAlmostEqual(float(a[2] - b[2]) / pm.size_of((b - a)[:2]), 0.02)

    def test_the_level_piece_at_a_fixture_does_not_become_a_level_drain(self):
        pipes = {"stub": ((0, 0.1, 0.5), (0, 0, 0.5)), "branch": ((0, 0, 0.5), (3, 0, 0.44)), "up": ((3, 0, 3), (3, 0, 0.44)), "low": ((3, 0, 0.44), (3, 0, -1))}
        net = Net(pipes, [fixture(("stub", 0)), bend(("stub", 1), ("branch", 0)), tee(("up", 1), ("low", 0), ("branch", 1))], drains=tuple(pipes))
        self.assertEqual(ends(net, pm.solve(net, {"branch": (0, -0.19, 0)}), "stub"), [[0, 0.1, 0.5], [0, -0.19, 0.5]])
        with self.assertRaises(pm.Stuck) as told:
            pm.solve(net, {"branch": (0, -0.4, 0)})
        self.assertEqual((told.exception.why, told.exception.pipe), ("rises", "stub"))
        self.assertAlmostEqual(told.exception.most * 0.4, 0.2)

    def test_a_pipe_at_a_slant_to_its_fixture_turns_there(self):
        pipes = {"up": ((0, 0, 2.4), (0, 0, 1)), "to": ((0, 0, 1), (0.4, 0.1, 1))}
        joints = [bend(("up", 1), ("to", 0)), fixture(("to", 1), name="shower")]
        with self.assertRaises(pm.Stuck) as told:
            pm.solve(Net(pipes, joints), {"up": (0.05, 0, 0)})
        self.assertAlmostEqual(told.exception.least, 0.045 * np.hypot(0.4, 0.1) / 0.1)      # (only so much of the move is across it)
        found = pm.solve(Net(pipes, joints, slanted=("to",)), {"up": (0.05, 0, 0)})
        self.assertEqual(np.round(found.swung["to"], 6).tolist(), [[0.05, 0, 1], [0.4, 0.1, 1]])

    def test_up_or_down_it_keeps_falling(self):
        found = pm.solve(self.net(), {"branch": (0, 0, 0.1)})   # (the upright piece from the basin takes it)
        self.assertEqual((found.swung, set(found.ends)), ({}, {"basin", "branch", "up", "low"}))
        net = self.net()
        net.pipes["basin"] = (np.array((0, -0.3, 0.44)), np.array((0, 0, 0.44)))        # (now level: the branch has nothing to rise by)
        joint = net.joint("branch", 1)

        def lifted(z):
            joint.move = np.array((0.0, 0.0, z))
            return pm.solve(net, {}, [joint])
        with self.assertRaises(pm.Stuck) as told:
            lifted(0.1)
        self.assertEqual((told.exception.why, told.exception.pipe), ("rises", "branch"))
        jog, = lifted(-0.2).jogs                                # (lower than its slope can take: a piece straight down)
        np.testing.assert_allclose((jog.a, jog.b), ((0, 0, 0.44), (0, 0, 0.24)), atol=1e-9)
        a, b = lifted(-0.03).swung["branch"]
        self.assertAlmostEqual(float(a[2] - b[2]), 0.07)
    def test_a_piece_across_falls_too(self):
        """The basin's upright pipe, moved by itself: the piece across goes down from the basin's end of it."""
        net = Net({"p": ((0, 0, 1), (0, 0, 0)), "q": ((0, 0, 0), (3, 0, -0.06))}, [fixture(("p", 0)), bend(("p", 1), ("q", 0))], drains=("p", "q"))
        jog, = pm.solve(net, {"p": (0.5, 0, 0)}).jogs
        self.assertAlmostEqual(float(jog.a[2] - jog.b[2]), 0.005)


class Length(unittest.TestCase):
    def test_its_end_goes_and_takes_what_is_there(self):
        net = under_the_ceiling()
        found = pm.stretch(net, "main", 1, -0.5)
        self.assertEqual(ends(net, found, "main"), [[0, 0, 2.4], [3.5, 0, 2.4]])
        self.assertEqual(ends(net, found, "right"), [[3.5, 0, 2.4], [3.5, 1, 2.4]])
        self.assertNotIn("left", found.ends)
        self.assertEqual(len(found.jogs), 1)                    # (the upright one is on a fixture)

    def test_not_to_nothing(self):
        with self.assertRaises(pm.Stuck):
            pm.stretch(under_the_ceiling(), "main", 1, -4.0)
        with self.assertRaises(pm.Stuck):
            pm.stretch(under_the_ceiling(), "to", 1, 0.5)


class Anyhow(unittest.TestCase):
    """Networks made at random — pipes along the three axes, tees, bends, some ends on something that stays —, any pipe moved any way."""

    def grown(self, seed):
        rng, pipes, arms, held = random.Random(seed), {}, {}, set()
        axes = [np.eye(3)[k] * s for k in range(3) for s in (1.0, -1.0)]
        nodes, k = [(np.zeros(3), None)], 0
        while len(pipes) < 14 and nodes:
            at, came = nodes.pop(rng.randrange(len(nodes)))
            ways = [d for d in axes if came is None or abs(float(np.dot(d, came))) < 0.5]
            rng.shuffle(ways)
            for d in ways[:rng.choice((1, 1, 2))]:
                length = rng.uniform(0.6, 3.0)
                name, k = "p{}".format(k), k + 1
                there = at + d * length
                turned = rng.random() < 0.5
                pipes[name] = (there, at) if turned else (at, there)
                arms.setdefault(tuple(np.round(at, 9)), []).append((name, 1 if turned else 0))
                arms.setdefault(tuple(np.round(there, 9)), []).append((name, 0 if turned else 1))
                if rng.random() < 0.25:
                    held.add(tuple(np.round(there, 9)))
                else:
                    nodes.append((there, d))
        joints = []
        for at, ends_ in arms.items():
            if at in held:
                joints.append(fixture(*ends_, name=at))
            elif len(ends_) > 1:
                joints.append(bend(*ends_) if len(ends_) == 2 else tee(*ends_))
        return Net(pipes, joints)

    def test_nothing_comes_apart(self):
        done = refused = jogs = turned = 0
        for seed in range(400):
            rng = random.Random(1000 + seed)
            net = self.grown(seed)
            pipe = rng.choice(sorted(net.pipes))
            v = np.zeros(3)
            v[rng.randrange(3)] = rng.choice((-1, 1)) * rng.uniform(0.05, 1.6)
            try:
                found = pm.solve(net, {pipe: v})
            except pm.Stuck as exc:
                refused += 1
                self.assertIn(exc.why, ("short", "held", "loop"), seed)
                continue
            done += 1
            jogs += len(found.jogs)
            turned += len(found.swung)
            now = lambda p: found.swung.get(p, found.ends.get(p, net.pipes[p]))     # noqa: E731
            way = lambda e: (e[1] - e[0]) / np.linalg.norm(e[1] - e[0])    # noqa: E731
            for p in net.pipes:
                same = abs if p in found.swung else float       # (put the other way round, it is on the same line still)
                self.assertAlmostEqual(same(float(np.dot(way(now(p)), way(net.pipes[p])))), 1.0, places=9, msg=str((seed, p)))
            here = {(j.stays, j.side): j.a for j in found.jogs if not j.split} | {(j.goes, j.goes_side): j.b for j in found.jogs}
            for joint in net.joints:
                places = [now(p)[s] for p, s in joint.arms if (p, s) not in here]
                if joint.held is not None:
                    places.append(np.array(joint.held))
                for q in places[1:]:
                    np.testing.assert_allclose(q, places[0], atol=1e-6, err_msg=str((seed, joint.arms)))
            for (p, s), q in here.items():
                np.testing.assert_allclose(now(p)[s], q, atol=1e-6, err_msg=str(seed))
            d = way(net.pipes[pipe])
            if not any(j.split and j.goes == pipe for j in found.jogs):
                np.testing.assert_allclose(pm.across(now(pipe)[0] - net.pipes[pipe][0], d), pm.across(v, d), atol=1e-6, err_msg=str(seed))
        self.assertGreater(done, 150)
        self.assertGreater(jogs, 20)
        self.assertGreater(turned, 5)
        self.assertTrue(math.isclose(done + refused, 400))


if __name__ == "__main__":
    unittest.main()
