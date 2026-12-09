"""0.677 — AutoFurnishing on a project (docs/ARQSYNTH_AUTOFURNISHING.md): a room read from the document (its
outline, the door with its swing, the window with its sill, what stands in it), furnished through the command, run
again, changed by hand, checked. The geometry alone is tests/test_furnish_core.py."""

import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

from shapely.geometry import Point, Polygon  # noqa: E402

from arqbim.core import cabinets as core_cab  # noqa: E402
from arqbim.core.furnish import objects as objs  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, commands, furnish  # noqa: E402
from arqbim.model.document import Document  # noqa: E402


def bedroom(width=4.2, depth=3.7, name="Quarto", door_at=0.5, window_at=1.5):
    """A room `width` × `depth` between axes (20 cm walls: 20 cm less inside), a door (80 cm, opening in) in its
    south wall `door_at` from the corner, a window (1,20 m, sill 1,00) in its north wall: (doc, room, door,
    window, walls)."""
    doc = Document()
    walls = bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0.0, 0.0), (width, 0.0, 0.0), (width, depth, 0.0),
                                                           (0.0, depth, 0.0))], catalog.BY_KEY["parede_alv_20"])
    frame = bim.wall_frame(doc, walls[0])
    door = bim.add_opening(doc, walls[0], catalog.OPENING_BY_KEY["porta_80"], frame, frame.x0 + door_at, -1)
    window = None
    if window_at is not None:
        frame = bim.wall_frame(doc, walls[2])
        window = bim.add_opening(doc, walls[2], catalog.OPENING_BY_KEY["janela_120"], frame, frame.x0 + window_at,
                                 -1)
    room = bim.add_room(doc, (width / 2.0, depth / 2.0), name)
    return doc, room, door, window, walls


def pieces(doc):
    """The furniture of the document: {GlobalId: (piece key, x, y, angle)}."""
    known = objs.own()
    out = {}
    for obj in doc.objects.values():
        if getattr(obj, "ifc_class", "") in ("IfcFurniture", "IfcSanitaryTerminal") + furnish.APPLIANCES:
            found = furnish._piece(doc, obj, known)
            if found is not None:
                out[obj.id] = (found[0], round(found[1], 3), round(found[2], 3), round(found[3], 1))
    return out


def keys(doc):
    return sorted(v[0] for v in pieces(doc).values())


def footprint(doc, guid):
    known = objs.own()
    key, x, y, angle, (w, d, _h) = furnish._piece(doc, doc.get(guid), known)
    from arqbim.core.furnish.room import rectangle
    return rectangle(x, y, angle, -w / 2, -d / 2, w / 2, d / 2)


class Reading(unittest.TestCase):
    def test_the_room_as_furniture_sees_it(self):
        doc, room, door, window, _walls = bedroom()
        found = furnish.read_room(doc, room)
        self.assertEqual((found.use, found.name, round(found.area, 2)), ("quarto", "Quarto", 14.0))
        self.assertEqual([round(v, 2) for v in found.polygon.bounds], [0.1, 0.1, 4.1, 3.6])
        (d,), (w,) = found.doors(), found.windows()
        self.assertEqual((d.key, round(d.width, 2), d.swing), (door, 0.8, "in"))
        self.assertEqual(sorted((round(p[0], 2), round(p[1], 2)) for p in (d.a, d.b)), [(0.4, 0.1), (1.2, 0.1)])
        self.assertEqual((round(d.hinge[0], 2), round(d.hinge[1], 2)), (0.4, 0.1))
        self.assertEqual((w.key, round(w.width, 2), round(w.sill, 2), round(w.head, 2)), (window, 1.2, 1.0, 2.2))
        self.assertEqual((found.items, found.notes), ([], []))

    def test_what_stands_in_it_with_its_own_frame(self):
        doc, room, _door, _window, _walls = bedroom()
        bed = bim.add_loose(doc, "cama_casal", np.array((2.0, 1.5, 0.0)), 90.0)
        # (a wardrobe against the north wall, its doors to the room: a cabinet's own frame is the other way round)
        cab = bim.add_cabinet(doc, (2.0, 3.6), 180.0, core_cab.Cabinet.of("wardrobe", width=1.5))
        found = {i.key: i for i in furnish.read_room(doc, room).items}
        self.assertEqual(set(found), {bed, cab})
        b, c = found[bed], found[cab]
        self.assertEqual((b.piece, b.x, b.y, b.angle, b.size, b.fixed, b.auto),
                         ("cama_casal", 2.0, 1.5, 90.0, (1.7, 2.1, 0.95), True, None))
        self.assertEqual((c.piece, round(c.x, 3), round(c.y, 3), c.angle, c.size),
                         ("roupeiro", 2.0, 3.3, 0.0, (1.5, 0.6, 2.4)))
        lo, hi = doc.get(cab).mesh.bounds()             # (the footprint read is where the body is)
        self.assertTrue(Polygon(c.ring).buffer(0.05).contains(Point(float(lo[0] + hi[0]) / 2,
                                                                    float(lo[1] + hi[1]) / 2)))
        self.assertEqual([round(v, 2) for v in Polygon(c.ring).bounds], [1.25, 3.0, 2.75, 3.6])

    def test_a_door_that_opens_out_and_a_room_without_a_door(self):
        doc, room, door, _window, walls = bedroom()
        bim.flip_door(doc, door, side=True)                 # (now it opens to the outside)
        found = furnish.read_room(doc, room)
        self.assertEqual(found.doors()[0].swing, "out")
        self.assertEqual([z.kind for z in found.zones(objs.PROFILES["adulto"])], ["door_approach", "window"])
        doc2, room2, door2, _w, _walls = bedroom()
        bim.delete(doc2, [door2])
        self.assertEqual([c for c, _k in furnish.read_room(doc2, room2).notes], ["no_door"])


