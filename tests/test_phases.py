"""0.603– — the phases of a renovation (chapter A of docs/PLANO-RECURSOS-EM-FALTA.md): what is drawn takes the phase
being drawn with, the Demolish tool, the openings in existing walls, the tables by phase."""

import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim.core.transform import translation  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim  # noqa: E402
from arqbim.model.document import Document, read_file  # noqa: E402

WALL = catalog.BY_KEY["parede_alv_20"]


def wall(doc, x0, y0, x1, y1):
    return bim.add_wall(doc, np.array((x0, y0, 0.0)), np.array((x1, y1, 0.0)), WALL)


class DrawingPhase(unittest.TestCase):
    """0.603: the footer's «A desenhar»: what a command makes takes that phase."""

    def test_no_phases_no_phase(self):
        doc = Document()
        self.assertIsNone(doc.drawing_phase)                    # (a project with no phases: nothing given)
        w = wall(doc, 0, 0, 5, 0)
        self.assertIsNone(doc.status_of(w))

    def test_first_phase_then_new(self):
        doc = Document()
        old = wall(doc, 0, 0, 5, 0)
        bim.set_status(doc, [old], "EXISTING")
        self.assertEqual(doc.status_of(old), "EXISTING")
        self.assertEqual(doc.drawing_phase, "NEW")             # (the project has phases now)
        new = wall(doc, 0, 3, 5, 3)
        self.assertEqual(doc.status_of(new), "NEW")
        doc.drawing_phase = "EXISTING"                          # (the survey: drawn as it is)
        surveyed = wall(doc, 0, 6, 5, 6)
        self.assertEqual(doc.status_of(surveyed), "EXISTING")
        doc.undo()                                              # (its phase goes with it: one step)
        self.assertIsNone(doc.get(surveyed))
        self.assertEqual(doc.status_of(old), "EXISTING")
        doc.undo()
        doc.undo()                                              # (the first phase undone: no phases again)
        self.assertIsNone(doc.status_of(old))
        self.assertIsNone(doc.drawing_phase)
        doc.redo()
        self.assertEqual(doc.drawing_phase, "NEW")

    def test_door_and_copy(self):
        doc = Document()
        old = wall(doc, 0, 0, 5, 0)
        bim.set_status(doc, [old], "EXISTING")
        frame = bim.wall_frame(doc, old)
        door = bim.add_opening(doc, old, catalog.OPENING_BY_KEY["porta_80"], frame, 1.0, -1)
        self.assertEqual(doc.status_of(door), "NEW")           # (a new door in an existing wall is new)
        self.assertEqual(doc.status_of(old), "EXISTING")       # (the wall stays as it is)
        made = bim.copy_objects(doc, [old], [translation((0.0, 5.0, 0.0))], "copiar")
        copies = [g for g in made if doc.get(g) is not None and doc.ifc.by_guid(g).is_a("IfcWall")]
        self.assertTrue(copies)
        self.assertTrue(all(doc.status_of(g) == "NEW" for g in copies))      # (what is copied is new, as in professional BIM programs)

    def test_split_keeps_phase(self):
        """0.604: splitting an existing wall is not building a new one — both parts stay existing."""
        doc = Document()
        old = wall(doc, 0, 0, 6, 0)
        bim.set_status(doc, [old], "EXISTING")
        other = bim.split_wall(doc, old, 2.0)
        self.assertEqual(doc.status_of(old), "EXISTING")
        self.assertEqual(doc.status_of(other), "EXISTING")
        plain = wall(doc, 0, 4, 6, 4)                           # (drawn now: new)
        doc.drawing_phase = "EXISTING"
        part = bim.split_wall(doc, plain, 3.0)
        self.assertEqual(doc.status_of(part), "NEW")           # (a new wall's half is new, whatever is drawn now)

    def test_demolish_click(self):
        """0.605: the hammer's click — existing (or no phase) → to demolish, with its door; again → existing; a new
        one refused."""
        doc = Document()
        old = wall(doc, 0, 0, 5, 0)
        door = bim.add_opening(doc, old, catalog.OPENING_BY_KEY["porta_80"], bim.wall_frame(doc, old), 1.0, -1)
        self.assertEqual(bim.demolish(doc, [old]), "DEMOLISH")
        self.assertEqual(doc.status_of(old), "DEMOLISH")
        self.assertEqual(doc.status_of(door), "DEMOLISH")       # (the door in it goes too)
        self.assertEqual(doc.drawing_phase, "NEW")              # (the project has phases now)
        self.assertEqual(bim.demolish(doc, [old]), "EXISTING")
        self.assertEqual(doc.status_of(door), "EXISTING")
        new = wall(doc, 0, 3, 5, 3)
        with self.assertRaises(ValueError):
            bim.demolish(doc, [new])
        doc.undo()                                              # (the new wall)
        doc.undo()                                              # (back to existing)
        self.assertEqual(doc.status_of(old), "DEMOLISH")

    def test_demolish_stretch(self):
        """0.605: dragged along a wall: only that stretch to demolish, the rest as it was; one undo step."""
        doc = Document()
        old = wall(doc, 0, 0, 8, 0)
        bim.set_status(doc, [old], "EXISTING")
        before = len([o for o in doc.objects.values() if o.is_bim and o.ifc_class == "IfcWall"])
        middle = bim.demolish_part(doc, old, 5.0, 2.0)            # (either way along)
        walls = [o.id for o in doc.objects.values() if o.is_bim and o.ifc_class == "IfcWall"]
        self.assertEqual(len(walls), before + 2)
        self.assertEqual(doc.status_of(middle), "DEMOLISH")
        self.assertAlmostEqual(doc.ifc.wall_params(middle)[0], 3.0, places=3)
        rest = [g for g in walls if g != middle]
        self.assertTrue(all(doc.status_of(g) == "EXISTING" for g in rest))
        doc.undo()
        walls = [o.id for o in doc.objects.values() if o.is_bim and o.ifc_class == "IfcWall"]
        self.assertEqual(len(walls), before)
        self.assertEqual(doc.status_of(old), "EXISTING")
        end = bim.demolish_part(doc, old, 0.05, 3.0)             # (so near the start: from the start, one split)
        self.assertAlmostEqual(doc.ifc.wall_params(end)[0], 3.0, places=3)
        self.assertEqual(doc.status_of(end), "DEMOLISH")

    def test_new_door_in_existing_wall_on_paper(self):
        """0.606: a new door in an existing wall — in the «Alterações» plan the piece of wall it takes out is yellow
        (to demolish); in the «Existente» plan the door is not there and the wall is whole (no gap in what is cut)."""
        from shapely.geometry import Polygon
        from shapely.ops import unary_union
        from arqbim.model import drawings, graphic_rules
        from arqbim.model import view_templates as templates_model
        doc = Document()
        old = wall(doc, 0, 0, 6, 0)
        bim.set_status(doc, [old], "EXISTING")
        door = bim.add_opening(doc, old, catalog.OPENING_BY_KEY["porta_80"], bim.wall_frame(doc, old), 2.0, -1)
        self.assertEqual(doc.status_of(door), "NEW")
        storey = doc.active_storey
        existing, _proposal, changes = templates_model.phase_templates(lambda k: k)
        doc.templates = [existing, changes]
        yellow = "colour:" + graphic_rules.PHASE_COLOURS["DEMOLISH"]

        def plan_with(template):
            doc.view_templates = {("plan", storey): template.uid}
            return drawings.plan(doc, storey, "Planta")

        def cut_area(drawing):
            return unary_union([Polygon(r) for r, h in drawing.fills if h != yellow and len(r) >= 3]).area

        changed = plan_with(changes)
        pieces = [r for r, h in changed.fills if h == yellow]
        self.assertTrue(pieces)                                         # (the piece the door takes out: yellow)
        self.assertAlmostEqual(unary_union([Polygon(r) for r in pieces]).area, 0.8 * 0.2, delta=0.05)
        self.assertEqual(changed.phase_legend, ["EXISTING", "DEMOLISH", "NEW"])     # (0.607: its legend on paper)
        before = plan_with(existing)
        self.assertFalse([r for r, h in before.fills if h == yellow])
        self.assertGreater(cut_area(before), cut_area(changed) + 0.8 * 0.15)   # (the gap filled: about 0,8 × 0,2)
        doc.view_templates = {}
        plain = drawings.plan(doc, storey, "Planta")                     # (a view with no phases: as always)
        self.assertFalse([r for r, h in plain.fills if h == yellow])

    def test_wall_up(self):
        """0.606: «Emparedar» an existing window — to demolish, its opening closed by a new wall of the host's type, as
        wide and high as the opening, from its sill; one undo step."""
        doc = Document()
        old = wall(doc, 0, 0, 6, 0)
        frame = bim.wall_frame(doc, old)
        window = bim.add_opening(doc, old, catalog.OPENING_BY_KEY["janela_120"], frame, 2.0, 1)
        bim.set_status(doc, [old, window], "EXISTING")
        steps = len(doc._undo)
        new = bim.wall_up(doc, window)
        self.assertEqual(len(doc._undo), steps + 1)                    # (one undo step)
        self.assertEqual(doc.status_of(window), "DEMOLISH")
        self.assertEqual(doc.status_of(new), "NEW")
        length, height, thickness = doc.ifc.wall_params(new)
        self.assertAlmostEqual(thickness, doc.ifc.wall_params(old)[2], places=3)
        self.assertGreater(length, 1.0)
        box = doc.get(new).mesh.bounds()
        self.assertGreater(float(box[0][2]), 0.5)                       # (from the window's sill, not the floor)
        doc.undo()
        self.assertIsNone(doc.get(new))
        self.assertEqual(doc.status_of(window), "EXISTING")

    def test_tables(self):
        """0.607: «Quadro de alterações» — existing, to demolish, new and the proposal by category; «Resíduos de
        demolição» — what is to demolish by its LER code (the masonry and the plasters of a wall apart), the piece a
        new door takes out of an existing wall counted; nothing in a project with no phases."""
        from arqbim.model import phase_tables, schedules
        doc = Document()
        self.assertEqual(schedules.rows(doc, "phases"), [])
        a = wall(doc, 0, 0, 6, 0)
        b = wall(doc, 0, 5, 6, 5)
        bim.set_status(doc, [a, b], "EXISTING")
        bim.demolish(doc, [b])
        c = wall(doc, 0, 10, 4, 10)                              # (new)
        door = bim.add_opening(doc, a, catalog.OPENING_BY_KEY["porta_80"], bim.wall_frame(doc, a), 2.0, -1)
        self.assertEqual(doc.status_of(door), "NEW")
        rows = schedules.rows(doc, "phases")
        walls = [r for r in rows if r["category_name"] == "Paredes"]
        by = {r["phase_name"]: r for r in walls}
        self.assertEqual(by["Existente"]["count"], 1)
        self.assertEqual(by["A demolir"]["count"], 1)
        self.assertEqual(by["Novo (a construir)"]["count"], 1)
        before, after = walls[-2], walls[-1]
        self.assertTrue(before["phase_name"].startswith("Antes da obra"))
        self.assertTrue(after["phase_name"].startswith("Depois da obra"))
        self.assertEqual(before["count"], 2)                     # (existing + to demolish)
        self.assertEqual(after["count"], 2)                      # (existing + new)
        self.assertAlmostEqual(after["length"], by["Existente"]["length"] + by["Novo (a construir)"]["length"],
                               places=6)
        waste = schedules.rows(doc, "rcd")
        codes = {r["ler"]: r for r in waste}
        self.assertTrue(codes)
        total = sum(r["volume"] for r in waste)
        volume_b = abs(doc.get(b).mesh.volume())
        self.assertGreater(total, volume_b)                     # (the door's piece counted too)
        self.assertLess(total, volume_b + 0.8 * 0.2 * 2.2 + 0.05)
        self.assertTrue(all(r["tonnes"] > 0 for r in waste))
        self.assertTrue(set(codes) <= {c for c, _w in phase_tables.LER.values()} | {phase_tables.MIXED[0]})
        counts = schedules.counts(doc)
        self.assertGreater(counts["phases"], 0)
        self.assertGreater(counts["rcd"], 0)

    def test_opened_project(self):
        doc = Document()
        old = wall(doc, 0, 0, 5, 0)
        bim.set_status(doc, [old], "DEMOLISH")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "obra.ifc")
            doc.save(path)
            again = Document()
            again.show_file(read_file(path))
            self.assertEqual(again.drawing_phase, "NEW")       # (opened with phases: new things are new)
            self.assertTrue(again.ifc.has_phases())
        fresh = Document()
        self.assertFalse(fresh.ifc.has_phases())


if __name__ == "__main__":
    unittest.main()
