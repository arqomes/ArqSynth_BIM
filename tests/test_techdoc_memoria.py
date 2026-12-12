"""0.710 — The details and the descriptive report cross referenced (docs/ARQSYNTH_AUTODETAILS_AUTOSPEC.md §6F): each
section of the report that describes what details draw (walls, roofs, floors, finishes, doors and windows,
structure, circulation…) lists them, with their sheets; each detail says, in its notes, the section of the report
that describes it («memória por gerar» before the report is made). A detail in or out of the list, or put on a
sheet, leaves the report out of date."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

from arqbim.core.techdoc import knowledge as kn  # noqa: E402
from arqbim.model import drawings, techdoc  # noqa: E402
from test_techdoc_doc import house, run  # noqa: E402

MEMORIA = "memoria_descritiva"


def report(doc):
    return techdoc.state(doc)["documents"][MEMORIA]["current"]


def notes(doc, part):
    view = next(d for d in doc.details if part in d.name)
    drawn = drawings.of_view(doc, "detail", view.uid, view.name)
    return [a[3] for a in drawn.annotations if a[0] == "text" and not a[1]]


def warnings(doc):
    return [f for f in run(doc, "doc.spec.check").data["findings"] if f["severity"] == "warning"]


class Library(unittest.TestCase):
    def test_every_category_has_a_section_of_the_report(self):
        sections = {s[0] for s in kn.MEMORIA_SECTIONS}
        for key, _pt, _en in kn.DETAIL_CATEGORIES:
            self.assertIn(kn.MEMORIA_OF_CATEGORY[key], sections, key)
        self.assertEqual(kn.memoria_section("portas_janelas")[:2], (17, "vaos"))
        self.assertIsNone(kn.memoria_section("nenhuma"))
        for template in kn.TEMPLATES.values():
            self.assertIsNotNone(kn.memoria_section(template.category), template.key)


class Report(unittest.TestCase):
    def test_nothing_without_the_register(self):
        doc, _o, _i, _w = house()
        run(doc, "doc.spec.generate", {"document": MEMORIA})
        self.assertFalse([b for b in report(doc)["blocks"] if b["id"].startswith("d:")])
        self.assertEqual(techdoc.memoria_facts(doc), {})

    def test_both_ways(self):
        doc, _o, _i, _w = house()
        run(doc, "doc.techdoc.configure", {"phase": "execucao"})
        run(doc, "doc.details.register")
        run(doc, "doc.details.draw")
        self.assertIn("Memória descritiva: secção 17. Portas e janelas (memória por gerar).", notes(doc, "peitoril"))
        run(doc, "doc.spec.generate", {"document": MEMORIA})
        blocks = report(doc)["blocks"]
        by = {b["id"]: b for b in blocks}
        self.assertEqual(by["d:vaos"]["text"], "Pormenores construtivos (ver as folhas dos pormenores):")
        items = by["d:vaos:lista"]["rows"]
        register = techdoc.state(doc)["details"]
        sill = next(e["number"] for e in register.values() if e["kind"] == "window_sill")
        line = next(x for x in items if x.startswith(sill))
        self.assertIn("Janela — corte pelo peitoril (folha «Pormenores construtivos", line)
        walls = by["d:paredes:lista"]["rows"]
        self.assertTrue(walls and all("parede" in x.lower() for x in walls), walls)
        heads = [b["id"] for b in blocks]                                # (after the heading of its section)
        self.assertLess(heads.index("h:vaos"), heads.index("d:vaos"))
        self.assertLess(heads.index("d:vaos"), heads.index("h:instalacoes"))
        self.assertIn("Memória descritiva: secção 17. Portas e janelas.", notes(doc, "peitoril"))
        self.assertIn("Memória descritiva: secção 13. Paredes exteriores e interiores.", notes(doc, "Composição"))
        self.assertFalse(warnings(doc))
        again = run(doc, "doc.details.draw").data                       # (the notes' rows do not move the frames)
        self.assertEqual(again["updated"], [])

    def test_out_of_date_when_the_list_changes(self):
        doc, _o, _i, _w = house()
        run(doc, "doc.techdoc.configure", {"phase": "execucao"})
        run(doc, "doc.spec.generate", {"document": MEMORIA})
        self.assertFalse(warnings(doc))
        run(doc, "doc.details.register")
        self.assertTrue(warnings(doc))                                   # (a section now has details)
        run(doc, "doc.spec.generate", {"document": MEMORIA})
        self.assertFalse(warnings(doc))
        run(doc, "doc.details.draw")
        self.assertTrue(warnings(doc))                                   # (their sheets: the report names them)


if __name__ == "__main__":
    unittest.main()
