"""(0.753) The networks' technical elevations, cuts and details (docs/ARQSYNTH_AUTOMEP.md §7-X; the request's §50): of each room with fixtures, its
plan and each wall they stand against, the pipes seen as if nothing covered them, how high each connection is; the upright cuts in front of the
risers, with the heights they go through floors and roofs at; and how one of each kind of fixture, and a chamber, is joined.

All the networks of water together, drawn from model/mep_drawings.read over the building as it is cut and seen there (model/drawings), in grey.
As the other drawings of the networks nothing of them is kept, and nothing is worked out here: the diameters and slopes are the calculation's,
the heights are the model's. What the model does not say (no slab where a riser goes up, no room round a fixture) is told, not guessed."""

import copy
import math
from collections import Counter
from dataclasses import dataclass, field

import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.geometry import box as shape_box
from shapely.ops import unary_union

from ..core import drawing2d
from ..core.mep import drawn as dw
from ..core.mep import side as sd
from ..i18n import t
from ..ifc.sanitary import FIXTURES
from . import dimensions as dims_model
from . import drawings, seen_joins
from . import mep_drawings as md
from .kept import Kept

SCALES = {md.WALL: (25, 50), md.CUT: (50, 100, 200), md.DETAIL: (10, 20, 25)}       # the first of them that goes on a sheet
ROUND = 0.20                                # m of what is round a wall, a room, a fixture that is drawn with it
UNDER, OVER = 0.30, 0.25                    # m under a room's floor, over its ceiling, at the least
LOWEST = 0.95                               # m under a floor: lower, a pipe there is not of this room's
FRONT = 0.35                                # m in front of a wall: its pipes, when no fixture says more
CLOSE = 0.05                                # m
AGAINST = 0.25                              # m from a wall to the back of a fixture that stands against it
STANDS = 0.05                               # m past the end of a wall
MARGIN, MARGIN_LEAST = 0.90, 2.60           # m beside the outer risers of a cut; how wide it is at the least
BEHIND = 1.00                               # m behind a cut: what is seen of the building
AROUND = 0.60                               # m before and behind the risers: the pipes drawn with them
FOOT, HEAD = 0.45, 0.45                     # m under and over the risers of a cut
LOOSE = ("IfcFurniture", "IfcFurnishingElement", "IfcElectricAppliance", "IfcSanitaryTerminal", "IfcBurner", "IfcTank", "IfcPump", "IfcSystemFurnitureElement")
SEEN = ("IfcWall", "IfcWallStandardCase", "IfcSlab", "IfcRoof", "IfcCovering", "IfcFooting", "IfcBeam", "IfcColumn", "IfcDoor", "IfcWindow", "IfcStair",
        "IfcStairFlight", "IfcRamp", "IfcRampFlight", "IfcPlate", "IfcMember", "IfcCurtainWall", "IfcRailing", "IfcBuildingElementProxy")
SOLID = {"IfcFooting": "footing", "IfcRoof": "roof", "IfcSlab": "floor", "IfcBeam": "beam", "IfcCovering": "finish"}      # what a riser goes through
LEVEL = 0.40                                # m from a floor's top to the storey it is told by
ORDER = ("wc", "basin", "hand_basin", "bidet", "shower", "bath", "kitchen_sink", "dishwasher", "washing_machine", "gas_hob", "water_heater",
         "gas_water_heater", "heat_pump_water_heater")                          # the details, in this order
CHAMBERS = {"chamber": md.DRAINS, "rain_chamber": md.RAIN}
CONNECTS = 1.40                             # m of pipe from a fixture: its own
REACH = 0.45                                # m beside a fixture: how far its pipes are followed on its detail
_KEPT, _STRIPS = Kept(), Kept()


# ---------------------------------------------------------------- what there is

@dataclass
class Stand:
    """An appliance on the pipes as it stands: its frame in plan, its size in it."""
    id: str
    kind: str
    name: str
    storey: str
    back: tuple                             # (x, y, z): the middle of its back at its floor
    way: tuple                              # along its width, one long
    out: tuple                              # out into the room
    low: tuple                              # its body in its frame: the least of (along, out, z)
    high: tuple
    room: str = None
    letter: str = None                      # the wall it stands against

    def place(self, along, out, z=0.0):
        return (self.back[0] + self.way[0] * along + self.out[0] * out, self.back[1] + self.way[1] * along + self.out[1] * out, self.back[2] + z)


@dataclass
class Found:
    """What there is to draw, read once."""
    stands: dict = field(default_factory=dict)          # {id: Stand}
    rooms: dict = field(default_factory=dict)           # {room: its space_info}, of those with something against a wall, in their order
    walls: dict = field(default_factory=dict)           # {room: {letter: (finish_elevations.Side, [Stand])}}
    loose: list = field(default_factory=list)           # [Stand] in no room, or against no wall of theirs: on no elevation
    cuts: list = field(default_factory=list)            # [side.Cut], their risers' keys the reads.columns' places
    kinds: dict = field(default_factory=dict)           # {kind: [Stand]} the details'


def scale_of(kind):
    """The scale (N of 1:N) a drawing of the networks is first tried at."""
    return SCALES[kind][0] if kind in SCALES else md.SCALE


def found(doc):
    kept = _KEPT.get(doc)
    return kept if kept is not Kept.MISS else _KEPT.put(doc, _found(doc))


def _stand(doc, one):
    """The Stand of a mep_drawings.Thing; None for what this program did not make (nobody says which its back is)."""
    ifc, o = doc.ifc, doc.get(one.id)
    try:
        kind = ifc.kind_of(one.id)
        p = ifc.fixture_params(one.id) if kind == "fixture" else ifc.appliance_params(one.id) if kind == "appliance" else None
    except Exception:                                       # noqa: BLE001 (half a fixture: as if it were another program's)
        return None
    if p is None or o is None or not len(o.mesh.verts):
        return None
    turn = math.radians(p["angle"])
    way, back = (math.cos(turn), math.sin(turn)), np.asarray(p["back"], float)
    out = (-way[1], way[0])
    v = np.asarray(o.mesh.verts, float) - back
    own = np.column_stack((v[:, 0] * way[0] + v[:, 1] * way[1], v[:, 0] * out[0] + v[:, 1] * out[1], v[:, 2]))
    return Stand(one.id, one.kind or p["kind"], one.name, o.storey, tuple(map(float, back)), way, out, tuple(map(float, own.min(axis=0))),
                 tuple(map(float, own.max(axis=0))))


