"""0.745 — AutoCoordination: what hangs on an element (docs/ARQSYNTH_AUTOCOORDINATION.md §4-C, step 3). What is told is proved
against the project: one element of each class of the example house is moved and deleted in a trial, and whatever changes its
shape or goes with it has to be among those told. Walking through never goes round in circles; a wall only cut again leads to
what is on its faces, not to the whole storey; and reading changes nothing."""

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
from arqbim.core.coordination import relations as rl  # noqa: E402
from arqbim.model import bim, commands, controls  # noqa: E402
from arqbim.model import impact as im  # noqa: E402
from arqbim.model import relations as rs  # noqa: E402
from arqbim.model.document import Document  # noqa: E402
from arqbim.model.sheets import Placed  # noqa: E402

EXAMPLE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "exemplos", "Casa de teste completa.ifc")


def run(doc, command, params=None):
    result = commands.run(doc, command, params or {})
    assert result.ok, result.message
    return result


def link(guid, how=rl.FOLLOWS, group="walls", reshaped=False):
    return rl.Link(group, how, guid, guid, reshaped=reshaped)


def walked(ties, start="a"):
    return rl.walk(start, lambda g: ties.get(g, []))


class Walking(unittest.TestCase):
    def test_in_circles_it_ends(self):
        ties = {"a": [link("b")], "b": [link("c"), link("a")], "c": [link("a"), link("b")]}
        steps = walked(ties)
        self.assertEqual({g: (s.depth, s.by) for g, s in steps.items()}, {"b": (1, "a"), "c": (2, "b")})

    def test_the_shortest_way_is_told(self):
        steps = walked({"a": [link("b"), link("c")], "b": [link("c")], "c": [link("d")]})
        self.assertEqual((steps["c"].depth, steps["c"].by, steps["d"].by), (1, "a", "c"))

    def test_a_wall_only_cut_again_leads_to_its_faces_only(self):
        ties = {"a": [link("b", reshaped=True)],
                "b": [link("other wall"), link("paint", group="finishes")]}
        self.assertEqual(set(walked(ties)), {"b", "paint"})

    def test_what_is_only_to_be_looked_at_leads_nowhere(self):
        for how, told in ((rl.REVIEW, {"b"}), (rl.READS, {"b"}), (rl.BESIDE, set())):
            self.assertEqual(set(walked({"a": [link("b", how)], "b": [link("c")]})), told, how)

    def test_a_great_many_stop(self):
        ties = {str(k): [link(str(k + 1))] for k in range(5000)}
        self.assertLessEqual(len(rl.walk("0", lambda g: ties.get(g, []), most=300)), 301)

    def test_of_two_ties_the_strongest(self):
        self.assertEqual([k.how for k in rl.strongest([link("b", rl.REVIEW), link("b", rl.FOLLOWS), link("b", rl.BESIDE)])], [rl.FOLLOWS])


class Comparing(unittest.TestCase):
    def rows(self, *made):
        return [lv.Row(m, level, code, text, place, list(ids)) for m, level, code, text, place, ids in made]

    def test_only_what_is_new_or_worse(self):
        before = self.rows(("structure", lv.CONFLICT, "x", "um", "Sala", "a"), ("finishes", lv.SAFE, "y", "dois", "Sala", "b"))
        after = self.rows(("structure", lv.CONFLICT, "x", "um", "Sala", "a"), ("dimensions", lv.SAFE, "z", "três", "", "c"))
        new, gone = rl.compare(before, after)
        self.assertEqual(([r.module for r in new], [r.module for r in gone]), (["dimensions"], ["finishes"]))

    def test_one_trouble_with_one_element_more_is_new(self):
        before = self.rows(("structure", lv.CONFLICT, "x", "2 pilares", "Sala", "ab"))
        self.assertEqual(len(rl.compare(before, self.rows(("structure", lv.CONFLICT, "x", "3 pilares", "Sala", "abc")))[0]), 1)
        self.assertEqual(len(rl.compare(before, self.rows(("structure", lv.CONFLICT, "x", "1 pilar", "Sala", "a")))[0]), 0)

    def test_two_conflicts_in_a_place_are_two_to_accept(self):
        a, b = self.rows(("structure", lv.CONFLICT, "x", "um", "Sala", "a"), ("structure", lv.CONFLICT, "x", "outro", "Sala", "b"))
        self.assertNotEqual(im.row_key(a), im.row_key(b))


class Base(unittest.TestCase):
    def setUp(self):
        i18n.set_language("pt")


