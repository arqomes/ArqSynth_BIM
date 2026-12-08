"""0.662 — The windows the Concept makes: for each indoor room that wants natural light, in its walls to the outside
— how many (the room's own count, else what its floor area asks), of which type, where along the wall (clear of the
corners, of the doors and of each other; the façade preferred first) —, always the same for the same Concept; what
cannot be met is said. In the model they are native windows that know what they came from, made in the same undo
step as the walls, and generated again as the doors are: followed in place, left alone when changed by hand, never
made again in silence when deleted. Nothing here checks a regulation."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

import ifcopenshell.util.element as util  # noqa: E402

from arqbim.core.concept import data, samples, topology, validate, windows  # noqa: E402
from arqbim.core.concept.data import Concept, Relation, Space  # noqa: E402
from arqbim.i18n import _STRINGS  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, commands, concept_bim, concept_commands, concept_doc  # noqa: E402
from arqbim.model.document import Document  # noqa: E402

SIZE = ("w120", 1.20, 1.20, 1.00)       # the window of the rules' tests: its key, width, height, sill
THICK = 0.30                            # every wall of the rules' tests
T3_WINDOWS = {"sala": 2, "suite": 2, "cozinha": 1, "jantar": 1, "quarto1": 1, "quarto2": 1}


def run(doc, command, params=None, **more):
    return commands.run(doc, command, params or {}, **more)


def room(uid, box, **more):
    values = dict(daylight=True)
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


def placed(concept, doors=(), size=SIZE):
    topo = topology.build(validate.boxes_of(concept), concept.profile.snap * 2.0)
    return windows.place(concept, topo, (lambda _space: size), (lambda _key: THICK), doors)


def middles(found, uid=None):
    return [(w.seg, round(w.centre, 3)) for w in found if uid is None or w.room == uid]


# ---------------------------------------------------------------- the rules, without a model

class Rules(unittest.TestCase):
    def test_a_room_that_wants_light_gets_windows_for_its_area(self):
        # 5 × 4 m between axes: 4,7 × 3,7 clear = 17,39 m²; 10 % of it is more than one 1,44 m² window
        found, issues = placed(plan(room("a", (0.0, 0.0, 5.0, 4.0))))
        self.assertEqual(issues, [])
        self.assertEqual(middles(found), [("a|N", 1.525), ("a|N", 3.475)])       # (spread evenly, the same both ends)
        self.assertEqual([(w.source, w.index, w.key, w.width, w.facing) for w in found],
                         [("a#w0", 0, "w120", 1.2, "N"), ("a#w1", 1, "w120", 1.2, "N")])
        self.assertEqual(found[0].at(), (1.525, 4.0))                            # (on the wall's axis)
        self.assertEqual([tuple(round(v, 6) for v in p) for p in found[0].ends()], [(0.925, 4.0), (2.125, 4.0)])

    def test_no_light_asked_no_window(self):
        for change in ({"daylight": False}, {"exterior": True}):
            found, issues = placed(plan(room("a", (0.0, 0.0, 5.0, 4.0), **change)))
            self.assertEqual((found, issues), ([], []))

    def test_the_profile_turns_them_off_and_a_room_has_its_own_type(self):
        concept = plan(room("a", (0.0, 0.0, 5.0, 4.0)), room("b", (5.0, 0.0, 10.0, 4.0), window="outra"), window="")
        found, issues = placed(concept)
        self.assertEqual(({w.room for w in found}, issues), ({"b"}, []))
        self.assertEqual((windows.type_key(concept, concept.spaces["a"]), windows.type_key(concept, concept.spaces["b"])),
                         ("", "outra"))
        self.assertFalse(windows.wants(concept, concept.spaces["a"]))

    def test_how_many(self):
        box = (0.0, 0.0, 5.0, 4.0)
        self.assertEqual(len(placed(plan(room("a", box, window_count=1)))[0]), 1)
        self.assertEqual(middles(placed(plan(room("a", box, window_count=1)))[0]), [("a|N", 2.5)])   # (in the middle)
        self.assertEqual(len(placed(plan(room("a", box), window_ratio=0.0))[0]), 1)      # (no fraction: one a room)
        self.assertEqual(len(placed(plan(room("a", box), window_ratio=0.20))[0]), 3)
        # met as an area wanted is, within the tolerance: 14,5 m² at 10 % is one 1,44 m² window, not two
        concept = plan(room("a", (0.0, 0.0, 4.3, 3.925)))
        topo = topology.build(validate.boxes_of(concept))
        area = windows.floor_area(concept, topo, concept.spaces["a"], lambda _key: THICK)
        self.assertAlmostEqual(area, 14.5, places=2)
        self.assertEqual(windows.count_wanted(concept, concept.spaces["a"], area, 1.2, 1.2), 1)
        concept.profile.area_tolerance = 0.0
        self.assertEqual(windows.count_wanted(concept, concept.spaces["a"], area, 1.2, 1.2), 2)

    def test_where_they_look(self):
        box = (0.0, 0.0, 4.0, 4.0)                                       # (square: every façade as long)
        self.assertEqual({w.facing for w in placed(plan(room("a", box, window_count=1)))[0]}, {"E"})  # (by its key)
        for wind, seg in (("N", "a|N"), ("S", "a|S"), ("E", "a|E"), ("W", "a|W"), ("SE", "a|E"), ("NW", "a|N")):
            found, _issues = placed(plan(room("a", box, window_count=1, orientation=wind)))
            self.assertEqual([w.seg for w in found], [seg], wind)
        found, _issues = placed(plan(room("a", box, window_count=1), window_orientation="S"))
        self.assertEqual([(w.seg, w.facing) for w in found], [("a|S", "S")])     # (the profile's, when the room says none)
        found, _issues = placed(plan(room("a", box, window_count=1, orientation="W"), window_orientation="S"))
        self.assertEqual([w.seg for w in found], ["a|W"])                        # (the room's own first)
        concept = plan(room("a", box, window_count=1, orientation="N"))
        concept.site.north = 0.0                                         # north to the right of the board
        found, _issues = placed(concept)
        self.assertEqual([(w.seg, w.facing) for w in found], [("a|E", "N")])
        self.assertEqual((windows.turn("N", "S"), windows.turn("N", "NW"), windows.turn("E", "E")), (4, 1, 0))

    def test_the_longest_free_stretch_first_and_the_rest_in_the_next(self):
        # 6 × 3: the long sides first; five asked, three fit in one long side, the other two go to the other
        found, issues = placed(plan(room("a", (0.0, 0.0, 6.0, 3.0), window_count=5)))
        self.assertEqual(issues, [])
        self.assertEqual([w.seg for w in found], ["a|N"] * 3 + ["a|S"] * 2)
        self.assertEqual([w.index for w in found], [0, 1, 2, 3, 4])

    def test_clear_of_corners_doors_and_each_other(self):
        concept = plan(room("a", (0.0, 0.0, 9.0, 3.0), window_count=4, orientation="S"))
        found, issues = placed(concept, doors=[("a|S", 4.5, 0.9)])
        self.assertEqual(issues, [])
        spans = sorted((w.centre - 0.6, w.centre + 0.6) for w in found if w.seg == "a|S")
        self.assertEqual(len(spans), 4)
        margin = concept.profile.window_corner + THICK / 2.0
        self.assertGreaterEqual(spans[0][0], 0.0 + margin - 1e-6)
        self.assertLessEqual(spans[-1][1], 9.0 - margin + 1e-6)
        for (_a, hi), (lo, _b) in zip(spans, spans[1:]):
            self.assertGreaterEqual(lo - hi, concept.profile.window_gap - 1e-6)
        for lo, hi in spans:                                             # (the door: 4,05 … 4,95, and its gap)
            self.assertTrue(hi <= 4.05 - concept.profile.window_gap + 1e-6 or lo >= 4.95 + concept.profile.window_gap - 1e-6)
        # the two sides of the door are the same: the windows stand the same way either side of it
        self.assertEqual([round(lo + hi - 9.0, 3) for lo, hi in spans],
                         [-round(lo + hi - 9.0, 3) for lo, hi in reversed(spans)])

    def test_never_nearer_than_the_gap(self):
        # 3,9 m free for three 1,2 m windows: spread evenly they would be 10 cm apart — they stand 40 cm apart
        found, issues = placed(plan(room("a", (0.0, 0.0, 5.5, 4.5), window_count=3, orientation="N")))
        mine = sorted(w.centre for w in found if w.seg == "a|N")
        self.assertEqual((len(mine), issues), (3, []))
        self.assertEqual([round(b - a, 3) for a, b in zip(mine, mine[1:])], [1.6, 1.6])
        self.assertAlmostEqual(mine[1], 2.75, places=3)

    def test_what_cannot_be_met_is_said(self):
        def said(concept, **more):
            found, issues = placed(concept, **more)
            return len(found), [(i.code, i.severity, i.spaces, i.expected, i.found) for i in issues]

        # no wall long enough: 1,8 m sides leave 0,7 m free
        self.assertEqual(said(plan(room("a", (0.0, 0.0, 1.8, 1.8)))),
                         (0, [("window_no_room", "warning", ["a"], 1.2, 0.7)]))
        # fewer than its area asks: a note; fewer than the architect asked: a warning
        count, issues = said(plan(room("a", (0.0, 0.0, 3.0, 3.0)), window_ratio=1.0))
        self.assertEqual((count, [i[:3] for i in issues]), (4, [("window_fewer", "info", ["a"])]))
        count, issues = said(plan(room("a", (0.0, 0.0, 3.0, 3.0), window_count=6)))
        self.assertEqual((count, issues), (4, [("window_fewer", "warning", ["a"], 6, 4)]))
        # a room in the middle of the others: no wall to the outside
        inner = plan(room("a", (0.0, 0.0, 9.0, 3.0), daylight=False), room("b", (0.0, 3.0, 3.0, 6.0), daylight=False),
                     room("m", (3.0, 3.0, 6.0, 6.0)), room("c", (6.0, 3.0, 9.0, 6.0), daylight=False),
                     room("d", (0.0, 6.0, 9.0, 9.0), daylight=False))
        self.assertEqual(said(inner), (0, [("window_no_facade", "warning", ["m"], None, None)]))
        inner.spaces["m"].facade = True                                  # (said already by the façade it asks for)
        self.assertEqual(said(inner), (0, []))
        # a type taller than the wall
        low = plan(room("a", (0.0, 0.0, 5.0, 4.0)), wall_height=2.10)
        self.assertEqual(said(low), (0, [("window_too_tall", "warning", ["a"], 2.05, 2.2)]))
        # a type the project does not have: nothing placed, and nothing said here (who asks says it)
        self.assertEqual(said(plan(room("a", (0.0, 0.0, 5.0, 4.0))), size=None), (0, []))

    def test_a_wall_to_an_outdoor_space_is_a_facade_and_an_open_boundary_is_not(self):
        concept = plan(room("a", (0.0, 0.0, 4.0, 4.0), daylight=False), room("m", (4.0, 0.0, 8.0, 4.0), window_count=1,
                                                                             orientation="E"),
                       room("patio", (8.0, 0.0, 11.0, 4.0), exterior=True, daylight=False))
        found, issues = placed(concept)
        self.assertEqual(([(w.seg, w.facing) for w in found], issues), ([("m|patio", "E")], []))
        concept.boundaries["m|patio"] = data.BoundaryRule(kind="virtual")       # open to the patio: no wall there
        found, _issues = placed(concept)
        self.assertEqual([w.seg for w in found], ["m|N"])

    def test_the_same_whatever_the_order(self):
        rooms = [room("a", (0.0, 0.0, 5.0, 4.0)), room("b", (5.0, 0.0, 9.0, 4.0)), room("c", (0.0, 4.0, 9.0, 8.0))]
        first, _issues = placed(plan(*rooms))
        second, _issues = placed(plan(*reversed(rooms)))
        self.assertEqual(sorted(middles(first)), sorted(middles(second)))
        self.assertEqual({w.source: (w.seg, w.centre) for w in first}, {w.source: (w.seg, w.centre) for w in second})
        again, _issues = placed(plan(*rooms))
        self.assertEqual(middles(first), middles(again))

    def test_share(self):
        concept = plan(room("a", (0.0, 0.0, 5.0, 4.0)))
        topo = topology.build(validate.boxes_of(concept))
        found, _issues = windows.place(concept, topo, lambda _s: SIZE, lambda _k: THICK)
        count, opening, part = windows.share(concept, topo, concept.spaces["a"], found, lambda _s: SIZE, lambda _k: THICK)
        self.assertEqual((count, round(opening, 2), round(part, 4)), (2, 2.88, round(2.88 / 17.39, 4)))
        self.assertEqual(windows.share(concept, topo, concept.spaces["a"], [], lambda _s: SIZE), (0, 0.0, 0.0))

    def test_kept_in_the_file_and_read_safely(self):
        concept = plan(room("a", (0.0, 0.0, 5.0, 4.0), window="janela_60", window_count=2, orientation="SE"),
                       window="janela_150", window_ratio=0.15, window_corner=0.5, window_gap=0.6,
                       window_orientation="S")
        again = data.from_dict(data.to_dict(concept))
        self.assertEqual(data.to_dict(again), data.to_dict(concept))
        space, profile = again.spaces["a"], again.profile
        self.assertEqual((space.window, space.window_count, space.orientation), ("janela_60", 2, "SE"))
        self.assertEqual((profile.window, profile.window_ratio, profile.window_corner, profile.window_gap,
                          profile.window_orientation), ("janela_150", 0.15, 0.5, 0.6, "S"))
        kept = data.to_dict(concept)
        kept["profile"].update(window_ratio=7, window_corner=-1, window_gap=-2, window_orientation="acima")
        kept["spaces"][0].update(window_count=-3, orientation="para lá")
        odd = data.from_dict(kept)
        self.assertEqual((odd.profile.window_ratio, odd.profile.window_corner, odd.profile.window_gap,
                          odd.profile.window_orientation), (1.0, 0.0, 0.0, ""))
        self.assertEqual((odd.spaces["a"].window_count, odd.spaces["a"].orientation), (0, ""))
        old = data.to_dict(concept)                                      # a file of before the windows: the usual
        for key in ("window", "window_ratio", "window_corner", "window_gap", "window_orientation"):
            del old["profile"][key]
        self.assertEqual(data.from_dict(old).profile.window, "janela_120")
        self.assertIn("window", data.LINK_KINDS)


# ---------------------------------------------------------------- the reference house, in a model

def fresh(sketch=False):
    doc = Document()
    assert run(doc, "concept.sample.load", {"sketch": sketch}).ok
    if sketch:
        assert run(doc, "concept.regularise").ok
    result = run(doc, "concept.generate")
    assert result.ok, result.message
    return doc


def links(doc, uid=None):
    return [k for k in doc.concept.links if k.kind == "window" and (uid is None or k.source.startswith(uid + "#"))]


def count(doc):
    return len(doc.ifc.file.by_type("IfcWindow"))


def states(doc):
    return {k.source: (state, sorted(what)) for k, state, what in concept_bim.states(doc)
            if k.kind == "window" and state != "associative"}


def codes(result, start="window_"):
    return [(i["code"], i.get("spaces")) for i in result.data["issues"] if i["code"].startswith(start)]


def middle(doc, guid):
    return [round(v, 3) for v in doc.ifc.filling_place(guid)[1]]


def type_of(doc, guid):
    return util.get_type(doc.ifc.by_guid(guid)).Name


class Base(unittest.TestCase):
    def ok(self, doc, command, params=None, **more):
        result = run(doc, command, params, **more)
        self.assertTrue(result.ok, "{}: {} {}".format(command, result.error, result.message))
        return result


class House(Base):
    @classmethod
    def setUpClass(cls):
        cls.doc = Document()
        assert run(cls.doc, "concept.sample.load", {"sketch": False}).ok
        cls.planned, cls.said = concept_bim.windows_of(cls.doc.concept)
        cls.before = cls.doc.undo_mark()
        cls.result = run(cls.doc, "concept.generate")
        assert cls.result.ok, cls.result.message

    def test_planned(self):
        per_room = {}
        for w in self.planned:
            per_room[w.room] = per_room.get(w.room, 0) + 1
        self.assertEqual(per_room, T3_WINDOWS)
        self.assertEqual(self.said, [])                                  # (every room that wants light has its own)
        self.assertEqual({w.room: w.facing for w in self.planned},
                         {"sala": "S", "jantar": "S", "cozinha": "S", "quarto1": "N", "quarto2": "N", "suite": "W"})
        self.assertEqual({w.key for w in self.planned}, {"janela_120"})

    def test_made_in_the_same_step_each_knowing_where_it_came_from(self):
        doc, result = self.doc, self.result
        self.assertEqual(count(doc), 8)
        self.assertEqual(result.data["windows"], {"created": 8, "updated": 0, "removed": 0, "kept": 0})
        self.assertEqual(result.data["refused"], [])
        self.assertEqual(doc.undo_mark(), self.before + 1)               # (with the walls, in one step)
        self.assertEqual(sorted(k.source for k in links(doc)), sorted(w.source for w in self.planned))
        for link in links(doc):
            window = doc.ifc.by_guid(link.guid)
            self.assertTrue(window.is_a("IfcWindow"))
            origin = util.get_psets(window)[concept_bim.PSET]
            self.assertEqual((origin["Origem"], origin["Regra"], origin["Revisao"]), (link.source, concept_bim.RULE, 1))
            self.assertEqual((link.state, link.rule, link.revision), ("associative", concept_bim.RULE, 1))
            self.assertEqual(link.base["key"], "janela_120")
            self.assertEqual(link.base["type"], catalog.OPENING_BY_KEY["janela_120"].name_pt)
            self.assertEqual(link.base["rooms"], link.source.split("#")[0])
            self.assertEqual([round(v, 3) for v in link.base["at"]], [round(v, 3) for v in link.base["at_w"]])
        self.assertEqual(states(doc), {})

    def test_each_in_an_outside_wall_of_its_room_where_planned(self):
        doc = self.doc
        walls = {k.guid: k for k in doc.concept.links if k.kind == "wall"}
        for w in self.planned:
            link = next(k for k in links(doc) if k.source == w.source)
            state = doc.ifc.filling_state(link.guid)
            wall = walls[state["wall"]]
            self.assertIn(w.seg, wall.source.split("+"))                 # (the wall of the boundary it was planned in)
            self.assertEqual(wall.base["key"], doc.concept.profile.exterior_wall)
            self.assertEqual((round(state["width"], 3), round(state["height"], 3), round(state["sill"], 3)),
                             (1.2, 1.2, 1.0))
            at = doc.concept.frame.to_plan(w.at())
            self.assertEqual(middle(doc, link.guid), [round(at[0], 3), round(at[1], 3)])
            self.assertIs(util.get_psets(doc.ifc.by_guid(link.guid))["Pset_WindowCommon"]["IsExternal"], True)

    def test_their_outer_side_to_the_outside(self):
        doc = self.doc
        import numpy as np
        for link in links(doc):
            state = doc.ifc.filling_state(link.guid)
            frame, box = state["frame"], doc.concept.spaces[link.source.split("#")[0]].box()
            inside = doc.concept.frame.to_plan(((box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0))
            y = frame.to_local(np.array((inside[0], inside[1], frame.z0)))[1]
            self.assertEqual(state["side"], -1 if y > (frame.y0 + frame.y1) / 2.0 else 1, link.source)
        # …which is where the program itself turns a window to: none of them is turned by it
        self.assertEqual(doc.ifc.orient_windows([k.guid for k in links(doc)]), [])

    def test_clear_of_the_doors_and_of_each_other_in_the_model(self):
        doc = self.doc
        gap = doc.concept.profile.window_gap
        for wall in [k for k in doc.concept.links if k.kind == "wall"]:
            spans = []
            for guid in concept_bim._hosted(doc.ifc, wall.guid):
                state = doc.ifc.filling_state(guid)
                spans.append((state["s"], state["s"] + state["width"], doc.ifc.by_guid(guid).is_a("IfcWindow")))
            spans.sort()
            for (_a, hi, first), (lo, _b, second) in zip(spans, spans[1:]):
                if first or second:
                    self.assertGreaterEqual(lo - hi, gap - 1e-3, wall.source)

    def test_said_in_words(self):
        for code in ("window_no_facade", "window_no_room", "window_fewer", "window_too_tall"):
            self.assertIn("concept.issue." + code, _STRINGS)
            issue = validate.Issue(code, validate.WARNING, "function", ["sala"], expected=2, found=1, unit="m",
                                   note="janela_120")
            for text in _STRINGS["concept.issue." + code]:
                self.assertTrue(text)
            words = concept_commands.issue_text(issue, self.doc.concept)
            self.assertIn("Sala de estar", words)
            self.assertNotIn("{", words)
            if code == "window_fewer":                                   # (how many: whole numbers, not «1,00»)
                self.assertIn("1 janela(s) das 2 pretendidas", words)
        self.assertIn("concept.kind.window", _STRINGS)
        for wind in data.COMPASS:
            self.assertIn("concept.compass." + wind, _STRINGS)
        # nowhere are they said to prove anything: the note that goes with them says so
        self.assertIn("não comprovam", _STRINGS["concept.ui.window_note"][0])


class Again(Base):
    def test_undo_and_redo(self):
        doc = Document()
        self.ok(doc, "concept.sample.load", {"sketch": False})
        self.ok(doc, "concept.generate")
        made = sorted(k.guid for k in links(doc))
        doc.undo()
        self.assertEqual((count(doc), links(doc)), (0, []))
        doc.redo()
        self.assertEqual((count(doc), sorted(k.guid for k in links(doc))), (8, made))
        self.assertEqual(states(doc), {})

    def test_generating_again_changes_nothing(self):
        doc = fresh()
        made = {k.source: k.guid for k in links(doc)}
        result = self.ok(doc, "concept.generate")
        self.assertEqual((result.undo_steps, result.data["windows"]["kept"]), (0, 8))
        self.assertEqual({k.source: k.guid for k in links(doc)}, made)

    def test_the_same_in_two_projects(self):
        first, second = fresh(sketch=True), fresh(sketch=True)
        self.assertEqual(sorted((k.source, k.base["at_w"], k.base["key"]) for k in links(first)),
                         sorted((k.source, k.base["at_w"], k.base["key"]) for k in links(second)))
        self.assertEqual(count(first), 8)

    def test_a_room_made_wider_its_window_follows_in_place(self):
        doc = fresh()
        was = {k.source: (k.guid, middle(doc, k.guid)) for k in links(doc)}
        a, b = doc.concept.spaces["quarto1"].rect, doc.concept.spaces["quarto2"].rect
        self.ok(doc, "concept.space.resize", {"uid": "quarto1", "box": [a[0], a[1], 9.85, a[3]]})
        self.ok(doc, "concept.space.resize", {"uid": "quarto2", "box": [9.85, b[1], b[2], b[3]]})
        preview = run(doc, "concept.generate", preview=True)
        self.assertEqual(preview.data["will"]["windows"], {"update": 2})
        result = self.ok(doc, "concept.generate")
        self.assertEqual((result.data["windows"]["updated"], result.data["windows"]["kept"], result.undo_steps),
                         (2, 6, 1))
        now = {k.source: (k.guid, middle(doc, k.guid)) for k in links(doc)}
        self.assertEqual({s: g for s, (g, _m) in now.items()}, {s: g for s, (g, _m) in was.items()})   # (the same)
        planned = {w.source: doc.concept.frame.to_plan(w.at()) for w in concept_bim.windows_of(doc.concept)[0]}
        for source in ("quarto1#w0", "quarto2#w0"):
            self.assertNotEqual(now[source][1], was[source][1])
            self.assertEqual(now[source][1], [round(v, 3) for v in planned[source]])
        self.assertEqual([s for s in now if now[s] != was[s]], ["quarto1#w0", "quarto2#w0"])
        self.assertEqual(states(doc), {})
        self.assertEqual(self.ok(doc, "concept.generate").undo_steps, 0)

    def test_moved_by_hand_it_stays_and_a_conflict_is_said(self):
        doc = fresh()
        link = links(doc, "quarto1")[0]
        bim.move_filling(doc, link.guid, s=doc.ifc.filling_state(link.guid)["s"] + 0.4)
        moved = middle(doc, link.guid)
        self.assertEqual(states(doc), {"quarto1#w0": ("manual", ["geometry"])})
        result = self.ok(doc, "concept.generate")
        self.assertEqual((result.undo_steps, middle(doc, link.guid)), (0, moved))        # (left as the architect put it)
        a, b = doc.concept.spaces["quarto1"].rect, doc.concept.spaces["quarto2"].rect
        self.ok(doc, "concept.space.resize", {"uid": "quarto1", "box": [a[0], a[1], 9.85, a[3]]})
        self.ok(doc, "concept.space.resize", {"uid": "quarto2", "box": [9.85, b[1], b[2], b[3]]})
        result = self.ok(doc, "concept.generate")
        conflicts = [i for i in result.data["issues"] if i["code"] == "bim_conflict" and i["found"] == "window"]
        self.assertEqual([(i["element"], i["spaces"], i["note"]) for i in conflicts],
                         [(link.guid, ["quarto1"], "geometry")])
        self.assertEqual(middle(doc, link.guid), moved)
        self.assertIn("janela", concept_commands.issue_text(validate.Issue(
            "bim_conflict", validate.WARNING, "bim", ["quarto1"], element=link.guid, found="window", note="geometry"),
            doc.concept))
        # «Associar»: as it is now is what it was generated as — it follows the Concept again
        self.ok(doc, "concept.link.state", {"guids": [link.guid], "state": "associative"})
        self.assertEqual(states(doc), {})
        # reading the model back does not move the Concept for a window: it is said and left
        bim.move_filling(doc, link.guid, s=doc.ifc.filling_state(link.guid)["s"] - 0.2)
        left = self.ok(doc, "concept.adopt").data["left"]
        self.assertIn([link.guid, "window"], left)
        self.assertEqual(states(doc), {"quarto1#w0": ("manual", ["geometry"])})

    def test_deleted_by_hand_it_is_not_made_again_in_silence(self):
        doc = fresh()
        link = links(doc, "jantar")[0]
        bim.delete(doc, [link.guid])
        issues = self.ok(doc, "concept.validate").data["issues"]
        deleted = [i for i in issues if i["code"] == "bim_deleted"]
        self.assertEqual([(i["spaces"], i["element"], i["severity"]) for i in deleted],
                         [(["jantar"], link.guid, "warning")])
        self.assertIn("janela", deleted[0]["text"])
        result = self.ok(doc, "concept.generate")
        self.assertEqual((result.undo_steps, count(doc)), (0, 7))
        self.ok(doc, "concept.link.forget", {"guids": [link.guid]})      # the architect's word: make it again
        result = self.ok(doc, "concept.generate")
        self.assertEqual((result.data["windows"]["created"], count(doc)), (1, 8))
        self.assertNotEqual(links(doc, "jantar")[0].guid, link.guid)

    def test_no_more_light_asked_its_windows_go_but_not_one_changed_by_hand(self):
        doc = fresh()
        first, second = sorted(links(doc, "suite"), key=lambda k: k.source)
        bim.move_filling(doc, second.guid, s=doc.ifc.filling_state(second.guid)["s"] + 0.2)
        self.ok(doc, "concept.space.update", {"uid": "suite", "daylight": False})
        preview = run(doc, "concept.generate", preview=True)
        self.assertEqual(preview.data["will"]["windows"], {"remove": 1})
        result = self.ok(doc, "concept.generate")
        self.assertIn(first.guid, result.removed)
        self.assertIsNone(doc.ifc.by_guid(first.guid))
        self.assertIsNotNone(doc.ifc.by_guid(second.guid))               # (the one moved by hand is the architect's)
        orphan = [i for i in result.data["issues"] if i["code"] == "bim_orphan"]
        self.assertEqual([(i["element"], i["found"], i["spaces"]) for i in orphan], [(second.guid, "window", ["suite"])])
        self.assertEqual(count(doc), 7)
        self.ok(doc, "concept.space.update", {"uid": "suite", "daylight": True})         # asked again: both again
        result = self.ok(doc, "concept.generate")
        self.assertEqual((result.data["windows"]["created"], count(doc)), (1, 8))
        self.assertEqual(links(doc, "suite")[-1].guid if links(doc, "suite")[-1].source == "suite#w1"
                         else links(doc, "suite")[0].guid, second.guid)

    def test_how_many_changed(self):
        doc = fresh()
        was = {k.source: k.guid for k in links(doc, "sala")}
        self.ok(doc, "concept.space.update", {"uid": "sala", "window_count": 1})
        result = self.ok(doc, "concept.generate")
        self.assertEqual((result.data["windows"]["updated"], result.data["windows"]["removed"]), (1, 1))
        self.assertEqual({k.source: k.guid for k in links(doc, "sala")}, {"sala#w0": was["sala#w0"]})
        self.ok(doc, "concept.space.update", {"uid": "sala", "window_count": 3})         # more than fit: said
        issues = self.ok(doc, "concept.validate").data["issues"]
        fewer = [i for i in issues if i["code"] == "window_fewer"]
        self.assertEqual([(i["spaces"], i["severity"], i["expected"], i["found"]) for i in fewer],
                         [(["sala"], "warning", 3, 2)])
        result = self.ok(doc, "concept.generate")
        self.assertEqual((len(links(doc, "sala")), count(doc)), (2, 8))
        self.assertEqual(links(doc, "sala")[0].guid if links(doc, "sala")[0].source == "sala#w0"
                         else links(doc, "sala")[1].guid, was["sala#w0"])

    def test_the_type_changed_in_place_its_sill_with_it(self):
        doc = fresh()
        made = {k.source: k.guid for k in links(doc)}
        was = {s: middle(doc, g) for s, g in made.items()}
        self.ok(doc, "concept.profile.set", {"window": "janela_60", "window_ratio": 0.0})
        result = self.ok(doc, "concept.generate")
        self.assertEqual(result.data["refused"], [])
        small = catalog.OPENING_BY_KEY["janela_60"]
        self.assertEqual(len(links(doc)), 6)                             # (no fraction asked: one window a room)
        for link in links(doc):
            self.assertEqual(link.guid, made[link.source])               # (the same windows, not others)
            state = doc.ifc.filling_state(link.guid)
            self.assertEqual((round(state["width"], 3), round(state["height"], 3), round(state["sill"], 3)),
                             (small.width, small.height, small.sill))
            self.assertEqual(type_of(doc, link.guid), small.name_pt)
        planned = {w.source: doc.concept.frame.to_plan(w.at()) for w in concept_bim.windows_of(doc.concept)[0]}
        for link in links(doc):                                          # (each in the middle of where it goes)
            self.assertEqual(middle(doc, link.guid), [round(v, 3) for v in planned[link.source]])
        self.assertEqual(states(doc), {})
        # one room with a larger type of its own: wider and lower than the small one, in place
        self.ok(doc, "concept.space.update", {"uid": "cozinha", "window": "janela_150"})
        result = self.ok(doc, "concept.generate")
        self.assertEqual((result.data["refused"], result.data["windows"]["updated"]), ([], 1))
        link = links(doc, "cozinha")[0]
        state = doc.ifc.filling_state(link.guid)
        self.assertEqual((link.guid, round(state["width"], 3), round(state["sill"], 3)), (made["cozinha#w0"], 1.5, 1.0))
        self.assertEqual(middle(doc, link.guid), was["cozinha#w0"])
        self.assertEqual(states(doc), {})
        self.assertEqual(self.ok(doc, "concept.generate").undo_steps, 0)

    def test_the_type_changed_by_hand_stays(self):
        doc = fresh()
        link = links(doc, "quarto2")[0]
        bim.set_type(doc, link.guid, catalog.OPENING_BY_KEY["janela_oscilo_100"])
        # (a narrower type keeps its left edge: its middle is no longer where it was generated either)
        self.assertEqual(states(doc), {"quarto2#w0": ("manual", ["geometry", "type"])})
        self.ok(doc, "concept.generate")
        self.assertEqual(type_of(doc, link.guid), catalog.OPENING_BY_KEY["janela_oscilo_100"].name_pt)
        self.ok(doc, "concept.profile.set", {"window": "janela_150"})
        result = self.ok(doc, "concept.generate")
        conflicts = [i for i in result.data["issues"] if i["code"] == "bim_conflict" and i["element"] == link.guid]
        self.assertEqual([i["note"] for i in conflicts], ["type"])
        self.assertEqual(type_of(doc, link.guid), catalog.OPENING_BY_KEY["janela_oscilo_100"].name_pt)

    def test_turned_off_in_the_profile(self):
        doc = fresh()
        self.ok(doc, "concept.profile.set", {"window": ""})
        self.assertEqual(concept_bim.windows_of(doc.concept), ([], []))
        preview = run(doc, "concept.generate", preview=True)
        self.assertEqual(preview.data["will"], {"windows": {"remove": 8}})
        result = self.ok(doc, "concept.generate")
        self.assertEqual((count(doc), links(doc), result.undo_steps), (0, [], 1))
        doc.undo()
        self.assertEqual(count(doc), 8)

    def test_locked_and_independent_are_not_touched(self):
        doc = fresh()
        locked, free = links(doc, "quarto1")[0], links(doc, "quarto2")[0]
        self.ok(doc, "concept.link.state", {"guids": [locked.guid], "state": "locked"})
        self.ok(doc, "concept.link.state", {"guids": [free.guid], "state": "independent"})
        was = (middle(doc, locked.guid), middle(doc, free.guid))
        a, b = doc.concept.spaces["quarto1"].rect, doc.concept.spaces["quarto2"].rect
        self.ok(doc, "concept.space.resize", {"uid": "quarto1", "box": [a[0], a[1], 9.85, a[3]]})
        self.ok(doc, "concept.space.resize", {"uid": "quarto2", "box": [9.85, b[1], b[2], b[3]]})
        self.ok(doc, "concept.space.update", {"uids": ["quarto1", "quarto2"], "daylight": False})
        result = self.ok(doc, "concept.generate")
        self.assertNotIn("windows", {k for k in concept_bim.KINDS if result.data[k]["removed"]})
        self.assertEqual((middle(doc, locked.guid), middle(doc, free.guid)), was)
        self.assertEqual(count(doc), 8)

    def test_only_some_rooms(self):
        doc = Document()
        self.ok(doc, "concept.sample.load", {"sketch": False})
        self.ok(doc, "concept.profile.set", {"window": ""})
        self.ok(doc, "concept.generate")
        self.ok(doc, "concept.profile.set", {"window": "janela_120"})
        result = self.ok(doc, "concept.generate", {"only": ["suite"]})
        self.assertEqual((result.data["windows"]["created"], sorted(k.source for k in links(doc))),
                         (2, ["suite#w0", "suite#w1"]))
        result = self.ok(doc, "concept.generate")
        self.assertEqual((result.data["windows"]["created"], result.data["windows"]["kept"], count(doc)), (6, 2, 8))

    def test_a_room_taken_away_takes_its_windows(self):
        doc = fresh()
        mine = [k.guid for k in links(doc, "quarto2")]
        self.ok(doc, "concept.space.delete", {"uids": ["quarto2"]})
        result = self.ok(doc, "concept.generate")
        for guid in mine:
            self.assertIn(guid, result.removed)
        self.assertEqual([i for i in result.data["issues"] if i["code"] == "bim_orphan"], [])
        self.assertEqual(links(doc, "quarto2"), [])
        self.assertEqual(states(doc), {})

    def test_what_the_architect_put_in_the_wall_is_kept_clear_of(self):
        doc = Document()
        self.ok(doc, "concept.sample.load", {"sketch": False})
        self.ok(doc, "concept.profile.set", {"window": ""})
        self.ok(doc, "concept.generate")
        self.ok(doc, "concept.profile.set", {"window": "janela_120"})
        planned = next(w for w in concept_bim.windows_of(doc.concept)[0] if w.source == "cozinha#w0")
        wall = next(k for k in doc.concept.links if k.kind == "wall" and planned.seg in k.source.split("+"))
        frame = bim.wall_frame(doc, wall.guid)
        import numpy as np
        at = doc.concept.frame.to_plan(planned.at())
        s = float(frame.to_local(np.array((at[0], at[1], frame.z0)))[0]) - 0.2
        own = bim.add_opening(doc, wall.guid, catalog.OPENING_BY_KEY["janela_oscilo_100"], frame, s, -1)
        result = self.ok(doc, "concept.generate")
        self.assertEqual(result.data["refused"], [["window", "cozinha#w0", "occupied"]])
        self.assertEqual((result.data["windows"]["created"], count(doc)), (7, 8))        # (the architect's and seven)
        self.assertIsNotNone(doc.ifc.by_guid(own))
        self.assertEqual(links(doc, "cozinha"), [])


class Commands(Base):
    def refused(self, doc, command, params, error):
        before = data.to_dict(doc.concept)
        result = run(doc, command, params)
        self.assertFalse(result.ok, command)
        self.assertEqual(result.error, error, result.message)
        self.assertTrue(result.message)
        self.assertEqual(data.to_dict(doc.concept), before)
        return result

    def test_the_profile_and_the_room_through_their_commands(self):
        doc = Document()
        self.ok(doc, "concept.sample.load", {"sketch": False})
        self.ok(doc, "concept.profile.set", {"window": "janela_150", "window_ratio": 0.12, "window_corner": 0.5,
                                             "window_gap": 0.5, "window_orientation": "S"})
        profile = doc.concept.profile
        self.assertEqual((profile.window, profile.window_ratio, profile.window_corner, profile.window_gap,
                          profile.window_orientation), ("janela_150", 0.12, 0.5, 0.5, "S"))
        self.ok(doc, "concept.space.update", {"uid": "sala", "window": "janela_120", "window_count": 2,
                                              "orientation": "S"})
        space = doc.concept.spaces["sala"]
        self.assertEqual((space.window, space.window_count, space.orientation), ("janela_120", 2, "S"))
        doc.undo()
        self.assertEqual(doc.concept.spaces["sala"].window, "")
        self.refused(doc, "concept.profile.set", {"window": "nao_ha"}, "not_found")
        self.refused(doc, "concept.profile.set", {"window": "porta_80"}, "not_found")        # (a door is no window)
        self.refused(doc, "concept.space.update", {"uid": "sala", "window": "porta_80"}, "not_found")
        self.refused(doc, "concept.profile.set", {"window_ratio": 1.5}, "invalid_params")
        self.refused(doc, "concept.profile.set", {"window_orientation": "acima"}, "invalid_params")
        self.refused(doc, "concept.space.update", {"uid": "sala", "window_count": -1}, "invalid_params")
        self.assertIn("janela", run(doc, "concept.profile.set", {"window": "nao_ha"}).message)

    def test_a_type_the_project_does_not_have_stops_the_generation(self):
        doc = Document()
        self.ok(doc, "concept.sample.load", {"sketch": False})
        kept = data.to_dict(doc.concept)
        kept["profile"]["window"] = "janela_de_outro_projeto"
        concept_doc.apply(doc, "perfil", data.from_dict(kept))          # (as a file of another project brings it)
        result = run(doc, "concept.generate")
        self.assertFalse(result.ok)
        self.assertEqual(result.error, "blocked")
        self.assertIn("janela_de_outro_projeto", result.message)
        self.assertEqual(count(doc), 0)
        preview = run(doc, "concept.generate", preview=True)
        self.assertEqual([(i["code"], i["found"]) for i in preview.data["blocked"]],
                         [("unknown_type", "janela_de_outro_projeto")])

    def test_saved_and_opened(self):
        doc = fresh()
        path = os.path.join(tempfile.mkdtemp(), "casa.ifc")
        doc.save(path)
        again = Document()
        again.open(path)
        self.assertEqual(sorted(k.source for k in links(again)), sorted(k.source for k in links(doc)))
        self.assertEqual((count(again), states(again)), (8, {}))
        self.assertEqual(run(again, "concept.generate", preview=True).data["will"], {})


if __name__ == "__main__":
    unittest.main()
