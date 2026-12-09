"""0.661 — The Concept in a project: kept with it, changed only through its commands, native walls, doors, rooms,
room separators and axes generated from it in one undo step — one wall for each boundary two rooms share —, each
knowing what it came from; and generating again without destroying: what only the Concept changed is brought to the
model in place (the same GlobalId), what was changed in the model by hand stays, a conflict is said, nothing deleted
by hand is made again in silence. The reference T3 house (core/concept/samples) and its scenarios."""

import json
import os
import sys
import tempfile
import time
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

import ifcopenshell.util.element as util  # noqa: E402

from arqbim.core.concept import data, samples, topology, validate  # noqa: E402
from arqbim.i18n import _STRINGS  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, commands, concept_bim, concept_commands, concept_doc  # noqa: E402
from arqbim.model.document import Document  # noqa: E402

T3 = {"IfcWall": 17, "IfcDoor": 11, "IfcSpace": 11, "IfcVirtualElement": 1}
KINDS = concept_bim.KINDS       # (0.662: the windows with them — tests/test_concept_windows.py is theirs)


def census(doc):
    return {c: len(doc.ifc.file.by_type(c)) for c in T3}


def run(doc, command, params=None, **more):
    return commands.run(doc, command, params or {}, **more)


def fresh(sketch=False):
    """A new project with the T3 house, generated."""
    doc = Document()
    assert run(doc, "concept.sample.load", {"sketch": sketch}).ok
    if sketch:
        assert run(doc, "concept.regularise").ok
    result = run(doc, "concept.generate")
    assert result.ok, result.message
    return doc


def link(doc, kind, source):
    return next(k for k in doc.concept.links if k.kind == kind and k.source.startswith(source))


def links(doc, kind):
    return [k for k in doc.concept.links if k.kind == kind]


def ids(doc):
    return {(k.kind, k.source): k.guid for k in doc.concept.links}


def states(doc):
    return {(k.kind, k.source): (state, sorted(what)) for k, state, what in concept_bim.states(doc)
            if state != "associative"}


def wall_axis(doc, source):
    return concept_bim._wall_now(doc.ifc, link(doc, "wall", source).guid)["axis"]


def move_boundary(doc, left, right, x):
    """The boundary between two rooms side by side moved to x, in the Concept."""
    a, b = doc.concept.spaces[left].rect, doc.concept.spaces[right].rect
    assert run(doc, "concept.space.resize", {"uid": left, "box": [a[0], a[1], x, a[3]]}).ok
    assert run(doc, "concept.space.resize", {"uid": right, "box": [x, b[1], b[2], b[3]]}).ok


def counts(result):
    return {kind: {k: v for k, v in result.data[kind].items() if v} for kind in KINDS if any(
        result.data[kind].values())}


def codes(result):
    return [i["code"] for i in result.data["issues"]]


class Base(unittest.TestCase):
    def ok(self, doc, command, params=None, **more):
        result = run(doc, command, params, **more)
        self.assertTrue(result.ok, "{}: {} {}".format(command, result.error, result.message))
        return result

    def refused(self, doc, command, params, error):
        before = data.to_dict(doc.concept)
        mark = doc.undo_mark()
        result = run(doc, command, params)
        self.assertFalse(result.ok, command)
        self.assertEqual(result.error, error, result.message)
        self.assertTrue(result.message)
        self.assertEqual(data.to_dict(doc.concept), before)             # (the Concept as it was)
        self.assertEqual(doc.undo_mark(), mark)
        return result


# ---------------------------------------------------------------- kept with the project

