"""Clash detection between the disciplines (0.149, Phase 6, step 6: «coordenação: deteção de conflitos entre
disciplinas, relatório»): the installations against the structure (a pipe through a beam, a duct in a column),
the installations against each other (a duct crossing a pipe — not the pieces of one run, which touch), and, if
asked, against the walls (where an opening is needed). Read from the shapes on screen (world coordinates), never
kept: a clash is a pair of elements and a point where they go into each other.

The report: an HTML page with the clashes, for the meeting."""

import html
from dataclasses import dataclass

import numpy as np

from ..core import clash as core_clash
from ..core.appliances import RAIN_CHAMBER
from ..i18n import t

DISCIPLINES = {
    "structure": ("IfcColumn", "IfcBeam", "IfcSlab", "IfcFooting", "IfcPile"),
    "walls": ("IfcWall", "IfcWallStandardCase", "IfcCurtainWall"),
    "services": ("IfcPipeSegment", "IfcPipeFitting", "IfcDuctSegment", "IfcDuctFitting", "IfcCableCarrierSegment",
                 "IfcCableCarrierFitting", "IfcAirTerminal", "IfcUnitaryEquipment", "IfcTank", "IfcPump",
                 "IfcDistributionChamberElement"),
}
CHAMBER = "IfcDistributionChamberElement"       # (0.731) the drains go through it: that is what it is there for
PAIRS = (("services", "structure"), ("services", "services"), ("services", "walls"))
DEFAULT_PAIRS = (("services", "structure"), ("services", "services"))


@dataclass
class Clash:
    a: str                  # GlobalIds (a < b when both are of one discipline)
    b: str
    point: np.ndarray       # (3,) where they go into each other
    pair: tuple             # the disciplines' keys
    key: str = ""           # "a|b": the same clash from one search to the next

    def __post_init__(self):
        self.key = "|".join(sorted((self.a, self.b)))


def _members(doc, discipline, storey):
    out = []
    for o in doc.objects.values():
        if o.is_bim and o.ifc_class in DISCIPLINES[discipline] and (storey is None or o.storey == storey):
            box = o.mesh.bounds()
            if box is not None and len(o.mesh.tris) and not (o.ifc_class == "IfcPipeFitting" and doc.ifc.kind_of(o.id) == "pipe_piece"):
                # (0.739: a cleanout stands on its pipe)
                out.append((o.id, np.asarray(box[0], float), np.asarray(box[1], float), o))
    return out


def _neighbours(doc, guid):
    """The elements connected to this one by a port, and through a fitting next to it (the pieces of one run)."""
    try:
        near = set()
        for port in doc.ifc.ports_of(doc.ifc.by_guid(guid)):
            other = doc.ifc.connected(port)
            owner = doc.ifc.owner_of(other) if other is not None else None
            if owner is not None:
                near.add(owner.GlobalId)
                if owner.is_a("IfcFlowFitting"):
                    for p2 in doc.ifc.ports_of(owner):
                        o2 = doc.ifc.connected(p2)
                        w2 = doc.ifc.owner_of(o2) if o2 is not None else None
                        if w2 is not None:
                            near.add(w2.GlobalId)
        return near
    except Exception:
        return set()


def _of_the_gutters(doc):
    """(0.741) {a gutter: what hangs from it}: its outlets, the pipes they go into — they go through its bottom —, its own downpipes."""
    out = {}
    for o in doc.objects.values():
        if not getattr(o, "is_bim", False):
            continue
        if o.ifc_class == "IfcWasteTerminal":
            host = (doc.ifc.rain_params(o.id) or {}).get("host")
            if host:
                out.setdefault(host, set()).update({o.id} | _neighbours(doc, o.id))
        elif o.ifc_class == "IfcPipeSegment" and doc.ifc.kind_of(o.id) == "gutter":
            out.setdefault(o.id, set()).update(e.GlobalId for _end, e in doc.ifc.downpipes_of(o.id))
    return out


def _water(doc, o):
    """(0.742) Whose water a pipe or a chamber takes: "drains" | "rain" | None (another's) — a pipe of one through the other's chamber is a clash."""
    if o.ifc_class == CHAMBER:
        return "rain" if doc.ifc._params(doc.ifc.by_guid(o.id)).get("Aparelho") == RAIN_CHAMBER else "drains"
    if o.ifc_class not in ("IfcPipeSegment", "IfcPipeFitting"):
        return None
    system = doc.ifc.system_of(o.id)
    return "drains" if system in ("sewage", "waste") else "rain" if system == "rain" else None


def _in_a_chamber(boxes, point):
    """(0.731) Whether two drains meet in one of their chambers: they end at its walls, the water goes through it open."""
    return any(all(lo[k] - 1e-6 <= point[k] <= hi[k] + 1e-6 for k in range(3)) for lo, hi in boxes)


