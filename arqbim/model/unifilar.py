"""(0.629) The boards' single-line diagram, drawn by itself (chapter G, step 3, of docs/PLANO-RECURSOS-EM-FALTA.md):
for each board, its bar with a branch for each circuit — the circuit's breaker, its name, its use, its breaker's
rating, its cable's section, its points and its power under it — the general switch on the way in, and under all the
power installed and the power to contract. Made from the circuits as they are (ifc/circuits.circuit_report): nothing
is drawn by hand, and it is made again when a circuit changes.

An ordinary drawing (model.drawings.Drawing, metres), at 1:50 on a sheet, as the mapa de vãos. What the circuits do
not have is not drawn as if they had it: the residual-current devices are the engineer's to place (said in a note).
The simultaneity taken for the power to contract and the supply's steps are the program's usual values: to confirm
(docs/VALORES-A-CONFIRMAR.md)."""

import numpy as np

from ..i18n import decimal_sep, t
from .rebar_drawings import _poly, _room_for_texts, _text

SCALE = 50                      # its usual scale on a sheet (sheets.USUAL_SCALES): its texts' room counted so
TEXT = 2.5                      # mm: its texts
LINE = 0.18                     # m between two lines of text (at 1:50)
COLUMN = 1.25                   # m: the least room for a circuit's branch and its texts
BRANCH = 1.1                    # m: a branch, from the bar down to its texts
BAR_PEN, WIRE_PEN, SIGN_PEN = 0.5, 0.25, 0.25
# (to confirm) how much of the power installed is taken at once, and the supply's steps (kVA, single-phase 230 V)
SIMULTANEITY = 0.5
LEFT, BETWEEN = 2.1, 1.0        # m: the way in, left of a board's bar; between two boards side by side (0.732)
STEPS = (1.15, 2.3, 3.45, 4.6, 5.75, 6.9, 10.35, 13.8, 17.25, 20.7)


def _number(value, digits=1):
    text = "{:.{}f}".format(float(value), digits).replace(".", decimal_sep())
    return text[:-2] if digits == 1 and text.endswith(decimal_sep() + "0") else text


def contracted(power):
    """The supply's step (kVA) for this power installed (W): the first that takes SIMULTANEITY of it; the largest when
    none does."""
    wanted = float(power) * SIMULTANEITY / 1000.0
    return next((s for s in STEPS if s + 1e-9 >= wanted), STEPS[-1])


def boards(doc):
    """[(the board's GlobalId or "", its name, [circuit_report + "guid"])] — the circuits by their board, in name
    order; those of no board last. [] with no circuits (or while the IFC is read)."""
    try:
        reports = [dict(doc.ifc.circuit_report(g), guid=g) for g, _n in doc.ifc.circuits()]
    except Exception:                                   # noqa: BLE001 (the IFC still being read)
        return []
    by_board = {}
    for r in reports:
        by_board.setdefault(r["board"] or "", []).append(r)
    out = []
    for guid in sorted(by_board, key=lambda g: (g == "", getattr(doc.get(g), "name", "") or "")):
        obj = doc.get(guid) if guid else None
        name = (obj.name if obj is not None else "") or t("unifilar.no_board")
        out.append((guid, name, by_board[guid]))
    return out


def _breaker(ann, x, top, bottom):
    """A breaker's sign on the vertical wire at x from `top` down to `bottom`: the wire, open over a slanted blade
    with a small cross on it."""
    a, b = top - 0.25, top - 0.60                       # the gap the blade bridges
    ann.append(_poly([(x, top), (x, a)], WIRE_PEN))
    ann.append(_poly([(x, b), (x, bottom)], WIRE_PEN))
    ann.append(_poly([(x, b), (x - 0.16, a + 0.02)], SIGN_PEN))             # the blade, open to the left
    c = np.array((x, a))                                # the cross at the fixed contact
    for d in ((0.06, 0.06), (0.06, -0.06)):
        ann.append(_poly([c - d, c + np.asarray(d)], SIGN_PEN))


def _lines(report):
    """The texts under a circuit's branch."""
    out = [report["name"], t("circuit." + report["kind"]),
           t("unifilar.breaker", a=_number(report["breaker"])),
           t("unifilar.section", s=_number(report["section"])),
           t("unifilar.points", n=report["points"]),
           t("unifilar.power", w="{:.0f}".format(report["power"]))]
    if not report["ok"]:
        out.append("! " + "; ".join(t("circuit.why." + w) for w in report["why"]))
    return out


