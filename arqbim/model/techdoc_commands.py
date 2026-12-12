"""(0.701) AutoDetails' and AutoSpecification's commands in the one registry (docs/ARQSYNTH_AUTODETAILS_AUTOSPEC.md
§8), run by the automation engine as any other.

AutoDetails: `doc.details.junctions` (the junctions found — it changes nothing), `doc.details.analyse` (the details
the project needs for its phase and profile, each with the library's template or none — it changes nothing),
`doc.details.register` (the list kept as the project's register, numbered), `doc.details.choose` (a detail of the
selection taken off the list, or put back), `doc.details.index` (the register as a table — it changes nothing).

AutoSpecification: `doc.techdoc.configure` (phase, profile, how the storeys are described), `doc.spec.generate`
(the descriptive or the justification report made again from the model), `doc.spec.paragraph` (a paragraph of the
designer's, added, changed, locked or removed), `doc.spec.check` (the written documents and the register against the
model — it changes nothing), `doc.spec.issue` (a document issued: kept as it is), `doc.spec.export` (the files).

Every result carries "words" (one line) and "lines" (the rest), in the program's language, for the panel."""

import os

from ..core.techdoc import documents as dm
from ..core.techdoc import junctions as jn
from ..core.techdoc import knowledge as kn
from ..core.techdoc import requirements as rq
from ..core.techdoc import writers
from ..i18n import lang, t
from . import techdoc as td
from .commands import CommandError, command

_GUIDS = {"type": "array", "items": {"type": "string", "maxLength": 40}, "maxItems": 2000}
_DOCS = {"type": "string", "enum": [k for k, _pt, _en in dm.DOCUMENTS], "default": "memoria_descritiva"}
LINES_MOST = 60


def _name(pair):
    return pair[0 if lang() == "pt" else 1] or pair[0]


def _kind_name(kind):
    return t("techdoc.kind." + kind)


def _storeys(doc, keys):
    names = td.storey_names(doc)
    return ", ".join(dict.fromkeys(names.get(k, "?") for k in keys))


# ---------------------------------------------------------------- configure

@command("doc.techdoc.configure", ("Configurar documentação", "Set up the documentation"), "specification",
         params={"phase": {"type": "string", "enum": [""] + [k for k, *_r in rq.PHASES]},
                 "profile": {"type": "string", "enum": [""] + [k for k, *_r in rq.PROFILES]},
                 "level": {"type": "string", "enum": [""] + list(dm.LEVELS)}})
def _configure(doc, p, context):
    """The documentation's phase (what depth of details), its profile (economical, conventional, high quality, less
    skilled labour, industrialised, refurbishment, tenders, custom) and how the storeys are described (summary,
    conventional, detailed) — kept in the project. One undo step; nothing changed: none."""
    st = dict(td.state(doc))
    for key in ("phase", "profile", "level"):
        if p.get(key):
            st[key] = p[key]
    changed = td.write_state(doc, st, t("techdoc.cmd_configure"))
    words = t("techdoc.configured", phase=_name(rq.PHASE_NAMES[st["phase"]]),
              profile=_name(rq.PROFILE_NAMES[st["profile"]]), level=t("techdoc.level." + st["level"]))
    return {"phase": st["phase"], "profile": st["profile"], "level": st["level"], "changed_state": changed,
            "words": words, "lines": [t("techdoc.depth." + str(rq.depth(st["phase"], st["profile"])))]}


# ---------------------------------------------------------------- AutoDetails

@command("doc.details.junctions", ("Detetar encontros construtivos", "Find the construction junctions"), "details",
         read_only=True)
def _junctions(doc, p, context):
    """Every junction of the building — walls meeting, a window's jambs, head and sill, an outside door's threshold,
    a wall on a slab, a slab's edge at the façade, the walls at the ground, a roof's edge, parapet or eaves, a wet
    room, a shower — counted by kind, with how many different constructions (typical details and variants). Read
    from the model's geometry and materials; it changes nothing."""
    reading = td.read(doc)
    by_kind = {}
    for g in reading.groups:
        row = by_kind.setdefault(g.kind, {"kind": g.kind, "junctions": 0, "groups": 0})
        row["junctions"] += g.count
        row["groups"] += 1
    rows = [by_kind[k] for k in jn.KINDS if k in by_kind]
    lines = [t("techdoc.junction_row", kind=_kind_name(r["kind"]), n=r["junctions"], k=r["groups"]) for r in rows]
    if reading.unread:
        lines.append(t("techdoc.unread", n=reading.unread))
    return {"junctions": len(reading.junctions), "groups": len(reading.groups), "kinds": rows,
            "words": t("techdoc.junctions", n=len(reading.junctions), k=len(reading.groups)), "lines": lines}


