"""0.738 — AutoCoordination (docs/ARQSYNTH_AUTOCOORDINATION.md, step 1): one list of what no longer goes with the model, and
«Atualizar o que é seguro». Each module is asked by its own check; one with nothing in the project is not there; one that
cannot be read is said so, never «em dia». What is brought up to date is one undo step, run twice it does nothing, and the
furniture, the structure, the networks, what is locked, approved or issued stay as they are."""

import os
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

from arqbim import i18n  # noqa: E402
from arqbim.core.automation import flow as flows  # noqa: E402
from arqbim.core.automation import native  # noqa: E402
from arqbim.core.coordination import levels as lv  # noqa: E402
from arqbim.core.coordination.texts import STRINGS  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import automation, bim, commands, coordination, finish, techdoc  # noqa: E402
from arqbim.model import visual_schedule as vs  # noqa: E402
from arqbim.model.document import Document  # noqa: E402
from arqbim.model.sheets import Placed  # noqa: E402

KEYS = ("o_que_esta_desatualizado", "atualizar_o_seguro", "dependencias_do_elemento", "impacto_de_mudar")


def run(doc, command, params=None, **more):
    result = commands.run(doc, command, params or {}, **more)
    assert result.ok, result.message
    return result


def pending(doc, *modules):
    return run(doc, "doc.coord.pending", {"modules": list(modules)} if modules else {}).data


def rows(data, module=None):
    return [(r["module"], r["level"], r["code"]) for r in data["rows"] if module is None or r["module"] == module]


class Base(unittest.TestCase):
    def setUp(self):
        i18n.set_language("pt")


class Empty(Base):
    def test_a_project_with_nothing_of_it(self):
        doc = Document()
        data = pending(doc)
        self.assertEqual((data["rows"], data["modules"]), ([], {}))
        self.assertIn("ainda não tem", data["words"])
        mark = doc.undo_mark()
        self.assertEqual(run(doc, "doc.coord.update").data["updated"], [])
        self.assertEqual(doc.undo_mark(), mark)

    def test_one_that_cannot_be_read_is_never_up_to_date(self):
        doc = Document()

        def fails(_doc):
            raise RuntimeError("avaria")
        with mock.patch.dict(coordination.READERS, {"finishes": fails}), self.assertLogs("arqbim", "ERROR"):
            data = pending(doc)
        self.assertEqual(rows(data), [("finishes", "unknown", "failed")])
        self.assertEqual(data["modules"], {"finishes": "unread"})
        self.assertNotIn("Em dia:", "\n".join(data["lines"]))
        self.assertIn("avaria", "\n".join(data["lines"]))


class Finishes(Base):
    def setUp(self):
        super().setUp()
        from test_finish_doc import room_of
        self.doc, self.room, self.walls = room_of(3.2, 2.6, "Casa de banho")
        run(self.doc, "doc.furnish.rooms", {"bath": "duche"})

    def test_the_equipment_changed(self):
        doc = self.doc
        run(doc, "doc.finish.rooms")
        self.assertEqual(pending(doc)["modules"]["finishes"], "current")
        held = next(m.guid for m in finish.existing(doc)[self.room] if m.stamp["role"] == "ceiling")
        run(doc, "doc.finish.lock", {"elements": [held]})
        run(doc, "doc.furnish.rooms", {"bath": "banheira"})     # (a bath where the tray was: other walls)
        data = pending(doc, "finishes")
        self.assertIn(("finishes", "safe", "stale"), rows(data))
        self.assertEqual(data["rows"][0]["elements"], [self.room])
        mark = doc.undo_mark()
        done = run(doc, "doc.coord.update")
        self.assertEqual((done.data["updated"], doc.undo_mark()), (["finishes"], mark + 1))
        self.assertTrue(done.created or done.changed or done.removed)
        self.assertIsNotNone(doc.ifc.by_guid(held))                     # (the locked one stays)
        self.assertNotIn("safe", [r[1] for r in rows(pending(doc, "finishes"))])
        again = run(doc, "doc.coord.update")
        self.assertEqual((again.data["updated"], doc.undo_mark()), ([], mark + 1))
        doc.undo()
        self.assertIn(("finishes", "safe", "stale"), rows(pending(doc, "finishes")))


