"""(0.661) The Concept's pure core (arqbim/core/concept): data and its exchange format, the topology of a plan, the
spatial engine, the axes, the validation and the library. No window and no IFC here — tests/test_concept_bim.py has
the generation."""

import json
import math
import os
import random
import tempfile
import time
import unittest

from arqbim.core.concept import axes, data, library, samples, sketching, spatial, topology, validate
from arqbim.core.concept.data import EXTERIOR, BoundaryRule, Concept, Relation, Space, Zone, pair_key, side_key

THICK = {"parede_dupla_xps": 0.335, "parede_alv_15": 0.15}


def thickness(key):
    return THICK.get(key, 0.20)


def room(uid, x0, y0, x1, y1, **more):
    return Space(uid=uid, name=uid, x=(x0 + x1) / 2.0, y=(y0 + y1) / 2.0, w=x1 - x0, h=y1 - y0,
                 rect=[x0, y0, x1, y1], **more)


def plan(*rooms, relations=()):
    concept = Concept()
    for r in rooms:
        concept.spaces[r.uid] = r
    for index, (a, b, kind, required) in enumerate(relations):
        concept.relations["r{}".format(index)] = Relation(uid="r{}".format(index), a=a, b=b, kind=kind,
                                                         required=required)
    return concept


def codes(issues, severity=None):
    return sorted(i.code for i in issues if severity is None or i.severity == severity)


class Data(unittest.TestCase):
    def test_round_trip_is_the_same(self):
        for concept in (samples.t3_house(), samples.t3_house(sketch=True), samples.grid_plan(25, crooked=0.1)):
            first = data.to_dict(concept)
            again = data.to_dict(data.from_dict(json.loads(json.dumps(first))))
            self.assertEqual(first, again)

    def test_values_that_are_false_are_not_lost(self):
        concept = plan(room("a", 0, 0, 3, 3), room("b", 3, 0, 6, 3), relations=(("a", "b", "adjacent", False),))
        concept.profile.fit_areas = False
        concept.profile.module = 0.0
        back = data.from_dict(data.to_dict(concept))
        self.assertFalse(back.relations["r0"].required)
        self.assertFalse(back.profile.fit_areas)
        self.assertEqual(back.profile.module, 0.0)

    def test_empty_and_not_a_concept(self):
        self.assertTrue(data.from_dict(None).empty())
        problems = []
        self.assertTrue(data.from_dict({"format": "other"}, problems).empty())
        self.assertTrue(problems)
        problems = []
        self.assertTrue(data.from_dict([1, 2], problems).empty())
        self.assertTrue(problems)

    def test_unknown_keys_come_back_out(self):
        raw = data.to_dict(samples.t3_house())
        raw["sunlight"] = {"hours": 4}
        raw["spaces"][0]["furniture"] = ["sofa"]
        raw["relations"][0]["strength"] = 3
        raw["profile"]["roof"] = "flat"
        raw["site"]["slope"] = 0.02
        raw["frame"]["mirror"] = True
        raw["boundaries"][pair_key("sala", "jantar")]["glass"] = "clear"
        out = data.to_dict(data.from_dict(json.loads(json.dumps(raw))))
        self.assertEqual(out, raw)

    def test_a_newer_file_is_kept_and_said(self):
        raw = data.to_dict(samples.t3_house())
        raw["version"] = data.VERSION + 3
        raw["spaces"][0]["new_thing"] = 7
        problems = []
        concept = data.from_dict(raw, problems)
        self.assertEqual(concept.version, data.VERSION + 3)
        self.assertEqual(len(concept.spaces), 12)
        self.assertTrue(any("newer" in p for p in problems))
        self.assertEqual(data.to_dict(concept), raw)

    def test_an_older_file_is_migrated_step_by_step(self):
        raw = data.to_dict(plan(room("a", 0, 0, 3, 3)))
        raw["version"] = -1
        raw["rooms"] = raw.pop("spaces")                # as an older version might have called them
        steps = []

        def first(old):
            steps.append(-1)
            old["spaces"] = old.pop("rooms")
            return old

        def second(old):
            steps.append(0)
            return old

        saved = dict(data._MIGRATIONS)
        data._MIGRATIONS.update({-1: first, 0: second})
        try:
            concept = data.from_dict(raw)
        finally:
            data._MIGRATIONS.clear()
            data._MIGRATIONS.update(saved)
        self.assertEqual(steps, [-1, 0])
        self.assertEqual(list(concept.spaces), ["a"])
        self.assertEqual(concept.version, data.VERSION)
        self.assertIn("rooms", raw)                     # (the data given is not changed)

    def test_bad_data_is_left_out_and_said(self):
        raw = {"format": data.FORMAT, "version": 1, "spaces": [
            {"uid": "a", "name": "A", "x": 1, "y": 1, "w": 2, "h": 2, "target_area": -4, "min_width": "wide"},
            {"uid": "a", "name": "A again", "x": float("nan"), "y": float("inf"), "w": -3, "h": 2,
             "rect": [0, 0, 0, 5], "shape": "blob", "locks": ["width", "colour"], "must": ["min_area", "luck"],
             "origin": "magic", "zone": "gone", "outline": [[0, 0], "x", [1]]},
            "not a room", {"name": "no id", "rect": [3, 3, 1, 1]}],
            "zones": [{"uid": "z1", "parent": "z2"}, {"uid": "z2", "parent": "z1"}, {"uid": "z3", "parent": "none"}],
            "relations": [{"uid": "r1", "a": "a", "b": "nobody", "kind": "access"},
                          {"uid": "r2", "a": "a", "b": "a", "kind": "access"},
                          {"uid": "r3", "a": "a", "b": "", "kind": "teleport"},
                          {"uid": "r4", "a": "a", "b": "", "kind": "access", "position": 9}],
            "boundaries": {"a|N": {"kind": "moat"}, "a|S": 5},
            "links": [{"guid": "", "kind": "wall"}, {"guid": "g", "kind": "roof"},
                      {"guid": "g", "kind": "wall", "state": "odd"}],
            "site": {"rect": [0, 0, "x", 2]}, "profile": {"snap": -1, "weights": {"area": "heavy", "ratio": -2}},
            "frame": {"origin": ["x", None], "angle": "north"}}
        problems = []
        concept = data.from_dict(raw, problems)
        self.assertEqual(len(concept.spaces), 3)
        self.assertEqual(len({s.uid for s in concept.spaces.values()}), 3)
        a = concept.spaces["a"]
        self.assertEqual((a.target_area, a.min_width), (0.0, 0.0))
        again = next(s for s in concept.spaces.values() if s.name == "A again")
        self.assertEqual((again.x, again.y, again.w, again.rect, again.shape), (0.0, 0.0, 3.0, None, "rect"))
        self.assertEqual((again.locks, again.must, again.origin, again.zone), (["width"], ["min_area"], "manual", ""))
        self.assertEqual(again.outline, [[0.0, 0.0]])
        no_id = next(s for s in concept.spaces.values() if s.name == "no id")
        self.assertEqual(no_id.rect, [1.0, 1.0, 3.0, 3.0])      # (corners in any order)
        # the ring of zones is opened at one of them; the zone inside one that is gone is on its own
        self.assertEqual({z.uid: z.parent for z in concept.zones.values()}, {"z1": "", "z2": "z1", "z3": ""})
        self.assertEqual(list(concept.relations), ["r4"])
        self.assertEqual(concept.relations["r4"].position, 1.0)
        self.assertEqual(concept.boundaries["a|N"].kind, "undefined")
        self.assertNotIn("a|S", concept.boundaries)
        self.assertEqual([(k.guid, k.state) for k in concept.links], [("g", "associative")])
        self.assertIsNone(concept.site.rect)
        self.assertEqual(concept.profile.snap, data.Profile().snap)
        self.assertEqual(concept.profile.weights["area"], 1.0)
        self.assertEqual(concept.profile.weights["ratio"], 0.5)
        self.assertEqual((concept.frame.origin, concept.frame.angle), ([0.0, 0.0], 0.0))
        self.assertGreaterEqual(len(problems), 8)
        json.dumps(data.to_dict(concept))               # what was read can always be written

    def test_intent_is_apart_from_geometry(self):
        space = room("a", 0, 0, 4, 5, target_area=30.0)
        self.assertEqual(space.area(), 20.0)
        self.assertEqual(space.target_area, 30.0)
        self.assertAlmostEqual(space.area_gap(), -1.0 / 3.0)
        space.rect = None
        space.w, space.h, space.shape = 2.0, 2.0, "ellipse"
        self.assertAlmostEqual(space.sketch_area(), math.pi)
        self.assertEqual(space.target_area, 30.0)

    def test_frame_and_shift(self):
        frame = data.Frame(origin=[10.0, 5.0], angle=30.0)
        p = frame.to_plan((2.0, 1.0))
        back = frame.from_plan(p)
        self.assertAlmostEqual(back[0], 2.0)
        self.assertAlmostEqual(back[1], 1.0)
        raw = data.to_dict(samples.t3_house())
        moved = data.shifted(raw, 100.0, -50.0)
        self.assertEqual(moved["frame"]["origin"], [100.0, -50.0])
        self.assertEqual(raw["frame"]["origin"], [0.0, 0.0])
        self.assertEqual(moved["spaces"], raw["spaces"])
        self.assertIs(data.shifted(raw, 0.0, 0.0), raw)

    def test_zones_inside_zones(self):
        concept = plan(room("a", 0, 0, 3, 3, zone="inner"), room("b", 3, 0, 6, 3, zone="outer"),
                       room("c", 6, 0, 9, 3))
        concept.zones["outer"] = Zone(uid="outer", name="House")
        concept.zones["inner"] = Zone(uid="inner", name="Night", parent="outer")
        self.assertEqual({s.uid for s in concept.zone_spaces("outer")}, {"a", "b"})
        self.assertEqual({s.uid for s in concept.zone_spaces("outer", deep=False)}, {"b"})

    def test_order_does_not_depend_on_how_it_was_made(self):
        concept = samples.t3_house()
        uids = [s.uid for s in concept.ordered()]
        shuffled = Concept()
        keys = list(concept.spaces)
        random.Random(7).shuffle(keys)
        for key in keys:
            shuffled.spaces[key] = concept.spaces[key]
        self.assertEqual([s.uid for s in shuffled.ordered()], uids)
        concept.spaces["suite"].priority = 5
        self.assertEqual(concept.ordered()[0].uid, "suite")

    def test_rings(self):
        square = [(0, 0), (4, 0), (4, 3), (0, 3)]
        self.assertEqual(data.ring_area(square), 12.0)
        self.assertEqual(data.ring_centroid(square), (2.0, 1.5))
        self.assertFalse(data.ring_crosses_itself(square))
        self.assertTrue(data.ring_crosses_itself([(0, 0), (4, 3), (4, 0), (0, 3)]))
        self.assertEqual(data.ring_centroid([(1, 1), (3, 1)]), (2.0, 1.0))
        self.assertEqual(data.ring_centroid([]), (0.0, 0.0))


