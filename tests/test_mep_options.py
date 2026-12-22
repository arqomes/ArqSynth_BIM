"""0.729 — AutoMEP's profiles of conception and alternatives (docs/ARQSYNTH_AUTOMEP.md §7-F): the ways a building's networks
can be organised measured, put aside and preferred (arqbim/core/mep/options.py); on a project, compared in trials that leave
it as it was, the one used made just as it was shown, kept to when updated, what is locked left alone
(arqbim/model/mep_options.py, mep_options_commands.py); their window (arqbim/ui/mep_options_window.py)."""

import os
import sys
import unittest
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim import i18n  # noqa: E402
from arqbim.core.automation import native  # noqa: E402
from arqbim.core.mep import context as cx  # noqa: E402
from arqbim.core.mep import options as op  # noqa: E402
from arqbim.core.mep import plumbing as pl  # noqa: E402
from arqbim.core.mep import texts  # noqa: E402
from arqbim.i18n import t  # noqa: E402
from arqbim.ifc import branches, catalog  # noqa: E402
from arqbim.model import automation, bim, commands, mep, mep_size  # noqa: E402
from arqbim.model import mep_options as mo  # noqa: E402
from arqbim.model import mep_options_commands as words  # noqa: E402
from arqbim.model import mep_water as mw  # noqa: E402
from arqbim.model.document import Document, IfcCommand  # noqa: E402

SIDES = {"water_side": "down", "sewer_side": "down"}
W15 = catalog.BY_KEY["parede_alv_15"]


def candidate(unserved=0, **numbers):
    return op.Candidate(pl.USUAL, None, op.Numbers(**numbers), unserved)


class Judged(unittest.TestCase):

    def test_what_may_not_stand_is_put_aside_first(self):
        usual, leaves, walls = candidate(pipe=100, bearing=1), candidate(1, pipe=50, bearing=1), candidate(pipe=60, bearing=3)
        found = op.judge([usual, leaves, walls])
        self.assertEqual([c.refused for c in found], ["", "unserved", "bearing"])
        for profile in op.PROFILES:                             # (however little pipe they take)
            self.assertIs(op.pick(found, op.weights(profile)), usual)
        everything = {k: op.MOST for k in op.WANTS}
        self.assertIs(op.pick(found, op.weights(op.CUSTOM, everything)), usual)

    def test_the_efficient_ones(self):
        a, b, c = candidate(pipe=100, walls=5), candidate(pipe=90, walls=9), candidate(pipe=110, walls=9)
        found = op.judge([a, b, c])
        self.assertEqual([x.efficient for x in found], [True, True, False])

    def test_two_that_take_the_same_are_one(self):
        self.assertEqual(len(op.judge([candidate(pipe=100), candidate(pipe=100.2), candidate(pipe=101)])), 2)

    def test_each_profile_has_its_own_preference(self):
        short, off = candidate(pipe=100, living=25, walls=6), candidate(pipe=112, living=2, walls=6)
        few = candidate(pipe=111, living=14, walls=2)
        found = op.judge([short, off, few])
        self.assertIs(op.pick(found, op.weights("economy")), short)
        self.assertIs(op.pick(found, op.weights("maintenance")), off)
        self.assertIs(op.pick(found, op.weights("simple")), few)
        for want, chosen in (("pipe", short), ("rooms", off), ("work", few)):
            self.assertIs(op.pick(found, op.weights(op.CUSTOM, {want: 10})), chosen, want)

    def test_no_profile_makes_a_load_bearing_wall_cheap(self):
        for profile in op.PROFILES:
            by = op.weights(profile)
            self.assertGreaterEqual(by.bearing, 6.0, profile)
            self.assertGreater(by.bearing, by.walls, profile)

    def test_the_place_keeps_only_what_makes_sense(self):
        self.assertEqual(cx.clean_wants({"pipe": 40, "work": -3, "hot": "x", "other": 5, "rooms": 4}),
                         {"pipe": 10, "work": 0, "rooms": 4, "hot": 0})


