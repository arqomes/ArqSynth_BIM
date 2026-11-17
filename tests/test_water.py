"""0.617 — the water supply's sizing (chapter F of docs/PLANO-RECURSOS-EM-FALTA.md): the flows of each stretch from the
model's connections, the velocity, «Dimensionar», the table."""

import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim.core import water_supply as ws  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, schedules, water_calc  # noqa: E402
from arqbim.model.document import Document  # noqa: E402


class Numbers(unittest.TestCase):
    """The DR 23/95's numbers (to confirm): the design flow never over the accumulated one, the curve after."""

    def test_design_flow(self):
        self.assertAlmostEqual(ws.design_flow(0.10), 0.10)                 # (one fixture: all of it)
        self.assertAlmostEqual(ws.design_flow(0.25), 0.25)
        self.assertAlmostEqual(ws.design_flow(0.35), 0.5469 * 0.35 ** 0.5137, places=6)
        self.assertLess(ws.design_flow(2.0), 2.0)
        self.assertAlmostEqual(ws.design_flow(10.0), 0.5226 * 10.0 ** 0.5364, places=6)
        self.assertEqual(ws.design_flow(0.0), 0.0)

    def test_velocity_and_size(self):
        self.assertAlmostEqual(ws.velocity(0.10, 0.012), 0.884, places=2)   # (Ø16: 12 mm inside)
        self.assertEqual(ws.smallest(0.32, (0.012, 0.016, 0.020)), 0.016)   # (1,59 m/s in the Ø20)
        self.assertIsNone(ws.smallest(5.0, (0.012, 0.016)))
        self.assertGreater(ws.head_loss(1.0, 0.016), ws.head_loss(1.0, 0.020))


def bathroom():
    """A bathroom 3,0 × 2,5 with a WC, a basin and a shower, the water proposed."""
    doc = Document()
    corners = [np.array(p) for p in ((0.0, 0, 0), (3.0, 0, 0), (3.0, 2.5, 0), (0.0, 2.5, 0))]
    bim.add_wall_loop(doc, corners, catalog.BY_KEY["parede_alv_15"])
    bim.add_room(doc, (1.5, 1.2), "WC")
    fixtures = [bim.add_fixture(doc, np.array((x, 0.08, 0.0)), kind, 0.0)
                for x, kind in ((0.6, "wc"), (1.6, "basin"), (2.5, "shower"))]
    bim.apply_water_proposal(doc, bim.propose_water(doc))
    return doc, fixtures


