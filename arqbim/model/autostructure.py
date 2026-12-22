"""(0.691; 0.693: the slabs too) AutoStructure on a project (docs/ARQSYNTH_AUTOSTRUCTURE.md): the building read as the generator sees it —
every storey's straight walls with their doors and windows, its rooms with their use, the columns that are there —,
the layout made into columns and beams of the project (the same ones `bim.add_column` / `bim.add_beam` make: IFC,
tied, in the drawings, read by the analytical model and by the analysis that was already there), and made again
without doubling.

What the program made carries a mark (ArqSynth_Parametros.AutoEstrutura); what the architect placed, moved, gave
another section or locked is not touched and the layout goes round it. The project's strategy and the state of the
structure's validation are kept in its building. Nothing here sizes or verifies: the state is "conceptual" until
the analysis and the verifications are run."""

import hashlib
import json
import math
from dataclasses import dataclass, field

import numpy as np
from shapely.geometry import Polygon
from shapely.ops import unary_union

from ..core.autostructure import building as bd
from ..core.autostructure import continuity as ct
from ..core.autostructure import layout as lay
from ..core.autostructure import openings as op
from ..core.autostructure import strategy as st
from ..i18n import lang, t
from ..ifc import catalog

STAMP = "AutoEstrutura"         # a column's / beam's: how it was made (JSON); the building's: strategy and state
LOCK = "AutoEstruturaTrancado"  # a column / beam the architect locked
ZONE = "AutoEstruturaZona"      # a room's: "forbidden" | "allowed" (over what its use says)
LOW = 1.50                      # m: a wall lower than this is not read (a parapet, a garden wall)
MOVED = 0.01                    # m: a column this far from where it was made was moved by hand
SAME_LEVEL = 0.10               # m: a slab with a level this near its body (its top at it, or resting on it) is
#                                 that level's
COVERS = 0.5                    # a slab of the architect's over this much of a slab wanted stands for all of it
# the states of validation (docs §9): only the first is the generator's; none is "ready to build"
STATES = ("conceptual", "presized", "analysed", "pending", "verified", "reviewed", "approved")
HISTORY = 20                    # the runs kept


# ---------------------------------------------------------------- the project's strategy and state

def _building(ifc):
    found = ifc.file.by_type("IfcBuilding")
    return found[0] if found else None


def settings(doc):
    """{"intent", "context", "span" (0: the intent's), "column", "beam", "slab", "slabs" ("all" | "floors" |
    "none"), "state" ("" none), "history" [...]}."""
    out = {"intent": st.DEFAULT_INTENT, "context": st.DEFAULT_CONTEXT, "span": 0.0, "column": st.COLUMN,
           "beam": st.BEAM, "slab": st.SLAB, "slabs": st.SLABS[0], "state": "", "history": []}
    building = _building(doc.ifc)
    raw = doc.ifc._params(building).get(STAMP) if building is not None else None
    if raw:
        try:
            found = json.loads(raw)
        except (TypeError, ValueError):
            found = None
        if isinstance(found, dict):
            out.update({k: v for k, v in found.items() if k in out})
    return out


def spec_of(key, kind):
    """The type `key` of the catalogue or of the project, if it is of this kind (else None)."""
    for spec in catalog.types():
        if spec.key == key and spec.kind == kind and spec.profile:
            return spec
    return None


def slab_spec_of(key):
    """(0.693) The slab type `key` of the catalogue or of the project (else None)."""
    for spec in catalog.types():
        if spec.key == key and spec.kind == "slab" and getattr(spec, "thickness", 0.0):
            return spec
    return None


def strategy_of(found):
    return st.strategy(found.get("intent"), found.get("context"), found.get("span") or None,
                       found.get("column"), found.get("beam"))


def _write_settings(ifc, values):
    building = _building(ifc)
    if building is not None:
        ifc._set_params(building, {STAMP: json.dumps(values, sort_keys=True, ensure_ascii=False)})


def set_settings(doc, values, label):
    """The project's strategy changed: one undo step (none when nothing changes). Returns whether it changed."""
    from .document import IfcCommand
    now = settings(doc)
    after = dict(now, **{k: v for k, v in values.items() if k in now and v is not None})
    if after == now:
        return False
    doc.execute(IfcCommand(label, lambda ifc: _write_settings(ifc, after), plan=False))
    return True


# ---------------------------------------------------------------- reading

