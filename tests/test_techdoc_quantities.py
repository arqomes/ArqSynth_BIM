"""0.711 — the quantities the specification book did not have (docs/ARQSYNTH_AUTODETAILS_AUTOSPEC.md §71): the
plaster by the walls' plastered faces (length × height a face with plaster in the wall's layers), the reinforced
concrete by the slabs (area in plan × the concrete's thickness), the columns (their section's own area × height)
and the concrete walls (length × height × the concrete's thickness), the skirtings by their length as laid. Each
with how it was measured; a steel column has no concrete; what is not read is said not measured, never guessed."""

import math
import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

from arqbim.core.techdoc import junctions as jn  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, techdoc  # noqa: E402
from test_techdoc_doc import house, run  # noqa: E402

BOOK = "caderno_encargos"
PLASTER = jn.Layer("reboco", "Reboco", 0.02, "finish1", "plaster")
BLOCK = jn.Layer("bloco", "Bloco", 0.15, "structure", "brick")
CONCRETE = jn.Layer("concreto", "Betão", 0.20, "structure", "concrete")


def rows_of(table):
    return {r[0]: r[1] for r in table["rows"][1:]}


class Rules(unittest.TestCase):
    def test_the_concrete_of_an_element(self):
        self.assertEqual(techdoc._concrete((), 0.25), 0.25)                 # (no layers read: its whole thickness)
        self.assertEqual(techdoc._concrete((PLASTER, CONCRETE, PLASTER), 0.24), 0.20)
        self.assertIsNone(techdoc._concrete((PLASTER, BLOCK), 0.17))          # (read, and none of concrete)

    def test_the_plastered_faces(self):
        def wall(layers):
            return jn.Wall("w", "", "", (0, 0), (5, 0), 0.2, 0.0, 3.0, layers)
        self.assertEqual(techdoc._plastered_sides(wall((PLASTER, BLOCK, PLASTER))), 2)
        self.assertEqual(techdoc._plastered_sides(wall((BLOCK, PLASTER))), 1)
        self.assertEqual(techdoc._plastered_sides(wall((BLOCK,))), 0)
        self.assertEqual(techdoc._plastered_sides(wall(())), 0)


class Measured(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, cls.outer, cls.inner, _window = house()
        doc = cls.doc
        cls.round = bim.add_column(doc, np.array((2.0, 2.0, 0.0)), catalog.BY_KEY["pilar_circ_30"], height=2.8)
        cls.steel = bim.add_column(doc, np.array((6.0, 2.0, 0.0)), catalog.BY_KEY["pilar_heb200"], height=2.8)
        cls.concrete = bim.add_wall(doc, np.array((10.0, 0, 0)), np.array((10.0, 5.0, 0)),
                                    catalog.BY_KEY["parede_betao_20"])
        run(doc, "doc.finish.rooms", {"false_ceiling": "teto_gesso", "ceiling_height": 2.4})
        cls.reading = techdoc.read(doc)
        cls.articles = {a["spec"]: a for a in techdoc.caderno_facts(doc)["_articles"]}
        run(doc, "doc.spec.generate", {"document": BOOK})
        cls.book = techdoc.state(doc)["documents"][BOOK]["current"]

    def article(self, spec):
        return rows_of(next(b for b in self.book["blocks"] if b["kind"] == "table" and b.get("clause") == spec))

    def quantity(self, spec, how):
        return dict(self.articles[spec]["quantities"]).get(how)

    def test_the_concrete(self):
        slabs = sum(techdoc._area([s.outline]) * (s.top - s.bottom) for s in self.reading.slabs)
        self.assertAlmostEqual(self.quantity("betao_armado", "concrete_slabs"), round(slabs, 2), places=2)
        column = next(c for c in self.reading.columns if c.guid == self.round)
        self.assertAlmostEqual(self.quantity("betao_armado", "concrete_columns"),
                               round(math.pi * 0.15 ** 2 * (column.top - column.base), 2), places=2)
        wall = next(w for w in self.reading.walls if w.guid == self.concrete)
        self.assertAlmostEqual(self.quantity("betao_armado", "concrete_walls"),
                               round(wall.length * (wall.top - wall.base) * 0.20, 2), places=2)
        guids = set(self.articles["betao_armado"]["guids"])
        self.assertIn(self.round, guids)
        self.assertNotIn(self.steel, guids)                    # (a steel column: no concrete of its own)
        self.assertEqual(self.articles["betao_armado"]["unmeasured"], 0)
        text = self.article("betao_armado")["Medição no modelo"]
        for words in ("m³ — lajes", "m³ — pilares: secção × altura", "m³ — paredes de betão"):
            self.assertIn(words, text)

    def test_the_plaster(self):
        plastered = [w for w in self.reading.walls if w.system in ("parede_dupla", "alvenaria_bloco")]
        area = sum(w.length * (w.top - w.base) * 2 for w in plastered)   # (both faces plastered)
        self.assertAlmostEqual(self.quantity("reboco", "plaster_walls"), round(area, 2), places=2)
        self.assertNotIn(self.concrete, self.articles["reboco"]["guids"])   # (a bare concrete wall: no plaster)
        self.assertIn("sem descontar os vãos", self.article("reboco")["Medição no modelo"])

    def test_the_skirtings(self):
        from arqbim.core import covering_finishes as cf
        skirtings = [f for f in self.reading.finishes if f.role == "skirting"]
        self.assertTrue(skirtings)
        length = sum(float(self.doc.ifc.tiled_face(f.guid)[1].area) / cf.finish(f.finish).h for f in skirtings)
        self.assertAlmostEqual(self.quantity("rodape", "skirting_length"), round(length, 2), places=2)
        self.assertGreater(length, 10.0)
        row = self.article("rodape")
        self.assertEqual(row["Unidade de medição"], "m")
        self.assertIn("comprimento dos rodapés colocados", row["Medição no modelo"])

    def test_nothing_left_to_measure_in_the_house(self):
        for spec in ("reboco", "betao_armado", "rodape"):
            self.assertNotEqual(self.article(spec)["Medição no modelo"], "[por medir]", spec)

    def test_the_book_goes_out_of_date_when_a_quantity_changes(self):
        doc, _outer, _inner, _window = house()
        run(doc, "doc.spec.generate", {"document": BOOK})
        self.assertFalse([f for f in run(doc, "doc.spec.check").data["findings"]
                          if f["document"] == BOOK and f["code"] == "stale"])
        bim.add_column(doc, np.array((2.0, 2.0, 0.0)), catalog.BY_KEY["pilar_30"], height=2.8)
        self.assertTrue([f for f in run(doc, "doc.spec.check").data["findings"]
                         if f["document"] == BOOK and f["code"] == "stale"])


if __name__ == "__main__":
    unittest.main()
