"""(0.674) The program's own automations (docs/ARQSYNTH_AUTOMATION_ROADMAP.md §3): flows made only of commands that
exist, there from the first day, in every project. They are not files: they cannot be changed or deleted — the
library duplicates one into the user's own to change it.

What a phase of the project wants (which rows of dimensions, the sheets' paper) is not written here: each reads it
from the documentation profile in use ({"$profile": …}), with the value that was the program's until now as its
default."""

import copy

from . import flow as flows

_SCOPE = {"type": "string", "enum": ["all", "storey"], "default": "all",
          "title": ("Onde", "Where"),
          "labels": {"all": ("Todos os pisos", "Every storey"), "storey": ("O piso ativo", "The active storey")}}
_ALL = {"input": "scope", "op": "eq", "value": "all"}
_ONE = {"input": "scope", "op": "eq", "value": "storey"}
_ACTIVE = [{"$context": "storey"}]
_EXTERIOR = {"rows": {"$profile": "dimensions.rows", "default": ["openings", "walls", "corners", "overall"]},
             "openings": {"$profile": "dimensions.openings", "default": "jambs"},
             "preference": {"$profile": "dimensions.preference", "default": "faces"}}
_INTERIOR = {"preference": {"$profile": "dimensions.preference", "default": "faces"}}
_SHEETS = {"paper": {"$profile": "sheet.paper", "default": "A3"},
           "template": {"$profile": "sheet.template", "default": "full"},
           "elevations": {"$profile": "sheet.elevations", "default": False},
           "sections": {"$profile": "sheet.sections", "default": False}}


# (0.677) AutoFurnishing: on what is selected (a room, or a piece standing in one), the active storey, or everything
_WHERE = {"type": "string", "enum": ["storey", "selection", "all"], "default": "storey",
          "title": ("Onde", "Where"),
          "labels": {"storey": ("O piso ativo", "The active storey"),
                     "selection": ("O ambiente selecionado", "The selected room"),
                     "all": ("Todos os pisos", "Every storey")}}
_WHO = {"type": "string", "enum": ["adulto", "confortavel", "cadeira_rodas"], "default": "adulto",
        "title": ("Passagens para", "Ways for"),
        "labels": {"adulto": ("Uma pessoa (0,60 m)", "One person (0.60 m)"),
                   "confortavel": ("Passagem folgada (0,80 m)", "A comfortable way (0.80 m)"),
                   "cadeira_rodas": ("Cadeira de rodas (0,90 m e rotação de 1,50 m)",
                                     "A wheelchair (0.90 m and a 1.50 m turn)")}}
_AIM = {"type": "string", "enum": ["balanced", "circulation", "free"], "default": "balanced",
        "title": ("Preferir", "Prefer"),
        "labels": {"balanced": ("Equilíbrio", "Balance"),
                   "circulation": ("Circulação mais larga", "Wider ways"),
                   "free": ("Mais área livre (só o essencial)", "More free floor (the essential only)")}}
_BATH = {"type": "string", "enum": ["auto", "banheira", "duche"], "default": "auto",
         "title": ("Banho", "Bathing"),
         "labels": {"auto": ("Banheira se couber, senão duche", "A bath if it fits, else a shower"),
                    "banheira": ("Só banheira", "A bath only"),
                    "duche": ("Só base de duche", "A shower only")}}
_UPPER = {"type": "boolean", "default": True, "title": ("Móveis superiores", "Wall units")}
# (0.681) which of a room's arrangements: not a field of the panel (left on «next» it would change the rooms at every
# run) — the panel's arrows under the result ask for it, one room at a time
_ALT = {"type": "string", "enum": ["keep", "best", "next", "previous"], "default": "keep", "hidden": True,
        "title": ("Alternativa", "Alternative"),
        "labels": {"keep": ("A escolhida (ou a melhor)", "The one chosen (or the best)"),
                   "best": ("A melhor", "The best"), "next": ("A seguinte", "The next"),
                   "previous": ("A anterior", "The previous")}}
_BEDROOM = {"type": "string", "enum": ["auto", "casal", "individual"], "default": "auto",
            "title": ("Quartos", "Bedrooms"),
            "labels": {"auto": ("Pelo nome e pela área", "By name and area"),
                       "casal": ("Todos de casal", "All double"),
                       "individual": ("Todos individuais", "All single")}}

# (0.684) AutoFinishing: the inputs of its automations
_FIN_WALLS = {"type": "string", "enum": ["profile", "height", "ceiling", "wet"], "default": "profile",
              "title": ("Paredes", "Walls"),
              "labels": {"profile": ("Como o perfil diz", "As the profile says"),
                         "height": ("Revestidas até uma altura", "Finished up to a height"),
                         "ceiling": ("Revestidas até ao teto", "Finished to the ceiling"),
                         "wet": ("Só nas zonas húmidas", "In the wet zones only")}}
_FIN_HEIGHT = {"type": "number", "default": 2.10, "minimum": 0.3, "maximum": 6.0,
               "title": ("Altura (m)", "Height (m)"),
               "help": ("Altura do revestimento das paredes, quando revestidas até uma altura",
                        "Height of the walls' finish, when finished up to a height")}
_FIN_PROFILE = {"type": "string", "default": "", "maxLength": 60,
                "title": ("Perfil", "Profile"),
                "help": ("Vazio: cada compartimento com o perfil da sua função. Uma chave (por exemplo "
                         "«is_residencial», ou a de um perfil seu): esse perfil nos compartimentos escolhidos, que o "
                         "guardam. «none»: de volta ao da função.",
                         "Empty: each room with its use's profile. A key (for instance «is_residencial», or one of "
                         "your own): that profile in the rooms chosen, which keep it. «none»: back to the use's.")}
_FIN_BEHIND = {"type": "boolean", "default": False,
               "title": ("Atrás dos móveis", "Behind units"),
               "help": ("Revestir também por trás dos móveis encastrados e do frigorífico",
                        "Finish behind the fitted units and the fridge too")}
# (0.697) the false ceiling of «Aplicar acabamentos»
_FIN_FALSE = {"type": "string",
              "enum": ["profile", "none", "teto_gesso", "teto_hidrofugo", "teto_modular_60"],
              "default": "profile", "title": ("Teto falso", "False ceiling"),
              "labels": {"profile": ("Como o perfil diz", "As the profile says"),
                         "none": ("Sem teto falso", "No false ceiling"),
                         "teto_gesso": ("Gesso cartonado contínuo", "Continuous plasterboard"),
                         "teto_hidrofugo": ("Gesso cartonado hidrófugo contínuo",
                                             "Continuous moisture-resistant plasterboard"),
                         "teto_modular_60": ("Modular 60 × 60", "Modular 60 × 60")}}
_FIN_FALSE_HEIGHT = {"type": "number", "default": 0.0, "minimum": 0.0, "maximum": 6.0,
                     "title": ("Altura do teto (m)", "Ceiling height (m)"),
                     "help": ("Altura do teto falso acabado acima do pavimento; 0 = a do perfil (2,50 m se não "
                              "disser). Os conflitos com vigas, condutas, vãos e luminárias são ditos, não "
                              "resolvidos.",
                              "Height of the finished false ceiling over the floor; 0 = the profile's (2.50 m if it "
                              "does not say). Conflicts with beams, ducts, openings and lights are said, not "
                              "solved.")}
# (0.698) where the tiles start
_FIN_LAYOUT = {"type": "string",
               "enum": ["profile", "continuidade", "desperdicio", "cortes", "simetrica", "porta", "equipamento",
                        "visual"],
               "default": "profile", "title": ("Paginação", "Tile layout"),
               "labels": {"profile": ("Como o perfil diz", "As the profile says"),
                          "continuidade": ("Continuidade entre compartimentos", "Continuity between rooms"),
                          "desperdicio": ("Menor desperdício", "Least waste"),
                          "cortes": ("Menor número de cortes", "Fewest cuts"),
                          "simetrica": ("Simétrica", "Symmetric"),
                          "porta": ("Alinhada com as portas", "Aligned with the doors"),
                          "equipamento": ("Alinhada com o equipamento", "Aligned with the equipment"),
                          "visual": ("Melhor composição visual", "Best visual composition")},
               "help": ("Onde começam as peças do pavimento e das paredes. Nunca com cortes mais estreitos do que "
                        "o mínimo do acabamento, quando há uma maneira.",
                        "Where the pieces of the floor and the walls start. Never with cuts narrower than the "
                        "finish's minimum, when there is a way.")}
# (0.696) «Substituir materiais»
_SWAP_OLD = {"type": "string", "default": "", "maxLength": 120, "title": ("Material a substituir", "Material to replace"),
             "help": ("O nome ou a chave de um material do projeto (por exemplo «Pintura branca»).",
                      "The name or key of a material of the project (for instance «White paint»).")}
_SWAP_NEW = {"type": "string", "default": "", "maxLength": 120, "title": ("Substituir por", "Replace by"),
             "help": ("O material que fica no lugar dele — por exemplo o produto escolhido, com a sua ficha técnica.",
                      "The material that takes its place — the product chosen, for instance, with its technical "
                      "sheet.")}
_SWAP_WHERE = {"type": "string", "enum": ["all", "finishes", "selection"], "default": "all",
               "title": ("Onde", "Where"),
               "labels": {"all": ("Em todo o projeto", "In the whole project"),
                          "finishes": ("Só nos revestimentos", "In the finishes only"),
                          "selection": ("Nos compartimentos selecionados", "In the selected rooms")}}
_FIN_ABOUT = (" Os valores são predefinições do projeto, não exigências legais nem garantia de desempenho.",
              " The values are the project's defaults, not legal requirements nor a guarantee of performance.")

# (0.691) AutoStructure: the inputs of its automations
_ST_INTENT = {"type": "string", "enum": ["", "robustez", "custo", "equilibrio", "grandes_vaos", "desempenho",
                                         "flexibilidade", "sustentabilidade"], "default": "",
              "title": ("Objetivo", "Intent"),
              "labels": {"": ("O do projeto", "The project's"),
                         "robustez": ("Robustez e facilidade de execução", "Robustness and ease of building"),
                         "custo": ("Menor custo global", "Lowest overall cost"),
                         "equilibrio": ("Melhor relação custo-benefício", "Best value"),
                         "grandes_vaos": ("Grandes vãos", "Long spans"),
                         "desempenho": ("Elevado desempenho estrutural", "High structural performance"),
                         "flexibilidade": ("Flexibilidade arquitectónica", "Architectural flexibility"),
                         "sustentabilidade": ("Sustentabilidade", "Sustainability")}}
_ST_CONTEXT = {"type": "string", "enum": ["", "limitado", "convencional", "fiscalizado", "industrializado"],
               "default": "", "title": ("Contexto de construção", "Building context"),
               "labels": {"": ("O do projeto", "The project's"),
                          "limitado": ("Materiais com controlo limitado", "Materials with limited control"),
                          "convencional": ("Construção convencional", "Conventional construction"),
                          "fiscalizado": ("Fiscalização rigorosa", "Strict supervision"),
                          "industrializado": ("Construção industrializada", "Industrialised construction")}}
_ST_SPAN = {"type": "number", "default": 0.0, "minimum": 0.0, "maximum": 12.0,
            "title": ("Vão máximo (m)", "Span (m)"),
            "help": ("Distância máxima entre apoios. 0: a do objetivo, limitada pelo contexto. Entre 2 e 12 m.",
                     "The most between supports. 0: the intent's, kept under the context's. From 2 to 12 m.")}
_ST_COLUMN = {"type": "string", "default": "", "maxLength": 60, "title": ("Pilar (tipo)", "Column (type)"),
              "help": ("Chave de um tipo de pilar do catálogo ou do projeto (por exemplo «pilar_30»). Vazio: o do "
                       "projeto (de início, 20×50).",
                       "Key of a column type of the catalogue or of the project (for instance «pilar_30»). Empty: "
                       "the project's (20×50 to start with).")}
_ST_BEAM = {"type": "string", "default": "", "maxLength": 60, "title": ("Viga (tipo)", "Beam (type)"),
            "help": ("Chave de um tipo de viga do catálogo ou do projeto (por exemplo «viga_20x40»). Vazio: o do "
                     "projeto (de início, 20×50).",
                     "Key of a beam type of the catalogue or of the project (for instance «viga_20x40»). Empty: the "
                     "project's (20×50 to start with).")}
_ST_SLAB = {"type": "string", "default": "", "maxLength": 60, "title": ("Laje (tipo)", "Slab (type)"),
            "help": ("Chave de um tipo de laje do catálogo ou do projeto (por exemplo «laje_12»). Vazio: o do "
                     "projeto (de início, 15 cm). A espessura é a do tipo: não é um dimensionamento.",
                     "Key of a slab type of the catalogue or of the project (for instance «laje_12»). Empty: the "
                     "project's (15 cm to start with). Its thickness is the type's: not a design.")}
_ST_SLABS = {"type": "string", "enum": ["", "all", "floors", "none"], "default": "",
             "title": ("Lajes a fazer", "Slabs to make"),
             "labels": {"": ("As do projeto", "The project's"),
                        "all": ("Todas (pisos e cobertura)", "All (floors and roof)"),
                        "floors": ("Só as de piso", "The floors' only"),
                        "none": ("Nenhuma", "None")}}
_ST_INPUTS = {"intent": _ST_INTENT, "context": _ST_CONTEXT, "span": _ST_SPAN, "column": _ST_COLUMN,
              "beam": _ST_BEAM, "slab": _ST_SLAB, "slabs": _ST_SLABS}
_ST_PARAMS = {"intent": {"$input": "intent"}, "context": {"$input": "context"}, "span": {"$input": "span"},
              "column": {"$input": "column"}, "beam": {"$input": "beam"}, "slab": {"$input": "slab"},
              "slabs": {"$input": "slabs"}}
_ST_ZONE = {"type": "string", "enum": ["forbidden", "allowed", "auto"], "default": "forbidden",
            "title": ("Zona", "Zone"),
            "labels": {"forbidden": ("Fechar a pilares soltos", "Close to free columns"),
                       "allowed": ("Abrir a pilares soltos", "Open to free columns"),
                       "auto": ("Voltar à regra da função", "Back to the use's rule")}}
_ST_ABOUT = (" É uma proposta conceptual: nada é dimensionado nem verificado, e não substitui o projeto de "
             "estruturas do engenheiro.",
             " It is a conceptual proposal: nothing is sized or verified, and it does not replace the engineer's "
             "structural design.")


# (0.701) «Documentação Técnica»: the documentation's phase, profile and how the storeys are described
_TD_PHASE = {"type": "string", "enum": ["estudo_previo", "anteprojeto", "licenciamento", "execucao", "fabrico",
                                        "manutencao"], "default": "licenciamento", "title": ("Fase", "Phase"),
             "labels": {"estudo_previo": ("Estudo prévio", "Preliminary study"),
                        "anteprojeto": ("Anteprojeto", "Outline design"),
                        "licenciamento": ("Licenciamento", "Planning application"),
                        "execucao": ("Projeto de execução", "Construction design"),
                        "fabrico": ("Fabrico e montagem", "Fabrication and assembly"),
                        "manutencao": ("Construção e manutenção", "Construction and maintenance")}}
_TD_PROFILE = {"type": "string", "enum": ["economica", "convencional", "elevada", "pouco_especializada",
                                          "industrializada", "reabilitacao", "concurso", "personalizado"],
               "default": "convencional", "title": ("Perfil", "Profile"),
               "labels": {"economica": ("Económica e objetiva", "Economical"),
                          "convencional": ("Convencional", "Conventional"),
                          "elevada": ("Elevada qualidade técnica", "High technical quality"),
                          "pouco_especializada": ("Mão-de-obra pouco especializada", "Less skilled labour"),
                          "industrializada": ("Construção industrializada", "Industrialised"),
                          "reabilitacao": ("Reabilitação", "Refurbishment"),
                          "concurso": ("Concursos e contratação", "Tenders"),
                          "personalizado": ("Personalizado", "Custom")}}
_TD_LEVEL = {"type": "string", "enum": ["resumida", "convencional", "detalhada"], "default": "convencional",
             "title": ("Descrição dos pisos", "Storeys described"),
             "labels": {"resumida": ("Resumida", "Summary"), "convencional": ("Convencional", "Conventional"),
                        "detalhada": ("Detalhada (quadro de áreas)", "Detailed (table of areas)")}}
_TD_SECTION = {"type": "string", "enum": ["objetivos", "organizacao", "ambiente", "final", "programa", "pisos",
                                          "sistemas", "paredes", "coberturas", "seguranca"], "default": "objetivos",
               "title": ("Secção", "Section"),
               "labels": {"objetivos": ("6. Objetivos da intervenção", "6. Aims"),
                          "organizacao": ("8. Organização arquitetónica", "8. Architectural organisation"),
                          "ambiente": ("20. Estratégias ambientais", "20. Environmental strategies"),
                          "final": ("22. Considerações finais", "22. Final remarks"),
                          "programa": ("7. Programa funcional", "7. Programme"),
                          "pisos": ("9. Descrição dos pisos", "9. The storeys"),
                          "sistemas": ("12. Sistemas construtivos", "12. Construction systems"),
                          "paredes": ("13. Paredes", "13. Walls"),
                          "coberturas": ("14. Coberturas", "14. Roofs"),
                          "seguranca": ("21. Medidas de segurança", "21. Safety")}}
_TD_TEXT = {"type": "string", "default": "", "title": ("Texto", "Text")}
_TD_LOCKED = {"type": "boolean", "default": True, "title": ("Trancado", "Locked")}


# (0.713) AutoVisualSchedule: what a map takes, what it is for, its paper
_VIS_WHERE = {"type": "string", "enum": ["all", "storey", "selection"], "default": "all",
              "title": ("Onde", "Where"),
              "labels": {"all": ("Todo o edifício", "The whole building"),
                         "storey": ("O piso ativo", "The active storey"),
                         "selection": ("Os elementos selecionados", "The selected elements")}}
_VIS_CATEGORY = {"type": "string", "default": "bancada", "title": ("Componentes", "Components"),
                 "enum": ["bancada", "armario", "mobiliario", "porta", "janela", "sanitario", "equipamento",
                          "luminaria", "espelho", "vidro", "guarda", "corrimao", "escada", "rampa", "pilar", "viga",
                          "estrutura_metalica", "revestimento", "painel", "vegetacao", "outro"],
                 "labels": {"bancada": ("Bancadas", "Worktops"), "armario": ("Armários", "Cabinets"),
                            "mobiliario": ("Mobiliário", "Furniture"), "porta": ("Portas", "Doors"),
                            "janela": ("Janelas", "Windows"),
                            "sanitario": ("Equipamentos sanitários", "Sanitary fixtures"),
                            "equipamento": ("Equipamentos", "Equipment"),
                            "luminaria": ("Luminárias", "Light fixtures"), "espelho": ("Espelhos", "Mirrors"),
                            "vidro": ("Vidros", "Glass"), "guarda": ("Guardas", "Guardrails"),
                            "corrimao": ("Corrimãos", "Handrails"), "escada": ("Escadas", "Stairs"),
                            "rampa": ("Rampas", "Ramps"), "pilar": ("Pilares", "Columns"),
                            "viga": ("Vigas", "Beams"),
                            "estrutura_metalica": ("Estruturas metálicas", "Steel structures"),
                            "revestimento": ("Revestimentos", "Coverings"), "painel": ("Painéis", "Panels"),
                            "vegetacao": ("Vegetação", "Planting"), "outro": ("Outros componentes", "Other components")}}
_VIS_PAPER = {"type": "string", "enum": ["A3", "A4", "A2"], "default": "A3", "title": ("Papel", "Paper"),
              "labels": {"A3": ("A3 horizontal", "A3 landscape"), "A4": ("A4 horizontal", "A4 landscape"),
                         "A2": ("A2 horizontal", "A2 landscape")}}
def _vis_where(step_id, command, params):
    """(0.713) Three steps for one map: the whole building, the active storey or the elements selected — whichever
    the «Onde» input says."""
    def when(value):
        return {"when": {"input": "where", "op": "eq", "value": value}}
    return [(step_id, command, dict(params), when("all")),
            (step_id + "_piso", command, dict(params, storeys=_ACTIVE), when("storey")),
            (step_id + "_selecao", command, dict(params, elements={"$context": "selection"}), when("selection"))]


def _vis_composition(default):
    """(0.718) How the map's collective part is laid out (pedido §18), its default the automation's own."""
    return {"type": "string", "enum": ["fichas", "table_images", "grid"], "default": default,
            "title": ("Composição", "Layout"),
            "labels": {"fichas": ("Tabela e uma ficha por modelo", "Table and a ficha a model"),
                       "table_images": ("Tabela com imagens e uma ficha por modelo",
                                        "Table with pictures and a ficha a model"),
                       "grid": ("Catálogo em grelha (sem fichas)", "Catalogue grid (no fichas)")}}


_VIS_ORDER = {"type": "string", "enum": ["code", "storey", "room", "material", "type"], "default": "code",
              "title": ("Ordenar por", "Order by"),
              "labels": {"code": ("Por código", "By code"), "storey": ("Por piso", "By storey"),
                         "room": ("Por compartimento", "By room"), "material": ("Por material", "By material"),
                         "type": ("Por descrição", "By description")}}


