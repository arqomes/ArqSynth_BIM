"""(0.645) Closing the project without closing the program (docs/PLANO-PROJETOS-ABERTOS.md, step 1): the view tabs with
no project open — the house alone, shown; no view opens until a project comes (reset) —, the ribbon's button and its
picture, the window's list of what stays usable. The window itself: gui_smoke's close_project_flow."""

import dataclasses
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "/tmp"), "arqbim_test_cache"))

from PySide6 import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

from arqbim.i18n import t  # noqa: E402
from arqbim.ui import art_icons, ribbon, view_tabs  # noqa: E402

PLAN = ("plan", "piso0")
CAMERA = {"position": (1.0, 2.0, 3.0), "rotation": (0.0, 0.0, 0.0, 1.0), "focus": (0.0, 0.0, 0.0), "fov": 45.0,
          "width": 16.0, "height": 9.0, "zoom": 1.0}


def tearDownModule():
    for widget in QtWidgets.QApplication.topLevelWidgets():
        widget.close()
        widget.deleteLater()
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete.value)


class NoProjectTabs(unittest.TestCase):
    def setUp(self):
        self.bar = QtWidgets.QTabBar()
        self.shown = []
        self.tabs = view_tabs.ViewTabs(self.bar, self.shown.append, lambda key: "/".join(key),
                                       lambda: dict(CAMERA), lambda state: None)

    def test_house_alone_then_a_project(self):
        tabs = self.tabs
        tabs.open(view_tabs.THREE_D)
        tabs.open(PLAN)
        tabs.clear()                                          # (the project closed)
        self.assertEqual(tabs.keys, [view_tabs.START])
        self.assertEqual(self.bar.count(), 1)
        self.assertEqual(tabs.current(), view_tabs.START)
        self.assertEqual(self.shown[-1], view_tabs.START)     # (the start page in front)
        self.assertEqual(tabs.cameras, {})                    # (nothing kept of the closed project's views)
        for key in (view_tabs.THREE_D, PLAN, view_tabs.PRESENT):
            tabs.open(key)                                    # (no view without a project)
        self.assertEqual(tabs.keys, [view_tabs.START])
        tabs.close(0)                                         # (the house stays)
        self.assertEqual(tabs.keys, [view_tabs.START])
        tabs.step(1)
        self.assertEqual(tabs.current(), view_tabs.START)
        tabs.reset()                                          # (a project opened or made: its views again)
        self.assertEqual(tabs.keys, [view_tabs.START, view_tabs.THREE_D])
        self.assertEqual(tabs.current(), view_tabs.THREE_D)
        tabs.open(PLAN)
        self.assertEqual(tabs.keys, [view_tabs.START, view_tabs.THREE_D, PLAN])


class Commands(unittest.TestCase):
    def test_ribbon_button_and_picture(self):
        file_panel = dict(ribbon.PANELS["home"])["file"]
        names = [n for item in file_panel for n in (item if isinstance(item, tuple) else (item,))]
        self.assertIn("close_project", names)
        self.assertIn("close_project", art_icons.NAMES)
        self.assertFalse(art_icons.pixmap("close_project").isNull())
        self.assertEqual(t("act.close_project"), "Fechar projeto")
        self.assertTrue(t("tip.close_project"))

    def test_kept_without_a_project(self):
        from arqbim.ui.main_window import MainWindow
        keep = MainWindow.NO_PROJECT_KEEP
        for name in ("act_new", "act_open", "act_new_from_base", "act_open_shared", "act_start_page", "act_quit"):
            self.assertIn(name, keep)
        for name in ("act_save", "act_save_as", "act_close_project", "act_undo", "act_pdf"):
            self.assertNotIn(name, keep)                      # (they need a project)
        self.assertEqual(set(MainWindow.NO_PROJECT_HEADER), {"save", "undo", "redo", "sync"})


