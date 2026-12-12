"""0.709 — The schedule of openings linked (docs/ARQSYNTH_AUTODETAILS_AUTOSPEC.md §6E): «Desenhar pormenores» puts
the project's mapa de vãos on a sheet of its own after the details, once; under each door and window type the
details of the register cut through its doors or windows and the articles of the specification book that specify
them (the specifications' codes before the book is made); and the book's articles of the joinery refer to the map
on its sheet. Nothing is said when the register says nothing."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

from arqbim.model import drawings, techdoc  # noqa: E402
from arqbim.model import detail_drawings as dd  # noqa: E402
from test_techdoc_doc import house, run  # noqa: E402

BOOK = "caderno_encargos"


def texts(doc):
    drawing = drawings.of_view(doc, "openings", "", "Mapa de vãos")
    return [a[3] for a in drawing.annotations if a[0] == "text"]


def under(lines, name):
    """The lines under a type (up to the next type's name)."""
    k = lines.index(name)
    rest = lines[k + 1:]
    stop = next((i for i, x in enumerate(rest) if x.startswith(("Porta ", "Janela "))), len(rest))
    return rest[:stop]


class Map(unittest.TestCase):
    def test_nothing_said_without_the_register(self):
        doc, _o, _i, _w = house()
        self.assertFalse(any(x.startswith(("Pormenores", "Caderno", "Especificação")) for x in texts(doc)))
        self.assertEqual(techdoc.links_of_elements(doc), {})

    def test_on_its_sheet_linked_to_details_and_book(self):
        doc, _o, _i, window = house()
        run(doc, "doc.techdoc.configure", {"phase": "execucao"})
        run(doc, "doc.details.register")
        data = run(doc, "doc.details.draw").data
        self.assertEqual(data["map"], "Mapa de vãos")
        self.assertTrue(any("Mapa de vãos na folha «Mapa de vãos»" in x for x in data["lines"]))
        names = [s.name for s in doc.sheets]
        self.assertEqual(names[-1], "Mapa de vãos")                      # (after the details)
        self.assertEqual([(p.kind, p.ref, p.scale) for p in doc.sheets[-1].views], [("openings", "", 50)])
        again = run(doc, "doc.details.draw").data                       # (once)
        self.assertIsNone(again["map"])
        self.assertEqual(sum(1 for s in doc.sheets if any(p.kind == "openings" for p in s.views)), 1)
        register = techdoc.state(doc)["details"]
        sill = next(e["number"] for e in register.values() if e["kind"] == "window_sill")
        threshold = next(e["number"] for e in register.values() if e["kind"] == "door_threshold")
        self.assertIn(sill, techdoc.links_of_elements(doc)[window]["details"])
        lines = texts(doc)
        win = under(lines, "Janela 120×120 (peitoril 1,00)")
        self.assertTrue(any(x.startswith("Pormenores: ") and sill in x for x in win), win)
        self.assertIn("Especificação: ESP-CAI-001", win)                 # (the code: the book is not made)
        door = under(lines, "Porta 80×210")
        self.assertIn("Pormenores: " + threshold, door)
        facts = techdoc.caderno_facts(doc)
        joinery = [a for a in facts["_articles"] if a["chapter"] in ("11", "12", "13")]
        self.assertTrue(joinery)
        for a in joinery:
            self.assertEqual(a["maps"], ["Mapa de vãos (folha «Mapa de vãos»)"])
        run(doc, "doc.spec.generate", {"document": BOOK})
        win = under(texts(doc), "Janela 120×120 (peitoril 1,00)")
        number = techdoc.articles_of_details(doc)[sill][0][0]           # (the book's number, as the index gives it)
        self.assertIn("Caderno: art. " + number, win)

    def test_the_book_before_the_map_is_placed(self):
        doc, _o, _i, _w = house()
        facts = techdoc.caderno_facts(doc)
        maps = {m for a in facts["_articles"] if a["chapter"] == "13" for m in a["maps"]}
        self.assertEqual(maps, {"Mapa de vãos (Tabelas)"})

    def test_a_free_name(self):
        doc, _o, _i, _w = house()
        from arqbim.model.sheets import Sheet
        doc.sheets.append(Sheet("Mapa de vãos"))
        self.assertEqual(dd._free_name(doc, "Mapa de vãos"), "Mapa de vãos (2)")


if __name__ == "__main__":
    unittest.main()