class Kept(Base):
    def test_saved_and_opened(self):
        doc = fresh(sketch=True)
        self.ok(doc, "concept.variant.save", {"name": "Primeira"})
        self.ok(doc, "concept.site.set", {"rect": [-3.0, -4.0, 22.0, 15.0], "north": 45.0})
        path = os.path.join(tempfile.mkdtemp(), "casa.ifc")
        doc.save(path)
        with open(os.path.splitext(path)[0] + ".arqsynthbim", encoding="utf-8") as f:
            kept = json.load(f)["concept"]
        self.assertEqual((kept["format"], kept["version"]), (data.FORMAT, data.VERSION))
        again = Document()
        again.open(path)
        self.assertEqual(data.to_dict(again.concept), data.to_dict(doc.concept))
        self.assertEqual(len(again.concept.links), 74)
        self.assertEqual(states(again), {})                             # (each element found again, as generated)
        self.assertEqual(again.concept.spaces["sala"].outline, doc.concept.spaces["sala"].outline)  # (the sketch too)
        result = self.ok(again, "concept.generate")
        self.assertEqual(result.undo_steps, 0)                          # (nothing to do: the model is as asked)

    def test_what_this_version_does_not_know_is_written_back(self):
        doc = Document()
        self.ok(doc, "concept.sample.load", {"sketch": False})
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "a.ifc")
        doc.save(path)
        side = os.path.join(folder, "a.arqsynthbim")
        with open(side, encoding="utf-8") as f:
            kept = json.load(f)
        kept["concept"]["version"] = data.VERSION + 5
        kept["concept"]["do_futuro"] = {"a": [1, 2]}
        kept["concept"]["spaces"][0]["campo_novo"] = "x"
        with open(side, "w", encoding="utf-8") as f:
            json.dump(kept, f)
        again = Document()
        again.open(path)
        self.assertEqual(len(again.concept.spaces), 12)
        self.ok(again, "concept.space.update", {"uid": "sala", "name": "Sala maior"})
        other = os.path.join(folder, "b.ifc")
        again.save(other)
        with open(os.path.join(folder, "b.arqsynthbim"), encoding="utf-8") as f:
            back = json.load(f)["concept"]
        self.assertEqual(back["do_futuro"], {"a": [1, 2]})
        self.assertEqual(back["spaces"][0]["campo_novo"], "x")
        self.assertEqual(back["version"], data.VERSION + 5)             # (never written as an older one)

    def test_one_that_cannot_be_read_is_not_thrown_away(self):
        doc = Document()
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "a.ifc")
        self.ok(doc, "concept.sample.load", {"sketch": False})
        doc.save(path)
        side = os.path.join(folder, "a.arqsynthbim")
        with open(side, encoding="utf-8") as f:
            kept = json.load(f)
        kept["concept"] = {"format": "outro-formato", "coisas": [1, 2, 3]}
        with open(side, "w", encoding="utf-8") as f:
            json.dump(kept, f)
        again = Document()
        again.open(path)                                                # (opens, with no Concept)
        self.assertTrue(again.concept.empty())
        again.save(os.path.join(folder, "b.ifc"))
        with open(os.path.join(folder, "b.arqsynthbim"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["concept"], {"format": "outro-formato", "coisas": [1, 2, 3]})

    def test_a_project_without_one(self):
        doc = Document()
        folder = tempfile.mkdtemp()
        doc.save(os.path.join(folder, "a.ifc"))
        with open(os.path.join(folder, "a.arqsynthbim"), encoding="utf-8") as f:
            self.assertNotIn("concept", json.load(f))                   # (nothing written when there is none)
        self.ok(doc, "concept.sample.load", {"sketch": False})
        doc.new()
        self.assertTrue(doc.concept.empty())                            # (a new project: a new Concept)

    def test_never_changed_in_place(self):
        """An undo step keeps the Concept as it was: a command puts another in its place, it never writes in it."""
        doc = Document()
        self.ok(doc, "concept.sample.load", {"sketch": False})
        before, kept = doc.concept, data.to_dict(doc.concept)
        for command, params in (("concept.space.update", {"uid": "sala", "name": "Outra"}),
                                ("concept.relation.create", {"a": "sala", "b": "quarto1", "kind": "near"}),
                                ("concept.generate", {}),
                                ("concept.space.move", {"uids": ["sala"], "dx": 1.0, "dy": 0.0}),
                                ("concept.clear", {})):
            self.ok(doc, command, params)
            self.assertIsNot(doc.concept, before)
        self.assertEqual(data.to_dict(before), kept)

    def test_undo_and_redo(self):
        doc = Document()
        self.ok(doc, "concept.sample.load", {"sketch": False})
        first = data.to_dict(doc.concept)
        result = self.ok(doc, "concept.space.create", {"name": "Escritório", "rect": [20.0, 0.0, 23.0, 3.0]})
        self.assertEqual(result.undo_steps, 1)
        second = data.to_dict(doc.concept)
        doc.undo()
        self.assertEqual(data.to_dict(doc.concept), first)
        doc.redo()
        self.assertEqual(data.to_dict(doc.concept), second)
        seen = []
        doc.subscribe(lambda changed, removed: seen.append(set(changed)))
        doc.undo()
        self.assertTrue(any("__concept__" in changed for changed in seen))  # (the window is told to draw it again)


# ---------------------------------------------------------------- the commands

class Rooms(Base):
    def setUp(self):
        self.doc = Document()

    def test_from_the_library(self):
        doc = self.doc
        self.ok(doc, "concept.setup", {"typology": "habitacao_unifamiliar"})
        sala = self.ok(doc, "concept.space.create", {"template": "sala_estar"})
        space = doc.concept.spaces[sala.created[0]]
        self.assertEqual((space.name, space.template, space.origin), ("Sala de estar", "sala_estar", "manual"))
        self.assertGreater(space.target_area, 0)
        self.assertEqual(doc.concept.zones[space.zone].kind, "social")   # (its zone, made with it)
        self.assertAlmostEqual(space.w * space.h, space.target_area, places=6)
        jantar = self.ok(doc, "concept.space.create", {"template": "sala_jantar", "x": 6.0})
        self.assertTrue(jantar.data["relations"])                        # (the usual relation with the living room)
        rel = doc.concept.relations[jantar.data["relations"][0]]
        self.assertEqual({rel.a, rel.b}, {sala.created[0], jantar.created[0]})
        again = self.ok(doc, "concept.space.create", {"template": "sala_estar"})
        self.assertEqual(doc.concept.spaces[again.created[0]].name, "Sala de estar 2")
        self.assertEqual(len([z for z in doc.concept.zones.values() if z.kind == "social"]), 1)
        doc.undo()
        self.assertEqual(len(doc.concept.spaces), 2)

    def test_drawn_free_and_then_given_numbers(self):
        doc = self.doc
        made = self.ok(doc, "concept.space.create", {"name": "Mancha", "outline": [[0, 0], [4.2, 0.3], [4.0, 3.1],
                                                                                 [0.2, 2.9]]})
        space = doc.concept.spaces[made.created[0]]
        self.assertEqual((space.shape, space.rect), ("free", None))
        self.assertEqual(len(space.outline), 4)
        self.ok(doc, "concept.regularise")
        space = doc.concept.spaces[made.created[0]]
        self.assertIsNotNone(space.rect)
        self.assertEqual(len(space.outline), 4)                          # (what was drawn is kept)
        self.refused(doc, "concept.space.create", {"outline": [[0, 0], [2, 2], [2, 0], [0, 2]]}, "invalid_params")

    def test_refusals(self):
        doc = self.doc
        self.ok(doc, "concept.sample.load", {"sketch": False})
        self.refused(doc, "concept.sample.load", {}, "precondition")
        self.refused(doc, "concept.space.create", {"template": "nao_ha"}, "not_found")
        self.refused(doc, "concept.space.create", {"uid": "sala"}, "exists")
        self.refused(doc, "concept.space.create", {"zone": "nao_ha"}, "not_found")
        self.refused(doc, "concept.space.update", {"name": "x"}, "invalid_params")
        self.refused(doc, "concept.space.update", {"uid": "nao_ha", "name": "x"}, "not_found")
        self.refused(doc, "concept.space.update", {"uid": "sala", "min_area": 30.0, "max_area": 20.0},
                     "invalid_params")
        self.refused(doc, "concept.space.update", {"uid": "sala", "target_area": -1.0}, "invalid_params")
        self.refused(doc, "concept.space.resize", {"uid": "sala", "box": [0.0, 0.0, 0.1, 5.0]}, "invalid_params")
        self.refused(doc, "concept.space.delete", {"uids": ["sala", "nao_ha"]}, "not_found")
        self.refused(doc, "concept.setup", {"typology": "nao_ha"}, "not_found")
        self.refused(doc, "concept.setup", {"storey": "nao_ha"}, "not_found")
        self.refused(doc, "concept.profile.set", {"interior_wall": "nao_ha"}, "not_found")
        self.refused(doc, "concept.profile.set", {"door": "janela_120"}, "not_found")
        self.refused(doc, "concept.profile.set", {"wall_height": 0.2}, "invalid_params")
        self.refused(doc, "concept.boundary.set", {"key": "sala|nao_ha", "kind": "wall"}, "not_found")
        self.refused(doc, "concept.boundary.set", {"key": "garagem|sala", "kind": "wall", "wall_type": "nao_ha"},
                     "not_found")
        self.refused(doc, "concept.regularise", {"only": ["nao_ha"]}, "not_found")
        self.refused(doc, "concept.generate", {"only": ["nao_ha"]}, "not_found")
        self.refused(doc, "concept.variant.restore", {"uid": "nao_ha"}, "not_found")
        self.refused(doc, "concept.link.state", {"guids": ["nao_ha"], "state": "locked"}, "not_found")
        self.refused(doc, "concept.link.forget", {"guids": ["nao_ha"]}, "not_found")
        self.refused(Document(), "concept.clear", {}, "precondition")
        self.refused(Document(), "concept.regularise", {}, "precondition")

    def test_locks(self):
        doc = self.doc
        self.ok(doc, "concept.sample.load", {"sketch": False})
        self.ok(doc, "concept.space.update", {"uid": "sala", "locks": ["position"]})
        self.refused(doc, "concept.space.move", {"uids": ["quarto1", "sala"], "dx": 1.0, "dy": 0.0}, "locked")
        rect = doc.concept.spaces["sala"].rect
        self.refused(doc, "concept.space.resize", {"uid": "sala", "box": [rect[0] + 1, rect[1] + 1, rect[2] + 1,
                                                                         rect[3] + 1]}, "locked")
        self.ok(doc, "concept.space.resize", {"uid": "sala", "box": [rect[0], rect[1], rect[2], rect[3] - 0.5]})
        self.ok(doc, "concept.space.update", {"uid": "quarto1", "locks": ["area"]})
        self.refused(doc, "concept.space.resize", {"uid": "quarto1", "area": 20.0}, "locked")
        self.ok(doc, "concept.space.update", {"uid": "quarto2", "locked": True})
        self.refused(doc, "concept.space.resize", {"uid": "quarto2", "area": 20.0}, "locked")
        self.refused(doc, "concept.space.move", {"uids": ["quarto2"], "dx": 1.0, "dy": 0.0}, "locked")

    def test_deleting_a_room_takes_what_was_its(self):
        doc = self.doc
        self.ok(doc, "concept.sample.load", {"sketch": False})
        self.ok(doc, "concept.boundary.set", {"key": "cozinha|lavandaria", "kind": "wall",
                                              "wall_type": "parede_alv_20"})
        mine = [r.uid for r in doc.concept.relations.values() if "lavandaria" in (r.a, r.b)]
        self.assertTrue(mine)
        result = self.ok(doc, "concept.space.delete", {"uids": ["lavandaria"]})
        self.assertEqual((result.removed, sorted(result.data["relations"])), (["lavandaria"], sorted(mine)))
        self.assertNotIn("cozinha|lavandaria", doc.concept.boundaries)
        self.assertIn("jantar|sala", doc.concept.boundaries)             # (the others' stay)
        self.assertFalse([r for r in doc.concept.relations.values() if "lavandaria" in (r.a, r.b)])


class ZonesAndRelations(Base):
    def setUp(self):
        self.doc = Document()
        self.ok(self.doc, "concept.sample.load", {"sketch": False})

    def test_zones(self):
        doc = self.doc
        made = self.ok(doc, "concept.zone.create", {"kind": "servico", "spaces": ["lavandaria", "garagem"]})
        zone = made.created[0]
        self.assertEqual((doc.concept.zones[zone].name, doc.concept.spaces["garagem"].zone), ("Zona de serviço", zone))
        inner = self.ok(doc, "concept.zone.create", {"name": "Roupa", "parent": zone}).created[0]
        self.ok(doc, "concept.zone.assign", {"zone": inner, "spaces": ["lavandaria"]})
        self.refused(doc, "concept.zone.update", {"uid": zone, "parent": inner}, "invalid_params")   # (inside itself)
        self.refused(doc, "concept.zone.create", {"kind": "nao_ha"}, "invalid_params")
        self.refused(doc, "concept.zone.assign", {"zone": "nao_ha", "spaces": ["sala"]}, "not_found")
        self.ok(doc, "concept.zone.update", {"uid": inner, "name": "Tratamento de roupa", "color": "#88aa66"})
        gone = self.ok(doc, "concept.zone.delete", {"uid": inner})
        self.assertEqual(gone.changed, ["lavandaria"])
        self.assertEqual(doc.concept.spaces["lavandaria"].zone, zone)    # (its rooms go to the zone it was part of)
        self.ok(doc, "concept.zone.assign", {"spaces": ["garagem"]})
        self.assertEqual(doc.concept.spaces["garagem"].zone, "")

    def test_relations(self):
        doc = self.doc
        made = self.ok(doc, "concept.relation.create", {"a": "suite", "b": "quarto1", "kind": "apart",
                                                        "min_dist": 2.0, "required": False})
        rel = doc.concept.relations[made.created[0]]
        self.assertEqual((rel.kind, rel.min_dist, rel.required), ("apart", 2.0, False))
        self.refused(doc, "concept.relation.create", {"a": "quarto1", "b": "suite", "kind": "apart"}, "exists")
        self.refused(doc, "concept.relation.create", {"a": "sala", "b": "sala", "kind": "near"}, "invalid_params")
        self.refused(doc, "concept.relation.create", {"a": "sala", "kind": "near"}, "invalid_params")  # (outside)
        self.refused(doc, "concept.relation.create", {"a": "sala", "b": "nao_ha", "kind": "near"}, "not_found")
        self.refused(doc, "concept.relation.create", {"a": "sala", "b": "suite", "kind": "amizade"},
                     "invalid_params")
        self.ok(doc, "concept.relation.update", {"uid": rel.uid, "kind": "near", "max_dist": 9.0})
        self.assertEqual(doc.concept.relations[rel.uid].kind, "near")
        self.refused(doc, "concept.relation.update", {"uid": "r00", "kind": "near"}, "invalid_params")  # (outside)
        self.ok(doc, "concept.relation.delete", {"uids": [rel.uid]})
        self.refused(doc, "concept.relation.delete", {"uids": [rel.uid]}, "not_found")

    def test_variants(self):
        doc = self.doc
        first = self.ok(doc, "concept.variant.save").created[0]
        was = list(doc.concept.spaces["sala"].rect)
        self.ok(doc, "concept.space.move", {"uids": ["sala"], "dx": 30.0, "dy": 0.0})
        self.ok(doc, "concept.space.update", {"uid": "suite", "locked": True})
        back = self.ok(doc, "concept.variant.restore", {"uid": first})
        self.assertEqual(doc.concept.spaces["sala"].rect, was)
        self.assertNotIn("suite", back.changed)                          # (locked since: left as it is)
        self.ok(doc, "concept.variant.delete", {"uid": first})
        self.assertEqual(doc.concept.variants, [])


class Words(Base):
    def test_every_issue_has_words(self):
        """Each thing the validation can say, said in Portuguese: no code and no bare placeholder left in it."""
        doc = Document()
        self.ok(doc, "concept.sample.load", {"sketch": False})
        import re
        sources = ""
        for name in ("core/concept/validate.py", "core/concept/spatial.py", "model/concept_bim.py"):
            with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "arqbim", name),
                      encoding="utf-8") as f:
                sources += f.read()
        found = {c for c in re.findall(r'Issue\(\s*"([a-z_]+)"', sources) if not c.endswith("_")}
        found |= {"leftover_hole", "leftover_gap"}                       # (made as "leftover_" + what it is)
        self.assertGreater(len(found), 20)
        for code in sorted(found):
            known = "concept.issue." + code in _STRINGS or code.startswith("relation_")
            self.assertTrue(known, "no words for the issue «{}»".format(code))
            issue = validate.Issue(code, validate.WARNING, "x", ["sala", "quarto1"], expected=2.0, found=1.5,
                                   unit="m", note="nota")
            text = concept_commands.issue_text(issue, doc.concept)
            self.assertNotIn("{", text)
            self.assertNotIn(code, text)
        text = concept_commands.issue_text(validate.Issue("bim_conflict", validate.WARNING, "bim", ["sala"],
                                                          found="wall", note="geometry"), doc.concept)
        self.assertEqual(text, "Sala de estar: parede alterado(a) na Concepção e no modelo (posição) — fica como "
                               "está no modelo.")

    def test_messages_for_the_architect_are_in_portuguese(self):
        doc = Document()
        self.ok(doc, "concept.sample.load", {"sketch": True})
        result = run(doc, "concept.generate")
        self.assertEqual(result.error, "blocked")
        self.assertIn("Regularizar", result.message)
        self.assertEqual(census(doc), dict.fromkeys(T3, 0))


