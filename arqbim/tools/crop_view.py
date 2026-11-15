"""(0.585) Ajustar região de recorte: a plan's crop region drawn again — a click at one corner, a click at the opposite
one (the rectangle followed meanwhile). The view's own property (one undo step); its crop turned on and shown, as the
view control bar's «Recortar vista» and «Exibir região de recorte»."""

import numpy as np

from ..core.sketch_geometry import ray_plane
from ..i18n import t
from ..render.viewport import PREVIEW
from .base import LEFT, RIGHT, Tool

MIN_SIDE = 0.5          # m: a thinner region is refused


class CropViewTool(Tool):
    name = "crop_view"
    title = "tool.crop_view"

    def __init__(self, host):
        super().__init__(host)
        self._a = None                # the first corner (x, y)

    def hint(self):
        if not self.viewport.plan:
            return t("hint.crop_view.plan")
        return t("hint.crop_view.second") if self._a is not None else t("hint.crop_view.first")

    def _at(self, x, y):
        origin, direction = self.viewport.ray(x, y)
        z = self.viewport.cut_level()
        p = ray_plane(origin, direction, np.array((0.0, 0.0, z)), np.array((0.0, 0.0, 1.0)))
        if p is None:
            p = ray_plane(origin, direction, np.array((0.0, 0.0, z)), np.array((0.0, 0.0, -1.0)))
        return None if p is None else (float(p[0]), float(p[1]))

    def _show(self, b):
        z = self.viewport.cut_level()
        (x0, x1), (y0, y1) = sorted((self._a[0], b[0])), sorted((self._a[1], b[1]))
        pts = [np.array((x, y, z)) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
        segs = [p for k in range(4) for p in (pts[k], pts[(k + 1) % 4])]
        self.viewport.show_polygon([], segments=segs, colors=[PREVIEW] * len(segs))

    def activate(self):
        super().activate()
        self._a = None

    def cancel(self):
        self._a = None
        self.viewport.clear_overlays()

    def pointer_move(self, x, y, modifiers):
        if self._a is None:
            return
        b = self._at(x, y)
        if b is not None:
            self._show(b)

    def pointer_down(self, x, y, button, modifiers):
        if button == RIGHT:
            self.cancel()
            self.host.set_tool("select")
            return
        if button != LEFT or not self.viewport.plan:
            return
        p = self._at(x, y)
        if p is None:
            return
        if self._a is None:
            self._a = p
            self.host.set_hint(self.hint())
            return
        (x0, x1), (y0, y1) = sorted((self._a[0], p[0])), sorted((self._a[1], p[1]))
        if x1 - x0 < MIN_SIDE or y1 - y0 < MIN_SIDE:
            self.host.message(t("err.crop_view_thin"), warning=True)
            return
        self._a = None
        self.viewport.clear_overlays()
        self.host.set_crop_region((x0, y0, x1, y1))
        self.host.set_tool("select")
