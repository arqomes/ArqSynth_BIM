"""(0.676) The automatic dimensions placed again keep what was done to them by hand
(docs/ARQSYNTH_AUTOMATION_ROADMAP.md, step 2.2). Until 0.675 placing them again took every one away and made them
all anew: a row dragged farther out, a padlock, a prefix were lost, and running twice with nothing changed still
replaced them all.

Each piece the program makes is told how it was made (`Dimension.auto`, kept in the file): the row of its side or
room it belongs to, where its line was put, its type, its two ends in words and how many pieces its string had.
Placing again (`merge`), string by string — a string is a row of a side, or a room's width or depth:

- the program would make it the same: it is left as it is (nothing done: no undo step when all are so);
- it would make it differently (a window more on the wall, another scale, another type asked for): it is made
  again — on the line it was dragged to, if it was, and each piece whose two ends are still the same keeps its own
  words, padlock, witness lines' gaps, «IG» and type;
- its pieces are no longer those the program made (a witness line deleted or taken to another reference, a piece
  deleted): it is the architect's, left as it is — delete it and the program's comes back;
- no longer made at all (the row not asked for, the room gone): taken away.

What was done by hand and could not be kept is counted (`lost`), never dropped in silence. The dimensions of a
version before this one (no `auto`) are made again once, each piece with the same ends keeping its own."""

import numpy as np

from . import dimensions as dims_model

NEAR = 1e-3                     # m: a line this far from where the program put it was dragged


def _n(value):
    return "{:.3f}".format(round(float(value), 3) + 0.0)


def end_key(ref):
    """An end's reference in words — its element, the wall's line it is on (else how far across it), where along
    it (from the wall's nearer end, as the reference itself keeps it) —, "" for an end on nothing."""
    if ref is None:
        return ""
    local = np.asarray(ref[1], dtype=float)
    anchor = ref[2] if len(ref) > 2 else None
    kind = ref[3] if len(ref) > 3 and ref[3] else ""
    where = "{}{}".format(str(anchor[0])[:1], _n(anchor[1])) if anchor else _n(local[0])
    return "{}|{}|{}".format(ref[0], kind or _n(local[1]), where)


def ends_key(dim):
    return tuple(end_key(r) for r in dim.refs)


def _line_key(dim):
    """Where a piece's line is, as kept: [the element it goes with ("": none), x, y, z in its frame (else world)]."""
    if dim.at_ref is not None:
        return [str(dim.at_ref[0])] + [round(float(c), 4) for c in dim.at_ref[1]]
    return [""] + [round(float(c), 4) for c in dim.at]


def stamp(dims, row, style):
    """The pieces of a string just made, each told how it was made (Dimension.auto)."""
    for d in dims:
        d.auto = {"row": str(row), "at": _line_key(d), "style": style, "ends": list(ends_key(d)), "n": len(dims)}
    return dims


def _drift(doc, dim):
    """How far a piece's line is now from where the program put it, across its direction (m): dragged by hand."""
    made = (dim.auto or {}).get("at")
    if not made or dim.direction is None:
        return 0.0
    point = np.asarray(made[1:4], dtype=float)
    if made[0]:
        m, _length = dims_model._placed(doc, made[0])
        if m is None:
            return 0.0
        point = m[:3, :3] @ point + m[:3, 3]
    way = np.asarray(dim.direction, dtype=float)
    return float((dims_model.line_point(doc, dim) - point) @ np.array((-way[1], way[0], 0.0)))


def _own(dim):
    """What was done by hand to a piece, to keep: {field: value}."""
    out = {}
    if dim.lock is not None:
        out["lock"] = dim.lock
    if dim.note:
        out["note"] = dict(dim.note)
    if dims_model.gaps_of(dim) is not None:
        out["gaps"] = list(dim.gaps)
    if dim.eq:
        out["eq"] = True
    if dim.auto is not None and dim.style != dim.auto.get("style"):
        out["style"] = dim.style
    return out


