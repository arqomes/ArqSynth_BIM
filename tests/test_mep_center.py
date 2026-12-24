"""0.726 — AutoMEP's «Centro MEP» (arqbim/model/mep_center.py, ui/mep_center.py, render/viewport's set_faded and
set_service_marks): everything read once and nothing changed, the list by any of its groupings, each result painted only
when it was worked out — and then with the calculation's own numbers —, and the panel that chooses, isolates, hides and sees
through, and leaves the view as it was."""

import math
import os
import sys
import tempfile
import types
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", tempfile.mkdtemp(prefix="arqsynth_mep_center_"))

import pygfx as gfx  # noqa: E402
from PySide6 import QtCore, QtWidgets  # noqa: E402
from test_mep_electric import ready  # noqa: E402
from test_mep_water import SIDES, house, run  # noqa: E402

from arqbim import i18n  # noqa: E402
from arqbim.core import water_supply as ws  # noqa: E402
from arqbim.core.mep import graph as gr  # noqa: E402
from arqbim.core.mep import states as st  # noqa: E402
from arqbim.core.mep import texts  # noqa: E402
from arqbim.i18n import t  # noqa: E402
from arqbim.model import bim, drain_calc, water_calc  # noqa: E402
from arqbim.model import mep_center as mc  # noqa: E402
from arqbim.model.document import Document  # noqa: E402
from arqbim.render import viewport as vw  # noqa: E402
from arqbim.ui import mep_center as panel_module  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def flat(rows):
    for r in rows:
        yield r
        yield from flat(r.rows)


