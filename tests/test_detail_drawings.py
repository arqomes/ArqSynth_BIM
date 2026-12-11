"""0.702 — AutoDetails draws its details (docs/ARQSYNTH_AUTODETAILS_AUTOSPEC.md §8): each detail of the register a
detail view cut from the model at its junction — the layers hatched and named «material — mm», their thicknesses in
cm, the notes «to specify / to decide / generated, not approved» — laid on the sheets «Pormenores construtivos NN»,
several to a sheet; one undo step; run again, nothing to do; a detail whose construction left the model drawn no
more. The register itself: tests/test_techdoc_doc.py."""

import os
import sys
import tempfile
import unittest

import numpy as np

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

    def test_the_components_drawn_as_schemes(self):
        """(0.703) What the template adds to the model drawn where the cut shows it goes, labelled «esquema, por
        especificar», never dimensioned; what it cannot place, written."""
        expect = {"window_sill": {"selagem", "peitoril"}, "window_head": {"selagem", "verga"},
                  "window_jamb": {"selagem", "fixacao"}, "roof_edge": {"impermeabilizacao", "rufo", "isolamento"},
                  "wall_ground": {"corte_capilaridade"}, "wet_room": {"impermeabilizacao", "banda"},
                  "door_threshold": {"soleira"}}
        for kind, parts in expect.items():
            self.assertEqual(set(self.drawn[kind].detail_parts), parts, kind)
        sill = self.drawn["window_sill"]
        schemes = [x for x in sill.detail_labels if x.endswith("— esquema, por especificar")]
        self.assertEqual(len(schemes), 2)
        chain = [d for d in sill.dims if (d[6] or {}).get("chain") == "layers"]
        self.assertEqual(len(chain), len(sill.dims))             # (no size given to a scheme)
        texts = [a[3] for a in sill.annotations if a[0] == "text" and not a[1]]
        self.assertTrue(any(x.startswith("Em esquema, sem medidas") and "Peitoril" in x for x in texts))
        self.assertTrue(any(x.startswith("A especificar") and "Drenagem do caixilho" in x for x in texts))
        # (the outside of the south wall is to the drawing's right: the sill board there)
        leader = next(a for a in sill.annotations if a[0] == "text" and a[3].startswith("Peitoril"))
        self.assertGreater(float(leader[1][0][0][0][0]), 0.0)
        # (the door: the frame's seal could not be placed — written, in the same row: no row more than planned)
        door = [a[3] for a in self.drawn["door_threshold"].annotations if a[0] == "text" and not a[1]]
        self.assertTrue(any("Soleira" in x and "Selagem perimetral do caixilho" in x for x in door))
        self.assertEqual(self.drawn["wall_type"].detail_parts, [])

    def test_the_callouts_in_plan_and_section(self):
        """(0.703) Each detail's callout: in the storey's plan the details cut horizontally at their places; in a
        section along the south wall through the window, its sill and head, the ground, the roof's edge."""
        import numpy as np
        storey = sorted(self.doc.storeys(), key=lambda s: s[2])[0][0]
        plan = drawings.of_view(self.doc, "plan", storey, "Planta")
        tags = sorted(tag for _r, tag in plan.callouts)
        names = {dd.tag_of(v): techdoc.state(self.doc)["details"][tuple(v.parent)[1]]["kind"] for v in ours(self.doc)}
        kinds = {names[t] for t in tags}
        self.assertTrue({"wall_wall", "window_jamb", "wall_type"} <= kinds, kinds)
        self.assertFalse(kinds & {"window_sill", "window_head", "wall_ground"})
        self.assertEqual(sum(1 for t in tags if names[t] == "wall_wall" and t == min(
            x for x in tags if names[x] == "wall_wall")), 4)       # (the four corners)
        doc = self.doc
        index = doc.add_section(np.array((2.6, 0.0, 1.0)), np.array((1.0, 0.0, 0.0)))
        try:
            name = doc.sections[index].name
            section = drawings.of_view(doc, "section", name, name)
            kinds = {names[tag] for _r, tag in section.callouts}
            self.assertTrue({"window_sill", "window_head", "wall_ground", "roof_edge"} <= kinds, kinds)
            self.assertNotIn("window_jamb", kinds)
            heads = [(r[2], r[3]) for r, _t in section.callouts]
            for k, a in enumerate(heads):                        # (no two heads on one another)
                for b in heads[k + 1:]:
                    self.assertFalse(abs(a[0] - b[0]) < 0.3 and abs(a[1] - b[1]) < 0.3, (a, b))
        finally:
            doc.undo()

    def test_the_callouts_in_an_elevation(self):
        """(0.704) The south elevation calls the window's head and sill at the window, the ground, slab and roof edge
        details once on the wall; nothing cut horizontally; the north elevation not the south wall's window."""
        names = {dd.tag_of(v): techdoc.state(self.doc)["details"][tuple(v.parent)[1]]["kind"] for v in ours(self.doc)}
        south = drawings.of_view(self.doc, "elevation", "S", "Alçado Sul")
        kinds = [names[tag] for _r, tag in south.callouts]
        self.assertTrue({"window_sill", "window_head", "wall_ground", "roof_edge"} <= set(kinds), kinds)
        self.assertEqual(kinds.count("wall_ground"), 1)
        self.assertFalse(set(kinds) & {"wall_type", "wall_wall", "window_jamb", "wet_room"})
        sill = next(r for r, tag in south.callouts if names[tag] == "window_sill")
        head = next(r for r, tag in south.callouts if names[tag] == "window_head")
        self.assertAlmostEqual((sill[0] + sill[2]) / 2, (head[0] + head[2]) / 2, places=3)   # (one above the other)
        self.assertLess(sill[3], head[3])
        north = drawings.of_view(self.doc, "elevation", "N", "Alçado Norte")
        self.assertFalse({names[tag] for _r, tag in north.callouts} & {"window_sill", "window_head"})

    def test_the_index_on_a_sheet_of_its_own(self):
        """(0.704) The register as a table on its own sheet, before the details': a row a detail with its sheet."""
        index = [s for s in self.doc.sheets if any(p.kind == dd.KIND_INDEX for p in s.views)]
        self.assertEqual(len(index), 1)
        names = [s.name for s in self.doc.sheets]
        self.assertLess(names.index(index[0].name), names.index("Pormenores construtivos 01"))
        table = drawings.of_view(self.doc, dd.KIND_INDEX, "", "")
        register = techdoc.state(self.doc)["details"]
        self.assertEqual(len(table.rows), len(register))
        self.assertEqual(table.header[0], "N.º")
        self.assertEqual([r[0] for r in table.rows], sorted(e["number"] for e in register.values()))
        self.assertTrue(all(r[3].startswith("Pormenores construtivos ") for r in table.rows))
        self.assertIn("aprovado pelo projetista", table.totals)
        self.assertEqual(self.data["index"], index[0].name)
        self.assertTrue(any("Índice" in x for x in self.data["lines"]))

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


