"""0.691 — AutoStructure on a project (docs/ARQSYNTH_AUTOSTRUCTURE.md): the building read from the model, the
structure generated through the command — columns and beams of the program's own, marked, tied —, run again, undone,
changed by hand, locked, set against the architecture as it is now; the strategy kept in the project; the
automations of the group. The generator alone: tests/test_autostructure_core.py."""

import json
import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

from arqbim.core.automation import flow as flows  # noqa: E402
from arqbim.core.automation import native  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import autostructure as au  # noqa: E402
from arqbim.model import automation, bim, commands  # noqa: E402
from arqbim.model.document import Document  # noqa: E402

WALL = catalog.BY_KEY["parede_alv_20"]
DOOR = catalog.OPENING_BY_KEY["porta_80"]


def points(*plan, z=0.0):
    return [np.array((x, y, z), dtype=float) for x, y in plan]


def house(width=10.0, depth=8.0, inner=True):
    """A house `width` × `depth` (axes), an inner wall across its middle: (doc, the 4 outer walls, the inner)."""
    doc = Document()
    outer = bim.add_wall_loop(doc, points((0, 0), (width, 0), (width, depth), (0, depth)), WALL)
    wall = bim.add_wall(doc, np.array((width / 2, 0.0, 0.0)), np.array((width / 2, depth, 0.0)), WALL) \
        if inner else None
    return doc, outer, wall


def upper(doc, plan, level=2.8, name="Piso 1"):
    storey = bim.add_storey(doc, name, level)
    return storey, bim.add_wall_loop(doc, points(*plan, z=level), WALL, storey=storey)


def run(doc, command, params=None, **more):
    result = commands.run(doc, command, params or {}, **more)
    assert result.ok, result.message
    return result


def columns(doc):
    return sorted(o.id for o in doc.objects.values() if o.is_bim and o.ifc_class == "IfcColumn")


def beams(doc):
    return sorted(o.id for o in doc.objects.values() if o.is_bim and o.ifc_class == "IfcBeam")


def places(doc, storey=None):
    return sorted((round(float(doc.ifc.column_box(g)[0][0]), 3), round(float(doc.ifc.column_box(g)[0][1]), 3))
                  for g in columns(doc) if storey is None or doc.get(g).storey == storey)