class Water(unittest.TestCase):
    """A house of two storeys with its water and drains made by the program, not sized."""

    @classmethod
    def setUpClass(cls):
        i18n.set_language("pt")
        cls.doc = house()
        run(cls.doc, "doc.mep.water.generate", dict(SIDES))
        cls.mark = cls.doc.undo_mark()

    def setUp(self):
        i18n.set_language("pt")

    def tearDown(self):
        i18n.set_language("pt")
        while self.doc.undo_mark() != self.mark and self.doc.can_undo():
            self.doc.undo()

    def test_reading_changes_nothing_and_has_every_element_once(self):
        doc = self.doc
        revision = doc.revision
        center = mc.read(doc)
        self.assertEqual((doc.revision, doc.undo_mark()), (revision, self.mark))
        pipes = [o for o in doc.objects.values() if o.is_bim and o.ifc_class in ("IfcPipeSegment", "IfcPipeFitting")]
        self.assertTrue(pipes)
        self.assertTrue({o.id for o in pipes} <= set(center.pieces))
        long = sum(math.dist(*doc.ifc.segment_params(o.id)[:2]) for o in pipes if o.ifc_class == "IfcPipeSegment")
        self.assertAlmostEqual(center.length, long, delta=0.05)
        for by in ("storey", "room", "material", "state"):
            rows = mc.rows(doc, center, by)
            listed = [g for r in rows for g in r.ids]
            self.assertEqual((len(listed), set(listed)), (len(set(listed)), set(center.pieces)), by)
            self.assertAlmostEqual(sum(r.length or 0.0 for r in rows), center.length, places=6)
            for r in rows:
                self.assertEqual(sorted(g for k in r.rows for g in k.ids), sorted(r.ids))

    def test_the_groupings_say_what_the_elements_are(self):
        center = mc.read(self.doc)
        sizes = {r.title: r for r in mc.rows(self.doc, center, "size")}
        for title, row in sizes.items():
            for g in row.ids:
                self.assertAlmostEqual(1000.0 * self.doc.ifc._size(self.doc.ifc.by_guid(g))[0], float(title[1:]), delta=0.6)
        self.assertEqual([r.title for r in mc.rows(self.doc, center, "storey")], [name for _g, name, _z in self.doc.storeys()
                                                                                  if any(p.storey == _g for p in
                                                                                         center.pieces.values())])
        systems = {r.title for r in mc.rows(self.doc, center, "system")}
        self.assertTrue({mc._system(s) for s in ("cold", "hot", "sewage", "waste")} <= systems, systems)
        disciplines = [r.title for r in mc.rows(self.doc, center, "discipline")]
        self.assertEqual(disciplines[:2], [t("mep.ce.discipline.water"), t("mep.ce.discipline.drains")])

    def test_what_waits_to_be_joined_is_told_until_it_is(self):
        bare = mc.read(house())
        self.assertEqual(len(bare.loose), 8)                               # (six fixtures, a sink, a heater)
        self.assertTrue(all(bare.pieces[g].state == mc.LOOSE for g, _s in bare.loose))
        self.assertEqual(bare.nets, [])
        center = mc.read(self.doc)
        waits = {self.doc.get(g).name: systems for g, systems in center.loose}
        self.assertTrue(all(systems == ("power",) for systems in waits.values()), waits)      # (the heater, no circuit yet)
        for r in flat(mc.rows(self.doc, center)):
            for g in r.ids:
                self.assertIsNotNone(self.doc.get(g))

    def test_an_unsized_network_is_never_told_as_sized(self):
        center = mc.read(self.doc)
        self.assertTrue(all(net is None or net.calc != st.SIZED for net, _g in center.nets))
        titles = [r.title for r in flat(mc.rows(self.doc, center))]
        self.assertIn(t("mep.ce.approval"), titles)                        # (and nothing approved by the program)
        self.assertIn(t("mep.ce.no_cost"), titles)
        self.assertTrue(any(x.startswith(t("mep.ce.miss", what="")[:20]) for x in titles))

    def test_the_water_goes_from_the_entry_and_the_drains_to_the_discharge(self):
        doc, center = self.doc, mc.read(self.doc)
        runs, left = mc._runs(doc, center)
        self.assertEqual(left, 0)
        segments = {g for g, n in center.read.nodes.items() if n.kind == "segment"}
        self.assertEqual(set(runs), segments)
        nodes = center.read.nodes
        for net in drain_calc.networks(doc):
            for g, r in net["pipes"].items():
                a, b = runs[g]
                if not r["tail"]:                                          # (an air pipe over the last branch falls to it too)
                    self.assertLessEqual(b[2], a[2] + 1e-6)
        for net in water_calc.networks(doc):
            entry = net["entry"][0]
            got = {entry}
            for g, near in gr.ways(nodes, (entry, mc._start(doc, net, nodes[entry]))):
                self.assertTrue(g == entry or {p.to[0] for p in nodes[g].ports if p.to} & got or
                                any(nodes[k].kind != "segment" for k in {p.to[0] for p in nodes[g].ports if p.to}))
                got.add(g)

    def test_the_flows_are_the_calculations(self):
        doc = self.doc
        pic = mc.picture(doc, mc.read(doc), "flows")
        said = {m[1]: m[3] for m in pic.labels}
        self.assertTrue(said)
        numbers = {g: r["qc"] for net in water_calc.networks(doc) for g, r in net["pipes"].items()}
        numbers.update((g, r["qc"] / 60.0) for net in drain_calc.networks(doc) for g, r in net["pipes"].items())
        for g, words in said.items():
            self.assertEqual(words, "{:.2f} l/s".format(numbers[g]).replace(".", ","))
        self.assertTrue(set(pic.colours.values()) <= set(mc.RAMP))

    def test_no_pressure_is_painted_until_it_can_be_worked_out(self):
        doc = self.doc
        pic = mc.picture(doc, mc.read(doc), "pressure")
        self.assertTrue(pic.empty)
        self.assertEqual(pic.said, [t("mep.ce.said.no_pressure")])
        run(doc, "doc.mep.configure", {"pressure": 300})
        pic = mc.picture(doc, mc.read(doc), "pressure")
        self.assertTrue(pic.empty)
        self.assertIn(t("mep.ce.said.to_size"), pic.said)                  # (known at the entry, the networks not sized)
        run(doc, "doc.mep.size")
        pic = mc.picture(doc, mc.read(doc), "pressure")
        worst = {}
        for r in water_calc.pressures(doc, 300.0):
            worst[r["guid"]] = min(r["pressure"], worst.get(r["guid"], 1e9))
        self.assertEqual({m[1]: m[3] for m in pic.labels}, {g: "{:.0f} kPa".format(p) for g, p in worst.items()})
        for g, p in worst.items():
            self.assertEqual(pic.colours[g], mc.BAD if p < ws.P_MIN else mc.WARN if p > ws.P_MAX else mc.GOOD)

    def test_the_slopes_are_the_drains_alone(self):
        doc, center = self.doc, mc.read(self.doc)
        pic = mc.picture(doc, center, "slope")
        self.assertFalse(pic.empty)
        for g in pic.colours:
            self.assertIn(center.read.nodes[g].system, ("sewage", "waste"))
            self.assertEqual(pic.colours[g], mc.GOOD)                      # (generated at the program's own slope)

    def test_numbers_do_not_cover_each_other(self):
        center = mc.read(self.doc)
        for kind in ("flows", "slope"):
            labels = mc.picture(self.doc, center, kind).labels
            for i, (storey, _g, at, words, _c, side) in enumerate(labels):
                for other, _h, there, more, _d, beside in labels[:i]:
                    if storey == other and side == beside:
                        self.assertFalse(abs(at[0] - there[0]) < 0.10 * (len(words) + len(more)) / 2.0
                                         and abs(at[1] - there[1]) < 0.24, (words, more))

    def test_clashes_have_their_places(self):
        doc = self.doc
        pic = mc.picture(doc, mc.read(doc), "clashes")
        self.assertIn(t("mep.ce.no_walls"), pic.said)                      # (never told as if the walls had been looked at)
        self.assertEqual(len(pic.points), len(mc.read(doc).clashes))
        for _storey, g, at, colour in pic.points:
            self.assertEqual((len(at), colour in mc.LEVEL_COLOURS.values()), (3, True))
            self.assertIsNotNone(doc.get(g))


