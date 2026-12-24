"""(0.739) The networks' pieces with the shape of real ones: the fittings' sockets (core/mep/pieces.py, ifc/pieces.py, ifc/swept_mesh.py), the
valves, cleanouts and cowls that stand on the pipes (model/mep_pieces.py) and their commands, tables and drawings."""

import math
import os
import shutil
import sys
import tempfile
import unittest

import ifcopenshell.util.element as ue
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from arqbim.core.mep import pieces as pc                                    # noqa: E402
from arqbim.i18n import t                                                   # noqa: E402
from arqbim.ifc import catalog, swept_mesh                                  # noqa: E402
from arqbim.model import bim, commands, drawings, mep, mep_center, mep_drawings, mep_made, schedules, water_calc     # noqa: E402
from arqbim.model import mep_pieces as mp                                   # noqa: E402
from arqbim.model.document import Document                                  # noqa: E402
from test_mep_water import house, run                                       # noqa: E402

SIDES = dict(what="all", water_side="up", sewer_side="down")


def pipe(doc, a, b, z=1.0, key="agua_25", system="cold", **more):
    return bim.add_segment(doc, np.array((*a, z), float), np.array((*b, z), float), catalog.BY_KEY[key], z, storey=doc.active_storey, system=system, **more)


def move(doc, ids, by):
    m = np.eye(4)
    m[:3, 3] = by
    bim.transform_objects(doc, ids, m, "Mover")


def save(doc, path):
    doc.save(path)


def load(path):
    doc = Document()
    doc.open(path)
    return doc


def fittings(doc):
    return sorted(o.id for o in doc.objects.values() if o.is_bim and o.ifc_class in ("IfcPipeFitting", "IfcDuctFitting", "IfcCableCarrierFitting")
                  and doc.ifc.kind_of(o.id) == "fitting")


def standing(doc, kind=None):
    return sorted(e.GlobalId for e in doc.ifc.pipe_pieces() if kind is None or doc.ifc.piece_params(e.GlobalId)["kind"] == kind)


def sockets(doc, g):
    e = doc.ifc.by_guid(g)
    return len(doc.ifc._body_of(e).Items) - len(doc.ifc.fitting_items(e))


def corner(key="agua_25", system="cold", turn=(3, 3)):
    doc = Document()
    a = pipe(doc, (0, 0), (3, 0), key=key, system=system)
    b = pipe(doc, (3, 0), turn, key=key, system=system, after=a)
    return doc, a, b


class Shapes(unittest.TestCase):
    """Pure numbers."""

    def test_how_pipes_are_joined(self):
        self.assertEqual(pc.joint("pipe", "PVC", "plastic", True), pc.RING)
        self.assertEqual(pc.joint("pipe", "PVC", "plastic", False), pc.GLUE)
        self.assertEqual(pc.joint("pipe", "Tubo multicamada", "plastic", False), pc.PRESS)
        self.assertEqual(pc.joint("pipe", "Cobre", "copper", False), pc.SOLDER)
        self.assertEqual(pc.joint("pipe", "Aço galvanizado", "steel", False), pc.THREAD)
        self.assertEqual((pc.joint("duct"), pc.joint("conduit")), (pc.SLEEVE, pc.GLUE))

    def test_sockets_hold_the_pipe(self):
        for how in pc.JOINTS[:-1]:
            for d in (0.012, 0.025, 0.063, 0.110, 0.200):
                length = pc.reach(how, d)
                outline = pc.socket(how, d, length)
                self.assertGreater(length, pc.LEAST)
                self.assertAlmostEqual(max(z for _r, z in outline), length)
                self.assertTrue(all(r >= d / 2 - 1e-12 for r, _z in outline), (how, d))             # (none goes into the pipe)
                self.assertGreater(max(r for r, _z in outline), d / 2 + 0.0009)
                xs, ys = zip(*outline)
                area = sum(xs[k] * ys[(k + 1) % len(xs)] - xs[(k + 1) % len(xs)] * ys[k] for k in range(len(xs))) / 2
                self.assertGreater(abs(area), 1e-7)

    def test_every_piece_is_whole_and_stays_in_its_length(self):
        for kind in pc.KINDS:
            for d in (0.016, 0.032, 0.063, 0.110):
                found = pc.solids(kind, d)
                self.assertGreater(len(found), 3, kind)
                self.assertTrue(all(s.look in pc.LOOKS for s in found))
                along = [z for s in found if s.form == "turn" and s.way == pc.Z for _r, z in s.outline]
                if kind != pc.COWL:
                    self.assertLessEqual(max(map(abs, along)), pc.half(kind, d) + 1e-9)
        self.assertEqual({s.look for s in pc.solids(pc.SHUTOFF, 0.02, hot=True)} & {"hot", "cold"}, {"hot"})
        self.assertEqual({s.look for s in pc.solids(pc.SHUTOFF, 0.02)} & {"hot", "cold"}, {"cold"})


