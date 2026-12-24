"""(0.674) The side panel of the «Automação» module (docs/ARQSYNTH_AUTOMATION_ROADMAP.md §4, phase 1): the library of
automations by group (the program's own and the user's, the favourites on top), the project's documentation profile,
the chosen automation's description, steps and parameters, where it will run, and the buttons — Ensaiar (a trial: it
says what would be made, the project left as it is), Executar (one undo step for everything), Favorito, and «Mais ▾»
(Duplicar, Mudar o nome, Apagar, Importar, Exportar, Histórico). What ran, and what each step did, is written under
the buttons.

The view in front stays in the middle of the window: an automation works on the project, and the result is seen
there. A group with no automation in it is not shown — nothing here is a button with nothing behind it.

The panel knows the window only through four hooks (set by it; the tests set their own): doc(), context(),
message(text, warning) and after_run(run)."""

import json
import os
import time

from PySide6 import QtCore, QtGui, QtWidgets

from ..core.automation import flow as flows
from ..core.automation import library, profiles
from ..i18n import decimal_sep, lang, t
from ..model import automation, commands
from . import theme

KEY = QtCore.Qt.ItemDataRole.UserRole


COMPARE_NETWORKS = "native:comparar_redes"      # (0.729)
ZONES = ("native:zonas_tecnicas", "native:propor_courettes", "native:verificar_zonas")     # (0.746) what they are about is seen in a panel of its own
COUNT = QtCore.Qt.ItemDataRole.UserRole + 1     # (0.681) a room of the alternatives' list: (which one, of how many)
RESULT_LEAST = 60               # px: the result's least height
ALT_ROW = 30                    # px: the row of the alternatives with its spacing — taken from the result's least
FOOT_PANELS = {"mep": ("mep.ce.open", "mep.ce.tip.open"),                  # (0.726, 0.740) the automations with a panel of their
               "coordination": ("coord.pn.open", "coord.pn.tip.open")}     # own at the foot: its button's words, its tip
OPTIONS_ROOMS = 2               # (0.681) a room's arrangements are listed one by one when this few rooms were furnished
OPTION_PIECES = 4               # …each with where this many of its pieces stand


def _number(value, digits=1):
    return "{:.{}f}".format(value, digits).replace(".", decimal_sep())


def step_words(step_run):
    """What a step that ran says of itself, after its name (": 12 cotas em 2 pisos"; "" nothing to add)."""
    d, command = step_run.data or {}, step_run.command
    if command in ("doc.dimensions.exterior", "doc.dimensions.interior"):
        if not d.get("dimensions"):
            return t("auto.data.dims_none")
        words = t("auto.data.dims", n=d["dimensions"], k=len(d.get("storeys") or ()))
        if not step_run.created and not step_run.removed:      # (0.676) placed before and the same: left
            words += t("auto.data.dims_same")
        if d.get("by_hand"):
            words += t("auto.data.dims_by_hand", n=d["by_hand"])
        if d.get("lost_by_hand"):
            words += t("auto.data.dims_lost", n=d["lost_by_hand"])
        return words
    if command == "doc.dimensions.clear":
        return t("auto.data.dims_cleared", n=d.get("dimensions", 0))
    if command == "doc.sheets.by_storey":
        made, there = len(d.get("sheets") or ()), len(d.get("already_there") or ())
        return t("auto.data.sheets_there", n=made, k=there) if there else t("auto.data.sheets", n=made)
    if command == "doc.check.run":
        return t("auto.data.check", e=d.get("error", 0), w=d.get("warning", 0), o=d.get("ok", 0),
                 u=d.get("unknown", 0))
    if command == "doc.model.summary":
        return t("auto.data.summary", **{k: d.get(k, 0) for k in ("storeys", "walls", "doors", "windows", "rooms")})
    if command == "doc.openings.renumber":
        return t("auto.data.renumber", n=d.get("numbered", 0))
    if command.startswith(TECHDOC):                     # (0.701: AutoDetails, AutoSpecification — their own words)
        return d.get("words") or ""
    if command.startswith("doc.structure."):            # (0.691: automation — AutoStructure)
        words = structure_words(step_run)
        return ": " + words if words else ""
    if command == "doc.furnish.rooms":                  # (0.677: automation — AutoFurnishing)
        if not d.get("rooms"):
            words = t("auto.data.furnish_none")
        else:
            words = t("auto.data.furnish", n=d.get("objects", 0), k=d.get("furnished", 0))
            if d.get("objects") and not step_run.created and not step_run.removed:
                words += t("auto.data.furnish_same")
            if d.get("missing"):
                words += t("auto.data.furnish_missing", n=d["missing"])
            by_hand = sum(r.get("by_hand", 0) for r in d["rooms"])
            if by_hand:
                words += t("auto.data.furnish_by_hand", n=by_hand)
            held = sum(len(r.get("locked") or ()) for r in d["rooms"])     # (0.682)
            if held:
                words += t("auto.data.furnish_locked", n=held)
        if d.get("rooms") and d.get("without_programme"):
            words += t("auto.data.furnish_without", n=len(d["without_programme"]))
        return words
    if command == "doc.furnish.check":                  # (automation)
        if not d.get("checked"):
            return t("auto.data.furnish_check_none")
        words = t("auto.data.furnish_check", k=d["checked"], h=d.get("hard", 0), s=d.get("soft", 0))
        if d.get("throat") is not None:
            words += t("auto.data.furnish_throat", throat=_number(d["throat"], 2))
        return words
    if command == "doc.furnish.clear":                  # (automation)
        words = t("auto.data.furnish_cleared", n=d.get("objects", 0))
        if d.get("kept_changed"):
            words += t("auto.data.furnish_cleared_kept", n=d["kept_changed"])
        if d.get("kept_locked"):
            words += t("auto.data.furnish_cleared_locked", n=d["kept_locked"])
        return words
    if command == "doc.furnish.lock":                   # (0.682, automation)
        on = "lock" if d.get("locked", True) else "unlock"
        n = len(step_run.changed)
        words = t("auto.data." + on, n=n, names=", ".join(d.get("names") or ())) if n \
            else t("auto.data." + on + "_none")
        if d.get("already"):
            words += t("auto.data.lock_already", n=d["already"])
        if d.get("by_hand") and on == "lock":
            words += t("auto.data.lock_by_hand", n=d["by_hand"])
        return words
    if command == "concept.furnish":                    # (0.683, automation) the Concept's rooms, as a study
        if not d.get("studied"):
            return t("auto.data.study_none")
        words = t("auto.data.study", fit=d.get("fit", 0), unfit=d.get("unfit", 0))
        if d.get("without_programme"):
            words += t("auto.data.furnish_without", n=len(d["without_programme"]))
        return words
    if command in ("concept.finish", "concept.finish.survey"):     # (0.700, automation) the Concept's finishes
        totals = d.get("totals") or ()
        return t("auto.data.concept_finish", n=len(d.get("rooms") or ()),
                 floor=_number(sum(r["net"] for r in totals if r["role"] == "floor"), 1),
                 walls=_number(sum(r["net"] for r in totals if r["role"] not in ("floor", "ceiling")), 1))
    if command == "doc.finish.rooms":                 # (0.684, automation — AutoFinishing)
        if not d.get("rooms"):
            return t("auto.data.finish_none")
        words = t("auto.data.finish", n=d.get("coverings", 0), k=d.get("finished", 0), a=_number(d.get("area", 0.0)))
        if step_run.created or step_run.removed or step_run.changed:
            words += t("auto.data.finish_changes", c=d.get("new", 0), m=d.get("retiled", 0), r=d.get("taken", 0),
                       u=d.get("unchanged", 0))
        elif d.get("coverings") and not d.get("new"):
            words += t("auto.data.finish_same")
        if d.get("by_hand"):
            words += t("auto.data.finish_by_hand", n=d["by_hand"])
        if d.get("locked"):
            words += t("auto.data.finish_locked", n=d["locked"])
        if d.get("without_profile"):
            words += t("auto.data.finish_without", n=len(d["without_profile"]))
        if d.get("false_ceilings"):                     # (0.697)
            words += t("auto.data.finish_falses", n=d["false_ceilings"])
        if d.get("meets"):
            words += t("auto.data.finish_meets", n=d["meets"])
        return words
    if command == "doc.finish.elevations":              # (0.699)
        if not d.get("sheets") and not d.get("details") and not d.get("updated") and not d.get("removed"):
            return t("auto.data.finish_elevations_same")
        return t("auto.data.finish_elevations", n=len(d.get("sheets") or ()), k=len(d.get("details") or ()))
    if command == "doc.finish.tiling":                  # (0.698)
        return t("auto.data.tiling", n=d["compared"]) if d.get("compared") else t("auto.data.tiling_none")
    if command == "doc.finish.check":
        if not d.get("checked"):
            return t("auto.data.finish_check_none")
        return t("auto.data.finish_check", c=d.get("current", 0), s=d.get("stale", 0), u=d.get("unfinished", 0))
    if command == "doc.finish.quantities":
        if not d.get("counted"):
            return t("auto.data.finish_quantities_none")
        return t("auto.data.finish_quantities", a=_number(d.get("net", 0.0)), n=d.get("coverings", 0))
    if command == "doc.material.replace":              # (0.696)
        if d.get("nothing"):
            return t("auto.data.matswap_nothing", old=d.get("old_name", ""), new=d.get("new_name", ""))
        return t("auto.data.matswap", old=d.get("old_name", ""), new=d.get("new_name", ""),
                 coverings=d.get("coverings", 0), elements=d.get("elements", 0))
    if command == "doc.finish.clear":
        words = t("auto.data.finish_cleared", n=d.get("objects", 0))
        if d.get("kept_changed"):
            words += t("auto.data.finish_by_hand", n=d["kept_changed"])
        if d.get("kept_locked"):
            words += t("auto.data.finish_locked", n=d["kept_locked"])
        return words
    if command == "doc.finish.lock":
        on = "lock" if d.get("locked", True) else "unlock"
        n = len(step_run.changed)
        return t("auto.data.finish_" + on, n=n) if n else t("auto.data.finish_lock_none")
    return ""


