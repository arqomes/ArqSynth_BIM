"""(0.667) The linked blocks' sheets in the set's window (docs/PLANO-VINCULO-DE-PROJETOS.md, step 2): listed in the
navigator's «Folhas» under each block, opened in a window of their own to be looked at (nothing of a block is changed
from the set), exported to PDF and printed — alone, a block's, or all of them after the set's own.

The pages are model/link_sheets': made with the block's Document as it was last read. The drawings (hidden lines) are
made in the window's worker thread and kept until the block is read again."""

import os

from PySide6 import QtCore, QtGui, QtWidgets

from .. import __version__
from ..i18n import t
from ..model import link_sheets
from ..model import sheets as sheets_model
from ..model.document import LINKS_CHANGED
from . import pdf
from .sheet_view import PAPER_BG, ZOOM_LEAST, ZOOM_MOST, ZOOM_STEP

ACTIONS = ("open_linked", "export_linked", "print_linked", "export_with_links", "print_with_links")


def _credit():
    return "ArqSynth BIM {}".format(__version__)


def _own_company(window):
    """The company title block in use put back to the set's (title_texts of a block's sheet sets the block's)."""
    sheets_model.use_company(window.doc.title_block.get(sheets_model.COMPANY_KEY))


def pages(window, chosen):
    """The pages of [(link, block, sheet)], in that order: their drawings made (in the worker thread, with the
    progress window) when they are not kept."""
    blocks = {}
    for link, block, sheet in chosen:
        blocks.setdefault(id(block), (link, block, []))[2].append(sheet)
    for link, block, sheets in blocks.values():
        need = link_sheets.missing(link, block, sheets)
        if need:
            made = window.run_busy(lambda b=block, n=need: link_sheets.make(b, n), t("pdf.working"))
            link_sheets.keep(link, block, made)

    def label(block, kind, ref):
        return window.view_label(kind, ref, block)

    try:
        return [link_sheets.page(link, block, sheet, label) for link, block, sheet in chosen]
    finally:
        _own_company(window)


def _picked(window, link_uid, sheet_uid):
    """[(link, block, sheet)] a command works on: one sheet, a block's, or every block's (those with something on
    them)."""
    links = window.doc.project_links
    if sheet_uid is not None:
        found = link_sheets.find(links, link_uid, sheet_uid)
        return [found] if found is not None and (found[2].views or found[2].imports) else []
    return link_sheets.chosen(links, link_uid)


def _all_pages(window, chosen, with_own):
    """The pages to write: the set's own first (with_own), then the blocks'."""
    own = [s for s in window.doc.sheets if s.views or s.imports] if with_own else []
    out = [link_sheets.own_page(window.doc, p) for p in window._sheet_pages(own)] if own else []
    return out + pages(window, chosen)


def _name(window, chosen, link_uid, sheet_uid, with_own):
    if with_own:
        return t("sheet.file_all")
    if sheet_uid is not None and chosen:
        return link_sheets.title_of(*chosen[0]).replace(" · ", " ")
    link = next((x for x in window.doc.project_links if x.uid == link_uid), None)
    return link.name if link is not None else t("sheet.file_all")


def export(window, link_uid=None, sheet_uid=None, with_own=False, path=None):
    """The blocks' sheets to one PDF, a page each: one sheet (link_uid, sheet_uid), a block's (link_uid) or every
    block's; with_own: the set's own sheets first. path: where (asked when None). Returns the path, or None."""
    chosen = _picked(window, link_uid, sheet_uid)
    if not chosen and not (with_own and any(s.views or s.imports for s in window.doc.sheets)):
        window.message(t("info.link_sheets_none"), warning=True)
        return None
    if path is None:
        from .main_window import _documents_dir
        doc = window.doc
        base = os.path.splitext(doc.path)[0] if doc.path else os.path.join(_documents_dir(), "projeto")
        name = _name(window, chosen, link_uid, sheet_uid, with_own)
        path, _ = QtWidgets.QFileDialog.getSaveFileName(window, t("sheet.export"), "{} - {}.pdf".format(base, name),
                                                        t("pdf.filter"))
        if not path:
            return None
    if not path.lower().endswith(".pdf"):
        path += ".pdf"
    try:
        made = _all_pages(window, chosen, with_own)
        pdf.write_sheets(path, made, _credit())
    finally:
        _own_company(window)
    window.message(t("info.sheets_pdf", f=os.path.basename(path), n=len(made)))
    return path


