"""0.686 — the architect's own finish profiles (docs/ARQSYNTH_AUTOFINISHING.md §4.3): a JSON file — written by hand,
or the form the program exports filled in by an AI — checked field by field (nothing unknown let through, every
error said where it is, nothing of a wrong file taken), kept in the suite for every project, and put over the
program's profiles; a profile chosen for a room."""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # (test_finish_doc, its rooms)
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

from arqbim.core.automation import library  # noqa: E402
from arqbim.core.finish import library as fl  # noqa: E402
from arqbim.core.finish import profiles as pf  # noqa: E402
from arqbim.model import commands, finish  # noqa: E402

from test_finish_doc import room_of, run, made  # noqa: E402

BEDROOM = {"chave": "quarto_soalho", "nome": "Quarto com soalho", "funcoes": ["quarto"],
           "pavimento": "soalho_carvalho", "paredes": "", "modo_paredes": "zonas_humidas", "acima": "pintura_branca",
           "teto": "pintura_branca", "rodape": "rodape_madeira", "reboco": "reboco_pintado",
           "sem_revestimento_atras": ["roupeiro"]}


def write(data):
    path = os.path.join(tempfile.mkdtemp(), "perfis.json")
    with open(path, "w", encoding="utf-8") as fh:
        if isinstance(data, str):
            fh.write(data)
        else:
            json.dump(data, fh, ensure_ascii=False)
    return path


def a_file(*profiles, finishes=()):
    return write({"formato": fl.FORMAT, "versao": 1, "acabamentos": list(finishes), "perfis": list(profiles)})