class Generate(unittest.TestCase):
    def test_the_columns_and_beams_of_a_house(self):
        doc, _outer, _inner = house()
        data = run(doc, "doc.structure.generate").data
        # (the corner ones inside the wall, their end at the corner's outer face: 15 cm in from the axes' corner)
        self.assertEqual(places(doc), [(0.0, 4.0), (0.15, 0.0), (0.15, 8.0), (5.0, 0.0), (5.0, 4.0), (5.0, 8.0),
                                       (9.85, 0.0), (9.85, 8.0), (10.0, 4.0)])
        self.assertEqual((data["columns"], data["beams"]), (9, 10))
        self.assertEqual((len(columns(doc)), len(beams(doc))), (9, 10))
        self.assertEqual((data["errors"], data["warnings"]), (0, 0))
        self.assertEqual(data["strategy"]["state"], "conceptual")
        self.assertEqual(data["strategy"]["span"], 5.0)
        self.assertEqual(data["storeys"][0]["inner_lines"], 1)
        self.assertTrue(data["strategy"]["needs"])                 # (what is missing is always said)

    def test_they_are_the_programs_own_columns_and_beams(self):
        """IFC columns and beams of the type asked, the longer side along the wall, as tall as the storey, the
        beams tied to their columns — what the analytical model and the analysis already read."""
        doc, _outer, _inner = house()
        run(doc, "doc.structure.generate")
        for guid in columns(doc):
            self.assertEqual(doc.ifc.kind_of(guid), "column")
            _centre, _x, (a, b), base, top = doc.ifc.column_box(guid)
            self.assertEqual((round(2 * a, 3), round(2 * b, 3)), (0.2, 0.5))
            self.assertAlmostEqual(base, 0.0)
            self.assertAlmostEqual(top, bim.WALL_HEIGHT, places=3)
        corner = next(g for g in columns(doc) if tuple(np.round(doc.ifc.column_box(g)[0], 3)) == (10.0, 4.0))
        for guid in beams(doc):                                    # (each beam along its wall's axis, not askew)
            a, b = doc.get(guid).mesh.bounds()
            self.assertLess(min(b[0] - a[0], b[1] - a[1]), 0.21)
        _centre, x_dir, (half_x, _half_y), _base, _top = doc.ifc.column_box(corner)
        self.assertAlmostEqual(abs(float(x_dir[0])), 1.0)          # (its 20 cm across the wall that runs along Y)
        self.assertAlmostEqual(half_x, 0.1)
        tied = doc.ifc.beams_of(columns(doc))
        self.assertEqual(sorted(tied), beams(doc))
        model = bim.analytical_model(doc)
        self.assertEqual((len({m.guid for m in model.members if m.kind == "column"}),
                          len({m.guid for m in model.members if m.kind == "beam"})), (9, 10))

    def test_run_again_nothing_is_doubled_and_no_undo_step(self):
        doc, _outer, _inner = house()
        first = run(doc, "doc.structure.generate")
        before = (columns(doc), beams(doc))
        steps = doc.undo_mark()
        again = run(doc, "doc.structure.generate")
        self.assertEqual((columns(doc), beams(doc)), before)
        self.assertEqual(again.created + again.removed, [])
        self.assertEqual(again.data["kept"], 20)                   # (9 columns, 10 beams and — 0.693 — the slab)
        self.assertEqual(doc.undo_mark(), steps)
        self.assertEqual(len(first.created), 20)

    def test_one_undo_step(self):
        doc, _outer, _inner = house()
        run(doc, "doc.structure.generate")
        doc.undo()
        self.assertEqual((columns(doc), beams(doc)), ([], []))
        self.assertEqual(au.settings(doc)["state"], "")
        doc.redo()
        self.assertEqual((len(columns(doc)), len(beams(doc))), (9, 10))
        self.assertEqual(au.settings(doc)["state"], "conceptual")

    def test_a_preview_makes_nothing(self):
        doc, _outer, _inner = house()
        result = run(doc, "doc.structure.generate", preview=True)
        self.assertEqual(columns(doc), [])
        self.assertTrue(result.data["would_change"])
        self.assertEqual((result.data["columns"], result.data["made_columns"]), (9, 9))

    def test_no_wall_door_or_room_is_changed(self):
        doc, outer, _inner = house()
        frame = bim.wall_frame(doc, outer[0])
        door = bim.add_opening(doc, outer[0], DOOR, frame, frame.x0 + 1.5, -1)
        room = bim.add_room(doc, (2.5, 4.0), "Sala")
        before = {g: (doc.ifc.wall_axis(g)[0].tolist(), doc.ifc.wall_axis(g)[1].tolist(), doc.ifc.wall_params(g))
                  for g in outer}
        area = doc.ifc.space_info(room)["area"]
        run(doc, "doc.structure.generate")
        after = {g: (doc.ifc.wall_axis(g)[0].tolist(), doc.ifc.wall_axis(g)[1].tolist(), doc.ifc.wall_params(g))
                 for g in outer}
        self.assertEqual(before, after)
        self.assertIsNotNone(doc.ifc.by_guid(door))
        self.assertAlmostEqual(doc.ifc.space_info(room)["area"], area, places=3)

    def test_no_column_in_the_door(self):
        doc, outer, _inner = house(8.0, 4.0, inner=False)
        frame = bim.wall_frame(doc, outer[0])
        bim.add_opening(doc, outer[0], DOOR, frame, frame.x0 + 3.7, -1)        # (a door where the middle one would go)
        data = run(doc, "doc.structure.generate").data
        self.assertEqual(data["errors"], 0)
        south = [x for x, y in places(doc) if y == 0.0]
        self.assertEqual(len(south), 3)
        self.assertFalse(3.6 - 0.35 < south[1] < 4.4 + 0.35, south[1])

    def test_nothing_to_read(self):
        doc = Document()
        result = commands.run(doc, "doc.structure.generate", {})
        self.assertFalse(result.ok)
        self.assertEqual(result.error, "precondition")


def slabs(doc):
    return sorted(o.id for o in doc.objects.values() if o.is_bim and o.ifc_class == "IfcSlab")