class Topology(unittest.TestCase):
    def test_two_rooms(self):
        topo = topology.build({"a": (0, 0, 4, 3), "b": (4, 0, 7, 3)})
        shared = topo.of(pair_key("a", "b"))
        self.assertEqual(len(shared), 1)
        self.assertEqual((shared[0].orient, shared[0].c, shared[0].lo, shared[0].hi, shared[0].a, shared[0].b),
                         ("v", 4.0, 0.0, 3.0, "a", "b"))
        self.assertEqual(topo.shared, {"a|b": 3.0})
        self.assertEqual(len(topo.segments), 7)
        self.assertEqual({s.key for s in topo.segments if not s.shared},
                         {"a|W", "a|S", "a|N", "b|E", "b|S", "b|N"})
        self.assertEqual(topo.neighbours("a"), {"b": 3.0})
        self.assertEqual(topo.outside_length("a"), 11.0)
        self.assertEqual(sorted(topo.nodes.values()), ["L", "L", "L", "L", "T", "T"])

    def test_every_room_is_closed_by_its_boundaries(self):
        for concept in (samples.t3_house(), samples.grid_plan(50)):
            boxes = validate.boxes_of(concept)
            topo = topology.build(boxes, 0.6)
            self.assertEqual(topo.overlaps, [])
            for uid, box in boxes.items():
                around = sum(s.length for s in topo.segments if uid in (s.a, s.b))
                self.assertAlmostEqual(around, 2 * (box[2] - box[0]) + 2 * (box[3] - box[1]), places=6, msg=uid)
            self.assertTrue(all(s.length > topology.EPS for s in topo.segments))
            self.assertEqual(len({s.uid for s in topo.segments}), len(topo.segments))
            self.assertNotIn("end", topo.nodes.values())

    def test_reference_house(self):
        concept = samples.t3_house()
        topo = topology.build(validate.boxes_of(concept), 0.6)
        self.assertEqual(topo.leftovers, [])
        self.assertEqual(len(topo.shared), 22)
        self.assertNotIn("X", topo.nodes.values())
        self.assertEqual(concept.programmed_area(), 161.0)
        self.assertEqual(len(concept.spaces), 12)

    def test_a_side_in_pieces_has_a_key_for_each(self):
        # b's south side is against a, then the outside, then c
        topo = topology.build({"a": (0, 0, 2, 2), "c": (4, 0, 6, 2), "b": (0, 2, 6, 4)})
        south = [s for s in topo.segments if s.orient == "h" and s.c == 2.0]
        self.assertEqual([(s.a, s.b) for s in south], [("a", "b"), (EXTERIOR, "b"), ("c", "b")])
        self.assertEqual(len({s.uid for s in topo.segments}), len(topo.segments))
        top = topology.build({"a": (0, 0, 2, 2), "b": (-2, 2, 1, 4), "c": (-2, -2, 1, 0)})
        west = [s for s in top.segments if s.key == "a|W"]
        self.assertEqual(len(west), 1)                  # (one free piece; the rest of the line is not a's)

    def test_walls_never_cross(self):
        boxes = {"a": (0, 0, 4, 3), "b": (4, 0, 8, 3), "c": (0, 3, 4, 6), "d": (4, 3, 8, 6)}
        concept = plan(*(room(u, *b) for u, b in boxes.items()))
        topo = topology.build(boxes)
        self.assertEqual(topo.nodes[(4.0, 3.0)], "X")
        runs = topology.wall_runs(concept, topo)
        self._runs_are_sound(concept, topo, runs)
        inside = [r for r in runs if not r.outside]
        self.assertEqual(len(inside), 3)                # one whole, the other cut at the crossing
        whole = max(inside, key=lambda r: r.length)
        self.assertEqual((whole.orient, whole.length), ("h", 8.0))

    def _runs_are_sound(self, concept, topo, runs):
        for i, a in enumerate(runs):
            for b in runs[i + 1:]:
                if a.orient != b.orient:
                    self.assertFalse(a.lo + 1e-6 < b.c < a.hi - 1e-6 and b.lo + 1e-6 < a.c < b.hi - 1e-6,
                                     "walls cross: {} {}".format(a, b))
                elif abs(a.c - b.c) < 1e-9:
                    self.assertFalse(min(a.hi, b.hi) - max(a.lo, b.lo) > 1e-6, "walls over each other")
        covered = [key for run in runs for key in run.keys]
        self.assertEqual(len(covered), len(set(covered)))
        walls = {s.uid for s in topo.segments if topology.is_wall(topology.kind_of(concept, s)[0])}
        self.assertEqual(set(covered), walls)
        for run in runs:
            self.assertAlmostEqual(sum(topo.segment(k).length for k in run.keys), run.length, places=6)

    def test_runs_of_the_reference_house_and_of_big_plans(self):
        concept = samples.t3_house()
        topo = topology.build(validate.boxes_of(concept))
        runs = topology.wall_runs(concept, topo)
        self._runs_are_sound(concept, topo, runs)
        self.assertEqual(len(runs), 17)
        self.assertEqual(sum(1 for r in runs if r.wall_type == "parede_dupla_xps"), 8)
        self.assertFalse(any(pair_key("sala", "jantar") in r.keys for r in runs))    # one open space
        self.assertTrue(all(a.outside or not b.outside for a, b in zip(runs, runs[1:])))   # exterior first
        for count in (10, 50):
            big = samples.grid_plan(count)
            topo = topology.build(validate.boxes_of(big))
            self._runs_are_sound(big, topo, topology.wall_runs(big, topo))

    def test_what_a_boundary_is(self):
        concept = plan(room("in1", 0, 0, 4, 3), room("in2", 4, 0, 8, 3), room("out1", 8, 0, 11, 3, exterior=True),
                       room("out2", 11, 0, 14, 3, exterior=True), relations=(("in1", "in2", "access", True),))
        topo = topology.build(validate.boxes_of(concept))
        kind = {s.uid: topology.kind_of(concept, s) for s in topo.segments}
        self.assertEqual(kind["in1|in2"], ("door", "parede_alv_15"))
        self.assertEqual(kind["in1|W"], ("wall", "parede_dupla_xps"))
        self.assertEqual(kind["in2|out1"], ("wall", "parede_dupla_xps"))
        self.assertEqual(kind["out1|out2"], ("virtual", ""))
        self.assertEqual(kind["out2|E"], ("virtual", ""))
        concept.boundaries["in1|W"] = BoundaryRule(kind="wall", wall_type="parede_alv_20")
        concept.boundaries["in1|in2"] = BoundaryRule(kind="virtual")
        concept.boundaries["in2|N"] = BoundaryRule(kind="glass")
        self.assertEqual(topology.kind_of(concept, topo.segment("in1|W")), ("wall", "parede_alv_20"))
        self.assertEqual(topology.kind_of(concept, topo.segment("in1|in2"))[0], "virtual")
        issues = validate.check(concept, topo)
        later = [i for i in issues if i.code == "boundary_not_made"]
        self.assertEqual([(i.boundary, i.found) for i in later], [("in2|N", "glass")])

    def test_leftovers(self):
        ring = {"s": (0, 0, 6, 2), "n": (0, 4, 6, 6), "w": (0, 2, 2, 4), "e": (4, 2, 6, 4)}
        topo = topology.build(ring)
        self.assertEqual([(round(a, 3), what) for _o, a, what in topo.leftovers], [(4.0, "hole")])
        gap = {"a": (0, 0, 4, 3), "b": (4.3, 0, 8, 3)}
        self.assertEqual(topology.build(gap).leftovers, [])
        found = topology.build(gap, 0.6).leftovers
        self.assertEqual([(round(a, 3), what) for _o, a, what in found], [(0.9, "gap")])
        self.assertEqual(topology.build({"a": (0, 0, 4, 3), "b": (9, 0, 12, 3)}, 0.6).leftovers, [])

    def test_overlaps_and_rooms_of_no_size(self):
        topo = topology.build({"a": (0, 0, 4, 3), "b": (3.5, 1, 7, 5), "flat": (0, 5, 3, 5), "c": (0, 0, 4, 3)})
        self.assertEqual([(a, b) for a, b, *_ in topo.overlaps], [("a", "b"), ("a", "c"), ("b", "c")])
        self.assertFalse(any("flat" in (s.a, s.b) for s in topo.segments))
        self.assertEqual(topology.distance((0, 0, 1, 1), (4, 5, 6, 6)), 5.0)
        self.assertEqual(topology.distance((0, 0, 2, 2), (1, 1, 3, 3)), 0.0)


