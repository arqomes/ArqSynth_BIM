"""0.620– — the sound insulation (chapter C of docs/PLANO-RECURSOS-EM-FALTA.md): each wall's and slab's Rw by its mass,
written in its AcousticRating; what was written by hand, or the type's, kept."""

import math
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim.core import acoustics  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.ifc.ifc_data import own_values  # noqa: E402
from arqbim.model import bim  # noqa: E402
from arqbim.model.document import Document  # noqa: E402


def wall(doc, key, y=0.0):
    return bim.add_wall(doc, np.array((0.0, y, 0.0)), np.array((4.0, y, 0.0)), catalog.BY_KEY[key])


def rating(doc, guid):
    return own_values(doc.ifc.by_guid(guid), "Pset_WallCommon").get("AcousticRating")


class MassLaw(unittest.TestCase):

    def test_formula(self):
        self.assertIsNone(acoustics.mass_law(None))
        self.assertIsNone(acoustics.mass_law(0.0))
        self.assertAlmostEqual(acoustics.mass_law(360.0), 37.5 * math.log10(360.0) - 42.0)     # (15 cm of concrete)
        self.assertAlmostEqual(acoustics.mass_law(50.0), 16.6 * math.log10(50.0) + 5.0)
        last = 0.0
        for mass in (5, 20, 80, 149, 150, 151, 300, 600):                   # (heavier: never worse)
            now = acoustics.mass_law(float(mass))
            self.assertGreaterEqual(now, last, mass)
            last = now

    def test_texts(self):
        self.assertEqual(acoustics.label(45.8), "Rw ≈ 46 dB")
        self.assertTrue(acoustics.is_estimate("Rw ≈ 46 dB"))
        self.assertFalse(acoustics.is_estimate("Rw 46 dB"))
        self.assertEqual(acoustics.read("Rw 52 dB"), 52.0)
        self.assertEqual(acoustics.read("Rw (C; Ctr) = 54 (-1; -4) dB"), 54.0)
        self.assertEqual(acoustics.read("47,5"), 47.5)
        self.assertIsNone(acoustics.read("bom"))
        self.assertIsNone(acoustics.read(None))