class Small(Base):
    def setUp(self):
        super().setUp()
        from test_coordination_dims import house, window
        self.doc, self.walls = house()
        self.window = window(self.doc, self.walls[0])
        self.window = getattr(self.window, "guid", self.window)
        self.door = next(o.id for o in self.doc.objects.values() if o.ifc_class == "IfcDoor")
        run(self.doc, "doc.dimensions.exterior")

    def how(self, links):
        return {k.guid: k.how for k in links if k.guid}

    def test_a_wall_and_its_doors(self):
        doc, wall = self.doc, self.walls[0]
        down = self.how(rs.of(doc).down(wall))
        self.assertEqual(down[self.door], rl.FOLLOWS)
        self.assertTrue({self.walls[1], self.walls[3]} <= set(down))        # (the two it meets at the corners)
        self.assertNotIn(self.walls[2], down)
        self.assertIn(wall, self.how(rs.of(doc).up(self.door)))

    def test_the_papers(self):
        doc, wall = self.doc, self.walls[0]
        doc.sheets[doc.add_sheet()].views.append(Placed("plan", doc.active_storey))
        groups = {k.group: k.how for k in rs.of(doc).papers(wall)}
        self.assertEqual((groups["dimensions"], groups["sheets"], groups["tables"]), (rl.FOLLOWS, rl.READS, rl.READS))

    def test_two_at_once_are_not_told_of_each_other(self):
        found = rs.Found(self.doc, self.walls[:2])
        told = {k.guid for k in found.direct} | {s.link.guid for s in found.indirect}
        self.assertFalse(told & set(self.walls[:2]))
        self.assertIn(self.door, told)

    def test_one_locked_is_told_so(self):
        self.assertEqual(rs.Found(self.doc, [self.walls[0]]).locked, set())
        controls.set_flag(self.doc, [self.door], "locked", True)
        self.assertTrue(rs.locked(self.doc, self.door))
        self.assertIn(self.door, rs.Found(self.doc, [self.walls[0]]).locked)

    def test_read_once_until_something_changes(self):
        doc = self.doc
        first, mark, state = rs.of(doc), doc.undo_mark(), doc.state()
        rs.Found(doc, [self.walls[0]])
        self.assertEqual((doc.undo_mark(), doc.state()), (mark, state))
        with doc.trial(unseen=True):
            bim.delete(doc, [self.door])
            self.assertIsNot(rs.of(doc), first)                             # (inside, the project is another)
            self.assertNotIn(self.door, self.how(rs.of(doc).down(self.walls[0])))
        self.assertIn(self.door, self.how(rs.of(doc).down(self.walls[0])))
        self.assertEqual(doc.state(), state)
        bim.delete(doc, [self.door])
        self.assertNotEqual(doc.state(), state)
        self.assertNotIn(self.door, self.how(rs.of(doc).down(self.walls[0])))

    def test_the_command(self):
        mark = self.doc.undo_mark()
        data = run(self.doc, "doc.coord.related", {"elements": [self.walls[0]]}).data
        self.assertIn(self.door, [k["element"] for k in data["direct"]])
        self.assertIn("DEPENDE DISTO", data["lines"])
        self.assertEqual(self.doc.undo_mark(), mark)
        self.assertFalse(commands.run(self.doc, "doc.coord.related", {"elements": ["nada"]}).ok)


def truth(doc, change):
    """The elements and rooms that really change with it, None when the program refuses."""
    before, rooms = im._things(doc), im._rooms(doc)
    with doc.trial(unseen=True):
        try:
            im._do(doc, change)
        except ValueError:
            return None
        now, after = im._things(doc), im._rooms(doc)
        out = {g for g in doc._unseen[0] | doc._unseen[1] if g in before and (g not in now or im._differs(before[g], now[g]))}
        out |= {g for g in rooms if g not in after or abs(after[g][1] - rooms[g][1]) >= im.AREA}
    return out - set(change.elements)


class Tables(Base):
    def test_the_tables_an_element_is_in(self):
        """(every piece of the example house's networks, its walls and windows: the tables told are those with a line of it)"""
        from arqbim.model import mep_budget, schedules
        doc = Document()
        doc.open(EXAMPLE)
        asked = sorted({key for _classes, keys in rl.ASKED_TABLES for key in keys})
        lined = {key: {g for r in schedules.rows(doc, key) for g in (r.get("guid"), *(r.get("guids") or ())) if g} for key in asked}
        lined["mep_quantities"] = {g for line in mep_budget.read(doc).lines if not line.estimated for g in line.guids}
        found, seen = rs.of(doc), 0
        for o in list(doc.objects.values()):
            e = doc.ifc.by_guid(o.id) if getattr(o, "is_bim", False) else None
            if e is None or not (e.is_a("IfcDistributionElement") or e.is_a("IfcWall") or e.is_a("IfcWindow")):
                continue
            told = {k.text for k in found.papers(o.id) if k.group == "tables"}
            for key, guids in lined.items():
                self.assertEqual(i18n.t("sched.cat." + key) in told, o.id in guids, (o.name, o.ifc_class, key))
                seen += o.id in guids
        self.assertGreater(seen, 20)
        self.assertGreater(len([k for k, g in lined.items() if g]), 3)


class TheWholeHouse(Base):
    def test_whatever_changes_was_told(self):
        """(two of each class of the example house, finished and with dimensions: moved two ways, and deleted)"""
        doc = Document()
        doc.open(EXAMPLE)
        run(doc, "doc.finish.rooms")
        by, tried, moved = {}, 0, 0
        for o in doc.objects.values():
            if getattr(o, "is_bim", False) and doc.ifc.by_guid(o.id) is not None:
                by.setdefault(o.ifc_class, []).append(o.id)
        self.assertGreater(len(by), 12)
        for cls, ids in by.items():
            for g in {ids[0], ids[-1]}:
                told = set(rs.of(doc).reach(g))
                for change in (im.Change(im.MOVE, (g,), (0.15, 0.10, 0.0)), im.Change(im.DELETE, (g,))):
                    really = truth(doc, change)
                    if really is None:
                        continue
                    tried += 1
                    moved += bool(really)
                    self.assertEqual({(doc.get(m).ifc_class if doc.get(m) else "IfcSpace", rs.name_of(doc, m)) for m in really - told},
                                     set(), (cls, rs.name_of(doc, g), change.kind))
        self.assertGreater(tried, 20)
        self.assertGreater(moved, 5)


if __name__ == "__main__":
    unittest.main()
