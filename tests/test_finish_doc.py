"""0.684 — AutoFinishing on a project (docs/ARQSYNTH_AUTOFINISHING.md): a bathroom and a kitchen finished through
the command — each zone one of the program's Revestimentos on the face of the wall that looks into the room, its
openings taken off, tied to its wall and its room, marked with the rule it comes from —, run again, undone, changed
by hand, locked, set against the equipment as it is now, measured. The zones alone: tests/test_finish_core.py."""

import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

import ifcopenshell.util.element  # noqa: E402

from arqbim.core import covering_finishes as cf  # noqa: E402
from arqbim.core.finish import profiles as pf  # noqa: E402
from arqbim.core.finish import zones as zn  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, commands, finish  # noqa: E402
from arqbim.model.document import Document  # noqa: E402

DOOR = catalog.OPENING_BY_KEY["porta_80"]
WINDOW = catalog.OPENING_BY_KEY["janela_120"]
TILE, PAINT, FLOOR, FOOT, SPLASH = "azulejo_30x60", "pintura_branca", "porcelanico_60x60", "rodape_ceramico", \
    "metro_10x20"
RENDER = "reboco_pintado"
UP = zn.thickness(FLOOR)            # (0.687) the walls' finishes stand on the floor's…
UP_BATH = zn.floor_top(pf.PROFILES["is_residencial"])   # (0.689) …a bathroom's on its waterproofing too
DOWN = zn.thickness(RENDER)         # …and stop under the ceiling's (no slab over these rooms: a render, 2 cm)


def room_of(width, depth, name, door_at=0.5, window_at=1.5):
    """A room `width` × `depth` between axes (20 cm walls: 20 cm less inside), a door (80 × 210, opening in) in its
    south wall, a window (120 × 120, sill 1,00) in its north wall: (doc, room, walls)."""
    doc = Document()
    walls = bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0.0, 0.0), (width, 0.0, 0.0), (width, depth, 0.0),
                                                           (0.0, depth, 0.0))], catalog.BY_KEY["parede_alv_20"])
    frame = bim.wall_frame(doc, walls[0])
    bim.add_opening(doc, walls[0], DOOR, frame, frame.x0 + door_at, -1)
    if window_at is not None:
        frame = bim.wall_frame(doc, walls[2])
        bim.add_opening(doc, walls[2], WINDOW, frame, frame.x0 + window_at, -1)
    room = bim.add_room(doc, (width / 2.0, depth / 2.0), name)
    return doc, room, walls


def run(doc, command, params=None, **more):
    result = commands.run(doc, command, params or {}, **more)
    assert result.ok, result.message
    return result


def made(doc, room):
    return finish.existing(doc).get(room, [])


def net(doc, guid):
    e = doc.ifc.by_guid(guid)
    return float(ifcopenshell.util.element.get_psets(e)["Qto_CoveringBaseQuantities"]["GrossArea"])


def corners(doc, room, roles=None):
    """(0.687) m² taken off the walls' finishes at the room's corners (butting) less what was carried on past them."""
    return sum(d * (c1 - c0) for m in made(doc, room) if roles is None or m.stamp["role"] in roles
               for _end, d, c0, c1 in m.stamp.get("ends", ()))


def area(doc, room, role=None, finish_key=None, rule=None):
    """m² laid (the openings taken off) of a room's zones of a role, a finish, a rule."""
    return sum(net(doc, m.guid) for m in made(doc, room)
               if (role is None or m.stamp["role"] == role) and (finish_key is None or m.finish == finish_key)
               and (rule is None or m.stamp["rule"] == rule))


