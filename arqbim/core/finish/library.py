"""(0.686) The architect's own finish profiles (docs/ARQSYNTH_AUTOFINISHING.md §4.3): a JSON file, written by hand,
exported from the program as a form to fill in, or filled in by an AI from that form — read, checked field by field
(nothing unknown is let through, nothing missing is guessed), kept in the suite's automation folder for every
project, and put over the program's own: a profile of the same key replaces it, one naming a use the program's name
too is the one that use gets.

The file (format «arqsynth-finish-profiles», version 1), its fields in Portuguese so it reads as an architect writes:

    {"formato": "arqsynth-finish-profiles", "versao": 1,
     "acabamentos": [{"chave": "proprio_soalho_pinho", "nome": "Soalho de pinho", "material": "pinho",
                      "comprimento": 1.2, "altura": 0.12, "espessura": 0.02, "aparelho": "reguas", ...}],
     "perfis": [{"chave": "quarto_soalho", "nome": "Quarto com soalho", "funcoes": ["quarto"],
                 "pavimento": "soalho_carvalho", "paredes": "", "modo_paredes": "zonas_humidas",
                 "acima": "pintura_branca", "teto": "pintura_branca", "rodape": "rodape_madeira",
                 "reboco": "reboco_pintado", "zonas": [], "sem_revestimento_atras": ["roupeiro"]}]}

A file of the automation's own (`arqsynth-automation-config`) may carry the same two lists among others."""

import json
import os

FORMAT = "arqsynth-finish-profiles"
CONFIG = "arqsynth-automation-config"       # a file of several settings of the automation: its lists read here too
VERSION = 1
FILE = "perfis_acabamento.json"
SUBFOLDER = "configuracao"                  # (inside the automations' folder: its *.json are read as automations)
MODES = {"altura": "height", "teto": "ceiling", "zonas_humidas": "wet"}
BASES = {"pavimento": "floor", "tampo": "top"}
TOPS = {"teto": "ceiling", "altura": "height", "acima_do_tampo": "over"}
WHERE = {"pavimento": "floor", "paredes": "walls", "acima": "above", "teto": "ceiling", "rodape": "skirting",
         "zonas": "zone"}                # (0.689) where a layer goes (or a zone rule's key)
FINISH_FIELDS = {"nome": "name_pt", "nome_en": "name_en", "material": "material", "comprimento": "w", "altura": "h",
                 "espessura": "thickness", "aparelho": "pattern", "junta": "joint", "desencontro": "bond",
                 "cama": "bed", "material_cama": "bed_material", "betume": "grout", "recuo_junta": "recess",
                 "comprimentos": "lengths"}
PATTERNS = ("eito", "desencontrado", "diagonal", "espinha", "hexagono", "opus", "reguas", "vertical", "flamengo",
            "continuo")


class ProfilesError(ValueError):
    """A file that cannot be taken: its errors, one per line (where — what)."""

    def __init__(self, errors):
        super().__init__("\n".join(errors))
        self.errors = list(errors)


def path():
    from ..automation import library
    return os.path.join(library.folder(), SUBFOLDER, FILE)


def kind_of(data):
    """"finish" when a file's data is a profiles file (or an automation's settings file carrying profiles or
    finishes), else None."""
    if not isinstance(data, dict):
        return None
    kind = data.get("formato") or data.get("format")
    if kind == FORMAT or (kind == CONFIG and (data.get("perfis") or data.get("acabamentos"))):
        return "finish"
    return None


def _known():
    """What a file may name: finishes, uses, furniture pieces, materials."""
    from ...ifc import catalog
    from ...model import program_rules
    from .. import covering_finishes as cf
    from ..furnish import objects
    pieces = set(objects.own().objects)                 # (the program's furniture, and the user's own objects)
    try:
        from ...model import furnish
        pieces |= set(furnish.library()[0].objects)
    except Exception:                                   # noqa: BLE001 — (the user's file unreadable: the program's)
        pass
    return set(cf.FINISHES), set(program_rules.USES) | {""}, pieces, set(catalog.MATERIALS)


def _number(value, where, errors, low=0.0, high=100.0, zero=True):
    try:
        v = float(value)
    except (TypeError, ValueError):
        errors.append("{}: «{}» não é um número".format(where, value))
        return None
    if v < low or v > high or (not zero and v == 0.0):
        errors.append("{}: {} fora do intervalo ({} a {})".format(where, v, low, high))
        return None
    return v