class Power(unittest.TestCase):
    """Two flats, their circuits made by the program."""

    @classmethod
    def setUpClass(cls):
        i18n.set_language("pt")
        cls.doc = ready()
        run(cls.doc, "doc.mep.electric.generate")
        cls.mark = cls.doc.undo_mark()

    def tearDown(self):
        while self.doc.undo_mark() != self.mark and self.doc.can_undo():
            self.doc.undo()

    def test_every_circuit_with_its_points(self):
        doc, center = self.doc, mc.read(self.doc)
        rows = {r.key: r for r in flat(mc.rows(doc, center))}
        for guid in (c[0] for c in doc.ifc.circuits()):
            row = rows["circuit|" + guid]
            self.assertTrue(set(doc.ifc.circuit_points(guid)) <= set(row.ids))
            self.assertEqual(row.state, st.PENDING)                        # (sized by table: never «verified»)
        self.assertEqual({r.title for r in mc.rows(doc, center, "circuit")},
                         {"{} — {}".format(b["name"], c["name"]) for b in center.electric.boards for c in b["circuits"]})
        self.assertEqual([p.name for p in center.pieces.values() if p.state == mc.LOOSE], [])

    def test_a_point_out_of_its_circuit_waits_to_be_joined(self):
        doc = self.doc
        mine = bim.add_point(doc, np.array((2.0, 0.08, 0.0)), "outlet")
        center = mc.read(doc)
        self.assertEqual(center.loose, [(mine, ("power",))])
        pic = mc.picture(doc, center, "loose")
        self.assertEqual((pic.colours, [m[1] for m in pic.points], [m[1] for m in pic.labels]), ({mine: mc.BAD}, [mine], [mine]))

    def test_each_circuit_its_colour_and_what_waits_in_red(self):
        doc = self.doc
        mine = bim.add_point(doc, np.array((2.0, 0.08, 0.0)), "outlet")
        center = mc.read(doc)
        pic = mc.picture(doc, center, "joined")
        self.assertEqual((pic.legend[0], pic.colours[mine]), ((mc.BAD, t("mep.ce.state.loose")), mc.BAD))
        for guid, k in ((c[0], k) for k, c in enumerate(doc.ifc.circuits())):
            colours = {pic.colours[g] for g in doc.ifc.circuit_points(guid)}
            self.assertEqual((len(colours), mc.BAD in colours), (1, False), k)

    def test_the_loads_and_the_drops(self):
        doc, center = self.doc, mc.read(self.doc)
        loads = mc.picture(doc, center, "loads")
        by_name = {}
        for b in center.electric.boards:
            for c in b["circuits"]:
                by_name.setdefault(c["name"], set()).add("{}: {:.0f} W".format(c["name"], c["power"]))
        for m in loads.labels:
            name = m[3].split(":")[0]
            self.assertTrue(name not in by_name or m[3] in by_name[name], m[3])
        self.assertIn(t("mep.ce.said.loads"), loads.said)
        drop = mc.picture(doc, center, "drop")
        self.assertTrue(drop.empty)
        self.assertEqual(drop.said, [t("mep.ce.said.no_power")])           # (the supply was never said)
        run(doc, "doc.mep.configure", {"power": "single"})
        drop = mc.picture(doc, mc.read(doc), "drop")
        self.assertFalse(drop.empty)
        self.assertTrue(set(drop.colours.values()) <= {mc.GOOD, mc.BAD})

    def test_no_water_no_water_results(self):
        doc, center = self.doc, mc.read(self.doc)
        for kind in ("flow", "flows", "pressure", "slope"):
            pic = mc.picture(doc, center, kind)
            self.assertTrue(pic.empty, kind)
            self.assertTrue(pic.said, kind)