class Schemes(unittest.TestCase):
    """detail_parts on a cut made by hand: where each scheme goes."""

    def test_a_sill_on_the_outside(self):
        from shapely.geometry import box
        from arqbim.model import detail_parts as parts
        cut = parts.Cut("window_sill", (-0.4, -0.3, 0.4, 0.3), wall=box(-0.17, -0.3, 0.17, 0.0),
                        frame=box(-0.05, 0.0, 0.03, 0.3), out=(1.0, 0.0))
        made = parts.draw(cut, ["selagem", "peitoril", "drenagem"])
        self.assertEqual(set(made), {"selagem", "peitoril"})     # (the frame's drainage: never placed)
        x0, y0, x1, _y1 = made["peitoril"][1].bounds
        self.assertGreaterEqual(x0, 0.03 - 1e-6)                 # (from the frame outward, past the face)
        self.assertGreater(x1, 0.17)
        self.assertGreaterEqual(y0, -1e-6)
        flipped = parts.draw(parts.Cut("window_sill", cut.rect, wall=cut.wall, frame=cut.frame, out=(-1.0, 0.0)),
                             ["peitoril"])
        self.assertLess(flipped["peitoril"][1].bounds[2], -0.04)

    def test_a_parapet_and_nothing_past_the_cut(self):
        from shapely.geometry import box
        from arqbim.model import detail_parts as parts
        cut = parts.Cut("roof_parapet", (-0.6, -0.4, 0.4, 1.1), wall=box(-0.1, -0.4, 0.1, 0.9),
                        roof=box(-0.6, -0.2, -0.1, 0.0), out=(1.0, 0.0))
        made = parts.draw(cut, ["impermeabilizacao", "formacao_pendentes", "isolamento", "capeamento"])
        self.assertEqual(set(made), {"impermeabilizacao", "formacao_pendentes", "isolamento", "capeamento"})
        membrane = made["impermeabilizacao"][0][0][1][0][0]
        self.assertAlmostEqual(float(membrane[-1][0]), -0.106, places=3)   # (turned up the parapet's inner face)
        self.assertAlmostEqual(float(membrane[-1][1]), 0.08 + 0.03 + 0.20, places=6)   # (over insulation, falls)
        self.assertGreater(made["capeamento"][1].bounds[3], 0.9)  # (over the crest)
        for anns, _piece in made.values():
            for a in anns:
                for pts, _c in a[1]:
                    self.assertTrue(np.all(pts[:, 0] >= -0.6 - 1e-6) and np.all(pts[:, 1] <= 1.1 + 1e-6))

    def test_what_it_cannot_place(self):
        from arqbim.model import detail_parts as parts
        cut = parts.Cut("window_head", (-0.3, -0.3, 0.3, 0.3), out=(1.0, 0.0))     # (nothing cut)
        self.assertEqual(parts.draw(cut, ["selagem", "verga"]), {})
        self.assertFalse(parts.drawable("wall_ground", "drenagem"))            # (only if planned: written)


if __name__ == "__main__":
    unittest.main()
