"""(0.650) Copiar e colar entre projetos (docs/PLANO-PROJETOS-ABERTOS.md, step 6), as in professional BIM programs: elements copied in a
project (Ctrl+C) come into the one in front, in the same place — each with its shape, its properties, its materials,
its type, the openings in it and (a wall's) the doors and windows in them —, then the window lets them follow the
cursor (Ctrl+V) or leaves them there (Colar no mesmo lugar). Each goes on the storey of the same name here, else the
one at the same level, else the active one. A type named as one of this project's: this project's is kept and the
element made of it (as in professional BIM programs — the owner's choice, said: «N tipos com o mesmo nome: ficaram os deste projeto»).
The project copied from is only read. One undo step. IfcOpenShell's append_asset copies each element; its GlobalIds,
and those of its openings and relations, are new ones (pasted twice, two copies)."""

import copy
from dataclasses import dataclass, field

import numpy as np

import ifcopenshell.api.project
import ifcopenshell.api.spatial
import ifcopenshell.api.type
import ifcopenshell.api.feature
import ifcopenshell.guid
import ifcopenshell.util.element
from ifcopenshell import api

from ..i18n import lang, t
from . import project_types
from .document import IfcCommand, JoinedCommand


@dataclass
class Pasted:
    guids: list = field(default_factory=list)        # the elements made here (the ones copied, then their fillings)
    same_types: list = field(default_factory=list)   # names of the types this project had: its own kept
    refused: str = ""                                # why nothing came (units), or ""
    mapping: dict = field(default_factory=dict)      # (0.652) GlobalId there -> GlobalId here, of what was pasted
    notes: int = 0                                   # (0.652) dimensions and drawings pasted
    notes_skipped: int = 0                           # … left out: their view has none here (a section not here)
    annotations: list = field(default_factory=list)
    dimensions: list = field(default_factory=list)


def _fillings(ifc, guid):
    """The doors and windows in a wall's openings (GlobalIds)."""
    e = ifc.by_guid(guid)
    return [f.RelatedBuildingElement.GlobalId for rel in (getattr(e, "HasOpenings", None) or ())
            for f in (rel.RelatedOpeningElement.HasFillings or ())]


def _storey_here(ifc, source_ifc, guid, active):
    """The storey here for an element of the other project: the one of its storey's name, else the one at its level
    (within 5 cm), else the active one."""
    there = source_ifc.storey_of(guid)
    levels = {g: (name, z) for g, name, z in source_ifc.storeys()}
    mine = ifc.storeys()
    if there in levels:
        name, z = levels[there]
        found = next((g for g, n, _z in mine if n == name), None) or \
            next((g for g, _n, zz in mine if abs(zz - z) < 0.05), None)
        if found:
            return found
    return active or (mine[0][0] if mine else None)


def paste_from(doc, source, guids, label=None, anns=(), dims=()):
    """The elements `guids` of project `source` (a Document behind) made in the project in front (`doc`), in the same
    place — (0.652) with the dimensions `dims` and the drawings `anns` copied there (copies of them, in their views
    here). Returns a Pasted."""
    out = Pasted()
    src = source.ifc
    if abs(src.unit_scale - doc.ifc.unit_scale) > 1e-12:
        out.refused = t("paste.units")
        return out
    wanted = [g for g in guids if src.by_guid(g) is not None]
    for g in list(wanted):                                # (a wall's doors and windows come with it)
        wanted += [f for f in _fillings(src, g) if f not in wanted]
    if not wanted and not anns and not dims:
        return out
    language = lang()
    active = doc.active_storey

    def action(ifc):
        f = ifc.file
        before = {e.id() for e in f.by_type("IfcRoot")}
        reuse, made = {}, {}
        for g in wanted:
            made[g] = api.project.append_asset(f, library=src.file, element=src.by_guid(g), reuse_identities=reuse)
        new_roots = [e for e in f.by_type("IfcRoot") if e.id() not in before]
        # the doors and windows back in their openings (the copied walls'): found by their GlobalIds, the same as the
        # other project's until they get their own below
        by_guid = {e.GlobalId: e for e in new_roots}
        for g, e in made.items():
            for rel in getattr(src.by_guid(g), "FillsVoids", None) or ():
                opening = by_guid.get(rel.RelatingOpeningElement.GlobalId)
                if opening is not None and not (getattr(e, "FillsVoids", None) or ()):
                    api.feature.add_filling(f, opening=opening, element=e)
        new_roots = [e for e in f.by_type("IfcRoot") if e.id() not in before]
        # new GlobalIds for what was made (pasted twice: two copies, not one found by its GlobalId) — the types kept
        for e in new_roots:
            if not e.is_a("IfcTypeObject"):
                e.GlobalId = ifcopenshell.guid.new()
        # each on its storey here
        for g, e in made.items():
            if e.is_a("IfcElement") and not ifcopenshell.util.element.get_container(e):
                storey = _storey_here(ifc, src, g, active)
                if storey is not None:
                    api.spatial.assign_container(f, products=[e], relating_structure=ifc.by_guid(storey))
        # a type named as one of this project's (made before the paste): this project's kept, the element made of it
        new_ids = {e.id() for e in new_roots}
        for g, e in made.items():
            type_ = ifcopenshell.util.element.get_type(e)
            if type_ is None or type_.id() not in new_ids:
                continue
            mine = next((x for x in f.by_type(type_.is_a()) if x.Name == type_.Name and x.id() not in new_ids), None)
            if mine is None:
                continue
            if type_.Name not in out.same_types:
                out.same_types.append(type_.Name)
            _retype(ifc, e, mine, language)
            if not ifcopenshell.util.element.get_types(type_):
                ifc.remove_type(type_)
        out.guids = [made[g].GlobalId for g in wanted]
        out.mapping = {g: made[g].GlobalId for g in wanted}
        return out

    label = label or t("cmd.paste_from", f="")
    steps = [IfcCommand(label, action, copies=True)] if wanted else []
    if anns or dims:                              # (0.652) the dimensions and drawings copied with them, after them
        shift = np.asarray(src.origin, dtype=float) - np.asarray(doc.ifc.origin, dtype=float)
        steps.append(_ThenNotes(label, lambda: _notes_here(doc, source, anns, dims, out, shift, active, label)))
    if not steps:
        return out
    doc.execute(JoinedCommand(steps, label) if len(steps) > 1 else steps[0])
    return out