@dataclass
class Made:
    """A column, a beam or a slab AutoStructure made, as it is now."""
    guid: str
    kind: str                   # "column" | "beam" | "slab"
    ident: str
    locked: bool = False
    by_hand: bool = False


@dataclass
class Read:
    storeys: list = field(default_factory=list)         # [bd.Storey] from the lowest that has walls
    keys: list = field(default_factory=list)            # their GlobalIds
    standing: list = field(default_factory=list)        # [bd.Standing]
    made: list = field(default_factory=list)            # [Made]
    boxes: dict = field(default_factory=dict)           # column GlobalId -> (xy, base, top)
    unread: int = 0
    slabs: list = field(default_factory=list)           # (0.693) [(GlobalId, bottom, top, its plan filled)]: the
    #                                                     architect's
    voids: list = field(default_factory=list)           # (0.694) [bd.Void]: the stairs, the elevators' shafts


def stamp_of(ifc, element):
    raw = ifc._params(element).get(STAMP) if element is not None else None
    if not raw:
        return None
    try:
        found = json.loads(raw)
    except (TypeError, ValueError):
        return None
    return found if isinstance(found, dict) and found.get("id") else None


def _walls(doc):
    out = {}
    for obj in doc.objects.values():
        if not obj.is_bim or obj.ifc_class not in ("IfcWall", "IfcWallStandardCase"):
            continue
        if doc.ifc.kind_of(obj.id) != "wall":
            out.setdefault(obj.storey, [[], 0, 0.0])[1] += 1
            continue
        try:
            a, b, thickness = doc.ifc.wall_axis(obj.id)
            length, height, _t = doc.ifc.wall_params(obj.id)
        except (KeyError, TypeError, ValueError, AttributeError):
            out.setdefault(obj.storey, [[], 0, 0.0])[1] += 1
            continue
        entry = out.setdefault(obj.storey, [[], 0, 0.0])
        if height < LOW:
            entry[1] += 1
            continue
        try:
            gaps = tuple(sorted((max(0.0, x0), min(length, x1))
                                for o, x0, x1 in doc.ifc._openings_along(doc.ifc.by_guid(obj.id))
                                if x1 - x0 > 0.05 and not doc.ifc.is_structure_cut(o)))    # (not where a column passes)
        except (RuntimeError, ValueError, TypeError, AttributeError):
            gaps = ()
        entry[0].append(bd.Wall(obj.id, (float(a[0]), float(a[1])), (float(b[0]), float(b[1])), float(thickness),
                                False, gaps))
        entry[2] = max(entry[2], float(height))
    return out


def _rooms(doc):
    from ..verify import reader
    from . import program_rules
    facts = reader.read(doc)
    uses = program_rules.room_uses(doc, facts)
    out = {}
    for guid, room in facts.rooms.items():
        space = doc.ifc.by_guid(guid)
        zone = str(doc.ifc._params(space).get(ZONE) or "") if space is not None else ""
        outline = tuple((float(x), float(y)) for x, y in room.outline)
        if len(outline) >= 3:
            out.setdefault(room.storey, []).append(bd.Room(guid, room.name or "", uses.get(guid) or "outro",
                                                           outline, zone))
    return out


def _read_slab(doc, obj, out):
    """(0.693) A slab of the project: one AutoStructure made (as it is now), or one that is the architect's — his
    own, or one of AutoStructure's he changed or locked — and stays: its plan with its openings filled (an opening
    he made is wanted)."""
    info = doc.ifc.slab_outline(obj.id)
    if info is None or info.get("function") != "estrutural" or len(info.get("outline") or ()) < 3:
        return
    element = doc.ifc.by_guid(obj.id)
    stamp = stamp_of(doc.ifc, element)
    locked = bool(doc.ifc._params(element).get(LOCK))
    by_hand = False
    if stamp is not None:
        corner = (min(p[0] for p in info["outline"]), min(p[1] for p in info["outline"]))
        by_hand = abs(info["area"] - stamp.get("area", 0.0)) > 0.01 \
            or abs(info["thickness"] - stamp.get("t", 0.0)) > 1e-3 \
            or abs(info["top"] - stamp.get("top", info["top"])) > MOVED \
            or math.dist(corner, (stamp.get("x", 0.0), stamp.get("y", 0.0))) > MOVED
        out.made.append(Made(obj.id, "slab", stamp["id"], locked, by_hand))
    if stamp is None or locked or by_hand:
        try:
            filled = Polygon(info["outline"])
            filled = filled if filled.is_valid else filled.buffer(0)
        except (ValueError, TypeError):
            return
        if not filled.is_empty:
            out.slabs.append((obj.id, float(info["bottom"]), float(info["top"]), filled))


