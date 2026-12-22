"""(0.701) AutoDetails and AutoSpecification, the project's side (docs/ARQSYNTH_AUTODETAILS_AUTOSPEC.md): the model read
into what core/techdoc works on (walls with their layers and system, doors and windows in them, slabs and roofs,
columns, rooms with their use), the facts the written documents are composed from, and the documentation's state
kept in the project.

The state — the phase and the profile of the documentation, the designer's choices on the list of details, the
project's detail register (numbers, places, states), the written documents with the designer's own paragraphs and
what was issued — is one JSON on the building (ArqSynth_Parametros «DocTecnica»): it goes with the IFC, every change
is one undo step, and an issued document stays as it was issued.

Reading the model is kept (model/kept.Kept) until the document changes: the analysis is asked again and again by
the panel and by the checks, never the whole model read twice for the same revision."""

import copy
import datetime
import json

from shapely.geometry import Polygon
from shapely.ops import unary_union

from ..core.techdoc import documents as dm
from ..core.techdoc import junctions as jn
from ..core.techdoc import knowledge as kn
from ..core.techdoc import requirements as rq
from ..i18n import t
from ..ifc import catalog
from .kept import Kept

STAMP = "DocTecnica"
FUNCTIONS = ("structure", "substrate", "thermal", "finish1", "finish2")
HISTORY = 20                    # versions of a document kept (the issued ones are always kept)
READ = Kept()
DISCIPLINES = {"ARQ": "DET-ARQ", "EST": "DET-EST", "HID": "DET-HID", "ELE": "DET-ELE", "REA": "DET-REA"}


# ---------------------------------------------------------------- state

def _building(ifc):
    found = ifc.file.by_type("IfcBuilding")
    return found[0] if found else None


def state(doc):
    """{"phase", "profile", "level", "choices" {need: {...}}, "details" {need: entry}, "documents" {key: entry},
    "next" {prefix: number}} — the program's values where the project has none."""
    out = {"phase": rq.DEFAULT_PHASE, "profile": rq.DEFAULT_PROFILE, "level": "convencional", "choices": {},
           "details": {}, "documents": {}, "next": {}}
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


def write_state(doc, after, label):
    """The documentation's state changed: one undo step (none when it is the same). Returns whether it changed."""
    from .document import IfcCommand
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


# ---------------------------------------------------------------- reading the model

def _material(name):
    spec = catalog.material_by_name(name)
    return (spec.key, spec.category) if spec is not None else ("", "")


def _layers(doc, guids):
    names = doc.ifc.material_layers(guids)
    try:
        strengths = doc.ifc.layer_strengths(guids)
    except Exception:                                   # noqa: BLE001 — (a layer set the program did not make)
        strengths = {}
    out = {}
    for guid in guids:
        rows, levels = names.get(guid) or [], strengths.get(guid) or []
        layers = []
        for k, (name, thickness) in enumerate(rows):
            key, category = _material(name)
            level = levels[k] if k < len(levels) else None
            function = FUNCTIONS[level - 1] if isinstance(level, int) and 1 <= level <= 5 else ""
            layers.append(jn.Layer(key, name or "", float(thickness or 0.0), function, category))
        out[guid] = tuple(layers)
    return out


def _status(doc, guid):
    try:
        return doc.status_of(guid) or ""
    except Exception:                                   # noqa: BLE001
        return ""


def _walls(doc, storeys):
    objs = [o for o in doc.objects.values() if o.is_bim and o.ifc_class in ("IfcWall", "IfcWallStandardCase")]
    guids = sorted(o.id for o in objs if doc.ifc.kind_of(o.id) == "wall")
    layers = _layers(doc, guids)
    external = doc.ifc.property_values(guids, ("external",)) if guids else {}
    types = doc.ifc.property_values(guids, ("type",)) if guids else {}
    by_id = {o.id: o for o in objs}
    out, unread = [], 0
    for guid in guids:
        try:
            a, b, thickness = doc.ifc.wall_axis(guid)
            _length, height, _t = doc.ifc.wall_params(guid)
        except (KeyError, TypeError, ValueError, AttributeError):
            unread += 1
            continue
        try:
            framing = doc.ifc.framing_settings(guid)
        except Exception:                               # noqa: BLE001
            framing = None
        mine = layers.get(guid) or ()
        system = kn.wall_system([(l.material, l.category, l.thickness, l.function) for l in mine],
                                framing[0] if framing else "")
        base = float(a[2])
        out.append(jn.Wall(guid, by_id[guid].name or "", by_id[guid].storey or "", (float(a[0]), float(a[1])),
                           (float(b[0]), float(b[1])), float(thickness), base, base + float(height), mine,
                           external.get(guid) is True, types.get(guid) or "", system, _status(doc, guid)))
    return out, unread


def _openings(doc, walls):
    out = []
    for w in walls:
        element = doc.ifc.by_guid(w.guid)
        if element is None:
            continue
        try:
            m = doc.ifc._placement_si(element)
            along = []
            for rel in element.HasOpenings or ():
                opening = rel.RelatedOpeningElement
                lo, hi = doc.ifc._local_aabb(opening, m)
                for fill in opening.HasFillings or ():
                    along.append((fill.RelatedBuildingElement, lo, hi))
        except Exception:                               # noqa: BLE001 — (a wall another program made)
            continue
        for filling, lo, hi in along:
            kind = "door" if filling.is_a("IfcDoor") else "window" if filling.is_a("IfcWindow") else ""
            if not kind:
                continue
            names = doc.ifc.material_names(filling.GlobalId)
            key, category = "", ""
            for name in names:
                key, category = _material(name)
                if key and key not in ("vidro", "vidro_fosco"):
                    break
            out.append(jn.Opening(filling.GlobalId, kind, w.guid, float(lo[0]), float(hi[0]), float(lo[2]),
                                  float(hi[2]), filling.Tag or filling.Name or "", key, category,
                                  kn.frame_system(kind, key, category), _status(doc, filling.GlobalId)))
    return out