class Bathroom(unittest.TestCase):
    """A bathroom 3,00 × 2,40 m inside: 10,80 m of walls, a door 0,80 × 2,10 and a window 1,20 × 1,20 at 1,00."""

    def setUp(self):
        self.doc, self.room, self.walls = room_of(3.2, 2.6, "Casa de banho")
        self.info = self.doc.ifc.space_info(self.room)
        self.height = float(self.info["height"])
        self.perimeter = 2 * (3.0 + 2.4)

    def furnish(self, bath="duche"):
        return run(self.doc, "doc.furnish.rooms", {"bath": bath})

    def tray(self):
        return next(i for i in finish.read(self.doc, self.room).things if i.piece in ("base_duche", "banheira"))

    def test_the_room_is_read_with_the_faces_that_look_into_it(self):
        found = finish.read(self.doc, self.room)
        self.assertEqual((found.room.use, len(found.stretches), found.open_sides), ("sanitario", 4, 0))
        self.assertAlmostEqual(sum(s.length for s in found.stretches), self.perimeter, places=2)
        self.assertEqual(sorted(s.host for s in found.stretches), sorted(self.walls))
        centre = np.array((1.6, 1.3))
        for s in found.stretches:                           # (each face's normal points into the room)
            _outline, _holes, normal = found.faces[s.index]
            mid = (np.array(s.a) + np.array(s.b)) / 2.0
            self.assertGreater(float((centre - mid) @ np.asarray(normal)[:2]), 0.0)

    def test_finished_with_its_profile(self):
        self.furnish()
        doc, room = self.doc, self.room
        mark = doc.undo_mark()
        result = run(doc, "doc.finish.rooms")
        told = result.data["rooms"][0]
        self.assertEqual((told["profile"], told["mode"], doc.undo_mark() - mark), ("is_residencial", pf.HEIGHT, 1))
        self.assertEqual(len(result.created), len(made(doc, room)))
        self.assertEqual(result.data["finished"], 1)
        # its floor and its ceiling: the room's own area
        self.assertAlmostEqual(area(doc, room, pf.FLOOR), 3.0 * 2.4, delta=0.02)
        self.assertAlmostEqual(area(doc, room, pf.CEILING), 3.0 * 2.4, delta=0.02)
        self.assertEqual({m.finish for m in made(doc, room) if m.stamp["role"] == pf.FLOOR}, {FLOOR})
        # its walls: tiles and paint together are the whole of them less the door and the window
        # (0.687: from the floor's finish to the ceiling's, less what butts in the corners — some cm² a corner)
        walls = self.perimeter * (self.height - UP_BATH - DOWN) - DOOR.width * (DOOR.height - UP_BATH) \
            - WINDOW.width * WINDOW.height
        on = (pf.WALLS, pf.ABOVE, pf.ZONE)
        on_walls = sum(net(doc, m.guid) for m in made(doc, room) if m.stamp["role"] in on)
        cut = corners(doc, room, on)
        self.assertAlmostEqual(on_walls, walls - cut, delta=0.02)
        self.assertTrue(0.05 < cut < 4 * self.height * 0.02, cut)
        self.assertEqual(area(doc, room, pf.SKIRTING), 0.0)
        # the shower tray's two walls: tiled to the ceiling, 80 cm each
        tray = self.tray()
        shower = [m for m in made(doc, room) if m.stamp["rule"] == "duche"]
        self.assertEqual(len(shower), 2)
        for m in shower:
            self.assertEqual((m.finish, m.stamp["sources"], m.stamp["rect"][4]), (TILE, [tray.key], round(UP_BATH, 3)))
            self.assertAlmostEqual(m.stamp["rect"][5], self.height - DOWN, places=3)
            self.assertAlmostEqual(finish.length_of(m.stamp["rect"]), 0.8, delta=0.02)
        # beside it: tiles to 2,10 m, paint above
        gross_tiles = sum(m.stamp["gross"] for m in made(doc, room) if m.stamp["role"] == pf.WALLS)
        self.assertAlmostEqual(gross_tiles, (self.perimeter - 1.6) * (2.10 - UP_BATH), delta=0.05)
        gross_paint = sum(m.stamp["gross"] for m in made(doc, room) if m.stamp["role"] == pf.ABOVE)
        self.assertAlmostEqual(gross_paint, (self.perimeter - 1.6) * (self.height - DOWN - 2.10), delta=0.05)
        self.assertEqual({m.finish for m in made(doc, room) if m.stamp["role"] == pf.ABOVE}, {PAINT})

    def test_each_zone_is_a_covering_of_the_model(self):
        self.furnish()
        doc, room = self.doc, self.room
        run(doc, "doc.finish.rooms")
        kinds = {}
        for m in made(doc, room):
            e = doc.ifc.by_guid(m.guid)
            self.assertTrue(e.is_a("IfcCovering"))
            self.assertEqual(doc.ifc.kind_of(m.guid), "tiled_covering")
            self.assertEqual(e.CoversSpaces[0].RelatingSpace.GlobalId, room)      # (tied to its room…)
            kind = ifcopenshell.util.element.get_predefined_type(e)
            kinds[m.stamp["role"]] = kind
            if m.stamp["role"] in (pf.FLOOR, pf.CEILING):
                self.assertFalse(e.CoversElements)
            else:                                           # (…and a wall's to its wall)
                self.assertIn(e.CoversElements[0].RelatingBuildingElement.GlobalId, self.walls)
            self.assertIsNotNone(ifcopenshell.util.element.get_type(e))
            self.assertIsNotNone(ifcopenshell.util.element.get_material(e, should_skip_usage=True))
            self.assertIn(cf.finish(m.finish).name_pt, e.Name)
        self.assertEqual((kinds[pf.FLOOR], kinds[pf.CEILING], kinds[pf.WALLS]), ("FLOORING", "CEILING", "CLADDING"))
        words = doc.ifc.space_info(room)["finishes"]       # (the room's own data: the «Acabamentos» table reads it)
        self.assertEqual(words["FloorCovering"], cf.finish(FLOOR).name_pt)
        self.assertIn(cf.finish(TILE).name_pt, words["WallCovering"])
        self.assertIn(cf.finish(PAINT).name_pt, words["WallCovering"])

    def test_the_door_and_the_window_are_taken_off(self):
        doc, room = self.doc, self.room
        result = run(doc, "doc.finish.rooms")              # (no equipment: every wall tiles to 2,10 m and paint)
        told = result.data["rooms"][0]
        self.assertIn("no_equipment", told["notes"])
        tiles = [z for z in told["zones"] if z["role"] == pf.WALLS]
        self.assertEqual(len({z["host"] for z in tiles}), 4)
        self.assertEqual(len(tiles), 5)                     # (the door, from the floor to 2,10: its wall's in two)
        gross = sum(z["gross"] for z in tiles)
        self.assertAlmostEqual(gross, self.perimeter * (2.10 - UP_BATH), delta=0.02)
        # of the tiles: the whole door (2,10 high) and the window from its sill (1,00) to 2,10 — and the corners
        off = DOOR.width * (2.10 - UP_BATH) + WINDOW.width * (2.10 - WINDOW.sill) + corners(doc, room, (pf.WALLS,))
        self.assertAlmostEqual(sum(z["net"] for z in tiles), gross - off, delta=0.02)
        self.assertAlmostEqual(area(doc, room, pf.WALLS), gross - off, delta=0.02)
        # of the paint above: the window from 2,10 to its head (2,20)
        paint = [z for z in told["zones"] if z["role"] == pf.ABOVE]
        off = WINDOW.width * (WINDOW.sill + WINDOW.height - 2.10) + corners(doc, room, (pf.ABOVE,))
        self.assertAlmostEqual(sum(z["net"] for z in paint), self.perimeter * (self.height - DOWN - 2.10) - off,
                               delta=0.02)

    def test_asked_twice_nothing_changes(self):
        self.furnish()
        doc, room = self.doc, self.room
        first = run(doc, "doc.finish.rooms")
        before = sorted(m.guid for m in made(doc, room))
        mark = doc.undo_mark()
        again = run(doc, "doc.finish.rooms")
        self.assertEqual((again.created, again.removed, doc.undo_mark()), ([], [], mark))
        self.assertEqual(again.data["unchanged"], len(first.created))
        self.assertEqual(sorted(m.guid for m in made(doc, room)), before)
        self.assertEqual(again.data["rooms"][0]["zones"][0]["state"], "kept")

    def test_undone_and_done_again(self):
        self.furnish()
        doc, room = self.doc, self.room
        result = run(doc, "doc.finish.rooms")
        n = len(result.created)
        doc.undo()
        self.assertEqual((made(doc, room), finish.room_stamp(doc, room)), ([], None))
        self.assertEqual(doc.ifc.space_info(room)["finishes"]["FloorCovering"], "")
        doc.redo()
        self.assertEqual(len(made(doc, room)), n)
        self.assertEqual(finish.room_stamp(doc, room)["profile"], "is_residencial")

    def test_a_preview_makes_nothing(self):
        self.furnish()
        doc, room = self.doc, self.room
        mark, before = doc.undo_mark(), len(doc.objects)
        tried = run(doc, "doc.finish.rooms", preview=True)
        self.assertEqual((doc.undo_mark(), len(doc.objects), made(doc, room)), (mark, before, []))
        self.assertTrue(tried.data["would_change"])
        self.assertGreater(tried.data["new"], 8)
        done = run(doc, "doc.finish.rooms")
        self.assertEqual(len(done.created), tried.data["new"])
        self.assertAlmostEqual(tried.data["area"],
                               2 * 3.0 * 2.4 + self.perimeter * (self.height - UP_BATH - DOWN)
                               - DOOR.width * (DOOR.height - UP_BATH) - WINDOW.width * WINDOW.height
                               - corners(doc, room), delta=0.03)
        self.assertFalse(run(doc, "doc.finish.rooms", preview=True).data["would_change"])

    def test_to_the_ceiling_and_the_wet_zones_only(self):
        self.furnish()
        doc, room = self.doc, self.room
        run(doc, "doc.finish.rooms")
        floor = [m.guid for m in made(doc, room) if m.stamp["role"] == pf.FLOOR]
        result = run(doc, "doc.finish.rooms", {"mode": "ceiling"})
        self.assertEqual({m.finish for m in made(doc, room) if m.stamp["role"] in (pf.WALLS, pf.ZONE)}, {TILE})
        self.assertEqual(area(doc, room, pf.ABOVE), 0.0)
        self.assertEqual([m.guid for m in made(doc, room) if m.stamp["role"] == pf.FLOOR], floor)   # (as it was)
        self.assertGreater(result.data["unchanged"], 0)
        # what the room was asked stays: asked again with nothing said, nothing changes
        mark = doc.undo_mark()
        again = run(doc, "doc.finish.rooms")
        self.assertEqual((again.created, again.removed, doc.undo_mark()), ([], [], mark))
        self.assertEqual(again.data["rooms"][0]["mode"], pf.TO_CEILING)
        # the wet zones only: paint, a skirting at its foot, the shower's walls and behind the basin tiled
        run(doc, "doc.finish.rooms", {"mode": "wet"})
        rules = sorted({m.stamp["rule"] for m in made(doc, room) if m.stamp["role"] == pf.ZONE})
        self.assertEqual(rules, ["duche", "lavatorio"])
        self.assertEqual({m.finish for m in made(doc, room) if m.stamp["role"] == pf.SKIRTING}, {FOOT})
        self.assertEqual(area(doc, room, pf.WALLS), 0.0)
        basin = next(m for m in made(doc, room) if m.stamp["rule"] == "lavatorio")
        self.assertEqual(tuple(basin.stamp["rect"][4:]), (round(UP_BATH, 3), pf.BASIN_HEIGHT))
        self.assertAlmostEqual(finish.length_of(basin.stamp["rect"]), 0.60 + 2 * pf.BASIN_SIDE, delta=0.03)

    def test_another_height_and_other_finishes(self):
        doc, room = self.doc, self.room
        result = run(doc, "doc.finish.rooms", {"wall_height": 1.5, "floor": "marmore_60x60", "ceiling": "none"})
        self.assertEqual({m.finish for m in made(doc, room) if m.stamp["role"] == pf.FLOOR}, {"marmore_60x60"})
        self.assertEqual(area(doc, room, pf.CEILING), 0.0)
        gross = sum(m.stamp["gross"] for m in made(doc, room) if m.stamp["role"] == pf.WALLS)
        self.assertAlmostEqual(gross, self.perimeter * (1.5 - zn.thickness("marmore_60x60") - pf.WATERPROOFING),
                               delta=0.02)
        self.assertEqual(result.data["rooms"][0]["wall_height"], 1.5)
        wrong = commands.run(doc, "doc.finish.rooms", {"floor": "kryptonite"})
        self.assertFalse(wrong.ok)
        self.assertIn("kryptonite", wrong.message)

    def test_the_equipment_changes_and_only_what_depends_on_it_is_made_again(self):
        self.furnish("duche")
        doc, room = self.doc, self.room
        run(doc, "doc.finish.rooms")
        self.assertEqual(run(doc, "doc.finish.check").data["current"], 1)
        before = {m.stamp["id"]: m.guid for m in made(doc, room)}
        self.furnish("banheira")                            # (a bath where the tray was: other walls, another length)
        checked = run(doc, "doc.finish.check")
        self.assertEqual((checked.data["current"], checked.data["stale"]), (0, 1))
        self.assertEqual([i["code"] for i in checked.data["issues"] if i["level"] == "warning"], ["stale"])
        self.assertEqual(sorted(m.guid for m in made(doc, room)), sorted(before.values()))     # (it changed nothing)
        mark = doc.undo_mark()
        result = run(doc, "doc.finish.rooms", {"update": True})
        self.assertEqual(doc.undo_mark() - mark, 1)
        self.assertGreater(len(result.created), 0)
        self.assertGreater(len(result.removed), 0)
        after = {m.stamp["id"]: m.guid for m in made(doc, room)}
        same = set(before) & set(after)
        self.assertTrue(any(i.startswith("floor") for i in same))     # (0.688: «floor:o…» — with its grid)
        self.assertIn("ceiling", same)
        for ident in same:                                  # (what did not change is the element it was)
            self.assertEqual(before[ident], after[ident])
        self.assertEqual(result.data["unchanged"], len(same))
        self.assertEqual(run(doc, "doc.finish.check").data["current"], 1)
        bath = self.tray()
        self.assertEqual(bath.piece, "banheira")
        for m in made(doc, room):
            if m.stamp["rule"] == "duche":
                self.assertEqual(m.stamp["sources"], [bath.key])

    def test_a_window_put_in_after_is_taken_off_by_itself(self):
        doc, room = self.doc, self.room
        run(doc, "doc.finish.rooms")
        before = area(doc, room, pf.WALLS)
        frame = bim.wall_frame(doc, self.walls[1])          # (the east wall: a second window)
        bim.add_opening(doc, self.walls[1], WINDOW, frame, frame.x0 + 0.6, -1)
        after = area(doc, room, pf.WALLS)
        self.assertAlmostEqual(before - after, WINDOW.width * (2.10 - WINDOW.sill), delta=0.05)
        self.assertEqual(run(doc, "doc.finish.check").data["current"], 1)     # (the zones are the same ones)

    def test_what_the_architect_changed_or_locked_stays(self):
        self.furnish()
        doc, room = self.doc, self.room
        run(doc, "doc.finish.rooms")
        tiles = [m for m in made(doc, room) if m.stamp["role"] == pf.WALLS]
        stone, held = tiles[0].guid, tiles[1].guid
        bim.set_covering(doc, stone, finish="pedra_60x40")  # (by hand: stone on one wall)
        locked = run(doc, "doc.finish.lock", {"elements": [held]})
        self.assertEqual((locked.changed, finish.locked(doc, held)), ([held], True))
        self.assertEqual(run(doc, "doc.finish.lock", {"elements": [held]}).data["already"], 1)
        again = run(doc, "doc.finish.rooms")
        self.assertEqual((again.created, again.removed, again.data["by_hand"]), ([], [], 1))
        self.assertEqual(doc.ifc.tiled_params(stone)["finish"], "pedra_60x40")
        self.assertEqual(run(doc, "doc.finish.check").data["current"], 1)
        # the profile asked otherwise: the locked one stays as it is, the one changed by hand goes with its zone
        run(doc, "doc.finish.rooms", {"mode": "ceiling"})
        self.assertIsNotNone(doc.ifc.by_guid(held))
        self.assertTrue(any(i["code"] == "locked_over" for i in run(doc, "doc.finish.check").data["issues"]))
        cleared = run(doc, "doc.finish.clear")
        self.assertEqual(cleared.data["kept_locked"], 1)
        self.assertEqual([m.guid for m in made(doc, room)], [held])
        run(doc, "doc.finish.lock", {"elements": [room], "locked": False})
        self.assertFalse(finish.locked(doc, held))
        none = commands.run(doc, "doc.finish.lock", {"elements": []})
        self.assertFalse(none.ok)

    def test_taken_away(self):
        self.furnish()
        doc, room = self.doc, self.room
        result = run(doc, "doc.finish.rooms")
        mark = doc.undo_mark()
        cleared = run(doc, "doc.finish.clear")
        self.assertEqual((cleared.data["objects"], doc.undo_mark() - mark), (len(result.created), 1))
        self.assertEqual((made(doc, room), finish.room_stamp(doc, room)), ([], None))
        self.assertEqual(doc.ifc.space_info(room)["finishes"]["FloorCovering"], "")
        self.assertEqual(run(doc, "doc.finish.clear").data["objects"], 0)
        self.assertEqual(doc.undo_mark() - mark, 1)

    def test_what_it_takes(self):
        self.furnish()
        doc, room = self.doc, self.room
        run(doc, "doc.finish.rooms")
        mark = doc.undo_mark()
        q = run(doc, "doc.finish.quantities").data
        self.assertEqual(doc.undo_mark(), mark)
        rows = {r["finish"]: r for r in q["totals"]}
        self.assertEqual(sorted(rows), sorted([FLOOR, TILE, PAINT, RENDER]))    # (0.685: no slab over it: a render)
        self.assertAlmostEqual(q["net"], sum(net(doc, m.guid) for m in made(doc, room)), places=4)
        tile = rows[TILE]
        self.assertAlmostEqual(tile["net"], area(doc, room, finish_key=TILE), places=4)
        self.assertGreater(tile["gross"], tile["net"])      # (the door and the window)
        self.assertGreaterEqual(tile["buy"], tile["net"])   # (a cut piece is a whole one bought)
        self.assertEqual(tile["pieces"], tile["whole"] + tile["cut"])
        self.assertGreater(tile["cut"], 0)
        self.assertGreater(tile["glue_kg"], 0.0)
        paint = rows[PAINT]                                 # (no yield in the material: not known, never guessed)
        self.assertTrue(paint["seamless"])
        self.assertEqual((paint["buy"], paint["pieces"], paint["glue_kg"], paint["consumption"]),
                         (None, None, None, None))
        self.assertAlmostEqual(paint["net"], area(doc, room, finish_key=PAINT), places=4)
        self.assertEqual(sorted(q["notes"]), ["generic_figures", "yield_missing"])
        by_role = {(r["role"], r["finish"]) for r in q["rooms"][0]["rows"]}
        self.assertIn((pf.FLOOR, FLOOR), by_role)
        self.assertIn((pf.ZONE, TILE), by_role)

    def test_written_and_read_again(self):
        self.furnish()
        doc, room = self.doc, self.room
        result = run(doc, "doc.finish.rooms")
        path = os.path.join(tempfile.mkdtemp(), "acabamentos.ifc")
        doc.ifc.file.write(path)
        import ifcopenshell
        f = ifcopenshell.open(path)
        for guid in result.created:
            e = f.by_guid(guid)
            self.assertTrue(e.is_a("IfcCovering"))
            self.assertEqual(e.CoversSpaces[0].RelatingSpace.GlobalId, room)
            psets = ifcopenshell.util.element.get_psets(e)
            self.assertGreater(psets["Qto_CoveringBaseQuantities"]["GrossArea"], 0.0)
            self.assertIn("Acabar", psets["ArqSynth_Parametros"])


