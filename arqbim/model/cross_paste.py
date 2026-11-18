"""(0.650) Copiar e colar entre projetos (docs/PLANO-PROJETOS-ABERTOS.md, step 6), as Revit's: elements copied in a
project (Ctrl+C) come into the one in front, in the same place — each with its shape, its properties, its materials,
its type, the openings in it and (a wall's) the doors and windows in them —, then the window lets them follow the
cursor (Ctrl+V) or leaves them there (Colar no mesmo lugar). Each goes on the storey of the same name here, else the
one at the same level, else the active one. A type named as one of this project's: this project's is kept and the
element made of it (as Revit's — the owner's choice, said: «N tipos com o mesmo nome: ficaram os deste projeto»).
The project copied from is only read. One undo step. IfcOpenShell's append_asset copies each element; its GlobalIds,
and those of its openings and relations, are new ones (pasted twice, two copies)."""

from dataclasses import dataclass, field

import ifcopenshell.api.project
import ifcopenshell.api.spatial
import ifcopenshell.api.type
import ifcopenshell.api.feature
import ifcopenshell.guid
import ifcopenshell.util.element
from ifcopenshell import api

from ..i18n import lang, t
from . import project_types
from .document import IfcCommand


@dataclass
class Pasted:
    guids: list = field(default_factory=list)        # the elements made here (the ones copied, then their fillings)
    same_types: list = field(default_factory=list)   # names of the types this project had: its own kept
    refused: str = ""                                # why nothing came (units), or ""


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


def paste_from(doc, source, guids, label=None):
    """The elements `guids` of project `source` (a Document behind) made in the project in front (`doc`), in the same
    place. Returns a Pasted."""
    out = Pasted()
    src = source.ifc
    if abs(src.unit_scale - doc.ifc.unit_scale) > 1e-12:
        out.refused = t("paste.units")
        return out
    wanted = [g for g in guids if src.by_guid(g) is not None]
    for g in list(wanted):                                # (a wall's doors and windows come with it)
        wanted += [f for f in _fillings(src, g) if f not in wanted]
    if not wanted:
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
        return out

    doc.execute(IfcCommand(label or t("cmd.paste_from", f=""), action, copies=True))
    return out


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
