"""The brand (0.82; 0.600: the ArqSynth BIM logo, coral): the ArqSynth symbol, in assets/, as the window's icon,
and the starting screen shown while the program loads (the 3D engine and IFC take some seconds).

The program's name is not in the picture: it is written here, from APP_NAME, so a new name is one line."""

import os

from PySide6 import QtCore, QtGui, QtWidgets

from . import theme

ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")
# (0.600, the owner's new logo — ArqSynth_BIM_*.svg, coral on navy) the symbol alone, on nothing, and the icon: the
# symbol on its navy tile; drawn from the vectors at each size. The blue picture of 0.82 stays as the fallback.
SYMBOL = os.path.join(ASSETS, "arqsynth-bim-simbolo.svg")
TILE = os.path.join(ASSETS, "arqsynth-bim-icone.svg")
SYMBOL_BEFORE = os.path.join(ASSETS, "arqsynth-simbolo.png")
ACCENT = QtGui.QColor(theme.BRAND)        # the symbol's coral — the program's accent (ui/theme)
INK = QtGui.QColor("#1b2430")
ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
SPLASH_W, SPLASH_H = 560, 300


def _picture(path):
    """A picture of the brand's as a QImage of its own size (None if it cannot be read)."""
    if path.endswith(".svg"):
        try:
            from PySide6 import QtSvg
        except ImportError:
            return None
        renderer = QtSvg.QSvgRenderer(path)
        if not renderer.isValid():
            return None
        return renderer
    image = QtGui.QImage(path)
    return None if image.isNull() else image


def _fitted(path, size):
    """This picture in a square of `size` pixels, whole and centred (transparent round it), or None."""
    source = _picture(path)
    if source is None:
        return None
    pm = QtGui.QPixmap(size, size)
    pm.fill(QtCore.Qt.GlobalColor.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
    if isinstance(source, QtGui.QImage):
        scaled = source.scaled(size, size, QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                               QtCore.Qt.TransformationMode.SmoothTransformation)
        p.drawImage(QtCore.QPointF((size - scaled.width()) / 2, (size - scaled.height()) / 2), scaled)
    else:
        own = source.defaultSize()
        f = size / max(own.width(), own.height(), 1)
        w, h = own.width() * f, own.height() * f
        source.render(p, QtCore.QRectF((size - w) / 2, (size - h) / 2, w, h))
    p.end()
    return pm


def symbol(size):
    """The symbol in a square of `size` pixels (transparent round it), or None if its file is missing."""
    pm = _fitted(SYMBOL, size)
    return pm if pm is not None else _fitted(SYMBOL_BEFORE, size)


def app_icon():
    """The window's icon — the symbol on its navy tile (every size drawn from the vectors: sharp in the title bar
    and the taskbar) —, or None without the brand's files."""
    icon = QtGui.QIcon()
    for size in ICON_SIZES:
        pm = _fitted(TILE, size)
        if pm is None:
            pm = symbol(size)
        if pm is None:
            return None
        icon.addPixmap(pm)
    return icon


def _name_parts(name):
    """The name with "Synth" in the brand's colour, as in the logo: [(text, colour)]."""
    at = name.find("Synth")
    if at < 0:
        return [(name, INK)]
    return [(name[:at], INK), ("Synth", ACCENT), (name[at + 5:], INK)]


def splash_pixmap(name, version):
    """The starting screen: the symbol, the name, the version; the message at the bottom is the splash's."""
    ratio = 2.0                                     # (drawn at twice the size: sharp on high-density screens)
    pm = QtGui.QPixmap(int(SPLASH_W * ratio), int(SPLASH_H * ratio))
    pm.setDevicePixelRatio(ratio)
    pm.fill(QtGui.QColor("#ffffff"))
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
    p.fillRect(QtCore.QRectF(0, SPLASH_H - 6, SPLASH_W, 6), ACCENT)
    mark = symbol(int(150 * ratio))
    if mark is not None:
        mark.setDevicePixelRatio(ratio)
        p.drawPixmap(QtCore.QPointF(40, 60), mark)
    font = QtGui.QFont(p.font())
    font.setBold(True)
    room = SPLASH_W - 215 - 30
    for px in range(46, 17, -2):                   # (as big as fits: any name)
        font.setPixelSize(px)
        metrics = QtGui.QFontMetricsF(font)
        if metrics.horizontalAdvance(name) <= room:
            break
    p.setFont(font)
    x, y = 215.0, 145.0
    for text, color in _name_parts(name):
        p.setPen(color)
        p.drawText(QtCore.QPointF(x, y), text)
        x += metrics.horizontalAdvance(text)
    small = QtGui.QFont(font)
    small.setPixelSize(15)
    small.setBold(False)
    p.setFont(small)
    p.setPen(QtGui.QColor("#5b6675"))
    p.drawText(QtCore.QPointF(217, 178), version)
    p.end()
    return pm


class Splash(QtWidgets.QSplashScreen):
    """The starting screen, with a line saying what is being loaded."""

    def __init__(self, name, version):
        super().__init__(splash_pixmap(name, version))

    def say(self, text):
        self.showMessage(text)
        QtWidgets.QApplication.processEvents()

    def drawContents(self, painter):
        """The message under the version, lined up with the name (Qt's own is in the very corner)."""
        painter.setPen(QtGui.QColor("#5b6675"))
        painter.drawText(QtCore.QRectF(217, SPLASH_H - 70, SPLASH_W - 240, 30),
                         QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter, self.message())