class Many(Base):
    def test_a_building_of_many_rooms_is_a_short_list(self):
        """(200 rooms out of date: the first ones told, the rest in one row — and all of them brought up to date.)"""
        doc = Document()
        found = {"rooms": [{"room": "r%d" % k, "name": "Quarto", "state": "stale", "new": 1, "gone": 0, "changed": 0}
                           for k in range(200)], "issues": []}
        with mock.patch.object(finish, "existing", lambda d: {"r0": [1]}), \
                mock.patch.object(coordination, "_ask", lambda d, c, p=None: found):
            made = coordination._finishes(doc)
        self.assertEqual(len(made), coordination.EACH + 1)
        self.assertEqual(len([g for r in made for g in r.elements]), 200)
        self.assertEqual({r.level for r in made}, {lv.SAFE})


class Dimensions(Base):
    def test_the_outside_ones(self):
        from test_coordination_dims import house, window
        doc, walls = house()
        run(doc, "doc.dimensions.exterior")
        self.assertEqual(pending(doc)["modules"], {"dimensions": "current"})
        window(doc, walls[0])
        data = pending(doc)
        self.assertEqual(rows(data), [("dimensions", "safe", "exterior")])
        mark = doc.undo_mark()
        done = run(doc, "doc.coord.update")
        self.assertEqual((done.data["updated"], done.data["rows"], doc.undo_mark()), (["dimensions"], [], mark + 1))
        self.assertEqual(pending(doc)["modules"], {"dimensions": "current"})


class Said(Base):
    """What is told and left alone: furniture, structure, networks."""

    def test_furniture_in_a_doors_way(self):
        from test_furnish_doc import bedroom
        doc, _room, _door, _window, _walls = bedroom()
        bim.add_loose(doc, "cama_casal", np.array((0.95, 1.2, 0.0)), 0.0)
        data = pending(doc)
        self.assertEqual(rows(data), [("furniture", "conflict", "room")])     # (one row for the room)
        self.assertIn("porta", data["rows"][0]["text"])
        self.assertIn("Quarto", data["rows"][0]["place"])
        self.assertTrue(all(r["solve"] == "verificar_mobiliario" for r in data["rows"]))
        self.assertIn("Conflitos", data["lines"][0])
        mark = doc.undo_mark()
        done = run(doc, "doc.coord.update")
        self.assertEqual((done.data["updated"], doc.undo_mark()), ([], mark))
        self.assertIn("conflitos", done.data["words"])

    def test_the_structure_when_the_architecture_changes(self):
        from test_autostructure_doc import beams, columns, house
        from test_coordination_dims import shift
        doc, _outer, inner = house()
        run(doc, "doc.structure.generate")
        self.assertNotIn("stale", [r[2] for r in rows(pending(doc), "structure")])
        shift(doc, inner, 1.5)
        self.assertIn(("structure", "review", "stale"), rows(pending(doc)))
        before = columns(doc), beams(doc)
        done = run(doc, "doc.coord.update")
        self.assertNotIn("structure", done.data["updated"])
        self.assertEqual((columns(doc), beams(doc)), before)
        self.assertIn(("structure", "review", "stale"), rows(done.data))

    def test_the_networks(self):
        from test_mep_doc import bathroom
        doc, _fixtures = bathroom()
        data = pending(doc)
        self.assertIn("networks", data["modules"])
        pipes = [o.id for o in doc.objects.values() if o.ifc_class == "IfcPipeSegment"]
        bim.delete(doc, pipes[:1])
        after = pending(doc, "networks")
        self.assertTrue(after["rows"])
        self.assertTrue(all(r["level"] in ("conflict", "review", "unknown") for r in after["rows"]))
        # (nobody said the supply's pressure: the diameters cannot be told as checked)
        self.assertIn(("networks", "unknown", "pending"), rows(data))
        self.assertIn("Não foi possível verificar", "\n".join(data["lines"]))
        self.assertEqual(run(doc, "doc.coord.update").data["updated"], [])


