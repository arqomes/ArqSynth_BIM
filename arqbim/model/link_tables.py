"""(0.668) The linked blocks' tables seen from the set (docs/PLANO-VINCULO-DE-PROJETOS.md, step 3; the owner asked
for «portas, quantitativo de material etc» and «ambientes e áreas», and to choose what each block brings).

Two things, both read from the blocks as they were last read (project_links) — nothing of them is kept in the set:

- the set's **added-up tables**: a category's lines of the set's own elements and of every block that brings its
  tables (the rooms' tables: of every block that brings its rooms and areas), each line saying its block; seen line
  by line, added up by type (the rooms by name, the materials by material) or added up by block;
- the **tables each block already has** (its own schedules, as made in its file), shown as they are there.

`materials` is a table of its own: the quantities of material — every layer of the walls, slabs, roofs and
coverings (area and volume of each material), the one material of the columns, beams and footings (volume).

No Qt here. The category tables are model/schedules' (rows, text_of, write_table)."""

from . import project_links, schedules

MATERIALS = "materials"
# the categories the set adds up: those read from the elements and the rooms themselves (quick, no analysis)
ELEMENTS = ("doors", "windows", "walls", "slabs", "roofs", "columns", "coverings", "steel", "other")
ROOMS = schedules.ROOMS
CATEGORIES = ("doors", "windows", MATERIALS, "rooms", "finishes", "walls", "slabs", "roofs", "columns", "coverings",
              "steel", "other")
MODES = ("rows", "types", "blocks")
MATERIAL_COLUMNS = ("material", "count", "area", "volume")
# what «by type» adds up by, where it is not the element's type (the rooms: their name — group_key)
GROUP_KEYS = {MATERIALS: "material", "steel": "section", "coverings": "finish_type"}
# the elements whose material is a quantity to buy (not a door's leaf, a lamp, a room)
MATERIAL_CLASSES = ("IfcWall", "IfcWallStandardCase", "IfcSlab", "IfcRoof", "IfcCovering", "IfcColumn", "IfcBeam",
                    "IfcFooting", "IfcMember", "IfcPlate", "IfcStair", "IfcStairFlight", "IfcRamp", "IfcPile")


def brings_key(category):
    """What a link must bring for this table to count it: its rooms and areas, or its tables."""
    return "rooms" if category in ROOMS else "tables"


def sources(doc, category, set_name):
    """[(block's name, Document)] a category is added up from: the set itself first (set_name), then every link that
    brings it and is read, in the links' order. The same file linked twice counts twice — two buildings."""
    out = [(set_name, doc)]
    what = brings_key(category)
    for link in getattr(doc, "project_links", ()):
        if not link.wants(what):
            continue
        block = project_links.document(link.path)
        if block is not None:
            out.append((link.name, block))
    return out


def left_out(doc, category):
    """The names of the links this table does not count: those not read (their file gone) and those that do not
    bring it — said under the table, so a total is never taken for the whole when it is not."""
    what = brings_key(category)
    return [link.name for link in getattr(doc, "project_links", ())
            if not link.wants(what) or project_links.document(link.path) is None]


def material_rows(doc):
    """The quantities of material of a project: [{"material", "count" (elements with it), "area" (m², None for a
    material without layers), "volume" (m³), "kind": "material"}], by name. A layer's area is its element's volume
    over its layers' whole thickness (openings taken off, as the element's own volume); its volume, that area by the
    layer's thickness."""
    ifc = getattr(doc, "ifc", None)
    if ifc is None:
        return []
    objs = [o for o in doc.objects.values() if o.is_bim and o.ifc_class in MATERIAL_CLASSES]
    try:
        layers = ifc.material_layers([o.id for o in objs])
    except Exception:                                   # noqa: BLE001 (the IFC still being read)
        return []
    found = {}
    for o in objs:
        own = layers.get(o.id)
        if not own or not o.mesh.is_closed():
            continue
        volume = abs(o.mesh.volume())
        whole = sum(th for _name, th in own if th)
        seen = set()
        for name, thickness in own:
            name = name or "—"
            row = found.setdefault(name, {"material": name, "count": 0, "area": None, "volume": 0.0,
                                          "kind": "material", "guid": None, "type": name})
            if name not in seen:                        # (plaster on both faces: one element with it)
                seen.add(name)
                row["count"] += 1
            if thickness and whole > 1e-9:
                area = volume / whole
                row["area"] = (row["area"] or 0.0) + area
                row["volume"] += area * thickness
            else:
                row["volume"] += volume
    return sorted(found.values(), key=lambda r: schedules._natural(r["material"]))