class Furnishing(unittest.TestCase):
    def test_a_double_bedroom(self):
        doc, room, door, window, _walls = bedroom()
        mark = doc.undo_mark()
        result = commands.run(doc, "doc.furnish.rooms", {})
        self.assertTrue(result.ok, result.message)
        self.assertEqual(keys(doc), ["cama_casal", "mesa_cabeceira", "mesa_cabeceira", "roupeiro"])
        self.assertEqual((len(result.created), result.removed, doc.undo_mark() - mark), (4, [], 1))
        told = result.data["rooms"][0]
        self.assertEqual((told["programme"], told["why"], told["missing"][0]["role"] if told["missing"] else None),
                         ("quarto_casal", "area", "optional" if told["missing"] else None))
        self.assertGreaterEqual(told["throat"], 0.6)
        # everything inside the room, nothing in the door's swing, nothing tall in front of the window
        read = furnish.read_room(doc, room)
        swing = Polygon([(0.4, 0.1), (1.2, 0.1), (1.2, 0.9), (0.4, 0.9)])
        front = Polygon([(1.4, 3.6), (2.6, 3.6), (2.6, 3.1), (1.4, 3.1)])
        for item in read.items:
            body = Polygon(item.ring)
            self.assertLess(body.difference(read.polygon.buffer(0.006)).area, 1e-6, item.name)
            self.assertLess(body.intersection(swing).area, 1e-3, item.name)
            if item.height > 1.0:
                self.assertLess(body.intersection(front).area, 1e-3, item.name)
            self.assertEqual((item.fixed, item.auto["room"]), (False, room))
        # and the check of what was made finds nothing broken
        checked = commands.run(doc, "doc.furnish.check", {})
        self.assertEqual((checked.ok, checked.data["hard"], checked.data["checked"]), (True, 0, 1))
        doc.undo()
        self.assertEqual(keys(doc), [])

    def test_run_again_nothing_is_touched(self):
        doc, _room, _door, _window, _walls = bedroom()
        commands.run(doc, "doc.furnish.rooms", {})
        before, mark = pieces(doc), doc.undo_mark()
        again = commands.run(doc, "doc.furnish.rooms", {})
        self.assertEqual((pieces(doc), doc.undo_mark(), again.created, again.removed, again.data["unchanged"]),
                         (before, mark, [], [], 4))

    def test_what_the_architect_moved_stays_and_counts(self):
        doc, room, _door, _window, _walls = bedroom()
        commands.run(doc, "doc.furnish.rooms", {})
        wardrobe = next(g for g, v in pieces(doc).items() if v[0] == "roupeiro")
        was = pieces(doc)[wardrobe]
        shift = np.eye(4)
        shift[:3, 3] = (0.0, -0.4, 0.0) if was[3] in (90.0, 270.0) else (-0.4, 0.0, 0.0)   # (along its wall)
        bim.transform_objects(doc, [wardrobe], shift, "mover")
        moved = pieces(doc)[wardrobe]
        again = commands.run(doc, "doc.furnish.rooms", {})
        self.assertTrue(again.ok, again.message)
        self.assertNotEqual(moved, was)
        self.assertEqual(pieces(doc)[wardrobe], moved)                      # (his now: where he put it)
        self.assertEqual(keys(doc).count("roupeiro"), 1)                    # (and it is the room's wardrobe)
        self.assertIn("Roupeiro", again.data["rooms"][0]["satisfied"])
        item = next(i for i in furnish.read_room(doc, room).items if i.key == wardrobe)
        self.assertTrue(item.fixed)

    def test_the_door_moved_the_furniture_follows_and_is_not_doubled(self):
        doc, room, door, _window, walls = bedroom()
        commands.run(doc, "doc.furnish.rooms", {})
        before = pieces(doc)
        frame = bim.wall_frame(doc, walls[0])
        bim.move_filling(doc, door, s=frame.x0 + 3.1)       # (to the other end of its wall: where the bed's table is)
        broken = commands.run(doc, "doc.furnish.check", {})
        self.assertGreaterEqual(broken.data["hard"], 1)     # (as it stands it no longer works — and that is seen)
        mark = doc.undo_mark()
        again = commands.run(doc, "doc.furnish.rooms", {})
        self.assertTrue(again.ok, again.message)
        self.assertEqual(doc.undo_mark(), mark + 1)
        self.assertEqual(keys(doc), ["cama_casal", "mesa_cabeceira", "mesa_cabeceira", "roupeiro"])   # (not doubled)
        self.assertNotEqual(sorted(pieces(doc).values()), sorted(before.values()))
        self.assertTrue(again.removed and again.created)
        self.assertEqual(commands.run(doc, "doc.furnish.check", {}).data["hard"], 0)
        doc.undo()                                          # (one step back: the furniture as it was before)
        self.assertEqual(sorted(pieces(doc).values()), sorted(before.values()))

    def test_two_rooms_on_a_storey_each_with_its_own(self):
        doc = Document()
        spec = catalog.BY_KEY["parede_alv_20"]
        walls = bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0.0, 0.0), (7.0, 0.0, 0.0), (7.0, 3.7, 0.0),
                                                               (0.0, 3.7, 0.0))], spec)
        bim.add_wall(doc, np.array((4.2, 0.0, 0.0)), np.array((4.2, 3.7, 0.0)), spec)
        frame = bim.wall_frame(doc, walls[0])
        for at in (0.5, 4.7):
            bim.add_opening(doc, walls[0], catalog.OPENING_BY_KEY["porta_80"], bim.wall_frame(doc, walls[0]),
                            frame.x0 + at, -1)
        big = bim.add_room(doc, (2.1, 1.85), "Quarto 1")
        small = bim.add_room(doc, (5.6, 1.85), "Quarto 2")     # (2,60 × 3,50 = 9,1 m²: a single one)
        result = commands.run(doc, "doc.furnish.rooms", {})
        self.assertTrue(result.ok, result.message)
        told = {r["room"]: r for r in result.data["rooms"]}
        self.assertEqual((told[big]["programme"], told[small]["programme"]), ("quarto_casal", "quarto_individual"))
        self.assertEqual((result.undo_steps, result.data["furnished"]), (1, 2))
        for guid in (big, small):                           # (each room's furniture inside that room)
            read = furnish.read_room(doc, guid)
            self.assertTrue(read.items)
            for item in read.items:
                self.assertEqual(item.auto["room"], guid)
                self.assertLess(Polygon(item.ring).difference(read.polygon.buffer(0.006)).area, 1e-6)
        only = commands.run(doc, "doc.furnish.clear", {"rooms": [small]})
        self.assertTrue(only.removed)
        self.assertEqual((len(furnish.read_room(doc, small).items), len(furnish.read_room(doc, big).items) > 0),
                         (0, True))

    def test_a_bed_placed_by_hand_is_the_rooms_bed(self):
        doc, room, _door, _window, _walls = bedroom()
        bed = bim.add_loose(doc, "cama_casal", np.array((3.0, 1.9, 0.0)), 270.0)
        mine = pieces(doc)[bed]
        result = commands.run(doc, "doc.furnish.rooms", {})
        self.assertEqual((pieces(doc)[bed], keys(doc).count("cama_casal")), (mine, 1))
        self.assertIn("roupeiro", keys(doc))
        self.assertEqual(result.data["rooms"][0]["by_hand"], 1)
        commands.run(doc, "doc.furnish.clear", {})                          # (only the program's go)
        self.assertEqual(keys(doc), ["cama_casal"])

    def test_a_room_too_small_says_what_has_no_place_and_why(self):
        doc, _room, _door, _window, _walls = bedroom(2.2, 2.3, "Quarto", door_at=0.5, window_at=0.6)
        result = commands.run(doc, "doc.furnish.rooms", {"bedroom": "casal"})
        self.assertTrue(result.ok, result.message)
        told = result.data["rooms"][0]
        missing = {m["need"]: m for m in told["missing"]}
        self.assertIn("cama", missing)
        self.assertEqual(missing["cama"]["role"], "programme")
        self.assertTrue(missing["cama"]["text"])
        self.assertNotIn("cama_casal", keys(doc))
        self.assertGreaterEqual(result.data["missing"], 1)

    def test_a_room_whose_use_has_no_programme_is_said_not_furnished(self):
        doc, _room, _door, _window, _walls = bedroom(name="Garagem")
        result = commands.run(doc, "doc.furnish.rooms", {})
        self.assertEqual((result.ok, keys(doc), result.undo_steps), (True, [], 0))
        self.assertEqual([w["use"] for w in result.data["without_programme"]], ["garagem"])

    def test_a_single_bedroom_and_an_office(self):
        doc, _room, _door, _window, _walls = bedroom(3.0, 3.4, "Quarto individual", window_at=0.9)
        result = commands.run(doc, "doc.furnish.rooms", {})
        self.assertEqual(result.data["rooms"][0]["programme"], "quarto_individual")
        self.assertTrue({"cama_solteiro", "roupeiro"} <= set(keys(doc)))
        doc, _room, _door, _window, _walls = bedroom(3.0, 3.0, "Escritório", window_at=0.9)
        result = commands.run(doc, "doc.furnish.rooms", {})
        self.assertEqual(result.data["rooms"][0]["programme"], "escritorio")
        self.assertTrue({"secretaria", "cadeira"} <= set(keys(doc)))

    def test_the_selected_room_is_asked_for(self):
        doc, room, _door, _window, _walls = bedroom()
        none = commands.run(doc, "doc.furnish.rooms", {"selected": True})
        self.assertEqual((none.ok, none.error, keys(doc)), (False, "precondition", []))
        one = commands.run(doc, "doc.furnish.rooms", {"selected": True, "rooms": [room]})
        self.assertEqual((one.ok, len(one.data["rooms"])), (True, 1))


