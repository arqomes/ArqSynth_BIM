"""0.736 — AutoMEP's gas: the arithmetic of the pipes (arqbim/core/mep/gas.py: Renouard's formulas, the smallest diameters that will do) and
all of it on a project (model/mep_gas.py, mep_gas_commands.py) — what gives the gas outside and off the openings, a meter to each dwelling, a
tap to each appliance, pipes beside the walls and never inside them, what is missing said and never made up, what the architect did kept."""

import math
import os
import sys
import tempfile
import unittest

import numpy as np
from shapely.geometry import LineString, Polygon, box

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim.core.automation import native  # noqa: E402
from arqbim.core.mep import context as cx  # noqa: E402
from arqbim.core.mep import gas as gs  # noqa: E402
from arqbim.i18n import t  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import automation, bim, commands, drawings, mep  # noqa: E402
from arqbim.model import mep_center as mc  # noqa: E402
from arqbim.model import mep_drawings as md  # noqa: E402
from arqbim.model import mep_gas as mg  # noqa: E402
from arqbim.model.document import Document  # noqa: E402
from test_mep_electric import DOOR, _lift, ready  # noqa: E402

GENERATE, STATE, UPDATE, LOCK, CLEAR, SHEETS, SET = ("doc.mep.gas.generate", "doc.mep.gas.state", "doc.mep.update", "doc.mep.water.lock",
                                                     "doc.mep.made.clear", "doc.mep.sheets", "doc.mep.configure")
SAID = dict(gas="bottles", gas_kind="butane", gas_pressure=28.0, hob=7.0, heater=25.0)
_SAVED = {}


def run(doc, name, preview=False, **params):
    got = commands.run(doc, name, params, preview=preview)
    if not got.ok:
        raise AssertionError(got.message)
    return got


def make(doc, **params):
    return run(doc, GENERATE, **dict(SAID, **params)).data


def house(n=1, m=1, degrees=0.0, heaters=True):
    """A copy of flats with a gas hob and a gas water heater in each kitchen."""
    key = (n, m, degrees, heaters)
    if key not in _SAVED:
        doc = ready(n=n, m=m, degrees=degrees)
        c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
        for g, _name, z in sorted(doc.storeys(), key=lambda q: q[2])[:n]:
            doc.active_storey = g
            for i in range(m):
                for x, y, kind, turn in ((7.6, 0.075, "gas_hob", 0.0), (8.925, 2.4, "gas_water_heater", 90.0))[:2 if heaters else 1]:
                    x += 9.0 * i
                    bim.add_appliance(doc, (x * c - y * s, x * s + y * c, z), kind, turn + degrees)
        _SAVED[key] = os.path.join(tempfile.mkdtemp(), "a.ifc")
        doc.save(_SAVED[key])
    doc = Document()
    doc.open(_SAVED[key])
    return doc


def things(doc, kind=None):
    return [o.id for o, _e, k in mg.mm.elements(doc, mg.SYSTEM) if kind is None or k == kind]


def pipes(doc):
    """{GlobalId: ((x, y, z), (x, y, z))} of the gas pipes."""
    nodes = mep.graph(doc).nodes
    return {g: tuple(p.at for p in nodes[g].ports) for net, _s in mg.networks(doc) for g in net.members if nodes[g].kind == "segment"}


def picture(doc):
    """All the gas there is, wherever it is: the same twice when nothing moved."""
    out = [(k, *(round(v, 3) for v in mg.place(doc, o, e))) for o, e, k in mg.mm.elements(doc, mg.SYSTEM)]
    sizes = {g: mg.size_of(doc.ifc, g) for g in pipes(doc)}
    return sorted(out, key=str) + sorted((sizes[g], *sorted(tuple(round(v, 3) for v in p) for p in ends)) for g, ends in pipes(doc).items())


def move(doc, ids, dx=0.0, dy=0.0):
    m = np.eye(4)
    m[:2, 3] = dx, dy
    bim.transform_objects(doc, ids, m, "Mover")


def of_kind(doc, kind):
    return [s.a.guid for s in mg.report(doc).appliances if s.a.kind == kind]


def faults(doc):
    return sorted({f["code"] for f in run(doc, STATE).data["faults"]} - {"no_air"})        # (the kitchens of the example have no window)