class Kitchen(unittest.TestCase):
    """A kitchen 3,00 × 3,60 m inside, furnished by AutoFurnishing (a bench with its wall units, a fridge)."""

    def setUp(self):
        self.doc, self.room, self.walls = room_of(3.2, 3.8, "Cozinha", window_at=1.0)
        run(self.doc, "doc.furnish.rooms")
        self.found = finish.read(self.doc, self.room)
        self.height = float(self.found.info["height"])

    def test_the_bench_is_read_with_its_top(self):
        base = [t for t in self.found.things if t.piece == "armario_base"]
        self.assertGreater(len(base), 1)
        tops = {round(t.top, 3) for t in self.found.things if t.piece in ("armario_base", "lava_loica", "placa",
                                                                         "maquina_loica", "forno")}
        self.assertEqual(len(tops), 1)                      # (all under one worktop: one top)
        self.assertTrue(0.85 <= tops.pop() <= 0.95)

    def test_finished_with_its_profile(self):
        doc, room = self.doc, self.room
        mark = doc.undo_mark()
        result = run(doc, "doc.finish.rooms")
        told = result.data["rooms"][0]
        self.assertEqual((told["profile"], doc.undo_mark() - mark), ("cozinha_residencial", 1))
        self.assertNotIn("no_equipment", told["notes"])
        top = next(t.top for t in self.found.things if t.piece == "armario_base")
        splash = [m for m in made(doc, room) if m.stamp["rule"] == "bancada"]
        self.assertGreater(len(splash), 0)
        hanging = [t for t in self.found.things if t.base > top + 0.05]
        for m in splash:                                    # (from the bench's top to what hangs over it, or 60 cm)
            z0, z1 = m.stamp["rect"][4:]
            self.assertEqual(m.finish, SPLASH)
            self.assertAlmostEqual(z0, top, places=3)
            self.assertLessEqual(z1, top + pf.SPLASH + 1e-6)
            self.assertTrue(abs(z1 - (top + pf.SPLASH)) < 1e-3 or any(abs(z1 - t.base) < 1e-3 for t in hanging))
        # nothing behind the units: no zone of the room starts under the bench's top where a base unit stands
        from shapely.geometry import LineString, Polygon
        units = [Polygon(t.ring) for t in self.found.things if t.piece in ("armario_base", "frigorifico")]
        for m in made(doc, room):
            if m.stamp["role"] in (pf.FLOOR, pf.CEILING):
                continue
            ax, ay, bx, by, z0, _z1 = m.stamp["rect"]
            line = LineString([(ax, ay), (bx, by)])
            shrunk = line.interpolate(0.03).coords[0], line.interpolate(line.length - 0.03).coords[0]
            if z0 < top - 0.01:
                for unit in units:
                    self.assertGreater(unit.distance(LineString(shrunk)), 0.02, m.stamp)
        self.assertEqual({m.finish for m in made(doc, room) if m.stamp["role"] == pf.ABOVE}, {"pintura_branca"})
        self.assertEqual({m.finish for m in made(doc, room) if m.stamp["role"] == pf.SKIRTING}, {FOOT})
        # the skirting: shorter than the walls less the door — it stops at the units too
        length = next(a["length"] for a in told["areas"] if a["role"] == pf.SKIRTING)
        self.assertLess(length, 2 * (3.0 + 3.6) - DOOR.width - 1.0)
        self.assertGreater(length, 2.0)
        self.assertEqual(run(doc, "doc.finish.check").data["current"], 1)

    def test_behind_the_units_when_asked(self):
        doc, room = self.doc, self.room
        run(doc, "doc.finish.rooms")
        bare = sum(m.stamp["gross"] for m in made(doc, room) if m.stamp["role"] not in (pf.FLOOR, pf.CEILING))
        run(doc, "doc.finish.rooms", {"behind": True})
        full = sum(m.stamp["gross"] for m in made(doc, room) if m.stamp["role"] not in (pf.FLOOR, pf.CEILING))
        self.assertAlmostEqual(full, 2 * (3.0 + 3.6) * (self.height - UP - DOWN), delta=0.05)
        self.assertLess(bare, full - 1.0)

    def test_what_it_takes_with_the_skirtings_length(self):
        doc, room = self.doc, self.room
        told = run(doc, "doc.finish.rooms").data["rooms"][0]
        q = run(doc, "doc.finish.quantities").data
        rows = {r["finish"]: r for r in q["totals"]}
        self.assertEqual(sorted(rows), sorted([FLOOR, PAINT, FOOT, SPLASH, RENDER]))
        length = next(a["length"] for a in told["areas"] if a["role"] == pf.SKIRTING)
        self.assertAlmostEqual(rows[FOOT]["length"], length, delta=0.02)
        self.assertGreater(rows[SPLASH]["pieces"], 10)