def _need_words(doc, need, lib):
    template = lib.templates.get(need.template)
    what = template.name(lang()) if template else t("techdoc.no_template")
    g = need.group
    return t("techdoc.need_row", kind=_kind_name(need.kind), what=what, n=g.count, storeys=_storeys(doc, g.storeys),
             scale=need.scale, variant=(" " + t("techdoc.variant", n=need.variant + 1)) if need.variant else "",
             off="" if need.accepted else " " + t("techdoc.taken_off"))


@command("doc.details.analyse", ("Analisar necessidades de pormenorização", "Analyse the details needed"), "details",
         read_only=True)
def _analyse(doc, p, context):
    """The details the project needs for the phase and the profile of its documentation: one for each construction
    found (junctions built alike are one typical detail), the critical ones first, each with the template of the
    library that documents it — or none, a detail to create —, its scale, and the junctions it stands for. A list to
    accept, change or take from: nothing is drawn and nothing changes."""
    lib = td.library()
    st = td.state(doc)
    reading = td.read(doc)
    found = td.needs(doc, reading, st, lib)
    lines = [_need_words(doc, n, lib) for n in found[:LINES_MOST]]
    missing = [n for n in found if not n.template]
    if missing:
        lines.append(t("techdoc.to_create", n=len(missing)))
    if lib.problems:
        lines.append(t("techdoc.library_problems", n=len(lib.problems)))
    lines.append(t("techdoc.state_note"))
    return {"needs": [{"key": n.key, "kind": n.kind, "template": n.template, "count": n.group.count,
                       "priority": n.priority, "scale": n.scale, "accepted": n.accepted,
                       "elements": list(n.group.elements)[:50]} for n in found],
            "phase": st["phase"], "profile": st["profile"],
            "words": t("techdoc.analysed", n=sum(1 for n in found if n.accepted),
                       phase=_name(rq.PHASE_NAMES[st["phase"]]), k=len(reading.junctions)),
            "lines": lines}


@command("doc.details.register", ("Gerar a lista de pormenores", "Make the list of details"), "details")
def _register(doc, p, context):
    """The details the analysis proposes kept as the project's register: each gets its number (DET-ARQ-001…), its
    places, its state («conceptual» in the early phases, «generated» after) — a number stays its detail's. One no
    longer in the model is kept «out of date» (an approved one is flagged for review); one taken off the list is
    archived. Nothing is drawn yet. One undo step; nothing new: none."""
    made, kept, stale, archived = td.register(doc, t("techdoc.cmd_register"))
    st = td.state(doc)
    lines = []
    lib = td.library()
    for key, entry in sorted(st["details"].items(), key=lambda kv: kv[1]["number"]):
        template = lib.templates.get(entry.get("template"))
        lines.append(t("techdoc.register_row", number=entry["number"],
                       what=template.name(lang()) if template else _kind_name(entry["kind"]),
                       n=entry.get("count", 0), state=t("techdoc.state." + entry["state"])))
    return {"made": made, "kept": kept, "stale": stale, "archived": archived,
            "words": t("techdoc.registered", made=len(made), kept=len(kept), stale=len(stale), archived=len(archived)),
            "lines": lines[:LINES_MOST]}


@command("doc.details.choose", ("Escolher pormenores da lista", "Choose details of the list"), "details",
         params={"elements": _GUIDS, "accepted": {"type": "boolean", "default": False}})
def _choose(doc, p, context):
    """The details whose junctions hold the elements given (the selection) taken off the proposed list (accepted
    false) or put back (true): the designer's choice, kept in the project and over what the analysis proposes. One
    undo step."""
    wanted = set(p.get("elements") or ())
    if not wanted:
        raise CommandError("precondition", t("techdoc.need_selection"))
    reading = td.read(doc)
    st = td.state(doc)
    hit = [g for g in reading.groups if wanted & set(g.elements)]
    if not hit:
        raise CommandError("precondition", t("techdoc.none_in_selection"))
    choices = dict(st["choices"])
    for g in hit:
        choices[g.signature] = {"accepted": bool(p["accepted"])}
    td.write_state(doc, dict(st, choices=choices), t("techdoc.cmd_choose"))
    return {"groups": len(hit), "accepted": bool(p["accepted"]),
            "words": t("techdoc.chosen_on" if p["accepted"] else "techdoc.chosen_off", n=len(hit)),
            "lines": [_kind_name(g.kind) for g in hit]}


