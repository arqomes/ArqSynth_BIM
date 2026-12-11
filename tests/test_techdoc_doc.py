"""0.701 — AutoDetails and AutoSpecification on a project (docs/ARQSYNTH_AUTODETAILS_AUTOSPEC.md): the junctions of
a house read from its model, the details it needs for the phase, the register with numbers that stay, a detail out of
date when its construction changes, the designer's choice; the descriptive report made from the model, the
designer's locked paragraph, the consistency check, the issued version that stays, the editable files; one undo step
each; the automations of the two groups. The pure part: tests/test_techdoc_core.py."""

import os
import sys
import tempfile
import unittest
import zipfile

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

from arqbim.core.automation import flow as flows  # noqa: E402
from arqbim.core.automation import native  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import automation, bim, commands, techdoc  # noqa: E402
from arqbim.model.document import Document  # noqa: E402

DETAIL_FLOWS = ["detetar_encontros", "analisar_pormenores", "lista_pormenores", "desenhar_pormenores",
                "retirar_pormenor", "repor_pormenor", "indice_pormenores"]
SPEC_FLOWS = ["configurar_documentacao", "memoria_descritiva", "memoria_justificativa", "caderno_encargos",
              "texto_projetista",
              "verificar_documentacao", "emitir_memoria"]     # (the export writes files: a command, no automation)


def points(*plan, z=0.0):
    return [np.array((x, y, z), dtype=float) for x, y in plan]


def house():
    """Double outer walls 8 × 6, a 15 cm block wall across, a window and an outside door, the ground slab, a flat
    roof without parapet, a bathroom and a living room: (doc, outer walls, inner wall, window)."""
    doc = Document()
    outer = bim.add_wall_loop(doc, points((0, 0), (8, 0), (8, 6), (0, 6)), catalog.BY_KEY["parede_dupla_xps"])
    inner = bim.add_wall(doc, np.array((4.0, 0, 0)), np.array((4.0, 6, 0)), catalog.BY_KEY["parede_alv_15"])
    frame = bim.wall_frame(doc, outer[0])
    window = bim.add_opening(doc, outer[0], catalog.OPENING_BY_KEY["janela_120"], frame, frame.x0 + 2.0, 1)
    frame = bim.wall_frame(doc, outer[2])
    bim.add_opening(doc, outer[2], catalog.OPENING_BY_KEY["porta_80"], frame, frame.x0 + 2.0, 1)
    bim.add_slab(doc, np.array((0, 0, 0.0)), 8.0, 6.0, catalog.BY_KEY["laje_15"])
    bim.add_roof(doc, [(-0.15, -0.15), (8.15, -0.15), (8.15, 6.15), (-0.15, 6.15)], catalog.BY_KEY["cobertura_15"],
                 form="flat", overhang=0.0)
    bim.add_room(doc, (2.0, 3.0), "Instalação sanitária")
    bim.add_room(doc, (6.0, 3.0), "Sala")
    return doc, outer, inner, window


def run(doc, command, params=None, **more):
    result = commands.run(doc, command, params or {}, **more)
    assert result.ok, result.message
    return result


