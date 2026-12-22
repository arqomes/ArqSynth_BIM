"""(0.677) AutoFurnishing's side of the document (docs/ARQSYNTH_AUTOFURNISHING.md §4, §8): a room of the project
read as furniture sees it (core/furnish/room.Room) — its useful outline, its doors with the way they open, its
windows with their sills, what stands in it —, an arrangement made into the program's own elements (loose pieces,
wardrobes), and what the architect did kept.

Every piece the program places says how it was made (ArqSynth_Parametros «Mobilar»: the room, its place in the
arrangement, where it was put). Placed again: a piece of the program's still where it was put is the program's to
move; one the architect moved, resized or changed is the architect's and stays; one placed by hand always was."""

import json
import math

import numpy as np

from ..core import cabinets as core_cab
from ..core import loose_furniture as core_loose
from ..core.furnish import objects as objs
from ..core.furnish.room import Item, Opening, Room, rectangle
from ..i18n import lang

STAMP = "Mobilar"               # the parameter a piece of the program's says how it was made in
CHOICE = "MobilarEscolha"       # (0.681) the parameter a room says which arrangement the architect chose in
LOCK = "MobilarTrancada"        # (0.682) the parameter a piece of the program's the architect locked says so in
NEAR, TURNED = 2e-3, 0.2        # m, degrees: a piece nearer than this to where it was put has not been moved
REACH = 0.60                    # m: an opening this far from a room's outline is not one of its own
WARDROBE_DEPTH = 0.60           # m: a wardrobe's carcass and fronts (core/cabinets: 0.58 + 0.018)
# what stands on a room's floor (its walls and columns are its outline already)
STANDING = ("IfcFurniture", "IfcSystemFurnitureElement", "IfcFurnishingElement", "IfcSanitaryTerminal",
            "IfcElectricAppliance", "IfcBurner", "IfcBuildingElementProxy", "IfcStair", "IfcStairFlight", "IfcRamp",
            "IfcTransportElement", "IfcTank", "IfcPump")
APPLIANCES = ("IfcElectricAppliance", "IfcBurner")     # (0.680) a kitchen's: core/appliances


def library():
    """The objects the program knows, with the user's own over them (`<suite>/mobilar/objetos.json`):
    (Library, [what the file has wrong])."""
    import os
    try:
        from arqsynth_templates.paths import suite_dir
        path = os.path.join(suite_dir(), "mobilar", "objetos.json")
    except Exception:                                   # noqa: BLE001  (no suite folder: the program's own)
        return objs.own(), []
    return objs.read(path)


def programmes(known):
    """The equipment programmes, the user's own over the program's (`<suite>/mobilar/programas.json`):
    ({key: Programme}, [what the file has wrong])."""
    import os
    from ..core.furnish import programs
    try:
        from arqsynth_templates.paths import suite_dir
        path = os.path.join(suite_dir(), "mobilar", "programas.json")
    except Exception:                                   # noqa: BLE001
        return programs.own(known), []
    return programs.read(path, known)


# ---------------------------------------------------------------- the stamp

def stamp_of(doc, guid):
    """How AutoFurnishing made an element ({room, need, slot, unit, x, y, a, w, d, h}), or None: made by hand."""
    e = doc.ifc.by_guid(guid)
    if e is None:
        return None
    raw = doc.ifc._params(e).get(STAMP)
    if not raw:
        return None
    try:
        found = json.loads(raw)
    except (TypeError, ValueError):
        return None
    return found if isinstance(found, dict) and found.get("room") else None


def choice_of(doc, room_guid):
    """(0.681) The arrangement the architect chose for a room, among those AutoFurnishing found (its signature —
    core/furnish/layout.signature), or "": the best one."""
    e = doc.ifc.by_guid(room_guid)
    return str(doc.ifc._params(e).get(CHOICE) or "") if e is not None else ""


def locked(doc, guid):
    """(0.682) Whether the architect locked a piece: it stays where it is, the rest is arranged round it."""
    e = doc.ifc.by_guid(guid)
    return bool(e is not None and doc.ifc._params(e).get(LOCK))


def set_locked(doc, guids, on, label):
    """(0.682) Pieces locked or unlocked, in one undo step (none: nothing to change). Returns those changed."""
    from .document import IfcCommand
    change = [g for g in guids if doc.ifc.by_guid(g) is not None and locked(doc, g) != bool(on)]
    if not change:
        return []

    def action(ifc):
        for guid in change:
            ifc._set_params(ifc.by_guid(guid), {LOCK: "1" if on else ""})

    doc.execute(IfcCommand(label, action, touched=list(change)))
    return change


