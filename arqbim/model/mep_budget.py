"""(0.744) The networks' measurements and budget on a project (docs/ARQSYNTH_AUTOMEP.md §7-S; the request's §44): every pipe, conduit, duct,
valve, piece of equipment and point there is, whoever put it, gathered by article (core/mep/budget.py); what is worked out from them and is not
in the model (supports, insulation, trenches, wires, tests…), told as an estimate with its sum; the architect's prices, kept in the project.

Nothing of it is written on the elements and nothing is out of date: it is read from the model whenever it is looked at. The prices are of the
articles, not of the pipes: networks made again have them at once."""

import csv
import json
import math
import os
import weakref
from dataclasses import dataclass, field

import numpy as np
from shapely.geometry import LineString, Point
from shapely.strtree import STRtree

from ..core.appliances import HEATERS
from ..core.mep import budget as bq
from ..core.mep import electrical as el
from ..i18n import _STRINGS, decimal_sep, lang, t
from ..ifc import catalog
from ..ifc.electrical import FIRE, POINTS
from . import mep, water_calc
from .kept import Kept

ROW, RATE = "mep:", "%"             # a table's row: "mep:<article>", "mep:%<percentage>"
STAMP = "AutoMEPPrecos"             # the building's: the architect's prices and percentages (JSON)
CHAPTER = {"cold": "cold", "hot": "hot", "sewage": "drains", "waste": "drains", "rain": "rain", "reuse": "reuse", "gas": "gas",
           "refrigerant_liquid": "hvac", "refrigerant_gas": "hvac", "condensate": "hvac", "supply_air": "hvac", "return_air": "hvac", "exhaust": "hvac", "fresh_air": "hvac"}
KIND = {"cold": "water", "hot": "water", "reuse": "water", "gas": "water", "hvac": "water", "drains": "drain", "rain": "drain", "other": "water"}
HELD = {"water": "TUBO", "drain": "ESGOTO", "duct": "CONDUTA"}
IN_THE_GROUND = 0.03                # m under the ground: all of a pipe lower than this is buried
UPRIGHT = 0.05                      # m a pipe goes along in plan, and is upright all the same
TELECOM = {"data_outlet": "DADOS", "wifi_point": "DADOS", "tv_outlet": "TV", "intercom": "PORTEIRO", "door_station": "PORTEIRO"}
BOXED = ("outlet", "outlet_double", "outlet_counter", "switch", "switch_two_way", "data_outlet", "tv_outlet")       # each in a box in its wall
# what is looked at every year: (its code, the names of what it is, unit)
EVERY_YEAR = (("AGUA-QUENTE", tuple("appliance." + k for k in HEATERS), "un"), ("RESERVATORIO", ("appliance.water_tank", "appliance.rain_tank"), "un"),
              ("BOMBA", ("appliance.water_pump",), "un"), ("CAIXAS", ("appliance.inspection_chamber", "appliance.rain_chamber"), "un"),
              ("CALHAS", ("mep.rw.name.gutter",), "m"), ("CLIMA", ("equipment.ducted_unit", "equipment.split_wall", "equipment.ahu"), "un"),
              ("SOLAR", ("mep.sl.name.pv_panel", "mep.sl.name.solar_collector"), "un"))
PITS = ("CAIXA-DE-VISITA.", "CAIXA-PLUVIAL.", "RESERVATORIO-DE-AGUA-DA-CHUVA.")     # …and what goes into a hole of its own
JOINED = ("PVC", "MULTI", "COBRE", "FRIO", "VD", "CONDUTA")         # the pipes whose bends and tees have an article of their own
OLD = ("EXISTING", "DEMOLISH")      # what is there already is not bought again
CARRIED = ("cold", "hot", "drains")      # what an alternative of the water and drainage lays (model/mep_options.py)
_KEPT = Kept()
_SAME = weakref.WeakKeyDictionary()      # doc -> (its revision before its prices changed, the language, its Read): the same after


def _n(value, digits=2):
    return "{:.{}f}".format(float(value), digits).replace(".", decimal_sep())


@dataclass
class Read:
    lines: list = field(default_factory=list)       # [bq.Line]
    notes: list = field(default_factory=list)       # [(code, how many)] what is not counted


# ---------------------------------------------------------------- the prices kept

def data(doc):
    building = mep._building(doc.ifc) if getattr(doc, "ifc", None) is not None else None
    raw = doc.ifc._params(building).get(STAMP) if building is not None else None
    try:
        return bq.clean(json.loads(raw) if raw else {})
    except (TypeError, ValueError):
        return bq.clean({})