def print_out(window, link_uid=None, sheet_uid=None, with_own=False, printer=None):
    """The same sheets to a printer (its dialog first, unless one is given). Returns how many pages, or None."""
    chosen = _picked(window, link_uid, sheet_uid)
    if not chosen and not (with_own and any(s.views or s.imports for s in window.doc.sheets)):
        window.message(t("info.link_sheets_none"), warning=True)
        return None
    if printer is None:
        from PySide6 import QtPrintSupport
        printer = QtPrintSupport.QPrinter(QtPrintSupport.QPrinter.PrinterMode.HighResolution)
        dialog = QtPrintSupport.QPrintDialog(printer, window)
        dialog.setWindowTitle(t("sheet.print"))
        if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return None
    try:
        made = _all_pages(window, chosen, with_own)
        pdf.print_sheets(printer, made, _credit())
    finally:
        _own_company(window)
    window.message(t("info.sheets_printed", n=len(made)))
    return len(made)


def publish(window, name, fmt="pdf", path=None):
    """(0.672) Folhas ▸ Publicar um conjunto, in a set with linked blocks: the set's own sheets in `name` and then the
    blocks' sheets in a set of that name (in their files) — one PDF named after it, or a PNG / SVG each in a folder.
    path: the PDF, or the folder (asked when None). Returns the path, or None (nothing in it, or not given)."""
    doc = window.doc
    own = [s for s in sheets_model.in_set(doc.sheets, name) if s.views or s.imports]
    chosen = link_sheets.in_set(doc.project_links, name)
    if not own and not chosen:
        window.message(t("info.set_empty", name=name), warning=True)
        return None
    from .main_window import _documents_dir
    base = os.path.splitext(doc.path)[0] if doc.path else os.path.join(_documents_dir(), "projeto")
    images = fmt in ("png", "svg")
    if path is None and images:
        path = QtWidgets.QFileDialog.getExistingDirectory(window, t("sheet.export_" + fmt), os.path.dirname(base))
    elif path is None:
        path, _ = QtWidgets.QFileDialog.getSaveFileName(window, t("sheet.export"), "{} - {}.pdf".format(base, name),
                                                        t("pdf.filter"))
    if not path:
        return None
    if not images and not path.lower().endswith(".pdf"):
        path += ".pdf"
    try:
        made = ([link_sheets.own_page(doc, p) for p in window._sheet_pages(own)] if own else []) + \
            pages(window, chosen)
        if images:
            written = pdf.write_images(path, made, fmt, credit=_credit())
        else:
            pdf.write_sheets(path, made, _credit())
    finally:
        _own_company(window)
    if images:
        window.message(t("info.sheets_images", n=len(written), fmt=fmt.upper(), f=path))
    else:
        window.message(t("info.set_published", name=name, f=os.path.basename(path), n=len(made), b=len(chosen)))
    return path


TAB = "linksheet"           # (0.673) a block's sheet's tab: (TAB, link uid, sheet uid), as the navigator's item


def _in_tabs(window):
    """(0.673) The window has the views' tabs (the program's own): a block's sheet is shown in one, as a sheet of the
    set's; without them (a test's stand-in), in a window of its own."""
    return hasattr(window, "views") and hasattr(window, "_central_add")


def open_sheet(window, link_uid, sheet_uid):
    """A block's sheet shown — (0.673) in a tab of the views, as the set's own sheets (the navigator's double click);
    else in a window of its own. Made when first asked for. Returns the page, or None when the sheet is not there."""
    if link_sheets.find(window.doc.project_links, link_uid, sheet_uid) is None:
        return None
    if _in_tabs(window):
        window.views.open((TAB, link_uid, sheet_uid))         # (shown by show_in_tab, the tab chosen)
        return getattr(window, "_linked_sheet_window", None)
    shown = getattr(window, "_linked_sheet_window", None)
    if shown is None:
        shown = window._linked_sheet_window = LinkedSheetWindow(window)
    shown.show_sheet(link_uid, sheet_uid)
    shown.show()
    shown.raise_()
    return shown


def show_in_tab(window, link_uid, sheet_uid):
    """(0.673) Its tab chosen: the page put over the 3D canvas (MainWindow._show_view), as a sheet's."""
    page = getattr(window, "_linked_sheet_window", None)
    if page is None:
        page = window._linked_sheet_window = LinkedSheetWindow(window, in_tab=True)
    page.show()
    page.show_sheet(link_uid, sheet_uid)
    return page


def tab_label(doc, key):
    """(0.673) A block's sheet's tab: «A-01 · Planta do piso 0»; None when it is gone."""
    found = link_sheets.find(doc.project_links, key[1], key[2]) if len(key) > 2 else None
    return link_sheets.title_of(*found) if found is not None and found[2] is not None else None