def _recut(doc, pieces):
    """Whether a string's pieces are no longer those the program made — a witness line deleted or taken elsewhere, a
    piece deleted, a piece added (the string continued) — with every end still on an element that exists (a wall
    deleted is not the architect's edit). A string of an older version (none of its pieces told how it was made):
    no."""
    made = [d for d in pieces if d.auto is not None]
    if not made:
        return False
    if len(made) == len(pieces) == made[0].auto.get("n") \
            and all(list(ends_key(d)) == list(d.auto.get("ends") or ()) for d in pieces):
        return False
    return all(r is None or doc.get(r[0]) is not None for d in pieces for r in d.refs)


def _same(old, new):
    """Whether the program would make this piece as it made the old one: the same ends, line and type."""
    if old.auto is None or new.auto is None:
        return False
    if old.auto.get("one") and not new.auto.get("one"):     # (0.737: placed with a click for one room: now the program's)
        return False
    a, b = old.auto.get("at") or [], new.auto.get("at") or []
    return ends_key(old) == ends_key(new) and old.auto.get("style") == new.auto.get("style") \
        and len(a) == len(b) == 4 and a[0] == b[0] and max(abs(p - q) for p, q in zip(a[1:], b[1:])) <= NEAR


def _shift(doc, pieces, drift):
    """A string just made, its line taken `drift` across (where the one before it had been dragged to)."""
    for d in pieces:
        way = np.asarray(d.direction, dtype=float)
        at = np.asarray(d.at, dtype=float) + np.array((-way[1], way[0], 0.0)) * drift
        d.at = at
        if d.at_ref is not None:
            d.at_ref = dims_model.hang_line(doc, [(d.at_ref[0],)], at)


def _strings(dims):
    out = {}
    for d in dims:
        out.setdefault(d.chain or "@{}".format(id(d)), []).append(d)
    return list(out.values())


def _name(pieces, names=None):
    made = next((d.auto for d in pieces if d.auto), None)
    tag = pieces[0].tag
    return (names or {}).get(tag, tag), tuple(pieces[0].view), made.get("row") if made else None


_ACROSS = {"width": "depth", "depth": "width"}


def _parallel(a, b):
    u, v = np.asarray(a.direction, dtype=float)[:2], np.asarray(b.direction, dtype=float)[:2]
    return abs(float(u[0] * v[1] - u[1] * v[0])) < 0.05


def as_named(old, fresh, names=None):
    """(0.737) A room's width is the way of its longest side: a wall moved can make the other side the longest, and its
    two strings would change names — each taking what was done by hand to the other. The rows of `fresh` named as those
    already there that run the same way. Changes `fresh`."""
    there = {}
    for d in old:
        row = (d.auto or {}).get("row")
        if row in _ACROSS and d.direction is not None:
            there[((names or {}).get(d.tag, d.tag), tuple(d.view), row)] = d
    turned = set()
    for d in fresh:
        row = (d.auto or {}).get("row")
        if row not in _ACROSS or d.direction is None:
            continue
        mine, other = (there.get((d.tag, tuple(d.view), r)) for r in (row, _ACROSS[row]))
        if (mine is not None and not _parallel(mine, d)) or (mine is None and other is not None and _parallel(other, d)):
            turned.add((d.tag, tuple(d.view)))
    for d in fresh:
        if (d.tag, tuple(d.view)) in turned and (d.auto or {}).get("row") in _ACROSS:
            d.auto["row"] = _ACROSS[d.auto["row"]]
    return fresh