def base_columns(category):
    return MATERIAL_COLUMNS if category == MATERIALS else tuple(schedules.CATEGORIES[category][1])


def rows(doc, category, set_name):
    """A category's lines of the set and of its blocks, each with its "block" (its name; the set's: set_name). A
    block whose lines cannot be read is left out, never stops the others."""
    out = []
    for name, source in sources(doc, category, set_name):
        try:
            got = material_rows(source) if category == MATERIALS else schedules.rows(source, category)
        except Exception:                               # noqa: BLE001
            continue
        out += [dict(r, block=name) for r in got]
    return out


def group_key(category):
    """What «by type» adds up by: the rooms by their name (every «Quarto» of every block), the materials by the
    material, the elements by their type."""
    if category in ROOMS:
        return "name"
    return GROUP_KEYS.get(category, "type")


def summed_columns(category):
    return tuple(c for c in base_columns(category) if c in schedules.SUMMED)


def _added(lines, key, category):
    """One line per value of `key`: "count" (the materials: their elements') and the summed columns."""
    columns = summed_columns(category)
    groups, order = {}, []
    for r in lines:
        value = r.get(key) or "—"
        g = groups.get(value)
        if g is None:
            g = groups[value] = {key: value, "count": 0, **{c: None for c in columns}}
            order.append(value)
        g["count"] += int(r.get("count") or 0) if category == MATERIALS else 1
        for c in columns:
            if isinstance(r.get(c), (int, float)):
                g[c] = (g[c] or 0.0) + r[c]
    if key == "block":
        return [groups[v] for v in order]               # (the set, then the blocks as linked)
    return sorted(groups.values(), key=lambda g: schedules._natural(str(g[key])))


def table(doc, category, mode, set_name):
    """(columns, lines) of an added-up table: mode "rows" — every line, its block first; "types" — added up by type
    (group_key); "blocks" — added up by block. lines: dicts by column."""
    lines = rows(doc, category, set_name)
    if mode == "types":
        key = group_key(category)
        return (key, "count") + tuple(c for c in summed_columns(category) if c != "count"), _added(lines, key, category)
    if mode == "blocks":
        if category == MATERIALS:                       # (a block's materials added together: only their volume
            return ("block", "volume"), _added(lines, "block", category)     # means something — not m² of plaster
        return ("block", "count") + tuple(c for c in summed_columns(category) if c != "count"), \
            _added(lines, "block", category)            # plus m² of block, nor walls counted once a layer)
    return ("block",) + base_columns(category), lines


def totals(columns, lines, category=None):
    """{column: sum} of a table's counts and summed columns (those with a number in some line). The materials: only
    their volume (areas and elements of different materials are not added)."""
    out = {}
    for c in columns:
        if category == MATERIALS and c != "volume":
            continue
        if c == "count" or c in schedules.SUMMED:
            values = [line[c] for line in lines if isinstance(line.get(c), (int, float))]
            if values:
                out[c] = sum(values)
    return out


def texts(columns, lines, decimal=","):
    """The table's cells as shown (schedules.text_of: "12,34 m²", "3")."""
    return [[schedules.text_of(c, line.get(c), decimal) for c in columns] for line in lines]


def values(columns, lines):
    """The table's cells as another program takes them: numbers as numbers (m, m², m³), the rest as text."""
    return [[line.get(c) if isinstance(line.get(c), (int, float)) else ("" if line.get(c) is None else str(line[c]))
             for c in columns] for line in lines]


def counts(doc, set_name):
    """{category: its lines in the set and the blocks} — for the list of tables (the empty ones said so)."""
    return {category: len(rows(doc, category, set_name)) for category in CATEGORIES}


# ---------------------------------------------------------------- the tables each block already has

