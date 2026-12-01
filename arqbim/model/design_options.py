"""(0.615) Design options (chapter E of docs/PLANO-RECURSOS-EM-FALTA.md), as in professional BIM programs: a set («Cozinha») of options («A —
aberta», «B — fechada»), each the elements that make it; the main option of each set is the one the views show, the
others are hidden — but the option being edited, which is shown instead of its set's main one. What is drawn while an
option is being edited goes in it. «Aceitar» keeps one option: the set's other options' elements are deleted and the set
goes, its elements staying as ordinary ones.

In the IFC: an IfcGroup an option (ObjectType «Variante»), its elements assigned to it (IfcRelAssignsToGroup), its set's
name and whether it is the main one in its ArqSynth_Parametros — other programs see the groups and all the elements."""

import ifcopenshell.api as api

from ..i18n import t
from .document import IfcCommand
from .kept import Kept

KIND = "Variante"
SET, MAIN = "Conjunto", "Principal"


def _groups(ifc):
    return [g for g in ifc.file.by_type("IfcGroup") if (g.ObjectType or "") == KIND]


def _members(group):
    return [e.GlobalId for rel in getattr(group, "IsGroupedBy", None) or () for e in rel.RelatedObjects or ()
            if getattr(e, "GlobalId", None)]


def sets(doc):
    """{set name: [(option GlobalId, its name, main?, [its elements' GlobalIds])]} — each set's options in the order
    they were made."""
    out = {}
    try:
        groups = _groups(doc.ifc)
    except (AttributeError, RuntimeError):
        return {}
    for g in groups:
        p = doc.ifc._params(g)
        out.setdefault(p.get(SET) or "", []).append((g.GlobalId, g.Name or "", bool(p.get(MAIN)), _members(g)))
    return out


_HIDDEN = Kept()                # the hidden set, for an option being edited, until the document changes (0.631)


def hidden(doc):
    """The elements no view shows: those of each set's options other than its main one — or, in the set of the option
    being edited, other than that one. Kept until the document changes."""
    key = getattr(doc, "active_option", None)
    kept = _HIDDEN.get(doc, key)
    if kept is not Kept.MISS:
        return kept
    out = set()
    active = getattr(doc, "active_option", None)
    for options in sets(doc).values():
        shown = active if any(g == active for g, _n, _m, _e in options) else \
            next((g for g, _n, main, _e in options if main), options[0][0] if options else None)
        for g, _n, _m, elements in options:
            if g != shown:
                out.update(elements)
    return _HIDDEN.put(doc, out, key)


def hidden_for(doc, option):
    """(0.643) The elements hidden when `option` is the one shown of its set — the other sets showing their main
    one: what a view of that option leaves out (ui/options_compare.py draws each option so)."""
    out = set()
    for options in sets(doc).values():
        shown = option if any(g == option for g, _n, _m, _e in options) else \
            next((g for g, _n, main, _e in options if main), options[0][0] if options else None)
        for g, _n, _m, elements in options:
            if g != shown:
                out.update(elements)
    return out


def scene_name(doc, option):
    """(0.644) «Cozinha — B»: the name of the scene that shows an option."""
    return option_name(doc, option)


def scenes_of(doc):
    """(0.644) {option GlobalId: [the keys of the presentation's scenes that show it]}."""
    from . import presentation
    out = {}
    for scene in presentation.all_scenes(doc):
        if scene.option:
            out.setdefault(scene.option, []).append(scene.key)
    return out


def make_scenes(doc, set_name, snapshot, props=None, fields=None):
    """(0.644) A scene of the presentation for each option of a set, all with the same camera (`snapshot`: the 3D
    view's, as Viewport.camera_snapshot gives it): a named 3D view «Cozinha — A», «Cozinha — B»… each showing its
    option (model/presentation.Scene.option), in the set's order, so that going from one to the next in the
    Presentation only the design changes. An option that has its scene already gets its camera made this one.
    fields: what else the scenes keep of the view (its visual mode…). One undo step. Returns the scenes' keys."""
    from . import presentation
    options = sets(doc).get(set_name)
    if not options:
        return []
    have = scenes_of(doc)
    mark = doc.undo_mark()
    keys = []
    for guid, _name, _main, _elements in options:
        name = scene_name(doc, guid)
        old = next((k for k in have.get(guid, ()) if k.startswith("vista_")), None)
        if old is not None and doc.view3d(old[len("vista_"):]) is not None:
            doc.keep_view3d_camera(old[len("vista_"):], snapshot)
            key = old
        else:
            view = doc.add_view3d(snapshot, dict(props or {}), name)
            key = "vista_" + view[1]
        doc.set_presentation(presentation.changed(doc.presentation, key, **dict(fields or {}, option=guid,
                                                                               eye=(), target=())))
        keys.append(key)
    doc.join_since(mark, t("cmd.option_scenes"))
    return keys


