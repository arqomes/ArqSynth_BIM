"""(0.733) AutoMEP's telecommunications on a project (docs/ARQSYNTH_AUTOMEP.md §7-J): the building read as the electrical points
read it (model/mep_electric.read), the plan of core/mep/telecom.py made with the program's points (ifc/electrical.TELECOM) and its
star (ifc/telecom.py), and what the architect did kept (model/mep_made.py).

The data outlets the electricity had put are used as they are: they go to the cabinet with the others. Nothing here says how far a
Wi-Fi signal goes, nor that a network works: only where its points are, what they go to and how long their cables are."""

import json
import math
import re
from dataclasses import dataclass, field

import numpy as np

from ..core.mep import electrical as el
from ..core.mep import telecom as tc
from ..i18n import lang, t
from ..ifc import catalog
from ..ifc.conduits import CONDUIT_Z
from ..ifc.electrical import DATA, POINTS
from . import mep_electric as me
from . import mep_made as mm
from .electrical_proposal import angle_of
from .mep_water import LOCK, _axis

STAMP = "AutoMEPTelecom"
CABINET = "telecom_cabinet"
CLASSES = ("IfcOutlet", "IfcCommunicationsAppliance")
CARRIERS = ("IfcCableCarrierSegment", "IfcCableCarrierFitting")
DUCT = "tubo_vd20"
LEVEL = CONDUIT_Z - 0.15            # m over the storey: the ducts run lower than the circuits' conduits, never along them
UNDER = CONDUIT_Z - 0.25            # m: …and those from the building's cabinet to the dwellings' lower than these
SPREAD = 0.17                       # m: how far from the cabinet's middle its first and last ducts leave it
STEP, STEPS = 0.025, 4              # m: …how much higher each runs than the one outside it, and how many times at the most
DEFAULTS = {"density": "usual", "tv": True, "wifi": True, "intercom": True, "ducts": False}


@dataclass
class Plan:
    layout: tc.Plan
    read: me.Read
    there: mm.There
    options: dict
    items: list = field(default_factory=list)
    same: dict = field(default_factory=dict)        # {place in items: the element there already}
    ducts: list = field(default_factory=list)       # the program's ducts that may be made again
    idle: bool = False
    nothing: bool = False


@dataclass
class Made:
    points: list = field(default_factory=list)      # every one of the plan's, new or not
    fresh: list = field(default_factory=list)
    removed: list = field(default_factory=list)
    ducts: list = field(default_factory=list)


# ---------------------------------------------------------------- its elements

def kind_of(ifc, e):
    kind = me.kind_of(ifc, e)
    return kind if kind in DATA else None


def place(doc, o, e):
    """(x, y, z, degrees) of a point: the middle of its back at its height."""
    if doc.ifc.kind_of(o.id) == "electrical":
        p = doc.ifc.point_params(o.id)
        return float(p["back"][0]), float(p["back"][1]), float(p["back"][2]) + p["height"], p["angle"]
    x, y, z, _way = me._where(doc, o, e)
    return x, y, z, 0.0


def points(doc):
    """[(object, element, kind)] of every telecommunications point, whoever made it."""
    return mm.elements(doc, SYSTEM)


# ---------------------------------------------------------------- the ducts

def _spot(doc, guid):
    o = doc.get(guid)
    return [round(v, 3) + 0.0 for v in place(doc, o, doc.ifc.by_guid(guid))] if o is not None else None


def ducts(doc):
    """([the program's as it made them], {point: …with one that stays: locked or changed by hand}, [those])."""
    ifc, free, held, stay = doc.ifc, [], set(), []
    for o in doc.objects.values():
        if not getattr(o, "is_bim", False) or o.ifc_class not in CARRIERS:
            continue
        stamp = mm.stamp_of(ifc, o.id, SYSTEM)
        if stamp is None:
            continue
        moved = "ax" in stamp and me._gone(ifc, o.id, stamp["ax"], me._rise(ifc, o.id, stamp))
        if moved or ifc._params(ifc.by_guid(o.id)).get(LOCK):
            stay.append(o.id)
            held.add(stamp.get("to"))
        else:
            free.append((o.id, stamp))
    out = [g for g, stamp in free if stamp.get("to") not in held]
    return out, held, stay + [g for g, stamp in free if stamp.get("to") in held]


