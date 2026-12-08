"""(0.661, docs/CONCEPCAO-ARQUITETURA.md §2) The program's commands for an AI over MCP: two tools, short in and out
(tokens are dear) — `commands` lists them or gives one's parameters, `command` runs one by its name.

An AI runs here exactly what the window's tools run (model/commands.run): the same names, the same parameters
checked before anything is done, one undo step each, the same validation in the way — and nothing else: no code of
its own, no file, no direct change of the model. Every run is written in the document's journal as "ai_external"."""

import json

from ..model import commands
from .protocol import ToolError

LIST_MOST = 200


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)


def _param(name, prop, required):
    kind = prop.get("type")
    kind = "|".join(kind) if isinstance(kind, list) else str(kind or "any")
    if "enum" in prop:
        kind = "|".join(str(v) for v in prop["enum"])
    return "{}{}:{}".format(name, "" if name in required else "?", kind)


def list_commands(session, args):
    """The commands: `id name (parameters)` a line, a `?` after the ones that may be left out. id: that one's whole
    schema. category / text: only those."""
    if args.get("id"):
        found = commands.describe(args["id"])
        if not found:
            raise ToolError("unknown command: {}".format(args["id"]))
        return _json(found[0])
    lines = []
    text = str(args.get("text") or "").lower()
    for spec in commands.all_commands():
        if args.get("category") and spec.category != args["category"]:
            continue
        if text and text not in spec.id and text not in spec.name[0].lower() and text not in spec.name[1].lower():
            continue
        params = " ".join(_param(k, p, spec.required) for k, p in spec.params.items())
        lines.append("{} — {}{}{}".format(spec.id, spec.name[1] or spec.name[0], " [reads]" if spec.read_only else "",
                                          " ({})".format(params) if params else ""))
    return "\n".join(lines[:LIST_MOST]) or "no commands"


def run_command(session, args):
    """A command run on the model (one undo step); preview=true: what it would do, nothing changed."""
    result = commands.run(session.doc, str(args.get("id") or ""), args.get("params") or {}, origin="ai_external",
                          preview=bool(args.get("preview")))
    if not result.ok:
        raise ToolError("{}: {}".format(result.error, result.message))
    out = {}
    for key in ("created", "changed", "removed"):
        ids = getattr(result, key)
        if ids:
            out[key] = ids if len(ids) <= 40 else ids[:40] + ["… {} more".format(len(ids) - 40)]
    out.update(result.data)
    return _json(out) if out else "done"


def definitions(schema):
    """[(name, description, input schema, fn(session, args), read only)] — schema: tools._strict."""
    return [
        ("commands", "The program's commands, a line each with its parameters. id: one's full schema. category, "
                     "text: filter.",
         schema({"id": {"type": "string"}, "category": {"type": "string"}, "text": {"type": "string"}}),
         list_commands, True),
        ("command", "Run a command by id with params (checked first; one undo step). preview=true: what it would "
                    "do, nothing changed.",
         schema({"id": {"type": "string"}, "params": {"type": "object"}, "preview": {"type": "boolean"}}, ["id"]),
         run_command, False),
    ]
