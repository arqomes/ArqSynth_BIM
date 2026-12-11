"""0.701 — AutoDetails and AutoSpecification, the pure part (docs/ARQSYNTH_AUTODETAILS_AUTOSPEC.md): conditions and
fields with no code run, the construction knowledge library, the junction engine on plain data (known geometry),
grouping of repeated junctions, what each phase asks for, the written documents composed from facts, the audit of
what is written, and the editable files. The project's side: tests/test_techdoc_doc.py."""

import os
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from arqbim.core.techdoc import conditions as cond  # noqa: E402
from arqbim.core.techdoc import documents as dm  # noqa: E402
from arqbim.core.techdoc import junctions as jn  # noqa: E402
from arqbim.core.techdoc import knowledge as kn  # noqa: E402
from arqbim.core.techdoc import requirements as rq  # noqa: E402
from arqbim.core.techdoc import writers  # noqa: E402

BLOCK = (jn.Layer("reboco", "Reboco", 0.02, "finish1", "plaster"), jn.Layer("bloco", "Bloco", 0.16, "structure",
                                                                          "brick"),
         jn.Layer("reboco", "Reboco", 0.02, "finish1", "plaster"))
DOUBLE = (jn.Layer("reboco", "Reboco", 0.02, "finish1", "plaster"), jn.Layer("bloco", "Bloco", 0.15, "structure",
                                                                           "brick"),
          jn.Layer("xps", "XPS", 0.04, "thermal", "insulation"), jn.Layer("tijolo_11", "Tijolo", 0.11, "substrate",
                                                                         "brick"),
          jn.Layer("reboco", "Reboco", 0.015, "finish1", "plaster"))


def box_walls(storey="s0", base=0.0, top=2.8, layers=DOUBLE, thickness=0.335, w=8.0, d=6.0, status=""):
    pts = ((0, 0), (w, 0), (w, d), (0, d))
    return [jn.Wall("{}w{}".format(storey, k), "", storey, pts[k], pts[(k + 1) % 4], thickness, base, top, layers,
                    True, "", "parede_dupla", status) for k in range(4)]


class Conditions(unittest.TestCase):
    def test_operators(self):
        facts = {"roof.flat": True, "n": 3, "uses": ["sala", "quarto"], "phase": "execucao"}
        self.assertTrue(cond.holds({"fact": "roof.flat", "op": "true"}, facts))
        self.assertTrue(cond.holds({"fact": "n", "op": "gt", "value": 2}, facts))
        self.assertTrue(cond.holds({"fact": "uses", "op": "has", "value": "sala"}, facts))
        self.assertTrue(cond.holds({"fact": "phase", "op": "in", "value": ["execucao", "fabrico"]}, facts))
        self.assertTrue(cond.holds({"all": [{"fact": "n", "op": "ge", "value": 3},
                                            {"not": {"fact": "roof.flat", "op": "false"}}]}, facts))
        self.assertTrue(cond.holds({"fact": "lift", "op": "unknown"}, facts))
        # (a fact not there makes a comparison false: a clause about what is not known is not put in)
        self.assertFalse(cond.holds({"fact": "lift", "op": "ne", "value": 0}, facts))

    def test_no_code_runs_from_a_template(self):
        """A field is a name looked up — «{__class__}» or an attribute path is not a field, it stays text."""
        text, missing = cond.fill("A {projeto.nome} {__class__} {x.__init__} {0}", {"projeto.nome": "Casa"})
        self.assertEqual(text, "A Casa {__class__} [por definir: x.__init__] {0}")
        self.assertEqual(missing, ["x.__init__"])
        self.assertTrue(cond.check({"fact": "a", "op": "exec"}))
        self.assertTrue(cond.check({"fact": "a", "op": "eq", "code": "x"}))

    def test_a_field_not_known_is_marked_not_guessed(self):
        text, missing = cond.fill("Requerente: {projeto.cliente}.", {}, names={"projeto.cliente": "requerente"})
        self.assertEqual(text, "Requerente: [por definir: requerente].")
        self.assertEqual(missing, ["projeto.cliente"])
        self.assertEqual(cond.words(12.5), "12,5")
        self.assertEqual(cond.words(["a", "b", "c"]), "a, b e c")


