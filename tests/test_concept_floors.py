"""0.663 — What the Concept lays under its rooms: the floor slab of the whole plan (under the indoor rooms and their
walls, out to the outer faces, its top at the storey's level) and a floor finish in each room (between the faces of
its walls) — always the same for the same Concept. In the model they are a native slab and native floor finishes
that know what they came from, made in the same undo step as the walls, and generated again as the doors are:
followed in place, left alone when changed by hand, never made again in silence when deleted. And the walls they
lie between: where three meet at a corner none stands over another, none leaves a notch. Nothing here designs a
structure."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

from shapely.geometry import Polygon  # noqa: E402
from shapely.ops import unary_union  # noqa: E402

from arqbim.core.concept import data, floors, samples, topology, validate  # noqa: E402
from arqbim.core.concept.data import BoundaryRule, Concept, Space  # noqa: E402
from arqbim.i18n import _STRINGS  # noqa: E402
from arqbim.model import bim, commands, concept_bim, concept_commands, concept_doc, dim_refs  # noqa: E402
from arqbim.model.document import Document  # noqa: E402

THICK = {"ext": 0.30, "int": 0.10, "wide": 0.20}
T3_FLOORS = {"garagem": "betao", "sala": "madeira", "jantar": "madeira", "cozinha": "ceramico",
             "circulacao": "madeira", "lavandaria": "ceramico", "suite": "madeira", "is_comum": "ceramico",
             "is_suite": "ceramico", "quarto1": "madeira", "quarto2": "madeira"}


def run(doc, command, params=None, **more):
    return commands.run(doc, command, params or {}, **more)


def room(uid, box, **more):
    return Space(uid=uid, name=uid, rect=list(box), x=(box[0] + box[2]) / 2.0, y=(box[1] + box[3]) / 2.0,
                 w=box[2] - box[0], h=box[3] - box[1], **more)


def plan(*rooms, **profile):
    concept = Concept()
    concept.profile.exterior_wall, concept.profile.interior_wall = "ext", "int"
    for space in rooms:
        concept.spaces[space.uid] = space
    for key, value in profile.items():
        setattr(concept.profile, key, value)
    return concept


def topo_of(concept):
    return topology.build(validate.boxes_of(concept), concept.profile.snap * 2.0)


def thickness(key):
    return THICK.get(key, 0.0)


def laid(concept):
    return floors.floors(concept, topo_of(concept), thickness)


def slabs(concept):
    return floors.slabs(concept, topo_of(concept), thickness)


def fresh():
    """A new project with the T3 house, made regular and generated."""
    doc = Document()
    assert run(doc, "concept.sample.load", {"sketch": True}).ok
    assert run(doc, "concept.regularise").ok
    result = run(doc, "concept.generate")
    assert result.ok, result.message
    return doc


def link(doc, kind, source=None):
    return next(k for k in doc.concept.links if k.kind == kind and (source is None or k.source == source))


def counts(result):
    return {kind: {k: v for k, v in result.data[kind].items() if v} for kind in ("slabs", "floors")
            if any(result.data[kind].values())}


def states(doc):
    return {(k.kind, k.source): (state, sorted(what)) for k, state, what in concept_bim.states(doc)
            if state != "associative"}


def shapes(doc):
    """(the walls' outlines in plan, {room: its floor finish's outline}, the slab's outline) as they are in the
    model — shapely polygons."""
    ifc = doc.ifc
    walls = [dim_refs.footprint(doc, k.guid) for k in doc.concept.links if k.kind == "wall"]
    floor = {}
    for k in doc.concept.links:
        if k.kind == "floor":
            par = ifc.ceiling_params(k.guid)
            floor[k.source[:-2]] = Polygon(par["outline"], par["holes"])
    slab = unary_union([Polygon(i["outline"], i["holes"]) for i in
                        (ifc.slab_outline(k.guid) for k in doc.concept.links if k.kind == "slab")])
    return [w for w in walls if w is not None], floor, slab


# ---------------------------------------------------------------- the rules, without a model

class Rules(unittest.TestCase):
    def test_one_room_its_floor_between_the_faces_and_the_slab_to_the_outer_faces(self):
        concept = plan(room("a", (0.0, 0.0, 5.0, 4.0), use="quarto"))
        found, issues = laid(concept)
        self.assertEqual(issues, [])
        self.assertEqual([(f.room, f.source, f.finish, f.area) for f in found], [("a", "a#f", "madeira", 17.39)])
        self.assertEqual(found[0].outline, [(0.15, 0.15), (4.85, 0.15), (4.85, 3.85), (0.15, 3.85)])
        made = slabs(concept)
        self.assertEqual([(s.index, s.source, s.rooms, s.holes, s.area) for s in made],
                         [(0, "slab#0", ["a"], [], 22.79)])
        self.assertEqual(made[0].outline, [(-0.15, -0.15), (5.15, -0.15), (5.15, 4.15), (-0.15, 4.15)])

    def test_the_finish_the_room_s_own_then_the_profile_s(self):
        def finish(space_values=None, **profile):
            found, _issues = laid(plan(room("a", (0.0, 0.0, 5.0, 4.0), **(space_values or {})), **profile))
            return [f.finish for f in found]
        self.assertEqual(finish({"use": "cozinha"}), ["ceramico"])               # (by its use)
        self.assertEqual(finish({"use": "garagem"}), ["betao"])
        self.assertEqual(finish({"use": "uma coisa nova"}), [floors.USUAL])      # (a use not in the table)
        self.assertEqual(finish({"use": "cozinha"}, floor="pedra"), ["pedra"])   # (one for all)
        self.assertEqual(finish({"use": "cozinha", "floor": "vinilico"}, floor="pedra"), ["vinilico"])   # (its own)
        self.assertEqual(finish({"use": "cozinha", "floor": "none"}), [])        # (none for this one)
        self.assertEqual(finish({"use": "cozinha"}, floor=""), [])               # (none made)
        self.assertEqual(finish({"use": "cozinha", "floor": "madeira"}, floor=""), ["madeira"])
        for use, key in floors.BY_USE.items():                                   # (every finish is one there is)
            self.assertIn(key, concept_bim.floor_finishes(), use)
        self.assertIn(floors.USUAL, concept_bim.floor_finishes())

    def test_an_outdoor_space_has_no_slab_and_only_the_floor_it_is_given(self):
        indoors = room("a", (0.0, 0.0, 5.0, 4.0), use="estar")
        concept = plan(indoors, room("patio", (5.0, 0.0, 8.0, 4.0), exterior=True))
        self.assertEqual([f.room for f in laid(concept)[0]], ["a"])
        made = slabs(concept)
        self.assertEqual((made[0].rooms, made[0].outline),
                         (["a"], [(-0.15, -0.15), (5.15, -0.15), (5.15, 4.15), (-0.15, 4.15)]))
        concept = plan(indoors, room("patio", (5.0, 0.0, 8.0, 4.0), exterior=True, floor="pedra"))
        found = {f.room: f for f in laid(concept)[0]}
        self.assertEqual(found["patio"].finish, "pedra")
        self.assertEqual(found["patio"].outline, [(5.15, 0.0), (8.0, 0.0), (8.0, 4.0), (5.15, 4.0)])   # (to its lines)
        self.assertEqual(len(slabs(concept)), 1)                                 # (still none under it)
        self.assertEqual(slabs(plan(room("patio", (0.0, 0.0, 3.0, 3.0), exterior=True))), [])

    def test_two_rooms_a_thin_wall_between_and_an_open_boundary(self):
        a, b = room("a", (0.0, 0.0, 4.0, 4.0)), room("b", (4.0, 0.0, 8.0, 4.0))
        found = {f.room: f for f in laid(plan(a, b))[0]}
        self.assertEqual(found["a"].outline, [(0.15, 0.15), (3.95, 0.15), (3.95, 3.85), (0.15, 3.85)])
        self.assertEqual(found["b"].outline, [(4.05, 0.15), (7.85, 0.15), (7.85, 3.85), (4.05, 3.85)])
        concept = plan(a, b)
        concept.boundaries["a|b"] = BoundaryRule(kind="virtual")
        found = {f.room: f for f in laid(concept)[0]}
        self.assertEqual(found["a"].outline, [(0.15, 0.15), (4.0, 0.15), (4.0, 3.85), (0.15, 3.85)])   # (to the line)
        self.assertEqual(found["b"].outline, [(4.0, 0.15), (7.85, 0.15), (7.85, 3.85), (4.0, 3.85)])
        self.assertEqual(len(slabs(concept)), 1)

    def test_walls_of_two_thicknesses_at_a_corner(self):
        # b stands back from a's side: where a's outside wall goes on as the thin wall between a and b, the floor
        # of a follows the faces — a step at the far face of b's outside wall
        concept = plan(room("a", (0.0, 0.0, 6.0, 4.0)), room("b", (6.0, 0.0, 9.0, 2.0)))
        found = {f.room: f for f in laid(concept)[0]}
        self.assertEqual(found["a"].outline, [(0.15, 0.15), (5.95, 0.15), (5.95, 1.85), (5.85, 1.85), (5.85, 3.85),
                                              (0.15, 3.85)])
        self.assertEqual(found["b"].outline, [(6.05, 0.15), (8.85, 0.15), (8.85, 1.85), (6.05, 1.85)])
        made = slabs(concept)
        self.assertEqual(made[0].outline, [(-0.15, -0.15), (9.15, -0.15), (9.15, 2.15), (6.15, 2.15), (6.15, 4.15),
                                           (-0.15, 4.15)])
        self.assertEqual(made[0].rooms, ["a", "b"])
        total = sum(f.area for f in found.values())
        bands = unary_union([Polygon([(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])])
                             for _seg, b in floors.bands(concept, topo_of(concept), thickness)])
        self.assertAlmostEqual(total + bands.area, made[0].area, places=3)       # (floors + walls = the slab)

    def test_a_wall_s_end_no_wall_comes_to_stays_where_it_is(self):
        concept = plan(room("a", (0.0, 0.0, 4.0, 4.0)), room("b", (4.0, 0.0, 8.0, 4.0)))
        for side in ("a|N", "a|S", "a|W", "b|N", "b|S", "b|E"):
            concept.boundaries[side] = BoundaryRule(kind="virtual")
        boxes = [tuple(round(v, 6) for v in b) for _seg, b in floors.bands(concept, topo_of(concept), thickness)]
        self.assertEqual(boxes, [(3.95, 0.0, 4.05, 4.0)])                        # (no longer than its boundary)

    def test_a_yard_closed_in_is_a_hole_in_the_slab(self):
        rooms = [room("s", (0.0, 0.0, 9.0, 3.0)), room("n", (0.0, 6.0, 9.0, 9.0)), room("w", (0.0, 3.0, 3.0, 6.0)),
                 room("e", (6.0, 3.0, 9.0, 6.0))]
        made = slabs(plan(*rooms))
        self.assertEqual(len(made), 1)
        self.assertEqual(made[0].holes, [[(3.15, 3.15), (5.85, 3.15), (5.85, 5.85), (3.15, 5.85)]])
        self.assertAlmostEqual(made[0].area, 9.3 * 9.3 - 2.7 * 2.7, places=3)

    def test_a_plan_in_two_parts_has_two_slabs_the_larger_first(self):
        made = slabs(plan(room("a", (0.0, 0.0, 3.0, 3.0)), room("b", (10.0, 0.0, 16.0, 5.0))))
        self.assertEqual([(s.source, s.rooms) for s in made], [("slab#0", ["b"]), ("slab#1", ["a"])])

    def test_no_room_left_between_the_walls_is_said(self):
        concept = plan(room("a", (0.0, 0.0, 0.4, 0.4)))
        found, issues = laid(concept)
        self.assertEqual(found, [])
        self.assertEqual([(i.code, i.severity, i.spaces) for i in issues], [("floor_no_room", validate.WARNING, ["a"])])
        self.assertIn("concept.issue.floor_no_room", _STRINGS)
        self.assertIn("a", concept_commands.issue_text(issues[0], concept))

    def test_the_same_concept_gives_the_same_whatever_the_order(self):
        concept = samples.t3_house()
        again = data.from_dict(data.to_dict(concept))
        again.spaces = dict(reversed(list(again.spaces.items())))
        first = [(s.outline, s.holes, s.rooms) for s in slabs(concept)]
        self.assertEqual(first, [(s.outline, s.holes, s.rooms) for s in slabs(again)])
        self.assertEqual({f.room: (f.finish, f.outline) for f in laid(concept)[0]},
                         {f.room: (f.finish, f.outline) for f in laid(again)[0]})

    def test_an_outline_packed_and_compared(self):
        outline = [(0.0, 0.0), (4.0, 0.0), (4.0, 3.0), (0.0, 3.0)]
        hole = [(1.0, 1.0), (2.0, 1.0), (2.0, 2.0), (1.0, 2.0)]
        flat = floors.pack(outline, [hole])
        self.assertEqual(floors.unpack(flat), (outline, [hole]))
        self.assertEqual(floors.unpack([]), ([], []))
        self.assertEqual(floors.unpack([3, 0.0, 0.0]), ([], []))                 # (not one)
        turned = floors.pack(list(reversed(outline[2:] + outline[:2])), [hole[1:] + hole[:1]])
        self.assertTrue(floors.same(flat, turned))                               # (the same shape, written another way)
        self.assertFalse(floors.same(flat, floors.pack(outline)))
        self.assertFalse(floors.same(flat, floors.pack([(0.0, 0.0), (4.0, 0.0), (4.0, 3.01), (0.0, 3.01)], [hole])))
        self.assertFalse(floors.same(flat, None))


# ---------------------------------------------------------------- generated: the T3 house

class Generated(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = fresh()

    def test_one_slab_and_a_floor_in_each_indoor_room(self):
        doc = self.doc
        self.assertEqual(doc.ifc.count("IfcSlab"), 1)
        self.assertEqual(bim._coverings(doc.ifc, "FLOORING"), 11)
        made = {k.source[:-2]: concept_bim._floor_now(doc.ifc, k.guid)["finish"] for k in doc.concept.links
                if k.kind == "floor"}
        self.assertEqual(made, T3_FLOORS)                                        # (none in the outdoor yard)
        self.assertEqual(len(doc.concept.links), 74)

    def test_the_slab_its_top_at_the_level_its_type_the_profile_s(self):
        doc = self.doc
        info = doc.ifc.slab_outline(link(doc, "slab").guid)
        self.assertAlmostEqual(info["top"], 0.0, places=6)
        self.assertAlmostEqual(info["bottom"], -0.15, places=6)
        self.assertEqual(info["holes"], [])
        self.assertEqual(concept_bim._slab_now(doc.ifc, link(doc, "slab").guid)["type"],
                         concept_bim.slab_spec("laje_15").name_pt)

    def test_walls_and_floors_cover_the_slab_and_nothing_stands_over_anything(self):
        walls, floor, slab = shapes(self.doc)
        union = unary_union(walls)
        self.assertAlmostEqual(sum(w.area for w in walls), union.area, places=4)     # (no wall over another)
        for uid, shape in floor.items():
            self.assertLess(shape.intersection(union).area, 1e-6, uid)               # (no floor inside a wall)
        names = sorted(floor)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                self.assertLess(floor[a].intersection(floor[b]).area, 1e-6, (a, b))
        both = unary_union(list(floor.values()) + [union])
        self.assertLess(slab.difference(both).area, 1e-4)                            # (no gap)
        self.assertLess(both.difference(slab).area, 1e-4)                            # (its edge: the outer faces)

    def test_each_floor_is_the_room_s_clear_area(self):
        doc = self.doc
        measured = concept_bim.measured(doc)
        planned = {f.room: f.area for f in concept_bim.floors_of(doc.concept)[0]}
        self.assertEqual(sorted(planned), sorted(T3_FLOORS))
        for uid, area in planned.items():
            self.assertAlmostEqual(area, measured[uid], delta=0.03, msg=uid)

    def test_they_know_what_they_came_from(self):
        doc = self.doc
        import ifcopenshell.util.element as util
        for kind, source in (("slab", "slab#0"), ("floor", "sala#f")):
            element = doc.ifc.by_guid(link(doc, kind, source).guid)
            self.assertEqual(util.get_psets(element)["ArqSynth_Concepcao"]["Origem"], source)
        self.assertEqual(link(doc, "slab").base["rooms"].split("|"), sorted(T3_FLOORS))
        self.assertEqual(states(doc), {})


class Steps(unittest.TestCase):
    def ok(self, doc, command, params=None, **more):
        result = run(doc, command, params, **more)
        self.assertTrue(result.ok, "{}: {} {}".format(command, result.error, result.message))
        return result

    def test_one_step_to_undo_and_generating_again_does_nothing(self):
        doc = Document()
        self.ok(doc, "concept.sample.load", {"sketch": True})
        self.ok(doc, "concept.regularise")
        mark = doc.undo_mark()
        self.ok(doc, "concept.generate")
        self.assertEqual(doc.undo_mark(), mark + 1)
        again = self.ok(doc, "concept.generate")
        self.assertEqual(counts(again), {"slabs": {"kept": 1}, "floors": {"kept": 11}})
        self.assertEqual((again.undo_steps, doc.undo_mark()), (0, mark + 1))
        doc.undo()
        self.assertEqual((doc.ifc.count("IfcSlab"), bim._coverings(doc.ifc, "FLOORING"), len(doc.concept.links)),
                         (0, 0, 0))
        doc.redo()
        self.assertEqual((doc.ifc.count("IfcSlab"), bim._coverings(doc.ifc, "FLOORING")), (1, 11))
        self.assertEqual(states(doc), {})

    def test_saved_and_opened(self):
        doc = fresh()
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "casa.ifc")
            doc.save(path)
            again = Document()
            again.open(path)
        self.assertEqual((again.concept.profile.slab, again.concept.profile.floor), ("laje_15", "auto"))
        self.assertEqual(states(again), {})
        self.assertEqual(run(again, "concept.generate", preview=True).data["will"], {})

    def test_a_finish_changed_in_the_concept_changes_in_place(self):
        doc = fresh()
        guid = link(doc, "floor", "sala#f").guid
        self.ok(doc, "concept.space.update", {"uid": "sala", "floor": "pedra"})
        self.assertEqual(run(doc, "concept.generate", preview=True).data["will"], {"floors": {"update": 1}})
        result = self.ok(doc, "concept.generate")
        self.assertEqual(counts(result), {"slabs": {"kept": 1}, "floors": {"updated": 1, "kept": 10}})
        self.assertEqual(link(doc, "floor", "sala#f").guid, guid)                # (the same element)
        self.assertEqual(concept_bim._floor_now(doc.ifc, guid)["finish"], "pedra")
        self.assertEqual(result.changed, [guid])
        self.assertEqual(states(doc), {})

    def test_a_room_made_wider_its_floor_and_the_slab_follow_in_place(self):
        doc = fresh()
        slab, floor = link(doc, "slab").guid, link(doc, "floor", "suite#f").guid
        before = doc.ifc.slab_outline(slab)["area"]
        box = list(doc.concept.spaces["suite"].rect)
        self.ok(doc, "concept.space.resize", {"uid": "suite", "box": [box[0], box[1], box[2], box[3] + 1.0]})
        will = run(doc, "concept.generate", preview=True).data["will"]
        self.assertEqual((will["slabs"], will["floors"]), ({"update": 1}, {"update": 1}))
        self.ok(doc, "concept.generate")
        self.assertEqual((link(doc, "slab").guid, link(doc, "floor", "suite#f").guid), (slab, floor))
        self.assertGreater(doc.ifc.slab_outline(slab)["area"], before + 3.0)
        walls, floors_now, slab_now = shapes(doc)
        both = unary_union(list(floors_now.values()) + walls)
        self.assertLess(slab_now.difference(both).area, 1e-4)
        self.assertLess(both.difference(slab_now).area, 1e-4)
        self.assertEqual(states(doc), {})

    def test_no_floor_for_a_room_and_none_at_all(self):
        doc = fresh()
        self.ok(doc, "concept.space.update", {"uid": "garagem", "floor": "none"})
        self.assertEqual(run(doc, "concept.generate", preview=True).data["will"], {"floors": {"remove": 1}})
        self.assertEqual(counts(self.ok(doc, "concept.generate")), {"slabs": {"kept": 1},
                                                                    "floors": {"removed": 1, "kept": 10}})
        self.ok(doc, "concept.profile.set", {"slab": "", "floor": ""})
        result = self.ok(doc, "concept.generate")
        self.assertEqual(counts(result), {"slabs": {"removed": 1}, "floors": {"removed": 10}})
        self.assertEqual((doc.ifc.count("IfcSlab"), bim._coverings(doc.ifc, "FLOORING")), (0, 0))
        self.assertEqual([k.kind for k in doc.concept.links if k.kind in ("slab", "floor")], [])
        doc.undo()
        self.assertEqual((doc.ifc.count("IfcSlab"), bim._coverings(doc.ifc, "FLOORING")), (1, 10))

    def test_another_slab_type_keeps_its_top(self):
        doc = fresh()
        guid = link(doc, "slab").guid
        self.ok(doc, "concept.profile.set", {"slab": "laje_12"})
        self.assertEqual(counts(self.ok(doc, "concept.generate")), {"slabs": {"updated": 1}, "floors": {"kept": 11}})
        info = doc.ifc.slab_outline(guid)
        self.assertAlmostEqual(info["top"], 0.0, places=6)
        self.assertAlmostEqual(info["bottom"], -0.12, places=6)

    def test_changed_by_hand_it_is_left_alone_and_said(self):
        doc = fresh()
        guid = link(doc, "floor", "cozinha#f").guid
        bim_finish = "vinilico"
        doc.ifc.set_flooring(guid, bim_finish, "pt")
        self.assertEqual(states(doc), {("floor", "cozinha#f"): ("manual", ["type"])})
        self.assertEqual(run(doc, "concept.generate", preview=True).data["will"], {})
        self.ok(doc, "concept.space.update", {"uid": "cozinha", "floor": "pedra"})     # (and the Concept too)
        result = self.ok(doc, "concept.generate")
        self.assertEqual(concept_bim._floor_now(doc.ifc, guid)["finish"], bim_finish)  # (stays as in the model)
        self.assertIn("bim_conflict", [i["code"] for i in result.data["issues"]])
        left = self.ok(doc, "concept.adopt").data["left"]
        self.assertEqual(left, [[guid, "floor"]])                                # (not read back: said)

    def test_deleted_by_hand_it_is_not_made_again_in_silence(self):
        doc = fresh()
        slab, floor = link(doc, "slab"), link(doc, "floor", "suite#f")
        bim.delete(doc, [slab.guid, floor.guid])
        issues = self.ok(doc, "concept.validate").data["issues"]
        deleted = {i["element"]: i for i in issues if i["code"] == "bim_deleted"}
        self.assertEqual(sorted(deleted), sorted([slab.guid, floor.guid]))
        self.assertIn("laje de piso", deleted[slab.guid]["text"])
        self.assertTrue(deleted[slab.guid]["text"].startswith("Planta"))
        self.assertIn("pavimento", deleted[floor.guid]["text"])
        self.ok(doc, "concept.generate")
        self.assertEqual((doc.ifc.count("IfcSlab"), bim._coverings(doc.ifc, "FLOORING")), (0, 10))
        self.ok(doc, "concept.link.forget", {"guids": [slab.guid, floor.guid]})  # (the architect's word)
        result = self.ok(doc, "concept.generate")
        self.assertEqual(counts(result), {"slabs": {"created": 1}, "floors": {"created": 1, "kept": 10}})

    def test_locked_it_is_not_touched(self):
        doc = fresh()
        guid = link(doc, "floor", "sala#f").guid
        self.ok(doc, "concept.link.state", {"guids": [guid], "state": "locked"})
        self.ok(doc, "concept.space.update", {"uid": "sala", "floor": "pedra"})
        self.assertEqual(run(doc, "concept.generate", preview=True).data["will"], {})
        self.assertEqual(concept_bim._floor_now(doc.ifc, guid)["finish"], "madeira")

    def test_only_some_rooms_their_floors_and_never_the_slab(self):
        doc = fresh()
        self.ok(doc, "concept.space.update", {"uids": ["sala", "suite"], "floor": "pedra"})
        box = list(doc.concept.spaces["lavandaria"].rect)                        # (the plan's edge changes too)
        self.ok(doc, "concept.space.resize", {"uid": "lavandaria", "box": [box[0], box[1], box[2] + 0.8, box[3]]})
        will = run(doc, "concept.generate", {"only": ["suite"]}, preview=True).data["will"]
        self.assertNotIn("slabs", will)                                          # (the slab is the whole plan's)
        self.assertEqual(will["floors"], {"update": 1})                          # (nor the living room's floor)
        self.ok(doc, "concept.generate", {"only": ["suite"]})
        made = {k.source: concept_bim._floor_now(doc.ifc, k.guid)["finish"] for k in doc.concept.links
                if k.kind == "floor"}
        self.assertEqual((made["suite#f"], made["sala#f"]), ("pedra", "madeira"))

    def test_an_outdoor_space_given_a_finish_gets_its_floor(self):
        doc = fresh()
        self.ok(doc, "concept.space.update", {"uid": "patio", "floor": "pedra"})
        result = self.ok(doc, "concept.generate")
        self.assertEqual(counts(result), {"slabs": {"kept": 1}, "floors": {"created": 1, "kept": 11}})
        self.assertEqual(concept_bim._floor_now(doc.ifc, link(doc, "floor", "patio#f").guid)["finish"], "pedra")


class Commands(unittest.TestCase):
    def refused(self, doc, command, params, error):
        before = data.to_dict(doc.concept)
        result = run(doc, command, params)
        self.assertFalse(result.ok)
        self.assertEqual(result.error, error, result.message)
        self.assertEqual(data.to_dict(doc.concept), before)
        return result

    def test_what_is_not_there_is_refused_in_words(self):
        doc = Document()
        assert run(doc, "concept.sample.load").ok
        self.assertIn("nao_ha", self.refused(doc, "concept.profile.set", {"slab": "nao_ha"}, "not_found").message)
        self.refused(doc, "concept.profile.set", {"slab": "parede_alv_15"}, "not_found")     # (not a slab)
        self.assertIn("relva", self.refused(doc, "concept.profile.set", {"floor": "relva"}, "not_found").message)
        self.refused(doc, "concept.profile.set", {"floor": "none"}, "not_found")
        self.refused(doc, "concept.space.update", {"uid": "sala", "floor": "auto"}, "not_found")
        self.refused(doc, "concept.space.update", {"uid": "sala", "floor": "relva"}, "not_found")

    def test_a_type_gone_from_the_project_blocks_the_generation_and_says_so(self):
        doc = fresh()
        concept = concept_doc.draft(doc)
        concept.profile.slab, concept.spaces["sala"].floor = "laje_que_nao_ha", "relva"
        concept_doc.apply(doc, "perfil", concept)
        mark = doc.undo_mark()
        result = run(doc, "concept.generate")
        self.assertEqual((result.ok, result.error, doc.undo_mark()), (False, "blocked", mark))
        self.assertIn("laje_que_nao_ha", result.message)
        found = [i.found for i in concept_bim.plan(doc).issues if i.code == "unknown_type"]
        self.assertEqual(found, ["laje_que_nao_ha", "relva"])

    def test_kept_in_the_file_s_words_and_read_from_older_files(self):
        concept = samples.t3_house()
        concept.profile.slab, concept.profile.floor = "laje_12", "pedra"
        concept.spaces["sala"].floor = "none"
        again = data.from_dict(data.to_dict(concept))
        self.assertEqual((again.profile.slab, again.profile.floor, again.spaces["sala"].floor),
                         ("laje_12", "pedra", "none"))
        old = data.to_dict(samples.t3_house())
        for key in ("slab", "floor"):
            old["profile"].pop(key)
        for space in old["spaces"].values() if isinstance(old["spaces"], dict) else old["spaces"]:
            space.pop("floor", None)
        read = data.from_dict(old)                                               # (a file of before 0.663)
        self.assertEqual((read.profile.slab, read.profile.floor, read.spaces["sala"].floor), ("laje_15", "auto", ""))

    def test_the_words_are_there(self):
        for key in ("concept.kind.slab", "concept.kind.floor", "concept.err.no_slab_type",
                    "concept.err.no_floor_finish", "concept.ui.profile.slab", "concept.ui.profile.floor",
                    "concept.ui.slab_none", "concept.ui.floor_auto", "concept.ui.floor_none", "concept.ui.floor_note",
                    "concept.ui.room.floor", "concept.ui.room.floor_none", "concept.ui.room.floor_now",
                    "concept.where.plan"):
            self.assertIn(key, _STRINGS)
            self.assertTrue(all(_STRINGS[key]), key)
        self.assertIn("estrutural", _STRINGS["concept.ui.floor_note"][0])        # (never passed off as a design)


class Corners(unittest.TestCase):
    """The walls the floors lie between: at the corners where three walls meet (an outside wall going on as an
    inside one, a long wall ending on the side of a shorter one) none stands over another and none leaves a notch
    — in the T3 house and in plans of many rooms."""

    def clean(self, doc):
        walls, floor, slab = shapes(doc)
        union = unary_union(walls)
        self.assertAlmostEqual(sum(w.area for w in walls), union.area, places=4)
        both = unary_union(list(floor.values()) + [union])
        self.assertLess(slab.difference(both).area, 1e-4)
        self.assertLess(both.difference(slab).area, 1e-4)
        self.assertLess(sum(f.intersection(union).area for f in floor.values()), 1e-6)

    def ends(self, *runs):
        made = [topology.Run(orient, c, lo, hi, kind, [str(k)]) for k, (orient, c, lo, hi, kind) in enumerate(runs)]
        return [tuple(round(v, 4) for v in pair) for pair in topology.wall_ends(made, thickness)]

    def test_the_one_rule_of_the_corners(self):
        # a corner of two walls: the thicker fills it (to the other's far face), the other stops at its face
        self.assertEqual(self.ends(("h", 0.0, 0.0, 5.0, "ext"), ("v", 0.0, 0.0, 4.0, "int")),
                         [(-0.05, 5.0), (0.15, 4.0)])
        # of the same thickness: the first of the order fills it
        self.assertEqual(self.ends(("h", 0.0, 0.0, 5.0, "ext"), ("v", 0.0, 0.0, 4.0, "ext")),
                         [(-0.15, 5.0), (0.15, 4.0)])
        # a wall ending on the side of one that runs on: it stops at its face, the other is not touched
        self.assertEqual(self.ends(("h", 0.0, 0.0, 6.0, "int"), ("v", 3.0, 0.0, 4.0, "ext")),
                         [(0.0, 6.0), (0.05, 4.0)])
        # two walls in line, of two types, and nothing across: end to end
        self.assertEqual(self.ends(("h", 0.0, 0.0, 3.0, "ext"), ("h", 0.0, 3.0, 6.0, "int")),
                         [(0.0, 3.0), (3.0, 6.0)])
        # an outside wall going on as an inside one, and a wall across coming down to them: the thickest (the
        # first of them) fills the corner as far as the wall across is thick; the wall in line begins where it
        # ends; the wall across stops at its face
        self.assertEqual(self.ends(("h", 0.0, 3.0, 6.0, "ext"), ("h", 0.0, 0.0, 3.0, "int"), ("v", 3.0, 0.0, 4.0, "wide")),
                         [(2.9, 6.0), (0.0, 2.9), (0.15, 4.0)])
        # four walls ending at one place, none running on
        self.assertEqual(self.ends(("h", 0.0, 0.0, 3.0, "int"), ("h", 0.0, 3.0, 6.0, "wide"), ("v", 3.0, -4.0, 0.0, "ext"),
                         ("v", 3.0, 0.0, 4.0, "int")),
                         [(0.0, 2.85), (3.15, 6.0), (-4.0, 0.1), (0.1, 4.0)])

    def test_the_walls_boxes_never_stand_over_each_other(self):
        import random
        for seed in range(3):
            rng = random.Random(seed)
            concept = samples.grid_plan(20, crooked=0.0)
            concept.profile.exterior_wall, concept.profile.interior_wall = "ext", "int"
            for uid, box in validate.boxes_of(concept).items():                  # (as drawn: already regular)
                concept.spaces[uid].rect = [round(float(v), 6) for v in box]
            topo = topo_of(concept)
            for seg in topo.segments:
                kind, _type = topology.kind_of(concept, seg)
                if topology.is_wall(kind) and rng.random() < 0.5:
                    concept.boundaries[seg.uid] = BoundaryRule(kind=kind, wall_type=rng.choice(sorted(THICK)))
            boxes = [Polygon([(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])])
                     for _run, b in topology.wall_boxes(concept, topo, thickness)]
            self.assertGreater(len(boxes), 20)
            self.assertAlmostEqual(sum(b.area for b in boxes), unary_union(boxes).area, places=6, msg=seed)
            made = slabs(concept)
            found, _issues = laid(concept)
            self.assertAlmostEqual(sum(f.area for f in found) + unary_union(boxes).area, sum(s.area for s in made),
                                   places=2, msg=seed)                           # (floors + walls = the slab)

    def test_generated_again_after_the_plan_changed(self):
        # each of these left walls over each other before 0.663, and three of them a wall that could not be made
        # shorter because a window of a room that went elsewhere was still in it
        for uid, grow in (("jantar", (0, -0.9, 0, 0)), ("quarto1", (0, 0, 0, -0.8)), ("is_suite", (0, 0, 0, 0.7)),
                          ("suite", (0, 0, 0, -1.0))):
            doc = fresh()
            box = [a + b for a, b in zip(doc.concept.spaces[uid].rect, grow)]
            assert run(doc, "concept.space.resize", {"uid": uid, "box": box}).ok
            mark = doc.undo_mark()
            result = run(doc, "concept.generate")
            self.assertTrue(result.ok, (uid, result.message))
            self.assertEqual((result.data["refused"], doc.undo_mark()), ([], mark + 1), uid)
            self.clean(doc)
            self.assertEqual(run(doc, "concept.generate", preview=True).data["will"], {}, uid)
            self.assertEqual(states(doc), {}, uid)
            doc.undo()                                                           # (and back, in one step)
            self.assertEqual(states(doc), {}, uid)

    def test_wall_types_of_every_thickness_mixed(self):
        import random
        from arqbim.ifc import catalog
        types = [s.key for s in catalog.types() if s.kind == "wall"][:6]
        for seed in (0, 3):
            rng = random.Random(seed)
            doc = Document()
            assert run(doc, "concept.sample.load", {"sketch": True}).ok
            assert run(doc, "concept.regularise").ok
            concept = concept_doc.draft(doc)
            for seg in topo_of(concept).segments:
                kind, _type = topology.kind_of(concept, seg)
                if topology.is_wall(kind) and rng.random() < 0.45:
                    concept.boundaries[seg.uid] = BoundaryRule(kind=kind, wall_type=rng.choice(types))
            concept_doc.apply(doc, "tipos", concept)
            result = run(doc, "concept.generate")
            self.assertTrue(result.ok, result.message)
            self.assertEqual(result.data["refused"], [])
            self.clean(doc)

    def test_a_wall_moved_by_hand_is_not_put_back(self):
        doc = fresh()
        wall = link(doc, "wall", "quarto1|quarto2")
        was = concept_bim._wall_now(doc.ifc, wall.guid)["axis"]
        doc.ifc.resize_wall(wall.guid, at_end=-0.5)
        self.assertEqual(states(doc), {("wall", "quarto1|quarto2"): ("manual", ["geometry"])})
        assert run(doc, "concept.space.update", {"uid": "sala", "floor": "pedra"}).ok       # (something to do)
        assert run(doc, "concept.generate").ok
        now = concept_bim._wall_now(doc.ifc, wall.guid)["axis"]
        self.assertAlmostEqual(now[3], was[3] - 0.5, places=4)                   # (the architect's: left as it is)

    def test_a_plan_of_many_rooms(self):
        for rooms in (12, 30):
            doc = Document()
            concept_doc.apply(doc, "plano", samples.grid_plan(rooms, crooked=0.1))
            assert run(doc, "concept.regularise").ok
            result = run(doc, "concept.generate")
            self.assertTrue(result.ok, result.message)
            self.assertEqual(result.data["refused"], [])
            self.clean(doc)

    def test_the_outside_wall_that_goes_on_as_an_inside_one(self):
        doc = fresh()
        # the kitchen's north wall (outside) goes on, to the west, as the inside wall of the corridor; the laundry's
        # east wall comes down to them: it runs to the far face, the other two stop at its sides
        east = concept_bim._wall_now(doc.ifc, link(doc, "wall", "lavandaria|E").guid)["axis"]
        north = concept_bim._wall_now(doc.ifc, link(doc, "wall", "cozinha|N").guid)["axis"]
        self.assertEqual((east[0], round(east[1], 4)), (14.45, 5.0825))
        self.assertEqual(round(north[0], 4), 14.6175)
        self.clean(doc)

    def test_after_a_wall_is_moved_by_the_concept(self):
        doc = fresh()
        a, b = doc.concept.spaces["quarto1"].rect, doc.concept.spaces["quarto2"].rect
        assert run(doc, "concept.space.resize", {"uid": "quarto1", "box": [a[0], a[1], 9.45, a[3]]}).ok
        assert run(doc, "concept.space.resize", {"uid": "quarto2", "box": [9.45, b[1], b[2], b[3]]}).ok
        assert run(doc, "concept.generate").ok
        self.clean(doc)


if __name__ == "__main__":
    unittest.main()
