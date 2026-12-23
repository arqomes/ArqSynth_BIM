"""0.724 — AutoMEP's sizing of every network at once and how far along each is (arqbim/core/mep/states.py,
arqbim/model/mep_size.py, mep_size_commands.py; docs/ARQSYNTH_AUTOMEP.md, step 3): nothing told as sized while
something it needs was not said, the pipes the architect locked or drew left alone, the pressure and the rain of the
place used only when somebody gave them."""

import math
import os
import re
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

import test_mep_water as base  # noqa: E402
from arqbim import i18n  # noqa: E402
from arqbim.core import rainwater  # noqa: E402
from arqbim.core import water_supply as ws  # noqa: E402
from arqbim.core.automation import native  # noqa: E402
from arqbim.core.mep import states as st  # noqa: E402
from arqbim.i18n import t  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import (automation, bim, commands, drain_calc, hot_water, mep, mep_size, networks_report,  # noqa: E402
                          rain_calc, water_calc)
from arqbim.model.document import Document  # noqa: E402

run, generate, pipes = base.run, base.generate, base.pipes


class States(unittest.TestCase):

    def test_with_anything_missing_it_is_not_sized(self):
        self.assertEqual(st.calculation(), st.SIZED)
        self.assertEqual(st.calculation(missing=["pressure"]), st.PENDING)
        self.assertEqual(st.calculation(problems=["low"], missing=["entry"]), st.PROBLEMS)
        self.assertEqual(st.calculation(changes=3, problems=["low"]), st.TO_SIZE)
        self.assertEqual(st.calculation("ring", 3), st.NONE)

    def test_whose_the_pipes_are(self):
        self.assertEqual([st.geometry(*n) for n in ((4, 0), (4, 1), (0, 3))], [st.CONCEPTUAL, st.MIXED, st.MODELLED])

    def test_the_worst_of_them(self):
        self.assertEqual(st.worst([st.SIZED, st.PENDING, st.TO_SIZE]), st.TO_SIZE)
        self.assertIsNone(st.worst([]))


def outer(doc):
    """{pipe: its diameter, mm}"""
    ifc = doc.ifc
    return {g: ifc.round_size(ifc.by_guid(g)) for g in pipes(doc) if ifc.by_guid(g).is_a("IfcPipeSegment")}


def bends(doc):
    """[(a bend's diameter, those of the pipes it joins)]"""
    ifc, out = doc.ifc, []
    for g in pipes(doc):
        e = ifc.by_guid(g)
        if e.is_a("IfcPipeFitting") and e.Name.startswith("Curva"):
            beside = [ifc.owner_of(ifc.connected(p)) for p in ifc.ports(g) if ifc.connected(p) is not None]
            out.append((ifc.round_size(e), [ifc.round_size(b) for b in beside if b.is_a("IfcPipeSegment")]))
    return out