def _stamp(room, need, part, unit, place):
    (x, y), angle, (w, d, h) = place
    return json.dumps({"room": room, "need": need, "slot": part, "unit": unit, "x": round(x, 4), "y": round(y, 4),
                       "a": round(angle % 360.0, 3), "w": round(w, 4), "d": round(d, 4), "h": round(h, 4)},
                      sort_keys=True)


def _same_place(stamp, piece):
    """Whether a piece is still as the program put it: where, turned how, of what size."""
    x, y, angle, (w, d, h) = piece
    turn = abs((float(stamp.get("a", 0.0)) - angle + 180.0) % 360.0 - 180.0)
    return (math.hypot(float(stamp.get("x", 0.0)) - x, float(stamp.get("y", 0.0)) - y) < NEAR and turn < TURNED
            and all(abs(float(stamp.get(k, 0.0)) - v) < NEAR for k, v in (("w", w), ("d", d), ("h", h))))


# ---------------------------------------------------------------- reading

def _piece(doc, obj, known):
    """An element as a piece the library knows: (object key, x, y, angle, (w, d, h)) in the pieces' own frame (x
    across, its front towards −y) — or None: not one of the program's pieces."""
    ifc = doc.ifc
    e = ifc.by_guid(obj.id)
    if e is None or obj.ifc_class not in ("IfcFurniture", "IfcSanitaryTerminal") + APPLIANCES:
        return None
    params = ifc._params(e)
    m = ifc.placement(obj.id)
    x_dir = np.asarray(m[:3, 0], dtype=float)
    angle = math.degrees(math.atan2(x_dir[1], x_dir[0])) % 360.0
    if obj.ifc_class == "IfcSanitaryTerminal" or obj.ifc_class in APPLIANCES:
        # (0.679) a sanitary fixture of the program's: its origin the middle of its back, its body towards its
        # +y — half a turn from the loose pieces', as a cabinet; (0.680) a kitchen's appliance: the same
        if obj.ifc_class in APPLIANCES:
            found = known.of_piece("appliance", params.get("Aparelho")) if params.get("Elemento") == "appliance" \
                else None
        else:
            found = known.of_piece("fixture", params.get("Louca")) if ifc.kind_of(obj.id) == "fixture" else None
        if found is None:
            return None
        w, d, h = found.size
        centre = np.asarray(m[:3, 3], dtype=float) + np.cross((0.0, 0.0, 1.0), x_dir) * d / 2.0
        return found.key, float(centre[0]), float(centre[1]), (angle + 180.0) % 360.0, (w, d, h)
    if params.get("Elemento") == "loose" and params.get("Peca") in core_loose.PIECES:
        found = known.of_piece("loose", params["Peca"])
        if found is None:
            return None
        p = ifc.loose_params(obj.id)
        return found.key, float(m[0, 3]), float(m[1, 3]), angle, (p["width"], p["depth"], p["height"])
    if params.get("Elemento") == "cabinet":
        cabinet = ifc.cabinet_params(obj.id)
        found = known.of_piece("cabinet", cabinet.kind)
        if found is None or cabinet.arm:
            return None
        # (a cabinet's own frame: its origin the left end of its back, its body towards its +y — the other way
        # round from the loose pieces': half a turn, and its middle half its depth in front of its back)
        y_dir = np.cross((0.0, 0.0, 1.0), x_dir)
        depth = found.size[1]
        centre = np.asarray(m[:3, 3], dtype=float) + x_dir * cabinet.width / 2.0 + y_dir * depth / 2.0
        return (found.key, float(centre[0]), float(centre[1]), (angle + 180.0) % 360.0,
                (float(cabinet.width), depth, float(cabinet.top)))
    return None


def _hull(obj):
    """An element's footprint from its mesh: the convex outline of its points in plan — its own shape is not gone
    through again for every position tried."""
    from shapely.geometry import MultiPoint
    verts = np.asarray(obj.mesh.verts, dtype=float)
    if len(verts) < 3:
        return None
    hull = MultiPoint([(float(x), float(y)) for x, y in verts[:, :2]]).convex_hull
    return hull if hull.geom_type == "Polygon" and hull.area > 1e-6 else None


