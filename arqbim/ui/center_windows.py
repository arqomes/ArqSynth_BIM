"""The small floating windows (dialogs, tool windows) open in the middle of the program's window.

The owner, 2026-11-10: «no canto muitas vezes não percebo se elas estão ali». Under WSLg (and some Windows set-ups)
a new top-level dialog was placed by the system, often in a corner. One filter on the application centres every
dialog / tool window each time it is shown, over the main window (or the screen, when there is none).
Menus, tooltips, the splash and floating dock panels are left where they are.

(0.587, the owner: «quando abro algumas janelas… ela aparece, desaparece, para depois aparecer») Measured under
WSLg: a dialog was moved four times as it opened — centred here, centred again by the main window, put at the
screen's corner (38, 59) by WSLg's window manager, centred once more a moment later. Now it is placed once, before
it is on the screen, where it will stay (its title bar counted, from the main window's: before it is on the screen
Qt does not know it yet, and the first place was some 26 px off — one more jump); the main window no longer centres
dialogs; photographed, the system's corner never reaches the screen. Once on the screen it is measured: the first one
may be put right once (~32 px: its frame was guessed), the error learnt — the next ones appear in the middle at once.
"""

from PySide6 import QtCore, QtGui, QtWidgets

_KINDS = (QtCore.Qt.WindowType.Dialog, QtCore.Qt.WindowType.Tool, QtCore.Qt.WindowType.Sheet)


def _main_window():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QMainWindow) and w.isVisible():
            return w
    return None


def _anchor_rect(widget):
    """Where the middle is: the window it belongs to, else the main window, else the screen."""
    owner = widget.parentWidget()
    owner = owner.window() if owner is not None else None
    if owner is None or not owner.isVisible() or owner is widget:
        owner = _main_window()
    if owner is not None:
        return owner.frameGeometry()
    screen = widget.screen() or QtWidgets.QApplication.primaryScreen()
    return screen.availableGeometry()


def _margins(widget):
    """(left, top, right, bottom) of the frame the system puts round the window — its own once it is on the screen,
    else the main window's (the same title bar), else none."""
    frame, inner = widget.frameGeometry(), widget.geometry()
    if frame.size() != inner.size():
        return (inner.left() - frame.left(), inner.top() - frame.top(),
                frame.right() - inner.right(), frame.bottom() - inner.bottom())
    main = _main_window()
    if main is not None and main is not widget:
        f, g = main.frameGeometry(), main.geometry()
        if f.size() != g.size() and not main.isMaximized():
            return (g.left() - f.left(), g.top() - f.top(), f.right() - g.right(), f.bottom() - g.bottom())
    return (0, 0, 0, 0)


def target(widget):
    """The top-left corner (of its frame) that puts the window in the middle, whole on the screen."""
    rect = _anchor_rect(widget)
    size = widget.geometry().size()
    if size.width() <= 1:
        size = widget.sizeHint()
    left, top, right, bottom = _margins(widget)
    w, h = size.width() + left + right, size.height() + top + bottom
    x = rect.x() + (rect.width() - w) // 2
    y = rect.y() + (rect.height() - h) // 2
    screen = QtWidgets.QApplication.screenAt(rect.center()) or QtWidgets.QApplication.primaryScreen()
    if screen is not None:                         # (whole on the screen)
        area = screen.availableGeometry()
        x = max(area.left(), min(x, area.right() - w))
        y = max(area.top(), min(y, area.bottom() - h))
    return QtCore.QPoint(x, y)


def center(widget):
    place = target(widget)
    if widget.pos() != place:                      # (no move — no jump — when it is already there)
        widget.move(place)


class _Centerer(QtCore.QObject):
    def eventFilter(self, obj, event):
        if type(event) is not QtGui.QShowEvent:    # (0.602: every other event of the program passed on at once)
            return False
        if (event.type() == QtCore.QEvent.Type.Show and isinstance(obj, QtWidgets.QWidget) and obj.isWindow()
                and obj.windowType() in _KINDS and not isinstance(obj, (QtWidgets.QDockWidget, QtWidgets.QMenu))
                and not obj.property("keep_position")):
            # (before it is on the screen: Qt asks the system for this place) — with what the windows before it were
            # found off by once on the screen (_BIAS)
            place = target(obj) + _BIAS[0]
            if obj.pos() != place:
                obj.move(place)
            QtCore.QTimer.singleShot(CHECK_MS, lambda w=obj: _check(w))
        return False


CHECK_MS = 80                   # (0.587) once on the screen (WSLg's window manager is done with it after ~30 ms)
_BIAS = [QtCore.QPoint(0, 0)]   # how far off the place given before a window is on the screen turned out, learnt


def _check(widget):
    """(0.587) Once on the screen: where it is, measured (photographs of the screen under WSLg agree with what Qt reads
    back then). Off the middle (its frame not known before, its size changed meanwhile): moved there — and the error
    learnt, so that the next windows are put right before they appear, without that jump."""
    try:
        if not widget.isVisible():
            return
        place = target(widget)
        error = place - widget.pos()
        if abs(error.x()) + abs(error.y()) > 4:
            widget.move(place)
            _BIAS[0] = _BIAS[0] + error
    except RuntimeError:                           # (closed and gone already)
        pass


_filter = None


def install(app):
    global _filter
    if _filter is None:
        _filter = _Centerer(app)
        app.installEventFilter(_filter)
