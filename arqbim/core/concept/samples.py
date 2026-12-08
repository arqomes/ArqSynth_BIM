"""(0.661) Concepts made by a recipe, always the same: the reference T3 house the tests and the window's «Exemplo»
use (the request's programme: 12 rooms, 161 m²), and plans of any number of rooms to measure the engine with. The
areas are test data, not a regulation's."""

from . import library
from .data import EXTERIOR, BoundaryRule, Concept, Relation, Space, Zone, pair_key

# the reference house: key -> (template, name, area wanted, x0, y0, x1, y1) — metres, a boundary is a wall's axis
# The areas wanted are clear areas (inside the walls). The rectangles are sized for them with the usual walls — the
# exterior one 33,5 cm, the interior one 15 cm, each half inside the room: a 1,10 m clear corridor is 1,25 m between
# axes — so that every room comes out within 5 % of its area and no narrower than its template asks.
T3 = (
    ("garagem", "garagem", "Garagem", 24.0, 0.0, 0.0, 5.05, 5.25),
    ("sala", "sala_estar", "Sala de estar", 25.0, 5.05, 0.0, 10.1, 5.25),
    ("jantar", "sala_jantar", "Sala de jantar", 15.0, 10.1, 0.0, 13.2, 5.25),
    ("cozinha", "cozinha", "Cozinha", 14.0, 13.2, 0.0, 16.25, 5.25),
    ("patio", "patio", "Pátio exterior", 15.0, 16.25, 0.0, 19.1, 5.25),
    ("circulacao", "circulacao", "Circulação", 10.0, 3.55, 5.25, 12.45, 6.5),
    ("lavandaria", "lavandaria", "Lavandaria", 6.0, 12.45, 5.25, 14.5, 8.8),
    ("suite", "suite", "Suite", 18.0, 0.0, 5.25, 3.55, 10.9),
    ("is_comum", "is_comum", "I.S. comum", 5.0, 3.55, 6.5, 6.2, 8.65),
    ("is_suite", "is_suite", "I.S. da suite", 5.0, 3.55, 8.65, 6.2, 10.9),
    ("quarto1", "quarto_duplo", "Quarto 01", 12.0, 6.2, 6.5, 9.25, 10.9),
    ("quarto2", "quarto_duplo", "Quarto 02", 12.0, 9.25, 6.5, 12.45, 10.9),
)
T3_SITE = [-3.0, -4.0, 22.0, 15.0]
# (room, room or EXTERIOR, kind, required)
T3_RELATIONS = (
    ("sala", EXTERIOR, "access", True),
    ("sala", "circulacao", "access", True),
    ("sala", "jantar", "access", True),
    ("jantar", "cozinha", "access", True),
    ("cozinha", "patio", "access", True),
    ("cozinha", "lavandaria", "adjacent", False),
    ("circulacao", "lavandaria", "access", True),
    ("circulacao", "garagem", "access", True),
    ("circulacao", "suite", "access", True),
    ("suite", "is_suite", "access", True),
    ("circulacao", "is_comum", "access", True),
    ("circulacao", "quarto1", "access", True),
    ("circulacao", "quarto2", "access", True),
    ("quarto1", "is_comum", "near", False),
    ("is_comum", "cozinha", "apart", False),
)
T3_ZONES = (("social", ("sala", "jantar")), ("servico", ("cozinha", "lavandaria", "garagem")),
            ("privada", ("suite", "is_suite", "is_comum", "quarto1", "quarto2")), ("circulacao", ("circulacao",)),
            ("exterior", ("patio",)))
# how far each room's sketch is from the plan in t3_house(sketch=True): the same crooked sketch every time
_NUDGES = ((0.08, -0.06, 0.10, 0.05), (-0.07, 0.09, -0.05, -0.08), (0.05, 0.04, -0.09, 0.07),
           (-0.10, -0.03, 0.06, -0.06), (0.09, 0.07, -0.04, 0.10))


