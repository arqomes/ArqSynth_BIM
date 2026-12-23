"""0.722 — AutoMEP's core (arqbim/core/mep), with no document: the networks as one graph and what is wrong with them, what
the rooms' equipment asks, the place's data that nobody has said, what each clash asks for."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from arqbim.core.mep import context as cx  # noqa: E402
from arqbim.core.mep import crossings as cr  # noqa: E402
from arqbim.core.mep import graph as gr  # noqa: E402
from arqbim.core.mep import needs as nd  # noqa: E402
from arqbim.core.mep.texts import STRINGS  # noqa: E402

JOINS = {"sewage": ("sewage", "waste"), "waste": ("waste", "sewage"), "rain": ("rain",), "cold": ("cold",),
         "hot": ("hot",), "gas": ("gas",)}


class Net:
    """A network drawn by hand: pipes between points, joined where they are said to be."""

    def __init__(self):
        self.nodes = {}

    def pipe(self, name, a, b, system="cold", radius=0.0125):
        self.nodes[name] = gr.Node(name, "segment", "pipe", system,
                                   [gr.Port(tuple(map(float, a)), system), gr.Port(tuple(map(float, b)), system)], radius)
        return self

    def tee(self, name, at, system="cold"):
        self.nodes[name] = gr.Node(name, "fitting", "pipe", system,
                                   [gr.Port(tuple(map(float, at)), system) for _ in range(3)])
        return self

    def fixture(self, name, *ports):
        self.nodes[name] = gr.Node(name, "equipment", "pipe", None,
                                   [gr.Port(tuple(map(float, at)), system, flow) for at, system, flow in ports])
        return self

    def join(self, a, i, b, j):
        self.nodes[a].ports[i].to, self.nodes[b].ports[j].to = (b, j), (a, i)
        return self

    def check(self):
        return gr.check(self.nodes, joins=JOINS)

    def codes(self):
        return [f.code for f in self.check()[1]]


class Graph(unittest.TestCase):

    def test_a_sound_water_network_says_nothing(self):
        net = Net().pipe("p", (0, 0, 0), (3, 0, 0)).fixture("basin", ((3, 0, 0), "cold", "in")).join("p", 1, "basin", 0)
        nets, found = net.check()
        self.assertEqual(found, [])
        self.assertEqual((len(nets), nets[0].system, nets[0].length), (1, "cold", 3.0))
        self.assertEqual(nets[0].equipment, [("basin", 0, "p")])

    def test_equipment_parts_two_networks(self):
        """The cold water into a heater and the hot out of it are two networks: cold and hot are not «joined»."""
        net = Net().pipe("c", (0, 0, 0), (1, 0, 0)).pipe("h", (1, 0, 1), (4, 0, 1), "hot")
        net.fixture("heater", ((1, 0, 0), "cold", "in"), ((1, 0, 1), "hot", "out"))
        net.fixture("basin", ((4, 0, 1), "hot", "in"))
        net.join("c", 1, "heater", 0).join("h", 0, "heater", 1).join("h", 1, "basin", 0)
        nets, found = net.check()
        self.assertEqual(sorted(n.system for n in nets), ["cold", "hot"])
        self.assertEqual(found, [])

    def test_what_must_not_be_joined(self):
        for one, other, code in (("cold", "waste", "mixed_potable"), ("hot", "rain", "mixed_potable"),
                                 ("cold", "hot", "mixed_cold_hot"), ("cold", "gas", "mixed"), ("rain", "waste", "mixed"),
                                 ("cold", "reuse", "mixed_potable"), ("hot", "reuse", "mixed_potable"), ("gas", "reuse", "mixed")):
            net = Net().pipe("a", (0, 0, 1), (1, 0, 1), one).pipe("b", (1, 0, 1), (2, 0, 0.9), other).join("a", 1, "b", 0)
            found = net.check()[1]
            self.assertEqual([f.code for f in found if f.level == gr.ERROR and f.code.startswith("mixed")], [code],
                             (one, other))

    def test_sewage_and_waste_may_run_together(self):
        net = Net().pipe("a", (0, 0, 1), (1, 0, 0.98), "waste").pipe("b", (1, 0, 0.98), (2, 0, 0.96), "sewage")
        self.assertNotIn("mixed", net.join("a", 1, "b", 0).codes())

    def test_a_fixture_on_the_wrong_network(self):
        net = Net().pipe("p", (0, 0, 0), (3, 0, 0), "hot").fixture("wc", ((3, 0, 0), "cold", "in")).join("p", 1, "wc", 0)
        found = [f for f in net.check()[1] if f.code == "wrong_port"]
        self.assertEqual([(f.data["asked"], f.data["system"]) for f in found], [("cold", "hot")])

    def test_a_drain_that_rises(self):
        """Followed from its discharge (its lowest free end), whichever way each pipe was drawn."""
        for flip in (False, True):
            ends = ((2, 0, 0.90), (4, 0, 1.00))
            net = Net().pipe("out", (2, 0, 0.90), (0, 0, 0.50), "waste").pipe("up", *(ends[::-1] if flip else ends),
                                                                             system="waste")
            net.fixture("sink", ((4, 0, 1.0), "waste", "out"))
            net.join("out", 0, "up", 1 if flip else 0).join("up", 0 if flip else 1, "sink", 0)
            self.assertEqual(net.codes(), [])
        # the pipe by the sink lower than the one it runs into: the water would have to climb
        net = Net().pipe("out", (2, 0, 0.90), (0, 0, 0.50), "waste").pipe("up", (2, 0, 0.90), (4, 0, 0.80), "waste")
        net.fixture("sink", ((4, 0, 0.8), "waste", "out")).join("out", 0, "up", 0).join("up", 1, "sink", 0)
        rising = [f for f in net.check()[1] if f.code == "rising"]
        self.assertEqual([f.elements for f in rising], [("up",)])
        self.assertAlmostEqual(rising[0].data["rise"], 0.10)
        self.assertEqual(rising[0].level, gr.ERROR)

    def test_what_moved_away_from_its_pipe(self):
        """(0.728) One finding for each fixture, one for each joint between two pipes, and how far."""
        net = Net().pipe("a", (0, 0, 0), (1, 0, 0)).pipe("b", (1, 0, 0), (3, 0, 0)).fixture("basin", ((3.2, 0, 0), "cold", "in"))
        net.join("a", 1, "b", 0).join("b", 1, "basin", 0)
        found = net.check()[1]
        self.assertEqual([(f.code, f.level, f.elements, f.data["equipment"]) for f in found],
                         [("apart", gr.ERROR, ("basin", "b"), "basin")])
        self.assertAlmostEqual(found[0].data["gap"], 0.2)
        net.nodes["basin"].ports[0].at = (3.0, 0.0, 0.0)
        net.nodes["b"].ports[0].at = (1.05, 0.0, 0.0)
        found = net.check()[1]
        self.assertEqual([(f.code, sorted(f.elements), f.data.get("equipment")) for f in found], [("apart", ["a", "b"], None)])
        net.nodes["b"].ports[0].at = (1.005, 0.0, 0.0)  # (half a centimetre: still joined)
        self.assertEqual(net.codes(), [])

    def test_a_drain_with_no_slope(self):
        net = Net().pipe("p", (0, 0, 0.5), (3, 0, 0.5), "waste").fixture("sink", ((3, 0, 0.5), "waste", "out"))
        self.assertEqual(net.join("p", 1, "sink", 0).codes(), ["no_slope"])

    def test_a_stacks_vent_is_not_an_open_end(self):
        net = Net().pipe("low", (0, 0, 0), (0, 0, 1), "sewage").pipe("high", (0, 0, 1), (0, 0, 6), "sewage")
        net.tee("t", (0, 0, 1), "sewage").fixture("wc", ((0, 0, 1), "sewage", "out"))
        net.join("low", 1, "t", 0).join("high", 0, "t", 1).join("t", 2, "wc", 0)
        self.assertEqual(net.codes(), [])
        net.pipe("spur", (0, 0, 3), (2, 0, 3.1), "sewage")                  # (a level branch going nowhere is one)
        net.nodes["high"].ports[1].at = (0.0, 0.0, 3.0)
        self.assertIn("open_ends", net.join("high", 1, "spur", 0).codes())

    def test_rings(self):
        def ring(system):
            net = Net()
            corners = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)]
            for k in range(4):
                net.pipe("p%d" % k, corners[k], corners[(k + 1) % 4], system)
            for k in range(4):
                net.join("p%d" % k, 1, "p%d" % ((k + 1) % 4), 0)
            return {f.code: f.level for f in net.check()[1]}
        self.assertEqual(ring("waste")["ring_drain"], gr.ERROR)
        self.assertEqual(ring("cold")["ring_water"], gr.NOTE)               # (allowed; the program does not work it out)

    def test_a_drain_into_a_tank(self):
        """Equipment that takes the waste in is its discharge: no free end is needed."""
        net = Net().pipe("p", (0, 0, 0.5), (3, 0, 0.6), "waste")
        net.fixture("tank", ((0, 0, 0.5), "waste", "in")).fixture("sink", ((3, 0, 0.6), "waste", "out"))
        self.assertEqual(net.join("p", 0, "tank", 0).join("p", 1, "sink", 0).codes(), [])

    def test_ends_that_touch(self):
        net = Net().pipe("a", (0, 0, 0), (1, 0, 0)).pipe("b", (1.004, 0, 0), (2, 0, 0))
        found = [f for f in net.check()[1] if f.code == "touching"]
        self.assertEqual([set(f.elements) for f in found], [{"a", "b"}])
        apart = Net().pipe("a", (0, 0, 0), (1, 0, 0)).pipe("b", (1.05, 0, 0), (2, 0, 0))
        self.assertNotIn("touching", apart.codes())
        other = Net().pipe("a", (0, 0, 0), (1, 0, 0)).pipe("b", (1.004, 0, 0), (2, 0, 0), "waste")
        self.assertNotIn("touching", other.codes())                         # (not meant to be joined)

    def test_an_end_on_the_middle_of_a_pipe(self):
        net = Net().pipe("main", (0, 0, 0), (4, 0, 0)).pipe("branch", (2, 0.01, 0), (2, 3, 0))
        found = [f for f in net.check()[1] if f.code == "touching"]
        self.assertEqual([set(f.elements) for f in found], [{"main", "branch"}])

    def test_a_pipe_made_twice(self):
        net = Net().pipe("a", (0, 0, 0), (3, 0, 0)).pipe("b", (1, 0, 0), (5, 0, 0))
        found = [f for f in net.check()[1] if f.code == "overlap"]
        self.assertEqual([f.elements for f in found], [("a", "b")])
        self.assertAlmostEqual(found[0].data["length"], 2.0)
        in_line = Net().pipe("a", (0, 0, 0), (3, 0, 0)).pipe("b", (3, 0, 0), (5, 0, 0)).join("a", 1, "b", 0)
        beside = Net().pipe("a", (0, 0, 0), (3, 0, 0)).pipe("b", (0, 0.05, 0), (3, 0.05, 0))
        self.assertNotIn("overlap", in_line.codes() + beside.codes())

    def test_equipment_left_over(self):
        net = Net().fixture("basin", ((0, 0, 0), "cold", "in"), ((0, 0, 1), "waste", "out"))
        found = net.check()[1]
        self.assertEqual([(f.code, f.level, f.data["systems"]) for f in found],
                         [("not_joined", gr.WARNING, ["cold", "waste"])])

    def test_errors_first_and_the_same_every_time(self):
        def make():
            net = Net().pipe("a", (0, 0, 0), (1, 0, 0)).pipe("b", (1, 0, 0), (2, 0, 0), "waste").join("a", 1, "b", 0)
            return net.fixture("wc", ((9, 0, 0), "cold", "in")).pipe("c", (0, 5, 0), (3, 5, 0))
        found = make().check()[1]
        levels = [gr.LEVELS.index(f.level) for f in found]
        self.assertEqual(levels, sorted(levels))
        self.assertEqual([(f.code, f.elements) for f in found], [(f.code, f.elements) for f in make().check()[1]])


class Needs(unittest.TestCase):

    def setUp(self):
        self.rooms = [nd.Room("wc", "WC", "sanitario"), nd.Room("k", "Cozinha", "cozinha", windows=1),
                      nd.Room("q", "Quarto", "quarto", windows=1), nd.Room("v", "Varanda", "exterior", external=True)]

    def test_only_what_is_there_is_asked(self):
        basin = nd.Equipment("b", "Lavatório", "basin", "sanitary", "wc", ports=[("cold", True), ("hot", False)])
        oven = nd.Equipment("o", "Forno", "oven", "appliance", "k", power=3500.0, electric=True, circuit=True)
        rows = nd.rows(self.rooms, [basin, oven])
        by_room = {r.room.id: r for r in rows}
        self.assertEqual(by_room["wc"].systems, {"cold": [1, 1], "hot": [1, 0]})
        self.assertEqual((by_room["k"].appliances, by_room["k"].fed, by_room["k"].power), (1, 1, 3500.0))
        self.assertFalse(by_room["q"].asks)                                 # (a bedroom with nothing in it)
        self.assertEqual(nd.totals(rows), {"cold": [1, 1], "hot": [1, 0], "power": [1, 1]})
        self.assertEqual(nd.asked(rows), ("water", "power"))

    def test_what_is_missing(self):
        found = {(m.code, m.room) for m in nd.missing(self.rooms, [])}
        self.assertEqual(found, {("wc_empty", "wc"), ("no_window", "wc"), ("kitchen_no_sink", "k"), ("no_light", "wc"),
                                 ("no_light", "k"), ("no_light", "q")})     # (the balcony asks for nothing)
        basin = nd.Equipment("b", "Lavatório", "basin", "sanitary", "wc", ports=[("hot", False)])
        self.assertIn("no_heater", {m.code for m in nd.missing(self.rooms, [basin])})
        heater = nd.Equipment("h", "Termoacumulador", "water_heater", "heater", "k", ports=[("hot", False)])
        self.assertNotIn("no_heater", {m.code for m in nd.missing(self.rooms, [basin, heater])})

    def test_a_unit_outside_is_not_lost(self):
        unit = nd.Equipment("u", "Unidade exterior", "", "equipment", None, ports=[("refrigerant_gas", False)])
        loose = nd.Equipment("b", "Lavatório", "basin", "sanitary", None, ports=[("cold", False)])
        found = [m for m in nd.missing(self.rooms, [unit, loose]) if m.code == "in_no_room"]
        self.assertEqual([m.elements for m in found], [("b",)])


class Context(unittest.TestCase):

    def test_nothing_is_taken_for_granted(self):
        found = cx.clean({})
        self.assertEqual(found, cx.DEFAULTS)
        self.assertEqual(cx.missing(found), ["water", "pressure", "sewer", "power", "occupants", "marine"])
        self.assertEqual(cx.missing(found, asked=("power",)), ["power", "marine"])      # (no water: none of its data)
        self.assertEqual(cx.consequences(found), [])

    def test_the_rain_is_only_asked_for_when_it_is_needed(self):
        found = cx.clean({})
        self.assertNotIn("rain", cx.missing(found))                                     # (no gutter: not asked)
        self.assertEqual(cx.missing(found, None, ("rain",))[0], "rain")
        self.assertNotIn("rain", cx.missing(found, None, ("rain",), rain=True))         # (known by its region)
        self.assertNotIn("rain", cx.missing(cx.clean({"rain": 180}), None, ("rain",)))
        self.assertEqual([cx.clean({"rain": v})["rain"] for v in (180, "x", 3, 5000, -1)], [180.0, 0.0, 0.0, 0.0, 0.0])

    def test_what_cannot_be_is_not_kept(self):
        self.assertEqual(cx.clean({"water": "river", "occupants": "many", "marine": "yes"}),
                         dict(cx.DEFAULTS, marine="yes"))
        self.assertEqual(cx.clean({"occupants": -3})["occupants"], 0)

    def test_what_the_place_asks(self):
        self.assertEqual(cx.consequences(cx.clean({"water": "intermittent", "sewer": "own", "marine": "yes"})),
                         ["storage", "own_sewer", "corrosion"])
        self.assertEqual(cx.consequences(cx.clean({"water": "own", "sewer": "public"})), ["own_water"])


class Crossings(unittest.TestCase):

    def test_each_asks_for_its_own(self):
        up, level = [(3.0, 0.0)], [(0.02, 1.0)]
        for args, expected in (((("IfcSlab"), up), ("slab_passage", gr.NOTE)),
                               (("IfcSlab", level), ("in_slab", gr.WARNING)),
                               (("IfcSlab", ()), ("in_slab", gr.WARNING)),
                               (("IfcBeam", up), ("member", gr.ERROR)), (("IfcColumn", level), ("member", gr.ERROR)),
                               (("IfcFooting", up), ("foundation", gr.WARNING)),
                               (("IfcWall", level), ("partition", gr.NOTE)),
                               (("IfcWall", level, True), ("bearing_wall", gr.WARNING)),
                               (("IfcPipeSegment", level, False, True), ("services", gr.ERROR))):
            self.assertEqual(cr.classify(*args), expected, args)
        self.assertEqual(set(cr.CODES), set(cr.LEVEL_OF))


class Texts(unittest.TestCase):

    def test_both_languages_and_the_same_holes(self):
        import re
        for key, (pt, en) in STRINGS.items():
            self.assertTrue(pt and en, key)
            self.assertEqual(set(re.findall(r"{(\w+)}", pt)), set(re.findall(r"{(\w+)}", en)), key)
            self.assertNotIn("{key}", pt, key)                              # (t()'s own argument)
        for key in [k for k in STRINGS if k.startswith("mep.data.")]:      # (said right after the step's name)
            self.assertTrue(all(words.startswith(": ") for words in STRINGS[key]), key)
        for code in gr.CODES:
            self.assertIn("mep.find." + code, STRINGS)
        for code in cr.CODES:
            self.assertIn("mep.clash." + code, STRINGS)
        for field, choices in cx.CHOICES.items():
            for value in choices:
                self.assertIn("mep.{}.{}".format("side" if field.endswith("_side") else field, value), STRINGS)


if __name__ == "__main__":
    unittest.main()