def _ducts_fine(doc, free, held, links):
    """Whether each link has its duct, from where its cabinet is to where its point is."""
    drawn = {}
    for g in free:
        stamp = mm.stamp_of(doc.ifc, g, SYSTEM)
        drawn[stamp.get("to")] = (stamp.get("home"), stamp.get("at"))
    wanted = {g: (_spot(doc, home), _spot(doc, g)) for g, home in links.items() if g not in held}
    return {g: tuple(v) for g, v in drawn.items()} == wanted


# ---------------------------------------------------------------- the plan

def plan(doc, density="usual", tv=True, wifi=True, intercom=True, ducts=False):
    """What generating the telecommunications would do now."""
    options = {"density": density, "tv": bool(tv), "wifi": bool(wifi), "intercom": bool(intercom), "ducts": bool(ducts)}
    read, there = me.read(doc, None), mm.there(doc, SYSTEM)
    for room in read.rooms:                                 # (what is the program's to make again is not in the way)
        room.there = [p for p in room.there if p.id not in there.free]
    index = {g: k for k, (g, _n, _z) in enumerate(read.storeys)}
    dropped = [(k, index[s], (x, y)) for k, s, x, y in there.dropped if s in index]
    layout = tc.layout(read.rooms, density, options["tv"], options["wifi"], options["intercom"], True, dropped, me.COMMON)
    out = Plan(layout, read, there, options)
    out.items = [_item(doc, read, layout, p) for p in layout.points]
    out.same = mm.match(there, out.items)
    out.ducts, held, _stay = globals()["ducts"](doc)
    out.nothing = not out.items and not there.free and not layout.links
    if len(out.same) == len(out.items) and len(there.free) == len(out.same) and there.options == options:
        links = links_of(layout, [out.same[k] for k in range(len(out.items))])
        out.idle = all(doc.ifc.telecom_of(g) == home for g, home in links.items()) and (
            _ducts_fine(doc, out.ducts, held, links) if options["ducts"] else not out.ducts)
    return out


def _item(doc, read, layout, p):
    storey, _name, level = read.storeys[p.storey]
    turn = angle_of(np.asarray(p.inward, float))
    at, height = np.asarray(p.at, float), p.height
    if p.kind == "wifi_point":                              # (its box's middle where it goes, just under the ceiling)
        way = np.array((-math.sin(math.radians(turn)), math.cos(math.radians(turn))))
        height = me.light_z(doc, tuple(at), storey, level) - level - POINTS[p.kind][2][2] / 2.0
        at = at - way * POINTS[p.kind][2][1] / 2.0
    name = ""
    if p.kind == CABINET and len(layout.homes) > 1:
        name = "{} ({})".format(t("elem.point." + p.kind), read.units.get(p.unit) or t("mep.el.common"))
    return mm.Item(p.kind, storey, (float(at[0]), float(at[1]), level + float(height)), turn, {}, name)


def links_of(layout, guids):
    """{point: its cabinet} of a layout whose points are these elements; the cabinets to the building's."""
    def real(x):
        return guids[x] if isinstance(x, int) else x
    out = {real(x): real(layout.homes[unit]) for x, unit in layout.links}
    if layout.main is not None:
        top = real(layout.homes[layout.main])
        out.update({real(x): top for unit, x in layout.homes.items() if unit != layout.main})
    return out


# ---------------------------------------------------------------- making

