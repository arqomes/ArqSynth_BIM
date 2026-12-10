"""(0.691) AutoStructure's generator (arqbim/core/autostructure): the strategy, the support lines, the columns of every
storey chosen together, the beams, what does not fit. Pure geometry — no IFC, no window."""

import math
import random
import unittest

from arqbim.core.autostructure import building as bd
from arqbim.core.autostructure import continuity as ct
from arqbim.core.autostructure import layout as lay
from arqbim.core.autostructure import strategy as st


def box(w=10.0, d=8.0, t=0.20, prefix=""):
    return [bd.Wall(prefix + "S", (0, 0), (w, 0), t), bd.Wall(prefix + "E", (w, 0), (w, d), t),
            bd.Wall(prefix + "N", (w, d), (0, d), t), bd.Wall(prefix + "W", (0, d), (0, 0), t)]


def storey(walls, index=0, rooms=(), height=3.0):
    return bd.Storey("p{}".format(index), "Piso {}".format(index), index * height, height, list(walls), list(rooms))


def places(layout, index=0):
    return sorted(c.xy for c in layout.columns if c.storey == index)


def codes(layout, level=None):
    return [c.code for c in layout.conflicts if level in (None, c.level)]


class Strategy(unittest.TestCase):
    def test_every_intent_and_context_gives_a_span(self):
        for intent in st.INTENTS:
            for context in st.CONTEXTS:
                found = st.strategy(intent, context)
                self.assertTrue(st.SPAN_LEAST <= found.span <= st.SPAN_MOST, (intent, context))
                self.assertTrue(found.least >= 1.0)

    def test_the_context_keeps_the_span_under_its_own(self):
        """Where the control of quality is limited the layout is kept simpler: a shorter span — said."""
        free = st.strategy("grandes_vaos", "fiscalizado")
        kept = st.strategy("grandes_vaos", "limitado")
        self.assertEqual(free.span, st.INTENTS["grandes_vaos"].span)
        self.assertEqual(kept.span, st.CONTEXTS["limitado"].cap)
        self.assertIn("capped_by_context", kept.notes)
        self.assertIn("concrete_tests", kept.needs)
        self.assertNotIn("capped_by_context", free.notes)

    def test_a_span_set_by_hand_wins_and_is_said(self):
        found = st.strategy("robustez", "limitado", span=6.5)
        self.assertEqual(found.span, 6.5)
        self.assertIn("span_by_hand", found.notes)
        self.assertIn("over_context", found.notes)
        self.assertEqual(st.strategy("robustez", "limitado", span=99).span, st.SPAN_MOST)

    def test_what_is_not_known_is_the_default(self):
        found = st.strategy("nada", "nada")
        self.assertEqual((found.intent, found.context), (st.DEFAULT_INTENT, st.DEFAULT_CONTEXT))