def t3_house(sketch=False, regular=True):
    """The reference T3 house as a Concept: its 12 rooms with the areas wanted, zones, relations, the living and
    dining rooms as one open space (a virtual boundary between them) and the site. sketch: the rooms as a hand's
    first go — a little off, two of them bubbles — and no regular geometry; else to scale, with their regular
    rectangles (regular) or only drawn."""
    concept = Concept(typology=library.HOUSE.key, mode="free" if sketch else "dimensioned")
    concept.site.rect = list(T3_SITE)
    zones = {}
    for kind, rooms in T3_ZONES:
        zone = Zone(uid="z_" + kind, name=library.ZONE_KINDS[kind][0], kind=kind, color=library.colour_of(kind))
        concept.zones[zone.uid] = zone
        for room in rooms:
            zones[room] = zone.uid
    for index, (key, template, name, area, x0, y0, x1, y1) in enumerate(T3):
        tmpl = library.HOUSE.template(template)
        if sketch:
            n = _NUDGES[index % len(_NUDGES)]
            x0, y0, x1, y1 = x0 + n[0], y0 + n[1], x1 + n[2], y1 + n[3]
        space = Space(uid=key, name=name, code=tmpl.code, template=template, use=tmpl.use, zone=zones.get(key, ""),
                      x=(x0 + x1) / 2.0, y=(y0 + y1) / 2.0, w=x1 - x0, h=y1 - y0, target_area=area,
                      min_width=tmpl.min_width, ratio=tmpl.ratio, daylight=tmpl.daylight, facade=tmpl.facade,
                      privacy=tmpl.privacy, exterior=tmpl.exterior)
        if sketch and key in ("sala", "suite"):
            space.shape = "ellipse"
        elif not sketch and regular:
            space.rect = [x0, y0, x1, y1]
        concept.spaces[key] = space
    for index, (a, b, kind, required) in enumerate(T3_RELATIONS):
        rel = Relation(uid="r{:02d}".format(index), a=a, b=b, kind=kind, required=required)
        if kind == "apart":
            rel.min_dist = 1.0
        if b == EXTERIOR:                               # (0.662) the way in by the corner: the façade free for windows
            rel.position = 0.15
        concept.relations[rel.uid] = rel
    concept.boundaries[pair_key("sala", "jantar")] = BoundaryRule(kind="virtual")
    return concept


def grid_plan(count, columns=None, width=3.5, depth=4.0, corridor=1.4, crooked=0.0):
    """A plan of `count` rooms to measure with: rows of rooms either side of corridors, each room with a door to
    its corridor and the corridors joined at one end. crooked: each room's sketch that much off (m), always the
    same way."""
    columns = columns or max(2, int(round((count / 2.0) ** 0.5 * 2)))
    concept = Concept(mode="dimensioned")
    made, row, y = 0, 0, 0.0
    spine = None
    while made < count:
        left = count - made
        hall = None
        if left > 2:
            hall = Space(uid="c{:03d}".format(row), name="Circulação {}".format(row + 1), use="circulacao",
                         x=columns * width / 2.0, y=y + depth + corridor / 2.0, w=columns * width, h=corridor,
                         target_area=columns * width * corridor)
            concept.spaces[hall.uid] = hall
            made += 1
            if spine is not None:
                concept.relations["s{:03d}".format(row)] = Relation(uid="s{:03d}".format(row), a=spine, b=hall.uid,
                                                                  kind="near", required=False, max_dist=50.0)
            spine = hall.uid
        for band in (0, 1):
            y0 = y if band == 0 else y + depth + corridor
            for col in range(columns):
                if made >= count:
                    break
                k = made
                off = crooked * (((k * 7) % 5) - 2) / 2.0
                room = Space(uid="r{:03d}".format(k), name="Sala {}".format(k + 1), use="escritorio",
                             x=col * width + width / 2.0 + off, y=y0 + depth / 2.0 - off, w=width, h=depth,
                             target_area=width * depth)
                concept.spaces[room.uid] = room
                made += 1
                if hall is not None:
                    concept.relations["a{:03d}".format(k)] = Relation(uid="a{:03d}".format(k), a=hall.uid,
                                                                      b=room.uid, kind="access")
        y += 2 * depth + corridor
        row += 1
    return concept
