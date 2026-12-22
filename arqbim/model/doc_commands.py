"""(0.674) The documentation's commands in the registry (docs/ARQSYNTH_AUTOMATION_ROADMAP.md §3): what the window
already did with the mouse — the outside and inside dimensions, the doors' and windows' marks, the sheets by storey,
the Verifier — asked for by name, with parameters, by an automation or an AI (model/commands.run). Each calls the
function that was there: no algorithm is written twice.

None of them asks anything of the person, opens a window or writes a file. A command run again does not pile its
work on top of what it made before: a sheet with the same name is not made twice; (0.676) the dimensions it placed
that it would make the same are left as they are, the others made again with what was done to them by hand
(model/dims_again.py)."""

from ..i18n import t
from . import auto_dims, bim, dim_refs, dims_again
from . import dimensions as dims_model
from .commands import CommandError, command

_GUIDS = {"type": "array", "items": {"type": "string", "maxLength": 40}, "maxItems": 500}
_PREFERENCE = {"type": "string", "enum": list(dim_refs.PREFERENCES), "default": "faces"}
_OPENINGS = {"type": "string", "enum": list(auto_dims.OPENINGS), "default": "jambs"}
_STYLE = {"type": "string", "maxLength": 80}
FINDINGS_MOST = 20              # failures said in words in doc.check.run's result (all are counted)


def _storeys(doc, wanted):
    """[(GlobalId, name, level)] of the storeys asked for (None or []: all), lowest first. CommandError for one that
    is not a storey of the project."""
    levels = sorted(doc.storeys(), key=lambda s: s[2])
    if not wanted:
        return levels
    known = {g: (g, n, z) for g, n, z in levels}
    missing = [g for g in wanted if g not in known]
    if missing:
        raise CommandError("not_found", "storey not found: {}".format(", ".join(missing)))
    chosen = set(wanted)
    return [s for s in levels if s[0] in chosen]


def _scale(doc, view):
    try:
        return doc.view_settings(view).scale or 100
    except Exception:                                   # noqa: BLE001  (a view with no settings yet)
        return 100


def _style(doc, name):
    """The dimension type asked for, or None (the project's) — CommandError for one the project does not have."""
    if not name:
        return None
    if name not in dims_model.type_names(getattr(doc, "dim_style", None)):
        raise CommandError("not_found", "dimension type not found: {}".format(name))
    return name


def _chains(dims):
    """The strings of some dimensions, each once (a string is what the person sees and picks as one)."""
    seen = []
    for d in dims:
        key = d.chain or "{}@{}".format(d.tag, id(d))
        if key not in seen:
            seen.append(key)
    return seen


class _Kept:
    """(0.676) The automatic dimensions of several plans placed again, what was done to them by hand kept
    (model/dims_again.py), and what a command says of it: the strings made and taken away, how many dimensions of
    its kind there are now (`dimensions`), how many strings were left as they were (`unchanged`), how many have
    something done by hand that was kept (`by_hand`) and how many things done by hand could not be
    (`lost_by_hand`)."""

    def __init__(self):
        self.made, self.gone, self.there = [], [], []
        self.told = {"same": 0, "by_hand": 0, "lost": 0}

    def place(self, doc, old, fresh, label, names=None, asked=None):
        remove, add, told = dims_again.place(doc, old, fresh, label, names, asked)
        out = {id(d) for d in remove}
        self.made += add
        self.gone += remove
        self.there += [d for d in old if id(d) not in out] + add
        for k, n in told.items():
            self.told[k] += n

    def result(self):
        return {"created": _chains(self.made), "removed": _chains(self.gone), "dimensions": len(self.there),
                "unchanged": self.told["same"], "by_hand": self.told["by_hand"], "lost_by_hand": self.told["lost"]}


# ---------------------------------------------------------------- dimensions

@command("doc.dimensions.exterior", ("Cotas exteriores", "Outside dimensions"), "dimension",
         params={"storeys": _GUIDS, "preference": _PREFERENCE, "openings": _OPENINGS, "style": _STYLE,
                 "rows": {"type": "array", "items": {"type": "string", "enum": list(auto_dims.ROWS)},
                          "default": list(auto_dims.ROWS)}})