class Elements(unittest.TestCase):

    def test_walls_by_their_mass(self):
        doc = Document()
        g20, g15, gd = wall(doc, "parede_alv_20"), wall(doc, "parede_alv_15", 3.0), wall(doc, "parede_dupla_xps", 6.0)
        e = doc.ifc.by_guid(g20)
        self.assertAlmostEqual(doc.ifc.surface_mass(e), 2 * 0.02 * 1900.0 + 0.16 * 900.0)       # (220 kg/m²)
        rw, how = doc.ifc.sound_reduction(e)
        self.assertEqual(how, "mass")
        self.assertEqual(rw, round(37.5 * math.log10(220.0) - 42.0))                            # (46 dB)
        self.assertEqual(rating(doc, g20), "Rw ≈ 46 dB")                    # (written by itself as it is drawn)
        self.assertLess(doc.ifc.sound_reduction(doc.ifc.by_guid(g15))[0], rw)
        self.assertGreater(doc.ifc.sound_reduction(doc.ifc.by_guid(gd))[0], rw)
        self.assertIn("AcousticRating", doc.ifc.auto_properties(e))
        row = next(r for r in doc.ifc.ifc_data(g20)[1] if r[0] == "AcousticRating")
        self.assertEqual((row[3], row[4]), ("Rw ≈ 46 dB", "auto"))
        self.assertEqual(doc.ifc.describe(g20)["sound"][:2], (46.0, "mass"))

    def test_slab(self):
        doc = Document()
        g = bim.add_slab(doc, np.array((0.0, 0.0, 0.0)), 5.0, 4.0,
                         catalog.BY_KEY["laje_15"])
        rw, how = doc.ifc.sound_reduction(doc.ifc.by_guid(g))
        self.assertEqual((rw, how), (float(round(37.5 * math.log10(360.0) - 42.0)), "mass"))    # (54 dB)
        self.assertEqual(own_values(doc.ifc.by_guid(g), "Pset_SlabCommon").get("AcousticRating"), "Rw ≈ 54 dB")

    def test_light_wall_of_the_catalogue(self):
        doc = Document()
        g = wall(doc, "parede_dry_10")
        e = doc.ifc.by_guid(g)
        self.assertLess(acoustics.mass_law(doc.ifc.surface_mass(e)), 35.0)  # (its mass alone: far too little)
        self.assertEqual(doc.ifc.sound_reduction(e), (44.0, "catalog"))
        self.assertEqual(rating(doc, g), "Rw ≈ 44 dB")

    def test_by_hand_is_kept(self):
        doc = Document()
        g = wall(doc, "parede_alv_20")
        bim.set_property(doc, g, "Pset_WallCommon", "AcousticRating", "Rw 52 dB")
        self.assertEqual(rating(doc, g), "Rw 52 dB")
        self.assertEqual(doc.ifc.sound_reduction(doc.ifc.by_guid(g)), (52.0, "manual"))
        doc.ifc.fill_ifc_data([g])
        self.assertEqual(rating(doc, g), "Rw 52 dB")                        # (another change: still the hand's)
        # a value written before the program estimated anything (no mark of the hand on it): kept too
        doc.ifc.mark_manual(g, "Pset_WallCommon", "AcousticRating", False)
        doc.ifc.fill_ifc_data([g])
        self.assertEqual(rating(doc, g), "Rw 52 dB")
        self.assertNotIn("AcousticRating", doc.ifc.auto_properties(doc.ifc.by_guid(g)))

    def test_the_types_value(self):
        doc = Document()
        g = wall(doc, "parede_alv_20")
        e = doc.ifc.by_guid(g)
        type_ = next(rel.RelatingType for rel in e.IsTypedBy)
        doc.ifc.set_type_property(type_, "Pset_WallCommon", "AcousticRating", "Rw 49 dB")
        doc.ifc.fill_ifc_data([g])
        self.assertIsNone(rating(doc, g))                                   # (the estimate gives way to the type's)
        self.assertEqual(doc.ifc.sound_reduction(e), (49.0, "type"))
        row = next(r for r in doc.ifc.ifc_data(g)[1] if r[0] == "AcousticRating")
        self.assertEqual((row[3], row[4]), ("Rw 49 dB", "type"))

    def test_changes_with_the_type(self):
        doc = Document()
        g = wall(doc, "parede_alv_15")
        before = rating(doc, g)
        bim.set_type(doc, g, catalog.BY_KEY["parede_betao_20"])
        self.assertNotEqual(rating(doc, g), before)
        self.assertEqual(rating(doc, g), acoustics.label(37.5 * math.log10(480.0) - 42.0))

    def test_measure_of_the_verifier(self):
        from arqbim.verify import check, measures
        doc = Document()
        g = wall(doc, "parede_alv_20")

        class Ctx:
            pass
        ctx = Ctx()
        ctx.doc = doc
        self.assertEqual(measures.sound_rw(ctx, g), 46.0)
        self.assertEqual(check.number(46.0, "dB"), "46 dB")
        self.assertIn("rw", measures.MEASURES["wall"])


