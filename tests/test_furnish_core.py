"""0.677 — AutoFurnishing's geometry (docs/ARQSYNTH_AUTOFURNISHING.md), with rooms given as plain outlines so every
result can be checked by hand: what an object needs round it (envelopes), a room's sides and the zones of its doors
and windows, the ways through it with a width (the Spatial Flow Engine), the one test of whether a thing may stand
somewhere, and the arrangement of bedrooms. On a project: tests/test_furnish_doc.py."""

import json
import math
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shapely.geometry import Point, Polygon, box  # noqa: E402

from arqbim.core.furnish import check as checks  # noqa: E402
from arqbim.core.furnish import envelopes as env  # noqa: E402
from arqbim.core.furnish import flow as flows  # noqa: E402
from arqbim.core.furnish import kitchen, layout, objects, programs, scene  # noqa: E402
from arqbim.core.furnish.room import Item, Opening, Room, rectangle  # noqa: E402

LIB = objects.own()
PROGRAMMES = programs.own(LIB)
ADULT = objects.PROFILES["adulto"]


def room(width=4.0, depth=3.5, door=(0.3, 0.8), window=(1.2, 1.4), sill=1.0, items=(), outline=None, swing="in",
         hinge="a", use="quarto", name="Quarto", doors=None):
    """A room 0…width × 0…depth (or `outline`), a door in its south side from door[0], door[1] wide, a window in its
    north side."""
    openings = []
    for d0, dw in ([door] if door else []) + list(doors or ()):
        a, b = (d0, 0.0), (d0 + dw, 0.0)
        openings.append(Opening("door", "porta{}".format(len(openings)), a, b, swing=swing,
                                hinge={"a": a, "b": b, None: None}[hinge]))
    if window:
        openings.append(Opening("window", "janela", (window[0] + window[1], depth), (window[0], depth), sill=sill,
                                head=sill + 1.2))
    return Room("r", outline or [(0, 0), (width, 0), (width, depth), (0, depth)], name=name, use=use,
                openings=openings, items=list(items))


def piece(key, x, y, angle=0.0, ident=None, width=None):
    """A piece of the library standing at (x, y), as something already in a room."""
    obj = LIB.get(key)
    w, d, h = obj.sized(width)
    ring = list(rectangle(x, y, angle, -w / 2, -d / 2, w / 2, d / 2).exterior.coords[:-1])
    return Item(ident or key, ring, height=h, piece=key, x=x, y=y, angle=angle, size=(w, d, h), name=obj.names[0])


def thing(ring, height=1.0, ident="coisa", base=0.0):
    return Item(ident, list(ring), height=height, base=base, name=ident)


def arrange(r, programme=None, profile=ADULT, objective="balanced"):
    sc = scene.Scene(r, LIB, profile)
    prog = programme or programs.for_room(r.use, r.name, r.area, programmes=PROGRAMMES)[0]
    return sc, layout.arrange(sc, prog, objective)


def bodies(lay):
    return [(s.key, label, poly, h) for s in lay.placed for poly, h, _light, label in s.bodies]


def units(lay):
    return {s.key: s for s in lay.placed}


class Envelopes(unittest.TestCase):
    def test_each_side_of_a_footprint(self):
        e = env.Envelope
        self.assertEqual(e(env.USE, "front", 0.7).rect(2.0, 0.6), (-1.0, -1.0, 1.0, -0.3))
        self.assertEqual(e(env.USE, "back", 0.5).rect(2.0, 0.6), (-1.0, 0.3, 1.0, 0.8))
        for got, want in zip(e(env.USE, "left", 0.6, trim=0.45).rect(1.7, 2.1), (-1.45, -1.05, -0.85, 0.6)):
            self.assertAlmostEqual(got, want)
        self.assertEqual(e(env.USE, "right", 0.6).rect(1.7, 2.1), (0.85, -1.05, 1.45, 1.05))

    def test_what_may_lie_over_what(self):
        self.assertEqual(env.together(env.PHYSICAL, env.PHYSICAL), env.NEVER)
        self.assertEqual(env.together(env.USE, env.PHYSICAL), env.NEVER)        # (either way round)
        self.assertEqual(env.together(env.PHYSICAL, env.DOOR_SWING), env.NEVER)
        self.assertEqual(env.together(env.USE, env.USE), env.OK)                # (not used at the same time)
        self.assertEqual(env.together(env.USE, env.DOOR_SWING), env.OK)
        self.assertEqual(env.together(env.MOVE, env.MOVE), env.AVOID)

    def test_a_body_in_front_of_a_window_by_its_height(self):
        self.assertEqual(env.over_window(2.40, 1.00), env.NEVER)                # (a wardrobe)
        self.assertEqual(env.over_window(0.75, 1.00), env.AVOID)                # (a desk under a high sill)
        self.assertEqual(env.over_window(0.75, 0.40), env.NEVER)                # (…under a low one)
        self.assertEqual(env.over_window(0.85, 0.40, light=True), env.OK)       # (a chair)


class Objects(unittest.TestCase):
    def test_every_piece_the_program_draws_has_its_data(self):
        from arqbim.core import loose_furniture
        for key, (_group, _ptype, _names, sizes) in loose_furniture.PIECES.items():
            found = LIB.of_piece("loose", key)
            self.assertIsNotNone(found, key)
            self.assertEqual(found.size, sizes, key)                            # (its real sizes, not others)
        self.assertEqual(LIB.get("roupeiro").maker, "cabinet")

    def test_only_the_widths_its_family_allows(self):
        wardrobe = LIB.get("roupeiro")
        self.assertEqual(wardrobe.sized(1.5), (1.5, 0.6, 2.4))
        with self.assertRaises(ValueError):
            wardrobe.sized(1.37)                                                # (never stretched to fit)
        with self.assertRaises(ValueError):
            LIB.get("cama_casal").sized(1.5)

    def test_the_users_own_objects_from_a_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "objetos.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"objects": [
                    {"key": "cama_casal", "modes": [[{"kind": "use", "side": "left", "depth": 0.8},
                                                     {"kind": "use", "side": "right", "depth": 0.8}]]},
                    {"key": "comoda", "maker": "loose", "piece": "movel_tv", "category": "chest",
                     "names": ["Cómoda", "Chest of drawers"], "size": [1.2, 0.5, 0.9],
                     "modes": [[{"kind": "movement", "side": "front", "depth": 0.5, "label": "gavetas"}]]},
                    {"key": "torto", "maker": "loose", "piece": "x", "category": "x", "names": ["x"],
                     "size": [0.0, 1, 1]},
                    {"maker": "loose"}]}, f)
            found, wrong = objects.read(path)
        self.assertEqual([e.depth for e in found.get("cama_casal").envelopes()], [0.8, 0.8])
        self.assertEqual(found.get("cama_casal").size, (1.70, 2.10, 0.95))      # (what the file does not say stays)
        self.assertEqual((found.get("comoda").category, found.get("comoda").envelopes()[0].kind),
                         ("chest", env.MOVE))
        self.assertEqual((found.get("torto"), len(wrong)), (None, 2))           # (said, and the rest stands)
        self.assertEqual(objects.read(os.path.join(tempfile.gettempdir(), "nao_existe_677.json"))[1], [])


class Rooms(unittest.TestCase):
    def test_the_sides_of_a_rectangle_and_of_an_l(self):
        sides = room().sides()
        self.assertEqual([round(s.length, 2) for s in sides], [4.0, 3.5, 4.0, 3.5])
        self.assertEqual([tuple(round(float(v), 2) for v in s.inward) for s in sides],
                         [(0.0, 1.0), (-1.0, 0.0), (0.0, -1.0), (1.0, 0.0)])
        ell = room(outline=[(0, 0), (5, 0), (5, 3), (2.5, 3), (2.5, 5), (0, 5)], window=None)
        self.assertEqual([round(s.length, 2) for s in ell.sides()], [5.0, 3.0, 2.5, 2.0, 2.5, 5.0])

    def test_points_in_a_line_are_one_side_and_short_facets_none(self):
        split = room(outline=[(0, 0), (2, 0), (4, 0), (4, 3.5), (0, 3.5)], window=None)
        self.assertEqual([round(s.length, 2) for s in split.sides()], [4.0, 3.5, 4.0, 3.5])
        arc = [(4.0 + 1.5 * math.sin(math.radians(a)), 1.75 - 1.5 * math.cos(math.radians(a)))
               for a in range(0, 181, 10)]                                      # (a bow of 26 cm facets)
        bow = room(outline=[(0, 0), (4, 0)] + arc + [(4, 3.5), (0, 3.5)], window=None)
        self.assertEqual([round(s.length, 2) for s in bow.sides()], [4.0, 4.0, 3.5])

    def test_a_door_keeps_what_its_leaf_sweeps_and_the_way_up_to_it(self):
        zones = {z.kind: z.polygon for z in room(window=None).zones(ADULT)}
        self.assertEqual(sorted(zones), [env.DOOR_APPROACH, env.DOOR_SWING])
        self.assertAlmostEqual(zones[env.DOOR_APPROACH].area, 0.8 * 0.8, places=6)
        quarter = math.pi * 0.8 ** 2 / 4.0
        self.assertTrue(quarter * 0.98 < zones[env.DOOR_SWING].area <= quarter)  # (in 8 straight pieces)
        self.assertTrue(zones[env.DOOR_SWING].contains(Polygon([(0.31, 0.01), (0.5, 0.01), (0.31, 0.7)])))
        self.assertFalse(zones[env.DOOR_SWING].intersects(box(1.0, 0.6, 1.1, 0.8)))   # (the far corner: not swept)

    def test_how_a_door_opens(self):
        def swing(**how):
            found = [z.polygon for z in room(window=None, **how).zones(ADULT) if z.kind == env.DOOR_SWING]
            return found[0].area if found else 0.0
        one = math.pi * 0.64 / 4.0
        self.assertEqual((swing(swing="out"), swing(swing="slide")), (0.0, 0.0))
        self.assertAlmostEqual(swing(hinge="b"), swing(hinge="a"), places=6)
        self.assertTrue(one < swing(swing="unknown", hinge=None) < 0.64)        # (both quarter circles it may be)
        self.assertAlmostEqual(swing(hinge=None), 2 * math.pi * 0.16 / 4.0, delta=0.01)   # (two leaves of 40 cm)

    def test_a_window_keeps_its_front_with_its_sill(self):
        (zone,) = [z for z in room(door=None).zones(ADULT) if z.kind == env.WINDOW]
        self.assertEqual([round(v, 2) for v in zone.polygon.bounds], [1.2, 3.0, 2.6, 3.5])
        self.assertEqual((zone.opening.sill, zone.opening.head), (1.0, 2.2))