def _items(doc, guid, storey, level, floor, known):
    """What stands in a room: [Item] — the pieces the library knows with their sizes and frame, the rest by their
    footprint; each with how the program made it, when it did."""
    out = []
    for obj in list(doc.objects.values()):
        if not getattr(obj, "is_bim", False) or getattr(obj, "mesh", None) is None:
            continue
        if obj.ifc_class not in STANDING or obj.storey != storey:
            continue
        if obj.ifc_class == "IfcSystemFurnitureElement" and doc.ifc.kind_of(obj.id) == "worktop":
            continue                                    # (0.680: it is its base units', which are read)
        bounds = obj.mesh.bounds()
        if bounds is None:
            continue
        lo, hi = (np.asarray(c, dtype=float) for c in bounds)
        piece = _piece(doc, obj, known)
        if piece is not None:
            key, x, y, angle, (w, d, h) = piece
            poly = rectangle(x, y, angle, -w / 2.0, -d / 2.0, w / 2.0, d / 2.0)
        else:
            poly = _hull(obj)
        if poly is None or not poly.intersects(floor) or poly.intersection(floor).area < 0.5 * poly.area:
            continue
        stamp = stamp_of(doc, obj.id)
        item = Item(obj.id, [(float(px), float(py)) for px, py in poly.exterior.coords[:-1]],
                    height=float(hi[2] - level), base=float(lo[2] - level), name=obj.name or "")
        if piece is not None:
            item.piece, item.x, item.y, item.angle, item.size = key, x, y, angle, (w, d, h)
        item.locked = stamp is not None and locked(doc, obj.id)     # (0.682: «this one stays»)
        if stamp is not None and stamp.get("room") == guid and piece is not None \
                and _same_place(stamp, piece[1:]) and not item.locked:
            item.fixed, item.auto = False, stamp            # (the program's, as it put it: its own to move)
        else:
            item.auto = stamp                               # (None: by hand; else: the program's, moved since)
        out.append(item)
    return out


def _operation(doc, guid):
    import ifcopenshell.util.element
    e = doc.ifc.by_guid(guid)
    type_ = ifcopenshell.util.element.get_type(e) if e is not None else None
    return str(getattr(type_, "OperationType", None) or getattr(e, "OperationType", None) or "")


def _opening(doc, guid, floor, kind):
    """A door or a window as the room has it: its jambs on the room's outline, its sill and top, the way it opens
    — or None: not on this room's outline."""
    from shapely.geometry import Point
    try:
        st = doc.ifc.filling_state(guid)
    except Exception:                                   # noqa: BLE001  (not one of the program's, or in no wall)
        return None, None
    if st.get("curved"):
        return None, "curved"
    frame = st["frame"]
    ring = floor.exterior
    best = None
    for y in (frame.y0, frame.y1):                      # (the wall's face on the room's side: the nearer one)
        a = np.asarray(frame.to_world((st["s"], y, frame.z0)), dtype=float)[:2]
        b = np.asarray(frame.to_world((st["s"] + st["width"], y, frame.z0)), dtype=float)[:2]
        far = max(ring.distance(Point(*a)), ring.distance(Point(*b)))
        if best is None or far < best[0]:
            best = (far, a, b)
    far, a, b = best
    if far > REACH:
        return None, None
    a, b = (ring.interpolate(ring.project(Point(*p))) for p in (a, b))
    a, b = (float(a.x), float(a.y)), (float(b.x), float(b.y))
    if math.hypot(b[0] - a[0], b[1] - a[1]) < 0.2:      # (round a corner: not an opening of this room's side)
        return None, None
    found = Opening(kind, guid, a, b, sill=float(st["sill"]), head=float(st["sill"] + st["height"]),
                    name=getattr(doc.get(guid), "name", "") or "")
    note = None
    if kind == "door":
        operation = _operation(doc, guid).upper()
        if "SLIDING" in operation or "ROLLINGUP" in operation or "REVOLVING" in operation:
            found.swing = "slide"
        else:
            try:
                towards, _hinge = doc.ifc.door_swing_points(guid)
                inside = floor.buffer(0.05).contains(Point(*towards))
            except Exception:                           # noqa: BLE001
                inside, note = True, "swing_unknown"
            found.swing = "in" if inside else "out"
            hinge = None
            try:
                hinge = doc.ifc.door_hinge(guid)
            except Exception:                           # noqa: BLE001
                hinge = None
            if hinge is not None:
                h = np.asarray(hinge[0], dtype=float)[:2]
                found.hinge = a if math.hypot(h[0] - a[0], h[1] - a[1]) <= math.hypot(h[0] - b[0], h[1] - b[1]) \
                    else b
            elif found.swing == "in" and "DOUBLE" not in operation:
                found.swing, note = "unknown", "swing_unknown"      # (read as the most it may sweep, and said)
    return found, note


