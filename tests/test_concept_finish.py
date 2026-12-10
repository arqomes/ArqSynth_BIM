"""0.700 — AutoFinishing's conceptual mode: the Concept's rooms given their finishes before any BIM is generated.

What is checked is the areas and where the finishes go, worked out apart from the engine: a bedroom of the Concept
with the general profile has a floor as large as the room between its walls, a skirting as long as its walls less
its door, a paint as large as its walls less the skirting and the openings; an accent wall takes the paint's place on
the side chosen only; a room given finishes has no floor of the study (0.663) under the profile's; the choices are
kept by the room, one undo step, saved; taken on to the BIM nothing is chosen again — the model's areas are set
beside the estimate, the profile and the accent wall are the ones chosen —, and a model that still has the study's
floor is not finished over it. Nothing here checks a material's performance."""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

from arqbim.core import covering_finishes as cf  # noqa: E402
from arqbim.core.concept import data  # noqa: E402
from arqbim.core.finish import profiles as pf  # noqa: E402
from arqbim.core.finish import zones as zn  # noqa: E402
from arqbim.model import concept_bim, concept_doc, concept_finish, concept_furnish, finish  # noqa: E402
from tests.test_concept_furnish import BED, codes, run, small  # noqa: E402


def bedroom_of(doc):
    return concept_furnish.read(doc.concept)["quarto"]


def heights(profile, height):
    """(the skirting's foot, its top, the paint's top) over the floor, from the catalogue's figures."""
    floor = cf.finish(profile.floor)
    base = float(floor.thickness) + float(floor.bed)
    paint = cf.finish(profile.ceiling)
    return base, base + cf.finish(profile.skirting).h, height - float(paint.thickness) - float(paint.bed)