def _found(doc):
    from . import finish_elevations as fe
    reads, out = md.read(doc), Found()
    for g in sorted(reads.things):
        one = _stand(doc, reads.things[g])
        if one is not None and one.kind not in (md.GARDEN_TAP, md.RAIN_TANK, md.TANK) and reads.things[g].storey != md.ROOF:
            out.stands[g] = one
    if out.stands:
        try:
            infos = [(i, Polygon(i["outline"], i["holes"]).buffer(0)) for i in doc.ifc.spaces()]
        except RuntimeError:                                # (the IFC still being read)
            infos = []
        home = {}
        for one in out.stands.values():
            middle = one.place((one.low[0] + one.high[0]) / 2.0, max((one.low[1] + one.high[1]) / 2.0, CLOSE))
            info = next((i for i, shape in infos if i["storey"] == one.storey and shape.contains(Point(middle[:2]))), None)
            if info is not None:
                one.room = info["guid"]
                home.setdefault(info["guid"], (info, []))[1].append(one)
        levels = {g: z for g, _n, z in reads.storeys}
        for guid, (info, mine) in sorted(home.items(), key=lambda x: (levels.get(x[1][0]["storey"], 0.0), _number(x[1][0]), x[1][0]["name"], x[0])):
            walls = {}
            sides = fe.sides(doc, guid, info)
            for one in sorted(mine, key=lambda s: s.id):
                side = _against(one, sides)
                if side is not None:
                    one.letter = side.letter
                    walls.setdefault(side.letter, (side, []))[1].append(one)
            if walls:
                out.rooms[guid], out.walls[guid] = info, {s.letter: walls[s.letter] for s in sides if s.letter in walls}
    out.loose = [one for one in out.stands.values() if one.letter is None]
    out.cuts = sd.cuts([sd.Riser(k, c.at, c.mm / 2000.0, c.z0, c.open_z if c.open_z is not None else c.z1) for k, c in _risers(reads)], strips(doc))
    for one in out.stands.values():
        if one.kind in ORDER:
            out.kinds.setdefault(one.kind, []).append(one)
    return out


def _number(info):
    try:
        return int(info["number"])
    except (TypeError, ValueError):
        return 10 ** 6


def _against(one, sides):
    """The side of a room something stands against with its back, or None."""
    best = None
    for side in sides:
        d = (side.b - side.a) / max(side.length, 1e-9)
        v = np.asarray(one.back[:2]) - side.a
        along, off = float(v @ d), float(v @ side.inward)
        if float(np.dot(one.out, side.inward)) > 0.95 and abs(off) <= AGAINST and -STANDS <= along <= side.length + STANDS and (best is None or abs(off) < best[0]):
            best = abs(off), side
    return best[1] if best is not None else None


def _risers(reads):
    """[(its place in reads.columns, Column)] of the risers told by a name, network by network."""
    rank = {which: k for k, which in enumerate((md.DRAINS, md.COLD, md.HOT, md.VENTS, md.GAS, md.RAIN, md.REUSE))}
    return sorted(((k, c) for k, c in enumerate(reads.columns) if c.name),
                  key=lambda x: (rank[md.VENTS if x[1].vent else x[1].set], x[1].z0 > min(z for _g, _n, z in reads.storeys) + 1.0, len(x[1].name), x[1].name, x[0]))


def strips(doc):
    """[side.Strip] of the project's straight walls."""
    kept = _STRIPS.get(doc)
    if kept is not Kept.MISS:
        return kept
    out = []
    for o in doc.objects.values():
        if o.is_bim and o.ifc_class in ("IfcWall", "IfcWallStandardCase") and len(o.mesh.verts):
            v = np.asarray(o.mesh.verts, float)
            one = sd.strip(v[:, :2], float(v[:, 2].min()), float(v[:, 2].max()))
            if one is not None:
                out.append(one)
    return _STRIPS.put(doc, out)


def without(doc):
    """[name] of the fixtures that are on no wall's elevation: no room round them, against no wall of it, or made by another program."""
    reads, stands = md.read(doc), found(doc).stands
    return sorted(thing_words(x.kind) if x.kind in ORDER else x.name for g, x in reads.things.items()
                  if x.storey != md.ROOF and x.sigla and (g not in stands or stands[g].letter is None))


def refs(doc):
    """[(kind, ref)] of what there is to draw: room by room its plan and its walls, the cuts, the details."""
    if not md.read(doc).nets:
        return []
    f = found(doc)
    out = [(md.WALL, "{}|{}".format(room, letter)) for room, walls in f.walls.items() for letter in ["", *walls]]
    out += [(md.CUT, str(k + 1)) for k in range(len(f.cuts))]
    out += [(md.DETAIL, kind) for kind in ORDER if kind in f.kinds]
    return out + [(md.DETAIL, key) for key, which in CHAMBERS.items() if md.read(doc).boxes(which)]


def sets_of(doc, kind, ref):
    """The networks (mep_drawings.SETS) one of these drawings has something of."""
    reads, f = md.read(doc), found(doc)
    if kind == md.WALL:
        room, _bar, letter = ref.partition("|")
        those = [one for k, (_side, stands) in f.walls.get(room, {}).items() if letter in ("", k) for one in stands]
    elif kind == md.CUT:
        return {md.VENTS if reads.columns[r.key].vent else reads.columns[r.key].set for r in f.cuts[int(ref) - 1].risers} if _cut_of(f, ref) else set()
    elif ref in CHAMBERS:
        return {CHAMBERS[ref]}
    else:
        those = f.kinds.get(ref, [])
    return {reads.nets[k].set for one in those for k, _m in reads.things[one.id].ports}


def _cut_of(f, ref):
    return f.cuts[int(ref) - 1] if str(ref).isdigit() and 0 < int(ref) <= len(f.cuts) else None


def room_name(doc, info):
    """«WC», and its storey when there is another of that name."""
    name = info["name"] or info["number"] or "?"
    levels = {g: n for g, n, _z in doc.storeys()}
    twins = [i for i in found(doc).rooms.values() if (i["name"] or i["number"] or "?") == name]
    if len(twins) < 2:
        return name
    if len({i["storey"] for i in twins}) == len(twins):
        return "{} ({})".format(name, levels.get(info["storey"], ""))
    return "{} {} ({})".format(name, info["number"], levels.get(info["storey"], "")) if info["number"] else "{} ({})".format(name, levels.get(info["storey"], ""))


def name_of(doc, kind, ref):
    if kind == md.WALL:
        room, _bar, letter = ref.partition("|")
        info = found(doc).rooms.get(room)
        name = room_name(doc, info) if info is not None else "?"
        return t("mep.ct.name.wall", room=name, letter=letter) if letter else t("mep.ct.name.room", room=name)
    if kind == md.CUT:
        return t("mep.ct.name.cut", n=ref)
    return t("mep.ct.name.detail", what=t("mep.ct.of." + ref) if ref in CHAMBERS else thing_words(ref))


def thing_words(kind):
    return t("fixture." + kind) if kind in FIXTURES else md._thing_words(kind)


