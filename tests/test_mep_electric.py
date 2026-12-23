"""0.725 — AutoMEP's electricity and lighting of a whole building: the rules by themselves (arqbim/core/mep/electrical.py)
and on a project (arqbim/model/mep_electric.py, mep_electric_commands.py) — outlets where the furniture asks for them and
never in a shower's zone or behind an open door, a board to each dwelling, circuits by use and power, nothing doubled when
run again, what the architect locked, moved, drew or deleted respected, and what cannot be checked told."""

import math
import os
import sys
import tempfile
import unittest

import numpy as np
from shapely.geometry import Point, box

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim import i18n  # noqa: E402
from arqbim.core.automation import native  # noqa: E402
from arqbim.core.furnish.room import Room as Seen  # noqa: E402
from arqbim.core.furnish.room import rectangle  # noqa: E402
from arqbim.core.mep import electrical as el  # noqa: E402
from arqbim.core.mep import texts  # noqa: E402
from arqbim.i18n import t  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import automation, bim, commands  # noqa: E402
from arqbim.model import mep_electric as me  # noqa: E402
from arqbim.model.document import Document  # noqa: E402

DOOR, WINDOW = catalog.OPENING_BY_KEY["porta_80"], catalog.OPENING_BY_KEY["janela_120"]
TYPES = {"lighting": (8, 2300.0), "outlets": (8, 3680.0), "kitchen": (4, 4600.0), "appliance": (1, 1e9), "hvac": (2, 3680.0)}
POWERS = {"light": 100.0, "outlet": 300.0, "outlet_double": 400.0, "outlet_counter": 1000.0}


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def room(key, use, ring, doors=(), windows=(), things=(), unit="F", storey=0, **more):
    seen = Seen(key, ring)
    return el.Room(key, key, use, storey, seen.polygon, seen.sides(), list(doors), list(windows), list(things), unit=unit, **more)


def thing(key, category, name, x, y, angle, w, d, h, base=0.0):
    ring = list(rectangle(x, y, angle, -w / 2, -d / 2, w / 2, d / 2).exterior.coords)[:-1]
    return el.Thing(key, ring, base, h, category, name, (x, y), angle, (w, d))


def bedroom(**more):
    return room("quarto", "quarto", rect(0, 0, 4, 3.5), [el.Door((0.1, 0), (0.9, 0), (0.9, 0), "in", 2.0, "hall")],
                [el.Window((4, 1), (4, 2.4))],
                [thing("cama", "bed", "cama_casal", 2, 2.45, 0, 1.7, 2.1, 0.95),
                 thing("m1", "bedside", "mesa_cabeceira", 0.9, 3.3, 0, 0.45, 0.4, 0.5),
                 thing("m2", "bedside", "mesa_cabeceira", 3.1, 3.3, 0, 0.45, 0.4, 0.5)], **more)


def hall():
    return room("hall", "circulacao", rect(0, -1.6, 8, -0.15),
                [el.Door((0.9, -0.15), (0.1, -0.15), (0.9, -0.15), "out", 2.0, "quarto"),
                 el.Door((8, -1.2), (8, -0.4), (8, -1.2), "in", 2.0, None, True)])


def bathroom():
    return room("wc", "sanitario", rect(4.2, 0, 6.2, 2), [el.Door((4.4, 0), (5.1, 0), (4.4, 0), "in", 2.0, "hall")], [],
                [thing("duche", "bathing", "base_duche", 5.8, 1.6, 0, 0.8, 0.8, 0.05),
                 thing("lavatorio", "basin", "lavatorio", 4.6, 1.775, 0, 0.6, 0.45, 0.85)])


def kitchen(things=True, **more):
    bench = [thing("b1", "kitchen", "armario_base", 1.0, 2.7, 0, 2.0, 0.6, 0.9),
             thing("s", "kitchen", "lava_loica", 2.4, 2.7, 0, 0.8, 0.6, 0.9),
             thing("b2", "kitchen", "armario_base", 3.8, 2.7, 0, 2.0, 0.6, 0.9)]
    return room("coz", "cozinha", rect(0, 0, 6, 3), [el.Door((5, 0), (5.8, 0), (5.8, 0), "in", 2.0, "hall")],
                things=bench if things else (), **more)


def lay(rooms, what="all", **more):
    return el.layout(rooms, what, types=TYPES, powers=POWERS, **more)


def of(plan, kind, where=None):
    return [p for p in plan.points if p.kind == kind and (where is None or p.room == where)]


def codes(plan):
    return [code for code, _data in plan.notes]


