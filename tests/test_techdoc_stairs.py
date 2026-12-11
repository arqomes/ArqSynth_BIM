"""0.708 — Stairs, guards and ramps as construction details (docs/ARQSYNTH_AUTODETAILS_AUTOSPEC.md §6D): each found
in the model as a junction of its own — a stair's foot and first steps (cut along its first flight), a guard's height
and fixing (cut across it, on a slab, a stair or a ramp), a ramp's foot and slope —, grouped by what makes them the
same construction, drawn from the model with the model's own sizes (riser, going, height, slope) and what the
program does not choose as a scheme, never sized; and in the specification book, an article each («Escadas»,
«Guardas e corrimãos», «Rampas») measured in the model and linked to its details."""

import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

from arqbim.core import drawing2d  # noqa: E402
from arqbim.core.techdoc import junctions as jn  # noqa: E402
from arqbim.core.techdoc import knowledge as kn  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, drawings, techdoc  # noqa: E402
from arqbim.model import detail_drawings as dd  # noqa: E402
from test_techdoc_doc import house, run  # noqa: E402

BOOK = "caderno_encargos"
OURS = ("stair_flight", "railing", "ramp")


def stair(guid, x, riser=0.175, material="concreto"):
    return jn.Stair(guid, guid, "s0", (x, 0.6, 0.0), (0.0, 1.0), 16, riser, 0.28, 0.15, 1.0, "straight", material)


def box_walls():
    """A closed room 8 × 6 (the building's plan), a ground slab."""
    walls = [jn.Wall("w{}".format(k), "", "s0", a, b, 0.3, 0.0, 2.8) for k, (a, b) in enumerate(
        (((0, 0), (8, 0)), ((8, 0), (8, 6)), ((8, 6), (0, 6)), ((0, 6), (0, 0))))]
    slab = jn.Slab("slab", "", "s0", ((0, 0), (8, 0), (8, 6), (0, 6)), -0.15, 0.0)
    return walls, slab


class Junctions(unittest.TestCase):
    def test_found_grouped_and_where(self):
        walls, slab = box_walls()
        model = jn.Model(walls, [], [slab], [], [], 0.0, [],
                         [stair("a", 2.0), stair("b", 4.0), stair("c", 6.0, riser=0.18)],
                         [jn.Ramp("r", "", "s0", (9.5, 1.0, 0.0), (0.0, 1.0), 4.0, 1.2, 0.24, 0.15, "concreto")],
                         [jn.Railing("g1", "", "s0", ((1.0, 5.0, 0.0), (2.0, 5.0, 0.0)), 1.0, "barras", "Barras",
                                     "bars"),
                          jn.Railing("g2", "", "s0", ((2.5, 0.6, 0.0), (2.5, 4.8, 2.625)), 1.0, "barras", "Barras",
                                     "bars")])
        jn.mark_exterior(model)
        found = [j for j in jn.find(model) if j.kind in OURS]
        stairs = [j for j in found if j.kind == "stair_flight"]
        self.assertEqual(len(stairs), 3)
        self.assertEqual(len({j.signature for j in stairs}), 2)          # (two built alike: one detail)
        self.assertEqual(stairs[0].elements, ("a", "slab"))               # (with the slab it starts on)
        self.assertEqual(stairs[0].exposure, "interior")
        ramp = next(j for j in found if j.kind == "ramp")
        self.assertEqual((ramp.exposure, ramp.data["slope"]), ("exterior", 6.0))    # (out of the building)
        on = {j.elements[0]: (j.data["on"], j.elements[1:]) for j in found if j.kind == "railing"}
        self.assertEqual(on["g1"], ("laje", ("slab",)))
        self.assertEqual(on["g2"], ("escada", ("a",)))
        self.assertEqual(jn.KINDS["railing"][1], 1)                       # (falls: critical)

    def test_a_ring_that_only_touches_the_rectangle(self):
        """(0.708) A part past the crop that only touches its side is not kept (it left a line on the edge)."""
        ring = np.array(((0.35, -1.0), (0.9, -1.0), (0.9, 2.0), (0.35, 2.0)))
        self.assertIsNone(drawing2d.clip_ring_to_rect(ring, (-0.35, -0.35, 0.35, 1.12)))
        inside = drawing2d.clip_ring_to_rect(ring - (0.5, 0.0), (-0.35, -0.35, 0.35, 1.12))
        self.assertIsNotNone(inside)

    def test_the_library(self):
        for key, spec in (("escada", "escadas"), ("guarda", "guardas"), ("rampa", "rampas")):
            template = kn.TEMPLATES[key]
            self.assertEqual(template.section, "vertical")
            self.assertTrue(kn.details_of_spec(kn.SPECS[spec], template))
        self.assertEqual((kn.SPECS["guardas"].unit, kn.SPECS["rampas"].unit), ("m", "m2"))


