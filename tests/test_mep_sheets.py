"""(0.732) The networks' drawings on sheets — doc.mep.sheets —, and how they are drawn — doc.mep.look.

Run from the project folder: python -m unittest tests.test_mep_sheets
"""

import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from arqbim import i18n  # noqa: E402
from arqbim.core.automation import native  # noqa: E402
from arqbim.core.mep import drawn as dw  # noqa: E402
from arqbim.model import automation, bim, commands, drawings, sheets  # noqa: E402
from arqbim.model import mep_drawings as md  # noqa: E402
from arqbim.model.mep_cuts import scale_of  # noqa: E402
from arqbim.model.document import Document  # noqa: E402
from tests.test_mep_drawings import Base, made, said  # noqa: E402
from tests.test_mep_water import house, run  # noqa: E402

RUN = "doc.mep.sheets"
LOOK = "doc.mep.look"


def on_sheets(doc):
    """[(kind, ref)] of what is on the sheets, the networks' drawings by their parent."""
    details = {d.uid: tuple(d.parent[:2]) for d in doc.details}
    return [details[v.ref] if v.kind == "detail" else (v.kind, v.ref) for s in doc.sheets for v in s.views]


def outside(doc, sheet):
    """[ref] of the views of a sheet that go out of the room it has for them."""
    found = [drawings.of_view(doc, v.kind, v.ref, "x") for v in sheet.views]
    left, top, w, h = sheets.view_area(sheet)
    out = []
    for frame in sheets.layout(sheet, [sheets.extent(x) if x is not None else None for x in found]):
        if frame is None:
            continue
        x, y, fw, fh = frame.rect()
        if x < left - 0.5 or y < top - 0.5 or x + fw > left + w + 0.5 or y + fh > top + h + 0.5:
            out.append((sheet.name, frame.placed.ref))
    return out