def of_view(doc, kind, ref, title):
    """The drawing of one of these, or None when there is nothing of it (any more)."""
    if (kind, ref) not in refs(doc):
        return None
    if kind == md.WALL:
        room, _bar, letter = ref.partition("|")
        return _elevation(doc, room, letter, title) if letter else _room_plan(doc, room, title)
    return _cut(doc, ref, title) if kind == md.CUT else _chamber(doc, ref, title) if ref in CHAMBERS else _detail(doc, ref, title)


# ---------------------------------------------------------------- the building behind

def _near(o, frame, box, more=0.05):
    """Whether something's box is in what is looked at."""
    bounds = o.mesh.bounds()
    if bounds is None:
        return False
    (ax, ay, az), (bx, by, bz) = bounds
    if bz < box.z0 - more or az > box.z1 + more:
        return False
    corners = [(x, y, 0.0) for x in (ax, bx) for y in (ay, by)]
    us, fars = [frame.flat(c)[0] for c in corners], [frame.far(c) for c in corners]
    return max(us) > box.x0 - more and min(us) < box.x1 + more and max(fars) > box.near - more and min(fars) < box.far + more


def _axes3(frame):
    r = frame.right
    return np.array((*frame.at, 0.0)), np.array((*frame.look, 0.0)), np.array((*r, 0.0)), np.array((0.0, 0.0, 1.0))


def _ground(doc, view, frame, box, own=(), but=()):
    """The building cut at the near side of a Box and seen up to its far one, in it: what the networks are drawn over. own: ids drawn too
    whatever they are; but: …and never."""
    settings = doc.view_settings(view)
    origin, n, u, v = _axes3(frame)
    offset, there = float(n @ origin) + box.near, []
    for o in doc.objects.values():
        if not o.is_bim or o.id in but or o.id not in own and (o.ifc_class not in SEEN + LOOSE or not drawings._shown(doc, o, settings)):
            continue
        if not _near(o, frame, box):
            continue
        if o.ifc_class in LOOSE and o.id not in own:        # (a bath across the cut: not drawn cut in two)
            b = o.mesh.bounds()
            fars = [frame.far((x, y)) for x in (b[0][0], b[1][0]) for y in (b[0][1], b[1][1])]
            if min(fars) < box.near:
                continue
        there.append(o)
    out = drawings._draw(doc, there, n, offset, origin, u, v, "", detail=settings.detail)
    out.symbols = drawings.opening_signs(doc, there, n, offset, origin, u, v, out._occluders)
    drawings.crop(out, box.rect)
    out.faces, out.surface_lines, out.faded = [], [], True
    return out


def _bodies(doc, reads, frame, box, sets=None, pieces=False, only=None):
    """[((K, 2, 2), style)]: the outlines of the pipes and fittings there, each network's hidden only by itself. pieces: the valves too; only:
    the ids of those that are drawn."""
    ids = {}
    for g, node in reads.nodes.items():
        if node.kind == "equipment" or node.medium != "pipe":
            continue
        p = reads.pipes.get(g)
        ids[g] = md.style_of(p) if p is not None else None
    for net in reads.nets:
        for g in net.members:
            if ids.get(g, "") is None:
                ids[g] = net.set
    if pieces:
        ids.update((v.id, v.set) for v in reads.valves if only is None or v.pipe in only)
    if only is not None:
        ids = {g: name for g, name in ids.items() if g in only or g not in reads.nodes}
    out, origin, n, u, v = [], *_axes3(frame)
    offset = float(n @ origin) + box.near - 50.0
    for style in md.PIPED:
        if sets is not None and style not in sets:
            continue
        edges, tris = [], []
        for g, name in ids.items():
            o = doc.get(g) if name == style else None
            if o is None or not len(o.mesh.verts) or not _near(o, frame, box, 0.0):
                continue
            mesh = o.mesh
            edges.append(seen_joins.edges(mesh, None))
            contour = mesh.contour_edges(n)
            if len(contour):
                edges.append(np.stack((mesh.verts[contour[:, 0]], mesh.verts[contour[:, 1]]), axis=1))
            tris.append(mesh.verts[mesh.tris[mesh.normals @ n < -1e-9]])
        edges = [e for e in edges if len(e)]
        if edges:
            lines = drawing2d.hidden_lines_removed(np.concatenate(tris), np.concatenate(edges), n, offset, origin, u, v)
            lines = drawing2d.clip_segments_to_rect(lines, box.rect)
            if len(lines):
                out.append((lines, style))
    return out


def _picture(doc, title):
    pic = dw.Picture(title, md.styles(doc), left_note=t("mep.dr.note.left"))
    pic.styles["thing"] = dw.Style(md.ink(doc, "#333333"), "", "LOUCAS")
    return pic


def _pipes(doc, reads, frame, box, pic, sets=None, only=None):
    """The pipes in a Box, along their axes, on a Picture: ({Pipe's id: (a, b) as seen}, the styles used)."""
    seen, used = {}, set()
    for g, p in sorted(reads.pipes.items(), key=lambda x: (x[1].mm, x[0])):
        style = md.style_of(p)
        if sets is not None and style not in sets or only is not None and g not in only:
            continue
        part = sd.inside(frame, box, p.a, p.b)
        if part is None:
            continue
        used.add(style)
        if math.dist(*part) > md.FLAT:
            seen[g] = part
            pic.lines.append(dw.Line(list(part), style, 0.18, md._flows(p) and not p.upright))
    return seen, used


def _finish(doc, ground, pic, title, kind):
    """A drawing over its ground, on paper at the first scale of its kind."""
    ground.title, ground.net = title, pic
    ground.dim_style = dims_model.clean_style(getattr(doc, "dim_style", None))
    return md.framed(ground, SCALES[kind][0], title)


def _legend(doc, reads, pic, used):
    """The legend of the networks drawn together: each line once, the appliances' letters last."""
    said, last = set(), []
    for which in md.PIPED:
        for row in md._piped_legend(doc, reads, which, {x for x in used.get(which, ()) if not x.startswith("sigla_")}, plan=False):
            if row.text not in said:
                said.add(row.text)
                pic.legend.append(row)
    for sigla in sorted({x[6:] for names in used.values() for x in names if x.startswith("sigla_")}):
        last.append(dw.Legend(("word", sigla, "thing"), t("mep.dr.sigla." + sigla)))
    for row in pic.legend:                                  # (a line's letters: those its connections are told by)
        which = row.sample[1] if row.sample and row.sample[0] == "line" else None
        if which in md.LETTERS and not row.text.endswith(")"):
            row.text = "{} ({})".format(row.text, md.letters(doc)[which])
    pic.legend += last


# ---------------------------------------------------------------- a wall with its fixtures

