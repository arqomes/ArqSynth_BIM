"""0.674 — The «Automação» panel (ui/automation_panel.py), off screen: the library by groups, an automation chosen
with its description, steps and parameters, Ensaiar (the project left as it is) and Executar (one undo step, a line
in the history), the favourites, Duplicar / Mudar o nome / Apagar / Importar / Exportar, the project's documentation
profile, the search — and the panel's own manners: it fits the 270 px column and none of its names hides a method of
the window toolkit's."""

import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ["ARQSYNTH_HOME"] = tempfile.mkdtemp(prefix="arqsynth_auto_panel_")

from PySide6 import QtCore, QtWidgets  # noqa: E402

from arqbim import i18n  # noqa: E402
from arqbim.core.automation import flow as flows  # noqa: E402
from arqbim.core.automation import library, native, profiles  # noqa: E402
from arqbim.core.automation.texts import STRINGS  # noqa: E402
from arqbim.i18n import t  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import automation, bim  # noqa: E402
from arqbim.model.document import AUTOMATION_CHANGED, Document  # noqa: E402
from arqbim.ui import automation_panel  # noqa: E402
from arqbim.ui.automation_panel import AutomationPanel  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
COLUMN = 270                    # the left column's width (ui/main_window.py): a panel wider than it pushes the window


def room(doc):
    for a, b in (((0, 0), (6, 0)), ((6, 0), (6, 4)), ((6, 4), (0, 4)), ((0, 4), (0, 0))):
        bim.add_wall(doc, np.array((a[0], a[1], 0.0)), np.array((b[0], b[1], 0.0)), catalog.BY_KEY["parede_alv_15"])


