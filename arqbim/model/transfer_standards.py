"""(0.648) Transferir normas do projeto, as Revit's Manage ▸ Transfer Project Standards (docs/PLANO-PROJETOS-ABERTOS.md,
step 4): the project in front takes, from another project (one open, or a file on disk), the categories ticked — its
materials, fill patterns, the types of walls, floors, roofs, columns and beams, footings, the services' segments,
doors, windows, railings and the other elements' saved types. An item is matched by its name (as Revit's; a pattern
by its key, the name its materials give it); one this project already has is «repeated»: replaced (Substituir: made
as the other project's — the elements of it follow) or left as it is (Novo apenas). What an item needs comes with it
when this project has not got it: a type's materials, a material's patterns. All in one undo step. Only the project
in front is changed; the other one is only read.

Pure model (no Qt): `plan` says what each category brings and which are repeated, `transfer` does it."""

import contextlib
import uuid
from dataclasses import dataclass, field, replace as replaced

import ifcopenshell.util.element

from ..i18n import lang, t
from ..ifc import catalog
from . import element_types as element_types_model
from . import project_types
from .document import IfcCommand

PATTERNS, MATERIALS, RAILINGS, ELEMENT_TYPES = "patterns", "materials", "railings", "element_types"
TYPE_GROUPS = {"walls": ("wall",), "slabs": ("slab",), "roofs": ("roof",), "structure": ("column", "beam", "member"),
               "footings": ("footing", "pile"), "services": ("pipe", "duct", "conduit"), "doors": ("door",),
               "windows": ("window",)}
# the categories, in the order they are written (what an item needs comes before it)
CATEGORIES = (PATTERNS, MATERIALS, "walls", "slabs", "roofs", "structure", "footings", "services", "doors",
              "windows", RAILINGS, ELEMENT_TYPES)


@dataclass
class Item:
    category: str
    name: str                   # as shown, and as matched in this project
    value: object               # what is written: a TypeSpec, OpeningSpec, MaterialSpec, Pattern, RailingType, or
    #                             (kind, values, its IFC type's class) for an element type
    key: str = ""               # what others name it by (a material's, a pattern's key)
    needs: tuple = ()           # ((category, key)…) it cannot go without: a type's materials, a material's patterns
    kind: str = ""


@dataclass
class Plan:
    items: dict = field(default_factory=dict)       # category -> [Item] (the ticked ones, and what they need)
    repeated: dict = field(default_factory=dict)    # category -> [Item] whose name this project has already
    ticked: tuple = ()                              # the categories asked for (the others came as needed)

    def count(self, category):
        return len(self.items.get(category, ()))

    def repeated_names(self):
        """[(category, name)] of the repeated items of the ticked categories (those «Substituir» replaces)."""
        return [(c, it.name) for c in self.ticked for it in self.repeated.get(c, ())]


@dataclass
class Summary:
    added: dict = field(default_factory=dict)       # category -> how many made
    replaced: dict = field(default_factory=dict)    # category -> how many replaced
    kept: dict = field(default_factory=dict)        # category -> how many repeated, left as they were

    def total(self):
        return sum(self.added.values()) + sum(self.replaced.values())

    def text(self):
        """«Transferido(s): Materiais: 1; Tipos de paredes: 2. 1 substituído(s).» — what the footer says."""
        made = ["{}: {}".format(t("transfer.cat." + c), self.added.get(c, 0) + self.replaced.get(c, 0))
                for c in CATEGORIES if self.added.get(c, 0) + self.replaced.get(c, 0)]
        if not made:
            return t("transfer.none")
        text = t("transfer.done", what="; ".join(made))
        replaced = sum(self.replaced.values())
        if replaced:
            text += t("transfer.done_replaced", n=replaced)
        kept = sum(self.kept.values())
        if kept:
            text += t("transfer.done_kept", n=kept)
        return text


def _shown(spec, language):
    return spec.name_pt if language == "pt" else spec.name_en


# ------------------------------------------------------------ what a project has