TECHDOC = ("doc.details.", "doc.spec.", "doc.techdoc.",
           "doc.visual.",                               # (0.713: AutoVisualSchedule — its own words and lines too)
           "doc.mep.",                                  # (0.722: AutoMEP, the same)
           "doc.coord.")                                # (0.738: AutoCoordination, the same)


def techdoc_lines(step_run):
    """(0.701) What an AutoDetails or AutoSpecification step found or made, line by line (its own lines)."""
    if not step_run.command.startswith(TECHDOC):
        return []
    return list((step_run.data or {}).get("lines") or ())


def furnish_lines(step_run):
    """(0.677, automation) What AutoFurnishing did, room by room: what it placed with the figures it is judged
    by, what has no place and why; for a check, each thing found."""
    d, lines = step_run.data or {}, []
    if step_run.command == "doc.furnish.rooms":
        for room in d.get("rooms") or ():
            words = t("auto.data.furnish_room", room=room.get("name") or "?", programme=room["programme_name"],
                      placed=", ".join(room["placed"]) or t("auto.data.furnish_nothing"))
            if room.get("score") is not None and room.get("throat") is not None:
                words += t("auto.data.furnish_figures", throat=_number(room["throat"], 2),
                           free=_number(room.get("free_area") or 0.0, 1), score=_number(room["score"], 2))
            if (room.get("kitchen") or {}).get("triangle"):     # (0.680) sink — hob — fridge, their fronts' middles
                words += t("auto.data.furnish_triangle", m=_number(room["kitchen"]["triangle"], 2))
            lines.append(words)
            lines += ["    " + m["text"] for m in room["missing"] if m["role"] == "programme"]
            if room.get("locked"):                      # (0.682) what the architect locked: it stays
                lines.append("    " + t("auto.data.furnish_locked_room", names=", ".join(room["locked"])))
            if room.get("of", 0) > 1:                   # (0.681) its other arrangements, to choose from
                lines.append("    " + t("auto.data.furnish_alt", n=room["alternative"], of=room["of"])
                             + t("auto.data.furnish_alt_chosen" if room.get("chosen") else "auto.data.furnish_alt_best"))
                if len(d.get("rooms") or ()) <= OPTIONS_ROOMS:
                    lines += ["    " + option_words(o, o["n"] == room["alternative"]) for o in room["options"]]
    elif step_run.command == "doc.furnish.check":
        lines += [i["text"] for i in (d.get("issues") or ())[:12]]
    elif step_run.command == "concept.furnish":         # (0.683) the study, room by room
        for room in d.get("rooms") or ():
            if room["fits"]:
                lines.append(t("auto.data.study_room_fits", room=room["name"], programme=room["programme_name"],
                               n=room["pieces"], throat=_number(room.get("throat") or 0.0, 2)))
            else:
                lines.append(t("auto.data.study_room_unfit", room=room["name"], programme=room["programme_name"],
                               what=", ".join(room["unfit"])))
                lines += ["    " + text for text in room["missing"][:3]]
    elif step_run.command in ("concept.finish", "concept.finish.survey"):     # (0.700) room by room
        for room in d.get("rooms") or ():
            if not room.get("gone"):
                lines.append(t("auto.data.concept_finish_room", room=room["name"], profile=room["profile_name"],
                               floor=_number((room.get("floor") or {}).get("area", 0.0), 2),
                               walls=_number(room["walls"], 2)))
    elif step_run.command == "concept.finish.to_bim":
        for room in d.get("rooms") or ():
            lines.append(t("auto.data.concept_finish_bim", room=room["name"],
                           floor_model=_number(room["floor_model"], 2), floor_estimate=_number(room["floor_estimate"], 2),
                           walls_model=_number(room["walls_model"], 2), walls_estimate=_number(room["walls_estimate"], 2),
                           far=t("auto.data.concept_finish_far") if room["differs"] else ""))
    return lines


def structure_words(step_run):
    """(0.691, automation) What an AutoStructure step says of itself in a few words."""
    d, command = step_run.data or {}, step_run.command
    if command == "doc.structure.generate":
        words = t("auto.data.struct", columns=d.get("columns", 0), beams=d.get("beams", 0),
                  slabs=d.get("slabs", 0), storeys=len(d.get("storeys") or ()))
        made = d.get("made_columns", 0) + d.get("made_beams", 0) + d.get("made_slabs", 0)
        taken = d.get("taken", 0)
        if "would_change" in d:
            words += t("auto.data.struct_would", made=made, taken=taken, kept=d.get("kept", 0)) \
                if d["would_change"] else t("auto.data.struct_same")
        elif not made and not taken:
            words += t("auto.data.struct_same")
        else:
            words += t("auto.data.struct_changed", made=made, taken=taken, kept=d.get("kept", 0))
        if d.get("errors") or d.get("warnings"):
            words += t("auto.data.struct_issues", e=d.get("errors", 0), w=d.get("warnings", 0))
        return words
    if command == "doc.structure.analyse":
        return t("auto.data.struct_analysed", storeys=len(d.get("storeys") or ()),
                 walls=sum(s["walls"] for s in d.get("storeys") or ()))
    if command == "doc.structure.strategy":
        return t("auto.data.struct_strategy", intent=d.get("intent_name", ""), context=d.get("context_name", ""),
                 span=_number(d.get("span", 0.0), 2), column=d.get("column_name", ""), beam=d.get("beam_name", ""),
                 slab=d.get("slab_name", ""), slabs=d.get("slabs_name", ""))
    if command == "doc.structure.check":
        state = d.get("state_of_model", "none")
        words = t("auto.data.struct_check_" + state,
                  made=d.get("made_columns", 0) + d.get("made_beams", 0) + d.get("made_slabs", 0),
                  taken=d.get("taken", 0))
        if d.get("errors") or d.get("warnings"):
            words += t("auto.data.struct_issues", e=d.get("errors", 0), w=d.get("warnings", 0))
        return words
    if command == "doc.structure.continuity":
        return t("auto.data.struct_continuity", columns=d.get("columns", 0), planted=d.get("planted", 0),
                 offset=d.get("offset", 0), on_beam=d.get("on_beam", 0))
    if command == "doc.structure.zone":
        if not step_run.changed:
            return t("auto.data.struct_zone_same")
        return t("auto.data.struct_zone." + d.get("kind", "forbidden"), n=len(step_run.changed),
                 names=", ".join(d.get("names") or ()))
    if command == "doc.structure.lock":
        words = t("auto.data.struct_locked" if d.get("locked") else "auto.data.struct_unlocked",
                  n=len(step_run.changed))
        if d.get("by_hand"):
            words += t("auto.data.struct_lock_by_hand", n=d["by_hand"])
        return words
    if command == "doc.structure.clear":
        words = t("auto.data.struct_cleared", n=d.get("objects", 0))
        if d.get("kept_locked") or d.get("kept_changed"):
            words += t("auto.data.struct_cleared_kept", locked=d.get("kept_locked", 0),
                       changed=d.get("kept_changed", 0))
        return words
    return ""


STRUCTURE_ISSUES = 14           # the things found a step shows (the rest counted)