class Sockets(unittest.TestCase):
    """What holds the pipes, on the fittings the program makes."""

    def test_by_the_material(self):
        for key, system, how in (("agua_25", "cold", pc.PRESS), ("cobre_12", "cold", pc.SOLDER), ("tubo_25", "cold", pc.GLUE), ("esgoto_110", "sewage", pc.RING)):
            doc, _a, _b = corner(key, system)
            made = fittings(doc)
            self.assertTrue(made)
            for g in made:
                self.assertEqual({m[3] for m in doc.ifc.fitting_mouths(g)}, {how}, key)
                self.assertEqual(sockets(doc, g), 2)
                self.assertEqual(doc.ifc.fitting_params(g)["joint"], how)
                self.assertTrue(doc.get(g).mesh.is_closed())
            self.assertEqual(doc.ifc.validate(express_rules=True), [])

    def test_what_each_is(self):
        doc, _a, _b = corner("esgoto_110", "sewage")
        found = [doc.ifc.fitting_params(g) for g in fittings(doc)]
        self.assertEqual([(p["form"], round(p["angle"]), p["sizes"][0]) for p in found], [("bend", 45, (110.0,))] * 2)
        self.assertEqual(mp.fitting_words(found[0]), ("Curva 45°", "Ø110"))
        doc = Document()
        main = pipe(doc, (0, 0), (4, 0))
        pipe(doc, (2, 0), (2, 2), key="agua_16", tee=main)
        (tee,) = fittings(doc)
        self.assertEqual(mp.fitting_words(doc.ifc.fitting_params(tee)), ("Tê", "Ø25 × Ø16"))
        self.assertEqual(sockets(doc, tee), 3)
        rows = mp.fitting_rows(doc)
        self.assertEqual([(r["system_name"], r["piece"], r["dn"], r["joint_name"], r["count"]) for r in rows], [("Água fria", "Tê", "Ø25 × Ø16", "Manga prensada", 1)])

    def test_ducts_and_conduits(self):
        doc = Document()
        a = pipe(doc, (0, 0), (3, 0), 2.5, "conduta_30x20", "supply_air")
        pipe(doc, (3, 0), (3, 3), 2.5, "conduta_30x20", "supply_air", after=a)
        (bend,) = fittings(doc)
        self.assertEqual({m[3] for m in doc.ifc.fitting_mouths(bend)}, {pc.FLANGE})
        lo, hi = doc.get(bend).mesh.bounds()
        self.assertAlmostEqual(float(hi[2] - lo[2]), 0.20 + 2 * pc.LIP, 4)
        self.assertTrue(doc.get(bend).mesh.is_closed())

    def test_they_follow_their_pipes(self):
        doc, a, b = corner()
        (bend,) = fittings(doc)
        was, steps = doc.ifc._params(doc.ifc.by_guid(bend))["Bolsas"], len(doc._undo)
        bim.set_pipe_types(doc, {g: catalog.BY_KEY["agua_40"] for g in (a, b)})
        self.assertEqual({round(1000 * m[4][0]) for m in doc.ifc.fitting_mouths(bend)}, {40})
        self.assertNotEqual(doc.ifc._params(doc.ifc.by_guid(bend))["Bolsas"], was)
        items = doc.ifc._body_of(doc.ifc.by_guid(bend)).Items
        self.assertEqual(len(items), 3)
        while len(doc._undo) > steps:
            doc.undo()
        self.assertEqual(doc.ifc._params(doc.ifc.by_guid(bend))["Bolsas"], was)
        self.assertEqual({round(1000 * m[4][0]) for m in doc.ifc.fitting_mouths(bend)}, {25})

    def test_plain_when_asked(self):
        doc, _a, _b = corner()
        (bend,) = fittings(doc)
        full, steps = doc.get(bend).mesh.volume(), len(doc._undo)
        done = run(doc, "doc.mep.pieces.generate", dict(sockets=False, valves=False, cleanouts=False))
        self.assertTrue(done.data["settled"])
        self.assertEqual((sockets(doc, bend), done.data["fittings"], len(doc._undo)), (0, 1, steps + 1))
        self.assertLess(doc.get(bend).mesh.volume(), full)
        pipe(doc, (0, 0), (0, 3), after=_a)                                 # (…and so those to come)
        self.assertTrue(all(sockets(doc, g) == 0 for g in fittings(doc)))
        again = run(doc, "doc.mep.pieces.generate", dict(sockets=True))
        self.assertEqual(again.data["fittings"], len(fittings(doc)))
        self.assertTrue(all(sockets(doc, g) for g in fittings(doc)))
        self.assertFalse(run(doc, "doc.mep.pieces.generate", {}).data["settled"])

    def test_a_project_of_before(self):
        """Nothing changes when it is opened; with the first fitting that does, all of them get theirs, in the same step."""
        doc, a, _b = corner()
        c = pipe(doc, (0, 5), (3, 5))
        pipe(doc, (3, 5), (3, 8), after=c)

        doc.ifc.detail_pieces(False)
        doc.ifc._set_params(doc.ifc.file.by_type("IfcBuilding")[0], {"PecasDetalhe": ""})
        self.assertIsNone(doc.ifc.pieces_detailed())
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "antigo.ifc")
            save(doc, path)
            opened = load(path)
        self.assertEqual({sockets(opened, g) for g in fittings(opened)}, {0})
        steps = len(opened._undo)
        bim.set_pipe_types(opened, {a: catalog.BY_KEY["agua_32"]})
        self.assertEqual({sockets(opened, g) for g in fittings(opened)}, {2})
        while len(opened._undo) > steps:
            opened.undo()
        self.assertEqual({sockets(opened, g) for g in fittings(opened)}, {0})

    def test_the_program_s_own_shape_is_the_kernel_s(self):
        import ifcopenshell.geom
        doc, _a, _b = corner()
        main = pipe(doc, (0, 6), (4, 6))
        pipe(doc, (2, 6), (2, 8), key="agua_16", tee=main)
        settings = ifcopenshell.geom.settings()
        settings.set("use-world-coords", True)
        settings.set("mesher-linear-deflection", 0.0002)
        settings.set("mesher-angular-deflection", 0.1)
        for g in fittings(doc):
            shape = ifcopenshell.geom.create_shape(settings, doc.ifc.by_guid(g))
            verts = np.array(shape.geometry.verts).reshape(-1, 3)
            mine, tris, each = swept_mesh.swept_mesh(doc.ifc.by_guid(g), doc.ifc._placement_si(doc.ifc.by_guid(g)), doc.ifc.unit_scale)
            self.assertEqual(sum(each), len(tris))
            np.testing.assert_allclose(mine.min(axis=0), verts.min(axis=0), atol=6e-4)
            np.testing.assert_allclose(mine.max(axis=0), verts.max(axis=0), atol=6e-4)