def action(window, what, *args):
    """The navigator's commands on the blocks' sheets (MainWindow.sheet_action)."""
    if what == "open_linked":
        return open_sheet(window, *args)
    if what == "export_linked":                 # (link uid, sheet uid or None)
        return export(window, *args)
    if what == "print_linked":
        return print_out(window, *args)
    if what == "export_with_links":
        return export(window, with_own=True)
    if what == "print_with_links":
        return print_out(window, with_own=True)
    return None


class LinkedSheetCanvas(QtWidgets.QWidget):
    """A block's sheet drawn to fit: the wheel brings the paper under the mouse nearer, dragging moves it, a double
    click shows it whole again. Nothing on it is picked or moved: it is the block's."""

    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner            # the LinkedSheetWindow (not QWidget.window())
        self.zoom = 1.0
        self.pan = (0.0, 0.0)         # px: the paper moved so from the middle
        self._grabbed = None          # the mouse where it last was while dragging
        self.setMinimumSize(320, 200)

    def _paper(self):
        shown = self.owner.shown
        return shown[0].size() if shown is not None else sheets_model.PAPERS["A3"]

    def fit(self):
        """(pixels per mm, x, y of the paper's corner)."""
        w, h = self._paper()
        s = min((self.width() - 24) / w, (self.height() - 24) / h) * self.zoom
        return s, (self.width() - w * s) / 2 + self.pan[0], (self.height() - h * s) / 2 + self.pan[1]

    def fit_all(self):
        self.zoom, self.pan = 1.0, (0.0, 0.0)
        self.update()

    def zoom_at(self, factor, at=None):
        at = at if at is not None else QtCore.QPointF(self.width() / 2, self.height() / 2)
        s, x0, y0 = self.fit()
        x, y = (at.x() - x0) / s, (at.y() - y0) / s
        self.zoom = min(max(self.zoom * factor, ZOOM_LEAST), ZOOM_MOST)
        if self.zoom <= ZOOM_LEAST + 1e-9:
            self.pan = (0.0, 0.0)
        else:
            s, x0, y0 = self.fit()
            self.pan = (self.pan[0] + at.x() - (x0 + x * s), self.pan[1] + at.y() - (y0 + y * s))
        self.update()

    def wheelEvent(self, event):
        steps = event.angleDelta().y() / 120.0
        if steps:
            self.zoom_at(ZOOM_STEP ** steps, event.position())
        event.accept()

    def mousePressEvent(self, event):
        self._grabbed = event.position()

    def mouseMoveEvent(self, event):
        if self._grabbed is not None and self.zoom > ZOOM_LEAST + 1e-9:
            now = event.position()
            self.pan = (self.pan[0] + now.x() - self._grabbed.x(), self.pan[1] + now.y() - self._grabbed.y())
            self._grabbed = now
            self.update()

    def mouseReleaseEvent(self, _event):
        self._grabbed = None

    def mouseDoubleClickEvent(self, _event):
        self.fit_all()

    def paintEvent(self, _event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), PAPER_BG)
        shown = self.owner.shown
        if shown is None:
            painter.end()
            return
        sheet, placed, texts = shown
        s, x0, y0 = self.fit()
        w, h = sheet.size()
        painter.fillRect(QtCore.QRectF(x0 + 3, y0 + 3, w * s, h * s), QtGui.QColor(0, 0, 0, 60))   # shadow
        painter.fillRect(QtCore.QRectF(x0, y0, w * s, h * s), QtGui.QColor("white"))
        painter.translate(x0, y0)
        try:
            pdf.paint_sheet(painter, s, (w, h), texts, placed, template=sheet.template, imports=sheet.imports)
        finally:
            painter.end()
            _own_company(self.owner.host)


