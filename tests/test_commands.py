"""0.661 — The command engine (model/commands.py): commands by a stable name, their parameters checked before they
run, one undo step each, everything undone when one fails half-way, a result that says what was made, changed and
removed, and a journal of every run with where it came from."""

import json
import os
import re
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, commands  # noqa: E402
from arqbim.model.commands import CommandError, Spec  # noqa: E402
from arqbim.model.document import Document  # noqa: E402


def walls(doc):
    return len(doc.ifc.file.by_type("IfcWall"))


def _wall(doc, x):
    bim.add_wall(doc, np.array((x, 0.0, 0.0)), np.array((x, 3.0, 0.0)), catalog.BY_KEY["parede_alv_15"])


def _two_then_fail(doc, p, context):
    _wall(doc, 0.0)
    _wall(doc, 2.0)
    if p.get("fail"):
        raise CommandError("on_purpose", "a meio")
    return {"created": ["a", "b"], "changed": ["c"], "removed": [], "note": "feito"}


def _crash(doc, p, context):
    _wall(doc, 5.0)
    raise RuntimeError("defeito")


def _outer(doc, p, context):
    _wall(doc, 8.0)
    inner = commands.call(doc, "test.two", {"fail": bool(p.get("fail"))}, context)
    return {"created": ["x"] + inner.created, "depth": context.depth}


def _count(doc, p, context):
    return {"walls": walls(doc)}


for spec in (
        Spec("test.two", _two_then_fail, ("Duas paredes", "Two walls"), "test", 3,
             {"fail": {"type": "boolean", "default": False}, "n": {"type": "integer", "minimum": 1, "maximum": 9},
              "kind": {"type": "string", "enum": ["a", "b"]}, "name": {"type": "string", "maxLength": 5},
              "pts": {"type": "array", "minItems": 2, "maxItems": 3, "items": {"type": "number"}},
              "box": {"type": "object", "properties": {"w": {"type": "number", "exclusiveMinimum": 0}},
                      "required": ["w"], "additionalProperties": False}},
             preview=lambda doc, p: {"would": 2}),
        Spec("test.need", _two_then_fail, ("Precisa", "Needs"), "test", 1, {"what": {"type": "string"}}, ("what",),
             check=lambda doc, p: "já há paredes" if walls(doc) else None),
        Spec("test.crash", _crash, ("Defeito", "Defect"), "test"),
        Spec("test.outer", _outer, ("Por fora", "Outer"), "test", 1, {"fail": {"type": "boolean"}}),
        Spec("test.count", _count, ("Contar", "Count"), "test", read_only=True)):
    commands.register(spec, replace=True)


class Registry(unittest.TestCase):
    def test_every_command_is_well_made(self):
        specs = [s for s in commands.all_commands() if not s.id.startswith("test.")]
        self.assertGreaterEqual(len(specs), 25)
        self.assertEqual(len({s.id for s in specs}), len(specs))
        for s in specs:
            self.assertRegex(s.id, r"^[a-z]+(\.[a-z_]+)+$")                 # (a name that does not change)
            self.assertTrue(s.name[0] and s.name[1], s.id)                  # (Portuguese and English)
            self.assertIn(s.category, ("concept", "bim",                    # (0.674) …and the documentation's
                                       "dimension", "annotation", "sheets", "check",
                                       "furnishing",                        # (0.677) …and AutoFurnishing's
                                       "finishing",                         # (0.684) …and AutoFinishing's
                                       "structure",                         # (0.691) …and AutoStructure's
                                       "details", "specification",          # (0.701) …and the technical documents'
                               "visual",                            # (0.713) …and AutoVisualSchedule's
                                           "mep",                               # (0.722) …and AutoMEP's
                                       "coordination"))                     # (0.738) …and AutoCoordination's
            self.assertGreaterEqual(s.version, 1)
            self.assertTrue(callable(s.run))
            for key in s.required:
                self.assertIn(key, s.params, s.id)
            for key, prop in s.params.items():
                self.assertIn("type", prop, "{}.{}".format(s.id, key))
        json.dumps(commands.describe())                                     # (as data, for an AI or a macro editor)
        one = commands.describe("concept.space.create")[0]
        self.assertEqual(one["schema"]["additionalProperties"], False)
        self.assertEqual(commands.describe("nao.existe"), [])

    def test_registered_once(self):
        with self.assertRaises(ValueError):
            commands.register(Spec("concept.generate", _count))

    def test_no_commercial_names(self):
        text = json.dumps(commands.describe(), ensure_ascii=False).lower()
        for word in ("revit", "archicad", "autocad", "sketchup"):
            self.assertNotIn(word, text)


