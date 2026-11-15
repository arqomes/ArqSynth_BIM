"""(0.377) Where a menu opens. At the screen's foot a menu opened downwards went under the Windows taskbar:
in WSLg Qt does not know the taskbar is there (the screen's free area is the whole screen), so its own
turning round never happens. A menu that would reach that room opens upwards instead."""

from PySide6 import QtCore, QtGui

TASKBAR_PX = 56                                  # the Windows taskbar's room at the screen's foot


def _free_foot(point):
    """The lowest y a menu may reach on the screen at `point` (None: no screen)."""
    screen = QtGui.QGuiApplication.screenAt(point) or QtGui.QGuiApplication.primaryScreen()
    return None if screen is None else (screen.availableGeometry().bottom() - TASKBAR_PX,
                                        screen.availableGeometry().top())


class _KeepUp(QtCore.QObject):
    """Moves a menu shown by Qt itself (a submenu) up when it reaches the taskbar's room — just after it is
    shown: Qt places it again after its Show event."""

    def eventFilter(self, menu, event):
        if event.type() == QtCore.QEvent.Type.Show:
            QtCore.QTimer.singleShot(0, menu, lambda: self._up(menu))
        return False

    @staticmethod
    def _up(menu):
        if not menu.isVisible():
            return
        box = menu.geometry()
        room = _free_foot(box.center())
        if room is not None and box.bottom() > room[0]:
            menu.move(box.x(), max(room[1], box.y() - (box.bottom() - room[0])))


def keep_up(menu):
    """`menu` (a submenu: Qt places it) never goes under the taskbar — once per menu."""
    if not menu.property("arqsynth_keep_up"):
        menu.setProperty("arqsynth_keep_up", True)
        menu.installEventFilter(_KeepUp(menu))
    return menu


class _OpenUp(QtCore.QObject):
    """(0.586, the owner: «as opções não devem abrir para baixo pois ficam ocultas. deve abrir para cima») A footer
    button's menu: always above its button, its foot on the button's top — moved just after Qt places it."""

    def __init__(self, menu, button):
        super().__init__(menu)
        self.button = button

    def eventFilter(self, menu, event):
        if event.type() == QtCore.QEvent.Type.Show:
            self._up(menu)                               # (at once: no flash under the button…)
            QtCore.QTimer.singleShot(0, menu, lambda: self._up(menu))     # (…and again after Qt's own placing)
        return False

    def _up(self, menu):
        if not menu.isVisible():
            return
        try:
            top = self.button.mapToGlobal(QtCore.QPoint(0, 0))
        except RuntimeError:
            return
        box = menu.geometry()
        room = _free_foot(top)
        y = top.y() - box.height()
        if room is not None:
            y = max(room[1], y)
        if box.y() != y:
            menu.move(box.x(), y)


def open_up(menu, button):
    """`menu`, opened from `button` at the window's foot, always opens upwards (once per menu)."""
    if menu is not None and not menu.property("arqsynth_open_up"):
        menu.setProperty("arqsynth_open_up", True)
        menu.installEventFilter(_OpenUp(menu, button))
    return menu


def footer_up(*bars):
    """Every button's menu in these footer bars opens upwards (its submenus kept off the taskbar too)."""
    from PySide6 import QtWidgets
    for bar in bars:
        if bar is None:
            continue
        for button in bar.findChildren(QtWidgets.QToolButton):
            menu = button.menu()
            if menu is None and button.defaultAction() is not None:
                menu = button.defaultAction().menu()
            if menu is not None:
                open_up(menu, button)
                for sub in menu.findChildren(QtWidgets.QMenu):
                    keep_up(sub)


def menu_point(menu, point):
    """Where `menu`, asked to open at `point` (global), goes: there, or above it when it would reach the
    screen's foot (the taskbar's room left free)."""
    room = _free_foot(point)
    height = menu.sizeHint().height()
    if room is not None and point.y() + height > room[0]:
        return QtCore.QPoint(point.x(), max(room[1], point.y() - height))
    return point


def above(menu, widget, x=None):
    """The point where `menu` opens upwards from `widget`'s foot (its foot on the widget's foot) — for a button at
    the window's foot, as the settings gear. x: from the widget's left (default: its right side)."""
    foot = widget.mapToGlobal(QtCore.QPoint(widget.width() if x is None else x, widget.height()))
    return foot - QtCore.QPoint(0, menu.sizeHint().height())