class LivingRooms(unittest.TestCase):
    """0.678 — living and dining rooms of a project."""

    def house(self, dining_room=False):
        """A living room 6,00 × 4,00 inside (door south, window north) and, with `dining_room`, a dining room
        3,40 × 4,00 beside it with its own door: (doc, living, dining or None)."""
        doc = Document()
        spec = catalog.BY_KEY["parede_alv_20"]
        width = 9.8 if dining_room else 6.2
        walls = bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0.0, 0.0), (width, 0.0, 0.0),
                                                               (width, 4.2, 0.0), (0.0, 4.2, 0.0))], spec)
        frame = bim.wall_frame(doc, walls[0])
        bim.add_opening(doc, walls[0], catalog.OPENING_BY_KEY["porta_80"], frame, frame.x0 + 0.5, -1)
        frame = bim.wall_frame(doc, walls[2])
        bim.add_opening(doc, walls[2], catalog.OPENING_BY_KEY["janela_150"], frame, frame.x0 + width - 4.0, -1)
        dining = None
        if dining_room:
            bim.add_wall(doc, np.array((6.2, 0.0, 0.0)), np.array((6.2, 4.2, 0.0)), spec)
            frame = bim.wall_frame(doc, walls[0])
            bim.add_opening(doc, walls[0], catalog.OPENING_BY_KEY["porta_80"], frame, frame.x0 + 6.8, -1)
        living = bim.add_room(doc, (3.1, 2.1), "Sala")
        if dining_room:
            dining = bim.add_room(doc, (8.0, 2.1), "Sala de jantar")
        return doc, living, dining

    def test_a_living_room_with_no_dining_room_has_the_table_too(self):
        doc, living, _none = self.house()
        self.assertEqual(furnish.read_room(doc, living).use, "estar")
        mark = doc.undo_mark()
        result = commands.run(doc, "doc.furnish.rooms", {})
        self.assertTrue(result.ok, result.message)
        told = result.data["rooms"][0]
        self.assertEqual((told["programme"], told["why"], doc.undo_mark() - mark), ("sala_comum", "area", 1))
        found = keys(doc)
        self.assertEqual([found.count(k) for k in ("sofa_3", "mesa_centro", "movel_tv", "mesa_jantar_6", "cadeira")],
                         [1, 1, 1, 1, 6])
        self.assertEqual([m for m in told["missing"] if m["role"] != "optional"], [])
        self.assertIn("relations", [c["key"] for c in told["criteria"]])
        # the TV turned to the sofa, on its axis
        at = {v[0]: v for v in pieces(doc).values() if v[0] in ("sofa_3", "movel_tv")}
        self.assertEqual((at["movel_tv"][3] - at["sofa_3"][3]) % 360.0, 180.0)
        # what was made works as it stands, read back from the project — and is the same when asked again
        checked = commands.run(doc, "doc.furnish.check", {})
        self.assertEqual((checked.data["hard"], checked.data["checked"]), (0, 1))
        before, steps = pieces(doc), doc.undo_mark()
        again = commands.run(doc, "doc.furnish.rooms", {})
        self.assertEqual((pieces(doc), doc.undo_mark(), again.created, again.removed), (before, steps, [], []))
        doc.undo()
        self.assertEqual(keys(doc), [])

    def test_a_home_with_a_dining_room_each_room_its_own(self):
        doc, living, dining = self.house(dining_room=True)
        result = commands.run(doc, "doc.furnish.rooms", {})
        self.assertTrue(result.ok, result.message)
        told = {r["room"]: r for r in result.data["rooms"]}
        self.assertEqual((told[living]["programme"], told[dining]["programme"]), ("sala_estar", "sala_jantar"))
        in_living = sorted(i.piece for i in furnish.read_room(doc, living).items)
        in_dining = sorted(i.piece for i in furnish.read_room(doc, dining).items)
        self.assertNotIn("mesa_jantar_6", in_living)
        self.assertIn("sofa_3", in_living)
        self.assertTrue(any(k.startswith("mesa_jantar") for k in in_dining), in_dining)
        self.assertGreaterEqual(in_dining.count("cadeira"), 4)
        self.assertEqual(commands.run(doc, "doc.furnish.check", {}).data["hard"], 0)

    def test_a_chair_moved_by_hand_stays_and_the_rest_is_not_doubled(self):
        doc, living, _none = self.house()
        commands.run(doc, "doc.furnish.rooms", {})
        chair = next(g for g, v in pieces(doc).items() if v[0] == "cadeira")
        table = next(v for v in pieces(doc).values() if v[0] == "mesa_jantar_6")
        was = pieces(doc)[chair]
        shift = np.eye(4)                                   # (pulled 20 cm away from the table)
        away = np.array((was[1] - table[1], was[2] - table[2], 0.0))
        shift[:3, 3] = away / np.linalg.norm(away) * 0.2
        bim.transform_objects(doc, [chair], shift, "mover")
        moved = pieces(doc)[chair]
        again = commands.run(doc, "doc.furnish.rooms", {})
        self.assertTrue(again.ok, again.message)
        self.assertEqual(pieces(doc)[chair], moved)
        found = keys(doc)
        self.assertEqual((found.count("mesa_jantar_6"), found.count("sofa_3"), found.count("movel_tv")), (1, 1, 1))


class Bathrooms(unittest.TestCase):
    """0.679 — sanitary rooms of a project: the program's own fixtures (ifc/sanitary), with their connections."""

    def test_the_library_is_the_programs_fixtures(self):
        from arqbim.ifc.sanitary import FIXTURES
        fixtures = [o for o in objs.own().objects.values() if o.maker == "fixture"]
        self.assertEqual(sorted(o.piece for o in fixtures), ["basin", "bath", "bidet", "hand_basin", "kitchen_sink",
                                                             "shower", "wc"])
        for o in fixtures:
            self.assertEqual(tuple(FIXTURES[o.piece][1]), tuple(o.size), o.key)
            if o.piece == "kitchen_sink":                   # (0.680: a kitchen's, set in the bench)
                self.assertEqual((o.uses, o.housed), (("cozinha",), True))
                continue
            self.assertEqual(FIXTURES[o.piece][4][1], objs.FIXTURE_FRONT, o.key)    # (the zone drawn dashed)
            self.assertEqual(o.uses, ("sanitario",))

    def test_a_bathroom_gets_its_fixtures(self):
        doc, room, _door, _window, _walls = bedroom(3.2, 2.6, "Casa de banho")
        self.assertEqual(furnish.read_room(doc, room).use, "sanitario")
        mark = doc.undo_mark()
        result = commands.run(doc, "doc.furnish.rooms", {})
        self.assertTrue(result.ok, result.message)
        told = result.data["rooms"][0]
        self.assertEqual((told["programme"], told["why"], doc.undo_mark() - mark), ("is_banho", "name", 1))
        self.assertEqual(keys(doc), ["banheira", "bide", "lavatorio", "sanita"])
        self.assertEqual([m for m in told["missing"]], [])
        ifc = doc.ifc
        made = sorted(result.created)
        self.assertEqual(len(made), 4)
        for guid in made:                                   # (each the program's fixture: connections, free zone)
            self.assertEqual((doc.get(guid).ifc_class, ifc.kind_of(guid)), ("IfcSanitaryTerminal", "fixture"))
            self.assertIsNotNone(furnish.stamp_of(doc, guid))
            self.assertIn(guid, ifc.free_zones([guid]))
        ports = {ifc.fixture_params(g)["kind"]: sorted(p.Name for rel in ifc.by_guid(g).IsNestedBy or ()
                                                       for p in rel.RelatedObjects) for g in made}
        self.assertEqual(ports["wc"], ["cold", "drain"])
        self.assertEqual(ports["bath"], ["cold", "drain", "hot"])
        # each with its back on a wall of the room, inside it
        floor = furnish.read_room(doc, room).polygon
        for guid in made:
            back = ifc.fixture_params(guid)["back"]
            self.assertLess(floor.exterior.distance(Point(float(back[0]), float(back[1]))), 0.006)
            self.assertLess(footprint(doc, guid).difference(floor.buffer(0.006)).area, 1e-6)
        # read back from the project it works as it stands; asked again nothing is made
        checked = commands.run(doc, "doc.furnish.check", {})
        self.assertEqual((checked.data["hard"], checked.data["checked"]), (0, 1))
        before, steps = pieces(doc), doc.undo_mark()
        again = commands.run(doc, "doc.furnish.rooms", {})
        self.assertEqual((pieces(doc), doc.undo_mark(), again.created, again.removed), (before, steps, [], []))
        doc.undo()
        self.assertEqual(keys(doc), [])

    def test_a_shower_only_and_the_bathrooms_only(self):
        doc = Document()
        spec = catalog.BY_KEY["parede_alv_20"]
        walls = bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0.0, 0.0), (7.4, 0.0, 0.0), (7.4, 3.7, 0.0),
                                                               (0.0, 3.7, 0.0))], spec)
        bim.add_wall(doc, np.array((4.2, 0.0, 0.0)), np.array((4.2, 3.7, 0.0)), spec)
        frame = bim.wall_frame(doc, walls[0])
        bim.add_opening(doc, walls[0], catalog.OPENING_BY_KEY["porta_80"], frame, frame.x0 + 0.5, -1)
        bim.add_opening(doc, walls[0], catalog.OPENING_BY_KEY["porta_80"], frame, frame.x0 + 4.8, -1)
        bedroom_room = bim.add_room(doc, (2.1, 1.85), "Quarto")
        bath = bim.add_room(doc, (5.8, 1.85), "Casa de banho")
        result = commands.run(doc, "doc.furnish.rooms", {"uses": ["sanitario"], "bath": "duche"})
        self.assertTrue(result.ok, result.message)
        self.assertEqual([r["room"] for r in result.data["rooms"]], [bath])
        self.assertEqual(result.data["without_programme"], [])
        self.assertEqual(sorted(i.piece for i in furnish.read_room(doc, bedroom_room).items), [])
        in_bath = sorted(i.piece for i in furnish.read_room(doc, bath).items)
        self.assertIn("base_duche", in_bath)
        self.assertNotIn("banheira", in_bath)
        self.assertTrue({"sanita", "lavatorio"} <= set(in_bath), in_bath)

    def test_a_wc_placed_by_hand_counts_and_one_moved_is_kept(self):
        doc, room, _door, _window, _walls = bedroom(3.2, 2.6, "Casa de banho", window_at=None)
        # by hand, with the program's own tool: its back on the north wall (inside face y = 2,50), facing south
        mine = bim.add_fixture(doc, (2.5, 2.5), "wc", 180.0)
        read = {i.key: i for i in furnish.read_room(doc, room).items}
        self.assertEqual((read[mine].piece, round(read[mine].x, 3), round(read[mine].y, 3), read[mine].angle),
                         ("sanita", 2.5, 2.15, 0.0))
        result = commands.run(doc, "doc.furnish.rooms", {})
        self.assertTrue(result.ok, result.message)
        self.assertEqual(result.data["rooms"][0]["satisfied"], ["Sanita"])
        self.assertEqual(keys(doc).count("sanita"), 1)
        self.assertIsNotNone(doc.get(mine))
        # the washbasin the program placed, moved 10 cm along its wall by hand: the architect's now, and no second one
        basin = next(g for g, v in pieces(doc).items() if v[0] == "lavatorio")
        angle = pieces(doc)[basin][3]
        shift = np.eye(4)
        shift[:3, 3] = (0.1, 0.0, 0.0) if round(angle) in (0, 180) else (0.0, 0.1, 0.0)
        bim.transform_objects(doc, [basin], shift, "mover")
        moved = pieces(doc)[basin]
        again = commands.run(doc, "doc.furnish.rooms", {})
        self.assertTrue(again.ok, again.message)
        self.assertEqual((pieces(doc)[basin], keys(doc).count("lavatorio")), (moved, 1))