class OneStorey(unittest.TestCase):
    def test_a_column_at_each_corner_and_no_span_over(self):
        out = lay.generate([storey(box(8.0, 4.0))], st.strategy("equilibrio", "fiscalizado"))
        self.assertEqual(places(out), [(0.0, 0.0), (0.0, 4.0), (4.0, 0.0), (4.0, 4.0), (8.0, 0.0), (8.0, 4.0)])
        self.assertTrue(all(b.span <= 5.0 + 1e-6 and not b.over for b in out.beams))
        self.assertEqual(len(out.beams), 6)
        self.assertEqual(codes(out, "error"), [])
        self.assertEqual([(b.span, b.over) for b in out.bays], [(4.0, False)])

    def test_a_corner_column_stands_inside_the_wall(self):
        """Its place is the corner of the axes; its middle is 15 cm along the wall from there — a 50 cm column in
        20 cm walls, its end at the corner's outer face. One in the middle of a wall stands on its place."""
        out = lay.generate([storey(box(8.0, 4.0))], st.strategy("equilibrio", "fiscalizado"))
        for column in out.columns:
            away = math.dist(column.at, column.xy)
            if column.xy[0] in (0.0, 8.0):
                self.assertAlmostEqual(away, 0.25 - 0.10)
                inward = ((column.at[0] - column.xy[0]) * column.x_dir[0], (column.at[1] - column.xy[1]) * column.x_dir[1])
                self.assertAlmostEqual(abs(sum(inward)), 0.15)
                self.assertTrue(0.0 <= column.at[0] <= 8.0 and 0.0 <= column.at[1] <= 4.0)
            else:
                self.assertEqual(column.at, column.xy)
        self.assertTrue(all(b.p0 is not None and math.isclose(math.dist(b.p0, b.p1), b.span) for b in out.beams))
        self.assertNotIn("in_opening", codes(out))
    def test_the_inner_wall_that_cuts_the_widest_bay_is_a_support_line(self):
        """A 10 × 8 m house: the bay is 8 m wide, over the 5 m — the wall through its middle is taken; the
        other, that would not help, is left a partition."""
        walls = box() + [bd.Wall("I1", (5, 0), (5, 8), 0.15), bd.Wall("I2", (0, 4), (5, 4), 0.15)]
        out = lay.generate([storey(walls)], st.strategy("equilibrio", "fiscalizado"))
        self.assertEqual(dict(out.lines[0]), {"S": "external", "E": "external", "N": "external", "W": "external",
                                             "I1": "bay"})
        self.assertIn((5.0, 0.0), places(out))
        self.assertIn((5.0, 8.0), places(out))
        self.assertFalse(any(b.over for b in out.bays))
        self.assertNotIn("bay_over", codes(out))

    def test_a_bay_with_no_wall_to_take_is_said(self):
        out = lay.generate([storey(box(9.0, 9.0))], st.strategy("robustez", "fiscalizado"))
        found = [c for c in out.conflicts if c.code == "bay_over"]
        self.assertEqual(len(found), 1)
        self.assertAlmostEqual(found[0].data["span"], 9.0, places=1)
        self.assertEqual(found[0].level, "warning")

    def test_more_columns_for_a_shorter_span(self):
        walls = box(12.0, 6.0)
        short = lay.generate([storey(walls)], st.strategy("robustez", "fiscalizado"))
        long_ = lay.generate([storey(walls)], st.strategy("grandes_vaos", "fiscalizado"))
        self.assertGreater(len(short.columns), len(long_.columns))
        self.assertTrue(all(b.span <= 4.0 + 1e-6 for b in short.beams))
        self.assertTrue(all(b.span <= 7.0 + 1e-6 for b in long_.beams))

    def test_no_column_in_a_doorway(self):
        """A door where the middle column would go: the column moves to its side, clear of it."""
        walls = box(8.0, 4.0)
        walls[0] = bd.Wall("S", (0, 0), (8, 0), 0.20, openings=((3.4, 4.6),))
        out = lay.generate([storey(walls)], st.strategy("equilibrio", "fiscalizado"))
        on_south = [x for x, y in places(out) if y == 0.0]
        self.assertEqual(len(on_south), 3)
        middle = on_south[1]
        self.assertFalse(3.4 - lay.MARGIN - 0.25 < middle < 4.6 + lay.MARGIN + 0.25, middle)
        self.assertNotIn("in_opening", codes(out))
        self.assertTrue(all(b.span <= 5.0 + 1e-6 for b in out.beams))

    def test_an_opening_wider_than_the_span_is_said_not_hidden(self):
        walls = box(8.0, 4.0)
        walls[0] = bd.Wall("S", (0, 0), (8, 0), 0.20, openings=((0.6, 7.4),))
        out = lay.generate([storey(walls)], st.strategy("equilibrio", "fiscalizado"))
        over = [b for b in out.beams if b.over]
        self.assertEqual(len(over), 1)
        self.assertAlmostEqual(over[0].span, 8.0)
        self.assertIn("span_over", codes(out, "warning"))

    def test_a_wall_that_closes_nothing_is_left_out(self):
        walls = box(8.0, 4.0) + [bd.Wall("muro", (12, 0), (12, 6), 0.20)]
        out = lay.generate([storey(walls)], st.strategy("equilibrio", "fiscalizado"))
        self.assertNotIn("muro", dict(out.lines[0]))
        self.assertEqual(out.facts[0]["loose"], 1)
        self.assertFalse(any(x == 12.0 for x, _y in places(out)))

    def test_walls_that_close_no_contour_all_hold(self):
        walls = [bd.Wall("a", (0, 0), (6, 0), 0.20), bd.Wall("b", (6, 0), (6, 4), 0.20)]
        out = lay.generate([storey(walls)], st.strategy("equilibrio", "fiscalizado"))
        self.assertEqual(dict(out.lines[0]), {"a": "all", "b": "all"})
        self.assertIn("no_contour", codes(out, "note"))
        self.assertEqual(len(places(out)), 4)                      # (6 m over the 5: one more along it)

    def test_a_column_that_is_there_is_kept_and_used(self):
        """The architect's own column on a wall: none is put beside it, the beams go to it."""
        there = [bd.Standing("meu", (4.3, 0.0), 0)]
        out = lay.generate([storey(box(8.0, 4.0))], st.strategy("equilibrio", "fiscalizado"), standing=there)
        on_south = [x for x, y in places(out) if y == 0.0]
        self.assertEqual(on_south, [0.0, 8.0])
        ends = [b for b in out.beams if ("there", "meu") in (b.a, b.b)]
        self.assertEqual(sorted(b.span for b in ends), [3.7, 4.3])

    def test_a_column_wider_than_its_wall_is_noted(self):
        out = lay.generate([storey(box(8.0, 4.0, t=0.15))], st.strategy("equilibrio", "fiscalizado"))
        self.assertIn("wider_than_wall", codes(out, "note"))
        slim = lay.generate([storey(box(8.0, 4.0, t=0.15))], st.strategy("equilibrio", "fiscalizado"),
                            size=(0.15, 0.40))
        self.assertNotIn("wider_than_wall", codes(slim))

    def test_the_same_building_gives_the_same_structure(self):
        walls = box() + [bd.Wall("I1", (5, 0), (5, 8), 0.15), bd.Wall("I2", (0, 4), (5, 4), 0.15),
                         bd.Wall("I3", (5, 5), (10, 5), 0.15)]
        plan = st.strategy("robustez", "convencional")
        first = lay.generate([storey(walls)], plan)
        mixed = list(walls)
        random.Random(7).shuffle(mixed)
        second = lay.generate([storey(mixed)], plan)
        self.assertEqual(places(first), places(second))
        self.assertEqual(sorted(round(b.span, 3) for b in first.beams),
                         sorted(round(b.span, 3) for b in second.beams))

    def test_walls_at_an_angle(self):
        """Not a grid along X and Y: a house turned 30°, its columns on its own lines."""
        a = math.radians(30)

        def turn(p):
            return (p[0] * math.cos(a) - p[1] * math.sin(a), p[0] * math.sin(a) + p[1] * math.cos(a))

        walls = [bd.Wall(w.key, turn(w.a), turn(w.b), w.thickness) for w in box(8.0, 4.0)]
        out = lay.generate([storey(walls)], st.strategy("equilibrio", "fiscalizado"))
        self.assertEqual(len(out.columns), 6)
        want = sorted(turn(p) for p in [(0, 0), (0, 4), (4, 0), (4, 4), (8, 0), (8, 4)])
        for got, expected in zip(places(out), want):
            self.assertAlmostEqual(got[0], expected[0], places=3)
            self.assertAlmostEqual(got[1], expected[1], places=3)
        self.assertTrue(all(abs(abs(c.x_dir[0]) - math.cos(a)) < 1e-3 or abs(abs(c.x_dir[0]) - math.sin(a)) < 1e-3
                            for c in out.columns))


