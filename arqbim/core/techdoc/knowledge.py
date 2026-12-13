"""(0.701) ArqSynth Construction Knowledge Library (docs/ARQSYNTH_AUTODETAILS_AUTOSPEC.md §3): one library for every
automation — the construction systems the program recognises in a model, the parametric details that apply to their
junctions, the technical specifications of their works, the chapters of the specification book and the clauses of
the written documents. AutoDetails and AutoSpecification read it; nothing else keeps a library of its own.

What the program brings is generic and **not validated**: every entry says where it comes from and is «por rever»
(to be reviewed by the designer). It carries no figure of performance (thermal, acoustic, structural, fire), no
overlap, no upstand height, no interval of maintenance, no guarantee: those come from the model, from a material's
technical sheet (core/finish/material_sheet) or from a specification the architect writes — and where they are not
given, the documents say «por definir». An entry written by the architect (a JSON file, `arqsynth-knowledge`) of the
same key replaces the program's.

Materials are not kept here: they are the catalogue's (ifc/catalog.MATERIALS) and the project's, with their sheets.
A system names them by key or by category."""

import copy
import json
import os
from dataclasses import dataclass, field

from . import conditions as cond

FORMAT = "arqsynth-knowledge"
VERSION = 1
FILE = "conhecimento_construtivo.json"
SUBFOLDER = "configuracao"
ORIGIN = "ArqSynth — biblioteca genérica de origem (por rever pelo projetista)"
ORIGIN_EN = "ArqSynth — generic library of origin (to be reviewed by the designer)"
# the validation of an entry of the library (§9, §34): the program's are never more than «por_rever»
ENTRY_STATES = ("por_rever", "revisto", "validado")
# what a parametric detail's or a specification's field holds when nobody gave it
UNDEFINED = ""


# ---------------------------------------------------------------- construction systems

@dataclass(frozen=True)
class System:
    """A construction system the program recognises in the model by what its elements are made of."""
    key: str
    kind: str                   # "wall" | "slab" | "roof" | "window" | "door"
    name_pt: str
    name_en: str
    chapter: str                # the specification book's chapter of its main work (CHAPTERS)
    specs: tuple = ()           # the specifications of its works (SPECS' keys), outside → inside
    category: str = ""          # the library's category of its details (DETAIL_CATEGORIES)
    industrial: bool = False    # a system of industrialised construction (§5)

    def name(self, lang="pt"):
        return self.name_pt if lang == "pt" else self.name_en


SYSTEMS = {s.key: s for s in (
    System("alvenaria_bloco", "wall", "Alvenaria de blocos", "Block masonry", "06", ("alvenaria_blocos", "reboco"),
           "alvenarias"),
    System("alvenaria_tijolo", "wall", "Alvenaria de tijolo", "Brick masonry", "06", ("alvenaria_tijolo", "reboco"),
           "alvenarias"),
    System("parede_dupla", "wall", "Parede dupla com isolamento na caixa de ar", "Cavity wall with insulation",
           "06", ("alvenaria_blocos", "isolamento_termico", "reboco"), "alvenarias"),
    System("etics", "wall", "Parede com isolamento térmico pelo exterior (ETICS)",
           "Wall with external thermal insulation (ETICS)", "09", ("alvenaria_blocos", "etics", "reboco"),
           "fachadas"),
    System("betao_armado", "wall", "Parede de betão armado", "Reinforced concrete wall", "05",
           ("betao_armado",), "estruturas"),
    System("gesso_cartonado", "wall", "Divisória em gesso cartonado", "Plasterboard partition", "06",
           ("gesso_cartonado", "isolamento_termico"), "divisorias"),
    System("lsf", "wall", "Light Steel Frame", "Light Steel Frame", "05", ("lsf", "gesso_cartonado",
                                                                           "isolamento_termico"),
           "sistemas_industrializados", True),
    System("wood_frame", "wall", "Wood Frame", "Wood Frame", "05", ("wood_frame", "gesso_cartonado",
                                                                   "isolamento_termico"),
           "sistemas_industrializados", True),
    System("parede_generica", "wall", "Parede (sistema não reconhecido)", "Wall (system not recognised)", "06",
           (), "alvenarias"),
    System("laje_betao", "slab", "Laje de betão armado", "Reinforced concrete slab", "05", ("betao_armado",),
           "estruturas"),
    System("cobertura_plana", "roof", "Cobertura plana", "Flat roof", "07",
           ("betao_armado", "cobertura_plana_impermeabilizacao"), "coberturas"),
    System("cobertura_inclinada", "roof", "Cobertura inclinada", "Pitched roof", "07", ("cobertura_telha",),
           "coberturas"),
    System("caixilharia_aluminio", "window", "Caixilharia de alumínio", "Aluminium windows", "13",
           ("caixilharia",), "portas_janelas"),
    System("caixilharia_pvc", "window", "Caixilharia de PVC", "PVC windows", "13", ("caixilharia",),
           "portas_janelas"),
    System("caixilharia_madeira", "window", "Caixilharia de madeira", "Timber windows", "13", ("caixilharia",),
           "portas_janelas"),
    System("caixilharia_aco", "window", "Caixilharia de aço", "Steel windows", "13", ("caixilharia",),
           "portas_janelas"),
    System("caixilharia", "window", "Caixilharia (material não definido)", "Windows (material not defined)", "13",
           ("caixilharia",), "portas_janelas"),
    System("porta_madeira", "door", "Porta de madeira", "Timber door", "11", ("carpintarias",), "carpintarias"),
    System("porta_metalica", "door", "Porta metálica", "Metal door", "12", ("serralharias",), "serralharias"),
    System("porta", "door", "Porta (material não definido)", "Door (material not defined)", "11",
           ("carpintarias",), "carpintarias"),
)}

# (material key or category → the frame system of a window / a door)
WINDOW_MATERIALS = {"aluminio": "caixilharia_aluminio", "aluminium": "caixilharia_aluminio",
                    "pvc": "caixilharia_pvc", "plastic": "caixilharia_pvc", "madeira": "caixilharia_madeira",
                    "wood": "caixilharia_madeira", "aco": "caixilharia_aco", "steel": "caixilharia_aco",
                    "aco_preto": "caixilharia_aco", "inox": "caixilharia_aco"}
DOOR_MATERIALS = {"madeira": "porta_madeira", "wood": "porta_madeira", "aco": "porta_metalica",
                  "steel": "porta_metalica", "aluminio": "porta_metalica", "aluminium": "porta_metalica",
                  "aco_preto": "porta_metalica", "inox": "porta_metalica"}


def wall_system(layers, framing=""):
    """The system of a wall by its layers [(material key, category, thickness, function)] and its light frame
    ("steel" / "wood" / ""): the key of SYSTEMS. Read from what the wall is made of — never from its name."""
    if framing == "steel":
        return "lsf"
    if framing == "wood":
        return "wood_frame"
    if not layers:
        return "parede_generica"
    keys = [l[0] for l in layers]
    cats = [l[1] for l in layers]
    structural = [l for l in layers if l[3] == "structure"] or [max(layers, key=lambda l: l[2])]
    core = structural[0]
    if "etics" in keys:
        return "etics"
    leaves = [l for l in layers if l[1] in ("brick", "concrete") and l[2] >= 0.07]
    if len(leaves) >= 2 and any(c == "insulation" for c in cats):
        return "parede_dupla"
    if core[1] == "concrete":
        return "betao_armado"
    if core[1] == "brick":
        return "alvenaria_tijolo" if "tijolo" in core[0] else "alvenaria_bloco"
    if "gypsum" in cats:
        return "gesso_cartonado"
    return "parede_generica"


def roof_system(pitched):
    return "cobertura_inclinada" if pitched else "cobertura_plana"


def frame_system(kind, material, category=""):
    """The system of a window's or a door's frame by its material (key or category)."""
    table = WINDOW_MATERIALS if kind == "window" else DOOR_MATERIALS
    found = table.get(material or "") or table.get(category or "")
    return found or ("caixilharia" if kind == "window" else "porta")


# ---------------------------------------------------------------- the library's categories (§9) and chapters (§35)

