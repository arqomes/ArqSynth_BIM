"""(0.669) The linked blocks on the set's own drawings (docs/PLANO-VINCULO-DE-PROJETOS.md, step 4): a plan, a section,
an elevation or a 3D view of the set put on one of its sheets — or exported as PDF / DXF — draws the blocks where the
set says they are, as each block's own file draws them: its walls cut with their layers and their materials' hatches,
its doors with their swing, its rooms' names and areas.

How: a block is drawn by the drawing code itself (drawings._draw) with its own Document — so its materials, layers,
door symbols are its own —, on the set's plane and paper given in the block's coordinates (`Placed.frame`): what
comes out is already where it goes on the set's paper. Then it is added to the set's drawing (`merge`).

- A plan: each block storey that falls on the set's storey (project_links.storeys_in_set) cut at **its own** height —
  its level plus its own plan's cut height — so a block on a higher platform is cut as its own plan cuts it.
- A section, an elevation, a 3D view: every block, the same plane; what one building hides of another is hidden —
  each one is drawn with the others' triangles as more that hides (drawings._draw's `others`).

A block that is not read, or not visible in Projetos vinculados, is not drawn. Nothing of the blocks is kept in the
set. No Qt here."""

import numpy as np

from . import controls, design_options, project_links

UP = np.array((0.0, 0.0, 1.0))


class Placed:
    """A block where the set has it: p_set = R @ p_block + T."""
    __slots__ = ("link", "doc", "R", "T")

    def __init__(self, link, doc, m):
        self.link, self.doc = link, doc
        self.R, self.T = np.asarray(m[:3, :3], dtype=float), np.asarray(m[:3, 3], dtype=float)

    def to_set(self, pts):
        return np.asarray(pts, dtype=float) @ self.R.T + self.T

    def from_set(self, pts):
        return (np.asarray(pts, dtype=float) - self.T) @ self.R

    def frame(self, normal, offset, origin, u, v):
        """The set's drawing plane and paper (n·p = offset; paper x = (p − origin)·u, y = (p − origin)·v) in the
        block's coordinates: (n, offset, origin, u, v) — a point of the block flattened with them lands on the set's
        paper where it goes."""
        n = np.asarray(normal, dtype=float)
        return (self.R.T @ n, float(offset) - float(n @ self.T), self.R.T @ (np.asarray(origin, dtype=float) - self.T),
                self.R.T @ np.asarray(u, dtype=float), self.R.T @ np.asarray(v, dtype=float))

    def depth_shift(self, normal):
        """What a depth along `normal` measured in the block's coordinates gains in the set's."""
        return float(np.asarray(normal, dtype=float) @ self.T)


def placed(doc):
    """The blocks drawn in the set: [Placed] of its visible links whose block is read, in the links' order. None in a
    block itself drawn here (links within links are not drawn)."""
    out = []
    for link in getattr(doc, "project_links", None) or ():
        if not link.visible:
            continue
        block = project_links.document(link.path)
        m = project_links.placement(link) if block is not None else None
        if m is not None:
            out.append(Placed(link, block, m))
    return out


def shown(block, obj, settings):
    """Is a block's element in the set's view? Not when the view hides its class, nor when its own file says it is not
    printed or is in a design option not shown there."""
    return obj.is_bim and obj.ifc_class not in settings.hidden and not controls.has(block, obj.id, "no_print") \
        and obj.id not in design_options.hidden(block)


def triangles(objects, normal=None, offset=None):
    """The triangles (T, 3, 3) of these elements — with a plane, only those of the elements not wholly before it."""
    out = []
    for o in objects:
        mesh = o.mesh
        if mesh is None or not len(getattr(mesh, "tris", ())):
            continue
        if normal is not None:
            box = mesh.bounds()
            if box is None:
                continue
            corners = np.array([(x, y, z) for x in (box[0][0], box[1][0]) for y in (box[0][1], box[1][1])
                                for z in (box[0][2], box[1][2])])
            if float((corners @ normal).max()) < offset:
                continue
        out.append(mesh.verts[mesh.tris])
    return np.concatenate(out) if out else np.zeros((0, 3, 3))


def bounds(doc):
    """(lowest, highest corner) of the blocks drawn in the set, in the set's coordinates, or None."""
    boxes = [project_links.bounds(p.link) for p in placed(doc)]
    boxes = [b for b in boxes if b is not None]
    if not boxes:
        return None
    return np.min([b[0] for b in boxes], axis=0), np.max([b[1] for b in boxes], axis=0)


# ---------------------------------------------------------------- adding a block's drawing to the set's

def merge(drawing, part, depth_shift=0.0):
    """A block's drawing (made on the set's paper) added to the set's: what is cut and its hatches, what is seen, the
    door symbols, the painted faces (their depth in the set's), the rooms' labels."""
    before = len(drawing.cut)
    drawing.hatch = (list(drawing.hatch) + [None] * before)[:before] + \
        (list(part.hatch) + [None] * len(part.cut))[:len(part.cut)]
    drawing.cut = list(drawing.cut) + list(part.cut)
    drawing.fills = list(drawing.fills) + list(part.fills)
    if part.outline is not None or drawing.outline is not None:
        drawing.outline = list(drawing.outline or []) + list(part.outline or [])
    for name in ("lines", "symbols"):
        mine, theirs = getattr(drawing, name), getattr(part, name)
        if len(theirs):
            setattr(drawing, name, np.concatenate((mine.reshape(-1, 2, 2), theirs.reshape(-1, 2, 2))) if len(mine)
                    else theirs)
    breaks = getattr(part, "breaks", ())
    if len(breaks):
        mine = getattr(drawing, "breaks", ())
        drawing.breaks = np.concatenate((mine, breaks)) if len(mine) else breaks
    patterns = dict(part.cut_patterns or {})
    patterns.update(drawing.cut_patterns or {})             # (a material of the set and of a block: the set's)
    drawing.cut_patterns = patterns
    drawing.surface_lines = list(getattr(drawing, "surface_lines", ())) + list(getattr(part, "surface_lines", ()))
    faces = list(getattr(part, "faces", ()))
    if faces:
        drawing.faces = sorted(list(getattr(drawing, "faces", ())) +
                               [(ring, rgb, alpha, depth + depth_shift) for ring, rgb, alpha, depth in faces],
                               key=lambda f: -f[3])
    drawing.rooms = list(drawing.rooms) + list(part.rooms)
    drawing._qt_paths = None
    return drawing