class Nothing(unittest.TestCase):
    def test_an_empty_project(self):
        i18n.set_language("pt")
        doc = Document()
        center = mc.read(doc)
        self.assertEqual((center.pieces, center.nets, mc._pending_rows(center)), ({}, [], []))
        for kind in mc.PICTURES:
            self.assertTrue(mc.picture(doc, center, kind).empty, kind)
        data = run(doc, "doc.mep.overview").data
        self.assertEqual((data["rows"], data["words"]), ([], t("mep.data.overview_none")))

    def test_the_command_lists_what_the_panel_does(self):
        i18n.set_language("pt")
        doc = house()
        revision = doc.revision
        data = run(doc, "doc.mep.overview", {"by": "room"}).data
        self.assertEqual(doc.revision, revision)
        self.assertEqual(sum(r["n"] for r in data["rows"]), 8)
        self.assertTrue(data["words"].startswith(": "))

    def test_every_word_in_both_languages(self):
        keys = ["mep.ce." + k for k in ("title", "open", "by", "on_view", "refresh", "stale", "loading", "empty", "no_walls",
                                        "only", "hide", "fade", "all", "approval", "no_cost", "miss")]
        keys += ["mep.ce.by." + k for k in mc.BY] + ["mep.ce.pic." + k for k in mc.PICTURES]
        keys += ["mep.ce.col." + k for k in panel_module.COLUMNS] + ["mep.ce.tip." + k for k in ("only", "hide", "fade", "all")]
        keys += ["mep.ce.discipline." + k for k in mc.DISCIPLINES] + ["mep.ce.level." + k for k in gr.LEVELS]
        keys += ["mep.ce.section." + k for k in ("nets", "boards", "loose", "faults", "clashes", "pending")]
        for key in keys:
            self.assertEqual([bool(x.strip()) for x in texts.STRINGS[key]], [True, True], key)


class Host:
    """The window as the panel sees it: what it was asked, kept."""

    def __init__(self, doc):
        self.document, self.asked = doc, []

    def doc(self):
        return self.document

    def choose(self, ids):
        self.asked.append(("choose", set(ids)))

    def go(self, ids):
        self.asked.append(("go", set(ids)))

    def only(self, ids):
        self.asked.append(("only", None if ids is None else set(ids)))

    def all_ids(self):
        return {o.id for o in self.document.objects.values() if o.is_bim}

    def paint(self, picture):
        self.asked.append(("paint", picture))

    def fade(self, ids):
        self.asked.append(("fade", set(ids)))

    def last(self, what):
        return next(a[1] for a in reversed(self.asked) if a[0] == what)