class Ways(unittest.TestCase):
    """Two cupboards across a 4 × 3 room leave a gap between them; a door's approach on one side, a place on the
    other."""

    def scene(self, gap):
        left = box(0.0, 1.2, 2.0 - gap / 2.0, 1.8)
        right = box(2.0 + gap / 2.0, 1.2, 4.0, 1.8)
        return flows.free_floor(box(0, 0, 4, 3), [left, right]), box(0.3, 0.0, 1.1, 0.8), box(3.0, 2.4, 4.0, 3.0)

    def test_a_way_needs_its_width(self):
        free, door, place = self.scene(0.70)
        self.assertTrue(flows.joined(free, 0.60, door, place))
        self.assertTrue(flows.joined(free, 0.70, door, place))                  # (exactly as wide as asked: a way)
        self.assertFalse(flows.joined(free, 0.80, door, place))
        self.assertAlmostEqual(flows.throat(free, door, place), 0.70, delta=0.011)

    def test_a_way_of_no_width_is_not_a_way(self):
        free, door, place = self.scene(0.02)
        self.assertFalse(flows.joined(free, 0.30, door, place))
        self.assertEqual(flows.throat(free, door, place), 0.0)
        shut = flows.free_floor(box(0, 0, 4, 3), [box(0.0, 1.2, 4.0, 1.8)])
        self.assertEqual(flows.throat(shut, door, place), 0.0)

    def test_nothing_in_the_way(self):
        free, door, place = flows.free_floor(box(0, 0, 4, 3), []), box(0.3, 0, 1.1, 0.8), box(3, 2.4, 4, 3)
        self.assertEqual(flows.throat(free, door, place), flows.MOST)

    def test_round_a_corner_the_way_keeps_its_width(self):
        # a wall of cupboards from the west leaves 0,75 m at the east wall: the way goes round its end
        free = flows.free_floor(box(0, 0, 4, 3), [box(0.0, 1.2, 3.25, 1.8)])
        door, place = box(0.3, 0.0, 1.1, 0.8), box(0.0, 2.4, 1.0, 3.0)
        self.assertAlmostEqual(flows.throat(free, door, place), 0.75, delta=0.011)

    def test_room_to_turn(self):
        free, door, _place = self.scene(0.95)
        self.assertTrue(flows.turning(free, 1.20, 0.90, door))                  # (the 1,20 m this side of them)
        self.assertFalse(flows.turning(free, 1.50, 0.90, door))                 # (no circle of 1,50 m anywhere)
        open_floor = flows.free_floor(box(0, 0, 4, 3), [])
        self.assertTrue(flows.turning(open_floor, 1.50, 0.90, door))


class MayItStand(unittest.TestCase):
    def refuses(self, r, unit, x, y, angle, others=()):
        sc = scene.Scene(r, LIB, ADULT)
        found = sc.standing(unit, x, y, angle)
        return sc.refuses(found, sc.fixed + list(others)), found

    def test_each_reason(self):
        wardrobe = programs.wardrobe(LIB, 1.0)
        r = room()
        # its back to the east wall (angle 270: its +y to the east), clear of everything
        self.assertEqual(self.refuses(r, wardrobe, 3.7, 1.75, 270.0)[0], None)
        self.assertEqual(self.refuses(r, wardrobe, 3.9, 1.75, 270.0)[0], scene.OUTSIDE)     # (20 cm into the wall)
        self.assertEqual(self.refuses(r, wardrobe, 0.8, 0.3, 180.0)[0], scene.DOOR)         # (in the swing)
        self.assertEqual(self.refuses(r, wardrobe, 1.9, 3.2, 0.0)[0], scene.WINDOW)         # (taller than the sill)
        self.assertEqual(self.refuses(r, wardrobe, 0.3, 1.75, 270.0)[0], scene.USE_OUTSIDE)  # (its doors to the wall)

    def test_against_what_is_already_there(self):
        wardrobe = programs.wardrobe(LIB, 1.0)
        bed = piece("cama_casal", 2.95, 1.75, 270.0)        # (its head to the east wall)
        r = room(items=[bed], window=None)
        self.assertEqual(self.refuses(r, wardrobe, 3.0, 1.75, 270.0)[0], scene.COLLIDES)
        # in the strip one gets into the bed from (60 cm along its side): not over the bed, in its use
        self.assertEqual(self.refuses(r, wardrobe, 2.6, 3.2, 0.0)[0], scene.BLOCKS_USE)
        # a wardrobe whose doors would open onto a chest
        chest = thing(box(2.8, 1.3, 3.3, 2.2).exterior.coords[:-1], 0.9)
        self.assertEqual(self.refuses(room(items=[chest]), wardrobe, 3.7, 1.75, 270.0)[0], scene.USE_BLOCKED)

    def test_a_low_piece_under_a_high_sill_counts_against_not_out(self):
        desk = programs.single(LIB, "secretaria")
        why, found = self.refuses(room(), desk, 1.9, 3.2, 0.0)
        self.assertEqual((why, [c for c, _l, _s in found.soft]), (None, [scene.WINDOW]))
        self.assertEqual(self.refuses(room(sill=0.4), desk, 1.9, 3.2, 0.0)[0], scene.WINDOW)

    def test_a_chair_may_stand_where_a_desk_is_used_from(self):
        desk = piece("secretaria", 3.7, 1.75, 270.0)
        chair = programs.single(LIB, "cadeira", wall="free")
        self.assertEqual(self.refuses(room(items=[desk]), chair, 3.1, 1.75, 90.0)[0], None)
        stool = thing(box(2.9, 1.5, 3.3, 2.0).exterior.coords[:-1], 0.5)       # (something that is not light)
        report = checks.check(scene.Scene(room(items=[desk, stool]), LIB, ADULT))
        self.assertIn(scene.USE_BLOCKED, [i.code for i in report.hard()])

    def test_what_is_off_the_floor_is_not_in_the_way(self):
        high = thing(box(3.6, 1.2, 4.0, 2.3).exterior.coords[:-1], 2.2, base=1.95)     # (a wall unit)
        low = thing(box(3.6, 1.2, 4.0, 2.3).exterior.coords[:-1], 2.2, base=0.9)
        wardrobe = programs.wardrobe(LIB, 1.0)
        self.assertEqual(self.refuses(room(items=[high]), wardrobe, 3.7, 1.75, 270.0)[0], None)
        self.assertEqual(self.refuses(room(items=[low]), wardrobe, 3.7, 1.75, 270.0)[0], scene.COLLIDES)