class Rooms(unittest.TestCase):
    def test_a_room_whose_use_has_no_profile_is_said_not_finished(self):
        doc, room, _walls = room_of(4.2, 3.7, "Lavandaria")    # (0.685: a bedroom has the general profile now)
        mark = doc.undo_mark()
        result = run(doc, "doc.finish.rooms")
        self.assertEqual((result.created, doc.undo_mark(), result.data["finished"]), ([], mark, 0))
        self.assertEqual([(w["room"], w["use"]) for w in result.data["without_profile"]], [(room, "lavandaria")])
        checked = run(doc, "doc.finish.check").data
        self.assertEqual((checked["without_profile"], [i["code"] for i in checked["issues"]]), (1, ["no_profile"]))

    def test_a_wall_between_two_rooms_has_each_rooms_finish_on_its_own_face(self):
        doc = Document()
        spec = catalog.BY_KEY["parede_alv_20"]
        outer = bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0.0, 0.0), (6.4, 0.0, 0.0), (6.4, 3.2, 0.0),
                                                               (0.0, 3.2, 0.0))], spec)
        between = bim.add_wall(doc, np.array((3.2, 0.0, 0.0)), np.array((3.2, 3.2, 0.0)), spec)
        bath = bim.add_room(doc, (1.6, 1.6), "Casa de banho")
        kitchen = bim.add_room(doc, (4.8, 1.6), "Cozinha")
        result = run(doc, "doc.finish.rooms")
        self.assertEqual(result.data["finished"], 2)
        on = {}
        for room in (bath, kitchen):
            for m in made(doc, room):
                e = doc.ifc.by_guid(m.guid)
                if m.stamp["role"] in (pf.FLOOR, pf.CEILING):
                    continue
                if e.CoversElements[0].RelatingBuildingElement.GlobalId == between:
                    on.setdefault(room, []).append(m)
        self.assertEqual({m.finish for m in on[bath]}, {TILE, PAINT})        # (tiles and paint on the bathroom's face)
        self.assertEqual({m.finish for m in on[kitchen]}, {FOOT, PAINT})     # (a skirting and paint on the kitchen's)
        xs = {room: {round(m.stamp["rect"][0], 2) for m in on[room]} for room in on}
        self.assertTrue(max(xs[bath]) < 3.2 < min(xs[kitchen]))             # (each on its own side of the wall)
        self.assertTrue(outer)

    def test_the_selected_room_only_and_the_uses_asked(self):
        doc = Document()
        spec = catalog.BY_KEY["parede_alv_20"]
        bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0.0, 0.0), (6.4, 0.0, 0.0), (6.4, 3.2, 0.0),
                                                       (0.0, 3.2, 0.0))], spec)
        bim.add_wall(doc, np.array((3.2, 0.0, 0.0)), np.array((3.2, 3.2, 0.0)), spec)
        bath = bim.add_room(doc, (1.6, 1.6), "Casa de banho")
        kitchen = bim.add_room(doc, (4.8, 1.6), "Cozinha")
        run(doc, "doc.finish.rooms", {"rooms": [kitchen], "selected": True})
        self.assertEqual((len(made(doc, bath)), len(made(doc, kitchen)) > 0), (0, True))
        none = commands.run(doc, "doc.finish.rooms", {"rooms": [], "selected": True})
        self.assertFalse(none.ok)
        run(doc, "doc.finish.rooms", {"uses": ["sanitario"]})
        self.assertGreater(len(made(doc, bath)), 0)
        # a covering chosen stands for its room; update leaves alone what was never finished
        run(doc, "doc.finish.clear", {"rooms": [made(doc, kitchen)[0].guid], "selected": True})
        self.assertEqual((len(made(doc, kitchen)), len(made(doc, bath)) > 0), (0, True))
        updated = run(doc, "doc.finish.rooms", {"update": True})
        self.assertEqual((updated.data["not_finished_before"], updated.created), (1, []))