class Rules(unittest.TestCase):

    def test_an_outlet_at_each_side_of_the_bed(self):
        beds = [p for p in lay([bedroom()]).points if p.why == "bed"]
        self.assertEqual(len(beds), 2)
        self.assertTrue(all(abs(p.at[1] - 3.5) < 1e-6 and p.height == el.HEIGHTS["bedside"] for p in beds))
        self.assertTrue(min(p.at[0] for p in beds) < 1.15 and max(p.at[0] for p in beds) > 2.85)

    def test_the_switch_at_the_handle_s_side_and_never_behind_the_leaf(self):
        switch, = of(lay([bedroom()]), "switch")
        self.assertLess(math.dist(switch.at, (0.0, 0.0)), 1.0)          # (the hinge is at 0.9: it goes by 0.1's side)
        self.assertEqual(switch.height, el.HEIGHTS["switch"])
        for leaf in el._leaves(bedroom(), bedroom().doors[0]):
            self.assertGreater(leaf.distance(Point(*switch.at)), 0.0)

    def test_nothing_in_the_shower_s_zone(self):
        plan = lay([bathroom()])
        shower = box(5.4, 1.2, 6.2, 2.0)
        near = [p for p in plan.points if p.inward is not None and shower.distance(Point(*p.at)) < el.WET - 1e-6]
        self.assertEqual(near, [])
        basin, = [p for p in plan.points if p.why == "basin"]
        self.assertEqual(basin.height, el.HEIGHTS["basin"])

    def test_a_basin_beside_the_shower_has_its_outlet_told_instead(self):
        tight = room("wc", "sanitario", rect(0, 0, 1.5, 1.5), [el.Door((0.1, 0), (0.8, 0), (0.1, 0), "out", 2.0, None)], [],
                     [thing("d", "bathing", "base_duche", 1.05, 1.05, 0, 0.9, 0.9, 0.05),
                      thing("l", "basin", "lavatorio", 0.3, 1.3, 0, 0.5, 0.4, 0.85)])
        plan = lay([tight])
        self.assertEqual([p for p in plan.points if p.kind.startswith("outlet")], [])
        self.assertIn("wet_basin", codes(plan))

    def test_the_worktop_s_off_the_sink(self):
        counters = of(lay([kitchen()]), "outlet_counter")
        self.assertGreaterEqual(len(counters), 2)
        for p in counters:                                                # (over the bench, on any wall of it)
            self.assertTrue(p.at[1] > 2.4 and p.height == el.HEIGHTS["counter"])
            self.assertGreaterEqual(abs(p.at[0] - 2.4), 0.4 + el.SINK - 1e-6)
        self.assertIn("no_bench", codes(lay([kitchen(things=False)])))

    def test_no_wall_farther_than_said_from_an_outlet(self):
        big = room("sala", "estar", rect(0, 0, 9, 6), [el.Door((0.2, 0), (1.0, 0), (0.2, 0), "in", 2.0, None)])
        few, usual, many = (len(of(lay([big], density=d), "outlet")) for d in ("minimum", "usual", "generous"))
        self.assertEqual(few, 1)
        self.assertLess(few, usual)
        self.assertLess(usual, many)
        self.assertIn("no_furniture", codes(lay([big])))

    def test_no_outlet_where_there_is_no_wall(self):
        open_ = bedroom(walls=box(-0.1, 3.4, 4.1, 3.6))                  # (only the wall behind the bed is there)
        self.assertTrue(all(abs(p.at[1] - 3.5) < 1e-6 for p in lay([open_]).points if p.inward is not None))

    def test_no_points_outside_nor_in_a_shaft(self):
        plan = lay([room("v", "exterior", rect(0, 0, 5, 5)), room("c", "arrumos", rect(6, 0, 6.8, 1.0))])
        self.assertEqual(plan.points, [])

    def test_two_commands_when_the_doors_are_far(self):
        plan = lay([hall(), bedroom()])
        self.assertEqual(len(of(plan, "switch_two_way", "hall")), 2)
        both = next(g for g in plan.groups if len(g[0]) == 2)            # (each for the same lights)
        self.assertEqual(sorted(both[1]), [k for k, p in enumerate(plan.points) if p.kind == "light" and p.room == "hall"])

    def test_the_lights_even_and_off_a_beam(self):
        office = room("gab", "escritorio", rect(0, 0, 6, 6))
        spots = el.lights(office)
        self.assertEqual(len(spots), 4)
        self.assertEqual(sorted({round(x, 3) for x, _y in spots}), [1.5, 4.5])
        office.overhead = [box(1.3, 0, 1.7, 6)]
        for x, _y in el.lights(office):
            self.assertFalse(1.3 < x + 0.32 and x - 0.32 < 1.7)

    def test_as_many_lights_as_the_lumens_ask(self):
        office = room("gab", "escritorio", rect(0, 0, 6, 6))
        self.assertEqual(el.needed(office, 0.0), 0)                       # (not said: no lux is made up)
        n = el.needed(office, 3000.0)
        self.assertEqual(n, math.ceil(el.LUX["escritorio"] * 36 / (3000 * el.REACHES * el.KEPT)))
        spots = el.lights(office, 3000.0)
        self.assertGreaterEqual(len(spots), n)
        self.assertGreaterEqual(el.lux(3000.0 * len(spots), 36.0), el.LUX["escritorio"])

    def test_an_l_shaped_room_s_lights_are_all_inside(self):
        ell = room("s", "estar", [(0, 0), (8, 0), (8, 3), (3, 3), (3, 8), (0, 8)])
        spots = el.lights(ell)
        self.assertGreater(len(spots), 2)
        self.assertTrue(all(ell.polygon.contains(Point(*p)) for p in spots))

    def test_the_expected_length(self):
        up = 2.75
        got = el.expected_length((0, 0, 1.5), [((3, 4, 0.3), up), ((3, 9, 0.3), up)], (1.0, 0.0))
        self.assertAlmostEqual(got, (1.25 + 7 + 2.45) + (2.45 + 5 + 2.45))
        self.assertAlmostEqual(el.expected_length((0, 0, 0), [((3, 4, 0), 0.0)], (0.6, 0.8)), 5.0)      # (along the building)
        self.assertEqual(el.expected_length((0, 0, 0), [], (1.0, 0.0)), 0.0)

    def test_no_circuit_takes_more_than_it_may(self):
        rooms = [bedroom(), hall(), bathroom()]
        rooms.append(room("sala", "estar", rect(0, -12, 9, -2), [el.Door((1, -2), (1.8, -2), (1, -2), "in", 2.0, "hall")]))
        plan = lay(rooms, density="generous")
        seen = []
        for c in plan.circuits:
            most, limit = TYPES[c.kind]
            kinds = [plan.points[k].kind for k in c.points]
            self.assertLessEqual(len(kinds), most)
            self.assertLessEqual(sum(POWERS.get(k, 0.0) for k in kinds), limit)
            seen += c.points
        self.assertEqual(sorted(seen), [k for k, p in enumerate(plan.points) if p.kind not in ("board", "data_outlet")])

    def test_a_kitchen_s_outlets_shared_evenly(self):
        cook = kitchen()
        cook.loads = [el.Load("fridge", "fridge", (5.7, 2.7), 300.0), el.Load("hob", "hob", (4, 2.7), 7000.0),
                      el.Load("boiler", "water_heater", (0.2, 0.2), 1200.0, True)]
        plan = lay([cook])
        own = [c for c in plan.circuits if c.kind == "appliance"]
        self.assertEqual(sorted(c.points[0] for c in own), ["boiler", "hob"])       # (by its power; because it heats water)
        rest = [len(c.points) for c in plan.circuits if c.kind == "kitchen"]
        self.assertLessEqual(max(rest) - min(rest), 1)
        self.assertFalse([c for c in plan.circuits if c.kind == "outlets"])

    def test_one_board_to_each_unit_by_its_way_in(self):
        a, b = hall(), bedroom(unit="G")
        plan = lay([a, b])
        self.assertEqual(sorted(plan.boards), ["F"])                      # (a bedroom is no place for one)
        self.assertEqual(plan.notes[-1], ("no_board_place", {"unit": "G"}))
        board = plan.points[plan.boards["F"][0][0]]
        self.assertEqual((board.room, board.height), ("hall", el.HEIGHTS["board"]))
        self.assertGreater(board.at[0], 6.0)                              # (the door from outside is at x = 8)

    def test_what_is_there_stays_and_counts(self):
        there = [el.There("L", "light", (2, 1.7), 2.5), el.There("S", "switch", (0.0, 0.3), 1.1, inward=(1, 0))]
        plan = lay([bedroom(there=there)])
        self.assertEqual((of(plan, "light"), of(plan, "switch")), ([], []))
        self.assertEqual(plan.groups, [(["S"], ["L"])])
        self.assertTrue(any({"S", "L"} <= set(c.points) for c in plan.circuits))
        there[0].circuit = there[1].circuit = True
        self.assertFalse(any({"S", "L"} & set(map(str, c.points)) for c in lay([bedroom(there=there)]).circuits))

    def test_one_of_the_program_s_that_stays_moves_no_other(self):
        rooms = lambda: [room("sala", "estar", rect(0, 0, 9, 7), [el.Door((0.1, 0), (0.9, 0), (0.9, 0), "in", 2.0, "hall"),    # noqa: E731
                                                                 el.Door((9, 5.0), (9, 5.8), (9, 5.0), "in", 2.0, "hall")]), hall(), kitchen(), bathroom(), bedroom()]
        for density in ("usual", "generous"):
            first = lay(rooms(), density=density)
            self.assertGreater(len(first.points), 25)
            self.assertEqual(len([p for p in first.points if p.kind == "switch_two_way" and p.room == "sala"]), 2)
            for p in first.points:
                if p.kind == "board":
                    continue
                here = rooms()
                next(r for r in here if r.id == p.room).there.append(el.There("x", p.kind, p.at, p.height or 2.5, inward=p.inward, ours=True))
                self.assertEqual(sorted((q.kind, q.at) for q in lay(here, density=density).points), sorted((q.kind, q.at) for q in first.points if q is not p))

    def test_one_taken_away_moves_no_other(self):
        lounge = lambda: room("sala", "estar", rect(0, 0, 9, 7), [el.Door((0.1, 0), (0.9, 0), (0.9, 0), "in", 2.0, "hall")])       # noqa: E731
        tried = 0
        for make in (lounge, hall, kitchen, bathroom, bedroom):
            first = lay([make()], density="generous")
            for p in first.points:
                if p.kind.startswith("outlet") or p.kind == "light" and len(of(first, "light")) > 1:
                    got = lay([make()], density="generous", dropped=[(p.kind, p.storey, p.at)])
                    self.assertEqual(sorted((q.kind, q.at) for q in got.points), sorted((q.kind, q.at) for q in first.points if q is not p), (p.kind, p.why, p.at))
                    tried += p.why == "wall"
        self.assertGreater(tried, 6)

    def test_one_put_higher_is_still_that_one(self):
        first = lay([bedroom()])
        for p in of(first, "outlet"):
            if p.why == "wall":
                there = [el.There("x", p.kind, p.at, p.height + 0.2, inward=p.inward, ours=True)]
                self.assertEqual(sorted(q.at for q in of(lay([bedroom(there=there)]), "outlet")), sorted(q.at for q in of(first, "outlet") if q is not p))

    def test_one_moved_takes_the_place_of_one(self):
        first = lay([bedroom()])
        lamp = room("s", "estar", rect(0, 0, 9, 7), [el.Door((0.1, 0), (0.9, 0), (0.9, 0), "in", 2.0, "hall")])
        lights = [p.at for p in of(lay([lamp]), "light")]
        lamp.there = [el.There("L", "light", (lights[0][0] + 0.7, lights[0][1] + 0.3), 2.5, ours=True)]
        self.assertEqual(sorted(p.at for p in of(lay([lamp]), "light")), sorted(lights[1:]))
        lamp.there[0].ours = False                                         # (the architect's own: the room is lit as he wants it)
        self.assertEqual(of(lay([lamp]), "light"), [])
        switch = of(first, "switch")[0]
        there = [el.There("S", "switch", (switch.at[0] + 0.5, switch.at[1]), 1.1, inward=switch.inward, ours=True)]
        self.assertEqual(of(lay([bedroom(there=there)]), "switch"), [])

    def test_what_was_taken_away_is_not_made_again(self):
        first = lay([bedroom()])
        gone = next(p for p in first.points if p.why == "bed")
        plan = lay([bedroom()], dropped=[("outlet", 0, gone.at)])
        self.assertEqual(plan.left_out, 1)
        self.assertEqual(len([p for p in plan.points if p.why == "bed"]), 1)
        self.assertEqual(len(plan.points), len(first.points) - 1)         # (nor one beside it in its place)

    def test_only_what_was_asked(self):
        only = lay([bedroom()], "lights")
        self.assertEqual({p.kind for p in only.points}, {"light", "switch"})
        self.assertFalse([p for p in lay([bedroom()], "outlets").points if p.kind == "light" or p.kind.startswith("switch")])

    def test_the_same_every_time(self):
        rooms = lambda: [kitchen(), bedroom(), hall(), bathroom()]        # noqa: E731
        self.assertEqual(lay(rooms()), lay(rooms()))

    def test_faults_of_what_is_there(self):
        wc = bathroom()
        wc.there = [el.There("wet", "outlet", (6.2, 1.0), 0.3, inward=(-1, 0)),
                    el.There("ok", "outlet", (4.2, 0.6), 0.3, inward=(1, 0))]
        self.assertEqual([(code, point) for code, point, _over in el.faults(wc)], [("wet", "wet")])
        bed = bedroom()
        bed.there = [el.There("leaf", "switch", (1.1, 0.0), 1.1, inward=(0, 1)),
                     el.There("hid", "outlet", (2.0, 3.5), 0.3, inward=(0, -1))]
        self.assertEqual({(code, point) for code, point, _over in el.faults(bed)}, {("leaf", "leaf"), ("hidden", "hid")})


