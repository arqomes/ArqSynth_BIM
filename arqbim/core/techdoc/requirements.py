"""(0.701) DetailRequirementAnalyzer and DetailMatchingEngine (docs/ARQSYNTH_AUTODETAILS_AUTOSPEC.md §6): which
details a project needs, before any is drawn — from its junctions grouped (core/techdoc/junctions), the phase the
documentation is for (§4 of the request), the documentation profile (§5) and the designer's own choices (a detail
taken off the list, one added, one kept as he changed it).

A need is not a drawing: it is a proposal the designer accepts, removes or changes. What a phase asks for is a
preference of the program's, written here and to be confirmed with the owner (docs/VALORES-A-CONFIRMAR.md §20) —
never a legal requirement."""

from dataclasses import dataclass, field

from . import conditions as cond
from . import junctions as jn
from . import knowledge as kn

# the phases of the documentation (§4), with the highest criticality (junctions.KINDS) each asks details for —
# 0: none, only the principles (the walls' build-ups)
PHASES = (
    ("estudo_previo", "Estudo prévio", "Preliminary study", 0),
    ("anteprojeto", "Anteprojeto", "Outline design", 1),
    ("licenciamento", "Licenciamento", "Planning application", 1),
    ("execucao", "Projeto de execução", "Construction design", 3),
    ("fabrico", "Fabrico e montagem", "Fabrication and assembly", 3),
    ("manutencao", "Construção e manutenção", "Construction and maintenance", 3),
)
PHASE_NAMES = {k: (pt, en) for k, pt, en, _c in PHASES}
PHASE_DEPTH = {k: c for k, _pt, _en, c in PHASES}
DEFAULT_PHASE = "licenciamento"

# the documentation profiles (§5): (key, names, how the depth of a phase changes, what it adds)
PROFILES = (
    ("economica", "Documentação económica e objetiva", "Economical and to the point", -1, ()),
    ("convencional", "Documentação convencional", "Conventional", 0, ()),
    ("elevada", "Documentação de elevada qualidade técnica", "High technical quality", 0, ("axonometria",)),
    ("pouco_especializada", "Execução com mão-de-obra pouco especializada", "For less skilled labour", 0,
     ("sequencia", "ampliacao")),
    ("industrializada", "Construção industrializada", "Industrialised construction", 0, ("montagem",)),
    ("reabilitacao", "Reabilitação", "Refurbishment", 0, ("existente",)),
    ("concurso", "Concursos e contratação", "Tenders and contracting", 0, ()),
    ("personalizado", "Perfil personalizado", "Custom profile", 0, ()),
)
PROFILE_NAMES = {k: (pt, en) for k, pt, en, _d, _a in PROFILES}
PROFILE_DEPTH = {k: d for k, _pt, _en, d, _a in PROFILES}
PROFILE_ADDS = {k: a for k, _pt, _en, _d, a in PROFILES}
DEFAULT_PROFILE = "convencional"

# the states of a project's detail (§54)
STATES = ("conceptual", "gerado", "incompleto", "em_revisao", "revisto", "aprovado", "emitido", "desatualizado",
          "substituido", "arquivado")


@dataclass
class Need:
    """A detail the project needs: one group of junctions (or a designer's own), the library template that
    documents it (None: none in the library — a detail to create), and why."""
    key: str                    # the group's signature (stable while the construction stays the same)
    kind: str
    template: str = ""          # knowledge.TEMPLATES key, "" none
    group: object = None        # junctions.Group
    priority: int = 3           # its junctions' criticality
    reason: str = ""            # words for people
    scale: int = 10
    accepted: bool = True       # the designer's: False — taken off the list
    variant: int = 0
    added: bool = False         # added by hand (not found in the model)
    extras: tuple = ()          # what the profile adds to it (axonometry, sequence…)


def depth(phase, profile):
    """The highest criticality the details go down to (0: only the build-ups)."""
    base = PHASE_DEPTH.get(phase, PHASE_DEPTH[DEFAULT_PHASE])
    if base == 0:
        return 0
    return max(1, min(3, base + PROFILE_DEPTH.get(profile, 0)))


def match(group, library):
    """DetailMatchingEngine: the template of the library for a group of junctions — the first whose junction kinds
    take it and whose condition holds on its facts; "" none."""
    facts = dict(group.first.data, exposure=group.exposure, kind=group.kind)
    for t in library.templates.values():
        if group.kind in t.junctions and cond.holds(t.when, facts):
            return t.key
    return ""


def scale_of(template, phase):
    """The template's preferred scale, coarser in the early phases (never finer than its own list allows)."""
    if template is None:
        return 10
    scales = list(template.scales) or [10]
    if PHASE_DEPTH.get(phase, 1) <= 1:
        return max(scales)
    return scales[0]


def analyse(groups, library, phase=DEFAULT_PHASE, profile=DEFAULT_PROFILE, choices=None):
    """[Need] for these groups (junctions.group), in order of priority then kind. `choices` {need key: {"accepted":
    bool}} are the designer's and win over what is proposed."""
    limit = depth(phase, profile)
    adds = PROFILE_ADDS.get(profile, ())
    choices = choices or {}
    out = []
    for g in groups:
        crit = jn.KINDS[g.kind][1]
        if g.kind == "wall_type":
            wanted = True
            reason = "princípio construtivo — composição de cada tipo de parede"
        elif g.kind == "new_existing":
            wanted = limit >= 1 or "existente" in adds
            reason = "encontro entre elemento novo e existente"
        else:
            wanted = crit <= limit
            reason = "criticidade {} — a fase pede até {}".format(crit, limit) if wanted else ""
        if not wanted and g.kind not in ("wall_type",):
            chosen = choices.get(g.signature)
            if not (chosen and chosen.get("accepted")):
                continue
            reason = "acrescentado pelo projetista"
        template = match(g, library)
        t = library.templates.get(template)
        need = Need(g.signature, g.kind, template, g, crit, reason, scale_of(t, phase), True, g.variant,
                    extras=tuple(a for a in adds if a in ("axonometria", "sequencia", "ampliacao", "montagem")))
        chosen = choices.get(g.signature)
        if chosen is not None and "accepted" in chosen:
            need.accepted = bool(chosen["accepted"])
        out.append(need)
    order = list(jn.KINDS)
    out.sort(key=lambda n: (n.priority, order.index(n.kind), n.variant))
    return out


def project_kind(facts):
    """What kind of building the facts tell (for the words of the analysis): (key, words)."""
    words = []
    if facts.get("roof.flat"):
        words.append("cobertura plana")
    if facts.get("roof.pitched"):
        words.append("cobertura inclinada")
    if facts.get("building.basement"):
        words.append("piso enterrado")
    if facts.get("walls.industrial"):
        words.append("construção industrializada")
    return words