class Slabs(unittest.TestCase):
    """(0.693) The slab over each storey: the program's own slab, marked, made again without doubling; the
    architect's own stands."""

    def test_the_slab_over_a_house(self):
        doc, _outer, _inner = house()
        data = run(doc, "doc.structure.generate").data
        self.assertEqual((data["slabs"], data["made_slabs"], data["slab_area"]), (1, 1, 83.64))
        self.assertEqual((data["storeys"][0]["slabs"], data["storeys"][0]["slab_area"]), (1, 83.64))
        self.assertEqual((data["strategy"]["slab"], data["strategy"]["slabs"]), ("laje_15", "all"))
        made = slabs(doc)
        self.assertEqual(len(made), 1)
        info = doc.ifc.slab_outline(made[0])
        self.assertEqual(info["function"], "estrutural")
        self.assertAlmostEqual(info["top"], bim.WALL_HEIGHT, places=3)     # (its top at the beams' top)
        self.assertAlmostEqual(info["thickness"], 0.15, places=3)
        self.assertAlmostEqual(info["area"], 10.2 * 8.2, places=2)
        corners = sorted((round(x, 2), round(y, 2)) for x, y in info["outline"])
        self.assertEqual(corners, [(-0.1, -0.1), (-0.1, 8.1), (10.1, -0.1), (10.1, 8.1)])
        self.assertEqual(au.stamp_of(doc.ifc, doc.ifc.by_guid(made[0]))["state"], "conceptual")
        self.assertTrue(any("espessura do tipo" in note for note in data["strategy"]["notes"]))
        doc.undo()
        self.assertEqual(slabs(doc), [])

    def test_the_floor_of_the_upper_storey_and_the_roof(self):
        doc, _outer, _inner = house(10.0, 6.0)
        storey, _walls = upper(doc, ((0, 0), (5, 0), (5, 6), (0, 6)))
        data = run(doc, "doc.structure.generate").data
        self.assertEqual((data["slabs"], [s["slabs"] for s in data["storeys"]]), (2, [1, 1]))
        found = sorted((round(doc.ifc.slab_outline(g)["top"], 3), round(doc.ifc.slab_outline(g)["area"], 2),
                        doc.get(g).storey == storey) for g in slabs(doc))
        # (the floor of the upper storey — over all the ground floor, in the upper storey —, and the roof)
        self.assertEqual(found, [(2.8, round(10.2 * 6.2, 2), True), (5.6, round(5.2 * 6.2, 2), True)])
        before, steps = slabs(doc), doc.undo_mark()
        again = run(doc, "doc.structure.generate")
        self.assertEqual((slabs(doc), doc.undo_mark(), again.created), (before, steps, []))

    def test_which_slabs_and_of_which_type(self):
        doc, _outer, _inner = house(10.0, 6.0)
        upper(doc, ((0, 0), (5, 0), (5, 6), (0, 6)))
        run(doc, "doc.structure.generate", {"slabs": "floors", "slab": "laje_12"})
        self.assertEqual([round(doc.ifc.slab_outline(g)["top"], 3) for g in slabs(doc)], [2.8])
        self.assertAlmostEqual(doc.ifc.slab_outline(slabs(doc)[0])["thickness"], 0.12, places=3)
        self.assertEqual((au.settings(doc)["slabs"], au.settings(doc)["slab"]), ("floors", "laje_12"))
        data = run(doc, "doc.structure.generate", {"slabs": "none"}).data      # (taken away: none is wanted)
        self.assertEqual((slabs(doc), data["slabs"]), ([], 0))
        self.assertEqual(len(columns(doc)), data["columns"])
        self.assertFalse(any("espessura do tipo" in note for note in data["strategy"]["notes"]))
        data = run(doc, "doc.structure.generate", {"slabs": "all"}).data       # (…and the project's type is kept)
        self.assertEqual(len(slabs(doc)), 2)
        self.assertAlmostEqual(doc.ifc.slab_outline(slabs(doc)[0])["thickness"], 0.12, places=3)
        bad = commands.run(doc, "doc.structure.generate", {"slab": "pilar_30"})
        self.assertEqual((bad.ok, bad.error), (False, "invalid_params"))

    def test_the_architects_own_slab_stands(self):
        doc, _outer, _inner = house()
        mine = bim.add_slab_outline(doc, [(0.0, 0.0), (10.0, 0.0), (10.0, 8.0), (0.0, 8.0)], bim.WALL_HEIGHT,
                                    catalog.BY_KEY["laje_12"])
        data = run(doc, "doc.structure.generate").data
        self.assertEqual(slabs(doc), [mine])
        self.assertEqual((data["slabs"], data["slabs_standing"]), (0, 1))
        self.assertIsNone(au.stamp_of(doc.ifc, doc.ifc.by_guid(mine)))
        run(doc, "doc.structure.clear")
        self.assertEqual(slabs(doc), [mine])                       # (never taken away)

    def test_the_rest_is_made_beside_a_slab_of_the_architects(self):
        doc, _outer, _inner = house()
        mine = bim.add_slab_outline(doc, [(-0.1, -0.1), (2.0, -0.1), (2.0, 8.1), (-0.1, 8.1)], bim.WALL_HEIGHT,
                                    catalog.BY_KEY["laje_15"])
        data = run(doc, "doc.structure.generate").data
        made = [g for g in slabs(doc) if g != mine]
        self.assertEqual((len(made), data["slabs"]), (1, 1))
        self.assertAlmostEqual(doc.ifc.slab_outline(made[0])["area"], 8.1 * 8.2, places=2)
        self.assertAlmostEqual(min(x for x, y in doc.ifc.slab_outline(made[0])["outline"]), 2.0, places=3)

    def test_a_slab_changed_by_hand_stays_as_it_was_left(self):
        """An opening for the stair cut in the generated slab, by hand: generating again leaves it — it is not
        filled, and no second slab is made over it."""
        doc, _outer, _inner = house()
        run(doc, "doc.structure.generate")
        slab = slabs(doc)[0]
        info = doc.ifc.slab_outline(slab)
        doc.ifc.set_slab_outline(slab, info["outline"], holes=[[(1.0, 1.0), (3.5, 1.0), (3.5, 2.2), (1.0, 2.2)]])
        self.assertAlmostEqual(doc.ifc.slab_outline(slab)["area"], 83.64 - 3.0, places=2)
        steps = doc.undo_mark()
        data = run(doc, "doc.structure.generate").data
        self.assertEqual((slabs(doc), doc.undo_mark()), ([slab], steps))
        self.assertEqual((data["slabs"], data["slabs_standing"]), (0, 1))
        self.assertAlmostEqual(doc.ifc.slab_outline(slab)["area"], 83.64 - 3.0, places=2)
        check = run(doc, "doc.structure.check").data
        self.assertEqual((check["state_of_model"], check["made"]["slabs"]), ("current", 1))

    def test_locked_and_cleared_as_the_rest(self):
        doc, _outer, _inner = house()
        run(doc, "doc.structure.generate")
        slab = slabs(doc)[0]
        run(doc, "doc.structure.lock", {"elements": [slab], "locked": True})
        run(doc, "doc.structure.generate", {"slab": "laje_12"})
        self.assertEqual(slabs(doc), [slab])                       # (locked: it keeps its type)
        self.assertAlmostEqual(doc.ifc.slab_outline(slab)["thickness"], 0.15, places=3)
        run(doc, "doc.structure.clear")
        self.assertEqual(slabs(doc), [slab])
        run(doc, "doc.structure.clear", {"everything": True})
        self.assertEqual(slabs(doc), [])

    def test_a_storey_past_the_slab_under_it(self):
        doc, _outer, _inner = house(6.0, 5.0, inner=False)
        upper(doc, ((0, 0), (9, 0), (9, 5), (0, 5)))
        data = run(doc, "doc.structure.generate").data
        found = [i for i in data["issues"] if i["code"] == "overhang"]
        self.assertEqual([i["level"] for i in found], ["warning"])
        self.assertIn("balanço", found[0]["text"])


