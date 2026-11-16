"""0.608– — the thermal behaviour (chapter B of docs/PLANO-RECURSOS-EM-FALTA.md): the materials' λ, the walls' U."""

import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

import ifcopenshell.util.element as ue  # noqa: E402

from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim  # noqa: E402
from arqbim.model.document import Document  # noqa: E402


def wall_u(doc, key):
    g = bim.add_wall(doc, np.array((0.0, 0.0, 0.0)), np.array((4.0, 0.0, 0.0)), catalog.BY_KEY[key])
    return g, doc.ifc.thermal_transmittance(doc.ifc.by_guid(g))


class Materials(unittest.TestCase):
    """0.608: every material a catalogue type is made of has its λ and density; the walls have their U."""

    def test_types_have_their_data(self):
        for spec in catalog.types():
            for key, _t in spec.layers or ():
                material = catalog.MATERIALS.get(key)
                self.assertIsNotNone(material, key)
                self.assertTrue(material.conductivity and material.density, "{} em {}".format(key, spec.key))

    def test_u_of_walls(self):
        doc = Document()
        # 1 / (Rsi 0,13 + Rse 0,04 + 2 × 0,02/1,30 + 0,16/0,38)
        self.assertAlmostEqual(wall_u(doc, "parede_alv_20")[1], 1.0 / (0.17 + 0.04 / 1.30 + 0.16 / 0.38), places=2)
        self.assertLess(wall_u(doc, "parede_dupla_xps")[1], 0.52)
        self.assertLess(wall_u(doc, "parede_etics_6")[1], 0.45)

    def test_old_project_without_data(self):
        """A project whose materials were written before the catalogue had their λ: the library's, by name."""
        doc = Document()
        g, u = wall_u(doc, "parede_alv_20")
        material = ue.get_material(doc.ifc.by_guid(g), should_skip_usage=True)
        for layer in material.MaterialLayers:
            for name, pset in list(ue.get_psets(layer.Material).items()):
                if name == "Pset_MaterialThermal":
                    doc.ifc.file.remove(doc.ifc.file.by_id(pset["id"]))
        self.assertAlmostEqual(doc.ifc.thermal_transmittance(doc.ifc.by_guid(g)), u, places=3)


class Reh(unittest.TestCase):
    """0.609: the REH's highest U of the outer walls in the Verifier — by the winter zone chosen in its settings; no
    zone, not checked; a wall to demolish, not checked; the values to confirm."""

    def _findings(self, doc, zone):
        from arqbim.verify import check, project
        s = dict(project.settings(doc))
        s.update(country="PT", climate_winter=zone)
        doc.ifc.set_verify_settings(s)
        result = check.check(doc, project.settings(doc), force=True)
        return [f for f in result.findings if f.rule.pack == "PT-REH"]

    def test_walls(self):
        doc = Document()
        corners = [np.array(p) for p in ((0.0, 0, 0), (6.0, 0, 0), (6.0, 4, 0), (0.0, 4, 0))]
        walls = bim.add_wall_loop(doc, corners, catalog.BY_KEY["parede_alv_20"])
        self.assertFalse([f for f in self._findings(doc, "") if f.failed])          # (no zone: nothing failing)
        found = self._findings(doc, "I2")
        self.assertEqual(len([f for f in found if f.failed]), 4)
        self.assertFalse(found[0].rule.confirmed)                                   # (values to confirm)
        self.assertAlmostEqual(found[0].limit, 0.60)
        bim.demolish(doc, [walls[1]])
        failing = {f.subject.id for f in self._findings(doc, "I2") if f.failed}
        self.assertNotIn(walls[1], failing)                                         # (to demolish: not checked)
        # (0.611) «Corrigir»: the wall to a catalogue type that passes, of the nearest thickness; one undo step
        from arqbim.verify import fixes
        f = next(f for f in self._findings(doc, "I2") if f.failed and f.subject.id == walls[0])
        words, do = fixes.fix_for(doc, f)
        self.assertIn("ETICS", words)                                              # (20 cm masonry: the ETICS one)
        do()
        self.assertLess(doc.ifc.thermal_transmittance(doc.ifc.by_guid(walls[0])), 0.60)
        self.assertNotIn(walls[0], {g.subject.id for g in self._findings(doc, "I2") if g.failed})
        self.assertAlmostEqual(fixes.spec_u(catalog.BY_KEY["parede_alv_20"]), 1.608, places=2)


