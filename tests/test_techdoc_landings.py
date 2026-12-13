"""0.712 — A stair's landing and its arrival as construction details (docs/ARQSYNTH_AUTODETAILS_AUTOSPEC.md §6H): the
flight arriving at its landing (cut along it through its last riser, the landing as deep as the model has it) and
the last flight's top resting on the floor slab it reaches (that slab with it); the model's riser, going and
landing depth on them, the steps' finish and the stair's bearing on the slab as schemes; none where there is no
landing, nor where no floor is reached. And a clipped outline keeps no spike past its fill (drawing2d)."""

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

OURS = ("stair_flight", "stair_landing", "stair_arrival")


def u_stair(guid, x):
    """A U stair of 2 × 8 risers of 17,5 cm (to 2,80), its first flight up +y from (x, 1), turning right."""
    flights = (((x, 1.0, 0.0), (0.0, 1.0), 8), ((x + 1.1, 1.0 + 7 * 0.28, 1.4), (0.0, -1.0), 8))
    landing = (((x - 0.5, 2.96), (x + 1.6, 2.96), (x + 1.6, 3.96), (x - 0.5, 3.96)), 1.4)
    return jn.Stair(guid, guid, "s0", (x, 1.0, 0.0), (0.0, 1.0), 8, 0.175, 0.28, 0.15, 1.0, "u", "concreto",
                    flights=flights, landings=(landing,))


def straight(guid, x):
    return jn.Stair(guid, guid, "s0", (x, 1.0, 0.0), (0.0, 1.0), 16, 0.175, 0.28, 0.15, 1.0, "straight", "concreto",
                    flights=(((x, 1.0, 0.0), (0.0, 1.0), 16),))


def model(stairs, upper=True):
    walls = [jn.Wall("w{}".format(k), "", "s0", a, b, 0.3, 0.0, 2.8) for k, (a, b) in enumerate(
        (((0, 0), (12, 0)), ((12, 0), (12, 8)), ((12, 8), (0, 8)), ((0, 8), (0, 0))))]
    slabs = [jn.Slab("ground", "", "s0", ((0, 0), (12, 0), (12, 8), (0, 8)), -0.15, 0.0)]
    if upper:
        slabs.append(jn.Slab("upper", "", "s1", ((0, 0), (12, 0), (12, 0.95), (0, 0.95)), 2.65, 2.8))
    return jn.Model(walls, [], slabs, [], [], 0.0, [], stairs, [], [])


class Junctions(unittest.TestCase):
    def test_the_landing_and_the_arrival(self):
        m = model([u_stair("a", 2.0), u_stair("b", 5.0), straight("c", 8.0)])
        jn.mark_exterior(m)
        found = [j for j in jn.find(m) if j.kind in OURS]
        landings = [j for j in found if j.kind == "stair_landing"]
        self.assertEqual([j.elements for j in landings], [("a",), ("b",)])        # (the straight one has none)
        self.assertEqual(landings[0].where, (2.0, 2.96, 1.4))                     # (the first flight's last riser)
        self.assertEqual(landings[0].normal, (-0.0, -1.0))                        # (cut along it)
        self.assertEqual(landings[0].data["width"], 100)                          # (the landing's depth, cm)
        self.assertEqual(len({j.signature for j in landings}), 1)                 # (built alike: one detail)
        arrivals = {j.elements[0]: j for j in found if j.kind == "stair_arrival"}
        self.assertEqual(arrivals["a"].elements, ("a", "upper"))                  # (with the slab it reaches)
        self.assertEqual(arrivals["a"].where, (3.1, 1.0, 2.8))
        self.assertEqual(arrivals["a"].data["slab"], 150)
        self.assertNotIn("c", arrivals)                     # (its top at y 5,2: no floor there — not detailed)

    def test_no_floor_reached_no_arrival(self):
        m = model([u_stair("a", 2.0)], upper=False)
        self.assertFalse([j for j in jn.find(m) if j.kind == "stair_arrival"])

    def test_the_library(self):
        for key, kind in (("escada_patamar", "stair_landing"), ("escada_chegada", "stair_arrival")):
            template = kn.TEMPLATES[key]
            self.assertEqual((template.junctions, template.section), ((kind,), "vertical"))
            self.assertTrue(kn.details_of_spec(kn.SPECS["escadas"], template))
        self.assertEqual(len({t.code for t in kn.TEMPLATES.values()}), len(kn.TEMPLATES))


