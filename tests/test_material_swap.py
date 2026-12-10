"""0.696 — «Substituir materiais» (AutoFinishing §2): a material of the project replaced by another — the study's
generic paint by a product with its sheet — in the finishes only or in every element; what depends on it follows
(the finishes' layers and colours, the quantities and the cost from the new one's sheet, the check, the finishes
made afterwards); one undo step; nothing to do: no step."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

import ifcopenshell.util.element  # noqa: E402

from arqbim.core.finish import material_sheet as ms  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, commands, project_types  # noqa: E402
from arqbim.model.document import Document  # noqa: E402

PAINT_X = "Tinta Fábrica X"
BLOCK_Y = "Bloco Fábrica Y"


def refresh(doc):
    """The project's materials in the catalogue, as the window does after every change."""
    catalog.set_project(project_types.read(doc.ifc), project_types.materials(doc.ifc))


def new_material(doc, name, category, **sheet):
    bim.save_material(doc, catalog.MaterialSpec("m:" + name, name, name, category, (0.8, 0.8, 0.8),
                                                sheet=ms.clean(sheet)), None)
    refresh(doc)
    return project_types.material_key(name)


def layer_names(doc, guid):
    found = ifcopenshell.util.element.get_material(doc.ifc.by_guid(guid), should_skip_usage=True)
    if found is None:
        return []
    if found.is_a("IfcMaterialLayerSet"):
        return [layer.Material.Name for layer in found.MaterialLayers]
    return [found.Name]


class Swaps(unittest.TestCase):

    def tearDown(self):
        catalog.set_project(())

    def test_remembered_forgotten_and_chained(self):
        doc = Document()
        a, b, c = "tinta_branca", "reboco", "azulejo"
        doc.ifc.set_material_swap(a, b, "finishes")
        self.assertEqual(doc.ifc.material_swaps(), {a: (b, "finishes")})
        self.assertEqual((doc.ifc.swapped(a), doc.ifc.swapped(a, finishes=False), doc.ifc.swapped(c)), (b, a, c))
        doc.ifc.set_material_swap(b, c, "all")            # (what pointed at b now points at c)
        self.assertEqual(doc.ifc.material_swaps(), {a: (c, "finishes"), b: (c, "all")})
        doc.ifc.set_material_swap(c, b, "all")            # (b → c forgotten — nothing loops —, c → b kept)
        self.assertEqual(doc.ifc.material_swaps(), {a: (b, "finishes"), c: (b, "all")})
        doc.ifc.set_material_swap(b, a, "all")            # (a → b forgotten, what pointed at b points at a)
        self.assertEqual(doc.ifc.material_swaps(), {b: (a, "all"), c: (a, "all")})