def _vis_model():
    """(0.720) The fichas' model (pedido §15): the twelve given — «» lays the ficha out as before."""
    from ..visual import models as vm
    return {"type": "string", "enum": [""] + list(vm.BUILTIN), "default": "", "title": ("Modelo da ficha", "Ficha model"),
            "labels": dict({"": ("Como até agora (vistas e tabela)", "As before (views and table)")},
                           **{k: tuple(m["name"]) for k, m in vm.BUILTIN.items()})}


def _vis_map(key, names, about, purpose, inputs=None, composition="fichas"):
    params = {"category": {"$input": "category"}, "purpose": purpose, "paper": {"$input": "paper"},
              "composition": {"$input": "composition"}, "order": {"$input": "order"}, "model": {"$input": "model"}}
    return (key, names, about, "visual", dict({"category": _VIS_CATEGORY, "where": _VIS_WHERE, "paper": _VIS_PAPER,
                                               "composition": _vis_composition(composition), "order": _VIS_ORDER,
                                               "model": _vis_model()},
                                              **(inputs or {})),
            _vis_where(key, "doc.visual.map", params))


# (0.722) AutoMEP: what is known of the place. Every field: "" leaves the project's, "unknown" takes it away
_MEP_KEEP = {"": ("O do projeto", "The project's"), "unknown": ("Por indicar (apagar)", "Not said (clear)")}


def _mep_choice(title, labels):
    return {"type": "string", "enum": [""] + ["unknown"] + list(labels), "default": "", "title": title,
            "labels": dict(_MEP_KEEP, **labels)}


def _mep_degrees(title, most, about):
    """(0.734) The air outside: 0 leaves the project's, -99 takes it away."""
    return {"type": "number", "default": 0, "minimum": -99, "maximum": most, "title": title,
            "help": (about[0] + " 0: fica a do projeto. -99: apaga.", about[1] + " 0: the project's stays. -99: clears it.")}


# (0.731) the drains' way out
_MEP_SEWER_OUT = {"type": "number", "default": 0, "minimum": -1, "maximum": 300, "title": ("Última caixa a (m)", "Last chamber at (m)"),
                  "help": ("A quantos metros da parede fica a última caixa de visita, medidos para o lado por onde os esgotos saem. 0: fica o do "
                           "projeto; sem ele, junto ao limite do lote, se estiver desenhado, ou a cerca de 1 m da parede. -1: apaga.",
                           "How many metres from the wall the last inspection chamber is, on the side the drains leave by. 0: the project's stays; "
                           "without it, by the lot's limit, if it is drawn, or about 1 m from the wall. -1: clears it.")}
_MEP_SEWER_DEPTH = {"type": "number", "default": 0, "minimum": -1, "maximum": 8, "title": ("Profundidade da rede (m)", "Network's depth (m)"),
                    "help": ("A que profundidade, medida do piso térreo, está a rede no ponto de ligação. Dá-a a entidade gestora. Com ela o "
                             "programa diz se os esgotos chegam lá por gravidade. 0: fica a do projeto. -1: apaga.",
                             "How deep, from the ground floor, the network is at the connection. The water company gives it. With it the program says "
                             "whether the drains get there by their own weight. 0: the project's stays. -1: clears it.")}
_MEP_TERRACE = _mep_choice(("Cobertura visitável", "People go on the roof"), {
    "yes": ("Sim, é terraço", "Yes, a terrace"), "no": ("Não", "No")})
# (0.742) where the rainwater goes
_MEP_RAIN_TO = _mep_choice(("A água da chuva vai para", "The rainwater goes to"), {
    "public": ("Rede pluvial pública", "Public rain network"), "street": ("Valeta ou sarjeta da rua", "The street's gutter"),
    "ground": ("Fica no terreno do lote", "It stays in the lot"), "existing": ("Rede pluvial existente", "Rain network already there")})
_MEP_RAIN_DEPTH = {"type": "number", "default": 0, "minimum": -1, "maximum": 8, "title": ("Profundidade desse ponto (m)", "Depth of that point (m)"),
                   "help": ("A que profundidade, medida do piso térreo, está o que recebe a água da chuva: a rede pluvial, ou o fundo da valeta. Com ela o programa diz se "
                            "a água chega lá por gravidade. 0: fica a do projeto. -1: apaga.",
                            "How deep, from the ground floor, what takes the rainwater is: the rain network, or the bottom of the street's gutter. With it the program says "
                            "whether the water gets there by its own weight. 0: the project's stays. -1: clears it.")}
_MEP_INPUTS = {
    "water": _mep_choice(("Abastecimento de água", "Water supply"), {
        "continuous": ("Rede pública contínua", "Public network, always on"),
        "intermittent": ("Rede pública com cortes", "Public network, with cuts"),
        "own": ("Sem rede pública (autotanque, furo)", "No public network (tanker, well)")}),
    "pressure": {"type": "integer", "default": 0, "minimum": -1, "maximum": 2000,
                 "title": ("Pressão (kPa)", "Pressure (kPa)"),
                 "help": ("A pressão que a entidade gestora garante à entrada (100 kPa = 1 bar). 0: fica a do "
                          "projeto. -1: apaga. Sem ela, o cálculo da água usa 300 kPa como hipótese do programa.",
                          "The pressure the water company guarantees at the entry (100 kPa = 1 bar). 0: the project's "
                          "stays. -1: clears it. Without it, the water calculation takes 300 kPa as the program's "
                          "assumption.")},
    "sewer": _mep_choice(("Esgotos", "Drainage"), {
        "public": ("Rede pública", "Public sewer"),
        "own": ("Sistema próprio (fossa, tratamento)", "Own system (septic tank, treatment)"),
        "shared": ("Sistema coletivo privado", "Private shared system"),
        "existing": ("Rede existente no local", "Network already on the site")}),
    "sewer_out": _MEP_SEWER_OUT, "sewer_depth": _MEP_SEWER_DEPTH, "terrace": _MEP_TERRACE,
    "power": _mep_choice(("Alimentação elétrica", "Electrical supply"), {
        "single": ("Monofásica", "Single-phase"), "three": ("Trifásica", "Three-phase")}),
    "occupants": {"type": "integer", "default": 0, "minimum": -1, "maximum": 5000,
                  "title": ("Ocupantes", "Occupants"),
                  "help": ("Quantas pessoas. 0: fica o do projeto. -1: apaga.",
                           "How many people. 0: the project's stays. -1: clears it.")},
    "marine": _mep_choice(("Exposição marítima", "Exposed to the sea"), {
        "yes": ("Sim", "Yes"), "no": ("Não", "No")}),
    "rain": {"type": "integer", "default": 0, "minimum": -1, "maximum": 1000,
             "title": ("Chuva (mm/h)", "Rain (mm/h)"),
             "help": ("A intensidade da chuva mais forte de 5 minutos no local, dada pelo serviço de meteorologia ou pelo "
                      "técnico. 0: fica a do projeto. -1: apaga. Sem ela, as caleiras ficam por verificar.",
                      "The heaviest 5-minute rain at the place, from the weather service or the engineer. 0: the project's "
                      "stays. -1: clears it. Without it, the gutters are not checked.")},
    "rain_to": _MEP_RAIN_TO, "rain_depth": _MEP_RAIN_DEPTH,
    "summer_out": _mep_degrees(("Calor no verão (°C)", "Summer heat (°C)"), 55,
                               ("A temperatura exterior de um dia quente de projeto, dada pelo serviço de meteorologia ou pelo técnico. Sem ela não há "
                                "cálculo do ar condicionado.",
                                "The outside temperature of a hot design day, from the weather service or the engineer. Without it the air conditioning "
                                "is not worked out.")),
    "humidity_out": _mep_degrees(("Humidade no verão (%)", "Summer humidity (%)"), 100,
                                 ("A humidade relativa do ar com esse calor.", "The air's relative humidity with that heat.")),
    "winter_out": _mep_degrees(("Frio no inverno (°C)", "Winter cold (°C)"), 24,
                               ("A temperatura exterior de um dia frio de projeto. Para zero graus escreva 0,1.",
                                "The outside temperature of a cold design day. For zero degrees write 0.1.")),
    "shades": _mep_choice(("Estores e portadas com sol", "Shutters and blinds in the sun"), {
        "open": ("Abertos", "Open"), "shut": ("Fechados", "Shut")})}
# (0.735) …and what the solar panels ask
_MEP_INPUTS.update(
    power_year={"type": "integer", "default": 0, "minimum": -1, "maximum": 50000000, "title": ("Eletricidade por ano (kWh)", "Electricity a year (kWh)"),
                "help": ("Quanto gasta o edifício num ano: a soma das faturas, ou a estimativa do técnico. 0: fica o do projeto. -1: apaga. Sem isto, o programa não "
                         "diz quantos painéis são precisos.",
                         "How much the building uses in a year: the bills added up, or the engineer's estimate. 0: the project's stays. -1: clears it. Without it "
                         "the program does not say how many panels are needed.")},
    sun_year={"type": "integer", "default": 0, "minimum": -1, "maximum": 2800, "title": ("Sol por ano (kWh/m²)", "Sun a year (kWh/m²)"),
              "help": ("O sol que o local recebe num ano no plano horizontal (radiação global): um atlas solar di-lo. 0: fica o do projeto. -1: apaga.",
                       "The sun the place gets in a year on the flat (global radiation): a solar atlas says it. 0: the project's stays. -1: clears it.")},
    grid=_mep_choice(("A rede aceita a energia a mais", "The network takes the electricity left over"), {"yes": ("Sim", "Yes"), "no": ("Não", "No")}))
# (0.736) …and the gas: how it gets here, which it is, its pressure
_MEP_GAS_PLACE = {
    "gas": _mep_choice(("Como chega o gás", "How the gas gets here"), {
        "bottles": ("Garrafas", "Bottles"), "tank": ("Depósito no terreno", "A tank on the ground"), "network": ("Rede da rua", "The street's network")}),
    "gas_kind": _mep_choice(("Tipo de gás", "Kind of gas"), {
        "butane": ("Butano", "Butane"), "propane": ("Propano", "Propane"), "natural": ("Gás natural", "Natural gas")}),
    "gas_pressure": {"type": "integer", "default": 0, "minimum": -1, "maximum": 4000, "title": ("Pressão do gás (mbar)", "Gas pressure (mbar)"),
                     "help": ("A pressão depois do redutor: diz-a quem fornece o gás. 0: fica a do projeto. -1: apaga. Sem ela os tubos são desenhados, mas ficam por "
                              "dimensionar.",
                              "The pressure after the regulator: who supplies the gas says it. 0: the project's stays. -1: clears it. Without it the pipes are drawn "
                              "but not sized.")}}
_MEP_INPUTS.update(_MEP_GAS_PLACE)
_MEP_SIDES = {"up": ("Lado de cima da planta", "Top of the plan"), "down": ("Lado de baixo da planta", "Bottom of the plan"),
              "left": ("Lado esquerdo da planta", "Left of the plan"),
              "right": ("Lado direito da planta", "Right of the plan")}
# (0.723) the networks: which, and the sides the architect says they come in and leave by
_MEP_WATER = {
    "what": {"type": "string", "enum": ["all", "water", "drains"], "default": "all", "title": ("Redes", "Networks"),
             "labels": {"all": ("Águas e esgotos", "Water and drainage"), "water": ("Só águas", "Water only"),
                        "drains": ("Só esgotos", "Drainage only")}},
    "water_side": _mep_choice(("A água entra pelo", "The water comes in at the"), _MEP_SIDES),
    "sewer_side": _mep_choice(("Os esgotos saem pelo", "The drains leave at the"), _MEP_SIDES)}
# (0.729) the profile the layout is chosen by; the rest is what the window of the alternatives says for the one accepted
_MEP_PROFILE = {
    "type": "string", "enum": ["", "unknown", "economy", "balanced", "simple", "maintenance", "performance", "custom"],
    "default": "", "title": ("Prioridade", "Priority"),
    "labels": {"": ("A do projeto", "The project's"), "unknown": ("Nenhuma (traçado habitual)", "None (the usual layout)"),
               "economy": ("Economia", "Economy"), "balanced": ("Equilibrada", "Balanced"),
               "simple": ("Fácil de executar", "Easy to build"), "maintenance": ("Fácil de manter", "Easy to maintain"),
               "performance": ("Elevado desempenho", "High performance"),
               "custom": ("A minha (da comparação)", "My own (from the comparison)")},
    "help": ("Estuda os traçados possíveis e faz o que esta prioridade prefere. Fica guardada com o projeto: «Atualizar "
             "instalações» respeita-a. Para os ver lado a lado, use «Comparar alternativas das redes».",
             "Studies the possible layouts and makes the one this priority prefers. It is kept with the project: «Update the "
             "installations» keeps to it. To see them side by side, use «Compare the networks' alternatives».")}
_MEP_CHOSEN = {
    "profile": _MEP_PROFILE,
    "wants": {"type": "array", "default": [], "hidden": True, "title": ("Pesos", "Weights")},
    "stacks": {"type": "string", "enum": ["", "usual", "own"], "default": "", "hidden": True, "title": ("Prumadas", "Stacks"),
               "labels": {"": ("As do projeto", "The project's"), "usual": ("Partilhadas", "Shared"),
                          "own": ("Uma por coluna", "One per column")}},
    "ways": {"type": "string", "enum": ["", "usual", "short", "walls", "away"], "default": "", "hidden": True,
             "title": ("Caminhos", "Ways"),
             "labels": {"": ("Os do projeto", "The project's"), "usual": ("Pelos corredores", "By the corridors"),
                        "short": ("Os mais curtos", "The shortest"), "walls": ("Poucas paredes", "Few walls"),
                        "away": ("Longe dos quartos", "Away from bedrooms")}},
    "velocity": {"type": "number", "minimum": -1.0, "maximum": 2.0, "default": 0.0, "hidden": True,
                 "title": ("Velocidade (m/s)", "Velocity (m/s)")}}
# (0.724) the networks sized at once
_MEP_SIZE = {
    "what": dict(_MEP_WATER["what"]),
    "own": {"type": "boolean", "default": False, "title": ("Incluir os meus tubos", "Include my pipes"),
            "help": ("Desligado, os tubos que desenhou à mão ficam com o diâmetro que lhes deu, e o cálculo conta-os assim.",
                     "Off, the pipes you drew by hand keep the diameter you gave them, and the calculation counts them so.")},
    "heaters": {"type": "boolean", "default": False,
                "title": ("Ajustar água quente", "Adjust hot water"),
                "help": ("Se a capacidade do aparelho de água quente for pequena para o que lhe é pedido, dá-lhe a "
                         "seguinte que chega.",
                         "If the water heater's capacity is too small for what is asked of it, gives it the next one that "
                         "is enough.")}}
_MEP_THEN_SIZE = {"type": "boolean", "default": True, "title": ("Pré-dimensionar no fim", "Pre-size them after"),
                  "help": ("Calcula logo os diâmetros das redes, com os dados que houver.",
                           "Works out the networks' diameters straight away, with the data there is.")}
# (0.728) what changed, and only that
_MEP_OWN_BRANCHES = {
    "type": "boolean", "default": False, "title": ("Incluir os meus ramais", "Include my branches"),
    "help": ("Uma louça que mudou de sítio e estava ligada a um ramal desenhado por si também recebe um ramal novo. "
             "Desligado, o programa só avisa.",
             "A fixture that moved and was on a branch you drew is given a new one too. Off, the program only tells you.")}
_MEP_THEN_CHECK = {"type": "boolean", "default": True, "title": ("Ver cruzamentos no fim", "Check the clashes after"),
                   "help": ("Verifica onde as instalações entram na estrutura ou umas nas outras.",
                            "Checks where the services go into the structure or into each other.")}
# (0.725) electricity and lighting
_MEP_ELECTRIC = {
    "what": {"type": "string", "enum": ["all", "outlets", "lights"], "default": "all", "title": ("O que gerar", "What to make"),
             "labels": {"all": ("Tomadas e luzes", "Outlets and lights"), "outlets": ("Só tomadas", "Outlets only"),
                        "lights": ("Só luzes e comandos", "Lights and switches only")}},
    "density": {"type": "string", "enum": ["minimum", "usual", "generous"], "default": "usual",
                "title": ("Tomadas nas paredes", "Outlets on the walls"),
                "labels": {"minimum": ("Só móveis e portas", "Furniture and doors only"), "usual": ("Habitual", "Usual"),
                           "generous": ("Mais tomadas", "More outlets")},
                "help": ("As tomadas além das que o mobiliário pede. Habitual: nenhum ponto da parede a mais de 4 m de uma "
                         "tomada. Mais tomadas: 2,5 m.",
                         "The outlets besides those the furniture asks for. Usual: no point of the wall over 4 m from an "
                         "outlet. More outlets: 2.5 m.")},
    "panel": {"type": "integer", "default": 0, "minimum": 0, "maximum": 100000, "title": ("Painel 60×60 (lm)", "60×60 panel (lm)"),
              "help": ("O fluxo luminoso de um painel, na ficha do fabricante. 0: por indicar; as luzes ficam só bem "
                       "espaçadas, sem estimativa de iluminância.",
                       "A panel's luminous flux, from its maker's sheet. 0: not said; the lights are only evenly spaced, "
                       "with no lux estimate.")},
    "downlight": {"type": "integer", "default": 0, "minimum": 0, "maximum": 100000, "title": ("Foco redondo (lm)", "Downlight (lm)"),
                  "help": ("O fluxo luminoso de um foco, na ficha do fabricante. 0: por indicar.",
                           "A downlight's luminous flux, from its maker's sheet. 0: not said.")},
    "circuits": {"type": "boolean", "default": True, "title": ("Quadros e circuitos", "Boards and circuits"),
                 "help": ("Põe um quadro em cada habitação que não o tenha e junta os pontos em circuitos.",
                          "Puts a board in each dwelling with none and groups the points in circuits.")},
    "conduits": {"type": "boolean", "default": False, "title": ("Desenhar os tubos", "Draw the conduits"),
                 "help": ("Desenha os tubos de cada circuito, a direito entre os pontos, por cima do teto. É a parte mais "
                          "demorada: uns segundos numa casa, cerca de um minuto num prédio de vinte habitações. Sem eles, a "
                          "queda de tensão é contada pelo comprimento previsto.",
                          "Draws each circuit's conduits, straight from point to point, over the ceiling. It is the slowest "
                          "part: some seconds in a house, about a minute in a block of twenty flats. Without them the voltage "
                          "drop is counted over the length expected.")}}
_MEP_WHOLE = {"type": "boolean", "default": False, "title": ("Circuito inteiro", "The whole circuit"),
              "help": ("Tranca também o circuito de cada ponto, com todos os pontos que lá estão.",
                       "Locks each point's circuit too, with every point in it.")}
_MEP_WALLS = {"type": "boolean", "default": False, "title": ("Incluir as paredes", "Include the walls"),
              "help": ("Compara também com as paredes: roços nas divisórias e passagens nas paredes resistentes.",
                       "Compares with the walls too: chases in the partitions and passages through the load-bearing "
                       "walls.")}


# (0.733) telecommunications
_MEP_TELECOM = {
    "density": {"type": "string", "enum": ["minimum", "usual", "generous"], "default": "usual", "title": ("Tomadas de dados", "Data outlets"),
                "labels": {"minimum": ("Só onde há secretária ou TV", "Only at desks and TVs"), "usual": ("Uma por quarto e sala", "One in each room to stay in"),
                           "generous": ("Mais uma, para o futuro", "And one more, for later")},
                "help": ("As secretárias e as televisões têm sempre a sua. «Uma por quarto e sala» conta também gabinetes, salas de aula e lojas.",
                         "Desks and televisions always have theirs. «One in each room to stay in» counts offices, classrooms and shops too.")},
    "tv": {"type": "boolean", "default": True, "title": ("Tomadas de televisão", "Television outlets"),
           "help": ("Ao lado da tomada de dados, atrás da televisão. Sem televisão no modelo, uma por sala.",
                    "Beside the data outlet, behind the television. With no television in the model, one in each living room.")},
    "wifi": {"type": "boolean", "default": True, "title": ("Pontos Wi-Fi no teto", "Wi-Fi points on the ceiling"),
             "help": ("Um por habitação e por piso, ao centro. O programa não calcula a cobertura.",
                      "One for each dwelling and storey, in the middle. The program does not work out the coverage.")},
    "intercom": {"type": "boolean", "default": True, "title": ("Intercomunicadores", "Intercoms"),
                 "help": ("Um junto à porta de cada habitação, com a botoneira do lado de fora da porta da rua.",
                          "One by each dwelling's door, with its station outside the street door.")},
    "ducts": {"type": "boolean", "default": False, "title": ("Desenhar os tubos", "Draw the ducts"),
              "help": ("Um tubo do bastidor a cada ponto, junto ao teto, abaixo dos tubos elétricos. Demora mais.",
                       "A duct from the cabinet to each point, by the ceiling, under the electrical conduits. It takes longer.")}}
