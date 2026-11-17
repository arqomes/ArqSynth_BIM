"""0.641 — the fire safety equipment (chapter D, step 4, of docs/PLANO-RECURSOS-EM-FALTA.md): the seven kinds as
points (their IFC classes, their plan symbols, their tool), the extinguishers a storey with rooms outside the dwellings
asks for, the proposal (made in one step, taken away whole), the table, the SCIE's rules with «Corrigir», the safety
sheet."""

import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim.ifc import catalog  # noqa: E402
from arqbim.ifc.electrical import FIRE, FIRE_CLASSES, POINTS, point_symbol  # noqa: E402
from arqbim.model import bim, fire_equipment, schedules  # noqa: E402
from arqbim.model.document import Document  # noqa: E402
from arqbim.verify import project  # noqa: E402


def shop(length=16.0, depth=8.0, split=12.0):
    """A shop `split` × `depth` with a door out on its south wall and a store room behind it, a door between them —
    neither of a dwelling —, Portugal's regulations chosen. Returns (doc, {name: room GlobalId})."""
    doc = Document()
    spec = catalog.BY_KEY["parede_alv_20"]
    outer = bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0, 0), (length, 0, 0), (length, depth, 0),
                                                         (0.0, depth, 0))], spec)
    middle = bim.add_wall(doc, np.array((split, 0.0, 0.0)), np.array((split, depth, 0.0)), spec)
    door = catalog.OPENING_BY_KEY["porta_90"]
    bim.add_opening(doc, outer[0], door, bim.wall_frame(doc, outer[0]), 5.0, -1)
    bim.add_opening(doc, middle, door, bim.wall_frame(doc, middle), 3.0, -1)
    rooms = {"Loja": bim.add_room(doc, (split / 2.0, depth / 2.0), "Loja"),
             "Arrumos": bim.add_room(doc, ((split + length) / 2.0, depth / 2.0), "Arrumos")}
    s = dict(project.settings(doc))
    s.update(country="PT")
    doc.ifc.set_verify_settings(s)
    return doc, rooms


class Kinds(unittest.TestCase):

    def test_the_seven(self):
        doc = Document()
        bim.add_wall(doc, np.array((0.0, 0.0, 0.0)), np.array((9.0, 0.0, 0.0)), catalog.BY_KEY["parede_alv_15"])
        ifc = doc.ifc
        cable = {"alarm_button", "siren", "smoke_detector", "emergency_light"}
        for k, kind in enumerate(FIRE):
            g = bim.add_point(doc, (1.0 + k, 0.08), kind, 0.0)
            e = ifc.by_guid(g)
            self.assertEqual(e.is_a(), POINTS[kind][0])
            self.assertEqual(ifc.kind_of(g), "electrical")              # (put, drawn and edited as a point is)
            self.assertEqual(ifc.point_params(g)["kind"], kind)
            self.assertEqual(ifc.point_params(g)["height"], POINTS[kind][3])
            self.assertEqual([p.Name for p in ifc.ports(g)], ["cable"] if kind in cable else [])
            self.assertTrue(doc.get(g).name.endswith(" 1"), doc.get(g).name)    # (numbered among its own kind)
            lines, solids = point_symbol(kind, (0.0, 0.0, 0.0), 0.0, 0.1)
            self.assertGreater(len(lines) + len(solids), 0)
        self.assertEqual(ifc.by_guid(next(e_["guid"] for e_ in fire_equipment.equipment(doc)
                                          if e_["kind"] == "extinguisher")).ObjectType, "FIREEXTINGUISHER")
        self.assertEqual(len(fire_equipment.equipment(doc)), 7)
        self.assertEqual(doc.ifc.validate(express_rules=True), [])
        again = bim.add_point(doc, (8.5, 0.08), "extinguisher", 0.0)
        self.assertEqual(doc.get(again).name, "Extintor 2")
        self.assertEqual(set(FIRE_CLASSES), {"IfcFireSuppressionTerminal", "IfcAlarm", "IfcSensor", "IfcLightFixture",
                                             "IfcDiscreteAccessory"})

    def test_the_tools(self):
        from arqbim.tools.electrical import ElectricalTool, FireEquipmentTool
        self.assertEqual(FireEquipmentTool.KINDS, FIRE)
        self.assertFalse(set(ElectricalTool.KINDS) & set(FIRE))            # (not in the electrical points' list)
        self.assertIn("outlet", ElectricalTool.KINDS)
        self.assertEqual(FireEquipmentTool.name, "fire_equipment")
        # the extinguisher's handle no higher than 1,20 m: its middle and half its height
        self.assertLessEqual(POINTS["extinguisher"][3] + POINTS["extinguisher"][2][2] / 2.0, 1.20 + 1e-9)


