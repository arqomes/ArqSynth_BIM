"""0.733 — AutoMEP's telecommunications: the rules by themselves (arqbim/core/mep/telecom.py) and on a project (model/mep_telecom.py,
mep_telecom_commands.py, mep_made.py, ifc/telecom.py) — outlets where the furniture asks for them and off the power ones, one access
point in the middle of each dwelling's storey, an intercom by its door and the station outside, a star of cabinets; nothing doubled
when run again, what the architect did kept, the electricity and the telecommunications brought up to date together; what the program
cannot tell — the coverage, the operator, the country's rules — said and never made up."""

import json
import math
import os
import sys
import unittest

import numpy as np
from shapely.geometry import box

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("ARQBIM_CACHE_DIR", os.path.join(os.environ.get("TEMP", "."), "arqbim_test_cache"))

from arqbim.core.mep import electrical as el  # noqa: E402
from arqbim.core.mep import telecom as tc  # noqa: E402
from arqbim.i18n import t  # noqa: E402
from arqbim.model import bim, commands, drawings  # noqa: E402
from arqbim.model import mep_center as mc  # noqa: E402
from arqbim.model import mep_drawings as md  # noqa: E402
from arqbim.model import mep_electric as me  # noqa: E402
from arqbim.model import mep_made as mm  # noqa: E402
from arqbim.model import mep_telecom as mt  # noqa: E402
from arqbim.model.document import Document  # noqa: E402
from test_mep_electric import _lift, bedroom, hall, kitchen, ready, rect, room, thing  # noqa: E402

GENERATE, STATE, LOCK, CLEAR = "doc.mep.telecom.generate", "doc.mep.telecom.state", "doc.mep.electric.lock", "doc.mep.made.clear"
ELECTRIC, UPDATE, SHEETS = "doc.mep.electric.generate", "doc.mep.update", "doc.mep.sheets"


def run(doc, name, preview=False, **params):
    got = commands.run(doc, name, params, preview=preview)
    if not got.ok:
        raise AssertionError(got.message)
    return got.data


def of(plan, kind, where=None):
    return [p for p in plan.points if p.kind == kind and (where is None or p.room == where)]


def codes(plan):
    return [code for code, _data in plan.notes]


def power(key, x, y, inward, kind="outlet", height=0.3):
    return el.There(key, kind, (x, y), height, inward=inward)


def living(**more):
    return room("sala", "estar", rect(0, 0, 6, 5), [el.Door((1, 0), (1.8, 0), (1, 0), "in", 2.0, "hall")],
                things=[thing("tv", "tv", "movel_tv", 3, 4.8, 0, 1.6, 0.4, 0.5)], **more)


def office(**more):
    return room("gab", "escritorio", rect(0, 0, 4, 4), [el.Door((0.2, 0), (1.0, 0), (0.2, 0), "in", 2.0, None)],
                things=[thing("mesa", "desk", "secretaria", 2, 3.6, 0, 1.4, 0.7, 0.75)], **more)


