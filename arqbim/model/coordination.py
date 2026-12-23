"""(0.738) AutoCoordination on a project, step 1 (docs/ARQSYNTH_AUTOCOORDINATION.md §4): one list of what no longer goes with
the model, and the bringing up to date of what can be without touching a decision.

There is no second engine here. Each module already knows how to look at what it made — its own check, its own state —
and is ASKED: nothing of it is worked out again, or guessed. A module with nothing in the project is not asked; one that
cannot answer is told as not checked, never as up to date."""

import logging

from ..core.coordination import levels as lv
from ..i18n import lang, t
from . import commands, dims_now
from .commands import CommandError

EACH = 12                       # rows of a kind told one by one for a module (the rest counted in one)
NAMES = 4                       # names told in a row
TOLD = 3                        # …and things wrong in a room


class Asked:
    """What was read: the modules with something in the project, in order, and the rows."""

    def __init__(self):
        self.modules, self.rows = [], []

    def of(self, module, level=None):
        return [r for r in self.rows if r.module == module and (level is None or r.level == level)]


# ---------------------------------------------------------------- words

def module_name(module):
    return t("coord.mod." + module)


def _short(names):
    count = {}
    for n in names:                                     # (four rooms called the same are told once, «× 4»)
        count[n or "?"] = count.get(n or "?", 0) + 1
    names = [n if k == 1 else "{} × {}".format(n, k) for n, k in count.items()]
    return ", ".join(names[:NAMES]) + (" " + t("coord.more", n=len(names) - NAMES) if len(names) > NAMES else "")


def _name(doc, guid):
    o = doc.get(guid)
    return (o.name if o is not None else "") or guid


def _storey_name(doc, guid):
    """A storey's name, "" when the project has only one (nothing to tell apart)."""
    levels = doc.storeys()
    return next((n for g, n, _z in levels if g == guid), "") if len(levels) > 1 else ""


def _room(doc, guid, name=""):
    """A room's name with its number before it («1.02 Quarto»): several may be called the same."""
    space = doc.ifc.by_guid(guid)
    if space is None or not space.is_a("IfcSpace"):
        return name
    number, name = str(space.Name or ""), name or space.LongName or ""
    return name if not number or number == name else "{} {}".format(number, name).strip()


def _place(doc, guid, room=""):
    """Where a thing is: its room when it is known, and its storey."""
    room = _room(doc, guid, room) if guid and room else room
    try:
        storey = _storey_name(doc, doc.ifc.storey_of(guid)) if guid else ""
    except Exception:                                   # noqa: BLE001  (not an element of this project's file)
        storey = ""
    return ", ".join(x for x in (room, storey) if x)


def _ask(doc, command, params=None):
    """A module's own command that only reads, run: its data. CommandError when it cannot say."""
    result = commands.run(doc, command, params or {})
    if not result.ok:
        raise CommandError(result.error or "failed", result.message)
    return result.data


def _capped(rows, module, level, code, solve, words="coord.more"):
    """The rows of a kind, the first EACH one by one and the rest in one (its elements theirs)."""
    if len(rows) <= EACH:
        return rows
    rest = [g for r in rows[EACH:] for g in r.elements]
    return rows[:EACH] + [lv.Row(module, level, code, t(words, n=len(rows) - EACH), "", rest, solve)]


# ---------------------------------------------------------------- the modules: None (nothing of it in the project) or rows

def _finishes(doc):
    from . import finish
    if not finish.existing(doc) and not finish.existing_ceilings(doc):
        return None
    data = _ask(doc, "doc.finish.check")
    rows = []
    for room in data["rooms"]:
        if room["state"] == finish.STALE:
            rows.append(lv.Row("finishes", lv.SAFE, "stale", t("coord.finishes.stale", new=room["new"], gone=room["gone"],
                                                              changed=room["changed"]),
                               _place(doc, room["room"], room["name"]), [room["room"]], "atualizar_acabamentos"))
    rows = _capped(rows, "finishes", lv.SAFE, "stale", "atualizar_acabamentos", "coord.finishes.more")
    for level, told in ((lv.CONFLICT, "error"), (lv.REVIEW, "warning")):
        rows += _capped([lv.Row("finishes", level, i["code"], i["text"], _place(doc, i["room"]),
                                i["elements"] or [i["room"]], "verificar_acabamentos") for i in data["issues"]
                         if i["level"] == told and i["code"] != "stale"], "finishes", level, "more", "verificar_acabamentos")
    return rows