class Network(unittest.TestCase):

    def test_flows(self):
        doc, (wc, basin, shower) = bathroom()
        nets = {n["system"]: n for n in water_calc.networks(doc)}
        self.assertEqual(set(nets), {"cold", "hot"})
        cold, hot = nets["cold"], nets["hot"]
        self.assertEqual(cold["why"], "")
        self.assertEqual(set(cold["fixtures"]), {wc, basin, shower})
        self.assertEqual(set(hot["fixtures"]), {basin, shower})            # (a WC has no hot water)
        entry = cold["pipes"][cold["entry"][0]]
        self.assertAlmostEqual(entry["qa"], 0.35)                          # (0,10 + 0,10 + 0,15)
        self.assertAlmostEqual(entry["qc"], ws.design_flow(0.35))
        self.assertAlmostEqual(hot["pipes"][hot["entry"][0]]["qa"], 0.25)
        feeding_one = [r for r in cold["pipes"].values() if len(r["fixtures"]) == 1]
        self.assertTrue(feeding_one and all(r["qc"] == r["qa"] for r in feeding_one))
        self.assertTrue(all(f["loss"] > 0 for f in cold["fixtures"].values()))

    def test_entry_chosen(self):
        doc, _fixtures = bathroom()
        cold = next(n for n in water_calc.networks(doc) if n["system"] == "cold")
        first = cold["entry"]
        other = next((g, k) for g in cold["pipes"] for k, port in enumerate(doc.ifc.ports(g))
                     if doc.ifc.connected(port) is None and g != first[0])
        bim.set_water_entry(doc, other[0], "start" if other[1] == 0 else "end")
        cold = next(n for n in water_calc.networks(doc) if n["system"] == "cold")
        self.assertEqual(cold["entry"][0], other[0])
        self.assertAlmostEqual(cold["pipes"][other[0]]["qa"], 0.35)        # (all of it comes in there now)
        self.assertAlmostEqual(cold["pipes"][first[0]]["qa"], 0.0)
        doc.undo()
        cold = next(n for n in water_calc.networks(doc) if n["system"] == "cold")
        self.assertEqual(cold["entry"][0], first[0])

    def test_size(self):
        doc, _fixtures = bathroom()
        before = [r for r in schedules.rows(doc, "water")]
        self.assertTrue(any(r["status"] != "OK" for r in before))          # (Ø25 everywhere: the branches slow)
        steps = len(doc._undo)
        changed, unknown = bim.size_water(doc)
        self.assertGreater(changed, 5)
        self.assertEqual(unknown, 0)
        self.assertEqual(len(doc._undo), steps + 1)                        # (one undo step)
        rows = schedules.rows(doc, "water")
        self.assertTrue(all(r["status"] == "OK" for r in rows), [(r["name"], r["dn"], r["velocity"]) for r in rows])
        self.assertTrue(all(ws.V_MIN <= r["velocity"] <= ws.V_MAX for r in rows))
        sizes = {r["dn"] for r in rows}
        self.assertTrue(sizes <= {"Ø16", "Ø20", "Ø25"} and len(sizes) >= 2, sizes)
        self.assertEqual(bim.size_water(doc)[0], 0)                        # (again: nothing to change)
        self.assertEqual(doc.ifc.validate(express_rules=True), [])
        doc.undo()
        self.assertTrue(any(r["status"] != "OK" for r in schedules.rows(doc, "water")))
        self.assertGreater(schedules.counts(doc)["water"], 0)

    def test_verifier_and_fix(self):
        """The DR 23/95 in the Verifier: the slow branches warned (0,5 m/s), none over 2,0; «Corrigir» on one gives it
        its diameter; the proposal sized can still be taken away whole."""
        from arqbim.verify import check, fixes, project
        doc, _fixtures = bathroom()
        s = dict(project.settings(doc))
        s.update(country="PT")
        doc.ifc.set_verify_settings(s)

        def found():
            return [f for f in check.check(doc, project.settings(doc), force=True).findings
                    if f.rule.pack == "PT-DR23-95"]

        slow = [f for f in found() if f.rule.id.endswith("min") and f.status == "fail"]
        self.assertTrue(slow)
        self.assertFalse([f for f in found() if f.rule.id.endswith("max") and f.status == "fail"])
        self.assertEqual(slow[0].rule.severity, "warning")
        words, do = fixes.fix_for(doc, slow[0])
        self.assertIn("Ø16", words)
        do()
        self.assertNotIn(slow[0].subject.id, {f.subject.id for f in found() if f.status == "fail"})
        bim.size_water(doc)
        self.assertFalse([f for f in found() if f.status == "fail"])
        pipes = [o.id for o in doc.objects.values() if o.is_bim and o.ifc_class == "IfcPipeSegment"]
        n = bim.remove_water_proposal(doc)
        self.assertGreaterEqual(n, len(pipes))                             # (pipes and fittings: all of it)
        self.assertFalse([o for o in doc.objects.values() if o.is_bim and o.ifc_class == "IfcPipeSegment"])


class Pressure(unittest.TestCase):
    """0.633: the pressure the water reaches each fixture with — the supply's less what the pipes take and the height —
    against the DR 23/95's 50 to 600 kPa."""

    def _findings(self, doc, pressure=None):
        from arqbim.verify import check, project
        s = dict(project.settings(doc))
        s.update(country="PT", water_pressure=pressure)
        doc.ifc.set_verify_settings(s)
        result = check.check(doc, project.settings(doc), force=True)
        return [f for f in result.findings if f.rule.measure == "pressao"]

    def test_pressures(self):
        doc, (wc, basin, shower) = bathroom()
        found = water_calc.pressures(doc)
        self.assertEqual(len(found), 3 + 2)                                 # (three on the cold water, two on the hot)
        self.assertEqual(water_calc.supply_of(doc), water_calc.SUPPLY)
        for r in found:
            expected = water_calc.SUPPLY - water_calc.KPA_PER_METRE * (r["loss"] + r["rise"])
            self.assertAlmostEqual(r["pressure"], expected)
            self.assertGreater(r["loss"], 0.0)                              # (something is always lost on the way)
            self.assertLess(abs(r["rise"]), 3.0)                            # (its connection, a little above or
            self.assertTrue(250.0 < r["pressure"] < 330.0, r)               # under the entry: within a storey)
        self.assertEqual([r["pressure"] for r in found], sorted(r["pressure"] for r in found))   # (the worst first)
        lower = water_calc.pressures(doc, 100.0)
        self.assertAlmostEqual(found[0]["pressure"] - lower[0]["pressure"], 200.0)

    def test_table(self):
        doc, _fixtures = bathroom()
        rows = schedules.rows(doc, "water_pressure")
        self.assertEqual(len(rows), 5)
        self.assertEqual(schedules.counts(doc)["water_pressure"], 5)
        self.assertTrue(all(r["status"] == "OK" for r in rows))
        self.assertTrue(schedules.text_of("pressure", rows[0]["pressure"]).endswith(" kPa"))
        self.assertIn("water_pressure", schedules.ORDER)

    def test_verifier(self):
        doc, (wc, basin, shower) = bathroom()
        found = self._findings(doc)
        low = [f for f in found if f.rule.id == "PT-DR23-95-87-pressao-min"]
        self.assertEqual({f.subject.id for f in low}, {wc, basin, shower})  # (a fixture once: its least, cold or hot)
        self.assertTrue(all(f.status == "ok" and f.limit == 50.0 for f in low))
        short = [f for f in self._findings(doc, 20.0) if f.rule.id == "PT-DR23-95-87-pressao-min"]
        self.assertTrue(short and all(f.status == "fail" for f in short))   # (a supply of 20 kPa: not enough)
        self.assertTrue(all(r["status"].startswith("pressão baixa") for r in schedules.rows(doc, "water_pressure")))
        high = [f for f in self._findings(doc, 900.0) if f.rule.id == "PT-DR23-95-87-pressao-max"]
        self.assertTrue(high and all(f.status == "fail" and f.limit == 600.0 for f in high))
        from arqbim.verify import check
        self.assertEqual(check.number(123.4, "kPa"), "123 kPa")