DETAIL_CATEGORIES = (
    ("fundacoes", "Fundações", "Foundations"), ("estruturas", "Estruturas", "Structures"),
    ("alvenarias", "Alvenarias", "Masonry"), ("divisorias", "Divisórias", "Partitions"),
    ("fachadas", "Fachadas", "Façades"), ("pavimentos", "Pavimentos", "Floors"),
    ("coberturas", "Coberturas", "Roofs"), ("impermeabilizacoes", "Impermeabilizações", "Waterproofing"),
    ("isolamentos", "Isolamentos", "Insulation"), ("portas_janelas", "Portas e janelas", "Doors and windows"),
    ("escadas", "Escadas", "Stairs"), ("rampas", "Rampas", "Ramps"), ("guardas", "Guardas", "Guards"),
    ("tetos_falsos", "Tetos falsos", "False ceilings"), ("revestimentos", "Revestimentos", "Finishes"),
    ("carpintarias", "Carpintarias", "Joinery"), ("serralharias", "Serralharias", "Metalwork"),
    ("hidraulicas", "Instalações hidráulicas", "Plumbing"), ("eletricas", "Instalações elétricas", "Electrical"),
    ("climatizacao", "Climatização", "HVAC"), ("piscinas", "Piscinas", "Pools"),
    ("exteriores", "Espaços exteriores", "Outdoor spaces"), ("reabilitacao", "Reabilitação", "Refurbishment"),
    ("sistemas_industrializados", "Sistemas industrializados", "Industrialised systems"))
CATEGORY_NAMES = {k: (pt, en) for k, pt, en in DETAIL_CATEGORIES}
# (0.710) the section of the descriptive report (MEMORIA_SECTIONS) that describes what a category's details draw
MEMORIA_OF_CATEGORY = {
    "fundacoes": "estrutura", "estruturas": "estrutura", "alvenarias": "paredes", "divisorias": "paredes",
    "fachadas": "paredes", "isolamentos": "paredes", "pavimentos": "pavimentos", "coberturas": "coberturas",
    "impermeabilizacoes": "revestimentos", "tetos_falsos": "revestimentos", "revestimentos": "revestimentos",
    "portas_janelas": "vaos", "carpintarias": "vaos", "serralharias": "vaos", "escadas": "circulacao",
    "rampas": "circulacao", "guardas": "circulacao", "hidraulicas": "instalacoes", "eletricas": "instalacoes",
    "climatizacao": "instalacoes", "piscinas": "exteriores", "exteriores": "exteriores",
    "reabilitacao": "sistemas", "sistemas_industrializados": "sistemas"}


def memoria_section(category):
    """(0.710) (number, key, (name pt, name en)) of the descriptive report's section a category's details are
    described in — numbered as the report numbers its sections —, or None."""
    key = MEMORIA_OF_CATEGORY.get(category)
    for k, (section, pt, en, _designer) in enumerate(MEMORIA_SECTIONS, 1):
        if section == key:
            return k, section, (pt, en)
    return None

CHAPTERS = (
    ("01", "Trabalhos preparatórios", "Preparatory works"), ("02", "Demolições", "Demolitions"),
    ("03", "Movimento de terras", "Earthworks"), ("04", "Fundações", "Foundations"),
    ("05", "Estruturas", "Structures"), ("06", "Alvenarias", "Masonry"), ("07", "Coberturas", "Roofs"),
    ("08", "Impermeabilizações", "Waterproofing"), ("09", "Isolamentos", "Insulation"),
    ("10", "Revestimentos", "Finishes"), ("11", "Carpintarias", "Joinery"), ("12", "Serralharias", "Metalwork"),
    ("13", "Caixilharias", "Windows"), ("14", "Pavimentos", "Floors"),
    ("15", "Instalações hidráulicas", "Plumbing"), ("16", "Instalações elétricas", "Electrical installations"),
    ("17", "Climatização", "HVAC"), ("18", "Equipamentos", "Equipment"), ("19", "Espaços exteriores", "Outdoor"),
    ("20", "Ensaios", "Tests"), ("21", "Trabalhos complementares", "Complementary works"))
CHAPTER_NAMES = {k: (pt, en) for k, pt, en in CHAPTERS}


# ---------------------------------------------------------------- parametric details (§9, §10)

@dataclass(frozen=True)
class Param:
    """A parameter of a detail: where its value comes from — "model" (read from the elements of the junction),
    "rule" (the template's), "user" (the designer's, «por definir» until given)."""
    key: str
    kind: str                   # "number" | "boolean" | "choice" | "material" | "element" | "text"
    source: str                 # "model" | "rule" | "user"
    name_pt: str
    choices: tuple = ()


@dataclass(frozen=True)
class RuleComponent:
    """A component a detail adds to what the model has (§11): derived from the template's rule, never one the
    designer chose. Its material and its sizes are «por definir» unless a specification gives them: drawn as a
    scheme, never dimensioned."""
    key: str
    name_pt: str
    name_en: str
    note_pt: str = ""


@dataclass(frozen=True)
class DetailTemplate:
    key: str
    code: str                   # its code in the library (DET-ARQ-…); a project's details are numbered apart
    name_pt: str
    name_en: str
    category: str               # DETAIL_CATEGORIES
    description: str
    junctions: tuple            # the junction kinds it documents (core/techdoc/junctions.KINDS)
    section: str                # "horizontal" | "vertical": how it is cut
    when: dict = None           # a condition on the junction's facts (conditions.holds) — None: every one
    params: tuple = ()
    components: tuple = ()      # [RuleComponent]
    scales: tuple = (10, 5)     # its recommended scales (1:n), the first preferred
    requirements: tuple = ()    # what must be decided for it, in words — no figure
    specs: tuple = ()           # specifications it refers to
    articles: tuple = ()        # chapters of the specification book of its works
    discipline: str = "ARQ"
    source: str = ORIGIN
    version: int = 1
    state: str = "por_rever"
    manufacturer: str = ""      # "" generic; a maker's detail names it (§19: generic and makers' kept apart)

    def name(self, lang="pt"):
        return self.name_pt if lang == "pt" else self.name_en


_P_WALL = (Param("wall_layers", "element", "model", "Camadas da parede"),
           Param("wall_thickness", "number", "model", "Espessura da parede"))
_P_FRAME = (Param("frame_material", "material", "model", "Material do caixilho"),
            Param("frame_depth", "number", "user", "Profundidade do perfil (do fabricante)"),
            Param("sealant", "material", "user", "Selagem perimetral"))
_SEAL = RuleComponent("selagem", "Selagem perimetral do caixilho", "Frame perimeter seal",
                      "Tipo e dimensão segundo o sistema de caixilharia escolhido.")
_FIX = RuleComponent("fixacao", "Fixação do aro ao suporte", "Frame fixing",
                     "Tipo, número e afastamento segundo o fabricante do caixilho.")

