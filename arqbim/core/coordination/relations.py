"""(0.745) What one element has to do with the others (docs/ARQSYNTH_AUTOCOORDINATION.md §4-C). Pure rules, no model.

A `Link` says what hangs on an element (or what it hangs on) and what happens to it when the element changes:

    FOLLOWS   it changes by itself, in the same step (a window with its wall, a room's area)
    UPDATE    one command brings it up to date (a floor's tiles, the list of details)
    REVIEW    there is a decision to look at again (a bed against the wall, a pipe in it)
    READS     it reads the model: nothing to do (a schedule, a sheet)
    BESIDE    only told: a change of one does not change the other (the same type, the same group)

`walk` goes from link to link. It never goes round: an element is reached once, by the shortest way."""

from dataclasses import dataclass, field

FOLLOWS, UPDATE, REVIEW, READS, BESIDE = "follows", "update", "review", "reads", "beside"
HOWS = (FOLLOWS, UPDATE, REVIEW, READS, BESIDE)

# the tables worked out from the model name no class: (what they are of, the tables asked whether they have a line of it)…
ASKED_TABLES = (
    (("IfcDistributionElement",), ("water", "water_pressure", "hot_water", "hot_wait", "drains", "rain", "pipe_fittings", "pipe_pieces")),
    (("IfcWall", "IfcSlab", "IfcRoof", "IfcWindow", "IfcDoor", "IfcCurtainWall"), ("thermal", "sound")),
    (("IfcRoof",), ("carpentry", "tiles")),
    (("IfcBeam", "IfcColumn", "IfcMember", "IfcPlate", "IfcMechanicalFastener"), ("steel", "bolts", "erection")),
)
# …and those that count every one there is
COUNTED_TABLES = (
    (("IfcOutlet", "IfcSwitchingDevice", "IfcJunctionBox", "IfcElectricDistributionBoard", "IfcLightFixture", "IfcCableCarrierSegment"),
     ("electrical",)),
)
BOUGHT = ("mep_quantities", "mep_budget")       # of the networks' pieces, those to be bought: not what exists already, nor another option's

# what a link is of, in the order it is told
GROUPS = ("openings", "rooms", "walls", "slabs", "roofs", "structure", "pieces", "finishes", "furniture", "services", "others",
          "dimensions", "details", "maps", "documents", "tables", "sheets", "notes", "sets", "type", "storey")

_GROUP_OF = (
    (("IfcDoor", "IfcWindow", "IfcOpeningElement", "IfcCurtainWall"), "openings"),
    (("IfcSpace",), "rooms"),
    (("IfcWall",), "walls"),
    (("IfcSlab",), "slabs"),
    (("IfcRoof",), "roofs"),
    (("IfcColumn", "IfcBeam", "IfcFooting", "IfcPile"), "structure"),
    (("IfcReinforcing", "IfcElementAssembly", "IfcMember", "IfcPlate", "IfcFastener", "IfcMechanicalFastener", "IfcRailing",
      "IfcStair", "IfcRamp"), "pieces"),
    (("IfcCovering",), "finishes"),
    (("IfcFurniture", "IfcFurnishingElement", "IfcSystemFurnitureElement"), "furniture"),
    (("IfcPipe", "IfcValve", "IfcFlow", "IfcOutlet", "IfcSwitchingDevice", "IfcLightFixture", "IfcJunctionBox", "IfcCable",
      "IfcCommunicationsAppliance", "IfcAlarm", "IfcSensor", "IfcElectric", "IfcProtectiveDevice", "IfcDuct", "IfcAirTerminal",
      "IfcSanitaryTerminal", "IfcUnitaryEquipment", "IfcTank", "IfcPump", "IfcSolarDevice", "IfcWasteTerminal", "IfcStackTerminal",
      "IfcFireSuppressionTerminal", "IfcDistribution", "IfcBoiler", "IfcSpaceHeater", "IfcFan", "IfcInterceptor"), "services"))

# the program's own way of tying one element to another: a parameter of the one that hangs, with the other's GlobalId in it.
# These are made again, or put in place again, by the change itself (IfcCommand's follow-ups); a parameter that is not here is
# somebody's note of how it was placed: nobody moves it by itself
FOLLOWED = frozenset(("Parede", "Origem", "Hospedeiro", "Hospedeiros", "Cobertura", "Armadura", "BaseLaje", "TopoLaje",
                      "TopoCobertura", "Apoia", "Apoia2", "PilarA", "PilarB", "Viga", "Vigas", "Estrutura", "Tubo", "Calha"))