class Standing(unittest.TestCase):
    """The pieces on a pipe, put by hand."""

    def test_put_on_a_pipe(self):
        doc = Document()
        g = pipe(doc, (0, 0), (3, 0))
        steps, found = len(doc._undo), [f.code for f in mep.graph(doc).findings]
        done = run(doc, "doc.mep.pieces.add", dict(element=g, kind="shutoff"))
        (one,) = done.created
        p = doc.ifc.piece_params(one)
        self.assertEqual((p["kind"], p["pipe"], p["size"], len(doc._undo)), ("shutoff", g, 25.0, steps + 1))
        np.testing.assert_allclose(p["at"], (1.5, 0, 1.0), atol=1e-6)
        np.testing.assert_allclose(p["handle"], (0, 0, 1), atol=1e-9)
        e = doc.ifc.by_guid(one)
        self.assertEqual((e.is_a(), e.PredefinedType, doc.ifc.system_of(one)), ("IfcValve", "ISOLATING", "cold"))
        self.assertTrue(doc.get(one).mesh.is_closed())
        self.assertEqual(mep.graph(doc).unread, [])
        self.assertEqual([f.code for f in mep.graph(doc).findings], found)           # (…no more than with the pipe alone)
        self.assertEqual(doc.ifc.validate(express_rules=True), [])
        doc.undo()
        self.assertEqual(standing(doc), [])

    def test_only_where_it_belongs(self):
        doc = Document()
        g = pipe(doc, (0, 0), (3, 0), key="esgoto_110", system="sewage")
        for params in (dict(element=g, kind="shutoff"), dict(kind="shutoff")):
            refused = commands.run(doc, "doc.mep.pieces.add", params)
            self.assertFalse(refused.ok)
            self.assertTrue(refused.message)
        self.assertTrue(run(doc, "doc.mep.pieces.add", dict(pipe=[g], kind="cleanout")).ok)
        self.assertEqual(standing(doc, "cleanout"), [e.GlobalId for e in doc.ifc.pipe_pieces()])
        self.assertEqual((mp.for_system("gas"), mp.for_system("hot")), ((), pc.WATER))

    def test_it_goes_with_its_pipe(self):
        doc = Document()
        g = pipe(doc, (0, 0), (3, 0))
        (one,) = run(doc, "doc.mep.pieces.add", dict(element=g, kind="shutoff", on=1.0)).created
        move(doc, [g], (0, 2, 0))
        np.testing.assert_allclose(doc.ifc.piece_params(one)["at"], (1, 2, 1), atol=1e-6)
        self.assertEqual(doc.ifc.piece_params(one)["pipe"], g)
        bim.set_pipe_types(doc, {g: catalog.BY_KEY["agua_40"]})              # (thicker: made again)
        self.assertEqual(doc.ifc.piece_params(one)["size"], 40.0)
        bim.delete(doc, [g])
        self.assertEqual(standing(doc), [])
        doc.undo()
        self.assertEqual(standing(doc), [one])

    def test_onto_the_part_it_is_on(self):
        """The pipe cut in two by a branch: it goes on on the piece it is on."""
        doc = Document()
        g = pipe(doc, (0, 0), (4, 0))
        (one,) = run(doc, "doc.mep.pieces.add", dict(element=g, kind="shutoff", on=3.0)).created
        pipe(doc, (2, 0), (2, 2), tee=g)
        p = doc.ifc.piece_params(one)
        a, b, _z = doc.ifc.segment_params(p["pipe"])
        self.assertTrue(min(a[0], b[0]) > 2.0)
        np.testing.assert_allclose(p["at"], (3, 0, 1), atol=1e-6)

    def test_moved_by_hand_it_stays_on_the_pipe(self):
        doc = Document()
        g = pipe(doc, (0, 0), (3, 0))
        (one,) = run(doc, "doc.mep.pieces.add", dict(element=g, kind="shutoff")).created
        move(doc, [one], (0.5, 0.04, 0))
        np.testing.assert_allclose(doc.ifc.piece_params(one)["at"], (2.0, 0, 1.0), atol=1e-6)       # (back on its axis)
        move(doc, [one], (0, 1.0, 0))                                                           # (taken off it: it is told)
        self.assertIsNone(doc.ifc.piece_params(one)["pipe"])
        self.assertIn("loose", [f["code"] for f in run(doc, "doc.mep.pieces.state", {}).data["faults"]])