class Engine(unittest.TestCase):
    def test_a_plan_that_is_right_is_left_alone(self):
        concept = samples.t3_house()
        sol = spatial.regularise(concept, thickness=thickness)
        self.assertEqual(sol.status, spatial.VALID)
        self.assertEqual(sol.moved(concept), {})
        self.assertEqual(validate.counts(sol.issues)["error"], 0)
        self.assertEqual(validate.counts(sol.issues)["warning"], 0)
        self.assertEqual(sol.algo, spatial.ALGO)

    def test_nothing_is_changed_in_the_concept(self):
        concept = samples.t3_house(sketch=True)
        before = json.dumps(data.to_dict(concept), sort_keys=True)
        spatial.regularise(concept, thickness=thickness)
        self.assertEqual(json.dumps(data.to_dict(concept), sort_keys=True), before)

    def test_a_sketch_becomes_a_plan(self):
        concept = samples.t3_house(sketch=True)
        sol = spatial.regularise(concept, thickness=thickness)
        self.assertEqual(sol.status, spatial.VALID)
        self.assertEqual(len(sol.boxes), 12)
        self.assertEqual(sol.topology.overlaps, [])
        self.assertEqual(sol.topology.leftovers, [])
        self.assertEqual(codes(sol.issues, "error"), [])
        reference = samples.t3_house()
        for uid, box in sol.boxes.items():
            for got, wanted in zip(box, reference.spaces[uid].rect):
                self.assertLessEqual(abs(got - wanted), 0.16, uid)
            for c in box:                               # on the module
                self.assertAlmostEqual(c / 0.05, round(c / 0.05), places=6)
        # the façades are single lines again
        self.assertEqual(len({sol.boxes[u][1] for u in ("garagem", "sala", "jantar", "cozinha")}), 1)
        self.assertEqual(len({sol.boxes[u][3] for u in ("suite", "is_suite", "quarto1", "quarto2")}), 1)
        self.assertEqual(sol.boxes["garagem"][0], sol.boxes["suite"][0])
        self.assertTrue(all(0.0 <= v for v in sol.metrics.values()))
        self.assertEqual(sol.metrics["relations"], 0.0)

    def test_the_same_in_gives_the_same_out(self):
        concept = samples.t3_house(sketch=True)
        first = spatial.regularise(concept, thickness=thickness)
        second = spatial.regularise(data.copy(concept), thickness=thickness)
        self.assertEqual(first.boxes, second.boxes)
        self.assertEqual(first.score, second.score)
        self.assertEqual([i.key() for i in first.issues], [i.key() for i in second.issues])
        shuffled = data.copy(concept)
        keys = list(shuffled.spaces)
        random.Random(3).shuffle(keys)
        shuffled.spaces = {k: shuffled.spaces[k] for k in keys}
        rels = list(shuffled.relations)
        random.Random(5).shuffle(rels)
        shuffled.relations = {k: shuffled.relations[k] for k in rels}
        third = spatial.regularise(shuffled, thickness=thickness)
        self.assertEqual(first.boxes, third.boxes)
        self.assertEqual(first.score, third.score)

    def test_a_locked_room_does_not_move(self):
        concept = samples.t3_house(sketch=True)
        for uid in ("cozinha", "quarto1"):
            concept.spaces[uid].locked = True
        concept.spaces["garagem"].locks = ["position"]
        sol = spatial.regularise(concept, thickness=thickness)
        for uid in ("cozinha", "quarto1", "garagem"):
            for got, was in zip(sol.boxes[uid], concept.spaces[uid].sketch_box()):
                self.assertAlmostEqual(got, was, places=9, msg=uid)
        # the others came to them
        self.assertEqual(sol.boxes["patio"][0], sol.boxes["cozinha"][2])
        self.assertEqual(sol.boxes["jantar"][2], sol.boxes["cozinha"][0])
        self.assertEqual(sol.topology.overlaps, [])

    def test_two_locked_rooms_over_each_other_are_said(self):
        concept = plan(room("a", 0, 0, 4.1, 3, locked=True), room("b", 4, 0, 8, 3, locked=True))
        sol = spatial.regularise(concept)
        self.assertEqual(sol.status, spatial.INVALID)
        self.assertEqual(codes(sol.issues, "error"), ["overlap"])
        self.assertEqual(sol.moved(concept), {})

    def test_a_locked_size_is_kept(self):
        concept = plan(room("a", 0, 0, 4.07, 3), room("b", 4.2, 0.1, 8, 3.1, locks=["width"]))
        for s in concept.spaces.values():
            s.rect = None
        sol = spatial.regularise(concept)
        self.assertAlmostEqual(sol.boxes["b"][2] - sol.boxes["b"][0], 3.8, places=9)
        self.assertEqual(sol.boxes["a"][2], sol.boxes["b"][0])

    def test_only_the_rooms_asked_for(self):
        concept = samples.t3_house(sketch=True)
        for s in concept.spaces.values():
            s.rect = list(s.sketch_box())
        sol = spatial.regularise(concept, only=["quarto1", "quarto2"], thickness=thickness)
        self.assertLessEqual(set(sol.moved(concept)), {"quarto1", "quarto2"})
        self.assertTrue(sol.moved(concept))

    def test_small_overlaps_are_resolved_and_deep_ones_said(self):
        small = plan(room("a", 0, 0, 4.2, 3), room("b", 3.9, 0, 8, 3))
        small.profile.snap = 0.05                       # (so that it is the overlap step that has to do it)
        sol = spatial.regularise(small)
        self.assertEqual(sol.status, spatial.VALID)
        self.assertEqual(sol.boxes["a"][2], sol.boxes["b"][0])
        self.assertIn(("overlap_resolved", "a", "b"), sol.notes)
        deep = plan(room("a", 0, 0, 5, 3), room("b", 3, 0, 8, 3))
        sol = spatial.regularise(deep)
        self.assertEqual(sol.status, spatial.INVALID)
        self.assertEqual(codes(sol.issues, "error"), ["overlap"])
        self.assertEqual(sol.boxes["a"], [0.0, 0.0, 5.0, 3.0])      # not «put right» in silence
        same = plan(room("a", 0, 0, 4, 3), room("b", 0, 0, 4, 3))
        self.assertEqual(spatial.regularise(same).status, spatial.INVALID)
        inside = plan(room("a", 0, 0, 6, 6), room("b", 2, 2, 2.4, 2.4))
        self.assertEqual(codes(spatial.regularise(inside).issues, "error"), ["overlap"])

    def test_the_site(self):
        concept = plan(room("a", -0.2, 0, 4, 3), room("b", 4, 0, 8, 3))
        concept.site.rect = [0.0, -2.0, 10.0, 6.0]
        sol = spatial.regularise(concept)
        self.assertEqual(sol.boxes["a"][0], 0.0)
        self.assertEqual(sol.status, spatial.VALID)
        far = plan(room("a", -3, 0, 4, 3))
        far.site.rect = [0.0, -2.0, 10.0, 6.0]
        sol = spatial.regularise(far)
        self.assertEqual(sol.status, spatial.INVALID)
        self.assertEqual(codes(sol.issues, "error"), ["outside_site"])
        self.assertEqual(sol.boxes["a"][0], -3.0)

    def test_areas_are_fitted_only_where_an_edge_is_free(self):
        alone = plan(room("a", 0, 0, 4, 3, target_area=16.0))
        sol = spatial.regularise(alone)
        self.assertAlmostEqual((sol.boxes["a"][2] - sol.boxes["a"][0]) * (sol.boxes["a"][3] - sol.boxes["a"][1]),
                               16.0, delta=0.3)
        self.assertIn(("area_fitted", "a"), sol.notes)
        alone.spaces["a"].locks = ["area"]
        self.assertEqual(spatial.regularise(alone).boxes["a"], [0.0, 0.0, 4.0, 3.0])
        alone.spaces["a"].locks = []
        alone.profile.fit_areas = False
        self.assertEqual(spatial.regularise(alone).boxes["a"], [0.0, 0.0, 4.0, 3.0])
        # in a row of three the middle room's free sides are on the row's two façades: it is not pulled out of them
        row = plan(room("a", 0, 0, 4, 3), room("b", 4, 0, 8, 3, target_area=20.0), room("c", 8, 0, 12, 3))
        sol = spatial.regularise(row)
        self.assertEqual(sol.boxes["b"], [4.0, 0.0, 8.0, 3.0])
        self.assertEqual(codes(sol.issues), ["area_off"])

    def test_the_area_wanted_is_the_clear_one(self):
        alone = plan(room("a", 0, 0, 4, 3, target_area=16.0))
        sol = spatial.regularise(alone, thickness=thickness)
        box = sol.boxes["a"]
        clear = (box[2] - box[0] - 0.335) * (box[3] - box[1] - 0.335)
        self.assertAlmostEqual(clear, 16.0, delta=0.3)
        self.assertEqual(codes(sol.issues), [])

    def test_bubbles_and_free_shapes(self):
        bubble = Space(uid="a", shape="ellipse", x=5.0, y=5.0, w=3.0, h=2.0, target_area=12.0)
        box = spatial.start_box(bubble)
        self.assertAlmostEqual((box[2] - box[0]) * (box[3] - box[1]), 12.0)
        self.assertAlmostEqual((box[0] + box[2]) / 2.0, 5.0)
        self.assertAlmostEqual((box[2] - box[0]) / (box[3] - box[1]), 1.5)
        no_area = Space(uid="b", shape="ellipse", x=0.0, y=0.0, w=4.0, h=4.0)
        box = spatial.start_box(no_area)
        self.assertAlmostEqual((box[2] - box[0]) * (box[3] - box[1]), math.pi * 4.0)
        self.assertIsNone(spatial.start_box(Space(uid="c")))
        shape = [(0, 0), (5, 0.4), (5.3, 3.1), (2, 3.6), (-0.3, 3)]
        rect = spatial.rectangle_of(shape, 18.0)
        self.assertAlmostEqual((rect[2] - rect[0]) * (rect[3] - rect[1]), 18.0)
        self.assertIsNone(spatial.rectangle_of([(0, 0), (1, 1)]))
        free = Space(uid="f", shape="free", outline=[list(p) for p in shape], target_area=18.0)
        concept = plan(free)
        sol = spatial.regularise(concept)
        self.assertEqual(sol.status, spatial.VALID)
        self.assertEqual(free.outline, [list(p) for p in shape])    # as drawn, kept
        self.assertIsNone(free.rect)
        thin = Space(uid="t", shape="ellipse", x=0, y=0, w=8.0, h=1.0, target_area=9.0, min_width=2.4)
        box = spatial.start_box(thin)
        self.assertGreaterEqual(min(box[2] - box[0], box[3] - box[1]), 2.4 - 1e-9)

    def test_a_room_with_no_size(self):
        concept = plan(room("a", 0, 0, 4, 3), Space(uid="b", name="b"))
        sol = spatial.regularise(concept)
        self.assertNotIn("b", sol.boxes)
        self.assertIn("no_geometry", codes(sol.issues, "error"))
        self.assertNotEqual(sol.status, spatial.VALID)

    def test_cancel_and_time(self):
        concept = samples.grid_plan(50, crooked=0.1)
        sol = spatial.regularise(concept, cancelled=lambda: True)
        self.assertEqual((sol.status, sol.boxes), (spatial.CANCELLED, {}))
        calls = []

        def later():
            calls.append(1)
            return len(calls) > 2
        self.assertEqual(spatial.regularise(concept, cancelled=later).status, spatial.CANCELLED)
        sol = spatial.regularise(concept, time_limit=0.0)
        self.assertEqual(sol.status, spatial.PARTIAL)
        self.assertIn(("time_limit",), sol.notes)
        self.assertEqual(len(sol.boxes), 50)

    def test_nothing_to_do(self):
        sol = spatial.regularise(Concept())
        self.assertEqual((sol.status, sol.boxes, sol.issues), (spatial.VALID, {}, []))

    def test_edges_far_apart_are_two_alignments(self):
        # 15 cm between the two lines, but 6 m between the rooms: each stays where it is
        concept = plan(room("a", 0, 0, 3, 3), room("b", 9, 0.15, 12, 3))
        self.assertEqual(spatial.regularise(concept).moved(concept), {})
        near = plan(room("a", 0, 0, 3, 3), room("b", 4, 0.15, 7, 3))
        sol = spatial.regularise(near)
        self.assertEqual(sol.boxes["a"][1], sol.boxes["b"][1])
        # a façade of rooms each next to the other is one line from end to end
        row = plan(*(room("r{}".format(i), 4 * i, 0.04 * (i % 3), 4 * i + 4, 3) for i in range(6)))
        sol = spatial.regularise(row)
        self.assertEqual(len({b[1] for b in sol.boxes.values()}), 1)

    def test_a_regular_plan_stays_as_it_is(self):
        for concept in (samples.t3_house(sketch=True), samples.grid_plan(25, crooked=0.1)):
            sol = spatial.regularise(concept, thickness=thickness)
            for uid, box in sol.boxes.items():
                concept.spaces[uid].rect = list(box)
            again = spatial.regularise(concept, thickness=thickness)
            self.assertEqual(again.moved(concept), {})

    def test_tiny_differences_leave_no_tiny_walls(self):
        concept = plan(room("a", 0, 0, 4, 3), room("b", 4.001, 0.002, 8, 3.001), room("c", 0.002, 3.001, 8.001, 6))
        for s in concept.spaces.values():
            s.rect = None
        sol = spatial.regularise(concept)
        self.assertGreaterEqual(min(s.length for s in sol.topology.segments), 1.0)
        self.assertEqual(sol.topology.leftovers, [])

    def test_big_plans(self):
        took = {}
        for count in (10, 25, 50, 100):
            concept = samples.grid_plan(count, crooked=0.1)
            self.assertEqual(len(concept.spaces), count)
            started = time.perf_counter()
            sol = spatial.regularise(concept, thickness=thickness)
            took[count] = time.perf_counter() - started
            self.assertEqual(sol.status, spatial.VALID, count)
            self.assertEqual(sol.topology.overlaps, [])
            self.assertEqual(codes(sol.issues, "error"), [])
            runs = topology.wall_runs(concept, sol.topology)
            self.assertTrue(runs)
        self.assertLess(took[100], 5.0)                 # (measured: docs/CONCEPCAO-PROGRESSO.md)