TEMPLATES = {d.key: d for d in (
    DetailTemplate("composicao_parede", "DET-ARQ-PAR", "Composição da parede", "Wall build-up", "alvenarias",
                   "Corte horizontal da parede com as suas camadas, materiais e espessuras tal como estão no modelo.",
                   ("wall_type",), "horizontal", None, _P_WALL, (), (10, 5),
                   ("Confirmar materiais e espessuras de cada camada.",), (), ("06",)),
    DetailTemplate("janela_ombreira", "DET-ARQ-JAN-O", "Janela — corte pela ombreira", "Window — jamb section",
                   "portas_janelas", "Encontro do caixilho com a parede, em corte horizontal pela ombreira.",
                   ("window_jamb",), "horizontal", None, _P_WALL + _P_FRAME, (_SEAL, _FIX), (5, 10, 2),
                   ("Sistema de caixilharia (perfil do fabricante).", "Posição do caixilho na espessura da parede.",
                    "Remate interior e exterior da ombreira.", "Continuidade do isolamento até ao caixilho."),
                   ("caixilharia",), ("13",)),
    DetailTemplate("janela_verga", "DET-ARQ-JAN-V", "Janela — corte pela verga", "Window — head section",
                   "portas_janelas", "Encontro do caixilho com a parede por cima do vão, em corte vertical.",
                   ("window_head",), "vertical", None, _P_WALL + _P_FRAME,
                   (_SEAL, RuleComponent("verga", "Verga", "Lintel",
                                         "Solução estrutural segundo o projeto de estruturas.")), (5, 10, 2),
                   ("Solução da verga (projeto de estruturas).", "Caixa de estore ou proteção solar, se houver.",
                    "Remate e pingadeira da verga."), ("caixilharia",), ("13",)),
    DetailTemplate("janela_peitoril", "DET-ARQ-JAN-P", "Janela — corte pelo peitoril", "Window — sill section",
                   "portas_janelas", "Encontro do caixilho com a parede por baixo do vão, em corte vertical.",
                   ("window_sill",), "vertical", None, _P_WALL + _P_FRAME + (
                       Param("sill_height", "number", "model", "Altura do peitoril"),
                       Param("sill_material", "material", "user", "Material do peitoril")),
                   (_SEAL, RuleComponent("peitoril", "Peitoril exterior com pingadeira",
                                         "External sill with drip", "Material e pendente por definir."),
                    RuleComponent("drenagem", "Drenagem do caixilho", "Frame drainage",
                                  "Segundo o sistema de caixilharia escolhido.")), (5, 10, 2),
                   ("Material, pendente e balanço do peitoril.", "Estanquidade sob o peitoril.",
                    "Drenagem do caixilho."), ("caixilharia",), ("13",)),
    DetailTemplate("porta_soleira", "DET-ARQ-POR-S", "Porta exterior — soleira", "External door — threshold",
                   "portas_janelas", "Encontro da porta exterior com o pavimento interior e o exterior.",
                   ("door_threshold",), "vertical", None, _P_WALL + _P_FRAME + (
                       Param("threshold_material", "material", "user", "Material da soleira"),),
                   (_SEAL, RuleComponent("soleira", "Soleira", "Threshold", "Material e pendente por definir."),),
                   (5, 10, 2),
                   ("Material da soleira e desnível entre interior e exterior.", "Estanquidade e drenagem.",
                    "Acessibilidade: desnível segundo as regras aplicáveis ao projeto."), ("caixilharia",), ("11", "13")),
    DetailTemplate("parede_pavimento", "DET-ARQ-PAV", "Parede sobre laje — pavimento", "Wall on slab — floor",
                   "pavimentos", "Base da parede sobre a laje, com o pavimento e o rodapé.",
                   ("wall_floor",), "vertical", None, _P_WALL + (
                       Param("slab_thickness", "number", "model", "Espessura da laje"),),
                   (), (10, 5), ("Camadas do pavimento (regularização, assentamento, acabamento).",
                                 "Rodapé.", "Isolamento do pavimento, se houver."), (), ("14",)),
    DetailTemplate("parede_laje_fachada", "DET-ARQ-LAJ", "Topo da laje na fachada", "Slab edge at the façade",
                   "fachadas", "Encontro da parede exterior com a laje de piso, em corte vertical.",
                   ("wall_slab_edge",), "vertical", None, _P_WALL + (
                       Param("slab_thickness", "number", "model", "Espessura da laje"),),
                   (RuleComponent("ponte_termica", "Correção da ponte térmica", "Thermal bridge treatment",
                                  "Solução por definir (isolamento e revestimento do topo da laje)."),),
                   (10, 5), ("Correção da ponte térmica no topo da laje.", "Continuidade do revestimento exterior."),
                   ("isolamento_termico",), ("09",)),
    DetailTemplate("parede_pilar", "DET-ARQ-PIL", "Parede com pilar", "Wall with column", "estruturas",
                   "Encontro da parede com o pilar, em corte horizontal.", ("wall_column",), "horizontal", None,
                   _P_WALL + (Param("column_size", "number", "model", "Secção do pilar"),),
                   (RuleComponent("ligacao", "Ligação parede–pilar", "Wall–column tie",
                                  "Solução por definir (ligação e tratamento da junta)."),),
                   (10, 5), ("Ligação da alvenaria ao pilar.", "Tratamento da ponte térmica, se exterior.",
                             "Revestimento contínuo sobre materiais diferentes."), (), ("05", "06")),
    DetailTemplate("canto_paredes", "DET-ARQ-CAN", "Encontro de paredes", "Walls meeting", "alvenarias",
                   "Encontro de duas paredes (em L, em T ou em cruz), em corte horizontal.",
                   ("wall_wall",), "horizontal", None, _P_WALL, (), (10, 5),
                   ("Travamento entre panos.", "Continuidade do isolamento, se exterior."), (), ("06",)),
    DetailTemplate("platibanda", "DET-ARQ-COB-PL", "Cobertura plana — platibanda", "Flat roof — parapet",
                   "coberturas", "Encontro da cobertura plana com a platibanda, em corte vertical.",
                   ("roof_parapet",), "vertical", None, _P_WALL + (
                       Param("parapet_height", "number", "model", "Altura da platibanda"),
                       Param("membrane", "material", "user", "Sistema de impermeabilização")),
                   (RuleComponent("impermeabilizacao", "Impermeabilização da cobertura", "Roof waterproofing",
                                  "Sistema, camadas e remate segundo a especificação escolhida."),
                    RuleComponent("formacao_pendentes", "Camada de forma (pendentes)", "Screed to falls",
                                  "Pendente e espessura por definir."),
                    RuleComponent("isolamento", "Isolamento térmico da cobertura", "Roof insulation",
                                  "Material e espessura por definir (projeto de comportamento térmico)."),
                    RuleComponent("capeamento", "Capeamento / rufo da platibanda", "Parapet coping",
                                  "Material e pendente por definir.")), (5, 10),
                   ("Sistema de impermeabilização e altura do seu remate (da especificação).",
                    "Formação de pendentes e escoamento.", "Capeamento da platibanda."),
                   ("cobertura_plana_impermeabilizacao",), ("07", "08")),
    DetailTemplate("beirado", "DET-ARQ-COB-BE", "Cobertura inclinada — beirado", "Pitched roof — eaves",
                   "coberturas", "Encontro da cobertura inclinada com a parede exterior, em corte vertical.",
                   ("roof_eaves",), "vertical", None, _P_WALL,
                   (RuleComponent("caleira", "Caleira / remate do beirado", "Gutter / eaves finish",
                                  "Solução por definir."),
                    RuleComponent("subtelha", "Subtelha e ventilação", "Underlay and ventilation",
                                  "Segundo o sistema de cobertura escolhido.")), (10, 5),
                   ("Remate do beirado e escoamento.", "Ventilação da cobertura.", "Isolamento da cobertura."),
                   ("cobertura_telha",), ("07",)),
    DetailTemplate("cobertura_plana_bordo", "DET-ARQ-COB-BO", "Cobertura plana — bordo sem platibanda",
                   "Flat roof — edge without parapet", "coberturas",
                   "Remate do bordo da cobertura plana sobre a parede exterior, em corte vertical.",
                   ("roof_edge",), "vertical", None, _P_WALL + (
                       Param("membrane", "material", "user", "Sistema de impermeabilização"),),
                   (RuleComponent("impermeabilizacao", "Impermeabilização da cobertura", "Roof waterproofing",
                                  "Sistema e remate do bordo segundo a especificação escolhida."),
                    RuleComponent("rufo", "Rufo / remate do bordo com pingadeira", "Edge flashing with drip",
                                  "Material por definir."),
                    RuleComponent("isolamento", "Isolamento térmico da cobertura", "Roof insulation",
                                  "Material e espessura por definir (projeto de comportamento térmico).")), (5, 10),
                   ("Remate da impermeabilização no bordo.", "Escoamento das águas.", "Isolamento da cobertura."),
                   ("cobertura_plana_impermeabilizacao",), ("07", "08")),
    DetailTemplate("parede_terreno", "DET-ARQ-TER", "Parede exterior junto ao terreno", "External wall at ground",
                   "fundacoes", "Base da parede exterior no piso mais baixo, junto ao terreno.",
                   ("wall_ground",), "vertical", None, _P_WALL,
                   (RuleComponent("corte_capilaridade", "Corte de capilaridade / impermeabilização da base",
                                  "Damp-proof course", "Sistema por definir."),
                    RuleComponent("drenagem", "Drenagem periférica", "Perimeter drainage",
                                  "Só se prevista no projeto.")), (10, 5),
                   ("Proteção contra a humidade do terreno.", "Fundação (projeto de estruturas).",
                    "Cota do terreno exterior."), (), ("03", "04", "08")),
    DetailTemplate("zona_humida", "DET-ARQ-IMP-ZH", "Zona húmida — pavimento e paredes", "Wet room — floor and walls",
                   "impermeabilizacoes", "Impermeabilização do pavimento e do remate nas paredes de um compartimento "
                   "húmido.", ("wet_room",), "vertical", None, _P_WALL + (
                       Param("membrane", "material", "user", "Sistema de impermeabilização"),),
                   (RuleComponent("impermeabilizacao", "Impermeabilização sob o revestimento", "Waterproofing under "
                                  "the finish", "Sistema, sobreposições e altura do remate segundo a especificação."),
                    RuleComponent("banda", "Reforço nos cantos e atravessamentos", "Corner and penetration bands",
                                  "Segundo o sistema escolhido.")), (5, 10),
                   ("Sistema de impermeabilização e altura do remate nas paredes (da especificação).",
                    "Tratamento dos ralos e atravessamentos.", "Pendentes para o ralo."),
                   ("impermeabilizacao_zona_humida", "revestimento_ceramico"), ("08", "10")),
    DetailTemplate("base_duche", "DET-ARQ-IMP-DU", "Base de duche com ralo", "Shower tray with drain",
                   "impermeabilizacoes", "Encontro da base de duche com o pavimento, a parede e o ralo.",
                   ("shower_drain",), "vertical", None, _P_WALL,
                   (RuleComponent("ralo", "Ralo e ligação à impermeabilização", "Drain and its flange",
                                  "Ralo do sistema escolhido."),
                    RuleComponent("impermeabilizacao", "Impermeabilização", "Waterproofing",
                                  "Sistema por definir.")), (5, 2),
                   ("Tipo de base (pré-fabricada ou de obra).", "Ralo e ligação à impermeabilização.",
                    "Pendentes."), ("impermeabilizacao_zona_humida",), ("08", "15")),
    DetailTemplate("novo_existente", "DET-REA-NE", "Encontro de elemento novo com existente",
                   "New element meeting an existing one", "reabilitacao",
                   "Ligação entre um elemento novo e um existente.", ("new_existing",), "horizontal", None, _P_WALL,
                   (RuleComponent("ligacao", "Ligação ao existente", "Tie to the existing",
                                  "Solução por definir depois de inspecionar o existente."),),
                   (10, 5), ("Características do elemento existente (por inspecionar).",
                             "Compatibilidade dos materiais.", "Junta entre o novo e o existente."), (), ("02", "06")),
    # (0.705) the finishes AutoFinishing laid: a floor, a wall covering, a false ceiling
    DetailTemplate("pavimento_acabamento", "DET-ARQ-PAV-AC", "Pavimento — camadas e remate na parede",
                   "Floor — layers and edge at the wall", "pavimentos",
                   "Camadas do pavimento sobre a laje e o seu remate junto à parede (rodapé), em corte vertical.",
                   ("floor_finish",), "vertical", None, (
                       Param("floor_finish", "material", "model", "Acabamento do pavimento"),
                       Param("skirting", "material", "model", "Rodapé"),
                       Param("slab_layers", "element", "model", "Camadas da laje")),
                   (RuleComponent("junta_periferica", "Junta periférica do pavimento", "Floor perimeter joint",
                                  "Largura e material por definir (segundo o revestimento escolhido)."),
                    RuleComponent("isolamento_percussao", "Isolamento a sons de percussão", "Impact sound insulation",
                                  "Só se exigido pelo projeto de condicionamento acústico.")), (5, 10),
                   ("Camadas do pavimento: regularização, assentamento e acabamento.",
                    "Junta periférica e rodapé.", "Isolamento acústico, se exigido."), (), ("14",)),
    DetailTemplate("revestimento_parede", "DET-ARQ-REV", "Revestimento de parede — remate superior",
                   "Wall finish — top edge", "revestimentos",
                   "Revestimento da parede (não pintura) e o seu remate superior, em corte vertical.",
                   ("wall_finish",), "vertical", None, _P_WALL + (
                       Param("wall_finish", "material", "model", "Revestimento"),),
                   (RuleComponent("remate_superior", "Remate superior do revestimento", "Top edge trim",
                                  "Perfil ou remate por definir."),
                    RuleComponent("juntas", "Juntas e cantos do revestimento", "Joints and corners",
                                  "Largura e material das juntas por definir.")), (5, 10),
                   ("Suporte e preparação da parede.", "Assentamento e juntas.", "Remate superior e cantos."),
                   (), ("10",)),
    DetailTemplate("teto_falso", "DET-ARQ-TF", "Teto falso — encontro com a parede", "False ceiling — at the wall",
                   "tetos_falsos", "Teto falso suspenso da laje e o seu encontro com a parede, em corte vertical.",
                   ("false_ceiling",), "vertical", None, (
                       Param("system", "material", "model", "Sistema de teto falso"),
                       Param("plenum", "number", "model", "Altura do plenum")),
                   (RuleComponent("suspensao", "Suspensão e estrutura do teto falso", "Hangers and grid",
                                  "Tipo e afastamentos segundo o sistema escolhido."),
                    RuleComponent("perfil_perimetral", "Perfil perimetral junto à parede", "Perimeter trim",
                                  "Segundo o sistema escolhido."),
                    RuleComponent("alcapao", "Alçapão de visita", "Access hatch",
                                  "Só se houver instalações no plenum a visitar.")), (5, 10),
                   ("Sistema de teto falso (do fabricante).", "Altura do plenum e o que passa nele.",
                    "Alçapões de visita, se precisos."), (), ("10",)),
    # (0.708) stairs, guards and ramps — their steps, slope and height as the model has them; what the program does
    #  not choose (finishes, nosings, fixings) a scheme, «por definir»
    DetailTemplate("escada", "DET-ARQ-ESC", "Escada — arranque e degraus", "Stair — foot and steps", "escadas",
                   "Corte vertical pelo eixo do primeiro lanço: o arranque na laje e os primeiros degraus, com o "
                   "espelho, o cobertor e a laje da escada tal como estão no modelo.",
                   ("stair_flight",), "vertical", None, (
                       Param("riser", "number", "model", "Altura do espelho"),
                       Param("going", "number", "model", "Cobertor"),
                       Param("waist", "number", "model", "Espessura da laje da escada"),
                       Param("material", "material", "model", "Material da escada"),
                       Param("tread_finish", "material", "user", "Revestimento dos degraus")),
                   (RuleComponent("revestimento_degraus", "Revestimento dos degraus (cobertor e espelho)",
                                  "Tread and riser finish", "Material, espessura e focinho por definir."),
                    RuleComponent("ligacao_laje", "Arranque da escada na laje", "Stair foot on the slab",
                                  "Solução segundo o projeto de estruturas."),
                    RuleComponent("focinho", "Focinho antiderrapante", "Non-slip nosing",
                                  "Só se exigido pelo revestimento escolhido ou pelas regras aplicáveis ao projeto.")),
                   (20, 10),
                   ("Revestimento do cobertor e do espelho, e o focinho.",
                    "Arranque e chegada da escada (projeto de estruturas).",
                    "Guardas e corrimãos: ver o pormenor da guarda."), ("escadas",), ("05",)),
    # (0.712) the landing and the arrival — the same stair, cut where its flights end
    DetailTemplate("escada_patamar", "DET-ARQ-ESC-PT", "Escada — chegada ao patamar", "Stair — at its landing",
                   "escadas", "Corte vertical pelo eixo do lanço que chega ao patamar: os últimos degraus, o patamar "
                   "e a sua laje tal como estão no modelo (o patamar e os lanços são uma só laje).",
                   ("stair_landing",), "vertical", None, (
                       Param("riser", "number", "model", "Altura do espelho"),
                       Param("going", "number", "model", "Cobertor"),
                       Param("waist", "number", "model", "Espessura da laje da escada"),
                       Param("width", "number", "model", "Profundidade do patamar"),
                       Param("tread_finish", "material", "user", "Revestimento dos degraus e do patamar")),
                   (RuleComponent("revestimento_degraus", "Revestimento dos degraus e do patamar",
                                  "Tread, riser and landing finish", "Material, espessura e focinho por definir."),
                    RuleComponent("focinho", "Focinho antiderrapante", "Non-slip nosing",
                                  "Só se exigido pelo revestimento escolhido ou pelas regras aplicáveis ao projeto.")),
                   (20, 10),
                   ("Revestimento do cobertor, do espelho e do patamar, e o focinho.",
                    "Laje do patamar e dos lanços segundo o projeto de estruturas.",
                    "Profundidade do patamar segundo as regras aplicáveis ao projeto."), ("escadas",), ("05",)),
    DetailTemplate("escada_chegada", "DET-ARQ-ESC-CH", "Escada — chegada ao piso", "Stair — arrival at the floor",
                   "escadas", "Corte vertical pelo eixo do último lanço: os últimos degraus e o apoio da escada na "
                   "laje do piso a que chega, tal como estão no modelo.", ("stair_arrival",), "vertical", None, (
                       Param("riser", "number", "model", "Altura do espelho"),
                       Param("going", "number", "model", "Cobertor"),
                       Param("waist", "number", "model", "Espessura da laje da escada"),
                       Param("slab", "number", "model", "Espessura da laje do piso"),
                       Param("tread_finish", "material", "user", "Revestimento dos degraus")),
                   (RuleComponent("revestimento_degraus", "Revestimento dos degraus (cobertor e espelho)",
                                  "Tread and riser finish", "Material, espessura e focinho por definir."),
                    RuleComponent("apoio_chegada", "Apoio da escada na laje do piso", "Stair top on the floor slab",
                                  "Solução segundo o projeto de estruturas."),
                    RuleComponent("remate_chegada", "Remate do último degrau com o pavimento do piso",
                                  "Last step meeting the floor finish", "Junta e remate por definir.")),
                   (20, 10),
                   ("Revestimento do cobertor e do espelho, e o remate com o pavimento.",
                    "Apoio e ligação à laje (projeto de estruturas).",
                    "Guardas e corrimãos: ver o pormenor da guarda."), ("escadas",), ("05",)),
    DetailTemplate("guarda", "DET-ARQ-GUA", "Guarda — altura e fixação ao suporte", "Guard — height and fixing",
                   "guardas", "Corte vertical transversal à guarda: os seus elementos tal como estão no modelo, a sua "
                   "altura e a fixação ao suporte (laje, escada ou rampa).", ("railing",), "vertical", None, (
                       Param("height", "number", "model", "Altura da guarda"),
                       Param("railing_type", "element", "model", "Tipo de guarda"),
                       Param("fixing", "material", "user", "Fixação ao suporte")),
                   (RuleComponent("fixacao_guarda", "Fixação da guarda ao suporte", "Guard fixing",
                                  "Tipo, número e afastamento segundo o fabricante e o cálculo da guarda."),
                    RuleComponent("remate_base", "Remate da base no revestimento", "Base trim at the finish",
                                  "Segundo o revestimento escolhido.")), (10, 5),
                   ("Altura e aberturas segundo as regras aplicáveis ao projeto.",
                    "Resistência da guarda e da fixação (cálculo ou ensaio).",
                    "Material e acabamento dos seus elementos."), ("guardas",), ("12",)),
    DetailTemplate("rampa", "DET-ARQ-RAM", "Rampa — arranque e revestimento", "Ramp — foot and finish", "rampas",
                   "Corte vertical pelo eixo da rampa: o arranque no pavimento, a inclinação e a laje da rampa tal "
                   "como estão no modelo.", ("ramp",), "vertical", None, (
                       Param("slope", "number", "model", "Inclinação"),
                       Param("thickness", "number", "model", "Espessura da laje da rampa"),
                       Param("ramp_finish", "material", "user", "Revestimento da rampa")),
                   (RuleComponent("revestimento_rampa", "Revestimento antiderrapante da rampa", "Non-slip ramp finish",
                                  "Material e espessura por definir."),
                    RuleComponent("remate_arranque", "Remate no arranque da rampa", "Trim at the ramp's foot",
                                  "Junta com o pavimento por definir."),
                    RuleComponent("drenagem", "Drenagem no pé da rampa", "Drainage at the ramp's foot",
                                  "Só numa rampa exterior, se prevista no projeto.")), (20, 10),
                   ("Inclinação, patamares e largura segundo as regras aplicáveis ao projeto.",
                    "Revestimento antiderrapante.", "Guardas e corrimãos, se exigidos."), ("rampas",), ("05",)),
)}


