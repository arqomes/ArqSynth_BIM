"""0.674 — The automation engine on a document (model/automation.py): a flow run through the one registry of
commands, the whole of it one undo step, everything undone when a step fails, a step skipped when the flow says so,
the trial that leaves the document as it was, cancelling, the time limit, values handed from step to step, and the
project's documentation profile kept with the project."""

import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ["ARQSYNTH_HOME"] = tempfile.mkdtemp(prefix="arqsynth_auto_engine_")

from arqbim.core.automation import flow as flows  # noqa: E402
from arqbim.core.automation import profiles  # noqa: E402
from arqbim.core.automation.flow import Flow, Step  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import automation, bim, commands  # noqa: E402
from arqbim.model.commands import CommandError, Spec  # noqa: E402
from arqbim.model.document import AUTOMATION_CHANGED, Document  # noqa: E402

WRITTEN = []                    # what the "external" command wrote (it must stay empty in a trial)
SEEN = []                       # the parameters each test command was run with


def walls(doc):
    return len(doc.ifc.file.by_type("IfcWall"))


def _walls(doc, p, context):
    SEEN.append(("walls", dict(p), context.origin))
    made = []
    for k in range(p["n"]):
        x = p.get("x", 0.0) + 2.0 * k
        bim.add_wall(doc, np.array((x, 0.0, 0.0)), np.array((x, 3.0, 0.0)), catalog.BY_KEY["parede_alv_15"])
        made.append("w{}".format(walls(doc)))
    if p.get("fail"):
        raise CommandError("on_purpose", "a meio")
    return {"created": made, "n": len(made), "deep": {"x": 7}}


def _take(doc, p, context):
    SEEN.append(("take", dict(p), context.origin))
    return {"got": p.get("ids"), "count": p.get("count"), "where": p.get("where"), "paper": p.get("paper")}


def _write(doc, p, context):
    WRITTEN.append("file")
    return {"written": 1}


for spec in (
        Spec("test.auto.walls", _walls, ("Paredes", "Walls"), "test", 1,
             {"n": {"type": "integer", "minimum": 0, "maximum": 9, "default": 1}, "x": {"type": "number"},
              "fail": {"type": "boolean", "default": False}}),
        Spec("test.auto.take", _take, ("Receber", "Take"), "test", 1,
             {"ids": {"type": "array"}, "count": {"type": "integer"}, "where": {"type": "array"},
              "paper": {"type": "string"}}, read_only=True),
        Spec("test.auto.write", _write, ("Escrever", "Write"), "test", 1, {}, external=True)):
    commands.register(spec, replace=True)


def flow_of(*steps, **more):
    return Flow(name=more.pop("name", "Teste"), steps=list(steps), **more)


