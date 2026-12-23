"""0.737 — AutoCoordination: whether the automatic dimensions are still what the program would make (model/dims_now.py).
How they were asked is kept with the project; a window more, a room divided, a wall moved: outdated, side by side and room
by room. A line dragged, a string deleted or changed by hand, one placed with a click for one room: the architect's, never
said outdated nor put back. Those of an older version, asked some other way: not known, said so. A dimension whose element
is gone is found, whoever drew it."""

import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import auto_dims, bim, commands, dim_edit, dims_again, dims_now  # noqa: E402
from arqbim.model import dimensions as dims_model  # noqa: E402
from arqbim.model.document import Document  # noqa: E402

SOUTH = "ext:270"
WALL = catalog.BY_KEY["parede_alv_20"]
WINDOW = catalog.OPENING_BY_KEY["janela_120"]


def house():
    """10 × 6 m on the axes of 20 cm walls, a door in the south wall: (doc, walls)."""
    doc = Document()
    walls = bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (10.0, 6.0, 0.0),
                                                           (0.0, 6.0, 0.0))], WALL)
    frame = bim.wall_frame(doc, walls[0])
    bim.add_opening(doc, walls[0], catalog.OPENING_BY_KEY["porta_80"], frame, frame.x0 + 2.0, -1)
    return doc, walls


def shift(doc, guid, x):
    m = np.eye(4)
    m[0, 3] = x
    return bim.transform_objects(doc, [guid], m, "mover")


def run(doc, what, **params):
    result = commands.run(doc, "doc.dimensions." + what, params)
    assert result.ok, result.message
    return result


def window(doc, wall, along=6.0):
    frame = bim.wall_frame(doc, wall)
    return bim.add_opening(doc, wall, WINDOW, frame, frame.x0 + along, -1)


def states(doc):
    return {p.kind: p.state for p in dims_now.check(doc)}


def row(doc, tag, name):
    return [d for d in doc.dimensions if d.tag == tag and (d.auto or {}).get("row") == name]


def update(doc):
    for plan in dims_now.check(doc):
        if plan.state == dims_now.STALE and not plan.lost:
            dims_now.again(doc, plan, "atualizar")


