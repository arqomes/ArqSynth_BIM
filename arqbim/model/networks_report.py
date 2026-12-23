"""(0.642) The descriptive report of the water and drainage networks (chapter F of docs/PLANO-RECURSOS-EM-FALTA.md —
its «memória descritiva»): what the model already works out, told in one document for the licensing —

- the water supply: each stretch's flows, diameter and velocity; the pressure at each fixture (with the supply's
  pressure the project says);
- the hot water: the heaters and what is asked of them, the wait at each fixture;
- the waste water drainage: each stretch's discharges, diameter, slope and filling;
- the rainwater: each gutter, its roof, its flow, its downpipes (with the rainfall region);
- the quantities: the metres of pipe of each network and diameter, the fittings, the fixtures;
- what the numbers are — written from memory, the engineer's to confirm.

Nothing of its own is worked out: the tables are the Tables panel's (model/schedules.py: "water", "water_pressure",
"hot_water", "hot_wait", "drains", "rain"). An HTML page (the structural reports' style), made a PDF by the window."""

import html

from ..i18n import decimal_sep, lang, t

# section -> its tables (model/schedules.py's categories), in the order written
SECTIONS = (("water", ("water", "water_pressure")), ("hot", ("hot_water", "hot_wait")), ("drains", ("drains",)),
            ("rain", ("rain",)))
PIPE_SYSTEMS = ("cold", "hot", "sewage", "waste", "rain", "reuse", "gas")


def _number(value, digits=1):
    return "{:.{}f}".format(float(value), digits).replace(".", decimal_sep())


def _tables(doc):
    """{category: (headings, rows of texts, how many are not as they should be)} of the tables with lines."""
    from . import schedules
    fine = {"", "—", t("water.ok"), t("sound.ok")}
    out = {}
    for _section, categories in SECTIONS:
        for category in categories:
            found = schedules.table_of(doc, category, lambda c: t("sched.col." + c), decimal_sep())
            if found is None or not found[2]:
                continue
            _title, headings, rows, _totals = found
            at = headings.index(t("sched.col.status")) if t("sched.col.status") in headings else None
            bad = sum(1 for r in rows if at is not None and r[at] not in fine)
            out[category] = (headings, rows, bad)
    return out


def quantities(doc):
    """([(network's name, «Ø20», metres, pieces)] the pipes by network and diameter, the thinnest first; [(network's
    name, how many)] the fittings; [(what, how many)] the fixtures and appliances with water)."""
    from ..core.appliances import APPLIANCES
    from ..ifc.systems import SYSTEMS as names
    from .water_calc import _length, _outer
    ifc = doc.ifc
    language = 0 if lang() == "pt" else 1
    pipes, fittings, fixtures, kept = {}, {}, {}, {}
    for o in doc.objects.values():
        if not getattr(o, "is_bim", False):
            continue
        if o.ifc_class in ("IfcPipeSegment", "IfcPipeFitting"):
            system = ifc.system_of(o.id)
            if system not in PIPE_SYSTEMS or ifc.kind_of(o.id) == "pipe_piece":          # (0.739: a cleanout: told with the valves)
                continue
            label = names[system][2][language]
            if o.ifc_class == "IfcPipeFitting":
                fittings[(PIPE_SYSTEMS.index(system), label)] = fittings.get((PIPE_SYSTEMS.index(system), label), 0) + 1
                continue
            e = ifc.by_guid(o.id)
            outer = _outer(ifc, e, kept) or 0.0
            key = (PIPE_SYSTEMS.index(system), label, round(outer * 1000.0))
            metres, n = pipes.get(key, (0.0, 0))
            pipes[key] = (metres + _length(ifc, e), n + 1)
        elif o.ifc_class == "IfcSanitaryTerminal" and ifc.kind_of(o.id) == "fixture":
            label = t("fixture." + ifc.fixture_params(o.id)["kind"])
            fixtures[label] = fixtures.get(label, 0) + 1
        elif o.ifc_class in ("IfcElectricAppliance", "IfcBurner") and ifc.kind_of(o.id) == "appliance":
            kind = ifc.appliance_params(o.id)["kind"]
            if any(port[2] in ("DOMESTICCOLDWATER", "DOMESTICHOTWATER", "WASTEWATER") for port in APPLIANCES[kind][6]):
                label = t("appliance." + kind)
                fixtures[label] = fixtures.get(label, 0) + 1
    return ([(label, "Ø{}".format(mm) if mm else "—", metres, n) for (_k, label, mm), (metres, n) in sorted(pipes.items())],
            [(label, n) for (_k, label), n in sorted(fittings.items())], sorted(fixtures.items()))