class Separations(unittest.TestCase):
    """0.620: what the RRAE asks of each wall and slab, by the rooms on its sides — two flats and a shop in a row."""

    def _row(self):
        doc = Document()
        spec = catalog.BY_KEY["parede_alv_20"]
        corners = [np.array(p) for p in ((0.0, 0, 0), (12.0, 0, 0), (12.0, 6, 0), (0.0, 6, 0))]
        loop = bim.add_wall_loop(doc, corners, spec)
        return doc, spec, loop

    def _upright(self, doc, loop, x):
        """The loop's wall along Y at this x."""
        return next(g for g in loop if all(abs(p[0] - x) < 0.2 for p in doc.ifc.wall_axis(g)[:2]))

    def test_walls(self):
        from arqbim.model import graphic_rules, sound_separations
        doc, spec, loop = self._row()
        before = sound_separations.classify(doc)
        self.assertTrue(all(before[g] == "facade" for g in loop))           # (no rooms: by IsExternal)
        first = bim.add_wall(doc, np.array((4.0, 0, 0)), np.array((4.0, 6, 0)), spec)
        second = bim.add_wall(doc, np.array((8.0, 0, 0)), np.array((8.0, 6, 0)), spec)
        bim.add_room(doc, (2.0, 3.0), "Sala")
        bim.add_room(doc, (6.0, 3.0), "Quarto")
        third = bim.add_room(doc, (10.0, 3.0), "Loja")
        bim.set_room_use(doc, [third], "comercio")
        found = sound_separations.classify(doc)
        self.assertEqual(found[first], "dwellings")                         # (no door between them: two dwellings)
        self.assertEqual(found[second], "commerce")
        self.assertEqual(found[self._upright(doc, loop, 0.0)], "facade")
        self.assertIsNone(found[self._upright(doc, loop, 12.0)])            # (the shop's own wall to the street)
        bim.set_room_use(doc, [third], "comum")
        self.assertEqual(sound_separations.classify(doc)[second], "common")
        bim.set_room_use(doc, [third], "garagem")
        self.assertEqual(sound_separations.classify(doc)[second], "garage")  # (a building of two dwellings)
        bim.set_room_use(doc, [third], "instalacao_sanitaria")              # (a third dwelling's bathroom)
        self.assertEqual(sound_separations.classify(doc)[second], "dwellings")
        lines = graphic_rules.legend(found, graphic_rules.SOUND)
        self.assertEqual([c for _l, c, _g in lines][:3], ["#b07aa1", "#e15759", "#4e79a7"])
        self.assertIn("58 dB", lines[0][0])
        self.assertIn("50 dB", lines[1][0])
        self.assertIn(graphic_rules.SOUND, graphic_rules.RULES)

    def test_within_a_dwelling(self):
        from arqbim.model import sound_separations
        doc, spec, loop = self._row()
        inner = bim.add_wall(doc, np.array((6.0, 0, 0)), np.array((6.0, 6, 0)), spec)
        bim.add_room(doc, (3.0, 3.0), "Sala")
        garage = bim.add_room(doc, (9.0, 3.0), "Garagem")
        bim.set_room_use(doc, [garage], "garagem")
        found = sound_separations.classify(doc)
        self.assertIsNone(found[inner])                                     # (a house's own garage: nothing asked)
        self.assertEqual(found[self._upright(doc, loop, 0.0)], "facade")

    def test_slab_between_storeys(self):
        from arqbim.model import sound_separations
        doc, spec, loop = self._row()
        bim.add_wall(doc, np.array((8.0, 0, 0)), np.array((8.0, 6, 0)), spec)
        bim.add_room(doc, (4.0, 3.0), "Sala")
        shop = bim.add_room(doc, (10.0, 3.0), "Loja")
        bim.set_room_use(doc, [shop], "comercio")
        ground = bim.add_slab(doc, np.array((0.0, 0.0, 0.0)), 12.0, 6.0, catalog.BY_KEY["laje_15"])
        upper = bim.add_storey(doc, "Piso 1", 3.0)
        corners = [np.array(p) for p in ((8.0, 0, 3.0), (12.0, 0, 3.0), (12.0, 6, 3.0), (8.0, 6, 3.0))]
        bim.add_wall_loop(doc, corners, spec, storey=upper)
        bim.add_room(doc, (10.0, 3.0), "Quarto", storey=upper)
        floor = bim.add_slab(doc, np.array((0.0, 0.0, 3.0)), 12.0, 6.0, catalog.BY_KEY["laje_15"], storey=upper)
        found = sound_separations.classify(doc)
        self.assertIsNone(found[ground])                                    # (on the ground)
        self.assertEqual(found[floor], "commerce")                          # (a bedroom over the shop)

    def test_on_paper(self):
        from arqbim.model import drawings, graphic_rules
        from arqbim.model import view_templates as templates_model
        doc, spec, _loop = self._row()
        bim.add_wall(doc, np.array((6.0, 0, 0)), np.array((6.0, 6, 0)), spec)
        bim.add_room(doc, (3.0, 3.0), "Sala")
        bim.add_room(doc, (9.0, 3.0), "Quarto")
        storey = doc.active_storey
        tpl = templates_model.ViewTemplate("Acústica", rule=graphic_rules.SOUND)
        doc.templates = [tpl]
        doc.view_templates = {("plan", storey): tpl.uid}
        keys = {h for _r, h in drawings.plan(doc, storey, "Acústica").fills}
        self.assertIn("colour:#e15759", keys)                               # (between the two dwellings)
        self.assertIn("colour:#4e79a7", keys)                               # (the façades)