def write(doc, after, label):
    """The project's prices and percentages changed: one undo step, none when nothing changes. Whether they did."""
    from .document import IfcCommand
    after = bq.clean(after)
    if after == data(doc):
        return False

    class Prices(IfcCommand):
        """(done, undone, done again: nothing is measured again)"""

        def _keeping(self, d, act):
            before, was = _KEPT.get(d, lang()), d.revision
            act(d)
            if before is not Kept.MISS:
                _SAME[d] = (was, lang(), before)

        def do(self, d):
            self._keeping(d, super().do)

        def undo(self, d):
            self._keeping(d, super().undo)

    def action(ifc):
        building = mep._building(ifc)
        if building is not None:
            ifc._set_params(building, {STAMP: json.dumps(after, sort_keys=True, ensure_ascii=False) if after["prices"] or after["rates"] else ""})
    doc.execute(Prices(label, action, plan=False))
    return True


def currency(doc):
    """The money of the project's country; "" when no country was said."""
    return {"PT": "€", "CV": "CVE"}.get(mep.country_of(doc) or "", "")


def money(doc, value):
    return written(value, currency(doc))


def written(value, coin):
    """An amount of money as it is written: «1 234,50 €»."""
    whole = "{:,.2f}".format(float(value)).replace(",", "\u00a0")
    return (whole.replace(".", decimal_sep()) + "\u00a0" + coin).strip("\u00a0")


# ---------------------------------------------------------------- what is in the model

def _code(key):
    """The Portuguese words of something as an article's code, the same in every language: «REGISTO-DE-CORTE»."""
    return bq.slug(_STRINGS[key][0])


def _type(e):
    return next((rel.RelatingType for rel in getattr(e, "IsTypedBy", None) or ()), None)


