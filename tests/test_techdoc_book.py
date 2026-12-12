"""0.706 — AutoSpecification's specification book (docs/ARQSYNTH_AUTODETAILS_AUTOSPEC.md §7): «Caderno de
encargos» by chapter (01–21), one article each work of the model — the systems of its walls, its roofs and
structure, its windows and doors, the finishes and false ceilings laid, the wet rooms —, each with the library's
fields («por definir» where only a product, a maker or the designer can say), where it is in the model, the quantity
measured in the model and how («por medir» when the model does not hold it), the details of the list that draw it
and the maps; only chapters with a work in; the general provisions left to the designer."""

import os
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

from arqbim.core.techdoc import documents as dm  # noqa: E402
from arqbim.core.techdoc import knowledge as kn  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import automation, bim, commands, techdoc  # noqa: E402
from arqbim.model import detail_drawings as dd  # noqa: E402
from arqbim.core.automation import native  # noqa: E402
from test_techdoc_doc import house, run  # noqa: E402

BOOK = "caderno_encargos"


def rows_of(table):
    return {r[0]: r[1] for r in table["rows"][1:]}


class Library(unittest.TestCase):
    def test_the_article_of_a_finish(self):
        self.assertEqual(kn.finish_spec("floor", "porcelanico_60x60", "ceramico"), "pavimento_ceramico")
        self.assertEqual(kn.finish_spec("floor", "microcimento", "continuo"), "pavimento")
        self.assertEqual(kn.finish_spec("walls", "pintura_branca", "continuo"), "pintura")
        self.assertEqual(kn.finish_spec("above", "azulejo_30x60", "ceramico"), "revestimento_ceramico")
        self.assertEqual(kn.finish_spec("zone", "papel_parede", "continuo"), "revestimento_parede")
        self.assertEqual(kn.finish_spec("skirting", "rodape_ceramico", "remate"), "rodape")
        self.assertEqual(kn.finish_spec("false_ceiling", "teto_gesso", ""), "teto_falso")
        for key in set(kn.FINISH_SPECS.values()) | set(kn.FINISH_GROUP_SPECS.values()):
            self.assertIn(key, kn.SPECS, key)

    def test_which_details_draw_a_work(self):
        t = kn.TEMPLATES
        self.assertTrue(kn.details_of_spec(kn.SPECS["caixilharia"], t["janela_peitoril"]))     # (it names it)
        self.assertTrue(kn.details_of_spec(kn.SPECS["alvenaria_blocos"], t["composicao_parede"]))  # (its chapter)
        self.assertTrue(kn.details_of_spec(kn.SPECS["teto_falso"], t["teto_falso"]))
        self.assertFalse(kn.details_of_spec(kn.SPECS["teto_falso"], t["composicao_parede"]))
        self.assertFalse(kn.details_of_spec(kn.SPECS["betao_armado"], t["janela_peitoril"]))

    def test_the_program_never_gives_what_a_product_says(self):
        for spec in kn.SPECS.values():
            for key in kn.PRODUCT_FIELDS:
                self.assertEqual(spec.value(key), kn.UNDEFINED, (spec.key, key))
            self.assertEqual(spec.state, "por_rever")