class Asked(unittest.TestCase):

    def test_a_shop(self):
        doc, rooms = shop()
        floors = fire_equipment.floors(doc)
        self.assertEqual(len(floors), 1)
        floor = floors[0]
        self.assertEqual((set(floor["rooms"]), floor["needed"], floor["has"], floor["ok"]),
                         (set(rooms.values()), 2, 0, False))
        self.assertAlmostEqual(floor["area"], 11.8 * 7.8 + 3.8 * 7.8, places=1)
        self.assertEqual(fire_equipment.distances(doc), {rooms["Loja"]: None, rooms["Arrumos"]: None})
        one = bim.add_point(doc, (0.1, 4.0), "extinguisher", 270.0)        # (on the west wall, far from the doors)
        far = fire_equipment.distances(doc)
        self.assertAlmostEqual(far[rooms["Arrumos"]], float(np.hypot(12.0 - 0.1, 3.45 - 4.0)), places=0)
        self.assertGreater(far[rooms["Loja"]], 10.0)
        self.assertEqual(fire_equipment.floors(doc)[0]["has"], 1)
        self.assertIsNotNone(doc.get(one))

    def test_a_house_asks_nothing(self):
        from test_verificacao import t2_house
        doc = Document()
        t2_house(doc)
        self.assertEqual(fire_equipment.floors(doc), [])                    # (every room is of the dwelling)
        self.assertEqual(fire_equipment.distances(doc), {})
        self.assertEqual(bim.propose_fire(doc), [])
        self.assertEqual(schedules.rows(doc, "fire_equipment"), [])

    def test_by_the_area(self):
        doc, _rooms = shop(length=44.0, depth=12.0, split=40.0)             # (40 × 12 and 4 × 12: over 400 m²)
        self.assertEqual(fire_equipment.floors(doc)[0]["needed"], 3)


class Proposal(unittest.TestCase):

    def test_made_and_taken_away(self):
        doc, rooms = shop()
        items = bim.propose_fire(doc)
        kinds = [k for k, _p, _i, _h in items]
        self.assertEqual((kinds.count("exit_sign"), kinds.count("emergency_light"), kinds.count("extinguisher")),
                         (1, 3, 2))                                         # (a light over the door out, one a room)
        sign = next(i for i in items if i[0] == "exit_sign")
        self.assertAlmostEqual(sign[1][1], 0.10, places=2)                  # (on the south wall's inner face)
        self.assertAlmostEqual(sign[2][1], 1.0, places=6)                   # (turned into the room)
        steps = len(doc._undo)
        made = bim.apply_fire_proposal(doc, items)
        self.assertEqual((len(made), len(doc._undo)), (6, steps + 1))       # (one undo step)
        floor = fire_equipment.floors(doc)[0]
        self.assertEqual((floor["has"], floor["ok"]), (2, True))
        self.assertTrue(all(d is not None and d < fire_equipment.REACH for d in fire_equipment.distances(doc).values()))
        lights = [e for e in fire_equipment.equipment(doc) if e["kind"] == "emergency_light"]
        heights = sorted(round(doc.ifc.point_params(e["guid"])["height"], 2) for e in lights)
        self.assertEqual(heights[0], fire_equipment.OVER_SIGN)              # (over the sign)
        self.assertGreater(heights[-1], 2.5)                                # (the rooms': just under the ceiling)
        self.assertEqual(bim.propose_fire(doc), [])                         # (again: it is all there)
        self.assertEqual(doc.ifc.validate(express_rules=True), [])
        by_hand = bim.add_point(doc, (6.0, 7.9), "hose_reel", 180.0)
        self.assertEqual(bim.remove_fire_proposal(doc), 6)
        self.assertEqual([e["guid"] for e in fire_equipment.equipment(doc)], [by_hand])   # (what was put by hand stays)
        self.assertEqual(bim.remove_fire_proposal(doc), 0)

    def test_until_every_door_is_within_reach(self):
        doc, _rooms = shop(length=44.0, depth=12.0, split=40.0)
        bim.apply_fire_proposal(doc, bim.propose_fire(doc))
        floor = fire_equipment.floors(doc)[0]
        self.assertGreaterEqual(floor["has"], 3)
        self.assertLessEqual(floor["has"], fire_equipment.MOST)
        self.assertTrue(all(d <= fire_equipment.REACH for d in fire_equipment.distances(doc).values()),
                        fire_equipment.distances(doc))


