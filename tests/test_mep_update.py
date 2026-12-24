"""(0.728) AutoMEP brought up to date after a change (docs/ARQSYNTH_AUTOMEP.md §7-E): only what changed is made again, and
what comes out is what making it all again would give; the architect's own and what is locked is told, not touched."""

import math
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ARQSYNTH_HOME", tempfile.mkdtemp())

import numpy as np

from arqbim import i18n
from arqbim.model import bim, commands, fixture_follow, mep, mep_patch, mep_update as mu, mep_water as mw
from arqbim.model import mep_electric as me
from arqbim.model.document import IfcCommand
from test_mep_electric import ready
from test_mep_water import SIDES, house, run


def storey(doc, k):
    return sorted(doc.storeys(), key=lambda s: s[2])[k][0]


def fixture(doc, kind, k=0):
    ifc = doc.ifc
    return next(o.id for o in doc.objects.values() if o.is_bim and o.storey == storey(doc, k) and (
        ifc.kind_of(o.id) == "fixture" and ifc.fixture_params(o.id)["kind"] == kind
        or ifc.kind_of(o.id) == "appliance" and ifc.appliance_params(o.id)["kind"] == kind))


def move(doc, ids, dx=0.0, dy=0.0):
    """(0.752) Moved away from its pipes, that stay: what is tried here is what puts right those that did not go after it
    (tests/test_fixture_follow.py: those that do)."""
    m = np.eye(4)
    m[:2, 3] = dx, dy
    with mock.patch.object(fixture_follow, "follow", return_value=None):
        bim.transform_objects(doc, ids, m, "Mover")


def pipes(doc, system=None):
    return {g for g, n in mep.graph(doc).nodes.items() if n.kind == "segment" and system in (None, n.system)}


def networks(doc):
    """What the networks are: their systems, length, equipment; and what is wrong with them."""
    read = mep.graph(doc)
    return sorted((tuple(n.systems), round(n.length, 1), len(n.equipment)) for n in read.networks), \
        sorted((f.code, f.level) for f in read.findings if f.level != "note")


def diameters(doc):
    return {g: round(2000 * n.radius) for g, n in mep.graph(doc).nodes.items() if n.kind == "segment"}


class Base(unittest.TestCase):
    make = staticmethod(house)

    @classmethod
    def setUpClass(cls):
        i18n.set_language("pt")
        cls.doc = cls.make()
        cls.prepare()
        cls.mark = cls.doc.undo_mark()

    @classmethod
    def prepare(cls):
        run(cls.doc, "doc.mep.configure", {"pressure": 300, "power": "single"})
        run(cls.doc, "doc.mep.water.generate", dict(SIDES))
        run(cls.doc, "doc.mep.size")

    def setUp(self):
        i18n.set_language("pt")

    def tearDown(self):
        i18n.set_language("pt")
        self.back(self.mark)

    def back(self, mark):
        while self.doc.undo_mark() > mark and self.doc.can_undo():
            self.doc.undo()