# ---------------------------------------------------------------- on a project

def flats(n=1, m=2, degrees=0.0, common=True):
    """`n` storeys of `m` flats each on a corridor: bedroom, bathroom and kitchen on a living room, with doors."""
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    at = lambda x, y, z=0.0: np.array((x * c - y * s, x * s + y * c, z))      # noqa: E731
    wall, doc, wide = catalog.BY_KEY["parede_alv_15"], Document(), 9.0 * m
    for k in range(1, n):
        bim.add_storey(doc, "Piso %d" % k, 3.0 * k)

    def door(host, along, spec=DOOR):
        bim.add_opening(doc, host, spec, bim.wall_frame(doc, host), along, 1)
    for g, _name, z in sorted(doc.storeys(), key=lambda q: q[2])[:n]:
        doc.active_storey = g
        outer = bim.add_wall_loop(doc, [at(0, 0, z), at(wide, 0, z), at(wide, 9, z), at(0, 9, z)], wall)
        way, mid = bim.add_wall(doc, at(0, 7, z), at(wide, 7, z), wall), bim.add_wall(doc, at(0, 4, z), at(wide, 4, z), wall)
        for i in range(m):
            x = 9.0 * i
            if i:
                bim.add_wall(doc, at(x, 0, z), at(x, 7, z), wall)
            for dx in (3.5, 6.2):
                bim.add_wall(doc, at(x + dx, 0, z), at(x + dx, 4, z), wall)
            for along, host in ((x + 4.0, way), (x + 2.4, mid), (x + 4.4, mid), (x + 7.0, mid)):
                door(host, along)
            door(outer[0], x + 1.0, WINDOW)
        door(outer[3], 0.4)
        names = [((9.0 * i + dx, y), name) for i in range(m) for dx, y, name in
                 ((1.7, 2, "Quarto"), (4.8, 2, "WC"), (7.6, 2, "Cozinha"), (4.5, 5.5, "Sala"))]
        for (x, y), name in names + [((1.0, 8.0), "Circulação comum" if common else "Corredor")]:
            p = at(x, y)
            bim.add_room(doc, (float(p[0]), float(p[1])), name)
    return doc


