"""0.675 — AutoCotagem, step 2.1 (docs/ARQSYNTH_AUTOMATION_ROADMAP.md): the inside dimensions of every room, placed
by the program. A rectangular room as it always was; an L, a U and a T room measured where they are longest — the
whole width and the whole depth, each split at the inner corners —, the lines well clear of the walls; walls that
only touch at a corner (not joined) leave no false dimension there; a room with a wall askew still gets its two
strings inside it."""

import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

from shapely.geometry import LineString, Point  # noqa: E402

from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import auto_dims, bim, commands  # noqa: E402
from arqbim.model import dimensions as dims_model  # noqa: E402
from arqbim.model.document import Document  # noqa: E402

WALL = catalog.BY_KEY["parede_alv_15"]
SHAPES = {
    "rectangle": [(0, 0), (6, 0), (6, 4), (0, 4)],
    "L": [(0, 0), (8, 0), (8, 3), (4, 3), (4, 6), (0, 6)],
    "U": [(0, 0), (9, 0), (9, 6), (6, 6), (6, 3), (3, 3), (3, 6), (0, 6)],
    "T": [(0, 4), (3, 4), (3, 0), (6, 0), (6, 4), (9, 4), (9, 7), (0, 7)],
}
# width string, depth string (faces, 15 cm walls drawn on their axes), as placed
WANT = {
    "rectangle": ([5.85], [3.85]),
    "L": ([3.85, 4.0], [2.85, 3.0]),
    "U": ([2.85, 3.15, 2.85], [2.85, 3.0]),
    "T": ([3.0, 2.85, 3.0], [4.0, 2.85]),
}


def joined(name, wall=WALL):
    doc = Document()
    bim.add_wall_loop(doc, [np.array((x, y, 0.0)) for x, y in SHAPES[name]], wall)
    return doc


def touching(name):
    """The same plan with each wall drawn on its own: they meet at the corners without being joined."""
    doc = Document()
    pts = SHAPES[name]
    for a, b in zip(pts, pts[1:] + pts[:1]):
        bim.add_wall(doc, np.array((a[0], a[1], 0.0)), np.array((b[0], b[1], 0.0)), WALL)
    return doc


def strings(doc, dims):
    """[(direction (2,), [values along it], [the pieces' middles on the line])] of some dimensions, by string."""
    found = {}
    for d in dims:
        a, b = dims_model.ends(doc, d)
        way = np.asarray(d.direction, dtype=float)[:2]
        found.setdefault(d.chain, (way, [], []))
        found[d.chain][1].append((float(a[:2] @ way), round(abs(float((b - a)[:2] @ way)), 3)))
        found[d.chain][2].append(np.asarray(d.at, dtype=float)[:2])
    return [(way, [v for _s, v in sorted(values)], ats) for way, values, ats in found.values()]


def width_depth(doc, dims):
    out = {}
    for way, values, _ats in strings(doc, dims):
        out["width" if abs(way[0]) > abs(way[1]) else "depth"] = values
    return out.get("width"), out.get("depth")


def every(doc, **more):
    return auto_dims.interior(doc, doc.active_storey, None, "faces", "size", every=True, **more)


