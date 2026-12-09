"""0.676 — AutoCotagem, step 2.2 (docs/ARQSYNTH_AUTOMATION_ROADMAP.md): the automatic dimensions placed again keep
what the architect did to them. Run again with nothing changed: nothing is touched (no undo step). A row whose line
was dragged, a piece given words, a padlock, a witness line's gap or another type: kept. The model changed (a window
more): the row is made again — on the line it was dragged to, each piece that is still there with its own
adjustments. A row whose pieces were changed by hand (a witness line deleted, a piece deleted) is the architect's:
left as it is until it is deleted. What could not be kept is counted, never dropped in silence."""

import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import auto_dims, bim, commands, dim_edit, dims_again  # noqa: E402
from arqbim.model import dimensions as dims_model  # noqa: E402
from arqbim.model.document import Document  # noqa: E402

SOUTH = "ext:270"


def house():
    """A 10 × 6 m house (20 cm walls on their axes: 10,20 × 6,20 outside) with a door in its south wall, 2,00 m
    from the corner: (doc, its walls). Each side has two rows — the walls across it (0,20 | … | 0,20) and its
    overall —, the south one a third before them: its openings."""
    doc = Document()
    walls = bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0.0, 0.0), (10.0, 0.0, 0.0), (10.0, 6.0, 0.0),
                                                           (0.0, 6.0, 0.0))], catalog.BY_KEY["parede_alv_20"])
    frame = bim.wall_frame(doc, walls[0])
    bim.add_opening(doc, walls[0], catalog.OPENING_BY_KEY["porta_80"], frame, frame.x0 + 2.0, -1)
    return doc, walls


def run(doc, what="exterior", **params):
    result = commands.run(doc, "doc.dimensions." + what, params)
    assert result.ok, result.message
    return result


def row(doc, tag, name, dims=None):
    """The pieces of one row of a side (or of a room), in the order they are kept."""
    return [d for d in (doc.dimensions if dims is None else dims)
            if d.tag == tag and (d.auto or {}).get("row") == name]


def line(doc, d):
    """Where a piece's line is, across its direction (m)."""
    way = np.asarray(d.direction, dtype=float)[:2]
    return float(dims_model.line_point(doc, d)[:2] @ np.array((-way[1], way[0])))


def value(doc, d):
    a, b = dims_model.ends(doc, d)
    return round(abs(float((b - a)[:2] @ np.asarray(d.direction, dtype=float)[:2])), 3)


def plane(doc):
    return dim_edit._frame(doc, ("plan", doc.active_storey))


def same(before, after):
    return len(before) == len(after) and all(a is b for a, b in zip(before, after))


