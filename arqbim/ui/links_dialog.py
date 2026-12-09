"""Projetos vinculados (0.666): the projects linked to this one (model/project_links.py) — a big job drawn block by
block, each block a file, put together on the site in the set. The list of the blocks, and of the one chosen: its
name, the prefix of its sheets, where it is (X, Y, its level) and its turn, shown or not, pinned or not, its file and
whether it is as it was read. Link another, read again, open the block to work on it, move or turn it with the mouse,
take the link out. Every change one undo step (ProjectLinksChange); the block's file is never written from here.

The window's part too (link_project, read_links, show_links): what Inserir ▸ Vincular ▸ Projeto does, the blocks read
when the set opens — in a worker, the window alive —, and read again when their files change."""

import dataclasses
import gc
import os

import numpy as np
from PySide6 import QtCore, QtWidgets

from ..core.units import format_angle, format_length, parse_angle, parse_length
from ..i18n import decimal_sep, t
from ..model import project_links as links_model
from ..model.document import LINKS_CHANGED, ProjectLinksChange
from . import theme

# (0.667) what a link may bring besides the model, as the dialog offers it; (0.668) its tables, its rooms and areas
SHOWN_BRINGS = ("sheets", "tables", "rooms")


class ProjectLinksDialog(QtWidgets.QDialog):
    def __init__(self, parent, doc):
        super().__init__(parent)
        self.setWindowTitle(t("links.title"))
        self.doc = doc
        self.on_link = None             # () -> None: the window links another
        self.on_reload = None           # ([links]) -> None: the window reads their files again
        self.place = None               # ("move" | "turn", link uid): asked for — the window starts the tool
        self.open_block = None          # a link's path: asked to be opened as a project
        layout = QtWidgets.QVBoxLayout(self)
        intro = QtWidgets.QLabel(t("links.intro"))
        intro.setWordWrap(True)
        layout.addWidget(intro)
        top = QtWidgets.QHBoxLayout()
        self.links = QtWidgets.QListWidget()
        self.links.currentRowChanged.connect(lambda _r: self._show_link())
        top.addWidget(self.links, 1)
        side = QtWidgets.QFormLayout()
        self.name_edit = QtWidgets.QLineEdit()
        self.name_edit.editingFinished.connect(self._name_typed)
        side.addRow(t("links.name"), self.name_edit)
        self.prefix_edit = QtWidgets.QLineEdit()
        self.prefix_edit.setMaxLength(8)
        self.prefix_edit.setToolTip(t("links.prefix_tip"))
        self.prefix_edit.editingFinished.connect(self._prefix_typed)
        side.addRow(t("links.prefix"), self.prefix_edit)
        self.coords = []
        for k, label in enumerate(("links.x", "links.y", "links.level")):
            edit = QtWidgets.QLineEdit()
            edit.editingFinished.connect(lambda k=k: self._coord_typed(k))
            side.addRow(t(label), edit)
            self.coords.append(edit)
        self.angle_edit = QtWidgets.QLineEdit()
        self.angle_edit.setToolTip(t("links.angle_tip"))
        self.angle_edit.editingFinished.connect(self._angle_typed)
        side.addRow(t("links.angle"), self.angle_edit)
        self.shown_box = QtWidgets.QCheckBox(t("images.visible"))
        self.shown_box.toggled.connect(lambda on: self._set(visible=bool(on)))
        side.addRow(self.shown_box)
        self.pinned_box = QtWidgets.QCheckBox(t("links.pinned"))
        self.pinned_box.setToolTip(t("links.pinned_tip"))
        self.pinned_box.toggled.connect(lambda on: self._set(locked=bool(on)))
        side.addRow(self.pinned_box)
        # (0.667, the owner: «seria bom que o utilizador escolhesse se quer vincular tabelas existentes, folhas etc»)
        # what comes from the block besides its model, ticked a link each
        self.brings_boxes = {}
        brings = QtWidgets.QHBoxLayout()
        for what in SHOWN_BRINGS:
            box = QtWidgets.QCheckBox(t("links.brings." + what))
            box.setToolTip(t("links.brings.{}_tip".format(what)))
            box.toggled.connect(lambda on, what=what: self._bring(what, bool(on)))
            brings.addWidget(box)
            self.brings_boxes[what] = box
        brings.addStretch(1)
        side.addRow(t("links.brings"), brings)
        top.addLayout(side, 1)
        layout.addLayout(top)
        self.file_label = QtWidgets.QLabel()
        self.file_label.setWordWrap(True)
        self.file_label.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.file_label)
        self.note = QtWidgets.QLabel()
        self.note.setWordWrap(True)
        self.note.setStyleSheet("color: %s;" % theme.C["fail"])
        layout.addWidget(self.note)
        row = QtWidgets.QHBoxLayout()
        self.move_button = QtWidgets.QPushButton(t("links.move"))
        self.move_button.setToolTip(t("links.move_tip"))
        self.move_button.clicked.connect(lambda: self._place("move"))
        self.turn_button = QtWidgets.QPushButton(t("links.turn"))
        self.turn_button.setToolTip(t("links.turn_tip"))
        self.turn_button.clicked.connect(lambda: self._place("turn"))
        self.reload_button = QtWidgets.QPushButton(t("links.reload"))
        self.reload_button.setToolTip(t("links.reload_tip"))
        self.reload_button.clicked.connect(self._reload)
        self.open_button = QtWidgets.QPushButton(t("links.open"))
        self.open_button.setToolTip(t("links.open_tip"))
        self.open_button.clicked.connect(self._open)
        for b in (self.move_button, self.turn_button, self.reload_button, self.open_button):
            row.addWidget(b)
        row.addStretch(1)
        layout.addLayout(row)
        buttons = QtWidgets.QHBoxLayout()
        link = QtWidgets.QPushButton(t("links.link"))
        link.clicked.connect(self._link)
        self.remove_button = QtWidgets.QPushButton(t("links.remove"))
        self.remove_button.setToolTip(t("links.remove_tip"))
        self.remove_button.clicked.connect(self._remove)
        close = QtWidgets.QPushButton(t("elprop.close"))
        close.clicked.connect(self.accept)
        buttons.addWidget(link)
        buttons.addWidget(self.remove_button)
        buttons.addStretch(1)
        buttons.addWidget(close)
        layout.addLayout(buttons)
        self.resize(720, 460)
        self.refresh()

    # ------------------------------------------------------------ what is shown

    def current(self):
        row = self.links.currentRow()
        return self.doc.project_links[row] if 0 <= row < len(self.doc.project_links) else None

    def state_of(self, link):
        """"missing" (no file there), "unread" (never read), "changed" (saved again since it was read) or "read"."""
        if links_model.missing(link.path):
            return "missing"
        if links_model.document(link.path) is None:
            return "unread"
        return "changed" if links_model.stale(link.path) else "read"

    def refresh(self, row=None):
        row = self.links.currentRow() if row is None else row
        blocker = QtCore.QSignalBlocker(self.links)
        self.links.clear()
        for link in self.doc.project_links:
            state = self.state_of(link)
            text = "{} — {}".format(link.prefix, link.name) if link.prefix else link.name
            if state != "read":
                text += "  ({})".format(t("links.state." + state))
            self.links.addItem(text)
        del blocker
        if self.doc.project_links:
            self.links.setCurrentRow(min(max(row, 0), len(self.doc.project_links) - 1))
        self._show_link()

    def _origin(self):
        return np.asarray(getattr(self.doc.ifc, "origin", (0.0, 0.0, 0.0)), dtype=float)

    def _show_link(self):
        link = self.current()
        widgets = (self.name_edit, self.prefix_edit, *self.coords, self.angle_edit, self.shown_box, self.pinned_box,
                   self.move_button, self.turn_button, self.reload_button, self.open_button, self.remove_button,
                   *self.brings_boxes.values())
        for w in widgets:
            w.setEnabled(link is not None)
        if link is None:
            for w in (self.name_edit, self.prefix_edit, *self.coords, self.angle_edit):
                w.setText("")
            self.file_label.setText(t("links.none"))
            return
        sep = decimal_sep()
        self.name_edit.setText(link.name)
        self.prefix_edit.setText(link.prefix)
        where = np.asarray(link.origin, dtype=float) + self._origin()     # (in the set's own coordinates)
        for edit, value in zip(self.coords, where):
            edit.setText(format_length(float(value), sep, decimals=3))
        self.angle_edit.setText(format_angle(float(link.angle), sep))
        for w, value in ((self.shown_box, link.visible), (self.pinned_box, link.locked),
                         *((box, link.wants(what)) for what, box in self.brings_boxes.items())):
            b = QtCore.QSignalBlocker(w)
            w.setChecked(bool(value))
            del b
        state = self.state_of(link)
        block = links_model.document(link.path)
        what = t("links.contents", n=sum(1 for o in block.objects.values() if o.is_bim), s=len(block.sheets),
                 p=len(block.storeys())) if block is not None else ""
        self.file_label.setText("{}\n{}{}".format(link.path, t("links.state_long." + state),
                                                 ("  " + what) if what else ""))
        placed = block is not None and not link.locked
        self.move_button.setEnabled(placed)
        self.turn_button.setEnabled(placed)
        self.open_button.setEnabled(state != "missing")
        self.reload_button.setEnabled(state != "missing")

    # ------------------------------------------------------------ changes

    def _change(self, link, after, label):
        links = [after if c.uid == link.uid else c for c in self.doc.project_links]
        self.doc.execute(ProjectLinksChange(self.doc.project_links, links, label))

    def _set(self, label=None, **fields):
        link = self.current()
        if link is None or all(getattr(link, k) == v for k, v in fields.items()):
            return False
        if link.locked and not set(fields) <= {"locked", "visible", "name", "prefix", "brings"}:
            self.note.setText(t("err.link_locked", f=link.name))
            self._show_link()
            return False
        self._change(link, dataclasses.replace(link, **fields), label or t("cmd.link_change"))
        self.note.setText("")
        self.refresh()
        return True

    def _bring(self, what, on):
        """(0.667) A link's «Folhas» (…) ticked or not: whether the set shows that of the block. One undo step."""
        link = self.current()
        if link is not None and link.wants(what) != on:
            self._set(label=t("cmd.link_brings"), brings=dict(link.brings, **{what: on}))

    def _name_typed(self):
        link = self.current()
        text = self.name_edit.text().strip()
        if link is not None and text and text != link.name:
            self._set(name=text)
        elif link is not None:
            self.name_edit.setText(link.name)

    def _prefix_typed(self):
        link = self.current()
        if link is None:
            return
        text = links_model.clean_prefix(self.prefix_edit.text())
        if text != link.prefix and text and any(c.prefix == text for c in self.doc.project_links if c.uid != link.uid):
            self.note.setText(t("err.link_prefix", p=text))
            self.prefix_edit.setText(link.prefix)
            return
        if text != link.prefix:
            self._set(prefix=text)
        else:
            self.prefix_edit.setText(link.prefix)

    def _coord_typed(self, k):
        link = self.current()
        if link is None:
            return
        value = parse_length(self.coords[k].text())
        if value is None:
            self.note.setText(t("err.bad_value", t=self.coords[k].text()))
            self._show_link()
            return
        origin = list(float(c) for c in link.origin)
        origin[k] = float(value) - float(self._origin()[k])
        if abs(origin[k] - float(link.origin[k])) < 1e-9:
            self._show_link()
            return
        self._set(label=t("cmd.link_move"), origin=tuple(origin))

    def _angle_typed(self):
        link = self.current()
        if link is None:
            return
        value = parse_angle(self.angle_edit.text())
        if value is None:
            self.note.setText(t("err.bad_value", t=self.angle_edit.text()))
            self._show_link()
            return
        value = (float(value) + 180.0) % 360.0 - 180.0
        if abs(value - float(link.angle)) < 1e-9:
            self._show_link()
            return
        self._set(label=t("cmd.link_turn"), angle=value)

    def _place(self, mode):
        link = self.current()
        if link is None:
            return
        self.place = (mode, link.uid)
        self.accept()

    def _open(self):
        link = self.current()
        if link is None:
            return
        self.open_block = link.path
        self.accept()

    def _reload(self):
        link = self.current()
        if link is not None and self.on_reload is not None:
            self.on_reload([link])
        self.refresh()

    def _link(self):
        if self.on_link is not None:
            self.on_link()
        self.refresh(len(self.doc.project_links) - 1)

    def _remove(self):
        link = self.current()
        if link is None:
            return
        self.doc.execute(ProjectLinksChange(self.doc.project_links,
                                            [c for c in self.doc.project_links if c.uid != link.uid],
                                            t("cmd.link_remove")))
        self.note.setText("")
        self.refresh()