def verification(doc):
    """(0.643) {option GlobalId: (errors, warnings)} — the Verifier's failures (not the excepted ones) on each
    option's own elements; None when no regulation is checked (no country chosen). A rule on a room or on the whole
    building is not an option's: it is not counted here."""
    from ..verify import check, project
    try:
        settings = project.settings(doc)
        if not (settings.get("country") or settings.get("packs")):      # (only the model's own checks: not told)
            return None
        findings = [f for f in check.check(doc, settings).findings if f.status == "fail" and not f.excepted]
    except Exception:                                       # noqa: BLE001 (the model being read)
        return None
    out = {}
    for options in sets(doc).values():
        for g, _n, _m, elements in options:
            mine = set(elements)
            hit = [f for f in findings if mine & set(f.subject.elements or ())]
            out[g] = (sum(1 for f in hit if f.rule.severity == "error"),
                      sum(1 for f in hit if f.rule.severity != "error"))
    return out


def set_of_option(doc, option):
    """The name of the set an option (its GlobalId) is in, or None."""
    return next((name for name, opts in sets(doc).items() if any(g == option for g, *_r in opts)), None)


def option_name(doc, option):
    """«Cozinha — B»: an option's set and name, for the footer."""
    for name, opts in sets(doc).items():
        for g, n, _m, _e in opts:
            if g == option:
                return "{} — {}".format(name, n)
    return ""


def not_main(doc):
    """(0.616) The elements of the options that are not their set's main one — left out of the schedules, as in professional BIM programs
    (what is built is the main design)."""
    return {e for options in sets(doc).values() for _g, _n, main, elements in options if not main for e in elements}


def option_of(doc, guid):
    """(set name, option GlobalId) an element is in, or None."""
    for name, options in sets(doc).items():
        for g, _n, _m, elements in options:
            if guid in elements:
                return name, g
    return None


def _new_group(ifc, set_name, option_name, main):
    group = api.root.create_entity(ifc.file, ifc_class="IfcGroup", name=option_name)
    group.ObjectType = KIND
    ifc._set_params(group, {SET: set_name, MAIN: bool(main)})
    return group


def new_set(doc, set_name, names=None, elements=()):
    """A set of options («Cozinha»), its options named (default «A», «B»), the first the main one; `elements` put in the
    main one. One undo step. Returns the options' GlobalIds."""
    names = list(names or (t("options.default_a"), t("options.default_b")))
    if not set_name or set_name in sets(doc):
        raise ValueError("option_set_name")

    def action(ifc):
        made = [_new_group(ifc, set_name, n, k == 0) for k, n in enumerate(names)]
        if elements:
            _assign(ifc, made[0], elements)
        return [g.GlobalId for g in made]

    return doc.execute(IfcCommand(t("cmd.option_set"), action, touched=list(elements))).result


def new_option(doc, set_name, name):
    """One more option in a set. Returns its GlobalId."""
    if set_name not in sets(doc):
        raise ValueError("option_set_name")
    return doc.execute(IfcCommand(t("cmd.option_new"), lambda ifc: _new_group(ifc, set_name, name, False).GlobalId)
                       ).result


def _assign(ifc, group, guids):
    """Elements into an option — out of any other option they were in."""
    elements = [ifc.by_guid(g) for g in guids]
    elements = [e for e in elements if e is not None]
    for e in elements:
        for rel in list(getattr(e, "HasAssignments", None) or ()):
            if rel.is_a("IfcRelAssignsToGroup") and (rel.RelatingGroup.ObjectType or "") == KIND:
                api.group.unassign_group(ifc.file, products=[e], group=rel.RelatingGroup)
    if elements:
        api.group.assign_group(ifc.file, products=elements, group=group)