def _span(doc, reads, frame, info, x0, x1, near, far):
    """(z0, z1) of a room's elevation: what is under its floor counted, when a pipe of it runs there."""
    level = float(info["level"])
    deep = sd.Box(x0, level - LOWEST, x1, level, near, far)
    lows = [min(q[1] for q in part) - p.mm / 2000.0 for p in reads.pipes.values() if p.storey == info["storey"] and not (p.column and p.column.name)
            for part in [sd.inside(frame, deep, p.a, p.b)] if part is not None]
    over = min((z for _g, _n, z in reads.storeys if z > level + 1.5), default=math.inf)
    return max(min([level - UNDER] + [z - 0.08 for z in lows]), level - LOWEST), min(level + float(info["height"]) + OVER, over + 0.02)


def _thick(doc, frame, long, z):
    """m: how thick the wall behind a frame's plane is."""
    best = 0.0
    for s in strips(doc):
        if s.z0 > z or s.z1 < z or abs(s.way[0] * frame.look[0] + s.way[1] * frame.look[1]) > 0.05:
            continue
        u = sorted((frame.flat((*s.a, 0.0))[0], frame.flat((*s.b, 0.0))[0]))
        side = (frame.far(s.a) + frame.far(s.b)) / 2.0
        if abs(side - s.wide / 2.0) < 0.06 and min(u[1], long) - max(u[0], 0.0) > 0.2:
            best = max(best, s.wide)
    return best or 0.15


def _first_pipe(reads, member, start):
    """The first pipe one comes to from an appliance's port, through the fittings on it."""
    seen, todo = set(), [member]
    while todo:
        g = todo.pop(0)
        if g in seen:
            continue
        seen.add(g)
        if g in reads.pipes and not reads.pipes[g].elbow:
            return reads.pipes[g]
        node = reads.nodes.get(g)
        if node is not None and node.kind != "equipment":
            todo += [p.to[0] for p in node.ports if p.to and p.to[0] != start]
    return None


def _joints(doc, reads, one):
    """[(network, place, Pipe or None)] of an appliance's connections."""
    order = {which: k for k, which in enumerate(md.PIPED)}
    out = [(reads.nets[k].set, at, _first_pipe(reads, m, one.id)) for (k, m), at in reads.things[one.id].ports.items()]
    return sorted(out, key=lambda x: (order[x[0]], x[1]))


def joint_words(doc, which, z, pipe):
    """What is written at a connection: «AF Ø16» over «h 0,55»."""
    code = md.letters(doc)[which]
    return "{} {}".format(code, pipe.size) if pipe is not None and pipe.size else code, t("mep.ct.high", h=md._n(z, 2))


def _tag_joints(doc, reads, frame, stands, level, pic):
    for one in stands:
        for which, at, pipe in _joints(doc, reads, one):
            flat = frame.flat(at)
            pic.marks.append(dw.Mark("dot", flat, which))
            pic.labels.append(dw.Label(joint_words(doc, which, at[2] - level, pipe), which, flat, size=dw.WORD, tag=True, must=True, clear=0.012))


def _names(reads, frame, box, pic, used, sets=None):
    """The named risers in a Box, told by their name and diameter."""
    for c in reads.columns:
        style = md.VENTS if c.vent else c.set
        if not c.name or sets is not None and style not in sets:
            continue
        part = sd.inside(frame, box, (*c.at, c.z0), (*c.at, c.z1))
        if part is not None and math.dist(*part) > 0.30:
            at = part[0][0], part[0][1] + 0.72 * (part[1][1] - part[0][1])
            pic.labels.append(dw.Label((c.name, "Ø{:.0f}".format(c.mm)), style, at, size=dw.TAG, tag=True, must=True, clear=c.mm / 2000.0))
            used.setdefault(c.set, set()).add("riser_" + style)


def _along(reads, seen, pic, but=()):
    """The diameters and slopes along the pipes."""
    for g, part in sorted(seen.items(), key=lambda x: (-math.dist(*x[1]), x[0])):
        p = reads.pipes[g]
        words = md.pipe_words(p)
        if words and not p.elbow and g not in but and not (p.column is not None and p.column.name):
            pic.labels.append(dw.Label((words,), md.style_of(p), along=[part], off=0.8 + p.mm / 2000.0 / 0.025))


def _valves(reads, frame, box, seen, pic, used):
    """The valves on the pipes seen, by their signs."""
    on = {}
    for one in reads.valves:
        if one.pipe in seen and box.holds(frame.flat(one.at), frame.far(one.at), CLOSE):
            on.setdefault(one.pipe, []).append(one)
    for g, these in sorted(on.items()):
        a, b = seen[g]
        long = math.dist(a, b)
        way = ((b[0] - a[0]) / long, (b[1] - a[1]) / long)
        ons = [(frame.flat(v.at)[0] - a[0]) * way[0] + (frame.flat(v.at)[1] - a[1]) * way[1] for v in these]
        for k, one in enumerate(these):
            ahead = frame.flat(tuple(p + q for p, q in zip(one.at, one.way)))
            turn = math.degrees(math.atan2(ahead[1] - frame.flat(one.at)[1], ahead[0] - frame.flat(one.at)[0]))
            pic.marks.append(md.valve_mark(one.kind, one.set, lambda mm, k=k, a=a, way=way, ons=ons, long=long: tuple(
                a[j] + way[j] * md._on_line(ons, long, mm)[k] for j in (0, 1)), turn))
            used.setdefault(one.set, set()).add("valve_" + one.kind)


def _elevation(doc, room, letter, title):
    f, reads = found(doc), md.read(doc)
    info, (side, stands) = f.rooms[room], f.walls[room][letter]
    frame, long, level = sd.Frame(tuple(map(float, side.b)), tuple(map(float, side.look))), side.length, float(info["level"])
    ring = np.asarray(info["outline"], float)
    depth = float(np.max((ring - side.a) @ side.inward))
    front = min(max([FRONT] + [s.high[1] + abs(frame.far(s.back)) for s in stands]) + CLOSE, max(depth - 0.02, 0.10))
    thick = _thick(doc, frame, long, level + 1.0)
    z0, z1 = _span(doc, reads, frame, info, -ROUND, long + ROUND, -front, thick + 0.02)
    box = sd.Box(-ROUND, z0, long + ROUND, z1, -front, thick + 0.02)
    ground = _ground(doc, (md.WALL, room + "|" + letter), frame, box)
    pic = _picture(doc, title or name_of(doc, md.WALL, room + "|" + letter))
    pic.bodies = _bodies(doc, reads, frame, box)
    seen, styles = _pipes(doc, reads, frame, box, pic)
    used = {}
    for g in seen:
        used.setdefault(reads.pipes[g].set, set()).add(md.style_of(reads.pipes[g]))
    for one in stands:
        thing = reads.things[one.id]
        middle = frame.flat(one.place((one.low[0] + one.high[0]) / 2.0, 0.0))[0], one.back[2] + (one.low[2] + one.high[2]) / 2.0
        words = thing.sigla or md.BOXED.get(one.kind, ("", ""))[1]
        if words:
            pic.labels.append(dw.Label((words,), "thing", middle, size=dw.TAG, centre=True, must=True, bold=True))
            if thing.sigla:
                used.setdefault("thing", set()).add("sigla_" + words)
            else:
                used.setdefault("boxed", set()).add(one.kind)
    _tag_joints(doc, reads, frame, stands, level, pic)
    _names(reads, frame, box, pic, used)
    _valves(reads, frame, box, seen, pic, used)
    _along(reads, seen, pic)
    pic.chains.append(([0.0, long] + [frame.flat(one.back)[0] for one in stands], z0, -1, False, "axes"))
    pic.floors.append((-ROUND, level, _storey_name(doc, info["storey"]), md.height_words(level), -1))
    _legend(doc, reads, pic, used)
    for kind in sorted(used.get("boxed", ())):
        pic.legend.append(dw.Legend(("word", md.BOXED[kind][1], "thing"), md._thing_words(kind)))
    pic.notes = [t("mep.ct.note.high", z=md.height_words(level)), t("mep.ct.note.seen")] + _states(reads, {w for w in used if w in md.PIPED})
    return _finish(doc, ground, pic, title, md.WALL)


