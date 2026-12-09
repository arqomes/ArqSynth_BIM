"""0.674 — The library of automations and the documentation profiles (core/automation/library.py, native.py,
profiles.py): the program's own automations all valid against the commands that exist, the user's kept as files in
the suite's folder (kept, renamed, duplicated, deleted, exported, imported), the favourites, the history of runs, and
profiles that never pass a preference off as a legal requirement."""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ["ARQSYNTH_HOME"] = tempfile.mkdtemp(prefix="arqsynth_auto_library_")

from arqbim.core.automation import flow as flows  # noqa: E402
from arqbim.core.automation import library, native, profiles  # noqa: E402
from arqbim.core.automation.flow import FlowError  # noqa: E402
from arqbim.core.automation.profiles import Profile, ProfileError, Rule  # noqa: E402
from arqbim.model import automation, commands  # noqa: E402


class Home(unittest.TestCase):
    """Each test in a suite folder of its own (ARQSYNTH_HOME is read at every call)."""

    def setUp(self):
        self._before = os.environ.get("ARQSYNTH_HOME")
        self._home = tempfile.TemporaryDirectory(prefix="arqsynth_auto_")
        os.environ["ARQSYNTH_HOME"] = self._home.name

    def tearDown(self):
        os.environ["ARQSYNTH_HOME"] = self._before
        self._home.cleanup()


def mine(name="A minha"):
    return flows.sequence(name, [("resumo", "doc.model.summary", {})], category="check", description="Conta")


class Natives(unittest.TestCase):
    def test_every_one_is_valid_against_the_commands_that_exist(self):
        found = native.all_flows()
        self.assertGreaterEqual(len(found), 9)
        self.assertEqual(len({f.slug for f in found}), len(found))
        for flow in found:
            self.assertEqual(automation.validate(flow), [], flow.slug)
            self.assertTrue(automation.usable(flow))
            self.assertTrue(flow.native and flow.name and flow.description, flow.slug)
            self.assertIn(flow.category, flows.CATEGORIES)
            self.assertEqual(flows.input_values(flow), {k: v["default"] for k, v in flow.inputs.items()})

    def test_in_both_languages_with_the_same_steps(self):
        for pt, en in zip(native.all_flows("pt"), native.all_flows("en")):
            self.assertNotEqual(pt.name, en.name, pt.slug)
            self.assertNotEqual(pt.description, en.description)
            self.assertEqual([s.to_dict() for s in pt.steps], [s.to_dict() for s in en.steps])
            for name, prop in pt.inputs.items():
                self.assertIsInstance(prop.get("title", ""), str)
                self.assertEqual(set(prop.get("labels", {})), set(prop.get("enum", [])), pt.slug)
                if prop.get("labels"):                      # (a yes or no — «Móveis superiores» — has none)
                    self.assertNotEqual(prop.get("labels"), en.inputs[name].get("labels"))
                else:
                    self.assertNotEqual(prop.get("title"), en.inputs[name].get("title"), name)

    def test_none_runs_a_command_that_writes_outside_the_document(self):
        known = automation.specs()
        for flow in native.all_flows():
            self.assertFalse([c for c in flow.commands() if known[c]["external"]], flow.slug)

    def test_the_concept_commands_are_still_there_as_they_were(self):
        ids = {s.id for s in commands.all_commands()}
        for needed in ("concept.space.create", "concept.regularise", "concept.generate"):
            self.assertIn(needed, ids)
        self.assertEqual(native.get("regularizar_gerar").commands(), ["concept.regularise", "concept.generate"])

    def test_each_is_a_new_object(self):
        native.get("cotar_exterior").steps[0].params["rows"] = ["overall"]
        self.assertIsInstance(native.get("cotar_exterior").steps[0].params["rows"], dict)
        self.assertIsNone(native.get("nao_ha"))
        self.assertEqual(native.keys(), [f.slug for f in native.all_flows()])


