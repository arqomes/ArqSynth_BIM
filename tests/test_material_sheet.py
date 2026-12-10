"""0.695 — the materials' technical sheet (AutoFinishing §4, docs/ARQSYNTH_AUTOFINISHING.md §4.8): every field not
defined until the architect gives it; kept in the IFC beside the material; the quantities take the consumption and
the estimated cost from it only where it says, and say «not known» otherwise; the check says which materials of the
finishes have no sheet."""

import dataclasses
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

from arqbim.core.finish import material_sheet as ms  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, project_types  # noqa: E402


class Sheet(unittest.TestCase):

    def test_nothing_is_defined_until_given(self):
        self.assertEqual(ms.clean({}), ())
        self.assertEqual(ms.clean({"manufacturer": "  ", "price": None, "unit": ""}), ())
        self.assertEqual(ms.missing(()), ["kind", "unit", "price", "source"])
        self.assertTrue(all(value is None for value in ms.to_props(()).values()))
        self.assertIsNone(ms.consumption((), 10.0))
        self.assertEqual(ms.cost((), {"m2": 10.0}),
                         {"cost": None, "amount": None, "unit": None, "missing": "price"})
        for m in catalog.MATERIALS.values():        # (the catalogue's materials: no sheet made up for them)
            self.assertEqual(m.sheet, ())

    def test_values_are_checked(self):
        sheet = ms.clean({"kind": "produto", "manufacturer": "  Fábrica   X ", "price": "12,50", "coats": "2",
                          "unit": "m2"})
        self.assertEqual(ms.as_dict(sheet), {"kind": "produto", "manufacturer": "Fábrica X", "price": 12.5,
                                             "coats": 2, "unit": "m2"})
        for values, code in (({"price": "doze"}, "number"), ({"price": -1}, "number"), ({"yield": 0}, "number"),
                             ({"coats": 1.5}, "number"), ({"unit": "palmo"}, "choice"), ({"cor": "azul"}, "unknown"),
                             ({"description": "x" * 401}, "long")):
            with self.assertRaises(ms.SheetError) as caught:
                ms.clean(values)
            self.assertEqual(caught.exception.code, code)

    def test_kept_as_properties_and_read_back(self):
        sheet = ms.clean({"kind": "generico", "price": 4, "yield": 10, "yield_unit": "m2_l", "coats": 2,
                          "fire": "A1", "source": "Ficha do fabricante"})
        props = ms.to_props(sheet)
        self.assertEqual((props["PrecoUnitario"], props["ReacaoFogo"], props["Fabricante"]), (4.0, "A1", None))
        self.assertEqual(ms.from_props(props), sheet)
        self.assertEqual(ms.from_props({"PrecoUnitario": "x", "Unidade": "palmo", "Outra": 1}), ())

    def test_consumption_by_the_yield(self):
        paint = ms.clean({"yield": 10, "yield_unit": "m2_l", "coats": 2})
        self.assertEqual(ms.consumption(paint, 25.0), (5.0, "l", 2))
        self.assertEqual(ms.consumption(ms.clean({"yield": 1.5, "yield_unit": "kg_m2"}), 4.0), (6.0, "kg", 1))
        self.assertEqual(ms.consumption(ms.clean({"yield": 4, "yield_unit": "m2_kg"}), 8.0), (2.0, "kg", 1))
        amount, unit, coats = ms.consumption(ms.clean({"yield": 0.2, "yield_unit": "l_m2", "coats": 3}), 10.0)
        self.assertAlmostEqual(amount, 6.0, places=9)
        self.assertEqual((unit, coats), ("l", 3))
        self.assertIsNone(ms.consumption(ms.clean({"yield": 10}), 25.0))       # (a yield with no unit: none)

    def test_cost_by_the_unit_price(self):
        sheet = ms.clean({"price": 20, "unit": "m2"})
        self.assertEqual(ms.cost(sheet, {"m2": 3.5}), {"cost": 70.0, "amount": 3.5, "unit": "m2", "missing": None})
        self.assertEqual(ms.cost(ms.clean({"price": 20}), {"m2": 3.5})["missing"], "unit")
        self.assertEqual(ms.cost(ms.clean({"price": 20, "unit": "l"}), {"m2": 3.5})["missing"], "amount")


