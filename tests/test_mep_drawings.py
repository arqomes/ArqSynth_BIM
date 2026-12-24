"""(0.732) The networks' drawings: how they are laid on paper, the vertical scheme, the isometric, the plans, their files.

Run from the project folder: python -m unittest tests.test_mep_drawings
"""

import math
import os
import random
import sys
import tempfile
import unittest

import numpy as np
from shapely.geometry import LineString, box

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from arqbim import i18n  # noqa: E402
from arqbim.core.mep import drawn as dw  # noqa: E402
from arqbim.core.mep import scheme as sc  # noqa: E402
from arqbim.core.mep import texts  # noqa: E402
from arqbim.ifc import catalog  # noqa: E402
from arqbim.model import bim, drawings, dxf, mep  # noqa: E402
from arqbim.model import mep_drawings as md  # noqa: E402
from arqbim.model.mep_cuts import scale_of  # noqa: E402
from arqbim.model.document import Document  # noqa: E402
from tests.test_mep_water import _own_pipe, house, run  # noqa: E402

PEN = {"cold": dw.Style("#0000ff", "", "AGUA")}
SIDES = {"water_side": "down", "sewer_side": "down", "water": "continuous", "sewer": "public", "power": "single"}


def overlaps(picture):
    """[(where, length)] of a picture's upright or level lines that lie on one another."""
    segments = [(tuple(p), tuple(q)) for one in picture.lines for p, q in zip(one.points, one.points[1:])]
    out = []
    for i, (a, b) in enumerate(segments):
        for c, d in segments[i + 1:]:
            for k in (0, 1):
                if max(abs(a[k] - b[k]), abs(c[k] - d[k]), abs(a[k] - c[k])) < 1e-6:
                    low = max(min(a[1 - k], b[1 - k]), min(c[1 - k], d[1 - k]))
                    high = min(max(a[1 - k], b[1 - k]), max(c[1 - k], d[1 - k]))
                    if high - low > 1e-3:
                        out.append((a[k], low, high - low))
    return out


def word_box(word, mm):
    w, h = dw.width_of(word.text, word.size) * mm, word.size * mm
    x = word.at[0] + (w / 2.0 if word.align == "left" else 0.0)
    return dw._box((x, word.at[1]), w, h, word.angle)


# ---------------------------------------------------------------- on paper

