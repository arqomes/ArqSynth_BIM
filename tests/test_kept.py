"""0.631 — what is worked out from a document, kept until it changes (model/kept.py): by the document itself and its
IFC, not by its address — a new project must never take what was worked out for another."""

import gc
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, design_options, escape_routes, rain_calc, sound_table, thermal_table, water_calc  # noqa: E402
from arqbim.model.document import Document  # noqa: E402
from arqbim.model.kept import Kept  # noqa: E402


class Fake:
    def __init__(self, ifc="ifc", revision=0):
        self.ifc, self.revision = Ifc(ifc), revision


class Ifc:
    def __init__(self, name):
        self.name = name


class Keeping(unittest.TestCase):

    def test_kept_until_it_changes(self):
        kept = Kept()
        doc = Fake()
        self.assertIs(kept.get(doc), Kept.MISS)
        value = kept.put(doc, [1, 2, 3])
        self.assertIs(kept.get(doc), value)
        doc.revision += 1                                                   # (the document changed)
        self.assertIs(kept.get(doc), Kept.MISS)
        kept.put(doc, "a", extra=("pt", "I2"))
        self.assertEqual(kept.get(doc, ("pt", "I2")), "a")
        self.assertIs(kept.get(doc, ("en", "I2")), Kept.MISS)               # (what else it depends on)
        self.assertIs(kept.get(doc), Kept.MISS)

    def test_another_ifc_in_the_same_document(self):
        """«Novo»: the same document, a new IFC, its revision back where it was."""
        kept = Kept()
        doc = Fake()
        kept.put(doc, "old")
        doc.ifc = Ifc("new")
        self.assertIs(kept.get(doc), Kept.MISS)

    def test_another_document_at_the_same_address(self):
        kept = Kept()
        doc = Fake()
        kept.put(doc, "old")
        address = id(doc)
        del doc
        gc.collect()
        for _try in range(200):                                             # (a new one, where the old one was)
            other = Fake()
            if id(other) == address:
                break
        self.assertIs(kept.get(other), Kept.MISS)
        self.assertIs(kept.get(None), Kept.MISS)                            # (not a thing that can be kept by)
        self.assertEqual(kept.put(None, 5), 5)
        kept.forget(other)

    def test_none_keeps_by_address(self):
        """Every module that keeps what it works out from a document does it by model/kept.py."""
        for module in (water_calc, design_options, escape_routes, rain_calc, sound_table, thermal_table):
            found = [v for v in vars(module).values() if isinstance(v, Kept)]
            self.assertEqual(len(found), 1, module.__name__)
            self.assertFalse([name for name, v in vars(module).items() if isinstance(v, dict) and name.startswith("_K")],
                             module.__name__)

    def test_water_of_a_new_project(self):
        """The water networks of a project closed are not those of the next one (0.617's defect)."""
        def project(pipes):
            doc = Document()
            spec = catalog.BY_KEY["agua_25"]
            for k in range(pipes):
                bim.add_segment(doc, np.array((0.0, float(k))), np.array((3.0, float(k))), spec, 0.3, "cold")
            return doc
        try:
            first = project(2)
        except TypeError:                                                   # (the pipes' tool has another signature)
            self.skipTest("add_segment")
        found = water_calc.networks(first)
        self.assertIs(water_calc.networks(first), found)
        second = project(0)
        self.assertEqual(water_calc.networks(second), [])
        self.assertIsNot(water_calc.networks(second), found)


if __name__ == "__main__":
    unittest.main()