class Estimate(unittest.TestCase):
    def test_a_bedroom_with_the_general_profile(self):
        doc = small()
        mark = doc.undo_mark()
        result = run(doc, "concept.finish")
        self.assertTrue(result.ok, result.message)
        self.assertEqual((sorted(result.changed), result.undo_steps, doc.undo_mark() - mark),
                         (["hall", "quarto"], 1, 1))
        self.assertEqual(doc.concept.spaces["quarto"].finish, {"profile": "geral"})
        said = next(r for r in result.data["rooms"] if r["room"] == "quarto")
        self.assertEqual((said["profile"], said["other_use"], said["notes"]), ("geral", False, []))
        room = bedroom_of(doc)
        profile = pf.PROFILES["geral"]
        self.assertAlmostEqual(said["floor"]["area"], room.area, places=3)
        self.assertEqual(said["floor"]["finish"], profile.floor)
        # the skirting: the walls' length less the door's width (the window is over it)
        perimeter = room.polygon.exterior.length
        door, = room.doors()
        window, = room.windows()
        skirting = next(r for r in said["areas"] if r["role"] == pf.SKIRTING)
        self.assertAlmostEqual(skirting["length"], perimeter - door.width, places=2)
        # the paint: from the skirting to the ceiling's finish, less the door over the skirting and the window
        base, foot, top = heights(profile, room.height)
        paint = next(r for r in said["areas"] if r["role"] == pf.ABOVE)
        wanted = perimeter * (top - foot) - door.width * (door.head - foot) - window.width * (window.head - window.sill)
        self.assertAlmostEqual(paint["net"], wanted, delta=0.01)      # (the heights to the mm, as the engine)
        self.assertAlmostEqual(said["walls"], paint["net"] + skirting["net"], places=3)
        ceiling = next(r for r in said["areas"] if r["role"] == pf.CEILING)
        self.assertAlmostEqual(ceiling["net"], room.area, places=3)
        self.assertEqual(said["dominant"]["finish"], "pintura_branca")
        # asked twice: nothing changes
        again = run(doc, "concept.finish")
        self.assertEqual((again.changed, again.undo_steps), ([], 0))

    def test_an_accent_wall_takes_the_paint_s_place_on_its_side_only(self):
        doc = small()
        self.assertTrue(run(doc, "concept.finish", {"uids": ["quarto"]}).ok)
        plain = concept_finish.survey(doc.concept)["quarto"]
        result = run(doc, "concept.finish", {"uids": ["quarto"], "accent": "papel_parede", "accent_side": "W"})
        self.assertTrue(result.ok, result.message)
        kept = doc.concept.spaces["quarto"].finish
        self.assertEqual(kept, {"profile": "geral", "accent": "papel_parede", "accent_side": "W"})
        said = concept_finish.survey(doc.concept)["quarto"]
        accent = said["accent"]
        self.assertEqual((accent["walls"], accent["wind"]), (1, "W"))
        (a, b), = accent["lines"]
        x0 = bedroom_of(doc).polygon.bounds[0]
        self.assertAlmostEqual(a[0], x0, places=6)       # (the west face of the room)
        self.assertAlmostEqual(b[0], x0, places=6)
        # the paper where the paint was: the walls as much as before, the paint less by the paper's area
        self.assertAlmostEqual(said["walls"], plain["walls"], places=3)
        paint = lambda s: sum(r["net"] for r in s["areas"] if r["finish"] == "pintura_branca" and r["role"] != "ceiling")
        self.assertAlmostEqual(paint(plain) - paint(said), accent["area"], places=3)
        room = bedroom_of(doc)
        on_west = [o for o in room.openings if abs(o.a[0] - x0) < 1e-6 and abs(o.b[0] - x0) < 1e-6]
        base, foot, top = heights(pf.PROFILES["geral"], room.height)
        length = abs(b[1] - a[1])
        wanted = length * (top - foot) - sum(abs(o.b[1] - o.a[1]) * (o.head - max(o.sill, foot)) for o in on_west)
        self.assertAlmostEqual(accent["area"], wanted, delta=0.01)
        # taken off: «none»
        self.assertTrue(run(doc, "concept.finish", {"uids": ["quarto"], "accent": "none"}).ok)
        self.assertEqual(doc.concept.spaces["quarto"].finish, {"profile": "geral"})

    def test_an_open_side_has_no_wall_finish(self):
        """The bedroom open to the corridor (a boundary with no wall): its east side gets no skirting nor paint —
        as the BIM, which finishes the walls only."""
        doc = small()
        self.assertTrue(run(doc, "concept.finish", {"uids": ["quarto"]}).ok)
        walled = concept_finish.survey(doc.concept)["quarto"]
        concept_doc.change(doc, "", lambda c: c.boundaries.__setitem__(data.pair_key("hall", "quarto"),
                                                                        data.BoundaryRule(kind="virtual")))
        opened = concept_finish.survey(doc.concept)["quarto"]
        self.assertIn("open_sides", opened["notes"])
        room = bedroom_of(doc)
        x0, y0, x1, y1 = room.polygon.bounds
        skirting = lambda s: next(r["length"] for r in s["areas"] if r["role"] == pf.SKIRTING)
        # (no wall there now: the room goes up to the line, and its east side, as long as the room is deep, is
        # neither skirted nor painted; the door that was in it is gone with the wall)
        self.assertAlmostEqual(skirting(opened), 2.0 * (x1 - x0) + (y1 - y0), places=2)
        self.assertLess(opened["walls"], walled["walls"])
        self.assertAlmostEqual(opened["floor"]["area"], room.area, places=3)

    def test_a_side_is_named_by_where_north_is(self):
        doc = small()
        self.assertEqual(concept_finish.side_wind(doc.concept, "N"), "N")
        self.assertEqual(concept_finish.side_wind(doc.concept, "W"), "W")
        concept_doc.change(doc, "", lambda c: setattr(c.site, "north", 0.0))     # (north along +x)
        self.assertEqual(concept_finish.side_wind(doc.concept, "E"), "N")
        self.assertEqual(concept_finish.side_wind(doc.concept, "N"), "W")

    def test_a_floor_of_its_own_and_the_study_s_floor_gives_way(self):
        doc = small()
        self.assertEqual(sorted(f.room for f in concept_bim.floors_of(doc.concept)[0]), ["hall", "quarto"])
        self.assertTrue(run(doc, "concept.finish", {"uids": ["quarto"], "floor": "soalho_carvalho"}).ok)
        said = concept_finish.survey(doc.concept)["quarto"]
        self.assertEqual((said["floor"]["finish"], said["floor"]["own"], said["floor"]["pattern"]),
                         ("soalho_carvalho", True, "reguas"))
        self.assertTrue(said["floor"]["colour"].startswith("#"))
        self.assertEqual([f.room for f in concept_bim.floors_of(doc.concept)[0]], ["hall"])
        self.assertTrue(run(doc, "concept.finish", {"uids": ["quarto"], "floor": "profile"}).ok)
        self.assertEqual(doc.concept.spaces["quarto"].finish, {"profile": "geral"})
        self.assertTrue(run(doc, "concept.finish.clear").ok)
        self.assertEqual(sorted(f.room for f in concept_bim.floors_of(doc.concept)[0]), ["hall", "quarto"])

    def test_refused_what_is_not_there(self):
        doc = small()
        for params in ({"profile": "nao_existe"}, {"floor": "nao_existe"}, {"accent": "papel_parede"},
                       {"uids": ["nao_existe"]}):
            result = run(doc, "concept.finish", params)
            self.assertFalse(result.ok, params)
        self.assertEqual(doc.concept.spaces["quarto"].finish, {})

    def test_said_to_the_validation(self):
        doc = small()
        self.assertTrue(run(doc, "concept.finish", {"uids": ["quarto"], "profile": "is_residencial"}).ok)
        issues = [i for i in run(doc, "concept.validate").data["issues"] if i["code"].startswith("finish_")]
        self.assertEqual([(i["code"], i["severity"]) for i in issues], [("finish_other_use", "info")])
        concept_doc.change(doc, "", lambda c: c.spaces["quarto"].finish.update(profile="nao_existe"))
        issues = [i for i in run(doc, "concept.validate").data["issues"] if i["code"].startswith("finish_")]
        self.assertEqual([(i["code"], i["severity"]) for i in issues], [("finish_profile_gone", "warning")])
        self.assertEqual(codes(run(doc, "concept.validate")), [])

    def test_kept_with_the_project(self):
        doc = small()
        before = data.to_dict(doc.concept)
        self.assertTrue(all("finish" not in s for s in before["spaces"]))
        self.assertTrue(run(doc, "concept.finish", {"accent": "tijolo_face_vista", "accent_side": "N"}).ok)
        again = data.from_dict(json.loads(json.dumps(data.to_dict(doc.concept))))
        self.assertEqual(again.spaces["quarto"].finish, doc.concept.spaces["quarto"].finish)
        doc.undo()
        self.assertEqual(doc.concept.spaces["quarto"].finish, {})