class BetweenRooms(unittest.TestCase):
    """0.621: the DnT,w between rooms against the RRAE's least, in the Verifier — two flats in a row: a 20 cm masonry
    wall between them falls short; «Corrigir»: the catalogue's double wall with wool; a value written by hand counts."""

    def _flats(self, key="parede_alv_20", third=None):
        doc = Document()
        spec = catalog.BY_KEY[key]
        corners = [np.array(p) for p in ((0.0, 0, 0), (12.0, 0, 0), (12.0, 6, 0), (0.0, 6, 0))]
        bim.add_wall_loop(doc, corners, catalog.BY_KEY["parede_alv_20"])
        first = bim.add_wall(doc, np.array((4.0, 0, 0)), np.array((4.0, 6, 0)), spec)
        second = bim.add_wall(doc, np.array((8.0, 0, 0)), np.array((8.0, 6, 0)), spec)
        bim.add_room(doc, (2.0, 3.0), "Sala")
        bim.add_room(doc, (6.0, 3.0), "Quarto")
        room = bim.add_room(doc, (10.0, 3.0), "Sala" if third is None else "Loja")
        if third is not None:
            bim.set_room_use(doc, [room], third)
        return doc, first, second

    def _findings(self, doc):
        from arqbim.verify import check, project
        s = dict(project.settings(doc))
        s.update(country="PT")
        doc.ifc.set_verify_settings(s)
        result = check.check(doc, project.settings(doc), force=True)
        return [f for f in result.findings if f.rule.pack == "PT-RRAE" and f.rule.measure == "dntw"]

    def test_formula(self):
        self.assertAlmostEqual(acoustics.dntw(50.0), 50.0 - acoustics.FLANKING)
        self.assertAlmostEqual(acoustics.dntw(50.0, 30.0, 10.0), 50.0 - acoustics.FLANKING + 10 * math.log10(0.96))
        self.assertIsNone(acoustics.dntw(None, 30.0, 10.0))
        self.assertAlmostEqual(acoustics.dntw(acoustics.rw_needed(50.0, 30.0, 10.0), 30.0, 10.0), 50.0)
        self.assertTrue(acoustics.absorbent("Lã mineral"))
        self.assertTrue(acoustics.absorbent("Rock wool"))
        self.assertFalse(acoustics.absorbent("Poliestireno extrudido (XPS)"))
        self.assertFalse(acoustics.absorbent("Vidro"))

    def test_double_wall_with_wool(self):
        from arqbim.verify import fixes
        doc = Document()
        g = wall(doc, "parede_dupla_la")
        gx = wall(doc, "parede_dupla_xps", 3.0)
        mass = 2 * 0.015 * 1900.0 + 2 * 0.15 * 900.0 + 0.04 * 40.0
        expected = float(round(37.5 * math.log10(mass) - 42.0 + acoustics.CAVITY_BONUS))
        self.assertEqual(doc.ifc.sound_reduction(doc.ifc.by_guid(g)), (expected, "mass"))       # (54 dB)
        self.assertEqual(doc.ifc.sound_reduction(doc.ifc.by_guid(gx))[0], 51.0)                 # (rigid foam: its mass)
        for key in ("parede_dupla_la", "parede_dupla_xps", "parede_alv_20", "parede_dry_10", "parede_betao_20"):
            drawn = doc.ifc.sound_reduction(doc.ifc.by_guid(wall(doc, key, 9.0)))[0]
            self.assertEqual(fixes.spec_rw(catalog.BY_KEY[key]), drawn, key)   # (the type's, as its walls')

    def test_between_dwellings(self):
        from arqbim.model import sound_separations
        from arqbim.verify import fixes
        doc, first, second = self._flats()
        found = {f.subject.id: f for f in self._findings(doc)}
        self.assertEqual(set(found), {first, second})                       # (three dwellings: two walls between)
        f = found[first]
        self.assertEqual((f.rule.id, f.status, f.limit), ("PT-RRAE-DnTw-fogos-parede", "fail", 50.0))
        read = sound_separations.read(doc)[first]
        self.assertEqual({kind for kind, _r, _s in read}, {"dwellings"})
        self.assertEqual(len(read), 2)                                      # (a room protected on each side)
        shared = read[0][2]
        self.assertAlmostEqual(shared, 6.0 * doc.ifc.wall_params(first)[1], delta=1.0)
        self.assertAlmostEqual(f.value, 46.0 - acoustics.FLANKING, delta=1.5)
        words, do = fixes.fix_for(doc, f)
        self.assertIn("lã mineral", words)
        do()
        after = {x.subject.id: x for x in self._findings(doc)}
        self.assertEqual(after[first].status, "ok")
        self.assertEqual(after[second].status, "fail")
        # a tested value written by hand on the other wall: it counts
        bim.set_property(doc, second, "Pset_WallCommon", "AcousticRating", "Rw 58 dB")
        self.assertEqual({x.subject.id: x for x in self._findings(doc)}[second].status, "ok")

    def test_shop_and_demolition(self):
        doc, first, second = self._flats("parede_dupla_la", third="comercio")
        found = {f.subject.id: f for f in self._findings(doc)}
        self.assertEqual((found[first].rule.id, found[first].status), ("PT-RRAE-DnTw-fogos-parede", "ok"))
        self.assertEqual((found[second].rule.id, found[second].status, found[second].limit),
                         ("PT-RRAE-DnTw-comercio-parede", "fail", 58.0))
        bim.set_status(doc, [second], "DEMOLISH")
        self.assertNotIn(second, {f.subject.id for f in self._findings(doc)})

    def test_one_dwelling_asks_nothing(self):
        doc = Document()
        spec = catalog.BY_KEY["parede_alv_20"]
        corners = [np.array(p) for p in ((0.0, 0, 0), (8.0, 0, 0), (8.0, 6, 0), (0.0, 6, 0))]
        bim.add_wall_loop(doc, corners, spec)
        inner = bim.add_wall(doc, np.array((4.0, 0, 0)), np.array((4.0, 6, 0)), spec)
        bim.add_room(doc, (2.0, 3.0), "Sala")
        self.assertEqual(self._findings(doc), [])

    def test_required_from_the_pack(self):
        from arqbim.model import sound_separations
        from arqbim.verify import rules
        asked = sound_separations.required()
        self.assertEqual((asked["dwellings"], asked["common"], asked["garage"], asked["commerce"]), (50, 48, 50, 58))
        pack = rules.find("PT-RRAE")
        self.assertEqual(len(pack.rules), 11)
        self.assertTrue(all(not getattr(r, "confirmed", False) for r in pack.rules))            # (to confirm)
        for rule in (r for r in pack.rules if r.measure == "dntw"):         # (the defaults: the pack's own)
            self.assertEqual(sound_separations.REQUIRED[rule.where["separacao"]], rule.limit["min"])