class Kitchens(unittest.TestCase):
    """0.680 — kitchens of a project: the program's own base and wall units (ifc/cabinets), one worktop over the
    base units (cut for the sink and the hob), its appliances (ifc/appliances) with their connections."""

    def kitchen(self, width=3.2, depth=3.8, window_at=1.0, **more):
        return bedroom(width, depth, "Cozinha", window_at=window_at, **more)

    def test_the_library_is_the_programs_kitchen(self):
        from arqbim.core import appliances
        known = objs.own()
        made = [o for o in known.objects.values() if o.maker == "appliance"]
        self.assertEqual(sorted(o.piece for o in made), ["dishwasher", "fridge", "hob", "hood", "oven"])
        for o in made:
            _cls, _type, _own, (w, d, h), elevation = appliances.APPLIANCES[o.piece][:5]
            # (on its feet, 3 cm over the floor, the dishwasher stands on it: nothing goes under it)
            self.assertEqual((o.size[0], o.size[1], o.raised), (w, d, elevation if elevation > 0.05 else 0.0), o.key)
            self.assertAlmostEqual(o.size[2], elevation + h, places=6, msg=o.key)
        base, wall = core_cab.Cabinet.of("base"), core_cab.Cabinet.of("wall")
        self.assertAlmostEqual(base.plinth + base.height, objs.BENCH_TOP)
        self.assertLessEqual(base.overall_depth, objs.BENCH_DEPTH)      # (the worktop's depth: 2 cm over its front)
        self.assertEqual((wall.elevation, wall.elevation + wall.height), objs.WALL_UNIT[:2])
        self.assertLessEqual(wall.overall_depth, objs.WALL_UNIT[2] + 0.002)
        self.assertEqual(tuple(objs.KITCHEN_WIDTHS), tuple(core_cab.WIDTHS))

    def test_a_kitchen_gets_its_bench(self):
        doc, room, _door, _window, _walls = self.kitchen()
        self.assertEqual(furnish.read_room(doc, room).use, "cozinha")
        mark = doc.undo_mark()
        result = commands.run(doc, "doc.furnish.rooms", {})
        self.assertTrue(result.ok, result.message)
        told = result.data["rooms"][0]
        self.assertEqual((told["programme"], told["why"], told["missing"], doc.undo_mark() - mark),
                         ("cozinha", "use", [], 1))
        self.assertEqual((told["kitchen"]["shape"], told["kitchen"]["dishwasher"]), ("L", True))
        self.assertTrue(3.6 <= told["kitchen"]["triangle"] <= 6.6)
        self.assertIn("Bancada em L", told["placed"][0])
        found = keys(doc)
        self.assertEqual([found.count(k) for k in ("lava_loica", "placa", "forno", "exaustor", "maquina_loica",
                                                   "frigorifico")], [1] * 6)
        ifc = doc.ifc
        bases = sorted(g for g, v in pieces(doc).items() if v[0] == "armario_base")
        uppers = [g for g, v in pieces(doc).items() if v[0] == "armario_parede"]
        self.assertGreaterEqual(len(bases), 4)
        self.assertGreaterEqual(len(uppers), 2)
        self.assertEqual([ifc.cabinet_params(g).kind for g in bases], ["base"] * len(bases))
        self.assertEqual(sum(1 for g in bases if ifc.cabinet_params(g).blind > 0.0), 1)     # (the L's corner unit)
        # one worktop over all the base units, cut for the hob and for the sink; it is what was made too
        tops = ifc.worktops()
        self.assertEqual(len(tops), 1)
        top = next(iter(tops))
        self.assertEqual(sorted(ifc.worktop_hosts(top)), bases)
        self.assertIn(top, result.created)
        self.assertEqual(len(ifc.worktop_cutouts()), 2)
        self.assertEqual(len(result.created), len(pieces(doc)) + 1)
        # each of the program's, stamped, with its connections: «Ligar à rede» can follow
        ports = {}
        for guid in result.created:
            if guid != top:
                self.assertIsNotNone(furnish.stamp_of(doc, guid), doc.get(guid).name)
            if doc.get(guid).ifc_class in furnish.APPLIANCES + ("IfcSanitaryTerminal",):
                e = ifc.by_guid(guid)
                ports[pieces(doc)[guid][0]] = sorted(p.Name for rel in e.IsNestedBy or ()
                                                     for p in rel.RelatedObjects)
        self.assertEqual(ports["lava_loica"], ["cold", "drain", "hot"])
        self.assertEqual(ports["maquina_loica"], ["cold", "drain", "power"])
        self.assertEqual(ports["placa"], ["power"])
        # inside the room, the base units and the fridge with their backs on a wall
        floor = furnish.read_room(doc, room).polygon
        for guid, (key, x, y, angle) in pieces(doc).items():
            shape = footprint(doc, guid)
            self.assertLess(shape.difference(floor.buffer(0.006)).area, 1e-6, key)
            if key in ("armario_base", "frigorifico", "armario_parede"):
                self.assertLess(floor.exterior.distance(shape), 0.03, key)
        # read back from the project it works as it stands; asked again nothing is made
        checked = commands.run(doc, "doc.furnish.check", {})
        self.assertEqual((checked.data["hard"], checked.data["checked"]), (0, 1))
        before, steps = pieces(doc), doc.undo_mark()
        again = commands.run(doc, "doc.furnish.rooms", {})
        self.assertEqual((pieces(doc), doc.undo_mark(), again.created, again.removed, list(ifc.worktops())),
                         (before, steps, [], [], [top]))
        doc.undo()
        self.assertEqual((keys(doc), len(doc.ifc.worktops())), ([], 0))

    def test_without_wall_units_and_cleared(self):
        doc, room, _door, _window, _walls = self.kitchen()
        commands.run(doc, "doc.furnish.rooms", {})
        bases = sorted(g for g, v in pieces(doc).items() if v[0] == "armario_base")
        top = list(doc.ifc.worktops())
        steps = doc.undo_mark()
        less = commands.run(doc, "doc.furnish.rooms", {"upper": False})
        self.assertTrue(less.ok, less.message)
        self.assertEqual((less.created, keys(doc).count("armario_parede"), doc.undo_mark() - steps), ([], 0, 1))
        self.assertEqual((sorted(g for g, v in pieces(doc).items() if v[0] == "armario_base"),
                          list(doc.ifc.worktops())), (bases, top))
        self.assertEqual(keys(doc).count("exaustor"), 1)
        cleared = commands.run(doc, "doc.furnish.clear", {})
        self.assertTrue(cleared.ok, cleared.message)
        self.assertEqual((keys(doc), len(doc.ifc.worktops()), furnish.read_room(doc, room).items), ([], 0, []))

    def test_the_kitchens_only_and_a_base_unit_moved_by_hand(self):
        doc = Document()
        spec = catalog.BY_KEY["parede_alv_20"]
        walls = bim.add_wall_loop(doc, [np.array(p) for p in ((0.0, 0.0, 0.0), (7.4, 0.0, 0.0), (7.4, 3.8, 0.0),
                                                               (0.0, 3.8, 0.0))], spec)
        bim.add_wall(doc, np.array((4.2, 0.0, 0.0)), np.array((4.2, 3.8, 0.0)), spec)
        frame = bim.wall_frame(doc, walls[0])
        bim.add_opening(doc, walls[0], catalog.OPENING_BY_KEY["porta_80"], frame, frame.x0 + 0.5, -1)
        bim.add_opening(doc, walls[0], catalog.OPENING_BY_KEY["porta_80"], frame, frame.x0 + 4.8, -1)
        bedroom_room = bim.add_room(doc, (2.1, 1.9), "Quarto")
        cook = bim.add_room(doc, (5.8, 1.9), "Cozinha")
        result = commands.run(doc, "doc.furnish.rooms", {"uses": ["cozinha"]})
        self.assertTrue(result.ok, result.message)
        self.assertEqual([r["room"] for r in result.data["rooms"]], [cook])
        self.assertEqual(furnish.read_room(doc, bedroom_room).items, [])
        there = sorted(i.key for i in furnish.read_room(doc, cook).items)
        self.assertIn("lava_loica", keys(doc))
        # one base unit moved 5 cm by hand: the architect's now — his bench; the rest of it is not taken from him
        base = next(g for g, v in pieces(doc).items() if v[0] == "armario_base")
        shift = np.eye(4)
        shift[:3, 3] = (-0.05, -0.05, 0.0)
        bim.transform_objects(doc, [base], shift, "mover")
        again = commands.run(doc, "doc.furnish.rooms", {"uses": ["cozinha"]})
        self.assertTrue(again.ok, again.message)
        self.assertEqual((again.created, again.removed, again.data["rooms"][0]["satisfied"]),
                         ([], [], ["Bancada de cozinha"]))
        self.assertEqual(sorted(i.key for i in furnish.read_room(doc, cook).items), there)
        self.assertEqual(len(doc.ifc.worktops()), 1)

    def test_a_bench_made_by_hand_counts(self):
        doc, room, _door, _window, _walls = self.kitchen()
        mine = bim.add_cabinet(doc, (3.1, 1.5), 90.0, core_cab.Cabinet.of("base", width=0.8))
        read = {i.key: i for i in furnish.read_room(doc, room).items}
        self.assertEqual(read[mine].piece, "armario_base")
        result = commands.run(doc, "doc.furnish.rooms", {})
        self.assertTrue(result.ok, result.message)
        self.assertEqual((result.created, result.data["rooms"][0]["satisfied"]), ([], ["Bancada de cozinha"]))

    def test_a_kitchen_with_no_wall_for_a_bench(self):
        doc, _room, _door, _window, _walls = bedroom(1.8, 2.2, "Cozinha", window_at=None)
        mark = doc.undo_mark()
        result = commands.run(doc, "doc.furnish.rooms", {})
        self.assertEqual((result.ok, keys(doc), doc.undo_mark()), (True, [], mark))
        missing = result.data["rooms"][0]["missing"]
        self.assertEqual([(m["need"], m["role"]) for m in missing], [("bancada", "programme")])
        self.assertIn("não tem lugar", missing[0]["text"])
        self.assertEqual(result.data["missing"], 1)