class Windows(unittest.TestCase):
    """0.613: a window's Uw estimated from its design — a double-glazed aluminium window 1,20 × 1,20 between its
    glass's Ug (2,8) and its frame's Uf (3,4) plus its edges; single glass worse; written in its Pset_WindowCommon."""

    def test_uw(self):
        import dataclasses
        import ifcopenshell.util.element as ue
        from arqbim.core import joinery, window_thermal
        doc = Document()
        w = bim.add_wall(doc, np.array((0.0, 0, 0)), np.array((5.0, 0, 0)), catalog.BY_KEY["parede_alv_20"])
        win = bim.add_opening(doc, w, catalog.OPENING_BY_KEY["janela_120"], bim.wall_frame(doc, w), 2.0, 1)
        e = doc.ifc.by_guid(win)
        uw = doc.ifc.window_u(e)
        self.assertTrue(2.8 < uw < 3.6, uw)
        self.assertAlmostEqual(ue.get_psets(e)["Pset_WindowCommon"]["ThermalTransmittance"], uw, places=3)
        design = doc.ifc.opening_design(e)
        single = window_thermal.uw(dataclasses.replace(design, glass=0.006), 1.2, 1.2, "aluminium")[0]
        self.assertGreater(single, uw + 1.0)
        pvc = window_thermal.uw(design, 1.2, 1.2, "plastic")[0]
        self.assertLess(pvc, uw)
        self.assertIsNone(window_thermal.uw(joinery.Design(rows=(joinery.Row((joinery.Cell("fixed", "panel"),)),)),
                                            1.0, 1.0, "aluminium"))


class Bridges(unittest.TestCase):
    """0.612: a 20 × 20 cm concrete column in an outer wall — with ETICS in front of it its U about 0,79 (1,9 times the
    wall's: passes), in a plain 20 cm masonry wall about 3,7 (2,3 times: fails the REH's twice)."""

    def _ratio(self, wall_key):
        from arqbim.verify import check, project
        doc = Document()
        corners = [np.array(p) for p in ((0.0, 0, 0), (6.0, 0, 0), (6.0, 4, 0), (0.0, 4, 0))]
        walls = bim.add_wall_loop(doc, corners, catalog.BY_KEY[wall_key])
        bim.add_column(doc, np.array((3.0, 0.0, 0.0)), catalog.BY_KEY["pilar_20"])
        host = next(w for w in walls if doc.ifc.structure_cuts(w))
        s = dict(project.settings(doc))
        s.update(country="PT", climate_winter="I2")
        doc.ifc.set_verify_settings(s)
        found = [f for f in check.check(doc, project.settings(doc), force=True).findings
                 if f.rule.id == "PT-REH-ponte-termica-plana" and f.subject.id == host]
        return doc.ifc.thermal_bridges(host)[0][1], found[0]

    def test_column_in_walls(self):
        u, finding = self._ratio("parede_etics_6")
        self.assertAlmostEqual(u, 0.79, delta=0.03)
        self.assertEqual(finding.status, "ok")
        u, finding = self._ratio("parede_alv_20")
        self.assertAlmostEqual(u, 1.0 / (0.17 + 0.20 / 2.0), delta=0.1)
        self.assertEqual(finding.status, "fail")


