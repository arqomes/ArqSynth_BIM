"""0.674 — The documentation's commands (model/doc_commands.py) and the program's own automations run on real
models: the outside dimensions of a rectangular, an L, a U and a T plan with their measures, run again without
doubling, the dimensions drawn by hand left alone, one storey or all, the sheets by storey, the doors' and windows'
numbers, the Verifier, and «Documentação base» from the Concept's sample to its sheets in one undo step."""

import os
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ["ARQSYNTH_HOME"] = tempfile.mkdtemp(prefix="arqsynth_doc_commands_")

from arqbim.core.automation import native  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import automation, bim, commands  # noqa: E402
from arqbim.model import dimensions as dims_model  # noqa: E402
from arqbim.model.document import Document  # noqa: E402

WALL = catalog.BY_KEY["parede_alv_15"]          # 15 cm: drawn on its axis, the faces 7,5 cm to each side
SHAPES = {
    "rectangle": [(0, 0), (6, 0), (6, 4), (0, 4)],
    "L": [(0, 0), (8, 0), (8, 3), (4, 3), (4, 6), (0, 6)],
    "U": [(0, 0), (9, 0), (9, 6), (6, 6), (6, 3), (3, 3), (3, 6), (0, 6)],
    "T": [(0, 4), (3, 4), (3, 0), (6, 0), (6, 4), (9, 4), (9, 7), (0, 7)],
}


def ring(doc, points, z=0.0, storey=None):
    for a, b in zip(points, points[1:] + points[:1]):
        bim.add_wall(doc, np.array((a[0], a[1], z)), np.array((b[0], b[1], z)), WALL, storey=storey)


def drawn(name):
    doc = Document()
    ring(doc, SHAPES[name])
    return doc


def house():
    """The Concept's sample regularised and generated: 17 walls, 11 doors, 8 windows, 11 rooms, one storey."""
    doc = Document()
    for command, params in (("concept.sample.load", {"sketch": False}), ("concept.regularise", {}),
                            ("concept.generate", {})):
        result = commands.run(doc, command, params)
        assert result.ok, result.message
    return doc


def rows(doc, prefix="ext:"):
    """{tag: [the values of each string, as placed]} of the dimensions whose tag starts with `prefix`, the strings of
    a side from the shortest total to the longest."""
    strings = {}
    for d in doc.dimensions:
        if not (d.tag or "").startswith(prefix):
            continue
        a, b = dims_model.ends(doc, d)
        way = np.asarray(d.direction, dtype=float) if d.direction is not None else (b - a) / np.linalg.norm(b - a)
        strings.setdefault((d.tag, d.chain), []).append(round(abs(float((b - a) @ way)), 3))
    out = {}
    for (tag, _chain), values in strings.items():
        out.setdefault(tag, []).append(values)
    return {tag: sorted(found, key=lambda v: (len(v) == 1, sum(v), v)) for tag, found in out.items()}


def overall(doc):
    return {tag: found[-1] for tag, found in rows(doc).items()}


def by_hand(doc):
    storey = doc.storeys()[0][0]
    dim = dims_model.Dimension(("plan", storey), np.array((0.0, 0.0, 0.0)), np.array((2.5, 0.0, 0.0)),
                               np.array((1.0, -3.0, 0.0)))
    doc.execute(dims_model.AddDimension(dim, "Cota"))
    return dim