def _slabs(doc):
    out = []
    for obj in sorted(doc.objects.values(), key=lambda o: str(o.id)):
        if not obj.is_bim:
            continue
        if obj.ifc_class == "IfcSlab":
            info = doc.ifc.slab_outline(obj.id)
            if info is None or len(info.get("outline") or ()) < 3:
                continue
            element = doc.ifc.by_guid(obj.id)
            roof = getattr(element, "PredefinedType", None) == "ROOF"
            layers = _layers(doc, [obj.id]).get(obj.id) or ()
            out.append(jn.Slab(obj.id, obj.name or "", obj.storey or "", tuple(map(tuple, info["outline"])),
                               float(info["bottom"]), float(info["top"]), roof, False, layers, _status(doc, obj.id)))
        elif obj.ifc_class == "IfcRoof":
            try:
                p = doc.ifc.roof_params(obj.id)
            except Exception:                           # noqa: BLE001
                continue
            if len(p.get("outline") or ()) < 3:
                continue
            pitched = p["form"] != "flat"
            spec = p.get("spec")
            layers = tuple(jn.Layer(k, (catalog.MATERIALS[k].name_pt if k in catalog.MATERIALS else k), float(t), "",
                                    catalog.MATERIALS[k].category if k in catalog.MATERIALS else "")
                           for k, t in (spec.layers if spec is not None else ()))
            out.append(jn.Slab(obj.id, obj.name or "", obj.storey or "", tuple(map(tuple, p["outline"])),
                               float(p["eave"]), float(p["eave"]) + float(p["thickness"]), True, pitched, layers,
                               _status(doc, obj.id)))
    return out


def _columns(doc):
    out = []
    for obj in sorted(doc.objects.values(), key=lambda o: str(o.id)):
        if not obj.is_bim or obj.ifc_class != "IfcColumn" or doc.ifc.kind_of(obj.id) != "column":
            continue
        try:
            centre, x, (ha, hb), base, top = doc.ifc.column_box(obj.id)
        except Exception:                               # noqa: BLE001
            continue
        y = (-x[1], x[0])
        box = tuple((float(centre[0] + sx * ha * x[0] + sy * hb * y[0]), float(centre[1] + sx * ha * x[1] + sy * hb * y[1]))
                    for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)))
        names = doc.ifc.material_names(obj.id)
        key = _material(names[0])[0] if names else ""
        out.append(jn.Column(obj.id, obj.name or "", obj.storey or "", box, float(base), float(top), key,
                             _status(doc, obj.id)))
    return out


def _rooms(doc):
    from ..verify import reader
    from . import program_rules
    facts = reader.read(doc)
    try:
        uses = program_rules.room_uses(doc, facts)
    except Exception:                                   # noqa: BLE001
        uses = {}
    out = []
    for guid, room in facts.rooms.items():
        outline = tuple((float(x), float(y)) for x, y in (room.outline or ()))
        info = facts.infos.get(guid) or {}
        use = room.use or uses.get(guid) or "outro"
        out.append(jn.Room(guid, room.name or "", use, room.storey or "", outline, float(info.get("level") or 0.0),
                           tuple(sorted((facts.contents.get(guid) or {}).keys()))))
    return out, facts


def _laid_finishes(doc, rooms):
    """(0.705) [junctions.Finish] — AutoFinishing's coverings and false ceilings still in the model, each with its
    room, role, finish, layers and box."""
    from . import finish as finish_model
    storeys = {r.guid: r.storey for r in rooms}
    found = []
    try:
        for source in (finish_model.existing(doc), finish_model.existing_ceilings(doc)):
            for room, made in source.items():
                for m in made:
                    found.append((room, m))
    except Exception:                                   # noqa: BLE001 — (nothing finished, or not readable)
        return []
    if not found:
        return []
    layers = _layers(doc, [m.guid for _room, m in found])
    out = []
    for room, m in found:
        obj = doc.get(m.guid)
        bounds = obj.mesh.bounds() if obj is not None and getattr(obj, "mesh", None) is not None else None
        if bounds is None or room not in storeys:
            continue
        own = layers.get(m.guid) or ()
        thickness = sum(l.thickness for l in own)
        out.append(jn.Finish(m.guid, room, storeys[room], str(m.stamp.get("role") or ""), m.finish,
                             finish_model.finish_name(m.finish) if m.finish else "", float(thickness),
                             tuple(float(x) for x in bounds[0]), tuple(float(x) for x in bounds[1]), own))
    out.sort(key=lambda f: (f.room, f.role, f.guid))
    return out


def _plan_frame(doc, element):
    """(origin (x, y, z), x axis in plan (unit)) of an element's placement; None if not read."""
    import numpy as np
    try:
        m = doc.ifc._placement_si(element)
    except Exception:                                   # noqa: BLE001
        return None
    x = np.array((float(m[0, 0]), float(m[1, 0])))
    size = float(np.linalg.norm(x))
    if size < 1e-9:
        return None
    return m, tuple(float(c) for c in m[:3, 3]), tuple(float(c) for c in x / size)


def _stairs(doc):
    """(0.708) [junctions.Stair] — the stairs the program made (of a slab, or steel ones on stringers): each one's
    foot and first flight's way from its placement and its own layout."""
    import numpy as np
    from ..core import stairs as core_stairs
    out = []
    for obj in sorted(doc.objects.values(), key=lambda o: str(o.id)):
        if not obj.is_bim or obj.ifc_class != "IfcStair":
            continue
        kind = doc.ifc.kind_of(obj.id)
        element = doc.ifc.by_guid(obj.id)
        frame = _plan_frame(doc, element) if element is not None else None
        if kind not in ("stair", "steel_stair") or frame is None:
            continue
        m, foot, d = frame
        try:
            if kind == "stair":
                p = doc.ifc.stair_params(obj.id)
                rise, width, going, waist, form = p["rise"], p["width"], p["going"], p["waist"], p["form"]
                spec = p.get("spec")
                material = spec.layers[0][0] if spec is not None and spec.layers else ""
            else:
                p = doc.ifc._params(element)
                rise, width, going = float(p["Desnivel"]), float(p["Largura"]), float(p["Cobertor"])
                waist, form = 0.0, "straight"
                names = doc.ifc.material_names(obj.id)
                material = _material(names[0])[0] if names else ""
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
        n, h = core_stairs.risers(rise)
        flights, landings = (), ()

        def world_point(x, y, z):
            w = m @ np.array((x, y, z, 1.0))
            return tuple(float(c) for c in w[:3])

        def world_way(dx, dy):
            way = m[:3, :3] @ np.array((dx, dy, 0.0))
            size = float(np.linalg.norm(way[:2])) or 1.0
            return (float(way[0] / size), float(way[1] / size))
        if kind == "stair" and form != "spiral":        # (its flights and landings, from its own frame)
            pieces = core_stairs.layout(form, rise, width, going, p["turn"])
            flights = tuple((world_point(ox, oy, z0), world_way(dx, dy), int(k))
                            for _k, (ox, oy), (dx, dy), k, _h, z0 in (pc for pc in pieces if pc[0] == "flight"))
            landings = tuple((tuple(world_point(x, y, z)[:2] for x, y in ring), world_point(0.0, 0.0, z)[2])
                             for _k, ring, z in (pc for pc in pieces if pc[0] == "landing"))
            if flights:                                 # (its first flight: the stair's foot and way)
                foot, d, n = flights[0]
                h = next(pc[4] for pc in pieces if pc[0] == "flight")
        elif kind == "steel_stair":
            flights = ((tuple(float(c) for c in foot), tuple(float(c) for c in d), int(n)),)
        out.append(jn.Stair(obj.id, obj.name or "", obj.storey or "", foot, d, int(n), float(h), float(going),
                            float(waist), float(width), form, material, kind == "steel_stair", _status(doc, obj.id),
                            flights, landings))
    return out