class General(unittest.TestCase):
    """0.685 — the other rooms: the general profile (a floor, a skirting, a render and a paint) — the render only
    where the wall or the slab has none of its own (never counted twice)."""

    def walls_of(self, wall_type, use_name="Quarto"):
        doc = Document()
        walls = bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0.0, 0.0), (4.2, 0.0, 0.0), (4.2, 3.7, 0.0),
                                                               (0.0, 3.7, 0.0))], catalog.BY_KEY[wall_type])
        frame = bim.wall_frame(doc, walls[0])
        bim.add_opening(doc, walls[0], DOOR, frame, frame.x0 + 0.5, -1)
        room = bim.add_room(doc, (2.1, 1.85), use_name)
        return doc, room, walls

    def test_a_bedroom_painted_on_its_walls_own_render(self):
        doc, room, _walls = self.walls_of("parede_alv_20")
        result = run(doc, "doc.finish.rooms")
        told = result.data["rooms"][0]
        self.assertEqual((told["profile"], result.data["finished"], result.data["without_profile"]),
                         ("geral", 1, []))
        walls = {m.finish for m in made(doc, room) if m.stamp["role"] == pf.ABOVE}
        self.assertEqual(walls, {PAINT})                    # (the masonry wall has its render: a paint only)
        self.assertIn("coat_of_walls", told["notes"])
        for z in told["zones"]:
            if z["role"] == pf.ABOVE:
                self.assertEqual(z["coat"][0], "plaster")
        # the ceiling: no slab over it found — not known, so a render and its paint (said)
        self.assertEqual({m.finish for m in made(doc, room) if m.stamp["role"] == pf.CEILING}, {"reboco_pintado"})
        self.assertIn("render_laid", told["notes"])
        self.assertEqual({m.finish for m in made(doc, room) if m.stamp["role"] == pf.FLOOR}, {FLOOR})
        # the skirting: all round less the door, (0.687) and in each of the four corners one butts against the other
        length = next(a["length"] for a in told["areas"] if a["role"] == pf.SKIRTING)
        self.assertAlmostEqual(length, 2 * (4.0 + 3.5) - DOOR.width - 4 * zn.thickness(FOOT), delta=0.01)
        # the walls: all of them less the door, the skirting at their foot — from the floor's finish to the ceiling's
        height = float(doc.ifc.space_info(room)["height"])
        on_walls = area(doc, room, pf.ABOVE) + area(doc, room, pf.SKIRTING)
        self.assertAlmostEqual(on_walls, 2 * (4.0 + 3.5) * (height - UP - DOWN) - DOOR.width * (DOOR.height - UP)
                               - corners(doc, room), delta=0.02)

    def test_bare_concrete_walls_get_a_render(self):
        doc, room, _walls = self.walls_of("parede_betao_20")
        told = run(doc, "doc.finish.rooms").data["rooms"][0]
        self.assertEqual({m.finish for m in made(doc, room) if m.stamp["role"] == pf.ABOVE}, {"reboco_pintado"})
        self.assertNotIn("coat_of_walls", told["notes"])
        self.assertEqual({z["coat"][0] for z in told["zones"] if z["role"] == pf.ABOVE}, {"concrete"})
        # (0.687) in the corners the render butts as thick as it is laid (2 cm), not as the paint it stands for
        depths = {round(e[1], 4) for m in made(doc, room) if m.stamp["role"] == pf.ABOVE
                  for e in m.stamp.get("ends", ())}
        self.assertEqual(depths, {round(zn.thickness("reboco_pintado"), 4)})

    def test_the_inside_face_is_the_one_read(self):
        doc, room, _walls = self.walls_of("parede_etics_6")    # (ETICS outside, render inside)
        run(doc, "doc.finish.rooms")
        self.assertEqual({m.finish for m in made(doc, room) if m.stamp["role"] == pf.ABOVE}, {PAINT})

    def test_a_concrete_slab_over_it(self):
        doc, room, _walls = self.walls_of("parede_alv_20")
        info = doc.ifc.space_info(room)
        bim.add_slab_outline(doc, [(-0.1, -0.1), (4.3, -0.1), (4.3, 3.8), (-0.1, 3.8)],
                             float(info["level"]) + float(info["height"]), catalog.BY_KEY["laje_15"])
        told = run(doc, "doc.finish.rooms").data["rooms"][0]
        ceiling = [z for z in told["zones"] if z["role"] == pf.CEILING]
        self.assertEqual((ceiling[0]["coat"][0], ceiling[0]["finish"]), ("concrete", "reboco_pintado"))

    def test_asked_again_nothing_changes_and_another_finish_can_be_asked(self):
        doc, room, _walls = self.walls_of("parede_alv_20")
        run(doc, "doc.finish.rooms")
        mark = doc.undo_mark()
        again = run(doc, "doc.finish.rooms")
        self.assertEqual((again.created, again.removed, doc.undo_mark()), ([], [], mark))
        run(doc, "doc.finish.rooms", {"floor": "soalho_carvalho", "skirting": "rodape_madeira"})
        self.assertEqual({m.finish for m in made(doc, room) if m.stamp["role"] in (pf.FLOOR, pf.SKIRTING)},
                         {"soalho_carvalho", "rodape_madeira"})

    def test_a_use_not_given_gets_the_general_profile_said(self):
        doc, room, _walls = self.walls_of("parede_alv_20", "Compartimento 7")
        told = run(doc, "doc.finish.rooms").data["rooms"][0]
        self.assertEqual(told["profile"], "geral")
        self.assertIn("use_unknown", told["notes"])

    def test_a_specialised_use_is_said_not_finished(self):
        doc, room, _walls = self.walls_of("parede_alv_20", "Lavandaria")
        result = run(doc, "doc.finish.rooms")
        self.assertEqual((result.created, result.data["finished"]), ([], 0))
        self.assertEqual([w["use"] for w in result.data["without_profile"]], ["lavandaria"])
        checked = run(doc, "doc.finish.check").data
        self.assertEqual([i["code"] for i in checked["issues"]], ["no_profile"])

    def test_a_whole_flat_bathroom_kitchen_and_the_rest(self):
        doc = Document()
        spec = catalog.BY_KEY["parede_alv_20"]
        bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0.0, 0.0), (9.6, 0.0, 0.0), (9.6, 3.2, 0.0),
                                                       (0.0, 3.2, 0.0))], spec)
        for x in (3.2, 6.4):
            bim.add_wall(doc, np.array((x, 0.0, 0.0)), np.array((x, 3.2, 0.0)), spec)
        rooms = [bim.add_room(doc, (1.6, 1.6), "Casa de banho"), bim.add_room(doc, (4.8, 1.6), "Cozinha"),
                 bim.add_room(doc, (8.0, 1.6), "Sala")]
        result = run(doc, "doc.finish.rooms")
        self.assertEqual([r["profile"] for r in result.data["rooms"]],
                         ["is_residencial", "cozinha_residencial", "geral"])
        self.assertEqual(result.data["finished"], 3)
        self.assertTrue(all(made(doc, r) for r in rooms))