class OnPaper(unittest.TestCase):
    def picture(self, **more):
        return dw.Picture("Água", dict(PEN), **more)

    def test_a_diameter_is_written_along_its_pipe_and_read_from_below_or_from_the_right(self):
        for b, angle in (((5.0, 0.0), 0.0), ((0.0, 5.0), 90.0), ((-5.0, 0.0), 0.0), ((0.0, -5.0), 90.0), ((3.0, 3.0), 45.0)):
            pic = self.picture(lines=[dw.Line([(0.0, 0.0), b], "cold")], labels=[dw.Label(("Ø20",), "cold", along=[((0.0, 0.0), b)])])
            word = dw.lay_out(pic, 0.1).words[0]
            self.assertAlmostEqual(word.angle, angle, places=6, msg=b)
            self.assertFalse(word_box(word, 0.1).intersects(LineString([(0.0, 0.0), b])), b)

    def test_no_two_words_on_one_another(self):
        rng = random.Random(3)
        pic = self.picture()
        for _ in range(40):
            a = (rng.uniform(0, 12), rng.uniform(0, 9))
            b = (a[0] + rng.uniform(1, 3), a[1]) if rng.random() < 0.5 else (a[0], a[1] + rng.uniform(1, 3))
            pic.lines.append(dw.Line([a, b], "cold"))
            pic.labels.append(dw.Label(("Ø{}".format(rng.choice((16, 20, 25, 110))),), "cold", along=[(a, b)]))
        for scale in (0.05, 0.1, 0.2):
            laid = dw.lay_out(pic, scale)
            boxes = [word_box(w, scale) for w in laid.words]
            self.assertGreater(len(boxes), 5)
            for i, one in enumerate(boxes):
                for other in boxes[i + 1:]:
                    self.assertLess(one.intersection(other).area, 1e-9, scale)

    def test_a_risers_tag_goes_clear_of_its_sign_of_the_pipes_and_of_the_walls(self):
        """(found on a real plan: the leader began inside the riser's own sign, so no place was ever good)"""
        wall = [(-1.0, 0.75), (8.0, 0.75)]
        pic = self.picture(lines=[dw.Line([(0.0, 0.0), (4.0, 0.6)], "cold"), dw.Line([(0.0, 0.0), (4.0, -0.3)], "cold")], walls=[wall],
                           marks=[dw.Mark("riser", (0.0, 0.0), "cold", up=True, down=True)],
                           labels=[dw.Label(("AF1", "Ø25"), "cold", (0.0, 0.0), size=dw.TAG, tag=True, must=True)])
        laid = dw.lay_out(pic, 0.1)
        self.assertEqual((laid.left, laid.covers[1:]), (0, []))                 # (nothing had to be whitened for it)
        for word in laid.words:
            shape = word_box(word, 0.1)
            self.assertFalse(any(shape.intersects(LineString(one.points)) for one in pic.lines), word.text)
            self.assertFalse(shape.intersects(LineString(wall)), word.text)
        leader = laid.strokes[-2][0]
        self.assertGreater(math.dist(leader[0], (0.0, 0.0)), dw.RISER * 0.1)

    def test_words_stay_in_the_drawings_frame(self):
        pic = self.picture(lines=[dw.Line([(0.0, 0.0), (0.0, 3.0)], "cold")],
                           labels=[dw.Label(("AF1", "Ø25", "abre a +8,10 m"), "cold", (0.0, y), size=dw.TAG, tag=True, must=True)
                                   for y in (0.0, 1.5, 3.0)])
        frame, place = dw.frame(pic, (0.0, 0.0, 0.0, 3.0), 0.1)
        inner = box(*place.inner).buffer(1e-6)
        for word in dw.lay_out(pic, 0.1, place.inner).words:
            self.assertTrue(inner.contains(word_box(word, 0.1)), word.text)
        self.assertTrue(box(*frame).buffer(1e-6).contains(inner.buffer(-1e-5)))

    def test_what_finds_no_room_is_counted_and_told(self):
        lines = [dw.Line([(0.0, 0.02 * k), (0.6, 0.02 * k)], "cold") for k in range(60)]
        pic = self.picture(lines=lines, labels=[dw.Label(("Ø{}".format(k),), "cold", along=[(x.points[0], x.points[1])])
                                                for k, x in enumerate(lines)], left_note="faltam {n}", notes=["nota"])
        laid = dw.lay_out(pic, 0.1, (-0.2, -0.2, 0.8, 1.4))
        self.assertGreater(laid.left, 0)
        said = [w.text for w in dw.legend(pic, (0.0, 0.0), 100.0, 0.1, laid.left).words]
        self.assertIn("faltam {}".format(laid.left), said)
        self.assertNotIn("faltam", " ".join(w.text for w in dw.legend(pic, (0.0, 0.0), 100.0, 0.1, 0).words))

    def test_a_leader_never_goes_through_its_words(self):
        """Whatever side a tag ends up on: walls shut every other way."""
        for turn in dw.TURNS:
            label, room = dw.Label(("CV1", "h 0,80"), "cold", (0.0, 0.0), size=dw.TAG, tag=True, must=True, clear=0.4), dw._Room([], [])
            kept, dw.TURNS = dw.TURNS, (turn,)
            try:
                left, right, leader, shape, _over = dw._tag(label, room, 0.1)
            finally:
                dw.TURNS = kept
            words = shape.buffer(-0.3 * 0.1)
            self.assertFalse(words.intersects(LineString(leader)), turn)
            self.assertLess(min(math.dist(leader[1], left), math.dist(leader[1], right)), 1e-9, turn)

    def test_a_leader_does_not_run_on_top_of_a_pipe(self):
        label = dw.Label(("CV1",), "cold", (0.0, 0.0), size=dw.TAG, tag=True, must=True, clear=0.4)
        room = dw._Room([LineString([(0.0, 0.0), (0.0, 9.0)])], [])
        self.assertTrue(room.along(LineString([(0.0, 0.4), (0.0, 1.0)]), 0.1))
        self.assertFalse(room.along(LineString([(-0.4, 0.4), (0.4, 1.0)]), 0.1))
        kept, dw.TURNS = dw.TURNS, (90, -90)
        try:
            _left, _right, leader, _shape, _over = dw._tag(label, room, 0.1)
        finally:
            dw.TURNS = kept
        self.assertLess(leader[1][1], 0.0)

    def test_the_legend_goes_beside_only_when_that_takes_a_smaller_sheet(self):
        many = [dw.Legend(("word", "X{}".format(k), "cold"), "Uma coisa da legenda, a número {}".format(k)) for k in range(14)]
        for wide, tall, beside in ((14.0, 9.0, False), (23.0, 16.5, True), (30.0, 5.0, False)):
            pic = self.picture(legend=many)
            frame, place = dw.frame(pic, (0.0, 0.0, wide, tall), 0.1)
            self.assertEqual(place.corner[0] > wide, beside, (wide, tall))
            inner, whole = box(*place.inner), box(*frame)
            self.assertTrue(whole.buffer(1e-6).contains(inner))
            low = place.low(pic, 0.1)
            legend = box(place.corner[0], low, place.corner[0] + place.width, place.corner[1])
            self.assertTrue(whole.buffer(1e-6).contains(legend), (wide, tall))
            self.assertLess(legend.intersection(inner).area, 1e-6)

    def test_axes_meet_at_the_middle_of_a_fitting(self):
        x, y, z = dw.meet([((1.0, 0.0, 2.0), (1.0, 0.0, 0.0)), ((3.0, -2.0, 2.0), (0.0, 1.0, 0.0))])
        self.assertAlmostEqual(math.dist((x, y, z), (3.0, 0.0, 2.0)), 0.0, places=4)