def _voids(doc):
    """(0.694) What goes up through the slabs: the stairs of the project — the program's own, of concrete or of
    steel — and the elevators' shafts, each with its plan where it is. A stair or a shaft that cannot be read
    (another program's, with no parameters) opens nothing."""
    from ..ifc.architecture import SHAFT_WALL
    out = []
    for obj in sorted(doc.objects.values(), key=lambda o: str(o.id)):
        if not obj.is_bim or obj.ifc_class not in ("IfcStair", "IfcTransportElement"):
            continue
        kind, element = doc.ifc.kind_of(obj.id), doc.ifc.by_guid(obj.id)
        try:
            if kind == "stair":
                p = doc.ifc.stair_params(obj.id)
                rings = op.stair_rings(p["form"], p["rise"], p["width"], p["going"], p["turn"])
                rise = float(p["rise"])
            elif kind == "steel_stair":
                p = doc.ifc.steel_stair_params(obj.id)
                rings = op.stair_rings("straight", p["rise"], p["width"], p["going"], side=op.STRINGER)
                rise = float(p["rise"])
            elif kind == "elevator":
                p = doc.ifc._params(element)
                rings = [op.shaft_ring(float(p["Largura"]), float(p["Profundidade"]), SHAFT_WALL)]
                rise = float(p["Altura"])
            else:
                continue
            m = doc.ifc._placement_si(element)
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
        world = tuple(tuple((round(float(v[0]), 4) + 0.0, round(float(v[1]), 4) + 0.0)
                            for v in (m @ np.array((x, y, 0.0, 1.0)) for x, y in ring)) for ring in rings)
        base = float(m[2, 3])
        out.append(bd.Void(obj.id, "elevator" if kind == "elevator" else "stair", obj.name or "", world,
                           base, base + rise))
    return out


def read(doc):
    """The building as the generator reads it, and the structure that is there."""
    out = Read()
    out.voids = _voids(doc)
    levels = sorted(doc.storeys(), key=lambda s: (s[2], s[1]))
    walls, rooms = _walls(doc), _rooms(doc)
    with_walls = [k for k, (guid, _n, _z) in enumerate(levels) if walls.get(guid, [[], 0, 0.0])[0]]
    if with_walls:
        for k in range(with_walls[0], with_walls[-1] + 1):
            guid, name, level = levels[k]
            found, unread, tallest = walls.get(guid, [[], 0, 0.0])
            height = levels[k + 1][2] - level if k + 1 < len(levels) and levels[k + 1][2] - level > 0.5 \
                else (tallest or 3.0)
            out.storeys.append(bd.Storey(guid, name, float(level), float(height),
                                         sorted(found, key=lambda w: (w.a, w.b, w.key)),
                                         sorted(rooms.get(guid, []), key=lambda r: r.key), unread))
            out.keys.append(guid)
            out.unread += unread
    index = {guid: k for k, guid in enumerate(out.keys)}
    for obj in sorted(doc.objects.values(), key=lambda o: str(o.id)):
        if obj.is_bim and obj.ifc_class == "IfcSlab":
            _read_slab(doc, obj, out)
            continue
        if not obj.is_bim or obj.ifc_class not in ("IfcColumn", "IfcBeam"):
            continue
        element = doc.ifc.by_guid(obj.id)
        stamp = stamp_of(doc.ifc, element)
        locked = bool(doc.ifc._params(element).get(LOCK)) if element is not None else False
        if obj.ifc_class == "IfcBeam":
            if stamp is not None:
                out.made.append(Made(obj.id, "beam", stamp["id"], locked))
            continue
        if doc.ifc.kind_of(obj.id) != "column":
            continue
        try:
            centre, x_dir, (half_a, half_b), base, top = doc.ifc.column_box(obj.id)
        except (KeyError, TypeError, ValueError, AttributeError, IndexError):
            continue
        xy = (round(float(centre[0]), 4), round(float(centre[1]), 4))
        out.boxes[obj.id] = (xy, float(base), float(top))
        by_hand = False
        if stamp is not None:
            by_hand = math.dist(xy, (stamp.get("x", 0.0), stamp.get("y", 0.0))) > MOVED \
                or abs(2 * half_a - stamp.get("w", 0.0)) > 1e-3 or abs(2 * half_b - stamp.get("d", 0.0)) > 1e-3 \
                or abs(base - stamp.get("base", base)) > MOVED
            out.made.append(Made(obj.id, "column", stamp["id"], locked, by_hand))
        if stamp is None or locked or by_hand:
            k = index.get(obj.storey)
            if k is None:                               # (in a storey not read: where its foot is)
                k = next((i for i, s in enumerate(out.storeys) if abs(s.level - base) < 0.3), None)
            if k is not None:
                why = "existing" if stamp is None else ("locked" if locked else "by_hand")
                out.standing.append(bd.Standing(obj.id, xy, k, (float(x_dir[0]), float(x_dir[1])), why))
    return out


