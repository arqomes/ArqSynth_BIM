"""(0.541) Ready graphs — something to start from (PLANO.md, «Gráfico Visual», step 4: picture → perforated panel).
The window's «Modelos» menu and the AI (MCP) both take them from here."""

from .graph import Graph


def _chain(g, *pairs):
    for a, out, b, inp in pairs:
        g.connect(a, out, b, inp)


def atrator_hexagono():
    g = Graph()
    p = g.add_node("painel_plano", pos=(0, 0))
    h = g.add_node("hexagono", pos=(260, -40))
    a = g.add_node("atrator", {"x": 1.0, "y": 0.6, "raio": 1.4}, pos=(260, 260))
    f = g.add_node("perfurar", {"d_min": 0.004, "d_max": 0.05}, pos=(520, 60))
    c = g.add_node("verificar_fabrico", pos=(780, 0))
    b = g.add_node("aplicar_parede", pos=(1040, 60))
    _chain(g, (p, "painel", h, "painel"), (h, "pontos", f, "pontos"), (a, "campo", f, "campo"),
           (f, "furos", c, "furos"), (c, "furos", b, "furos"))
    return g


def imagem_painel(ficheiro=""):
    """The strong case: a photograph's dark parts as big holes, on a fine square grid, checked hole by hole, ready
    for the CNC (DXF) and for a wall."""
    g = Graph()
    p = g.add_node("painel_plano", {"largura": 2.4, "altura": 1.2}, pos=(0, 0))
    q = g.add_node("grelha", {"passo": 0.03}, pos=(260, -60))
    i = g.add_node("imagem", {"ficheiro": ficheiro, "contraste": 1.4}, pos=(260, 260))
    f = g.add_node("perfurar", {"d_min": 0.0, "d_max": 0.026, "sem_furo": 0.004}, pos=(520, 60))
    c = g.add_node("verificar_fabrico", {"furo_min": 0.004, "ponte_min": 0.003}, pos=(780, 0))
    x = g.add_node("exportar_dxf", pos=(1040, -80))
    b = g.add_node("aplicar_parede", pos=(1040, 200))
    _chain(g, (p, "painel", q, "painel"), (p, "painel", i, "painel"), (q, "pontos", f, "pontos"),
           (i, "campo", f, "campo"), (f, "furos", c, "furos"), (c, "furos", x, "furos"), (c, "furos", b, "furos"))
    return g


def voronoi_centro():
    g = Graph()
    p = g.add_node("painel_plano", {"largura": 3.0, "altura": 1.2}, pos=(0, 0))
    a = g.add_node("atrator", {"x": 1.5, "y": 0.6, "raio": 1.5}, pos=(0, 260))
    v = g.add_node("voronoi", {"quantidade": 900, "relaxar": 3}, pos=(260, 60))
    f = g.add_node("perfurar", {"d_min": 0.008, "d_max": 0.03}, pos=(520, 60))
    c = g.add_node("verificar_fabrico", pos=(780, 60))
    _chain(g, (p, "painel", v, "painel"), (a, "campo", v, "densidade"), (v, "pontos", f, "pontos"),
           (f, "furos", c, "furos"))
    return g


def gradiente_grelha():
    g = Graph()
    p = g.add_node("painel_plano", pos=(0, 0))
    q = g.add_node("grelha", {"passo": 0.05, "disposicao": "diagonal"}, pos=(260, -40))
    d = g.add_node("gradiente", {"angulo": 90.0}, pos=(260, 260))
    f = g.add_node("perfurar", {"d_min": 0.005, "d_max": 0.04, "forma": "quadrado"}, pos=(520, 60))
    c = g.add_node("verificar_fabrico", pos=(780, 60))
    _chain(g, (p, "painel", q, "painel"), (p, "painel", d, "painel"), (q, "pontos", f, "pontos"),
           (d, "campo", f, "campo"), (f, "furos", c, "furos"))
    return g