class Parking(unittest.TestCase):
    """(0.646) A project parked whole and brought back (Document.park / unpark): its elements, its views' data, its
    undo, its own mark and a revision never given before; the other project untouched meanwhile."""

    def _walls(self, doc, x0):
        from arqbim.ifc import catalog
        from arqbim.model import bim
        bim.add_wall_loop(doc, [(x0, 0, 0), (x0 + 4, 0, 0), (x0 + 4, 3, 0), (x0, 3, 0)],
                          catalog.BY_KEY["parede_alv_20"], 2.8, "axis", storey=doc.active_storey)

    def test_park_and_back(self):
        from arqbim.model.document import ALL_MARKERS, Document
        doc = Document()
        heard = []
        doc.subscribe(lambda changed, removed: heard.append((set(changed), set(removed))))
        self._walls(doc, 0)
        doc.sections.append("corte A")                 # (any of its data — a list kept with it)
        a_walls = {e.GlobalId for e in doc.ifc.file.by_type("IfcWall")}
        a_uid, a_rev = doc.uid, doc.revision
        self.assertEqual(len(a_walls), 4)
        parked = doc.park()
        self.assertEqual(parked._listeners, [])
        self.assertEqual({e.GlobalId for e in parked.ifc.file.by_type("IfcWall")}, a_walls)
        doc.new()                                       # (another project in the window)
        self.assertEqual(doc.ifc.count("IfcWall"), 0)
        self.assertNotEqual(doc.uid, a_uid)
        self.assertEqual(doc.sections, [])
        self.assertEqual(parked.sections, ["corte A"])  # (emptying the window's left the parked one whole)
        self.assertTrue(a_walls <= set(parked.objects))
        self.assertFalse(a_walls & set(doc.objects))
        self._walls(doc, 10)                            # (B: its own walls, its own undo)
        b_walls = {e.GlobalId for e in doc.ifc.file.by_type("IfcWall")}
        b = doc.park()
        heard.clear()
        doc.unpark(parked)                              # (A back)
        self.assertEqual(parked.__dict__, {})           # (not twice)
        self.assertEqual(doc.uid, a_uid)
        self.assertNotEqual(doc.revision, a_rev)        # (a revision never given before)
        self.assertEqual({e.GlobalId for e in doc.ifc.file.by_type("IfcWall")}, a_walls)
        self.assertEqual(doc.sections, ["corte A"])
        changed, removed = heard[-1]
        self.assertTrue(a_walls <= changed and set(ALL_MARKERS) <= changed)
        self.assertTrue(b_walls <= removed)             # (the 3D view takes B's away)
        self.assertTrue(doc.modified)
        self.assertTrue(doc.can_undo())
        doc.undo()                                      # (A's walls undone — B not touched)
        self.assertEqual(doc.ifc.count("IfcWall"), 0)
        self.assertEqual({e.GlobalId for e in b.ifc.file.by_type("IfcWall")}, b_walls)
        doc.redo()
        self.assertEqual(doc.ifc.count("IfcWall"), 4)
        doc.unpark(b)                                   # (B back, its undo its own)
        self.assertEqual({e.GlobalId for e in doc.ifc.file.by_type("IfcWall")}, b_walls)
        self.assertEqual(doc.sections, [])
        doc.undo()
        self.assertEqual(doc.ifc.count("IfcWall"), 0)

    def test_revisions_never_again(self):
        from arqbim.model.document import Document, next_revision
        a, b = Document(), Document()
        seen = {a.revision, b.revision}
        self.assertEqual(len(seen), 2)
        a.new()
        b.new()
        self.assertNotIn(a.revision, seen)
        self.assertNotEqual(a.revision, b.revision)
        self.assertGreater(next_revision(), max(a.revision, b.revision))
        a.revision += 1                                 # (set by hand to say «changed», the old way)
        by_hand = a.revision
        a.new()                                         # (then a change: never that number again)
        self.assertGreater(a.revision, by_hand)