class Panel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        i18n.set_language("pt")
        cls.doc = house()
        run(cls.doc, "doc.mep.water.generate", dict(SIDES))

    def setUp(self):
        self.window = QtWidgets.QMainWindow()
        self.window.setCentralWidget(QtWidgets.QWidget())
        self.host = Host(self.doc)
        self.host.window = self.window
        self.panel = panel_module.MepCenter(self.window, self.host)
        self.window.addDockWidget(QtCore.Qt.DockWidgetArea.BottomDockWidgetArea, self.panel)
        self.window.resize(1536, 800)
        self.window.show()
        APP.processEvents()
        if self.panel.stale:
            self.panel.refresh()

    def tearDown(self):
        self.panel.timer.stop()
        self.window.close()
        self.window.deleteLater()
        APP.processEvents()

    def show_on_view(self, kind):
        self.panel.on_view.setCurrentIndex(self.panel.on_view.findData(kind))

    def first(self):
        return self.panel.tree.invisibleRootItem().child(0).child(0)

    def test_the_list_and_what_is_chosen_in_it(self):
        p = self.panel
        self.assertEqual(p.tree.invisibleRootItem().childCount(), len(mc.rows(self.doc, p.center)))
        self.assertFalse(p.buttons["only"].isEnabled())
        item = self.first()
        item.setSelected(True)
        ids = set(p._rows[item.data(0, panel_module.KEY)].ids)
        self.assertEqual(self.host.last("choose"), ids)
        p.buttons["only"].click()
        self.assertEqual(self.host.last("only"), ids)
        p.buttons["hide"].click()
        self.assertEqual(self.host.last("only"), self.host.all_ids() - ids)
        p.buttons["fade"].click()
        self.assertEqual(self.host.last("fade"), self.host.all_ids() - ids)
        p.buttons["all"].click()
        self.assertEqual((self.host.last("only"), self.host.last("fade")), (None, set()))
        p._go(item)
        self.assertEqual(self.host.last("go"), ids)

    def test_seen_through_with_nothing_chosen_is_the_building(self):
        self.panel.buttons["fade"].click()
        self.assertEqual(self.host.last("fade"), self.host.all_ids() - set(self.panel.center.pieces))

    def test_the_groupings(self):
        for by in mc.BY:
            self.panel.by.setCurrentIndex(self.panel.by.findData(by))
            self.assertEqual(self.panel.tree.invisibleRootItem().childCount(), len(mc.rows(self.doc, self.panel.center, by)))

    def test_a_result_painted_with_its_colours_told_and_taken_away(self):
        self.show_on_view("flow")
        self.assertEqual(self.host.last("paint").kind, "flow")
        self.assertTrue(self.panel.legend.isVisible())
        self.show_on_view("pressure")                                      # (not worked out: nothing painted, said why)
        self.assertIsNone(self.host.last("paint"))
        self.assertIn(t("mep.ce.said.no_pressure")[:20], self.panel.legend.text())
        self.show_on_view("none")
        self.assertFalse(self.panel.legend.isVisible())

    def test_a_change_is_read_again_when_that_is_quick(self):
        p, before = self.panel, self.panel.center
        p.changed()
        self.assertTrue(p.stale and p.timer.isActive())
        p.took = 0.1
        p._again()
        self.assertFalse(p.stale)
        self.assertIsNot(p.center, before)

    def test_and_said_when_it_is_not(self):
        self.show_on_view("flow")
        p, before = self.panel, self.panel.center
        p.changed()
        p.took = 10.0
        p._again()
        self.assertIs(p.center, before)
        self.assertEqual(p.summary.text(), t("mep.ce.stale"))
        self.assertEqual((p.on_view.currentData(), self.host.last("paint")), ("none", None))
        p.buttons["refresh"].click()
        self.assertFalse(p.stale)
        self.assertNotEqual(p.summary.text(), t("mep.ce.stale"))

    def test_another_project_in_the_window_leaves_nothing_of_the_first(self):
        self.show_on_view("flow")
        self.panel.buttons["fade"].click()
        self.panel.took = 60.0                                             # (however slow the first was to read)
        self.host.document = Document()
        self.panel.changed()
        self.assertEqual((self.host.last("paint"), self.host.last("fade")), (None, set()))
        self.assertEqual(self.panel.tree.invisibleRootItem().childCount(), 0)
        self.panel._again()
        self.assertEqual(self.panel.summary.text(), t("mep.ce.empty"))

    def test_a_project_still_being_read_is_waited_for(self):
        self.host.document = types.SimpleNamespace(loading=True, uid="x")
        self.panel.refresh()
        self.assertEqual(self.panel.summary.text(), t("mep.ce.loading"))
        self.assertTrue(self.panel.timer.isActive())

    def test_closing_it_leaves_the_view_as_it_was(self):
        self.show_on_view("flow")
        self.first().setSelected(True)
        self.panel.buttons["only"].click()
        self.panel.close()
        self.assertEqual((self.host.last("paint"), self.host.last("fade"), self.host.last("only")), (None, set(), None))
        self.host.asked.clear()
        self.panel.show()
        self.panel.close()                                                 # (isolated by something else: left so)
        self.assertNotIn("only", [a[0] for a in self.host.asked])

    def test_it_fits_between_the_side_columns(self):
        self.assertLessEqual(self.panel.minimumSizeHint().width(), 1100)


