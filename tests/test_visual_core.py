"""0.713 — AutoVisualSchedule's core (arqbim/core/visual): a piece's real measures in its own frame (turned, in L, with
a cut-out, curved), the signatures that tell equal pieces (turned: the same; mirrored: not; another material: not),
the codes kept from one run to the next, the categories, the values with their origin, the levels and the checks."""

import math
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from arqbim.core.visual import categories as cats  # noqa: E402
from arqbim.core.visual import codes  # noqa: E402
from arqbim.core.visual import fields as fl  # noqa: E402
from arqbim.core.visual import geometry as geo  # noqa: E402
from arqbim.core.visual import signature as sg  # noqa: E402


def prism(ring, z0, z1, holes=()):
    """A closed mesh: the plan `ring` (with rectangular `holes`, each a ring of 4) extruded from z0 to z1 — triangles
    over the plan's triangulation (shapely), its sides."""
    from shapely.geometry import Polygon
    from shapely.ops import triangulate
    poly = Polygon(ring, list(holes))
    verts, tris = [], []

    def add(p):
        verts.append(p)
        return len(verts) - 1
    for tri in triangulate(poly):
        if not poly.contains(tri.representative_point()):
            continue
        pts = list(tri.exterior.coords)[:3]
        a = Polygon(pts).exterior.is_ccw
        if not a:
            pts = pts[::-1]
        top = [add((x, y, z1)) for x, y in pts]
        bottom = [add((x, y, z0)) for x, y in pts[::-1]]
        tris += [top, bottom]
    for r in [ring] + list(holes):
        rr = list(r)
        ccw = Polygon(rr).exterior.is_ccw
        outer = r is ring
        if ccw != outer:
            rr = rr[::-1]
        for k in range(len(rr)):
            p, q = rr[k], rr[(k + 1) % len(rr)]
            a, b, c, d = add((p[0], p[1], z0)), add((q[0], q[1], z0)), add((q[0], q[1], z1)), add((p[0], p[1], z1))
            tris += [[a, b, c], [a, c, d]]
    return np.array(verts, dtype=float), np.array(tris, dtype=np.int64)


def turned(ring, degrees, about=(0.0, 0.0), move=(0.0, 0.0)):
    a = math.radians(degrees)
    c, s = math.cos(a), math.sin(a)
    return [(about[0] + (x - about[0]) * c - (y - about[1]) * s + move[0],
             about[1] + (x - about[0]) * s + (y - about[1]) * c + move[1]) for x, y in ring]


RECT = [(0.0, 0.0), (1.2, 0.0), (1.2, 0.6), (0.0, 0.6)]
L_RING = [(0.0, 0.0), (1.6, 0.0), (1.6, 0.6), (0.6, 0.6), (0.6, 1.4), (0.0, 1.4)]