def _ramps(doc):
    """(0.708) [junctions.Ramp] — the ramps the program made."""
    out = []
    for obj in sorted(doc.objects.values(), key=lambda o: str(o.id)):
        if not obj.is_bim or obj.ifc_class != "IfcRamp" or doc.ifc.kind_of(obj.id) != "ramp":
            continue
        try:
            start, end, width, rise, thickness = doc.ifc.ramp_params(obj.id)
            spec = doc.ifc.ramp_spec(obj.id)
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
        dx, dy = float(end[0] - start[0]), float(end[1] - start[1])
        length = (dx * dx + dy * dy) ** 0.5
        if length < 1e-6:
            continue
        material = spec.layers[0][0] if spec is not None and spec.layers else ""
        out.append(jn.Ramp(obj.id, obj.name or "", obj.storey or "", tuple(float(c) for c in start),
                           (dx / length, dy / length), length, float(width), float(rise), float(thickness), material,
                           _status(doc, obj.id)))
    return out


def _railings(doc):
    """(0.708) [junctions.Railing] — the guards the program made, each with its type."""
    out = []
    for obj in sorted(doc.objects.values(), key=lambda o: str(o.id)):
        if not obj.is_bim or obj.ifc_class != "IfcRailing" or doc.ifc.kind_of(obj.id) != "railing":
            continue
        try:
            p = doc.ifc.railing_params(obj.id)
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
        rt = p["rtype"]
        path = [tuple(float(c) for c in q) for q in p["path"]]
        if p["closed"] and path:
            path.append(path[0])
        materials = [rt.top_mat if rt.top != "none" else "", rt.post_mat if rt.has_posts else "",
                     rt.infill_mat if rt.infill != "none" else "", rt.hand_mat if rt.hand else ""]
        out.append(jn.Railing(obj.id, obj.name or "", obj.storey or "", tuple(path), float(p["height"]), p["type"],
                              rt.label(), rt.infill, bool(rt.hand), tuple(dict.fromkeys(m for m in materials if m)),
                              _status(doc, obj.id)))
    return out


class Reading:
    """The model as AutoDetails and AutoSpecification read it, at one revision."""

    def __init__(self, doc):
        self.storeys = sorted(doc.storeys(), key=lambda s: (s[2], s[1]))
        self.walls, self.unread = _walls(doc, self.storeys)
        self.openings = _openings(doc, self.walls)
        self.slabs = _slabs(doc)
        self.columns = _columns(doc)
        self.rooms, self.facts = _rooms(doc)
        self.finishes = _laid_finishes(doc, self.rooms)
        self.stairs, self.ramps, self.railings = _stairs(doc), _ramps(doc), _railings(doc)     # (0.708)
        self.model = jn.Model(self.walls, self.openings, self.slabs, self.columns, self.rooms,
                              self.storeys[0][2] if self.storeys else 0.0, self.finishes, self.stairs, self.ramps,
                              self.railings)
        jn.mark_exterior(self.model)
        self.junctions = jn.find(self.model)
        self.groups = jn.group(self.junctions)


def read(doc):
    found = READ.get(doc)
    if found is Kept.MISS:
        found = READ.put(doc, Reading(doc))
    return found


def library():
    return kn.load()


def storey_names(doc):
    return {guid: name for guid, name, _level in doc.storeys()}


def needs(doc, reading=None, st=None, lib=None):
    reading = reading or read(doc)
    st = st or state(doc)
    return rq.analyse(reading.groups, lib or library(), st["phase"], st["profile"], st["choices"])


# ---------------------------------------------------------------- the detail register (§29, §48)

def _prefix(template):
    return DISCIPLINES.get(template.discipline if template else "ARQ", "DET-ARQ")


def register(doc, label, lib=None):
    """The list of details the project needs kept as its register: each need accepted gets a number (DET-ARQ-001…)
    that stays its own while the construction it documents is in the model; one that is no longer found is kept
    as «desatualizado» (never deleted: it may have been issued), one found again goes back to its state; one taken
    off the list by the designer is «arquivado». Returns (made, kept, stale, archived) as lists of numbers."""
    lib = lib or library()
    st = copy.deepcopy(state(doc))
    reading = read(doc)
    found = needs(doc, reading, st, lib)
    made, kept, stale, archived = [], [], [], []
    seen = set()
    today = datetime.date.today().isoformat()
    for need in found:
        seen.add(need.key)
        entry = st["details"].get(need.key)
        template = lib.templates.get(need.template)
        if not need.accepted:
            if entry is not None and entry.get("state") != "arquivado":
                entry["state"] = "arquivado"
                archived.append(entry["number"])
            continue
        elements = list(need.group.elements)
        if entry is None:
            prefix = _prefix(template)
            n = int(st["next"].get(prefix, 1))
            st["next"][prefix] = n + 1
            entry = {"number": "{}-{:03d}".format(prefix, n), "kind": need.kind, "template": need.template,
                     "state": "conceptual" if st["phase"] in ("estudo_previo", "anteprojeto") else "gerado",
                     "version": 1, "created": today, "scale": need.scale, "variant": need.variant}
            st["details"][need.key] = entry
            made.append(entry["number"])
        else:
            if entry.get("state") in ("desatualizado", "arquivado"):
                entry["state"] = "gerado"
            kept.append(entry["number"])
        entry.update({"elements": elements, "storeys": list(need.group.storeys), "count": need.group.count,
                      "template": need.template or entry.get("template", ""), "library_version":
                          template.version if template else 0, "exposure": need.group.exposure})
    for key, entry in st["details"].items():
        if key not in seen and entry.get("state") not in ("desatualizado", "arquivado", "substituido"):
            if entry.get("state") in ("aprovado", "emitido", "revisto"):
                entry["review"] = True                  # (§30: an approved one whose construction changed)
            entry["state"] = "desatualizado"
            stale.append(entry["number"])
    write_state(doc, st, label)
    return made, kept, stale, archived