def _storey_name(doc, storey):
    return next((n for g, n, _z in doc.storeys() if g == storey), "")


def _states(reads, sets):
    """How far the networks drawn are worked out, and what the drawing is not."""
    from . import mep_center as mc
    states = [n.state for n in reads.nets if n.set in sets]
    out = [t("mep.ct.note.state", state=mc.state_words(md.st.worst(states)))] if states else []
    return out + [t("mep.dr.note.concept")]


# ---------------------------------------------------------------- the room from above

def _room_plan(doc, room, title):
    f, reads = found(doc), md.read(doc)
    info = f.rooms[room]
    ring = np.asarray(info["outline"], float)
    rect = (*(ring.min(axis=0) - ROUND), *(ring.max(axis=0) + ROUND))
    ground = copy.copy(md.base_plan(doc, info["storey"]))
    drawings.crop(ground, rect)
    ref = room + "|"
    pic = _picture(doc, title or name_of(doc, md.WALL, ref))
    level = float(info["level"])
    low, high = level - LOWEST, level + float(info["height"]) + OVER
    used, dots, seen = {}, set(), {}
    for g, p in sorted(reads.pipes.items(), key=lambda x: (x[1].mm, x[0])):
        if p.storey != info["storey"] or max(p.a[2], p.b[2]) < low or min(p.a[2], p.b[2]) > high:
            continue
        style, found_ = md.style_of(p), drawing2d.clip_segments_to_rect(np.array([[p.a[:2], p.b[:2]]]), rect)
        if math.dist(p.a[:2], p.b[:2]) <= md.FLAT:
            place = (round(p.a[0], 2), round(p.a[1], 2))
            if not (rect[0] < p.a[0] < rect[2] and rect[1] < p.a[1] < rect[3]) or p.column is not None and p.column.name or (place, style) in dots:
                continue
            dots.add((place, style))
            pic.marks.append(dw.Mark("dot", p.a[:2], style))
        elif len(found_):
            seen[g] = tuple(tuple(map(float, q)) for q in found_[0])
            pic.lines.append(dw.Line(list(seen[g]), style, md.pen(doc, p.mm), md._flows(p)))
        else:
            continue
        used.setdefault(p.set, set()).add(style)
    for c in reads.columns:
        if c.name and rect[0] < c.at[0] < rect[2] and rect[1] < c.at[1] < rect[3]:
            here, up, down = md._here(reads, c, info["storey"])
            if here:
                style = md.VENTS if c.vent else c.set
                pic.marks.append(dw.Mark("riser", c.at, style, up=up, down=down))
                pic.labels.append(dw.Label((c.name, "Ø{:.0f}".format(c.mm)), style, c.at, size=dw.TAG, tag=True, must=True))
                used.setdefault(c.set, set()).add("riser_" + style)
    for letter, (side, _stands) in f.walls[room].items():       # (each wall's letter in front of it, looked at as it is drawn)
        at = _eye(side, info, f.walls[room])
        pic.marks.append(dw.Mark("eye", at, "thing", math.degrees(math.atan2(side.look[1], side.look[0])), text=letter))
    for one in f.stands.values():
        if one.room == room:
            words = reads.things[one.id].sigla or md.BOXED.get(one.kind, ("", ""))[1]
            middle = one.place((one.low[0] + one.high[0]) / 2.0, (one.low[1] + one.high[1]) / 2.0)[:2]
            if words:
                pic.labels.append(dw.Label((words,), "thing", middle, size=dw.TAG, centre=True, must=True, bold=True))
                used.setdefault("thing" if reads.things[one.id].sigla else "boxed", set()).add("sigla_" + words if reads.things[one.id].sigla else one.kind)
    for g, part in sorted(seen.items(), key=lambda x: (-math.dist(*x[1]), x[0])):
        words = md.pipe_words(reads.pipes[g])
        if words:
            pic.labels.append(dw.Label((words,), md.style_of(reads.pipes[g]), along=[part]))
    pic.north = True
    _legend(doc, reads, pic, used)
    for kind in sorted(used.get("boxed", ())):
        pic.legend.append(dw.Legend(("word", md.BOXED[kind][1], "thing"), md._thing_words(kind)))
    pic.legend.append(dw.Legend(("word", ", ".join(f.walls[room]), "thing"), t("mep.ct.eye")))
    pic.notes = _states(reads, {w for w in used if w in md.PIPED})
    return _finish(doc, ground, pic, title, md.WALL)


def _eye(side, info, walls):
    """Where a wall's letter goes on its room's plan: in front of its middle, before what stands against it, in the room."""
    shape, middle = Polygon(info["outline"]).buffer(-0.12), (side.a + side.b) / 2.0
    deep = max(s.high[1] for s in walls[side.letter][1]) + 0.28
    for far in (deep, deep - 0.15, 0.8, 0.6, 0.45, 0.3):
        at = middle + side.inward * far
        if shape.contains(Point(at)):
            return tuple(map(float, at))
    return tuple(map(float, middle + side.inward * 0.25))


# ---------------------------------------------------------------- the cuts in front of the risers

def crossings(doc, c):
    """[side.Through] of what a riser (mep_drawings.Column) goes through: floors, roofs, ceilings, beams, footings."""
    got, half = [], c.mm / 2000.0
    top = c.open_z if c.open_z is not None else c.z1
    for o in doc.objects.values():
        what = SOLID.get(o.ifc_class) if o.is_bim else None
        box = o.mesh.bounds() if what is not None and len(o.mesh.verts) else None
        if box is None or not (box[0][0] - half < c.at[0] < box[1][0] + half and box[0][1] - half < c.at[1] < box[1][1] + half
                               and box[0][2] < top and box[1][2] > c.z0):
            continue
        predefined = str(getattr(doc.ifc.by_guid(o.id), "PredefinedType", "") or "")
        what = "roof" if predefined == "ROOF" else "ceiling" if predefined == "CEILING" else what
        got += [(z0, z1, what, o.id) for z0, z1 in sd.pierced_round(o.mesh.verts, o.mesh.tris, c.at, half)]
    return sd.through(got, c.z0, top)


