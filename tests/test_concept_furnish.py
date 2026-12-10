"""0.683 — AutoFurnishing's conceptual mode: the Concept's rooms furnished as a study before any BIM is generated.

What is checked is geometry, not that something was placed: a room of the Concept is read between the faces of
its walls, with its door where the generation will put it (and opening the way it will), and its window with its
sill — the very room the model has once generated; the schematic pieces stand inside it, off each other and off
the door's swing; a room with the area wanted and no place for its bed says so as a warning, and no wall, opening
or limit is changed; the study is kept by the room, undone as one step, saved, the same when asked twice, out of
date when the room is resized (and still good when the whole plan is moved); taken on to the BIM it is verified
again there with the model's own dimensions. Nothing here checks a regulation."""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

from shapely.geometry import Point, Polygon  # noqa: E402

from arqbim.core.concept import data  # noqa: E402
from arqbim.core.concept.data import EXTERIOR, Concept, Relation, Space  # noqa: E402
from arqbim.core.furnish import envelopes as env  # noqa: E402
from arqbim.core.furnish import objects as objs  # noqa: E402
from arqbim.i18n import _STRINGS  # noqa: E402
from arqbim.model import commands, concept_bim, concept_doc, concept_furnish, furnish  # noqa: E402
from arqbim.model.document import Document  # noqa: E402

BED = (0.0, 0.0, 3.6, 4.0)              # the bedroom of the small plan, a corridor east of it
HALL = (3.6, 0.0, 5.0, 4.0)
T3_STUDIED = {"cozinha", "is_comum", "is_suite", "jantar", "quarto1", "quarto2", "sala", "suite"}


def run(doc, command, params=None, **more):
    return commands.run(doc, command, params or {}, **more)


def room(uid, box, use, name="", **more):
    return Space(uid=uid, name=name or uid, use=use, rect=list(box), x=(box[0] + box[2]) / 2.0,
                 y=(box[1] + box[3]) / 2.0, w=box[2] - box[0], h=box[3] - box[1], **more)


def small(bed=BED, hall=HALL, **bedroom):
    """A document whose Concept is a bedroom with a window and a corridor it is reached from, with a way in."""
    concept = Concept()
    values = dict(daylight=True)
    values.update(bedroom)
    for space in (room("quarto", bed, "quarto", "Quarto", **values), room("hall", hall, "circulacao", "Corredor")):
        concept.spaces[space.uid] = space
    for rel in (Relation(uid="r_quarto", a="hall", b="quarto", kind="access"),
                Relation(uid="r_entrada", a="hall", b=EXTERIOR, kind="access")):
        concept.relations[rel.uid] = rel
    doc = Document()
    concept_doc.apply(doc, "", concept)
    return doc


def t3():
    doc = Document()
    assert run(doc, "concept.sample.load", {"sketch": False}).ok
    return doc


def codes(result):
    return sorted((i["code"], i["severity"], tuple(i.get("spaces") or ())) for i in result.data["issues"]
                  if i["code"].startswith("furnish_"))


def polygon(found, ring):
    x0, y0 = found["at"]
    return Polygon([(x0 + x, y0 + y) for x, y in ring])


# ---------------------------------------------------------------- a room of the Concept, as furniture sees it