# ---------------------------------------------------------------- the vertical scheme

def tree(rng, row, rows, depth, column=None, way=0):
    """A network made up: a sc.Leg with what is past it."""
    leg, knot = sc.Leg(size="Ø20", mm=20.0, style="cold", row=row, column=column), sc.Knot()
    n = rng.choice((0, 1, 1, 2, 2, 3)) if depth else 0
    if n == 0:
        knot.leaf = sc.Leaf("thing", "Lv", room=rng.choice(("WC", "Cozinha")))
    taken = set()
    for _ in range(n):
        k = rng.random()
        ups = [w for w in (1, -1) if 1 <= row + w < rows - 1 and w not in taken]
        if column is not None and "on" not in taken and k < 0.5 and 1 <= row + way < rows - 1:
            taken.add("on")
            knot.legs.append(tree(rng, row + way, rows, depth - 1, column, way))
        elif k < 0.75 or not ups:
            knot.legs.append(tree(rng, row, rows, depth - 1))
        else:
            w = rng.choice(ups)
            taken.add(w)
            knot.legs.append(tree(rng, row + w, rows, depth - 1, object(), w))
    leg.end = knot
    return leg


def leaves(leg):
    return 1 if leg.end.leaf is not None else sum(leaves(x) for x in leg.end.legs)


class Scheme(unittest.TestCase):
    def lay(self, roots, rows):
        laid = sc.lay(roots, rows, {}, lambda mm: 0.3)
        return laid, sc.picture(laid, [("Piso", "+0,00")] * (rows - 2), PEN)

    def test_no_line_on_another_whatever_the_network(self):
        """(found on a real scheme: two risers' branches on the same line, as one network)"""
        for seed in range(400):
            rng = random.Random(seed)
            rows = rng.randint(3, 6)
            roots = [sc.Root(tree(rng, rng.randint(1, rows - 2), rows, rng.randint(2, 6)), ("in", ""), "Entrada") for _ in range(rng.randint(1, 3))]
            laid, pic = self.lay(roots, rows)
            self.assertEqual(overlaps(pic), [], seed)
            self.assertEqual(len(laid.leaves), sum(leaves(r.leg) for r in roots), seed)       # (every appliance, once)

    def test_each_appliance_on_its_storey(self):
        up = object()
        top = sc.Leg(sc.Knot(leaf=sc.Leaf("thing", "Ch")), "Ø16", 16.0, "cold", 2, up)
        low = sc.Leg(sc.Knot(leaf=sc.Leaf("thing", "Lv")), "Ø16", 16.0, "cold", 1)
        root = sc.Root(sc.Leg(sc.Knot([top, low]), "Ø20", 20.0, "cold", 1), ("in", ""), "Entrada")
        laid, pic = self.lay([root], 4)
        self.assertEqual({leaf.text: row for _x, row, leaf, _s in laid.leaves}, {"Ch": 2, "Lv": 1})
        floors = sorted({round(a[1], 4) for a, b in pic.grey if abs(a[1] - b[1]) < 1e-9 and abs(b[0] - a[0]) > 2.0})
        at = {one.lines[0]: one.at[1] for one in pic.labels if one.lines[0] in ("Ch", "Lv")}
        self.assertTrue(floors[0] < at["Lv"] < floors[1] < at["Ch"])

    def test_a_riser_that_goes_down_ends_aside(self):
        down = sc.Leg(sc.Knot(leaf=sc.Leaf("thing", "Lv")), "Ø16", 16.0, "cold", 1, object())
        laid, pic = self.lay([sc.Root(sc.Leg(sc.Knot([down]), "Ø20", 20.0, "cold", 2), ("in", ""), "", "Qc = 0,70 l/s")], 4)
        self.assertEqual(([row for _x, row, _l, _s in laid.leaves], overlaps(pic)), ([1], []))

    def test_many_networks_go_on_under_the_first_ones(self):
        def one():
            end = sc.Knot([sc.Leg(sc.Knot(leaf=sc.Leaf("thing", "Lv", room="WC")), "Ø16", 16.0, "cold", 1) for _ in range(4)])
            return sc.Root(sc.Leg(end, "Ø20", 20.0, "cold", 1), ("disc", "TE"))
        roots = [one() for _ in range(12)]
        blocks = sc.blocks(roots, 3, {}, lambda mm: 0.3)
        self.assertGreater(len(blocks), 1)
        self.assertEqual(sum(len(b.leaves) for b in blocks), 48)
        pics = [sc.picture(b, [("Térreo", "+0,00")], PEN) for b in blocks]
        size = [p.bounds() for p in pics]
        whole = sc.stacked(pics)
        x0, y0, x1, y1 = whole.bounds()
        self.assertLessEqual((x1 - x0) / 0.1, sc.WIDE + 60.0)
        self.assertGreater(y1 - y0, sum(b[3] - b[1] for b in size))
        self.assertEqual(overlaps(whole), [])
        self.assertEqual(sum(1 for one in whole.labels if one.lines == ("Lv",)), 48)


