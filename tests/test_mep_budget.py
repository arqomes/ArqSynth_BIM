"""0.744 — the networks' measurements and budget (docs/ARQSYNTH_AUTOMEP.md §7-S): the articles, the estimates, the prices and the sums
(arqbim/core/mep/budget.py); on a project, everything measured whoever made it, the architect's prices kept with it, the tables, a price
list from a file, the alternatives' cost (arqbim/model/mep_budget.py, mep_budget_commands.py); the table they are typed in
(arqbim/ui/schedules.py)."""

import json
import math
import os
import re
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim import i18n  # noqa: E402
from arqbim.core.automation import native  # noqa: E402
from arqbim.core.mep import budget as bq  # noqa: E402
from arqbim.core.mep import texts  # noqa: E402
from arqbim.i18n import t  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import automation, bim, commands, mep, mep_center, schedules  # noqa: E402
from arqbim.model import mep_budget as mb  # noqa: E402
from arqbim.model import mep_options as mo  # noqa: E402
from arqbim.model import mep_options_commands as words  # noqa: E402
from arqbim.model.document import Document  # noqa: E402

SIDES = {"water_side": "down", "sewer_side": "down"}
W15 = catalog.BY_KEY["parede_alv_15"]


def small():
    """A bathroom, a kitchen with the heater."""
    doc = Document()
    P = lambda x, y: np.array((x, y, 0.0))                      # noqa: E731
    bim.add_wall_loop(doc, [P(0, 0), P(6, 0), P(6, 3), P(0, 3)], W15)
    bim.add_wall(doc, P(3, 0), P(3, 3), W15)
    bim.add_room(doc, (1.5, 1.5), "WC")
    bim.add_room(doc, (4.5, 1.5), "Cozinha")
    for x, kind in ((0.6, "wc"), (1.6, "basin")):
        bim.add_fixture(doc, P(x, 0.08), kind, 0.0)
    bim.add_fixture(doc, P(4.0, 0.08), "kitchen_sink", 0.0)
    bim.add_appliance(doc, P(5.4, 0.08), "water_heater", 0.0)
    return doc


_SAVED = []


def served():
    """A copy of the small house with its water and its drains."""
    if not _SAVED:
        doc = small()
        run(doc, "doc.mep.water.generate", SIDES)
        _SAVED.append(os.path.join(tempfile.mkdtemp(), "casa.ifc"))
        doc.save(_SAVED[0])
    doc = Document()
    doc.open(_SAVED[0])
    return doc


def run(doc, name, params=None):
    result = commands.run(doc, name, params or {})
    assert result.ok, result.message
    return result


def pipe(doc, a, b, spec):
    return bim.add_segment(doc, np.array((a[0], a[1], 0.0)), np.array((b[0], b[1], 0.0)), spec, a[2], end_z=b[2], system="cold")


def line(doc, chapter, code):
    return next((x for x in mb.read(doc).lines if x.key == (chapter, code)), None)


def one(chapter, code, unit, amount, estimated=False):
    return bq.Line(chapter, code, code.lower(), unit, amount, estimated)