def _finish(value, where, finishes, errors, empty=True):
    value = "" if value is None else str(value)
    if value in ("", "nenhum", "none"):
        if not empty and value == "":
            return ""
        return ""
    if value not in finishes:
        errors.append("{}: acabamento desconhecido «{}»".format(where, value))
        return ""
    return value


def _parse_finish(d, k, materials, errors):
    from .. import covering_finishes as cf
    where = "acabamentos[{}]".format(k)
    if not isinstance(d, dict):
        errors.append(where + ": não é um objeto {…}")
        return None
    key = str(d.get("chave") or "").strip()
    if not key:
        errors.append(where + ".chave: em falta")
        return None
    out = {"key": key if key.startswith(cf.CUSTOM_PREFIX) else cf.CUSTOM_PREFIX + key}
    for name in d:
        if name != "chave" and name not in FINISH_FIELDS:
            errors.append("{}.{}: campo desconhecido".format(where, name))
    for name in ("material", "comprimento", "altura", "espessura"):
        if d.get(name) in (None, ""):
            errors.append("{}.{}: em falta".format(where, name))
    if d.get("material") not in (None, "") and str(d["material"]) not in materials:
        errors.append("{}.material: material desconhecido «{}»".format(where, d["material"]))
    if d.get("aparelho") not in (None, "") and str(d["aparelho"]) not in PATTERNS:
        errors.append("{}.aparelho: «{}» — um de {}".format(where, d["aparelho"], ", ".join(PATTERNS)))
    for name, field_ in FINISH_FIELDS.items():
        if name not in d:
            continue
        if field_ in ("w", "h", "thickness", "joint", "bond", "bed", "recess"):
            v = _number(d[name], "{}.{}".format(where, name), errors, 0.0, 20.0,
                        zero=field_ not in ("w", "h", "thickness"))
            if v is not None:
                out[field_] = v
        elif field_ == "lengths":
            out[field_] = [v for v in (_number(x, where + ".comprimentos", errors, 0.01, 20.0) for x in d[name] or ())
                           if v is not None]
        else:
            out[field_] = str(d[name])
    out.setdefault("name_pt", key)
    return out