class Validation(unittest.TestCase):
    def test_reference_house_is_clean(self):
        concept = samples.t3_house()
        issues = validate.check(concept, thickness=thickness)
        self.assertEqual(issues, [])
        groups = validate.reach(concept, topology.build(validate.boxes_of(concept)), validate.boxes_of(concept))
        self.assertEqual(len(groups), 1)

    def test_sizes_wishes_and_musts(self):
        concept = plan(room("a", 0, 0, 3, 2, target_area=12.0, min_area=9.0, min_width=2.5, min_length=4.0,
                            max_area=5.0))
        issues = validate.check(concept)
        self.assertEqual(codes(issues, "warning"), ["max_area", "min_area", "min_length", "min_width"])
        self.assertEqual(codes(issues, "info"), ["area_off"])
        self.assertEqual(codes(issues, "error"), [])
        concept.spaces["a"].must = ["min_area", "min_width"]
        issues = validate.check(concept)
        self.assertEqual(codes(issues, "error"), ["min_area", "min_width"])
        found = next(i for i in issues if i.code == "min_area")
        self.assertEqual((found.expected, found.found, found.unit, found.spaces), (9.0, 6.0, "m²", ["a"]))
        self.assertEqual(issues[0].severity, "error")   # the worst first
        # alone and free, the engine gives it the room it must have (3 × 4 m); locked, it can only say so
        sol = spatial.regularise(concept)
        self.assertEqual((sol.status, sol.boxes["a"]), (spatial.VALID, [0.0, 0.0, 3.0, 4.0]))
        concept.spaces["a"].locked = True
        sol = spatial.regularise(concept)
        self.assertEqual(sol.status, spatial.INVALID)
        self.assertEqual(codes(sol.issues, "error"), ["min_area", "min_width"])

    def test_clear_sizes_are_inside_the_walls(self):
        concept = plan(room("a", 0, 0, 4, 3, min_width=2.8), room("b", 4, 0, 8, 3))
        self.assertEqual(validate.check(concept), [])
        issues = validate.check(concept, thickness=thickness)
        self.assertEqual(codes(issues), ["min_width"])
        self.assertAlmostEqual(issues[0].found, 3.0 - 0.335, places=3)
        self.assertEqual(issues[0].note, "net")
        topo = topology.build(validate.boxes_of(concept))
        net = validate.net_box(concept, topo, "a", (0, 0, 4, 3), thickness)
        self.assertAlmostEqual(net[0], 0.1675)
        self.assertAlmostEqual(net[2], 4 - 0.075)

    def test_relations(self):
        concept = plan(room("a", 0, 0, 4, 3), room("b", 4, 0, 8, 3), room("c", 20, 0, 24, 3),
                       room("d", 4, 3, 4.5, 6),
                       relations=(("a", "b", "access", True), ("a", "c", "adjacent", True),
                                  ("a", "c", "near", False), ("a", "b", "apart", False),
                                  ("a", "d", "access", True), ("b", "c", "vertical", False),
                                  ("a", EXTERIOR, "access", True), ("b", "c", "depends", False)))
        issues = validate.check(concept)
        by = {i.relation: i for i in issues if i.relation}
        self.assertNotIn("r0", by)
        self.assertEqual((by["r1"].code, by["r1"].severity), ("relation_adjacent", "error"))
        self.assertEqual((by["r2"].code, by["r2"].severity, by["r2"].found), ("relation_near", "warning", 16.0))
        self.assertEqual((by["r3"].code, by["r3"].severity), ("relation_apart", "warning"))
        self.assertEqual(by["r4"].code, "relation_access")      # too short a boundary for a door
        self.assertEqual((by["r4"].expected, by["r4"].found), (1.0, 0.0))
        self.assertEqual((by["r5"].code, by["r5"].severity), ("relation_not_checked", "info"))
        self.assertNotIn("r6", by)
        self.assertEqual(by["r7"].code, "relation_depends")
        # the two that cannot both be met are both there to see: neither is given up in silence
        self.assertIn("r3", by)
        sol = spatial.regularise(concept)
        self.assertEqual(sol.status, spatial.INVALID)
        self.assertGreater(sol.metrics["relations"], 0.0)

    def test_rooms_that_cannot_be_reached(self):
        concept = plan(room("a", 0, 0, 4, 3), room("b", 4, 0, 8, 3), room("c", 8, 0, 12, 3),
                       relations=(("a", "b", "access", True),))
        issues = validate.check(concept)
        lost = [i for i in issues if i.code == "no_access"]
        self.assertEqual([i.spaces for i in lost], [["c"]])
        concept.boundaries[pair_key("b", "c")] = BoundaryRule(kind="virtual")      # one open space with b
        self.assertEqual([i for i in validate.check(concept) if i.code == "no_access"], [])
        self.assertEqual(codes(validate.check(plan(room("a", 0, 0, 4, 3), room("b", 4, 0, 8, 3)))), [])

    def test_facade(self):
        concept = plan(room("a", 0, 0, 3, 3), room("b", 3, 0, 6, 3), room("c", 6, 0, 9, 3),
                       room("d", 0, 3, 9, 6), room("e", 0, -3, 9, 0), room("f", -3, -3, 0, 6), room("g", 9, -3, 12, 6))
        concept.spaces["b"].facade = True
        self.assertEqual(codes(validate.check(concept)), ["no_facade"])
        concept.spaces["b"].must = ["facade"]
        self.assertEqual(codes(validate.check(concept), "error"), ["no_facade"])
        concept.spaces["d"].exterior = True             # a patio counts as outside
        self.assertEqual(codes(validate.check(concept)), [])

    def test_programme_and_conflicts(self):
        concept = plan(room("a", 0, 0, 4, 3, use="cozinha", need="n1"), room("b", 4, 0, 8, 3, use="is"),
                       relations=(("a", "b", "access", True),))
        issues = validate.check(concept, needs=[("n1", "Cozinha", 1), ("n2", "Quarto", 2)],
                                conflict=lambda x, y: "kitchen|bath" if {x, y} == {"cozinha", "is"} else None)
        self.assertEqual(codes(issues), ["conflicting_uses", "not_placed"])
        missing = next(i for i in issues if i.code == "not_placed")
        self.assertEqual((missing.need, missing.expected, missing.found, missing.note), ("n2", 2, 0, "Quarto"))

    def test_sketch_that_crosses_itself(self):
        bow = Space(uid="x", shape="free", outline=[[0, 0], [4, 3], [4, 0], [0, 3]], target_area=6.0)
        self.assertIn("sketch_crosses_itself", codes(validate.check(plan(bow))))

    def test_issues_are_always_in_the_same_order(self):
        concept = samples.t3_house(sketch=True)
        for s in concept.spaces.values():
            s.rect = list(s.sketch_box())
        first = [i.key() for i in validate.check(concept, thickness=thickness)]
        self.assertTrue(first)
        self.assertEqual(first, [i.key() for i in validate.check(data.copy(concept), thickness=thickness)])
        self.assertEqual(len(first), len(set(first)))


