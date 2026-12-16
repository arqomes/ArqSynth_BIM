"""(0.713) AutoVisualSchedule — visual and informative maps of components (docs/ARQSYNTH_AUTOVISUALSCHEDULE.md).

The model's side of core/visual: which pieces a map takes (a query: a category, the rooms' uses, storeys, rooms, the
elements chosen, words, a material), each one read — its frame and real measures, its material, its storey and room,
its properties with where each came from —, equal ones grouped and coded, and a map made of them: a ficha a group
(a sheet: its perspective, its shaded picture, its plan and front elevation dimensioned, its location plan, its
table) and the collective table, on sheets of the project. Everything drawn is made again from the model each time
it is shown (the views are views, nothing written to the IFC but the map's state).

The state (codes, the architect's values, the faces chosen as fronts, the maps and their issued revisions) is JSON in
the IfcBuilding (ArqSynth_Parametros «MapasVisuais»), changed by one undo step — as AutoDetails' (model/techdoc)."""

import copy
import datetime
import hashlib
import json
import math
import os
import re
from dataclasses import dataclass, field

import numpy as np

from ..core.visual import categories as cats
from ..core.visual import codes as codes_core
from ..core.visual import fields as fl
from ..core.visual import geometry as geo
from ..core.visual import signature as sg
from ..i18n import decimal_sep, lang, t
from .kept import Kept

STAMP = "MapasVisuais"
KIND_VIEW = "visual_view"           # a sheet view: ref «<map>|<code>|<view>»
KIND_CARD = "visual_card"           # a sheet view: a ficha's table — ref «<map>|<code>»
KIND_SUMMARY = "visual_summary"     # a sheet view: a map's collective table — ref «<map>|<page>»
KIND_GALLERY = "visual_gallery"     # (0.718) a sheet view: the map's pieces with their pictures — «<map>|<page>|<mode>»
KIND_MODEL = "visual_model"         # (0.720) a sheet view: what a ficha's model writes round its views — «<map>|<code>»
KINDS = (KIND_VIEW, KIND_CARD, KIND_SUMMARY, KIND_GALLERY, KIND_MODEL)
SEP = "|"
# what is never a component of a map: the building's own fabric and the spatial structure
SKIP = ("IfcWall", "IfcWallStandardCase", "IfcSlab", "IfcRoof", "IfcSpace", "IfcOpeningElement", "IfcSite",
        "IfcBuilding", "IfcBuildingStorey", "IfcAnnotation", "IfcGrid", "IfcVirtualElement", "IfcFooting",
        "IfcCurtainWall", "IfcBuildingElementProxy__terrain", "IfcGeographicElement__terrain", "IfcPile",
        "IfcReinforcingBar", "IfcReinforcingMesh", "IfcTendon", "IfcDistributionPort", "IfcPipeSegment",
        "IfcPipeFitting", "IfcDuctSegment", "IfcDuctFitting", "IfcCableSegment", "IfcCableCarrierSegment")
INSTALL_TOP = ("bancada",)          # categories whose installation height is their top (a worktop at 0,90)
IN_ROOM = 0.30                      # a piece is in the room holding this much of its plan (else: the one at its middle)
WALL_REACH = 0.30                   # m: (0.715) a door's or window's room: the one most within this of it
ALIGNED = math.cos(math.radians(1.0))
ISO_EYE = (0.7, 1.0, 0.8)           # the perspective's eye: to its right, in front, above (the frame's x, −y, z)
HIGHLIGHT = "#e8590c"               # its location plan: the piece filled
DIM_ROW = 0.12                      # m between rows of dimensions (at 1:20, 6 mm)
VIEW_SCALE = 20                     # the scale their texts' room is counted at
SUMMARY_ROWS = 24                   # rows of the collective table a sheet
IMAGE_PX = 900                      # the shaded picture's longer side, pixels
PURPOSE_LEVEL = fl.PURPOSES
DEFAULT_PURPOSE = "technical"
PAPERS = ("A4", "A3", "A2")

ROOMS = Kept()
READ = Kept()


# ---------------------------------------------------------------- state

def _building(ifc):
    found = ifc.file.by_type("IfcBuilding")
    return found[0] if found else None


def _empty():
    return {"version": 1, "codes": {}, "manual": {}, "front": {}, "maps": {}, "reserved": [],
            "notes": list(fl.DEFAULT_NOTES)}


def state(doc):
    """{"codes" {guid: code}, "manual" {code: {field: text}}, "front" {guid: quarter}, "maps" {key: map},
    "reserved" [codes once given], "notes" [the observations in use]}."""
    out = _empty()
    building = _building(doc.ifc) if getattr(doc, "ifc", None) is not None else None
    raw = doc.ifc._params(building).get(STAMP) if building is not None else None
    if raw:
        try:
            found = json.loads(raw)
        except (TypeError, ValueError):
            found = None
        if isinstance(found, dict):
            out.update({k: v for k, v in found.items() if k in out})
    return out


def write_state(doc, after, label):
    """The maps' state changed: one undo step (none when it is the same). Returns whether it changed."""
    from .document import IfcCommand
    after = json.loads(json.dumps(after, ensure_ascii=False, default=list))   # (as it is kept: tuples are lists)
    if after == state(doc):
        return False
    text = json.dumps(after, sort_keys=True, ensure_ascii=False)

    def change(ifc):
        building = _building(ifc)
        if building is None:
            raise ValueError("no building")
        ifc._set_params(building, {STAMP: text})
    doc.execute(IfcCommand(label, change, plan=False))
    return True


# ---------------------------------------------------------------- rooms

def _rooms(doc):
    """[(guid, storey, Polygon, info, use)] of the project's rooms (the program's uses: «sanitario», «cozinha»…)."""
    found = ROOMS.get(doc)
    if found is not Kept.MISS:
        return found
    from shapely.geometry import Polygon
    out = []
    try:
        infos = doc.ifc.spaces()
    except (AttributeError, RuntimeError):
        infos = []
    uses = {}
    if infos:
        try:
            from ..verify import reader
            from . import program_rules
            uses = program_rules.room_uses(doc, reader.read(doc))
        except Exception:                               # noqa: BLE001 (no uses: the rooms by name only)
            uses = {}
    for info in infos:
        if len(info.get("outline") or ()) < 3:
            continue
        poly = Polygon(info["outline"], [h for h in info.get("holes") or () if len(h) >= 3]).buffer(0)
        if poly.is_empty:
            continue
        out.append((info["guid"], info.get("storey"), poly, info, uses.get(info["guid"]) or ""))
    return ROOMS.put(doc, out)


def room_name(info):
    return " ".join(x for x in (info.get("number") or "", info.get("name") or "") if x) or "?"


# ---------------------------------------------------------------- one component read

@dataclass
class Component:
    guid: str
    name: str
    ifc_class: str
    category: str
    type_name: str
    storey: str
    storey_name: str
    level: float
    room: str
    room_info: dict
    room_use: str
    measure: object                 # geometry.Measure
    materials: list
    values: dict = field(default_factory=dict)
    piece: object = None            # signature.Piece
    front_auto: int = 0             # the quarter the program chose
    own_frame: bool = False         # its frame from its own placement
    footprint: object = None        # its plan (shapely, world)
    cabinet: object = None          # (0.714) a cabinet of the program's: core.cabinets.Cabinet
    loose: dict = None              # (0.716) a loose piece's: {piece, width, depth, height}
    opening: dict = None            # (0.715) a door's / window's: {"kind", "type", "design", "width", "height",
    #                                 "sill" (its type's parameter, None), "mark"}
    base_z: float = 0.0             # (0.714) its placement's height (a cabinet's panels are over it)
    front_user: int = 0             # the architect's turn of its front
    railing: dict = None            # (0.717) a railing of the program's: {path (world), local, rtype, height, closed,
    #                                 extend, parts (core.railing_types.parts, its own frame), length}
    steel: dict = None              # (0.717) a steel piece: {"piece" (IfcModel.steel_pieces' dict), "mark"}
    fastener: str = ""              # (0.717) a connection's bolt or anchor: its name without its number («Parafuso M20»)


def _type_name(e):
    import ifcopenshell.util.element
    tp = ifcopenshell.util.element.get_type(e)
    return str(getattr(tp, "Name", None) or "") if tp is not None else ""


def _manufacturer(e):
    import ifcopenshell.util.element
    psets = ifcopenshell.util.element.get_psets(e)
    info = psets.get("Pset_ManufacturerTypeInformation") or {}
    occ = psets.get("Pset_ManufacturerOccurrence") or {}
    return (str(info.get("Manufacturer") or occ.get("Manufacturer") or "").strip(),
            str(info.get("ModelReference") or info.get("ModelLabel") or info.get("ArticleNumber") or "").strip())


def _density(materials):
    """(density kg/m³, its catalogue entry) of a piece of ONE material — (0.715) a piece of several (a window: its
    frame and its glass) has no one density: its weight is not known from its volume, (None, None)."""
    from ..ifc import catalog
    if len(materials) != 1:
        return None, None
    for name in materials:
        spec = catalog.material_by_name(name)
        if spec is not None and getattr(spec, "density", None):
            return float(spec.density), spec
    return None, None


def documentable(doc, obj):
    return bool(getattr(obj, "is_bim", False)) and getattr(obj, "mesh", None) is not None \
        and obj.ifc_class not in SKIP and len(obj.mesh.tris) > 0


def read(doc, guid, front=None):
    """The Component of an element (its GlobalId), or None (not there, nothing drawn). front: the architect's turn of
    its front (quarters; None: the map state's)."""
    obj = doc.get(guid) if hasattr(doc, "get") else None
    if obj is None or not documentable(doc, obj):
        return None
    e = doc.ifc.by_guid(guid)
    if e is None:
        return None
    stamp = doc.ifc.kind_of(guid) or ""
    try:
        own = doc.ifc._params(e)
    except Exception:                                   # noqa: BLE001
        own = {}
    type_name = _type_name(e)
    words = " ".join(str(w) for w in (obj.name, type_name, getattr(e, "ObjectType", None) or "") if w)
    category = cats.classify(obj.ifc_class, stamp if isinstance(stamp, str) else "",
                             getattr(e, "PredefinedType", None) or "", words)
    steel_piece = _steel(doc).get(guid) if stamp in ("column", "beam", "steel_member", "steel_part") else None
    if steel_piece is not None:                         # (0.717) a column or beam of a steel section: metalwork
        category = "estrutura_metalica"
    mesh = obj.mesh
    plan = geo.footprint(mesh.verts, mesh.tris)
    main = geo._main_part(plan)
    axis = geo.rectangle_axis(main) if main is not None else None
    x_dir, own_frame = None, False
    try:
        m = doc.ifc.placement(guid)
        px = np.asarray(m[:3, 0], dtype=float)
    except Exception:                                   # noqa: BLE001
        px = None
    own_placement = stamp not in ("worktop", "railing") and steel_piece is None     # (0.717: a railing's placement
    #                                    is only where its path starts; a steel piece's turns with its section)
    if px is not None and abs(px[2]) < 1e-6 and np.linalg.norm(px[:2]) > 1e-9 and own_placement:
        p2 = px[:2] / np.linalg.norm(px[:2])
        if axis is None or abs(float(p2 @ axis)) > ALIGNED or abs(float(p2[0] * axis[1] - p2[1] * axis[0])) > \
                ALIGNED:
            # its back to the wall: a cabinet's, a fixture's placement looks out of the wall (+y its front) — (0.716)
            # a loose piece's looks towards its back (+y its back): its frame the other way round
            x_dir, own_frame = (p2 if stamp == "loose" else -p2), True
    storey = getattr(obj, "storey", None) or ""
    levels = {g: (n, z) for g, n, z in doc.storeys()}
    storey_name, level = levels.get(storey, ("", float(mesh.bounds()[0][2])))
    # its room: the one holding most of its plan, on its storey
    room, room_info, room_use = "", {}, ""
    best = 0.0
    walls = None
    if main is not None:
        for rguid, rstorey, poly, info, use in _rooms(doc):
            if storey and rstorey and rstorey != storey:
                continue
            share = poly.intersection(plan).area / max(plan.area, 1e-9)
            if share > best:
                best, room, room_info, room_use, walls = share, rguid, info, use, poly
        if best < IN_ROOM:
            centre = main.representative_point()
            hit = next(((g, i, u, p) for g, s, p, i, u in _rooms(doc)
                        if (not storey or not s or s == storey) and p.contains(centre)), None)
            if hit is not None:
                room, room_info, room_use, walls = hit
            elif obj.ifc_class in ("IfcDoor", "IfcWindow"):    # (0.715) in its wall: the room beside it
                near, most = plan.buffer(WALL_REACH), 0.0
                for rguid, rstorey, poly, info, use in _rooms(doc):
                    if storey and rstorey and rstorey != storey:
                        continue
                    share = poly.intersection(near).area
                    if share > most:
                        most, room, room_info, room_use, walls = share, rguid, info, use, poly
            elif best <= 0.0:
                room, room_info, room_use, walls = "", {}, "", None
    frame = geo.make_frame(mesh.verts, x_dir if x_dir is not None else axis)
    auto = 0 if own_frame else geo.front_quarter_from_walls(frame, walls.exterior if walls is not None else None)
    if front is None:
        front = int((state(doc).get("front") or {}).get(guid, 0))
    measure = geo.measure(mesh.verts, mesh.tris, x_dir if x_dir is not None else axis, (auto + int(front)) % 4)
    materials = list(dict.fromkeys(doc.ifc.material_names(guid) or ()))
    c = Component(guid, obj.name or "", obj.ifc_class, category, type_name, storey, storey_name, float(level), room,
                  room_info, room_use, measure, materials, front_auto=auto, own_frame=own_frame, footprint=plan,
                  front_user=int(front) % 4)
    extra = ""
    if stamp == "cabinet":                              # (0.714) a cabinet of the program's: its parameters
        try:
            c.cabinet = doc.ifc.cabinet_params(guid)
            c.base_z = float(doc.ifc.placement(guid)[2, 3])
        except Exception:                               # noqa: BLE001 (not readable: by its geometry only)
            c.cabinet = None
        if c.cabinet is not None:
            import dataclasses
            extra = repr(sorted((k, round(v, 4) if isinstance(v, float) else v)
                                for k, v in dataclasses.asdict(c.cabinet).items()))
    elif stamp == "loose":                              # (0.716) a loose piece of the program's: its parameters
        try:
            c.loose = doc.ifc.loose_params(guid)
        except Exception:                               # noqa: BLE001
            c.loose = None
        if c.loose is not None:
            extra = repr((c.loose["piece"],) + tuple(round(c.loose[k], 3) for k in ("width", "depth", "height")))
    elif obj.ifc_class in ("IfcDoor", "IfcWindow"):     # (0.715) a door or a window: its type's design and size
        c.opening = _opening_of(doc, e)
        if c.opening is not None:
            extra = repr((c.opening["type"], round(c.opening["width"], 3), round(c.opening["height"], 3),
                          repr(c.opening["design"])))
    identity, mirror = "", ""
    if stamp == "railing":                              # (0.717) a railing: its type, its height, its path
        c.railing = _railing_of(doc, guid)
        if c.railing is not None:
            identity, mirror = _railing_identity(c.railing)
    elif steel_piece is not None:                       # (0.717) a steel piece: what its mark is given by
        c.steel = steel_piece
        identity = repr((steel_piece["piece"]["prefix"], steel_piece["piece"]["signature"]))
    elif obj.ifc_class == "IfcMechanicalFastener":      # (0.717) a bolt, an anchor: its name, its kind, its length
        c.fastener = re.sub(r"\s+\d+$", "", str(obj.name or "")).strip()
        identity = repr(("fastener", c.fastener, str(getattr(e, "PredefinedType", None) or ""),
                         sorted(int(round(s / 0.005)) for s in measure.sizes)))
    c.values = _values(doc, c, e, own)
    L, D, H = measure.sizes
    c.piece = sg.Piece(guid, category, type_name, measure.outline, [k.ring for k in measure.cutouts], L, D, H,
                       " + ".join(materials), extra=extra, identity=identity, mirror_identity=mirror)
    return c