def _dims_exterior(doc, p, context):
    """The rows of dimensions round the building on the plan of each storey (none given: all), in place of the
    outside dimensions placed there before."""
    style = _style(doc, p.get("style"))
    kept, done, empty = _Kept(), [], []
    for guid, name, _z in _storeys(doc, p.get("storeys")):
        view = ("plan", guid)
        dims = auto_dims.exterior(doc, guid, p["preference"], tuple(p["rows"]), p["openings"], _scale(doc, view),
                                  style=style)
        old = auto_dims.placed_exterior(doc, view)
        if not dims and not old:
            empty.append(name)
            continue
        kept.place(doc, old, dims, t("cmd.dim_exterior"), asked=(guid, "exterior", {
            "preference": p["preference"], "openings": p["openings"], "rows": list(p["rows"]), "style": style}))
        done.append(name)
    return dict(kept.result(), storeys=done, without_walls=empty)


@command("doc.dimensions.interior", ("Cotas interiores", "Inside dimensions"), "dimension",
         params={"storeys": _GUIDS, "preference": _PREFERENCE, "openings": _OPENINGS, "style": _STYLE,
                 "mode": {"type": "string", "enum": ["size", "walls"], "default": "size"},
                 "directions": {"type": "string", "enum": list(auto_dims.DIRECTIONS), "default": "both"}})
def _dims_interior(doc, p, context):
    """Every room of each storey (none given: all) dimensioned inside — its width and depth (size) or along its
    walls with their openings (walls) —, in place of the rooms' dimensions placed there before."""
    style = _style(doc, p.get("style"))
    kept, done, empty = _Kept(), [], []
    for guid, name, _z in _storeys(doc, p.get("storeys")):
        view = ("plan", guid)
        dims = auto_dims.interior(doc, guid, None, p["preference"], p["mode"], p["directions"], p["openings"],
                                  _scale(doc, view), style, every=True)
        old = auto_dims.placed_interior(doc, view, p["mode"])
        if not dims and not old:
            empty.append(name)
            continue
        kept.place(doc, old, dims, t("cmd.dim_interior"), auto_dims.names_now(doc, guid, old),
                   (guid, "interior:" + p["mode"], {"preference": p["preference"], "openings": p["openings"],
                                                    "directions": p["directions"], "style": style}))
        done.append(name)
    return dict(kept.result(), rooms=len({d.tag for d in kept.there}), storeys=done, without_rooms=empty)


@command("doc.dimensions.clear", ("Tirar as cotas automáticas", "Remove the automatic dimensions"), "dimension",
         params={"storeys": _GUIDS,
                 "which": {"type": "string", "enum": ["all", "exterior", "interior"], "default": "all"}})
def _dims_clear(doc, p, context):
    """The dimensions the automatic commands placed taken off the plans (those drawn by hand stay)."""
    prefixes = {"exterior": auto_dims.EXTERIOR_TAGS, "interior": ("int:", "room:"),
                "all": auto_dims.EXTERIOR_TAGS + ("int:", "room:")}[p["which"]]
    gone = []
    for guid, _name, _z in _storeys(doc, p.get("storeys")):
        twins = doc.twin_views(("plan", guid))
        gone += [d for d in doc.dimensions if d.view in twins and (d.tag or "").startswith(prefixes)
                 and d not in gone]
    if gone:
        doc.execute(dims_model.RemoveDimensions(gone, t("cmd.dims_clear")))
    return {"removed": _chains(gone), "dimensions": len(gone)}


# ---------------------------------------------------------------- annotation

@command("doc.openings.renumber", ("Numerar portas e janelas", "Number doors and windows"), "annotation")
def _openings_renumber(doc, p, context):
    """Every door and window numbered again, storey by storey, in the plans' reading order (P1, P2… J1, J2…)."""
    guids = [e.GlobalId for cls in ("IfcDoor", "IfcWindow") for e in doc.ifc.file.by_type(cls)]
    n = bim.renumber_openings(doc)
    return {"changed": guids if n else [], "numbered": int(n or 0)}