def apply(doc, found, label):
    """A plan made in the project in one undo step; none when it is there already. Returns Made."""
    out = Made()
    if found.idle or found.nothing:
        out.points = [found.same[k] for k in sorted(found.same)]
        return out
    read, layout, language = found.read, found.layout, lang()
    levels = {g: z for g, _n, z in read.storeys}
    numbers = {}
    held = ducts(doc)[1]

    def build(ifc, item, k):
        if item.kind not in numbers:                        # (each kind by its own numbers)
            numbers[item.kind] = max((int(m.group(1)) for e in ifc.file.by_type(POINTS[item.kind][0]) if kind_of(ifc, e) == item.kind
                                      for m in [re.search(r"(\d+)$", e.Name or "")] if m), default=0)
        numbers[item.kind] += not item.name
        x, y, z = item.at
        return ifc.add_point(np.array((x, y, levels[item.storey])), item.angle, item.kind,
                             item.name or "{} {}".format(t("elem.point." + item.kind), numbers[item.kind]), storey=item.storey, height=z - levels[item.storey])

    def after(ifc, guids):
        links = links_of(layout, guids)
        ifc.set_telecom(links, language)
        if found.options["ducts"]:
            out.ducts = _draw(ifc, {g: home for g, home in links.items() if g not in held}, language)
    touched = [x for x, _unit in layout.links if not isinstance(x, int)] + [x for x in layout.homes.values() if not isinstance(x, int)]
    out.points, out.fresh, out.removed = mm.make(doc, SYSTEM, found.there, found.items, found.options, label, build, after,
                                                 found.ducts, touched)
    return out


def _draw(ifc, links, language):
    """Every link's duct. A cabinet's leave it side by side at its top, in the order they fan out, each a little higher than the one
    outside it: none goes through another there. The one that comes to it from the building's cabinet is at the end it comes by."""
    made, spec, levels = [], catalog.BY_KEY[DUCT], {g: float(z) for g, _n, z in ifc.storeys()}

    def spot(g):
        p = ifc.point_params(g)
        return [round(float(v), 3) + 0.0 for v in (p["back"][0], p["back"][1], p["back"][2] + p["height"], p["angle"])]

    def turn(home, g):                                      # (from the way out of its wall, those to the left of it first)
        frame = ifc._placement_si(ifc.by_guid(home))
        d = ifc._wire_point(g)[1] - frame[:3, 3]
        return math.atan2(float(np.dot(d, frame[:3, 0])), float(np.dot(d, frame[:3, 1])))
    top = {links[home] for home in links.values() if home in links}
    for home in dict.fromkeys(links.values()):
        comes = 0 if home not in links else 1 if turn(home, links[home]) >= 0 else -1       # (the end its own link comes by)
        mine = sorted((g for g, h in links.items() if h == home), key=lambda g: (round(turn(home, g), 4), g))
        slots, base = len(mine) + abs(comes), UNDER if home in top else LEVEL
        for k, g in enumerate(mine):
            slot = k + (comes < 0)
            across = SPREAD * (2.0 * slot / (slots - 1) - 1.0) if slots > 1 else 0.0
            rank = k if turn(home, g) < 0 else len(mine) - 1 - k
            level = levels.get(ifc.storey_of(g), 0.0)
            z = max(level, levels.get(ifc.storey_of(home), 0.0)) + base + STEP * min(rank, STEPS - (home in top))
            shift = 0.0 if ifc.point_params(g)["kind"] != CABINET else SPREAD if turn(g, home) >= 0 else -SPREAD
            for piece in ifc.route_link(home, g, spec, z, across, shift, "Tubo VD" if language == "pt" else "Conduit", language):
                stamp = {"to": g, "home": spot(home), "at": spot(g), "z": round(level, 4)}
                if ifc.by_guid(piece).is_a("IfcCableCarrierSegment"):
                    stamp["ax"] = _axis(ifc, piece)
                ifc._set_params(ifc.by_guid(piece), {STAMP: json.dumps(stamp, sort_keys=True)})
                made.append(piece)
    return made