class Services(Base):
    """The installations the program generated: a change in the building says which are behind and what updates them."""

    def test_a_wc_moved(self):
        from test_mep_update import SIDES, fixture, move, pipes
        from test_mep_water import house
        doc = house()
        self.assertNotIn("services", pending(doc)["modules"])           # (nothing generated: not asked)
        run(doc, "doc.mep.configure", {"pressure": 300, "power": "single"})
        run(doc, "doc.mep.water.generate", dict(SIDES))
        self.assertEqual(pending(doc, "services")["modules"], {"services": "current"})
        wc = fixture(doc, "wc")
        move(doc, [wc], 0.3)
        data = pending(doc, "services", "networks")
        row = next(r for r in data["rows"] if r["module"] == "services")
        self.assertEqual((row["level"], row["code"], row["solve"]), ("review", "stale", "atualizar_instalacoes"))
        self.assertIn(wc, row["elements"])
        self.assertIn("Águas e esgotos", row["text"])
        self.assertEqual({r["solve"] for r in data["rows"] if r["code"] == "apart"}, {"atualizar_instalacoes"})
        mark = doc.undo_mark()
        self.assertEqual(run(doc, "doc.coord.update").data["updated"], [])      # (said, never done)
        self.assertEqual(doc.undo_mark(), mark)
        run(doc, "doc.mep.update")
        self.assertEqual(pending(doc, "services")["modules"], {"services": "current"})
        # (on a locked network it is the architect's: said why)
        run(doc, "doc.mep.water.lock", {"elements": sorted(pipes(doc))})
        move(doc, [wc], -0.3)
        codes = [r[2] for r in rows(pending(doc), "services")]
        self.assertIn("locked", codes)

    def test_the_gas(self):
        from test_mep_gas import SAID, house
        doc = house()
        self.assertNotIn("gas", pending(doc)["modules"])                 # (an appliance alone is not a gas network)
        run(doc, "doc.mep.gas.generate", {"gas": "bottles"})
        self.assertIn(("gas", "unknown", "pending"), rows(pending(doc, "gas")))
        run(doc, "doc.mep.gas.generate", dict(SAID))
        data = pending(doc, "gas")
        self.assertNotIn("unknown", [r[1] for r in rows(data)])
        faults = run(doc, "doc.mep.gas.state").data["faults"]
        self.assertTrue(faults)                                         # (the kitchens of the example have no window)
        self.assertEqual(rows(data), [("gas", "review", "faults")])
        self.assertIn(str(len(faults)), data["rows"][0]["text"])
        self.assertEqual(data["rows"][0]["solve"], "estado_gas")

    def test_the_air_and_the_telecommunications(self):
        from test_mep_hvac import flat
        doc = flat()
        for command in ("doc.mep.electric.generate", "doc.mep.telecom.generate", "doc.mep.hvac.generate"):
            run(doc, command)
        data = pending(doc)
        for module in ("services", "electricity", "telecom", "hvac"):
            self.assertIn(module, data["modules"])
        self.assertNotIn("solar", data["modules"])
        self.assertNotIn("failed", [r["code"] for r in data["rows"]])

    def test_the_sun(self):
        from test_mep_solar import flat
        doc = flat()
        run(doc, "doc.mep.solar.generate", {"panels": 4})
        data = pending(doc, "solar")
        self.assertIn("solar", data["modules"])
        self.assertNotIn("failed", [r["code"] for r in data["rows"]])