class Exterior(unittest.TestCase):
    def test_a_rectangular_plan(self):
        doc = drawn("rectangle")
        result = commands.run(doc, "doc.dimensions.exterior", {}, origin="automation")
        self.assertTrue(result.ok, result.message)
        self.assertEqual((result.data["dimensions"], len(result.created), result.removed), (16, 8, []))
        self.assertEqual(result.data["without_walls"], [])
        # (6 × 4 m on the axes: 6,15 × 4,15 over the faces; inside each, the two walls and the room between them)
        self.assertEqual(rows(doc), {"ext:0": [[0.15, 3.85, 0.15], [4.15]], "ext:180": [[0.15, 3.85, 0.15], [4.15]],
                                     "ext:90": [[0.15, 5.85, 0.15], [6.15]], "ext:270": [[0.15, 5.85, 0.15], [6.15]]})
        self.assertEqual(doc.undo_mark(), 5)                                # (four walls and the dimensions: one)
        doc.undo()
        self.assertEqual(doc.dimensions, [])

    def test_l_u_and_t_plans(self):
        want = {"L": (24, 10, {"ext:0": 6.15, "ext:180": 6.15, "ext:90": 8.15, "ext:270": 8.15}),
                "U": (27, 11, {"ext:0": 6.15, "ext:180": 6.15, "ext:90": 9.15, "ext:270": 9.15}),
                "T": (31, 11, {"ext:0": 7.15, "ext:180": 7.15, "ext:90": 9.15, "ext:270": 9.15})}
        for name, (count, strings, totals) in want.items():
            doc = drawn(name)
            result = commands.run(doc, "doc.dimensions.exterior", {})
            self.assertTrue(result.ok, name)
            self.assertEqual((result.data["dimensions"], len(result.created)), (count, strings), name)
            found = rows(doc)
            self.assertEqual({tag: values[-1] for tag, values in found.items()},
                             {tag: [total] for tag, total in totals.items()}, name)
            for tag, strings_of_side in found.items():                      # (every row closes on the side's total)
                for values in strings_of_side:
                    self.assertAlmostEqual(sum(values), totals[tag], places=3, msg="{} {}".format(name, tag))
                    self.assertTrue(all(v > 0.01 for v in values), "{} {} {}".format(name, tag, values))

    def test_the_corners_of_an_l(self):
        found = rows(self._l())
        self.assertIn([3.15, 3.0], found["ext:0"])                          # (the step, on the side that has it)
        self.assertIn([4.0, 4.15], found["ext:90"])
        self.assertEqual(len(found["ext:180"]), 2)                          # (the straight sides: no row of corners)
        self.assertEqual(len(found["ext:270"]), 2)

    def _l(self):
        doc = drawn("L")
        commands.run(doc, "doc.dimensions.exterior", {})
        return doc

    def test_run_again_the_dimensions_are_left_as_they_are(self):
        """(0.676 — until then every one was taken away and made again) Nothing to do: no undo step."""
        for name in SHAPES:
            doc = drawn(name)
            first = commands.run(doc, "doc.dimensions.exterior", {})
            before, kept, mark = rows(doc), list(doc.dimensions), doc.undo_mark()
            again = commands.run(doc, "doc.dimensions.exterior", {})
            self.assertEqual((rows(doc), doc.undo_mark()), (before, mark), name)
            self.assertTrue(len(kept) == len(doc.dimensions) and all(a is b for a, b in zip(kept, doc.dimensions)))
            self.assertEqual((again.created, again.removed, again.data["dimensions"], again.data["unchanged"]),
                             ([], [], first.data["dimensions"], len(first.created)), name)
            doc.undo()                                                      # (the first run: there was no second)
            self.assertEqual(doc.dimensions, [], name)

    def test_only_the_rows_asked_for(self):
        doc = drawn("L")
        result = commands.run(doc, "doc.dimensions.exterior", {"rows": ["overall"]})
        self.assertEqual((result.data["dimensions"], len(result.created)), (4, 4))
        self.assertEqual(rows(doc), {"ext:0": [[6.15]], "ext:180": [[6.15]], "ext:90": [[8.15]], "ext:270": [[8.15]]})
        commands.run(doc, "doc.dimensions.exterior", {})                    # (all of them, in place of those)
        self.assertEqual(len(doc.dimensions), 24)

    def test_taken_on_the_walls_axes(self):
        doc = drawn("rectangle")
        commands.run(doc, "doc.dimensions.exterior", {"preference": "axis", "rows": ["overall"]})
        self.assertEqual(overall(doc), {"ext:0": [4.0], "ext:180": [4.0], "ext:90": [6.0], "ext:270": [6.0]})

    def test_the_dimensions_drawn_by_hand_are_left_alone(self):
        doc = drawn("rectangle")
        mine = by_hand(doc)
        commands.run(doc, "doc.dimensions.exterior", {})
        commands.run(doc, "doc.dimensions.exterior", {"rows": ["overall"]})
        self.assertIn(mine, doc.dimensions)
        self.assertEqual(len(doc.dimensions), 5)

    def test_a_project_with_no_walls(self):
        doc = Document()
        result = commands.run(doc, "doc.dimensions.exterior", {})
        self.assertTrue(result.ok)
        self.assertEqual((result.created, result.data["dimensions"], result.undo_steps, doc.can_undo()),
                         ([], 0, 0, False))
        self.assertEqual(len(result.data["without_walls"]), len(doc.storeys()))

    def test_what_is_refused(self):
        doc = drawn("rectangle")
        for params, code in (({"storeys": ["nao_e_um_piso"]}, "not_found"), ({"style": "Não há"}, "not_found"),
                             ({"rows": ["diagonal"]}, "invalid_params"), ({"preference": "meio"}, "invalid_params"),
                             ({"cor": "azul"}, "invalid_params")):
            result = commands.run(doc, "doc.dimensions.exterior", params)
            self.assertEqual((result.ok, result.error), (False, code), params)
        self.assertEqual((doc.dimensions, doc.undo_mark()), ([], 4))