def wing():
    """One storey, 14 x 11: a corridor in the middle, three bathrooms, a kitchen and a laundry apart from one another."""
    doc = Document()
    P = lambda x, y: np.array((x, y, 0.0))                      # noqa: E731
    bim.add_wall_loop(doc, [P(0, 0), P(14, 0), P(14, 11), P(0, 11)], W15)
    for a, b in (((0, 4.5), (14, 4.5)), ((0, 6), (14, 6)), ((4, 0), (4, 4.5)), ((6.2, 0), (6.2, 4.5)), ((10, 0), (10, 4.5)),
                 ((12, 0), (12, 4.5)), ((3, 6), (3, 11)), ((8, 6), (8, 11)), ((10.2, 6), (10.2, 11))):
        bim.add_wall(doc, P(*a), P(*b), W15)
    for p, name in (((2, 2), "Quarto 1"), ((5, 2), "WC 1"), ((8, 2), "Quarto 2"), ((11, 2), "WC 2"), ((13, 2), "Arrumos"),
                    ((7, 5.2), "Corredor"), ((1.5, 8), "Lavandaria"), ((5.5, 8), "Sala"), ((9, 8), "WC 3"), ((12, 8), "Cozinha")):
        bim.add_room(doc, p, name)
    for x, y, turned, kinds in ((4.5, 0.08, 0.0, 1), (10.4, 0.08, 0.0, 1), (9.8, 10.92, 180.0, -1)):
        for k, kind in enumerate(("wc", "basin", "shower")):
            bim.add_fixture(doc, P(x + kinds * 0.65 * k, y), kind, turned)
    bim.add_fixture(doc, P(12.0, 10.92), "kitchen_sink", 180.0)
    bim.add_appliance(doc, P(1.0, 10.92), "washing_machine", 180.0)
    bim.add_appliance(doc, P(2.2, 10.92), "water_heater", 180.0)
    return doc


def small():
    """A bathroom, a kitchen with the heater: one way to organise it, quick to make."""
    doc = Document()
    P = lambda x, y: np.array((x, y, 0.0))                      # noqa: E731
    bim.add_wall_loop(doc, [P(0, 0), P(6, 0), P(6, 3), P(0, 3)], W15)
    bim.add_wall(doc, P(3, 0), P(3, 3), W15)
    bim.add_room(doc, (1.5, 1.5), "WC")
    bim.add_room(doc, (4.5, 1.5), "Cozinha")
    for x, kind in ((0.6, "wc"), (1.6, "basin")):
        bim.add_fixture(doc, P(x, 0.08), kind, 0.0)
    bim.add_fixture(doc, P(4.0, 0.08), "kitchen_sink", 0.0)
    bim.add_appliance(doc, P(5.4, 0.08), "water_heater", 0.0)
    return doc


def run(doc, name, params=None):
    result = commands.run(doc, name, params or {})
    assert result.ok, result.message
    return result


def pipes(doc):
    return {o.id for o in doc.objects.values() if o.is_bim and o.ifc_class in ("IfcPipeSegment", "IfcPipeFitting")}


def fast(doc):
    return max(n.numbers["v_max"] for n in mep_size.report(doc, "water").nets if n.numbers.get("v_max"))


class OnAProject(unittest.TestCase):
    doc_of = staticmethod(small)

    @classmethod
    def setUpClass(cls):
        i18n.set_language("pt")
        cls.doc = cls.doc_of()
        run(cls.doc, "doc.mep.configure", SIDES)
        cls.mark = cls.doc.undo_mark()

    def tearDown(self):
        i18n.set_language("pt")
        while self.doc.undo_mark() != self.mark and self.doc.can_undo():
            self.doc.undo()
        self.assertEqual(pipes(self.doc), set())