class OpenProjectsList(unittest.TestCase):
    def test_slots(self):
        from arqbim.ui import projects
        p = projects.OpenProjects()
        a = p.add()
        b = p.add()
        c = p.add()
        self.assertIs(p.front, c)
        self.assertEqual(p.behind(), [a, b])
        self.assertIsNone(p.untitled_number(a))         # («sem título», then «sem título 2», «… 3»)
        self.assertEqual((p.untitled_number(b), p.untitled_number(c)), (2, 3))
        self.assertIs(p.next_of(c), a)                  # (round the list)
        self.assertIs(p.next_of(a, -1), c)

        folder = os.path.join(os.path.abspath(os.sep), "Projetos")    # (C:\Projetos in Windows, /Projetos in Linux)

        class Doc:
            path, modified = os.path.join(folder, "Casa.ifc"), True
        b.doc = Doc()
        self.assertIs(p.find(os.path.join(folder, ".", "Casa.ifc")), b)   # (the same file written another way)
        if os.name == "nt":                                                 # (Windows: letters' case does not count)
            self.assertIs(p.find(r"c:/projetos/casa.ifc"), b)
        self.assertTrue(b.modified())
        self.assertIsNone(p.find(os.path.join(folder, "Outra.ifc")))
        self.assertIs(p.remove(c), b)                   # (the one before it comes to the front)
        self.assertIsNone(p.front)
        self.assertIs(p.remove(a), b)
        self.assertIsNone(p.remove(b))
        self.assertEqual(len(p), 0)
        self.assertEqual(p.add().number, 1)             # (none left: «sem título» again)


class ProjectTabsBar(unittest.TestCase):
    """(0.647) The projects' tabs: one per project open, named (* with changes), the one in front chosen; a click on
    another brings it to the front, its × closes it; none (hidden) with no project open."""

    def test_tabs(self):
        from arqbim.ui import project_tabs, projects

        class Doc:
            path, modified = None, False

        class Window:
            def __init__(self):
                self.projects = projects.OpenProjects()
                self.doc = Doc()
                self.no_project = False
                self.asked = []

            def project_label(self, slot):
                path = slot.path(self.doc)
                return os.path.basename(path) if path else "sem título" + (
                    " {}".format(slot.number) if slot.number > 1 else "")

            def switch_project(self, slot):
                self.asked.append(("switch", slot.number))

            def close_project_behind(self, slot):
                self.asked.append(("close", slot.number))

        w = Window()
        bar = QtWidgets.QTabBar()
        tabs = project_tabs.ProjectTabs(bar, w)
        a = w.projects.add()
        casa_a = os.path.join(os.path.abspath(os.sep), "obra", "Casa A.ifc")   # (C:\obra\… in Windows, /obra/… in Linux)
        a.doc = type("Parked", (), {"path": casa_a, "modified": True})()
        w.projects.add()                                  # (in front: the window's document, not saved)
        tabs.refresh()
        self.assertEqual(tabs.text(), "Casa A.ifc * | [sem título 2]")
        self.assertFalse(bar.isHidden())
        self.assertEqual(bar.tabToolTip(0), casa_a)
        w.doc.modified = True
        tabs.refresh()
        self.assertEqual(tabs.text(), "Casa A.ifc * | [sem título 2 *]")
        tabs._clicked(0)
        tabs._clicked(1)                                  # (the one in front: nothing)
        tabs._close(0)
        QtCore.QCoreApplication.processEvents()
        self.assertEqual(w.asked, [("switch", 1), ("close", 1)])
        w.projects.remove(a)                              # (one left: named in the header — no bar)
        tabs.refresh()
        self.assertEqual(bar.count(), 1)
        self.assertTrue(bar.isHidden())
        w.no_project = True
        tabs.refresh()
        self.assertEqual(bar.count(), 0)
        self.assertTrue(bar.isHidden())