class Storeys(unittest.TestCase):
    def setUp(self):
        self.doc = Document()
        self.ground = self.doc.storeys()[0][0]
        ring(self.doc, SHAPES["rectangle"])
        self.upper = bim.add_storey(self.doc, "Piso 1", 3.0)
        ring(self.doc, SHAPES["L"], z=3.0, storey=self.upper)

    def per_plan(self):
        return {g: len([d for d in self.doc.dimensions if d.view == ("plan", g)]) for g in (self.ground, self.upper)}

    def test_every_storey_when_none_is_given(self):
        result = commands.run(self.doc, "doc.dimensions.exterior", {})
        self.assertEqual(self.per_plan(), {self.ground: 16, self.upper: 24})
        self.assertEqual(len(result.data["storeys"]), 2)
        self.assertEqual(self.doc.undo_mark(), 12)                          # (4 + 1 + 6 before; the two plans: one)

    def test_only_the_storey_given(self):
        commands.run(self.doc, "doc.dimensions.exterior", {"storeys": [self.upper]})
        self.assertEqual(self.per_plan(), {self.ground: 0, self.upper: 24})
        commands.run(self.doc, "doc.dimensions.exterior", {"storeys": [self.ground]})
        self.assertEqual(self.per_plan(), {self.ground: 16, self.upper: 24})

    def test_the_active_storey_of_the_automation(self):
        flow = native.get("cotar_exterior")
        context = automation.context_of(self.doc, ("plan", self.upper))
        run = automation.run(self.doc, flow, inputs={"scope": "storey"}, context=context)
        self.assertEqual([s.state for s in run.steps], ["left_out", "done"])
        self.assertEqual(self.per_plan(), {self.ground: 0, self.upper: 24})
        run = automation.run(self.doc, flow, context=context)               # («Todos os pisos», its default)
        self.assertEqual([s.state for s in run.steps], ["done", "left_out"])
        self.assertEqual(self.per_plan(), {self.ground: 16, self.upper: 24})

    def test_taking_them_off_one_storey(self):
        commands.run(self.doc, "doc.dimensions.exterior", {})
        gone = commands.run(self.doc, "doc.dimensions.clear", {"storeys": [self.ground]})
        self.assertEqual((gone.data["dimensions"], len(gone.removed)), (16, 8))
        self.assertEqual(self.per_plan(), {self.ground: 0, self.upper: 24})
        self.doc.undo()
        self.assertEqual(self.per_plan(), {self.ground: 16, self.upper: 24})


class Interior(unittest.TestCase):
    def test_a_rectangular_room_from_wall_to_wall(self):
        doc = drawn("rectangle")
        result = commands.run(doc, "doc.dimensions.interior", {})
        self.assertTrue(result.ok, result.message)
        self.assertEqual((result.data["dimensions"], result.data["rooms"], len(result.created)), (2, 1, 2))
        values = sorted(v for found in rows(doc, "int:").values() for string in found for v in string)
        self.assertEqual(values, [3.85, 5.85])

    def test_run_again_and_beside_the_outside_ones(self):
        doc = house()
        outside = commands.run(doc, "doc.dimensions.exterior", {})
        inside = commands.run(doc, "doc.dimensions.interior", {})
        # (0.675: two strings a room, 20 — until then 23, three of them the 9 cm of a step between two walls)
        self.assertEqual((outside.data["dimensions"], inside.data["dimensions"], inside.data["rooms"]), (69, 20, 10))
        n = len(doc.dimensions)
        commands.run(doc, "doc.dimensions.interior", {})
        commands.run(doc, "doc.dimensions.exterior", {})
        self.assertEqual(len(doc.dimensions), n)

    def test_taking_off_one_kind_leaves_the_other_and_those_by_hand(self):
        doc = house()
        mine = by_hand(doc)
        commands.run(doc, "doc.dimensions.exterior", {})
        commands.run(doc, "doc.dimensions.interior", {})
        gone = commands.run(doc, "doc.dimensions.clear", {"which": "interior"})
        self.assertEqual((gone.data["dimensions"], len(doc.dimensions)), (20, 70))
        gone = commands.run(doc, "doc.dimensions.clear", {})
        self.assertEqual((gone.data["dimensions"], doc.dimensions), (69, [mine]))
        nothing = commands.run(doc, "doc.dimensions.clear", {})
        self.assertEqual((nothing.ok, nothing.removed, nothing.undo_steps), (True, [], 0))


