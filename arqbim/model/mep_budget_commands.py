"""(0.744) The networks' measurements and budget in the one registry (docs/ARQSYNTH_AUTOMEP.md §7-S): `doc.mep.budget` (what they take and
what it costs by the project's own prices; changes nothing), `doc.mep.budget.price` (an article's price), `doc.mep.budget.rate` (the waste, the
contingency, the tax) and `doc.mep.budget.prices` (the prices of a table: a file exported from here, filled in, or another project's).

No price is ever put in by the program: an article with none is told as having none."""

from ..core.mep import budget as bq
from ..i18n import decimal_sep, t
from . import mep_budget as mb
from .commands import CommandError, command

CODES_MOST = 6


def _n(value, digits=2):
    """«12,5»: as short as it can be, with money's two decimals at least when it has any."""
    text = "{:.{}f}".format(value, 3).rstrip("0")
    whole, _dot, part = text.partition(".")
    return whole + (decimal_sep() + part.ljust(digits, "0") if part else "")


def _codes(codes):
    codes = list(dict.fromkeys(codes))
    return ", ".join(codes[:CODES_MOST]) + (", …" if len(codes) > CODES_MOST else "")


def _sum(doc):
    said = mb.total_words(doc)
    return " ".join(said[:2])


# ---------------------------------------------------------------- what there is

def lines_of(doc):
    s, found = mb.sums(doc), mb.read(doc)
    n = {}
    for x in found.lines:
        n[x.chapter] = n.get(x.chapter, 0) + 1
    out = []
    for c in bq.CHAPTERS:
        if c in n:
            _material, _labour, cost, missing, some = s.chapters[c]
            out.append(t("mep.bq.chapter_line" if not some else "mep.bq.chapter_open" if missing else "mep.bq.chapter_cost",
                         name=mb.chapter_name(c), n=n[c], cost=mb.money(doc, cost), k=missing))
    return out + mb.total_words(doc) + mb.note_words(doc) + [t("mep.bq.left_out"), t("mep.bq.where")]


@command("doc.mep.budget", ("Medições e orçamento das redes", "The networks' measurements and budget"), "mep", read_only=True)
def _budget(doc, p, context):
    """What the networks take and what it costs (§44): every pipe, conduit, duct, valve, tank, piece of equipment and point measured on the
    model, whoever put it there; the supports, wires, insulation, trenches, holes, tests and yearly maintenance estimated from it, each with
    its sum; the costs by the prices the architect gave (never the program's), and how many articles have none. Changes nothing."""
    found = mb.read(doc)
    if not found.lines:
        return {"articles": [], "words": t("mep.data.bq_none"), "lines": mb.note_words(doc)}
    s = mb.sums(doc)
    return {"articles": [{"article": x.line.code, "chapter": x.line.chapter, "description": x.line.words, "unit": x.line.unit,
                          "quantity": x.line.quantity, "estimated": x.line.estimated, "basis": mb.basis_of(x), "material": x.material,
                          "labour": x.labour, "cost": x.cost, "in_the_pipe": x.included} for x in mb.priced(doc)],
            "currency": mb.currency(doc), "net": s.net, "measured": s.measured, "estimated": s.estimated, "waste": s.waste,
            "contingency": s.contingency, "vat": s.vat, "total": s.total, "yearly": s.yearly, "rates": dict(s.rates),
            "unpriced": [x.code for x in s.missing],
            "words": t("mep.data.bq_cost", n=len(found.lines), total=mb.money(doc, s.total)) if s.priced else t("mep.data.bq", n=len(found.lines)),
            "lines": lines_of(doc)}


# ---------------------------------------------------------------- the prices

def price_of(text):
    """bq.number of what was typed, or a CommandError that says what is wrong with it."""
    try:
        return bq.number(text, decimal_sep())
    except bq.Doubtful as exc:
        plain = str(text).strip()
        whole = plain.replace(".", "").replace(",", "")
        raise CommandError("invalid_params", t("mep.bq.err.doubt", text=plain, one=whole, other=_n(int(whole) / 1000.0))) from exc
    except ValueError as exc:
        raise CommandError("invalid_params", t("mep.bq.err.price", text=str(text).strip())) from exc


@command("doc.mep.budget.price", ("Preço de um artigo das redes", "The price of an article of the networks"), "mep",
         required=("element", "part", "price"),
         params={"element": {"type": "string", "maxLength": 200}, "part": {"type": "string", "enum": ["material", "labour"]},
                 "price": {"type": "string", "maxLength": 40}})
