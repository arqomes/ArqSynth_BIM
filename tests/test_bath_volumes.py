"""0.628 — the bathrooms' electrical volumes (chapter G, step 2, of docs/PLANO-RECURSOS-EM-FALTA.md): round a bath or
a shower, 60 cm where no socket or switch may be; drawn in the plan, checked by the Verifier."""

import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bath_volumes, bim, drawings  # noqa: E402
from arqbim.model.document import Document  # noqa: E402


class Volumes(unittest.TestCase):

    def _bathroom(self, kind="bath"):
        doc = Document()
        spec = catalog.BY_KEY["parede_alv_15"]
        bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0, 0), (4.0, 0, 0), (4.0, 3, 0), (0.0, 3, 0))], spec)
        room = bim.add_room(doc, (2.0, 1.5), "Instalação sanitária")
        fixture = bim.add_fixture(doc, np.array((1.2, 0.08, 0.0)), kind)
        lo, hi = (np.asarray(c, dtype=float) for c in doc.get(fixture).mesh.bounds())
        return doc, room, fixture, lo, hi

    def _findings(self, doc):
        from arqbim.verify import check, project
        s = dict(project.settings(doc))
        s.update(country="PT")
        doc.ifc.set_verify_settings(s)
        result = check.check(doc, project.settings(doc), force=True)
        return [f for f in result.findings if f.rule.id == "PT-RTIEBT-701-volumes"]

    def test_volumes_round_a_bath(self):
        doc, room, bath, lo, hi = self._bathroom()
        found = bath_volumes.volumes(doc)
        self.assertEqual([(g, r) for g, r, _one, _two in found], [(bath, room)])
        _g, _r, one, two = found[0]
        self.assertAlmostEqual(one.area, float((hi[0] - lo[0]) * (hi[1] - lo[1])), delta=0.05)
        self.assertGreater(two.area, one.area + 0.5)                        # (60 cm more round it…)
        x0, y0, x1, y1 = two.bounds
        self.assertGreaterEqual(y0, -0.1)                                   # (…but not through the wall behind it)
        self.assertAlmostEqual(x1, float(hi[0]) + bath_volumes.REACH, delta=0.05)
        self.assertAlmostEqual(y1, float(hi[1]) + bath_volumes.REACH, delta=0.05)
        rings = bath_volumes.rings(doc, doc.active_storey)
        self.assertEqual(len(rings), 1)
        zones = drawings.free_zones(doc, doc.active_storey)                 # (drawn with the fixtures' free zones)
        self.assertTrue(any(len(z) > 4 for z in zones))
        self.assertEqual(bath_volumes.rings(doc, "no-such-storey"), [])

    def test_points_inside(self):
        doc, room, _bath, lo, hi = self._bathroom()
        self.assertEqual(bath_volumes.points_inside(doc), {})
        near = bim.add_point(doc, np.array((float(hi[0]) + 0.30, 0.08, 0.0)), "outlet")       # (30 cm beside the bath)
        over = bim.add_point(doc, np.array((float(lo[0] + hi[0]) / 2, 0.08, 0.0)), "switch")  # (on the wall over it)
        far = bim.add_point(doc, np.array((float(hi[0]) + 1.20, 0.08, 0.0)), "outlet")        # (1,20 m away)
        found = dict(bath_volumes.points_inside(doc)[room])
        self.assertEqual(found, {near: 2, over: 1})
        self.assertNotIn(far, found)
        failing = self._findings(doc)
        self.assertEqual([(f.subject.id, f.status, f.value, f.limit) for f in failing], [(room, "fail", 2.0, 0.0)])
        bim.delete(doc, [near, over])
        self.assertEqual([f.status for f in self._findings(doc)], ["ok"])
        self.assertEqual(bath_volumes.points_inside(doc), {})

    def test_shower_and_no_bath(self):
        doc, room, shower, lo, hi = self._bathroom("shower")
        self.assertEqual([g for g, _r, _1, _2 in bath_volumes.volumes(doc)], [shower])
        inside = bim.add_point(doc, np.array((float(hi[0]) + 0.40, 0.08, 0.0)), "outlet_double")
        self.assertEqual(dict(bath_volumes.points_inside(doc)[room]), {inside: 2})
        plain = Document()
        bim.add_wall_loop(plain, [np.array(p) for p in ((0.0, 0, 0), (4.0, 0, 0), (4.0, 3, 0), (0.0, 3, 0))],
                          catalog.BY_KEY["parede_alv_15"])
        bim.add_room(plain, (2.0, 1.5), "Instalação sanitária")
        bim.add_fixture(plain, np.array((1.2, 0.08, 0.0)), "wc")
        bim.add_point(plain, np.array((1.8, 0.08, 0.0)), "outlet")
        self.assertEqual(bath_volumes.volumes(plain), [])
        self.assertEqual(self._findings(plain), [])                         # (no bath, no shower: nothing asked)

    def test_pack(self):
        from arqbim.verify import rules
        pack = rules.find("PT-RTIEBT")
        self.assertEqual([r.id for r in pack.rules], ["PT-RTIEBT-701-volumes"])
        self.assertFalse(pack.rules[0].confirmed)


if __name__ == "__main__":
    unittest.main()