class Alternatives(unittest.TestCase):
    """0.681 — another arrangement of a room chosen: made in one undo step, kept by the room."""

    def test_the_arrangements_of_a_room_are_told(self):
        doc, room, _door, _window, _walls = bedroom()
        result = commands.run(doc, "doc.furnish.rooms", {})
        told = result.data["rooms"][0]
        self.assertEqual((told["alternative"], told["of"], told["chosen"], told["alternatives"]), (1, 3, False, 2))
        self.assertEqual([o["n"] for o in told["options"]], [1, 2, 3])
        self.assertEqual(sorted(o["score"] for o in told["options"])[::-1], [o["score"] for o in told["options"]])
        first = told["options"][0]
        self.assertEqual([(w["need"], w["name"]) for w in first["where"]], [("cama", "Cama"), ("roupeiro", "Roupeiro")])
        self.assertEqual([w["at"] for w in first["where"]], ["parede da direita", "parede da esquerda"])
        self.assertEqual((first["left_out"], told["options"][1]["left_out"]), (["Secretária"], []))
        self.assertEqual(furnish.choice_of(doc, room), "")

    def test_the_next_one_is_made_and_kept(self):
        doc, room, _door, _window, _walls = bedroom()
        commands.run(doc, "doc.furnish.rooms", {})
        first, mark = pieces(doc), doc.undo_mark()
        result = commands.run(doc, "doc.furnish.rooms", {"alternative": "next"})
        self.assertTrue(result.ok, result.message)
        told = result.data["rooms"][0]
        self.assertEqual((told["alternative"], told["of"], told["chosen"], doc.undo_mark() - mark), (2, 3, True, 1))
        second = pieces(doc)
        self.assertNotEqual(sorted(second.values()), sorted(first.values()))
        self.assertIn("secretaria", keys(doc))                          # (the one with the desk)
        self.assertEqual(told["missing"], [])
        self.assertNotEqual(furnish.choice_of(doc, room), "")
        self.assertEqual(commands.run(doc, "doc.furnish.check", {}).data["hard"], 0)
        # asked again — as it is, or preferring something else —: the one chosen stays, no undo step
        for params in ({}, {"objective": "circulation"}, {"objective": "free"}):
            again = commands.run(doc, "doc.furnish.rooms", params)
            if params.get("objective") == "free":                       # (the essential only: the desk is not it)
                continue
            self.assertEqual((again.data["rooms"][0]["alternative"], pieces(doc), doc.undo_mark() - mark),
                             (2, second, 1), params)
        # the best again: the first ones' places, the room keeping nothing; undone, its choice is back
        commands.run(doc, "doc.furnish.rooms", {"alternative": "next"})
        back = commands.run(doc, "doc.furnish.rooms", {"alternative": "best"})
        self.assertEqual((back.data["rooms"][0]["alternative"], back.data["rooms"][0]["chosen"]), (1, False))
        self.assertEqual((sorted(pieces(doc).values()), furnish.choice_of(doc, room)), (sorted(first.values()), ""))
        doc.undo()
        self.assertNotEqual(furnish.choice_of(doc, room), "")

    def test_round_by_number_and_cleared(self):
        doc, room, _door, _window, _walls = bedroom()
        commands.run(doc, "doc.furnish.rooms", {})
        first = sorted(pieces(doc).values())
        last = commands.run(doc, "doc.furnish.rooms", {"alternative": "previous"})      # (before the first: the last)
        self.assertEqual(last.data["rooms"][0]["alternative"], 3)
        third = sorted(pieces(doc).values())
        round_ = commands.run(doc, "doc.furnish.rooms", {"alternative": "next"})        # (after the last: the first)
        self.assertEqual((round_.data["rooms"][0]["alternative"], sorted(pieces(doc).values())), (1, first))
        by_number = commands.run(doc, "doc.furnish.rooms", {"choice": 3})
        self.assertEqual((by_number.data["rooms"][0]["alternative"], sorted(pieces(doc).values())), (3, third))
        beyond = commands.run(doc, "doc.furnish.rooms", {"choice": 9})                  # (there is no ninth: the last)
        self.assertEqual((beyond.data["rooms"][0]["alternative"], beyond.undo_steps), (3, 0))
        cleared = commands.run(doc, "doc.furnish.clear", {})
        self.assertEqual((keys(doc), furnish.choice_of(doc, room)), ([], ""))
        self.assertTrue(cleared.ok)
        fresh = commands.run(doc, "doc.furnish.rooms", {})
        self.assertEqual((fresh.data["rooms"][0]["alternative"], sorted(pieces(doc).values())), (1, first))

    def test_another_bench_for_a_kitchen(self):
        doc, room, _door, _window, _walls = bedroom(3.2, 3.8, "Cozinha", window_at=1.0)
        result = commands.run(doc, "doc.furnish.rooms", {})
        told = result.data["rooms"][0]
        self.assertEqual((told["alternative"], told["of"]), (1, 3))
        self.assertEqual(told["options"][0]["where"][0]["name"], "Bancada em L de 5,40 m")
        self.assertEqual(told["options"][0]["where"][0]["at"],
                         "lava-loiça na parede de cima, frigorífico na parede de cima, placa na parede da direita")
        top, mark = list(doc.ifc.worktops()), doc.undo_mark()
        other = commands.run(doc, "doc.furnish.rooms", {"alternative": "next"})
        self.assertTrue(other.ok, other.message)
        self.assertEqual((other.data["rooms"][0]["alternative"], doc.undo_mark() - mark), (2, 1))
        self.assertEqual(len(doc.ifc.worktops()), 1)                    # (the old bench's worktop went with it)
        self.assertNotEqual(list(doc.ifc.worktops()), top)
        self.assertEqual([keys(doc).count(k) for k in ("lava_loica", "placa", "frigorifico")], [1, 1, 1])
        self.assertEqual(commands.run(doc, "doc.furnish.check", {}).data["hard"], 0)
        # without its wall units it is still the bench chosen
        bare = commands.run(doc, "doc.furnish.rooms", {"upper": False})
        self.assertEqual((bare.data["rooms"][0]["alternative"], keys(doc).count("armario_parede")), (2, 0))