class Bedrooms(unittest.TestCase):
    def assert_works(self, sc, lay):
        """An arrangement geometrically right: every body in the room, off the doors' zones, none over another,
        none tall in front of a window, every needed use space in the room and free, every way there."""
        things = sc.fixed + lay.placed
        for s in lay.placed:
            self.assertIsNone(sc.refuses(s, things), s.key)
        for key, label, poly, height in bodies(lay):
            self.assertLess(poly.difference(sc.floor.buffer(0.006)).area, 1e-6, label)
            for zone, _o in sc.swings:
                self.assertLess(poly.intersection(zone).area, 1.1e-3, label)
        self.assertIsNone(sc.cut(things))
        for a in range(len(lay.placed)):
            for b in range(a + 1, len(lay.placed)):
                for pa, _h, _l, _n in lay.placed[a].bodies:
                    for pb, _h2, _l2, _n2 in lay.placed[b].bodies:
                        self.assertLess(pa.intersection(pb).area, 1.1e-3)

    def test_a_double_bedroom(self):
        sc, result = arrange(room())
        self.assertEqual(result.programme.key, "quarto_casal")
        best = result.layouts[0]
        self.assert_works(sc, best)
        found = units(best)
        self.assertEqual((found["cama"].unit.key, found["roupeiro"].unit.key), ("cama_casal+2", "roupeiro_200"))
        # the bed's head against the east wall — not the door's, not the window's —, in its middle
        self.assertEqual((found["cama"].side, found["cama"].angle), (1, 270.0))
        self.assertAlmostEqual(found["cama"].y, 1.75, places=2)
        self.assertGreaterEqual(best.metrics["throat"], ADULT.passage)
        self.assertTrue(0.0 < best.score <= 1.0)
        self.assertEqual(sorted(k for k, _v, _w, _d in best.criteria),
                         ["circulation", "extras", "free", "places", "wanted", "windows"])

    def test_the_same_room_the_same_arrangement(self):
        def told():
            _sc, result = arrange(room())
            return [[(s.key, s.unit.key, s.side, round(s.x, 4), round(s.y, 4), s.angle) for s in lay.placed] +
                    [lay.score] for lay in result.layouts]
        self.assertEqual(told(), told())

    def test_the_other_arrangements_are_different_ones(self):
        _sc, result = arrange(room())
        self.assertGreaterEqual(len(result.layouts), 2)
        seen = {tuple((s.key, s.side) for s in lay.placed) for lay in result.layouts}
        self.assertEqual(len(seen), len(result.layouts))
        self.assertEqual([lay.score for lay in result.layouts], sorted((lay.score for lay in result.layouts),
                                                                       reverse=True))

    def test_a_single_bedroom_its_bed_in_the_corner(self):
        r = room(2.6, 3.2, window=(0.6, 1.2), name="Quarto")
        sc, result = arrange(r)
        self.assertEqual(result.programme.key, "quarto_individual")            # (by its area: 8,3 m²)
        best = result.layouts[0]
        self.assert_works(sc, best)
        bed = units(best)["cama"]
        self.assertFalse([c for c, _l, _s in bed.soft if c == layout.DEAD])     # (no strip of no use beside it)
        self.assertIn("roupeiro", units(best))

    def test_by_its_name_whatever_its_area(self):
        self.assertEqual(programs.for_room("quarto", "Quarto de casal", 8.0)[0].key, "quarto_casal")
        self.assertEqual(programs.for_room("quarto", "Quarto individual", 20.0)[0].key, "quarto_individual")
        self.assertEqual(programs.for_room("quarto", "Quarto 2", 10.5)[0].key, "quarto_casal")
        self.assertEqual(programs.for_room("quarto", "Quarto 2", 10.4)[0].key, "quarto_individual")
        self.assertEqual(programs.for_room("quarto", "Quarto", 30.0, "individual")[1], "asked")
        self.assertEqual(programs.for_room("garagem", "Garagem", 18.0), (None, "none"))

    def test_an_l_shaped_bedroom(self):
        ell = room(outline=[(0, 0), (5, 0), (5, 3), (2.5, 3), (2.5, 5), (0, 5)], window=None)
        ell.openings.append(Opening("window", "janela", (1.9, 5.0), (0.6, 5.0), sill=1.0, head=2.2))
        sc, result = arrange(ell)
        best = result.layouts[0]
        self.assert_works(sc, best)
        self.assertEqual(best.skipped, [])                                      # (room for the desk too)

    def test_a_wall_at_an_angle(self):
        skew = room(outline=[(0, 0), (4.5, 0), (3.6, 3.6), (0, 3.6)], window=None)
        sc, result = arrange(skew)
        best = result.layouts[0]
        self.assert_works(sc, best)
        for s in best.placed:                                                   # (each square to its own wall)
            side = sc.sides[s.side]
            self.assertAlmostEqual(s.angle, math.degrees(math.atan2(side.inward[0], -side.inward[1])) % 360.0)

    def test_a_curved_wall_nothing_against_it_nothing_through_it(self):
        arc = [(4.0 + 1.2 * math.sin(math.radians(a)), 1.75 - 1.75 * math.cos(math.radians(a)))
               for a in range(0, 181, 10)]
        bow = room(outline=[(0, 0), (4, 0)] + arc[1:-1] + [(4, 3.5), (0, 3.5)])
        sc, result = arrange(bow)
        best = result.layouts[0]
        self.assert_works(sc, best)
        self.assertTrue(all(sc.sides[s.side].length >= 3.4 for s in best.placed))

    def test_two_doors_stay_joined_and_two_windows_stay_clear(self):
        r = room(4.4, 3.6, doors=[(3.3, 0.8)], window=(0.5, 1.2))
        r.openings.append(Opening("window", "janela2", (3.9, 3.6), (2.7, 3.6), sill=1.0, head=2.2))
        sc, result = arrange(r)
        best = result.layouts[0]
        self.assert_works(sc, best)
        free = sc.free(sc.fixed + best.placed)
        self.assertTrue(flows.joined(free, ADULT.passage, sc.approaches[0], sc.approaches[1]))
        for zone, _o in sc.windows:
            for _key, label, poly, height in bodies(best):
                if height > 1.0:
                    self.assertLess(poly.intersection(zone).area, 1.1e-3, label)

    def test_a_sliding_door_frees_the_floor_a_leaf_would_sweep(self):
        wide = room(4.0, 3.5, door=(0.3, 1.4), swing="in")                      # (a leaf of 1,40 m sweeps far)
        slide = room(4.0, 3.5, door=(0.3, 1.4), swing="slide")
        wardrobe = programs.wardrobe(LIB, 1.0)
        spot = (0.3, 1.5, 90.0)                                                 # (on the west wall, 1 m in)
        a = scene.Scene(wide, LIB, ADULT)
        b = scene.Scene(slide, LIB, ADULT)
        self.assertEqual(a.refuses(a.standing(wardrobe, *spot), []), scene.DOOR)
        self.assertEqual(b.refuses(b.standing(wardrobe, *spot), []), None)

    def test_what_is_already_there_stays_and_counts(self):
        bed = piece("cama_casal", 2.95, 1.75, 270.0, "a_minha_cama")
        sc, result = arrange(room(items=[bed]))
        best = result.layouts[0]
        self.assertEqual([n.slot for n, _k in result.satisfied], ["cama"])
        self.assertNotIn("cama", units(best))                                   # (no second bed)
        self.assertIn("roupeiro", units(best))
        self.assert_works(sc, best)
        for _key, label, poly, _h in bodies(best):                              # (nor anything over it or its use)
            self.assertLess(poly.intersection(Polygon(bed.ring)).area, 1.1e-3, label)

    def test_a_room_too_small_says_what_has_no_place(self):
        sc, result = arrange(room(2.2, 2.3, window=(0.5, 1.0)), PROGRAMMES["quarto_casal"])
        self.assertTrue(result.layouts)                                         # (what does fit is placed)
        best = result.layouts[0]
        self.assertIn("cama", [n.slot for n in best.skipped])                   # (a double bed with its sides free
        missing = {m.need.slot: m for m in result.missing}                      # needs 2,90 m across: there is 2,20)
        self.assertGreater(sum(missing["cama"].reasons.values()), 0)
        self.assertTrue(set(missing["cama"].reasons) <= set(scene.REASONS))
        self.assertFalse(missing["cama"].alone)
        self.assert_works(sc, best)

    def test_the_free_floor_objective_leaves_the_optional_out(self):
        _sc, balanced = arrange(room(5.0, 4.0, window=(1.5, 1.4)))
        _sc2, free = arrange(room(5.0, 4.0, window=(1.5, 1.4)), objective="free")
        self.assertIn("secretaria", units(balanced.layouts[0]))
        self.assertNotIn("secretaria", units(free.layouts[0]))
        self.assertGreater(free.layouts[0].metrics["free_area"], balanced.layouts[0].metrics["free_area"])

    def test_a_wheelchairs_profile_asks_for_more(self):
        chair = objects.PROFILES["cadeira_rodas"]
        sc, result = arrange(room(4.6, 4.0, window=(1.5, 1.4)), profile=chair)
        best = result.layouts[0]
        self.assert_works(sc, best)
        self.assertGreaterEqual(best.metrics["throat"], 0.90)
        free = sc.free(sc.fixed + best.placed)
        self.assertTrue(flows.turning(free, 1.50, 0.90, sc.approaches[0]))
        _sc, small = arrange(room(3.0, 3.0, window=(0.9, 1.2)), PROGRAMMES["quarto_casal"], profile=chair)
        self.assertTrue(not small.layouts or small.layouts[0].skipped)          # (it says so: nothing is shrunk)


