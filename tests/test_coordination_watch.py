"""0.740 — AutoCoordination that goes along with the work (docs/ARQSYNTH_AUTOCOORDINATION.md, step 2): which modules a change may
have touched, a module that takes long never read by itself and never told as up to date, the sheets that show what
changed. What the rules leave out is proved against the project: a module left out says after the change what it said
before it."""

import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

from arqbim import i18n  # noqa: E402
from arqbim.core.coordination import levels as lv  # noqa: E402
from arqbim.core.coordination import watch as wt  # noqa: E402
from arqbim.model import bim, commands, document  # noqa: E402
from arqbim.model import coordination as co  # noqa: E402
from arqbim.model import coordination_watch as cw  # noqa: E402
from arqbim.model.document import Document  # noqa: E402
from arqbim.model.sheets import Placed  # noqa: E402


def run(doc, command, params=None):
    result = commands.run(doc, command, params or {})
    assert result.ok, result.message
    return result


def shift(doc, guid, x):
    m = np.eye(4)
    m[0, 3] = x
    return bim.transform_objects(doc, [guid], m, "mover")


def said(asked):
    """(which elements, not in what order: one deleted and brought back is the last of the list)"""
    return [dict(r.to_dict(), elements=sorted(r.elements)) for r in asked.rows]


def watching(doc):
    """A Watch told of the document's changes, as the panel is."""
    watch = cw.Watch(doc)
    doc.subscribe(watch.changed)
    return watch


def read_all(watch):
    watch.ask()
    while watch.asked:
        watch.read(watch.next())


class Rules(unittest.TestCase):
    def test_what_a_change_touches(self):
        self.assertEqual(wt.touched(["IfcWall"]), wt.ALL)
        self.assertEqual(wt.touched([]), wt.ALL)                            # (a setting, a circuit, a room's name)
        self.assertEqual(wt.touched([None]), wt.ALL)                        # (one that went and nobody knew)
        self.assertEqual(wt.touched(["IfcSomethingNew"]), wt.ALL)
        self.assertNotIn("structure", wt.touched(["IfcFurniture"]))
        self.assertIn("finishes", wt.touched(["IfcFurniture"]))
        self.assertIn("structure", wt.touched(["IfcFurniture", "IfcColumn"]))
        self.assertEqual(wt.touched([], sketches=True), {"dimensions"})

    def test_the_markers(self):
        self.assertEqual(wt.touched([], marks=[wt.DIMS]), {"dimensions"})
        self.assertEqual(wt.touched([], marks=[wt.VIEWS, wt.DIMS]), wt.OF_VIEWS)
        self.assertEqual(wt.touched([], marks=[wt.VIEWS]), wt.ALL)          # (how a list of settings says it changed too)
        self.assertEqual(wt.touched([], marks=[wt.STOREY]), frozenset())
        self.assertEqual(wt.touched([], marks=["__something_new__"]), wt.ALL)

    def test_every_marker_of_the_document_was_thought_of(self):
        known = set(wt.MARKS) | {wt.VIEWS, document.AUTOMATION_CHANGED}
        self.assertEqual(known, set(document.ALL_MARKERS))
        self.assertEqual(set().union(*wt.SPARED.values()) - set(lv.MODULES), set())

    def test_what_a_sheet_shows(self):
        wall = [("w", "IfcWall", ("p0",))]
        self.assertEqual(wt.shown("plan", "p0", wall, ("p0",)), wt.SURE)
        self.assertEqual(wt.shown("plan", "p1", wall, ("p1",)), wt.NO)
        self.assertEqual(wt.shown("plan", "p1", wall, ("p1", "p0")), wt.SURE)       # (the storey under it, in grey)
        self.assertEqual(wt.shown("section", "Corte 1", wall), wt.MAY)
        self.assertEqual(wt.shown("elevation", "N", []), wt.NO)
        self.assertEqual(wt.shown("schedule", "walls", wall, classes=("IfcWall",)), wt.SURE)
        self.assertEqual(wt.shown("schedule", "rooms", wall, classes=("IfcSpace",)), wt.MAY)
        self.assertEqual(wt.shown("schedule", "doors", [("f", "IfcFurniture", ("p0",))], classes=("IfcDoor",)), wt.NO)
        self.assertEqual(wt.shown("rebar", "c", wall), wt.NO)


class Base(unittest.TestCase):
    def setUp(self):
        i18n.set_language("pt")