# ---------------------------------------------------------------- as it is

@dataclass
class Cabinet:
    guid: str
    name: str
    unit: str = ""
    room: object = None
    points: list = field(default_factory=list)          # [(id, its kind, the length (m) its cable is expected to have)]
    homes: list = field(default_factory=list)           # the cabinets that go to it
    to: str = None                                      # the building's, it goes to


@dataclass
class Report:
    read: me.Read
    cabinets: list = field(default_factory=list)
    loose: list = field(default_factory=list)           # points in no cabinet
    far: list = field(default_factory=list)             # [(id, m)] longer than tc.LINK_MOST
    faults: list = field(default_factory=list)          # [(code, id)]
    unfed: list = field(default_factory=list)           # cabinets with no power outlet by them
    bare: list = field(default_factory=list)            # rooms to stay in with no data outlet
    count: dict = field(default_factory=dict)           # {kind: how many}


def report(doc, read=None):
    """The telecommunications as they are now, whoever made them (read: mep_electric.read's, with everything that is there).
    Changes nothing."""
    ifc, read = doc.ifc, read if read is not None else me.read(doc, None)
    out, axis = Report(read), el.axis_of(read.rooms)
    levels = {g: float(z) for g, _n, z in read.storeys}
    home_of = {p.id: room for room in read.rooms for p in room.there}
    where, boxes = {}, {}
    for o, e, kind in points(doc):
        out.count[kind] = out.count.get(kind, 0) + 1
        where[o.id] = place(doc, o, e)[:3]
        if kind == CABINET:
            room = home_of.get(o.id)
            boxes[o.id] = Cabinet(o.id, o.name or "", read.units.get(room.unit, "") if room is not None else "", room)
    for o, _e, kind in points(doc):
        home = ifc.telecom_of(o.id)
        if home not in boxes or home == o.id:
            if kind != CABINET:
                out.loose.append(o.id)
            continue
        z = max(levels.get(o.storey, 0.0), levels.get(doc.get(home).storey, 0.0)) + LEVEL
        length = tc.link_length(where[o.id], where[home], z, axis)
        if kind == CABINET:
            boxes[o.id].to = home
            boxes[home].homes.append((o.id, length))
            continue
        boxes[home].points.append((o.id, kind, length))
        if length > tc.LINK_MOST:
            out.far.append((o.id, length))
    out.cabinets = sorted(boxes.values(), key=lambda b: (b.room.storey if b.room is not None else 0, b.name, b.guid))
    for room in read.rooms:
        if el.left_alone(room):
            continue
        out.faults += [(code, g) for code, g, _over in el.faults(room, [k for k in DATA if k != "wifi_point"])
                       if not (code == "off" and g in {p.id for p in room.there if p.kind == "door_station"})]
        out.faults += [("power", g) for g, _q in tc.near_power(room)]
        out.unfed += tc.unfed(room)
        if room.use in tc.STAY and not any(p.kind == "data_outlet" for p in room.there):
            out.bare.append(room)
    return out


# ---------------------------------------------------------------- one of the systems (model/mep_made.py)

def _more(doc, everything):
    free, _held, stay = ducts(doc)
    return free + (stay if everything else [])


def _tidy(ifc):
    """The points that stay with the cabinets that are still there."""
    links = {}
    for cls in CLASSES:
        for e in ifc.file.by_type(cls):
            if kind_of(ifc, e) is None:
                continue
            home = ifc.telecom_of(e.GlobalId)
            if home is not None:
                links[e.GlobalId] = home
            elif ifc._params(e).get("Armario"):
                ifc._set_params(e, {"Armario": ""})
    ifc.set_telecom(links, lang())


SYSTEM = mm.register(mm.System("telecom", STAMP, CLASSES, kind_of, place,
                               lambda doc, options: plan(doc, **dict(DEFAULTS, **options)), apply, _more, _tidy))
