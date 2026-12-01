"""0.615 — design options (chapter E of docs/PLANO-RECURSOS-EM-FALTA.md): sets of options, the main one shown, the one
being edited instead, what is drawn going in it, accepting one."""

import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, drawings  # noqa: E402
from arqbim.model import design_options as opts  # noqa: E402
from arqbim.model.document import Document, read_file  # noqa: E402

WALL = catalog.BY_KEY["parede_alv_15"]


def wall(doc, x0, y0, x1, y1):
    return bim.add_wall(doc, np.array((x0, y0, 0.0)), np.array((x1, y1, 0.0)), WALL)


class Options(unittest.TestCase):

    def test_kitchen_open_or_closed(self):
        doc = Document()
        a = wall(doc, 0, 2, 3, 2)                               # (A: a wall closing the kitchen)
        made = opts.new_set(doc, "Cozinha", elements=[a])
        option_a, option_b = made
        sets = opts.sets(doc)
        self.assertEqual([(n, m) for _g, n, m, _e in sets["Cozinha"]], [("A", True), ("B", False)])
        self.assertEqual(opts.hidden(doc), set())               # (A main: shown; B empty)
        doc.active_option = option_b                            # (B edited: drawn into it)
        b = wall(doc, 0, 3, 2, 3)
        self.assertEqual(opts.option_of(doc, b), ("Cozinha", option_b))
        self.assertEqual(opts.hidden(doc), {a})                 # (B shown instead of A)
        doc.active_option = None
        self.assertEqual(opts.hidden(doc), {b})                 # (back to A)
        settings = doc.view_settings(("plan", doc.active_storey))    # (on paper too: B left out, A drawn)
        self.assertFalse(drawings._shown(doc, doc.get(b), settings))
        self.assertTrue(drawings._shown(doc, doc.get(a), settings))
        opts.make_main(doc, option_b)
        self.assertEqual(opts.hidden(doc), {a})
        with tempfile.TemporaryDirectory() as tmp:              # (kept in the IFC)
            path = os.path.join(tmp, "variantes.ifc")
            doc.save(path)
            again = Document()
            again.show_file(read_file(path))
            self.assertEqual(sorted(n for _g, n, _m, _e in opts.sets(again)["Cozinha"]), ["A", "B"])
        n = opts.accept(doc, option_b)
        self.assertEqual(n, 1)
        self.assertIsNone(doc.get(a))
        self.assertIsNotNone(doc.get(b))
        self.assertEqual(opts.sets(doc), {})
        doc.undo()                                              # (one step: A back, the set back)
        self.assertIsNotNone(doc.get(a))
        self.assertIn("Cozinha", opts.sets(doc))

    def test_hidden_for_each_option(self):
        """0.643: what a view of one option leaves out — its set's other options; the other sets show their main."""
        doc = Document()
        a = wall(doc, 0, 2, 3, 2)
        option_a, option_b = opts.new_set(doc, "Cozinha", elements=[a])
        b = wall(doc, 0, 3, 2, 3)
        opts.put_in(doc, [b], option_b)
        c = wall(doc, 5, 0, 5, 3)
        stair_a, stair_b = opts.new_set(doc, "Escada", elements=[c])
        d = wall(doc, 6, 0, 6, 3)
        opts.put_in(doc, [d], stair_b)
        self.assertEqual(opts.hidden_for(doc, option_a), {b, d})
        self.assertEqual(opts.hidden_for(doc, option_b), {a, d})
        self.assertEqual(opts.hidden_for(doc, stair_b), {b, c})
        self.assertEqual(opts.hidden_for(doc, option_a), opts.hidden(doc))      # (the main ones: as the views now)
        self.assertEqual(opts.hidden(doc), {b, d})                               # (asking did not change the views)

    def test_verification_of_each_option(self):
        """0.643: the Verifier's failures on each option's own elements — «B cumpre, A não»."""
        sys.path.insert(0, os.path.dirname(__file__))
        from test_verificacao import t2_house
        from arqbim.verify import project
        doc = Document()
        _rooms, walls = t2_house(doc)
        option_a, option_b = opts.new_set(doc, "Fachada", elements=[walls["outer"][1]])
        self.assertIsNone(opts.verification(doc))               # (no country chosen: nothing is checked)
        s = dict(project.settings(doc))
        s.update(country="PT", climate_winter="I1")
        doc.ifc.set_verify_settings(s)
        found = opts.verification(doc)
        self.assertEqual(set(found), {option_a, option_b})
        self.assertGreaterEqual(found[option_a][0], 1)          # (its outer wall: U 1,61 over the REH's 0,70)
        self.assertEqual(found[option_b], (0, 0))               # (empty: nothing of its own fails)

    def test_scenes_for_the_presentation(self):
        """0.644: a scene of the presentation for each option of a set, all with the same camera; each shows its
        option; what is sent to the Presentation hides, in every scene, the options it does not show."""
        import pylinalg as la
        from arqbim.model import presentation as pm
        from arqbim.model import presentation_export as pe
        doc = Document()
        a = wall(doc, 0, 2, 3, 2)
        option_a, option_b = opts.new_set(doc, "Cozinha", elements=[a])
        b = wall(doc, 0, 3, 2, 3)
        opts.put_in(doc, [b], option_b)

        def camera(eye):
            eye, focus = np.array(eye, dtype=float), np.array((1.5, 2.5, 1.0))
            back = (eye - focus) / np.linalg.norm(eye - focus)
            right = np.cross((0.0, 0.0, 1.0), back)
            right /= np.linalg.norm(right)
            turn = la.quat_from_mat(np.column_stack((right, np.cross(back, right), back)))
            return {"position": tuple(eye), "rotation": tuple(turn), "fov": 50.0, "width": 16.0, "height": 9.0,
                    "zoom": 1.0, "focus": focus}

        steps = len(doc._undo)
        keys = opts.make_scenes(doc, "Cozinha", camera((8.0, -6.0, 5.0)))
        self.assertEqual((len(keys), len(doc._undo)), (2, steps + 1))           # (one undo step)
        scenes = {s.key: s for s in pm.all_scenes(doc)}
        self.assertEqual([(scenes[k].name, scenes[k].option) for k in keys],
                         [("Cozinha — A", option_a), ("Cozinha — B", option_b)])
        self.assertEqual(opts.scenes_of(doc), {option_a: [keys[0]], option_b: [keys[1]]})
        views = [doc.view3d(k[len("vista_"):]) for k in keys]
        self.assertEqual(tuple(views[0].camera["position"]), tuple(views[1].camera["position"]))   # (the same framing)
        # again, from another place: the same scenes, their cameras brought there
        self.assertEqual(opts.make_scenes(doc, "Cozinha", camera((-6.0, -6.0, 4.0))), keys)
        self.assertEqual(len(doc.views3d), 2)
        self.assertAlmostEqual(doc.view3d(keys[1][len("vista_"):]).camera["position"][0], -6.0)
        # what is sent: the general view and A's scene hide B's wall; B's scene hides A's
        _gltf, _binary, description = pe.package(doc, "Casa")
        sent = {s["id"]: s["hiddenLayers"] for s in description["presentation"]["model3d"]["scenes"]}
        self.assertEqual(sent["bim_scene_" + keys[0]], ["bim_" + b])
        self.assertEqual(sent["bim_scene_" + keys[1]], ["bim_" + a])
        self.assertIn("bim_" + b, sent["bim_scene_geral"])
        self.assertNotIn("bim_" + a, sent["bim_scene_geral"])
        doc.undo()
        doc.undo()
        self.assertEqual(len(doc.views3d), 0)
        self.assertEqual(opts.scenes_of(doc), {})

    def test_tables(self):
        """0.616: the walls' schedule counts the main option only (as in professional BIM programs); «Variantes: comparação» each option's
        quantities side by side."""
        from arqbim.model import schedules
        doc = Document()
        common = wall(doc, 0, 0, 6, 0)
        a = wall(doc, 0, 2, 3, 2)
        option_a, option_b = opts.new_set(doc, "Cozinha", elements=[a])
        doc.active_option = option_b
        b1, b2 = wall(doc, 0, 3, 2, 3), wall(doc, 2, 3, 2, 5)
        doc.active_option = None
        walls = {r["guid"] for r in schedules.rows(doc, "walls")}
        self.assertEqual(walls, {common, a})                      # (B's not built: not counted)
        compare = {r["option_name"]: r for r in schedules.rows(doc, "options")}
        self.assertEqual(compare["★ A"]["count"], 1)
        self.assertEqual(compare["B"]["count"], 2)
        self.assertAlmostEqual(compare["B"]["length"], 4.0, delta=0.3)
        self.assertEqual(set(compare["B"]["guids"]), {b1, b2})
        self.assertGreater(schedules.counts(doc)["options"], 0)

    def test_put_and_take_out(self):
        doc = Document()
        a, b = wall(doc, 0, 0, 3, 0), wall(doc, 0, 4, 3, 4)
        option_a, option_b = opts.new_set(doc, "Escada")
        opts.put_in(doc, [a], option_a)
        opts.put_in(doc, [a, b], option_b)                      # (a moves from A to B)
        self.assertEqual(opts.option_of(doc, a), ("Escada", option_b))
        opts.take_out(doc, [a])
        self.assertIsNone(opts.option_of(doc, a))
        with self.assertRaises(ValueError):
            opts.new_set(doc, "Escada")                         # (a set of that name exists)


if __name__ == "__main__":
    unittest.main()
