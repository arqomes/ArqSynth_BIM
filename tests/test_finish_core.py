"""0.684 — AutoFinishing's zone engine (docs/ARQSYNTH_AUTOFINISHING.md §3.2), geometry alone: a room's wall
stretches, what stands against them and a profile → the rectangles each finish goes on. Every figure here is worked
out by hand from the room's measures. On a project: tests/test_finish_doc.py."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from arqbim.core import covering_finishes as cf  # noqa: E402
from arqbim.core.finish import profiles as pf  # noqa: E402
from arqbim.core.finish import zones as zn  # noqa: E402

H = 2.60


def box(width, depth, height=H):
    """The four stretches of a room `width` × `depth` inside, counter-clockwise from its south wall."""
    corners = ((0.0, 0.0), (width, 0.0), (width, depth), (0.0, depth))
    return [zn.Stretch(k, corners[k], corners[(k + 1) % 4], height, "wall{}".format(k)) for k in range(4)]


def rect(x0, y0, x1, y1):
    return ((x0, y0), (x1, y0), (x1, y1), (x0, y1))


def total(zones, role=None, rule=None, finish=None):
    return sum(z.gross for z in zones if z.stretch >= 0 and (role is None or z.role == role)
               and (rule is None or z.rule == rule) and (finish is None or z.finish == finish))


BATH = pf.PROFILES["is_residencial"]
KITCHEN = pf.PROFILES["cozinha_residencial"]


def room_zones(profile, stretches, things):
    """The zones as the rules ask (0.687: without the joints with the floor's and the ceiling's finishes — Joints)."""
    return zn.room_zones(profile, stretches, things, joints=False)


class Profiles(unittest.TestCase):
    def test_a_profile_by_use_and_none_for_what_is_not_known(self):
        self.assertEqual(pf.for_use("sanitario").key, "is_residencial")
        self.assertEqual(pf.for_use("cozinha").key, "cozinha_residencial")
        self.assertEqual(pf.for_use("quarto").key, "geral")     # (0.685: the ordinary rooms — and those of no use given)
        self.assertEqual(pf.for_use("").key, "geral")
        self.assertEqual(pf.for_use(None).key, "geral")
        self.assertIsNone(pf.for_use("laboratorio"))         # (a specialised use: said, never finished by guess)
        self.assertIsNone(pf.for_use("lavandaria"))

    def test_every_finish_of_a_profile_is_in_the_catalogue(self):
        for profile in pf.PROFILES.values():
            for key in pf.finishes_of(profile):
                self.assertIn(key, cf.FINISHES, (profile.key, key))

    def test_the_architects_options_go_over_the_profile(self):
        changed = pf.with_options(BATH, {"mode": pf.TO_CEILING, "floor": "marmore_60x60", "skirting": pf.NONE,
                                         "wall_height": 1.5, "above": ""})
        self.assertEqual((changed.mode, changed.floor, changed.skirting, changed.wall_height, changed.above),
                         (pf.TO_CEILING, "marmore_60x60", "", 1.5, BATH.above))
        self.assertIs(pf.with_options(BATH, {}), BATH)


class Runs(unittest.TestCase):
    def test_a_thing_against_a_wall_and_one_away_from_it(self):
        south = box(3.0, 2.0)[0]
        self.assertEqual(tuple(round(u, 3) for u in zn.run_of(south, rect(0.5, 0.0, 1.3, 0.8))), (0.5, 1.3))
        self.assertEqual(tuple(round(u, 3) for u in zn.run_of(south, rect(0.5, 0.03, 1.3, 0.8))), (0.5, 1.3))
        self.assertIsNone(zn.run_of(south, rect(0.5, 0.30, 1.3, 0.9)))      # (30 cm off the wall)
        west = box(3.0, 2.0)[3]                             # (from (0, 2) to (0, 0): u runs down the plan)
        self.assertEqual(tuple(round(u, 3) for u in zn.run_of(west, rect(0.0, 0.0, 0.8, 0.8))), (1.2, 2.0))
        self.assertEqual(tuple(round(u, 3) for u in zn.run_of(south, rect(0.5, 0.0, 1.3, 0.8), 0.15)), (0.35, 1.45))
        self.assertEqual(zn.run_of(south, rect(0.0, 0.0, 0.8, 0.8), 0.15)[0], 0.0)      # (not past the stretch)


class Bathroom(unittest.TestCase):
    """A bathroom 3,00 × 2,00 m inside, 2,60 m high: 10 m of walls, 26 m² of wall."""

    def setUp(self):
        self.walls = box(3.0, 2.0)
        self.tray = zn.Thing("tray", "base_duche", rect(0.0, 0.0, 0.8, 0.8), 0.0, 0.05, "Base de duche")
        self.basin = zn.Thing("basin", "lavatorio", rect(1.0, 1.55, 1.6, 2.0), 0.0, 0.85, "Lavatório")

    def check(self, zones, bare=0.0):
        """No two zones of a stretch over each other; together (with what stays bare) the whole of the walls."""
        on = [z for z in zones if z.stretch >= 0]
        for i, first in enumerate(on):
            for second in on[i + 1:]:
                self.assertEqual(zn.overlap(first, second), 0.0, (first, second))
        self.assertAlmostEqual(total(zones) + bare, sum(s.length * s.height for s in self.walls), places=6)

    def test_tiles_to_the_height_and_paint_above(self):
        zones = room_zones(BATH, self.walls, [])
        self.check(zones)
        self.assertEqual([z.role for z in zones if z.stretch < 0], [pf.FLOOR, pf.CEILING])
        self.assertAlmostEqual(total(zones, pf.WALLS), 10.0 * 2.10)
        self.assertAlmostEqual(total(zones, pf.ABOVE), 10.0 * 0.50)
        self.assertEqual({z.finish for z in zones if z.role == pf.WALLS}, {"azulejo_30x60"})
        self.assertEqual({z.finish for z in zones if z.role == pf.ABOVE}, {"pintura_branca"})
        self.assertEqual(total(zones, pf.SKIRTING), 0.0)    # (tiled from the floor: no skirting)
        self.assertEqual(len([z for z in zones if z.stretch >= 0]), 8)      # (two rectangles a wall)

    def test_a_shower_tray_takes_the_tiles_to_the_ceiling_on_its_two_walls(self):
        zones = room_zones(BATH, self.walls, [self.tray])
        self.check(zones)
        shower = [z for z in zones if z.role == pf.ZONE]
        self.assertEqual([(z.stretch, z.rule, z.finish, z.u0, z.u1, z.z0, z.z1, z.sources) for z in shower],
                         [(0, "duche", "azulejo_30x60", 0.0, 0.8, 0.0, H, ("tray",)),
                          (3, "duche", "azulejo_30x60", 1.2, 2.0, 0.0, H, ("tray",))])
        self.assertAlmostEqual(total(zones, pf.ZONE), 2 * 0.8 * H)
        self.assertAlmostEqual(total(zones, pf.WALLS), (10.0 - 1.6) * 2.10)
        self.assertAlmostEqual(total(zones, pf.ABOVE), (10.0 - 1.6) * 0.50)
        south = [z for z in zones if z.stretch == 0]        # (beside the tray: tiles to 2,10, paint above)
        self.assertEqual(sorted((z.role, z.u0, z.u1, z.z0, z.z1) for z in south),
                         [(pf.ABOVE, 0.8, 3.0, 2.1, H), (pf.WALLS, 0.8, 3.0, 0.0, 2.1), (pf.ZONE, 0.0, 0.8, 0.0, H)])

    def test_another_height(self):
        zones = room_zones(pf.with_options(BATH, {"wall_height": 1.50}), self.walls, [self.tray])
        self.check(zones)
        self.assertAlmostEqual(total(zones, pf.WALLS), (10.0 - 1.6) * 1.50)
        self.assertAlmostEqual(total(zones, pf.ABOVE), (10.0 - 1.6) * 1.10)

    def test_tiles_to_the_ceiling_everywhere(self):
        zones = room_zones(pf.with_options(BATH, {"mode": pf.TO_CEILING}), self.walls, [self.tray])
        self.check(zones)
        self.assertEqual(total(zones, pf.ABOVE), 0.0)
        self.assertAlmostEqual(total(zones, finish="azulejo_30x60"), 26.0)

    def test_the_wet_zones_only(self):
        zones = room_zones(pf.with_options(BATH, {"mode": pf.WET}), self.walls, [self.tray, self.basin])
        self.check(zones)
        foot = cf.finish("rodape_ceramico").h
        self.assertAlmostEqual(total(zones, pf.ZONE, "duche"), 2 * 0.8 * H)
        behind = [z for z in zones if z.rule == "lavatorio"]
        # (the north wall runs from (3, 2) to (0, 2): the basin from x = 1,00 to 1,60 is u = 1,40 … 2,00, and
        # 15 cm more at each end)
        self.assertEqual([(z.stretch, z.u0, z.u1, z.z0, z.z1, z.sources) for z in behind],
                         [(2, 1.25, 2.15, 0.0, pf.BASIN_HEIGHT, ("basin",))])
        run = 10.0 - 1.6 - 0.9                              # (the walls less the tray's two sides and the basin's zone)
        self.assertAlmostEqual(total(zones, pf.SKIRTING), run * foot)
        self.assertAlmostEqual(sum(z.width for z in zones if z.role == pf.SKIRTING), run)
        self.assertAlmostEqual(total(zones, pf.ABOVE), run * (H - foot) + 0.9 * (H - pf.BASIN_HEIGHT))

    def test_a_basin_asks_for_nothing_where_the_walls_are_tiled(self):
        zones = room_zones(BATH, self.walls, [self.basin])
        self.assertEqual([z for z in zones if z.role == pf.ZONE], [])

    def test_no_skirting_asked(self):
        zones = room_zones(pf.with_options(BATH, {"mode": pf.WET, "skirting": pf.NONE}), self.walls, [])
        self.check(zones)
        self.assertEqual(total(zones, pf.SKIRTING), 0.0)
        self.assertAlmostEqual(total(zones, pf.ABOVE), 26.0)

    def test_a_thing_that_is_not_known_changes_nothing(self):
        chest = zn.Thing("chest", "", rect(1.0, 0.0, 2.0, 0.5), 0.0, 0.9, "Arca")
        self.assertEqual(room_zones(BATH, self.walls, [chest]), room_zones(BATH, self.walls, []))

    def test_the_same_twice(self):
        things = [self.tray, self.basin]
        self.assertEqual(room_zones(BATH, self.walls, things), room_zones(BATH, self.walls, list(things)))


class Kitchen(unittest.TestCase):
    """A kitchen 4,00 × 3,00 m inside, 2,60 m high. On its south wall, from the west corner: a fridge (60 cm, to
    1,85 m), then a bench of four 60 cm units (its top at 0,90 m) with wall units over the first two (from 1,45 to
    2,20 m)."""

    def setUp(self):
        self.walls = box(4.0, 3.0)
        self.fridge = zn.Thing("fridge", "frigorifico", rect(0.0, 0.0, 0.6, 0.65), 0.0, 1.85, "Frigorífico")
        self.units = [zn.Thing("unit{}".format(k), "armario_base", rect(0.6 + 0.6 * k, 0.0, 1.2 + 0.6 * k, 0.6), 0.0,
                               0.90, "Móvel inferior") for k in range(4)]
        self.sink = zn.Thing("sink", "lava_loica", rect(1.3, 0.05, 1.7, 0.55), 0.0, 0.90, "Lava-loiça")
        self.upper = [zn.Thing("upper{}".format(k), "armario_parede", rect(0.6 + 0.6 * k, 0.0, 1.2 + 0.6 * k, 0.35),
                               1.45, 2.20, "Móvel superior") for k in range(2)]
        self.things = [self.fridge] + self.units + [self.sink] + self.upper

    def test_the_bench_gets_its_tiles_between_its_top_and_what_hangs_over_it(self):
        zones = room_zones(KITCHEN, self.walls, self.things)
        splash = sorted((z for z in zones if z.role == pf.ZONE), key=lambda z: z.u0)
        self.assertEqual([(z.stretch, z.rule, z.finish, z.u0, z.u1, z.z0, z.z1) for z in splash],
                         [(0, "bancada", "metro_10x20", 0.6, 1.8, 0.9, 1.45),      # (under the wall units)
                          (0, "bancada", "metro_10x20", 1.8, 3.0, 0.9, 1.5)])      # (60 cm over the top)
        self.assertAlmostEqual(total(zones, pf.ZONE), 1.2 * 0.55 + 1.2 * 0.60)
        self.assertTrue(set(splash[0].sources) <= {"unit0", "unit1", "sink"})

    def test_nothing_behind_the_units_and_the_fridge(self):
        zones = room_zones(KITCHEN, self.walls, self.things)
        south = [z for z in zones if z.stretch == 0]
        for z in south:                                     # (nothing from the floor to the bench's top, nor behind
            if z.u1 <= 3.0 + 1e-9:                          # the wall units, nor behind the fridge)
                self.assertGreaterEqual(z.z0, 0.9 - 1e-9, z)
            if z.u0 < 0.6 - 1e-9:
                self.assertGreaterEqual(z.z0, 1.85 - 1e-9, z)
            if 0.6 - 1e-9 <= z.u0 and z.u1 <= 1.8 + 1e-9:
                self.assertFalse(z.z0 < 2.20 - 1e-9 and z.z1 > 1.45 + 1e-9, z)
        paint = sorted((z.u0, z.u1, z.z0, z.z1) for z in south if z.role == pf.ABOVE)
        foot = cf.finish("rodape_ceramico").h
        self.assertEqual(paint, [(0.0, 0.6, 1.85, H), (0.6, 1.8, 2.2, H), (1.8, 3.0, 1.5, H), (3.0, 4.0, foot, H)])
        west = [z for z in zones if z.stretch == 3]         # (the fridge's side is against the west wall too)
        self.assertIn((2.35, 3.0, 1.85, H), [(z.u0, z.u1, z.z0, z.z1) for z in west if z.role == pf.ABOVE])

    def test_the_skirting_stops_at_the_units(self):
        zones = room_zones(KITCHEN, self.walls, self.things)
        runs = sorted((z.stretch, z.u0, z.u1) for z in zones if z.role == pf.SKIRTING)
        self.assertEqual(runs, [(0, 3.0, 4.0), (1, 0.0, 3.0), (2, 0.0, 4.0), (3, 0.0, 2.35)])
        self.assertAlmostEqual(sum(u1 - u0 for _s, u0, u1 in runs), 14.0 - 3.0 - 0.65)

    def test_finished_behind_the_units_when_asked(self):
        zones = room_zones(pf.with_options(KITCHEN, {"behind": True}), self.walls, self.things)
        on = [z for z in zones if z.stretch >= 0]
        for i, first in enumerate(on):
            for second in on[i + 1:]:
                self.assertEqual(zn.overlap(first, second), 0.0)
        self.assertAlmostEqual(total(zones), 14.0 * H)      # (the whole of the walls)
        self.assertAlmostEqual(sum(z.width for z in zones if z.role == pf.SKIRTING), 14.0)
        self.assertAlmostEqual(total(zones, pf.ZONE), 1.2 * 0.55 + 1.2 * 0.60)

    def test_a_kitchen_with_no_bench_has_no_bench_zone(self):
        zones = room_zones(KITCHEN, self.walls, [])
        self.assertEqual([z for z in zones if z.role == pf.ZONE], [])
        self.assertAlmostEqual(sum(z.width for z in zones if z.role == pf.SKIRTING), 14.0)

    def test_another_splash_and_none(self):
        zones = room_zones(pf.with_options(KITCHEN, {"splash": "azulejo_20x20"}), self.walls, self.things)
        self.assertEqual({z.finish for z in zones if z.role == pf.ZONE}, {"azulejo_20x20"})
        zones = room_zones(pf.with_options(KITCHEN, {"splash": pf.NONE}), self.walls, self.things)
        self.assertEqual([z for z in zones if z.role == pf.ZONE], [])
        paint = sorted((z.u0, z.u1, z.z0, z.z1) for z in zones if z.stretch == 0 and z.role == pf.ABOVE)
        self.assertIn((1.8, 3.0, 0.9, H), paint)            # (no tiles: the paint comes down to the bench's top)

class Joints(unittest.TestCase):
    """(0.687) The walls' finishes on the floor's, under the ceiling's; the corners, no finish over another."""

    def setUp(self):
        self.walls = box(3.0, 2.0)

    def test_on_the_floor_and_under_the_ceiling(self):
        zones = zn.room_zones(BATH, self.walls, [])
        up, down = zn.floor_top(BATH), zn.thickness(BATH.ceiling)     # (0.689: its waterproofing under the floor)
        self.assertAlmostEqual(up, zn.thickness(BATH.floor) + pf.WATERPROOFING)
        self.assertGreater(up, 0.005)
        tiles = [z for z in zones if z.role == pf.WALLS]
        above = [z for z in zones if z.role == pf.ABOVE]
        self.assertEqual({(z.z0, z.z1) for z in tiles}, {(round(up, 3), 2.10)})   # (its height over the slab kept)
        self.assertEqual({z.z1 for z in above}, {round(H - down, 3)})
        general = pf.PROFILES["geral"]
        skirting = [z for z in zn.room_zones(general, self.walls, []) if z.role == pf.SKIRTING]
        h = cf.finish(general.skirting).h
        self.assertEqual({(z.z0, z.z1) for z in skirting},
                         {(round(zn.thickness(general.floor), 3), round(zn.thickness(general.floor) + h, 3))})

    def test_the_inside_corners_the_thinner_butts(self):
        zones = zn.room_zones(BATH, self.walls, [])
        cuts = zn.corners(zones, self.walls)
        t = zn.thickness("azulejo_30x60")
        tiles = {z.stretch: z for z in zones if z.role == pf.WALLS}
        # the same tiles round each corner: the second in the ring butts against the first, at its start
        for k in range(4):
            self.assertEqual(cuts[tiles[k]], [("a", round(t, 5), tiles[k].z0, tiles[k].z1)])
        self.assertEqual(zn.corner_kind(self.walls[0], self.walls[1]), zn.INSIDE)
        self.assertIsNone(zn.corner_kind(self.walls[0], self.walls[2]))

    def test_the_tiles_go_through_and_the_render_butts_against_them(self):
        tray = zn.Thing("tray", "base_duche", rect(0.0, 0.0, 0.8, 0.8), 0.0, 0.05, "Base de duche")
        profile = pf.with_options(BATH, {"above": "reboco_pintado"})
        zones = zn.room_zones(profile, self.walls, [tray])
        cuts = zn.corners(zones, self.walls)
        shower = {z.stretch: z for z in zones if z.role == pf.ZONE}     # (on the west and the south walls)
        render_w = [z for z in zones if z.stretch == 3 and z.role == pf.ABOVE]
        # round the south-west corner the shower's tiles (south) meet the shower's tiles (west): the south ones butt
        t_tile, t_render = zn.thickness("azulejo_30x60"), zn.thickness("reboco_pintado")
        self.assertIn(("a", round(t_tile, 5), shower[0].z0, shower[0].z1), cuts[shower[0]])
        self.assertTrue(render_w)                           # (and every cut within its zone, by a thickness there)
        for zone, ends in cuts.items():
            for end, depth, z0, z1 in ends:
                self.assertGreater(z1, z0)
                self.assertGreaterEqual(z0, zone.z0 - 1e-9)
                self.assertLessEqual(z1, zone.z1 + 1e-9)
                self.assertIn(round(depth, 5), (round(t_tile, 5), round(t_render, 5),
                                                 round(zn.thickness("pintura_branca"), 5)))

    def test_an_outside_corner_the_thicker_is_carried_on(self):
        # a room with a pier: an L — the corner at (2, 1) turns its back to the room
        ring = ((0.0, 0.0), (3.0, 0.0), (3.0, 2.0), (2.0, 2.0), (2.0, 1.0), (0.0, 1.0))
        walls = [zn.Stretch(k, ring[k], ring[(k + 1) % 6], H, "w{}".format(k)) for k in range(6)]
        self.assertEqual(zn.corner_kind(walls[3], walls[4]), zn.OUTSIDE)
        zones = zn.room_zones(pf.PROFILES["geral"], walls, [])
        cuts = zn.corners(zones, walls)
        carried = [(z.stretch, q) for z, ends in cuts.items() for q in ends if q[1] < 0]
        self.assertTrue(carried)
        self.assertEqual({s for s, (end, _d, _a, _b) in carried if end == "b"} | {s + 1 for s, (end, _d, _a, _b)
                                                                                  in carried if end == "a"}, {3})

if __name__ == "__main__":
    unittest.main()
