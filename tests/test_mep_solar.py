"""0.735 — AutoMEP's solar energy: the year's sun on a slope (arqbim/core/mep/sky.Year), where the panels go and how many
(core/mep/panels.py), and all of it on a project (model/mep_solar.py, mep_solar_commands.py) — the number by what the building uses and
never by the room on the roof, what is missing said and never made up, no row in the shade of the other, what the architect did kept,
nothing doubled when run again."""

import math
import os
import sys
import tempfile
import unittest
from dataclasses import replace

import numpy as np
from shapely.geometry import Polygon, box

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim.core.automation import native  # noqa: E402
from arqbim.core.mep import panels as pn  # noqa: E402
from arqbim.core.mep import sky  # noqa: E402
from arqbim.core.mesh import PolyMesh  # noqa: E402
from arqbim.i18n import t  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import automation, bim, commands, drawings, mep  # noqa: E402
from arqbim.model import mep_center as mc  # noqa: E402
from arqbim.model import mep_drawings as md  # noqa: E402
from arqbim.model import mep_electric as me  # noqa: E402
from arqbim.model import mep_solar as ms  # noqa: E402
from arqbim.model.document import AddObject, Document, SketchObject  # noqa: E402
from test_mep_electric import _lift, ready  # noqa: E402

GENERATE, STATE, UPDATE, LOCK, CLEAR, SHEETS, SET = ("doc.mep.solar.generate", "doc.mep.solar.state", "doc.mep.update", "doc.mep.electric.lock",
                                                     "doc.mep.made.clear", "doc.mep.sheets", "doc.mep.configure")
LISBON, SUN, USE, WATTS = (38.72, -9.14), 1750.0, 4000.0, 440.0
_SAVED = {}


def run(doc, name, preview=False, **params):
    got = commands.run(doc, name, params, preview=preview)
    if not got.ok:
        raise AssertionError(got.message)
    return got.data


class Year(unittest.TestCase):

    def test_on_the_flat_it_is_what_was_given(self):
        for lat, sun in ((38.72, 1750.0), (14.92, 2100.0), (52.5, 1050.0), (-33.0, 1800.0)):
            self.assertAlmostEqual(sky.Year(lat, sun, 0.0, 180.0).total(), sun, delta=0.02 * sun)

    def test_the_way_it_faces(self):
        south, north, east, west = (sky.Year(38.72, SUN, 30.0, a).total() for a in (180.0, 0.0, 90.0, 270.0))
        self.assertTrue(1.12 * SUN < south < 1.20 * SUN, south)                    # (what the solar atlases give for Lisbon)
        self.assertAlmostEqual(east, west, delta=1.0)
        self.assertTrue(north < 0.80 * SUN < east < SUN, (north, east))
        self.assertGreater(sky.Year(-33.0, SUN, 30.0, 0.0).total(), sky.Year(-33.0, SUN, 30.0, 180.0).total())

    def test_the_best_slope_is_near_the_latitude(self):
        for lat, sun, low, high in ((38.72, 1750.0, 30, 35), (14.92, 2100.0, 10, 15), (-33.0, 1800.0, 25, 35)):
            self.assertTrue(low <= sky.best_tilt(lat, sun, 180.0 if lat > 0 else 0.0, pn.TILTS) <= high, lat)

    def test_the_winter_gives_less(self):
        months = sky.Year(38.72, SUN, 30.0, 180.0).months()
        self.assertAlmostEqual(sum(months), sky.Year(38.72, SUN, 30.0, 180.0).total(), places=6)
        self.assertGreater(min(months[5:8]), 1.3 * max(months[0], months[11]))

    def test_in_the_dark_only_the_sky_is_left(self):
        year = sky.Year(38.72, SUN, 30.0, 180.0)
        dark = year.total(dict.fromkeys(year.beam, 0.0))
        self.assertAlmostEqual(dark, year.total() - sum(year.beam.values()), places=6)
        self.assertTrue(0.25 * year.total() < dark < 0.50 * year.total())

    def test_a_sun_no_place_has(self):
        self.assertTrue(ms.odd_sun(38.72, 2800.0) and ms.odd_sun(38.72, 600.0))
        self.assertFalse(ms.odd_sun(38.72, 1750.0) or ms.odd_sun(14.92, 2200.0) or ms.odd_sun(52.5, 1050.0))


def slope(ring, azimuth=180.0, tilt=30.0, z=6.0, key="a", blocked=()):
    """A roof plane whose lowest corner is at z."""
    ring = Polygon(ring)
    _along, up = pn.frame(azimuth)
    low = min(ring.exterior.coords, key=lambda p: float(np.dot(p[:2], up)))
    return pn.Face(key, ring, (low[0], low[1], z), tilt, azimuth, False, list(blocked))