def _own_words(issue):
    """What a check says of a thing, without the room's name before it (the row says where) nor the full stop."""
    text, before = issue["text"], (issue.get("room_name") or "") + ": "
    return (text[len(before):] if before != ": " and text.startswith(before) else text).rstrip(".")


def _furniture(doc):
    data = _ask(doc, "doc.furnish.check")
    if not data["checked"]:
        return None
    hard = [i for i in data["issues"] if i["hard"]]
    by_room = {}
    for i in hard:
        by_room.setdefault(i["room"], []).append(i)
    rows = []
    for room, mine in by_room.items():                  # (a row for each room: what is wrong in it, the first ones told)
        texts = list(dict.fromkeys(_own_words(i) for i in mine))
        what = "; ".join(texts[:TOLD]) + ("; " + t("coord.more", n=len(texts) - TOLD) if len(texts) > TOLD else "")
        rows.append(lv.Row("furniture", lv.CONFLICT, "room", t("coord.furniture.room", n=len(mine), what=what),
                           _place(doc, room, mine[0]["room_name"]),
                           [i["object"] for i in mine if i["object"]] or [room], "verificar_mobiliario"))
    rows = _capped(rows, "furniture", lv.CONFLICT, "more", "verificar_mobiliario")
    if data["hard"] > len(hard):                        # (more than the check tells one by one)
        rows.append(lv.Row("furniture", lv.CONFLICT, "more", t("coord.furniture.more", n=data["hard"] - len(hard)),
                           solve="verificar_mobiliario"))
    return rows


def _structure(doc):
    from . import autostructure as au
    if not any(au.stamp_of(doc.ifc, e) for cls in ("IfcColumn", "IfcBeam", "IfcSlab") for e in doc.ifc.file.by_type(cls)):
        return None
    data = _ask(doc, "doc.structure.check")
    rows = []
    if data["state_of_model"] == "stale":
        rows.append(lv.Row("structure", lv.REVIEW, "stale", t(
            "coord.structure.stale", made=data["made_columns"] + data["made_beams"] + data["made_slabs"],
            taken=data["taken"]), solve="gerar_estrutura"))
    errors = [lv.Row("structure", lv.CONFLICT, i.get("code", "error"), i["text"], "", list(i.get("elements") or ()),
                     "verificar_estrutura") for i in data["issues"] if i["level"] == "error"]
    return rows + _capped(errors, "structure", lv.CONFLICT, "more", "verificar_estrutura")


def _services(doc):
    """What the program generated of the installations and the building as it is now asks to be otherwise — what
    «Atualizar instalações» would make again, looked at by it —, and what it would leave to the architect."""
    from . import mep_update as mu
    from .mep_commands import _names
    found = mu.look(doc)
    if not found.made and not found.moved:
        return None
    mine = [m.guid for m in found.moved if m.state == mu.BRANCH]
    behind = (["networks"] if found.water or found.chambers is not None or mine else []) \
        + (["electricity"] if found.electric else []) + [system.key for system, _plan in found.others]
    rows = [lv.Row("services", lv.REVIEW, "stale", t("coord.services.stale", names=", ".join(map(module_name, behind))), "",
                   list(mu.far(found.moved)), "atualizar_instalacoes")] if behind else []
    for state in (mu.MINE, mu.LOCKED, mu.ALONE, mu.OTHER):
        these = list(dict.fromkeys(m.guid for m in found.moved if m.state == state))
        if these:
            rows.append(lv.Row("services", lv.REVIEW, state, t("mep.up." + state, names=_names(doc, these)).rstrip("."), "", these,
                               "atualizar_instalacoes" if state == mu.MINE else ""))
    if found.off_wall:
        rows.append(lv.Row("services", lv.REVIEW, "off_wall", t("mep.up.off_wall", names=_names(doc, found.off_wall)), "",
                           list(found.off_wall)))
    if found.old:                                       # (how it was asked is not known: nothing says it is right)
        rows.append(lv.Row("services", lv.UNKNOWN, "older", t("mep.up.old").rstrip("."), "", [], "gerar_eletricidade"))
    return rows


