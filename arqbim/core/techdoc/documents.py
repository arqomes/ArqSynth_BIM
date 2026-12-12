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
    ("caderno_encargos", "Caderno de encargos", "Specification book"),          # (0.706)
)
CADERNO = "caderno_encargos"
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


DETAILS_INTRO = ("Pormenores construtivos (ver as folhas dos pormenores):",       # (0.710)
                 "Construction details (see the details' sheets):")


def compose(key, facts, library, manual=None, level="convencional", lang="pt"):
    """DocumentTemplateEngine: the document `key` composed for these facts, with the designer's own paragraphs
    (`manual` {section: [{"id", "text", "locked"}]}) in their sections — after the generated ones, or in place of
    them when he locked a paragraph over a clause (its id is the clause's)."""
    manual = manual or {}
    title = DOCUMENT_NAMES.get(key, (key, key))[0 if lang == "pt" else 1]
    doc = Document(key, title, fingerprint=fingerprint(facts))
    sections = kn.MEMORIA_SECTIONS if key == "memoria_descritiva" else CADERNO_SECTIONS if key == CADERNO else \
        JUSTIFICATION_SECTIONS
    for number, (section, name_pt, name_en, designer) in enumerate(sections, 1):
        own = {m["id"]: m for m in manual.get(section) or () if m.get("text")}
        found = _articles_blocks(section, facts, lang) if key == CADERNO and section != "geral" else []
        if key == CADERNO and section != "geral" and not found and not own:
            continue                                    # a chapter with no work of the model: not in the book
        name = name_pt if lang == "pt" else name_en
        heading = "{}. {}".format(number, name) if key != CADERNO else \
            "{}. {}".format(section[3:], name) if section != "geral" else name
        doc.blocks.append(Block("h:" + section, "heading", heading, section=section))
        made = 0
        if key == CADERNO:
            if section == "geral":
                found = [Block("g:origem", "paragraph", CADERNO_ORIGIN[0 if lang == "pt" else 1], section=section)]
            doc.blocks += found
            made += len(found)
        elif key == "memoria_descritiva":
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
            mine = (facts.get("_details") or {}).get(section)
            if mine:                                    # (0.710) the details that draw what the section describes
                doc.blocks.append(Block("d:" + section, "paragraph", DETAILS_INTRO[0 if lang == "pt" else 1],
                                        section=section))
                doc.blocks.append(Block("d:{}:lista".format(section), "list", section=section, rows=list(mine)))
                made += 2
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


# ---------------------------------------------------------------- (0.706) the specification book (§34, §35)

# its sections: the general provisions (the designer's: the contract's conditions are not the program's to write),
# then the chapters 01–21 — only those with a work of the model, or a paragraph of the designer's
CADERNO_SECTIONS = (("geral", "Disposições gerais", "General provisions", True),) + tuple(
    ("cap" + code, pt, en, False) for code, pt, en in kn.CHAPTERS)
CADERNO_ORIGIN = (
    "Os artigos seguintes foram gerados a partir do modelo e da biblioteca construtiva genérica do programa, por "
    "rever pelo projetista. Cada artigo diz onde o trabalho está no modelo, a quantidade medida no modelo com o "
    "critério usado e os pormenores que o desenham; os campos que só um produto, um fabricante ou o projetista podem "
    "dar ficam «por definir». As quantidades não substituem o mapa de quantidades.",
    "The articles below were made from the model and the program's generic construction library, to be reviewed by "
    "the designer. Each says where the work is in the model, the quantity measured in the model with how, and the "
    "details that draw it; the fields only a product, a maker or the designer can give are «to be defined». The "
    "quantities do not stand for the bill of quantities.")
