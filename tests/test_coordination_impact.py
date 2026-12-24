"""0.745 — AutoCoordination: what would happen if this were changed (docs/ARQSYNTH_AUTOCOORDINATION.md §4-C, step 3). The change is
tried for real and undone: the project, what can be undone and redone, its journal and whether it is saved are as they were, and
the panel does not read everything again. Made for good it is one undo step, with what is safe and asked for brought up to date;
one that makes a conflict is not made until that very conflict is accepted, and then nothing is left of it."""

import os
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

from arqbim import i18n  # noqa: E402
from arqbim.core.coordination import levels as lv  # noqa: E402
from arqbim.model import bim, commands, controls  # noqa: E402
from arqbim.model import coordination as co  # noqa: E402
from arqbim.model import coordination_watch as cw  # noqa: E402
from arqbim.model import impact as im  # noqa: E402
from arqbim.model.sheets import Placed  # noqa: E402

CHANGE, TRY = "doc.coord.change", "doc.coord.impact"


def run(doc, command, params=None):
    result = commands.run(doc, command, params or {})
    assert result.ok, result.message
    return result


def picture(doc):
    """The project as it is: what a trial has to leave the same."""
    meshes = {o.id: im.signature(o.mesh).round(6).tolist() for o in doc.objects.values() if getattr(o, "is_bim", False)}
    return (meshes, len(doc._undo), len(doc._redo), doc.modified, doc.state(), len(getattr(doc, "command_log", ()) or ()),
            [(d.tag, tuple(np.round(np.asarray(d.a, dtype=float), 6))) for d in doc.dimensions], len(doc.ifc.file.by_type("IfcRoot")))


def middle(doc, guid):
    return np.asarray(doc.get(guid).mesh.verts)[:, :3].mean(axis=0)


class Base(unittest.TestCase):
    def setUp(self):
        i18n.set_language("pt")
        from test_coordination_dims import house, window
        self.doc, self.walls = house()
        window(self.doc, self.walls[2])
        self.door = next(o.id for o in self.doc.objects.values() if o.ifc_class == "IfcDoor")
        run(self.doc, "doc.dimensions.exterior")
        self.doc.sheets[self.doc.add_sheet()].views.append(Placed("plan", self.doc.active_storey))

    def tried(self, kind=im.MOVE, elements=None, delta=(0.0, -0.5, 0.0), type_=""):
        return im.impact(self.doc, im.Change(kind, tuple(elements or self.walls[:1]), delta, type_))

    def refused(self, *args, **more):
        before = picture(self.doc)
        with self.assertRaises(commands.CommandError) as caught:
            self.tried(*args, **more)
        self.assertEqual(picture(self.doc), before)
        return caught.exception


class Tried(Base):
    def test_everything_is_left_as_it_was(self):
        doc = self.doc
        bim.delete(doc, [self.walls[3]])
        doc.undo()                                                          # (something to redo, that must not be lost)
        for args in ({}, {"kind": im.DELETE}, {"kind": im.TYPE, "type_": "parede_alv_15"}, {"elements": [self.door], "delta": (0.4, 0, 0)}):
            if args.get("type_") and args["type_"] not in dict(im.types_for(doc, self.walls[0])):
                args["type_"] = next(k for k, _n in im.types_for(doc, self.walls[0])[::-1])
            before = picture(doc)
            found = self.tried(**args)
            self.assertEqual(picture(doc), before, args)
            self.assertTrue(found.words)
        doc.redo()                                                          # (what had been undone, not what was tried)
        self.assertIsNone(doc.get(self.walls[3]))
        self.assertTrue(all(doc.get(w) is not None for w in self.walls[:3]))
        doc.undo()
        self.assertEqual([doc.get(w) is not None for w in self.walls], [True] * 4)
        self.assertEqual(doc.ifc.validate_errors() if hasattr(doc.ifc, "validate_errors") else [], [])

    def test_what_it_tells(self):
        found = self.tried()
        told = {g for rows in found.shaped.values() for g, _n, _s in rows}
        self.assertIn(self.door, told)
        self.assertTrue({self.walls[1], self.walls[3]} <= told)
        self.assertTrue(any(abs(after - before - 0.5) < 1e-6 for before, after, _v in found.dimensions), found.dimensions)
        self.assertEqual([s.sure for s in found.sheets], [True])
        self.assertTrue(found.quantities)
        self.assertEqual(found.conflicts(), [])
        self.assertIn("Mover", im.summary(found))
        self.assertIn("MUDA SOZINHO", im.lines(found))

    def test_a_wall_gone_takes_its_door(self):
        found = self.tried(im.DELETE)
        self.assertEqual([g for rows in found.gone.values() for g, _n, _s in rows], [self.door])

    def test_a_door_against_its_wall(self):
        self.assertIn("só desliza", str(self.refused(elements=[self.door], delta=(0.0, 0.3, 0.0))))
        self.assertEqual(self.tried(elements=[self.door], delta=(0.4, 0.0, 0.0)).notes, [])
        self.assertIn("anda 0,40", self.tried(elements=[self.door], delta=(0.4, 0.3, 0.0)).notes[0])

    def test_one_locked_that_changes_all_the_same_is_said(self):
        self.assertEqual(self.tried(im.DELETE).notes, [])
        controls.set_flag(self.doc, [self.door], "locked", True)
        self.assertIn(self.doc.get(self.door).name, self.tried(im.DELETE).notes[0])

    def test_what_cannot_be_asked(self):
        self.assertEqual(self.refused(delta=(0.0, 0.0, 0.0)).code, "nothing")
        self.assertEqual(self.refused(elements=["não existe"]).code, "missing")
        self.assertEqual(self.refused(im.TYPE, type_="porta_80").code, "invalid")
        self.assertEqual(self.refused("rodar").code, "invalid")
        controls.set_flag(self.doc, [self.walls[0]], "locked", True)
        self.assertEqual(self.refused().code, "locked")

    def test_a_dimension_with_its_padlock_is_respected(self):
        doc = self.doc
        held = [d for d in doc.dimensions if abs((dimensions_length(doc, d) or 0) - 5.8) < 1e-6]
        for d in held:
            d.lock = dimensions_length(doc, d)
        found = self.tried()                                                # (the wall at the other end goes along)
        self.assertIn(self.walls[2], {g for rows in found.shaped.values() for g, _n, _s in rows})
        self.assertFalse([x for x in found.dimensions if abs(x[0] - 5.8) < 1e-6])
        for d in held:
            d.lock = None
        for d in doc.dimensions:                                            # (…unless it cannot: refused, and why)
            if abs((dimensions_length(doc, d) or 0) - 0.2) < 1e-6:
                d.lock = 0.2
        exc = self.refused(im.TYPE, type_=next(k for k, _n in im.types_for(doc, self.walls[0]) if "15" in k))
        self.assertEqual(exc.code, "refused")
        self.assertTrue(str(exc).startswith("O programa não faz esta alteração"))