# the installations that tell their own state the same way: {module: (its command, what says there is something of it,
# what is wrong in it — {a list in the data: the name of the element in each} —, the automation that shows it)}
STATES = {
    "telecom": ("doc.mep.telecom.state", ("count",), {"faults": "point", "far": "", "unfed": "", "loose": ""}, "estado_telecom"),
    "hvac": ("doc.mep.hvac.state", ("units",), {"faults": "unit", "stuffy": ""}, "estado_climatizacao"),
    "solar": ("doc.mep.solar.state", ("panels", "others"), {"faults": "panel"}, "estado_solar"),
    # (an appliance that burns gas is not a gas network yet: it is there once there are pipes, taps or a source)
    "gas": ("doc.mep.gas.state", ("lengths", "taps", "sources"), {"faults": "element"}, "estado_gas"),
    "rain": ("doc.mep.rain.state", ("gutters", "downpipes", "reuse"), {"faults": "element"}, "estado_pluviais")}         # (0.741)
# a unit whose drain is to be studied: true of nearly all, its own report says it; (0.741) an eave with no gutter, a long run: his to choose
ONLY_SAID = ("dry", "bare", "far")


def _state_of(module):
    command, there, wrong, solve = STATES[module]

    def read_it(doc):
        from . import mep_gas, mep_hvac, mep_made, mep_rain, mep_solar, mep_telecom  # noqa: F401  (each registers its system)
        # (none of its pieces: not asked — its state reads every room first. The gas may be pipes alone: its data says)
        if module != "gas" and not mep_made.elements(doc, mep_made.SYSTEMS[module]):
            return None
        data = _ask(doc, command)
        if not any(data.get(k) for k in there):
            return None
        bad = [x if not name else x[name] for key, name in wrong.items() for x in data.get(key) or ()
               if not name or x["code"] not in ONLY_SAID]
        rows = [lv.Row(module, lv.REVIEW, "faults", t("coord.service.faults", n=len(bad)), "",
                       list(dict.fromkeys(g for g in bad if g)), solve)] if bad else []
        if data.get("missing"):                         # (not calculated: never told as up to date)
            rows.append(lv.Row(module, lv.UNKNOWN, "pending", t("coord.service.missing"), "", [], solve))
        return rows
    return read_it


def _networks(doc):
    from . import mep
    if not any(n.medium == "pipe" for n in mep.graph(doc).networks):
        return None
    from .mep_commands import _system
    data = _ask(doc, "doc.mep.connectivity")
    # (the wiring's are the electricity's own, below)
    found = [f for f in data["findings"] if f["code"] not in ("electrical", "unread")]
    errors = [lv.Row("networks", lv.CONFLICT, f["code"], f["text"], _place(doc, (f["elements"] or [""])[0]), f["elements"],
                     "atualizar_instalacoes" if f["code"] == "apart" else "verificar_conectividade")
              for f in found if f["level"] == "error"]
    rows = _capped(errors, "networks", lv.CONFLICT, "more", "verificar_conectividade")
    warnings = [f for f in found if f["level"] == "warning"]
    if warnings:
        rows.append(lv.Row("networks", lv.REVIEW, "joints", t("coord.networks.warning", n=len(warnings)), "",
                           [g for f in warnings for g in f["elements"]], "verificar_conectividade"))
    unread = [f for f in data["findings"] if f["code"] == "unread"]
    rows += [lv.Row("networks", lv.UNKNOWN, "unread", f["text"], "", f["elements"], "verificar_conectividade") for f in unread]
    networks = _ask(doc, "doc.mep.state")["networks"]
    waiting = [n for n in networks if n["calculation"] in ("none", "pending")]
    if waiting:                                         # (nothing says they are right: never told as up to date)
        rows.append(lv.Row("networks", lv.UNKNOWN, "pending", t("coord.networks.pending", names=_short(
            [_system(n["system"]) for n in waiting])), "", [g for n in waiting for g in n["pipes"]], "estado_redes"))
    for net in networks:
        if net["calculation"] == "to_size":
            rows.append(lv.Row("networks", lv.REVIEW, "to_size", t("coord.networks.to_size", system=_system(net["system"]),
                                                                  n=net["changes"]), "", net["pipes"], "pre_dimensionar"))
        elif net["calculation"] == "problems":
            rows.append(lv.Row("networks", lv.REVIEW, "problems", t(
                "coord.networks.problems", system=_system(net["system"]), n=len(net["problems"])), "",
                [g for p in net["problems"] for g in p["elements"]], "estado_redes"))
    crossed = [c for c in _ask(doc, "doc.mep.clashes")["crossings"] if c["level"] == "error"]
    if crossed:
        rows.append(lv.Row("networks", lv.CONFLICT, "clash", t("coord.networks.clash", n=len(crossed)), "",
                           [g for c in crossed for g in (c["service"], c["element"])], "verificar_incompatibilidades"))
    return rows