class Facade(unittest.TestCase):
    """0.622: the façade's D2m,nT,w of a bedroom or living room — its outer walls and their windows together, by the
    area of each — against the RRAE's least for the zone chosen."""

    def _house(self, name="Sala"):
        doc = Document()
        spec = catalog.BY_KEY["parede_alv_20"]
        corners = [np.array(p) for p in ((0.0, 0, 0), (5.0, 0, 0), (5.0, 4, 0), (0.0, 4, 0))]
        loop = bim.add_wall_loop(doc, corners, spec)
        room = bim.add_room(doc, (2.5, 2.0), name)
        south = next(g for g in loop if all(abs(p[1]) < 0.2 for p in doc.ifc.wall_axis(g)[:2]))
        return doc, loop, room, south

    def _findings(self, doc, zone=""):
        from arqbim.verify import check, project
        s = dict(project.settings(doc))
        s.update(country="PT", acoustic_zone=zone)
        doc.ifc.set_verify_settings(s)
        result = check.check(doc, project.settings(doc), force=True)
        return [f for f in result.findings if f.rule.id == "PT-RRAE-D2m-fachada"]

    def _ctx(self, doc):
        from arqbim.verify import measures, project, reader
        return measures.Context(doc, reader.read(doc), project.settings(doc))

    def test_formulas(self):
        self.assertEqual(acoustics.window_rw(0.006), 27.0)
        self.assertEqual(acoustics.window_rw(0.024), 31.0)
        self.assertEqual(acoustics.window_rw(0.040), 34.0)
        self.assertIsNone(acoustics.window_rw(0.0))
        self.assertAlmostEqual(acoustics.composite([(10.0, 46.0)]), 46.0)
        both = acoustics.composite([(9.0, 46.0), (1.0, 31.0)])
        self.assertAlmostEqual(both, -10 * math.log10(0.9 * 10 ** -4.6 + 0.1 * 10 ** -3.1))
        self.assertTrue(31.0 < both < 46.0)                                 # (the window rules)
        self.assertIsNone(acoustics.composite([(9.0, 46.0), (1.0, None)]))
        self.assertIsNone(acoustics.composite([]))
        self.assertAlmostEqual(acoustics.d2mntw(40.0, 45.0, 15.0), 40.0)    # (V = 3 S: nothing added)
        self.assertAlmostEqual(acoustics.d2mntw(40.0), 40.0)

    def test_window_by_its_glass(self):
        doc, _loop, _room, south = self._house()
        win = bim.add_opening(doc, south, catalog.OPENING_BY_KEY["janela_120"], bim.wall_frame(doc, south), 2.0, 1)
        e = doc.ifc.by_guid(win)
        self.assertEqual(doc.ifc.sound_reduction(e), (31.0, "glass"))       # (double glazing)
        self.assertEqual(own_values(e, "Pset_WindowCommon").get("AcousticRating"), "Rw ≈ 31 dB")
        bim.set_property(doc, win, "Pset_WindowCommon", "AcousticRating", "Rw 36 dB")
        self.assertEqual(doc.ifc.sound_reduction(e), (36.0, "manual"))
        door = bim.add_opening(doc, south, catalog.OPENING_BY_KEY["porta_80"], bim.wall_frame(doc, south), 3.8, 1)
        self.assertEqual(doc.ifc.sound_reduction(doc.ifc.by_guid(door)), (acoustics.DOOR_RW, "door"))
        self.assertEqual(doc.ifc.describe(win)["sound"][:2], (36.0, "manual"))

    def test_room_with_a_window(self):
        from arqbim.verify import measures
        doc, loop, room, south = self._house()
        ctx = self._ctx(doc)
        parts = measures.facade_parts(ctx, room)
        self.assertEqual(len(parts), 4)                                     # (four outer walls, no window yet)
        self.assertTrue(all(rw == 46.0 for _a, rw in parts))
        gross = sum(a for a, _rw in parts)
        self.assertAlmostEqual(gross, 2 * (5.0 + 4.0) * doc.ifc.wall_params(south)[1], delta=4.0)
        plain = measures.facade_d2m(ctx, room)
        win = bim.add_opening(doc, south, catalog.OPENING_BY_KEY["janela_120"], bim.wall_frame(doc, south), 2.0, 1)
        ctx = self._ctx(doc)
        parts = measures.facade_parts(ctx, room)
        self.assertEqual(len(parts), 5)
        self.assertIn((1.2 * 1.2, 31.0), [(round(a, 4), rw) for a, rw in parts])
        self.assertAlmostEqual(sum(a for a, _rw in parts), gross, delta=0.05)   # (the window out of its wall)
        with_window = measures.facade_d2m(ctx, room)
        self.assertLess(with_window, plain - 1.0)                           # (the window rules)
        found = self._findings(doc)
        self.assertEqual(len(found), 1)
        self.assertEqual((found[0].subject.id, found[0].status, found[0].limit), (room, "ok", 33.0))
        self.assertAlmostEqual(found[0].value, with_window, places=1)
        # a poor window (its tested value written by hand): short in a mixed zone and in a sensitive one
        bim.set_property(doc, win, "Pset_WindowCommon", "AcousticRating", "Rw 15 dB")
        self.assertEqual(self._findings(doc)[0].status, "fail")
        sensitive = self._findings(doc, "sensivel")[0]
        self.assertEqual((sensitive.limit, sensitive.status), (28.0, "fail"))
        bim.set_property(doc, win, "Pset_WindowCommon", "AcousticRating", "Rw 22 dB")
        self.assertEqual(self._findings(doc, "sensivel")[0].status, "ok")
        self.assertEqual(self._findings(doc, "mista")[0].status, "fail")

    def test_only_bedrooms_and_living_rooms(self):
        doc, _loop, _room, _south = self._house("Instalação sanitária")
        self.assertEqual(self._findings(doc), [])

    def test_required_in_the_legend(self):
        from arqbim.model import graphic_rules, sound_separations
        asked = sound_separations.required()
        self.assertEqual((asked["facade"], asked["facade_sensitive"]), (33, 28))
        label = graphic_rules.value_label("facade", graphic_rules.SOUND)
        self.assertIn("33 dB", label)
        self.assertIn("28 dB", label)