def items(ifc, category, language=None):
    """The items of a category in a project's IFC (the other project's): [Item] — its own (not the catalogue's as it
    is: this project has those too)."""
    language = language or lang()
    if category == PATTERNS:
        return [Item(PATTERNS, p.key, p, p.key) for p in ifc.patterns()]
    if category == MATERIALS:
        return [Item(MATERIALS, _shown(m, language), m, m.key, tuple((PATTERNS, k) for k in _pattern_keys(m)))
                for m in project_types.materials(ifc)]
    if category in TYPE_GROUPS:
        kinds = TYPE_GROUPS[category]
        if kinds[0] in ("door", "window"):
            return [Item(category, _shown(s, language), s, s.key, (), s.kind)
                    for s in project_types.read_openings(ifc) if s.kind in kinds]
        out = []
        for s in project_types.read(ifc):
            if s.kind in kinds:
                keys = [k for k, _thick in s.layers] + ([s.material] if s.material else [])
                out.append(Item(category, _shown(s, language), s, s.key, tuple((MATERIALS, k) for k in keys), s.kind))
        return out
    if category == RAILINGS:
        return [Item(RAILINGS, _shown(rt, language), rt, rt.key) for rt in ifc.railing_types().values()]
    if category == ELEMENT_TYPES:
        out = []
        for kind in element_types_model.KINDS:
            for guid, name in ifc.element_types(kind):
                out.append(Item(ELEMENT_TYPES, name, (kind, ifc.element_type_values(guid), ifc.by_guid(guid).is_a()),
                                guid, (), kind))
        return out
    raise KeyError(category)


def _pattern_keys(material):
    """The fill patterns of the project's own a material is drawn with (their keys)."""
    from ..core import patterns as core_patterns
    from ..ifc import material_graphics
    keys = [getattr(material, f)[0] for f in material_graphics.FIELDS if getattr(material, f, None)]
    return [k for k in keys if k and k not in core_patterns._BUILTIN and k != core_patterns.SOLID]


def existing(ifc, category, language=None):
    """The names a project (this one, in front) has in a category — its own, and the catalogue's it draws with."""
    language = language or lang()
    if category == PATTERNS:
        from ..core import patterns as core_patterns
        return {p.key for p in ifc.patterns()} | set(core_patterns._BUILTIN)
    if category == MATERIALS:
        return {m.Name for m in ifc.file.by_type("IfcMaterial")} | \
            {_shown(m, language) for m in catalog.starter_materials()}
    if category in TYPE_GROUPS:
        names = set()
        for kind in TYPE_GROUPS[category]:
            names |= {t_.Name for t_ in ifc.file.by_type(project_types.CLASSES[kind]) if t_.Name}
            starters = catalog._STARTER_OPENINGS if kind in ("door", "window") else catalog._STARTER
            names |= {_shown(s, language) for s in starters.values() if s.kind == kind}
        return names
    if category == RAILINGS:
        from ..core import railing_types as core_rail
        return {_shown(rt, language) for rt in ifc.railing_types().values()} | \
            {_shown(rt, language) for rt in core_rail.PRESETS.values()}
    if category == ELEMENT_TYPES:
        return {name for kind in element_types_model.KINDS for _g, name in ifc.element_types(kind)}
    raise KeyError(category)


def plan(source_ifc, target_ifc, categories, language=None):
    """What a transfer of these categories from `source_ifc` into `target_ifc` brings: the items of each, those whose
    name the target has already (repeated) and, in the categories not ticked, only what the ticked ones need and the
    target has not got."""
    language = language or lang()
    ticked = tuple(c for c in CATEGORIES if c in categories)
    out = Plan(ticked=ticked)
    for c in ticked:
        out.items[c] = items(source_ifc, c, language)
    for _round in range(2):                         # (a type needs a material, which needs a pattern)
        wanted = {}
        for c, its in list(out.items.items()):
            for it in its:
                for need_c, need_key in it.needs:
                    if need_c not in ticked:
                        wanted.setdefault(need_c, set()).add(need_key)
        for need_c, keys in wanted.items():
            have = existing(target_ifc, need_c, language)
            out.items[need_c] = [it for it in items(source_ifc, need_c, language)
                                 if it.key in keys and it.name not in have]
    for c, its in out.items.items():
        have = existing(target_ifc, c, language)
        out.repeated[c] = [it for it in its if it.name in have]
    return out


# ------------------------------------------------------------ writing them

@contextlib.contextmanager
def _borrowed(source_ifc, target_ifc):
    """While the types are written: the other project's materials and patterns known by key to the catalogue (a
    type's layers name their materials by key; a material's patterns are drawn from theirs) — put back after (the
    project's lists are read again from its IFC when it changes)."""
    from ..core import patterns as core_patterns
    added = []
    for m in project_types.materials(source_ifc):
        if m.key not in catalog.MATERIALS:
            catalog.MATERIALS[m.key] = m
            added.append(m.key)
    own = list(target_ifc.patterns())
    core_patterns.set_project(own + [p for p in source_ifc.patterns() if p.key not in {q.key for q in own}])
    try:
        yield
    finally:
        for k in added:
            catalog.MATERIALS.pop(k, None)
        core_patterns.set_project(own)