class Compared(OnAProject):
    """A house whose bathrooms are apart: its networks can really be organised in several ways."""
    doc_of = staticmethod(wing)

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        doc = cls.doc
        cls.told = []
        doc.subscribe(lambda changed, removed: cls.told.append((set(changed), set(removed))))
        cls.before = (set(doc.objects), doc.undo_mark(), list(doc._redo), doc.modified, mep.settings(doc))
        cls.found = mo.compare(doc)
        cls.after = (set(doc.objects), doc.undo_mark(), list(doc._redo), doc.modified, mep.settings(doc))
        cls.heard = list(cls.told)

    def test_the_project_is_as_it_was(self):
        self.assertEqual(self.after, self.before)
        self.assertEqual(self.heard, [(set(), set())])          # (told once, of nothing: no pipe was ever drawn)

    def test_several_ways_each_for_someone(self):
        found = self.found
        self.assertEqual((found.explored.laid, found.by, found.now), (8, "balanced", None))
        self.assertGreaterEqual(len(found.alternatives), 3)
        self.assertEqual(sorted(p for a in found.alternatives for p in a.profiles), sorted(op.PROFILES))
        by = {p: a for a in found.alternatives for p in a.profiles}
        least = min(a.made.pipe for a in found.alternatives)
        self.assertAlmostEqual(by["economy"].made.pipe, least)
        self.assertLess(by["maintenance"].candidate.numbers.living, by["economy"].candidate.numbers.living)
        self.assertLess(by["performance"].made.needed, by["balanced"].made.needed)
        self.assertGreater(by["performance"].made.thick, by["balanced"].made.thick)

    def test_all_serve_everything_and_are_checked_alike(self):
        for one in self.found.alternatives:
            self.assertEqual((one.made.unjoined, one.made.clashes.get("bearing_wall", 0)), (0, 0), one.profiles)
            self.assertEqual({n.calc for n in one.made.nets}, {"pending", "sized"}, one.profiles)       # (the pressure not said)

    def test_what_is_told_of_them(self):
        lines = words.text(self.found)
        said = "\n".join(lines)
        for key in ("mep.opt.fixed", "mep.opt.unknown", "mep.opt.simple", "mep.opt.how_to_use"):
            self.assertIn(t(key), said)
        self.assertIn(t("mep.opt.recommended"), said)
        self.assertNotIn("mep.opt", said)                       # (every key has its words)
        best = self.found.best
        self.assertTrue(best.pros and best.cons)                # (what it loses is told too)

    def test_the_one_used_is_the_one_shown_and_is_kept_to(self):
        doc = self.doc
        want = next(a for a in self.found.alternatives if "economy" in a.profiles)
        made = automation.run(doc, native.get("gerar_aguas_esgotos"), {"profile": "economy"}, automation.context_of(doc))
        self.assertEqual((made.state, made.undo_steps), ("done", 1))
        now = mo.survey(doc)
        self.assertAlmostEqual(now.pipe, want.made.pipe, 2)
        self.assertEqual((now.joints, now.clashes), (want.made.joints, want.made.clashes))
        self.assertEqual((mep.settings(doc)["profile"], mep.settings(doc)["ways"]), ("economy", "short"))
        before = pipes(doc)
        run(doc, "doc.mep.update")
        run(doc, "doc.mep.water.generate")                      # (nothing said: as the project has it)
        self.assertEqual(pipes(doc), before)
        # the drains alone organised another way: the water stays, and no profile is said to have chosen it all
        water = {g for g in before if doc.ifc.system_of(g) in ("cold", "hot")}
        run(doc, "doc.mep.water.generate", {"what": "drains", "stacks": "own"})
        self.assertLessEqual(water, pipes(doc))
        place = mep.settings(doc)
        self.assertEqual((place["profile"], place["stacks"], place["ways"]), ("", "own", "short"))