def structure_lines(step_run):
    """(0.691, automation) What AutoStructure did or found, line by line: the strategy, each storey, what does not
    fit (errors first), the state of validation and the data that is missing."""
    d, command, lines = step_run.data or {}, step_run.command, []
    strategy = d.get("strategy") if isinstance(d.get("strategy"), dict) else (
        d if command == "doc.structure.strategy" else None)
    if command in ("doc.structure.generate", "doc.structure.check"):
        lines.append(t("auto.data.struct_strategy", intent=strategy["intent_name"], context=strategy["context_name"],
                       span=_number(strategy["span"], 2), column=strategy["column_name"],
                       beam=strategy["beam_name"], slab=strategy.get("slab_name", ""),
                       slabs=strategy.get("slabs_name", "")))
        for storey in d.get("storeys") or ():
            lines.append(t("auto.data.struct_storey", name=storey["name"], columns=storey["columns"],
                           beams=storey["beams"], lines=storey["lines"], inner=storey["inner_lines"],
                           widest=_number(storey["widest"], 2), slabs=storey.get("slabs", 0),
                           area=_number(storey.get("slab_area", 0.0), 2)))
        if d.get("openings"):                               # (0.694) the stairs and shafts the slabs are opened for
            lines.append(t("auto.data.struct_openings", what="; ".join(
                t("struct.opening.over", name=o["name"] or "?", storey=o["storey_name"]) for o in d["openings"])))
        if d.get("slabs_standing"):                         # (0.693)
            lines.append(t("auto.data.struct_slabs_standing", n=d["slabs_standing"]))
        if d.get("stacks"):
            lines.append(t("auto.data.struct_stacks", continuous=d["continuous"], stacks=d["stacks"]))
        if d.get("transfers"):                              # (0.692)
            lines.append(t("auto.data.struct_transfers", n=d["transfers"]))
        standing = d.get("standing") or {}
        if any(standing.values()):
            lines.append(t("auto.data.struct_standing", **standing))
        if d.get("unread"):
            lines.append(t("auto.data.struct_unread", n=d["unread"]))
        issues = d.get("issues") or ()
        lines += [i["text"] for i in issues[:STRUCTURE_ISSUES]]
        if len(issues) + d.get("more", 0) > STRUCTURE_ISSUES:
            lines.append(t("auto.data.struct_more", n=len(issues) + d.get("more", 0) - STRUCTURE_ISSUES))
    elif command == "doc.structure.analyse":
        for storey in d.get("storeys") or ():
            lines.append(t("auto.data.struct_read", name=storey["name"], level=_number(storey["level"], 2),
                           height=_number(storey["height"], 2), walls=storey["walls"], external=storey["external"],
                           inner=storey["inner"], loose=storey["loose"], places=storey["places"],
                           openings=storey["openings"]))
            if storey["clear"]:
                lines.append(t("auto.data.struct_read_clear", what=", ".join(storey["clear"])))
            lines.append(t("auto.data.struct_read_bays", lines=storey["lines"], bays=storey["bays"],
                           widest=_number(storey["widest"], 2), over=storey["over"]))
            if storey.get("through"):                       # (0.694)
                lines.append(t("auto.data.struct_read_through", what=", ".join(storey["through"])))
        standing = d.get("standing") or {}
        if any(standing.values()):
            lines.append(t("auto.data.struct_standing", **standing))
        if d.get("unread"):
            lines.append(t("auto.data.struct_unread", n=d["unread"]))
    elif command == "doc.structure.continuity":
        lines += [i["text"] for i in (d.get("issues") or ())[:STRUCTURE_ISSUES]]
    if strategy is not None:
        lines += strategy.get("notes") or []
        if command != "doc.structure.strategy":
            lines.append(t("auto.data.struct_state", state=strategy["state_name"]))
        lines += [t("auto.data.struct_missing", what=need) for need in strategy.get("needs") or ()]
    return lines


def finish_lines(step_run):
    """(0.684, automation) What AutoFinishing did, room by room: each surface's finish and area, each equipment zone
    with the rule it comes from; for a check, each thing found; for the quantities, each finish."""
    d, lines = step_run.data or {}, []
    if step_run.command == "doc.finish.rooms":
        for room in d.get("rooms") or ():
            lines.append(t("auto.data.finish_room", room=room.get("name") or "?", profile=room["profile_name"]))
            for a in room["areas"]:
                if a["role"] == "zone":
                    continue
                role = t("finish.role." + a["role"])
                if a["role"] == "skirting" and a.get("length"):
                    lines.append("    " + t("auto.data.finish_area_length", role=role, finish=a["finish_name"],
                                            length=_number(a["length"], 2)))
                else:
                    lines.append("    " + t("auto.data.finish_area", role=role, finish=a["finish_name"],
                                            net=_number(a["net"], 2)))
            seen = set()
            for z in room["zones"]:
                if z["role"] != "zone":
                    continue
                key = (z["why"], z["finish_name"], z["z0"], z["z1"], tuple(z["sources"]))
                if key in seen:
                    continue
                seen.add(key)
                lines.append("    " + t("auto.data.finish_zone", why=z["why"], finish=z["finish_name"],
                                        z0=_number(z["z0"], 2), z1=_number(z["z1"], 2),
                                        what=", ".join(z["sources"]) or "?"))
            if "no_equipment" in room.get("notes", ()):
                lines.append("    " + t("auto.data.finish_no_equipment"))
            for note in ("use_unknown", "coat_of_walls", "render_laid"):        # (0.685)
                if note in room.get("notes", ()):
                    lines.append("    " + t("auto.data.finish_" + note))
            for layer in room.get("layers") or ():     # (0.689) what goes under the finishes, said as specified
                lines.append("    " + t("auto.data.finish_layers_spec", name=layer["name"], material=layer["material_name"],
                               mm=_number(layer["thickness"] * 1000.0, 1), where=" e ".join(layer["where"]),
                               area=_number(layer["area"], 2)))
            if room.get("open_sides"):
                lines.append("    " + t("auto.data.finish_open_sides", n=room["open_sides"]))
            false = room.get("false_ceiling")           # (0.697) its false ceiling, and what it meets
            if false:
                lines.append(t("auto.data.finish_false", name=false["name"], h=_number(false["height"], 2),
                               area=_number(false["area"], 2), plenum=_number(false["plenum"], 2),
                               state=t("auto.data.finish_false_state_" + false["state"])))
                lines.append(t("auto.data.finish_false_support"))
            lines += ["    " + m["text"] for m in room.get("meets") or ()]
            tiling = room.get("tiling")                 # (0.698) where the tiles start, as a priority chose
            if tiling:
                if tiling.get("floor"):
                    lines.append(t("auto.data.finish_tiling", name=tiling["name"],
                                   **tiling_words(tiling["floor"])))
                if tiling.get("walls"):
                    lines.append(t("auto.data.finish_tiling_walls", n=tiling["walls"], k=tiling["walls_aligned"]))
                if tiling.get("not_met"):
                    lines.append(t("auto.data.finish_tiling_not_met", n=tiling["not_met"]))
                if "layout_fallback" in room.get("notes", ()):
                    lines.append(t("auto.data.finish_layout_fallback"))
            accent = room.get("accent")                 # (0.700) its accent wall
            if accent and accent.get("walls"):
                lines.append(t("auto.data.finish_accent", name=accent["finish_name"], n=accent["walls"],
                               area=_number(accent["area"], 2)))
            elif accent:
                lines.append(t("auto.data.finish_accent_none"))
    elif step_run.command == "doc.finish.elevations":       # (0.699) each room's walls
        for name, letters in sorted((d.get("rooms") or {}).items()):
            lines.append(t("auto.data.finish_elevations_room", room=name, letters=", ".join(letters)))
        if d.get("updated") or d.get("removed"):
            lines.append(t("auto.data.finish_elevations_updated", n=len(d.get("updated") or ()),
                           k=len(d.get("removed") or ())))
    elif step_run.command == "doc.finish.tiling":           # (0.698) the alternatives side by side
        for room in d.get("rooms") or ():
            lines.append(t("auto.data.tiling_room", room=room.get("name") or "?", finish=room["finish_name"]))
            for row in room["options"]:
                words = tiling_words(row)
                extra = words.pop("aligned")
                if row.get("restriction_met") is False:
                    extra += t("auto.data.tiling_not_met")
                lines.append(t("auto.data.tiling_row", name=row["name"], extra=extra, **words))
    elif step_run.command == "doc.finish.check":
        lines += [i["text"] for i in (d.get("issues") or ())[:12]]
    elif step_run.command == "doc.finish.quantities":
        for row in d.get("totals") or ():
            if row["seamless"]:
                if row.get("consumption"):              # (0.695: by the yield of its sheet)
                    words = t("auto.data.finish_q_seamless_known", finish=row["finish_name"],
                              net=_number(row["net"], 2), **_used(row["consumption"]))
                else:
                    words = t("auto.data.finish_q_seamless", finish=row["finish_name"], net=_number(row["net"], 2))
                lines.append(words + _cost_words(row))
                continue
            words = t("auto.data.finish_q_row", finish=row["finish_name"], net=_number(row["net"], 2),
                      gross=_number(row["gross"], 2), buy=_number(row["buy"] or 0.0, 2), pieces=row["pieces"] or 0,
                      cut=row["cut"] or 0)
            if row.get("length"):
                words += t("auto.data.finish_q_length", length=_number(row["length"], 2))
            lines.append(words + _cost_words(row))
        for row in d.get("layers") or ():                # (0.689) the layers under them
            words = t("auto.data.finish_layer_total", name=row["material_name"],
                      mm=_number(row["thickness"] * 1000.0, 1), area=_number(row["area"], 2))
            if row.get("consumption"):
                words += t("auto.data.finish_q_used", **_used(row["consumption"]))
            lines.append(words + _cost_words(row))
        for row in d.get("ceilings") or ():             # (0.697) the false ceilings
            words = t("auto.data.finish_q_ceiling", finish=row["finish_name"], material=row["material_name"],
                      area=_number(row["area"], 2), perimeter=_number(row["perimeter"], 2))
            if row.get("pieces") is not None:
                words += t("auto.data.finish_q_ceiling_tiles", pieces=row["pieces"], cut=row["cut"],
                           buy=_number(row["buy"], 2))
            lines.append(words + _cost_words(row))
        if "generic_figures" in (d.get("notes") or ()):
            lines.append(t("auto.data.finish_q_generic"))
        if d.get("cost") is not None:                   # (0.695) the estimated cost, from the sheets' prices
            lines.append(t("auto.data.finish_q_cost_total", cost=_number(d["cost"], 2), n=d["cost_rows"],
                           missing=len(d.get("unpriced") or ())))
    elif step_run.command == "doc.material.replace":        # (0.696) what follows from it
        lines += matswap_lines(d)
    elif step_run.command == "doc.finish.plans":            # (0.690) the sheets made, and the codes
        if d.get("sheets"):
            lines.append(t("auto.data.finish_plans", n=len(d["sheets"]), names=", ".join(d["sheets"])))
        else:
            lines.append(t("auto.data.finish_plans_same", n=len(d.get("storeys") or ())))
        for row in d.get("codes") or ():
            lines.append(t("auto.data.finish_plans_codes", code=row["code"], finish=row["finish_name"],
                           rooms=", ".join(row["rooms"])))
    return lines


