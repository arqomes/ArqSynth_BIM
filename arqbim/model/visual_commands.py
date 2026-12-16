"""(0.713) AutoVisualSchedule's commands (docs/ARQSYNTH_AUTOVISUALSCHEDULE.md §5): the pieces a query takes, the
visual maps and fichas made and brought up to date, equal pieces grouped, the checks, the comparison with the last
issue, the issue, the values entered by hand, the files. Each one the same function the window and an automation
call (model/visual_schedule.py); the ones that change the project are one undo step. `doc.visual.export` writes
files: no automation of origin runs it (those never write files)."""

from ..core.visual import categories as cats
from ..core.visual import fields as fl
from ..i18n import t
from . import visual_schedule as vs
from .commands import CommandError, command

_GUIDS = {"type": "array", "items": {"type": "string", "maxLength": 64}, "maxItems": 20000}
_TEXTS = {"type": "array", "items": {"type": "string", "maxLength": 40}, "maxItems": 50}
_CATEGORY = {"type": "string", "maxLength": 40, "default": ""}
_QUERY = {"category": _CATEGORY, "uses": _TEXTS, "exclude_uses": _TEXTS, "storeys": _GUIDS, "rooms": _GUIDS,
          "elements": _GUIDS, "words": {"type": "string", "maxLength": 80}, "material": {"type": "string",
                                                                                       "maxLength": 80},
          "classes": _TEXTS}
_MAP = dict(_QUERY, purpose={"type": "string", "enum": sorted(fl.PURPOSES), "default": vs.DEFAULT_PURPOSE},
            level={"type": "integer", "minimum": 1, "maximum": 4},
            by_instance={"type": "boolean", "default": False},
            tolerance={"type": "number", "exclusiveMinimum": 0.0, "maximum": 0.1},
            paper={"type": "string", "enum": list(vs.PAPERS), "default": "A3"},
            template={"type": "string", "maxLength": 20, "default": "full"},
            portrait={"type": "boolean", "default": False},
            prefix_scope={"type": "string", "enum": ["", "storey", "block"], "default": ""},
            block={"type": "string", "maxLength": 8, "default": ""},
            name={"type": "string", "maxLength": 40, "default": ""},
            # (0.718) the collective part: the table and fichas, the table with pictures and fichas, a catalogue grid
            composition={"type": "string", "enum": ["fichas", "table_images", "grid"], "default": "fichas"},
            order={"type": "string", "enum": ["code", "category", "type", "material", "storey", "room"],
                   "default": "code"},
            # (0.720) the fichas' model (§15): a given one's key (core/visual/models.BUILTIN) or the office's
            model={"type": "string", "maxLength": 60, "default": ""})
_KEY = {"type": "string", "maxLength": 80, "default": ""}


def _query(p):
    q = {k: p.get(k) for k in vs.QUERY_KEYS if p.get(k)}
    if p.get("category"):
        if p["category"] not in cats.BY_KEY:
            raise CommandError("invalid_params", "category must be one of: {}".format(", ".join(sorted(cats.BY_KEY))))
    return q


def _sizes(c):
    return vs.text_of("sizes", c.values.get("sizes"))


def _where_words(c):
    return " — ".join(x for x in (c.storey_name, vs.room_name(c.room_info) if c.room else t("vis.no_room")) if x)


@command("doc.visual.find", ("Encontrar componentes", "Find components"), "visual", read_only=True, params=_QUERY)
def _find(doc, p, context):
    """The pieces a query takes (§5: the elements found shown before the document is made): their GlobalIds, their
    category, their real sizes and where they are. Changes nothing."""
    found = vs.find(doc, _query(p))
    lines = ["  {} — {} — {} — {}".format(c.name or c.guid, cats.name(c.category), _sizes(c), _where_words(c))
             for c in found]
    return {"elements": [c.guid for c in found], "count": len(found),
            "words": t("vis.data.found", n=len(found)), "lines": lines}


def _spec(p, elements=None):
    query = _query(p)
    if elements is not None:
        query["elements"] = elements
    return {"category": p.get("category") or "", "purpose": p.get("purpose") or vs.DEFAULT_PURPOSE,
            "level": p.get("level"), "query": query, "paper": p.get("paper"), "template": p.get("template"),
            "portrait": p.get("portrait"), "by_instance": p.get("by_instance"), "tolerance": p.get("tolerance"),
            "prefix_scope": p.get("prefix_scope"), "block": p.get("block"), "name": p.get("name"),
            "composition": p.get("composition"), "order": p.get("order"), "model": p.get("model") or ""}