class Axes(unittest.TestCase):
    def test_reference_house(self):
        concept = samples.t3_house()
        topo = topology.build(validate.boxes_of(concept))
        found = axes.axes(concept, topo)
        self.assertEqual(len(found), 14)
        self.assertEqual([a.orient for a in found], ["v"] * 9 + ["h"] * 5)
        self.assertEqual(found[0].source, "x:0.000")
        self.assertTrue(found[0].outside)
        self.assertEqual(found[0].ends(), ((0.0, -1.5), (0.0, 12.4)))
        cs = [a.c for a in found if a.orient == "v"]
        self.assertEqual(cs, sorted(cs))
        # the patio's far side has no wall: no axis there
        self.assertNotIn("x:19.100", [a.source for a in found])
        self.assertNotIn("y:8.650", [a.source for a in found])          # 2,65 m of wall — but it is over 2 m…
        # …it is the one at 8,80 m, 15 cm away and outside, that stays

    def test_short_and_near_alignments(self):
        concept = plan(room("a", 0, 0, 6, 4), room("b", 6, 0, 7.2, 1.2), room("c", 6, 1.2, 7.2, 4))
        topo = topology.build(validate.boxes_of(concept))
        self.assertNotIn("y:1.200", [a.source for a in axes.axes(concept, topo)])
        ref = [a for a in axes.axes(concept, topo, reference=True) if a.source == "y:1.200"]
        self.assertEqual([a.kind for a in ref], [axes.REFERENCE])
        self.assertEqual(axes.axes(Concept(), topology.build({})), [])