class Running(unittest.TestCase):
    def setUp(self):
        del WRITTEN[:], SEEN[:]

    def test_the_whole_automation_is_one_undo_step(self):
        doc = Document()
        run = automation.run(doc, flow_of(Step("a", "test.auto.walls", {"n": 2}),
                                          Step("b", "test.auto.walls", {"n": 1, "x": 10.0}), name="Três paredes"))
        self.assertTrue(run.ok)
        self.assertEqual((run.state, run.undo_steps, walls(doc), doc.undo_mark()), ("done", 1, 3, 1))
        self.assertEqual([(s.id, s.state, len(s.created)) for s in run.steps], [("a", "done", 2), ("b", "done", 1)])
        self.assertEqual(run.total("created"), 3)
        self.assertEqual(doc._undo[-1].label, "Três paredes")              # (what Editar ▸ Desfazer says)
        doc.undo()
        self.assertEqual(walls(doc), 0)
        doc.redo()
        self.assertEqual(walls(doc), 3)

    def test_a_step_that_fails_undoes_everything(self):
        doc = Document()
        bim.add_wall(doc, np.array((20.0, 0.0, 0.0)), np.array((20.0, 3.0, 0.0)), catalog.BY_KEY["parede_alv_15"])
        mark = doc.undo_mark()
        run = automation.run(doc, flow_of(Step("a", "test.auto.walls", {"n": 2}),
                                          Step("b", "test.auto.walls", {"n": 1, "fail": True}, label="A que falha"),
                                          Step("c", "test.auto.walls", {"n": 1})))
        self.assertFalse(run.ok)
        self.assertEqual((run.state, run.undo_steps), ("failed", 0))
        self.assertEqual((walls(doc), doc.undo_mark()), (1, mark))          # (as it was; the wall of before stays)
        self.assertEqual([s.state for s in run.steps], ["not_run", "failed", "not_run"])
        self.assertEqual(run.total("created"), 0)
        self.assertIn("A que falha", run.message)
        self.assertIn("a meio", run.message)
        self.assertEqual(run.step("b").error, "on_purpose")

    def test_a_step_marked_skip_is_left_out_and_the_rest_goes_on(self):
        doc = Document()
        run = automation.run(doc, flow_of(Step("a", "test.auto.walls", {"n": 1}),
                                          Step("b", "test.auto.walls", {"n": 2, "x": 4.0, "fail": True},
                                               on_error="skip"),
                                          Step("c", "test.auto.walls", {"n": 1, "x": 12.0})))
        self.assertTrue(run.ok)
        self.assertEqual([s.state for s in run.steps], ["done", "skipped", "done"])
        self.assertEqual(walls(doc), 2)                                     # (b's two walls were taken back)
        self.assertEqual(run.warnings(), [("b", "a meio")])
        doc.undo()
        self.assertEqual(walls(doc), 0)

    def test_a_flow_with_something_wrong_does_not_start(self):
        doc = Document()
        run = automation.run(doc, flow_of(Step("a", "test.auto.walls", {"n": 1}), Step("b", "nao.existe")))
        self.assertEqual((run.state, walls(doc), doc.can_undo(), run.steps), ("invalid", 0, False, []))
        self.assertIn("nao.existe", run.message)
        self.assertEqual(SEEN, [])

    def test_an_input_of_the_wrong_kind_does_not_start(self):
        doc = Document()
        flow = flow_of(Step("a", "test.auto.walls", {"n": {"$input": "n"}}), inputs={"n": {"type": "integer"}})
        for given in ({}, {"n": "duas"}, {"n": 1, "outra": 2}):
            run = automation.run(doc, flow, inputs=given)
            self.assertEqual((run.state, walls(doc)), ("invalid", 0), given)
            self.assertTrue(run.message)
        self.assertTrue(automation.run(doc, flow, inputs={"n": 2}).ok)
        self.assertEqual(walls(doc), 2)

    def test_a_value_that_resolves_to_what_the_command_refuses_fails_there(self):
        doc = Document()
        flow = flow_of(Step("a", "test.auto.walls", {"n": 1}),
                       Step("b", "test.auto.walls", {"n": {"$input": "n"}}), inputs={"n": {"type": "integer"}})
        run = automation.run(doc, flow, inputs={"n": 50})                    # (the command takes 9 at most)
        self.assertEqual((run.state, run.step("b").error, walls(doc)), ("failed", "invalid_params", 0))

    def test_values_from_a_step_before_the_inputs_the_place_and_the_profile(self):
        doc = Document()
        flow = flow_of(Step("a", "test.auto.walls", {"n": {"$input": "quantas"}}),
                       Step("b", "test.auto.take", {"ids": {"$step": "a"}, "count": {"$step": "a", "key": "n"},
                                                    "where": {"$context": "storeys"},
                                                    "paper": {"$profile": "sheet.paper", "default": "A3"}}),
                       inputs={"quantas": {"type": "integer", "default": 2}})
        run = automation.run(doc, flow, context={"storeys": ["S1", "S2"]}, profile={"sheet": {"paper": "A1"}})
        self.assertEqual(run.step("b").data, {"got": ["w1", "w2"], "count": 2, "where": ["S1", "S2"], "paper": "A1"})
        self.assertEqual(run.inputs, {"quantas": 2})
        self.assertEqual([origin for _c, _p, origin in SEEN], ["automation", "automation"])

    def test_a_reference_to_nothing_leaves_the_parameter_out(self):
        doc = Document()
        flow = flow_of(Step("a", "test.auto.take", {"where": {"$context": "storeys"},
                                                    "paper": {"$profile": "sheet.nada"}}))
        run = automation.run(doc, flow, context={}, profile={})
        self.assertTrue(run.ok)
        self.assertEqual(SEEN[0][1], {})                                    # (the command's own defaults serve)

    def test_a_condition_leaves_a_step_out(self):
        doc = Document()
        flow = flow_of(Step("a", "test.auto.walls", {"n": 0}),
                       Step("b", "test.auto.walls", {"n": 1}, when={"step": "a", "op": "not_empty"}),
                       Step("c", "test.auto.walls", {"n": 1, "x": 6.0}, when={"input": "tudo", "op": "eq",
                                                                              "value": True}),
                       Step("d", "test.auto.walls", {"n": 1, "x": 9.0},
                            when={"profile": "dimensions.interior", "op": "ne", "value": False}),
                       inputs={"tudo": {"type": "boolean", "default": True}})
        run = automation.run(doc, flow, profile={"dimensions": {"interior": False}})
        self.assertEqual([s.state for s in run.steps], ["done", "left_out", "done", "left_out"])
        self.assertEqual(walls(doc), 1)

    def test_steps_of_a_graph_run_what_each_needs_first(self):
        doc = Document()
        flow = flow_of(Step("fim", "test.auto.take", {"ids": {"$step": "a"}}, needs=["a", "b"]),
                       Step("b", "test.auto.walls", {"n": 1, "x": 5.0}, needs=["a"]),
                       Step("a", "test.auto.walls", {"n": 1}, needs=[]))
        run = automation.run(doc, flow)
        self.assertEqual([s.id for s in run.steps], ["a", "b", "fim"])
        self.assertEqual(run.step("fim").data["got"], ["w1"])

    def test_the_same_flow_twice_is_two_steps_to_undo_each_whole(self):
        doc = Document()
        flow = flow_of(Step("a", "test.auto.walls", {"n": 2}))
        automation.run(doc, flow)
        automation.run(doc, flow)
        self.assertEqual((walls(doc), doc.undo_mark()), (4, 2))
        doc.undo()
        self.assertEqual(walls(doc), 2)

    def test_a_flow_that_only_reads_leaves_nothing_to_undo(self):
        doc = Document()
        run = automation.run(doc, flow_of(Step("a", "test.auto.take", {})))
        self.assertEqual((run.state, run.undo_steps, doc.can_undo(), doc.modified), ("done", 0, False, False))

    def test_every_run_is_in_the_documents_journal_as_an_automation(self):
        doc = Document()
        automation.run(doc, flow_of(Step("a", "test.auto.walls", {"n": 1}), Step("b", "test.auto.take", {})))
        self.assertEqual([(e["command"], e["origin"]) for e in commands.journal(doc)],
                         [("test.auto.walls", "automation"), ("test.auto.take", "automation")])