def ruido_folhagem():
    g = Graph()
    p = g.add_node("painel_plano", pos=(0, 0))
    h = g.add_node("hexagono", {"passo": 0.04}, pos=(260, -40))
    n = g.add_node("ruido", {"escala": 0.6, "camadas": 3}, pos=(260, 260))
    f = g.add_node("perfurar", {"d_min": 0.0, "d_max": 0.034, "forma": "hexagonal"}, pos=(520, 60))
    c = g.add_node("verificar_fabrico", pos=(780, 60))
    _chain(g, (p, "painel", h, "painel"), (h, "pontos", f, "pontos"), (n, "campo", f, "campo"),
           (f, "furos", c, "furos"))
    return g


def _on_surface(g, holes):
    """…holes → corrected for fabrication → checked → on the wall (the surface whole)."""
    fix = g.add_node("corrigir_fabrico", pos=(1040, 60))
    c = g.add_node("verificar_fabrico", pos=(1300, 60))
    b = g.add_node("aplicar_parede", {"repetir": False}, pos=(1560, 60))
    _chain(g, (holes, "furos", fix, "furos"), (fix, "furos", c, "furos"), (c, "furos", b, "furos"))


def vaos_emoldurados():
    """(0.542) The wall's own windows drive it: holes big round them, fading away."""
    g = Graph()
    s = g.add_node("fachada_bim", pos=(0, 0))
    h = g.add_node("hexagono", {"passo": 0.07}, pos=(260, -60))
    v = g.add_node("distancia_vaos", {"alcance": 1.2}, pos=(260, 240))
    m = g.add_node("remapear", {"curva": 1.6}, pos=(520, 240))
    f = g.add_node("perfurar", {"d_min": 0.006, "d_max": 0.06}, pos=(780, 60))
    _chain(g, (s, "painel", h, "painel"), (s, "painel", v, "painel"), (v, "campo", m, "campo"),
           (h, "pontos", f, "pontos"), (m, "campo", f, "campo"))
    _on_surface(g, f)
    return g


def ondas_degraus():
    """(0.542) Winding bands in four sizes of hole only, clear of the windows."""
    g = Graph()
    s = g.add_node("fachada_bim", pos=(0, 0))
    q = g.add_node("grelha", {"passo": 0.06, "disposicao": "diagonal"}, pos=(260, -60))
    v = g.add_node("distancia_vaos", {"alcance": 0.25}, pos=(260, 200))
    e = g.add_node("escolher_pontos", {"limiar": 0.05, "inverter": True}, pos=(520, -60))
    w = g.add_node("ondas", {"comprimento": 1.2, "angulo": 20.0, "ondular": 1.5}, pos=(260, 420))
    m = g.add_node("remapear", {"degraus": 4}, pos=(520, 420))
    f = g.add_node("perfurar", {"d_min": 0.008, "d_max": 0.05}, pos=(780, 60))
    _chain(g, (s, "painel", q, "painel"), (s, "painel", v, "painel"), (q, "pontos", e, "pontos"),
           (v, "campo", e, "campo"), (w, "campo", m, "campo"), (e, "pontos", f, "pontos"), (m, "campo", f, "campo"))
    _on_surface(g, f)
    return g


def aneis_ventilacao():
    """(0.542) Rings in a spiral from the surface's middle, brought to 25 % of open area."""
    g = Graph()
    s = g.add_node("fachada_bim", pos=(0, 0))
    a = g.add_node("radial", {"x": 2.0, "y": 1.35, "passo": 0.07, "espiral": True}, pos=(260, -60))
    t = g.add_node("atrator", {"x": 2.0, "y": 1.35, "raio": 3.0}, pos=(260, 240))
    f = g.add_node("perfurar", {"d_min": 0.01, "d_max": 0.05}, pos=(520, 60))
    o = g.add_node("area_aberta", {"alvo": 25.0, "d_max": 0.06}, pos=(780, 60))
    _chain(g, (s, "painel", a, "painel"), (a, "pontos", f, "pontos"), (t, "campo", f, "campo"),
           (f, "furos", o, "furos"))
    _on_surface(g, o)
    return g