class Library(unittest.TestCase):
    def test_systems_recognised_from_the_layers(self):
        as_rows = [(l.material, l.category, l.thickness, l.function) for l in BLOCK]
        self.assertEqual(kn.wall_system(as_rows), "alvenaria_bloco")
        self.assertEqual(kn.wall_system([(l.material, l.category, l.thickness, l.function) for l in DOUBLE]),
                         "parede_dupla")
        self.assertEqual(kn.wall_system([("concreto", "concrete", 0.2, "structure")]), "betao_armado")
        self.assertEqual(kn.wall_system([("gesso", "gypsum", 0.0125, ""), ("la", "insulation", 0.075, ""),
                                         ("gesso", "gypsum", 0.0125, "")]), "gesso_cartonado")
        self.assertEqual(kn.wall_system(as_rows, "steel"), "lsf")          # (scenario 14: Light Steel Frame)
        self.assertEqual(kn.wall_system(as_rows, "wood"), "wood_frame")
        self.assertTrue(kn.SYSTEMS["lsf"].industrial)
        self.assertEqual(kn.frame_system("window", "aluminio"), "caixilharia_aluminio")
        self.assertEqual(kn.frame_system("window", ""), "caixilharia")

    def test_nothing_of_the_program_is_given_as_validated(self):
        for entry in list(kn.TEMPLATES.values()) + list(kn.SPECS.values()) + list(kn.CLAUSES.values()):
            self.assertEqual(entry.state, "por_rever")
            self.assertEqual(entry.source, kn.ORIGIN)
        for spec in kn.SPECS.values():                  # (scenario 22: no product's data is filled in)
            for key in kn.PRODUCT_FIELDS:
                self.assertEqual(spec.value(key), kn.UNDEFINED, (spec.key, key))

    def test_every_junction_kind_has_a_template_and_every_spec_a_chapter(self):
        covered = {k for t in kn.TEMPLATES.values() for k in t.junctions}
        self.assertEqual(set(jn.KINDS) - covered, set())
        for t in kn.TEMPLATES.values():
            self.assertIn(t.category, kn.CATEGORY_NAMES)
            for s in t.specs:
                self.assertIn(s, kn.SPECS)
        for s in kn.SPECS.values():
            self.assertIn(s.chapter, kn.CHAPTER_NAMES)

    def test_an_architects_file_is_checked_and_put_over(self):
        data = {"formato": kn.FORMAT, "versao": 1,
                "especificacoes": [{"chave": "reboco", "nome": "Reboco do atelier", "trabalho": "Reboco tradicional."}],
                "clausulas": [{"chave": "minha", "seccao": "final", "texto": "Texto {projeto.nome}.",
                               "quando": {"fact": "roof.flat", "op": "true"}}]}
        specs, clauses = kn.parse(data)
        self.assertEqual(specs["reboco"].value("work"), "Reboco tradicional.")
        self.assertEqual(clauses["minha"].section, "final")
        with self.assertRaises(kn.KnowledgeError):
            kn.parse({"formato": kn.FORMAT, "clausulas": [{"chave": "x", "seccao": "final", "texto": "t",
                                                           "quando": {"fact": "a", "op": "__import__"}}]})
        with tempfile.TemporaryDirectory() as folder:
            where = os.path.join(folder, "k.json")
            kn.export_file(where, kn.Library())
            with open(where, encoding="utf-8") as f:
                again, _clauses = kn.parse(__import__("json").load(f))
            self.assertEqual(set(again), set(kn.SPECS))
            lib = kn.load(where)
            self.assertFalse(lib.problems)


