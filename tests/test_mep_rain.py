"""0.741 — AutoMEP's rainwater on a project (arqbim/model/mep_rain.py, mep_rain_commands.py, ifc/rain.py): the gutters of the eaves, joined
round the corners, their outlets and the downpipes to the ground, clear of doors and windows, a flat roof's drains; nothing sized with no rain
said; what the architect moved, changed, locked, drew or deleted respected; the Centro MEP, the drawings, the update, the Verifier's sums."""

import math
import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim import i18n  # noqa: E402
from arqbim.core import rainwater  # noqa: E402
from arqbim.core.mep import rain as rn  # noqa: E402
from arqbim.i18n import t  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, clashes, commands, coordination, drawings, mep, rain_calc  # noqa: E402
from arqbim.model import mep_center as mc  # noqa: E402
from arqbim.model import mep_drawings as md  # noqa: E402
from arqbim.model import mep_rain as mr  # noqa: E402
from arqbim.model.document import Document  # noqa: E402

GENERATE, STATE, UPDATE, LOCK, LOCK_PIPES, CLEAR, SHEETS, GUTTER = (
    "doc.mep.rain.generate", "doc.mep.rain.state", "doc.mep.update", "doc.mep.electric.lock", "doc.mep.water.lock", "doc.mep.made.clear", "doc.mep.sheets",
    "doc.mep.rain.gutter")
WALL, ROOF, WINDOW = catalog.BY_KEY["parede_alv_20"], next(s for s in catalog.types() if s.kind == "roof"), catalog.OPENING_BY_KEY["janela_120"]
_SAVED = {}


def run(doc, name, preview=False, **params):
    got = commands.run(doc, name, params, preview=preview)
    if not got.ok:
        raise AssertionError(got.message)
    return got


def make(doc, rain=150, **params):
    return run(doc, GENERATE, **dict({"rain": rain} if rain else {}, **params)).data


def house(outline=((0, 0), (10, 0), (10, 7), (0, 7)), form="hip", storeys=1, over=0.5):
    """A copy of walls of 2,80 m with a window in the middle of each, and a roof over them."""
    key = (outline, form, storeys, over)
    if key not in _SAVED:
        doc, h = Document(), 2.8
        have = sorted(doc.storeys(), key=lambda s: s[2])
        keys = [have[0][0]]
        for k in range(1, storeys):
            keys.append(have[k][0] if k < len(have) else bim.add_storey(doc, "Piso %d" % k, h * k))
        level = {g: z for g, _n, z in doc.storeys()}
        pts = [np.array((*p, 0.0)) for p in outline]
        for key_ in keys:
            doc.active_storey = key_
            up = np.array((0, 0, level[key_]))
            for a, b in zip(pts, pts[1:] + pts[:1]):
                w = bim.add_wall(doc, a + up, b + up, WALL, height=h)
                bim.add_opening(doc, w, WINDOW, bim.wall_frame(doc, w), float(np.linalg.norm(b - a)) / 2, 1)
        if form:
            bim.add_roof(doc, [tuple(p) for p in outline], ROOF, form=form, slope=0.0 if form == "flat" else 25.0, overhang=over, eave=level[keys[-1]] + h, storey=keys[-1])
        _SAVED[key] = os.path.join(tempfile.mkdtemp(), "a.ifc")
        doc.save(_SAVED[key])
    doc = Document()
    doc.open(_SAVED[key])
    return doc


def things(doc, kind=None, mine=True):
    return [o.id for o, _e, k in mr.mm.elements(doc, mr.SYSTEM) if (kind is None or k == kind) and (not mine or mr.mm.stamp_of(doc.ifc, o.id, mr.SYSTEM))]


def pipes(doc):
    nodes = mep.graph(doc).nodes
    return {g: tuple(p.at for p in nodes[g].ports) for net, _s in mr.networks(doc) for g in net.members if nodes[g].kind == "segment"}


def picture(doc):
    """All the rainwater there is, wherever it is: the same twice when nothing moved."""
    out = [(k, *(round(v, 3) + 0.0 for v in mr.place(doc, o, e))) for o, e, k in mr.mm.elements(doc, mr.SYSTEM)]
    return sorted(out, key=str) + sorted(tuple(sorted(tuple(round(v, 3) + 0.0 for v in p) for p in ends)) for ends in pipes(doc).values())


def faults(doc):
    return [f[0] for f in mr.report(doc).faults]