class Profiles(unittest.TestCase):
    def setUp(self):
        fl.remove()
        if os.path.exists(fl.path()):
            os.remove(fl.path())

    tearDown = setUp

    def test_a_bedroom_profile_of_the_architects(self):
        took = fl.import_file(a_file(BEDROOM))
        self.assertEqual(took, {"profiles": ["quarto_soalho"], "finishes": []})
        self.assertEqual(pf.for_use("quarto", fl.all_profiles()).key, "quarto_soalho")
        self.assertEqual(pf.for_use("estar", fl.all_profiles()).key, "geral")      # (the others: as they were)
        self.assertEqual(fl.source("quarto_soalho"), "own")
        doc, room, _walls = room_of(4.2, 3.7, "Quarto")
        told = run(doc, "doc.finish.rooms").data["rooms"][0]
        self.assertEqual((told["profile"], told["profile_source"]), ("quarto_soalho", "own"))
        roles = {}
        for m in made(doc, room):
            roles.setdefault(m.stamp["role"], set()).add(m.finish)
        self.assertEqual((roles["floor"], roles["skirting"]), ({"soalho_carvalho"}, {"rodape_madeira"}))
        # kept in the suite: read again from its file, for every project
        fl._LOADED["stamp"] = None
        self.assertIn("quarto_soalho", fl.load())
        # taken away: the program's again
        self.assertEqual(fl.remove(), ["quarto_soalho"])
        self.assertEqual(pf.for_use("quarto", fl.all_profiles()).key, "geral")

    def test_a_room_finished_before_takes_the_new_profile_of_its_use(self):
        doc, room, _walls = room_of(4.2, 3.7, "Quarto")
        run(doc, "doc.finish.rooms")
        self.assertEqual(finish.room_stamp(doc, room)["profile"], "geral")
        fl.import_file(a_file(BEDROOM))
        checked = run(doc, "doc.finish.check").data       # (said: another profile asks for other finishes now)
        self.assertEqual((checked["stale"], checked["current"]), (1, 0))
        run(doc, "doc.finish.rooms", {"update": True})
        self.assertEqual(finish.room_stamp(doc, room)["profile"], "quarto_soalho")
        self.assertEqual({m.finish for m in made(doc, room) if m.stamp["role"] == "floor"}, {"soalho_carvalho"})
        self.assertEqual(run(doc, "doc.finish.check").data["current"], 1)

    def test_a_profile_of_the_programs_key_is_replaced(self):
        own = dict(BEDROOM, chave="geral", funcoes=list(pf.GENERAL_USES), pavimento="vinilico_reguas")
        fl.import_file(a_file(own))
        self.assertEqual(fl.all_profiles()["geral"].floor, "vinilico_reguas")
        self.assertEqual(pf.PROFILES["geral"].floor, "porcelanico_60x60")    # (the program's own untouched)

    def test_a_finish_of_the_file_named_by_a_profile(self):
        pine = {"chave": "soalho_pinho", "nome": "Soalho de pinho", "material": "carvalho", "comprimento": 1.2,
                "altura": 0.12, "espessura": 0.02, "aparelho": "reguas", "comprimentos": [0.6, 1.2]}
        took = fl.import_file(a_file(dict(BEDROOM, pavimento="soalho_pinho"), finishes=[pine]))
        self.assertEqual(took["finishes"], ["proprio_soalho_pinho"])
        self.assertEqual(fl.all_profiles()["quarto_soalho"].floor, "proprio_soalho_pinho")
        doc, room, _walls = room_of(4.2, 3.7, "Quarto")
        run(doc, "doc.finish.rooms")
        self.assertEqual({m.finish for m in made(doc, room) if m.stamp["role"] == "floor"},
                         {"proprio_soalho_pinho"})

    def test_zones_of_a_profile_of_the_architects(self):
        laundry = {"chave": "lavandaria", "nome": "Lavandaria", "funcoes": ["lavandaria"],
                   "pavimento": "porcelanico_60x60", "paredes": "azulejo_30x60", "modo_paredes": "altura",
                   "altura_paredes": 1.5, "acima": "pintura_branca", "teto": "pintura_branca",
                   "zonas": [{"chave": "tanque", "nome": "Tanque", "pecas": ["lavatorio"], "topo": "teto"}]}
        fl.import_file(a_file(laundry))
        p = fl.all_profiles()["lavandaria"]
        self.assertEqual((p.mode, p.wall_height, p.zones[0].top, p.zones[0].pieces),
                         (pf.HEIGHT, 1.5, "ceiling", ("lavatorio",)))
        doc, room, _walls = room_of(3.2, 2.6, "Lavandaria")
        result = run(doc, "doc.finish.rooms")
        self.assertEqual((result.data["finished"], result.data["rooms"][0]["profile"]), (1, "lavandaria"))

    def test_every_error_is_said_where_it_is_and_nothing_is_taken(self):
        fl.import_file(a_file(BEDROOM))
        with open(fl.path(), encoding="utf-8") as fh:
            before = fh.read()
        wrong = dict(BEDROOM, chave="mau", funcoes=["quarto", "nave_espacial"], pavimento="kryptonite",
                     modo_paredes="ate_meio", cor="azul")
        with self.assertRaises(fl.ProfilesError) as caught:
            fl.import_file(a_file(wrong, {"nome": "sem chave", "funcoes": ["estar"]}))
        errors = "\n".join(caught.exception.errors)
        for said in ("perfis[0] «mau».funcoes: função desconhecida «nave_espacial»",
                     "perfis[0] «mau».pavimento: acabamento desconhecido «kryptonite»",
                     "perfis[0] «mau».modo_paredes: «ate_meio»", "perfis[0].cor: campo desconhecido",
                     "perfis[1].chave: em falta"):
            self.assertIn(said, errors)
        with open(fl.path(), encoding="utf-8") as fh:
            self.assertEqual(fh.read(), before)                             # (nothing of it taken)
        with self.assertRaises(fl.ProfilesError) as caught:
            fl.import_file(write('{"formato": "arqsynth-finish-profiles", "perfis": [ {"chave": "x",, }]}'))
        self.assertIn("linha 1", caught.exception.errors[0])
        with self.assertRaises(fl.ProfilesError) as caught:
            fl.import_file(write({"formato": "outra-coisa"}))
        self.assertIn("formato", caught.exception.errors[0])
        with self.assertRaises(fl.ProfilesError) as caught:
            fl.import_file(a_file(dict(BEDROOM, modo_paredes="altura")))
        self.assertIn("o modo «altura» precisa do acabamento das paredes", caught.exception.errors[0])

    def test_the_example_of_the_docs_is_read(self):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        took = fl.import_file(os.path.join(here, "docs", "exemplos", "perfis_acabamento_exemplo.json"))
        self.assertEqual(took["profiles"], ["quarto_soalho", "lavandaria", "garagem"])
        self.assertEqual(pf.for_use("garagem", fl.all_profiles()).floor, "microcimento")

    def test_the_form_comes_back_as_it_went(self):
        form = fl.template()
        self.assertEqual(form["formato"], fl.FORMAT)
        self.assertEqual(sorted(p["chave"] for p in form["perfis"]), sorted(pf.PROFILES))
        values = form["_valores"]
        self.assertIn("azulejo_30x60", values["acabamentos"])
        self.assertIn("quarto", values["funcoes"])
        self.assertIn("base_duche", values["pecas"])
        self.assertTrue(form["_instrucoes"])
        path = fl.export_template(os.path.join(tempfile.mkdtemp(), "formulario.json"))
        took = fl.import_file(path)                         # (the form as it is: taken, and the same profiles)
        self.assertEqual(sorted(took["profiles"]), sorted(pf.PROFILES))
        for key, p in pf.PROFILES.items():
            self.assertEqual(fl.all_profiles()[key], p)

    def test_it_is_not_an_automation_of_the_library(self):
        fl.import_file(a_file(BEDROOM))
        self.assertEqual([f for f, _why in library.unreadable() if "perfis" in f], [])
        self.assertTrue(os.path.exists(fl.path()))

    def test_a_kept_file_spoilt_by_hand_is_said_and_not_used(self):
        fl.import_file(a_file(BEDROOM))
        with open(fl.path(), "w", encoding="utf-8") as fh:
            fh.write('{"formato": "arqsynth-finish-profiles", "perfis": [{"chave": "x", "funcoes": ["quarto"], '
                     '"pavimento": "nada_disto"}]}')
        fl._LOADED["stamp"] = None
        self.assertEqual(fl.load(), {})
        self.assertIn("acabamento desconhecido «nada_disto»", "\n".join(fl.errors()))
        self.assertEqual(pf.for_use("quarto", fl.all_profiles()).key, "geral")