class Spikes(unittest.TestCase):
    def test_a_clipped_outline_has_no_spike(self):
        """A concave outline out of the rectangle and back in past its corner: no line along the side past the
        fill (it was drawn under a stair's waist)."""
        ring = np.array(((0.0, 0.0), (1.0, 0.0), (1.0, 0.2), (-1.0, -0.8), (-1.0, -0.6), (0.0, -0.2)))
        clipped = drawing2d.clip_ring_to_rect(ring, (-0.5, -0.55, 2.0, 1.0))
        for k in range(len(clipped)):
            a, b, c = clipped[k - 1], clipped[k], clipped[(k + 1) % len(clipped)]
            ab, bc = b - a, c - b
            self.assertFalse(abs(ab[0] * bc[1] - ab[1] * bc[0]) < 1e-12 and float(ab @ bc) < 0, clipped)
        self.assertIsNone(drawing2d._no_spikes(np.array(((0.0, 0.0), (1.0, 0.0), (0.5, 0.0)))))


class Project(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, _o, _i, _w = house()
        slab = catalog.BY_KEY["laje_15"]
        cls.stair = bim.add_stair(cls.doc, np.array((5.0, 0.8, 0.0)), (0.0, 1.0), slab, "u", 2.95, width=1.0,
                                  turn="right")
        cls.upper = bim.add_slab_outline(cls.doc, [(0, 0), (8, 0), (8, 6), (0, 6)], 2.8, slab,
                                         holes=[[(4.4, 0.5), (7.3, 0.5), (7.3, 4.3), (4.4, 4.3)]])
        run(cls.doc, "doc.techdoc.configure", {"phase": "execucao"})
        run(cls.doc, "doc.details.register")
        run(cls.doc, "doc.details.draw")
        cls.register = techdoc.state(cls.doc)["details"]
        cls.drawn = {}
        for view in [d for d in cls.doc.details if tuple(d.parent)[:1] == (dd.KIND,)]:
            key = tuple(view.parent)[1]
            entry = cls.register[key]
            if entry["kind"] in OURS:
                cls.drawn[entry["kind"]] = drawings.of_view(cls.doc, dd.KIND, key, view.name)

    def test_read_from_the_model(self):
        s = techdoc.read(self.doc).stairs[0]
        self.assertEqual(len(s.flights), 2)
        self.assertEqual(s.flights[0][:2], ((5.0, 0.8, 0.0), (0.0, 1.0)))
        self.assertEqual(s.flights[1][1], (0.0, -1.0))                            # (a U: back down)
        ring, z = s.landings[0]
        self.assertAlmostEqual(z, s.riser * s.flights[0][2], places=6)

    def test_on_the_list_with_their_templates(self):
        mine = sorted((e["kind"], e["template"]) for e in self.register.values() if e["kind"] in OURS)
        self.assertEqual(mine, [("stair_arrival", "escada_chegada"), ("stair_flight", "escada"),
                                ("stair_landing", "escada_patamar")])
        arrival = next(e for e in self.register.values() if e["kind"] == "stair_arrival")
        self.assertIn(self.upper, arrival["elements"])

    def test_drawn_with_the_models_sizes_and_schemes(self):
        landing = self.drawn["stair_landing"]
        self.assertEqual(landing.detail_parts, ["revestimento_degraus"])
        sizes = sorted(d[4] for d in landing.dims if (d[6] or {}).get("chain", "").startswith("model"))
        self.assertEqual(sizes, ["100", "17,4", "28"])                   # (the landing's depth, riser, going)
        arrival = self.drawn["stair_arrival"]
        self.assertEqual(set(arrival.detail_parts), {"revestimento_degraus", "apoio_chegada"})
        notes = [a[3] for a in arrival.annotations if a[0] == "text" and not a[1]]
        self.assertTrue(any("Remate do último degrau" in x for x in notes))      # (written, not drawn)
        self.assertTrue(any("ESP-ESC-001" in x for x in notes))

    def test_in_the_specification_book(self):
        articles = {a["spec"]: a for a in techdoc.caderno_facts(self.doc)["_articles"]}
        kinds = {e["number"]: e["kind"] for e in self.register.values()}
        self.assertEqual(sorted(kinds[d[0]] for d in articles["escadas"]["details"]), sorted(OURS))


if __name__ == "__main__":
    unittest.main()