class Library(unittest.TestCase):
    def test_house(self):
        house = library.typology("habitacao_unifamiliar")
        self.assertIs(house, library.HOUSE)
        keys = [t.key for t in house.templates]
        self.assertEqual(len(keys), len(set(keys)))
        for wanted in ("sala_estar", "sala_jantar", "cozinha", "quarto_individual", "quarto_duplo", "suite",
                       "closet", "is_suite", "is_comum", "escritorio", "lavandaria", "despensa", "arrumos",
                       "garagem", "circulacao", "entrada", "varanda", "terraco", "patio", "jardim"):
            self.assertIn(wanted, keys)
        for t in house.templates:
            self.assertGreater(t.area, 0.0, t.key)
            self.assertIn(t.zone, library.ZONE_KINDS, t.key)
            self.assertTrue(t.name("pt") and t.name("en"))
            self.assertEqual(t.source, "recommended")   # never a regulation's
            for other, kind, _required in t.relations:
                self.assertIn(other, keys, t.key)
                self.assertIn(kind, data.RELATION_KINDS)
        programme = library.programme(house)
        self.assertTrue(programme)
        self.assertIsNone(library.typology("castelo"))
        self.assertIsNone(library.template("habitacao_unifamiliar", "masmorra"))
        self.assertEqual(library.typology("personalizada").templates, ())
        self.assertTrue(set(library.LATER).isdisjoint(t.key for t in library.typologies()))

    def test_the_users_own(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "lib.json")
            self.assertEqual(library.user(path), [])
            tmpl = library.Template("atelier", "Atelier", "Studio", "escritorio", "social", 22.0, 3.5, 1.3)
            mine = library.with_template([], "minha", tmpl, "A minha tipologia")
            library.save_user(path, mine)
            back = library.user(path)
            self.assertEqual([t.key for t in back], ["minha"])
            self.assertEqual(back[0].template("atelier").area, 22.0)
            self.assertEqual(back[0].template("atelier").source, "architect")
            again = library.with_template(back, "minha", library.Template("atelier", "Atelier", "Studio",
                                                                         "escritorio", "social", 30.0, 3.5, 1.3))
            self.assertEqual(len(again[0].templates), 1)
            self.assertEqual(again[0].template("atelier").area, 30.0)
            self.assertIn("minha", [t.key for t in library.typologies(path)])
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("{ not json")
            self.assertEqual(library.user(path), [])


