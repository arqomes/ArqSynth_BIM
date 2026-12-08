"""The MCP server (0.268): the protocol (initialize, tools/list, tools/call, errors, notifications), the tools on a
model (a house made, read back as a table, a door, its IFC data, a change, undone, saved and opened again), a real
session through stdin / stdout, and what it costs to read its tools."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from arqbim.mcp.protocol import Server  # noqa: E402
from arqbim.mcp.tools import INSTRUCTIONS, Session, tools  # noqa: E402


def _read(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def call(server, name, arguments=None, mid=1):
    answer = server.handle({"jsonrpc": "2.0", "id": mid, "method": "tools/call",
                            "params": {"name": name, "arguments": arguments or {}}})
    result = answer["result"]
    return result["content"][0]["text"], result["isError"]


class McpProtocol(unittest.TestCase):
    """initialize agrees the client's version (an unknown one: the newest), says its tools and a few words of how
    to use them; ping; tools/list with read-only hints; an unknown method: -32601; a notification: no answer; the
    tool list short (what every request of the AI carries)."""

    def setUp(self):
        self.server = Server("arqsynth-bim", "test", tools(Session()), INSTRUCTIONS)

    def test_protocol(self):
        init = self.server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                                   "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                                              "clientInfo": {"name": "t", "version": "1"}}})["result"]
        self.assertEqual(init["protocolVersion"], "2025-03-26")
        self.assertIn("tools", init["capabilities"])
        self.assertTrue(init["instructions"])
        newer = self.server.handle({"jsonrpc": "2.0", "id": 2, "method": "initialize",
                                    "params": {"protocolVersion": "2099-01-01"}})["result"]
        self.assertEqual(newer["protocolVersion"], "2025-06-18")
        self.assertIsNone(self.server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}))
        self.assertEqual(self.server.handle({"jsonrpc": "2.0", "id": 3, "method": "ping"})["result"], {})
        listed = self.server.handle({"jsonrpc": "2.0", "id": 4, "method": "tools/list"})["result"]["tools"]
        names = [t["name"] for t in listed]
        self.assertEqual(names, ["summary", "query", "get", "create", "edit", "delete", "undo", "file",
                                 "graph_nodes", "graph", "graph_eval", "graph_apply",     # (0.543: the Visual Graph)
                                 "covering",                                              # (0.570: Revestimentos)
                                 "commands", "command"])                                  # (0.661: the commands)
        self.assertTrue(next(t for t in listed if t["name"] == "query")["annotations"]["readOnlyHint"])
        self.assertEqual(self.server.handle({"jsonrpc": "2.0", "id": 5, "method": "nope"})["error"]["code"], -32601)
        size = len(json.dumps(listed, ensure_ascii=False, separators=(",", ":")))
        self.assertLess(size, 5550)                         # (about a thousand tokens, all the tools; 0.570: one
        #                                                      more tool for the Revestimentos, ~150 tokens; 0.584:
        #                                                      additionalProperties false — wrong keys refused;
        #                                                      0.661: the two of the commands, ~150 tokens — every
        #                                                      command to come is reached by them, none more a tool)


class McpDuRestaurante(unittest.TestCase):
    """0.584: the faults the DU Restaurante test found (2026-11-13), each one now said or right — B2 a key outside
    params or not of its kind: an error; B7 fields as a string: its words; B4 the rooms in query and summary; B5 a
    room said by its name, with its area; B6 a room where one already is: refused; B3 a roof on a storey of its own
    rests on the walls of the storey under it (not 2,80 over its level); B8 a storey renamed, moved, made active,
    deleted when empty; B9 the unsaved model kept when the server stops."""

    def test_windows_path(self):
        """The program in WSL: a path as Windows gives it (D:\\obra\\casa.ifc) read as this Linux sees it."""
        from arqbim.mcp.tools import local_path
        if os.name == "posix":
            self.assertEqual(local_path("D:\\ARKTETUS\\DU RESTAURANTE\\a.ifc"), "/mnt/d/ARKTETUS/DU RESTAURANTE/a.ifc")
            self.assertEqual(local_path("c:/BIM/x.ifc"), "/mnt/c/BIM/x.ifc")
        self.assertEqual(local_path("/mnt/d/a.ifc"), "/mnt/d/a.ifc")
        self.assertIsNone(local_path(None))

    def test_faults(self):
        session = Session()
        server = Server("arqsynth-bim", "test", tools(session), INSTRUCTIONS)
        square = [[0, 0], [10, 0], [10, 8], [0, 8]]
        self.assertFalse(call(server, "create", {"kind": "storey", "params": {"name": "Terraço", "z": 9.42}})[1])
        self.assertFalse(call(server, "create", {"kind": "storey", "params": {"name": "Cob", "z": 12.56}})[1])
        text, error = call(server, "create", {"kind": "walls", "storey": "Terraço", "params": {"points": square}})
        self.assertTrue(error)
        self.assertIn("unknown argument storey", text)
        text, error = call(server, "create", {"kind": "walls", "params": {"nivel": "Terraço", "points": square}})
        self.assertTrue(error)
        self.assertIn("no nivel", text)
        self.assertNotIn("IfcWall", call(server, "summary")[0])
        text, error = call(server, "create", {"kind": "walls", "params": {"storey": "Terraço", "points": square,
                                                                          "height": 3.14}})
        self.assertFalse(error, text)
        text, error = call(server, "create", {"kind": "roof", "params": {"storey": "Cob", "outline": square,
                                                                         "form": "flat"}})
        self.assertFalse(error, text)
        eave = float(text.split("eave ")[1])
        self.assertLess(abs(eave - 0.15 - 12.56), 0.02, text)          # (its underside on the walls' top)
        text, error = call(server, "create", {"kind": "room", "params": {"storey": "Terraço", "at": [5, 4],
                                                                         "name": "HALL DE ENTRADA"}})
        self.assertFalse(error, text)
        self.assertIn('"HALL DE ENTRADA"', text)
        self.assertIn("m²", text)
        text, error = call(server, "create", {"kind": "room", "params": {"storey": "Terraço", "at": [3, 3]}})
        self.assertTrue(error)
        self.assertIn("already in room", text)
        rows = call(server, "query", {"class": "IfcSpace"})[0].splitlines()
        self.assertEqual(len(rows), 2)
        self.assertIn("HALL DE ENTRADA\t1\tTerraço", rows[1])
        self.assertIn("IfcSpace 1", call(server, "summary")[0])
        self.assertEqual(call(server, "query", {"fields": "id class", "limit": 1})[0].splitlines()[0], "id\tclass")
        self.assertTrue(call(server, "query", {"fields": 5})[1])
        ground = next(g for g, n, _z in session.ifc.storeys() if n not in ("Terraço", "Cob"))
        ref = session.ref(ground)
        text, error = call(server, "edit", {"ids": [ref], "set": {"name": "Rés-do-chão", "z": 3.14}})
        self.assertFalse(error, text)
        self.assertIn(("Rés-do-chão", 3.14), [(n, round(z, 2)) for _g, n, z in session.ifc.storeys()])
        terrace = next(g for g, n, _z in session.ifc.storeys() if n == "Terraço")
        call(server, "edit", {"ids": [session.ref(terrace)], "set": {"active": True}})
        self.assertEqual(session.doc.active_storey, terrace)
        text, error = call(server, "delete", {"ids": [session.ref(terrace)]})
        self.assertTrue(error)
        self.assertIn("not empty", text)
        self.assertFalse(call(server, "delete", {"ids": [ref]})[1])
        self.assertNotIn("Rés-do-chão", [n for _g, n, _z in session.ifc.storeys()])
        with tempfile.TemporaryDirectory() as home:
            old = os.environ.get("HOME"), os.environ.get("USERPROFILE")
            os.environ["HOME"] = os.environ["USERPROFILE"] = home
            try:
                kept = session.keep_unsaved()
                self.assertTrue(kept and os.path.exists(kept))
                fresh = Server("arqsynth-bim", "test", tools(Session()), INSTRUCTIONS)
                self.assertIn("unsaved model", call(fresh, "summary")[0])
            finally:
                for k, v in zip(("HOME", "USERPROFILE"), old):
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v


class McpTools(unittest.TestCase):
    """A house of four walls made in one call; the summary; the walls as a table with their IsExternal; a door in
    the first; its IFC data; a fire rating set on a wall; a column moved; undone; saved, opened again; a wrong id:
    an error the AI can read."""

    def test_tools(self):
        server = Server("arqsynth-bim", "test", tools(Session()), INSTRUCTIONS)
        text, error = call(server, "create", {"kind": "walls", "params": {
            "points": [[0, 0], [10, 0], [10, 6], [0, 6]], "closed": True}})
        self.assertFalse(error, text)
        self.assertEqual(text.count("#"), 4)
        self.assertIn("IfcWall 4", call(server, "summary")[0])
        table, _ = call(server, "query", {"class": "wall", "fields": ["id", "name", "length", "IsExternal"]})
        rows = table.splitlines()
        self.assertEqual(rows[0], "id\tname\tlength\tIsExternal")
        self.assertEqual(len(rows), 5)
        self.assertTrue(all(r.endswith("\ttrue") for r in rows[1:]))
        first = rows[1].split("\t")[0]
        text, error = call(server, "create", {"kind": "door", "params": {"wall": first, "at": 1.0}})
        self.assertFalse(error, text)
        door = text.split()[1]
        info, _ = call(server, "get", {"id": door})
        self.assertIn("IfcDoor", info)
        self.assertIn("IsExternal=true", info)
        self.assertIn("in wall: " + first, info)
        call(server, "edit", {"ids": [first], "set": {"FireRating": "EI 30"}})
        self.assertIn("FireRating=EI 30", call(server, "get", {"id": first})[0])
        text, _ = call(server, "create", {"kind": "column", "params": {"at": [20, 0]}})
        column = text.split()[1]
        call(server, "edit", {"ids": [column], "move": [1, 2]})
        self.assertIn("undone", call(server, "undo")[0])
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "casa.ifc")
            self.assertIn("saved", call(server, "file", {"action": "save", "path": path})[0])
            self.assertIn("opened", call(server, "file", {"action": "open", "path": path})[0])
            self.assertIn("IfcWall 4", call(server, "summary")[0])
        text, error = call(server, "get", {"id": "#99999999"})
        self.assertTrue(error)
        self.assertIn("no element", text)


class McpIfcData(unittest.TestCase):
    """0.274: the IFC data through the MCP — a house of four walls: the summary with missing=true says the walls' fire
    rating is missing in 4; the wall types as a table (one, 4 of it); the type's fire rating set in one call: every
    wall has it (the type's), the summary no longer says it is missing; get on the type: its data."""

    def test_ifc_data(self):
        server = Server("arqsynth-bim", "test", tools(Session()), INSTRUCTIONS)
        call(server, "create", {"kind": "walls", "params": {"points": [[0, 0], [10, 0], [10, 6], [0, 6]]}})
        text, _ = call(server, "summary", {"missing": True})
        self.assertIn("missing in IfcWall of 4 (Pset_WallCommon)", text)
        self.assertIn("FireRating 4", text)
        table, _ = call(server, "query", {"class": "IfcWallType"})
        rows = table.splitlines()
        self.assertEqual(rows[0], "id\tname\tcount")
        self.assertEqual(len(rows), 2)
        type_id, _name, count = rows[1].split("\t")
        self.assertEqual(count, "4")
        text, error = call(server, "edit", {"ids": [type_id], "set": {"FireRating": "EI 60"}})
        self.assertFalse(error, text)
        walls, _ = call(server, "query", {"class": "wall", "fields": ["id", "FireRating"]})
        self.assertTrue(all(r.endswith("\tEI 60") for r in walls.splitlines()[1:]))
        self.assertNotIn("FireRating 4", call(server, "summary", {"missing": True})[0])
        info, _ = call(server, "get", {"id": type_id})
        self.assertIn("elements of it: 4", info)
        self.assertIn("FireRating=EI 60", info)


class McpLink(unittest.TestCase):
    """0.269: the window's link written in the user's folder (port, key), read back, taken away only by the window
    that wrote it; with no window listening, a linked server's tools say so (an error the AI can read); the show
    tool only there."""

    def test_link(self):
        from arqbim.mcp import link
        from arqbim.mcp.tools import definitions, linked_tools
        old = os.environ.get("HOME"), os.environ.get("USERPROFILE")
        with tempfile.TemporaryDirectory() as home:
            os.environ["HOME"] = os.environ["USERPROFILE"] = home
            try:
                self.assertIsNone(link.read())
                link.write(1, "abc")
                self.assertEqual((link.read()["port"], link.read()["token"]), (1, "abc"))
                link.remove("other")
                self.assertIsNotNone(link.read())
                server = Server("arqsynth-bim", "test", linked_tools(), INSTRUCTIONS)
                text, error = call(server, "summary")
                self.assertTrue(error)
                self.assertIn("does not answer", text)
                link.remove("abc")
                self.assertIsNone(link.read())
                text, error = call(server, "summary")
                self.assertIn("not open", text)
            finally:
                for k, v in zip(("HOME", "USERPROFILE"), old):
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v
        self.assertNotIn("show", [d[0] for d in definitions()])
        self.assertIn("show", [d[0] for d in definitions(live=True)])


class McpInstall(unittest.TestCase):
    """0.270: the server's entry (this Python, -m arqbim.mcp, the program's folder in PYTHONPATH); put into a config
    file that has another server — the other kept, a copy left beside it; into one not there yet — made; the line
    for Claude Code in its documented form (options, the name, --, the command)."""

    def test_install(self):
        from arqbim.mcp import install
        distro = os.environ.pop("WSL_DISTRO_NAME", None)   # (the tests run in WSL: this case first as elsewhere)
        try:
            self._install(install)
        finally:
            if distro is not None:
                os.environ["WSL_DISTRO_NAME"] = distro

    def test_install_wsl(self):
        """0.584 (B1 of the DU Restaurante test): the program in WSL, the AI's program in Windows — Windows' wsl.exe
        starts it there, the distribution and user named, the environment set inside by `env`."""
        from unittest import mock
        from arqbim.mcp import install
        with mock.patch.object(install.sys, "platform", "linux"), \
                mock.patch.dict(os.environ, {"WSL_DISTRO_NAME": "Ubuntu-24.04"}):
            e = install.entry()
            line = install.claude_code_line()
        self.assertEqual(e["command"], "wsl.exe")
        self.assertEqual(e["args"][:5], ["-d", "Ubuntu-24.04", "-u", e["args"][3], "-e"])
        self.assertEqual(e["args"][5], "env")
        self.assertIn("PYTHONIOENCODING=utf-8", e["args"])
        self.assertTrue(any(a.startswith("PYTHONPATH=") for a in e["args"]))
        self.assertEqual(e["args"][-2:], ["-m", "arqbim.mcp"])
        self.assertIn("-- wsl.exe -d Ubuntu-24.04 -u ", line)

    def _install(self, install):
        e = install.entry()
        self.assertEqual(e["args"], ["-m", "arqbim.mcp"])
        self.assertTrue(os.path.isdir(os.path.join(e["env"]["PYTHONPATH"], "arqbim")))
        self.assertIn(install.NAME, json.loads(install.config_text())["mcpServers"])
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "Claude", "claude_desktop_config.json")
            install.merge_into(path)
            self.assertIn(install.NAME, _read(path)["mcpServers"])
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"mcpServers": {"other": {"command": "x"}}, "theme": "dark"}, f)
            install.merge_into(path, file="/tmp/casa.ifc")
            data = _read(path)
            self.assertEqual(set(data["mcpServers"]), {"other", install.NAME})
            self.assertEqual(data["theme"], "dark")
            self.assertEqual(data["mcpServers"][install.NAME]["args"][-2:], ["--file", "/tmp/casa.ifc"])
            self.assertTrue(os.path.exists(path + ".bak"))
            with open(path, "w", encoding="utf-8") as f:
                f.write("[1, 2]")
            with self.assertRaises(ValueError):
                install.merge_into(path)
        line = install.claude_code_line()
        self.assertTrue(line.startswith("claude mcp add --env "))
        self.assertIn("--transport stdio --scope user {} -- ".format(install.NAME), line)
        self.assertTrue(line.endswith("-m arqbim.mcp"))


class McpStdio(unittest.TestCase):
    """python -m arqbim.mcp spoken to through stdin / stdout as a client does: an answer a line each, valid JSON,
    nothing else on stdout."""

    def test_stdio(self):
        messages = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "summary", "arguments": {}}},
        ]
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with tempfile.TemporaryDirectory() as home:         # (no window's link there: a model of its own)
            env = dict(os.environ, HOME=home, USERPROFILE=home)
            run = subprocess.run([sys.executable, "-m", "arqbim.mcp"], cwd=root, timeout=120, capture_output=True,
                                 input="\n".join(json.dumps(m) for m in messages) + "\n", text=True,
                                 encoding="utf-8", env=env)
        lines = [line for line in run.stdout.splitlines() if line.strip()]
        self.assertEqual(len(lines), 3, run.stdout + run.stderr)
        answers = [json.loads(line) for line in lines]
        self.assertEqual([a["id"] for a in answers], [1, 2, 3])
        self.assertIn("storeys:", answers[2]["result"]["content"][0]["text"])


if __name__ == "__main__":
    unittest.main()
