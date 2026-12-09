"""(0.666) Projects linked to a project — a set's blocks, each a file of its own (model/project_links.py): where a
block is in the set (its matrix, moved, turned), the file beside the set's IFC (paths relative to it, the model
origin's shift), the sheets' prefixes, the set's storey a block's storey shows on, the blocks read and read again
when their files change, the document's undo; the tool's angle; the dialog (ui/links_dialog.py) and what the window
does with it (read_links, link_project) on a stand-in window. The 3D view itself: gui_smoke's project_link_flow."""

import dataclasses
import os
import shutil
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "/tmp"), "arqbim_test_cache"))

from PySide6 import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

from arqbim.i18n import t  # noqa: E402
from arqbim.model import project_links as pl  # noqa: E402
from arqbim.model.document import LINKS_CHANGED, Document, ProjectLinksChange  # noqa: E402
from arqbim.tools.place_link import turn_between  # noqa: E402
from arqbim.ui import links_dialog  # noqa: E402

HOUSE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "exemplos", "casa_exemplo.ifc")


def tearDownModule():
    for widget in QtWidgets.QApplication.topLevelWidgets():
        widget.close()
        widget.deleteLater()
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete.value)


class Placement(unittest.TestCase):
    def test_matrix_moves_and_turns(self):
        link = pl.ProjectLink("A", "a.ifc", (10.0, 5.0, 102.5), 90.0)
        m = link.matrix()
        np.testing.assert_allclose(m @ (0, 0, 0, 1), (10.0, 5.0, 102.5, 1.0), atol=1e-9)
        np.testing.assert_allclose(m @ (2, 0, 0, 1), (10.0, 7.0, 102.5, 1.0), atol=1e-9)     # (+X turned to +Y)
        np.testing.assert_allclose(m @ (0, 3, 1, 1), (7.0, 5.0, 103.5, 1.0), atol=1e-9)

    def test_the_blocks_own_model_origin(self):
        """A block far from (0, 0) is shown by its Document with its model origin taken out: the link puts the
        block's true (0, 0, 0) where the set says, so that origin comes back in — turned with the block."""
        link = pl.ProjectLink("A", "a.ifc", (100.0, 0.0, 0.0), 90.0)
        m = link.matrix((50.0, 0.0, 0.0))
        np.testing.assert_allclose(m @ (0, 0, 0, 1), (100.0, 50.0, 0.0, 1.0), atol=1e-9)

    def test_moved_keeps_the_level_and_turned_goes_round_a_point(self):
        link = pl.ProjectLink("A", "a.ifc", (10.0, 5.0, 102.5), 0.0)
        self.assertEqual(link.moved((1.0, -2.0)).origin, (11.0, 3.0, 102.5))
        self.assertEqual(link.moved((1.0, -2.0, 0.5)).origin, (11.0, 3.0, 103.0))
        turned = link.turned(90.0, (10.0, 0.0))
        np.testing.assert_allclose(turned.origin, (5.0, 0.0, 102.5), atol=1e-9)
        self.assertAlmostEqual(turned.angle, 90.0)
        self.assertAlmostEqual(link.turned(270.0).angle, -90.0)              # (kept in −180…180)
        self.assertEqual(link.turned(45.0).origin, link.origin)              # (about its own origin: it stays)
        self.assertEqual(link.origin, (10.0, 5.0, 102.5))                    # (the link itself is not changed)

    def test_turn_between(self):
        self.assertAlmostEqual(turn_between((0, 0, 0), (1, 0, 0), (0, 2, 0)), 90.0)
        self.assertAlmostEqual(turn_between((1, 1, 0), (2, 1, 5), (1, 0, 0)), -90.0)
        self.assertIsNone(turn_between((0, 0, 0), (0, 0, 3), (1, 0, 0)))     # (no direction in plan)