def read_room(doc, guid, facts=None, known=None):
    """A room of the project as furniture sees it (core/furnish/room.Room), or None (not a room). Its items: what
    stands in it — `fixed` False for the pieces AutoFurnishing placed that are still as it put them."""
    from ..verify import reader
    from . import program_rules
    facts = facts if facts is not None else reader.read(doc)
    fact = facts.rooms.get(guid)
    info = facts.infos.get(guid)
    if fact is None or info is None:
        return None
    known = known if known is not None else library()[0]
    room = Room(guid, [(float(x), float(y)) for x, y in fact.outline],
                [[(float(x), float(y)) for x, y in hole] for hole in fact.holes or ()],
                name=fact.name or "", use=program_rules.room_uses(doc, facts).get(guid, ""),
                height=float(info.get("height") or 2.6))
    floor = room.polygon
    for door, sides in sorted((facts.sides or {}).items()):
        if guid in sides:
            found, note = _opening(doc, door, floor, "door")
            if found is not None:
                room.openings.append(found)
            if note:
                room.notes.append((note, door))
    for window, sides in sorted((facts.window_sides or {}).items()):
        obj = doc.get(window)
        if guid in sides and obj is not None and obj.ifc_class == "IfcWindow":
            found, note = _opening(doc, window, floor, "window")
            if found is not None:
                room.openings.append(found)
            if note:
                room.notes.append((note, window))
    room.items = _items(doc, guid, fact.storey, float(fact.level), floor, known)
    if not room.doors():
        room.notes.append(("no_door", guid))
    return room


def rooms_of(doc, storeys=None, rooms=None, facts=None):
    """The GlobalIds of the rooms asked for — these, or those of these storeys, or all —, inside ones only, in the
    order of their storeys' levels and their numbers."""
    from ..verify import reader
    facts = facts if facts is not None else reader.read(doc)
    levels = {g: z for g, _n, z in doc.storeys()}
    found = []
    for guid, fact in facts.rooms.items():
        if rooms and guid not in rooms:
            continue
        if storeys and fact.storey not in storeys:
            continue
        if fact.external and not rooms:
            continue
        info = facts.infos.get(guid) or {}
        found.append((levels.get(fact.storey, 0.0), str(info.get("number") or "").zfill(6), fact.name or "", guid))
    return [g for _z, _n, _name, g in sorted(found)]


# ---------------------------------------------------------------- making

def pieces_of(scene, layout, room_guid):
    """An arrangement as the pieces to make: [{need, slot, unit, obj (SmartObject), x, y, angle, size}]."""
    out = []
    for thing in layout.placed:
        for part, obj, (x, y), angle, size in thing.unit.places(scene.library, thing.x, thing.y, thing.angle):
            out.append({"need": thing.need.slot, "slot": part.slot, "unit": thing.unit.key, "obj": obj,
                        "x": float(x), "y": float(y), "angle": float(angle) % 360.0, "size": tuple(size),
                        "room": room_guid, "make": dict(part.make)})
    return out


