"""(0.701) The conditions and the fields of the technical documentation (docs/ARQSYNTH_AUTODETAILS_AUTOSPEC.md §4):
when a clause, a detail of the library or a specification applies, and how a text's dynamic fields are filled.

Nothing here runs code that came in a file: a condition is plain data, read by a small fixed set of operators, and
a field is a name looked up in the project's facts — never Python, never `str.format` on a text that came from a
file (it could reach into objects). A field the project does not know is not guessed: it is left as a marker of
missing information («[por definir: …]»), and the caller is told which.

A condition:

    {"fact": "roof.flat", "op": "eq", "value": true}
    {"all": [cond, …]}   {"any": [cond, …]}   {"not": cond}

Operators: eq, ne, gt, ge, lt, le, in (the fact is one of value), has (the fact — a list — holds value), any_of (the
fact — a list — holds one of value), true, false (the fact is / is not true), known, unknown (it is / is not there).

Facts: a flat dict {"building.storeys": 2, "roof.flat": True, "walls.systems": ["alvenaria_bloco"], …} — what
model/techdoc.facts reads from the project."""

import re

OPS = ("eq", "ne", "gt", "ge", "lt", "le", "in", "has", "any_of", "true", "false", "known", "unknown")
DEPTH = 8                       # a condition nested deeper than this is refused (a file's, not the program's)
FIELD = re.compile(r"\{([a-z][a-z0-9_.]{0,79})\}")
MISSING = "[por definir: {}]"
MISSING_EN = "[to be defined: {}]"


class ConditionError(ValueError):
    """A condition that cannot be read: the words are for people."""


def check(cond, depth=0):
    """The problems of a condition, as words ([] none) — before it is kept or used."""
    if depth > DEPTH:
        return ["condição encaixada demais (mais de {} níveis)".format(DEPTH)]
    if cond is None:
        return []
    if not isinstance(cond, dict) or len(cond) == 0:
        return ["uma condição é um objeto {{…}}, não «{}»".format(cond)]
    if "all" in cond or "any" in cond:
        key = "all" if "all" in cond else "any"
        if set(cond) != {key} or not isinstance(cond[key], list):
            return ["«{}» leva só uma lista de condições".format(key)]
        out = []
        for c in cond[key]:
            out += check(c, depth + 1)
        return out
    if "not" in cond:
        if set(cond) != {"not"}:
            return ["«not» leva só uma condição"]
        return check(cond["not"], depth + 1)
    if set(cond) - {"fact", "op", "value"}:
        return ["campos desconhecidos: {}".format(", ".join(sorted(set(cond) - {"fact", "op", "value"})))]
    if not isinstance(cond.get("fact"), str) or not cond["fact"]:
        return ["falta «fact»"]
    if cond.get("op", "eq") not in OPS:
        return ["operador desconhecido «{}»".format(cond.get("op"))]
    return []


def holds(cond, facts, depth=0):
    """Whether a condition holds for these facts (None: always). A fact the project does not have makes every
    comparison false (and «unknown» true): a clause asking about what is not known is not put in."""
    if cond is None:
        return True
    if depth > DEPTH:
        raise ConditionError("condição encaixada demais")
    if "all" in cond:
        return all(holds(c, facts, depth + 1) for c in cond["all"])
    if "any" in cond:
        return any(holds(c, facts, depth + 1) for c in cond["any"])
    if "not" in cond:
        return not holds(cond["not"], facts, depth + 1)
    op, value = cond.get("op", "eq"), cond.get("value")
    there = cond["fact"] in facts and facts[cond["fact"]] is not None
    if op == "known":
        return there
    if op == "unknown":
        return not there
    if not there:
        return False
    fact = facts[cond["fact"]]
    if op == "true":
        return bool(fact)
    if op == "false":
        return not fact
    if op == "eq":
        return fact == value
    if op == "ne":
        return fact != value
    if op == "in":
        return isinstance(value, (list, tuple)) and fact in value
    if op == "has":
        return isinstance(fact, (list, tuple, set)) and value in fact
    if op == "any_of":
        return isinstance(fact, (list, tuple, set)) and isinstance(value, (list, tuple)) \
            and any(v in fact for v in value)
    try:
        a, b = float(fact), float(value)
    except (TypeError, ValueError):
        return False
    return {"gt": a > b, "ge": a >= b, "lt": a < b, "le": a <= b}[op]


def fields_of(text):
    """The fields a text names, in order, each once."""
    return list(dict.fromkeys(FIELD.findall(text or "")))


def fill(text, facts, lang="pt", names=None):
    """(the text with its fields filled, [the fields not known]). A field's value is written as the project has it
    (a number with the decimal comma in Portuguese, a list joined); one not known becomes the marker of missing
    information, with the field's name for people (`names` {field: name}) when there is one."""
    missing = []

    def one(match):
        key = match.group(1)
        value = facts.get(key)
        if value is None or value == "" or value == [] or value == ():
            missing.append(key)
            label = (names or {}).get(key, key)
            return (MISSING if lang == "pt" else MISSING_EN).format(label)
        return words(value, lang)
    return FIELD.sub(one, text or ""), list(dict.fromkeys(missing))


def words(value, lang="pt"):
    """A fact's value as it is written in a text."""
    if isinstance(value, bool):
        return ("sim" if value else "não") if lang == "pt" else ("yes" if value else "no")
    if isinstance(value, float):
        text = "{:.2f}".format(value).rstrip("0").rstrip(".") if abs(value) < 1e6 else "{:.0f}".format(value)
        return text.replace(".", ",") if lang == "pt" else text
    if isinstance(value, (list, tuple, set)):
        items = [words(v, lang) for v in value]
        if len(items) <= 1:
            return "".join(items)
        last = " e " if lang == "pt" else " and "
        return ", ".join(items[:-1]) + last + items[-1]
    return str(value)
