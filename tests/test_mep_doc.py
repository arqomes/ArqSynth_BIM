"""0.722 — AutoMEP on a project (arqbim/model/mep.py, mep_commands.py): the needs read from the fixtures, the networks
followed through the IFC's own ports, the clashes told by what they ask for, the place's data kept with the project —
and that nothing is changed by what only reads."""

import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim import i18n  # noqa: E402
from arqbim.core.automation import flow as flows  # noqa: E402
from arqbim.core.automation import native  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.i18n import t  # noqa: E402
from arqbim.model import automation, bim, commands, mep, water_calc  # noqa: E402
from arqbim.model.document import Document  # noqa: E402

KEYS = ("configurar_instalacoes", "analisar_necessidades", "gerar_aguas_esgotos", "detalhar_pecas", "por_peca", "estado_pecas", "comparar_redes",
        "esgotos_rua", "reservatorio_bomba", "atualizar_instalacoes", "pre_dimensionar", "estado_redes",
        "trancar_redes", "destrancar_redes", "tirar_redes", "gerar_eletricidade", "estado_eletricidade", "trancar_pontos",
        "destrancar_pontos", "tirar_eletricidade", "gerar_telecom", "estado_telecom", "cargas_termicas", "gerar_climatizacao",
        "estado_climatizacao", "gerar_solar", "estado_solar", "gerar_pluviais", "aproveitar_chuva", "estado_pluviais", "gerar_gas", "estado_gas", "tirar_outras", "verificar_conectividade", "verificar_incompatibilidades", "zonas_tecnicas", "propor_courettes", "verificar_zonas",
        "folhas_redes", "orcamento_redes", "aspeto_redes")
SELECTED = ("por_peca", "trancar_redes", "destrancar_redes", "trancar_pontos", "destrancar_pontos")


def bathroom(piped=True):
    doc = Document()
    corners = [np.array(p) for p in ((0.0, 0, 0), (3.0, 0, 0), (3.0, 2.5, 0), (0.0, 2.5, 0))]
    bim.add_wall_loop(doc, corners, catalog.BY_KEY["parede_alv_15"])
    bim.add_room(doc, (1.5, 1.2), "WC")
    fixtures = [bim.add_fixture(doc, np.array((x, 0.08, 0.0)), kind, 0.0)
                for x, kind in ((0.6, "wc"), (1.6, "basin"), (2.5, "shower"))]
    if piped:
        bim.apply_water_proposal(doc, bim.propose_water(doc))
    return doc, fixtures


def run(doc, name, params=None):
    result = commands.run(doc, name, params or {})
    assert result.ok, result.message
    return result


class Base(unittest.TestCase):
    def setUp(self):
        i18n.set_language("pt")


class Needs(Base):

    def test_the_fixtures_connections(self):
        doc, fixtures = bathroom(piped=False)
        revision = doc.revision
        data = run(doc, "doc.mep.needs").data
        self.assertEqual({s: (v["asked"], v["joined"]) for s, v in data["totals"].items()},
                         {"cold": (3, 0), "hot": (2, 0), "sewage": (1, 0), "waste": (2, 0)})
        self.assertEqual(set(data["rooms"][0]["equipment"]), set(fixtures))
        self.assertEqual({m["code"] for m in data["missing"]}, {"no_heater", "no_window", "no_light"})
        self.assertEqual(doc.revision, revision)                            # (it only reads)

    def test_joined_once_piped(self):
        doc, _fixtures = bathroom()
        data = run(doc, "doc.mep.needs").data
        self.assertTrue(all(v["asked"] == v["joined"] for v in data["totals"].values()))

    def test_an_empty_project_and_an_empty_room(self):
        doc = Document()
        self.assertEqual(run(doc, "doc.mep.needs").data["words"], t("mep.data.needs_none"))
        doc = Document()
        corners = [np.array(p) for p in ((0.0, 0, 0), (4.0, 0, 0), (4.0, 3.0, 0), (0.0, 3.0, 0))]
        bim.add_wall_loop(doc, corners, catalog.BY_KEY["parede_alv_15"])
        bim.add_room(doc, (2.0, 1.5), "Quarto")
        data = run(doc, "doc.mep.needs").data
        self.assertEqual((data["totals"], data["asked"]), ({}, []))         # (a bedroom asks for nothing by itself)
        self.assertNotIn(t("mep.field.water").lower(), " ".join(data["lines"]))   # (…and no water data is asked of it)

    def test_an_appliance_and_the_heater(self):
        doc, _fixtures = bathroom(piped=False)
        bim.add_appliance(doc, np.array((1.5, 2.42, 0.0)), "water_heater", 180.0)
        data = run(doc, "doc.mep.needs").data
        self.assertNotIn("no_heater", {m["code"] for m in data["missing"]})
        self.assertEqual(data["rooms"][0]["appliances"], 1)
        self.assertEqual(data["rooms"][0]["in_circuit"], 0)
        self.assertGreater(data["rooms"][0]["power_w"], 0)


