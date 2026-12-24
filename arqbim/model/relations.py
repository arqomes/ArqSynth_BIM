"""(0.745) AutoCoordination: what hangs on an element, and what it hangs on (docs/ARQSYNTH_AUTOCOORDINATION.md §4-C).

`Relations(doc)` reads the project as it is — nothing is kept in it, nothing is changed — and is good until the next change
(`current`). Three sources, each read once and only when it is needed:

    the program's own ties    an element's parameters that carry another's GlobalId (all of them: a tie nobody thought of here is
                              told among the things to look at again, not left out)
    the IFC's relations       openings and what fills them, joined walls, coverings, parts, ports, groups and circuits
    the plan                  the rooms a wall closes, what stands in a room, the points on a wall: nobody writes those down

What a link means and how far it leads is in core/coordination/relations.py. What a change would really do is not said here:
that is tried (model/impact.py)."""

import re

import numpy as np

from ..core.appliances import HEATERS
from ..core.coordination import relations as rl
from ..core.coordination import watch as wt
from ..core.coordination.relations import Link
from ..i18n import lang, t
from . import controls
from . import coordination as co
from . import coordination_watch as cw
from . import schedules

GUID = re.compile(r"(?<![0-9A-Za-z_$])[0-3][0-9A-Za-z_$]{21}(?![0-9A-Za-z_$])")
TOUCH = 0.03                # m: a wall this near a room's outline closes it…
ALONG = 0.10                # m: …along at least this much of it (not a corner only)
ON_WALL = 0.10              # m: a point this near a wall is on it
FILLING = 0.35              # m: a door this near a room's outline opens into it
LOCKS = ("MobilarTrancada", "AcabarTrancado", "AutoEstruturaTrancado", "AutoMEPTrancado")       # the modules' own locks
OF_THE_NETWORKS = (*HEATERS, "water_tank", "rain_tank", "water_pump", "inspection_chamber", "rain_chamber", "garden_tap")
IN_PLAN = ("furniture", "services")
SET_IN = ("IfcSanitaryTerminal", "IfcElectricAppliance", "IfcBurner")        # what a worktop is cut round


def name_of(doc, guid):
    """An element's or a room's name, its class's when it has none."""
    e = doc.ifc.by_guid(guid)
    if e is None:
        return guid
    if e.is_a("IfcSpace"):
        return co._room(doc, guid) or t("coord.rel.room")
    if e.Name:
        return e.Name
    try:
        return t("tree.cat." + e.is_a())
    except KeyError:
        return e.is_a()[3:]


def locked(doc, guid):
    """Whether the architect locked it: the padlock of the navigator, or one of the modules' own."""
    if controls.has(doc, guid, "locked"):
        return True
    e = doc.ifc.by_guid(guid)
    if e is None:
        return False
    params = doc.ifc._params(e)
    return any(params.get(k) for k in LOCKS)


