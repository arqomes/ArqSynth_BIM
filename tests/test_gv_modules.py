"""0.573 — Aprimorar o Gráfico Visual, steps 1–4: 3D modules in each cell, variants, bricks, fins; on the wall."""

import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from arqbim.core import modules as mods  # noqa: E402
from arqbim.core.graph import Graph, operators, templates  # noqa: E402


def panel_graph(*chain):
    g = Graph()
    p = g.add_node("painel_plano", {"largura": 2.4, "altura": 1.8, "margem": 0.0})
    return g, p


class Modules(unittest.TestCase):
    def test_each_kind_is_a_mesh(self):
        for kind in mods.KINDS:
            with self.subTest(kind):
                v, t = mods.unit(kind, 0.3, 0.3, 0.1, 0.4, (0.3, 0.2))
                self.assertGreater(len(t), 3)
                self.assertTrue(t.max() < len(v))
                self.assertAlmostEqual(v[:, 2].min(), 0.0, places=6)
                self.assertLessEqual(v[:, 2].max(), 0.1 + 1e-9)

    def test_placed_and_modulated(self):
        g, p = panel_graph()
        q = g.add_node("grelha", {"passo": 0.3})
        d = g.add_node("gradiente", {"angulo": 90.0})
        m = g.add_node("colocar_modulo", {"forma": "piramide", "prof_min": 0.02, "prof_max": 0.2})
        for a, o, b, i in ((p, "painel", q, "painel"), (p, "painel", d, "painel"), (q, "pontos", m, "pontos"),
                           (d, "campo", m, "campo")):
            g.connect(a, o, b, i)
        out = g.evaluate()[m]["malha"]
        v = np.asarray(out["verts"])
        tips = v[v[:, 2] > 0.01]                                         # (each pyramid's tip: as deep as the
        self.assertGreater(np.ptp(tips[:, 2]), 0.1)                      # modulator says there — from 2 to 20 cm)
        self.assertEqual(out["modules"], len(g.evaluate()[q]["pontos"]["xy"]))

    def test_variants_checkerboard(self):
        g, p = panel_graph()
        q = g.add_node("grelha", {"passo": 0.3})
        m = g.add_node("modulos_variados", {"forma_a": "cubo", "forma_b": "nenhum", "regra": "xadrez"})
        g.connect(p, "painel", q, "painel")
        g.connect(q, "pontos", m, "pontos")
        out = g.evaluate()[m]["malha"]
        self.assertAlmostEqual(out["variants"]["A"], out["variants"]["B"], delta=1)

    def test_bricks_missing_and_fins_turned(self):
        g, p = panel_graph()
        a = g.add_node("atrator", {"x": 1.2, "y": 0.9, "raio": 0.8})
        t = g.add_node("tijolos", {"modula": "faltar", "limiar": 0.5})
        t0 = g.add_node("tijolos")
        g.connect(p, "painel", t, "painel")
        g.connect(p, "painel", t0, "painel")
        g.connect(a, "campo", t, "campo")
        res = g.evaluate()
        self.assertLess(res[t]["malha"]["modules"], res[t0]["malha"]["modules"])
        f = g.add_node("aletas", {"angulo": 60.0})
        d = g.add_node("gradiente", {"angulo": 0.0})
        g.connect(p, "painel", f, "painel")
        g.connect(p, "painel", d, "painel")
        g.connect(d, "campo", f, "campo")
        v = np.asarray(g.evaluate()[f]["malha"]["verts"])
        self.assertGreater(v[:, 2].max(), 0.2)