class _Reader:
    def __init__(self, doc):
        self.doc, self.ifc, self.lines, self.notes = doc, doc.ifc, bq.Lines(), {}
        self.keys = {name: spec.key for spec in catalog.types() if spec.kind in ("pipe", "duct", "conduit") for name in (spec.name_pt, spec.name_en)}
        self.counted, self.sizes, self.conduits = {}, {}, []         # {segment: its chapter}, {…: mm}, [(guid, a, b)]
        self.gutters = None                                          # {gutter: m}, once there is one
        self.start, self.telecom = 0, 0                              # equipment to be started | points with a cable to test

    def note(self, code, n=1):
        self.notes[code] = self.notes.get(code, 0) + n

    def add(self, o, chapter, code, words, unit="un", amount=1.0):
        self.lines.add(chapter, code.upper(), words, unit, amount, o.id)

    def _product(self, e, prefix, fallback):
        """(its article's code, its words, its catalogue key) of a segment, by its type."""
        type_ = _type(e)
        name = (getattr(type_, "Name", None) or "").strip()
        key = self.keys.get(name)
        what, size = bq.family(key, name or fallback)
        return ".".join(x for x in (prefix, what, size) if x), name or fallback, key

    def segment(self, o, e):
        ifc, cls = self.ifc, e.is_a()
        if cls == "IfcCableCarrierSegment" or cls == "IfcCableSegment":
            try:
                a, b, _z = ifc.segment_params(o.id)
            except Exception:                           # noqa: BLE001 (another program's, with no length said)
                return self.note("no_length")
            code, words, _key = self._product(e, "TUBO" if cls == "IfcCableCarrierSegment" else "CABO", t("elem.conduit"))
            self.conduits.append((o.id, np.asarray(a, float), np.asarray(b, float)))
            return self.add(o, "power", code, words, "m", float(np.linalg.norm(np.subtract(b, a))))
        if ifc.kind_of(o.id) == "gutter":
            return self.gutter(o)
        length = water_calc._length(ifc, e)
        if length <= 0:
            return self.note("no_length")
        chapter = CHAPTER.get(ifc.system_of(o.id), "other")
        duct = cls == "IfcDuctSegment"
        chapter = "hvac" if duct else chapter
        code, words, key = self._product(e, "" if duct else "TUBO", t("mep.bq.duct" if duct else "mep.bq.pipe"))
        try:
            mm = 1000.0 * max(ifc._size(e))
        except Exception:                               # noqa: BLE001 (another program's: no profile to read)
            mm = 1000.0 * (water_calc._outer(ifc, e) or 0.0)
        if key is None and mm and "Ø" not in words:
            code, words = "{}.{:.0f}".format(code, mm), "{} Ø{:.0f}".format(words, mm)
        self.counted[o.id], self.sizes[o.id] = "duct" if duct else chapter, mm
        return self.add(o, chapter, code, words, "m", length)

    def gutter(self, o):
        if self.gutters is None:
            self.gutters = {g: float(np.linalg.norm(np.subtract(b, a)[:2])) for g, a, b, *_ends in self.ifc.gutter_lines()}
        if not self.gutters.get(o.id):
            return self.note("no_length")
        w, h = (round(100 * x) for x in self.ifc.gutter_size(o.id))
        half = self.ifc.gutter_shape(o.id) == "meia_cana"
        return self.add(o, "rain", "CALHA.MEIA-CANA.{}".format(w) if half else "CALHA.{}X{}".format(w, h),
                        t("mep.bq.gutter_round", w=w) if half else t("mep.bq.gutter", w=w, h=h), "m", self.gutters[o.id])

    def fitting(self, o, e):
        cls = e.is_a()
        chapter = "power" if cls.startswith("IfcCable") else "hvac" if cls == "IfcDuctFitting" else CHAPTER.get(self.ifc.system_of(o.id), "other")
        name = (getattr(_type(e), "Name", None) or "").split("— ", 1)[-1].strip()
        what, _size = bq.family(self.keys.get(name), "")
        if what not in JOINED:                          # (another program's, or a type of the architect's: they cannot be told apart by their pipe)
            what = {"power": "VD", "hvac": "CONDUTA"}.get(chapter, "OUTRAS")
        self.add(o, chapter, bq.JOINTS + what, t("mep.bq.joints." + what.lower()))

    def piece(self, o):
        p = self.ifc.piece_params(o.id)
        self.add(o, CHAPTER.get(self.ifc.system_of(o.id), "other"), "{}.{:.0f}".format(_code("mep.pc.kind." + p["kind"]), p["size"]),
                 "{} Ø{:.0f}".format(t("mep.pc.kind." + p["kind"]), p["size"]))

    def appliance(self, o):
        p = self.ifc.appliance_params(o.id)
        kind, own = p["kind"], p.get("supply") or {}
        name, code = t("appliance." + kind), _code("appliance." + kind)
        if kind in HEATERS:
            self.start += 1
            storage = HEATERS[kind][0] == "storage"
            return self.add(o, "hot", "{}.{:g}".format(code, p["capacity"]), "{} {:g} {}".format(name, p["capacity"], "l" if storage else "l/min"))
        if kind in ("water_tank", "rain_tank"):
            litres = round(float(own.get("litres") or 0.0))
            return self.add(o, "cold" if kind == "water_tank" else "reuse", "{}.{}".format(code, litres), "{} {} l".format(name, litres))
        if kind == "water_pump":
            self.start += 1
            units = int(own.get("units") or 1)
            return self.add(o, "cold", "{}.{}".format(code, units), t("mep.bq.pumps", name=name, n=units) if units > 1 else name)
        if kind in ("inspection_chamber", "rain_chamber"):
            side = round(100 * float(own.get("side") or 0.0))
            deep = max(math.ceil(2 * float(own.get("deep") or 0.0) - 1e-6) / 2, 1.0)
            return self.add(o, "drains" if kind == "inspection_chamber" else "rain", "{}.{}.{:.0f}".format(code, side, 100 * deep),
                            t("mep.bq.chamber", name=name, side=side, deep=_n(deep)))
        if kind == "garden_tap":
            return self.add(o, "reuse", code, name)
        return self.note("appliance")                   # (the kitchen's: furniture, not networks)

    def point(self, o, kind):
        if kind in FIRE:
            chapter = "fire"
        elif kind in TELECOM or kind == "telecom_cabinet":
            chapter = "telecom"
        else:
            chapter = "power"
        self.telecom += kind in TELECOM
        self.add(o, chapter, _code("point." + kind), t("point." + kind))

    def other(self, o, e):
        name = (getattr(_type(e), "Name", None) or e.ObjectType or o.name or e.is_a()).strip()
        self.add(o, "other", "OUTRO." + bq.slug(name), name)

    def element(self, o, e):
        ifc, cls = self.ifc, e.is_a()
        kind = ifc.kind_of(o.id)
        if kind == "pipe_piece":
            return self.piece(o)
        if e.is_a("IfcFlowSegment"):
            return self.segment(o, e)
        if e.is_a("IfcFlowFitting") and cls != "IfcJunctionBox":
            return self.fitting(o, e)
        if kind == "appliance":
            return self.appliance(o)
        if kind == "fixture":
            what = ifc.fixture_params(o.id)["kind"]
            return self.add(o, "fixtures", _code("fixture." + what), t("fixture." + what))
        if cls == "IfcLightFixture":
            what = ifc._params(e).get("Luminaria")
            return self.add(o, "power", "LUMINARIA" + ("." + _code("light." + what) if what else ""), t("mep.bq.light", what=t("light." + what)) if what else t("elem.light"))
        if kind == "electrical":
            return self.point(o, ifc.point_params(o.id)["kind"])
        if kind == "equipment":
            what = ifc.equipment_params(o.id)["kind"]
            self.start += what != "outdoor_unit"
            return self.add(o, "hvac", _code("equipment." + what), t("equipment." + what))
        if cls == "IfcAirTerminal" and kind is not None:
            what = ifc.terminal_params(o.id)["kind"]
            return self.add(o, "hvac", _code("terminal." + what), t("terminal." + what))
        gas = ifc.gas_params(o.id) if cls in ("IfcTank", "IfcValve", "IfcFlowMeter") else None
        if gas is not None:
            return self.add(o, "gas", _code("mep.gs.name." + gas["kind"]), t("mep.gs.name." + gas["kind"]))
        solar = ifc.solar_params(o.id) if cls in ("IfcSolarDevice", "IfcTransformer", "IfcElectricFlowStorageDevice") else None
        if solar is not None:
            self.start += solar["kind"] == "inverter"
            size = "{:.0f} W".format(solar["power"]) if solar["power"] else "{:g} kWh".format(solar["capacity"]) if solar["capacity"] else ""
            return self.add(o, "solar", _code("mep.sl.name." + solar["kind"]) + ("." + bq.slug(size) if size else ""),
                            " ".join(x for x in (t("mep.sl.name." + solar["kind"]), size) if x))
        rain = ifc.rain_params(o.id) if cls == "IfcWasteTerminal" else None
        if rain is not None:
            size, name = "Ø{:.0f}".format(1000 * rain["d"]) if rain["d"] else "", "mep.rw.name." + ("outlet" if rain["kind"] == "outlet" else "drain")
            return self.add(o, "rain", _code(name) + ("." + size[1:] if size else ""), " ".join(x for x in (t(name), size) if x))
        from . import mep_electric as me
        what = me.kind_of(ifc, e)
        if what in POINTS:
            return self.point(o, what)
        return self.other(o, e)

    def read(self):
        from . import design_options, phase_tables
        doc = self.doc
        aside, phased = design_options.not_main(doc), phase_tables.has_phases(doc)
        for o in sorted((o for o in doc.objects.values() if getattr(o, "is_bim", False)), key=lambda o: str(o.id)):
            if not o.ifc_class.startswith("Ifc"):
                continue
            e = self.ifc.by_guid(o.id)
            if e is None or not e.is_a("IfcDistributionElement") or o.id in aside:
                continue
            if phased and doc.status_of(o.id) in OLD:
                self.note("old")
                continue
            self.element(o, e)

    # ------------------------------------------------------------ what is worked out from it

    def guess(self, chapter, code, words, unit, amount, guids=(), **how):
        """An estimated line: its sum in words, `mep.bq.how.<code>`."""
        if amount <= 1e-6:
            return
        line = self.lines.add(chapter, code, words, unit, amount, estimated=True)
        line.guids = list(dict.fromkeys([*line.guids, *guids]))
        line.how = t("mep.bq.how." + (how.pop("say", None) or code.split(".")[0].lower()), **how)

    def wires(self):
        """The circuits' breakers, their wires, and the conduits nobody drew; the telecommunications' cables."""
        ifc, sizes, undrawn, axis, unknown = self.ifc, {}, 0.0, None, 0
        from . import mep_electric as me
        circuits = ifc.circuits()
        for guid, _name in circuits:
            r = ifc.circuit_report(guid)
            points = [g for g in ifc.circuit_points(guid) if g is not None]
            self.lines.add("power", "DISJUNTOR.{:g}".format(r["breaker"]), t("mep.bq.breaker", a="{:g}".format(r["breaker"])), "un").guids.extend(points)
            length = r["conduit"]
            if length <= 1e-6:
                if axis is None:
                    axis = el.axis_of(me.read(self.doc, None).rooms)
                length = me._expected(ifc, guid, axis)
                undrawn += length
            if length <= 1e-6:
                unknown += 1
                continue
            metres, on = sizes.setdefault(r["section"], [0.0, []])
            sizes[r["section"]][0] = metres + length
            on.extend(points)
        for section, (metres, on) in sizes.items():
            self.guess("power", "FIO.{:g}".format(section).replace(",", "."), t("mep.bq.wire", s="{:g}".format(section).replace(".", decimal_sep())), "m",
                       bq.WIRES * metres, on, n=bq.WIRES, m=_n(metres))
        self.guess("power", "TUBO.CABOS", t("mep.bq.no_conduit"), "m", undrawn, say="conduit", m=_n(undrawn))
        if unknown:
            self.note("circuit", unknown)
        if self.telecom:
            from . import mep_telecom
            found = mep_telecom.report(self.doc)
            cables = {}
            for box in found.cabinets:
                for g, kind, metres in [*box.points, *((g, "data_outlet", m) for g, m in box.homes)]:
                    one = cables.setdefault(TELECOM.get(kind, "DADOS"), [0.0, []])
                    one[0] += metres
                    one[1].append(g)
            for what, (metres, on) in cables.items():
                self.guess("telecom", "CABO." + what, t("mep.bq.cable." + what.lower()), "m", metres, on, n=len(on))
            if found.loose:
                self.note("loose", len(found.loose))

    def boxes(self):
        for chapter in ("power", "telecom"):
            lines = [x for x in (self.lines.get(chapter, _code("point." + k)) for k in BOXED) if x is not None]
            self.guess(chapter, "CAIXA.APARELHAGEM", t("mep.bq.box"), "un", sum(x.amount for x in lines), [g for x in lines for g in x.guids])

    def pipes(self):
        """The supports, the insulation, the trenches, the holes and the chases."""
        nodes = mep.graph(self.doc).nodes
        there = [(g, np.asarray(nodes[g].ports[0].at, float), np.asarray(nodes[g].ports[1].at, float)) for g in self.counted
                 if g in nodes and len(nodes[g].ports) == 2]
        pits = self.on(PITS)
        if not there and not self.conduits and not pits:
            return
        site = _Ground(self.doc)
        supports, dug, sand, buried = {}, 0.0, 0.0, []
        for g, a, b in there:
            chapter, mm, length = self.counted[g], self.sizes[g], float(np.linalg.norm(b - a))
            upright = math.dist(a[:2], b[:2]) < UPRIGHT
            under = [site.top(p) - float(p[2]) for p in (a, b)]
            if min(under) > IN_THE_GROUND:
                if not upright:
                    more = bq.trench(length, mm, sum(under) / 2 + mm / 2000.0)
                    dug, sand = dug + more[0], sand + more[1]
                    buried.append(g)
                continue
            what = "duct" if chapter == "duct" else KIND[chapter]
            one = supports.setdefault(("hvac" if chapter == "duct" else chapter, what), [0.0, 0.0, []])
            one[0] += length / bq.support_step(what, mm, upright)
            one[1] += length
            one[2].append(g)
        for (chapter, what), (n, metres, on) in supports.items():
            self.guess(chapter, "SUPORTES." + HELD[what], t("mep.bq.supports." + what), "un", n, on, m=_n(metres))
        hot = {}
        for g, a, b in there:                           # (all of the hot water's)
            if self.counted[g] == "hot":
                one = hot.setdefault(round(self.sizes[g]), [0.0, []])
                one[0] += float(np.linalg.norm(b - a))
                one[1].append(g)
        for mm, (m, on) in sorted(hot.items()):
            self.guess("hot", "ISOLAMENTO.{}".format(mm), t("mep.bq.insulation", mm=mm), "m", m, on)
        under = set(buried)
        n = _n(sum(float(np.linalg.norm(b - a)) for g, a, b in there if g in under))
        self.guess("works", "VALA", t("mep.bq.trench"), "m3", dug, buried, m=n)
        self.guess("works", "AREIA", t("mep.bq.sand"), "m3", sand, buried, m=n)
        self.pits(site, pits)
        self.walls(site, [x for x in there if x[0] not in under])

    def on(self, starts):
        """[GlobalId] of what the articles whose codes start so are measured on."""
        return [g for x in self.lines.sorted() if x.code.startswith(starts) for g in x.guids]

    def pits(self, site, guids):
        dug, on = 0.0, []
        for o in (self.doc.get(g) for g in guids):
            box = o.mesh.bounds() if getattr(o, "mesh", None) is not None else None
            if box is not None:
                lo, hi = box
                dug += bq.pit(float(hi[0] - lo[0]), float(hi[1] - lo[1]), site.top((lo + hi) / 2) - float(lo[2]))
                on.append(o.id)
        self.guess("works", "ESCAVACAO", t("mep.bq.pit"), "m3", dug, on, n=len(on))

    def walls(self, site, there):
        """How often a pipe goes through a wall or a slab; the metres of pipe and conduit inside the walls."""
        through, floors, roofs, inside, on, over, out, cut = 0, 0, 0, 0.0, [], [], [], []
        for g, a, b in [*there, *self.conduits]:
            conduit = g not in self.counted
            flat = math.dist(a[:2], b[:2]) >= UPRIGHT
            low, high = sorted((float(a[2]), float(b[2])))
            shape = LineString([a[:2], b[:2]]) if flat else Point((a[:2] + b[:2]) / 2)
            for wall, z0, z1 in site.walls_at(shape):
                if min(high, z1) - max(low, z0) < (0.05 if not flat else -1e-6):
                    continue
                if not flat:
                    inside += min(high, z1) - max(low, z0)
                    cut.append(g)
                elif wall.contains(Point(a[:2])) or wall.contains(Point(b[:2])) or conduit:
                    m = shape.intersection(wall).length
                    if m > 0.10:
                        inside += m
                        cut.append(g)
                else:
                    through += 1
                    on.append(g)
            if not flat and not conduit:
                n = sum(1 for slab, z in site.slabs_at(shape) if low < z < high)
                floors += n
                over += [g] * bool(n)
                n = len(site.roofs_at(a, low, high))
                roofs += n
                out += [g] * bool(n)
        self.guess("works", "PASSAGEM.PAREDE", t("mep.bq.hole.wall"), "un", through, on, say="hole")
        self.guess("works", "PASSAGEM.LAJE", t("mep.bq.hole.slab"), "un", floors, over, say="hole")
        self.guess("works", "PASSAGEM.COBERTURA", t("mep.bq.hole.roof"), "un", roofs, out, say="hole")
        self.guess("works", "ROCO", t("mep.bq.chase"), "m", inside, cut)

    def closing(self):
        """The tests, the starting up, the transport; what there is to do every year."""
        lines = self.lines.sorted()
        have = {x.chapter for x in lines if x.unit == "m" and not x.code.startswith("CALHA.")}
        whole = lambda code: self.guess("tests", "ENSAIO." + code, t("mep.bq.test." + code.lower()), "vg", 1)      # noqa: E731
        if have & {"cold", "hot"}:
            whole("AGUA")
        for chapter, code in (("drains", "ESGOTO"), ("rain", "PLUVIAL"), ("reuse", "REGA"), ("gas", "GAS")):
            if chapter in have:
                whole(code)
        if any(x.chapter == "power" for x in lines):
            whole("ELETRICO")
        self.guess("tests", "ENSAIO.DADOS", t("mep.bq.test.dados"), "un", self.telecom, say="point", n=self.telecom)
        self.guess("tests", "ARRANQUE", t("mep.bq.start"), "un", self.start, n=self.start)
        if lines:
            self.guess("works", "TRANSPORTE", t("mep.bq.transport"), "vg", 1)
        for code, keys, unit in EVERY_YEAR:
            starts = tuple(_code(k) for k in keys)
            mine = [x for x in lines if x.code.split(".")[0] in starts]
            self.guess(bq.YEARLY, "ANUAL." + code, t("mep.bq.yearly." + code.lower()), unit, sum(x.amount for x in mine), [g for x in mine for g in x.guids])
        if "gas" in have:
            self.guess(bq.YEARLY, "ANUAL.GAS", t("mep.bq.yearly.gas"), "vg", 1)


