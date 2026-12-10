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
_FIN_ABOUT = (" Os valores são predefinições do projeto, não exigências legais nem garantia de desempenho.",
              " The values are the project's defaults, not legal requirements nor a guarantee of performance.")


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
      "(lavandarias, garagens, áreas técnicas, saúde…) são ditos, não acabados." + _FIN_ABOUT[0],
      "Applies to each bathroom and kitchen the finish profile of its use: floor, walls, ceiling, skirting and the "
      "zones its equipment asks for — at a shower tray or a bath, the walls' finish to the ceiling; at a kitchen's "
      "bench, from its top to the wall units. Each zone is a finish on the face of the wall that looks into the "
      "room, the doors and windows taken off, and it follows the wall. Run again, nothing is doubled; what you "
      "changed by hand or locked stays. The ordinary rooms (bedrooms, living rooms, corridors, offices, and those "
      "of no use given) get a floor, a skirting and a render with white paint — the paint only where the wall has "
      "a render in its own layers. Rooms of a specialised use (laundries, garages, plant rooms, healthcare…) are "
      "said, not finished." + _FIN_ABOUT[1]),
     "finishing", {"where": _WHERE, "walls": _FIN_WALLS, "height": _FIN_HEIGHT, "behind": _FIN_BEHIND,
                   "profile": _FIN_PROFILE},
     _by_where("acabar", "doc.finish.rooms",
               {"mode": {"$input": "walls"}, "wall_height": {"$input": "height"}, "behind": {"$input": "behind"},
                "profile": {"$input": "profile"}})),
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
      "a tinta fica indeterminada enquanto o material não tiver rendimento. Não altera nada.",
      "Measures the automatic finishes by room and by finish: area laid (openings taken off), gross area, area to "
      "buy (each cut piece counts whole, no breakage margin nor packs), pieces whole and cut, joints, skirting "
      "length. Glue and grout are estimated by a generic figure; paint stays not known while the material has no "
      "yield. It changes nothing."),
     "finishing", {"where": _WHERE},
     _by_where("quantidades", "doc.finish.quantities", {})),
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
