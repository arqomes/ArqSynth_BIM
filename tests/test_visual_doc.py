"""0.713 — AutoVisualSchedule in a project (tests/visual_scene.py: five sanitary rooms and a kitchen, their worktops'
sizes written there): the §29 case — the sanitary rooms' worktops found (the kitchen's left out), measured in their
own frame, located, equal ones grouped (one turned 90° joined, the mirrored L not), coded, drawn (plan and elevation
dimensioned, location), put on sheets, written to PDF / XLSX / CSV, brought up to date after the model changes
without doubling anything nor losing what was entered by hand, issued and compared; kept when saved and read again."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from visual_scene import scene  # noqa: E402

from arqbim.model import bim, commands, drawings, visual_schedule as vs  # noqa: E402

ASK = {"category": "bancada", "uses": ["sanitario"], "exclude_uses": ["cozinha"]}
KEY = "bancada"


def run(doc, command, params=None):
    result = commands.run(doc, command, params or {})
    assert result.ok, result.message
    return result


def app():
    from PySide6 import QtWidgets
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, cls.tops, cls.rooms = scene()

    def tearDown(self):
        self.doc.modified = False


class Reading(Base):

    def test_its_own_sizes_room_and_height(self):
        doc = self.doc
        c = vs.read(doc, self.tops["is1"])
        self.assertEqual((c.category, c.room_use, c.room), ("bancada", "sanitario", self.rooms["is1"]))
        L, D, H = c.measure.sizes
        self.assertAlmostEqual(L, 1.20, places=3)
        self.assertAlmostEqual(D, 0.601, places=3)
        self.assertAlmostEqual(H, 0.03, places=3)
        self.assertEqual(c.values["thickness"].origin, "model")              # (its own «Espessura»)
        self.assertAlmostEqual(c.values["install_height"].value, 0.90, places=3)
        self.assertEqual(c.values["material"].value, "Tampo de bancada")
        self.assertAlmostEqual(c.values["weight"].value, 0.7212 * 0.03 * 2700.0, delta=0.5)
        self.assertEqual(c.values["weight"].origin, "computed")
        for key in ("finish", "manufacturer", "reference", "price", "edges"):
            self.assertEqual(c.values[key].origin, "missing", key)          # (nothing invented)

    def test_turned_along_the_east_wall(self):
        """§7: along y in the building, still 1,20 × 0,60 in its own frame (not 0,60 × 1,20)."""
        c = vs.read(self.doc, self.tops["is2"])
        L, D, _H = c.measure.sizes
        self.assertAlmostEqual(L, 1.20, places=3)
        self.assertAlmostEqual(D, 0.601, places=3)
        self.assertAlmostEqual(abs(float(c.measure.frame.x[1])), 1.0, places=6)

    def test_the_L_and_its_pieces(self):
        c = vs.read(self.doc, self.tops["is3"])
        self.assertEqual(c.measure.shape, "L")
        self.assertEqual(sorted(c.values["pieces"].value), [(1.0, 0.601), (1.4, 0.601)])
        self.assertEqual(c.values["pieces"].origin, "model")

    def test_the_cut_out(self):
        c = vs.read(self.doc, self.tops["is5"])
        [cut] = c.measure.cutouts
        self.assertGreater(cut.width, 0.5)
        self.assertGreater(cut.depth, 0.3)
        self.assertEqual(c.values["cutouts"].origin, "computed")

    def test_the_query(self):
        """§5: the sanitary rooms' worktops, the kitchen's left out; filters combine."""
        found = {c.guid for c in vs.find(self.doc, ASK)}
        self.assertEqual(found, {self.tops[k] for k in ("is1", "is2", "is3", "is4", "is5")})
        found = {c.guid for c in vs.find(self.doc, {"category": "bancada"})}
        self.assertIn(self.tops["kitchen"], found)
        found = [c.guid for c in vs.find(self.doc, dict(ASK, rooms=[self.rooms["is3"]]))]
        self.assertEqual(found, [self.tops["is3"]])
        r = run(self.doc, "doc.visual.find", ASK)
        self.assertEqual(r.data["count"], 5)
        self.assertEqual(r.undo_steps, 0)
        cabinets = vs.find(self.doc, {"category": "armario", "uses": ["sanitario"]})
        self.assertEqual(len(cabinets), 7)                                    # (1 + 1 + 2 + 2 + 1 base units)
        self.assertTrue(all(c.own_frame for c in cabinets))


class Cabinets(unittest.TestCase):
    """0.714 — a cabinet's ficha from its own parameters: its module, its composition, its panels and fittings, its
    fronts' finish (origin «modelo»); its doors and drawers in chains on its front elevation; two cabinets of one
    size but other fronts are two models."""

    @classmethod
    def setUpClass(cls):
        import numpy as np
        from visual_scene import STEP, D, base
        from arqbim.core import cabinets as core_cab
        cls.doc, cls.tops, cls.rooms = scene()
        x = 5 * STEP + 0.1
        cls.drawers = bim.add_cabinet(cls.doc, np.array((x, 1.0, 0.0)), 270.0,
                                      core_cab.Cabinet.of("base", width=0.6, fronts="drawers", drawers=3))
        cls.doors = base(cls.doc, (x, 1.8), 270.0, 0.6)                     # (the same size, a door)
        cls.wall = bim.add_cabinet(cls.doc, np.array((5 * STEP + 1.6, D - 0.1, 0.0)), 180.0,
                                   core_cab.Cabinet.of("wall", width=1.2, doors=2, finish="oak"))

    def tearDown(self):
        self.doc.modified = False

    def test_what_the_model_says_of_it(self):
        c = vs.read(self.doc, self.drawers)
        self.assertEqual(c.category, "armario")
        self.assertTrue(c.own_frame)
        self.assertEqual(c.values["description"].value, "Móvel inferior, 3 gaveta(s)")
        self.assertEqual(c.values["composition"].origin, "model")
        self.assertIn("pares de corrediças 3", c.values["hardware"].value)
        self.assertAlmostEqual(c.values["thickness"].value, 0.018, places=4)
        w = vs.read(self.doc, self.wall)
        self.assertEqual(w.values["finish"].value, "Frentes em Folheado de carvalho")
        self.assertAlmostEqual(w.values["install_height"].value, 1.45, places=2)

    def test_its_fronts_dimensioned(self):
        doc = self.doc
        run(doc, "doc.visual.map", {"category": "armario", "rooms": [self.rooms["kitchen"]]})
        groups = vs._built(doc, "armario")
        code = next(k for k, g in groups.items() if g["members"] == [self.drawers])
        front = drawings.of_view(doc, vs.KIND_VIEW, vs.ref("armario", code, "front"), "")
        self.assertEqual(sorted(d[4] for d in front.dims), ["0,15", "0,24", "0,24", "0,24", "0,60", "0,87"])
        other = next(k for k, g in groups.items() if g["members"] == [self.doors])
        self.assertNotEqual(code, other)                    # (one size, other fronts: two models)
        wall = next(k for k, g in groups.items() if g["members"] == [self.wall])
        texts = sorted(d[4] for d in drawings.of_view(doc, vs.KIND_VIEW, vs.ref("armario", wall, "front"), "").dims)
        self.assertEqual(texts, ["0,60", "0,60", "0,72", "1,20", "1,45"])


class Openings(unittest.TestCase):
    """0.715 — doors and windows: their mark, their type, their opening, how they open, a window's sill (origin
    «modelo» or «calculado»); their elevation drawn from their type's design, dimensioned; equal windows in two walls
    one model with both marks; the mapa de vãos's own columns; no weight for a piece of several materials."""

    @classmethod
    def setUpClass(cls):
        from test_finish_doc import WINDOW, room_of
        cls.doc, cls.room, walls = room_of(3.2, 2.6, "Casa de banho")
        frame = bim.wall_frame(cls.doc, walls[1])
        bim.add_opening(cls.doc, walls[1], WINDOW, frame, frame.x0 + 1.0, -1)
        cls.doors = [g for g, o in cls.doc.objects.items() if o.ifc_class == "IfcDoor"]
        cls.windows = [g for g, o in cls.doc.objects.items() if o.ifc_class == "IfcWindow"]

    def tearDown(self):
        self.doc.modified = False

    def test_what_they_say(self):
        d = vs.read(self.doc, self.doors[0])
        self.assertEqual((d.category, d.room), ("porta", self.room))       # (in its wall: the room beside it)
        self.assertEqual(d.values["mark"].value, "P1")
        self.assertEqual(d.values["opening_size"].value, (0.8, 2.1))
        self.assertEqual(d.values["operation"].origin, "model")
        w = vs.read(self.doc, self.windows[0])
        self.assertAlmostEqual(w.values["sill"].value, 1.0, places=2)
        self.assertEqual(len(w.materials), 2)
        self.assertEqual(w.values["weight"].origin, "missing")            # (frame and glass: no one density)

    def test_their_maps(self):
        doc = self.doc
        run(doc, "doc.visual.map", {"category": "janela"})
        [g] = vs._built(doc, "janela").values()
        self.assertEqual((g["code"], g["values"]["quantity"].value, g["values"]["mark"].value),
                         ("J-001", 2, "J1, J2"))
        view = drawings.of_view(doc, vs.KIND_VIEW, vs.ref("janela", "J-001", "joinery"), "")
        self.assertEqual(sorted(d[4] for d in view.dims), ["1,00", "1,20", "1,20"])
        self.assertGreater(len(view.annotations), 4)                         # (its frame, leaves, signs)
        sheet = vs.sheets_of(doc, "janela", codes={"J-001"})[0]
        self.assertIn(vs.ref("janela", "J-001", "joinery"), [v.ref for v in sheet.views])
        table = drawings.of_view(doc, vs.KIND_SUMMARY, vs.ref("janela", 0), "")
        self.assertEqual(table.header[:4], ["Código", "Marca", "Descrição", "Vão (L × A)"])
        self.assertEqual(table.rows[0][1], "J1, J2")
        run(doc, "doc.visual.map", {"category": "porta"})
        rows = drawings.of_view(doc, vs.KIND_SUMMARY, vs.ref("porta", 0), "").rows
        self.assertEqual((rows[0][3], rows[0][5]), ("0,80 × 2,10 m", "—"))