# (0.734) the air
_MEP_HVAC = {
    "rooms": {"type": "string", "enum": ["all", "homes", "living", "bedrooms"], "default": "all", "title": ("Climatizar", "Condition"),
              "labels": {"all": ("Todos os ambientes de permanência", "Every room to stay in"), "homes": ("Salas, quartos e escritórios", "Living rooms, bedrooms, studies"),
                         "living": ("Só salas", "Living rooms only"), "bedrooms": ("Só quartos", "Bedrooms only")}},
    "where": {"type": "string", "enum": ["auto", "roof", "ground", "none"], "default": "auto", "title": ("Unidades exteriores", "Outdoor units"),
              "labels": {"auto": ("O programa escolhe", "The program chooses"), "roof": ("Na cobertura plana", "On the flat roof"),
                         "ground": ("No chão, junto à parede", "On the ground, by the wall"), "none": ("Não pôr", "None")},
              "help": ("O programa prefere a cobertura plana, se não for terraço e os tubos não passarem de 15 m. Senão, o chão, longe de portas e janelas.",
                       "The program prefers the flat roof, if it is no terrace and the pipes are not over 15 m. Else the ground, away from doors and windows.")},
    "extract": {"type": "boolean", "default": True, "title": ("Extração em WC sem janela", "Extract in bathrooms with no window"),
                "help": ("Uma boca no teto, com o caudal para quatro renovações por hora. O ventilador fica por escolher.",
                          "A valve on the ceiling, its flow for four air changes an hour. The fan is still to be chosen.")},
    # (0.754)
    "lines": {"type": "boolean", "default": True, "title": ("Desenhar os tubos e as condutas", "Draw the pipes and ducts"),
              "help": ("Os dois tubos de cobre entre cada unidade e a sua exterior, o tubo dos condensados até ao pé da fachada e a conduta de cada extração até ao "
                       "exterior. Contornam o que lá estiver. Nenhuma parede ou laje é furada no modelo.",
                       "The two copper pipes between each unit and its outdoor one, the condensate's pipe down to the foot of the façade and each extract's duct to the "
                       "outside. They go round what is there. No wall or slab is cut in the model.")}}
# (0.735) the sun
_MEP_SOLAR = {
    "what": {"type": "string", "enum": ["panels", "collectors", "both"], "default": "panels", "title": ("O que pôr", "What to put"),
             "labels": {"panels": ("Painéis solares (eletricidade)", "Solar panels (electricity)"), "collectors": ("Coletores (água quente)", "Collectors (hot water)"),
                        "both": ("Painéis e coletores", "Panels and collectors")}},
    "power": {"type": "integer", "default": 0, "minimum": 0, "maximum": 1000, "title": ("Potência de cada painel (W)", "Power of each panel (W)"),
              "help": ("Está na ficha do fabricante. 0: a que já indicou antes. Sem ela, o programa não calcula a produção.",
                       "It is on the maker's sheet. 0: the one you gave before. Without it the program does not work out what they give.")},
    "panels": {"type": "integer", "default": 0, "minimum": 0, "maximum": 2000, "title": ("Quantos painéis", "How many panels"),
               "help": ("0: os que o consumo do edifício pede. Ou escreva quantos quer.", "0: as many as the building's use asks for. Or write how many you want.")},
    "cover": {"type": "integer", "default": 100, "minimum": 1, "maximum": 300, "title": ("Cobrir do consumo (%)", "Cover of the use (%)"),
              "help": ("Que parte da eletricidade de um ano os painéis devem dar. Só conta quando o número de painéis é 0.",
                       "What part of a year's electricity the panels are to give. It only counts when the number of panels is 0.")},
    "width": {"type": "number", "default": 0.0, "minimum": 0.0, "maximum": 2.0, "title": ("Largura do painel (m)", "Panel's width (m)"),
              "help": ("0: a que já indicou antes, ou 1,13 m.", "0: the one you gave before, or 1.13 m.")},
    "length": {"type": "number", "default": 0.0, "minimum": 0.0, "maximum": 2.6, "title": ("Comprimento do painel (m)", "Panel's length (m)"),
               "help": ("0: o que já indicou antes, ou 1,76 m.", "0: the one you gave before, or 1.76 m.")},
    "collectors": {"type": "integer", "default": 0, "minimum": 0, "maximum": 500, "title": ("Quantos coletores", "How many collectors"),
                   "help": ("0: os que a água quente do projeto pede. Ou escreva quantos quer. Só conta quando escolhe coletores.",
                            "0: as many as the project's hot water asks for. Or write how many you want. It only counts when you choose collectors.")},
    "battery": {"type": "number", "default": 0.0, "minimum": -1.0, "maximum": 5000.0, "title": ("Bateria (kWh)", "Battery (kWh)"),
                "help": ("0: sem bateria, ou a que já indicou antes. -1: tira-a. A capacidade é a que escrever: o programa não a calcula.", "0: no battery, or the one you gave before. -1: takes it away. The capacity is what you write: the program does not work it out.")}}
# (0.736) the gas
_MEP_GAS = {
    **_MEP_GAS_PLACE, "gas_side": _mep_choice(("O gás entra pelo", "The gas comes in at the"), _MEP_SIDES),
    "hob": {"type": "number", "default": 0.0, "minimum": -1.0, "maximum": 30.0, "title": ("Potência da placa a gás (kW)", "Power of the gas hob (kW)"),
            "help": ("A soma dos queimadores, na ficha do fabricante. 0: a que já indicou antes. -1: apaga.",
                     "All its burners together, on the maker's sheet. 0: the one you gave before. -1: clears it.")},
    "heater": {"type": "number", "default": 0.0, "minimum": -1.0, "maximum": 60.0, "title": ("Potência do esquentador (kW)", "Power of the water heater (kW)"),
               "help": ("O consumo de gás à potência máxima, na ficha do fabricante. 0: a que já indicou antes. -1: apaga.",
                        "The gas it takes at full power, on the maker's sheet. 0: the one you gave before. -1: clears it.")}}
_MEP_MADE = {"what": {"type": "string", "enum": ["all", "hvac", "telecom", "solar", "gas", "rain", "pieces"], "default": "all", "title": ("O que tirar", "What to remove"),
                      "labels": {"all": ("Todas estas", "All of these"), "hvac": ("Climatização e extração", "Air conditioning and extraction"),
                                 "telecom": ("Telecomunicações", "Telecommunications"), "solar": ("Energia solar", "Solar energy"), "gas": ("Gás", "Gas"),
                                 "rain": ("Águas pluviais", "Rainwater"), "pieces": ("Registos e acessórios", "Valves and accessories")}}}
# (0.741) the rainwater
_MEP_RAIN = {
    "rain": _MEP_INPUTS["rain"],
    "shape": {"type": "string", "enum": ["", "caixa", "meia_cana"], "default": "", "title": ("Caleiras novas", "New gutters"),
              "labels": {"": ("Como as que já há, ou caixa", "As those there are, or box"), "caixa": ("Caixa", "Box"), "meia_cana": ("Meia-cana", "Half-round")}},
    "rain_to": _MEP_RAIN_TO, "rain_side": _mep_choice(("Sai pelo", "It leaves at the"), _MEP_SIDES), "rain_depth": _MEP_RAIN_DEPTH}
# (0.743) the rainwater kept to be used again
_MEP_REUSE = {
    "reuse_garden": {"type": "number", "default": 0, "minimum": -1, "maximum": 100000, "title": ("Jardim a regar (m²)", "Garden to water (m²)"),
                     "help": ("0: fica o do projeto. -1: apaga; sem jardim, lavagens nem volume, o reservatório sai.",
                              "0: the project's stays. -1: clears it; with no garden, washing or volume, the tank goes.")},
    "garden_kind": _mep_choice(("Tipo de jardim", "Kind of garden"), {
        "mixed": ("Canteiros, arbustos e relva", "Flower beds, shrubs and grass"), "lawn": ("Relvado", "Lawn")}),
    "reuse_paving": {"type": "number", "default": 0, "minimum": -1, "maximum": 100000, "title": ("Pavimentos a lavar (m²)", "Paving to wash (m²)"),
                     "help": ("Pátios e acessos, uma vez por semana. 0: fica o do projeto. -1: apaga.", "Yards and drives, once a week. 0: the project's stays. -1: clears it.")},
    "rain_year": {"type": "number", "default": 0, "minimum": -1, "maximum": 12000, "title": ("Chuva por ano (mm)", "Rain a year (mm)"),
                  "help": ("A chuva média de um ano no local, dada pelo serviço de meteorologia. Com ela o programa vê se a cobertura chega para encher o reservatório. "
                           "0: fica a do projeto. -1: apaga.",
                           "The place's average rain in a year, from the weather service. With it the program sees whether the roof is enough to fill the tank. "
                           "0: the project's stays. -1: clears it.")},
    "reuse_days": {"type": "number", "default": 0, "minimum": -1, "maximum": 180, "title": ("Dias sem chuva", "Days with no rain"),
                   "help": ("Quantos dias sem chover o reservatório tem de aguentar. 0: fica o do projeto; sem ele, 30. -1: apaga.",
                            "How many days with no rain the tank is to last. 0: the project's stays; without it, 30. -1: clears it.")},
    "reuse_litres": {"type": "number", "default": 0, "minimum": -1, "maximum": 100000, "title": ("Volume à sua escolha (litros)", "Volume of your choice (litres)"),
                     "help": ("O volume útil do reservatório, em vez do calculado: de 1000 a 100000 litros. 0: fica o do projeto; sem ele, o calculado. -1: volta ao calculado.",
                              "The tank's volume of use, instead of the one worked out: 1000 to 100000 litres. 0: the project's stays; without it, the one worked out. -1: "
                              "back to the one worked out.")},
    "rain_to": _MEP_RAIN_TO, "rain_side": _MEP_RAIN["rain_side"]}
# (0.739) the networks' pieces
_MEP_PIECES = {
    "sockets": {"type": "boolean", "default": True, "title": ("Uniões nas curvas e tês", "Joints on the bends and tees"),
                "help": ("Desenha em cada curva, tê, forquilha e redução o que segura os tubos: bolsa com anel, manga prensada, bolsa soldada ou flange, conforme o "
                         "material. Desligado, ficam lisas.",
                         "Draws on every bend, tee, wye and reducer what holds the pipes: a socket with its ring, a pressed sleeve, a soldered cup or a flange, by the "
                         "material. Off, they are plain.")},
    "valves": {"type": "boolean", "default": True, "title": ("Registos e válvulas", "Valves"),
               "help": ("Desligado, tira os que a automação pôs.", "Off, takes away those the automation put.")},
    "cleanouts": {"type": "boolean", "default": True, "title": ("Bocas de limpeza e chapéus", "Cleanouts and cowls"),
                  "help": ("Nas prumadas de esgoto. Desligado, tira os que a automação pôs.", "On the drains' stacks. Off, takes away those the automation put.")}}
_MEP_WITH_PIECES = {"type": "boolean", "default": True, "title": ("Com registos e acessórios", "With valves and accessories"),
                    "help": ("Põe os registos, as válvulas, as bocas de limpeza e os chapéus das prumadas.", "Puts the valves, the cleanouts and the stacks' cowls.")}
_MEP_PIECE = {"kind": {"type": "string", "enum": ["shutoff", "room_valve", "check", "safety", "meter", "cleanout", "cowl"], "default": "shutoff",
                       "title": ("Peça", "Piece"),
                       "labels": {"shutoff": ("Registo de corte", "Shut-off valve"), "room_valve": ("Registo de compartimento", "Room valve"),
                                  "check": ("Válvula de retenção", "Check valve"), "safety": ("Válvula de segurança", "Safety valve"),
                                  "meter": ("Contador de água", "Water meter"), "cleanout": ("Boca de limpeza (esgotos)", "Cleanout (drains)"),
                                  "cowl": ("Chapéu de ventilação (esgotos)", "Vent cowl (drains)")}}}


# (0.731) the drains to the street, in one
_MEP_OUT = {
    "sewer": _MEP_INPUTS["sewer"], "sewer_side": _MEP_WATER["sewer_side"], "sewer_out": _MEP_SEWER_OUT, "sewer_depth": _MEP_SEWER_DEPTH,
    "terrace": _MEP_TERRACE,
    "own": {"type": "boolean", "default": False, "title": ("Incluir os meus tubos", "Include my pipes"),
            "help": ("Põe caixas de visita também nos esgotos enterrados que desenhou. Os tubos não mudam.",
                     "Puts inspection chambers on the buried drains you drew too. The pipes do not change.")}}


# (0.732) the drawings
_MEP_SHEETS = {
    "what": {"type": "string", "enum": ["all", "water", "drains", "power", "telecom", "hvac", "solar", "gas"], "default": "all", "title": ("Redes", "Networks"),
             "labels": {"all": ("Todas as que há", "All there are"), "water": ("Águas", "Water"),
                        "drains": ("Esgotos e pluviais", "Drains and rainwater"), "power": ("Eletricidade", "Electricity"),
                        "telecom": ("Telecomunicações", "Telecommunications"), "hvac": ("Climatização", "Air conditioning"), "solar": ("Energia solar", "Solar energy"),
                        "gas": ("Gás", "Gas")}},
    "drawings": {"type": "string", "enum": ["all", "plans", "diagrams", "walls", "cuts", "details"], "default": "all", "title": ("Desenhos", "Drawings"),
                 "labels": {"all": ("Todos", "All"), "plans": ("Só plantas", "Plans only"),
                            "diagrams": ("Só esquemas e isometrias", "Schemes and isometrics only"),
                            "walls": ("Só alçados das paredes com louças", "Elevations of the walls with fixtures only"),
                            "cuts": ("Só cortes pelos tubos verticais", "Sections by the risers only"),
                            "details": ("Só pormenores de ligação", "Connection details only")},
                 "help": ("Os alçados, os cortes e os pormenores mostram as redes de águas, esgotos e gás juntas.",
                          "The elevations, the sections and the details show the water, drains and gas networks together.")},
    "scale": {"type": "string", "enum": ["", "50", "100", "200"], "default": "", "title": ("Escala", "Scale"),
              "labels": {"": ("1:100, ou a que couber", "1:100, or what fits"), "50": ("1:50", "1:50"), "100": ("1:100", "1:100"),
                         "200": ("1:200", "1:200")},
              "help": ("Vale para as plantas e as isometrias. Os alçados saem a 1:25, os cortes a 1:50 e os pormenores a 1:10, ou à escala seguinte que "
                       "couber no papel.",
                       "For the plans and the isometrics. The elevations come at 1:25, the sections at 1:50 and the details at 1:10, or at the next scale "
                       "that fits the paper.")},
    "paper": {"type": "string", "enum": ["", "A3", "A2", "A1", "A0"], "default": "", "title": ("Papel", "Paper"),
              "labels": {"": ("O mais pequeno em que cabem", "The smallest they fit"), "A3": ("A3", "A3"), "A2": ("A2", "A2"), "A1": ("A1", "A1"),
                         "A0": ("A0", "A0")}},
    "vents": {"type": "boolean", "default": False, "title": ("Ventilação em plantas próprias", "Ventilation on plans of its own"),
              "help": ("As plantas dos esgotos já mostram a ventilação. Ligue para a ter também à parte.",
                       "The drains' plans show the ventilation already. Turn on to have it apart too.")},
    "tables": {"type": "boolean", "default": True, "title": ("Com os quadros de cálculo", "With the calculation tables"),
               "help": ("Junta os quadros das redes que já têm cálculo e o esquema unifilar.",
                        "Adds the tables of the networks that are worked out and the single-line diagram.")},
    "again": {"type": "boolean", "default": False, "title": ("Fazer as folhas de novo", "Make the sheets anew"),
              "help": ("Substitui as folhas que esta automação fez e que não têm mais nada. Use para mudar a escala ou o papel. A arrumação que "
                       "lhes deu à mão perde-se.",
                       "Replaces the sheets this automation made that have nothing else. Use it to change the scale or the paper. The arrangement you "
                       "gave them by hand is lost.")}}
_MEP_AS_IT_IS = ("Como está", "As it is")
_MEP_LOOK = {
    "ink": {"type": "string", "enum": ["", "colour", "black"], "default": "", "title": ("Tinta", "Ink"),
            "labels": {"": _MEP_AS_IT_IS, "colour": ("A cores", "In colours"), "black": ("Só a preto", "Black only")}},
    "weight": {"type": "string", "enum": ["", "thin", "usual", "thick"], "default": "", "title": ("Espessura das linhas", "Line width"),
               "labels": {"": _MEP_AS_IT_IS, "thin": ("Finas", "Thin"), "usual": ("Habituais", "As usual"), "thick": ("Grossas", "Thick")}},
    "network": {"type": "string", "enum": ["", "cold", "hot", "drains", "vents", "rain", "reuse", "power", "telecom", "hvac", "solar", "gas"], "default": "",
                "title": ("Rede a mudar", "Network to change"),
                "labels": {"": ("Nenhuma", "None"), "cold": ("Água fria", "Cold water"), "hot": ("Água quente", "Hot water"),
                           "drains": ("Águas residuais", "Waste water"), "vents": ("Ventilação", "Ventilation"),
                           "rain": ("Águas pluviais", "Rainwater"), "reuse": ("Água não potável", "Non-potable water"), "power": ("Eletricidade", "Electricity"),
                           "telecom": ("Telecomunicações", "Telecommunications"), "hvac": ("Climatização", "Air conditioning"), "solar": ("Energia solar", "Solar energy"),
                           "gas": ("Gás", "Gas")},
                "help": ("A cor, a linha e as letras seguintes são desta rede.", "The colour, the line and the letters below are this network's.")},
    "colour": {"type": "string", "enum": ["", "blue", "red", "brown", "green", "teal", "purple", "orange", "grey", "black"], "default": "",
               "title": ("Cor", "Colour"),
               "labels": {"": _MEP_AS_IT_IS, "blue": ("Azul", "Blue"), "red": ("Vermelho", "Red"), "brown": ("Castanho", "Brown"),
                          "green": ("Verde", "Green"), "teal": ("Azul-petróleo", "Teal"), "purple": ("Roxo", "Purple"),
                          "orange": ("Laranja", "Orange"), "grey": ("Cinzento", "Grey"), "black": ("Preto", "Black")}},
    "line": {"type": "string", "enum": ["", "solid", "dashed", "dashdot", "dashdotdot", "hidden"], "default": "", "title": ("Linha", "Line"),
             "labels": {"": _MEP_AS_IT_IS, "solid": ("Contínua", "Whole"), "dashed": ("Tracejada", "Dashed"),
                        "dashdot": ("Traço e ponto", "Dash and dot"), "dashdotdot": ("Traço e dois pontos", "Dash and two dots"),
                        "hidden": ("Tracejado curto", "Short dashes")}},
    "letters": {"type": "string", "default": "", "maxLength": 4, "title": ("Letras das prumadas", "Risers' letters"),
                "help": ("Uma a quatro letras: com «D», as prumadas são D1, D2… Vazio fica como está.",
                         "One to four letters: with «D», the risers are D1, D2… Empty leaves them as they are.")},
    "reset": {"type": "boolean", "default": False, "title": ("Repor o habitual", "Back to the usual"),
              "help": ("Volta às cores, linhas e letras do programa. Enquanto estiver ligado, o resto deste quadro não conta.",
                       "Goes back to the program's colours, lines and letters. While it is on, the rest of this form does not count.")}}


# (0.730) tanks and pumps
def _mep_number(title, most, help_):
    return {"type": "integer", "default": 0, "minimum": -1, "maximum": most, "title": title, "help": help_}


_MEP_SUPPLY = {
    "scheme": {"type": "string", "enum": ["compare", "ground", "roof", "roof_pump", "both", "pump", "none"], "default": "compare",
               "title": ("Esquema", "Scheme"),
               "labels": {"compare": ("Comparar os esquemas", "Compare the schemes"),
                          "ground": ("Reservatório em baixo e bomba", "Tank below and pump"),
                          "roof": ("Reservatório elevado", "Raised tank"),
                          "roof_pump": ("Reservatório elevado e bomba", "Raised tank and pump"),
                          "both": ("Em baixo, bomba e elevado", "Below, pump and raised"),
                          "pump": ("Só bomba", "Pump only"), "none": ("Tirar os automáticos", "Remove the automatic ones")}},
    "occupants": _mep_number(("Ocupantes", "Occupants"), 5000, (
        "Quantas pessoas. 0: fica o do projeto. -1: apaga.", "How many people. 0: the project's stays. -1: clears it.")),
    "days": _mep_number(("Dias de autonomia", "Days of storage"), 60, (
        "Quantos dias a casa tem de viver da água guardada. 0: fica o do projeto. -1: apaga.",
        "How many days the house has to live on the water kept. 0: the project's stays. -1: clears it.")),
    "where": {"type": "string", "enum": ["outside", "buried", "inside"], "default": "outside",
              "title": ("Reservatório em baixo", "Lower tank"),
              "labels": {"outside": ("No exterior", "Outside"), "buried": ("Enterrado", "Buried"),
                         "inside": ("Num compartimento", "In a room")},
              "help": ("Num compartimento: técnico, garagem, arrumos ou lavandaria do piso térreo, junto a uma parede exterior.",
                       "In a room: a technical room, garage, storage room or laundry on the ground floor, by an outer wall.")},
    "water_side": _mep_choice(("A água entra pelo", "The water comes in at the"), _MEP_SIDES),
    "litres": _mep_number(("Litros por pessoa e dia", "Litres a person a day"), 500, (
        "0: fica o do projeto; sem ele conta 125, valor de partida do programa. -1: apaga.",
        "0: the project's stays; without it 125 is counted, the program's starting value. -1: clears it.")),
    "reserve": _mep_number(("Reserva específica (l)", "Specific reserve (l)"), 500000, (
        "Litros a mais que não são para gastar todos os dias. A água para incêndio é decidida pelo técnico de segurança: o "
        "programa não a calcula. 0: fica a do projeto. -1: apaga.",
        "More litres that are not for every day. The water for fire is the safety engineer's to decide: the program does not work it "
        "out. 0: the project's stays. -1: clears it.")),
    "growth": _mep_number(("Margem para crescer (%)", "Room to grow (%)"), 200, (
        "0: fica a do projeto. -1: apaga.", "0: the project's stays. -1: clears it.")),
    "fill_hours": _mep_number(("Encher em (horas)", "Fill in (hours)"), 24, (
        "Em quantas horas se enche, quando há água na rede. 0: fica o do projeto; sem ele conta 8. -1: apaga.",
        "In how many hours it fills, when there is water in the network. 0: the project's stays; without it 8 is counted. -1: clears it.")),
    "units": {"type": "string", "enum": ["", "1", "2"], "default": "", "title": ("Bombas", "Pumps"),
              "labels": {"": ("Como está", "As it is"), "1": ("Uma", "One"), "2": ("Duas, uma de reserva", "Two, one to spare")}}}