def dimensions_length(doc, d):
    from arqbim.model import dim_edit
    try:
        return dim_edit.measured(doc, d) if any(d.refs) else None
    except (ValueError, KeyError, TypeError):
        return None


class Again(unittest.TestCase):
    def test_the_same_change_does_the_same_every_time(self):
        """(a window in a wall that comes to be outside turns its sill out: it did so the first time only — tried and then made,
        or done again after an undo, it stayed as it was)"""
        from test_coordination_dims import WALL, WINDOW, house
        doc, walls = house()
        inner = bim.add_wall(doc, np.array((4.0, 0.0, 0.0)), np.array((4.0, 6.0, 0.0)), WALL)
        inner = getattr(inner, "id", inner)
        frame, turned = bim.wall_frame(doc, inner), []
        for along, side in ((1.0, 1), (3.5, -1)):                           # (one to each side: one of them has to turn)
            bim.add_opening(doc, inner, WINDOW, frame, frame.x0 + along, side)
        windows = [o.id for o in doc.objects.values() if o.ifc_class == "IfcWindow"]
        sill = {g: im.signature(doc.get(g).mesh).round(4).tolist() for g in windows}
        for _k in range(3):
            with doc.trial(unseen=True):
                bim.delete(doc, [walls[3]])
                turned.append([g for g in windows if im.signature(doc.get(g).mesh).round(4).tolist() != sill[g]])
        bim.delete(doc, [walls[3]])
        turned.append([g for g in windows if im.signature(doc.get(g).mesh).round(4).tolist() != sill[g]])
        self.assertEqual(len(turned[0]), 1)
        self.assertEqual(turned, [turned[0]] * 4)


class TheList(Base):
    """What the panel already read is not lost, nor read twice."""

    def setUp(self):
        super().setUp()
        self.watch = cw.Watch(self.doc)
        self.doc.subscribe(self.watch.changed)
        self.watch.ask()
        while self.watch.asked:
            self.watch.read(self.watch.next())

    def test_a_trial_is_not_a_change(self):
        self.tried()
        self.watch.settle()
        self.assertEqual(self.watch.due, set())
        bim.delete(self.doc, [self.door])
        self.watch.settle()
        self.assertIn("dimensions", self.watch.due)

    def test_what_is_known_is_not_read_again(self):
        asked = []
        real = co.read
        with mock.patch.object(im.co, "read", lambda doc, modules=None, known=None: (asked.append(modules), real(doc, modules, known))[1]):
            im.impact(self.doc, im.Change(im.MOVE, (self.walls[0],), (0.0, -0.5, 0.0)), self.watch.known)
        self.assertEqual(len(asked), len(set(asked)))                       # (after the change, once each; before it, none)

    def test_what_the_trial_read_serves_the_list(self):
        found = self.tried()
        self.watch.due |= {"dimensions"}
        self.watch.take(found.before)
        self.assertNotIn("dimensions", self.watch.due)