# ---------------------------------------------------------------- of a project

def made(doc=None, sewer=True, electric=True):
    doc = doc if doc is not None else house()
    run(doc, "doc.mep.configure", dict(SIDES))
    run(doc, "doc.mep.water.generate", {"what": "all"})
    if sewer:
        run(doc, "doc.mep.sewer.chambers", {"own": True})
    run(doc, "doc.mep.size", {"what": "all"})
    if electric:
        run(doc, "doc.mep.electric.generate", {})
    return doc


def said(drawing, scale=100):
    return [w.text for laid in dw.on_paper(drawing.net, drawing.net_place, scale / 1000.0) for w in laid.words]


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        i18n.set_language("pt")
        cls.doc = made()
        cls.mark = cls.doc.undo_mark()
        cls.low, cls.high = [g for g, _n, _z in sorted(cls.doc.storeys(), key=lambda s: s[2])][:2]

    def setUp(self):
        i18n.set_language("pt")

    def tearDown(self):
        i18n.set_language("pt")
        while self.doc.undo_mark() != self.mark and self.doc.can_undo():
            self.doc.undo()

    def view(self, kind, ref):
        return drawings.of_view(self.doc, kind, ref, "Título")



class OnProject(Base):
    def test_a_drawing_of_each_network_there_is_and_no_other(self):
        views = md.views(self.doc)
        self.assertEqual({ref.partition("|")[0] for k, ref in views if k not in md.TOGETHER},
                         {"cold", "hot", "drains", "vents", "outlets", "lights", "circuits"})
        self.assertEqual({k for k, _ref in views if k in md.TOGETHER}, set(md.TOGETHER))           # (0.753: tests/test_mep_cuts.py)
        self.assertEqual([k for k, ref in views if ref.partition("|")[0] == "cold"], [md.PLAN, md.PLAN, md.SCHEME, md.ISO])
        for kind, ref in views:
            drawing = self.view(kind, ref)
            self.assertIsNotNone(drawing, (kind, ref))
            self.assertTrue(drawing.net.lines or drawing.net.marks, (kind, ref))
        for kind, ref in ((md.PLAN, "rain|" + self.low), (md.PLAN, "cold|nada"), (md.SCHEME, "rain"), (md.SCHEME, "outlets"), (md.ISO, "x"), (md.PLAN, "")):
            self.assertIsNone(self.view(kind, ref), (kind, ref))

    def test_every_pipe_is_on_the_plan_of_its_storey(self):
        reads = md.read(self.doc)
        for which in ("cold", "hot"):
            for storey in (self.low, self.high):
                want = sum(math.dist(p.a[:2], p.b[:2]) for p in reads.of(which) if p.storey == storey and math.dist(p.a[:2], p.b[:2]) > md.FLAT)
                drawn = sum(math.dist(*one.points) for one in self.view(md.PLAN, which + "|" + storey).net.lines)
                self.assertAlmostEqual(drawn, want, places=4)
        self.assertEqual({p.storey for p in reads.pipes.values()}, {self.low, self.high})

    def test_each_appliance_once_on_the_scheme_and_on_the_isometric(self):
        reads = md.read(self.doc)
        for which in ("cold", "hot", "drains"):
            want = sorted(x.sigla for x in reads.things.values() if x.sigla and any(reads.nets[k].set == which for k, _m in x.ports))
            for kind in (md.SCHEME, md.ISO):
                net = self.view(kind, which).net
                there = sorted(one.lines[0] for one in net.labels if one.lines[0] in md.SIGLAS.values())
                self.assertEqual(there, want, (kind, which))
            self.assertEqual(overlaps(self.view(md.SCHEME, which).net), [], which)

    def test_the_last_chamber_has_its_letters_and_the_legend_its_name(self):
        """(0.737) Its whole name went over the pipes of the scheme."""
        other = house()                                 # (where its drains go is not told)
        run(other, "doc.mep.water.generate", {"what": "all", "water_side": "up", "sewer_side": "down"})
        for doc, code, name in ((self.doc, "CRL", "Caixa do ramal de ligação"), (other, "CS", "Caixa de saída dos esgotos")):
            low = min(doc.storeys(), key=lambda s: s[2])[0]
            for kind, ref in ((md.PLAN, "drains|" + low), (md.SCHEME, "drains"), (md.ISO, "drains")):
                net = drawings.of_view(doc, kind, ref, "Título").net
                self.assertEqual([x.lines[0] for x in net.labels if x.lines[0] in (code, name)], [code], (kind, code))
                self.assertIn(name, [x.text for x in net.legend], (kind, code))

    def test_the_isometric_keeps_the_lengths_along_its_axes(self):
        reads = md.read(self.doc)
        up = sum(abs(p.a[2] - p.b[2]) for p in reads.of("cold") if p.upright)
        drawn = sum(abs(a[1] - b[1]) for one in self.view(md.ISO, "cold").net.lines for a, b in zip(one.points, one.points[1:])
                    if abs(a[0] - b[0]) < 1e-6)
        self.assertGreater(drawn, 0.93 * up)                                    # (less the gaps where one goes behind another)
        self.assertLessEqual(drawn, up + 1e-6)

    def test_diameters_come_from_the_model_and_follow_it(self):
        reads = md.read(self.doc)
        main = max((p for p in reads.of("cold") if not p.upright and p.storey == self.low), key=lambda p: math.dist(p.a, p.b))
        ref = "cold|" + self.low
        self.assertIn(main.size, said(self.view(md.PLAN, ref)))
        self.assertNotIn("Ø50", said(self.view(md.PLAN, ref)))
        bim.set_pipe_types(self.doc, {main.id: catalog.BY_KEY["tubo_50"]})
        self.assertIn("Ø50", said(self.view(md.PLAN, ref)))

    def test_the_stacks_are_told_by_the_same_name_everywhere(self):
        names = set(md.stack_names(self.doc).values())
        self.assertTrue(names)
        self.assertTrue(all(name[0] == "D" for name in names))
        for ref in ("drains|" + self.low, "drains|" + self.high):
            self.assertTrue(names <= set(said(self.view(md.PLAN, ref))), ref)
        self.assertTrue(names <= set(said(self.view(md.SCHEME, "drains"))))
        lines = " ".join(run(self.doc, "doc.mep.sewer.state").data["lines"])
        for name in names:
            self.assertIn("Prumada {} ".format(name), lines)

    def test_every_drawing_says_it_is_a_proposal(self):
        for kind, ref in md.views(self.doc):
            words = " ".join(self.view(kind, ref).net.notes)
            self.assertIn("Proposta conceptual", words, (kind, ref))

    def test_not_worked_out_is_said_so(self):
        doc = house()
        run(doc, "doc.mep.water.generate", {"what": "water", "water_side": "down", "sewer_side": "down"})
        state = " ".join(drawings.of_view(doc, md.SCHEME, "cold", "x").net.notes)
        run(doc, "doc.mep.size", {"what": "water"})
        after = " ".join(drawings.of_view(doc, md.SCHEME, "cold", "x").net.notes)
        self.assertNotEqual(state, after)

    def test_the_building_under_it_is_light_and_has_no_pipes_of_its_own(self):
        drawing = self.view(md.PLAN, "cold|" + self.low)
        self.assertTrue(drawing.faded)
        self.assertGreater(len(drawing.cut), 0)
        plain = drawings.of_view(self.doc, "plan", self.low, "x")
        self.assertFalse(plain.faded)
        self.assertIsNone(plain.net)

    def test_at_another_scale_the_words_take_other_places_and_the_same_size(self):
        base = self.view(md.PLAN, "cold|" + self.low)
        for scale in (50, 100, 200):
            drawing = md.framed(base, scale, "x")
            lo, hi = drawing.bounds()
            for laid in dw.on_paper(drawing.net, drawing.net_place, scale / 1000.0):
                for word in laid.words:
                    self.assertLessEqual(word.size, 4.0)
                    self.assertTrue(lo[0] - 1e-6 <= word.at[0] <= hi[0] + 1e-6 and lo[1] - 1e-6 <= word.at[1] <= hi[1] + 1e-6, (scale, word.text))

    def test_in_english(self):
        i18n.set_language("en")
        for kind, ref in md.views(self.doc):
            words = " ".join(said(self.view(kind, ref)) + [md.name_of(self.doc, kind, *(ref.split("|") + [None])[:2])])
            for bad in ("Água", "água", "Esgoto", "Proposta", "Prumada", "Chuveiro", "mep.", "{"):
                self.assertNotIn(bad, words, (kind, ref))

    def test_every_text_there_is(self):
        for which in (*md.SETS, "power"):
            self.assertIn("mep.dr.set." + which, texts.STRINGS)