# ---------------------------------------------------------------- technical specifications (§34)

SPEC_FIELDS = (
    ("work", "Descrição do trabalho"), ("materials", "Materiais"), ("characteristics", "Características técnicas"),
    ("performance", "Requisitos de desempenho"), ("supply", "Condições de fornecimento"),
    ("storage", "Condições de armazenamento"), ("preparation", "Preparação dos suportes"),
    ("method", "Método de execução"), ("equipment", "Equipamentos"), ("tolerances", "Tolerâncias"),
    ("tests", "Ensaios"), ("acceptance", "Critérios de aceitação"), ("measurement", "Regras de medição"),
    ("maintenance", "Requisitos de manutenção"), ("references", "Referências técnicas"))
SPEC_FIELD_NAMES = dict(SPEC_FIELDS)
# the fields only a product, a maker or the designer can give: the program's are always «por definir»
PRODUCT_FIELDS = ("characteristics", "performance", "tolerances", "tests", "acceptance", "references")


@dataclass(frozen=True)
class Spec:
    key: str
    code: str                   # ESP-…
    name: str
    category: str               # a detail category
    chapter: str                # CHAPTERS
    values: tuple = ()          # sorted (field, text) — a field not in it is not defined
    unit: str = ""              # its measurement unit ("m2", "m", "un", "m3")
    level: str = "generica"     # "generica" | "sistema" | "fabricante" | "produto" | "pais" | "empresa" | "projeto"
    material: str = ""          # a catalogue material whose technical sheet completes it (core/finish/material_sheet)
    source: str = ORIGIN
    version: int = 1
    state: str = "por_rever"

    def value(self, key):
        return dict(self.values).get(key, UNDEFINED)


