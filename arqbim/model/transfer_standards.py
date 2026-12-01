"""(0.648) Transferir normas do projeto, as professional BIM programs' Manage ▸ Transfer Project Standards (docs/PLANO-PROJETOS-ABERTOS.md,
step 4): the project in front takes, from another project (one open, or a file on disk), the categories ticked — its
materials, fill patterns, the types of walls, floors, roofs, columns and beams, footings, the services' segments,
doors, windows, railings and the other elements' saved types. An item is matched by its name (as in professional BIM programs; a pattern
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
# (0.649) kept beside the IFC (the .arqsynthbim): the views' styles and templates, the paper's pens and hatches, the
# dimensions' style, the schedules, the project's information on the sheets, the grid's settings
VIEW_STYLES, TEMPLATES, GRAPHIC, DIMS = "view_styles", "view_templates", "graphic_style", "dim_style"
SCHEDULES, TITLE, GRID = "schedules", "title_block", "grid_settings"
DOC_CATEGORIES = (VIEW_STYLES, TEMPLATES, GRAPHIC, DIMS, SCHEDULES, TITLE, GRID)
# (0.649) settings kept in the IFC: the verification's (country, use, works, zones), the structural ones, the
# keynotes' table, the programme of needs
VERIFY, STRUCTURAL, KEYNOTES, PROGRAM = "verify_settings", "structural_settings", "keynotes", "room_program"
IFC_SETTINGS = (VERIFY, STRUCTURAL, KEYNOTES, PROGRAM)
SINGLE = (GRAPHIC, DIMS, TITLE, GRID, VERIFY, STRUCTURAL, KEYNOTES, PROGRAM)    # one setting: replaced or not
# the categories, in the order they are written (what an item needs comes before it)
CATEGORIES = (PATTERNS, MATERIALS, "walls", "slabs", "roofs", "structure", "footings", "services", "doors",
              "windows", RAILINGS, ELEMENT_TYPES) + DOC_CATEGORIES + IFC_SETTINGS
DOC_DATA = ("view_styles", "templates", "view_templates", "graphic_style", "dim_style", "schedule_defs",
            "title_block", "grid_settings")


class Source:
    """(0.649) A project read for its standards from a file (not opened as a project): its IFC and what is kept beside
    it (read from its .arqsynthbim; a model with no file: the program's defaults)."""

    def __init__(self, ifc):
        from . import document as document_model
        from . import dimensions as dims_model
        from . import graphic_styles as styles_model
        self.ifc = ifc
        self.view_styles, self.templates, self.view_templates, self.schedule_defs = [], [], {}, []
        self.graphic_style, self.dim_style = styles_model.defaults(), dict(dims_model.STYLE_DEFAULTS)
        self.title_block, self.grid_settings = {}, dict(document_model.GRID_DEFAULTS)
        path = getattr(ifc, "path", None)
        if path:
            side = document_model.sidecar_path(path)
            self.templates, self.view_templates = document_model._read_templates(side)
            self.view_styles = document_model._read_view_styles(side)
            self.graphic_style = document_model._read_graphic_style(side)
            self.dim_style = document_model._read_dim_style(side)
            self.schedule_defs = document_model._read_schedule_defs(side)
            self.title_block = document_model._read_title_block(side)
            self.grid_settings = document_model._read_grid_settings(side)


def _ifc(project):
    """The IFC model of a Document, a Source — or the model itself."""
    return project if hasattr(project, "file") and hasattr(project, "by_guid") else project.ifc


def _data(project):
    """What is kept beside the IFC: the Document's or the Source's — a bare model's read from its file."""
    if hasattr(project, "file") and hasattr(project, "by_guid"):
        kept = getattr(project, "_standards_source", None)
        if kept is None:
            kept = Source(project)
            try:
                project._standards_source = kept
            except AttributeError:
                pass
        return kept
    return project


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

def items(project, category, language=None):
    """The items of a category in a project (the other project): [Item] — its own (not the catalogue's as it is: this
    project has those too). `project`: a Document, a Source or an IfcModel."""
    language = language or lang()
    ifc = _ifc(project)
    if category in DOC_CATEGORIES or category in IFC_SETTINGS:
        return _setting_items(project, category, language)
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


def existing(project, category, language=None):
    """The names a project (this one, in front) has in a category — its own, and the catalogue's it draws with."""
    language = language or lang()
    ifc = _ifc(project)
    if category in DOC_CATEGORIES or category in IFC_SETTINGS:
        return _setting_names(project, category, language)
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


def plan(source, target, categories, language=None):
    """What a transfer of these categories from `source` into `target` (each a Document, a Source or an IfcModel) brings: the items of each, those whose
    name the target has already (repeated) and, in the categories not ticked, only what the ticked ones need and the
    target has not got."""
    language = language or lang()
    ticked = tuple(c for c in CATEGORIES if c in categories)
    out = Plan(ticked=ticked)
    for c in ticked:
        out.items[c] = items(source, c, language)
    for _round in range(2):                         # (a type needs a material, which needs a pattern)
        wanted = {}
        for c, its in list(out.items.items()):
            for it in its:
                for need_c, need_key in it.needs:
                    if need_c not in ticked:
                        wanted.setdefault(need_c, set()).add(need_key)
        for need_c, keys in wanted.items():
            have = existing(target, need_c, language)
            out.items[need_c] = [it for it in items(source, need_c, language)
                                 if it.key in keys and it.name not in have]
    for c, its in out.items.items():
        have = existing(target, c, language)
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


def transfer(doc, source, categories, replace=False, label=None):
    """The categories ticked brought from `source` (a Document, a Source or an IfcModel) into the project in front
    (`doc`), in one undo step. `replace`: the repeated items of the ticked categories made as the other project's
    (Substituir), else left as they are (Novo apenas). What the types need comes only when this project has not got
    it. Returns a Summary."""
    from . import bim
    from .document import JoinedCommand
    language = lang()
    source_ifc = _ifc(source)
    p = plan(source, doc, categories, language)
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

    def chosen(c):
        """The items of category c to write: (item, repeated?) — a repeated one only when replacing it."""
        out = []
        for it in p.items.get(c, ()):
            is_repeated = id(it) in repeated.get(c, set())
            if is_repeated and not (replace and c in p.ticked):
                count(summary.kept, c)
                continue
            out.append((it, is_repeated))
            count(summary.replaced if is_repeated else summary.added, c)
        return out

    ifc_writes = [(c, chosen(c)) for c in CATEGORIES if c not in DOC_CATEGORIES]
    doc_writes = [(c, chosen(c)) for c in DOC_CATEGORIES]
    ifc_writes = [(c, w) for c, w in ifc_writes if w]
    doc_writes = [(c, w) for c, w in doc_writes if w]

    def action(ifc):
        made = []
        with _borrowed(source_ifc, ifc):
            for c, writes in ifc_writes:
                for it, is_repeated in writes:
                    made += _write(ifc, c, it, is_repeated, language)
        cmd.changed += [g for g in made if g not in cmd.changed]
        return summary

    label = label or t("cmd.transfer_standards")
    cmd = IfcCommand(label, action, changed=changed)
    steps = ([cmd] if ifc_writes else []) + ([_DocStandards(label, doc_writes)] if doc_writes else [])
    if not steps:
        return summary
    doc.execute(JoinedCommand(steps, label) if len(steps) > 1 else steps[0])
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
        from ..ifc.element_types import TYPE_CLASS  # noqa: F811 (kept here: only this branch needs it)
        element_class = next((e for e, tc in TYPE_CLASS.items() if tc == type_class), "IfcBuildingElementProxy")
        ifc.add_element_type(kind, it.name, values, element_class)
        return []
    if category == VERIFY:
        ifc.set_verify_settings(dict(it.value))
        return []
    if category == STRUCTURAL:
        ifc.set_structural_settings(it.value)
        return []
    if category == KEYNOTES:
        before = {code for code in ifc.keynote_table()}
        ifc.set_keynote_table(dict(it.value))
        return [g for g in _keynoted(ifc, set(it.value) | before)]
    if category == PROGRAM:
        building, needs, rules = it.value
        ifc.set_room_program(needs, building or "", rules)
        return []
    raise KeyError(category)


def _keynoted(ifc, codes):
    """The elements given one of these keynote codes (their text follows the table's)."""
    keyed = getattr(ifc, "keynoted_elements", None)
    return list(keyed(codes)) if keyed is not None else []


# ------------------------------------------------------------ (0.649) the settings and what is kept beside the IFC

def _single_value(project, category):
    """A one-setting category's value in a project, and whether it is the project's own (not the program's
    defaults: one at the defaults is not «there» — copied even with «Novo apenas»)."""
    from ..core import actions
    from . import dimensions as dims_model
    from . import graphic_styles as styles_model
    from . import sheets as sheets_model
    from .document import GRID_DEFAULTS
    ifc, data = _ifc(project), _data(project)
    if category == GRAPHIC:
        value = styles_model.clean(getattr(data, "graphic_style", None))
        return value, value != styles_model.DEFAULTS
    if category == DIMS:
        value = dims_model.clean_style(getattr(data, "dim_style", None))
        return value, value != dims_model.clean_style(dims_model.STYLE_DEFAULTS)
    if category == GRID:
        value = dict(getattr(data, "grid_settings", None) or GRID_DEFAULTS)
        return value, value != dict(GRID_DEFAULTS)
    if category == TITLE:
        block = getattr(data, "title_block", None) or {}
        value = {k: v for k, v in block.items() if k != sheets_model.COMPANY_KEY}
        return value, any(v for v in value.values())
    if category == VERIFY:
        value = ifc.verify_settings() if hasattr(ifc, "verify_settings") else {}
        return value, bool(value)
    if category == STRUCTURAL:
        value = ifc.structural_settings() if hasattr(ifc, "structural_settings") else actions.Settings()
        return value, value != actions.Settings()
    if category == KEYNOTES:
        value = ifc.keynote_table() if hasattr(ifc, "keynote_table") else {}
        return value, bool(value)
    if category == PROGRAM:
        value = ifc._program() if hasattr(ifc, "_program") else (None, [], [])
        return value, bool(value[0] or value[1] or value[2])
    raise KeyError(category)


def _setting_items(project, category, language):
    """The items of a category kept beside the IFC (styles, templates, schedules: one each) or of a setting (one, its
    category's name — only when the project has its own)."""
    data = _data(project)
    from .view_styles import BUILTIN
    if category == VIEW_STYLES:
        return [Item(VIEW_STYLES, s.name, s, s.uid) for s in getattr(data, "view_styles", ())]
    if category == TEMPLATES:
        return [Item(TEMPLATES, tpl.name, tpl, tpl.uid,
                     ((VIEW_STYLES, tpl.style),) if tpl.style and tpl.style not in BUILTIN else ())
                for tpl in getattr(data, "templates", ())]
    if category == SCHEDULES:
        return [Item(SCHEDULES, d.name, d, d.uid) for d in getattr(data, "schedule_defs", ())]
    value, own = _single_value(project, category)
    return [Item(category, t("transfer.cat." + category), value, category)] if own else []


def _setting_names(project, category, language):
    data = _data(project)
    if category == VIEW_STYLES:
        return {s.name for s in getattr(data, "view_styles", ())}
    if category == TEMPLATES:
        return {tpl.name for tpl in getattr(data, "templates", ())}
    if category == SCHEDULES:
        return {d.name for d in getattr(data, "schedule_defs", ())}
    _value, own = _single_value(project, category)
    return {t("transfer.cat." + category)} if own else set()


class _DocStandards:
    """(0.649) What is kept beside the IFC — the views' styles and templates, the paper's style, the dimensions'
    style, the schedules, the title block's project fields, the grid's settings — written into the project in front,
    as one undo step (its state before and after, put back)."""

    def __init__(self, label, writes):
        self.label, self.writes = label, writes
        self._before = self._after = None
        self.result = None

    @staticmethod
    def _state(doc):
        import copy
        return {k: copy.deepcopy(getattr(doc, k)) for k in DOC_DATA}

    @staticmethod
    def _put(doc, state):
        import copy
        for k, v in state.items():
            setattr(doc, k, copy.deepcopy(v))

    def do(self, doc):
        if self._after is None:
            self._before = self._state(doc)
            self._apply(doc)
            self._after = self._state(doc)
        else:
            self._put(doc, self._after)
        self._tell(doc)

    def undo(self, doc):
        self._put(doc, self._before)
        self._tell(doc)

    @staticmethod
    def _tell(doc):
        from .document import GRID_CHANGED
        doc.schedules_changed()                   # (the views, the templates, the schedules: the panels look again)
        doc.dimensions_changed()                  # (the views and sheets drawn again: pens, hatches, dimensions)
        doc._changed.add(GRID_CHANGED)
        doc.modified = True

    def _apply(self, doc):
        import copy
        from . import schedules as schedules_model
        from . import sheets as sheets_model
        styles_map = {}                           # the other project's view style uid -> its uid here
        for c, writes in self.writes:
            for it, is_repeated in writes:
                if c == VIEW_STYLES:
                    mine = next((s for s in doc.view_styles if s.name == it.name), None)
                    uid = mine.uid if mine is not None else (
                        it.value.uid if all(s.uid != it.value.uid for s in doc.view_styles) else uuid.uuid4().hex)
                    style = replaced(it.value, uid=uid)
                    doc.view_styles = [style if s is mine else s for s in doc.view_styles] if mine is not None \
                        else list(doc.view_styles) + [style]
                    styles_map[it.value.uid] = uid
                elif c == TEMPLATES:
                    tpl = copy.deepcopy(it.value)
                    if tpl.style:                 # (its style: the one of that name here, else the one just brought)
                        if tpl.style in styles_map:
                            tpl.style = styles_map[tpl.style]
                        elif all(s.uid != tpl.style for s in doc.view_styles):
                            from .view_styles import BUILTIN
                            tpl.style = tpl.style if tpl.style in BUILTIN else None
                    mine = next((x for x in doc.templates if x.name == it.name), None)
                    if mine is not None:
                        tpl.uid = mine.uid        # (the views given it keep it)
                        doc.templates = [tpl if x is mine else x for x in doc.templates]
                    else:
                        if any(x.uid == tpl.uid for x in doc.templates):
                            tpl.uid = uuid.uuid4().hex
                        doc.templates = list(doc.templates) + [tpl]
                elif c == SCHEDULES:
                    d = schedules_model.def_from_dict(schedules_model.def_to_dict(it.value))
                    mine = next((x for x in doc.schedule_defs if x.name == it.name), None)
                    if mine is not None:
                        d.uid = mine.uid
                        doc.schedule_defs = [d if x is mine else x for x in doc.schedule_defs]
                    else:
                        if any(x.uid == d.uid for x in doc.schedule_defs):
                            d.uid = uuid.uuid4().hex
                        doc.schedule_defs = list(doc.schedule_defs) + [d]
                elif c == GRAPHIC:
                    doc.graphic_style = copy.deepcopy(it.value)
                elif c == DIMS:
                    doc.dim_style = dict(it.value)
                elif c == GRID:
                    doc.grid_settings = dict(it.value)
                elif c == TITLE:
                    block = dict(it.value)
                    if sheets_model.COMPANY_KEY in doc.title_block:     # (the company's own block stays)
                        block[sheets_model.COMPANY_KEY] = copy.deepcopy(doc.title_block[sheets_model.COMPANY_KEY])
                    doc.title_block = block