SLAB = catalog.BY_KEY["laje_15"]


def holes(doc, slab):
    """[(x0, y0, x1, y1)] of a slab's openings, rounded."""
    out = []
    for ring in doc.ifc.slab_outline(slab)["holes"]:
        out.append(tuple(round(v, 2) for v in (min(p[0] for p in ring), min(p[1] for p in ring),
                                               max(p[0] for p in ring), max(p[1] for p in ring))))
    return sorted(out)


class Openings(unittest.TestCase):
    """(0.694) The generated slabs opened for the stairs and the elevators of the project."""

    def test_the_slab_is_opened_where_the_stair_reaches_it(self):
        doc, _outer, _inner = house()
        bim.add_stair(doc, np.array((2.0, 1.0, 0.0)), (0.0, 1.0), SLAB)      # (16 risers up to 2,80 m, along +y)
        data = run(doc, "doc.structure.generate").data
        made = slabs(doc)
        self.assertEqual(len(made), 1)
        self.assertEqual(holes(doc, made[0]), [(1.5, 1.0, 2.5, 5.2)])
        self.assertAlmostEqual(doc.ifc.slab_outline(made[0])["area"], 83.64 - 4.2, places=2)
        self.assertEqual([(o["name"], o["kind"], o["storey_name"]) for o in data["openings"]],
                         [("Escada 1", "stair", "Térreo")])
        self.assertEqual(data["storeys"][0]["openings"], 1)
        self.assertTrue(any("São abertas onde passam as escadas" in note for note in data["strategy"]["notes"]))
        self.assertEqual(run(doc, "doc.structure.analyse").data["storeys"][0]["through"], ["Escada 1"])
        steps = doc.undo_mark()
        again = run(doc, "doc.structure.generate")
        self.assertEqual((slabs(doc), doc.undo_mark(), again.created), (made, steps, []))

    def test_a_stair_put_afterwards_opens_the_slab_when_generated_again(self):
        doc, _outer, _inner = house()
        run(doc, "doc.structure.generate")
        before = slabs(doc)
        self.assertEqual(holes(doc, before[0]), [])
        bim.add_stair(doc, np.array((2.0, 1.0, 0.0)), (0.0, 1.0), SLAB)
        self.assertEqual(run(doc, "doc.structure.check").data["state_of_model"], "stale")
        data = run(doc, "doc.structure.generate").data
        after = slabs(doc)
        self.assertEqual((len(after), data["made_slabs"], data["taken"]), (1, 1, 1))
        self.assertNotEqual(after, before)
        self.assertEqual(holes(doc, after[0]), [(1.5, 1.0, 2.5, 5.2)])
        self.assertEqual(len(columns(doc)), data["columns"])       # (the columns and the beams stayed)
        doc.undo()
        self.assertEqual((slabs(doc), holes(doc, before[0])), (before, []))

    def test_the_upper_floor_is_opened_and_the_roof_is_not(self):
        doc, _outer, _inner = house(10.0, 6.0)
        upper(doc, ((0, 0), (10, 0), (10, 6), (0, 6)))
        bim.add_stair(doc, np.array((7.0, 0.8, 0.0)), (0.0, 1.0), SLAB)
        data = run(doc, "doc.structure.generate").data
        found = sorted((round(doc.ifc.slab_outline(g)["top"], 2), holes(doc, g)) for g in slabs(doc))
        self.assertEqual(found, [(2.8, [(6.5, 0.8, 7.5, 5.0)]), (5.6, [])])
        self.assertEqual([s["openings"] for s in data["storeys"]], [1, 0])

    def test_a_steel_stair_and_an_elevator(self):
        doc, _outer, _inner = house()
        bim.add_steel_stair(doc, np.array((2.0, 1.0, 0.0)), (0.0, 1.0), 2.8, 0.9, 0.25)
        run(doc, "doc.structure.generate")
        self.assertEqual(holes(doc, slabs(doc)[0]), [(1.45, 1.0, 2.55, 4.75)])      # (with its stringers' room)
        bim.add_elevator(doc, (7.0, 3.0))                          # (1,60 × 1,75 m inside, walls of 15 cm)
        data = run(doc, "doc.structure.generate").data
        made = slabs(doc)
        self.assertEqual(len(made), 1)
        self.assertEqual(holes(doc, made[0]), [(1.45, 1.0, 2.55, 4.75), (6.85, 2.85, 8.75, 4.9)])
        self.assertEqual(sorted(o["kind"] for o in data["openings"]), ["elevator", "stair"])

    def test_the_architects_own_slab_is_not_opened(self):
        doc, _outer, _inner = house()
        mine = bim.add_slab_outline(doc, [(0.0, 0.0), (10.0, 0.0), (10.0, 8.0), (0.0, 8.0)], bim.WALL_HEIGHT, SLAB)
        bim.add_stair(doc, np.array((2.0, 1.0, 0.0)), (0.0, 1.0), SLAB)
        data = run(doc, "doc.structure.generate").data
        self.assertEqual((slabs(doc), holes(doc, mine)), ([mine], []))
        self.assertEqual((data["openings"], data["slabs_standing"]), ([], 1))

    def test_a_beam_over_the_way_up_is_said(self):
        doc, _outer, _inner = house()                              # (its inner wall at x = 5: a support line)
        bim.add_stair(doc, np.array((3.0, 4.0, 0.0)), (1.0, 0.0), SLAB)      # (across it, from x = 3 to 7,2)
        data = run(doc, "doc.structure.generate").data
        found = [i for i in data["issues"] if i["code"] == "void_beam"]
        self.assertEqual([i["level"] for i in found], ["warning"])
        self.assertIn("uma viga atravessa a abertura de «Escada 1» em 0,90 m", found[0]["text"])
        inside = [i for i in data["issues"] if i["code"] == "void_column"]      # (…and the column in its middle)
        self.assertEqual([(i["level"], i["x"], i["y"]) for i in inside], [("warning", 5.0, 4.0)])
        self.assertIn("fica dentro da abertura de «Escada 1»", inside[0]["text"])