class Footsteps(unittest.TestCase):
    """0.623: the impact sound under a floor — a living room of one dwelling over a bedroom of another: a bare 15 cm
    concrete slab lets far too much through; a floating floor in the room above: within the RRAE's 60 dB."""

    def _stacked(self, above="Sala", use=None):
        doc = Document()
        spec = catalog.BY_KEY["parede_alv_20"]
        corners = [(0.0, 0.0), (6.0, 0.0), (6.0, 5.0), (0.0, 5.0)]
        bim.add_wall_loop(doc, [np.array((x, y, 0.0)) for x, y in corners], spec)
        under = bim.add_room(doc, (3.0, 2.5), "Quarto")
        upper = bim.add_storey(doc, "Piso 1", 3.0)
        bim.add_wall_loop(doc, [np.array((x, y, 3.0)) for x, y in corners], spec, storey=upper)
        over = bim.add_room(doc, (3.0, 2.5), above, storey=upper)
        if use is not None:
            bim.set_room_use(doc, [over], use)
        floor = bim.add_slab(doc, np.array((0.0, 0.0, 3.0)), 6.0, 5.0, catalog.BY_KEY["laje_15"], storey=upper)
        bim.set_room_dwelling(doc, [under], "Fogo A")
        if use is None:
            bim.set_room_dwelling(doc, [over], "Fogo B")
        return doc, floor, under, over

    def _findings(self, doc):
        from arqbim.verify import check, project
        s = dict(project.settings(doc))
        s.update(country="PT")
        doc.ifc.set_verify_settings(s)
        result = check.check(doc, project.settings(doc), force=True)
        return [f for f in result.findings if f.rule.measure == "lntw"]

    def test_formulas(self):
        self.assertAlmostEqual(acoustics.impact_bare(360.0), 164.0 - 35.0 * math.log10(360.0))      # (74,5 dB)
        self.assertIsNone(acoustics.impact_bare(0.0))
        self.assertEqual(acoustics.impact_improvement(["Betão", "Porcelânico"]), 0.0)
        self.assertEqual(acoustics.impact_improvement(["Soalho flutuante"]), 17.0)
        self.assertEqual(acoustics.impact_improvement(["Betonilha", "Manta acústica 5 mm"]), 22.0)
        self.assertEqual(acoustics.impact_improvement(["alcatifa_placas"]), 22.0)
        self.assertEqual(acoustics.impact_improvement(["Vinílico em réguas", "Cortiça"]), 15.0)   # (the best)
        bare = acoustics.lntw(360.0, 0.0, 1.0 / 0.032)                       # (0,032 V = 1: nothing for the room)
        self.assertAlmostEqual(bare, acoustics.impact_bare(360.0) + acoustics.IMPACT_FLANKING)
        self.assertLess(acoustics.lntw(360.0, 0.0, 60.0), bare)             # (a bigger room: quieter)
        self.assertAlmostEqual(acoustics.lntw(360.0, 22.0, 60.0), acoustics.lntw(360.0, 0.0, 60.0) - 22.0)
        self.assertIsNone(acoustics.lntw(None))

    def test_one_dwelling_over_another(self):
        from arqbim.model import sound_separations
        doc, floor, under, over = self._stacked()
        steps = sound_separations.impact(doc)
        self.assertEqual(list(steps), [floor])
        kind, protected, source, shared = steps[floor][0]
        self.assertEqual((kind, protected, source), ("dwellings", under, over))
        self.assertAlmostEqual(shared, 5.8 * 4.8, delta=0.5)
        found = self._findings(doc)
        self.assertEqual([(f.rule.id, f.subject.id, f.status, f.limit) for f in found],
                         [("PT-RRAE-LnTw-fogos", floor, "fail", 60.0)])
        self.assertGreater(found[0].value, 68.0)                            # (a bare slab: about 72 dB)
        bim.set_room(doc, over, finishes={"FloorCovering": "Soalho flutuante de carvalho"})
        after = self._findings(doc)
        self.assertEqual(after[0].status, "ok")
        self.assertAlmostEqual(after[0].value, found[0].value - 17.0, places=1)

    def test_shop_over_a_bedroom(self):
        doc, floor, _under, over = self._stacked("Loja", "comercio")
        found = self._findings(doc)
        self.assertEqual([(f.rule.id, f.status, f.limit) for f in found], [("PT-RRAE-LnTw-comercio", "fail", 50.0)])
        bim.set_room(doc, over, finishes={"FloorCovering": "Betonilha flutuante sobre manta acústica"})
        self.assertLess(self._findings(doc)[0].value, found[0].value - 20.0)

    def test_same_dwelling_and_roof(self):
        doc, floor, under, over = self._stacked()
        bim.set_room_dwelling(doc, [over], "Fogo A")                       # (a duplex: its own footsteps)
        self.assertEqual(self._findings(doc), [])
        from arqbim.model import sound_separations
        self.assertEqual(sound_separations.impact(doc), {})