class Files(Base):
    def test_to_dxf_a_layer_for_each_network(self):
        with tempfile.TemporaryDirectory() as folder:
            for kind, ref, layer in ((md.PLAN, "drains|" + self.low, md.LAYERS["drains"]), (md.SCHEME, "cold", md.LAYERS["cold"]), (md.ISO, "hot", md.LAYERS["hot"]),
                                     (md.PLAN, "circuits|" + self.low, "CIRCUITO_")):
                path = os.path.join(folder, "x.dxf")
                self.assertGreater(dxf.write(path, self.view(kind, ref), 100), 10)
                with open(path, encoding="cp1252", errors="replace") as f:
                    lines = [x.rstrip("\r\n") for x in f]
                pairs = list(zip([x.strip() for x in lines[0::2]], lines[1::2]))
                self.assertEqual(len(lines) % 2, 0)
                self.assertTrue(all(c.lstrip("-").isdigit() for c, _v in pairs), ref)
                on = {v for c, v in pairs if c == "8"}
                table = {b[1] for a, b in zip(pairs, pairs[1:]) if a == ("0", "LAYER")}
                table |= {v for k, (c, v) in enumerate(pairs) if c == "2" and any(p == ("0", "LAYER") for p in pairs[max(0, k - 6):k])}
                self.assertTrue(any(name.startswith(layer) for name in on), (ref, on))
                self.assertLessEqual(on, table, ref)                            # (each layer used is in the table)
                self.assertTrue(any(v.startswith("Ø") or "\\U+00D8" in v or "%%c" in v for c, v in pairs if c == "1") or "circuits" in ref, ref)

    def test_to_svg_and_to_pdf(self):
        from PySide6 import QtWidgets
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        from arqbim.ui import pdf
        drawing = self.view(md.PLAN, "cold|" + self.low)
        with tempfile.TemporaryDirectory() as folder:
            pdf.write_svg(os.path.join(folder, "x.svg"), drawing, 100)
            with open(os.path.join(folder, "x.svg"), encoding="utf-8") as f:
                self.assertIn("<path", f.read())
            block = {k: "" for k in ("project", "title", "number", "owner", "address", "author", "phase")}
            block.update(extra=[], revisions=[], revision="", count="")
            self.assertEqual(pdf.write(os.path.join(folder, "x.pdf"), drawing, block), 100)
            self.assertGreater(os.path.getsize(os.path.join(folder, "x.pdf")), 10000)