def _price(doc, p, context):
    """What a unit of an article costs, as the architect says: its material or its labour. element: the article's code (`TUBO.MULTI.20`); price:
    "12,50", or "" for none. The price is the article's, in every chapter it is in, and it stays when the networks are made again. One undo
    step; the same price: none."""
    code = p["element"].removeprefix(mb.ROW)
    line = next((x for x in mb.read(doc).lines if x.code == code), None)
    now = mb.data(doc)
    if line is None and code not in now["prices"]:
        raise CommandError("precondition", t("mep.bq.err.article", code=code))
    value, k = price_of(p["price"]), ("material", "labour").index(p["part"])
    pair = list(now["prices"].get(code) or (None, None))
    pair[k] = value
    now["prices"][code] = pair                          # (clean() takes away one with neither)
    if not mb.write(doc, now, t("mep.cmd.price")):
        return {"article": code, "material": pair[0], "labour": pair[1], "settled": False, "words": t("mep.data.bq_same"), "lines": []}
    name, part = line.words if line is not None else code, t("mep.bq.part." + p["part"])
    words = t("mep.data.bq_unpriced", name=name, part=part, sum=_sum(doc)) if value is None else t(
        "mep.data.bq_price", name=name, part=part, price=(_n(value) + " " + mb.currency(doc)).strip(),
        unit=t("mep.bq.unit." + (line.unit if line is not None else "un")), sum=_sum(doc))
    return {"article": code, "material": pair[0], "labour": pair[1], "settled": True, "words": words, "lines": mb.total_words(doc)}


@command("doc.mep.budget.rate", ("Percentagens do orçamento das redes", "The networks' budget's percentages"), "mep", required=("element", "percent"),
         params={"element": {"type": "string", "maxLength": 40}, "percent": {"type": "string", "maxLength": 20}})
def _rate(doc, p, context):
    """A percentage added to the networks' budget: "waste" (on the material of what is measured by the metre), "contingency" (on the works with
    their waste) or "vat" (on all of it). percent: "10", "10 %", or "" for none: the program puts in none of its own. One undo step."""
    key = p["element"].removeprefix(mb.ROW + mb.RATE)
    if key not in bq.RATES:
        raise CommandError("invalid_params", t("mep.bq.err.article", code=key))
    try:
        value = bq.number(p["percent"].replace("%", ""), decimal_sep()) or 0.0
    except ValueError:
        value = -1.0
    if not 0 <= value <= bq.RATES[key]:
        raise CommandError("invalid_params", t("mep.bq.err.percent", most="{:g}".format(bq.RATES[key])))
    now = mb.data(doc)
    now["rates"][key] = value
    done = mb.write(doc, now, t("mep.cmd.rate"))
    return {"rates": mb.data(doc)["rates"], "settled": done,
            "words": t("mep.data.bq_rate", what=t("mep.bq.rate." + key), p=_n(value, 1), sum=_sum(doc)) if done else t("mep.data.bq_same"),
            "lines": mb.total_words(doc) if done else []}


@command("doc.mep.budget.prices", ("Trazer preços das redes", "Bring the networks' prices"), "mep", required=("prices",),
         params={"prices": {"type": "object"}, "twice": {"type": "array", "items": {"type": "string"}, "default": []},
                 "wrong": {"type": "array", "items": {"type": "string"}, "default": []}})
def _prices(doc, p, context):
    """Many prices at once: {article: [material or null, labour or null]} — of a table read by model/mep_budget.prices_of_file. A null leaves what
    there is; articles these networks do not have now are kept for when they do. twice, wrong: the articles the table had twice, or with
    something that is no price, to be told. One undo step."""
    now, given = mb.data(doc), bq.clean({"prices": p["prices"]})["prices"]
    if not given:
        raise CommandError("invalid_params", t("mep.bq.err.none"))
    for code, pair in given.items():
        there = now["prices"].get(code) or (None, None)
        now["prices"][code] = [b if b is not None else a for a, b in zip(there, pair)]
    done = mb.write(doc, now, t("mep.cmd.prices"))
    here = {x.code for x in mb.read(doc).lines}
    apart = sum(code not in here for code in given)
    words = t("mep.data.bq_prices", n=len(given), sum=_sum(doc)) if done else t("mep.data.bq_same")
    if apart and done:
        words += t("mep.bq.brought_elsewhere", n=apart)
    if p["twice"]:
        words += t("mep.bq.brought_twice", n=len(set(p["twice"])), codes=_codes(p["twice"]))
    if p["wrong"]:
        words += t("mep.bq.brought_wrong", n=len(p["wrong"]), codes=_codes(p["wrong"]))
    return {"articles": len(given), "settled": done, "words": words, "lines": mb.total_words(doc)}