class Articles(unittest.TestCase):

    def test_a_price_as_it_is_written(self):
        for text, value in (("12,50", 12.5), ("12.5", 12.5), (" 1 250,00 € ", 1250.0), ("1.250,75", 1250.75), ("1,250.75", 1250.75),
                            ("1.250.000", 1250000.0), ("0,125", 0.125), ("0.125", 0.125), ("350 CVE", 350.0), (12, 12.0), ("0", 0.0), ("12,3456", 12.346)):
            self.assertEqual(bq.number(text), value, text)
        for nothing in (None, "", "  ", "€", True):
            self.assertIsNone(bq.number(nothing))
        for bad in ("abc", "-3", "12,5,6", "1e9", "12 por m", float("nan"), -2, 1e9):
            self.assertRaises(ValueError, bq.number, bad)
        self.assertRaises(bq.Doubtful, bq.number, "1.250")              # (a thousand and something, or one and a quarter?)
        self.assertEqual(bq.number("1,250"), 1.25)
        self.assertRaises(bq.Doubtful, bq.number, "1,250", ".")
        self.assertEqual(bq.number("1.250", "."), 1.25)

    def test_the_codes(self):
        self.assertEqual(bq.slug("Tubo multicamada Ø20"), "TUBO-MULTICAMADA-D20")
        self.assertEqual(bq.slug(None), "SEM-NOME")
        for key, name, found in (("agua_20", "", ("MULTI", "20")), ("esgoto_110", "", ("PVC", "110")), ("gas_cobre_22", "", ("COBRE", "22")),
                                 ("tubo_vd20", "", ("VD", "20")), (None, "Tubo da obra", ("TUBO-DA-OBRA", ""))):
            self.assertEqual(bq.family(key, name), found)
        kinds = [s for s in catalog.types() if s.kind in ("pipe", "duct", "conduit")]
        self.assertTrue(kinds)
        for s in kinds:                                         # (every one of the program's has its family: its bends know whose they are)
            self.assertIn(bq.family(s.key)[0], mb.JOINED, s.key)
        self.assertEqual(len({bq.family(s.key) for s in kinds if s.kind != "duct"}), len([s for s in kinds if s.kind != "duct"]))

    def test_the_estimates(self):
        self.assertEqual([bq.support_step("water", mm, False) for mm in (16, 25, 32, 50, 63)], [1.0, 1.0, 1.5, 1.5, 2.0])
        self.assertEqual((bq.support_step("drain", 110, False), bq.support_step("drain", 40, False), bq.support_step("drain", 110, True)), (1.1, 0.5, 2.0))
        dug, sand = bq.trench(10.0, 100.0, 0.80)                # (50 cm wide, 90 cm deep; 30 cm of sand less the pipe)
        self.assertAlmostEqual(dug, 10 * 0.5 * 0.9)
        self.assertAlmostEqual(sand, 10 * (0.5 * 0.3 - math.pi * 0.05 ** 2))
        self.assertAlmostEqual(bq.pit(0.6, 0.6, 1.0), 1.2 * 1.2 * 1.1)
        self.assertEqual(bq.pit(0.6, 0.6, -0.2), 0.0)

    def test_the_lines(self):
        lines = bq.Lines()
        lines.add("cold", "TUBO.MULTI.20", "x", "m", 1.234, "a")
        lines.add("cold", "TUBO.MULTI.20", "x", "m", 2.0, "b")
        lines.add("cold", "TUBO.MULTI.16", "x", "m", 1.0)
        lines.add("cold", "SUPORTES.TUBO", "x", "un", 2.1, estimated=True)
        lines.add("cold", "LIGACOES.MULTI", "x", "un", 4)
        lines.add("cold", "NADA", "x", "m", 0.001)
        lines.add("yearly", "ANUAL.GAS", "x", "vg", 1, estimated=True)
        lines.add("hot", "TUBO.MULTI.100", "x", "m", 1.0)
        self.assertEqual([x.code for x in lines.sorted()], ["TUBO.MULTI.16", "TUBO.MULTI.20", "LIGACOES.MULTI", "SUPORTES.TUBO", "TUBO.MULTI.100", "ANUAL.GAS"])
        self.assertEqual([x.quantity for x in lines.sorted()][:4], [1.0, 3.23, 4.0, 3.0])
        self.assertEqual(lines.get("cold", "TUBO.MULTI.20").guids, ["a", "b"])

    def test_half_a_cent_goes_up(self):
        """As in the spreadsheet the table is taken to: the two must say the same."""
        for value, asked in ((99.125, 99.13), (2.675, 2.68), (0.005, 0.01), (0.0049, 0.0), (1234567.895, 1234567.9), (7.0, 7.0)):
            self.assertEqual(bq.cents(value), asked)

    def test_the_sums(self):
        lines = [one("cold", "TUBO.MULTI.20", "m", 10.0), one("cold", "LIGACOES.MULTI", "un", 5), one("cold", "SUPORTES.TUBO", "un", 10, True),
                 one("drains", "CAIXA", "un", 2), one("works", "VALA", "m3", 3.0, True), one("yearly", "ANUAL.CAIXAS", "un", 2, True)]
        prices = {"TUBO.MULTI.20": [2.0, 3.0], "SUPORTES.TUBO": [0.5, None], "CAIXA": [100.0, 50.0], "ANUAL.CAIXAS": [None, 20.0]}
        rows = bq.priced(lines, prices)
        self.assertEqual([x.cost for x in rows], [50.0, None, 5.0, 300.0, None, 40.0])
        self.assertEqual([x.missing for x in rows], [False, False, False, False, True, False])      # (the bends are in the pipe's price)
        s = bq.sums(rows, {"waste": 10.0, "contingency": 5.0, "vat": 20.0})
        self.assertEqual((s.measured, s.estimated, s.net, s.yearly, s.priced), (350.0, 5.0, 355.0, 40.0, 3))
        self.assertEqual(s.waste, 2.0)                                  # (on the pipes' material alone: 20)
        self.assertEqual(s.contingency, 17.85)
        self.assertEqual(s.vat, 74.97)
        self.assertEqual(s.total, 449.82)
        self.assertEqual([x.code for x in s.missing], ["VALA"])
        self.assertEqual(s.chapters["cold"], [25.0, 30.0, 55.0, 0, 2])
        self.assertEqual(bq.sums(rows, {}).total, 355.0)                # (nothing added that nobody asked for)
        own = bq.priced(lines, dict(prices, **{"LIGACOES.MULTI": [1.0, None]}))
        self.assertEqual((own[1].included, own[1].cost), (False, 5.0))
        self.assertEqual(bq.sums(bq.priced(lines, {}), {"vat": 20.0}).total, 0.0)

    def test_two_ways_compared(self):
        a = [one("cold", "TUBO.A", "m", 10.0), one("works", "ROCO", "m", 3.0, True)]
        b = [one("cold", "TUBO.A", "m", 5.0), one("cold", "TUBO.B", "m", 5.0)]
        prices = {"TUBO.A": [1.0, 1.0]}
        costs, missing = bq.compare([bq.priced(x, prices) for x in (a, b)])
        self.assertIsNone(costs)                                        # (a pipe with no price would make its layout look cheap)
        self.assertEqual([x.code for x in missing], ["TUBO.B"])
        costs, missing = bq.compare([bq.priced(x, dict(prices, **{"TUBO.B": [4.0, 0.0]})) for x in (a, b)])
        self.assertEqual((costs, [x.code for x in missing]), ([20.0, 30.0], ["ROCO"]))
        self.assertIsNone(bq.compare([bq.priced(x, {}) for x in (a, b)])[0])

    def test_a_table_of_prices(self):
        table = [["Medições"], [], ["Capítulo", "Artigo", "Material (por unidade)", "Mão de obra (por unidade)"], ["x", "tubo.a", "1,50", ""],
                 ["x", "TUBO.B", None, 3], ["x", "TUBO.A", "2", ""], ["x", "TUBO.C", "caro", ""], ["Total"], ["x", "", "9", "9"], ["x", "TUBO.D", "", ""]]
        prices, twice, wrong = bq.read_prices(table)
        self.assertEqual(prices, {"TUBO.A": [1.5, None], "TUBO.B": [None, 3.0]})
        self.assertEqual((twice, wrong), (["TUBO.A"], [("TUBO.C", "caro")]))
        self.assertEqual(bq.read_prices([["Article", "Labour (per unit)"], ["A", "1.250"]])[0], {"A": [None, 1.25]})
        self.assertIsNone(bq.read_prices([["Artigo", "Quantidade"], ["A", 2]]))
        self.assertIsNone(bq.read_prices([]))

    def test_what_is_kept_is_clean(self):
        dirty = {"prices": {"A": [1, None], "B": [None, None], "C": "x", "D": [-1, 2], "E": ["2,5", 1, 9]}, "rates": {"vat": 23, "waste": 80, "x": 3, "contingency": True}}
        self.assertEqual(bq.clean(dirty), {"prices": {"A": [1.0, None], "E": [2.5, 1.0]}, "rates": {"vat": 23.0}})
        for bad in (None, [], {"prices": 3, "rates": 4}):
            self.assertEqual(bq.clean(bad), {"prices": {}, "rates": {}})


