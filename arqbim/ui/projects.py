"""(0.646) The projects open in the window (docs/PLANO-PROJETOS-ABERTOS.md, step 2), as in professional BIM programs: one in front — the
window's document holds it, its views on screen —, the others waiting behind, each parked whole (Document.park: its
IFC, elements, views, sheets, undo and redo) with what the window showed of it (its view tabs and cameras, its
selection), to come back as it was left. Only the project in front is ever changed; the ones behind are read (their
standards transferred, their elements copied). Pure data (no Qt): the window does the showing."""

import itertools
import os


class ProjectSlot:
    """A project open: `doc` is its parked Document while it waits behind (None while it is the one in front);
    `window` what the window showed of it when it went behind ({"views", "selection", "current_3d"}); `number` tells
    the projects not saved yet apart («Sem título 2»)."""

    def __init__(self, number):
        self.doc = None
        self.window = {}
        self.number = number

    def path(self, front_doc=None):
        doc = front_doc if self.doc is None else self.doc
        return getattr(doc, "path", None) if doc is not None else None

    def modified(self, front_doc=None):
        doc = front_doc if self.doc is None else self.doc
        return bool(getattr(doc, "modified", False))


def same_file(a, b):
    """Two paths to the same file (case and separators as Windows takes them)."""
    if not a or not b:
        return False
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


class OpenProjects:
    """The projects open, in the order they were opened (the order of their tabs), and which is in front."""

    def __init__(self):
        self.slots = []
        self.front = None
        self._numbers = itertools.count(1)

    def __len__(self):
        return len(self.slots)

    def add(self):
        """A project opened or made: a new slot, in front (the one that was in front must be parked first)."""
        slot = ProjectSlot(next(self._numbers))
        self.slots.append(slot)
        self.front = slot
        return slot

    def remove(self, slot):
        """A project closed: its slot gone; the one to bring to the front after it (its left neighbour, else its right
        one), or None when none is left."""
        k = self.slots.index(slot)
        self.slots.remove(slot)
        if self.front is slot:
            self.front = None
        if not self.slots:
            self._numbers = itertools.count(1)          # (the next project «Sem título» again)
            return None
        return self.slots[max(0, k - 1)]

    def clear(self):
        self.slots, self.front = [], None
        self._numbers = itertools.count(1)

    def behind(self):
        return [s for s in self.slots if s is not self.front]

    def find(self, path, front_doc=None):
        """The slot of the project open from this file, or None."""
        return next((s for s in self.slots if same_file(s.path(front_doc), path)), None)

    def next_of(self, slot, step=1):
        """The project after (step 1) or before (−1) this one, round the list."""
        if not self.slots:
            return None
        k = self.slots.index(slot) if slot in self.slots else 0
        return self.slots[(k + step) % len(self.slots)]

    @staticmethod
    def untitled_number(slot):
        """The number shown after «Sem título» — none for the first project opened (as it always was)."""
        return slot.number if slot is not None and slot.number > 1 else None