# ---------------------------------------------------------------- the facts of the written documents (§31)

def _fmt_systems(walls, lang="pt"):
    seen = {}
    for w in walls:
        name = kn.SYSTEMS.get(w.system, kn.SYSTEMS["parede_generica"]).name(lang)
        seen.setdefault(name, set()).add(round(w.thickness * 100.0, 1))
    return ["{} ({} cm)".format(name, " / ".join(_cm(t) for t in sorted(cms))) for name, cms in seen.items()]


def _cm(value):
    text = "{:.1f}".format(value).rstrip("0").rstrip(".")
    return text.replace(".", ",")


def _area(polys):
    shapes = []
    for p in polys:
        try:
            q = Polygon(p)
            shapes.append(q if q.is_valid else q.buffer(0))
        except (ValueError, TypeError):
            continue
    return round(float(unary_union(shapes).area), 2) if shapes else 0.0


def facts(doc, lang="pt", reading=None):
    """The project's facts for the documents' clauses and fields: a flat dict of what the model and the project's
    data hold — nothing estimated. A value not known is left out (the clause asking for it is not put in, the field
    is marked «por definir»). Keys starting with «_» carry structured data (the storeys with their rooms)."""
    from ..verify import project as vproject
    from ..verify import uses as vuses
    reading = reading or read(doc)
    st = state(doc)
    tb = getattr(doc, "title_block", None) or {}
    out = {}

    def put(key, value):
        if value not in (None, "", [], ()):
            out[key] = value
    put("projeto.nome", tb.get("project") or _project_name(doc))
    put("projeto.cliente", tb.get("client"))
    put("projeto.local", tb.get("site"))
    put("projeto.autor", tb.get("author"))
    put("projeto.fase", rq.PHASE_NAMES.get(st["phase"], (st["phase"],))[0])
    try:
        settings = vproject.settings(doc)
    except Exception:                                   # noqa: BLE001
        settings = {}
    if settings.get("country"):
        put("projeto.pais", {"PT": "Portugal", "CV": "Cabo Verde"}.get(settings["country"], settings["country"]))
    if settings.get("building_use"):
        try:
            put("edificio.uso", vproject.label(vproject.BUILDING_USES, settings["building_use"], lang).lower())
        except Exception:                               # noqa: BLE001
            pass
    pdm = settings.get("pdm") or {}
    put("lote.pdm", pdm.get("name"))
    try:
        lot = doc.ifc.lot()
    except Exception:                                   # noqa: BLE001
        lot = None
    if lot and lot.get("area"):
        put("terreno.area", round(float(lot["area"]), 2))
    try:
        from ..verify import measures, reader, urban
        ctx = measures.Context(doc, reader.read(doc), settings)
        put("area.implantacao", urban.implantation(ctx))
        put("area.construcao", urban.floor_area(ctx))
    except Exception:                                   # noqa: BLE001
        pass
    names = storey_names(doc)
    used = [s for s in reading.storeys if any(w.storey == s[0] for w in reading.walls)
            or any(r.storey == s[0] for r in reading.rooms)]
    put("building.storeys", len(used))
    put("building.storey_names", [s[1] for s in used])
    put("building.basement", any(s[2] < -1.0 for s in used) or None)
    inner = [r for r in reading.rooms if not vuses.is_exterior(r.use)]
    put("rooms.count", len(inner))
    put("rooms.area", round(sum(_area([r.outline]) for r in inner), 2) if inner else None)
    put("rooms.exterior", [r.name or vuses.label(r.use, lang) for r in reading.rooms if vuses.is_exterior(r.use)])
    storeys = []
    for guid, name, level in reading.storeys:
        rooms = [{"name": r.name, "use": r.use, "use_name": vuses.label(r.use, lang) if r.use != "outro" else "",
                  "area": _area([r.outline])} for r in reading.rooms if r.storey == guid]
        if rooms:
            storeys.append({"name": name, "level": level, "rooms": rooms})
    out["_storeys"] = storeys
    walls = reading.walls
    put("walls.count", len(walls))
    put("walls.systems", list(dict.fromkeys(kn.SYSTEMS[w.system].name(lang) for w in walls if w.system in kn.SYSTEMS)))
    put("walls.exterior", _fmt_systems([w for w in walls if w.external], lang))
    put("walls.interior", _fmt_systems([w for w in walls if not w.external], lang))
    industrial = [kn.SYSTEMS[w.system].name(lang) for w in walls if kn.SYSTEMS.get(w.system) and
                  kn.SYSTEMS[w.system].industrial]
    put("walls.industrial", list(dict.fromkeys(industrial)))
    for key in ("lsf", "wood_frame", "etics"):
        put("walls." + key, any(w.system == key for w in walls) or None)
    roofs = [s for s in reading.slabs if s.roof]
    flat, pitched = [s for s in roofs if not s.pitched], [s for s in roofs if s.pitched]
    out["roof.flat"] = bool(flat)
    out["roof.pitched"] = bool(pitched)
    if flat:
        put("roof.flat_area", _area([s.outline for s in flat]))
    if pitched:
        put("roof.pitched_area", _area([s.outline for s in pitched]))
    windows = [o for o in reading.openings if o.kind == "window"]
    doors = [o for o in reading.openings if o.kind == "door"]
    put("windows.count", len(windows))
    put("windows.systems", list(dict.fromkeys(kn.SYSTEMS[o.system].name(lang) for o in windows)))
    put("doors.count", len(doors))
    wall_ext = {w.guid for w in walls if w.external}
    out["doors.exterior"] = sum(1 for o in doors if o.wall in wall_ext) if doors else None
    if out["doors.exterior"] is None:
        out.pop("doors.exterior")
    columns = len(reading.columns)
    beams = sum(1 for o in doc.objects.values() if o.is_bim and o.ifc_class == "IfcBeam")
    floor_slabs = sum(1 for s in reading.slabs if not s.roof)
    out["structure.any"] = bool(columns or beams)
    put("structure.columns", columns)
    put("structure.beams", beams)
    put("structure.slabs", floor_slabs)
    try:
        from . import autostructure
        if autostructure.read(doc).made:
            out["structure.conceptual"] = True
    except Exception:                                   # noqa: BLE001
        pass
    counts = {}
    for o in doc.objects.values():
        if o.is_bim:
            counts[o.ifc_class] = counts.get(o.ifc_class, 0) + 1
    put("stairs.count", counts.get("IfcStair", 0) + counts.get("IfcStairFlight", 0) or None)
    put("elevators.count", counts.get("IfcTransportElement", 0) or None)
    _services(doc, out)
    _finishes(doc, out, lang)
    put("phase", st["phase"])
    out["_urban"] = _urban_rows(out)
    return out