class OnAHouse(unittest.TestCase):

    def setUp(self):
        i18n.set_language("pt")
        self.doc = served()

    def test_every_pipe_is_measured(self):
        nodes, by = mep.graph(self.doc).nodes, {}
        for n in nodes.values():
            if n.kind == "segment":
                by[n.system] = by.get(n.system, 0.0) + math.dist(n.ports[0].at, n.ports[1].at)
        for system, chapter in (("cold", "cold"), ("hot", "hot")):
            found = sum(x.amount for x in mb.read(self.doc).lines if x.chapter == chapter and x.code.startswith("TUBO."))
            self.assertAlmostEqual(found, by[system], places=2)
        drains = sum(x.amount for x in mb.read(self.doc).lines if x.chapter == "drains" and x.code.startswith("TUBO."))
        self.assertAlmostEqual(drains, sum(by.get(s, 0.0) for s in ("sewage", "waste")), places=2)
        fittings = sum(1 for n in nodes.values() if n.kind == "fitting")
        self.assertEqual(sum(x.amount for x in mb.read(self.doc).lines if x.code.startswith(bq.JOINTS)), fittings)
        self.assertEqual(line(self.doc, "fixtures", "SANITA").quantity, 1.0)
        self.assertEqual(sum(x.quantity for x in mb.read(self.doc).lines if x.chapter == "fixtures"), 3.0)
        self.assertTrue(any(x.code.startswith("TERMOACUMULADOR.") for x in mb.read(self.doc).lines))
        for x in mb.read(self.doc).lines:                       # (an estimate is told, with its sum)
            self.assertEqual(bool(x.how), x.estimated, x.code)
            self.assertFalse(x.how.startswith("mep.") or x.words.startswith("mep."), x)

    def test_whoever_put_it_there(self):
        before = sum(x.amount for x in mb.read(self.doc).lines if x.code.startswith("TUBO."))
        spec = catalog.BY_KEY["agua_25"]
        pipe(self.doc, (1.0, 2.0, 1.0), (3.5, 2.0, 1.0), spec)
        after = sum(x.amount for x in mb.read(self.doc).lines if x.code.startswith("TUBO."))
        self.assertAlmostEqual(after - before, 2.5, places=2)

    def test_the_prices_are_the_architects_and_stay(self):
        doc = self.doc
        data = run(doc, "doc.mep.budget").data
        self.assertEqual((data["net"], data["total"]), (0.0, 0.0))
        self.assertTrue(all(a["cost"] is None for a in data["articles"]))
        self.assertIn(t("mep.bq.no_prices", n=len(data["unpriced"])), data["lines"])
        code = next(x.code for x in mb.read(doc).lines if x.chapter == "cold" and x.code.startswith("TUBO."))
        before, steps = mb.read(doc), len(doc._undo)
        done = run(doc, "doc.mep.budget.price", {"element": "mep:" + code, "part": "material", "price": "2,00"})
        self.assertTrue(done.data["settled"])
        self.assertIs(mb.read(doc), before)                     # (nothing measured again for a price)
        self.assertEqual(len(doc._undo), steps + 1)
        run(doc, "doc.mep.budget.price", {"element": code, "part": "labour", "price": "3"})
        same = run(doc, "doc.mep.budget.price", {"element": code, "part": "labour", "price": "3,00"})
        self.assertFalse(same.data["settled"])
        self.assertEqual(len(doc._undo), steps + 2)
        metres = sum(x.quantity for x in mb.read(doc).lines if x.code == code)
        self.assertAlmostEqual(mb.sums(doc).net, 5 * metres, places=1)
        doc.undo()
        self.assertEqual(mb.data(doc)["prices"], {code: [2.0, None]})
        self.assertIs(mb.read(doc), before)
        doc.redo()
        self.assertIs(mb.read(doc), before)
        self.assertEqual(mb.data(doc)["prices"], {code: [2.0, 3.0]})
        run(doc, "doc.mep.budget.price", {"element": code, "part": "material", "price": ""})
        self.assertEqual(mb.data(doc)["prices"], {code: [None, 3.0]})
        for bad in ({"element": code, "part": "material", "price": "x"}, {"element": "NADA", "part": "material", "price": "1"},
                    {"element": code, "part": "material", "price": "1.250"}):
            refused = commands.run(doc, "doc.mep.budget.price", bad)
            self.assertFalse(refused.ok)
            self.assertTrue(refused.message and not refused.message.startswith("mep."))
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "casa.ifc")
            doc.save(path)
            other = Document()
            other.open(path)
        self.assertEqual(mb.data(other), mb.data(doc))
        self.assertEqual([(x.key, x.quantity) for x in mb.read(other).lines], [(x.key, x.quantity) for x in mb.read(doc).lines])

    def test_another_change_is_measured_again(self):
        doc = self.doc
        first = mb.read(doc)
        code = next(x.code for x in first.lines if x.code.startswith("TUBO."))
        run(doc, "doc.mep.budget.price", {"element": code, "part": "material", "price": "2"})
        pipe(doc, (1.0, 2.0, 1.0), (3.5, 2.0, 1.0), catalog.BY_KEY["agua_40"])       # (before anyone looked)
        self.assertIsNot(mb.read(doc), first)
        self.assertEqual(line(doc, "cold", "TUBO.MULTI.40").quantity, 2.5)

    def test_the_percentages(self):
        doc = self.doc
        run(doc, "doc.mep.budget.price", {"element": "SANITA", "part": "material", "price": "100"})
        self.assertEqual(mb.sums(doc).total, 100.0)
        run(doc, "doc.mep.budget.rate", {"element": "mep:%vat", "percent": "15 %"})
        self.assertEqual(mb.sums(doc).total, 115.0)
        rows = {r["guid"]: r for r in mb.summary_rows(doc)}
        self.assertEqual((rows["mep:%vat"]["percent"], rows["mep:%vat"]["sum_cost"], rows["mep:%total"]["sum_cost"]), (15.0, 15.0, 115.0))
        self.assertIsNone(rows["mep:%cold"]["sum_cost"])        # (no price: no sum, not a sum of nothing)
        self.assertEqual(rows["mep:%fixtures"]["sum_cost"], 100.0)
        for bad in ("abc", "120", "-1"):
            self.assertFalse(commands.run(doc, "doc.mep.budget.rate", {"element": "mep:%vat", "percent": bad}).ok, bad)
        run(doc, "doc.mep.budget.rate", {"element": "vat", "percent": ""})
        self.assertEqual(mb.data(doc)["rates"], {})

    def test_the_budget_follows_the_networks(self):
        """(§56, test 22) The networks made again, the budget is another; the prices are the same."""
        doc = self.doc
        for x in mb.read(doc).lines:
            if x.code.startswith("TUBO."):
                run(doc, "doc.mep.budget.price", {"element": x.code, "part": "material", "price": "2"})
        before, prices = mb.sums(doc).net, mb.data(doc)["prices"]
        bim.add_fixture(doc, np.array((2.4, 2.92, 0.0)), "shower", 180.0)
        run(doc, "doc.mep.water.generate", SIDES)
        self.assertGreater(mb.sums(doc).net, before)
        self.assertEqual(mb.data(doc)["prices"], prices)
        self.assertEqual(sum(x.quantity for x in mb.read(doc).lines if x.chapter == "fixtures"), 4.0)

    def test_what_is_there_already_is_not_bought(self):
        doc = self.doc
        wc = next(o.id for o in doc.objects.values() if o.is_bim and doc.ifc.kind_of(o.id) == "fixture" and doc.ifc.fixture_params(o.id)["kind"] == "wc")
        self.assertIsNotNone(line(doc, "fixtures", "SANITA"))
        bim.set_status(doc, [wc], "EXISTING")
        self.assertIsNone(line(doc, "fixtures", "SANITA"))
        self.assertIn(("old", 1), mb.read(doc).notes)
        self.assertIn(t("mep.bq.note.old", n=1), run(doc, "doc.mep.budget").data["lines"])

    def test_the_tables(self):
        doc = self.doc
        self.assertIsNone(schedules.counts(doc)["mep_quantities"])          # (not measured only to be counted)
        rows = schedules.rows(doc, "mep_quantities")
        self.assertEqual(schedules.counts(doc)["mep_quantities"], len(rows))
        self.assertEqual(schedules.counts(doc)["mep_budget"], len(schedules.rows(doc, "mep_budget")))
        self.assertEqual(schedules.counted_name("x", None), "x")
        self.assertEqual(schedules.counted_name("x", 3), "x (3)")
        order = [t("mep.bq.ch." + c) for c in bq.CHAPTERS]
        groups = [g["type"] for g in schedules.by_type(rows, "mep_quantities")]
        self.assertEqual(groups, [c for c in order if c in groups])
        run(doc, "doc.mep.budget.price", {"element": "SANITA", "part": "material", "price": "99,125"})
        run(doc, "doc.mep.budget.price", {"element": "ANUAL.AGUA-QUENTE", "part": "labour", "price": "50"})
        for category in ("mep_quantities", "mep_budget"):
            _title, heads, lines, totals = schedules.table_of(doc, category, lambda c: t("sched.col." + c), ",")
            self.assertTrue(lines and not any(h.startswith("sched.") for h in heads), heads)
            self.assertFalse(any("mep." in cell for row in lines for cell in row))
        _title, heads, lines, totals = schedules.table_of(doc, "mep_quantities", lambda c: t("sched.col." + c), ",")
        self.assertEqual(totals, "Custo: 99,13   Custo por ano: 50,00")     # (the yearly work is not added to the works)
        sanita = next(row for row in lines if row[1] == "SANITA")
        self.assertEqual(sanita[4:9], ["1", "99,125", "", "99,13", ""])
        row = next(r for r in schedules.rows(doc, "mep_quantities") if r["article"] == "SANITA")
        self.assertEqual(schedules.editable("mep_quantities", "price_labour", row), "mep_price:labour")
        self.assertIsNone(schedules.editable("mep_quantities", "quantity", row))
        total = next(r for r in schedules.rows(doc, "mep_budget") if r["guid"] == "mep:%total")
        vat = next(r for r in schedules.rows(doc, "mep_budget") if r["guid"] == "mep:%vat")
        self.assertEqual([schedules.editable("mep_budget", "percent", r) for r in (total, vat)], [None, "mep_rate"])

    def test_on_a_sheet(self):
        from arqbim.model import drawings, sheets
        doc = self.doc
        run(doc, "doc.mep.budget.price", {"element": "SANITA", "part": "material", "price": "99,125"})
        lines = mb.read(doc).lines
        table = drawings.of_view(doc, "schedule", "mep_quantities", "Redes")
        self.assertEqual(len(table.rows), len(lines) + len({x.chapter for x in lines}))
        self.assertEqual(sum(row[0].endswith(" *") for row in table.rows), sum(x.estimated for x in lines))
        self.assertIn(t("mep.bq.paper.note"), table.totals)
        self.assertEqual(next(row for row in table.rows if row[0] == t("fixture.wc")), [t("fixture.wc"), t("mep.bq.unit.un"), "1", "99,125", "", "99,13"])
        self.assertFalse(any("mep." in cell for row in [table.header, *table.rows] for cell in row))
        long = drawings.TableDrawing("", table.header, [table.rows[1]] * 120, table.totals)         # (as many as a whole house has)
        x, y, w, h = sheets.view_area(sheets.Sheet("", "A3"))
        blocks, size = sheets.folded(sheets.extent(long), w, h)
        self.assertGreater(blocks, 1)
        self.assertLessEqual(size[2] + sheets.LABEL_H, h)
        self.assertEqual(sheets.paper_for(sheets.extent(table)), "A3")
        self.assertEqual(sheets.paper_for(("mm", 130.0, 485.0, 5.0)), "A2")
        self.assertEqual(sheets.paper_for(("mm", 5000.0, 485.0, 5.0)), "A0")            # (none takes it: the largest)
        plain = drawings.of_view(doc, "schedule", "mep_budget", "Resumo")
        self.assertEqual(len(plain.rows), len(mb.summary_rows(doc)))

    def test_a_long_table_asks_for_a_larger_sheet(self):
        from unittest import mock

        from arqbim.model import drawings
        doc = self.doc
        i, _k = doc.put_on_sheet(None, "schedule", "mep_quantities")
        self.assertEqual(doc.sheets[i].paper, "A3")
        table = drawings.of_view(doc, "schedule", "mep_quantities", "")
        long = drawings.TableDrawing("", table.header, [["x" * 60] + r[1:] for r in table.rows for _n in range(8)], table.totals, chapters=True)
        with mock.patch.object(drawings, "of_view", return_value=long):
            j, _k = doc.put_on_sheet(None, "schedule", "mep_budget")
        self.assertIn(doc.sheets[j].paper, ("A2", "A1", "A0"))
        n = len(doc.sheets)
        doc.undo()
        self.assertEqual(len(doc.sheets), n - 1)                # (the sheet and its paper: one step)
        doc.undo()

    def test_the_prices_of_a_file(self):
        doc, columns = self.doc, list(schedules.CATEGORIES["mep_quantities"][1])
        run(doc, "doc.mep.budget.price", {"element": "SANITA", "part": "material", "price": "99,125"})
        run(doc, "doc.mep.budget.price", {"element": "LAVATORIO", "part": "labour", "price": "20"})
        heads = [t("sched.col." + c) for c in columns]
        table = [[r.get(c) for c in columns] for r in schedules.rows(doc, "mep_quantities")]
        with tempfile.TemporaryDirectory() as folder:
            for ending in (".xlsx", ".csv", ".json"):
                path = os.path.join(folder, "precos" + ending)
                schedules.write_table(path, heads, table, title="x", columns=columns, project="p")
                prices, twice, wrong = mb.prices_of_file(path)
                self.assertEqual((prices, twice, wrong), ({"SANITA": [99.125, None], "LAVATORIO": [None, 20.0]}, [], []), ending)
            for name, content in (("a.csv", "Artigo;Quantidade\nX;2\n"), ("b.json", "{"), ("c.xlsx", "nada"), ("d.json", "[1, 2]"), ("e.csv", "")):
                path = os.path.join(folder, name)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(content)
                self.assertRaises(mb.NoPrices, mb.prices_of_file, path)
            self.assertRaises(OSError, mb.prices_of_file, os.path.join(folder, "nao_ha.csv"))
        other = served()
        run(other, "doc.mep.budget.price", {"element": "SANITA", "part": "labour", "price": "30"})
        steps = len(other._undo)
        done = run(other, "doc.mep.budget.prices", {"prices": dict(prices, **{"TUBO.OUTRO": [1.0, 2.0]}), "wrong": ["TUBO.X"]})
        self.assertEqual(len(other._undo), steps + 1)
        self.assertEqual(mb.data(other)["prices"], {"SANITA": [99.125, 30.0], "LAVATORIO": [None, 20.0], "TUBO.OUTRO": [1.0, 2.0]})
        self.assertIn(t("mep.bq.brought_elsewhere", n=1), done.data["words"])
        self.assertIn("TUBO.X", done.data["words"])
        other.undo()
        self.assertEqual(mb.data(other)["prices"], {"SANITA": [None, 30.0]})
        self.assertFalse(commands.run(other, "doc.mep.budget.prices", {"prices": {}}).ok)

    def test_the_money_is_the_countrys(self):
        from unittest import mock
        self.assertEqual(mb.money(self.doc, 1234.5), "1\u00a0234,50")
        for country, coin in (("PT", "€"), ("CV", "CVE")):
            with mock.patch.object(mep, "country_of", return_value=country):
                self.assertEqual(mb.money(self.doc, 1234.5), "1\u00a0234,50\u00a0" + coin)

    def test_the_center(self):
        def titles():
            center = mep_center.read(self.doc)
            return {r.key: r.title for s in mep_center.rows(self.doc, center) if s.key == "pending" for r in s.rows}
        self.assertEqual(titles()["pending|cost"], t("mep.ce.no_cost"))
        run(self.doc, "doc.mep.budget.price", {"element": "SANITA", "part": "material", "price": "100"})
        self.assertIn(mb.money(self.doc, 100.0), titles()["pending|cost"])
        every = {x.line.code: [1.0, 1.0] for x in mb.priced(self.doc)}
        run(self.doc, "doc.mep.budget.prices", {"prices": every})
        self.assertNotIn("pending|cost", titles())

    def test_the_automation(self):
        flow, steps = native.get("orcamento_redes"), len(self.doc._undo)
        done = automation.run(self.doc, flow, {}, automation.context_of(self.doc))
        self.assertEqual(done.steps[0].data["words"], run(self.doc, "doc.mep.budget").data["words"])
        self.assertTrue(done.steps[0].data["lines"])
        self.assertEqual(len(self.doc._undo), steps)