class OnTheWall(unittest.TestCase):
    def test_template_applied_and_follows(self):
        from arqbim.ifc import catalog
        from arqbim.model import bim
        from arqbim.model.document import Document
        doc = Document()
        wall = bim.add_wall(doc, np.array((0.0, 0.0, 0.0)), np.array((4.0, 0.0, 0.0)), catalog.BY_KEY["parede_alv_20"])
        made = operators.apply_to(doc, templates.make("funis_graduados"), wall, "frente")
        self.assertEqual(len(made), 1)
        e = doc.ifc.by_guid(made[0])
        self.assertEqual(doc.ifc._params(e)["Elemento"], "gv_modules")
        self.assertTrue(doc.ifc._params(e)["Operador"])
        v, _f = doc.ifc.triangulate([made[0]])[made[0]]
        v = np.asarray(v)
        self.assertGreater(v[:, 1].max(), 0.1 + 0.05)       # (out of the wall's front face)
        x0 = v[:, 0].min()
        bim.move(doc, [wall], np.array((1.0, 0.0, 0.0))) if hasattr(bim, "move") else None
        v2, _f = doc.ifc.triangulate([made[0]])[made[0]]
        if hasattr(bim, "move"):
            self.assertAlmostEqual(np.asarray(v2)[:, 0].min(), x0 + 1.0, places=3)


if __name__ == "__main__":
    unittest.main()


class Player(unittest.TestCase):
    """(0.574) The GV Player: the measures in sight in the element's Properties; a preset."""

    def test_play_and_preset(self):
        import tempfile
        from arqbim.ifc import catalog
        from arqbim.model import bim
        from arqbim.model.document import Document
        os.environ["ARQSYNTH_HOME"] = tempfile.mkdtemp(prefix="arqsynth_player_")
        doc = Document()
        wall = bim.add_wall(doc, np.array((0.0, 0.0, 0.0)), np.array((4.0, 0.0, 0.0)), catalog.BY_KEY["parede_alv_20"])
        g = operators.apply_to(doc, templates.make("funis_graduados"), wall, "frente")[0]
        rows = operators.player(doc, g)
        names = [r[1] for r in rows]
        self.assertIn("passo", names)
        self.assertIn("forma", names)
        n0 = doc.ifc._params(doc.ifc.by_guid(g))["Modulos"]
        grid = next(r for r in rows if r[1] == "passo")
        operators.play(doc, g, {(grid[0], "passo"): 0.6})
        n1 = doc.ifc._params(doc.ifc.by_guid(g))["Modulos"]
        self.assertLess(n1, n0)
        self.assertAlmostEqual(next(r for r in operators.player(doc, g) if r[1] == "passo")[4], 0.6)
        doc.undo()
        self.assertEqual(doc.ifc._params(doc.ifc.by_guid(g))["Modulos"], n0)
        slug = operators.save("Funis de teste", templates.make("funis_graduados"),
                              exposed=templates.make("funis_graduados").exposed)
        operators.save_preset(slug, "Grande", {(grid[0], "passo"): 0.9})
        self.assertIn("Grande", operators.presets_of(slug))


class FabricationPanels(unittest.TestCase):
    """(0.575) One design cut in panels: numbered, the same ones one type, a DXF per type."""

    def _graph(self, attractor):
        g = Graph()
        p = g.add_node("painel_plano", {"largura": 6.0, "altura": 1.2, "margem": 0.0})
        s = g.add_node("subdividir", {"colunas": 4, "linhas": 1, "junta": 0.01})
        q = g.add_node("grelha", {"passo": 0.1})
        f = g.add_node("perfurar", {"d_min": 0.01, "d_max": 0.03})
        k = g.add_node("paineis_fabrico", {"material": "alumínio"})
        for a, o, b, i in ((p, "painel", s, "painel"), (s, "painel", q, "painel"), (q, "pontos", f, "pontos"),
                           (f, "furos", k, "furos")):
            g.connect(a, o, b, i)
        if attractor:
            a = g.add_node("atrator", {"x": 0.5, "y": 0.6, "raio": 2.0})
            g.connect(a, "campo", f, "campo")
        return g, k

    def test_types(self):
        import tempfile
        g, k = self._graph(False)
        rep = g.evaluate()[k]["relatorio"]
        self.assertEqual(rep["panels"], 4)
        self.assertEqual(rep["types"], 1)
        self.assertGreater(rep["mass"], 10.0)
        g, k = self._graph(True)
        folder = tempfile.mkdtemp()
        g.set_param(k, "pasta", folder)
        rep = g.evaluate()[k]["relatorio"]
        self.assertGreater(rep["types"], 1)
        self.assertEqual(len([n for n in os.listdir(folder) if n.endswith(".dxf")]), rep["types"])


