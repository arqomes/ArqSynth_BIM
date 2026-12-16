"""0.720 — AutoVisualSchedule: the fichas' models (pedido §15). The twelve given models are well made; a map made with
one lays each ficha out by it (each view in its box, the table at the level the model asks, the header with the logo's
place, the dynamic texts filled with the piece's real values, the code's symbol, signatures, the fields of its own —
filled in by hand in «Completar ficha»); the boxes kept when the project is saved and read again; back to no model, the
fichas as before, nothing doubled; a model of the office's kept in the suite's folder and used; an unknown model said;
two maps of one purpose keep their own sheets."""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from visual_scene import scene  # noqa: E402

from arqbim import i18n  # noqa: E402
from arqbim.core.visual import models as vm  # noqa: E402
from arqbim.model import commands, drawings, sheets as sheets_model, visual_models, visual_schedule as vs  # noqa: E402


def run(doc, command, params=None):
    result = commands.run(doc, command, params or {})
    assert result.ok, result.message
    return result


def words_of(drawing):
    return [a[3] for a in drawing.annotations]


class _Base(unittest.TestCase):

    def setUp(self):
        from PySide6 import QtWidgets
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        i18n.set_language("pt")
        self._before = os.environ.get("ARQSYNTH_HOME")
        self._home = tempfile.TemporaryDirectory(prefix="arqsynth_visual_models_")
        os.environ["ARQSYNTH_HOME"] = self._home.name
        self.doc, self.tops, _rooms = scene()

    def tearDown(self):
        self.doc.modified = False
        if self._before is None:
            os.environ.pop("ARQSYNTH_HOME", None)
        else:
            os.environ["ARQSYNTH_HOME"] = self._before
        self._home.cleanup()