def summary(doc):
    """{"tables": {category: (headings, rows, bad)}, "lines": how many lines in all, "bad": how many to review,
    "pipes", "fittings", "fixtures" (quantities'), "metres": of pipe in all, "supply": kPa at the water's entry, "storage": _storage's,
    "region": the rainfall region, "rain": (mm/h, whose it is: rain_calc.intensity_of), "out", "open": _way_out's} — the report's numbers."""
    from . import rain_calc, water_calc
    tables = _tables(doc)
    pipes, fittings, fixtures = quantities(doc)
    try:
        region, rain = rain_calc.region_of(doc), rain_calc.intensity_of(doc)
    except Exception:                                       # noqa: BLE001
        region, rain = "A", (0.0, "assumed")
    return {"tables": tables, "lines": sum(len(rows) for _h, rows, _b in tables.values()),
            "bad": sum(bad for _h, _r, bad in tables.values()), "pipes": pipes, "fittings": fittings,
            "valves": _valves(doc), "fixtures": fixtures, "metres": sum(m for _l, _d, m, _n in pipes), "supply": water_calc.supply_of(doc),
            "region": region, "rain": rain, "rain_out": _rain_out(doc), "rain_kept": _rain_kept(doc), "storage": _storage(doc), **_way_out(doc)}


def _rain_out(doc):
    """(0.742) What there is of the rainwater's buried collectors, their chambers, what is wrong with them and what is still to be checked: [line]."""
    from . import mep, mep_rain, mep_rain_out
    from . import mep_rain_commands as words
    from .mep_sewer_commands import chamber_line
    r = mep_rain.report(doc)
    lines = words.out_words(r)
    if not lines:
        return []
    lines += [chamber_line(c) for c in r.out.boxes] + [words.fault_words(doc, *f) for f in r.faults if f[0] in mep_rain_out.FAULTS]
    return lines + [t("mep.rw.formula.collector"), t("mep.rw.concept_out"), t("mep.el.pending") + " " + "; ".join(
        t("mep.rw.pending." + c) for c in words.open_codes(mep.settings(doc), r.flats, True)) + "."]


def _rain_kept(doc):
    """(0.743) The rainwater kept to be used again: the tank and why it is as big as it is, the taps, the pump, what is wrong and what is to be checked: [line]."""
    from . import mep_rain, mep_reuse
    from . import mep_rain_commands as words
    r = mep_rain.report(doc)
    lines = words.reuse_words(doc, r)
    if not lines:
        return []
    lines += [words.fault_words(doc, *f) for f in r.faults if f[0] in mep_reuse.FAULTS]
    return lines + words._reuse_method(r.reuse.pump is not None) + [t("mep.rw.concept_reuse"), t("mep.el.pending") + " " + "; ".join(t("mep.rw.pending." + c) for c in words.REUSE_OPEN) + "."]


def _valves(doc):
    """(0.739) [(what, its diameter, how many)] of the valves and the other pieces on the pipes."""
    from ..core.mep import pieces as pc
    from .mep_pieces import piece_rows
    count = {}
    for r in piece_rows(doc):
        key = (pc.KINDS.index(r["kind"]), r["piece"], r["dn"])
        count[key] = count.get(key, 0) + 1
    return [(what, dn, n) for (_k, what, dn), n in sorted(count.items())]