def _spec(key, code, name, category, chapter, unit, material="", **values):
    return Spec(key, code, name, category, chapter, tuple(sorted(values.items())), unit, material=material)


_MEASURE_AREA = "Por área, em m², segundo as regras de medição adotadas no projeto."
_MEASURE_LENGTH = "Por comprimento, em m, segundo as regras de medição adotadas no projeto."
_MEASURE_UNIT = "Por unidade, segundo as regras de medição adotadas no projeto."

SPECS = {s.key: s for s in (
    _spec("alvenaria_blocos", "ESP-ALV-001", "Alvenaria de blocos", "alvenarias", "06", "m2", "bloco",
          work="Execução de paredes em alvenaria de blocos assentes com argamassa, com as espessuras indicadas nas "
               "peças desenhadas.",
          materials="Blocos e argamassa de assentamento conforme a ficha técnica do produto escolhido.",
          preparation="Base de assentamento limpa e nivelada.",
          method="Assentamento por fiadas desencontradas, com juntas preenchidas; travamento nos encontros "
                 "segundo o pormenor respetivo.",
          measurement=_MEASURE_AREA),
    _spec("alvenaria_tijolo", "ESP-ALV-002", "Alvenaria de tijolo", "alvenarias", "06", "m2",
          work="Execução de paredes em alvenaria de tijolo assente com argamassa, com as espessuras indicadas nas "
               "peças desenhadas.",
          materials="Tijolo e argamassa de assentamento conforme a ficha técnica do produto escolhido.",
          method="Assentamento por fiadas desencontradas, com juntas preenchidas.", measurement=_MEASURE_AREA),
    _spec("betao_armado", "ESP-EST-001", "Betão armado", "estruturas", "05", "m3", "concreto",
          work="Elementos de betão armado segundo o projeto de estruturas.",
          materials="Classe do betão, do aço e recobrimentos segundo o projeto de estruturas.",
          method="Segundo o projeto de estruturas e a sua especificação.", measurement="Segundo o projeto de "
          "estruturas."),
    _spec("reboco", "ESP-REV-001", "Reboco", "revestimentos", "10", "m2", "reboco",
          work="Revestimento de paredes com reboco, nas superfícies indicadas no mapa de acabamentos.",
          preparation="Suporte limpo, desempenado e humedecido quando o produto o pedir.",
          measurement=_MEASURE_AREA),
    _spec("gesso_cartonado", "ESP-DIV-001", "Gesso cartonado", "divisorias", "06", "m2", "gesso",
          work="Paredes e revestimentos em placas de gesso cartonado sobre estrutura metálica leve.",
          materials="Placas, perfis, fixações e tratamento de juntas do mesmo sistema.",
          method="Montagem segundo as instruções do fabricante do sistema escolhido.", measurement=_MEASURE_AREA),
    _spec("isolamento_termico", "ESP-ISO-001", "Isolamento térmico", "isolamentos", "09", "m2",
          work="Isolamento térmico nas espessuras e posições indicadas nas peças desenhadas.",
          materials="Material e espessura segundo o projeto de comportamento térmico.",
          measurement=_MEASURE_AREA),
    _spec("etics", "ESP-FAC-001", "Sistema de isolamento térmico pelo exterior (ETICS)", "fachadas", "09", "m2",
          "etics",
          work="Sistema de isolamento térmico pelo exterior aplicado sobre a parede.",
          materials="Todos os componentes do mesmo sistema (cola, isolante, fixações, rede, reboco de "
                    "acabamento), conforme o documento de aplicação do sistema escolhido.",
          method="Segundo o documento de aplicação do sistema escolhido.", measurement=_MEASURE_AREA),
    _spec("lsf", "ESP-IND-001", "Estrutura em Light Steel Frame", "sistemas_industrializados", "05", "m2", "aco",
          work="Paredes com estrutura de perfis de aço leve, segundo o projeto da estrutura.",
          materials="Perfis, ligações e fixações segundo o projeto da estrutura e o sistema escolhido.",
          method="Montagem segundo os desenhos de montagem.", measurement=_MEASURE_AREA),
    _spec("wood_frame", "ESP-IND-002", "Estrutura em Wood Frame", "sistemas_industrializados", "05", "m2",
          "madeira",
          work="Paredes com estrutura de madeira, segundo o projeto da estrutura.",
          materials="Madeira, ligações e tratamento segundo o projeto da estrutura e o sistema escolhido.",
          method="Montagem segundo os desenhos de montagem.", measurement=_MEASURE_AREA),
    _spec("cobertura_plana_impermeabilizacao", "ESP-IMP-001", "Impermeabilização de cobertura plana",
          "impermeabilizacoes", "08", "m2",
          work="Sistema de impermeabilização da cobertura plana, com remates nas platibandas, nos ralos e nos "
               "atravessamentos.",
          materials="Todos os componentes do mesmo sistema, conforme a sua especificação.",
          preparation="Suporte com as pendentes previstas, limpo e seco.",
          method="Segundo a especificação do sistema escolhido.", measurement=_MEASURE_AREA),
    _spec("cobertura_telha", "ESP-COB-001", "Cobertura em telha", "coberturas", "07", "m2", "telha",
          work="Cobertura inclinada revestida a telha, com os remates indicados nos pormenores.",
          materials="Telha e acessórios do mesmo sistema.", method="Segundo as instruções do fabricante da telha.",
          measurement=_MEASURE_AREA),
    _spec("impermeabilizacao_zona_humida", "ESP-IMP-002", "Impermeabilização de zonas húmidas",
          "impermeabilizacoes", "08", "m2",
          work="Impermeabilização sob o revestimento dos pavimentos e das paredes dos compartimentos húmidos, "
               "com reforço nos cantos, nos ralos e nos atravessamentos.",
          materials="Todos os componentes do mesmo sistema, conforme a sua especificação.",
          preparation="Suporte limpo, regular e seco.", method="Segundo a especificação do sistema escolhido.",
          measurement=_MEASURE_AREA),
    _spec("revestimento_ceramico", "ESP-REV-002", "Revestimento cerâmico", "revestimentos", "10", "m2", "azulejo",
          work="Revestimento cerâmico de pavimentos e paredes nos compartimentos indicados no mapa de acabamentos.",
          materials="Peças cerâmicas, cola e argamassa de juntas conforme as fichas técnicas dos produtos "
                    "escolhidos.",
          preparation="Suporte regular, limpo e seco.", method="Assentamento segundo a paginação dos desenhos.",
          measurement=_MEASURE_AREA),
    _spec("caixilharia", "ESP-CAI-001", "Caixilharia exterior", "portas_janelas", "13", "un",
          work="Fornecimento e montagem dos caixilhos exteriores indicados no mapa de vãos.",
          materials="Perfis, vidros, ferragens e vedantes do sistema escolhido.",
          method="Montagem segundo as instruções do fabricante do sistema.", measurement=_MEASURE_UNIT),
    _spec("carpintarias", "ESP-CAR-001", "Portas de madeira", "carpintarias", "11", "un", "madeira",
          work="Fornecimento e montagem das portas indicadas no mapa de vãos.", measurement=_MEASURE_UNIT),
    _spec("serralharias", "ESP-SER-001", "Portas metálicas", "serralharias", "12", "un",
          work="Fornecimento e montagem das portas metálicas indicadas no mapa de vãos.",
          measurement=_MEASURE_UNIT),
    _spec("pintura", "ESP-REV-003", "Pintura", "revestimentos", "10", "m2",
          work="Pintura das superfícies indicadas no mapa de acabamentos.", measurement=_MEASURE_AREA),
    # (0.706) the finishes AutoFinishing lays: one article each kind of work, the products named in the project's
    #  own finishes (the article says which, and where)
    _spec("revestimento_pedra", "ESP-REV-004", "Revestimento de pedra natural", "revestimentos", "10", "m2",
          "pedra",
          work="Revestimento de paredes em pedra natural nos compartimentos indicados no mapa de acabamentos.",
          materials="Pedra, cola ou fixação e juntas conforme as fichas técnicas dos produtos escolhidos.",
          preparation="Suporte regular, limpo e seco.", method="Assentamento segundo a paginação dos desenhos.",
          measurement=_MEASURE_AREA),
    _spec("revestimento_parede", "ESP-REV-005", "Revestimento de paredes (outros acabamentos)", "revestimentos",
          "10", "m2",
          work="Revestimento das paredes com os acabamentos indicados no mapa de acabamentos.",
          materials="Conforme as fichas técnicas dos produtos escolhidos.",
          preparation="Suporte preparado segundo as instruções do fabricante do acabamento.",
          measurement=_MEASURE_AREA),
    _spec("teto_falso", "ESP-TF-001", "Teto falso", "tetos_falsos", "10", "m2", "gesso",
          work="Tetos falsos suspensos nos compartimentos indicados no mapa de acabamentos, com remate perimetral "
               "nas paredes.",
          materials="Placas, perfis, suspensões e acessórios do mesmo sistema.",
          method="Montagem segundo as instruções do fabricante do sistema escolhido; alçapões de visita onde as "
                 "instalações o pedirem.",
          measurement=_MEASURE_AREA),
    _spec("pavimento_ceramico", "ESP-PAV-001", "Pavimento cerâmico", "pavimentos", "14", "m2", "azulejo",
          work="Pavimento cerâmico nos compartimentos indicados no mapa de acabamentos, com juntas periféricas "
               "junto às paredes.",
          materials="Peças cerâmicas, cola e argamassa de juntas conforme as fichas técnicas dos produtos "
                    "escolhidos.",
          preparation="Betonilha regularizada, limpa e seca.", method="Assentamento segundo a paginação dos "
          "desenhos.", measurement=_MEASURE_AREA),
    _spec("pavimento_pedra", "ESP-PAV-002", "Pavimento de pedra natural", "pavimentos", "14", "m2", "pedra",
          work="Pavimento em pedra natural nos compartimentos indicados no mapa de acabamentos.",
          materials="Pedra, argamassa ou cola e juntas conforme as fichas técnicas dos produtos escolhidos.",
          preparation="Betonilha regularizada, limpa e seca.", method="Assentamento segundo a paginação dos "
          "desenhos.", measurement=_MEASURE_AREA),
    _spec("pavimento_madeira", "ESP-PAV-003", "Pavimento em réguas ou placas (madeira e semelhantes)",
          "pavimentos", "14", "m2", "madeira",
          work="Pavimento em réguas ou placas nos compartimentos indicados no mapa de acabamentos, com folga "
               "periférica junto às paredes.",
          materials="Réguas ou placas, base e fixação conforme as fichas técnicas dos produtos escolhidos.",
          preparation="Base regularizada, limpa e seca.", method="Segundo as instruções do fabricante.",
          measurement=_MEASURE_AREA),
    _spec("pavimento", "ESP-PAV-004", "Pavimentos (outros acabamentos)", "pavimentos", "14", "m2",
          work="Pavimentos com os acabamentos indicados no mapa de acabamentos.",
          materials="Conforme as fichas técnicas dos produtos escolhidos.",
          preparation="Base preparada segundo as instruções do fabricante do acabamento.",
          measurement=_MEASURE_AREA),
    _spec("rodape", "ESP-PAV-005", "Rodapés", "pavimentos", "14", "m",
          work="Rodapés nos compartimentos indicados no mapa de acabamentos.",
          materials="Conforme as fichas técnicas dos produtos escolhidos.", measurement=_MEASURE_LENGTH),
    # (0.708) stairs, guards and ramps
    _spec("escadas", "ESP-ESC-001", "Escadas", "escadas", "05", "un",
          work="Execução das escadas indicadas nas peças desenhadas, com os degraus (espelho e cobertor) do modelo.",
          materials="Estrutura segundo o projeto de estruturas ou o sistema escolhido (escadas metálicas ou de "
                    "madeira); revestimento dos degraus conforme as fichas técnicas dos produtos escolhidos.",
          method="Segundo o projeto de estruturas e o pormenor respetivo.", measurement=_MEASURE_UNIT),
    _spec("guardas", "ESP-GUA-001", "Guardas e corrimãos", "guardas", "12", "m",
          work="Fornecimento e montagem das guardas e corrimãos indicados nas peças desenhadas, com a altura do "
               "modelo.",
          materials="Perfis, enchimento, fixações e acabamentos conforme o tipo de guarda e as fichas técnicas dos "
                    "produtos escolhidos.",
          method="Fixação ao suporte segundo o pormenor respetivo e as instruções do fabricante.",
          measurement=_MEASURE_LENGTH),
    _spec("rampas", "ESP-RAM-001", "Rampas", "rampas", "05", "m2",
          work="Execução das rampas indicadas nas peças desenhadas, com a inclinação do modelo.",
          materials="Laje da rampa segundo o projeto de estruturas; revestimento antiderrapante conforme as fichas "
                    "técnicas dos produtos escolhidos.",
          method="Segundo o projeto de estruturas e o pormenor respetivo.", measurement=_MEASURE_AREA),
)}
# (0.706) the article of a finish AutoFinishing laid: (role, its family) → SPECS' key; a finish's own key first
FINISH_SPECS = {"pintura_branca": "pintura", "reboco_pintado": "reboco", "etics": "etics",
                "gesso_cartonado": "gesso_cartonado"}
