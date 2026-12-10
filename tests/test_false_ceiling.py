"""0.697 — AutoFinishing's false ceilings (docs/ARQSYNTH_AUTOFINISHING.md §4.10): a system and a height chosen (in
the profile, in its file or in the command), the program's own ceiling made under the slab, the walls' finishes
ending under it, its paint on it; run again, nothing doubled; what it meets — a beam, a light left over it, a window
whose head is over it, a ceiling made by hand — said and never moved; one that does not fit not made; measured;
locked, taken away, undone."""

import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

import ifcopenshell.util.element  # noqa: E402

from arqbim.core.finish import library as fl  # noqa: E402
from arqbim.core.finish import profiles as pf  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, finish  # noqa: E402
from tests.test_finish_doc import made, room_of, run  # noqa: E402

PAINT = "pintura_branca"


def ceilings(doc, room):
    return finish.existing_ceilings(doc).get(room, [])


def walls_top(doc, room):
    """The highest point of the room's wall finishes (world z)."""
    top = -1e9
    for m in made(doc, room):
        if m.stamp["role"] in (pf.FLOOR, pf.CEILING):
            continue
        mesh = doc.get(m.guid).mesh
        top = max(top, float(mesh.bounds()[1][2]))
    return top


class Profiles(unittest.TestCase):
    def test_a_system_and_its_height(self):
        base = pf.PROFILES["geral"]
        self.assertIsNone(base.false_height)
        chosen = pf.with_options(base, {"false_ceiling": "teto_modular_60"})
        self.assertEqual((chosen.false_ceiling, chosen.false_height), ("teto_modular_60", pf.FALSE_CEILING_HEIGHT))
        chosen = pf.with_options(chosen, {"ceiling_height": 2.35})
        self.assertAlmostEqual(chosen.false_height, 2.35)
        self.assertIsNone(pf.with_options(chosen, {"false_ceiling": pf.NONE}).false_height)
        self.assertIsNone(pf.with_options(base, {"false_ceiling": "nao_existe"}).false_height)

    def test_in_the_architects_file(self):
        form = fl.template()
        self.assertIn("teto_hidrofugo", form["_valores"]["tetos_falsos"])
        mine = dict(next(p for p in form["perfis"] if p["chave"] == "geral"), chave="quarto_teto",
                    funcoes=["quarto"], teto_falso="teto_gesso", altura_teto=2.4)
        profiles, _finishes = fl.parse({"formato": form["formato"], "versao": form["versao"], "perfis": [mine]})
        got = next(p for p in profiles if p.key == "quarto_teto")
        self.assertEqual((got.false_ceiling, got.ceiling_height), ("teto_gesso", 2.4))
        back = fl._profile_dict(got)
        self.assertEqual((back["teto_falso"], back["altura_teto"]), ("teto_gesso", 2.4))
        wrong = dict(mine, teto_falso="palha")
        with self.assertRaises(fl.ProfilesError) as raised:
            fl.parse({"formato": form["formato"], "versao": form["versao"], "perfis": [wrong]})
        self.assertIn("teto_falso", str(raised.exception.errors))