class Relations:
    def __init__(self, doc):
        self.doc, self.ifc = doc, doc.ifc
        self.state = doc.state()
        self._ties = self._plans = self._dims = self._runs = self._tops = None
        self._memo, self._lined = {}, {}

    def current(self, doc):
        return doc is self.doc and doc.ifc is self.ifc and doc.state() == self.state

    # ---------------------------------------------------------------- the three sources
    def ties(self):
        """({named: [(who names it, in which parameter)]}, {who: [(named, parameter)]}), of the elements and the rooms."""
        if self._ties is not None:
            return self._ties
        from ..ifc.edit import PARAM_PSET
        named_by, names, known = {}, {}, {}

        def thing(g):
            if g not in known:
                e = self.ifc.by_guid(g)
                known[g] = e is not None and e.is_a("IfcProduct") and not (
                    e.is_a("IfcSpatialStructureElement") and not e.is_a("IfcSpace"))
            return known[g]

        for pset in self.ifc.file.by_type("IfcPropertySet"):
            if pset.Name != PARAM_PSET:
                continue
            found = []
            for p in pset.HasProperties or ():
                value = getattr(p, "NominalValue", None)
                value = value.wrappedValue if value is not None else None
                if isinstance(value, str) and len(value) >= 22:
                    found += [(g, p.Name) for g in dict.fromkeys(GUID.findall(value)) if thing(g)]
            if not found:
                continue
            for rel in getattr(pset, "DefinesOccurrence", None) or getattr(pset, "PropertyDefinitionOf", None) or ():
                for e in rel.RelatedObjects:
                    if e.is_a("IfcGroup") or thing(e.GlobalId):
                        for g, key in found:
                            if g != e.GlobalId:
                                named_by.setdefault(g, []).append((e.GlobalId, key))
                                names.setdefault(e.GlobalId, []).append((g, key))
        self._ties = named_by, names
        return self._ties

    def plan(self, storey):
        """A storey seen from above: ({element: its outline}, {room: its outline})."""
        if self._plans is None:
            self._plans = {}
        if storey not in self._plans:
            from shapely.geometry import MultiPoint, Polygon
            from shapely.ops import unary_union
            shapes, rooms = {}, {}
            for o in self.doc.objects.values():
                if not getattr(o, "is_bim", False) or o.storey != storey or not len(getattr(o.mesh, "verts", ())):
                    continue
                if self.ifc.kind_of(o.id) == "curved_wall":
                    bands = [Polygon(b).buffer(0) for b in self.ifc.curved_wall_band(o.id)]
                    shapes[o.id] = unary_union(bands)
                else:
                    shapes[o.id] = MultiPoint(np.asarray(o.mesh.verts, dtype=float)[:, :2]).convex_hull
            for room in self.ifc.spaces(storey):
                outline = Polygon(room["outline"], room["holes"]).buffer(0)
                if not outline.is_empty:
                    rooms[room["guid"]] = outline
            self._plans[storey] = shapes, rooms
        return self._plans[storey]

    def runs(self):
        """({wall: [profile]}, {profile: [wall]}): the skirtings and cornices drawn along the walls' faces — they name no wall, and
        are cut again at the doors of those they run along."""
        if self._runs is None:
            along, walls = {}, {}
            for e in self.ifc.profiles():
                g = e.GlobalId
                rings = self.ifc.profile_params(g)["rings"]
                for wall in self.ifc._profile_walls(self.ifc.storey_of(g), rings) if rings else ():
                    along.setdefault(wall, []).append(g)
                    walls.setdefault(g, []).append(wall)
            self._runs = along, walls
        return self._runs

    def tops(self):
        """({sink or hob: [worktop]}, {worktop: [sink or hob]}): what is set in a worktop, which is cut round it."""
        if self._tops is None:
            from shapely.geometry import Polygon
            into, holds = {}, {}
            for top, (outline, *_more) in self.ifc.worktops().items():
                plate = Polygon(outline).buffer(0) if outline and len(outline) > 2 else None
                for g, shape in self.plan(self.ifc.storey_of(top))[0].items() if plate is not None else ():
                    if self.doc.get(g).ifc_class in SET_IN and plate.contains(shape.centroid):
                        into.setdefault(g, []).append(top)
                        holds.setdefault(top, []).append(g)
            self._tops = into, holds
        return self._tops

    def dims(self):
        """{element: [the dimensions with an end on it]}."""
        if self._dims is None:
            self._dims = {}
            for d in self.doc.dimensions:
                refs = [r for r in (*d.refs, d.at_ref, d.vertex_ref) if r]
                for g in dict.fromkeys(r[0] for r in refs):
                    self._dims.setdefault(g, []).append(d)
        return self._dims

    # ---------------------------------------------------------------- links
    def link(self, guid, how, reshaped=False):
        """A link to an element or a room."""
        e = self.ifc.by_guid(guid)
        group = rl.group_of(e.is_a() if e is not None else "")
        if e is not None and e.is_a("IfcSpace"):
            place = co._storey_name(self.doc, self.ifc.space_storey(guid))
        else:
            place = co._storey_name(self.doc, self.ifc.storey_of(guid))
        return Link(group, how, guid, name_of(self.doc, guid), place, [guid], reshaped=reshaped)

    def _seen(self, guid):
        """Whether an element is one to be told: shown in the views, or a room."""
        e = self.ifc.by_guid(guid)
        return e is not None and (e.is_a("IfcSpace") or self.doc.get(guid) is not None)

    def down(self, guid):
        """[Link] the elements and rooms that hang on this one."""
        if guid not in self._memo:
            e = self.ifc.by_guid(guid)
            self._memo[guid] = [] if e is None else rl.strongest(k for k in self._down(guid, e) if k.guid != guid)
        return self._memo[guid]

    def _down(self, guid, e):
        for g, how, reshaped in (*self._tied(guid, e), *self._related(e), *self._around(guid, e)):
            if self._seen(g):
                yield self.link(g, how, reshaped)

    def _tied(self, guid, e):
        """Those that name it, and its own pieces."""
        named_by, names = self.ties()
        for g, key in named_by.get(guid, ()):
            other = self.ifc.by_guid(g)
            if other.is_a("IfcGroup") or (other.is_a(), key) in rl.OWNS:
                continue
            if other.is_a("IfcOpeningElement"):         # (a piece of the structure through a wall: the wall is cut round it)
                for rel in other.VoidsElements or ():
                    yield rel.RelatingBuildingElement.GlobalId, rl.FOLLOWS, True
                continue
            yield g, rl.how_tied(key, e.is_a(), rl.group_of(other.is_a())), False
        for g, key in names.get(guid, ()):
            if (e.is_a(), key) in rl.OWNS:
                yield g, rl.FOLLOWS, False

    def _related(self, e):
        """Those the IFC itself ties to it."""
        for rel in getattr(e, "HasOpenings", None) or ():
            for fill in rel.RelatedOpeningElement.HasFillings or ():
                yield fill.RelatedBuildingElement.GlobalId, rl.FOLLOWS, False
        for rel in getattr(e, "FillsVoids", None) or ():        # (a door's own wall is cut again when the door changes)
            for wall in rel.RelatingOpeningElement.VoidsElements or ():
                yield wall.RelatingBuildingElement.GlobalId, rl.FOLLOWS, True
        for rel in getattr(e, "HasCoverings", None) or ():
            for c in rel.RelatedCoverings:
                yield c.GlobalId, rl.OF_A_ROOM["finishes"] if e.is_a("IfcSpace") else rl.FOLLOWS, False
        for rel in getattr(e, "IsDecomposedBy", None) or ():
            for part in rel.RelatedObjects:
                yield part.GlobalId, rl.FOLLOWS, False
        if e.is_a("IfcWall") and self.ifc.kind_of(e.GlobalId) == "wall":
            for g in self.ifc.joined_walls([e.GlobalId]):
                yield g, rl.FOLLOWS, True
        # What is connected to it does not move with it — but (0.750) the pipes joined to a pipe do: a fitting goes along, a pipe grows or
        # shrinks (those farther away may shift a little too: what a move would really do is tried, model/impact.py)
        # — and (0.752) so do a fixture's own pipes
        run, fixture = self.ifc.is_run(e.GlobalId), self._takes_its_pipes(e.GlobalId)
        for rel in getattr(e, "IsNestedBy", None) or ():
            for port in rel.RelatedObjects:
                other = self.ifc.connected(port) if port.is_a("IfcPort") else None
                owner = self.ifc.owner_of(other) if other is not None else None
                if owner is not None:
                    goes = run and self.ifc.is_run(owner.GlobalId) or fixture and self._goes_after(port, owner)
                    yield owner.GlobalId, rl.FOLLOWS if goes else rl.REVIEW, goes and self.ifc.kind_of(owner.GlobalId) != "fitting" and not (
                        self.ifc.is_elbow(owner.GlobalId))

    def _takes_its_pipes(self, guid):
        from .fixture_follow import is_equipment
        return is_equipment(self.ifc, guid)

    def _goes_after(self, port, pipe):
        """Whether a pipe goes after the fixture at one of its ends (model/fixture_follow.py)."""
        from .mep_water import LOCK, SYSTEMS
        return pipe.is_a("IfcPipeSegment") and self.ifc.port_system(port) in SYSTEMS and not self.ifc._params(pipe).get(LOCK)

    def _around(self, guid, e):
        """Those the plan shows round it."""
        if e.is_a("IfcSpace"):
            shapes, rooms = self.plan(self.ifc.space_storey(guid))
            if guid in rooms:
                for g, shape in shapes.items():
                    if rl.group_of(self.doc.get(g).ifc_class) in IN_PLAN and rooms[guid].buffer(TOUCH).contains(shape.centroid):
                        yield g, rl.REVIEW, False
            return
        o = self.doc.get(guid)
        if o is None:
            return
        shapes, rooms = self.plan(o.storey)
        mine = shapes.get(guid)
        if mine is None or mine.is_empty:
            return
        if o.ifc_class in SET_IN:
            for g in self.tops()[0].get(guid, ()):
                yield g, rl.FOLLOWS, True
        if e.is_a("IfcWall") or e.is_a("IfcColumn"):
            for g in self._closed_by(mine, rooms):
                yield g, rl.FOLLOWS, False
        if e.is_a("IfcWall"):
            for g in self.runs()[0].get(guid, ()):
                yield g, rl.FOLLOWS, False
            near = mine.buffer(ON_WALL, join_style="mitre")
            for g, shape in shapes.items():
                if g != guid and rl.group_of(self.doc.get(g).ifc_class) == "services" and near.contains(shape.centroid):
                    yield g, rl.REVIEW, False
        if e.is_a("IfcDoor") or e.is_a("IfcWindow"):    # (what stands in front of it may be in its way)
            for g in self._opens_into(guid, mine, rooms):
                yield g, rl.REVIEW, False

    def _closed_by(self, shape, rooms):
        near = shape.buffer(TOUCH, join_style="mitre")
        return [g for g, outline in rooms.items() if near.intersection(outline).area > TOUCH * ALONG]

    def _opens_into(self, guid, shape, rooms):
        wall = self.ifc.host_wall(guid)
        band = self.plan(self.doc.get(guid).storey)[0].get(wall) if wall else None
        if band is None:
            return []
        near = shape.buffer(FILLING, join_style="mitre")
        return [g for g in self._closed_by(band, rooms) if near.intersection(rooms[g]).area > TOUCH * ALONG]

    # ---------------------------------------------------------------- what is not an element
    def papers(self, guid):
        """[Link] the dimensions, details, documents, schedules, sheets, notes and circuits an element is in."""
        doc, e = self.doc, self.ifc.by_guid(guid)
        if e is None:
            return []
        o = doc.get(guid)
        storey = o.storey if o is not None else self.ifc.space_storey(guid) if e.is_a("IfcSpace") else None
        out = self._dimensions(guid) + self._details(guid) + self._documents(e) + self._tables(e) + self._sets(guid, e)
        changes = [(guid, e.is_a(), (storey,) if storey else ())]
        out += [Link("sheets", rl.READS if s.sure else rl.BESIDE, "", " ".join(x for x in (s.number, s.name) if x), "", [],
                     ("sheet", s.uid)) for s in cw.sheets_showing(doc, changes)]
        out += [Link("notes", rl.REVIEW, "", n.title, "", list(n.selected)) for n in doc.notes
                if guid in n.selected and not n.closed]
        return out

    def _dimensions(self, guid):
        by_view = {}
        for d in self.dims().get(guid, ()):
            by_view.setdefault(tuple(d.view), []).append(d)
        out = []
        for view, dims in by_view.items():
            place = next((n for g, n, _z in self.doc.storeys() if g == view[1]), "") if view[0] == "plan" else \
                getattr(self.doc.detail(view[-1]), "name", "") if view[0] == "detail" else str(view[-1])
            held = sum(1 for d in dims if d.lock is not None)
            out.append(Link("dimensions", rl.FOLLOWS, "", t("coord.rel.dimensions", n=len(dims))
                            + (t("coord.rel.dimensions_locked", n=held) if held else ""), place, [], view))
        return out

    def _details(self, guid):
        from . import techdoc as td
        from . import visual_schedule as vs
        st, out = td.state(self.doc), []
        names = td.library().templates if st["details"] else {}
        for entry in st["details"].values():
            if guid in (entry.get("elements") or ()) and entry.get("state") not in co.OFF:
                template = names.get(entry.get("template"))
                out.append(Link("details", rl.REVIEW if entry.get("state") in co.APPROVED else rl.UPDATE, "",
                                " ".join(x for x in (entry["number"], template.name(lang()) if template else "") if x)))
        for key, entry in vs.state(self.doc)["maps"].items():
            if any(guid in (group.get("members") or ()) for group in (entry.get("groups") or {}).values()):
                out.append(Link("maps", rl.REVIEW if entry.get("issued") else rl.UPDATE, "", entry.get("title") or key))
        return out

    def _documents(self, e):
        """(the documents tell the whole building's quantities and materials: any piece of it may be in them)"""
        from . import techdoc as td
        from .techdoc_commands import _doc_name
        if not e.is_a().startswith(wt.OF_BUILDING + ("IfcCovering",)):
            return []
        return [Link("documents", rl.REVIEW, "", _doc_name(k)) for k, d in td.state(self.doc)["documents"].items()
                if d.get("current")]

    def _tables(self, e):
        keys = [key for key, (classes, _columns) in schedules.CATEGORIES.items() if classes and e.is_a() in classes]
        if e.is_a("IfcCovering"):
            keys.append("coverings")
        for classes, asked in rl.ASKED_TABLES:
            if any(e.is_a(cls) for cls in classes):
                keys += [key for key in asked if e.GlobalId in self._with_a_line(key)]
        keys += [key for classes, counted in rl.COUNTED_TABLES if e.is_a() in classes for key in counted]
        if e.is_a("IfcDistributionElement") and self._bought(e.GlobalId):
            keys += rl.BOUGHT
        return [Link("tables", rl.READS, "", t("sched.cat." + key)) for key in dict.fromkeys(keys)]

    def _with_a_line(self, key):
        """The elements a table worked out from the model has a line of: asked of the table itself, once."""
        if key not in self._lined:
            found = set()
            for row in schedules.rows(self.doc, key):
                found.update(g for g in (row.get("guid"), *(row.get("guids") or ())) if g)
            self._lined[key] = found
        return self._lined[key]

    def _bought(self, guid):
        """Whether the networks' measurements count it (model/mep_budget.py: what they leave out — asking them takes a second)."""
        from . import design_options, mep_budget, phase_tables
        if self.ifc.kind_of(guid) == "appliance" and self.ifc.appliance_params(guid)["kind"] not in OF_THE_NETWORKS:
            return False                                    # (the kitchen's: furniture)
        return guid not in design_options.not_main(self.doc) and not (
            phase_tables.has_phases(self.doc) and self.doc.status_of(guid) in mep_budget.OLD)

    def _sets(self, guid, e):
        """The groups, the circuits and the networks it is in — a board's, those it feeds too."""
        groups = [rel.RelatingGroup for rel in getattr(e, "HasAssignments", None) or () if rel.is_a("IfcRelAssignsToGroup")]
        fed = [self.ifc.by_guid(g) for g, _key in self.ties()[0].get(guid, ())]
        groups += [g for g in fed if g is not None and g.is_a("IfcDistributionCircuit")]
        out = {}
        for group in groups:
            members = [m.GlobalId for rel in group.IsGroupedBy or () for m in rel.RelatedObjects if self._seen(m.GlobalId)]
            if len(members) > (0 if group.is_a("IfcDistributionCircuit") else 1):
                key = "circuit" if group.is_a("IfcDistributionCircuit") else "system" if group.is_a("IfcSystem") else "group"
                out[group.GlobalId] = Link("sets", rl.REVIEW if key == "circuit" else rl.BESIDE, "", t(
                    "coord.rel." + key, name=self._set_name(guid, group), n=len(members)), "", members)
        return list(out.values())

    def _set_name(self, guid, group):
        key = self.doc.system_of(guid) if group.is_a("IfcSystem") and not group.is_a("IfcDistributionCircuit") else None
        if key is None:
            return group.Name or "?"
        from .mep_commands import _system
        return _system(key)

    # ---------------------------------------------------------------- what it hangs on
    def up(self, guid):
        """[Link] what this element hangs on: those of which it is one that hangs, its room, its type, its storey."""
        e = self.ifc.by_guid(guid)
        if e is None:
            return []
        out = [self.link(g, how, reshaped) for g, how, reshaped in self._above(guid, e) if g != guid and self._seen(g)]
        out = rl.strongest(k for k in out)
        for rel in getattr(e, "IsTypedBy", None) or ():
            type_ = rel.RelatingType
            same = [x.GlobalId for r in type_.Types or () for x in r.RelatedObjects if self._seen(x.GlobalId)]
            out.append(Link("type", rl.FOLLOWS, "", t("coord.rel.type", name=type_.Name or "?", n=len(same)), "", same))
        o = self.doc.get(guid)
        storey = o.storey if o is not None else self.ifc.space_storey(guid) if e.is_a("IfcSpace") else None
        out += [Link("storey", rl.FOLLOWS, "", n, "", [], ("plan", g)) for g, n, _z in self.doc.storeys() if g == storey]
        return out

    def _above(self, guid, e):
        named_by, names = self.ties()
        for g, key in names.get(guid, ()):
            other = self.ifc.by_guid(g)
            if (e.is_a(), key) not in rl.OWNS:
                yield g, rl.how_tied(key, other.is_a(), rl.group_of(e.is_a())), False
        for g, key in named_by.get(guid, ()):
            if (self.ifc.by_guid(g).is_a(), key) in rl.OWNS:
                yield g, rl.FOLLOWS, False
        for rel in getattr(e, "FillsVoids", None) or ():
            for wall in rel.RelatingOpeningElement.VoidsElements or ():
                yield wall.RelatingBuildingElement.GlobalId, rl.FOLLOWS, False
        for g in (*self.runs()[1].get(guid, ()), *(self.tops()[1].get(guid, ()) if e.is_a("IfcSystemFurnitureElement") else ())):
            yield g, rl.FOLLOWS, False
        for rel in getattr(e, "CoversElements", None) or ():
            yield rel.RelatingBuildingElement.GlobalId, rl.FOLLOWS, False
        for rel in getattr(e, "HasOpenings", None) or ():           # (cut by a piece of the structure)
            for g, key in names.get(rel.RelatedOpeningElement.GlobalId, ()):
                yield g, rl.FOLLOWS, False
        for rel in getattr(e, "Decomposes", None) or ():
            if rel.RelatingObject.is_a("IfcElement"):
                yield rel.RelatingObject.GlobalId, rl.FOLLOWS, False
        if e.is_a("IfcSpace"):
            shapes, rooms = self.plan(self.ifc.space_storey(guid))
            if guid in rooms:
                for g, shape in shapes.items():
                    cls = self.doc.get(g).ifc_class
                    if cls.startswith(("IfcWall", "IfcColumn")) and self._closed_by(shape, {guid: rooms[guid]}):
                        yield g, rl.FOLLOWS, False
            return
        o = self.doc.get(guid)
        if o is None or rl.group_of(o.ifc_class) not in IN_PLAN:
            return
        shapes, rooms = self.plan(o.storey)
        if guid not in shapes:
            return
        at = shapes[guid].centroid
        for g, outline in rooms.items():
            if outline.buffer(TOUCH).contains(at):
                yield g, rl.REVIEW, False
        if rl.group_of(o.ifc_class) == "services":
            for g, shape in shapes.items():
                if self.doc.get(g).ifc_class.startswith("IfcWall") and shape.buffer(ON_WALL, join_style="mitre").contains(at):
                    yield g, rl.REVIEW, False

    # ---------------------------------------------------------------- all of it
    def reach(self, guid):
        """{element: Step} everything that hangs on it, straight or through others."""
        return rl.walk(guid, self.down)