_SAVED = {}


def ready(**how):
    """A copy of `flats(…)`, built once."""
    key = tuple(sorted(how.items()))
    if key not in _SAVED:
        path = os.path.join(tempfile.mkdtemp(), "f.ifc")
        flats(**how).save(path)
        _SAVED[key] = path
    doc = Document()
    doc.open(_SAVED[key])
    return doc


def run(doc, name, preview=False, **params):
    got = commands.run(doc, "doc.mep.electric." + name, params, preview=preview)
    if not got.ok:
        raise AssertionError(got.message)
    return got.data


def points_of(doc, kind=None):
    return [o.id for o, _e, k in me._elements(doc) if kind is None or k == kind]


def place(doc, guid):
    return me._where(doc, doc.get(guid), doc.ifc.by_guid(guid))[:3]


def words(data):
    return data["words"] + "\n" + "\n".join(data["lines"])


class OnProject(unittest.TestCase):

    def test_each_flat_its_board_and_nothing_twice(self):
        doc = ready()
        before = set(doc.objects)
        would = run(doc, "generate", preview=True)
        self.assertEqual(set(doc.objects), before)                        # (a preview makes nothing)
        data = run(doc, "generate")
        self.assertEqual(would["count"], data["count"])
        self.assertEqual(len(points_of(doc, "board")), 3)                 # (two flats, the common parts)
        self.assertEqual(sorted(doc.get(g).name for g in points_of(doc, "board")),
                         ["Quadro (Fogo A)", "Quadro (Fogo B)", "Quadro (Partes comuns)"])
        self.assertEqual(len(data["circuits_made"]), len(doc.ifc.circuits()))
        now = set(doc.objects)
        again = run(doc, "generate")
        self.assertEqual((set(doc.objects), again["settled"], again["words"]), (now, False, t("mep.data.el_same")))
        doc.undo()
        self.assertEqual((set(doc.objects), doc.ifc.circuits()), (before, []))      # (one step)

    def test_made_again_with_other_options_only_what_changes_is_made(self):
        doc = ready()
        run(doc, "generate")
        first = set(points_of(doc))
        data = run(doc, "generate", density="generous")
        second = set(points_of(doc))
        self.assertGreater(len(second), len(first))
        self.assertGreater(len(first & second), len(first) // 2)          # (0.728: those that are the same stay)
        self.assertEqual(data["kept"], len(first & second))
        fresh = ready()
        run(fresh, "generate", density="generous")
        spots = lambda d: sorted((me.kind_of(d.ifc, d.ifc.by_guid(g)),) + tuple(round(v, 2) for v in place(d, g))   # noqa: E731
                                 for g in points_of(d))
        self.assertEqual(spots(doc), spots(fresh))
        self.assertEqual(len(points_of(doc, "board")), 3)

    def test_turned_it_is_the_same(self):
        straight, turned = ready(), ready(degrees=25.0)
        a, b = run(straight, "generate"), run(turned, "generate")
        self.assertEqual(a["count"], b["count"])
        self.assertEqual([c["points"] for c in a["circuits"]], [c["points"] for c in b["circuits"]])
        self.assertEqual(run(turned, "state")["faults"], [])

    def test_the_circuits_are_wired_from_the_board(self):
        doc = ready()
        run(doc, "generate", conduits=True)
        for guid, _name in doc.ifc.circuits():
            report = doc.ifc.circuit_report(guid)
            self.assertTrue(doc.ifc.circuit_conduits(guid))
            self.assertTrue(report["ok"], report)
            self.assertIsNotNone(report["drop"])
        state = run(doc, "state")
        self.assertTrue(all(c["wired"] for b in state["boards"] for c in b["circuits"]))
        doc.undo()
        self.assertEqual(points_of(doc), [])

    def test_with_no_conduit_the_length_is_the_expected_one(self):
        drawn, plain = ready(m=1), ready(m=1)
        run(drawn, "generate", conduits=True)
        run(plain, "generate")
        a, b = ({c["name"]: c for x in run(doc, "state")["boards"] for c in x["circuits"]} for doc in (drawn, plain))
        self.assertEqual(sorted(a), sorted(b))
        for name, there in a.items():
            here = b[name]
            real = sum(float(np.linalg.norm(np.subtract(*drawn.ifc.segment_params(g)[:2])))
                       for g in drawn.ifc.circuit_conduits(there["guid"]))
            self.assertFalse(here["wired"])
            self.assertTrue(real * 0.95 <= here["expected"] <= real * 1.5, (name, real, here["expected"]))
            self.assertGreaterEqual(here["section"], there["section"])    # (never a thinner cable than the one drawn asks)
            self.assertTrue(here["ok"])

    def test_moved_and_locked_stay_and_deleted_does_not_come_back(self):
        doc = ready()
        run(doc, "generate")
        outlets = points_of(doc, "outlet")
        moved, locked, gone = outlets[0], outlets[1], outlets[2]
        n = len(points_of(doc))
        _lift(doc, moved, 0.2)
        run(doc, "lock", elements=[locked], locked=True)
        bim.delete(doc, [gone])
        kept = place(doc, moved)
        data = run(doc, "generate", density="usual")
        self.assertIsNotNone(doc.get(moved))
        self.assertIsNotNone(doc.get(locked))
        self.assertLess(math.dist(place(doc, moved), kept), 1e-6)
        self.assertEqual((data["kept_locked"], data["deleted_before"]), (1, 1))
        self.assertGreaterEqual(data["kept_by_hand"], 1)
        self.assertEqual(len(points_of(doc)), n - 1)
        for g in (moved, locked):                                         # (they are fed all the same)
            self.assertIsNotNone(doc.ifc.circuit_of(g))
        run(doc, "generate")
        self.assertEqual(len(points_of(doc)), n - 1)

    def test_one_locked_the_others_stay_where_they_are(self):
        doc = ready(m=1)
        run(doc, "generate")
        where = lambda: sorted((k, *(round(v, 3) for v in place(doc, g))) for k in ("light", "switch", "switch_two_way", "outlet", "outlet_double")     # noqa: E731
                               for g in points_of(doc, k))
        before = where()
        for g in [points_of(doc, "light")[-1], points_of(doc, "outlet")[0], points_of(doc, "outlet")[-1]]:
            run(doc, "lock", elements=[g], locked=True)
            run(doc, "generate")
            self.assertEqual(where(), before)

    def test_a_board_taken_away_is_told(self):
        doc = ready(m=1)
        run(doc, "generate")
        bim.delete(doc, points_of(doc, "board"))
        data = run(doc, "generate")
        self.assertEqual(points_of(doc, "board"), [])
        self.assertIn("board_dropped", [n["code"] for n in data["notes"]])
        self.assertIn(t("mep.el.no_board"), words(run(doc, "state")))

    def test_only_the_lights_leave_the_outlets_alone(self):
        doc = ready()
        run(doc, "generate", what="outlets")
        outlets = {g: place(doc, g) for g in points_of(doc, "outlet")}
        self.assertEqual(points_of(doc, "light"), [])
        run(doc, "generate", what="lights")
        self.assertEqual({g: place(doc, g) for g in points_of(doc, "outlet")}, outlets)
        self.assertTrue(points_of(doc, "light"))
        self.assertEqual(len(points_of(doc, "board")), 3)                 # (the same boards for both)
        kinds = {doc.ifc.circuit_report(g)["kind"] for g, _n in doc.ifc.circuits()}
        self.assertIn("lighting", kinds)
        self.assertIn("outlets", kinds)

    def test_the_architect_s_own_board_and_points_are_used(self):
        doc = ready(m=1)
        mine = bim.add_point(doc, np.array((4.5, 4.075, 0.0)), "board", 180.0)
        lamp = bim.add_light(doc, (4.5, 5.5), "downlight")
        run(doc, "generate")
        self.assertEqual(points_of(doc, "board"), [mine])
        self.assertTrue(all(doc.ifc.circuit_report(g)["board"] == mine for g, _n in doc.ifc.circuits()))
        self.assertIsNotNone(doc.ifc.circuit_of(lamp))
        run(doc, "clear", everything=True)
        self.assertEqual(sorted(points_of(doc)), sorted([mine, lamp]))    # (never the architect's)

    def test_one_switch_knows_its_lights(self):
        doc = ready(m=1)
        run(doc, "generate")
        lights = set(points_of(doc, "light"))
        told = []
        for g in points_of(doc, "switch") + points_of(doc, "switch_two_way"):
            these = doc.ifc._params(doc.ifc.by_guid(g))[me.COMMANDS].split(",")
            self.assertTrue(set(these) <= lights)
            told += these
        self.assertEqual(set(told), lights)

    def test_the_plan_shows_the_lights_and_their_switches(self):
        from arqbim.ifc.electrical import point_symbol
        from arqbim.model import drawings
        doc = ready(m=1)
        run(doc, "generate")
        kinds = [k for k, _b, _a in drawings.plan(doc, doc.active_storey, "Planta").points]
        self.assertEqual(sum(k.startswith("light_") for k in kinds), len(points_of(doc, "light")))
        self.assertEqual({"light_panel", "light_downlight", "switch"} & set(kinds), {"light_panel", "light_downlight", "switch"})
        for kind, wide in (("light_panel", 0.595), ("light_downlight", 0.5)):       # (a panel its own size; 5 mm at 1:100)
            lines, solids = point_symbol(kind, (1.0, 2.0, 2.6), 0.0, 0.1)
            xy = np.array([p for line in lines for p in line])
            self.assertEqual(solids, [])
            np.testing.assert_allclose((xy.max(axis=0) + xy.min(axis=0)) / 2, (1.0, 2.0), atol=1e-9)
            self.assertAlmostEqual(float(np.ptp(xy[:, 0])), wide, places=6)

    def test_a_room_s_tag_goes_off_the_light_over_it(self):
        from arqbim.core.rooms import tag_spot
        room_ = box(0, 0, 4, 4)
        self.assertEqual(tag_spot(room_, (2, 2), [], 0.05), (2.0, 2.0))
        self.assertEqual(tag_spot(room_, (2, 2), [(3, 2)], 0.05), (2.0, 2.0))            # (beside it: 20 mm away)
        x, y = tag_spot(room_, (2, 2), [(2, 2)], 0.05)
        self.assertEqual((x, round(y, 6)), (2.0, 1.65))
        x, y = tag_spot(box(0, 0, 6, 1), (3, 0.5), [(3, 0.5)], 0.1)                      # (a corridor: to its side)
        self.assertEqual((round(x, 6), y), (4.3, 0.5))
        self.assertEqual(tag_spot(box(0, 0, 2, 1), (1, 0.5), [(1, 0.5)], 0.1), (1.0, 0.5))   # (no place: it stays)

    def test_saved_and_opened_again(self):
        doc = ready(m=1)
        run(doc, "generate", conduits=True)
        path = os.path.join(tempfile.mkdtemp(), "e.ifc")
        doc.save(path)
        other = Document()
        other.open(path)
        self.assertEqual(sorted(points_of(other)), sorted(points_of(doc)))
        self.assertEqual(run(other, "generate", conduits=True)["words"], t("mep.data.el_same"))
        run(other, "clear")
        self.assertEqual((points_of(other), other.ifc.circuits()), ([], []))

    def test_cleared_and_started_over(self):
        doc = ready(m=1)
        run(doc, "generate")
        first = run(doc, "generate", preview=True)["count"]
        bim.delete(doc, points_of(doc, "outlet")[:1])
        locked = points_of(doc, "light")[0]
        run(doc, "lock", elements=[locked], locked=True)
        data = run(doc, "clear")
        self.assertEqual((points_of(doc), data["kept"]), ([locked], 1))
        doc.undo()
        self.assertGreater(len(points_of(doc)), 5)
        run(doc, "clear", everything=True)
        self.assertEqual(points_of(doc), [])
        self.assertEqual(run(doc, "clear")["words"], t("mep.data.el_cleared_none"))
        self.assertEqual(run(doc, "generate")["count"], first)      # (what had been deleted too)

    def test_a_whole_circuit_locked(self):
        doc = ready(m=1)
        run(doc, "generate", conduits=True)
        light = points_of(doc, "light")[0]
        circuit = doc.ifc.circuit_of(light)
        inside = sorted(doc.ifc.circuit_points(circuit))
        run(doc, "lock", elements=[light], locked=True, whole=True)
        data = run(doc, "generate", conduits=True, density="generous")
        self.assertGreaterEqual(data["kept_locked"], 1)
        self.assertEqual(sorted(doc.ifc.circuit_points(circuit)), inside)
        run(doc, "lock", elements=[light], locked=False, whole=True)
        self.assertFalse(me.is_locked(doc.ifc, circuit) or me.is_locked(doc.ifc, light))

    def test_the_state_tells_what_is_wrong_whoever_made_it(self):
        doc = ready(m=1)
        self.assertEqual(run(doc, "state")["words"], t("mep.data.el_state_none"))
        lone = bim.add_point(doc, np.array((0.075, 2.0, 0.0)), "outlet", -90.0)
        before = set(doc.objects)
        data = run(doc, "state")
        self.assertEqual(data["loose"], [lone])
        self.assertTrue(data["dark"])
        self.assertEqual(data["state"], "pending")
        for code in ("short", "ampacity", "protection", "earth"):
            self.assertIn(t("mep.el.pending." + code), words(data))
        self.assertIn(t("mep.el.approval"), data["lines"])
        self.assertEqual(set(doc.objects), before)

    def test_no_lux_unless_the_lumens_are_said(self):
        doc = ready(m=1)
        run(doc, "generate")
        self.assertEqual(run(doc, "state")["lux"], [])
        run(doc, "generate", panel=4000, downlight=1000)
        state = run(doc, "state")
        self.assertEqual(len(state["lux"]), 5)
        self.assertTrue(all(row["lux"] >= row["aim"] for row in state["lux"]))
        self.assertIn(t("mep.el.lux_title"), state["lines"])

    def test_several_kitchens_and_no_common_hall_are_told(self):
        doc = ready(common=False)
        data = run(doc, "generate", preview=True)
        self.assertTrue(any("cozinhas" in line for line in data["lines"]))

    def test_nothing_to_make_it_in(self):
        got = commands.run(Document(), "doc.mep.electric.generate", {})
        self.assertFalse(got.ok)
        self.assertEqual(got.message, t("mep.el.no_rooms"))
        self.assertFalse(commands.run(ready(m=1), "doc.mep.electric.lock", {"elements": []}).ok)


def _lift(doc, guid, up):
    from arqbim.model.document import IfcCommand

    def action(ifc):
        e = ifc.by_guid(guid)
        m = ifc._placement_si(e)
        m[2, 3] += up
        ifc._place(e, m)
    doc.execute(IfcCommand("mover", action, touched=[guid], plan=False))


class Automations(unittest.TestCase):

    def test_the_automation_makes_it_and_says_what_is_missing(self):
        doc = ready(m=1)
        flow = native.get("gerar_eletricidade")
        made = automation.run(doc, flow, {}, automation.context_of(doc))
        self.assertEqual(made.state, "done", getattr(made, "error", ""))
        self.assertTrue(points_of(doc))
        doc.undo()
        self.assertEqual(points_of(doc), [])

    def test_in_english(self):
        i18n.set_language("en")
        try:
            doc = ready(m=1)
            text = words(run(doc, "generate")) + words(run(doc, "state"))
            self.assertIn("conceptual proposal", text)
            for word in ("ponto", "tomada", "circuito", "Falta"):
                self.assertNotIn(word, text)
        finally:
            i18n.set_language("pt")

    def test_every_text_in_both_languages(self):
        for key, value in texts.STRINGS.items():
            self.assertEqual(len(value), 2, key)
            self.assertTrue(all(value), key)
            fields = [sorted(part.split("}")[0].split(":")[0] for part in v.split("{")[1:]) for v in value]
            self.assertEqual(fields[0], fields[1], key)


if __name__ == "__main__":
    unittest.main()
