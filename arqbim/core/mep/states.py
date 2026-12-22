"""(0.724) How far along a network is (docs/ARQSYNTH_AUTOMEP.md §7-B; the request's §52), in three things that are told
apart because one does not say the others: where its pipes run, whether its joints are right, whether its diameters are
worked out. A fourth — whether an engineer looked at it — is never the program's to say.

Nothing of this is kept: it is read from the model each time, so a wall moved or a basin added cannot leave behind a
«sized» that no longer is. Pure rules, no model."""

# where it runs
CONCEPTUAL, MIXED, MODELLED = "conceptual", "mixed", "modelled"
# its joints
CHECKED, FAULTS = "checked", "faults"
# its calculation, from the furthest from done to the nearest
NONE, TO_SIZE, PROBLEMS, PENDING, SIZED = "none", "to_size", "problems", "pending", "sized"
CALC = (NONE, TO_SIZE, PROBLEMS, PENDING, SIZED)


def geometry(ours, theirs):
    """ours, theirs: how many of its pipes the program laid and how many the architect did."""
    return MODELLED if not ours else MIXED if theirs else CONCEPTUAL


def joints(errors, warnings):
    return FAULTS if errors or warnings else CHECKED


def calculation(why="", changes=0, problems=(), missing=()):
    """why: what keeps it from being worked out; changes: how many pipes the calculation would give another diameter;
    problems: what no diameter of these solves; missing: the data nobody gave and it needs. With anything missing a
    network is never «sized», however right its diameters look."""
    if why:
        return NONE
    if changes:
        return TO_SIZE
    if problems:
        return PROBLEMS
    return PENDING if missing else SIZED


def worst(states):
    """The one furthest from done, of some networks' calculations; None of none."""
    states = [s for s in states if s in CALC]
    return min(states, key=CALC.index) if states else None
