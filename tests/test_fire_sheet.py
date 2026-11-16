"""0.632 — fire safety: the model's data for the safety sheet (chapter D, step 5, of
docs/PLANO-RECURSOS-EM-FALTA.md): the risk category, the structure's fire resistance, the ways out — one document."""

import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, fire_sheet  # noqa: E402
from arqbim.model.document import Document  # noqa: E402


def house(country="PT"):
    from arqbim.verify import project
    doc = Document()
    spec = catalog.BY_KEY["parede_alv_20"]
    loop = bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0, 0), (10.0, 0, 0), (10.0, 6, 0), (0.0, 6, 0))], spec)
    south = next(g for g in loop if all(abs(p[1]) < 0.2 for p in doc.ifc.wall_axis(g)[:2]))
    bim.add_opening(doc, south, catalog.OPENING_BY_KEY["porta_90"], bim.wall_frame(doc, south), 2.0, 1)
    room = bim.add_room(doc, (5.0, 3.0), "Sala")
    column = bim.add_column(doc, np.array((5.0, 3.0, 0.0)), catalog.BY_KEY["pilar_20"])
    s = dict(project.settings(doc))
    s.update(country=country)
    doc.ifc.set_verify_settings(s)
    doc.revision = getattr(doc, "revision", 0) + 1
    return doc, room, column


class Sheet(unittest.TestCase):

    def test_empty(self):
        self.assertIsNone(fire_sheet.report_html(Document()))

    def test_data(self):
        doc, _room, _column = house()
        found = fire_sheet.data(doc)
        self.assertEqual((found["use"], found["category"], found["storeys"], found["below"]), ("habitacao", "1", 1, 0))
        self.assertEqual(found["height"], 0.0)
        kinds = {kind: (count, ok, short, none, asked) for kind, count, ok, short, none, asked in found["structure"]}
        self.assertEqual(kinds["column"], (1, 0, 0, 1, 30.0))               # (its fire rating not written yet)
        self.assertEqual(len(found["routes"]), 1)
        storey, room, length, ways, most, ok = found["routes"][0]
        self.assertEqual((room, ways, most, ok), ("Sala", 1, None, True))   # (a dwelling's room: nothing asked)
        self.assertGreater(length, 5.0)
        self.assertEqual(found["exits"], {storey: (1, 0)})

    def test_page(self):
        doc, _room, column = house()
        page = fire_sheet.report_html(doc, "0.632.0")
        for words in ("Segurança contra incêndio: dados do modelo", "não é a ficha de segurança oficial",
                      "I — Habitacional", "1.ª categoria", "Pilares", "R 30", "Caminhos de evacuação", "Sala",
                      "1 saída(s) para o exterior", "O que este documento não tem"):
            self.assertIn(words, page)
        self.assertIn("class='falha'", page)                                # (the column with no value)
        bim.set_property(doc, column, "Pset_ColumnCommon", "FireRating", "R 60")
        again = fire_sheet.data(doc)
        self.assertEqual({k: (ok, none) for k, _c, ok, _s, none, _a in again["structure"]}["column"], (1, 0))

    def test_shop_over_the_most(self):
        doc, room, _column = house()
        bim.set_room_use(doc, [room], "comercio")
        found = fire_sheet.data(doc)
        _storey, _room, length, _ways, most, ok = found["routes"][0]
        self.assertEqual(most, 15.0)
        self.assertEqual(ok, length <= 15.0)
        self.assertIn("15 m", fire_sheet.report_html(doc))

    def test_every_way_out_counted(self):
        doc, _room, _column = house()
        south = next(o.id for o in doc.objects.values() if o.ifc_class == "IfcWall"
                     and all(abs(p[1]) < 0.2 for p in doc.ifc.wall_axis(o.id)[:2]))
        bim.add_opening(doc, south, catalog.OPENING_BY_KEY["porta_90"], bim.wall_frame(doc, south), 8.0, 1)
        found = fire_sheet.data(doc)
        self.assertEqual(list(found["exits"].values()), [(2, 0)])           # (both doors, not only the nearest)
        self.assertEqual(found["routes"][0][3], 2)

    def test_another_country(self):
        doc, _room, _column = house("CV")
        found = fire_sheet.data(doc)
        self.assertEqual(found["structure"], [])                            # (no SCIE there: only the ways out)
        self.assertEqual(len(found["routes"]), 1)
        self.assertIsNotNone(fire_sheet.report_html(doc))


if __name__ == "__main__":
    unittest.main()