def _parse_profile(d, k, known, errors):
    from . import profiles as pf
    finishes, uses, pieces, _materials = known
    where = "perfis[{}]".format(k)
    if not isinstance(d, dict):
        errors.append(where + ": não é um objeto {…}")
        return None
    allowed = {"chave", "nome", "nome_en", "funcoes", "pavimento", "paredes", "modo_paredes", "altura_paredes",
               "acima", "teto", "rodape", "salpicos", "reboco", "revestir_atras_moveis", "zonas",
               "sem_revestimento_atras", "camadas", "descricao", "teto_falso", "altura_teto", "paginacao"}
    for name in d:
        if name not in allowed:
            errors.append("{}.{}: campo desconhecido".format(where, name))
    key = str(d.get("chave") or "").strip()
    if not key:
        errors.append(where + ".chave: em falta")
        return None
    where = "perfis[{}] «{}»".format(k, key)
    names = (str(d.get("nome") or key), str(d.get("nome_en") or d.get("nome") or key))
    given_uses = d.get("funcoes")
    if not isinstance(given_uses, list) or not given_uses:
        errors.append(where + ".funcoes: em falta (uma lista de funções, por exemplo [\"quarto\"])")
        given_uses = []
    for use in given_uses:
        if use not in uses:
            errors.append("{}.funcoes: função desconhecida «{}»".format(where, use))
    mode = d.get("modo_paredes", "zonas_humidas")
    if mode not in MODES:
        errors.append("{}.modo_paredes: «{}» — um de {}".format(where, mode, ", ".join(MODES)))
        mode = "zonas_humidas"
    height = pf.WALL_HEIGHT
    if d.get("altura_paredes") not in (None, ""):
        height = _number(d["altura_paredes"], where + ".altura_paredes", errors, 0.3, 6.0) or pf.WALL_HEIGHT
    fields = {name: _finish(d.get(name), "{}.{}".format(where, name), finishes, errors)
              for name in ("pavimento", "paredes", "acima", "teto", "rodape", "salpicos", "reboco")}
    if MODES[mode] == pf.HEIGHT and not fields["paredes"]:
        errors.append(where + ".paredes: o modo «altura» precisa do acabamento das paredes")
    zones = []
    for j, z in enumerate(d.get("zonas") or ()):
        zw = "{}.zonas[{}]".format(where, j)
        if not isinstance(z, dict) or not z.get("chave"):
            errors.append(zw + ": precisa de «chave»")
            continue
        for name in z:
            if name not in ("chave", "nome", "nome_en", "pecas", "acabamento", "base", "topo", "altura", "lateral",
                            "modos"):
                errors.append("{}.{}: campo desconhecido".format(zw, name))
        zone_pieces = z.get("pecas") or []
        if not zone_pieces:
            errors.append(zw + ".pecas: em falta (as peças de equipamento que pedem esta zona)")
        for piece in zone_pieces:
            if pieces and piece not in pieces:
                errors.append("{}.pecas: peça desconhecida «{}»".format(zw, piece))
        rule_finish = str(z.get("acabamento") or "")
        if rule_finish not in ("", "salpicos"):
            rule_finish = _finish(rule_finish, zw + ".acabamento", finishes, errors)
        base = z.get("base", "pavimento")
        top = z.get("topo", "teto")
        if base not in BASES:
            errors.append("{}.base: «{}» — um de {}".format(zw, base, ", ".join(BASES)))
            base = "pavimento"
        if top not in TOPS:
            errors.append("{}.topo: «{}» — um de {}".format(zw, top, ", ".join(TOPS)))
            top = "teto"
        zone_height = _number(z.get("altura", 0.0), zw + ".altura", errors, 0.0, 6.0) or 0.0
        if TOPS[top] in ("height", "over") and zone_height <= 0.0:
            errors.append(zw + ".altura: precisa de um valor com o topo «{}»".format(top))
        modes = []
        for m in z.get("modos") or ():
            if m not in MODES:
                errors.append("{}.modos: «{}» — um de {}".format(zw, m, ", ".join(MODES)))
            else:
                modes.append(MODES[m])
        zones.append(pf.ZoneRule(str(z["chave"]), (str(z.get("nome") or z["chave"]),
                                                    str(z.get("nome_en") or z.get("nome") or z["chave"])),
                                 tuple(zone_pieces), "splash" if rule_finish == "salpicos" else rule_finish,
                                 BASES[base], TOPS[top], zone_height,
                                 _number(z.get("lateral", 0.0), zw + ".lateral", errors, 0.0, 2.0) or 0.0,
                                 tuple(modes)))
    bare = d.get("sem_revestimento_atras") or []
    for piece in bare:
        if pieces and piece not in pieces:
            errors.append("{}.sem_revestimento_atras: peça desconhecida «{}»".format(where, piece))
    under = []
    rules = {z.key for z in zones}
    for j, c in enumerate(d.get("camadas") or ()):      # (0.689) the layers under the finishes, where
        cw = "{}.camadas[{}]".format(where, j)
        if not isinstance(c, dict):
            errors.append(cw + ": não é um objeto {…}")
            continue
        for name in c:
            if name not in ("material", "espessura", "onde", "nome", "nome_en"):
                errors.append("{}.{}: campo desconhecido".format(cw, name))
        material = str(c.get("material") or "")
        if material not in _materials:
            errors.append("{}.material: material desconhecido «{}»".format(cw, material))
        depth = _number(c.get("espessura"), cw + ".espessura", errors, 0.0001, 0.1)
        places = c.get("onde") or []
        if not isinstance(places, list) or not places:
            errors.append(cw + ".onde: em falta (por exemplo [\"pavimento\", \"duche\"])")
            places = []
        at = []
        for place in places:
            if place in WHERE:
                at.append(WHERE[place])
            elif place in rules:
                at.append(place)
            else:
                errors.append("{}.onde: «{}» — um de {} ou a chave de uma zona do perfil".format(
                    cw, place, ", ".join(WHERE)))
        if depth:
            under.append(pf.Layer(material, depth, tuple(at), (str(c.get("nome") or material),
                                                                str(c.get("nome_en") or c.get("nome") or material))))
    false_ceiling = str(d.get("teto_falso") or "")      # (0.697) a false ceiling system, and its height
    if false_ceiling in ("nenhum", "none"):
        false_ceiling = ""
    if false_ceiling and false_ceiling not in pf.CEILING_SYSTEMS:
        errors.append("{}.teto_falso: «{}» — um de {}".format(where, false_ceiling, ", ".join(pf.CEILING_SYSTEMS)))
        false_ceiling = ""
    ceiling_height = 0.0
    if d.get("altura_teto") not in (None, "", 0):
        ceiling_height = _number(d["altura_teto"], where + ".altura_teto", errors, 1.8, 6.0) or 0.0
    from .tile_layout import CONTINUITY, PRIORITIES     # (0.698) where the tiles start
    layout = str(d.get("paginacao") or "")
    if layout and layout not in PRIORITIES:
        errors.append("{}.paginacao: «{}» — um de {}".format(where, layout, ", ".join(PRIORITIES)))
        layout = ""
    return pf.Profile(key, names, tuple(given_uses), floor=fields["pavimento"], walls=fields["paredes"],
                      mode=MODES[mode], wall_height=height, above=fields["acima"], ceiling=fields["teto"],
                      skirting=fields["rodape"], splash=fields["salpicos"], zones=tuple(zones), bare=tuple(bare),
                      behind=bool(d.get("revestir_atras_moveis", False)), render=fields["reboco"],
                      under=tuple(under), false_ceiling=false_ceiling, ceiling_height=ceiling_height,
                      layout="" if layout == CONTINUITY else layout)