# ---------------------------------------------------------------- the plan: what would be made, kept, taken away

@dataclass
class Plan:
    strategy: object
    layout: object
    read: object
    columns: list = field(default_factory=list)         # [(ident, lay.Column, stamp dict)] to make
    beams: list = field(default_factory=list)           # [(ident, lay.Beam)] to make
    kept: dict = field(default_factory=dict)            # (stack, storey) -> the column that is there (GlobalId)
    kept_beams: int = 0
    remove: list = field(default_factory=list)          # GlobalIds
    column_spec: object = None
    beam_spec: object = None
    slab_spec: object = None
    slabs: list = field(default_factory=list)           # (0.693) [(ident, level, outline, holes, stamp)] to make
    kept_slabs: int = 0
    slab_areas: list = field(default_factory=list)      # [(storey index, area)] of every slab wanted
    slab_voids: list = field(default_factory=list)      # (0.694) [(storey index, void key)]: what they are opened for
    slabs_standing: int = 0     # the slabs wanted that the architect's own stand for

    @property
    def idle(self):
        return not (self.columns or self.beams or self.slabs or self.remove)


def _column_ident(storey, column, spec, base, height):
    return "c|{}|{:.3f}|{:.3f}|{}|{:.3f},{:.3f}|{:.3f}|{:.3f}".format(
        storey, column.at[0], column.at[1], spec.key, column.x_dir[0], column.x_dir[1], base, height) \
        + ("|t" if column.on_beam else "")              # (0.692: it starts on a transfer beam — told in its mark)


def _leaves(box, point, way):
    """How far from `point` along `way` (plan, unit) one is out of a column's box (ifc.column_box): 0 when the
    point is not in it."""
    centre, x, (half_x, half_y) = box[0], box[1], box[2]
    p = np.asarray(point, dtype=float) - np.asarray(centre, dtype=float)
    y = np.array((-x[1], x[0]))
    out = math.inf
    for axis, half in ((np.asarray(x, dtype=float), half_x), (y, half_y)):
        at, speed = float(p @ axis), float(np.asarray(way, dtype=float) @ axis)
        if abs(at) > half + 1e-9:
            return 0.0
        if abs(speed) > 1e-9:
            out = min(out, ((half if speed > 0 else -half) - at) / speed)
    return 0.0 if out is math.inf else max(0.0, out)


def beam_ends(ifc, a, b, p0, p1):
    """(start, end, top) of a beam from column a to column b along the line p0 -> p1 (the wall's axis, through
    both): from face to face, its top at the lower of their tops. None: no room for one."""
    box_a, box_b = ifc.column_box(a), ifc.column_box(b)
    p0, p1 = np.asarray(p0, dtype=float), np.asarray(p1, dtype=float)
    span = float(np.linalg.norm(p1 - p0))
    if span < 1e-6:
        return None
    way = (p1 - p0) / span
    start, end = p0 + way * _leaves(box_a, p0, way), p1 - way * _leaves(box_b, p1, -way)
    if float((end - start) @ way) < 0.1:
        return None
    top = min(box_a[4], box_b[4])
    return np.array((start[0], start[1], top)), np.array((end[0], end[1], top)), top


def _beam_ident(storey, a, b, spec, transfer=False):
    first, second = sorted((a, b))
    return "b|{}|{:.3f},{:.3f}|{:.3f},{:.3f}|{}".format(storey, first[0], first[1], second[0], second[1], spec.key) \
        + ("|t" if transfer else "")                    # (0.692: a transfer beam)