def _made_lines(doc, made):
    groups = vs._built(doc, made["key"])
    lines = []
    for code in made["groups"]:
        g = groups.get(code)
        if g is None:
            continue
        lines.append("  {} — {} — {} × {} — {}".format(
            code, vs.text_of("description", g["values"].get("description")),
            vs.text_of("quantity", g["values"]["quantity"]), vs.text_of("sizes", g["values"].get("sizes")),
            vs.text_of("location", g["values"].get("location"))))
        if g.get("mirror_of"):
            lines.append("    " + t("vis.mirror_note", other=g["mirror_of"]))
    if made.get("kept_issued"):
        lines.append(t("vis.data.kept_issued", names=", ".join(made["kept_issued"])))
    return lines


@command("doc.visual.map", ("Gerar mapa visual", "Make a visual map"), "visual", params=_MAP)
def _map(doc, p, context):
    """A visual map of the pieces a query takes (§3, §18): equal pieces grouped and coded (codes kept from one run to
    the next), a ficha sheet a group (its views and its table, as its purpose's level asks) and the collective table
    first. Run again: the same sheets brought up to date, nothing doubled. One undo step. Fails when no piece is
    found."""
    spec = _spec(p)
    if not vs.find(doc, spec["query"]):
        raise CommandError("precondition", t("vis.err.none"))
    if spec["model"]:
        clean = vs.clean_spec(spec)
        kept = (vs.state(doc)["maps"].get(vs.map_key(clean["category"], clean["purpose"], clean["name"])) or {})
        if vs.ficha_model(spec["model"], kept.get("model")) is None:
            raise CommandError("invalid_params", t("vis.err.model", model=spec["model"]))
    made = vs.make(doc, spec)
    return dict(made, words=t("vis.data.map", title=made["title"], n=len(made["groups"]), k=len(made["sheets"])),
                lines=_made_lines(doc, made))


@command("doc.visual.card", ("Gerar ficha individual", "Make a ficha"), "visual",
         params={"elements": _GUIDS, "purpose": _MAP["purpose"], "level": _MAP["level"], "paper": _MAP["paper"],
                 "template": _MAP["template"]})
def _card(doc, p, context):
    """A ficha of each piece given (§3: «Gerar ficha individual», the selection's): kept in the project's map of
    fichas with those made before — a piece a ficha, its code its own. One undo step."""
    chosen = [g for g in p.get("elements") or () if doc.get(g) is not None and vs.documentable(doc, doc.get(g))]
    if not chosen:
        raise CommandError("precondition", t("vis.err.no_selection"))
    key = vs.map_key("", p.get("purpose") or vs.DEFAULT_PURPOSE, "fichas")
    before = ((vs.state(doc)["maps"].get(key) or {}).get("spec") or {}).get("query", {}).get("elements") or []
    elements = list(dict.fromkeys([g for g in before if doc.get(g) is not None] + chosen))
    spec = {"category": "", "purpose": p.get("purpose") or vs.DEFAULT_PURPOSE, "level": p.get("level"),
            "query": {"elements": elements}, "paper": p.get("paper"), "template": p.get("template"),
            "by_instance": True, "name": "fichas"}
    made = vs.make(doc, spec, key)
    codes = sorted({vs.state(doc)["codes"].get(g, "") for g in chosen} - {""})
    return dict(made, chosen=codes, words=t("vis.data.card", codes=", ".join(codes), k=len(made["sheets"])),
                lines=_made_lines(doc, made))


@command("doc.visual.group", ("Agrupar componentes semelhantes", "Group similar components"), "visual",
         read_only=True, params=dict(_QUERY, tolerance=_MAP["tolerance"], by_instance=_MAP["by_instance"]))
def _group(doc, p, context):
    """Equal pieces told (§12), without making anything: each group with its code (the one it has or would get),
    how many, where, and its relations — mirrored, the same type with other measures, another material."""
    spec = {"category": p.get("category") or "", "query": _query(p), "tolerance": p.get("tolerance"),
            "by_instance": p.get("by_instance")}
    groups = vs.build(doc, vs.clean_spec(spec))
    if not groups:
        raise CommandError("precondition", t("vis.err.none"))
    lines = []
    for g in groups:
        lines.append("  {} — {} — {} un. — {}".format(g["code"], vs.text_of("sizes", g["values"].get("sizes")),
                                                     len(g["members"]), vs.text_of("location",
                                                                                   g["values"].get("location"))))
        if g["mirror_of"]:
            lines.append("    " + t("vis.mirror_note", other=g["mirror_of"]))
        if g["similar"]:
            lines.append("    " + t("vis.data.similar", codes=", ".join(g["similar"])))
        if g["other_material"]:
            lines.append("    " + t("vis.data.other_material", codes=", ".join(g["other_material"])))
    pieces = sum(len(g["members"]) for g in groups)
    return {"groups": [{"code": g["code"], "members": g["members"], "mirror_of": g["mirror_of"],
                        "similar": g["similar"], "other_material": g["other_material"]} for g in groups],
            "words": t("vis.data.groups", n=len(groups), k=pieces), "lines": lines}