def _project_name(doc):
    found = doc.ifc.file.by_type("IfcProject")
    return (found[0].Name or "") if found else ""


def _services(doc, out):
    water = drain = electrical = 0
    for o in doc.objects.values():
        if not o.is_bim:
            continue
        if o.ifc_class in ("IfcPipeSegment", "IfcPipeFitting"):
            system = ""
            try:
                system = str(doc.ifc._params(doc.ifc.by_guid(o.id)).get("Rede") or "").lower()
            except Exception:                           # noqa: BLE001
                pass
            if "esgot" in system or "drenag" in system or "residu" in system or "pluvia" in system:
                drain += 1
            else:
                water += 1
        elif o.ifc_class in ("IfcCableSegment", "IfcCableCarrierSegment", "IfcElectricDistributionBoard",
                             "IfcOutlet", "IfcSwitchingDevice", "IfcLightFixture", "IfcLamp"):
            electrical += 1
    if water:
        out["water.pipes"] = water
    if drain:
        out["drain.pipes"] = drain
    if electrical:
        out["electrical.count"] = electrical


def _finishes(doc, out, lang):
    """The finishes the model has (AutoFinishing's, or a room's covering names) — their names only."""
    floors, walls = [], []
    try:
        from . import finish
        for _room, made in finish.existing(doc).items():
            for m in made:
                role = (m.stamp or {}).get("role", "")
                name = finish.finish_name(m.finish) if m.finish else ""
                if not name:
                    continue
                (floors if role == "floor" else walls if role in ("walls", "above", "zone") else []).append(name)
    except Exception:                                   # noqa: BLE001
        pass
    if floors:
        out["finish.floors"] = list(dict.fromkeys(floors))
    if walls:
        out["finish.walls"] = list(dict.fromkeys(walls))


def _urban_rows(out):
    rows = []
    for key, name in (("terreno.area", "Área do terreno (m²)"), ("area.implantacao", "Área de implantação (m²)"),
                      ("area.construcao", "Área bruta de construção (m²)"), ("building.storeys", "Número de pisos")):
        if key in out:
            from ..core.techdoc import conditions as cond
            rows.append((name, cond.words(out[key])))
    return rows


def wall_thicknesses_cm(reading):
    """Every thickness a wall of the model has, whole and of its structural core (what a text may name)."""
    out = set()
    for w in reading.walls:
        out.add(round(w.thickness * 100.0, 1))
        for l in w.layers:
            if l.function == "structure" or l.category in ("brick", "concrete"):
                out.add(round(l.thickness * 100.0, 1))
    return out


# ---------------------------------------------------------------- the written documents

def compose(doc, key, lang="pt", lib=None, reading=None):
    st = state(doc)
    entry = st["documents"].get(key) or {}
    found = facts(doc, lang, reading)
    if key == "memoria_justificativa":
        found["_rules"] = _rule_rows(doc)
    elif key == MEMORIA:
        found.update(memoria_facts(doc, lib, lang, reading))
    elif key == CADERNO:
        found.update(caderno_facts(doc, lib, lang, reading))
    return dm.compose(key, found, lib or library(), entry.get("manual") or {}, st.get("level", "convencional"),
                      lang), found


# ---------------------------------------------------------------- (0.706) the specification book's articles

CADERNO = "caderno_encargos"
NO_MAPS = ("betao_armado", "lsf", "wood_frame", "escadas", "guardas", "rampas")   # (works no map of the project lists)


def _material_name(key, lang="pt"):
    """A catalogue material's name ("" none known)."""
    spec = catalog.MATERIALS.get(key) if key else None
    if spec is None:
        return ""
    return spec.name_pt if lang == "pt" else getattr(spec, "name_en", "") or spec.name_pt


def _wall_area(w):
    return w.length * max(0.0, w.top - w.base)


def _concrete(layers, whole):
    """(0.711) The concrete's thickness of an element by its layers (m): the layers of concrete together; the whole
    thickness when it has no layers read; None when its layers are read and none is of concrete (not measured)."""
    if not layers:
        return whole if whole > 1e-6 else None
    depth = sum(l.thickness for l in layers if l.category == "concrete")
    return depth if depth > 1e-6 else None


def _plastered_sides(w):
    """(0.711) How many faces of a wall are plastered: its outer and inner layers of plaster (reboco, estuque)."""
    if not w.layers:
        return 0
    faces = (w.layers[0], w.layers[-1]) if len(w.layers) > 1 else (w.layers[0],)
    return sum(1 for l in faces if l.category == "plaster")


def _slab_concrete(s):
    """(0.711) A slab's concrete (m³): its area in plan × the thickness of its concrete; None not measured."""
    depth = _concrete(s.layers, s.top - s.bottom)
    return None if depth is None else _area([s.outline]) * depth