def parse(data):
    """(profiles, finishes) of a file's data, or ProfilesError with every error found (where — what)."""
    from .. import covering_finishes as cf
    errors = []
    if not isinstance(data, dict):
        raise ProfilesError(["o ficheiro não é um objeto JSON {…}"])
    kind = data.get("formato") or data.get("format")
    if kind not in (FORMAT, CONFIG):
        raise ProfilesError(["formato: «{}» — esperado «{}»".format(kind, FORMAT)])
    version = data.get("versao", data.get("version", VERSION))
    if version != VERSION:
        errors.append("versao: {} — este programa lê a versão {}".format(version, VERSION))
    known = list(_known())
    finishes = []
    for k, d in enumerate(data.get("acabamentos") or ()):
        one = _parse_finish(d, k, known[3], errors)
        if one is not None:
            finishes.append(one)
    if finishes and not errors:                    # (a profile may name the finishes of the same file)
        cf.register(finishes)
        known[0] = set(cf.FINISHES)
    for one in finishes:
        known[0].add(one["key"])
        known[0].add(one["key"][len(cf.CUSTOM_PREFIX):])
    profiles = []
    keys = set()
    for k, d in enumerate(data.get("perfis") or ()):
        p = _parse_profile(d, k, known, errors)
        if p is None:
            continue
        if p.key in keys:
            errors.append("perfis[{}]: chave repetida «{}»".format(k, p.key))
        keys.add(p.key)
        profiles.append(p)
    if not profiles and not finishes and not errors:
        errors.append("o ficheiro não tem «perfis» nem «acabamentos»")
    if errors:
        raise ProfilesError(errors)
    return profiles, finishes


# ---------------------------------------------------------------- kept in the suite, put over the program's

_LOADED = {"stamp": None, "profiles": {}, "errors": []}


def _alias(profiles, finishes):
    """A profile may name a finish of the file by its short key: the key it was registered with."""
    from dataclasses import replace
    from .. import covering_finishes as cf
    short = {f["key"][len(cf.CUSTOM_PREFIX):]: f["key"] for f in finishes}
    out = []
    for p in profiles:
        changes = {name: short[getattr(p, name)] for name in ("floor", "walls", "above", "ceiling", "skirting",
                                                              "splash", "render") if getattr(p, name) in short}
        zones = tuple(replace(z, finish=short.get(z.finish, z.finish)) for z in p.zones)
        out.append(replace(p, zones=zones, **changes))
    return out


def load():
    """The architect's profiles kept in the suite ({key: Profile}), read again only when the file changed. A file
    that cannot be read any more (edited by hand with a mistake): none of its profiles, its errors kept to be said."""
    from .. import covering_finishes as cf
    try:
        stamp = os.path.getmtime(path())
    except OSError:
        _LOADED.update(stamp=None, profiles={}, errors=[])
        return {}
    if stamp == _LOADED["stamp"]:
        return _LOADED["profiles"]
    try:
        with open(path(), encoding="utf-8") as fh:
            profiles, finishes = parse(json.load(fh))
        cf.register(finishes)
        _LOADED.update(stamp=stamp, profiles={p.key: p for p in _alias(profiles, finishes)}, errors=[])
    except (OSError, ValueError) as e:
        _LOADED.update(stamp=stamp, profiles={}, errors=getattr(e, "errors", [str(e)]))
    return _LOADED["profiles"]


def errors():
    """What is wrong with the kept file ([] when nothing, or no file)."""
    load()
    return list(_LOADED["errors"])