class Measures(unittest.TestCase):

    def test_a_rectangular_worktop(self):
        v, t = prism(RECT, 0.87, 0.90)
        m = geo.measure(v, t)
        self.assertEqual(m.shape, "rectangular")
        L, D, H = m.sizes
        self.assertAlmostEqual(L, 1.2, places=4)
        self.assertAlmostEqual(D, 0.6, places=4)
        self.assertAlmostEqual(H, 0.03, places=4)
        self.assertAlmostEqual(m.plan_area, 0.72, places=4)
        self.assertAlmostEqual(m.volume, 0.0216, places=5)
        self.assertEqual(m.cutouts, [])

    def test_turned_30_degrees_keeps_its_own_sizes(self):
        """§7: not the box of its projection — a piece turned 30° is still 1,20 × 0,60."""
        v, t = prism(turned(RECT, 30.0, move=(5.0, 2.0)), 0.0, 0.85)
        m = geo.measure(v, t)
        L, D, H = m.sizes
        self.assertAlmostEqual(L, 1.2, places=4)
        self.assertAlmostEqual(D, 0.6, places=4)
        self.assertAlmostEqual(H, 0.85, places=4)
        box = v[:, :2].max(axis=0) - v[:, :2].min(axis=0)
        self.assertGreater(box[0], 1.3)                         # (its projection on the project's axes is bigger)
        self.assertAlmostEqual(m.frame.angle % 180.0, 30.0, places=3)

    def test_its_own_placement_gives_its_frame(self):
        v, t = prism(turned(RECT, 30.0), 0.0, 0.85)
        x = (math.cos(math.radians(120.0)), math.sin(math.radians(120.0)))     # (its own x: across, not along)
        m = geo.measure(v, t, x_dir=x)
        self.assertAlmostEqual(m.frame.length, 0.6, places=4)
        self.assertAlmostEqual(m.frame.depth, 1.2, places=4)

    def test_an_L_and_its_corners(self):
        v, t = prism(L_RING, 0.87, 0.90)
        m = geo.measure(v, t)
        self.assertEqual(m.shape, "L")
        self.assertEqual(len(m.outline), 6)
        self.assertAlmostEqual(m.plan_area, 1.6 * 0.6 + 0.6 * 0.8, places=4)

    def test_a_cut_out(self):
        hole = [(0.2, 0.1), (0.2, 0.5), (0.96, 0.5), (0.96, 0.1)]
        v, t = prism(RECT, 0.87, 0.90, holes=[hole])
        m = geo.measure(v, t)
        [cut] = m.cutouts
        self.assertAlmostEqual(cut.width, 0.76, places=4)
        self.assertAlmostEqual(cut.depth, 0.40, places=4)
        self.assertAlmostEqual(m.plan_area, 0.72 - 0.76 * 0.4, places=4)
        self.assertEqual(m.shape, "rectangular")                # (its outline: a cut-out is not a corner)

    def test_curved(self):
        ring = [(math.cos(a) * 0.5, math.sin(a) * 0.5) for a in np.linspace(0, 2 * math.pi, 48, endpoint=False)]
        v, t = prism(ring, 0.0, 0.4)
        m = geo.measure(v, t)
        self.assertEqual(m.shape, "curved")
        self.assertAlmostEqual(m.frame.length, 1.0, places=2)

    def test_an_open_mesh_has_no_volume(self):
        v, t = prism(RECT, 0.0, 0.1)
        m = geo.measure(v, t[:-2])                              # (a side left out: not a solid)
        self.assertIsNone(m.volume)

    def test_the_front_from_the_walls(self):
        """A worktop against a wall to its north: its back on that side (quarter that puts y = depth there)."""
        from shapely.geometry import LineString
        v, t = prism(RECT, 0.87, 0.90)
        frame = geo.make_frame(v)
        north = LineString([(-1.0, 0.65), (3.0, 0.65)])
        q = geo.front_quarter_from_walls(frame, north)
        f = geo.turned(frame, q)
        self.assertAlmostEqual(float(f.y[1]), 1.0, places=6)      # (its y towards the wall: its back there)
        south = LineString([(-1.0, -0.05), (3.0, -0.05)])
        f = geo.turned(frame, geo.front_quarter_from_walls(frame, south))
        self.assertAlmostEqual(float(f.y[1]), -1.0, places=6)


def piece(pid, ring, material="Pedra", height=0.03, holes=(), category="bancada", type_name=""):
    v, t = prism(ring, 0.87, 0.87 + height, holes=holes)
    m = geo.measure(v, t)
    L, D, H = m.sizes
    return sg.Piece(pid, category, type_name, m.outline, [c.ring for c in m.cutouts], L, D, H, material)