def through_words(doc, reads, one):
    """«Laje, Piso 1»."""
    if one.what != "floor":
        return t("mep.ct.through." + one.what)
    name = min(((abs(z - one.z1), n) for _g, n, z in reads.storeys), default=(1.0, ""))
    return t("mep.ct.through.floor", name=name[1]) if name[0] <= LEVEL else t("mep.ct.through.slab")


def gaps(doc, reads, c, found_):
    """[(storey's name, z)] of the floors a riser goes up by without going through any: an opening, or no floor in the model there (a ceiling
    just under it is none)."""
    top, found_ = c.open_z if c.open_z is not None else c.z1, [x for x in found_ if x.what != "ceiling"]
    return [(n, z) for _g, n, z in reads.storeys if c.z0 < z - md.PASSES and top > z + md.PASSES and not any(x.z0 - LEVEL <= z <= x.z1 + LEVEL for x in found_)]


def cut_ends(cut):
    """((x, y) of its left end, of its right end) in plan."""
    more = max(MARGIN, (MARGIN_LEAST - cut.wide) / 2.0)
    return cut.frame.plan(-more, cut.front), cut.frame.plan(cut.wide + more, cut.front)


def made_cuts(doc):
    """{ref} of the cuts the project has drawings of: those its plans show."""
    return {d.parent[1] for d in doc.details if d.parent[0] == md.CUT}


def marks_on(doc, which, storey, pic):
    """On a network's plan (mep_drawings), where the cuts of its risers there are taken, and the way one looks."""
    there = made_cuts(doc)
    if not there:
        return
    reads, one = md.read(doc), False
    for k, cut in enumerate(found(doc).cuts):
        columns = [reads.columns[r.key] for r in cut.risers]
        if str(k + 1) not in there or not any((md.VENTS if which == md.VENTS else c.set) == which and md._here(reads, c, storey)[0] for c in columns):
            continue
        one, turn = True, math.degrees(math.atan2(cut.frame.look[1], cut.frame.look[0]))
        pic.styles["cut"] = dw.Style(md.ink(doc, "#333333"), "", "CORTES")
        for at, end in zip(cut_ends(cut), ("down", "up")):
            pic.marks.append(dw.Mark("eye", at, "cut", turn, text="T{}".format(k + 1), **{end: True}))
    if one:
        pic.legend.append(dw.Legend(("word", "Tn", "cut"), t("mep.ct.legend.cut")))


def _cut(doc, ref, title):
    f, reads = found(doc), md.read(doc)
    cut = _cut_of(f, ref)
    frame, columns = cut.frame, [reads.columns[r.key] for r in cut.risers]
    more = max(MARGIN, (MARGIN_LEAST - cut.wide) / 2.0)
    z0, z1 = min(r.z0 for r in cut.risers) - FOOT, max(r.z1 for r in cut.risers) + HEAD
    x0, x1 = -more, cut.wide + more
    box = sd.Box(x0, z0, x1, z1, cut.front, BEHIND)
    ground = _ground(doc, (md.CUT, ref), frame, box)
    pic = _picture(doc, "{}: {}".format(title or name_of(doc, md.CUT, ref), ", ".join(c.name for c in columns)))
    around = sd.Box(x0, z0, x1, z1, min(cut.front, min(frame.far(r.at) for r in cut.risers) - AROUND), AROUND)
    pic.bodies = _bodies(doc, reads, frame, around)
    used, mine = {}, {g for c in columns for g in c.pipes}
    for g, p in sorted(reads.pipes.items(), key=lambda x: (x[1].mm, x[0])):
        part = sd.inside(frame, around, p.a, p.b)
        if part is None or math.dist(*part) <= md.FLAT:
            continue
        style = md.style_of(p)
        pic.lines.append(dw.Line(list(part), style, md.pen(doc, p.mm) if g in mine else 0.18, md._flows(p) and not p.upright))
        used.setdefault(p.set, set()).add(style)
        if g not in mine and md.pipe_words(p) and not p.upright:
            pic.labels.append(dw.Label((md.pipe_words(p),), style, along=[part]))
    faces = []
    for c in columns:
        style, u = md.VENTS if c.vent else c.set, frame.flat((*c.at, 0.0))[0]
        top = c.open_z if c.open_z is not None else c.z1
        inner = [z for _g, _n, z in reads.storeys if c.z0 < z < top]
        middle = (min(inner) + min([z for z in inner if z > min(inner)] + [top])) / 2.0 if inner else (c.z0 + top) / 2.0
        pic.labels.append(dw.Label((c.name, "Ø{:.0f}".format(c.mm)), style, (u, middle), size=dw.TAG, tag=True, must=True, clear=c.mm / 2000.0))
        used.setdefault(c.set, set()).add("riser_" + style)
        if c.open_z is not None:
            pic.marks.append(dw.Mark("vent", (u, top), md.VENTS))
        pic.legend.append(dw.Legend(("word", c.name, style), t("mep.ct.riser", size="Ø{:.0f}".format(c.mm), z0=md.height_words(c.z0), z1=md.height_words(top))))
        got = crossings(doc, c)
        for one in got:
            pic.legend.append(dw.Legend(None, t("mep.ct.crosses", what=through_words(doc, reads, one), z0=md.height_words(one.z0), z1=md.height_words(one.z1))))
            faces += [one.z0, one.z1]
        for name, z in gaps(doc, reads, c, got):
            pic.legend.append(dw.Legend(None, t("mep.ct.gap", name=name, z=md.height_words(z))))
        faces += [top] if c.open_z is not None else []
    pic.chains.append((_apart(faces, 0.02), x0, -1, True, "faces"))
    pic.floors += [(x1, z, n, md.height_words(z), 1) for g, n, z in reads.storeys if z0 < z < z1 and g != md.ROOF]
    rows, pic.legend = pic.legend, []
    _legend(doc, reads, pic, used)
    pic.legend = rows + pic.legend
    pic.notes = [t("mep.ct.note.cut")] + _states(reads, {w for w in used if w in md.PIPED})
    return _finish(doc, ground, pic, title, md.CUT)


def _apart(places, gap):
    out = []
    for z in sorted(places):
        if not out or z - out[-1] > gap:
            out.append(z)
    return out


# ---------------------------------------------------------------- how one of each is joined

def _like(doc, reads, one):
    """What makes two fixtures of a kind joined alike: each connection's network, height, place along it and diameter."""
    out = []
    for which, at, pipe in _joints(doc, reads, one):
        along = (at[0] - one.back[0]) * one.way[0] + (at[1] - one.back[1]) * one.way[1]
        out.append((which, round(at[2] - one.back[2], 2), round(along, 2), pipe.size if pipe is not None else ""))
    return tuple(out)