class Marks(unittest.TestCase):
    """(0.576) Text, a logo from a drawing, halftone."""

    def test_text_logo_halftone(self):
        import tempfile
        from arqbim.core.graph import nodes_marks as nm
        from arqbim.model import dxf
        f = nm.texto("I", 0.0, 0.0, 1.0, True, 0.0, False)["campo"]
        shape = nm.text_shape("I", 1.0)
        c = shape.representative_point()
        self.assertEqual(f(np.array([[c.x, c.y]]))[0], 1.0)
        self.assertEqual(f(np.array([[5.0, 5.0]]))[0], 0.0)
        w = dxf._Writer()
        w.polyline("LOGO", [(0, 0), (1000, 0), (1000, 500), (0, 500)], closed=True)
        path = os.path.join(tempfile.mkdtemp(), "logo.dxf")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(w.document({"LOGO": 7}))
        logo = nm.forma_ficheiro(path, 1.0, 1.0, 2.0, 0.0, False)["campo"]
        self.assertEqual(logo(np.array([[2.0, 1.4]]))[0], 1.0)
        self.assertEqual(logo(np.array([[0.5, 0.5]]))[0], 0.0)
        g = Graph()
        p = g.add_node("painel_plano", {"largura": 2.0, "altura": 1.0})
        q = g.add_node("grelha", {"passo": 0.05})
        d = g.add_node("gradiente", {"angulo": 0.0})
        m = g.add_node("meio_tom")
        for a, o, b, i in ((p, "painel", q, "painel"), (p, "painel", d, "painel"), (q, "pontos", m, "pontos"),
                           (d, "campo", m, "campo")):
            g.connect(a, o, b, i)
        res = g.evaluate()
        n_all, kept = len(res[q]["pontos"]["xy"]), res[m]["pontos"]["xy"]
        self.assertAlmostEqual(len(kept) / n_all, 0.5, delta=0.08)       # (a gradient: about half kept)
        self.assertGreater((kept[:, 0] > 1.0).sum(), (kept[:, 0] < 1.0).sum())   # (more where it is strong)


class ReadyGraphs(unittest.TestCase):
    def test_new_templates_work(self):
        from arqbim.core.graph import nodes_3d
        nodes_3d.MODEL["doc"] = None
        for key in ("funis_graduados", "tijolo_rodado", "brises_rotativos", "fachada_em_paineis", "nome_em_furos",
                    "favo_fundo"):
            g = templates.make(key)
            g.evaluate()
            self.assertEqual(g.errors, {}, key)
            self.assertTrue(g.exposed, key)


class DeepHoles(unittest.TestCase):
    """(0.577) A thick panel, each hole a tunnel through it (straight or tapered)."""

    def test_tunnels(self):
        from arqbim.core.mesh import TriMesh
        g = Graph()
        p = g.add_node("painel_plano", {"largura": 1.0, "altura": 0.6, "margem": 0.05})
        q = g.add_node("grelha", {"passo": 0.2})
        f = g.add_node("perfurar", {"d_min": 0.08, "d_max": 0.08})
        m = g.add_node("furos_fundos", {"profundidade": 0.12, "afunilar": 0.5})
        for a, o, b, i in ((p, "painel", q, "painel"), (q, "pontos", f, "pontos"), (f, "furos", m, "furos")):
            g.connect(a, o, b, i)
        out = g.evaluate()
        mesh = out[m]["malha"]
        v = np.asarray(mesh["verts"])
        self.assertAlmostEqual(v[:, 2].max(), 0.12, places=6)
        self.assertAlmostEqual(v[:, 2].min(), 0.0, places=6)
        self.assertEqual(mesh["modules"], len(out[q]["pontos"]["xy"]))
        self.assertTrue(TriMesh(v, np.asarray(mesh["tris"])).is_closed())


