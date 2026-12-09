"""Put a linked project in its place (0.666): a set's block moved or turned with the mouse, as a linked model is in
professional BIM programs — never its file: only where the set says it is (model/project_links.ProjectLink.origin
and angle).

Move (mode "move"):
1. a click on a point of the block one knows the place of (a corner: the snaps find the block's own);
2. a click where that point goes in the set (a corner of the platform, a grid crossing…) — in plan: the block keeps
   its level (the «Cota» is typed in Projetos vinculados).
Turn (mode "turn"):
1. a click on the point the block turns about;
2. a click along a direction of the block (one of its walls) — or the angle typed and Enter, and it is done;
3. a click along the direction that one goes to.
Each move, each turn, one undo step. A pinned block is not moved. No button of its own: Projetos vinculados starts
it («Mover com o rato», «Rodar com o rato»), on the block chosen there."""

import math

import numpy as np

from ..core.units import parse_angle
from ..i18n import decimal_sep, t
from ..model import project_links as links_model
from ..model.document import ProjectLinksChange
from ..render.viewport import PREVIEW
from .base import LEFT, RIGHT, Tool, infer_point, show_snap

FIRST, SECOND, THIRD = range(3)


def turn_between(centre, a, b):
    """The angle (degrees, anticlockwise seen from above) from centre→a to centre→b, or None (a point on the
    centre)."""
    u = np.asarray(a, dtype=float)[:2] - np.asarray(centre, dtype=float)[:2]
    v = np.asarray(b, dtype=float)[:2] - np.asarray(centre, dtype=float)[:2]
    if np.linalg.norm(u) < 1e-6 or np.linalg.norm(v) < 1e-6:
        return None
    angle = math.degrees(math.atan2(v[1], v[0]) - math.atan2(u[1], u[0]))
    return (angle + 180.0) % 360.0 - 180.0


class PlaceLinkTool(Tool):
    name = "place_link"
    title = "tool.place_link"
    accepts_typing = True

    def __init__(self, host):
        super().__init__(host)
        self.only = None              # the link to place (the dialog's), or None: the one under the mouse
        self.mode = "move"            # "move" | "turn"
        self._reset()

    def _reset(self):
        self._uid = self._a = self._b = None
        self._step = FIRST

    def _link(self, uid=None):
        uid = uid or self._uid
        return next((c for c in self.doc.project_links if c.uid == uid), None)

    def hint(self):
        if not self.doc.project_links:
            return t("hint.link.none")
        return t("hint.link.%s%d" % (self.mode, self._step + 1))

    def vcb_title(self):
        return t("vcb.angle") if self.mode == "turn" and self._step >= SECOND else ""

    def _point(self, x, y, modifiers, last=None):
        found, snap, _hit = infer_point(self.viewport, x, y, last, modifiers)
        if found is not None:
            return found.point.copy(), found
        origin, direction = self.viewport.ray(x, y)
        z = self.doc.work_level()
        if abs(direction[2]) < 1e-9:
            return None, None
        s = (z - origin[2]) / direction[2]
        return (origin + direction * s if s > 0 else None), None

    def _pick_link(self, x, y):
        """The link the first click is for: the dialog's, else the one under the mouse, else the only one."""
        if self.only is not None:
            return self._link(self.only)
        found = self._link(self.viewport.link_at(x, y))
        if found is None and len(self.doc.project_links) == 1:
            found = self.doc.project_links[0]
        return found

    def _outline(self, link, extra=()):
        corners = links_model.box_corners(link)
        if corners is None:
            segs = list(extra)
        else:
            ring = [c + np.array((0.0, 0.0, 0.01)) for c in corners[:4]]
            segs = [p for k in range(4) for p in (ring[k], ring[(k + 1) % 4])] + list(extra)
        self.viewport.show_polygon([], segments=segs, colors=[PREVIEW] * len(segs))

    def pointer_move(self, x, y, modifiers):
        if self._step == FIRST:
            p, snap = self._point(x, y, modifiers)
            if p is not None:
                show_snap(self.viewport, snap, p)
            return
        link = self._link()
        if link is None:
            self.cancel()
            return
        p, snap = self._point(x, y, modifiers, self._a)
        if p is None:
            return
        show_snap(self.viewport, snap, p)
        if self.mode == "move":
            self._outline(link.moved((p - self._a)[:2]), extra=[self._a, p])
        elif self._step == SECOND:
            self._outline(link, extra=[self._a, p])
        else:
            angle = turn_between(self._a, self._b, p)
            if angle is None:
                return
            self._outline(link.turned(angle, self._a), extra=[self._a, p])
            self.host.set_vcb("{:.1f}°".format(angle).replace(".", decimal_sep()))

    def pointer_down(self, x, y, button, modifiers):
        if button == RIGHT:
            self.cancel()
            return
        if button != LEFT:
            return
        if self._step == FIRST:
            link = self._pick_link(x, y)
            if link is None:
                self.host.message(t("hint.link.none" if not self.doc.project_links else "hint.link.which"),
                                  warning=True)
                return
            if link.locked:
                self.host.message(t("err.link_locked", f=link.name), warning=True)
                return
            if links_model.document(link.path) is None:
                self.host.message(t("err.link_not_read", f=link.name), warning=True)
                return
            p, _snap = self._point(x, y, modifiers)
            if p is None:
                return
            self._uid, self._a, self._step = link.uid, p, SECOND
        else:
            link = self._link()
            if link is None:
                self.cancel()
                return
            p, _snap = self._point(x, y, modifiers, self._a)
            if p is None:
                return
            if self.mode == "move":
                delta = (p - self._a)[:2]
                if np.linalg.norm(delta) > 1e-9:
                    self._change(link, link.moved(delta), t("cmd.link_move"))
                self._done(t("info.link_moved", f=link.name))
                return
            if self._step == SECOND:
                if np.linalg.norm((p - self._a)[:2]) < 1e-6:
                    return
                self._b, self._step = p, THIRD
            else:
                angle = turn_between(self._a, self._b, p)
                if angle is None:
                    return
                self._turn(angle)
                return
        self.viewport.clear_overlays()
        self.host.set_hint(self.hint())

    def typed(self, text):
        if self.mode != "turn" or self._step == FIRST:
            self.host.message(t("hint.link.typed_later"), warning=True)
            return
        angle = parse_angle(text)
        if angle is None:
            self.host.message(t("err.bad_value", t=text), warning=True)
            return
        self._turn(angle)

    def _turn(self, angle):
        link = self._link()
        if link is None:
            self.cancel()
            return
        if abs(angle) > 1e-9:
            self._change(link, link.turned(angle, self._a), t("cmd.link_turn"))
        self._done(t("info.link_turned", f=link.name, a="{:.1f}".format(angle).replace(".", decimal_sep())))

    def _change(self, before, after, label):
        links = [after if c.uid == before.uid else c for c in self.doc.project_links]
        self.doc.execute(ProjectLinksChange(self.doc.project_links, links, label))

    def _done(self, text):
        self._reset()                               # (ready for another: the same block, if the dialog chose it)
        self.viewport.clear_overlays()
        self.host.message(text)
        self.host.set_hint(self.hint())
        self.host.set_vcb("")

    def deactivate(self):
        self.cancel()
        self.only = None                            # (another tool chosen: the dialog's block let go)

    def cancel(self):
        self._reset()
        self.viewport.clear_overlays()
        self.host.set_hint(self.hint())
        self.host.set_vcb("")