class Library(Home):
    def test_empty_the_programs_own_are_listed(self):
        found = library.listing()
        self.assertEqual([library.key_of(f) for f in found], ["native:" + k for k in native.keys()])
        self.assertFalse(os.path.exists(library.folder()))                  # (listing makes no folder)
        self.assertEqual((library.favorites(), library.history(), library.unreadable()), ([], [], []))

    def test_kept_and_read_back(self):
        slug = library.save(mine("Contar o módelo — já!"))
        self.assertEqual(slug, "contar_o_modelo_ja")
        self.assertTrue(os.path.isfile(os.path.join(library.folder(), slug + ".json")))
        back = library.load("user:" + slug)
        self.assertEqual((back.name, back.category, back.native, back.slug, back.revision),
                         ("Contar o módelo — já!", "check", False, slug, 1))
        self.assertEqual(len(back.uid), 32)
        self.assertEqual(automation.validate(back), [])
        self.assertEqual(library.listing()[-1].name, back.name)             # (after the program's own)
        self.assertFalse([f for f in os.listdir(library.folder()) if f.endswith(".tmp")])

    def test_two_with_one_name_are_two_files(self):
        a, b = library.save(mine()), library.save(mine())
        self.assertEqual((a, b), ("a_minha", "a_minha_2"))
        self.assertNotEqual(library.load("user:" + a).uid, library.load("user:" + b).uid)

    def test_kept_over_itself_it_is_the_same_one_a_revision_later(self):
        slug = library.save(mine())
        first = library.load("user:" + slug)
        first.description = "Outra"
        library.save(first, slug)
        again = library.load("user:" + slug)
        self.assertEqual((again.uid, again.revision, again.description, again.created),
                         (first.uid, 2, "Outra", first.created))
        self.assertEqual(len([f for f in os.listdir(library.folder()) if f.endswith(".json")]), 1)

    def test_one_with_no_name_is_not_kept(self):
        with self.assertRaises(FlowError):
            library.save(mine("  "))

    def test_the_programs_own_cannot_be_changed_only_copied(self):
        with self.assertRaises(FlowError):
            library.delete("native:cotar_exterior")
        with self.assertRaises(FlowError):
            library.rename("native:cotar_exterior", "Outra")
        key = library.duplicate("native:cotar_exterior")
        copy = library.load(key)
        source = native.get("cotar_exterior")
        self.assertEqual((key, copy.name, copy.native), ("user:cotar_por_fora_copia", "Cotar por fora (cópia)", False))
        self.assertNotEqual(copy.uid, source.uid)
        self.assertEqual([s.to_dict() for s in copy.steps], [s.to_dict() for s in source.steps])
        self.assertEqual(automation.validate(copy), [])
        self.assertEqual(native.get("cotar_exterior").name, "Cotar por fora")

    def test_renamed_it_keeps_its_file_and_its_key(self):
        key = "user:" + library.save(mine())
        self.assertEqual(library.rename(key, "Novo nome"), key)
        self.assertEqual(library.load(key).name, "Novo nome")
        with self.assertRaises(FlowError):
            library.rename(key, " ")

    def test_deleted_it_leaves_the_favourites_too(self):
        key = "user:" + library.save(mine())
        library.set_favorite(key)
        library.set_favorite("native:verificar")
        library.delete(key)
        self.assertEqual(library.favorites(), ["native:verificar"])
        with self.assertRaises(FlowError):
            library.load(key)
        library.delete(key)                                                 # (again: no error)

    def test_keys_that_are_not_keys(self):
        for bad in ("", "user:", "user:../segredo", "user:C:\\x", "native:nada", "outro:x", "user:nao_ha"):
            with self.assertRaises(FlowError):
                library.load(bad)

    def test_exported_and_imported_on_another_computer(self):
        key = "user:" + library.save(mine("Para partilhar"))
        path = os.path.join(self._home.name, "partilha.json")
        library.export_to(key, path)
        library.export_to("native:documentacao_base", os.path.join(self._home.name, "base.json"))
        other = tempfile.TemporaryDirectory(prefix="arqsynth_outro_")
        self.addCleanup(other.cleanup)
        os.environ["ARQSYNTH_HOME"] = other.name
        got = library.import_from(path)
        self.assertEqual((got, library.load(got).name), ("user:para_partilhar", "Para partilhar"))
        base = library.load(library.import_from(os.path.join(self._home.name, "base.json")))
        self.assertEqual((base.native, base.name), (False, "Documentação base"))
        self.assertEqual(automation.validate(base), [])

    def test_a_file_that_is_not_an_automation_is_refused(self):
        path = os.path.join(self._home.name, "x.json")
        for text in ("isto não é JSON", "[1, 2]", '{"format": "outra-coisa"}'):
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            with self.assertRaises(FlowError):
                library.import_from(path)
        with self.assertRaises(FlowError):
            library.import_from(os.path.join(self._home.name, "nao_ha.json"))
        self.assertFalse(os.path.exists(library.folder()))

    def test_an_automation_of_another_program_is_kept_and_says_what_it_lacks(self):
        path = os.path.join(self._home.name, "de_fora.json")
        strange = flows.sequence("De fora", [("a", "outro.programa.comando", {"x": 1})])
        with open(path, "w", encoding="utf-8") as f:
            json.dump(strange.to_dict(), f)
        found = library.load(library.import_from(path))
        self.assertFalse(automation.usable(found))
        self.assertEqual([p.code for p in automation.validate(found)], ["unknown_command"])

    def test_a_broken_file_in_the_folder_does_not_hide_the_others(self):
        library.save(mine())
        with open(os.path.join(library.folder(), "estragada.json"), "w", encoding="utf-8") as f:
            f.write("{ meio ficheiro")
        self.assertEqual([f.slug for f in library.listing() if not f.native], ["a_minha"])
        self.assertEqual([name for name, _why in library.unreadable()], ["estragada.json"])

    def test_the_favourites_in_the_order_they_were_made(self):
        library.set_favorite("native:verificar")
        library.set_favorite("native:cotar_exterior")
        library.set_favorite("native:verificar")                            # (again: goes to the end)
        self.assertEqual(library.favorites(), ["native:cotar_exterior", "native:verificar"])
        library.set_favorite("native:cotar_exterior", False)
        self.assertEqual(library.favorites(), ["native:verificar"])
        self.assertEqual([f.slug for f in library.listing() if not f.native], [])   # (the state is not a flow)

    def test_the_history_the_newest_first_and_no_longer_than_its_most(self):
        for k in range(library.HISTORY_MOST + 5):
            library.record({"key": "native:verificar" if k % 2 else "native:cotar_exterior", "n": k})
        every = library.history(most=10 ** 6)
        self.assertEqual((len(every), every[0]["n"], every[-1]["n"]), (library.HISTORY_MOST, 504, 5))
        self.assertEqual([e["n"] for e in library.history(3)], [504, 503, 502])
        self.assertEqual([e["n"] for e in library.history(2, key="native:verificar")], [503, 501])
        library.clear_history()
        self.assertEqual(library.history(), [])
        library.clear_history()

    def test_a_broken_line_of_the_history_is_passed_over(self):
        library.record({"n": 1})
        with open(os.path.join(library.folder(), library.HISTORY), "a", encoding="utf-8") as f:
            f.write("{ meia linha\n[1]\n")
        library.record({"n": 2})
        self.assertEqual([e["n"] for e in library.history()], [2, 1])