STEEL = Kept()


def _steel(doc):
    """(0.717) {guid: {"piece", "mark"}} of the model's steel pieces (IfcModel.steel_pieces), with the mark each has —
    or would get (core/steel_marks.assign: kept where it can be) —, read once a revision."""
    found = STEEL.get(doc)
    if found is Kept.MISS:
        try:
            marks, pieces = doc.ifc.steel_marks()
        except Exception:                               # noqa: BLE001 (no steel the program can read)
            marks, pieces = {}, []
        found = STEEL.put(doc, {p["guid"]: {"piece": p, "mark": marks.get(p["guid"], "")} for p in pieces})
    return found


def _railing_of(doc, guid):
    """(0.717) A railing's own parameters and its pieces (core.railing_types.parts — the ones its body is made of), or
    None when it cannot be read."""
    from ..core import railing_types as core_rail
    try:
        p = doc.ifc.railing_params(guid)
    except Exception:                                   # noqa: BLE001
        return None
    if len(p["local"]) < 2:
        return None
    pts = [np.asarray(q, dtype=float) for q in p["local"]]
    ring = pts + pts[:1] if p["closed"] else pts
    length = sum(float(np.linalg.norm(b - a)) for a, b in zip(ring, ring[1:]))
    parts = core_rail.parts(pts, p["rtype"], p["height"], p["closed"], p["extend"])
    try:
        matrix = np.asarray(doc.ifc._placement_si(doc.ifc.by_guid(guid)), dtype=float)
    except Exception:                                   # noqa: BLE001
        matrix = np.eye(4)
        matrix[:3, 3] = np.asarray(p["path"][0], dtype=float) - pts[0]
    return dict(p, parts=parts, length=length, matrix=matrix)


def _railing_runs(points, closed):
    """(runs, rises, turns) along a path: each stretch's run in plan and rise (m, 5 mm), each corner's turn (degrees,
    left positive, to half a degree)."""
    pts = [np.asarray(q, dtype=float) for q in points]
    if closed:
        pts = pts + pts[:1]
    legs = [(a, b) for a, b in zip(pts, pts[1:]) if float(np.linalg.norm((b - a)[:2])) > 1e-6]
    runs = [int(round(float(np.linalg.norm((b - a)[:2])) / 0.005)) for a, b in legs]
    rises = [int(round(float(b[2] - a[2]) / 0.005)) for a, b in legs]
    turns = []
    corners = list(zip(legs, legs[1:])) + ([(legs[-1], legs[0])] if closed and len(legs) > 2 else [])
    for (a, b), (c, d) in corners:
        u, w = (b - a)[:2], (d - c)[:2]
        ang = math.degrees(math.atan2(float(u[0] * w[1] - u[1] * w[0]), float(u @ w)))
        turns.append(int(round(ang * 2)))
    return runs, rises, turns


def _railing_identity(r):
    """(0.717) A railing's identity and its mirror image's: its type and height, its path's runs, rises and turns —
    the same walked from either end (its handrail's side and its extensions going with it), round a closed one from
    any corner; mirrored: its turns the other way, its handrail on the other side."""
    rt = r["rtype"]
    runs, rises, turns = _railing_runs(r["local"], r["closed"])
    side = rt.hand_side if rt.hand else ""
    other = {"left": "right", "right": "left"}
    ext = tuple(int(round(e / 0.005)) for e in r["extend"])
    head = (rt.key, int(round(r["height"] / 0.005)), bool(r["closed"]))

    def ways(runs, rises, turns, side, ext):
        out = [(runs, rises, turns, side, ext),
               (runs[::-1], [-x for x in rises[::-1]], [-x for x in turns[::-1]], other.get(side, side), ext[::-1])]
        if r["closed"]:                                 # (round from any corner)
            more = []
            for rn, rs, tn, sd, ex in out:
                for k in range(len(rn)):
                    more.append((rn[k:] + rn[:k], rs[k:] + rs[:k], tn[k:] + tn[:k], sd, ex))
            out = more
        return min(repr(head + tuple(map(tuple, w[:3])) + w[3:]) for w in out)

    own = ways(runs, rises, turns, side, ext)
    mirror = ways(runs, rises, [-x for x in turns], other.get(side, side), ext)
    return own, (mirror if mirror != own else "")


def _opening_of(doc, e):
    """(0.715) A door's or window's own design and size (as the mapa de vãos reads its type — its own type: a
    right-hand door drawn right-handed), its mark, its type's sill; None when it cannot be read."""
    import ifcopenshell.util.element
    try:
        type_ = ifcopenshell.util.element.get_type(e)
        design = doc.ifc.opening_design(e)
        s = doc.ifc.unit_scale
        if e.OverallWidth and e.OverallHeight:
            width, height = float(e.OverallWidth) * s, float(e.OverallHeight) * s
        elif type_ is not None:
            width, height = doc.ifc._opening_type_size(type_)
        else:
            return None
        params = doc.ifc._type_params(type_) if type_ is not None else {}
    except Exception:                                   # noqa: BLE001 (one not made as the program makes them)
        return None
    sill = params.get("Peitoril")
    return {"kind": "door" if e.is_a("IfcDoor") else "window", "type": str(getattr(type_, "Name", "") or ""),
            "design": design, "width": float(width), "height": float(height),
            "sill": float(sill) if sill is not None else None, "mark": str(e.Tag or "")}


def _opening_ways(design):
    """«batente + basculante» — how its leaves open, as the mapa de vãos says it."""
    from .openings_map import SHORT
    ways = list(dict.fromkeys(SHORT.get(cell.operation, "fixed") for row in design.rows for cell in row.cells))
    return " + ".join(t("omap.op." + w) for w in ways)


def _opening_values(doc, c, e, v):
    """(0.715) What a door or window says of itself — origin «modelo»: its mark (P1, J1), its type, its opening's
    width and height, how it opens; a window's sill (its type's parameter, else where it stands)."""
    o = c.opening
    v["mark"] = fl.known(o["mark"], "model")
    v["type"] = fl.known(o["type"], "model")
    from ..ifc.joinery import base_name
    v["description"] = fl.known(base_name(o["type"]) or cats.name(c.category, lang()), "model")
    v["opening_size"] = fl.known((round(o["width"], 4), round(o["height"], 4)), "model", "m")
    v["operation"] = fl.known(_opening_ways(o["design"]), "model")
    if o["kind"] == "window":
        sill = o["sill"] if o["sill"] is not None else None
        v["sill"] = fl.known(round(sill, 4), "model", "m") if sill is not None else \
            fl.known(round(c.measure.frame.z0 - c.level, 4), "computed", "m")
        v["install_height"] = v["sill"]
    v["shape"] = fl.known(t("vis.shape.rectangular"), "computed")


def _cabinet_values(doc, c, e, v):
    """(0.714) What a cabinet of the program's says of itself (its parameters: origin «modelo»): its module, its
    composition (doors, drawers, shelves, divisions, its handle), its panels and fittings (its own layout — the cut
    list's), its fronts' finish."""
    from ..core import cabinets as core_cab
    from ..ifc import catalog
    cab = c.cabinet
    v["type"] = fl.known(t("elem.cabinet." + cab.kind), "model")
    lay = core_cab.layout(cab)
    roles = {}
    for p in lay.panels:
        roles[p.role] = roles.get(p.role, 0) + 1
    words = []
    for role, key in (("door", "doors"), ("sliding_door", "sliding"), ("drawer", "drawers"),
                      ("inner_drawer", "inner_drawers"), ("shelf", "shelves"), ("division", "divisions"),
                      ("hanger", "hangers")):
        if roles.get(role):
            words.append(t("vis.comp." + key, n=roles[role]))
    if cab.fronts == "open":
        words.append(t("vis.comp.open"))
    if roles.get("handle"):
        words.append(t("vis.comp.handle." + cab.handle))
    v["composition"] = fl.known(", ".join(words), "model")
    # its description: its module and its fronts (its plan's shape says nothing of it — a recessed plinth)
    v["description"] = fl.known(", ".join([t("elem.cabinet." + cab.kind)] + words[:1]), "model")
    v["shape"] = fl.known(t("vis.shape.rectangular") if not cab.arm else t("vis.shape.L"), "model")
    v["thickness"] = fl.known(core_cab.BOARD, "model", "m")             # (its panels': the carcass's board)
    parts = ["{} {}".format(t("cut.role." + role).lower(), n) for role, n in roles.items()
             if role not in ("handle", "hanger", "track", "carousel")]
    v["parts"] = fl.known(", ".join(parts), "model")
    v["hardware"] = fl.known(", ".join("{} {}".format(t("cut.hw." + k), n) for k, n in sorted(lay.hardware.items())
                                       if n), "model")
    front = catalog.FRONT_MATERIALS.get(cab.finish) if cab.finish != "melamine" else "melamina"
    spec = catalog.MATERIALS.get(front) if front else None
    if spec is not None:
        v["finish"] = fl.known(t("vis.fronts_of", what=spec.name_pt if lang() == "pt" else spec.name_en), "model")


def _num(value, places=2):
    return "{:.{}f}".format(float(value), places).replace(".", decimal_sep())


def _values(doc, c, e, own):
    """{field: fields.Value} of one piece (the group's count and locations are the map's)."""
    m = c.measure
    L, D, H = m.sizes
    v = {}
    v["category"] = fl.known(cats.name(c.category, lang()), "computed")
    v["type"] = fl.known(c.type_name, "model")
    shape = t("vis.shape." + m.shape)
    v["description"] = fl.known("{} {}".format(cats.name(c.category, lang()), shape[:1].lower() + shape[1:]).strip()
                                if m.shape not in ("unknown",) else cats.name(c.category, lang()), "computed")
    ok = L > 1e-4 and D > 1e-4 and H > 1e-4
    v["sizes"] = fl.known((round(L, 4), round(D, 4), round(H, 4)) if ok else None, "computed", "m")
    v["shape"] = fl.known(shape, "computed")
    thick = own.get("Espessura") if c.category == "bancada" else None
    if thick:
        v["thickness"] = fl.known(round(float(thick), 4), "model", "m")
    elif c.category in ("bancada", "espelho", "vidro", "painel", "revestimento"):
        v["thickness"] = fl.known(round(H, 4) if ok else None, "computed", "m")
    else:
        v["thickness"] = fl.Value(None, "missing", "m")
    v["cutouts"] = fl.Value([(round(k.width, 4), round(k.depth, 4)) for k in m.cutouts], "computed")
    pieces = None
    if doc.ifc.kind_of(c.guid) == "worktop":
        try:
            pieces = [(round(a, 4), round(b, 4)) for a, b in doc.ifc.worktop_shape(c.guid)[1]]
        except Exception:                               # noqa: BLE001
            pieces = None
    v["pieces"] = fl.known(pieces if pieces and len(pieces) > 1 else None, "model")
    v["material"] = fl.known(" + ".join(c.materials), "model")
    v["finish"] = fl.Value(None, "missing")
    v["colour"] = fl.Value(None, "missing")
    v["unit"] = fl.known(t("vis.unit.each"), "computed")
    z0, z1 = m.frame.z0, m.frame.z1
    v["install_height"] = fl.known(round((z1 if c.category in INSTALL_TOP else z0) - c.level, 4), "computed", "m")
    v["plan_area"] = fl.known(round(m.plan_area, 4) if m.plan_area > 1e-6 else None, "computed", "m²")
    v["volume"] = fl.known(round(m.volume, 6) if m.volume else None, "computed", "m³")
    rho, _spec = _density(c.materials)
    v["weight"] = fl.known(round(m.volume * rho, 1) if (m.volume and rho) else None, "computed", "kg")
    maker, ref = _manufacturer(e)
    v["manufacturer"] = fl.known(maker, "model")
    v["reference"] = fl.known(ref, "model")
    for k in ("price", "edges", "tolerances", "fixings", "notes", "composition", "parts", "hardware", "mark",
              "opening_size", "operation", "sill", "nominal", "section", "grade", "cut_length", "run", "guard_height",
              "cut_list", "paint"):
        v[k] = fl.Value(None, "missing")
    if c.railing is not None:
        _railing_values(doc, c, e, v)
    if c.steel is not None:
        _steel_values(doc, c, e, v)
    if c.fastener:
        v["description"] = fl.known(c.fastener, "model")
        v["grade"] = fl.known(_grade(c.materials), "model")
        for k in ("thickness", "install_height", "plan_area", "section", "cut_length", "cutouts", "mark", "paint"):
            v[k] = fl.not_applicable()
    if c.cabinet is not None:
        _cabinet_values(doc, c, e, v)
    if c.opening is not None:
        _opening_values(doc, c, e, v)
    if c.loose is not None:
        _loose_values(doc, c, e, v)
    elif c.category in ("mobiliario", "outro") and c.cabinet is None and c.railing is None and c.steel is None:
        named = str(getattr(e, "ObjectType", None) or "") or c.type_name   # (a piece from elsewhere: its own name)
        if named:
            v["description"] = fl.known(named, "model")
    return v


def _loose_values(doc, c, e, v):
    """(0.716) What a loose piece of the program's says of itself — origin «modelo»: what it is (its catalogue's
    name), its nominal sizes, its parts by material (its structure, its legs, its upholstery…)."""
    from ..core import loose_furniture as core_loose
    from ..ifc import catalog
    p = c.loose
    names = core_loose.PIECES[p["piece"]][2]
    name = names[0 if lang() == "pt" else 1]
    v["description"] = fl.known(name, "model")
    v["type"] = fl.known(name, "model")
    v["nominal"] = fl.known((round(p["width"], 4), round(p["depth"], 4), round(p["height"], 4)), "model", "m")
    count = {}
    for part in core_loose.parts(p["piece"], p["width"], p["depth"], p["height"]):
        count[part.material] = count.get(part.material, 0) + 1
    words = []
    for key, n in count.items():
        spec = catalog.MATERIALS.get(key)
        label = (spec.name_pt if lang() == "pt" else spec.name_en) if spec is not None else key
        words.append(t("vis.comp.parts_in", n=n, what=label.lower()))
    v["composition"] = fl.known(", ".join(words), "model")


RAIL_ROLES = ("top", "post", "infill", "bottom", "glass", "sheet", "clamp", "channel", "handrail", "bracket", "plate")