def _way_out(doc):
    """(0.731) {"out": [(title, lines)] of the drains beyond their diameters (their air, their chambers, where they go), "open": how
    many networks have there something wrong or not known}."""
    from . import drain_calc, mep_sewer
    from . import mep_sewer_commands as words
    out, left = [], 0
    for net in drain_calc.networks(doc):
        if net["why"] or not net["fixtures"]:
            continue
        found = mep_sewer.check(doc, net)
        lines = words.net_lines(doc, net, found, 30) + [words.chamber_line(c) for c in found.chambers]
        lines += [t("mep.size.bad." + code, n=len(guids), names=words._names(doc, guids, 3)) for code, guids in found.problems]
        lines += [t("mep.size.note." + code, n=len(guids)) for code, guids in found.notes]
        left += bool(found.problems or found.missing)
        if found.missing:
            lines.append(t("mep.size.pending", what=", ".join(t("mep.size.miss." + m) for m in found.missing)))
        out.append((t("mep.out.net", system=words._system(net["system"]), n=len(net["fixtures"])), lines))
    return {"out": out + [("", words.destination_lines(doc) + words.closing_lines())] if out else [], "open": left}


def _storage(doc):
    """(0.730) [(title, lines)] of the water kept and raised: how much, each tank, each pump, how they are worked out."""
    if not any(getattr(o, "is_bim", False) and o.ifc_class in ("IfcTank", "IfcPump") for o in doc.objects.values()):
        return []
    from . import mep_supply
    from . import mep_supply_commands as words
    found = mep_supply.report(doc)
    if not found.tanks and not found.pumps:
        return []
    total = words.total_lines(doc, found)
    return ([("", total)] if total else []) + [(lines[0], lines[1:]) for _one, lines in words.element_lines(doc, found)] + [
        ("", [t("mep.supply.how"), t("mep.supply.preliminary")])]