def find(doc, pairs=DEFAULT_PAIRS, storey=None, of=None, skip=()):
    """The clashes of these pairs of disciplines (of a storey, or all): [Clash], in the order found (by pair). (0.752) of: only those of these
    installations (GlobalIds) with anything; skip: IFC classes left out."""
    out, seen = [], set()
    cache, hung = {}, _of_the_gutters(doc) if ("services", "services") in pairs else {}
    boxes = {}
    for o in doc.objects.values():
        if getattr(o, "is_bim", False) and o.ifc_class == CHAMBER and o.mesh.bounds() is not None:
            boxes.setdefault(_water(doc, o), []).append(o.mesh.bounds())
    for x, y in pairs:
        xs, ys = _members(doc, x, storey), _members(doc, y, storey)
        if skip:
            xs, ys = ([m for m in side if m[3].ifc_class not in skip] for side in (xs, ys))
        if of is not None:
            xs = [m for m in xs if m[0] in of]
        if not xs or not ys:
            continue
        lo_y = np.array([m[1] for m in ys])
        hi_y = np.array([m[2] for m in ys])
        for ga, la, ha, oa in xs:
            near = np.flatnonzero(np.all(la < hi_y - core_clash.MARGIN, axis=1) & np.all(lo_y < ha - core_clash.MARGIN,
                                                                                         axis=1))
            for k in near:
                gb, _lb, _hb, ob = ys[k]
                if ga == gb or (x == y and ga > gb and of is None):
                    continue
                key = "|".join(sorted((ga, gb)))
                if key in seen:
                    continue
                if x == "services" and y == "services":
                    if (oa.ifc_class == CHAMBER) != (ob.ifc_class == CHAMBER) and _water(doc, oa) == _water(doc, ob):
                        continue
                    if ga not in cache:
                        cache[ga] = _neighbours(doc, ga)
                    if gb in cache[ga] or gb in hung.get(ga, ()) or ga in hung.get(gb, ()):
                        continue
                point = core_clash.clash((oa.mesh.verts, oa.mesh.tris), (ob.mesh.verts, ob.mesh.tris))
                if point is not None:
                    seen.add(key)
                    if boxes and x == y == "services":
                        water = _water(doc, oa)
                        if water is not None and water == _water(doc, ob) and _in_a_chamber(boxes.get(water, ()), point):
                            continue
                    out.append(Clash(ga, gb, np.asarray(point, float), (x, y)))
    return out


STATUSES = ("new", "active", "resolved", "approved")


def updated_status(old, clashes):
    """(0.150) The statuses after a search: a clash seen for the first time is new; one seen before, active (an
    approved one stays approved); one no longer there is resolved (an approved one too). {key: status}."""
    now = {c.key for c in clashes}
    out = {}
    for key in now:
        before = old.get(key)
        out[key] = "approved" if before == "approved" else ("new" if before in (None, "resolved") else "active")
    for key, before in old.items():
        if key not in now:
            out[key] = "resolved"
    return out


class SetClashStatus:
    """The clashes' statuses changed (a search, an approval): one undo step."""

    def __init__(self, after, label):
        self.after, self.label = dict(after), label
        self.before = None

    def do(self, doc):
        if self.before is None:
            self.before = dict(doc.clash_status)
        doc.clash_status = dict(self.after)

    def undo(self, doc):
        doc.clash_status = dict(self.before)


def pair_text(pair):
    return " × ".join(t("discipline." + d) for d in pair)


def report_html(doc, clashes, title, statuses=None):
    """The clashes as an HTML page: the project, the date, how many, and a row for each (the two elements, the
    disciplines, where, the status)."""
    from .notes import now
    rows = []
    for k, c in enumerate(clashes, 1):
        a, b = doc.get(c.a), doc.get(c.b)
        status = (statuses or {}).get(c.key, "")
        rows.append("<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            k, html.escape(a.name if a else c.a), html.escape(b.name if b else c.b), html.escape(pair_text(c.pair)),
            "{:.2f}; {:.2f}; {:.2f}".format(*c.point).replace(".", ","),
            html.escape(t("clashstatus." + status) if status else "")))
    head = "".join("<th>{}</th>".format(html.escape(t(k))) for k in ("clash.col.n", "clash.col.a", "clash.col.b",
                                                                     "clash.col.pair", "clash.col.where",
                                                                     "clash.col.status"))
    return ("<!doctype html><html><head><meta charset='utf-8'><title>{t}</title><style>body{{font-family:sans-serif;"
            "margin:24px}}table{{border-collapse:collapse}}td,th{{border:1px solid #bbb;padding:4px 8px}}"
            "th{{background:#eee}}</style></head><body><h1>{t}</h1><p>{when} — {n}</p><table><tr>{head}</tr>{rows}"
            "</table></body></html>").format(t=html.escape(title), when=now().replace("T", " "),
                                             n=html.escape(t("clash.count", n=len(clashes))), head=head,
                                             rows="".join(rows))