# ---------------------------------------------------------------- the window's part

def read_links(window, links=None, again=False):
    """The blocks of the project in front read (again): those never read or saved again since — `again`: every one
    of `links` whose file is there. In a worker, the window alive (run_busy); each becomes its Document here, the
    one it takes the place of emptied here too (an IFC is freed where the window lives). The 3D view shows them
    after. Returns (how many were read, [(file name, error)])."""
    doc = window.doc
    links = list(doc.project_links) if links is None else list(links)
    if again:
        todo, seen = [], set()
        for link in links:
            k = links_model.key_of(link.path)
            if k not in seen and not links_model.missing(link.path):
                seen.add(k)
                todo.append(link.path)
    else:
        todo = links_model.to_read(links)
    if not todo:
        return 0, []

    def work():
        out = []
        for path in todo:
            try:
                out.append((path,) + tuple(links_model.read(path)) + (None,))
            except Exception as exc:  # noqa: BLE001 — a block that cannot be read never stops the set
                out.append((path, None, None, exc))
        return out

    names = ", ".join(os.path.basename(p) for p in todo)
    found = window.run_busy(work, t("links.reading", f=names))
    done, failed = 0, []
    for path, opened, stamp, error in found:
        if error is not None:
            failed.append((os.path.basename(path), error))
            continue
        _doc, old = links_model.adopt(path, opened, stamp)
        if old is not None:
            old.discard()
        done += 1
    gc.collect()                                # (where the window lives: what the old blocks held, freed now)
    if done:
        doc._changed.add(LINKS_CHANGED)
        doc._notify()
    return done, failed