class Envelope(unittest.TestCase):
    """0.610: the thermal envelope by itself — a living room and a garage side by side: the walls round the living
    room on the outside, the wall between them in contact with a non-useful space, the garage's own outer wall not part
    of it; the roofs outside; no rooms: IsExternal."""

    def test_house_with_garage(self):
        from arqbim.model import drawings, graphic_rules, thermal_envelope
        doc = Document()
        spec = catalog.BY_KEY["parede_alv_20"]
        corners = [np.array(p) for p in ((0.0, 0, 0), (10.0, 0, 0), (10.0, 6, 0), (0.0, 6, 0))]
        loop = bim.add_wall_loop(doc, corners, spec)
        before = thermal_envelope.classify(doc)
        self.assertTrue(all(before[g] == "exterior" for g in loop))       # (no rooms: by IsExternal)
        inner = bim.add_wall(doc, np.array((6.0, 0, 0)), np.array((6.0, 6, 0)), spec)
        bim.add_room(doc, (3.0, 3.0), "Sala")
        garage = bim.add_room(doc, (8.0, 3.0), "Garagem")
        bim.set_room_use(doc, [garage], "garagem")
        found = thermal_envelope.classify(doc)
        self.assertEqual(found[inner], "enu")
        from arqbim.verify import reader
        facts = reader.read(doc)
        self.assertEqual(len(facts.dwellings), 1)                          # (0.611: the garage alone is no dwelling)
        self.assertNotIn(garage, facts.of_room)
        east = next(g for g in loop if min(abs(p[0] - 10.0) for p in doc.ifc.wall_axis(g)[:2]) < 0.2
                    and abs(doc.ifc.wall_axis(g)[0][0] - doc.ifc.wall_axis(g)[1][0]) < 0.2)
        west = next(g for g in loop if min(abs(p[0]) for p in doc.ifc.wall_axis(g)[:2]) < 0.2
                    and abs(doc.ifc.wall_axis(g)[0][0] - doc.ifc.wall_axis(g)[1][0]) < 0.2)
        self.assertIsNone(found[east])                                      # (the garage's to the outside)
        self.assertEqual(found[west], "exterior")
        lines = graphic_rules.legend(found, graphic_rules.ENVELOPE)
        self.assertEqual([c for _l, c, _g in lines][:2], ["#e15759", "#4e79a7"])
        # (the plan on paper, coloured by it: the outer walls red, the one to the garage blue)
        storey = doc.active_storey
        from arqbim.model import view_templates as templates_model
        tpl = templates_model.ViewTemplate("Envolvente", rule=graphic_rules.ENVELOPE)
        doc.templates = [tpl]
        doc.view_templates = {("plan", storey): tpl.uid}
        plan = drawings.plan(doc, storey, "Envolvente")
        keys = {h for _r, h in plan.fills}
        self.assertIn("colour:#e15759", keys)
        self.assertIn("colour:#4e79a7", keys)


class EnvelopeSlabs(unittest.TestCase):
    """0.626: the slabs between storeys in the thermal envelope, by the rooms over and under them — a terrace over a
    room on the outside, a room over a garage in contact with a non-useful space, a floor between two rooms of the
    house not part of it."""

    def _two_storeys(self, under, over):
        from arqbim.model import thermal_envelope
        doc = Document()
        spec = catalog.BY_KEY["parede_alv_20"]
        corners = ((0.0, 0.0), (6.0, 0.0), (6.0, 5.0), (0.0, 5.0))
        bim.add_wall_loop(doc, [np.array((x, y, 0.0)) for x, y in corners], spec)
        low = bim.add_room(doc, (3.0, 2.5), under[0])
        if under[1]:
            bim.set_room_use(doc, [low], under[1])
        bim.add_slab(doc, np.array((0.0, 0.0, 0.0)), 6.0, 5.0, catalog.BY_KEY["laje_15"])
        upper = bim.add_storey(doc, "Piso 1", 3.0)
        floor = bim.add_slab(doc, np.array((0.0, 0.0, 3.0)), 6.0, 5.0, catalog.BY_KEY["laje_15"], storey=upper)
        if over is not None:
            bim.add_wall_loop(doc, [np.array((x, y, 3.0)) for x, y in corners], spec, storey=upper)
            bim.add_room(doc, (3.0, 2.5), over, storey=upper)
        return thermal_envelope.classify(doc)[floor]

    def test_terrace_over_a_room(self):
        self.assertEqual(self._two_storeys(("Sala", None), None), "exterior")

    def test_room_over_a_garage(self):
        self.assertEqual(self._two_storeys(("Garagem", "garagem"), "Quarto"), "enu")

    def test_between_two_rooms(self):
        self.assertIsNone(self._two_storeys(("Sala", None), "Quarto"))

    def test_over_a_garage_with_nothing_above(self):
        self.assertIsNone(self._two_storeys(("Garagem", "garagem"), None))  # (a garage's own roof: not the envelope)


