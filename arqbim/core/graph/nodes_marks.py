"""(0.576, PLANO.md «Aprimorar o Gráfico Visual», step 7) A name, a logo or a picture in the holes: «Texto» (letters
as a modulator: 1 inside them), «Forma de ficheiro» (the closed shapes of a DXF / DWG / SVG — a logo — as a
modulator), «Meio-tom» (the points kept or dropped one by one so that, seen from afar, a modulator's greys appear —
error diffusion, as a newspaper's photograph)."""

import numpy as np

from .nodes_panels import Field, _num, r
from .registry import Port


def _app():
    from PySide6 import QtGui
    if QtGui.QGuiApplication.instance() is None:          # (fonts need one; a window has one already)
        _app.keep = QtGui.QGuiApplication([])
    return True


def text_shape(text, height, bold=True, family="Sans Serif"):
    """The letters of `text` as shapely polygons, their capital height `height` (m), from (0, 0) at the baseline's
    start, y up."""
    from PySide6 import QtGui
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    _app()
    font = QtGui.QFont(family)
    font.setPixelSize(100)
    font.setBold(bool(bold))
    path = QtGui.QPainterPath()
    path.addText(0.0, 0.0, font, str(text))
    cap = QtGui.QFontMetricsF(font).capHeight() or 70.0
    s = float(height) / cap
    shape = None
    for poly in path.toSubpathPolygons():
        pts = [(p.x() * s, -p.y() * s) for p in poly]
        if len(pts) < 3:
            continue
        g = Polygon(pts).buffer(0)
        if g.is_empty:
            continue
        shape = g if shape is None else shape.symmetric_difference(g)   # (even-odd: an «o»'s hole)
    if shape is None:
        raise ValueError("o texto não tem letras")
    return unary_union([shape])


def _shape_field(shape, soft, invert):
    import shapely
    shapely.prepare(shape)

    def fn(xy):
        inside = shapely.contains_xy(shape, xy[:, 0], xy[:, 1]).astype(float)
        if soft > 0:
            d = shapely.distance(shape.boundary, shapely.points(xy))
            edge = np.clip(d / soft, 0.0, 1.0)
            inside = np.where(inside > 0, 0.5 + 0.5 * edge, 0.5 - 0.5 * edge)
        return 1.0 - inside if invert else inside

    return fn


@r.node("texto", "Moduladores", "Texto",
        "Letras sobre a superfície: 1 dentro delas, 0 fora (invertido: ao contrário). Com «Escolher pontos» "
        "ficam furos só nas letras (ou só fora delas); com «Perfurar», as letras em furos grandes.",
        outputs=[Port("campo", "field", "Campo")],
        params=[Port("texto", "text", "Texto", default="ARQ"),
                _num("x", "Início X", 0.3, -50.0, 50.0, 0.01), _num("y", "Linha de base Y", 0.3, -50.0, 50.0, 0.01),
                _num("altura", "Altura das maiúsculas", 0.6, 0.02, 20.0, 0.01),
                Port("negrito", "bool", "Negrito", default=True),
                _num("suavizar", "Orla suave", 0.0, 0.0, 2.0, 0.005), Port("inverter", "bool", "Inverter", default=False)],
        example="O nome do edifício em furos grandes, a 3 m de altura, na fachada da rua.")
def texto(texto, x, y, altura, negrito, suavizar, inverter):
    from shapely import affinity
    shape = affinity.translate(text_shape(texto, altura, negrito), x, y)
    return {"campo": Field(_shape_field(shape, float(suavizar), bool(inverter)), "texto")}