class Engine(unittest.TestCase):
    def test_which_way_a_wall_looks(self):
        west = zn.Stretch(0, (0.0, 4.0), (0.0, 0.0), 2.6)       # (anticlockwise round a room east of it)
        self.assertAlmostEqual(zn.looks(west), 180.0)
        profile = pf.with_options(pf.PROFILES["geral"], {"accent": "papel_parede", "accent_dir": 180.0})
        self.assertTrue(zn.is_accent(profile, west))
        self.assertFalse(zn.is_accent(profile, zn.Stretch(1, (0.0, 0.0), (3.0, 0.0), 2.6)))
        self.assertTrue(zn.is_accent(profile, zn.Stretch(2, (0.2, 4.0), (0.0, 0.0), 2.6)))     # (a little askew)
        self.assertEqual(pf.accented(profile).above, "papel_parede")
        whole = pf.with_options(pf.PROFILES["is_residencial"], {"mode": pf.TO_CEILING, "accent": "pedra_60x40",
                                                                "accent_dir": 0.0})
        self.assertEqual(pf.accented(whole).walls, "pedra_60x40")
        none = pf.with_options(profile, {"accent": pf.NONE, "accent_dir": 0.0})
        self.assertEqual((none.accent, none.accent_dir), ("", -1.0))