def _type_named(ifc, kind, name):
    return next((t_ for t_ in ifc.file.by_type(project_types.CLASSES[kind]) if t_.Name == name), None)


def transfer(doc, source_ifc, categories, replace=False, label=None):
    """The categories ticked brought from `source_ifc` into the project in front (`doc`), in one undo step.
    `replace`: the repeated items of the ticked categories made as the other project's (Substituir), else left as
    they are (Novo apenas). What the types need comes only when this project has not got it. Returns a Summary."""
    from . import bim
    language = lang()
    p = plan(source_ifc, doc.ifc, categories, language)
    summary = Summary()
    repeated = {c: {id(it) for it in its} for c, its in p.repeated.items()}
    # the elements whose shape follows what is replaced (worked out before: the command keeps them to draw again)
    changed = []
    if replace:
        for c in p.ticked:
            for it in p.repeated.get(c, ()):
                if c in TYPE_GROUPS:
                    old = _type_named(doc.ifc, it.kind, it.name)
                    if old is None:
                        continue
                    gs = [e.GlobalId for e in ifcopenshell.util.element.get_types(old)]
                    changed += gs
                    if it.kind == "wall":
                        changed += doc.ifc.joined_walls(gs) + [f for g in gs for f in bim._fillings(doc, g)]
                    elif it.kind in ("door", "window"):
                        changed += [doc.ifc.filling_state(g)["wall"] for g in gs]
    changed = list(dict.fromkeys(g for g in changed if g))

    def count(where, c):
        where[c] = where.get(c, 0) + 1

    def action(ifc):
        made = []
        with _borrowed(source_ifc, ifc):
            for c in CATEGORIES:
                for it in p.items.get(c, ()):
                    is_repeated = id(it) in repeated.get(c, set())
                    if is_repeated and not (replace and c in p.ticked):
                        count(summary.kept, c)
                        continue
                    made += _write(ifc, c, it, is_repeated, language)
                    count(summary.replaced if is_repeated else summary.added, c)
        cmd.changed += [g for g in made if g not in cmd.changed]
        return summary

    cmd = IfcCommand(label or t("cmd.transfer_standards"), action, changed=changed)
    if not any(p.items.values()):
        return summary
    doc.execute(cmd)
    return summary


def _write(ifc, category, it, is_repeated, language):
    """One item written into the project in front; the elements it changed (GlobalIds)."""
    if category == PATTERNS:
        ifc.save_pattern(it.value, old=it.key if is_repeated else None)
        return []
    if category == MATERIALS:
        old = it.name if is_repeated and any(m.Name == it.name for m in ifc.file.by_type("IfcMaterial")) else None
        ifc.save_material(it.value, language, old=old)
        return []
    if category in TYPE_GROUPS:
        old = _type_named(ifc, it.kind, it.name) if is_repeated else None
        save = ifc.save_opening_type if it.kind in ("door", "window") else ifc.save_type
        _guid, changed = save(it.value, language, old.GlobalId if old is not None else None)
        return list(changed)
    if category == RAILINGS:
        old_key = None
        if is_repeated:
            from ..core import railing_types as core_rail
            mine = {_shown(rt, language): k for k, rt in ifc.railing_types().items()}
            presets = {_shown(rt, language): k for k, rt in core_rail.PRESETS.items()}
            old_key = mine.get(it.name) or presets.get(it.name)
        rt = it.value
        if old_key is None and ifc._railing_ifc_type(rt.key) is not None:
            rt = replaced(rt, key="{}_{}".format(rt.key, uuid.uuid4().hex[:6]))   # (its key another's here: its own)
        return list(ifc.set_railing_type(rt, old_key, language) or [])
    if category == ELEMENT_TYPES:
        kind, values, type_class = it.value
        if is_repeated:
            guid = next(g for g, n in ifc.element_types(kind) if n == it.name)
            ifc.set_element_type_values(guid, values)
            out = []
            for g in ifc.elements_of_type(guid):
                if ifc.kind_of(g) == kind:
                    element_types_model.KINDS[kind].apply(ifc, g, values, language)
                    out.append(g)
            return out
        from ..ifc.element_types import TYPE_CLASS
        element_class = next((e for e, tc in TYPE_CLASS.items() if tc == type_class), "IfcBuildingElementProxy")
        ifc.add_element_type(kind, it.name, values, element_class)
        return []
    raise KeyError(category)