# ------------------------------------------------------------ (0.652) the dimensions and the drawings in the views

class _ThenNotes:
    """The dimensions and drawings pasted — made when it is first done (after the elements: the dimensions are tied to
    the elements made here, known only then), one undo step with them (a JoinedCommand)."""

    def __init__(self, label, make):
        self.label, self.make, self.inner = label, make, None

    def do(self, doc):
        if self.inner is None:
            self.inner = self.make()
        for cmd in self.inner:
            cmd.do(doc)

    def undo(self, doc):
        for cmd in reversed(self.inner or ()):
            cmd.undo(doc)


def _storey_for(ifc, source_ifc, storey, active):
    """The storey here for a storey of the other project: the one of its name, else the one at its level (within
    5 cm), else the active one."""
    levels = {g: (name, z) for g, name, z in source_ifc.storeys()}
    mine = ifc.storeys()
    if storey in levels:
        name, z = levels[storey]
        found = next((g for g, n, _z in mine if n == name), None) or \
            next((g for g, _n, zz in mine if abs(zz - z) < 0.05), None)
        if found:
            return found
    return active or (mine[0][0] if mine else None)


def view_here(doc, source, view, active):
    """The view here for a view of the other project (where its dimensions and drawings go): a storey's plan — its
    storey here (_storey_for) —, the same elevation, the section of the same name; None when there is none."""
    kind = view[0] if view else None
    if kind == "plan":
        storey = _storey_for(doc.ifc, source.ifc, view[1], active)
        return ("plan", storey) if storey else None
    if kind == "elevation":
        return tuple(view)
    if kind == "section" and any(s.name == view[1] for s in doc.sections):
        return tuple(view)
    return None


def _notes_here(doc, source, anns, dims, out, shift, active, label):
    """The commands that add the copies of the dimensions and drawings here: in their view here, moved by the two
    projects' drawing origins' difference, a dimension's ends tied to the elements pasted with it (an end tied to an
    element not pasted: free, where it was drawn — its padlock let go)."""
    from . import annotations as notes2d
    from . import dimensions as dims_model
    mapping = getattr(out, "mapping", {}) or {}
    made_anns, made_dims, skipped = [], [], 0
    for a in anns:
        view = view_here(doc, source, a.view, active)
        if view is None:
            skipped += 1
            continue
        b = copy.deepcopy(a)
        b.view = view
        b.points = [np.asarray(p, dtype=float) + shift for p in b.points]
        b.extra = {k: (mapping.get(v, v) if isinstance(v, str) else v) for k, v in (b.extra or {}).items()}
        made_anns.append(b)
    chains = {}
    styles = set(((doc.dim_style or {}).get("types") or {}))
    for d in dims:
        view = view_here(doc, source, d.view, active)
        if view is None:
            skipped += 1
            continue
        e = copy.deepcopy(d)
        e.view = view
        for name in ("a", "b", "at", "vertex"):
            if getattr(e, name) is not None:
                setattr(e, name, np.asarray(getattr(e, name), dtype=float) + shift)
        lost = False

        def tied(ref):
            nonlocal lost
            if ref is None:
                return None
            g = mapping.get(ref[0])
            if g is None:
                lost = True
                return None
            return (g,) + tuple(ref[1:])
        e.refs = [tied(r) for r in (e.refs or [None, None])]
        e.at_ref = tied(e.at_ref)
        e.vertex_ref = tied(e.vertex_ref)
        if lost:
            e.lock = None
        if e.tag and e.tag.startswith("wall:"):
            g = mapping.get(e.tag[5:])
            e.tag = "wall:" + g if g else None
        e.chain = chains.setdefault(d.chain, dims_model.new_chain()) if d.chain else None
        if e.style and e.style not in styles:
            e.style = None                        # (a dimension type this project has not: its own style)
        made_dims.append(e)
    out.notes = len(made_anns) + len(made_dims)
    out.notes_skipped = skipped
    out.annotations, out.dimensions = made_anns, made_dims
    steps = []
    if made_anns:
        steps.append(notes2d.AddAnnotations(made_anns, label))
    if made_dims:
        steps.append(dims_model.ReplaceDimensions([], made_dims, label))
    return steps


def _retype(ifc, element, type_, language):
    """An element pasted, made of this project's type of the same name: a wall's thickness, a door's size follow it
    (the program's kinds); another's only its type changes."""
    kind = ifc.kind_of(element.GlobalId)
    reader = project_types.read_opening if kind in ("door", "window") else project_types.read_type
    spec = reader(ifc, type_, kind) if kind in project_types.CLASSES else None
    if spec is not None and kind in ("door", "window"):
        ifc.set_filling_type(element.GlobalId, spec, language)
    elif spec is not None:
        ifc.set_element_type(element.GlobalId, spec, language)
    api.type.assign_type(ifc.file, related_objects=[element], relating_type=type_)
