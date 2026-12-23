"""(0.628) The bathrooms' volumes (chapter G, step 2, of docs/PLANO-RECURSOS-EM-FALTA.md): round each bath and
shower the RTIEBT (section 701) sets volumes where electrical equipment is restricted —

- volume 1: over the bath or the shower tray itself;
- volume 2: REACH (0,60 m) beyond it, inside the room (a wall ends it);

both up to HEIGHT (2,25 m) above the floor. A socket, a switch or a junction box inside one of them is not allowed
(but for the special cases the regulation lists: a shaver socket with its own transformer…) — the Verifier warns of
each, the plan draws volume 2's outline so one sees where not to put them.

Read from the Verifier's reader (the baths and showers of each room). The measures were written from memory: to
confirm (docs/VALORES-A-CONFIRMAR.md)."""

import numpy as np

REACH = 0.60                                # m: volume 2 beyond the bath or shower
HEIGHT = 2.25                               # m above the floor: the volumes' top
WET = ("bath", "shower")                    # the reader's kinds of fixture the volumes are round
NEAR = 0.06                                 # m: a point on the wall's face counts as in the room's volume
# the electrical points that may not be in them (ifc/electrical.POINTS' kinds): sockets, switches, boxes
RESTRICTED = ("outlet", "outlet_double", "outlet_counter", "data_outlet", "switch", "switch_two_way", "junction_box",
              "tv_outlet", "telecom_cabinet")           # (0.733)


def _footprint(obj):
    """A fixture's plan outline (the hull of its shape), or None."""
    from shapely.geometry import MultiPoint
    verts = getattr(getattr(obj, "mesh", None), "verts", None)
    if verts is None or len(verts) < 3:
        return None
    hull = MultiPoint([(float(p[0]), float(p[1])) for p in verts]).convex_hull
    return hull if hull.geom_type == "Polygon" and not hull.is_empty else None


def volumes(doc, facts=None):
    """[(the bath's or shower's GlobalId, its room's, volume 1 (a shapely polygon: its footprint), volume 2 (REACH
    round it, within the room))] of every bath and shower inside a room."""
    from shapely.geometry import Polygon
    from ..verify import reader
    facts = facts if facts is not None else reader.read(doc)
    out = []
    for room_guid, inside in facts.inside.items():
        room = facts.rooms.get(room_guid)
        if room is None:
            continue
        try:
            poly = Polygon(room.outline, [h for h in room.holes or () if len(h) >= 3])
        except (ValueError, TypeError):
            continue
        if not poly.is_valid:
            poly = poly.buffer(0)
        for guid, kind in inside:
            if kind not in WET:
                continue
            foot = _footprint(doc.get(guid))
            if foot is None:
                continue
            around = foot.buffer(REACH).intersection(poly.buffer(NEAR))
            if not around.is_empty:
                out.append((guid, room_guid, foot, around))
    return out


def points_inside(doc, facts=None):
    """{room GlobalId: [(the point's GlobalId, 1 | 2)]}: the sockets, switches and boxes inside a bath's or shower's
    volume (below HEIGHT), each once (in volume 1 rather than 2)."""
    from shapely.geometry import Point
    from ..verify import reader
    from .drawings import ELECTRICAL
    facts = facts if facts is not None else reader.read(doc)
    found = volumes(doc, facts)
    if not found:
        return {}
    by_storey = {}
    for o in doc.objects.values():
        if getattr(o, "is_bim", False) and o.ifc_class in ELECTRICAL and getattr(o, "mesh", None) is not None:
            by_storey.setdefault(o.storey, []).append(o)
    levels = {g: float(z) for g, _n, z in doc.storeys()}
    out = {}
    for _fixture, room_guid, one, two in found:
        room = facts.rooms[room_guid]
        level = levels.get(room.storey, float(room.level))
        for o in by_storey.get(room.storey, ()):
            bounds = o.mesh.bounds()
            if bounds is None:
                continue
            lo, hi = np.asarray(bounds[0], dtype=float), np.asarray(bounds[1], dtype=float)
            if float(lo[2]) - level > HEIGHT:
                continue
            try:
                kind = doc.ifc.point_params(o.id)["kind"]
            except Exception:                           # noqa: BLE001 (not one of this program's points)
                continue
            if kind not in RESTRICTED:
                continue
            here = Point(float(lo[0] + hi[0]) / 2.0, float(lo[1] + hi[1]) / 2.0)
            which = 1 if one.buffer(NEAR).contains(here) else 2 if two.contains(here) else None
            if which is None:
                continue
            mine = out.setdefault(room_guid, [])
            before = next((k for k, (g, _w) in enumerate(mine) if g == o.id), None)
            if before is None:
                mine.append((o.id, which))
            elif which < mine[before][1]:
                mine[before] = (o.id, which)
    return out


def rings(doc, storey):
    """Volume 2's outlines on a storey, as a plan draws them (dashed): [(N, 2) arrays]."""
    from ..verify import reader
    try:
        facts = reader.read(doc)
    except RuntimeError:
        return []
    out = []
    for _fixture, room_guid, _one, two in volumes(doc, facts):
        if facts.rooms[room_guid].storey != storey:
            continue
        for part in getattr(two, "geoms", (two,)):
            if part.geom_type == "Polygon":
                out.append(np.array([(float(x), float(y)) for x, y in list(part.exterior.coords)[:-1]]))
    return out