# ---------------------------------------------------------------- generating

class Generated(Base):
    """The T3 house generated once, looked at from every side (nothing here changes it)."""

    @classmethod
    def setUpClass(cls):
        cls.doc = Document()
        assert run(cls.doc, "concept.sample.load", {"sketch": False}).ok
        cls.before = cls.doc.undo_mark()
        cls.preview = run(cls.doc, "concept.generate", preview=True)
        cls.result = run(cls.doc, "concept.generate")
        assert cls.result.ok, cls.result.message

    def test_what_was_made(self):
        doc, result = self.doc, self.result
        self.assertEqual(census(doc), T3)
        self.assertEqual(len(doc.grids), 14)
        self.assertEqual(counts(result), {"walls": {"created": 17}, "doors": {"created": 11},
                                          "windows": {"created": 8}, "separators": {"created": 1},
                                          "spaces": {"created": 11}, "slabs": {"created": 1},
                                          "floors": {"created": 11}, "axes": {"created": 14}})
        self.assertEqual((result.data["refused"], result.data["issues"], result.data["revision"]), ([], [], 1))
        self.assertEqual(sorted(result.created), sorted(k.guid for k in doc.concept.links))
        self.assertEqual(len(result.created), 74)
        self.assertEqual((result.changed, result.removed), ([], []))
        self.assertEqual(doc.undo_mark(), self.before + 1)               # (everything in one step)
        self.assertEqual(self.preview.data["will"], {"walls": {"new": 17}, "doors": {"new": 11},
                                                     "windows": {"new": 8}, "separators": {"new": 1},
                                                     "spaces": {"new": 11}, "slabs": {"new": 1},
                                                     "floors": {"new": 11}, "axes": {"new": 14}})

    def test_one_wall_for_each_shared_boundary(self):
        doc = self.doc
        concept = doc.concept
        topo = topology.build(validate.boxes_of(concept))
        walls = links(doc, "wall")
        for seg in topo.segments:
            holders = [w for w in walls if seg.uid in w.source.split("+")]
            if topology.is_wall(topology.kind_of(concept, seg)[0]):
                self.assertEqual(len(holders), 1, seg.uid)               # (never two walls on one boundary)
            else:
                self.assertEqual(holders, [], seg.uid)
        lines = {}
        for w in walls:                                                  # (and no two walls lying on each other)
            x0, y0, x1, y1 = w.base["run"]
            key = ("v", round(x0, 3)) if abs(x0 - x1) < 1e-6 else ("h", round(y0, 3))
            span = sorted((y0, y1)) if key[0] == "v" else sorted((x0, x1))
            for lo, hi in lines.setdefault(key, []):
                self.assertFalse(span[0] < hi - 1e-3 and lo < span[1] - 1e-3, w.source)
            lines[key].append(span)
        thick = {concept_bim.thickness_of(concept.profile.exterior_wall): 0,
                 concept_bim.thickness_of(concept.profile.interior_wall): 0}
        for w in walls:
            _s, _e, thickness = doc.ifc.wall_axis(w.guid)
            thick[round(float(thickness), 4)] += 1
            self.assertTrue(doc.ifc.wall_joints(w.guid), w.source)       # (each joined to its neighbours)
        self.assertEqual(sorted(thick.values()), [8, 9])                 # 8 outside walls, 9 inside
        outside = link(doc, "wall", "garagem|S")
        self.assertEqual(outside.base["key"], concept.profile.exterior_wall)
        self.assertEqual(link(doc, "wall", "garagem|sala").base["key"], concept.profile.interior_wall)
        self.assertEqual(link(doc, "wall", "cozinha|patio").base["key"], concept.profile.exterior_wall)

    def test_rooms_have_their_clear_area(self):
        doc = self.doc
        areas = concept_bim.measured(doc)
        self.assertEqual(sorted(areas), sorted(u for u, s in doc.concept.spaces.items() if not s.exterior))
        for uid, area in areas.items():
            space = doc.concept.spaces[uid]
            self.assertLess(abs(area - space.target_area) / space.target_area, 0.05, uid)   # (inside the walls)
            self.assertLess(area, space.area(), uid)                     # (less than from axis to axis)
            room = doc.ifc.by_guid(link(doc, "space", uid).guid)
            self.assertEqual(room.LongName, space.name)
        numbers = sorted(int(doc.ifc.by_guid(k.guid).Name) for k in links(doc, "space"))
        self.assertEqual(numbers, list(range(1, 12)))
        self.assertNotIn("patio", areas)                                 # (an outdoor space: no room made, said in
        #                                                                  docs/CONCEPCAO-DECISOES.md)

    def test_doors_where_rooms_open_into_each_other(self):
        doc = self.doc
        concept = doc.concept
        topo = topology.build(validate.boxes_of(concept))

        def walled(rel):                                                 # (an open space between two rooms: no door)
            return not rel.b or any(topology.is_wall(topology.kind_of(concept, s)[0]) for s in topo.of(rel.pair()))
        wanted = sorted(r.uid for r in concept.relations.values()
                        if r.kind in ("access", "circulation") and r.access == "door" and walled(r))
        doors = {k.source: k for k in links(doc, "door")}
        self.assertEqual(sorted(doors), wanted)
        self.assertEqual(len(wanted), 11)
        for uid, door in doors.items():
            rel = concept.relations[uid]
            host = next(w for w in links(doc, "wall") if w.guid == door.base["wall"])
            pair = [u for u in (rel.a, rel.b) if u]
            self.assertTrue(any(all(u in concept_bim._rooms(key) for u in pair)
                                for key in host.source.split("+")), uid)     # (in the wall between the two)
            x, y = door.base["at"]
            segs = topo.of(rel.pair()) if rel.b else [s for s in topo.segments if not s.shared and rel.a in (
                s.a, s.b)]
            self.assertTrue(any((abs(x - s.c) < 1e-3 and s.lo + 0.4 < y < s.hi - 0.4) if s.orient == "v" else
                                (abs(y - s.c) < 1e-3 and s.lo + 0.4 < x < s.hi - 0.4) for s in segs), uid)
        self.assertEqual(doors["r00"].base["key"], concept.profile.exterior_door)    # (the way in from outside)
        self.assertEqual(doors["r01"].base["key"], concept.profile.door)

    def test_open_space_has_a_separator_not_a_wall(self):
        doc = self.doc
        separator = links(doc, "separator")
        self.assertEqual([k.source for k in separator], ["jantar|sala"])
        self.assertTrue(doc.ifc.by_guid(separator[0].guid).is_a("IfcVirtualElement"))
        self.assertFalse([w for w in links(doc, "wall") if "jantar|sala" in w.source.split("+")])
        self.assertIn("sala", concept_bim.measured(doc))                 # (and each side is still its own room)
        self.assertIn("jantar", concept_bim.measured(doc))

    def test_each_element_says_where_it_came_from(self):
        doc = self.doc
        for k in doc.concept.links:
            self.assertEqual((k.rule, k.algo, k.revision, k.state), ("concept.generate", "ortogonal-1", 1,
                                                                    "associative"))
            self.assertTrue(k.base, k.source)
            if k.kind == "axis":
                self.assertTrue(any(a.uid == k.guid for a in doc.grids))
                continue
            written = util.get_psets(doc.ifc.by_guid(k.guid))[concept_bim.PSET]      # (it goes with the IFC)
            self.assertEqual((written["Origem"], written["Regra"], written["Algoritmo"], written["Revisao"]),
                             (k.source, "concept.generate", "ortogonal-1", 1))
        self.assertEqual(states(doc), {})
        self.assertEqual(self.ok(doc, "concept.validate").data["issues"], [])

    def test_they_are_the_program_s_own_elements(self):
        """Not drawings of walls: walls, doors and rooms as if drawn with the program's tools."""
        doc = self.doc
        wall = link(doc, "wall", "garagem|sala")
        self.assertEqual(doc.ifc.kind_of(wall.guid), "wall")
        self.assertEqual(util.get_type(doc.ifc.by_guid(wall.guid)).Name, "Parede alvenaria 15 cm")
        self.assertIsNotNone(bim.wall_frame(doc, wall.guid))
        door = link(doc, "door", "r01")
        self.assertAlmostEqual(doc.ifc.filling_state(door.guid)["width"], 0.8, places=6)
        self.assertEqual(doc.get(wall.guid).ifc_class, "IfcWall")