class Documents(Base):
    def setUp(self):
        super().setUp()
        from test_techdoc_doc import house
        self.doc, self.outer, self.inner, self.window = house()
        run(self.doc, "doc.techdoc.configure", {"phase": "licenciamento"})

    def change(self):
        bim.set_type(self.doc, self.inner, catalog.BY_KEY["parede_alv_20"])

    def test_the_list_of_details(self):
        doc = self.doc
        run(doc, "doc.details.register")
        self.assertEqual(pending(doc)["modules"]["details"], "current")
        self.change()
        self.assertIn(("details", "safe", "stale"), rows(pending(doc)))
        mark = doc.undo_mark()
        done = run(doc, "doc.coord.update")
        self.assertEqual((done.data["updated"], doc.undo_mark()), (["details"], mark + 1))
        self.assertEqual(pending(doc)["modules"]["details"], "current")

    def test_one_approved_is_the_architects(self):
        doc = self.doc
        run(doc, "doc.details.register")
        st = techdoc.state(doc)["details"]
        touched = [k for k, e in st.items() if self.inner in (e.get("elements") or ())]
        self.assertTrue(touched)
        real = techdoc.state

        def approved(d):
            out = real(d)
            for k in touched:
                if k in out["details"]:
                    out["details"][k] = dict(out["details"][k], state="aprovado")
            return out
        self.change()
        with mock.patch.object(techdoc, "state", approved):
            data = pending(doc, "details")
            self.assertIn(("details", "review", "approved"), rows(data))
            self.assertNotIn("safe", [r[1] for r in rows(data)])
            self.assertEqual(run(doc, "doc.coord.update", {"modules": ["details"]}).data["updated"], [])

    def test_the_report_made_and_issued(self):
        doc = self.doc
        run(doc, "doc.spec.generate", {"document": "memoria_descritiva"})
        self.assertNotIn("stale", [r[2] for r in rows(pending(doc), "documents")])
        self.change()
        self.assertIn(("documents", "review", "stale"), rows(pending(doc)))
        run(doc, "doc.spec.generate", {"document": "memoria_descritiva"})
        run(doc, "doc.spec.issue", {"document": "memoria_descritiva"})
        bim.set_type(doc, self.inner, catalog.BY_KEY["parede_alv_15"])
        data = pending(doc)
        self.assertIn(("documents", "review", "issued"), rows(data))
        version = techdoc.state(doc)["documents"]["memoria_descritiva"]["version"]
        run(doc, "doc.coord.update")
        self.assertEqual(techdoc.state(doc)["documents"]["memoria_descritiva"]["version"], version)


class Maps(Base):
    def setUp(self):
        super().setUp()
        from visual_scene import scene
        self.doc, self.tops, self.rooms = scene()
        run(self.doc, "doc.visual.map", {"category": "bancada", "uses": ["sanitario"], "exclude_uses": ["cozinha"]})

    def change(self, width=1.0):
        bim.set_cabinet(self.doc, self.doc.ifc.worktop_hosts(self.tops["is5"])[0], width=width)

    def test_one_not_issued(self):
        doc = self.doc
        self.assertEqual(pending(doc)["modules"]["maps"], "current")
        self.change()
        self.assertEqual(rows(pending(doc), "maps"), [("maps", "safe", "bancada")])
        done = run(doc, "doc.coord.update", {"modules": ["maps"]})
        self.assertEqual(done.data["updated"], ["maps"])
        self.assertEqual(vs.outdated(doc, "bancada"), ([], [], []))

    def test_one_issued_stays_as_it_was_issued(self):
        doc = self.doc
        run(doc, "doc.visual.issue")
        self.change()
        self.assertEqual(rows(pending(doc), "maps"), [("maps", "review", "issued")])
        before = vs.state(doc)["maps"]["bancada"]
        self.assertEqual(run(doc, "doc.coord.update", {"modules": ["maps"]}).data["updated"], [])
        self.assertEqual(vs.state(doc)["maps"]["bancada"], before)

    def test_a_sheet_the_architect_put_something_on(self):
        doc = self.doc
        uid = vs.state(doc)["maps"]["bancada"]["sheets"]["BC-004"]
        sheet = next(s for s in doc.sheets if s.uid == uid)
        sheet.views.append(Placed("3d", "", 100.0, 100.0, 50.0))
        bim.delete(doc, [self.tops["is5"]])
        self.assertEqual([r[1] for r in rows(pending(doc), "maps")], ["review"])
        self.assertEqual(run(doc, "doc.coord.update", {"modules": ["maps"]}).data["updated"], [])
        self.assertTrue(any(s.uid == uid for s in doc.sheets))

    def test_a_sheet_with_a_view_that_is_gone(self):
        doc = self.doc
        self.assertEqual(pending(doc)["modules"]["sheets"], "current")
        doc.sheets[0].views.append(Placed("plan", "um-piso-que-nao-existe", 100.0, 100.0, 50.0))
        self.assertEqual(rows(pending(doc), "sheets"), [("sheets", "review", "lost")])