class Elsewhere(unittest.TestCase):
    """What the small house does not have."""

    def setUp(self):
        i18n.set_language("pt")

    def test_no_networks(self):
        doc = Document()
        self.assertEqual(schedules.counts(doc)["mep_quantities"], 0)
        self.assertEqual((mb.rows(doc), mb.summary_rows(doc), mb.foot(doc), mb.total_words(doc)), ([], [], "", []))
        self.assertEqual(run(doc, "doc.mep.budget").data["words"], t("mep.data.bq_none"))

    def test_through_a_wall_a_slab_and_into_the_ground(self):
        doc = Document()
        P = lambda x, y, z=0.0: np.array((x, y, z))             # noqa: E731
        bim.add_wall_loop(doc, [P(0, 0), P(6, 0), P(6, 4), P(0, 4)], W15)
        bim.add_slab_outline(doc, [(0, 0), (6, 0), (6, 4), (0, 4)], 2.8, catalog.BY_KEY["laje_15"])
        spec = catalog.BY_KEY["agua_25"]
        pipe(doc, (-1, 2, 1.0), (1, 2, 1.0), spec)                      # through the wall
        pipe(doc, (3, 0.0, 1.0), (3, 0.0, 2.0), spec)                   # up inside the wall
        pipe(doc, (4, 2, 1.0), (4, 2, 4.0), spec)                       # through the slab
        pipe(doc, (-3, 1, -0.60), (-7, 1, -0.60), spec)                 # in the ground outside
        self.assertEqual(line(doc, "works", "PASSAGEM.LAJE").quantity, 1.0)
        self.assertEqual(line(doc, "works", "PASSAGEM.PAREDE").quantity, 1.0)
        self.assertAlmostEqual(line(doc, "works", "ROCO").quantity, 1.0, places=2)
        dug, sand = bq.trench(4.0, 25.0, 0.6 + 0.0125)
        self.assertAlmostEqual(line(doc, "works", "VALA").quantity, dug, places=1)
        self.assertAlmostEqual(line(doc, "works", "AREIA").quantity, sand, places=1)
        held = next(x for x in mb.read(doc).lines if x.code == "SUPORTES.TUBO")
        self.assertAlmostEqual(held.amount, 6.0)                        # (6 m out of the ground; none in it)

    def test_out_by_the_roof(self):
        from tests.test_mep_rain import house as roofed
        doc = roofed()
        for x, top in ((3.0, 6.0), (5.0, 2.0)):                 # (one goes out by the roof, the other stops under it)
            pipe(doc, (x, 3.5, 1.0), (x, 3.5, top), catalog.BY_KEY["agua_25"])
        self.assertEqual(line(doc, "works", "PASSAGEM.COBERTURA").quantity, 1.0)
        self.assertIsNone(line(doc, "works", "PASSAGEM.LAJE"))

    def test_the_wires(self):
        doc = small()
        run(doc, "doc.mep.electric.generate", {"conduits": True})
        drawn, wires = 0.0, {}
        for guid, _name in doc.ifc.circuits():
            r = doc.ifc.circuit_report(guid)
            if r["conduit"] > 0:
                wires[r["section"]] = wires.get(r["section"], 0.0) + 3 * r["conduit"]
                drawn += r["conduit"]
        self.assertGreater(drawn, 0.0)
        for section, metres in wires.items():
            self.assertGreaterEqual(line(doc, "power", "FIO.{:g}".format(section)).amount, metres - 0.01)
        conduit = sum(x.amount for x in mb.read(doc).lines if x.code.startswith("TUBO.VD."))
        self.assertGreater(conduit, 0.0)
        breakers = sum(x.amount for x in mb.read(doc).lines if x.code.startswith("DISJUNTOR."))
        self.assertEqual(breakers, len(doc.ifc.circuits()))
        outlets = sum(x.amount for x in mb.read(doc).lines if x.chapter == "power" and (x.code.startswith("TOMADA") or x.code.startswith("INTERRUPTOR")))
        self.assertEqual(line(doc, "power", "CAIXA.APARELHAGEM").quantity, outlets)
        self.assertEqual(line(doc, "tests", "ENSAIO.ELETRICO").quantity, 1.0)

    def test_the_gutters_and_the_chambers(self):
        doc = Document()
        P = lambda x, y: np.array((x, y, 2.8))                  # noqa: E731
        bim.add_gutter(doc, P(0, 0), P(6, 0), (0, -1, 0))
        bim.add_gutter(doc, P(0, 4), P(6, 4), (0, 1, 0))
        lengths = [float(np.linalg.norm((b - a)[:2])) for _g, a, b, *_ends in doc.ifc.gutter_lines()]
        self.assertTrue(lengths)
        found = [x for x in mb.read(doc).lines if x.code.startswith("CALHA.")]
        self.assertAlmostEqual(sum(x.amount for x in found), sum(lengths), places=2)
        self.assertAlmostEqual(line(doc, "yearly", "ANUAL.CALHAS").amount, sum(lengths), places=2)
        bim.set_gutter(doc, doc.ifc.gutter_lines()[0][0], shape="meia_cana")
        codes = [x.code for x in mb.read(doc).lines if x.code.startswith("CALHA.")]
        self.assertEqual((len(codes), sum(c.startswith("CALHA.MEIA-CANA.") for c in codes)), (2, 1))

    def test_the_alternatives_cost(self):
        doc = served()
        plain = mo.compare(doc, "all", SIDES)
        self.assertFalse(plain.costed)
        self.assertIn(t("mep.opt.unknown"), words.notes(plain))
        run(doc, "doc.mep.budget.price", {"element": "SANITA", "part": "material", "price": "100"})
        told = mo.compare(doc, "all", SIDES)                    # (prices, but none of the pipes': nothing to compare, and it says what is missing)
        self.assertFalse(told.costed)
        self.assertTrue(told.unpriced and any(told.unpriced[0].words in x for x in words.notes(told)))
        every = {"TUBO.{}.{}".format(what, mm): [mm / 10.0, 1.0] for what in ("MULTI", "PVC") for mm in (16, 20, 25, 32, 40, 50, 63, 75, 90, 100, 110, 125, 160)}
        run(doc, "doc.mep.budget.prices", {"prices": every})
        steps, before = len(doc._undo), mb.data(doc)
        found = mo.compare(doc, "all", SIDES)
        self.assertEqual((len(doc._undo), mb.data(doc)), (steps, before))
        self.assertTrue(found.costed)
        self.assertTrue(all(a.made.cost > 0 for a in found.cards))
        self.assertEqual(found.best.profiles, plain.best.profiles)                 # (what is recommended does not look at the cost)
        now = found.now.made
        pipes = sum(bq.cents(x.line.quantity * (x.material + x.labour)) for x in now.bill if x.line.code.startswith("TUBO."))
        self.assertAlmostEqual(now.cost, pipes, places=1)
        self.assertFalse(any(x.line.code.startswith("TERMOACUMULADOR") for x in now.bill))
        self.assertIn(t("mep.opt.cost_note"), words.notes(found))
        self.assertNotIn(t("mep.opt.unknown"), words.notes(found))
        self.assertTrue(any(line_.startswith(t("mep.opt.cost", v="")[:10]) for line_ in words.numbers(now)))
        said = run(doc, "doc.mep.alternatives", SIDES).data
        self.assertNotIn("cost", said["not_judged"])
        self.assertTrue(all(a["cost"] > 0 for a in said["alternatives"]))