class Sizing(unittest.TestCase):
    """One house with its networks laid, taken back to how it was after each."""

    @classmethod
    def setUpClass(cls):
        i18n.set_language("pt")
        cls.doc = base.house()
        generate(cls.doc)
        cls.mark = cls.doc.undo_mark()

    def setUp(self):
        i18n.set_language("pt")

    def tearDown(self):
        i18n.set_language("pt")
        while self.doc.undo_mark() != self.mark and self.doc.can_undo():
            self.doc.undo()

    def say(self, **values):
        run(self.doc, "doc.mep.configure", values)

    def nets(self, name="doc.mep.state", params=None):
        return {n["system"]: n for n in run(self.doc, name, params or {}).data["networks"]}

    def test_before_it_is_to_be_sized(self):
        found = self.nets()
        self.assertEqual(set(found), {"cold", "hot", "sewage"})
        for net in found.values():
            self.assertEqual((net["calculation"], net["geometry"], net["joints"]), (st.TO_SIZE, st.CONCEPTUAL, st.CHECKED))
            self.assertGreater(net["changes"], 0)

    def test_the_pressure_not_said_it_is_pending(self):
        data = run(self.doc, "doc.mep.size").data
        nets = {n["system"]: n for n in data["networks"]}
        self.assertEqual({s: n["calculation"] for s, n in nets.items()},
                         {"cold": st.PENDING, "hot": st.PENDING, "sewage": st.PENDING})
        self.assertEqual(sorted(nets["sewage"]["missing"]), ["roof", "sewer"])  # (0.731: joined and sized is not all there is)
        self.assertEqual((nets["cold"]["missing"], data["supply_kpa"], data["state"]), (["pressure"], None, st.PENDING))
        self.assertIn("needed_kpa", nets["cold"]["numbers"])            # (the least it would have to be, said instead)
        self.assertNotIn("least_kpa", nets["cold"]["numbers"])
        self.assertIn(t("mep.size.approval"), data["lines"])

    def test_the_same_as_the_two_buttons(self):
        doc = self.doc
        run(doc, "doc.mep.size")
        at_once = outer(doc)
        doc.undo()
        bim.size_water(doc)
        bim.size_drains(doc)
        self.assertEqual(outer(doc), at_once)

    def test_one_step_and_again_nothing(self):
        doc, before = self.doc, outer(self.doc)
        first = run(doc, "doc.mep.size")
        self.assertEqual((first.undo_steps, set(first.changed) <= set(before)), (1, True))
        self.assertEqual(first.data["pipes_changed"], len(first.changed))
        revision = doc.revision
        again = run(doc, "doc.mep.size")
        self.assertEqual((again.undo_steps, again.changed, doc.revision), (0, [], revision))
        doc.undo()
        self.assertEqual(outer(doc), before)

    def test_a_preview_changes_nothing(self):
        doc, revision = self.doc, self.doc.revision
        told = run(doc, "doc.mep.size", preview=True)
        self.assertEqual((doc.revision, told.data["would_change"]), (revision, True))
        self.assertEqual(told.data["pipes_changed"], len(run(doc, "doc.mep.size").changed))

    def test_the_pressure_said_the_pipes_grow_for_it(self):
        doc = self.doc
        run(doc, "doc.mep.size", {"what": "water"})
        narrow = outer(doc)
        needed = self.nets()["hot"]["numbers"]["needed_kpa"]
        self.say(pressure=round(needed - 8.0))
        self.assertEqual(self.nets()["hot"]["calculation"], st.TO_SIZE)         # (what was enough no longer is)
        nets = self.nets("doc.mep.size", {"what": "water"})
        wide = outer(doc)
        self.assertTrue(all(wide[g] >= narrow[g] for g in narrow))
        self.assertTrue(any(wide[g] > narrow[g] for g in narrow))
        self.assertEqual({n["calculation"] for n in nets.values()}, {st.SIZED})
        self.assertGreaterEqual(nets["hot"]["numbers"]["least_kpa"], ws.P_MIN - 1e-6)
        self.assertEqual(run(doc, "doc.mep.size").data["pipes_changed"] > 0, True)      # (the drains, not yet)
        self.assertEqual(run(doc, "doc.mep.size").changed, [])

    def test_too_little_pressure_is_told_and_not_solved(self):
        doc = self.doc
        run(doc, "doc.mep.size")
        before = outer(doc)
        self.say(pressure=15)
        nets = self.nets("doc.mep.size")
        self.assertEqual(nets["cold"]["calculation"], st.PROBLEMS)
        self.assertIn("low", [p["code"] for p in nets["cold"]["problems"]])
        self.assertEqual(outer(doc), before)                    # (no pipe is made thicker for nothing)
        self.say(pressure=900)
        nets = self.nets()
        self.assertEqual([p["code"] for p in nets["cold"]["problems"]], ["high"])

    def test_no_pipe_thinner_than_the_one_it_feeds(self):
        doc = self.doc
        self.say(pressure=110)
        run(doc, "doc.mep.size")
        for net in water_calc.networks(doc):
            rows = net["pipes"]
            for f in net["fixtures"].values():
                way = [rows[g]["outer"] for g in f["path"]] if "path" in f else []
                self.assertEqual(way, sorted(way, reverse=True))

    def test_the_fittings_follow_their_pipes(self):
        doc = self.doc
        self.say(pressure=110)
        run(doc, "doc.mep.size")
        found = bends(doc)
        self.assertGreater(len(found), 10)
        for mine, beside in found:
            if len(set(beside)) == 1 and len(beside) == 2:
                self.assertEqual(mine, beside[0])
        self.assertEqual([f for f in base.found_of(doc) if f[1] != "note"], [])
        self.assertEqual(run(doc, "doc.mep.clashes").data["crossings"], [])

    def test_locked_they_stay(self):
        doc, before = self.doc, outer(self.doc)
        firsts = {doc.ifc.system_of(g): g for g in before}
        run(doc, "doc.mep.water.lock", {"elements": sorted(firsts.values()), "selected": True})
        result = run(doc, "doc.mep.size", {"own": True})
        self.assertEqual((result.changed, outer(doc)), ([], before))
        self.assertEqual(len(result.data["left"]["locked"]) > 0, True)
        self.assertIn(t("mep.size.left_locked", n=len(result.data["left"]["locked"])), result.data["lines"])
        self.assertTrue(all(n["locked"] for n in result.data["networks"]))

    def test_with_a_basin_more_it_is_to_be_sized_again(self):
        doc = self.doc
        run(doc, "doc.mep.size")
        cold = next(n for n in water_calc.networks(doc) if n["system"] == "cold")
        bim.set_type(doc, cold["entry"][0], catalog.BY_KEY["agua_16"])
        self.assertEqual(self.nets()["cold"]["calculation"], st.TO_SIZE)        # (nothing kept: read again)

    def test_the_automations(self):
        doc = self.doc
        for key in ("pre_dimensionar", "estado_redes"):
            report = automation.run(doc, native.get(key, "pt"), inputs={})
            self.assertTrue(report.ok, getattr(report, "message", ""))
        self.assertEqual(self.nets()["sewage"]["calculation"], st.PENDING)      # (0.731: nobody said where the drains go)
        for lang in ("pt", "en"):
            flow = native.get("gerar_aguas_esgotos", lang)
            self.assertEqual([s.command for s in flow.steps], ["doc.mep.water.generate", "doc.mep.size", "doc.mep.pieces.generate"])

    def test_generating_and_sizing_in_one(self):
        doc, flow = self.doc, native.get("gerar_aguas_esgotos", "pt")
        report = automation.run(doc, flow, inputs={"what": "all", "size": False})
        self.assertTrue(report.ok, getattr(report, "message", ""))
        self.assertEqual(self.nets()["cold"]["calculation"], st.TO_SIZE)
        report = automation.run(doc, flow, inputs={"what": "all"})              # (on by itself)
        self.assertTrue(report.ok, getattr(report, "message", ""))
        self.assertEqual(self.nets()["cold"]["calculation"], st.PENDING)

    def test_in_english_too(self):
        i18n.set_language("en")
        data = run(self.doc, "doc.mep.size").data
        told = " ".join([data["words"]] + data["lines"])
        self.assertNotRegex(told, r"mep\.|\{|\}")
        self.assertNotRegex(told, r"\b(rede|tubo|tubos|água|pressão|entrada)\b")
        i18n.set_language("pt")
        data = run(self.doc, "doc.mep.state").data
        self.assertNotRegex(" ".join([data["words"]] + data["lines"]), r"mep\.|\{|\}")

    def test_the_people_said_size_the_heater(self):
        doc = self.doc
        heater = hot_water.heaters(doc)[0]
        self.say(occupants=5)
        asked = hot_water.heaters(doc)[0]
        self.assertEqual((asked["people"], asked["status"]), (5, "small"))
        run(doc, "doc.mep.size")
        self.assertEqual(hot_water.heaters(doc)[0]["capacity"], heater["capacity"])     # (only told)
        result = run(doc, "doc.mep.size", {"heaters": True})
        now = hot_water.heaters(doc)[0]
        self.assertEqual((result.changed, now["status"], now["capacity"] >= now["needed"]), ([heater["guid"]], "", True))
        self.say(occupants=9)                                   # (more than the largest there is: told, not hidden)
        lines = run(doc, "doc.mep.size", {"heaters": True}).data["lines"]
        self.assertTrue(any("pequeno" in line for line in lines))


