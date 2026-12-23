"""(0.740) What a change may have put out of date (docs/ARQSYNTH_AUTOCOORDINATION.md §4-B). Pure rules, no model.

`touched` says which modules are to be asked again after a change, `shown` whether a sheet's view shows what changed. Both
lean to the safe side: only what surely has nothing to do with a change is left out — a class or a marker not known here
touches every module."""

from .levels import MODULES

ALL = frozenset(MODULES)

FURNITURE = ("IfcFurniture", "IfcFurnishingElement", "IfcSystemFurnitureElement")
PIPES = ("IfcPipeSegment", "IfcPipeFitting", "IfcValve", "IfcFlowMeter")
POINTS = ("IfcOutlet", "IfcSwitchingDevice", "IfcLightFixture", "IfcJunctionBox", "IfcCableSegment", "IfcCableFitting",
          "IfcCableCarrierSegment", "IfcCableCarrierFitting", "IfcCommunicationsAppliance", "IfcAlarm", "IfcSensor",
          "IfcElectricDistributionBoard", "IfcProtectiveDevice")
DUCTS = ("IfcDuctSegment", "IfcDuctFitting", "IfcAirTerminal")
STEEL_IN = ("IfcReinforcingBar", "IfcReinforcingMesh")

# {class: the modules a change of one of these surely leaves as they are}
SPARED = {}
for _classes, _spared in (
        (FURNITURE, ("structure", "solar", "dimensions", "sheets")),
        (PIPES, ("finishes", "furniture", "structure", "telecom", "dimensions", "sheets")),
        (POINTS, ("finishes", "furniture", "structure", "dimensions", "sheets")),
        (DUCTS, ("finishes", "furniture", "structure", "dimensions", "sheets")),
        (STEEL_IN, ("finishes", "furniture", "services", "networks", "electricity", "telecom", "hvac", "solar", "gas",
                    "rain", "dimensions", "sheets"))):
    for _class in _classes:
        SPARED[_class] = frozenset(_spared)

# the change set's markers (model/document.py) that say what kind of thing changed; one that is not here: everything
VIEWS, DIMS, GRID, STOREY = "__views__", "__dims__", "__grid__", "__storey__"
MARKS = {**{m: frozenset() for m in ("__guides__", "__notes__", "__images__", "__cad__", "__clouds__", "__concept__",
                                     "__links__")},
         STOREY: frozenset(),                           # (the storey drawn on: a storey that is new or moved is seen apart)
         DIMS: frozenset(("dimensions",)),
         GRID: frozenset(("structure", "dimensions", "documents", "maps"))}
OF_VIEWS = frozenset(("dimensions", "details", "documents", "maps", "sheets"))


def touched(classes, sketches=False, marks=()):
    """The modules a change may have put out of date. classes: the IFC classes of what changed or went (None among them:
    one that is not known); sketches: something drawn that is not IFC did; marks: the change set's markers. Nothing at all
    told — a setting, a circuit, a room's name changed —: every module."""
    marks = set(marks)
    if not classes and not sketches and not marks:
        return ALL
    out = set()
    for c in set(classes):
        out |= ALL - SPARED.get(c, frozenset())
    if sketches:
        out.add("dimensions")
    if VIEWS in marks:
        # (the views, the sheets and the dimensions change together, with both markers; the first alone is also how a list
        # of settings says it changed)
        out |= OF_VIEWS if DIMS in marks else ALL
        marks.discard(VIEWS)
    for m in marks:
        out |= MARKS.get(m, ALL)
    return frozenset(out)


# ---------------------------------------------------------------- the sheets

NO, MAY, SURE = 0, 1, 2
OF_STOREY = ("plan", "structure", "structure_below")
OF_ELEMENT = ("rebar", "rebar_cut")
OF_BUILDING = ("IfcWall", "IfcSlab", "IfcRoof", "IfcColumn", "IfcBeam", "IfcDoor", "IfcWindow", "IfcStair", "IfcCurtainWall",
               "IfcSpace")


def shown(kind, ref, changes, storeys=(), classes=None):
    """Whether a sheet's view shows something of `changes` ([(element, its class, its storeys)]): SURE — a plan of its storey,
    a table of its kind —, MAY — a section, an elevation, a 3D view: it may be hidden or out of the cut —, or NO.
    storeys: those the view draws (a plan's, with the one under it); classes: a table's classes, None: read from more than
    its elements."""
    if not changes:
        return NO
    if kind in OF_STOREY or (kind == "detail" and storeys):
        return SURE if any(set(storeys or (ref,)) & set(s) for _g, _c, s in changes) else NO
    if kind in OF_ELEMENT:
        return SURE if any(g == ref for g, _c, _s in changes) else NO
    if kind == "schedule" and classes:
        if any(c in classes for _g, c, _s in changes):
            return SURE
        # (a room's areas and a door's wall change with the walls)
        return MAY if any(str(c).startswith(OF_BUILDING) for _g, c, _s in changes) else NO
    return MAY