def file_shape(path):
    """The closed shapes of a drawing — a DXF / DWG (its closed polylines and circles) or an SVG (its paths) — as
    one shapely shape, in metres (a DXF's units; an SVG's px at 1 mm), its lower left corner at (0, 0)."""
    from shapely import affinity
    from shapely.geometry import Point, Polygon
    from shapely.ops import unary_union
    if not path:                                          # (none chosen yet: a star, to see what it does)
        ang = np.radians(np.arange(10) * 36.0 + 90.0)
        rad = np.where(np.arange(10) % 2 == 0, 1.0, 0.45)
        return Polygon(np.column_stack((rad * np.cos(ang) + 1.0, rad * np.sin(ang) + 1.0)))
    parts = []
    if path.lower().endswith(".svg"):
        _app()
        from PySide6 import QtGui, QtSvg
        r_ = QtSvg.QSvgRenderer(path)
        if not r_.isValid():
            raise ValueError("SVG ilegível: {}".format(path))
        size = r_.defaultSize()
        img = QtGui.QImage(max(size.width(), 1) * 2, max(size.height(), 1) * 2, QtGui.QImage.Format.Format_Grayscale8)
        img.fill(255)
        p = QtGui.QPainter(img)
        r_.render(p)
        p.end()
        a = np.frombuffer(img.constBits(), np.uint8).reshape(img.height(), img.bytesPerLine())[:, :img.width()]
        dark = a < 128                                       # (the drawing's filled parts, 0,5 mm a pixel)
        ys, xs = np.nonzero(dark)
        if not len(xs):
            raise ValueError("o SVG não tem nada desenhado")
        cells = [Polygon([(x, y), (x + 1, y), (x + 1, y + 1), (x, y + 1)]) for x, y in zip(xs, ys)]
        shape = unary_union(cells).simplify(0.6)
        shape = affinity.scale(shape, 0.0005, -0.0005, origin=(0, 0))
    else:
        from ..cad import closed_shapes, read_file
        found = closed_shapes(read_file(path))
        for polygons, circles in found.values():
            parts += [Polygon(p).buffer(0) for p in polygons if len(p) >= 3]
            parts += [Point(c).buffer(rad, 32) for c, rad in circles]
        shape = None
        for g in parts:
            if not g.is_empty:
                shape = g if shape is None else shape.symmetric_difference(g)
        if shape is None:
            raise ValueError("o desenho não tem formas fechadas")
    x0, y0, _x1, _y1 = shape.bounds
    return affinity.translate(shape, -x0, -y0)


@r.node("forma_ficheiro", "Moduladores", "Logótipo (DXF/SVG)",
        "As formas fechadas de um desenho — um logótipo em DXF, DWG ou SVG — sobre a superfície, à largura "
        "escolhida: 1 dentro delas, 0 fora.",
        outputs=[Port("campo", "field", "Campo")],
        params=[Port("ficheiro", "text", "Ficheiro", default=""),
                _num("x", "Canto X", 0.3, -50.0, 50.0, 0.01), _num("y", "Canto Y", 0.3, -50.0, 50.0, 0.01),
                _num("largura", "Largura", 1.5, 0.05, 50.0, 0.01),
                _num("suavizar", "Orla suave", 0.0, 0.0, 2.0, 0.005), Port("inverter", "bool", "Inverter", default=False)],
        example="O logótipo da empresa, com 2 m de largura, recortado nos furos da entrada.")
def forma_ficheiro(ficheiro, x, y, largura, suavizar, inverter):
    from shapely import affinity
    shape = file_shape(ficheiro)
    x0, y0, x1, _y1 = shape.bounds
    k = float(largura) / max(x1 - x0, 1e-9)
    shape = affinity.translate(affinity.scale(shape, k, k, origin=(0, 0)), x, y)
    return {"campo": Field(_shape_field(shape, float(suavizar), bool(inverter)), "logótipo")}


@r.node("meio_tom", "Operações", "Meio-tom",
        "Fica com cada ponto ou tira-o, um a um, de modo que de longe apareçam os cinzentos do modulador — como a "
        "fotografia de um jornal: por difusão do erro (Floyd–Steinberg) ou por uma matriz ordenada. Todos os furos "
        "iguais: só a sua presença faz a imagem.",
        inputs=[Port("pontos", "points", "Pontos"), Port("campo", "field", "Modulador")],
        outputs=[Port("pontos", "points", "Pontos")],
        params=[Port("modo", "choice", "Modo", default="difusão", choices=("difusão", "ordenado")),
                Port("inverter", "bool", "Inverter", default=False)],
        example="Um retrato em furos todos de 12 mm: só se vê de longe.")