class Own(unittest.TestCase):

    def test_the_architects_pipes_are_left_unless_said(self):
        i18n.set_language("pt")
        doc = base.house()
        doc.active_storey = min(doc.storeys(), key=lambda s: s[2])[0]
        mine = base._own_pipe(doc)
        generate(doc)
        width = outer(doc)[mine]
        data = run(doc, "doc.mep.size").data
        self.assertEqual(outer(doc)[mine], width)
        cold = next(n for n in data["networks"] if n["system"] == "cold")
        self.assertEqual(cold["geometry"], st.MIXED)
        self.assertGreater(cold["own_pipes"], 0)
        left = data["left"]["own"]
        self.assertTrue(left)
        self.assertIn(t("mep.size.left_own", n=len(left)), data["lines"])
        result = run(doc, "doc.mep.size", {"own": True})
        self.assertTrue(set(left) <= set(result.changed))
        self.assertEqual(result.data["left"]["own"], [])


class Bends(unittest.TestCase):

    def _corner(self, second):
        doc = Document()
        a = np.array((0.0, 0.0, 1.0))
        b, c = a + (2.0, 0, 0), a + (2.0, second, 0)
        from arqbim.model.document import IfcCommand

        def action(ifc):
            made = [ifc.add_segment_3d(catalog.BY_KEY["agua_16"], p, q, "Tubo", "pt").GlobalId
                    if hasattr(ifc, "add_segment_3d") else
                    ifc.add_segment(catalog.BY_KEY["agua_16"], tuple(p[:2]), tuple(q[:2]), 1.0, "Tubo", "pt",
                                    storey=doc.active_storey).GlobalId for p, q in ((a, b), (b, c))]
            return made + [ifc.join_segments(made[0], made[1])]
        return doc, doc.execute(IfcCommand("x", action)).result

    def _ends(self, doc, g):
        return {p.Name: np.round(doc.ifc._placement_si(p)[:3, 3], 6).tolist() for p in doc.ifc.ports(g)}

    def test_a_thicker_pipe_gets_a_wider_bend(self):
        doc, (first, second, bend) = self._corner(1.0)
        changed = bim.set_pipe_types(doc, {g: catalog.BY_KEY["agua_63"] for g in (first, second)})
        self.assertEqual(changed, 2)
        ifc = doc.ifc
        self.assertEqual(ifc.round_size(ifc.by_guid(bend)), 63.0)
        ends = self._ends(doc, bend)
        s1, e1, _z = ifc.segment_params(first)
        s2, e2, _z = ifc.segment_params(second)
        self.assertLess(math.dist(e1, ends["1"]), 1e-6)             # (it still meets both, on their own lines)
        self.assertLess(math.dist(s2, ends["2"]), 1e-6)
        self.assertAlmostEqual(float(e1[1]), 0.0, 6)
        self.assertAlmostEqual(float(s2[0]), 2.0, 6)
        self.assertAlmostEqual(2.0 - float(e1[0]), 0.063, 6)        # (a radius of one diameter, as when it is drawn)
        lo, hi = doc.get(bend).mesh.bounds()
        self.assertAlmostEqual(float(hi[2] - lo[2]), 0.063 + 2 * 1.8 * 0.05 * 0.063, delta=0.001)       # (0.739: as wide as the collars of its sleeves)
        self.assertEqual({ifc.owner_of(ifc.connected(p)).GlobalId for p in ifc.ports(bend)}, {first, second})
        self.assertEqual(ifc.validate(express_rules=True), [])
        doc.undo()
        self.assertEqual(ifc.round_size(ifc.by_guid(bend)), 16.0)

    def test_with_no_room_it_stays_and_is_told(self):
        doc, (first, second, bend) = self._corner(0.075)
        bim.set_pipe_types(doc, {g: catalog.BY_KEY["agua_63"] for g in (first, second)})
        self.assertEqual(doc.ifc.round_size(doc.ifc.by_guid(bend)), 16.0)
        read = mep.graph(doc)
        self.assertEqual(mep_size._tight_bends(doc, read, [first, second, bend]), [bend])