def own_tables(doc):
    """[(link, block Document, ScheduleDef)] — the tables made in each block's file, of the links that bring their
    tables, in the links' order and by name."""
    out = []
    for link in getattr(doc, "project_links", ()):
        if not link.wants("tables"):
            continue
        block = project_links.document(link.path)
        if block is None:
            continue
        for defn in sorted(getattr(block, "schedule_defs", ()), key=lambda d: d.name.lower()):
            out.append((link, block, defn))
    return out


def own_table(block, defn, label_of, decimal=","):
    """A block's own table as it is in its file: (title, headings, rows of texts, totals text), or None."""
    return schedules.table_of(block, "def:" + defn.uid, label_of, decimal)


# ---------------------------------------------------------------- (0.671) on a sheet of the set

SHEET_REF = "links:"            # a sheet's view of kind "schedule" whose ref starts so: a table of the set with its blocks


def sheet_ref(what, mode=None):
    """The ref of a table of the set with its blocks put on one of its sheets (a view of kind "schedule"): an added-up
    table (a category; how it is seen) — or a block's own table, ("own", link uid, table uid)."""
    if isinstance(what, str):
        return "{}sum:{}:{}".format(SHEET_REF, what, mode or "types")
    return "{}own:{}:{}".format(SHEET_REF, what[1], what[2])


def parse_ref(ref):
    """("sum", category, mode) or ("own", link uid, table uid) of such a ref, or None."""
    if not str(ref).startswith(SHEET_REF):
        return None
    parts = tuple(str(ref)[len(SHEET_REF):].split(":"))
    if len(parts) == 3 and parts[0] == "sum" and parts[1] in CATEGORIES and parts[2] in MODES:
        return parts
    if len(parts) == 3 and parts[0] == "own" and parts[1] and parts[2]:
        return parts
    return None


def category_label(category):
    from ..i18n import t
    return t("ltables.cat.materials") if category == MATERIALS else t("sched.cat." + category)


def column_label(column, category=None):
    from ..i18n import t
    if column == "block":
        return t("ltables.col.block")
    if column == "count" and category == MATERIALS:          # (how many elements have the material)
        return t("ltables.col.elements")
    return t("sched.col." + column)


def set_name_of(doc):
    """What the set's own lines say in the «Bloco» column: the set's file's name, «Conjunto» while it has none."""
    import os
    from ..i18n import t
    return os.path.splitext(os.path.basename(doc.path))[0] if getattr(doc, "path", None) else t("ltables.set")


def title_of(doc, ref):
    """The name of such a table, as the sheet and the navigator say it, or None (not such a ref)."""
    from ..i18n import t
    found = parse_ref(ref)
    if found is None:
        return None
    if found[0] == "sum":
        return t("ltables.sheet_title", what=category_label(found[1]), mode=t("ltables.mode." + found[2]))
    hit = next(((link, defn) for link, _block, defn in own_tables(doc)
                if link.uid == found[1] and defn.uid == found[2]), None)
    return t("ltables.own", block=hit[0].name, name=hit[1].name) if hit is not None else t("ltables.gone")


def sheet_table(doc, ref, decimal=","):
    """A table of the set with its blocks as a sheet prints it (drawings.schedule_drawing): (title, headings, rows of
    texts, totals text), or None (not such a ref, or a block's table no longer there). Made from the blocks as they
    were last read, as the dialog shows it."""
    found = parse_ref(ref)
    if found is None:
        return None
    if found[0] == "sum":
        _kind, category, mode = found
        columns, lines = table(doc, category, mode, set_name_of(doc))
        sums = totals(columns, lines, category)
        total = "   ".join("{}: {}".format(column_label(c, category), schedules.text_of(c, v, decimal))
                           for c, v in sums.items())
        return title_of(doc, ref), [column_label(c, category) for c in columns], texts(columns, lines, decimal), total
    hit = next(((link, block, defn) for link, block, defn in own_tables(doc)
                if link.uid == found[1] and defn.uid == found[2]), None)
    made = own_table(hit[1], hit[2], column_label, decimal) if hit is not None else None
    if made is None:
        return None
    _title, headings, lines, sums = made
    return title_of(doc, ref), headings, lines, sums