class Junctions(unittest.TestCase):
    def model(self, **kw):
        walls = box_walls(**kw)
        inner = jn.Wall("in", "", "s0", (4.0, 0.0), (4.0, 6.0), 0.2, 0.0, 2.8, BLOCK, False, "", "alvenaria_bloco")
        walls.append(inner)
        slab = jn.Slab("ground", "", "s0", ((0, 0), (8, 0), (8, 6), (0, 6)), -0.15, 0.0)
        return jn.Model(walls, [], [slab], [], [], 0.0)

    def kinds(self, found):
        out = {}
        for j in found:
            out[j.kind] = out.get(j.kind, 0) + 1
        return out

    def test_walls_meeting_wall_and_floor_and_the_ground(self):
        """(scenarios 1, 4) A box of double walls with an inner block wall on the ground slab: 4 L corners, 2 T, the
        inner wall on the floor, 4 outer walls at the ground, 2 build-ups."""
        found = jn.find(self.model())
        kinds = self.kinds(found)
        self.assertEqual(kinds["wall_wall"], 6)
        self.assertEqual(sorted(j.data["shape"] for j in found if j.kind == "wall_wall"), ["L"] * 4 + ["T"] * 2)
        self.assertEqual(kinds["wall_floor"], 1)
        self.assertEqual(kinds["wall_ground"], 4)
        self.assertEqual(kinds["wall_type"], 2)
        types = [j for j in found if j.kind == "wall_type" and j.exposure == "exterior"]
        self.assertEqual(types[0].data["wall_layers"], [["reboco", 20, "finish1"], ["bloco", 150, "structure"],
                                                         ["xps", 40, "thermal"], ["tijolo_11", 110, "substrate"],
                                                         ["reboco", 15, "finish1"]])
        self.assertEqual(types[0].complexity, 3)

    def test_a_window_and_a_door(self):
        """(scenario 2) An outside window: jamb, head and sill; an outside door: the threshold; an inside door:
        nothing to detail."""
        m = self.model()
        m.openings = [jn.Opening("win", "window", "s0w0", 2.0, 3.2, 1.0, 2.2, material="aluminio",
                                 system="caixilharia_aluminio"),
                      jn.Opening("door", "door", "s0w2", 1.0, 1.9, 0.0, 2.1, material="madeira"),
                      jn.Opening("in_door", "door", "in", 1.0, 1.8, 0.0, 2.0)]
        found = jn.find(m)
        kinds = self.kinds(found)
        self.assertEqual((kinds["window_jamb"], kinds["window_head"], kinds["window_sill"],
                          kinds["door_threshold"]), (1, 1, 1, 1))
        sill = next(j for j in found if j.kind == "window_sill")
        self.assertEqual(sill.data["sill_height"], 100)
        self.assertAlmostEqual(sill.where[2], 1.0)
        self.assertEqual(sill.data["frame_material"], "aluminio")

    def test_wall_and_column(self):
        """(scenario 3)"""
        m = self.model()
        m.columns = [jn.Column("c1", "", "s0", ((3.9, -0.1), (4.1, -0.1), (4.1, 0.1), (3.9, 0.1)), 0.0, 2.8,
                               "concreto")]
        found = [j for j in jn.find(m) if j.kind == "wall_column"]
        self.assertEqual(len(found), 2)                 # (the outer wall it stands in and the inner one at it)
        self.assertEqual(found[0].data["column_size"], [200, 200])

    def test_flat_roof_with_parapet_and_pitched_roof(self):
        """(scenarios 5, 6)"""
        m = self.model(top=4.0)
        m.slabs.append(jn.Slab("roof", "", "s0", ((0, 0), (8, 0), (8, 6), (0, 6)), 2.8, 3.0, roof=True))
        self.assertEqual(self.kinds(jn.find(m))["roof_parapet"], 4)
        parapet = next(j for j in jn.find(m) if j.kind == "roof_parapet")
        self.assertEqual(parapet.data["parapet_height"], 100)
        m = self.model()
        m.slabs.append(jn.Slab("roof", "", "s0", ((0, 0), (8, 0), (8, 6), (0, 6)), 2.9, 3.1, roof=True,
                               pitched=True))
        self.assertEqual(self.kinds(jn.find(m))["roof_eaves"], 4)
        m = self.model()
        m.slabs.append(jn.Slab("roof", "", "s0", ((0, 0), (8, 0), (8, 6), (0, 6)), 2.8, 3.0, roof=True))
        self.assertEqual(self.kinds(jn.find(m))["roof_edge"], 4)

    def test_wet_room_and_shower(self):
        """(scenarios 7, 8)"""
        m = self.model()
        m.rooms = [jn.Room("ws", "IS", "instalacao_sanitaria", "s0", ((0, 0), (4, 0), (4, 6), (0, 6)),
                           contents=("duche", "lavatorio")),
                   jn.Room("sala", "Sala", "sala", "s0", ((4, 0), (8, 0), (8, 6), (4, 6)))]
        kinds = self.kinds(jn.find(m))
        self.assertEqual((kinds["wet_room"], kinds["shower_drain"]), (1, 1))

    def test_new_meeting_existing(self):
        """(scenario 15)"""
        m = self.model(status="EXISTING")
        m.walls[-1].status = "NEW"
        kinds = self.kinds(jn.find(m))
        self.assertEqual(kinds["new_existing"], 2)      # (the new inner wall's two ends on the existing walls)

    def test_the_outside_is_found_by_the_geometry(self):
        m = self.model()
        for w in m.walls:
            w.external = True                           # (as a property wrongly derived)
        jn.mark_exterior(m)
        self.assertEqual([w.external for w in m.walls], [True] * 4 + [False])

    def test_lone_wall_keeps_its_flag(self):
        m = jn.Model([jn.Wall("g", "", "s0", (0, 0), (5, 0), 0.2, 0, 1.0, BLOCK, True)], [], [], [], [])
        jn.mark_exterior(m)
        self.assertTrue(m.walls[0].external)