class OnSheets(Base):
    def test_everything_once_inside_its_paper(self):
        data = run(self.doc, RUN).data
        there = on_sheets(self.doc)
        views = [v for v in md.views(self.doc) if not v[1].startswith("vents")]
        self.assertEqual(sorted(x for x in there if x[0] in md.KINDS), sorted(views))
        self.assertEqual({x for x in there if x[0] not in md.KINDS},
                         {("schedule", "water"), ("schedule", "drains"), ("schedule", "circuits"), ("unifilar", "")})
        self.assertEqual(len(there), len(set(there)))
        self.assertEqual([s["uid"] for s in data["sheets"]], [s.uid for s in self.doc.sheets])
        self.assertEqual(len({s.name for s in self.doc.sheets}), len(self.doc.sheets))
        for sheet in self.doc.sheets:
            self.assertEqual(outside(self.doc, sheet), [])
        self.assertEqual((data["scale"], data["paper"]), (100, "A3"))
        self.assertTrue(data["words"].startswith(": {} folhas feitas".format(len(self.doc.sheets))), data["words"])

    def test_the_preview_says_the_same_and_makes_nothing(self):
        before = run(self.doc, RUN, preview=True).data
        self.assertEqual(self.doc.sheets, [])
        self.assertTrue(before["would_change"])
        self.assertEqual(before["lines"], run(self.doc, RUN).data["lines"])

    def test_one_undo_step_and_nothing_the_second_time(self):
        run(self.doc, RUN)
        n, mark = len(self.doc.sheets), self.doc.undo_mark()
        again = run(self.doc, RUN).data
        self.assertEqual((again["settled"], len(self.doc.sheets), self.doc.undo_mark()), (False, n, mark))
        self.assertFalse(run(self.doc, RUN, preview=True).data["would_change"])
        self.doc.undo()
        self.assertEqual((self.doc.sheets, [d for d in self.doc.details if d.parent[0] in md.KINDS]), ([], []))
        self.doc.redo()
        self.assertEqual(len(self.doc.sheets), n)

    def test_by_parts(self):
        run(self.doc, RUN, {"what": "water", "drawings": "plans", "tables": False})
        self.assertEqual({x[1].partition("|")[0] for x in on_sheets(self.doc)}, {"cold", "hot"})
        self.assertEqual({x[0] for x in on_sheets(self.doc)}, {md.PLAN})
        run(self.doc, RUN, {"what": "drains", "vents": True})
        there = on_sheets(self.doc)
        self.assertIn("vents", {x[1].partition("|")[0] for x in there})
        self.assertIn(("schedule", "drains"), there)
        self.assertNotIn(("schedule", "water"), there)
        run(self.doc, RUN)
        there = on_sheets(self.doc)
        self.assertEqual(len(there), len(set(there)))
        self.assertIn((md.SCHEME, "cold"), there)

    def test_the_architects_sheets_are_left_as_they_are(self):
        run(self.doc, RUN, {"what": "water"})
        mine, his = self.doc.sheets[0], self.doc.sheets[1]
        his.name = "A minha folha"
        self.doc.sheets.append(sheets.Sheet("Plantas", "A2", [sheets.Placed("plan", self.low, 100)]))
        run(self.doc, RUN, {"what": "water", "again": True})
        uids = [s.uid for s in self.doc.sheets]
        self.assertNotIn(mine.uid, uids)                                        # (made again)
        self.assertIn(his.uid, uids)
        self.assertEqual([s.name for s in self.doc.sheets].count("Plantas"), 1)
        there = on_sheets(self.doc)
        self.assertEqual(len(there), len(set(there)))

    def test_a_sheet_somebody_added_to_is_not_made_again(self):
        run(self.doc, RUN, {"what": "water"})
        sheet = self.doc.sheets[0]
        sheet.views.append(sheets.Placed("plan", self.low, 100))
        run(self.doc, RUN, {"what": "water", "again": True})
        self.assertIn(sheet.uid, [s.uid for s in self.doc.sheets])

    def test_scale_and_paper_asked_for(self):
        run(self.doc, RUN, {"what": "water", "scale": "50"})
        plans = [d for d in self.doc.details if d.parent[0] == md.PLAN]
        self.assertEqual({d.scale for d in plans}, {50})
        for sheet in self.doc.sheets:
            self.assertEqual(outside(self.doc, sheet), [])
        self.doc.undo()
        run(self.doc, RUN, {"what": "water", "paper": "A1"})
        self.assertEqual({s.paper for s in self.doc.sheets}, {"A1"})
        self.doc.undo()
        data = run(self.doc, RUN, {"what": "all", "drawings": "plans", "paper": "A4", "scale": "20", "tables": False}).data
        self.assertTrue(any(s["paper"] != "A4" for s in data["sheets"]))        # (what does not go on it gets a larger one, and it is said)
        self.assertTrue(any("Não cabem em A4" in line for line in data["lines"]), data["lines"])

    def test_what_is_no_longer_there_goes_from_the_sheets(self):
        run(self.doc, RUN)
        run(self.doc, "doc.mep.water.clear", {"everything": True})
        gone = {v for v in on_sheets(self.doc)} - set(md.views(self.doc)) - {("schedule", k) for k in ("water", "drains", "circuits")} - {("unifilar", "")}
        self.assertTrue(gone)
        for sheet in self.doc.sheets:                                           # (a drawing of nothing breaks no sheet)
            outside(self.doc, sheet)
        would = run(self.doc, RUN, preview=True).data
        self.assertTrue(would["would_change"])
        run(self.doc, RUN)
        there = {x for x in on_sheets(self.doc) if x[0] in md.KINDS}
        self.assertLessEqual(there, set(md.views(self.doc)))
        self.assertTrue(all(s.views for s in self.doc.sheets))
        self.assertEqual({d.uid for d in self.doc.details if d.parent[0] in md.KINDS},
                         {v.ref for s in self.doc.sheets for v in s.views if v.kind == "detail"})

    def test_no_table_of_what_nobody_worked_out(self):
        doc = house()
        run(doc, "doc.mep.water.generate", {"what": "water", "water_side": "down", "sewer_side": "down"})
        run(doc, RUN)
        kinds = {x for x in on_sheets(doc) if x[0] not in md.KINDS}
        self.assertEqual({k for k in kinds if k != ("schedule", "water")}, set())

    def test_nothing_to_draw_is_said_and_makes_nothing(self):
        for doc in (Document(), house()):
            mark = doc.undo_mark()
            data = run(doc, RUN).data
            self.assertEqual((data["sheets"], doc.sheets, doc.undo_mark()), ([], [], mark))
            self.assertIn("ainda não há redes", data["words"])
            self.assertFalse(run(doc, RUN, preview=True).data["would_change"])

    def test_follows_the_model_with_no_new_sheets(self):
        run(self.doc, RUN, {"what": "water"})
        n = len(self.doc.sheets)
        view = next(d for d in self.doc.details if tuple(d.parent[:2]) == (md.PLAN, "cold|" + self.low))
        before = len(drawings.of_view(self.doc, "detail", view.uid, view.name).net.lines)
        self.doc.active_storey = self.low
        bim.add_fixture(self.doc, np.array((2.92, 1.8, 0.0)), "basin", 90.0)
        run(self.doc, "doc.mep.update")
        drawing = drawings.of_view(self.doc, "detail", view.uid, view.name)
        self.assertNotEqual(len(drawing.net.lines), before)
        self.assertEqual(sum(1 for one in drawing.net.labels if one.lines == ("Lv",)), 2)
        self.assertFalse(run(self.doc, RUN, {"what": "water"}).data["settled"])
        self.assertEqual(len(self.doc.sheets), n)

    def test_saved_and_opened_again(self):
        run(self.doc, RUN)
        run(self.doc, LOOK, {"network": "cold", "colour": "purple"})
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "x.ifc")
            self.doc.save(path)
            other = Document()
            other.open(path)
            self.assertEqual([(s.name, s.paper, len(s.views)) for s in other.sheets], [(s.name, s.paper, len(s.views)) for s in self.doc.sheets])
            self.assertEqual(sorted(on_sheets(other)), sorted(on_sheets(self.doc)))
            for sheet in other.sheets:
                self.assertEqual(outside(other, sheet), [])
            self.assertEqual(md.look(other), md.look(self.doc))
            for kind, ref in md.views(self.doc):
                one, two = drawings.of_view(self.doc, kind, ref, "x"), drawings.of_view(other, kind, ref, "x")
                self.assertEqual(sorted(said(one)), sorted(said(two)), (kind, ref))
            self.assertFalse(run(other, RUN).data["settled"])

    def test_in_english(self):
        i18n.set_language("en")
        data = run(self.doc, RUN).data
        words = " ".join([data["words"], *data["lines"], *(s.name for s in self.doc.sheets), *(d.name for d in self.doc.details)])
        for bad in ("Planta", "planta", "Água", "folha", "Esquema", "mep.", "{"):
            self.assertNotIn(bad, words)

    def test_the_sheets_go_to_pdf(self):
        from PySide6 import QtWidgets
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        from arqbim.ui import pdf
        run(self.doc, RUN, {"what": "water"})
        block = {k: "" for k in ("project", "title", "number", "owner", "address", "author", "phase")}
        block.update(extra=[], revisions=[], revision="", count="")
        pages = []
        for sheet in self.doc.sheets:
            views = [drawings.of_view(self.doc, v.kind, v.ref, "x") for v in sheet.views]
            frames = sheets.layout(sheet, [sheets.extent(d) for d in views])
            pages.append((sheet, [(d, f, "x") for d, f in zip(views, frames)], block))
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "x.pdf")
            pdf.write_sheets(path, pages)
            with open(path, "rb") as f:
                self.assertEqual(f.read().count(b"/Type /Page\n"), len(pages))