class Furniture(unittest.TestCase):
    """0.716 — loose furniture of the program's (a living and dining room furnished by AutoFurnishing): what each piece
    is, its nominal sizes and its parts by material (origin «modelo»); its back up in its plan (its own frame: a loose
    piece's placement looks towards its back); equal chairs one model; no weight for a piece of several materials."""

    @classmethod
    def setUpClass(cls):
        from test_finish_doc import room_of
        cls.doc, cls.room, _walls = room_of(5.2, 4.2, "Sala")
        run(cls.doc, "doc.furnish.rooms", {})
        cls.pieces = {}
        for g, o in cls.doc.objects.items():
            if o.ifc_class == "IfcFurniture":
                cls.pieces.setdefault(cls.doc.ifc.loose_params(g)["piece"], []).append(g)

    def tearDown(self):
        self.doc.modified = False

    def test_what_a_piece_says(self):
        import numpy as np
        [sofa] = self.pieces["sofa_3"]
        c = vs.read(self.doc, sofa)
        self.assertEqual(c.category, "mobiliario")
        self.assertEqual(c.values["description"].value, "Sofá de 3 lugares")
        self.assertEqual(c.values["nominal"].value, (2.2, 0.9, 0.85))
        self.assertIn("em tecido de estofo", c.values["composition"].value)
        self.assertEqual(c.values["weight"].origin, "missing")
        back = np.asarray(self.doc.ifc.placement(sofa)[:3, 1], dtype=float)    # (its placement's +y: its back)
        self.assertGreater(float(np.dot(c.measure.frame.y[:2], back[:2])), 0.99)
        chair = vs.read(self.doc, self.pieces["cadeira"][0])
        self.assertEqual(chair.values["weight"].origin, "computed")         # (one material: its density)

    def test_the_map(self):
        run(self.doc, "doc.visual.map", {"category": "mobiliario"})
        groups = vs._built(self.doc, "mobiliario")
        chairs = next(g for g in groups.values() if g["values"]["description"].value == "Cadeira")
        self.assertEqual(sorted(chairs["members"]), sorted(self.pieces["cadeira"]))
        self.assertEqual(chairs["code"], "MOB-001")