def meio_tom(pontos, campo, modo, inverter):
    xy = np.asarray(pontos["xy"], float).reshape(-1, 2)
    if not len(xy):
        return {"pontos": pontos}
    v = np.clip(campo(xy), 0.0, 1.0)
    v = 1.0 - v if inverter else v
    pitch = float(pontos.get("pitch") or 0.05)
    q = pitch / 8.0                                       # (columns and rows counted one by one, as they are —
    i = np.unique(np.round(xy[:, 0] / q), return_inverse=True)[1].reshape(-1)     # a square grid's or a
    j = np.unique(np.round(xy[:, 1] / q), return_inverse=True)[1].reshape(-1)     # quincunx's)
    keep = np.zeros(len(xy), bool)
    if modo == "ordenado":
        bayer = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16.0 + 1 / 32.0
        keep = v > bayer[j % 4, i % 4]
    else:
        grid = {}
        for k, (a, b) in enumerate(zip(i, j)):
            grid[(a, b)] = k
        err = np.zeros(len(xy))
        for k in np.lexsort((i, -j)):                      # (top row first, left to right)
            value = v[k] + err[k]
            on = value >= 0.5
            keep[k] = on
            e = value - (1.0 if on else 0.0)
            a, b = i[k], j[k]
            n = grid.get((a + 1, b))
            if n is not None:
                err[n] += e * 7 / 16
            below = 1 if any((a + da, b - 1) in grid for da in (-1, 0, 1)) else 2   # (the next row down)
            for da, w in ((-1, 3 / 16), (0, 5 / 16), (1, 1 / 16)):
                n = grid.get((a + da, b - below))
                if n is not None:
                    err[n] += e * w
    out = dict(pontos, xy=xy[keep])
    if pontos.get("w") is not None and len(pontos["w"]) == len(xy):
        out["w"] = np.asarray(pontos["w"])[keep]
    return {"pontos": out}


MOTIFS = {"traço": (0.0,), "cruz": (0.0, 90.0), "estrela": (0.0, 60.0, 120.0), "estrela de 8": (0.0, 45.0, 90.0, 135.0)}


@r.node("motivo_linhas", "Operações", "Motivo em linhas",
        "Em cada ponto, um motivo de traços cortados — um traço, uma cruz, uma estrela de 3 ou 4 traços, ou o «Y» "
        "de um cubo (três traços a 120° a partir do centro) —: ranhuras finas, que juntas desenham uma retícula de "
        "linhas. O modulador muda o comprimento de cada motivo.",
        inputs=[Port("pontos", "points", "Pontos"), Port("campo", "field", "Modulador", optional=True)],
        outputs=[Port("furos", "holes", "Furos")],
        params=[Port("motivo", "choice", "Motivo", default="estrela", choices=tuple(MOTIFS) + ("cubo",)),
                _num("comprimento", "Comprimento (máximo)", 0.06, 0.005, 1.0, 0.005),
                _num("largura", "Largura do corte", 0.004, 0.001, 0.05, 0.0005),
                _num("rodar", "Rodar", 0.0, -180.0, 180.0, 1.0, "°")],
        example="Uma retícula de estrelas cortadas a laser, mais compridas no meio do painel.")
def motivo_linhas(pontos, campo, motivo, comprimento, largura, rodar):
    xy = np.asarray(pontos["xy"], float).reshape(-1, 2)
    f = np.clip(campo(xy), 0.0, 1.0) if campo is not None and len(xy) else np.ones(len(xy))
    length = np.maximum(f * float(comprimento), float(largura) * 1.2)
    w = float(largura)
    centres, angles, ratios = [], [], []
    if motivo == "cubo":                                  # (three strokes from the middle, 120° apart)
        for k in range(3):
            a = np.radians(90.0 + 120.0 * k + float(rodar))
            centres.append(xy + np.column_stack((np.cos(a), np.sin(a))) * (length / 2.0)[:, None])
            angles.append(np.full(len(xy), 90.0 + 120.0 * k + float(rodar)))
            ratios.append(length / w)
    else:
        for a in MOTIFS.get(motivo, (0.0,)):
            centres.append(xy)
            angles.append(np.full(len(xy), a + float(rodar)))
            ratios.append(length / w)
    c = np.vstack(centres) if centres else np.zeros((0, 2))
    n = len(c)
    return {"furos": {"panel": pontos["panel"], "xy": c, "d": np.full(n, w), "shape": "ranhura",
                      "pitch": pontos.get("pitch", comprimento), "bad": np.zeros(n, bool),
                      "angle": np.concatenate(angles) if angles else np.zeros(0),
                      "ratio": np.concatenate(ratios) if ratios else np.ones(0)}}