def of(doc):
    """The project's relations as it is now: read again only after a change."""
    found = getattr(doc, "_relations", None)
    if found is None or not found.current(doc):
        found = doc._relations = Relations(doc)
    return found


# ---------------------------------------------------------------- told

class Found:
    """What some elements have to do with the others."""

    def __init__(self, doc, guids):
        relations, own = of(doc), set(guids)
        self.guids = list(guids)
        self.names = [name_of(doc, g) for g in guids]
        self.direct = rl.strongest(k for g in guids for k in relations.down(g) if k.guid not in own)
        self.up = rl.strongest(k for g in guids for k in relations.up(g) if k.guid not in own)
        self.papers = rl.strongest(k for g in guids for k in relations.papers(g))
        near, steps = {k.guid for k in self.direct}, {}
        for g in guids:
            for other, step in relations.reach(g).items():
                if other not in own and other not in near and (other not in steps or step.depth < steps[other].depth):
                    steps[other] = step
        self.indirect = sorted(steps.values(), key=lambda s: (rl.GROUPS.index(s.link.group), s.depth))
        self.locked = {k.guid for k in (*self.direct, *self.up, *(s.link for s in self.indirect)) if k.guid and locked(doc, k.guid)}
        self.through = {s.link.guid: name_of(doc, s.by) for s in self.indirect}

    def to_dict(self):
        return {"elements": self.guids, "direct": [dict(k.to_dict(), locked=k.guid in self.locked) for k in self.direct],
                "indirect": [dict(s.link.to_dict(), depth=s.depth, through=s.by, locked=s.link.guid in self.locked) for s in self.indirect],
                "documents": [k.to_dict() for k in self.papers], "depends_on": [k.to_dict() for k in self.up]}


def grouped(links):
    """{(group, how): [Link]} in the order they are told."""
    out = {}
    for k in links:
        out.setdefault((k.group, k.how), []).append(k)
    return {key: out[key] for key in sorted(out, key=lambda x: (rl.GROUPS.index(x[0]), rl.HOWS.index(x[1])))}


def lines(found):
    out = []
    for title, links in (("direct", found.direct), ("indirect", [s.link for s in found.indirect]), ("papers", found.papers),
                         ("up", found.up)):
        if links:
            out.append(t("coord.rel.title." + title))
            out += ["  {} ({}): {}".format(t("coord.group." + group), t("coord.how." + how), co._short([k.text for k in these]))
                    for (group, how), these in grouped(links).items()]
    return out


def words(found):
    return t("coord.rel.words", names=co._short(found.names), direct=len(found.direct), indirect=len(found.indirect),
             up=len(found.up))