class Automations(unittest.TestCase):
    """The same, through the automation engine — the way the «Automação» tab runs it."""

    def run_flow(self, doc, key, inputs=None, selection=(), trial=False):
        from arqbim.core.automation import native
        from arqbim.model import automation
        flow = native.get(key)
        return flow, automation.run(doc, flow, inputs or {}, automation.context_of(doc, selection=selection),
                                    trial=trial)

    def test_apply_check_quantities_and_what_the_panel_says(self):
        from arqbim.ui import automation_panel
        doc, room, _walls = room_of(3.2, 2.6, "Casa de banho")
        run(doc, "doc.furnish.rooms", {"bath": "duche"})
        mark = doc.undo_mark()
        _flow, tried = self.run_flow(doc, "acabar", trial=True)
        self.assertEqual((tried.state, doc.undo_mark(), made(doc, room)), ("trial", mark, []))
        flow, done = self.run_flow(doc, "acabar")
        self.assertEqual((done.state, doc.undo_mark() - mark), ("done", 1))
        words = automation_panel.run_words(done, flow)
        self.assertIn("em 1 compartimento(s)", words)
        self.assertIn("Casa de banho (Instalação sanitária residencial)", words)
        self.assertIn("Zona de duche", words)
        self.assertIn("Azulejo 30 × 60", words)
        again_flow, again = self.run_flow(doc, "acabar")
        self.assertEqual((again.state, again.undo_steps), ("done", 0))
        self.assertIn("como estavam", automation_panel.run_words(again, again_flow))
        flow, checked = self.run_flow(doc, "verificar_acabamentos")
        self.assertIn("1 em dia", automation_panel.run_words(checked, flow))
        flow, counted = self.run_flow(doc, "quantidades_acabamentos")
        words = automation_panel.run_words(counted, flow)
        self.assertIn("Azulejo 30 × 60", words)
        self.assertIn("rendimento", words)                  # (the paint: what it takes is not known)
        flow, up = self.run_flow(doc, "acabar", {"walls": "ceiling"})
        self.assertEqual(up.state, "done")
        self.assertEqual(area(doc, room, pf.ABOVE), 0.0)
        flow, updated = self.run_flow(doc, "atualizar_acabamentos")
        self.assertEqual((updated.state, updated.undo_steps), ("done", 0))
        one = made(doc, room)[0].guid
        flow, locked = self.run_flow(doc, "trancar_acabamentos", selection=[one])
        self.assertEqual((locked.state, finish.locked(doc, one)), ("done", True))
        flow, cleared = self.run_flow(doc, "tirar_acabamentos")
        self.assertEqual([m.guid for m in made(doc, room)], [one])
        flow, unlocked = self.run_flow(doc, "destrancar_acabamentos", selection=[one])
        self.assertFalse(finish.locked(doc, one))

    def test_the_group_is_in_the_library(self):
        from arqbim.core.automation import native
        keys = [f.uid.split("-", 1)[-1] for f in native.all_flows() if f.category == "finishing"]
        self.assertEqual(keys, ["acabar", "atualizar_acabamentos", "verificar_acabamentos",
                                "quantidades_acabamentos", "comparar_paginacoes", "acabar_estudo",
                                "acabar_bim_do_estudo", "substituir_materiais", "plantas_acabamentos",
                                "alcados_interiores", "tirar_acabamentos", "trancar_acabamentos", "destrancar_acabamentos"])
        # (0.690: the finish plans; 0.696: replacing a material; 0.700: the concept's finishes)