class Storeys(unittest.TestCase):
    def test_every_storey_together(self):
        """The upper storey is half the ground floor, its end wall over the ground floor's inner wall: its columns
        come down inside the walls below, every line of columns goes to the ground."""
        doc, _outer, _inner = house(10.0, 6.0)
        storey, _walls = upper(doc, ((0, 0), (5, 0), (5, 6), (0, 6)))
        data = run(doc, "doc.structure.generate").data
        ground = doc.storeys()[0][0]
        self.assertEqual(data["errors"], 0)
        self.assertEqual(data["stacks"], data["continuous"])
        for xy in places(doc, storey):
            self.assertIn(xy, places(doc, ground))
        tops = {round(float(doc.ifc.column_box(g)[4]), 3) for g in columns(doc) if doc.get(g).storey == ground}
        self.assertEqual(tops, {2.8})                              # (up to the next storey's level)
        found, count = au.continuity(doc)
        self.assertEqual((found, count), ([], len(columns(doc))))

    def test_a_column_does_not_come_down_into_a_corridor(self):
        doc, _outer, _inner = house(10.0, 6.0, inner=False)
        room = bim.add_room(doc, (5.0, 3.0), "Corredor")
        self.assertIsNotNone(room)
        upper(doc, ((0, 0), (5, 0), (5, 3), (0, 3)))
        run(doc, "doc.structure.zone", {"rooms": [room], "kind": "forbidden"})
        data = run(doc, "doc.structure.generate").data
        ground = doc.storeys()[0][0]
        # (0.692) it starts on a transfer beam of the ground floor: a warning, with the beam's span
        self.assertEqual((data["errors"], data["transfers"]), (0, 1))
        found = [i for i in data["issues"] if i["code"] == "transfer"]
        self.assertEqual([(i["x"], i["y"], i["level"]) for i in found], [(5.0, 3.0, "warning")])
        self.assertIn("Corredor", found[0]["text"])
        self.assertIn("viga de transição de 6,00 m", found[0]["text"])
        self.assertIn("transfer_long", [i["code"] for i in data["issues"]])        # (6 m, over the project's 5)
        self.assertNotIn((4.85, 3.0), places(doc, ground))
        self.assertIn((4.85, 0.0), places(doc, ground))            # (a column at each end of the beam: the upper
        #                                                            storey's corner one, that comes down, and a new one)
        self.assertIn((5.0, 6.0), places(doc, ground))
        transfer = [g for g in beams(doc) if doc.get(g).name.startswith("Viga de transição")]
        self.assertEqual(len(transfer), 1)
        start, end, top, _width, _height = doc.ifc.beam_params(transfer[0])
        self.assertAlmostEqual(float(start[0]), 5.0, places=3)     # (along x = 5, from wall to wall, under the slab)
        self.assertAlmostEqual(float(end[0]), 5.0, places=3)
        self.assertAlmostEqual(abs(float(end[1]) - float(start[1])), 6.0 - 0.2, places=2)
        self.assertAlmostEqual(float(top), 2.8, places=3)
        self.assertEqual(au.stamp_of(doc.ifc, doc.ifc.by_guid(transfer[0]))["transfer"], 1)
        born = [g for g in columns(doc) if doc.get(g).name.startswith("Pilar sobre viga")]
        self.assertEqual(len(born), 1)
        self.assertEqual(au.stamp_of(doc.ifc, doc.ifc.by_guid(born[0]))["born"], "beam")
        self.assertAlmostEqual(float(doc.ifc.column_box(born[0])[3]), 2.8, places=3)
        self.assertEqual(len(doc.ifc.beams_of(columns(doc))), len(beams(doc)))     # (tied, as every beam)
        # the continuity of the structure as it is: on a beam — told, not an error
        found, _count = au.continuity(doc)
        self.assertEqual([(f.code, f.key, f.data["beam"]) for f in found], [("on_beam", born[0], transfer[0])])
        rows = run(doc, "doc.structure.continuity").data
        self.assertEqual((rows["planted"], rows["on_beam"], rows["offset"]), (0, 1, 0))
        self.assertIn("Viga de transição", rows["issues"][0]["text"])
        self.assertTrue(commands.run(doc, "doc.structure.continuity", {"fail_on": "error"}).ok)
        # run again: nothing is doubled
        before, steps = (columns(doc), beams(doc)), doc.undo_mark()
        again = run(doc, "doc.structure.generate")
        self.assertEqual(((columns(doc), beams(doc)), doc.undo_mark()), (before, steps))
        self.assertEqual(again.data["transfers"], 1)
        bim.analytical_model(doc)                                  # (read as it is)
        # the room opened: the column comes down, told as standing free in it — the transfer beam goes
        run(doc, "doc.structure.zone", {"rooms": [room], "kind": "allowed"})
        data = run(doc, "doc.structure.generate").data
        self.assertEqual((data["errors"], data["transfers"]), (0, 0))
        self.assertIn("free_standing", [i["code"] for i in data["issues"]])
        self.assertIn((4.85, 3.0), places(doc, ground))
        self.assertFalse([g for g in beams(doc) if doc.get(g).name.startswith("Viga de transição")])
        self.assertFalse([g for g in columns(doc) if doc.get(g).name.startswith("Pilar sobre viga")])
        self.assertEqual(au.continuity(doc)[0], [])

    def test_a_column_over_a_window_starts_on_the_facades_beam(self):
        """The upper storey's corner over a window of the ground floor: no column in the window and none added —
        the façade's own beam over the window is the transfer beam."""
        doc, outer, _inner = house(10.0, 6.0, inner=False)
        frame = bim.wall_frame(doc, outer[0])
        bim.add_opening(doc, outer[0], catalog.OPENING_BY_KEY["janela_120"], frame, frame.x0 + 4.5, 1.0)   # (4,40 to 5,60 m)
        upper(doc, ((0, 0), (5, 0), (5, 3), (0, 3)))
        data = run(doc, "doc.structure.generate").data
        ground = doc.storeys()[0][0]
        self.assertEqual((data["errors"], data["transfers"]), (0, 1))
        south = [x for x, y in places(doc, ground) if y == 0.0]
        self.assertFalse(any(4.4 - 0.3 < x < 5.6 + 0.3 for x in south), south)
        transfer = [g for g in beams(doc) if doc.get(g).name.startswith("Viga de transição")]
        self.assertEqual(len(transfer), 1)
        start, end, _top, _width, _height = doc.ifc.beam_params(transfer[0])
        self.assertTrue(min(start[0], end[0]) < 4.4 and max(start[0], end[0]) > 5.6)
        self.assertEqual([f.code for f in au.continuity(doc)[0]], ["on_beam"])