class Looks(Base):
    """How they are drawn: colours, lines, letters, kept in the project."""

    def styles(self, which="cold", storey=None):
        return self.view(md.PLAN, which + "|" + (storey or self.low)).net.styles[which]

    def look(self, **params):
        return commands.run(self.doc, LOOK, params)

    def test_a_colour_a_line_and_the_letters(self):
        run(self.doc, LOOK, {"network": "cold", "colour": "green"})
        self.assertEqual(self.styles().colour, "#2e7d32")
        run(self.doc, LOOK, {"network": "cold", "colour": "#102030", "line": "dashed"})
        self.assertEqual((self.styles().colour, self.styles().dash), ("#102030", "dashed"))
        self.assertTrue(any(word.startswith("AF") for word in said(self.view(md.PLAN, "cold|" + self.low))))
        run(self.doc, LOOK, {"network": "cold", "letters": "F"})
        words = said(self.view(md.PLAN, "cold|" + self.low))
        self.assertTrue(any(w[0] == "F" and w[1:].isdigit() for w in words), words)
        self.assertFalse(any(w.startswith("AF") for w in words), words)
        self.assertIn("Fn: coluna de água fria", [x.text for x in self.view(md.PLAN, "cold|" + self.low).net.legend])
        self.assertEqual(self.styles("hot").colour, md.STYLES["hot"][0])        # (the others as they were)

    def test_all_black_and_thicker(self):
        thin = max(one.pen for one in self.view(md.PLAN, "cold|" + self.low).net.lines)
        run(self.doc, LOOK, {"ink": "black", "weight": "thick"})
        for kind, ref in md.views(self.doc):
            net = self.view(kind, ref).net
            self.assertEqual({s.colour for s in net.styles.values()}, {"#000000"}, ref)
        self.assertGreater(max(one.pen for one in self.view(md.PLAN, "cold|" + self.low).net.lines), thin)
        run(self.doc, LOOK, {"ink": "colour"})
        self.assertEqual(self.styles().colour, md.STYLES["cold"][0])

    def test_one_undo_step_nothing_the_second_time_and_back_as_usual(self):
        mark = self.doc.undo_mark()
        self.assertFalse(self.look(network="cold", colour="blue").data["settled"])              # (it is so already)
        self.assertEqual(self.doc.undo_mark(), mark)
        run(self.doc, LOOK, {"network": "hot", "colour": "orange"})
        self.doc.undo()
        self.assertEqual((self.doc.undo_mark(), self.styles("hot").colour), (mark, md.STYLES["hot"][0]))
        self.doc.redo()
        self.assertEqual(self.styles("hot").colour, "#d35400")
        data = run(self.doc, LOOK, {"reset": True, "ink": "black"}).data        # (found in the window: the form keeps what was chosen before)
        self.assertEqual((data["settled"], md.look(self.doc)), (True, md.clean({})))
        self.assertIn("não conta", data["lines"][0])

    def test_the_preview_changes_nothing(self):
        data = run(self.doc, LOOK, {"network": "cold", "colour": "red"}, preview=True).data
        self.assertTrue(data["would_change"])
        self.assertIn("Água fria: vermelho", " ".join(data["lines"]))
        self.assertEqual(self.styles().colour, md.STYLES["cold"][0])

    def test_what_cannot_be(self):
        for params in ({"colour": "green"}, {"line": "dashed"}, {"letters": "X"}, {"network": "cold", "colour": "verde"},
                       {"network": "cold", "colour": "#12"}, {"network": "cold", "letters": "A1"}, {"network": "power", "letters": "E"},
                       {"network": "cold", "letters": "AQ"}, {"network": "cold", "letters": "d"}):
            result = self.look(**params)
            self.assertFalse(result.ok, params)
            self.assertNotIn("mep.", result.message, params)
        self.assertEqual(md.look(self.doc), md.clean({}))

    def test_a_look_that_cannot_be_read_is_as_usual(self):
        from arqbim.model import mep
        from arqbim.model.document import IfcCommand
        for bad in ("", "null", "[]", "3", "{", '{"colours": {"cold": "azul", "outra": "#000000"}, "dashes": 3, "letters": {"hot": "??"}, "weight": 9, "black": "s"}'):
            self.doc.execute(IfcCommand("x", lambda ifc: ifc._set_params(mep._building(ifc), {md.STAMP: bad}), plan=False))
            self.assertEqual(md.look(self.doc), md.clean({}), bad)
            self.assertIsNotNone(self.view(md.PLAN, "cold|" + self.low))