class _Ground:
    """The building the pipes go through: its walls, its slabs, how high the ground is."""

    def __init__(self, doc):
        from . import autostructure as au
        from . import mep_rain, mep_rain_places  # noqa: F401  (the first: the rain's pieces are known by it)
        from . import mep_water as mw
        self.site = mep_rain_places.Site(doc)
        building = au.read(doc)
        self._walls = [(mw._strip(w, 0.0, math.dist(w.a, w.b), w.thickness / 2), float(s.level), float(s.level + s.height))
                       for s in building.storeys for w in s.walls]
        self._slabs = [(mw._shadow(o.mesh), (lo + hi) / 2) for _g, lo, hi, o in self.site.slabs]
        self._tree, self._over = (STRtree([x[0] for x in those]) if those else None for those in (self._walls, self._slabs))

    def top(self, p):
        """z of the ground over a place: the lowest floor's inside the building, the earth's outside."""
        at, out = Point(float(p[0]), float(p[1])), self.site.ground(p[:2])
        inside = [z for (_key, z, _h), face in zip(self.site.levels, self.site.faces) if not face.is_empty and face.contains(at)]
        return min([out, *inside])

    def walls_at(self, shape):
        return [self._walls[k] for k in sorted(self._tree.query(shape, predicate="intersects"))] if self._tree is not None else []

    def roofs_at(self, p, low, high):
        """The roofs an upright pipe between two heights goes out by."""
        at = Point(float(p[0]), float(p[1]))
        return {q.roof for q in self.site.planes if low < q.height(at.coords[0]) < high and q.ring.distance(at) < 1e-6}

    def slabs_at(self, shape):
        return [self._slabs[k] for k in sorted(self._over.query(shape, predicate="intersects"))] if self._over is not None else []