def _make(ifc, piece, level, storey, language):
    """One piece made in the IFC, stamped: its GlobalId."""
    obj, (w, d, h) = piece["obj"], piece["size"]
    x, y, angle = piece["x"], piece["y"], piece["angle"]
    if obj.maker == "cabinet":
        a = math.radians(angle)
        back = np.array((x - math.sin(a) * d / 2.0, y + math.cos(a) * d / 2.0, level))   # (its +y: its back)
        cabinet = core_cab.Cabinet.of(obj.piece, width=w, **(piece.get("make") or {}))
        from ..i18n import t
        name = "{} {}".format(t("elem.cabinet." + cabinet.kind),
                              sum(1 for c in ifc.cabinets().values() if c.kind == cabinet.kind) + 1)
        element = ifc.add_cabinet(back, (angle + 180.0) % 360.0, cabinet, name, language, storey=storey)
    elif obj.maker == "fixture":
        a = math.radians(angle)
        back = np.array((x - math.sin(a) * d / 2.0, y + math.cos(a) * d / 2.0, level))
        from ..i18n import t
        name = "{} {}".format(t("elem.fixture." + obj.piece), ifc.count("IfcSanitaryTerminal") + 1)
        element = ifc.add_fixture(back, (angle + 180.0) % 360.0, obj.piece, name, storey=storey)
    elif obj.maker == "appliance":                      # (0.680) a kitchen's: its back's middle, as a fixture
        a = math.radians(angle)
        back = np.array((x - math.sin(a) * d / 2.0, y + math.cos(a) * d / 2.0, level))
        from ..i18n import t
        n = sum(1 for cls in APPLIANCES for e in ifc.file.by_type(cls)
                if ifc._params(e).get("Aparelho") == obj.piece) + 1
        element = ifc.add_appliance(back, (angle + 180.0) % 360.0, obj.piece,
                                    "{} {}".format(t("appliance." + obj.piece), n), language, storey=storey)
    else:
        label = core_loose.PIECES[obj.piece][2][0 if language == "pt" else 1]
        n = sum(1 for e in ifc.file.by_type("IfcFurniture") if ifc._params(e).get("Peca") == obj.piece) + 1
        own = core_loose.defaults(obj.piece)
        element = ifc.add_loose(obj.piece, np.array((x, y, level)), angle, "{} {}".format(label, n), language,
                                storey=storey, width=None if abs(w - own[0]) < 1e-9 else w)
    ifc._set_params(element, {STAMP: _stamp(piece["room"], piece["need"], piece["slot"], piece["unit"],
                                            ((x, y), angle, (w, d, h)))})
    return element.GlobalId


def _as_wanted(item, piece):
    """Whether a piece of the program's standing in a room is the one an arrangement wants there."""
    return (item.auto.get("need") == piece["need"] and item.auto.get("slot") == piece["slot"]
            and item.piece == piece["obj"].key
            and _same_place(item.auto, (piece["x"], piece["y"], piece["angle"], piece["size"])))


def stands(there, wanted):
    """(0.682) Whether an arrangement is the one standing: each piece it wants is there, and nothing else of the
    program's is."""
    left = list(there)
    for piece in wanted:
        same = next((item for item in left if _as_wanted(item, piece)), None)
        if same is None:
            return False
        left.remove(same)
    return not left


def apply(doc, changes, label, choices=None):
    """Arrangements made into elements, in one undo step. changes: [(room GlobalId, storey GlobalId, level, [the
    program's pieces there now — Items —], [the pieces wanted — pieces_of])]. A piece there that is wanted as it is
    stays the element it is; the others of the program's go, the new ones are made. Returns (made [GlobalId], gone
    [GlobalId], kept — how many stayed); nothing to do: no step. (0.681) choices: {room GlobalId: the arrangement
    chosen for it — a signature, "" for the best}, written on the rooms in the same step."""
    choices = dict(choices or {})
    from .document import IfcCommand
    language = lang()
    remove, make, kept, tops = [], [], 0, []

    def bench(piece):                                   # (0.680) a kitchen's base unit: a worktop goes over them
        return piece["obj"].maker == "cabinet" and piece["obj"].piece == "base"

    for _room, storey, level, there, wanted in changes:
        left = list(there)
        stay, new = [], []
        for piece in wanted:
            same = next((item for item in left if _as_wanted(item, piece)), None)
            if same is not None:
                left.remove(same)
                kept += 1
                if bench(piece):
                    stay.append(same.key)
            else:
                make.append((piece, level, storey))
                if bench(piece):
                    new.append(len(make) - 1)
        remove += [item.key for item in left]
        if new:
            tops.append((stay, new))
    if not remove and not make and not choices:
        return [], [], kept

    def action(ifc):
        for guid, text in choices.items():
            room = ifc.by_guid(guid)
            if room is not None:
                ifc._set_params(room, {CHOICE: str(text)})
        if remove:
            ifc.remove(list(remove))
        made = [_make(ifc, piece, level, storey, language) for piece, level, storey in make]
        from ..i18n import t
        for stay, new in tops:                          # (0.680) one worktop over a bench's base units: over those
            for guid in list(ifc.worktops()):           # that stayed and the new ones — the one there was, made again
                if set(ifc.worktop_hosts(guid)) & set(stay):
                    ifc.remove([guid])
            hosts = sorted(stay + [made[k] for k in new])
            made.append(ifc.add_worktop(hosts, "{} {}".format(t("elem.worktop"), len(ifc.worktops()) + 1),
                                        language).GlobalId)
        return made

    made = doc.execute(IfcCommand(label, action, touched=list(choices))).result or []
    return list(made), list(remove), kept