def all_profiles():
    """{key: Profile}: the program's, then the architect's over them (a key of the program's replaced)."""
    from . import profiles as pf
    out = dict(pf.PROFILES)
    out.update(load())
    return out


def source(key):
    """"own" (the architect's file) or "program"."""
    return "own" if key in load() else "program"


def import_file(source_path):
    """A profiles file taken into the suite (checked first: nothing of a file with errors is taken): its profiles
    and finishes added to those kept, the same keys replaced. Returns {"profiles": [keys], "finishes": [keys]}."""
    with open(source_path, encoding="utf-8") as fh:
        try:
            data = json.load(fh)
        except ValueError as e:
            raise ProfilesError(["o ficheiro não é JSON válido: linha {}, coluna {} — {}".format(
                getattr(e, "lineno", "?"), getattr(e, "colno", "?"), getattr(e, "msg", e))])
    profiles, finishes = parse(data)
    kept = {"formato": FORMAT, "versao": VERSION, "acabamentos": [], "perfis": []}
    try:
        with open(path(), encoding="utf-8") as fh:
            kept = json.load(fh)
    except (OSError, ValueError):
        pass
    by_key = {str(d.get("chave")): d for d in kept.get("perfis") or () if isinstance(d, dict)}
    by_key.update({str(d.get("chave")): d for d in data.get("perfis") or () if isinstance(d, dict)})
    own = {str(d.get("chave")): d for d in kept.get("acabamentos") or () if isinstance(d, dict)}
    own.update({str(d.get("chave")): d for d in data.get("acabamentos") or () if isinstance(d, dict)})
    kept = {"formato": FORMAT, "versao": VERSION, "acabamentos": list(own.values()), "perfis": list(by_key.values())}
    parse(kept)                                         # (the whole, as it will be read)
    os.makedirs(os.path.dirname(path()), exist_ok=True)
    with open(path(), "w", encoding="utf-8") as fh:
        json.dump(kept, fh, ensure_ascii=False, indent=1)
    _LOADED["stamp"] = None
    return {"profiles": [p.key for p in profiles], "finishes": [f["key"] for f in finishes]}


def remove(keys=None):
    """The architect's profiles taken away (all, or those keys): the program's are the ones again."""
    try:
        with open(path(), encoding="utf-8") as fh:
            kept = json.load(fh)
    except (OSError, ValueError):
        return []
    gone = [d.get("chave") for d in kept.get("perfis") or () if keys is None or d.get("chave") in keys]
    kept["perfis"] = [d for d in kept.get("perfis") or () if d.get("chave") not in gone]
    with open(path(), "w", encoding="utf-8") as fh:
        json.dump(kept, fh, ensure_ascii=False, indent=1)
    _LOADED["stamp"] = None
    return gone


# ---------------------------------------------------------------- the form to fill in (by hand, or by an AI)

def _profile_dict(p):
    back = {v: k for k, v in MODES.items()}
    d = {"chave": p.key, "nome": p.names[0], "nome_en": p.names[1], "funcoes": list(p.uses),
         "pavimento": p.floor, "paredes": p.walls, "modo_paredes": back[p.mode], "altura_paredes": p.wall_height,
         "acima": p.above, "teto": p.ceiling, "rodape": p.skirting, "salpicos": p.splash, "reboco": p.render,
         "revestir_atras_moveis": p.behind, "sem_revestimento_atras": list(p.bare), "zonas": [],
         "teto_falso": p.false_ceiling, "altura_teto": p.ceiling_height or None,
         "paginacao": p.layout or "continuidade"}
    for z in p.zones:
        d["zonas"].append({"chave": z.key, "nome": z.names[0], "nome_en": z.names[1], "pecas": list(z.pieces),
                           "acabamento": "salpicos" if z.finish == "splash" else z.finish,
                           "base": {v: k for k, v in BASES.items()}[z.base],
                           "topo": {v: k for k, v in TOPS.items()}[z.top], "altura": z.height, "lateral": z.side,
                           "modos": [{v: k for k, v in MODES.items()}[m] for m in z.modes]})
    back_where = {v: k for k, v in WHERE.items()}
    d["camadas"] = [{"nome": c.names[0], "nome_en": c.names[1], "material": c.material, "espessura": c.thickness,
                     "onde": [back_where.get(w, w) for w in c.where]} for c in p.under]
    return d


