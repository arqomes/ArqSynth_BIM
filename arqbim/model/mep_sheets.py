"""(0.732) The installations' drawings on sheets (docs/ARQSYNTH_AUTOMEP.md §7-I): each network's plans, its scheme and its isometric, the
boards' single-line diagram and the tables of what was worked out; (0.753, §7-X) the rooms' walls with their pipes, the cuts in front of
the risers and the details of what is joined, all the networks of water and gas in each.

A sheet keeps no drawing: each is a detail view whose parent is one of mep_drawings.KINDS, made from the model when it is looked at or
printed. What is on a sheet already is not put on another; a drawing there is nothing for any more goes, and its sheet with it when it
had nothing else. The sheets are the architect's: he moves, renames and adds as on any other."""

import re
from collections import Counter
from dataclasses import dataclass, field

from ..core.mep import states as st
from ..i18n import t
from . import drawings, mep_cuts, mep_size
from . import mep_drawings as md
from . import sheets as sh

WHAT = {"all": (md.COLD, md.HOT, md.DRAINS, md.VENTS, md.RAIN, md.REUSE, md.OUTLETS, md.LIGHTS, md.CIRCUITS, md.TELECOM, md.HVAC, md.SOLAR, md.GAS),
        "water": (md.COLD, md.HOT),
        "drains": (md.DRAINS, md.VENTS, md.RAIN, md.REUSE), "power": (md.OUTLETS, md.LIGHTS, md.CIRCUITS),
        "telecom": (md.TELECOM,), "hvac": (md.HVAC,), "solar": (md.SOLAR,), "gas": (md.GAS,)}
DRAWN = {"all": md.KINDS, "plans": (md.PLAN,), "diagrams": (md.SCHEME, md.ISO), "walls": (md.WALL,), "cuts": (md.CUT,), "details": (md.DETAIL,)}
SCALES = (100, 200, 500)                    # the first of them that goes on a sheet, when none is asked for (mep_cuts.SCALES: the others')
PAPERS = ("A3", "A2", "A1", "A0")
TABLES = (("water", (md.COLD, md.HOT)), ("drains", (md.DRAINS,)), ("rain", (md.RAIN,)), ("circuits", (md.OUTLETS, md.LIGHTS, md.CIRCUITS)))


@dataclass
class Item:
    """A drawing to go on a sheet: a view of KINDS, a table, the single-line diagram."""
    kind: str
    ref: str
    name: str
    uid: str = ""                           # its detail view's, when there is one
    size: tuple = None                      # mm on paper, its name counted
    extent: tuple = None                    # a table's (sheets.extent): how large it is depends on the sheet
    scale: int = None


@dataclass
class Page:
    name: str
    paper: str
    items: list


@dataclass
class Plan:
    pages: list = field(default_factory=list)
    there: list = field(default_factory=list)           # [Item] on a sheet already
    gone: list = field(default_factory=list)            # [uid] the views there is nothing for any more
    sheets_gone: list = field(default_factory=list)     # [uid] the sheets left with nothing, or made again
    scale: int = None
    paper: str = ""
    asked: str = ""                         # the paper asked for
    larger: list = field(default_factory=list)          # [Page] on a larger paper than the others
    outsize: list = field(default_factory=list)         # [Item] that go on no paper at the scale asked for
    loose: list = field(default_factory=list)           # [name] the fixtures that are on no wall's elevation (0.753)

    @property
    def idle(self):
        return not (self.pages or self.gone or self.sheets_gone)


def _wanted(doc, what, drawn, vents):
    """[(kind, ref)] of the drawings asked for that there is something for. Those of the networks together go with all of them — or with
    some, when they are asked for by themselves: then the ones with something of these."""
    out = []
    for kind, ref in md.views(doc):
        which = ref.partition("|")[0]
        if kind not in DRAWN[drawn]:
            continue
        if kind in md.TOGETHER:
            if what == "all" or drawn != "all" and mep_cuts.sets_of(doc, kind, ref) & set(WHAT[what]):
                out.append((kind, ref))
        elif which in WHAT[what] and (vents or which != md.VENTS):
            out.append((kind, ref))
    return out


