"""(0.632) Fire safety: the model's data for the safety sheet (chapter D, step 5, of docs/PLANO-RECURSOS-EM-FALTA.md).
In a small building (the 1st risk category) what is handed in is the «ficha de segurança», and the architect fills
it. This gathers, in one document, what the model already knows for it:

- the use-type and the risk category, with why (the height, the storeys below the reference plane);
- the fire resistance asked of the structure and what each element declares (the Verifier's SCIE rules);
- the ways out: for each storey its ways out and stairs, for each room the distance to its way out (and the most
  allowed, where the rules checked ask one).

It is NOT the official form (the ANEPC's model is to be agreed with the owner): it is the data to copy into it, with
what is still missing said at the end. Nothing of its own is worked out: verify/check.py (the category, the
findings), model/escape_routes.py (the ways out). An HTML page (the structural reports' style)."""

import html

from ..i18n import decimal_sep, t

RESISTANCE = "resistencia_fogo"     # the Verifier's measure of a declared fire resistance
SUBJECTS = ("column", "beam", "slab", "wall")


def _number(value, digits=2):
    return "{:.{}f}".format(float(value), digits).replace(".", decimal_sep())


def data(doc):
    """What the sheet says, as a dict: "use", "category" ("1"…"4" or ""), "height" (m, of the highest storey over the
    reference plane), "below" (storeys under it), "storeys"; "structure": [(kind, how many, how many declare enough,
    how many short, how many with none, the minutes asked)]; "routes": [(storey name, room name, metres or None,
    ways out, the most allowed or None, ok)]; "exits": {storey name: (doors out, stairs)}; "country"; (0.641)
    "equipment": [(storey name, what, how many, asked («≥ 2» or ""), status)]."""
    from ..verify import check, project, reader
    from . import escape_routes
    settings = project.settings(doc)
    use = settings.get("building_use", "habitacao")
    levels = {g: float(z) for g, _n, z in doc.storeys()}
    names = {g: n for g, n, _z in doc.storeys()}
    zs = list(levels.values())
    out = {"use": use, "category": check.risk_category(use, levels), "storeys": len(zs),
           "height": max([z for z in zs if z >= -1e-6] or [0.0]), "below": sum(1 for z in zs if z < -0.5),
           "country": settings.get("country") or "", "structure": [], "routes": [], "exits": {}}
    result = check.check(doc, settings)
    for kind in SUBJECTS:
        found = [f for f in result.findings if f.rule.measure == RESISTANCE and f.subject.kind == kind]
        if found:
            asked = next((f.limit for f in found if f.limit is not None), None)
            out["structure"].append((kind, len(found), sum(1 for f in found if f.status == "ok"),
                                     sum(1 for f in found if f.status == "fail"),
                                     sum(1 for f in found if f.status == "unknown"), asked))
    facts = reader.read(doc)
    routes = escape_routes.routes(doc)
    limits = escape_routes.limits(doc)
    order = sorted(routes.values(), key=lambda r: (levels.get(r.storey, 0.0), (facts.rooms[r.room].name or "")))
    for route in order:
        room = facts.rooms[route.room]
        most = limits.get(route.room)
        ok = route.length is not None and (most is None or route.length <= most + 1e-6)
        out["routes"].append((names.get(route.storey, ""), room.name or "", route.length, route.exits, most, ok))
        doors, stairs = out["exits"].setdefault(names.get(route.storey, ""), (set(), set()))
        for guid, kind in route.reach:                      # (every way out its rooms reach: not only the nearest)
            (doors if kind == "door" else stairs).add(guid)
    out["exits"] = {storey: (len(d), len(s)) for storey, (d, s) in out["exits"].items()}
    from . import fire_equipment                            # (0.641) the equipment: what is there, what is asked
    out["equipment"] = [(r["floor_name"], r["item"], r["count"], r["asked"], r["status"])
                        for r in fire_equipment.rows(doc)]
    return out