class Book(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, cls.outer, cls.inner, cls.window = house()
        run(cls.doc, "doc.finish.rooms", {"false_ceiling": "teto_gesso", "ceiling_height": 2.4})
        run(cls.doc, "doc.techdoc.configure", {"phase": "execucao"})
        run(cls.doc, "doc.details.register")
        run(cls.doc, "doc.details.draw")
        cls.data = run(cls.doc, "doc.spec.generate", {"document": BOOK}).data
        cls.book = techdoc.state(cls.doc)["documents"][BOOK]["current"]
        cls.reading = techdoc.read(cls.doc)
        cls.register = techdoc.state(cls.doc)["details"]

    def blocks(self, kind):
        return [b for b in self.book["blocks"] if b["kind"] == kind]

    def article(self, spec):
        return rows_of(next(b for b in self.book["blocks"] if b["kind"] == "table" and b.get("clause") == spec))

    def number(self, template):
        return next(e["number"] for e in self.register.values() if e["template"] == template)

    def test_by_chapter_only_those_with_works(self):
        self.assertEqual((self.data["version"], self.data["state"]), (1, "incompleto"))
        headings = [b["text"] for b in self.blocks("heading")]
        self.assertEqual(headings[0], "Disposições gerais")
        codes = [h.split(".", 1)[0] for h in headings[1:]]
        self.assertEqual(codes, sorted(codes))
        self.assertTrue({"05", "06", "08", "09", "10", "11", "13", "14"} <= set(codes), codes)
        self.assertNotIn("02", codes)                           # (nothing demolished: no demolitions chapter)
        self.assertNotIn("15", codes)                           # (no plumbing in the model)
        titles = [b["text"] for b in self.blocks("subheading")]
        self.assertIn("06.01 Alvenaria de blocos — ESP-ALV-001", titles)
        self.assertIn("13.01 Caixilharia exterior — ESP-CAI-001", titles)
        self.assertIn("10.04 Teto falso — ESP-TF-001", titles)
        self.assertIn("{} artigo(s)".format(len(titles)), self.data["lines"][0])

    def test_what_only_a_product_can_say_is_to_be_defined(self):
        for table in self.blocks("table"):
            rows = rows_of(table)
            for key in kn.PRODUCT_FIELDS:
                self.assertEqual(rows[kn.SPEC_FIELD_NAMES[key]], "[por definir]", (table["id"], key))
            self.assertTrue(table["missing"])
        general = [b for b in self.book["blocks"] if b["section"] == "geral"]
        self.assertEqual([b["origin"] for b in general], ["auto", "auto", "prompt"])  # (heading, origin, his part)

    def test_measured_in_the_model_and_how(self):
        walls = [w for w in self.reading.walls if w.system in ("parede_dupla", "alvenaria_bloco")]
        area = round(sum(w.length * (w.top - w.base) for w in walls), 2)
        blocks = self.article("alvenaria_blocos")
        self.assertTrue(blocks["Medição no modelo"].startswith("{} m²".format(str(area).replace(".", ","))),
                        blocks["Medição no modelo"])
        self.assertIn("sem descontar os vãos", blocks["Medição no modelo"])
        self.assertEqual(blocks["Unidade de medição"], "m²")
        windows = self.article("caixilharia")
        self.assertTrue(windows["Medição no modelo"].startswith("1 un"))
        self.assertIn("área da cobertura em planta", self.article("cobertura_plana_impermeabilizacao")
                      ["Medição no modelo"])
        # (0.711: measured — the plastered faces, the slabs' concrete; before, «por medir»)
        self.assertIn("faces rebocadas das paredes", self.article("reboco")["Medição no modelo"])
        self.assertIn("m³ — lajes", self.article("betao_armado")["Medição no modelo"])
        self.assertIn("área dos revestimentos colocados", self.article("teto_falso")["Medição no modelo"])
        self.assertIn("Instalação sanitária", self.article("revestimento_ceramico")["Localização no modelo"])
        self.assertIn("Azulejo", self.article("revestimento_ceramico")["Sistemas e acabamentos do modelo"])

    def test_linked_to_the_details_and_the_maps(self):
        windows = self.article("caixilharia")
        for template in ("janela_ombreira", "janela_verga", "janela_peitoril"):
            self.assertIn(self.number(template), windows["Pormenores"])
        self.assertIn("folha «Pormenores construtivos", windows["Pormenores"])
        self.assertIn("Mapa de vãos", windows["Mapas"])
        door = self.article("carpintarias")                     # (the timber door's threshold: its own element)
        self.assertIn(self.number("porta_soleira"), door["Pormenores"])
        self.assertIn(self.number("teto_falso"), self.article("teto_falso")["Pormenores"])
        self.assertNotIn(self.number("teto_falso"), self.article("reboco")["Pormenores"])
        self.assertEqual(self.article("betao_armado")["Pormenores"], "Sem pormenor na lista de pormenores.")
        self.assertIn("Mapa de acabamentos: por gerar", self.article("pavimento_ceramico")["Mapas"])

    def test_the_files_have_an_outline(self):
        with tempfile.TemporaryDirectory() as folder:
            files = run(self.doc, "doc.spec.export", {"document": BOOK, "formats": ["docx", "odt", "html"],
                                                      "folder": folder}).data["files"]
            with zipfile.ZipFile(files[0]) as z:
                self.assertIn("Heading2", z.read("word/document.xml").decode("utf-8"))
            with zipfile.ZipFile(files[1]) as z:
                self.assertIn("text:outline-level='2'", z.read("content.xml").decode("utf-8"))
            with open(files[2], encoding="utf-8") as f:
                page = f.read()
            self.assertIn("<h3>06.01 Alvenaria de blocos", page)
            self.assertIn('<span class="pending">[por definir]</span>', page)


class CrossReferences(unittest.TestCase):
    """(0.707) Each detail says which articles of the specification book specify what it draws — in its notes and
    in the index (on its sheet and from doc.details.index): the codes before the book is made, its article numbers
    after."""

    def notes(self, doc, template):
        st = techdoc.state(doc)["details"]
        key = next(k for k, e in st.items() if e["template"] == template)
        drawing = dd.drawing(doc, key, "")
        return [a[3] for a in drawing.annotations if a[0] == "text"]

    def test_before_and_after_the_book(self):
        doc, _outer, _inner, _window = house()
        run(doc, "doc.techdoc.configure", {"phase": "execucao"})
        run(doc, "doc.details.register")
        self.assertIn("Especificação: ESP-CAI-001 Caixilharia exterior (caderno de encargos por gerar).",
                      self.notes(doc, "janela_peitoril"))
        rows = {r[0]: r for r in dd.index_table(doc).rows}
        header = dd.index_table(doc).header
        self.assertEqual(header[4], "Caderno")
        number = next(e["number"] for e in techdoc.state(doc)["details"].values() if e["template"] == "porta_soleira")
        self.assertEqual(rows[number][4], "ESP-CAR-001, ESP-CAI-001")

        run(doc, "doc.spec.generate", {"document": BOOK})
        self.assertIn("Caderno de encargos: art. 11.01 Portas de madeira; 13.01 Caixilharia exterior.",
                      self.notes(doc, "porta_soleira"))
        rows = {r[0]: r for r in dd.index_table(doc).rows}
        self.assertEqual(rows[number][4], "art. 11.01, 13.01")
        ground = next(e["number"] for e in techdoc.state(doc)["details"].values() if e["template"] == "parede_terreno")
        self.assertEqual(rows[ground][4], "—")                 # (no article lists it: none claimed)
        self.assertFalse([x for x in self.notes(doc, "parede_terreno") if "aderno" in x or "Especifica" in x])
        index = {r["number"]: r for r in run(doc, "doc.details.index").data["rows"]}
        self.assertEqual([a["number"] for a in index[number]["articles"]], ["11.01", "13.01"])
        self.assertEqual(index[ground]["articles"], [])

    def test_the_same_numbers_as_the_book(self):
        doc, _outer, _inner, _window = house()
        run(doc, "doc.techdoc.configure", {"phase": "execucao"})
        run(doc, "doc.details.register")
        run(doc, "doc.spec.generate", {"document": BOOK})
        book = techdoc.state(doc)["documents"][BOOK]["current"]
        titles = {b["clause"]: b["text"].split(" ", 1)[0] for b in book["blocks"] if b["kind"] == "subheading"}
        for number, found in techdoc.articles_of_details(doc).items():
            for article, code, _name in found:
                spec = next(k for k, s in kn.SPECS.items() if s.code == code)
                self.assertEqual(titles[spec], article, (number, code))


class Changes(unittest.TestCase):
    def test_his_text_kept_the_check_and_out_of_date(self):
        doc, _outer, _inner, window = house()
        run(doc, "doc.spec.generate", {"document": BOOK})
        run(doc, "doc.spec.paragraph", {"document": BOOK, "section": "cap06",
                                        "text": "Os blocos são de betão leve, de fabrico certificado."})
        run(doc, "doc.spec.paragraph", {"document": BOOK, "section": "geral", "text": "Condições do contrato."})
        data = run(doc, "doc.spec.generate", {"document": BOOK}).data
        self.assertEqual(data["version"], 2)
        book = techdoc.state(doc)["documents"][BOOK]["current"]
        texts = [(b["section"], b.get("text"), b["origin"]) for b in book["blocks"] if b["kind"] == "paragraph"]
        self.assertIn(("cap06", "Os blocos são de betão leve, de fabrico certificado.", "manual"), texts)
        self.assertNotIn("prompt", {o for s, _t, o in texts if s == "geral"})    # (written: no more to write)
        findings = run(doc, "doc.spec.check").data["findings"]
        book_findings = [f for f in findings if f["document"] == BOOK]
        self.assertFalse([f for f in book_findings if f["code"] == "stale"])
        self.assertTrue([f for f in book_findings if f["code"] == "missing"])
        steps = doc.undo_mark()
        self.assertFalse(run(doc, "doc.spec.generate", {"document": BOOK}).data["changed_text"])
        self.assertEqual(doc.undo_mark(), steps)

        bim.delete(doc, [window])                               # (a window less: one unit less — out of date)
        after = [f for f in run(doc, "doc.spec.check").data["findings"] if f["document"] == BOOK]
        self.assertIn("stale", {f["code"] for f in after})
        data = run(doc, "doc.spec.generate", {"document": BOOK}).data
        self.assertEqual(data["version"], 3)
        book = techdoc.state(doc)["documents"][BOOK]["current"]
        self.assertNotIn("caixilharia", {b.get("clause") for b in book["blocks"]})  # (no window: no article)

    def test_run_as_an_automation(self):
        doc, _outer, _inner, _window = house()
        ran = automation.run(doc, native.get(BOOK), {})
        self.assertEqual(ran.state, "done")
        self.assertEqual(techdoc.state(doc)["documents"][BOOK]["version"], 1)
        self.assertFalse(commands.run(doc, "doc.spec.paragraph", {"document": BOOK, "section": "cap99",
                                                                   "text": "x"}).ok)

    def test_compare_sees_an_article_change(self):
        a = {"blocks": [{"id": "t:x", "kind": "table", "rows": [["a", "b"], ["1", "2"]]}]}
        b = {"blocks": [{"id": "t:x", "kind": "table", "rows": [["a", "b"], ["1", "3"]]}]}
        self.assertEqual(dm.compare(a, b), ([], [], ["t:x"]))


if __name__ == "__main__":
    unittest.main()
