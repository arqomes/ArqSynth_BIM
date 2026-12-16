"""(0.721) The ficha model edited on a ficha's own sheet — pedido AutoVisualSchedule §15: «configurar a disposição dos
campos através de uma interface gráfica». Each block of the map's model (core/visual/models: a view, the table, a text,
the logo, the QR code, the signatures…) is a box over the sheet's drawing area: dragged to move it, by a corner to
resize it, Delete to remove it, «Acrescentar» on the parameters' bar for a new one; what a block shows (its text, its
field, its view, its label, its letters) on the bar while it is picked. «Concluir» lays every ficha of the map out
again (doc.visual.model, one undo step); «Guardar como modelo do gabinete…» keeps it for every project too.

Its canvas feeds it the mouse (mm on the paper) and the keys and asks it to paint, as the title block editor's
(ui/sheet_view.SheetWindow.editor)."""

import copy

from PySide6 import QtCore, QtGui, QtWidgets

from ..core.visual import models as vm
from ..i18n import t
from ..model import sheets as sheets_model

GRIP_PX = 7.0                      # a corner grip's half size on the screen
STEP = 0.005                       # a box snaps to this fraction of the area (an arrow key moves it this much)
MIN = 0.02                         # the smallest box (fraction of the area)
BOX = QtGui.QColor(31, 116, 209)
FILL = QtGui.QColor(31, 116, 209, 22)
PICKED_FILL = QtGui.QColor(31, 116, 209, 48)
NEW = {"view": {"view": "plan"}, "text": {"text": None, "size": 3.5}, "field": {"field": "material", "size": 3.5},
       "custom": {"label": None}, "signatures": {"roles": ["Desenhou", "Verificou", "Aprovou"]}, "table": {"level": 3}}
SIZES = (2.0, 2.5, 3.0, 3.5, 4.0, 5.0, 6.0, 8.0)
FIELD_CHOICES = ("code", "description", "category", "type", "sizes", "thickness", "material", "finish", "colour",
                 "quantity", "location", "install_height", "weight", "manufacturer", "reference", "price", "edges",
                 "tolerances", "fixings", "mark", "section", "grade")


def _snap(v):
    return round(v / STEP) * STEP