class Rules(unittest.TestCase):

    def test_over_the_desk_and_behind_the_television(self):
        plan = tc.layout([living(), office()], "minimum", wifi=False, intercom=False, cabinet=False)
        self.assertEqual((len(of(plan, "data_outlet")), len(of(plan, "tv_outlet"))), (2, 1))
        for p in plan.points:
            self.assertAlmostEqual(p.at[1], 5.0 if p.room == "sala" else 4.0)       # (the wall they have their backs to)
        data, tv = of(plan, "data_outlet", "sala")[0], of(plan, "tv_outlet")[0]
        self.assertAlmostEqual(math.dist(data.at, tv.at), tc.TV_OFF, places=6)

    def test_the_density_says_how_many(self):
        rooms = lambda: [bedroom(), kitchen(), hall()]                              # noqa: E731
        n = [len(of(tc.layout(rooms(), d, wifi=False, intercom=False, cabinet=False), "data_outlet")) for d in tc.DENSITY]
        self.assertEqual(n, [0, 1, 3])                                             # (generous: one more, the kitchen's too)

    def test_off_the_power_outlets(self):
        for x in (2.0, 2.2, 1.9):
            bed = office(there=[power("a", x, 4.0, (0, -1), "outlet_double"), power("b", 3.0, 4.0, (0, -1))])
            plan = tc.layout([bed], "generous", wifi=False, intercom=False, cabinet=False)
            for p in plan.points:
                bed.there.append(el.There("n%d" % len(bed.there), p.kind, p.at, p.height, inward=p.inward))
            self.assertGreater(len(plan.points), 1)
            self.assertEqual(tc.near_power(bed), [], x)

    def test_near_power_tells_the_ones_too_close(self):
        gab = office(there=[power("a", 2.0, 4.0, (0, -1)), el.There("d", "data_outlet", (2.1, 4.0), 0.3, inward=(0, -1)),
                            power("q", 0.0, 2.0, (1, 0), "board", 1.5), el.There("c", "telecom_cabinet", (0.0, 2.6), 1.5, inward=(1, 0))])
        self.assertEqual(tc.near_power(gab), [("d", "a"), ("c", "q")])
        self.assertEqual(tc.unfed(gab), ["c"])

    def test_the_outlets_there_are_get_used(self):
        gab = office(there=[el.There("d", "data_outlet", (2.25, 4.0), 0.3, inward=(0, -1))])
        plan = tc.layout([gab], "usual", wifi=False, intercom=False, cabinet=False)
        self.assertEqual(plan.points, [])

    def test_one_access_point_in_the_middle_off_the_lights(self):
        rooms = [living(unit="F"), kitchen(unit="F")]
        for r in rooms:
            for p in tc.layout([r], wifi=True, intercom=False, cabinet=False).points:
                self.assertEqual(p.kind in ("wifi_point", "data_outlet", "tv_outlet"), True)
        light = el.There("L", "light", (3.0, 2.5), 2.5)
        plan = tc.layout([living(there=[light])], "minimum", tv=False, intercom=False, cabinet=False)
        spot, = of(plan, "wifi_point")
        self.assertGreaterEqual(math.dist(spot.at, light.at), tc.FROM_LIGHT - 0.01)
        self.assertLess(math.dist(spot.at, (3.0, 2.5)), 1.2)
        self.assertEqual(len(of(tc.layout([living(), living(storey=1)], "minimum"), "wifi_point")), 2)     # (one on each storey)

    def test_never_in_a_bathroom(self):
        wc = room("wc", "sanitario", rect(0, 0, 3, 3), [el.Door((1, 0), (1.8, 0))])
        plan = tc.layout([wc], intercom=False, cabinet=False)
        self.assertEqual(plan.points, [])

    def test_an_intercom_by_the_door_and_the_station_outside(self):
        out = el.Door((8, -1.7), (8, -0.9), (8, -1.7), "in", 2.0, None, True)
        way = room("hall", "circulacao", rect(0, -2.0, 8, -0.15), [out], walls=box(8.0, -3, 8.2, 3).union(box(-0.1, -0.15, 8.2, 0.0)).buffer(0.10))
        plan = tc.layout([way, kitchen()], "minimum", wifi=False, cabinet=False)
        inside, station = of(plan, "intercom")[0], of(plan, "door_station")[0]
        self.assertAlmostEqual(inside.at[0], 8.0)
        self.assertAlmostEqual(station.at[0], 8.2, places=3)                       # (on the outer face)
        self.assertEqual(tuple(np.round(station.inward, 6)), (1.0, 0.0))
        self.assertGreater(math.dist(station.at, out.hinge), math.dist(station.at, out.b))      # (at the handle's side)

    def test_no_dwelling_no_intercom(self):
        self.assertEqual(of(tc.layout([office(unit="@s")], "minimum"), "intercom"), [])

    def test_a_cabinet_to_each_dwelling_and_the_building_s(self):
        a, b = living(unit="A"), living(unit="B", storey=1)
        plan = tc.layout([a, b, hall()], "minimum", wifi=False, intercom=False, common="F")
        self.assertEqual(sorted(plan.homes), ["A", "B", "F"])
        self.assertEqual(plan.main, "F")
        self.assertEqual({unit for _x, unit in plan.links}, {"A", "B"})
        one = tc.layout([living(unit="A")], "minimum", wifi=False, intercom=False)
        self.assertEqual((list(one.homes), one.main), (["A"], None))

    def test_the_cabinet_off_the_board(self):
        way = hall()
        way.there = [power("q", 7.0, -0.15, (0, -1), "board", 1.5)]
        plan = tc.layout([way, bedroom()], intercom=False, wifi=False)
        cabinet, = of(plan, "telecom_cabinet")
        self.assertEqual(cabinet.room, "hall")
        way.there.append(el.There("c", "telecom_cabinet", cabinet.at, cabinet.height, inward=cabinet.inward))
        self.assertEqual(tc.near_power(way), [])
        self.assertLess(math.dist(cabinet.at, (7.0, -0.15)), 1.0)

    def test_what_was_deleted_is_not_put_again(self):
        first = tc.layout([office()], intercom=False)
        gone = [(p.kind, p.storey, p.at) for p in first.points if p.kind in ("data_outlet", "wifi_point")]
        plan = tc.layout([office()], intercom=False, dropped=gone)
        self.assertEqual((of(plan, "data_outlet"), of(plan, "wifi_point"), plan.left_out), ([], [], len(gone)))

    def test_too_many_on_a_cabinet_is_told(self):
        many = [office(unit="@s", there=[]) for _k in range(26)]
        for k, r in enumerate(many):
            r.id = "g%02d" % k
        self.assertIn("many", codes(tc.layout(many, wifi=False)))

    def test_the_length_of_a_link(self):
        self.assertAlmostEqual(tc.link_length((3, 4, 0.3), (0, 0, 1.5), 2.6, (1.0, 0.0)), 1.1 + 7 + 2.3)
        self.assertAlmostEqual(tc.link_length((3, 4, 0.0), (0, 0, 0.0), 0.0, (0.6, 0.8)), 5.0)

    def test_the_same_every_time(self):
        rooms = lambda: [living(), office(), bedroom(), hall()]                     # noqa: E731
        self.assertEqual(tc.layout(rooms(), "generous"), tc.layout(rooms(), "generous"))