class Signatures(unittest.TestCase):

    def test_turned_pieces_are_the_same(self):
        a = piece("a", RECT)
        b = piece("b", turned(RECT, 90.0, move=(4.0, 0.0)))
        c = piece("c", turned(RECT, 37.0, move=(9.0, 3.0)))
        self.assertEqual(sg.signature(a), sg.signature(b))
        self.assertEqual(sg.signature(a), sg.signature(c))
        [g] = sg.group([a, b, c])
        self.assertEqual(g.members, ["a", "b", "c"])
        self.assertFalse(g.handed)                              # (a rectangle has no left and right)

    def test_mirrored_L_pieces_are_not_joined(self):
        """§12: a left L and a right L are two models — fabrication and installation differ."""
        left = piece("l", L_RING)
        right = piece("r", [(-x, y) for x, y in L_RING][::-1])
        self.assertNotEqual(sg.signature(left), sg.signature(right))
        self.assertEqual(sg.signature(left, mirrored=True), sg.signature(right))
        groups = sg.group([left, right])
        self.assertEqual(len(groups), 2)
        self.assertTrue(groups[0].handed)
        self.assertEqual(groups[0].mirror_of, groups[1].signature)

    def test_tolerance(self):
        a = piece("a", RECT)
        b = piece("b", [(x * 1.002, y) for x, y in RECT])            # (2,4 mm longer)
        self.assertEqual(sg.signature(a), sg.signature(b))
        self.assertNotEqual(sg.signature(a, tol=0.001), sg.signature(b, tol=0.001))
        c = piece("c", [(x * 1.05, y) for x, y in RECT])             # (6 cm longer)
        self.assertNotEqual(sg.signature(a), sg.signature(c))

    def test_material_and_similar(self):
        a = piece("a", RECT, "Pedra", type_name="T1")
        b = piece("b", RECT, "Madeira", type_name="T1")
        c = piece("c", [(x * 1.5, y) for x, y in RECT], "Pedra", type_name="T1")
        groups = sg.group([a, b, c])
        self.assertEqual(len(groups), 3)
        self.assertEqual(groups[0].other_material, [groups[1].signature])
        self.assertEqual(groups[0].similar, [groups[2].signature])
        diff = sg.differences(a, c)
        self.assertEqual(diff[0][0], "length")

    def test_a_cut_out_makes_another_model(self):
        hole = [(0.2, 0.1), (0.2, 0.5), (0.96, 0.5), (0.96, 0.1)]
        self.assertNotEqual(sg.signature(piece("a", RECT)), sg.signature(piece("b", RECT, holes=[hole])))

    def test_one_a_ficha(self):
        groups = sg.group([piece("a", RECT), piece("b", RECT)], by_instance=True)
        self.assertEqual([g.members for g in groups], [["a"], ["b"]])

    def test_an_identity_of_its_own(self):
        """(0.717) A piece with an identity (a steel mark's signature, a railing's path) is told by it alone — a rafter
        sloping or level the same piece —, its mirror by its mirror's identity."""
        a = sg.Piece("a", "guarda", "", RECT, [], 1.2, 0.6, 1.0, identity="L 2,0 1,5 left", mirror_identity="L right")
        b = sg.Piece("b", "guarda", "", [(0, 0), (3, 0), (3, 1), (0, 1)], [], 3.0, 1.0, 0.4, identity="L 2,0 1,5 left",
                     mirror_identity="L right")
        c = sg.Piece("c", "guarda", "", RECT, [], 1.2, 0.6, 1.0, identity="L right", mirror_identity="L 2,0 1,5 left")
        groups = sg.group([a, b, c])
        self.assertEqual([g.members for g in groups], [["a", "b"], ["c"]])
        self.assertEqual(groups[0].mirror_of, groups[1].signature)
        bolt = sg.Piece("d", "estrutura_metalica", "", RECT, [], 1.2, 0.6, 1.0, identity="M20")
        self.assertFalse(sg.handed(bolt))


class Codes(unittest.TestCase):

    def test_new_codes(self):
        out = codes.assign([("g1", "BC", ["", ""]), ("g2", "BC", [""]), ("g3", "ARM", [""])])
        self.assertEqual(out, {"g1": "BC-001", "g2": "BC-002", "g3": "ARM-001"})

    def test_codes_kept_and_no_renumbering(self):
        """§13: a code given stays; a new group gets the number after the highest, never one already given."""
        out = codes.assign([("new", "BC", [""]), ("old2", "BC", ["BC-002"]), ("old1", "BC", ["BC-001", "BC-001"])])
        self.assertEqual(out["old1"], "BC-001")
        self.assertEqual(out["old2"], "BC-002")
        self.assertEqual(out["new"], "BC-003")
        out = codes.assign([("new", "BC", [""])], reserved=["BC-001", "BC-007"])
        self.assertEqual(out["new"], "BC-008")                 # (BC-007 was given once: not given again)

    def test_a_group_split(self):
        """Two groups whose pieces had one code: the bigger keeps it, the other gets a new one."""
        out = codes.assign([("a", "BC", ["BC-001", "BC-001"]), ("b", "BC", ["BC-001"])])
        self.assertEqual(out["a"], "BC-001")
        self.assertEqual(out["b"], "BC-002")

    def test_scope_prefix(self):
        self.assertEqual(codes.make("P1-BC", 4), "P1-BC-004")
        self.assertEqual(codes.split("P1-BC-004"), ("P1-BC", 4))