@command("doc.details.index", ("Gerar índice de pormenores", "Index of details"), "details", read_only=True)
def _index(doc, p, context):
    """The register of details as a table: number, designation, kind, places, storeys, scale, state, the library's
    source, (0.707) the articles of the specification book that specify it — what goes on the index sheet. It
    changes nothing."""
    st = td.state(doc)
    lib = td.library()
    articles = td.articles_of_details(doc, lang())      # (0.707) the specification book's articles of each
    rows = []
    for key, entry in sorted(st["details"].items(), key=lambda kv: kv[1]["number"]):
        template = lib.templates.get(entry.get("template"))
        rows.append({"number": entry["number"], "name": template.name(lang()) if template else
                     _kind_name(entry["kind"]), "kind": entry["kind"], "count": entry.get("count", 0),
                     "storeys": _storeys(doc, entry.get("storeys") or ()), "scale": entry.get("scale", 10),
                     "state": entry["state"], "source": template.source if template else "",
                     "review": bool(entry.get("review")),
                     "articles": [{"number": n, "code": c, "name": name} for n, c, name in
                                  articles.get(entry["number"], ())]})
    lines = ["{number} — {name} — 1:{scale} — {storeys} — {state}".format(
        **dict(r, state=t("techdoc.state." + r["state"]))) + (" — " + t("techdoc.review") if r["review"] else "")
        for r in rows]
    return {"rows": rows, "words": t("techdoc.index", n=len(rows)) if rows else t("techdoc.index_none"),
            "lines": lines[:LINES_MOST]}


@command("doc.details.draw", ("Desenhar pormenores", "Draw the details"), "details",
         params={"paper": {"type": "string", "default": "A3"}, "template": {"type": "string", "default": "full"}})
def _draw(doc, p, context):
    """The details of the list drawn: each a detail view cut from the model at its place (the layers hatched and
    named «material — mm», their thicknesses in cm, what is to be specified or decided written under it, «generated,
    not approved»), laid on the sheets «Pormenores construtivos 01, 02…» as many on each as fit. A detail already
    drawn is brought up to date, one already on a sheet stays there. Out of date or archived details are not drawn.
    (0.704) The index of the details, a table on a sheet of its own before them, once. (0.709) The schedule of
    openings on a sheet of its own after them, once, each type with its details and articles.
    Only views and sheets change: one undo step; nothing to do: none."""
    from . import detail_drawings as dd
    st = td.state(doc)
    drawable = [e for e in st["details"].values() if e.get("state") in dd.STATES_DRAWN]
    if not drawable:
        return {"details": [], "updated": [], "sheets": [], "placed": 0, "skipped": [],
                "words": t("techdoc.drawn_none"), "lines": []}
    out = dd.make(doc, paper=p.get("paper") or "A3", template=p.get("template") or "full")
    names = {d.uid: (d.name, d.scale) for d in doc.details}
    lines = [t("techdoc.drawn_row", name=names[u][0], scale=names[u][1]) for u in out["details"] if u in names]
    if out["updated"]:
        lines.append(t("techdoc.drawn_updated", n=len(out["updated"])))
    if out["skipped"]:
        lines.append(t("techdoc.drawn_skipped", what=", ".join(out["skipped"])))
    if out.get("index"):
        lines.append(t("techdoc.drawn_index", name=out["index"]))
    if out.get("map"):                                  # (0.709) the schedule of openings, linked
        lines.append(t("techdoc.drawn_map", name=out["map"]))
    if out["details"] or out["updated"] or out["placed"] or out.get("index") or out.get("map"):
        words = t("techdoc.drawn", n=len(out["details"]),
                  k=len(out["sheets"]) + (1 if out.get("index") else 0) + (1 if out.get("map") else 0))
    else:
        words = t("techdoc.drawn_same")
    return dict(out, words=words, lines=lines[:LINES_MOST])


# ---------------------------------------------------------------- AutoSpecification

def _doc_name(key):
    return _name(dm.DOCUMENT_NAMES[key])


def _blocks_words(entry, composed):
    missing = composed.missing
    lines = []
    if composed.key == dm.CADERNO:                     # (0.706) one line for the book, not every field
        articles = [b for b in composed.blocks if b.kind == "subheading"]
        chapters = {b.section for b in articles}
        lines.append(t("techdoc.spec.articles", n=len(articles), c=len(chapters),
                       k=sum(1 for b in composed.blocks if b.kind == "table" and b.missing)))
    elif missing:
        lines.append(t("techdoc.missing_fields", what=", ".join(dm.FIELD_NAMES.get(m, m) for m in missing)))
    prompts = [b.section for b in composed.prompts]
    if prompts:
        lines.append(t("techdoc.prompts", n=len(prompts)))
    manual = sum(1 for b in composed.blocks if b.origin == "manual")
    if manual:
        lines.append(t("techdoc.manual_kept", n=manual))
    return lines