class Panel(unittest.TestCase):
    def setUp(self):
        self._before = os.environ.get("ARQSYNTH_HOME")
        self._home = tempfile.TemporaryDirectory(prefix="arqsynth_auto_panel_")
        os.environ["ARQSYNTH_HOME"] = self._home.name
        i18n.set_language("pt")
        self.doc = Document()
        room(self.doc)
        self.said, self.ran = [], []
        self.window = QtWidgets.QMainWindow()
        self.panel = AutomationPanel(self.window)
        self.window.addDockWidget(QtCore.Qt.DockWidgetArea.LeftDockWidgetArea, self.panel)
        self.panel.doc = lambda: self.doc
        self.panel.context = lambda: automation.context_of(self.doc)
        self.panel.message = lambda text, warning=False: self.said.append((text, warning))
        self.panel.after_run = self.ran.append
        self.panel.show_progress = False
        self.window.resize(1200, 800)
        self.window.show()
        APP.processEvents()
        self.panel.reload()

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        APP.processEvents()
        os.environ["ARQSYNTH_HOME"] = self._before
        self._home.cleanup()

    def groups(self):
        tree = self.panel.tree
        return [tree.topLevelItem(k).text(0) for k in range(tree.topLevelItemCount())
                if not tree.topLevelItem(k).isHidden()]

    # ---- the list
    def test_the_library_by_groups_only_those_with_something(self):
        self.assertEqual(self.panel.keys(), ["native:" + k for k in sorted(
            native.keys(), key=lambda k: flows.CATEGORIES.index(native.get(k).category))])
        self.assertEqual(self.groups(), [t("auto.group." + c) for c in flows.CATEGORIES
                                         if any(f.category == c for f in native.all_flows())])
        self.assertNotIn(t("auto.group.favorites"), self.groups())
        self.assertNotIn("AutoVistas", self.groups())                       # (nothing in it yet: not shown)
        self.assertIsNotNone(self.panel.current())                          # (the first is chosen)

    def test_an_automation_chosen_says_what_it_is(self):
        self.assertTrue(self.panel.choose("native:cotar_exterior"))
        p = self.panel
        self.assertEqual(p.name_label.text(), "Cotar por fora")
        self.assertIn("filas de cotas", p.about.text())
        self.assertEqual(p.steps_label.text(), "Passos: Cotas exteriores")  # (its two steps are one to the person)
        self.assertIn("1 piso", p.where.text())
        self.assertTrue(p.trial_button.isEnabled() and p.run_button.isEnabled())
        self.assertTrue(p.act_duplicate.isEnabled() and p.act_export.isEnabled())
        self.assertFalse(p.act_rename.isEnabled() or p.act_delete.isEnabled())     # (the program's own)
        self.assertEqual(p.input_values(), {"scope": "all"})
        box = p.inputs_host.findChild(QtWidgets.QComboBox)
        self.assertEqual([box.itemText(k) for k in range(box.count())], ["Todos os pisos", "O piso ativo"])
        self.assertEqual(p.inputs.itemAt(0, QtWidgets.QFormLayout.ItemRole.LabelRole).widget().text(), "Onde:")
        box.setCurrentIndex(1)
        self.assertEqual(p.input_values(), {"scope": "storey"})
        self.assertTrue(p.choose("native:verificar"))                       # (one with no parameters)
        self.assertEqual(p.input_values(), {})
        self.assertFalse(p.inputs_host.isVisible())
        self.assertFalse(p.choose("native:nao_ha"))

    def test_the_search_hides_what_does_not_match(self):
        self.panel.search.setText("folhas")
        shown = [k for k in self.panel.keys() if not self._item(k).isHidden()]
        self.assertIn("native:folhas_por_piso", shown)
        self.assertNotIn("native:cotar_exterior", shown)
        self.assertNotIn("AutoCotagem", self.groups())
        self.panel.search.setText("")
        self.assertEqual(len([k for k in self.panel.keys() if not self._item(k).isHidden()]), len(native.keys()))

    def _item(self, key):
        tree = self.panel.tree
        for k in range(tree.topLevelItemCount()):
            top = tree.topLevelItem(k)
            for j in range(top.childCount()):
                if top.child(j).data(0, automation_panel.KEY) == key:
                    return top.child(j)
        return None

    # ---- running
    def test_a_trial_changes_nothing_and_says_what_it_would_do(self):
        self.panel.choose("native:cotar_exterior")
        mark = self.doc.undo_mark()
        self.panel.trial_button.click()
        run = self.panel.last_run
        self.assertEqual((run.state, self.doc.dimensions, self.doc.undo_mark()), ("trial", [], mark))
        text = self.panel.result.toPlainText()
        self.assertTrue(text.startswith("Ensaio — nada foi alterado. Executar criaria 8"), text)
        self.assertIn("✓ Cotas exteriores: 16 cota(s) em 1 piso(s)", text)
        self.assertEqual(library.history(), [])                             # (a trial is not in the history)
        self.assertEqual(self.said[-1], (text.split("\n")[0], False))
        self.assertEqual(self.ran, [run])

    def test_run_it_is_one_undo_step_and_a_line_of_the_history(self):
        self.panel.choose("native:cotar_exterior")
        mark = self.doc.undo_mark()
        self.panel.run_button.click()
        run = self.panel.last_run
        self.assertEqual((run.state, len(self.doc.dimensions), self.doc.undo_mark()), ("done", 16, mark + 1))
        text = self.panel.result.toPlainText()
        self.assertIn("8 criado(s), 0 alterado(s), 0 removido(s). Ctrl+Z desfaz tudo.", text.split("\n")[0])
        self.assertNotIn("não se aplica", text)     # (0.677: the «piso ativo» twin of the step that ran is not said)
        entry = library.history()[0]
        self.assertEqual((entry["key"], entry["name"], entry["state"], entry["created"], entry["profile"]),
                         ("native:cotar_exterior", "Cotar por fora", "done", 8, "native:licenciamento"))
        rows = self.panel.history_rows()
        self.assertEqual((len(rows), len(rows[0]), rows[0][1], rows[0][3], rows[0][4]),
                         (1, 8, "Cotar por fora", "Feito", "8"))
        self.doc.undo()
        self.assertEqual(self.doc.dimensions, [])

    def test_the_parameter_chosen_is_the_one_run(self):
        self.panel.choose("native:cotar_exterior")
        self.panel.inputs_host.findChild(QtWidgets.QComboBox).setCurrentIndex(1)
        run = self.panel.run_chosen()
        self.assertEqual((run.inputs, [s.state for s in run.steps]), ({"scope": "storey"}, ["left_out", "done"]))
        self.assertEqual(len(self.doc.dimensions), 16)

    def test_a_run_that_changes_nothing_says_so(self):
        self.panel.choose("native:verificar")
        run = self.panel.run_chosen()
        text = self.panel.result.toPlainText()
        self.assertEqual((run.state, run.undo_steps), ("done", 0))
        self.assertIn("Não alterou o projeto.", text.split("\n")[0])
        self.assertIn("✓ Resumo do modelo: 1 piso(s), 4 parede(s)", text)
        self.assertIn("✓ Verificar o projeto: ", text)

    def test_one_that_fails_says_why_as_a_warning(self):
        path = os.path.join(self._home.name, "falha.json")
        bad = flows.sequence("Cotar um piso que não há", [("cotar", "doc.dimensions.exterior",
                                                           {"storeys": ["nao_e_um_piso"]})], category="dimension")
        import json
        with open(path, "w", encoding="utf-8") as f:
            json.dump(bad.to_dict(), f)
        self.panel.import_file(path)
        self.assertEqual(self.panel.current(), "user:cotar_um_piso_que_nao_ha")
        mark = self.doc.undo_mark()
        run = self.panel.run_chosen()
        self.assertEqual((run.state, self.doc.undo_mark()), ("failed", mark))
        text = self.panel.result.toPlainText()
        self.assertTrue(text.startswith("Não foi feito e nada foi alterado."), text)
        self.assertIn("✗ Cotas exteriores", text)
        self.assertTrue(self.said[-1][1])
        self.assertEqual(self.panel.history_rows()[0][3], "Falhou (nada alterado)")

    def test_an_automation_of_another_program_is_listed_and_cannot_run(self):
        path = os.path.join(self._home.name, "de_fora.json")
        import json
        with open(path, "w", encoding="utf-8") as f:
            json.dump(flows.sequence("De fora", [("a", "outro.programa.comando", {})]).to_dict(), f)
        self.panel.import_file(path)
        self.assertEqual(self.panel.current(), "user:de_fora")
        self.assertFalse(self.panel.run_button.isEnabled() or self.panel.trial_button.isEnabled())
        self.assertIn("outro.programa.comando", self.panel.result.toPlainText())
        self.assertTrue(self.panel.act_delete.isEnabled())

    def test_no_document_nothing_runs(self):
        self.panel.doc = lambda: None
        self.panel.choose("native:cotar_exterior")
        self.assertIsNone(self.panel.run_chosen())
        self.panel.reload()
        self.assertFalse(self.panel.profile.isEnabled())

    # ---- the library's housekeeping
    def test_a_favourite_goes_to_the_top_and_comes_back(self):
        self.panel.choose("native:folhas_por_piso")
        self.panel.favorite_button.click()
        self.assertEqual(self.groups()[0], "Favoritos")
        self.assertEqual(self.panel.keys()[0], "native:folhas_por_piso")
        self.assertEqual(len(self.panel.keys()), len(native.keys()))        # (listed twice, one automation)
        self.assertEqual(self.panel.current(), "native:folhas_por_piso")
        self.assertTrue(self.panel.favorite_button.isChecked())
        self.panel.favorite_button.click()
        self.assertNotIn("Favoritos", self.groups())
        self.assertEqual(library.favorites(), [])

    def test_duplicated_renamed_and_deleted(self):
        p = self.panel
        p.choose("native:cotar_exterior")
        p.duplicate_chosen()
        key = p.current()
        self.assertEqual((key, p.name_label.text()), ("user:cotar_por_fora_copia", "Cotar por fora (cópia)"))
        self.assertTrue(p.act_rename.isEnabled() and p.act_delete.isEnabled())
        self.assertTrue(self._item(key).font(0).italic())                   # (the user's own: told apart)
        self.assertEqual(p.run_chosen().state, "done")                      # (the copy runs as its source)
        p.rename_chosen("As minhas cotas")
        self.assertEqual((p.current(), p.name_label.text()), (key, "As minhas cotas"))
        p.delete_chosen(ask=False)
        self.assertNotIn(key, p.keys())
        self.assertEqual(len(p.keys()), len(native.keys()))
        p.choose("native:cotar_exterior")
        p.rename_chosen("Não muda")                                         # (the program's own: nothing happens)
        p.delete_chosen(ask=False)
        self.assertEqual(native.get("cotar_exterior").name, "Cotar por fora")
        self.assertIn("native:cotar_exterior", p.keys())

    def test_exported_and_imported(self):
        path = os.path.join(self._home.name, "base.json")
        self.panel.choose("native:documentacao_base")
        self.panel.export_chosen(path)
        self.assertTrue(os.path.isfile(path))
        self.panel.import_file(path)
        self.assertEqual(self.panel.current(), "user:documentacao_base")
        self.assertEqual(self.groups()[-1], "AutoFluxos")
        self.assertTrue(self.panel.run_button.isEnabled())

    # ---- the project's profile
    def test_the_projects_profile(self):
        box = self.panel.profile
        self.assertEqual(box.count(), len(profiles.PHASES))
        self.assertEqual(box.currentData(), "native:" + profiles.DEFAULT)
        self.assertEqual((self.doc.automation, self.doc.can_undo()), ({}, True))
        mark = self.doc.undo_mark()                                         # (showing the profile changed nothing)
        box.setCurrentIndex(box.findData("native:estudo_previo"))
        self.assertEqual((self.doc.automation, self.doc.undo_mark()), ({"profile": "native:estudo_previo"}, mark + 1))
        self.panel.choose("native:cotar_exterior")
        self.assertEqual(self.panel.run_chosen().step("cotar").data["dimensions"], 4)   # (only the overall)
        self.doc.undo()
        self.doc.undo()
        self.panel.doc_changed()                                            # (the window's listener calls it)
        self.assertEqual(box.currentData(), "native:" + profiles.DEFAULT)
        self.assertEqual(self.doc.undo_mark(), mark)

    def test_a_profile_of_the_user_is_listed_as_such(self):
        key = profiles.duplicate("native:execucao", "Atelier")
        self.panel.reload()
        box = self.panel.profile
        self.assertEqual(box.itemText(box.findData(key)), "Atelier (seu)")

    # ---- the panel's own manners
    def test_many_fields_are_scrolled_in_a_short_column(self):
        # (0.693) the seven fields of «Gerar a estrutura automática» ask for the room of five — the rest is scrolled:
        # with all seven asked for, a 740 px window grew
        panel = self.panel
        panel.choose("native:gerar_estrutura")
        APP.processEvents()
        self.assertEqual(sorted(panel._editors), ["beam", "column", "context", "intent", "slab", "slabs", "span"])
        area, form = panel.inputs_area, panel.inputs
        whole = form.minimumSize().height()
        self.assertGreater(whole, 0)
        self.assertEqual(area.minimumSizeHint().height(), whole * 5 // 7)
        self.assertGreaterEqual(area.sizeHint().height(), whole)               # (…and all of them where there is room)
        panel.choose("native:mobilar")
        APP.processEvents()
        self.assertEqual(area.minimumSizeHint().height(), form.minimumSize().height())     # (five: all shown)

    def test_the_other_arrangements_of_a_room(self):
        # (0.681) a bedroom furnished: under the buttons, its room between two arrows; ▶ the next arrangement
        from arqbim.model import furnish
        doc = Document()
        walls = bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0.0, 0.0), (4.2, 0.0, 0.0), (4.2, 3.7, 0.0),
                                                               (0.0, 3.7, 0.0))], catalog.BY_KEY["parede_alv_20"])
        frame = bim.wall_frame(doc, walls[0])
        bim.add_opening(doc, walls[0], catalog.OPENING_BY_KEY["porta_80"], frame, frame.x0 + 0.5, -1)
        room_guid = bim.add_room(doc, (2.1, 1.85), "Quarto")
        self.doc = doc
        panel = self.panel
        self.assertFalse(panel.alt_host.isVisible())
        self.assertIsNone(panel.other_alternative("next"))              # (nothing furnished yet: nothing to change)
        panel.choose("native:mobilar")
        self.assertNotIn("alternative", panel._editors)                 # (asked by the arrows, not a field)
        self.assertIn("aim", panel._editors)
        panel.run_chosen(trial=True)
        APP.processEvents()
        self.assertFalse(panel.alt_host.isVisible())                    # (tried only: nothing to rearrange)
        least = panel.widget().minimumSizeHint().height()
        run = panel.run_chosen()
        APP.processEvents()
        self.assertEqual(run.state, "done")
        self.assertTrue(panel.alt_host.isVisible())
        of = panel.alt_room.currentData(automation_panel.COUNT)[1]
        self.assertGreaterEqual(of, 2)
        self.assertEqual((panel.alt_room.count(), panel.alt_room.currentData(), panel.alt_room.currentText(),
                          panel.alt_count.text()), (1, room_guid, "Quarto", "1/{}".format(of)))
        # (the row takes its height from the result: the panel asks for no more room than it did)
        self.assertLessEqual(panel.widget().minimumSizeHint().height(), least)
        before = sorted(i.key for i in furnish.read_room(doc, room_guid).items)
        mark, history = doc.undo_mark(), len(library.history())
        other = panel.other_alternative("next")
        APP.processEvents()
        self.assertEqual((other.state, doc.undo_mark() - mark, len(library.history()) - history), ("done", 1, 1))
        self.assertNotEqual(sorted(i.key for i in furnish.read_room(doc, room_guid).items), before)
        self.assertEqual(panel.alt_count.text(), "2/{}".format(of))
        self.assertIn("alternativa 2 de {} (escolhida por si)".format(of), panel.result.toPlainText())
        self.assertIs(self.ran[-1], other)
        panel.run_chosen()                                              # (asked again: the one chosen stays)
        self.assertEqual((doc.undo_mark() - mark, panel.alt_count.text()), (1, "2/{}".format(of)))
        panel.other_alternative("previous")
        self.assertEqual((panel.alt_count.text(), furnish.choice_of(doc, room_guid)), ("1/{}".format(of), ""))
        panel.choose("native:verificar_mobiliario")                     # (another automation: the arrows go)
        self.assertFalse(panel.alt_host.isVisible())
        panel.choose("native:mobilar")
        panel.run_chosen()
        self.assertTrue(panel.alt_host.isVisible())
        # (0.682) the padlock: what is selected locked where it is — the arrows arrange the rest round it
        self.assertFalse(panel.alt_lock.icon().isNull())
        ward = [i.key for i in furnish.read_room(doc, room_guid).items if i.auto["need"] == "roupeiro"]
        place = furnish.read_room(doc, room_guid).items
        place = next((i.x, i.y, i.angle) for i in place if i.key == ward[0])
        panel.context = lambda: automation.context_of(self.doc, selection=ward)
        mark, history = doc.undo_mark(), len(library.history())
        locked = panel.lock_selection()
        self.assertEqual((locked.state, doc.undo_mark() - mark, len(library.history()) - history,
                          furnish.locked(doc, ward[0])), ("done", 1, 1, True))
        self.assertTrue(panel.alt_host.isVisible())                     # (the arrows stay: they are what comes next)
        self.assertEqual((panel.alt_count.text(), panel.current()), ("…", "native:mobilar"))
        self.assertIn("1 peça(s) trancada(s) — Roupeiro 1", panel.result.toPlainText())
        panel.other_alternative("next")
        now = next((i.x, i.y, i.angle) for i in furnish.read_room(doc, room_guid).items if i.key == ward[0])
        self.assertEqual(now, place)
        self.assertRegex(panel.alt_count.text(), r"^\d/\d$")
        self.assertIn("trancada(s), ficam onde estão: Roupeiro 1", panel.result.toPlainText())
        unlocked = panel.lock_selection()                               # (all that is selected is locked: unlocked)
        self.assertEqual((unlocked.state, furnish.locked(doc, ward[0])), ("done", False))
        panel.context = lambda: automation.context_of(self.doc)
        nothing = panel.lock_selection()                                # (nothing selected: it says what to select)
        self.assertFalse(nothing.ok)
        self.assertIn("Selecione primeiro a peça a trancar", self.said[-1][0])
        self.assertTrue(self.said[-1][1])
        self.doc = Document()                                           # (another project: not its rooms)
        panel.doc_changed()
        self.assertFalse(panel.alt_host.isVisible())

    def test_it_fits_the_column(self):
        self.panel.choose("native:documentacao_base")
        APP.processEvents()
        self.assertLessEqual(self.panel.minimumSizeHint().width(), COLUMN)
        self.assertLessEqual(self.panel.widget().minimumSizeHint().width(), COLUMN)
        self.panel.run_chosen()                                             # (a long result does not widen it)
        APP.processEvents()
        self.assertLessEqual(self.panel.minimumSizeHint().width(), COLUMN)

    def test_none_of_its_names_hides_a_method_of_the_toolkit(self):
        for name, value in vars(self.panel).items():
            if isinstance(value, QtCore.SignalInstance):                    # (the toolkit's own, kept by it there)
                continue
            self.assertFalse(hasattr(QtWidgets.QDockWidget, name), name)

    def test_every_text_is_written_in_both_languages(self):
        for key, (pt, en) in STRINGS.items():
            self.assertTrue(pt.strip() and en.strip(), key)
        self.assertEqual(t("mod.automation"), "Automação")
        for state in automation.STATES:
            self.assertTrue(i18n.has("auto.state." + state), state)
        for category in flows.CATEGORIES:
            self.assertTrue(i18n.has("auto.group." + category), category)
        for state in ("done", "left_out", "skipped", "external", "failed", "not_run"):
            self.assertTrue(i18n.has("auto.step." + state), state)
        i18n.set_language("en")
        try:
            self.panel.reload()
            self.panel.choose("native:cotar_exterior")
            self.assertEqual(self.panel.name_label.text(), "Dimension outside")
            self.assertEqual(self.panel.steps_label.text(), "Steps: Outside dimensions")
            self.assertIn("AutoDimension", self.groups())
        finally:
            i18n.set_language("pt")

    def test_a_change_of_the_profile_tells_the_window(self):
        seen = []
        self.doc.subscribe(lambda changed, removed: seen.append(changed))
        automation.set_profile(self.doc, "native:execucao")
        self.assertTrue(any(c is not None and AUTOMATION_CHANGED in c for c in seen))

    def test_the_descriptive_report_exported_from_the_menu(self):
        """(0.701) Mais ▸ Exportar a memória descritiva…: the issued version as .docx, .odt and .pdf in the folder
        picked — not an automation of origin, those never write files. Before the report exists: said."""
        self.assertIn(self.panel.act_techdoc_export, self.panel.more_button.menu().actions())
        self.panel.export_techdoc(folder=self._home.name)
        self.assertIn("Gerar memória descritiva", self.panel.result.toPlainText())
        automation.run(self.doc, native.get("memoria_descritiva"), {})
        automation.run(self.doc, native.get("emitir_memoria"), {})
        self.panel.export_techdoc(folder=self._home.name)
        made = sorted(f for f in os.listdir(self._home.name) if f.startswith("Memória descritiva"))
        self.assertEqual(made, ["Memória descritiva v1.docx", "Memória descritiva v1.odt", "Memória descritiva v1.pdf"])
        self.assertIn("3 ficheiro(s)", self.panel.result.toPlainText())

    def test_the_specification_book_exported_from_the_menu(self):
        """(0.706) Mais ▸ Exportar o caderno de encargos…: before it is made, said; after, the current version as
        .docx, .odt and .pdf."""
        self.assertIn(self.panel.act_book_export, self.panel.more_button.menu().actions())
        self.panel.export_techdoc(folder=self._home.name, key="caderno_encargos")
        self.assertIn("Gerar caderno de encargos", self.panel.result.toPlainText())
        automation.run(self.doc, native.get("caderno_encargos"), {})
        self.panel.export_techdoc(folder=self._home.name, key="caderno_encargos")
        made = sorted(f for f in os.listdir(self._home.name) if f.startswith("Caderno de encargos"))
        self.assertEqual(made, ["Caderno de encargos v1.docx", "Caderno de encargos v1.odt",
                                "Caderno de encargos v1.pdf"])
        self.assertIn("Exportar o caderno de encargos", self.panel.result.toPlainText())

    def test_the_details_drawn_from_the_panel(self):
        """(0.702) Desenhar pormenores: before the list, said; after it, the details drawn on sheets of their own,
        each named in the result; one undo step."""
        self.panel.choose("native:desenhar_pormenores")
        self.panel.run_chosen()
        self.assertIn("Gerar a lista de pormenores", self.panel.result.toPlainText())
        automation.run(self.doc, native.get("configurar_documentacao"), {"phase": "execucao"})
        automation.run(self.doc, native.get("lista_pormenores"), {})
        self.panel.choose("native:desenhar_pormenores")
        run = self.panel.run_chosen()
        text = self.panel.result.toPlainText()
        self.assertEqual((run.state, run.undo_steps), ("done", 1))
        self.assertIn("pormenor(es) desenhado(s)", text)
        self.assertIn("DET-ARQ-001", text)
        self.assertTrue(any(s.name.startswith("Pormenores construtivos ") for s in self.doc.sheets))


if __name__ == "__main__":
    unittest.main()