FINISH_GROUP_SPECS = {("floor", "ceramico"): "pavimento_ceramico", ("floor", "pedra"): "pavimento_pedra",
                      ("floor", "madeira"): "pavimento_madeira", ("floor", ""): "pavimento",
                      ("wall", "ceramico"): "revestimento_ceramico", ("wall", "pedra"): "revestimento_pedra",
                      ("wall", ""): "revestimento_parede", ("skirting", ""): "rodape",
                      ("false_ceiling", ""): "teto_falso"}


def finish_spec(role, finish, group):
    """(0.706) The specification of a finish of the model: by its role (floor, skirting, false_ceiling — the walls'
    roles are one), its key, its family."""
    role = role if role in ("floor", "skirting", "false_ceiling") else "wall"
    if role == "wall" and finish in FINISH_SPECS:
        return FINISH_SPECS[finish]
    return FINISH_GROUP_SPECS.get((role, group)) or FINISH_GROUP_SPECS[(role, "")]


def details_of_spec(spec, template):
    """(0.706) Whether a detail of this template documents the work of this specification: it names it, or (naming
    none) it is of the same category and chapter."""
    if spec.key in template.specs:
        return True
    return not template.specs and spec.category == template.category and spec.chapter in template.articles


# ---------------------------------------------------------------- clauses (§43) of the written documents