class TheElectricitySide(unittest.TestCase):
    """What the electricity does with the telecommunications' points."""

    def test_a_television_outlet_is_no_power_outlet(self):
        there = [el.There("t", "tv_outlet", (3.0, 5.0), 0.3, inward=(0, -1))]
        plan = el.layout([living(there=there)], "outlets", types=None, powers=None, wiring=False)
        self.assertTrue([p for p in plan.points if p.why == "tv" and p.kind.startswith("outlet")])

    def test_an_outlet_for_the_cabinet(self):
        way = hall()
        far = el.layout([hall()], "outlets", wiring=False).points
        at = next(x for x in (2.0, 5.0, 7.0) if all(math.dist((x, -0.15), p.at) > el.FED for p in far))
        way.there = [el.There("c", "telecom_cabinet", (at, -0.15), 1.5, inward=(0, -1))]
        extra = [p for p in el.layout([way], "outlets", wiring=False).points if p.why == "cabinet"]
        self.assertEqual(len(extra), 1)
        self.assertLessEqual(math.dist(extra[0].at, (at, -0.15)), el.FED)

    def test_what_follows_is_in_nobody_s_way(self):
        plain = el.layout([living()], "outlets", wiring=False).points
        soft = [el.There("d%d" % k, "tv_outlet", p.at, p.height, inward=p.inward, soft=True) for k, p in enumerate(plain)]
        self.assertEqual(el.layout([living(there=soft)], "outlets", wiring=False).points, plain)


def kinds(doc):
    out = {}
    for o, _e, kind in mt.points(doc):
        out.setdefault(kind, []).append(o.id)
    return out


def spots(doc):
    return sorted((kind,) + tuple(round(v, 3) for v in mt.place(doc, o, e)) for o, e, kind in mt.points(doc))