def _maps(doc, key):
    maps = vs.state(doc)["maps"]
    if key:
        if key not in maps:
            raise CommandError("precondition", t("vis.err.no_map", map=key))    # (0.721: «key» is t's own)
        return [key]
    if not maps:
        raise CommandError("precondition", t("vis.err.no_maps"))
    return sorted(maps)


@command("doc.visual.update", ("Atualizar mapas", "Update the maps"), "visual", params={"map": _KEY})
def _update(doc, p, context):
    """The maps (this one, or all) made again from the model as it is (§20): only what changed changes — codes kept,
    the values entered by hand kept, nothing doubled; an issued ficha is never changed silently: it is said outdated
    until issued again. One undo step."""
    lines, total = [], 0
    out = {}
    for key in _maps(doc, p.get("map")):
        changed, gone, new = vs.outdated(doc, key)
        spec = vs.state(doc)["maps"][key].get("spec") or {}
        made = vs.make(doc, spec, key)
        out[key] = {"changed": changed, "gone": gone, "new": new, "sheets": made["sheets"],
                    "removed": made["removed"]}
        total += len(changed) + len(gone) + len(new)
        lines.append(t("vis.data.updated_map", title=made["title"], c=len(changed), g=len(gone), n=len(new)))
        for code in changed:
            lines.append("    " + t("vis.data.changed", code=code))
    return {"maps": out, "words": t("vis.data.updated", n=total), "lines": lines}


@command("doc.visual.check", ("Verificar mapas", "Check the maps"), "visual", read_only=True,
         params={"map": _KEY})
def _check(doc, p, context):
    """The checks before a map is published (§26): errors, warnings, recommendations, information — each with its
    component."""
    lines, counts = [], {s: 0 for s in fl.SEVERITIES}
    found = []
    for key in _maps(doc, p.get("map")):
        for f in vs.checks(doc, key):
            counts[f.severity] += 1
            detail = dict(f.detail)
            if "field" in detail:
                detail["field"] = t("vis.field." + detail["field"]).lower()
            if "fields" in detail:
                detail["fields"] = ", ".join(t("vis.field." + k).lower() for k in detail["fields"])
            words = t("vis.check." + f.what, **detail)
            lines.append("  [{}] {}{}".format(t("vis.sev." + f.severity), (f.code + ": ") if f.code else "", words))
            found.append({"map": key, "severity": f.severity, "what": f.what, "code": f.code})
    return dict(counts, findings=found, lines=lines,
                words=t("vis.data.check", e=counts["error"], w=counts["warning"], r=counts["recommendation"],
                        i=counts["info"]))


@command("doc.visual.compare", ("Comparar componentes", "Compare components"), "visual", read_only=True,
         params={"map": _KEY})
def _compare(doc, p, context):
    """What changed in each component since its map was last issued (else made) (§21): new, gone, changed (sizes,
    cut-outs, material, quantity, location…), and which need a new price or their fabrication checked again."""
    lines, rows = [], []
    for key in _maps(doc, p.get("map")):
        for row in vs.compare(doc, key):
            rows.append(dict(row, map=key))
            what = ", ".join(t("vis.change." + w) for w, _a, _b in row["changes"])
            needs = [t("vis.data.needs_quote")] if row["quote"] else []
            needs += [t("vis.data.needs_fabrication")] if row["fabrication"] else []
            lines.append("  {} — {}{}{}".format(row["code"], t("vis.state." + row["state"]),
                                               (": " + what) if what else "",
                                               (" — " + ", ".join(needs)) if needs else ""))
    return {"changes": rows, "words": t("vis.data.compare", n=len(rows)), "lines": lines}


@command("doc.visual.issue", ("Emitir mapa", "Issue the map"), "visual",
         params={"map": _KEY, "text": {"type": "string", "maxLength": 120, "default": ""}})
def _issue(doc, p, context):
    """A map issued (§20): its components as they are kept as a revision (01, 02…) that never changes; the revision
    written on its sheets. One undo step."""
    keys = _maps(doc, p.get("map"))
    done = {}
    for key in keys:
        done[key] = vs.issue(doc, key, p.get("text") or "")
    lines = ["  {} — {}".format(vs.state(doc)["maps"][k].get("title") or k, t("vis.data.rev", rev=r))
             for k, r in done.items()]
    return {"issued": done, "words": t("vis.data.issued", n=len(done)), "lines": lines}