def tell_read(window, done, failed, quiet=False):
    """What read_links did, in the status bar: the blocks that could not be read first (a warning)."""
    if failed:
        window.message(t("err.links_read", f=", ".join(name for name, _e in failed), e=failed[0][1]), warning=True)
    elif done and not quiet:
        window.message(t("info.links_read", n=done))


def missing_names(doc):
    return [c.name for c in doc.project_links if links_model.missing(c.path)]


def after_opening(window):
    """A project just opened (or brought to the front): its blocks read, those whose files are gone said."""
    doc = window.doc
    if not doc.project_links:
        return
    done, failed = read_links(window)
    gone = missing_names(doc)
    if failed:
        tell_read(window, done, failed)
    elif gone:
        window.message(t("err.links_missing", f=", ".join(gone)), warning=True)
    elif done:
        window.message(t("info.links_read", n=done))


def link_project(window, path=None):
    """Inserir ▸ Vincular ▸ Projeto: a block's file linked to the project in front, its origin on this one's and
    not turned (the block already drawn in its place is in its place; else Projetos vinculados moves it). Its sheets
    get the first prefix free (A, B…). Returns the link, or None."""
    doc = window.doc
    if path is None:
        start = os.path.dirname(doc.path) if doc.path else os.path.expanduser("~")
        path, _ = QtWidgets.QFileDialog.getOpenFileName(window, t("act.project_link"), start, t("file.filter"))
        if not path:
            return None
    path = os.path.abspath(path)
    name = os.path.basename(path)
    if links_model.same_file(path, doc.path):
        window.message(t("err.link_itself", f=name), warning=True)
        return None
    if links_model.missing(path):
        window.message(t("err.links_missing", f=name), warning=True)
        return None
    window.tool.cancel()
    link = links_model.ProjectLink(os.path.splitext(name)[0], path, prefix=links_model.next_prefix(doc.project_links))
    _done, failed = read_links(window, [link])
    if failed or links_model.document(path) is None:
        window.message(t("err.links_read", f=name, e=failed[0][1] if failed else ""), warning=True)
        return None
    doc.execute(ProjectLinksChange(doc.project_links, doc.project_links + [link], t("cmd.link_project")))
    window.viewport.zoom_extents()
    block = links_model.document(path)
    window.message(t("info.project_linked", f=name, n=sum(1 for o in block.objects.values() if o.is_bim),
                     p=link.prefix))
    return link