class Openings(unittest.TestCase):
    def test_doors_and_windows_numbered(self):
        doc = house()
        result = commands.run(doc, "doc.openings.renumber", {})
        self.assertTrue(result.ok, result.message)
        self.assertEqual((result.data["numbered"], len(result.changed), result.undo_steps), (19, 19, 1))
        marks = sorted(str(bim.mark_of(doc, g)) for g in result.changed) if hasattr(bim, "mark_of") else None
        if marks is not None:
            self.assertEqual(len(set(marks)), 19)

    def test_nothing_to_number(self):
        doc = drawn("rectangle")
        result = commands.run(doc, "doc.openings.renumber", {})
        self.assertEqual((result.ok, result.changed, result.data["numbered"]), (True, [], 0))


class Sheets(unittest.TestCase):
    def test_a_sheet_for_each_storey_made_once(self):
        doc = drawn("rectangle")
        bim.add_storey(doc, "Piso 1", 3.0)
        result = commands.run(doc, "doc.sheets.by_storey", {"paper": "A2", "elevations": True, "sections": True})
        self.assertTrue(result.ok, result.message)
        self.assertEqual(len(result.created), 3)                            # (two plans, the elevations; no sections)
        self.assertEqual([s.name for s in doc.sheets], result.data["sheets"])
        self.assertEqual({s.paper for s in doc.sheets}, {"A2"})
        self.assertEqual(result.data["already_there"], [])
        again = commands.run(doc, "doc.sheets.by_storey", {"paper": "A2", "elevations": True})
        self.assertEqual((again.created, len(again.data["already_there"]), len(doc.sheets), again.undo_steps),
                         ([], 3, 3, 0))
        doc.undo()
        self.assertEqual(doc.sheets, [])

    def test_only_the_storeys_given(self):
        doc = Document()
        upper = bim.add_storey(doc, "Piso 1", 3.0)
        result = commands.run(doc, "doc.sheets.by_storey", {"storeys": [upper]})
        self.assertEqual(len(result.created), 1)
        self.assertIn("Piso 1", doc.sheets[0].name)

    def test_a_paper_or_a_title_block_that_does_not_exist(self):
        doc = Document()
        for params in ({"paper": "B7"}, {"template": "dourado"}, {"storeys": ["nada"]}):
            result = commands.run(doc, "doc.sheets.by_storey", params)
            self.assertFalse(result.ok, params)
            self.assertIn(result.error, ("invalid_params", "not_found"))
        self.assertEqual(doc.sheets, [])


class _Fake:
    """What the Verifier returns, as far as doc.check.run reads it."""

    def __init__(self, errors, warnings):
        self._counts = {"error": errors, "warning": warnings, "excepted": 0, "ok": 5, "unknown": 0}
        self.failures, self.findings = [], []

    def counts(self):
        return dict(self._counts)


class Check(unittest.TestCase):
    def test_the_verifier_run_as_a_command_changes_nothing(self):
        doc = house()
        mark = doc.undo_mark()
        result = commands.run(doc, "doc.check.run", {})
        self.assertTrue(result.ok, result.message)
        self.assertEqual(set(result.data) >= {"error", "warning", "ok", "unknown", "rules", "failures", "elements"},
                         True)
        self.assertGreater(result.data["ok"] + result.data["error"] + result.data["warning"], 0)
        self.assertEqual(len(result.data["failures"]) <= 20, True)
        self.assertEqual((doc.undo_mark(), result.undo_steps), (mark, 0))

    def test_failing_on_what_is_found_is_asked_for(self):
        doc = Document()
        with mock.patch("arqbim.verify.check.check", return_value=_Fake(2, 3)):
            self.assertTrue(commands.run(doc, "doc.check.run", {}).ok)      # (it only reports, unless told)
            failed = commands.run(doc, "doc.check.run", {"fail_on": "error"})
            self.assertEqual((failed.ok, failed.error), (False, "check_failed"))
            self.assertIn("2", failed.message)
            self.assertIn("5", commands.run(doc, "doc.check.run", {"fail_on": "warning"}).message)
        with mock.patch("arqbim.verify.check.check", return_value=_Fake(0, 3)):
            self.assertTrue(commands.run(doc, "doc.check.run", {"fail_on": "error"}).ok)
            self.assertFalse(commands.run(doc, "doc.check.run", {"fail_on": "warning"}).ok)

    def test_an_automation_stops_on_a_check_that_fails_and_undoes_its_work(self):
        from arqbim.core.automation import flow as flows
        doc = drawn("rectangle")
        flow = flows.sequence("Cotar e exigir", [("cotar", "doc.dimensions.exterior", {}),
                                                 ("exigir", "doc.check.run", {"fail_on": "error"})])
        with mock.patch("arqbim.verify.check.check", return_value=_Fake(1, 0)):
            run = automation.run(doc, flow)
        self.assertEqual((run.state, doc.dimensions, doc.undo_mark()), ("failed", [], 4))
        with mock.patch("arqbim.verify.check.check", return_value=_Fake(0, 0)):
            self.assertTrue(automation.run(doc, flow).ok)
        self.assertEqual(len(doc.dimensions), 16)

    def test_the_models_summary(self):
        data = commands.run(house(), "doc.model.summary", {}).data
        self.assertEqual((data["storeys"], data["walls"], data["doors"], data["windows"], data["rooms"]),
                         (1, 17, 11, 8, 11))
        self.assertEqual((data["dimensions"], data["sheets"]), (0, 0))