class Records(unittest.TestCase):

    def test_table(self):
        doc, _rooms = shop()
        first = schedules.rows(doc, "fire_equipment")
        self.assertEqual([(r["item"], r["count"], r["asked"], r["status"]) for r in first],
                         [("Extintor", 0, "≥ 2", "Não cumpre")])           # (asked for, none there)
        bim.apply_fire_proposal(doc, bim.propose_fire(doc))
        rows = {r["item"]: r for r in schedules.rows(doc, "fire_equipment")}
        self.assertEqual((rows["Extintor"]["count"], rows["Extintor"]["status"]), (2, "Cumpre"))
        self.assertEqual((rows["Iluminação de emergência"]["count"], rows["Sinal de saída"]["count"]), (3, 1))
        self.assertEqual(rows["Sinal de saída"]["asked"], "")
        self.assertEqual(schedules.counts(doc)["fire_equipment"], 3)
        from arqbim.ui import tables_panel
        self.assertIn("fire_equipment", dict(tables_panel.GROUPS)["regulations"])

    def test_rules_and_fix(self):
        from arqbim.verify import check, fixes
        doc, rooms = shop()

        def found():
            return {(f.rule.id, f.subject.id): f for f in
                    check.check(doc, project.settings(doc), force=True).findings if "extintores" in f.rule.id}

        first = found()
        self.assertEqual([(k[0], f.status) for k, f in first.items()], [("PT-SCIE-extintores-numero", "fail")])
        bim.add_point(doc, (0.1, 4.0), "extinguisher", 270.0)               # (one, far from the store room's door)
        second = found()
        self.assertEqual(sum(1 for f in second.values() if f.rule.id.endswith("numero") and f.status == "fail"), 1)
        far = second[("PT-SCIE-extintores-distancia", rooms["Loja"])]
        self.assertEqual((far.status, far.limit), ("ok", 15.0))             # (11,9 m)
        number = next(f for f in second.values() if f.rule.id.endswith("numero"))
        self.assertIn("2", check.message(number))
        words, do = fixes.fix_for(doc, number)
        self.assertIn("equipamentos de incêndio", words)
        do()
        self.assertTrue(all(f.status == "ok" for f in found().values()))
        self.assertIsNone(fixes.fix_for(doc, next(iter(found().values()))))

    def test_safety_sheet(self):
        from arqbim.model import fire_sheet
        doc, _rooms = shop()
        bim.apply_fire_proposal(doc, bim.propose_fire(doc))
        data = fire_sheet.data(doc)
        self.assertIn(("Térreo", "Extintor", 2, "≥ 2", "Cumpre"), data["equipment"])
        page = fire_sheet.report_html(doc)
        self.assertIn("Equipamentos", page)
        self.assertIn("Sinal de saída", page)


if __name__ == "__main__":
    unittest.main()