def made_for(doc, room, need):
    """The pieces the program placed in a room for a need of its programme: [GlobalId]."""
    return [i.key for i in furnish.read_room(doc, room).items if (i.auto or {}).get("need") == need]


class Locks(unittest.TestCase):
    """0.682 — a piece locked: it stays where it is, the rest is arranged round it."""

    def test_locked_in_one_undo_step_and_only_what_is_the_programs(self):
        doc, room, _door, _window, walls = bedroom()
        mine = bim.add_loose(doc, "planta", np.array((3.8, 0.4, 0.0)), 0.0)
        commands.run(doc, "doc.furnish.rooms", {})
        ward = made_for(doc, room, "roupeiro")
        mark = doc.undo_mark()
        result = commands.run(doc, "doc.furnish.lock", {"elements": ward + [mine, walls[0]]})
        self.assertTrue(result.ok, result.message)
        d = result.data
        self.assertEqual((result.changed, d["names"], d["pieces"], d["already"], d["by_hand"], d["other"],
                          d["rooms"], doc.undo_mark() - mark),
                         (ward, ["Roupeiro 1"], 1, 0, 1, 1, [room], 1))
        self.assertEqual((furnish.locked(doc, ward[0]), furnish.locked(doc, mine)), (True, False))
        item = next(i for i in furnish.read_room(doc, room).items if i.key == ward[0])
        self.assertEqual((item.fixed, item.locked, item.auto["need"]), (True, True, "roupeiro"))
        again = commands.run(doc, "doc.furnish.lock", {"elements": ward})      # (already so: no step)
        self.assertEqual((again.changed, again.data["already"], doc.undo_mark() - mark), ([], 1, 1))
        # a piece placed by hand alone: it always stays — said, nothing written
        hand = commands.run(doc, "doc.furnish.lock", {"elements": [mine]})
        self.assertEqual((hand.ok, hand.changed, hand.data["by_hand"], doc.undo_mark() - mark), (True, [], 1, 1))
        # nothing that is furniture: it says what to select
        for elements in ([], [walls[0]]):
            none = commands.run(doc, "doc.furnish.lock", {"elements": elements, "selected": True})
            self.assertFalse(none.ok)
            self.assertIn("Selecione primeiro a peça a trancar", none.message)
        doc.undo()
        self.assertFalse(furnish.locked(doc, ward[0]))
        doc.redo()
        off = commands.run(doc, "doc.furnish.lock", {"elements": ward, "locked": False})
        self.assertEqual((off.changed, furnish.locked(doc, ward[0]), doc.undo_mark() - mark), (ward, False, 2))
        item = next(i for i in furnish.read_room(doc, room).items if i.key == ward[0])
        self.assertEqual((item.fixed, item.locked), (False, False))     # (the program's again, to arrange)

    def test_the_rest_is_arranged_round_it(self):
        doc, room, _door, _window, _walls = bedroom()
        free = commands.run(doc, "doc.furnish.rooms", {}).data["rooms"][0]
        ward = made_for(doc, room, "roupeiro")
        place = pieces(doc)[ward[0]]
        commands.run(doc, "doc.furnish.lock", {"elements": ward})
        mark, before = doc.undo_mark(), pieces(doc)
        same = commands.run(doc, "doc.furnish.rooms", {})                # (asked again: nothing moves, no step)
        told = same.data["rooms"][0]
        self.assertEqual((pieces(doc), doc.undo_mark() - mark), (before, 0))
        self.assertEqual((told["locked"], told["by_hand"], told["satisfied"]), (["Roupeiro 1"], 0, ["Roupeiro"]))
        self.assertLess(told["of"], free["of"])                          # (only those with the wardrobe there)
        self.assertGreaterEqual(told["of"], 2)
        self.assertTrue(all("Roupeiro" not in [w["name"] for w in o["where"]] for o in told["options"]))
        other = commands.run(doc, "doc.furnish.rooms", {"alternative": "next"})
        self.assertEqual((other.data["rooms"][0]["alternative"], doc.undo_mark() - mark), (2, 1))
        after = pieces(doc)
        self.assertEqual(after[ward[0]], place)                          # (the same element, where it was)
        self.assertNotEqual({k: v for k, v in after.items() if v[0] == "cama_casal"},
                            {k: v for k, v in before.items() if v[0] == "cama_casal"})
        self.assertEqual(commands.run(doc, "doc.furnish.check", {}).data["hard"], 0)
        for objective in ("circulation", "balanced"):                    # (the one chosen round it stays)
            commands.run(doc, "doc.furnish.rooms", {"objective": objective})
            self.assertEqual((pieces(doc), doc.undo_mark() - mark), (after, 1), objective)
        # taken away: the locked one stays, and is said
        cleared = commands.run(doc, "doc.furnish.clear", {})
        self.assertEqual((keys(doc), cleared.data["kept_locked"], cleared.data["kept_changed"]),
                         (["roupeiro"], 1, 0))
        commands.run(doc, "doc.furnish.lock", {"elements": ward, "locked": False})
        commands.run(doc, "doc.furnish.clear", {})
        self.assertEqual(keys(doc), [])

    def test_one_piece_of_a_set_keeps_the_set_and_a_room_all_of_its(self):
        doc, room, _door, _window, _walls = bedroom()
        commands.run(doc, "doc.furnish.rooms", {})
        before = pieces(doc)
        table = [g for g, v in before.items() if v[0] == "mesa_cabeceira"][:1]
        commands.run(doc, "doc.furnish.lock", {"elements": table})
        mark = doc.undo_mark()
        for how in ("next", "previous", "best"):                         # (the bed and its tables: one thing)
            told = commands.run(doc, "doc.furnish.rooms", {"alternative": how}).data["rooms"][0]
            self.assertEqual({g: v for g, v in pieces(doc).items() if v[0] != "roupeiro"},
                             {g: v for g, v in before.items() if v[0] != "roupeiro"}, how)
            self.assertIn("Cama", told["satisfied"])
        # the room chosen: all that the program placed in it
        whole = commands.run(doc, "doc.furnish.lock", {"elements": [room]})
        self.assertEqual((whole.data["pieces"], len(whole.changed), whole.data["already"]), (4, 3, 1))
        now, mark = pieces(doc), doc.undo_mark()
        for params in ({"alternative": "next"}, {"objective": "circulation"}):
            commands.run(doc, "doc.furnish.rooms", params)
            self.assertEqual((pieces(doc), doc.undo_mark() - mark), (now, 0), params)
        cleared = commands.run(doc, "doc.furnish.clear", {})
        self.assertEqual((cleared.data["objects"], cleared.data["kept_locked"]), (0, 4))
        off = commands.run(doc, "doc.furnish.lock", {"elements": [room], "locked": False})
        self.assertEqual(len(off.changed), 4)

    def test_a_unit_of_a_kitchens_bench_keeps_the_bench(self):
        doc, room, _door, _window, _walls = bedroom(3.2, 3.8, "Cozinha", window_at=1.0)
        commands.run(doc, "doc.furnish.rooms", {})
        before, top = pieces(doc), list(doc.ifc.worktops())
        fridge = [g for g, v in before.items() if v[0] == "frigorifico"]
        commands.run(doc, "doc.furnish.lock", {"elements": fridge})
        mark = doc.undo_mark()
        told = commands.run(doc, "doc.furnish.rooms", {"alternative": "next"}).data["rooms"][0]
        self.assertEqual((pieces(doc), list(doc.ifc.worktops()), doc.undo_mark() - mark), (before, top, 0))
        self.assertEqual((told["locked"], told["satisfied"]), (["Frigorífico 1"], ["Bancada de cozinha"]))
        commands.run(doc, "doc.furnish.lock", {"elements": fridge, "locked": False})
        commands.run(doc, "doc.furnish.rooms", {"alternative": "next"})  # (unlocked: another bench again)
        self.assertNotEqual(sorted(pieces(doc).values()), sorted(before.values()))
        self.assertEqual(len(doc.ifc.worktops()), 1)

    def test_which_arrangement_is_the_rooms(self):
        from types import SimpleNamespace as N
        from arqbim.model.furnish_commands import _kept_at, _pick

        def lay(*parts):
            return N(placed=[N(key=k, side=s, unit=N(tag="")) for k, s in parts])

        found = [lay(("cama", 1)), lay(("cama", 3), ("secretaria", 2)), lay(("cama", 0))]
        marks = ["cama:1", "cama:3;secretaria:2", "cama:0"]
        self.assertEqual([_kept_at(marks, m) for m in marks], [0, 1, 2])
        # kept before a piece was locked: it says more than the arrangements now do — the one agreeing with it
        self.assertEqual(_kept_at(marks, "cama:3;roupeiro:0;secretaria:2"), 1)
        self.assertEqual(_kept_at(marks, "cama:0;roupeiro:2"), 2)
        # kept with a piece locked, unlocked since: it says less
        self.assertEqual(_kept_at(["cama:1;roupeiro:0", "cama:3;roupeiro:0"], "cama:3"), 1)
        self.assertEqual((_kept_at(marks, ""), _kept_at(marks, "cama:2"), _kept_at(marks, "sofa:1")),
                         (None, None, None))
        # none kept: «next» starts from the one standing; asked as it is, the best — with a piece locked, the one
        # standing round it
        self.assertEqual(_pick(found, "", "next", None, lambda: 1), (2, "cama:0"))
        self.assertEqual(_pick(found, "", "previous", None, lambda: 1), (0, ""))
        self.assertEqual(_pick(found, "", "next", None, lambda: None), (1, "cama:3;secretaria:2"))
        self.assertEqual(_pick(found, "", "keep", None, lambda: 1), (0, None))
        self.assertEqual(_pick(found, "", "keep", None, lambda: 1, True), (1, None))
        self.assertEqual(_pick(found, "", "keep", None, lambda: None, True), (0, None))
        self.assertEqual(_pick(found, "cama:0", "keep", None, lambda: 1, True), (2, None))