class Steps(Base):
    def test_undo_and_redo_in_one_step(self):
        doc = fresh()
        made = ids(doc)
        doc.undo()
        self.assertEqual(census(doc), dict.fromkeys(T3, 0))
        self.assertEqual((len(doc.grids), doc.concept.links, doc.concept.revision), (0, [], 0))
        self.assertEqual(len(doc.concept.spaces), 12)                    # (the Concept itself is still there)
        doc.redo()
        self.assertEqual(census(doc), T3)
        self.assertEqual((len(doc.grids), ids(doc)), (14, made))         # (the same elements, not new ones)
        self.assertEqual(states(doc), {})

    def test_nothing_changed_nothing_done(self):
        doc = fresh()
        mark, revision, made = doc.undo_mark(), doc.concept.revision, ids(doc)
        result = self.ok(doc, "concept.generate")
        self.assertEqual(counts(result), {"walls": {"kept": 17}, "doors": {"kept": 11}, "windows": {"kept": 8},
                                          "separators": {"kept": 1}, "spaces": {"kept": 11}, "slabs": {"kept": 1},
                                          "floors": {"kept": 11}, "axes": {"kept": 14}})
        self.assertEqual((result.undo_steps, doc.undo_mark(), doc.concept.revision), (0, mark, revision))
        self.assertEqual(ids(doc), made)
        self.assertEqual(run(doc, "concept.generate", preview=True).data["will"], {})

    def test_blocked_touches_nothing(self):
        doc = Document()
        self.ok(doc, "concept.sample.load", {"sketch": False})
        self.ok(doc, "concept.space.move", {"uids": ["quarto2"], "dx": -0.6, "dy": 0.0})     # (over Quarto 01)
        result = self.refused(doc, "concept.generate", {}, "blocked")
        self.assertIn("sobrepõem-se", result.message)
        self.assertEqual(census(doc), dict.fromkeys(T3, 0))
        preview = run(doc, "concept.generate", preview=True)
        self.assertEqual(preview.data["will"], {})
        self.assertEqual([i["code"] for i in preview.data["blocked"]], ["overlap"])

    def test_a_type_that_is_not_there_blocks(self):
        doc = Document()
        self.ok(doc, "concept.sample.load", {"sketch": False})
        concept = concept_doc.draft(doc)
        concept.profile.interior_wall = "parede_que_nao_ha"
        concept_doc.apply(doc, "perfil", concept)
        result = self.refused(doc, "concept.generate", {}, "blocked")
        self.assertIn("parede_que_nao_ha", result.message)

    def test_from_the_sketch(self):
        doc = Document()
        self.ok(doc, "concept.sample.load", {"sketch": True})
        self.refused(doc, "concept.generate", {}, "blocked")
        solved = self.ok(doc, "concept.regularise")
        self.assertEqual((solved.data["status"], solved.data["errors"]), ("valid", 0))
        self.assertEqual(len(solved.changed), 12)
        result = self.ok(doc, "concept.generate")
        self.assertEqual(census(doc), T3)
        self.assertEqual(result.data["refused"], [])
        doc.undo()
        doc.undo()                                                       # (regularising is a step of its own)
        self.assertTrue(all(s.rect is None for s in doc.concept.spaces.values()))

    def test_on_another_storey(self):
        doc = Document()
        upper = bim.add_storey(doc, "Piso 1", 3.0) if hasattr(bim, "add_storey") else None
        if upper is None:
            self.skipTest("no storey command")
        guid = [g for g, _n, z in doc.ifc.storeys() if abs(z - 3.0) < 1e-6][0]
        self.ok(doc, "concept.sample.load", {"sketch": False})
        self.ok(doc, "concept.setup", {"storey": guid})
        self.ok(doc, "concept.generate")
        wall = link(doc, "wall", "garagem|sala")
        self.assertEqual(doc.ifc.storey_of(wall.guid), guid)
        self.assertAlmostEqual(float(doc.ifc.placement(wall.guid)[2, 3]), 3.0, places=6)