class Chosen(unittest.TestCase):
    """A profile chosen for a room: kept by it, until «none»."""

    def setUp(self):
        fl.remove()

    def test_a_laundry_given_the_bathrooms_profile(self):
        doc, room, _walls = room_of(3.2, 2.6, "Lavandaria")
        self.assertEqual(run(doc, "doc.finish.rooms").data["finished"], 0)
        result = run(doc, "doc.finish.rooms", {"profile": "is_residencial"})
        self.assertEqual((result.data["finished"], result.data["rooms"][0]["profile"]), (1, "is_residencial"))
        mark = doc.undo_mark()
        again = run(doc, "doc.finish.rooms")                # (kept by the room: nothing changes)
        self.assertEqual((again.created, again.removed, doc.undo_mark()), ([], [], mark))
        self.assertEqual(run(doc, "doc.finish.check").data["current"], 1)
        back = run(doc, "doc.finish.rooms", {"profile": "none"})
        self.assertEqual(back.data["finished"], 0)
        self.assertEqual([w["use"] for w in back.data["without_profile"]], ["lavandaria"])
        wrong = commands.run(doc, "doc.finish.rooms", {"profile": "nao_existe"})
        self.assertFalse(wrong.ok)
        self.assertIn("nao_existe", wrong.message)

    def test_through_the_automation(self):
        from arqbim.core.automation import native
        from arqbim.model import automation
        doc, room, _walls = room_of(3.2, 2.6, "Lavandaria")
        flow = native.get("acabar")
        self.assertIn("profile", flow.inputs)
        done = automation.run(doc, flow, {"profile": "geral"}, automation.context_of(doc))
        self.assertEqual(done.state, "done")
        self.assertEqual(finish.room_stamp(doc, room)["profile"], "geral")


class Panel(unittest.TestCase):
    def setUp(self):
        fl.remove()

    tearDown = setUp

    def test_the_words_of_an_import(self):
        from arqbim.ui import automation_panel
        words = automation_panel.finish_import_words(a_file(BEDROOM))
        self.assertIn("1 perfil(is)", words)
        self.assertIn("Quarto com soalho — quarto", words)
        words = automation_panel.finish_import_words(a_file(dict(BEDROOM, pavimento="kryptonite")))
        self.assertIn("não foi aceite", words)
        self.assertIn("acabamento desconhecido «kryptonite»", words)


if __name__ == "__main__":
    unittest.main()
