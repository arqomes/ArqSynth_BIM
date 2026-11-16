"""(0.619) The structural solver checked against known answers (chapter I, step 1, of docs/PLANO-RECURSOS-EM-FALTA.md): the
cases of the textbooks — beams, a cantilever, a frame, a tie — worked out by the program's own solver (core/
space_frame.py, the one «Analisar» uses) and set beside their closed-form answers, each difference in %.

An engineer signs for numbers he can trust: this is the page he can attach («Relatório de validação»). It says what was
checked — the linear elastic solver of bars — and what was not (the loads taken from the model, the design to the
Eurocodes, the slabs as shells: for those, a comparison with another program).

    cases()          [{"name", "what", "rows": [(quantity, unit, expected, obtained, difference %)], "worst %"}]
    report_data(), report_html()   the page"""

import html

import numpy as np

from ..core import space_frame as sf
from ..i18n import decimal_sep, t

E = 30.0e6                      # kPa: a C25/30's, rounded
B, H = 0.25, 0.50               # m: the section of the beams
A = B * H
I = B * H ** 3 / 12.0           # about its strong axis (a beam's bending in its vertical plane)
IZ = H * B ** 3 / 12.0
G = E / 2.4
J = 1.0e-3
Q, L, P = 10.0, 6.0, 20.0       # kN/m, m, kN
TOLERANCE = 0.5                 # %: what a case may differ (the frame's: its columns' shortening is in the solver, not
#                                 in the formula)
FREE, FIXED = (False,) * 6, (True,) * 6


def _frame():
    return sf.SpaceFrame()


def _beam(frame, mid, n1, n2, area=A):
    frame.add_member(mid, n1, n2, E, G, area, I, IZ, J)


def _load(frame, mid, q=-Q):
    """The beam `mid` loaded all along, downwards (kN/m)."""
    frame.add_member_load("G", next(m for m in frame.members if m.id == mid), qz=q)


def _row(quantity, unit, expected, obtained):
    difference = abs(obtained - expected) / abs(expected) * 100.0 if abs(expected) > 1e-12 else abs(obtained) * 100.0
    return (quantity, unit, float(expected), float(obtained), float(difference))


def _moments(frame, results, mid, q=-Q):
    """(at its start, the largest in its span, at its end) of a beam's bending moments, kN·m (sagging positive)."""
    member = next(m for m in frame.members if m.id == mid)
    return sf.span_moment(results["G"]["forces"][mid], frame.local_qz(member, {"G": 1.0}), member.length)


def _simply_supported():
    f = _frame()
    a, b = f.add_node(0, 0, 0), f.add_node(L, 0, 0)
    _beam(f, "v", a, b)
    f.set_support(a, (True, True, True, True, False, False))
    f.set_support(b, (False, True, True, False, False, False))
    _load(f, "v")
    r = f.solve(("G",))
    _m1, mid, _m2 = _moments(f, r, "v")
    deflection = f.deflection_mid(r, {"G": 1.0}, f.members[0])
    return [_row(t("valid.q.m_span"), "kN·m", Q * L ** 2 / 8.0, mid),
            _row(t("valid.q.reaction"), "kN", Q * L / 2.0, r["G"]["reactions"][a][2]),
            _row(t("valid.q.deflection"), "mm", 5.0 * Q * L ** 4 / (384.0 * E * I) * 1000.0, deflection * 1000.0)]


def _cantilever():
    f = _frame()
    a, b = f.add_node(0, 0, 0), f.add_node(L, 0, 0)
    _beam(f, "v", a, b)
    f.set_support(a, FIXED)
    _load(f, "v")
    r = f.solve(("G",))
    m1, _mid, _m2 = _moments(f, r, "v")
    tip = -r["G"]["disp"][6 * b + 2]
    return [_row(t("valid.q.m_fixed"), "kN·m", -Q * L ** 2 / 2.0, m1),
            _row(t("valid.q.reaction"), "kN", Q * L, r["G"]["reactions"][a][2]),
            _row(t("valid.q.tip"), "mm", Q * L ** 4 / (8.0 * E * I) * 1000.0, tip * 1000.0)]


def _cantilever_point():
    f = _frame()
    a, b = f.add_node(0, 0, 0), f.add_node(L, 0, 0)
    _beam(f, "v", a, b)
    f.set_support(a, FIXED)
    f.add_nodal_load("G", b, fz=-P)
    r = f.solve(("G",))
    m1, _mid, _m2 = _moments(f, r, "v")
    tip = -r["G"]["disp"][6 * b + 2]
    return [_row(t("valid.q.m_fixed"), "kN·m", -P * L, m1),
            _row(t("valid.q.tip"), "mm", P * L ** 3 / (3.0 * E * I) * 1000.0, tip * 1000.0)]


