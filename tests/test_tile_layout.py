"""0.698 — AutoTileLayout: where a tiled finish's pattern starts (docs/ARQSYNTH_AUTOFINISHING.md §4.11). The
choice alone (core/finish/tile_layout.py), with figures worked out by hand for 60 × 60 tiles with 3 mm joints; then
in a project: «Aplicar acabamentos» with a «Paginação», and «Comparar paginações»."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

from arqbim.core import covering_finishes as cf  # noqa: E402
from arqbim.core.finish import library as fl  # noqa: E402
from arqbim.core.finish import profiles as pf  # noqa: E402
from arqbim.core.finish import tile_layout as tlay  # noqa: E402
from arqbim.model import commands, finish  # noqa: E402
from tests.test_finish_doc import made, room_of, run  # noqa: E402

TILE = cf.finish("porcelanico_60x60").layout()          # 60 × 60, joint 3 mm (a cut piece: its cut less 1,5 mm)
HALF_JOINT = 0.0015


def rect(w, h):
    return [(0.0, 0.0), (w, 0.0), (w, h), (0.0, h)]


class Choice(unittest.TestCase):
    """A floor 3,10 × 2,45 m: 3,10 = 5 × 0,60 + 0,10; 2,45 = 4 × 0,60 + 0,05 — a 5 cm row is under the minimum cut."""

    def surface(self, **kw):
        return tlay.Surface(rect(3.1, 2.45), TILE, **kw)

    def test_symmetric(self):
        c = tlay.choose(self.surface(), "simetrica")
        # across: a joint on the middle — 2 pieces and 0,35 each side (a piece's middle there leaves 0,05: a
        # sliver); up: a piece's middle on the middle — 1 piece, 0,325 each side (a joint there leaves 0,025)
        self.assertAlmostEqual(c.option.symmetry, 0.0, places=9)
        self.assertAlmostEqual(c.option.origin[0] % 0.6, 0.35, places=6)
        self.assertAlmostEqual(c.option.origin[1] % 0.6, 0.325, places=6)
        self.assertAlmostEqual(c.option.narrowest, 0.325 - HALF_JOINT, places=6)
        self.assertEqual((c.option.whole, c.option.cut, c.restriction_met), (12, 18, True))

    def test_fewest_cuts_and_least_waste(self):
        c = tlay.choose(self.surface(), "cortes")
        # 6 columns (5 whole + 1 cut of 0,10) × 5 rows (3 whole, 2 cut: the 0,65 left split so neither is a sliver)
        self.assertEqual((c.option.whole, c.option.cut, c.option.narrow), (15, 15, 0))
        self.assertAlmostEqual(c.option.buy, 30 * 0.36, places=6)
        self.assertAlmostEqual(c.option.waste, 30 * 0.36 - c.option.laid, places=6)
        w = tlay.choose(self.surface(), "desperdicio")
        self.assertAlmostEqual(w.option.buy, 30 * 0.36, places=6)        # (no start needs fewer than 6 × 5)
        self.assertLessEqual(w.option.cut, 15)

    def test_no_cut_under_the_minimum_when_there_is_a_way(self):
        for priority in ("desperdicio", "cortes", "simetrica", "visual"):
            c = tlay.choose(self.surface(), priority)
            self.assertTrue(c.restriction_met, priority)
            self.assertGreaterEqual(c.option.narrowest, 0.05 - 1e-9, priority)
        # a minimum of 0,40: 3,10 leaves 0,10 or 0,70 to share — never two cuts of 0,40: none meets it, said
        c = tlay.choose(tlay.Surface(rect(3.1, 2.45), dict(TILE, min_cut=0.40)), "simetrica")
        self.assertFalse(c.restriction_met)

    def test_aligned_with_a_door_and_a_whole_row_at_its_threshold(self):
        door = tlay.Anchor("porta", (0.95, 0.0), (1.0, 0.0), "Porta", threshold=True)
        c = tlay.choose(tlay.Surface(rect(3.1, 2.4), TILE, anchors=[door]), "porta")
        self.assertEqual((c.option.aligned, c.option.sill, c.anchors), ({"porta": 1}, 1, 1))
        off = (0.95 - c.option.origin[0]) % 0.3                  # (the door's axis on a joint or a piece's middle)
        self.assertLess(min(off, 0.3 - off), 1e-6)
        self.assertAlmostEqual(c.option.origin[1] % 0.6, 0.0, places=6)  # (rows from the threshold: 4 whole rows)
        # no door: symmetric, said
        c = tlay.choose(tlay.Surface(rect(3.1, 2.4), TILE), "porta")
        self.assertEqual((c.used, c.anchors), ("simetrica", 0))

    def test_a_wall_only_along(self):
        basin = tlay.Anchor("equipamento", (0.8, 0.0), (1.0, 0.0), "Lavatório")
        s = tlay.Surface(rect(2.0, 2.1), TILE, anchors=[basin], fixed_v=0.0)
        c = tlay.choose(s, "equipamento")
        self.assertEqual(c.option.aligned, {"equipamento": 1})
        self.assertAlmostEqual(c.option.origin[1], 0.0, places=9)        # (the rows from the floor, as before)
        self.assertTrue(all(abs(o.origin[1]) < 1e-9 for o in s.options()))

    def test_compared_and_a_seamless_finish(self):
        all_ = tlay.compare(self.surface())
        self.assertEqual(set(all_), set(tlay.PRIORITIES) - {tlay.CONTINUITY})
        paint = tlay.Surface(rect(3.0, 2.4), cf.finish("pintura_branca").layout())
        self.assertIsNone(tlay.choose(paint, "simetrica"))
        self.assertIsNone(tlay.choose(self.surface(), tlay.CONTINUITY))


class Profiles(unittest.TestCase):
    def test_option_and_file(self):
        base = pf.PROFILES["geral"]
        self.assertEqual(pf.with_options(base, {"layout": "simetrica"}).layout, "simetrica")
        self.assertEqual(pf.with_options(pf.with_options(base, {"layout": "simetrica"}),
                                         {"layout": "continuidade"}).layout, "")
        form = fl.template()
        self.assertIn("visual", form["_valores"]["paginacoes"])
        mine = dict(next(p for p in form["perfis"] if p["chave"] == "geral"), chave="quarto_sim",
                    funcoes=["quarto"], paginacao="porta")
        profiles, _f = fl.parse({"formato": form["formato"], "versao": form["versao"], "perfis": [mine]})
        got = next(p for p in profiles if p.key == "quarto_sim")
        self.assertEqual((got.layout, fl._profile_dict(got)["paginacao"]), ("porta", "porta"))
        with self.assertRaises(fl.ProfilesError):
            fl.parse({"formato": form["formato"], "versao": form["versao"],
                      "perfis": [dict(mine, paginacao="ao_calhas")]})


class Bathroom(unittest.TestCase):
    """A bathroom 3,10 × 2,55 inside (not whole tiles: the corner start is not the symmetric one), a door in the south
    wall, furnished (a shower)."""

    def setUp(self):
        self.doc, self.room, self.walls = room_of(3.3, 2.75, "Casa de banho")
        run(self.doc, "doc.furnish.rooms", {"bath": "duche"})

    def floor(self):
        return next(m for m in made(self.doc, self.room) if m.stamp["role"] == pf.FLOOR)

    def test_applied_with_a_priority_kept_and_undone(self):
        doc, room = self.doc, self.room
        run(doc, "doc.finish.rooms")
        before = self.floor().stamp.get("datum")
        result = run(doc, "doc.finish.rooms", {"layout": "simetrica"})
        tiling = result.data["rooms"][0]["tiling"]
        self.assertEqual((tiling["priority"], round(tiling["floor"]["symmetry"], 6), tiling["floor"]["restriction_met"]),
                         ("simetrica", 0.0, True))
        datum = self.floor().stamp["datum"]
        self.assertNotEqual(datum, before)
        origin = tiling["floor"]["origin"]
        self.assertAlmostEqual(datum[0], origin[0], places=3)
        self.assertAlmostEqual(datum[1], origin[1], places=3)
        # the room's middle (1,65; 1,375) on a joint or a piece's middle, both ways
        for mid, start in ((1.65, datum[0]), (1.375, datum[1])):
            off = (mid - start) % 0.3
            self.assertLess(min(off, 0.3 - off), 2e-3)
        mark = doc.undo_mark()
        again = run(doc, "doc.finish.rooms")                        # (kept: asked again, the same)
        self.assertEqual((again.created, doc.undo_mark()), ([], mark))
        self.assertEqual(again.data["rooms"][0]["tiling"]["priority"], "simetrica")
        doc.undo()
        self.assertEqual(self.floor().stamp.get("datum"), before)

    def test_walls_aligned_with_the_equipment(self):
        result = run(self.doc, "doc.finish.rooms", {"layout": "equipamento", "mode": "ceiling"})
        tiling = result.data["rooms"][0]["tiling"]
        self.assertGreaterEqual(tiling["walls"], 1)
        self.assertGreaterEqual(tiling["walls_aligned"], 1)
        walls = [m for m in made(self.doc, self.room) if m.stamp["role"] == pf.WALLS]
        self.assertTrue(walls)

    def test_compared_without_changing_anything(self):
        doc = self.doc
        run(doc, "doc.finish.rooms")
        mark = doc.undo_mark()
        result = run(doc, "doc.finish.tiling")
        self.assertEqual(doc.undo_mark(), mark)
        room = result.data["rooms"][0]
        self.assertEqual(room["finish"], "porcelanico_60x60")
        self.assertEqual([r["priority"] for r in room["options"]], list(tlay.PRIORITIES))
        self.assertEqual(room["anchors"]["porta"], 1)
        by = {r["priority"]: r for r in room["options"]}
        self.assertLessEqual(by["cortes"]["cut"], min(r["cut"] for r in room["options"] if r.get("narrow") == 0))
        self.assertEqual(by["porta"]["aligned"].get("porta"), 1)

    def test_bad_value_refused(self):
        self.assertFalse(commands.run(self.doc, "doc.finish.rooms", {"layout": "ao_calhas"}).ok)


if __name__ == "__main__":
    unittest.main()