class Storeys(unittest.TestCase):
    def test_the_columns_go_down_through_every_storey(self):
        walls = box(8.0, 4.0)
        out = lay.generate([storey(walls, 0), storey(walls, 1), storey(walls, 2)],
                           st.strategy("equilibrio", "fiscalizado"))
        self.assertEqual(places(out, 0), places(out, 1))
        self.assertEqual(places(out, 1), places(out, 2))
        self.assertEqual((out.stacks, out.continuous), (6, 6))
        self.assertEqual({c.why for c in out.columns if c.storey < 2}, {"through"})
        self.assertEqual(len(out.beams), 18)

    def test_a_smaller_upper_storey_lands_on_the_walls_below(self):
        """The storey above is half the one below, its end wall over an inner wall of the ground floor: its
        columns come down inside that wall — none stands free in a room."""
        ground = box(10.0, 6.0) + [bd.Wall("I", (5, 0), (5, 6), 0.20)]
        upper = box(5.0, 6.0, prefix="u")
        out = lay.generate([storey(ground, 0), storey(upper, 1)], st.strategy("equilibrio", "fiscalizado"))
        self.assertEqual(codes(out, "error"), [])
        self.assertNotIn("free_standing", codes(out))
        for xy in places(out, 1):
            self.assertIn(xy, places(out, 0))
        self.assertEqual(out.stacks, out.continuous)

    def test_a_column_that_would_stand_free_in_a_room_below_is_said(self):
        ground = box(10.0, 6.0)
        room = bd.Room("r", "Sala", "estar", ((0.1, 0.1), (9.9, 0.1), (9.9, 5.9), (0.1, 5.9)))
        upper = box(5.0, 3.0, prefix="u")
        out = lay.generate([storey(ground, 0, [room]), storey(upper, 1)], st.strategy("grandes_vaos", "fiscalizado"))
        found = [c for c in out.conflicts if c.code == "free_standing"]
        self.assertEqual([c.xy for c in found], [(5.0, 3.0)])
        self.assertEqual(found[0].data["what"], "Sala")
        self.assertEqual(found[0].level, "warning")
        self.assertIn((5.0, 3.0), places(out, 0))
        self.assertEqual([c.state for c in out.columns if c.storey == 0 and c.xy == (5.0, 3.0)], [lay.ROOM])

    def test_no_column_comes_down_into_a_way_through(self):
        """Under the upper storey's corner there is a corridor: the column stops on the slab — an error said,
        with where — and is not put in the corridor."""
        ground = box(10.0, 6.0)
        hall = bd.Room("h", "Corredor", "circulacao", ((0.1, 0.1), (9.9, 0.1), (9.9, 5.9), (0.1, 5.9)))
        upper = box(5.0, 3.0, prefix="u")
        out = lay.generate([storey(ground, 0, [hall]), storey(upper, 1)], st.strategy("grandes_vaos", "fiscalizado"))
        planted = [c for c in out.conflicts if c.code == "planted"]
        self.assertEqual([(c.storey, c.xy, c.data["under"], c.data["what"]) for c in planted],
                         [(1, (5.0, 3.0), lay.CLEAR, "Corredor")])
        self.assertEqual(planted[0].level, "error")
        self.assertNotIn((5.0, 3.0), places(out, 0))
        self.assertIn((5.0, 3.0), places(out, 1))
        self.assertEqual(out.stacks - out.continuous, 1)

    def test_the_architect_may_open_or_close_a_room(self):
        ground = box(10.0, 6.0)
        upper = box(5.0, 3.0, prefix="u")
        outline = ((0.1, 0.1), (9.9, 0.1), (9.9, 5.9), (0.1, 5.9))
        plan = st.strategy("grandes_vaos", "fiscalizado")
        opened = lay.generate([storey(ground, 0, [bd.Room("h", "Átrio", "circulacao", outline, zone="allowed")]),
                               storey(upper, 1)], plan)
        self.assertNotIn("planted", codes(opened))
        closed = lay.generate([storey(ground, 0, [bd.Room("r", "Sala", "estar", outline, zone="forbidden")]),
                               storey(upper, 1)], plan)
        self.assertIn("planted", codes(closed))

    def test_a_place_over_a_room_is_left_for_one_over_a_wall(self):
        """Along the upper storey's wall, the middle column goes where a wall is under it — not at the even
        place, that would stand in the middle of the living room."""
        ground = box(12.0, 6.0) + [bd.Wall("I", (7, 0), (7, 6), 0.20)]
        room = bd.Room("r", "Sala", "estar", ((0.1, 0.1), (6.9, 0.1), (6.9, 5.9), (0.1, 5.9)))
        upper = [bd.Wall("uS", (0, 3), (12, 3), 0.20), bd.Wall("uE", (12, 3), (12, 6), 0.20),
                 bd.Wall("uN", (12, 6), (0, 6), 0.20), bd.Wall("uW", (0, 6), (0, 3), 0.20)]
        out = lay.generate([storey(ground, 0, [room]), storey(upper, 1)], st.strategy("grandes_vaos", "fiscalizado"))
        on_line = [x for x, y in places(out, 1) if y == 3.0]
        self.assertEqual(on_line, [0.0, 7.0, 12.0])
        self.assertNotIn("free_standing", codes(out))

    def test_a_zone_closed_by_the_architect(self):
        ground = box(10.0, 6.0)
        upper = box(5.0, 3.0, prefix="u")
        zone = bd.Zone("forbidden", ((4, 2), (6, 2), (6, 4), (4, 4)), 0)
        out = lay.generate([storey(ground, 0), storey(upper, 1)], st.strategy("grandes_vaos", "fiscalizado"),
                           zones=[zone])
        planted = [c for c in out.conflicts if c.code == "planted"]
        self.assertEqual([(c.xy, c.data["under"]) for c in planted], [((5.0, 3.0), lay.ZONE)])