class Params(unittest.TestCase):
    def refused(self, params, command="test.two"):
        doc = Document()
        result = commands.run(doc, command, params)
        self.assertFalse(result.ok)
        self.assertEqual(result.error, "invalid_params", result.message)
        self.assertEqual(walls(doc), 0)                                     # (nothing was started)
        self.assertFalse(doc.can_undo())
        return result.message

    def test_what_is_refused(self):
        self.assertIn("zzz", self.refused({"zzz": 1}))                      # a key it does not take
        self.assertIn("what", self.refused({}, "test.need"))                # a required one missing
        self.assertIn("fail", self.refused({"fail": "sim"}))                # the wrong kind
        self.assertIn("n", self.refused({"n": True}))                       # (a boolean is not a number)
        self.assertIn("n", self.refused({"n": 0}))
        self.assertIn("n", self.refused({"n": 10}))
        self.assertIn("n", self.refused({"n": 2.5}))
        self.assertIn("kind", self.refused({"kind": "c"}))
        self.assertIn("name", self.refused({"name": "comprido"}))
        self.assertIn("pts", self.refused({"pts": [1.0]}))
        self.assertIn("pts", self.refused({"pts": [1.0, 2.0, 3.0, 4.0]}))
        self.assertIn("pts[1]", self.refused({"pts": [1.0, "b"]}))
        self.assertIn("pts[0]", self.refused({"pts": [float("nan"), 1.0]}))
        self.assertIn("box.w", self.refused({"box": {}}))
        self.assertIn("box.w", self.refused({"box": {"w": 0}}))
        self.assertIn("box.h", self.refused({"box": {"w": 1, "h": 2}}))
        self.refused([1, 2])

    def test_defaults_filled_in(self):
        clean = commands.check_params({"n": 3}, commands.get("test.two").schema())
        self.assertEqual(clean, {"n": 3, "fail": False})
        box = {"w": 2.0}
        clean = commands.check_params({"box": box, "pts": (1, 2)}, commands.get("test.two").schema())
        self.assertEqual(clean["pts"], [1, 2])
        self.assertEqual(box, {"w": 2.0})                                   # (the caller's own is not touched)


class Running(unittest.TestCase):
    def test_one_step_and_the_result(self):
        doc = Document()
        result = commands.run(doc, "test.two", {}, origin="macro")
        self.assertTrue(result.ok)
        self.assertEqual((result.command, result.version, result.origin), ("test.two", 3, "macro"))
        self.assertEqual((result.created, result.changed, result.removed), (["a", "b"], ["c"], []))
        self.assertEqual(result.data, {"note": "feito"})
        self.assertEqual(result.undo_steps, 1)
        self.assertGreater(result.ms, 0.0)
        self.assertEqual(result.to_dict()["created"], ["a", "b"])
        self.assertEqual(walls(doc), 2)
        self.assertEqual(doc.undo_mark(), 1)                                # (two walls, one step)
        doc.undo()
        self.assertEqual(walls(doc), 0)
        doc.redo()
        self.assertEqual(walls(doc), 2)

    def test_failing_half_way_undoes_it_all(self):
        doc = Document()
        _wall(doc, -3.0)
        mark = doc.undo_mark()
        result = commands.run(doc, "test.two", {"fail": True})
        self.assertFalse(result.ok)
        self.assertEqual((result.error, result.message), ("on_purpose", "a meio"))
        self.assertEqual(walls(doc), 1)                                     # (the two it had made are gone)
        self.assertEqual(doc.undo_mark(), mark)
        self.assertEqual(result.undo_steps, 0)
        doc.undo()                                                          # (…and the step before is still there)
        self.assertEqual(walls(doc), 0)

    def test_a_defect_is_a_result_not_a_crash(self):
        doc = Document()
        with self.assertLogs("arqbim", level="ERROR"):
            result = commands.run(doc, "test.crash", {})
        self.assertEqual((result.ok, result.error, result.message), (False, "failed", "defeito"))
        self.assertEqual(walls(doc), 0)
        self.assertFalse(doc.can_undo())

    def test_unknown_command_and_origin(self):
        doc = Document()
        self.assertEqual(commands.run(doc, "nao.existe", {}).error, "unknown_command")
        self.assertEqual(commands.run(doc, "test.two", {}, origin="alguem").error, "invalid_origin")
        self.assertEqual(walls(doc), 0)

    def test_precondition(self):
        doc = Document()
        self.assertTrue(commands.run(doc, "test.need", {"what": "x"}).ok)
        result = commands.run(doc, "test.need", {"what": "x"})
        self.assertEqual((result.ok, result.error, result.message), (False, "precondition", "já há paredes"))
        self.assertEqual(walls(doc), 2)

    def test_preview_changes_nothing(self):
        doc = Document()
        result = commands.run(doc, "test.two", {}, preview=True)
        self.assertTrue(result.ok and result.preview)
        self.assertEqual(result.data, {"would": 2})
        self.assertEqual(walls(doc), 0)
        self.assertFalse(doc.can_undo())
        self.assertEqual(commands.run(doc, "test.two", {"n": 0}, preview=True).error, "invalid_params")
        self.assertEqual(commands.run(doc, "test.count", {}, preview=True).data, {"params": {}})

    def test_read_only_leaves_no_step(self):
        doc = Document()
        result = commands.run(doc, "test.count", {})
        self.assertEqual((result.ok, result.data, result.undo_steps), (True, {"walls": 0}, 0))
        self.assertFalse(doc.can_undo())

    def test_a_command_made_of_others_is_all_or_nothing(self):
        doc = Document()
        result = commands.run(doc, "test.outer", {})
        self.assertTrue(result.ok)
        self.assertEqual(result.created, ["x", "a", "b"])
        self.assertEqual(result.data["depth"], 0)
        self.assertEqual(walls(doc), 3)
        self.assertEqual(doc.undo_mark(), 1)                                # (three walls, two commands: one step)
        doc.undo()
        self.assertEqual(walls(doc), 0)
        result = commands.run(doc, "test.outer", {"fail": True})
        self.assertEqual((result.ok, result.error), (False, "on_purpose"))
        self.assertEqual(walls(doc), 0)                                     # (the outer one's wall too)
        self.assertEqual(doc.undo_mark(), 0)

    def test_the_old_way_still_works(self):
        doc = Document()
        _wall(doc, 0.0)                                                     # (a command made as before 0.661)
        self.assertTrue(commands.run(doc, "test.two", {}).ok)
        doc.undo()
        self.assertEqual(walls(doc), 1)
        doc.undo()
        self.assertEqual(walls(doc), 0)