def _electricity(doc):
    if not doc.ifc.circuits() and not any(doc.ifc.file.by_type(c) for c in ("IfcOutlet", "IfcSwitchingDevice",
                                                                             "IfcLightFixture")):
        return None
    data = _ask(doc, "doc.mep.electric.state")
    circuits = [c for b in data["boards"] for c in b["circuits"]]
    told = [("faults", [f["point"] for f in data["faults"]]), ("unfed", list(data["unfed"]) + list(data["loose"])),
            ("circuits", [c["guid"] for c in circuits if c["why"]])]
    if doc.ifc.file.by_type("IfcLightFixture"):         # (no light anywhere: not lit yet, nothing out of date)
        told.append(("dark", list(data["dark"])))
    names = {c["guid"]: c["name"] for c in circuits}
    names.update({r: _room(doc, r) for r in data["dark"]})
    return [lv.Row("electricity", lv.REVIEW, code, t("coord.electricity." + code, names=_short(
        [names.get(g) or _name(doc, g) for g in guids])), "", guids, "estado_eletricidade") for code, guids in told if guids]


def _dimensions(doc):
    plans = dims_now.check(doc)
    again = [d for p in plans if p.state == dims_now.STALE and not p.lost for d in p.remove]
    lost = dims_now.lost(doc, again)
    if not plans and not lost:
        return None
    rows, unknown = [], False
    for p in plans:
        if p.state == dims_now.STALE:
            what = "exterior" if p.kind == "exterior" else "interior"
            rows.append(lv.Row("dimensions", lv.REVIEW if p.lost else lv.SAFE, p.kind,
                               t("coord.dimensions." + what, n=p.rooms)
                               + (t("coord.dimensions.by_hand", n=p.lost) if p.lost else ""),
                               _storey_name(doc, p.storey), [], "cotar_" + what, view=("plan", p.storey)))
        unknown = unknown or p.state == dims_now.UNKNOWN
    by_view = {}
    for pieces in lost:
        by_view.setdefault(tuple(pieces[0].view), []).append(pieces)
    for view, strings in by_view.items():
        place = next((n for g, n, _z in doc.storeys() if g == view[1]), "") if view[0] == "plan" else \
            getattr(doc.detail(view[-1]), "name", "") if view[0] == "detail" else str(view[-1])
        rows.append(lv.Row("dimensions", lv.REVIEW, "lost", t("coord.dimensions.lost", n=len(strings)), place, view=view))
    if unknown:
        rows.append(lv.Row("dimensions", lv.UNKNOWN, "older", t("coord.dimensions.unknown"), "", [], "cotar_plantas"))
    return rows


APPROVED = ("aprovado", "emitido", "revisto")
OFF = ("desatualizado", "arquivado", "substituido")


def _details(doc):
    from . import techdoc as td
    st = td.state(doc)
    if not st["details"]:
        return None
    needs = {n.key: n for n in td.needs(doc, None, st)}
    new, gone, changed, approved = [], [], [], []
    for key, need in needs.items():
        entry = st["details"].get(key)
        if not need.accepted:
            continue
        if entry is None or entry.get("state") in ("desatualizado", "arquivado"):
            new.append(key)
        elif set(entry.get("elements") or ()) != set(need.group.elements) or entry.get("count") != need.group.count:
            changed.append(key)
    for key, entry in st["details"].items():
        need = needs.get(key)
        if entry.get("state") in OFF or (need is not None and need.accepted):
            continue
        (approved if entry.get("state") in APPROVED else gone).append(key)
    approved += [k for k, e in st["details"].items() if e.get("review") and k not in approved]
    rows = []
    if approved:
        rows.append(lv.Row("details", lv.REVIEW, "approved", t("coord.details.approved", names=_short(
            sorted(st["details"][k]["number"] for k in approved))), "",
            [g for k in approved for g in st["details"][k].get("elements") or ()], "indice_pormenores"))
    if new or gone or changed:
        # (the list made again would take an approved one's approval off: then it is the architect who does it)
        rows.append(lv.Row("details", lv.REVIEW if approved else lv.SAFE, "stale", t(
            "coord.details.stale", new=len(new), gone=len(gone), changed=len(changed)), "",
            [g for k in new + changed for g in needs[k].group.elements], "lista_pormenores",
            {"new": len(new), "gone": len(gone), "changed": len(changed)}))
    return rows