@dataclass(frozen=True)
class Clause:
    key: str
    document: str               # "memoria_descritiva" | "memoria_justificativa" | "caderno"
    section: str                # its section's key in the document (texts.MEMORIA_SECTIONS…)
    text: str                   # with {fields} (conditions.fill)
    when: dict = None           # put in when this holds…
    unless: dict = None         # …and this does not
    order: int = 0
    kind: str = "descricao"     # "descricao" (from the model) | "justificacao" (the designer's: never written for him)
    source: str = ORIGIN
    version: int = 1
    state: str = "por_rever"
    needs: tuple = ()           # clauses it goes with (put in only when they are)


def _c(key, section, text, when=None, unless=None, order=0, document="memoria_descritiva", needs=()):
    return Clause(key, document, section, text, when, unless, order, needs=needs)


def _f(fact, op="true", value=None):
    out = {"fact": fact, "op": op}
    if value is not None:
        out["value"] = value
    return out


CLAUSES = {c.key: c for c in (
    _c("id_nome", "identificacao", "O presente documento refere-se ao projeto «{projeto.nome}».", order=1),
    _c("id_tipologia", "identificacao", "Trata-se de um edifício destinado a {edificio.uso}.",
       when=_f("edificio.uso", "known"), order=2),
    _c("id_fase", "identificacao", "Fase do projeto: {projeto.fase}.", order=3),
    _c("req", "requerente", "Requerente: {projeto.cliente}.", order=1),
    _c("loc", "localizacao", "O terreno situa-se em {projeto.local}.", order=1),
    _c("loc_pais", "localizacao", "País: {projeto.pais}.", when=_f("projeto.pais", "known"), order=2),
    _c("terreno_area", "terreno", "O terreno tem a área de {terreno.area} m².", when=_f("terreno.area", "known"),
       order=1),
    _c("terreno_falta", "terreno", "A caracterização do terreno (topografia, natureza do solo, acessos) não "
       "está no modelo.", when=_f("terreno.area", "unknown"), order=2),
    _c("urb_pdm", "urbanismo", "Enquadramento no plano municipal: {lote.pdm}.", when=_f("lote.pdm", "known"),
       order=1),
    _c("urb_indices", "urbanismo", "Área de implantação: {area.implantacao} m²; área bruta de construção: "
       "{area.construcao} m².", order=2),
    _c("prog_rooms", "programa", "O programa compreende {rooms.count} compartimentos, com a área útil total de "
       "{rooms.area} m².", when=_f("rooms.count", "gt", 0), order=1),
    _c("prog_none", "programa", "O modelo não tem compartimentos definidos: o programa funcional fica por "
       "descrever.", when=_f("rooms.count", "le", 0), order=2),
    _c("pisos", "pisos", "O edifício desenvolve-se em {building.storeys} piso(s): {building.storey_names}.",
       when=_f("building.storeys", "gt", 0), order=1),
    _c("circ_vertical_escada", "circulacao", "A circulação vertical faz-se por {stairs.count} escada(s).",
       when=_f("stairs.count", "gt", 0), order=1),
    _c("circ_elevador", "circulacao", "O edifício dispõe de {elevators.count} elevador(es).",
       when=_f("elevators.count", "gt", 0), order=2),
    _c("est_modelo", "estrutura", "O modelo tem {structure.columns} pilar(es), {structure.beams} viga(s) e "
       "{structure.slabs} laje(s).", when=_f("structure.any"), order=1),
    _c("est_proposta", "estrutura", "A estrutura representada é uma proposta conceptual, a desenvolver e "
       "dimensionar no projeto de estruturas.", when=_f("structure.conceptual"), order=2),
    _c("est_falta", "estrutura", "A solução estrutural não está definida no modelo: remete-se para o projeto de "
       "estruturas.", when=_f("structure.any", "false"), order=3),
    _c("sist_paredes", "sistemas", "Sistemas construtivos de paredes presentes no modelo: {walls.systems}.",
       when=_f("walls.count", "gt", 0), order=1),
    _c("sist_industrializado", "sistemas", "O projeto recorre a sistemas de construção industrializada "
       "({walls.industrial}).", when=_f("walls.industrial", "known"), order=2),
    _c("par_ext", "paredes", "Paredes exteriores: {walls.exterior}.", when=_f("walls.exterior", "known"), order=1),
    _c("par_int", "paredes", "Paredes interiores: {walls.interior}.", when=_f("walls.interior", "known"), order=2),
    _c("cob_plana", "coberturas", "Cobertura plana ({roof.flat_area} m²).", when=_f("roof.flat"), order=1),
    _c("cob_inclinada", "coberturas", "Cobertura inclinada ({roof.pitched_area} m²).", when=_f("roof.pitched"),
       order=2),
    _c("cob_falta", "coberturas", "O modelo não tem cobertura definida.",
       when={"all": [_f("roof.flat", "false"), _f("roof.pitched", "false")]}, order=3),
    _c("pav", "pavimentos", "Revestimentos de pavimento previstos: {finish.floors}.", when=_f("finish.floors",
                                                                                              "known"), order=1),
    _c("pav_falta", "pavimentos", "Os revestimentos de pavimento não estão definidos no modelo.",
       when=_f("finish.floors", "unknown"), order=2),
    _c("rev", "revestimentos", "Revestimentos de parede previstos: {finish.walls}.", when=_f("finish.walls",
                                                                                             "known"), order=1),
    _c("rev_falta", "revestimentos", "Os revestimentos de parede não estão definidos no modelo.",
       when=_f("finish.walls", "unknown"), order=2),
    _c("vaos_janelas", "vaos", "O edifício tem {windows.count} janela(s) — {windows.systems}.",
       when=_f("windows.count", "gt", 0), order=1),
    _c("vaos_portas", "vaos", "Tem {doors.count} porta(s), das quais {doors.exterior} exterior(es).",
       when=_f("doors.count", "gt", 0), order=2),
    _c("inst_agua", "instalacoes", "O modelo inclui rede de abastecimento de água ({water.pipes} troços).",
       when=_f("water.pipes", "gt", 0), order=1),
    _c("inst_esgotos", "instalacoes", "O modelo inclui rede de drenagem de águas residuais ({drain.pipes} troços).",
       when=_f("drain.pipes", "gt", 0), order=2),
    _c("inst_eletrica", "instalacoes", "O modelo inclui instalação elétrica ({electrical.count} elementos).",
       when=_f("electrical.count", "gt", 0), order=3),
    _c("inst_especialidades", "instalacoes", "As instalações técnicas são objeto dos respetivos projetos de "
       "especialidade.", order=4),
    _c("ext", "exteriores", "Espaços exteriores: {rooms.exterior}.", when=_f("rooms.exterior", "known"), order=1),
    _c("seg_verificador", "seguranca", "Verificação de regras feita no Verificador do programa: {check.summary}.",
       when=_f("check.summary", "known"), order=1),
)}


