"""(0.738) What is out of date, by how much it weighs (docs/ARQSYNTH_AUTOCOORDINATION.md §3). Pure rules, no model.

    SAFE (2)       a command brings it up to date without touching a decision
    REVIEW (3)     there is a decision or a calculation to look at again: said, never done
    CONFLICT (4)   something that cannot be as it is
    UNKNOWN        it could not be read: never told as up to date

(0 — no effect — and 1 — it follows by itself — are never in the list: there is nothing to say of them.)"""

from dataclasses import dataclass, field

UNKNOWN, SAFE, REVIEW, CONFLICT = 0, 2, 3, 4
ORDER = (CONFLICT, REVIEW, SAFE, UNKNOWN)       # as they are told: what weighs most first
NAMES = {CONFLICT: "conflict", REVIEW: "review", SAFE: "safe", UNKNOWN: "unknown"}

# the modules asked, in the order they are brought up to date: what is laid on the building first, then what is drawn,
# listed and written from it
MODULES = ("finishes", "furniture", "structure", "services", "networks", "electricity", "telecom", "hvac", "solar", "gas", "rain",
           "dimensions", "details", "documents", "maps", "sheets")
# a module's state in one word, for whoever asks only that
FRESH, PENDING, UNREAD = "current", "pending", "unread"


@dataclass
class Row:
    """One thing out of date."""
    module: str
    level: int
    code: str
    text: str
    place: str = ""             # the room, the storey, the sheet… it is in
    elements: list = field(default_factory=list)
    solve: str = ""             # the automation (its key) that solves it, "" none: the architect's decision
    counts: dict = field(default_factory=dict)      # the numbers its text tells
    view: tuple = ()            # (0.740) where it is seen when it is not an element: ("plan", storey), ("sheet", uid)…

    def to_dict(self):
        return {"module": self.module, "level": NAMES[self.level], "code": self.code, "text": self.text,
                "place": self.place, "elements": list(self.elements), "solve": self.solve,
                "counts": dict(self.counts), "view": [str(x) for x in self.view]}


def count(rows):
    """{level name: how many rows}."""
    return {name: sum(1 for r in rows if r.level == level) for level, name in NAMES.items()}


def states(asked, rows):
    """{module: FRESH | PENDING | UNREAD} of the modules asked (those with something in the project)."""
    out = {}
    for module in asked:
        mine = [r.level for r in rows if r.module == module]
        out[module] = FRESH if not mine else UNREAD if set(mine) == {UNKNOWN} else PENDING
    return out