class View(unittest.TestCase):
    """What the view does with it, without a window: the objects made."""

    def setUp(self):
        self.doc = types.SimpleNamespace(uid="u", active_storey="S0", loading=False,
                                         get=lambda g: None if g == "gone" else g,
                                         view_settings=lambda v: types.SimpleNamespace(scale=50))
        self.away = set()
        self.view = types.SimpleNamespace(doc=self.doc, plan=False, only_active_storey=False, section=None, scene=gfx.Scene(),
                                          service_marks=None, current_view=lambda: "plan:S0",
                                          is_shown=lambda g: g not in self.away)
        self.view._show_service_marks = types.MethodType(vw.Viewport._show_service_marks, self.view)
        self.view.redraw = lambda: None
        self.pic = mc.Picture("flow", lines=[("S0", "a", (0, 0, 0), (2, 0, 0), "#112233", True),
                                             ("S1", "b", (0, 0, 3), (2, 0, 3), "#112233", False),
                                             ("S0", "gone", (0, 0, 0), (2, 0, 0), "#112233", False)],
                              points=[("S1", "c", (1, 1, 3), "#d23c3c")],
                              labels=[("S0", "a", (1, 0, 0), "0,5 l/s", "#112233", "above")])

    def put(self, picture):
        vw.Viewport.set_service_marks(self.view, picture)
        return list(self.view._service_objects)

    def segments(self, made):
        line = next(o for o in made if isinstance(o, gfx.Line))
        return line.geometry.positions.data.reshape(-1, 2, 3)

    def test_in_3d_every_storey_and_what_is_gone_not(self):
        made = self.put(self.pic)
        self.assertEqual(len(self.segments(made)), 4)                      # (a and b, a's arrow of two strokes)
        self.assertEqual([type(o) for o in made if not isinstance(o, gfx.Line)], [gfx.Points, gfx.Text])
        self.assertEqual({o.parent for o in made}, {self.view.scene})
        self.assertEqual(self.put(None), [])
        self.assertEqual(len(self.view.scene.children), 0)

    def test_in_a_plan_its_storey_with_the_words_on_a_plate(self):
        self.view.plan = True
        made = self.put(self.pic)
        self.assertEqual(len(self.segments(made)), 3)
        self.assertEqual([type(o) for o in made if not isinstance(o, gfx.Line)], [gfx.Mesh, gfx.Text])

    def test_what_the_view_hides_has_no_marks(self):
        self.away = {"a"}
        self.assertEqual(len(self.segments(self.put(self.pic))), 1)

    def test_a_section_has_the_colours_alone(self):
        self.view.section = ((0, 0, 0), (1, 0, 0))
        self.assertEqual(self.put(self.pic), [])

    def test_the_arrow_points_the_way_it_goes(self):
        for a, b in (((0, 0, 0), (2, 0, 0)), ((0, 0, 3), (0, 0, 0)), ((1, 1, 0), (1, 4, 0.1))):
            a, b = np.array(a, float), np.array(b, float)
            tip, left, same, right = vw._arrow_head(a, b)
            way = (b - a) / np.linalg.norm(b - a)
            self.assertGreater(float((tip - left) @ way), 0.05)
            self.assertGreater(float((tip - right) @ way), 0.05)
            np.testing.assert_allclose(tip, same)
        self.assertEqual(vw._arrow_head(np.zeros(3), np.array((0.05, 0, 0))), [])

    def test_seen_through_but_what_is_chosen(self):
        face = np.ones((3, 4), dtype=np.float32)
        view = types.SimpleNamespace(faded_ids={"a"}, selection=set(), _model_dark=lambda: False,
                                     _full_colors=lambda obj: (face if obj.id == "a" else None, (0.0, 0.0, 0.0, 1.0)))
        a = types.SimpleNamespace(id="a", ifc_class="IfcWall")
        colours, edge = vw.Viewport._bim_colors(view, a)
        self.assertAlmostEqual(float(colours[0][3]), vw.FADED, places=5)
        self.assertAlmostEqual(float(edge[3]), vw.FADED_EDGE, places=5)
        self.assertEqual(float(face[0][3]), 1.0)                           # (the element's own colours untouched)
        view.selection = {"a"}
        self.assertEqual(float(vw.Viewport._bim_colors(view, a)[0][0][3]), 1.0)
        view.faded_ids, view.selection = {"b"}, set()
        b = types.SimpleNamespace(id="b", ifc_class="IfcSlab")             # (its parts in their own colours: its class')
        self.assertAlmostEqual(float(np.asarray(vw.Viewport._bim_colors(view, b)[0])[..., 3].max()), vw.FADED, places=5)