class Kept(unittest.TestCase):
    def test_the_architects_own_column_stays_and_is_used(self):
        doc, _outer, _inner = house(8.0, 4.0, inner=False)
        mine = bim.add_column(doc, np.array((4.3, 0.0, 0.0)), catalog.BY_KEY["pilar_30"])
        data = run(doc, "doc.structure.generate").data
        self.assertIn(mine, columns(doc))
        self.assertEqual(data["standing"]["existing"], 1)
        south = [x for x, y in places(doc) if y == 0.0]
        self.assertEqual(south, [0.15, 4.3, 7.85])
        self.assertEqual(len([ab for ab in doc.ifc.beams_of([mine]).values()]), 2)
        self.assertIsNone(au.stamp_of(doc.ifc, doc.ifc.by_guid(mine)))
        run(doc, "doc.structure.clear")
        self.assertEqual(columns(doc), [mine])

    def test_a_column_moved_by_hand_stays_where_it_was_put(self):
        doc, _outer, _inner = house(8.0, 4.0, inner=False)
        run(doc, "doc.structure.generate")
        middle = next(g for g in columns(doc) if tuple(np.round(doc.ifc.column_box(g)[0], 3)) == (4.0, 0.0))
        shift = np.eye(4)
        shift[0, 3] = 0.5
        bim.transform_objects(doc, [middle], shift, "mover")
        data = run(doc, "doc.structure.generate").data
        self.assertEqual(data["standing"]["by_hand"], 1)
        self.assertIn(middle, columns(doc))
        self.assertEqual([x for x, y in places(doc) if y == 0.0], [0.15, 4.5, 7.85])
        self.assertEqual(data["made_columns"], 0)

    def test_a_locked_column_stays_when_the_strategy_changes(self):
        doc, _outer, _inner = house(12.0, 4.0, inner=False)
        run(doc, "doc.structure.generate", {"intent": "robustez", "context": "fiscalizado"})
        four = [x for x, y in places(doc) if y == 0.0]
        self.assertEqual(four, [0.15, 4.0, 8.0, 11.85])
        keep = next(g for g in columns(doc) if tuple(np.round(doc.ifc.column_box(g)[0], 3)) == (4.0, 0.0))
        locked = run(doc, "doc.structure.lock", {"elements": [keep], "locked": True})
        self.assertEqual(locked.changed, [keep])
        data = run(doc, "doc.structure.generate", {"intent": "grandes_vaos"}).data
        self.assertEqual(data["standing"]["locked"], 1)
        self.assertIn(keep, columns(doc))
        south = [x for x, y in places(doc) if y == 0.0]
        self.assertIn(4.0, south)
        self.assertTrue(all(b - a <= 8.0 + 1e-6 for a, b in zip(south, south[1:])))
        cleared = run(doc, "doc.structure.clear").data
        self.assertEqual(cleared["kept_locked"], 1)
        self.assertEqual(columns(doc), [keep])
        run(doc, "doc.structure.lock", {"elements": [keep], "locked": False})
        run(doc, "doc.structure.clear")
        self.assertEqual(columns(doc), [])

    def test_the_architecture_changes_and_the_structure_is_stale(self):
        doc, outer, _inner = house(8.0, 4.0, inner=False)
        self.assertEqual(run(doc, "doc.structure.check").data["state_of_model"], "none")
        run(doc, "doc.structure.generate")
        self.assertEqual(run(doc, "doc.structure.check").data["state_of_model"], "current")
        frame = bim.wall_frame(doc, outer[0])
        bim.add_opening(doc, outer[0], DOOR, frame, frame.x0 + 3.7, -1)        # (a door where the column is)
        found = run(doc, "doc.structure.check").data
        self.assertEqual(found["state_of_model"], "stale")
        self.assertFalse(commands.run(doc, "doc.structure.check", {"fail_on": "stale"}).ok)
        before = set(columns(doc))
        data = run(doc, "doc.structure.generate").data
        self.assertEqual((data["made_columns"], data["errors"]), (1, 0))
        self.assertEqual(len(before - set(columns(doc))), 1)       # (only the one in the door was made again)
        self.assertEqual(run(doc, "doc.structure.check").data["state_of_model"], "current")