def _fixed_fixed():
    f = _frame()
    a, b = f.add_node(0, 0, 0), f.add_node(L, 0, 0)
    _beam(f, "v", a, b)
    f.set_support(a, FIXED)
    f.set_support(b, FIXED)
    _load(f, "v")
    r = f.solve(("G",))
    m1, mid, _m2 = _moments(f, r, "v")
    deflection = f.deflection_mid(r, {"G": 1.0}, f.members[0])
    return [_row(t("valid.q.m_fixed"), "kN·m", -Q * L ** 2 / 12.0, m1),
            _row(t("valid.q.m_span"), "kN·m", Q * L ** 2 / 24.0, mid),
            _row(t("valid.q.deflection"), "mm", Q * L ** 4 / (384.0 * E * I) * 1000.0, deflection * 1000.0)]


def _propped():
    f = _frame()
    a, b = f.add_node(0, 0, 0), f.add_node(L, 0, 0)
    _beam(f, "v", a, b)
    f.set_support(a, FIXED)
    f.set_support(b, (False, True, True, False, False, False))
    _load(f, "v")
    r = f.solve(("G",))
    m1, mid, _m2 = _moments(f, r, "v")
    return [_row(t("valid.q.m_fixed"), "kN·m", -Q * L ** 2 / 8.0, m1),
            _row(t("valid.q.m_span"), "kN·m", 9.0 * Q * L ** 2 / 128.0, mid),
            _row(t("valid.q.reaction_prop"), "kN", 3.0 * Q * L / 8.0, r["G"]["reactions"][b][2])]


def _two_spans():
    f = _frame()
    a, b, c = f.add_node(0, 0, 0), f.add_node(L, 0, 0), f.add_node(2 * L, 0, 0)
    _beam(f, "v1", a, b)
    _beam(f, "v2", b, c)
    f.set_support(a, (True, True, True, True, False, False))
    f.set_support(b, (False, True, True, False, False, False))
    f.set_support(c, (False, True, True, False, False, False))
    for mid in ("v1", "v2"):
        _load(f, mid)
    r = f.solve(("G",))
    _m1, mid, m2 = _moments(f, r, "v1")
    return [_row(t("valid.q.m_support"), "kN·m", -Q * L ** 2 / 8.0, m2),
            _row(t("valid.q.m_span"), "kN·m", 9.0 * Q * L ** 2 / 128.0, mid),
            _row(t("valid.q.reaction_middle"), "kN", 1.25 * Q * L, r["G"]["reactions"][b][2]),
            _row(t("valid.q.reaction_end"), "kN", 0.375 * Q * L, r["G"]["reactions"][a][2])]


def _tie():
    f = _frame()
    a, b = f.add_node(0, 0, 0), f.add_node(L, 0, 0)
    _beam(f, "t", a, b)
    f.set_support(a, FIXED)
    f.set_support(b, (False, True, True, True, True, True))
    f.add_nodal_load("G", b, fx=P)
    r = f.solve(("G",))
    return [_row(t("valid.q.axial"), "kN", P, r["G"]["members"]["t"].n),
            _row(t("valid.q.stretch"), "mm", P * L / (E * A) * 1000.0, r["G"]["disp"][6 * b] * 1000.0)]


def _portal():
    """A portal frame, its feet built in, pushed sideways at its beam's level: with k = (Ib / L) / (Ic / h), each foot's
    moment H h (3 k + 1) / (2 (6 k + 1)), each knee's H h 3 k / (2 (6 k + 1)) — its members taken not to shorten (their
    area made very large here, as the formula has it)."""
    h, span, push = 3.0, 6.0, 30.0
    f = _frame()
    a, b, c, d = f.add_node(0, 0, 0), f.add_node(0, 0, h), f.add_node(span, 0, h), f.add_node(span, 0, 0)
    stiff = A * 1.0e4
    f.add_member("p1", a, b, E, G, stiff, I, IZ, J, orientation=(1.0, 0.0, 0.0))
    _beam(f, "v", b, c, stiff)
    f.add_member("p2", d, c, E, G, stiff, I, IZ, J, orientation=(1.0, 0.0, 0.0))
    f.set_support(a, FIXED)
    f.set_support(d, FIXED)
    for node in (b, c):                                   # (kept in its plane)
        f.set_support(node, (False, True, False, True, False, True))
    f.add_nodal_load("G", b, fx=push)
    r = f.solve(("G",))
    k = (I / span) / (I / h)
    foot = push * h * (3.0 * k + 1.0) / (2.0 * (6.0 * k + 1.0))
    knee = push * h * 3.0 * k / (2.0 * (6.0 * k + 1.0))
    ends = r["G"]["forces"]["p1"]
    return [_row(t("valid.q.m_foot"), "kN·m", foot, max(abs(ends[4]), abs(ends[5]))),
            _row(t("valid.q.m_knee"), "kN·m", knee, max(abs(ends[10]), abs(ends[11]))),
            _row(t("valid.q.shear_column"), "kN", push / 2.0, max(abs(ends[1]), abs(ends[2])))]


PLATE_SIDE, PLATE_T, PLATE_NU, PLATE_Q, PLATE_MESH = 4.0, 0.20, 0.2, 10.0, 16
PLATE_TOLERANCE = 2.0           # %: a mesh of triangles comes near the answer as it gets finer, not on it