class Used(OnAProject):

    def test_slower_water_when_asked(self):
        doc = self.doc
        run(doc, "doc.mep.water.generate", {"profile": "performance"})
        self.assertEqual(mep.settings(doc)["velocity"], op.QUIET)
        said = run(doc, "doc.mep.configure", {}).data["lines"]
        self.assertTrue(any(t("mep.field.layout") in line and t("mep.opt.profile.performance") in line for line in said), said)
        lines = run(doc, "doc.mep.size").data["lines"]
        self.assertLessEqual(fast(doc), op.QUIET + 1e-6)
        self.assertIn(t("mep.size.quiet", v="1,5", most="2,0"), lines)
        run(doc, "doc.mep.water.generate", {"profile": "unknown"})      # (the usual again)
        run(doc, "doc.mep.size")
        self.assertGreater(fast(doc), op.QUIET)
        place = mep.settings(doc)
        self.assertEqual((place["profile"], place["velocity"]), ("", 0.0))

    def test_said_by_hand(self):
        doc = self.doc
        run(doc, "doc.mep.water.generate", {"profile": "custom", "wants": [10, 0, 0, 3]})
        self.assertEqual((mep.settings(doc)["profile"], mep.settings(doc)["wants"]), ("custom", {"pipe": 10, "work": 0, "rooms": 0, "hot": 3}))
        run(doc, "doc.mep.water.generate", {"velocity": 1.2})
        place = mep.settings(doc)
        self.assertEqual((place["velocity"], place["profile"], place["wants"]), (1.2, "", {}))
        run(doc, "doc.mep.water.generate", {"velocity": -1.0})
        self.assertEqual(mep.settings(doc)["velocity"], 0.0)
        for wrong in ({"velocity": 0.2}, {"profile": "custom", "wants": [1, 2]}, {"velocity": 3.0}):
            self.assertFalse(commands.run(doc, "doc.mep.water.generate", wrong).ok, wrong)

    def test_what_is_locked_stays(self):
        doc = self.doc
        run(doc, "doc.mep.water.generate")
        run(doc, "doc.mep.water.lock", {"elements": sorted(pipes(doc)), "selected": True})
        before = {g: doc.get(g).mesh.verts.tobytes() for g in pipes(doc)}
        run(doc, "doc.mep.water.generate", {"profile": "performance"})
        found = mo.compare(doc)
        self.assertGreater(found.stay, 0)
        self.assertIn(t("mep.opt.stay", n=found.stay), words.notes(found))
        self.assertEqual({g: doc.get(g).mesh.verts.tobytes() for g in pipes(doc)}, before)

    def test_what_there_is_already_is_one_of_them(self):
        doc = self.doc
        run(doc, "doc.mep.water.generate")
        run(doc, "doc.mep.size")
        before = pipes(doc)
        found = mo.compare(doc)
        self.assertEqual(pipes(doc), before)
        self.assertIn(mo.NOW, found.now.profiles)
        self.assertIn(found.now, found.alternatives)            # (the usual one, which the program made)
        bim.add_fixture(doc, np.array((2.4, 0.08, 0.0)), "wc", 0.0)
        found = mo.compare(doc)
        self.assertEqual((found.now.profiles, found.now.made.unjoined), ([mo.NOW], 1))
        self.assertIs(found.cards[0], found.now)
        self.assertEqual({a.made.unjoined for a in found.alternatives}, {0})

    def test_given_up_half_way(self):
        doc, before = self.doc, (set(self.doc.objects), self.doc.undo_mark(), mep.settings(self.doc))

        def step(_done, _of, doing, _profile):
            if doing == "size":
                raise mo.Cancelled()
        with self.assertRaises(mo.Cancelled):
            mo.compare(doc, step=step)
        self.assertEqual((set(doc.objects), doc.undo_mark(), mep.settings(doc)), before)
        self.assertIsNone(doc._unseen)

    def test_the_same_twice(self):
        one, other = (run(self.doc, "doc.mep.alternatives", {"wants": [0, 0, 0, 10]}).data for _k in range(2))
        self.assertEqual(one, other)
        self.assertIn("custom", [p for a in one["alternatives"] for p in a["profiles"]])
        self.assertEqual((one["recommended"], one["not_judged"]), ("balanced", list(op.UNKNOWN)))

    def test_what_is_not_said_is_missing_in_all(self):
        doc = self.doc
        self.assertEqual(words.lacks(mo.compare(doc, "drains")), [])
        run(doc, "doc.mep.configure", {"sewer_side": "unknown"})
        lines = run(doc, "doc.mep.alternatives", {"what": "drains"}).data["lines"]
        missing = t("mep.opt.lacks", what=t("mep.water.note.no_discharge"))
        self.assertIn(missing, lines)
        data = run(doc, "doc.mep.alternatives", {"what": "drains", "sewer_side": "up"}).data     # (said with the comparison)
        self.assertNotIn(missing, data["lines"])
        self.assertEqual(mep.settings(doc)["sewer_side"], "")   # (…and not written in the project)
        run(doc, "doc.mep.alternatives.keep", {"name": "Para cima", "what": "drains", "sewer_side": "up"})
        self.assertFalse(mo.still(mo.explore(doc, "drains"), mo.kept(doc)[0]))
        run(doc, "doc.mep.water.generate", {"what": "drains", "sewer_side": "up", "stacks": "usual"})
        self.assertTrue(mo.still(mo.explore(doc, "drains"), mo.kept(doc)[0]))

    def test_a_part_alone(self):
        drains = mo.compare(self.doc, "drains")
        self.assertEqual({s for a in drains.alternatives for s in a.made.lengths}, {"sewage", "waste"})
        self.assertEqual([a.recipe.velocity for a in drains.alternatives], [0.0] * len(drains.alternatives))
        self.assertEqual(set(mo.Recipe("own", "short", 1.5).values("drains")), {"stacks"})
        self.assertEqual(set(mo.Recipe("own", "short", 1.5).values("water")), {"ways", "velocity"})

    def test_kept_with_the_project(self):
        doc = self.doc
        run(doc, "doc.mep.alternatives.keep", {"name": "Estudo A", "ways": "short", "measured": {"pipe": 31.5}})
        run(doc, "doc.mep.alternatives.keep", {"name": "Estudo A", "ways": "away", "velocity": 1.5})      # (in its place)
        run(doc, "doc.mep.alternatives.keep", {"name": "Só esgotos", "what": "drains"})
        self.assertEqual([(r["name"], r["ways"]) for r in mo.kept(doc)], [("Estudo A", "away"), ("Só esgotos", "")])
        self.assertEqual(pipes(doc), set())                     # (its recipe, no pipe)
        row = mo.kept(doc)[0]
        self.assertTrue(mo.still(mo.explore(doc), row))
        bim.add_fixture(doc, np.array((2.4, 0.08, 0.0)), "shower", 0.0)
        self.assertFalse(mo.still(mo.explore(doc), row))        # (the project changed: said)
        self.assertIn(t("mep.opt.changed"), "\n".join(run(doc, "doc.mep.alternatives").data["lines"]))
        run(doc, "doc.mep.alternatives.forget", {"name": "Estudo A"})
        self.assertEqual([r["name"] for r in mo.kept(doc)], ["Só esgotos"])
        for name, params in (("forget", {"name": "Estudo A"}), ("keep", {"name": "  "}), ("keep", {"name": "x", "ways": "y"})):
            self.assertFalse(commands.run(doc, "doc.mep.alternatives." + name, params).ok, params)
        with mock.patch.object(mo, "KEPT_MOST", 1):
            self.assertFalse(commands.run(doc, "doc.mep.alternatives.keep", {"name": "Outra"}).ok)

    def test_as_an_automation_it_changes_nothing(self):
        doc = self.doc
        before, undo = set(doc.objects), doc.undo_mark()
        for language in ("en", "pt"):
            i18n.set_language(language)
            made = automation.run(doc, native.get("comparar_redes"), {}, automation.context_of(doc))
            self.assertEqual((made.state, made.undo_steps), ("done", 0), made.message)
            self.assertIn(t("mep.opt.unknown"), made.steps[0].data["lines"])
        self.assertEqual((set(doc.objects), doc.undo_mark()), (before, undo))


