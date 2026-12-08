"""(0.661) The Concept in the document: Document.concept is only ever replaced by a whole new one, never changed in
place — each change is a ConceptChange (what it was, what it became), one step of the document's undo like any
other; what is generated from it (walls, doors…) is an IfcCommand that goes in the same step.

    def more(concept):
        concept.spaces[uid].target_area = 30.0
    concept_doc.change(doc, "Área pretendida", more)
"""

from ..core.concept import data
from .document import CONCEPT_CHANGED, Command


class ConceptChange(Command):
    """The Concept replaced by another, as one undo step — with `ifc_command` (an IfcCommand not done yet), what is
    made in the model from it in the same step. `after` may be a function: called once, after the IFC part was
    done, with its result — the Concept that keeps what was made (the new elements' GlobalIds are only known
    then)."""

    def __init__(self, label, before, after, ifc_command=None):
        self.label = label
        self.before, self.after = before, after         # data.to_dict's (after: or fn(result) -> one)
        self.ifc_command = ifc_command

    @property
    def result(self):
        return self.ifc_command.result if self.ifc_command is not None else None

    def do(self, doc):
        if self.ifc_command is not None:
            self.ifc_command.do(doc)
        if callable(self.after):
            self.after = self.after(self.result)
        doc.concept = data.from_dict(self.after)
        doc._changed.add(CONCEPT_CHANGED)

    def undo(self, doc):
        doc.concept = data.from_dict(self.before)
        if self.ifc_command is not None:
            self.ifc_command.undo(doc)
        doc._changed.add(CONCEPT_CHANGED)


def draft(doc):
    """A copy of the document's Concept to work on (the document's own is never changed in place)."""
    return data.copy(doc.concept)


def apply(doc, label, concept, ifc_command=None):
    """`concept` (a draft changed) put in the document as one undo step; the command executed, or None when it is
    the same as the document's and nothing is made in the model."""
    before, after = data.to_dict(doc.concept), data.to_dict(concept)
    if before == after and ifc_command is None:
        return None
    return doc.execute(ConceptChange(label, before, after, ifc_command))


def change(doc, label, mutate):
    """mutate(draft) applied to a copy of the Concept, and that copy put in the document (one undo step). What
    mutate returns comes back; nothing is executed when it changed nothing."""
    concept = draft(doc)
    out = mutate(concept)
    apply(doc, label, concept)
    return out
