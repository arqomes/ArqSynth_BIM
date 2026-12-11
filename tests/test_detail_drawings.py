"""0.702 — AutoDetails draws its details (docs/ARQSYNTH_AUTODETAILS_AUTOSPEC.md §8): each detail of the register a
detail view cut from the model at its junction — the layers hatched and named «material — mm», their thicknesses in
cm, the notes «to specify / to decide / generated, not approved» — laid on the sheets «Pormenores construtivos NN»,
several to a sheet; one undo step; run again, nothing to do; a detail whose construction left the model drawn no
more. The register itself: tests/test_techdoc_doc.py."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

from arqbim.core.automation import native  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import automation, bim, commands, drawings, techdoc  # noqa: E402
from arqbim.model import detail_drawings as dd  # noqa: E402
from test_techdoc_doc import house, run  # noqa: E402


def drawn_house():
    doc, outer, inner, window = house()
    run(doc, "doc.techdoc.configure", {"phase": "execucao"})
    run(doc, "doc.details.register")
    return doc, outer, inner, window


def ours(doc):
    return [d for d in doc.details if tuple(d.parent)[:1] == (dd.KIND,)]


class Drawings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, cls.outer, cls.inner, cls.window = drawn_house()
        cls.data = run(cls.doc, "doc.details.draw").data
        cls.drawn = {}
        for view in ours(cls.doc):
            key = tuple(view.parent)[1]
            cls.drawn[techdoc.state(cls.doc)["details"][key]["kind"]] = drawings.of_view(
                cls.doc, dd.KIND, key, view.name)

    def test_every_detail_of_the_register_drawn_on_sheets(self):
        register = techdoc.state(self.doc)["details"]
        self.assertEqual(len(self.data["details"]), len(register))
        self.assertEqual(len(ours(self.doc)), len(register))
        sheets = [s for s in self.doc.sheets if s.name.startswith("Pormenores construtivos ")]
        self.assertEqual([s.name for s in sheets], self.data["sheets"])
        self.assertLess(len(sheets), len(register))              # (several details to a sheet)
        placed = [p.ref for s in sheets for p in s.views if p.kind == "detail"]
        self.assertEqual(sorted(placed), sorted(v.uid for v in ours(self.doc)))
        names = [v.name for v in ours(self.doc)]
        self.assertTrue(all(n.startswith("DET-ARQ-") for n in names), names)
        self.assertIn("desenhado", self.data["words"])

    def test_each_kind_cut_with_its_layers_named(self):
        for kind in ("wall_type", "wall_wall", "window_jamb", "window_head", "window_sill", "wall_ground",
                     "roof_edge", "wet_room"):
            out = self.drawn[kind]
            self.assertIsNotNone(out, kind)
            self.assertTrue(out.fills, kind)                     # (the cut, hatched)
            self.assertTrue(out.detail_labels, kind)
        sill = self.drawn["window_sill"]
        self.assertIn("Poliestireno extrudido (XPS) — 40 mm", sill.detail_labels)
        self.assertTrue(any("perfil por definir" in x for x in sill.detail_labels))   # (the frame: not invented)
        chain = [d for d in sill.dims if (d[6] or {}).get("chain") == "layers"]
        self.assertEqual(sorted(d[4] for d in chain), sorted(["1,5", "11", "4", "15", "2"]))
        texts = [a[3] for a in sill.annotations if a[0] == "text"]
        self.assertTrue(any("Não aprovado" in x for x in texts))
        self.assertTrue(any(x.startswith("A especificar") for x in texts))
        wall = self.drawn["wall_type"]                           # (the build-up away from junctions: its own layers)
        self.assertLessEqual(len(wall.detail_labels), 5)

    def test_again_nothing_to_do_and_one_undo_step(self):
        doc, _outer, _inner, _window = drawn_house()
        steps = doc.undo_mark()
        first = run(doc, "doc.details.draw").data
        self.assertEqual(doc.undo_mark(), steps + 1)
        again = run(doc, "doc.details.draw").data
        self.assertEqual((again["details"], again["sheets"], again["placed"]), ([], [], 0))
        self.assertEqual(doc.undo_mark(), steps + 1)
        self.assertIn("em dia", again["words"])
        doc.undo()
        self.assertEqual(ours(doc), [])
        self.assertFalse([s for s in doc.sheets if s.name in first["sheets"]])
        doc.redo()
        self.assertEqual(len(ours(doc)), len(first["details"]))

    def test_none_on_the_list(self):
        doc, _outer, _inner, _window = house()
        data = run(doc, "doc.details.draw").data
        self.assertEqual((data["details"], data["sheets"]), ([], []))
        self.assertIn("Gerar a lista", data["words"])

    def test_a_construction_gone_drawn_no_more(self):
        doc, _outer, inner, _window = drawn_house()
        run(doc, "doc.details.draw")
        bim.set_type(doc, inner, catalog.BY_KEY["parede_alv_20"])
        run(doc, "doc.details.register")
        stale = [k for k, e in techdoc.state(doc)["details"].items() if e["state"] == "desatualizado"]
        self.assertTrue(stale)
        for key in stale:
            self.assertIsNone(dd.drawing(doc, key, "x"))
        again = run(doc, "doc.details.draw").data
        self.assertTrue(again["details"])                        # (the new ones drawn, the old views kept)
        self.assertTrue(all((dd.KIND, k) in {tuple(v.parent) for v in ours(doc)} for k in stale))

    def test_the_windows_own_names_and_keys(self):
        """The real window's code for sheets: each detail named by its number and designation, its drawing kept
        by a key that holds its rectangle and scale."""
        from PySide6 import QtWidgets
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        from arqbim.ui.main_window import MainWindow

        class Window:
            view_label = MainWindow.view_label
            drawing_key = MainWindow.drawing_key

            def __init__(self, doc):
                self.doc = doc

        win = Window(self.doc)
        for view in ours(self.doc):
            self.assertEqual(win.view_label("detail", view.uid), view.name)
            key = win.drawing_key("detail", view.uid)
            self.assertEqual(key[:4], ("detail", view.uid, tuple(view.rect), view.scale))
            self.assertIn(dd.KIND, key)

    def test_as_an_automation(self):
        doc, _outer, _inner, _window = drawn_house()
        ran = automation.run(doc, native.get("desenhar_pormenores"), {})
        self.assertEqual(ran.state, "done")
        self.assertTrue(ours(doc))
        self.assertFalse(commands.get("doc.details.draw").external)


if __name__ == "__main__":
    unittest.main()