DOCUMENTS = {"memoria_descritiva": "memoria_descritiva", "memoria_justificativa": "memoria_justificativa",
             "caderno_encargos": "caderno_encargos"}


def _documents(doc):
    from . import techdoc as td
    from .techdoc_commands import _doc_name
    documents = {k: e for k, e in td.state(doc)["documents"].items() if e.get("current")}
    if not documents:
        return None
    rows = []
    for f in _ask(doc, "doc.spec.check")["findings"]:
        key = f["document"]
        if key not in documents or f["severity"] == "info":
            continue
        if f["code"] == "stale":
            issued = documents[key].get("state") == "emitido"
            rows.append(lv.Row("documents", lv.REVIEW, "issued" if issued else "stale", t(
                "coord.documents." + ("issued" if issued else "stale"), name=_doc_name(key)), "", [],
                DOCUMENTS.get(key, "")))
        else:                                           # (what the designer wrote and the model contradicts)
            rows.append(lv.Row("documents", lv.REVIEW, f["code"], f["text"], "", [], "verificar_documentacao"))
    return rows


def _maps(doc):
    from . import visual_schedule as vs
    maps = vs.state(doc)["maps"]
    if not maps:
        return None
    rows = []
    for key in sorted(maps):
        entry = maps[key]
        changed, gone, new = vs.outdated(doc, key)
        if not changed and not gone and not new:
            continue
        kept = entry.get("groups") or {}
        elements = [g for c in changed for g in (kept.get(c) or {}).get("members") or ()]
        counts = {"name": entry.get("title") or key, "changed": len(changed), "new": len(new), "gone": len(gone)}
        if entry.get("issued"):
            rows.append(lv.Row("maps", lv.REVIEW, "issued", t("coord.maps.issued", **counts), "", elements, "emitir_mapas"))
            continue
        uids = {(entry.get("sheets") or {}).get(c) for c in gone}
        hand = any(s.uid in uids and (s.imports or any(v.kind not in vs.KINDS for v in s.views)) for s in doc.sheets)
        rows.append(lv.Row("maps", lv.REVIEW if hand else lv.SAFE, key, t("coord.maps.stale", **counts)
                           + (t("coord.maps.by_hand") if hand else ""), "", elements, "atualizar_mapas"))
    return rows


def _there(doc, view):
    """Whether what a sheet's view shows is still in the project (the kinds that can go away)."""
    if view.kind in ("plan", "structure", "structure_below"):
        return any(g == view.ref for g, _n, _z in doc.storeys())
    if view.kind == "section":
        return any(s.name == view.ref for s in doc.sections)
    if view.kind == "detail":
        return doc.detail(view.ref) is not None
    if view.kind == "3d":
        return not view.ref or doc.view3d(view.ref) is not None
    if view.kind in ("rebar", "rebar_cut"):
        return doc.get(view.ref) is not None
    if view.kind == "schedule" and str(view.ref).startswith("def:"):
        return any("def:" + d.uid == view.ref for d in doc.schedule_defs)
    return True


def _sheets(doc):
    if not doc.sheets:
        return None
    return [lv.Row("sheets", lv.REVIEW, "lost", t("coord.sheets.lost"), s.name, view=("sheet", s.uid)) for s in doc.sheets
            if any(not _there(doc, v) for v in s.views)]


READERS = {"finishes": _finishes, "furniture": _furniture, "structure": _structure, "services": _services,
           "networks": _networks, "electricity": _electricity, **{module: _state_of(module) for module in STATES},
           "dimensions": _dimensions, "details": _details, "documents": _documents, "maps": _maps, "sheets": _sheets}


def read(doc, modules=None, known=None):
    """What is out of date, module by module (all, or these): Asked. Changes nothing. known: {module: Asked} already
    read of the project as it is now, not read twice."""
    out = Asked()
    for module in lv.MODULES:
        if modules and module not in modules:
            continue
        if module in (known or {}):
            out.modules += known[module].modules
            out.rows += known[module].rows
            continue
        try:
            rows = READERS[module](doc)
        except Exception as exc:                        # noqa: BLE001  (one that cannot be read does not hide the others)
            if not isinstance(exc, (CommandError, ValueError)):
                logging.getLogger("arqbim").exception("coordination: %s", module)
            rows = [lv.Row(module, lv.UNKNOWN, "failed", t("coord.failed", module=module_name(module), why=str(exc)))]
        if rows is not None:
            out.modules.append(module)
            out.rows += rows
    return out