def report_html(doc, version=""):
    """The networks' descriptive report as an HTML page; None when the project has neither pipes nor gutters."""
    from . import mep
    from .structure_report import _CSS
    found = summary(doc)
    if not found["tables"] and not found["pipes"]:
        return None
    esc = html.escape
    project = (getattr(doc, "title_block", None) or {}).get("project") or t("app.untitled")
    parts = ["<html><head><meta charset='utf-8'><style>{}</style></head><body>".format(_CSS),
             "<h1>{}</h1>".format(esc(t("nrep.title"))),
             "<p>{}</p>".format(esc(t("nrep.intro", project=project, version=version)))]
    verdict = "nrep.verdict_ok" if not found["bad"] else "nrep.verdict_fail"
    parts.append("<p><b>{}</b></p>".format(esc(t(verdict, n=found["lines"], bad=found["bad"]))))
    if found["open"]:                                       # (the lines are the pipes' sizes: drains are more than that)
        parts.append("<p><b>{}</b></p>".format(esc(t("nrep.out_open", n=found["open"], where=t("nrep.h.out")))))
    status = t("sched.col.status")
    fine = {"", "—", t("water.ok"), t("sound.ok")}
    values = {"p": _number(found["supply"], 0), "r": found["region"]}
    chapter = 0                                             # (numbered as written: the ones with nothing are left out)
    for section, categories in SECTIONS:
        mine = [c for c in categories if c in found["tables"]]
        if not mine:
            continue
        chapter += 1
        text = "nrep.text." + section
        if section == "rain" and found["rain"][1] == "said":        # (0.724: the place's own, not a region's)
            text, values["mm"] = "nrep.text.rain_said", _number(found["rain"][0], 0)
        parts.append("<h2>{}. {}</h2><p>{}</p>".format(chapter, esc(t("nrep.h." + section)), esc(t(text, **values))))
        if section == "rain" and found["rain"][1] == "assumed":
            parts.append("<p><b>{}</b></p>".format(esc(t("nrep.rain_assumed"))))
        if section == "water" and mep.pressure_of(doc) is None:
            parts.append("<p><b>{}</b></p>".format(esc(t("nrep.pressure_assumed", p=values["p"]))))
        if section == "water" and found["storage"]:              # (0.730: its tanks and pumps)
            parts.append("<h3>{}</h3>".format(esc(t("nrep.h.storage"))))
            for title, lines in found["storage"]:
                parts.append("<p><b>{}</b></p>".format(esc(title)) if title else "")
                parts.append("<ul>{}</ul>".format("".join("<li>{}</li>".format(esc(line)) for line in lines)))
        for category in mine:
            headings, rows, _bad = found["tables"][category]
            at = headings.index(status) if status in headings else None
            parts.append("<h3>{}</h3>".format(esc(t("sched.cat." + category))))
            parts.append("<table><tr>" + "".join("<th>{}</th>".format(esc(h)) for h in headings) + "</tr>")
            for row in rows:
                cells = []
                for k, cell in enumerate(row):
                    mark = "" if k != at else " class='{}'".format("ok" if cell in fine else "falha")
                    cells.append("<td{}>{}</td>".format(mark, esc(cell or "—")))
                parts.append("<tr>" + "".join(cells) + "</tr>")
            parts.append("</table>")
        if section == "drains" and found["out"]:                 # (0.731: their air, their chambers, where they go)
            parts.append("<h3>{}</h3>".format(esc(t("nrep.h.out"))))
            for title, lines in found["out"]:
                parts.append("<p><b>{}</b></p>".format(esc(title)) if title else "")
                parts.append("<ul>{}</ul>".format("".join("<li>{}</li>".format(esc(line)) for line in lines)))
        if section == "rain" and found["rain_out"]:              # (0.742)
            parts.append("<h3>{}</h3><ul>{}</ul>".format(esc(t("mep.rw.out_title")), "".join("<li>{}</li>".format(esc(line)) for line in found["rain_out"])))
        if section == "rain" and found["rain_kept"]:             # (0.743)
            parts.append("<h3>{}</h3><ul>{}</ul>".format(esc(t("mep.rw.keep_title")), "".join("<li>{}</li>".format(esc(line)) for line in found["rain_kept"])))
    if found["pipes"] or found["fixtures"]:
        parts.append("<h2>{}. {}</h2>".format(chapter + 1, esc(t("nrep.h.quantities"))))
        if found["pipes"]:
            parts.append("<table><tr>" + "".join("<th>{}</th>".format(esc(t(k))) for k in (
                "sched.col.system_name", "sched.col.dn", "nrep.col.pieces", "sched.col.metres")) + "</tr>")
            for label, size, metres, n in found["pipes"]:
                parts.append("<tr><td>{}</td><td>{}</td><td>{}</td><td>{} m</td></tr>".format(
                    esc(label), esc(size), n, esc(_number(metres, 2))))
            parts.append("<tr><th colspan='3'>{}</th><th>{} m</th></tr></table>".format(
                esc(t("nrep.total")), esc(_number(found["metres"], 2))))
        if found["valves"]:
            parts.append("<p>{}</p>".format(esc(t("nrep.valves", list=", ".join("{} {} — {}".format(*v) for v in found["valves"])))))
        if found["fittings"]:
            parts.append("<p>{}</p>".format(esc(t("nrep.fittings", list=", ".join(
                "{} — {}".format(label, n) for label, n in found["fittings"])))))
        if found["fixtures"]:
            parts.append("<table><tr><th>{}</th><th>{}</th></tr>".format(
                esc(t("nrep.col.fixture")), esc(t("sched.col.count"))))
            for label, n in found["fixtures"]:
                parts.append("<tr><td>{}</td><td>{}</td></tr>".format(esc(label), n))
            parts.append("</table>")
    parts.append("<h2>{}</h2><p>{}</p>".format(esc(t("nrep.basis")), esc(t("nrep.basis_text"))))
    parts.append("</body></html>")
    return "".join(parts)