class Networks(Base):
    """One house with its networks made and pre-sized, put back after each."""

    def same_as_whole(self, change, least):
        """The change made, the update equal to making it all again — with at least so many pipes kept."""
        doc, before = self.doc, pipes(self.doc)
        change()
        mark = doc.undo_mark()
        data = run(doc, "doc.mep.update").data
        self.assertEqual(doc.undo_mark(), mark + 1)
        mended, kept = networks(doc), len(before & pipes(doc))
        self.assertGreaterEqual(kept, least, data["lines"])
        self.assertEqual(run(doc, "doc.mep.update").data["words"], ": está tudo em dia, nada mudou.")
        run(doc, "doc.mep.size")
        sized = networks(doc), diameters(doc), len(run(doc, "doc.mep.clashes").data["crossings"])
        self.back(mark)
        difference, mep_patch.difference = mep_patch.difference, lambda found: None
        try:
            run(doc, "doc.mep.water.generate")
        finally:
            mep_patch.difference = difference
        whole = networks(doc)
        run(doc, "doc.mep.size")
        self.assertEqual(sorted(sized[1].values()), sorted(diameters(doc).values()))
        self.assertLessEqual(sized[2], len(run(doc, "doc.mep.clashes").data["crossings"]))
        self.assertEqual([(n[0], n[2]) for n in mended[0]], [(n[0], n[2]) for n in whole[0]])
        for a, b in zip(mended[0], whole[0]):
            self.assertAlmostEqual(a[1], b[1], delta=0.35)
        self.assertEqual(mended[1], whole[1])
        return data

    def test_nothing_changed_nothing_done(self):
        doc, before = self.doc, pipes(self.doc)
        mark = doc.undo_mark()
        data = run(doc, "doc.mep.update").data
        self.assertEqual((data["words"], data["settled"]), (": está tudo em dia, nada mudou.", False))
        self.assertEqual((doc.undo_mark(), pipes(doc)), (mark, before))

    def test_a_wc_moved(self):
        doc, wc = self.doc, fixture(self.doc, "wc")
        sizes = diameters(doc)
        data = self.same_as_whole(lambda: move(doc, [wc], 0.3), 50)
        self.assertEqual([m["element"] for m in data["moved"]], [wc, wc])
        self.assertAlmostEqual(data["moved"][0]["gap_m"], 0.3, places=3)
        self.back(self.mark)
        move(doc, [wc], 0.3)
        run(doc, "doc.mep.update")
        now = diameters(doc)
        other = {g for g in now if g in sizes and now[g] != sizes[g]}
        self.assertLessEqual(len(other), 1)             # (what stays keeps its diameter — but one that now turns into a new,
        self.assertTrue(all(now[g] > sizes[g] for g in other))     # thicker one; sized, it has its own again)
        run(doc, "doc.mep.size")
        self.assertEqual([g for g, d in diameters(doc).items() if g in sizes and d != sizes[g]], [])

    def test_a_little_move_is_not_missed(self):
        self.same_as_whole(lambda: move(self.doc, [fixture(self.doc, "wc")], 0.03), 50)

    def test_the_water_heater_moved(self):
        self.same_as_whole(lambda: move(self.doc, [fixture(self.doc, "water_heater")], -0.7), 55)

    def test_a_basin_deleted(self):
        self.same_as_whole(lambda: bim.delete(self.doc, [fixture(self.doc, "basin")]), 20)

    def test_a_basin_added(self):
        def add():
            self.doc.active_storey = storey(self.doc, 0)
            bim.add_fixture(self.doc, np.array((2.92, 1.4, 0.0)), "basin", 90.0)
        self.same_as_whole(add, 20)

    def test_a_pipe_deleted(self):
        read = mep.graph(self.doc)
        g = max((math.dist(n.ports[0].at, n.ports[1].at), g) for g, n in read.nodes.items()
                if n.kind == "segment" and n.system == "waste" and n.ports[0].at[2] != n.ports[1].at[2])[1]
        self.same_as_whole(lambda: bim.delete(self.doc, [g]), 40)

    def test_a_storey_raised(self):
        self.same_as_whole(lambda: bim.set_storey_elevation(self.doc, storey(self.doc, 1), 3.3), 30)
        self.assertNotIn("by_hand", [state for _m, state in mw.made(self.doc)])     # (moved with its storey: by nobody)

    def test_names_are_not_repeated(self):
        doc = self.doc
        move(doc, [fixture(doc, "wc")], 0.3)
        run(doc, "doc.mep.update")
        names = [doc.get(g).name for g in pipes(doc)]
        self.assertEqual(len(names), len(set(names)))

    def test_with_no_room_among_them_it_is_all_made_again(self):
        doc, before = self.doc, pipes(self.doc)
        move(doc, [fixture(doc, "wc")], 0.3)
        check = mep_patch.Patch.check
        mep_patch.Patch.check = lambda self: (_ for _ in ()).throw(mep_patch.NoRoom("x"))
        try:
            data = run(doc, "doc.mep.update").data
        finally:
            mep_patch.Patch.check = check
        self.assertFalse(before & pipes(doc))
        self.assertIn("por inteiro", " ".join(data["lines"]))
        self.assertEqual(networks(doc)[1], [])

    def test_moved_it_is_told_until_updated(self):
        doc, wc = self.doc, fixture(self.doc, "wc")
        move(doc, [wc], 0.3)
        self.assertEqual(mu.left_behind(doc, {wc, "x"}), [wc])
        self.assertEqual(mu.behind(doc), 1)
        found = run(doc, "doc.mep.connectivity").data["findings"]
        self.assertEqual([(f["code"], f["level"]) for f in found], [("apart", "error")])
        states = {n["system"]: (n["calculation"], n["why"]) for n in run(doc, "doc.mep.state").data["networks"]}
        self.assertEqual((states["cold"][1], states["hot"][1]), ("apart", ""))
        run(doc, "doc.mep.update")
        self.assertEqual((mu.left_behind(doc, {wc}), mu.behind(doc)), ([], 0))
        self.assertEqual(run(doc, "doc.mep.connectivity").data["findings"], [])

    def test_generating_again_says_only_what_changed_was_made(self):
        doc = self.doc
        move(doc, [fixture(doc, "wc")], 0.3)
        words = run(doc, "doc.mep.water.generate").data["words"]
        self.assertIn("Só o que mudou foi refeito", words)

    def test_saved_and_opened_it_goes_on(self):
        doc = self.doc
        move(doc, [fixture(doc, "wc")], 0.3)
        run(doc, "doc.mep.update")
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "casa.ifc")
            doc.save(path)
            again = type(doc)()
            again.open(path)
            self.assertEqual(networks(again), networks(doc))
            self.assertEqual(run(again, "doc.mep.update").data["settled"], False)
            before = pipes(again)
            move(again, [fixture(again, "wc")], -0.3)
            run(again, "doc.mep.update")
            self.assertGreater(len(before & pipes(again)), 50)
            self.assertEqual(networks(again)[1], [])

    def test_trying_changes_nothing(self):
        doc, before = self.doc, pipes(self.doc)
        move(doc, [fixture(doc, "wc")], 0.3)
        mark = doc.undo_mark()
        data = run(doc, "doc.mep.update", preview=True).data
        self.assertTrue(data["would_change"])
        self.assertEqual((doc.undo_mark(), pipes(doc)), (mark, before))
        self.assertIn("seriam refeitos", " ".join(data["lines"]))

    # ---- what is not the program's to make again
    def unmark(self, *systems):
        """A pipe of each network made the architect's: the networks are changed by hand from then on."""
        read = mep.graph(self.doc)
        these = [max((math.dist(n.ports[0].at, n.ports[1].at), g) for g, n in read.nodes.items()
                     if n.kind == "segment" and n.system == s)[1] for s in systems]
        self.doc.execute(IfcCommand("x", lambda ifc: [ifc._set_params(ifc.by_guid(g), {mw.STAMP: ""}) for g in these],
                                    touched=these))
        return these

    def test_on_a_network_changed_by_hand_only_the_branch(self):
        doc, wc, basin = self.doc, fixture(self.doc, "wc"), fixture(self.doc, "basin", 1)
        mine = self.unmark("cold", "sewage")
        before, sizes = pipes(doc, "cold") | pipes(doc, "sewage") | pipes(doc, "waste"), diameters(doc)
        move(doc, [wc], 0.3)
        move(doc, [basin], 0.2)
        self.assertEqual({(m.guid, m.system): m.state for m in mu.moved(doc)[0]}, {
            (wc, "cold"): mu.BRANCH, (wc, "sewage"): mu.BRANCH, (basin, "cold"): mu.BRANCH, (basin, "waste"): mu.BRANCH,
            (basin, "hot"): mu.REMADE})
        data = run(doc, "doc.mep.update").data
        self.assertEqual(set(data["branches"]), {wc, basin})
        now = pipes(doc)
        self.assertGreater(len(before & now), 40)
        self.assertTrue(set(mine) <= now)
        self.assertEqual(networks(doc)[1], [])
        after = diameters(doc)
        self.assertTrue(all(after[g] == sizes[g] for g in now & before))
        read = mep.graph(doc)                           # (its new branch as thick as the one it had)
        port = next(p for p in read.nodes[wc].ports if p.system == "sewage")
        self.assertEqual(after[port.to[0]], 90)
        self.assertEqual(run(doc, "doc.mep.update").data["settled"], False)

    def test_a_branch_that_does_not_go_in_stays_and_is_told(self):
        doc, wc, basin = self.doc, fixture(self.doc, "wc"), fixture(self.doc, "basin", 1)
        self.unmark("cold", "sewage", "hot")
        move(doc, [wc], 0.3)
        move(doc, [basin], 0.2)
        before, joined = pipes(doc), mw.made(doc)
        join = mu._Branches.join

        def refuses(work, guid, names):
            if guid == wc:
                raise mu.Unfit(guid)
            join(work, guid, names)
        mu._Branches.join = refuses
        try:
            data = run(doc, "doc.mep.update").data
        finally:
            mu._Branches.join = join
        self.assertEqual((data["branches"], data["failed"]), ([basin], [wc]))
        self.assertEqual(mu.left_behind(doc, {wc, basin}), [wc])
        self.assertIn(doc.get(wc).name, " ".join(data["lines"][-2:]))
        self.assertTrue(joined and before & pipes(doc))

    def test_the_architects_own_branch_only_when_asked(self):
        doc, wc = self.doc, fixture(self.doc, "wc")
        run(doc, "doc.mep.water.clear")
        doc.active_storey = storey(doc, 0)
        spec = mw.catalog.BY_KEY["tubo_25"]
        doc.execute(IfcCommand("x", lambda ifc: ifc.set_system([ifc._piece(spec, np.array((0.3, 0.3, 0.5)), np.array((
            2.8, 0.3, 0.5)), "pt", storey(doc, 0))], "cold", "pt")))
        doc.execute(IfcCommand("x", lambda ifc: ifc.connect_fixture(wc)))
        doc.execute(IfcCommand("x", lambda ifc: ifc.connect_fixture(fixture(doc, "basin"))))
        before = pipes(doc)
        move(doc, [wc], 0.25)
        data = run(doc, "doc.mep.update").data
        self.assertEqual((pipes(doc), data["settled"]), (before, False))
        self.assertIn("que desenhou", " ".join(data["lines"]))
        data = run(doc, "doc.mep.update", {"own": True}).data
        self.assertEqual((data["branches"], mu.behind(doc)), ([wc], 0))
        self.assertTrue(before & pipes(doc))
        self.assertEqual(mw.made(doc), [])              # (it is still his: the program marks nothing)

    def test_a_locked_network_is_only_told(self):
        doc = self.doc
        run(doc, "doc.mep.water.lock", {"elements": sorted(pipes(doc)), "locked": True})
        before = pipes(doc)
        move(doc, [fixture(doc, "wc")], 0.3)
        data = run(doc, "doc.mep.update").data
        self.assertEqual((pipes(doc), data["settled"]), (before, False))
        self.assertIn("trancadas", " ".join(data["lines"]))

    def test_a_wall_that_left_its_fixtures_is_told(self):
        doc = self.doc
        self.assertEqual(mu.off_wall(doc), [])
        wall = next(o.id for o in doc.objects.values() if o.is_bim and o.ifc_class == "IfcWall" and o.storey == storey(doc, 0)
                    and all(abs(float(p[1])) < 0.01 for p in doc.ifc.wall_axis(o.id)[:2]))
        move(doc, [wall], 0.0, -0.25)
        self.assertEqual(set(mu.off_wall(doc)), {fixture(doc, "wc"), fixture(doc, "basin")})
        self.assertIn("não encostam", " ".join(run(doc, "doc.mep.update").data["lines"]))

    def test_turned_with_the_building_the_same(self):
        doc = self.doc
        a = math.radians(30.0)
        m = np.eye(4)
        m[:2, :2] = (math.cos(a), -math.sin(a)), (math.sin(a), math.cos(a))
        bim.transform_objects(doc, [o.id for o in doc.objects.values() if o.is_bim], m, "Rodar")
        self.assertEqual(mu.behind(doc), 0)