class Journal(unittest.TestCase):
    def test_every_run_is_written(self):
        doc = Document()
        commands.run(doc, "test.two", {}, origin="manual")
        commands.run(doc, "test.two", {"fail": True}, origin="ai_external")
        commands.run(doc, "test.two", {}, origin="ai_external", preview=True)
        commands.run(doc, "test.outer", {}, origin="macro")
        commands.run(doc, "nao.existe", {}, origin="rule")
        log = commands.journal(doc)
        self.assertEqual([e["n"] for e in log], list(range(1, len(log) + 1)))
        self.assertEqual([(e["command"], e["origin"], e["ok"], e["depth"]) for e in log], [
            ("test.two", "manual", True, 0), ("test.two", "ai_external", False, 0),
            ("test.two", "ai_external", True, 0), ("test.two", "macro", True, 1), ("test.outer", "macro", True, 0),
            ("nao.existe", "rule", False, 0)])
        self.assertEqual(log[0]["created"], 2)
        self.assertEqual(log[1]["error"], "on_purpose")
        self.assertTrue(log[2]["preview"])
        self.assertEqual(log[0]["version"], 3)
        # how much was done by hand, by a macro, by an AI: the previews and the commands run by others left out
        self.assertEqual(commands.origin_counts(doc), {"manual": 1, "ai_external": 1, "macro": 1, "rule": 1})
        self.assertEqual(commands.origin_counts(doc, top_only=False)["macro"], 2)

    def test_the_journal_is_the_document_s(self):
        a, b = Document(), Document()
        commands.run(a, "test.count", {})
        self.assertEqual(len(commands.journal(a)), 1)
        self.assertEqual(commands.journal(b), [])
        a.new()
        self.assertEqual(commands.journal(a), [])                           # (a new project: a new journal)

    def test_written_to_a_file_when_asked(self):
        path = os.path.join(tempfile.mkdtemp(), "diario.jsonl")
        os.environ[commands.JOURNAL_ENV] = path
        try:
            doc = Document()
            commands.run(doc, "test.two", {"n": 2}, origin="automation")
        finally:
            del os.environ[commands.JOURNAL_ENV]
        commands.run(doc, "test.count", {})                                 # (off again: not written)
        with open(path, encoding="utf-8") as f:
            lines = [json.loads(line) for line in f]
        self.assertEqual(len(lines), 1)
        self.assertEqual((lines[0]["command"], lines[0]["origin"], lines[0]["params"]),
                         ("test.two", "automation", {"n": 2}))

    def test_kept_short(self):
        doc = Document()
        doc.command_log = [{"n": i} for i in range(1, commands.JOURNAL_MOST + 1)]
        commands.run(doc, "test.count", {})
        log = commands.journal(doc)
        self.assertEqual(len(log), commands.JOURNAL_MOST)
        self.assertEqual((log[0]["n"], log[-1]["n"]), (2, commands.JOURNAL_MOST + 1))


class Names(unittest.TestCase):
    def test_ids_do_not_change(self):
        """The names an automation or an AI kept: taking one away or renaming it breaks what was saved."""
        for command_id in (
                "concept.setup", "concept.space.create", "concept.space.update", "concept.space.move",
                "concept.space.resize", "concept.space.delete", "concept.zone.create", "concept.zone.update",
                "concept.zone.assign", "concept.zone.delete", "concept.relation.create", "concept.relation.update",
                "concept.relation.delete", "concept.boundary.set", "concept.site.set", "concept.profile.set",
                "concept.regularise", "concept.validate", "concept.generate", "concept.adopt", "concept.link.state",
                "concept.link.forget", "concept.variant.save", "concept.variant.restore", "concept.variant.delete",
                "concept.sample.load", "concept.clear", "bim.walls.create"):
            self.assertIsNotNone(commands.get(command_id), command_id)
        self.assertTrue(all(re.match(r"^[a-z_]+$", o) for o in commands.ORIGINS))
        self.assertEqual(len(commands.ORIGINS), 9)


if __name__ == "__main__":
    unittest.main()