class OnProject(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.doc = ready()
        run(cls.doc, ELECTRIC)
        cls.first = run(cls.doc, GENERATE)

    def test_each_flat_its_own_and_the_building_s(self):
        n = {k: len(v) for k, v in kinds(self.doc).items()}
        self.assertEqual(n, {"data_outlet": 4, "tv_outlet": 2, "wifi_point": 2, "intercom": 2, "door_station": 1, "telecom_cabinet": 3})
        self.assertEqual(sorted(self.doc.get(g).name for g in kinds(self.doc)["telecom_cabinet"]),
                         ["Bastidor (Fogo A)", "Bastidor (Fogo B)", "Bastidor (Partes comuns)"])

    def test_the_star_is_in_the_file(self):
        ifc = self.doc.ifc
        cabinets = {self.doc.get(g).name: g for g in kinds(self.doc)["telecom_cabinet"]}
        main = cabinets["Bastidor (Partes comuns)"]
        self.assertEqual(ifc.telecom_of(cabinets["Bastidor (Fogo A)"]), main)
        self.assertIsNone(ifc.telecom_of(main))
        for kind, guids in kinds(self.doc).items():
            for g in guids:
                self.assertTrue(kind == mt.CABINET or ifc.telecom_of(g) in cabinets.values())
        systems = [s for s in ifc.file.by_type("IfcDistributionSystem", include_subtypes=False) if s.PredefinedType == "DATA"]
        self.assertEqual(len(systems), 3)
        for s in systems:                                                          # (a flat's: its cabinet and its five points)
            inside = [o.GlobalId for rel in s.IsGroupedBy for o in rel.RelatedObjects]
            self.assertEqual(len(inside), len(set(inside)))
        for kind, cls, predefined in (("tv_outlet", "IfcOutlet", "AUDIOVISUALOUTLET"), ("wifi_point", "IfcCommunicationsAppliance", "ROUTER"),
                                      ("intercom", "IfcCommunicationsAppliance", "USERDEFINED")):
            e = ifc.by_guid(kinds(self.doc)[kind][0])
            self.assertEqual((e.is_a(), e.PredefinedType), (cls, predefined))

    def test_run_again_nothing_changes(self):
        now, before = set(self.doc.objects), spots(self.doc)
        again = run(self.doc, GENERATE)
        self.assertEqual((again["settled"], again["words"], set(self.doc.objects), spots(self.doc)), (False, t("mep.data.tc_same"), now, before))
        self.assertFalse(run(self.doc, GENERATE, preview=True)["would_change"])

    def test_nothing_is_claimed_that_was_not_worked_out(self):
        for data in (self.first, run(self.doc, GENERATE, preview=True)):
            self.assertIn(t("mep.tc.coverage"), data["lines"])
            self.assertIn(t("mep.tc.concept"), data["lines"])
            self.assertEqual(data["state"], "conceptual")
        state = run(self.doc, STATE)
        self.assertEqual((state["state"], state["not_checked"]), ("pending", ["operator", "coverage", "rules", "tests"]))

    def test_its_points_are_on_no_circuit_and_nobody_s_problem(self):
        self.assertFalse([g for v in kinds(self.doc).values() for g in v if self.doc.ifc.circuit_of(g)])
        got = run(self.doc, "doc.mep.electric.state")
        self.assertEqual((got["loose"], got["faults"], got["no_room"]), ([], [], []))
        from arqbim.model import electrical_check
        self.assertNotIn("loose", [what for what, _text, _guids in electrical_check.problems(self.doc)])

    def test_the_centre_lists_them(self):
        center = mc.read(self.doc)
        rows = {r.key: r for r in mc.rows(self.doc, center)}
        self.assertEqual(rows["telecom"].n, 3)
        flat = next(r for r in rows["telecom"].rows if "Fogo A" in r.title)
        self.assertEqual(len(flat.rows), 5)
        self.assertTrue(all(" m" in r.title for r in flat.rows))
        self.assertFalse([g for g, systems in center.loose if "data" in systems])
        self.assertIn(t("mep.ce.discipline.data"), [r.title for r in mc.rows(self.doc, center, "discipline")])
        pic = mc.picture(self.doc, center, "joined")
        self.assertTrue(set(kinds(self.doc)["tv_outlet"]) <= set(pic.colours))

    def test_its_plan(self):
        low = sorted(self.doc.storeys(), key=lambda s: s[2])[0][0]
        self.assertIn((md.PLAN, "telecom|" + low), md.views(self.doc))
        net = drawings.of_view(self.doc, md.PLAN, "telecom|" + low, "x").net
        self.assertEqual(len([m for m in net.marks if m.kind == "symbol"]), 14)
        self.assertEqual(len(net.lines), 13)                                       # (eleven points, two cabinets to the building's)
        self.assertEqual(sum(1 for label in net.labels if label.tag), 3)
        self.assertIn(t("mep.dr.note.telecom"), net.notes)
        self.assertFalse([m for m in drawings.of_view(self.doc, md.PLAN, "circuits|" + low, "x").net.marks if m.kind == "symbol"
                          and m.at in {tuple(mt.place(self.doc, self.doc.get(g), self.doc.ifc.by_guid(g))[:2]) for g in kinds(self.doc)["tv_outlet"]}])

    def test_the_building_s_plan_shows_the_symbols(self):
        low = sorted(self.doc.storeys(), key=lambda s: s[2])[0][0]
        drawn = {kind for kind, _back, _angle in drawings.electrical_points(self.doc, low)}
        self.assertTrue({"tv_outlet", "wifi_point", "telecom_cabinet", "intercom", "door_station"} <= drawn)


class Changed(unittest.TestCase):
    """What the architect does, and what changes under them."""

    def setUp(self):
        self.doc = ready(m=1)
        run(self.doc, ELECTRIC)
        run(self.doc, GENERATE)

    def test_one_step_back(self):
        doc = ready(m=1)
        before = set(doc.objects)
        run(doc, GENERATE)
        self.assertGreater(len(set(doc.objects)), len(before))
        doc.undo()
        self.assertEqual(set(doc.objects), before)
        self.assertFalse(mm.kept(doc, mt.SYSTEM))
        doc.redo()
        self.assertTrue(mm.kept(doc, mt.SYSTEM))

    def test_moved_locked_and_deleted(self):
        doc, had = self.doc, kinds(self.doc)
        moved, locked, gone = had["data_outlet"][0], had["wifi_point"][0], had["tv_outlet"][0]
        _lift(doc, moved, 0.2)
        got = run(doc, LOCK, elements=[locked], locked=True)
        self.assertEqual((got["locked"], got["settled"]), (1, True))
        bim.delete(doc, [gone])
        data = run(doc, GENERATE, density="generous")
        self.assertIsNotNone(doc.get(moved))
        self.assertIsNotNone(doc.get(locked))
        self.assertNotIn("tv_outlet", kinds(doc))
        self.assertEqual((data["kept_locked"], data["kept_by_hand"], data["deleted_before"]), (1, 1, 1))
        for g in (moved, locked):
            self.assertIsNotNone(doc.ifc.telecom_of(g))                            # (they go to the cabinet all the same)

    def test_taken_away_what_is_the_program_s(self):
        doc, had = self.doc, kinds(self.doc)
        mine = bim.add_point(doc, np.array((0.075, 6.0, 0.0)), "data_outlet", -90.0, 0.3)
        run(doc, LOCK, elements=[had["intercom"][0]], locked=True)
        run(doc, GENERATE)
        got = run(doc, CLEAR)
        self.assertEqual(sorted(g for v in kinds(doc).values() for g in v), sorted([mine, had["intercom"][0]]))
        self.assertEqual(got["kept"], 1)
        self.assertFalse(doc.ifc.file.by_type("IfcDistributionSystem", include_subtypes=False))
        self.assertIsNone(doc.ifc.telecom_of(had["intercom"][0]))
        run(doc, CLEAR, everything=True)
        self.assertEqual(kinds(doc), {"data_outlet": [mine]})
        self.assertFalse(run(doc, CLEAR)["settled"])

    def test_the_architect_s_own_is_used(self):
        doc = ready(m=1)
        mine = bim.add_point(doc, np.array((0.075, 2.0, 0.0)), "data_outlet", -90.0, 0.3)
        run(doc, GENERATE)
        rooms = {p.id: room for room in me.read(doc, None).rooms for p in room.there}
        same = [g for g in kinds(doc)["data_outlet"] if rooms[g] is rooms[mine]]
        self.assertEqual(same, [mine])
        self.assertIsNotNone(doc.ifc.telecom_of(mine))
        with self.assertRaises(AssertionError):                                    # (nothing of the program's in the selection)
            run(doc, LOCK, elements=[mine])

    def test_ducts_from_the_cabinet_to_each_point(self):
        doc = self.doc
        data = run(doc, GENERATE, ducts=True)
        self.assertEqual(data["words"], t("mep.data.tc_ducts"))
        free, _held, stay = mt.ducts(doc)
        self.assertTrue(free and not stay)
        ends = {}
        for g in free:
            stamp = mm.stamp_of(doc.ifc, g, mt.SYSTEM)
            if "ax" in stamp:
                a, b, _z = doc.ifc.segment_params(g)
                ends.setdefault(stamp["to"], []).append((np.asarray(a, float), np.asarray(b, float)))
        points = [g for kind, v in kinds(doc).items() for g in v if doc.ifc.telecom_of(g)]
        self.assertEqual(sorted(ends), sorted(points))
        for g in points:
            _port, at = doc.ifc._wire_point(g)
            if doc.ifc.point_params(g)["kind"] != mt.CABINET:
                self.assertLess(min(float(np.linalg.norm(q - at)) for pair in ends[g] for q in pair), 0.02)
        station, = kinds(doc)["door_station"]                                      # (inside the wall, never up the front)
        back = doc.ifc.point_params(station)["back"]
        up = [(a, b) for a, b in ends[station] if abs(a[2] - b[2]) > 0.3]
        self.assertTrue(up)
        way = doc.ifc._placement_si(doc.ifc.by_guid(station))[:3, 1]
        for a, _b in up:
            self.assertLess(float(np.dot(a[:2] - np.asarray(back[:2]), way[:2])), -0.05)
        self.assertFalse(run(doc, GENERATE, ducts=True)["settled"])
        self.assertEqual(run(doc, "doc.mep.clashes")["words"].count("nenhum"), 1)       # (none goes through another)
        run(doc, GENERATE, ducts=False)
        self.assertEqual(mt.ducts(doc)[0], [])

    def test_the_two_brought_up_to_date_together(self):
        doc = ready(m=2)
        run(doc, GENERATE)                                                         # (with no board yet, by the doors)
        got = run(doc, ELECTRIC)
        self.assertTrue(any(t("mep.made.telecom") in line for line in got["lines"]), got["lines"])
        run(doc, UPDATE)
        self.assertEqual(run(doc, UPDATE)["words"], t("mep.data.up_same"))
        self.assertFalse(run(doc, GENERATE)["settled"])
        self.assertFalse(run(doc, ELECTRIC)["settled"])
        state = run(doc, STATE)
        self.assertEqual((state["faults"], state["unfed"], state["loose"]), ([], [], []))

    def test_a_storey_that_goes_up_takes_them_with_it(self):
        doc = ready(n=2, m=1)
        run(doc, GENERATE)
        top = max(doc.storeys(), key=lambda s: s[2])
        bim.set_storey_elevation(doc, top[0], top[2] + 0.4) if hasattr(bim, "set_storey_elevation") else self.skipTest("no such command")
        self.assertEqual(mm.there(doc, mt.SYSTEM).by_hand, [])

    def test_saved_and_opened(self):
        import tempfile
        path = os.path.join(tempfile.mkdtemp(), "t.ifc")
        self.doc.save(path)
        doc = Document()
        doc.open(path)
        self.assertEqual(spots(doc), spots(self.doc))
        self.assertFalse(run(doc, GENERATE)["settled"])
        self.assertEqual(json.loads(doc.ifc._params(doc.ifc.file.by_type("IfcBuilding")[0])[mt.STAMP])["o"]["density"], "usual")

    def test_put_by_hand(self):
        doc = ready(m=1)
        for kind in ("tv_outlet", "wifi_point", "telecom_cabinet", "intercom", "door_station"):
            g = bim.add_point(doc, np.array((0.075, 5.0, 0.0)), kind, -90.0, 1.2)
            self.assertEqual((doc.ifc.point_params(g)["kind"], doc.get(g).name.rsplit(" ", 1)[0]), (kind, t("elem.point." + kind)))
        state = run(doc, STATE)
        self.assertEqual((len(state["cabinets"]), len(state["loose"])), (1, 4))

    def test_nothing_to_put_them_in(self):
        with self.assertRaises(AssertionError):
            run(Document(), GENERATE)
        self.assertEqual(run(Document(), STATE)["words"], t("mep.data.tc_state_none"))

    def test_on_a_sheet(self):
        data = run(self.doc, SHEETS, what="telecom")
        self.assertEqual([len(s["drawings"]) for s in data["sheets"]], [1])
        self.assertFalse(run(self.doc, SHEETS, what="telecom")["settled"])
        run(self.doc, CLEAR)
        self.assertEqual(len(run(self.doc, SHEETS, what="telecom")["gone"]), 1)
        got = run(self.doc, "doc.mep.look", network="telecom", colour="green")
        self.assertEqual(got["look"]["colours"], {"telecom": "#2e7d32"})
        with self.assertRaises(AssertionError):
            run(self.doc, "doc.mep.look", network="telecom", letters="T")


if __name__ == "__main__":
    unittest.main()