class Fittings(unittest.TestCase):
    """0.634: the bends and tees follow their pipes' size — after «Dimensionar» (or a pipe given another type) each
    fitting's section is its pipes', its type that pipe's, its shape on screen made again; undone: as before."""

    def _sizes(self, doc):
        """{fitting GlobalId: (its body's diameter, the diameter of the larger pipe on its ports 1 and 2)} in mm."""
        ifc = doc.ifc
        out = {}
        for o in list(doc.objects.values()):
            if o.ifc_class != "IfcPipeFitting":
                continue
            e = ifc.by_guid(o.id)
            item = next(i for rep in e.Representation.Representations for i in rep.Items)
            beside = []
            for port in ifc.ports(o.id):
                other = ifc.connected(port)
                owner = ifc.owner_of(other) if other is not None else None
                if owner is not None and owner.is_a("IfcPipeSegment") and port.Name in ("1", "2"):
                    beside.append(max(ifc._size(owner)))
            if beside:
                out[o.id] = (round(2 * item.SweptArea.Radius * ifc.unit_scale * 1000.0, 1),
                             round(max(beside) * 1000.0, 1))
        return out

    def test_follow_the_pipes(self):
        doc, _fixtures = bathroom()
        before = self._sizes(doc)
        self.assertGreater(len(before), 3)
        self.assertTrue(all(body == pipe for body, pipe in before.values()), before)
        water = [g for g, (body, _pipe) in before.items() if body == 25.0]   # (the drains' are Ø50 and Ø100)
        self.assertGreater(len(water), 3)
        widths = {g: float(np.ptp(doc.get(g).mesh.verts, axis=0).min()) for g in before}
        changed, _unknown = bim.size_water(doc)
        self.assertGreater(changed, 5)
        after = self._sizes(doc)
        self.assertEqual(set(after), set(before))
        self.assertTrue(all(body == pipe for body, pipe in after.values()), after)       # (each its pipes' section)
        smaller = [g for g in water if after[g][0] < 25.0]
        self.assertGreater(len(smaller), 2)
        for g in smaller:                                                   # (its shape on screen made again)
            self.assertLess(float(np.ptp(doc.get(g).mesh.verts, axis=0).min()), widths[g] - 0.003)
            import ifcopenshell.util.element as ue
            name = ue.get_type(doc.ifc.by_guid(g)).Name
            self.assertIn("Ø{:.0f}".format(after[g][0]), name)              # («Curva — Tubo multicamada Ø16»)
        self.assertEqual(doc.ifc.validate(express_rules=True), [])
        doc.undo()
        self.assertEqual(self._sizes(doc), before)

    def test_a_pipe_given_another_type(self):
        doc, _fixtures = bathroom()
        ifc = doc.ifc
        pipe = next(o.id for o in doc.objects.values() if o.ifc_class == "IfcPipeSegment"
                    and ifc.system_of(o.id) == "cold" and ifc.fittings_of([o.id]))
        beside = ifc.fittings_of([pipe])
        bim.set_type(doc, pipe, catalog.BY_KEY["agua_20"])
        sizes = self._sizes(doc)
        # (a fitting takes the larger of its pipes: with a Ø25 still on its other side it stays; alone with this one, Ø20)
        self.assertTrue(all(sizes[g][0] == sizes[g][1] for g in beside if g in sizes), [sizes.get(g) for g in beside])

