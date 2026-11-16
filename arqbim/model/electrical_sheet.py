"""(0.630) The electrical sheet (chapter G, step 4, of docs/PLANO-RECURSOS-EM-FALTA.md): the project's electrical
installation told in one document — for each board its circuits (use, points, power, current, breaker, cable, the
length of its conduits, the voltage drop, the check), the power installed and the power to contract; the quantities
(points of each kind, metres of conduit); and what the numbers are — the program's usual values, the engineer's to
confirm. An HTML page (the structural reports' style), made a PDF by the window.

Nothing of its own is worked out: the circuits' reports (ifc/circuits.circuit_report), the boards and the power to
contract (model/unifilar.py), the quantities (model/electrical_check.quantities)."""

import html

from ..i18n import decimal_sep, t


def _number(value, digits=1):
    return "{:.{}f}".format(float(value), digits).replace(".", decimal_sep())


def summary(doc):
    """{"boards": [(name, [circuit reports], power W, contracted kVA)], "circuits": how many, "failing": how many,
    "unrouted": how many (no conduits yet: no voltage drop), "power": W in all} — the sheet's numbers."""
    from . import unifilar
    out = {"boards": [], "circuits": 0, "failing": 0, "unrouted": 0, "power": 0.0}
    for _guid, name, circuits in unifilar.boards(doc):
        power = sum(r["power"] for r in circuits)
        out["boards"].append((name, circuits, power, unifilar.contracted(power)))
        out["circuits"] += len(circuits)
        out["failing"] += sum(1 for r in circuits if not r["ok"])
        out["unrouted"] += sum(1 for r in circuits if r["drop"] is None)
        out["power"] += power
    return out


def report_html(doc, version=""):
    """The electrical sheet as an HTML page; None when the project has no circuits."""
    from . import unifilar
    from .electrical_check import quantities
    from .structure_report import _CSS
    found = summary(doc)
    if not found["boards"]:
        return None
    esc = html.escape
    project = (getattr(doc, "title_block", None) or {}).get("project") or ""
    parts = ["<html><head><meta charset='utf-8'><style>{}</style></head><body>".format(_CSS),
             "<h1>{}</h1>".format(esc(t("esheet.title"))),
             "<p>{}</p>".format(esc(t("esheet.intro", project=project or t("app.untitled"), version=version)))]
    verdict = "esheet.verdict_ok" if not found["failing"] else "esheet.verdict_fail"
    parts.append("<p><b>{}</b></p>".format(esc(t(verdict, n=found["circuits"], bad=found["failing"]))))
    if found["unrouted"]:
        parts.append("<p>{}</p>".format(esc(t("esheet.unrouted", n=found["unrouted"]))))
    columns = ("esheet.col.circuit", "esheet.col.use", "esheet.col.points", "esheet.col.power", "esheet.col.current",
               "esheet.col.breaker", "esheet.col.section", "esheet.col.length", "esheet.col.drop", "esheet.col.check")
    for name, circuits, power, kva in found["boards"]:
        parts.append("<h2>{}</h2>".format(esc(name)))
        parts.append("<p>{}<br>{}</p>".format(
            esc(t("unifilar.installed", kw=_number(power / 1000.0, 2), a=_number(power / 230.0))),
            esc(t("unifilar.contract", kva=_number(kva, 2), f=_number(unifilar.SIMULTANEITY)))))
        parts.append("<table><tr>" + "".join("<th>{}</th>".format(esc(t(k))) for k in columns) + "</tr>")
        for r in circuits:
            check = t("circuit.ok") if r["ok"] else "; ".join(t("circuit.why." + w) for w in r["why"])
            drop = "—" if r["drop"] is None else "{} % (≤ {} %)".format(_number(r["drop"]), _number(r["drop_limit"], 0))
            cells = (r["name"], t("circuit." + r["kind"]), str(r["points"]), "{:.0f} W".format(r["power"]),
                     _number(r["current"], 2) + " A", "{:g} A".format(r["breaker"]).replace(".", decimal_sep()),
                     "{:g} mm²".format(r["section"]).replace(".", decimal_sep()),
                     _number(r["conduit"], 2) + " m" if r["conduit"] else "—", drop)
            parts.append("<tr>" + "".join("<td>{}</td>".format(esc(c)) for c in cells)
                         + "<td class='{}'>{}</td></tr>".format("ok" if r["ok"] else "falha", esc(check)))
        parts.append("</table>")
    rows = [(item, n, metres) for item, n, metres in quantities(doc) if n]
    if rows:
        parts.append("<h2>{}</h2>".format(esc(t("esheet.quantities"))))
        parts.append("<table><tr><th>{}</th><th>{}</th><th>{}</th></tr>".format(
            esc(t("sched.col.item")), esc(t("sched.col.count")), esc(t("sched.col.metres"))))
        for item, n, metres in rows:
            parts.append("<tr><td>{}</td><td>{}</td><td>{}</td></tr>".format(
                esc(str(item)), n, _number(metres, 2) + " m" if metres else "—"))
        parts.append("</table>")
    parts.append("<h2>{}</h2><p>{}</p>".format(esc(t("esheet.basis")), esc(t("esheet.basis_text"))))
    parts.append("</body></html>")
    return "".join(parts)