def dwellings(storeys, each, degrees):
    """A block turned by an angle: `each` dwellings a storey, each with its bathroom, its kitchen and its heater."""
    from tests.test_mep_electric import flats
    doc, a = flats(storeys, each, degrees), math.radians(degrees)
    for g, _n, z in sorted(doc.storeys(), key=lambda s: s[2])[:storeys]:
        doc.active_storey = g
        for i in range(each):
            for x, kind in ((4.1, "wc"), (4.9, "basin"), (5.6, "shower"), (7.4, "kitchen_sink"), (8.5, "water_heater")):
                x += 9.0 * i
                at = np.array((x * math.cos(a) - 0.08 * math.sin(a), x * math.sin(a) + 0.08 * math.cos(a), z))
                (bim.add_appliance if kind == "water_heater" else bim.add_fixture)(doc, at, kind, degrees)
    return doc


class Difficult(unittest.TestCase):
    def setUp(self):
        i18n.set_language("pt")

    def test_nothing_to_draw(self):
        doc = Document()
        self.assertEqual(md.views(doc), [])
        for kind in md.KINDS:
            self.assertIsNone(drawings.of_view(doc, kind, "cold", "x"))
        self.assertEqual(md.views(house()), [])

    def test_the_architects_own_pipe_with_no_way_in(self):
        """(found by this test: its free end was told as «Entrada de água», as if somebody had said so)"""
        doc = house()
        _own_pipe(doc)
        views = md.views(doc)
        self.assertIn((md.ISO, "cold"), views)
        for kind, ref in views:                                                 # (nobody said where its water comes in: not told as known)
            words = said(drawings.of_view(doc, kind, ref, "x"))
            self.assertIn("Entrada de água, por confirmar", words, kind)
            self.assertNotIn("Entrada de água", words, kind)
        run(doc, "doc.mep.water.generate", {"what": "water", "water_side": "down", "sewer_side": "down"})
        self.assertIn("Entrada de água", said(drawings.of_view(doc, md.SCHEME, "cold", "x")))

    def test_what_is_on_the_roof_has_a_plan_and_a_level_of_its_own(self):
        """(found on a real scheme: the tank on the roof was drawn in the bedroom under it)"""
        from tests.test_mep_supply import SAID, roofed
        doc = roofed()
        run(doc, "doc.mep.supply.place", dict(SAID, scheme="both"))
        run(doc, "doc.mep.water.generate", {"what": "water"})
        reads, storeys = md.read(doc), sorted(doc.storeys(), key=lambda s: s[2])
        self.assertEqual([g for g, _n, _z in reads.storeys], [storeys[0][0], storeys[1][0], md.ROOF])
        tanks = sorted((x.storey == md.ROOF, x.name) for x in reads.things.values() if x.kind == "water_tank")
        self.assertEqual([up for up, _name in tanks], [False, True])
        self.assertIn((md.PLAN, "cold|" + md.ROOF), md.views(doc))
        self.assertEqual(md.name_of(doc, md.PLAN, "cold", md.ROOF), "Água fria — Cobertura")
        roof = drawings.of_view(doc, md.PLAN, "cold|" + md.ROOF, "x")
        self.assertEqual([m.text for m in roof.net.marks if m.kind == "box"], [md.BOXED["water_tank"][1]])
        first = drawings.of_view(doc, md.PLAN, "cold|" + storeys[1][0], "x")
        self.assertEqual([m for m in first.net.marks if m.kind == "box"], [])
        self.assertFalse(any(md.ROOF in ref for _k, ref in md.views(doc) if not ref.startswith("cold")))
        scheme = drawings.of_view(doc, md.SCHEME, "cold", "x")
        self.assertIn("Cobertura", [w[1] for w in scheme.net.grey_words])
        self.assertNotIn("Quarto", [w[1] for w in scheme.net.grey_words])
        self.assertEqual(overlaps(scheme.net), [])

    def test_turned_and_with_many_dwellings(self):
        doc = made(dwellings(2, 2, 27.0), electric=False)
        entries = [net for net in md.read(doc).nets if net.set == "cold" and net.start is not None]
        ground = min(doc.storeys(), key=lambda s: s[2])[0]
        for net in entries:
            self.assertEqual(md.read(doc).pipes[net.start[0]].storey, ground)
            self.assertEqual(doc.get(net.start[0]).storey, ground)              # (in the model too, not only on paper)
        self.assertTrue(all(net.start is not None for net in md.read(doc).nets if net.set == "hot"))
        for kind, ref in md.views(doc):
            drawing = drawings.of_view(doc, kind, ref, "x")
            laid = dw.on_paper(drawing.net, drawing.net_place, scale_of(kind) / 1000.0)[0]
            self.assertLessEqual(laid.left, 2, (kind, ref))
            if kind == md.SCHEME:
                self.assertEqual(overlaps(drawing.net), [], ref)
        stops = [m for which in ("cold", "hot") for m in drawings.of_view(doc, md.SCHEME, which, "x").net.marks if m.kind == "stop"]
        self.assertEqual(stops, [])                                             # (no pipe left going nowhere)

    def test_gutters_and_their_downpipes(self):
        doc, spec = Document(), catalog.BY_KEY["parede_alv_20"]
        for a, b in (((0, 0), (10, 0)), ((10, 0), (10, 6)), ((10, 6), (0, 6)), ((0, 6), (0, 0))):
            bim.add_wall(doc, np.array(a + (0.0,), dtype=float), np.array(b + (0.0,), dtype=float), spec, height=3.0)
        roof = bim.add_roof(doc, [(-0.1, -0.1), (10.1, -0.1), (10.1, 6.1), (-0.1, 6.1)], next(s for s in catalog.types() if s.kind == "roof"))
        a, b, out = max(bim.roof_eaves(doc, roof), key=lambda e: float(np.linalg.norm(e[1] - e[0])))
        gutter = bim.add_gutter(doc, a, b, out, shape="meia_cana", downpipes="ambos")
        self.assertEqual({(k, r.partition("|")[0]) for k, r in md.views(doc)}, {(md.PLAN, "rain")})   # (joined to nothing: no scheme)
        def risers():
            return [m for m in drawings.of_view(doc, md.PLAN, md.views(doc)[0][1], "x").net.marks if m.kind == "riser"]
        self.assertEqual(len(risers()), 2)
        words = said(drawings.of_view(doc, md.PLAN, md.views(doc)[0][1], "x"))
        self.assertTrue({"Ø80"} <= set(words), words)
        bim.set_gutter(doc, gutter, downpipes="fim")
        self.assertEqual(len(risers()), 1)
        notes = lambda: " ".join(drawings.of_view(doc, md.PLAN, md.views(doc)[0][1], "x").net.notes)    # noqa: E731
        self.assertNotIn("sem tubo de queda", notes())
        bim.set_gutter(doc, gutter, downpipes="nenhum")                         # (found on the example house: nothing said it leads nowhere)
        self.assertIn("1 caleira sem tubo de queda", notes())