# ---------------------------------------------------------------- sheets

def _sheet_papers():
    from . import sheets
    return list(sheets.PAPERS), list(sheets.TEMPLATES)


@command("doc.sheets.by_storey", ("Folhas por piso", "Sheets by storey"), "sheets",
         params={"storeys": _GUIDS, "paper": {"type": "string", "default": "A3", "maxLength": 8},
                 "template": {"type": "string", "default": "full", "maxLength": 20},
                 "elevations": {"type": "boolean", "default": False},
                 "sections": {"type": "boolean", "default": False}})
def _sheets_by_storey(doc, p, context):
    """A sheet with the plan of each storey (none given: all); with `elevations`, one with the four elevations;
    with `sections`, one with the project's sections. A sheet whose name is already there is not made again."""
    papers, templates = _sheet_papers()
    if p["paper"] not in papers:
        raise CommandError("invalid_params", "paper must be one of: {}".format(", ".join(papers)))
    if p["template"] not in templates:
        raise CommandError("invalid_params", "template must be one of: {}".format(", ".join(templates)))
    pages = [(t("wizard.plan_sheet", name=name), [("plan", guid)]) for guid, name, _z in
             _storeys(doc, p.get("storeys"))]
    if p["elevations"]:
        pages.append((t("wizard.elevations_sheet"), [("elevation", side) for side in ("N", "S", "E", "W")]))
    if p["sections"] and doc.sections:
        pages.append((t("wizard.sections_sheet"), [("section", s.name) for s in doc.sections]))
    there = {s.name for s in doc.sheets}
    fresh = [page for page in pages if page[0] not in there]
    n = doc.make_sheets(fresh, p["paper"], p["template"]) if fresh else 0
    made = doc.sheets[len(doc.sheets) - n:] if n else []
    return {"created": [s.uid for s in made], "sheets": [s.name for s in made],
            "already_there": [page[0] for page in pages if page[0] in there]}


# ---------------------------------------------------------------- checks

@command("doc.check.run", ("Verificar o projeto", "Check the project"), "check", read_only=True,
         params={"fail_on": {"type": "string", "enum": ["none", "error", "warning"], "default": "none"}})
def _check_run(doc, p, context):
    """The Verifier's check of the project as it is (the rules active in the project): how many fail, pass and
    could not be measured, and the first failures in words. fail_on: the command fails when there are failures of
    that severity (an automation stops there) — "none": it only reports."""
    from ..verify import check as verifier
    result = verifier.check(doc)
    counts = result.counts()
    failures = [f for f in result.failures if not f.excepted]
    bad = counts["error"] + (counts["warning"] if p["fail_on"] == "warning" else 0)
    if p["fail_on"] != "none" and bad:
        raise CommandError("check_failed", t("auto.check_failed", n=bad))
    return dict(counts, rules=len({f.rule.id for f in result.findings}),
                failures=[verifier.message(f) for f in failures[:FINDINGS_MOST]],
                elements=sorted({g for f in failures for g in f.subject.elements})[:200])


@command("doc.model.summary", ("Resumo do modelo", "Model summary"), "check", read_only=True)
def _model_summary(doc, p, context):
    """What the project has, counted: storeys, walls, doors, windows, rooms, sections, sheets, dimensions,
    annotations (for a report, or for a step's condition)."""
    file = doc.ifc.file

    def count(*classes):
        return sum(len(file.by_type(c, include_subtypes=False)) for c in classes)

    return {"storeys": len(doc.storeys()), "walls": count("IfcWall", "IfcWallStandardCase"),
            "doors": count("IfcDoor"), "windows": count("IfcWindow"), "rooms": count("IfcSpace"),
            "slabs": count("IfcSlab"), "sections": len(doc.sections), "sheets": len(doc.sheets),
            "dimensions": len(doc.dimensions), "annotations": len(doc.annotations)}