class Details(unittest.TestCase):
    def test_the_junctions_of_the_house(self):
        doc, outer, inner, _window = house()
        data = run(doc, "doc.details.junctions").data
        kinds = {r["kind"]: (r["junctions"], r["groups"]) for r in data["kinds"]}
        self.assertEqual(kinds["wall_type"], (2, 2))            # (the double wall and the block wall)
        self.assertEqual(kinds["wall_wall"][0], 6)              # (4 corners, the inner wall's 2 ends)
        self.assertEqual(kinds["roof_edge"], (4, 1))            # (4 edges of the flat roof, built alike: one detail)
        for kind in ("window_jamb", "window_head", "window_sill", "door_threshold", "wall_ground", "wet_room"):
            self.assertIn(kind, kinds, kind)
        reading = techdoc.read(doc)
        self.assertEqual({w.guid: w.external for w in reading.walls}[inner], False)
        self.assertTrue(all({w.guid: w.external for w in reading.walls}[g] for g in outer))
        self.assertIn("encontros", data["words"])

    def test_what_the_phase_asks_and_the_register(self):
        doc, outer, inner, _window = house()
        run(doc, "doc.techdoc.configure", {"phase": "estudo_previo"})
        early = run(doc, "doc.details.analyse").data["needs"]
        self.assertEqual({n["kind"] for n in early}, {"wall_type"})
        run(doc, "doc.techdoc.configure", {"phase": "licenciamento"})
        needs = run(doc, "doc.details.analyse").data["needs"]
        kinds = {n["kind"] for n in needs if n["accepted"]}
        self.assertTrue({"window_sill", "door_threshold", "roof_edge", "wet_room"} <= kinds, kinds)
        self.assertTrue(all(n["template"] for n in needs))      # (each found has its template in the library)

        steps = doc.undo_mark()
        first = run(doc, "doc.details.register").data
        self.assertEqual(doc.undo_mark(), steps + 1)
        self.assertEqual(sorted(first["made"])[0], "DET-ARQ-001")
        numbers = {k: e["number"] for k, e in techdoc.state(doc)["details"].items()}
        again = run(doc, "doc.details.register").data          # (run again: the same numbers, no undo step)
        self.assertEqual((again["made"], {k: e["number"] for k, e in techdoc.state(doc)["details"].items()}),
                         ([], numbers))
        self.assertEqual(doc.undo_mark(), steps + 1)
        self.assertEqual({e["state"] for e in techdoc.state(doc)["details"].values()}, {"gerado"})

        index = run(doc, "doc.details.index").data["rows"]
        self.assertEqual(len(index), len(numbers))
        self.assertTrue(all(r["source"] for r in index))

        # (the block wall made a 20 cm one: its build-up detail and the details of its junctions are out of date;
        #  the new ones take the next numbers)
        bim.set_type(doc, inner, catalog.BY_KEY["parede_alv_20"])
        after = run(doc, "doc.details.register").data
        self.assertTrue(after["stale"])
        self.assertTrue(after["made"])
        self.assertFalse(set(after["made"]) & set(numbers.values()))
        found = run(doc, "doc.spec.check").data["findings"]
        self.assertIn("detail_stale", {f["code"] for f in found})

    def test_the_designer_takes_a_detail_off_and_puts_it_back(self):
        doc, _outer, _inner, window = house()
        run(doc, "doc.techdoc.configure", {"phase": "licenciamento"})
        run(doc, "doc.details.register")
        off = run(doc, "doc.details.choose", {"elements": [window], "accepted": False}).data
        self.assertEqual(off["groups"], 3)                      # (the window's jamb, head and sill)
        data = run(doc, "doc.details.register").data
        self.assertEqual(len(data["archived"]), 3)
        self.assertFalse(any(n["accepted"] for n in run(doc, "doc.details.analyse").data["needs"]
                             if window in n["elements"]))
        run(doc, "doc.details.choose", {"elements": [window], "accepted": True})
        back = run(doc, "doc.details.register").data
        self.assertEqual(back["made"], [])                     # (the same numbers come back)
        self.assertEqual({e["state"] for e in techdoc.state(doc)["details"].values()}, {"gerado"})
        self.assertFalse(commands.run(doc, "doc.details.choose", {"elements": [], "accepted": True}).ok)