def _slab_ident(storey, level, spec, outline, holes):
    shape = hashlib.md5(repr((outline, holes)).encode("ascii")).hexdigest()[:12]
    return "s|{}|{:.3f}|{}|{}".format(storey, level, spec.key, shape)


def _plan_slabs(out, there, layout):
    """(0.693) The slabs to make, to keep, to take away: where a slab of the architect's is at that level over
    most of the slab wanted, his stands and none is made; where his covers a part (a balcony), the rest is made."""
    own = {m.ident: m for m in there.made if m.kind == "slab" and not m.locked and not m.by_hand}
    wanted = set()
    for slab in layout.slabs:
        storey = there.storeys[slab.storey]
        whole = Polygon(slab.outline, slab.holes)
        near = [filled for _g, bottom, top, filled in there.slabs
                if bottom - SAME_LEVEL <= slab.level <= top + SAME_LEVEL and filled.intersects(whole)]
        if any(filled.intersection(whole).area > COVERS * whole.area for filled in near):
            out.slabs_standing += 1
            continue
        pieces = lay.slab_outlines(whole.difference(unary_union(near))) if near \
            else [(slab.outline, slab.holes, slab.area)]
        if pieces:
            out.slab_voids += [(slab.storey, key) for key in slab.voids]
        for outline, holes, area in pieces:
            ident = _slab_ident(storey.key, slab.level, out.slab_spec, outline, holes)
            wanted.add(ident)
            out.slab_areas.append((slab.storey, round(float(area), 2)))
            if ident in own:
                out.kept_slabs += 1
                continue
            stamp = {"id": ident, "state": STATES[0], "area": round(float(Polygon(outline, holes).area), 3),
                     "t": float(out.slab_spec.thickness), "top": slab.level,
                     "x": min(p[0] for p in outline), "y": min(p[1] for p in outline), "roof": slab.roof}
            out.slabs.append((ident, slab.level, outline, holes, stamp))
    out.remove += [m.guid for ident, m in sorted(own.items()) if ident not in wanted]


def plan(doc, found=None):
    """What generating the structure would do now, with the project's strategy (or `found`: settings)."""
    found = found or settings(doc)
    column_spec = spec_of(found.get("column"), "column") or spec_of(st.COLUMN, "column")
    beam_spec = spec_of(found.get("beam"), "beam") or spec_of(st.BEAM, "beam")
    strategy = st.with_sections(strategy_of(found), column_spec.key, beam_spec.key)
    slab_spec = slab_spec_of(found.get("slab")) or slab_spec_of(st.SLAB)
    mode = found.get("slabs") if found.get("slabs") in st.SLABS else st.SLABS[0]
    there = read(doc)
    layout = lay.generate(there.storeys, strategy, tuple(float(v) for v in column_spec.profile), there.standing,
                          edge=float(min(beam_spec.profile)) / 2, slabs=mode if slab_spec is not None else "none",
                          voids=there.voids)
    out = Plan(strategy, layout, there, column_spec=column_spec, beam_spec=beam_spec, slab_spec=slab_spec)
    own = {m.ident: m for m in there.made if m.kind == "column" and not m.locked and not m.by_hand}
    place = {}                                          # (stack, storey) -> its middle
    wanted = set()
    for column in layout.columns:
        storey = there.storeys[column.storey]
        ident = _column_ident(storey.key, column, column_spec, storey.level, storey.height)
        place[(column.stack, column.storey)] = column.at
        wanted.add(ident)
        if ident in own:
            out.kept[(column.stack, column.storey)] = own[ident].guid
        else:
            stamp = {"id": ident, "x": column.at[0], "y": column.at[1], "base": round(storey.level, 4),
                     "w": float(column_spec.profile[0]), "d": float(column_spec.profile[1]),
                     "state": STATES[0], "why": column.why}
            if column.on_beam:
                stamp["born"] = "beam"
            out.columns.append((ident, column, stamp))
    out.remove += [m.guid for ident, m in sorted(own.items()) if ident not in wanted]
    standing = {s.key: s.xy for s in there.standing}
    own_beams = {m.ident: m for m in there.made if m.kind == "beam"}
    wanted = set()
    for beam in layout.beams:
        ends = [place.get((ref[1], beam.storey)) if ref[0] == "new" else standing.get(ref[1])
                for ref in (beam.a, beam.b)]
        if None in ends:
            continue
        ident = _beam_ident(there.storeys[beam.storey].key, ends[0], ends[1], beam_spec, bool(beam.carries))
        wanted.add(ident)
        made_new = any(ref[0] == "new" and (ref[1], beam.storey) not in out.kept for ref in (beam.a, beam.b))
        if ident in own_beams and not made_new:
            out.kept_beams += 1
        else:
            if ident in own_beams and not own_beams[ident].locked:      # (its column is made again: so is it)
                out.remove.append(own_beams[ident].guid)
            elif ident in own_beams:
                out.kept_beams += 1
                continue
            out.beams.append((ident, beam))
    out.remove += [m.guid for ident, m in sorted(own_beams.items())
                   if ident not in wanted and not m.locked and m.guid not in out.remove]
    _plan_slabs(out, there, layout)
    return out