class TransferStandards(unittest.TestCase):
    """(0.648) Transferir normas do projeto: from project A into B (in front) — A's own wall type comes with its own
    material (needed, not ticked); the wall type named as one of B's is repeated: left as it is (Novo apenas) or made
    as A's, B's wall of it following (Substituir); a door type, a railing type; one undo step; A not changed."""

    def tearDown(self):
        from arqbim.ifc import catalog
        catalog.set_project([], ())
        catalog.set_project_openings([])

    def _project(self, own):
        """A project with its own wall type «Parede comum» (`own` m thick, of the catalogue's brick) and a wall of it."""
        from arqbim.ifc import catalog
        from arqbim.model import bim
        from arqbim.model.document import Document
        doc = Document()
        catalog.set_project([], ())
        common = dataclasses.replace(catalog.BY_KEY["parede_alv_20"], key="t:comum", name_pt="Parede comum",
                                     name_en="Common wall", layers=(("bloco", own),))
        bim.save_type(doc, common)
        bim.add_wall(doc, np.array((0.0, 0.0, 0.0)), np.array((4.0, 0.0, 0.0)), common)
        return doc

    def _front(self, doc):
        """As the window does for the project in front: the lists of types are its."""
        from arqbim.ifc import catalog
        from arqbim.model import project_types
        catalog.set_project(project_types.read(doc.ifc), project_types.materials(doc.ifc))
        catalog.set_project_openings(project_types.read_openings(doc.ifc))

    def _source(self):
        from arqbim.core import joinery
        from arqbim.core import railing_types as core_rail
        from arqbim.ifc import catalog
        from arqbim.model import bim
        a = self._project(0.30)
        stone = catalog.MaterialSpec("m:Pedra azul", "Pedra azul", "Blue stone", "stone", (0.2, 0.3, 0.6), 2600.0, 2.3)
        bim.save_material(a, stone)
        self._front(a)
        blue = dataclasses.replace(catalog.BY_KEY["parede_alv_20"], key="t:azul", name_pt="Parede pedra azul 30",
                                   name_en="Blue stone wall 30", layers=(("m:Pedra azul", 0.30),))
        bim.save_type(a, blue)
        door = catalog.opening("t:piv", "door", "Porta pivotante 100", "Pivot door 100", 1.00, 2.40,
                               joinery.door("left"))
        bim.save_type(a, door)
        rail = dataclasses.replace(next(iter(core_rail.PRESETS.values())), key="guarda_teste",
                                   name_pt="Guarda de teste", name_en="Test railing")
        bim.set_railing_type(a, rail)
        return a

    def _counts(self, ifc):
        return tuple(len(ifc.file.by_type(c)) for c in ("IfcWallType", "IfcDoorType", "IfcRailingType",
                                                         "IfcMaterial", "IfcWall"))

    def test_new_only_then_undo(self):
        from arqbim.model import transfer_standards as ts
        a = self._source()
        before_a = self._counts(a.ifc)
        b = self._project(0.11)
        self._front(b)
        p = ts.plan(a.ifc, b.ifc, {"walls", "doors", "railings"})
        self.assertEqual(sorted(it.name for it in p.items["walls"]), ["Parede comum", "Parede pedra azul 30"])
        self.assertEqual([it.name for it in p.items["materials"]], ["Pedra azul"])     # (needed, not ticked)
        self.assertEqual(p.repeated_names(), [("walls", "Parede comum")])
        undo_before = len(b._undo)
        summary = ts.transfer(b, a.ifc, {"walls", "doors", "railings"}, replace=False)
        self.assertEqual(len(b._undo), undo_before + 1)                               # (one undo step)
        self.assertEqual((summary.added.get("walls"), summary.kept.get("walls")), (1, 1))
        self.assertEqual(summary.added.get("materials"), 1)
        self.assertEqual((summary.added.get("doors"), summary.added.get("railings")), (1, 1))
        names = {t_.Name for t_ in b.ifc.file.by_type("IfcWallType")}
        self.assertIn("Parede pedra azul 30", names)
        self.assertIn("Pedra azul", {m.Name for m in b.ifc.file.by_type("IfcMaterial")})
        self.assertIn("Porta pivotante 100", {t_.Name for t_ in b.ifc.file.by_type("IfcDoorType")})
        self.assertIn("Guarda de teste", {t_.Name for t_ in b.ifc.file.by_type("IfcRailingType")})
        wall = b.ifc.file.by_type("IfcWall")[0].GlobalId
        self.assertAlmostEqual(b.ifc.wall_params(wall)[2], 0.11, places=4)            # (B's «Parede comum» kept)
        self.assertEqual(self._counts(a.ifc), before_a)                               # (A only read)
        self.assertIn("1 ", summary.text())
        b.undo()
        self.assertNotIn("Parede pedra azul 30", {t_.Name for t_ in b.ifc.file.by_type("IfcWallType")})
        self.assertNotIn("Pedra azul", {m.Name for m in b.ifc.file.by_type("IfcMaterial")})

    def test_replace(self):
        from arqbim.model import transfer_standards as ts
        a = self._source()
        b = self._project(0.11)
        self._front(b)
        wall = b.ifc.file.by_type("IfcWall")[0].GlobalId
        summary = ts.transfer(b, a.ifc, {"walls"}, replace=True)
        self.assertEqual((summary.added.get("walls"), summary.replaced.get("walls")), (1, 1))
        self.assertAlmostEqual(b.ifc.wall_params(wall)[2], 0.30, places=4)            # (made as A's)
        self.assertEqual(sum(t_.Name == "Parede comum" for t_ in b.ifc.file.by_type("IfcWallType")), 1)
        self.assertGreater(b.get(wall).mesh.bounds()[1][1] - b.get(wall).mesh.bounds()[0][1], 0.25)
        b.undo()
        self.assertAlmostEqual(b.ifc.wall_params(wall)[2], 0.11, places=4)


