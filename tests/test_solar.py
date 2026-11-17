"""0.639 — the glazed openings' solar factor (chapter B, step 4, of docs/PLANO-RECURSOS-EM-FALTA.md): the glass's g,
the sun protection (said on the window, or drawn on its type), the way it faces, the REH's highest by the thermal
inertia and the summer zone; the thermal table, the Verifier's rule with «Corrigir»."""

import dataclasses
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

import ifcopenshell.util.element as ue  # noqa: E402

from arqbim.core import solar  # noqa: E402
from arqbim.model import bim, schedules, solar_gain  # noqa: E402
from arqbim.model.document import Document  # noqa: E402
from arqbim.verify import project  # noqa: E402
from test_verificacao import t2_house  # noqa: E402


class Numbers(unittest.TestCase):
    """The REH's numbers (to confirm)."""

    def test_glass_and_protection(self):
        self.assertEqual([solar.glass_g(x) for x in (0.006, 0.024, 0.040)], [0.85, 0.75, 0.65])
        self.assertEqual(solar.total(0.75), 0.75)                           # (no protection: the glass's)
        self.assertEqual(solar.total(0.75, "roller", "light"), 0.04)        # (over the reference double glass)
        self.assertEqual(solar.total(0.75, "roller", "dark"), 0.09)
        self.assertEqual(solar.total(0.75, "curtain", "medium"), 0.46)
        self.assertEqual(solar.total(0.40, "curtain", "medium"), round(0.40 * 0.46 / 0.75, 3))   # (a solar glass)
        self.assertEqual(solar.total(0.85, "roller", "light", single=True), 0.07)
        self.assertEqual(solar.total(0.75, "what"), 0.75)
        self.assertEqual(solar.tone_of((0.9, 0.9, 0.85)), "light")
        self.assertEqual(solar.tone_of((0.5, 0.45, 0.4)), "medium")
        self.assertEqual(solar.tone_of((0.1, 0.1, 0.1)), "dark")

    def test_facing(self):
        self.assertAlmostEqual(solar.azimuth((0.0, 1.0)), 0.0)              # (the plan's +Y: north)
        self.assertAlmostEqual(solar.azimuth((1.0, 0.0)), 90.0)
        self.assertAlmostEqual(solar.azimuth((0.0, -1.0)), 180.0)
        self.assertAlmostEqual(solar.azimuth((-1.0, 0.0)), 270.0)
        self.assertIsNone(solar.azimuth((0.0, 0.0)))
        self.assertTrue(all(solar.faces_north(a) for a in (0.0, 30.0, 45.0, 315.0, 340.0)))   # (NW to NE)
        self.assertFalse(any(solar.faces_north(a) for a in (50.0, 90.0, 180.0, 270.0, 310.0)))
        self.assertFalse(solar.faces_north(None))

    def test_limit(self):
        self.assertIsNone(solar.limit("media", "V2", 0.05))                 # (5 % of the floor or less: none asked)
        self.assertEqual(solar.limit("media", "V2", 0.10), 0.56)
        self.assertEqual(solar.limit("forte", "V3", 0.15), 0.50)
        self.assertEqual(solar.limit("media", "V2", 0.30), 0.28)            # (over 15 %: 0,56 × 0,15 / 0,30)
        self.assertEqual(solar.limit("fraca", "V1", 0.10), 0.15)
        self.assertEqual(solar.limit("fraca", "V3", 0.10), 0.10)
        self.assertEqual(solar.limit("", "V1", 0.10), 0.56)                 # (not chosen: counts as medium)
        self.assertIsNone(solar.limit("media", "", 0.10))                   # (no summer zone)
        self.assertIsNone(solar.limit("media", "V2", None))


def house(**settings):
    """tests/test_verificacao.t2_house in Portugal, summer zone V2: each room with a window and a French door, the
    living room's and the kitchen's to the south, the bedrooms' to the north."""
    doc = Document()
    rooms, walls = t2_house(doc)
    s = dict(project.settings(doc))
    s.update(country="PT", climate_summer="V2")
    s.update(settings)
    doc.ifc.set_verify_settings(s)
    return doc, rooms


def named(doc, name):
    return next(r for r in solar_gain.windows(doc).values() if r["name"] == name)