def merge(doc, old, fresh, names=None):
    """The automatic dimensions `old` (those in the plan) and `fresh` (those the program makes now) put together:
    (those to take away, those to add, {"same": strings left as they were, "by_hand": strings with something done by
    hand that was kept, "lost": things done by hand that could not be kept}). `fresh` is changed (what is carried to
    its pieces); nothing is done to the document. (0.737) names: {a tag of `old`: what it is called now} — a room whose
    walls moved is still that room (auto_dims.names_now)."""
    before = {}
    for pieces in _strings(old):
        before.setdefault(_name(pieces, names), []).append(pieces)
    loose = {}                                          # (an older version's, by their ends)
    for d in old:
        if d.auto is None:
            loose.setdefault((d.tag, ends_key(d)), d)
    keep, carried, lines_kept, add = set(), set(), set(), []     # (ids of old pieces: left; their own / line carried)
    told = {"same": 0, "by_hand": 0, "lost": 0}
    for pieces in _strings(fresh):
        found = before.get(_name(pieces)) or []
        mine = found.pop(0) if found else None
        if mine is None:                                # (none before it — or an older version's: their own carried)
            touched = False
            for f in pieces:
                o = loose.get((f.tag, ends_key(f)))
                if o is not None and _own(o):
                    _give(f, _own(o))
                    carried.add(id(o))
                    touched = True
            add += pieces
            told["by_hand"] += touched
            continue
        drift = next((x for x in (_drift(doc, d) for d in mine) if abs(x) > NEAR), 0.0)
        own = [_own(d) for d in mine]
        if _recut(doc, mine):                           # (the architect's: left)
            keep.update(id(d) for d in mine)
            told["by_hand"] += 1
            continue
        if len(mine) == len(pieces) and all(_same(o, f) for o, f in zip(mine, pieces)):
            keep.update(id(d) for d in mine)
            told["by_hand" if drift or any(own) else "same"] += 1
            continue
        by_ends = {ends_key(o): (o, w) for o, w in zip(mine, own)}      # (made again, with what was done to it)
        faces = _by_faces(mine, own, pieces) if any(own) else {}
        touched = bool(drift)
        for f in pieces:
            o, w = by_ends.get(ends_key(f)) or faces.get(id(f)) or (None, None)
            if w:
                _give(f, w)
                carried.add(id(o))
                touched = True
        if drift:
            _shift(doc, pieces, drift)
            lines_kept.update(id(d) for d in mine)
        add += pieces
        told["by_hand"] += touched
    remove = [d for d in old if id(d) not in keep]
    lost_lines = set()                                  # (a string dragged and gone: one thing lost, not one a piece)
    for d in remove:
        if _own(d) and id(d) not in carried:
            told["lost"] += 1
        if id(d) not in lines_kept and abs(_drift(doc, d)) > NEAR:
            lost_lines.add(d.chain or id(d))
    told["lost"] += len(lost_lines)
    return remove, add, told


def _faces(dim):
    """(0.737) What a piece of a room's width or depth goes between — each end's element and which of its lines —, or
    None (another row; an end on nothing)."""
    if (dim.auto or {}).get("row") not in _ACROSS or any(r is None for r in dim.refs):
        return None
    return tuple(end_key(r).rsplit("|", 1)[0] for r in dim.refs)


def _by_faces(mine, own, pieces):
    """(0.737) {id(a new piece): (the old one between the same two faces, what was done to it)} — for a room whose wall
    moved: its strings go through another point of it, so their ends are elsewhere along the same walls. Only where
    there is no doubt (one on each side); drawn the other way, its witness lines' gaps the other way too."""
    sides = []
    for dims in (mine, pieces):
        found = {}
        for k, d in enumerate(dims):
            key = _faces(d)
            if key is not None:
                found.setdefault(tuple(sorted(key)), []).append((k, key))
        sides.append({k: v[0] for k, v in found.items() if len(v) == 1})
    out = {}
    for key, (k, way) in sides[1].items():
        if key in sides[0]:
            j, was = sides[0][key]
            w = dict(own[j])
            if way != was and w.get("gaps"):
                w["gaps"] = (list(w["gaps"]) + [None, None])[:2][::-1]
            out[id(pieces[k])] = (mine[j], w)
    return out