class Typed(unittest.TestCase):
    """The table the prices are typed in."""

    def setUp(self):
        from PySide6 import QtWidgets
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        i18n.set_language("pt")
        from arqbim.ui import schedules as ui
        self.ui, self.doc = ui, served()
        self.panel, self.said = ui.SchedulesPanel(None), []
        self.panel.on_message = lambda text, warning=True: self.said.append((text, warning))
        self.doc.subscribe(self._changed)
        self.panel.doc = self.doc
        self.panel.resize(1200, 600)
        self.panel.show()
        self.panel.show_ref("mep_quantities")

    def _changed(self, changed, removed):
        if self.panel.wants(changed, removed):
            self.panel.refresh()

    def tearDown(self):
        self.panel.close()
        self.panel.deleteLater()
        self.settle()

    def settle(self):
        for _k in range(6):                                     # (a commit is told by one event, its command runs by another)
            self.app.processEvents()

    def cell(self, article, column):
        table, columns = self.panel.table, self.panel._columns
        row = next(r for r in range(table.rowCount()) if table.item(r, columns.index("article")).text() == article)
        return table.item(row, columns.index(column))

    def test_typed_and_kept(self):
        self.assertIn(t("mep.bq.foot_hint"), self.panel.totals.text())
        self.assertEqual(self.panel.act_grouped.text(), t("mep.bq.by_chapter"))
        self.cell("SANITA", "price_material").setText("120,5")
        self.settle()
        self.assertEqual(mb.data(self.doc)["prices"], {"SANITA": [120.5, None]})
        self.assertEqual(self.cell("SANITA", "price_material").text(), "120,50")
        self.assertEqual(self.cell("SANITA", "line_cost").text(), "120,50")
        self.assertIn(mb.money(self.doc, 120.5), self.panel.totals.text())
        self.assertEqual(self.said, [])                         # (seen in the table: nothing over it)
        self.cell("SANITA", "price_material").setText("caro")
        self.settle()
        self.assertTrue(self.said[-1][1])
        self.assertEqual(self.cell("SANITA", "price_material").text(), "120,50")
        self.cell("SANITA", "price_material").setText("")
        self.settle()
        self.assertEqual(mb.data(self.doc)["prices"], {})

    def test_enter_goes_to_the_next_article(self):
        from PySide6 import QtCore
        from PySide6.QtTest import QTest
        table = self.panel.table
        item = self.cell("LAVATORIO", "price_material")
        row, column = item.row(), item.column()
        for k, typed in enumerate(("10", "20")):
            table.setCurrentCell(row + k, column)
            table.editItem(table.item(row + k, column))
            editor = table.indexWidget(table.currentIndex())
            editor.selectAll()
            QTest.keyClicks(editor, typed)
            QTest.keyClick(editor, QtCore.Qt.Key.Key_Return)
            self.settle()
            self.assertEqual((table.currentRow(), table.currentColumn()), (row + k + 1, column))
        prices = mb.data(self.doc)["prices"]
        self.assertEqual(prices["LAVATORIO"], [10.0, None])
        self.assertEqual(len(prices), 2)

    def test_enter_is_not_lost_when_the_table_is_made_again(self):
        """On a slow computer the table is made again between the key and the writing of the cell."""
        from PySide6 import QtCore
        from PySide6.QtTest import QTest
        table = self.panel.table
        item = self.cell("LAVATORIO", "price_material")
        row, column = item.row(), item.column()
        table.setCurrentCell(row, column)
        table.editItem(item)
        editor = table.indexWidget(table.currentIndex())
        QTest.keyClicks(editor, "10")
        QTest.keyClick(editor, QtCore.Qt.Key.Key_Return)
        self.panel.refresh()
        self.settle()
        self.assertEqual(mb.data(self.doc)["prices"], {"LAVATORIO": [10.0, None]})
        self.assertEqual((table.currentRow(), table.currentColumn()), (row + 1, column))
        self.assertIsNone(table.indexWidget(table.currentIndex()))
        table.editItem(table.item(row + 1, column))             # (opened with the mouse after an Enter: it stays open)
        self.panel.refresh()
        self.settle()
        self.assertIsNotNone(table.indexWidget(table.currentIndex()))
        self.assertEqual(len(mb.data(self.doc)["prices"]), 1)

    def test_tab_goes_on_to_the_labour(self):
        """What is being typed in the next cell is not lost when the table is made again for the price before it."""
        from PySide6 import QtCore
        from PySide6.QtTest import QTest
        table = self.panel.table
        item = self.cell("SANITA", "price_material")
        row, column = item.row(), item.column()
        table.setCurrentCell(row, column)
        table.editItem(item)
        editor = table.indexWidget(table.currentIndex())
        QTest.keyClicks(editor, "10")
        QTest.keyClick(editor, QtCore.Qt.Key.Key_Tab)
        editor = table.indexWidget(table.currentIndex())
        self.assertIsNotNone(editor)
        QTest.keyClicks(editor, "2")                            # (before the first price is in)
        self.settle()
        self.assertEqual((table.currentRow(), table.currentColumn()), (row, column + 1))
        editor = table.indexWidget(table.currentIndex())
        self.assertEqual(editor.text(), "2")
        QTest.keyClicks(editor, "5")
        QTest.keyClick(editor, QtCore.Qt.Key.Key_Return)
        self.settle()
        self.assertEqual(mb.data(self.doc)["prices"]["SANITA"], [10.0, 25.0])
        self.assertEqual((table.currentRow(), table.currentColumn()), (row + 1, column + 1))

    def test_a_line_is_its_elements(self):
        chosen = []
        self.panel.on_select = chosen.append
        item = self.cell("LAVATORIO", "article")
        self.panel.table.selectRow(item.row())
        self.settle()
        self.assertEqual(len(chosen[-1]), 1)
        self.assertEqual(self.doc.ifc.fixture_params(chosen[-1][0])["kind"], "basin")
        self.panel.show_selection([o.id for o in self.doc.objects.values() if o.is_bim and self.doc.ifc.kind_of(o.id) == "fixture"
                                   and self.doc.ifc.fixture_params(o.id)["kind"] == "wc"])
        rows = {i.row() for i in self.panel.table.selectedItems()}
        self.assertEqual(rows, {self.cell("SANITA", "article").row()})

    def test_the_percentages_and_the_chapters(self):
        self.cell("SANITA", "price_material").setText("100")
        self.settle()
        self.panel.grouped.setChecked(True)
        self.assertEqual(self.panel.table.horizontalHeaderItem(0).text(), t("sched.col.chapter_name"))
        self.panel.show_ref("mep_budget")                       # (a line a chapter already, whatever is asked of the others)
        self.assertTrue(self.panel.grouped.isHidden())
        self.assertEqual(self.panel._columns[0], "designation")
        table, columns = self.panel.table, self.panel._columns
        row = next(r for r in range(table.rowCount()) if table.item(r, 0).text() == t("mep.bq.rate.vat"))
        table.item(row, columns.index("percent")).setText("23")
        self.settle()
        self.assertEqual(mb.data(self.doc)["rates"], {"vat": 23.0})
        self.assertEqual(table.item(row + 1, columns.index("sum_cost")).text(), "123,00")
        self.assertIn(("action", self.panel.act_prices), self.panel.context_items())
        self.assertNotIn(("action", self.panel.act_grouped), self.panel.context_items())

    def test_a_letter_is_written_in_the_cell(self):
        """It is not the window's shortcut («C» left the table for a view) — where nothing can be written, it is."""
        from PySide6 import QtCore, QtGui
        table, key = self.panel.table, QtCore.Qt.Key.Key_C
        for column, held, mine in (("price_material", QtCore.Qt.KeyboardModifier.NoModifier, True), ("article", QtCore.Qt.KeyboardModifier.NoModifier, False),
                                   ("price_material", QtCore.Qt.KeyboardModifier.ControlModifier, False)):
            table.setCurrentItem(self.cell("SANITA", column))
            event = QtGui.QKeyEvent(QtCore.QEvent.Type.ShortcutOverride, key, held, "c")
            event.ignore()
            self.app.sendEvent(table, event)
            self.assertEqual(event.isAccepted(), mine, (column, held))

    def test_the_list_of_the_tables(self):
        from arqbim.ui.tables_panel import TablesPanel
        other = served()
        side = TablesPanel(None)
        side.show_document(other)
        self.assertEqual(side.item_for("mep_quantities").text(0), t("sched.cat.mep_quantities"))
        n = len(mb.rows(other))                                 # (its table opened)
        side.mark("mep_quantities")
        self.assertEqual(side.item_for("mep_quantities").text(0), "{} ({})".format(t("sched.cat.mep_quantities"), n))
        self.assertEqual(side.item_for("mep_budget").text(0), "{} ({})".format(t("sched.cat.mep_budget"), len(mb.summary_rows(other))))
        side.deleteLater()

    def test_prices_brought(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "precos.csv")
            with open(path, "w", encoding="utf-8-sig") as f:
                f.write("Artigo;Material (por unidade);Mão de obra (por unidade)\nSANITA;120,50;40\nTUBO.X;caro;\n")
            self.assertTrue(self.panel.bring_prices(path).ok)
            self.assertEqual(mb.data(self.doc)["prices"], {"SANITA": [120.5, 40.0]})
            self.assertEqual(self.cell("SANITA", "line_cost").text(), "160,50")
            with open(path, "w", encoding="utf-8") as f:
                f.write("a;b\n1;2\n")
            self.assertIsNone(self.panel.bring_prices(path))
            self.assertTrue(self.said[-1][1])

    def test_a_table_of_the_projects_own(self):
        self.panel.on_defs = lambda defs, label=None: self.doc.execute(schedules.SetScheduleDefs(self.doc.schedule_defs, defs, label or "x"))
        self.assertIsNotNone(self.panel.make_own())
        columns = self.panel._columns
        item = next(self.panel.table.item(r, columns.index("price_material")) for r in range(self.panel.table.rowCount())
                    if self.panel.table.item(r, columns.index("article")).text() == "SANITA")
        item.setText("75")
        self.settle()
        self.assertEqual(mb.data(self.doc)["prices"], {"SANITA": [75.0, None]})
        texts_ = [self.panel.table.item(r, columns.index("line_cost")).text() for r in range(self.panel.table.rowCount())]
        self.assertIn("75,00", texts_)