class Turned(unittest.TestCase):
    def test_a_pipe_told_from_its_other_end_is_the_same_pipe(self):
        doc = house()
        run(doc, "doc.mep.water.generate", {"what": "water", "water_side": "down", "sewer_side": "down"})
        guid = next(iter(sorted(p.id for p in md.read(doc).of("cold") if not p.upright and math.dist(p.a, p.b) > 1.0)))
        a, b, _z = doc.ifc.segment_params(guid)
        before = {(c, lvl) for c, lvl in ((f["code"], f["level"]) for f in run(doc, "doc.mep.connectivity").data["findings"])}
        from arqbim.model.document import IfcCommand
        doc.execute(IfcCommand("x", lambda ifc: ifc.turn_segment(guid), plan=False))
        c, d, _z = doc.ifc.segment_params(guid)
        self.assertTrue(np.allclose(a, d, atol=1e-6) and np.allclose(b, c, atol=1e-6))
        after = {(f["code"], f["level"]) for f in run(doc, "doc.mep.connectivity").data["findings"]}
        self.assertEqual(before, after)
        self.assertEqual(mep.graph(doc).findings, mep.graph(doc).findings)


class Tables(unittest.TestCase):
    """(0.732) A table taller than its sheet goes on in columns side by side."""

    def table(self, rows, totals=""):
        return drawings.TableDrawing("Quadro", ["Nome", "Valor"], [["T{}".format(k), str(k)] for k in range(rows)], totals)

    def test_folded_only_when_it_does_not_go(self):
        from arqbim.model import sheets
        for rows, blocks in ((10, 1), (42, 1), (43, 2), (100, 3)):
            for totals in ("", "Total"):
                size = sheets.extent(self.table(rows, totals))
                n, got = sheets.folded(size, 392.0, 225.0)
                with self.subTest(rows=rows, totals=totals):
                    self.assertLessEqual(abs(n - blocks), 1 if totals else 0)
                    self.assertLessEqual(got[2] + sheets.LABEL_H, 225.0)
                    lines = rows + (1 if totals else 0)
                    self.assertGreaterEqual(n * (round(got[2] / size[3]) - 1), lines)
                    self.assertLess((n - 1) * (round(got[2] / size[3]) - 1), lines)

    def test_in_a_layout_and_too_long_for_any(self):
        from arqbim.model import sheets
        sheet = sheets.Sheet("Q", "A3", [sheets.Placed("schedule", "water")])
        size = sheets.extent(self.table(100))
        frame = sheets.layout(sheet, [size])[0]
        self.assertGreater(frame.blocks, 1)
        left, top, w, h = sheets.view_area(sheet)
        x, y, fw, fh = frame.rect()
        self.assertTrue(x >= left - 0.01 and y >= top - 0.01 and x + fw <= left + w + 0.01 and y + fh <= top + h + 0.01)
        self.assertEqual(sheets.layout(sheet, [sheets.extent(self.table(20))])[0].blocks, 1)
        self.assertEqual(sheets.folded(sheets.extent(self.table(5000)), w, h)[0], 1)              # (no sheet takes it: as it was)
        self.assertEqual(sheets.folded(("mm", 100.0, 900.0), w, h), (1, ("mm", 100.0, 900.0)))    # (a kind that does not go on so)


if __name__ == "__main__":
    unittest.main()