class Again(unittest.TestCase):
    def test_every_piece_knows_how_it_was_made(self):
        doc, _walls = house()
        run(doc)
        self.assertTrue(doc.dimensions)
        for d in doc.dimensions:
            self.assertIn(d.auto["row"], auto_dims.ROWS)
            self.assertEqual((len(d.auto["ends"]), d.auto["n"]),
                             (2, len([o for o in doc.dimensions if o.chain == d.chain])))
        self.assertEqual([value(doc, d) for d in row(doc, SOUTH, "openings")], [2.0, 0.8, 7.4])
        self.assertEqual([value(doc, d) for d in row(doc, SOUTH, "overall")], [10.2])

    def test_run_again_with_nothing_changed_touches_nothing(self):
        doc, _walls = house()
        first = run(doc)
        before, mark = list(doc.dimensions), doc.undo_mark()
        again = run(doc)
        self.assertEqual((again.created, again.removed, doc.undo_mark()), ([], [], mark))
        self.assertTrue(same(before, doc.dimensions))
        self.assertEqual((again.data["dimensions"], again.data["unchanged"], again.data["by_hand"]),
                         (first.data["dimensions"], len(first.created), 0))

    def test_a_line_dragged_stays_where_it_was_put(self):
        doc, _walls = house()
        run(doc)
        overall = row(doc, SOUTH, "overall")
        y = line(doc, overall[0])
        dim_edit.move_line(doc, overall, np.array((0.0, -0.4, 0.0)), plane(doc), "mover")
        put = line(doc, overall[0])
        self.assertAlmostEqual(abs(put - y), 0.4, places=4)
        before, mark = list(doc.dimensions), doc.undo_mark()
        again = run(doc)
        self.assertTrue(same(before, doc.dimensions))
        self.assertAlmostEqual(line(doc, overall[0]), put, places=4)
        self.assertEqual((again.created, again.removed, again.data["by_hand"], doc.undo_mark()), ([], [], 1, mark))

    def test_words_padlock_gap_and_type_stay(self):
        doc, _walls = house()
        doc.dim_style = dict(doc.dim_style or {}, types={"Pequena": {"text_height": 1.8}})
        run(doc)
        openings, overall = row(doc, SOUTH, "openings"), row(doc, SOUTH, "overall")
        door = next(d for d in openings if value(doc, d) == 0.8)
        dim_edit.set_note(doc, [door], {"prefix": "v. "}, "texto")
        dim_edit.set_lock(doc, overall, True, "cadeado")
        dim_edit.set_gap(doc, openings, 0, 0.3, "linha de chamada")
        north = row(doc, "ext:90", "overall")
        doc.execute(dims_model.SetDimensionTypeOf(north, "Pequena", "tipo"))
        before = list(doc.dimensions)
        again = run(doc)
        self.assertTrue(same(before, doc.dimensions))
        self.assertEqual((door.note, north[0].style), ({"prefix": "v. "}, "Pequena"))
        self.assertAlmostEqual(overall[0].lock, 10.2, places=3)
        self.assertEqual(dims_model.gaps_of(openings[0])[0], 0.3)
        self.assertEqual((again.created, again.removed, again.data["by_hand"]), ([], [], 3))

    def test_the_model_changed_the_row_is_made_again_with_what_was_done_to_it(self):
        doc, walls = house()
        run(doc)
        openings, overall = row(doc, SOUTH, "openings"), row(doc, SOUTH, "overall")
        dim_edit.move_line(doc, openings, np.array((0.0, -0.25, 0.0)), plane(doc), "mover")
        put = line(doc, openings[0])
        door = next(d for d in openings if value(doc, d) == 0.8)
        dim_edit.set_note(doc, [door], {"prefix": "v. "}, "texto")
        dim_edit.set_lock(doc, overall, True, "cadeado")
        frame = bim.wall_frame(doc, walls[0])
        bim.add_opening(doc, walls[0], catalog.OPENING_BY_KEY["janela_120"], frame, frame.x0 + 6.0, -1)
        again = run(doc)
        fresh = row(doc, SOUTH, "openings")
        self.assertEqual([value(doc, d) for d in fresh], [2.0, 0.8, 3.2, 1.2, 3.0])
        self.assertFalse(any(d in openings for d in fresh))                 # (made again)
        for d in fresh:                                                     # (on the line it was dragged to)
            self.assertAlmostEqual(line(doc, d), put, places=4)
        self.assertEqual([d.note for d in fresh], [None, {"prefix": "v. "}, None, None, None])
        self.assertEqual(len({d.chain for d in fresh}), 1)
        self.assertTrue(same(overall, row(doc, SOUTH, "overall")))          # (nothing to do to it: left)
        self.assertAlmostEqual(overall[0].lock, 10.2, places=3)
        self.assertEqual((len(again.created), len(again.removed), again.data["by_hand"], again.data["lost_by_hand"]),
                         (1, 1, 2, 0))
        once = run(doc)                                                     # (and again: nothing more to do)
        self.assertEqual((once.created, once.removed, once.data["by_hand"]), ([], [], 2))
        self.assertTrue(same(fresh, row(doc, SOUTH, "openings")))

    def test_another_scale_the_rows_follow_and_the_dragged_one_keeps_its_distance(self):
        doc, _walls = house()
        run(doc)
        storey, view = doc.active_storey, ("plan", doc.active_storey)
        overall = row(doc, SOUTH, "overall")
        y = line(doc, overall[0])
        dim_edit.move_line(doc, overall, np.array((0.0, -0.4, 0.0)), plane(doc), "mover")
        dragged = line(doc, overall[0]) - y                                 # (0,40 m, to one side or the other)
        at_50 = line(doc, row(doc, SOUTH, "overall", auto_dims.exterior(doc, storey, scale=50))[0])
        old = auto_dims.placed_exterior(doc, view)
        remove, add, told = dims_again.merge(doc, old, auto_dims.exterior(doc, storey, scale=50))
        self.assertEqual((len(remove), len(add)), (len(old), len(old)))     # (all made again: other distances)
        self.assertAlmostEqual(line(doc, row(doc, SOUTH, "overall", add)[0]), at_50 + dragged, places=4)
        self.assertAlmostEqual(line(doc, row(doc, "ext:90", "overall", add)[0]),
                               line(doc, row(doc, "ext:90", "overall", auto_dims.exterior(doc, storey, scale=50))[0]),
                               places=4)
        self.assertEqual((told["same"], told["by_hand"], told["lost"]), (0, 1, 0))

    def test_a_row_whose_pieces_were_changed_by_hand_is_left_until_it_is_deleted(self):
        doc, _walls = house()
        run(doc)
        openings = row(doc, SOUTH, "openings")
        self.assertTrue(dim_edit.remove_witness(doc, openings, 1, "tirar linha de chamada"))
        mine = row(doc, SOUTH, "openings")
        self.assertEqual([value(doc, d) for d in mine], [2.8, 7.4])
        again = run(doc)
        self.assertTrue(same(mine, row(doc, SOUTH, "openings")))
        self.assertEqual((again.created, again.removed, again.data["by_hand"]), ([], [], 1))
        doc.execute(dims_model.RemoveDimensions(mine, "apagar"))
        back = run(doc)
        self.assertEqual([value(doc, d) for d in row(doc, SOUTH, "openings")], [2.0, 0.8, 7.4])
        self.assertEqual((len(back.created), back.removed), (1, []))

    def test_a_piece_deleted_by_hand_does_not_come_back(self):
        doc, _walls = house()
        run(doc)
        openings = row(doc, SOUTH, "openings")
        doc.execute(dims_model.RemoveDimensions([openings[2]], "apagar"))
        again = run(doc)
        self.assertTrue(same(openings[:2], row(doc, SOUTH, "openings")))
        self.assertEqual((again.created, again.removed, again.data["by_hand"]), ([], [], 1))

    def test_a_row_continued_by_hand_is_left(self):
        doc, _walls = house()
        run(doc)
        overall = row(doc, "ext:90", "overall")
        a, b = dims_model.ends(doc, overall[0])
        more = dims_model.Dimension(overall[0].view, b, b + (b - a) * 0.1, np.asarray(overall[0].at, dtype=float),
                                    tag=overall[0].tag, direction=overall[0].direction, chain=overall[0].chain)
        doc.execute(dims_model.AddDimension(more, "continuar"))            # (a piece more on its string)
        before = list(doc.dimensions)
        again = run(doc)
        self.assertTrue(same(before, doc.dimensions))
        self.assertEqual((again.created, again.removed, again.data["by_hand"]), ([], [], 1))

    def test_each_side_has_one_name(self):
        doc, _walls = house()
        run(doc)
        self.assertEqual(sorted({d.tag for d in doc.dimensions}), ["ext:0", "ext:180", "ext:270", "ext:90"])

    def test_what_cannot_be_kept_is_counted(self):
        doc, _walls = house()
        run(doc)
        door = next(d for d in row(doc, SOUTH, "openings") if value(doc, d) == 0.8)
        dim_edit.set_note(doc, [door], {"prefix": "v. "}, "texto")
        again = run(doc, rows=["walls", "corners", "overall"])              # (the openings' row no longer asked for)
        self.assertEqual(row(doc, SOUTH, "openings"), [])
        # (its row gone; the two rows after it — the walls across, the overall — one place nearer: made again)
        self.assertEqual((len(again.removed), len(again.created), again.data["lost_by_hand"]), (3, 2, 1))

    def test_kept_in_the_file(self):
        doc, _walls = house()
        run(doc)
        dim_edit.set_lock(doc, row(doc, SOUTH, "overall"), True, "cadeado")
        read = [dims_model.from_dict(dims_model.to_dict(d), np.zeros(3)) for d in doc.dimensions]
        self.assertEqual([d.auto for d in read], [d.auto for d in doc.dimensions])
        doc.dimensions[:] = read                                            # (as the project opened again)
        again = run(doc)
        self.assertEqual((again.created, again.removed, again.data["by_hand"]), ([], [], 1))
        self.assertTrue(same(read, doc.dimensions))

    def test_those_of_an_older_version_are_made_again_once_with_their_padlocks(self):
        doc, _walls = house()
        first = run(doc)
        for d in doc.dimensions:
            d.auto = None                                                   # (placed before 0.676)
        dim_edit.set_lock(doc, [d for d in doc.dimensions if d.tag == SOUTH and value(doc, d) == 10.2], True, "x")
        again = run(doc)
        self.assertEqual((len(again.created), len(again.removed)), (len(first.created), len(first.created)))
        self.assertAlmostEqual(row(doc, SOUTH, "overall")[0].lock, 10.2, places=3)
        self.assertEqual(again.data["by_hand"], 1)
        once = run(doc)
        self.assertEqual((once.created, once.removed), ([], []))

    def test_inside_dimensions_too(self):
        doc, _walls = house()
        first = run(doc, "interior")
        tag = doc.dimensions[0].tag
        width = row(doc, tag, "width")
        self.assertEqual([value(doc, d) for d in width], [9.8])
        dim_edit.move_line(doc, width, np.array((0.0, -1.0, 0.0)), plane(doc), "mover")
        put = line(doc, width[0])
        before = list(doc.dimensions)
        again = run(doc, "interior")
        self.assertTrue(same(before, doc.dimensions))
        self.assertAlmostEqual(line(doc, width[0]), put, places=4)
        self.assertEqual((again.created, again.removed, again.data["unchanged"], again.data["by_hand"],
                          again.data["dimensions"], again.data["rooms"]), ([], [], 1, 1, first.data["dimensions"], 1))

    def test_taking_them_off_takes_the_adjusted_ones_too(self):
        doc, _walls = house()
        run(doc)
        dim_edit.set_lock(doc, row(doc, SOUTH, "overall"), True, "cadeado")
        gone = commands.run(doc, "doc.dimensions.clear", {})
        self.assertEqual((gone.ok, doc.dimensions), (True, []))


if __name__ == "__main__":
    unittest.main()
