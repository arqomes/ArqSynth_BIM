"""Demolish (0.605), as professional BIM programs' hammer (Modify ▸ Geometry ▸ Demolish) — chapter A, step 2, of
docs/PLANO-RECURSOS-EM-FALTA.md:

- a click on an element: to demolish (yellow), with the doors and windows in it; a click on one to demolish: back to
  existing;
- dragged along a wall: only that stretch — the wall is split at both ends and the stretch is to demolish;
- a new element is not demolished: it is deleted (the tool says so);
- Esc or the right button: Select.

Before the click the tip under the mouse says what will happen."""

import numpy as np

from ..core.temp_dims import TempDim
from ..core.units import format_length
from ..i18n import decimal_sep, refusal, t
from ..model import bim
from ..model.graphic_rules import PHASE_COLOURS
from ..render.viewport import PREVIEW
from .base import DRAG_THRESHOLD_PX, LEFT, RIGHT, Tool

Z = np.array((0.0, 0.0, 1.0))


def _fmt(v):
    return format_length(v, decimal_sep())


def _yellow():
    c = PHASE_COLOURS["DEMOLISH"].lstrip("#")
    return tuple(int(c[k:k + 2], 16) / 255.0 for k in (0, 2, 4)) + (1.0,)


class DemolishTool(Tool):
    name = "demolish"
    placement = True                  # (Esc: back to Select)
    keys_help = "keys.demolish"

    def __init__(self, host):
        super().__init__(host)
        self._press = None            # (x, y, element, point) where the button went down

    def hint(self):
        return t("hint.demolish")

    def _hit(self, x, y):
        """(element GlobalId, the point under the mouse) of a BIM element, or None."""
        hit = self.viewport.pick_point(x, y)
        if hit is None:
            return None
        obj = self.doc.get(hit[0])
        if obj is None or not obj.is_bim:
            return None
        return obj.id, np.asarray(hit[2], dtype=float)

    def _wall_line(self, guid):
        """(start, unit direction, length, height) of a straight wall, or None."""
        if self.doc.ifc.kind_of(guid) != "wall":
            return None
        try:
            start, end, _t = self.doc.ifc.wall_axis(guid)
            length, height, _th = self.doc.ifc.wall_params(guid)
        except (ValueError, TypeError, AttributeError):
            return None
        d = (np.asarray(end, float) - np.asarray(start, float)) * np.array((1.0, 1.0, 0.0))
        n = float(np.linalg.norm(d))
        if n < 1e-9:
            return None
        return np.asarray(start, float), d / n, float(length), float(height)

    def _along(self, line, point):
        start, d, length, _h = line
        return float(np.clip((point - start)[:2] @ d[:2], 0.0, length))

    def _stretch(self, x, y):
        """While dragged along the wall pressed: (wall, s0, s1, line), else None."""
        if self._press is None:
            return None
        px, py, guid, point = self._press
        if np.hypot(x - px, y - py) < DRAG_THRESHOLD_PX:
            return None
        line = self._wall_line(guid)
        if line is None:
            return None
        found = self._hit(x, y)
        if found is not None and found[0] == guid:
            here = found[1]
        else:                                           # (off the wall: where the mouse's ray meets its vertical plane)
            start, d, _length, _h = line
            normal = np.cross(d, Z)
            origin, direction = (np.asarray(v, float) for v in self.viewport.ray(x, y))
            across = float(direction @ normal)
            if abs(across) < 1e-6:                      # (a plan: looking straight down — the mouse's x, y)
                here = origin
            else:
                here = origin + direction * float((start - origin) @ normal) / across
        return guid, self._along(line, point), self._along(line, np.asarray(here, float)), line

    def pointer_move(self, x, y, modifiers):
        stretch = self._stretch(x, y)
        if stretch is not None:
            guid, s0, s1, (start, d, length, height) = stretch
            a, b = sorted((s0, s1))
            pa, pb = start + d * a, start + d * b
            lines = [pa, pa + Z * height, pb, pb + Z * height, pa + Z * height, pb + Z * height, pa, pb]
            self.viewport.show_lines(lines, [_yellow()] * (len(lines) // 2))
            self.viewport.show_temp_dims([TempDim(pa, pb, Z)])
            self.viewport.show_tip(t("tip.demolish_part", d=_fmt(b - a)), (pa + pb) / 2 + Z * height / 2)
            return
        self.viewport.clear_overlays()
        found = self._hit(x, y)
        if found is None:
            self.viewport.show_tip("", None)
            return
        guid, point = found
        now = self.doc.status_of(guid)
        if now == "NEW":
            tip = t("tip.demolish_new")
        elif now == "DEMOLISH":
            tip = t("tip.demolish_back")
        elif self._wall_line(guid) is not None:
            tip = t("tip.demolish_wall")
        else:
            tip = t("tip.demolish")
        self.viewport.show_tip(tip, point)

    def pointer_down(self, x, y, button, modifiers):
        if button == RIGHT:
            self.host.set_tool("select")
            return
        if button != LEFT:
            return
        found = self._hit(x, y)
        self._press = (x, y, found[0], found[1]) if found is not None else None

    def pointer_up(self, x, y, button, modifiers):
        if button != LEFT or self._press is None:
            return
        stretch = self._stretch(x, y)
        guid = self._press[2]
        self._press = None
        self.viewport.clear_overlays()
        name = self.doc.get(guid).name if self.doc.get(guid) is not None else ""
        try:
            if stretch is not None:
                _g, s0, s1, _line = stretch
                bim.demolish_part(self.doc, guid, s0, s1)
                self.host.message(t("info.demolish_part", name=name, d=_fmt(abs(s1 - s0))))
            else:
                status = bim.demolish(self.doc, [guid])
                self.host.message(t("info.demolish" if status == "DEMOLISH" else "info.undemolish", name=name))
        except ValueError as exc:
            if str(exc) == "demolish_new":
                self.host.message(t("err.demolish_new", name=name), warning=True)
            else:
                self.host.message(t("err.edit_refused", e=refusal(exc)), warning=True)
        self.pointer_move(x, y, modifiers)

    def cancel(self):
        self._press = None
        self.viewport.clear_overlays()
        self.viewport.show_tip("", None)
