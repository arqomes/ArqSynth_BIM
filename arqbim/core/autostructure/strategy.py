"""(0.691) The structural strategy (docs/ARQSYNTH_AUTOSTRUCTURE.md §3): what the architect wants of the structure
(the intent) and where it is built (the context), turned into the generator's parameters.

The figures here are the program's starting values — spans a concrete frame of ordinary sections is usually laid
out with —, to be changed by the architect or the engineer: none is a regulation's, none replaces the structural
design (docs/VALORES-A-CONFIRMAR.md §19). The context never changes a safety factor: where the control of quality
is limited it asks for a simpler, more regular layout and says which tests and data are missing."""

from dataclasses import dataclass, replace

SPAN_LEAST, SPAN_MOST = 2.0, 12.0           # m: what a span may be set to


@dataclass(frozen=True)
class Intent:
    key: str
    names: tuple
    span: float                 # m: the most between two columns along a support line
    free: float                 # how much a column standing free in a room counts against a place (0: nothing)
    notes: tuple = ()           # what is said with it (codes)


@dataclass(frozen=True)
class Context:
    key: str
    names: tuple
    cap: float = None           # m: the span this context is kept under (None: the intent's)
    needs: tuple = ()           # the data and tests said missing before anything is called verified (codes)


INTENTS = {i.key: i for i in (
    Intent("robustez", ("Robustez e facilidade de execução", "Robustness and ease of building"), 4.0, 1.0),
    Intent("custo", ("Menor custo global", "Lowest overall cost"), 4.5, 0.8, ("cost_later",)),
    Intent("equilibrio", ("Melhor relação custo-benefício", "Best value"), 5.0, 0.8),
    Intent("grandes_vaos", ("Grandes vãos", "Long spans"), 7.0, 1.5, ("long_spans",)),
    Intent("desempenho", ("Elevado desempenho estrutural", "High structural performance"), 4.5, 1.0),
    Intent("flexibilidade", ("Flexibilidade arquitectónica", "Architectural flexibility"), 6.0, 1.5,
           ("long_spans",)),
    Intent("sustentabilidade", ("Sustentabilidade", "Sustainability"), 5.0, 0.8, ("carbon_later",)),
)}
DEFAULT_INTENT = "equilibrio"

CONTEXTS = {c.key: c for c in (
    Context("limitado", ("Materiais com rastreabilidade ou controlo limitado",
                         "Materials with limited traceability or control"), 4.0,
            ("concrete_tests", "steel_certificate", "supervision", "curing")),
    Context("convencional", ("Construção convencional", "Conventional construction"), 5.5, ("concrete_tests",)),
    Context("fiscalizado", ("Construção com fiscalização rigorosa", "Construction under strict supervision")),
    Context("industrializado", ("Construção industrializada", "Industrialised construction")),
)}
DEFAULT_CONTEXT = "convencional"

COLUMN, BEAM = "pilar_20x50", "viga_20x50"  # the sections a layout starts with (catalogue keys): not a design
SLAB = "laje_15"                            # (0.693) …and the slab's type: its thickness is the type's, not a design
SLABS = ("all", "floors", "none")           # (0.693) which slabs are made: the roof's too, the floors' only, none


@dataclass(frozen=True)
class Strategy:
    intent: str
    context: str
    span: float                 # m: the most between two columns along a support line, and across a bay of slab
    free: float
    column: str = COLUMN
    beam: str = BEAM
    notes: tuple = ()           # codes: what is said with the result
    needs: tuple = ()

    @property
    def least(self):
        """m: two columns on a line are not chosen nearer than this (unless both must be there)."""
        return max(1.0, 0.25 * self.span)


def strategy(intent=None, context=None, span=None, column=None, beam=None):
    """The strategy of an intent in a context; `span` (m) set by hand wins over both — said when it is over what the
    context is kept under."""
    i = INTENTS.get(intent or DEFAULT_INTENT) or INTENTS[DEFAULT_INTENT]
    c = CONTEXTS.get(context or DEFAULT_CONTEXT) or CONTEXTS[DEFAULT_CONTEXT]
    notes = list(i.notes)
    if span:
        value = min(max(float(span), SPAN_LEAST), SPAN_MOST)
        if c.cap is not None and value > c.cap + 1e-9:
            notes.append("over_context")
        notes.append("span_by_hand")
    else:
        value = i.span if c.cap is None else min(i.span, c.cap)
        if c.cap is not None and i.span > c.cap + 1e-9:
            notes.append("capped_by_context")
    return Strategy(i.key, c.key, round(value, 3), i.free, column or COLUMN, beam or BEAM,
                    tuple(dict.fromkeys(notes)), c.needs)


def with_sections(found, column=None, beam=None):
    return replace(found, column=column or found.column, beam=beam or found.beam)