UNIT_NAMES = {"m2": "m²", "m": "m", "un": "un", "m3": "m³", "kg": "kg"}
# how a quantity was measured in the model (model/techdoc.caderno_facts)
MEASURES = {
    "walls": ("{q} m² — área das paredes (comprimento no eixo × altura), sem descontar os vãos",
              "{q} m² — walls' area (length on the axis × height), openings not deducted"),
    "roof_plan": ("{q} m² — área da cobertura em planta", "{q} m² — the roof's area in plan"),
    "count": ("{q} un — contados no modelo", "{q} no. — counted in the model"),
    "finish": ("{q} m² — área dos revestimentos colocados no modelo", "{q} m² — area of the finishes laid"),
    "wet_floor": ("{q} m² — área dos pavimentos dos compartimentos húmidos (as paredes não estão medidas)",
                  "{q} m² — floor area of the wet rooms (the walls are not measured)"),
    "railing_length": ("{q} m — comprimento das guardas no modelo, medido em planta pelo seu traçado",
                       "{q} m — the guards' length in the model, measured in plan along them"),
    "ramp_plan": ("{q} m² — área das rampas em planta (comprimento × largura)",
                  "{q} m² — the ramps' area in plan (length × width)"),
    # (0.711) what the model measures of the plaster, the concrete and the skirtings
    "plaster_walls": ("{q} m² — faces rebocadas das paredes (comprimento no eixo × altura, por face com reboco nas "
                      "camadas da parede), sem descontar os vãos",
                      "{q} m² — the walls' plastered faces (length on the axis × height, a face with plaster in the "
                      "wall's layers), openings not deducted"),
    "concrete_slabs": ("{q} m³ — lajes: área em planta pelo contorno × espessura do betão nas camadas, sem descontar "
                       "aberturas",
                       "{q} m³ — slabs: area in plan by their outline × the concrete's thickness in their layers, "
                       "openings not deducted"),
    "concrete_columns": ("{q} m³ — pilares: secção × altura", "{q} m³ — columns: section × height"),
    "concrete_walls": ("{q} m³ — paredes de betão: comprimento no eixo × altura × espessura do betão, sem descontar "
                       "os vãos",
                       "{q} m³ — concrete walls: length on the axis × height × the concrete's thickness, openings "
                       "not deducted"),
    "skirting_length": ("{q} m — comprimento dos rodapés colocados no modelo (área da face ÷ altura do rodapé)",
                        "{q} m — length of the skirtings laid in the model (face's area ÷ skirting's height)"),
}
ROWS = {"where": ("Localização no modelo", "Where in the model"),
        "products": ("Sistemas e acabamentos do modelo", "Systems and finishes of the model"),
        "unit": ("Unidade de medição", "Unit"), "quantity": ("Medição no modelo", "Measured in the model"),
        "details": ("Pormenores", "Details"), "maps": ("Mapas", "Schedules"),
        "field": ("Campo", "Field"), "spec": ("Especificação", "Specification")}