class Connectivity(Base):

    def codes(self, doc):
        return {(f["code"], f["level"]) for f in run(doc, "doc.mep.connectivity").data["findings"]}

    def test_the_proposal_is_sound(self):
        doc, _fixtures = bathroom()
        data = run(doc, "doc.mep.connectivity").data
        self.assertEqual([f for f in data["findings"] if f["level"] != "note"], [])
        self.assertEqual({n["systems"][0] for n in data["networks"]} >= {"cold", "hot"}, True)
        worked = {n["system"]: sum(p["length"] for p in n["pipes"].values()) if n["pipes"] and "length" in
                  next(iter(n["pipes"].values())) else None for n in water_calc.networks(doc)}
        for net in data["networks"]:                                        # (the same pipes the calculation sees)
            if worked.get(net["systems"][0]) is not None:
                self.assertAlmostEqual(net["length_m"], worked[net["systems"][0]], places=2)

    def test_fixtures_not_joined(self):
        doc, fixtures = bathroom(piped=False)
        found = [f for f in run(doc, "doc.mep.connectivity").data["findings"] if f["code"] == "not_joined"]
        self.assertEqual({f["elements"][0] for f in found}, set(fixtures))
        self.assertTrue(all("Por ligar" in f["text"] for f in found))

    def test_drinking_water_joined_to_a_drain(self):
        """A cold water pipe given the waste water's system, still joined to the cold network."""
        doc, _fixtures = bathroom()
        cold = next(n for n in mep.graph(doc).networks if n.system == "cold")
        pipe = next(g for g in cold.members if mep.graph(doc).nodes[g].kind == "segment")
        doc.ifc.set_system([pipe], "waste")
        doc.revision += 1
        self.assertIn(("mixed_potable", "error"), self.codes(doc))

    def test_two_pipes_one_over_the_other(self):
        doc = Document()
        spec = catalog.BY_KEY["tubo_25"]
        for a, b in (((0, 0, 1.0), (3, 0, 1.0)), ((1, 0, 1.0), (5, 0, 1.0))):
            bim.add_segment(doc, np.array(a, float), np.array(b, float), spec, 1.0)
        self.assertIn(("overlap", "error"), self.codes(doc))
        self.assertIn(("no_system", "note"), self.codes(doc))            # (drawn with none)

    def test_the_same_every_time(self):
        doc, _fixtures = bathroom(piped=False)
        lines = run(doc, "doc.mep.connectivity").data["lines"]
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "casa.ifc")
            doc.save(path)
            other = Document()
            other.open(path)
            self.assertEqual(run(other, "doc.mep.connectivity").data["lines"], lines)

    def test_kept_until_the_project_changes(self):
        doc, fixtures = bathroom()
        first = mep.graph(doc)
        self.assertIs(mep.graph(doc), first)
        bim.add_fixture(doc, np.array((1.5, 2.42, 0.0)), "bidet", 180.0)
        self.assertIsNot(mep.graph(doc), first)
        self.assertIn(("not_joined", "warning"), self.codes(doc))
        doc.undo()
        self.assertNotIn(("not_joined", "warning"), self.codes(doc))

    def test_the_wiring_too(self):
        doc, _fixtures = bathroom(piped=False)
        bim.add_point(doc, np.array((1.5, 2.42, 0.0)), "outlet", 180.0)
        found = [f for f in run(doc, "doc.mep.connectivity").data["findings"] if f["code"] == "electrical"]
        self.assertTrue(found and all(f["text"].startswith("Eletricidade") for f in found))