def level(ring, azimuth=180.0, z=6.0, key="f", blocked=()):
    ring = Polygon(ring)
    return pn.Face(key, ring, (*ring.representative_point().coords[0], z), 0.0, azimuth, True, list(blocked))


def lay(faces, n=None, use=None, sun=SUN, lat=LISBON[0], shade=None, dropped=(), watts=WATTS, size=pn.SIZES[pn.PANEL]):
    return pn.layout(faces, lat, sun, [(pn.PANEL, size, lambda _s, y: pn.panel_energy(watts, y), use, n)], shade, dropped)


def body(spot):
    """A panel's two triangles where it stands."""
    along, up = pn.frame(spot.azimuth)
    a, s = math.radians(spot.tilt), spot.size
    v = np.array((*(up * math.cos(a)), math.sin(a))) * s[1] / 2.0
    u = np.array((*along, 0.0)) * s[0] / 2.0
    p = np.asarray(spot.at)
    c = [p - u - v, p + u - v, p + u + v, p - u + v]
    return np.array([[c[0], c[1], c[2]], [c[0], c[2], c[3]]])


class Rules(unittest.TestCase):

    def test_on_the_roof_off_its_edges_and_off_the_chimney(self):
        chimney = box(4.6, 1.4, 5.2, 2.0)
        face = slope([(0, 0), (10, 0), (10, 4), (0, 4)], blocked=[chimney])
        got = lay([face], n=100)
        self.assertEqual((got.wanted, got.room[pn.PANEL]), ({pn.PANEL: 100}, len(got.spots)))
        self.assertIn(("no_room", {"kind": pn.PANEL, "n": len(got.spots), "of": 100}), got.notes)
        rings = [pn.outline(s) for s in got.spots]
        for s, ring in zip(got.spots, rings):
            self.assertTrue(face.ring.buffer(1e-6 - pn.EDGE[False], join_style=2).contains(ring))
            self.assertGreaterEqual(ring.distance(chimney), pn.CLEAR - 1e-6)
            self.assertAlmostEqual(s.at[2], 6.0 + (s.at[1] + pn.UP * math.sin(math.radians(30))) * math.tan(math.radians(30)) + pn.UP * math.cos(math.radians(30)), places=3)
        for k, a in enumerate(rings):
            self.assertFalse([b for b in rings[k + 1:] if a.intersection(b).area > 1e-6])
        self.assertGreaterEqual(len(got.spots), 8)

    def test_no_row_in_the_shade_of_the_one_before(self):
        face = level([(0, 0), (12, 0), (12, 9), (0, 9)])
        got = lay([face], n=100)
        rows = {}
        for s in got.spots:
            rows.setdefault(round(s.at[1], 3), []).append(s)
        self.assertGreaterEqual(len(rows), 3)
        whole = np.concatenate([body(s) for s in got.spots])
        for hour in pn.HOURS:
            alt, way = (math.radians(v) for v in sky.position(LISBON[0], 12, hour))
            sun = (math.cos(alt) * math.sin(way), math.cos(alt) * math.cos(way), math.sin(alt))
            for s in got.spots:                             # (the middle of its lower edge, a finger over it)
                a = math.radians(s.tilt)
                foot = np.asarray(s.at) + (0.0, -math.cos(a) * s.size[1] / 2.0, -math.sin(a) * s.size[1] / 2.0 + 0.02)
                self.assertTrue(pn.lit([foot], [sun], whole)[0, 0], (hour, s.at))
        self.assertEqual({(s.azimuth, s.size) for s in got.spots}, {(180.0, (1.76, 1.13))})      # (lying down: less wind)

    def test_the_number_is_by_what_is_used(self):
        faces = [slope([(0, 0), (14, 0), (14, 6), (0, 6)])]
        each = pn.panel_energy(WATTS, sky.Year(LISBON[0], SUN, 30.0, 180.0).total())
        for use in (1500.0, 4000.0, 9000.0):
            got = lay(faces, use=use)
            self.assertEqual(len(got.spots), math.ceil(use / each))
        self.assertEqual(lay(faces, use=4000.0, watts=2 * WATTS).wanted[pn.PANEL], math.ceil(4000.0 / each / 2))
        self.assertAlmostEqual(each, 0.440 * 0.75 * sky.Year(LISBON[0], SUN, 30.0, 180.0).total(), places=6)
        got = lay(faces, use=1e6)
        self.assertEqual([c for c, _d in got.notes], ["no_room"])
        self.assertGreater(got.wanted[pn.PANEL], 1400)

    def test_the_best_planes_first(self):
        south, north = slope([(0, 0), (8, 0), (8, 4), (0, 4)], key="s"), slope([(0, 4), (8, 4), (8, 8), (0, 8)], 0.0, key="n")
        got = lay([north, south], n=3)
        self.assertEqual({s.face for s in got.spots}, {1})
        got = lay([north, south], n=20)
        self.assertEqual({s.face for s in got.spots}, {0, 1})
        self.assertEqual([(c, d["roof"]) for c, d in got.notes if c == "poor"], [("poor", "n")])
        small = slope([(20, 0), (21.8, 0), (21.8, 2.6), (20, 2.6)], key="small")
        self.assertEqual({s.face for s in lay([small, slope([(0, 0), (8, 0), (8, 4), (0, 4)], 225.0, key="w")], n=4).spots}, {1})

    def test_nothing_but_a_crumb_is_not_another_roof(self):
        first, other = slope([(0, 0), (5.2, 0), (5.2, 2.5), (0, 2.5)], key="a"), slope([(10, 0), (15, 0), (15, 2.5), (10, 2.5)], key="b")
        room = len(lay([first], n=50).spots)
        each = pn.panel_energy(WATTS, sky.Year(LISBON[0], SUN, 30.0, 180.0).total())
        self.assertEqual({s.face for s in lay([first, other], use=1.02 * room * each).spots}, {0})
        self.assertEqual({s.face for s in lay([first, other], use=1.30 * room * each).spots}, {0, 1})

    def test_what_stands_beside_shades(self):
        face = level([(0, 0), (12, 0), (12, 8), (0, 8)])
        tower = np.array([[[x0, -0.5, 0], [x1, -0.5, 0], [x1, -0.5, 14]] for x0, x1 in ((-3, 15), (15, -3))], float)
        suns = sky.suns(LISBON[0])

        def shade(points):
            return [dict(zip([k for k, _w in suns], map(float, row))) for row in pn.lit(points, [w for _k, w in suns], tower)]
        free, dark = lay([face], n=100), lay([face], n=100, shade=shade)
        self.assertLess(len(dark.spots), len(free.spots))
        self.assertEqual([d["n"] for c, d in dark.notes if c == "shaded"], [len(free.spots) - len(dark.spots)])
        self.assertTrue(all(s.lit >= pn.LIT for s in dark.spots))
        self.assertGreater(min(s.at[1] for s in dark.spots), min(s.at[1] for s in free.spots))

    def test_the_wall_that_shades_is_the_one_on_the_way(self):
        wall = np.array([[[-5, -2, 0], [5, -2, 0], [5, -2, 4]], [[-5, -2, 0], [5, -2, 4], [-5, -2, 4]]], float)
        ways = [(0.0, -1.0, 1.0), (0.0, -1.0, 3.0), (0.0, 1.0, 1.0), (-1.0, 0.0, 1.0)]
        self.assertEqual(pn.lit([(0, 0, 0), (0, 0, 3.5), (0, -2.5, 0)], ways, wall).tolist(),
                         [[False, True, True, True], [True, True, True, True], [True, True, False, True]])

    def test_the_other_half_of_the_world(self):
        self.assertEqual((pn.facing(-33.0, 0.0), pn.facing(38.7, 0.0)), (0.0, 180.0))
        self.assertAlmostEqual(pn.facing(38.7, math.radians(20.0)), 160.0)
        got = lay([level([(0, 0), (10, 0), (10, 8), (0, 8)], 0.0)], n=6, lat=-33.0)
        self.assertEqual({s.azimuth for s in got.spots}, {0.0})

    def test_one_that_stays_keeps_the_others_where_they_are(self):
        steep = slope([(0, 0), (12, 0), (12, 6), (0, 6)], blocked=[box(5.0, 2.0, 5.8, 2.8)])
        for face, n, use in ((steep, 9, None), (steep, 100, None), (steep, None, 3000.0), (level([(0, 0), (12, 0), (12, 9), (0, 9)]), 7, None),
                             (level([(0, 0), (12, 0), (12, 9), (0, 9)]), None, 3000.0)):
            first = lay([face], n=n, use=use).spots
            self.assertGreaterEqual(len(first), 5)
            for k in range(0, len(first), 3):
                kept = replace(first[k], face=-1)
                got = pn.layout([replace(face, stay=[kept])], LISBON[0], SUN, [
                    (pn.PANEL, pn.SIZES[pn.PANEL], lambda _s, y: pn.panel_energy(WATTS, y), None if use is None else use - pn.panel_energy(WATTS, kept.sun),
                     None if n is None else min(n, len(first)) - 1, pn.panel_energy(WATTS, kept.sun))]).spots
                self.assertEqual(sorted(s.at for s in got), sorted(s.at for s in first if s is not first[k]))

    def test_the_rows_go_on_from_one_that_was_moved(self):
        face = slope([(0, 0), (12, 0), (12, 6), (0, 6)])
        first = lay([face], n=100).spots
        for dx, dy, turned in ((0.40, 0.0, False), (0.37, 0.25, False), (0.0, 0.0, True)):
            old = first[len(first) // 2]
            mine = replace(old, face=-1, at=(old.at[0] + dx, old.at[1] + dy, old.at[2] + dy * math.tan(math.radians(30))), size=old.size[::-1] if turned else old.size)
            got = lay([replace(face, stay=[mine])], n=100).spots
            for s in got:
                self.assertGreaterEqual(pn.outline(s).distance(pn.outline(mine)), pn.JOINT - 0.005)
            self.assertGreaterEqual(len(got), len(first) - (3 if not turned else 5))
        other = replace(first[0], face=-1, azimuth=90.0)                           # (turned another way: as anything that stands there)
        for s in lay([replace(face, stay=[other])], n=100).spots:
            self.assertGreaterEqual(pn.outline(s).distance(pn.outline(other)), pn.CLEAR - 1e-6)

    def test_what_was_taken_away_is_not_put_again(self):
        face = slope([(0, 0), (10, 0), (10, 4), (0, 4)])
        first = lay([face], n=5)
        gone = first.spots[2]
        again = lay([face], n=5, dropped=[(pn.PANEL, gone.at[:2])])
        self.assertEqual((len(again.spots), again.left_out), (4, 1))
        self.assertNotIn(gone.at, [s.at for s in again.spots])

    def test_the_collectors_choose_first(self):
        face = slope([(0, 0), (10, 0), (10, 5), (0, 5)])
        got = pn.layout([face], LISBON[0], SUN, [(pn.COLLECTOR, pn.SIZES[pn.COLLECTOR], pn.collector_energy, 1500.0, None),
                                                (pn.PANEL, pn.SIZES[pn.PANEL], lambda _s, y: pn.panel_energy(WATTS, y), None, 6)])
        kinds = [s.kind for s in got.spots]
        self.assertEqual((kinds.count(pn.COLLECTOR), kinds.count(pn.PANEL)), (1, 6))
        rings = [pn.outline(s) for s in got.spots]
        self.assertFalse([1 for k, a in enumerate(rings) for b in rings[k + 1:] if a.intersection(b).area > 1e-6])
        self.assertGreater(pn.collector_energy((1.1, 2.0), 2000.0), 1500.0)

    def test_the_same_every_time(self):
        faces = [slope([(0, 0), (10, 0), (8, 4), (2, 4)], key="a"), level([(20, 0), (30, 0), (30, 8), (20, 8)])]
        self.assertEqual(lay(faces, n=12), lay(faces, n=12))


def flat(n=1, m=1, climate=True, roof=True):
    """A copy of flats with a flat slab over them, in Lisbon, its sun and its use said."""
    key = (n, m, climate, roof)
    if key not in _SAVED:
        doc = ready(n=n, m=m)
        for k in range(n + 1 if roof else n):
            bim.add_slab_outline(doc, [(0, 0), (9 * m, 0), (9 * m, 9), (0, 9)], 3.0 * k, catalog.BY_KEY["laje_15"])
        if climate:
            bim.set_site_location(doc, *LISBON)
            mep.set_settings(doc, {"sun_year": SUN, "power_year": USE}, label="x")
        _SAVED[key] = os.path.join(tempfile.mkdtemp(), "a.ifc")
        doc.save(_SAVED[key])
    doc = Document()
    doc.open(_SAVED[key])
    return doc


def things(doc, kind=None):
    return [o.id for o, _e, k in ms.mm.elements(doc, ms.SYSTEM) if kind is None or k == kind]


def places(doc):
    return sorted((k,) + tuple(round(v, 3) for v in ms.place(doc, o, e)) for o, e, k in ms.mm.elements(doc, ms.SYSTEM))


class OnProject(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.doc = flat(m=2)
        cls.first = run(cls.doc, GENERATE, power=WATTS, battery=5.0)

    def test_the_elements(self):
        ifc = self.doc.ifc
        panels = things(self.doc, pn.PANEL)
        self.assertEqual(len(panels), self.first["count"][pn.PANEL])
        self.assertEqual([len(things(self.doc, k)) for k in (pn.INVERTER, pn.BATTERY, pn.COLLECTOR)], [1, 1, 0])
        self.assertEqual({ifc.by_guid(g).is_a() for g in things(self.doc)}, {"IfcSolarDevice", "IfcTransformer", "IfcElectricFlowStorageDevice"})
        self.assertEqual({ifc.by_guid(g).PredefinedType for g in things(self.doc)}, {"SOLARPANEL", "INVERTER", "BATTERY"})
        self.assertEqual({ifc.solar_params(g)["power"] for g in panels}, {WATTS})
        self.assertEqual(ifc.solar_params(things(self.doc, pn.BATTERY)[0])["capacity"], 5.0)
        systems = {r.RelatingGroup.PredefinedType for g in things(self.doc) for r in ifc.by_guid(g).HasAssignments or () if r.is_a("IfcRelAssignsToGroup")}
        self.assertEqual(systems, {"POWERGENERATION"})
        self.assertEqual(sorted(self.doc.get(g).name for g in panels), sorted("{} {}".format(t("mep.sl.name.pv_panel"), k + 1) for k in range(len(panels))))

    def test_they_are_on_the_roof(self):
        top = 3.0 + 0.0
        for g in things(self.doc, pn.PANEL):
            low, high = self.doc.get(g).mesh.bounds()
            self.assertTrue(low[2] > top - 0.2 and high[2] < top + 1.5, (low, high))
            self.assertTrue(box(0, 0, 18, 9).buffer(-0.7).contains(box(low[0], low[1], high[0], high[1])))

    def test_what_they_give_by_hand(self):
        r = ms.report(self.doc)
        n = len(r.of(pn.PANEL))
        tilt = r.panels[0].p["tilt"]
        by_hand = n * WATTS / 1000.0 * 0.75 * sky.Year(LISBON[0], SUN, tilt, 180.0).total()
        self.assertAlmostEqual(r.energy(pn.PANEL), by_hand, delta=0.02 * by_hand)  # (nothing stands there but themselves)
        self.assertTrue(0.95 * USE <= r.energy(pn.PANEL) < USE + WATTS / 1000.0 * 0.75 * 2100.0, r.energy(pn.PANEL))
        self.assertAlmostEqual(r.energy(pn.PANEL), self.first["energy"][pn.PANEL], delta=0.01 * by_hand)
        self.assertAlmostEqual(r.power, n * WATTS / 1000.0)
        self.assertEqual((r.faults, r.missing), ([], []))

    def test_what_is_told(self):
        lines = "\n".join(self.first["lines"])
        for code in ("pending.strings", "pending.structure", "pending.grid", "pending.fixing", "limits", "concept", "grid.unknown", "inverter"):
            self.assertIn(t("mep.sl." + code), lines)
        self.assertIn(t("mep.sl.battery", kwh="5,0"), lines)
        self.assertEqual(self.first["state"], "conceptual")
        state = run(self.doc, STATE)
        self.assertEqual((state["state"], state["faults"], len(state["others"])), ("pending", [], 2))
        self.assertNotIn(t("mep.sl.pending.tank"), "\n".join(state["lines"]))

    def test_the_inverter_on_a_wall(self):
        g, b = things(self.doc, pn.INVERTER)[0], things(self.doc, pn.BATTERY)[0]
        read = ms.me.read(self.doc, None)
        room = next(r for r in read.rooms if r.polygon.buffer(0.05).contains(box(*(v for c in self.doc.get(g).mesh.bounds() for v in c[:2]))))
        self.assertIn(room.use, ms.WALL_USES)
        low, high = (self.doc.get(g).mesh.bounds()[k][2] for k in (0, 1))
        self.assertGreater(low, self.doc.get(b).mesh.bounds()[1][2])               # (the battery under it)
        self.assertLess(high, 2.1)

    def test_in_the_centre_and_on_paper(self):
        center = mc.read(self.doc)
        section = next(r for r in mc._sections(self.doc, center) if r.key == "solar")
        self.assertEqual(section.n, len(things(self.doc)))
        self.assertTrue(set(things(self.doc)) <= set(center.pieces))
        by = mc.rows(self.doc, center, "discipline")
        self.assertIn(t("mep.ce.discipline.solar"), [r.title for r in by])
        views = [v for v in md.views(self.doc) if v[1].startswith("solar")]
        self.assertEqual(sorted(v[1].partition("|")[2] == md.ROOF for v in views), [False, True])
        d = drawings.of_view(self.doc, md.PLAN, "solar|roof", "x")
        self.assertEqual(len(d.net.marks), len(things(self.doc, pn.PANEL)))
        self.assertTrue(any("PV" in label.lines[0] for label in d.net.labels))
        self.assertTrue(d.net.grey)

    def test_nothing_waits_for_a_network(self):
        self.assertFalse({g for g, _s in mc.read(self.doc).loose} & set(things(self.doc)))


class Changed(unittest.TestCase):

    def setUp(self):
        self.doc = flat()

    def test_a_preview_makes_nothing_and_one_step_back(self):
        doc, before = self.doc, set(self.doc.objects)
        would = run(doc, GENERATE, preview=True, power=WATTS)
        self.assertEqual((set(doc.objects), would["would_change"]), (before, True))
        run(doc, GENERATE, power=WATTS)
        self.assertGreater(len(doc.objects), len(before))
        doc.undo()
        self.assertEqual(set(doc.objects), before)
        self.assertFalse(ms.mm.kept(doc, ms.SYSTEM))

    def test_without_its_data_none_is_put(self):
        doc = flat(climate=False)
        got = run(doc, GENERATE)
        self.assertEqual((things(doc), got["settled"]), ([], False))
        self.assertEqual(set(got["missing"]), {"latitude", "sun", "use", "power"})
        for code in ("latitude", "sun", "use", "power"):
            self.assertIn(t("mep.sl.miss." + code), got["lines"])
        bim.set_site_location(doc, *LISBON)
        got = run(doc, GENERATE, power=WATTS)
        self.assertEqual((things(doc), set(got["missing"])), ([], {"sun", "use"}))
        got = run(doc, GENERATE, panels=4)                                         # (as many as he says: with no energy told)
        self.assertEqual((len(things(doc, pn.PANEL)), got["energy"]), (4, {}))
        self.assertFalse([line for line in got["lines"] if "kWh" in line and line not in (t("mep.sl.miss.sun"), t("mep.sl.miss.odd_sun"))])
        state = run(doc, STATE)
        self.assertEqual((state["power"], state["energy"], set(state["missing"])), (None, {}, {"sun", "use", "power"}))

    def test_a_sun_that_cannot_be(self):
        run(self.doc, SET, sun_year=2800)
        got = run(self.doc, GENERATE, power=WATTS)
        self.assertEqual((things(self.doc), "odd_sun" in got["missing"]), ([], True))
        self.assertIn(t("mep.sl.miss.odd_sun"), got["lines"])
        for wrong in ({"sun_year": 100}, {"power_year": 5}):
            with self.assertRaises(AssertionError):
                run(self.doc, SET, **wrong)
        with self.assertRaises(AssertionError):
            run(self.doc, GENERATE, power=5)

    def test_the_settings_are_kept_and_cleared(self):
        doc = self.doc
        got = run(doc, SET, grid="yes")
        self.assertTrue(any(t("mep.grid.yes") in line for line in got["lines"]))
        self.assertIn(t("mep.sl.grid.yes"), run(doc, GENERATE, power=WATTS)["lines"])
        run(doc, SET, power_year=-1, sun_year=-1)
        found = mep.settings(doc)
        self.assertEqual((found["power_year"] or 0, found["sun_year"] or 0, found["grid"]), (0, 0, "yes"))

    def test_run_again_nothing_moves(self):
        doc = self.doc
        run(doc, GENERATE, power=WATTS)
        before = places(doc)
        self.assertFalse(run(doc, GENERATE, power=WATTS)["settled"])
        run(doc, UPDATE)
        self.assertEqual(places(doc), before)

    def test_more_is_used_more_are_put(self):
        doc = self.doc
        run(doc, GENERATE, power=WATTS)
        before = len(things(doc, pn.PANEL))
        run(doc, SET, power_year=1.5 * USE)
        got = run(doc, UPDATE)
        self.assertTrue(got["settled"], got)
        each = ms.report(doc).energy(pn.PANEL) / len(things(doc, pn.PANEL))
        self.assertEqual((before, len(things(doc, pn.PANEL))), (math.ceil(USE / each), math.ceil(1.5 * USE / each)))
        self.assertEqual(len(things(doc, pn.INVERTER)), 1)

    def test_what_was_said_is_not_asked_again(self):
        doc = self.doc
        run(doc, GENERATE, power=WATTS, battery=5.0, width=1.0, length=2.0)
        before = places(doc)
        self.assertFalse(run(doc, GENERATE)["settled"])                            # (0: as the last time)
        self.assertEqual(places(doc), before)
        run(doc, GENERATE, battery=-1)
        self.assertEqual((things(doc, pn.BATTERY), len(things(doc, pn.INVERTER))), ([], 1))
        with self.assertRaises(AssertionError):
            run(doc, GENERATE, width=0.1)

    def test_with_the_data_gone_none_is_taken_away(self):
        doc = self.doc
        run(doc, GENERATE, power=WATTS)
        before = places(doc)
        run(doc, SET, sun_year=-1)
        run(doc, UPDATE)
        got = run(doc, GENERATE)
        self.assertEqual((places(doc), got["held"], got["kept_by_hand"]), (before, len(things(doc, pn.PANEL)), 0))
        self.assertIn(t("mep.sl.held", n=got["held"]), got["lines"])
        run(doc, SET, sun_year=SUN)
        run(doc, GENERATE)
        self.assertEqual(places(doc), before)
        self.assertEqual(run(doc, GENERATE)["kept_by_hand"], 0)

    def test_moved_locked_and_deleted(self):
        doc = self.doc
        run(doc, GENERATE, power=WATTS)
        moved, locked, gone = things(doc, pn.PANEL)[:3]
        n = len(things(doc, pn.PANEL))
        _lift(doc, moved, 0.02)
        self.assertEqual(run(doc, LOCK, elements=[locked], locked=True)["locked"], 1)
        bim.delete(doc, [gone, things(doc, pn.INVERTER)[0]])
        got = run(doc, GENERATE, power=WATTS)
        self.assertIsNotNone(doc.get(moved))
        self.assertIsNotNone(doc.get(locked))
        self.assertEqual((things(doc, pn.INVERTER), got["kept_locked"], got["kept_by_hand"]), ([], 1, 1))
        self.assertLessEqual(len(things(doc, pn.PANEL)), n)
        self.assertEqual([f["code"] for f in run(doc, STATE)["faults"]], ["no_inverter"])
        rings = [pn.outline(pn.Spot(pn.PANEL, 0, tuple(p["at"]), p["turn"], p["tilt"], p["azimuth"], tuple(p["size"])))
                 for p in (doc.ifc.solar_params(g) for g in things(doc, pn.PANEL))]
        self.assertFalse([1 for k, a in enumerate(rings) for b in rings[k + 1:] if a.intersection(b).area > 1e-4])

    def test_one_locked_the_others_stay_where_they_are(self):
        doc = self.doc
        run(doc, GENERATE, power=WATTS)
        before = places(doc)
        for g in sorted(things(doc, pn.PANEL), key=lambda g: doc.get(g).name)[::4]:
            run(doc, LOCK, elements=[g], locked=True)
            run(doc, GENERATE, power=WATTS)
            self.assertEqual(places(doc), before)
        bim.delete(doc, [next(g for g in sorted(things(doc, pn.PANEL)) if not me.is_locked(doc.ifc, g))])
        left = places(doc)
        run(doc, GENERATE, power=WATTS)
        self.assertEqual(places(doc), left)                 # (nor does one deleted move the others)

    def test_the_architect_s_own_count(self):
        doc = self.doc
        mine = bim_panel(doc, (4.5, 4.5, 3.35))
        run(doc, GENERATE, panels=5, power=WATTS)
        self.assertEqual((len(things(doc, pn.PANEL)), mine in things(doc, pn.PANEL)), (5, True))
        run(doc, CLEAR, what="solar")
        self.assertEqual(things(doc), [mine])
        self.assertFalse(run(doc, CLEAR, what="solar")["settled"])

    def test_what_stands_on_the_roof(self):
        doc = self.doc
        run(doc, GENERATE, panels=60, power=WATTS)
        free = len(things(doc, pn.PANEL))
        run(doc, CLEAR, what="solar")
        rail = bim.add_railing(doc, [(0.1, 0.1, 3.0), (8.9, 0.1, 3.0), (8.9, 8.9, 3.0), (0.1, 8.9, 3.0)], closed=True)
        self.assertIsNotNone(rail)
        run(doc, GENERATE, panels=60, power=WATTS)
        self.assertGreater(len(things(doc, pn.PANEL)), 0.6 * free)                 # (a railing all round is no lid)
        run(doc, CLEAR, what="solar")
        column = bim.add_column(doc, np.array((4.5, 4.5, 3.0)), catalog.BY_KEY["pilar_30"], height=1.2)
        run(doc, GENERATE, panels=60, power=WATTS)
        low, high = doc.get(column).mesh.bounds()
        there = box(low[0], low[1], high[0], high[1])
        for g in things(doc, pn.PANEL):
            a, b = doc.get(g).mesh.bounds()
            self.assertGreaterEqual(box(a[0], a[1], b[0], b[1]).distance(there), pn.CLEAR - 0.02)

    def test_a_terrace_is_left_for_people(self):
        run(self.doc, SET, terrace="yes")
        got = run(self.doc, GENERATE, power=WATTS)
        self.assertEqual((things(self.doc), "roof" in got["missing"]), ([], True))
        self.assertIn(t("mep.sl.note.terrace"), got["lines"])

    def test_a_pitched_roof(self):
        doc = flat(roof=False)
        roof = bim.add_roof(doc, [(0, 0), (9, 0), (9, 9), (0, 9)], catalog.BY_KEY["laje_15"], "hip", 30.0, 0.5, 3.0)
        run(doc, GENERATE, power=WATTS, panels=6)
        panels = ms.report(doc).of(pn.PANEL)
        self.assertEqual((len(panels), {x.roof for x in panels}), (6, {roof}))
        self.assertEqual({round(x.p["tilt"]) for x in panels}, {30})
        self.assertEqual({round(x.p["azimuth"]) for x in panels}, {180})
        for x in panels:                                    # (off the plane by the rails' height, square to it)
            low, high = doc.get(x.guid).mesh.bounds()
            self.assertAlmostEqual(high[2] - low[2], x.p["size"][1] * math.sin(math.radians(30)), delta=0.10)
        self.assertEqual(run(doc, STATE)["faults"], [])
        before = places(doc)
        run(doc, LOCK, elements=[sorted(panels, key=lambda x: tuple(x.p["at"]))[2].guid], locked=True)
        run(doc, GENERATE, power=WATTS, panels=6)
        self.assertEqual(places(doc), before)
        bim.delete(doc, [roof])
        self.assertEqual({f["code"] for f in run(doc, STATE)["faults"]}, {"loose"})

    def test_a_neighbour_drawn_beside_it_shades(self):
        doc = self.doc
        run(doc, GENERATE, power=WATTS, panels=8)
        fine = ms.report(doc).energy(pn.PANEL)
        place = np.eye(4)
        place[:3, 3] = (-6.0, -5.0, 0.0)
        block = PolyMesh([(x, y, z) for z in (0.0, 14.0) for x, y in ((0, 0), (21, 0), (21, 4), (0, 4))],
                         [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])
        doc.execute(AddObject(SketchObject("Vizinho", place, block)))
        r = ms.report(doc)
        self.assertLess(r.energy(pn.PANEL), 0.8 * fine)
        self.assertTrue({c for c, _g in r.faults} >= {"shaded"})
        got = run(doc, GENERATE, power=WATTS, panels=8)
        self.assertIn("shaded", [n["code"] for n in got["notes"]])

    def test_the_collectors_and_the_hot_water(self):
        doc = self.doc
        got = run(doc, GENERATE, what="collectors")
        self.assertEqual((things(doc), got["missing"]), ([], ["water"]))
        run(doc, GENERATE, what="collectors", collectors=2)
        self.assertEqual((len(things(doc, pn.COLLECTOR)), things(doc, pn.INVERTER)), (2, []))
        state = run(doc, STATE)
        self.assertEqual((state["faults"], state["missing"]), ([], ["water"]))
        self.assertIn("  " + t("mep.sl.pending.tank"), state["lines"])
        self.assertNotIn("  " + t("mep.sl.pending.strings"), state["lines"])
        keep, ms.water_energy = ms.water_energy, lambda _doc: 2400.0               # (what the water heaters of the project ask for)
        try:
            got = run(doc, GENERATE, what="collectors")
            each = pn.collector_energy(pn.SIZES[pn.COLLECTOR], sky.Year(LISBON[0], SUN, ms.report(doc).panels[0].p["tilt"], 180.0).total())
            self.assertEqual(len(things(doc, pn.COLLECTOR)), math.ceil(0.70 * 2400.0 / each))
            self.assertEqual(got["missing"], [])
        finally:
            ms.water_energy = keep

    def test_saved_and_opened(self):
        run(self.doc, GENERATE, power=WATTS, battery=5.0)
        path = os.path.join(tempfile.mkdtemp(), "t.ifc")
        self.doc.save(path)
        doc = Document()
        doc.open(path)
        self.assertEqual(places(doc), places(self.doc))
        self.assertFalse(run(doc, GENERATE, power=WATTS, battery=5.0)["settled"])

    def test_on_a_sheet(self):
        doc = self.doc
        run(doc, GENERATE, power=WATTS)
        self.assertEqual([len(s["drawings"]) for s in run(doc, SHEETS, what="solar")["sheets"]], [2])
        self.assertFalse(run(doc, SHEETS, what="solar")["settled"])
        run(doc, CLEAR, what="solar")
        self.assertEqual(len(run(doc, SHEETS, what="solar")["gone"]), 2)
        self.assertEqual(run(doc, "doc.mep.look", network="solar", colour="blue")["look"]["colours"], {"solar": "#0b63b0"})

    def test_the_automations(self):
        doc = self.doc
        made = automation.run(doc, native.get("gerar_solar"), {"power": 440, "panels": 3}, automation.context_of(doc))
        self.assertEqual((made.state, len(things(doc, pn.PANEL))), ("done", 3))
        self.assertEqual(automation.run(doc, native.get("estado_solar"), {}, automation.context_of(doc)).state, "done")

    def test_an_empty_project(self):
        self.assertEqual(run(Document(), STATE)["words"], t("mep.data.sl_state_none"))
        self.assertFalse(run(Document(), GENERATE, panels=3)["settled"])


def bim_panel(doc, at):
    """A panel the architect put himself."""
    from arqbim.model.document import IfcCommand
    made = []
    doc.execute(IfcCommand("painel", lambda ifc: made.append(ifc.add_solar(pn.PANEL, at, 0.0, "O meu", 20.0, (1.76, 1.13), True, None, "pt", WATTS, 0.0)), plan=False))
    return made[0].GlobalId


if __name__ == "__main__":
    unittest.main()