def _articles_blocks(section, facts, lang):
    """The articles of a chapter: each a sub-heading «06.01 Name — code» and a table of its fields — the library's
    text, «por definir» where it gives none (always so for what only a product, a maker or the designer can say) —
    with where it is in the model, its unit and quantity measured, its details and maps."""
    pt = lang == "pt"
    chapter = section[3:]
    out = []
    mine = [a for a in facts.get("_articles") or () if a.get("chapter") == chapter]
    for k, a in enumerate(mine, 1):
        number = "{}.{:02d}".format(chapter, k)
        out.append(Block("a:" + a["spec"], "subheading", "{} {} — {}".format(number, a["name"], a["code"]),
                         section=section, clause=a["spec"]))
        rows = [[ROWS["field"][0 if pt else 1], ROWS["spec"][0 if pt else 1]]]
        undefined = []
        for key, name in kn.SPEC_FIELDS:
            value = (a.get("values") or {}).get(key)
            if not value:
                undefined.append(name.lower())
                value = "[por definir]" if pt else "[to be defined]"
            rows.append([name, value])

        def row(what, value):
            rows.append([ROWS[what][0 if pt else 1], value])
        row("where", cond.words(a["where"], lang) if a.get("where") else "—")
        if a.get("products"):
            row("products", cond.words(a["products"], lang))
        row("unit", UNIT_NAMES.get(a.get("unit"), a.get("unit") or "—"))
        measured = [MEASURES[m][0 if pt else 1].format(q=cond.words(q, lang)) for m, q in a.get("quantities") or ()
                    if m in MEASURES]
        if a.get("unmeasured"):
            measured.append("{} elemento(s) sem medição lida".format(a["unmeasured"]) if pt else
                            "{} element(s) not measured".format(a["unmeasured"]))
        row("quantity", "; ".join(measured) if measured else ("[por medir]" if pt else "[to be measured]"))
        details = ["{} {}".format(n, name) for n, name in a.get("details") or ()]
        row("details", "; ".join(details) if details else
            ("Sem pormenor na lista de pormenores." if pt else "No detail on the list of details."))
        if a.get("maps"):
            row("maps", "; ".join(a["maps"]))
        missing = ["{} {}: {}".format(a["code"], a["name"], ", ".join(undefined))] if undefined else []
        out.append(Block("t:" + a["spec"], "table", section=section, rows=rows, missing=missing, clause=a["spec"]))
    return out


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
        if b.get("kind") not in ("paragraph", "table"):
            continue
        text = b.get("text") or ""
        where = b.get("id", "")
        if b.get("origin") == "manual" and b.get("kind") == "paragraph":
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
        "h1{font-size:16pt;margin:0 0 6pt}h2{font-size:12pt;margin:14pt 0 4pt}h3{font-size:10.5pt;margin:10pt 0 3pt}"
        "td:first-child{width:28%;vertical-align:top}"
        "p{margin:3pt 0}table{border-collapse:collapse;margin:4pt 0}"
        "td,th{border:1px solid #888;padding:2pt 5pt;font-size:9.5pt}th{background:#eee}"
        ".manual{color:#0b3d91}.prompt{color:#a33;font-style:italic}.pending{background:#fff1c2}"
        ".foot{color:#666;font-size:8.5pt;margin-top:14pt}")


def _esc(text):
    return (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _marked(text):
    """A paragraph's text with its gaps marked (to see them in the page)."""
    out = _esc(text)
    return re.sub(r"\[(por definir|to be defined|por medir|to be measured)(: [^\]]*)?\]",
                  r'<span class="pending">[\1\2]</span>', out)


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
        elif kind == "subheading":                      # (0.706) an article of the specification book
            parts.append("<h3>{}</h3>".format(_esc(b.get("text"))))
        elif kind == "paragraph":
            cls = b.get("origin") if marks and b.get("origin") in ("manual", "prompt") else ""
            parts.append("<p{}>{}</p>".format(" class='{}'".format(cls) if cls else "",
                                              _marked(b.get("text")) if marks else _esc(b.get("text"))))
        elif kind == "list":
            parts.append("<ul>" + "".join("<li>{}</li>".format(_esc(i)) for i in b.get("rows") or ()) + "</ul>")
        elif kind == "table":
            rows = b.get("rows") or ()
            if rows:
                cell = _marked if marks else _esc       # (0.706) the gaps of an article's table shown too
                parts.append("<table{}><tr>".format(" width='100%'" if b.get("clause") else "")
                             + "".join("<th>{}</th>".format(_esc(c)) for c in rows[0]) + "</tr>"
                             + "".join("<tr>" + "".join("<td>{}</td>".format(cell(str(c))) for c in r) + "</tr>"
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
        elif b.get("kind") == "subheading":
            lines += ["", "### " + b.get("text", "")]
        elif b.get("kind") == "paragraph":
            lines.append(b.get("text", ""))
        elif b.get("kind") == "list":
            lines += ["- " + i for i in b.get("rows") or ()]
        elif b.get("kind") == "table":
            lines += [" | ".join(r) for r in b.get("rows") or ()]
    return "\n".join(lines).strip() + "\n"


def compare(old, new):
    """What changed between two versions of a document (§55): (added, removed, changed) paragraphs and tables (an
    article of the specification book is one) by id."""
    def texts(d):
        return {x["id"]: x.get("text", "") if x.get("kind") == "paragraph" else
                json.dumps(x.get("rows") or [], ensure_ascii=False)
                for x in d.get("blocks") or () if x.get("kind") in ("paragraph", "table")}
    a, b = texts(old), texts(new)
    return (sorted(set(b) - set(a)), sorted(set(a) - set(b)), sorted(k for k in set(a) & set(b) if a[k] != b[k]))