class Strategy(unittest.TestCase):
    def test_the_strategy_is_kept_in_the_project(self):
        doc, _outer, _inner = house()
        data = run(doc, "doc.structure.strategy", {"intent": "grandes_vaos", "context": "limitado"}).data
        self.assertEqual((data["intent"], data["context"], data["span"]), ("grandes_vaos", "limitado", 4.0))
        self.assertTrue(data["changed_strategy"])
        self.assertTrue(any("4" in note for note in data["notes"]))
        self.assertGreaterEqual(len(data["needs"]), 6)
        self.assertEqual(columns(doc), [])                         # (nothing generated)
        self.assertFalse(run(doc, "doc.structure.strategy", {"intent": "grandes_vaos"}).data["changed_strategy"])
        path = os.path.join(tempfile.mkdtemp(), "estrategia.ifc")
        doc.save(path)
        again = Document()
        again.open(path)
        self.assertEqual((au.settings(again)["intent"], au.settings(again)["context"]), ("grandes_vaos", "limitado"))

    def test_what_is_wrong_is_refused(self):
        doc, _outer, _inner = house()
        self.assertFalse(commands.run(doc, "doc.structure.strategy", {"column": "viga_20x50"}).ok)
        self.assertFalse(commands.run(doc, "doc.structure.strategy", {"span": 1.0}).ok)
        self.assertFalse(commands.run(doc, "doc.structure.strategy", {"intent": "barato"}).ok)
        self.assertEqual(au.settings(doc)["intent"], "equilibrio")

    def test_another_section(self):
        doc, _outer, _inner = house()
        run(doc, "doc.structure.generate", {"column": "pilar_30", "beam": "viga_20x40"})
        sizes = {tuple(round(2 * v, 3) for v in doc.ifc.column_box(g)[2]) for g in columns(doc)}
        self.assertEqual(sizes, {(0.3, 0.3)})
        self.assertEqual(au.settings(doc)["column"], "pilar_30")

    def test_the_state_is_never_more_than_conceptual(self):
        doc, _outer, _inner = house()
        data = run(doc, "doc.structure.generate").data
        self.assertEqual(data["strategy"]["state"], au.STATES[0])
        for guid in columns(doc) + beams(doc):
            self.assertEqual(au.stamp_of(doc.ifc, doc.ifc.by_guid(guid))["state"], "conceptual")
        history = au.settings(doc)["history"]
        self.assertEqual([(h["columns"], h["beams"], h["state"]) for h in history], [(9, 10, "conceptual")])