class Project(unittest.TestCase):

    def setUp(self):
        from tests.test_finish_doc import room_of, run
        self.run = run
        self.doc, self.room, self.walls = room_of(3.2, 2.6, "Casa de banho")
        run(self.doc, "doc.furnish.rooms", {"bath": "duche"})
        run(self.doc, "doc.finish.rooms")
        self.paint = next(r for r in run(self.doc, "doc.finish.quantities").data["totals"] if r["seamless"])
        self.product = new_material(self.doc, PAINT_X, "paint", kind="produto", manufacturer="Fábrica X", price=8,
                                    unit="l", **{"yield": 10, "yield_unit": "m2_l", "coats": 2})

    def tearDown(self):
        catalog.set_project(())

    def painted(self):
        from arqbim.model import finish
        return [m.guid for m in finish.existing(self.doc).get(self.room, [])
                if self.doc.ifc.tiled_params(m.guid)["material"] in (self.paint["material"], self.product)]

    def test_the_paint_by_a_product_in_the_finishes(self):
        doc, old = self.doc, self.paint["material"]
        guids = self.painted()
        mark = doc.undo_mark()
        done = self.run(doc, "doc.material.replace", {"old": old, "new": PAINT_X, "where": "finishes"})
        self.assertEqual((doc.undo_mark() - mark, done.data["coverings"], done.data["elements"]),
                         (1, len(guids), 0))
        self.assertTrue(done.data["remembered"])
        for guid in guids:
            self.assertEqual(doc.ifc.tiled_params(guid)["material"], self.product)
            self.assertIn(PAINT_X, layer_names(doc, guid))
            self.assertNotIn(catalog.MATERIALS[old].name_pt, layer_names(doc, guid))
        # what depends on it: the quantities read the product's sheet, the check no longer asks for the old one's
        q = self.run(doc, "doc.finish.quantities").data
        row = next(r for r in q["totals"] if r["finish"] == self.paint["finish"])
        self.assertEqual(row["material"], self.product)
        self.assertAlmostEqual(row["consumption"]["amount"], row["net"] * 2 / 10.0, places=6)
        self.assertAlmostEqual(row["cost"]["cost"], row["consumption"]["amount"] * 8, places=6)
        missing = {i["data"]["material"] for i in self.run(doc, "doc.finish.check").data["issues"]
                   if i["code"] == "material_unspecified"}
        self.assertNotIn(self.product, missing)
        self.assertNotIn(old, missing)
        self.assertEqual(self.run(doc, "doc.finish.check").data["stale"], 0)     # (not «out of date»)
        # asked again: nothing to do, no step
        again = self.run(doc, "doc.material.replace", {"old": old, "new": PAINT_X, "where": "finishes"})
        self.assertEqual((again.data.get("nothing"), doc.undo_mark() - mark), (True, 1))
        # Ctrl+Z: as it was
        doc.undo()
        self.assertEqual((doc.undo_mark(), doc.ifc.material_swaps()), (mark, {}))
        self.assertTrue(all(doc.ifc.tiled_params(g)["material"] == old for g in guids))

    def test_finishes_made_afterwards_take_the_new_one(self):
        doc, old = self.doc, self.paint["material"]
        self.run(doc, "doc.material.replace", {"old": old, "new": self.product, "where": "finishes"})
        self.run(doc, "doc.finish.clear")
        self.assertEqual(self.painted(), [])
        self.run(doc, "doc.finish.rooms")
        made = self.painted()
        self.assertTrue(made)
        self.assertTrue(all(doc.ifc.tiled_params(g)["material"] == self.product for g in made))
        self.assertTrue(all(PAINT_X in layer_names(doc, g) for g in made))
        mark = doc.undo_mark()
        self.assertEqual((self.run(doc, "doc.finish.rooms").created, doc.undo_mark()), ([], mark))

    def test_in_every_element(self):
        doc = self.doc
        names = layer_names(doc, self.walls[0])
        old = project_types.material_key(next(n for n in names if n != catalog.MATERIALS["reboco"].name_pt))
        block = new_material(doc, BLOCK_Y, catalog.MATERIALS[old].category)
        mark = doc.undo_mark()
        done = self.run(doc, "doc.material.replace", {"old": catalog.MATERIALS[old].name_pt, "new": block})
        self.assertEqual((done.data["where"], done.data["elements"] >= 4, doc.undo_mark() - mark), ("all", True, 1))
        self.assertIn("new_unspecified", done.data["notes"])
        for wall in self.walls:
            self.assertIn(BLOCK_Y, layer_names(doc, wall))
        was = project_types.find_material(doc.ifc, catalog.MATERIALS[old])
        self.assertEqual(list(ifcopenshell.util.element.get_elements_by_material(doc.ifc.file, was)), [])
        # a wall of the same type made afterwards: the new block
        import numpy as np
        wall = bim.add_wall(doc, np.array((0.0, 5.0, 0.0)), np.array((3.0, 5.0, 0.0)), catalog.BY_KEY["parede_alv_20"])
        self.assertIn(BLOCK_Y, layer_names(doc, wall))
        while doc.undo_mark() > mark:
            doc.undo()
        self.assertNotIn(BLOCK_Y, layer_names(doc, self.walls[0]))
        self.assertEqual(doc.ifc.material_swaps(), {})

    def test_a_material_renamed_in_the_panel(self):
        """A material made, then renamed (as the Materials panel does: «Material novo» → its name): its colour's
        style is its own, whatever its name was — a finish of it is made (until 0.695 the style was looked for by
        the name and not found)."""
        import dataclasses
        doc, old = self.doc, self.paint["material"]
        first = new_material(doc, "Material novo", "paint")
        spec = catalog.MATERIALS[first]
        bim.save_material(doc, dataclasses.replace(spec, name_pt="Tinta Z", name_en="Tinta Z"), spec)
        refresh(doc)
        done = self.run(doc, "doc.material.replace", {"old": old, "new": "Tinta Z", "where": "finishes"})
        self.assertGreater(done.data["coverings"], 0)
        from arqbim.model import finish
        renamed = [m.guid for m in finish.existing(doc).get(self.room, [])
                   if "Tinta Z" in layer_names(doc, m.guid)]
        self.assertEqual(len(renamed), done.data["coverings"])

    def test_in_the_selected_room_now_only(self):
        doc, old = self.doc, self.paint["material"]
        done = self.run(doc, "doc.material.replace", {"old": old, "new": PAINT_X, "rooms": [self.room],
                                                      "selected": True})
        self.assertEqual((done.data["where"], done.data["remembered"], done.data["coverings"] > 0),
                         ("finishes", False, True))
        self.assertEqual(doc.ifc.material_swaps(), {})

    def test_preview_and_errors(self):
        doc, old = self.doc, self.paint["material"]
        mark = doc.undo_mark()
        seen = commands.run(doc, "doc.material.replace", {"old": old, "new": PAINT_X}, preview=True)
        self.assertTrue(seen.ok and seen.data["would_change"])
        self.assertEqual((doc.undo_mark(), doc.ifc.material_swaps()), (mark, {}))
        for params, words in (({"old": "kryptonite", "new": PAINT_X}, "kryptonite"),
                              ({"old": old, "new": old}, "por ele próprio"),
                              ({"old": old, "new": PAINT_X, "selected": True}, "Selecione")):
            failed = commands.run(doc, "doc.material.replace", params)
            self.assertFalse(failed.ok)
            self.assertIn(words, failed.message)
        self.assertEqual(doc.undo_mark(), mark)

    def test_the_materials_panel_and_the_automation(self):
        from PySide6 import QtWidgets
        from arqbim.ui import material_editor
        _app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        editor = material_editor.MaterialEditor(None, self.doc)
        editor.select(self.paint["material"])
        d = editor.replace_material(self.product, "finishes")
        self.assertEqual(d["new"], self.product)
        said = editor.used.text()
        self.assertIn("Substituir material", said)
        self.assertIn(PAINT_X, said)
        self.assertIn("revestimentos que se fizerem depois", said)
        from arqbim.core.automation import native
        flow = next(f for f in native.all_flows() if f.uid.endswith("substituir_materiais"))
        self.assertEqual(flow.category, "finishing")


if __name__ == "__main__":
    unittest.main()