def _mm(value):
    return "{:.0f}".format(float(value) * 1000.0)


def _section_text(shape, w, d):
    """A bar's section as a workshop writes it: «Ø42», «40×40»."""
    return "Ø" + _mm(w) if shape == "round" else "{}×{}".format(_mm(w), _mm(d))


def _rail_role(part, rt):
    """(0.717) What a railing's piece is (RAIL_ROLES), told by its section and its material as its type gives them."""
    from ..core import railing_types as core_rail
    kind = part[0]
    if kind == "plate":
        return "plate"
    if kind == "pane":
        return "glass" if part[-1] == "vidro" else "sheet"
    _k, a, b, shape, w, d, _ref, mat = part
    axis = np.asarray(b, dtype=float) - np.asarray(a, dtype=float)
    upright = abs(float(axis[2])) > 0.99 * float(np.linalg.norm(axis))
    near = lambda x, y: abs(float(x) - float(y)) < 1e-6         # noqa: E731
    if rt.hand and near(w, rt.hand_w) and mat == rt.hand_mat and not upright:
        return "handrail"
    if near(w, core_rail.BRACKET):
        return "bracket"
    cz, cy, cx = core_rail.CLAMP                         # (a glass clamp: upright, its size its own)
    if rt.infill == "glass" and upright and near(w, cx) and near(d, rt.sheet_t + 2 * cy) and \
            near(float(np.linalg.norm(axis)), cz):
        return "clamp"
    if rt.infill == "glass_channel" and near(w, rt.shoe_w) and near(d, rt.shoe_h):
        return "channel"
    if upright and rt.has_posts and near(w, rt.post_w) and near(d, rt.post_d) and mat == rt.post_mat:
        return "post"
    if rt.top != "none" and not upright and near(w, rt.top_w) and mat == rt.top_mat and \
            (rt.top == "round" or near(d, rt.top_h)):
        return "top"
    if not upright and rt.bottom and mat == rt.infill_mat and abs(float(a[2]) - float(b[2])) < 1e-6 and \
            float(min(a[2], b[2])) <= rt.bottom_z + max(w, d) + 1e-6 and rt.infill != "rails":
        return "bottom"
    return "infill"


def _rail_pieces(r):
    """(0.717) A railing's pieces as its cut list: [(role, section text, material key, length m or (run, height) of a
    pane, its volume m³)]."""
    out = []
    rt = r["rtype"]
    for part in r["parts"]:
        role = _rail_role(part, rt)
        if part[0] == "bar":
            _k, a, b, shape, w, d, _ref, mat = part
            length = float(np.linalg.norm(np.asarray(b, dtype=float) - np.asarray(a, dtype=float)))
            if length < 1e-6:
                continue
            area = math.pi * (w / 2.0) ** 2 if shape == "round" else w * d
            out.append((role, _section_text(shape, w, d), mat, length, area * length))
        elif part[0] == "pane":
            _k, a, b, z0, z1, thick, mat = part
            run = float(np.linalg.norm((np.asarray(b, dtype=float) - np.asarray(a, dtype=float))[:2]))
            if z1 - z0 <= 1e-6 or run < 1e-6:
                continue
            out.append((role, _mm(thick), mat, (run, z1 - z0), run * (z1 - z0) * thick))
        else:
            _k, _centre, shape, w, thick, mat = part
            area = math.pi * (w / 2.0) ** 2 if shape == "round" else w * w
            out.append((role, ("Ø" + _mm(w) if shape == "round" else "{}×{}".format(_mm(w), _mm(w))) + "×" + _mm(thick),
                        mat, None, area * thick))
    return out


def _material_label(key):
    from ..ifc import catalog
    spec = catalog.MATERIALS.get(key)
    if spec is None:
        return str(key)
    return (spec.name_pt if lang() == "pt" else spec.name_en).lower()


def _railing_composition(rt):
    """(0.717) What its type says it is made of — its top rail, its posts (their most spacing, a base plate), what fills
    it, a bottom rail, a handrail on brackets: one line."""
    words = []
    if rt.top != "none":
        words.append(t("vis.rail.top", section=_section_text("round" if rt.top == "round" else "square", rt.top_w,
                                                              rt.top_h), what=_material_label(rt.top_mat)))
    if rt.has_posts:
        words.append(t("vis.rail.posts", section=_section_text(rt.post, rt.post_w, rt.post_d),
                       what=_material_label(rt.post_mat), most=_num(rt.spacing)))
        if rt.plate != "none":
            words.append(t("vis.rail.plate", section=("Ø" + _mm(rt.plate_w)) if rt.plate == "round" else
                           "{0}×{0}".format(_mm(rt.plate_w)), t=_mm(rt.plate_t)))
    if rt.infill in ("bars", "rails", "cables", "zigzag", "mesh"):
        words.append(t("vis.rail.infill." + rt.infill, section=_section_text(rt.bar, rt.bar_w, rt.bar_d),
                       what=_material_label(rt.infill_mat), gap=_mm(rt.gap)))
    elif rt.infill in ("glass", "glass_channel", "panel"):
        words.append(t("vis.rail.infill." + rt.infill, t=_mm(rt.sheet_t), what=_material_label(rt.infill_mat)))
    if rt.bottom and rt.infill in ("bars", "zigzag", "mesh", "panel", "glass"):
        words.append(t("vis.rail.bottom"))
    if rt.hand:
        words.append(t("vis.rail.hand", section=_section_text(rt.hand_shape, rt.hand_w, rt.hand_w),
                       what=_material_label(rt.hand_mat), z=_num(rt.hand_z)))
    return "; ".join(words)


def _railing_values(doc, c, e, v):
    """(0.717) What a railing of the program's says of itself: its type (origin «modelo»), its height over the floor
    or the nosings, its length along its path, what it is made of; its pieces by what they are and its cut list (the
    pieces its body is made of: «calculado»)."""
    r = c.railing
    rt = r["rtype"]
    v["type"] = fl.known(rt.label(lang()), "model")
    v["description"] = fl.known("{} — {}".format(cats.name(c.category, lang()), rt.label(lang())), "model")
    v["guard_height"] = fl.known(round(float(r["height"]), 4), "model", "m")
    v["run"] = fl.known(round(float(r["length"]), 4), "computed", "m")
    v["composition"] = fl.known(_railing_composition(rt), "model")
    runs, rises, _turns = _railing_runs(r["local"], r["closed"])
    shape = "straight" if len(runs) == 1 else ("L" if len(runs) == 2 and not r["closed"] else
                                               "closed" if r["closed"] else "polygonal")
    words = t("vis.shape." + shape)
    if any(rises):
        words += t("vis.shape.sloping")
    v["shape"] = fl.known(words, "computed")
    for k in ("thickness", "install_height", "plan_area", "cutouts"):
        v[k] = fl.not_applicable()
    pieces = _rail_pieces(r)
    by_role, cut = {}, {}
    for role, section, mat, size, _vol in pieces:
        n, total = by_role.get((role, section, mat), (0, 0.0))
        by_role[(role, section, mat)] = (n + 1, total + (size if isinstance(size, float) else 0.0))
        key = (role, section, mat, tuple(int(round(s * 1000)) for s in size) if isinstance(size, tuple) else
               (int(round(size * 1000)),) if size is not None else ())
        cut[key] = cut.get(key, 0) + 1
    order = {k: i for i, k in enumerate(RAIL_ROLES)}
    words = []
    for (role, section, mat), (n, total) in sorted(by_role.items(), key=lambda kv: (order[kv[0][0]], kv[0][1])):
        text = t("vis.rail.part", role=t("vis.rail.role." + role), n=n, section=section, what=_material_label(mat))
        if total > 1e-6:
            text += t("vis.rail.total", l=_num(total))
        words.append(text)
    v["parts"] = fl.known("; ".join(words), "computed")
    lines = []
    for (role, section, mat, size), n in sorted(cut.items(), key=lambda kv: (order[kv[0][0]], kv[0][1],
                                                                            [-s for s in kv[0][3]])):
        dims = " × ".join(str(s) for s in size)
        lines.append("{} {} mm {}: {} × {} mm".format(t("vis.rail.role." + role), section, _material_label(mat), n,
                                                      dims) if dims else
                     "{} {} mm {}: {}".format(t("vis.rail.role." + role), section, _material_label(mat), n))
    shown = lines[:14]
    if len(lines) > len(shown):
        shown.append(t("vis.rail.more", n=len(lines) - len(shown)))
    v["cut_list"] = fl.known("; ".join(shown), "computed")
    # its weight is not known: its type draws its bars and posts as solid sections — whether they are tubes, and of
    # what wall, it does not say (never a weight guessed: «não disponível» until the supplier's or the architect's)
    v["weight"] = fl.Value(None, "missing", "kg")


STEEL_FUNCTIONS = ("P", "V", "CV", "M", "E", "Ch")


def _grade(materials):
    """(0.717) A steel grade written in a material's name («Aço estrutural S275» → S275), else ""."""
    for name in materials:
        found = re.search(r"\bS\d{3}\b", str(name or ""))
        if found:
            return found.group(0)
    return ""


def _steel_values(doc, c, e, v):
    """(0.717) What a steel piece says of itself — reusing the steel structure's own reading (IfcModel.steel_pieces, the
    marks of core/steel_marks): its mark (origin «modelo» when written on it, «calculado» when it is the one it would
    get), what it is and its section, its grade, its cut length, its weight and its paint's area (from its section's
    mass and perimeter), its holes; a plate's sizes and thickness, from its own parameters."""
    import json as _json
    p, mark = c.steel["piece"], c.steel["mark"]
    prefix = p["prefix"]
    v["mark"] = fl.known(mark, "model" if (e.Tag or "") == mark and mark else "computed")
    what = t("vis.steel." + (prefix if prefix in STEEL_FUNCTIONS else "E"))
    v["grade"] = fl.known(p["grade"] or _grade(c.materials), "model")
    if prefix == "Ch":                                  # (a plate: its own name says what it is and its sizes)
        v["description"] = fl.known(str(e.Name or "") or what, "model")
        v["section"] = fl.not_applicable()
    else:
        v["description"] = fl.known("{} {}".format(what, p["section"]).strip(), "model")
        v["section"] = fl.known(p["section"], "model")
        v["shape"] = fl.not_applicable()                # (its section says it: its plan's outline is its section's)
    v["weight"] = fl.known(round(float(p["weight"]), 1) if p["weight"] else None, "computed", "kg")
    v["paint"] = fl.known(round(float(p["paint"]), 2) if p["paint"] else None, "computed", "m²")
    for k in ("install_height", "plan_area", "cutouts"):
        v[k] = fl.not_applicable()
    if prefix == "Ch":
        v["cut_length"] = fl.not_applicable("m")
        plate = _json.loads(doc.ifc._params(e).get("Chapa") or "{}")
        if plate:
            v["thickness"] = fl.known(round(float(plate["t"]) / 1000.0, 4), "model", "m")
            holes = plate.get("furos") or []
            if holes:
                v["parts"] = fl.known(t("vis.steel.holes", n=len(holes), d=_mm(float(holes[0][2]) / 1000.0)),
                                      "model")
            v["cut_list"] = fl.known("{} × {} × {} mm".format(_num(plate["L"], 0), _num(plate["W"], 0),
                                                              _num(plate["t"], 0)), "model")
        else:
            v["thickness"] = fl.Value(None, "missing", "m")
        return
    v["thickness"] = fl.not_applicable("m")
    v["cut_length"] = fl.known(round(float(p["length"]), 4), "computed", "m")
    try:
        holes = doc.ifc.member_holes(c.guid)
    except Exception:                                   # noqa: BLE001
        holes = []
    if holes:
        v["parts"] = fl.known(t("vis.steel.holes", n=len(holes), d=_mm(float(holes[0][3]) / 1000.0)), "model")
    v["cut_list"] = fl.known("{} {}: 1 × {} mm".format(p["section"], p["grade"], _mm(p["length"])).replace("  ", " "),
                             "computed")


# ---------------------------------------------------------------- choosing the pieces (§5)

QUERY_KEYS = ("category", "uses", "exclude_uses", "storeys", "rooms", "elements", "words", "material", "classes")


def candidates(doc):
    return [g for g, o in doc.objects.items() if documentable(doc, o)]


def find(doc, query):
    """The Components a query takes, in the order of their storeys' levels, their rooms' numbers, their names:
    category (a key of core/visual/categories), uses (the rooms' programme uses it must be in: «sanitario»…),
    exclude_uses, storeys, rooms, elements (GlobalIds), words (in its name or type), material (a part of its
    material's name), classes (IFC classes). Filters combine (all must hold)."""
    q = {k: query.get(k) for k in QUERY_KEYS if query.get(k)}
    pool = list(q.get("elements") or candidates(doc))
    out = []
    levels = {g: z for g, _n, z in doc.storeys()}
    for guid in pool:
        obj = doc.get(guid)
        if obj is None or not documentable(doc, obj):
            continue
        if q.get("classes") and obj.ifc_class not in q["classes"]:
            continue
        if q.get("storeys") and getattr(obj, "storey", None) not in q["storeys"]:
            continue
        c = read(doc, guid)
        if c is None:
            continue
        if q.get("category") and c.category != q["category"]:
            continue
        if q.get("rooms") and c.room not in q["rooms"]:
            continue
        if q.get("uses") and c.room_use not in q["uses"]:
            continue
        if q.get("exclude_uses") and c.room_use in q["exclude_uses"]:
            continue
        if q.get("words") and str(q["words"]).lower() not in "{} {}".format(c.name, c.type_name).lower():
            continue
        if q.get("material") and str(q["material"]).lower() not in " ".join(c.materials).lower():
            continue
        out.append(c)
    out.sort(key=lambda c: (levels.get(c.storey, 0.0), str(c.room_info.get("number") or "").zfill(6), c.name,
                            c.guid))
    return out


# ---------------------------------------------------------------- a map (§18)

def map_key(category, purpose=DEFAULT_PURPOSE, name=""):
    base = name or (category or "componentes")
    return base if purpose == DEFAULT_PURPOSE else "{}:{}".format(base, purpose)


def map_title(spec):
    plural = cats.name(spec.get("category") or "outro", lang(), plural=True)
    purpose = spec.get("purpose") or DEFAULT_PURPOSE
    return t("vis.map_title." + purpose, what=plural.lower())


def _prefix(spec, c):
    """A piece's code's prefix: its category's, with its storey's or block's before it when the map asks (§13)."""
    prefix = cats.get(c.category).prefix
    scope = spec.get("prefix_scope") or ""
    if scope == "storey" and c.storey_name:
        short = re.sub(r"[^0-9A-Za-z]", "", c.storey_name)[:4] or "P"
        return "{}-{}".format(short, prefix)
    if scope == "block" and spec.get("block"):
        return "{}-{}".format(spec["block"], prefix)
    return prefix


