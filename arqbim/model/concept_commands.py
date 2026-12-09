"""(0.661) The Concept's commands, by name (model/commands.py): what the window's tools, a saved automation or an AI
run to change the Concept and to generate BIM from it — the same commands, checked the same way, whoever asks.
Each is one undo step and says what it made, changed and removed (rooms, zones and relations by their uid; model
elements by their GlobalId)."""

import math

from ..core.concept import data, library, samples, spatial, validate
from ..core.concept import floors as floors_core
from ..core.concept.data import EXTERIOR, BoundaryRule, Relation, Space, Variant, Zone
from ..i18n import lang, t
from . import concept_bim, concept_doc
from .commands import CommandError, command

_NUM = {"type": "number"}
_POS = {"type": "number", "minimum": 0}
_UIDS = {"type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 2000}
_RECT = {"type": "array", "items": _NUM, "minItems": 4, "maxItems": 4}
# what concept.space.update may set, each with its kind
_SPACE_FIELDS = {
    "name": {"type": "string", "maxLength": 120}, "code": {"type": "string", "maxLength": 24},
    "use": {"type": "string", "maxLength": 40}, "category": {"type": "string", "maxLength": 40},
    "zone": {"type": "string"}, "color": {"type": "string", "maxLength": 9},
    "target_area": _POS, "min_area": _POS, "max_area": _POS, "min_width": _POS, "min_length": _POS,
    "ratio": _POS, "height": _POS, "occupancy": {"type": "integer", "minimum": 0},
    "daylight": {"type": "boolean"}, "ventilation": {"type": "boolean"}, "facade": {"type": "boolean"},
    "accessible": {"type": "boolean"}, "exterior": {"type": "boolean"}, "approved": {"type": "boolean"},
    "locked": {"type": "boolean"}, "orientation": {"type": "string", "enum": [""] + list(data.COMPASS)},
    "privacy": {"type": "integer", "minimum": 0, "maximum": 3}, "priority": {"type": "integer", "minimum": 0,
                                                                            "maximum": 100},
    "must": {"type": "array", "items": {"type": "string", "enum": list(data.MUSTS)}},
    "locks": {"type": "array", "items": {"type": "string", "enum": list(data.LOCKS)}},
    "need": {"type": "string"}, "shape": {"type": "string", "enum": list(data.SHAPES)},
    # (0.662) its windows: their type ("" the profile's) and how many (0: worked out from its area)
    "window": {"type": "string", "maxLength": 80}, "window_count": {"type": "integer", "minimum": 0, "maximum": 12},
    # (0.663) its floor finish: "" the profile's, "none" no floor made, else a finish's key ("ceramico"…)
    "floor": {"type": "string", "maxLength": 40},
}


def _concept(doc):
    return concept_doc.draft(doc)


def _put(doc, concept, context):
    """The draft put in the document (inside the command's transaction: its label is the command's)."""
    concept_doc.apply(doc, "", concept)


def _room(concept, uid):
    space = concept.spaces.get(uid)
    if space is None:
        raise CommandError("not_found", t("concept.err.no_room", uid=uid))
    return space


def issue_dict(issue):
    out = {"code": issue.code, "severity": issue.severity, "category": issue.category}
    for key in ("spaces", "relation", "boundary", "element", "need", "expected", "found", "unit", "fix", "note"):
        value = getattr(issue, key)
        if value not in (None, "", []):
            out[key] = value
    return out


def issue_text(issue, concept=None):
    """An issue in words (the window's list, the answer to an AI): by its code, with the rooms' names."""
    from ..i18n import _STRINGS
    names = ", ".join((concept.spaces[u].name or u) if concept is not None and u in concept.spaces else u
                      for u in issue.spaces)
    code = issue.code if "concept.issue." + issue.code in _STRINGS else (
        "relation" if issue.code.startswith("relation_") else "other")

    def number(value):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return str(value if value is not None else "")
        if isinstance(value, int):                      # (0.662: how many of something, not «1,00 janela(s)»)
            return str(value)
        return ("{:.2f}".format(value)).replace(".", "," if lang() == "pt" else ".")
    kind = issue.code[len("relation_"):] if issue.code.startswith("relation_") else str(issue.found or "")
    kind_key = "concept.rel." + kind
    kind = t(kind_key) if kind_key in _STRINGS else kind
    found, note = number(issue.found), issue.note
    if issue.code.startswith("bim_"):                   # (what the model did to a generated element: in words)
        if not names and issue.found == "slab":         # (0.663) the slab is the whole plan's, no room's
            names = t("concept.where.plan")
        found = t("concept.kind." + found) if "concept.kind." + found in _STRINGS else found
        names = names or str(issue.note or "")
        note = next((t(k + str(issue.note)) for k in ("concept.prop.", "concept.why.")
                     if k + str(issue.note) in _STRINGS), note)
    return t("concept.issue." + code, rooms=names, expected=number(issue.expected), found=found,
             unit=issue.unit, kind=kind, note=note, code=issue.code)


# ---------------------------------------------------------------- the Concept itself

@command("concept.setup", ("Definições da Concepção", "Concept settings"), "concept",
         params={"typology": {"type": "string"}, "mode": {"type": "string", "enum": list(data.MODES)},
                 "storey": {"type": "string"}})
def _setup(doc, p, context):
    concept = _concept(doc)
    if p.get("typology") is not None:
        if p["typology"] and library.typology(p["typology"], _user_library()) is None:
            raise CommandError("not_found", t("concept.err.no_typology", name=p["typology"]))
        concept.typology = p["typology"]
    if p.get("mode") is not None:
        concept.mode = p["mode"]
    if p.get("storey") is not None:
        if p["storey"] and p["storey"] not in [g for g, _n, _z in doc.ifc.storeys()]:
            raise CommandError("not_found", t("concept.err.no_storey"))
        concept.storey = p["storey"]
    _put(doc, concept, context)
    return {"typology": concept.typology, "mode": concept.mode, "storey": concept.storey}


def _user_library():
    from .. import paths
    try:
        return paths.concept_library()
    except Exception:                                   # noqa: BLE001 (no folder of the user's: the program's only)
        return None


def _zone_of_kind(concept, kind):
    """The Concept's zone of a library kind — made the first time a room of it is placed."""
    if not kind or kind not in library.ZONE_KINDS:
        return ""
    for zone in concept.zones.values():
        if zone.kind == kind:
            return zone.uid
    names = library.ZONE_KINDS[kind]
    zone = Zone(name=names[0 if lang() == "pt" else 1], kind=kind, color=library.colour_of(kind))
    concept.zones[zone.uid] = zone
    return zone.uid


def _free_name(concept, name):
    used = {s.name for s in concept.spaces.values()}
    if name not in used:
        return name
    n = 2
    while "{} {}".format(name, n) in used:
        n += 1
    return "{} {}".format(name, n)


def make_space(concept, p):
    """A room made in `concept` from a command's parameters (and its template's values); the Space."""
    tmpl = None
    if p.get("template"):
        typ = p.get("typology") or concept.typology or library.HOUSE.key
        tmpl = library.template(typ, p["template"], _user_library())
        if tmpl is None:
            raise CommandError("not_found", t("concept.err.no_template", name=p["template"]))
    uid = p.get("uid") or data.new_uid()
    if uid in concept.spaces:
        raise CommandError("exists", t("concept.err.room_exists", uid=uid))
    space = Space(uid=uid, origin=p.get("origin") or "manual")
    if tmpl is not None:
        space.template, space.code, space.use, space.category = tmpl.key, tmpl.code, tmpl.use, tmpl.category
        space.target_area, space.min_width, space.ratio = tmpl.area, tmpl.min_width, tmpl.ratio
        space.daylight, space.facade, space.privacy, space.exterior = (tmpl.daylight, tmpl.facade, tmpl.privacy,
                                                                       tmpl.exterior)
        space.zone = _zone_of_kind(concept, tmpl.zone)
        space.name = tmpl.name(lang())
    for key in ("name", "code", "use", "target_area", "min_area", "max_area", "min_width", "ratio", "exterior",
                "need", "color"):
        if p.get(key) is not None:
            setattr(space, key, p[key])
    if p.get("zone"):
        if p["zone"] not in concept.zones:
            raise CommandError("not_found", t("concept.err.no_zone"))
        space.zone = p["zone"]
    space.name = _free_name(concept, space.name or t("concept.room"))
    area = space.target_area if space.target_area > 0 else 12.0
    ratio = space.ratio if space.ratio > 0 else 1.25
    w = float(p["w"]) if p.get("w") else math.sqrt(area * ratio)
    h = float(p["h"]) if p.get("h") else area / w
    if w <= 0.05 or h <= 0.05:
        raise CommandError("invalid_params", t("concept.err.too_small"))
    space.x, space.y, space.w, space.h = float(p.get("x") or 0.0), float(p.get("y") or 0.0), w, h
    space.shape = p.get("shape") or ("rect" if concept.mode == "dimensioned" else "ellipse")
    if p.get("outline"):
        space.shape, space.outline = "free", [[float(q[0]), float(q[1])] for q in p["outline"]]
        if data.ring_crosses_itself(space.outline):
            raise CommandError("invalid_params", t("concept.err.crossed"))
        xs, ys = [q[0] for q in space.outline], [q[1] for q in space.outline]
        space.x, space.y = data.ring_centroid(space.outline)
        space.w, space.h = max(xs) - min(xs), max(ys) - min(ys)
        if space.w <= 0.05 or space.h <= 0.05:
            raise CommandError("invalid_params", t("concept.err.too_small"))
    if p.get("rect"):
        rect = data._rect(p["rect"])
        if rect is None:
            raise CommandError("invalid_params", t("concept.err.too_small"))
        space.rect = rect
        space.x, space.y = (rect[0] + rect[2]) / 2.0, (rect[1] + rect[3]) / 2.0
        space.w, space.h = rect[2] - rect[0], rect[3] - rect[1]
    concept.spaces[space.uid] = space
    return space


@command("concept.space.create", ("Criar compartimento", "Create room"), "concept",
         params={"uid": {"type": "string", "maxLength": 40}, "name": {"type": "string", "maxLength": 120},
                 "template": {"type": "string"}, "typology": {"type": "string"}, "code": {"type": "string"},
                 "use": {"type": "string"}, "zone": {"type": "string"}, "color": {"type": "string"},
                 "x": _NUM, "y": _NUM, "w": _POS, "h": _POS, "shape": {"type": "string", "enum": list(data.SHAPES)},
                 "outline": {"type": "array", "minItems": 3, "maxItems": 2000,
                             "items": {"type": "array", "items": _NUM, "minItems": 2, "maxItems": 2}},
                 "rect": _RECT, "target_area": _POS, "min_area": _POS, "max_area": _POS, "min_width": _POS,
                 "ratio": _POS, "exterior": {"type": "boolean"}, "need": {"type": "string"},
                 "origin": {"type": "string", "enum": list(data.ORIGINS)},
                 "relations": {"type": "boolean", "default": True}})
def _space_create(doc, p, context):
    concept = _concept(doc)
    space = make_space(concept, p)
    made = []
    if p.get("relations") and space.template:           # the template's usual relations with the rooms there
        tmpl = library.template(p.get("typology") or concept.typology or library.HOUSE.key, space.template,
                                _user_library())
        for other_key, kind, required in (tmpl.relations if tmpl else ()):
            other = next((s for s in concept.ordered() if s.template == other_key and s.uid != space.uid), None)
            if other is None or any(r.kind == kind and {r.a, r.b} == {space.uid, other.uid}
                                    for r in concept.relations.values()):
                continue
            rel = Relation(a=space.uid, b=other.uid, kind=kind, required=bool(required))
            concept.relations[rel.uid] = rel
            made.append(rel.uid)
    _put(doc, concept, context)
    return {"created": [space.uid], "name": space.name, "relations": made}


def _preview_space(doc, p):
    concept = _concept(doc)
    space = make_space(concept, p)
    return {"name": space.name, "box": list(space.sketch_box()), "target_area": space.target_area}


@command("concept.space.update", ("Alterar compartimento", "Change room"), "concept",
         params=dict({"uid": {"type": "string"}, "uids": _UIDS}, **_SPACE_FIELDS))
def _space_update(doc, p, context):
    uids = list(p.get("uids") or ([p["uid"]] if p.get("uid") else []))
    if not uids:
        raise CommandError("invalid_params", "missing: uid")
    concept = _concept(doc)
    values = {k: v for k, v in p.items() if k in _SPACE_FIELDS and v is not None}
    if "zone" in values and values["zone"] and values["zone"] not in concept.zones:
        raise CommandError("not_found", t("concept.err.no_zone"))
    if values.get("max_area") and values.get("min_area") and values["max_area"] < values["min_area"]:
        raise CommandError("invalid_params", t("concept.err.min_over_max"))
    if values.get("window"):
        _window_type(values["window"])
    if values.get("floor"):
        _floor_finish(values["floor"], (floors_core.NONE,))
    for uid in uids:
        space = _room(concept, uid)
        for key, value in values.items():
            setattr(space, key, list(value) if isinstance(value, (list, tuple)) else value)
        if space.max_area and space.min_area and space.max_area < space.min_area:
            raise CommandError("invalid_params", t("concept.err.min_over_max"))
    _put(doc, concept, context)
    return {"changed": uids}


@command("concept.space.move", ("Mover compartimento", "Move room"), "concept",
         params={"uids": _UIDS, "dx": _NUM, "dy": _NUM}, required=("uids", "dx", "dy"))
def _space_move(doc, p, context):
    concept = _concept(doc)
    dx, dy = float(p["dx"]), float(p["dy"])
    for uid in p["uids"]:
        space = _room(concept, uid)
        if space.is_locked("position"):
            raise CommandError("locked", t("concept.err.locked", name=space.name))
        space.x, space.y = space.x + dx, space.y + dy
        if space.rect:
            space.rect = [space.rect[0] + dx, space.rect[1] + dy, space.rect[2] + dx, space.rect[3] + dy]
        space.outline = [[q[0] + dx, q[1] + dy] for q in space.outline]
    _put(doc, concept, context)
    return {"changed": list(p["uids"])}


@command("concept.space.resize", ("Redimensionar compartimento", "Resize room"), "concept",
         params={"uid": {"type": "string"}, "box": _RECT, "area": _POS}, required=("uid",))
def _space_resize(doc, p, context):
    concept = _concept(doc)
    space = _room(concept, p["uid"])
    if space.locked:
        raise CommandError("locked", t("concept.err.locked", name=space.name))
    old = space.box()
    if p.get("box"):
        box = data._rect(p["box"])
        if box is None or min(box[2] - box[0], box[3] - box[1]) < spatial.LEAST_SIZE:
            raise CommandError("invalid_params", t("concept.err.too_small"))
    elif p.get("area"):                                 # the same proportion and centre, another area
        w, h = old[2] - old[0], old[3] - old[1]
        k = math.sqrt(float(p["area"]) / max(w * h, 1e-9))
        cx, cy = (old[0] + old[2]) / 2.0, (old[1] + old[3]) / 2.0
        box = [cx - w * k / 2.0, cy - h * k / 2.0, cx + w * k / 2.0, cy + h * k / 2.0]
    else:
        raise CommandError("invalid_params", "missing: box")
    w, h = box[2] - box[0], box[3] - box[1]
    for lock, was, now in (("width", old[2] - old[0], w), ("length", old[3] - old[1], h),
                           ("area", (old[2] - old[0]) * (old[3] - old[1]), w * h)):
        if lock in space.locks and abs(was - now) > 1e-6:
            raise CommandError("locked", t("concept.err.locked_size", name=space.name))
    if "position" in space.locks and (abs(box[0] - old[0]) > 1e-6 and abs(box[2] - old[2]) > 1e-6
                                      or abs(box[1] - old[1]) > 1e-6 and abs(box[3] - old[3]) > 1e-6):
        raise CommandError("locked", t("concept.err.locked", name=space.name))
    space.x, space.y, space.w, space.h = (box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0, w, h
    if space.rect:                                      # (regular already: its rectangle is the one given)
        space.rect = [float(c) for c in box]
    if space.shape == "free":                           # (a shape drawn by hand given numbers: a rectangle now)
        space.shape = "rect"
    _put(doc, concept, context)
    return {"changed": [space.uid], "area": round(w * h, 4)}


@command("concept.space.delete", ("Apagar compartimento", "Delete room"), "concept", params={"uids": _UIDS},
         required=("uids",))
def _space_delete(doc, p, context):
    concept = _concept(doc)
    gone = [uid for uid in p["uids"] if uid in concept.spaces]
    for uid in p["uids"]:
        _room(concept, uid)
    relations = [r.uid for r in concept.relations.values() if r.a in gone or r.b in gone]
    for uid in gone:
        del concept.spaces[uid]
    for uid in relations:
        del concept.relations[uid]
    for key in [k for k in concept.boundaries if any(u in gone for u in concept_bim._rooms(k))]:
        del concept.boundaries[key]
    _put(doc, concept, context)
    return {"removed": gone, "relations": relations}


# ---------------------------------------------------------------- zones

@command("concept.zone.create", ("Criar zona", "Create zone"), "concept",
         params={"name": {"type": "string", "maxLength": 80}, "kind": {"type": "string"},
                 "color": {"type": "string", "maxLength": 9}, "parent": {"type": "string"}, "spaces": _UIDS})
def _zone_create(doc, p, context):
    concept = _concept(doc)
    kind = p.get("kind") or ""
    if kind and kind not in library.ZONE_KINDS:
        raise CommandError("invalid_params", t("concept.err.no_zone_kind", kind=kind))
    if p.get("parent") and p["parent"] not in concept.zones:
        raise CommandError("not_found", t("concept.err.no_zone"))
    name = p.get("name") or (library.ZONE_KINDS[kind][0 if lang() == "pt" else 1] if kind else t("concept.zone"))
    zone = Zone(name=name, kind=kind, color=p.get("color") or library.colour_of(kind), parent=p.get("parent") or "")
    concept.zones[zone.uid] = zone
    for uid in p.get("spaces") or ():
        _room(concept, uid).zone = zone.uid
    _put(doc, concept, context)
    return {"created": [zone.uid], "changed": list(p.get("spaces") or ())}


@command("concept.zone.update", ("Alterar zona", "Change zone"), "concept",
         params={"uid": {"type": "string"}, "name": {"type": "string", "maxLength": 80},
                 "color": {"type": "string", "maxLength": 9}, "parent": {"type": "string"},
                 "locked": {"type": "boolean"}}, required=("uid",))
def _zone_update(doc, p, context):
    concept = _concept(doc)
    zone = concept.zones.get(p["uid"])
    if zone is None:
        raise CommandError("not_found", t("concept.err.no_zone"))
    if p.get("parent") is not None:
        at = p["parent"]
        while at:                                       # (never inside itself)
            if at == zone.uid or at not in concept.zones:
                raise CommandError("invalid_params", t("concept.err.zone_inside_itself"))
            at = concept.zones[at].parent
        zone.parent = p["parent"]
    for key in ("name", "color", "locked"):
        if p.get(key) is not None:
            setattr(zone, key, p[key])
    _put(doc, concept, context)
    return {"changed": [zone.uid]}


@command("concept.zone.assign", ("Compartimentos da zona", "Rooms of the zone"), "concept",
         params={"zone": {"type": "string"}, "spaces": _UIDS}, required=("spaces",))
def _zone_assign(doc, p, context):
    concept = _concept(doc)
    zone = p.get("zone") or ""
    if zone and zone not in concept.zones:
        raise CommandError("not_found", t("concept.err.no_zone"))
    for uid in p["spaces"]:
        _room(concept, uid).zone = zone
    _put(doc, concept, context)
    return {"changed": list(p["spaces"])}


@command("concept.zone.delete", ("Apagar zona", "Delete zone"), "concept", params={"uid": {"type": "string"}},
         required=("uid",))
def _zone_delete(doc, p, context):
    concept = _concept(doc)
    if p["uid"] not in concept.zones:
        raise CommandError("not_found", t("concept.err.no_zone"))
    parent = concept.zones[p["uid"]].parent
    del concept.zones[p["uid"]]
    changed = []
    for space in concept.spaces.values():               # (its rooms stay, in the zone it was part of)
        if space.zone == p["uid"]:
            space.zone = parent
            changed.append(space.uid)
    for zone in concept.zones.values():
        if zone.parent == p["uid"]:
            zone.parent = parent
    _put(doc, concept, context)
    return {"removed": [p["uid"]], "changed": changed}


# ---------------------------------------------------------------- relations and boundaries

_REL_FIELDS = {"required": {"type": "boolean"}, "priority": {"type": "integer", "minimum": 0, "maximum": 100},
               "min_dist": _POS, "max_dist": _POS, "directed": {"type": "boolean"}, "width": _POS,
               "access": {"type": "string", "enum": ["door", "opening"]},
               "position": {"type": "number", "minimum": 0, "maximum": 1}, "note": {"type": "string", "maxLength": 200},
               # (0.664) the piece of boundary its door is in (Segment.uid; "": the longest)
               "seg": {"type": "string", "maxLength": 120},
               # (0.665) its door turned by hand: the room it opens into (a uid, or the outside's; "": by the
               # rules) and the jamb its hinges are on ("lo" / "hi" along the boundary; "": by the rules)
               "opens": {"type": "string", "maxLength": 120}, "hinge": {"type": "string", "enum": ["", "lo", "hi"]}}


@command("concept.relation.create", ("Criar relação", "Create relation"), "concept",
         params=dict({"a": {"type": "string"}, "b": {"type": "string"},
                      "kind": {"type": "string", "enum": list(data.RELATION_KINDS)}}, **_REL_FIELDS),
         required=("a", "kind"))
def _relation_create(doc, p, context):
    concept = _concept(doc)
    a, b = p["a"], p.get("b") or EXTERIOR
    _room(concept, a)
    if b != EXTERIOR:
        _room(concept, b)
    elif p["kind"] not in ("access", "circulation"):
        raise CommandError("invalid_params", t("concept.err.outside_only_access"))
    if a == b:
        raise CommandError("invalid_params", t("concept.err.same_room"))
    if any(r.kind == p["kind"] and {r.a, r.b} == {a, b} for r in concept.relations.values()):
        raise CommandError("exists", t("concept.err.relation_exists"))
    rel = Relation(a=a, b=b, kind=p["kind"])
    for key in _REL_FIELDS:
        if p.get(key) is not None:
            setattr(rel, key, p[key])
    concept.relations[rel.uid] = rel
    _put(doc, concept, context)
    return {"created": [rel.uid]}


@command("concept.relation.update", ("Alterar relação", "Change relation"), "concept",
         params=dict({"uid": {"type": "string"}, "kind": {"type": "string", "enum": list(data.RELATION_KINDS)}},
                     **_REL_FIELDS), required=("uid",))
def _relation_update(doc, p, context):
    concept = _concept(doc)
    rel = concept.relations.get(p["uid"])
    if rel is None:
        raise CommandError("not_found", t("concept.err.no_relation"))
    if p.get("kind") is not None:
        if rel.b == EXTERIOR and p["kind"] not in ("access", "circulation"):
            raise CommandError("invalid_params", t("concept.err.outside_only_access"))
        rel.kind = p["kind"]
    if p.get("opens") and p["opens"] not in (rel.a, rel.b):
        raise CommandError("invalid_params", t("concept.err.door_opens"))
    for key in _REL_FIELDS:
        if p.get(key) is not None:
            setattr(rel, key, p[key])
    _put(doc, concept, context)
    return {"changed": [rel.uid]}


@command("concept.relation.delete", ("Apagar relação", "Delete relation"), "concept", params={"uids": _UIDS},
         required=("uids",))
def _relation_delete(doc, p, context):
    concept = _concept(doc)
    for uid in p["uids"]:
        if uid not in concept.relations:
            raise CommandError("not_found", t("concept.err.no_relation"))
        del concept.relations[uid]
    _put(doc, concept, context)
    return {"removed": list(p["uids"])}


@command("concept.boundary.set", ("Classificar fronteira", "Classify boundary"), "concept",
         params={"key": {"type": "string"}, "keys": _UIDS,
                 "kind": {"type": "string", "enum": list(data.BOUNDARY_KINDS) + ["auto", "keep"]},
                 "wall_type": {"type": "string"}, "locked": {"type": "boolean"}}, required=("kind",))
def _boundary_set(doc, p, context):
    """One boundary (`key`) or several at once (`keys`, 0.664: the walls chosen together on the board given one
    type) — one undo step either way. kind "auto": what was said of it taken back; "keep" (0.664): each one stays
    the kind it is and only its wall type changes ("": the profile's)."""
    concept = _concept(doc)
    keys = list(dict.fromkeys(list(p.get("keys") or ()) + ([p["key"]] if p.get("key") else [])))
    if not keys:
        raise CommandError("invalid_params", "missing: key")
    if p["kind"] != "auto" and p.get("wall_type") and concept_bim.wall_spec(p["wall_type"]) is None:
        raise CommandError("not_found", t("concept.err.no_wall_type", name=p["wall_type"]))
    changed = []
    for key in keys:
        rooms = concept_bim._rooms(key)
        if not rooms or any(u not in concept.spaces for u in rooms):
            raise CommandError("not_found", t("concept.err.no_boundary"))
        if p["kind"] == "auto":                         # as the program works it out again
            if concept.boundaries.pop(key, None) is not None:
                changed.append(key)
            continue
        old = concept.boundaries.get(key)
        if p["kind"] == "keep":
            if old is None and not p.get("wall_type"):
                continue                                # (nothing said of it, and the profile's type: as it is)
            rule = BoundaryRule(kind=old.kind if old is not None else "wall", wall_type=p.get("wall_type") or "",
                                locked=old.locked if old is not None else False)
        else:
            rule = BoundaryRule(kind=p["kind"], wall_type=p.get("wall_type") or "", locked=bool(p.get("locked")))
        if old is None or (old.kind, old.wall_type, old.locked) != (rule.kind, rule.wall_type, rule.locked):
            concept.boundaries[key] = rule
            changed.append(key)
    if not changed:
        return {}
    _put(doc, concept, context)
    return {"changed": changed}


# ---------------------------------------------------------------- (0.664) doors and windows put by hand

def _topo(concept):
    return concept_bim._topo_of(concept)


@command("concept.door.place", ("Colocar porta", "Place door"), "concept",
         params={"boundary": {"type": "string"}, "position": {"type": "number", "minimum": 0, "maximum": 1,
                                                              "default": 0.5}},
         required=("boundary",))
def _door_place(doc, p, context):
    """A door in the wall `boundary` (a piece of boundary of the regular plan: Segment.uid), `position` along it:
    the door the two rooms already have is brought there; with none, a relation of access is made between them
    (a wall to the outside: the way in)."""
    concept = _concept(doc)
    topo = _topo(concept)
    seg = topo.segment(p["boundary"])
    if seg is None:
        raise CommandError("not_found", t("concept.err.no_boundary"))
    from ..core.concept import topology
    if not topology.is_wall(topology.kind_of(concept, seg)[0]):
        raise CommandError("precondition", t("concept.err.door_no_wall"))
    rooms = [u for u in (seg.a, seg.b) if u != EXTERIOR]
    indoor = [u for u in rooms if not concept.spaces[u].exterior]
    if not indoor:
        raise CommandError("precondition", t("concept.err.door_no_wall"))
    a = indoor[0]
    b = next((u for u in rooms if u != a), EXTERIOR)
    position = float(p.get("position", 0.5))
    rel = topology.access_between(concept, a, b)
    if rel is not None:
        rel.position, rel.seg, rel.access = position, seg.uid, "door"
        _put(doc, concept, context)
        return {"changed": [rel.uid], "relation": rel.uid}
    rel = Relation(a=a, b=b, kind="access", position=position, seg=seg.uid)
    concept.relations[rel.uid] = rel
    _put(doc, concept, context)
    return {"created": [rel.uid], "relation": rel.uid}


@command("concept.door.flip", ("Inverter a abertura da porta", "Flip door swing"), "concept",
         params={"relation": {"type": "string"}, "what": {"type": "string", "enum": ["side", "hinge", "auto"]}},
         required=("relation", "what"))
def _door_flip(doc, p, context):
    """(0.665) The door of a relation turned by hand: `what` "side" — it opens into the room on the other side of
    its wall —, "hinge" — its hinges to the other jamb —, "auto" — both as the rules have them again (into the
    room it serves, its leaf against the nearer wall)."""
    from ..core.concept import doors as doors_core
    concept = _concept(doc)
    rel = concept.relations.get(p["relation"])
    if rel is None:
        raise CommandError("not_found", t("concept.err.no_relation"))
    seat = concept_bim.door_seat(concept, _topo(concept), rel)
    if seat is None or seat[3] is None:
        raise CommandError("precondition", t("concept.err.door_none"))
    was = (rel.opens, rel.hinge)
    rel.opens, rel.hinge = doors_core.flipped(concept, rel, seat[0], seat[3], seat[2], concept_bim.door_rule(concept),
                                              p["what"])
    if (rel.opens, rel.hinge) == was:
        return {}
    _put(doc, concept, context)
    return {"changed": [rel.uid], "relation": rel.uid}


def _by_hand(concept, topo, space):
    """A room's windows as places put by hand: its own when it has them so already, else those the rules give it
    now (the first time one is moved, the others stay where they were)."""
    from ..core.concept import windows as windows_core
    if space.window_manual:
        return data.clean_places(space.window_places)
    if not space.daylight or space.exterior:
        return []
    return windows_core.places_now(concept, topo, concept_bim.windows_of(concept, topo)[0], space.uid)


@command("concept.window.place", ("Colocar janela", "Place window"), "concept",
         params={"room": {"type": "string"}, "index": {"type": "integer", "minimum": 0, "maximum": 63},
                 "x": _NUM, "y": _NUM, "side": {"type": "string", "enum": list(data.SIDES)},
                 "t": {"type": "number", "minimum": 0, "maximum": 1}},
         required=("room",))
def _window_place(doc, p, context):
    """A window of a room put where the architect wants it: at the point (`x`, `y`) of the board — on the room's
    wall to the outside nearest it — or on `side` of the room, `t` along it. `index`: which of its windows is
    moved (none: one more). From then on the room's windows are those put by hand."""
    from ..core.concept import windows as windows_core
    concept = _concept(doc)
    space = _room(concept, p["room"])
    if space.exterior or not space.rect:
        raise CommandError("precondition", t("concept.err.window_no_facade", name=space.name))
    if not windows_core.type_key(concept, space):
        raise CommandError("precondition", t("concept.err.window_no_type"))
    topo = _topo(concept)
    if p.get("side"):
        place = [p["side"], float(p.get("t", 0.5))]
    elif p.get("x") is not None and p.get("y") is not None:
        found = windows_core.nearest_facade(concept, topo, space.uid, float(p["x"]), float(p["y"]))
        if found is None:
            raise CommandError("precondition", t("concept.err.window_no_facade", name=space.name))
        place = windows_core.place_of(space, found[0], found[1])
    else:
        raise CommandError("invalid_params", "missing: x, y")
    places = _by_hand(concept, topo, space)
    index = p.get("index")
    if index is None:
        if len(places) >= 64:
            raise CommandError("invalid_params", t("concept.err.window_too_many"))
        places.append(place)
        index = len(places) - 1
    elif index < len(places):
        places[index] = place
    else:
        raise CommandError("not_found", t("concept.err.no_window"))
    # where it really stands: clear of the corners, of the doors and of the room's other windows — which stay
    # where they are (the one being put gives way to them); kept as that, so that nothing moves afterwards
    found = concept_bim.windows_of(concept, topo, by_hand={space.uid: places}, moving={space.uid: index})[0]
    place = windows_core.settled(concept, topo, found, space.uid, index)
    if place is None:
        raise CommandError("precondition", t("concept.err.window_no_room", name=space.name))
    places[index] = place
    space.window_manual, space.window_places, space.daylight = True, data.clean_places(places), True
    _put(doc, concept, context)
    return {"changed": [space.uid], "index": int(index), "window": "{}#w{}".format(space.uid, index)}


@command("concept.window.remove", ("Tirar janela", "Remove window"), "concept",
         params={"room": {"type": "string"}, "index": {"type": "integer", "minimum": 0, "maximum": 63}},
         required=("room", "index"))
def _window_remove(doc, p, context):
    """One of a room's windows taken out (the others stay where they are: put by hand from now on). The last one
    out: the room no longer asks for natural light."""
    concept = _concept(doc)
    space = _room(concept, p["room"])
    places = _by_hand(concept, _topo(concept), space)
    if p["index"] >= len(places):
        raise CommandError("not_found", t("concept.err.no_window"))
    del places[p["index"]]
    space.window_places = places
    space.window_manual = bool(places)
    if not places:
        space.daylight = False
    _put(doc, concept, context)
    return {"changed": [space.uid], "left": len(places)}


@command("concept.window.auto", ("Janelas automáticas", "Automatic windows"), "concept",
         params={"uids": _UIDS}, required=("uids",))
def _window_auto(doc, p, context):
    """The rooms' windows given back to the rules: what was put by hand in them is forgotten."""
    concept = _concept(doc)
    changed = []
    for uid in p["uids"]:
        space = _room(concept, uid)
        if space.window_manual or space.window_places:
            space.window_manual, space.window_places = False, []
            changed.append(uid)
    if not changed:
        return {}
    _put(doc, concept, context)
    return {"changed": changed}


@command("concept.site.set", ("Limite do terreno", "Site limit"), "concept",
         params={"rect": {"type": ["array", "boolean"]}, "north": {"type": "number", "minimum": -360, "maximum": 360}})
def _site_set(doc, p, context):
    concept = _concept(doc)
    if p.get("rect") is False:
        concept.site.rect = None
    elif p.get("rect") is not None:
        rect = data._rect(p["rect"])
        if rect is None:
            raise CommandError("invalid_params", t("concept.err.too_small"))
        concept.site.rect = rect
    if p.get("north") is not None:
        concept.site.north = float(p["north"])
    _put(doc, concept, context)
    return {"rect": concept.site.rect, "north": concept.site.north}


_PROFILE = {"exterior_wall": {"type": "string"}, "interior_wall": {"type": "string"}, "door": {"type": "string"},
            "exterior_door": {"type": "string"}, "wall_height": {"type": "number", "minimum": 1.0, "maximum": 12.0},
            "snap": {"type": "number", "minimum": 0.01, "maximum": 2.0},
            "module": {"type": "number", "minimum": 0.0, "maximum": 1.0},
            "align_reach": {"type": "number", "minimum": 0.1, "maximum": 50.0},
            "overlap_fix": {"type": "number", "minimum": 0.0, "maximum": 5.0},
            "area_tolerance": {"type": "number", "minimum": 0.0, "maximum": 0.5},
            "fit_areas": {"type": "boolean"}, "axis_min_length": {"type": "number", "minimum": 0.1},
            "near_dist": {"type": "number", "minimum": 0.1},
            # (0.662) windows: their type ("" none are made), the opening area aimed at as a fraction of the floor,
            # how far from the corners and from each other, where they look first
            "window": {"type": "string", "maxLength": 80},
            "window_ratio": {"type": "number", "minimum": 0.0, "maximum": 1.0},
            "window_corner": {"type": "number", "minimum": 0.0, "maximum": 5.0},
            "window_gap": {"type": "number", "minimum": 0.0, "maximum": 5.0},
            "window_orientation": {"type": "string", "enum": [""] + list(data.COMPASS)},
            # (0.663) the floor slab's type ("" none is made) and the rooms' floor finish ("auto" by each room's
            # use, a finish's key for all, "" none are made)
            "slab": {"type": "string", "maxLength": 80}, "floor": {"type": "string", "maxLength": 40},
            # (0.665) which way the doors open: "in" into the rooms (housing), "exits_out" the ways out outwards (a
            # building open to the public), "" by the typology
            "door_swing": {"type": "string", "enum": ["", "in", "exits_out"]}}


def _window_type(key):
    """A window type's key checked: one the project has, and a window's."""
    spec = concept_bim.opening_spec(key)
    if spec is None or spec.kind != "window":
        raise CommandError("not_found", t("concept.err.no_window_type", name=key))


def _floor_finish(key, also=()):
    """A floor finish's key checked: one of the program's, or one of the words that stand for a choice."""
    if key not in also and key not in concept_bim.floor_finishes():
        raise CommandError("not_found", t("concept.err.no_floor_finish", name=key))


@command("concept.profile.set", ("Perfil de geração", "Generation profile"), "concept", params=_PROFILE)
def _profile_set(doc, p, context):
    concept = _concept(doc)
    for key in ("exterior_wall", "interior_wall"):
        if p.get(key) and concept_bim.wall_spec(p[key]) is None:
            raise CommandError("not_found", t("concept.err.no_wall_type", name=p[key]))
    for key in ("door", "exterior_door"):
        if p.get(key):
            spec = concept_bim.opening_spec(p[key])
            if spec is None or spec.kind != "door":
                raise CommandError("not_found", t("concept.err.no_door_type", name=p[key]))
    if p.get("window"):
        _window_type(p["window"])
    if p.get("slab") and concept_bim.slab_spec(p["slab"]) is None:
        raise CommandError("not_found", t("concept.err.no_slab_type", name=p["slab"]))
    if p.get("floor"):
        _floor_finish(p["floor"], (floors_core.AUTO,))
    for key in _PROFILE:
        if p.get(key) is not None:
            setattr(concept.profile, key, p[key])
    _put(doc, concept, context)
    return {"changed": ["profile"]}


# ---------------------------------------------------------------- the engine

def _solve(doc, concept, only=None, time_limit=None):
    """The engine run with the project's own walls and doors (their real thicknesses and widths)."""
    return spatial.regularise(concept, only=only, thickness=concept_bim.thickness_of,
                              door_width=concept_bim.door_width_of(concept), time_limit=time_limit)


def _solution_data(sol, concept):
    counts = validate.counts(sol.issues)
    return {"status": sol.status, "score": sol.score, "metrics": sol.metrics, "algo": sol.algo,
            "errors": counts["error"], "warnings": counts["warning"], "infos": counts["info"],
            "moved": sorted(sol.moved(concept)), "ms": round(sol.ms, 2),
            "issues": [issue_dict(i) for i in sol.issues[:200]]}


@command("concept.regularise", ("Regularizar", "Regularise"), "concept",
         params={"only": _UIDS, "time_limit": {"type": "number", "exclusiveMinimum": 0, "maximum": 600}},
         preview=lambda doc, p: _solution_data(_solve(doc, doc.concept, p.get("only"), p.get("time_limit")),
                                               doc.concept))
def _regularise(doc, p, context):
    concept = _concept(doc)
    for uid in p.get("only") or ():
        _room(concept, uid)
    if not concept.spaces:
        raise CommandError("precondition", t("concept.err.no_rooms"))
    sol = _solve(doc, concept, p.get("only"), p.get("time_limit"))
    if sol.status == spatial.CANCELLED:
        raise CommandError("cancelled", t("concept.err.cancelled"))
    out = _solution_data(sol, concept)
    changed = []
    for uid, box in sol.boxes.items():
        space = concept.spaces[uid]
        if p.get("only") and uid not in p["only"] and not space.rect:
            continue                                    # (not asked for and not regular yet: left as drawn)
        if space.rect is None or any(abs(a - b) > 1e-9 for a, b in zip(space.rect, box)):
            space.rect = list(box)
            changed.append(uid)
    _put(doc, concept, context)
    out["changed"] = changed
    return out


@command("concept.validate", ("Validar a Concepção", "Validate the Concept"), "concept", read_only=True)
def _validate(doc, p, context):
    issues = concept_bim.check(doc)
    counts = validate.counts(issues)
    return {"errors": counts["error"], "warnings": counts["warning"], "infos": counts["info"],
            "issues": [dict(issue_dict(i), text=issue_text(i, doc.concept)) for i in issues]}


def _plan_data(todo, concept):
    return {"blocked": [dict(issue_dict(i), text=issue_text(i, concept)) for i in todo.blocked],
            "will": todo.counts(), "issues": [issue_dict(i) for i in todo.issues[:200]]}


@command("concept.generate", ("Gerar BIM", "Generate BIM"), "concept",
         params={"only": _UIDS, "axes": {"type": "boolean", "default": True}},
         preview=lambda doc, p: _plan_data(concept_bim.plan(doc, p.get("only"), p.get("axes", True)), doc.concept))
def _generate(doc, p, context):
    for uid in p.get("only") or ():
        _room(doc.concept, uid)
    report = concept_bim.generate(doc, p.get("only"), bool(p.get("axes", True)))
    if not report["ok"]:
        blocking = validate.blocking(report["issues"])
        raise CommandError("blocked", t("concept.err.blocked", n=len(blocking),
                                        first=issue_text(blocking[0], doc.concept) if blocking else ""))
    out = {key: report[key] for key in ("created", "changed", "removed", "revision")}
    for kind in concept_bim.KINDS:
        out[kind] = {k: len(v) for k, v in report[kind].items()}
    out["refused"] = [list(r) for r in report["refused"]]
    out["issues"] = [issue_dict(i) for i in report["issues"][:200]]
    return out


@command("concept.adopt", ("Atualizar a Concepção a partir do BIM", "Update the Concept from BIM"), "concept")
def _adopt(doc, p, context):
    report = concept_bim.adopt(doc)
    blocking = validate.blocking(report["issues"])
    if blocking:
        raise CommandError("blocked", t("concept.err.blocked", n=len(blocking),
                                        first=issue_text(blocking[0], doc.concept)))
    return {"changed": report["moved"] + report["types"] + report["doors"] + report["names"],
            "moved": report["moved"], "types": report["types"], "doors": report["doors"],
            "names": report["names"], "left": [list(x) for x in report["left"]]}


@command("concept.link.state", ("Estado do elemento gerado", "Generated element's state"), "concept",
         params={"guids": _UIDS, "state": {"type": "string", "enum": ["associative", "locked", "independent"]}},
         required=("guids", "state"))
def _link_state(doc, p, context):
    if concept_bim.set_state(doc, p["guids"], p["state"], "") == 0:
        raise CommandError("not_found", t("concept.err.no_link"))
    return {"changed": list(p["guids"])}


@command("concept.link.forget", ("Desligar da Concepção", "Detach from the Concept"), "concept",
         params={"guids": _UIDS}, required=("guids",))
def _link_forget(doc, p, context):
    if concept_bim.forget(doc, p["guids"], "") == 0:
        raise CommandError("not_found", t("concept.err.no_link"))
    return {"changed": list(p["guids"])}


# ---------------------------------------------------------------- variants and the example

@command("concept.variant.save", ("Guardar variante", "Save variant"), "concept",
         params={"name": {"type": "string", "maxLength": 80}})
def _variant_save(doc, p, context):
    concept = _concept(doc)
    name = p.get("name") or "{} {}".format(t("concept.variant"), len(concept.variants) + 1)
    variant = Variant(name=name, spaces={s.uid: {"x": s.x, "y": s.y, "w": s.w, "h": s.h,
                                                 "rect": list(s.rect) if s.rect else None}
                                         for s in concept.spaces.values()})
    concept.variants.append(variant)
    _put(doc, concept, context)
    return {"created": [variant.uid], "name": name}


@command("concept.variant.restore", ("Repor variante", "Restore variant"), "concept",
         params={"uid": {"type": "string"}}, required=("uid",))
def _variant_restore(doc, p, context):
    concept = _concept(doc)
    variant = next((v for v in concept.variants if v.uid == p["uid"]), None)
    if variant is None:
        raise CommandError("not_found", t("concept.err.no_variant"))
    changed = []
    for uid, kept in variant.spaces.items():
        space = concept.spaces.get(uid)
        if space is None or space.is_locked("position"):
            continue                                    # (a room deleted since, or locked now: as it is)
        space.x, space.y = float(kept.get("x", space.x)), float(kept.get("y", space.y))
        space.w, space.h = float(kept.get("w", space.w)), float(kept.get("h", space.h))
        space.rect = data._rect(kept.get("rect")) if kept.get("rect") else None
        changed.append(uid)
    _put(doc, concept, context)
    return {"changed": changed}


@command("concept.variant.delete", ("Apagar variante", "Delete variant"), "concept",
         params={"uid": {"type": "string"}}, required=("uid",))
def _variant_delete(doc, p, context):
    concept = _concept(doc)
    left = [v for v in concept.variants if v.uid != p["uid"]]
    if len(left) == len(concept.variants):
        raise CommandError("not_found", t("concept.err.no_variant"))
    concept.variants = left
    _put(doc, concept, context)
    return {"removed": [p["uid"]]}


@command("concept.sample.load", ("Exemplo: casa T3", "Example: T3 house"), "concept",
         params={"sketch": {"type": "boolean", "default": True}},
         check=lambda doc, p: None if not doc.concept.spaces else t("concept.err.not_empty"))
def _sample_load(doc, p, context):
    sample = samples.t3_house(sketch=bool(p.get("sketch", True)))
    sample.storey = doc.concept.storey
    sample.profile = doc.concept.profile
    sample.frame = doc.concept.frame
    concept_doc.apply(doc, "", sample)
    return {"created": list(sample.spaces), "relations": len(sample.relations)}


@command("concept.clear", ("Limpar a Concepção", "Clear the Concept"), "concept",
         check=lambda doc, p: None if not doc.concept.empty() else t("concept.err.no_rooms"))
def _clear(doc, p, context):
    """The rooms, zones and relations taken away. What was generated stays in the model, on its own."""
    concept = _concept(doc)
    removed = list(concept.spaces)
    fresh = data.Concept(typology=concept.typology, mode=concept.mode, storey=concept.storey, frame=concept.frame,
                         profile=concept.profile, revision=concept.revision)
    concept_doc.apply(doc, "", fresh)
    return {"removed": removed}


# ---------------------------------------------------------------- the model's own, by name

@command("bim.walls.create", ("Paredes", "Walls"), "bim",
         params={"points": {"type": "array", "minItems": 2, "maxItems": 500,
                            "items": {"type": "array", "items": _NUM, "minItems": 2, "maxItems": 3}},
                 "type": {"type": "string", "default": "parede_alv_15"},
                 "height": {"type": "number", "minimum": 0.1, "maximum": 30.0, "default": 2.8},
                 "closed": {"type": "boolean", "default": False}, "storey": {"type": "string"}},
         required=("points",))
def _walls_create(doc, p, context):
    """Walls along a line of plan points, joined at their corners (model/bim.add_wall_loop)."""
    import numpy as np
    from . import bim
    spec = concept_bim.wall_spec(p["type"])
    if spec is None:
        raise CommandError("not_found", t("concept.err.no_wall_type", name=p["type"]))
    storey = p.get("storey") or doc.active_storey
    level = concept_bim._level(doc, storey)
    points = [np.array((float(q[0]), float(q[1]), float(q[2]) if len(q) > 2 else level)) for q in p["points"]]
    made = bim.add_wall_loop(doc, points, spec, float(p["height"]), "axis", storey, bool(p["closed"]))
    if not made:
        raise CommandError("invalid_params", t("concept.err.too_small"))
    return {"created": list(made)}