class TheUsersProgrammes(unittest.TestCase):
    """Programmes described in a file (no code): another bedroom by its name, a use the program has none for."""

    DATA = {"programmes": [
        {"key": "quarto_hospedes", "names": ["Quarto de hóspedes", "Guest room"], "use": "quarto",
         "match": ["hóspedes"],
         "needs": [{"slot": "cama", "names": ["Cama", "Bed"],
                    "units": [{"kind": "bed", "object": "cama_solteiro", "tables": "left",
                               "prefs": [["not_door_wall", 1.0], ["corner", 0.6]]},
                              {"kind": "bed", "object": "cama_solteiro", "tables": "none", "use": "left"}]},
                   {"slot": "roupeiro", "role": "recommended", "units": [{"kind": "wardrobe", "width": 1.2}]},
                   {"slot": "estante", "role": "optional",
                    "units": [{"kind": "single", "object": "estante", "prefs": [["corner", 1.0]]}]}]},
        {"key": "sala", "names": ["Sala de estar", "Living room"], "use": "estar",
         "needs": [{"slot": "sofa", "units": [{"object": "sofa_3", "prefs": [["long_wall", 1.0]]},
                                              {"object": "sofa_2"}]},
                   {"slot": "tv", "role": "recommended", "units": [{"object": "movel_tv"}]}]},
        {"key": "torto1", "use": "quarto", "needs": [{"slot": "x", "units": [{"object": "nao_existe"}]}]},
        {"key": "torto2", "use": "quarto", "needs": [{"slot": "x", "units": [{"kind": "wardrobe", "width": 1.37}]}]},
        {"key": "torto3", "use": "quarto",
         "needs": [{"slot": "x", "units": [{"object": "estante", "prefs": [["ao_sol", 1.0]]}]}]},
        {"key": "torto4", "use": "quarto", "needs": []},
        {"names": ["sem chave"]}]}

    def test_read_over_the_programs_own(self):
        found, wrong = programs.from_dict(self.DATA, LIB)
        self.assertEqual(sorted(found), ["cozinha", "cozinha_refeicoes", "escritorio", "is_banho", "is_servico",
                                         "quarto_casal", "quarto_hospedes",
                                         "quarto_individual", "sala", "sala_comum", "sala_estar", "sala_jantar"])
        self.assertEqual(len(wrong), 5)                                         # (each said; the others stand)
        guest = found["quarto_hospedes"]
        self.assertEqual([(n.slot, n.role, n.category, len(n.units)) for n in guest.needs],
                         [("cama", "programme", "bed", 2), ("roupeiro", "recommended", "wardrobe", 1),
                          ("estante", "optional", "shelf", 1)])
        self.assertEqual(programs.read(os.path.join(tempfile.gettempdir(), "nao_existe_677.json"), LIB)[1], [])

    def test_a_room_called_so_gets_it_and_a_new_use_has_its_programme(self):
        found, _wrong = programs.from_dict(self.DATA, LIB)
        self.assertEqual(programs.for_room("quarto", "Quarto de hóspedes", 14.0, programmes=found),
                         (found["quarto_hospedes"], "name"))
        self.assertEqual(programs.for_room("quarto", "Quarto 1", 14.0, programmes=found)[0].key, "quarto_casal")
        self.assertEqual(programs.for_room("estar", "Sala", 20.0, programmes=found), (found["sala"], "use"))
        self.assertEqual(programs.for_room("estar", "Sala", 20.0)[0].key, "sala_comum")     # (0.678: the program's)
        self.assertEqual(programs.for_room("lavandaria", "Lavandaria", 6.0), (None, "none"))  # (it has none yet)

    def test_they_are_arranged_as_the_programs_own(self):
        found, _wrong = programs.from_dict(self.DATA, LIB)
        checker = Bedrooms("assert_works")
        sc, result = arrange(room(3.0, 3.4, window=(0.9, 1.2), name="Quarto de hóspedes"),
                             found["quarto_hospedes"])
        best = result.layouts[0]
        checker.assert_works(sc, best)
        self.assertEqual(units(best)["cama"].unit.key, "cama_solteiro+1e")
        self.assertIn("roupeiro", units(best))
        sc, result = arrange(room(5.0, 4.0, window=(1.5, 1.4), use="estar", name="Sala"), found["sala"])
        best = result.layouts[0]
        checker.assert_works(sc, best)
        self.assertEqual(sorted(units(best)), ["sofa", "tv"])


class LivingAndDining(unittest.TestCase):
    """0.678 — the living room (a sofa with its coffee table, the TV in front of it, an armchair at the table's
    end) and the dining table with its chairs."""

    works = Bedrooms("assert_works").assert_works

    def pieces(self, lay):
        """{part slot: (object key, x, y, angle, (w, d, h))} of an arrangement — each piece where it is made."""
        out = {}
        for s in lay.placed:
            for part, obj, (x, y), angle, size in s.unit.places(LIB, s.x, s.y, s.angle):
                out[part.slot if len(s.unit.parts) > 1 or part.slot != obj.key else s.key] = (obj.key, x, y, angle,
                                                                                              size)
        return out

    def test_which_programme(self):
        def of(use, name, area, **more):
            found, why = programs.for_room(use, name, area, **more)
            return (found.key if found else None, why)
        self.assertEqual(of("estar", "Sala", 17.9), ("sala_estar", "use"))
        self.assertEqual(of("estar", "Sala", 18.0), ("sala_comum", "area"))
        self.assertEqual(of("estar", "Sala", 30.0, dining_elsewhere=True), ("sala_estar", "use"))
        self.assertEqual(of("estar", "Sala de estar e jantar", 14.0, dining_elsewhere=True), ("sala_comum", "name"))
        self.assertEqual(of("refeicoes", "Sala de jantar", 12.0), ("sala_jantar", "use"))
        self.assertEqual(of("refeicoes", "Refeitório", 80.0), (None, "none"))       # (a canteen: none yet)

    def test_a_dining_set_is_a_table_with_its_chairs_tucked_under(self):
        six = programs.dining(LIB, "mesa_jantar_6")
        self.assertEqual((six.key, six.wall, len(six.parts)), ("mesa_jantar_6+6", "free", 7))
        places = {part.slot: (x, y, angle) for part, _o, (x, y), angle, _s in six.places(LIB, 0.0, 0.0, 0.0)}
        tx, ty, _a = places["mesa"]
        # at each long side two chairs 15 cm under the table (0,90 deep: its edge at 0,45; a chair 0,50 deep)
        for slot, side, facing in (("cadeira_f1", -1, 180.0), ("cadeira_f2", -1, 180.0), ("cadeira_t1", 1, 0.0),
                                   ("cadeira_t2", 1, 0.0)):
            x, y, angle = places[slot]
            self.assertAlmostEqual(y - ty, side * (0.45 + 0.25 - 0.15))
            self.assertAlmostEqual(abs(x - tx), 0.45)
            self.assertEqual(angle, facing)                 # (turned to the table)
        self.assertAlmostEqual(places["cadeira_e"][0] - tx, -(0.90 + 0.25 - 0.15))
        self.assertEqual((places["cadeira_e"][2], places["cadeira_d"][2]), (90.0, 270.0))
        four = programs.dining(LIB, "mesa_jantar_4", ends=False)
        wall = programs.dining(LIB, "mesa_jantar_4", wall=True)
        self.assertEqual((four.key, len(four.parts), wall.key, wall.wall, len(wall.parts)),
                         ("mesa_jantar_4+4", 5, "mesa_jantar_4+4p", "back", 5))
        # against a wall: nothing of it behind the table's back, and no chairs' space asked there
        _bodies, around = wall.shapes(LIB, 0.0, 0.0, 0.0)
        top = max(y for _p, _o, poly, _h in _bodies for _x, y in poly.exterior.coords)
        self.assertAlmostEqual(top, wall.extent(LIB)[3])
        self.assertEqual(sorted(e.side for _p, e, _poly in around), ["front", "left", "right"])

    def test_a_living_room_the_tv_faces_the_sofa(self):
        r = room(4.0, 4.0, window=(1.2, 1.6), use="estar", name="Sala de estar")
        sc, result = arrange(r, PROGRAMMES["sala_estar"])
        best = result.layouts[0]
        self.works(sc, best)
        self.assertEqual(best.skipped, [])
        found = self.pieces(best)
        _k, sx, sy, s_angle, (sw, sd, _h) = found["sofa"]
        _k, tx, ty, t_angle, (tw, td, _h) = found["tv"]
        self.assertEqual((found["sofa"][0], (t_angle - s_angle) % 360.0), ("sofa_3", 180.0))   # (turned to it)
        front = (math.sin(math.radians(s_angle)), -math.cos(math.radians(s_angle)))
        across = (math.cos(math.radians(s_angle)), math.sin(math.radians(s_angle)))
        v = (tx - sx, ty - sy)
        along = v[0] * front[0] + v[1] * front[1] - sd / 2 - td / 2         # (front to front)
        aside = v[0] * across[0] + v[1] * across[1]
        self.assertTrue(programs.VIEW_LEAST <= along <= programs.VIEW_MOST, along)
        self.assertLess(abs(aside), 0.13)                                    # (on its axis, to a step of the grid)
        # the coffee table 45 cm in front of the sofa, on its axis
        _k, cx, cy, _a, (_cw, cd, _h) = found["mesa_centro"]
        c = (cx - sx, cy - sy)
        self.assertAlmostEqual(c[0] * front[0] + c[1] * front[1] - sd / 2 - cd / 2, programs.SOFA_TABLE)
        self.assertAlmostEqual(c[0] * across[0] + c[1] * across[1], 0.0)
        # nothing stands between the sofa and the TV but that table
        between = Polygon([(sx + front[0] * (sd / 2 + programs.SOFA_TABLE + cd + 0.05) + across[0] * k * 0.45,
                            sy + front[1] * (sd / 2 + programs.SOFA_TABLE + cd + 0.05) + across[1] * k * 0.45)
                           for k in (-1, 1)] +
                          [(tx - front[0] * (td / 2 + 0.02) + across[0] * k * 0.45,
                            ty - front[1] * (td / 2 + 0.02) + across[1] * k * 0.45) for k in (1, -1)])
        for _key, label, poly, _h in bodies(best):
            self.assertLess(poly.intersection(between).area, 1.1e-3, label)
        # the armchair at an end of the coffee table, turned to it
        _k, ax, ay, a_angle, _size = found["poltrona"]
        a_front = (math.sin(math.radians(a_angle)), -math.cos(math.radians(a_angle)))
        to_table = (cx - ax, cy - ay)
        reach = math.hypot(*to_table)
        self.assertGreater((to_table[0] * a_front[0] + to_table[1] * a_front[1]) / reach, 0.95)
        gap = abs(to_table[0] * a_front[0] + to_table[1] * a_front[1]) - 0.55 - 0.425   # (edge to edge)
        self.assertAlmostEqual(gap, programs.ARMCHAIR_GAP, places=3)
        self.assertEqual([k for k, _v, _w, _d in best.criteria if k == "relations"], ["relations"])

    def test_the_tv_faces_a_sofa_placed_by_hand(self):
        mine = piece("sofa_3", 2.0, 3.55, 0.0, "o_meu_sofa")              # (its back to the north wall)
        r = room(4.0, 4.0, window=None, door=(3.0, 0.8), items=[mine], use="estar", name="Sala")
        sc, result = arrange(r, PROGRAMMES["sala_estar"])
        best = result.layouts[0]
        self.assertEqual([n.slot for n, _k in result.satisfied], ["sofa"])
        tv = units(best)["tv"]
        self.assertEqual((tv.angle, round(tv.x, 2)), (180.0, 2.0))         # (on the south wall, on the sofa's axis)
        self.works(sc, best)

    def test_no_wall_in_front_of_the_sofa_no_tv_and_it_is_said(self):
        # a sofa by hand turned to a wall 5,5 m away — farther than a TV is watched from
        mine = piece("sofa_3", 3.0, 6.05, 0.0, "o_meu_sofa")
        r = room(6.0, 6.5, window=None, door=(0.3, 0.8), items=[mine], use="estar", name="Sala")
        _sc, result = arrange(r, PROGRAMMES["sala_estar"])
        best = result.layouts[0]
        self.assertNotIn("tv", units(best))
        missing = {m.need.slot: m for m in result.missing}
        self.assertEqual(set(missing["tv"].reasons), {scene.RELATION})

    def test_a_living_and_dining_room(self):
        r = room(6.0, 4.0, door=(0.3, 0.9), window=(1.5, 3.0), use="estar", name="Sala")
        prog, why = programs.for_room(r.use, r.name, r.area, programmes=PROGRAMMES)
        self.assertEqual((prog.key, why), ("sala_comum", "area"))
        sc, result = arrange(r, prog)
        best = result.layouts[0]
        self.works(sc, best)
        self.assertEqual([n.slot for n in best.skipped], [])
        placed = units(best)
        table = placed["mesa"]
        self.assertEqual((table.unit.key, len(table.bodies)), ("mesa_jantar_6+6", 7))
        # 60 cm round the table — on its four sides — inside the room and with nothing in it but its own chairs
        others = [poly for s in best.placed if s is not table for poly, _h, light, _l in s.bodies if not light]
        for e, zone, _label in table.around:
            self.assertAlmostEqual(e.depth, 0.60)
            self.assertLess(zone.difference(sc.floor).area, 1e-6)
            for poly in others:
                self.assertLess(zone.intersection(poly).area, 1.1e-3)
        # …and not between the sofa and its TV (the strip the TV keeps clear)
        strip = [zone for e, zone, label in placed["tv"].around if label == "ver"]
        self.assertEqual(len(strip), 1)
        for poly, _h, _light, label in table.bodies:
            self.assertLess(poly.intersection(strip[0]).area, 1.1e-3, label)
        # a person gets from the door to each side of the table
        free = sc.free(sc.fixed + best.placed)
        for _e, zone, _label in table.around:
            self.assertTrue(flows.joined(free, ADULT.passage, sc.approaches[0], zone))

    def test_a_dining_room_and_a_small_one(self):
        sc, result = arrange(room(3.6, 3.2, window=(1.0, 1.6), use="refeicoes", name="Sala de jantar"))
        best = result.layouts[0]
        self.works(sc, best)
        table = units(best)["mesa"]
        self.assertEqual(table.unit.key, "mesa_jantar_6+6")
        self.assertLess(math.hypot(table.x - 1.8, table.y - 1.6), 0.6)      # (about the middle of the room)
        sc, result = arrange(room(2.6, 2.8, door=(0.2, 0.8), window=(0.8, 1.2), use="refeicoes",
                                  name="Sala de jantar"))
        self.works(sc, result.layouts[0])
        self.assertEqual(units(result.layouts[0])["mesa"].unit.key, "mesa_jantar_4+4")

    def test_too_narrow_for_chairs_all_round_the_table_goes_against_a_wall(self):
        # 1,90 m wide: the table across (0,80) with 60 cm at each side asks for 2,00
        sc, result = arrange(room(1.9, 3.0, door=(0.2, 0.8), window=None, use="refeicoes", name="Sala de jantar"))
        best = result.layouts[0]
        self.works(sc, best)
        table = units(best)["mesa"]
        self.assertEqual(table.unit.key, "mesa_jantar_4+4p")
        self.assertIsNotNone(table.side)
        back = max(table.bodies[0][0].exterior.coords, key=lambda p: -sc.floor.exterior.distance(Point(*p)))
        self.assertLess(sc.floor.exterior.distance(Point(*back)), 0.006)    # (its long side on the wall)

    def test_a_chair_in_a_doors_swing_is_in_its_way(self):
        chair = piece("cadeira", 0.7, 0.4, 0.0)
        report = checks.check(scene.Scene(room(window=None, items=[chair]), LIB, ADULT))
        self.assertEqual([(i.code, i.key) for i in report.hard()], [(scene.DOOR, "cadeira")])

    def test_a_chair_goes_under_the_edge_of_a_table_and_no_further(self):
        table = piece("mesa_jantar_6", 2.0, 2.0, 0.0, "mesa")              # (0,90 deep: its edge at y = 1,55)

        def hard(*chairs):
            r = room(4.0, 4.0, window=None, items=[table] + list(chairs))
            return sorted((i.code, i.key) for i in checks.check(scene.Scene(r, LIB, ADULT)).hard())
        self.assertEqual(hard(piece("cadeira", 2.0, 1.45, 180.0, "c")), [])          # (15 cm under it)
        self.assertEqual(hard(piece("cadeira", 2.0, 1.55, 180.0, "c")), [])          # (25 cm)
        self.assertEqual(hard(piece("cadeira", 2.0, 1.75, 180.0, "c")),              # (45 cm: in the table)
                         [(scene.COLLIDES, "c"), (scene.COLLIDES, "mesa")])
        # …and under nothing else: a chair 15 cm into a bookcase is in its place
        shelf = piece("estante", 0.175, 2.0, 90.0, "estante")
        self.assertIn((scene.COLLIDES, "c"), hard(shelf, piece("cadeira", 0.45, 2.0, 0.0, "c")))

    def test_the_same_living_room_the_same_arrangement(self):
        def told():
            _sc, result = arrange(room(6.0, 4.0, door=(0.3, 0.9), window=(1.5, 3.0), use="estar", name="Sala"))
            return [[(s.key, s.unit.key, s.side, round(s.x, 4), round(s.y, 4), s.angle) for s in lay.placed] +
                    [lay.score] for lay in result.layouts]
        self.assertEqual(told(), told())