class All(Base):
    def test_if_one_fails_nothing_changes(self):
        from test_coordination_dims import house, window
        doc, walls = house()
        run(doc, "doc.dimensions.exterior")
        window(doc, walls[0])
        before, mark = list(doc.dimensions), doc.undo_mark()

        def fails(_doc, _rows, _context):
            raise commands.CommandError("failed", "avaria")
        with mock.patch.dict(coordination.SAFELY, {"maps": fails}), \
                mock.patch.dict(coordination.READERS, {"maps": lambda d: [lv.Row("maps", lv.SAFE, "x", "x")]}):
            result = commands.run(doc, "doc.coord.update", {})
        self.assertFalse(result.ok)
        self.assertEqual((doc.undo_mark(), len(doc.dimensions)), (mark, len(before)))
        self.assertTrue(all(a is b for a, b in zip(before, doc.dimensions)))

    def test_the_list_changes_nothing(self):
        from test_techdoc_doc import house
        doc, _outer, inner, _window = house()
        run(doc, "doc.details.register")
        run(doc, "doc.dimensions.exterior")
        bim.set_type(doc, inner, catalog.BY_KEY["parede_alv_20"])
        mark, count = doc.undo_mark(), len(doc.objects)
        pending(doc)
        self.assertEqual((doc.undo_mark(), len(doc.objects)), (mark, count))

    def test_a_project_with_a_free_3d_sketch(self):
        """(A sketch's number and an element's GlobalId were sorted together: structure, details and reports failed.)"""
        from arqbim.model.document import SketchObject
        from test_techdoc_doc import house
        doc, _outer, _inner, _window = house()
        wall = next(o for o in doc.objects.values() if o.is_bim)
        sketch = SketchObject("Desenho livre", np.eye(4), wall.mesh.copy())
        doc.objects[sketch.id] = sketch
        for command, params in (("doc.structure.check", {}), ("doc.details.register", {}),
                                ("doc.spec.generate", {"document": "memoria_descritiva"})):
            run(doc, command, params)
        self.assertNotIn("unread", pending(doc)["modules"].values())

    def test_a_plan_kept_is_the_plan(self):
        from arqbim.core.visual import geometry as geo
        verts = np.array([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], dtype=float)
        tris = np.array([(0, 1, 2), (0, 2, 3)])
        self.assertAlmostEqual(geo.footprint(verts, tris).area, 1.0, places=3)
        verts[1:3, 0] = 2.0                             # (the same array, changed: another plan)
        self.assertAlmostEqual(geo.footprint(verts, tris).area, 2.0, places=3)

    def test_its_automations(self):
        self.assertIn("coordination", flows.CATEGORIES)
        self.assertEqual([k for k in native.keys() if native.get(k).category == "coordination"], list(KEYS))
        from test_coordination_dims import house
        doc, walls = house()
        for key in KEYS:
            made = automation.run(doc, native.get(key), {"dx": 0.1, "dy": 0.1} if key == "impacto_de_mudar" else {},
                                  automation.context_of(doc, selection=[walls[0]]))
            self.assertEqual(made.state, "done", key)

    def test_what_solves_each_exists(self):
        with open(coordination.__file__, encoding="utf-8") as f:
            source = f.read()
        import re
        named = set(re.findall(r'"((?:verificar|atualizar|gerar|cotar|lista|estado|emitir|indice|pre)_\w+)"', source))
        self.assertGreater(len(named), 10)
        self.assertEqual({k for k in named if native.get(k) is None}, set())

    def test_every_text_in_both_languages(self):
        import string
        for key, (pt, en) in STRINGS.items():
            fields = [{f for _t, f, _s, _c in string.Formatter().parse(x) if f} for x in (pt, en)]
            self.assertEqual(fields[0], fields[1], key)
        for module in lv.MODULES:
            self.assertIn("coord.mod." + module, STRINGS)
            self.assertIn(module, coordination.READERS)


if __name__ == "__main__":
    unittest.main()
