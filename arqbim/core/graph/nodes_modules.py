"""(0.573, PLANO.md «Aprimorar o Gráfico Visual», step 1) Módulos 3D: a solid in each point of a pattern — a
pyramid, a funnel, a coffer, a scoop, a folded diamond, a hexagonal prism, a block, a «Y» (core/modules) —, its depth,
opening, turn, size or apex following a modulator: the breeze-block screens, coffered walls and pyramid façades of
the references (C:\\BIM\\VISUAL GRAFIC)."""

import numpy as np

from .. import modules as mods
from .nodes_panels import _num, r
from .registry import Port

DRIVES = ("profundidade", "abertura", "rotação", "tamanho", "ápice")


@r.node("colocar_modulo", "Módulos 3D", "Colocar módulo",
        "Um módulo 3D em cada ponto do padrão — pirâmide, funil com abertura, caixotão, concha, losango dobrado, "
        "prisma hexagonal, bloco ou peça em Y —, do tamanho da célula. O modulador muda, de célula para célula, o "
        "que se escolher: a profundidade, a abertura, a rotação, o tamanho ou o ápice (para onde aponta).",
        inputs=[Port("pontos", "points", "Pontos"), Port("campo", "field", "Modulador", optional=True)],
        outputs=[Port("malha", "mesh", "Módulos")],
        params=[Port("forma", "choice", "Módulo", default="piramide", choices=tuple(mods.KINDS)),
                _num("largura", "Largura da célula (0 = o passo)", 0.0, 0.0, 3.0, 0.01),
                _num("altura", "Altura da célula (0 = a largura)", 0.0, 0.0, 3.0, 0.01),
                _num("prof_min", "Profundidade mínima", 0.03, 0.0, 1.0, 0.005),
                _num("prof_max", "Profundidade máxima", 0.12, 0.001, 1.0, 0.005),
                _num("abertura", "Abertura", 0.45, 0.02, 0.98, 0.01),
                _num("rodar", "Rodar", 0.0, -180.0, 180.0, 1.0, "°"),
                _num("apice_x", "Ápice ao lado", 0.0, -1.0, 1.0, 0.05),
                _num("apice_y", "Ápice acima", 0.0, -1.0, 1.0, 0.05),
                Port("modula", "choice", "O modulador muda", default="profundidade", choices=DRIVES)],
        example="Uma parede de funis de 30 × 30 cm cuja abertura cresce para cima (gradiente vertical).")
def colocar_modulo(pontos, campo, forma, largura, altura, prof_min, prof_max, abertura, rodar, apice_x, apice_y,
                   modula="profundidade"):
    xy = np.asarray(pontos["xy"], float).reshape(-1, 2)
    if not len(xy):
        raise ValueError("o padrão não deu pontos")
    w = float(largura) or float(pontos.get("pitch") or 0.2)
    h = float(altura) or w
    f = np.clip(np.asarray(campo(xy), float), 0.0, 1.0) if campo is not None else np.ones(len(xy))
    depth = np.full(len(xy), float(prof_max))
    opening = np.full(len(xy), float(abertura))
    turn = np.full(len(xy), float(rodar))
    scale = np.ones(len(xy))
    apex = np.tile((float(apice_x), float(apice_y)), (len(xy), 1))
    if modula == "profundidade":
        depth = prof_min + f * (prof_max - prof_min)
    elif modula == "abertura":
        opening = 0.05 + f * (float(abertura) - 0.05) * 2.0
    elif modula in ("rotação", "rotacao"):
        turn = f * float(rodar or 90.0)
    elif modula == "tamanho":
        scale = 0.2 + 0.8 * f
    elif modula in ("ápice", "apice"):                  # (the tip leans from one side to the other)
        apex = np.column_stack(((2 * f - 1) * (float(apice_x) or 1.0), (2 * f - 1) * float(apice_y)))
    instances = []
    verts, tris = mods.place(xy, forma, w, h, depth, opening, apex, turn, scale, instances=instances)
    panel = pontos["panel"]
    verts[:, 2] += float(panel.get("thickness") or 0.0)   # (standing on the sheet)
    return {"malha": {"verts": verts, "tris": tris, "panel": panel, "modules": len(xy), "instances": instances,
                      "lift": float(panel.get("thickness") or 0.0)}}


RULES = ("aleatório", "xadrez", "limiar", "faixas")
TURNS = {"0": (0,), "0/180": (0, 180), "0/90": (0, 90), "0/90/180/270": (0, 90, 180, 270)}