def _column_concrete(doc, c):
    """(0.711) A column's concrete (m³): its section's own area (a round one's, an L's, a T's — ifc.edit.profile_size)
    × its height; None not read."""
    try:
        import ifcopenshell.util.element as ue
        from ..ifc.edit import profile_size
        e = doc.ifc.by_guid(c.guid)
        profile = ue.get_material(e, should_skip_usage=True).MaterialProfiles[0].Profile
        area = profile_size(profile)[2] * doc.ifc.unit_scale ** 2
    except Exception:                                   # noqa: BLE001
        return None
    v = area * max(0.0, c.top - c.base)
    return v if v > 1e-9 else None


def _skirting_length(doc, f):
    """(0.711) A skirting's length as laid by AutoFinishing (m): its face's area over its finish's height (as the
    finishes' quantities measure it); None when it is not read."""
    from ..core import covering_finishes as cf
    try:
        h = cf.finish(f.finish).h if f.finish in cf.FINISHES else 0.0
        if h > 1e-6 and doc.ifc.kind_of(f.guid) == "tiled_covering":
            return float(doc.ifc.tiled_face(f.guid)[1].area) / h
    except Exception:                                   # noqa: BLE001
        return None
    return None


def _finish_area(doc, f):
    """The area of a finish laid by AutoFinishing, as the model holds it (m²); None when it is not read."""
    try:
        if f.role == "false_ceiling":
            from . import finish as finish_model
            return float(finish_model.ceiling_quantities(doc, f.guid)["area"])
        if doc.ifc.kind_of(f.guid) == "tiled_covering":
            return float(doc.ifc.tiled_face(f.guid)[1].area)
    except Exception:                                   # noqa: BLE001
        return None
    return None


def caderno_facts(doc, lib=None, lang="pt", reading=None):
    """The facts of the specification book: {"_articles": [article], "caderno.artigos": what they hold} — one
    article each specification of the library a work of the model calls for (the systems of its walls, its roofs,
    slabs and structure, its windows and doors, the finishes and false ceilings laid, the wet rooms). Each with its
    fields as the library has them, where it is in the model, the quantity measured in the model with how it was
    measured (none when the model does not hold it: «por medir»), the details of the register that draw it and the
    maps it refers to. Nothing is estimated."""
    from ..core import covering_finishes as cf
    from ..verify import uses as vuses
    reading = reading or read(doc)
    lib = lib or library()
    rooms = {r.guid: r for r in reading.rooms}
    found = {}                  # spec key → {"quantities" {how: q}, "unmeasured", "where", "products", "guids"}

    def put(spec, quantity=None, measure="", where=(), products=(), guid=""):
        if spec not in lib.specs:
            return
        a = found.setdefault(spec, {"quantities": {}, "unmeasured": 0, "where": [], "products": [], "guids": set()})
        if guid:
            a["guids"].add(guid)
        if quantity is not None and measure:
            a["quantities"][measure] = a["quantities"].get(measure, 0.0) + quantity
        elif measure == "unmeasured":
            a["unmeasured"] += 1
        for w in where:
            if w and w not in a["where"]:
                a["where"].append(w)
        for p in products:
            if p and p not in a["products"]:
                a["products"].append(p)

    measured_finish = {"reboco", "pintura"}             # a wall's own plaster: measured by its finishes, not by it
    for w in reading.walls:
        system = kn.SYSTEMS.get(w.system)
        if system is None or w.status == "DEMOLISH":
            continue
        where = t("techdoc.spec.walls_ext") if w.external else t("techdoc.spec.walls_int")
        for spec in system.specs:
            unit = lib.specs[spec].unit if spec in lib.specs else ""
            if spec == "reboco":                        # (0.711) its plastered faces, each length × height
                sides = _plastered_sides(w)
                if not sides and w.layers:              # (its faces are read and bare: no plaster of its own)
                    continue
                put(spec, _wall_area(w) * sides if sides else None, "plaster_walls" if sides else "unmeasured",
                    (where,), (system.name(lang),), w.guid)
            elif spec == "betao_armado":                # (0.711) length × height × its concrete
                depth = _concrete(w.layers, w.thickness)
                put(spec, _wall_area(w) * depth if depth else None,
                    "concrete_walls" if depth else "unmeasured", (where,), (system.name(lang),), w.guid)
            elif unit == "m2" and spec not in measured_finish:
                put(spec, _wall_area(w), "walls", (where,), (system.name(lang),), w.guid)
            else:
                put(spec, where=(where,), products=(system.name(lang),), guid=w.guid)
    for s in reading.slabs:
        if s.status == "DEMOLISH":
            continue
        if s.roof:
            system = kn.SYSTEMS[kn.roof_system(s.pitched)]
            for spec in system.specs:
                unit = lib.specs[spec].unit if spec in lib.specs else ""
                if spec == "betao_armado":              # (0.711) the roof's slab: its concrete
                    v = _slab_concrete(s)
                    put(spec, v, "concrete_slabs" if v is not None else "unmeasured", (t("techdoc.spec.roofs"),),
                        (system.name(lang),), s.guid)
                    continue
                put(spec, _area([s.outline]) if unit == "m2" else None, "roof_plan",
                    (t("techdoc.spec.roofs"),), (system.name(lang),), s.guid)
        else:
            v = _slab_concrete(s)                       # (0.711) its concrete: area in plan × thickness
            put("betao_armado", v, "concrete_slabs" if v is not None else "unmeasured", (t("techdoc.spec.slabs"),),
                (kn.SYSTEMS["laje_betao"].name(lang),), s.guid)
    for c in reading.columns:
        if c.status == "DEMOLISH":
            continue
        known = catalog.MATERIALS.get(c.material) if c.material else None
        if known is not None and known.category not in ("concrete", ""):
            continue                                    # (0.711) a steel or timber column: no concrete of its own
        v = _column_concrete(doc, c)
        put("betao_armado", v, "concrete_columns" if v else "unmeasured",
            (t("techdoc.spec.columns"),), guid=c.guid)
    for o in reading.openings:
        system = kn.SYSTEMS.get(o.system)
        if system is None or o.status == "DEMOLISH":
            continue
        for spec in system.specs:
            put(spec, 1.0, "count", (o.name or "",), (system.name(lang),), o.guid)
    for f in reading.finishes:
        group = cf.FINISHES[f.finish].group if f.finish in cf.FINISHES else ""
        spec = kn.finish_spec(f.role, f.finish, group)
        room = rooms.get(f.room)
        name = (room.name or vuses.label(room.use, lang)) if room is not None else ""
        unit = lib.specs[spec].unit if lib.specs.get(spec) is not None else ""
        if unit == "m2":
            area = _finish_area(doc, f)
            measure = "finish" if area is not None else "unmeasured"
        elif unit == "m" and f.role == "skirting":      # (0.711) a skirting's length
            area = _skirting_length(doc, f)
            measure = "skirting_length" if area is not None else "unmeasured"
        else:
            area, measure = None, ""
        put(spec, area, measure, (name,), (f.name or f.finish,), f.guid)
    for r in reading.rooms:
        if r.use in jn.WET_USES:
            put("impermeabilizacao_zona_humida", _area([r.outline]), "wet_floor",
                (r.name or vuses.label(r.use, lang),), guid=r.guid)
    for s in getattr(reading, "stairs", ()):           # (0.708) stairs, guards, ramps
        if s.status != "DEMOLISH":
            put("escadas", 1.0, "count", (s.name or t("techdoc.spec.stairs"),), (_material_name(s.material, lang),),
                s.guid)
    for g in getattr(reading, "railings", ()):
        if g.status != "DEMOLISH":
            put("guardas", g.length, "railing_length", (g.name or t("techdoc.spec.railings"),), (g.type_name,),
                g.guid)
    for r in getattr(reading, "ramps", ()):
        if r.status != "DEMOLISH":
            put("rampas", r.length * r.width, "ramp_plan", (r.name or t("techdoc.spec.ramps"),),
                (_material_name(r.material, lang),), r.guid)
    entries = _register_of_specs(doc, lib, reading)

    def draws(spec, a, entry):
        """A detail draws an article: its template names the work (knowledge.details_of_spec), or it is of the
        article's chapter and cut through one of the article's own elements (a threshold of a timber door)."""
        template = lib.templates[entry[2]]
        return kn.details_of_spec(spec, template) or (spec.chapter in template.articles and entry[3] & a["guids"])
    maps = _maps(doc)
    articles = []
    for key, a in found.items():
        spec = lib.specs[key]
        quantities = [[m, int(round(q)) if m == "count" else round(q, 2)] for m, q in sorted(a["quantities"].items())]
        where = [w for w in a["where"] if w]
        articles.append({
            "spec": key, "code": spec.code, "name": spec.name, "chapter": spec.chapter, "unit": spec.unit,
            "values": {k: spec.value(k) for k, _n in kn.SPEC_FIELDS if spec.value(k)},
            "quantities": quantities, "unmeasured": a["unmeasured"],
            "where": where[:MOST_PLACES] + (["…"] if len(where) > MOST_PLACES else []),
            "products": a["products"][:MOST_PLACES],
            "details": [d for d in entries if draws(spec, a, d)],
            "maps": [m for m in maps.get(spec.chapter, ()) if m] if key not in NO_MAPS else []})
    articles.sort(key=lambda a: (a["chapter"], a["code"]))
    for a in articles:
        a["guids"] = sorted(found[a["spec"]]["guids"])  # (0.709: the elements it specifies — the schedules' links)
    return {"_articles": [dict(a, details=[d[:2] for d in a["details"]]) for a in articles],
            # (what the book was made from, for its fingerprint: a quantity, a place or a detail changed — out of date)
            "caderno.artigos": [[a["code"], a["quantities"], a["unmeasured"], a["where"], [d[0] for d in a["details"]],
                                 a["maps"]] for a in articles]}


