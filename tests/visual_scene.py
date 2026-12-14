"""(0.713) A project to test AutoVisualSchedule on (tests/test_visual_*.py): rooms side by side on one storey, each
3,00 × 2,40 m inside (20 cm walls), with worktops whose sizes are written here:

- IS 1 «Casa de banho»: a base unit 1,20 m against its north wall, a worktop on it — 1,20 × 0,601 × 0,03 at 0,90;
- IS 2 «Casa de banho»: the same, turned: against its east wall (along y) — the same model as IS 1;
- IS 3 «Instalação sanitária»: two base units in L in its north-east corner — a worktop in L;
- IS 4 «Instalação sanitária»: the L mirrored, in its north-west corner;
- IS 5 «Casa de banho»: as IS 1, and a sink set in its worktop — a cut-out (the fixture's): like IS 1 but not the
  same;
- «Cozinha»: a base unit 1,20 m and its worktop (not a sanitary room's).

Each room is its own wall loop, 4 m apart along x."""

import numpy as np

from arqbim.core import cabinets as core_cab
from arqbim.ifc import catalog
from arqbim.model import bim
from arqbim.model.document import Document

STEP = 4.0                      # m between the rooms' west walls
W, D = 3.2, 2.6                 # between axes: 3,00 × 2,40 inside


def _room(doc, k, name):
    x = k * STEP
    bim.add_wall_loop(doc, [np.array(p) for p in ((x, 0.0, 0.0), (x + W, 0.0, 0.0), (x + W, D, 0.0),
                                                   (x, D, 0.0))], catalog.BY_KEY["parede_alv_20"])
    return bim.add_room(doc, (x + W / 2.0, D / 2.0), name)


def base(doc, back, angle, width):
    return bim.add_cabinet(doc, np.array((back[0], back[1], 0.0)), angle, core_cab.Cabinet.of("base", width=width))


def scene():
    """(doc, {name: worktop GlobalId}, {name: room GlobalId})."""
    doc = Document()
    rooms, tops = {}, {}
    inside = 0.1                                       # (the wall's half thickness)
    # IS 1: against the north wall (its face at y = D - 0.1), x along −x (its front looks south)
    rooms["is1"] = _room(doc, 0, "Casa de banho")
    tops["is1"] = bim.add_worktop(doc, [base(doc, (1.6, D - inside), 180.0, 1.2)])
    # IS 2: against the east wall, along y (turned 90°)
    rooms["is2"] = _room(doc, 1, "Casa de banho")
    x = STEP + W - inside
    tops["is2"] = bim.add_worktop(doc, [base(doc, (x, 1.3), 90.0, 1.2)])
    # IS 3: an L in the north-east corner: 1,40 along the north wall, 1,00 down the east wall
    rooms["is3"] = _room(doc, 2, "Instalação sanitária")
    x0, x1, y1 = 2 * STEP + inside, 2 * STEP + W - inside, D - inside
    a = base(doc, (x1 - 0.7, y1), 180.0, 1.4)
    b = base(doc, (x1, y1 - 0.6 - 0.5), 90.0, 1.0)
    tops["is3"] = bim.add_worktop(doc, [a, b])
    # IS 4: the same L mirrored, in the north-west corner
    rooms["is4"] = _room(doc, 3, "Instalação sanitária")
    x0 = 3 * STEP + inside
    a = base(doc, (x0 + 0.7, y1), 180.0, 1.4)
    b = base(doc, (x0, y1 - 0.6 - 0.5), 270.0, 1.0)
    tops["is4"] = bim.add_worktop(doc, [a, b])
    # IS 5: a base unit 1,60 with a sink set in it (cut-out)
    rooms["is5"] = _room(doc, 4, "Casa de banho")
    x = 4 * STEP + 1.6
    cab = base(doc, (x, D - inside), 180.0, 1.2)
    tops["is5"] = bim.add_worktop(doc, [cab])
    bim.add_fixture(doc, np.array((x, D - inside, 0.0)), "kitchen_sink", 180.0)
    # the kitchen: its worktop is not a sanitary room's
    rooms["kitchen"] = _room(doc, 5, "Cozinha")
    tops["kitchen"] = bim.add_worktop(doc, [base(doc, (5 * STEP + 1.6, D - inside), 180.0, 1.2)])
    return doc, tops, rooms