class Metalwork(unittest.TestCase):
    """0.717 — serralharias: railings of the program's (their type, height, length along their path, what they are
    made of, their pieces and cut list — no weight guessed: whether their bars are tubes their type does not say); an
    L railing turned is the same model, mirrored is not; their posts dimensioned between axes. The steel structure's
    pieces with the steel's own marks, sections, grades, cut lengths, weights and paint; a column of a steel section
    in the steel map; its shop drawing reused; bolts of a size one model; the map's total weight."""

    @classmethod
    def setUpClass(cls):
        import numpy as np
        from test_finish_doc import room_of
        from arqbim.ifc import catalog
        cls.doc, cls.room, _walls = room_of(6.0, 5.0, "Terraço")
        doc = cls.doc
        cls.straight = [bim.add_railing(doc, [(0.5, 0.5, 0.0), (3.5, 0.5, 0.0)]),
                        bim.add_railing(doc, [(4.0, 1.0, 0.0), (4.0, 4.0, 0.0)])]
        cls.L = bim.add_railing(doc, [(0.5, 1.5, 0.0), (2.5, 1.5, 0.0), (2.5, 3.0, 0.0)], style="vidro_grampos")
        cls.mirrored = bim.add_railing(doc, [(0.5, 4.5, 0.0), (2.5, 4.5, 0.0), (2.5, 3.0, 0.0)], style="vidro_grampos")
        cls.turned = bim.add_railing(doc, [(5.5, 0.5, 0.0), (5.5, 2.5, 0.0), (4.0, 2.5, 0.0)], style="vidro_grampos")
        cls.handrail = bim.add_railing(doc, [(0.3, 0.2, 0.0), (2.3, 0.2, 0.0)], style="corrimao")
        cls.columns = [bim.add_column(doc, np.array((x, 8.0, 0.0)), catalog.BY_KEY["pilar_heb200"], 3.0)
                       for x in (0.0, 5.0, 10.0)]
        cls.beams = [bim.add_beam(doc, np.array((x, 8.0, 3.0)), np.array((x + 5.0, 8.0, 3.0)),
                                  catalog.BY_KEY["viga_ipe300"], 3.0) for x in (0.0, 5.0)]
        bim.add_beam_connections(doc, "end_plate", cls.beams)

    def tearDown(self):
        self.doc.modified = False

    def test_what_a_railing_says(self):
        c = vs.read(self.doc, self.straight[0])
        self.assertEqual(c.category, "guarda")
        v = c.values
        self.assertEqual(v["description"].value, "Guarda — Barras verticais")
        self.assertEqual((v["guard_height"].value, v["guard_height"].origin), (1.0, "model"))
        self.assertEqual((v["run"].value, v["shape"].value), (3.0, "Reta"))
        self.assertIn("prumos 40×40 mm em aço galvanizado, no máximo a 1,20 m", v["composition"].value)
        self.assertIn("prumos: 4 × 40×40 mm", v["parts"].value)
        self.assertIn("prumos 40×40 mm aço galvanizado: 4 × 960 mm", v["cut_list"].value)
        self.assertEqual(v["weight"].origin, "missing")                     # (solid or tube: not said)
        self.assertEqual(v["thickness"].origin, "na")
        glass = vs.read(self.doc, self.L).values
        self.assertIn("grampos: 16 ×", glass["parts"].value)
        self.assertEqual(glass["shape"].value, "Em L")
        self.assertEqual(vs.read(self.doc, self.handrail).category, "corrimao")

    def test_the_railings_map(self):
        doc = self.doc
        run(doc, "doc.visual.map", {"category": "guarda"})
        groups = vs._built(doc, "guarda")
        by_member = {m: g for g in groups.values() for m in g["members"]}
        self.assertEqual(len(groups), 3)
        self.assertIs(by_member[self.straight[0]], by_member[self.straight[1]])
        self.assertIs(by_member[self.L], by_member[self.turned])          # (turned: the same railing)
        mirrored = by_member[self.mirrored]
        self.assertIsNot(by_member[self.L], mirrored)                      # (mirrored: not)
        self.assertEqual(mirrored["mirror_of"], by_member[self.L]["code"])
        code = by_member[self.straight[0]]["code"]
        front = drawings.of_view(doc, vs.KIND_VIEW, vs.ref("guarda", code, "front"), "")
        self.assertEqual(sorted(d[4] for d in front.dims), ["1,00", "1,00", "1,00", "1,00", "3,04"])
        plan = drawings.of_view(doc, vs.KIND_VIEW, vs.ref("guarda", by_member[self.L]["code"], "plan"), "")
        self.assertEqual(sorted(d[4] for d in plan.dims), ["1,50", "2,00"])
        table = drawings.of_view(doc, vs.KIND_SUMMARY, vs.ref("guarda", 0), "")
        self.assertEqual(table.header[2:4], ["Altura", "Desenvolvimento"])

    def test_the_steel(self):
        doc = self.doc
        column = vs.read(doc, self.columns[1])
        self.assertEqual(column.category, "estrutura_metalica")            # (a column of a steel section)
        v = column.values
        self.assertEqual((v["section"].value, v["grade"].value, v["cut_length"].value), ("HEB 200", "S275", 3.0))
        self.assertEqual(v["description"].value, "Pilar HEB 200")
        self.assertAlmostEqual(v["weight"].value, 183.9, delta=0.2)
        self.assertEqual(v["mark"].origin, "computed")                     # (the mark it would get: not written yet)
        run(doc, "doc.visual.map", {"category": "estrutura_metalica"})
        groups = list(vs._built(doc, "estrutura_metalica").values())
        marks = {g["values"]["mark"].value for g in groups if g["values"]["mark"].known}
        self.assertTrue({"P1", "P2", "V1", "Ch1"} <= marks)
        bolts = [g for g in groups if g["values"]["description"].value == "Parafuso M20"]
        self.assertEqual(len(bolts), 1)                                     # (one size of bolt: one model)
        beam = next(g for g in groups if g["values"]["mark"].value == "V1")
        self.assertEqual(beam["values"]["quantity"].value, 2)
        shop = drawings.of_view(doc, vs.KIND_VIEW, vs.ref("estrutura_metalica", beam["code"], "shop"), "")
        self.assertIn("4760", [d[4] for d in shop.dims])                    # (its shop drawing, in mm)
        sheet = vs.sheets_of(doc, "estrutura_metalica", codes={beam["code"]})[0]
        self.assertIn(vs.ref("estrutura_metalica", beam["code"], "shop"), [x.ref for x in sheet.views])
        table = drawings.of_view(doc, vs.KIND_SUMMARY, vs.ref("estrutura_metalica", 0), "")
        self.assertEqual(table.header[:4], ["Código", "Marca", "Descrição", "Perfil"])
        self.assertIn("peso total", table.totals)

    def test_compositions(self):
        """0.718 — §18: a compact catalogue (a card a model with its picture, no fichas), the table with pictures (the
        map's own columns, a ficha a model), the order asked; changing the composition changes the same map's
        sheets, nothing doubled; no scale said for pictures."""
        app()
        doc = self.doc
        run(doc, "doc.visual.map", {"category": "guarda", "name": "catalogo", "composition": "grid"})
        key = vs.map_key("guarda", vs.DEFAULT_PURPOSE, "catalogo")
        sheets = vs.sheets_of(doc, key)
        self.assertEqual(len(sheets), 1)                                    # (no fichas)
        [view] = sheets[0].views
        self.assertEqual((view.kind, view.ref), (vs.KIND_GALLERY, vs.ref(key, 0, "grid")))
        grid = drawings.of_view(doc, view.kind, view.ref, "")
        self.assertEqual(len(grid.images), 3)                               # (a picture a model)
        self.assertTrue(grid.unscaled)
        words = [a[3] for a in grid.annotations]
        self.assertIn("GD-001  ×2", words)
        run(doc, "doc.visual.map", {"category": "guarda", "name": "catalogo", "composition": "table_images",
                                    "order": "type"})
        sheets = vs.sheets_of(doc, key)
        self.assertEqual(len(sheets), 4)                                    # (the table and three fichas)
        self.assertEqual(sheets[0].views[0].ref, vs.ref(key, 0, "table"))
        table = drawings.of_view(doc, vs.KIND_GALLERY, vs.ref(key, 0, "table"), "")
        words = [a[3] for a in table.annotations]
        self.assertIn("Desenvolvimento", words)
        self.assertTrue(any(w.startswith("3 modelo(s)") for w in words))
        codes = [s.name.split(" ")[0] for s in sheets[1:]]
        self.assertEqual(codes[0], "GD-001")                                # (by description: «Barras» first)
        self.assertEqual(vs.ordered(list(vs._built(doc, key).values()), "material")[0]["code"], "GD-001")
        run(doc, "doc.visual.map", {"category": "guarda", "name": "catalogo", "composition": "fichas"})
        self.assertEqual(vs.sheets_of(doc, key)[0].views[0].kind, vs.KIND_SUMMARY)
        self.assertEqual(len(vs.sheets_of(doc, key)), 4)


