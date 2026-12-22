"""(0.722) What each clash of an installation asks for (docs/ARQSYNTH_AUTOMEP.md §7). The clashes are found by the
detector the program already had (model/clashes.py); this says which are a passage to foresee, which a pipe laid inside
a slab, which a beam or a column that is not to be drilled without the engineer. Nothing is moved, cut or drilled."""

from .graph import ERROR, NOTE, WARNING

SLABS = ("IfcSlab",)
MEMBERS = ("IfcBeam", "IfcColumn")
FOUNDATIONS = ("IfcFooting", "IfcPile")
WALLS = ("IfcWall", "IfcWallStandardCase", "IfcCurtainWall")
UPRIGHT = 1.0               # rise over run: a pipe as steep as this goes through a slab; a flatter one runs in it
LEVEL_OF = {"slab_passage": NOTE, "in_slab": WARNING, "member": ERROR, "foundation": WARNING, "bearing_wall": WARNING,
            "partition": NOTE, "services": ERROR, "other": WARNING}
CODES = ("member", "services", "in_slab", "foundation", "bearing_wall", "other", "slab_passage", "partition")


def goes_through(ways):
    """Does a run with segments of these ways — [(rise, run in plan)] — go up or down through a slab, and not along
    it?"""
    return any(abs(rise) >= UPRIGHT * run and abs(rise) > 1e-6 for rise, run in ways)


def classify(other_class, ways=(), bearing=False, service=False):
    """(code, level) of an installation that goes into an element of `other_class`. ways: those of the piece itself (a
    fitting: of the pipes joined to it); bearing: a load-bearing wall; service: the other is an installation too."""
    if service:
        code = "services"
    elif other_class in SLABS:
        code = "slab_passage" if goes_through(ways) else "in_slab"
    elif other_class in MEMBERS:
        code = "member"
    elif other_class in FOUNDATIONS:
        code = "foundation"
    elif other_class in WALLS:
        code = "bearing_wall" if bearing else "partition"
    else:
        code = "other"
    return code, LEVEL_OF[code]