def choose(window, uid, open_it=False):
    """(0.670) A linked block clicked in the canvas (tools/select.py): its box drawn in the selection's colour and what
    it is said below (its name, its file, where it is); clicked twice, Projetos vinculados opened on it. Returns the
    link, or None."""
    link = next((c for c in getattr(window.doc, "project_links", None) or () if c.uid == uid), None)
    if link is None:
        return None
    window.viewport.show_link_box(uid)
    x, y, z = (format_length(float(c), decimal_sep()) for c in link.origin)
    name = "{} — {}".format(link.prefix, link.name) if link.prefix else link.name
    window.message(t("links.chosen", name=name, f=os.path.basename(link.path), x=x, y=y, z=z,
                     a=format_angle(float(link.angle), decimal_sep())))
    if open_it:            # (0.673: after the click — a window opened inside the mouse's press kept the canvas
        # waiting for its release, and the next click on empty space did not let the block go)
        QtCore.QTimer.singleShot(0, lambda: show_links(window, uid))
    return link


def show_links(window, uid=None):
    """Inserir ▸ Vincular ▸ Projetos vinculados…: the dialog — (0.670) on the link `uid` when given (a block clicked
    twice in the canvas); after it, the tool it asked for (move or turn a block with the mouse) or the block it asked
    to open."""
    dialog = ProjectLinksDialog(window, window.doc)
    rows = [k for k, c in enumerate(window.doc.project_links) if c.uid == uid]
    if rows:
        dialog.refresh(rows[0])
    dialog.on_link = lambda: link_project(window)
    dialog.on_reload = lambda links: tell_read(window, *read_links(window, links, again=True))
    window._links_dialog = dialog
    dialog.exec()
    window._links_dialog = None
    if dialog.place is not None:
        mode, uid = dialog.place
        window.set_tool("place_link")
        window.tool.mode, window.tool.only = mode, uid
        window.set_hint(window.tool.hint())
    elif dialog.open_block:
        window.open_path(dialog.open_block)
    return dialog