def _give(dim, own):
    for field, value in own.items():
        setattr(dim, field, dict(value) if isinstance(value, dict) else list(value) if isinstance(value, list)
                else value)


RECORD = "dims"                 # (0.737) Document.automation's key: how each plan's automatic dimensions were asked


def asked_of(doc, storey, kind):
    """(0.737) How a plan's automatic dimensions of a kind ("exterior", "interior:size", "interior:walls") were asked
    the last time, with the strings made then — {…, "made": [[tag, row]…]} —, or None (never, or before 0.737)."""
    kept = (getattr(doc, "automation", None) or {}).get(RECORD)
    found = (kept.get(storey) or {}).get(kind) if isinstance(kept, dict) and isinstance(kept.get(storey), dict) else None
    return found if isinstance(found, dict) else None


def names_of(dims):
    """(0.737) The strings of some dimensions by name: sorted [[tag, row]…], each once."""
    return [list(n) for n in sorted({(str(d.tag), str((d.auto or {}).get("row") or "")) for d in dims})]


class PlaceAutomatic(dims_model.ReplaceDimensions):
    """(0.737) Automatic dimensions placed, and how they were asked kept with the project — what tells later whether
    they are still what the program would make (model/dims_now.py). One undo step."""

    def __init__(self, remove, add, label, storey, kind, asked):
        super().__init__(remove, add, label)
        self.key, self.asked, self._before = (storey, kind), dict(asked), None

    def do(self, doc):
        self._before = doc.automation
        storey, kind = self.key
        kept = dict(doc.automation.get(RECORD) or {})
        kept[storey] = dict(kept.get(storey) or {}, **{kind: self.asked})
        doc.automation = dict(doc.automation, **{RECORD: kept})
        super().do(doc)

    def undo(self, doc):
        doc.automation = self._before
        super().undo(doc)


def place(doc, old, fresh, label, names=None, asked=None):
    """`fresh` placed in the plan in place of `old`, what was done by hand kept (merge) — one undo step, none when
    there is nothing to do: (taken away, added, told). (0.737) names: as merge's. asked: (storey, kind, {how}) — how
    they were asked, kept with the project."""
    made = names_of(as_named(old, fresh, names))
    remove, add, told = merge(doc, old, fresh, names)
    if asked is not None:
        storey, kind, how = asked
        how = dict(how, made=made)
        if remove or add or asked_of(doc, storey, kind) != how:
            doc.execute(PlaceAutomatic(remove, add, label, storey, kind, how))
    elif remove or add:
        doc.execute(dims_model.ReplaceDimensions(remove, add, label))
    return remove, add, told


def auto_json(auto):
    """Dimension.auto for the file, or None."""
    if not isinstance(auto, dict) or not auto.get("row"):
        return None
    out = {"row": str(auto["row"]), "at": list(auto.get("at") or []), "style": auto.get("style"),
           "ends": [str(e) for e in (auto.get("ends") or [])][:2], "n": int(auto.get("n") or 0)}
    if auto.get("one"):                                 # (0.737) placed with a click, for one room or one side
        out["one"] = True
    return out


def auto_back(data, shift):
    """Dimension.auto read from the file (None: not there, or not as it should be); `shift` moves a line kept in
    world coordinates, as the dimension's own points."""
    if not isinstance(data, dict) or not data.get("row"):
        return None
    try:
        at = list(data.get("at") or [])
        if len(at) == 4:
            point = np.asarray([float(c) for c in at[1:]], dtype=float)
            if not at[0]:
                point = point + np.asarray(shift, dtype=float)
            at = [str(at[0])] + [round(float(c), 4) for c in point]
        else:
            at = []
        style = data.get("style")
        out = {"row": str(data["row"]), "at": at, "style": str(style) if style else None,
               "ends": [str(e) for e in (data.get("ends") or [])][:2], "n": int(data.get("n") or 0)}
        if data.get("one"):
            out["one"] = True
        return out
    except (TypeError, ValueError):
        return None
