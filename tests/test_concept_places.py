"""0.664 — Doors and windows where the architect puts them, and several walls given one type at once.

A window put by hand is kept as a side of its room and a fraction along it (it goes with the room), stands as near
where it was put as building it allows (clear of the corner's wall, of the doors and of the room's other windows —
not of the profile's own distances, which are for what the rules place alone), and the one being moved is the one
that gives way. A door goes to the wall and the place along it the architect chose. In the model both are followed
in place: the same door and the same window, moved — never made again."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

from arqbim.core.concept import data, topology, validate, windows  # noqa: E402
from arqbim.core.concept.data import EXTERIOR, Concept, Relation, Space  # noqa: E402
from arqbim.i18n import _STRINGS  # noqa: E402
from arqbim.model import commands, concept_bim, concept_commands  # noqa: E402,F401
from arqbim.model.document import Document  # noqa: E402

SIZE = ("w120", 1.20, 1.20, 1.00)       # the window of the rules' tests: its key, width, height, sill
THICK = 0.30                            # every wall of the rules' tests: 0,15 + 0,05 = 0,20 m from a corner's axis
BOX = (0.0, 0.0, 5.0, 4.0)


def run(doc, command, params=None, **more):
    return commands.run(doc, command, params or {}, **more)


def room(uid, box, places=None, **more):
    values = dict(daylight=True)
    if places is not None:
        values.update(window_manual=True, window_places=[list(p) for p in places])
    values.update(more)
    return Space(uid=uid, name=uid, rect=list(box), x=(box[0] + box[2]) / 2.0, y=(box[1] + box[3]) / 2.0,
                 w=box[2] - box[0], h=box[3] - box[1], **values)


def plan(*rooms, **profile):
    concept = Concept()
    for space in rooms:
        concept.spaces[space.uid] = space
    for key, value in profile.items():
        setattr(concept.profile, key, value)
    return concept


def topo_of(concept):
    return topology.build(validate.boxes_of(concept), concept.profile.snap * 2.0)


def placed(concept, doors=(), by_hand=None, moving=None):
    return windows.place(concept, topo_of(concept), (lambda _space: SIZE), (lambda _key: THICK), doors, by_hand, moving)


def middles(found, uid=None):
    return [(w.seg, round(w.centre, 3)) for w in found if uid is None or w.room == uid]


# ---------------------------------------------------------------- the rules, without a model

class ByHand(unittest.TestCase):
    def test_where_it_was_put(self):
        found, issues = placed(plan(room("a", BOX, [("S", 0.5)])))
        self.assertEqual((middles(found), issues), ([("a|S", 2.5)], []))
        self.assertEqual([(w.source, w.index, w.key, w.facing) for w in found], [("a#w0", 0, "w120", "S")])
        found, _issues = placed(plan(room("a", BOX, [("E", 0.25), ("N", 0.7), ("W", 0.5)])))
        self.assertEqual(middles(found), [("a|E", 1.0), ("a|N", 3.5), ("a|W", 2.0)])     # (any side, in their order)

    def test_the_rules_place_nothing_in_a_room_put_by_hand(self):
        # by the rules this room has two windows (its area asks for them); by hand it has the one put there
        self.assertEqual(len(placed(plan(room("a", BOX)))[0]), 2)
        self.assertEqual(len(placed(plan(room("a", BOX, [("N", 0.5)])))[0]), 1)
        self.assertEqual(placed(plan(room("a", BOX, [])))[0], [])                # (all taken out: none)
        found, issues = placed(plan(room("a", BOX, [("N", 0.5)], window_count=3, orientation="S")))
        self.assertEqual((middles(found), issues), ([("a|N", 2.5)], []))         # (neither its count nor where it looks)

    def test_only_what_building_it_asks_not_the_profiles_distances(self):
        # the corner: 5 cm clear of the face of the wall across (0,15 + 0,05 + half the window)
        self.assertEqual((windows.HAND_CORNER, windows.HAND_GAP), (0.05, 0.10))
        self.assertEqual(middles(placed(plan(room("a", BOX, [("S", 0.0)])))[0]), [("a|S", 0.8)])
        self.assertEqual(middles(placed(plan(room("a", BOX, [("S", 1.0)])))[0]), [("a|S", 4.2)])
        # 1,00 m along: the rules would keep it 40 cm off the corner (1,15 m); by hand it stays where it was put
        self.assertEqual(middles(placed(plan(room("a", BOX, [("S", 0.2)])))[0]), [("a|S", 1.0)])
        wide = plan(room("a", BOX, [("S", 0.2)]), window_corner=1.50, window_gap=1.50)
        self.assertEqual(middles(placed(wide)[0]), [("a|S", 1.0)])               # (whatever the profile says)

    def test_clear_of_the_other_windows_in_their_order(self):
        # the second was put half over the first: it goes to the nearest place 10 cm clear of it
        found, issues = placed(plan(room("a", BOX, [("S", 0.5), ("S", 0.55)])))
        self.assertEqual((middles(found), issues), ([("a|S", 2.5), ("a|S", 3.8)], []))

    def test_the_one_being_moved_gives_way(self):
        # the same two, the first being dragged: it is the second that stays where it is
        concept = plan(room("a", BOX, [("S", 0.5), ("S", 0.55)]))
        found, _issues = placed(concept, moving={"a": 0})
        self.assertEqual(middles(found), [("a|S", 1.45), ("a|S", 2.75)])
        self.assertEqual([w.index for w in found], [0, 1])
        topo = topo_of(concept)
        self.assertEqual(windows.settled(concept, topo, found, "a", 0), ["S", 0.29])     # (what is kept of it)
        self.assertIsNone(windows.settled(concept, topo, found, "a", 5))

    def test_clear_of_the_doors(self):
        # a 0,90 m door in the middle of the wall: 1,95 … 3,05 m is its own, 10 cm each side included
        found, issues = placed(plan(room("a", BOX, [("S", 0.6)])), doors=[("a|S", 2.5, 0.9)])
        self.assertEqual((middles(found), issues), ([("a|S", 3.65)], []))
        found, _issues = placed(plan(room("a", BOX, [("S", 0.6)])), doors=[("a|N", 2.5, 0.9)])
        self.assertEqual(middles(found), [("a|S", 3.0)])                         # (a door in another wall: nothing)

    def test_no_wall_left_for_it_is_said(self):
        # its side is no longer a wall to the outside (another room came to stand against it)
        concept = plan(room("a", BOX, [("E", 0.5), ("S", 0.5)]), room("b", (5.0, 0.0, 10.0, 4.0), daylight=False))
        found, issues = placed(concept)
        self.assertEqual(middles(found), [("a|S", 2.5)])
        self.assertEqual([(i.code, i.severity, i.spaces, i.expected, i.found) for i in issues],
                         [("window_place_lost", validate.WARNING, ["a"], 2, 1)])
        # a wall 2 m long takes one window, not two
        found, issues = placed(plan(room("a", (0.0, 0.0, 2.0, 4.0), [("S", 0.3), ("S", 0.7)])))
        self.assertEqual((middles(found), [i.code for i in issues]), ([("a|S", 0.8)], ["window_place_lost"]))
        self.assertIn("concept.issue.window_place_lost", _STRINGS)

    def test_it_goes_with_its_room(self):
        concept = plan(room("a", BOX, [("S", 0.5), ("E", 0.25)]))
        concept.spaces["a"].rect = [2.0, 1.0, 10.0, 9.0]                         # (moved and stretched)
        self.assertEqual(middles(placed(concept)[0]), [("a|S", 6.0), ("a|E", 3.0)])

    def test_tried_on_the_board(self):
        # a room that asks for no light gets none — but the one a window is being put in on the board does
        dark = plan(room("a", BOX, daylight=False))
        self.assertEqual(placed(dark)[0], [])
        self.assertEqual(middles(placed(dark, by_hand={"a": [["N", 0.5]]})[0]), [("a|N", 2.5)])
        self.assertEqual(placed(plan(room("a", BOX, [("N", 0.5)], daylight=False)))[0], [])
        # what is tried is in place of the room's own, and of the rules'
        lit = plan(room("a", BOX))
        self.assertEqual(middles(placed(lit, by_hand={"a": [["W", 0.5]]})[0]), [("a|W", 2.0)])
        self.assertFalse(lit.spaces["a"].window_manual)                          # (tried: nothing kept)
        # an outdoor space, or no window type: never
        self.assertEqual(placed(plan(room("a", BOX, exterior=True)), by_hand={"a": [["N", 0.5]]})[0], [])
        self.assertEqual(placed(plan(room("a", BOX), window=""), by_hand={"a": [["N", 0.5]]})[0], [])


class Places(unittest.TestCase):
    def test_a_side_and_how_far_along_it(self):
        self.assertEqual([windows.side_line(BOX, s) for s in "NSEW"],
                         [("h", 4.0, 0.0, 5.0), ("h", 0.0, 0.0, 5.0), ("v", 5.0, 0.0, 4.0), ("v", 0.0, 0.0, 4.0)])
        concept = plan(room("a", BOX), room("b", (5.0, 0.0, 10.0, 4.0)))
        topo = topo_of(concept)
        shared = topo.segment("a|b")
        self.assertEqual((windows.side_of(shared, "a"), windows.side_of(shared, "b")), ("E", "W"))
        self.assertEqual((windows.side_of(topo.segment("a|N"), "a"), windows.side_of(topo.segment("a|S"), "a")),
                         ("N", "S"))
        a = concept.spaces["a"]
        self.assertEqual(windows.place_of(a, topo.segment("a|S"), 2.5), ["S", 0.5])
        self.assertEqual(windows.place_of(a, topo.segment("a|S"), 9.0), ["S", 1.0])      # (kept inside the side)
        self.assertEqual(windows.place_of(a, topo.segment("a|W"), 1.0), ["W", 0.25])

    def test_the_windows_the_rules_gave_as_places(self):
        concept = plan(room("a", BOX))
        topo = topo_of(concept)
        found, _issues = placed(concept)
        self.assertEqual(middles(found), [("a|N", 1.525), ("a|N", 3.475)])
        places = windows.places_now(concept, topo, found, "a")
        self.assertEqual(places, [["N", 0.305], ["N", 0.695]])
        self.assertEqual(middles(placed(concept, by_hand={"a": places})[0]), middles(found))     # (nothing moves)
        self.assertEqual(windows.places_now(concept, topo, [], "a"), [])

    def test_the_wall_to_the_outside_nearest_a_point(self):
        concept = plan(room("a", BOX), room("b", (5.0, 0.0, 10.0, 4.0)))
        topo = topo_of(concept)
        near = lambda x, y: (lambda f: (f[0].uid, f[1]))(windows.nearest_facade(concept, topo, "a", x, y))   # noqa: E731
        self.assertEqual(near(2.0, -1.0), ("a|S", 2.0))
        self.assertEqual(near(-0.5, 3.0), ("a|W", 3.0))
        self.assertEqual(near(6.0, 3.5), ("a|N", 5.0))           # (over the neighbour: not the wall between them)
        self.assertEqual(near(-3.0, 4.2), ("a|N", 0.0))          # (kept inside the wall)
        # a room wholly inside the others has none
        ring = plan(room("m", (5.0, 5.0, 10.0, 10.0)), room("n", (5.0, 10.0, 10.0, 15.0)),
                    room("s", (5.0, 0.0, 10.0, 5.0)), room("e", (10.0, 5.0, 15.0, 10.0)),
                    room("w", (0.0, 5.0, 5.0, 10.0)))
        self.assertIsNone(windows.nearest_facade(ring, topo_of(ring), "m", 7.0, 7.0))

    def test_kept_and_read_back(self):
        self.assertEqual(data.clean_places([["N", 2], ["X", 0.5], "no", ["S", -1], ("E", 0.1234567891), ["W"]]),
                         [["N", 1.0], ["S", 0.0], ["E", 0.123457]])
        self.assertEqual(data.clean_places(None), [])
        concept = plan(room("a", BOX, [("S", 0.25), ("E", 0.5)]), room("b", (5.0, 0.0, 10.0, 4.0)))
        rel = Relation(a="a", b=EXTERIOR, kind="access", position=0.3, seg="a|N")
        concept.relations[rel.uid] = rel
        back = data.from_dict(data.to_dict(concept))
        self.assertEqual((back.spaces["a"].window_manual, back.spaces["a"].window_places),
                         (True, [["S", 0.25], ["E", 0.5]]))
        self.assertEqual((back.spaces["b"].window_manual, back.spaces["b"].window_places), (False, []))
        self.assertEqual((back.relations[rel.uid].seg, back.relations[rel.uid].position), ("a|N", 0.3))
        # a file from before 0.664 has neither: by the rules, the longest wall
        old = data.to_dict(concept)
        for space in old["spaces"]:
            space.pop("window_manual", None)
            space.pop("window_places", None)
        for relation in old["relations"]:
            relation.pop("seg", None)
        back = data.from_dict(old)
        self.assertEqual((back.spaces["a"].window_manual, back.spaces["a"].window_places), (False, []))
        self.assertEqual(back.relations[rel.uid].seg, "")
        # what is not a place is left out when read
        bad = data.to_dict(concept)
        next(s for s in bad["spaces"] if s["uid"] == "a")["window_places"] = [["S", 7], ["?", 0.5], 3]
        self.assertEqual(data.from_dict(bad).spaces["a"].window_places, [["S", 1.0]])


# ---------------------------------------------------------------- the doors' wall and place

class Doors(unittest.TestCase):
    def setUp(self):
        # «a» has three walls to the outside (N 5 m, S 5 m, W 4 m) and one with «b»
        self.concept = plan(room("a", BOX), room("b", (5.0, 0.0, 10.0, 4.0)))
        self.topo = topo_of(self.concept)

    def seat(self, rel):
        found = concept_bim.door_seat(self.concept, self.topo, rel)
        return None if found is None else (found[0].uid, None if found[3] is None else round(found[3], 3))

    def test_the_walls_a_door_may_be_in(self):
        way_in = Relation(a="a", b=EXTERIOR, kind="access")
        self.assertEqual([s.uid for s in concept_bim.door_segs(self.concept, self.topo, way_in)],
                         ["a|N", "a|S", "a|W"])                                  # (the longest first, then by name)
        between = Relation(a="a", b="b", kind="access")
        self.assertEqual([s.uid for s in concept_bim.door_segs(self.concept, self.topo, between)], ["a|b"])
        self.assertEqual([s.uid for s in concept_bim.door_segs(self.concept, self.topo, way_in, hosted={"a|W"})],
                         ["a|W"])

    def test_the_wall_chosen_while_it_is_there(self):
        rel = Relation(a="a", b=EXTERIOR, kind="access")
        self.assertEqual(self.seat(rel), ("a|N", 2.5))                           # (none chosen: the longest)
        rel.seg, rel.position = "a|W", 0.25
        self.assertEqual(self.seat(rel), ("a|W", 1.0))
        rel.seg = "gone|N"
        self.assertEqual(self.seat(rel), ("a|N", 1.25))                          # (gone: the longest again)

    def test_where_a_point_puts_it(self):
        rel = Relation(a="a", b=EXTERIOR, kind="access")
        place = lambda x, y: (lambda f: (f[0].uid, f[1]))(concept_bim.door_place(self.concept, self.topo, rel, x, y))  # noqa: E731
        self.assertEqual(place(1.0, -0.3), ("a|S", 0.2))
        self.assertEqual(place(-0.2, 3.0), ("a|W", 0.75))
        self.assertEqual(place(9.0, 4.1), ("a|N", 1.0))                          # (kept inside its wall)
        between = Relation(a="a", b="b", kind="access")
        found = concept_bim.door_place(self.concept, self.topo, between, 0.0, 1.0)
        self.assertEqual((found[0].uid, found[1]), ("a|b", 0.25))                # (only the wall between its rooms)
        alone = Relation(a="b", b="zz", kind="access")
        self.assertIsNone(concept_bim.door_place(self.concept, self.topo, alone, 0.0, 0.0))


# ---------------------------------------------------------------- the commands, on the reference house

class Base(unittest.TestCase):
    def ok(self, doc, command, params=None, **more):
        result = run(doc, command, params, **more)
        self.assertTrue(result.ok, "{}: {} {}".format(command, result.error, result.message))
        return result

    def no(self, doc, command, params, error):
        result = run(doc, command, params)
        self.assertFalse(result.ok, command)
        self.assertEqual(result.error, error, result.message)
        self.assertTrue(result.message)
        return result

    def house(self):
        doc = Document()
        self.ok(doc, "concept.sample.load", {"sketch": False})
        return doc

    def windows(self, doc, uid):
        return [(w.source, w.seg, round(w.centre, 3)) for w in concept_bim.windows_of(doc.concept)[0] if w.room == uid]

    def door(self, doc, uid):
        concept = doc.concept
        seat = concept_bim.door_seat(concept, concept_bim._topo_of(concept), concept.relations[uid])
        return seat[0].uid, round(seat[3], 3)


class WindowCommands(Base):
    def test_one_moved_the_others_stay(self):
        doc = self.house()
        self.assertEqual(self.windows(doc, "sala"), [("sala#w0", "sala|S", 7.295), ("sala#w1", "sala|S", 8.895)])
        mark = doc.undo_mark()
        r = self.ok(doc, "concept.window.place", {"room": "sala", "index": 0, "x": 7.1, "y": 0.05})
        self.assertEqual((r.data["index"], r.data["window"], r.changed, r.undo_steps), (0, "sala#w0", ["sala"], 1))
        self.assertEqual(doc.undo_mark(), mark + 1)
        sala = doc.concept.spaces["sala"]
        self.assertTrue(sala.window_manual)
        self.assertEqual(sala.window_places, [["S", 0.405941], ["S", 0.761386]])     # (the other kept where it was)
        self.assertEqual(self.windows(doc, "sala"), [("sala#w0", "sala|S", 7.1), ("sala#w1", "sala|S", 8.895)])
        self.assertEqual(self.windows(doc, "quarto1"), [("quarto1#w0", "quarto1|N", 7.725)])     # (the rest: as it was)
        doc.undo()
        self.assertFalse(doc.concept.spaces["sala"].window_manual)
        self.assertEqual(self.windows(doc, "sala"), [("sala#w0", "sala|S", 7.295), ("sala#w1", "sala|S", 8.895)])

    def test_dragged_onto_another_it_stops_beside_it(self):
        doc = self.house()
        self.ok(doc, "concept.window.place", {"room": "sala", "index": 0, "x": 8.9, "y": 0.0})
        # 10 cm clear of the second (8,895 − 0,6 − 0,1 − 0,6), and kept as that: nothing moves afterwards
        self.assertEqual(self.windows(doc, "sala"), [("sala#w0", "sala|S", 7.595), ("sala#w1", "sala|S", 8.895)])
        self.assertEqual(doc.concept.spaces["sala"].window_places, [["S", 0.50396], ["S", 0.761386]])
        # and against the entrance door of the same wall (5,8075 + 0,45 + 0,1 + 0,6)
        self.ok(doc, "concept.window.place", {"room": "sala", "index": 0, "side": "S", "t": 0.0})
        first = next(w for w in concept_bim.windows_of(doc.concept)[0] if w.source == "sala#w0")
        self.assertAlmostEqual(first.centre, 6.9575, places=3)

    def test_by_side_and_fraction_and_the_corner(self):
        doc = self.house()
        self.ok(doc, "concept.window.place", {"room": "quarto1", "index": 0, "side": "N", "t": 0.5})
        self.assertEqual(self.windows(doc, "quarto1"), [("quarto1#w0", "quarto1|N", 7.725)])
        self.assertTrue(doc.concept.spaces["quarto1"].window_manual)             # (by hand, even where it was)
        self.ok(doc, "concept.window.place", {"room": "quarto1", "index": 0, "side": "N", "t": 0.0})
        # the wall is 0,335 m thick: 0,1675 + 0,05 + 0,6 from the corner's axis (6,20)
        first = next(w for w in concept_bim.windows_of(doc.concept)[0] if w.source == "quarto1#w0")
        self.assertAlmostEqual(first.centre, 7.0175, places=3)

    def test_one_more(self):
        doc = self.house()
        garagem = doc.concept.spaces["garagem"]
        self.assertFalse(garagem.daylight)
        self.assertEqual(self.windows(doc, "garagem"), [])
        r = self.ok(doc, "concept.window.place", {"room": "garagem", "side": "W", "t": 0.5})
        self.assertEqual((r.data["index"], r.data["window"]), (0, "garagem#w0"))
        garagem = doc.concept.spaces["garagem"]
        self.assertEqual((garagem.daylight, garagem.window_manual, garagem.window_places), (True, True, [["W", 0.5]]))
        self.assertEqual([w[:2] for w in self.windows(doc, "garagem")], [("garagem#w0", "garagem|W")])
        r = self.ok(doc, "concept.window.place", {"room": "garagem", "side": "S", "t": 0.5})
        self.assertEqual((r.data["index"], [w[:2] for w in self.windows(doc, "garagem")]),
                         (1, [("garagem#w0", "garagem|W"), ("garagem#w1", "garagem|S")]))
        # one that does not fit is not made, and nothing changes: the living room's wall is full
        before = data.to_dict(doc.concept)
        self.no(doc, "concept.window.place", {"room": "sala", "side": "S", "t": 0.5}, "precondition")
        self.assertEqual(data.to_dict(doc.concept), before)

    def test_taken_out(self):
        doc = self.house()
        r = self.ok(doc, "concept.window.remove", {"room": "sala", "index": 0})
        self.assertEqual(r.data["left"], 1)
        sala = doc.concept.spaces["sala"]
        self.assertEqual((sala.window_manual, sala.daylight, sala.window_places), (True, True, [["S", 0.761386]]))
        self.assertEqual(self.windows(doc, "sala"), [("sala#w0", "sala|S", 8.895)])      # (the one left, where it was)
        self.ok(doc, "concept.window.remove", {"room": "sala", "index": 0})
        sala = doc.concept.spaces["sala"]
        self.assertEqual((sala.window_manual, sala.daylight, sala.window_places), (False, False, []))
        self.assertEqual(self.windows(doc, "sala"), [])                          # (the last one: no light asked)
        self.no(doc, "concept.window.remove", {"room": "sala", "index": 0}, "not_found")
        self.no(doc, "concept.window.remove", {"room": "quarto1", "index": 3}, "not_found")

    def test_given_back_to_the_rules(self):
        doc = self.house()
        self.ok(doc, "concept.window.place", {"room": "quarto1", "index": 0, "side": "N", "t": 0.0})
        self.ok(doc, "concept.window.place", {"room": "sala", "index": 1, "side": "S", "t": 1.0})
        r = self.ok(doc, "concept.window.auto", {"uids": ["quarto1", "sala", "quarto2"]})
        self.assertEqual((r.changed, r.undo_steps), (["quarto1", "sala"], 1))
        self.assertEqual(self.windows(doc, "quarto1"), [("quarto1#w0", "quarto1|N", 7.725)])
        self.assertEqual(self.windows(doc, "sala"), [("sala#w0", "sala|S", 7.295), ("sala#w1", "sala|S", 8.895)])
        r = self.ok(doc, "concept.window.auto", {"uids": ["quarto1", "sala"]})
        self.assertEqual((r.changed, r.undo_steps), ([], 0))                     # (nothing to give back: no step)

    def test_what_cannot_be(self):
        doc = self.house()
        before = data.to_dict(doc.concept)
        self.no(doc, "concept.window.place", {"room": "patio", "side": "N", "t": 0.5}, "precondition")   # (outdoors)
        self.no(doc, "concept.window.place", {"room": "nenhum", "side": "N", "t": 0.5}, "not_found")
        self.no(doc, "concept.window.place", {"room": "quarto1"}, "invalid_params")
        self.no(doc, "concept.window.place", {"room": "quarto1", "index": 7, "side": "N", "t": 0.5}, "not_found")
        # a side that is not a wall to the outside (the corridor is on the other side of it)
        self.no(doc, "concept.window.place", {"room": "quarto1", "side": "S", "t": 0.5}, "precondition")
        # a second window where the first leaves no room (a 3 m wall)
        self.no(doc, "concept.window.place", {"room": "quarto1", "side": "N", "t": 0.2}, "precondition")
        self.assertEqual(data.to_dict(doc.concept), before)
        self.ok(doc, "concept.profile.set", {"window": ""})
        self.no(doc, "concept.window.place", {"room": "quarto1", "index": 0, "side": "N", "t": 0.4}, "precondition")
        for key in ("door_no_wall", "window_no_facade", "window_no_type", "window_no_room", "window_too_many",
                    "no_window"):
            self.assertIn("concept.err." + key, _STRINGS)


class DoorCommands(Base):
    def test_the_door_two_rooms_have_is_brought_there(self):
        doc = self.house()
        self.assertEqual(self.door(doc, "r11"), ("circulacao|quarto1", 7.725))
        count = len(doc.concept.relations)
        r = self.ok(doc, "concept.door.place", {"boundary": "circulacao|quarto1", "position": 0.3})
        self.assertEqual((r.data["relation"], r.changed, r.created, r.undo_steps), ("r11", ["r11"], [], 1))
        self.assertEqual(len(doc.concept.relations), count)                      # (the same door: none made)
        rel = doc.concept.relations["r11"]
        self.assertEqual((rel.seg, rel.position), ("circulacao|quarto1", 0.3))
        self.assertEqual(self.door(doc, "r11"), ("circulacao|quarto1", 7.115))   # (6,20 + 0,3 × 3,05)
        doc.undo()
        self.assertEqual(self.door(doc, "r11"), ("circulacao|quarto1", 7.725))

    def test_a_wall_with_none_gets_one(self):
        doc = self.house()
        self.assertIsNone(topology.access_between(doc.concept, "is_comum", "suite"))
        r = self.ok(doc, "concept.door.place", {"boundary": "is_comum|suite", "position": 0.5})
        uid = r.data["relation"]
        self.assertEqual((r.created, r.changed), ([uid], []))
        rel = doc.concept.relations[uid]
        self.assertEqual((sorted((rel.a, rel.b)), rel.kind, rel.access, rel.seg, rel.position),
                         (["is_comum", "suite"], "access", "door", "is_comum|suite", 0.5))
        self.assertEqual(self.door(doc, uid), ("is_comum|suite", 7.575))
        # again in the same wall: that door, moved
        r = self.ok(doc, "concept.door.place", {"boundary": "is_comum|suite", "position": 0.75})
        self.assertEqual((r.data["relation"], r.created), (uid, []))

    def test_a_way_in_from_outside(self):
        doc = self.house()
        r = self.ok(doc, "concept.door.place", {"boundary": "garagem|S", "position": 0.5})
        uid = r.data["relation"]
        rel = doc.concept.relations[uid]
        self.assertEqual((rel.a, rel.b, rel.seg), ("garagem", EXTERIOR, "garagem|S"))
        self.assertEqual(self.door(doc, uid)[0], "garagem|S")                    # (the one chosen, not the longest)
        # dragged to another of its walls to the outside (what the board asks for on the release), and back
        self.ok(doc, "concept.relation.update", {"uid": uid, "seg": "garagem|W", "position": 0.3})
        self.assertEqual(self.door(doc, uid), ("garagem|W", 1.575))
        self.ok(doc, "concept.relation.update", {"uid": uid, "seg": "garagem|S", "position": 0.5})
        self.assertEqual(self.door(doc, uid), ("garagem|S", 2.525))
        # the wall chosen goes away (a room comes to stand against it): the longest one again
        doc.concept.relations[uid].seg = "garagem|X"
        self.assertEqual(self.door(doc, uid)[0], "garagem|W")

    def test_what_cannot_be(self):
        doc = self.house()
        concept = doc.concept
        topo = concept_bim._topo_of(concept)
        open_one = next(s for s in topo.segments if not topology.is_wall(topology.kind_of(concept, s)[0]))
        before = data.to_dict(concept)
        self.no(doc, "concept.door.place", {"boundary": open_one.uid, "position": 0.5}, "precondition")
        self.no(doc, "concept.door.place", {"boundary": "nenhuma|N", "position": 0.5}, "not_found")
        self.no(doc, "concept.door.place", {"position": 0.5}, "invalid_params")
        self.no(doc, "concept.door.place", {"boundary": "garagem|S", "position": 1.5}, "invalid_params")
        self.assertEqual(data.to_dict(doc.concept), before)


class Walls(Base):
    KEYS = ["circulacao|quarto1", "circulacao|quarto2", "quarto1|quarto2"]

    def kinds(self, doc, keys=None):
        return {k: (b.kind, b.wall_type) for k, b in doc.concept.boundaries.items() if keys is None or k in keys}

    def test_several_given_one_type_in_one_step(self):
        doc = self.house()
        self.assertEqual(self.kinds(doc, self.KEYS), {})
        mark = doc.undo_mark()
        r = self.ok(doc, "concept.boundary.set", {"keys": self.KEYS, "kind": "keep", "wall_type": "parede_alv_20"})
        self.assertEqual((r.changed, r.undo_steps, doc.undo_mark()), (self.KEYS, 1, mark + 1))
        self.assertEqual(self.kinds(doc, self.KEYS), {k: ("wall", "parede_alv_20") for k in self.KEYS})
        concept = doc.concept
        topo = concept_bim._topo_of(concept)
        self.assertEqual({topology.kind_of(concept, topo.segment(k)) for k in self.KEYS}, {("wall", "parede_alv_20")})
        # the same again: nothing to do, no step
        r = self.ok(doc, "concept.boundary.set", {"keys": self.KEYS, "kind": "keep", "wall_type": "parede_alv_20"})
        self.assertEqual((r.changed, r.undo_steps), ([], 0))
        doc.undo()
        self.assertEqual(self.kinds(doc, self.KEYS), {})

    def test_each_keeps_the_kind_it_is(self):
        doc = self.house()
        self.ok(doc, "concept.boundary.set", {"key": self.KEYS[0], "kind": "virtual"})
        self.ok(doc, "concept.boundary.set", {"key": self.KEYS[1], "kind": "wall", "locked": True})
        self.ok(doc, "concept.boundary.set", {"keys": self.KEYS, "kind": "keep", "wall_type": "parede_alv_20"})
        self.assertEqual(self.kinds(doc, self.KEYS), {self.KEYS[0]: ("virtual", "parede_alv_20"),
                                                      self.KEYS[1]: ("wall", "parede_alv_20"),
                                                      self.KEYS[2]: ("wall", "parede_alv_20")})
        self.assertTrue(doc.concept.boundaries[self.KEYS[1]].locked)             # (and what else was said of it)
        # back to the profile's type: the rules stay, their type emptied; one never spoken of is left alone
        r = self.ok(doc, "concept.boundary.set", {"keys": self.KEYS + ["quarto1|N"], "kind": "keep", "wall_type": ""})
        self.assertEqual(r.changed, self.KEYS)
        self.assertEqual(self.kinds(doc, self.KEYS + ["quarto1|N"]),
                         {self.KEYS[0]: ("virtual", ""), self.KEYS[1]: ("wall", ""), self.KEYS[2]: ("wall", "")})

    def test_several_of_one_kind_and_taken_back(self):
        doc = self.house()
        r = self.ok(doc, "concept.boundary.set", {"keys": self.KEYS[:2], "key": self.KEYS[2], "kind": "virtual"})
        self.assertEqual(sorted(r.changed), sorted(self.KEYS))                   # (`key` and `keys` together)
        self.assertEqual(set(self.kinds(doc, self.KEYS).values()), {("virtual", "")})
        r = self.ok(doc, "concept.boundary.set", {"keys": self.KEYS + ["quarto1|N"], "kind": "auto"})
        self.assertEqual((sorted(r.changed), r.undo_steps, self.kinds(doc, self.KEYS)), (sorted(self.KEYS), 1, {}))

    def test_what_cannot_be(self):
        doc = self.house()
        self.no(doc, "concept.boundary.set", {"kind": "keep", "wall_type": "parede_alv_20"}, "invalid_params")
        self.no(doc, "concept.boundary.set", {"keys": self.KEYS, "kind": "keep", "wall_type": "nenhuma"}, "not_found")
        # one that is not there: none of them is changed
        self.no(doc, "concept.boundary.set", {"keys": self.KEYS + ["a|b"], "kind": "keep",
                                              "wall_type": "parede_alv_20"}, "not_found")
        self.assertEqual(self.kinds(doc, self.KEYS), {})


# ---------------------------------------------------------------- in the model: the same door, the same window

class Model(Base):
    def generated(self):
        doc = self.house()
        self.ok(doc, "concept.generate")
        return doc

    def guid(self, doc, kind, source):
        return next(k.guid for k in doc.concept.links if k.kind == kind and k.source == source)

    def along(self, doc, guid):
        return [round(v, 3) for v in doc.ifc.filling_place(guid)[1]]

    def test_a_window_moved_is_the_same_window(self):
        doc = self.generated()
        guid = self.guid(doc, "window", "quarto1#w0")
        before = self.along(doc, guid)
        windows_before = len(doc.ifc.file.by_type("IfcWindow"))
        self.ok(doc, "concept.window.place", {"room": "quarto1", "index": 0, "x": 7.25, "y": 10.9})
        r = self.ok(doc, "concept.generate")
        self.assertEqual(r.data["windows"], {"created": 0, "updated": 1, "removed": 0, "kept": 7})
        self.assertEqual(self.guid(doc, "window", "quarto1#w0"), guid)
        self.assertIsNotNone(doc.ifc.by_guid(guid))
        self.assertEqual(len(doc.ifc.file.by_type("IfcWindow")), windows_before)
        after = self.along(doc, guid)
        self.assertNotEqual(after, before)
        self.assertAlmostEqual(max(abs(a - b) for a, b in zip(after, before)), 0.475, places=2)  # (7,725 → 7,25)

    def test_one_more_and_one_less(self):
        doc = self.generated()
        self.ok(doc, "concept.window.place", {"room": "garagem", "side": "W", "t": 0.5})
        r = self.ok(doc, "concept.generate")
        self.assertEqual((r.data["windows"]["created"], r.data["windows"]["removed"]), (1, 0))
        made = self.guid(doc, "window", "garagem#w0")
        self.assertEqual(doc.ifc.by_guid(made).is_a(), "IfcWindow")
        self.ok(doc, "concept.window.remove", {"room": "garagem", "index": 0})
        r = self.ok(doc, "concept.generate")
        self.assertEqual((r.data["windows"]["created"], r.data["windows"]["removed"]), (0, 1))
        self.assertFalse(any(k.source == "garagem#w0" for k in doc.concept.links))

    def test_a_door_moved_is_the_same_door(self):
        doc = self.generated()
        guid = self.guid(doc, "door", "r11")
        before = self.along(doc, guid)
        self.ok(doc, "concept.door.place", {"boundary": "circulacao|quarto1", "position": 0.3})
        r = self.ok(doc, "concept.generate")
        self.assertEqual(r.data["doors"], {"created": 0, "updated": 1, "removed": 0, "kept": 10})
        self.assertEqual(self.guid(doc, "door", "r11"), guid)
        after = self.along(doc, guid)
        self.assertAlmostEqual(max(abs(a - b) for a, b in zip(after, before)), 0.61, places=2)   # (7,725 → 7,115)

    def test_walls_given_a_type_are_the_same_walls(self):
        doc = self.generated()
        walls = {k.source: k.guid for k in doc.concept.links if k.kind == "wall"}
        # (two whole walls: the corridor's, three boundaries long, and the one between the bedrooms)
        keys = ["circulacao|is_comum", "circulacao|quarto1", "circulacao|quarto2", "quarto1|quarto2"]
        self.ok(doc, "concept.boundary.set", {"keys": keys, "kind": "keep", "wall_type": "parede_alv_20"})
        r = self.ok(doc, "concept.generate")
        self.assertEqual((r.data["walls"]["created"], r.data["walls"]["removed"]), (0, 0))
        self.assertEqual(r.data["walls"]["updated"], 2)
        self.assertEqual({k.source: k.guid for k in doc.concept.links if k.kind == "wall"}, walls)


if __name__ == "__main__":
    unittest.main()
