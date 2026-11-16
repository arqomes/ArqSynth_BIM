"""(0.631) What is worked out from a whole document, kept until the document changes — the one way to do it.

A value is kept by the document ITSELF and its IFC, both held weakly, with the document's revision and whatever else
the value depends on (a language, a setting). Not by `id(doc)`: an address is used again by a new document, whose
revision may be the same — a new project then took what was worked out for one already closed (the water networks,
0.617, found by the battery in 0.631). And not by the document alone: «Novo» puts a new IFC in the same document,
its revision starting again.

    KEPT = Kept()
    found = KEPT.get(doc, extra)        # Kept.MISS when there is none for the document as it is now
    if found is Kept.MISS:
        found = KEPT.put(doc, work_it_out(), extra)"""

import weakref


class Kept:
    MISS = object()

    def __init__(self):
        self._kept = weakref.WeakKeyDictionary()

    def get(self, doc, extra=None):
        try:
            found = self._kept.get(doc)
        except TypeError:                               # (an object that cannot be weakly referred to: nothing kept)
            return Kept.MISS
        if found is None:
            return Kept.MISS
        ifc, revision, key, value = found
        same = ifc() is getattr(doc, "ifc", None) and revision == getattr(doc, "revision", 0) and key == extra
        return value if same else Kept.MISS

    def put(self, doc, value, extra=None):
        ifc = getattr(doc, "ifc", None)
        try:
            ref = weakref.ref(ifc) if ifc is not None else (lambda: None)
            self._kept[doc] = (ref, getattr(doc, "revision", 0), extra, value)
        except TypeError:
            pass
        return value

    def forget(self, doc):
        try:
            self._kept.pop(doc, None)
        except TypeError:
            pass