class Bathrooms(unittest.TestCase):
    """0.679 — sanitary rooms: the fixtures with the room each is used from, a bath that gives way to a shower, a
    hand basin where a washbasin does not fit, the WC's clearances, the bidet beside it."""

    works = Bedrooms("assert_works").assert_works
    S = "sanitario"

    def bath(self, width=3.0, depth=2.4, door=(0.3, 0.8), window=(1.4, 0.8), name="Casa de banho", **more):
        return room(width, depth, door=door, window=window, use=self.S, name=name, **more)

    def test_a_front_wider_or_narrower_than_the_object(self):
        e = env.Envelope
        for got, want in zip(e(env.USE, "front", 0.7, wider=0.21).rect(0.38, 0.70), (-0.40, -1.05, 0.40, -0.35)):
            self.assertAlmostEqual(got, want)
        # a bath 1,70 long is got into from 90 cm of its front: its left end, its right end, its middle
        spans = [(round(m[0].rect(1.70, 0.75)[0], 3), round(m[0].rect(1.70, 0.75)[2], 3))
                 for m in LIB.get("banheira").modes]
        self.assertEqual(spans, [(-0.85, 0.05), (-0.05, 0.85), (-0.45, 0.45)])
        # a WC: 80 × 70 cm in front of it, and 21 cm kept clear at each side — clear, not a place to get to
        wc = LIB.get("sanita").envelopes(0)
        self.assertEqual([(x.kind, x.side, x.depth) for x in wc],
                         [(env.USE, "front", 0.70), (env.ACCESS, "left", 0.21), (env.ACCESS, "right", 0.21)])

    def test_which_programme(self):
        def of(name, area):
            found, why = programs.for_room(self.S, name, area)
            return found.key, why
        self.assertEqual(of("I.S.", 2.4), ("is_servico", "area"))
        self.assertEqual(of("I.S.", 2.5), ("is_banho", "area"))
        self.assertEqual(of("Lavabo", 4.0), ("is_servico", "name"))
        self.assertEqual(of("Casa de banho", 2.0), ("is_banho", "name"))
        self.assertEqual([n.slot for n in PROGRAMMES["is_banho"].needs], ["banho", "sanita", "lavatorio", "bide"])
        only = programs.narrowed(PROGRAMMES["is_banho"], "bathing", ("base_duche",))
        self.assertEqual({u.parts[0].obj for u in only.needs[0].units}, {"base_duche"})
        self.assertIs(programs.narrowed(only, "bathing", ("jacuzzi",)).needs[0], only.needs[0])    # (none: as it was)

    def test_a_bathroom(self):
        sc, result = arrange(self.bath())
        best = result.layouts[0]
        self.works(sc, best)
        self.assertEqual(best.skipped, [])
        found = units(best)
        self.assertEqual([found[k].unit.parts[0].obj for k in ("banho", "sanita", "lavatorio", "bide")],
                         ["banheira", "sanita", "lavatorio", "bide"])
        wall = sc.floor.exterior
        for key in ("banho", "sanita", "lavatorio", "bide"):
            s = found[key]
            _part, obj, (x, y), angle, (w, d, _h) = s.unit.places(LIB, s.x, s.y, s.angle)[0]
            a = math.radians(angle)
            back = Point(x - math.sin(a) * d / 2, y + math.cos(a) * d / 2)      # (the middle of its back)
            self.assertLess(wall.distance(back), 0.006, key)
        # the WC with the 80 × 70 cm in front of it and its 21 cm at each side: in the room, nothing in them
        wc = found["sanita"]
        around = rectangle(wc.x, wc.y, wc.angle, -0.40, -0.35 - 0.70, 0.40, 0.35)
        self.assertLess(around.difference(sc.floor).area, 1e-6)
        for key, label, poly, _h in bodies(best):
            if key != "sanita":
                self.assertLess(poly.intersection(around).area, 1.1e-3, label)
        # the bidet beside it: 25 cm between them, their backs in line, turned the same way
        bidet = found["bide"]
        self.assertEqual(bidet.angle, wc.angle)
        gap = wc.bodies[0][0].distance(bidet.bodies[0][0])
        self.assertAlmostEqual(gap, programs.BESIDE, places=3)
        self.assertGreaterEqual(best.metrics["throat"], ADULT.passage)

    def test_the_wc_is_kept_out_of_the_doors_sight(self):
        # with no window to keep clear of: the WC is not in the strip one sees through the open door (x 0,30 … 1,10)
        sc, result = arrange(self.bath(window=None))
        best = result.layouts[0]
        self.works(sc, best)
        wc = units(best)["sanita"]
        self.assertLess(wc.bodies[0][0].intersection(box(0.3, 0.0, 1.1, 2.4)).area, 1e-6)
        self.assertEqual(dict((n, v) for n, v, _w in wc.why)["out_of_sight"], 1.0)

    def test_a_bath_that_does_not_fit_gives_way_to_a_shower(self):
        r = self.bath(1.7, 2.1, door=(0.1, 0.7), window=None)
        sc, result = arrange(r)
        best = result.layouts[0]
        self.works(sc, best)
        found = units(best)
        self.assertEqual([n.slot for n in best.skipped], ["bide"])
        self.assertEqual((found["banho"].unit.parts[0].obj, found["lavatorio"].unit.key), ("base_duche", "lavatorio"))
        # the tray in a corner: two of its sides on walls
        tray = found["banho"].bodies[0][0]
        on_walls = sum(1 for a, b in zip(tray.exterior.coords[:-1], tray.exterior.coords[1:])
                       if sc.floor.exterior.distance(Point((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)) < 0.006)
        self.assertEqual(on_walls, 2)
        # a bath only asked for: it stands, and what then has no place is said — the washbasin, the last asked for
        sc, result = arrange(r, programs.narrowed(PROGRAMMES["is_banho"], "bathing", ("banheira",)))
        best = result.layouts[0]
        self.works(sc, best)
        self.assertEqual((units(best)["banho"].unit.parts[0].obj, [n.slot for n in best.skipped]),
                         ("banheira", ["lavatorio", "bide"]))
        self.assertEqual([m.need.slot for m in result.missing if m.need.role == "programme"], ["lavatorio"])

    def test_a_cloakroom_and_a_narrow_one_with_a_hand_basin(self):
        sc, result = arrange(self.bath(1.6, 1.6, door=(0.1, 0.7), window=None, name="Lavabo"))
        best = result.layouts[0]
        self.works(sc, best)
        self.assertEqual((result.programme.key, units(best)["lavatorio"].unit.key, best.skipped),
                         ("is_servico", "lavatorio", []))
        self.assertEqual(units(best)["sanita"].side, units(best)["lavatorio"].side)     # (on one wall: the pipes)
        # 1,20 m wide: the WC's 80 cm and a washbasin 45 cm deep do not fit side by side — a hand basin (32 cm)
        sc, result = arrange(self.bath(1.2, 2.0, door=(0.25, 0.7), window=None, name="Lavabo"))
        best = result.layouts[0]
        self.works(sc, best)
        self.assertEqual((units(best)["lavatorio"].unit.key, best.skipped), ("lava_maos", []))
        # 1,00 m wide with the door opening in: no basin of the program's fits — the WC stays, the basin is said
        sc, result = arrange(self.bath(1.0, 1.6, door=(0.15, 0.7), window=None, name="Lavabo"))
        best = result.layouts[0]
        self.works(sc, best)
        self.assertEqual((sorted(units(best)), [n.slot for n in best.skipped]), (["sanita"], ["lavatorio"]))

    def test_a_wc_placed_by_hand_counts_and_the_basin_goes_to_its_wall(self):
        mine = piece("sanita", 2.4, 2.05, 0.0, "a_minha")                 # (its back on the north wall)
        sc, result = arrange(self.bath(window=None, items=[mine]))
        best = result.layouts[0]
        self.works(sc, best)
        self.assertEqual([n.slot for n, _k in result.satisfied], ["sanita"])
        self.assertNotIn("sanita", units(best))
        self.assertEqual(units(best)["lavatorio"].side, 2)                # (the north wall, as the WC)

    def test_what_is_wrong_with_fixtures_placed_by_hand(self):
        def hard(*items):
            r = self.bath(window=None, items=list(items))
            return sorted((i.code, i.key) for i in checks.check(scene.Scene(r, LIB, ADULT)).hard())
        wc = piece("sanita", 1.5, 2.05, 0.0, "wc")
        self.assertEqual(hard(wc), [])
        self.assertEqual(hard(piece("sanita", 0.29, 2.05, 0.0, "wc")), [(scene.USE_OUTSIDE, "wc")])  # (10 cm off a wall)
        self.assertEqual(hard(wc, piece("lavatorio", 1.5, 1.2, 0.0, "lav")),      # (a basin 50 cm in front of it)
                         [(scene.BLOCKS_USE, "lav"), (scene.USE_BLOCKED, "wc")])
        # a bidet 25 cm beside it: right — nobody has to get to the strip between them; 10 cm: too close
        self.assertEqual(hard(wc, piece("bide", 2.13, 2.125, 0.0, "bide")), [])
        self.assertEqual(hard(wc, piece("bide", 1.98, 2.125, 0.0, "bide")),
                         [(scene.BLOCKS_USE, "bide"), (scene.BLOCKS_USE, "wc")])

    def test_the_same_bathroom_the_same_arrangement(self):
        def told():
            _sc, result = arrange(self.bath())
            return [[(s.key, s.unit.key, s.side, round(s.x, 4), round(s.y, 4), s.angle) for s in lay.placed] +
                    [lay.score] for lay in result.layouts]
        self.assertEqual(told(), told())


class Kitchens(unittest.TestCase):
    """0.680 — kitchens: a bench made to the room's free walls (in a line, in an L, the fridge on another wall), in
    the order of work, 90 cm free in front of it, nothing tall in front of a window, the sink under it, wall units
    over the base units, the work triangle; what is said when no wall takes a bench."""

    works = Bedrooms("assert_works").assert_works

    def kitchen(self, width=3.0, depth=3.6, door=(0.3, 0.8), window=(0.9, 1.2), name="Cozinha", **more):
        return room(width, depth, door=door, window=window, use="cozinha", name=name, **more)

    def bench(self, r, upper=True, programme=None):
        sc = scene.Scene(r, LIB, ADULT)
        sc.options["upper"] = upper
        prog = programme or programs.for_room(r.use, r.name, r.area, programmes=PROGRAMMES)[0]
        result = layout.arrange(sc, prog)
        best = result.layouts[0]
        return sc, result, best, units(best).get("bancada")

    @staticmethod
    def parts(s):
        """What a bench is made of: [(object, x, y, angle, width, depth, what the maker is told)]."""
        return [(obj.key, round(x, 3), round(y, 3), round(angle) % 360, round(w, 3), round(d, 3), dict(part.make))
                for part, obj, (x, y), angle, (w, d, _h) in s.unit.places(LIB, s.x, s.y, s.angle)]

    def one(self, s, key):
        found = [p for p in self.parts(s) if p[0] == key]
        self.assertEqual(len(found), 1, key)
        return found[0]

    def test_which_programme(self):
        self.assertEqual([(p.key, why) for p, why in (programs.for_room("cozinha", "Cozinha", 11.9),
                                                      programs.for_room("cozinha", "Cozinha", 12.0))],
                         [("cozinha", "use"), ("cozinha_refeicoes", "area")])
        self.assertEqual([(n.slot, n.role, n.fit) for n in PROGRAMMES["cozinha_refeicoes"].needs],
                         [("bancada", "programme", "kitchen"), ("mesa", "optional", "")])
        self.assertEqual(PROGRAMMES["cozinha"].needs[0].units, ())      # (made for each room, not read from a list)

    def test_the_library(self):
        base, upper, hob = LIB.get("armario_base"), LIB.get("armario_parede"), LIB.get("placa")
        self.assertEqual((base.size, base.sill, base.housed, base.raised), ((0.60, 0.60, 0.87), True, False, 0.0))
        self.assertEqual((upper.raised, upper.size[2], upper.size[1]), objects.WALL_UNIT)
        self.assertEqual([len(m) for m in base.modes], [1, 0])          # (a corner unit: no front of its own)
        self.assertEqual((base.modes[0][0].kind, base.modes[0][0].depth), (env.USE, objects.BENCH_FRONT))
        self.assertTrue(hob.housed and LIB.get("forno").housed and LIB.get("lava_loica").housed)
        self.assertFalse(LIB.get("frigorifico").housed or LIB.get("maquina_loica").housed)
        for key in ("frigorifico", "maquina_loica"):
            self.assertEqual(LIB.get(key).modes[0][0].depth, objects.BENCH_FRONT, key)
        self.assertTrue(all(LIB.get(k).uses == ("cozinha",) for k in (
            "armario_base", "armario_parede", "lava_loica", "placa", "forno", "exaustor", "maquina_loica",
            "frigorifico")))

    def test_one_over_the_other_does_not_collide(self):
        low = box(0, 0, 0.6, 0.6)
        self.assertTrue(scene._collide(low, False, None, low, False, None))
        self.assertFalse(scene._collide(low, False, None, low, False, None, (0.0, 0.87), (1.45, 2.17)))
        self.assertTrue(scene._collide(low, False, None, low, False, None, (0.0, 0.87), (0.50, 1.20)))
        # (a hob set 1,5 cm into the top of its unit is over it: less than scene.LEVEL is not one in the other)
        self.assertFalse(scene._collide(low, False, None, low, False, None, (0.0, 0.87), (0.855, 0.905)))
        # a wall unit standing by hand over a base unit: each may stay; a wall unit over the door's way may not
        r = self.kitchen(window=None, items=[piece("armario_base", 2.7, 1.5, 270.0, "b"),
                                             piece("armario_parede", 2.825, 1.5, 270.0, "p")])
        report = checks.check(scene.Scene(r, LIB, ADULT))
        self.assertEqual([i.code for i in report.hard()], [])

    def test_a_bench_in_a_line(self):
        sc, result, best, s = self.bench(self.kitchen(5.0, 2.2, door=(0.1, 0.8), window=(1.5, 1.2)))
        self.works(sc, best)
        self.assertEqual(best.skipped, [])
        facts = dict(s.unit.facts)
        self.assertEqual((facts["shape"], facts["dishwasher"], facts["fridge_apart"]), ("line", True, False))
        self.assertAlmostEqual(facts["length"], 4.2)
        got = self.parts(s)
        self.assertTrue(all(p[3] == 0 for p in got))                    # (all against the north wall, facing south)
        # in the order of work: fridge, sink, dishwasher beside it, a bench to prepare on, hob
        at = {k: self.one(s, k)[1] for k in ("frigorifico", "lava_loica", "maquina_loica", "placa", "forno",
                                             "exaustor")}
        self.assertLess(at["frigorifico"], at["lava_loica"])
        self.assertLess(at["lava_loica"], at["maquina_loica"])
        self.assertLess(at["maquina_loica"], at["placa"])
        self.assertEqual((at["forno"], at["exaustor"]), (at["placa"], at["placa"]))     # (under it, over it)
        bases = sorted((p[1] - p[4] / 2, p[1] + p[4] / 2) for p in got if p[0] in ("armario_base", "maquina_loica"))
        for (_a0, a1), (b0, _b1) in zip(bases, bases[1:]):
            self.assertAlmostEqual(a1, b0, places=2)                    # (one run: no gap, none over another)
        prep = [b1 - b0 for b0, b1 in bases if at["maquina_loica"] < (b0 + b1) / 2 < at["placa"] - 0.3]
        self.assertGreaterEqual(sum(prep), kitchen.PREP)
        self.assertTrue(any(b0 > at["placa"] for b0, _b1 in bases))     # (a base unit beyond the hob)
        # the sink and the hob each in a base unit of its own; the oven's housing open, with no shelf
        housing = next(p for p in got if p[0] == "armario_base" and abs(p[1] - at["placa"]) < 1e-6)
        self.assertEqual((housing[6].get("fronts"), housing[6].get("shelves")), ("open", 0))
        self.assertTrue(any(p[0] == "armario_base" and abs(p[1] - at["lava_loica"]) < 1e-6 and p[4] == 0.8
                            for p in got))
        # 90 cm free in front of the whole of it; nothing tall in front of the window (1,50 … 2,70)
        front = box(bases[0][0], 2.2 - 0.6 - 0.9, bases[-1][1], 2.2 - 0.6)
        self.assertLess(front.difference(sc.floor).area, 1e-6)
        for p in got:
            if p[0] in ("armario_parede", "frigorifico", "exaustor"):
                self.assertFalse(p[1] - p[4] / 2 < 2.7 - 0.01 and p[1] + p[4] / 2 > 1.5 + 0.01, p)
        self.assertTrue(any(p[0] == "armario_parede" for p in got))
        self.assertIn("Bancada em linha de 4,20 m", s.unit.names[0])
        self.assertIn("in a line", s.unit.names[1])

    def test_an_l_round_a_corner_with_the_sink_under_the_window(self):
        sc, result, best, s = self.bench(self.kitchen())
        self.works(sc, best)
        facts = dict(s.unit.facts)
        self.assertEqual((facts["shape"], facts["dishwasher"], facts["fridge_apart"]), ("L", True, False))
        got = self.parts(s)
        corner = [p for p in got if p[6].get("blind")]
        self.assertEqual(len(corner), 1)                                # (one corner unit, flush in the corner)
        self.assertEqual((corner[0][4], corner[0][1] + corner[0][4] / 2), (kitchen.CORNER, 3.0))
        sink, hob, fridge = (self.one(s, k) for k in ("lava_loica", "placa", "frigorifico"))
        self.assertEqual((sink[3], hob[3]), (0, 270))                   # (one leg on the north wall, one on the east)
        self.assertTrue(sink[1] - 0.4 < 2.1 and sink[1] + 0.4 > 0.9)    # (the sink under the window: 0,90 … 2,10)
        self.assertGreater(dict((n, v) for n, v, _w in s.why)["window"], 0.5)
        self.assertFalse(fridge[1] + 0.3 > 0.9 + 0.01)                  # (the fridge not in front of it)
        # the work triangle: the middles of the fronts of the sink, the hob and the fridge
        f = lambda p: (p[1], p[2] - 0.3) if p[3] == 0 else (p[1] - 0.3, p[2])       # noqa: E731
        a, b, c = f(sink), f(hob), (fridge[1], 3.6 - 0.6)
        around = math.dist(a, b) + math.dist(b, c) + math.dist(c, a)
        self.assertAlmostEqual(facts["triangle"], around, places=1)
        self.assertTrue(kitchen.TRIANGLE[0] <= facts["triangle"] <= kitchen.TRIANGLE[1])
        self.assertGreaterEqual(best.metrics["throat"], ADULT.passage)
        self.assertEqual([w for _n, _v, w in s.why], [w for _n, w in kitchen.WEIGHTS])
        self.assertTrue(0.0 < s.unit.merit <= 1.0 and isinstance(s.unit.merit, float))

    def test_a_small_kitchen_with_the_fridge_on_another_wall(self):
        sc, result, best, s = self.bench(self.kitchen(2.0, 3.2, door=(0.05, 0.8), window=(0.4, 1.2)))
        self.works(sc, best)
        facts = dict(s.unit.facts)
        self.assertEqual((facts["shape"], facts["dishwasher"], facts["fridge_apart"]), ("line", False, True))
        got = self.parts(s)
        self.assertEqual([p[0] for p in got].count("maquina_loica"), 0)
        self.assertNotEqual(self.one(s, "frigorifico")[3], self.one(s, "placa")[3])
        self.assertIn("frigorífico noutra parede", s.unit.names[0])
        for key in ("lava_loica", "placa", "forno", "exaustor"):
            self.one(s, key)

    def test_no_wall_for_a_bench_is_said(self):
        sc, result, best, s = self.bench(self.kitchen(1.6, 2.0, door=(0.4, 0.8), window=None))
        self.assertIsNone(s)
        self.assertEqual([n.slot for n in best.skipped], ["bancada"])
        missing = next(m for m in result.missing if m.need.slot == "bancada")
        self.assertTrue(missing.reasons)
        self.assertFalse(missing.alone)

    def test_without_wall_units(self):
        _sc, _result, _best, s = self.bench(self.kitchen(), upper=False)
        got = [p[0] for p in self.parts(s)]
        self.assertNotIn("armario_parede", got)
        self.assertIn("exaustor", got)
        self.assertNotIn("móveis superiores", s.unit.names[0])

    def test_a_bench_that_stands_counts(self):
        mine = piece("armario_base", 2.7, 1.5, 270.0, "meu")
        sc, result, best, s = self.bench(self.kitchen(items=[mine]))
        self.assertIsNone(s)
        self.assertEqual([(n.slot, k) for n, k in result.satisfied], [("bancada", "meu")])

    def test_what_stands_in_the_room_is_gone_round(self):
        chest = thing(box(2.0, 2.6, 3.0, 3.6).exterior.coords[:-1], 1.0, "arca")      # (in the north-east corner)
        sc, _result, best, s = self.bench(self.kitchen(items=[chest]))
        self.works(sc, best)
        for _key, label, poly, _h in bodies(best):
            self.assertLess(poly.intersection(box(2.0, 2.6, 3.0, 3.6)).area, 1.1e-3, label)

    def test_a_table_in_a_large_kitchen(self):
        sc, result, best, s = self.bench(self.kitchen(4.0, 4.0, door=(0.3, 0.8), window=(1.2, 1.4)))
        self.assertEqual(result.programme.key, "cozinha_refeicoes")
        self.works(sc, best)
        self.assertEqual(sorted(units(best)), ["bancada", "mesa"])

    def test_the_same_every_time(self):
        first = self.bench(self.kitchen())[3]
        again = self.bench(self.kitchen())[3]
        self.assertEqual((first.unit.key, self.parts(first)), (again.unit.key, self.parts(again)))

    def test_a_programme_of_the_users_with_a_bench(self):
        found, wrong = programs.from_dict({"programmes": [
            {"key": "copa", "use": "cozinha", "names": ["Copa", "Pantry"],
             "needs": [{"slot": "bancada", "role": "programme", "category": "kitchen", "fit": "kitchen",
                        "names": ["Bancada", "Bench"]}]}]}, LIB)
        self.assertEqual((wrong, found["copa"].needs[0].fit), ([], "kitchen"))
        _sc, _result, _best, s = self.bench(self.kitchen(), programme=found["copa"])
        self.assertIsNotNone(s)


class Alternatives(unittest.TestCase):
    """0.681 — a room's other arrangements, to choose from: each different from the others, each one that works,
    told apart by a signature that does not change from one run to the next."""

    works = Bedrooms("assert_works").assert_works

    def test_each_is_another_arrangement_that_works(self):
        for r in (room(), room(3.0, 2.4, door=(0.3, 0.8), window=(1.4, 0.8), use="sanitario", name="Casa de banho"),
                  room(3.0, 3.6, door=(0.3, 0.8), window=(0.9, 1.2), use="cozinha", name="Cozinha")):
            sc = scene.Scene(r, LIB, ADULT)
            prog = programs.for_room(r.use, r.name, r.area, programmes=PROGRAMMES)[0]
            result = layout.arrange(sc, prog, keep=layout.MOST_SCORED)
            self.assertGreaterEqual(len(result.layouts), 2, r.name)
            marks = [layout.signature(lay.placed) for lay in result.layouts]
            self.assertEqual(len(set(marks)), len(marks), r.name)
            for lay in result.layouts:
                self.works(sc, lay)
            again = layout.arrange(scene.Scene(r, LIB, ADULT), prog, keep=layout.MOST_SCORED)
            self.assertEqual([layout.signature(lay.placed) for lay in again.layouts], marks, r.name)
            # as much of the programme in each: an alternative is not the room with a piece less
            asked = lambda lay: sum(1 for n in lay.skipped if n.role == "programme")     # noqa: E731
            self.assertEqual({asked(lay) for lay in result.layouts}, {0}, r.name)

    def test_a_kitchens_alternatives_are_other_benches(self):
        r = room(3.0, 3.6, door=(0.3, 0.8), window=(0.9, 1.2), use="cozinha", name="Cozinha")
        sc = scene.Scene(r, LIB, ADULT)
        result = layout.arrange(sc, PROGRAMMES["cozinha"], keep=layout.MOST_SCORED)
        benches = [lay.placed[0].unit for lay in result.layouts]
        self.assertEqual(len(benches), 3)
        # the first the one of the most merit — the L with its sink under the window —, whatever the room's score
        self.assertEqual(dict(benches[0].facts)["shape"], "L")
        self.assertEqual(max(b.merit for b in benches), benches[0].merit)
        self.assertEqual({b.tier for b in benches}, {0})                # (each as whole: none a lesser kitchen)
        self.assertEqual(len({b.tag for b in benches}), 3)
        walls = [dict(b.facts)["walls"] for b in benches]
        self.assertEqual(len({tuple(sorted(w)) for w in walls} | {dict(b.facts)["shape"] for b in benches}), 5)
        # with or without wall units it is the same place: what the room keeps of a choice does not change
        bare = scene.Scene(r, LIB, ADULT)
        bare.options["upper"] = False
        other = layout.arrange(bare, PROGRAMMES["cozinha"], keep=layout.MOST_SCORED)
        self.assertEqual([layout.signature(lay.placed) for lay in other.layouts],
                         [layout.signature(lay.placed) for lay in result.layouts])
        self.assertNotEqual(other.layouts[0].placed[0].unit.key, benches[0].key)

    def test_what_another_one_leaves_out_is_explained_in_it(self):
        sc, result = arrange(room())
        best, other = result.layouts[0], result.layouts[1]
        self.assertEqual([n.slot for n in best.skipped], ["secretaria"])
        self.assertEqual(other.skipped, [])
        self.assertEqual([m.need.slot for m in layout.missing_of(sc, best)], ["secretaria"])
        self.assertEqual(layout.missing_of(sc, other), [])


class Locks(unittest.TestCase):
    """0.682 — a piece the architect locked: it stays where it is, its need of the programme is met — its whole
    unit's —, the rest is arranged round it."""

    works = Bedrooms("assert_works").assert_works

    def locked(self, key, x, y, angle, need, ident=None, of_room="r"):
        item = piece(key, x, y, angle, ident=ident)
        item.locked, item.auto = True, {"room": of_room, "need": need, "slot": need}
        return item

    def test_the_rest_is_arranged_round_it(self):
        _sc, free = arrange(room())
        ward = next(s for s in free.layouts[0].placed if s.need.slot == "roupeiro")
        # a wardrobe locked where no arrangement had it: against the right wall, by the window's corner
        r = room(items=[self.locked("roupeiro", 3.70, 2.2, 270.0, "roupeiro")])
        sc, result = arrange(r)
        self.assertEqual([n.slot for n, _k in result.satisfied], ["roupeiro"])
        best = result.layouts[0]
        self.assertEqual([s.need.slot for s in best.placed if s.need.role == "programme"], ["cama"])
        self.works(sc, best)
        self.assertGreater(abs(ward.x - 3.70), 1.0)                     # (it is not where the program would put it)
        self.assertNotIn("roupeiro", layout.signature(best.placed))     # (what stays has no place to be said)

    def test_one_piece_of_a_unit_keeps_its_unit(self):
        # a bedside table of the program's locked: the bed it was placed with is not placed again beside it
        table = self.locked("mesa_cabeceira", 3.75, 0.76, 270.0, "cama")
        _sc, result = arrange(room(items=[table]))
        self.assertIn("cama", [n.slot for n, _k in result.satisfied])
        self.assertNotIn("cama", [s.need.slot for lay in result.layouts for s in lay.placed])
        # not locked, the same table is a thing in the way: a bed is placed
        loose = piece("mesa_cabeceira", 3.75, 0.76, 270.0)
        loose.auto = {"room": "r", "need": "cama", "slot": "mesa_esq"}
        _sc, result = arrange(room(items=[loose]))
        self.assertIn("cama", [s.need.slot for s in result.layouts[0].placed])
        # locked, but the program's of another room (copied there): a thing in the way, no more
        other = self.locked("mesa_cabeceira", 3.75, 0.76, 270.0, "cama", of_room="outro")
        _sc, result = arrange(room(items=[other]))
        self.assertIn("cama", [s.need.slot for s in result.layouts[0].placed])
        self.assertEqual((layout.locked_for(table, "r"), layout.locked_for(loose, "r"),
                          layout.locked_for(other, "r")), ("cama", "", ""))


class Checking(unittest.TestCase):
    def test_a_room_that_works(self):
        sc, result = arrange(room())
        best = result.layouts[0]
        items = []
        for s in best.placed:
            for part, obj, (x, y), angle, _size in s.unit.places(LIB, s.x, s.y, s.angle):
                items.append(piece(obj.key, x, y, angle, "{}:{}".format(s.key, part.slot), part.width))
        report = checks.check(scene.Scene(room(items=items), LIB, ADULT))
        self.assertEqual((report.hard(), report.things), ([], 4))
        self.assertAlmostEqual(report.throat, best.metrics["throat"], delta=0.02)

    def test_a_desk_nobody_gets_to(self):
        # a desk in the north-east corner, a line of wardrobes across the room with 40 cm left at the east wall
        desk = piece("secretaria", 3.4, 3.2, 0.0)
        row = [piece("roupeiro", 0.9 + 1.8 * k, 1.8, 0.0, "r{}".format(k), 1.8) for k in range(2)]
        report = checks.check(scene.Scene(room(window=None, items=[desk] + row), LIB, ADULT))
        self.assertIn((scene.PATH, "secretaria"), [(i.code, i.key) for i in report.hard()])
        self.assertLess(report.throat, 0.60)
        row = [piece("roupeiro", 0.75 + 1.5 * k, 1.8, 0.0, "r{}".format(k), 1.5) for k in range(2)]
        report = checks.check(scene.Scene(room(window=None, items=[desk] + row), LIB, ADULT))
        self.assertNotIn(scene.PATH, [i.code for i in report.hard()])           # (1 m left: a way)
        self.assertAlmostEqual(report.throat, 1.00, delta=0.02)

    def test_a_single_bed_is_used_from_the_side_that_is_free(self):
        # against the west wall along its left side: used from its right — nothing wrong
        bed = piece("cama_solteiro", 0.5, 2.475, 0.0)       # (its head to the north wall)
        report = checks.check(scene.Scene(room(window=None, items=[bed]), LIB, ADULT))
        self.assertEqual(report.hard(), [])
        boxed = thing(box(1.0, 1.45, 1.5, 3.5).exterior.coords[:-1], 1.0, "arca")     # (and its other side shut)
        report = checks.check(scene.Scene(room(window=None, items=[bed, boxed]), LIB, ADULT))
        self.assertIn(scene.USE_BLOCKED, [i.code for i in report.hard() if i.key == "cama_solteiro"])


if __name__ == "__main__":
    unittest.main()