class Sheet(unittest.TestCase):
    """0.627: the thermal sheet as a table — the envelope's walls and slabs and the windows to the outside, with their
    areas, their U's and the REH's highest U for the zone chosen."""

    def _house(self):
        doc = Document()
        spec = catalog.BY_KEY["parede_alv_20"]
        corners = [np.array(p) for p in ((0.0, 0, 0), (10.0, 0, 0), (10.0, 6, 0), (0.0, 6, 0))]
        loop = bim.add_wall_loop(doc, corners, spec)
        inner = bim.add_wall(doc, np.array((6.0, 0, 0)), np.array((6.0, 6, 0)), spec)
        bim.add_room(doc, (3.0, 3.0), "Sala")
        garage = bim.add_room(doc, (8.0, 3.0), "Garagem")
        bim.set_room_use(doc, [garage], "garagem")
        slab = bim.add_slab(doc, np.array((0.0, 0.0, 0.0)), 10.0, 6.0, catalog.BY_KEY["laje_15"])
        south = next(g for g in loop if all(abs(p[1]) < 0.2 for p in doc.ifc.wall_axis(g)[:2]))
        west = next(g for g in loop if all(abs(p[0]) < 0.2 for p in doc.ifc.wall_axis(g)[:2]))
        frame = bim.wall_frame(doc, south)
        window = bim.add_opening(doc, south, catalog.OPENING_BY_KEY["janela_120"], frame, 2.0, 1)
        side = bim.add_opening(doc, west, catalog.OPENING_BY_KEY["janela_120"], bim.wall_frame(doc, west), 3.0, 1)
        return doc, loop, inner, slab, window, side

    def test_facing(self):
        from arqbim.model import thermal_table
        letters = ("N", "E", "S", "O")
        self.assertEqual(thermal_table.facing((0.0, 1.0), letters), "N")
        self.assertEqual(thermal_table.facing((1.0, 0.0), letters), "E")
        self.assertEqual(thermal_table.facing((0.0, -1.0), letters), "S")
        self.assertEqual(thermal_table.facing((-1.0, 0.0), letters), "O")
        self.assertEqual(thermal_table.facing((1.0, 1.0), letters), "NE")
        self.assertEqual(thermal_table.facing((-1.0, -1.0), letters), "SO")
        self.assertEqual(thermal_table.facing((0.0, 0.0), letters), "")

    def test_table(self):
        from arqbim.model import schedules, thermal_table
        from arqbim.verify import project
        doc, loop, inner, slab, window, side = self._house()
        found = schedules.rows(doc, "thermal")
        self.assertIs(found, thermal_table.rows(doc))                       # (kept until the document changes)
        self.assertEqual(schedules.counts(doc)["thermal"], len(found))
        by = {r["guid"]: r for r in found}
        self.assertEqual(by[inner]["envelope"], "Em contacto com espaço não útil")
        self.assertEqual(by[slab]["envelope"], "Em contacto com o solo")
        self.assertEqual(by[slab]["element"], "Pavimento")
        outer = [by[g] for g in loop if g in by]
        self.assertGreaterEqual(len(outer), 3)                              # (the garage's own east wall: not in it)
        self.assertTrue(all(r["element"] == "Parede" and r["u_max"] == "—" and r["status"] == "" for r in outer))
        self.assertTrue(all(abs(r["u"] - 1.61) < 0.02 and r["area"] > 5.0 for r in outer))
        self.assertEqual((by[window]["element"], by[window]["facing"]), ("Vão envidraçado", "S"))
        self.assertEqual(by[side]["facing"], "O")
        self.assertAlmostEqual(by[window]["area"], 1.44, places=2)
        self.assertTrue(2.8 < by[window]["u"] < 3.6)
        # the winter zone chosen: the highest U beside each outer wall, and whether it passes
        s = dict(project.settings(doc))
        s.update(country="PT", climate_winter="I2")
        doc.ifc.set_verify_settings(s)
        doc.revision = getattr(doc, "revision", 0) + 1
        again = {r["guid"]: r for r in schedules.rows(doc, "thermal")}
        walls = [again[g] for g in loop if g in again and again[g]["envelope"] == "Em contacto com o exterior"]
        self.assertTrue(walls and all(r["u_max"] == "≤ 0,60" and r["status"] == "Não cumpre" for r in walls))
        self.assertEqual((again[inner]["u_max"], again[inner]["status"]), ("—", ""))   # (no rule for it yet)
        bim.set_type(doc, walls[0]["guid"], catalog.BY_KEY["parede_etics_6"])
        fixed = {r["guid"]: r for r in schedules.rows(doc, "thermal")}[walls[0]["guid"]]
        self.assertEqual(fixed["status"], "Cumpre")
        self.assertEqual(thermal_table.limits("I2"), {"wall": 0.60, "roof": 0.45})
        self.assertEqual(thermal_table.limits(""), {})

    def test_empty(self):
        from arqbim.model import schedules
        self.assertEqual(schedules.rows(Document(), "thermal"), [])


if __name__ == "__main__":
    unittest.main()