class Maps(Base):

    def test_the_case_of_the_sanitary_worktops(self):
        """§29: identified, real sizes, materials, location, grouped, quantities, views, fichas, sheets, PDF."""
        doc = self.doc
        before = len(doc.sheets)
        r = run(doc, "doc.visual.map", ASK)
        self.assertEqual(r.undo_steps, 1)
        made = r.data
        self.assertEqual(made["groups"], ["BC-001", "BC-002", "BC-003", "BC-004"])
        self.assertEqual(sorted(made["codes"]["BC-001"]), sorted([self.tops["is1"], self.tops["is2"]]))
        self.assertEqual(len(doc.sheets), before + 5)                         # (the map, a ficha each)
        groups = vs._built(doc, KEY)
        self.assertEqual(groups["BC-001"]["values"]["quantity"].value, 2)
        self.assertEqual({groups["BC-002"]["mirror_of"], groups["BC-003"]["mirror_of"]}, {"BC-003", "BC-002"})
        self.assertIn("2 Casa de banho", groups["BC-001"]["values"]["location"].value)
        # the views: the plan dimensioned 1,20 × 0,60, the front elevation its thickness and its height
        plan = drawings.of_view(doc, vs.KIND_VIEW, vs.ref(KEY, "BC-001", "plan"), "")
        texts = sorted(d[4] for d in plan.dims)
        self.assertEqual(texts, ["0,60", "1,20"])
        front = drawings.of_view(doc, vs.KIND_VIEW, vs.ref(KEY, "BC-001", "front"), "")
        self.assertIn("0,90", [d[4] for d in front.dims])
        self.assertIn("0,03", [d[4] for d in front.dims])
        lshape = drawings.of_view(doc, vs.KIND_VIEW, vs.ref(KEY, "BC-002", "plan"), "")
        self.assertGreater(len(lshape.dims), 2)                               # (its legs in a chain)
        loc = drawings.of_view(doc, vs.KIND_VIEW, vs.ref(KEY, "BC-001", "location"), "")
        self.assertEqual(loc.finish_fills[0][0], vs.HIGHLIGHT)
        card = drawings.of_view(doc, vs.KIND_CARD, vs.ref(KEY, "BC-004"), "")
        rows = {r[0]: r[1] for r in card.rows}
        self.assertNotEqual(rows["Recortes"], "nenhum modelado")
        table = drawings.of_view(doc, vs.KIND_SUMMARY, vs.ref(KEY, 0), "")
        self.assertEqual([row[0] for row in table.rows], ["BC-001", "BC-002", "BC-003", "BC-004"])
        # run again: nothing doubled, no undo step
        again = run(doc, "doc.visual.map", ASK)
        self.assertEqual(again.undo_steps, 0)
        self.assertEqual(len(doc.sheets), before + 5)
        doc.undo()
        self.assertEqual(len(doc.sheets), before)
        self.assertEqual(vs.state(doc)["maps"], {})