@command("doc.visual.set", ("Completar ficha", "Complete a ficha"), "visual",
         params={"code": {"type": "string", "maxLength": 40, "default": ""},
                 "field": {"type": "string", "enum": [""] + list(fl.MANUAL), "default": ""},
                 "value": {"type": "string", "maxLength": 400, "default": ""},
                 "element": {"type": "string", "maxLength": 64, "default": ""},
                 "front": {"type": "integer", "minimum": 0, "maximum": 3},
                 # (0.719) several fields at once — {field: text}, «» gives the model's back
                 "values": {"type": "object", "default": {}}})
def _set(doc, p, context):
    """A value of a component entered by hand (§6: what the model lacks — finish, maker, price, edges…), kept by its
    code — or several (values: {field: text}, the «Completar ficha» window's); or (element + front) another face of a
    piece taken as its front. One undo step."""
    if p.get("element") and p.get("front") is not None:
        if doc.get(p["element"]) is None:
            raise CommandError("precondition", t("vis.err.no_element"))
        vs.set_front(doc, p["element"], p["front"])
        return {"words": t("vis.data.front"), "lines": []}
    if p.get("code") and p.get("values"):
        values = p["values"]
        bad = [k for k in values if (k not in fl.MANUAL and not vs.custom_key(k)) or not isinstance(values[k], str)
               or len(values[k]) > 400]
        if bad:
            raise CommandError("invalid_params", "values: " + bad[0])
        vs.set_manuals(doc, p["code"], values)
        return {"words": t("vis.data.set_many", code=p["code"], n=len(values)), "lines": []}
    if not p.get("code") or not p.get("field"):
        raise CommandError("invalid_params", "code and field, or element and front")
    vs.set_manual(doc, p["code"], p["field"], p.get("value") or "")
    return {"words": t("vis.data.set", code=p["code"], field=t("vis.field." + p["field"]).lower()), "lines": []}


@command("doc.visual.model", ("Alterar modelo da ficha", "Change the ficha model"), "visual",
         params={"map": {"type": "string", "maxLength": 80},
                 "model": {"type": "object"},
                 "save_as": {"type": "string", "maxLength": 60, "default": ""}},
         required=("map", "model"))
def _model(doc, p, context):
    """(0.721, pedido §15) A map's fichas laid out by a model changed by hand (its blocks: core/visual/models): kept with
    the map, the fichas made again; save_as: also kept as one of the office's models under that name, for every
    project. One undo step."""
    from ..core.visual import models as vm
    from . import visual_models
    if p["map"] not in (vs.state(doc).get("maps") or {}):
        raise CommandError("precondition", t("vis.err.no_map", map=p["map"]))
    try:
        model = vm.check(dict(p["model"]))
    except (ValueError, TypeError) as e:
        raise CommandError("invalid_params", "model: {}".format(e))
    made = vs.set_map_model(doc, p["map"], model)
    out = {"words": t("vis.data.model", n=len(made["groups"])), "lines": []}
    if p.get("save_as"):
        out["saved"] = visual_models.save(dict(model, name=p["save_as"]))
        out["lines"].append(t("vis.data.model_saved", name=p["save_as"]))
    return out


@command("doc.visual.where",("Onde está nos mapas", "Where it is in the maps"), "visual", read_only=True,
         params={"element": {"type": "string", "maxLength": 64}}, required=("element",))
def _where(doc, p, context):
    """The maps and fichas a piece is in (§14: from the model to its ficha)."""
    found = vs.where(doc, p["element"])
    return {"maps": [{"map": k, "code": c, "sheet": s} for k, c, s in found],
            "words": t("vis.data.where", n=len(found)), "lines": ["  {} — {}".format(c, k) for k, c, _s in found]}


@command("doc.visual.export", ("Exportar mapas visuais", "Export the visual maps"), "visual", read_only=True,
         params={"map": _KEY, "folder": {"type": "string", "maxLength": 400},
                 "formats": {"type": "array", "items": {"type": "string", "enum": ["pdf", "xlsx", "csv"]},
                             "default": ["pdf", "xlsx"], "maxItems": 3},
                 "each": {"type": "boolean", "default": False}}, required=("folder",))
def _export(doc, p, context):
    """The maps (this one, or all) written to a folder (§22): one PDF a map with all its sheets — and, each, one a
    ficha (BC-001_IS_SUITE.pdf) —, its collective table as XLSX / CSV. A quote's and a supplier's copy without the
    client's name nor the site. Writes files: not an automation of origin."""
    written = []
    for key in _maps(doc, p.get("map")):
        written += vs.export(doc, key, p["folder"], tuple(p.get("formats") or ("pdf",)), bool(p.get("each")))
    import os
    return {"files": written, "words": t("vis.data.exported", n=len(written), folder=p["folder"]),
            "lines": ["  " + os.path.basename(path) for path in written]}