# …but laid in a room: the room's outline changes by itself, what is laid in it is not laid again until asked
OF_A_ROOM = {"finishes": UPDATE}
# what goes with an element that is only reshaped
ON_ITS_FACES = ("finishes", "pieces", "others")
# {(class, parameter)}: here the element named is a piece of the one that names it
OWNS = frozenset((("IfcWall", "Estrutura"), ("IfcStair", "Vigas"), ("IfcStairFlight", "Vigas")))


@dataclass
class Link:
    group: str
    how: str
    guid: str = ""              # the element at the other end ("" when it is not one: a dimension, a sheet, a schedule)
    text: str = ""
    place: str = ""
    elements: list = field(default_factory=list)    # what is chosen in the view with it, when it is not one element
    view: tuple = ()            # where it is seen: ("plan", storey), ("sheet", uid)…
    reshaped: bool = False      # it stays where it is and only its shape changes (a wall joined to it, or cut by it): what is
                                # laid on it goes with it, and it leads no further

    def key(self):
        return self.guid or (self.group, self.text, self.view)

    def to_dict(self):
        return {"group": self.group, "how": self.how, "element": self.guid, "text": self.text, "place": self.place,
                "elements": list(self.elements), "view": [str(x) for x in self.view]}


def group_of(ifc_class):
    """What an element is told among."""
    for classes, group in _GROUP_OF:
        if str(ifc_class).startswith(classes):
            return group
    return "others"


def how_tied(parameter, named_class, group):
    """What happens to an element (of `group`) that names another in one of its parameters, when that other changes."""
    if str(named_class) == "IfcSpace":
        return OF_A_ROOM.get(group, REVIEW)
    return FOLLOWS if parameter in FOLLOWED else REVIEW


def strongest(links):
    """One link for each thing, the one that says most of what happens to it; in the order they are told."""
    out = {}
    for link in links:
        other = out.get(link.key())
        if other is None or HOWS.index(link.how) < HOWS.index(other.how):
            out[link.key()] = link
    return sorted(out.values(), key=lambda k: GROUPS.index(k.group))


@dataclass
class Step:
    """An element reached: how far, through which, and the link that led there."""
    link: Link
    depth: int
    by: str


def walk(start, down, most=2000):
    """{GlobalId: Step} of what hangs on `start`, link after link, the nearest first. down(guid) -> [Link]. What is to be decided
    about (REVIEW) and what is only told do not lead on: nobody knows yet where they will be. `most`: elements reached at most."""
    out, todo, whole = {}, [(start, 0, False)], {start}      # (whole: those gone on from as things that move)
    while todo and len(out) < most:
        after = []
        for guid, depth, reshaped in todo:
            for link in down(guid):
                if not link.guid or link.guid == start or link.how == BESIDE:
                    continue
                if reshaped and (link.reshaped or link.how != FOLLOWS or link.group not in ON_ITS_FACES):
                    continue
                only, known = reshaped or link.reshaped, out.get(link.guid)
                if known is not None and HOWS.index(link.how) < HOWS.index(known.link.how):
                    out[link.guid] = Step(link, depth + 1, guid)        # (a floor's tiles: through the wall they go by themselves)
                if known is not None and (only or link.guid in whole):
                    continue
                out.setdefault(link.guid, Step(link, depth + 1, guid))
                if link.how in (FOLLOWS, UPDATE):
                    after.append((link.guid, depth + 1, only))
                    if not only:
                        whole.add(link.guid)
        todo = after
    return out


# ---------------------------------------------------------------- a change tried: what was said before it against what is said after

def _more(after, before):
    """Whether `after` names an element more times than `before` does."""
    left = list(before)
    for g in after:
        if g not in left:
            return True
        left.remove(g)
    return False


def compare(before, after):
    """([Row] new with the change, or worse with it, [Row] that would be gone) of two readings of the list (levels.Row)."""
    same = [(r.module, r.level, r.code, r.text, r.place, tuple(sorted(r.elements))) for r in before]
    was, new = {}, []
    for r in before:
        was.setdefault((r.module, r.level, r.code, r.place), []).append(r)
    kept = set()
    for r in after:
        key = (r.module, r.level, r.code, r.place)
        kept.add(key)
        if (r.module, r.level, r.code, r.text, r.place, tuple(sorted(r.elements))) in same:
            continue
        mine = [g for x in was.get(key, ()) for g in x.elements]
        if key in was and mine and not _more(r.elements, mine) and len(r.elements) < len(mine):
            continue                                    # (the same trouble, with fewer in it)
        new.append(r)
    return new, [r for key, rows in was.items() if key not in kept for r in rows]
