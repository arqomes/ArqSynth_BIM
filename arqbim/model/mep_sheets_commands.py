"""(0.732) The installations' drawings in the one registry (docs/ARQSYNTH_AUTOMEP.md §7-I): `doc.mep.sheets` (the networks' plans, schemes,
isometrics and tables put on sheets), `doc.mep.look` (the colours, lines and letters they are drawn with)."""

import json
import re

from ..i18n import t
from . import mep
from . import mep_drawings as md
from . import mep_sheets as ms
from .commands import CommandError, command

INKS, WEIGHTS = ("colour", "black"), ("thin", "usual", "thick")
NETWORKS = (md.COLD, md.HOT, md.DRAINS, md.VENTS, md.RAIN, md.REUSE, "power", md.TELECOM, md.HVAC, md.SOLAR, md.GAS)
COLOURS = {"blue": "#0b63b0", "red": "#c62828", "brown": "#7b3f00", "green": "#2e7d32", "teal": "#00838f", "purple": "#6a1b9a",
           "orange": "#d35400", "grey": "#555555", "black": "#000000"}
LINES = ("solid", "dashed", "dashdot", "dashdotdot", "hidden")


SCALES = (20, 25, 50, 75, 100, 125, 150, 200, 250, 500)


# ---------------------------------------------------------------- the sheets

def _asked(p):
    return p["what"], p["drawings"], p["vents"], int(p["scale"] or 0), p["paper"], p["tables"], p["again"]


def _none_words(doc, found):
    """Why there is no sheet to make."""
    return t("mep.data.sheets_same", n=len(found.there)) if found.there else t("mep.data.sheets_none")


def _made_words(found, key):
    n = ms.counts(found)
    parts = [t("mep.sh.n." + kind + (".one" if n[kind] == 1 else ""), n=n[kind]) for kind in (md.PLAN, md.SCHEME, md.ISO, "room", *md.TOGETHER, "table") if n[kind]]
    return t(key + (".one" if len(found.pages) == 1 else ""), n=len(found.pages), what=", ".join(parts))


def _preview(doc, p):
    found = ms.plan(doc, *_asked(p))
    words = _none_words(doc, found) if found.idle else _made_words(found, "mep.data.sheets_would") if found.pages else t(
        "mep.data.sheets_gone", n=len(found.gone))
    return {"would_change": not found.idle, "words": words, "lines": ms.words_of(found)}


@command("doc.mep.sheets", ("Folhas das redes", "The networks' sheets"), "mep", preview=_preview,
         params={"what": {"type": "string", "enum": list(ms.WHAT), "default": "all"},
                 "drawings": {"type": "string", "enum": list(ms.DRAWN), "default": "all"},
                 "vents": {"type": "boolean", "default": False},
                 "scale": {"type": "string", "enum": ["", *map(str, SCALES)], "default": ""},
                 "paper": {"type": "string", "enum": ["", "A4", *ms.PAPERS], "default": ""},
                 "tables": {"type": "boolean", "default": True}, "again": {"type": "boolean", "default": False}})
def _sheets(doc, p, context):
    """The installations' drawings (§50) on sheets: of each network a plan of every storey it is on, its vertical scheme and its
    isometric; the outlets', the lighting's and the circuits' plans; the boards' single-line diagram and the tables of what was worked
    out; (0.753) and, with all the networks, of each room with fixtures its plan and each wall they stand against ("walls"), the cuts in
    front of the risers ("cuts"), how one of each kind of fixture and a chamber is joined ("details"). Each is made from the model whenever it is shown or printed. scale: N of 1:N of the plans and isometrics ("": 1:100, smaller when it goes on no paper; the others have their own);
    paper "": the smallest the plans go on; a drawing larger than the paper asked for gets a larger one, and that is said. vents: the
    drains' ventilation on plans of its own too. A drawing on a sheet already is not put on another; again: the sheets with nothing but
    these drawings are made anew. What there is nothing for any more is taken off its sheet. One undo step; nothing new: none."""
    found = ms.plan(doc, *_asked(p))
    if found.idle:
        return {"sheets": [], "settled": False, "words": _none_words(doc, found), "lines": []}
    made = ms.make(doc, found)
    return {"sheets": [{"uid": uid, "name": page.name, "paper": page.paper, "drawings": [item.name for item in page.items]}
                       for uid, page in zip(made, found.pages)],
            "scale": found.scale, "paper": found.paper, "there": [item.name for item in found.there], "gone": found.gone, "settled": True,
            "words": _made_words(found, "mep.data.sheets") if made else t("mep.data.sheets_gone", n=len(found.gone)), "lines": ms.words_of(found)}


# ---------------------------------------------------------------- how they are drawn