class Kept(unittest.TestCase):
    def test_dict_round_trip_with_the_folder_moved(self):
        with tempfile.TemporaryDirectory() as old, tempfile.TemporaryDirectory() as new:
            os.makedirs(os.path.join(old, "blocos"))
            block = os.path.join(old, "blocos", "A.ifc")
            shutil.copy(HOUSE, block)
            link = pl.ProjectLink("Bloco A", block, (1.0, 2.0, 3.0), 30.0, "A",
                                  {"sheets": True, "tables": False, "rooms": True}, visible=False, locked=True)
            data = pl.to_dict(link, old)
            self.assertEqual(data["relative"], os.path.join("blocos", "A.ifc"))
            self.assertEqual(pl.from_dict(data, base_dir=old), link)
            # the whole job's folder taken elsewhere: the block is found beside the set, not at its old address
            shutil.copytree(os.path.join(old, "blocos"), os.path.join(new, "blocos"))
            os.remove(block)
            moved = pl.from_dict(data, base_dir=new)
            self.assertEqual(moved.path, os.path.join(new, "blocos", "A.ifc"))
            self.assertEqual(moved.uid, link.uid)
            # the set's model origin changed since: the block's place shifted with it
            shifted = pl.from_dict(data, (10.0, 0.0, -1.0), new)
            self.assertEqual(shifted.origin, (11.0, 2.0, 2.0))
            self.assertFalse(shifted.wants("tables"))
            self.assertTrue(shifted.wants("sheets"))

    def test_bad_data_is_no_link(self):
        self.assertIsNone(pl.from_dict({"name": "x"}))
        self.assertIsNone(pl.from_dict({"path": "a.ifc", "origin": ["x", 0, 0]}))
        old = pl.from_dict({"path": "a.ifc", "origin": [1, 2]})               # (a level left out: 0)
        self.assertEqual(old.origin, (1.0, 2.0, 0.0))
        self.assertEqual(old.name, "a")
        self.assertEqual(old.brings, {"sheets": True, "tables": True, "rooms": True})

    def test_prefixes(self):
        links = [pl.ProjectLink("x", "x.ifc", prefix=p) for p in ("A", "C")]
        self.assertEqual(pl.next_prefix([]), "A")
        self.assertEqual(pl.next_prefix(links), "B")
        every = [pl.ProjectLink("x", "x.ifc", prefix=c) for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"]
        self.assertEqual(pl.next_prefix(every), "A1")
        self.assertEqual(pl.clean_prefix("  bl A/1 "), "blA1")
        self.assertEqual(pl.clean_prefix("ABCDEFGHIJK"), "ABCDEFGH")

    def test_ids(self):
        link = pl.ProjectLink("A", "a.ifc")
        obj_id = pl.element_id(link, "2xYz$abc")
        self.assertTrue(pl.is_link_id(obj_id))
        self.assertEqual(pl.split_id(obj_id), (link.uid, "2xYz$abc"))
        self.assertFalse(pl.is_link_id("2xYz$abc"))
        self.assertIsNone(pl.split_id("2xYz$abc"))
        self.assertFalse(pl.is_link_id(7))

    def test_storey_in_set(self):
        levels = [("g0", "Piso 0", 0.0), ("g1", "Piso 1", 3.0), ("g2", "Cobertura", 6.0)]
        self.assertEqual(pl.storey_in_set(0.0, levels), "g0")
        self.assertEqual(pl.storey_in_set(3.004, levels), "g1")               # (within a centimetre: on it)
        self.assertEqual(pl.storey_in_set(4.5, levels), "g1")                 # (between two: the one below)
        self.assertEqual(pl.storey_in_set(-2.0, levels), "g0")                # (under them all: the lowest)
        self.assertEqual(pl.storey_in_set(40.0, levels), "g2")
        self.assertIsNone(pl.storey_in_set(1.0, []))


class Blocks(unittest.TestCase):
    """The blocks read from their files (a copy of the example house as the block)."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.block = os.path.join(self.dir, "blocoA.ifc")
        shutil.copy(HOUSE, self.block)

    def tearDown(self):
        for doc in pl.forget_unused([]):
            doc.discard()
        shutil.rmtree(self.dir, ignore_errors=True)

    def _read(self, path=None):
        path = path or self.block
        opened, stamp = pl.read(path)
        return pl.adopt(path, opened, stamp)

    def test_read_once_then_again_when_saved(self):
        link = pl.ProjectLink("Bloco A", self.block)
        self.assertIsNone(pl.document(self.block))
        self.assertTrue(pl.stale(self.block))
        self.assertEqual(pl.to_read([link, dataclasses.replace(link, uid="other")]), [self.block])   # (once)
        doc, old = self._read()
        self.assertIsNone(old)
        self.assertIs(pl.document(self.block), doc)
        self.assertIs(pl.document(self.block.upper()) if os.name == "nt" else doc, doc)   # (the same file)
        self.assertFalse(pl.stale(self.block))
        self.assertEqual(pl.to_read([link]), [])
        self.assertGreater(sum(1 for o in doc.objects.values() if o.is_bim), 5)
        self.assertEqual(doc._listeners, [])                                # (nobody listens to it)
        # the block worked on and saved: not as it was read
        info = os.stat(self.block)
        os.utime(self.block, ns=(info.st_atime_ns, info.st_mtime_ns + 5_000_000_000))
        self.assertTrue(pl.stale(self.block))
        again, old = self._read()
        self.assertIs(old, doc)
        self.assertIsNot(again, doc)
        self.assertFalse(pl.stale(self.block))
        old.discard()

    def test_missing_file(self):
        gone = os.path.join(self.dir, "nada.ifc")
        self.assertTrue(pl.missing(gone))
        self.assertFalse(pl.stale(gone))                                    # (nothing to read)
        self.assertEqual(pl.to_read([pl.ProjectLink("x", gone)]), [])
        self.assertIsNone(pl.placement(pl.ProjectLink("x", gone)))
        self.assertEqual(pl.elements(pl.ProjectLink("x", gone)), [])
        self.assertIsNone(pl.bounds(pl.ProjectLink("x", gone)))

    def test_the_side_file_saved_alone_makes_it_stale(self):
        """Its sheets changed and nothing else: the side file is newer, the IFC the same — read again all the same."""
        self._read()
        with open(os.path.splitext(self.block)[0] + ".arqsynthbim", "w", encoding="utf-8") as f:
            f.write("{}")
        self.assertTrue(pl.stale(self.block))

    def test_a_block_in_the_set(self):
        doc, _old = self._read()
        box = pl.own_box(doc)
        link = pl.ProjectLink("Bloco A", self.block, (100.0, 50.0, 102.5), 90.0)
        ids = pl.elements(link)
        self.assertEqual(len(ids), sum(1 for o in doc.objects.values() if o.is_bim))
        self.assertTrue(all(pl.split_id(i) == (link.uid, o.id) for i, o in ids))
        corners = pl.box_corners(link)
        self.assertEqual(corners.shape, (8, 3))
        np.testing.assert_allclose(corners[0], (100.0 - box[0][1], 50.0 + box[0][0], 102.5 + box[0][2]), atol=1e-9)
        lo, hi = pl.bounds(link)
        np.testing.assert_allclose(hi - lo, (box[1][1] - box[0][1], box[1][0] - box[0][0], box[1][2] - box[0][2]),
                                   atol=1e-9)                                # (turned 90°: its sides swapped)
        # its ground floor, 102,50 m up in the set, shows on the set's storey at that height
        levels = [("g0", "Terreno", 0.0), ("g1", "Plataforma", 102.5), ("g2", "Piso 1", 105.5)]
        own = doc.storeys()[0][0]
        self.assertEqual(pl.storeys_in_set(link, levels)[own], "g1")
        self.assertEqual(pl.storeys_in_set(link.moved((0, 0, 3.2)), levels)[own], "g2")
        self.assertEqual(pl.storeys_in_set(link, [])[own], None)

    def test_the_set_keeps_its_links(self):
        self._read()
        host = Document()
        told = []
        host.subscribe(lambda changed, removed: told.append(set(changed)))
        link = pl.ProjectLink("Bloco A", self.block, (10.0, 5.0, 102.5), 90.0, "A")
        host.execute(ProjectLinksChange(host.project_links, [link], "Vincular"))
        self.assertIn(LINKS_CHANGED, told[-1])
        self.assertTrue(host.modified)
        path = os.path.join(self.dir, "conjunto.ifc")
        host.save(path)
        again = Document()
        again.open(path)
        self.assertEqual(again.project_links, [link])
        self.assertEqual(os.path.normcase(again.project_links[0].path), os.path.normcase(self.block))
        host.undo()
        self.assertEqual(host.project_links, [])
        host.redo()
        self.assertEqual(host.project_links, [link])
        # a project waiting behind another keeps its own links
        parked = host.park()
        host.new()
        self.assertEqual(host.project_links, [])
        self.assertEqual(parked.project_links, [link])

    def test_a_set_with_no_links_writes_none(self):
        import json
        host = Document()
        path = os.path.join(self.dir, "vazio.ifc")
        host.save(path)
        with open(os.path.splitext(path)[0] + ".arqsynthbim", encoding="utf-8") as f:
            self.assertNotIn("links", json.load(f))


class _Viewport:
    def __init__(self):
        self.zoomed = 0

    def zoom_extents(self):
        self.zoomed += 1


class _Tool:
    def cancel(self):
        pass


class _Window(QtWidgets.QWidget):
    """What links_dialog asks of the window: its document, run_busy (here: at once), the status bar."""

    def __init__(self, doc):
        super().__init__()
        self.doc, self.said, self.viewport, self.tool = doc, [], _Viewport(), _Tool()

    def run_busy(self, fn, label):
        return fn()

    def message(self, text, warning=False, **_more):
        self.said.append((text, warning))


class Window(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.block = os.path.join(self.dir, "blocoA.ifc")
        shutil.copy(HOUSE, self.block)
        self.host = Document()
        self.win = _Window(self.host)

    def tearDown(self):
        self.win.deleteLater()
        for doc in pl.forget_unused([]):
            doc.discard()
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_link_a_project(self):
        told = []
        self.host.subscribe(lambda changed, removed: told.append(set(changed)))
        link = links_dialog.link_project(self.win, self.block)
        self.assertIsNotNone(link)
        self.assertEqual(self.host.project_links, [link])
        self.assertEqual((link.name, link.prefix, link.origin, link.angle), ("blocoA", "A", (0.0, 0.0, 0.0), 0.0))
        self.assertIsNotNone(pl.document(self.block))
        self.assertEqual(self.win.viewport.zoomed, 1)
        self.assertFalse(self.win.said[-1][1])
        self.assertTrue(any(LINKS_CHANGED in c for c in told))
        second = links_dialog.link_project(self.win, self.block)            # (the same block twice: two alike)
        self.assertEqual(second.prefix, "B")
        self.assertEqual(len(self.host.project_links), 2)
        self.host.undo()
        self.assertEqual(self.host.project_links, [link])                   # (one step each)

    def test_not_itself_not_missing_not_unreadable(self):
        path = os.path.join(self.dir, "conjunto.ifc")
        self.host.save(path)
        self.assertIsNone(links_dialog.link_project(self.win, path))
        self.assertTrue(self.win.said[-1][1])
        self.assertIsNone(links_dialog.link_project(self.win, os.path.join(self.dir, "nada.ifc")))
        self.assertTrue(self.win.said[-1][1])
        bad = os.path.join(self.dir, "estragado.ifc")
        with open(bad, "w", encoding="utf-8") as f:
            f.write("isto não é um IFC")
        self.assertIsNone(links_dialog.link_project(self.win, bad))
        self.assertTrue(self.win.said[-1][1])
        self.assertEqual(self.host.project_links, [])

    def test_read_again_only_what_changed(self):
        link = links_dialog.link_project(self.win, self.block)
        first = pl.document(self.block)
        self.assertEqual(links_dialog.read_links(self.win), (0, []))        # (as it was read: nothing to do)
        self.assertIs(pl.document(self.block), first)
        info = os.stat(self.block)
        os.utime(self.block, ns=(info.st_atime_ns, info.st_mtime_ns + 5_000_000_000))
        told = []
        self.host.subscribe(lambda changed, removed: told.append(set(changed)))
        modified = self.host.modified
        self.assertEqual(links_dialog.read_links(self.win), (1, []))
        self.assertIsNot(pl.document(self.block), first)
        self.assertEqual(first.__dict__, {})                                # (the old one emptied)
        self.assertIn(LINKS_CHANGED, told[-1])                              # (the 3D view draws it again)
        self.assertEqual(self.host.modified, modified)                      # (reading a block changes no set)
        second = pl.document(self.block)
        self.assertEqual(links_dialog.read_links(self.win, [link], again=True), (1, []))   # (asked for: always)
        self.assertIsNot(pl.document(self.block), second)

    def test_after_opening_says_what_is_missing(self):
        gone = pl.ProjectLink("Bloco B", os.path.join(self.dir, "B.ifc"), prefix="B")
        self.host.execute(ProjectLinksChange([], [pl.ProjectLink("Bloco A", self.block, prefix="A"), gone], "x"))
        links_dialog.after_opening(self.win)
        self.assertIsNotNone(pl.document(self.block))
        text, warning = self.win.said[-1]
        self.assertTrue(warning)
        self.assertIn("Bloco B", text)

    def test_dialog(self):
        link = links_dialog.link_project(self.win, self.block)
        dialog = links_dialog.ProjectLinksDialog(self.win, self.host)
        self.assertEqual(dialog.links.count(), 1)
        self.assertEqual(dialog.links.item(0).text(), "A — blocoA")
        self.assertEqual(dialog.state_of(link), "read")
        self.assertTrue(dialog.move_button.isEnabled())
        # the level typed: the block goes up, one undo step
        dialog.coords[2].setText("102,5m")
        dialog._coord_typed(2)
        self.assertEqual(self.host.project_links[0].origin, (0.0, 0.0, 102.5))
        dialog.coords[0].setText("12m")
        dialog._coord_typed(0)
        dialog.angle_edit.setText("270")
        dialog._angle_typed()
        now = self.host.project_links[0]
        self.assertEqual((now.origin, now.angle), ((12.0, 0.0, 102.5), -90.0))
        dialog.coords[1].setText("abc")
        dialog._coord_typed(1)
        self.assertEqual(self.host.project_links[0], now)                   # (not a length: left as it was)
        self.assertTrue(dialog.note.text())
        # its name and its sheets' prefix
        dialog.name_edit.setText("Bloco A")
        dialog._name_typed()
        dialog.prefix_edit.setText("blA")
        dialog._prefix_typed()
        now = self.host.project_links[0]
        self.assertEqual((now.name, now.prefix), ("Bloco A", "blA"))
        self.assertEqual(dialog.links.item(0).text(), "blA — Bloco A")
        # pinned: not moved (its name can still change), the mouse's buttons off
        dialog.pinned_box.setChecked(True)
        self.assertTrue(self.host.project_links[0].locked)
        self.assertFalse(dialog.move_button.isEnabled())
        dialog.coords[0].setText("0")
        dialog._coord_typed(0)
        self.assertEqual(self.host.project_links[0].origin, (12.0, 0.0, 102.5))
        self.assertIn("Bloco A", dialog.note.text())
        dialog.pinned_box.setChecked(False)
        # another block cannot take its prefix
        other = links_dialog.link_project(self.win, self.block)
        dialog.refresh(1)
        dialog.prefix_edit.setText("blA")
        dialog._prefix_typed()
        self.assertEqual(self.host.project_links[1].prefix, other.prefix)
        self.assertTrue(dialog.note.text())
        # move with the mouse: the dialog closes saying which
        dialog.refresh(0)
        dialog._place("turn")
        self.assertEqual(dialog.place, ("turn", link.uid))
        # the link taken out: the block's file stays
        dialog._remove()
        self.assertEqual(len(self.host.project_links), 1)
        self.assertTrue(os.path.exists(self.block))
        dialog.deleteLater()

    def test_dialog_says_a_file_changed_or_gone(self):
        link = links_dialog.link_project(self.win, self.block)
        info = os.stat(self.block)
        os.utime(self.block, ns=(info.st_atime_ns, info.st_mtime_ns + 5_000_000_000))
        dialog = links_dialog.ProjectLinksDialog(self.win, self.host)
        self.assertEqual(dialog.state_of(link), "changed")
        self.assertIn(t("links.state.changed"), dialog.links.item(0).text())
        dialog.on_reload = lambda links: links_dialog.read_links(self.win, links, again=True)
        dialog._reload()
        self.assertEqual(dialog.state_of(link), "read")
        os.remove(self.block)
        dialog.refresh()
        self.assertEqual(dialog.state_of(link), "missing")
        self.assertFalse(dialog.open_button.isEnabled())
        self.assertFalse(dialog.reload_button.isEnabled())
        dialog.deleteLater()


if __name__ == "__main__":
    unittest.main()