class Sketching(unittest.TestCase):
    """What the drawing board asks of the Concept (core/concept/sketching.py), with no window."""

    def test_what_is_under_a_point(self):
        concept = plan(room("a", 0, 0, 4, 3), room("b", 4, 0, 8, 3), relations=[("a", "b", "access", True)])
        small = Space(uid="c", name="c", x=1.0, y=1.0, w=1.0, h=1.0, shape="rect")
        bubble = Space(uid="d", name="d", x=20.0, y=0.0, w=4.0, h=2.0, shape="ellipse")
        free = Space(uid="e", name="e", x=31.0, y=1.0, w=2.0, h=2.0, shape="free",
                     outline=[[30, 0], [32, 0], [30, 2]])
        for space in (small, bubble, free):
            concept.spaces[space.uid] = space
        self.assertEqual(sketching.hit_room(concept, 3.0, 2.0), "a")
        self.assertEqual(sketching.hit_room(concept, 1.0, 1.0), "c")           # (the small one drawn over it)
        self.assertEqual(sketching.hit_room(concept, 20.0, 0.0), "d")
        self.assertIsNone(sketching.hit_room(concept, 21.9, 0.95))            # (in its box, outside the bubble)
        self.assertEqual(sketching.hit_room(concept, 30.5, 0.5), "e")
        self.assertIsNone(sketching.hit_room(concept, 31.8, 1.8))             # (outside the triangle)
        self.assertIsNone(sketching.hit_room(concept, 100.0, 100.0))
        self.assertEqual(sketching.rooms_in(concept, -1, -1, 9, 4), ["a", "b", "c"])
        topo = topology.build(validate.boxes_of(plan(room("a", 0, 0, 4, 3), room("b", 4, 0, 8, 3))))
        self.assertEqual(sketching.hit_boundary(topo, 4.05, 1.5, 0.2).uid, "a|b")
        self.assertEqual(sketching.hit_boundary(topo, 2.0, 3.1, 0.2).uid, side_key("a", "N"))
        self.assertIsNone(sketching.hit_boundary(topo, 2.0, 1.5, 0.2))
        rel = next(iter(concept.relations))
        self.assertEqual(sketching.hit_relation(concept, 4.0, 1.6, 0.3), rel)
        self.assertIsNone(sketching.hit_relation(concept, 4.0, 2.5, 0.3))

    def test_the_way_in_is_drawn_to_the_nearest_side(self):
        concept = plan(room("a", 0, 0, 4, 3), room("b", 4, 0, 8, 3), relations=[("b", EXTERIOR, "access", True)])
        rel = next(iter(concept.relations.values()))
        start, end = sketching.relation_ends(concept, rel)
        self.assertEqual(start, (6.0, 1.5))
        self.assertTrue(end[0] > 8.0 or end[1] < 0.0 or end[1] > 3.0)          # (beyond a side that is outside)
        del concept.spaces["b"]
        self.assertIsNone(sketching.relation_ends(concept, rel))

    def test_catching_the_others_sides(self):
        concept = plan(room("a", 0, 0, 4, 3), room("b", 4.5, 0.2, 8, 3))
        dx, dy, at_x, at_y = sketching.snap_move(concept, ["b"], -0.4, -0.1, 0.15)
        self.assertAlmostEqual(dx, -0.5)                                       # b's west side on a's east side
        self.assertAlmostEqual(dy, -0.2)                                       # …and its south side in line
        self.assertEqual((at_x, at_y), (4.0, 0.0))
        self.assertEqual(sketching.snap_move(concept, ["b"], 3.0, 5.0, 0.15)[:2], (3.0, 5.0))  # (nothing near)
        self.assertEqual(sketching.snap_move(concept, ["a", "b"], 1.0, 1.0, 0.15)[:2], (1.0, 1.0))
        box = sketching.stretch(concept, "a", (0, 0, 4, 3), "E", 4.45, 9.0, 0.15)
        self.assertEqual(box, (0, 0, 4.5, 3))                                  # (only the side held moves)
        box = sketching.stretch(concept, "a", (0, 0, 4, 3), "NE", 6.0, 5.0, 0.15)
        self.assertEqual(box, (0, 0, 6.0, 5.0))
        box = sketching.stretch(concept, "a", (0, 0, 4, 3), "W", 9.0, 0.0, 0.15)
        self.assertAlmostEqual(box[0], 4 - 0.30)                               # (never inside out)
        self.assertEqual(sketching.handle_at((0, 0, 4, 3), 4.05, 2.95, 0.1), "NE")
        self.assertEqual(sketching.handle_at((0, 0, 4, 3), 0.0, 1.5, 0.1), "W")
        self.assertIsNone(sketching.handle_at((0, 0, 4, 3), 2.0, 1.0, 0.1))
        self.assertEqual(set(sketching.handle_points((0, 0, 4, 3))), set(sketching.HANDLES))
        self.assertEqual(sketching.snap_point(concept, 3.9, 2.95, 0.15), (4.0, 3.0))

    def test_a_line_drawn_by_hand(self):
        drawn = [(0, 0), (1, 0.02), (2, -0.01), (4, 0), (4.02, 1.5), (4, 3), (2, 3.03), (0, 3), (0.01, 1.4),
                 (0.03, 0.04)]
        ring = sketching.closed_outline(drawn, 0.1)
        self.assertEqual(len(ring), 4)
        self.assertAlmostEqual(abs(data.ring_area(ring)), 12.0, delta=0.3)
        self.assertIsNone(sketching.closed_outline([(0, 0), (1, 0), (2, 0.001)], 0.1))     # (a line: no shape)
        self.assertIsNone(sketching.closed_outline([(0, 0)], 0.1))
        self.assertEqual(sketching.simplify([(0, 0), (0, 0), (1, 0)], 0.1), [(0.0, 0.0), (1.0, 0.0)])

    def test_how_the_programme_stands(self):
        house = library.HOUSE
        concept = Concept(typology=house.key)
        rows = sketching.programme_state(concept, house)
        totals = sketching.programme_totals(rows)
        self.assertEqual(totals["placed"], 0)
        self.assertEqual(totals["wanted"], sum(n for _t, n in library.programme(house)))
        self.assertEqual(totals["pending"], totals["wanted"])
        concept.spaces["s"] = Space(uid="s", name="Sala", template="sala_estar", target_area=27.0, w=5, h=5)
        concept.spaces["c"] = Space(uid="c", name="Closet", template="closet", target_area=5.0, w=2, h=2)
        concept.spaces["x"] = Space(uid="x", name="Outro", w=2, h=3)
        rows = {r.key: r for r in sketching.programme_state(concept, house)}
        self.assertEqual((rows["sala_estar"].placed, rows["sala_estar"].pending, rows["sala_estar"].placed_area),
                         (1, 0, 27.0))
        self.assertEqual((rows["closet"].wanted, rows["closet"].placed), (0, 1))   # (offered, not asked: shown)
        self.assertEqual((rows[""].placed, rows[""].placed_area), (1, 6.0))        # (from no template)
        self.assertNotIn("jardim", rows)
        self.assertEqual(sketching.programme_state(concept, None)[0].placed, 3)

    def test_boundary_kinds(self):
        concept = samples.t3_house()
        topo = topology.build(validate.boxes_of(concept))
        kinds = sketching.boundary_kinds(concept, topo)
        self.assertEqual(kinds["jantar|sala"][0], "virtual")
        self.assertEqual(kinds["garagem|sala"], ("wall", concept.profile.interior_wall))
        self.assertEqual(kinds[side_key("garagem", "S")], ("wall", concept.profile.exterior_wall))


if __name__ == "__main__":
    unittest.main()