class Labels(unittest.TestCase):
    """0.635: the pipes' diameters written beside them in a plan — the view's own choice, on paper as on screen."""

    def test_pipe_sizes(self):
        from arqbim.model import drawings, view_templates
        doc, _fixtures = bathroom()
        storey = doc.active_storey
        found = drawings.pipe_sizes(doc, storey)
        self.assertGreater(len(found), 3)
        texts = [text for _mid, _way, text, _r in found]
        self.assertTrue(all(text.startswith("Ø") for text in texts))
        self.assertTrue(any("Ø25" in text for text in texts), texts)        # (the water, as proposed)
        self.assertEqual(len(texts), len(set((round(m[0], 1), round(m[1], 1), t_) for m, _w, t_, _r in found)))
        for mid, way, _text, radius in found:
            self.assertEqual(len(mid), 2)
            self.assertAlmostEqual(float(np.linalg.norm(way)), 1.0, places=6)
            self.assertGreater(radius, 0.0)
        view = ("plan", storey)
        self.assertEqual(drawings.plan(doc, storey, "Planta").pipe_sizes, [])       # (not asked for: none)
        self.assertTrue(doc.set_view_props(view, pipe_sizes=True))
        self.assertEqual(len(drawings.plan(doc, storey, "Planta").pipe_sizes), len(found))
        kept = view_templates.own_from_dict(view_templates.own_to_dict(doc.view_props[view]))
        self.assertIs(kept.get("pipe_sizes"), True)                         # (saved with the project)
        bim.size_water(doc)
        after = [text for _mid, _way, text, _r in drawings.plan(doc, storey, "Planta").pipe_sizes]
        self.assertTrue(any("Ø16" in text or "Ø20" in text for text in after), after)   # (sized: the labels follow)
        self.assertTrue(doc.set_view_props(view, pipe_sizes=False))
        self.assertEqual(drawings.plan(doc, storey, "Planta").pipe_sizes, [])

    def test_printed(self):
        from PySide6 import QtGui, QtWidgets
        from arqbim.ui import pdf
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.assertIsNotNone(app)
        image = QtGui.QImage(300, 200, QtGui.QImage.Format.Format_RGB32)
        image.fill(QtGui.QColor("white"))
        painter = QtGui.QPainter(image)
        to_page = lambda pts: np.asarray(pts, dtype=float) * 50.0 + 50.0    # noqa: E731
        pdf._pipe_sizes(painter, [(np.array((2.0, 1.0)), np.array((1.0, 0.0)), "Ø20", 0.01)], to_page, 50, 4.0)
        painter.end()
        dark = sum(1 for x in range(100, 200) for y in range(80, 130) if image.pixelColor(x, y).lightness() < 200)
        self.assertGreater(dark, 10)                                        # (something written near the pipe)

class ByDiameter(unittest.TestCase):
    """0.636: «Colorir por ▸ Diâmetro» — the round pipes and their fittings by their diameter, the thinnest first."""

    def test_rule(self):
        from arqbim.model import graphic_rules as R
        doc, fixtures = bathroom()
        bim.size_water(doc)
        ids = [o.id for o in doc.objects.values() if o.is_bim]
        values = doc.ifc.property_values(ids, R.DIAMETER)
        pipes = [o.id for o in doc.objects.values() if o.ifc_class in ("IfcPipeSegment", "IfcPipeFitting")]
        self.assertTrue(all(values[g] is not None for g in pipes))
        self.assertTrue(all(values[g] is None for g in fixtures))           # (a basin has no diameter)
        self.assertTrue({16.0, 20.0} & set(values.values()))
        lines = R.legend(values, R.DIAMETER)
        labels = [label for label, _c, _g in lines]
        sizes = [float(label[1:]) for label in labels if label.startswith("Ø")]
        self.assertEqual(sizes, sorted(sizes))                              # (Ø16 before Ø100: by size, not by word)
        self.assertGreaterEqual(len(sizes), 3)
        self.assertEqual(len({c for _l, c, _g in lines[:len(sizes)]}), len(sizes))   # (each its colour)
        self.assertIn(R.DIAMETER, R.RULES)
        self.assertEqual(R.rule_label(R.DIAMETER), "Diâmetro (tubos e condutas)")

if __name__ == "__main__":
    unittest.main()