@command("doc.spec.generate", ("Gerar memória", "Make the report"), "specification",
         params={"document": _DOCS})
def _generate(doc, p, context):
    """The descriptive report (or the justification report) made from the model: each section composed from the
    library's clauses whose conditions hold on the project (a flat roof's, not a pitched one's; no lift chapter
    without a lift), its fields filled from the model and the project's data — those not known left marked «por
    definir» —, the storeys described from their rooms; the sections only the designer can write (aims,
    architectural argument, environmental strategy) left to him, never written in his name; his paragraphs kept,
    the locked ones never replaced. (0.706) The specification book: an article each work of the model (its walls'
    systems, roofs, structure, windows and doors, the finishes and false ceilings laid, the wet rooms), by chapter,
    with the library's fields — «por definir» where only a product, a maker or the designer can say —, where it is,
    the quantity measured in the model and how, the details of the list that draw it and the maps. A new version
    only when its text changes; an issued one stays as issued. One undo step; the same text: none."""
    key = p["document"]
    entry, composed, changed = td.generate(doc, key, t("techdoc.cmd_generate", what=_doc_name(key)), lang())
    book = key == dm.CADERNO
    n = sum(1 for b in composed.blocks if b.kind == ("subheading" if book else "paragraph"))
    words = t(("techdoc.generated_book" if book else "techdoc.generated") if changed else "techdoc.generated_same",
              what=_doc_name(key), version=entry["version"], n=n)
    return {"document": key, "version": entry["version"], "state": entry["state"], "changed_text": changed,
            "missing": composed.missing, "words": words, "lines": _blocks_words(entry, composed)}


@command("doc.spec.paragraph", ("Texto do projetista", "The designer's text"), "specification",
         params={"document": _DOCS, "section": {"type": "string", "maxLength": 40},
                 "text": {"type": "string", "maxLength": 4000}, "id": {"type": "string", "maxLength": 60},
                 "locked": {"type": "boolean"}, "remove": {"type": "boolean", "default": False}},
         required=("section",))
def _paragraph(doc, p, context):
    """A paragraph of the designer's in a section of a written document: added (text, no id), changed (its id),
    locked or unlocked, or removed. Given the id of a generated paragraph («c:<clause>») and locked, his text stands
    in its place through every regeneration. One undo step."""
    key = p["document"]
    sections = {s[0] for s in kn.MEMORIA_SECTIONS} | {s[0] for s in dm.JUSTIFICATION_SECTIONS} | \
        {s[0] for s in dm.CADERNO_SECTIONS}
    if p["section"] not in sections:
        raise CommandError("invalid_params", t("techdoc.bad_section", name=p["section"]))
    if not p.get("remove") and not p.get("id") and not (p.get("text") or "").strip():
        raise CommandError("invalid_params", t("techdoc.need_text"))
    found = td.set_paragraph(doc, key, p["section"], (p.get("text") or "").strip(), t("techdoc.cmd_paragraph"),
                             p.get("id") or "", p.get("locked"), bool(p.get("remove")))
    if found is None:
        raise CommandError("not_found", t("techdoc.no_paragraph", id=p.get("id")))
    return {"id": found.get("id"), "words": t("techdoc.paragraph_removed" if p.get("remove") else
                                              "techdoc.paragraph_kept", id=found.get("id")), "lines": []}


@command("doc.spec.check", ("Verificar consistência documental", "Check the documents' consistency"),
         "specification", read_only=True,
         params={"fail_on": {"type": "string", "enum": ["none", "warning"], "default": "none"}})