class Grouping(unittest.TestCase):
    def test_repeated_on_several_storeys_is_one_typical_detail(self):
        """(scenario 16) The same box on three storeys: one solution for the 12 corners, one for the walls at the
        ground; (17) the same box with thicker block walls is a variant, not the same detail."""
        walls = box_walls("s0") + box_walls("s1", 2.8, 5.6) + box_walls("s2", 5.6, 8.4)
        groups = jn.group(jn.find(jn.Model(walls, [], [], [], [], 0.0)))
        corners = [g for g in groups if g.kind == "wall_wall"]
        self.assertEqual(len(corners), 1)
        self.assertEqual(corners[0].count, 12)
        self.assertEqual(corners[0].storeys, ("s0", "s1", "s2"))
        thicker = box_walls("t", layers=DOUBLE[:1] + (jn.Layer("bloco", "Bloco", 0.20, "structure", "brick"),)
                            + DOUBLE[2:], thickness=0.385)
        groups = jn.group(jn.find(jn.Model(box_walls("s0") + [
            jn.Wall(w.guid, "", w.storey, (w.a[0] + 20, w.a[1]), (w.b[0] + 20, w.b[1]), w.thickness, w.base,
                    w.top, w.layers, True) for w in thicker], [], [], [], [], 0.0)))
        types = [g for g in groups if g.kind == "wall_type"]
        self.assertEqual([g.variant for g in types], [0, 1])

    def test_alike_by_look_is_not_alike(self):
        """Same thickness, a different material: another solution."""
        a = (jn.Layer("bloco", "Bloco", 0.2, "structure", "brick"),)
        b = (jn.Layer("concreto", "Betão", 0.2, "structure", "concrete"),)
        self.assertNotEqual(jn.signature("wall_type", "exterior", {"wall_layers": jn._layers_key(a)}),
                            jn.signature("wall_type", "exterior", {"wall_layers": jn._layers_key(b)}))