class Checking(unittest.TestCase):
    def test_furniture_placed_by_hand_that_does_not_work(self):
        doc, _room, _door, _window, _walls = bedroom()
        bim.add_loose(doc, "cama_casal", np.array((0.95, 1.2, 0.0)), 0.0)       # (in the door's swing)
        bim.add_cabinet(doc, (2.0, 3.6), 180.0, core_cab.Cabinet.of("wardrobe", width=1.5))   # (over the window)
        mark = doc.undo_mark()
        result = commands.run(doc, "doc.furnish.check", {})
        self.assertEqual((result.ok, doc.undo_mark()), (True, mark))
        codes = sorted(i["code"] for i in result.data["issues"] if i["hard"])
        self.assertIn("door", codes)
        self.assertIn("window", codes)
        self.assertTrue(all(i["text"] for i in result.data["issues"]))
        failed = commands.run(doc, "doc.furnish.check", {"fail_on": "hard"})
        self.assertEqual((failed.ok, failed.error), (False, "failed_check"))

    def test_a_place_nobody_gets_to(self):
        doc, _room, _door, _window, _walls = bedroom()
        # a desk in the far corner behind two wardrobes standing across the room, 35 cm between them
        bim.add_loose(doc, "secretaria", np.array((3.4, 3.3, 0.0)), 0.0)
        bim.add_cabinet(doc, (0.1, 2.0), 270.0, core_cab.Cabinet.of("wardrobe", width=1.8))
        result = commands.run(doc, "doc.furnish.check", {})
        self.assertTrue(result.ok, result.message)
        self.assertIsNotNone(result.data["rooms"][0]["throat"])