class NativeAutomations(unittest.TestCase):
    def test_basic_documentation_in_one_undo_step_and_run_again(self):
        doc = house()
        flow = native.get("documentacao_base")
        context = automation.context_of(doc)
        mark = doc.undo_mark()
        trial = automation.run(doc, flow, context=context, trial=True)
        self.assertEqual((trial.state, len(doc.dimensions), len(doc.sheets), doc.undo_mark()), ("trial", 0, 0, mark))
        self.assertEqual((trial.total("created"), trial.total("changed")), (36, 19))   # (34 strings, 2 sheets)
        run = automation.run(doc, flow, context=context)
        self.assertTrue(run.ok, run.message)
        self.assertEqual([s.state for s in run.steps], ["done"] * 6)
        self.assertEqual((len(doc.dimensions), len(doc.sheets), doc.undo_mark()), (89, 2, mark + 1))
        self.assertEqual(run.profile, "native:licenciamento")
        self.assertEqual({s.paper for s in doc.sheets}, {"A2"})             # (the profile's paper)
        again = automation.run(doc, flow, context=context)
        self.assertTrue(again.ok)
        self.assertEqual((len(doc.dimensions), len(doc.sheets)), (89, 2))
        self.assertEqual(again.step("folhas").created, [])
        doc.undo()
        doc.undo()
        self.assertEqual((len(doc.dimensions), len(doc.sheets), doc.undo_mark()), (0, 0, mark))

    def test_the_profile_decides_what_is_dimensioned(self):
        doc = house()
        automation.set_profile(doc, "native:estudo_previo")                 # (only the overall, nothing inside)
        run = automation.run(doc, native.get("cotar_plantas"), context=automation.context_of(doc))
        self.assertEqual([s.state for s in run.steps], ["done", "left_out"])
        self.assertEqual(run.step("fora").data["dimensions"], 4)
        automation.set_profile(doc, "native:licenciamento")
        run = automation.run(doc, native.get("cotar_plantas"), context=automation.context_of(doc))
        self.assertEqual([s.state for s in run.steps], ["done", "done"])
        self.assertEqual(len(doc.dimensions), 89)

    def test_taking_the_automatic_dimensions_off(self):
        doc = house()
        context = automation.context_of(doc)
        automation.run(doc, native.get("cotar_plantas"), context=context)
        run = automation.run(doc, native.get("tirar_cotas"), context=context)
        self.assertEqual((run.ok, doc.dimensions, run.total("removed")), (True, [], 34))

    def test_from_the_concept_to_the_model(self):
        doc = Document()
        self.assertTrue(commands.run(doc, "concept.sample.load", {"sketch": False}).ok)
        run = automation.run(doc, native.get("regularizar_gerar"), context=automation.context_of(doc))
        self.assertTrue(run.ok, run.message)
        self.assertEqual(len(doc.ifc.file.by_type("IfcWall")), 17)
        mark = doc.undo_mark()
        doc.undo()                                                          # (regularised and generated: one step)
        self.assertEqual((doc.undo_mark(), len(doc.ifc.file.by_type("IfcWall"))), (mark - 1, 0))

    def test_an_empty_project_is_not_an_error(self):
        doc = Document()
        context = automation.context_of(doc)
        for key in ("cotar_exterior", "cotar_interior", "cotar_plantas", "tirar_cotas", "numerar_vaos", "verificar"):
            run = automation.run(doc, native.get(key), context=context)
            self.assertTrue(run.ok, "{}: {}".format(key, run.message))
            self.assertEqual((len(doc.dimensions), doc.can_undo()), (0, False), key)


if __name__ == "__main__":
    unittest.main()