def _there(doc):
    """The project's Read when it is worked out already, or None: the prices alone change nothing of it (the revision that follows is
    theirs, and only theirs, when it is the very next one)."""
    kept = _KEPT.get(doc, lang())
    if kept is not Kept.MISS:
        return kept
    was = _SAME.pop(doc, None)
    return _KEPT.put(doc, was[2], lang()) if was is not None and was[:2] == (doc.revision - 1, lang()) else None


def count(doc):
    """How many lines the table has, for the list of the tables: None when that is not known yet (they are not measured only to be counted)."""
    if getattr(doc, "ifc", None) is None or not next(iter(doc.ifc.file.by_type("IfcDistributionElement")), None):
        return 0
    found = _there(doc)
    return len(found.lines) if found is not None else None


def read(doc):
    """The project's Read, kept until it changes."""
    kept = _there(doc)
    if kept is not None:
        return kept
    if getattr(doc, "ifc", None) is None or getattr(doc, "loading", False):
        return Read()
    r = _Reader(doc)
    r.read()
    if r.lines.sorted():
        r.wires()
        r.boxes()
        r.pipes()
        r.closing()
    return _KEPT.put(doc, Read(r.lines.sorted(), sorted(r.notes.items())), lang())


def laid(doc):
    """[bq.Priced] of what laying the water and the drains another way changes: their pipes, pieces and chambers, and the work they give —
    not the heaters, the tanks and the pumps, which are the same in all of them."""
    r = _Reader(doc)
    r.read()
    same = tuple(_code("appliance." + k) for k in (*HEATERS, "water_tank", "water_pump"))
    kept = [x for x in r.lines.sorted() if x.chapter in CARRIED and x.code.split(".")[0] not in same]
    r.lines, r.conduits = bq.Lines(), []
    r.counted = {g: c for g, c in r.counted.items() if c in CARRIED}
    for x in kept:
        r.lines.add(x.chapter, x.code, x.words, x.unit, x.amount).guids.extend(x.guids)
    r.pipes()
    return bq.priced(r.lines.sorted(), data(doc)["prices"])