class Reading(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = small()
        cls.concept = cls.doc.concept
        cls.rooms = concept_furnish.read(cls.concept)
        cls.outer = concept_bim.thickness_of(cls.concept.profile.exterior_wall)
        cls.inner = concept_bim.thickness_of(cls.concept.profile.interior_wall)

    def test_the_outline_is_between_the_faces_of_the_walls(self):
        bedroom = self.rooms["quarto"]
        x0, y0, x1, y1 = bedroom.polygon.bounds
        for found, wanted in zip((x0, y0, x1, y1), (self.outer / 2.0, self.outer / 2.0, BED[2] - self.inner / 2.0,
                                                   BED[3] - self.outer / 2.0)):
            self.assertAlmostEqual(found, wanted, places=6)
        self.assertAlmostEqual(bedroom.area, (x1 - x0) * (y1 - y0), places=6)
        self.assertLess(bedroom.area, self.concept.spaces["quarto"].area())
        self.assertEqual((bedroom.use, bedroom.name, len(bedroom.sides())), ("quarto", "Quarto", 4))

    def test_its_door_is_where_the_generation_puts_it_and_opens_into_it(self):
        topo = concept_bim._topo_of(self.concept)
        seg, key, width, centre = concept_bim.door_seat(self.concept, topo, self.concept.relations["r_quarto"])
        door, = self.rooms["quarto"].doors()
        self.assertAlmostEqual(door.width, width, places=6)
        self.assertEqual(door.key, "r_quarto")
        for jamb in (door.a, door.b):                   # (on the room's own face of that wall)
            self.assertAlmostEqual(jamb[0], BED[2] - self.inner / 2.0, places=6)
        self.assertAlmostEqual((door.a[1] + door.b[1]) / 2.0, centre, places=6)
        self.assertEqual(door.swing, "in")              # (housing: from the corridor into the bedroom)
        self.assertIn(door.hinge, (door.a, door.b))
        swing = concept_bim.door_swing(self.concept, topo, self.concept.relations["r_quarto"])
        self.assertEqual(swing.into, "quarto")
        # …and the corridor sees the same door from the other side: it opens out of it
        theirs = next(o for o in self.rooms["hall"].doors() if o.key == "r_quarto")
        self.assertEqual(theirs.swing, "out")
        self.assertAlmostEqual(theirs.a[0], BED[2] + self.inner / 2.0, places=6)

    def test_the_door_turned_by_hand_is_read_turned(self):
        doc = small()
        concept_doc.change(doc, "", lambda c: setattr(c.relations["r_quarto"], "opens", "hall"))
        door, = concept_furnish.read(doc.concept)["quarto"].doors()
        self.assertEqual(door.swing, "out")
        # …and the study of the room is then another's: what was kept would be out of date
        self.assertTrue(run(self.doc, "concept.furnish").ok)
        kept = dict(self.doc.concept.spaces["quarto"].furnish)
        self.assertTrue(run(doc, "concept.furnish").ok)
        self.assertNotEqual(doc.concept.spaces["quarto"].furnish["sign"], kept["sign"])

    def test_its_window_with_its_sill(self):
        window, = self.rooms["quarto"].windows()
        spec = concept_bim.opening_spec(self.concept.profile.window)
        self.assertAlmostEqual(window.width, spec.width, places=6)
        self.assertAlmostEqual(window.sill, spec.sill, places=6)
        self.assertAlmostEqual(window.head, spec.sill + spec.height, places=6)
        on_a_face = self.rooms["quarto"].polygon.exterior
        for jamb in (window.a, window.b):
            self.assertLess(on_a_face.distance(Point(*jamb)), 1e-6)

    def test_an_outdoor_space_and_a_sketch_are_not_rooms_to_furnish(self):
        doc = small()

        def more(concept):
            concept.spaces["patio"] = room("patio", (0.0, 4.0, 3.6, 7.0), "quarto", exterior=True)
            loose = room("rascunho", (8.0, 0.0, 11.0, 4.0), "quarto")
            loose.rect = None
            concept.spaces["rascunho"] = loose
        concept_doc.change(doc, "", more)
        self.assertEqual(sorted(concept_furnish.read(doc.concept)), ["hall", "quarto"])
        result = run(doc, "concept.furnish")
        self.assertTrue(result.ok, result.message)
        self.assertEqual([r["room"] for r in result.data["not_regular"]], ["rascunho"])
        refused = run(doc, "concept.furnish", {"uids": ["rascunho"]})
        self.assertEqual((refused.ok, refused.error), (False, "precondition"))

    def test_the_room_read_is_the_room_the_model_has_once_generated(self):
        """The same room, read from the Concept and from the BIM made of it: its outline, its door and its window
        — within what the model's own reading rounds."""
        doc = small()
        result = run(doc, "concept.generate")
        self.assertTrue(result.ok, result.message)
        guid = concept_furnish.generated(doc)["quarto"]
        there = furnish.read_room(doc, guid)
        here = concept_furnish.read(doc.concept)["quarto"]
        to_plan = doc.concept.frame.to_plan
        mine = Polygon([tuple(to_plan(p))[:2] for p in here.polygon.exterior.coords])
        self.assertLess(mine.symmetric_difference(there.polygon).area, 0.02)
        self.assertEqual((len(there.doors()), len(there.windows())), (len(here.doors()), len(here.windows())))
        for kind in ("door", "window"):
            a = next(o for o in here.openings if o.kind == kind)
            b = next(o for o in there.openings if o.kind == kind)
            mid_a = tuple(to_plan(((a.a[0] + a.b[0]) / 2.0, (a.a[1] + a.b[1]) / 2.0)))[:2]
            mid_b = ((b.a[0] + b.b[0]) / 2.0, (b.a[1] + b.b[1]) / 2.0)
            self.assertLess(abs(mid_a[0] - mid_b[0]) + abs(mid_a[1] - mid_b[1]), 0.03, kind)
            self.assertAlmostEqual(a.width, b.width, delta=0.03, msg=kind)
            self.assertAlmostEqual(a.sill, b.sill, delta=0.01, msg=kind)
        self.assertEqual(here.doors()[0].swing, there.doors()[0].swing)
        hinge_a, hinge_b = tuple(to_plan(here.doors()[0].hinge))[:2], there.doors()[0].hinge
        self.assertLess(abs(hinge_a[0] - hinge_b[0]) + abs(hinge_a[1] - hinge_b[1]), 0.03)


# ---------------------------------------------------------------- the study

class Study(unittest.TestCase):
    def test_a_bedroom_furnished_with_everything_clear(self):
        doc = small()
        mark = doc.undo_mark()
        result = run(doc, "concept.furnish")
        self.assertTrue(result.ok, result.message)
        self.assertEqual((result.changed, result.undo_steps, doc.undo_mark() - mark), (["quarto"], 1, 1))
        self.assertEqual((result.data["studied"], result.data["fit"], result.data["unfit"]), (1, 1, 0))
        self.assertEqual([w["room"] for w in result.data["without_programme"]], ["hall"])
        said, = result.data["rooms"]
        self.assertEqual((said["room"], said["programme"], said["fits"]), ("quarto", "quarto_casal", True))
        kept = doc.concept.spaces["quarto"].furnish
        self.assertEqual(doc.concept.spaces["hall"].furnish, {})
        categories = {doc_piece["piece"] for doc_piece in kept["pieces"]}
        known = furnish.library()[0]
        self.assertTrue({"bed", "wardrobe"} <= {known.get(key).category for key in categories})
        # the geometry: each piece inside the room, off the others, off the door's swing and its way in
        bedroom = concept_furnish.read(doc.concept)["quarto"]
        found = concept_furnish.shown(doc.concept)["quarto"]
        self.assertEqual((found["state"], found["unfit"]), (concept_furnish.CURRENT, False))
        bodies = [polygon(found, piece["ring"]) for piece in found["pieces"]]
        needs = [piece["need"] for piece in found["pieces"]]
        inside = bedroom.polygon.buffer(0.006)
        for body in bodies:
            self.assertTrue(inside.contains(body))
        for k, body in enumerate(bodies):               # (a chair goes under its own desk: one need, one unit)
            for j in range(k + 1, len(bodies)):
                if needs[j] != needs[k]:
                    self.assertLess(body.intersection(bodies[j]).area, 1e-3, (needs[k], needs[j]))
        zones = [z for z in bedroom.zones(objs.PROFILES[kept["profile"]])
                 if z.kind in (env.DOOR_SWING, env.DOOR_APPROACH)]
        self.assertTrue(zones)
        for zone in zones:
            for body in bodies:
                self.assertLess(zone.polygon.intersection(body).area, 1e-3)
        for use in found["uses"]:                       # the spaces the pieces are used from: in the room, and free
            if use["soft"]:
                continue
            space = polygon(found, use["ring"])
            self.assertLess(space.difference(inside).area, 1e-3)
            for need, body in zip(needs, bodies):       # (its own chair sits in a desk's use space)
                if need != use["need"]:
                    self.assertLess(space.intersection(body).area, 1e-3, (use["need"], need))
        self.assertGreaterEqual(kept["throat"], objs.PROFILES[kept["profile"]].passage - 1e-6)

    def test_asked_twice_it_is_the_same_and_no_step_is_made(self):
        doc = small()
        self.assertTrue(run(doc, "concept.furnish").ok)
        kept = json.dumps(doc.concept.spaces["quarto"].furnish, sort_keys=True)
        mark = doc.undo_mark()
        again = run(doc, "concept.furnish")
        self.assertEqual((again.ok, again.changed, again.undo_steps, doc.undo_mark()), (True, [], 0, mark))
        self.assertEqual(json.dumps(doc.concept.spaces["quarto"].furnish, sort_keys=True), kept)
        self.assertEqual([(r["room"], r["fits"]) for r in again.data["rooms"]], [("quarto", True)])
        # worked out anew from nothing, it is the same study to the last figure
        other = small()
        self.assertTrue(run(other, "concept.furnish").ok)
        self.assertEqual(json.dumps(other.concept.spaces["quarto"].furnish, sort_keys=True), kept)

    def test_a_preview_changes_nothing(self):
        doc = small()
        mark = doc.undo_mark()
        ahead = run(doc, "concept.furnish", preview=True)
        self.assertTrue(ahead.ok, ahead.message)
        self.assertEqual((ahead.data["studied"], ahead.data["changed"]), (1, ["quarto"]))
        self.assertEqual((doc.concept.spaces["quarto"].furnish, doc.undo_mark()), ({}, mark))

    def test_undone_and_done_again_as_one_step(self):
        doc = small()
        self.assertTrue(run(doc, "concept.furnish").ok)
        kept = dict(doc.concept.spaces["quarto"].furnish)
        doc.undo()
        self.assertEqual(doc.concept.spaces["quarto"].furnish, {})
        self.assertEqual(concept_furnish.shown(doc.concept), {})
        doc.redo()
        self.assertEqual(doc.concept.spaces["quarto"].furnish, kept)

    def test_kept_with_the_project_and_left_out_of_it_when_there_is_none(self):
        doc = small()
        before = data.to_dict(doc.concept)
        self.assertTrue(all("furnish" not in s for s in before["spaces"]))      # (a project with no study: as before)
        self.assertTrue(run(doc, "concept.furnish").ok)
        again = data.from_dict(json.loads(json.dumps(data.to_dict(doc.concept))))
        self.assertEqual(again.spaces["quarto"].furnish, doc.concept.spaces["quarto"].furnish)
        self.assertEqual(concept_furnish.states(again), {"quarto": concept_furnish.CURRENT})

    def test_the_whole_plan_moved_keeps_its_study_a_room_resized_has_it_out_of_date(self):
        doc = small()
        self.assertTrue(run(doc, "concept.furnish").ok)
        self.assertTrue(run(doc, "concept.space.move", {"uids": ["quarto", "hall"], "dx": 7.0, "dy": -2.5}).ok)
        self.assertEqual(concept_furnish.states(doc.concept), {"quarto": concept_furnish.CURRENT})
        found = concept_furnish.shown(doc.concept)["quarto"]
        inside = concept_furnish.read(doc.concept)["quarto"].polygon.buffer(0.006)
        for piece in found["pieces"]:                   # (drawn where the room now is)
            self.assertTrue(inside.contains(polygon(found, piece["ring"])))
        self.assertEqual(codes(run(doc, "concept.validate")), [])
        # the bedroom made 60 cm narrower: what was kept is not its study any more — said, not shown as true
        box = list(doc.concept.spaces["quarto"].box())
        box[0] += 0.6
        self.assertTrue(run(doc, "concept.space.resize", {"uid": "quarto", "box": box}).ok)
        self.assertEqual(concept_furnish.states(doc.concept), {"quarto": concept_furnish.STALE})
        self.assertEqual(codes(run(doc, "concept.validate")), [("furnish_stale", "info", ("quarto",))])
        state = run(doc, "concept.furnish.state")
        self.assertEqual((state.data["current"], state.data["stale"]), (0, 1))
        # asked again, it is the room's once more
        again = run(doc, "concept.furnish")
        self.assertEqual((again.ok, again.changed), (True, ["quarto"]))
        self.assertEqual(concept_furnish.states(doc.concept), {"quarto": concept_furnish.CURRENT})
        self.assertEqual(codes(run(doc, "concept.validate")), [])

    def test_cleared(self):
        doc = small()
        self.assertEqual(run(doc, "concept.furnish.clear").changed, [])
        self.assertTrue(run(doc, "concept.furnish").ok)
        mark = doc.undo_mark()
        gone = run(doc, "concept.furnish.clear", {"uids": ["quarto"]})
        self.assertEqual((gone.ok, gone.changed, doc.undo_mark() - mark), (True, ["quarto"], 1))
        self.assertEqual(doc.concept.spaces["quarto"].furnish, {})
        self.assertFalse(concept_furnish.studied(doc.concept))
        unknown = run(doc, "concept.furnish", {"uids": ["nenhum"]})
        self.assertEqual((unknown.ok, unknown.error), (False, "not_found"))


# ---------------------------------------------------------------- a room its function does not fit

class Unfit(unittest.TestCase):
    NARROW = (0.0, 0.0, 2.1, 6.0)       # 12.6 m², the area wanted — and too narrow for a bed with its sides

    def narrow(self):
        return small(bed=self.NARROW, hall=(2.1, 0.0, 3.5, 6.0), target_area=12.6)

    def test_the_area_wanted_and_no_place_for_the_bed_is_a_warning(self):
        doc = self.narrow()
        self.assertEqual([i["code"] for i in run(doc, "concept.validate").data["issues"]
                          if "quarto" in (i.get("spaces") or ()) and i["severity"] in ("error", "warning")], [])
        before = json.dumps(data.to_dict(doc.concept), sort_keys=True)
        result = run(doc, "concept.furnish")
        self.assertTrue(result.ok, result.message)
        self.assertEqual((result.data["fit"], result.data["unfit"]), (0, 1))
        said, = result.data["rooms"]
        self.assertFalse(said["fits"])
        self.assertTrue(said["unfit"])
        self.assertTrue(said["missing"])                # (why, and what could be looked at: in words)
        # the validation says it, as a warning about that room — and it does not stop the generation
        checked = run(doc, "concept.validate")
        self.assertEqual(codes(checked), [("furnish_unfit", "warning", ("quarto",))])
        text = next(i["text"] for i in checked.data["issues"] if i["code"] == "furnish_unfit")
        self.assertIn("Quarto", text)
        self.assertIn(said["unfit"][0], text)
        self.assertEqual(checked.data["errors"], 0)
        # nothing of the plan was changed: the rooms, the doors, the windows and the limits are as they were
        after = data.to_dict(doc.concept)
        for space in after["spaces"]:
            space.pop("furnish", None)
        self.assertEqual(json.dumps(after, sort_keys=True), before)
        self.assertTrue(concept_furnish.shown(doc.concept)["quarto"]["unfit"])

    def test_widened_by_the_architect_it_fits(self):
        doc = self.narrow()
        self.assertTrue(run(doc, "concept.furnish").ok)
        self.assertTrue(run(doc, "concept.space.move", {"uids": ["hall"], "dx": 1.5, "dy": 0.0}).ok)
        self.assertTrue(run(doc, "concept.space.resize", {"uid": "quarto", "box": [0.0, 0.0, 3.6, 6.0]}).ok)
        result = run(doc, "concept.furnish")
        self.assertEqual((result.data["fit"], result.data["unfit"]), (1, 0))
        self.assertEqual(codes(run(doc, "concept.validate")), [])

    def test_the_words_exist_in_both_languages(self):
        for key in ("concept.issue.furnish_unfit", "concept.issue.furnish_stale", "concept.act.furnish",
                    "concept.act_tip.furnish", "concept.act.furnish_clear", "concept.act.furnish_bim",
                    "concept.act.show_furniture", "concept.furnish.err.regular", "concept.furnish.err.no_bim",
                    "concept.ui.room.furnish_fits", "concept.ui.room.furnish_unfit", "concept.ui.room.furnish_stale"):
            self.assertIn(key, _STRINGS)
            self.assertTrue(all(_STRINGS[key]))


# ---------------------------------------------------------------- the reference house, and on to the BIM

class House(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = t3()
        cls.result = run(cls.doc, "concept.furnish")

    def test_every_room_of_a_known_function_is_studied(self):
        result = self.result
        self.assertTrue(result.ok, result.message)
        self.assertEqual(set(result.changed), T3_STUDIED)
        self.assertEqual({w["room"] for w in result.data["without_programme"]}, {"circulacao", "garagem", "lavandaria"})
        self.assertEqual(result.data["unfit"], 0)
        concept = self.doc.concept
        rooms = concept_furnish.read(concept)
        shown = concept_furnish.shown(concept)
        self.assertEqual(set(shown), T3_STUDIED)
        for uid in sorted(T3_STUDIED):
            inside = rooms[uid].polygon.buffer(0.006)
            self.assertTrue(shown[uid]["pieces"], uid)
            for piece in shown[uid]["pieces"]:
                self.assertTrue(inside.contains(polygon(shown[uid], piece["ring"])), (uid, piece["names"]))
        programmes = {r["room"]: r["programme"] for r in result.data["rooms"]}
        self.assertEqual((programmes["sala"], programmes["jantar"]), ("sala_estar", "sala_jantar"))
        self.assertEqual(codes(run(self.doc, "concept.validate")), [])

    def test_the_automation_runs_it_and_says_it(self):
        from arqbim.core.automation import native
        from arqbim.model import automation
        from arqbim.ui import automation_panel
        doc = small()
        flow = native.get("mobilar_estudo")
        self.assertEqual(flow.category, "furnishing")
        done = automation.run(doc, flow, {}, automation.context_of(doc))
        self.assertEqual((done.state, done.total("changed")), ("done", 1))
        step = done.steps[0]
        self.assertEqual(step.command, "concept.furnish")
        self.assertIn("1 ", automation_panel.step_words(step))
        lines = automation_panel.furnish_lines(step)
        self.assertEqual(len(lines), 1)
        self.assertIn("Quarto", lines[0])
        self.assertTrue(doc.concept.spaces["quarto"].furnish)

    def test_taken_on_to_the_bim_it_is_verified_again_there(self):
        doc = t3()
        early = run(doc, "concept.furnish.to_bim")      # (no study, no BIM: nothing to take on)
        self.assertEqual((early.ok, early.error), (False, "precondition"))
        self.assertTrue(run(doc, "concept.furnish").ok)
        self.assertEqual(run(doc, "concept.furnish.to_bim").error, "precondition")
        made = run(doc, "concept.generate")
        self.assertTrue(made.ok, made.message)
        self.assertEqual(concept_furnish.states(doc.concept), {uid: concept_furnish.CURRENT for uid in T3_STUDIED})
        mark = doc.undo_mark()
        result = run(doc, "concept.furnish.to_bim")
        self.assertTrue(result.ok, result.message)
        self.assertEqual((result.undo_steps, doc.undo_mark() - mark), (1, 1))
        self.assertEqual({r["room"] for r in result.data["rooms"]}, T3_STUDIED)
        self.assertEqual(result.data["differs"], [])
        self.assertTrue(all(r["study_fits"] and r["model_fits"] for r in result.data["rooms"]))
        self.assertEqual(len(result.created), result.data["objects"])
        self.assertGreater(len(result.created), 30)
        # a bedroom: the real pieces stand where the study drew them
        to_plan = doc.concept.frame.to_plan
        shown = concept_furnish.shown(doc.concept)["quarto1"]
        drawn = sorted(tuple(round(c, 1) for c in tuple(to_plan(tuple(polygon(shown, p["ring"]).centroid.coords)[0]))[:2])
                       for p in shown["pieces"])
        guid = concept_furnish.generated(doc)["quarto1"]
        real = sorted((round(i.polygon.centroid.x, 1), round(i.polygon.centroid.y, 1))
                      for i in furnish.read_room(doc, guid).items)
        self.assertEqual(real, drawn)
        # one step back: the model has no furniture, the study is still the Concept's
        doc.undo()
        self.assertEqual(furnish.read_room(doc, guid).items, [])
        self.assertTrue(doc.concept.spaces["quarto1"].furnish)


if __name__ == "__main__":
    unittest.main()