def _by_where(step_id, command, params):
    """Three steps for one command: on the active storey, on what is selected, or on everything — whichever the
    «Onde» input says."""
    def when(value):
        return {"when": {"input": "where", "op": "eq", "value": value}}
    return [(step_id + "_piso", command, dict(params, storeys=_ACTIVE), when("storey")),
            (step_id + "_selecao", command, dict(params, rooms={"$context": "selection"}, selected=True),
             when("selection")),
            (step_id, command, dict(params), when("all"))]


def _by_scope(step_id, command, params):
    """Two steps for one command: on every storey, or on the active one — whichever the «Onde» input says."""
    return [(step_id, command, dict(params), {"when": _ALL}),
            (step_id + "_piso", command, dict(params, storeys=_ACTIVE), {"when": _ONE})]


# key, (name pt, en), (about pt, en), category, inputs, steps
_FLOWS = (
    ("mobilar", ("Mobilar os compartimentos", "Furnish the rooms"),
     ("Coloca em cada quarto, sala e escritório o mobiliário do seu programa — cama, mesas de cabeceira e "
      "roupeiro; sofá com mesa de centro, móvel de TV em frente e poltrona; mesa de jantar com cadeiras; secretária "
      "—, deixando livres o espaço de uso de cada peça, as portas, as janelas e as passagens. O que colocou ou "
      "moveu à mão fica e conta. Correr outra vez não duplica. As medidas são recomendações ergonómicas, não "
      "exigências legais. As instalações sanitárias recebem as louças (banheira ou base de duche, sanita, "
      "lavatório, bidé) e as cozinhas a bancada com lava-loiça, placa, forno, máquina de lavar loiça e "
      "frigorífico. As outras funções ainda não têm programa: são ditas no resultado, não mobiladas.",
      "Places in each bedroom, living or dining room and home office the furniture of its programme — bed, bedside "
      "tables and wardrobe; sofa with its coffee table, the TV unit in front of it and an armchair; dining table "
      "with its chairs; desk —, keeping free each piece's use space, the doors, the windows and the ways through. "
      "What you placed or moved by hand stays and counts. Run again, nothing is doubled. The measures are ergonomic "
      "recommendations, not legal requirements. The bathrooms get their fixtures (a bath or a shower tray, a WC, a "
      "washbasin, a bidet) and the kitchens their bench with the sink, the hob, the oven, the dishwasher and the "
      "fridge. The other uses have no programme yet: they are said in the result, not furnished."),
     "furnishing", {"where": _WHERE, "bedroom": _BEDROOM, "bath": _BATH, "aim": _AIM, "who": _WHO,
                    "alternative": _ALT},
     _by_where("mobilar", "doc.furnish.rooms",
               {"objective": {"$input": "aim"}, "profile": {"$input": "who"}, "bedroom": {"$input": "bedroom"},
                "bath": {"$input": "bath"}, "alternative": {"$input": "alternative"}})),
    ("equipar_cozinhas", ("Equipar as cozinhas", "Fit out the kitchens"),
     ("Só as cozinhas: faz em cada uma a bancada à medida das paredes livres — em linha, em L num canto, ou em "
      "linha com o frigorífico noutra parede —, com móveis inferiores e bancada (tampo), lava-loiça e placa embutidos, forno "
      "por baixo da placa, exaustor por cima, máquina de lavar loiça ao lado do lava-loiça (quando cabe), "
      "frigorífico na ponta e móveis superiores (fora das janelas). Pela ordem de trabalho: frigorífico, "
      "lava-loiça, bancada de preparação, placa. Ficam livres 0,90 m à frente, as portas e as passagens; o "
      "lava-loiça vai, se puder, para debaixo da janela. São os móveis e aparelhos do programa, com as ligações "
      "de água, esgoto e eletricidade. Numa cozinha com 12 m² ou mais põe também uma mesa, se couber. As medidas "
      "são recomendações, não exigências legais.",
      "The kitchens only: each gets its bench made to its free walls — in a line, in an L round a corner, or in a "
      "line with the fridge on another wall —, with base units and a worktop, the sink and the hob set in it, the "
      "oven under the hob, a hood over it, the dishwasher beside the sink (when it fits), the fridge at its end "
      "and wall units (clear of the windows). In the order of work: fridge, sink, bench to prepare on, hob. 0.90 m "
      "in front of it, the doors and the ways stay free; the sink goes under the window when it can. They are the "
      "program's units and appliances, with their water, drain and power connections. A kitchen of 12 m² or more "
      "gets a table too, if it fits. The measures are recommendations, not legal requirements."),
     "furnishing", {"where": _WHERE, "upper": _UPPER, "who": _WHO, "alternative": _ALT},
     _by_where("equipar_cozinha", "doc.furnish.rooms",
               {"profile": {"$input": "who"}, "upper": {"$input": "upper"}, "uses": ["cozinha"],
                "alternative": {"$input": "alternative"}})),
    ("equipar_sanitarios", ("Equipar as instalações sanitárias", "Fit out the bathrooms"),
     ("Só as instalações sanitárias: põe em cada uma as louças do seu programa — banheira (ou base de duche, quando "
      "a banheira não cabe), sanita, lavatório e, havendo lugar, bidé ao lado da sanita; nas pequenas (menos de "
      "2,5 m², ou chamadas «lavabo», «serviço»), sanita e lavatório. São as louças do programa, com as ligações de "
      "água e esgoto: depois pode usar «Ligar à rede». Ficam livres a frente de cada louça, as folgas ao lado da "
      "sanita, as portas e as passagens; a sanita fica, se puder, fora da vista da porta, e as louças na mesma "
      "parede. As medidas são recomendações, não exigências legais.",
      "The bathrooms only: each gets the fixtures of its programme — a bath (or a shower tray, when the bath does "
      "not fit), a WC, a washbasin and, with room for it, a bidet beside the WC; the small ones (under 2.5 m², or "
      "called «lavabo», «serviço»), a WC and a washbasin. They are the program's fixtures, with their water and "
      "drain connections: «Ligar à rede» can follow. The front of each fixture, the clearances beside the WC, the "
      "doors and the ways stay free; the WC is kept out of the door's sight when it can be, and the fixtures on one "
      "wall. The measures are recommendations, not legal requirements."),
     "furnishing", {"where": _WHERE, "bath": _BATH, "who": _WHO, "alternative": _ALT},
     _by_where("equipar", "doc.furnish.rooms",
               {"profile": {"$input": "who"}, "bath": {"$input": "bath"}, "uses": ["sanitario"],
                "alternative": {"$input": "alternative"}})),
    ("verificar_mobiliario", ("Verificar circulação e colisões", "Check ways and collisions"),
     ("Vê o mobiliário que está em cada compartimento, seja de quem for: peças sobrepostas, no caminho de uma porta "
      "ou a tapar uma janela, peças sem espaço para serem usadas, sítios onde não se chega com a largura pedida. "
      "Não altera nada.",
      "Looks at the furniture standing in each room, whoever placed it: pieces over each other, in a door's way "
      "or shutting a window, pieces with no room to be used, places not reached with the width asked. It changes "
      "nothing."),
     "furnishing", {"where": _WHERE, "who": _WHO},
     _by_where("verificar", "doc.furnish.check", {"profile": {"$input": "who"}})),
    ("tirar_mobiliario", ("Tirar o mobiliário automático", "Remove the automatic furniture"),
     ("Tira as peças postas pela automação que ainda estão como ela as deixou. As que colocou, moveu ou alterou à "
      "mão ficam.",
      "Takes away the pieces the automation placed that are still as it left them. Those you placed, moved or "
      "changed by hand stay."),
     "furnishing", {"where": _WHERE},
     _by_where("tirar", "doc.furnish.clear", {})),
    ("trancar_pecas", ("Trancar as peças selecionadas", "Lock the selected pieces"),
     ("Tranca onde estão as peças selecionadas que a automação colocou: ao mobilar outra vez, ou ao pedir outra "
      "alternativa, ficam e o resto arruma-se à volta delas; «Tirar o mobiliário automático» também as deixa. "
      "Trancar uma peça de um conjunto (uma mesa de cabeceira, um móvel da bancada) mantém o conjunto todo. Com um "
      "ambiente selecionado, tranca todas as peças automáticas dele. As peças que colocou ou moveu à mão não "
      "precisam de cadeado: ficam sempre.",
      "Locks where they are the selected pieces the automation placed: furnishing again, or asking for another "
      "alternative, they stay and the rest is arranged round them; «Remove the automatic furniture» leaves them "
      "too. Locking one piece of a set (a bedside table, a unit of the bench) keeps the whole set. With a room "
      "selected, every automatic piece in it is locked. The pieces you placed or moved need no lock: they always "
      "stay."),
     "furnishing", {},
     [("trancar", "doc.furnish.lock", {"elements": {"$context": "selection"}, "locked": True, "selected": True})]),
    ("destrancar_pecas", ("Destrancar as peças selecionadas", "Unlock the selected pieces"),
     ("Tira o cadeado às peças selecionadas (ou a todas as do ambiente selecionado): a automação volta a poder "
      "arrumá-las ou tirá-las.",
      "Takes the lock off the selected pieces (or all those of the selected room): the automation can arrange them "
      "or take them away again."),
     "furnishing", {},
     [("destrancar", "doc.furnish.lock",
       {"elements": {"$context": "selection"}, "locked": False, "selected": True})]),
    ("mobilar_estudo", ("Mobilar o estudo prévio (Concepção)", "Furnish the concept"),
     ("Antes de gerar o BIM: experimenta em cada compartimento regularizado da aba «Concepção» o mobiliário da sua "
      "função, com o espaço de uso de cada peça e as passagens, e diz onde o equipamento não cabe. O resultado "
      "fica desenhado no quadro da Concepção (peças esquemáticas) e entra na validação. Não cria nada no modelo "
      "nem altera paredes, vãos ou limites. As medidas são recomendações ergonómicas, não exigências legais.",
      "Before the BIM is generated: tries in each regular room of the «Concept» tab the furniture of its "
      "function, with each piece's use space and the ways through, and says where the equipment does not fit. The "
      "result is drawn on the Concept's board (schematic pieces) and joins the validation. It makes nothing in the "
      "model and changes no wall, opening or limit. The measures are ergonomic recommendations, not legal "
      "requirements."),
     "furnishing", {"aim": _AIM, "who": _WHO},
     [("mobilar_estudo", "concept.furnish", {"objective": {"$input": "aim"}, "profile": {"$input": "who"}})]),
    ("acabar", ("Aplicar acabamentos", "Apply finishes"),
     ("Aplica a cada instalação sanitária e cozinha o perfil de acabamento da sua função: pavimento, paredes, teto, "
      "rodapé e as zonas que o equipamento pede — na base de duche ou na banheira, o revestimento das paredes até "
      "ao teto; na bancada da cozinha, do tampo até aos móveis superiores. Cada zona é um revestimento na face da "
      "parede virada para o compartimento, com as portas e as janelas descontadas, e segue a parede. Correr outra "
      "vez não duplica; o que alterou à mão ou trancou fica. Os compartimentos correntes (quartos, salas, "
      "circulações, escritórios, e os de função não indicada) ficam com pavimento, rodapé e reboco com pintura "
      "branca — só a pintura onde a parede já tem reboco nas suas camadas. Os de função especializada "
      "(lavandarias, garagens, áreas técnicas, saúde…) são ditos, não acabados. Um teto falso (gesso cartonado, "
      "hidrófugo ou modular) à altura escolhida: as paredes acabam debaixo dele, e o que ele encontra (vigas, "
      "condutas, vãos, luminárias) é dito, nunca mudado." + _FIN_ABOUT[0],
      "Applies to each bathroom and kitchen the finish profile of its use: floor, walls, ceiling, skirting and the "
      "zones its equipment asks for — at a shower tray or a bath, the walls' finish to the ceiling; at a kitchen's "
      "bench, from its top to the wall units. Each zone is a finish on the face of the wall that looks into the "
      "room, the doors and windows taken off, and it follows the wall. Run again, nothing is doubled; what you "
      "changed by hand or locked stays. The ordinary rooms (bedrooms, living rooms, corridors, offices, and those "
      "of no use given) get a floor, a skirting and a render with white paint — the paint only where the wall has "
      "a render in its own layers. Rooms of a specialised use (laundries, garages, plant rooms, healthcare…) are "
      "said, not finished. A false ceiling (plasterboard, moisture-resistant or modular) at the height chosen: the "
      "walls end under it, and what it meets (beams, ducts, openings, lights) is said, never moved." + _FIN_ABOUT[1]),
     "finishing", {"where": _WHERE, "walls": _FIN_WALLS, "height": _FIN_HEIGHT, "behind": _FIN_BEHIND,
                   "profile": _FIN_PROFILE, "false_ceiling": _FIN_FALSE, "ceiling_height": _FIN_FALSE_HEIGHT,
                   "layout": _FIN_LAYOUT},
     _by_where("acabar", "doc.finish.rooms",
               {"mode": {"$input": "walls"}, "wall_height": {"$input": "height"}, "behind": {"$input": "behind"},
                "profile": {"$input": "profile"}, "false_ceiling": {"$input": "false_ceiling"},
                "ceiling_height": {"$input": "ceiling_height"}, "layout": {"$input": "layout"}})),
    ("atualizar_acabamentos", ("Atualizar os acabamentos", "Update the finishes"),
     ("Refaz os acabamentos dos compartimentos já acabados, cada um com o perfil e as opções com que foi acabado: "
      "só as zonas que mudaram (a base de duche mudou de sítio, a bancada cresceu) são refeitas; as outras ficam o "
      "elemento que eram. O que alterou à mão ou trancou fica.",
      "Makes again the finishes of the rooms finished before, each with the profile and options it was finished "
      "with: only the zones that changed (the shower tray moved, the bench grew) are made again; the others stay "
      "the elements they are. What you changed by hand or locked stays."),
     "finishing", {"where": _WHERE},
     _by_where("atualizar", "doc.finish.rooms", {"update": True})),
    ("verificar_acabamentos", ("Verificar os acabamentos", "Check the finishes"),
     ("Compara os acabamentos de cada compartimento com o que o perfil pede agora: em dia ou desatualizados (o "
      "equipamento ou o compartimento mudou), revestimentos repetidos, um trancado por cima do que o perfil pede, "
      "compartimentos por acabar ou sem perfil. Não altera nada.",
      "Sets each room's finishes against what its profile asks for now: up to date or not (the equipment or the "
      "room changed), finishes doubled, a locked one over what the profile asks for, rooms not finished or with no "
      "profile. It changes nothing."),
     "finishing", {"where": _WHERE},
     _by_where("verificar_acabamentos", "doc.finish.check", {})),
    ("quantidades_acabamentos", ("Quantidades dos acabamentos", "Finish quantities"),
     ("Mede os acabamentos automáticos por compartimento e por acabamento: área assente (vãos descontados), área "
      "bruta, área a comprar (cada peça cortada conta como inteira, sem margem de quebras nem embalagens), peças "
      "inteiras e cortadas, juntas, comprimento de rodapé. A cola e o betume são estimados por um valor genérico; "
      "a tinta fica indeterminada enquanto o material não tiver rendimento. Onde a ficha técnica do material diz o "
      "rendimento, o preço unitário e a unidade, dá o consumo e o custo estimado (não é um orçamento). Não altera "
      "nada.",
      "Measures the automatic finishes by room and by finish: area laid (openings taken off), gross area, area to "
      "buy (each cut piece counts whole, no breakage margin nor packs), pieces whole and cut, joints, skirting "
      "length. Glue and grout are estimated by a generic figure; paint stays not known while the material has no "
      "yield. Where the material's technical sheet gives the yield, the unit price and the unit, the consumption "
      "and the estimated cost (not a bill of quantities). It changes nothing."),
     "finishing", {"where": _WHERE},
     _by_where("quantidades", "doc.finish.quantities", {})),
    ("comparar_paginacoes", ("Comparar paginações", "Compare tile layouts"),
     ("Para o pavimento de cada compartimento, compara onde começar as peças: continuidade com o resto do piso, "
      "menor desperdício, menor número de cortes, simétrica, alinhada com as portas, alinhada com o equipamento, "
      "melhor composição visual — com as peças inteiras e cortadas, o corte mais estreito, a área a comprar e a "
      "sobra de cada uma. Os cortes mais estreitos do que o mínimo do acabamento ficam de fora. Não altera nada: "
      "para usar uma, «Aplicar acabamentos» com essa «Paginação».",
      "For each room's floor, compares where to start the pieces: continuity with the rest of the storey, least "
      "waste, fewest cuts, symmetric, aligned with the doors, aligned with the equipment, best visual composition "
      "— with the whole and cut pieces, the narrowest cut, the area to buy and what is left over of each. Cuts "
      "narrower than the finish's minimum are left out. It changes nothing: to use one, «Apply finishes» with "
      "that «Tile layout»."),
     "finishing", {"where": _WHERE},
     _by_where("comparar_paginacoes", "doc.finish.tiling", {})),
    ("acabar_estudo", ("Acabamentos do estudo prévio (Concepção)", "Finishes of the concept"),
     ("Antes de gerar o BIM: dá a cada compartimento regularizado da aba «Concepção» o perfil de acabamentos da sua "
      "função (os que já têm um guardam-no, com o pavimento e a parede de destaque escolhidos) e estima as áreas — "
      "pavimento, paredes sem as portas e as janelas, rodapé, teto. O quadro mostra a cor e a esquadria dos "
      "pavimentos e as paredes de destaque. É uma estimativa: o BIM volta a medir com as paredes reais. Não cria "
      "nada no modelo.",
      "Before the BIM is generated: gives each regular room of the «Concept» tab the finish profile of its use "
      "(those that have one keep it, with the floor and the accent wall chosen) and estimates the areas — floor, "
      "walls less the doors and windows, skirting, ceiling. The board shows the floors' colour and joints and the "
      "accent walls. It is an estimate: the BIM measures again from the real walls. It makes nothing in the "
      "model."),
     "finishing", {},
     [("acabar_estudo", "concept.finish", {})]),
    ("acabar_bim_do_estudo", ("Acabar no BIM o estudo prévio", "Finish the concept in BIM"),
     ("Depois de «Gerar BIM» na aba «Concepção»: aplica nos ambientes gerados os acabamentos escolhidos no estudo — "
      "perfil, pavimento, parede de destaque —, sobre as paredes, portas e janelas reais, sem nada para escolher "
      "outra vez, e compara as áreas do modelo com as estimadas (vale o modelo). Correr outra vez não duplica.",
      "After «Generate BIM» in the «Concept» tab: lays in the rooms generated the finishes chosen in the study — "
      "profile, floor, accent wall —, on the real walls, doors and windows, with nothing to choose again, and sets "
      "the model's areas beside the estimate (the model counts). Run again, it makes nothing twice."),
     "finishing", {},
     [("acabar_bim_do_estudo", "concept.finish.to_bim", {})]),
    ("substituir_materiais", ("Substituir materiais", "Replace materials"),
     ("Substitui um material por outro — por exemplo o genérico do estudo prévio pelo produto escolhido: em todo o "
      "projeto (camadas dos tipos e dos elementos, revestimentos, cores) e no que se fizer depois, só nos "
      "revestimentos, ou só nos compartimentos selecionados. As quantidades, o custo e a verificação passam a ler a "
      "ficha técnica do novo. O material antigo fica no projeto. Ctrl+Z desfaz.",
      "Replaces a material by another — the study's generic one by the product chosen, for instance: in the whole "
      "project (the types' and the elements' layers, the finishes, the colours) and in what is made later, in the "
      "finishes only, or in the selected rooms only. The quantities, the cost and the check then read the new one's "
      "technical sheet. The old material stays in the project. Ctrl+Z undoes it."),
     "finishing", {"old": _SWAP_OLD, "new": _SWAP_NEW, "where": _SWAP_WHERE},
     [("substituir", "doc.material.replace", {"old": {"$input": "old"}, "new": {"$input": "new"}, "where": "all"},
       {"when": {"input": "where", "op": "eq", "value": "all"}}),
      ("substituir_revestimentos", "doc.material.replace",
       {"old": {"$input": "old"}, "new": {"$input": "new"}, "where": "finishes"},
       {"when": {"input": "where", "op": "eq", "value": "finishes"}}),
      ("substituir_selecao", "doc.material.replace",
       {"old": {"$input": "old"}, "new": {"$input": "new"}, "rooms": {"$context": "selection"}, "selected": True},
       {"when": {"input": "where", "op": "eq", "value": "selection"}})]),
    ("plantas_acabamentos", ("Plantas de acabamentos", "Finish plans"),
     ("Faz, para cada piso com compartimentos acabados pela automação, a planta de acabamentos numa folha: os "
      "compartimentos pintados pela cor do pavimento, os códigos de cada um (P pavimento, Rd rodapé, R paredes, "
      "T teto) e a legenda; e o mapa de acabamentos noutra folha (cada código com o acabamento, a espessura, "
      "os compartimentos e a área). Correr outra vez não duplica as folhas: põe as plantas em dia.",
      "Makes, for each storey with rooms finished by the automation, the finish plan on a sheet: the rooms "
      "coloured by their floor, each one's codes (P floor, Rd skirting, R walls, T ceiling) and the legend; and the "
      "finishes schedule on another sheet (each code with its finish, thickness, rooms and area). Run "
      "again, the sheets are not doubled: the plans are brought up to date."),
     "finishing", {"scope": _SCOPE},
     _by_scope("plantas_acabamentos", "doc.finish.plans", {})),
    ("alcados_interiores", ("Alçados interiores", "Interior elevations"),
     ("Faz, para cada compartimento acabado pela automação, um alçado de cada parede visto de dentro (A, B, C… "
      "a começar pela que dá para sul), com os acabamentos pintados pela cor do seu código, os códigos (R paredes, "
      "Rd rodapé) e as alturas onde mudam; numa folha do compartimento, com a tabela dos seus acabamentos. As "
      "marcas dos alçados aparecem na planta de acabamentos. Correr outra vez não duplica as folhas: põe os "
      "alçados em dia.",
      "Makes, for each room finished by the automation, an elevation of each wall seen from inside (A, B, C… "
      "starting with the one facing south), with the finishes coloured by their code, the codes (R walls, Rd "
      "skirting) and the heights where they change; on a sheet of the room's, with its finishes table. The "
      "elevations' marks show on the finish plan. Run again, the sheets are not doubled: the elevations are "
      "brought up to date."),
     "finishing", {"where": _WHERE},
     _by_where("alcados_interiores", "doc.finish.elevations", {})),
    ("tirar_acabamentos", ("Tirar os acabamentos automáticos", "Remove the automatic finishes"),
     ("Tira os revestimentos que a automação aplicou. Os que alterou à mão ou trancou ficam.",
      "Takes away the finishes the automation applied. Those you changed by hand or locked stay."),
     "finishing", {"where": _WHERE},
     _by_where("tirar_acabamentos", "doc.finish.clear", {})),
    ("trancar_acabamentos", ("Trancar os acabamentos selecionados", "Lock the selected finishes"),
     ("Tranca os revestimentos automáticos selecionados (ou todos os do ambiente selecionado): ficam como estão "
      "quando aplicar ou atualizar outra vez, e «Tirar os acabamentos automáticos» também os deixa.",
      "Locks the selected automatic finishes (or all those of the selected room): they stay as they are when "
      "applying or updating again, and «Remove the automatic finishes» leaves them too."),
     "finishing", {},
     [("trancar_acabamentos", "doc.finish.lock", {"elements": {"$context": "selection"}, "locked": True,
                                                  "selected": True})]),
    ("destrancar_acabamentos", ("Destrancar os acabamentos selecionados", "Unlock the selected finishes"),
     ("Tira o cadeado aos revestimentos selecionados (ou a todos os do ambiente selecionado).",
      "Takes the lock off the selected finishes (or all those of the selected room)."),
     "finishing", {},
     [("destrancar_acabamentos", "doc.finish.lock", {"elements": {"$context": "selection"}, "locked": False,
                                                     "selected": True})]),
    ("estrategia_estrutural", ("Configurar a estratégia estrutural", "Set the structural strategy"),
     ("Guarda no projeto o que se quer da estrutura: o objetivo (define o vão máximo entre apoios e quanto pesa um "
      "pilar solto dentro de um compartimento), o contexto de construção (com controlo de qualidade limitado o "
      "traçado fica mais simples e regular, com vãos mais curtos, e os ensaios em falta são ditos — nenhum "
      "coeficiente de segurança é alterado), o vão máximo à mão e os tipos de pilar e de viga com que o traçado é "
      "desenhado. O que ficar vazio mantém-se. Não gera nada." + _ST_ABOUT[0],
      "Keeps in the project what is wanted of the structure: the intent (it sets the span between supports and how "
      "much a column standing free in a room counts), the building context (under limited control of quality the "
      "layout is simpler and more regular, with shorter spans, and the missing tests are said — no safety factor "
      "is changed), the span by hand and the column and beam types the layout is drawn with. What is left empty "
      "stays. It generates nothing." + _ST_ABOUT[1]),
     "structure", dict(_ST_INPUTS),
     [("estrategia", "doc.structure.strategy", dict(_ST_PARAMS))]),
    ("analisar_arquitetura", ("Analisar a arquitetura", "Analyse the architecture"),
     ("Lê todos os pisos de uma vez e diz o que o gerador vê: paredes exteriores, interiores e soltas; os "
      "encontros de paredes (onde os pilares são preferidos); portas e janelas, passagens, escadas e garagens "
      "(onde não podem ficar); os pilares que já lá estão; as linhas de apoio e os painéis de laje com o seu vão; "
      "e os dados em falta para que alguma coisa possa ser dada como verificada. Não altera nada.",
      "Reads every storey at once and says what the generator sees: external, inner and loose walls; the wall "
      "junctions (where columns are preferred); doors and windows, ways through, stairs and garages (where they "
      "may not stand); the columns that are there; the support lines and the bays of slab with their span; and "
      "the data missing before anything can be called verified. It changes nothing."),
     "structure", {},
     [("analisar", "doc.structure.analyse", {})]),
    ("zonas_estruturais", ("Definir zonas estruturais", "Set structural zones"),
     ("Fecha os ambientes selecionados a pilares soltos (nenhum pilar do piso de cima desce para dentro deles), "
      "abre-os (por exemplo um átrio onde um pilar é aceite) ou devolve-os à regra da sua função: circulações, "
      "entradas, escadas e garagens ficam livres; nos outros, um pilar solto é avisado. Os pilares dentro das "
      "paredes à volta do ambiente não dependem da zona. Gere a estrutura outra vez depois.",
      "Closes the selected rooms to free columns (no column of the storey above comes down into them), opens them "
      "(a hall where a column is accepted, for instance) or gives them back to their use's rule: ways through, "
      "entrances, stairs and garages are kept clear; in the others a free column is told. Columns inside the "
      "walls round the room are not a matter of its zone. Generate the structure again after."),
     "structure", {"kind": _ST_ZONE},
     [("zonas", "doc.structure.zone", {"rooms": {"$context": "selection"}, "selected": True,
                                       "kind": {"$input": "kind"}})]),
    ("gerar_estrutura", ("Gerar a estrutura automática", "Generate the structure"),
     ("Propõe os pilares e as vigas de uma estrutura reticulada para todos os pisos em conjunto, a partir das "
      "paredes: as exteriores e as interiores necessárias para que nenhum painel de laje passe o vão máximo são "
      "as linhas de apoio; um pilar em cada extremo de linha e os menos possíveis entre eles, primeiro nos "
      "encontros de paredes e nunca numa porta ou janela; cada pilar desce por todos os pisos de baixo — onde "
      "ficaria solto num compartimento é avisado; onde não pode ficar (uma porta ou janela, uma passagem, um "
      "ambiente fechado) pára e nasce numa viga de transição do piso de baixo — a viga da própria linha por cima "
      "da porta, ou uma viga de parede a parede com um pilar em cada ponta —, dita como aviso: a viga de transição "
      "tem de ser calculada pelo engenheiro (se não houver onde a pôr, é dito como erro); uma viga entre pilares "
      "vizinhos de cada linha; e uma laje por cima de cada piso, até à face das vigas das fachadas, com a "
      "espessura do tipo escolhido, aberta onde passam as escadas e os elevadores (onde já há uma laje sua, fica "
      "a sua; não se faz a laje do piso térreo). Não altera paredes, portas, janelas nem "
      "compartimentos. Correr outra vez regenera sem duplicar: o que colocou, moveu, mudou de secção ou trancou "
      "fica e o traçado contorna-o." + _ST_ABOUT[0],
      "Proposes the columns and beams of a framed structure for every storey together, from the walls: the "
      "external ones and the inner ones needed to keep every bay of slab under the span are the support lines; a "
      "column at each end of a line and as few as possible between, at the wall junctions first and never in a "
      "door or a window; each column goes down through every storey under it — where it would stand free in a "
      "room that is told; where it may not stand (a door or a window, a way through, a closed room) it stops and "
      "starts on a transfer beam of the storey under it — the line's own beam over the door, or a beam from wall "
      "to wall with a column at each end —, said as a warning: a transfer beam is the engineer's to design (nowhere "
      "to put one: said as an error); a beam between neighbouring columns of each line; and a slab over each "
      "storey, out to the face of the façades' beams, as thick as the type chosen, opened where the stairs and the "
      "elevators go through (where a slab of yours is there, yours stays; the ground floor's own slab is not "
      "made). No wall, door, window or room is changed. Run "
      "again it is made again without doubling: what you placed, moved, gave another section or locked stays and "
      "the layout goes round it." + _ST_ABOUT[1]),
     "structure", dict(_ST_INPUTS),
     [("gerar", "doc.structure.generate", dict(_ST_PARAMS))]),
    ("verificar_estrutura", ("Verificar conflitos da estrutura", "Check the structure's conflicts"),
     ("Compara a estrutura gerada com a arquitetura como está agora: em dia ou desatualizada (uma parede mudou, "
      "pôs uma porta, acrescentou um piso), e o que não encaixa — pilares que nascem em viga de transição ou "
      "que não podem descer, soltos num "
      "compartimento ou dentro de um vão, vigas e painéis de laje acima do vão máximo, pilares muito juntos ou "
      "mais largos do que a parede. Só geometria: nenhum elemento é dimensionado. Não altera nada.",
      "Sets the generated structure against the architecture as it is now: up to date or not (a wall changed, a "
      "door placed, a storey added), and what does not fit — columns that start on a transfer beam or cannot go "
      "down, standing free in a room "
      "or in an opening, beams and bays of slab over the span, columns too near each other or wider than their "
      "wall. Geometry only: no member is sized. It changes nothing."),
     "structure", {},
     [("verificar_estrutura", "doc.structure.check", {})]),
    ("continuidade_vertical", ("Verificar a continuidade vertical", "Check vertical continuity"),
     ("Olha para todos os pilares do projeto, feitos pela automação ou por si: cada um que não nasça no nível mais "
      "baixo tem de ter por baixo um pilar no mesmo sítio ou uma parede marcada como resistente. Diz os que estão "
      "desalinhados (e quanto), os que nascem em cima de uma viga (viga de transição: qual e com que vão) e os que "
      "não têm nada por baixo. Não altera nada e não dimensiona.",
      "Looks at every column of the project, made by the automation or by you: each one that does not start at "
      "the lowest level must have under it a column in the same place or a wall marked load-bearing. It says "
      "those out of place (and how far), those that start on a beam (a transfer beam: which, and its span) and "
      "those with nothing under. It changes nothing and sizes nothing."),
     "structure", {},
     [("continuidade", "doc.structure.continuity", {})]),
    ("trancar_estrutura", ("Trancar os pilares e vigas selecionados", "Lock the selected columns and beams"),
     ("Tranca os pilares e as vigas automáticos selecionados: ao gerar outra vez ficam como estão e o traçado "
      "contorna-os; «Tirar a estrutura automática» também os deixa. Os que colocou ou moveu à mão não precisam de "
      "cadeado: ficam sempre.",
      "Locks the selected automatic columns and beams: generating again they stay as they are and the layout "
      "goes round them; «Remove the automatic structure» leaves them too. Those you placed or moved need no lock: "
      "they always stay."),
     "structure", {},
     [("trancar_estrutura", "doc.structure.lock", {"elements": {"$context": "selection"}, "locked": True,
                                                   "selected": True})]),
    ("destrancar_estrutura", ("Destrancar os pilares e vigas selecionados", "Unlock the selected columns and beams"),
     ("Tira o cadeado aos pilares e às vigas selecionados: a automação volta a poder refazê-los ou tirá-los.",
      "Takes the lock off the selected columns and beams: the automation can make them again or take them away."),
     "structure", {},
     [("destrancar_estrutura", "doc.structure.lock", {"elements": {"$context": "selection"}, "locked": False,
                                                      "selected": True})]),
    ("tirar_estrutura", ("Tirar a estrutura automática", "Remove the automatic structure"),
     ("Tira os pilares e as vigas que a automação fez. Os que alterou à mão ou trancou ficam; os seus nunca são "
      "tocados.",
      "Takes away the columns and beams the automation made. Those you changed by hand or locked stay; yours are "
      "never touched."),
     "structure", {},
     [("tirar_estrutura", "doc.structure.clear", {})]),
    # (0.722) AutoMEP: docs/ARQSYNTH_AUTOMEP.md
    ("configurar_instalacoes", ("Configurar instalações", "Set up the services"),
     ("Guarda no projeto o que se sabe do local: de onde vem a água, com que pressão, para onde vão os esgotos, a "
      "alimentação elétrica, quantas pessoas, a chuva, o calor e o frio lá fora, o sol e a eletricidade de um ano, o gás, a exposição ao mar. Tudo começa «por indicar» e o que falta é sempre "
      "dito: nenhum valor é presumido. O resultado diz o que esses dados obrigam a estudar. Não gera nenhuma rede.",
      "Keeps in the project what is known of the place: where the water comes from and at what pressure, where the "
      "drains go, the electrical supply, how many people, the rain, the heat and the cold outside, the sun and the electricity of a year, the gas, the exposure to the sea. Everything starts «not said» and "
      "what is missing is always told: no value is taken for granted. The result says what the data asks to be "
      "studied. It generates no network."),
     "mep", dict(_MEP_INPUTS),
     [("configurar", "doc.mep.configure", {k: {"$input": k} for k in _MEP_INPUTS})]),
    ("analisar_necessidades", ("Analisar necessidades técnicas", "Analyse the services needed"),
     ("Lê o edifício inteiro e diz, ambiente a ambiente, o que os equipamentos que lá estão pedem: água fria e "
      "quente, esgoto, gás, eletricidade — e quantas dessas ligações já estão feitas. Diz também o que falta "
      "(instalação sanitária sem louças, cozinha sem lava-loiça, água quente sem aparelho que a produza, ambientes "
      "sem luz ou sem janela) e os dados do local por indicar. Um ambiente sem equipamentos não pede redes. Não "
      "altera nada.",
      "Reads the whole building and says, room by room, what the equipment in it asks for: cold and hot water, "
      "drains, gas, electricity — and how many of those connections are made. It also says what is missing (a "
      "bathroom with no fixtures, a kitchen with no sink, hot water nothing makes, rooms with no light or no "
      "window) and the place's data not said. A room with no equipment asks for no network. It changes nothing."),
     "mep", {}, [("necessidades", "doc.mep.needs", {})]),
    ("gerar_aguas_esgotos", ("Gerar águas e esgotos", "Generate water and drainage"),
     ("Faz as redes do edifício inteiro, com todos os pisos juntos, a partir das louças e dos equipamentos que já lá "
      "estão: prumadas de esgoto comuns aos pisos, água fria desde o lado por onde entra até cada ambiente, água quente "
      "a partir do aparelho que a produz, coletores enterrados com pendente até ao lado por onde saem, e cada louça "
      "ligada. Os tubos seguem os corredores e as paredes e contornam os pilares. Sem dizer os lados, a rede começa numa "
      "ponta aberta e as prumadas ficam sem coletor. As prumadas sobem até ao ar livre e o coletor leva as suas caixas de "
      "visita. Correr outra vez refaz sem duplicar; uma rede que trancou, moveu ou "
      "completou à mão fica como está. No fim calcula os diâmetros, se o deixar ligado. É uma proposta de concepção: não "
      "fura nada.",
      "Makes the networks of the whole building, every storey together, from the fixtures and equipment already there: "
      "drainage stacks shared by the storeys, cold water from the side it comes in by to each room, hot water from what "
      "makes it, buried collectors falling to the side they leave by, and every fixture joined. The pipes follow the "
      "corridors and the walls and go round the columns. With the sides not said, the network starts at an open end and "
      "the stacks have no collector. The stacks go up to the open air and the collector gets its inspection chambers. Running "
      "it again makes it again without doubling; a network you locked, moved or "
      "completed by hand stays as it is. At the end it works out the diameters, if you leave that on. It is a conceptual "
      "proposal: nothing is drilled."),
     "mep", dict(_MEP_WATER, **_MEP_CHOSEN, size=_MEP_THEN_SIZE, pieces=_MEP_WITH_PIECES),
     [("aguas", "doc.mep.water.generate", {k: {"$input": k} for k in [*_MEP_WATER, *_MEP_CHOSEN]}),
      ("diametros", "doc.mep.size", {"what": {"$input": "what"}},
       {"when": {"input": "size", "op": "eq", "value": True}}),
      ("pecas", "doc.mep.pieces.generate", {}, {"when": {"input": "pieces", "op": "eq", "value": True}})]),
    # (0.739) the pieces with the shape of real ones
    ("detalhar_pecas", ("Detalhar as peças das redes", "Detail the networks' pieces"),
     ("Dá forma real às peças de todas as redes. As curvas, os tês, as forquilhas e as reduções ganham as uniões aos tubos. Nas águas põe os registos: à entrada, em "
      "cada compartimento, antes dos autoclismos, das máquinas e do aparelho de água quente, com as válvulas de retenção e de segurança do termoacumulador. Nas prumadas "
      "põe as bocas de limpeza e os chapéus. As peças seguem o tubo quando ele muda. O que moveu, apagou ou trancou fica. Os diâmetros e os cálculos não mudam. Os lugares "
      "seguem a prática corrente e as medidas não são de nenhum fabricante: ambos a confirmar pelo projetista. Um só Ctrl+Z desfaz.",
      "Gives every network's pieces their real shape. The bends, tees, wyes and reducers get their joints to the pipes. On the water it puts the valves: where it comes in, in "
      "each room, before the cisterns, the machines and the water heater, with the storage heater's check and safety valves. On the stacks it puts the cleanouts and the "
      "cowls. The pieces go with the pipe when it changes. What you moved, deleted or locked stays. The diameters and the calculations do not change. The places are the "
      "usual practice and the measures are of no maker: both to be confirmed by the engineer. One Ctrl+Z undoes it."),
     "mep", dict(_MEP_PIECES), [("pecas", "doc.mep.pieces.generate", {k: {"$input": k} for k in _MEP_PIECES})]),
    ("por_peca", ("Pôr um registo no tubo", "Put a valve on the pipe"),
     ("Selecione um ou mais tubos e escolha a peça: fica a meio de cada um. Depois mova-a ao longo do tubo com o rato. É sua: a automação conta com ela e nunca a tira.",
      "Select one or more pipes and choose the piece: it goes half way along each. Then move it along the pipe with the mouse. It is yours: the automation counts on it and never "
      "takes it away."),
     "mep", dict(_MEP_PIECE), [("por_peca", "doc.mep.pieces.add", {"pipe": {"$context": "selection"}, "kind": {"$input": "kind"}, "selected": True})]),
    ("estado_pecas", ("Estado das peças", "State of the pieces"),
     ("Conta as curvas, os tês, as forquilhas e as reduções de cada rede por diâmetro. Diz que registos há e a que louças cada um corta a água. No fim diz o que falta: um "
      "aparelho sem registo, um termoacumulador sem válvula de segurança, uma prumada sem boca de limpeza. Não muda nada.",
      "Counts each network's bends, tees, wyes and reducers by diameter. Tells the valves there are and the fixtures each shuts the water to. At the end it says what is missing: a "
      "fixture with no valve, a storage heater with no safety valve, a stack with no cleanout. Changes nothing."),
     "mep", {}, [("estado", "doc.mep.pieces.state", {})]),
    ("comparar_redes", ("Comparar alternativas das redes", "Compare the networks' alternatives"),
     ("Estuda as maneiras de organizar as águas e os esgotos deste edifício e mostra, lado a lado, a que cada prioridade "
      "prefere: economia, equilibrada, fácil de executar, fácil de manter e elevado desempenho. Cada uma é feita e "
      "calculada à parte, para medir nos próprios tubos: comprimentos e diâmetros, curvas e tês, paredes e lajes "
      "atravessadas, conflitos, pressão pedida e espera pela água quente. Diz qual recomenda e porquê, e o que não pode "
      "avaliar. O projeto fica como está até aceitar uma. Demora de alguns segundos a um ou dois minutos.",
      "Studies the ways of organising this building's water and drainage and shows, side by side, the one each priority "
      "prefers: economy, balanced, easy to build, easy to maintain and high performance. Each is made and sized apart, to "
      "measure on the pipes themselves: lengths and diameters, bends and tees, walls and slabs gone through, conflicts, "
      "the pressure asked for and the wait for hot water. It says which it recommends and why, and what it cannot judge. "
      "The project stays as it is until you accept one. It takes from some seconds to a minute or two."),
     "mep", dict(_MEP_WATER),
     [("comparar", "doc.mep.alternatives", {k: {"$input": k} for k in _MEP_WATER})]),
    # (0.731) the drains from the fixtures to where they go: ventilation, inspection chambers, connection
    ("esgotos_rua", ("Esgotos até à rua", "Drains to the street"),
     ("Leva os esgotos das louças até ao ponto de ligação. Sobe cada prumada até ao ar livre, à altura que a cobertura, o terraço e "
      "as janelas próximas pedem. Põe as caixas de visita nas curvas, nas uniões, à saída e de 15 em 15 m, e começa o ramal de ligação "
      "à rede pública. Calcula os diâmetros. No fim diz se os esgotos chegam à rede por gravidade, o que falta saber e o que estudar "
      "quando não chegam: a pendente nunca é reduzida para caber. Fossas e estações elevatórias não são dimensionadas. O que é "
      "seu, moveu ou trancou fica.",
      "Takes the drains from the fixtures to where they connect. Each stack goes up to the open air, as high as the roof, the terrace "
      "and the windows near it ask for. Inspection chambers go at the bends, at the joints, where the drains leave and every 15 m, and "
      "the connection to the public network is begun. It works out the diameters. At the end it says whether the drains get to the "
      "network by their own weight, what is not known and what to study when they do not: the slope is never cut to make them fit. "
      "Septic tanks and lifting stations are not sized. What is yours, what you moved or locked stays."),
     "mep", dict(_MEP_OUT),
     [("dados", "doc.mep.configure", {k: {"$input": k} for k in ("sewer", "sewer_out", "sewer_depth", "terrace")}),
      ("esgotos", "doc.mep.water.generate", {"what": "drains", "sewer_side": {"$input": "sewer_side"}}),
      ("caixas", "doc.mep.sewer.chambers", {"own": True}, {"when": {"input": "own", "op": "eq", "value": True}}),
      ("diametros", "doc.mep.size", {"what": "drains"}),
      ("saida_esgotos", "doc.mep.sewer.state", {})]),
    # (0.730) the water kept and raised: one automation, that compares the ways there are until one is chosen
    ("reservatorio_bomba", ("Reservatório e bomba", "Tank and pump"),
     ("Para redes com cortes, sem pressão ou sem rede. Com «Comparar» diz, para cada esquema, quanta água guarda, o que mede e pesa, "
      "o que a bomba tem de dar ou que pressão a altura dá, e porque não serve aqui; não muda nada. Escolhido um esquema, põe o "
      "reservatório e a bomba no modelo, passa por eles a rede de água, calcula os diâmetros e diz o que falta. O volume sai das "
      "pessoas e dos dias que indicar. Sem a curva do fabricante a bomba fica só especificada: caudal e altura. O que pesa sobre a "
      "estrutura é sempre assinalado para verificação. O que é seu, moveu ou trancou fica.",
      "For networks with cuts, with little pressure or with no network. With «Compare» it says, for each scheme, how much water it "
      "keeps, what it measures and weighs, what the pump has to give or what pressure the height gives, and why it does not do here; "
      "it changes nothing. With a scheme chosen, it puts the tank and the pump in the model, takes the water network through them, "
      "works out the diameters and says what is missing. The volume comes from the people and the days you give. Without the maker's "
      "curve the pump is only specified: flow and head. What weighs on the structure is always told to need checking. What is yours, "
      "what you moved or locked stays."),
     "mep", dict(_MEP_SUPPLY),
     [("comparar_esquemas", "doc.mep.supply.options", {k: {"$input": k} for k in _MEP_SUPPLY if k not in ("scheme", "units")},
       {"when": {"input": "scheme", "op": "eq", "value": "compare"}}),
      ("por_no_modelo", "doc.mep.supply.place", {k: {"$input": k} for k in _MEP_SUPPLY},
       {"when": {"input": "scheme", "op": "ne", "value": "compare"}}),
      ("aguas", "doc.mep.water.generate", {"what": "water"}, {"when": {"input": "scheme", "op": "ne", "value": "compare"}}),
      ("diametros", "doc.mep.size", {"what": "water"}, {"when": {"input": "scheme", "op": "ne", "value": "compare"}}),
      ("estado_reservatorio", "doc.mep.supply.state", {}, {"when": {"input": "scheme", "op": "ne", "value": "compare"}})]),
    ("atualizar_instalacoes", ("Atualizar instalações", "Update the installations"),
     ("Mudou uma louça, uma parede, a altura de um piso ou um equipamento? Refaz só os tubos, pontos e circuitos que "
      "deixaram de servir; o resto fica como está. Numa rede que alterou ou desenhou, muda só o ramal da louça que saiu do "
      "sítio, com o diâmetro que tinha. O que trancou nunca muda: diz-lhe o que ficou por fazer e porquê. No fim volta a "
      "calcular os diâmetros e procura cruzamentos, se deixar as opções ligadas.",
      "Changed a fixture, a wall, a storey's height or an appliance? Makes again only the pipes, points and circuits that no "
      "longer fit; the rest stays as it is. On a network you changed or drew, only the branch of the fixture that moved "
      "changes, as thick as it was. What you locked never changes: it tells you what is left to do and why. At the end it "
      "works out the diameters again and looks for clashes, if you leave the options on."),
     "mep", {"own": _MEP_OWN_BRANCHES, "size": _MEP_THEN_SIZE, "check": _MEP_THEN_CHECK},
     [("atualizar", "doc.mep.update", {"own": {"$input": "own"}}),
      ("diametros", "doc.mep.size", {"what": "all"}, {"when": {"input": "size", "op": "eq", "value": True}}),
      ("incompatibilidades", "doc.mep.clashes", {"walls": False}, {"when": {"input": "check", "op": "eq", "value": True}})]),
    ("pre_dimensionar", ("Pré-dimensionar redes", "Pre-size the networks"),
     ("Dá de uma vez os diâmetros a todas as redes de água fria, água quente e esgotos, com o mesmo cálculo de "
      "«Dimensionar águas» e «Dimensionar esgotos». Se indicou a pressão à entrada, engrossa os tubos onde for preciso para "
      "a água chegar ao equipamento mais difícil. Diz o estado de cada rede: pré-dimensionada, com verificações pendentes "
      "(e que dados faltam), com problemas, ou sem cálculo. Verifica também o aparelho de água quente e as caleiras. As "
      "redes trancadas e os tubos que desenhou ficam como estão. Nenhum dado em falta é presumido.",
      "Gives all the cold water, hot water and drainage networks their diameters at once, with the calculation of «Size the "
      "water pipes» and «Size the drains». If you gave the pressure at the entry, it thickens the pipes where that is needed "
      "for the water to get to the equipment hardest to reach. It says how each network is: pre-sized, with checks pending "
      "(and what data is missing), with problems, or not worked out. It checks the water heater and the gutters too. Locked "
      "networks and the pipes you drew stay as they are. No missing data is taken for granted."),
     "mep", dict(_MEP_SIZE), [("diametros", "doc.mep.size", {k: {"$input": k} for k in _MEP_SIZE})]),
    ("estado_redes", ("Estado das redes", "State of the networks"),
     ("Diz como está cada rede de água e de esgoto neste momento: quem fez o traçado, se as ligações estão certas, se os "
      "diâmetros ainda são os do cálculo e o que falta indicar. Lê sempre o modelo: se mudou uma louça ou um tubo, a rede "
      "volta a aparecer «por dimensionar». Não altera nada.",
      "Says how each water and drainage network is right now: who laid it out, whether its joints are right, whether its "
      "diameters are still the calculation's and what was not said. It always reads the model: if a fixture or a pipe "
      "changed, the network shows as «to be sized» again. It changes nothing."),
     "mep", {}, [("estado", "doc.mep.state", {})]),
    ("trancar_redes", ("Trancar as redes selecionadas", "Lock the selected networks"),
     ("Selecione um tubo de uma rede gerada (águas, esgotos, pluviais ou gás): a rede inteira fica trancada, e nem gerar outra vez nem «Tirar as redes "
      "automáticas» lhe tocam. Os seus tubos não precisam de cadeado: ficam sempre.",
      "Select a pipe of a generated network (water, drains, rainwater or gas): the whole network is locked, and neither generating again nor «Remove the "
      "automatic networks» touches it. Your own pipes need no lock: they always stay."),
     "mep", {},
     [("trancar_redes", "doc.mep.water.lock", {"elements": {"$context": "selection"}, "locked": True, "selected": True})]),
    ("destrancar_redes", ("Destrancar as redes selecionadas", "Unlock the selected networks"),
     ("Tira o cadeado às redes dos tubos selecionados: a automação volta a poder refazê-las ou tirá-las.",
      "Takes the lock off the networks of the selected pipes: the automation can make them again or take them away."),
     "mep", {},
     [("destrancar_redes", "doc.mep.water.lock", {"elements": {"$context": "selection"}, "locked": False,
                                                  "selected": True})]),
    ("tirar_redes", ("Tirar as redes automáticas", "Remove the automatic networks"),
     ("Tira as redes de águas e esgotos que a automação fez. As que trancou ou alterou à mão ficam; os seus tubos nunca "
      "são tocados.",
      "Takes away the water and drainage networks the automation made. Those you locked or changed by hand stay; your "
      "pipes are never touched."),
     "mep", {},
     [("tirar_redes", "doc.mep.water.clear", {})]),
    # (0.725) electricity and lighting
    ("gerar_eletricidade", ("Gerar eletricidade e luz", "Generate electricity and lighting"),
     ("Põe os pontos elétricos em todos os ambientes do edifício, a partir do mobiliário, dos equipamentos e das portas que "
      "já lá estão: tomadas dos dois lados da cama, sobre a secretária, atrás da televisão e sobre a bancada livre, longe do "
      "lava-loiça, da placa e do duche; o interruptor do lado do puxador da porta, onde a folha não o tapa; as luzes "
      "espaçadas por igual, fora das vigas. Junta os pontos em circuitos por utilização e potência, com um quadro por "
      "habitação. Correr outra vez refaz sem duplicar: o que é seu, moveu ou trancou fica, e o que apagou não volta. É uma "
      "proposta de concepção, com disjuntores e secções estimados: não é um projeto elétrico.",
      "Puts the electrical points in every room of the building, from the furniture, the equipment and the doors already "
      "there: outlets at both sides of the bed, over the desk, behind the TV and over the free worktop, away from the sink, "
      "the hob and the shower; the switch at the handle's side of the door, where the leaf does not cover it; the lights "
      "evenly spaced, off the beams. Groups the points in circuits by use and power, with a board to each dwelling. Running "
      "it again makes it again without doubling: what is yours, what you moved or locked stays, and what you deleted does "
      "not come back. It is a conceptual proposal, its breakers and sections an estimate: it is no electrical project."),
     "mep", dict(_MEP_ELECTRIC),
     [("eletricidade", "doc.mep.electric.generate", {k: {"$input": k} for k in _MEP_ELECTRIC})]),
    ("estado_eletricidade", ("Estado da eletricidade", "State of the electricity"),
     ("Diz como está a instalação elétrica neste momento: cada quadro com os seus circuitos e a potência somada, tomadas e "
      "interruptores mal colocados (na zona do duche, atrás de portas ou de móveis), aparelhos e pontos sem circuito, "
      "ambientes sem luz ou sem interruptor e a iluminância estimada onde indicou o fluxo das luminárias. No fim diz o que "
      "falta verificar e o programa não faz. Não altera nada.",
      "Says how the electrical installation is right now: each board with its circuits and the power added up, outlets and "
      "switches in the wrong place (in the shower's zone, behind doors or furniture), appliances and points in no circuit, "
      "rooms with no light or no switch and the estimated lux where you gave the luminaires' lumens. At the end it says what "
      "is still to be checked and the program does not. It changes nothing."),
     "mep", {}, [("estado", "doc.mep.electric.state", {})]),
    ("trancar_pontos", ("Trancar pontos e equipamentos", "Lock points and equipment"),
     ("Os pontos, as luzes e os equipamentos selecionados que a automação fez ficam como estão, mesmo que gere outra vez. "
      "Serve para a eletricidade, a climatização, as telecomunicações, a energia solar e as peças do gás. Com «Circuito inteiro», fica também o circuito de cada ponto elétrico.",
      "The selected points, lights and equipment the automation made stay as they are, even if you generate again. It does for the "
      "electricity, the air conditioning, the telecommunications, the solar energy and the gas's pieces. With «The whole circuit», each electrical point's circuit stays too."),
     "mep", {"whole": _MEP_WHOLE},
     [("trancar_pontos", "doc.mep.electric.lock", {"elements": {"$context": "selection"}, "locked": True, "selected": True,
                                                   "whole": {"$input": "whole"}})]),
    ("destrancar_pontos", ("Destrancar pontos e equipamentos", "Unlock points and equipment"),
     ("Tira o cadeado aos pontos, às luzes e aos equipamentos selecionados, e ao circuito de cada um.",
      "Takes the lock off the selected points, lights and equipment, and off each one's circuit."),
     "mep", {},
     [("destrancar_pontos", "doc.mep.electric.lock", {"elements": {"$context": "selection"}, "locked": False,
                                                      "selected": True, "whole": True})]),
    ("tirar_eletricidade", ("Tirar a eletricidade automática", "Remove the automatic electricity"),
     ("Tira os pontos, as luzes, os quadros, os circuitos e os tubos que a automação fez. O que trancou ou alterou à mão "
      "fica; o que é seu nunca é tocado.",
      "Takes away the points, lights, boards, circuits and conduits the automation made. What you locked or changed by hand "
      "stays; what is yours is never touched."),
     "mep", {},
     [("tirar_eletricidade", "doc.mep.electric.clear", {})]),
    # (0.733) telecommunications
    ("gerar_telecom", ("Gerar telecomunicações", "Generate telecommunications"),
     ("Põe as tomadas de dados e de televisão, os pontos Wi-Fi, os intercomunicadores e os bastidores, a partir do mobiliário, das "
      "portas e das tomadas que já lá estão. Cada ponto vai direto ao bastidor da sua habitação; num prédio, os bastidores vão ao "
      "das partes comuns. As tomadas de dados que já existem são aproveitadas. Correr outra vez refaz sem duplicar: o que é seu, "
      "moveu ou trancou fica, e o que apagou não volta. Gere primeiro a eletricidade. É uma proposta de concepção e não calcula a "
      "cobertura Wi-Fi.",
      "Puts the data and television outlets, the Wi-Fi points, the intercoms and the cabinets, from the furniture, the doors and the "
      "outlets already there. Each point goes straight to its dwelling's cabinet; in a block, the cabinets go to the one in the common "
      "parts. The data outlets there are get used. Running it again makes it again without doubling: what is yours, what you moved or "
      "locked stays, and what you deleted does not come back. Generate the electricity first. It is a conceptual proposal and works out "
      "no Wi-Fi coverage."),
     "mep", dict(_MEP_TELECOM), [("telecom", "doc.mep.telecom.generate", {k: {"$input": k} for k in _MEP_TELECOM})]),
    ("estado_telecom", ("Estado das telecomunicações", "State of the telecommunications"),
     ("Diz como estão as telecomunicações neste momento: cada bastidor com os seus pontos e o cabo mais comprido, pontos sem bastidor, "
      "cabos com mais de 90 m, pontos atrás de móveis ou colados a tomadas elétricas, bastidores sem tomada ao pé e quartos ou salas sem "
      "tomada de dados. No fim diz o que falta verificar e o programa não faz. Não altera nada.",
      "Says how the telecommunications are right now: each cabinet with its points and the longest cable, points that go to no cabinet, "
      "cables over 90 m, points behind furniture or against power outlets, cabinets with no outlet by them and rooms to stay in with no "
      "data outlet. At the end it says what is still to be checked and the program does not. It changes nothing."),
     "mep", {}, [("estado", "doc.mep.telecom.state", {})]),
    # (0.734) the air
    ("cargas_termicas", ("Calcular cargas térmicas", "Work out the heat loads"),
     ("Diz quanto frio e quanto calor pede cada quarto, sala ou escritório, pelas janelas e a sua orientação, as paredes, a cobertura, as pessoas, "
      "as luzes e o ar novo. Nunca só pela área. Precisa da temperatura exterior de projeto («Configurar instalações») e da localização do "
      "terreno; o que faltar é dito e nada é presumido. É uma estimativa de concepção. Não altera nada.",
      "Says how much cooling and heating each bedroom, living room or office asks for, by its windows and the way they face, its walls, roof, people, "
      "lights and new air. Never by its floor alone. It needs the outside design temperature («Set up the services») and the site's location; "
      "what is missing is said and nothing is taken for granted. It is an estimate for the concept. It changes nothing."),
     "mep", {}, [("cargas", "doc.mep.hvac.loads", {})]),
    ("gerar_climatizacao", ("Gerar climatização e extração", "Generate air conditioning and extraction"),
     ("Põe em cada ambiente de permanência uma unidade de parede com a classe de potência que a carga térmica pede, a sua unidade exterior e, "
      "nas instalações sanitárias sem janela, uma boca de extração. Foge de janelas, portas, roupeiros e da cama e prefere paredes exteriores, por causa "
      "dos condensados. Sem dados para o cálculo, põe a unidade e deixa a potência por calcular. Correr outra vez refaz sem duplicar: o que é seu, moveu ou "
      "trancou fica, e o que apagou não volta. Desenha também os tubos de cobre, os dos condensados e as condutas de extração, e diz os que não couberam. É "
       "uma proposta de concepção: não escolhe equipamentos nem dimensiona os tubos.",
      "Puts in each room to stay in a wall unit of the class its heat load asks for, its outdoor unit and, in bathrooms with no window, an extract "
      "valve. It keeps off windows, doors, wardrobes and the bed and prefers outer walls, for the condensate. Without the data for the calculation it "
      "puts the unit and leaves its power to be worked out. Running it again makes it again without doubling: what is yours, what you moved or locked stays, "
      "and what you deleted does not come back. It also draws the copper pipes, the condensate's and the extracts' ducts, and says which did not go in. It is a "
       "conceptual proposal: it chooses no product and sizes no pipe."),
     "mep", dict(_MEP_HVAC), [("climatizacao", "doc.mep.hvac.generate", {k: {"$input": k} for k in _MEP_HVAC})]),
    ("estado_climatizacao", ("Estado da climatização", "State of the air conditioning"),
     ("Diz como está a climatização neste momento: cada unidade com o seu ambiente, a potência face ao que hoje é pedido e a unidade exterior; "
      "unidades aquém da carga, sem par, sem circuito ou longe de mais; ambientes sem unidade e instalações sanitárias sem janela nem extração. No fim "
      "diz o que falta verificar e o programa não faz. Não altera nada.",
      "Says how the air conditioning is right now: each unit with its room, its power against what is asked for now and its outdoor unit; units that fall "
      "short, alone, in no circuit or too far; rooms with no unit and bathrooms with neither a window nor an extract. At the end it says what is still to "
      "be checked and the program does not. It changes nothing."),
     "mep", {}, [("estado", "doc.mep.hvac.state", {})]),
    ("gerar_solar", ("Gerar energia solar", "Generate solar energy"),
     ("Põe painéis solares nas coberturas: tantos quantos o consumo do edifício num ano pede, nos planos que dão mais, fora das bordas, das sombras e do que lá "
      "estiver. O sol do local, o consumo e a potência de cada painel são dados seus: sem eles diz o que falta, ou põe o número que escrever. Põe também o "
      "inversor perto do quadro e, se pedir, uma bateria e coletores para a água quente. O que moveu ou trancou fica e conta. Não escolhe produtos nem "
      "dimensiona cabos e proteções. Um só Ctrl+Z desfaz.",
      "Puts solar panels on the roofs: as many as the building's use in a year asks for, on the planes that give the most, off the edges, the shade and what "
      "stands there. The sun of the place, the use and the power of each panel are yours to give: without them it says what is missing, or puts the number you "
      "write. It also puts the inverter near the board and, if you ask, a battery and collectors for the hot water. What you moved or locked stays and counts. It "
      "chooses no product and sizes no cable or protection. One Ctrl+Z undoes it."),
     "mep", dict(_MEP_SOLAR), [("solar", "doc.mep.solar.generate", {k: {"$input": k} for k in _MEP_SOLAR})]),
    ("estado_solar", ("Estado da energia solar", "State of the solar energy"),
     ("Diz como estão os painéis neste momento: quantos em cada cobertura, para onde estão virados, quanto se espera que deem num ano face ao consumo, os que têm "
      "sombra ou não estão sobre uma cobertura, o peso para o engenheiro de estruturas e o que falta verificar. Não muda nada.",
      "Tells how the panels are now: how many on each roof, the way they face, what they are expected to give in a year against the use, those in the shade or on "
      "no roof, the weight for the structural engineer and what is still to be checked. Changes nothing."),
     "mep", {}, [("estado", "doc.mep.solar.state", {})]),
    # (0.741) the rainwater
    ("gerar_pluviais", ("Gerar águas pluviais", "Generate the rainwater"),
     ("Põe uma caleira em cada beiral que ainda não tem, unida nas esquinas, os bocais e os tubos de queda até ao chão, encostados às paredes ou aos pilares, junto às esquinas e "
      "longe de portas e janelas. Nas coberturas planas põe os ralos junto à fachada, com o tubo a descer por fora. As caleiras e os ralos que desenhou ficam, e recebem os tubos "
      "que lhes faltam. A chuva do local é um dado seu: escreva-a, ou escolha a região no Verificador; sem ela, nada é dimensionado, e é dito. Diga também para onde vai a "
      "água e por que lado sai: o programa põe os coletores enterrados à volta do edifício, com as caixas, até à última. Sem isso, os tubos param no chão. Nenhum é ligado aos "
      "esgotos, passa por baixo da casa ou entra no terreno do vizinho. O que moveu, alterou, trancou ou apagou é respeitado. Um só Ctrl+Z desfaz.",
      "Puts a gutter along each eave that has none yet, joined round the corners, the outlets, and the downpipes to the ground against the walls or the columns, by the corners "
      "and clear of doors and windows. On flat roofs it puts the drains by the front, their pipe going down outside. The gutters and drains you drew stay, and get the pipes they "
      "have not. The rain of the place is yours to give: write it, or choose the region in the Verifier; without it nothing is sized, and it is told. Say too where the water "
      "goes and the side it leaves by: the program lays the buried collectors round the building, with their chambers, to the last one. Without that, the pipes stop at the ground. "
      "None is joined to the drains, goes under the house or into the neighbour's ground. What you moved, changed, locked or deleted is respected. One Ctrl+Z undoes it."),
     "mep", dict(_MEP_RAIN), [("pluviais", "doc.mep.rain.generate", {k: {"$input": k} for k in _MEP_RAIN})]),
    # (0.743) the rainwater kept to be used again
    ("aproveitar_chuva", ("Aproveitar a água da chuva", "Use the rainwater"),
     ("Põe um reservatório enterrado junto à última caixa pluvial, afastado da casa, para regar e lavar com a água da chuva. Diga a área do jardim: o programa calcula o volume, "
      "liga o reservatório aos coletores, e leva a água a torneiras de rega nas paredes exteriores, por tubos roxos que nunca tocam na água potável. O reservatório enche primeiro; "
      "cheio, a água segue para o destino indicado, que tem de estar dito. A bomba vai dentro dele: o programa diz o caudal e a altura que ela tem de dar, não o modelo. Faz também "
      "as águas pluviais que faltarem. Não liga sanitas nem torneiras de dentro de casa, que o regulamento não admite sem autorização. O que moveu, alterou, trancou ou apagou é "
      "respeitado. Um só Ctrl+Z desfaz.",
      "Puts a buried tank by the last rainwater chamber, off the house, to water and wash with the rainwater. Say how large the garden is: the program works out the volume, joins "
      "the tank to the collectors, and takes the water to garden taps on the outer walls, by purple pipes that never touch the drinking water. The tank fills first; once full, the "
      "water goes on to where it was said to go, which has to be said. The pump is in it: the program tells the flow and the head it has to give, not the model. It makes the "
      "rainwater that is missing too. It joins no WC and no tap indoors, which the regulation does not allow without leave. What you moved, changed, locked or deleted is respected. "
      "One Ctrl+Z undoes it."),
     "mep", dict(_MEP_REUSE), [("aproveitar", "doc.mep.rain.generate", {k: {"$input": k} for k in _MEP_REUSE})]),
    ("estado_pluviais", ("Estado das águas pluviais", "State of the rainwater"),
     ("Diz como estão as águas pluviais neste momento, tenha-as feito quem as fez: a cobertura que cada tubo de queda serve, a água que recebe e a que leva, e o que não está bem — "
      "um beiral sem caleira, uma caleira sem tubo, uma caleira ou um tubo pequenos para a chuva do local, um coletor sem queda, sem caixa ou mais fundo do que o ponto que recebe a água, um reservatório que não enche ou ligado à água potável. No fim diz o que falta verificar. Não muda nada.",
      "Tells how the rainwater is now, whoever made it: the roof each downpipe serves, the water it gets and what it carries, and what is not right — an eave with no gutter, a "
      "gutter with no pipe, a gutter or a pipe too small for the rain of the place, a collector with no fall, no chamber or deeper than what takes the water, a tank that does not fill or is joined to the drinking water. At the end it says what is still to be checked. Changes nothing."),
     "mep", {}, [("estado", "doc.mep.rain.state", {})]),
    ("gerar_gas", ("Gerar rede de gás", "Generate the gas pipes"),
     ("Leva o gás às placas e aos esquentadores a gás do projeto: as garrafas, ou a caixa de corte, no exterior e longe de portas e janelas; os tubos junto às paredes, sem "
      "passar por garagens nem elevadores; uma torneira em cada aparelho; um contador por fogo, se houver vários; e os diâmetros calculados. A forma como o gás chega, o tipo, "
      "a pressão e as potências são dados seus: o que faltar é dito. O que moveu, alterou ou trancou fica. O projeto de gás, o ensaio e a aprovação são de técnico habilitado. "
      "Um só Ctrl+Z desfaz.",
      "Takes gas to the project's gas hobs and water heaters: the bottles, or the cut-off box, outside and clear of doors and windows; the pipes along the walls, not through "
      "garages or lifts; a tap at each appliance; a meter for each dwelling, when there are several; and the diameters worked out. How the gas gets here, its kind, its pressure and "
      "the powers are yours to give: what is missing is told. What you moved, changed or locked stays. The gas project, the test and the approval are for those entitled to them. "
      "One Ctrl+Z undoes it."),
     "mep", dict(_MEP_GAS), [("gas", "doc.mep.gas.generate", {k: {"$input": k} for k in _MEP_GAS})]),
    ("estado_gas", ("Estado da rede de gás", "State of the gas pipes"),
     ("Diz como está o gás neste momento: a que aparelhos chega, quanta pressão perde cada um, as torneiras, e o que não está bem — um esquentador num quarto ou numa "
      "instalação sanitária, uma cozinha sem janela, um tubo onde não deve passar. No fim diz o que falta verificar. Não muda nada.",
      "Tells how the gas is now: the appliances it gets to, the pressure each loses, the taps, and what is not right — a water heater in a bedroom or a bathroom, a "
      "kitchen with no window, a pipe where it should not go. At the end it says what is still to be checked. Changes nothing."),
     "mep", {}, [("estado", "doc.mep.gas.state", {})]),
    ("tirar_outras", ("Tirar outras instalações automáticas", "Remove the other automatic services"),
     ("Tira o que a automação fez da climatização, das telecomunicações, da energia solar, do gás ou das águas pluviais, e os registos e acessórios das águas e esgotos. O que trancou, moveu ou alterou fica; o que é seu nunca é tocado.",
      "Takes away what the automation made of the air conditioning, the telecommunications, the solar energy, the gas or the rainwater, and the water's and drains' valves and accessories. What you locked, moved or changed stays; what is yours is "
      "never touched."),
     "mep", dict(_MEP_MADE), [("tirar_outras", "doc.mep.made.clear", {"what": {"$input": "what"}})]),
    ("verificar_conectividade", ("Verificar conectividade", "Check the connections"),
     ("Segue todas as redes ligação a ligação e diz o que está mal: água potável ligada a esgoto, água fria com "
      "quente, um aparelho metido na rede errada, esgotos que sobem ou sem pendente, pontas que se tocam mas não "
      "estão ligadas, tubos repetidos, louças por ligar, pontos elétricos sem circuito. Verifica ligações, não "
      "dimensiona. Não altera nada.",
      "Follows every network joint by joint and says what is wrong: drinking water joined to a drain, cold water to "
      "hot, an appliance on the wrong network, drains that rise or have no slope, ends that touch and are not "
      "joined, pipes made twice, fixtures not joined, electrical points in no circuit. It checks joints and sizes "
      "nothing. It changes nothing."),
     "mep", {}, [("conectividade", "doc.mep.connectivity", {})]),
    ("verificar_incompatibilidades", ("Verificar incompatibilidades", "Check the clashes"),
     ("Procura onde as instalações entram na estrutura, umas nas outras e, se quiser, nas paredes, e diz o que cada "
      "caso pede: uma passagem a prever na laje, um tubo dentro da laje a decidir com o engenheiro, uma viga ou um "
      "pilar que não se fura. O que já aprovou na janela dos conflitos fica de fora. Nada é furado nem desviado.",
      "Looks for where the services go into the structure, into each other and, if wanted, into the walls, and says "
      "what each case asks for: a passage to foresee in the slab, a pipe inside the slab to decide with the "
      "engineer, a beam or a column not to be drilled. What you approved in the clash window is left out. Nothing "
      "is drilled or moved."),
     "mep", {"walls": _MEP_WALLS}, [("incompatibilidades", "doc.mep.clashes", {"walls": {"$input": "walls"}})]),
    # (0.746) the technical zones
    ("zonas_tecnicas", ("Definir zonas técnicas", "Set the technical zones"),
     ("Abre em baixo o painel das zonas técnicas: courettes, tetos falsos, paredes técnicas, zonas proibidas, condicionadas ou reservadas para uma rede, espaços de "
      "manutenção e passagens obrigatórias. Desenha-se na planta com dois cliques. As redes seguem-nas quando as gerar outra vez.",
      "Opens at the foot the technical zones' panel: courettes, false ceilings, technical walls, zones forbidden, conditioned or reserved for a network, maintenance "
      "spaces and obligatory passages. They are drawn in the plan with two clicks. The networks follow them when you generate them again."),
     "mep", {}, [("zonas", "doc.mep.zones.list", {})]),
    ("propor_courettes", ("Propor courettes", "Propose the courettes"),
     ("Procura as instalações sanitárias, cozinhas e lavandarias que estão umas sobre as outras e reserva para cada grupo o lugar de uma courette: com medida para o tubo "
      "de queda, a água e mais um tubo, num canto livre de portas, janelas, louças, pilares e vigas em todos os pisos. Num prédio propõe também a da eletricidade. Quando "
      "não cabe, diz o que está no caminho e quantos centímetros faltam. Não desenha paredes nem abre lajes. Um Ctrl+Z desfaz.",
      "Looks for the bathrooms, kitchens and laundries one over another and reserves for each group the place of a courette: sized for the stack, the water and one more "
      "pipe, in a corner clear of doors, windows, fixtures, columns and beams on every storey. In a block of flats it proposes the electricity's too. When one does not go in it "
      "says what is in the way and by how many centimetres. It draws no walls and opens no slabs. One Ctrl+Z undoes it."),
     "mep", {}, [("propor", "doc.mep.zones.propose", {})]),
    ("verificar_zonas", ("Verificar zonas técnicas", "Check the technical zones"),
     ("Compara as redes desenhadas com as zonas técnicas: o que passa numa zona proibida ou reservada para outra rede, o que tem de ser confirmado, os tubos de queda fora das "
      "courettes, quanto cada courette está cheia, os espaços de manutenção ocupados e a altura livre debaixo dos tetos falsos. Não muda nada.",
      "Compares the networks drawn with the technical zones: what goes through a zone forbidden or reserved for another network, what is to be confirmed, the stacks out of the "
      "courettes, how full each courette is, the maintenance spaces taken and the height free under the false ceilings. It changes nothing."),
     "mep", {}, [("verificar", "doc.mep.zones.state", {})]),
    # (0.732) the networks' drawings
    ("folhas_redes", ("Folhas das redes", "The networks' sheets"),
     ("Põe em folhas os desenhos das redes que o edifício tem (águas, esgotos, gás): uma planta por rede e por piso, com diâmetros, pendentes, prumadas e "
      "legenda; o esquema vertical; a isometria; as plantas de tomadas, iluminação, circuitos, telecomunicações, climatização e energia solar; o esquema unifilar e "
      "os quadros de cálculo; os alçados das paredes com louças, com os tubos à vista e as alturas das ligações; os cortes pelos tubos verticais, com as alturas "
      "a que atravessam lajes e cobertura; os pormenores de ligação de cada tipo de louça e das caixas. Os desenhos saem sempre do modelo: se mudar uma louça ou um diâmetro, as folhas mudam sozinhas. Correr outra vez só "
      "acrescenta o que falta. São desenhos de uma proposta conceptual, e cada um di-lo.",
      "Puts on sheets the drawings of the networks the building has (water, drains, gas): a plan for each network and storey, with diameters, slopes, risers "
      "and legend; the vertical scheme; the isometric; the outlets', lighting's, circuits', telecommunications', air conditioning's and solar energy's plans; the single-line diagram and the "
      "calculation tables; the elevations of the walls with fixtures, with the pipes in sight and the heights of the connections; the sections by the risers, with "
      "the heights they go through slabs and roof at; how each kind of fixture and the chambers are joined. The drawings always come from the model: change a fixture or a diameter and the sheets change by "
      "themselves. Running it again only adds what is missing. They are the drawings of a conceptual proposal, and each says so."),
     "mep", dict(_MEP_SHEETS), [("folhas", "doc.mep.sheets", {k: {"$input": k} for k in _MEP_SHEETS})]),
    # (0.744) what they take and what it costs
    ("orcamento_redes", ("Medições e orçamento das redes", "The networks' measurements and budget"),
     ("Mede no modelo os tubos, condutas, registos, equipamentos, tomadas e luminárias de todas as redes, e estima a partir daí os suportes, os fios, "
      "o isolamento, as valas, as passagens, os ensaios e a manutenção. O custo sai dos preços que escrever em Tabelas ▸ «Redes: medições e "
      "orçamento»: o programa não traz nenhum, e diz quantos faltam. Não muda nada no projeto.",
      "Measures on the model the pipes, ducts, valves, equipment, outlets and lights of every network, and estimates from them the supports, wires, "
      "insulation, trenches, holes, tests and maintenance. The cost comes from the prices you write in Tables ▸ «Networks: measurements and "
      "budget»: the program brings none, and says how many are missing. It changes nothing in the project."),
     "mep", {}, [("orcamento", "doc.mep.budget", {})]),
    ("aspeto_redes", ("Aspeto das redes no papel", "How the networks are drawn"),
     ("Escolha se os desenhos das redes saem a cores ou só a preto, a espessura das linhas e, para uma rede de cada vez, a cor, o tipo de "
      "linha e as letras das prumadas. Fica guardado no projeto e as folhas seguem-no logo. O que não disser fica como está.",
      "Choose whether the networks are drawn in colours or in black only, how thick the lines are and, one network at a time, its colour, "
      "its kind of line and its risers' letters. It is kept in the project and the sheets follow it at once. What you do not say stays."),
     "mep", dict(_MEP_LOOK), [("aspeto", "doc.mep.look", {k: {"$input": k} for k in _MEP_LOOK})]),
    # (0.701) «Documentação Técnica» — AutoDetails
    ("detetar_encontros", ("Detetar encontros construtivos", "Find the construction junctions"),
     ("Lê o modelo e encontra os encontros construtivos: paredes que se encontram (em L, T ou cruz), ombreira, verga e "
      "peitoril de cada janela exterior, soleira de cada porta exterior, parede sobre laje, topo de laje na fachada, "
      "paredes junto ao terreno, bordo, platibanda ou beirado da cobertura, zonas húmidas e bases de duche, encontros "
      "de elementos novos com existentes. Agrupa os que são construídos da mesma maneira (mesmas camadas, materiais e "
      "exposição): vinte casas de banho iguais são uma solução. Não altera nada.",
      "Reads the model and finds the construction junctions: walls meeting (L, T or cross), each outside window's "
      "jamb, head and sill, each outside door's threshold, wall on slab, slab edge at the façade, walls at the "
      "ground, the roof's edge, parapet or eaves, wet rooms and showers, new elements meeting existing ones. Groups "
      "those built alike (same layers, materials and exposure): twenty bathrooms alike are one solution. It changes "
      "nothing."),
     "details", {},
     [("encontros", "doc.details.junctions", {})]),
    ("analisar_pormenores", ("Analisar necessidades de pormenorização", "Analyse the details needed"),
     ("Propõe os pormenores de que o projeto precisa para a fase e o perfil da documentação (Configurar "
      "documentação): um por solução construtiva encontrada, os críticos primeiro, cada um com o pormenor-modelo da "
      "biblioteca que o documenta (ou «a criar»), a escala e os locais. É uma lista para aceitar, retirar ou "
      "acrescentar — não desenha nem altera nada.",
      "Proposes the details the project needs for the documentation's phase and profile (Set up the documentation): "
      "one for each construction found, the critical ones first, each with the library's template that documents "
      "it (or «to create»), its scale and places. A list to accept, take from or add to — it draws and changes "
      "nothing."),
     "details", {},
     [("analisar", "doc.details.analyse", {})]),
    ("lista_pormenores", ("Gerar a lista de pormenores", "Make the list of details"),
     ("Guarda a lista proposta como o registo de pormenores do projeto: cada um com o seu número (DET-ARQ-001…), "
      "os locais, os pisos e o estado — «conceptual» no estudo prévio e anteprojeto, «gerado automaticamente» "
      "depois; nenhum é dado como aprovado. Correr outra vez mantém os números; um pormenor cuja construção saiu do "
      "modelo fica «desatualizado» (se estava aprovado, a rever). Para os desenhar: «Desenhar pormenores».",
      "Keeps the proposed list as the project's register of details: each with its number (DET-ARQ-001…), places, "
      "storeys and state — «conceptual» in the early phases, «generated» after; none is given as approved. Run "
      "again, the numbers stay; a detail whose construction left the model is «out of date» (to review, if it was "
      "approved). To draw them: «Draw the details»."),
     "details", {},
     [("lista", "doc.details.register", {})]),
    ("desenhar_pormenores", ("Desenhar pormenores", "Draw the details"),
     ("Desenha cada pormenor da lista a partir do próprio modelo: um corte no sítio do encontro, com as camadas "
      "tracejadas e identificadas («Material — mm»), as espessuras em cm e, por baixo, o que falta especificar ou "
      "decidir e a nota «gerado — por rever, não aprovado». Os desenhos ficam nas folhas «Pormenores construtivos "
      "01, 02…», vários por folha. Correr outra vez põe-nos em dia sem mexer no que já está nas folhas. Um só "
      "passo de anular.",
      "Draws each detail of the list from the model itself: a section at the junction, the layers hatched and named "
      "(«Material — mm»), the thicknesses in cm and, under it, what is still to specify or decide and the note "
      "«generated — to review, not approved». The drawings go on the sheets «Construction details 01, 02…», several "
      "to a sheet. Run again, it brings them up to date without moving what is on the sheets. One undo step."),
     "details", {},
     [("desenhar", "doc.details.draw", {})]),
    ("retirar_pormenor", ("Retirar da lista os pormenores da seleção", "Take the selection's details off the list"),
     ("Selecione um elemento de um encontro (uma janela, uma parede…): os pormenores que o têm saem da lista "
      "proposta. A escolha fica guardada e vale mais do que a proposta do programa.",
      "Select an element of a junction (a window, a wall…): the details that hold it leave the proposed list. The "
      "choice is kept and counts over the program's proposal."),
     "details", {},
     [("retirar", "doc.details.choose", {"elements": {"$context": "selection"}, "accepted": False})]),
    ("repor_pormenor", ("Repor na lista os pormenores da seleção", "Put the selection's details back on the list"),
     ("Põe de volta na lista os pormenores dos elementos selecionados — também os que a fase não pedia.",
      "Puts back on the list the details of the selected elements — those the phase did not ask for too."),
     "details", {},
     [("repor", "doc.details.choose", {"elements": {"$context": "selection"}, "accepted": True})]),
    ("indice_pormenores", ("Gerar índice de pormenores", "Index of details"),
     ("O registo de pormenores como índice: número, designação, locais, pisos, escala, estado. Não altera nada.",
      "The register of details as an index: number, designation, places, storeys, scale, state. It changes "
      "nothing."),
     "details", {},
     [("indice", "doc.details.index", {})]),
    # (0.701) «Documentação Técnica» — AutoSpecification
    ("configurar_documentacao", ("Configurar documentação", "Set up the documentation"),
     ("A fase a que a documentação se destina (estudo prévio, anteprojeto, licenciamento, projeto de execução, "
      "fabrico e montagem, construção e manutenção), o perfil (económica, convencional, elevada qualidade técnica, "
      "mão-de-obra pouco especializada, industrializada, reabilitação, concursos) e como se descrevem os pisos. "
      "Fica guardado no projeto e decide os pormenores pedidos.",
      "The phase the documentation is for, the profile and how the storeys are described. Kept in the project; it "
      "decides the details asked for."),
     "specification", {"phase": _TD_PHASE, "profile": _TD_PROFILE, "level": _TD_LEVEL},
     [("configurar", "doc.techdoc.configure", {"phase": {"$input": "phase"}, "profile": {"$input": "profile"},
                                                "level": {"$input": "level"}})]),
    ("memoria_descritiva", ("Gerar memória descritiva", "Make the descriptive report"),
     ("Compõe a memória descritiva a partir do modelo, em 22 secções: identificação, localização, terreno, "
      "enquadramento, programa, pisos com os compartimentos e áreas, estrutura, sistemas construtivos, paredes, "
      "coberturas, pavimentos, revestimentos, vãos, instalações, exteriores, segurança. Só entram as cláusulas que "
      "o projeto tem (cobertura plana ou inclinada, elevador só se houver); o que não se sabe fica «por definir»; os "
      "objetivos, a organização arquitetónica e as estratégias ficam para o projetista escrever — o programa não "
      "escreve intenções em nome do autor. O texto que escreveu fica; uma versão emitida não é alterada.",
      "Composes the descriptive report from the model in 22 sections. Only the clauses the project has go in; what "
      "is not known stays «to be defined»; the aims, the architectural organisation and the strategies are left to "
      "the designer — the program writes no intention in the author's name. His text stays; an issued version is "
      "not changed."),
     "specification", {},
     [("memoria", "doc.spec.generate", {"document": "memoria_descritiva"})]),
    ("memoria_justificativa", ("Gerar memória justificativa", "Make the justification report"),
     ("A memória justificativa: os parâmetros urbanísticos medidos no modelo e as regras verificadas no Verificador "
      "(o que cumpre, o que não cumpre, o que não foi medido, com o artigo). A justificação das opções fica para o "
      "projetista.",
      "The justification report: the planning parameters measured in the model and the rules checked in the "
      "Verifier (with their article). The justification of the choices is the designer's."),
     "specification", {},
     [("justificativa", "doc.spec.generate", {"document": "memoria_justificativa"})]),
    ("caderno_encargos", ("Gerar caderno de encargos", "Make the specification book"),
     ("O caderno de encargos por capítulos (01 a 21): um artigo por cada trabalho que o modelo tem — sistemas das "
      "paredes, coberturas, estrutura, caixilharia e portas, pavimentos, revestimentos e tetos falsos colocados, "
      "zonas húmidas. Cada artigo traz os campos da especificação, onde está no modelo, a quantidade medida no "
      "modelo e como foi medida, os pormenores da lista que o desenham e os mapas. O que só um produto, um "
      "fabricante ou o projetista podem dizer fica «por definir»; as disposições gerais ficam para o projetista.",
      "The specification book by chapter (01 to 21): an article each work the model has, with the specification's "
      "fields, where it is, the quantity measured in the model and how, the details that draw it and the "
      "schedules. What only a product, a maker or the designer can say stays «to be defined»; the general "
      "provisions are the designer's."),
     "specification", {},
     [("caderno", "doc.spec.generate", {"document": "caderno_encargos"})]),
    ("texto_projetista", ("Acrescentar texto do projetista", "Add the designer's text"),
     ("Acrescenta um parágrafo seu a uma secção da memória descritiva (a chave da secção: objetivos, organizacao, "
      "ambiente, final, …). Trancado, fica sempre, mesmo quando a memória é gerada de novo.",
      "Adds a paragraph of yours to a section of the descriptive report. Locked, it always stays, even when the "
      "report is made again."),
     "specification", {"section": _TD_SECTION, "text": _TD_TEXT, "locked": _TD_LOCKED},
     [("texto", "doc.spec.paragraph", {"document": "memoria_descritiva", "section": {"$input": "section"},
                                        "text": {"$input": "text"}, "locked": {"$input": "locked"}}),
      ("memoria", "doc.spec.generate", {"document": "memoria_descritiva"})]),
    ("verificar_documentacao", ("Verificar consistência documental", "Check the documents' consistency"),
     ("Confronta a documentação escrita e o registo de pormenores com o modelo: documento desatualizado, texto do "
      "projetista que o modelo contradiz (uma espessura de parede que nenhuma parede tem, um sistema que não existe), "
      "campos por definir, secções por escrever, pormenores desatualizados ou aprovados a rever. Não corrige nada.",
      "Sets the written documents and the register of details against the model. It corrects nothing."),
     "specification", {},
     [("verificar", "doc.spec.check", {})]),
    ("emitir_memoria", ("Emitir memória descritiva", "Issue the descriptive report"),
     ("Emite a versão atual da memória descritiva: fica guardada como está. Uma alteração do modelo depois disso "
      "dá uma nova versão (revisão) — a emitida nunca é alterada.",
      "Issues the current version of the descriptive report: it is kept as it is. A change of the model afterwards "
      "gives a new version — the issued one is never changed."),
     "specification", {},
     [("emitir", "doc.spec.issue", {"document": "memoria_descritiva"})]),
    # (doc.spec.export writes files: no automation of origin runs it — tests/test_automation_library; it is the
    #  architect's to put in an automation of his own, and the MCP's)
    # (0.713) AutoVisualSchedule — docs/ARQSYNTH_AUTOVISUALSCHEDULE.md
    ("mapa_bancadas_is", ("Mapa de bancadas das instalações sanitárias", "Worktops of the sanitary rooms"),
     ("Encontra as bancadas das instalações sanitárias (as das cozinhas ficam de fora), mede cada uma no seu próprio "
      "referencial — comprimento, profundidade, espessura, recortes, altura de instalação —, junta as iguais (uma "
      "rodada é a mesma; uma espelhada não), dá-lhes códigos (BC-001…) e faz uma ficha de cada modelo: imagem "
      "sombreada, planta e alçado cotados, planta de localização e a tabela com a origem de cada valor; e o mapa "
      "com todas. Nada é inventado: o que o modelo não diz fica «por definir». Correr outra vez põe as fichas em dia "
      "sem duplicar e mantém os códigos.",
      "Finds the worktops of the sanitary rooms (the kitchens' are left out), measures each one in its own frame — "
      "length, depth, thickness, cut-outs, installation height —, joins the equal ones (one turned is the same; one "
      "mirrored is not), codes them (BC-001…) and makes a ficha of each model: a shaded picture, the plan and front "
      "elevation dimensioned, a location plan and the table with where each value came from; and the map of them "
      "all. Nothing is invented: what the model does not say stays «to be defined». Run again, the fichas are "
      "brought up to date, not doubled, their codes kept."),
     "visual", {"where": _VIS_WHERE, "paper": _VIS_PAPER},
     _vis_where("mapa_bancadas_is", "doc.visual.map",
                {"category": "bancada", "uses": ["sanitario"], "exclude_uses": ["cozinha"], "purpose": "technical",
                 "paper": {"$input": "paper"}})),
    _vis_map("mapa_visual", ("Gerar mapa visual", "Make a visual map"),
             ("Um mapa visual dos componentes escolhidos (bancadas, armários, portas, janelas, equipamentos…): os "
              "iguais juntos e codificados, uma ficha técnica de cada modelo com as vistas cotadas, a localização e "
              "as propriedades (com a origem de cada valor), e o mapa coletivo. Correr outra vez não duplica.",
              "A visual map of the components chosen (worktops, cabinets, doors, windows, equipment…): the equal ones "
              "joined and coded, a technical ficha of each model with its dimensioned views, its location and its "
              "properties (with where each value came from), and the collective map. Run again, nothing is doubled."),
             "technical"),
    ("ficha_individual", ("Gerar ficha individual", "Make a ficha"),
     ("Uma ficha visual de cada elemento selecionado: as suas vistas cotadas no seu próprio referencial, a "
      "localização e as propriedades. Também no menu do botão direito de um elemento («Gerar ficha visual»).",
      "A visual ficha of each selected element: its views dimensioned in its own frame, its location and its "
      "properties. Also in an element's right-button menu («Make a visual ficha»)."),
     "visual", {}, [("ficha", "doc.visual.card", {"elements": {"$context": "selection"}})]),
    _vis_map("catalogo_componentes", ("Gerar catálogo de componentes", "Make a components catalogue"),
             ("Nível 1 — visual, para o cliente: a imagem de cada modelo, o código, a descrição, os materiais e as "
              "dimensões principais.",
              "Level 1 — visual, for the client: each model's picture, its code, its description, its materials and "
              "its main sizes."), "client", composition="grid"),
    _vis_map("mapa_fornecedor", ("Gerar mapa para fornecedor", "Make a supplier's map"),
             ("Nível 2 — informativo, para fornecedores: vistas, dimensões gerais, quantidades, materiais, "
              "acabamentos e referências. Sem o nome do cliente nem o local da obra no carimbo.",
              "Level 2 — informative, for suppliers: views, overall sizes, quantities, materials, finishes and "
              "references. Without the client's name nor the site in the title block."), "supplier"),
    _vis_map("consulta_precos", ("Gerar consulta de preços", "Make a request for prices"),
             ("Nível 2, para consulta de preços: o mapa com o código, a descrição, as dimensões, o material, o "
              "acabamento, a quantidade e a unidade, e colunas em branco para o prazo, as observações, o preço "
              "unitário, o preço total e a proposta alternativa. Exporta-se em PDF e em Excel (Mais ▸ Exportar "
              "mapas visuais…). Sem dados do cliente.",
              "Level 2, to ask for prices: the map with the code, description, sizes, material, finish, quantity and "
              "unit, and blank columns for the lead time, notes, unit price, total price and an alternative. "
              "Exported as PDF and Excel (More ▸ Export the visual maps…). No client's data."), "quote"),
    _vis_map("mapa_instalacao", ("Gerar mapa de instalação", "Make an installation map"),
             ("Nível 3 — técnico, para empreiteiros e instaladores: vistas cotadas, localização, espessuras, alturas "
              "de instalação e as especificações que o modelo tem.",
              "Level 3 — technical, for contractors and installers: dimensioned views, location, thicknesses, "
              "installation heights and the specifications the model has."), "installation"),
    _vis_map("mapa_fabrico", ("Gerar mapa de fabrico", "Make a fabrication map"),
             ("Nível 4 — fabrico: perspetiva, planta e alçados cotados, recortes, materiais. Uma ficha só é dada "
              "como pronta para fabrico quando o acabamento, os bordos, as tolerâncias e as fixações estão "
              "definidos (Completar ficha); até lá diz o que falta. Não substitui o desenho do fabricante.",
              "Level 4 — fabrication: perspective, plan and elevations dimensioned, cut-outs, materials. A ficha is "
              "only said ready for fabrication when the finish, the edges, the tolerances and the fixings are "
              "defined (Complete a ficha); until then it says what is missing. It does not replace the maker's "
              "drawing."), "fabrication"),
    ("agrupar_componentes", ("Agrupar componentes semelhantes", "Group similar components"),
     ("Diz quais os componentes iguais (com tolerância de 5 mm), os espelhados, os do mesmo tipo com outras medidas "
      "e os iguais noutro material — sem fazer folhas nem mudar nada.",
      "Tells which components are equal (to 5 mm), the mirrored ones, those of one type with other sizes and the "
      "equal ones in another material — making no sheets, changing nothing."),
     "visual", {"category": _VIS_CATEGORY},
     [("agrupar", "doc.visual.group", {"category": {"$input": "category"}})]),
    ("comparar_componentes", ("Comparar componentes", "Compare components"),
     ("O que mudou em cada componente desde a última emissão dos mapas (ou desde que foram feitos): dimensões, "
      "recortes, material, quantidade, localização — e quais precisam de nova consulta de preços ou de revisão de "
      "fabrico. Não muda nada.",
      "What changed in each component since the maps were last issued (or made): sizes, cut-outs, material, "
      "quantity, location — and which need a new request for prices or their fabrication checked again. It "
      "changes nothing."),
     "visual", {}, [("comparar", "doc.visual.compare", {})]),
    ("atualizar_mapas", ("Atualizar mapas", "Update the maps"),
     ("Refaz os mapas visuais a partir do modelo: mantém os códigos e o que escreveu à mão, não duplica fichas. Uma "
      "ficha já emitida nunca muda em silêncio: fica dita desatualizada até nova emissão.",
      "Makes the visual maps again from the model: the codes and what you wrote by hand are kept, no ficha is "
      "doubled. An issued ficha never changes silently: it is said outdated until issued again."),
     "visual", {}, [("atualizar", "doc.visual.update", {})]),
    ("verificar_mapas", ("Verificar mapas visuais", "Check the visual maps"),
     ("Antes de publicar: componentes sem código, dimensões inválidas, materiais desconhecidos, sem localização, "
      "propriedades em falta, códigos duplicados, fichas desatualizadas, informação insuficiente para fabrico — "
      "como erros, avisos, recomendações e informações.",
      "Before publishing: components without a code, invalid sizes, unknown materials, no location, missing "
      "properties, duplicate codes, outdated fichas, not enough for fabrication — as errors, warnings, "
      "recommendations and information."),
     "visual", {}, [("verificar", "doc.visual.check", {})]),
    ("emitir_mapas", ("Emitir mapas visuais", "Issue the visual maps"),
     ("Guarda os mapas como estão numa revisão (01, 02…) que nunca muda e escreve-a nas folhas. Uma alteração do "
      "modelo depois disso aparece em «Comparar componentes» e pede nova emissão.",
      "Keeps the maps as they are in a revision (01, 02…) that never changes, written on their sheets. A change of "
      "the model afterwards shows in «Compare components» and asks for a new issue."),
     "visual", {}, [("emitir", "doc.visual.issue", {})]),
    ("cotar_exterior", ("Cotar por fora", "Dimension outside"),
     ("As filas de cotas à volta do edifício, em cada planta: vãos, paredes interiores, cantos e total — as que o "
      "perfil de documentação pede. Correr outra vez refaz as mesmas cotas, não as duplica.",
      "The rows of dimensions round the building, on each plan: openings, inner walls, corners and overall — those "
      "the documentation profile asks for. Run again, the same dimensions are made again, not doubled."),
     "dimension", {"scope": _SCOPE},
     _by_scope("cotar", "doc.dimensions.exterior", _EXTERIOR)),
    ("cotar_interior", ("Cotar por dentro", "Dimension inside"),
     ("A largura e a profundidade de cada compartimento, de parede a parede, em cada planta.",
      "Each room's width and depth, from wall to wall, on each plan."),
     "dimension", {"scope": _SCOPE},
     _by_scope("cotar", "doc.dimensions.interior", _INTERIOR)),
    ("cotar_plantas", ("Cotar as plantas", "Dimension the plans"),
     ("As cotas por fora e, se o perfil as pedir, as cotas por dentro, em todos os pisos, num só passo.",
      "The outside dimensions and, when the profile asks for them, the inside ones, on every storey, in one step."),
     "dimension", {},
     [("fora", "doc.dimensions.exterior", _EXTERIOR),
      ("dentro", "doc.dimensions.interior", _INTERIOR,
       {"when": {"profile": "dimensions.interior", "op": "ne", "value": False}})]),
    ("tirar_cotas", ("Tirar as cotas automáticas", "Remove the automatic dimensions"),
     ("Tira das plantas as cotas postas pelas automações. As cotas desenhadas à mão ficam.",
      "Takes the dimensions the automations placed off the plans. Those drawn by hand stay."),
     "dimension", {"scope": _SCOPE},
     _by_scope("tirar", "doc.dimensions.clear", {})),
    ("numerar_vaos", ("Numerar portas e janelas", "Number doors and windows"),
     ("Numera de novo todas as portas (P1, P2…) e janelas (J1, J2…), piso a piso, pela ordem de leitura da planta.",
      "Numbers every door (P1, P2…) and window (J1, J2…) again, storey by storey, in the plan's reading order."),
     "annotation", {},
     [("numerar", "doc.openings.renumber", {})]),
    ("folhas_por_piso", ("Folhas por piso", "Sheets by storey"),
     ("Uma folha com a planta de cada piso, no papel e com o carimbo do perfil; se o perfil pedir, uma folha de "
      "alçados e uma de cortes. Uma folha que já existe com o mesmo nome não é feita outra vez.",
      "A sheet with each storey's plan, on the profile's paper and title block; when the profile asks, a sheet of "
      "elevations and one of sections. A sheet already there with the same name is not made again."),
     "sheets", {},
     [("folhas", "doc.sheets.by_storey", _SHEETS)]),
    # (0.738) AutoCoordination
    ("o_que_esta_desatualizado", ("O que está desatualizado", "What is out of date"),
     ("Uma só lista do que já não corresponde ao modelo: acabamentos, mobiliário, estrutura, instalações "
      "(águas, esgotos, eletricidade, telecomunicações, climatização, solar, gás), cotas, pormenores, memórias, mapas "
      "visuais e folhas. Cada linha diz onde está e com que automação se resolve. Não inclui o Verificador nem a janela de colisões. Não muda nada.",
      "One list of what no longer matches the model: finishes, furniture, structure, installations "
      "(water, drainage, electricity, telecommunications, air conditioning, solar, gas), dimensions, details, reports, "
      "visual maps and sheets. Each line says where it is and which automation solves it. "
      "The Verifier and the clash window are not in it. It changes nothing."),
     "coordination", {}, [("lista", "doc.coord.pending", {})]),
    ("atualizar_o_seguro", ("Atualizar o que é seguro", "Update what is safe"),
     ("Refaz, num só passo de desfazer, os acabamentos dos compartimentos já acabados, as cotas automáticas, a lista de "
      "pormenores e os mapas visuais por emitir. Não mexe no mobiliário, na estrutura nem nas redes, nem no que está "
      "trancado, posto à mão, aprovado ou emitido: isso fica dito para decidir.",
      "Makes again, in one undo step, the finishes of the rooms already finished, the automatic dimensions, the list of "
      "details and the visual maps not issued. It leaves the furniture, the structure and the networks alone, and what is "
      "locked, placed by hand, approved or issued: that is told, for you to decide."),
     "coordination", {}, [("atualizar", "doc.coord.update", {})]),
    ("dependencias_do_elemento", ("O que depende do elemento selecionado", "What hangs on the selected element"),
     ("Diz o que depende do elemento selecionado: portas e janelas, compartimentos, revestimentos, instalações, cotas, pormenores, documentos, tabelas e folhas. Diz também "
      "de que ele depende. Em cada coisa diz se acompanha sozinha, se o programa a atualiza ou se é para rever. Não muda nada.",
      "Tells what hangs on the selected element: doors and windows, rooms, finishes, services, dimensions, details, documents, schedules and sheets. It also tells what it "
      "hangs on. For each thing it says whether it goes by itself, whether the program updates it or whether it is to be reviewed. Changes nothing."),
     "coordination", {}, [("dependencias", "doc.coord.related", {"elements": {"$context": "selection"}})]),
    ("impacto_de_mudar", ("O que acontece se mudar o elemento selecionado", "What happens if the selected element changes"),
     ("Ensaia mover ou apagar o elemento selecionado e desfaz: o projeto fica como está. Diz o que mudaria sozinho, os compartimentos com nova área, as cotas e as quantidades "
      "antes e depois, os conflitos novos e o que passava a ser preciso rever. Para fazer mesmo a alteração use o painel Coordenação, separador «Antes de mudar».",
      "Tries moving or deleting the selected element and undoes it: the project stays as it is. It tells what would change by itself, the rooms with a new area, the dimensions "
      "and quantities before and after, the new conflicts and what would have to be reviewed. To make the change for good use the Coordination panel, «Before changing» tab."),
     "coordination", {"change": {"type": "string", "enum": ["move", "delete"], "default": "move", "title": ("Alteração", "Change"),
                                 "labels": {"move": ("Mover", "Move"), "delete": ("Apagar", "Delete")}},
                      "dx": {"type": "number", "default": 0.0, "title": ("Para a direita, eixo X (m)", "To the right, X axis (m)")},
                      "dy": {"type": "number", "default": 0.0, "title": ("Para cima na planta, eixo Y (m)", "Up in the plan, Y axis (m)")}},
     [("impacto", "doc.coord.impact", {"elements": {"$context": "selection"}, "change": {"$input": "change"}, "dx": {"$input": "dx"},
                                       "dy": {"$input": "dy"}})]),
    ("verificar", ("Verificar o projeto", "Check the project"),
     ("Conta o que o modelo tem e corre o Verificador com as regras ativas no projeto. Não altera nada.",
      "Counts what the model has and runs the Verifier with the rules active in the project. It changes nothing."),
     "check", {},
     [("resumo", "doc.model.summary", {}),
      ("verificar", "doc.check.run", {})]),
    ("regularizar_gerar", ("Regularizar e gerar BIM", "Regularise and generate BIM"),
     ("A partir da Concepção: regulariza a planta e gera as paredes, as portas, as janelas e os ambientes. Precisa "
      "de compartimentos desenhados na aba Concepção.",
      "From the Concept: regularises the plan and generates the walls, doors, windows and rooms. It needs rooms "
      "drawn in the Concept tab."),
     "concept", {},
     [("regularizar", "concept.regularise", {}),
      ("gerar", "concept.generate", {})]),
    ("documentacao_base", ("Documentação base", "Basic documentation"),
     ("Numera as portas e janelas, cota as plantas por fora e (se o perfil pedir) por dentro, faz as folhas por piso "
      "e corre o Verificador — tudo num só passo de desfazer. É a primeira versão de «Gerar documentação do "
      "projeto»: ainda não faz cortes, mapas, etiquetas de vãos nem publica.",
      "Numbers the doors and windows, dimensions the plans outside and (when the profile asks) inside, makes the "
      "sheets by storey and runs the Verifier — all in one undo step. The first version of «Generate the project's "
      "documentation»: no sections, schedules, opening tags or publishing yet."),
     "flows", {},
     [("resumo", "doc.model.summary", {}),
      ("numerar", "doc.openings.renumber", {}, {"on_error": "skip"}),
      ("fora", "doc.dimensions.exterior", _EXTERIOR),
      ("dentro", "doc.dimensions.interior", _INTERIOR,
       {"when": {"profile": "dimensions.interior", "op": "ne", "value": False}}),
      ("folhas", "doc.sheets.by_storey", _SHEETS),
      ("verificar", "doc.check.run", {}, {"on_error": "skip"})]),
)