def plan_parts(doc, storey, settings, look):
    """The blocks' parts of the set's plan of `storey`: [Drawing] on the set's paper (x, y of the set), each block
    storey on it cut at its own height, its doors drawn by their symbols, its rooms labelled."""
    from . import drawings
    parts = []
    storeys = doc.storeys()
    n = np.array((0.0, 0.0, -1.0))
    for p in placed(doc):
        on = [g for g, s in project_links.storeys_in_set(p.link, storeys).items() if s == storey]
        if not on:
            continue
        levels = {g: z for g, _name, z in p.doc.storeys()}
        lowest = min(levels, key=levels.get) if levels else None
        for g in on:
            own = p.doc.view_settings(("plan", g))
            level = float(levels.get(g, 0.0))
            objects = [o for o in p.doc.objects.values() if shown(p.doc, o, settings)
                       and (o.storey == g or (o.storey is None and g == lowest))]
            if not objects:
                continue
            nb, _off, origin, u, v = p.frame(n, 0.0, np.zeros(3), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
            off = -(level + own.cut_height)                  # (in the block: its own storey, its own cut height)
            symbols = p.doc.plan_symbols([o.id for o in objects if o.ifc_class == "IfcDoor" and o.storey == g])
            lined = drawings.door_pieces(p.doc, [o for o in objects if o.id in symbols], nb, origin, u, v)[0] \
                if symbols else []
            part = drawings._draw(p.doc, [o for o in objects if o.id not in symbols], nb, off, origin, u, v, "",
                                  rule=settings.rule, detail=settings.detail, look=look,
                                  covers=[r for r, _h in lined])
            if symbols:
                part.symbols = drawings.drawing2d.flatten(np.concatenate(list(symbols.values())), origin, u, v)
            part.rooms = [(p.to_set(np.array((where[0], where[1], 0.0)))[:2], name, number, area)
                          for where, name, number, area in drawings.room_labels(p.doc, g)]
            part._shift = p.depth_shift(n)
            part._tris = p.to_set(drawings._beyond(triangles(objects, nb, off), nb, off))
            parts.append(part)
    return parts


def add_to_plan(doc, drawing, storey, settings, look):
    """The blocks added to the set's plan of `storey` (drawings.plan, before its crop); what they cover hides the
    terrain's contour lines under them (drawing._occluders). Returns the drawing."""
    parts = plan_parts(doc, storey, settings, look)
    for part in parts:
        merge(drawing, part, part._shift)
    if parts:
        more = np.concatenate([part._tris for part in parts])
        own = getattr(drawing, "_occluders", None)
        drawing._occluders = np.concatenate((own, more)) if own is not None and len(own) else more
    return drawing


def view_parts(doc, settings, normal, offset):
    """The blocks of a section, an elevation, a 3D view of the set: [(Placed, its elements shown, their triangles
    in the set's coordinates)]."""
    out = []
    n = np.asarray(normal, dtype=float)
    for p in placed(doc):
        objects = [o for o in p.doc.objects.values() if shown(p.doc, o, settings)]
        if not objects:
            continue
        nb, off = p.R.T @ n, float(offset) - float(n @ p.T)
        out.append((p, objects, p.to_set(triangles(objects, nb, off))))
    return out


def others_for(parts, skip, own_tris):
    """The triangles that hide in a drawing of one of them (`skip`: its index, or None for the set): the set's own
    (own_tris) and the other blocks', in the set's coordinates."""
    found = [own_tris] if skip is not None and own_tris is not None and len(own_tris) else []
    found += [tris for k, (_p, _o, tris) in enumerate(parts) if k != skip and len(tris)]
    return np.concatenate(found) if found else None


def add_to_view(doc, drawing, parts, own_tris, normal, offset, origin, u, v, settings, look, signs=True,
                detail=None):
    """The blocks drawn into the set's section / elevation / 3D view (made with the blocks' triangles hiding): each with
    the set's and the other blocks' triangles hiding; with their doors' and windows' opening signs (signs).
    Returns the drawing."""
    from . import drawings
    for k, (p, objects, _tris) in enumerate(parts):
        nb, off, ob, ub, vb = p.frame(normal, offset, origin, u, v)
        others = others_for(parts, k, own_tris)
        part = drawings._draw(p.doc, objects, nb, off, ob, ub, vb, "", rule=settings.rule,
                              detail=detail or settings.detail, look=look,
                              others=p.from_set(others) if others is not None else None)
        if signs:
            part.symbols = drawings.opening_signs(p.doc, objects, nb, off, ob, ub, vb, part._occluders)
        merge(drawing, part, p.depth_shift(normal))
    return drawing