class LinkedSheetWindow(QtWidgets.QWidget):
    """A block's sheet, to be looked at from the set: its page as the block has it, with the link's prefix in its
    number; the block's other sheets one after the other; exported, printed, or its block opened to change it.
    (0.673) In the program, a page in the middle under its own tab (in_tab), as the set's sheets; else a window."""

    def __init__(self, host, in_tab=False):
        super().__init__(host.centralWidget() if in_tab else host)
        self.host = host              # the main window
        self.in_tab = in_tab
        self.link_uid = self.sheet_uid = None
        self.shown = None             # the page shown: (Sheet, [(drawing, Frame, label)], title block texts)
        if in_tab:
            self.hide()
            host._central_add(self, 1)
        else:
            self.setWindowFlag(QtCore.Qt.WindowType.Window, True)
            self.resize(980, 720)
        self.canvas = LinkedSheetCanvas(self)
        self.note = QtWidgets.QLabel()
        self.note.setWordWrap(True)
        self.previous_button = QtWidgets.QPushButton(t("lsheet.previous"))
        self.next_button = QtWidgets.QPushButton(t("lsheet.next"))
        self.fit_button = QtWidgets.QPushButton(t("sheet.zoom_all"))
        self.export_button = QtWidgets.QPushButton(t("lsheet.export"))
        self.print_button = QtWidgets.QPushButton(t("lsheet.print"))
        self.block_button = QtWidgets.QPushButton(t("links.open"))
        self.block_button.setToolTip(t("links.open_tip"))
        self.previous_button.clicked.connect(lambda: self.step(-1))
        self.next_button.clicked.connect(lambda: self.step(1))
        self.fit_button.clicked.connect(self.canvas.fit_all)
        self.export_button.clicked.connect(lambda: export(self.host, self.link_uid, self.sheet_uid))
        self.print_button.clicked.connect(lambda: print_out(self.host, self.link_uid, self.sheet_uid))
        self.block_button.clicked.connect(self.open_block)
        bar = QtWidgets.QHBoxLayout()
        for button in (self.previous_button, self.next_button, self.fit_button):
            bar.addWidget(button)
        bar.addStretch(1)
        for button in (self.export_button, self.print_button, self.block_button):
            bar.addWidget(button)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addLayout(bar)
        layout.addWidget(self.canvas, 1)
        layout.addWidget(self.note)
        self._listened = []           # (0.673) the projects' Documents it listens to (several projects open)
        self._listen()

    def _listen(self):
        """The project in front's changes followed (a page in the window's middle outlives a project switched to)."""
        doc = self.host.doc
        if not any(d is doc for d in self._listened):
            doc.subscribe(self._document_changed)
            self._listened.append(doc)

    def _found(self):
        return link_sheets.find(self.host.doc.project_links, self.link_uid, self.sheet_uid)

    def _siblings(self):
        found = link_sheets.find(self.host.doc.project_links, self.link_uid)
        return [s.uid for s in found[1].sheets] if found is not None else []

    def show_sheet(self, link_uid, sheet_uid):
        if (link_uid, sheet_uid) != (self.link_uid, self.sheet_uid):
            self.canvas.zoom, self.canvas.pan = 1.0, (0.0, 0.0)
        self.link_uid, self.sheet_uid = link_uid, sheet_uid
        self._listen()
        self.refresh()

    def refresh(self):
        """The page made again from the block as it was last read; the window closes when its sheet is gone (the
        link removed, its sheets no longer brought, the sheet deleted in the block)."""
        found = self._found()
        if found is None:
            self.shown = None
            if not self.in_tab:                             # (0.673: in a tab, the tabs close it — _view_exists —
                self.hide()                                 #  and put the canvas back: MainWindow._show_view)
            else:
                self.canvas.update()
            return
        link, block, sheet = found
        self.shown = pages(self.host, [found])[0]
        self.setWindowTitle(t("lsheet.title", sheet=link_sheets.title_of(link, block, sheet), block=link.name))
        self.note.setText(t("lsheet.note", block=link.name))
        uids = self._siblings()
        k = uids.index(sheet.uid) if sheet.uid in uids else 0
        self.previous_button.setEnabled(k > 0)
        self.next_button.setEnabled(k < len(uids) - 1)
        self.canvas.update()

    def step(self, by):
        """The block's sheet before (-1) or after (1) the one shown."""
        uids = self._siblings()
        if self.sheet_uid not in uids:
            return
        k = uids.index(self.sheet_uid) + by
        if not 0 <= k < len(uids):
            return
        if self.in_tab and self.host.views.retarget((TAB, self.link_uid, uids[k])):
            return                                          # (0.673: that sheet has its tab: shown there)
        self.show_sheet(self.link_uid, uids[k])

    def open_block(self):
        """The block's own file opened as a project (in another tab), to change the sheet there."""
        found = self._found()
        if found is not None:
            self.host.open_path(found[0].path)

    def text(self):
        """What it shows, in words (used by tests): its title and one line per view."""
        if self.shown is None:
            return ""
        _sheet, placed, texts = self.shown
        lines = ["{} {}".format(texts["number"], texts["title"])]
        lines += ["{}: 1:{}".format(label, frame.scale) for _d, frame, label in placed]
        return "\n".join(lines)

    def _document_changed(self, changed=None, _removed=None):
        if self.isVisible() and (changed is None or LINKS_CHANGED in changed):
            QtCore.QTimer.singleShot(0, self._later)       # (out of the document's notification)

    def _later(self):
        if self.isVisible():
            self.refresh()