class Window(OnAProject):

    def test_side_by_side(self):
        from PySide6 import QtWidgets
        from arqbim.ui import mep_options_window as ow
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        doc, used = self.doc, []
        found = ow.compare(None, doc, "all", progress=False)
        dialog = ow.CompareNetworks(None, doc, found, "all", lambda inputs: used.append(inputs))
        try:
            dialog.show()
            app.processEvents()
            self.assertEqual(len(dialog.columns), len(found.cards))
            self.assertFalse(dialog.columns[0]["picture"].grab().isNull())
            last = found.alternatives[-1]                       # (what is accepted is said whole: nothing is studied again)
            dialog.accept_one(last)
            self.assertEqual(used[-1], {"what": "all", "profile": "performance", "wants": [], "stacks": "usual", "ways": "usual",
                                        "velocity": op.QUIET})
            dialog.sliders["work"].setValue(7)
            dialog.slow.setChecked(True)
            dialog.accept_listed()
            self.assertEqual((used[-1]["profile"], used[-1]["wants"], used[-1]["velocity"]), ("custom", [0, 7, 0, 0], op.QUIET))
            dialog.part.setCurrentIndex(dialog.part.findData("water"))
            dialog.accept_one(last)
            self.assertEqual((used[-1]["what"], used[-1]["profile"], "stacks" in used[-1]), ("water", "", False))
            rows = dialog.list.topLevelItemCount()
            self.assertTrue(dialog.keep(last, "Noite").ok)
            self.assertEqual(dialog.list.topLevelItemCount(), rows + 1)
            dialog.list.setCurrentItem(dialog.list.topLevelItem(rows))
            self.assertTrue(dialog.forget().ok)
            self.assertEqual((dialog.list.topLevelItemCount(), mo.kept(doc)), (rows, []))
        finally:
            dialog.close()
            dialog.deleteLater()