def _make(entry, lang):
    key, name, about, category, inputs, steps = entry
    k = 0 if lang == "pt" else 1
    made = []
    for item in steps:
        extra = copy.deepcopy(item[3]) if len(item) > 3 else {}
        made.append(flows.Step(id=item[0], command=item[1], params=copy.deepcopy(item[2]), **extra))
    shown = {}
    for name_in, prop in inputs.items():                # (the inputs' titles and labels, in the language asked)
        prop = dict(prop)
        for words in ("title", "help"):                  # (0.686: help — said when the mouse rests on it)
            if isinstance(prop.get(words), tuple):
                prop[words] = prop[words][k]
        if isinstance(prop.get("labels"), dict):
            prop["labels"] = {v: (words[k] if isinstance(words, tuple) else words)
                              for v, words in prop["labels"].items()}
        shown[name_in] = prop
    return flows.Flow(name=name[k], steps=made, uid="native-" + key, description=about[k], category=category,
                      author="ArqSynth", inputs=shown, native=True, slug=key)


def all_flows(lang="pt"):
    """The program's own automations, in the order they are listed."""
    return [_make(entry, lang) for entry in _FLOWS]


def get(key, lang="pt"):
    return next((_make(entry, lang) for entry in _FLOWS if entry[0] == key), None)


def keys():
    return [entry[0] for entry in _FLOWS]