def apply(doc, found, values, label):
    """A plan made in the project, in one undo step (none when there is nothing to do and the strategy is the
    project's already): (columns made, beams made, removed, slabs made). values: the settings to keep with it."""
    from .document import IfcCommand
    now = settings(doc)
    after = dict(now, **values)
    if not found.idle:
        after["state"] = STATES[0]
        run = {"intent": found.strategy.intent, "context": found.strategy.context, "span": found.strategy.span,
               "columns": len(found.layout.columns), "beams": len(found.layout.beams),
               "slabs": len(found.slab_areas),
               "errors": sum(1 for c in found.layout.conflicts if c.level == "error"), "state": STATES[0]}
        after["history"] = (list(now.get("history") or []) + [run])[-HISTORY:]
    if found.idle and after == now:
        return [], [], [], []
    language = lang()
    storeys = found.read.storeys
    remove = list(dict.fromkeys(found.remove))
    across = found.column_spec.profile[0] < found.column_spec.profile[1]     # (its longer side is its section's y)

    def action(ifc):
        if remove:
            ifc.remove(list(remove))
        guids = dict(found.kept)
        columns, beams = [], []
        for ident, column, stamp in found.columns:
            storey = storeys[column.storey]
            name = "{} {}".format(t("struct.column_on_beam" if column.on_beam else "elem.column"),
                                  ifc.count("IfcColumn") + 1)
            dx, dy = column.x_dir
            e = ifc.add_column(found.column_spec, np.array((column.at[0], column.at[1], storey.level)),
                               storey.height, name, language, storey=storey.key,
                               x_dir=(dy, -dx, 0.0) if across else (dx, dy, 0.0))
            ifc._set_params(e, {STAMP: json.dumps(stamp, sort_keys=True)})
            guids[(column.stack, column.storey)] = e.GlobalId
            columns.append(e.GlobalId)
        for ident, beam in found.beams:
            a, b = [guids.get((ref[1], beam.storey)) if ref[0] == "new" else ref[1] for ref in (beam.a, beam.b)]
            if a is None or b is None or ifc.by_guid(a) is None or ifc.by_guid(b) is None:
                continue
            ends = beam_ends(ifc, a, b, beam.p0, beam.p1)
            if ends is None:
                continue
            name = "{} {}".format(t("struct.transfer_beam" if beam.carries else "elem.beam"),
                                  ifc.count("IfcBeam") + 1)
            e = ifc.add_beam(found.beam_spec, ends[0], ends[1], ends[2], name, language,
                             storey=storeys[beam.storey].key)
            ifc.tie_beam(e.GlobalId, a, b)
            stamp = {"id": ident, "state": STATES[0]}
            if beam.carries:
                stamp["transfer"] = len(beam.carries)
            ifc._set_params(e, {STAMP: json.dumps(stamp, sort_keys=True)})
            beams.append(e.GlobalId)
        slabs = []
        for ident, level, outline, holes, stamp in found.slabs:      # (0.693: the floor of the storey at `level`)
            name = "{} {}".format(t("elem.slab"), ifc.count("IfcSlab") + 1)
            e = ifc.add_slab_outline(found.slab_spec, [tuple(p) for p in outline],
                                     level - float(found.slab_spec.thickness), name, language,
                                     holes=[[tuple(p) for p in h] for h in holes])
            ifc._set_params(e, {STAMP: json.dumps(stamp, sort_keys=True)})
            slabs.append(e.GlobalId)
        if after != now:
            _write_settings(ifc, after)
        return columns, beams, slabs

    columns, beams, slabs = doc.execute(IfcCommand(label, action)).result or ([], [], [])
    return list(columns), list(beams), remove, list(slabs)