class Work(Base):
    """Small projects: what is read, when."""

    def setUp(self):
        super().setUp()
        from test_coordination_dims import house
        self.doc, self.walls = house()
        run(self.doc, "doc.dimensions.exterior")
        self.watch = watching(self.doc)

    def test_nothing_is_known_until_it_is_asked_for(self):
        self.assertIsNone(self.watch.next())
        self.assertEqual(self.watch.fresh(), [])
        self.assertEqual(self.watch.behind(), list(lv.MODULES))
        read_all(self.watch)
        self.assertEqual((self.watch.behind(), self.watch.fresh()), ([], ["dimensions"]))

    def test_a_change_read_by_itself(self):
        from test_coordination_dims import window
        read_all(self.watch)
        window(self.doc, self.walls[0])
        self.assertEqual(self.watch.settle(), wt.ALL)
        self.assertEqual(self.watch.behind(), ["dimensions"])           # (the others have nothing in the project)
        self.assertEqual(self.watch.fresh(), [])
        self.watch.seconds = {m: [0.01] for m in lv.MODULES}
        while self.watch.next():
            self.watch.read(self.watch.next())
        self.assertEqual([(r.module, r.level) for r in self.watch.all().rows], [("dimensions", lv.SAFE)])
        self.assertEqual(self.watch.all().rows[0].view, ("plan", self.doc.storeys()[0][0]))
        self.assertEqual(cw.storeys_of(self.doc, self.watch.all().rows[0]), (self.doc.storeys()[0][0],))

    def test_one_that_takes_long_waits_to_be_asked_for(self):
        read_all(self.watch)
        shift(self.doc, self.walls[2], 0.0)
        for times, waits in (([5.0], True), ([1.0], False), ([1.0, 1.0], True), ([1.0, 0.1], False)):
            self.watch.seconds = {m: list(times) for m in lv.MODULES}
            self.assertEqual(self.watch.slow("dimensions"), waits, times)
        self.watch.seconds["dimensions"] = [5.0, 5.0]
        shift(self.doc, self.walls[1], 0.5)
        self.watch.settle()
        self.assertNotIn("dimensions", self.watch.fresh())              # (never told as up to date)
        self.assertIn("dimensions", self.watch.behind())
        while self.watch.next():
            self.watch.read(self.watch.next())
        self.assertIn("dimensions", self.watch.behind())
        self.watch.ask(["dimensions"])
        self.assertEqual(self.watch.next(), "dimensions")
        self.watch.read("dimensions")
        self.assertEqual(self.watch.behind(), [])

    def test_one_that_had_nothing_and_takes_long_is_told(self):
        """(a big project with no installations: it could have them now, and nobody looked)"""
        read_all(self.watch)
        self.watch.seconds["services"] = [5.0, 5.0]
        shift(self.doc, self.walls[1], 0.5)
        self.watch.settle()
        self.assertEqual(self.watch.known["services"].modules, [])
        self.assertIn("services", self.watch.behind())

    def test_a_silent_change_with_another_is_not_lost(self):
        """(a setting changed, then a piece of furniture, before anything was read: everything is to be read)"""
        read_all(self.watch)
        self.watch.changed(set(), set())
        self.watch.changed({document.DIMS_CHANGED}, set())
        self.assertEqual(self.watch.settle(), wt.ALL)

    def test_the_storey_drawn_on_is_nothing_a_new_one_is(self):
        read_all(self.watch)
        first = self.doc.storeys()[0][0]
        new = bim.add_storey(self.doc, "Piso 1", 3.0)
        self.assertEqual(self.watch.settle(), wt.ALL)
        read_all(self.watch)
        self.doc.set_active_storey(new)
        self.assertEqual(self.watch.settle(), frozenset())
        self.doc.set_active_storey(first)
        bim.rename_storey(self.doc, first, "Rés-do-chão")
        self.assertEqual(self.watch.settle(), wt.ALL)

    def test_how_the_plans_were_dimensioned_is_the_dimensions_alone(self):
        read_all(self.watch)
        self.doc.undo()
        run(self.doc, "doc.dimensions.exterior")
        self.assertEqual(self.watch.settle(), {"dimensions"})

    def test_the_reading_leaves_no_trace(self):
        run(self.doc, "doc.coord.pending")
        log, mark, told = list(self.doc.command_log), self.doc.undo_mark(), []
        self.doc.subscribe(lambda c, r: told.append((c, r)))
        read_all(self.watch)
        self.assertEqual((self.doc.command_log, self.doc.undo_mark(), told), (log, mark, []))

    def test_another_project(self):
        read_all(self.watch)
        self.doc.new()
        self.assertEqual((self.watch.known, self.watch.steps), ({}, []))
        self.assertEqual(self.watch.behind(), list(lv.MODULES))