def _tables(doc, what):
    """[(kind, ref, name)] of the tables with something worked out in them, and of the single-line diagram."""
    from .rain_calc import gutters
    done = {md.SET_OF.get(net.system) for net in mep_size.report(doc).nets if net.calc != st.NONE}     # (no table of what nobody worked out)
    done |= {md.RAIN} if gutters(doc) else set()
    done |= set(md.WIRED) if doc.ifc.circuits() else set()
    out = [("schedule", key, t("sched.cat." + key)) for key, sets in TABLES if set(sets) & set(WHAT[what]) & done]
    return out + ([("unifilar", "", t("mep.sh.unifilar"))] if set(WHAT[what]) & set(md.WIRED) & done else [])


def _any_of(doc, sheet, asked, what, tables):
    """Whether a sheet has a drawing, or a table, of those asked for now."""
    details = {d.uid: tuple(d.parent[:2]) for d in doc.details}
    sets = dict(TABLES)
    return any(details.get(v.ref) in asked if v.kind == "detail" else tables and set(sets.get(v.ref, md.WIRED)) & set(WHAT[what]) for v in sheet.views)


def _labels():
    names = [t("mep.dr.set." + which) for which in md.SETS]
    return {t("mep.sh." + label, name=name) for label in ("plans", "diagrams", "scheme", "iso") for name in names} | {
        t("mep.sh.tables"), t("mep.sh.unifilar"), t("mep.sh.cuts"), t("mep.sh.details")}


def _our_name(name):
    name = re.sub(r" \(\d+\)$", "", name)
    return name in _labels() or re.fullmatch(re.escape(t("mep.sh.walls", name="\0")).replace(re.escape("\0"), ".+"), name) is not None


def _ours(doc, sheet):
    """Whether a sheet is still as this module made it: called so, with nothing but its drawings, and nobody wrote on it."""
    details = {d.uid: d for d in doc.details}
    if not _our_name(sheet.name):
        return False
    return bool(sheet.views) and not sheet.imports and not sheet.revisions and all(
        v.kind == "detail" and v.ref in details and details[v.ref].parent[0] in md.KINDS
        or v.kind == "unifilar" or v.kind == "schedule" and v.ref in dict(TABLES) for v in sheet.views)


def _template(doc):
    """The title block of the project's last sheet: they are all alike."""
    return doc.sheets[-1].template if doc.sheets and doc.sheets[-1].template in sh.TEMPLATES else "full"


def _room(doc, paper, template):
    _x, _y, w, h = sh.view_area(sh.Sheet("", paper, template=template), len(doc.title_block.get(sh.EXTRA_KEY) or ()))
    return w, h


def _size(drawing, scale):
    found = sh.extent(drawing)
    return None if found is None else sh._size_at(found, scale)


def _fits(size, room):
    return size[0] <= room[0] and size[1] <= room[1]


def plan(doc, what="all", drawn="all", vents=False, scale=0, paper="", tables=True, again=False):
    """The Plan: what goes on which sheet. scale: N of 1:N, 0: the first of SCALES that goes on a sheet; paper "": the smallest that
    takes the plans; again: the sheets with only these drawings on them made anew."""
    out, template = Plan(asked=paper), _template(doc)
    alive = set(md.views(doc))
    out.gone = [d.uid for d in doc.details if d.parent[0] in md.KINDS and tuple(d.parent[:2]) not in alive]
    asked = {(kind, ref) for kind, ref in _wanted(doc, what, drawn, vents)}
    ours = [s for s in doc.sheets if _ours(doc, s)]
    out.sheets_gone = [s.uid for s in ours if all(v.ref in out.gone for v in s.views) or again and _any_of(doc, s, asked, what, tables)]
    kept = [s for s in doc.sheets if s.uid not in out.sheets_gone]
    placed = {(v.kind, v.ref) for s in kept for v in s.views}
    have = {tuple(d.parent[:2]): d for d in doc.details if d.parent[0] in md.KINDS}
    todo = []
    for kind, ref in _wanted(doc, what, drawn, vents):
        which, _bar, storey = ref.partition("|")
        one = have.get((kind, ref))
        item = Item(kind, ref, one.name if one is not None else md.name_of(doc, kind, which, storey), one.uid if one is not None else "")
        (out.there if one is not None and ("detail", one.uid) in placed else todo).append(item)
    others = []
    for kind, ref, name in _tables(doc, what) if tables else ():
        (out.there if (kind, ref) in placed else others).append(Item(kind, ref, name, scale=sh.USUAL_SCALES.get(kind)))
    made = {}
    for item in todo:
        made[(item.kind, item.ref)] = drawings.of_view(doc, item.kind, item.ref, item.name)
    todo = [item for item in todo if made[(item.kind, item.ref)] is not None]
    papers = PAPERS[PAPERS.index(paper):] if paper in PAPERS else ("A4", *PAPERS) if paper == "A4" else PAPERS
    rooms = {p: _room(doc, p, template) for p in papers}
    scaled = [item for item in todo if item.kind not in (md.SCHEME, *md.TOGETHER)]
    choice = None
    for n in [scale] if scale else SCALES:
        sizes = {id(item): _size(md.framed(made[(item.kind, item.ref)], n, item.name), n) for item in scaled}
        fit = next((p for p in papers if all(_fits(s, rooms[p]) for s in sizes.values())), None)
        choice = (n, fit or papers[-1], sizes)
        if fit is not None:
            break
    out.scale, out.paper, sizes = choice
    for item in scaled:
        item.scale, item.size = out.scale, sizes[id(item)]
    for item in todo:
        if item.kind == md.SCHEME:                      # (a scheme is as large as its words ask, at any scale)
            item.scale, item.size = md.SCALE, _size(made[(item.kind, item.ref)], md.SCALE)
    for alike in _alike(todo):
        _scale(alike, made, papers[papers.index(out.paper):], rooms)
    if what == "all" and md.WALL in DRAWN[drawn]:
        out.loose = mep_cuts.without(doc)
    for item in others:
        item.extent = sh.extent(drawings.of_view(doc, item.kind, item.ref, item.name))
    names = {s.name for s in kept}
    for name, items in _groups(doc, todo, [item for item in others if item.extent is not None]):
        out.pages += _pages(name, items, names, papers[papers.index(out.paper):], rooms, out)
    return out