class OnNetworks(unittest.TestCase):
    """The program's own, on the test house."""

    @classmethod
    def setUpClass(cls):
        cls.doc = house()
        run(cls.doc, "doc.mep.water.generate", dict(SIDES))
        cls.made = run(cls.doc, "doc.mep.pieces.generate", {})
        cls.mark = len(cls.doc._undo)

    def tearDown(self):
        while len(self.doc._undo) > self.mark:
            self.doc.undo()

    def _on(self, fixture, system):
        """{kinds of the pieces} between where the water comes in and a fixture."""
        out = set()
        on = {}
        for g in standing(self.doc):
            p = self.doc.ifc.piece_params(g)
            on.setdefault(p["pipe"], set()).add(p["kind"])
        for net in water_calc.networks(self.doc):
            if net["system"] == system:
                for g, row in net["pipes"].items():
                    if fixture in row["fixtures"]:
                        out |= on.get(g, set())
        return out

    def _of(self, kind):
        return [g for net in water_calc.networks(self.doc) for g in net["fixtures"] if water_calc._fixture_kind(self.doc.ifc, g) == kind]

    def test_where_they_go(self):
        self.assertTrue(self.made.ok, self.made.message)
        count = {k: len(standing(self.doc, k)) for k in pc.KINDS}
        self.assertEqual((count["check"], count["safety"], count["meter"]), (1, 1, 0))
        self.assertGreaterEqual(count["room_valve"], 2)
        for net in water_calc.networks(self.doc):                            # (none that cannot be shut, before it and at the entry)
            for f in net["fixtures"]:
                self.assertTrue(self._on(f, net["system"]) & {pc.SHUTOFF, pc.ROOM})
        for f in self._of("water_heater"):
            self.assertTrue({pc.SHUTOFF, pc.CHECK, pc.SAFETY} <= self._on(f, "cold"))
            self.assertFalse({pc.CHECK, pc.SAFETY} & self._on(f, "hot"))
        self.assertEqual(run(self.doc, "doc.mep.pieces.state", {}).data["faults"], [])

    def test_at_hand(self):
        """Not by the ceiling nor on the floor when the pipe comes by there."""
        floors = {g: z for g, _n, z in self.doc.storeys()}
        for kind in (pc.SHUTOFF, pc.ROOM):
            for g in standing(self.doc, kind):
                up = float(self.doc.ifc.piece_params(g)["at"][2]) - floors[self.doc.get(g).storey]
                self.assertTrue(0.30 <= up <= 1.80 + 1e-6, (self.doc.get(g).name, up))

    def test_a_room_the_water_of_others_goes_through(self):
        """(0.748: the pipe comes in by the corner and the riser goes up from it, a hand from the shower's: the room's valve would be there, by the
        ceiling, and the hot water's has no room at all — each fixture has its own instead, at hand; the bathroom over it, the last, one for all)"""
        floors = sorted((z, g) for g, _n, z in self.doc.storeys())
        for system, kinds in (("cold", ("wc", "basin", "shower")), ("hot", ("basin", "shower"))):
            for kind in kinds:
                low, high = sorted(set(self._of(kind)), key=lambda g: float(self.doc.ifc._placement_si(self.doc.ifc.by_guid(g))[2, 3]))
                self.assertEqual(self._on(low, system) & {pc.SHUTOFF, pc.ROOM}, {pc.SHUTOFF}, (system, kind))
                self.assertIn(pc.ROOM, self._on(high, system), (system, kind))
        self.assertEqual({self.doc.get(g).storey for g in standing(self.doc, pc.ROOM)}, {floors[1][1]})
        self.assertEqual([n for n in self.made.data["notes"] if n["code"] in ("no_room", "high")], [])

    def test_the_example_house(self):
        """The one that comes with the program, the way the water comes in not said: every fixture can be shut; that there is no general
        valve is told as that, not as the fixtures'."""
        path = os.path.join(tempfile.mkdtemp(), "casa.ifc")
        shutil.copy(os.path.join(os.path.dirname(__file__), "..", "exemplos", "Casa de teste completa.ifc"), path)
        doc = load(path)
        run(doc, "doc.mep.water.generate", dict(what="all"))
        done = run(doc, "doc.mep.pieces.generate", {})
        self.assertEqual([n["code"] for n in done.data["notes"] if n["code"] != "high"], ["no_general"])
        self.assertEqual(run(doc, "doc.mep.pieces.state", {}).data["faults"], [])
        self.assertTrue(standing(doc, "cleanout"))

    def test_the_way_the_water_goes(self):
        """The heater's: the shut-off first, then the check valve, the safety valve the nearest to it; each looking the water's way."""
        (heater,) = set(self._of("water_heater"))
        at = {k: self.doc.ifc.piece_params(g) for g in standing(self.doc) for k in (self.doc.ifc.piece_params(g)["kind"],) if k in (pc.CHECK, pc.SAFETY)}
        same = [self.doc.ifc.piece_params(g) for g in standing(self.doc, "shutoff") if self.doc.ifc.piece_params(g)["pipe"] == at["check"]["pipe"]]
        order = [float(np.dot(p["at"], at["check"]["way"])) for p in (same[0], at["check"], at["safety"])]
        self.assertEqual(order, sorted(order))
        self.assertGreater(order[1] - order[0], pc.half(pc.SHUTOFF, 0.02) + pc.half(pc.CHECK, 0.02))
        self.assertEqual(self._on(heater, "cold") >= {pc.CHECK}, True)

    def test_clear_of_the_fittings_and_of_one_another(self):
        ifc = self.doc.ifc
        for g in standing(self.doc):
            p = ifc.piece_params(g)
            if p["kind"] == pc.COWL:
                continue
            a, way, length = ifc._pipe_line(p["pipe"])
            on, half = float(np.dot(p["at"] - a, way)), pc.half(p["kind"], p["size"] / 1000.0)
            self.assertLess(half, on + 1e-6)
            self.assertLess(on + half, length + 1e-6)
            for other in standing(self.doc):
                q = ifc.piece_params(other)
                if other > g and q["pipe"] == p["pipe"] and q["kind"] != pc.COWL:
                    self.assertGreaterEqual(math.dist(p["at"], q["at"]) + 1e-6, half + pc.half(q["kind"], q["size"] / 1000.0))

    def test_on_the_stacks(self):
        self.assertEqual([round(float(self.doc.ifc.piece_params(g)["at"][2]), 2) for g in standing(self.doc, "cowl")], [6.3, 6.3])    # (the stack's, a sink's vent)
        cleans = sorted(float(self.doc.ifc.piece_params(g)["at"][2]) for g in standing(self.doc, "cleanout"))
        self.assertEqual(len(cleans), 2)
        self.assertTrue(all(0.10 <= z - floor <= 2.10 for z, floor in zip(cleans, (0.0, 3.0))), cleans)          # (within reach, over the fixtures' joints)
        self.assertEqual([mp.clean_storeys(list(range(n))) for n in (0, 1, 2, 4, 5, 7)], [[], [0], [0, 1], [0, 3], [0, 3, 4], [0, 3, 6]])
        state = run(self.doc, "doc.mep.sewer.state", {})
        self.assertIn("No modelo: 2", " ".join(state.data["lines"]))

    def test_run_again_changes_nothing(self):
        steps, was = len(self.doc._undo), standing(self.doc)
        again = run(self.doc, "doc.mep.pieces.generate", {})
        self.assertFalse(again.data["settled"])
        self.assertEqual((len(self.doc._undo), standing(self.doc)), (steps, was))

    def test_the_networks_are_as_they_were(self):
        self.assertEqual(mep.graph(self.doc).unread, [])
        self.assertEqual(self.doc.ifc.validate(express_rules=True), [])
        self.assertTrue(all(self.doc.get(g).mesh.is_closed() for g in standing(self.doc) + fittings(self.doc)))

    def test_what_is_the_architect_s_stays(self):
        ifc, there = self.doc.ifc, standing(self.doc, "shutoff")

        def free(g):                                                       # (metres it can still go along its pipe)
            p = ifc.piece_params(g)
            a, way, _length = ifc._pipe_line(p["pipe"])
            on, room = float(np.dot(p["at"] - a, way)), ifc.piece_room(p["pipe"], "shutoff")
            return room[1] - on if float(np.dot(way, p["way"])) > 0 else on - room[0]
        moved = next(g for g in there if free(g) > 0.05)
        locked, dropped = [g for g in there if g != moved][:2]
        way = ifc.piece_params(moved)["way"]
        move(self.doc, [moved], tuple(0.03 * way))
        run(self.doc, "doc.mep.electric.lock", dict(elements=[locked], locked=True))
        kind, at = "shutoff", self.doc.ifc.piece_params(dropped)["at"]
        bim.delete(self.doc, [dropped])
        run(self.doc, "doc.mep.pieces.generate", {})
        self.assertIn(moved, standing(self.doc))
        self.assertIn(locked, standing(self.doc))
        self.assertFalse(any(math.dist(self.doc.ifc.piece_params(g)["at"], at) < 0.02 for g in standing(self.doc, kind)))    # (it does not come back)
        gone = run(self.doc, "doc.mep.made.clear", dict(what="pieces"))
        self.assertTrue(gone.ok)
        self.assertEqual(standing(self.doc), sorted([moved, locked]))

    def test_the_network_made_again(self):
        """The water made another way: the valves go with it, in the same step; then nothing is behind."""
        steps = len(self.doc._undo)
        done = run(self.doc, "doc.mep.water.generate", dict(SIDES, water_side="left"))
        self.assertTrue(done.ok, done.message)
        self.assertEqual(len(self.doc._undo), steps + 1)
        self.assertEqual(run(self.doc, "doc.mep.pieces.state", {}).data["faults"], [])
        self.assertFalse(run(self.doc, "doc.mep.update", {}, preview=True).data["would_change"])
        self.assertTrue(mp.plan(self.doc).idle)

    def test_sized(self):
        done = run(self.doc, "doc.mep.size", {})
        self.assertTrue(done.ok, done.message)
        for g in standing(self.doc):
            p = self.doc.ifc.piece_params(g)
            self.assertAlmostEqual(p["size"], 1000 * max(self.doc.ifc._size(self.doc.ifc.by_guid(p["pipe"]))), 1)
        self.assertTrue(mp.plan(self.doc).idle)

    def test_a_fixture_moved(self):
        wc = self._of("wc")[0]
        move(self.doc, [wc], (0.15, 0, 0))
        done = run(self.doc, "doc.mep.update", {})
        self.assertTrue(done.ok, done.message)
        self.assertEqual(run(self.doc, "doc.mep.pieces.state", {}).data["faults"], [])
        self.assertTrue(mp.plan(self.doc).idle)

    def test_kept_with_the_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "casa.ifc")
            save(self.doc, path)
            opened = load(path)
        self.assertEqual(standing(opened), standing(self.doc))
        self.assertTrue(mp.plan(opened).idle)
        self.assertEqual([len(sorted(ue.get_psets(opened.ifc.by_guid(g)))) > 0 for g in standing(opened)[:1]], [True])

    def test_tables(self):
        rows = schedules.rows(self.doc, "pipe_pieces")
        self.assertEqual(len(rows), len(standing(self.doc)))
        self.assertTrue(any(r["kind"] == "shutoff" and len(r["closes"]) == 8 for r in rows))
        count = schedules.rows(self.doc, "pipe_fittings")
        self.assertEqual(sum(r["count"] for r in count), len(fittings(self.doc)))
        counts = schedules.counts(self.doc)
        self.assertEqual((counts["pipe_pieces"], counts["pipe_fittings"]), (len(rows), len(count)))
        for category in ("pipe_pieces", "pipe_fittings"):
            _title, heads, lines, _totals = schedules.table_of(self.doc, category, lambda c: t("sched.col." + c), ",")
            self.assertTrue(lines and not any(h.startswith("sched.") for h in heads), heads)
        from arqbim.model import networks_report
        html = networks_report.report_html(self.doc)
        self.assertIn("Registo de corte Ø", html)

    def test_drawings(self):
        ground = self.doc.storeys()[0][0]
        for which, kinds in ((mep_drawings.COLD, ("shutoff", "check", "safety")), (mep_drawings.DRAINS, ("cleanout",))):
            pic = drawings.of_view(self.doc, mep_drawings.PLAN, "{}|{}".format(which, ground), "x").net
            words = [x.text for x in pic.legend]
            for kind in kinds:
                self.assertIn(t("mep.pc.kind." + kind), words)
            iso = drawings.of_view(self.doc, mep_drawings.ISO, which, "x").net
            self.assertTrue(any(t("mep.pc.kind." + kinds[0]) == x.text for x in iso.legend))
            self.assertIn(t("mep.dr.note.valves"), drawings.of_view(self.doc, mep_drawings.SCHEME, which, "x").net.notes)
        self.assertAlmostEqual(mep_drawings._on_line([0.05], 0.8, 0.1)[0], 0.24)                                # (clear of the arrow at its end)
        self.assertAlmostEqual(mep_drawings._on_line([0.78], 0.8, 0.1)[0], 0.56)
        self.assertAlmostEqual(mep_drawings._on_line([0.05], 0.3, 0.1)[0], 0.15)
        self.assertAlmostEqual(mep_drawings._on_line([1.95], 2.0, 0.1, [(2.0, 0.0)])[0], 2.0 - 0.47)
        self.assertEqual(mep_drawings._by_line([(1.0, 2.0)], (0.0, 0.0), (1.0, 0.0)), [(1.0, 2.0)])
        self.assertAlmostEqual(mep_drawings._past([], (0, 0), (1, 0), 0.1)[0], 0.36)
        self.assertEqual([round(v, 3) for v in mep_drawings._past([(0.1, 0.0)], (0, 0), (1, 0), 0.1)], [0.57, 0.36])     # (past the heater's)
        self.assertAlmostEqual(mep_drawings._past([(-0.5, 0.0), (0.0, 0.6)], (0, 0), (1, 0), 0.1)[0], 0.36)
        ons = mep_drawings._apart([0.0, 0.1, 0.2], 1.0)
        self.assertTrue(all(b - a >= 1.0 - 1e-9 for a, b in zip(ons, ons[1:])))
        self.assertAlmostEqual(sum(ons), 0.3)

    def test_the_center(self):
        center = mep_center.read(self.doc)
        section = next(r for r in mep_center._sections(self.doc, center) if r.key == "pieces")
        self.assertEqual(section.n, len(standing(self.doc)))
        self.assertEqual(sum(r.n for r in section.rows), section.n)

    def test_what_is_missing_is_told(self):
        bim.delete(self.doc, standing(self.doc, "safety") + standing(self.doc, "cleanout"))
        faults = {f["code"] for f in run(self.doc, "doc.mep.pieces.state", {}).data["faults"]}
        self.assertEqual(faults, {"bare", "blocked"})

    def test_their_record(self):
        """The architect deletes a pipe: its valve goes with it, and is not taken as one he does not want."""
        one = standing(self.doc, "check")[0]
        bim.delete(self.doc, [self.doc.ifc.piece_params(one)["pipe"]])
        self.assertNotIn(one, standing(self.doc))
        self.assertEqual(mep_made.there(self.doc, mp.SYSTEM).dropped, [])


if __name__ == "__main__":
    unittest.main()