class Requirements(unittest.TestCase):
    def groups(self):
        walls = box_walls()
        openings = [jn.Opening("win", "window", "s0w0", 2.0, 3.2, 1.0, 2.2, system="caixilharia")]
        inner = jn.Wall("in", "", "s0", (4.0, 0.0), (4.0, 6.0), 0.2, 0.0, 2.8, BLOCK, False)
        return jn.group(jn.find(jn.Model(walls + [inner], openings, [], [], [], 0.0)))

    def test_what_each_phase_asks(self):
        lib = kn.Library()
        early = rq.analyse(self.groups(), lib, "estudo_previo")
        self.assertEqual({n.kind for n in early}, {"wall_type"})
        licence = {n.kind for n in rq.analyse(self.groups(), lib, "licenciamento")}
        self.assertIn("window_sill", licence)
        self.assertNotIn("wall_wall", licence)
        execution = {n.kind for n in rq.analyse(self.groups(), lib, "execucao")}
        self.assertIn("wall_wall", execution)
        economical = {n.kind for n in rq.analyse(self.groups(), lib, "execucao", "economica")}
        self.assertNotIn("wall_wall", economical)

    def test_templates_matched_and_the_designer_wins(self):
        lib = kn.Library()
        found = rq.analyse(self.groups(), lib, "licenciamento")
        sill = next(n for n in found if n.kind == "window_sill")
        self.assertEqual(sill.template, "janela_peitoril")
        again = rq.analyse(self.groups(), lib, "licenciamento", choices={sill.key: {"accepted": False}})
        self.assertFalse(next(n for n in again if n.key == sill.key).accepted)
        corner = next(g for g in self.groups() if g.kind == "wall_wall")
        added = rq.analyse(self.groups(), lib, "licenciamento", choices={corner.signature: {"accepted": True}})
        self.assertIn("wall_wall", {n.kind for n in added})


FACTS = {"projeto.nome": "Casa A", "projeto.fase": "Licenciamento", "building.storeys": 2,
         "building.storey_names": ["Térreo", "Piso 1"], "rooms.count": 5, "rooms.area": 92.4, "roof.flat": True,
         "roof.pitched": False, "roof.flat_area": 60.0, "walls.count": 8, "walls.systems": ["Alvenaria de blocos"],
         "walls.exterior": ["Parede dupla (33,5 cm)"], "structure.any": False,
         "_storeys": [{"name": "Térreo", "level": 0.0, "rooms": [
             {"name": "Sala", "use": "sala", "use_name": "Sala", "area": 30.0},
             {"name": "Cozinha", "use": "cozinha", "use_name": "Cozinha", "area": 12.0}]}]}


