"""(0.746) The technical zones drawn in a plan (docs/ARQSYNTH_AUTOMEP.md §7-T), from their panel (ui/mep_zones.py):

Zona técnica — a rectangle (two corners, or its size typed «0,45;0,25»), a polygon (its corners one by one; the first one again, or Enter, closes
it) or a room (a click in it: the zone takes its outline). Its kind, its rule, its height and what networks it is for are the panel's.

Contorno da zona — the chosen zone's corners as grips, a slab's own way (tools/slab.SlabOutlineTool): a square dragged moves its corner, a side's
middle makes a new one; dragged by its inside the zone moves whole; Delete, with the zone clicked, takes it away."""

import numpy as np

from ..core import outline_loops
from ..core.sketch_geometry import ray_plane
from ..i18n import t
from ..model import mep_zones as mz
from ..render.viewport import PREVIEW
from .base import LEFT, RIGHT, Option
from .bim_draw import MIN_LENGTH
from .slab import SlabOutlineTool, SlabTool, _area, _ring_segments

SHAPES = ("rect", "poly", "room")
TOOL, EDIT = "tech_zone", "tech_zone_outline"
LEAST = 0.05                        # m: a zone's side


class TechZoneTool(SlabTool):
    """`make(outline, room)`: what the panel does with what was drawn (a room's GlobalId, or None)."""

    name = TOOL
    title = "mep.zp.tool"
    keys_help = "mep.zp.keys"
    shapes = SHAPES
    placement = True                # (Esc: back to Select)

    def __init__(self, host, make=None):
        super().__init__(host)
        self.shape, self.make = "rect", make

    def options(self):
        return [self.shape_option("mep.zp.shape", "mep.zp.shape.")]

    def set_option(self, key, value):
        if key == "shape" and value in SHAPES:
            self.set_shape(value)
        self.host.set_hint(self.hint())

    def tab(self):
        self.set_shape(SHAPES[(SHAPES.index(self.shape) + 1) % len(SHAPES)])
        self.host.message("{}: {}".format(t("mep.zp.shape"), t("mep.zp.shape." + self.shape)))
        if hasattr(self.host, "_sync_context_bar"):
            self.host._sync_context_bar()
        return True

    def hint(self):
        if self.shape == "room":
            return t("mep.zp.hint.room")
        if self.shape == "poly":
            return t("mep.zp.hint.poly_next" if self._points else "mep.zp.hint.poly")
        return t("mep.zp.hint.rect_end" if self._corner is not None else "mep.zp.hint.rect")

    # ---- a room
    def _room(self, x, y):
        """(its GlobalId, its corners) under the mouse, or None."""
        guid = self.viewport.room_at(x, y)
        info = self.doc.ifc.space_info(guid) if guid else None
        return None if not info else (guid, [(float(p[0]), float(p[1])) for p in info["outline"]])

    def pointer_move(self, x, y, modifiers):
        if self.shape != "room":
            super().pointer_move(x, y, modifiers)
            return
        found = self._room(x, y)
        self.viewport.clear_overlays()
        if found is not None:
            z = self.doc.work_level() + 0.01
            segs = _ring_segments([np.array((px, py, z)) for px, py in found[1]])
            self.viewport.show_lines(segs, [PREVIEW] * len(segs))

    def pointer_down(self, x, y, button, modifiers):
        if self.shape != "room" or button == RIGHT:
            super().pointer_down(x, y, button, modifiers)
            return
        if button != LEFT:
            return
        found = self._room(x, y)
        if found is None:
            self.host.message(t("mep.zp.no_room_here"), warning=True)
            return
        self._made(found[1], found[0])

    def typed(self, text):
        if self.shape != "room":
            super().typed(text)

    # ---- made
    def _finish(self):
        if abs(self._du) < max(MIN_LENGTH, LEAST) or abs(self._dv) < max(MIN_LENGTH, LEAST):
            return
        x, y = float(self._corner[0]), float(self._corner[1])
        self._made([(x, y), (x + self._du, y), (x + self._du, y + self._dv), (x, y + self._dv)])

    def _finish_poly(self):
        self._made([(float(p[0]), float(p[1])) for p in self._points])

    def _finish_circle(self, radius):
        return

    def _made(self, outline, room=None):
        self.cancel()
        if self.make is not None:
            self.make(outline, room)


class TechZoneOutlineTool(SlabOutlineTool):
    """`gone()`: what the panel does when the zone goes from here."""

    name = EDIT
    title = "mep.zp.tool_outline"
    keys_help = "mep.zp.keys_outline"
    bad_outline = "mep.tz.err.outline"

    def options(self):
        return []

    def none_hint(self):
        return t("mep.zp.hint.none")

    def idle_hint(self):
        return t("mep.zp.hint.outline")

    def _info(self):
        zone = None if not self.guid or self.doc.loading else mz.by_id(self.doc, self.guid)
        self.kind = "tech_zone"
        if zone is None or zone.source == "room":
            return None
        return [[[tuple(p) for p in zone.outline], [None] * len(zone.outline)]], self.doc.work_level()

    def _hole_at(self, x, y):
        """(Of a zone, itself: dragged by its inside it moves.)"""
        q = self._raw_local(x, y)
        return 0 if q is not None and self._loops and outline_loops.contains(self._loops[0], q) else None

    def _hover_grips(self, x, y):
        if self.viewport.grip_at(x, y) is not None:
            super()._hover_grips(x, y)
            return
        q = self._raw_local(x, y) if self._hole_at(x, y) is not None else None
        self.viewport.show_tip(t("mep.zp.tip.move") if q is not None else "", self._world([q])[0] if q is not None else None)

    def delete(self):
        target = self._picked or self._chosen
        if target is not None and target[0] == "hole":
            guid, self.guid = self.guid, None
            self._pick(None)
            mz.remove(self.doc, [guid])
            self.host.set_tool("select")
            return
        super().delete()

    def _save(self, loops, text=None):
        ring = [(float(x), float(y)) for x, y in outline_loops.rings(loops)[0]]
        try:
            mz.change(self.doc, self.guid, outline=ring)
        except ValueError:
            self.host.message(t(self.bad_outline), warning=True)
            self._load()
            return False
        zone = mz.by_id(self.doc, self.guid)
        self.host.message(t("mep.zp.changed", name=zone.name, area=_area(zone.polygon.area)))
        return True


def start(window, shape, make):
    """The drawing tool in use, `shape` what it draws; made the first time it is asked for."""
    tool = window.tools.get(TOOL)
    if tool is None:
        tool = window.tools[TOOL] = TechZoneTool(window)
    tool.make, tool.shape = make, shape
    window.set_tool(TOOL)
    return tool


def edit(window, guid):
    """The zone's grips."""
    tool = window.tools.get(EDIT)
    if tool is None:
        tool = window.tools[EDIT] = TechZoneOutlineTool(window)
    tool.edit(guid)
    return tool