def report_html(doc, version=""):
    """The fire safety data as an HTML page; None while the model has neither elements to check nor rooms."""
    from .structure_report import _CSS
    found = data(doc)
    if not found["structure"] and not found["routes"]:
        return None
    esc = html.escape
    project = (getattr(doc, "title_block", None) or {}).get("project") or t("app.untitled")
    parts = ["<html><head><meta charset='utf-8'><style>{}</style></head><body>".format(_CSS),
             "<h1>{}</h1>".format(esc(t("fsheet.title"))),
             "<p>{}</p>".format(esc(t("fsheet.intro", project=project, version=version))),
             "<p><b>{}</b></p>".format(esc(t("fsheet.not_official")))]
    parts.append("<h2>{}</h2>".format(esc(t("fsheet.building"))))
    use = t("fsheet.use." + found["use"]) if found["use"] in ("habitacao", "comercio", "misto") else found["use"]
    rows = [(t("fsheet.row.use"), use),
            (t("fsheet.row.height"), _number(found["height"]) + " m"),
            (t("fsheet.row.storeys"), "{} ({})".format(found["storeys"], t("fsheet.below", n=found["below"]))),
            (t("fsheet.row.category"), t("fsheet.category", n=found["category"]) if found["category"]
             else t("fsheet.category_none"))]
    parts.append("<table>" + "".join("<tr><th>{}</th><td>{}</td></tr>".format(esc(a), esc(b)) for a, b in rows)
                 + "</table>")
    if found["category"]:
        parts.append("<p>{}</p>".format(esc(t("fsheet.category_why"))))
    if found["structure"]:
        parts.append("<h2>{}</h2>".format(esc(t("fsheet.structure"))))
        parts.append("<table><tr>" + "".join("<th>{}</th>".format(esc(t(k))) for k in (
            "fsheet.col.kind", "fsheet.col.count", "fsheet.col.asked", "fsheet.col.enough", "fsheet.col.short",
            "fsheet.col.none")) + "</tr>")
        for kind, count, ok, short, none, asked in found["structure"]:
            word = "{} {:.0f}".format("R" if kind in ("column", "beam") else "REI", asked) if asked else "—"
            parts.append("<tr><td>{}</td><td>{}</td><td>{}</td><td class='ok'>{}</td><td class='{}'>{}</td>"
                         "<td class='{}'>{}</td></tr>".format(
                             esc(t("fsheet.kind." + kind)), count, esc(word), ok, "falha" if short else "ok", short,
                             "falha" if none else "ok", none))
        parts.append("</table><p>{}</p>".format(esc(t("fsheet.structure_note"))))
    if found["routes"]:
        parts.append("<h2>{}</h2>".format(esc(t("fsheet.routes"))))
        for storey, (doors, stairs) in found["exits"].items():
            parts.append("<p>{}</p>".format(esc(t("fsheet.exits", storey=storey, doors=doors, stairs=stairs))))
        parts.append("<table><tr>" + "".join("<th>{}</th>".format(esc(t(k))) for k in (
            "fsheet.col.storey", "fsheet.col.room", "fsheet.col.distance", "fsheet.col.ways", "fsheet.col.most",
            "fsheet.col.check")) + "</tr>")
        for storey, room, length, ways, most, ok in found["routes"]:
            distance = _number(length, 1) + " m" if length is not None else t("fsheet.no_way")
            verdict = t("sound.ok") if ok and most is not None else t("sound.fail") if not ok else "—"
            parts.append("<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td class='{}'>{}</td></tr>".format(
                esc(storey), esc(room), esc(distance), ways, esc(_number(most, 0) + " m" if most is not None else "—"),
                "ok" if ok else "falha", esc(verdict)))
        parts.append("</table><p>{}</p>".format(esc(t("fsheet.routes_note"))))
    if found["equipment"]:                                  # (0.641)
        parts.append("<h2>{}</h2>".format(esc(t("fsheet.equipment"))))
        parts.append("<table><tr>" + "".join("<th>{}</th>".format(esc(t(k))) for k in (
            "sched.col.floor_name", "sched.col.item", "sched.col.count", "sched.col.asked", "fsheet.col.check"))
            + "</tr>")
        for storey, item, count, asked, status in found["equipment"]:
            parts.append("<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td class='{}'>{}</td></tr>".format(
                esc(storey), esc(item), count, esc(asked or "—"),
                "falha" if status == t("sound.fail") else "ok", esc(status or "—")))
        parts.append("</table><p>{}</p>".format(esc(t("fsheet.equipment_note"))))
    parts.append("<h2>{}</h2><p>{}</p>".format(esc(t("fsheet.missing")), esc(t("fsheet.missing_text"))))
    parts.append("</body></html>")
    return "".join(parts)