class NotMade(unittest.TestCase):

    def test_with_a_free_3d_sketch_in_the_project(self):
        """(A sketch has no class and a number for an id: a loop that forgets it stops every one of these.)"""
        from arqbim.model.document import SketchObject
        i18n.set_language("pt")
        doc = house()
        sketch = SketchObject("Desenho livre", np.eye(4), next(o for o in doc.objects.values() if o.is_bim).mesh.copy())
        doc.objects[sketch.id] = sketch
        for command, params in (("needs", {}), ("water.generate", SIDES), ("size", {}), ("electric.generate", {}),
                                ("electric.state", {}), ("update", {}), ("state", {}), ("connectivity", {}), ("clashes", {}),
                                ("overview", {})):
            run(doc, "doc.mep." + command, dict(params))
        move(doc, [fixture(doc, "wc")], 0.3)
        self.assertEqual(mu.left_behind(doc, {fixture(doc, "wc"), sketch.id} - {sketch.id}), [fixture(doc, "wc")])
        run(doc, "doc.mep.update")
        self.assertEqual(mu.behind(doc), 0)

    def test_with_nothing_generated_nothing_is(self):
        i18n.set_language("pt")
        doc = house(heater=False)
        mark = doc.undo_mark()
        data = run(doc, "doc.mep.update").data
        self.assertEqual((data["settled"], doc.undo_mark(), pipes(doc)), (False, mark, set()))
        self.assertIn("ainda não gerou", data["words"])

    def test_the_automation_does_it_in_one_step(self):
        from arqbim.core.automation import native
        from arqbim.model import automation
        i18n.set_language("pt")
        doc = house()
        run(doc, "doc.mep.water.generate", dict(SIDES))
        run(doc, "doc.mep.size")
        move(doc, [fixture(doc, "wc")], 0.3)
        mark = doc.undo_mark()
        flow = native.get("atualizar_instalacoes")
        done = automation.run(doc, flow, {}, {})
        self.assertTrue(done.ok)
        self.assertEqual(doc.undo_mark(), mark + 1)
        self.assertEqual(mu.behind(doc), 0)
        self.assertNotIn("none", [n["calculation"] for n in run(doc, "doc.mep.state").data["networks"]])