class Models(_Base):

    def test_the_given_models(self):
        """§15: the twelve the request names, each well made (blocks of known kinds, inside the sheet)."""
        self.assertEqual(len(vm.BUILTIN), 12)
        for key in ("catalogo_comercial", "apresentacao_cliente", "consulta_precos", "mapa_carpintarias",
                    "mapa_serralharias", "mapa_bancadas", "mapa_vaos", "ficha_tecnica", "ficha_fabrico",
                    "ficha_instalacao", "mapa_manutencao", "personalizado"):
            model = vm.check(vm.get(key))
            kinds = {b["kind"] for b in model["blocks"]}
            self.assertIn("view", kinds, key)
            self.assertIn("logo", kinds, key)
        self.assertEqual(vm.filled("{code} — {description} {nada}", {"code": "BC-001", "description": "Bancada"}),
                         "BC-001 — Bancada")
        with self.assertRaises(ValueError):
            vm.check({"blocks": [{"kind": "text", "text": "x", "box": [0.8, 0.0, 0.5, 0.1]}]})   # (out of the sheet)
        self.assertEqual(vm.load(vm.dump(vm.get("mapa_vaos")))["blocks"], vm.get("mapa_vaos")["blocks"])

    def test_a_fabrication_ficha_by_its_model(self):
        doc = self.doc
        r = run(doc, "doc.visual.map", {"category": "bancada", "purpose": "fabrication", "model": "ficha_fabrico"})
        key = r.data["key"]
        sheet = vs.sheets_of(doc, key)[1]
        kinds = [(v.kind, v.ref.split("|")[-1], v.box) for v in sheet.views]
        self.assertEqual([k[1] for k in kinds if k[0] == vs.KIND_VIEW], ["iso", "plan", "front", "side"])
        self.assertTrue(all(box is not None for _k, _v, box in kinds))
        # laid out: each view inside its box of the drawing area
        pages = vs.pages(doc, [sheet])
        _sheet, placed, _texts = pages[0]
        left, top, width, height = sheets_model.view_area(sheet)
        for (d, f, _label), view in zip(placed, [v for v in sheet.views]):
            bx, by, bw, bh = view.box
            x, y, w, h = f.rect()
            self.assertGreaterEqual(x + 0.5, left + bx * width, view.ref)
            self.assertLessEqual(x + w, left + (bx + bw) * width + 0.5, view.ref)
            self.assertGreaterEqual(y + 0.5, top + by * height, view.ref)
        code = sheet.views[0].ref.split("|")[1]
        texts = drawings.of_view(doc, vs.KIND_MODEL, vs.ref(key, code), "")
        words = words_of(texts)
        self.assertTrue(texts.unscaled)
        self.assertTrue(any(w.startswith("Ficha de fabrico — " + code + " Bancada") for w in words), words)
        self.assertIn(code, words)                                          # (its symbol)
        for role in ("Desenhou", "Verificou", "Aprovou", "Revisões", "Observações", "[logótipo]"):
            self.assertIn(role, words)
        self.assertTrue(any(w.startswith("Não está pronto para fabrico") for w in words), words)
        self.assertEqual(vs.label(doc, vs.KIND_MODEL, vs.ref(key, code)), "")
        table = drawings.of_view(doc, vs.KIND_CARD, vs.ref(key, code), "")
        self.assertIn("Nível: 4", table.totals)
        self.assertTrue(any(row[0] == "Tolerâncias" for row in table.rows))
        self.assertFalse(any(row[0] == "Observações" for row in table.rows))   # (in the model's own box)
        # kept when the project is saved and read again
        again = sheets_model.from_dict(json.loads(json.dumps(sheets_model.to_dict(sheet))))
        self.assertEqual([v.box for v in again.views], [v.box for v in sheet.views])
        # back to the fichas as before: the same sheets, their views without boxes
        count = len(doc.sheets)
        run(doc, "doc.visual.map", {"category": "bancada", "purpose": "fabrication"})
        sheet = vs.sheets_of(doc, key)[1]
        self.assertEqual(len(doc.sheets), count)
        self.assertTrue(all(v.box is None for v in sheet.views))
        self.assertEqual(sheet.views[-1].kind, vs.KIND_CARD)

    def test_fields_of_its_own_and_two_maps(self):
        doc = self.doc
        a = run(doc, "doc.visual.map", {"category": "bancada", "purpose": "supplier", "name": "precos",
                                        "model": "consulta_precos"})
        b = run(doc, "doc.visual.map", {"category": "bancada", "purpose": "supplier", "name": "catalogo",
                                        "model": "catalogo_comercial"})
        sa, sb = vs.sheets_of(doc, a.data["key"]), vs.sheets_of(doc, b.data["key"])
        self.assertEqual(len(sb), len(b.data["groups"]) + 1)
        self.assertFalse({s.uid for s in sa} & {s.uid for s in sb})        # (each map its own fichas)
        code = a.data["groups"][0]
        run(doc, "doc.visual.set", {"code": code, "values": {"custom.Prazo de entrega": "3 semanas"}})
        words = words_of(drawings.of_view(doc, vs.KIND_MODEL, vs.ref(a.data["key"], code), ""))
        self.assertIn("Prazo de entrega", words)
        self.assertIn("3 semanas", words)
        self.assertEqual(vm.custom_fields(vs.state(doc)["maps"][a.data["key"]]["model"]),
                         ["Preço unitário", "Prazo de entrega", "Validade da proposta"])
        bad = commands.run(doc, "doc.visual.map", {"category": "bancada", "model": "nao_existe"})
        self.assertFalse(bad.ok)
        self.assertIn("nao_existe", bad.message)

    def test_a_model_of_the_office(self):
        model = vm.get("ficha_tecnica")
        model["name"] = "Ficha da obra"
        model["blocks"].append(vm.block("text", (0.0, 0.95, 0.5, 0.05), text="Obra: {project} — {material}"))
        key = visual_models.save(model)
        self.assertEqual(key, "ficha_da_obra")
        self.assertTrue(os.path.isfile(os.path.join(self._home.name, "modelos_fichas", "ficha_da_obra.json")))
        self.assertIn(("ficha_da_obra", "Ficha da obra"), visual_models.choices())
        r = run(self.doc, "doc.visual.map", {"category": "bancada", "model": key})
        code = r.data["groups"][0]
        words = words_of(drawings.of_view(self.doc, vs.KIND_MODEL, vs.ref(r.data["key"], code), ""))
        self.assertTrue(any(w.startswith("Obra:") and "Tampo de bancada" in w for w in words), words)
        # the map keeps its copy: the office's file gone, the fichas stay as they were
        visual_models.remove(key)
        run(self.doc, "doc.visual.map", {"category": "bancada", "model": key})
        self.assertEqual(vs.state(self.doc)["maps"][r.data["key"]]["model"]["name"], "Ficha da obra")