class Made(Base):
    def test_in_one_step_with_what_is_safe(self):
        doc, mark, before = self.doc, self.doc.undo_mark(), middle(self.doc, self.walls[0])
        from test_coordination_dims import window
        params = {"elements": self.walls[:1], "change": "move", "dy": -0.5}
        found = run(doc, TRY, params).data
        self.assertEqual(doc.undo_mark(), mark)
        done = run(doc, CHANGE, dict(params, update=found["safe"]))
        self.assertEqual(doc.undo_mark(), mark + 1)
        self.assertTrue(np.allclose(middle(doc, self.walls[0]) - before, (0, -0.5, 0), atol=0.06))
        self.assertEqual(done.data["updated"], found["safe"])
        doc.undo()
        self.assertTrue(np.allclose(middle(doc, self.walls[0]), before))
        # (a window gone: its dimensions are out of date, and go up to date with it)
        guid = window(doc, self.walls[0])
        guid = getattr(guid, "guid", guid)
        run(doc, "doc.dimensions.exterior")
        params = {"elements": [guid], "change": "delete"}
        found, mark = run(doc, TRY, params).data, doc.undo_mark()
        self.assertEqual(found["safe"], ["dimensions"])
        self.assertEqual(run(doc, CHANGE, dict(params, update=["dimensions"])).data["updated"], ["dimensions"])
        self.assertEqual(doc.undo_mark(), mark + 1)
        self.assertEqual([r for r in run(doc, "doc.coord.pending").data["rows"] if r["module"] == "dimensions"], [])

    def test_what_was_tried_is_not_tried_twice_unless_the_project_changed(self):
        doc = self.doc
        params = {"elements": self.walls[:1], "change": "move", "dy": -0.5}
        run(doc, TRY, params)
        with mock.patch.object(im, "impact", side_effect=AssertionError("outra vez")):
            run(doc, CHANGE, params)
        doc.undo()
        run(doc, TRY, params)
        bim.delete(doc, [self.door])
        with mock.patch.object(im, "impact", wraps=im.impact) as again:
            run(doc, CHANGE, params)
        self.assertEqual(again.call_count, 1)

    def test_a_conflict_is_accepted_by_itself_or_nothing_is_made(self):
        doc = self.doc
        rows = [lv.Row("structure", lv.CONFLICT, "vao", "o pilar P1 fica no vão da porta", "Sala", [self.door]),
                lv.Row("structure", lv.CONFLICT, "vao", "o pilar P2 fica no vão da porta", "Sala", [self.walls[1]])]
        params = {"elements": self.walls[:1], "change": "delete"}
        real = im.impact

        def with_conflicts(*args, **more):
            found = real(*args, **more)
            found.worse = rows + found.worse
            return found
        with mock.patch.object(im, "impact", with_conflicts):
            keys = run(doc, TRY, params).data["conflicts"]
            self.assertEqual(len(set(keys)), 2)
            before = picture(doc)
            for accept in ([], keys[:1], ["structure"], ["all"], ["*"]):
                result = commands.run(doc, CHANGE, dict(params, accept=accept))
                self.assertEqual((result.ok, result.error), (False, "conflicts"), accept)
                self.assertIn("P2" if accept == keys[:1] else "P1", result.message)
                self.assertEqual((picture(doc)[0], doc.undo_mark()), (before[0], before[1]))
            run(doc, CHANGE, dict(params, accept=keys))
        self.assertIsNone(doc.get(self.walls[0]))

    def test_a_conflict_that_bringing_up_to_date_would_make(self):
        """(not told in the trial: the change and what came after it are both taken back)"""
        doc = self.doc
        params = {"elements": self.walls[:1], "change": "move", "dy": -0.5, "update": ["dimensions"]}
        found = im.impact(doc, im.Change(im.MOVE, (self.walls[0],), (0.0, -0.5, 0.0)))
        found.worse = [lv.Row("dimensions", lv.SAFE, "stale", "as cotas", "Térreo")]
        new = lv.Row("structure", lv.CONFLICT, "vao", "apareceu agora", "Sala")
        before = picture(doc)
        with mock.patch.object(im.co, "update", lambda *a, **k: ({"dimensions": "feito"}, [], [], [], {})), \
                mock.patch.object(im.rl, "compare", lambda *a: ([new], [])):
            result = commands.run(doc, CHANGE, params)
        self.assertEqual((result.ok, result.error), (False, "conflicts"))
        self.assertEqual((picture(doc)[0], doc.undo_mark()), (before[0], before[1]))

    def test_its_preview_changes_nothing(self):
        before = picture(self.doc)
        result = commands.run(self.doc, CHANGE, {"elements": self.walls[:1], "change": "delete"}, preview=True)
        self.assertTrue(result.ok, result.message)
        after = picture(self.doc)
        self.assertEqual(after[5], before[5] + 1)                           # (asked for by its name: that is in the journal)
        self.assertEqual(after[:5] + after[6:], before[:5] + before[6:])


if __name__ == "__main__":
    unittest.main()