def ranhuras_a_fluir():
    """(0.545) Slots lying along a noise's level lines: a field of strokes that flows, longer where it is strong."""
    g = Graph()
    s = g.add_node("fachada_bim", pos=(0, 0))
    q = g.add_node("grelha", {"passo": 0.09, "disposicao": "diagonal"}, pos=(260, -60))
    n = g.add_node("ruido", {"escala": 1.4, "camadas": 1, "semente": 4}, pos=(260, 260))
    f = g.add_node("perfurar", {"d_min": 0.012, "d_max": 0.012, "forma": "ranhura"}, pos=(520, -60))
    k = g.add_node("alongar_furos", {"alongar": 5.0}, pos=(780, -60))
    t = g.add_node("rodar_furos", {"modo": "ao longo do modulador", "angulo": 0.0}, pos=(780, 200))
    _chain(g, (s, "painel", q, "painel"), (q, "pontos", f, "pontos"), (f, "furos", k, "furos"),
           (n, "campo", k, "campo"), (k, "furos", t, "furos"), (n, "campo", t, "campo"))
    _on_surface(g, t)
    return g


def matriz_motivo():
    """(0.553) A motif of one's own (two big holes and two small ones a cell) repeated in quincunx over the surface."""
    g = Graph()
    s = g.add_node("fachada_bim", pos=(0, 0))
    m = g.add_node("matriz", {"largura": 0.16, "altura": 0.16, "desvio": 0.5}, pos=(260, 0))
    f = g.add_node("perfurar", {"d_min": 0.06, "d_max": 0.06}, pos=(520, 0))
    _chain(g, (s, "painel", m, "painel"), (m, "pontos", f, "pontos"))
    _on_surface(g, f)
    return g


def funis_graduados():
    """(0.573) Funnel blocks over the wall, their opening growing upwards — the concrete screens of the references."""
    g = Graph()
    s = g.add_node("fachada_bim", {"margem": 0.0}, pos=(0, 0))
    q = g.add_node("grelha", {"passo": 0.3}, pos=(260, -60))
    d = g.add_node("gradiente", {"angulo": 90.0}, pos=(260, 220))
    m = g.add_node("colocar_modulo", {"forma": "funil", "modula": "abertura", "abertura": 0.45,
                                      "prof_max": 0.12, "apice_y": -0.5}, pos=(520, 60))
    b = g.add_node("aplicar_modulos", pos=(780, 60))
    _chain(g, (s, "painel", q, "painel"), (s, "painel", d, "painel"), (q, "pontos", m, "pontos"),
           (d, "campo", m, "campo"), (m, "malha", b, "malha"))
    g.exposed = [(q, "passo"), (m, "forma"), (m, "abertura"), (m, "prof_max"), (d, "angulo")]   # (0.574) Player
    return g


def tijolo_rodado():
    """(0.573) A brick screen: the bricks turn about themselves near a point (a corbelled, twisted wall)."""
    g = Graph()
    s = g.add_node("fachada_bim", {"margem": 0.0}, pos=(0, 0))
    a = g.add_node("atrator", {"x": 2.0, "y": 1.35, "raio": 1.6}, pos=(260, 220))
    t = g.add_node("tijolos", {"modula": "rodar", "quanto": 45.0, "junta": 0.03}, pos=(520, 60))
    b = g.add_node("aplicar_modulos", {"material": "tijolo_macico"}, pos=(780, 60))
    _chain(g, (s, "painel", t, "painel"), (a, "campo", t, "campo"), (t, "malha", b, "malha"))
    g.exposed = [(t, "aparelho"), (t, "modula"), (t, "quanto"), (t, "junta"), (a, "raio")]
    return g


def brises_rotativos():
    """(0.573) Upright fins in front of the wall, turning from one end to the other (as for the sun's path)."""
    g = Graph()
    s = g.add_node("fachada_bim", {"margem": 0.0}, pos=(0, 0))
    d = g.add_node("gradiente", {"angulo": 0.0}, pos=(260, 220))
    f = g.add_node("aletas", {"angulo": 60.0, "passo": 0.35, "profundidade": 0.25}, pos=(520, 60))
    b = g.add_node("aplicar_modulos", {"material": "aluminio_natural"}, pos=(780, 60))
    _chain(g, (s, "painel", f, "painel"), (s, "painel", d, "painel"), (d, "campo", f, "campo"),
           (f, "malha", b, "malha"))
    g.exposed = [(f, "direcao"), (f, "passo"), (f, "profundidade"), (f, "angulo"), (d, "angulo")]
    return g


