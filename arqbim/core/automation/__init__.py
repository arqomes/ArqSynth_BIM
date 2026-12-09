"""(0.674) The ArqSynth Automation Engine — the part with no window and no document in it
(docs/ARQSYNTH_AUTOMATION_ROADMAP.md).

    flow.py      an automation as data: steps that each run one registered command, what each needs first, where its
                 parameters come from (the automation's own inputs, an earlier step's result, the profile, the place
                 it is run on) — and its validation before anything runs
    library.py   the automations kept on this computer, outside any project (the suite's folder): the user's own,
                 the favourites, the history of what was run
    profiles.py  the documentation profiles (by phase, by typology, by organisation): preferences an automation reads
    native.py    the program's own automations, made only of commands that exist

Nothing here knows the BIM model: what runs a flow on a document is model/automation.py, through model/commands.py —
the one registry of commands the window, the Concept, a saved automation and an AI all use. The same flows, library
and profiles serve another program of the suite (the CAD) with its own registry of commands.

An automation is data, never code: a step names a command by its id and gives it parameters; there is nothing in the
format that could carry a script."""