def put_in(doc, guids, option):
    """Elements into an option (one undo step)."""
    guids = [g for g in guids if doc.get(g) is not None]
    doc.execute(IfcCommand(t("cmd.option_put"), lambda ifc: _assign(ifc, ifc.by_guid(option), guids), touched=guids))


def take_out(doc, guids):
    """Elements out of their option: ordinary ones again (one undo step)."""
    def action(ifc):
        for g in guids:
            e = ifc.by_guid(g)
            for rel in list(getattr(e, "HasAssignments", None) or ()) if e is not None else ():
                if rel.is_a("IfcRelAssignsToGroup") and (rel.RelatingGroup.ObjectType or "") == KIND:
                    api.group.unassign_group(ifc.file, products=[e], group=rel.RelatingGroup)
    doc.execute(IfcCommand(t("cmd.option_out"), action, touched=list(guids)))


def make_main(doc, option):
    """The option its set's main one (shown by every view)."""
    found = next(((name, opts) for name, opts in sets(doc).items() if any(g == option for g, *_r in opts)), None)
    if found is None:
        return

    def action(ifc):
        for g, *_r in found[1]:
            ifc._set_params(ifc.by_guid(g), {MAIN: g == option})
    doc.execute(IfcCommand(t("cmd.option_main"), action))


def accept(doc, option):
    """«Aceitar»: this option stays — its elements ordinary ones —, the set's other options' elements deleted, the set
    gone. One undo step. Returns how many elements were deleted."""
    from . import bim
    found = next(((name, opts) for name, opts in sets(doc).items() if any(g == option for g, *_r in opts)), None)
    if found is None:
        return 0
    others = [e for g, _n, _m, elements in found[1] if g != option for e in elements if doc.get(e) is not None]
    mark = doc.undo_mark()
    if others:
        bim.delete(doc, others)

    def action(ifc):
        for g, *_r in found[1]:
            group = ifc.by_guid(g)
            if group is not None:
                api.group.remove_group(ifc.file, group=group)
    doc.execute(IfcCommand(t("cmd.option_accept"), action))
    doc.join_since(mark)
    if getattr(doc, "active_option", None) in [g for g, *_r in found[1]]:
        doc.active_option = None
    return len(others)


def compare_rows(doc):
    """(0.616) «Variantes: comparação» — a line an option, by set: "set_name", "option_name" (★ the main one), "count",
    "length" (of its walls), "area" (its walls' faces and its slabs'), "volume", "guids" — what each would take to
    build, side by side."""
    from . import schedules
    out = []
    try:
        by_guid = {}
        for category in ("walls", "slabs", "roofs", "columns", "doors", "windows", "other"):
            for r in schedules.rows(doc, category, all_options=True):
                by_guid[r["guid"]] = (category, r)
    except RuntimeError:                                  # (the IFC still being read)
        return []
    for name, options in sorted(sets(doc).items()):
        for g, option, main, elements in options:
            line = {"guid": None, "kind": "option", "set_name": name, "type": name, "name": option, "storey": "",
                    "option_name": ("★ " if main else "") + option, "count": 0, "length": None, "area": None,
                    "volume": None, "guids": list(elements)}
            for e in elements:
                found = by_guid.get(e)
                if found is None:
                    continue
                category, r = found
                line["count"] += 1
                for column in ("length", "area", "volume"):
                    value = r.get(column)
                    if value is None or (column == "length" and category != "walls"):
                        continue
                    line[column] = (line[column] or 0.0) + float(value)
            out.append(line)
    return out


def drawn_into(ifc, option, born):
    """(IfcCommand) What a command made while an option was being edited goes in it."""
    group = ifc.by_guid(option)
    if group is None:
        return
    keep = [g for g in born if ifc.by_guid(g) is not None
            and not ifc.by_guid(g).is_a("IfcSpace") and not ifc.by_guid(g).is_a("IfcOpeningElement")]
    if keep:
        _assign(ifc, group, keep)