class Joints(unittest.TestCase):
    """0.687 — the joints as built: no two finishes take the same room — the walls' on the floor's, under the
    ceiling's, one against the other in the corners —, and the cut kept when a covering follows its wall."""

    def setUp(self):
        self.doc, self.room, self.walls = room_of(4.2, 3.7, "Quarto", window_at=None)
        run(self.doc, "doc.finish.rooms")

    def bounds(self, m):
        return np.asarray(self.doc.get(m.guid).mesh.bounds(), dtype=float)

    def test_nothing_over_anything(self):
        doc, room = self.doc, self.room
        on = [m for m in made(doc, room) if m.stamp["role"] not in (pf.FLOOR, pf.CEILING)]
        floor = next(m for m in made(doc, room) if m.stamp["role"] == pf.FLOOR)
        ceiling = next(m for m in made(doc, room) if m.stamp["role"] == pf.CEILING)
        top, under = self.bounds(floor)[1][2], self.bounds(ceiling)[0][2]
        self.assertGreater(top, 0.005)
        for m in on:                                        # (on the floor's finish, under the ceiling's)
            lo, hi = self.bounds(m)
            self.assertGreaterEqual(lo[2], top - 1e-4, m.stamp)
            self.assertLessEqual(hi[2], under + 1e-4, m.stamp)
        for i, first in enumerate(on):                      # (in the corners: they touch, never one in another)
            a = self.bounds(first)
            for second in on[i + 1:]:
                b = self.bounds(second)
                inside = np.minimum(a[1], b[1]) - np.maximum(a[0], b[0])
                self.assertFalse((inside > 1e-4).all(), (first.stamp["id"], second.stamp["id"], inside))
        self.assertGreater(len([m for m in on if m.stamp.get("ends")]), 3)

    def test_the_cut_kept_when_it_follows_its_wall(self):
        doc, room = self.doc, self.room
        skirting = next(m for m in made(doc, room) if m.stamp["role"] == pf.SKIRTING and m.stamp.get("ends"))
        before = net(doc, skirting.guid)
        recorte = doc.ifc._params(doc.ifc.by_guid(skirting.guid))["Recorte"]
        self.assertEqual(len(recorte.split(";")), 4)        # (a, b, its height — and its corners' joints)
        host = doc.ifc.by_guid(skirting.guid).CoversElements[0].RelatingBuildingElement.GlobalId
        self.assertIn(skirting.guid, doc.ifc.follow_tiled([host]))
        self.assertAlmostEqual(net(doc, skirting.guid), before, places=4)

def grid_of(doc, guid):
    """(0.688) A covering's pattern: where it starts in the world, its repeat (w along its face, h up it) and the
    corners of its whole pieces in the world."""
    import json
    m = np.asarray(doc.ifc.tiled_face(guid)[0], dtype=float)
    d = json.loads(doc.ifc._params(doc.ifc.by_guid(guid))["Paginacao"])
    start = m[:3, 3] + d["point"][0] * m[:3, 0] + d["point"][1] * m[:3, 1]
    result, _mats = doc.ifc.tiled_pieces(guid)
    corners = [m[:3, 3] + x * m[:3, 0] + y * m[:3, 1] for p in result.pieces if p.whole for x, y in p.points]
    return d, start, np.asarray(corners).reshape(-1, 3), m[:3, 0]


def phases(values, start, step):
    """Where values fall in a repeat `step` from `start` (folded: 0 … step/2), to 0,1 mm."""
    d = (np.asarray(values, dtype=float) - start) % step
    return set(np.round(np.minimum(d, step - d), 4))