class Sums(unittest.TestCase):

    def test_the_pressure_lost_by_hand(self):
        # butane at 28 mbar, 1 m³/h along 10 m of a pipe 13 mm wide: 23200 · 1,44 · (1,2 · 10) · 1 / 13^4,82
        self.assertAlmostEqual(gs.loss("butane", 10.0, 1.0, 13.0, 28.0), 1.713, places=2)
        self.assertAlmostEqual(gs.loss("butane", 20.0, 1.0, 13.0, 28.0), 2 * 1.713, places=2)
        self.assertAlmostEqual(gs.loss("butane", 10.0, 2.0, 13.0, 28.0) / 1.713, 2 ** 1.82, places=2)
        into, part = 0.3 + 1.01325, 48.6 * 0.62 * 1.2 * 30.0 * 5.0 ** 1.82 / 16.0 ** 4.82
        self.assertAlmostEqual(gs.loss("natural", 30.0, 5.0, 16.0, 300.0), 1000.0 * (into - math.sqrt(into ** 2 - part)), places=6)
        self.assertEqual((gs.loss("butane", 0.0, 1.0, 13.0, 28.0), gs.loss("butane", 5.0, 0.0, 13.0, 28.0)), (0.0, 0.0))

    def test_the_speed_the_flow_and_the_climb(self):
        self.assertAlmostEqual(gs.velocity(1.0, 13.0, 28.0), 354.0 / (169.0 * 1.04125), places=6)
        self.assertAlmostEqual(gs.flow("butane", 32.0), 1.0)
        self.assertAlmostEqual(gs.climb("butane", 10.0), 1.293, places=3)          # (heavier than the air: it loses going up)
        self.assertAlmostEqual(gs.climb("natural", 10.0), -0.4526, places=3)       # (lighter: it wins)
        self.assertAlmostEqual(gs.heater_least(14.0), 14.0 * 4.186 * 25.0 / 60.0)

    def test_the_smallest_that_will_do(self):
        for gas, pressure, q in (("butane", 28.0, 1.0), ("natural", 21.0, 3.2), ("propane", 300.0, 9.0), ("natural", 21.0, 12.0)):
            made = {"a": gs.Pipe(8.0, 0.0, q), "b": gs.Pipe(6.0, 0.0, 0.7 * q), "c": gs.Pipe(3.0, -1.0, 0.3 * q)}
            ways = {"x": ["a", "b"], "y": ["a", "c"]}
            lost, medium = gs.size(gas, made, ways, pressure), pressure >= gs.MEDIUM
            self.assertLessEqual(max(lost.values()), gs.LOSS[medium] + 1e-6)
            self.assertTrue(all(gs.velocity(p.flow, gs.PIPES[p.size][1], pressure) <= gs.FASTEST[medium] for p in made.values()))
            self.assertTrue(made["a"].size >= made["b"].size and made["a"].size >= made["c"].size)
            if any(p.size for p in made.values()):                                 # (one size less all along is not enough)
                for p in made.values():
                    p.size = max(0, p.size - 1)
                each = {a: gs.lost(gas, made, way, pressure) for a, way in ways.items()}
                self.assertTrue(max(each.values()) > 0.5 * gs.LOSS[medium] or any(
                    gs.velocity(p.flow, gs.PIPES[p.size][1], pressure) > gs.FASTEST[medium] for p in made.values()))

    def test_what_stays_keeps_its_size(self):
        made = {"a": gs.Pipe(8.0, 0.0, 3.0, 0, True), "b": gs.Pipe(6.0, 0.0, 3.0)}
        lost = gs.size("natural", made, {"x": ["a", "b"]}, 21.0)
        self.assertEqual(made["a"].size, 0)
        self.assertGreater(lost["x"], gs.LOSS[False])                              # (and it is said, not hidden)

    def test_the_pipe_that_goes_down(self):
        ring = [(0, 0), (4, 0), (4, 3), (0, 3)]
        got = gs.drop(ring, (2.0, 0.0), (0, 1), (2.1, 0.05), 0.60, lambda p: 0.0)
        self.assertFalse(got.straight)
        self.assertAlmostEqual(abs(got.at[0] - 2.0), 0.30 + gs.BESIDE)
        self.assertAlmostEqual(got.at[1], gs.IN)
        way = gs.way_down(got, 2.3, (2.1, 0.05, 0.86))
        self.assertEqual((len(way), way[0][2], way[-1]), (4, 2.3, (2.1, 0.05, 0.86)))
        self.assertAlmostEqual(way[1][2], 0.86 - gs.UNDER)
        self.assertIsNone(gs.drop(ring, (2.0, 1.5), (0, 1), (2.0, 1.5), 0.60, lambda p: 0.0))      # (in the middle of the room)
        other = gs.drop(ring, (2.0, 0.0), (0, 1), (2.1, 0.05), 0.60, lambda p: 0.0, [got.at])
        self.assertGreaterEqual(math.dist(other.at, got.at), gs.APART)

    def test_the_tap_where_it_is_reached(self):
        for low, high, want in ((0.7, 2.3, 1.20), (1.5, 2.3, 1.58), (0.2, 1.0, 0.90)):
            self.assertAlmostEqual(gs.cock_height(low, high), want)

    def test_what_gives_it_off_the_openings(self):
        house_ = box(0, 0, 10, 8)
        spot = lambda x: {"outside": (x, -gs.IN), "inside": (x, 0.15 + gs.IN), "room": "r"}      # noqa: E731
        door = box(2.0, 0, 3.0, 0.15)
        got = gs.stands([spot(2.5), spot(4.0), spot(6.0)], gs.BOTTLES, house_, [door])
        self.assertEqual([round(s.back[0], 3) for s in got], [6.0])                # (a metre off it)
        got = gs.stands([spot(2.5), spot(4.0)], gs.BOTTLES, house_, [door])
        self.assertEqual([round(s.back[0], 3) for s in got], [4.0])                # (none so far: the best there is, and it is told)
        self.assertAlmostEqual(got[0].clear, 0.55, places=2)
        self.assertEqual(gs.stands([spot(6.0)], gs.BOTTLES, house_, standing=[box(5.8, -1, 6.2, -0.1)]), [])
        self.assertEqual(gs.stands([spot(6.0)], gs.BOTTLES, house_, lot=box(-1, -0.2, 11, 9)), [])
        self.assertEqual(gs.stands([spot(6.0)], gs.BOTTLES, house_, dropped=[(6.2, 0.0)]), [])