class Clashes(Base):

    def setUp(self):
        super().setUp()
        self.doc = Document()
        self.slab = bim.add_slab(self.doc, np.array((0.0, 0.0, 3.0)), 4.0, 4.0, catalog.BY_KEY["laje_15"])
        lo, hi = self.doc.get(self.slab).mesh.bounds()
        self.middle = float(lo[2] + hi[2]) / 2                              # (the slab's own mid height)

    def riser(self, x, y):
        return bim.add_segment(self.doc, np.array((x, y, 0.5)), np.array((x, y, 0.5)), catalog.BY_KEY["tubo_50"], 0.5,
                               end_z=5.0)

    def test_a_riser_through_a_slab(self):
        doc = self.doc
        pipe = self.riser(1.0, 1.0)
        found, approved = mep.crossings(doc)
        self.assertEqual([(c.code, c.level, c.a, c.b) for c in found], [("slab_passage", "note", pipe, self.slab)])
        self.assertEqual(approved, 0)
        revision = doc.revision
        self.assertIn("Lajes: abertura ou manga a prever (1)", run(doc, "doc.mep.clashes").data["lines"])
        self.assertEqual(doc.revision, revision)                            # (it only reads: nothing drilled)
        doc.clash_status = {found[0].key: "approved"}                       # (the clash window's own approval)
        self.assertEqual(mep.crossings(doc), ([], 1))

    def test_a_beam_is_not_to_be_drilled(self):
        beam = bim.add_beam(self.doc, np.array((0.0, 2.0, 0.0)), np.array((4.0, 2.0, 0.0)), catalog.BY_KEY["viga_20x40"],
                            2.8)
        self.riser(1.0, 2.0)
        found, _approved = mep.crossings(self.doc)
        self.assertEqual([(c.code, c.level) for c in found], [("member", "error"), ("slab_passage", "note")])
        self.assertEqual(found[0].b, beam)                                  # (the serious one first)

    def test_a_pipe_in_the_slab(self):
        bim.add_segment(self.doc, np.array((1.0, 1.0, self.middle)), np.array((3.0, 1.0, self.middle)),
                        catalog.BY_KEY["tubo_25"], self.middle)
        self.assertEqual([c.code for c in mep.crossings(self.doc)[0]], ["in_slab"])
    def test_walls_only_when_asked(self):
        doc, _fixtures = bathroom()
        self.assertEqual(run(doc, "doc.mep.clashes").data["crossings"], [])
        with_walls = run(doc, "doc.mep.clashes", {"walls": True}).data["crossings"]
        self.assertTrue(with_walls and {c["code"] for c in with_walls} == {"partition"})


class Place(Base):

    def test_kept_with_the_project(self):
        doc, _fixtures = bathroom(piped=False)
        self.assertEqual(run(doc, "doc.mep.configure").undo_steps, 0)       # (nothing said: nothing written)
        result = run(doc, "doc.mep.configure", {"water": "intermittent", "sewer": "own", "occupants": 4,
                                                "pressure": 250.0})
        self.assertEqual(result.undo_steps, 1)
        self.assertEqual(result.data["place"]["water"], "intermittent")
        self.assertEqual(water_calc.supply_of(doc), 250.0)                  # (the calculation's own: one place for it)
        self.assertIn(t("mep.so.storage"), result.data["lines"])
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "casa.ifc")
            doc.save(path)
            other = Document()
            other.open(path)
            self.assertEqual(mep.settings(other), mep.settings(doc))
            self.assertEqual(mep.pressure_of(other), 250.0)
        doc.undo()
        self.assertEqual((mep.settings(doc)["water"], mep.pressure_of(doc)), ("", None))

    def test_a_field_left_and_a_field_cleared(self):
        doc, _fixtures = bathroom(piped=False)
        run(doc, "doc.mep.configure", {"water": "continuous", "power": "three", "occupants": 3, "pressure": 200.0})
        run(doc, "doc.mep.configure", {"power": "unknown", "occupants": -1, "pressure": -1.0})
        found = mep.settings(doc)
        self.assertEqual((found["water"], found["power"], found["occupants"], mep.pressure_of(doc)),
                         ("continuous", "", 0, None))

    def test_no_pressure_is_ever_made_up(self):
        doc, _fixtures = bathroom()
        data = run(doc, "doc.mep.needs").data
        self.assertIn(t("mep.field.pressure").lower(), " ".join(data["lines"]))
        self.assertIsNone(mep.pressure_of(doc))                             # (the calculation's assumption is not a datum)
        bad = commands.run(doc, "doc.mep.configure", {"pressure": 3.0})     # (bar typed for kPa)
        self.assertFalse(bad.ok)
        self.assertIn("kPa", bad.message)

    def test_the_portuguese_numbers_are_said_outside_portugal(self):
        from arqbim.verify import project
        doc, _fixtures = bathroom(piped=False)
        self.assertIn(t("mep.so.portuguese"), run(doc, "doc.mep.needs").data["lines"])
        bim.set_verify_settings(doc, dict(project.settings(doc), country="PT"))
        self.assertNotIn(t("mep.so.portuguese"), run(doc, "doc.mep.needs").data["lines"])


class Automations(Base):

    def test_in_their_own_group(self):
        self.assertIn("mep", flows.CATEGORIES)
        self.assertEqual([k for k in native.keys() if native.get(k).category == "mep"], list(KEYS))
        for language in ("pt", "en"):
            for key in KEYS:
                self.assertTrue(native.get(key, language).description)

    def test_each_runs(self):
        doc, _fixtures = bathroom()
        for key in KEYS:
            made = automation.run(doc, native.get(key), {}, automation.context_of(doc))
            wanted = "failed" if key in SELECTED else "done"      # (nothing is selected)
            self.assertEqual(made.state, wanted, (key, getattr(made, "error", "")))

    def test_in_english(self):
        i18n.set_language("en")
        try:
            doc, _fixtures = bathroom()
            words = " ".join(run(doc, "doc.mep.connectivity").data["lines"])
            self.assertIn("Cold water", words)
            self.assertNotIn("Água", words)
        finally:
            i18n.set_language("pt")


if __name__ == "__main__":
    unittest.main()