# ---------------------------------------------------------------- bringing up to date

def _run(doc, command, params, context, module):
    try:
        return commands.call(doc, command, params, context)
    except CommandError as exc:
        raise CommandError(exc.code, t("coord.err.failed", module=module_name(module), why=str(exc)))


def _do_finishes(doc, rows, context):
    rooms = [g for r in rows for g in r.elements]
    data = _run(doc, "doc.finish.rooms", {"rooms": rooms, "update": True}, context, "finishes")
    return data, t("coord.did.finishes", new=data.data["new"], changed=data.data["retiled"], gone=data.data["taken"],
                   n=len(rooms))


def _do_dimensions(doc, rows, context):
    made, gone = set(), set()
    for plan in dims_now.check(doc):
        if plan.state == dims_now.STALE and not plan.lost:
            dims_now.again(doc, plan, t("coord.cmd.update"))
            made |= {d.chain for d in plan.add}
            gone |= {d.chain for d in plan.remove}
    result = commands.Result(True, "doc.coord.update", created=sorted(made), removed=sorted(gone))
    return result, t("coord.did.dimensions", made=len(made), gone=len(gone))


def _do_details(doc, rows, context):
    data = _run(doc, "doc.details.register", {}, context, "details")
    return data, t("coord.did.details", made=len(data.data["made"]), stale=len(data.data["stale"]),
                   changed=rows[0].counts["changed"])


def _do_maps(doc, rows, context):
    from . import visual_schedule as vs
    maps, names, out = vs.state(doc)["maps"], [], None
    for row in rows:
        out = _run(doc, "doc.visual.update", {"map": row.code}, context, "maps")
        names.append(maps[row.code].get("title") or row.code)
    return out, t("coord.did.maps", names=", ".join(names))


SAFELY = {"finishes": _do_finishes, "dimensions": _do_dimensions, "details": _do_details, "maps": _do_maps}


def update(doc, modules, context):
    """What is safe brought up to date, module by module in the order one follows from another, each read again after
    the ones before it: ({module: what was done, in words}, created, changed, removed, {module: Asked} — what was read
    after the last change, for read's `known`)."""
    did, created, changed, removed, known = {}, [], [], [], {}
    for module in lv.MODULES:
        if module not in SAFELY or (modules and module not in modules):
            continue
        known[module] = read(doc, (module,))
        rows = known[module].of(module, lv.SAFE)
        if not rows:
            continue
        known = {}                                      # (the project changes: all is to be read again)
        result, words = SAFELY[module](doc, rows, context)
        did[module] = words
        created += result.created
        changed += result.changed
        removed += result.removed
    return did, created, changed, removed, known


# ---------------------------------------------------------------- the list, in words

def _solve_name(key):
    from ..core.automation import native
    found = native.get(key, lang()) if key else None
    return found.name if found is not None else ""


def lines(asked):
    """The list for people: what weighs most first, each with where it is and what solves it; then what is up to date."""
    out = []
    for level in lv.ORDER:
        mine = [r for r in asked.rows if r.level == level]
        if not mine:
            continue
        out.append(t("coord.level." + lv.NAMES[level], n=len(mine)))
        for r in mine:
            text = r.text if r.code == "failed" else "{} — {}".format(module_name(r.module), r.text)
            if r.place:
                text += " ({})".format(r.place)
            name = _solve_name(r.solve) if level != lv.SAFE else ""
            out.append("  " + text + (t("coord.solve", name="«{}»".format(name)) if name else ""))
    fresh = [module_name(m) for m, s in lv.states(asked.modules, asked.rows).items() if s == lv.FRESH]
    if fresh:
        out.append(t("coord.fresh", names=", ".join(fresh)))
    if asked.modules:
        out += [t("coord.live"), t("coord.not_approved")]
    return out


def words(asked):
    if not asked.modules:
        return t("coord.data.none")
    n = lv.count(asked.rows)
    out = t("coord.data.pending", **{k: n[k] for k in ("conflict", "review", "safe")}) \
        if n["conflict"] + n["review"] + n["safe"] else t("coord.data.fresh")
    return out + (t("coord.data.unknown", n=n["unknown"]) if n["unknown"] else "")