class Tiling(unittest.TestCase):
    """0.688 — continuous tiling: the zones of a wall one grid (their joints in line), the rows from the finished
    floor, the floors of a storey one grid through the doors — kept when a room is finished or cleared alone."""

    def test_the_zones_of_a_wall_one_grid_from_the_finished_floor(self):
        doc, room, walls = room_of(3.2, 2.6, "Casa de banho")
        run(doc, "doc.furnish.rooms", {"bath": "duche"})
        run(doc, "doc.finish.rooms")
        level = float(doc.ifc.space_info(room)["level"])
        by_wall = {}
        for m in made(doc, room):
            if m.finish == TILE:
                host = doc.ifc.by_guid(m.guid).CoversElements[0].RelatingBuildingElement.GlobalId
                by_wall.setdefault(host, []).append(m)
        shared = [ms for ms in by_wall.values() if len(ms) > 1]
        self.assertTrue(shared)                             # (the shower's zone and the tiles beside it; the door's two)
        for ms in shared:
            grids = [grid_of(doc, m.guid) for m in ms]
            self.assertEqual({g[0]["origin"] for g in grids}, {"ponto"})
            first = grids[0][1]
            w, h = grids[0][0]["w"], grids[0][0]["h"]
            along = np.asarray(grids[0][3][:2], dtype=float)
            seen_u, seen_z = set(), set()
            for _d, start, corners, _x in grids:
                self.assertTrue(np.allclose(start, first, atol=1e-4), (start, first))
                if len(corners):
                    seen_u |= phases(corners[:, :2] @ along, float(first[:2] @ along), w)
                    seen_z |= phases(corners[:, 2], level + UP_BATH, h)
            self.assertLessEqual(len(seen_u), 2, seen_u)    # (its joints, and the rows' half-bond: in line)
            self.assertEqual(len(seen_z), 1, seen_z)        # (the rows from the finished floor)
            self.assertAlmostEqual(first[2], level + UP_BATH, places=3)

    def test_the_floors_go_on_through_the_door(self):
        doc = Document()
        spec = catalog.BY_KEY["parede_alv_20"]
        bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0.0, 0.0), (7.4, 0.0, 0.0), (7.4, 3.2, 0.0),
                                                       (0.0, 3.2, 0.0))], spec)
        between = bim.add_wall(doc, np.array((3.2, 0.0, 0.0)), np.array((3.2, 3.2, 0.0)), spec)
        frame = bim.wall_frame(doc, between)
        bim.add_opening(doc, between, DOOR, frame, frame.x0 + 1.0, -1)
        bath = bim.add_room(doc, (1.6, 1.6), "Casa de banho")
        kitchen = bim.add_room(doc, (5.3, 1.6), "Cozinha")
        run(doc, "doc.finish.rooms", {"rooms": [bath], "selected": True})      # (one, then the other)
        run(doc, "doc.finish.rooms", {"rooms": [kitchen], "selected": True})
        floors = {r: next(m for m in made(doc, r) if m.stamp["role"] == pf.FLOOR) for r in (bath, kitchen)}
        grids = {r: grid_of(doc, m.guid) for r, m in floors.items()}
        self.assertTrue(np.allclose(grids[bath][1], grids[kitchen][1], atol=1e-4))
        start = grids[bath][1]
        w, h = grids[bath][0]["w"], grids[bath][0]["h"]
        xs = [phases(g[2][:, 0], start[0], w) for g in grids.values()]
        ys = [phases(g[2][:, 1], start[1], h) for g in grids.values()]
        self.assertEqual(xs[0], xs[1])                      # (the joints of both on the same lines)
        self.assertEqual(ys[0], ys[1])
        self.assertEqual(len(ys[0]), 1)
        # without the grid of the storey each room's own start: not in line (this plan's rooms ask for other ones)
        own = {r: finish.auto_start(doc.ifc.space_info(r)["outline"], FLOOR) for r in (bath, kitchen)}
        self.assertTrue(own[bath] is not None and own[kitchen] is not None)
        # the grid is the larger room's (the kitchen): clearing it leaves the bathroom's floor as it was
        kept = floors[bath].guid
        run(doc, "doc.finish.clear", {"rooms": [kitchen], "selected": True})
        again = run(doc, "doc.finish.rooms", {"rooms": [bath], "selected": True})
        self.assertEqual(again.created, [])
        self.assertIn(kept, [m.guid for m in made(doc, bath)])

class Layers(unittest.TestCase):
    """0.689 — what goes under the finishes where the profile says: a bathroom's waterproofing under its floor and
    its shower's walls — built under the bed, in the covering's layers, measured, said as the profile's
    specification; without it when asked; and a layer of the architect's own profile."""

    def setUp(self):
        self.doc, self.room, _walls = room_of(3.2, 2.6, "Casa de banho")
        run(self.doc, "doc.furnish.rooms", {"bath": "duche"})

    def test_under_the_floor_and_the_shower_only(self):
        doc, room = self.doc, self.room
        told = run(doc, "doc.finish.rooms").data["rooms"][0]
        under = {m.stamp["role"] + ":" + m.stamp["rule"]: m.stamp.get("under") for m in made(doc, room)}
        self.assertEqual(under["floor:perfil"], [["tela", pf.WATERPROOFING]])
        self.assertEqual(under["zone:duche"], [["tela", pf.WATERPROOFING]])
        self.assertIsNone(under["walls:perfil"])            # (the tiles beside: on their bed only)
        self.assertIsNone(under.get("ceiling:perfil"))
        floor = next(m for m in made(doc, room) if m.stamp["role"] == pf.FLOOR)
        e = doc.ifc.by_guid(floor.guid)
        layers = ifcopenshell.util.element.get_material(e, should_skip_usage=True).MaterialLayers
        self.assertEqual([layer.Material.Name for layer in layers][0], "Tela impermeabilizante")
        width = ifcopenshell.util.element.get_psets(e)["Qto_CoveringBaseQuantities"]["Width"]
        self.assertAlmostEqual(width * doc.ifc.unit_scale, UP_BATH, places=4)  # (the membrane, the bed, the piece)
        level = float(doc.ifc.space_info(room)["level"])
        self.assertAlmostEqual(np.asarray(doc.get(floor.guid).mesh.bounds())[1][2], level + UP_BATH, places=4)
        # said: where, how much, as the profile's specification
        layer = told["layers"][0]
        self.assertEqual((layer["material"], layer["where"]), ("tela", ["Zona de duche", "pavimento"]))
        self.assertGreater(layer["area"], 3.0 * 2.4)
        self.assertIn("layers_spec", told["notes"])
        q = run(doc, "doc.finish.quantities").data
        self.assertEqual([(r["material"], r["consumption"]) for r in q["layers"]], [("tela", None)])
        self.assertAlmostEqual(q["layers"][0]["area"], layer["area"], delta=0.02)
        # asked again: nothing changes; without the layers: the floor and the shower's walls made again, on their bed
        mark = doc.undo_mark()
        again = run(doc, "doc.finish.rooms")
        self.assertEqual((again.created, doc.undo_mark()), ([], mark))
        bare = run(doc, "doc.finish.rooms", {"layers": False})
        self.assertGreater(len(bare.created), 2)
        self.assertEqual([m for m in made(doc, room) if m.stamp.get("under")], [])
        self.assertEqual(run(doc, "doc.finish.check").data["current"], 1)

    def test_a_layer_of_the_architects_profile(self):
        from arqbim.core.finish import library as fl
        fl.remove()
        try:
            fl.import_file(_profiles_file({
                "chave": "is_com_primario", "nome": "IS com primário", "funcoes": ["sanitario"],
                "pavimento": FLOOR, "paredes": TILE, "modo_paredes": "altura", "altura_paredes": 2.1,
                "acima": PAINT, "teto": PAINT,
                "camadas": [{"nome": "Primário", "material": "tela", "espessura": 0.001, "onde": ["paredes", "zonas"]}],
                "zonas": [{"chave": "duche", "nome": "Duche", "pecas": ["base_duche", "banheira"]}]}))
            doc, room = self.doc, self.room
            run(doc, "doc.finish.rooms")
            under = {m.stamp["role"] for m in made(doc, room) if m.stamp.get("under")}
            self.assertEqual(under, {pf.WALLS, pf.ZONE})
            with self.assertRaises(fl.ProfilesError) as caught:
                fl.import_file(_profiles_file({"chave": "x", "funcoes": ["sanitario"], "pavimento": FLOOR,
                                               "camadas": [{"material": "kryptonite", "espessura": 0.5,
                                                            "onde": ["lua"]}]}))
            said = "\n".join(caught.exception.errors)
            for word in ("material desconhecido «kryptonite»", "camadas[0].espessura", "«lua»"):
                self.assertIn(word, said)
        finally:
            fl.remove()


def _profiles_file(*profiles):
    import json
    path = os.path.join(tempfile.mkdtemp(), "perfis.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"formato": "arqsynth-finish-profiles", "versao": 1, "perfis": list(profiles)}, fh)
    return path

if __name__ == "__main__":
    unittest.main()