class Sheet(unittest.TestCase):
    """0.623: the acoustic sheet as a table — a line for each thing the RRAE asks, with the Verifier's own numbers."""

    def test_table(self):
        from arqbim.model import schedules, sound_table
        doc, first, second = BetweenRooms()._flats(third="comercio")
        found = schedules.rows(doc, "sound")
        self.assertIs(found, sound_table.rows(doc))                         # (kept until the document changes)
        self.assertEqual(schedules.counts(doc)["sound"], len(found))
        self.assertIn("sound", schedules.ORDER)
        by = {}
        for r in found:
            by.setdefault(r["index"], []).append(r)
        self.assertEqual(len(by["DnT,w"]), 3)                               # (two rooms by the first wall, one by the second)
        between = [r for r in by["DnT,w"] if r["guid"] == first]
        self.assertEqual({r["required_db"] for r in between}, {"≥ 50 dB"})
        self.assertTrue(all(r["rw"] == 46.0 and r["status"] == "Não cumpre" for r in between))
        shop = next(r for r in by["DnT,w"] if r["guid"] == second)
        self.assertEqual((shop["required_db"], shop["separation"]), ("≥ 58 dB", "Sons aéreos: com comércio ou serviços"))
        self.assertEqual(len(by["D2m,nT,w"]), 2)                            # (the two flats' rooms; not the shop)
        self.assertTrue(all(r["status"] == "Cumpre" and r["required_db"] == "≥ 33 dB" for r in by["D2m,nT,w"]))
        self.assertEqual(schedules.UNITS["value_db"].format(found[0]["value_db"])[-2:], "dB")
        bim.set_property(doc, first, "Pset_WallCommon", "AcousticRating", "Rw 60 dB")
        again = schedules.rows(doc, "sound")
        self.assertIsNot(again, found)
        self.assertTrue(all(r["status"] == "Cumpre" for r in again if r["guid"] == first))

    def test_footsteps_in_the_table(self):
        from arqbim.model import schedules
        doc, floor, under, _over = Footsteps()._stacked()
        found = [r for r in schedules.rows(doc, "sound") if r["index"] == "L'nT,w"]
        self.assertEqual(len(found), 1)
        self.assertEqual((found[0]["guid"], found[0]["required_db"], found[0]["status"]), (floor, "≤ 60 dB", "Não cumpre"))
        self.assertIn("Quarto", found[0]["protected"])

    def test_sensitive_zone(self):
        from arqbim.model import schedules
        from arqbim.verify import project
        doc, _first, _second = BetweenRooms()._flats()
        s = dict(project.settings(doc))
        s.update(country="PT", acoustic_zone="sensivel")
        doc.ifc.set_verify_settings(s)
        doc.revision = getattr(doc, "revision", 0) + 1
        facades = [r for r in schedules.rows(doc, "sound") if r["index"] == "D2m,nT,w"]
        self.assertTrue(facades and all(r["required_db"] == "≥ 28 dB" for r in facades))

    def test_empty(self):
        from arqbim.model import schedules
        doc = Document()
        self.assertEqual(schedules.rows(doc, "sound"), [])
        wall(doc, "parede_alv_20")
        self.assertEqual(schedules.rows(doc, "sound"), [])                  # (no rooms: nothing known)


if __name__ == "__main__":
    unittest.main()
