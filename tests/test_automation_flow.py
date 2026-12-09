"""0.674 — An automation as data (core/automation/flow.py): its format read and written without loss, everything
wrong with it said before anything runs (a command that does not exist, a parameter the command does not take, a
circle of steps, a reference to nothing), the order of its steps, where a parameter's value comes from when it runs,
and a step's condition. No document, no window: the registry of commands here is a dict."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from arqbim.core.automation import flow as flows  # noqa: E402
from arqbim.core.automation.flow import Flow, FlowError, Step  # noqa: E402

SPECS = {
    "t.walls": {"version": 2, "schema": {"type": "object", "additionalProperties": False, "required": ["n"],
                                         "properties": {"n": {"type": "integer"}, "kind": {"type": "string"},
                                                        "ids": {"type": "array"}}}},
    "t.count": {"version": 1, "schema": {"type": "object", "additionalProperties": False, "properties": {}}},
}


def check_params(params, schema):
    for key, value in params.items():
        if schema["properties"][key].get("type") == "integer" and not isinstance(value, int):
            raise ValueError("{} must be integer".format(key))


def codes(flow, specs=SPECS):
    return sorted(p.code for p in flows.validate(flow, specs, check_params))


def two():
    return flows.sequence("Duas", [("a", "t.walls", {"n": 2}), ("b", "t.count", {})])


class Format(unittest.TestCase):
    def test_written_and_read_back_the_same(self):
        flow = Flow(name="Cotar", category="dimension", description="As plantas", author="Eu", profile="x",
                    inputs={"n": {"type": "integer", "default": 2, "title": "Quantas"}},
                    steps=[Step("a", "t.walls", {"n": {"$input": "n"}}, label="Paredes", at=[10, 20]),
                           Step("b", "t.count", {}, needs=["a"], on_error="skip", version=1,
                                when={"step": "a", "key": "created", "op": "not_empty"})])
        flows.stamp(flow, now=100.0)
        again = flows.from_dict(flow.to_dict())
        self.assertEqual(again.to_dict(), flow.to_dict())
        self.assertEqual((again.revision, again.created, again.modified), (1, 100.0, 100.0))
        self.assertEqual(len(again.uid), 32)
        self.assertIsNone(again.steps[0].needs)             # (a sequence: not written, the step before)
        self.assertEqual(again.steps[1].needs, ["a"])

    def test_kept_again_it_is_one_more_revision(self):
        flow = flows.stamp(two(), now=5.0)
        uid = flow.uid
        flows.stamp(flow, now=9.0)
        self.assertEqual((flow.uid, flow.revision, flow.created, flow.modified), (uid, 2, 5.0, 9.0))

    def test_what_is_not_an_automation_is_refused(self):
        for bad in (None, [], {}, {"format": "outro"}, {"format": flows.FORMAT, "version": "x"},
                    {"format": flows.FORMAT, "version": 1, "steps": ["a"]}):
            with self.assertRaises(FlowError):
                flows.from_dict(bad)

    def test_one_of_a_newer_program_is_refused_not_misread(self):
        data = two().to_dict()
        data["version"] = flows.VERSION + 1
        with self.assertRaises(FlowError) as raised:
            flows.from_dict(data)
        self.assertIn("mais nova", str(raised.exception))

    def test_keys_this_version_does_not_know_are_kept(self):
        data = dict(two().to_dict(), do_futuro={"a": 1})
        self.assertEqual(flows.from_dict(data).to_dict()["do_futuro"], {"a": 1})

    def test_the_commands_it_runs(self):
        flow = flows.sequence("x", [("a", "t.walls", {"n": 1}), ("b", "t.count", {}), ("c", "t.walls", {"n": 2})])
        self.assertEqual(flow.commands(), ["t.walls", "t.count"])


class Validation(unittest.TestCase):
    def test_a_good_one_has_nothing_wrong(self):
        self.assertEqual(codes(two()), [])

    def test_a_command_that_does_not_exist(self):
        flow = flows.sequence("x", [("a", "t.nothing", {})])
        found = flows.validate(flow, SPECS, check_params)
        self.assertEqual([p.code for p in found], ["unknown_command"])
        self.assertIn("t.nothing", found[0].text())
        self.assertIn("t.nothing", found[0].text("en"))
        self.assertEqual(found[0].step, "a")

    def test_no_name_no_steps_a_group_that_does_not_exist(self):
        self.assertEqual(codes(Flow(name=" ", category="coisas")), ["bad_category", "no_name", "no_steps"])

    def test_too_many_steps(self):
        flow = flows.sequence("x", [("s{}".format(k), "t.count", {}) for k in range(flows.MAX_STEPS + 1)])
        self.assertEqual(codes(flow), ["too_many"])

    def test_two_steps_with_one_id_and_an_id_badly_written(self):
        flow = flows.sequence("x", [("a", "t.count", {}), ("a", "t.count", {}), ("Mau Id", "t.count", {})])
        self.assertEqual(codes(flow), ["bad_id", "duplicate_id"])

    def test_a_parameter_the_command_does_not_take(self):
        flow = flows.sequence("x", [("a", "t.walls", {"n": 1, "cor": "azul"})])
        self.assertEqual(codes(flow), ["unknown_param"])

    def test_a_required_parameter_left_out(self):
        self.assertEqual(codes(flows.sequence("x", [("a", "t.walls", {})])), ["missing_param"])

    def test_a_value_of_the_wrong_kind_is_the_commands_own_refusal(self):
        found = flows.validate(flows.sequence("x", [("a", "t.walls", {"n": "dois"})]), SPECS, check_params)
        self.assertEqual([p.code for p in found], ["bad_params"])
        self.assertIn("n must be integer", found[0].text())

    def test_a_value_that_comes_from_elsewhere_is_checked_when_it_runs(self):
        flow = flows.sequence("x", [("a", "t.walls", {"n": {"$input": "n"}})], inputs={"n": {"type": "integer"}})
        self.assertEqual(codes(flow), [])

    def test_a_step_that_needs_one_that_is_not_there(self):
        flow = Flow(name="x", steps=[Step("a", "t.count", needs=["z"])])
        self.assertEqual(codes(flow), ["unknown_need"])

    def test_steps_in_a_circle(self):
        flow = Flow(name="x", steps=[Step("a", "t.count", needs=["b"]), Step("b", "t.count", needs=["a"])])
        self.assertEqual(codes(flow), ["cycle"])
        with self.assertRaises(FlowError):
            flows.order(flow)

    def test_a_reference_to_nothing(self):
        cases = (({"$input": "nada"}, "unknown_input"), ({"$context": "lua"}, "unknown_context"),
                 ({"$step": "z"}, "ref_not_before"), ({"$step": "b"}, "ref_not_before"),
                 ({"$input": "n", "$step": "a"}, "bad_ref"), ({"$profile": " "}, "bad_ref"),
                 ({"$input": "n", "extra": 1}, "bad_ref"), ({"$step": 3}, "bad_ref"))
        for ref, code in cases:
            flow = Flow(name="x", inputs={"n": {"type": "integer", "default": 1}},
                        steps=[Step("a", "t.walls", {"n": 1, "ids": [ref]}), Step("b", "t.count")])
            self.assertEqual(codes(flow), [code], ref)

    def test_a_result_is_read_only_from_a_step_that_runs_before(self):
        good = Flow(name="x", steps=[Step("a", "t.walls", {"n": 1}), Step("m", "t.count"),
                                     Step("b", "t.walls", {"n": 1, "ids": {"$step": "a"}})])
        self.assertEqual(codes(good), [])                   # (a → m → b: a ran before b, though not just before)
        apart = Flow(name="x", steps=[Step("a", "t.walls", {"n": 1}, needs=[]),
                                      Step("b", "t.walls", {"n": 1, "ids": {"$step": "a"}}, needs=[])])
        self.assertEqual(codes(apart), ["ref_not_before"])  # (side by side: nothing says a runs first)

    def test_an_input_badly_defined(self):
        flow = Flow(name="x", steps=[Step("a", "t.count")], inputs={"Mau": {"type": "integer"},
                                                                    "ok": {"type": "cor"}, "x": 3})
        self.assertEqual(codes(flow), ["bad_input", "bad_input", "bad_input_type"])

    def test_a_condition_badly_written(self):
        for when in ({"op": "talvez", "input": "n"}, {"op": "eq", "input": "n"}, {"op": "eq", "value": 1},
                     {"op": "eq", "value": 1, "input": "n", "step": "a"}, {"op": "empty", "input": "n", "x": 1},
                     {"op": "eq", "value": 1, "profile": ""}):
            flow = Flow(name="x", inputs={"n": {"type": "integer", "default": 1}},
                        steps=[Step("a", "t.count"), Step("b", "t.count", when=when)])
            self.assertEqual(codes(flow), ["bad_when"], when)
        late = Flow(name="x", steps=[Step("a", "t.count", when={"step": "b", "op": "empty"}), Step("b", "t.count")])
        self.assertEqual(codes(late), ["ref_not_before"])

    def test_a_field_the_program_does_not_know_and_a_way_to_fail_it_does_not_have(self):
        data = two().to_dict()
        data["steps"][0]["script"] = "import os"            # (there is nowhere to put code: said, not run)
        data["steps"][1]["on_error"] = "ignore"
        self.assertEqual(codes(flows.from_dict(data)), ["bad_on_error", "unknown_key"])

    def test_a_command_of_another_version(self):
        newer = flows.validate(Flow(name="x", steps=[Step("a", "t.walls", {"n": 1}, version=3)]), SPECS)
        self.assertEqual([(p.code, p.severity) for p in newer], [("newer_command", "error")])
        older = flows.validate(Flow(name="x", steps=[Step("a", "t.walls", {"n": 1}, version=1)]), SPECS)
        self.assertEqual([(p.code, p.severity) for p in older], [("older_command", "warning")])

    def test_every_problem_has_its_words_in_both_languages(self):
        for code, (pt, en) in flows._WORDS.items():
            self.assertTrue(pt and en and pt != code, code)


class Order(unittest.TestCase):
    def test_a_sequence_runs_as_listed(self):
        flow = flows.sequence("x", [(k, "t.count", {}) for k in "abcd"])
        self.assertEqual([s.id for s in flows.order(flow)], list("abcd"))
        self.assertEqual(flows.needs_of(flow), {"a": [], "b": ["a"], "c": ["b"], "d": ["c"]})

    def test_a_graph_runs_what_each_needs_first_and_always_the_same_way(self):
        flow = Flow(name="x", steps=[Step("fim", "t.count", needs=["b", "c"]), Step("c", "t.count", needs=["a"]),
                                     Step("b", "t.count", needs=["a"]), Step("a", "t.count", needs=[])])
        for _again in range(3):
            self.assertEqual([s.id for s in flows.order(flow)], ["a", "c", "b", "fim"])


class Running(unittest.TestCase):
    def test_the_inputs_of_a_run(self):
        flow = Flow(name="x", inputs={"n": {"type": "integer", "default": 2}, "onde": {"type": "string"},
                                      "modo": {"type": "string", "enum": ["a", "b"], "default": "a"}})
        self.assertEqual(flows.input_values(flow, {"onde": "piso"}), {"n": 2, "onde": "piso", "modo": "a"})
        with self.assertRaises(FlowError):
            flows.input_values(flow, {})                    # (one with no default left out)
        with self.assertRaises(FlowError):
            flows.input_values(flow, {"onde": "x", "nada": 1})
        for bad in ({"n": "dois"}, {"n": True}, {"modo": "c"}, {"onde": 3}):
            with self.assertRaises(FlowError):
                flows.input_values(flow, dict({"onde": "x"}, **bad))

    def test_the_defaults_are_copies(self):
        flow = Flow(name="x", inputs={"rows": {"type": "array", "default": ["a"]}})
        flows.input_values(flow)["rows"].append("b")
        self.assertEqual(flows.input_values(flow), {"rows": ["a"]})

    def test_where_a_value_comes_from(self):
        results = {"a": {"created": ["w1", "w2"], "changed": [], "removed": [], "data": {"n": 2, "d": {"x": 7}}}}
        profile = {"sheet": {"paper": "A1"}}
        context = {"storey": "S1", "storeys": ["S1", "S2"]}

        def got(value):
            return flows.resolve(value, {"k": 5}, results, profile, context)

        self.assertEqual(got({"$input": "k"}), 5)
        self.assertEqual(got({"$step": "a"}), ["w1", "w2"])
        self.assertEqual(got({"$step": "a", "key": "n"}), 2)
        self.assertEqual(got({"$step": "a", "key": "d.x"}), 7)
        self.assertIsNone(got({"$step": "z"}))              # (a step that did not run)
        self.assertEqual(got({"$step": "z", "default": []}), [])
        self.assertEqual(got({"$profile": "sheet.paper"}), "A1")
        self.assertEqual(got({"$profile": "sheet.nada", "default": "A3"}), "A3")
        self.assertEqual(got({"$context": "storeys"}), ["S1", "S2"])
        self.assertIsNone(got({"$context": "view"}))
        self.assertEqual(got({"a": [{"$context": "storey"}, 1], "b": {"c": {"$input": "k"}}}),
                         {"a": ["S1", 1], "b": {"c": 5}})

    def test_a_steps_condition(self):
        results = {"a": {"created": ["w"], "changed": [], "removed": [], "data": {"n": 3}}}
        inputs = {"scope": "all", "n": 2}
        profile = {"dimensions": {"interior": False}}
        yes = ({"step": "a", "op": "not_empty"}, {"step": "a", "key": "removed", "op": "empty"},
               {"step": "z", "op": "empty"}, {"input": "scope", "op": "eq", "value": "all"},
               {"input": "n", "op": "lt", "value": 3}, {"step": "a", "key": "n", "op": "ge", "value": 3},
               {"profile": "dimensions.interior", "op": "eq", "value": False},
               {"profile": "dimensions.nada", "op": "ne", "value": False})
        no = ({"step": "a", "op": "empty"}, {"input": "scope", "op": "ne", "value": "all"},
              {"input": "n", "op": "gt", "value": 2}, {"input": "scope", "op": "gt", "value": 2},
              {"profile": "dimensions.interior", "op": "ne", "value": False})
        self.assertTrue(flows.passes(None, inputs, results))
        for when in yes:
            self.assertTrue(flows.passes(when, inputs, results, profile), when)
        for when in no:
            self.assertFalse(flows.passes(when, inputs, results, profile), when)


if __name__ == "__main__":
    unittest.main()