class Project(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, _o, _i, _w = house()
        slab = catalog.BY_KEY["laje_15"]
        cls.stair = bim.add_stair(cls.doc, np.array((6.5, 0.6, 0.0)), (0.0, 1.0), slab, "straight", 2.8)
        cls.ramp = bim.add_ramp(cls.doc, np.array((9.0, 1.0, 0.0)), np.array((9.0, 5.0, 0.0)), slab, 1.2, 0.24)
        cls.level = bim.add_railing(cls.doc, [(4.5, 5.5, 0.0), (5.5, 5.5, 0.0)], None, "barras")
        cls.sloping = bim.add_railing(cls.doc, [(7.0, 0.6, 0.0), (7.0, 4.8, 2.625)], None, "barras")
        run(cls.doc, "doc.techdoc.configure", {"phase": "execucao"})
        run(cls.doc, "doc.details.register")
        run(cls.doc, "doc.details.draw")
        cls.register = techdoc.state(cls.doc)["details"]
        cls.drawn = {}
        for view in [d for d in cls.doc.details if tuple(d.parent)[:1] == (dd.KIND,)]:
            key = tuple(view.parent)[1]
            entry = cls.register[key]
            if entry["kind"] in OURS:
                cls.drawn.setdefault(entry["kind"], []).append(drawings.of_view(cls.doc, dd.KIND, key, view.name))

    def test_read_from_the_model(self):
        reading = techdoc.read(self.doc)
        s = reading.stairs[0]
        self.assertEqual((s.guid, s.risers, round(s.riser, 4), s.going), (self.stair, 16, 0.175, 0.28))
        self.assertEqual((s.foot, s.direction), ((6.5, 0.6, 0.0), (0.0, 1.0)))
        r = reading.ramps[0]
        self.assertEqual((round(r.slope, 3), r.width), (0.06, 1.2))
        self.assertEqual(sorted(round(g.length, 2) for g in reading.railings), [1.0, 4.2])

    def test_on_the_list_with_their_templates(self):
        mine = [e for e in self.register.values() if e["kind"] in OURS]
        self.assertEqual(sorted((e["kind"], e["template"]) for e in mine),
                         [("railing", "guarda"), ("railing", "guarda"), ("ramp", "rampa"),
                          ("stair_flight", "escada")])
        self.assertEqual({e["scale"] for e in mine if e["kind"] != "railing"}, {20})

    def test_drawn_with_the_models_sizes_and_schemes(self):
        stair_ = self.drawn["stair_flight"][0]
        self.assertEqual(set(stair_.detail_parts), {"revestimento_degraus", "ligacao_laje"})
        sizes = sorted(d[4] for d in stair_.dims if (d[6] or {}).get("chain", "").startswith("model"))
        self.assertEqual(sizes, ["17,5", "28"])                          # (the riser and the going: the model's)
        notes = [a[3] for a in stair_.annotations if a[0] == "text" and not a[1]]
        self.assertTrue(any("Focinho antiderrapante" in x for x in notes))       # (written, not drawn)
        self.assertTrue(any("ESP-ESC-001" in x for x in notes))
        for guard in self.drawn["railing"]:
            self.assertEqual(guard.detail_parts, ["fixacao_guarda"])
            self.assertIn("100", [d[4] for d in guard.dims])             # (its height over its foot)
            self.assertFalse(any(abs(float(r[:, 0].min()) - float(r[:, 0].max())) < 1e-9
                                 for r in guard.outline or ()))           # (no line left on the crop's edge)
        ramp = self.drawn["ramp"][0]
        self.assertEqual(set(ramp.detail_parts), {"revestimento_rampa", "remate_arranque"})
        texts = [a[3] for a in ramp.annotations if a[0] == "text"]
        self.assertIn("Inclinação 6,0 % (do modelo)", texts)
        self.assertTrue(any("Drenagem no pé da rampa" in x for x in texts))     # (only if planned: written)

    def test_in_the_specification_book(self):
        facts = techdoc.caderno_facts(self.doc)
        articles = {a["spec"]: a for a in facts["_articles"]}
        self.assertEqual(articles["escadas"]["quantities"], [["count", 1]])
        self.assertEqual(articles["guardas"]["quantities"], [["railing_length", 5.2]])
        self.assertEqual(articles["rampas"]["quantities"], [["ramp_plan", 4.8]])
        self.assertEqual(articles["guardas"]["chapter"], "12")
        numbers = {e["number"]: e["kind"] for e in self.register.values()}
        self.assertEqual(sorted(numbers[d[0]] for d in articles["guardas"]["details"]), ["railing", "railing"])
        self.assertEqual([numbers[d[0]] for d in articles["escadas"]["details"]], ["stair_flight"])
        self.assertEqual([numbers[d[0]] for d in articles["rampas"]["details"]], ["ramp"])
        self.assertTrue(all(not articles[k]["maps"] for k in ("escadas", "guardas", "rampas")))   # (no map lists them)
        run(self.doc, "doc.spec.generate", {"document": BOOK})
        book = techdoc.state(self.doc)["documents"][BOOK]["current"]
        table = next(b for b in book["blocks"] if b["kind"] == "table" and b.get("clause") == "guardas")
        rows = {r[0]: r[1] for r in table["rows"][1:]}
        self.assertTrue(rows["Medição no modelo"].startswith("5,2 m — comprimento das guardas"),
                        rows["Medição no modelo"])


if __name__ == "__main__":
    unittest.main()