class Analyse(unittest.TestCase):
    def test_what_is_read(self):
        doc, outer, _inner = house()
        frame = bim.wall_frame(doc, outer[0])
        bim.add_opening(doc, outer[0], DOOR, frame, frame.x0 + 1.5, -1)
        bim.add_wall(doc, np.array((14.0, 0.0, 0.0)), np.array((14.0, 5.0, 0.0)), WALL)     # (a loose one)
        bim.add_wall(doc, np.array((0.0, 12.0, 0.0)), np.array((3.0, 12.0, 0.0)), WALL, height=0.9)     # (a low one)
        result = run(doc, "doc.structure.analyse")
        self.assertEqual(result.created + result.changed + result.removed, [])
        data = result.data
        ground = data["storeys"][0]
        self.assertEqual((ground["walls"], ground["external"], ground["inner"], ground["loose"], ground["unread"]),
                         (6, 4, 1, 1, 1))
        self.assertEqual(ground["openings"], 1)
        self.assertEqual((ground["lines"], ground["bays"], ground["widest"]), (5, 2, 5.0))
        self.assertEqual(data["strategy"]["state"], "")
        self.assertEqual(columns(doc), [])


class Automations(unittest.TestCase):
    def test_the_group_is_in_the_library(self):
        keys = [k for k in native.keys() if native.get(k).category == "structure"]
        self.assertEqual(keys, ["estrategia_estrutural", "analisar_arquitetura", "zonas_estruturais",
                                "gerar_estrutura", "verificar_estrutura", "continuidade_vertical",
                                "trancar_estrutura", "destrancar_estrutura", "tirar_estrutura"])
        self.assertIn("structure", flows.CATEGORIES)
        for key in keys:
            self.assertEqual(automation.validate(native.get(key)), [], key)
            for step in native.get(key).steps:
                self.assertIsNotNone(commands.get(step.command), step.command)     # (no button without a command)

    def test_generate_as_an_automation(self):
        doc, _outer, _inner = house()
        ran = automation.run(doc, native.get("gerar_estrutura"), {"intent": "robustez", "context": "fiscalizado"})
        self.assertEqual(ran.state, "done", ran.error if hasattr(ran, "error") else "")
        self.assertEqual(au.settings(doc)["intent"], "robustez")
        self.assertTrue(all(b <= 4.0 + 0.01 for b in self.spans(doc)))
        trial = automation.run(doc, native.get("gerar_estrutura"), {"intent": "grandes_vaos"}, trial=True)
        self.assertEqual(trial.state, "trial")
        self.assertEqual(au.settings(doc)["intent"], "robustez")   # (a trial keeps nothing)
        ran = automation.run(doc, native.get("tirar_estrutura"), {})
        self.assertEqual(ran.state, "done")
        self.assertEqual(columns(doc), [])

    @staticmethod
    def spans(doc):
        out = []
        for a, b in doc.ifc.beams_of(columns(doc)).values():
            out.append(float(np.linalg.norm(doc.ifc.column_box(a)[0] - doc.ifc.column_box(b)[0])))
        return out


class Texts(unittest.TestCase):
    def test_every_text_asked_for_is_there(self):
        from arqbim import i18n
        from arqbim.core.autostructure import strategy as st
        from arqbim.model import autostructure_commands as ac
        for state in au.STATES + ("none",):
            self.assertTrue(i18n.has("struct.state." + state), state)
        for code in ("planted_clear", "planted_opening", "planted_zone", "free_standing", "outside", "bay_over",
                     "span_over", "in_opening", "wider_than_wall", "close", "no_contour"):
            self.assertTrue(i18n.has("struct.issue." + code), code)
        notes = {n for i in st.INTENTS.values() for n in i.notes} | {"phase", "capped_by_context", "over_context",
                                                                      "span_by_hand"}
        for code in notes:
            self.assertTrue(i18n.has("struct.note." + code), code)
        for code in set(ac.ALWAYS) | {n for c in st.CONTEXTS.values() for n in c.needs}:
            self.assertTrue(i18n.has("struct.need." + code), code)
        json.dumps(au.settings(Document()))


if __name__ == "__main__":
    unittest.main()