def fachada_em_paineis():
    """(0.575) One design over the whole wall, cut in 1,5 m panels: numbered, the same ones one type, the list."""
    g = Graph()
    s = g.add_node("fachada_bim", {"margem": 0.02}, pos=(0, 0))
    d = g.add_node("subdividir", {"colunas": 4, "linhas": 2, "junta": 0.01}, pos=(260, -60))
    q = g.add_node("grelha", {"passo": 0.06, "disposicao": "diagonal"}, pos=(520, -60))
    a = g.add_node("atrator", {"x": 1.0, "y": 2.0, "raio": 2.5}, pos=(520, 220))
    f = g.add_node("perfurar", {"d_min": 0.006, "d_max": 0.04}, pos=(780, 60))
    k = g.add_node("paineis_fabrico", pos=(1040, 60))
    b = g.add_node("aplicar_parede", {"repetir": False}, pos=(1300, 60))
    _chain(g, (s, "painel", d, "painel"), (d, "painel", q, "painel"), (q, "pontos", f, "pontos"),
           (a, "campo", f, "campo"), (f, "furos", k, "furos"), (k, "furos", b, "furos"))
    g.exposed = [(d, "colunas"), (d, "linhas"), (q, "passo"), (f, "d_max"), (a, "raio")]
    return g


def nome_em_furos(texto="ARQSYNTH"):
    """(0.576) The building's name in big holes on a fine grid, the rest of the wall lightly perforated."""
    g = Graph()
    s = g.add_node("fachada_bim", {"margem": 0.05}, pos=(0, 0))
    q = g.add_node("grelha", {"passo": 0.04}, pos=(260, -60))
    t = g.add_node("texto", {"texto": texto, "x": 0.3, "y": 0.9, "altura": 0.8}, pos=(260, 220))
    f = g.add_node("perfurar", {"d_min": 0.005, "d_max": 0.03}, pos=(520, 60))
    _chain(g, (s, "painel", q, "painel"), (q, "pontos", f, "pontos"), (t, "campo", f, "campo"))
    _on_surface(g, f)
    g.exposed = [(t, "texto"), (t, "altura"), (t, "x"), (t, "y"), (q, "passo"), (f, "d_max")]
    return g


def retrato_meio_tom(ficheiro=""):
    """(0.576) A picture in holes all the same size — only whether each is there makes it (halftone)."""
    g = Graph()
    s = g.add_node("fachada_bim", {"margem": 0.05}, pos=(0, 0))
    q = g.add_node("grelha", {"passo": 0.035, "disposicao": "diagonal"}, pos=(260, -60))
    i = g.add_node("imagem", {"ficheiro": ficheiro, "contraste": 1.3}, pos=(260, 220))
    m = g.add_node("meio_tom", pos=(520, -60))
    f = g.add_node("perfurar", {"d_min": 0.02, "d_max": 0.02}, pos=(780, 60))
    _chain(g, (s, "painel", q, "painel"), (s, "painel", i, "painel"), (q, "pontos", m, "pontos"),
           (i, "campo", m, "campo"), (m, "pontos", f, "pontos"))
    _on_surface(g, f)
    g.exposed = [(q, "passo"), (m, "modo"), (i, "contraste"), (f, "d_max")]
    return g