def _check(doc, p, context):
    """The written documents and the detail register against the model as it is: a document out of date (the model
    changed since it was made), a paragraph of the designer's that the model contradicts (a wall thickness no wall
    has, a system the model does not have), fields still to define, sections still to write, details out of date or
    approved and to be reviewed, details with no template. Nothing is corrected — each is said, with where. fail_on
    "warning": the command fails when there is a warning."""
    st = td.state(doc)
    reading = td.read(doc)
    lang_now = lang()
    facts = td.facts(doc, lang_now, reading)
    thick = td.wall_thicknesses_cm(reading)
    findings = []
    for key, entry in sorted(st["documents"].items()):
        current = entry.get("current")
        if not current:
            continue
        mine = dict(facts, **td.caderno_facts(doc, None, lang_now, reading)) if key == dm.CADERNO else \
            dict(facts, **td.memoria_facts(doc, None, lang_now, reading)) if key == td.MEMORIA else facts   # (0.710)
        for f in dm.audit(current, mine, thick):
            findings.append({"document": key, "code": f.code, "severity": f.severity, "text":
                             "{}: {}".format(_doc_name(key), f.text), "block": f.block})
    for key, entry in sorted(st["details"].items(), key=lambda kv: kv[1]["number"]):
        if entry["state"] == "desatualizado":
            findings.append({"document": "details", "code": "detail_stale", "severity": "warning",
                             "text": t("techdoc.detail_stale", number=entry["number"]), "block": key})
        if entry.get("review"):
            findings.append({"document": "details", "code": "detail_review", "severity": "warning",
                             "text": t("techdoc.detail_review", number=entry["number"]), "block": key})
        if not entry.get("template"):
            findings.append({"document": "details", "code": "detail_no_template", "severity": "info",
                             "text": t("techdoc.detail_no_template", number=entry["number"]), "block": key})
    if not st["documents"]:
        findings.append({"document": "", "code": "no_documents", "severity": "info",
                         "text": t("techdoc.no_documents"), "block": ""})
    warnings = sum(1 for f in findings if f["severity"] == "warning")
    if p["fail_on"] == "warning" and warnings:
        raise CommandError("check_failed", t("techdoc.check_failed", n=warnings))
    order = {"error": 0, "warning": 1, "info": 2}
    findings.sort(key=lambda f: order[f["severity"]])
    return {"findings": findings, "warnings": warnings, "infos": len(findings) - warnings,
            "words": t("techdoc.checked", w=warnings, i=len(findings) - warnings),
            "lines": [f["text"] for f in findings[:LINES_MOST]]}


@command("doc.spec.issue", ("Emitir documento", "Issue the document"), "specification", params={"document": _DOCS})
def _issue(doc, p, context):
    """The document as it is now issued: its text kept as it is and never changed afterwards — a later change of the
    model makes a new version (a revision), the issued one stays. One undo step."""
    key = p["document"]
    version = td.issue(doc, key, t("techdoc.cmd_issue"))
    if version is None:
        raise CommandError("precondition", t("techdoc.issue_first", what=_doc_name(key)))
    return {"document": key, "version": version, "words": t("techdoc.issued", what=_doc_name(key), version=version),
            "lines": []}


FORMATS = ("docx", "odt", "html", "pdf")


@command("doc.spec.export", ("Exportar documentos", "Export the documents"), "specification", read_only=True,
         external=True,
         params={"document": _DOCS, "formats": {"type": "array", "items": {"type": "string", "enum": list(FORMATS)},
                                                "default": ["docx", "odt", "pdf"]},
                 "folder": {"type": "string", "maxLength": 400}, "issued": {"type": "integer", "minimum": 0}})
def _export(doc, p, context):
    """The document written to files the designer edits and sends: Word (.docx) and OpenDocument (.odt) with the
    word processor's own heading styles, HTML, PDF. By default in the folder «Documentação técnica» beside the
    project file; `issued` a version issued: that one, as it was issued. Writes files only."""
    key = p["document"]
    entry = td.state(doc)["documents"].get(key) or {}
    data = entry.get("current")
    version = entry.get("version", 0)
    if p.get("issued"):
        found = next((i for i in entry.get("issued") or () if i["version"] == p["issued"]), None)
        if found is None:
            raise CommandError("not_found", t("techdoc.no_issue", version=p["issued"]))
        data, version = found["document"], found["version"]
    if not data:
        raise CommandError("precondition", t("techdoc.issue_first", what=_doc_name(key)))
    folder = p.get("folder") or (os.path.join(os.path.dirname(doc.path), t("techdoc.folder")) if doc.path else "")
    if not folder:
        raise CommandError("precondition", t("techdoc.save_first"))
    os.makedirs(folder, exist_ok=True)
    project = (getattr(doc, "title_block", None) or {}).get("project") or ""
    stem = os.path.join(folder, "{} v{}".format(_doc_name(key), version))
    written = []
    for fmt in p["formats"]:
        target = "{}.{}".format(stem, fmt)
        if fmt == "docx":
            writers.write_docx(target, data, project)
        elif fmt == "odt":
            writers.write_odt(target, data, project)
        elif fmt == "html":
            with open(target, "w", encoding="utf-8") as f:
                f.write(dm.html(data, project, str(version)))
        elif fmt == "pdf":
            from ..ui import report_pdf
            report_pdf.html_to_pdf(dm.html(data, project, str(version), marks=False), target)
        written.append(target)
    return {"files": written, "folder": folder, "words": t("techdoc.exported", n=len(written), folder=folder),
            "lines": [os.path.basename(w) for w in written]}