class ToTheModel(unittest.TestCase):
    def test_finished_in_the_model_with_nothing_chosen_again(self):
        doc = small()
        self.assertTrue(run(doc, "concept.finish", {"uids": ["quarto"], "floor": "soalho_carvalho",
                                                    "accent": "papel_parede", "accent_side": "W"}).ok)
        self.assertTrue(run(doc, "concept.generate").ok)
        self.assertNotIn("quarto#f", {k.source for k in doc.concept.links if k.kind == "floor"})
        result = run(doc, "concept.finish.to_bim")
        self.assertTrue(result.ok, result.message)
        said, = result.data["rooms"]
        self.assertEqual((said["room"], said["profile"], said["finished"], said["differs"]),
                         ("quarto", "geral", True, False))
        self.assertAlmostEqual(said["floor_model"], said["floor_estimate"], delta=0.02 * said["floor_estimate"])
        self.assertAlmostEqual(said["walls_model"], said["walls_estimate"], delta=0.05 * said["walls_estimate"])
        guid = said["bim"]
        kept = finish.room_stamp(doc, guid)
        self.assertEqual((kept["profile"], kept["options"].get("profile"), kept["options"].get("floor"),
                          kept["options"].get("accent")), ("geral", "geral", "soalho_carvalho", "papel_parede"))
        made = finish.existing(doc)[guid]
        papers = [m for m in made if m.finish == "papel_parede"]
        self.assertTrue(papers)
        x0 = doc.concept.frame.to_plan((0.0, 0.0))[0]
        for m in papers:                                # (on the west wall only)
            rect = m.stamp.get("rect") or ()
            if rect:
                self.assertAlmostEqual(rect[0], rect[2], places=2)
                self.assertLess(rect[0] - x0, 0.30)
        self.assertEqual(sum(1 for m in made if m.finish == "soalho_carvalho"), 1)
        # run again: nothing made twice
        again = run(doc, "concept.finish.to_bim")
        self.assertTrue(again.ok, again.message)
        self.assertEqual((again.created, again.removed), ([], []))

    def test_not_over_the_study_s_floor(self):
        doc = small()
        self.assertTrue(run(doc, "concept.generate").ok)
        self.assertIn("quarto#f", {k.source for k in doc.concept.links if k.kind == "floor"})
        self.assertTrue(run(doc, "concept.finish", {"uids": ["quarto"]}).ok)
        refused = run(doc, "concept.finish.to_bim")
        self.assertEqual((refused.ok, refused.error), (False, "precondition"))
        self.assertTrue(run(doc, "concept.generate").ok)        # (the study's floor gives way to the profile's)
        self.assertNotIn("quarto#f", {k.source for k in doc.concept.links if k.kind == "floor"
                                      and doc.ifc.by_guid(k.guid) is not None})
        result = run(doc, "concept.finish.to_bim")
        self.assertTrue(result.ok, result.message)
        self.assertEqual([r["room"] for r in result.data["rooms"]], ["quarto"])

    def test_the_accent_wall_asked_of_the_model_directly(self):
        doc = small()
        self.assertTrue(run(doc, "concept.finish", {"uids": ["quarto"]}).ok)
        self.assertTrue(run(doc, "concept.generate").ok)
        guid = concept_furnish.generated(doc)["quarto"]
        result = run(doc, "doc.finish.rooms", {"rooms": [guid], "accent": "papel_parede", "accent_side": "S"})
        self.assertTrue(result.ok, result.message)
        said, = result.data["rooms"]
        self.assertEqual((said["accent"]["walls"], said["accent"]["finish"]), (1, "papel_parede"))
        self.assertGreater(said["accent"]["area"], 1.0)
        refused = run(doc, "doc.finish.rooms", {"rooms": [guid], "accent": "papel_parede"})
        self.assertEqual((refused.ok, refused.error), (False, "invalid_params"))


if __name__ == "__main__":
    unittest.main()