def _alike(todo):
    """[[Item]] of the drawings of the networks together that go at one scale: a room's plan and its walls, the cuts, the details."""
    out = {}
    for item in todo:
        if item.kind in md.TOGETHER:
            out.setdefault((item.kind, item.ref.partition("|")[0] if item.kind == md.WALL else ""), []).append(item)
    return list(out.values())


def _scale(items, made, papers, rooms):
    """The first of their scales they go on the first paper with — or on a larger one; the details, two on a sheet at the least."""
    sizes = {n: [_size(md.framed(made[(i.kind, i.ref)], n, i.name), n) for i in items] for n in mep_cuts.SCALES[items[0].kind]}
    fit = next(([(n, p) for n, found in sizes.items() if all(_fits(s, rooms[p]) for s in found)] for p in papers
                if any(all(_fits(s, rooms[p]) for s in found) for found in sizes.values())), [(list(sizes)[-1], papers[-1])])
    n = fit[0][0]
    if items[0].kind == md.DETAIL and len(items) > 1:
        n = next((n for n, p in fit if _sheets(sizes[n], rooms[p]) <= (len(items) + 1) // 2), fit[-1][0])
    for item, size in zip(items, sizes[n]):
        item.scale, item.size = n, size


def _sheets(sizes, room):
    """How many sheets with this room some drawings take, in their order (as _pages puts them)."""
    count, on = 1, []
    for size in sizes:
        if on and not _fits(sh._shelves(list(enumerate([*on, size])), room[0])[1], room):
            count, on = count + 1, []
        on.append(size)
    return count


def _on(item, room):
    """mm an item takes on a sheet with this room for its views: a table taller than that goes on in columns (sheets.folded)."""
    return item.size if item.extent is None else sh._size_at(sh.folded(item.extent, *room)[1], item.scale or 1)


def _groups(doc, todo, others):
    """[(what a sheet of some of them is called, [Item])]: a network's plans together, its scheme and isometric together, each room's
    plan and walls, the cuts, the details, the tables, the diagram."""
    def plans(name):
        return lambda items: t("mep.sh.plans", name=name)

    def diagrams(name):
        return lambda items: t("mep.sh." + ("diagrams" if len({i.kind for i in items}) > 1 else "scheme" if items[0].kind == md.SCHEME else "iso"),
                               name=name)
    out = []
    for which in md.SETS:
        mine = [item for item in todo if item.ref.partition("|")[0] == which]
        for name, kinds in ((plans, (md.PLAN,)), (diagrams, (md.SCHEME, md.ISO))):
            out.append((name(t("mep.dr.set." + which)), [item for item in mine if item.kind in kinds]))
    for room in dict.fromkeys(item.ref.partition("|")[0] for item in todo if item.kind == md.WALL):
        name = mep_cuts.room_name(doc, mep_cuts.found(doc).rooms[room])
        out.append((lambda items, name=name: t("mep.sh.walls", name=name), [i for i in todo if i.kind == md.WALL and i.ref.startswith(room + "|")]))
    for label, kind in (("cuts", md.CUT), ("details", md.DETAIL)):
        out.append((lambda items, label=label: t("mep.sh." + label), [item for item in todo if item.kind == kind]))
    for label, kind in (("tables", "schedule"), ("unifilar", "unifilar")):
        out.append((lambda items, label=label: t("mep.sh." + label), [item for item in others if item.kind == kind]))
    return [(name, items) for name, items in out if items]


def _pages(name_of, items, names, papers, rooms, out):
    """The sheets some drawings take, in their order, as many on each as it has room for."""
    pages = []
    for item in items:
        paper = next((p for p in papers if _fits(_on(item, rooms[p]), rooms[p])), None)
        if paper is None:
            out.outsize.append(item)
            paper = papers[-1]
        last = pages[-1] if pages else None
        if last is not None:
            both = papers[max(papers.index(last.paper), papers.index(paper))]
            _rows, size = sh._shelves([(k, _on(one, rooms[both])) for k, one in enumerate([*last.items, item])], rooms[both][0])
            if _fits(size, rooms[both]) and (both == last.paper or item.kind != md.PLAN):
                last.paper = both
                last.items.append(item)
                continue
        pages.append(Page("", paper, [item]))
    for page in pages:
        label = name_of(page.items)
        n, name = 1, label
        while name in names:
            n += 1
            name = "{} ({})".format(label, n)
        names.add(name)
        page.name = name
        if page.paper != papers[0]:
            out.larger.append(page)
    return pages


def make(doc, found):
    """The Plan made in one undo step (none when it has nothing to do). [uid] of the sheets made."""
    if found.idle:
        return []
    from .document import DetailView
    template = _template(doc)

    def change(d):
        d.sheets[:] = [s for s in d.sheets if s.uid not in found.sheets_gone]
        for sheet in d.sheets:
            sheet.views[:] = [v for v in sheet.views if not (v.kind == "detail" and v.ref in found.gone)]
        d.details[:] = [x for x in d.details if x.uid not in found.gone]
        there, made = {x.uid: x for x in d.details}, []
        for page in found.pages:
            views = []
            for item in page.items:
                if item.kind not in md.KINDS:
                    views.append(sh.Placed(item.kind, item.ref, item.scale))
                    continue
                view = there.get(item.uid)
                if view is None:
                    view = DetailView(item.name, (item.kind, item.ref), (0.0, 0.0, 1.0, 1.0), item.scale)
                    d.details.append(view)
                view.scale = item.scale
                views.append(sh.Placed("detail", view.uid, item.scale))
            sheet = sh.Sheet(page.name, page.paper, views, template=template)
            d.sheets.append(sheet)
            made.append(sheet.uid)
        return made
    return doc._views_command(t("mep.cmd.sheets"), change)


def words_of(found):
    """[line]: what is on each sheet, and what the architect should know of them."""
    lines = []
    for page in found.pages:
        scales = {item.scale if item.kind in md.TOGETHER else None for item in page.items}
        paper = "{}, 1:{}".format(page.paper, *scales) if len(scales) == 1 and None not in scales else page.paper
        lines.append("{} ({}): {}".format(page.name, paper, "; ".join(item.name for item in page.items)))
    if any(item.kind in (md.PLAN, md.ISO) for page in found.pages for item in page.items):
        lines.insert(0, t("mep.sh.scale", scale=found.scale, paper=found.paper))
    if found.pages and found.asked and found.paper != found.asked:
        lines.append(t("mep.sh.not_on", asked=found.asked, paper=found.paper))
    if found.larger and len(found.larger) < len(found.pages):
        lines.append(t("mep.sh.larger", names=", ".join(page.name for page in found.larger)))
    if found.outsize:
        lines.append(t("mep.sh.outsize", names=", ".join(item.name for item in found.outsize)))
    if found.loose:
        lines.append(t("mep.sh.loose", names=", ".join("{} {}".format(n, name) if n > 1 else name for name, n in Counter(found.loose).items())))
    if found.gone:
        lines.append(t("mep.sh.gone", n=len(found.gone)))
    return lines


def counts(found):
    """{kind, "room" of a room's plan, "table" of any other: how many there are to make}"""
    return Counter("room" if item.kind == md.WALL and item.ref.endswith("|") else item.kind if item.kind in md.KINDS else "table"
                   for page in found.pages for item in page.items)