def favo_fundo():
    """(0.577) A deep honeycomb: hexagonal cells through a thick panel, each closing behind, wider near a point."""
    g = Graph()
    s = g.add_node("fachada_bim", {"margem": 0.04}, pos=(0, 0))
    h = g.add_node("hexagono", {"passo": 0.18}, pos=(260, -60))
    a = g.add_node("atrator", {"x": 2.0, "y": 1.35, "raio": 2.2}, pos=(260, 220))
    f = g.add_node("perfurar", {"d_min": 0.06, "d_max": 0.15, "forma": "hexagonal"}, pos=(520, 60))
    m = g.add_node("furos_fundos", {"profundidade": 0.2, "afunilar": 0.6}, pos=(780, 60))
    b = g.add_node("aplicar_modulos", {"material": "concreto"}, pos=(1040, 60))
    _chain(g, (s, "painel", h, "painel"), (h, "pontos", f, "pontos"), (a, "campo", f, "campo"),
           (f, "furos", m, "furos"), (m, "malha", b, "malha"))
    g.exposed = [(h, "passo"), (f, "d_max"), (m, "profundidade"), (m, "afunilar"), (a, "raio")]
    return g


# key -> (name, description, maker)
TEMPLATES = {
    "imagem_painel": ("Imagem → painel perfurado", "Uma fotografia nos furos: escuro = furo grande; verificado, "
                      "em DXF e pronto para a parede.", imagem_painel),
    "atrator_hexagono": ("Atrator em favo", "Furos hexagonais a crescer junto a um ponto.", atrator_hexagono),
    "voronoi_centro": ("Voronoi denso no centro", "Pontos soltos, mais juntos no meio do painel.", voronoi_centro),
    "gradiente_grelha": ("Gradiente em quincôncio", "Furos quadrados a crescer de baixo para cima.",
                         gradiente_grelha),
    "ruido_folhagem": ("Folhagem (ruído)", "Manchas orgânicas, como luz entre folhas.", ruido_folhagem),
    "vaos_emoldurados": ("Janelas emolduradas", "Na parede toda: furos grandes à volta das portas e janelas, a "
                         "diminuir ao afastar-se; já corrigido para fabrico.", vaos_emoldurados),
    "ondas_degraus": ("Ondas em quatro furos", "Faixas sinuosas com só quatro diâmetros de furo, afastadas dos "
                      "vãos.", ondas_degraus),
    "aneis_ventilacao": ("Espiral com 25 % de área aberta", "Furos em espiral a partir do meio da parede, levados "
                         "a 25 % de área aberta para ventilação.", aneis_ventilacao),
    "ranhuras_a_fluir": ("Ranhuras a fluir", "Ranhuras deitadas ao longo de um ruído, mais compridas onde ele é "
                         "forte: um campo de traços que flui pela parede.", ranhuras_a_fluir),
    "matriz_motivo": ("Matriz personalizada", "Um motivo desenhado por si (furos de vários tamanhos numa célula) "
                      "repetido em quincôncio. Edite-o: nó «Matriz personalizada» ▸ Motivo ▸ Desenhar….",
                      matriz_motivo),
    "funis_graduados": ("Funis graduados (3D)", "Blocos em funil na parede toda, a abertura a crescer para cima.",
                        funis_graduados),
    "tijolo_rodado": ("Tijolo rodado (3D)", "Um muro de tijolo em que os tijolos rodam perto de um ponto.",
                      tijolo_rodado),
    "brises_rotativos": ("Brises rotativos (3D)", "Aletas verticais que rodam de um lado ao outro da fachada.",
                         brises_rotativos),
    "fachada_em_paineis": ("Fachada em painéis de fabrico", "Um só desenho na parede toda, cortado em painéis: "
                           "numerados, os iguais num tipo, DXF por tipo e lista XLSX.", fachada_em_paineis),
    "nome_em_furos": ("Nome em furos", "O nome do edifício em furos grandes; o resto da parede levemente furado.",
                      nome_em_furos),
    "retrato_meio_tom": ("Retrato em meio-tom", "Uma imagem em furos todos iguais: só a presença de cada um faz a "
                         "imagem (escolha a imagem no nó «Imagem»).", retrato_meio_tom),
    "favo_fundo": ("Favo fundo (3D)", "Células hexagonais através de um painel de 20 cm, a fechar atrás, mais "
                   "abertas junto a um ponto.", favo_fundo),
}


def make(key, **kw):
    g = TEMPLATES[key][2](**kw)
    g.title = TEMPLATES[key][0]                     # (0.574: the name the GV Player shows)
    return g