def clear(doc, label, everything=False):
    """What AutoStructure made taken away — what the architect locked or changed by hand stays (everything: those
    too). One undo step; nothing to take: none. Returns (removed, kept locked, kept by hand)."""
    from .document import IfcCommand
    there = read(doc)
    remove = [m.guid for m in there.made if everything or not (m.locked or m.by_hand)]
    locked = sum(1 for m in there.made if m.locked and not everything)
    by_hand = sum(1 for m in there.made if m.by_hand and not m.locked and not everything)
    now = settings(doc)
    after = dict(now, state="" if not (locked or by_hand) else now.get("state", ""))
    if not remove and after == now:
        return [], locked, by_hand

    def action(ifc):
        if remove:
            ifc.remove(list(remove))
        if after != now:
            _write_settings(ifc, after)

    doc.execute(IfcCommand(label, action))
    return remove, locked, by_hand


def set_locked(doc, guids, on, label):
    """Columns and beams AutoStructure made locked or unlocked, in one undo step. Those changed."""
    from .document import IfcCommand
    change = []
    for guid in guids:
        e = doc.ifc.by_guid(guid)
        if e is not None and stamp_of(doc.ifc, e) is not None and bool(doc.ifc._params(e).get(LOCK)) != bool(on):
            change.append(guid)
    if not change:
        return []

    def action(ifc):
        for guid in change:
            ifc._set_params(ifc.by_guid(guid), {LOCK: "1" if on else ""})

    doc.execute(IfcCommand(label, action, touched=list(change), plan=False))
    return change


def set_zone(doc, rooms, kind, label):
    """Rooms closed to columns standing free ("forbidden"), opened to them ("allowed"), or back to what their use
    says (""). One undo step. Those changed."""
    from .document import IfcCommand
    change = []
    for guid in rooms:
        e = doc.ifc.by_guid(guid)
        if e is not None and e.is_a("IfcSpace") and str(doc.ifc._params(e).get(ZONE) or "") != kind:
            change.append(guid)
    if not change:
        return []

    def action(ifc):
        for guid in change:
            ifc._set_params(ifc.by_guid(guid), {ZONE: kind})

    doc.execute(IfcCommand(label, action, touched=list(change), plan=False))
    return change


# ---------------------------------------------------------------- the structure as it is: one column over another

def continuity(doc):
    """[ct.Found] of every column of the project — whoever made it — with nothing, or nothing in place, under it:
    a column, or a wall marked load-bearing; (0.692) one that starts on a beam is told as that."""
    columns, walls, beams = [], [], []
    guids = []
    for obj in doc.objects.values():
        if not obj.is_bim:
            continue
        if obj.ifc_class == "IfcColumn" and doc.ifc.kind_of(obj.id) == "column":
            try:
                centre, _x, _half, base, top = doc.ifc.column_box(obj.id)
            except (KeyError, TypeError, ValueError, AttributeError, IndexError):
                continue
            columns.append(ct.Standing(obj.id, (float(centre[0]), float(centre[1])), float(base), float(top)))
        elif obj.ifc_class in ("IfcWall", "IfcWallStandardCase") and doc.ifc.kind_of(obj.id) == "wall":
            guids.append(obj.id)
        elif obj.ifc_class == "IfcBeam":
            try:
                start, end, top, width, _height = doc.ifc.beam_params(obj.id)
            except (KeyError, TypeError, ValueError, AttributeError, IndexError):
                continue
            beams.append(ct.Bar(obj.id, (float(start[0]), float(start[1])), (float(end[0]), float(end[1])),
                                float(width), float(top)))
    bearing = doc.ifc.property_values(sorted(guids), ("pset", "Pset_WallCommon", "LoadBearing")) if guids else {}
    for guid in sorted(guids):
        if bearing.get(guid) is not True:
            continue
        a, b, thickness = doc.ifc.wall_axis(guid)
        _length, height, _t = doc.ifc.wall_params(guid)
        walls.append(ct.Under((float(a[0]), float(a[1])), (float(b[0]), float(b[1])), float(thickness),
                              float(a[2]), float(a[2]) + float(height), True))
    return ct.check(columns, walls, beams), len(columns)