class ModelEditor(QtCore.QObject):
    """The model of the map `key` edited on the sheet window's sheet (window: ui/sheet_view.SheetWindow)."""

    title_block_editor = False          # (the canvas paints the sheet as it is under the boxes)

    def __init__(self, window, key):
        super().__init__(window if isinstance(window, QtCore.QObject) else None)
        from ..model import visual_schedule as vs
        self.window = window
        self.doc = window.host.doc
        self.key = key
        entry = vs.state(self.doc)["maps"][key]
        model = entry.get("model") or {}
        self.saved = copy.deepcopy(model.get("blocks") or [])
        if not model:                                     # (a map laid out as before: from «Mapa personalizado»)
            model = vm.get("personalizado")
        self.blocks = copy.deepcopy(model.get("blocks") or [])
        self.name = model.get("name")
        self.level = model.get("level")
        self.tool = "select"
        self.picked = None
        self.grab = None                  # ("move" | corner index, block index, (x, y) mm pressed, its box then)
        self.undo_steps, self.redo_steps = [], []
        self.save_name = None             # (tests: the name «Guardar como modelo do gabinete…» takes, without asking)
        self.act_done = self._act(t("vis.me.done"), lambda: self.window.finish_editor(apply=True))
        self.act_cancel = self._act(t("vis.me.cancel"), lambda: self.window.finish_editor(apply=False, ask=True))
        self.act_delete = self._act(t("vis.me.delete"), self.delete_picked)
        self.act_save_office = self._act(t("vis.me.save_office"), self.save_office)

    def _act(self, text, slot):
        act = QtGui.QAction(text, self)
        act.triggered.connect(lambda _on=False: slot())
        return act

    # ------------------------------------------------------------ where the boxes are

    def area(self):
        """(left, top, width, height) mm of the sheet where the model's boxes are."""
        return sheets_model.view_area(self.window.sheet,
                                      len(self.doc.title_block.get(sheets_model.EXTRA_KEY) or ()))

    def rect_of(self, b):
        left, top, w, h = self.area()
        x, y, bw, bh = b["box"]
        return left + x * w, top + y * h, bw * w, bh * h

    def to_frac(self, dx, dy):
        _l, _t, w, h = self.area()
        return dx / w, dy / h

    def px(self):
        return max(self.window.canvas.fit()[0], 1e-6)

    def model(self):
        out = {"blocks": copy.deepcopy(self.blocks)}
        if self.name:
            out["name"] = self.name
        if self.level:
            out["level"] = self.level
        return out

    def changed_since_start(self):
        return self.blocks != self.saved

    def block_at(self, x, y):
        """The smallest box under (x, y) mm (a text inside a frame: the text), or None."""
        found = []
        for k, b in enumerate(self.blocks):
            bx, by, bw, bh = self.rect_of(b)
            tol = 1.5 if b["kind"] == "line" else 0.0
            if bx - tol <= x <= bx + bw + tol and by - tol <= y <= by + bh + tol:
                found.append((bw * bh, k))
        return min(found)[1] if found else None

    def grip_at(self, x, y):
        """The picked box's corner under (x, y): 0 top left, 1 top right, 2 bottom right, 3 bottom left — or None."""
        if self.picked is None:
            return None
        bx, by, bw, bh = self.rect_of(self.blocks[self.picked])
        tol = GRIP_PX * 1.6 / self.px()
        for k, (cx, cy) in enumerate(((bx, by), (bx + bw, by), (bx + bw, by + bh), (bx, by + bh))):
            if abs(x - cx) <= tol and abs(y - cy) <= tol:
                return k
        return None

    # ------------------------------------------------------------ changes

    def _push(self):
        self.undo_steps.append(copy.deepcopy(self.blocks))
        self.redo_steps = []

    def undo(self):
        if self.undo_steps:
            self.redo_steps.append(copy.deepcopy(self.blocks))
            self.blocks = self.undo_steps.pop()
            self.picked = None
            self.changed(bar=True)

    def redo(self):
        if self.redo_steps:
            self.undo_steps.append(copy.deepcopy(self.blocks))
            self.blocks = self.redo_steps.pop()
            self.picked = None
            self.changed(bar=True)

    def changed(self, bar=False):
        self.window.canvas.update()
        if bar:
            self.window.host.refresh_context_bar()

    def set_picked(self, k):
        self.picked = k
        self.changed(bar=True)

    def add(self, kind):
        """A new block of `kind` in the middle of the sheet, picked."""
        if kind not in vm.KINDS:
            return None
        self._push()
        more = copy.deepcopy(NEW.get(kind, {}))
        if kind == "text":
            more["text"] = t("vis.me.new_text")
        if kind == "custom":
            more["label"] = t("vis.me.new_label")
        size = {"line": (0.3, 0.0), "qr": (0.08, 0.1), "symbol": (0.1, 0.09), "logo": (0.14, 0.09),
                "view": (0.3, 0.35), "table": (0.38, 0.5)}.get(kind, (0.3, 0.08))
        self.blocks.append(vm.block(kind, (_snap(0.5 - size[0] / 2), _snap(0.5 - size[1] / 2)) + size, **more))
        self.set_picked(len(self.blocks) - 1)
        return self.picked

    def delete_picked(self):
        if self.picked is None:
            return
        self._push()
        del self.blocks[self.picked]
        self.set_picked(None)

    def set_box(self, k, box):
        x, y, w, h = box
        w = min(max(w, 0.0 if self.blocks[k]["kind"] == "line" else MIN), 1.0)
        h = min(max(h, 0.0 if self.blocks[k]["kind"] == "line" else MIN), 1.0)
        x, y = min(max(x, 0.0), 1.0 - w), min(max(y, 0.0), 1.0 - h)
        self.blocks[k]["box"] = [round(x, 4), round(y, 4), round(w, 4), round(h, 4)]

    def nudge(self, dx, dy):
        if self.picked is None:
            return
        self._push()
        x, y, w, h = self.blocks[self.picked]["box"]
        self.set_box(self.picked, (x + dx, y + dy, w, h))
        self.changed()

    def set_value(self, name, value):
        """What the picked block shows: its text, field, view, label, letters."""
        if self.picked is None:
            return
        self._push()
        b = self.blocks[self.picked]
        if name == "size":
            b["size"] = float(value)
        else:
            b[name] = value
        self.changed()

    # ------------------------------------------------------------ the mouse and the keys

    def press(self, x, y, _modifiers=QtCore.Qt.KeyboardModifier.NoModifier):
        corner = self.grip_at(x, y)
        if corner is not None:
            self.grab = (corner, self.picked, (x, y), list(self.blocks[self.picked]["box"]))
            self._push()
            return
        k = self.block_at(x, y)
        if k != self.picked:
            self.set_picked(k)
        if k is not None:
            self.grab = ("move", k, (x, y), list(self.blocks[k]["box"]))
            self._push()

    def move(self, x, y, buttons=QtCore.Qt.MouseButton.NoButton, _modifiers=QtCore.Qt.KeyboardModifier.NoModifier):
        if self.grab is None:
            return
        what, k, (x0, y0), (bx, by, bw, bh) = self.grab
        dx, dy = self.to_frac(x - x0, y - y0)
        if what == "move":
            self.set_box(k, (_snap(bx + dx), _snap(by + dy), bw, bh))
        else:                                             # (a corner: the opposite one stays)
            x0b, y0b, x1b, y1b = bx, by, bx + bw, by + bh
            if what in (0, 3):
                x0b = _snap(bx + dx)
            else:
                x1b = _snap(bx + bw + dx)
            if what in (0, 1):
                y0b = _snap(by + dy)
            else:
                y1b = _snap(by + bh + dy)
            self.set_box(k, (min(x0b, x1b), min(y0b, y1b), abs(x1b - x0b), abs(y1b - y0b)))
        self.changed()

    def release(self, x, y, _modifiers=QtCore.Qt.KeyboardModifier.NoModifier):
        if self.grab is not None:
            if self.undo_steps and self.undo_steps[-1] == self.blocks:     # (a click is not a change)
                self.undo_steps.pop()
            self.grab = None
            self.changed(bar=True)

    def double_click(self, x, y):
        pass

    def right_click(self):
        self.set_picked(None)

    def escape(self):
        if self.picked is not None:
            self.set_picked(None)
            return True
        return False

    @staticmethod
    def owns_shortcut(event):
        keys = QtCore.Qt.Key
        if event.key() in (keys.Key_Delete, keys.Key_Backspace, keys.Key_Escape, keys.Key_Left, keys.Key_Right,
                           keys.Key_Up, keys.Key_Down):
            return True
        return bool(event.modifiers() & QtCore.Qt.KeyboardModifier.ControlModifier) and \
            event.key() in (keys.Key_Z, keys.Key_Y)

    def key(self, event):
        keys = QtCore.Qt.Key
        ctrl = bool(event.modifiers() & QtCore.Qt.KeyboardModifier.ControlModifier)
        if ctrl and event.key() == keys.Key_Z:
            self.undo()
        elif ctrl and event.key() == keys.Key_Y:
            self.redo()
        elif event.key() in (keys.Key_Delete, keys.Key_Backspace):
            self.delete_picked()
        elif event.key() == keys.Key_Escape:
            return self.escape()
        elif event.key() in (keys.Key_Left, keys.Key_Right, keys.Key_Up, keys.Key_Down):
            step = STEP * (5 if event.modifiers() & QtCore.Qt.KeyboardModifier.ShiftModifier else 1)
            self.nudge({keys.Key_Left: -step, keys.Key_Right: step}.get(event.key(), 0.0),
                       {keys.Key_Up: -step, keys.Key_Down: step}.get(event.key(), 0.0))
        else:
            return False
        return True

    def finish_writing(self, keep=True, focus=True):
        pass

    def zoom_in(self):
        self.window.canvas.fit_all()

    # ------------------------------------------------------------ the parameters' bar

    def context_items(self):
        from ..tools.base import Option
        items = [("title", t("vis.me.title")), ("action", self.act_done), ("action", self.act_cancel), ("separator",),
                 ("option", Option("sheet_tb_me_add", t("vis.me.add"), "choice", "",
                                   (("", "…"),) + tuple((k, t("vis.me.kind." + k)) for k in vm.KINDS)))]
        if self.picked is not None:
            b = self.blocks[self.picked]
            kind = b["kind"]
            items.append(("separator",))
            if kind == "view":
                items.append(("option", Option("sheet_tb_me_view", t("vis.me.view"), "choice", b.get("view"),
                                               tuple((v, t("vis.view." + v)) for v in vm.VIEWS))))
            if kind in ("text", "qr"):
                items.append(("option", Option("sheet_tb_me_text", t("vis.me.text"), "text", b.get("text") or "")))
            if kind == "field":
                items.append(("option", Option("sheet_tb_me_field", t("vis.me.field"), "choice", b.get("field"),
                                               tuple((k, t("vis.field." + k)) for k in FIELD_CHOICES))))
            if kind == "custom":
                items.append(("option", Option("sheet_tb_me_label", t("vis.me.label"), "text", b.get("label") or "")))
            if kind in ("text", "field"):
                size = float(b.get("size") or 3.5)
                items.append(("option", Option("sheet_tb_me_size", t("vis.me.size"), "choice", size,
                                               tuple((s, "{:g} mm".format(s).replace(".", ","))
                                                     for s in sorted(set(SIZES) | {size})))))
            items.append(("action", self.act_delete))
        items += [("spacer",), ("action", self.act_save_office)]
        return items

    def option(self, key, value):
        if key == "sheet_tb_me_add":
            if value:
                self.add(value)
        elif key == "sheet_tb_me_view":
            self.set_value("view", value)
        elif key == "sheet_tb_me_text":
            self.set_value("text", str(value))
        elif key == "sheet_tb_me_field":
            self.set_value("field", value)
        elif key == "sheet_tb_me_label":
            self.set_value("label", str(value))
        elif key == "sheet_tb_me_size":
            self.set_value("size", value)

    def save_office(self):
        """«Guardar como modelo do gabinete…»: asked its name, the model kept in the suite's folder (and on this map
        when «Concluir» comes). Returns its key, or None."""
        name = self.save_name
        if name is None:
            name, ok = QtWidgets.QInputDialog.getText(self.window, t("vis.me.title"), t("vis.me.save_name"),
                                                      text=self.name if isinstance(self.name, str) else "")
            if not ok:
                return None
        name = str(name).strip()
        if not name:
            return None
        from ..model import visual_models
        key = visual_models.save(dict(self.model(), name=name))
        self.window.host.message(t("vis.data.model_saved", name=name))
        return key

    # ------------------------------------------------------------ painting

    def label_of(self, b):
        kind = b["kind"]
        words = t("vis.me.kind." + kind)
        if kind == "view":
            words += ": " + t("vis.view." + str(b.get("view")))
        elif kind == "field":
            words += ": " + t("vis.field." + str(b.get("field")))
        elif kind == "text":
            words = str(b.get("text") or "")
        elif kind == "custom":
            words += ": " + str(b.get("label") or "")
        return words

    def paint(self, painter, s, _size, _texts):
        painter.save()
        font = painter.font()
        font.setPixelSize(max(9, int(2.6 * s)))
        painter.setFont(font)
        for k, b in enumerate(self.blocks):
            x, y, w, h = self.rect_of(b)
            picked = k == self.picked
            painter.setPen(QtGui.QPen(BOX, 2.0 if picked else 1.0,
                                      QtCore.Qt.PenStyle.SolidLine if picked else QtCore.Qt.PenStyle.DashLine))
            if b["kind"] == "line":
                painter.drawLine(QtCore.QPointF(x * s, y * s), QtCore.QPointF((x + w) * s, (y + h) * s))
            else:
                painter.setBrush(PICKED_FILL if picked else FILL)
                painter.drawRect(QtCore.QRectF(x * s, y * s, w * s, h * s))
            words = painter.fontMetrics().elidedText(self.label_of(b), QtCore.Qt.TextElideMode.ElideRight,
                                                     int(max(w * s - 6, 40)))
            tag = painter.fontMetrics().boundingRect(words).adjusted(-3, -1, 3, 1)
            tag.moveTopLeft(QtCore.QPoint(int(x * s) + 1, int(y * s) + 1))
            painter.fillRect(tag, QtGui.QColor(255, 255, 255, 230))       # (its name on a tag: read over the sheet)
            painter.setPen(BOX)
            painter.drawText(tag, int(QtCore.Qt.AlignmentFlag.AlignCenter), words)
            if picked:
                g = GRIP_PX
                painter.setBrush(QtGui.QColor("white"))
                painter.setPen(QtGui.QPen(BOX, 1.5))
                for cx, cy in ((x, y), (x + w, y), (x + w, y + h), (x, y + h)):
                    painter.drawRect(QtCore.QRectF(cx * s - g / 2, cy * s - g / 2, g, g))
        painter.restore()