class TransferViewsAndSettings(unittest.TestCase):
    """(0.649) What is kept beside the IFC and the settings in it: A's view style and its template (the template's
    style comes along), a schedule, the paper's hatches, the dimensions' style, the project's fields of the title block,
    the verification's settings and the keynotes; B's template of the same name kept (Novo apenas) or made as A's,
    keeping its uid (Substituir); the company block of B's title block stays; all undone in one step."""

    def _two(self):
        import copy
        from arqbim.model import graphic_styles as styles_model
        from arqbim.model import schedules as schedules_model
        from arqbim.model import view_styles, view_templates
        from arqbim.model.document import Document
        a, b = Document(), Document()
        style = view_styles.ViewStyle(name="Estilo de obra", faces="white")
        a.view_styles = [style]
        a.templates = [view_templates.ViewTemplate(name="Planta de obra", cut_height=1.5, style=style.uid)]
        a.schedule_defs = [schedules_model.ScheduleDef(name="Paredes de A", category="walls", fields=["name"])]
        a.graphic_style = copy.deepcopy(styles_model.defaults())
        a.graphic_style["hatches"]["concrete"]["fill"] = "#123456"
        a.dim_style = dict(a.dim_style, text=3.5)
        a.title_block = {"project": "Moradia Silva", "client": "Ana Silva"}
        a.ifc.set_verify_settings({"country": "PT", "use": "habitacao"})
        a.ifc.set_keynote_table({"A1": "Reboco areado"})
        b.templates = [view_templates.ViewTemplate(name="Planta de obra", cut_height=1.1)]
        b.title_block = {"project": "", "company": {"items": []}}
        return a, b

    def test_new_only_and_replace(self):
        from arqbim.model import transfer_standards as ts
        a, b = self._two()
        b_uid = b.templates[0].uid
        cats = {"view_templates", "schedules", "graphic_style", "dim_style", "title_block", "verify_settings",
                "keynotes"}
        p = ts.plan(a, b, cats)
        self.assertEqual(p.repeated_names(), [("view_templates", "Planta de obra")])
        self.assertEqual([it.name for it in p.items["view_styles"]], ["Estilo de obra"])    # (the template's style)
        summary = ts.transfer(b, a, cats, replace=False)
        self.assertEqual(summary.kept.get("view_templates"), 1)
        self.assertEqual([tpl.cut_height for tpl in b.templates], [1.1])                  # (B's kept)
        self.assertEqual([s.name for s in b.view_styles], ["Estilo de obra"])
        self.assertEqual([d.name for d in b.schedule_defs], ["Paredes de A"])
        self.assertEqual(b.graphic_style["hatches"]["concrete"]["fill"], "#123456")
        self.assertEqual(b.dim_style["text"], 3.5)
        self.assertEqual(b.title_block["project"], "Moradia Silva")
        self.assertIn("company", b.title_block)                                            # (B's company block)
        self.assertEqual(b.ifc.verify_settings().get("country"), "PT")
        self.assertEqual(b.ifc.keynote_table(), {"A1": "Reboco areado"})
        b.undo()                                                                           # (one step, all of it)
        self.assertEqual(b.view_styles, [])
        self.assertEqual(b.schedule_defs, [])
        self.assertEqual(b.title_block.get("project"), "")
        self.assertEqual(b.ifc.verify_settings(), {})
        self.assertEqual(b.ifc.keynote_table(), {})
        summary = ts.transfer(b, a, {"view_templates"}, replace=True)
        self.assertEqual(summary.replaced.get("view_templates"), 1)
        tpl = b.templates[0]
        self.assertEqual((len(b.templates), tpl.uid, tpl.cut_height), (1, b_uid, 1.5))    # (its uid kept)
        self.assertEqual(tpl.style, b.view_styles[0].uid)                                  # (its style, brought)
        self.assertEqual((a.templates[0].cut_height, len(a.view_styles)), (1.5, 1))         # (A not changed)