class Electricity(Base):
    """Two flats with their electricity made, put back after each."""
    make = staticmethod(ready)

    @classmethod
    def prepare(cls):
        run(cls.doc, "doc.mep.electric.generate")

    def there(self):
        doc = self.doc
        return ({o.id for o, _e, _k in me._elements(doc)}, {g for g, _n in doc.ifc.circuits()})

    def spots(self):
        doc = self.doc
        return sorted((k,) + tuple(round(v, 2) for v in me._where(doc, o, e)[:3]) for o, e, k in me._elements(doc))

    def wall(self, x):
        doc = self.doc
        return next(o.id for o in doc.objects.values() if o.is_bim and o.ifc_class == "IfcWall" and all(
            abs(float(p[0]) - x) < 0.01 for p in doc.ifc.wall_axis(o.id)[:2]))

    def test_a_wall_moved_only_its_rooms(self):
        doc = self.doc
        points, circuits = self.there()
        move(doc, [self.wall(3.5)], 0.25)
        data = run(doc, "doc.mep.update").data
        now, wired = self.there()
        self.assertGreater(len(points & now), 0.7 * len(points))
        self.assertTrue(circuits & wired)
        self.assertTrue(now - points, data["lines"])
        mended = self.spots()
        self.assertFalse(run(doc, "doc.mep.update").data["settled"])
        self.back(self.mark)
        move(doc, [self.wall(3.5)], 0.25)
        run(doc, "doc.mep.electric.clear")
        run(doc, "doc.mep.electric.generate")
        self.assertEqual(mended, self.spots())
        names = [n for _g, n in doc.ifc.circuits()]
        self.assertEqual(len(names), len(set(names)))

    def test_made_with_the_options_it_was_asked_with(self):
        doc = self.doc
        run(doc, "doc.mep.electric.generate", {"density": "generous", "panel": 3600.0})
        spots = self.spots()
        self.assertFalse(run(doc, "doc.mep.update").data["settled"])
        self.assertEqual(self.spots(), spots)

    def test_a_point_moved_by_hand_stays_and_one_deleted_does_not_come_back(self):
        doc = self.doc
        outlets = sorted(o.id for o, _e, k in me._elements(doc) if k == "outlet")
        move(doc, [outlets[0]], 0.0, 0.0)
        bim.delete(doc, [outlets[1]])
        run(doc, "doc.mep.update")
        points, _c = self.there()
        self.assertNotIn(outlets[1], points)
        self.assertIn(outlets[0], points)
        self.assertNotIn(outlets[1], self.there()[0])

    def test_a_breaker_the_architect_chose_stays(self):
        doc = self.doc
        guid = next(g for g, _n in doc.ifc.circuits() if doc.ifc.circuit_report(g)["kind"] == "outlets")
        doc.execute(IfcCommand("x", lambda ifc: ifc.edit_circuit(guid, breaker=20.0, section=4.0)))
        move(doc, [self.wall(3.5)], 0.25)
        run(doc, "doc.mep.update")
        if doc.ifc.by_guid(guid) is not None:
            self.assertEqual(doc.ifc.circuit_report(guid)["breaker"], 20.0)
        else:
            self.assertGreater(len(doc.ifc.circuits()), 0)

    def test_locked_it_is_as_it_was_and_said_to_be_up_to_date(self):
        doc = self.doc
        run(doc, "doc.mep.electric.lock", {"elements": sorted(self.there()[0]), "locked": True, "whole": True})
        mark, before = doc.undo_mark(), self.there()
        data = run(doc, "doc.mep.update").data
        self.assertEqual((data["settled"], data["words"]), (False, ": está tudo em dia, nada mudou."))
        self.assertEqual((doc.undo_mark(), self.there()), (mark, before))

    def test_two_rooms_in_one_space_are_not_done_twice(self):
        doc = self.doc
        way = max((o.id for o in doc.objects.values() if o.is_bim and o.ifc_class == "IfcWall" and all(
            abs(float(p[1]) - 7.0) < 0.01 for p in doc.ifc.wall_axis(o.id)[:2])))
        move(doc, [way], 0.0, 0.3)                      # (the two living rooms open to each other)
        found = me.read(doc, "all")
        self.assertEqual(len(found.twins), 1)
        self.assertEqual(len({r.id for r in found.rooms}), len(found.rooms))
        data = run(doc, "doc.mep.update").data
        self.assertIn("mesmo espaço", " ".join(data["lines"]))
        at = [s[:3] for s in self.spots()]
        self.assertEqual(len(at), len(set(at)))         # (no two of a kind in one place)

    def test_another_appliance_its_circuit_is_worked_out_again(self):
        doc = self.doc
        kitchen = next(r for r in me.read(doc, None).rooms if r.use == "cozinha")
        middle = kitchen.polygon.representative_point()
        doc.active_storey = storey(doc, 0)
        there = {o.id for o in doc.objects.values()}
        bim.add_appliance(doc, np.array((middle.x, middle.y, 0.0)), "fridge", 0.0)
        guid = next(o.id for o in doc.objects.values() if o.id not in there and o.ifc_class == "IfcElectricAppliance")
        run(doc, "doc.mep.update")                      # (a new one is fed)

        def report():
            return next(doc.ifc.circuit_report(c) for c, _n in doc.ifc.circuits() if guid in doc.ifc.circuit_points(c))
        before, (points, _circuits) = report(), self.there()
        doc.execute(IfcCommand("x", lambda ifc: ifc._set_params(ifc.by_guid(guid), {"Aparelho": "hob"}), touched=[guid]))
        self.assertTrue(run(doc, "doc.mep.update").data["settled"])
        after = report()
        self.assertNotEqual(before["power"], after["power"])
        self.assertNotEqual((before["breaker"], before["section"]), (after["breaker"], after["section"]))
        self.assertEqual(after["why"], [])
        self.assertGreater(len(points & self.there()[0]), len(points) - 6)

    def test_an_outlet_off_its_wall_is_told(self):
        doc = self.doc
        self.assertEqual([c for c, *_r in me.report(doc).faults if c == "off"], [])
        run(doc, "doc.mep.electric.lock", {"elements": sorted(self.there()[0]), "locked": True, "whole": True})
        way = max((o.id for o in doc.objects.values() if o.is_bim and o.ifc_class == "IfcWall" and all(
            abs(float(p[1]) - 7.0) < 0.01 for p in doc.ifc.wall_axis(o.id)[:2])))
        before = self.there()
        move(doc, [way], 0.0, 0.3)
        data = run(doc, "doc.mep.update").data
        self.assertTrue(before[0] <= self.there()[0] and before[1] <= self.there()[1])     # (locked: not touched…)
        self.assertIn("sem parede por trás", " ".join(data["lines"]))      # (…and told)

    def test_older_electricity_is_told(self):
        doc = self.doc

        def forget(ifc):
            building = mep._building(ifc)
            kept = me._json(ifc._params(building).get(me.STAMP))
            for r in kept["runs"].values():
                r.pop("o")
            ifc._set_params(building, {me.STAMP: me.json.dumps(kept)})
        doc.execute(IfcCommand("x", forget))
        before = self.there()
        data = run(doc, "doc.mep.update").data
        self.assertEqual((data["electricity_too_old"], self.there()), (True, before))
        self.assertIn("versão anterior", " ".join(data["lines"]))


if __name__ == "__main__":
    unittest.main()