class OnProject(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.doc = house(2, 2)
        cls.first = make(cls.doc)

    def test_the_elements(self):
        ifc, count = self.doc.ifc, {k: len(things(self.doc, k)) for k in gs.KINDS}
        self.assertEqual(count, {gs.BOTTLES: 1, gs.BOX: 0, gs.METER: 4, gs.COCK: 8})
        self.assertEqual(count, self.first["count"])
        self.assertEqual({ifc.by_guid(g).is_a() for g in things(self.doc)}, {"IfcTank", "IfcFlowMeter", "IfcValve"})
        self.assertEqual({ifc.by_guid(g).PredefinedType for g in things(self.doc, gs.METER) + things(self.doc, gs.COCK)}, {"GASMETER", "GASCOCK"})
        self.assertEqual((self.first["left"], self.first["missing"], self.first["dwellings"], len(self.first["served"])), ([], [], 4, 8))
        for g in pipes(self.doc):
            systems = {r.RelatingGroup.PredefinedType for r in ifc.by_guid(g).HasAssignments or () if r.is_a("IfcRelAssignsToGroup")}
            self.assertEqual(systems, {"GAS"})

    def test_the_gas_gets_to_every_appliance(self):
        r = mg.report(self.doc)
        self.assertTrue(all(s.fed and s.cock and s.lost is not None for s in r.appliances))
        self.assertEqual((r.state, r.missing, faults(self.doc)), ("pending", [], []))
        self.assertEqual({f["code"] for f in run(self.doc, STATE).data["faults"]}, {"no_air"})
        joined = {g for net in mep.graph(self.doc).networks if "gas" in net.systems for g in net.members}
        self.assertFalse([f.code for f in mep.graph(self.doc).findings if joined & set(f.elements)])

    def test_the_pressure_by_hand(self):
        r, nodes = mg.report(self.doc), mep.graph(self.doc).nodes
        kw = {"gas_hob": SAID["hob"], "gas_water_heater": SAID["heater"]}
        flow, ways = {}, {}
        for s in r.appliances:                              # (from the appliance back to the bottles, by whatever is joined)
            seen, way, todo = {s.a.guid}, None, [(s.a.to, [])]
            while todo and way is None:
                g, before = todo.pop()
                if g in seen:
                    continue
                seen.add(g)
                if g in r.sources:
                    way = before
                elif nodes[g].kind != "equipment" or g in r.meters:
                    here = before + ([g] if nodes[g].kind == "segment" else [])
                    todo += [(p.to[0], here) for p in nodes[g].ports if p.to]
            ways[s.a.guid] = way
            for g in way:
                flow[g] = flow.get(g, 0.0) + kw[s.a.kind] / 32.0
        for s in r.appliances:
            by_hand = 0.0
            for g in ways[s.a.guid]:
                a, b = (p.at for p in nodes[g].ports)
                by_hand += gs.loss("butane", math.dist(a, b), flow[g], gs.PIPES[mg.size_of(self.doc.ifc, g)][1], 28.0)
            up = s.a.port[2] - doc_top(self.doc, r.sources[0])
            self.assertAlmostEqual(s.lost, by_hand + gs.climb("butane", up), delta=0.04)            # (the pieces inside the tees apart)
            self.assertLessEqual(s.lost, gs.LOSS[False])
            self.assertAlmostEqual(s.lost, self.first["lost"][s.a.guid], delta=0.03)

    def test_beside_the_walls_and_never_along_inside_them(self):
        walls = [box(*w) for w in ((0, -0.075, 18, 0.075), (0, 8.925, 18, 9.075), (0, 3.925, 18, 4.075), (0, 6.925, 18, 7.075),
                                   (8.925, 0, 9.075, 7), (-0.075, 0, 0.075, 9), (17.925, 0, 18.075, 9))]
        for a, b in pipes(self.doc).values():
            if math.dist(a[:2], b[:2]) > 0.05:
                line = LineString([a[:2], b[:2]])
                self.assertLess(max(line.intersection(w).length for w in walls), 0.30, (a, b))

    def test_each_dwelling_its_own_pipes(self):
        doc, nodes = self.doc, mep.graph(self.doc).nodes
        by_meter = {}
        for g, start in mg.starts(doc, nodes):
            if g in things(doc, gs.METER):
                by_meter[g] = [i for i, _k in gs.paths(nodes, start)]
        self.assertEqual(sorted(len(v) for v in by_meter.values()), [2, 2, 2, 2])
        for meter, served in by_meter.items():
            at = doc.ifc.gas_params(meter)["at"]
            self.assertGreater(at[1], 7.0)                                         # (in the common corridor)
            self.assertEqual({doc.get(g).storey for g in served}, {doc.get(meter).storey})
            self.assertEqual({int(np.mean(doc.get(g).mesh.bounds(), axis=0)[0] // 9) for g in served}, {int(at[0] // 9)})
        for net, _state in mg.networks(doc):                                       # (no dwelling's pipe goes through another's)
            if {g for g, _k, _m in net.equipment} & set(things(doc, gs.BOTTLES)):
                continue
            sides = {int(p.at[0] // 9) for g in net.members if nodes[g].kind == "segment" for p in nodes[g].ports if p.at[1] < 6.9}
            self.assertEqual(len(sides), 1)

    def test_the_bottles_outside_on_the_ground(self):
        g, = things(self.doc, gs.BOTTLES)
        low, high = self.doc.get(g).mesh.bounds()
        self.assertAlmostEqual(low[2], 0.0, delta=0.16)
        self.assertLess(box(low[0], low[1], high[0], high[1]).intersection(box(-0.07, -0.07, 18.07, 9.07)).area, 1e-3)
        self.assertGreaterEqual(mg.report(self.doc).clear, gs.OFF_OPENING)

    def test_the_taps(self):
        for g in things(self.doc, gs.COCK):
            z = self.doc.ifc.gas_params(g)["at"][2] % 3.0
            self.assertTrue(gs.COCK_LEAST <= z <= gs.COCK_MOST, z)
            at = self.doc.ifc.gas_params(g)["at"]
            self.assertTrue(any(LineString([(*a[:2], a[2]), (*b[:2], b[2])]).length >= 0 and math.dist(a[:2], b[:2]) < 0.01 and
                                math.dist(a[:2], at[:2]) < 0.01 and min(a[2], b[2]) <= at[2] <= max(a[2], b[2]) for a, b in pipes(self.doc).values()))

    def test_run_again_nothing_changes(self):
        doc = house()
        make(doc)
        before = picture(doc)
        got = run(doc, GENERATE).data
        self.assertEqual((picture(doc), got["settled"]), (before, False))
        self.assertEqual(run(doc, GENERATE, preview=True).data["would_change"], False)
        run(doc, UPDATE)
        self.assertEqual(picture(doc), before)

    def test_what_is_told(self):
        lines = "\n".join(self.first["lines"])
        for code in mg_not_checked():
            self.assertIn(t("mep.gs.pending." + code), lines)
        for code in ("concept", "at_once", "formula.low"):
            self.assertIn(t("mep.gs." + code), lines)
        self.assertEqual(self.first["state"], "conceptual")
        self.assertNotIn("{", lines)
        self.assertNotIn("mep.", lines)

    def test_in_the_centre_and_on_paper(self):
        doc = self.doc
        center = mc.read(doc)
        self.assertTrue(set(things(doc)) | set(pipes(doc)) <= set(center.pieces))
        self.assertIn("gas", [r.key for r in mc._sections(doc, center)])
        self.assertIn(t("mep.ce.discipline.gas"), [r.title for r in mc.rows(doc, center, "discipline")])
        views = [v for v in md.views(doc) if v[1].partition("|")[0] == "gas"]
        self.assertEqual(sorted(v[0] for v in views), sorted((md.PLAN, md.PLAN, md.SCHEME, md.ISO)))
        for kind, name, *_rest in views:
            drawing = drawings.of_view(doc, kind, name, "x")
            self.assertIsNotNone(drawing.bounds())
            self.assertTrue(drawing.net.lines or drawing.net.labels)


def doc_top(doc, guid):
    """Where the gas leaves what gives it."""
    p = doc.ifc.gas_params(guid)
    return mg.port_at(p["kind"], "outlet", p["at"], p["turn"])[2]


def mg_not_checked():
    from arqbim.model import mep_gas_commands as mgc
    return mgc.NOT_CHECKED


class Changed(unittest.TestCase):

    def setUp(self):
        self.doc = house()

    def test_a_preview_makes_nothing_and_one_step_back(self):
        doc, before = self.doc, set(self.doc.objects)
        would = run(doc, GENERATE, preview=True, **SAID).data
        self.assertEqual((set(doc.objects), would["would_change"]), (before, True))
        self.assertFalse(mep.settings(doc)["gas"])
        run(doc, SET, gas="bottles", gas_kind="butane", gas_pressure=28.0)
        run(doc, GENERATE, hob=7.0, heater=25.0)
        self.assertGreater(len(doc.objects), len(before) + 10)
        doc.undo()
        self.assertEqual(set(doc.objects), before)
        self.assertFalse(mg.mm.kept(doc, mg.SYSTEM))
        self.assertEqual(faults(doc), ["loose"])

    def test_what_nobody_said_is_not_made_up(self):
        doc = self.doc
        got = run(doc, GENERATE).data
        self.assertEqual((things(doc), pipes(doc), got["settled"]), ([], {}, False))
        self.assertIn(t("mep.gs.miss.gas"), got["lines"])
        got = run(doc, GENERATE, gas="bottles").data                               # (laid, and not sized)
        self.assertEqual((set(got["missing"]), got["lost"], got["sized"]), ({"gas_kind", "gas_pressure", "hob", "heater"}, {}, False))
        self.assertTrue(pipes(doc))
        r = mg.report(doc)
        self.assertEqual((r.state, {s.lost for s in r.appliances}, r.speed), ("to_size", {None}, {}))
        self.assertTrue(any(line.startswith(t("mep.gs.laid", sizes="@").partition("@")[0]) for line in got["lines"]))
        self.assertNotIn(t("mep.gs.formula.low"), got["lines"])
        got = run(doc, GENERATE, gas_kind="butane", gas_pressure=28, hob=7).data
        self.assertEqual((got["missing"], got["lost"]), (["heater"], {}))
        got = run(doc, GENERATE, heater=25).data
        self.assertEqual((got["missing"], len(got["lost"]), mg.report(doc).state), ([], 2, "pending"))

    def test_what_cannot_be(self):
        for wrong in (dict(gas_pressure=5.0), dict(hob=0.4), dict(heater=2.0)):
            with self.assertRaises(AssertionError):
                run(self.doc, GENERATE, **wrong)
        got = make(self.doc, gas_kind="natural")                                   # (natural gas in bottles)
        self.assertEqual((got["missing"], got["lost"]), (["odd_kind"], {}))
        self.assertIn(t("mep.gs.miss.odd_kind"), got["lines"])

    def test_the_settings_are_kept_and_cleared(self):
        doc = self.doc
        got = run(doc, SET, gas="tank", gas_kind="propane", gas_side="left", gas_pressure=37).data
        self.assertTrue(any(t("mep.gas_kind.propane") in line or t("mep.gas_kind.propane").lower() in line for line in got["lines"]), got["lines"])
        found = mep.settings(doc)
        self.assertEqual([found[k] for k in ("gas", "gas_kind", "gas_side", "gas_pressure")], ["tank", "propane", "left", 37.0])
        run(doc, GENERATE)
        self.assertEqual([len(things(doc, k)) for k in (gs.BOX, gs.BOTTLES)], [1, 0])
        self.assertLess(doc.ifc.gas_params(things(doc, gs.BOX)[0])["at"][0], 0.0)
        run(doc, SET, gas="unknown", gas_pressure=-1)
        found = mep.settings(doc)
        self.assertEqual((found["gas"], found["gas_pressure"] or 0), ("", 0))
        self.assertEqual({s for s in cx.CHOICES["gas"] if s} >= {"bottles", "tank", "network"}, True)

    def test_each_side(self):
        for side, test in (("left", lambda x, y: x < 0), ("right", lambda x, y: x > 9), ("down", lambda x, y: y < 0), ("up", lambda x, y: y > 9)):
            doc = house()
            make(doc, gas_side=side)
            at = doc.ifc.gas_params(things(doc, gs.BOTTLES)[0])["at"]
            self.assertTrue(test(at[0], at[1]), (side, at))
            self.assertGreaterEqual(mg.report(doc).clear, gs.OFF_OPENING)
            self.assertEqual(faults(doc), [])

    def test_off_the_openings_before_near(self):
        doc = self.doc                                      # (a door right where the way in was the shortest)
        make(doc)
        near = doc.ifc.gas_params(things(doc, gs.BOTTLES)[0])["at"]
        run(doc, CLEAR, what="gas")
        wall = min((o for o in doc.objects.values() if o.ifc_class == "IfcWall"), key=lambda o: abs(np.mean(o.mesh.verts, axis=0)[0] - 9.0))
        for along in (1.5, 4.0, 6.5):
            bim.add_opening(doc, wall.id, DOOR, bim.wall_frame(doc, wall.id), along, 1)
        make(doc)
        at = doc.ifc.gas_params(things(doc, gs.BOTTLES)[0])["at"]
        self.assertGreater(near[0], 9.0)
        self.assertLess(at[0], 9.0)
        self.assertGreaterEqual(mg.report(doc).clear, gs.OFF_OPENING)
        make(doc, gas_side="right")                         # (asked for there: put there, and told)
        self.assertEqual(faults(doc), ["near_opening"])

    def test_more_power_thicker_pipes(self):
        doc = self.doc
        make(doc, gas="network", gas_kind="natural", gas_pressure=21.0)
        before = max(mg.size_of(doc.ifc, g) for g in pipes(doc))
        make(doc, gas="network", gas_kind="natural", gas_pressure=21.0, hob=20.0, heater=60.0)
        self.assertGreater(max(mg.size_of(doc.ifc, g) for g in pipes(doc)), before)
        self.assertEqual((len(things(doc, gs.BOX)), len(things(doc, gs.COCK)), faults(doc)), (1, 2, []))
        self.assertLessEqual(max(s.lost for s in mg.report(doc).appliances), gs.LOSS[False])

    def test_an_appliance_moved_and_the_update(self):
        doc = self.doc
        make(doc)
        hob, = of_kind(doc, "gas_hob")
        move(doc, [hob], -0.6)
        got = run(doc, UPDATE).data
        self.assertTrue(got["settled"], got)
        self.assertEqual((faults(doc), len(things(doc, gs.COCK)), len(things(doc, gs.BOTTLES))), ([], 2, 1))
        self.assertTrue(all(s.fed for s in mg.report(doc).appliances))
        before = picture(doc)
        run(doc, UPDATE)
        self.assertEqual(picture(doc), before)

    def test_an_appliance_deleted_its_pipe_goes(self):
        doc = self.doc
        make(doc)
        long = sum(math.dist(*e) for e in pipes(doc).values())
        bim.delete(doc, of_kind(doc, "gas_hob"))
        make(doc)
        self.assertLess(sum(math.dist(*e) for e in pipes(doc).values()), long - 1.0)
        self.assertEqual((len(things(doc, gs.COCK)), faults(doc)), (1, []))

    def test_locked_all_stays(self):
        doc = self.doc
        make(doc)
        before = picture(doc)
        run(doc, LOCK, elements=[next(iter(pipes(doc)))], selected=True)
        self.assertEqual([s for _n, s in mg.networks(doc)], ["locked"])
        make(doc, hob=20.0, heater=60.0)
        self.assertEqual(picture(doc), before)
        run(doc, CLEAR, what="gas")
        self.assertTrue(pipes(doc))

    def test_what_is_new_goes_on_from_what_is_locked(self):
        doc = house(heaters=False)
        make(doc)
        before = set(pipes(doc))
        run(doc, LOCK, elements=[next(iter(before))], selected=True)
        doc.active_storey = sorted(doc.storeys(), key=lambda q: q[2])[0][0]
        bim.add_appliance(doc, (8.925, 2.4, 0.0), "gas_water_heater", 90.0)
        got = make(doc)
        self.assertEqual(got["left"], [])
        self.assertTrue(all(s.fed for s in mg.report(doc).appliances), got["lines"])
        self.assertGreater(len(set(pipes(doc)) & before), 0)
        self.assertEqual(len(things(doc, gs.BOTTLES)), 1)

    def test_a_piece_moved_stays_where_he_put_it(self):
        doc = self.doc
        make(doc)
        tap = things(doc, gs.COCK)[0]
        _lift(doc, tap, 0.35)
        where = list(doc.ifc.gas_params(tap)["at"])
        self.assertEqual(faults(doc), ["cock_height"])
        got = make(doc)
        self.assertEqual((list(doc.ifc.gas_params(tap)["at"]), len(things(doc, gs.COCK)), got["kept_by_hand"]), (where, 2, 1))

    def test_a_piece_locked_stays(self):
        doc = self.doc
        make(doc)
        bottles, = things(doc, gs.BOTTLES)
        self.assertEqual(run(doc, "doc.mep.electric.lock", elements=[bottles], locked=True).data["locked"], 1)
        got = make(doc, gas_side="left")
        self.assertEqual((things(doc, gs.BOTTLES), got["kept_locked"], faults(doc)), ([bottles], 1, []))
        run(doc, CLEAR, what="gas")
        self.assertEqual(things(doc), [bottles])

    def test_the_bottles_moved_are_gone_on_from(self):
        doc = self.doc
        make(doc)
        bottles, = things(doc, gs.BOTTLES)
        at = doc.ifc.gas_params(bottles)["at"]
        self.assertGreater(at[0], 9.0)
        move(doc, [bottles], 0.0, -1.0)
        make(doc)
        self.assertEqual(things(doc, gs.BOTTLES), [bottles])
        self.assertAlmostEqual(doc.ifc.gas_params(bottles)["at"][1], at[1] - 1.0, places=3)
        self.assertEqual(faults(doc), [])

    def test_taken_away(self):
        doc = self.doc
        before = set(doc.objects)
        make(doc)
        got = run(doc, CLEAR, what="gas").data
        self.assertTrue(got["settled"])
        self.assertEqual((set(doc.objects), things(doc), pipes(doc)), (before, [], {}))
        self.assertFalse(run(doc, CLEAR, what="gas").data["settled"])
        make(doc)
        self.assertEqual(faults(doc), [])

    def test_a_pipe_too_thin_is_told(self):
        doc = self.doc
        make(doc, gas="network", gas_kind="natural", gas_pressure=21.0, hob=20.0, heater=60.0)
        thick = [g for g in pipes(doc) if mg.size_of(doc.ifc, g) and math.dist(*pipes(doc)[g]) > 0.5]
        for g in thick:
            bim.set_type(doc, g, catalog.BY_KEY["gas_cobre_15"])
        self.assertTrue({"too_much", "too_fast"} & set(faults(doc)))
        self.assertEqual(mg.report(doc).state, "problems")

    def test_where_it_is_not_put(self):
        doc = ready(n=1, m=1)
        doc.active_storey = sorted(doc.storeys(), key=lambda q: q[2])[0][0]
        middle = bim.add_appliance(doc, (7.6, 1.8, 0.0), "gas_hob", 0.0)           # (on an island)
        bim.add_appliance(doc, (8.925, 2.4, 0.0), "gas_water_heater", 90.0)
        got = make(doc)
        self.assertEqual([(d["guid"], d["why"]) for d in got["left"]], [(middle.id if hasattr(middle, "id") else middle, "island")])
        self.assertIn("loose", faults(doc))
        self.assertEqual(len(got["served"]), 1)

    def test_a_water_heater_where_it_should_not_be(self):
        doc = ready(n=1, m=1)
        doc.active_storey = sorted(doc.storeys(), key=lambda q: q[2])[0][0]
        bim.add_appliance(doc, (0.075, 1.5, 0.0), "gas_water_heater", -90.0)       # (in the bedroom)
        make(doc, heater=10.0)
        self.assertEqual(faults(doc), ["asleep", "weak"])

    def test_a_building_at_an_angle(self):
        doc = house(degrees=30.0)
        got = make(doc)
        self.assertEqual((got["left"], len(got["served"]), faults(doc)), ([], 2, []))
        before = picture(doc)
        make(doc)
        self.assertEqual(picture(doc), before)

    def test_one_over_the_other_a_meter_each(self):
        doc = house(2, 1)
        got = make(doc)
        self.assertEqual((got["dwellings"], len(things(doc, gs.METER)), got["left"], faults(doc)), (2, 2, [], []))
        up = [e for e in pipes(doc).values() if math.dist(e[0][:2], e[1][:2]) < 0.01 and abs(e[0][2] - e[1][2]) > 2.0]
        self.assertEqual(len(up), 1)                                               # (one upright, in the common parts)
        self.assertGreater(up[0][0][1], 7.0)

    def test_saved_and_opened(self):
        make(self.doc)
        path = os.path.join(tempfile.mkdtemp(), "t.ifc")
        self.doc.save(path)
        doc = Document()
        doc.open(path)
        self.assertEqual(picture(doc), picture(self.doc))
        self.assertFalse(make(doc)["settled"])
        self.assertEqual(faults(doc), [])

    def test_on_a_sheet(self):
        doc = self.doc
        make(doc)
        self.assertEqual(sum(len(s["drawings"]) for s in run(doc, SHEETS, what="gas").data["sheets"]), 3)
        self.assertFalse(run(doc, SHEETS, what="gas").data["settled"])
        self.assertEqual(run(doc, "doc.mep.look", network="gas", colour="blue").data["look"]["colours"], {"gas": "#0b63b0"})

    def test_the_automations(self):
        doc = self.doc
        made = automation.run(doc, native.get("gerar_gas"), dict(SAID, gas_pressure=28), automation.context_of(doc))
        self.assertEqual((made.state, len(things(doc, gs.COCK))), ("done", 2))
        self.assertEqual(automation.run(doc, native.get("estado_gas"), {}, automation.context_of(doc)).state, "done")

    def test_an_empty_project(self):
        self.assertEqual(run(Document(), STATE).data["words"], t("mep.data.gs_state_none"))
        self.assertFalse(make(Document())["settled"])
        doc = ready(n=1, m=1)
        got = make(doc)
        self.assertEqual((things(doc), pipes(doc), got["settled"]), ([], {}, False))
        self.assertIn(t("mep.gs.nothing_burns"), got["lines"])


class WithTheWater(unittest.TestCase):

    def test_a_heater_on_both_and_moved(self):
        doc = house()
        for x, kind in ((4.2, "wc"), (5.4, "basin")):
            bim.add_fixture(doc, np.array((x, 0.075, 0.0)), kind, 0.0)
        run(doc, "doc.mep.water.generate", water_side="down", sewer_side="down")
        make(doc)
        self.assertEqual((faults(doc), mep.graph(doc).findings), ([], []))
        self.assertEqual(run(doc, "doc.mep.clashes").data["crossings"], [])
        heater, = of_kind(doc, "gas_water_heater")
        move(doc, [heater], 0.0, -0.4)
        run(doc, UPDATE)
        self.assertEqual((faults(doc), mep.graph(doc).findings), ([], []))         # (the water and the gas went after it)
        before = picture(doc)
        run(doc, UPDATE)
        self.assertEqual(picture(doc), before)


class Words(unittest.TestCase):

    def test_both_languages_say_the_same_things(self):
        from arqbim.core.mep.texts import STRINGS
        import re
        fields = lambda s: sorted(set(re.findall(r"\{(\w+)", s)))      # noqa: E731
        mine = {k: v for k, v in STRINGS.items() if k.startswith(("mep.gs.", "mep.gas", "mep.data.gs"))}
        self.assertGreater(len(mine), 60)
        self.assertEqual([k for k, (pt, en) in mine.items() if fields(pt) != fields(en) or not pt or not en], [])
        for code in mg.FAULTS:
            self.assertIn("mep.gs.fault." + code, STRINGS)


if __name__ == "__main__":
    unittest.main()