class Rain(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        i18n.set_language("pt")
        from test_rainwater import Roof
        cls.doc, _roof, cls.gutter, _eaves = Roof()._house(downpipes="ambos")
        cls.mark = cls.doc.undo_mark()

    def tearDown(self):
        i18n.set_language("pt")
        while self.doc.undo_mark() != self.mark and self.doc.can_undo():
            self.doc.undo()

    def _region(self, value):
        from arqbim.verify import project
        self.doc.ifc.set_verify_settings(dict(project.settings(self.doc), rain_region=value))

    def test_nobody_said_and_nothing_is_judged(self):
        data = run(self.doc, "doc.mep.size").data
        self.assertEqual((data["rain"]["from"], data["networks"]), ("assumed", []))
        self.assertIn("  " + t("mep.size.no_rain"), data["lines"])
        self.assertNotIn("  " + t("mep.size.gutters_ok"), data["lines"])
        self.assertIn("rain", " ".join(run(self.doc, "doc.mep.configure").data["missing"]))
        self.assertIn(t("nrep.rain_assumed"), networks_report.report_html(self.doc))

    def test_the_places_own(self):
        before = rain_calc.gutters(self.doc)[0]["flow"]
        run(self.doc, "doc.mep.configure", {"rain": 200})
        found = rain_calc.gutters(self.doc)[0]
        self.assertAlmostEqual(found["flow"], rainwater.flow(found["area"], mm_h=200.0))
        self.assertGreater(found["flow"], before)
        data = run(self.doc, "doc.mep.state").data
        self.assertEqual((data["rain"]["mm_h"], data["rain"]["from"]), (200.0, "said"))
        self.assertIn("  " + t("mep.size.rain_said", mm="200"), data["lines"])
        page = networks_report.report_html(self.doc)
        self.assertIn("200 mm/h", page)
        self.assertNotIn(t("nrep.rain_assumed"), page)
        run(self.doc, "doc.mep.configure", {"rain": -1})
        self.assertIsNone(mep.rain_of(self.doc))

    def test_too_much_for_it_is_told(self):
        run(self.doc, "doc.mep.configure", {"rain": 1000})
        told = " ".join(run(self.doc, "doc.mep.state").data["lines"])
        self.assertIn(t("mep.size.bad.small_gutter", n=1), told)

    def test_what_cannot_be_is_refused(self):
        result = commands.run(self.doc, "doc.mep.configure", {"rain": 5})
        self.assertFalse(result.ok)
        self.assertIn("mm/h", result.message)


class Nothing(unittest.TestCase):

    def test_an_empty_project(self):
        i18n.set_language("pt")
        doc = Document()
        for name in ("doc.mep.size", "doc.mep.state"):
            result = run(doc, name)
            self.assertEqual((result.data["words"], result.changed, result.undo_steps),
                             (t("mep.data.size_none"), [], 0))
        self.assertFalse(run(doc, "doc.mep.size", preview=True).data["would_change"])


class Words(unittest.TestCase):

    def test_every_code_has_its_words(self):
        from arqbim.core.mep import texts
        wanted = ["mep.calc." + s for s in st.CALC]
        wanted += ["mep.geo." + s for s in (st.CONCEPTUAL, st.MIXED, st.MODELLED, "locked")]
        wanted += ["mep.size.bad." + c for c in tuple(drain_calc.BAD) + ("fast", "low", "high", "small_gutter", "few_pipes",
                                                                         "tight_bend")]
        wanted += ["mep.size.why." + c for c in ("no_entry", "no_outlet", "ring")]
        wanted += ["mep.size.miss." + c for c in ("heater", "entry", "pressure", "discharge")]
        for key in wanted:
            self.assertIn(key, texts.STRINGS)
        for _key, (pt, _en) in texts.STRINGS.items():
            self.assertIsNone(re.search(r"\bkey\b", pt))


if __name__ == "__main__":
    unittest.main()
