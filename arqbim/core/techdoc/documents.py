"""(0.701) AutoSpecification's written documents (docs/ARQSYNTH_AUTODETAILS_AUTOSPEC.md §7): DocumentTemplateEngine,
TechnicalClauseEngine, DynamicFieldEngine and the first checks of DocumentationAuditEngine.

A document is a list of blocks — headings, paragraphs, lists, tables — each saying where it comes from:

    "auto"     composed from a clause of the library whose condition holds on the project's facts
    "field"    (inside "auto") a dynamic field filled from the model
    "pending"  a field the project does not know («[por definir: …]») — the paragraph is kept, the gap shown
    "manual"   written by the designer; kept through every regeneration, and «locked» ones never replaced
    "prompt"   a section only the designer can write (aims, architectural argument, environmental strategy, final
               remarks): the program writes nothing in his name, only says the section is to be written

The descriptive report (memória descritiva) is the first document; the others of §32–§41 follow the same engine.
Nothing is ever invented: a clause whose facts are not there is not put in, a field not known is marked."""

import hashlib
import json
import re
from dataclasses import dataclass, field

from . import conditions as cond
from . import knowledge as kn

DOCUMENTS = (
    ("memoria_descritiva", "Memória descritiva", "Descriptive report"),
    ("memoria_justificativa", "Memória justificativa", "Justification report"),
)
DOCUMENT_NAMES = {k: (pt, en) for k, pt, en in DOCUMENTS}
LEVELS = ("resumida", "convencional", "detalhada")      # how the storeys are described (§33)
# the states of a document (§54)
STATES = ("gerado", "incompleto", "em_revisao", "revisto", "aprovado", "emitido", "desatualizado", "substituido",
          "arquivado")
FIELD_NAMES = {
    "projeto.nome": "nome do projeto", "projeto.cliente": "requerente", "projeto.local": "localização",
    "projeto.pais": "país", "projeto.fase": "fase do projeto", "edificio.uso": "uso do edifício",
    "terreno.area": "área do terreno", "lote.pdm": "plano municipal", "area.implantacao": "área de implantação",
    "area.construcao": "área bruta de construção", "rooms.count": "número de compartimentos",
    "rooms.area": "área útil", "building.storeys": "número de pisos", "walls.exterior": "paredes exteriores",
    "walls.interior": "paredes interiores", "windows.systems": "caixilharia", "doors.exterior": "portas exteriores"}


@dataclass
class Block:
    id: str
    kind: str                   # "heading" | "paragraph" | "list" | "table"
    text: str = ""
    origin: str = "auto"        # "auto" | "manual" | "prompt"
    section: str = ""
    missing: list = field(default_factory=list)     # fields not known in it
    locked: bool = False
    rows: list = field(default_factory=list)        # a table's [[cells]] (first: the header) / a list's items
    clause: str = ""            # the clause it came from

    def to_dict(self):
        out = {"id": self.id, "kind": self.kind, "text": self.text, "origin": self.origin, "section": self.section}
        if self.missing:
            out["missing"] = list(self.missing)
        if self.locked:
            out["locked"] = True
        if self.rows:
            out["rows"] = [list(r) if isinstance(r, (list, tuple)) else r for r in self.rows]
        if self.clause:
            out["clause"] = self.clause
        return out


@dataclass
class Document:
    key: str
    title: str
    blocks: list = field(default_factory=list)
    fingerprint: str = ""       # of the facts it was composed from: another one later — out of date

    @property
    def missing(self):
        return sorted({m for b in self.blocks for m in b.missing})

    @property
    def prompts(self):
        return [b for b in self.blocks if b.origin == "prompt"]

    def to_dict(self):
        return {"key": self.key, "title": self.title, "fingerprint": self.fingerprint,
                "blocks": [b.to_dict() for b in self.blocks]}