class Specification(unittest.TestCase):
    def test_the_report_made_from_the_model(self):
        doc, _outer, _inner, _window = house()
        doc.title_block = dict(getattr(doc, "title_block", None) or {}, project="Casa de teste")
        data = run(doc, "doc.spec.generate", {"document": "memoria_descritiva"}).data
        self.assertEqual((data["version"], data["state"]), (1, "incompleto"))
        current = techdoc.state(doc)["documents"]["memoria_descritiva"]["current"]
        text = "\n".join(b.get("text") or "" for b in current["blocks"])
        self.assertIn("Casa de teste", text)
        self.assertIn("Parede dupla", text)
        self.assertIn("Cobertura plana", text)
        self.assertNotIn("inclinada", text)
        self.assertIn("[A escrever pelo projetista", text)
        steps = doc.undo_mark()
        same = run(doc, "doc.spec.generate", {"document": "memoria_descritiva"}).data
        self.assertEqual((same["version"], same["changed_text"], doc.undo_mark()), (1, False, steps))
        justification = run(doc, "doc.spec.generate", {"document": "memoria_justificativa"}).data
        self.assertEqual(justification["version"], 1)

    def test_the_designers_paragraph_the_check_and_the_issue(self):
        doc, _outer, inner, _window = house()
        run(doc, "doc.spec.generate", {"document": "memoria_descritiva"})
        made = run(doc, "doc.spec.paragraph", {"document": "memoria_descritiva", "section": "paredes",
                                               "text": "As paredes interiores são de blocos de 25 cm.",
                                               "locked": True}).data
        self.assertEqual(made["id"], "m:paredes:1")
        run(doc, "doc.spec.generate", {"document": "memoria_descritiva"})
        check = run(doc, "doc.spec.check").data
        codes = {f["code"] for f in check["findings"]}
        self.assertIn("thickness", codes)                       # (no wall of the model is 25 cm: said, not changed)
        self.assertFalse(commands.run(doc, "doc.spec.check", {"fail_on": "warning"}).ok)
        entry = techdoc.state(doc)["documents"]["memoria_descritiva"]
        self.assertIn("As paredes interiores são de blocos de 25 cm.",
                      [b.get("text") for b in entry["current"]["blocks"]])

        issued = run(doc, "doc.spec.issue", {"document": "memoria_descritiva"}).data["version"]
        snapshot = techdoc.state(doc)["documents"]["memoria_descritiva"]["issued"][0]["document"]
        bim.set_type(doc, inner, catalog.BY_KEY["parede_alv_20"])  # (the model changes after the issue)
        self.assertIn("stale", {f["code"] for f in run(doc, "doc.spec.check").data["findings"]})
        later = run(doc, "doc.spec.generate", {"document": "memoria_descritiva"}).data
        self.assertEqual(later["version"], issued + 1)
        entry = techdoc.state(doc)["documents"]["memoria_descritiva"]
        self.assertEqual(entry["issued"][0]["document"], snapshot)  # (the issued one stays as issued)

        removed = run(doc, "doc.spec.paragraph", {"document": "memoria_descritiva", "section": "paredes",
                                                  "id": "m:paredes:1", "remove": True})
        self.assertTrue(removed.ok)
        self.assertFalse(commands.run(doc, "doc.spec.paragraph", {"document": "memoria_descritiva",
                                                                   "section": "nada", "text": "x"}).ok)

    def test_one_undo_step_and_back(self):
        doc, _outer, _inner, _window = house()
        run(doc, "doc.spec.generate", {"document": "memoria_descritiva"})
        run(doc, "doc.spec.paragraph", {"document": "memoria_descritiva", "section": "objetivos",
                                        "text": "Reabilitar a casa."})
        doc.undo()
        self.assertEqual(techdoc.state(doc)["documents"]["memoria_descritiva"].get("manual", {}).get("objetivos")
                         or [], [])
        doc.redo()
        self.assertEqual(len(techdoc.state(doc)["documents"]["memoria_descritiva"]["manual"]["objetivos"]), 1)
        doc.undo()
        doc.undo()
        self.assertEqual(techdoc.state(doc)["documents"], {})

    def test_the_files(self):
        doc, _outer, _inner, _window = house()
        self.assertFalse(commands.run(doc, "doc.spec.export", {"document": "memoria_descritiva"}).ok)  # (none yet)
        run(doc, "doc.spec.generate", {"document": "memoria_descritiva"})
        run(doc, "doc.spec.issue", {"document": "memoria_descritiva"})
        with tempfile.TemporaryDirectory() as folder:
            files = run(doc, "doc.spec.export", {"document": "memoria_descritiva", "formats": ["docx", "odt", "html"],
                                                 "folder": folder, "issued": 1}).data["files"]
            self.assertEqual([os.path.splitext(f)[1] for f in files], [".docx", ".odt", ".html"])
            for f in files[:2]:
                with zipfile.ZipFile(f) as z:
                    self.assertIsNone(z.testzip())
            self.assertFalse(commands.run(doc, "doc.spec.export", {"document": "memoria_descritiva",
                                                                   "folder": folder, "issued": 7}).ok)


class Automations(unittest.TestCase):
    def test_the_two_groups(self):
        for category, expected in (("details", DETAIL_FLOWS), ("specification", SPEC_FLOWS)):
            keys = [k for k in native.keys() if native.get(k).category == category]
            self.assertEqual(keys, expected)
            self.assertIn(category, flows.CATEGORIES)
            for key in keys:
                self.assertEqual(automation.validate(native.get(key)), [], key)
                for step in native.get(key).steps:
                    self.assertIsNotNone(commands.get(step.command), step.command)  # (no button without a command)

    def test_run_as_automations(self):
        doc, _outer, _inner, _window = house()
        ran = automation.run(doc, native.get("configurar_documentacao"), {"phase": "execucao"})
        self.assertEqual(ran.state, "done")
        self.assertEqual(techdoc.state(doc)["phase"], "execucao")
        ran = automation.run(doc, native.get("lista_pormenores"), {})
        self.assertEqual(ran.state, "done")
        self.assertTrue(techdoc.state(doc)["details"])
        ran = automation.run(doc, native.get("memoria_descritiva"), {})
        self.assertEqual(ran.state, "done")
        trial = automation.run(doc, native.get("emitir_memoria"), {}, trial=True)
        self.assertEqual(trial.state, "trial")
        self.assertEqual(techdoc.state(doc)["documents"]["memoria_descritiva"].get("issued") or [], [])


if __name__ == "__main__":
    unittest.main()