# ---------------------------------------------------------------- the budget

def priced(doc):
    """[bq.Priced] of every line of the project."""
    return bq.priced(read(doc).lines, data(doc)["prices"])


def sums(doc):
    return bq.sums(priced(doc), data(doc)["rates"])


def chapter_name(key):
    return t("mep.bq.ch." + key)


def basis_of(x):
    """Where a line's quantity comes from, in words."""
    if x.line.estimated:
        return t("mep.bq.estimated", how=x.line.how)
    return t("mep.bq.in_pipe") if x.included else t("mep.bq.measured")


def quantity_of(line):
    """A line's quantity as it is shown: pieces are whole numbers."""
    return int(line.quantity) if line.unit in ("un", "vg") else line.quantity


def paper_table(doc):
    """(headings, rows, the line under them) of the measurements on a sheet: only what is read there, the chapters as titles, what is
    estimated marked — narrow, so that a long one goes on in columns side by side (sheets.folded)."""
    from . import schedules
    found, out, chapter = priced(doc), [], None
    write = lambda column, value: schedules.text_of(column, value, decimal_sep())       # noqa: E731
    for x in found:
        if x.line.chapter != chapter:
            chapter = x.line.chapter
            out.append([chapter_name(chapter).upper()] + [""] * 5)
        out.append([x.line.words + (" *" if x.line.estimated else ""), t("mep.bq.unit." + x.line.unit), write("quantity", quantity_of(x.line)),
                    write("price_material", x.material), write("price_labour", x.labour), write("line_cost", x.cost)])
    heads = [t("sched.col.designation"), *(t("mep.bq.paper." + k) for k in ("unit", "quantity", "material", "labour")), t("sched.col.line_cost")]
    s = sums(doc)
    parts = [t("mep.bq.paper.note")] if any(x.line.estimated for x in found) else []
    if s.priced:
        parts.append(t("mep.bq.foot_sum", total=money(doc, s.net)))
        parts += [t("mep.bq.foot_missing", n=len(s.missing))] if s.missing else []
    return heads, out, "   ".join(parts)