class Continuity(unittest.TestCase):
    def test_columns_one_over_the_other(self):
        columns = [ct.Standing("a0", (0.0, 0.0), 0.0, 3.0), ct.Standing("a1", (0.0, 0.0), 3.0, 6.0),
                   ct.Standing("b0", (5.0, 0.0), 0.0, 3.0), ct.Standing("b1", (5.3, 0.0), 3.0, 6.0),
                   ct.Standing("c1", (9.0, 0.0), 3.0, 6.0)]
        found = {f.key: f for f in ct.check(columns)}
        self.assertEqual(sorted(found), ["b1", "c1"])
        self.assertEqual((found["b1"].code, found["b1"].level), ("offset", "warning"))
        self.assertAlmostEqual(found["b1"].data["distance"], 0.3)
        self.assertEqual((found["c1"].code, found["c1"].level), ("planted", "error"))

    def test_a_wall_under_holds_a_column(self):
        columns = [ct.Standing("c1", (2.0, 0.0), 3.0, 6.0), ct.Standing("a0", (9.0, 9.0), 0.0, 3.0)]
        walls = [ct.Under((0.0, 0.0), (4.0, 0.0), 0.20, 0.0, 3.0, True)]
        self.assertEqual(ct.check(columns, walls), [])
        partition = [ct.Under((0.0, 0.0), (4.0, 0.0), 0.20, 0.0, 3.0, False)]
        self.assertEqual([f.code for f in ct.check(columns, partition)], ["planted"])

    def test_nothing_to_say_of_the_lowest_ones(self):
        self.assertEqual(ct.check([ct.Standing("a", (0.0, 0.0), -3.0, 0.0), ct.Standing("b", (4.0, 0.0), 0.0, 3.0),
                                   ct.Standing("a1", (0.0, 0.0), 0.0, 3.0)])[0].key, "b")


if __name__ == "__main__":
    unittest.main()