class Trial(unittest.TestCase):
    def setUp(self):
        del WRITTEN[:], SEEN[:]

    def test_a_trial_says_what_it_would_do_and_leaves_the_document_as_it_was(self):
        doc = Document()
        bim.add_wall(doc, np.array((20.0, 0.0, 0.0)), np.array((20.0, 3.0, 0.0)), catalog.BY_KEY["parede_alv_15"])
        bim.add_wall(doc, np.array((24.0, 0.0, 0.0)), np.array((24.0, 3.0, 0.0)), catalog.BY_KEY["parede_alv_15"])
        doc.undo()                                                          # (one to undo, one to redo)
        doc.modified = False
        run = automation.run(doc, flow_of(Step("a", "test.auto.walls", {"n": 3})), trial=True)
        self.assertTrue(run.ok)
        self.assertEqual((run.state, run.total("created"), run.undo_steps), ("trial", 3, 0))
        self.assertEqual((walls(doc), doc.undo_mark(), doc.can_redo(), doc.modified), (1, 1, True, False))
        doc.redo()
        self.assertEqual(walls(doc), 2)

    def test_a_trial_does_not_write_files(self):
        doc = Document()
        flow = flow_of(Step("a", "test.auto.walls", {"n": 1}), Step("b", "test.auto.write", {}))
        run = automation.run(doc, flow, trial=True)
        self.assertEqual([s.state for s in run.steps], ["done", "external"])
        self.assertEqual((WRITTEN, walls(doc)), ([], 0))
        self.assertEqual([step for step, _words in run.warnings()], ["b"])
        self.assertTrue(automation.run(doc, flow).ok)                       # (for real, it writes)
        self.assertEqual(WRITTEN, ["file"])

    def test_a_trial_that_fails_says_where(self):
        doc = Document()
        run = automation.run(doc, flow_of(Step("a", "test.auto.walls", {"n": 1}),
                                          Step("b", "test.auto.walls", {"n": 1, "fail": True})), trial=True)
        self.assertEqual((run.state, walls(doc), doc.can_undo()), ("failed", 0, False))
        self.assertEqual(run.step("b").state, "failed")


class Stopping(unittest.TestCase):
    def test_cancelling_between_steps_undoes_what_was_done(self):
        doc = Document()
        asked = []

        def cancelled():
            asked.append(1)
            return len(asked) > 2                                           # (yes before the third step)

        told = []
        run = automation.run(doc, flow_of(*[Step("s{}".format(k), "test.auto.walls", {"n": 1, "x": 3.0 * k})
                                            for k in range(4)]),
                             cancelled=cancelled, progress=lambda done, total, step, state: told.append(
                                 (done, total, step.id, state)))
        self.assertEqual((run.state, walls(doc), doc.can_undo()), ("cancelled", 0, False))
        self.assertEqual([s.state for s in run.steps], ["not_run"] * 4)
        self.assertTrue(run.message)
        self.assertEqual(told, [(0, 4, "s0", "running"), (1, 4, "s0", "done"),
                                (1, 4, "s1", "running"), (2, 4, "s1", "done")])

    def test_the_time_limit(self):
        doc = Document()
        run = automation.run(doc, flow_of(Step("a", "test.auto.walls", {"n": 1})), max_seconds=-1.0)
        self.assertEqual((run.state, walls(doc)), ("timeout", 0))
        self.assertTrue(automation.run(doc, flow_of(Step("a", "test.auto.walls", {"n": 1})), max_seconds=None).ok)