MOST_PLACES = 24
SPECIFIED = Kept()


def articles_of_details(doc, lang="pt"):
    """(0.707) The cross references of the details to the specification book: {detail number: [(article number,
    specification code, name)]} — the articles that list the detail, numbered as the book numbers them (by chapter,
    in order). Kept until the model changes."""
    found = SPECIFIED.get(doc, lang)
    if found is not Kept.MISS:
        return found
    out, count = {}, {}
    for a in caderno_facts(doc, None, lang)["_articles"]:
        count[a["chapter"]] = count.get(a["chapter"], 0) + 1
        number = "{}.{:02d}".format(a["chapter"], count[a["chapter"]])
        for d in a["details"]:
            out.setdefault(d[0], []).append((number, a["code"], a["name"]))
    return SPECIFIED.put(doc, out, lang)


LINKED = Kept()


def links_of_elements(doc, lang="pt"):
    """(0.709) What the documents say of each element: {guid: {"details": [detail number], "articles": [(article
    number, specification code)]}} — the details of the register cut through it (it is a junction's first element:
    a window of its jamb, sill, head) and the articles of the specification book that specify it, numbered as the
    book numbers them. Empty while the register is. Kept until the model changes."""
    found = LINKED.get(doc, lang)
    if found is not Kept.MISS:
        return found
    out = {}
    if state(doc)["details"]:
        reading = read(doc)
        for number, _name, _template, mains in _register_of_specs(doc, library(), reading):
            for guid in mains:
                out.setdefault(guid, {"details": [], "articles": []})["details"].append(number)
        count = {}
        for a in caderno_facts(doc, None, lang, reading)["_articles"]:
            count[a["chapter"]] = count.get(a["chapter"], 0) + 1
            number = "{}.{:02d}".format(a["chapter"], count[a["chapter"]])
            for guid in a.get("guids", ()):
                out.setdefault(guid, {"details": [], "articles": []})["articles"].append((number, a["code"]))
    return LINKED.put(doc, out, lang)


MEMORIA = "memoria_descritiva"


def memoria_facts(doc, lib=None, lang="pt", reading=None):
    """(0.710) The details of the register each section of the descriptive report refers to: {"_details": {section:
    [«DET-ARQ-002 Janela — corte pelo peitoril (folha «…»)»]}, "memoria.pormenores": the same}} — by the section
    of their category (knowledge.MEMORIA_OF_CATEGORY), in their order; {} while the register is empty. They count in
    the report's fingerprint: a detail in or out of the list, or put on a sheet — out of date."""
    reading = reading or read(doc)
    lib = lib or library()
    words = {}
    if not state(doc)["details"]:
        return {}
    for number, name, template, _mains in _register_of_specs(doc, lib, reading):
        where = kn.memoria_section(lib.templates[template].category)
        if where is not None:
            words.setdefault(where[1], []).append("{} {}".format(number, name))
    return {"_details": words, "memoria.pormenores": words} if words else {}