class CurvesRibsLines(unittest.TestCase):
    """(0.578) Modules round a curved wall; ribs and waffle; line motifs."""

    def test_curved_wall_modules(self):
        import math
        from arqbim.ifc import catalog
        from arqbim.model import bim
        from arqbim.model.document import Document
        doc = Document()
        wall = bim.add_curved_wall(doc, np.array((0.0, 0.0, 0.0)), 4.0, 0.0, math.pi / 2,
                                   catalog.BY_KEY["parede_alv_20"])
        made = operators.apply_to(doc, templates.make("funis_graduados"), wall, "trás")
        v, _f = doc.ifc.triangulate([made[0]])[made[0]]
        r = np.hypot(np.asarray(v)[:, 0], np.asarray(v)[:, 1])
        self.assertGreater(r.min(), 4.1 - 1e-3)                         # (round the outside of the wall)
        self.assertGreater(r.max(), 4.15)

    def test_ribs_and_lines(self):
        g = Graph()
        p = g.add_node("painel_plano", {"largura": 3.0, "altura": 2.0, "margem": 0.0})
        f = g.add_node("forma_organica", {"altura": 0.8, "divisoes": 12})
        r = g.add_node("costelas", {"direcao": "waffle", "passo": 0.5})
        g.connect(p, "painel", f, "painel")
        g.connect(f, "malha", r, "malha")
        q = g.add_node("hexagono", {"passo": 0.1})
        m = g.add_node("motivo_linhas", {"motivo": "cubo"})
        g.connect(p, "painel", q, "painel")
        g.connect(q, "pontos", m, "pontos")
        out = g.evaluate()
        self.assertGreater(out[r]["malha"]["modules"], 6)
        self.assertEqual(len(out[m]["furos"]["xy"]), 3 * len(out[q]["pontos"]["xy"]))
        self.assertEqual(out[m]["furos"]["shape"], "ranhura")


class Schedules(unittest.TestCase):
    """(0.579) Tabelas: the Revestimentos and the Visual Graph's modules, a line each."""

    def test_tables(self):
        from arqbim.ifc import catalog
        from arqbim.model import bim, schedules
        from arqbim.model.document import Document
        doc = Document()
        wall = bim.add_wall(doc, np.array((0.0, 0.0, 0.0)), np.array((4.0, 0.0, 0.0)), catalog.BY_KEY["parede_alv_20"])
        operators.apply_to(doc, templates.make("tijolo_rodado"), wall, "frente")
        v = np.asarray(doc.ifc.triangulate([wall])[wall][0])
        bim.cover_face(doc, wall, (2.0, float(v[:, 1].min()), 1.0), (0.0, -1.0, 0.0), "azulejo_20x20")
        c = schedules.counts(doc)
        self.assertEqual(c["coverings"], 1)
        self.assertEqual(c["gv_modules"], 1)
        row = schedules.rows(doc, "gv_modules")[0]
        self.assertEqual(row["operator"], "Tijolo rodado (3D)")
        self.assertGreater(row["modules"], 100)
        row = schedules.rows(doc, "coverings")[0]
        self.assertEqual(row["finish_type"], "Azulejo 20 × 20")
        self.assertGreater(row["pieces"], 100)
        self.assertTrue(row["host"])


class LightPreview(unittest.TestCase):
    def test_preview_changes_nothing(self):
        from arqbim.ifc import catalog
        from arqbim.model import bim
        from arqbim.model.document import Document
        doc = Document()
        wall = bim.add_wall(doc, np.array((0.0, 0.0, 0.0)), np.array((4.0, 0.0, 0.0)), catalog.BY_KEY["parede_alv_20"])
        g = operators.apply_to(doc, templates.make("funis_graduados"), wall, "frente")[0]
        n0 = doc.ifc._params(doc.ifc.by_guid(g))["Modulos"]
        grid = next(r for r in operators.player(doc, g) if r[1] == "passo")
        tris, colours = operators.preview(doc, g, {(grid[0], "passo"): 0.6})
        self.assertGreater(len(tris), 100)
        self.assertEqual(len(tris), len(colours))
        self.assertEqual(doc.ifc._params(doc.ifc.by_guid(g))["Modulos"], n0)       # (the model untouched)