class PasteBetweenProjects(unittest.TestCase):
    """(0.650) A wall with a door copied from project A into B: in the same place, the door in its opening, on B's
    storey of the same name, new GlobalIds (pasted twice: two walls); a type named as one of B's: B's kept and the
    pasted wall made of it; one undo step; A not changed."""

    def tearDown(self):
        from arqbim.ifc import catalog
        catalog.set_project([], ())

    def _house(self, thick):
        from arqbim.ifc import catalog
        from arqbim.model import bim
        from arqbim.model.document import Document
        doc = Document()
        catalog.set_project([], ())
        common = dataclasses.replace(catalog.BY_KEY["parede_alv_20"], key="t:comum", name_pt="Parede comum",
                                     name_en="Common wall", layers=(("bloco", thick),))
        bim.save_type(doc, common)
        wall = bim.add_wall(doc, np.array((1.0, 2.0, 0.0)), np.array((6.0, 2.0, 0.0)), common)
        return doc, wall

    def test_paste(self):
        from arqbim.ifc import catalog
        from arqbim.model import bim, cross_paste
        a, wall = self._house(0.30)
        door = bim.add_opening(a, wall, catalog.OPENING_BY_KEY["porta_80"], bim.wall_frame(a, wall), 2.0, 1)
        a_count = len(a.ifc.file.by_type("IfcRoot"))
        b, _b_wall = self._house(0.11)
        steps = len(b._undo)
        out = cross_paste.paste_from(b, a, [wall])
        self.assertEqual(len(b._undo), steps + 1)
        self.assertEqual(len(out.guids), 2)                                     # (the wall, then its door)
        new_wall, new_door = out.guids
        self.assertNotIn(new_wall, (wall,))
        self.assertNotEqual(new_door, door)
        self.assertEqual(out.same_types, ["Parede comum"])
        self.assertAlmostEqual(b.ifc.wall_params(new_wall)[2], 0.11, places=4)   # (B's «Parede comum»)
        self.assertEqual(b.ifc.host_wall(new_door), new_wall)                    # (the door in its opening)
        self.assertEqual(b.ifc.storey_of(new_wall), b.ifc.storeys()[0][0])
        lo, hi = b.get(new_wall).mesh.bounds()
        self.assertAlmostEqual(float(lo[0]), 1.0, delta=0.2)                    # (in the same place)
        self.assertEqual(sum(t_.Name == "Parede comum" for t_ in b.ifc.file.by_type("IfcWallType")), 1)
        again = cross_paste.paste_from(b, a, [wall])                            # (twice: two copies)
        self.assertEqual(len(b.ifc.file.by_type("IfcWall")), 3)
        self.assertNotEqual(again.guids[0], new_wall)
        self.assertEqual(len(a.ifc.file.by_type("IfcRoot")), a_count)           # (A only read)
        b.undo()
        b.undo()
        self.assertEqual(len(b.ifc.file.by_type("IfcWall")), 1)
        self.assertEqual(len(b.ifc.file.by_type("IfcDoor")), 0)

    def test_dimensions_and_drawings(self):
        """(0.652) A wall's dimensions and a text on A's plan pasted with the wall into B: on B's plan of the same
        storey, tied to the wall pasted; a dimension of a wall not pasted: its end free (no padlock); a drawing on a
        section B has not: left out; one undo step for all."""
        from arqbim.model import annotations as notes2d
        from arqbim.model import bim, cross_paste
        from arqbim.model import dimensions as dims_model
        from arqbim.ifc import catalog
        a, wall = self._house(0.30)
        other = bim.add_wall(a, np.array((1.0, 6.0, 0.0)), np.array((6.0, 6.0, 0.0)), catalog.BY_KEY["parede_alv_20"])
        storey_a = a.ifc.storeys()[0][0]
        dims = dims_model.wall_chains(a, [wall], storey_a)
        self.assertTrue(dims and all(any(r is not None for r in d.refs) for d in dims))
        loose = dataclasses.replace(dims[0], refs=[(other, np.zeros(3), "axis"), dims[0].refs[1]], lock=1.0)
        text = notes2d.Annotation(view=("plan", storey_a), kind="text", points=[np.array((2.0, 3.0, 0.0))],
                                  text="Sala")
        lost = notes2d.Annotation(view=("section", "Corte que B não tem"), kind="text",
                                  points=[np.array((0.0, 0.0, 1.0))], text="?")
        b, _b_wall = self._house(0.11)
        storey_b = b.ifc.storeys()[0][0]
        steps = len(b._undo)
        out = cross_paste.paste_from(b, a, [wall], anns=[text, lost], dims=dims + [loose])
        self.assertEqual(len(b._undo), steps + 1)                                # (one step, all of it)
        new_wall = out.mapping[wall]
        self.assertEqual((out.notes, out.notes_skipped), (len(dims) + 2, 1))
        self.assertEqual([(x.view, x.text) for x in b.annotations], [(("plan", storey_b), "Sala")])
        pasted = b.dimensions[-(len(dims) + 1):]
        self.assertTrue(all(d.view == ("plan", storey_b) for d in pasted))
        self.assertTrue(all(r is None or r[0] == new_wall for d in pasted[:-1] for r in d.refs))
        self.assertTrue(all(any(r is not None for r in d.refs) for d in pasted[:-1]))
        self.assertEqual((pasted[-1].refs[0], pasted[-1].lock), (None, None))      # (the end on a wall not here)
        self.assertNotIn(dims[0], b.dimensions)                                    # (copies, not A's own)
        b.undo()
        self.assertEqual((b.annotations, len(b.dimensions)), ([], 0))
        self.assertEqual(len(b.ifc.file.by_type("IfcWall")), 1)


if __name__ == "__main__":
    unittest.main()