class Changes(unittest.TestCase):

    def setUp(self):
        self.doc, self.tops, self.rooms = scene()
        run(self.doc, "doc.visual.map", ASK)

    def tearDown(self):
        self.doc.modified = False

    def test_a_change_of_the_model(self):
        """§20, §21: a worktop made longer — its ficha said outdated, compared, updated: its code kept, what was
        entered by hand kept, nothing doubled; a new piece gets the next code."""
        doc = self.doc
        run(doc, "doc.visual.set", {"code": "BC-004", "field": "finish", "value": "Polido"})
        sheets = len(doc.sheets)
        host = doc.ifc.worktop_hosts(self.tops["is5"])[0]
        bim.set_cabinet(doc, host, width=1.0)
        changed, gone, new = vs.outdated(doc, KEY)
        self.assertEqual((changed, gone, new), (["BC-004"], [], []))
        rows = run(doc, "doc.visual.compare").data["changes"]
        [row] = rows
        self.assertEqual((row["code"], row["state"]), ("BC-004", "changed"))
        self.assertIn("sizes", [w for w, _a, _b in row["changes"]])
        self.assertTrue(row["quote"])
        self.assertTrue(row["fabrication"])
        run(doc, "doc.visual.update")
        self.assertEqual(len(doc.sheets), sheets)
        groups = vs._built(doc, KEY)
        self.assertAlmostEqual(groups["BC-004"]["values"]["sizes"].value[0], 1.0, places=3)
        self.assertEqual(groups["BC-004"]["values"]["finish"].value, "Polido")
        self.assertEqual(vs.outdated(doc, KEY), ([], [], []))

    def test_issued_fichas_are_never_changed_silently(self):
        doc = self.doc
        r = run(doc, "doc.visual.issue")
        self.assertEqual(r.data["issued"], {KEY: "01"})
        sheet = vs.sheets_of(doc, KEY, codes={"BC-001"})[0]
        self.assertEqual(sheet.revisions[-1]["code"], "01")
        host = doc.ifc.worktop_hosts(self.tops["is1"])[0]
        bim.set_cabinet(doc, host, width=1.0)                   # (IS 1 no longer the same as IS 2)
        found = run(doc, "doc.visual.check").data["findings"]
        self.assertIn(("warning", "outdated", "BC-001"), {(f["severity"], f["what"], f["code"]) for f in found})
        run(doc, "doc.visual.update")
        groups = vs._built(doc, KEY)
        self.assertEqual(len(groups), 5)                       # (IS 1 alone now: a new model, BC-005)
        self.assertEqual(vs.state(doc)["maps"][KEY]["issued"][0]["groups"]["BC-001"]["facts"]["count"], 2)
        rows = {r["code"]: r for r in run(doc, "doc.visual.compare").data["changes"]}
        self.assertEqual(rows["BC-005"]["state"], "new")
        self.assertEqual(rows["BC-001"]["state"], "changed")
        r = run(doc, "doc.visual.issue")
        self.assertEqual(r.data["issued"], {KEY: "02"})

    def test_a_ficha_of_the_selection_and_its_front(self):
        doc = self.doc
        cab = doc.ifc.worktop_hosts(self.tops["is1"])[0]
        r = run(doc, "doc.visual.card", {"elements": [cab]})
        self.assertEqual(r.data["chosen"], ["ARM-001"])
        r = run(doc, "doc.visual.card", {"elements": [self.tops["is3"]]})
        self.assertEqual(sorted(r.data["groups"]), ["ARM-001", "BC-002"])       # (kept: the fichas made before)
        before = vs.read(doc, self.tops["is1"]).measure.frame
        run(doc, "doc.visual.set", {"element": self.tops["is1"], "front": 1})
        after = vs.read(doc, self.tops["is1"]).measure.frame
        self.assertAlmostEqual(after.length, before.depth, places=6)
        self.assertEqual(vs.where(doc, self.tops["is3"])[0][1], "BC-002")

    def test_quote_and_export(self):
        """§19, §22: a request for prices with its blank columns; PDF (a page a sheet), a file a ficha, XLSX, CSV."""
        app()
        doc = self.doc
        run(doc, "doc.visual.map", dict(ASK, purpose="quote"))
        key = KEY + ":quote"
        header, rows = vs.summary_rows(sorted(vs._built(doc, key).values(), key=lambda g: g["code"]),
                                       vs.state(doc)["maps"][key]["spec"])
        self.assertEqual(header[-3:], ["Preço unitário", "Preço total", "Proposta alternativa"])
        self.assertEqual(rows[0][-3:], ["", "", ""])
        with tempfile.TemporaryDirectory() as folder:
            r = run(doc, "doc.visual.export", {"map": KEY, "folder": folder, "formats": ["pdf", "xlsx", "csv"],
                                               "each": True})
            names = sorted(os.path.basename(p) for p in r.data["files"])
            self.assertIn("MAPA_BANCADAS.pdf", names)
            self.assertIn("MAPA_BANCADAS.xlsx", names)
            self.assertIn("MAPA_BANCADAS.csv", names)
            self.assertIn("BC-002_INSTALACAO_SANITARIA.pdf", names)
            from arqbim.ui import pdf
            self.assertEqual(pdf.page_count(os.path.join(folder, "MAPA_BANCADAS.pdf")), 5)
            r = run(doc, "doc.visual.export", {"map": key, "folder": folder, "formats": ["pdf"]})
            self.assertEqual(os.path.basename(r.data["files"][0]), "CONSULTA_BANCADAS.pdf")
            pages = vs.pages(doc, vs.sheets_of(doc, key), private=True)
            self.assertEqual(pages[0][2].get("client", ""), "")

    def test_kept_when_saved_and_read_again(self):
        """The maps, their codes and their sheets' views come back with the project (and — 0.713 — the finishes
        schedule's and the details index's views, that were left out before)."""
        from arqbim.model.document import Document
        from arqbim.model.sheets import Placed, Sheet
        doc = self.doc
        doc.sheets.append(Sheet("Mapa de acabamentos", "A3", [Placed("finish_map", ""), Placed("detail_index", ""),
                                                              Placed("finish_room:abc", "")]))
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "mapas.ifc")
            doc.save(path)
            again = Document()
            again.open(path)
            self.assertEqual(sorted(vs.state(again)["maps"]), [KEY])
            self.assertEqual(vs.state(again)["codes"][self.tops["is1"]], "BC-001")
            kinds = [v.kind for s in again.sheets for v in s.views]
            self.assertIn(vs.KIND_CARD, kinds)
            self.assertIn(vs.KIND_SUMMARY, kinds)
            self.assertIn("finish_map", kinds)
            self.assertIn("detail_index", kinds)
            self.assertIn("finish_room:abc", kinds)
            again.modified = False


if __name__ == "__main__":
    unittest.main()