class Watched(unittest.TestCase):
    """(0.728) A fixture moved away from its pipes said at once, with the button that puts it right (ui/mep_watch.py)."""

    def test_told_once_and_again_after_it_was_put_right(self):
        from unittest import mock

        from arqbim.model import bim, fixture_follow
        from arqbim.ui import mep_watch
        from test_mep_water import SIDES, house, run
        i18n.set_language("pt")
        window = QtWidgets.QMainWindow()
        window.doc, told = house(), []
        window.message = lambda text, warning=False, action=None: told.append((text, warning, action))
        run(window.doc, "doc.mep.water.generate", dict(SIDES))
        watch = mep_watch.Watch(window)
        wc = next(o.id for o in window.doc.objects.values() if o.is_bim and window.doc.ifc.kind_of(o.id) == "fixture"
                  and window.doc.ifc.fixture_params(o.id)["kind"] == "wc")

        def move(dx):
            m = np.eye(4)
            m[0, 3] = dx
            with mock.patch.object(fixture_follow, "follow", return_value=None):        # (0.752: its pipes stay, as if it were another program's)
                bim.transform_objects(window.doc, [wc], m, "Mover")
            watch.look()
        move(0.2)
        self.assertEqual(len(told), 1)
        self.assertIn(window.doc.get(wc).name, told[0][0])
        self.assertEqual((told[0][1], told[0][2].text()), (True, "Atualizar instalações"))
        move(0.1)                                       # (still away: not told again)
        self.assertEqual(len(told), 1)
        run(window.doc, "doc.mep.update")
        watch.look()
        self.assertEqual(len(told), 1)
        move(-0.2)
        self.assertEqual(len(told), 2)
        watch.timer.stop()
        window.deleteLater()

    def test_what_followed_says_nothing_what_did_not_says_why(self):
        """(0.752) Its pipes go after it: nothing to say. In a locked network they stay: told, with the reason, each time it is moved."""
        from arqbim.core.transform import translation
        from arqbim.model import bim, commands
        from arqbim.ui import mep_watch
        from test_mep_crossings import SIDES, house
        i18n.set_language("pt")
        window = QtWidgets.QMainWindow()
        window.doc, told = house([[(4.4, "wc"), (5.4, "basin"), (7.4, "kitchen_sink"), (8.2, "water_heater")]]), []
        doc = window.doc
        window.message = lambda text, warning=False, action=None: told.append((text, warning, action))
        self.assertTrue(commands.run(doc, "doc.mep.water.generate", SIDES).ok)
        watch = mep_watch.Watch(window)
        basin = next(e.GlobalId for e in doc.ifc.file.by_type("IfcSanitaryTerminal") if e.Name.startswith("Lavat"))

        def move(*d):
            bim.transform_objects(doc, [basin], translation(d), "Mover")
            watch.look()
        move(0.1, 0, 0)
        self.assertEqual((told, doc.fixtures_followed), ([], None))
        move(0, 0.2, 0)                                 # (joined, the short way across: said, with the button)
        self.assertEqual(len(told), 1)
        self.assertIn("acompanharam " + doc.get(basin).name + ", mas", told[0][0])
        self.assertEqual((told[0][1], told[0][2].text()), (True, "Atualizar instalações"))
        doc.undo()
        watch.look()
        self.assertEqual(len(told), 1)                  # (undone: nothing to say)
        self.assertTrue(commands.run(doc, "doc.mep.water.lock", {"elements": [e.GlobalId for e in doc.ifc.file.by_type("IfcPipeSegment")], "locked": True}).ok)
        for k in (2, 3):
            move(0.1, 0, 0)
            self.assertEqual(len(told), k)
            self.assertIn("não acompanharam " + doc.get(basin).name + ": a rede está trancada", told[-1][0])
        watch.timer.stop()
        window.deleteLater()

    def test_a_whole_project_changed_is_not_looked_at(self):
        from arqbim.ui import mep_watch
        from test_mep_water import house
        window = QtWidgets.QMainWindow()
        window.doc, window.message = house(), lambda *a, **k: self.fail("told")
        watch = mep_watch.Watch(window)
        watch._changed({"x{}".format(k) for k in range(mep_watch.MANY + 1)}, set())
        self.assertFalse(watch._ids or watch.timer.isActive())
        window.deleteLater()


if __name__ == "__main__":
    unittest.main()