def choose(xy, rule, seed, field=None, threshold=0.5, pitch=0.2):
    """(0.573) Which of two variants each cell takes (bool (n,): True the second), by a rule: at random, in a
    checkerboard, where the modulator is over the threshold, or in bands (rows two by two)."""
    xy = np.asarray(xy, float).reshape(-1, 2)
    i = np.round((xy[:, 0] - xy[:, 0].min()) / pitch).astype(int)
    j = np.round((xy[:, 1] - xy[:, 1].min()) / pitch).astype(int)
    if rule == "xadrez":
        return (i + j) % 2 == 1
    if rule == "faixas":
        return (j // 2) % 2 == 1
    if rule == "limiar" and field is not None:
        return np.asarray(field(xy), float) > float(threshold)
    rng = np.random.default_rng(int(seed))
    p = np.asarray(field(xy), float) if field is not None else np.full(len(xy), float(threshold))
    return rng.random(len(xy)) < p


@r.node("modulos_variados", "Módulos 3D", "Módulos variados",
        "Dois módulos (ou um e nenhum: célula vazia) e as suas rotações, escolhidos célula a célula — ao acaso (com "
        "o modulador: mais provável onde ele é alto), em xadrez, onde o modulador passa um limiar, ou em faixas. "
        "Como os cobogós de duas peças, os funis rodados a 0/90/180/270, as paredes de blocos com falhas.",
        inputs=[Port("pontos", "points", "Pontos"), Port("campo", "field", "Modulador", optional=True)],
        outputs=[Port("malha", "mesh", "Módulos")],
        params=[Port("forma_a", "choice", "Módulo A", default="funil", choices=tuple(mods.KINDS)),
                Port("forma_b", "choice", "Módulo B", default="nenhum", choices=tuple(mods.KINDS) + ("nenhum",)),
                Port("regra", "choice", "Escolha", default="aleatório", choices=RULES),
                _num("limiar", "Limiar / probabilidade de B", 0.5, 0.0, 1.0, 0.05, ""),
                Port("rotacoes", "choice", "Rotações", default="0/90/180/270", choices=tuple(TURNS)),
                Port("semente", "int", "Semente", default=1, min=0, max=9999, step=1, unit=""),
                _num("largura", "Largura da célula (0 = o passo)", 0.0, 0.0, 3.0, 0.01),
                _num("profundidade", "Profundidade", 0.10, 0.005, 1.0, 0.005),
                _num("abertura", "Abertura", 0.40, 0.02, 0.98, 0.01),
                _num("apice_x", "Ápice ao lado", 0.6, -1.0, 1.0, 0.05)],
        example="Funis com a abertura de lado, cada um rodado ao acaso — como os blocos de betão das referências.")
def modulos_variados(pontos, campo, forma_a, forma_b, regra, limiar, rotacoes, semente, largura, profundidade,
                     abertura, apice_x):
    xy = np.asarray(pontos["xy"], float).reshape(-1, 2)
    if not len(xy):
        raise ValueError("o padrão não deu pontos")
    w = float(largura) or float(pontos.get("pitch") or 0.2)
    second = choose(xy, regra, semente, campo, limiar, float(pontos.get("pitch") or w))
    rng = np.random.default_rng(int(semente) + 7)
    turns = np.asarray(TURNS.get(rotacoes, (0,)), float)
    turn = turns[rng.integers(0, len(turns), len(xy))]
    parts, instances = [], []
    for kind, which in ((forma_a, ~second), (forma_b, second)):
        if kind == "nenhum" or not which.any():
            continue
        parts.append(mods.place(xy[which], kind, w, w, float(profundidade), float(abertura),
                                (float(apice_x), 0.0), turn[which], instances=instances))
    if not parts:
        raise ValueError("todas as células ficaram vazias")
    verts = np.vstack([p[0] for p in parts])
    k, tris = 0, []
    for p in parts:
        tris.append(p[1] + k)
        k += len(p[0])
    panel = pontos["panel"]
    verts[:, 2] += float(panel.get("thickness") or 0.0)
    return {"malha": {"verts": verts, "tris": np.vstack(tris), "panel": panel, "modules": int(len(instances)),
                      "variants": {"A": int((~second).sum()), "B": int(second.sum())}, "instances": instances,
                      "lift": float(panel.get("thickness") or 0.0)}}


def _boxes(centres, sizes, turns_y, turns_z, lift):
    """Boxes (w, h, d) at `centres` (n, 2), each turned about its own upright axis (degrees: a brick turned in
    plan) and about z (in the wall's plane), raised `lift` off the wall. One mesh."""
    verts, tris, k = [], [], 0
    base_t = np.array(mods._box(1, 1, 1)[1], np.int64)
    for (cx, cy), (w, h, d), ay, az, z0 in zip(centres, sizes, turns_y, turns_z, lift):
        v = np.array(mods._box(w, h, d)[0], float)
        v[:, 2] -= d / 2.0                                    # (turned about its own middle)
        a = np.radians(ay)
        x, z = v[:, 0] * np.cos(a) + v[:, 2] * np.sin(a), -v[:, 0] * np.sin(a) + v[:, 2] * np.cos(a)
        b = np.radians(az)
        x, y = x * np.cos(b) - v[:, 1] * np.sin(b), x * np.sin(b) + v[:, 1] * np.cos(b)
        verts.append(np.column_stack((x + cx, y + cy, z + d / 2.0 + z0)))
        tris.append(base_t + k)
        k += 8
        if k > 400000:
            raise ValueError("unidades demais: peças maiores ou superfície menor")
    if not verts:
        raise ValueError("nenhuma unidade ficou")
    return np.vstack(verts), np.vstack(tris)


@r.node("tijolos", "Módulos 3D", "Tijolos e blocos",
        "Tijolos ou blocos sólidos num aparelho (a eito, juntas desencontradas, flamengo, inglês, cestaria…) sobre a "
        "superfície, com as juntas abertas — um cobogó, um muro de tijolo vazado. O modulador faz cada unidade "
        "sair da parede, rodar sobre si ou faltar.",
        inputs=[Port("painel", "panel", "Superfície"), Port("campo", "field", "Modulador", optional=True)],
        outputs=[Port("malha", "mesh", "Unidades")],
        params=[Port("aparelho", "choice", "Aparelho", default="desencontrado",
                     choices=("eito", "desencontrado", "flamengo", "ingles", "cestaria", "vertical")),
                _num("comprimento", "Comprimento", 0.24, 0.03, 2.0, 0.01),
                _num("altura", "Altura", 0.07, 0.02, 1.0, 0.005),
                _num("profundidade", "Profundidade (espessura)", 0.11, 0.01, 1.0, 0.005),
                _num("junta", "Junta (aberta)", 0.02, 0.0, 0.5, 0.005),
                Port("modula", "choice", "O modulador faz", default="sair", choices=("sair", "rodar", "faltar")),
                _num("quanto", "Quanto (saída m / rotação °)", 0.06, 0.0, 90.0, 0.005, ""),
                _num("limiar", "Faltar onde o modulador passa", 0.5, 0.0, 1.0, 0.05, "")],
        example="Um muro de tijolo em que os tijolos rodam até 45° perto de um atrator.")
def tijolos(painel, campo, aparelho, comprimento, altura, profundidade, junta, modula, quanto, limiar):
    from shapely.geometry import Polygon
    from shapely.geometry.polygon import orient

    from .. import tiling as tl
    shape = painel["shape"]
    parts = [g for g in getattr(shape, "geoms", [shape]) if g.geom_type == "Polygon"]
    centres, sizes = [], []
    for part in parts:
        q = orient(part, 1.0)
        try:
            res = tl.lay(list(q.exterior.coords)[:-1], {"pattern": aparelho, "w": comprimento, "h": altura,
                                                        "joint": min(junta, min(comprimento, altura) / 2.1),
                                                        "origin": "canto"},
                         [list(h.coords)[:-1] for h in q.interiors])
        except tl.LayoutError as exc:
            raise ValueError("aparelho impossível com essas medidas ({})".format(exc.code)) from None
        for p in res.pieces:
            if not p.whole:
                continue
            g = Polygon(p.points)
            x0, y0, x1, y1 = g.bounds
            centres.append(((x0 + x1) / 2.0, (y0 + y1) / 2.0))
            sizes.append((x1 - x0, y1 - y0, float(profundidade)))
    if not centres:
        raise ValueError("nenhuma unidade inteira cabe na superfície")
    xy = np.asarray(centres, float)
    f = np.clip(np.asarray(campo(xy), float), 0.0, 1.0) if campo is not None else np.zeros(len(xy))
    keep = np.ones(len(xy), bool)
    turn_y = np.zeros(len(xy))
    lift = np.zeros(len(xy))
    if modula == "sair":
        lift = f * float(quanto)
    elif modula == "rodar":
        turn_y = f * float(quanto)
    elif modula == "faltar" and campo is not None:
        keep = f <= float(limiar)
    sizes = np.asarray(sizes)
    verts, tris = _boxes(xy[keep], sizes[keep], turn_y[keep], np.zeros(keep.sum()),
                         lift[keep] + float(painel.get("thickness") or 0.0))
    return {"malha": {"verts": verts, "tris": tris, "panel": painel, "modules": int(keep.sum())}}


@r.node("aletas", "Módulos 3D", "Aletas / brises",
        "Aletas verticais ou horizontais à frente da superfície, a um passo; o modulador muda o ângulo de cada uma "
        "(um brise que roda conforme o sol ou um atrator) ou a profundidade (uma onda).",
        inputs=[Port("painel", "panel", "Superfície"), Port("campo", "field", "Modulador", optional=True)],
        outputs=[Port("malha", "mesh", "Aletas")],
        params=[Port("direcao", "choice", "Direção", default="vertical", choices=("vertical", "horizontal")),
                _num("passo", "Passo", 0.30, 0.03, 3.0, 0.01),
                _num("profundidade", "Profundidade", 0.20, 0.01, 2.0, 0.01),
                _num("espessura", "Espessura", 0.03, 0.002, 0.3, 0.002),
                _num("afastamento", "Afastamento da parede", 0.05, 0.0, 1.0, 0.01),
                Port("modula", "choice", "O modulador muda", default="ângulo", choices=("ângulo", "profundidade")),
                _num("angulo", "Ângulo (máximo)", 45.0, -90.0, 90.0, 1.0, "°"),
                Port("segmentos", "int", "Troços por aleta", default=8, min=1, max=60, step=1, unit="")],
        example="Brises verticais de 20 cm a 30 cm, a rodar até 60° de um lado ao outro da fachada.")
def aletas(painel, campo, direcao, passo, profundidade, espessura, afastamento, modula, angulo, segmentos=8):
    x0, y0, x1, y1 = painel["shape"].bounds
    vertical = direcao == "vertical"
    a0, a1 = (x0, x1) if vertical else (y0, y1)
    b0, b1 = (y0, y1) if vertical else (x0, x1)
    positions = np.arange(a0 + passo / 2.0, a1, passo)
    if not len(positions):
        raise ValueError("passo maior que a superfície")
    n = max(1, int(segmentos))
    edges = np.linspace(b0, b1, n + 1)
    centres, sizes, ang, depth = [], [], [], []
    for p in positions:
        for s0, s1 in zip(edges, edges[1:]):
            m = (s0 + s1) / 2.0
            centres.append((p, m) if vertical else (m, p))
            sizes.append((float(espessura), s1 - s0) if vertical else (s1 - s0, float(espessura)))
    xy = np.asarray(centres, float)
    f = np.clip(np.asarray(campo(xy), float), 0.0, 1.0) if campo is not None else np.ones(len(xy))
    if modula == "profundidade":
        depth = 0.2 * profundidade + f * 0.8 * profundidade
        ang = np.zeros(len(xy))
    else:
        depth = np.full(len(xy), float(profundidade))
        ang = f * float(angulo)
    full = [(w, h, d) for (w, h), d in zip(sizes, depth)]
    lift = np.full(len(xy), float(afastamento) + float(painel.get("thickness") or 0.0))
    if vertical:
        verts, tris = _boxes(xy, full, ang, np.zeros(len(xy)), lift)
    else:                                                  # (a horizontal fin turns about its own long axis: x)
        verts, tris = _boxes(xy[:, ::-1], [(h, w, d) for w, h, d in full], -ang, np.zeros(len(xy)), lift)
        verts = verts[:, [1, 0, 2]]
        tris = tris[:, [0, 2, 1]]
    return {"malha": {"verts": verts, "tris": tris, "panel": painel, "modules": int(len(positions))}}


@r.node("aplicar_modulos", "BIM", "Aplicar módulos à parede",
        "Os módulos 3D (funis, tijolos, aletas…) postos na face da parede escolhida, como um revestimento do modelo "
        "(IfcCovering) que guarda este grafo e acompanha a parede.",
        inputs=[Port("malha", "mesh", "Módulos")], outputs=[Port("bim", "bim", "BIM")],
        params=[Port("parede", "text", "Parede (GlobalId)", default=""),
                Port("lado", "choice", "Face", default="frente", choices=("frente", "trás")),
                Port("material", "text", "Material", default="concreto"),
                Port("elementos", "choice", "No modelo", default="um revestimento",
                     choices=("um revestimento", "um elemento por módulo"))],
        example="Os funis do grafo como um revestimento de betão na fachada.")
def aplicar_modulos(malha, parede, lado, material="concreto", elementos="um revestimento"):
    return {"bim": {"wall": parede, "side": lado, "mesh": malha, "material": material or "concreto",
                    "mirror": bool(malha["panel"].get("mirror")), "each": elementos == "um elemento por módulo"}}


@r.node("furos_fundos", "Módulos 3D", "Furos fundos / favo",
        "A chapa perfurada com espessura de verdade — um painel de betão, de GRC ou de madeira —, cada furo um "
        "túnel através dela: direito, ou afunilado (mais pequeno atrás: a luz entra larga e sai estreita, ou ao "
        "contrário). Com furos hexagonais encostados: um favo de mel fundo.",
        inputs=[Port("furos", "holes", "Furos")], outputs=[Port("malha", "mesh", "Sólido")],
        params=[_num("profundidade", "Profundidade", 0.10, 0.005, 1.0, 0.005),
                _num("afunilar", "Atrás (× o furo da frente)", 0.6, 0.05, 2.0, 0.05, "×")],
        example="Favo hexagonal de 20 cm de fundo, cada célula a fechar para 60 % atrás.")
def furos_fundos(furos, profundidade, afunilar):
    import shapely
    from shapely.geometry import Polygon
    from shapely.geometry.polygon import orient

    from .. import surfaces
    from .nodes_panels import hole_extras
    panel = furos["panel"]
    face = panel["shape"]
    xy, d = np.asarray(furos["xy"], float), np.asarray(furos["d"], float)
    angle, ratio = hole_extras(furos)
    T, k = float(profundidade), float(afunilar)
    if len(xy) > 20000:
        raise ValueError("furos demais para os fazer fundos: menos furos")
    front = surfaces.hole_rings(furos["shape"], xy, d, angle, ratio) if len(xy) else []
    back = surfaces.hole_rings(furos["shape"], xy, d * k, angle, ratio) if len(xy) else []
    verts, tris, count = [], [], 0

    def cap(sheet, z, up):
        nonlocal count
        for part in getattr(sheet, "geoms", [sheet]):
            if part.geom_type != "Polygon" or part.area < 1e-9:
                continue
            tri = shapely.constrained_delaunay_triangles(orient(part, 1.0))
            c = np.array([np.asarray(g.exterior.coords)[:3] for g in tri.geoms]).reshape(-1, 3, 2)
            if not len(c):
                continue
            a, b, cc = c[:, 0], c[:, 1], c[:, 2]
            cw = (b[:, 0] - a[:, 0]) * (cc[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (cc[:, 0] - a[:, 0]) < 0
            c[cw] = c[cw][:, ::-1]
            flat = c.reshape(-1, 2)
            idx = np.arange(len(flat)).reshape(-1, 3)
            verts.append(np.column_stack((flat, np.full(len(flat), z))))
            tris.append((idx if up else idx[:, ::-1]) + count)
            count += len(flat)

    holes_f = shapely.union_all([Polygon(r) for r in front]) if front else None
    holes_b = shapely.union_all([Polygon(r) for r in back]) if back else None
    cap(face.difference(holes_f) if holes_f is not None else face, T, True)
    cap(face.difference(holes_b) if holes_b is not None else face, 0.0, False)
    for part in getattr(face, "geoms", [face]):          # (the panel's own edges, and its openings')
        part = orient(part, 1.0)
        for ring in [np.asarray(part.exterior.coords)] + [np.asarray(h.coords) for h in part.interiors]:
            a, b = ring[:-1], ring[1:]
            n = len(a)
            q = np.zeros((n * 4, 3))
            q[0::4, :2], q[1::4, :2], q[2::4, :2], q[3::4, :2] = a, b, b, a
            q[2::4, 2], q[3::4, 2] = T, T
            verts.append(q)
            base = count + np.arange(n)[:, None] * 4
            tris += [np.hstack((base, base + 1, base + 2)), np.hstack((base, base + 2, base + 3))]
            count += 4 * n
    for rf, rb in zip(front, back):                      # (each hole's tunnel, front ring to back ring)
        rf, rb = np.asarray(rf, float), np.asarray(rb, float)
        n = len(rf)
        v = np.vstack((np.column_stack((rf, np.full(n, T))), np.column_stack((rb, np.zeros(n)))))
        i = np.arange(n)
        j = (i + 1) % n
        t = np.vstack((np.column_stack((i, j, n + j)), np.column_stack((i, n + j, n + i))))
        verts.append(v)
        tris.append(t + count)
        count += 2 * n
    if not verts:
        raise ValueError("nada para fazer fundo")
    v, t = surfaces.weld(np.concatenate(verts), np.concatenate(tris).astype(np.int64))
    if len(t) > 600000:
        raise ValueError("sólido pesado demais: menos furos")
    return {"malha": {"verts": v, "tris": t, "panel": panel, "modules": int(len(xy))}}


@r.node("costelas", "Módulos 3D", "Costelas / waffle",
        "Uma forma (orgânica, um relevo, módulos) cortada em tábuas paralelas — costelas verticais, horizontais, ou "
        "as duas (waffle, como os tetos e as árvores de madeira das referências) —, cada uma da espessura escolhida, "
        "da base até à forma.",
        inputs=[Port("malha", "mesh", "Forma")], outputs=[Port("malha", "mesh", "Costelas")],
        params=[Port("direcao", "choice", "Direção", default="vertical", choices=("vertical", "horizontal", "waffle")),
                _num("passo", "Passo", 0.25, 0.02, 3.0, 0.01), _num("espessura", "Espessura", 0.03, 0.004, 0.3, 0.002),
                _num("resolucao", "Resolução do contorno", 0.03, 0.005, 0.3, 0.005)],
        example="Uma superfície orgânica feita em costelas de contraplacado de 3 cm a cada 25 cm.")
def costelas(malha, direcao, passo, espessura, resolucao):
    from .. import tiling as tl
    from .nodes_organic import _heights
    v = np.asarray(malha["verts"], float)
    x0, y0 = v[:, 0].min(), v[:, 1].min()
    x1, y1 = v[:, 0].max(), v[:, 1].max()
    parts = []

    def ribs(along_x):
        a0, a1, b0, b1 = (x0, x1, y0, y1) if along_x else (y0, y1, x0, x1)
        for c in np.arange(a0 + passo / 2.0, a1, passo):
            bs = np.arange(b0, b1 + resolucao * 0.5, resolucao)
            xy = np.column_stack((np.full(len(bs), c), bs)) if along_x else np.column_stack((bs, np.full(len(bs), c)))
            z = _heights(malha, xy)
            on = z > 1e-4
            if on.sum() < 2:
                continue
            # (each run of the section where the form is: a board from z = 0 up to it)
            runs, start = [], None
            for k, flag in enumerate(on):
                if flag and start is None:
                    start = k
                if (not flag or k == len(on) - 1) and start is not None:
                    end = k if flag else k - 1
                    if end > start:
                        runs.append((start, end))
                    start = None
            for s, e in runs:
                prof = [(bs[k], z[k]) for k in range(s, e + 1)]
                poly = [(prof[0][0], 0.0)] + prof + [(prof[-1][0], 0.0)]
                pv, pt = tl.prisms([(poly, [])], -espessura / 2.0, espessura / 2.0)
                if along_x:     # (the board's plane: y across, z up; its thickness along x)
                    w = np.column_stack((pv[:, 2] + c, pv[:, 0], pv[:, 1]))
                    pt = pt[:, [0, 2, 1]]
                else:
                    w = np.column_stack((pv[:, 0], pv[:, 2] + c, pv[:, 1]))
                parts.append((w, pt))

    if direcao in ("vertical", "waffle"):
        ribs(True)
    if direcao in ("horizontal", "waffle"):
        ribs(False)
    if not parts:
        raise ValueError("a forma não dá costelas: passo maior que ela, ou forma sem altura")
    verts, tris, k = [], [], 0
    for w, pt in parts:
        verts.append(w)
        tris.append(pt + k)
        k += len(w)
    if k > 600000:
        raise ValueError("costelas demais: passo maior ou resolução mais grossa")
    return {"malha": {"verts": np.vstack(verts), "tris": np.vstack(tris), "panel": malha["panel"],
                      "modules": len(parts)}}