def rows(doc):
    """The table «Redes: medições e orçamento»: a line an article of a chapter. What is paid every year has a column of its own: it is not to
    be added to the works."""
    return [{"guid": ROW + x.line.code, "guids": list(x.line.guids), "kind": "mep_quantities", "type": chapter_name(x.line.chapter), "storey": "",
             "name": x.line.words, "chapter_name": chapter_name(x.line.chapter), "article": x.line.code, "designation": x.line.words,
             "unit_name": t("mep.bq.unit." + x.line.unit), "quantity": quantity_of(x.line), "basis": basis_of(x), "price_material": x.material,
             "price_labour": x.labour, "line_cost": None if x.line.chapter == bq.YEARLY else x.cost,
             "yearly_cost": x.cost if x.line.chapter == bq.YEARLY else None} for x in priced(doc)]


def summary_rows(doc):
    """The table «Redes: resumo do orçamento»: a line a chapter, then what is added, the total, the yearly work."""
    s = sums(doc)

    def row(key, words, cost, material=None, labour=None, missing=None, percent=None):
        return {"guid": ROW + RATE + key, "guids": [], "kind": "mep_budget", "type": words, "storey": "", "name": words, "designation": words, "percent": percent,
                "sum_material": material, "sum_labour": labour, "sum_cost": cost, "unpriced": missing}
    def some(cost, n):                                  # (nothing priced: there is no sum to show, not a sum of nothing)
        return cost if n else None
    out = []
    for c in bq.CHAPTERS:
        if c in s.chapters and c != bq.YEARLY:
            material, labour, cost, missing, n = s.chapters[c]
            out.append(row(c, chapter_name(c), some(cost, n), some(material, n), some(labour, n), missing))
    if not out:
        return []
    out.append(row("net", t("mep.bq.net"), some(s.net, s.priced), missing=len(s.missing)))
    for key, cost in (("waste", s.waste), ("contingency", s.contingency), ("vat", s.vat)):
        out.append(row(key, t("mep.bq.rate." + key), some(cost, s.priced and s.rates.get(key)), percent=s.rates.get(key, 0.0)))
    out.append(row("total", t("mep.bq.total"), some(s.total, s.priced), missing=len(s.missing)))
    if bq.YEARLY in s.chapters:
        material, labour, cost, missing, n = s.chapters[bq.YEARLY]
        out.append(row(bq.YEARLY, t("mep.bq.yearly_apart"), some(cost, n), some(material, n), some(labour, n), missing))
    return out