def tiling_words(c):
    """(0.698) A layout's figures, written for the texts: whole, cut, narrowest, buy, waste, aligned (what it is
    aligned with, symmetric, a whole row at the door)."""
    aligned = ""
    for kind in ("porta", "equipamento"):
        if (c.get("aligned") or {}).get(kind):
            aligned += t("auto.data.tiling_aligned_" + kind, n=c["aligned"][kind])
    if c.get("sill"):
        aligned += t("auto.data.tiling_sill")
    if c.get("symmetry") is not None and c["symmetry"] < 0.001:
        aligned += t("auto.data.tiling_symmetric")
    narrowest = t("auto.data.tiling_no_cut") if c.get("narrowest") is None else _number(c["narrowest"], 3) + " m"
    return {"whole": c["whole"], "cut": c["cut"], "narrowest": narrowest, "buy": _number(c["buy"], 2),
            "waste": _number(c["waste"], 2), "aligned": aligned}


def matswap_lines(d):
    """(0.696) A material replaced: what follows from it, in words."""
    lines = []
    if d.get("remembered"):
        key = "auto.data.matswap_remembered_all" if d.get("where") == "all" else "auto.data.matswap_remembered"
        lines.append(t(key, old=d.get("old_name", ""), new=d.get("new_name", "")))
    for note in d.get("notes") or ():
        lines.append(t("auto.data.matswap_" + note, new=d.get("new_name", "")))
    return lines


def _used(consumption):
    """(0.695) A product consumed, as the words take it."""
    unit = consumption["unit"]
    return {"amount": _number(consumption["amount"], 2), "unit": "l" if unit == "l" else "kg",
            "coats": consumption["coats"]}


def _cost_words(row):
    """(0.695) «; custo estimado …» or «; sem preço» — what the sheet of its material says of its cost."""
    cost = row.get("cost") or {}
    if cost.get("cost") is not None:
        return t("auto.data.finish_q_cost", cost=_number(cost["cost"], 2), amount=_number(cost["amount"], 2),
                 unit=t("matsheet.unit." + cost["unit"]))
    return t("auto.data.finish_q_cost_missing_" + (cost.get("missing") or "price"))


def finish_import_words(path):
    """(0.686) A profiles file taken into the suite, in words: what was taken; or why nothing was (each error where
    it is in the file)."""
    from ..core.finish import library as fl
    try:
        took = fl.import_file(path)
    except fl.ProfilesError as exc:
        errors = exc.errors
        lines = [t("finish.profiles.refused", n=len(errors))] + ["  · " + e for e in errors[:40]]
        if len(errors) > 40:
            lines.append("  …")
        return "\n".join(lines)
    except OSError as exc:
        return t("finish.profiles.not_read", why=str(exc))
    lines = [t("finish.profiles.taken", n=len(took["profiles"]), k=len(took["finishes"]))]
    profiles = fl.all_profiles()
    for key in took["profiles"]:
        p = profiles.get(key)
        if p is not None:
            lines.append("  · {} — {}".format(p.names[0 if lang() == "pt" else 1], ", ".join(p.uses) or "?"))
    return "\n".join(lines)


def option_words(option, current):
    """(0.681) One of a room's arrangements in a line: where its pieces stand, what it leaves out, its score."""
    where = "; ".join("{}: {}".format(w["name"], w["at"]) for w in option["where"][:OPTION_PIECES])
    if option.get("left_out"):
        where += t("auto.data.furnish_option_out", what=", ".join(option["left_out"]))
    return t("auto.data.furnish_option", mark="▸" if current else " ", n=option["n"], where=where,
             score=_number(option["score"], 2))


def alternative_rooms(run):
    """(0.681) The rooms a run furnished that have more than one arrangement: [(room GlobalId, name, n, of)]."""
    out = []
    if run is not None and run.state == "done":
        for s in run.steps:
            if s.state == "done" and s.command == "doc.furnish.rooms":
                out += [(r["room"], r.get("name") or "?", r["alternative"], r["of"])
                        for r in (s.data or {}).get("rooms") or () if r.get("of", 0) > 1]
    return out


def lock_icon(colour, size=16):
    """(0.682) A padlock drawn in a colour of the theme's."""
    pixmap = QtGui.QPixmap(size, size)
    pixmap.fill(QtCore.Qt.GlobalColor.transparent)
    painter = QtGui.QPainter(pixmap)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    u = size / 16.0
    painter.setPen(QtGui.QPen(colour, 1.7 * u))
    painter.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    painter.drawArc(QtCore.QRectF(4.8 * u, 1.8 * u, 6.4 * u, 9.0 * u), 0, 180 * 16)     # (its shackle)
    painter.setPen(QtCore.Qt.PenStyle.NoPen)
    painter.setBrush(colour)
    painter.drawRoundedRect(QtCore.QRectF(3.0 * u, 7.2 * u, 10.0 * u, 7.3 * u), 1.5 * u, 1.5 * u)
    painter.end()
    return QtGui.QIcon(pixmap)


def command_name(command_id):
    spec = commands.get(command_id)
    if spec is None:
        return command_id
    return spec.name[0 if lang() == "pt" else 1] or spec.name[0] or command_id


def run_words(run, flow):
    """A run said in words: the first line what happened, then a line for each step."""
    seconds = _number(run.ms / 1000.0, 1 if run.ms >= 1000.0 else 2)
    created, changed, removed = (run.total(k) for k in ("created", "changed", "removed"))
    if run.state == "trial":
        head = t("auto.result.trial", c=created, m=changed, r=removed)
    elif run.state == "done":
        head = t("auto.result.done", s=seconds, c=created, m=changed, r=removed) if run.undo_steps \
            else t("auto.result.nothing", s=seconds)
    elif run.state == "cancelled":
        head = t("auto.result.cancelled")
    elif run.state == "invalid":
        head = t("auto.result.invalid", why=run.message)
    else:
        head = t("auto.result.failed", why=run.message)
    lines = [head]
    ran = {s.command for s in run.steps if s.state == "done"}
    for s in run.steps:
        step = flow.step(s.id)
        name = (step.label if step is not None and step.label else "") or command_name(s.command)
        if s.state == "left_out" and s.command in ran:      # (0.677: automation — the twin of a step that ran, for
            continue                                        # another «Onde»: nothing to say of it)
        if s.state == "done":
            lines.append(t("auto.step.done", name=name, what=step_words(s)))
        elif s.state in ("skipped", "failed"):
            lines.append(t("auto.step." + s.state, name=name, why=s.message or s.error))
        elif s.state in ("left_out", "external"):
            lines.append(t("auto.step." + s.state, name=name))
        elif run.state in ("done", "trial"):
            lines.append(t("auto.step.not_run", name=name))
    if run.state == "done":                             # (the Verifier's first failures, said)
        for s in run.steps:
            for text in (s.data or {}).get("failures", ())[:5] if s.command == "doc.check.run" else ():
                lines.append("    · " + text)
    if run.state in ("done", "trial"):                  # (0.677: automation — the furniture, room by room)
        for s in run.steps:
            lines += ["    · " + text for text in furnish_lines(s) + finish_lines(s) + structure_lines(s)
                      + techdoc_lines(s)]
    return "\n".join(lines)