class Categories(unittest.TestCase):

    def test_classify(self):
        self.assertEqual(cats.classify("IfcSystemFurnitureElement", "worktop"), "bancada")
        self.assertEqual(cats.classify("IfcSystemFurnitureElement", "", "WORKSURFACE"), "bancada")
        self.assertEqual(cats.classify("IfcFurniture", "", "", "Tampo em pedra"), "bancada")
        self.assertEqual(cats.classify("IfcFurniture", "cabinet"), "armario")
        self.assertEqual(cats.classify("IfcFurniture", "", "", "Cadeira"), "mobiliario")
        self.assertEqual(cats.classify("IfcDoor"), "porta")
        self.assertEqual(cats.classify("IfcWindow", "", "", "Janela de vidro"), "janela")
        self.assertEqual(cats.classify("IfcSanitaryTerminal"), "sanitario")
        self.assertEqual(cats.classify("IfcRailing", "", "HANDRAIL"), "corrimao")
        self.assertEqual(cats.classify("IfcRailing", "railing", "GUARDRAIL"), "guarda")
        self.assertEqual(cats.classify("IfcRailing", "railing", "HANDRAIL"), "corrimao")       # (0.717)
        self.assertEqual(cats.classify("IfcMechanicalFastener", "steel_part"), "estrutura_metalica")
        self.assertEqual(cats.classify("IfcFurniture", "", "", "Espelho"), "espelho")
        self.assertEqual(cats.classify("IfcBuildingElementProxy"), "outro")
        self.assertEqual(cats.get("bancada").prefix, "BC")
        self.assertEqual(cats.name("armario", "pt", plural=True), "Armários")

    def test_every_profile_is_data(self):
        """§4: one engine, a profile a category — no category without a prefix, its names, dimensions known."""
        prefixes = [c.prefix for c in cats.CATEGORIES]
        self.assertEqual(len(prefixes), len(set(prefixes)))
        for c in cats.CATEGORIES:
            self.assertTrue(set(c.dims) <= set(cats.DIMS), c.key)
            self.assertTrue(set(c.views) <= set(cats.VIEWS), c.key)


class Fields(unittest.TestCase):

    def test_values_and_origins(self):
        self.assertEqual(fl.known(None, "model").origin, "missing")
        self.assertEqual(fl.known("", "model").origin, "missing")
        self.assertEqual(fl.known(0.9, "computed").origin, "computed")
        v = fl.with_manual({"finish": fl.Value(None, "missing")}, {"finish": "Polido", "bogus": "x"})
        self.assertEqual((v["finish"].value, v["finish"].origin), ("Polido", "manual"))
        self.assertNotIn("bogus", v)

    def test_levels(self):
        self.assertIn("code", fl.shown(1))
        self.assertNotIn("weight", fl.shown(1))
        self.assertIn("weight", fl.shown(3))
        self.assertIn("edges", fl.shown(4))
        self.assertNotIn("edges", fl.shown(3))

    def test_fabrication_is_never_assumed(self):
        """§16: a ficha of sizes is not a fabrication drawing — what is missing is said."""
        values = {"sizes": fl.Value((1.2, 0.6, 0.03), "computed"), "thickness": fl.Value(0.03, "model"),
                  "material": fl.Value("Pedra", "model")}
        self.assertEqual(fl.fabrication_missing(values), ["finish", "edges", "tolerances", "fixings"])
        found = fl.check([{"code": "BC-001", "values": values, "rooms": ["r"]}], 4)
        self.assertEqual(found[0].severity, "error")
        self.assertEqual(found[0].what, "not_fabrication_ready")
        values["thickness"] = fl.not_applicable("m")             # (0.717: a railing's — never asked for)
        self.assertEqual(fl.fabrication_missing(values), ["finish", "edges", "tolerances", "fixings"])

    def test_checks(self):
        groups = [{"code": "", "values": {}, "rooms": [], "sizes_ok": False}]
        what = {(f.severity, f.what) for f in fl.check(groups, 3, outdated=["BC-002"], duplicates=["BC-003"])}
        self.assertIn(("error", "no_code"), what)
        self.assertIn(("error", "bad_sizes"), what)
        self.assertIn(("warning", "no_material"), what)
        self.assertIn(("warning", "no_location"), what)
        self.assertIn(("warning", "outdated"), what)
        self.assertIn(("error", "duplicate_code"), what)

    def test_notes_say_only_what_is_true(self):
        """§26: the observations correspond to the document's real state."""
        v = {"material": fl.Value("Pedra", "model")}
        notes = fl.notes_of(v, 2, "quote")
        self.assertIn("quote_only", notes)
        self.assertIn("material_approval", notes)
        self.assertNotIn("quote_only", fl.notes_of(v, 2, "supplier"))
        self.assertNotIn("preliminary", fl.notes_of(v, 2, "supplier", issued=True))
        chosen = {"material": fl.Value("Pedra", "manual")}
        self.assertNotIn("material_approval", fl.notes_of(chosen, 2, "supplier"))
        self.assertNotIn("not_for_fabrication", fl.notes_of(v, 4, "fabrication"))
        self.assertEqual(fl.notes_of(v, 3, "technical", enabled=()), [])


if __name__ == "__main__":
    unittest.main()