class Sheets(Base):
    def setUp(self):
        super().setUp()
        from test_coordination_dims import house
        self.doc, self.walls = house()
        self.first = self.doc.storeys()[0][0]
        self.upper = bim.add_storey(self.doc, "Piso 1", 3.0)
        for name, kind, ref in (("Piso 0", "plan", self.first), ("Piso 1", "plan", self.upper), ("Alçado", "elevation", "S"),
                                ("Portas", "schedule", "doors")):
            index = self.doc.add_sheet()
            self.doc.rename_sheet(index, name)
            self.doc.sheets[index].views.append(Placed(kind, ref))
        self.watch = watching(self.doc)

    def names(self):
        return [(s.name, s.sure) for s in self.watch.sheets()]

    def test_the_sheets_that_show_it(self):
        self.assertEqual(self.names(), [])
        shift(self.doc, self.walls[2], 0.0)
        self.watch.start_over()
        shift(self.doc, self.walls[2], 0.4)
        self.assertEqual(self.names()[0], ("Piso 0", True))
        self.assertNotIn("Piso 1", [n for n, _s in self.names()])
        self.assertIn(("Alçado", False), self.names())
        self.watch.start_over()
        self.assertEqual(self.names(), [])

    def test_undone_it_never_happened(self):
        shift(self.doc, self.walls[2], 0.4)
        shift(self.doc, self.walls[1], 0.4)
        self.assertEqual(len(self.watch.steps), 2)
        self.doc.undo()
        self.assertEqual(len(self.watch.steps), 1)
        self.doc.undo()
        self.assertEqual((self.watch.steps, self.names()), ([], []))
        self.doc.redo()
        self.assertEqual(self.names()[0], ("Piso 0", True))

    def test_undone_when_it_was_joined_with_another(self):
        shift(self.doc, self.walls[3], -0.2)
        mark = self.doc.undo_mark()
        shift(self.doc, self.walls[2], 0.4)
        shift(self.doc, self.walls[1], 0.4)
        self.doc.join_since(mark, "as duas")
        shift(self.doc, self.walls[0], 0.1)
        self.assertEqual(len(self.watch.steps), 4)
        self.doc.undo()
        self.assertEqual(len(self.watch.steps), 3)                      # (the two joined still stand)
        self.doc.undo()
        self.assertEqual(len(self.watch.steps), 1)
        self.doc.undo()
        self.assertEqual(self.watch.steps, [])


class Whole(Base):
    """A house with nearly everything generated: what the rules leave out says after a change what it said before it."""

    maxDiff = None

    @classmethod
    def setUpClass(cls):
        i18n.set_language("pt")
        from test_mep_update import SIDES
        from test_mep_water import house
        cls.doc = house()
        run(cls.doc, "doc.mep.configure", {"pressure": 300, "power": "single"})
        for command, params in (("doc.finish.rooms", {}), ("doc.furnish.rooms", {}), ("doc.structure.generate", {}),
                                ("doc.mep.water.generate", dict(SIDES)), ("doc.mep.electric.generate", {}),
                                ("doc.mep.telecom.generate", {}), ("doc.mep.hvac.generate", {}),
                                ("doc.dimensions.exterior", {}), ("doc.dimensions.interior", {}), ("doc.details.register", {}),
                                ("doc.spec.generate", {}), ("doc.visual.map", {"kind": "doors"})):
            commands.run(cls.doc, command, params)      # (one the house does not ask for is not what is proved here)
        cls.doc.add_sheet()
        cls.watch = watching(cls.doc)
        read_all(cls.watch)

    def of(self, *classes):
        return next(o.id for o in self.doc.objects.values() if getattr(o, "is_bim", False) and o.ifc_class in classes)

    def test_there_is_something_of_nearly_everything(self):
        self.assertTrue({"finishes", "furniture", "structure", "services", "networks", "electricity", "telecom", "hvac",
                         "dimensions", "details", "documents", "sheets"} <= set(self.watch.all().modules),
                        self.watch.all().modules)

    def left_out(self, what, change):
        """The change done: the modules left out read again say the same; undone again."""
        before = {m: said(self.watch.known[m]) for m in lv.MODULES}
        change()
        out = self.watch.settle()
        self.assertNotEqual(out, wt.ALL, what)
        for m in lv.MODULES:
            if m not in out:
                self.assertEqual(said(co.read(self.doc, (m,))), before[m], "{}: {}".format(what, m))
        self.doc.undo()
        self.watch.settle()
        self.watch.due.clear()                          # (as it was: what is known is so again)

    def test_furniture(self):
        self.left_out("mover um móvel", lambda: shift(self.doc, self.of("IfcFurniture"), 0.6))
        self.left_out("apagar um móvel", lambda: bim.delete(self.doc, [self.of("IfcFurniture")]))

    def test_the_networks(self):
        self.left_out("apagar um tubo", lambda: bim.delete(self.doc, [self.of("IfcPipeSegment")]))
        self.left_out("mover uma tomada", lambda: shift(self.doc, self.of("IfcOutlet"), 0.5))
        self.left_out("apagar uma luz", lambda: bim.delete(self.doc, [self.of("IfcLightFixture")]))

    def test_the_views(self):
        self.left_out("uma folha nova", self.doc.add_sheet)
        self.left_out("um corte", lambda: self.doc.add_section((1.0, 1.0, 0.0), (0.0, 1.0, 0.0)))
        self.left_out("cotas", lambda: run(self.doc, "doc.dimensions.clear"))


if __name__ == "__main__":
    unittest.main()