class OnParametricSurface(unittest.TestCase):
    def test_modules_on_an_organic_form(self):
        from arqbim.model import bim
        from arqbim.model.document import Document
        doc = Document()
        form = bim.organic_form_from_measures(doc) if hasattr(bim, "organic_form_from_measures") else None
        if form is None:
            outline = bim.organic_shape("retangulo", np.array((0.0, 0.0, 0.0)), 6.0, 4.0, 4)
            form = bim.add_organic_form(doc, outline, "catenaria", 2.0)
        made = operators.apply_to(doc, templates.make("funis_graduados"), form, "frente")
        v, _f = doc.ifc.triangulate([made[0]])[made[0]]
        v = np.asarray(v)
        self.assertGreater(np.ptp(v[:, 2]), 1.0)                 # (it follows the form up its vault)
        self.assertGreater(len(v), 1000)


class OneElementEach(unittest.TestCase):
    """(0.582) Each module its own element, the shapes shared (IfcRepresentationMap / IfcMappedItem)."""

    def test_parts_shared_and_moving(self):
        import ifcopenshell.util.element as ue
        from arqbim.ifc import catalog
        from arqbim.model import bim
        from arqbim.model.document import Document
        doc = Document()
        wall = bim.add_wall(doc, np.array((0.0, 0.0, 0.0)), np.array((4.0, 0.0, 0.0)), catalog.BY_KEY["parede_alv_20"])
        g = templates.make("funis_graduados")
        b = next(n for n, node in g.nodes.items() if node["type"] == "aplicar_modulos")
        g.set_param(b, "elementos", "um elemento por módulo")
        made = operators.apply_to(doc, g, wall, "frente")[0]
        e = doc.ifc.by_guid(made)
        parts = [p for r in e.IsDecomposedBy for p in r.RelatedObjects]
        p = doc.ifc._params(e)
        self.assertEqual(len(parts), p["Modulos"])
        self.assertGreater(len(parts), 50)
        self.assertLess(p["Formas"], len(parts))                         # (shapes shared)
        self.assertEqual(len(doc.ifc.file.by_type("IfcRepresentationMap")), p["Formas"])
        one = parts[0].GlobalId
        v, _f = doc.ifc.triangulate([one])[one]
        v = np.asarray(v)
        self.assertGreater(v[:, 1].max(), 0.1 + 0.03)                    # (out of the wall's front face)
        self.assertLess(v[:, 1].min(), 0.1 + 0.01)
        from arqbim.model.document import IfcCommand
        m = doc.ifc._placement_si(doc.ifc.by_guid(wall))
        m[:3, 3] += (0.0, 2.0, 0.0)
        doc.execute(IfcCommand("mover", lambda ifc: ifc._place(ifc.by_guid(wall), m), changed=[wall]))
        v2, _f = doc.ifc.triangulate([one])[one]
        self.assertAlmostEqual(float(np.asarray(v2)[:, 1].min()), float(v[:, 1].min()) + 2.0, places=3)
        self.assertTrue(ue.get_type(e) is not None)


class Gridshell(unittest.TestCase):
    """(0.583) A gridshell on an organic form: steel members between its nodes, grouped."""

    def test_bars(self):
        from arqbim.model import bim
        from arqbim.model.document import Document
        doc = Document()
        outline = bim.organic_shape("retangulo", np.array((0.0, 0.0, 0.0)), 8.0, 6.0, 4)
        form = bim.add_organic_form(doc, outline, "catenaria", 3.0)
        bars = bim.gridshell_lines(doc, form, 1.0, "diagonal")
        made = bim.add_gridshell(doc, form, 1.0, "diagonal")
        self.assertEqual(len(made), len(bars))
        self.assertGreater(len(made), 50)
        e = doc.ifc.by_guid(made[0])
        self.assertTrue(e.is_a("IfcMember"))
        self.assertTrue(e.HasAssignments)
        zs = [max(p[2], q[2]) for p, q in bars]
        self.assertGreater(max(zs), 2.5)                                 # (up on the vault)
        doc.undo()
        self.assertIsNone(doc.ifc.by_guid(made[0]))
        with self.assertRaises(ValueError):
            bim.add_gridshell(doc, form, 1.0, "grelha", diameter=0.002)