class EveryRoom(unittest.TestCase):
    def test_each_shape_measured_where_it_is_longest(self):
        for name, want in WANT.items():
            doc = joined(name)
            dims = every(doc)
            self.assertEqual(width_depth(doc, dims), want, name)
            self.assertEqual(len({d.chain for d in dims}), 2, name)
            self.assertEqual(len({d.tag for d in dims}), 1, name)

    def test_a_rectangular_room(self):
        doc = joined("rectangle")
        found = {("width" if abs(way[0]) > 0.5 else "depth"): ats for way, _v, ats in strings(doc, every(doc))}
        self.assertAlmostEqual(float(found["width"][0][1]), 0.075 + 0.75 * 3.85, places=3)   # (where it always was)
        # the depth's line no longer through the middle of the width, where its value is written: 30 % of the way
        self.assertAlmostEqual(float(found["depth"][0][0]), 0.075 + 0.3 * 5.85, places=3)

    def test_no_line_goes_through_another_value(self):
        for name in WANT:
            for scale, gap in ((100, 0.5), (50, 0.25)):
                doc = joined(name)
                found = strings(doc, every(doc, scale=scale))
                for way, _values, ats in found:
                    across = np.array((-way[1], way[0]))
                    line = float(ats[0] @ across)
                    for other, _v, others in found:
                        if other is way:
                            continue
                        for at in others:                   # (the middle of each piece of the other string)
                            self.assertGreaterEqual(abs(float(at @ across) - line), gap - 1e-6,
                                                    "{} 1:{} {} {}".format(name, scale, way, at))

    def test_a_narrow_room_keeps_the_line_as_far_as_it_can(self):
        doc = Document()                                    # (1,00 m inside: no place 50 cm from the width's value)
        bim.add_wall_loop(doc, [np.array((x, y, 0.0)) for x, y in ((0, 0), (1.15, 0), (1.15, 4), (0, 4))], WALL)
        found = strings(doc, every(doc))
        self.assertEqual(sorted(v for _w, values, _a in found for v in values), [1.0, 3.85])
        room = auto_dims.rooms(doc, doc.active_storey)[0]
        for _way, _values, ats in found:
            self.assertGreaterEqual(room.exterior.distance(Point(float(ats[0][0]), float(ats[0][1]))),
                                    auto_dims.CLEAR - 1e-6)

    def test_the_lines_keep_clear_of_the_walls(self):
        for name in WANT:
            doc = joined(name)
            room = auto_dims.rooms(doc, doc.active_storey)[0]
            for way, _values, ats in strings(doc, every(doc)):
                for at in ats:
                    q = Point(float(at[0]), float(at[1]))
                    self.assertTrue(room.contains(q), name)
                    self.assertGreaterEqual(room.exterior.distance(q), auto_dims.CLEAR - 1e-6,
                                            "{} {} {}".format(name, way, at))

    def test_the_whole_string_is_inside_the_room(self):
        for name in ("L", "U", "T"):
            doc = joined(name)
            room = auto_dims.rooms(doc, doc.active_storey)[0].buffer(0.01)
            for d in every(doc):
                a, b = dims_model.ends(doc, d)
                way = np.asarray(d.direction, dtype=float)[:2]
                across = np.array((-way[1], way[0]))
                at = np.asarray(d.at, dtype=float)[:2]          # (each end brought square onto the dimension's line)
                line = LineString([tuple(e[:2] + across * float((at - e[:2]) @ across)) for e in (a, b)])
                self.assertTrue(room.contains(line), "{} {}".format(name, list(line.coords)))

    def test_walls_that_only_touch_at_a_corner_leave_no_false_dimension(self):
        for name, want in WANT.items():
            doc = touching(name)
            rooms = auto_dims.rooms(doc, doc.active_storey)
            self.assertEqual(len(rooms), 1, name)
            self.assertEqual(len(rooms[0].exterior.coords) - 1, len(SHAPES[name]), name)    # (no notch's corners)
            self.assertEqual(width_depth(doc, every(doc)), want, name)

    def test_a_real_recess_is_not_taken_for_a_notch(self):
        doc = Document()                                    # (a 20 cm wall: a notch would be 10 cm; this one is 1 m)
        pts = [(0, 0), (6, 0), (6, 4), (4, 4), (4, 5), (3, 5), (3, 4), (0, 4)]
        bim.add_wall_loop(doc, [np.array((x, y, 0.0)) for x, y in pts], catalog.BY_KEY["parede_alv_20"])
        room = auto_dims.rooms(doc, doc.active_storey)[0]
        self.assertEqual(len(room.exterior.coords) - 1, 8)
        self.assertAlmostEqual(room.area, 5.8 * 3.8 + 0.8 * 1.0, places=2)

    def test_a_room_with_a_wall_askew(self):
        doc = Document()
        bim.add_wall_loop(doc, [np.array((x, y, 0.0)) for x, y in ((0, 0), (4, 0), (6.5, 7), (0, 7))],
                          catalog.BY_KEY["parede_alv_20"])
        room = auto_dims.rooms(doc, doc.active_storey)[0]
        dims = every(doc)
        self.assertEqual(len({d.chain for d in dims}), 2)
        for d in dims:
            self.assertTrue(room.contains(Point(float(d.at[0]), float(d.at[1]))))

    def test_two_rooms_each_its_own(self):
        doc = joined("rectangle")
        walls = [e.GlobalId for e in doc.ifc.file.by_type("IfcWall")]
        self.assertEqual(len(walls), 4)
        bim.add_wall(doc, np.array((2.0, 0.0, 0.0)), np.array((2.0, 4.0, 0.0)), WALL)      # (a wall across it)
        dims = every(doc)
        self.assertEqual(len({d.tag for d in dims}), 2)
        self.assertEqual(len({d.chain for d in dims}), 4)
        values = sorted(v for _w, found, _a in strings(doc, dims) for v in found)
        self.assertEqual(values, [1.85, 3.85, 3.85, 3.85])

    def test_the_point_clicked_still_decides_for_one_room(self):
        doc = joined("L")                                   # (the tool with the mouse: through the point, as before)
        dims = auto_dims.interior(doc, doc.active_storey, (2.0, 5.0), "faces", "size")
        width, depth = width_depth(doc, dims)
        self.assertEqual((width, depth), ([3.85], [2.85, 3.0]))
        self.assertTrue(all(abs(float(d.at[1]) - 5.0) < 1e-6 for d in dims if abs(d.direction[0]) > 0.5))


class Command(unittest.TestCase):
    def test_the_command_places_them_and_run_again_does_not_double(self):
        doc = joined("L")
        first = commands.run(doc, "doc.dimensions.interior", {})
        self.assertEqual((first.ok, first.data["dimensions"], first.data["rooms"], len(first.created)),
                         (True, 4, 1, 2))
        self.assertEqual(width_depth(doc, doc.dimensions), WANT["L"])
        placed = list(doc.dimensions)
        again = commands.run(doc, "doc.dimensions.interior", {})
        self.assertEqual((len(doc.dimensions), again.removed, again.created), (4, [], []))   # (0.676: left as they are)
        self.assertTrue(all(a is b for a, b in zip(placed, doc.dimensions)))
        self.assertEqual(width_depth(doc, doc.dimensions), WANT["L"])

    def test_only_one_direction(self):
        doc = joined("T")
        commands.run(doc, "doc.dimensions.interior", {"directions": "width"})
        self.assertEqual(width_depth(doc, doc.dimensions), (WANT["T"][0], None))


if __name__ == "__main__":
    unittest.main()