class _Described(QtWidgets.QScrollArea):
    """(0.682) A wrapped text that asks for its own height, gives it up when the column is short (two lines at
    least) and is scrolled then."""

    def __init__(self, label):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Maximum)
        self.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.viewport().setAutoFillBackground(False)
        label.setAutoFillBackground(False)
        self.setWidget(label)

    def _whole(self):
        width = self.viewport().width() if self.viewport().width() > 40 else 250
        return max(self.widget().heightForWidth(width), 0)

    def sizeHint(self):
        return QtCore.QSize(120, self._whole())

    def minimumSizeHint(self):
        return QtCore.QSize(40, min(self._whole(), 2 * self.fontMetrics().lineSpacing() + 2))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.updateGeometry()                       # (another width: the text wraps into another height)


FIELDS_SHOWN = 5                # (0.693) the fields a short column shows at least: the rest are scrolled


class _Fields(QtWidgets.QScrollArea):
    """(0.693) The fields of an automation: all of them where the column has the room; in a short one the first
    FIELDS_SHOWN, the rest scrolled — the seven of «Gerar a estrutura automática» made a 740 px window grow."""

    def __init__(self, host):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Maximum)
        self.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.viewport().setAutoFillBackground(False)
        host.setAutoFillBackground(False)
        self.setWidget(host)

    def _whole(self):
        form = self.widget().layout()
        width = self.viewport().width() if self.viewport().width() > 40 else 250
        tall = form.heightForWidth(width) if form.hasHeightForWidth() else -1
        return max(tall if tall > 0 else form.sizeHint().height(), 0)

    def sizeHint(self):
        return QtCore.QSize(120, self._whole())

    def minimumSizeHint(self):
        # (what the fields asked for before they were scrolled — their rows not wrapped —, so that no panel
        # asks for more room than it did; wrapped in a narrow column, they are scrolled)
        form = self.widget().layout()
        least, rows = max(form.minimumSize().height(), 0), form.rowCount()
        return QtCore.QSize(40, least if rows <= FIELDS_SHOWN else least * FIELDS_SHOWN // rows)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.updateGeometry()                       # (another width: long rows wrap into another height)

    def eventFilter(self, watched, event):
        # (its fields laid out again — others, or shown at last: the column is told, which a scroll area does not do)
        if watched is self.widget() and event.type() == QtCore.QEvent.Type.LayoutRequest:
            self.updateGeometry()
        return super().eventFilter(watched, event)


class AutomationPanel(QtWidgets.QDockWidget):
    def __init__(self, parent):
        super().__init__(t("auto.title"), parent)
        self.setObjectName("automation_panel")
        self.doc = lambda: None                 # () -> the document
        self.context = lambda: {}               # () -> where a flow runs (model/automation.context_of)
        self.message = lambda text, warning=False: None
        self.after_run = lambda run: None       # (run): the window's own refreshing after a run
        self.show_progress = True               # (the tests turn the progress window off)
        self.last_run = None
        self._alt = None                        # (0.681) (flow key, its inputs) of the run whose rooms have alternatives
        self._flows = {}                        # key -> Flow, as listed
        self._editors = {}                      # input name -> () -> its value
        self._setting_profile = False
        page = QtWidgets.QWidget()
        column = QtWidgets.QVBoxLayout(page)
        column.setContentsMargins(4, 4, 4, 4)
        column.setSpacing(4)
        row = QtWidgets.QHBoxLayout()
        self.profile_label = QtWidgets.QLabel(t("auto.profile"))
        row.addWidget(self.profile_label)
        self.profile = QtWidgets.QComboBox()
        self.profile.setObjectName("automation_profile")
        self.profile.setMinimumWidth(40)
        self.profile.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.profile.setToolTip(t("auto.profile_tip"))
        self.profile.currentIndexChanged.connect(lambda _k: self._profile_chosen())
        row.addWidget(self.profile, 1)
        column.addLayout(row)
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText(t("auto.search"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _t: self._filter())
        column.addWidget(self.search)
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setObjectName("automation_tree")
        self.tree.setHeaderHidden(True)
        self.tree.setMinimumWidth(120)
        self.tree.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tree.setTextElideMode(QtCore.Qt.TextElideMode.ElideRight)
        self.tree.currentItemChanged.connect(lambda _a, _b: self._show_chosen())
        self.tree.itemDoubleClicked.connect(lambda item, _c: self.run_chosen() if item.data(0, KEY) else None)
        self.tree.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._menu)
        column.addWidget(self.tree, 3)
        self.name_label = QtWidgets.QLabel()
        self.name_label.setObjectName("automation_name")
        self.name_label.setWordWrap(True)
        column.addWidget(self.name_label)
        self.about = QtWidgets.QLabel()
        self.about.setWordWrap(True)
        self.about.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.about.setAlignment(QtCore.Qt.AlignmentFlag.AlignTop | QtCore.Qt.AlignmentFlag.AlignLeft)
        # (0.682) a long description takes the room there is and is scrolled: as a label in the column it took its
        # whole height and the fields under it were squeezed flat (the five of «Mobilar», in a 740 px window)
        self.about_area = _Described(self.about)
        self.about_area.setObjectName("automation_about")
        column.addWidget(self.about_area)
        self.center_button = QtWidgets.QPushButton(t("mep.ce.open"))       # (0.726: with AutoMEP's automations)
        self.center_button.setObjectName("automation_mep_center")
        self.center_button.setToolTip(t("mep.ce.tip.open"))
        self.center_button.setMinimumWidth(40)
        self.center_button.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)
        self.center_button.clicked.connect(lambda _on=False: self.show_foot_panel())
        self.center_button.setVisible(False)
        column.addWidget(self.center_button)
        self.steps_label = QtWidgets.QLabel()
        self.steps_label.setWordWrap(True)
        column.addWidget(self.steps_label)
        self.inputs_host = QtWidgets.QWidget()
        self.inputs = QtWidgets.QFormLayout(self.inputs_host)
        self.inputs.setContentsMargins(0, 0, 0, 0)
        self.inputs.setRowWrapPolicy(QtWidgets.QFormLayout.RowWrapPolicy.WrapLongRows)
        self.inputs_area = _Fields(self.inputs_host)        # (0.693: scrolled when they are many, in a short column)
        self.inputs_area.setObjectName("automation_fields")
        column.addWidget(self.inputs_area)
        self.where = QtWidgets.QLabel()
        self.where.setWordWrap(True)
        column.addWidget(self.where)
        buttons = QtWidgets.QGridLayout()
        self.trial_button = QtWidgets.QPushButton(t("auto.trial"))
        self.trial_button.setObjectName("automation_trial")
        self.trial_button.setToolTip(t("auto.tip.trial"))
        self.trial_button.clicked.connect(lambda: self.run_chosen(trial=True))
        self.run_button = QtWidgets.QPushButton(t("auto.run"))
        self.run_button.setObjectName("automation_run")
        self.run_button.setToolTip(t("auto.tip.run"))
        self.run_button.setDefault(True)
        self.run_button.clicked.connect(lambda: self.run_chosen())
        self.favorite_button = QtWidgets.QPushButton(t("auto.favorite"))
        self.favorite_button.setObjectName("automation_favorite")
        self.favorite_button.setCheckable(True)
        self.favorite_button.setToolTip(t("auto.tip.favorite"))
        self.favorite_button.clicked.connect(lambda on: self.set_favorite(on))
        self.more_button = QtWidgets.QPushButton(t("auto.more"))
        self.more_button.setObjectName("automation_more")
        self.more_button.setToolTip(t("auto.tip.more"))
        more = QtWidgets.QMenu(self.more_button)
        self.act_duplicate = more.addAction(t("auto.duplicate"), self.duplicate_chosen)
        self.act_rename = more.addAction(t("auto.rename"), self.rename_chosen)
        self.act_delete = more.addAction(t("auto.delete"), self.delete_chosen)
        more.addSeparator()
        self.act_import = more.addAction(t("auto.import"), self.import_file)
        self.act_export = more.addAction(t("auto.export"), self.export_chosen)
        more.addSeparator()                                 # (0.686) the architect's finish profiles
        self.act_finish_form = more.addAction(t("finish.profiles.export"), self.export_finish_form)
        self.act_finish_reset = more.addAction(t("finish.profiles.reset"), self.reset_finish_profiles)
        more.addSeparator()                                 # (0.701) the written documents to files: not an
        self.act_techdoc_export = more.addAction(           # automation of origin (those never write files)
            t("techdoc.export_menu"), self.export_techdoc)
        self.act_book_export = more.addAction(              # (0.706)
            t("techdoc.export_book_menu"), lambda: self.export_techdoc(key="caderno_encargos"))
        self.act_visual_export = more.addAction(            # (0.713: AutoVisualSchedule's maps to files)
            t("vis.export_menu"), lambda: self.export_visual())
        more.addSeparator()
        self.act_history = more.addAction(t("auto.history"), self.show_history)
        self.more_button.setMenu(more)
        buttons.addWidget(self.trial_button, 0, 0)
        buttons.addWidget(self.run_button, 0, 1)
        buttons.addWidget(self.favorite_button, 1, 0)
        buttons.addWidget(self.more_button, 1, 1)
        for b in (self.trial_button, self.run_button, self.favorite_button, self.more_button):
            b.setMinimumWidth(40)
            b.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Fixed)
        column.addLayout(buttons)
        # (0.681) the other arrangements of a room just furnished: its room, the one before, the one after, the best
        self.alt_host = QtWidgets.QWidget()
        self.alt_host.setObjectName("automation_alternatives")
        alt = QtWidgets.QHBoxLayout(self.alt_host)
        alt.setContentsMargins(0, 0, 0, 0)
        alt.setSpacing(4)
        self.alt_label = QtWidgets.QLabel(t("auto.alt"))
        alt.addWidget(self.alt_label)
        self.alt_room = QtWidgets.QComboBox()
        self.alt_room.setObjectName("automation_alt_room")
        self.alt_room.setMinimumWidth(40)
        self.alt_room.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.alt_room.setToolTip(t("auto.alt.tip.room"))
        alt.addWidget(self.alt_room, 1)
        self.alt_buttons = {}
        self.alt_count = QtWidgets.QLabel()             # («2 de 3», between the arrows)
        self.alt_count.setObjectName("automation_alt_count")
        for how, text in (("previous", "◀"), ("next", "▶")):
            b = QtWidgets.QToolButton()
            b.setObjectName("automation_alt_" + how)
            b.setText(text)
            b.setToolTip(t("auto.alt.tip." + how))
            b.clicked.connect(lambda _on=False, how=how: self.other_alternative(how))
            alt.addWidget(b)
            self.alt_buttons[how] = b
            if how == "previous":
                alt.addWidget(self.alt_count)
        self.alt_lock = QtWidgets.QToolButton()         # (0.682) the pieces selected locked where they are
        self.alt_lock.setObjectName("automation_alt_lock")
        self.alt_lock.setToolTip(t("auto.alt.tip.lock"))
        self.alt_lock.clicked.connect(lambda _on=False: self.lock_selection())
        alt.addWidget(self.alt_lock)
        self.alt_room.currentIndexChanged.connect(lambda _k: self._show_alt_count())
        self.alt_host.setFixedHeight(ALT_ROW - column.spacing())
        self.alt_host.setVisible(False)
        column.addWidget(self.alt_host)
        self.result = QtWidgets.QPlainTextEdit()
        self.result.setObjectName("automation_result")
        self.result.setReadOnly(True)
        self.result.setMinimumWidth(40)
        self.result.setMinimumHeight(RESULT_LEAST)
        self.result.setLineWrapMode(QtWidgets.QPlainTextEdit.LineWrapMode.WidgetWidth)
        column.addWidget(self.result, 2)
        self.folder_label = QtWidgets.QLabel(t("auto.folder"))
        self.folder_label.setWordWrap(True)
        self.folder_label.setToolTip(library.folder())
        column.addWidget(self.folder_label)
        self.setWidget(page)
        self.visibilityChanged.connect(lambda shown: self.reload() if shown else None)
        self.restyle()
        self.watch()

    def restyle(self):
        muted = "color: %s;" % theme.qcolor(theme.C["muted"]).name()
        for label in (self.steps_label, self.where, self.folder_label, self.profile_label, self.alt_label):
            label.setStyleSheet(muted)
        self.name_label.setStyleSheet("font-weight: 600;")
        self.alt_lock.setIcon(lock_icon(theme.qcolor(theme.C["text"])))

    # ---- the list
    def reload(self, keep=None):
        """The library read again and listed: the favourites, then each group that has something."""
        keep = keep or self.current()
        self._flows = {library.key_of(f): f for f in library.listing(lang())}
        self.tree.blockSignals(True)
        self.tree.clear()
        favourites = [k for k in library.favorites() if k in self._flows]
        chosen = None

        def add(parent, key):
            flow = self._flows[key]
            item = QtWidgets.QTreeWidgetItem(parent, [flow.name])
            item.setData(0, KEY, key)
            tip = flow.description or flow.name
            item.setToolTip(0, "{}\n\n{}".format(tip, t("auto.native_tip" if flow.native else "auto.mine_tip")))
            if not flow.native:
                font = item.font(0)
                font.setItalic(True)
                item.setFont(0, font)
            return item

        if favourites:
            group = QtWidgets.QTreeWidgetItem(self.tree, [t("auto.group.favorites")])
            for key in favourites:
                item = add(group, key)
                if key == keep and chosen is None:
                    chosen = item
        for category in flows.CATEGORIES:
            keys = [k for k, f in self._flows.items() if f.category == category]
            if not keys:
                continue
            group = QtWidgets.QTreeWidgetItem(self.tree, [t("auto.group." + category)])
            for key in keys:
                item = add(group, key)
                if key == keep and chosen is None:
                    chosen = item
        self.tree.expandAll()
        for k in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(k)
            font = top.font(0)
            font.setBold(True)
            top.setFont(0, font)
            top.setFlags(top.flags() & ~QtCore.Qt.ItemFlag.ItemIsSelectable)
        self.tree.blockSignals(False)
        if chosen is None and self.tree.topLevelItemCount():
            chosen = self.tree.topLevelItem(0).child(0)
        if chosen is not None:
            self.tree.setCurrentItem(chosen)
        self._fill_profiles()
        self._filter()
        self._show_chosen()

    def _filter(self):
        text = self.search.text().strip().lower()
        for k in range(self.tree.topLevelItemCount()):
            top, any_shown = self.tree.topLevelItem(k), False
            for j in range(top.childCount()):
                item = top.child(j)
                flow = self._flows.get(item.data(0, KEY))
                hide = bool(text) and flow is not None and text not in flow.name.lower() \
                    and text not in flow.description.lower()
                item.setHidden(hide)
                any_shown = any_shown or not hide
            top.setHidden(not any_shown)

    def current(self):
        item = self.tree.currentItem()
        return item.data(0, KEY) if item is not None else None

    def choose(self, key):
        """The automation of a key chosen in the list (the first place it is listed). True when it is there."""
        for k in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(k)
            for j in range(top.childCount()):
                if top.child(j).data(0, KEY) == key:
                    self.tree.setCurrentItem(top.child(j))
                    return True
        return False

    def keys(self):
        """The keys listed, in order, each once."""
        out = []
        for k in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(k)
            for j in range(top.childCount()):
                key = top.child(j).data(0, KEY)
                if key not in out:
                    out.append(key)
        return out

    # ---- the chosen automation
    def _show_chosen(self):
        key = self.current()
        flow = self._flows.get(key)
        self._editors = {}
        while self.inputs.rowCount():
            self.inputs.removeRow(0)
        one = flow is not None
        of = FOOT_PANELS.get(flow.category) if one else None      # (0.740: AutoCoordination's has its own)
        self.center_button.setVisible(of is not None)
        if of is not None:
            self.center_button.setText(t(of[0]))
            self.center_button.setToolTip(t(of[1]))
        for w in (self.about_area, self.steps_label, self.inputs_area, self.where):
            w.setVisible(one)
        if self._alt is not None and self._alt[0] != key:   # (0.681: the arrows are of the automation that ran)
            self._show_alt_row(False)
        if not one:
            self.name_label.setText(t("auto.none"))
            for b in (self.trial_button, self.run_button, self.favorite_button):
                b.setEnabled(False)
            for act in (self.act_duplicate, self.act_rename, self.act_delete, self.act_export):
                act.setEnabled(False)
            return
        self.name_label.setText(flow.name)
        self.about.setText(flow.description)
        self.about_area.setVisible(bool(flow.description))
        self.about_area.verticalScrollBar().setValue(0)
        self.about_area.updateGeometry()
        self.steps_label.setText(t("auto.steps", steps=" → ".join(
            s.label or command_name(s.command) for s in flow.steps
            if not (s.when and s.when.get("input") == "scope" and s.when.get("value") == "storey"))))
        wrong = [p.text(lang()) for p in automation.validate(flow) if p.severity == "error"]
        for name, prop in flow.inputs.items():
            if prop.get("hidden"):                      # (0.681: asked for by the panel itself — the alternative)
                continue
            made = self._editor(prop)
            if made is None:
                continue                                # (a list, an object: its default is used)
            widget, value = made
            self._editors[name] = value
            title = prop.get("title") or name
            if prop.get("help"):                        # (0.686: a short title, what it takes in its tip)
                widget.setToolTip(str(prop["help"]))
            self.inputs.addRow(str(title) + ":", widget)
        self.inputs_area.setVisible(bool(self._editors))
        self.inputs_area.verticalScrollBar().setValue(0)
        self.inputs_area.updateGeometry()
        self._show_where()
        if wrong:
            self.result.setPlainText(t("auto.cannot", why="\n".join(wrong)))
        for b in (self.trial_button, self.run_button):
            b.setEnabled(not wrong)
        self.favorite_button.setEnabled(True)
        self.favorite_button.setChecked(key in library.favorites())
        self.act_duplicate.setEnabled(True)
        self.act_export.setEnabled(True)
        self.act_rename.setEnabled(not flow.native)
        self.act_delete.setEnabled(not flow.native)

    def watch(self):
        """(0.728) A fixture moved away from its pipes said at once (ui/mep_watch.py)."""
        from . import mep_watch
        if getattr(self.parent(), "doc", None) is not None:
            self.mep_watch = mep_watch.Watch(self.parent())

    def show_foot_panel(self):
        """(0.740) The panel at the foot of the window of the automation chosen: AutoCoordination's list, or AutoMEP's."""
        flow = self._flows.get(self.current())
        if flow is not None and flow.category == "coordination":
            return self.show_coordination()
        return self.show_mep_center()

    def show_coordination(self):
        """(0.740) The list of what is out of date, always at hand (ui/coordination_panel.py)."""
        from . import coordination_panel
        key = str(self.current() or "").partition(":")[2]
        return coordination_panel.show(self.parent(), {"dependencias_do_elemento": "related", "impacto_de_mudar": "change"}.get(key, "list"))

    def show_mep_center(self):
        """(0.726) AutoMEP's panel, at the foot of the window (ui/mep_center.py)."""
        from . import mep_center
        return mep_center.show(self.parent())

    def _show_where(self):
        ctx = self.context() or {}
        n = len(ctx.get("storeys") or ())
        self.where.setText(t("auto.where", what=t("auto.where.project", n=n) if n else t("auto.where.no_storeys")))

    def _editor(self, prop):
        """(widget, () -> value) for an input, or None for a kind that has no editor here."""
        kind, default = prop.get("type"), prop.get("default")
        if "enum" in prop and kind in ("string", "integer", "number"):
            box = QtWidgets.QComboBox()
            box.setMinimumWidth(40)
            labels = prop.get("labels") or {}
            for value in prop["enum"]:
                box.addItem(str(labels.get(value, value)), value)
            if default in prop["enum"]:
                box.setCurrentIndex(list(prop["enum"]).index(default))
            return box, box.currentData
        if kind == "boolean":
            box = QtWidgets.QCheckBox()
            box.setChecked(bool(default))
            return box, box.isChecked
        if kind == "integer":
            spin = QtWidgets.QSpinBox()
            spin.setRange(int(prop.get("minimum", -10 ** 6)), int(prop.get("maximum", 10 ** 6)))
            spin.setValue(int(default or 0))
            return spin, spin.value
        if kind == "number":
            spin = QtWidgets.QDoubleSpinBox()
            spin.setDecimals(3)
            spin.setRange(float(prop.get("minimum", -1e6)), float(prop.get("maximum", 1e6)))
            spin.setValue(float(default or 0.0))
            return spin, spin.value
        if kind == "string":
            line = QtWidgets.QLineEdit(str(default or ""))
            line.setMinimumWidth(40)
            return line, line.text
        return None

    def input_values(self):
        return {name: value() for name, value in self._editors.items()}

    # ---- running
    def run_chosen(self, trial=False):
        """The chosen automation run on the document (trial: tried, nothing changed). Returns the Run, or None."""
        if self.current() == COMPARE_NETWORKS:              # (0.729: side by side, in a window of its own; tried: told)
            from . import mep_options_window
            self.compared = mep_options_window.show(self, self.input_values(), window=not trial)
            return None
        run = self._run(self.current(), self.input_values(), self.context(), trial)
        if self.current() in ZONES and not trial and self.doc() is not None:
            from . import mep_zones
            mep_zones.show(self.parent())
        return run

    def other_alternative(self, how):
        """(0.681) Another arrangement for the room shown beside the arrows — how: "next", "previous", "best" —: the
        automation that furnished it run again on that room alone, with what it was asked then. One undo step.
        Returns the Run, or None."""
        room = self.alt_room.currentData()
        if self._alt is None or room is None:
            return None
        key, inputs = self._alt
        flow = self._flows.get(key)
        if flow is None or "alternative" not in flow.inputs \
                or "selection" not in (flow.inputs.get("where") or {}).get("enum", ()):
            return None
        context = dict(self.context() or {}, selection=[room])
        return self._run(key, dict(inputs, where="selection", alternative=how), context, False, asked=inputs)

    def lock_selection(self):
        """(0.682) The pieces selected locked where they are — unlocked, when all of them already are —: the
        program's own automation for it, run by the engine as any other. One undo step. The arrows then arrange
        the rest round what is locked. Returns the Run, or None."""
        doc = self.doc()
        if doc is None:
            return None
        from ..model import furnish, furnish_commands
        context = dict(self.context() or {})
        pieces, _by_hand, _other = furnish_commands.lock_targets(doc, context.get("selection") or ())
        on = not (pieces and all(furnish.locked(doc, g) for g in pieces))
        run = self._run("native:trancar_pecas" if on else "native:destrancar_pecas", {}, context, False, asked={})
        for step in (run.steps if run is not None and run.state == "done" else ()):
            for room in (step.data or {}).get("rooms") or () if step.changed else ():
                at = self.alt_room.findData(room)       # (its arrangements are others now: said by the next arrow)
                if at >= 0:
                    self.alt_room.setItemData(at, None, COUNT)
        self._show_alt_count()
        return run

    def _show_alternatives(self, run, key, inputs):
        rooms = alternative_rooms(run)
        flow = self._flows.get(key)
        if not rooms or flow is None or "alternative" not in flow.inputs:
            if run is None or run.state != "trial":     # (an «Ensaiar» in between leaves the arrows as they were)
                self._show_alt_row(False)
            return
        keep = self.alt_room.currentData()
        self._alt = (key, dict(inputs))
        self.alt_room.blockSignals(True)
        self.alt_room.clear()
        for guid, name, n, of in rooms:
            self.alt_room.addItem(name, guid)
            self.alt_room.setItemData(self.alt_room.count() - 1, (n, of), COUNT)
        self.alt_room.setCurrentIndex(max(0, self.alt_room.findData(keep)))
        self.alt_room.blockSignals(False)
        self._show_alt_count()
        self._show_alt_row(True)

    def _show_alt_count(self):
        found = self.alt_room.currentData(COUNT)
        known = found or self.alt_room.currentData() is None
        self.alt_count.setText(t("auto.alt.count", n=found[0], of=found[1]) if found
                               else "" if known else t("auto.alt.count_unknown"))
        self.alt_count.setToolTip("" if known else t("auto.alt.tip.count_unknown"))

    def _show_alt_row(self, on):
        """The row of the alternatives shown or hidden — the result gives it the height it takes: the panel asks
        for no more room than it did (the window does not grow)."""
        if not on:
            self._alt = None
            self.alt_host.setVisible(False)
            self.result.setMinimumHeight(RESULT_LEAST)
            return
        self.result.setMinimumHeight(RESULT_LEAST - ALT_ROW)    # (first: shown with the old minimum, the dock grows)
        self.alt_host.setVisible(True)

    def _run(self, key, inputs, context, trial, asked=None):
        flow = self._flows.get(key)
        doc = self.doc()
        if flow is None or doc is None:
            return None
        if getattr(doc, "loading", False):
            self.message(t("auto.loading"), True)
            return None
        dialog = None
        if self.show_progress:
            dialog = QtWidgets.QProgressDialog(t("auto.progress", name=flow.name), t("auto.cancel"), 0,
                                               max(1, len(flow.steps)), self)
            dialog.setWindowModality(QtCore.Qt.WindowModality.WindowModal)
            dialog.setMinimumDuration(600)
            dialog.setAutoClose(False)
            dialog.setAutoReset(False)

        def progress(done, total, step, state):
            if dialog is not None:
                dialog.setMaximum(max(1, total))
                dialog.setLabelText("{}\n{}".format(t("auto.progress", name=flow.name),
                                                    step.label or command_name(step.command)))
                dialog.setValue(done)
                QtWidgets.QApplication.processEvents()

        try:
            run = automation.run(doc, flow, inputs, context, trial=trial, progress=progress,
                                 cancelled=(lambda: dialog.wasCanceled()) if dialog is not None else None)
        finally:
            if dialog is not None:
                dialog.close()
                dialog.deleteLater()
        self.last_run = run
        self.result.setPlainText(run_words(run, flow))
        if not trial:
            library.record(dict(run.to_dict(), key=key,
                                project=os.path.basename(getattr(doc, "path", None) or "")))
        self.message(self.result.toPlainText().split("\n")[0], not run.ok)
        if asked is None:                               # (0.681) the rooms it furnished that can be arranged otherwise
            self._show_alternatives(run, key, inputs)
        elif alternative_rooms(run):                    # (one room changed: its line beside the arrows said again)
            guid, name, n, of = alternative_rooms(run)[0]
            at = self.alt_room.findData(guid)
            if at >= 0:
                self.alt_room.setItemData(at, (n, of), COUNT)
                self._show_alt_count()
        self.after_run(run)
        return run

    # ---- the project's profile
    def _fill_profiles(self):
        doc = self.doc()
        self._setting_profile = True
        self.profile.clear()
        for p in profiles.listing(lang()):
            self.profile.addItem(p.name if p.native else t("auto.profile_mine", name=p.name), p.key)
            self.profile.setItemData(self.profile.count() - 1, p.description, QtCore.Qt.ItemDataRole.ToolTipRole)
        if doc is not None:
            index = self.profile.findData(automation.profile_of(doc).key)
            self.profile.setCurrentIndex(max(0, index))
        self.profile.setEnabled(doc is not None)
        self._setting_profile = False

    def _profile_chosen(self):
        doc = self.doc()
        if self._setting_profile or doc is None or getattr(doc, "loading", False):
            return
        automation.set_profile(doc, self.profile.currentData() or "", t("auto.cmd.profile"))

    def doc_changed(self):
        """The document changed (an undo, another project): the profile shown again, and where a flow runs."""
        doc = self.doc()
        if self._alt is not None and (doc is None or any(                # (0.681: another project: its rooms are
                doc.ifc.by_guid(self.alt_room.itemData(k)) is None      # not those of the arrows)
                for k in range(self.alt_room.count()))):
            self._show_alt_row(False)
        if self.isVisible():
            self._fill_profiles()
            self._show_where()

    # ---- the library's housekeeping
    def _guard(self, fn, *args):
        try:
            return fn(*args)
        except (flows.FlowError, OSError, ValueError) as exc:
            QtWidgets.QMessageBox.warning(self, t("auto.title"), str(exc))
            return None

    def set_favorite(self, on):
        key = self.current()
        if key is not None:
            library.set_favorite(key, bool(on))
            self.reload(key)

    def duplicate_chosen(self):
        key = self.current()
        if key is not None:
            self.reload(self._guard(library.duplicate, key))

    def rename_chosen(self, name=None):
        key = self.current()
        flow = self._flows.get(key)
        if flow is None or flow.native:
            return
        if name is None:
            name, ok = QtWidgets.QInputDialog.getText(self, t("auto.rename"), t("auto.ask.name"), text=flow.name)
            if not ok:
                return
        if str(name).strip():
            self._guard(library.rename, key, name)
            self.reload(key)

    def delete_chosen(self, ask=True):
        key = self.current()
        flow = self._flows.get(key)
        if flow is None or flow.native:
            return
        if ask and QtWidgets.QMessageBox.question(self, t("auto.delete"), t("auto.confirm.delete", name=flow.name)) \
                != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        self._guard(library.delete, key)
        self.reload()

    def import_file(self, path=None):
        if path is None:
            path, _ = QtWidgets.QFileDialog.getOpenFileName(self, t("auto.import"), "", t("auto.file_filter"))
        if not path:
            return
        from ..core.finish import library as fl
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            data = None
        if fl.kind_of(data) == "finish":                    # (0.686) a profiles file: said in the result, not a box
            self.result.setPlainText(finish_import_words(path))
            return
        self.reload(self._guard(library.import_from, path))

    def export_finish_form(self, path=None):
        """(0.686) The finish profiles as they are now, with every value they may name, to fill in (by hand, or by
        an AI) and bring back with «Importar»."""
        from ..core.finish import library as fl
        if path is None:
            path, _ = QtWidgets.QFileDialog.getSaveFileName(self, t("finish.profiles.export"), fl.FILE,
                                                            t("auto.file_filter"))
        if path:
            try:
                fl.export_template(path)
                self.result.setPlainText(t("finish.profiles.exported", path=path))
            except OSError as exc:
                self.result.setPlainText(t("finish.profiles.not_written", why=str(exc)))

    def export_techdoc(self, folder=None, key="memoria_descritiva"):
        """(0.701) The descriptive report — (0.706) or the specification book — its issued version when there is
        one, else the current, written as .docx, .odt and .pdf to a folder the architect picks (by default
        «Documentação técnica» beside the project)."""
        from ..model import techdoc
        doc = self.doc()
        if doc is None:
            return
        book = key == "caderno_encargos"
        menu = t("techdoc.export_book_menu" if book else "techdoc.export_menu")
        entry = techdoc.state(doc)["documents"].get(key) or {}
        if not entry.get("current"):
            self.result.setPlainText(t("techdoc.export_book_none" if book else "techdoc.export_none"))
            return
        if folder is None:
            start = os.path.join(os.path.dirname(doc.path), t("techdoc.folder")) if getattr(doc, "path", "") else ""
            folder = QtWidgets.QFileDialog.getExistingDirectory(self, menu, start)
        if not folder:
            return
        params = {"document": key, "folder": folder}
        issued = [i["version"] for i in entry.get("issued") or ()]
        if issued:
            params["issued"] = issued[-1]
        result = commands.run(doc, "doc.spec.export", params)
        if result.ok:
            self.result.setPlainText("\n".join([menu.rstrip("…") + result.data["words"]]
                                               + result.data["lines"]))
        else:
            self.result.setPlainText(result.message)

    def export_visual(self, folder=None):
        """(0.713) The visual maps written to a folder the architect picks (by default «Mapas visuais» beside the
        project): a PDF a map, a PDF a ficha, the tables as XLSX — doc.visual.export."""
        from ..model import visual_schedule
        doc = self.doc()
        if doc is None:
            return None
        if not visual_schedule.state(doc)["maps"]:
            self.result.setPlainText(t("vis.export_none"))
            return None
        if folder is None:
            start = os.path.join(os.path.dirname(doc.path), t("vis.folder")) if getattr(doc, "path", "") else ""
            folder = QtWidgets.QFileDialog.getExistingDirectory(self, t("vis.export_menu"), start)
        if not folder:
            return None
        result = commands.run(doc, "doc.visual.export", {"folder": folder, "formats": ["pdf", "xlsx"], "each": True})
        if result.ok:
            self.result.setPlainText("\n".join([t("vis.export_menu").rstrip("…") + result.data["words"]]
                                               + result.data["lines"]))
        else:
            self.result.setPlainText(result.message)
        return result

    def reset_finish_profiles(self, ask=True):
        from ..core.finish import library as fl
        if ask and QtWidgets.QMessageBox.question(self, t("finish.profiles.reset"), t("finish.profiles.confirm_reset")) \
                != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        gone = fl.remove()
        self.result.setPlainText(t("finish.profiles.removed", n=len(gone)))

    def export_chosen(self, path=None):
        key = self.current()
        if key is None:
            return
        if path is None:
            path, _ = QtWidgets.QFileDialog.getSaveFileName(
                self, t("auto.export"), library.slug_of(self._flows[key].name) + ".json", t("auto.file_filter"))
        if path:
            self._guard(library.export_to, key, path)

    def _menu(self, pos):
        item = self.tree.itemAt(pos)
        if item is None or not item.data(0, KEY):
            return
        self.tree.setCurrentItem(item)
        menu = QtWidgets.QMenu(self)
        for act in (self.act_duplicate, self.act_rename, self.act_delete, self.act_export):
            menu.addAction(act)
        menu.exec(self.tree.viewport().mapToGlobal(pos))

    # ---- the history
    def history_rows(self, most=200):
        """The history as the table shows it: [(when, automation, project, state, created, changed, removed,
        time)], the newest first."""
        rows = []
        for e in library.history(most):
            when = time.strftime("%Y-%m-%d %H:%M", time.localtime(float(e.get("time") or 0)))
            state = str(e.get("state") or "")
            rows.append((when, str(e.get("name") or ""), str(e.get("project") or ""),
                         t("auto.state." + state) if state in automation.STATES else state,
                         str(e.get("created", 0)), str(e.get("changed", 0)), str(e.get("removed", 0)),
                         _number(float(e.get("ms") or 0) / 1000.0) + " s"))
        return rows

    def show_history(self):
        dialog = QtWidgets.QDialog(self)
        dialog.setWindowTitle(t("auto.history.title"))
        layout = QtWidgets.QVBoxLayout(dialog)
        rows = self.history_rows()
        heads = [t("auto.history." + k) for k in ("when", "what", "project", "state", "created", "changed",
                                                   "removed", "time")]
        table = QtWidgets.QTableWidget(len(rows), len(heads))
        table.setHorizontalHeaderLabels(heads)
        table.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        table.verticalHeader().hide()
        for r, row in enumerate(rows):
            for c, text in enumerate(row):
                table.setItem(r, c, QtWidgets.QTableWidgetItem(text))
        table.resizeColumnsToContents()
        layout.addWidget(table)
        if not rows:
            layout.addWidget(QtWidgets.QLabel(t("auto.history.empty")))
        box = QtWidgets.QDialogButtonBox()
        clear = box.addButton(t("auto.history.clear"), QtWidgets.QDialogButtonBox.ButtonRole.ResetRole)
        clear.setEnabled(bool(rows))
        clear.clicked.connect(lambda: (library.clear_history(), dialog.accept()))
        close = box.addButton(t("auto.history.close"), QtWidgets.QDialogButtonBox.ButtonRole.RejectRole)
        close.clicked.connect(dialog.reject)
        layout.addWidget(box)
        dialog.resize(760, 420)
        self._history_dialog = dialog           # (tests)
        dialog.exec()
        dialog.deleteLater()