# ---------------------------------------------------------------- generating again

class Again(Base):
    def test_the_concept_moves_a_wall_in_place(self):
        doc = fresh()
        made = ids(doc)
        was = concept_bim.measured(doc)
        move_boundary(doc, "quarto1", "quarto2", 9.55)
        preview = run(doc, "concept.generate", preview=True)
        self.assertEqual(preview.data["will"]["walls"], {"update": 1})
        result = self.ok(doc, "concept.generate")
        self.assertEqual(counts(result)["walls"], {"updated": 1, "kept": 16})
        self.assertEqual(result.undo_steps, 1)
        now = ids(doc)
        same = [key for key in now if made.get(key) == now[key]]
        self.assertEqual(len(same), 73)                                  # (all but the axis that follows the wall)
        self.assertEqual(now[("wall", "quarto1|quarto2")], made[("wall", "quarto1|quarto2")])
        self.assertEqual(wall_axis(doc, "quarto1|quarto2")[::2], [9.55, 9.55])
        areas = concept_bim.measured(doc)
        self.assertAlmostEqual(areas["quarto1"] - was["quarto1"], 0.30 * (10.9 - 6.5 - 0.2425), places=2)
        self.assertAlmostEqual(areas["quarto2"] - was["quarto2"], -0.30 * (10.9 - 6.5 - 0.2425), places=2)
        self.assertEqual(census(doc), T3)
        self.assertEqual(states(doc), {})
        self.assertTrue(doc.ifc.wall_joints(now[("wall", "quarto1|quarto2")]))
        doc.undo()                                                       # (one step back: the wall where it was)
        self.assertEqual(wall_axis(doc, "quarto1|quarto2")[::2], [9.25, 9.25])
        self.assertEqual(ids(doc), made)

    def test_a_wall_takes_its_door_with_it(self):
        doc = fresh()
        made = ids(doc)
        move_boundary(doc, "jantar", "cozinha", 13.5)
        result = self.ok(doc, "concept.generate")
        self.assertEqual(counts(result)["walls"], {"updated": 1, "kept": 16})
        self.assertEqual(counts(result)["doors"], {"updated": 1, "kept": 10})
        now = ids(doc)
        self.assertEqual(now[("door", "r03")], made[("door", "r03")])
        self.assertEqual(now[("wall", "cozinha|jantar")], made[("wall", "cozinha|jantar")])
        # (0.665: it opens into the kitchen, its leaf against the nearer wall — hinged on the other hand)
        self.assertEqual(concept_bim._door_now(doc.ifc, now[("door", "r03")]),
                         {"wall": now[("wall", "cozinha|jantar")], "at": [13.5, 2.625],
                          "type": "Porta 80×210 (à direita)", "swing": "1RIGHT"})
        self.assertEqual(states(doc), {})

    def test_the_profile_changes_types_and_heights_in_place(self):
        doc = fresh()
        made = ids(doc)
        clear = concept_bim.measured(doc)
        self.ok(doc, "concept.profile.set", {"interior_wall": "parede_alv_20", "wall_height": 3.0})
        result = self.ok(doc, "concept.generate")
        self.assertEqual(counts(result)["walls"], {"updated": 17})
        self.assertEqual(ids(doc), made)                                 # (not one element made again)
        thicker = concept_bim.measured(doc)                              # thicker walls round a room: its clear
        self.assertLess(thicker["quarto1"], clear["quarto1"] - 0.05)     # area measured again, and less
        self.assertLess(thicker["is_comum"], clear["is_comum"] - 0.05)
        inside = concept_bim._wall_now(doc.ifc, made[("wall", "garagem|sala")])
        self.assertEqual((inside["type"], inside["height"]), ("Parede alvenaria 20 cm", 3.0))
        outside = concept_bim._wall_now(doc.ifc, link(doc, "wall", "garagem|S").guid)
        self.assertEqual((outside["type"], outside["height"]), ("Parede dupla 15+11 com XPS 4 cm", 3.0))
        self.assertEqual(census(doc), T3)
        self.assertEqual(states(doc), {})
        self.assertEqual(self.ok(doc, "concept.generate").undo_steps, 0)

    def test_a_wall_moved_by_hand_stays(self):
        doc = fresh()
        wall = link(doc, "wall", "quarto1|quarto2")
        m = np.eye(4)
        m[0, 3] = 0.20
        bim.transform_objects(doc, [wall.guid], m, "mover")
        self.assertEqual(states(doc), {("wall", "quarto1|quarto2"): ("manual", ["geometry"])})
        result = self.ok(doc, "concept.generate")
        self.assertEqual(result.undo_steps, 0)                           # (nothing to do: it is the architect's)
        self.assertEqual(wall_axis(doc, "quarto1|quarto2")[::2], [9.45, 9.45])
        move_boundary(doc, "garagem", "sala", 5.3)                       # the Concept changes somewhere else:
        result = self.ok(doc, "concept.generate")
        self.assertEqual(counts(result)["walls"], {"updated": 1, "kept": 16})
        self.assertEqual(wall_axis(doc, "quarto1|quarto2")[::2], [9.45, 9.45])   # …the wall moved by hand stays
        self.assertEqual(wall_axis(doc, "garagem|sala")[::2], [5.3, 5.3])
        self.assertEqual(states(doc), {("wall", "quarto1|quarto2"): ("manual", ["geometry"])})

    def test_changed_on_both_sides_the_model_wins_and_it_is_said(self):
        doc = fresh()
        wall = link(doc, "wall", "quarto1|quarto2")
        m = np.eye(4)
        m[0, 3] = 0.20
        bim.transform_objects(doc, [wall.guid], m, "mover")
        move_boundary(doc, "quarto1", "quarto2", 9.0)
        result = self.ok(doc, "concept.generate")
        conflict = [i for i in result.data["issues"] if i["code"] == "bim_conflict"]
        self.assertEqual(len(conflict), 1)
        self.assertEqual((conflict[0]["element"], conflict[0]["note"], conflict[0]["spaces"]),
                         (wall.guid, "geometry", ["quarto1", "quarto2"]))
        self.assertEqual(wall_axis(doc, "quarto1|quarto2")[::2], [9.45, 9.45])
        self.assertEqual(counts(result)["walls"], {"kept": 17})

    def test_one_property_at_a_time(self):
        """Its type changed by hand, its place changed in the Concept: the place follows, the type stays."""
        doc = fresh()
        wall = link(doc, "wall", "quarto1|quarto2")
        bim.set_type(doc, wall.guid, catalog.BY_KEY["parede_alv_20"])
        move_boundary(doc, "quarto1", "quarto2", 9.55)
        result = self.ok(doc, "concept.generate")
        self.assertNotIn("bim_conflict", codes(result))
        now = concept_bim._wall_now(doc.ifc, wall.guid)
        self.assertEqual((now["axis"][0], now["type"]), (9.55, "Parede alvenaria 20 cm"))
        self.assertEqual(states(doc), {("wall", "quarto1|quarto2"): ("manual", ["type"])})

    def test_deleted_by_hand_is_not_made_again_in_silence(self):
        doc = fresh()
        door = link(doc, "door", "r11")
        bim.delete(doc, [door.guid])
        issues = self.ok(doc, "concept.validate").data["issues"]
        self.assertEqual([(i["code"], i["spaces"], i["element"]) for i in issues],
                         [("bim_deleted", ["circulacao", "quarto1"], door.guid)])
        self.assertIn("porta", issues[0]["text"])
        result = self.ok(doc, "concept.generate")
        self.assertEqual((result.undo_steps, codes(result)), (0, ["bim_deleted"]))
        self.assertEqual(census(doc)["IfcDoor"], 10)
        self.ok(doc, "concept.link.forget", {"guids": [door.guid]})      # the architect's word: make it again
        result = self.ok(doc, "concept.generate")
        self.assertEqual(counts(result)["doors"], {"created": 1, "kept": 10})
        self.assertEqual(census(doc), T3)
        self.assertNotEqual(link(doc, "door", "r11").guid, door.guid)

    def test_a_wall_deleted_by_hand(self):
        doc = fresh()
        wall = link(doc, "wall", "quarto1|quarto2")
        bim.delete(doc, [wall.guid])
        result = self.ok(doc, "concept.generate")
        self.assertEqual((result.undo_steps, codes(result)), (0, ["bim_deleted"]))
        self.assertEqual(census(doc)["IfcWall"], 16)
        move_boundary(doc, "garagem", "sala", 5.3)                       # (…and other changes go on being made)
        self.ok(doc, "concept.generate")
        self.assertEqual(census(doc)["IfcWall"], 16)

    def test_what_the_architect_put_in_a_wall_keeps_it(self):
        doc = fresh()
        wall = link(doc, "wall", "garagem|sala")
        own = bim.add_opening(doc, wall.guid, catalog.OPENING_BY_KEY["porta_80"], bim.wall_frame(doc, wall.guid),
                              1.0, -1)
        self.assertEqual(census(doc)["IfcDoor"], 12)
        self.ok(doc, "concept.boundary.set", {"key": "garagem|sala", "kind": "virtual"})
        result = self.ok(doc, "concept.generate")
        orphan = [i for i in result.data["issues"] if i["code"] == "bim_orphan"]
        self.assertEqual([(i["element"], i["note"]) for i in orphan], [(wall.guid, "hosted")])
        self.assertIsNotNone(doc.ifc.by_guid(wall.guid))                 # (the wall and the door put in it stay)
        self.assertIsNotNone(doc.ifc.by_guid(own))
        self.assertEqual(census(doc), {"IfcWall": 17, "IfcDoor": 12, "IfcSpace": 11, "IfcVirtualElement": 2})

    def test_open_space_and_back(self):
        doc = fresh()
        wall, door = link(doc, "wall", "cozinha|jantar"), link(doc, "door", "r03")
        self.ok(doc, "concept.boundary.set", {"key": "cozinha|jantar", "kind": "virtual"})
        result = self.ok(doc, "concept.generate")
        self.assertEqual(counts(result)["walls"], {"removed": 1, "kept": 16})
        self.assertEqual(counts(result)["doors"], {"removed": 1, "kept": 10})   # (the door goes with its wall)
        self.assertEqual(counts(result)["separators"], {"created": 1, "kept": 1})
        self.assertIn(wall.guid, result.removed)
        self.assertIn(door.guid, result.removed)
        self.assertEqual(census(doc), {"IfcWall": 16, "IfcDoor": 10, "IfcSpace": 11, "IfcVirtualElement": 2})
        areas = concept_bim.measured(doc)
        self.assertGreater(areas["cozinha"], 14.0)                       # (the wall's thickness is floor now)
        self.assertEqual(states(doc), {})
        self.ok(doc, "concept.boundary.set", {"key": "cozinha|jantar", "kind": "auto"})
        result = self.ok(doc, "concept.generate")
        self.assertEqual(counts(result)["walls"], {"created": 1, "kept": 16})
        self.assertEqual(counts(result)["doors"], {"created": 1, "kept": 10})
        self.assertEqual(counts(result)["separators"], {"removed": 1, "kept": 1})
        self.assertEqual(census(doc), T3)

    def test_a_room_added(self):
        doc = fresh()
        made = ids(doc)
        self.ok(doc, "concept.space.create", {"uid": "escritorio", "name": "Escritório",
                                              "rect": [12.45, 8.8, 14.5, 10.9], "target_area": 3.5})
        self.ok(doc, "concept.relation.create", {"a": "escritorio", "b": "quarto2", "kind": "access"})
        result = self.ok(doc, "concept.generate")
        self.assertEqual(counts(result)["spaces"], {"created": 1, "kept": 11})
        self.assertEqual(counts(result)["doors"], {"created": 1, "kept": 11})
        self.assertEqual(counts(result)["walls"], {"created": 1, "updated": 3, "removed": 2, "kept": 12})
        self.assertEqual(result.data["refused"], [])
        guids = set(made.values())
        self.assertEqual(len([k for k in doc.concept.links if k.guid in guids]), 71)   # (all the rest: the same)
        self.assertEqual(census(doc), {"IfcWall": 16, "IfcDoor": 12, "IfcSpace": 12, "IfcVirtualElement": 1})
        self.assertAlmostEqual(concept_bim.measured(doc)["escritorio"], 3.36, places=1)
        self.assertEqual(states(doc), {})
        self.assertEqual(self.ok(doc, "concept.generate").undo_steps, 0)

    def test_a_room_taken_away(self):
        doc = fresh()
        room, door = link(doc, "space", "lavandaria"), link(doc, "door", "r06")
        self.ok(doc, "concept.space.delete", {"uids": ["lavandaria"]})
        result = self.ok(doc, "concept.generate")
        self.assertIn(room.guid, result.removed)
        self.assertIn(door.guid, result.removed)
        self.assertEqual(counts(result)["spaces"], {"removed": 1, "kept": 10})
        self.assertEqual(census(doc), {"IfcWall": 14, "IfcDoor": 10, "IfcSpace": 10, "IfcVirtualElement": 1})
        self.assertEqual(states(doc), {})
        self.assertEqual(self.ok(doc, "concept.generate").undo_steps, 0)

    def test_only_some_rooms(self):
        doc = fresh()
        move_boundary(doc, "quarto1", "quarto2", 9.55)
        move_boundary(doc, "garagem", "sala", 5.3)
        preview = run(doc, "concept.generate", {"only": ["quarto1"]}, preview=True)
        self.assertEqual(preview.data["will"], {"walls": {"update": 1}, "doors": {"update": 1},
                                                "windows": {"update": 1}, "spaces": {"update": 1},
                                                "floors": {"update": 1}})   # (0.663: its floor follows)
        self.ok(doc, "concept.generate", {"only": ["quarto1"]})
        self.assertEqual(wall_axis(doc, "quarto1|quarto2")[::2], [9.55, 9.55])
        self.assertEqual(wall_axis(doc, "garagem|sala")[::2], [5.05, 5.05])      # (not asked for: as it was)
        self.assertEqual(len(doc.grids), 14)                             # (the axes are the whole plan's)
        result = self.ok(doc, "concept.generate")
        self.assertEqual(counts(result)["walls"], {"updated": 1, "kept": 16})
        self.assertEqual(wall_axis(doc, "garagem|sala")[::2], [5.3, 5.3])

    def test_locked_independent_and_back(self):
        doc = fresh()
        wall = link(doc, "wall", "quarto1|quarto2")
        other = link(doc, "wall", "garagem|sala")
        self.ok(doc, "concept.link.state", {"guids": [wall.guid], "state": "locked"})
        self.ok(doc, "concept.link.state", {"guids": [other.guid], "state": "independent"})
        move_boundary(doc, "quarto1", "quarto2", 9.55)
        move_boundary(doc, "garagem", "sala", 5.3)
        result = self.ok(doc, "concept.generate")
        self.assertEqual(counts(result)["walls"], {"kept": 17})
        self.assertEqual(wall_axis(doc, "quarto1|quarto2")[::2], [9.25, 9.25])
        self.assertEqual(wall_axis(doc, "garagem|sala")[::2], [5.05, 5.05])
        self.assertEqual(concept_bim.link_state(doc, link(doc, "wall", "quarto1|quarto2"))[0], "locked")
        self.assertEqual(concept_bim.link_state(doc, link(doc, "wall", "garagem|sala"))[0], "independent")
        self.ok(doc, "concept.link.state", {"guids": [wall.guid], "state": "associative"})
        result = self.ok(doc, "concept.generate")
        self.assertEqual(counts(result)["walls"], {"updated": 1, "kept": 16})    # (follows the Concept again)
        self.assertEqual(wall_axis(doc, "quarto1|quarto2")[::2], [9.55, 9.55])

    def test_a_room_renamed_in_the_model_and_in_the_concept(self):
        doc = fresh()
        room = link(doc, "space", "sala")
        bim.set_room(doc, room.guid, name="Sala grande")
        self.assertEqual(states(doc), {("space", "sala"): ("manual", ["name"])})
        self.ok(doc, "concept.space.update", {"uid": "quarto1", "name": "Quarto das crianças"})
        result = self.ok(doc, "concept.generate")
        self.assertEqual(counts(result)["spaces"], {"updated": 1, "kept": 10})
        self.assertEqual(doc.ifc.by_guid(room.guid).LongName, "Sala grande")     # (the architect's stays)
        self.assertEqual(doc.ifc.by_guid(link(doc, "space", "quarto1").guid).LongName, "Quarto das crianças")