def _plate(n=PLATE_MESH):
    """A square slab resting on its four sides, loaded all over, as shells (the triangles of core/shell.py, the ones
    the slabs of a building are worked out with): Timoshenko's answers — the deflection at its middle 0,00406 q a⁴ / D,
    the moment there 0,0368 (1 + ν) q a² (0,0479 q a² for ν = 0,3). The moment is read in the triangles round the middle
    (their own middles a little off it: a little under)."""
    side, d = PLATE_SIDE, E * PLATE_T ** 3 / (12.0 * (1.0 - PLATE_NU ** 2))
    f = _frame()
    ids = [[f.add_node(side * i / n, side * j / n, 0.0) for j in range(n + 1)] for i in range(n + 1)]
    shells = []
    for i in range(n):
        for j in range(n):
            a, b, c, e = ids[i][j], ids[i + 1][j], ids[i + 1][j + 1], ids[i][j + 1]
            pair = ((a, b, c), (a, c, e)) if (i + j) % 2 == 0 else ((a, b, e), (b, c, e))   # (no side favoured)
            for k, nodes in enumerate(pair):
                s = f.add_shell("s{}_{}_{}".format(i, j, k), *nodes, E, PLATE_NU, PLATE_T)
                f.add_shell_load("G", s, qz=-PLATE_Q)
                shells.append(s)
    for i in range(n + 1):
        for j in range(n + 1):
            f.set_support(ids[i][j], (True, True, i in (0, n) or j in (0, n), False, False, False))
    r = f.solve(("G",))
    centre = ids[n // 2][n // 2]
    moment = float(np.mean([r["G"]["shells"][s.id][0] for s in shells if centre in s.nodes]))
    return [_row(t("valid.q.deflection_plate"), "mm", 0.00406 * PLATE_Q * side ** 4 / d * 1000.0,
                 -r["G"]["disp"][6 * centre + 2] * 1000.0),
            _row(t("valid.q.m_plate"), "kN·m/m", 0.036846 * (1.0 + PLATE_NU) * PLATE_Q * side ** 2, moment)]


# (key, the case, its tolerance %)
CASES = (("simply_supported", _simply_supported, TOLERANCE), ("cantilever", _cantilever, TOLERANCE),
         ("cantilever_point", _cantilever_point, TOLERANCE), ("fixed_fixed", _fixed_fixed, TOLERANCE),
         ("propped", _propped, TOLERANCE), ("two_spans", _two_spans, TOLERANCE), ("tie", _tie, TOLERANCE),
         ("portal", _portal, TOLERANCE), ("plate", _plate, PLATE_TOLERANCE))


def cases():
    """Every case worked out now: [{"key", "name", "what", "rows", "worst", "tolerance"}]."""
    out = []
    for key, run, tolerance in CASES:
        rows = run()
        out.append({"key": key, "name": t("valid.case." + key), "what": t("valid.what." + key), "rows": rows,
                    "worst": max(r[4] for r in rows), "tolerance": tolerance})
    return out


def passed(found=None):
    found = found if found is not None else cases()
    return all(c["worst"] <= c["tolerance"] for c in found)


def _number(value, digits=3):
    return "{:.{}f}".format(value, digits).replace(".", decimal_sep())


def report_html(version=""):
    """The validation report as an HTML page (the structural reports' style)."""
    from .structure_report import _CSS
    found = cases()
    parts = ["<html><head><meta charset='utf-8'><style>{}</style></head><body>".format(_CSS),
             "<h1>{}</h1>".format(html.escape(t("valid.title"))),
             "<p>{}</p>".format(html.escape(t("valid.intro", version=version, n=len(found),
                                              tol=_number(TOLERANCE, 1), plate=_number(PLATE_TOLERANCE, 0)))),
             "<p><b>{}</b></p>".format(html.escape(t("valid.verdict_ok" if passed(found) else "valid.verdict_fail"))),
             "<p>{}</p>".format(html.escape(t("valid.data", e=_number(E / 1.0e6, 0), b=_number(B, 2), h=_number(H, 2),
                                              q=_number(Q, 0), span=_number(L, 0), p=_number(P, 0))))]
    for case in found:
        parts.append("<h2>{}</h2><p>{}</p>".format(html.escape(case["name"]), html.escape(case["what"])))
        parts.append("<table><tr>" + "".join("<th>{}</th>".format(html.escape(t(k))) for k in (
            "valid.col.quantity", "valid.col.unit", "valid.col.expected", "valid.col.obtained", "valid.col.difference"))
            + "</tr>")
        for quantity, unit, expected, obtained, difference in case["rows"]:
            parts.append("<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td class='{}'>{} %</td></tr>".format(
                html.escape(quantity), html.escape(unit), _number(expected), _number(obtained),
                "ok" if difference <= case["tolerance"] else "falha", _number(difference, 3)))
        parts.append("</table>")
    parts.append("<h2>{}</h2><p>{}</p>".format(html.escape(t("valid.limits")), html.escape(t("valid.limits_text"))))
    parts.append("</body></html>")
    return "".join(parts)