class Automations(Base):
    def test_from_the_library(self):
        for slug, inputs, name in (("folhas_redes", {"what": "water"}, RUN), ("aspeto_redes", {"ink": "black"}, LOOK)):
            flow = native.get(slug, "pt")
            self.assertEqual(flow.commands(), [name])
            done = automation.run(self.doc, flow, inputs, automation.context_of(self.doc))
            self.assertTrue(done.ok, getattr(done, "message", ""))
        self.assertGreater(len(self.doc.sheets), 0)
        self.assertTrue(md.look(self.doc)["black"])

    def test_every_choice_of_the_form_is_one_the_command_takes(self):
        for slug, name in (("folhas_redes", RUN), ("aspeto_redes", LOOK)):
            flow, params = native.get(slug, "pt"), commands.get(name).params
            for key, prop in flow.inputs.items():
                for value in prop.get("enum", ()):
                    if params[key].get("enum"):
                        self.assertIn(value, params[key]["enum"], (slug, key))


class Laid(unittest.TestCase):
    def test_the_words_left_out_are_few_and_told(self):
        doc = made()
        for kind, ref in md.views(doc):
            drawing = drawings.of_view(doc, kind, ref, "x")
            laid = dw.on_paper(drawing.net, drawing.net_place, scale_of(kind) / 1000.0)
            self.assertLessEqual(laid[0].left, 2, (kind, ref))
            if laid[0].left:
                self.assertIn(str(laid[0].left), " ".join(w.text for w in laid[1].words))


if __name__ == "__main__":
    unittest.main()