class Words(unittest.TestCase):

    def test_every_word_is_there(self):
        for c in bq.CHAPTERS:
            self.assertIn("mep.bq.ch." + c, texts.STRINGS)
        for key in bq.RATES:
            self.assertIn("mep.bq.rate." + key, texts.STRINGS)
        for what in mb.JOINED + ("OUTRAS",):
            self.assertIn("mep.bq.joints." + what.lower(), texts.STRINGS)
        for category in ("mep_quantities", "mep_budget"):
            self.assertTrue(i18n.has("sched.cat." + category))
            for c in schedules.CATEGORIES[category][1]:
                self.assertTrue(i18n.has("sched.col." + c), c)
        with open(mb.__file__, encoding="utf-8") as f:
            source = f.read()
        for key in re.findall(r't\("(mep\.[a-z_.]+[a-z_])"', source):
            self.assertTrue(i18n.has(key), key)
        for name in ("wires", "boxes", "pipes", "pits", "walls", "closing"):
            self.assertTrue(hasattr(mb._Reader, name))

    def test_both_languages_ask_for_the_same(self):
        for key, (pt, en) in texts.STRINGS.items():
            if key.startswith(("mep.bq.", "mep.data.bq", "sched.col.", "sched.cat.")):
                self.assertEqual(sorted(re.findall(r"{(\w+)", pt)), sorted(re.findall(r"{(\w+)", en)), key)

    def test_the_codes_are_the_same_in_english(self):
        i18n.set_language("pt")
        doc = served()
        mine = [x.code for x in mb.read(doc).lines]
        try:
            i18n.set_language("en")
            theirs = [x.code for x in mb.read(doc).lines]
            self.assertEqual(theirs, mine)
            self.assertEqual(next(x.words for x in mb.read(doc).lines if x.code == "SANITA"), t("fixture.wc"))
        finally:
            i18n.set_language("pt")
        self.assertEqual(json.loads(json.dumps(mine)), mine)


if __name__ == "__main__":
    unittest.main()