def fingerprint(facts):
    return hashlib.sha1(json.dumps(facts, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
                        ).hexdigest()[:16]


def _location_text(rows):
    """«Piso 0 — 1 Casa de banho (2); Piso 1 — 5 IS (1)» of [(storey name, room name)]."""
    count = {}
    for row in rows:
        count[row] = count.get(row, 0) + 1
    words = []
    for (storey, room), n in count.items():
        place = " — ".join(x for x in (storey, room) if x) or t("vis.no_room")
        words.append(place + (" ({})".format(n) if n > 1 else ""))
    return "; ".join(words)


def build(doc, spec, st=None):
    """A map's groups as the model is now: [{"code", "signature", "members", "components", "values", "facts",
    "fingerprint", "rooms", "storeys", "handed", "mirror_of", "similar", "other_material"}], the codes kept from
    the state (nothing written)."""
    st = st if st is not None else state(doc)
    comps = find(doc, spec.get("query") or {})
    tol = float(spec.get("tolerance") or sg.TOLERANCE)
    groups = sg.group([c.piece for c in comps], tol, by_instance=bool(spec.get("by_instance")))
    by_id = {c.guid: c for c in comps}
    kept_codes = st.get("codes") or {}
    reserved = set(st.get("reserved") or ())
    asked = [(g.signature, _prefix(spec, by_id[g.members[0]]), [kept_codes.get(m, "") for m in g.members])
             for g in groups]
    mine = {c for _k, _p, now in asked for c in now if c}
    given = codes_core.assign(asked, reserved=reserved - mine)
    code_of_sig = {g.signature: given[g.signature] for g in groups}
    out = []
    manual = st.get("manual") or {}
    for g in groups:
        members = [by_id[m] for m in g.members]
        first = members[0]
        code = given[g.signature]
        values = dict(first.values)
        values["code"] = fl.Value(code, "computed")
        values["quantity"] = fl.Value(len(members), "computed")
        places = [(c.storey_name, room_name(c.room_info) if c.room else "") for c in members]
        values["location"] = fl.known(_location_text(places), "computed")
        marks = [c.opening["mark"] for c in members if c.opening is not None and c.opening["mark"]] + \
            [c.steel["mark"] for c in members if c.steel is not None and c.steel["mark"]]
        if marks:                                       # (0.715) a door / window group: all its marks (0.717: a
            #                                             steel group's — one, the pieces of one mark being equal)
            from ..ifc.joinery import _natural
            values["mark"] = fl.known(", ".join(sorted(dict.fromkeys(marks), key=_natural)),
                                      first.values["mark"].origin if first.values["mark"].known else "model")
        values = fl.with_manual(values, manual.get(code))
        facts = {"signature": g.signature, "members": sorted(g.members),
                 "sizes": values["sizes"].value, "material": values["material"].value,
                 "cutouts": values["cutouts"].value, "count": len(members), "location": values["location"].value,
                 "manual": manual.get(code) or {}}
        out.append({"code": code, "signature": g.signature, "members": list(g.members), "components": members,
                    "values": values, "facts": facts, "fingerprint": fingerprint(facts),
                    "rooms": sorted({c.room for c in members if c.room}),
                    "storeys": list(dict.fromkeys(c.storey for c in members)),
                    "handed": g.handed, "mirror_of": code_of_sig.get(g.mirror_of, ""),
                    "similar": [code_of_sig[s] for s in g.similar if s in code_of_sig],
                    "other_material": [code_of_sig[s] for s in g.other_material if s in code_of_sig],
                    "sizes_ok": values["sizes"].known})
    out.sort(key=lambda g: codes_core.sort_key(g["code"]))
    return out


def clean_spec(spec):
    """A map's definition with the program's values where it has none."""
    purpose = spec.get("purpose") or DEFAULT_PURPOSE
    if purpose not in PURPOSE_LEVEL:
        raise ValueError("purpose")
    out = {"category": spec.get("category") or "", "purpose": purpose,
           "level": int(spec.get("level") or PURPOSE_LEVEL[purpose]),
           "query": {k: v for k, v in (spec.get("query") or {}).items() if k in QUERY_KEYS and v},
           "paper": spec.get("paper") if spec.get("paper") in PAPERS else "A3",
           "template": spec.get("template") or "full", "portrait": bool(spec.get("portrait")),
           "by_instance": bool(spec.get("by_instance")),
           "tolerance": float(spec.get("tolerance") or sg.TOLERANCE),
           "prefix_scope": spec.get("prefix_scope") or "", "block": spec.get("block") or "",
           "name": spec.get("name") or "",
           # (0.718) how its collective part is laid out (§18) and in what order
           "composition": spec.get("composition") if spec.get("composition") in COMPOSITIONS else "fichas",
           "order": spec.get("order") if spec.get("order") in ORDERS else "code",
           # (0.720) its fichas' model (§15): a given one's key, one of the office's, «» as before
           "model": str(spec.get("model") or "")}
    if out["query"].get("category") is None and out["category"]:
        out["query"]["category"] = out["category"]
    return out


# ---------------------------------------------------------------- sheets

def sheet_name(spec_key, code, groups_values, purpose):
    words = groups_values.get("description")
    what = words.value if words is not None and words.known else ""
    name = "{} — {}".format(code, what) if what else code
    if purpose != DEFAULT_PURPOSE:
        name += " ({})".format(t("vis.purpose." + purpose).lower())
    return name


def summary_name(title, page, pages):
    return title if pages <= 1 else "{} ({}/{})".format(title, page + 1, pages)


LEVEL_VIEWS = {1: ("image", "plan"), 2: ("image", "plan", "front"), 3: ("image", "plan", "front", "location"),
               4: ("iso", "plan", "front", "side", "location")}


def views_of(spec, category, level):
    """The views of a ficha (§8, §16): those its level shows that its category has (a side elevation for any piece
    at the fabrication level)."""
    own = cats.get(category).views
    out = []
    for v in LEVEL_VIEWS.get(int(level), LEVEL_VIEWS[3]):
        if v == "front" and "joinery" in own:            # (0.715) a door, a window: drawn from its design
            v = "joinery"
        if v == "front" and "shop" in own:               # (0.717) a steel piece: as cut, its mark's drawing
            v = "shop"
        if v == "side" and "shop" in own:                # (its shop drawing is its side)
            continue
        if v in own or v == "side":
            out.append(v)
    return out


def location_scale(g):
    """The location plan's own scale: the largest of 1:50, 1:100, 1:200 its rooms fit at, about 12 cm across."""
    pts = [p for c in g["components"] for p in (c.room_info.get("outline") or ())]
    pts += [p for c in g["components"] if c.footprint is not None and not c.footprint.is_empty
            for p in np.array(c.footprint.envelope.exterior.coords)]
    if not pts:
        return 100
    a = np.asarray(pts, dtype=float)
    span = float(np.max(a.max(axis=0) - a.min(axis=0))) + 1.2      # (and the margin round them)
    for scale in (50, 100, 200):
        if span * 1000.0 / scale <= 120.0:
            return scale
    return 500


def ref(*parts):
    return SEP.join(str(p) for p in parts)


def parse(ref_text):
    return str(ref_text or "").split(SEP)


def make(doc, spec, key=None):
    """A map made or brought up to date (one undo step for the codes and the state, one for the sheets — run inside a
    command: one): its groups coded, a ficha sheet each, the collective table's sheet(s) first. A sheet already
    there is kept (its views put right); the sheet of a group no longer there is removed — unless the map was issued
    (then it stays, said outdated). Returns {"key", "title", "groups", "sheets" new, "updated", "removed",
    "kept_issued", "codes" {code: [guids]}}."""
    from .sheets import Placed, Sheet
    spec = clean_spec(spec)
    key = key or map_key(spec["category"], spec["purpose"], spec["name"])
    st = state(doc)
    groups = build(doc, spec, st)
    title = map_title(spec)
    old = (st.get("maps") or {}).get(key) or {}
    issued = bool(old.get("issued"))
    after = json.loads(json.dumps(st))
    for g in groups:
        for m in g["members"]:
            after["codes"][m] = g["code"]
    after["reserved"] = sorted(set(after.get("reserved") or ()) | {g["code"] for g in groups})
    composition = spec["composition"]
    mode = "grid" if composition == "grid" else "table"
    if composition == "fichas":
        per = SUMMARY_ROWS
    else:                                               # (0.718) the pictures' pages: as many as a sheet holds
        cols, rows = per_page(spec, mode)
        per = cols * rows
    pages = max(1, math.ceil(len(groups) / per))
    model = ficha_model(spec["model"], old.get("model"))     # (0.720) its fichas' model, kept with the map
    new_map = dict(old, spec=spec, title=title, groups={g["code"]: {"members": g["members"],
                                                                     "signature": g["signature"],
                                                                     "fingerprint": g["fingerprint"],
                                                                     "facts": g["facts"]} for g in groups},
                   pages=pages, made=datetime.date.today().isoformat(), model=model)
    after["maps"][key] = new_map
    write_state(doc, after, t("vis.undo.map"))
    out = {"key": key, "title": title, "groups": [g["code"] for g in groups], "sheets": [], "updated": [],
           "removed": [], "kept_issued": [], "codes": {g["code"]: g["members"] for g in groups}}
    wanted = []                                         # (name, views, code)
    for page in range(pages):
        if composition == "fichas":
            views = [Placed(KIND_SUMMARY, ref(key, page))]
        else:
            views = [Placed(KIND_GALLERY, ref(key, page, mode), GALLERY_SCALE)]
        wanted.append((summary_name(title, page, pages), views, ""))
    for g in (ordered(groups, spec["order"]) if composition != "grid" else ()):   # (a compact catalogue: no fichas)
        if model:
            views = model_views(key, g, model)
        else:
            views = [Placed(KIND_VIEW, ref(key, g["code"], v), location_scale(g) if v == "location" else None)
                     for v in views_of(spec, g["components"][0].category, spec["level"])]
            views.append(Placed(KIND_CARD, ref(key, g["code"])))
        wanted.append((sheet_name(key, g["code"], g["values"], spec["purpose"]), views, g["code"]))
    mine_before = dict(old.get("sheets") or {})
    # (0.720) another map's sheets are never taken as this one's for their name (two maps of one purpose: before, the
    # second took the first's fichas over)
    others_uids = {u for k, e in (st.get("maps") or {}).items() if k != key for u in (e.get("sheets") or {}).values()}

    def change(d):
        kept_uids = {}
        for name, views, code in wanted:
            slot = code or "_summary_{}".format(name)
            uid = mine_before.get(code) if code else mine_before.get(slot)
            sheet = next((s for s in d.sheets if s.uid == uid), None) if uid else None
            if sheet is None:
                sheet = next((s for s in d.sheets if s.name == name and s.uid not in others_uids), None)
            if sheet is None:
                sheet = Sheet(name, spec["paper"], list(views), template=spec["template"],
                              portrait=spec["portrait"], sets=[title])
                d.sheets.append(sheet)
                out["sheets"].append(name)
            else:
                if [(v.kind, v.ref, v.box) for v in sheet.views if v.kind in KINDS] != \
                        [(v.kind, v.ref, v.box) for v in views] or sheet.name != name:
                    others = [v for v in sheet.views if v.kind not in KINDS]
                    placed = {(v.kind, v.ref, v.box): v for v in sheet.views}     # (0.720: another model: anew)
                    sheet.views = [placed.get((v.kind, v.ref, v.box), v) for v in views] + others
                    sheet.name = name
                    out["updated"].append(name)
                if title not in sheet.sets:
                    sheet.sets = list(sheet.sets) + [title]
            kept_uids[slot] = sheet.uid
        for slot, uid in mine_before.items():
            if slot in kept_uids:
                continue
            sheet = next((s for s in d.sheets if s.uid == uid), None)
            if sheet is None:
                continue
            if issued and not slot.startswith("_summary_"):
                out["kept_issued"].append(sheet.name)
                kept_uids[slot] = uid
                continue
            d.sheets.remove(sheet)
            out["removed"].append(sheet.name)
        out["_uids"] = kept_uids
        return out

    class _Trial:                                       # (tried first on copies: nothing to change, no undo step)
        sheets = copy.deepcopy(doc.sheets)
    change(_Trial)
    if out["sheets"] or out["updated"] or out["removed"]:
        for k in ("sheets", "updated", "removed", "kept_issued"):
            out[k] = []
        doc._views_command(t("vis.undo.sheets"), change)
    uids = out.pop("_uids", {})
    final = state(doc)
    if final["maps"].get(key, {}).get("sheets") != uids:
        final["maps"][key]["sheets"] = uids
        write_state(doc, final, t("vis.undo.map"))
    return out


# ---------------------------------------------------------------- what a ficha's views draw

def group_of(doc, key, code):
    """(the map's spec, the group as built now) — the group found by its code; (spec, None) when it is gone."""
    st = state(doc)
    entry = (st.get("maps") or {}).get(key)
    if entry is None:
        return None, None
    spec = entry.get("spec") or {}
    for g in build(doc, spec, st):
        if g["code"] == code:
            return spec, g
    kept = (entry.get("groups") or {}).get(code)
    if kept:                                            # (its pieces still there, grouped otherwise now)
        alive = [m for m in kept.get("members") or () if doc.get(m) is not None]
        if alive:
            c = read(doc, alive[0])
            if c is not None:
                return spec, {"code": code, "components": [c] + [x for x in (read(doc, m) for m in alive[1:]) if x],
                              "values": dict(c.values, code=fl.Value(code, "computed"),
                                             quantity=fl.Value(len(alive), "computed")),
                              "members": alive, "rooms": [c.room] if c.room else [], "storeys": [c.storey]}
    return spec, None


def _built(doc, key):
    """The map's groups as built now, kept until the document changes (a sheet asks for each of its views)."""
    found = READ.get(doc, key)
    if found is Kept.MISS:
        found = READ.put(doc, {g["code"]: g for g in build(doc, (state(doc)["maps"].get(key) or {}).get("spec") or {})},
                         key)
    return found


def _group(doc, key, code):
    found = _built(doc, key).get(code)
    if found is not None:
        return found
    return group_of(doc, key, code)[1]


def _frame_axes(c, view):
    """(n, origin, u, v) of a view of a piece (drawings._draw's): plan from above (its front at the bottom), front
    elevation, side (from its left), perspective (from its front, right, above)."""
    f = c.measure.frame
    z = np.array((0.0, 0.0, 1.0))
    x, y = np.asarray(f.x, dtype=float), np.asarray(f.y, dtype=float)
    if view == "plan":
        return -z, f.origin, x, y
    if view == "front":
        return y, f.origin, x, z
    if view == "side":
        return x, f.origin, -y, z
    eye = x * ISO_EYE[0] + (-y) * abs(ISO_EYE[1]) + z * ISO_EYE[2]     # (its front is −y)
    n = -eye / np.linalg.norm(eye)
    right = np.cross(n, z)
    right /= np.linalg.norm(right)
    up = np.cross(right, n)
    return n, f.origin, right, up


def _isolated(doc, c, view, title):
    """The piece alone (§8: the elements outside the map hidden), as `view` sees it: hidden lines taken out, nothing
    cut. In its own frame — a piece turned in the building is drawn straight."""
    from . import drawings
    obj = doc.get(c.guid)
    n, origin, u, v = _frame_axes(c, view)
    lo, hi = obj.mesh.bounds()
    centre, radius = (np.asarray(lo) + np.asarray(hi)) / 2.0, float(np.linalg.norm(np.asarray(hi) - lo)) / 2.0
    offset = float(n @ centre) - radius - 1.0
    drawing = drawings._draw(doc, [obj], n, offset, origin, u, v, title, detail="coarse")
    drawing.cut, drawing.fills, drawing.hatch, drawing.outline = [], [], [], []
    drawing.dim_style = drawings.dims_model.clean_style(getattr(doc, "dim_style", None))
    drawing.graphic_style = drawings.styles_model.clean(getattr(doc, "graphic_style", None))
    return drawing


def _dims_plan(drawing, c, profile):
    """A piece's plan dimensioned (§10): its length under its front, its depth on its left; a chain of its outline's
    corners when it is not a rectangle (an L's legs); its cut-outs' sizes and places from its left and its front."""
    from .rebar_drawings import _dim
    m = c.measure
    L, D = m.frame.length, m.frame.depth
    xs, ys = {0.0, round(L, 4)}, {0.0, round(D, 4)}
    if "chain" in profile and m.shape in ("L", "polygonal") and len(m.outline) <= geo.CURVED_SIDES:
        xs |= {round(p[0], 4) for p in m.outline}       # (an L's legs)
        ys |= {round(p[1], 4) for p in m.outline}
    if "cutouts" in profile:
        for cut in m.cutouts:                            # (a cut-out's place and size: in the chain, from the edges)
            xs |= {round(cut.x0, 4), round(cut.x1, 4)}
            ys |= {round(cut.y0, 4), round(cut.y1, 4)}
    chained = len(xs) > 2 or len(ys) > 2
    if "overall" in profile:
        _dim(drawing, (0.0, 0.0), (L, 0.0), -DIM_ROW * (2 if len(xs) > 2 else 1))
        _dim(drawing, (0.0, D), (0.0, 0.0), -DIM_ROW * (2 if len(ys) > 2 else 1))
    if chained:
        for stops, along in ((sorted(xs), "x"), (sorted(ys), "y")):
            if len(stops) <= 2:
                continue
            for a, b in zip(stops, stops[1:]):
                if b - a <= 0.005:
                    continue
                if along == "x":
                    _dim(drawing, (a, 0.0), (b, 0.0), -DIM_ROW)
                else:
                    _dim(drawing, (0.0, b), (0.0, a), -DIM_ROW)


def _dims_front(drawing, c, profile):
    """A piece's front elevation dimensioned: its thickness (or height) on its right; its installation height from
    the finished floor (drawn) on its left — the top of a worktop, the foot of the rest."""
    from .rebar_drawings import _dim, _poly
    m = c.measure
    L, H = m.frame.length, m.frame.height
    floor = c.level - m.frame.z0                        # (the drawing's y: over its foot)
    xs, zs = _front_stops(c) if "fronts" in profile else ([], [])
    base = min(0.0, floor) if "install_height" in profile else 0.0
    if "thickness" in profile or "height" in profile:
        _dim(drawing, (L, 0.0), (L, H), -DIM_ROW * (2 if len(zs) > 2 else 1))
    if len(zs) > 2:                                     # (0.714) a cabinet's fronts: their heights in a chain
        for a, b in zip(zs, zs[1:]):
            _dim(drawing, (L, a), (L, b), -DIM_ROW)
    if "install_height" in profile and abs(floor) > 1e-6:
        drawing.annotations.append(_poly(((-0.15, floor), (L + 0.15, floor)), 0.35))
        top = H if c.category in INSTALL_TOP else 0.0
        _dim(drawing, (0.0, floor), (0.0, top), DIM_ROW * 1.5)
    if "overall" in profile:
        _dim(drawing, (0.0, base), (L, base), -DIM_ROW * (2 if len(xs) > 2 else 1))
    if len(xs) > 2:                                     # (0.714) …and their widths
        for a, b in zip(xs, xs[1:]):
            _dim(drawing, (a, base), (b, base), -DIM_ROW)


def _dims_path(drawing, c):
    """(0.717) A railing's plan dimensioned: each run of its path, on the side away from the rest of it."""
    from .rebar_drawings import _dim
    r = c.railing
    pts = c.measure.frame.local(np.asarray(r["path"], dtype=float))[:, :2]
    if r["closed"]:
        pts = np.vstack((pts, pts[:1]))
    middle = pts.mean(axis=0)
    for a, b in zip(pts, pts[1:]):
        d = b - a
        run = float(np.linalg.norm(d))
        if run < 0.005:
            continue
        left = np.array((-d[1], d[0])) / run
        side = 1.0 if float(((a + b) / 2.0 - middle) @ left) > 1e-6 else -1.0
        _dim(drawing, a, b, side * DIM_ROW * 1.5)


def _dims_posts(drawing, c):
    """(0.717) A railing's elevation dimensioned: its posts between their axes in a chain and its length under it, its
    height over its foot (the floor, a stair's nosings) at its start."""
    from .rebar_drawings import _dim
    r = c.railing
    f = c.measure.frame
    m = r["matrix"]
    rt = r["rtype"]

    def world(q):
        return (m @ np.append(np.asarray(q, dtype=float), 1.0))[:3]

    feet = [world(part[1]) for part in r["parts"] if part[0] == "bar" and _rail_role(part, rt) == "post"]
    L = f.length
    xs = _merged([float(f.local(q)[0, 0]) for q in feet], near=0.02)
    if len(xs) > 1:
        for a, b in zip(xs, xs[1:]):
            _dim(drawing, (a, 0.0), (b, 0.0), -DIM_ROW)
    _dim(drawing, (0.0, 0.0), (L, 0.0), -DIM_ROW * (2 if len(xs) > 1 else 1))
    start = f.local(world(r["local"][0]))[0]
    x, foot = float(start[0]), float(start[2])
    h = float(r["height"])
    if x <= L / 2.0:
        _dim(drawing, (x, foot), (x, foot + h), DIM_ROW * 1.5)
    else:
        _dim(drawing, (x, foot + h), (x, foot), DIM_ROW * 1.5)


def shop_drawing(doc, g, title):
    """(0.717) A steel piece's mark as cut — the steel structure's own shop drawing of it (model/steel_drawings: its
    outline side on, its ends' cuts and copes, its holes, its length and depth in whole millimetres, its line of text;
    a plate seen flat and enlarged with its holes and their positions). None when it is not a steel piece."""
    from . import steel_drawings as sd
    from .drawings import Drawing
    from .rebar_drawings import _room_for_texts
    mine = [x for x in g["components"] if x.steel is not None]
    if not mine:
        return None
    members = [x.steel["piece"] for x in mine]
    mark = mine[0].steel["mark"] or g.get("code", "")
    drawing = Drawing(title)
    lines, ann = [], []
    try:
        if members[0]["prefix"] == "Ch":
            sd._plate_at_zero(doc, drawing, lines, ann, mark, members, 0.0)
        else:
            sd._profile(doc, drawing, lines, ann, mark, members, 0.0)
    except Exception:                                   # noqa: BLE001 (a piece its drawing cannot read)
        return None
    if not lines:
        return None
    drawing.lines = np.concatenate(lines)
    drawing.annotations = ann
    _room_for_texts(drawing, VIEW_SCALE)
    if drawing.frame is None:
        return None
    x0, y0, x1, y1 = drawing.frame
    drawing.frame = (x0 - 0.05, y0 - 0.05, x1 + 0.05, y1 + 0.05)
    return drawing


def _merged(stops, near=0.006):
    """Stops closer than `near` (a joint between two fronts) taken as one, at their middle."""
    out = []
    for s in sorted(stops):
        if out and s - out[-1][-1] < near:
            out[-1].append(s)
        else:
            out.append([s])
    return [round(sum(g) / len(g), 4) for g in out]


def _front_stops(c):
    """(0.714) Where a cabinet's doors and drawers begin and end on its front elevation: (x stops, height stops) in
    the drawing's frame — the joints between fronts taken at their middle, from its sides and its foot. Empty when
    it is not a cabinet of the program's seen from its own front (another face chosen: its fronts not there)."""
    if c.cabinet is None or not c.own_frame or c.front_user:
        return [], []
    from ..core import cabinets as core_cab
    boxes = [p.box for p in core_cab.layout(c.cabinet).panels if p.role in ("door", "drawer", "sliding_door")]
    if not boxes:
        return [], []
    f = c.measure.frame
    w = c.cabinet.width
    xs = _merged([0.0, f.length] + [w - b[3] for b in boxes] + [w - b[0] for b in boxes])
    xs[0], xs[-1] = 0.0, round(f.length, 4)
    zs = _merged([0.0, f.height] + [c.base_z + b[2] - f.z0 for b in boxes] + [c.base_z + b[5] - f.z0 for b in boxes])
    zs[0], zs[-1] = 0.0, round(f.height, 4)              # (from its foot — a plinth under the fronts — to its top)
    return xs, zs


def _dims_side(drawing, c, profile):
    from .rebar_drawings import _dim
    m = c.measure
    D, H = m.frame.depth, m.frame.height
    if "overall" in profile:
        _dim(drawing, (-D, 0.0), (0.0, 0.0), -DIM_ROW)
    if "height" in profile or "thickness" in profile:
        _dim(drawing, (0.0, 0.0), (0.0, H), -DIM_ROW)


def view_drawing(doc, ref_text, title):
    """A ficha's view (KIND_VIEW «map|code|view»): the group's first piece, alone — or None (the map, the group or
    the piece no longer there)."""
    parts = parse(ref_text)
    if len(parts) != 3:
        return None
    key, code, view = parts
    g = _group(doc, key, code)
    if g is None:
        return None
    c = g["components"][0]
    if view == "location":
        return location_drawing(doc, g, title)
    if view == "image":
        return image_drawing(doc, c, title)
    if view == "joinery":
        return joinery_drawing(c, title)
    if view == "shop":
        return shop_drawing(doc, g, title)
    from .rebar_drawings import _room_for_texts
    drawing = _isolated(doc, c, view, title)
    profile = cats.get(c.category).dims
    if view == "plan" and "path" in profile and c.railing is not None:
        _dims_path(drawing, c)
    elif view == "front" and "posts" in profile and c.railing is not None:
        _dims_posts(drawing, c)
    elif view == "plan":
        _dims_plan(drawing, c, profile)
    elif view == "front":
        _dims_front(drawing, c, profile)
    elif view == "side":
        _dims_side(drawing, c, profile)
    drawing.frame = None
    _room_for_texts(drawing, VIEW_SCALE)
    if drawing.frame is None:
        return None
    x0, y0, x1, y1 = drawing.frame
    pad = 0.05
    drawing.frame = (x0 - pad, y0 - pad, x1 + pad, y1 + pad)
    return drawing


def joinery_drawing(c, title):
    """(0.715) A door's or window's elevation as the mapa de vãos draws its type — seen from outside: the frame, the
    leaves, the glass, a sill or a threshold, the signs of how each leaf opens — with its width and height; a window's
    sill from the finished floor (drawn). None when it is not one the program can read."""
    import dataclasses
    from ..core import joinery as core_joinery
    from .drawings import Drawing
    from .openings_map import DRAWN, OUTLINE_PEN, SIGN_PEN
    from .rebar_drawings import _dim, _poly, _room_for_texts
    o = c.opening
    if o is None:
        return None
    design, w, h = o["design"], o["width"], o["height"]
    if design.louvres:                                  # (its portadas drawn open, beside it)
        design = dataclasses.replace(design, louvres_open=True)
    depth = design.depth if design.depth > 0 else 0.2
    drawing = Drawing(title)
    ann = []
    for role, poly, _ya, _yb in core_joinery.pieces(design, w, h, 0.0, depth, (0.0, depth)):
        if role in DRAWN:
            ring = [(float(px), float(pz)) for px, pz in poly]
            ann.append(_poly(ring + ring[:1], OUTLINE_PEN))
    for line in core_joinery.elevation_signs(design, w, h):
        ann.append(_poly([(float(px), float(pz)) for px, pz in line], SIGN_PEN))
    drawing.annotations = ann
    drawing.lines = np.zeros((0, 2, 2))
    _dim(drawing, (0.0, 0.0), (w, 0.0), -DIM_ROW)
    _dim(drawing, (0.0, h), (0.0, 0.0), -DIM_ROW)
    sill = c.values.get("sill")
    if o["kind"] == "window" and sill is not None and sill.known and float(sill.value) > 0.01:
        s = float(sill.value)
        ann.append(_poly(((-0.15, -s), (w + 0.15, -s)), 0.35))     # (the finished floor)
        _dim(drawing, (w, -s), (w, 0.0), -DIM_ROW)
    _room_for_texts(drawing, VIEW_SCALE)
    if drawing.frame is None:
        return None
    x0, y0, x1, y1 = drawing.frame
    drawing.frame = (x0 - 0.05, y0 - 0.05, x1 + 0.05, y1 + 0.05)
    return drawing


def location_drawing(doc, g, title):
    """Where the group's pieces are (§14): the plan of the storey with most of them, kept to their rooms (and a
    little round), the pieces filled, each with its code."""
    from . import drawings
    from .rebar_drawings import _text
    storeys = [c.storey for c in g["components"] if c.storey]
    if not storeys:
        return None
    storey = max(set(storeys), key=storeys.count)
    plan = drawings.plan(doc, storey, title)
    if plan is None:
        return None
    from shapely.ops import unary_union
    rooms = {r[0]: r[2] for r in _rooms(doc)}
    mine = [c for c in g["components"] if c.storey == storey]
    areas = [rooms[c.room] for c in mine if c.room in rooms] + [c.footprint for c in mine
                                                                if c.footprint is not None]
    whole = unary_union([a for a in areas if a is not None and not a.is_empty])
    if whole.is_empty:
        return None
    x0, y0, x1, y1 = whole.bounds
    pad = 0.6
    rect = (x0 - pad, y0 - pad, x1 + pad, y1 + pad)
    drawing = drawings.crop(plan, rect)
    fills = []
    for c in mine:
        main = geo._main_part(c.footprint) if c.footprint is not None else None
        if main is not None:
            fills.append((np.array(main.exterior.coords)[:-1], [np.array(h.coords)[:-1] for h in main.interiors]))
            at = np.array(main.representative_point().coords[0])
            reach = len(g["code"]) * 0.55 * 2.5 * 50 / 1000.0 / 2.0      # (half its width at 1:50: centred on it)
            drawing.annotations.append(_text(at - np.array((reach, 0.05)), g["code"], 2.5))
    drawing.finish_fills = [(HIGHLIGHT, fills)] if fills else []
    drawing.finish_legend = None
    drawing.marks, drawing.callouts, drawing.north = [], [], False
    drawing.frame = rect
    return drawing


def _colours(doc, c):
    """(T, 3) sRGB colours of the piece's triangles: its own (a piece of several materials), else its material's in
    the catalogue, else a light grey."""
    obj = doc.get(c.guid)
    if getattr(obj.mesh, "colors", None) is not None:
        return np.asarray(obj.mesh.colors, dtype=float)
    from ..ifc import catalog
    rgb = (0.80, 0.80, 0.78)
    for name in c.materials:
        spec = catalog.material_by_name(name)
        if spec is not None:
            rgb = tuple(spec.color)
            break
    return np.tile(np.asarray(rgb, dtype=float), (len(obj.mesh.tris), 1))


def image_drawing(doc, c, title):
    """The piece's shaded picture (§8 «perspectiva tridimensional», §16 level 1): its faces in its material's colour,
    lit, seen from its front, right and above — a picture on the sheet as big as the piece at the sheet's scale."""
    from .drawings import Drawing
    obj = doc.get(c.guid)
    n, _o, right, up = _frame_axes(c, "iso")
    corners = obj.mesh.verts[obj.mesh.tris]
    x, y = corners @ right, corners @ up
    w, h = float(x.max() - x.min()), float(y.max() - y.min())
    if w < 1e-6 or h < 1e-6:
        return None
    path = picture(corners, _colours(doc, c), (right, up, n), w / h)
    if path is None:
        return None
    drawing = Drawing(title)
    drawing.images = [(np.array(((0.0, 0.0), (w, 0.0), (w, h), (0.0, h))), path, 1.0)]
    drawing.frame = (0.0, 0.0, w, h)
    return drawing


def picture(corners, colours, axes, aspect):
    """The picture's file (PNG, kept by its shape and its look), made the first time; None without Qt."""
    try:
        from ..ui import component_thumbs as thumbs
    except ImportError:
        return None
    width = IMAGE_PX if aspect >= 1 else max(64, int(IMAGE_PX * aspect))
    height = max(64, int(width / aspect)) if aspect >= 1 else IMAGE_PX
    key = hashlib.sha1(thumbs.shape_key(corners).encode("ascii") + repr(
        (np.round(np.asarray(axes), 4).tolist(), np.round(np.asarray(colours)[:1], 3).tolist(), width,
         height)).encode("ascii")).hexdigest()
    path = os.path.join(thumbs.cache_dir(), "ficha_{}.png".format(key))
    if os.path.exists(path):
        return path
    image = thumbs.render_image(corners, colours, width, height, axes=axes, margin=0.0)
    if image is None or image.isNull() or not image.save(path, "PNG"):
        return None
    return path


def qr_picture(text):
    """(0.721, pedido §15 «códigos QR») A QR code of `text` as a PNG (segno, error correction M, black on white with
    its quiet zone), kept by its text: (path, modules across) — None when segno is missing or the text too long."""
    try:
        import segno
        from ..ui import component_thumbs as thumbs
    except ImportError:
        return None
    try:
        code = segno.make_qr(str(text), error="m", boost_error=False)
    except (ValueError, segno.DataOverflowError):
        return None
    key = hashlib.sha1(str(text).encode("utf-8")).hexdigest()
    path = os.path.join(thumbs.cache_dir(), "qr_{}.png".format(key))
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        code.save(path, kind="png", scale=8, border=4, dark="#000000", light="#ffffff")
    return path, code.symbol_size(border=4)[0]


QR_TEXT = "{project} · {map} · {code} · {description} · {sizes} · {material}"


# ---------------------------------------------------------------- the tables

def text_of(key, value):
    """A field's value as a ficha writes it."""
    if value is None or not value.known:
        if key == "cutouts" and value is not None and value.origin == "computed":
            return t("vis.cutouts_none")
        if value is not None and value.origin == "na":
            return "—"
        return t("vis.missing")
    v = value.value
    if key == "cut_length":
        return "{} mm".format(_mm(v))
    if key in ("run", "guard_height"):
        return "{} m".format(_num(v))
    if key == "paint":
        return "{} m²".format(_num(v))
    if key in ("sizes", "nominal"):
        return "{} × {} × {} m".format(*(_num(a) for a in v))
    if key == "opening_size":
        return "{} × {} m".format(*(_num(a) for a in v))
    if key == "sill":
        return "{} m".format(_num(v))
    if key == "cutouts":
        return "; ".join("{} × {} m".format(_num(a), _num(b)) for a, b in v) if v else t("vis.cutouts_none")
    if key == "pieces":
        return "; ".join("{} × {} m".format(_num(a), _num(b)) for a, b in v)
    if key in ("thickness", "install_height"):
        return "{} m".format(_num(v, 3 if key == "thickness" else 2))
    if key == "plan_area":
        return "{} m²".format(_num(v))
    if key == "volume":
        return "{} m³".format(_num(v, 4))
    if key == "weight":
        return "{} kg".format(_num(v, 1))
    if key == "quantity":
        return str(int(v))
    return str(v)


def card_rows(g, level, purpose, enabled=fl.DEFAULT_NOTES, issued=False):
    """[(field name, its text, where it came from)] of a ficha, and its observations [text]."""
    rows = []
    for key in fl.shown(level):
        if key in ("notes",):
            continue
        value = g["values"].get(key)
        if key in fl.OPTIONAL and (value is None or not value.known):
            continue                                    # (what only some pieces have: not a line of «por definir»)
        if value is not None and value.origin == "na":
            continue                                    # (0.717: what does not apply to it — a railing's thickness)
        rows.append((t("vis.field." + key), text_of(key, value),
                     t("vis.origin." + (value.origin if value is not None else "missing"))))
    notes = [t("vis.note." + k) for k in fl.notes_of(g["values"], level, purpose, enabled, issued)]
    own = g["values"].get("notes")
    if own is not None and own.known:
        notes.insert(0, str(own.value))
    if int(level) >= 4:
        missing = fl.fabrication_missing(g["values"])
        if missing:
            notes.append(t("vis.not_ready", fields=", ".join(t("vis.field." + k).lower() for k in missing)))
    if g.get("mirror_of"):
        notes.append(t("vis.mirror_note", other=g["mirror_of"]))
    return rows, notes


CARD_WIDTH = 90                    # characters: a ficha's value is cut into lines of about this many


def _wrapped(text, width=CARD_WIDTH):
    """(0.717) A value's text in lines of about `width` characters, cut after «; » (its items), else after «, » or a
    space — a cut list kept to the ficha's column."""
    text = str(text)
    if len(text) <= width:
        return [text]
    lines, now = [], ""
    for sep in ("; ", ", ", " "):
        if sep in text:
            items = text.split(sep)
            break
    else:
        return [text]
    for k, item in enumerate(items):
        piece = item + (sep.rstrip() if k < len(items) - 1 else "")
        if now and len(now) + 1 + len(piece) > width:
            lines.append(now)
            now = piece
        else:
            now = (now + " " + piece) if now else piece
    if now:
        lines.append(now)
    out = []
    for line in lines:                                  # (an item still too long: cut again)
        out += _wrapped(line, width) if len(line) > width and sep != " " else [line]
    return out


def card_drawing(doc, ref_text, title):
    """A ficha's table (KIND_CARD «map|code»): its fields, their values, where each came from; its observations."""
    from .drawings import TableDrawing
    key, code = (parse(ref_text) + ["", ""])[:2]
    entry = state(doc)["maps"].get(key)
    g = _group(doc, key, code)
    if entry is None or g is None:
        return None
    spec = entry.get("spec") or {}
    level = int(spec.get("level") or 3)
    table = next((b for b in (entry.get("model") or {}).get("blocks") or () if b.get("kind") == "table"), None)
    if table is not None and table.get("level"):        # (0.720) the level its model's table shows
        level = int(table["level"])
    rows, notes = card_rows(g, level, spec.get("purpose") or DEFAULT_PURPOSE, state(doc).get("notes") or (),
                            bool(entry.get("issued")))
    if table is not None and table.get("fields"):       # (0.720) only the fields its model names
        wanted = {t("vis.field." + k) for k in table["fields"]}
        rows = [r for r in rows if r[0] in wanted]
    if table is not None and any(b.get("kind") == "notes" for b in entry["model"]["blocks"]):
        notes = []                                      # (0.720: written in the model's own box)
    header = [t("vis.col.field"), t("vis.col.value")] + ([t("vis.col.origin")] if level >= 2 else [])
    body = []
    for a, b, c in rows:                                # (0.717) a long value (a cut list) on several lines
        for k, line in enumerate(_wrapped(b)):
            row = [a if k == 0 else "", line] + ([c if k == 0 else ""] if level >= 2 else [])
            body.append(row)
    first = True
    for note in notes:
        for line in _wrapped(note):
            body.append([t("vis.col.notes") if first else "", line] + ([""] if level >= 2 else []))
            first = False
    return TableDrawing(title or t("vis.card_title", code=code), header, body,
                        totals=t("vis.card_level", level=t("vis.level.{}".format(level))))


SUMMARY_COLUMNS = {1: ("code", "description", "sizes", "material", "quantity"),
                   2: ("code", "description", "sizes", "material", "finish", "quantity", "unit", "location"),
                   3: ("code", "description", "sizes", "thickness", "material", "quantity", "location",
                       "install_height"),
                   4: ("code", "description", "sizes", "thickness", "cutouts", "material", "finish", "quantity",
                       "location")}
QUOTE_COLUMNS = ("code", "description", "sizes", "material", "finish", "quantity", "unit")
OPENING_COLUMNS = ("code", "mark", "description", "opening_size", "operation", "sill", "quantity", "location")
# (0.717) a railings' map and a steel structure's: their own columns
RAILING_COLUMNS = ("code", "description", "guard_height", "run", "material", "quantity", "location")
STEEL_COLUMNS = ("code", "mark", "description", "section", "grade", "cut_length", "quantity", "weight", "paint")
QUOTE_EMPTY = ("deadline", "notes", "unit_price", "total_price", "alternative")


def summary_rows(groups, spec):
    """(header, rows) of the collective table (§18; §19 a quote's: blank columns for the supplier)."""
    purpose = spec.get("purpose") or DEFAULT_PURPOSE
    level = int(spec.get("level") or 3)
    cols = QUOTE_COLUMNS if purpose == "quote" else SUMMARY_COLUMNS.get(level, SUMMARY_COLUMNS[3])
    if spec.get("category") in ("porta", "janela"):     # (0.715) a mapa de vãos's own columns
        cols = OPENING_COLUMNS[:7] + (("unit",) if purpose == "quote" else OPENING_COLUMNS[7:])
    elif spec.get("category") in ("guarda", "corrimao"):
        cols = RAILING_COLUMNS[:6] + (("unit",) if purpose == "quote" else RAILING_COLUMNS[6:])
    elif spec.get("category") == "estrutura_metalica":
        cols = STEEL_COLUMNS[:7] + (("unit",) if purpose == "quote" else STEEL_COLUMNS[7:])
    header = [t("vis.field." + k) for k in cols]
    if purpose == "quote":
        header += [t("vis.quote." + k) for k in QUOTE_EMPTY]
    rows = []
    for g in groups:
        row = [("—" if k == "sill" and spec.get("category") == "porta" else
                text_of(k, g["values"].get(k))) if k != "code" else g["code"] for k in cols]
        if purpose == "quote":
            row += [""] * len(QUOTE_EMPTY)
        rows.append(row)
    return header, rows


def summary_drawing(doc, ref_text, title):
    """A page of a map's collective table (KIND_SUMMARY «map|page»)."""
    from .drawings import TableDrawing
    key, page = (parse(ref_text) + ["", "0"])[:2]
    entry = state(doc)["maps"].get(key)
    if entry is None:
        return None
    spec = entry.get("spec") or {}
    groups = ordered(list(_built(doc, key).values()), spec.get("order") or "code")
    page = int(page) if str(page).isdigit() else 0
    chunk = groups[page * SUMMARY_ROWS:(page + 1) * SUMMARY_ROWS]
    header, rows = summary_rows(chunk, spec)
    return TableDrawing(title or entry.get("title") or "", header, rows, totals=_totals(groups, spec))


def _totals(groups, spec):
    """The map's last line: how many models and pieces — (0.717) a steel map's total weight."""
    total = sum(int(g["values"]["quantity"].value) for g in groups)
    words = t("vis.summary_total", groups=len(groups), n=total)
    if spec.get("category") == "estrutura_metalica":    # (0.717) the steel's weight, as the steel report weighs it
        weights = [float(g["values"]["weight"].value) * int(g["values"]["quantity"].value) for g in groups
                   if g["values"]["weight"].known]
        if weights:
            words += t("vis.steel.total", kg=_num(sum(weights), 0),
                       left=sum(1 for g in groups if not g["values"]["weight"].known))
    return words


# ---------------------------------------------------------------- (0.718) compositions of the collective map (§18)

COMPOSITIONS = ("fichas",            # the collective table and a ficha a model (0.713)
                "table_images",      # the collective table with each model's picture, and a ficha a model
                "grid")              # a compact catalogue: a card a model (picture, code, description, sizes) — no fichas
ORDERS = ("code", "category", "type", "material", "storey", "room")
GALLERY_SCALE = 100                  # the gallery's drawing is laid out in paper millimetres at this scale
CARD = (92.0, 74.0)                  # mm: a card of the grid (width, height)
CARD_GAP = 5.0
CARD_IMAGE = (82.0, 40.0)            # mm: the picture's box in a card
ROW_H = 30.0                         # mm: a row of the table with pictures
HEAD_H = 8.0
IMAGE_COL = 38.0                     # mm: the table's picture column
TEXT_BIG, TEXT_SMALL = 3.5, 2.5


def _m(mm):
    return mm * GALLERY_SCALE / 1000.0


def per_page(spec, mode):
    """How many models a sheet of the map's paper holds in a mode: (columns, rows) of the grid, (1, rows) of the
    table."""
    from .sheets import LABEL_H, drawing_area
    _l, _t, width, height = drawing_area(spec.get("paper") or "A3", spec.get("template") or "full",
                                         bool(spec.get("portrait")))
    height -= LABEL_H + 4.0
    if mode == "grid":
        cols = max(1, int((width + CARD_GAP) // (CARD[0] + CARD_GAP)))
        rows = max(1, int((height + CARD_GAP) // (CARD[1] + CARD_GAP)))
        return cols, rows
    return 1, max(1, int((height - HEAD_H - 8.0) // ROW_H))          # (and its totals' line)


def ordered(groups, order):
    """The map's groups in the order asked (§18): by code (the default), category, type, material, storey, room — the
    code after."""
    key = {
        "category": lambda g: g["components"][0].category,
        "type": lambda g: text_of("description", g["values"].get("description")).lower(),
        "material": lambda g: text_of("material", g["values"].get("material")).lower(),
        "storey": lambda g: min(c.level for c in g["components"]),
        "room": lambda g: text_of("location", g["values"].get("location")).lower(),
    }.get(order)
    by_code = sorted(groups, key=lambda g: codes_core.sort_key(g["code"]))
    return sorted(by_code, key=key) if key else by_code


def _picture_of(doc, c):
    """(path, w, h) of a piece's shaded picture (its size seen from its front, right and above, m) — None."""
    obj = doc.get(c.guid)
    if obj is None or obj.mesh is None:
        return None
    n, _o, right, up = _frame_axes(c, "iso")
    corners = obj.mesh.verts[obj.mesh.tris]
    x, y = corners @ right, corners @ up
    w, h = float(x.max() - x.min()), float(y.max() - y.min())
    if w < 1e-6 or h < 1e-6:
        return None
    path = picture(corners, _colours(doc, c), (right, up, n), w / h)
    return (path, w, h) if path else None


def _clip(text, width_mm, size):
    """A text cut to what `width_mm` holds at `size` (…)."""
    most = max(4, int(width_mm / (0.55 * size)))
    text = str(text)
    return text if len(text) <= most else text[:most - 1].rstrip() + "…"


def _fit(box_w, box_h, w, h):
    s = min(box_w / w, box_h / h)
    return w * s, h * s


def gallery_drawing(doc, ref_text, title):
    """(0.718) A page of a map's pictures (KIND_GALLERY «map|page|mode»): «grid» — a card a model: its picture, code,
    description, sizes, material, quantity; «table» — the collective table with a picture a row."""
    from .drawings import Drawing
    from .rebar_drawings import _text
    key, page, mode = (parse(ref_text) + ["", "0", "grid"])[:3]
    entry = state(doc)["maps"].get(key)
    if entry is None:
        return None
    spec = entry.get("spec") or {}
    groups = ordered(list(_built(doc, key).values()), spec.get("order") or "code")
    cols, rows = per_page(spec, mode)
    page = int(page) if str(page).isdigit() else 0
    chunk = groups[page * cols * rows:(page + 1) * cols * rows]
    if not chunk:
        return None
    drawing = Drawing(title)
    lines, ann, images = [], [], []

    def box(x0, y0, x1, y1):                            # (mm, y down from the top: drawn y up)
        a = [(_m(x0), -_m(y0)), (_m(x1), -_m(y0)), (_m(x1), -_m(y1)), (_m(x0), -_m(y1))]
        lines.extend([(a[k], a[(k + 1) % 4]) for k in range(4)])

    def write(x, y, words, size=TEXT_SMALL):            # (mm: its baseline's left end)
        ann.append(_text((_m(x), -_m(y)), str(words), size))

    def image(c, x0, y0, bw, bh):
        pic = _picture_of(doc, c)
        if pic is None:
            return
        path, w, h = pic
        iw, ih = _fit(bw, bh, w, h)
        cx, cy = x0 + (bw - iw) / 2, y0 + (bh - ih) / 2
        corners = np.array(((_m(cx), -_m(cy + ih)), (_m(cx + iw), -_m(cy + ih)), (_m(cx + iw), -_m(cy)),
                            (_m(cx), -_m(cy))))
        images.append((corners, path, 1.0))

    if mode == "grid":
        cw, ch = CARD
        for k, g in enumerate(chunk):
            col, row = k % cols, k // cols
            x0, y0 = col * (cw + CARD_GAP), row * (ch + CARD_GAP)
            box(x0, y0, x0 + cw, y0 + ch)
            pad = (cw - CARD_IMAGE[0]) / 2
            image(g["components"][0], x0 + pad, y0 + pad, CARD_IMAGE[0], CARD_IMAGE[1])
            y = y0 + pad + CARD_IMAGE[1] + 6.0
            v = g["values"]
            write(x0 + pad, y, g["code"] + "  ×" + str(v["quantity"].value), TEXT_BIG)
            for words in (text_of("description", v.get("description")), text_of("sizes", v.get("sizes")),
                          text_of("material", v.get("material"))):
                y += 5.0
                write(x0 + pad, y, _clip(words, cw - 2 * pad, TEXT_SMALL))
        width = cols * (cw + CARD_GAP) - CARD_GAP
        height = ((len(chunk) - 1) // cols + 1) * (ch + CARD_GAP) - CARD_GAP
    else:
        from .sheets import drawing_area
        _l, _t, area_w, _h = drawing_area(spec.get("paper") or "A3", spec.get("template") or "full",
                                          bool(spec.get("portrait")))
        # (the collective table's own columns — a steel map's marks and sections, a mapa de vãos's openings — with
        # a picture first; each column as wide as its longest text, the whole kept to the sheet)
        header, texts = summary_rows(chunk, spec)
        char = 0.55 * TEXT_SMALL
        wants = [min(90.0, max(len(h), *(len(row[k]) for row in texts)) * char + 4.0) for k, h in enumerate(header)]
        room = area_w - IMAGE_COL
        if sum(wants) > room:
            wants = [w * room / sum(wants) for w in wants]
        widths = [IMAGE_COL] + wants
        width = sum(widths)
        x = 0.0
        for k, w in enumerate(widths):                  # (its header)
            box(x, 0.0, x + w, HEAD_H)
            write(x + 1.5, HEAD_H - 2.5, _clip(t("vis.col.image") if k == 0 else header[k - 1], w - 3.0, TEXT_SMALL),
                  TEXT_SMALL)
            x += w
        for r, g in enumerate(chunk):
            y0 = HEAD_H + r * ROW_H
            x = 0.0
            for k, w in enumerate(widths):
                box(x, y0, x + w, y0 + ROW_H)
                if k == 0:
                    image(g["components"][0], x + 2.0, y0 + 2.0, w - 4.0, ROW_H - 4.0)
                else:
                    for j, part in enumerate(_wrapped(texts[r][k - 1], max(6, int((w - 3.0) / char)))[:5]):
                        write(x + 1.5, y0 + 5.5 + j * 4.5, part, TEXT_SMALL)
                x += w
        height = HEAD_H + len(chunk) * ROW_H
        last = (page + 1) * cols * rows >= len(groups)
        if last:                                        # (its totals under the last page)
            write(0.0, height + 5.0, _totals(groups, spec), TEXT_SMALL)
            height += 7.0
    drawing.lines = np.array(lines, dtype=float).reshape(-1, 2, 2)
    drawing.annotations = ann
    drawing.images = images
    drawing.frame = (0.0, -_m(height), _m(width), 0.0)
    drawing.unscaled = True                             # (its pictures fit their boxes: no scale to say)
    return drawing


# ---------------------------------------------------------------- (0.720) the fichas' models (§15)

def ficha_model(key, kept=None):
    """The model a map's fichas take (core/visual/models: a given one or the office's), None for «»."""
    from . import visual_models
    return visual_models.get(key, kept)


def set_map_model(doc, key, model):
    """(0.721) A map's fichas' model as changed on its sheet (the model editor): kept with the map as its own — the
    given model it came from untouched —, the fichas laid out again. Run inside a command: one undo step."""
    from ..core.visual import models as vm
    entry = state(doc)["maps"].get(key)
    if entry is None:
        raise KeyError(key)
    spec = dict(entry.get("spec") or {})
    model = vm.check(model)
    spec["model"] = spec.get("model") or "proprio"
    after = json.loads(json.dumps(state(doc)))
    after["maps"][key]["model"] = dict(model, key=spec["model"], edited=True)
    after["maps"][key]["spec"] = spec
    write_state(doc, after, t("vis.undo.map"))
    return make(doc, spec, key)


def _model_view(view, own):
    """The view a model's box asks for, as the piece's category has it: a door's front from its design (0.715), a steel
    piece's from its shop drawing (0.717), its side left out then; None — not one it has."""
    if view == "front" and "joinery" in own:
        return "joinery"
    if view == "front" and "shop" in own:
        return "shop"
    if view == "side" and "shop" in own:
        return None
    if view == "iso" and "iso" not in own and "image" in own:
        return "image"
    return view if view in own or view == "side" else None


def model_views(key, g, model):
    """A ficha's sheet views as its model lays them out: each view in its box, the table in its, the model's texts
    and frames over the whole sheet."""
    from .sheets import Placed
    own = cats.get(g["components"][0].category).views
    out, seen = [], set()
    for b in model["blocks"]:
        if b["kind"] == "view":
            v = _model_view(b.get("view"), own)
            if v is None or v in seen:
                continue
            seen.add(v)
            out.append(Placed(KIND_VIEW, ref(key, g["code"], v), location_scale(g) if v == "location" else None,
                              box=tuple(b["box"])))
        elif b["kind"] == "table" and not any(p.kind == KIND_CARD for p in out):
            out.append(Placed(KIND_CARD, ref(key, g["code"]), box=tuple(b["box"])))
    out.append(Placed(KIND_MODEL, ref(key, g["code"]), GALLERY_SCALE, box=(0.0, 0.0, 1.0, 1.0)))
    return out


def model_values(doc, entry, g):
    """{name: text} a model's texts may name: the ficha's fields as the map shows them, its code, how many, the
    project, the map, today, its level and purpose, the sheet's name — and (custom.<label>) the fields of its own."""
    spec = entry.get("spec") or {}
    out = {k: text_of(k, v) for k, v in g["values"].items() if v is not None and v.known and v.origin != "na"}
    out.update(code=g["code"], quantity=str(len(g["members"])), map=entry.get("title") or "",
               project=str(doc.title_block.get("project") or "") or (
                   os.path.splitext(os.path.basename(doc.path))[0] if getattr(doc, "path", "") else ""),
               date=datetime.date.today().strftime("%d/%m/%Y"),
               level=t("vis.level.{}".format(int(spec.get("level") or 3))),
               purpose=t("vis.purpose." + (spec.get("purpose") or DEFAULT_PURPOSE)))
    for k, v in ((state(doc).get("manual") or {}).get(g["code"]) or {}).items():
        if k.startswith("custom."):
            out[k] = v
    return out


def _logo():
    """The office's logo: the first picture of the company's title block (its folder), else None."""
    try:
        from . import company_title_block
        company = company_title_block.load()
    except Exception:                                   # (no suite folder: none)
        return None
    for item in (company or {}).get("items") or ():
        if item.get("kind") == "image" and item.get("path") and os.path.isfile(item["path"]):
            return item["path"]
    return None


def _picture_size(path):
    from PySide6 import QtGui
    reader = QtGui.QImageReader(path)
    size = reader.size()
    return (size.width(), size.height()) if size.isValid() and size.width() > 0 else None


def model_drawing(doc, ref_text, title):
    """(0.720) What a ficha's model writes round its views (KIND_MODEL «map|code»), in paper millimetres over the sheet's
    drawing area: texts with their dynamic fields filled in, a field with its label, the logo, pictures, lines and
    frames, the observations, the map's revisions, signatures, the origins' legend, the code's symbol, the fields of
    its own."""
    from .drawings import Drawing
    from .rebar_drawings import _text
    from . import sheets as sheets_model
    from ..core.visual import models as vm
    key, code = (parse(ref_text) + ["", ""])[:2]
    entry = state(doc)["maps"].get(key)
    model = (entry or {}).get("model")
    g = _group(doc, key, code) if entry is not None else None
    if not model or g is None:
        return None
    spec = entry.get("spec") or {}
    uid = (entry.get("sheets") or {}).get(code)
    sheet = next((s for s in doc.sheets if s.uid == uid), None)
    if sheet is not None:
        _l, _t, aw, ah = sheets_model.view_area(sheet, len(doc.title_block.get(sheets_model.EXTRA_KEY) or ()))
    else:
        _l, _t, aw, ah = sheets_model.drawing_area(spec.get("paper") or "A3", spec.get("template") or "full",
                                                   bool(spec.get("portrait")))
    values = model_values(doc, entry, g)
    lines, ann, images = [], [], []

    def m(x, y):                                        # (mm from the area's top left → the drawing's metres)
        return (_m(x), -_m(y))

    def frame(x0, y0, x1, y1):
        a = [m(x0, y0), m(x1, y0), m(x1, y1), m(x0, y1)]
        lines.extend([(a[k], a[(k + 1) % 4]) for k in range(4)])

    def write(x, y, words, size, width=None, align="left"):
        words = str(words)
        if width is not None and align != "left":
            free = max(0.0, width - len(words) * 0.55 * size)
            x += free / 2 if align == "centre" else free
        ann.append(_text(m(x, y), words, size))

    def lines_of(words, width, size):
        return _wrapped(words, max(6, int(width / (0.55 * size))))

    def picture(path, x, y, w, h):
        size = _picture_size(path)
        if size is None:
            return
        iw, ih = _fit(w, h, size[0], size[1])
        cx, cy = x + (w - iw) / 2, y + (h - ih) / 2
        images.append((np.array((m(cx, cy + ih), m(cx + iw, cy + ih), m(cx + iw, cy), m(cx, cy))), path, 1.0))

    def picture_at(path, x, y, side):                   # (a square one, its size known)
        images.append((np.array((m(x, y + side), m(x + side, y + side), m(x + side, y), m(x, y))), path, 1.0))

    for b in model["blocks"]:
        x, y, w, h = b["box"][0] * aw, b["box"][1] * ah, b["box"][2] * aw, b["box"][3] * ah
        kind = b["kind"]
        size = float(b.get("size") or (3.5 if kind == "text" else 2.5))
        if kind in ("view", "table"):
            continue
        if kind == "line":
            lines.append((m(x, y), m(x + w, y + h)))
        elif kind == "rect":
            frame(x, y, x + w, y + h)
        elif kind == "text":
            for k, part in enumerate(lines_of(vm.filled(b.get("text"), values), w, size)):
                if (k + 1) * size * 1.5 > h + size:
                    break
                write(x, y + size * (1.15 + 1.5 * k), part, size, w, b.get("align") or "left")
        elif kind == "field":
            write(x, y + 2.5, t("vis.field." + str(b.get("field", ""))), 2.2)
            text = values.get(b.get("field"), t("vis.complete.undefined"))
            for k, part in enumerate(lines_of(text, w, size)[:2]):
                write(x, y + 3.0 + size * (1.2 + 1.4 * k), part, size)
        elif kind == "logo":
            path = b.get("path") or _logo()
            if path:
                picture(path, x, y, w, h)
            else:                                       # (the office's logo still to be given: its place)
                frame(x, y, x + w, y + h)
                write(x + 1.5, y + h / 2 + 1.0, t("vis.model.logo"), 2.5)
        elif kind == "image":
            if b.get("path") and os.path.isfile(b["path"]):
                picture(b["path"], x, y, w, h)
        elif kind == "qr":                              # (0.721) the piece's identification, read by a phone
            parts = [vm.filled(p, values) for p in str(b.get("text") or QR_TEXT).split("·")]
            made = qr_picture(" · ".join(p for p in parts if p))      # (the parts without a value left out)
            if made is not None:
                side = min(w, h)
                picture_at(made[0], x + (w - side) / 2, y + (h - side) / 2, side)
        elif kind == "symbol":                          # (the code in a hexagon: its tag on the drawings)
            r = min(w, h) / 2 * 0.9
            cx, cy = x + w / 2, y + h / 2
            pts = [(cx + r * math.cos(math.radians(30 + 60 * k)), cy + r * math.sin(math.radians(30 + 60 * k)))
                   for k in range(6)]
            lines.extend([(m(*pts[k]), m(*pts[(k + 1) % 6])) for k in range(6)])
            s = min(4.5, r * 2 / max(3, len(code)) / 0.6)
            write(cx - len(code) * 0.55 * s / 2, cy + s * 0.45, code, s)
        elif kind == "notes":
            frame(x, y, x + w, y + h)
            write(x + 1.5, y + 4.0, t("vis.col.notes"), 2.5)
            _rows, notes = card_rows(g, int(spec.get("level") or 3), spec.get("purpose") or DEFAULT_PURPOSE,
                                     state(doc).get("notes") or (), bool(entry.get("issued")))
            ready = t("vis.not_ready", fields="").split("{")[0][:12]
            notes = [n for n in notes if n.startswith(ready)] + [n for n in notes if not n.startswith(ready)]
            row = 0                                     # (what keeps it from fabrication first: the box may be full)
            for note in notes:
                for part in lines_of(note, w - 3.0, 2.3):
                    if 8.0 + row * 3.4 > h - 1.0:
                        break
                    write(x + 1.5, y + 8.0 + row * 3.4, part, 2.3)
                    row += 1
        elif kind == "revisions":
            frame(x, y, x + w, y + h)
            write(x + 1.5, y + 4.0, t("vis.model.revisions"), 2.5)
            for k, r in enumerate((entry.get("issued") or [])[-max(1, int((h - 6.0) // 3.6)):]):
                write(x + 1.5, y + 8.0 + k * 3.6, "{}  {}  {}".format(r.get("rev", ""), r.get("date", ""),
                                                                       r.get("text", "")), 2.3)
        elif kind == "signatures":
            roles = b.get("roles") or [t("vis.model.sign")]
            cw = w / len(roles)
            for k, role in enumerate(roles):
                x0 = x + k * cw
                frame(x0, y, x0 + cw, y + h)
                write(x0 + 1.5, y + 4.0, role, 2.5)
                lines.append((m(x0 + 3.0, y + h - 3.0), m(x0 + cw - 3.0, y + h - 3.0)))
        elif kind == "legend":
            write(x, y + 3.0, t("vis.model.legend"), 2.3)
            for k, part in enumerate(lines_of(t("vis.model.legend_text"), w, 2.1)[:3]):
                write(x, y + 6.5 + k * 3.0, part, 2.1)
        elif kind == "custom":
            label_text = str(b.get("label") or "")
            frame(x, y, x + w, y + h)
            write(x + 1.5, y + 3.5, label_text, 2.3)
            own = values.get("custom." + label_text)
            if own:
                write(x + 1.5, y + h - 2.0, _clip(own, w - 3.0, 3.0), 3.0)
    drawing = Drawing(title)
    drawing.lines = np.array(lines, dtype=float).reshape(-1, 2, 2)
    drawing.annotations = ann
    drawing.images = images
    drawing.frame = (0.0, -_m(ah), _m(aw), 0.0)
    drawing.unscaled = True
    return drawing


def label(doc, kind, ref_text):
    """A view's name on its sheet."""
    parts = parse(ref_text)
    if kind == KIND_VIEW and len(parts) == 3:
        return "{} — {}".format(parts[1], t("vis.view." + parts[2]))
    if kind == KIND_CARD and len(parts) >= 2:
        return t("vis.card_title", code=parts[1])
    if kind in (KIND_SUMMARY, KIND_GALLERY):
        entry = state(doc)["maps"].get(parts[0]) if parts else None
        return entry.get("title") if entry else ref_text
    if kind == KIND_MODEL:                              # (0.720: no name under a model's texts)
        return ""
    return ref_text


def of_view(doc, kind, ref_text, title):
    if kind == KIND_VIEW:
        return view_drawing(doc, ref_text, title)
    if kind == KIND_CARD:
        return card_drawing(doc, ref_text, title)
    if kind == KIND_SUMMARY:
        return summary_drawing(doc, ref_text, title)
    if kind == KIND_GALLERY:
        return gallery_drawing(doc, ref_text, title)
    if kind == KIND_MODEL:
        return model_drawing(doc, ref_text, title)
    return None


# ---------------------------------------------------------------- updating, issuing, comparing (§20, §21)

def outdated(doc, key):
    """The codes of a map whose pieces changed since it was made (or issued): [code] — and those gone, and new
    pieces not in it."""
    entry = state(doc)["maps"].get(key)
    if entry is None:
        return [], [], []
    now = {g["code"]: g for g in build(doc, entry.get("spec") or {})}
    kept = entry.get("groups") or {}
    issued = (entry.get("issued") or [{}])[-1].get("groups") if entry.get("issued") else None
    base = issued if issued is not None else kept
    changed = sorted((c for c in now if c in base and base[c].get("fingerprint") != now[c]["fingerprint"]),
                     key=codes_core.sort_key)
    gone = sorted((c for c in base if c not in now), key=codes_core.sort_key)
    new = sorted((c for c in now if c not in base), key=codes_core.sort_key)
    return changed, gone, new


def compare(doc, key):
    """What changed in each component since the map was last issued (else since it was made) (§21): [{"code",
    "state" (changed / new / gone), "changes" [(what, before, now)], "quote" (needs a new price), "fabrication"
    (needs its fabrication checked again)}]."""
    entry = state(doc)["maps"].get(key)
    if entry is None:
        return []
    now = {g["code"]: g for g in build(doc, entry.get("spec") or {})}
    base = (entry.get("issued") or [{}])[-1].get("groups") if entry.get("issued") else entry.get("groups") or {}
    out = []
    for code in sorted(set(now) | set(base), key=codes_core.sort_key):
        before = (base.get(code) or {}).get("facts") or {}
        if code not in base:
            out.append({"code": code, "state": "new", "changes": [], "quote": True, "fabrication": True})
            continue
        if code not in now:
            out.append({"code": code, "state": "gone", "changes": [], "quote": True, "fabrication": True})
            continue
        facts = now[code]["facts"]
        changes = []
        for what in ("sizes", "material", "cutouts", "count", "location", "members", "signature", "manual"):
            a, b = before.get(what), facts.get(what)
            if json.dumps(a, sort_keys=True, default=str) != json.dumps(b, sort_keys=True, default=str):
                changes.append((what, a, b))
        if changes:
            geometry = any(w in ("sizes", "cutouts", "signature") for w, _a, _b in changes)
            out.append({"code": code, "state": "changed", "changes": changes,
                        "quote": geometry or any(w in ("material", "count") for w, _a, _b in changes),
                        "fabrication": geometry or any(w == "material" for w, _a, _b in changes)})
    return out


def issue(doc, key, text=""):
    """The map issued (§20): its groups as they are now kept as a revision (01, 02…) — never changed afterwards —
    and the revision written on its sheets. Returns the revision's code."""
    st = state(doc)
    entry = st["maps"].get(key)
    if entry is None:
        raise KeyError(key)
    groups = build(doc, entry.get("spec") or {}, st)
    revs = entry.get("issued") or []
    code = "{:02d}".format(len(revs) + 1)
    today = datetime.date.today().isoformat()
    after = json.loads(json.dumps(st))
    after["maps"][key]["issued"] = revs + [{"rev": code, "date": today, "text": text or t("vis.issue_text"),
                                            "groups": {g["code"]: {"fingerprint": g["fingerprint"],
                                                                   "facts": g["facts"]} for g in groups}}]
    after["maps"][key]["groups"] = {g["code"]: {"members": g["members"], "signature": g["signature"],
                                                "fingerprint": g["fingerprint"], "facts": g["facts"]}
                                    for g in groups}
    write_state(doc, after, t("vis.undo.issue"))
    uids = set((entry.get("sheets") or {}).values())

    def change(d):
        for s in d.sheets:
            if s.uid in uids:
                s.revisions = list(s.revisions) + [{"code": code, "date": today, "text": text or t("vis.issue_text")}]
    doc._views_command(t("vis.undo.issue"), change)
    return code


def set_manual(doc, code, field_key, text):
    """A value of a component entered by hand (§6), kept by its code: «» takes it away."""
    return set_manuals(doc, code, {field_key: text})


def custom_key(key):
    """(0.720) A field of a ficha model's own («custom.<its label>»: «custom.Prazo de entrega»)."""
    return isinstance(key, str) and key.startswith("custom.") and 0 < len(key) - 7 <= 60


def set_manuals(doc, code, values):
    """(0.719) Values of a component entered by hand (§6), kept by its code — {field: text}, «» takes one away: the
    «Completar ficha» window's fields in one undo step."""
    bad = [k for k in values if k not in fl.MANUAL and not custom_key(k)]
    if bad:
        raise ValueError(bad[0])
    st = state(doc)
    after = json.loads(json.dumps(st))
    own = dict(after["manual"].get(code) or {})
    for field_key, text in values.items():
        if str(text or "").strip():
            own[field_key] = str(text).strip()
        else:
            own.pop(field_key, None)
    if own:
        after["manual"][code] = own
    else:
        after["manual"].pop(code, None)
    return write_state(doc, after, t("vis.undo.manual"))


def set_front(doc, guid, quarter):
    """Another face of a piece taken as its front (§8): its turn in quarters from the one the program chose."""
    st = state(doc)
    after = json.loads(json.dumps(st))
    q = int(quarter) % 4
    if q:
        after["front"][guid] = q
    else:
        after["front"].pop(guid, None)
    return write_state(doc, after, t("vis.undo.front"))


def where(doc, guid):
    """The maps a piece is in: [(map key, code, sheet uid)] — from the model to its ficha (§14)."""
    st = state(doc)
    code = (st.get("codes") or {}).get(guid)
    out = []
    for key, entry in (st.get("maps") or {}).items():
        for c, g in (entry.get("groups") or {}).items():
            if guid in (g.get("members") or ()):
                out.append((key, c, (entry.get("sheets") or {}).get(c, "")))
    if not out and code:
        out.append(("", code, ""))
    return out


def checks(doc, key):
    """The checks of a map before it is published (§26): [fields.Finding]."""
    entry = state(doc)["maps"].get(key)
    if entry is None:
        return []
    spec = entry.get("spec") or {}
    groups = build(doc, spec)
    changed, gone, _new = outdated(doc, key)
    seen, dup = {}, []
    for g in groups:
        if g["code"] in seen:
            dup.append(g["code"])
        seen[g["code"]] = True
    return fl.check(groups, int(spec.get("level") or 3), outdated=changed + gone, duplicates=dup)


# ---------------------------------------------------------------- pages and files (§22)

def sheets_of(doc, key, codes=None):
    """The sheets of a map, the collective table first, then the fichas by code (only these codes when given)."""
    entry = state(doc)["maps"].get(key) or {}
    uids = entry.get("sheets") or {}
    asked = (entry.get("spec") or {}).get("order") or "code"
    rank = {}
    if asked != "code":                                 # (0.718) the fichas in the map's own order
        rank = {g["code"]: k for k, g in enumerate(ordered(list(_built(doc, key).values()), asked))}
    order = sorted(uids.items(), key=lambda kv: (0, 0, kv[0]) if kv[0].startswith("_summary_") else
                   (1, rank.get(kv[0], 0), codes_core.sort_key(kv[0])))
    out = []
    for slot, uid in order:
        if codes is not None and slot not in codes:
            continue
        sheet = next((s for s in doc.sheets if s.uid == uid), None)
        if sheet is not None:
            out.append(sheet)
    return out


def pages(doc, sheets, private=False):
    """[(sheet, [(drawing, Frame, label)], title block texts)] of sheets, made without the window (the model as it is
    now). private: the client's name and the site left out of the title block (§19: a supplier's copy)."""
    from . import drawings
    from . import sheets as sheets_model
    sheets_model.use_company(doc.title_block.get(sheets_model.COMPANY_KEY))
    project = os.path.splitext(os.path.basename(doc.path))[0] if getattr(doc, "path", "") else t("app.untitled")
    out = []
    for sheet in sheets:
        got = [drawings.of_view(doc, v.kind, v.ref, "") for v in sheet.views]
        frames = sheets_model.layout(sheet, [sheets_model.extent(d) for d in got],
                                     [doc.view_settings((v.kind, v.ref)).scale for v in sheet.views],
                                     len(doc.title_block.get(sheets_model.EXTRA_KEY) or ()))
        placed = [(d, f, label(doc, v.kind, v.ref) if v.kind in KINDS else None)
                  for d, f, v in zip(got, frames, sheet.views) if f is not None]
        block = dict(doc.title_block)
        if private:
            for k in ("client", "site"):
                block[k] = ""
        texts = sheets_model.title_texts(block, sheet.name, sheets_model.number_of(doc.sheets, sheet,
                                                                                    doc.title_block),
                                         project, sheet.revisions, len(doc.sheets))
        out.append((sheet, placed, texts))
    return out


def _slug(text):
    import unicodedata
    plain = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^A-Za-z0-9]+", "_", plain).strip("_").upper()


def file_names(doc, key):
    """{"map": MAPA_BANCADAS[_REV01], code: BC-001_IS_SUITE…} — the files' names (§22)."""
    entry = state(doc)["maps"].get(key) or {}
    spec = entry.get("spec") or {}
    revs = entry.get("issued") or []
    rev = "_REV{}".format(revs[-1]["rev"]) if revs else ""
    what = _slug(cats.name(spec.get("category") or "outro", lang(), plural=True))
    head = {"quote": "CONSULTA", "client": "CATALOGO", "catalogue": "CATALOGO", "fabrication": "FABRICO",
            "installation": "INSTALACAO", "supplier": "FORNECEDOR"}.get(spec.get("purpose"), "MAPA")
    out = {"map": "{}_{}{}".format(head, what, rev)}
    for code, g in _built(doc, key).items():
        rooms = [room_name(c.room_info) for c in g["components"] if c.room]
        place = _slug(rooms[0].split(" ", 1)[-1]) if len(set(rooms)) == 1 and rooms else ""
        out[code] = "{}_{}".format(code, place) if place else code
    return out


def export(doc, key, folder, formats=("pdf",), each=False):
    """A map written to `folder` (§22): «pdf» all its sheets in one file (each: and a file a ficha), «xlsx» and «csv»
    its collective table (a quote's with its blank columns). Returns [paths]."""
    entry = state(doc)["maps"].get(key)
    if entry is None:
        raise KeyError(key)
    os.makedirs(folder, exist_ok=True)
    names = file_names(doc, key)
    spec = entry.get("spec") or {}
    private = (spec.get("purpose") in ("quote", "supplier"))
    written = []
    if "pdf" in formats:
        from ..ui import pdf
        from .. import __version__
        credit = "ArqSynth BIM {}".format(__version__)
        made = pages(doc, sheets_of(doc, key), private)
        if made:
            path = os.path.join(folder, names["map"] + ".pdf")
            pdf.write_sheets(path, made, credit)
            written.append(path)
        if each:
            for code in sorted(_built(doc, key), key=codes_core.sort_key):
                one = pages(doc, sheets_of(doc, key, codes={code}), private)
                if one:
                    path = os.path.join(folder, names.get(code, code) + ".pdf")
                    pdf.write_sheets(path, one, credit)
                    written.append(path)
    groups = sorted(_built(doc, key).values(), key=lambda g: codes_core.sort_key(g["code"]))
    header, rows = summary_rows(groups, spec)
    if "csv" in formats:
        import csv
        path = os.path.join(folder, names["map"] + ".csv")
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(header)
            w.writerows(rows)
        written.append(path)
    if "xlsx" in formats:
        from openpyxl import Workbook
        from openpyxl.styles import Font
        wb = Workbook()
        ws = wb.active
        ws.title = _slug(entry.get("title") or "mapa")[:31] or "MAPA"
        ws.append([entry.get("title") or ""])
        ws.append(header)
        for cell in ws[2]:
            cell.font = Font(bold=True)
        for row in rows:
            ws.append(row)
        for k, col in enumerate(header):
            ws.column_dimensions[ws.cell(row=2, column=k + 1).column_letter].width = max(
                [len(str(col))] + [len(str(r[k])) for r in rows]) + 2
        path = os.path.join(folder, names["map"] + ".xlsx")
        wb.save(path)
        written.append(path)
    return written
