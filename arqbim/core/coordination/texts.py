"""(0.727) AutoCoordination's texts, Portuguese and English (joined to the Automation's, core/automation/texts.py)."""

STRINGS = {
    "auto.group.coordination": ("AutoCoordination — Coordenação", "AutoCoordination — Coordination"),
    "coord.cmd.update": ("Atualizar o que é seguro", "Update what is safe"),
    # the modules
    "coord.mod.finishes": ("Acabamentos", "Finishes"),
    "coord.mod.furniture": ("Mobiliário", "Furniture"),
    "coord.mod.structure": ("Estrutura", "Structure"),
    "coord.mod.networks": ("Águas e esgotos", "Water and drainage"),
    "coord.mod.electricity": ("Eletricidade", "Electricity"),
    "coord.mod.dimensions": ("Cotas", "Dimensions"),
    "coord.mod.details": ("Pormenores", "Details"),
    "coord.mod.documents": ("Memórias e caderno de encargos", "Reports and specification book"),
    "coord.mod.maps": ("Mapas visuais", "Visual maps"),
    "coord.mod.sheets": ("Folhas", "Sheets"),
    # the list
    "coord.level.conflict": ("Conflitos ({n})", "Conflicts ({n})"),
    "coord.level.review": ("A rever por si ({n})", "For you to review ({n})"),
    "coord.level.safe": ("«Atualizar o que é seguro» resolve ({n})", "«Update what is safe» solves ({n})"),
    "coord.level.unknown": ("Não foi possível verificar ({n})", "Could not be checked ({n})"),
    "coord.solve": (" → {name}", " → {name}"),
    "coord.more": ("… e mais {n}", "… and {n} more"),
    "coord.fresh": ("Em dia: {names}", "Up to date: {names}"),
    "coord.live": ("Tabelas, plantas, cortes, alçados e folhas leem o modelo: não precisam de ser atualizados",
                   "Schedules, plans, sections, elevations and sheets read the model: they need no update"),
    "coord.not_approved": ("Em dia não quer dizer calculado, verificado nem aprovado",
                           "Up to date does not mean calculated, verified or approved"),
    "coord.data.none": (": o projeto ainda não tem acabamentos, cotas automáticas, estrutura, redes, pormenores, "
                        "memórias nem mapas para verificar",
                        ": the project has no finishes, automatic dimensions, structure, networks, details, reports "
                        "or maps to check yet"),
    "coord.data.fresh": (": nada desatualizado no que foi verificado", ": nothing out of date in what was checked"),
    "coord.data.pending": (": conflitos {conflict} · a rever {review} · atualizam-se em segurança {safe}",
                           ": conflicts {conflict} · to review {review} · safely updated {safe}"),
    "coord.data.unknown": (" · por verificar {n}", " · not checked {n}"),
    "coord.data.updated": (": atualizado — {names}", ": updated — {names}"),
    "coord.data.nothing": (": nada para atualizar em segurança", ": nothing to update safely"),
    "coord.data.left": ("; fica para si: conflitos {conflict} · a rever {review}",
                        "; left for you: conflicts {conflict} · to review {review}"),
    "coord.data.would": (": atualizaria — {names}", ": would update — {names}"),
    "coord.failed": ("{module}: não foi possível ler ({why})", "{module}: could not be read ({why})"),
    "coord.err.failed": ("{module}: {why}", "{module}: {why}"),
    # what was brought up to date
    "coord.did.finishes": ("Acabamentos: feitos {new} · mudados {changed} · tirados {gone} · compartimentos {n}",
                           "Finishes: made {new} · changed {changed} · taken away {gone} · rooms {n}"),
    "coord.did.dimensions": ("Cotas automáticas: linhas feitas {made} · tiradas {gone}",
                             "Automatic dimensions: strings made {made} · taken away {gone}"),
    "coord.did.details": ("Lista de pormenores: novos {made} (por desenhar) · com outros lugares {changed} · sem lugar no modelo {stale}",
                          "List of details: new {made} (to be drawn) · with other places {changed} · with no place in the model {stale}"),
    "coord.did.maps": ("Mapas visuais: {names}", "Visual maps: {names}"),
    # the rows
    "coord.finishes.stale": ("já não correspondem ao compartimento — por fazer {new} · por mudar {changed} · a mais {gone}",
                             "they no longer match the room — to make {new} · to change {changed} · too many {gone}"),
    "coord.finishes.more": ("e mais compartimentos: {n}", "and more rooms: {n}"),
    "coord.furniture.room": ("casos {n}: {what}", "cases {n}: {what}"),
    "coord.furniture.more": ("casos noutros compartimentos: {n}", "cases in other rooms: {n}"),
    "coord.structure.stale": ("a estrutura automática já não corresponde à arquitetura: peças por fazer {made} · a mais "
                              "{taken}", "the automatic structure no longer matches the architecture: members to make "
                              "{made} · too many {taken}"),
    "coord.networks.to_size": ("{system}: tubos com diâmetro diferente do que o cálculo pede: {n}",
                               "{system}: pipes with a diameter other than the calculation asks for: {n}"),
    "coord.networks.problems": ("{system}: há problemas que nenhum diâmetro resolve ({n})",
                                "{system}: there are problems no diameter solves ({n})"),
    "coord.networks.pending": ("diâmetros por verificar, por faltarem dados ou ligações: {names}",
                               "diameters not checked, for want of data or joints: {names}"),
    "coord.networks.warning": ("avisos de ligação das redes: {n}", "warnings on the networks' joints: {n}"),
    "coord.networks.clash": ("tubos que cruzam vigas, pilares ou outras redes: {n}",
                             "pipes crossing beams, columns or other networks: {n}"),
    "coord.electricity.faults": ("tomadas ou interruptores onde não devem estar: {names}",
                                 "outlets or switches where they should not be: {names}"),
    "coord.electricity.unfed": ("equipamento ou pontos sem circuito: {names}", "equipment or points in no circuit: {names}"),
    "coord.electricity.circuits": ("circuitos fora do que as regras do programa aceitam: {names}",
                                   "circuits outside what the program's rules take: {names}"),
    "coord.electricity.dark": ("compartimentos sem luz: {names}", "rooms with no light: {names}"),
    "coord.dimensions.exterior": ("exteriores, já não mostram o modelo — fachadas: {n}",
                                  "outside ones, they no longer show the model — façades: {n}"),
    "coord.dimensions.interior": ("interiores, já não mostram o modelo — compartimentos: {n}",
                                  "inside ones, they no longer show the model — rooms: {n}"),
    "coord.dimensions.by_hand": ("; refazê-las perdia ajustes seus: {n}",
                                 "; making them again would lose adjustments of yours: {n}"),
    "coord.dimensions.unknown": ("automáticas, de uma versão anterior: o programa não sabe como foram pedidas. "
                                 "Refaça-as uma vez para passarem a ser verificadas",
                                 "automatic ones of an earlier version: the program does not know how they were "
                                 "asked. Make them again once to have them checked"),
    "coord.dimensions.lost": ("linhas presas a um elemento que já não existe: {n}",
                              "strings hung on an element that is gone: {n}"),
    "coord.details.stale": ("a lista já não corresponde ao modelo — novos {new} · sem lugar no modelo {gone} · com outros "
                            "lugares {changed}", "the list no longer matches the model — new {new} · with no place in the "
                            "model {gone} · with other places {changed}"),
    "coord.details.approved": ("{names}: já revistos ou aprovados, e a construção que documentam mudou",
                               "{names}: already reviewed or approved, and the construction they document changed"),
    "coord.documents.stale": ("{name}: o modelo mudou desde que foi gerado", "{name}: the model changed since it was made"),
    "coord.documents.issued": ("{name}: o modelo mudou desde que foi emitido. O emitido fica como está; pede nova versão",
                               "{name}: the model changed since it was issued. The issued one stays; it asks for a new "
                               "version"),
    "coord.maps.stale": ("{name}: componentes mudados {changed} · novos {new} · a menos {gone}",
                         "{name}: components changed {changed} · new {new} · gone {gone}"),
    "coord.maps.issued": ("{name}: mudou desde a emissão (componentes mudados {changed} · novos {new} · a menos {gone}). O "
                          "emitido fica como está; pede nova emissão",
                          "{name}: changed since it was issued (components changed {changed} · new {new} · gone "
                          "{gone}). The issued one stays; it asks for a new issue"),
    "coord.maps.by_hand": ("; atualizar tirava uma folha onde pôs outros desenhos", "; updating would remove a sheet you "
                           "put other drawings on"),
    "coord.sheets.lost": ("a folha tem uma vista que já não existe no projeto", "the sheet has a view that is no longer "
                          "in the project"),
}