def fingerprint(facts):
    """What the documents were made from, short: they are out of date when the facts change."""
    plain = {k: v for k, v in facts.items() if not k.startswith("_")}
    text = json.dumps(plain, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def clauses_for(library, document, section, facts):
    """TechnicalClauseEngine: the clauses of a section that apply to these facts, in order — those whose condition
    holds and whose exclusion does not, and whose companions are in too. Two clauses of the same key are one."""
    chosen = [c for c in library.clauses.values()
              if c.document == document and c.section == section and cond.holds(c.when, facts)
              and not (c.unless and cond.holds(c.unless, facts))]
    keys = {c.key for c in chosen}
    chosen = [c for c in chosen if all(n in keys for n in c.needs)]
    return sorted(chosen, key=lambda c: (c.order, c.key))


def _storeys_blocks(facts, level, lang):
    """The storeys described from their rooms (§33): what each holds, with its area — only rooms the model has,
    by the use each was given or deduced; no relation between them is told that the model does not hold."""
    out = []
    for k, storey in enumerate(facts.get("_storeys") or ()):
        rooms = storey.get("rooms") or ()
        if not rooms:
            continue
        if level == "resumida":
            uses = list(dict.fromkeys(r["use_name"] for r in rooms if r.get("use_name")))
            text = "{}: {}.".format(storey["name"], cond.words(uses, lang)) if uses else \
                "{}: {} compartimento(s).".format(storey["name"], len(rooms))
            out.append(Block("pisos:{}".format(k), "paragraph", text, section="pisos"))
            continue
        area = sum(r.get("area") or 0.0 for r in rooms)
        out.append(Block("pisos:{}".format(k), "paragraph",
                         "{} (cota {} m) — {} compartimento(s), {} m² de área útil:".format(
                             storey["name"], cond.words(round(storey.get("level", 0.0), 2), lang), len(rooms),
                             cond.words(round(area, 2), lang)), section="pisos"))
        if level == "detalhada":
            rows = [["Compartimento", "Função", "Área (m²)"]]
            rows += [[r["name"] or "—", r.get("use_name") or "—", cond.words(round(r.get("area") or 0.0, 2), lang)]
                     for r in rooms]
            out.append(Block("pisos:{}:quadro".format(k), "table", section="pisos", rows=rows))
        else:
            items = ["{} ({} m²)".format(r["name"] or r.get("use_name") or "—",
                                         cond.words(round(r.get("area") or 0.0, 2), lang)) for r in rooms]
            out.append(Block("pisos:{}:lista".format(k), "list", section="pisos", rows=items))
    return out


def compose(key, facts, library, manual=None, level="convencional", lang="pt"):
    """DocumentTemplateEngine: the document `key` composed for these facts, with the designer's own paragraphs
    (`manual` {section: [{"id", "text", "locked"}]}) in their sections — after the generated ones, or in place of
    them when he locked a paragraph over a clause (its id is the clause's)."""
    manual = manual or {}
    title = DOCUMENT_NAMES.get(key, (key, key))[0 if lang == "pt" else 1]
    doc = Document(key, title, fingerprint=fingerprint(facts))
    sections = kn.MEMORIA_SECTIONS if key == "memoria_descritiva" else JUSTIFICATION_SECTIONS
    for number, (section, name_pt, name_en, designer) in enumerate(sections, 1):
        doc.blocks.append(Block("h:" + section, "heading", "{}. {}".format(number, name_pt if lang == "pt"
                                                                             else name_en), section=section))
        own = {m["id"]: m for m in manual.get(section) or () if m.get("text")}
        made = 0
        if key == "memoria_descritiva":
            for c in clauses_for(library, key, section, facts):
                mine = own.pop("c:" + c.key, None)
                if mine is not None and mine.get("locked"):
                    doc.blocks.append(Block("c:" + c.key, "paragraph", mine["text"], "manual", section, locked=True,
                                            clause=c.key))
                    made += 1
                    continue
                text, missing = cond.fill(c.text, facts, lang, FIELD_NAMES)
                doc.blocks.append(Block("c:" + c.key, "paragraph", text, "auto", section, missing, clause=c.key))
                made += 1
            if section == "pisos":
                found = _storeys_blocks(facts, level, lang)
                doc.blocks += found
                made += len(found)
        else:
            for item in _justification(section, facts, lang):
                doc.blocks.append(item)
                made += 1
        for m in own.values():
            doc.blocks.append(Block(m["id"], "paragraph", m["text"], "manual", section, locked=bool(m.get("locked"))))
            made += 1
        if designer and not any(b.origin == "manual" and b.section == section for b in doc.blocks):
            doc.blocks.append(Block("p:" + section, "paragraph",
                                    "[A escrever pelo projetista — o programa não escreve argumentos nem intenções "
                                    "em nome do autor.]" if lang == "pt" else
                                    "[To be written by the designer — the program writes no argument nor intention "
                                    "in the author's name.]", "prompt", section))
        elif not made:
            doc.blocks.append(Block("v:" + section, "paragraph", "[Sem informação no modelo para esta secção.]"
                                    if lang == "pt" else "[No information in the model for this section.]",
                                    "prompt", section))
    return doc


# the justification report (§32: «distinguish the objective description from the justification»): the sections
# are the designer's, the program only lays out what it has verified — the Verifier's results, never a claim
JUSTIFICATION_SECTIONS = (
    ("opcoes", "Justificação das opções arquitetónicas", "Architectural choices", True),
    ("urbanismo_j", "Cumprimento dos parâmetros urbanísticos", "Planning parameters", False),
    ("regras", "Regras verificadas no Verificador", "Rules checked by the Verifier", False),
    ("especialidades", "Articulação com os projetos de especialidade", "Engineering design", True),
)


def _justification(section, facts, lang):
    out = []
    if section == "urbanismo_j":
        rows = facts.get("_urban") or ()
        if rows:
            table = [["Parâmetro", "Valor"]] + [[name, value] for name, value in rows]
            out.append(Block("j:urbanismo", "table", section=section, rows=table))
    elif section == "regras":
        rows = facts.get("_rules") or ()
        if rows:
            table = [["Regra", "Resultado", "Fonte"]] + [list(r) for r in rows]
            out.append(Block("j:regras", "table", section=section, rows=table))
        elif facts.get("check.summary"):
            out.append(Block("j:regras", "paragraph", "Verificador: {}.".format(facts["check.summary"]),
                             section=section))
    return out


# ---------------------------------------------------------------- the audit of what is written (§49)

_THICK = re.compile(r"(\d+(?:[.,]\d+)?)\s*cm", re.IGNORECASE)
_WALL_WORDS = ("parede", "alvenaria", "bloco", "tijolo", "pano")
# words that say the project has something: (pattern, fact that must be true, what it is for people)
_CLAIMS = (
    (re.compile(r"cobertura\s+plana", re.I), "roof.flat", "cobertura plana"),
    (re.compile(r"cobertura\s+inclinada|telhado", re.I), "roof.pitched", "cobertura inclinada"),
    (re.compile(r"\belevador", re.I), "elevators.count", "elevador"),
    (re.compile(r"light\s*steel\s*frame|\bLSF\b", re.I), "walls.lsf", "Light Steel Frame"),
    (re.compile(r"wood\s*frame", re.I), "walls.wood_frame", "Wood Frame"),
    (re.compile(r"\bETICS\b", re.I), "walls.etics", "ETICS"),
)


@dataclass
class Finding:
    code: str                   # "thickness" | "claim" | "stale" | "missing" | "prompt" | "locked_changed"
    severity: str               # "error" | "warning" | "info"
    text: str
    block: str = ""
    section: str = ""


def audit(doc_dict, facts, wall_thicknesses_cm, issued_fingerprint=""):
    """DocumentationAuditEngine on one written document as it is kept (Document.to_dict()): what it says that the
    model contradicts — a wall thickness in a paragraph the designer wrote that no wall of the model has, a system
    named that the model does not have —, a document made from facts that changed since (out of date), fields still
    to be defined, sections still to be written. Nothing is corrected: each is said, with where it is."""
    out = []
    thick = sorted({round(t, 1) for t in wall_thicknesses_cm})
    for b in doc_dict.get("blocks") or ():
        if b.get("kind") != "paragraph":
            continue
        text = b.get("text") or ""
        where = b.get("id", "")
        if b.get("origin") == "manual":
            for sentence in re.split(r"(?<=[.;])\s+", text):
                low = sentence.lower()
                if not any(w in low for w in _WALL_WORDS):
                    continue
                for m in _THICK.finditer(sentence):
                    value = float(m.group(1).replace(",", "."))
                    if thick and not any(abs(value - t) <= 0.5 for t in thick):
                        out.append(Finding("thickness", "warning",
                                           "«{}» diz {} cm, mas as paredes do modelo têm {} cm.".format(
                                               sentence.strip()[:120], m.group(1),
                                               cond.words([cond.words(t) for t in thick])), where, b.get("section")))
            for pattern, fact, name in _CLAIMS:
                if pattern.search(text) and not facts.get(fact):
                    out.append(Finding("claim", "warning", "O texto refere {}, que o modelo não tem: «{}».".format(
                        name, text.strip()[:120]), where, b.get("section")))
        for m in b.get("missing") or ():
            out.append(Finding("missing", "info", "Campo por definir: {}.".format(FIELD_NAMES.get(m, m)), where,
                               b.get("section")))
        if b.get("origin") == "prompt":
            out.append(Finding("prompt", "info", "Secção por escrever pelo projetista.", where, b.get("section")))
    if doc_dict.get("fingerprint") and doc_dict["fingerprint"] != fingerprint(facts):
        out.append(Finding("stale", "warning", "O modelo mudou desde que o documento foi gerado: está "
                                               "desatualizado."))
    return out


# ---------------------------------------------------------------- writing it out

_CSS = ("body{font-family:Arial,Helvetica,sans-serif;font-size:10.5pt;color:#111}"
        "h1{font-size:16pt;margin:0 0 6pt}h2{font-size:12pt;margin:14pt 0 4pt}"
        "p{margin:3pt 0}table{border-collapse:collapse;margin:4pt 0}"
        "td,th{border:1px solid #888;padding:2pt 5pt;font-size:9.5pt}th{background:#eee}"
        ".manual{color:#0b3d91}.prompt{color:#a33;font-style:italic}.pending{background:#fff1c2}"
        ".foot{color:#666;font-size:8.5pt;margin-top:14pt}")


def _esc(text):
    return (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _marked(text):
    """A paragraph's text with its gaps marked (to see them in the page)."""
    out = _esc(text)
    return re.sub(r"\[(por definir|to be defined): ([^\]]*)\]", r'<span class="pending">[\1: \2]</span>', out)


def html(doc_dict, project="", version="", marks=True):
    """The document as an HTML page (also what is printed to PDF and written to ODT). With `marks`, what the
    designer wrote is shown in blue, the gaps highlighted and the sections to write in red; without, plain."""
    parts = ["<html><head><meta charset='utf-8'><style>{}</style></head><body>".format(_CSS),
             "<h1>{}</h1>".format(_esc(doc_dict.get("title", "")))]
    if project:
        parts.append("<p><b>{}</b></p>".format(_esc(project)))
    for b in doc_dict.get("blocks") or ():
        kind = b.get("kind")
        if kind == "heading":
            parts.append("<h2>{}</h2>".format(_esc(b.get("text"))))
        elif kind == "paragraph":
            cls = b.get("origin") if marks and b.get("origin") in ("manual", "prompt") else ""
            parts.append("<p{}>{}</p>".format(" class='{}'".format(cls) if cls else "",
                                              _marked(b.get("text")) if marks else _esc(b.get("text"))))
        elif kind == "list":
            parts.append("<ul>" + "".join("<li>{}</li>".format(_esc(i)) for i in b.get("rows") or ()) + "</ul>")
        elif kind == "table":
            rows = b.get("rows") or ()
            if rows:
                parts.append("<table><tr>" + "".join("<th>{}</th>".format(_esc(c)) for c in rows[0]) + "</tr>"
                             + "".join("<tr>" + "".join("<td>{}</td>".format(_esc(c)) for c in r) + "</tr>"
                                       for r in rows[1:]) + "</table>")
    foot = "Gerado pelo ArqSynth BIM a partir do modelo{}. Texto genérico de origem por rever pelo projetista; " \
           "os campos «por definir» e as secções a vermelho são do autor.".format(
               " — versão " + _esc(version) if version else "")
    parts.append("<p class='foot'>{}</p></body></html>".format(foot))
    return "".join(parts)


def plain(doc_dict):
    """The document as plain text (Markdown-like): for the editor's preview and for comparing versions."""
    lines = ["# " + doc_dict.get("title", ""), ""]
    for b in doc_dict.get("blocks") or ():
        if b.get("kind") == "heading":
            lines += ["", "## " + b.get("text", "")]
        elif b.get("kind") == "paragraph":
            lines.append(b.get("text", ""))
        elif b.get("kind") == "list":
            lines += ["- " + i for i in b.get("rows") or ()]
        elif b.get("kind") == "table":
            lines += [" | ".join(r) for r in b.get("rows") or ()]
    return "\n".join(lines).strip() + "\n"


def compare(old, new):
    """What changed between two versions of a document (§55): (added, removed, changed) paragraphs by id."""
    a = {b["id"]: b.get("text", "") for b in old.get("blocks") or () if b.get("kind") == "paragraph"}
    b = {x["id"]: x.get("text", "") for x in new.get("blocks") or () if x.get("kind") == "paragraph"}
    return (sorted(set(b) - set(a)), sorted(set(a) - set(b)), sorted(k for k in set(a) & set(b) if a[k] != b[k]))