def _side_by_side(ann, parts):
    """(0.732) The boards — drawn one under the other, parts: [(its first annotation, its top, its bottom, its width)] — in as many
    columns as take them to the smallest sheet: one when they go on it as they are."""
    from ..core.mep.drawn import SHEETS
    mm = 1000.0 / SCALE
    wide = LEFT + max(w for _k, _top, _low, w in parts)

    def size(n):
        rows = -(-len(parts) // n)
        tall = max(parts[k][1] - parts[min(k + rows, len(parts)) - 1][2] for k in range(0, len(parts), rows))
        return (n * wide + (n - 1) * BETWEEN) * mm, tall * mm
    n = next((n for most, high in SHEETS for n in range(1, len(parts) + 1) if size(n)[0] <= most and size(n)[1] <= high), 1)
    rows = -(-len(parts) // n)
    ends = [first for first, *_rest in parts[1:]] + [len(ann)]
    for k, ((first, _top, _low, _w), last) in enumerate(zip(parts, ends)):
        if k < rows:
            continue
        way = np.array(((k // rows) * (wide + BETWEEN), parts[0][1] - parts[k // rows * rows][1]))
        ann[first:last] = [(kind, [(np.asarray(p, dtype=float) + way, closed) for p, closed in shapes], hatch, words, where + way, *rest)
                           for kind, shapes, hatch, words, where, *rest in ann[first:last]]


def unifilar(doc, title):
    """The boards' single-line diagram, or None when the project has no circuits."""
    found = boards(doc)
    if not found:
        return None
    from .drawings import Drawing
    drawing = Drawing(title)
    ann = []
    char = 0.55 * TEXT * SCALE / 1000.0                 # m: about a letter of its texts
    top, parts = 0.0, []
    for _guid, name, circuits in found:
        columns, first = [], len(ann)
        for r in circuits:
            lines = _lines(r)
            columns.append((lines, max(COLUMN, max(len(words) for words in lines) * char + 0.25)))
        width = sum(w for _l, w in columns)
        power = sum(r["power"] for r in circuits)
        heading = [name, t("unifilar.installed", kw=_number(power / 1000.0, 2), a=_number(power / 230.0)),
                   t("unifilar.contract", kva=_number(contracted(power), 2), f=_number(SIMULTANEITY))]
        for k, words in enumerate(heading):
            ann.append(_text((0.0, top - k * LINE), words))
        bar = top - len(heading) * LINE - 1.15
        # the way in: from the left, through the general switch, to the bar
        ann.append(_text((-2.1, bar + 0.75), t("unifilar.supply")))
        ann.append(_poly([(-2.1, bar + 0.62), (-1.35, bar + 0.62)], WIRE_PEN))
        ann.append(_poly([(-1.35, bar + 0.62), (-1.0, bar + 0.80)], SIGN_PEN))      # the general switch's blade
        ann.append(_poly([(-0.95, bar + 0.62), (-0.45, bar + 0.62), (-0.45, bar)], WIRE_PEN))
        ann.append(_text((-1.75, bar + 0.38), t("unifilar.general")))
        ann.append(_poly([(-0.6, bar), (width, bar)], BAR_PEN))                     # the bar
        x = 0.0
        longest = 0
        for (lines, w), _r in zip(columns, circuits):
            _breaker(ann, x + 0.2, bar, bar - BRANCH)
            for k, words in enumerate(lines):
                ann.append(_text((x + 0.05, bar - BRANCH - 0.28 - k * LINE), words))
            longest = max(longest, len(lines))
            x += w
        note = bar - BRANCH - 0.28 - longest * LINE - 0.15
        ann.append(_text((0.0, note), t("unifilar.note")))
        parts.append((first, top, note, max(width, *(len(words) * char for words in heading), len(t("unifilar.note")) * char)))
        top = note - 0.9
    _side_by_side(ann, parts)
    drawing.lines = np.zeros((0, 2, 2))
    drawing.annotations = ann
    _room_for_texts(drawing, SCALE)
    return drawing