def total_words(doc):
    """[line]: what the budget comes to and how much of it there is to trust."""
    s = sums(doc)
    n = len(s.missing)
    if not s.priced:
        return [t("mep.bq.no_prices", n=n)] if n else []
    out = [t("mep.bq.sum", total=money(doc, s.total), n=s.priced) if s.total != s.net else t("mep.bq.sum_net", total=money(doc, s.net), n=s.priced)]
    if n:
        out.append(t("mep.bq.unpriced", n=n))
    if s.estimated:
        out.append(t("mep.bq.parts", measured=money(doc, s.measured), estimated=money(doc, s.estimated)))
    added = [t("mep.bq.added." + k, p=_n(s.rates[k], 1 if s.rates[k] % 1 else 0), v=money(doc, v)) for k, v in (
        ("waste", s.waste), ("contingency", s.contingency), ("vat", s.vat)) if s.rates.get(k)]
    if added:
        out.append(t("mep.bq.with", what=", ".join(added)))
    if "vat" not in s.rates:
        out.append(t("mep.bq.no_vat"))
    if s.yearly:
        out.append(t("mep.bq.yearly_sum", v=money(doc, s.yearly)))
    return out


def foot(doc):
    """What the table says under itself: how many articles, how many of them have no price, what they come to."""
    s, lines = sums(doc), read(doc).lines
    if not lines:
        return ""
    parts = [t("mep.bq.foot", n=len(lines))]
    if s.missing or s.yearly_missing:
        parts.append(t("mep.bq.foot_missing_too" if s.yearly_missing else "mep.bq.foot_missing", n=len(s.missing), k=len(s.yearly_missing)))
    if not s.priced and not s.yearly:
        parts.append(t("mep.bq.foot_hint"))
    if s.priced:
        parts.append(t("mep.bq.foot_sum", total=money(doc, s.net)))
        if s.total != s.net:
            parts.append(t("mep.bq.foot_total", total=money(doc, s.total)))
    if s.yearly:
        parts.append(t("mep.bq.foot_yearly", total=money(doc, s.yearly)))
    return "   ".join(parts)


def note_words(doc):
    return [t("mep.bq.note." + code, n=n) for code, n in read(doc).notes]


# ---------------------------------------------------------------- the prices of a file

class NoPrices(Exception):
    """The file has no table of articles and prices."""


def prices_of_file(path):
    """bq.read_prices of a workbook, a CSV or a JSON of the program's. NoPrices: it has no such table; OSError: it does not open."""
    found = bq.read_prices(table_of_file(path))
    if found is None:
        raise NoPrices(path)
    return found


def table_of_file(path):
    """The table of a file, as a list of rows: a workbook's first with prices."""
    ending = os.path.splitext(path)[1].lower()
    try:
        if ending in (".xlsx", ".xlsm"):
            import openpyxl
            book = openpyxl.load_workbook(path, read_only=True, data_only=True)
            try:
                tables = [[list(row) for row in sheet.iter_rows(values_only=True)] for sheet in book.worksheets]
            finally:
                book.close()
            return next((x for x in tables if bq.read_prices(x) is not None), tables[0] if tables else [])
        if ending == ".json":
            with open(path, encoding="utf-8-sig") as f:
                found = json.load(f)
            heads = [c.get("chave") or c.get("nome") or "" if isinstance(c, dict) else str(c) for c in found.get("colunas") or ()]
            return [heads, *(list(row.values()) if isinstance(row, dict) else list(row) for row in found.get("linhas") or ())]
        for encoding in ("utf-8-sig", "cp1252"):
            try:
                with open(path, encoding=encoding, newline="") as f:
                    text = f.read()
                break
            except UnicodeDecodeError:
                continue
        first = text.splitlines()[0] if text else ""
        return list(csv.reader(text.splitlines(), delimiter=";" if first.count(";") >= first.count(",") else ","))
    except (OSError, ImportError):
        raise
    except Exception as exc:                            # noqa: BLE001 (not a file of these: whatever its reader says)
        raise NoPrices(str(exc)) from exc