class Profiles(Home):
    def test_one_of_the_program_for_each_phase(self):
        found = profiles.natives()
        self.assertEqual([p.slug for p in found], list(profiles.PHASES))
        self.assertEqual(profiles.default().slug, profiles.DEFAULT)
        from arqbim.model import auto_dims, dim_refs, sheets
        for p in found:
            self.assertTrue(p.native and p.name and p.description)
            self.assertEqual(p.rules, [])                                   # (preferences: no rule of anyone's)
            self.assertEqual(profiles.problems(p), [])
            self.assertTrue(set(p.get("dimensions.rows")) <= set(auto_dims.ROWS), p.slug)
            self.assertIn(p.get("dimensions.openings"), auto_dims.OPENINGS)
            self.assertIn(p.get("dimensions.preference"), dim_refs.PREFERENCES)
            self.assertIsInstance(p.get("dimensions.interior"), bool)
            self.assertIn(p.get("sheet.paper"), sheets.PAPERS)
            self.assertIn(p.get("sheet.template"), sheets.TEMPLATES)
        self.assertNotEqual(profiles.natives("en")[0].name, found[0].name)

    def test_every_setting_the_programs_automations_read_is_in_every_profile(self):
        asked = set()
        for flow in native.all_flows():
            for step in flow.steps:
                asked |= {ref["$profile"] for ref in flows.refs_in(step.params) if "$profile" in ref}
                if step.when and "profile" in step.when:
                    asked.add(step.when["profile"])
        self.assertIn("dimensions.rows", asked)
        for p in profiles.natives():
            for path in asked:
                self.assertIsNotNone(p.get(path), "{}: {}".format(p.slug, path))

    def test_a_setting_that_is_not_there(self):
        p = profiles.default()
        self.assertIsNone(p.get("sheet.nada"))
        self.assertEqual(p.get("sheet.paper.x", "?"), "?")
        self.assertEqual(p.get("nada.de.nada", 3), 3)

    def test_found_by_key(self):
        self.assertEqual(profiles.find("native:execucao").slug, "execucao")
        for bad in ("", None, "native:nada", "user:nao_ha", "user:../x", "execucao"):
            self.assertIsNone(profiles.find(bad))

    def test_the_programs_own_duplicated_changed_and_kept(self):
        key = profiles.duplicate("native:licenciamento", "Atelier")
        mine_ = profiles.find(key)
        self.assertEqual((key, mine_.name, mine_.native, mine_.phase), ("user:atelier", "Atelier", False, "licenciamento"))
        mine_.settings["sheet"]["paper"] = "A1"
        profiles.save(mine_, mine_.slug)
        again = profiles.find(key)
        self.assertEqual((again.get("sheet.paper"), again.revision, again.uid), ("A1", 2, mine_.uid))
        self.assertEqual(profiles.find("native:licenciamento").get("sheet.paper"), "A2")
        self.assertEqual([p.key for p in profiles.listing()][-1], key)
        with self.assertRaises(ProfileError):
            profiles.delete("native:licenciamento")
        profiles.delete(key)
        self.assertIsNone(profiles.find(key))
        with self.assertRaises(ProfileError):
            profiles.duplicate("user:nao_ha")

    def test_only_a_checked_regulation_with_its_source_is_a_requirement(self):
        law = Rule("r1", "Cotar os vãos", kind="regulation", source="Portaria X", jurisdiction="PT",
                   version="2024", in_force="2024-03-04", validated=True)
        self.assertTrue(law.binding())
        for other in (Rule("r", "t", kind="regulation", source="Portaria X", jurisdiction="PT"),       # not checked
                      Rule("r", "t", kind="regulation", source="Portaria X", validated=True),           # no country
                      Rule("r", "t", kind="regulation", jurisdiction="PT", validated=True),             # no source
                      Rule("r", "t", kind="recommendation", source="Manual", jurisdiction="PT", validated=True),
                      Rule("r", "t", kind="office", source="Atelier", jurisdiction="PT", validated=True),
                      Rule("r", "t")):
            self.assertFalse(other.binding(), other)

    def test_a_regulation_with_no_source_is_not_kept(self):
        p = Profile(name="Câmara", rules=[Rule("r1", "Exige cotas", kind="regulation")])
        self.assertEqual(len(profiles.problems(p)), 1)
        with self.assertRaises(ProfileError):
            profiles.save(p)
        self.assertFalse(os.path.exists(profiles.folder()))
        p.rules[0].source, p.rules[0].jurisdiction = "Regulamento municipal", "Lisboa"
        back = profiles.find("user:" + profiles.save(p))
        self.assertEqual(back.rules[0].to_dict(), p.rules[0].to_dict())
        self.assertFalse(back.rules[0].binding())                           # (written down, not yet checked)

    def test_what_else_is_wrong_with_a_profile(self):
        p = Profile(name=" ", rules=[Rule("a", "x"), Rule("a", "y"), Rule("b", "z", kind="lei")])
        self.assertEqual(len(profiles.problems(p)), 3)

    def test_a_file_cannot_claim_more_than_it_says(self):
        data = {"format": profiles.FORMAT, "version": 1, "name": "De fora", "kind": "coisa", "do_futuro": 1,
                "rules": [{"id": "r", "text": "t", "kind": "lei", "validated": "yes"}, "lixo"],
                "settings": ["não é um dicionário"]}
        p = profiles.from_dict(data)
        self.assertEqual((p.kind, p.settings, len(p.rules)), ("organisation", {}, 1))
        self.assertEqual((p.rules[0].kind, p.rules[0].validated), ("user", False))
        self.assertEqual(p.to_dict()["do_futuro"], 1)
        for bad in (None, {}, {"format": "outro"}, {"format": profiles.FORMAT, "version": 99}):
            with self.assertRaises(ProfileError):
                profiles.from_dict(bad)

    def test_exported_and_imported(self):
        path = os.path.join(self._home.name, "perfil.json")
        profiles.export_to("native:execucao", path)
        key = profiles.import_from(path)
        got = profiles.find(key)
        self.assertEqual((key, got.native, got.get("dimensions.preference")),
                         ("user:projeto_de_execucao", False, "core_faces"))
        self.assertFalse(got.uid.startswith("native-"))
        with open(path, "w", encoding="utf-8") as f:
            f.write("nada")
        with self.assertRaises(ProfileError):
            profiles.import_from(path)
        with self.assertRaises(ProfileError):
            profiles.export_to("user:nao_ha", path)


if __name__ == "__main__":
    unittest.main()