class Documents(unittest.TestCase):
    def test_clauses_by_condition(self):
        """(scenario 43 of the request) A flat roof's clause, not a pitched roof's; no lift chapter without a lift;
        the client not known is marked, not invented; the designer's sections are left to him."""
        d = dm.compose("memoria_descritiva", FACTS, kn.Library())
        text = dm.plain(d.to_dict())
        self.assertIn("Cobertura plana (60 m²).", text)
        self.assertNotIn("inclinada", text)
        self.assertNotIn("elevador", text)
        self.assertIn("Requerente: [por definir: requerente].", text)
        self.assertIn("projeto.cliente", d.missing)
        self.assertEqual({b.section for b in d.prompts} >= {"objetivos", "organizacao", "ambiente", "final"}, True)
        self.assertIn("Sala (30 m²)", text)
        self.assertIn("remete-se para o projeto de estruturas", text)     # (scenario 32)

    def test_the_designers_paragraphs(self):
        """(scenario 24) His paragraph is kept; locked over a clause it stands in its place."""
        manual = {"coberturas": [{"id": "c:cob_plana", "text": "Cobertura plana invertida.", "locked": True}],
                  "objetivos": [{"id": "m:objetivos:1", "text": "Reabilitar a casa da família.", "locked": False}]}
        d = dm.compose("memoria_descritiva", FACTS, kn.Library(), manual)
        blocks = {b.id: b for b in d.blocks}
        self.assertEqual(blocks["c:cob_plana"].text, "Cobertura plana invertida.")
        self.assertEqual(blocks["c:cob_plana"].origin, "manual")
        self.assertEqual(blocks["m:objetivos:1"].origin, "manual")
        self.assertNotIn("p:objetivos", blocks)        # (written by him: no prompt left)

    def test_storeys_described_at_three_levels(self):
        for level, kind in (("resumida", "paragraph"), ("convencional", "list"), ("detalhada", "table")):
            d = dm.compose("memoria_descritiva", FACTS, kn.Library(), level=level)
            self.assertIn(kind, {b.kind for b in d.blocks if b.section == "pisos" and b.id.startswith("pisos:")})

    def test_audit_finds_the_contradiction(self):
        """(scenario 23) The report says 15 cm block walls; the model's are 20 cm: said, with where — not
        corrected. A lift named that the model has not: said. The model changed since: out of date."""
        manual = {"paredes": [{"id": "m:paredes:1", "text": "As paredes são em alvenaria de blocos de 15 cm. "
                               "O edifício tem elevador.", "locked": True}]}
        d = dm.compose("memoria_descritiva", FACTS, kn.Library(), manual).to_dict()
        found = dm.audit(d, FACTS, {20.0, 33.5})
        codes = [f.code for f in found]
        self.assertIn("thickness", codes)
        self.assertIn("claim", codes)
        self.assertNotIn("stale", codes)
        later = dict(FACTS, **{"rooms.count": 6})
        self.assertIn("stale", [f.code for f in dm.audit(d, later, {20.0})])
        fine = dm.audit(d, FACTS, {15.0, 33.5})
        self.assertNotIn("thickness", [f.code for f in fine])

    def test_versions_compared(self):
        a = dm.compose("memoria_descritiva", FACTS, kn.Library()).to_dict()
        b = dm.compose("memoria_descritiva", dict(FACTS, **{"roof.flat_area": 70.0}), kn.Library()).to_dict()
        added, removed, changed = dm.compare(a, b)
        self.assertEqual((added, removed, changed), ([], [], ["c:cob_plana"]))

    def test_the_editable_files(self):
        """(scenario 27) .docx and .odt that open: the parts a word processor needs, the headings as headings."""
        d = dm.compose("memoria_descritiva", FACTS, kn.Library()).to_dict()
        with tempfile.TemporaryDirectory() as folder:
            docx, odt = os.path.join(folder, "m.docx"), os.path.join(folder, "m.odt")
            writers.write_docx(docx, d, "Casa A")
            writers.write_odt(odt, d, "Casa A")
            with zipfile.ZipFile(docx) as z:
                self.assertIn("word/document.xml", z.namelist())
                body = z.read("word/document.xml").decode("utf-8")
                self.assertIn("Heading1", body)
                self.assertIn("Cobertura plana (60 m²).", body)
                __import__("xml.dom.minidom").dom.minidom.parseString(body)
            with zipfile.ZipFile(odt) as z:
                self.assertEqual(z.namelist()[0], "mimetype")
                self.assertEqual(z.read("mimetype"), b"application/vnd.oasis.opendocument.text")
                content = z.read("content.xml").decode("utf-8")
                self.assertIn("text:h", content)
                __import__("xml.dom.minidom").dom.minidom.parseString(content)
            page = dm.html(d, "Casa A")
            self.assertIn('class="pending"', page)
            self.assertIn("class='prompt'", page)


if __name__ == "__main__":
    unittest.main()