def _typical(doc, reads, kind):
    """(the Stand that stands for its kind — of those most often joined alike, one with all its pipes —, how many are as it, how many there are)."""
    those = found(doc).kinds[kind]
    alike = {one.id: _like(doc, reads, one) for one in those}
    many = Counter(alike.values())
    best = min(those, key=lambda one: (-len(alike[one.id]), -many[alike[one.id]], one.back[2], one.id))
    return best, many[alike[best.id]], len(those)


def _merge(left, right, off):
    """Another drawing beside a first: `off` m to its right."""
    move = np.array((off, 0.0))
    for name in ("cut", "outline"):
        setattr(left, name, list(getattr(left, name) or []) + [np.asarray(r, float) + move for r in getattr(right, name) or []])
    left.hatch = list(left.hatch) + list(right.hatch)
    left.fills = list(left.fills) + [(np.asarray(r, float) + move, h) for r, h in right.fills]
    left.cut_patterns = {**left.cut_patterns, **right.cut_patterns}
    for name in ("lines", "symbols", "breaks"):
        a, b = np.asarray(getattr(left, name, ()), float).reshape(-1, 2, 2), np.asarray(getattr(right, name, ()), float).reshape(-1, 2, 2)
        setattr(left, name, np.concatenate((a, b + move)))
    return left


def _shift(pic, more, off):
    """The lines, marks and words of a second view on the first's Picture, `off` m to the right."""
    def go(p):
        return p[0] + off, p[1]
    pic.lines += [dw.replace(x, points=[go(p) for p in x.points]) for x in more.lines]
    pic.marks += [dw.replace(x, at=go(x.at)) for x in more.marks]
    pic.labels += [dw.replace(x, at=go(x.at) if x.at is not None else None, along=[tuple(go(p) for p in s) for s in x.along]) for x in more.labels]
    pic.bodies += [(np.asarray(lines) + np.array((off, 0.0)), style) for lines, style in more.bodies]
    pic.grey += [(go(a), go(b)) for a, b in more.grey]


def _own_pipes(reads, one):
    """({id} of the pipes and fittings near an appliance that are its own: from each of its ports, until they part or go farther than CONNECTS;
    {id} of where they join the others: the fitting there and what is on it)."""
    out, ends = set(), set()
    for (_k, member), _at in reads.things[one.id].ports.items():
        g, last, left = member, one.id, CONNECTS
        while g is not None and left > 0.0:
            node = reads.nodes.get(g)
            if node is None or node.kind == "equipment":
                break
            left -= math.dist(reads.pipes[g].a, reads.pipes[g].b) if g in reads.pipes else 0.0
            on = [p.to[0] for p in node.ports if p.to and p.to[0] != last]
            if len(on) != 1:
                ends |= {g, *on}
                break
            out.add(g)
            g, last = on[0], g
    return out, ends - out


def _detail(doc, kind, title):
    reads = md.read(doc)
    one, alike, all_ = _typical(doc, reads, kind)
    pic = _picture(doc, title or name_of(doc, md.DETAIL, kind))
    joints, (own, ends) = _joints(doc, reads, one), _own_pipes(reads, one)
    mine = {g for g in own if g in reads.pipes}
    floor, (l0, d0, _b0), (l1, d1, h1) = one.back[2], one.low, one.high
    thick = _thick(doc, sd.Frame(one.back[:2], (-one.out[0], -one.out[1])), 0.1, floor + 0.5)
    lows = [min(p.a[2], p.b[2]) - p.mm / 2000.0 for p in (reads.pipes[g] for g in mine) if min(p.a[2], p.b[2]) > floor - LOWEST]
    z0 = max(min([floor - 0.25] + [z - 0.06 for z in lows]), floor - LOWEST)
    z1 = floor + max([h1] + [at[2] - floor for _w, at, _p in joints]) + 0.12
    used, mm = {}, SCALES[md.DETAIL][-1] / 1000.0
    alongs = [(q[0] - one.back[0]) * one.way[0] + (q[1] - one.back[1]) * one.way[1] for g in mine for q in (reads.pipes[g].a, reads.pipes[g].b)]
    left, right = (max(min([l0, *alongs]), l0 - REACH) - ROUND / 2.0, min(max([l1, *alongs]), l1 + REACH) + ROUND / 2.0)
    front = sd.Frame(one.place(right, 0.0)[:2], (-one.out[0], -one.out[1]))                  # (seen from the room: its right is one's left)
    wide = right - left
    side = sd.Frame(one.place(0.0, -thick - 0.10)[:2], (-one.way[0], -one.way[1]))          # (from its left, the wall at the left)
    deep = thick + 0.10 + d1 + ROUND
    grounds = []
    for frame, box in ((front, sd.Box(0.0, z0, wide, z1, -(d1 + 0.02), thick + 0.05)),
                       (side, sd.Box(0.0, z0, deep, z1, l0 - 0.03, l1 + 0.03))):
        part = _picture(doc, "")
        ground = _ground(doc, (md.DETAIL, kind), frame, box, own={one.id}, but={s for s in reads.things if s != one.id})
        part.bodies = _bodies(doc, reads, frame, box, pieces=True, only=own | ends)
        part.grey.append(((box.x0, floor), (box.x1, floor)))
        seen, _styles = _pipes(doc, reads, frame, box, part, only=own | ends)
        for g in seen:
            used.setdefault(reads.pipes[g].set, set()).add(md.style_of(reads.pipes[g]))
        grounds.append((ground, part, frame, box, seen))
    ground, part, frame, box, seen = grounds[0]
    _tag_joints(doc, reads, frame, [one], floor, part)
    heights = [floor] + [at[2] for _w, at, _p in joints if at[2] > floor + 0.02]
    pic.chains += [(heights, 0.0, -1, True, "heights"),
                   ([frame.flat(one.back)[0]] + [frame.flat(at)[0] for _w, at, _p in joints], z0, -1, False, "axes")]
    off = wide + 12.0 * mm                                  # (12 mm apart at the smallest scale)
    second, part2, frame2, box2, seen2 = grounds[1]
    down = [frame2.flat(p.a)[0] for p in (reads.pipes[g] for g in mine) if p.upright and p.set == md.DRAINS and box2.holds(frame2.flat(p.a), frame2.far(p.a), CLOSE)]
    down = [x for x in down if abs(x - (thick + 0.10)) > 0.01]
    if down:
        pic.chains.append(([off + thick + 0.10, off + down[0]], z0, -1, False, "off"))
    for one_part, those in ((part, seen), (part2, seen2)):
        _along(reads, {g: s for g, s in those.items() if g in mine and md._flows(reads.pipes[g]) and math.dist(*s) > 0.10}, one_part)
    _shift(pic, part, 0.0)
    _shift(pic, part2, off)
    _merge(ground, second, off)
    for x, w, key in ((0.0, wide, "front"), (off, deep, "side")):
        pic.heads.append((x + w / 2.0, z1, t("mep.ct.view." + key)))
    pic.legend.append(dw.Legend(None, t("mep.ct.alike", n=alike, all=all_)))
    _legend(doc, reads, pic, used)
    pic.notes = [t("mep.ct.note.floor")] + ([t("mep.out.traps")] if any(w == md.DRAINS for w, _at, _p in joints) else []) + _states(reads, {w for w in used if w in md.PIPED})
    return _finish(doc, ground, pic, title, md.DETAIL)