def memoria_made(doc):
    """(0.710) Whether the descriptive report has been made (a version of it is kept)."""
    return bool((state(doc)["documents"].get(MEMORIA) or {}).get("current"))


def book_made(doc):
    """(0.707) Whether the specification book has been made (a version of it is kept)."""
    return bool((state(doc)["documents"].get(CADERNO) or {}).get("current"))


def _register_of_specs(doc, lib, reading):
    """The details of the register a specification book can refer to: [(number, «name — sheet», template key, the
    main elements it is cut through)] — those listed, drawn or not, with the sheet each is drawn on."""
    from . import detail_drawings as dd
    st = state(doc)
    sheets = dd.sheets_of_details(doc)
    out = []
    for key, entry in sorted(st["details"].items(), key=lambda kv: kv[1]["number"]):
        if entry.get("state") not in dd.SHOWN_IN_INDEX or entry.get("template") not in lib.templates:
            continue
        name = dd.detail_name(entry, lib).split(" — ", 1)[-1]
        sheet = sheets.get(key)
        group = dd.group_of(reading, key)
        mains = {j.elements[0] for j in group.junctions if j.elements} if group is not None else set()
        out.append((entry["number"], t("techdoc.spec.detail_on", name=name, sheet=sheet) if sheet else name,
                    entry["template"], mains))
    return out


def _maps(doc):
    """The maps a chapter's articles refer to, as the project has them: {chapter: [words]} — the schedule of
    openings (its sheets — 0.709 —, or the program's own table, always there when there are openings) and the
    finishes schedule's sheets (AutoFinishing's: «por gerar» when there are finishes but no sheet)."""
    out = {}
    names = [s.name for s in getattr(doc, "sheets", ()) or ()]
    finish_map = t("finish.plan.map")
    on = [n for n in names if finish_map.lower() in (n or "").lower()]
    words = t("techdoc.spec.map_on", name=finish_map, sheets=", ".join(on)) if on else \
        t("techdoc.spec.map_missing", name=finish_map)
    for chapter in ("10", "14"):
        out[chapter] = [words]
    openings = t("tree.openings")
    placed = [s.name for s in getattr(doc, "sheets", ()) or () if any(p.kind == "openings" for p in s.views)]
    words = t("techdoc.spec.detail_on", name=openings, sheet="», «".join(placed)) if placed else \
        t("techdoc.spec.map_table", name=openings)             # (0.709: on its sheet once put there)
    for chapter in ("11", "12", "13"):
        out[chapter] = [words]
    return out


def _rule_rows(doc):
    """The Verifier's last results as rows (rule, result, source) — only what was checked; nothing claimed."""
    try:
        from ..verify import check as verifier
        result = verifier.check(doc)
    except Exception:                                   # noqa: BLE001
        return []
    words = {"ok": "cumpre", "fail": "não cumpre", "unknown": "não medido"}
    by_rule = {}
    for f in result.findings:
        status = "excecao" if f.excepted else f.status
        row = by_rule.setdefault(f.rule.id, [f.rule.title, set(), f.rule.article or f.rule.pack])
        row[1].add(status)
    rows = []
    for title, statuses, source in by_rule.values():
        status = "fail" if "fail" in statuses else "unknown" if "unknown" in statuses else "ok"
        rows.append((title, words.get(status, status) + (" (com exceção aceite)" if "excecao" in statuses else ""),
                     source))
    return sorted(rows)[:200]


def generate(doc, key, label, lang="pt"):
    """The document made again from the model and kept, with the designer's paragraphs: a new version only when
    its text changes. An issued version is never changed: the new one is a revision of it (§55).
    Returns (entry, the composed document, changed)."""
    composed, _facts = compose(doc, key, lang)
    st = copy.deepcopy(state(doc))
    entry = st["documents"].setdefault(key, {"manual": {}, "version": 0, "state": "gerado", "history": [],
                                             "issued": []})
    data = composed.to_dict()
    changed = entry.get("current") != data
    if changed:
        entry["version"] = int(entry.get("version") or 0) + 1
        entry["current"] = data
        entry["date"] = datetime.date.today().isoformat()
        entry["state"] = "incompleto" if composed.missing or composed.prompts else "gerado"
        entry.setdefault("history", []).append({"version": entry["version"], "date": entry["date"],
                                                "fingerprint": composed.fingerprint})
        entry["history"] = entry["history"][-HISTORY:]
        write_state(doc, st, label)
    return entry, composed, changed


def set_paragraph(doc, key, section, text, label, pid="", locked=None, remove=False):
    """A paragraph of the designer's in a document's section: added (no id), changed or removed (its id), locked or
    unlocked. A paragraph over a clause (its id «c:<clause>») locked stands in place of the generated one."""
    st = copy.deepcopy(state(doc))
    entry = st["documents"].setdefault(key, {"manual": {}, "version": 0, "state": "gerado", "history": [],
                                             "issued": []})
    rows = entry.setdefault("manual", {}).setdefault(section, [])
    found = next((r for r in rows if r["id"] == pid), None) if pid else None
    if remove:
        if found is None:
            return None
        rows.remove(found)
    elif found is None:
        pid = pid or "m:{}:{}".format(section, 1 + max([int(r["id"].rsplit(":", 1)[1]) for r in rows
                                                        if r["id"].startswith("m:") and
                                                        r["id"].rsplit(":", 1)[1].isdigit()] or [0]))
        found = {"id": pid, "text": text, "locked": bool(locked)}
        rows.append(found)
    else:
        if text:
            found["text"] = text
        if locked is not None:
            found["locked"] = bool(locked)
    write_state(doc, st, label)
    return found or {"id": pid}


def issue(doc, key, label):
    """The document as it is now issued: its text kept as it is (never changed afterwards); returns its version."""
    st = copy.deepcopy(state(doc))
    entry = st["documents"].get(key)
    if not entry or not entry.get("current"):
        return None
    if any(i["version"] == entry["version"] for i in entry.get("issued") or ()):
        return entry["version"]
    entry.setdefault("issued", []).append({"version": entry["version"], "date": datetime.date.today().isoformat(),
                                           "document": copy.deepcopy(entry["current"])})
    entry["state"] = "emitido"
    write_state(doc, st, label)
    return entry["version"]