def _after(doc, p):
    """The look asked for (mep_drawings.look's), or a CommandError."""
    now = md.look(doc)
    if p["reset"]:
        return now, md.clean({})
    out = json.loads(json.dumps(now))
    if p["ink"]:
        out["black"] = p["ink"] == "black"
    if p["weight"]:
        out["weight"] = WEIGHTS.index(p["weight"])
    which, colour, line, letters = p["network"], p["colour"].strip(), p["line"], p["letters"].strip()
    if not which:
        if colour or line or letters:
            raise CommandError("precondition", t("mep.dr.err.which"))
        return now, out
    if colour:
        found = COLOURS.get(colour, colour.lower())
        if not re.fullmatch(r"#[0-9a-f]{6}", found):
            raise CommandError("invalid_params", t("mep.dr.err.colour"))
        out["colours"][which] = found
    if line:
        out["dashes"][which] = "" if line == "solid" else line
    if letters:
        if which not in md.LETTERS or not re.fullmatch(r"[A-Za-z]{1,4}", letters):
            raise CommandError("invalid_params", t("mep.dr.err.letters"))
        other = next((key for key, value in {**md.LETTERS, **out["letters"]}.items() if key != which and value.upper() == letters.upper()), None)
        if other is not None:
            raise CommandError("precondition", t("mep.dr.err.taken", letters=letters, name=t("mep.dr.set." + other)))
        out["letters"][which] = letters
    for part, usual in (("colours", 0), ("dashes", 1)):     # (what is as usual is not kept: it follows the program's)
        out[part] = {k: v for k, v in out[part].items() if v != md.STYLES[k][usual]}
    out["letters"] = {k: v for k, v in out["letters"].items() if v != md.LETTERS[k]}
    return now, out


def _look_lines(look, p):
    named = {v: k for k, v in COLOURS.items()}
    over = [t("mep.dr.look.over")] if p["reset"] and any(p[key] for key in ("ink", "weight", "colour", "line", "letters")) else []
    out = over + [t("mep.dr.look.ink", ink=t("mep.dr.ink." + ("black" if look["black"] else "colour")), weight=t("mep.dr.weight." + WEIGHTS[look["weight"]]))]
    for key in NETWORKS:
        colour = look["colours"].get(key, md.STYLES[key][0])
        parts = [] if look["black"] else [t("mep.dr.colour." + named[colour]) if colour in named else colour]
        parts.append(t("mep.dr.dash." + (look["dashes"].get(key, md.STYLES[key][1]) or "solid")))
        if key in md.LETTERS:
            parts.append(t("mep.dr.look.letters", letters=look["letters"].get(key, md.LETTERS[key])))
        out.append("{}: {}".format(t("mep.dr.set." + key), ", ".join(parts)))
    return out


def _look_preview(doc, p):
    now, after = _after(doc, p)
    return {"would_change": after != now, "words": t("mep.data.look_would" if after != now else "mep.data.look_same"), "lines": _look_lines(after, p)}


@command("doc.mep.look", ("Aspeto das redes no papel", "How the networks are drawn"), "mep", preview=_look_preview,
         params={"ink": {"type": "string", "enum": ["", *INKS], "default": ""}, "weight": {"type": "string", "enum": ["", *WEIGHTS], "default": ""},
                 "network": {"type": "string", "enum": ["", *NETWORKS], "default": ""},
                 "colour": {"type": "string", "default": "", "maxLength": 10}, "line": {"type": "string", "enum": ["", *LINES], "default": ""},
                 "letters": {"type": "string", "default": "", "maxLength": 4}, "reset": {"type": "boolean", "default": False}})
def _look(doc, p, context):
    """How the installations are drawn on paper, kept in the project: ink (in colours or all black), weight (of the pipes' lines), and,
    of one `network`, its colour (a name or #rrggbb), its line and the letters its risers are told by. "" leaves a thing as it is;
    reset: all as usual, whatever else is asked for (the lines and letters of annexes II and XIII of DR 23/95). Every drawing of theirs, on a sheet or not,
    follows. One undo step; nothing new: none."""
    now, after = _after(doc, p)
    if after != now:
        building = mep._building(doc.ifc)
        if building is None:
            raise CommandError("precondition", t("mep.supply.err.no_building"))
        from .document import VIEWS_CHANGED, IfcCommand

        class Look(IfcCommand):
            def _touch(self, d):                            # (done, undone, done again: the sheet in front is drawn again)
                super()._touch(d)
                d._changed.add(VIEWS_CHANGED)

        def action(ifc):
            ifc._set_params(mep._building(ifc), {md.STAMP: json.dumps(after, sort_keys=True)})
        doc.execute(Look(t("mep.cmd.look"), action, plan=False))
    return {"look": after, "settled": after != now, "words": t("mep.data.look" if after != now else "mep.data.look_same"), "lines": _look_lines(after, p)}