class BackFromTheModel(Base):
    def test_a_wall_moved(self):
        doc = fresh()
        wall = link(doc, "wall", "quarto1|quarto2")
        m = np.eye(4)
        m[0, 3] = 0.20
        bim.transform_objects(doc, [wall.guid], m, "mover")
        mark = doc.undo_mark()
        result = self.ok(doc, "concept.adopt")
        self.assertEqual((result.data["moved"], result.data["left"]), ([wall.guid], []))
        self.assertEqual(doc.undo_mark(), mark + 1)
        self.assertEqual(doc.concept.spaces["quarto1"].rect, [6.2, 6.5, 9.45, 10.9])
        self.assertEqual(doc.concept.spaces["quarto2"].rect, [9.45, 6.5, 12.45, 10.9])
        self.assertEqual(states(doc), {})                                # (the Concept and the model agree again)
        self.assertNotIn("walls", run(doc, "concept.generate", preview=True).data["will"])
        self.assertEqual(wall_axis(doc, "quarto1|quarto2")[::2], [9.45, 9.45])   # (the model was not touched)
        doc.undo()
        self.assertEqual(doc.concept.spaces["quarto1"].rect, [6.2, 6.5, 9.25, 10.9])

    def test_a_type_a_name_and_a_door(self):
        doc = fresh()
        wall, room, door = link(doc, "wall", "garagem|sala"), link(doc, "space", "sala"), link(doc, "door", "r11")
        bim.set_type(doc, wall.guid, catalog.BY_KEY["parede_alv_20"])
        bim.set_room(doc, room.guid, name="Sala grande")
        bim.move_filling(doc, door.guid, s=doc.ifc.filling_state(door.guid)["s"] + 0.5)
        result = self.ok(doc, "concept.adopt")
        self.assertEqual((result.data["types"], result.data["names"], result.data["doors"]),
                         ([wall.guid], [room.guid], [door.guid]))
        concept = doc.concept
        self.assertEqual(concept.boundaries["garagem|sala"].wall_type, "parede_alv_20")
        self.assertEqual(concept.spaces["sala"].name, "Sala grande")
        self.assertGreater(concept.relations["r11"].position, 0.6)
        self.assertEqual(states(doc), {})
        # (0.663) the wall is now thicker in the Concept too: the floors beside it are to be drawn to its faces
        self.assertEqual(run(doc, "concept.generate", preview=True).data["will"], {"floors": {"update": 2}})

    def test_what_cannot_be_read_back_is_said(self):
        doc = fresh()
        wall = link(doc, "wall", "is_comum|is_suite")
        a = np.radians(10.0)
        m = np.eye(4)
        m[:2, :2] = [[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]]
        bim.transform_objects(doc, [wall.guid], m, "rodar")
        before = data.to_dict(doc.concept)
        result = self.ok(doc, "concept.adopt")
        self.assertEqual(result.data["left"], [[wall.guid, "turned"]])
        self.assertEqual(data.to_dict(doc.concept)["spaces"], before["spaces"])
        self.assertEqual(states(doc), {("wall", "is_comum|is_suite"): ("manual", ["geometry"])})