# ---------------------------------------------------------------- a chamber

def _ends_in(reads, which, one):
    """[(Pipe, the place where its axis meets the chamber's inner side, whether its water comes in by it)] of a chamber's pipes."""
    out, square = [], md._square(one)
    drains = {g for net in reads.nets if net.set == which for g in net.members}
    for g in sorted(drains):
        p = reads.pipes.get(g)
        if p is None or p.upright or p.elbow:
            continue
        in_a, in_b = (square.buffer(1e-6).contains(Point(q[:2])) for q in (p.a, p.b))
        if in_a == in_b and not (not in_a and square.intersects(LineString([p.a[:2], p.b[:2]]))):
            continue
        cut = LineString([p.a[:2], p.b[:2]]).intersection(square.exterior)
        for q in getattr(cut, "geoms", [cut]):
            if q.geom_type != "Point":
                continue
            long = math.dist(p.a[:2], p.b[:2])
            s = math.dist(p.a[:2], (q.x, q.y)) / long if long else 0.0
            z = p.a[2] + (p.b[2] - p.a[2]) * s
            if one.top - one.deep - 0.05 <= z <= one.top + 0.02:
                inward = np.dot(np.subtract(p.b[:2], p.a[:2]), np.subtract(one.at, (q.x, q.y))) > 0
                out.append((p, (float(q.x), float(q.y), float(z)), bool(inward)))
    return out


def _shell(boxes, x, top, middle):
    """The drawings.Drawing of a chamber cut through its middle: `x` where it starts, its cover at `top`, `middle` m from its side."""
    whole = []
    for x0, y0, z0, x1, y1, z1, *holes in boxes:
        spans = [(x0, x1)]
        for a, b, c, d in (holes[0] if holes else ()):
            if b < middle < d:
                spans = [(p, q) for u, w in spans for p, q in ((u, min(w, a)), (max(u, c), w)) if q > p]
        if y0 < middle < y1:
            whole += [shape_box(x + p, top + z0, x + q, top + z1) for p, q in spans]
    out = drawings.Drawing("", faded=True)
    for part in getattr(unary_union(whole), "geoms", [unary_union(whole)]):
        rings = [part.exterior, *part.interiors]
        out.outline = (out.outline or []) + [np.asarray(r.coords, float)[:-1] for r in rings]
    out.outline = drawing2d.oriented(out.outline)
    out.cut, out.hatch = list(out.outline), [None] * len(out.outline)
    out.fills = [(r, None) for r in out.outline]
    out.breaks = np.zeros((0, 2, 2))
    return out


def _chamber(doc, ref, title):
    from ..core.mep import sewer
    reads, which = md.read(doc), CHAMBERS[ref]
    ends = {c.guid: _ends_in(reads, which, c) for c in reads.boxes(which)}
    one = min(reads.boxes(which), key=lambda c: (-min(len(ends[c.guid]), 4), -c.deep, c.name))
    out = next(((p, at) for p, at, inward in ends[one.guid] if not inward), None)
    turn = math.radians(one.angle)
    ways = [(math.cos(turn + k * math.pi / 2.0), math.sin(turn + k * math.pi / 2.0)) for k in range(4)]
    way = max(ways, key=lambda w: w[0] * (out[1][0] - one.at[0]) + w[1] * (out[1][1] - one.at[1])) if out is not None else ways[0]
    look = (-way[1], way[0])                                    # (the way out at the right)
    half = sewer.outer(one.side, one.deep) / 2.0
    reach = half + 0.35
    frame = sd.Frame((one.at[0] - way[0] * reach, one.at[1] - way[1] * reach), look)
    floor = one.top - one.deep
    box = sd.Box(0.0, floor - sewer.BASE - 0.12, 2.0 * reach, one.top + 0.18, 0.0, half + 0.02)
    ground = _shell(sewer.boxes(one.side, one.deep), reach - half, one.top, half)
    pic, used = _picture(doc, title or name_of(doc, md.DETAIL, ref)), {which: set()}
    whole = sd.Box(box.x0, box.z0, box.x1, one.top - 0.02, -half - 0.02, half + 0.02)
    pic.bodies = _bodies(doc, reads, frame, whole, {which})
    seen, _styles = _pipes(doc, reads, frame, whole, pic, {which})
    used[which].add(which)
    marks = [floor, one.top] + [at[2] - p.mm / 2000.0 for p, at in ([out] if out is not None else [])]
    for p, at, inward in ends[one.guid]:
        flat = frame.flat(at)
        invert = at[2] - p.mm / 2000.0
        words = t("mep.ct.in" if inward else "mep.ct.out", size=p.size), t("mep.ct.invert", z=md.height_words(invert))
        pic.marks.append(dw.Mark("dot", (flat[0], invert), which))
        pic.labels.append(dw.Label(words, which, (flat[0], invert), size=dw.WORD, tag=True, must=True, clear=0.012))
    pic.chains += [(marks, box.x1, 1, True, "heights"), ([reach - one.side / 2.0, reach + one.side / 2.0], box.z0, -1, False, "side")]
    pic.grey += [((box.x0, one.top), (reach - half, one.top)), ((reach + half, one.top), (box.x1, one.top))]
    code = md.chamber_code(one)
    pic.labels.append(dw.Label((code,), "thing", (reach, one.top - 0.10), size=dw.TAG, centre=True, must=True, bold=True))
    for c in sorted(reads.boxes(which), key=lambda c: (c.last in ("end", "out"), len(md.chamber_code(c)), md.chamber_code(c))):
        pic.legend.append(dw.Legend(("word", md.chamber_code(c), which), t("mep.ct.chamber", top=md.height_words(c.top), floor=md.height_words(c.top - c.deep),
                                                                          deep=md._n(c.deep, 2), side=md._n(c.side, 2))))
    rows, pic.legend = pic.legend, []
    _legend(doc, reads, pic, used)
    pic.legend = rows + pic.legend
    pic.notes = [t("mep.ct.note.chamber", code=code), t("mep.ct.note.invert")] + _states(reads, {which})
    return _finish(doc, ground, pic, title, md.DETAIL)