class Openings(unittest.TestCase):

    def test_read(self):
        doc, rooms = house()
        found = solar_gain.windows(doc)
        self.assertEqual(len(found), 8)                                     # (4 windows and 4 French doors)
        south = [r for r in found.values() if not r["north"]]
        north = [r for r in found.values() if r["north"]]
        self.assertEqual((len(south), len(north)), (4, 4))
        self.assertEqual({r["azimuth"] for r in south}, {180.0})
        self.assertEqual({r["room"] for r in south}, {rooms["Sala"], rooms["Cozinha"]})
        for r in south:                                                     # (no protection: the double glass's 0,75)
            self.assertEqual((r["g"], r["g_how"], r["protection"], r["gt"]), (0.75, "glass", "", 0.75))
            self.assertAlmostEqual(r["ratio"], (1.44 + 3.08) / 18.24, places=3)        # (25 % of the floor)
            self.assertEqual(r["gt_max"], round(0.56 * 0.15 / r["ratio"], 3))          # (over 15 %: less)
            self.assertEqual((r["why"], r["ok"]), ("", False))
        for r in north:
            self.assertEqual((r["gt_max"], r["why"], r["ok"]), (None, "north", None))
        self.assertIs(solar_gain.windows(doc), found)                       # (kept until the document changes)

    def test_settings(self):
        doc, _rooms = house(climate_summer="")
        self.assertEqual({r["why"] for r in solar_gain.windows(doc).values()}, {"north", "no_zone"})
        self.assertEqual(solar_gain.settings_of(doc), ("media", ""))
        bim.set_verify_settings(doc, dict(project.settings(doc), climate_summer="V3", thermal_inertia="fraca"))
        self.assertEqual(solar_gain.settings_of(doc), ("fraca", "V3"))
        r = named(doc, "Janela 1")
        self.assertEqual(r["gt_max"], round(0.10 * 0.15 / r["ratio"], 3))
        self.assertIn("thermal_inertia", project.DEFAULTS)
        self.assertEqual(set(project.THERMAL_INERTIAS) - {""}, set(solar.INERTIAS))

    def test_protection_said_on_the_window(self):
        doc, _rooms = house()
        guid = named(doc, "Janela 1")["guid"]
        steps = len(doc._undo)
        bim.set_solar_protection(doc, guid, "roller", "light")
        self.assertEqual(len(doc._undo), steps + 1)
        r = solar_gain.of_window(doc, guid)
        self.assertEqual((r["protection"], r["tone"], r["where"], r["gt"], r["ok"]),
                         ("roller", "light", "chosen", 0.04, True))
        self.assertEqual(solar_gain.protection_text(r), "Estore (persiana exterior), cor clara")
        bim.set_solar_protection(doc, guid, "blind", "dark")                # (an inside blind, dark: 0,69)
        r = solar_gain.of_window(doc, guid)
        self.assertEqual((r["gt"], r["ok"]), (0.69, False))
        bim.set_glass_solar_factor(doc, guid, 0.35)                         # (the maker's: a solar control glass)
        r = solar_gain.of_window(doc, guid)
        self.assertEqual((r["g"], r["g_how"], r["gt"]), (0.35, "manual", round(0.35 * 0.69 / 0.75, 3)))
        self.assertTrue(r["ok"])
        bim.set_glass_solar_factor(doc, guid, None)
        bim.set_solar_protection(doc, guid, None)                           # (as its type is drawn again: none)
        r = solar_gain.of_window(doc, guid)
        self.assertEqual((r["g_how"], r["protection"], r["where"], r["gt"]), ("glass", "", "", 0.75))
        self.assertEqual(doc.ifc.validate(express_rules=True), [])

    def test_protection_drawn_on_the_type(self):
        """A type with an estore (its box's height) or portadas: the protection comes from the design, its colour
        from the material's; «nenhuma» said on a window takes it away for that one."""
        doc, _rooms = house()
        ifc = doc.ifc
        guid = named(doc, "Janela 1")["guid"]
        e = ifc.by_guid(guid)
        type_ = ue.get_type(e)
        design = ifc.opening_design(e)
        width, height = ifc._opening_type_size(type_)
        ifc.set_opening_design(type_, dataclasses.replace(design, shutter=0.18, shutter_material="aluminio"),
                               width, height)
        found = ifc.window_solar(e)
        self.assertEqual((found["protection"], found["where"]), ("roller", "design"))
        self.assertIn(found["tone"], solar.TONES)
        self.assertLessEqual(found["gt"], 0.09)
        ifc.set_opening_design(type_, dataclasses.replace(design, louvres="pair"), width, height)
        self.assertEqual(ifc.window_solar(e)["protection"], "louvres")
        bim.set_solar_protection(doc, guid, "none")
        r = solar_gain.of_window(doc, guid)
        self.assertEqual((r["protection"], r["where"], r["gt"]), ("", "chosen", 0.75))


class Verifier(unittest.TestCase):

    def test_rule_and_fix(self):
        from arqbim.verify import check, fixes
        doc, _rooms = house()

        def found():
            return [f for f in check.check(doc, project.settings(doc), force=True).findings
                    if f.rule.id == "PT-REH-fator-solar"]

        first = found()
        self.assertEqual(len(first), 4)                                     # (the south ones: the north's are exempt)
        self.assertTrue(all(f.status == "fail" and f.rule.severity == "error" for f in first))
        self.assertIn("0,75", check.message(first[0]))
        self.assertIn("máximo 0,34", check.message(first[0]))
        words, do = fixes.fix_for(doc, first[0])
        self.assertIn("persiana exterior", words)
        do()
        after = {f.subject.id: f for f in found()}
        self.assertEqual(after[first[0].subject.id].status, "ok")
        self.assertIsNone(fixes.fix_for(doc, after[first[0].subject.id]))
        self.assertEqual(sum(1 for f in after.values() if f.status == "fail"), 3)
        # with no summer zone chosen nothing is asked
        bim.set_verify_settings(doc, dict(project.settings(doc), climate_summer=""))
        self.assertEqual(found(), [])

    def test_table(self):
        doc, _rooms = house()
        guid = named(doc, "Janela 1")["guid"]
        bim.set_solar_protection(doc, guid, "roller", "light")
        rows = {r["name"]: r for r in schedules.rows(doc, "thermal") if r["element"] == "Vão envidraçado"}
        self.assertEqual(len(rows), 8)
        one = rows["Janela 1"]
        self.assertEqual((one["facing"], one["protection"], one["gt"], one["gt_max"], one["status"]),
                         ("S", "Estore (persiana exterior), cor clara", 0.04, "≤ 0,34", "Cumpre"))
        two = rows["Janela 2"]
        self.assertEqual((two["protection"], two["gt"], two["status"]), ("nenhuma", 0.75, "Não cumpre"))
        north = rows["Janela 3"]
        self.assertEqual((north["facing"], north["gt_max"], north["status"]), ("N", "isento: virado a norte", ""))
        self.assertIn("gt", schedules.CATEGORIES["thermal"][1])
        walls = [r for r in schedules.rows(doc, "thermal") if r["element"] == "Parede"]
        self.assertTrue(all(r["gt"] is None and r["protection"] == "" for r in walls))


if __name__ == "__main__":
    unittest.main()
