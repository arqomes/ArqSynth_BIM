"""0.713 — AutoVisualSchedule in the «Automação» panel (off screen): its group listed with its automations, «Mapa de
bancadas das instalações sanitárias» run from the panel (one undo step, the codes in the result), Mais ▸ Exportar
mapas visuais… writing the files (before any map: said)."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from PySide6 import QtCore, QtWidgets  # noqa: E402

from visual_scene import scene  # noqa: E402

from arqbim import i18n  # noqa: E402
from arqbim.core.automation import native  # noqa: E402
from arqbim.i18n import t  # noqa: E402
from arqbim.model import automation  # noqa: E402
from arqbim.ui.automation_panel import AutomationPanel  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


class VisualPanel(unittest.TestCase):
    def setUp(self):
        self._before = os.environ.get("ARQSYNTH_HOME")
        self._home = tempfile.TemporaryDirectory(prefix="arqsynth_visual_panel_")
        os.environ["ARQSYNTH_HOME"] = self._home.name
        i18n.set_language("pt")
        self.doc, self.tops, _rooms = scene()
        self.window = QtWidgets.QMainWindow()
        self.panel = AutomationPanel(self.window)
        self.window.addDockWidget(QtCore.Qt.DockWidgetArea.LeftDockWidgetArea, self.panel)
        self.panel.doc = lambda: self.doc
        self.panel.context = lambda: automation.context_of(self.doc)
        self.panel.message = lambda text, warning=False: None
        self.panel.after_run = lambda run: None
        self.panel.show_progress = False
        self.window.resize(1200, 800)
        self.window.show()
        APP.processEvents()
        self.panel.reload()

    def tearDown(self):
        self.doc.modified = False
        self.window.close()
        self.window.deleteLater()
        APP.processEvents()
        if self._before is None:
            os.environ.pop("ARQSYNTH_HOME", None)
        else:
            os.environ["ARQSYNTH_HOME"] = self._before
        self._home.cleanup()

    def test_the_group_and_the_case_of_the_worktops(self):
        tree = self.panel.tree
        groups = [tree.topLevelItem(k).text(0) for k in range(tree.topLevelItemCount())]
        self.assertIn(t("auto.group.visual"), groups)
        for key in ("mapa_bancadas_is", "mapa_visual", "ficha_individual", "catalogo_componentes", "mapa_fornecedor",
                    "consulta_precos", "mapa_instalacao", "mapa_fabrico", "agrupar_componentes",
                    "comparar_componentes", "atualizar_mapas", "verificar_mapas", "emitir_mapas"):
            self.assertEqual(native.get(key).category, "visual", key)
            self.assertIn("native:" + key, self.panel.keys())
        self.assertTrue(self.panel.choose("native:mapa_bancadas_is"))
        run = self.panel.run_chosen()
        text = self.panel.result.toPlainText()
        self.assertEqual((run.state, run.undo_steps), ("done", 1))
        self.assertIn("Mapa de bancadas — 4 modelo(s)", text)
        self.assertIn("BC-001", text)
        self.assertIn("Espelhada de", text)

    def test_exported_from_the_menu(self):
        self.assertIn(self.panel.act_visual_export, self.panel.more_button.menu().actions())
        folder = os.path.join(self._home.name, "mapas")
        self.assertIsNone(self.panel.export_visual(folder=folder))
        self.assertIn(t("vis.export_none"), self.panel.result.toPlainText())
        automation.run(self.doc, native.get("mapa_bancadas_is"), {})
        result = self.panel.export_visual(folder=folder)
        self.assertTrue(result.ok, result.message)
        made = sorted(os.listdir(folder))
        self.assertIn("MAPA_BANCADAS.pdf", made)
        self.assertIn("MAPA_BANCADAS.xlsx", made)
        self.assertIn("BC-001.pdf", made)                       # (in two rooms: its name without one)
        self.assertIn("MAPA_BANCADAS.pdf", self.panel.result.toPlainText())

    def test_the_selection_s_ficha(self):
        run = automation.run(self.doc, native.get("ficha_individual"), {},
                             automation.context_of(self.doc, selection=[self.tops["is3"]]))
        self.assertEqual(run.state, "done", [s.message for s in run.steps])
        self.assertTrue(any(s.name.startswith("BC-") for s in self.doc.sheets))


class _Window:
    """What MainWindow.visual_card asks of the window (the real method, read with this object)."""
    from arqbim.ui.main_window import MainWindow as _Main
    visual_card = _Main.visual_card
    view_label = _Main.view_label

    def __init__(self, doc, selection):
        self.doc, self.said, self.opened = doc, [], []
        self.viewport = type("V", (), {"selection": list(selection)})()

    def message(self, text, warning=False, **_more):
        self.said.append((text, warning))

    def open_sheet(self, index):
        self.opened.append(index)


class RightButton(unittest.TestCase):

    def test_make_a_visual_ficha_from_the_selection(self):
        """§3: select a worktop, right button, «Gerar ficha visual»: its ficha made and its sheet opened."""
        doc, tops, _rooms = scene()
        win = _Window(doc, [tops["is3"]])
        result = win.visual_card()
        self.assertTrue(result.ok, result.message)
        [index] = win.opened
        self.assertTrue(doc.sheets[index].name.startswith("BC-001"))
        kinds = [(v.kind, v.ref) for v in doc.sheets[index].views]
        self.assertEqual(win.view_label(*kinds[0]), "BC-001 — Imagem")
        self.assertEqual(win.view_label(*kinds[-1]), "Ficha BC-001")
        self.assertFalse(win.said[-1][1])
        nothing = _Window(doc, [])
        self.assertFalse(nothing.visual_card().ok)
        self.assertTrue(nothing.said[-1][1])                   # (said, as a warning)
        doc.modified = False


if __name__ == "__main__":
    unittest.main()
