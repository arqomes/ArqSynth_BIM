"""(0.595) programas BIM profissionais padlock on a dimension (the owner, 2026-11-15: «como bloquear uma cota para impedir que o troço seja
alterado»): a piece locked keeps its length (Dimension.lock). Every change of the model is checked once it is done
(Document.execute): a locked piece whose length changed because the element at one of its ends moved (or was made
longer, or of another type) takes the element at its other end along — as far as it needs, along the dimension —; that
element may be at the end of another locked piece, which then takes the next one, and so on. When it cannot be done —
both ends on the same element, an end on no element, an element that would have to move twice, an element that cannot
be moved — the whole change is undone and refused (ValueError, its words for the status bar).

Undoing and redoing do not check: they give back states that were kept."""

import numpy as np

from . import dimensions as dims_model

class LockRefused(ValueError):
    """A change refused because a locked dimension could not keep its length (undone already)."""


TOL = 1e-4         # m: a locked length kept to a tenth of a millimetre
MOVED = 1e-6        # m: an end this far from where it was has moved
ROUNDS = 40         # elements moved along at most, in one change


def view_normal(doc, view):
    """The unit normal of a view's paper (3D): a plan's up; a section's or an elevation's way of looking; None."""
    if not view:
        return None
    if view[0] == "plan":
        return np.array((0.0, 0.0, 1.0))
    if view[0] == "section":
        found = next((s for s in getattr(doc, "sections", ()) if s.name == view[1]), None)
        if found is not None:
            n = np.asarray(found.normal, dtype=float)
            return n / max(float(np.linalg.norm(n)), 1e-12)
        return None
    if view[0] == "elevation":
        from .drawings import ELEVATION_LOOKS
        look = ELEVATION_LOOKS.get(view[1])
        return np.array(look, dtype=float) if look is not None else None
    return None


def along_of(doc, dim, a, b):
    """The unit direction a linear dimension measures along (3D), its ends being a, b: its own direction, else from a
    to b — on its view's paper —; None."""
    d = np.asarray(dim.direction, dtype=float) if dim.direction is not None else np.asarray(b, float) - np.asarray(a, float)
    n = view_normal(doc, dim.view)
    if n is not None:
        d = d - n * float(d @ n)
    norm = float(np.linalg.norm(d))
    return d / norm if norm > 1e-9 else None


def locked(doc):
    return [d for d in getattr(doc, "dimensions", ()) if d.lock is not None and d.vertex is None]


def snapshot(doc):
    """Where the locked pieces' ends are before a change: [(dim, a, b)], or None (none locked)."""
    found = locked(doc)
    if not found:
        return None
    out = []
    for d in found:
        a, b = dims_model.ends(doc, d)
        out.append((d, np.asarray(a, dtype=float).copy(), np.asarray(b, dtype=float).copy()))
    return out


def _fresh(doc):
    """The ends read again from the model as it is now (the memos are kept per revision)."""
    from .document import next_revision
    doc.revision = next_revision(getattr(doc, "revision", 0))   # (0.646: counted for the whole program)
    doc._dim_placed = None


def _broken(doc, before):
    """The first locked piece whose length is no longer its own: (dim, a, b, a before, b before, along), or None."""
    for d, a0, b0 in before:
        if d.lock is None or d not in doc.dimensions:
            continue
        a, b = dims_model.ends(doc, d)
        along = along_of(doc, d, a, b)
        if along is None:
            continue
        if abs(abs(float((b - a) @ along)) - float(d.lock)) > TOL:
            return d, np.asarray(a, float), np.asarray(b, float), a0, b0, along
    return None


def keep(doc, before):
    """The locked pieces' lengths kept after a change (their far elements moved along): (True, "") or (False, why)."""
    from ..i18n import t
    from .dim_edit import _move_element
    moved = set()                                       # (the elements moved along here: never twice)
    for _round in range(ROUNDS + 1):
        _fresh(doc)
        found = _broken(doc, before)
        if found is None:
            return True, ""
        d, a, b, a0, b0, along = found
        value = dims_model.text(d.lock)
        guids = [r[0] if r is not None else None for r in d.refs]
        if _round == ROUNDS:
            return False, t("err.dim_lock_loop", v=value)
        if guids[0] is not None and guids[0] == guids[1]:
            return False, t("err.dim_lock_same", v=value)
        shifted = [float(np.linalg.norm(a - a0)) > MOVED, float(np.linalg.norm(b - b0)) > MOVED]
        # the end that stayed is the one taken along (the other was moved by the change, or along already)
        free = [k for k in (1, 0) if guids[k] is not None and not shifted[k] and guids[k] not in moved]
        if not free:
            return False, t("err.dim_lock_fixed", v=value)
        k = free[0]
        sa, sb = float(a @ along), float(b @ along)
        sign = 1.0 if (float(b0 @ along) - float(a0 @ along)) >= 0 else -1.0
        if k == 1:
            step = (sa + sign * float(d.lock)) - sb
        else:
            step = (sb - sign * float(d.lock)) - sa
        try:
            ok = _move_element(doc, guids[k], along * step)
        except ValueError as exc:
            return False, t("err.dim_lock_cannot", v=value, e=str(exc))
        if not ok:
            return False, t("err.dim_lock_fixed", v=value)
        moved.add(guids[k])
    return False, ""
