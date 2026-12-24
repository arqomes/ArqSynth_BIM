"""Main window title bar with quick access to the window's existing actions."""

import math

from PySide6 import QtCore, QtGui, QtWidgets

from ..i18n import t
from . import ribbon, theme

Qt = QtCore.Qt
_RESIZE_MARGIN = 5


def configure_window(window):
    """Use Qt's Windows caption controls when available. Other platforms draw their own."""
    flags = Qt.WindowType
    if QtGui.QGuiApplication.platformName() == "windows":
        # Before the native window is created, bypass QWidget's automatic WindowTitleHint.
        window.overrideWindowFlags(flags.Window | flags.ExpandedClientAreaHint | flags.NoTitleBarBackgroundHint
                                   | flags.CustomizeWindowHint | flags.WindowSystemMenuHint
                                   | flags.WindowMinMaxButtonsHint | flags.WindowCloseButtonHint)
        window.setAttribute(Qt.WidgetAttribute.WA_ContentsMarginsRespectsSafeArea, False)
    else:
        window.setWindowFlag(flags.FramelessWindowHint)


class _ProjectLabel(QtWidgets.QLabel):
    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setPen(theme.colour("text"))
        text = self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideMiddle, self.width())
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)


class TitleBar(QtWidgets.QWidget):
    def __init__(self, window, actions, on_theme, brand_tip):
        super().__init__(window)
        self.setObjectName("title_bar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
        self.setFixedHeight(34)
        self._system_caption = bool(window.windowFlags() & Qt.WindowType.ExpandedClientAreaHint)

        row = self._row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(10, 0, 6, 0)
        row.setSpacing(2)
        mark = QtWidgets.QLabel(self)
        mark.setPixmap(window.windowIcon().pixmap(20, 20))
        mark.setToolTip(brand_tip)
        mark.setAccessibleName(brand_tip)
        row.addWidget(mark)
        row.addSpacing(6)

        self.buttons = {}
        for name in ("new", "open", "save", "undo", "redo", "sync"):
            if name in ("undo", "sync"):
                divider = QtWidgets.QFrame(self)
                divider.setObjectName("title_separator")
                divider.setFixedSize(1, 16)
                row.addWidget(divider)
            button = ribbon.RibbonButton(self)
            button.setDefaultAction(actions[name])
            self._add_button(name, button)

        row.addSpacing(12)
        self.project = _ProjectLabel(self)
        self.project.setTextFormat(Qt.TextFormat.PlainText)
        self.project.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
        row.addWidget(self.project, 1)

        button = QtWidgets.QToolButton(self)
        button.setToolTip(t("tip.theme_menu"))
        button.setAccessibleName(t("caption.theme"))
        button.clicked.connect(lambda: on_theme())
        self._add_button("theme", button)

        button = ribbon.RibbonButton(self)
        button.setDefaultAction(actions["help"])
        self._add_button("help", button)

        if self._system_caption:
            row.setContentsMargins(10, 0, 136, 0)
        else:
            row.addSpacing(6)
            self._window_controls(window)
            window.setAttribute(Qt.WidgetAttribute.WA_Hover)
            window.installEventFilter(self)
        self.restyle()

    def _add_button(self, name, button):
        button.setObjectName("quick_" + name)
        button.setIconSize(QtCore.QSize(ribbon.HEADER_ICON_SIZE, ribbon.HEADER_ICON_SIZE))
        button.setFixedSize(29, 28)
        self._row.addWidget(button)
        self.buttons[name] = button

    def _window_controls(self, window):
        self._controls = {}
        for name, slot in (("minimize", window.showMinimized),
                           ("maximize", self._toggle_maximized), ("close", window.close)):
            button = QtWidgets.QToolButton(self)
            button.setObjectName("caption_" + name)
            button.setFixedSize(34, 28)
            button.clicked.connect(slot)
            self._row.addWidget(button)
            self._controls[name] = button

    def set_project(self, text):
        self.project.setText(text)
        self.project.setToolTip(text)

    def restyle(self):
        c = theme.C
        self.setStyleSheet(
            "#title_bar { background: %(window)s; border-bottom: 1px solid %(line)s; }"
            "#title_separator { background: %(line)s; }"
            "QToolButton { border: none; border-radius: 4px; background: transparent; }"
            "QToolButton:hover:enabled { background: %(button_hover)s; }"
            "QToolButton:pressed { background: %(select_soft)s; }"
            "QToolButton:focus { border: 1px solid %(accent)s; }"
            "QToolButton#caption_close:hover { background: %(select_soft)s; }" % c)
        for name, button in self.buttons.items():
            button.setIcon(ribbon.header_icon(name, theme.colour("text")))
            if isinstance(button, ribbon.RibbonButton):
                button.keep()
        self.project.update()
        if self._system_caption and self.isVisible():
            # The system caption is a separate layer. WM_PAINT makes Qt refresh its glyph colours.
            from ctypes import windll, wintypes
            windll.user32.InvalidateRect(wintypes.HWND(self.window().winId()), None, False)
        elif not self._system_caption:
            self._window_state()

    def showEvent(self, event):
        super().showEvent(event)
        if self._system_caption:
            # Qt places three caption buttons, each 1.5 times the system caption height, at the right.
            top = self.window().windowHandle().safeAreaMargins().top()
            self._row.setContentsMargins(10, 0, max(136, math.ceil(top * 4.5) + 8), 0)

    def _toggle_maximized(self):
        window = self.window()
        if window.isMaximized():
            window.showNormal()
        else:
            window.showMaximized()

    def _window_state(self):
        window = self.window()
        maximized = window.isMaximized()
        margin = 0 if maximized or window.isFullScreen() else _RESIZE_MARGIN
        window.setContentsMargins(margin, margin, margin, margin)
        window.unsetCursor()
        sp = QtWidgets.QStyle.StandardPixmap
        for button, name, icon in (
                (self._controls["minimize"], "minimize", sp.SP_TitleBarMinButton),
                (self._controls["maximize"], "restore" if maximized else "maximize",
                 sp.SP_TitleBarNormalButton if maximized else sp.SP_TitleBarMaxButton),
                (self._controls["close"], "close", sp.SP_TitleBarCloseButton)):
            button.setToolTip(t("caption." + name))
            button.setAccessibleName(button.toolTip())
            button.setIcon(window.style().standardIcon(icon))

    def mousePressEvent(self, event):
        # On Windows Qt uses the unhandled background as its draggable caption.
        if not self._system_caption and event.button() == Qt.MouseButton.LeftButton:
            if self.window().windowHandle().startSystemMove():
                return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._toggle_maximized()
        else:
            super().mouseDoubleClickEvent(event)

    def eventFilter(self, window, event):
        kind = event.type()
        if kind == QtCore.QEvent.Type.WindowStateChange:
            self._window_state()
        if kind == QtCore.QEvent.Type.HoverLeave:
            window.unsetCursor()
        if kind not in (QtCore.QEvent.Type.HoverMove, QtCore.QEvent.Type.MouseButtonPress):
            return False
        if window.isMaximized() or window.isFullScreen():
            return False
        pos = event.position()
        edges = Qt.Edge(0)
        if pos.x() < _RESIZE_MARGIN:
            edges |= Qt.Edge.LeftEdge
        elif pos.x() >= window.width() - _RESIZE_MARGIN:
            edges |= Qt.Edge.RightEdge
        if pos.y() < _RESIZE_MARGIN:
            edges |= Qt.Edge.TopEdge
        elif pos.y() >= window.height() - _RESIZE_MARGIN:
            edges |= Qt.Edge.BottomEdge
        if kind == QtCore.QEvent.Type.MouseButtonPress:
            return bool(edges and event.button() == Qt.MouseButton.LeftButton
                        and window.windowHandle().startSystemResize(edges))
        shape = Qt.CursorShape
        if edges in (Qt.Edge.LeftEdge, Qt.Edge.RightEdge):
            window.setCursor(shape.SizeHorCursor)
        elif edges in (Qt.Edge.TopEdge, Qt.Edge.BottomEdge):
            window.setCursor(shape.SizeVerCursor)
        elif edges:
            forward = edges in (Qt.Edge.TopEdge | Qt.Edge.RightEdge, Qt.Edge.BottomEdge | Qt.Edge.LeftEdge)
            window.setCursor(shape.SizeBDiagCursor if forward else shape.SizeFDiagCursor)
        else:
            window.unsetCursor()
        return False