class Now(unittest.TestCase):
    def test_as_they_were_asked_they_are_up_to_date(self):
        for params in ({}, {"openings": "centres"}, {"preference": "axis", "rows": ["walls", "overall"]}):
            doc, _walls = house()
            run(doc, "exterior", **params)
            run(doc, "interior")
            self.assertEqual(states(doc), {"exterior": "current", "interior:size": "current"}, params)
            asked = dims_again.asked_of(doc, doc.active_storey, "exterior")
            for key, value in params.items():
                self.assertEqual(asked[key], value)

    def test_undone_what_was_asked_goes_too(self):
        doc, _walls = house()
        run(doc, "exterior")
        self.assertIsNotNone(dims_again.asked_of(doc, doc.active_storey, "exterior"))
        doc.undo()
        self.assertIsNone(dims_again.asked_of(doc, doc.active_storey, "exterior"))
        doc.redo()
        self.assertEqual(states(doc), {"exterior": "current"})

    def test_a_window_more_only_its_side_is_made_again(self):
        doc, walls = house()
        run(doc, "exterior")
        others = [d for d in doc.dimensions if d.tag != SOUTH]
        window(doc, walls[0])
        [plan] = dims_now.check(doc)
        self.assertEqual((plan.state, plan.rooms, plan.changed, plan.lost), ("stale", 1, [(SOUTH, "openings")], 0))
        mark = doc.undo_mark()
        update(doc)
        self.assertEqual(doc.undo_mark(), mark + 1)
        self.assertEqual(states(doc), {"exterior": "current"})
        self.assertTrue(all(any(d is o for o in doc.dimensions) for d in others))   # (the other sides: the ones they were)
        self.assertEqual(len(row(doc, SOUTH, "openings")), 5)

    def test_a_line_dragged_or_another_scale_is_not_outdated(self):
        doc, walls = house()
        run(doc, "exterior")
        overall = row(doc, SOUTH, "overall")
        dim_edit.move_line(doc, overall, np.array((0.0, -0.4, 0.0)), dim_edit._frame(doc, ("plan", doc.active_storey)), "x")
        self.assertEqual(states(doc), {"exterior": "current"})
        put = dims_model.line_point(doc, overall[0])
        window(doc, walls[0])
        update(doc)
        self.assertTrue(np.allclose(dims_model.line_point(doc, row(doc, SOUTH, "overall")[0])[1], put[1], atol=1e-4))

    def test_a_string_deleted_or_changed_by_hand_stays_the_architects(self):
        doc, walls = house()
        run(doc, "exterior")
        doc.execute(dims_model.RemoveDimensions(row(doc, "ext:90", "overall"), "apagar"))
        openings = row(doc, SOUTH, "openings")
        self.assertTrue(dim_edit.remove_witness(doc, openings, 1, "tirar"))
        mine = row(doc, SOUTH, "openings")
        self.assertEqual(states(doc), {"exterior": "current"})
        window(doc, walls[2])                           # (the north side: its overall was deleted)
        self.assertEqual(states(doc), {"exterior": "stale"})
        update(doc)
        self.assertEqual(states(doc), {"exterior": "current"})
        self.assertEqual(row(doc, "ext:90", "overall"), [])
        self.assertTrue(row(doc, "ext:90", "openings"))
        self.assertTrue(all(a is b for a, b in zip(mine, row(doc, SOUTH, "openings"))))
        # (asked for by the architect, it comes back)
        run(doc, "exterior")
        self.assertTrue(row(doc, "ext:90", "overall"))

    def test_a_room_whose_wall_moved_is_the_same_room(self):
        doc, walls = house()
        inner = bim.add_wall(doc, np.array((4.0, 0.0, 0.0)), np.array((4.0, 6.0, 0.0)), WALL)
        run(doc, "interior")
        self.assertEqual(len({d.tag for d in doc.dimensions}), 2)
        shift(doc, inner, 1.0)
        self.assertEqual(states(doc), {"interior:size": "current"})     # (they follow their walls)
        # (the east room is now longer the other way: its strings keep their names, and what was done to each)
        before = {d.auto["row"]: tuple(np.round(np.abs(d.direction[:2]), 3)) for d in doc.dimensions if ":7.00," in d.tag}
        east = [d for d in doc.dimensions if ":7.00," in d.tag and d.auto["row"] == "width"]
        dim_edit.set_note(doc, east, {"prefix": "v. "}, "texto")
        again = run(doc, "interior")
        self.assertEqual((again.data["rooms"], len({d.tag for d in doc.dimensions})), (2, 2))    # (not twice each)
        after = {d.auto["row"]: tuple(np.round(np.abs(d.direction[:2]), 3)) for d in doc.dimensions if ":7.50," in d.tag}
        self.assertEqual(before, after)
        self.assertEqual([(d.auto["row"], d.note) for d in doc.dimensions if d.note], [("width", {"prefix": "v. "})])
        self.assertEqual(states(doc), {"interior:size": "current"})

    def test_a_room_divided(self):
        doc, _walls = house()
        run(doc, "interior")
        bim.add_wall(doc, np.array((4.0, 0.0, 0.0)), np.array((4.0, 6.0, 0.0)), WALL)
        self.assertEqual(states(doc), {"interior:size": "stale"})
        update(doc)
        self.assertEqual(states(doc), {"interior:size": "current"})
        self.assertEqual(len({d.tag for d in doc.dimensions}), 2)

    def test_one_room_dimensioned_with_a_click_is_never_outdated(self):
        doc, _walls = house()
        dims = auto_dims.interior(doc, doc.active_storey, (5.0, 3.0))
        for d in dims:
            d.auto["one"] = True
        doc.execute(dims_model.ReplaceDimensions([], dims, "um ambiente"))
        read = [dims_model.from_dict(dims_model.to_dict(d), np.zeros(3)) for d in doc.dimensions]
        self.assertTrue(all(d.auto.get("one") for d in read))           # (kept in the file)
        bim.add_wall(doc, np.array((4.0, 0.0, 0.0)), np.array((4.0, 6.0, 0.0)), WALL)
        self.assertEqual(dims_now.check(doc), [])

    def test_those_of_an_older_version(self):
        doc, walls = house()
        run(doc, "exterior")
        doc.automation = {}                             # (how they were asked was not kept)
        self.assertEqual(states(doc), {"exterior": "current"})          # (what the program makes by itself)
        window(doc, walls[0])
        self.assertEqual(states(doc), {"exterior": "unknown"})
        run(doc, "exterior")
        self.assertEqual(states(doc), {"exterior": "current"})

    def test_an_adjustment_that_would_be_lost_is_not_updated(self):
        doc, walls = house()
        gone = window(doc, walls[0])
        run(doc, "exterior")
        piece = next(d for d in row(doc, SOUTH, "openings")
                     if abs(np.linalg.norm(np.subtract(*dims_model.ends(doc, d))) - 1.2) < 1e-3)
        dim_edit.set_note(doc, [piece], {"prefix": "v. "}, "texto")
        bim.delete(doc, [gone])
        [plan] = dims_now.check(doc)
        self.assertEqual((plan.state, plan.lost), ("stale", 1))

    def test_a_dimension_whose_element_is_gone(self):
        doc, _walls = house()
        inner = bim.add_wall(doc, np.array((4.0, 0.0, 0.0)), np.array((4.0, 6.0, 0.0)), WALL)
        frame = bim.wall_frame(doc, inner)
        a, b = np.array((0.1, 3.0, 0.0)), np.array((3.9, 3.0, 0.0))
        dim = dims_model.Dimension(("plan", doc.active_storey), a, b, np.array((2.0, 3.0, 0.0)),
                                   refs=(None, (inner, tuple(np.zeros(3)))))
        doc.execute(dims_model.AddDimension(dim, "cota"))
        self.assertIsNotNone(frame)
        self.assertEqual(dims_now.lost(doc), [])
        bim.delete(doc, [inner])
        if dim in doc.dimensions:                       # (it stays where it was drawn, hung on nothing)
            self.assertEqual([len(s) for s in dims_now.lost(doc)], [1])
        self.assertEqual(dims_now.check(doc), [])


if __name__ == "__main__":
    unittest.main()