class Registry(unittest.TestCase):
    def test_the_engine_reads_the_one_registry(self):
        known = automation.specs()
        self.assertIn("concept.space.create", known)                        # (the Concepção's commands, as they were)
        self.assertIn("doc.dimensions.exterior", known)
        self.assertTrue(known["test.auto.write"]["external"])
        self.assertTrue(known["doc.check.run"]["read_only"])
        self.assertEqual(set(known), {s.id for s in commands.all_commands()})

    def test_whether_a_flow_can_run_here(self):
        self.assertTrue(automation.usable(flow_of(Step("a", "doc.model.summary"))))
        self.assertFalse(automation.usable(flow_of(Step("a", "de.outro.programa"))))

    def test_what_a_run_leaves_in_the_history(self):
        doc = Document()
        run = automation.run(doc, flow_of(Step("a", "test.auto.walls", {"n": 2}),
                                          Step("b", "test.auto.walls", {"n": 1, "fail": True}, on_error="skip")),
                             context={"storeys": ["S1", "S2"], "storey": "S1"})
        entry = run.to_dict()
        self.assertEqual((entry["state"], entry["created"], entry["processed"], entry["skipped"]),
                         ("done", 2, 1, ["b"]))
        self.assertEqual(entry["scope"], {"storeys": 2, "storey": "S1"})
        self.assertEqual(entry["warnings"], ["a meio"])
        self.assertEqual(entry["errors"], [])
        import json
        json.dumps(entry)


class Context(unittest.TestCase):
    def test_where_a_flow_runs(self):
        doc = Document()
        levels = sorted(doc.storeys(), key=lambda s: s[2])
        here = automation.context_of(doc)
        self.assertEqual(here["storeys"], [g for g, _n, _z in levels])
        self.assertEqual(here["selection"], [])
        self.assertNotIn("view", here)
        plan = automation.context_of(doc, ("plan", levels[0][0]), ["abc", 3])
        self.assertEqual((plan["storey"], plan["view"], plan["selection"]),
                         (levels[0][0], ["plan", levels[0][0]], ["abc"]))
        for key in plan:                                                    # (each can be written {"$context": key})
            self.assertIn(key, flows.CONTEXT_KEYS)
            flow = flow_of(Step("a", "test.auto.take", {"where": {"$context": key}}))
            self.assertEqual(automation.validate(flow), [])


class ProjectProfile(unittest.TestCase):
    def test_the_program_default_when_none_was_chosen(self):
        doc = Document()
        self.assertEqual(doc.automation, {})
        self.assertEqual(automation.profile_of(doc).key, "native:" + profiles.DEFAULT)

    def test_choosing_one_is_a_step_to_undo(self):
        doc = Document()
        seen = []
        doc.subscribe(lambda changed, removed: seen.append(changed))
        automation.set_profile(doc, "native:execucao")
        self.assertEqual(automation.profile_of(doc).key, "native:execucao")
        self.assertTrue(any(c is None or AUTOMATION_CHANGED in c for c in seen))
        self.assertTrue(doc.modified)
        self.assertIsNone(automation.set_profile(doc, "native:execucao"))   # (the one it has: nothing to undo)
        self.assertEqual(doc.undo_mark(), 1)
        doc.undo()
        self.assertEqual(doc.automation, {})
        doc.redo()
        self.assertEqual(doc.automation, {"profile": "native:execucao"})

    def test_one_that_is_gone_falls_back_to_the_default(self):
        doc = Document()
        automation.set_profile(doc, "user:apagado")
        self.assertEqual(automation.profile_of(doc).key, "native:" + profiles.DEFAULT)

    def test_a_run_reads_the_projects_profile(self):
        doc = Document()
        automation.set_profile(doc, "native:execucao")
        run = automation.run(doc, flow_of(Step("a", "test.auto.take",
                                               {"paper": {"$profile": "sheet.paper"}})))
        self.assertEqual(run.profile, "native:execucao")
        self.assertEqual(run.step("a").data["paper"], profiles.find("native:execucao").get("sheet.paper"))

    def test_it_is_kept_with_the_project(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "casa.ifc")
            doc = Document()
            automation.set_profile(doc, "native:execucao")
            doc.save(path)
            again = Document()
            again.open(path)
            self.assertEqual(again.automation, {"profile": "native:execucao"})
            plain = Document()                                              # (a project of before: none, no error)
            plain.save(os.path.join(folder, "antiga.ifc"))
            old = Document()
            old.open(os.path.join(folder, "antiga.ifc"))
            self.assertEqual(old.automation, {})


if __name__ == "__main__":
    unittest.main()