class _Canvas:
    def __init__(self):
        self.updates = 0

    def fit(self):
        return 2.0, 0.0, 0.0                          # (2 px a mm)

    def update(self):
        self.updates += 1

    def fit_all(self):
        pass


class _Window:
    """What ui/model_editor.ModelEditor asks of the sheet window."""

    def __init__(self, doc, sheet):
        import types
        self.sheet, self.canvas, self.said, self.bars = sheet, _Canvas(), [], 0
        self.host = types.SimpleNamespace(doc=doc, message=lambda text, warning=False: self.said.append(text),
                                          refresh_context_bar=self._bar)
        self.finished = []

    def _bar(self):
        self.bars += 1

    def finish_editor(self, apply=True, ask=False):
        self.finished.append(apply)


class Editor(_Base):
    """0.721 — the model edited on the ficha's sheet (§15 «interface gráfica»): a box dragged and resized by its corner
    (kept inside the sheet, snapped), one added (a QR code), what a text says changed on the bar, one deleted, undone;
    «Concluir» — doc.visual.model — lays every ficha out again in one undo step, the map's model its own from then on
    (made again, kept); kept as the office's model too."""

    def test_edit_on_the_sheet(self):
        from PySide6 import QtGui
        from arqbim.ui.model_editor import ModelEditor
        doc = self.doc
        r = run(doc, "doc.visual.map", {"category": "bancada", "purpose": "fabrication", "model": "ficha_fabrico"})
        key = r.data["key"]
        sheet = vs.sheets_of(doc, key)[1]
        win = _Window(doc, sheet)
        editor = ModelEditor(win, key)
        self.assertFalse(editor.changed_since_start())
        k = next(i for i, b in enumerate(editor.blocks) if b["kind"] == "view" and b["view"] == "plan")
        x, y, w, h = editor.rect_of(editor.blocks[k])
        editor.press(x + w / 2, y + h / 2)                     # (picked and dragged 20 mm left, 10 mm down)
        self.assertEqual(editor.picked, k)
        editor.move(x + w / 2 - 20.0, y + h / 2 + 10.0, None)
        editor.release(x + w / 2 - 20.0, y + h / 2 + 10.0)
        nx, ny, _nw, _nh = editor.rect_of(editor.blocks[k])
        self.assertAlmostEqual(nx, x - 20.0, delta=2.5)
        self.assertAlmostEqual(ny, y + 10.0, delta=2.5)
        bx, by, bw, bh = editor.rect_of(editor.blocks[k])       # (its bottom right corner pulled out)
        self.assertEqual(editor.grip_at(bx + bw, by + bh), 2)
        editor.press(bx + bw, by + bh)
        editor.move(bx + bw + 15.0, by + bh + 5.0, None)
        editor.release(bx + bw + 15.0, by + bh + 5.0)
        self.assertGreater(editor.rect_of(editor.blocks[k])[2], bw + 10.0)
        editor.press(bx + 5.0, by + 5.0)                       # (dragged far out: kept inside the sheet)
        editor.move(bx - 2000.0, by - 2000.0, None)
        editor.release(bx - 2000.0, by - 2000.0)
        self.assertEqual(editor.blocks[k]["box"][:2], [0.0, 0.0])
        editor.undo()
        self.assertNotEqual(editor.blocks[k]["box"][:2], [0.0, 0.0])
        q = editor.add("qr")                                   # (a QR code, its text on the bar)
        self.assertEqual(editor.blocks[q]["kind"], "qr")
        editor.option("sheet_tb_me_text", "{code} · {material}")
        self.assertIn(("option", "sheet_tb_me_text"), [(i[0], getattr(i[1], "key", None)) for i in
                                                        editor.context_items() if len(i) > 1])
        t_k = next(i for i, b in enumerate(editor.blocks) if b["kind"] == "text")
        editor.set_picked(t_k)
        editor.option("sheet_tb_me_text", "Peça {code} — {material}")
        sig = next(i for i, b in enumerate(editor.blocks) if b["kind"] == "signatures")
        editor.set_picked(sig)
        editor.delete_picked()
        self.assertFalse(any(b["kind"] == "signatures" for b in editor.blocks))
        image = QtGui.QImage(900, 640, QtGui.QImage.Format.Format_ARGB32)   # (it paints)
        painter = QtGui.QPainter(image)
        editor.paint(painter, 2.0, sheet.size(), {})
        painter.end()
        self.assertTrue(editor.changed_since_start())
        # «Concluir»: every ficha laid out again, one undo step
        steps = len(doc._undo)
        result = run(doc, "doc.visual.model", {"map": key, "model": editor.model()})
        self.assertEqual(len(doc._undo), steps + 1)
        self.assertIn("arrumada", result.data["words"])
        for s in vs.sheets_of(doc, key)[1:]:
            code = s.views[0].ref.split("|")[1]
            words = words_of(drawings.of_view(doc, vs.KIND_MODEL, vs.ref(key, code), ""))
            self.assertTrue(any(w.startswith("Peça " + code + " — Tampo de bancada") for w in words), words)
            self.assertNotIn("Desenhou", words)
            texts = drawings.of_view(doc, vs.KIND_MODEL, vs.ref(key, code), "")
            self.assertEqual(len(texts.images), 2)                         # (its two QR codes)
            self.assertTrue(all(os.path.isfile(p) for _c, p, _o in texts.images))
        plan = next(v for v in vs.sheets_of(doc, key)[1].views if v.ref.endswith("|plan"))
        self.assertEqual(list(plan.box), editor.blocks[k]["box"])
        run(doc, "doc.visual.map", {"category": "bancada", "purpose": "fabrication", "model": "ficha_fabrico"})
        model = vs.state(doc)["maps"][key]["model"]                        # (made again: its own kept)
        self.assertTrue(model["edited"])
        self.assertFalse(any(b["kind"] == "signatures" for b in model["blocks"]))
        while len(doc._undo) > steps:                              # (back to before «Concluir»)
            doc.undo()
        self.assertTrue(any(b["kind"] == "signatures" for b in vs.state(doc)["maps"][key]["model"]["blocks"]))
        # kept as the office's model
        editor.save_name = "Fabrico da obra"
        saved = editor.save_office()
        self.assertEqual(saved, "fabrico_da_obra")
        self.assertIn(("fabrico_da_obra", "Fabrico da obra"), visual_models.choices())
        bad = commands.run(doc, "doc.visual.model", {"map": "nao_ha", "model": editor.model()})
        self.assertFalse(bad.ok)
        self.assertIn("nao_ha", bad.message)

    def test_a_qr_code(self):
        made = vs.qr_picture("ArqSynth · BC-001 · Bancada")
        self.assertIsNotNone(made)
        path, modules = made
        self.assertTrue(os.path.isfile(path))
        self.assertGreaterEqual(modules, 21 + 8)                           # (version 1 at least, its quiet zone)
        self.assertEqual(vs.qr_picture("ArqSynth · BC-001 · Bancada")[0], path)     # (kept by its text)
        import segno
        self.assertEqual(segno.make_qr("ArqSynth · BC-001 · Bancada", error="m", boost_error=False).error, "M")


if __name__ == "__main__":
    unittest.main()