class Unseen(unittest.TestCase):
    """Document.trial(unseen=True)"""

    def test_the_view_is_told_once_and_only_of_what_was_there(self):
        i18n.set_language("pt")
        doc = Document()
        P = lambda x, y: np.array((x, y, 0.0))                  # noqa: E731
        wall = bim.add_wall(doc, P(0, 0), P(4, 0), W15)
        bim.wall_axes(doc)
        told = []
        doc.subscribe(lambda changed, removed: told.append((set(changed), set(removed))))
        there, revision = set(doc.objects), doc.revision
        with doc.trial(unseen=True):
            with doc.trial(unseen=True):
                bim.add_wall(doc, P(0, 0), P(0, 3), W15)
            bim.add_wall(doc, P(4, 0), P(4, 3), W15)
            self.assertEqual(len(bim.wall_axes(doc)), 2)        # (the model's own notes follow)
            doc.execute(IfcCommand("x", lambda ifc: None, changed=list(there)))
            self.assertEqual(told, [])
        self.assertEqual(set(doc.objects), there)
        self.assertEqual(len(bim.wall_axes(doc)), 1)
        self.assertEqual(len(told), 1)
        self.assertLessEqual(there, told[0][0])
        self.assertEqual({g for g in told[0][0] if not g.startswith("__")} - there, set())
        self.assertEqual(told[0][1], set())
        self.assertGreater(doc.revision, revision)              # (nothing worked out inside is taken for now's)
        bim.add_wall(doc, P(0, 5), P(4, 5), W15)
        self.assertEqual(len(told), 2)                          # (and it hears again)
        self.assertTrue(wall)


class BesideAnInlet(unittest.TestCase):

    def test_a_drop_does_not_stop_short_of_the_tap(self):
        """A main 3.5 cm beside a basin's inlet, in plan: there is no room to come down from it and turn in, and the drop's
        end used to stay short of the basin (told «apart»). The branch comes from the pipe that has the room."""
        i18n.set_language("pt")

        def left(beside):
            doc = Document()
            P = lambda x, y: np.array((x, y, 0.0))              # noqa: E731
            bim.add_wall_loop(doc, [P(0, 0), P(4, 0), P(4, 3), P(0, 3)], W15)
            bim.add_room(doc, (2.0, 1.5), "WC")
            basin = bim.add_fixture(doc, P(2.0, 0.08), "basin", 0.0)
            storey = doc.ifc.storeys()[0][0]
            inlet = next(np.asarray(p.at) for p in mep.graph(doc).nodes[basin].ports if p.system == "cold")

            def action(ifc):
                for y in (inlet[1] + 0.035, inlet[1] + 0.9):
                    g = ifc.add_segment(catalog.BY_KEY["tubo_25"], (0.4, y), (3.6, y), 2.4, "Tubo", "pt", storey=storey).GlobalId
                    ifc.set_system([g], "cold", "pt")
                ifc.connect_fixture(basin, "pt")
            with mock.patch.object(branches, "BESIDE", beside):
                doc.execute(IfcCommand("x", action))
            node = mep.graph(doc).nodes[basin]
            return [p.to for p in node.ports if p.system == "cold"], [
                f["code"] for f in run(doc, "doc.mep.connectivity").data["findings"] if f["level"] == "error"]
        joined, wrong = left(branches.BESIDE)
        self.assertTrue(joined and joined[0])
        self.assertEqual(wrong, [])
        self.assertTrue(left(0.0)[1])                           # (what it was before)


class Words(unittest.TestCase):

    def test_every_word_there_is(self):
        for profile in op.PROFILES + (op.CUSTOM,):
            for key in ("mep.opt.profile.", "mep.opt.for."):
                self.assertIn(key + profile, texts.STRINGS)
        for part in ("mep.opt.ways.", "mep.opt.brief.ways."):
            for key in ("usual",) + cx.LAYOUT["ways"]:
                self.assertIn(part + key, texts.STRINGS)
        for part in ("mep.opt.stacks.", "mep.opt.brief.stacks."):
            for key in ("usual",) + cx.LAYOUT["stacks"]:
                self.assertIn(part + key, texts.STRINGS)
        for code in ("pipe", "joints", "walls", "slabs", "conflicts", "living", "through", "stacks", "needed", "wait", "unjoined", "thick"):
            self.assertIn("mep.opt.con." + code, texts.STRINGS)
            self.assertIn("mep.opt.ui.in." + code, texts.STRINGS)
            if code not in mo.ONLY_CONS:
                self.assertIn("mep.opt.pro." + code, texts.STRINGS)
        for key in texts.STRINGS:
            if key.startswith("mep.size.bad."):
                self.assertIn("mep.opt.problem." + key.rsplit(".", 1)[1], list(texts.STRINGS) + [
                    "mep.opt.problem.small_gutter", "mep.opt.problem.few_pipes"])       # (the roof's: not in this comparison)


if __name__ == "__main__":
    unittest.main()