# ---------------------------------------------------------------- the reference project's scenarios

class Scenarios(Base):
    def load(self, sketch=False):
        doc = Document()
        self.ok(doc, "concept.sample.load", {"sketch": sketch})
        return doc

    def test_1_valid(self):
        doc = self.load()
        self.assertEqual(self.ok(doc, "concept.validate").data, {"errors": 0, "warnings": 0, "infos": 0,
                                                                 "issues": []})
        self.assertEqual(len(doc.concept.spaces), 12)
        self.assertAlmostEqual(doc.concept.programmed_area(), 161.0)

    def test_2_overlaps(self):
        doc = self.load()
        self.ok(doc, "concept.space.move", {"uids": ["quarto2"], "dx": -0.6, "dy": 0.0})
        found = self.ok(doc, "concept.validate").data
        self.assertEqual(found["errors"], 1)
        self.assertEqual((found["issues"][0]["code"], found["issues"][0]["spaces"]), ("overlap",
                                                                                      ["quarto1", "quarto2"]))
        self.refused(doc, "concept.generate", {}, "blocked")
        solved = self.ok(doc, "concept.regularise")                      # the engine takes the overlap away…
        self.assertEqual((solved.data["status"], solved.data["errors"]), ("valid", 0))
        self.assertIn("leftover_gap", [i["code"] for i in solved.data["issues"]])    # …and says what it left
        self.assertTrue(self.ok(doc, "concept.generate").ok)

    def test_3_area_not_enough(self):
        doc = self.load()
        self.ok(doc, "concept.space.update", {"uid": "quarto1", "min_area": 16.0})
        found = self.ok(doc, "concept.validate").data
        self.assertEqual([(i["code"], i["severity"]) for i in found["issues"]], [("min_area", "warning")])
        self.assertTrue(run(doc, "concept.generate", preview=True).data["blocked"] == [])   # (a wish: it warns)
        self.ok(doc, "concept.space.update", {"uid": "quarto1", "must": ["min_area"]})       # an obligation:
        found = self.ok(doc, "concept.validate").data
        self.assertEqual([(i["code"], i["severity"]) for i in found["issues"]], [("min_area", "error")])
        self.refused(doc, "concept.generate", {}, "blocked")             # …never let go of in silence

    def test_4_locked_rooms(self):
        doc = self.load(sketch=True)
        self.ok(doc, "concept.space.update", {"uids": ["sala", "suite"], "locked": True})
        boxes = {u: doc.concept.spaces[u].sketch_box() for u in ("sala", "suite")}
        self.ok(doc, "concept.regularise")
        for uid, box in boxes.items():
            for got, want in zip(doc.concept.spaces[uid].rect, box):
                self.assertAlmostEqual(got, want, places=9)              # (a locked room is not moved a millimetre)

    def test_5_relations_that_cannot_both_be(self):
        doc = self.load()
        self.ok(doc, "concept.relation.create", {"a": "quarto1", "b": "quarto2", "kind": "apart", "required": True,
                                                 "min_dist": 3.0})
        self.ok(doc, "concept.relation.create", {"a": "quarto1", "b": "quarto2", "kind": "adjacent",
                                                 "required": True})
        solved = self.ok(doc, "concept.regularise")
        self.assertEqual(solved.data["status"], "invalid")               # (said, not quietly relaxed)
        self.assertGreaterEqual(solved.data["errors"], 1)
        result = self.refused(doc, "concept.generate", {}, "blocked")
        self.assertIn("Afastamento", result.message)

    def test_6_open_space(self):
        doc = self.load()
        self.ok(doc, "concept.generate")
        self.assertEqual([k.source for k in links(doc, "separator")], ["jantar|sala"])
        self.assertAlmostEqual(concept_bim.measured(doc)["sala"] + concept_bim.measured(doc)["jantar"], 40.0,
                               delta=0.5)

    def test_7_changed_by_hand_after_generating(self):
        doc = self.load()
        self.ok(doc, "concept.generate")
        wall, door, room = link(doc, "wall", "quarto1|quarto2"), link(doc, "door", "r10"), link(doc, "space",
                                                                                               "suite")
        m = np.eye(4)
        m[0, 3] = 0.15
        bim.transform_objects(doc, [wall.guid], m, "mover")
        bim.move_filling(doc, door.guid, s=doc.ifc.filling_state(door.guid)["s"] + 0.3)
        bim.set_room(doc, room.guid, name="Suite principal")
        own = bim.add_wall(doc, np.array((1.0, 1.0, 0.0)), np.array((3.0, 1.0, 0.0)), catalog.BY_KEY["parede_alv_15"])
        was = {g: concept_bim._now(doc, k) for g, k in ((k.guid, k) for k in (wall, door, room))}
        self.ok(doc, "concept.space.update", {"uid": "quarto2", "name": "Quarto de hóspedes"})
        move_boundary(doc, "garagem", "sala", 5.3)
        self.ok(doc, "concept.generate")
        for k in (wall, door, room):                                     # (everything changed by hand: as left)
            self.assertEqual(concept_bim._now(doc, link(doc, k.kind, k.source)), was[k.guid], k.kind)
        self.assertIsNotNone(doc.ifc.by_guid(own if isinstance(own, str) else own[0]))   # (and what was drawn)
        self.assertEqual(wall_axis(doc, "garagem|sala")[::2], [5.3, 5.3])
        self.assertEqual(doc.ifc.by_guid(link(doc, "space", "quarto2").guid).LongName, "Quarto de hóspedes")

    def test_8_part_of_it_generated_again(self):
        doc = self.load()
        self.ok(doc, "concept.generate")
        made = ids(doc)
        move_boundary(doc, "jantar", "cozinha", 13.5)
        move_boundary(doc, "garagem", "sala", 5.3)
        result = self.ok(doc, "concept.generate", {"only": ["cozinha"]})
        self.assertEqual(counts(result)["walls"], {"updated": 1, "kept": 16})
        self.assertEqual(ids(doc), made)                                 # (the same elements, every one)
        self.assertEqual(wall_axis(doc, "cozinha|jantar")[::2], [13.5, 13.5])
        self.assertEqual(wall_axis(doc, "garagem|sala")[::2], [5.05, 5.05])      # (the rest waits to be asked)
        self.assertEqual(states(doc), {})