# the sections of the descriptive report (§32), in order: (key, Portuguese, English, written by the designer only)
MEMORIA_SECTIONS = (
    ("identificacao", "Identificação do projeto", "Project identification", False),
    ("requerente", "Identificação do requerente", "Applicant", False),
    ("localizacao", "Localização", "Location", False),
    ("terreno", "Caracterização do terreno", "The site", False),
    ("urbanismo", "Enquadramento urbanístico", "Planning context", False),
    ("objetivos", "Objetivos da intervenção", "Aims of the intervention", True),
    ("programa", "Programa funcional", "Functional programme", False),
    ("organizacao", "Organização arquitetónica", "Architectural organisation", True),
    ("pisos", "Descrição dos pisos", "The storeys", False),
    ("circulacao", "Circulação e acessibilidade", "Circulation and accessibility", False),
    ("estrutura", "Solução estrutural", "Structure", False),
    ("sistemas", "Sistemas construtivos", "Construction systems", False),
    ("paredes", "Paredes exteriores e interiores", "External and internal walls", False),
    ("coberturas", "Coberturas", "Roofs", False),
    ("pavimentos", "Pavimentos", "Floors", False),
    ("revestimentos", "Revestimentos", "Finishes", False),
    ("vaos", "Portas e janelas", "Doors and windows", False),
    ("instalacoes", "Instalações técnicas", "Building services", False),
    ("exteriores", "Espaços exteriores", "Outdoor spaces", False),
    ("ambiente", "Estratégias ambientais", "Environmental strategies", True),
    ("seguranca", "Medidas de segurança", "Safety", False),
    ("final", "Considerações finais", "Final remarks", True),
)


# ---------------------------------------------------------------- the architect's library, over the program's

class KnowledgeError(ValueError):
    def __init__(self, errors):
        super().__init__("\n".join(errors))
        self.errors = list(errors)


def path():
    from ..automation import library
    return os.path.join(library.folder(), SUBFOLDER, FILE)


def _read_file(where):
    try:
        with open(where, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _spec_from(item, errors, where):
    if not isinstance(item, dict) or not item.get("chave") or not item.get("nome"):
        errors.append("{}: uma especificação precisa de «chave» e «nome»".format(where))
        return None
    values = {}
    for key, _name in SPEC_FIELDS:
        text = item.get(key) or item.get(_PT_SPEC.get(key, key))
        if text:
            if not isinstance(text, str) or len(text) > 4000:
                errors.append("{}: «{}» deve ser um texto (até 4000 carateres)".format(where, key))
                continue
            values[key] = text.strip()
    state = item.get("estado", "por_rever")
    if state not in ENTRY_STATES:
        errors.append("{}: estado «{}» desconhecido".format(where, state))
        state = "por_rever"
    level = item.get("nivel", "empresa")
    return Spec(str(item["chave"]), str(item.get("codigo") or ""), str(item["nome"]),
                str(item.get("categoria") or "revestimentos"), str(item.get("capitulo") or "21"),
                tuple(sorted(values.items())), str(item.get("unidade") or ""), level,
                str(item.get("material") or ""), str(item.get("fonte") or "Projetista"),
                int(item.get("versao") or 1), state)


_PT_SPEC = {"work": "trabalho", "materials": "materiais", "characteristics": "caracteristicas",
            "performance": "desempenho", "supply": "fornecimento", "storage": "armazenamento",
            "preparation": "preparacao", "method": "execucao", "equipment": "equipamentos",
            "tolerances": "tolerancias", "tests": "ensaios", "acceptance": "aceitacao", "measurement": "medicao",
            "maintenance": "manutencao", "references": "referencias"}


def _clause_from(item, errors, where):
    if not isinstance(item, dict) or not item.get("chave") or not item.get("texto"):
        errors.append("{}: uma cláusula precisa de «chave» e «texto»".format(where))
        return None
    document = item.get("documento", "memoria_descritiva")
    section = item.get("seccao", "final")
    if document == "memoria_descritiva" and section not in {s[0] for s in MEMORIA_SECTIONS}:
        errors.append("{}: secção «{}» desconhecida".format(where, section))
        return None
    problems = cond.check(item.get("quando")) + cond.check(item.get("exceto"))
    if problems:
        errors += ["{}: {}".format(where, p) for p in problems]
        return None
    text = str(item["texto"])
    if len(text) > 4000:
        errors.append("{}: texto longo demais".format(where))
        return None
    return Clause(str(item["chave"]), document, section, text, item.get("quando"), item.get("exceto"),
                  int(item.get("ordem") or 50), "descricao", str(item.get("fonte") or "Projetista"),
                  int(item.get("versao") or 1), item.get("estado", "por_rever")
                  if item.get("estado") in ENTRY_STATES else "por_rever")


def parse(data):
    """(specs {key: Spec}, clauses {key: Clause}) of an architect's file, checked: raises KnowledgeError with every
    problem. Nothing in it runs: its conditions are data (conditions.check), its fields names."""
    if not isinstance(data, dict) or (data.get("formato") or data.get("format")) != FORMAT:
        raise KnowledgeError(["não é um ficheiro «{}»".format(FORMAT)])
    errors, specs, clauses = [], {}, {}
    for k, item in enumerate(data.get("especificacoes") or ()):
        spec = _spec_from(item, errors, "especificacoes[{}]".format(k))
        if spec is not None:
            specs[spec.key] = spec
    for k, item in enumerate(data.get("clausulas") or ()):
        clause = _clause_from(item, errors, "clausulas[{}]".format(k))
        if clause is not None:
            clauses[clause.key] = clause
    if errors:
        raise KnowledgeError(errors)
    return specs, clauses


def to_file(specs=(), clauses=()):
    """An architect's file of these specifications and clauses (to export, or as a form to fill in)."""
    out = {"formato": FORMAT, "versao": VERSION, "especificacoes": [], "clausulas": []}
    for s in specs:
        item = {"chave": s.key, "codigo": s.code, "nome": s.name, "categoria": s.category, "capitulo": s.chapter,
                "unidade": s.unit, "nivel": s.level, "material": s.material, "fonte": s.source,
                "versao": s.version, "estado": s.state}
        for key, _n in SPEC_FIELDS:
            item[_PT_SPEC[key]] = s.value(key)
        out["especificacoes"].append(item)
    for c in clauses:
        out["clausulas"].append({"chave": c.key, "documento": c.document, "seccao": c.section, "texto": c.text,
                                 "quando": copy.deepcopy(c.when), "exceto": copy.deepcopy(c.unless),
                                 "ordem": c.order, "fonte": c.source, "versao": c.version, "estado": c.state})
    return out


@dataclass
class Library:
    """What the automations read: the program's entries with the architect's over them."""
    systems: dict = field(default_factory=lambda: dict(SYSTEMS))
    templates: dict = field(default_factory=lambda: dict(TEMPLATES))
    specs: dict = field(default_factory=lambda: dict(SPECS))
    clauses: dict = field(default_factory=lambda: dict(CLAUSES))
    own: int = 0                # how many entries came from the architect's file
    problems: list = field(default_factory=list)


def load(where=None):
    """The library: the program's, and the architect's file (if it is there and can be read) over it. A file that
    cannot be read is said in `problems`, never half taken."""
    lib = Library()
    where = where or path()
    if not os.path.isfile(where):
        return lib
    data = _read_file(where)
    try:
        specs, clauses = parse(data)
    except KnowledgeError as e:
        lib.problems = e.errors
        return lib
    lib.specs.update(specs)
    lib.clauses.update(clauses)
    lib.own = len(specs) + len(clauses)
    return lib


def import_file(source):
    """An architect's file checked and copied to the suite's (over the one there). Returns how many entries."""
    data = _read_file(source)
    specs, clauses = parse(data)
    target = path()
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    return len(specs) + len(clauses)


def export_file(target, lib=None):
    lib = lib or load()
    with open(target, "w", encoding="utf-8") as f:
        json.dump(to_file(lib.specs.values(), lib.clauses.values()), f, ensure_ascii=False, indent=1)