class Project(unittest.TestCase):

    def setUp(self):
        from tests.test_finish_doc import room_of, run
        self.run = run
        self.doc, self.room, _walls = room_of(3.2, 2.6, "Casa de banho")
        run(self.doc, "doc.furnish.rooms", {"bath": "duche"})
        run(self.doc, "doc.finish.rooms")

    def give(self, key, **values):
        old = next(m for m in project_types.materials(self.doc.ifc) if m.key == key) \
            if any(m.key == key for m in project_types.materials(self.doc.ifc)) else catalog.MATERIALS[key]
        bim.save_material(self.doc, dataclasses.replace(old, sheet=ms.clean(values)), old)

    def test_quantities_say_not_known_until_the_sheet_says(self):
        q = self.run(self.doc, "doc.finish.quantities").data
        rows = q["totals"] + q["layers"]
        self.assertTrue(rows)
        self.assertTrue(all(r["cost"]["cost"] is None and r["cost"]["missing"] == "price" for r in rows))
        self.assertIsNone(q["cost"])
        self.assertIn("yield_missing", q["notes"])
        self.assertNotIn("estimated_cost", q["notes"])

    def test_the_yield_and_the_price_give_consumption_and_cost(self):
        q = self.run(self.doc, "doc.finish.quantities").data
        paint = next(r for r in q["totals"] if r["seamless"])
        tile = next(r for r in q["totals"] if not r["seamless"])
        self.give(paint["material"], **{"yield": 10, "yield_unit": "m2_l", "coats": 2, "price": 8, "unit": "l"})
        self.give(tile["material"], **{"kind": "produto", "price": 20, "unit": "m2", "manufacturer": "Fábrica X"})
        q = self.run(self.doc, "doc.finish.quantities").data
        paint = next(r for r in q["totals"] if r["finish"] == paint["finish"])
        tile = next(r for r in q["totals"] if r["finish"] == tile["finish"])
        self.assertAlmostEqual(paint["consumption"]["amount"], paint["net"] * 2 / 10.0, places=6)
        self.assertEqual((paint["consumption"]["unit"], paint["consumption"]["coats"]), ("l", 2))
        self.assertAlmostEqual(paint["cost"]["cost"], paint["consumption"]["amount"] * 8, places=6)
        self.assertAlmostEqual(tile["cost"]["cost"], tile["buy"] * 20, places=6)
        self.assertIn("estimated_cost", q["notes"])
        self.assertAlmostEqual(q["cost"], sum(r["cost"]["cost"] for r in q["totals"] + q["layers"]
                                              if r["cost"]["cost"] is not None), places=6)
        from arqbim.ui import automation_panel  # noqa: F401  (the words, as the panel says them)
        from arqbim.i18n import t
        self.assertIn("custo estimado", t("auto.data.finish_q_cost", cost="1", amount="1", unit="m²"))

    def test_kept_in_the_ifc_and_undone(self):
        q = self.run(self.doc, "doc.finish.quantities").data
        key = next(r for r in q["totals"] if not r["seamless"])["material"]
        mark = self.doc.undo_mark()
        self.give(key, kind="produto", reference="REF-30x60", price=20, unit="m2", fire="A1",
                  source="Catálogo de 2026")
        spec = next(m for m in project_types.materials(self.doc.ifc) if m.key == key)
        self.assertEqual(ms.as_dict(spec.sheet)["reference"], "REF-30x60")
        path = os.path.join(tempfile.mkdtemp(), "ficha.ifc")
        self.doc.ifc.file.write(path)
        import ifcopenshell
        again = ifcopenshell.open(path)
        material = next(m for m in again.by_type("IfcMaterial") if project_types.material_key(m.Name) == key)
        self.assertEqual(ms.as_dict(project_types.read_material(material).sheet)["fire"], "A1")
        self.doc.undo()
        self.assertEqual(self.doc.undo_mark(), mark)
        self.assertFalse(any(m.key == key and m.sheet for m in project_types.materials(self.doc.ifc)))

    def test_the_check_says_which_materials_have_no_sheet(self):
        issues = [i for i in self.run(self.doc, "doc.finish.check").data["issues"]
                  if i["code"] == "material_unspecified"]
        keys = {i["data"]["material"] for i in issues}
        self.assertTrue(keys)
        self.assertIn("não tem ficha técnica", issues[0]["text"])
        first = sorted(keys)[0]
        self.give(first, source="Estudo prévio", kind="generico")
        left = {i["data"]["material"] for i in self.run(self.doc, "doc.finish.check").data["issues"]
                if i["code"] == "material_unspecified"}
        self.assertEqual(left, keys - {first})


if __name__ == "__main__":
    unittest.main()
