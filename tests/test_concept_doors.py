"""0.665 — Which way a door opens, worked out: into the room it serves, its leaf against the nearer wall; in a
building open to the public the ways out open outwards. Turned by hand it stays as it was put. In the model the
door is made that way — and turned in place (the same door) when the Concept changes."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))
os.environ.setdefault("ARQSYNTH_HOME", os.path.join(tempfile.gettempdir(), "arqsynth_test_home"))

from arqbim.core.concept import doors, topology, validate  # noqa: E402
from arqbim.core.concept.data import EXTERIOR, Concept, Relation, Space  # noqa: E402
from arqbim.i18n import _STRINGS  # noqa: E402
from arqbim.model import bim, commands, concept_bim, concept_commands  # noqa: E402,F401
from arqbim.model.document import Document  # noqa: E402

WIDTH = 0.80


def run(doc, command, params=None, **more):
    return commands.run(doc, command, params or {}, **more)


def room(uid, box, use="", **more):
    return Space(uid=uid, name=uid, use=use, rect=list(box), x=(box[0] + box[2]) / 2.0, y=(box[1] + box[3]) / 2.0,
                 w=box[2] - box[0], h=box[3] - box[1], **more)


def plan(*rooms, relations=(), **profile):
    concept = Concept()
    for space in rooms:
        concept.spaces[space.uid] = space
    for index, rel in enumerate(relations):
        rel.uid = rel.uid or "r{}".format(index)
        concept.relations[rel.uid] = rel
    for key, value in profile.items():
        setattr(concept.profile, key, value)
    return concept


def access(a, b=EXTERIOR, **more):
    return Relation(uid=more.pop("uid", ""), a=a, b=b, kind="access", **more)


def seg_of(concept, rel, uid=""):
    topo = topology.build(validate.boxes_of(concept), concept.profile.snap * 2.0)
    if rel.b != EXTERIOR:
        return topo.of(rel.pair())[0]
    return next(s for s in topo.segments if not s.shared and rel.a in (s.a, s.b) and (not uid or s.uid == uid))


def inside(box, point, tol=1e-6):
    return box[0] - tol <= point[0] <= box[2] + tol and box[1] - tol <= point[1] <= box[3] + tol


# a corridor along the south, a bedroom and its bathroom above it:
#   y 6 ┌───────────┬───────┐
#       │  quarto   │  wc   │
#   y 2 ├───────────┴───────┤
#       │      corredor     │
#   y 0 └───────────────────┘
#       x 0         4       6
CORRIDOR, BEDROOM, BATH = (0.0, 0.0, 6.0, 2.0), (0.0, 2.0, 4.0, 6.0), (4.0, 2.0, 6.0, 6.0)


def flat(**profile):
    rels = [access("corredor", "quarto", uid="cq"), access("quarto", "wc", uid="qw"), access("corredor", uid="in")]
    return plan(room("corredor", CORRIDOR, "circulacao"), room("quarto", BEDROOM, "quarto"),
                room("wc", BATH, "sanitario"), relations=rels, **profile)


# ---------------------------------------------------------------- the rules, without a model

class Rules(unittest.TestCase):
    def swing(self, concept, uid, centre, rule=doors.IN, seg_uid=""):
        rel = concept.relations[uid]
        seg = seg_of(concept, rel, seg_uid)
        return seg, doors.swing(concept, rel, seg, centre, WIDTH, rule)

    def test_into_the_room_it_serves(self):
        concept = flat()
        seg, found = self.swing(concept, "cq", 2.0)
        self.assertEqual((found.into, found.into_by_hand, found.hinge_by_hand), ("quarto", False, False))
        _hinge, _latch, opened = doors.leaf(seg, 2.0, WIDTH, found)
        self.assertTrue(inside(BEDROOM, opened), opened)             # (the open leaf is in the bedroom)
        self.assertFalse(inside(CORRIDOR, opened))
        seg, found = self.swing(concept, "qw", 4.0)                  # from the bedroom into its bathroom
        self.assertEqual(found.into, "wc")
        self.assertTrue(inside(BATH, doors.leaf(seg, 4.0, WIDTH, found)[2]))

    def test_how_much_a_room_is_arrived_at(self):
        ranks = [doors.rank(room("a", BEDROOM, use)) for use in ("circulacao", "estar", "quarto", "", "sanitario")]
        self.assertEqual(ranks, [0, 1, 2, 2, 3])
        self.assertEqual(doors.rank(room("p", BEDROOM, "quarto", exterior=True)), -1)
        self.assertEqual(doors.rank(None), -1)

    def test_two_rooms_alike_the_end_of_the_way_then_the_smaller(self):
        # two bedrooms side by side; the big one also has the corridor's door: the door between them opens into
        # the small one, which is reached only through it
        big, small = (0.0, 2.0, 4.0, 6.0), (4.0, 2.0, 6.0, 6.0)
        rels = [access("a", "b", uid="ab"), access("corredor", "a", uid="ca")]
        concept = plan(room("corredor", CORRIDOR, "circulacao"), room("a", big, "quarto"), room("b", small, "quarto"),
                       relations=rels)
        self.assertEqual(self.swing(concept, "ab", 4.0)[1].into, "b")
        concept.relations["cb"] = access("corredor", "b", uid="cb")      # (as many doors each: the smaller)
        self.assertEqual(self.swing(concept, "ab", 4.0)[1].into, "b")
        concept.relations["cb2"] = access("corredor", "b", uid="cb2")    # (b now a room others pass through)
        self.assertEqual(self.swing(concept, "ab", 4.0)[1].into, "a")

    def test_the_leaf_against_the_nearer_wall(self):
        concept = flat()
        # the door between the corridor and the bedroom, along x from 0 to 4 (the bedroom's walls)
        self.assertEqual(self.swing(concept, "cq", 0.8)[1].hinge, doors.LO)
        self.assertEqual(self.swing(concept, "cq", 3.2)[1].hinge, doors.HI)
        self.assertEqual(self.swing(concept, "cq", 2.0)[1].hinge, doors.LO)      # (the middle: the start, always)
        seg, found = self.swing(concept, "cq", 3.2)
        hinge, latch, opened = doors.leaf(seg, 3.2, WIDTH, found)
        self.assertEqual([round(v, 6) for v in hinge + latch], [3.6, 2.0, 2.8, 2.0])     # (hinges near x = 4)
        self.assertEqual(tuple(round(v, 6) for v in opened), (3.6, 2.8))         # (open, square to the wall)

    def test_the_nearer_wall_is_the_one_of_the_room_it_opens_into(self):
        # the way in, in the corridor's south wall, 6 m long; the door at x = 3,5: nearer the east end
        concept = flat()
        seg, found = self.swing(concept, "in", 3.5, seg_uid="corredor|S")
        self.assertEqual((found.into, found.hinge), ("corredor", doors.HI))
        self.assertTrue(inside(CORRIDOR, doors.leaf(seg, 3.5, WIDTH, found)[2]))
        # the door of the bedroom, turned to open into the corridor: the corridor's walls count (0 … 6), not the
        # bedroom's (0 … 4) — at x = 2,6 the bedroom's east wall is nearer, the corridor's west one is
        concept.relations["cq"].opens = "corredor"
        self.assertEqual(self.swing(concept, "cq", 2.6)[1].hinge, doors.LO)
        concept.relations["cq"].opens = ""
        self.assertEqual(self.swing(concept, "cq", 2.6)[1].hinge, doors.HI)

    def test_housing_the_way_in_opens_inwards(self):
        concept = flat()
        for side in ("corredor|S", "corredor|W"):
            seg, found = self.swing(concept, "in", 1.0, seg_uid=side)
            self.assertEqual(found.into, "corredor", side)
            self.assertTrue(inside(CORRIDOR, doors.leaf(seg, 1.0, WIDTH, found)[2]), side)

    def test_open_to_the_public_the_ways_out_open_outwards(self):
        concept = flat()
        for side in ("corredor|S", "corredor|W"):
            seg, found = self.swing(concept, "in", 1.0, doors.EXITS_OUT, side)
            self.assertEqual(found.into, EXTERIOR, side)
            self.assertFalse(inside(CORRIDOR, doors.leaf(seg, 1.0, WIDTH, found)[2], -1e-6), side)
        # (its leaf still against the nearer wall of the room it leaves)
        self.assertEqual(self.swing(concept, "in", 5.0, doors.EXITS_OUT, "corredor|S")[1].hinge, doors.HI)
        # the doors inside stay as in housing
        self.assertEqual(self.swing(concept, "cq", 2.0, doors.EXITS_OUT)[1].into, "quarto")
        self.assertEqual(self.swing(concept, "qw", 4.0, doors.EXITS_OUT)[1].into, "wc")

    def test_a_patio_is_outside(self):
        patio = (0.0, -3.0, 6.0, 0.0)
        concept = plan(room("corredor", CORRIDOR, "circulacao"), room("patio", patio, "", exterior=True),
                       relations=[access("corredor", "patio", uid="cp")])
        self.assertEqual(self.swing(concept, "cp", 3.0)[1].into, "corredor")
        self.assertEqual(self.swing(concept, "cp", 3.0, doors.EXITS_OUT)[1].into, "patio")

    def test_a_room_for_many_people_opens_the_way_they_leave(self):
        self.assertEqual(doors.CROWD, 50)
        concept = flat()
        concept.spaces["quarto"].occupancy = 50                      # (not more than 50: as any room)
        self.assertEqual(self.swing(concept, "cq", 2.0, doors.EXITS_OUT)[1].into, "quarto")
        concept.spaces["quarto"].occupancy = 51
        self.assertEqual(self.swing(concept, "cq", 2.0, doors.EXITS_OUT)[1].into, "corredor")
        self.assertEqual(self.swing(concept, "qw", 4.0, doors.EXITS_OUT)[1].into, "wc")      # (out of the many)
        self.assertEqual(self.swing(concept, "cq", 2.0, doors.IN)[1].into, "quarto")         # (housing: no)
        concept.spaces["corredor"].occupancy = 200                   # both: towards the passage
        self.assertEqual(self.swing(concept, "cq", 2.0, doors.EXITS_OUT)[1].into, "corredor")

    def test_which_rule(self):
        concept = Concept()
        self.assertEqual(doors.rule_of(concept), doors.IN)
        self.assertEqual(doors.rule_of(concept, "habitacao"), doors.IN)
        self.assertEqual(doors.rule_of(concept, "habitacao_coletiva"), doors.IN)
        self.assertEqual(doors.rule_of(concept, "escola"), doors.EXITS_OUT)
        concept.profile.door_swing = doors.EXITS_OUT
        self.assertEqual(doors.rule_of(concept, "habitacao"), doors.EXITS_OUT)
        concept.profile.door_swing = doors.IN
        self.assertEqual(doors.rule_of(concept, "escola"), doors.IN)
        concept.profile.door_swing = "?"                             # (not one of the rules: the building's)
        self.assertEqual(doors.rule_of(concept, "escola"), doors.EXITS_OUT)
        self.assertEqual(concept_bim.door_rule(Concept()), doors.IN)         # (no typology said: a house)

    def test_by_hand_it_stays(self):
        concept = flat()
        rel = concept.relations["cq"]
        rel.opens, rel.hinge = "corredor", doors.HI
        for centre in (0.8, 2.0, 3.2):
            found = self.swing(concept, "cq", centre)[1]
            self.assertEqual((found.into, found.hinge, found.into_by_hand, found.hinge_by_hand),
                             ("corredor", doors.HI, True, True))
        self.assertEqual(found.token(), "corredor:hi")
        rel.opens = "wc"                                             # (a room that is not one of its two: the rules)
        found = self.swing(concept, "cq", 2.0)[1]
        self.assertEqual((found.into, found.into_by_hand), ("quarto", False))

    def test_turned(self):
        concept = flat()
        rel = concept.relations["cq"]
        seg = seg_of(concept, rel)
        turn = lambda what: doors.flipped(concept, rel, seg, 0.8, WIDTH, doors.IN, what)     # noqa: E731
        self.assertEqual(turn("side"), ("corredor", ""))
        self.assertEqual(turn("hinge"), ("", doors.HI))
        rel.opens, rel.hinge = "corredor", doors.HI
        self.assertEqual(turn("side"), ("", doors.HI))               # (back into the bedroom: the rules' again)
        self.assertEqual(turn("hinge"), ("corredor", ""))            # (back against the nearer wall: the rules')
        self.assertEqual(turn("auto"), ("", ""))
        self.assertEqual(doors.other_side(seg, "quarto"), "corredor")

    def test_no_text_is_missing(self):
        for key in ("concept.err.door_opens", "concept.err.door_none", "concept.ui.door.opens",
                    "concept.ui.door.by_rule.in", "concept.ui.door.by_rule.exits_out", "concept.ui.door.by_hand",
                    "concept.ui.door.flip", "concept.ui.door.flip_side", "concept.ui.door.flip_hinge",
                    "concept.ui.door.flip_auto", "concept.hint.flip_side", "concept.hint.flip_hinge",
                    "concept.ui.profile.door_swing", "concept.ui.door_swing.auto", "concept.ui.door_swing.in",
                    "concept.ui.door_swing.exits_out", "concept.ui.profile_tip.door_swing",
                    "concept.ui.room.occupancy", "concept.ui.room.occupancy_tip"):
            self.assertIn(key, _STRINGS)
            self.assertTrue(all(_STRINGS[key]), key)


# ---------------------------------------------------------------- the commands

class Base(unittest.TestCase):
    def ok(self, doc, command, params=None, **more):
        result = run(doc, command, params, **more)
        self.assertTrue(result.ok, "{}: {} {}".format(command, result.error, result.message))
        return result

    def no(self, doc, command, params, error):
        result = run(doc, command, params)
        self.assertFalse(result.ok, command)
        self.assertEqual(result.error, error, result.message)
        self.assertTrue(result.message)
        return result

    def house(self):
        doc = Document()
        self.ok(doc, "concept.sample.load", {"sketch": False})
        return doc

    def rule(self, doc, uid):
        concept = doc.concept
        found = concept_bim.door_swing(concept, concept_bim._topo_of(concept), concept.relations[uid])
        return found.into, found.hinge

    def model(self, doc, uid):
        """(the room the generated door opens into, the jamb its hinges are on) read back from the model."""
        concept = doc.concept
        link = next(k for k in concept.links if k.kind == "door" and k.source == uid)
        seg, _key, _width, centre = concept_bim.door_seat(concept, concept_bim._topo_of(concept),
                                                          concept.relations[uid])
        opens, jamb = doc.ifc.door_swing_points(link.guid)
        opens, jamb = concept.frame.from_plan(opens), concept.frame.from_plan(jamb)
        into = seg.b if (opens[0] if seg.orient == "v" else opens[1]) > seg.c else seg.a
        return into, (doors.LO if (jamb[1] if seg.orient == "v" else jamb[0]) < centre else doors.HI)

    def doors(self, doc):
        return {k.source: k.guid for k in doc.concept.links if k.kind == "door"}


class Commands(Base):
    def test_the_house_opens_into_its_rooms(self):
        doc = self.house()
        found = {uid: self.rule(doc, uid)[0] for uid in ("r00", "r01", "r08", "r09", "r10", "r11", "r04")}
        self.assertEqual(found, {"r00": "sala", "r01": "sala", "r08": "suite", "r09": "is_suite", "r10": "is_comum",
                                 "r11": "quarto1", "r04": "cozinha"})

    def test_turned_and_given_back(self):
        doc = self.house()
        r = self.ok(doc, "concept.door.flip", {"relation": "r11", "what": "side"})
        self.assertEqual(r.data, {"relation": "r11"})
        self.assertEqual((doc.concept.relations["r11"].opens, self.rule(doc, "r11")[0]), ("circulacao", "circulacao"))
        before = self.rule(doc, "r11")[1]
        self.ok(doc, "concept.door.flip", {"relation": "r11", "what": "hinge"})
        self.assertNotEqual(self.rule(doc, "r11")[1], before)
        self.assertIn(doc.concept.relations["r11"].hinge, (doors.LO, doors.HI))
        self.ok(doc, "concept.door.flip", {"relation": "r11", "what": "auto"})
        rel = doc.concept.relations["r11"]
        self.assertEqual((rel.opens, rel.hinge, self.rule(doc, "r11")[0]), ("", "", "quarto1"))
        self.assertEqual(self.ok(doc, "concept.door.flip", {"relation": "r11", "what": "auto"}).data, {})
        # turned twice it is the rules' again
        self.ok(doc, "concept.door.flip", {"relation": "r11", "what": "side"})
        self.ok(doc, "concept.door.flip", {"relation": "r11", "what": "side"})
        self.assertEqual(doc.concept.relations["r11"].opens, "")

    def test_undone_in_one_step(self):
        doc = self.house()
        self.ok(doc, "concept.door.flip", {"relation": "r11", "what": "side"})
        self.assertEqual(doc.concept.relations["r11"].opens, "circulacao")
        doc.undo()
        self.assertEqual(doc.concept.relations["r11"].opens, "")

    def test_what_cannot_be_turned(self):
        doc = self.house()
        self.no(doc, "concept.door.flip", {"relation": "nenhuma", "what": "side"}, "not_found")
        near = next(uid for uid, r in doc.concept.relations.items() if r.kind not in ("access", "circulation"))
        self.no(doc, "concept.door.flip", {"relation": near, "what": "side"}, "precondition")
        self.assertFalse(run(doc, "concept.door.flip", {"relation": "r11", "what": "outra"}).ok)

    def test_said_in_the_relation(self):
        doc = self.house()
        self.ok(doc, "concept.relation.update", {"uid": "r11", "opens": "circulacao", "hinge": "hi"})
        self.assertEqual(self.rule(doc, "r11"), ("circulacao", "hi"))
        self.no(doc, "concept.relation.update", {"uid": "r11", "opens": "sala"}, "invalid_params")
        self.assertFalse(run(doc, "concept.relation.update", {"uid": "r11", "hinge": "meio"}).ok)
        self.ok(doc, "concept.relation.update", {"uid": "r11", "opens": "", "hinge": ""})
        self.assertEqual(self.rule(doc, "r11")[0], "quarto1")

    def test_the_profile_says_the_rule(self):
        doc = self.house()
        self.assertEqual(concept_bim.door_rule(doc.concept), doors.IN)       # (a house)
        self.ok(doc, "concept.profile.set", {"door_swing": "exits_out"})
        self.assertEqual(concept_bim.door_rule(doc.concept), doors.EXITS_OUT)
        self.assertEqual(self.rule(doc, "r00")[0], EXTERIOR)                 # (the way in: outwards)
        self.assertEqual(self.rule(doc, "r04")[0], "patio")
        self.assertEqual(self.rule(doc, "r11")[0], "quarto1")                # (the others as they were)
        self.assertFalse(run(doc, "concept.profile.set", {"door_swing": "para_cima"}).ok)
        self.ok(doc, "concept.profile.set", {"door_swing": ""})
        self.assertEqual(self.rule(doc, "r00")[0], "sala")

    def test_a_room_for_many_people(self):
        doc = self.house()
        self.ok(doc, "concept.profile.set", {"door_swing": "exits_out"})
        self.ok(doc, "concept.space.update", {"uid": "quarto1", "occupancy": 80})
        self.assertEqual(self.rule(doc, "r11")[0], "circulacao")
        self.ok(doc, "concept.profile.set", {"door_swing": "in"})
        self.assertEqual(self.rule(doc, "r11")[0], "quarto1")

    def test_the_leaf_follows_the_door_along_its_wall(self):
        doc = self.house()
        self.ok(doc, "concept.door.place", {"boundary": "circulacao|quarto1", "position": 0.15})
        self.assertEqual(self.rule(doc, "r11"), ("quarto1", doors.LO))
        self.ok(doc, "concept.door.place", {"boundary": "circulacao|quarto1", "position": 0.85})
        self.assertEqual(self.rule(doc, "r11"), ("quarto1", doors.HI))
        self.ok(doc, "concept.door.flip", {"relation": "r11", "what": "hinge"})          # by hand: it stays
        self.ok(doc, "concept.door.place", {"boundary": "circulacao|quarto1", "position": 0.15})
        self.assertEqual(self.rule(doc, "r11"), ("quarto1", doors.LO))
        self.assertEqual(doc.concept.relations["r11"].hinge, doors.LO)


# ---------------------------------------------------------------- the model

class Model(Base):
    def generated(self):
        doc = self.house()
        self.ok(doc, "concept.generate")
        return doc

    def test_generated_as_the_rules_say(self):
        doc = self.generated()
        made = self.doors(doc)
        self.assertEqual(len(made), 11)
        for uid in made:
            self.assertEqual(self.model(doc, uid), self.rule(doc, uid), uid)
        # nothing to do the second time
        r = self.ok(doc, "concept.generate")
        self.assertEqual(r.data["doors"], {"created": 0, "updated": 0, "removed": 0, "kept": 11})

    def test_a_door_near_a_corner_has_its_leaf_on_that_wall(self):
        doc = self.house()
        self.ok(doc, "concept.door.place", {"boundary": "circulacao|quarto1", "position": 0.85})
        self.ok(doc, "concept.door.place", {"boundary": "circulacao|quarto2", "position": 0.15})
        self.ok(doc, "concept.generate")
        self.assertEqual(self.model(doc, "r11"), ("quarto1", doors.HI))
        self.assertEqual(self.model(doc, "r12"), ("quarto2", doors.LO))

    def test_turned_it_is_the_same_door(self):
        doc = self.generated()
        made = self.doors(doc)
        count = len(doc.ifc.file.by_type("IfcDoor"))
        self.ok(doc, "concept.door.flip", {"relation": "r11", "what": "side"})
        self.ok(doc, "concept.door.flip", {"relation": "r00", "what": "hinge"})
        r = self.ok(doc, "concept.generate")
        self.assertEqual(r.data["doors"], {"created": 0, "updated": 2, "removed": 0, "kept": 9})
        self.assertEqual(self.doors(doc), made)
        self.assertEqual(len(doc.ifc.file.by_type("IfcDoor")), count)
        for uid in made:
            self.assertEqual(self.model(doc, uid), self.rule(doc, uid), uid)
        self.assertEqual(self.model(doc, "r11")[0], "circulacao")
        self.ok(doc, "concept.door.flip", {"relation": "r11", "what": "auto"})
        r = self.ok(doc, "concept.generate")
        self.assertEqual(r.data["doors"]["updated"], 1)
        self.assertEqual(self.model(doc, "r11")[0], "quarto1")
        self.assertEqual(self.doors(doc), made)

    def test_open_to_the_public_the_ways_out_are_turned(self):
        doc = self.generated()
        made = self.doors(doc)
        self.ok(doc, "concept.profile.set", {"door_swing": "exits_out"})
        r = self.ok(doc, "concept.generate")
        self.assertEqual(r.data["doors"], {"created": 0, "updated": 2, "removed": 0, "kept": 9})
        self.assertEqual(self.doors(doc), made)
        self.assertEqual(self.model(doc, "r00")[0], EXTERIOR)
        self.assertEqual(self.model(doc, "r04")[0], "patio")
        for uid in made:
            self.assertEqual(self.model(doc, uid), self.rule(doc, uid), uid)

    def test_a_door_turned_in_the_model_is_left_alone_and_adopted(self):
        doc = self.generated()
        guid = self.doors(doc)["r11"]
        doc.ifc.flip_door(guid, False, True, "pt")                   # in the model: it opens to the other side
        self.assertEqual(self.model(doc, "r11")[0], "circulacao")
        r = self.ok(doc, "concept.generate")
        self.assertEqual(r.data["doors"]["updated"], 0)
        self.assertEqual(self.model(doc, "r11")[0], "circulacao")    # (the Concept did not ask for another)
        r = self.ok(doc, "concept.adopt")
        self.assertIn(guid, r.data["doors"])
        self.assertEqual(doc.concept.relations["r11"].opens, "circulacao")
        self.assertEqual(self.rule(doc, "r11"), self.model(doc, "r11"))
        r = self.ok(doc, "concept.generate")
        self.assertEqual(r.data["doors"], {"created": 0, "updated": 0, "removed": 0, "kept": 11})
        self.assertEqual(self.doors(doc)["r11"], guid)

    def test_a_door_moved_in_the_model_stays_as_it_opens(self):
        # moved along its wall in the model and taken back into the Concept: the rules alone would put its leaf
        # against the other wall at one of the two places — it stays as it is in the model, kept as put by hand
        doc = self.generated()
        guid = self.doors(doc)["r11"]
        self.assertEqual(self.model(doc, "r11"), ("quarto1", doors.LO))
        kept = []
        for step in (0.6, -1.2):
            bim.move_filling(doc, guid, s=doc.ifc.filling_state(guid)["s"] + step)
            self.assertIn(guid, self.ok(doc, "concept.adopt").data["doors"])
            self.assertEqual(self.model(doc, "r11"), ("quarto1", doors.LO))
            self.assertEqual(self.rule(doc, "r11"), ("quarto1", doors.LO))
            self.assertNotIn("doors", run(doc, "concept.generate", preview=True).data["will"])
            kept.append(doc.concept.relations["r11"].hinge)
        self.assertEqual(sorted(kept), ["", doors.LO])

    def test_doors_generated_before_are_turned_by_the_next_generation(self):
        # a model generated by 0.664: every door made the same way, nothing kept about its swing
        doc = self.generated()
        made = self.doors(doc)
        for link in doc.concept.links:
            if link.kind != "door":
                continue
            swing = doc.ifc.door_swing(link.guid)
            if not swing.startswith("-1"):
                doc.ifc.flip_door(link.guid, False, True, "pt")
            if doc.ifc.door_swing(link.guid).endswith("RIGHT"):
                doc.ifc.flip_door(link.guid, True, False, "pt")
            self.assertEqual(doc.ifc.door_swing(link.guid), "-1LEFT")
            link.base = {k: v for k, v in link.base.items() if k not in ("swing", "swing_w")}
            link.base["type"] = concept_bim._plain_type(link.base.get("type", ""))
        self.ok(doc, "concept.generate")
        self.assertEqual(self.doors(doc), made)
        for uid in made:
            self.assertEqual(self.model(doc, uid), self.rule(doc, uid), uid)


if __name__ == "__main__":
    unittest.main()
