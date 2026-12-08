"""0.661 — The command engine over MCP: an AI lists the program's commands and runs one by its name — the same
commands as the window's, checked the same way, written in the journal as the AI's; nothing else is offered."""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from arqbim.mcp import tools  # noqa: E402
from arqbim.mcp.protocol import ToolError  # noqa: E402
from arqbim.model import commands  # noqa: E402


class CommandTools(unittest.TestCase):
    def setUp(self):
        self.s = tools.Session()

    def call(self, name, **args):
        return tools.run(self.s, name, args)

    def test_listed(self):
        defs = {d[0]: d for d in tools.definitions()}
        self.assertTrue(defs["commands"][4])                            # (reads only)
        self.assertFalse(defs["command"][4])
        self.assertEqual(defs["command"][2]["additionalProperties"], False)
        listed = self.call("commands", category="concept")
        self.assertIn("concept.generate — Generate BIM", listed)
        self.assertIn("concept.validate — Validate the Concept [reads]", listed)
        self.assertNotIn("bim.walls.create", listed)
        self.assertLess(len(listed), 6000)                              # (short: a line a command)
        self.assertIn("uid:string", self.call("commands", text="resize"))
        one = json.loads(self.call("commands", id="concept.space.create"))
        self.assertEqual(one["schema"]["properties"]["target_area"], {"type": "number", "minimum": 0})
        with self.assertRaises(ToolError):
            self.call("commands", id="nao.existe")

    def test_a_house_made_by_commands(self):
        made = json.loads(self.call("command", id="concept.sample.load", params={"sketch": True}))
        self.assertEqual(len(made["created"]), 12)
        with self.assertRaises(ToolError) as refused:                   # (the same validation in the way)
            self.call("command", id="concept.generate")
        self.assertTrue(str(refused.exception).startswith("blocked: "))
        would = json.loads(self.call("command", id="concept.regularise", preview=True))
        self.assertEqual(would["status"], "valid")
        self.assertTrue(all(s.rect is None for s in self.s.doc.concept.spaces.values()))    # (a preview: untouched)
        self.call("command", id="concept.regularise")
        out = json.loads(self.call("command", id="concept.generate"))
        self.assertEqual((out["walls"]["created"], out["doors"]["created"], out["spaces"]["created"]), (17, 11, 11))
        self.assertEqual(len(out["created"]), 41)                       # (a long list is cut short)
        self.assertIn("IfcWall 17", self.call("summary").replace(":", ""))
        self.call("undo")
        self.assertEqual(len(self.s.ifc.file.by_type("IfcWall")), 0)
        origins = commands.origin_counts(self.s.doc)
        self.assertEqual(set(origins), {"ai_external"})                 # (said in the journal: it was the AI)

    def test_refused_with_the_reason(self):
        for args, start in (({"id": "nao.existe"}, "unknown_command"),
                            ({"id": "concept.space.create", "params": {"area": 9}}, "invalid_params"),
                            ({"id": "concept.space.create", "params": {"target_area": "grande"}}, "invalid_params"),
                            ({"id": "concept.space.delete", "params": {"uids": ["x"]}}, "not_found"),
                            ({"id": "concept.clear"}, "precondition")):
            with self.assertRaises(ToolError) as refused:
                self.call("command", **args)
            self.assertTrue(str(refused.exception).startswith(start + ": "), str(refused.exception))
        self.assertTrue(self.s.doc.concept.empty())
        self.assertFalse(self.s.doc.can_undo())

    def test_nothing_but_the_registered_commands(self):
        """No way in to code or files through these two tools: an id is looked up, never run as anything else."""
        for bad in ("__import__('os').system('x')", "../../etc/passwd", "commands.run", "concept.generate; x", ""):
            with self.assertRaises(ToolError) as refused:
                self.call("command", id=bad)
            self.assertTrue(str(refused.exception).startswith("unknown_command"))
        with self.assertRaises(ToolError):
            self.call("command", id="concept.setup", params={"storey": "x", "__class__": "y"})


if __name__ == "__main__":
    unittest.main()