def roof_of(doc):
    return next(o.id for o in doc.objects.values() if o.ifc_class == "IfcRoof")


def move(doc, ids, dx=0.0, dy=0.0, dz=0.0):
    m = np.eye(4)
    m[:3, 3] = dx, dy, dz
    bim.transform_objects(doc, ids, m, "Mover")


class Hip(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.doc = house(storeys=2)
        cls.first = make(cls.doc)

    def test_a_gutter_to_each_eave_and_pipes_at_the_corners(self):
        doc = self.doc
        self.assertEqual([len(things(doc, k)) for k in mr.KINDS], [4, 2, 0, 0, 0, 0])
        self.assertEqual((self.first["count"]["pipes"], self.first["settled"], self.first["sized"], self.first["state"]), (2, True, True, "conceptual"))
        r = mr.report(doc)
        self.assertEqual((len(r.gutters), len(r.downs), r.faults, r.state), (4, 2, [], "pending"))
        self.assertAlmostEqual(sum(s.area for s in r.downs), 11.0 * 8.0, delta=0.3)              # (the roof with its eaves, in plan)
        for d in self.first["downpipes"]:
            self.assertTrue(d["by_corner"], d)
            self.assertAlmostEqual(d["at"][2], 0.0, places=3)                                   # (down to the ground)
        self.assertEqual(doc.ifc.validate(express_rules=True), [])

    def test_the_flow_by_hand(self):
        for s in mr.report(self.doc).downs:
            self.assertAlmostEqual(s.flow, 150.0 * s.area / 3600.0, places=6)
            self.assertLessEqual(s.flow, s.carries)
            self.assertAlmostEqual(s.carries, rn.pipe_carries(0.075, 0.07), places=9)
        for g in rain_calc.gutters(self.doc):
            self.assertLessEqual(g["side"], g["capacity"])
            self.assertAlmostEqual(g["capacity"], 0.9 * 3.48e-5 * 10500 ** 1.25, places=6)

    def test_the_pipes_joined_from_the_outlet_to_the_ground(self):
        doc = self.doc
        nets = mr.networks(doc)
        self.assertEqual((len(nets), {state for _n, state in nets}), (2, {"free"}))
        self.assertFalse([f.code for f in mep.graph(doc).findings])
        self.assertEqual(mep.graph(doc).unread, [])
        for net, _state in nets:
            ways, end = mr._ways(mep.graph(doc).nodes, net)
            self.assertEqual((len(ways), len(net.free)), (1, 1))
            self.assertAlmostEqual(mep.graph(doc).nodes[end[0]].ports[end[1]].at[2], 0.0, places=3)

    def test_no_bend_of_90_and_nothing_goes_up(self):
        for a, b in pipes(self.doc).values():
            flat = math.dist(a[:2], b[:2])
            if flat > 0.01:
                self.assertAlmostEqual(abs(a[2] - b[2]) / flat, 1.0, places=2)                  # (45°)
            else:
                self.assertGreater(abs(a[2] - b[2]), 0.02)

    def test_clear_of_the_windows_against_the_wall(self):
        doc = self.doc
        for a, b in pipes(doc).values():
            if math.dist(a[:2], b[:2]) > 0.01 or abs(a[2] - b[2]) < 1.0:
                continue
            x, y = a[:2]
            off = min(abs(x + 0.1), abs(x - 10.1), abs(y + 0.1), abs(y - 7.1))
            self.assertAlmostEqual(off, rn.OFF_WALL + 0.0375, places=3)
            for o in doc.objects.values():
                if o.ifc_class == "IfcWindow":
                    lo, hi = o.mesh.bounds()
                    self.assertFalse(lo[0] - 0.1 < x < hi[0] + 0.1 and lo[1] - 0.1 < y < hi[1] + 0.1)

    def test_run_again_nothing_changes(self):
        doc = house(storeys=2)
        make(doc)
        before, steps = picture(doc), len(doc._undo)
        got = run(doc, GENERATE).data
        self.assertEqual((picture(doc), got["settled"], len(doc._undo)), (before, False, steps))
        self.assertFalse(run(doc, GENERATE, preview=True).data["would_change"])
        run(doc, UPDATE)
        self.assertEqual((picture(doc), len(doc._undo)), (before, steps))

    def test_saved_and_opened(self):
        path = os.path.join(tempfile.mkdtemp(), "b.ifc")
        self.doc.save(path)
        doc = Document()
        doc.open(path)
        self.assertEqual(picture(doc), picture(self.doc))
        self.assertEqual((run(doc, GENERATE).data["settled"], faults(doc)), (False, []))

    def test_what_is_told(self):
        lines = "\n".join(self.first["lines"] + run(self.doc, STATE).data["lines"])
        from arqbim.model import mep_rain_commands as words
        for code in words.NOT_CHECKED:
            if code != "falls":
                self.assertIn(t("mep.rw.pending." + code), lines)
        self.assertIn(t("mep.rw.concept"), lines)
        self.assertIn(t("mep.rw.formula.mouth"), lines)
        self.assertNotIn("{", lines)
        self.assertNotIn("mep.", lines)

    def test_in_the_centre(self):
        doc = self.doc
        center = mc.read(doc)
        self.assertTrue(set(things(doc)) | set(pipes(doc)) <= set(center.pieces))
        self.assertEqual({center.pieces[g].state for g in things(doc)}, {mc.JOINED})
        by = {r.key: r for r in mc._sections(doc, center)}
        self.assertEqual(len(by["rain"].rows), 2)
        self.assertNotIn("clashes", by)                                                         # (the pipe goes out of its own gutter)
        self.assertFalse([c for c in clashes.find(doc) if doc.ifc.kind_of(c.a) == "gutter" or doc.ifc.kind_of(c.b) == "gutter"])
        pending = " ".join(r.title for r in by["pending"].rows).lower()
        self.assertIn(t("mep.rw.pending.where").lower()[:30], pending)
        self.assertNotIn(t("mep.ce.rain.miss").lower(), pending)

    def test_on_paper(self):
        doc = self.doc
        views = [v for v in md.views(doc) if v[1].startswith("rain")]
        self.assertEqual(sorted(v[0] for v in views), sorted((md.PLAN, md.PLAN, md.SCHEME, md.ISO)))
        for kind, ref in views:
            drawing = drawings.of_view(doc, kind, ref, "x")
            self.assertTrue((drawing.net.lines or drawing.net.marks) and drawing.bounds() is not None)
        read = md.read(doc)
        named = [c for c in read.columns if c.name]
        self.assertEqual((len(named), len(read.dry)), (2, 0))                                   # (the piece under the outlet is no downpipe)
        self.assertTrue(all(c.z1 - c.z0 > 4 for c in named))

    def test_the_coordination_has_nothing_to_say(self):
        self.assertEqual([p.code for p in coordination._state_of("rain")(self.doc)], ["pending"])            # (0.742: nobody said where the water goes)


class Others(unittest.TestCase):

    def test_with_no_rain_said_nothing_is_sized(self):
        doc = house()
        got = make(doc, rain=None)
        self.assertEqual((got["sized"], got["rain"], got["count"]["gutter"]), (False, None, 4))
        self.assertIn(t("mep.rw.no_rain"), got["lines"])
        self.assertNotIn(t("mep.rw.formula.pipe"), got["lines"])
        r = mr.report(doc)
        self.assertEqual((r.state, {s.flow for s in r.downs}, run(doc, STATE).data["missing"]), ("to_size", {None}, ["rain", "rain_to", "rain_side"]))
        self.assertEqual([p.code for p in coordination._state_of("rain")(doc) ], ["pending"])
        make(doc, rain=150)
        self.assertEqual((mep.settings(doc)["rain"], mr.report(doc).state), (150.0, "pending"))
        with self.assertRaises(AssertionError):
            make(doc, rain=3)

    def test_more_rain_more_or_thicker_pipes(self):
        got = {}
        for rain in (60, 150, 400):
            doc = house(((0, 0), (16, 0), (16, 10), (0, 10)))
            make(doc, rain=rain)
            r = mr.report(doc)
            self.assertEqual((r.state, [f for f in r.faults if f[0] in ("over_pipe", "small_gutter")]), ("pending", []), rain)
            got[rain] = (len(r.downs), max(s.d for s in r.downs), max(doc.ifc.gutter_size(g)[0] for g in things(doc, "gutter")))
        self.assertGreater(got[400], got[60])

    def test_an_L_with_its_inner_corner(self):
        doc = house(((0, 0), (12, 0), (12, 6), (6, 6), (6, 12), (0, 12)))
        make(doc)
        r = mr.report(doc)
        self.assertEqual((len(things(doc, "gutter")), r.faults), (6, []))
        self.assertAlmostEqual(sum(s.area for s in r.downs), 13 * 13 - 6 * 6, delta=0.5)
        self.assertEqual(doc.ifc.validate(express_rules=True), [])

    def test_two_waters_two_runs(self):
        doc = house(form="gable")
        make(doc)
        self.assertEqual([len(things(doc, k)) for k in mr.KINDS], [2, 2, 0, 0, 0, 0])
        self.assertEqual(faults(doc), [])

    def test_no_overhang(self):
        doc = house(form="gable", over=0.0)
        got = make(doc)
        self.assertIn("inside", [n["code"] for n in got["notes"]])

    def test_half_round(self):
        doc = house()
        make(doc, shape="meia_cana")
        self.assertEqual({doc.ifc.gutter_shape(g) for g in things(doc, "gutter")}, {"meia_cana"})
        self.assertEqual((faults(doc), run(doc, GENERATE).data["settled"]), ([], False))
        for g in things(doc, "outlet"):
            host = doc.ifc.rain_params(g)["host"]
            self.assertAlmostEqual(doc.ifc.rain_params(g)["at"][2], doc.get(host).mesh.bounds()[0][2], delta=0.003)

    def test_a_flat_roof(self):
        doc = house(((0, 0), (12, 0), (12, 8), (0, 8)), form="flat", over=0.0)
        got = make(doc)
        self.assertEqual([len(things(doc, k)) for k in mr.KINDS], [0, 0, got["count"]["drain"], 0, 0, 0])
        self.assertGreater(got["count"]["drain"], 0)
        r = mr.report(doc)
        self.assertEqual((r.state, r.faults), ("pending", []))
        self.assertAlmostEqual(sum(s.area for s in r.downs), 96.0, delta=5.0)
        self.assertIn(t("mep.rw.pending.falls"), "\n".join(got["lines"]))
        for a, b in pipes(doc).values():                                                       # (none inside the house)
            for p in (a, b):
                if p[2] < 2.6:
                    self.assertFalse(-0.1 < p[0] < 12.1 and -0.1 < p[1] < 8.1, p)
        self.assertFalse(run(doc, GENERATE).data["settled"])
        self.assertEqual(doc.ifc.validate(express_rules=True), [])

    def test_nothing_to_do(self):
        doc = Document()
        got = make(doc)
        self.assertEqual((got["settled"], got["words"]), (False, t("mep.data.sl_none")))
        self.assertIn(t("mep.rw.nothing"), got["lines"])
        self.assertEqual(run(doc, STATE).data["words"], t("mep.data.rw_state_none"))

    def test_never_joined_to_the_sewers(self):
        doc = house()
        make(doc)
        for net, _s in mr.networks(doc):
            self.assertEqual(set(net.systems), {"rain"})

    def test_in_english(self):
        i18n.set_language("en")
        try:
            doc = house()
            got = make(doc)
            text = "\n".join(got["lines"] + run(doc, STATE).data["lines"])
            self.assertIn("downpipe", text.lower())
            self.assertNotIn("caleira", text.lower())
        finally:
            i18n.set_language("pt")


class ByHand(unittest.TestCase):

    def setUp(self):
        self.doc = house()

    def test_a_preview_makes_nothing_and_one_step_back(self):
        doc, before = self.doc, set(self.doc.objects)
        would = run(doc, GENERATE, preview=True, rain=150).data
        self.assertEqual((set(doc.objects), would["would_change"], mep.settings(doc)["rain"] or 0), (before, True, 0))
        steps = len(doc._undo)
        make(doc)
        self.assertEqual(len(doc._undo), steps + 1)
        doc.undo()
        self.assertEqual((set(doc.objects), mr.mm.kept(doc, mr.SYSTEM)), (before, {}))
        doc.redo()
        self.assertEqual((len(things(doc, "gutter")), faults(doc)), (4, []))

    def test_his_own_gutter_is_gone_on_from(self):
        doc = self.doc
        eaves = bim.roof_eaves(doc, roof_of(doc))
        a, b, out = max(eaves, key=lambda e: float(np.linalg.norm(e[1] - e[0])))
        his = bim.add_gutter(doc, a, b, out, shape="meia_cana")
        before = doc.get(his).mesh.bounds()
        make(doc)
        self.assertEqual((len(things(doc, "gutter")), {doc.ifc.gutter_shape(g) for g in things(doc, "gutter")}), (3, {"meia_cana"}))      # (as his is)
        self.assertEqual((faults(doc), len(rain_calc.chains(rain_calc.lines_of(doc)))), ([], 1))                                       # (joined to his)
        self.assertAlmostEqual(doc.get(his).mesh.bounds()[0][2], before[0][2], places=6)
        run(doc, CLEAR, what="rain")
        self.assertEqual((things(doc), pipes(doc), doc.get(his) is not None), ([], {}, True))

    def test_his_own_downpipe_is_counted(self):
        doc = house(form="gable")
        for a, b, out in bim.roof_eaves(doc, roof_of(doc)):
            bim.add_gutter(doc, a, b, out, downpipes="inicio")
        got = make(doc)
        self.assertEqual((got["count"]["gutter"], got["count"]["outlet"], faults(doc)), (0, 0, []))

    def test_an_outlet_moved_stays_and_gets_its_pipe(self):
        doc = self.doc
        make(doc)
        g = things(doc, "outlet")[0]
        host = doc.ifc.rain_params(g)["host"]
        lo, hi = doc.get(host).mesh.bounds()
        way = np.array((1.0, 0.0)) if hi[0] - lo[0] > hi[1] - lo[1] else np.array((0.0, 1.0))
        at = doc.ifc.rain_params(g)["at"]
        towards = way if float(np.dot((lo[:2] + hi[:2]) / 2 - at[:2], way)) > 0 else -way
        move(doc, [g], *(1.0 * towards))
        moved = tuple(doc.ifc.rain_params(g)["at"])
        run(doc, GENERATE)
        self.assertEqual((doc.get(g) is not None, len(things(doc, "outlet"))), (True, 2))          # (his counts: no third one)
        np.testing.assert_allclose(doc.ifc.rain_params(g)["at"], moved, atol=1e-6)
        self.assertEqual(faults(doc), [])
        self.assertFalse([f.code for f in mep.graph(doc).findings])
        self.assertFalse(run(doc, GENERATE).data["settled"])

    def test_a_deleted_gutter_takes_its_pipes_and_does_not_come_back(self):
        doc = house(form="gable")
        make(doc)
        gone, stays = things(doc, "gutter")
        bim.delete(doc, [gone])
        self.assertEqual((len(things(doc, "outlet")), len(mr.networks(doc))), (1, 1))
        doc.undo()
        self.assertEqual((len(things(doc, "outlet")), len(mr.networks(doc))), (2, 2))
        doc.redo()
        got = run(doc, GENERATE).data
        self.assertEqual(things(doc, "gutter"), [stays])
        self.assertIn("deleted", [n["code"] for n in got["notes"]])
        self.assertEqual(faults(doc), ["bare"])
        for g in things(doc):                                # (all of them deleted: he starts again)
            if doc.get(g) is not None:
                bim.delete(doc, [g])
        run(doc, GENERATE)
        self.assertEqual(len(things(doc, "gutter")), 2)

    def test_locked_stays(self):
        doc = self.doc
        make(doc)
        one = next(iter(pipes(doc)))
        run(doc, LOCK_PIPES, elements=[one])
        run(doc, LOCK, elements=things(doc, "gutter")[:1])
        locked, net = things(doc, "gutter")[0], next(net for net, state in mr.networks(doc) if state == "locked")
        before = {g: doc.get(g).mesh.bounds()[0].copy() for g in (locked, *net.members)}
        got = run(doc, GENERATE, rain=400).data
        self.assertEqual((got["kept_locked"], mr.report(doc).state in ("pending", "problems")), (1, True))
        for g, low in before.items():
            np.testing.assert_allclose(doc.get(g).mesh.bounds()[0], low, atol=1e-6)
        run(doc, CLEAR, what="rain")
        self.assertTrue(all(doc.get(g) is not None for g in before))
        self.assertEqual(len(things(doc, "gutter")), 1)
        run(doc, CLEAR, what="rain", everything=True)
        self.assertEqual((things(doc), pipes(doc)), ([], {}))

    def test_the_section_changed_all_goes_with_it(self):
        doc = self.doc
        make(doc)
        one, steps = things(doc, "gutter")[0], len(doc._undo)
        got = run(doc, GUTTER, element=one, width=20, depth=12.5).data
        self.assertEqual((got["settled"], len(doc._undo)), (True, steps + 1))
        self.assertEqual({tuple(round(v, 4) for v in doc.ifc.gutter_size(g)) for g in things(doc, "gutter", False)}, {(0.2, 0.125)})      # (the run is one)
        self.assertEqual((faults(doc), doc.ifc.validate()), ([], []))
        for g in things(doc, "outlet"):
            self.assertAlmostEqual(doc.ifc.rain_params(g)["at"][2], doc.get(doc.ifc.rain_params(g)["host"]).mesh.bounds()[0][2], delta=0.003)
        self.assertFalse(run(doc, GUTTER, element=one, width=20, depth=12.5).data["settled"])
        doc.undo()
        self.assertEqual({tuple(round(v, 4) for v in doc.ifc.gutter_size(g)) for g in things(doc, "gutter")}, {(0.15, 0.1)})
        bim.set_gutter(doc, one, shape="meia_cana")                                             # (the Properties' other list)
        self.assertEqual((faults(doc), {doc.ifc.gutter_shape(g) for g in things(doc, "gutter", False)}), ([], {"meia_cana"}))
        with self.assertRaises(AssertionError):
            run(doc, GUTTER, element=roof_of(doc))

    def test_the_roof_changed_and_the_update(self):
        doc = self.doc
        make(doc)
        bim.set_roof(doc, roof_of(doc), overhang=0.8)
        got = run(doc, UPDATE).data
        self.assertTrue(got["settled"], got)
        self.assertEqual((faults(doc), len(things(doc, "gutter"))), ([], 4))
        lo = min(doc.get(g).mesh.bounds()[0][0] for g in things(doc, "gutter"))
        self.assertLess(lo, -0.8)
        before = picture(doc)
        run(doc, UPDATE)
        self.assertEqual(picture(doc), before)

    def test_a_window_put_where_a_pipe_goes_down(self):
        doc = self.doc
        make(doc)
        x, y = next(a[:2] for a, b in pipes(doc).values() if math.dist(a[:2], b[:2]) < 0.01 and abs(a[2] - b[2]) > 1)
        walls = [o.id for o in doc.objects.values() if o.ifc_class == "IfcWall"]
        spots = []
        for w in walls:
            m, length = np.asarray(bim.wall_frame(doc, w).matrix if hasattr(bim.wall_frame(doc, w), "matrix") else np.eye(4)), 0
            lo, hi = doc.get(w).mesh.bounds()
            if lo[0] - 0.15 < x < hi[0] + 0.15 and lo[1] - 0.15 < y < hi[1] + 0.15:
                spots.append((w, lo, hi))
        self.assertTrue(spots)
        w, lo, hi = spots[0]
        frame = bim.wall_frame(doc, w)
        near = min((s for s in np.arange(0.8, 9.2, 0.1)), key=lambda s: _far(doc, w, frame, s, (x, y)))
        bim.add_opening(doc, w, WINDOW, frame, float(near), 1)
        run(doc, GENERATE)
        self.assertEqual(faults(doc), [])
        for a, b in pipes(doc).values():
            if math.dist(a[:2], b[:2]) < 0.01 and abs(a[2] - b[2]) > 1:
                for o in doc.objects.values():
                    if o.ifc_class == "IfcWindow":
                        low, high = o.mesh.bounds()
                        self.assertFalse(low[0] - 0.08 < a[0] < high[0] + 0.08 and low[1] - 0.2 < a[1] < high[1] + 0.2, (a, low, high))

    def test_a_drain_of_his_own(self):
        doc = house(((0, 0), (12, 0), (12, 8), (0, 8)), form="flat", over=0.0)
        his = bim.add_drain(doc, roof_of(doc), np.array((1.0, 4.0, 3.0)))
        make(doc)
        self.assertIsNotNone(doc.get(his))
        self.assertEqual((faults(doc), [n for n, _s in mr.networks(doc) if his in {g for g, _p, _m in n.equipment}] != []), ([], True))
        self.assertFalse(run(doc, GENERATE).data["settled"])
        run(doc, CLEAR, what="rain")
        self.assertIsNotNone(doc.get(his))


def _far(doc, wall, frame, s, at):
    """How far a place along a wall is from `at`, by the window put there and taken away."""
    mark = doc.undo_mark()
    try:
        g = bim.add_opening(doc, wall, WINDOW, frame, float(s), 1)
        lo, hi = doc.get(g).mesh.bounds()
        return math.dist((lo[:2] + hi[:2]) / 2, at)
    except Exception:  # noqa: BLE001 (it does not go there)
        return 1e9
    finally:
        doc.rollback_to(mark)


if __name__ == "__main__":
    unittest.main()