class Bedroom(unittest.TestCase):
    """A bedroom 4,00 × 3,00 m inside, a door (head 2,10) and a window (head 2,20)."""

    def setUp(self):
        self.doc, self.room, self.walls = room_of(4.2, 3.2, "Quarto")
        self.info = self.doc.ifc.space_info(self.room)
        self.level, self.height = float(self.info["level"]), float(self.info["height"])

    def finish(self, **options):
        return run(self.doc, "doc.finish.rooms", dict({"false_ceiling": "teto_gesso", "ceiling_height": 2.4},
                                                      **options))

    def test_made_under_the_slab_the_walls_end_under_it(self):
        doc, room = self.doc, self.room
        mark = doc.undo_mark()
        result = self.finish()
        self.assertEqual(doc.undo_mark() - mark, 1)
        found = ceilings(doc, room)
        self.assertEqual(len(found), 1)
        e = doc.ifc.by_guid(found[0].guid)
        params = doc.ifc.ceiling_params(found[0].guid)
        self.assertAlmostEqual(params["z"], self.level + 2.4, places=4)
        self.assertEqual(params["style"], "continuous")
        self.assertEqual(ifcopenshell.util.element.get_material(e).Name, catalog.MATERIALS["gesso"].name_pt)
        self.assertAlmostEqual(finish.ceiling_quantities(doc, found[0].guid)["area"], 4.0 * 3.0, delta=0.02)
        self.assertIn(found[0].guid, result.created)
        # the walls' finishes end under it (not at the slab), the ceiling's paint is on it — a board: paint only
        self.assertLessEqual(walls_top(doc, room), self.level + 2.4 + 1e-3)
        paint = [m for m in made(doc, room) if m.stamp["role"] == pf.CEILING]
        self.assertEqual([m.finish for m in paint], [PAINT])
        self.assertAlmostEqual(float(doc.get(paint[0].guid).mesh.bounds()[1][2]), self.level + 2.4, delta=0.005)
        told = result.data["rooms"][0]
        self.assertEqual((told["false_ceiling"]["state"], told["meets"]), ("new", []))
        self.assertAlmostEqual(told["false_ceiling"]["plenum"], self.height - 2.4 - 0.0125, places=4)
        self.assertIn("false_ceiling_support", told["notes"])
        words = ifcopenshell.util.element.get_psets(doc.ifc.by_guid(room))["Pset_SpaceCoveringRequirements"]
        self.assertTrue(words["CeilingCovering"].startswith(pf.CEILING_SYSTEMS["teto_gesso"].names[0]))
        # run again: nothing made twice
        again = self.finish()
        self.assertEqual((again.created, len(ceilings(doc, room))), ([], 1))
        self.assertEqual(again.data["rooms"][0]["false_ceiling"]["state"], "kept")
        # undone: no ceiling, no finish
        doc.undo()
        self.assertEqual((ceilings(doc, room), made(doc, room)), ([], []))

    def test_another_height_another_ceiling_and_none_back_to_the_slab(self):
        doc, room = self.doc, self.room
        self.finish()
        first = ceilings(doc, room)[0].guid
        self.finish(ceiling_height=2.3)
        found = ceilings(doc, room)
        self.assertEqual(len(found), 1)
        self.assertNotEqual(found[0].guid, first)
        self.assertAlmostEqual(doc.ifc.ceiling_params(found[0].guid)["z"], self.level + 2.3, places=4)
        self.assertLessEqual(walls_top(doc, room), self.level + 2.3 + 1e-3)
        # asked again with nothing said: it keeps what it was asked
        run(doc, "doc.finish.rooms", {"update": True})
        self.assertEqual([m.guid for m in ceilings(doc, room)], [found[0].guid])
        result = run(doc, "doc.finish.rooms", {"false_ceiling": "none"})
        self.assertEqual(ceilings(doc, room), [])
        self.assertIn(found[0].guid, result.removed)
        self.assertGreater(walls_top(doc, room), self.level + 2.4)        # (up to the slab again)

    def test_one_that_does_not_fit_is_not_made(self):
        doc, room = self.doc, self.room
        result = self.finish(ceiling_height=min(6.0, self.height + 0.1))
        self.assertEqual(ceilings(doc, room), [])
        told = result.data["rooms"][0]
        self.assertIsNone(told["false_ceiling"])
        self.assertEqual([m["code"] for m in told["meets"]], ["false_ceiling_high"])
        self.assertGreater(walls_top(doc, room), self.level + self.height - 0.1)

    def test_what_it_meets_is_said_never_moved(self):
        doc, room = self.doc, self.room
        beam = bim.add_beam(doc, np.array((0.1, 1.6, self.height)), np.array((4.1, 1.6, self.height)),
                            catalog.BY_KEY["viga_20x40"], self.height)
        light = bim.add_light(doc, (1.0, 1.0))
        bottom = float(doc.get(beam).mesh.bounds()[0][2])
        light_z = float(doc.get(light).mesh.bounds()[0][2])
        self.assertLess(bottom, self.level + 2.5)       # (the beam hangs under 2,50…
        self.assertGreater(light_z, self.level + 2.5125)  # …the light is over it)
        result = self.finish(ceiling_height=2.5)        # (the beam goes through it, the light is left over it)
        told = result.data["rooms"][0]
        codes = {m["code"]: m["elements"] for m in told["meets"]}
        self.assertEqual((codes.get("false_ceiling_crossing"), codes.get("false_ceiling_terminal")), ([beam], [light]))
        self.assertNotIn("false_ceiling_opening", codes)
        self.assertEqual(len(ceilings(doc, room)), 1)   # (made — and nothing else touched)
        self.assertAlmostEqual(float(doc.get(beam).mesh.bounds()[0][2]), bottom, places=6)
        self.assertEqual(result.data["meets"], 2)
        low = self.finish(ceiling_height=2.1)           # (under the window's head, 2,20; the beam and the light over)
        codes = {m["code"]: m["elements"] for m in low.data["rooms"][0]["meets"]}
        self.assertNotIn("false_ceiling_crossing", codes)
        self.assertIn("false_ceiling_opening", codes)
        self.finish(ceiling_height=2.5)
        check = run(doc, "doc.finish.check")
        found = {i["code"] for i in check.data["issues"]}
        self.assertTrue({"false_ceiling_crossing", "false_ceiling_terminal"} <= found)
        self.assertEqual(check.data["stale"], 0)

    def test_a_ceiling_made_by_hand_stays_alone(self):
        doc, room = self.doc, self.room
        bim.add_ceiling(doc, [(0.1, 0.1), (4.1, 0.1), (4.1, 3.1), (0.1, 3.1)], 2.5)
        result = self.finish()
        self.assertEqual(ceilings(doc, room), [])
        self.assertEqual([m["code"] for m in result.data["rooms"][0]["meets"]], ["false_ceiling_by_hand"])

    def test_modular_measured_locked_and_taken_away(self):
        doc, room = self.doc, self.room
        self.finish(false_ceiling="teto_modular_60")
        guid = ceilings(doc, room)[0].guid
        self.assertEqual(doc.ifc.ceiling_params(guid)["style"], "tiles")
        q = run(doc, "doc.finish.quantities").data
        row = next(r for r in q["ceilings"])
        self.assertEqual(row["finish"], "teto_modular_60")
        self.assertAlmostEqual(row["area"], 12.0, delta=0.05)
        self.assertAlmostEqual(row["perimeter"], 14.0, delta=0.05)
        self.assertEqual(row["whole"] + row["cut"], row["pieces"])
        self.assertGreaterEqual(row["pieces"], 12.0 / 0.36)
        self.assertAlmostEqual(row["buy"], row["pieces"] * 0.36, places=6)
        self.assertEqual(row["cost"]["cost"], None)     # (no sheet: no price — said, not guessed)
        # locked: it stays when the profile asks for none, and when the finishes are taken away
        run(doc, "doc.finish.lock", {"elements": [room], "locked": True})
        self.assertTrue(finish.locked(doc, guid))
        run(doc, "doc.finish.rooms", {"false_ceiling": "none"})
        self.assertEqual([m.guid for m in ceilings(doc, room)], [guid])
        run(doc, "doc.finish.lock", {"elements": [guid], "locked": False})
        cleared = run(doc, "doc.finish.clear")
        self.assertIn(guid, cleared.removed)
        self.assertEqual(ceilings(doc, room), [])

    def test_bad_values_refused(self):
        from arqbim.model import commands
        self.assertFalse(commands.run(self.doc, "doc.finish.rooms", {"false_ceiling": "palha"}).ok)
        self.assertFalse(commands.run(self.doc, "doc.finish.rooms", {"false_ceiling": "teto_gesso",
                                                                      "ceiling_height": 1.2}).ok)


if __name__ == "__main__":
    unittest.main()