class Automations(unittest.TestCase):
    """The same, through the automation engine — the way the «Automação» tab runs it."""

    def run_flow(self, doc, key, inputs=None, selection=(), trial=False):
        from arqbim.core.automation import native
        from arqbim.model import automation
        flow = native.get(key)
        return flow, automation.run(doc, flow, inputs or {}, automation.context_of(doc, selection=selection),
                                    trial=trial)

    def test_furnish_on_the_active_storey_and_what_the_panel_says(self):
        from arqbim.ui import automation_panel
        doc, _room, _door, _window, _walls = bedroom()
        mark = doc.undo_mark()
        flow, run = self.run_flow(doc, "mobilar")
        self.assertEqual((run.state, doc.undo_mark() - mark, run.total("created")), ("done", 1, 4))
        self.assertEqual([s.id for s in run.steps if s.state == "done"], ["mobilar_piso"])
        words = automation_panel.run_words(run, flow)
        self.assertIn("4 peça(s) em 1 compartimento(s)", words)
        self.assertIn("Quarto (Quarto de casal): ", words)
        self.assertIn("passagem mais apertada", words)
        again_flow, again = self.run_flow(doc, "mobilar")
        self.assertEqual((again.state, again.undo_steps, doc.undo_mark() - mark), ("done", 0, 1))
        self.assertIn("ficaram como estavam", automation_panel.run_words(again, again_flow))

    def test_the_bathrooms_alone_with_their_own_automation(self):
        from arqbim.ui import automation_panel
        doc, _room, _door, _window, _walls = bedroom(3.2, 2.6, "Casa de banho")
        mark = doc.undo_mark()
        _flow, tried = self.run_flow(doc, "equipar_sanitarios", trial=True)
        self.assertEqual((tried.state, tried.total("created"), doc.undo_mark(), keys(doc)), ("trial", 4, mark, []))
        flow, run = self.run_flow(doc, "equipar_sanitarios", {"bath": "duche"})
        self.assertEqual((run.state, doc.undo_mark() - mark), ("done", 1))
        self.assertEqual(keys(doc), ["base_duche", "bide", "lavatorio", "sanita"])
        words = automation_panel.run_words(run, flow)
        self.assertIn("Casa de banho (Casa de banho): ", words)
        self.assertIn("Base de duche", words)

    def test_a_trial_changes_nothing_and_says_what_it_would_do(self):
        doc, _room, _door, _window, _walls = bedroom()
        mark, before = doc.undo_mark(), len(doc.objects)
        _flow, run = self.run_flow(doc, "mobilar", trial=True)
        self.assertEqual((run.state, run.total("created"), doc.undo_mark(), len(doc.objects), keys(doc)),
                         ("trial", 4, mark, before, []))

    def test_the_selected_room_only_and_none_selected_is_said(self):
        doc, room, _door, _window, _walls = bedroom()
        _flow, none = self.run_flow(doc, "mobilar", {"where": "selection"})
        self.assertEqual((none.state, keys(doc)), ("failed", []))
        self.assertIn("Selecione primeiro", none.message)
        _flow, one = self.run_flow(doc, "mobilar", {"where": "selection", "bedroom": "individual"}, [room])
        self.assertEqual(one.state, "done")
        self.assertIn("cama_solteiro", keys(doc))

    def test_the_kitchens_alone_with_their_own_automation(self):
        from arqbim.ui import automation_panel
        doc, _room, _door, _window, _walls = bedroom(3.2, 3.8, "Cozinha", window_at=1.0)
        mark = doc.undo_mark()
        _flow, tried = self.run_flow(doc, "equipar_cozinhas", trial=True)
        self.assertEqual((tried.state, doc.undo_mark(), keys(doc), len(doc.ifc.worktops())), ("trial", mark, [], 0))
        self.assertGreater(tried.total("created"), 10)
        flow, run = self.run_flow(doc, "equipar_cozinhas", {"upper": False})
        self.assertEqual((run.state, doc.undo_mark() - mark), ("done", 1))
        self.assertEqual([s.id for s in run.steps if s.state == "done"], ["equipar_cozinha_piso"])
        self.assertEqual((keys(doc).count("armario_parede"), keys(doc).count("placa"), len(doc.ifc.worktops())),
                         (0, 1, 1))
        words = automation_panel.run_words(run, flow)
        self.assertIn("Cozinha (Cozinha): Bancada em L", words)
        self.assertIn("triângulo de trabalho", words)
        self.assertNotIn("móveis superiores", words)
        _flow, bath = self.run_flow(doc, "equipar_sanitarios")     # (the bathrooms' own leaves it alone)
        self.assertEqual((bath.undo_steps, keys(doc).count("placa")), (0, 1))

    def test_another_arrangement_asked_of_the_engine(self):
        from arqbim.core.automation import native
        from arqbim.ui import automation_panel
        for key in ("mobilar", "equipar_sanitarios", "equipar_cozinhas"):
            prop = native.get(key).inputs["alternative"]
            self.assertEqual((prop["default"], prop["hidden"]), ("keep", True), key)
        doc, room, _door, _window, _walls = bedroom()
        flow, run = self.run_flow(doc, "mobilar")
        words = automation_panel.run_words(run, flow)
        self.assertIn("alternativa 1 de 3 (a melhor)", words)
        self.assertIn("▸ 1) Cama: parede da direita; Roupeiro: parede da esquerda; sem Secretária — pontuação", words)
        self.assertEqual(automation_panel.alternative_rooms(run), [(room, "Quarto", 1, 3)])
        mark = doc.undo_mark()
        flow, other = self.run_flow(doc, "mobilar", {"where": "selection", "alternative": "next"}, [room])
        self.assertEqual((other.state, doc.undo_mark() - mark), ("done", 1))
        words = automation_panel.run_words(other, flow)
        self.assertIn("alternativa 2 de 3 (escolhida por si)", words)
        self.assertIn("▸ 2) ", words)
        _flow, again = self.run_flow(doc, "mobilar")
        self.assertEqual((again.undo_steps, automation_panel.alternative_rooms(again)), (0, [(room, "Quarto", 2, 3)]))

    def test_locked_and_unlocked_by_the_engine(self):
        from arqbim.core.automation import native
        from arqbim.ui import automation_panel
        self.assertEqual([native.get(k).category for k in ("trancar_pecas", "destrancar_pecas")],
                         ["furnishing", "furnishing"])
        doc, room, _door, _window, _walls = bedroom()
        self.run_flow(doc, "mobilar")
        ward = made_for(doc, room, "roupeiro")
        mark = doc.undo_mark()
        flow, none = self.run_flow(doc, "trancar_pecas")                 # (nothing selected: it says what to do)
        self.assertEqual((none.ok, doc.undo_mark()), (False, mark))
        self.assertIn("Selecione primeiro a peça a trancar", automation_panel.run_words(none, flow))
        flow, tried = self.run_flow(doc, "trancar_pecas", selection=ward, trial=True)
        self.assertEqual((tried.state, furnish.locked(doc, ward[0]), doc.undo_mark()), ("trial", False, mark))
        flow, run = self.run_flow(doc, "trancar_pecas", selection=ward)
        self.assertEqual((run.state, run.undo_steps, run.total("changed"), furnish.locked(doc, ward[0])),
                         ("done", 1, 1, True))
        self.assertIn("1 peça(s) trancada(s) — Roupeiro 1. Ficam onde estão", automation_panel.run_words(run, flow))
        flow, again = self.run_flow(doc, "trancar_pecas", selection=ward)
        self.assertEqual(again.undo_steps, 0)
        self.assertIn("nada a trancar; 1 já estava(m) assim", automation_panel.run_words(again, flow))
        flow, furnished = self.run_flow(doc, "mobilar")
        words = automation_panel.run_words(furnished, flow)
        self.assertIn("; 1 trancada(s)", words)
        self.assertIn("trancada(s), ficam onde estão: Roupeiro 1", words)
        self.assertNotIn("objeto(s) seus mantidos", words)
        flow, cleared = self.run_flow(doc, "tirar_mobiliario")
        self.assertIn("3 peça(s) tirada(s); 1 trancada(s), mantida(s)", automation_panel.run_words(cleared, flow))
        flow, off = self.run_flow(doc, "destrancar_pecas", selection=ward)
        self.assertEqual((off.undo_steps, furnish.locked(doc, ward[0])), (1, False))
        self.assertIn("1 peça(s) destrancada(s) — Roupeiro 1", automation_panel.run_words(off, flow))

    def test_check_and_clear(self):
        from arqbim.ui import automation_panel
        doc, _room, _door, _window, _walls = bedroom()
        mine = bim.add_loose(doc, "planta", np.array((3.8, 0.4, 0.0)), 0.0)
        self.run_flow(doc, "mobilar", {"where": "all"})
        flow, checked = self.run_flow(doc, "verificar_mobiliario", {"where": "all"})
        self.assertEqual((checked.state, checked.undo_steps), ("done", 0))
        self.assertIn("1 compartimento(s) verificados — 0 problema(s)", automation_panel.run_words(checked, flow))
        flow, cleared = self.run_flow(doc, "tirar_mobiliario", {"where": "all"})
        self.assertEqual((cleared.state, cleared.undo_steps, list(pieces(doc))), ("done", 1, [mine]))
        self.assertIn("4 peça(s) tirada(s)", automation_panel.run_words(cleared, flow))

    def test_the_wheelchair_profile_is_asked_of_the_engine(self):
        doc, _room, _door, _window, _walls = bedroom(4.8, 4.2, window_at=1.8)
        _flow, run = self.run_flow(doc, "mobilar", {"who": "cadeira_rodas"})
        told = run.steps[0].data if run.steps[0].state == "done" else next(
            s.data for s in run.steps if s.state == "done")
        self.assertEqual(told["profile"], "cadeira_rodas")
        self.assertGreaterEqual(told["rooms"][0]["throat"], 0.9)


if __name__ == "__main__":
    unittest.main()