# ---------------------------------------------------------------- many rooms

class Repeated(Base):
    def test_generating_twice_gives_the_same(self):
        """The same sketch made regular and generated in two projects: the same elements, of the same types, in
        the same places (their GlobalIds apart, which are each project's own)."""
        def made(doc):
            guids = {k.guid for k in doc.concept.links}

            def plain(value):
                if isinstance(value, dict):
                    return {k: plain(v) for k, v in sorted(value.items())}
                if isinstance(value, (list, tuple)):
                    return [plain(v) for v in value]
                if isinstance(value, float):
                    return round(value, 6)
                return "<guid>" if value in guids else value
            return sorted((k.kind, k.source, k.state, json.dumps(plain(k.base), sort_keys=True, default=str))
                          for k in doc.concept.links)

        first, second = fresh(sketch=True), fresh(sketch=True)
        self.assertEqual(made(first), made(second))
        self.assertEqual(len(made(first)), 74)
        self.assertEqual({u: s.rect for u, s in first.concept.spaces.items()},
                         {u: s.rect for u, s in second.concept.spaces.items()})
        self.assertEqual(concept_bim.measured(first), concept_bim.measured(second))


class Offline(Base):
    def test_the_whole_flow_with_the_network_refused(self):
        """Nothing of the Concept reaches for the network: with every socket refused, the house is sketched, made
        regular, generated, changed, generated again, saved and opened."""
        import socket
        from unittest import mock

        def refused(*_args, **_more):
            raise AssertionError("the network was reached for")

        with mock.patch.object(socket, "socket", refused), mock.patch.object(socket, "create_connection", refused), \
                mock.patch.object(socket, "getaddrinfo", refused):
            doc = Document()
            self.ok(doc, "concept.sample.load", {"sketch": True})
            self.assertEqual(self.ok(doc, "concept.regularise").data["status"], "valid")
            self.ok(doc, "concept.validate")
            self.ok(doc, "concept.generate")
            self.assertEqual(census(doc), T3)
            self.ok(doc, "concept.space.update", {"uid": "sala", "name": "Sala comum"})
            self.ok(doc, "concept.generate")
            path = os.path.join(tempfile.mkdtemp(), "casa.ifc")
            doc.save(path)
            again = Document()
            again.open(path)
            self.assertEqual(self.ok(again, "concept.generate").undo_steps, 0)
            doc.undo()
            doc.redo()
            self.assertEqual(census(doc), T3)


class Stress(Base):
    def one(self, count, limit):
        doc = Document()
        concept_doc.apply(doc, "plano", samples.grid_plan(count, crooked=0.1))
        self.assertEqual(self.ok(doc, "concept.regularise").data["status"], "valid")
        started = time.perf_counter()
        result = self.ok(doc, "concept.generate")
        took = time.perf_counter() - started
        self.assertEqual(result.data["refused"], [])
        self.assertEqual(result.data["spaces"]["created"], count)
        self.assertGreaterEqual(result.data["walls"]["created"], count)
        self.assertGreaterEqual(result.data["doors"]["created"], count - 4)
        self.assertEqual(len(doc.ifc.file.by_type("IfcSpace")), count)
        self.assertLess(took, limit, "{} rooms: {:.1f} s".format(count, took))
        again = self.ok(doc, "concept.generate")
        self.assertEqual(again.undo_steps, 0)
        self.assertEqual(states(doc), {})
        doc.undo()
        self.assertEqual(len(doc.ifc.file.by_type("IfcWall")), 0)

    def test_10_rooms(self):
        self.one(10, 20.0)

    def test_25_rooms(self):
        self.one(25, 30.0)

    def test_50_rooms(self):
        self.one(50, 45.0)

    def test_100_rooms(self):
        self.one(100, 90.0)


if __name__ == "__main__":
    unittest.main()