def template():
    """The form: every profile as it is now (the program's and the architect's), with what each field takes and
    every value it may name — finishes, uses, pieces, materials — so that an AI asked to fill it in, or the
    architect, names only what the program knows. Read back with import_file."""
    from ...model import program_rules
    from .. import covering_finishes as cf
    from . import profiles as pf
    from . import tile_layout as tlay
    finishes, uses, pieces, materials = _known()
    return {
        "formato": FORMAT, "versao": VERSION,
        "_instrucoes": [
            "Perfis de acabamento do ArqSynth BIM. Cada perfil diz com que acabamentos fica um compartimento de uma "
            "função: pavimento, paredes, teto, rodapé e as zonas que o equipamento pede.",
            "Altere ou acrescente perfis em «perfis» e acabamentos seus em «acabamentos». Use só os valores das "
            "listas em «_valores». Um perfil com a mesma «chave» de um do programa substitui-o; um perfil que "
            "nomeia uma função passa a ser o dessa função.",
            "Campos dos perfis: pavimento, paredes (até «altura_paredes» quando «modo_paredes» é «altura»), acima "
            "(por cima das paredes, ou a parede inteira quando «paredes» está vazio), teto, rodape (onde a parede "
            "não é revestida desde o chão), salpicos (da bancada), reboco (posto em vez da pintura onde a parede ou "
            "a laje não tem reboco nas suas camadas). Vazio = nada.",
            "modo_paredes: «altura» (até altura_paredes), «teto» (até ao teto), «zonas_humidas» (só as zonas do "
            "equipamento).",
            "zonas: o que uma peça de equipamento pede à parede onde encosta — pecas (as peças), acabamento (vazio = "
            "o das paredes; «salpicos» = o dos salpicos), base («pavimento» ou «tampo»), topo («teto», «altura» "
            "acima do pavimento, «acima_do_tampo» até essa altura ou até ao que está por cima), altura (m), "
            "lateral (m para cada lado da peça), modos (em que modos das paredes vale; vazio = todos).",
            "sem_revestimento_atras: as peças encastradas por trás das quais nada se aplica, a não ser com "
            "«revestir_atras_moveis»: true.",
            "camadas: o que vai por baixo dos acabamentos (uma impermeabilização, um primário, uma manta) — "
            "material (um de _valores.materiais), espessura (m), onde (pavimento, paredes, acima, teto, rodape, "
            "zonas — todas as zonas do equipamento — ou a chave de uma zona do perfil, por exemplo «duche»). É a "
            "especificação do perfil, não garantia do que a camada faz.",
            "Os valores são do projeto ou do atelier, não exigências legais. Não invente propriedades de "
            "desempenho: este ficheiro só diz que acabamento vai onde.",
            "teto_falso: um teto falso por baixo da laje (um de _valores.tetos_falsos; vazio = nenhum) e "
            "altura_teto: a altura do teto acabado acima do pavimento (m; vazio = 2,50). As paredes acabam debaixo "
            "dele; a suspensão é a do sistema, não é desenhada nem dimensionada.",
            "paginacao: onde começam as peças (um de _valores.paginacoes): «continuidade» (uma grelha por parede e "
            "uma por piso para os pavimentos), ou por compartimento: menor desperdício, menor número de cortes, "
            "simétrica, alinhada com as portas, com o equipamento, ou a melhor composição visual — sempre sem cortes "
            "mais estreitos do que o mínimo do acabamento, quando há uma maneira.",
            "Acabamentos próprios: chave, nome, material (um de _valores.materiais), comprimento, altura, espessura "
            "(m), aparelho (um de _valores.aparelhos), junta, cama (m), comprimentos (réguas).",
        ],
        "_valores": {
            "acabamentos": {k: cf.FINISHES[k].name_pt for k in sorted(finishes)},
            "funcoes": {u: program_rules.use_label(u) if u else "(função não indicada)" for u in sorted(uses)},
            "pecas": sorted(pieces), "materiais": sorted(materials), "aparelhos": list(PATTERNS),
            "modo_paredes": list(MODES), "base": list(BASES), "topo": list(TOPS), "onde": list(WHERE),
            "tetos_falsos": {k: s.names[0] for k, s in pf.CEILING_SYSTEMS.items()},
            "paginacoes": {k: n[0] for k, n in tlay.NAMES.items()},

        },
        "acabamentos": [],
        "perfis": [_profile_dict(p) for p in all_profiles().values()],
    }


def export_template(target):
    with open(target, "w", encoding="utf-8") as fh:
        json.dump(template(), fh, ensure_ascii=False, indent=1)
    return target