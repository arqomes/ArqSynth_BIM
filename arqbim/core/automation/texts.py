"""(0.674) The «Automação» tab's texts, Portuguese and English (joined to the program's table by i18n.py)."""

STRINGS = {
    "mod.automation": ("Automação", "Automation"),
    "tip.mod.automation": ("Automação: a biblioteca de automações (cotar, numerar, fazer as folhas, verificar…), o "
                           "perfil de documentação do projeto e o histórico do que correu. Outra vez: recolhe o "
                           "painel.",
                           "Automation: the library of automations (dimension, number, make the sheets, check…), the "
                           "project's documentation profile and the history of what ran. Again: folds the panel."),
    "auto.title": ("Automação", "Automation"),
    "auto.profile": ("Perfil:", "Profile:"),
    "auto.profile_tip": ("O perfil de documentação do projeto: o que as automações leem (que filas de cotas, o papel "
                         "das folhas…). São preferências, não exigências legais. Fica guardado com o projeto.",
                         "The project's documentation profile: what the automations read (which rows of dimensions, "
                         "the sheets' paper…). Preferences, not legal requirements. Kept with the project."),
    "auto.profile_mine": ("{name} (seu)", "{name} (yours)"),
    "auto.cmd.profile": ("Perfil de documentação", "Documentation profile"),
    "auto.search": ("Procurar automação…", "Find an automation…"),
    "auto.group.favorites": ("Favoritos", "Favourites"),
    "auto.group.concept": ("AutoConcepção", "AutoConcept"),
    "auto.group.model": ("AutoModelação", "AutoModelling"),
    "auto.group.dimension": ("AutoCotagem", "AutoDimension"),
    "auto.group.annotation": ("AutoAnotação", "AutoAnnotation"),
    "auto.group.views": ("AutoVistas", "AutoViews"),
    "auto.group.schedules": ("AutoMapas", "AutoSchedules"),
    "auto.group.sheets": ("AutoPaginação", "AutoSheet"),
    "auto.group.check": ("AutoVerificação", "AutoCheck"),
    "auto.group.publish": ("AutoPublicação", "AutoPublish"),
    "auto.group.flows": ("AutoFluxos", "AutoFlows"),
    "auto.native_tip": ("Automação do programa. Não se altera: «Mais ▸ Duplicar» faz uma cópia sua.",
                        "The program's own automation. It cannot be changed: «More ▸ Duplicate» makes your copy."),
    "auto.mine_tip": ("Automação sua, guardada neste computador para todos os projetos.",
                      "Your own automation, kept on this computer for every project."),
    "auto.none": ("Escolha uma automação na lista.", "Choose an automation in the list."),
    "auto.steps": ("Passos: {steps}", "Steps: {steps}"),
    "auto.where": ("Corre em: {what}", "Runs on: {what}"),
    "auto.where.project": ("o projeto todo ({n} piso(s))", "the whole project ({n} storey(s))"),
    "auto.where.no_storeys": ("um projeto ainda sem pisos", "a project with no storeys yet"),
    "auto.cannot": ("Não pode correr: {why}", "It cannot run: {why}"),
    "auto.trial": ("Ensaiar", "Try"),
    "auto.tip.trial": ("Corre a automação e desfaz logo: diz o que seria criado, alterado e removido, sem alterar o "
                       "projeto.",
                       "Runs the automation and undoes it at once: says what would be created, changed and removed, "
                       "the project left as it is."),
    "auto.run": ("Executar", "Run"),
    "auto.tip.run": ("Corre a automação no projeto. Tudo o que ela fizer é um só passo: Ctrl+Z desfaz tudo.",
                     "Runs the automation on the project. Everything it does is one step: Ctrl+Z undoes it all."),
    "auto.favorite": ("Favorito", "Favourite"),
    "auto.tip.favorite": ("Põe ou tira a automação escolhida dos Favoritos, no cimo da lista.",
                          "Puts the chosen automation in the Favourites, at the top of the list, or takes it out."),
    "auto.more": ("Mais", "More"),                      # (the button draws its own ▾: it has a menu)
    "auto.tip.more": ("Duplicar, mudar o nome, apagar, importar, exportar; o histórico do que correu.",
                      "Duplicate, rename, delete, import, export; the history of what ran."),
    "auto.duplicate": ("Duplicar", "Duplicate"),
    "auto.rename": ("Mudar o nome…", "Rename…"),
    "auto.delete": ("Apagar", "Delete"),
    "auto.import": ("Importar…", "Import…"),
    "auto.export": ("Exportar…", "Export…"),
    "auto.history": ("Histórico…", "History…"),
    "auto.ask.name": ("Nome da automação:", "The automation's name:"),
    "auto.confirm.delete": ("Apagar «{name}» da biblioteca? Sai de todos os projetos (o que já fez nos projetos "
                            "fica).",
                            "Delete «{name}» from the library? It leaves every project (what it did in them stays)."),
    "auto.file_filter": ("Automação ArqSynth (*.json)", "ArqSynth automation (*.json)"),
    "auto.loading": ("O modelo ainda está a ser lido.", "The model is still being read."),
    "auto.progress": ("A executar «{name}»…", "Running «{name}»…"),
    "auto.cancel": ("Cancelar", "Cancel"),
    "auto.result.done": ("Feito em {s} s: {c} criado(s), {m} alterado(s), {r} removido(s). Ctrl+Z desfaz tudo.",
                         "Done in {s} s: {c} created, {m} changed, {r} removed. Ctrl+Z undoes it all."),
    "auto.result.nothing": ("Feito em {s} s. Não alterou o projeto.", "Done in {s} s. The project was not changed."),
    "auto.result.trial": ("Ensaio — nada foi alterado. Executar criaria {c}, alteraria {m} e removeria {r}.",
                          "Trial — nothing was changed. Running it would create {c}, change {m} and remove {r}."),
    "auto.result.failed": ("Não foi feito e nada foi alterado. {why}", "Not done, and nothing was changed. {why}"),
    "auto.result.cancelled": ("Cancelada. Nada foi alterado.", "Cancelled. Nothing was changed."),
    "auto.result.invalid": ("Não pode correr: {why}", "It cannot run: {why}"),
    "auto.step.done": ("✓ {name}{what}", "✓ {name}{what}"),
    "auto.step.left_out": ("– {name}: não se aplica (a condição do passo)", "– {name}: not applicable (its condition)"),
    "auto.step.skipped": ("! {name}: saltado — {why}", "! {name}: skipped — {why}"),
    "auto.step.external": ("– {name}: não corre num ensaio (escreve ficheiros)",
                           "– {name}: not run in a trial (it writes files)"),
    "auto.step.failed": ("✗ {name}: {why}", "✗ {name}: {why}"),
    "auto.step.not_run": ("– {name}: não correu", "– {name}: not run"),
    "auto.data.dims": (": {n} cota(s) em {k} piso(s)", ": {n} dimension(s) on {k} storey(s)"),
    "auto.data.dims_none": (": não havia paredes para cotar", ": there were no walls to dimension"),
    # (0.676) placed again: what was there and the same is left; what was done by hand is kept, or said lost
    "auto.data.dims_same": (" — já estavam postas, ficaram como estavam", " — already placed, left as they were"),
    "auto.data.dims_by_hand": ("; {n} fiada(s) com ajustes feitos à mão, mantidos",
                               "; {n} row(s) with adjustments made by hand, kept"),
    "auto.data.dims_lost": ("; {n} ajuste(s) feito(s) à mão sem lugar (a cota deixou de existir)",
                            "; {n} adjustment(s) made by hand with no place (the dimension is gone)"),
    "info.dims_by_hand": ("{n} fiada(s) com ajustes feitos à mão: mantidos.",
                          "{n} row(s) with adjustments made by hand: kept."),
    "info.dims_lost": ("{n} ajuste(s) feito(s) à mão ficou(aram) sem lugar: a cota deixou de existir.",
                       "{n} adjustment(s) made by hand had no place: the dimension is gone."),
    # (0.677) AutoFurnishing (docs/ARQSYNTH_AUTOFURNISHING.md)
    # (0.691) AutoStructure (docs/ARQSYNTH_AUTOSTRUCTURE.md)
    "auto.group.structure": ("AutoStructure", "AutoStructure"),
    "struct.cmd_strategy": ("Estratégia estrutural", "Structural strategy"),
    "struct.cmd_generate": ("Gerar a estrutura", "Generate the structure"),
    "struct.cmd_clear": ("Tirar a estrutura automática", "Remove the automatic structure"),
    "struct.cmd_lock": ("Trancar a estrutura", "Lock structure"),
    "struct.cmd_unlock": ("Destrancar a estrutura", "Unlock structure"),
    "struct.cmd_zone": ("Zonas estruturais", "Structural zones"),
    "struct.no_walls": ("Não há paredes retas para ler: desenhe primeiro as paredes do edifício.",
                        "There are no straight walls to read: draw the building's walls first."),
    "struct.need_room": ("Selecione primeiro o ambiente (ou os ambientes) a fechar ou abrir a pilares.",
                         "Select the room (or rooms) to close or open to columns first."),
    "struct.bad_span": ("O vão máximo tem de estar entre {least} e {most} m (0: o do objetivo).",
                        "The span must be between {least} and {most} m (0: the intent's)."),
    "struct.bad_type": ("«{type}» não é um tipo de pilar ou de viga do catálogo nem do projeto.",
                        "«{type}» is not a column or beam type of the catalogue or of the project."),
    "struct.lock.need": ("Selecione primeiro os pilares ou as vigas a trancar.",
                         "Select the columns or beams to lock first."),
    "struct.lock.need_unlock": ("Selecione primeiro os pilares ou as vigas a destrancar.",
                                "Select the columns or beams to unlock first."),
    "struct.check_failed": ("A estrutura tem {n} erro(s) por resolver.", "The structure has {n} error(s) to solve."),
    "struct.check_stale": ("A estrutura não está em dia com a arquitetura: gere-a outra vez.",
                           "The structure is not up to date with the architecture: generate it again."),
    "struct.state.none": ("Sem estrutura gerada", "No structure generated"),
    "struct.state.conceptual": ("Proposta conceptual", "Conceptual proposal"),
    "struct.state.presized": ("Pré-dimensionada", "Pre-sized"),
    "struct.state.analysed": ("Analisada", "Analysed"),
    "struct.state.pending": ("Verificações pendentes", "Verifications pending"),
    "struct.state.verified": ("Verificada pelo motor regulamentar implementado",
                              "Verified by the regulation engine implemented"),
    "struct.state.reviewed": ("Revista pelo engenheiro responsável", "Reviewed by the engineer in charge"),
    "struct.state.approved": ("Aprovada pelo responsável técnico", "Approved by the technical lead"),
    "struct.note.phase": (
        "Nesta fase o objetivo só define o vão máximo entre apoios e o peso dado a um pilar solto num "
        "compartimento: não há ainda pré-dimensionamento, custos nem comparação de alternativas.",
        "At this stage the intent only sets the span between supports and how much a column standing free in a "
        "room counts: there is no pre-sizing, no costs and no comparison of alternatives yet."),
    "struct.note.capped_by_context": (
        "O vão do objetivo ({intent_span} m) foi reduzido para {span} m pelo contexto de construção — um traçado "
        "mais simples e regular, não um coeficiente de segurança.",
        "The intent's span ({intent_span} m) was shortened to {span} m by the building context — a simpler, more "
        "regular layout, not a safety factor."),
    "struct.note.over_context": (
        "O vão indicado à mão ({span} m) está acima do que este contexto de construção recomenda ({cap} m).",
        "The span set by hand ({span} m) is over what this building context recommends ({cap} m)."),
    "struct.note.span_by_hand": ("Vão máximo indicado à mão: {span} m.", "Span set by hand: {span} m."),
    "struct.note.long_spans": (
        "Vãos longos pedem secções maiores, que só o pré-dimensionamento e a análise podem confirmar.",
        "Long spans ask for larger sections, which only pre-sizing and analysis can confirm."),
    "struct.note.cost_later": (
        "O custo ainda não é calculado: a base de custos locais e a comparação económica são de uma fase seguinte.",
        "Cost is not worked out yet: the local cost base and the economic comparison belong to a later phase."),
    "struct.note.carbon_later": (
        "O carbono incorporado ainda não é calculado: é de uma fase seguinte.",
        "Embodied carbon is not worked out yet: it belongs to a later phase."),
    "struct.need.soil": (
        "Sem dados geotécnicos: as fundações só podem ser um estudo preliminar condicionado.",
        "No geotechnical data: foundations can only be a conditioned preliminary study."),
    "struct.need.regulation": (
        "Regulamentação aplicável (país e versão) por confirmar: não se assume a regulamentação portuguesa.",
        "Applicable regulation (country and version) to be confirmed: the Portuguese one is not assumed."),
    "struct.need.loads": (
        "Ações (sobrecargas de utilização, vento, sismo) por confirmar nas definições da estrutura.",
        "Actions (imposed loads, wind, earthquake) to be confirmed in the structure's settings."),
    "struct.need.concrete_tests": (
        "Ensaios do betão (resistência à compressão) por garantir: a classe admitida no cálculo tem de ser "
        "confirmada em obra.",
        "Concrete tests (compressive strength) to be secured: the class taken in the design must be confirmed on "
        "site."),
    "struct.need.steel_certificate": ("Certificados do aço das armaduras por garantir.",
                                      "Certificates of the reinforcing steel to be secured."),
    "struct.need.supervision": ("Fiscalização da execução por garantir.", "Supervision of the works to be secured."),
    "struct.need.curing": ("Controlo da cura do betão por garantir.", "Control of the concrete's curing to be secured."),
    "struct.issue.planted_clear": (
        "{storey}: o pilar em ({x}; {y}) não pode descer — por baixo, em {under}, fica «{what}», que tem de ficar "
        "livre. Nasce na laje: precisa de uma viga de transição ou de mudar a arquitetura.",
        "{storey}: the column at ({x}; {y}) cannot go down — under it, on {under}, is «{what}», to be kept clear. It "
        "starts on the slab: it needs a transfer beam, or the architecture changed."),
    "struct.issue.planted_opening": (
        "{storey}: o pilar em ({x}; {y}) não pode descer — por baixo, em {under}, fica uma porta ou uma janela. "
        "Nasce na laje: precisa de uma viga de transição ou de mudar a arquitetura.",
        "{storey}: the column at ({x}; {y}) cannot go down — under it, on {under}, is a door or a window. It starts "
        "on the slab: it needs a transfer beam, or the architecture changed."),
    "struct.issue.planted_zone": (
        "{storey}: o pilar em ({x}; {y}) não pode descer — por baixo, em {under}, fica uma zona fechada a pilares. "
        "Nasce na laje: precisa de uma viga de transição ou de mudar a arquitetura.",
        "{storey}: the column at ({x}; {y}) cannot go down — under it, on {under}, is a zone closed to columns. It "
        "starts on the slab: it needs a transfer beam, or the architecture changed."),
    "struct.issue.transfer_clear": (
        "{storey}: o pilar em ({x}; {y}) não pode descer — por baixo, em {under}, fica «{what}», que tem de ficar "
        "livre. Nasce numa viga de transição de {span} m: solução possível, mas a viga recebe uma carga "
        "concentrada e tem de ser calculada pelo engenheiro.",
        "{storey}: the column at ({x}; {y}) cannot go down — under it, on {under}, is «{what}», to be kept clear. It "
        "starts on a transfer beam of {span} m: a possible solution, but the beam takes a concentrated load and is "
        "the engineer's to design."),
    "struct.issue.transfer_opening": (
        "{storey}: o pilar em ({x}; {y}) não pode descer — por baixo, em {under}, fica uma porta ou uma janela. "
        "Nasce numa viga de transição de {span} m: solução possível, mas a viga recebe uma carga concentrada e tem "
        "de ser calculada pelo engenheiro.",
        "{storey}: the column at ({x}; {y}) cannot go down — under it, on {under}, is a door or a window. It starts "
        "on a transfer beam of {span} m: a possible solution, but the beam takes a concentrated load and is the "
        "engineer's to design."),
    "struct.issue.transfer_zone": (
        "{storey}: o pilar em ({x}; {y}) não pode descer — por baixo, em {under}, fica uma zona fechada a pilares. "
        "Nasce numa viga de transição de {span} m: solução possível, mas a viga recebe uma carga concentrada e tem "
        "de ser calculada pelo engenheiro.",
        "{storey}: the column at ({x}; {y}) cannot go down — under it, on {under}, is a zone closed to columns. It "
        "starts on a transfer beam of {span} m: a possible solution, but the beam takes a concentrated load and is "
        "the engineer's to design."),
    "struct.issue.transfer_long": (
        "{storey}: a viga de transição que passa em ({x}; {y}) tem {span} m, acima dos {limit} m do vão máximo.",
        "{storey}: the transfer beam through ({x}; {y}) is {span} m long, over the {limit} m of the span."),
    "struct.transfer_beam": ("Viga de transição", "Transfer beam"),
    "struct.column_on_beam": ("Pilar sobre viga", "Column on beam"),
    "struct.issue.overhang": (
        "{storey}: {area} m² do piso ficam para fora da laje de baixo (um balanço) — a laje não foi prolongada: "
        "desenhe-a à mão ou mude a arquitetura.",
        "{storey}: {area} m² of the storey reach past the slab under it (an overhang) — the slab was not made "
        "longer: draw it by hand, or change the architecture."),
    "struct.slabs.all": ("todas (pisos e cobertura)", "all (floors and roof)"),
    "struct.slabs.floors": ("só as de piso", "the floors' only"),
    "struct.slabs.none": ("nenhuma", "none"),
    "struct.note.slabs": (
        "As lajes têm a espessura do tipo escolhido ({slab}): não é um dimensionamento. São abertas onde passam "
        "as escadas e os elevadores do projeto; não se faz a laje do piso térreo.",
        "The slabs are as thick as the type chosen ({slab}): not a design. They are opened where the stairs and "
        "the elevators of the project go through; the ground floor's own slab is not made."),
    "struct.issue.void_beam": (
        "{storey}: uma viga atravessa a abertura de «{name}» em {length} m — fica por cima do percurso de quem "
        "sobe: mude a escada ou a parede por baixo da viga, ou tire a viga à mão.",
        "{storey}: a beam crosses the opening of «{name}» for {length} m — it is over the way up: move the stair "
        "or the wall under the beam, or take the beam away by hand."),
    "struct.issue.void_column": (
        "{storey}: um pilar em ({x}; {y}) fica dentro da abertura de «{name}» — mude a escada ou a parede em que "
        "o pilar está, ou tire o pilar à mão.",
        "{storey}: a column at ({x}; {y}) stands inside the opening of «{name}» — move the stair or the wall the "
        "column is in, or take the column away by hand."),
    "struct.opening.over": ("{name} (laje por cima de {storey})", "{name} (slab over {storey})"),
    "struct.issue.free_standing": (
        "{storey}: o pilar em ({x}; {y}) vem do piso de cima e fica solto dentro do compartimento «{what}». "
        "Confirme se é aceitável, ou alinhe as paredes dos dois pisos.",
        "{storey}: the column at ({x}; {y}) comes from the storey above and stands free in the room «{what}». "
        "Confirm it is acceptable, or line up the walls of the two storeys."),
    "struct.issue.outside": (
        "{storey}: o pilar em ({x}; {y}) vem do piso de cima e fica fora do contorno das paredes deste piso.",
        "{storey}: the column at ({x}; {y}) comes from the storey above and stands outside this storey's walls."),
    "struct.issue.bay_over": (
        "{storey}: painel de laje com {span} m no vão menor, acima dos {limit} m, sem parede por baixo que receba "
        "uma viga — pede uma viga à vista, um pilar interior ou outro tipo de laje.",
        "{storey}: a bay of slab {span} m across, over the {limit} m, with no wall under it to take a beam — it "
        "asks for a beam in sight, an inner column or another kind of slab."),
    "struct.issue.span_over": (
        "{storey}: viga com {span} m entre pilares, acima dos {limit} m — a porta, a janela ou a zona fechada não "
        "deixa pôr um pilar a meio.",
        "{storey}: a beam {span} m between columns, over the {limit} m — the door, the window or the closed zone "
        "leaves no place for a column in between."),
    "struct.issue.in_opening": (
        "{storey}: o pilar em ({x}; {y}) entra no vão de uma porta ou de uma janela.",
        "{storey}: the column at ({x}; {y}) stands in a door's or a window's opening."),
    "struct.issue.wider_than_wall": (
        "{storey}: o pilar em ({x}; {y}) tem {column} cm e a parede {thickness} cm: fica saliente.",
        "{storey}: the column at ({x}; {y}) is {column} cm and the wall {thickness} cm: it stands out."),
    "struct.issue.close": (
        "{storey}: dois pilares a {distance} m um do outro, em ({x}; {y}).",
        "{storey}: two columns {distance} m from each other, at ({x}; {y})."),
    "struct.issue.no_contour": (
        "{storey}: as paredes não fecham nenhum contorno — todas foram tomadas como linhas de apoio e os vãos das "
        "lajes não foram medidos.",
        "{storey}: the walls close no contour — all were taken as support lines and the slabs' spans were not "
        "measured."),
    "struct.continuity.planted": (
        "{name}: sem pilar nem parede resistente por baixo — precisa de uma viga de transição ou de um pilar "
        "por baixo.",
        "{name}: no column nor load-bearing wall under it — it needs a transfer beam, or a column under it."),
    "struct.continuity.on_beam": (
        "{name}: nasce em cima de «{beam}» (viga com {span} m) — uma viga de transição, a calcular pelo engenheiro.",
        "{name}: it starts on «{beam}» (a beam {span} m long) — a transfer beam, the engineer's to design."),
    "struct.continuity.offset": ("{name}: o pilar de baixo está desalinhado {cm} cm.",
                                 "{name}: the column under it is {cm} cm out of place."),
    "auto.data.struct": ("{columns} pilar(es), {beams} viga(s) e {slabs} laje(s) em {storeys} piso(s)",
                         "{columns} column(s), {beams} beam(s) and {slabs} slab(s) on {storeys} storey(s)"),
    "auto.data.struct_openings": ("Lajes abertas para: {what}", "Slabs opened for: {what}"),
    "auto.data.struct_read_through": ("    atravessam a laje de cima: {what}", "    go through the slab above: {what}"),
    "auto.data.struct_slabs_standing": (
        "Onde já havia uma laje sua, fica a sua: {n} laje(s) não foi(ram) feita(s)",
        "Where a slab of yours was there, yours stays: {n} slab(s) not made"),
    "auto.data.struct_same": (" — já lá estavam, nada mudou", " — already there, nothing changed"),
    "auto.data.struct_changed": (" — {made} feito(s), {taken} retirado(s), {kept} mantido(s)",
                                 " — {made} made, {taken} taken away, {kept} kept"),
    "auto.data.struct_would": (" — a fazer {made}, a retirar {taken}, a manter {kept}",
                               " — {made} to make, {taken} to take away, {kept} to keep"),
    "auto.data.struct_issues": ("; {e} erro(s), {w} aviso(s)", "; {e} error(s), {w} warning(s)"),
    "auto.data.struct_state": ("Estado: {state}. Nada foi dimensionado nem verificado.",
                               "State: {state}. Nothing was sized or verified."),
    "auto.data.struct_strategy": (
        "Objetivo: {intent}. Contexto: {context}. Vão máximo entre apoios: {span} m. Pilar: {column}. Viga: {beam}. "
        "Laje: {slab}; lajes a fazer: {slabs}.",
        "Intent: {intent}. Context: {context}. Span between supports: {span} m. Column: {column}. Beam: {beam}. "
        "Slab: {slab}; slabs to make: {slabs}."),
    "auto.data.struct_storey": (
        "{name}: {columns} pilar(es), {beams} viga(s), {slabs} laje(s) por cima ({area} m²), {lines} linha(s) de "
        "apoio ({inner} interior(es)); maior painel de laje {widest} m",
        "{name}: {columns} column(s), {beams} beam(s), {slabs} slab(s) over it ({area} m²), {lines} support line(s) "
        "({inner} inner); widest bay of slab {widest} m"),
    "auto.data.struct_stacks": ("{continuous} de {stacks} prumadas de pilares descem até ao piso mais baixo",
                                "{continuous} of {stacks} lines of columns go down to the lowest storey"),
    "auto.data.struct_standing": (
        "Ficam como estão: {existing} pilar(es) seu(s), {locked} trancado(s), {by_hand} alterado(s) à mão",
        "Left as they are: {existing} column(s) of yours, {locked} locked, {by_hand} changed by hand"),
    "auto.data.struct_more": ("… e mais {n}", "… and {n} more"),
    "auto.data.struct_missing": ("Em falta: {what}", "Missing: {what}"),
    "auto.data.struct_read": (
        "{name} (cota {level} m, altura {height} m): {walls} parede(s) — {external} exterior(es), {inner} "
        "interior(es), {loose} solta(s); {places} encontro(s) de paredes; {openings} porta(s)/janela(s)",
        "{name} (level {level} m, height {height} m): {walls} wall(s) — {external} external, {inner} inner, {loose} "
        "loose; {places} wall junction(s); {openings} door(s)/window(s)"),
    "auto.data.struct_read_clear": ("    livres de pilares: {what}", "    kept clear of columns: {what}"),
    "auto.data.struct_read_bays": (
        "    {lines} linha(s) de apoio, {bays} painel(éis) de laje, o maior com {widest} m ({over} acima do vão)",
        "    {lines} support line(s), {bays} bay(s) of slab, the widest {widest} m ({over} over the span)"),
    "auto.data.struct_unread": ("{n} parede(s) curva(s) ou baixa(s) não lida(s)", "{n} curved or low wall(s) not read"),
    "auto.data.struct_analysed": ("{storeys} piso(s), {walls} parede(s) lida(s)", "{storeys} storey(s), {walls} wall(s) read"),
    "auto.data.struct_check_none": ("ainda não há estrutura gerada", "no structure generated yet"),
    "auto.data.struct_check_current": ("em dia com a arquitetura", "up to date with the architecture"),
    "auto.data.struct_check_stale": ("desatualizada: a fazer {made}, a retirar {taken}",
                                     "out of date: {made} to make, {taken} to take away"),
    "auto.data.struct_continuity": (
        "{columns} pilar(es): {planted} sem apoio por baixo, {on_beam} a nascer em viga, {offset} desalinhado(s)",
        "{columns} column(s): {planted} with nothing under, {on_beam} starting on a beam, {offset} out of place"),
    "auto.data.struct_transfers": ("{n} pilar(es) nasce(m) em viga de transição — a calcular pelo engenheiro",
                                   "{n} column(s) start on a transfer beam — the engineer's to design"),
    "auto.data.struct_zone.forbidden": ("{n} ambiente(s) fechado(s) a pilares soltos: {names}",
                                        "{n} room(s) closed to free columns: {names}"),
    "auto.data.struct_zone.allowed": ("{n} ambiente(s) aberto(s) a pilares soltos: {names}",
                                      "{n} room(s) opened to free columns: {names}"),
    "auto.data.struct_zone.auto": ("{n} ambiente(s) de volta à regra da sua função: {names}",
                                   "{n} room(s) back to their use's rule: {names}"),
    "auto.data.struct_zone_same": ("já estavam assim", "they were so already"),
    "auto.data.struct_locked": ("{n} trancado(s)", "{n} locked"),
    "auto.data.struct_unlocked": ("{n} destrancado(s)", "{n} unlocked"),
    "auto.data.struct_lock_by_hand": ("; {n} são seus (não precisam de cadeado)", "; {n} are yours (they need no lock)"),
    "auto.data.struct_cleared": ("{n} pilar(es) e viga(s) retirado(s)", "{n} column(s) and beam(s) taken away"),
    "auto.data.struct_cleared_kept": ("; ficaram {locked} trancado(s) e {changed} alterado(s) à mão",
                                      "; {locked} locked and {changed} changed by hand stayed"),
    # (0.684) AutoFinishing
    "auto.group.finishing": ("AutoFinishing", "AutoFinishing"),
    "finish.cmd": ("Aplicar acabamentos", "Apply finishes"),
    "finish.cmd_clear": ("Tirar os acabamentos automáticos", "Remove the automatic finishes"),
    "finish.cmd_lock": ("Trancar acabamentos", "Lock finishes"),
    "finish.cmd_unlock": ("Destrancar acabamentos", "Unlock finishes"),
    "finish.need_room": ("Selecione primeiro o ambiente a acabar (ou um revestimento ou um móvel que esteja nele).",
                         "Select the room to finish first (or a finish or a piece standing in it)."),
    "finish.lock.need": ("Selecione primeiro o revestimento a trancar (ou o ambiente, para todos os dele).",
                         "Select the finish to lock first (or the room, for all of its finishes)."),
    "finish.lock.need_unlock": ("Selecione primeiro o revestimento a destrancar (ou o ambiente, para todos os dele).",
                                "Select the finish to unlock first (or the room, for all of its finishes)."),
    # (0.699) the interior elevations
    "finish.elev.name": ("Alçado {letter} — {room}", "Elevation {letter} — {room}"),
    "finish.elev.sheet": ("Alçados interiores — {room}", "Interior elevations — {room}"),
    "finish.elev.table": ("Acabamentos — {room}", "Finishes — {room}"),
    "finish.elev.undo": ("Alçados interiores", "Interior elevations"),
    "finish.elev.all_of_it": ("todo o compartimento", "the whole room"),
    "finish.elev.col.code": ("Código", "Code"),
    "finish.elev.col.finish": ("Acabamento", "Finish"),
    "finish.elev.col.thickness": ("Espessura", "Thickness"),
    "finish.elev.col.walls": ("Alçados", "Elevations"),
    "finish.elev.none": ("Nenhum compartimento acabado pela automação com paredes para mostrar: aplique os "
                         "acabamentos primeiro.",
                         "No room finished by the automation with walls to show: apply the finishes first."),
    "auto.data.finish_elevations": (": {n} folha(s) nova(s), {k} alçado(s) novo(s)",
                                    ": {n} new sheet(s), {k} new elevation(s)"),
    "auto.data.finish_elevations_same": (": as folhas já existiam e estavam em dia",
                                         ": the sheets were there and up to date"),
    "auto.data.finish_elevations_room": ("    {room}: alçados {letters}", "    {room}: elevations {letters}"),
    "auto.data.finish_elevations_updated": ("    {n} alçado(s) posto(s) em dia, {k} tirado(s) (parede que já não "
                                            "existe)",
                                            "    {n} elevation(s) brought up to date, {k} taken away (a wall no "
                                            "longer there)"),
    "finish.plan.name": ("Planta de acabamentos — {storey}", "Finish plan — {storey}"),
    "finish.plan.sheet": ("Acabamentos — {storey}", "Finishes — {storey}"),
    "finish.plan.map": ("Mapa de acabamentos", "Finishes schedule"),
    "finish.plan.legend": ("Pavimentos", "Floors"),
    "finish.plan.undo": ("Plantas de acabamentos", "Finish plans"),
    "finish.plan.note": ("Códigos: P pavimento, Rd rodapé, R paredes, T teto. Áreas assentes (vãos descontados). "
                         "Acabamentos do perfil de cada compartimento: recomendações, não exigências legais.",
                         "Codes: P floor, Rd skirting, R walls, T ceiling. Areas laid (openings taken off). Each "
                         "room's profile finishes: recommendations, not legal requirements."),
    "finish.plan.group.P": ("Pavimento", "Floor"),
    "finish.plan.group.Rd": ("Rodapé", "Skirting"),
    "finish.plan.group.R": ("Paredes", "Walls"),
    "finish.plan.group.T": ("Teto", "Ceiling"),
    "finish.plan.col.code": ("Código", "Code"),
    "finish.plan.col.where": ("Onde", "Where"),
    "finish.plan.col.finish": ("Acabamento", "Finish"),
    "finish.plan.col.thickness": ("Espessura", "Thickness"),
    "finish.plan.col.rooms": ("Compartimentos", "Rooms"),
    "finish.plan.col.area": ("Área (m²)", "Area (m²)"),
    "finish.plan.none": ("Nenhum compartimento acabado pela automação: aplique os acabamentos primeiro.",
                         "No room finished by the automation: apply the finishes first."),
    "auto.data.finish_plans": ("{n} folha(s) nova(s): {names}", "{n} new sheet(s): {names}"),
    "auto.data.finish_plans_same": ("as folhas já existiam; a planta de {n} piso(s) foi posta em dia",
                                    "the sheets were there; the plan of {n} storey(s) was brought up to date"),
    "auto.data.finish_plans_codes": ("    · {code} — {finish}: {rooms}", "    · {code} — {finish}: {rooms}"),
    "finish.place.floor": ("pavimento", "floor"),
    "finish.place.walls": ("paredes", "walls"),
    "finish.place.above": ("paredes acima", "walls above"),
    "finish.place.ceiling": ("teto", "ceiling"),
    "finish.place.skirting": ("rodapé", "skirting"),
    "auto.data.finish_layers_spec": ("{name} ({material}, {mm} mm) sob {where}: {area} m² — especificação do "
                                     "perfil, não garantia de estanqueidade nem de desempenho.",
                                     "{name} ({material}, {mm} mm) under the {where}: {area} m² — the "
                                     "profile's specification, not a guarantee of watertightness or performance."),
    "auto.data.finish_layer_total": ("sob os acabamentos: {name} {mm} mm — {area} m² (consumo: o do "
                                     "produto, não conhecido)",
                                     "under the finishes: {name} {mm} mm — {area} m² (consumption: the "
                                     "product's, not known)"),
    "finish.err.profile": ("Perfil de acabamento desconhecido: «{name}»", "Unknown finish profile: «{name}»"),
    "finish.profiles.export": ("Exportar perfis de acabamento (formulário)…", "Export finish profiles (form)…"),
    "finish.profiles.reset": ("Repor os perfis de acabamento do programa…", "Back to the program's finish profiles…"),
    "finish.profiles.confirm_reset": ("Tirar todos os seus perfis de acabamento? Os compartimentos passam a ser "
                                      "acabados com os perfis do programa na próxima execução.",
                                      "Take all your finish profiles away? The rooms will be finished with the "
                                      "program's profiles the next time."),
    "finish.profiles.removed": ("{n} perfil(is) seu(s) tirado(s): valem os do programa.",
                                "{n} profile(s) of yours taken away: the program's are used."),
    "finish.profiles.exported": ("Formulário dos perfis de acabamento escrito em:\n{path}\n\nTem todos os perfis "
                                 "de agora e, em «_valores», tudo o que podem nomear (acabamentos, funções, peças, "
                                 "materiais). Altere-o à mão, ou dê-o a uma IA com o pedido do que quer (por "
                                 "exemplo: «quartos com soalho de carvalho e rodapé de madeira; garagens com "
                                 "pavimento de betão pintado»), e traga-o de volta com Mais ▸ Importar.",
                                 "Finish profiles form written to:\n{path}\n\nIt has every profile as it is now "
                                 "and, in «_valores», all they may name (finishes, uses, pieces, materials). Change "
                                 "it by hand, or give it to an AI with what you want, and bring it back with More "
                                 "▸ Import."),
    "finish.profiles.not_written": ("O formulário não foi escrito: {why}", "The form was not written: {why}"),
    "finish.profiles.not_read": ("O ficheiro não foi lido: {why}", "The file was not read: {why}"),
    "finish.profiles.refused": ("O ficheiro de perfis não foi aceite — nada foi importado. {n} erro(s):",
                                "The profiles file was not taken — nothing was imported. {n} error(s):"),
    "finish.profiles.taken": ("Perfis de acabamento importados: {n} perfil(is), {k} acabamento(s) próprio(s). "
                              "Valem para todos os projetos a partir da próxima execução de «Aplicar acabamentos».",
                              "Finish profiles imported: {n} profile(s), {k} finish(es) of your own. They are used "
                              "in every project from the next «Apply finishes»."),
    "finish.err.finish": ("Acabamento desconhecido: «{name}»", "Unknown finish: «{name}»"),
    "finish.check_failed": ("{n} compartimento(s) com os acabamentos desatualizados",
                            "{n} room(s) with their finishes out of date"),
    "finish.why.floor": ("pavimento do perfil «{profile}»", "the floor of the profile «{profile}»"),
    "finish.why.ceiling": ("teto do perfil «{profile}»", "the ceiling of the profile «{profile}»"),
    "finish.why.walls": ("paredes do perfil «{profile}»", "the walls of the profile «{profile}»"),
    "finish.why.walls_height": ("paredes do perfil «{profile}», até {h} m",
                                "the walls of the profile «{profile}», up to {h} m"),
    "finish.why.above": ("restantes superfícies do perfil «{profile}»", "the other surfaces of the profile «{profile}»"),
    "finish.why.skirting": ("rodapé do perfil «{profile}»", "the skirting of the profile «{profile}»"),
    "finish.why.zone": ("{zone}", "{zone}"),
    "finish.role.floor": ("Pavimento", "Floor"),
    "finish.role.walls": ("Paredes", "Walls"),
    "finish.role.above": ("Paredes (restantes)", "Walls (the rest)"),
    "finish.role.skirting": ("Rodapé", "Skirting"),
    "finish.role.zone": ("Zonas de equipamento", "Equipment zones"),
    "finish.role.ceiling": ("Teto", "Ceiling"),
    "finish.issue.no_profile": ("{room}: a função deste compartimento pede um acabamento especializado que nenhum "
                                "perfil define (lavandarias, garagens, áreas técnicas, saúde, laboratórios…) — não "
                                "foi acabado. Pode dar-lhe um perfil seu num ficheiro de perfis.",
                                "{room}: this room's use asks for a specialised finish no profile defines (laundries, "
                                "garages, plant rooms, healthcare, laboratories…) — it was not finished. You can give "
                                "it a profile of yours in a profiles file."),
    "finish.issue.unfinished": ("{room}: ainda sem acabamentos automáticos.", "{room}: no automatic finishes yet."),
    "finish.issue.stale": ("{room}: os acabamentos estão desatualizados (o equipamento ou o compartimento mudou) — "
                           "«Atualizar os acabamentos» faria {new} novo(s), tiraria {gone}, mudaria {changed}.",
                           "{room}: the finishes are out of date (the equipment or the room changed) — «Update the "
                           "finishes» would make {new}, take {gone} away, change {changed}."),
    "finish.issue.open_sides": ("{room}: {n} lado(s) sem parede — aí nada é aplicado.",
                                "{room}: {n} side(s) with no wall — nothing is laid there."),
    "finish.issue.duplicate": ("{room}: {n} revestimentos automáticos na mesma zona.",
                               "{room}: {n} automatic finishes on the same zone."),
    "finish.issue.locked_over": ("{room}: um revestimento trancado fica por cima do que o perfil pede agora "
                                 "({area} m² em comum) — reveja-o.",
                                 "{room}: a locked finish lies over what the profile asks for now ({area} m² shared) "
                                 "— look at it."),
    "auto.data.finish": (": {n} revestimento(s) em {k} compartimento(s), {a} m²",
                         ": {n} finish(es) in {k} room(s), {a} m²"),
    "auto.data.finish_none": (": nenhum compartimento com perfil de acabamento",
                              ": no room with a finish profile"),
    "auto.data.finish_coat_of_walls": ("as paredes já têm reboco nas suas camadas: só a pintura é aplicada (o reboco "
                                       "não é contado duas vezes)",
                                       "the walls have a render in their own layers: only the paint is applied (the "
                                       "render is not counted twice)"),
    "auto.data.finish_render_laid": ("onde a face não tem reboco (laje de betão, bloco à vista, ou desconhecida): "
                                     "reboco e pintura",
                                     "where the face has no render (concrete slab, bare block, or not known): render "
                                     "and paint"),
    "auto.data.finish_use_unknown": ("função não indicada: perfil geral", "use not given: the general profile"),
    "auto.data.finish_same": ("; ficaram como estavam", "; they stayed as they were"),
    "auto.data.finish_changes": ("; {c} novo(s), {m} mudado(s), {r} tirado(s), {u} iguais",
                                 "; {c} new, {m} changed, {r} removed, {u} the same"),
    "auto.data.finish_by_hand": ("; {n} alterado(s) por si, mantido(s)", "; {n} changed by you, kept"),
    "auto.data.finish_locked": ("; {n} trancado(s), mantido(s)", "; {n} locked, kept"),
    "auto.data.finish_without": ("; {n} compartimento(s) sem perfil ou exteriores (ditos, não acabados)",
                                 "; {n} room(s) with no profile or outdoors (said, not finished)"),
    "auto.data.finish_room": ("{room} ({profile}):", "{room} ({profile}):"),
    "auto.data.finish_area": ("{role}: {finish} — {net} m²", "{role}: {finish} — {net} m²"),
    "auto.data.finish_area_length": ("{role}: {finish} — {length} m", "{role}: {finish} — {length} m"),
    "auto.data.finish_zone": ("{why}: {finish}, de {z0} a {z1} m ({what})", "{why}: {finish}, from {z0} to {z1} m ({what})"),
    "auto.data.finish_no_equipment": ("sem equipamento no compartimento: não há zonas de duche ou de bancada "
                                      "(mobile primeiro, ou aplique por altura)",
                                      "no equipment in the room: no shower or bench zones (furnish first, or apply "
                                      "by height)"),
    "auto.data.finish_open_sides": ("{n} lado(s) sem parede: aí nada é aplicado",
                                    "{n} side(s) with no wall: nothing is laid there"),
    "auto.data.finish_check": (": {c} em dia, {s} desatualizado(s), {u} por acabar",
                               ": {c} up to date, {s} out of date, {u} not finished"),
    "auto.data.finish_check_none": (": não há compartimentos para verificar", ": there are no rooms to check"),
    "auto.data.finish_quantities": (": {a} m² em {n} revestimento(s)", ": {a} m² in {n} finish(es)"),
    "auto.data.finish_quantities_none": (": não há acabamentos automáticos para medir",
                                         ": there are no automatic finishes to measure"),
    "auto.data.finish_q_row": ("{finish}: {net} m² assentes ({gross} m² brutos); a comprar {buy} m² — {pieces} "
                               "peça(s), {cut} cortada(s)",
                               "{finish}: {net} m² laid ({gross} m² gross); to buy {buy} m² — {pieces} piece(s), "
                               "{cut} cut"),
    "auto.data.finish_q_length": ("; {length} m de rodapé", "; {length} m of skirting"),
    "auto.data.finish_q_seamless": ("{finish}: {net} m² — quantidade de produto indeterminada (o material não tem "
                                    "rendimento definido)",
                                    "{finish}: {net} m² — product quantity not known (the material has no yield "
                                    "defined)"),
    "auto.data.finish_q_seamless_known": (
        "{finish}: {net} m² — {amount} {unit} de produto ({coats} demão(s), pelo rendimento da ficha)",
        "{finish}: {net} m² — {amount} {unit} of product ({coats} coat(s), by the sheet's yield)"),
    "auto.data.finish_q_used": ("; {amount} {unit} ({coats} demão(s), pelo rendimento da ficha)",
                                "; {amount} {unit} ({coats} coat(s), by the sheet's yield)"),
    "auto.data.finish_q_cost": ("; custo estimado {cost} ({amount} {unit} ao preço da ficha)",
                                "; estimated cost {cost} ({amount} {unit} at the sheet's price)"),
    "auto.data.finish_q_cost_missing_price": ("; custo indeterminado (sem preço unitário na ficha do material)",
                                              "; cost not known (no unit price in the material's sheet)"),
    "auto.data.finish_q_cost_missing_unit": ("; custo indeterminado (a ficha não diz a unidade de medição)",
                                             "; cost not known (the sheet does not say the unit of measurement)"),
    "auto.data.finish_q_cost_missing_amount": (
        "; custo indeterminado (a quantidade nessa unidade não é conhecida — falta o rendimento?)",
        "; cost not known (the quantity in that unit is not known — is the yield missing?)"),
    "auto.data.finish_q_cost_total": (
        "Custo estimado: {cost} em {n} linha(s), com os preços das fichas dos materiais — não é um orçamento; "
        "{missing} linha(s) sem custo",
        "Estimated cost: {cost} over {n} row(s), with the prices of the materials' sheets — not a bill of "
        "quantities; {missing} row(s) with no cost"),
    "finish.issue.material_unspecified": (
        "O material «{material}» não tem ficha técnica: fabricante, preço, rendimento e propriedades estão por "
        "definir (painel Materiais ▸ Editar ▸ Ficha técnica).",
        "The material «{material}» has no technical sheet: maker, price, yield and properties are not defined "
        "(Materials panel ▸ Edit ▸ Technical sheet)."),
    # (0.697) AutoFinishing: false ceilings
    "finish.err.false_ceiling": ("Sistema de teto falso desconhecido: «{name}»", "Unknown false ceiling system: «{name}»"),
    "finish.err.ceiling_height": ("A altura do teto falso tem de estar entre 1,80 m e 6,00 m.",
                                  "The false ceiling's height must be between 1.80 m and 6.00 m."),
    "finish.issue.false_ceiling_high": (
        "{room}: o teto falso a {h} m não cabe debaixo da laje (pé-direito {room_h} m) — não foi feito; as paredes "
        "vão até à laje.",
        "{room}: the false ceiling at {h} m does not fit under the slab (room height {room_h} m) — not made; the "
        "walls go up to the slab."),
    "finish.issue.false_ceiling_by_hand": (
        "{room}: já tem um teto feito à mão («{name}») — o teto falso automático não foi feito por cima dele.",
        "{room}: it has a ceiling made by hand already («{name}») — the automatic false ceiling was not made over "
        "it."),
    "finish.issue.false_ceiling_crossing": (
        "{room}: «{name}» (a {z} m) atravessa o teto falso — baixar o teto, fazer uma sanca ou mudar o elemento; "
        "nada foi alterado.",
        "{room}: «{name}» (at {z} m) goes through the false ceiling — lower the ceiling, make a bulkhead or move the "
        "element; nothing was changed."),
    "finish.issue.false_ceiling_terminal": (
        "{room}: «{name}» (a {z} m) fica por cima do teto falso, escondido — descê-lo para o teto; nada foi "
        "alterado.",
        "{room}: «{name}» (at {z} m) is left over the false ceiling, hidden — bring it down to the ceiling; nothing "
        "was changed."),
    "finish.issue.false_ceiling_opening": (
        "{room}: «{name}» tem a padieira a {head} m, acima do teto falso — o vão ou o teto têm de mudar; nada foi "
        "alterado.",
        "{room}: «{name}» has its head at {head} m, over the false ceiling — the opening or the ceiling has to "
        "change; nothing was changed."),
    "finish.issue.false_ceiling_item": (
        "{room}: «{name}» tem {top} m de altura, mais do que o teto falso.",
        "{room}: «{name}» is {top} m high, more than the false ceiling."),
    "finish.issue.false_ceiling_held": (
        "{room}: o teto falso trancado fica como está, mesmo que o perfil peça agora outro.",
        "{room}: the locked false ceiling stays as it is, even though the profile asks for another now."),
    "auto.data.finish_false": (
        "    Teto falso: {name} a {h} m, {area} m², plenum {plenum} m (até à laje){state}",
        "    False ceiling: {name} at {h} m, {area} m², plenum {plenum} m (to the slab){state}"),
    "auto.data.finish_false_state_new": (" — feito", " — made"),
    "auto.data.finish_false_state_kept": (" — já estava", " — there already"),
    "auto.data.finish_false_state_by_hand": (" — alterado à mão, mantido", " — changed by hand, kept"),
    "auto.data.finish_false_state_held": (" — o trancado fica", " — the locked one stays"),
    "auto.data.finish_false_support": (
        "    A suspensão (tirantes, perfis, afastamentos) é a do sistema escolhido: não é desenhada nem "
        "dimensionada aqui.",
        "    The suspension (hangers, profiles, spacing) is the chosen system's: not drawn nor sized here."),
    "auto.data.finish_falses": ("; {n} teto(s) falso(s)", "; {n} false ceiling(s)"),
    "auto.data.finish_meets": ("; {n} conflito(s) do teto falso por resolver", "; {n} false ceiling conflict(s) to solve"),
    "auto.data.finish_q_ceiling": (
        "{finish} ({material}): {area} m², remate perimetral {perimeter} m",
        "{finish} ({material}): {area} m², edge trim {perimeter} m"),
    "auto.data.finish_q_ceiling_tiles": ("; {pieces} placas ({cut} cortadas), {buy} m² a comprar",
                                         "; {pieces} tiles ({cut} cut), {buy} m² to buy"),
    # (0.698) AutoFinishing: where the tiles start
    "finish.err.layout": ("Prioridade de paginação desconhecida: «{name}»", "Unknown tile layout priority: «{name}»"),
    "auto.data.finish_tiling": (
        "    Paginação ({name}) do pavimento: {whole} peças inteiras e {cut} cortadas, o corte mais estreito "
        "{narrowest}, {buy} m² a comprar ({waste} m² de sobra){aligned}",
        "    Tile layout ({name}) of the floor: {whole} whole pieces and {cut} cut, the narrowest cut {narrowest}, "
        "{buy} m² to buy ({waste} m² left over){aligned}"),
    "auto.data.finish_tiling_walls": ("    {n} parede(s) paginada(s) por essa prioridade, {k} alinhada(s)",
                                      "    {n} wall(s) laid out by that priority, {k} aligned"),
    "auto.data.finish_tiling_not_met": (
        "    Em {n} superfície(s) não há maneira de evitar cortes mais estreitos do que o mínimo do acabamento: "
        "ficou a melhor que havia.",
        "    On {n} surface(s) there is no way to avoid cuts narrower than the finish's minimum: the best there was "
        "is laid."),
    "auto.data.finish_layout_fallback": ("    Não há nada desse tipo para alinhar o pavimento: ficou simétrico.",
                                         "    There is nothing of that kind to align the floor with: it is laid "
                                         "symmetric."),
    # (0.700) the accent wall
    "finish.err.accent_side": ("A parede de destaque precisa de um lado (N, E, S, W) ou de uma direção",
                               "The accent wall needs a side (N, E, S, W) or a direction"),
    "auto.data.finish_accent": ("    Parede de destaque: {name} em {n} troço(s) de parede, {area} m²",
                                "    Accent wall: {name} on {n} stretch(es) of wall, {area} m²"),
    "auto.data.finish_accent_none": ("    Parede de destaque: nenhuma parede do compartimento olha para esse lado.",
                                     "    Accent wall: no wall of the room faces that way."),
    "auto.data.tiling_aligned_porta": ("; alinhada com {n} porta(s)", "; aligned with {n} door(s)"),
    "auto.data.tiling_aligned_equipamento": ("; alinhada com {n} peça(s) de equipamento",
                                             "; aligned with {n} piece(s) of equipment"),
    "auto.data.tiling_sill": ("; fiada inteira à porta", "; a whole row at the door"),
    "auto.data.tiling_symmetric": ("; simétrica", "; symmetric"),
    "auto.data.tiling_no_cut": ("sem cortes", "no cuts"),
    "auto.data.tiling": (": {n} pavimento(s) comparado(s)", ": {n} floor(s) compared"),
    "auto.data.tiling_none": (": nenhum pavimento em peças para comparar", ": no tiled floor to compare"),
    "auto.data.tiling_room": ("{room} — {finish}:", "{room} — {finish}:"),
    "auto.data.tiling_row": (
        "    {name}: {whole} inteiras, {cut} cortadas, o corte mais estreito {narrowest}, {buy} m² a comprar "
        "({waste} m² de sobra){extra}",
        "    {name}: {whole} whole, {cut} cut, the narrowest cut {narrowest}, {buy} m² to buy ({waste} m² left "
        "over){extra}"),
    "auto.data.tiling_not_met": ("; com cortes abaixo do mínimo", "; with cuts under the minimum"),
    "matswap.cmd": ("Substituir material", "Replace material"),
    "matswap.err.unknown": ("Não há no projeto o material «{name}».", "There is no material «{name}» in the project."),
    "matswap.err.same": ("«{name}» seria substituído por ele próprio.", "«{name}» would be replaced by itself."),
    "matswap.need_selection": ("Selecione os compartimentos ou os revestimentos onde substituir.",
                               "Select the rooms or the finishes where to replace."),
    "matswap.button": ("Substituir…", "Replace…"),
    "matswap.button_tip": (
        "Substitui este material por outro do projeto — por exemplo o genérico do estudo por um produto — em todos "
        "os elementos ou só nos revestimentos. As quantidades e o custo passam a ler a ficha do novo. Ctrl+Z desfaz.",
        "Replaces this material by another of the project — the study's generic one by a product, for instance — "
        "in every element or in the finishes only. The quantities and the cost then read the new one's sheet. "
        "Ctrl+Z undoes it."),
    "matswap.title": ("Substituir material", "Replace material"),
    "matswap.by": ("Substituir «{name}» por:", "Replace «{name}» by:"),
    "matswap.where": ("Onde:", "Where:"),
    "matswap.where.all": ("Em todo o projeto (e no que se fizer depois)",
                          "In the whole project (and in what is made later)"),
    "matswap.where.finishes": ("Só nos revestimentos (e nos que se fizerem depois)",
                               "In the finishes only (and in those made later)"),
    "matswap.kind": ("{name} — {kind}", "{name} — {kind}"),
    "matswap.no_other": ("Não há outro material no projeto.", "There is no other material in the project."),
    "auto.data.matswap": (": «{old}» → «{new}» em {coverings} revestimento(s) e {elements} outro(s) elemento(s)",
                          ": «{old}» → «{new}» in {coverings} finish(es) and {elements} other element(s)"),
    "auto.data.matswap_nothing": (": «{old}» já estava substituído por «{new}» — nada mudou",
                                  ": «{old}» was replaced by «{new}» already — nothing changed"),
    "auto.data.matswap_remembered": ("os revestimentos que se fizerem depois já usam «{new}»",
                                     "the finishes made later use «{new}» already"),
    "auto.data.matswap_remembered_all": ("o que se fizer depois com «{old}» usa «{new}»",
                                         "what is made later with «{old}» uses «{new}»"),
    "auto.data.matswap_new_unspecified": ("«{new}» não tem ficha técnica: o custo fica indeterminado",
                                          "«{new}» has no technical sheet: the cost stays not known"),
    "auto.data.matswap_new_generic": ("«{new}» é um material genérico (estudo)",
                                      "«{new}» is a generic material (study)"),
    "matsheet.section": ("Ficha técnica", "Technical sheet"),
    "matsheet.not_defined": ("Não definida", "Not defined"),
    "matsheet.note": (
        "O que não escrever fica por definir: o programa não inventa valores. As quantidades e o custo usam o "
        "rendimento, a unidade e o preço daqui.",
        "What you leave empty stays not defined: the program makes up no value. The quantities and the cost use "
        "the yield, the unit and the price given here."),
    "matsheet.err": ("Ficha técnica — «{field}»: {why}", "Technical sheet — «{field}»: {why}"),
    "matsheet.err.number": ("escreva um número positivo", "write a positive number"),
    "matsheet.err.choice": ("escolha um valor da lista", "choose a value of the list"),
    "matsheet.err.long": ("texto demasiado comprido", "text too long"),
    "matsheet.err.unknown": ("campo desconhecido", "unknown field"),
    "matsheet.kind.generico": ("Genérico (estudo)", "Generic (study)"),
    "matsheet.kind.produto": ("Produto comercial", "Commercial product"),
    "matsheet.unit.m2": ("m²", "m²"),
    "matsheet.unit.m": ("m", "m"),
    "matsheet.unit.un": ("peça(s)", "piece(s)"),
    "matsheet.unit.kg": ("kg", "kg"),
    "matsheet.unit.l": ("l", "l"),
    "matsheet.yield.m2_l": ("m² por litro", "m² per litre"),
    "matsheet.yield.m2_kg": ("m² por kg", "m² per kg"),
    "matsheet.yield.kg_m2": ("kg por m²", "kg per m²"),
    "matsheet.yield.l_m2": ("litros por m²", "litres per m²"),
    "auto.data.finish_q_generic": ("cola e betume estimados por um valor genérico, não pelo rendimento de um produto",
                                   "glue and grout estimated by a generic figure, not a product's yield"),
    "auto.data.finish_cleared": (": {n} revestimento(s) tirado(s)", ": {n} finish(es) removed"),
    "auto.data.finish_lock": (": {n} revestimento(s) trancado(s)", ": {n} finish(es) locked"),
    "auto.data.finish_unlock": (": {n} revestimento(s) destrancado(s)", ": {n} finish(es) unlocked"),
    "auto.data.finish_lock_none": (": nada a mudar", ": nothing to change"),
    "auto.group.furnishing": ("AutoFurnishing", "AutoFurnishing"),
    "furnish.cmd": ("Mobilar", "Furnish"),
    "furnish.cmd_clear": ("Tirar o mobiliário automático", "Remove the automatic furniture"),
    "furnish.cmd_lock": ("Trancar mobiliário", "Lock furniture"),
    "furnish.cmd_unlock": ("Destrancar mobiliário", "Unlock furniture"),
    "furnish.lock.need": ("Selecione primeiro a peça a trancar (ou o ambiente, para todas as dele).",
                          "Select the piece to lock first (or the room, for all of its pieces)."),
    "furnish.lock.need_unlock": ("Selecione primeiro a peça a destrancar (ou o ambiente, para todas as dele).",
                                 "Select the piece to unlock first (or the room, for all of its pieces)."),
    "furnish.need_room": ("Selecione primeiro o ambiente a mobilar (ou um móvel que esteja nele).",
                          "Select the room to furnish first (or a piece standing in it)."),
    "furnish.check_failed": ("{n} problema(s) no mobiliário", "{n} problem(s) in the furniture"),
    "furnish.the_room": ("o compartimento", "the room"),
    "furnish.issue.outside": ("{room}: «{what}» sai do compartimento (atravessa uma parede).",
                              "{room}: «{what}» is out of the room (through a wall)."),
    "furnish.issue.door": ("{room}: «{what}» está no caminho de uma porta (no varrimento da folha ou na zona de "
                           "aproximação).",
                           "{room}: «{what}» is in a door's way (its leaf's swing or the way up to it)."),
    "furnish.issue.closed": ("{room}: «{what}» está numa zona fechada ao mobiliário.",
                             "{room}: «{what}» is in a zone closed to furniture."),
    "furnish.issue.window": ("{room}: «{what}» tapa uma janela (é mais alto que o peitoril).",
                             "{room}: «{what}» shuts a window (it is taller than its sill)."),
    "furnish.issue.window.soft": ("{room}: «{what}» fica à frente de uma janela, abaixo do peitoril (dificulta "
                                  "abri-la e limpá-la).",
                                  "{room}: «{what}» stands in front of a window, below its sill (harder to open and "
                                  "clean)."),
    "furnish.issue.collides": ("{room}: «{what}» está por cima de outro objeto.",
                               "{room}: «{what}» is over another object."),
    "furnish.issue.blocks_use": ("{room}: «{what}» ocupa o espaço de que outro objeto precisa para ser usado.",
                                 "{room}: «{what}» takes the space another object needs to be used."),
    "furnish.issue.use_outside": ("{room}: «{what}» não tem espaço para ser usado (a zona de uso não cabe no "
                                  "compartimento).",
                                  "{room}: «{what}» has no room to be used (its use space does not fit the room)."),
    "furnish.issue.use_blocked": ("{room}: «{what}» não tem espaço para ser usado (há um objeto na zona de uso).",
                                  "{room}: «{what}» has no room to be used (something stands in its use space)."),
    "furnish.issue.path": ("{room}: não se chega a «{what}» com {width} m de largura a partir da porta.",
                           "{room}: «{what}» is not reached from the door with {width} m of width."),
    "furnish.issue.path.doors": ("{room}: não se passa de uma porta à outra com {width} m de largura.",
                                 "{room}: no way {width} m wide from one door to the other."),
    "furnish.issue.turning": ("{room}: não há um círculo livre de {diameter} m para manobrar, ligado à porta.",
                              "{room}: no free circle of {diameter} m to turn in, reached from the door."),
    "furnish.issue.use.soft": ("{room}: «{what}» tem a zona «{part}» ocupada (desejável, não indispensável).",
                               "{room}: «{what}» has its «{part}» space taken (wanted, not needed)."),
    "furnish.issue.movement.soft": ("{room}: as partes móveis de «{what}» cruzam-se com outras.",
                                    "{room}: the moving parts of «{what}» cross others."),
    "furnish.issue.maintenance.soft": ("{room}: o acesso para manutenção de «{what}» está ocupado.",
                                       "{room}: the upkeep access of «{what}» is taken."),
    "furnish.issue.access.soft": ("{room}: a aproximação a «{what}» está ocupada.",
                                  "{room}: the approach to «{what}» is taken."),
    "furnish.issue.dead.soft": ("{room}: fica uma faixa sem uso ao lado de «{what}».",
                                "{room}: a strip of no use is left beside «{what}»."),
    "furnish.reason.outside": ("não cabe encostado a nenhuma parede", "it fits against no wall"),
    "furnish.reason.door": ("ficava no caminho de uma porta", "it would be in a door's way"),
    "furnish.reason.closed": ("ficava numa zona fechada ao mobiliário", "it would be in a closed zone"),
    "furnish.reason.window": ("tapava uma janela", "it would shut a window"),
    "furnish.reason.collides": ("ficava por cima do que já lá está", "it would be over what is there"),
    "furnish.reason.blocks_use": ("ocupava o espaço de uso de outro objeto",
                                  "it would take another object's use space"),
    "furnish.reason.relation": ("não ficava de frente para a peça a que se liga (o móvel de TV para o sofá)",
                                "it would not face the piece it goes with (the TV unit and the sofa)"),
    "furnish.issue.relation": ("{room}: «{what}» não está de frente para a peça a que se liga.",
                               "{room}: «{what}» does not face the piece it goes with."),
    "furnish.reason.use_outside": ("não ficava com espaço para ser usado", "it would have no room to be used"),
    "furnish.reason.use_blocked": ("a zona de uso ficava ocupada", "its use space would be taken"),
    "furnish.reason.path": ("cortava a passagem entre a porta e o resto", "it would cut the way from the door"),
    "furnish.reason.turning": ("não deixava espaço de manobra", "it would leave no room to turn"),
    "furnish.missing": ("«{what}» não tem lugar: {n} posições experimentadas, a maior parte porque {why}.",
                        "«{what}» has no place: {n} positions tried, most because {why}."),
    "furnish.missing.no_wall": ("«{what}» não tem lugar: não há parede livre com pelo menos 1,70 m seguidos (lava-loiça, "
                                "bancada e placa), sem portas nem janelas mais baixas que a bancada, e 0,90 m "
                                "livres à frente. Veja a posição da porta ou a forma do compartimento.",
                                "«{what}» has no place: no free wall at least 1.70 m long (sink, bench and hob), "
                                "with no doors or windows lower than the bench, and 0.90 m free in front of it. "
                                "See the door's position or the room's shape."),
    "furnish.missing.none": ("«{what}» não tem lugar: nenhuma parede livre tem o comprimento necessário.",
                             "«{what}» has no place: no free wall is long enough."),
    "furnish.missing.alone": ("Caberia sem as outras peças: pode trocar uma delas por uma menor ou dispensar uma "
                              "opcional.",
                              "It would fit without the other pieces: one of them could be smaller, or an optional "
                              "one left out."),
    "furnish.missing.room": ("Nem sozinho cabe: veja uma peça menor, a posição da porta ou da janela, ou a forma do "
                             "compartimento (são propostas — o programa não altera paredes nem vãos).",
                             "It does not fit even alone: consider a smaller piece, the door's or window's place, or "
                             "the room's shape (proposals — the program changes no walls or openings)."),
    "auto.data.furnish": (": {n} peça(s) em {k} compartimento(s)", ": {n} piece(s) in {k} room(s)"),
    "auto.data.furnish_none": (": nenhum compartimento com programa de equipamento (hoje: quartos, salas, escritórios, instalações sanitárias e cozinhas)",
                               ": no room with an equipment programme (today: bedrooms, living and dining rooms, home offices, bathrooms)"),
    "auto.data.furnish_same": (" — já estavam postas, ficaram como estavam", " — already placed, left as they were"),
    "auto.data.furnish_without": ("; {n} compartimento(s) de função ainda sem programa",
                                  "; {n} room(s) whose use has no programme yet"),
    "auto.data.furnish_missing": ("; {n} peça(s) do programa sem lugar", "; {n} piece(s) of the programme with no place"),
    "auto.data.furnish_by_hand": ("; {n} objeto(s) seus mantidos", "; {n} object(s) of yours kept"),
    "auto.data.furnish_room": ("{room} ({programme}): {placed}", "{room} ({programme}): {placed}"),
    "auto.data.furnish_figures": (" — passagem mais apertada {throat} m, {free} m² livres, pontuação {score}",
                                  " — narrowest way {throat} m, {free} m² free, score {score}"),
    "auto.data.furnish_triangle": ("; triângulo de trabalho {m} m", "; work triangle {m} m"),
    "auto.data.furnish_nothing": ("nada colocado", "nothing placed"),
    "auto.data.furnish_alt": ("alternativa {n} de {of}", "alternative {n} of {of}"),
    "auto.data.furnish_alt_chosen": (" (escolhida por si)", " (your choice)"),
    "auto.data.furnish_alt_best": (" (a melhor)", " (the best)"),
    "auto.data.furnish_option": ("{mark} {n}) {where} — pontuação {score}", "{mark} {n}) {where} — score {score}"),
    "auto.data.furnish_option_out": ("; sem {what}", "; without {what}"),
    "auto.alt": ("Alternativa:", "Alternative:"),
    "auto.alt.count": ("{n}/{of}", "{n}/{of}"),
    "auto.alt.tip.room": ("Os compartimentos mobilados agora que têm mais de um arranjo possível. As setas trocam o "
                          "arranjo deste compartimento.",
                          "The rooms just furnished that have more than one arrangement. The arrows change this "
                          "room's."),
    "auto.alt.tip.next": ("A alternativa seguinte neste compartimento. Um passo de desfazer; o que pôs ou moveu à mão "
                          "fica. A escolha fica guardada no compartimento.",
                          "The next alternative in this room. One undo step; what you placed or moved stays. The "
                          "choice is kept by the room."),
    "auto.alt.tip.previous": ("A alternativa anterior neste compartimento.", "The previous alternative in this room."),
    "auto.alt.tip.lock": ("Trancar as peças selecionadas onde estão — ou destrancá-las, se já estiverem trancadas. "
                          "As setas arrumam o resto à volta das trancadas. Com um ambiente selecionado: todas as "
                          "peças automáticas dele.",
                          "Lock the selected pieces where they are — or unlock them, when they already are. The "
                          "arrows arrange the rest round the locked ones. With a room selected: every automatic "
                          "piece in it."),
    "auto.alt.count_unknown": ("…", "…"),
    "auto.alt.tip.count_unknown": ("Trancou ou destrancou peças: as alternativas deste compartimento são outras. "
                                   "Use as setas.",
                                   "Pieces were locked or unlocked: this room's alternatives are others. Use the "
                                   "arrows."),
    "furnish.at.top": ("parede de cima", "top wall"),
    "furnish.at.bottom": ("parede de baixo", "bottom wall"),
    "furnish.at.left": ("parede da esquerda", "left wall"),
    "furnish.at.right": ("parede da direita", "right wall"),
    "furnish.at.free": ("no meio do compartimento", "in the middle of the room"),
    "furnish.at.sink": ("lava-loiça na", "sink on the"),
    "furnish.at.hob": ("placa na", "hob on the"),
    "furnish.at.fridge": ("frigorífico na", "fridge on the"),
    "auto.data.furnish_check": (": {k} compartimento(s) verificados — {h} problema(s), {s} aviso(s)",
                                ": {k} room(s) checked — {h} problem(s), {s} warning(s)"),
    "auto.data.furnish_check_none": (": não há mobiliário para verificar", ": there is no furniture to check"),
    "auto.data.furnish_throat": ("; passagem mais apertada {throat} m", "; narrowest way {throat} m"),
    "auto.data.furnish_cleared": (": {n} peça(s) tirada(s)", ": {n} piece(s) removed"),
    "auto.data.furnish_cleared_kept": ("; {n} alterada(s) por si, mantida(s)", "; {n} changed by you, kept"),
    "auto.data.furnish_cleared_locked": ("; {n} trancada(s), mantida(s)", "; {n} locked, kept"),
    "auto.data.furnish_locked": ("; {n} trancada(s)", "; {n} locked"),
    "auto.data.furnish_locked_room": ("trancada(s), ficam onde estão: {names}", "locked, staying where they are: {names}"),
    "auto.data.lock": (": {n} peça(s) trancada(s) — {names}. Ficam onde estão; o resto arruma-se à volta",
                       ": {n} piece(s) locked — {names}. They stay where they are; the rest is arranged round them"),
    "auto.data.unlock": (": {n} peça(s) destrancada(s) — {names}. Voltam a poder ser arrumadas",
                         ": {n} piece(s) unlocked — {names}. They can be arranged again"),
    "auto.data.lock_none": (": nada a trancar", ": nothing to lock"),
    "auto.data.unlock_none": (": nada a destrancar", ": nothing to unlock"),
    "auto.data.lock_already": ("; {n} já estava(m) assim", "; {n} already so"),
    "auto.data.lock_by_hand": ("; {n} posta(s) por si — ficam sempre, não precisam de cadeado",
                               "; {n} placed by you — they always stay and need no lock"),
    "auto.data.dims_cleared": (": {n} cota(s) tirada(s)", ": {n} dimension(s) removed"),
    "auto.data.sheets": (": {n} folha(s) nova(s)", ": {n} new sheet(s)"),
    "auto.data.sheets_there": (": {n} folha(s) nova(s); {k} já existia(m)", ": {n} new sheet(s); {k} already there"),
    "auto.data.check": (": {e} erro(s), {w} aviso(s), {o} conforme(s), {u} sem medida",
                        ": {e} error(s), {w} warning(s), {o} passing, {u} not measured"),
    "auto.data.summary": (": {storeys} piso(s), {walls} parede(s), {doors} porta(s), {windows} janela(s), {rooms} "
                          "ambiente(s)",
                          ": {storeys} storey(s), {walls} wall(s), {doors} door(s), {windows} window(s), {rooms} "
                          "room(s)"),
    "auto.data.renumber": (": {n} numerada(s)", ": {n} numbered"),
    "auto.check_failed": ("o Verificador encontrou {n} falha(s)", "the Verifier found {n} failure(s)"),
    "cmd.dims_clear": ("Tirar as cotas automáticas", "Remove the automatic dimensions"),
    "auto.history.title": ("Histórico das automações", "Automations' history"),
    "auto.history.empty": ("Ainda não correu nenhuma automação.", "No automation was run yet."),
    "auto.history.when": ("Quando", "When"),
    "auto.history.what": ("Automação", "Automation"),
    "auto.history.project": ("Projeto", "Project"),
    "auto.history.state": ("Estado", "State"),
    "auto.history.created": ("Criados", "Created"),
    "auto.history.changed": ("Alterados", "Changed"),
    "auto.history.removed": ("Removidos", "Removed"),
    "auto.history.time": ("Duração", "Time"),
    "auto.history.clear": ("Limpar o histórico", "Clear the history"),
    "auto.history.close": ("Fechar", "Close"),
    "auto.state.done": ("Feito", "Done"),
    "auto.state.failed": ("Falhou (nada alterado)", "Failed (nothing changed)"),
    "auto.state.cancelled": ("Cancelada", "Cancelled"),
    "auto.state.timeout": ("Tempo esgotado", "Timed out"),
    "auto.state.invalid": ("Não pôde correr", "Could not run"),
    "auto.state.trial": ("Ensaio", "Trial"),
    "auto.folder": ("As suas automações ficam guardadas neste computador, para todos os projetos.",
                    "Your automations are kept on this computer, for every project."),
    # (0.683) AutoFurnishing's conceptual mode: the «Concepção» tab's own words for it
    "concept.act.furnish": ("Mobilar o estudo", "Furnish the study"),
    "concept.act_tip.furnish": (
        "Experimenta em cada compartimento regularizado o mobiliário da sua função (cama e roupeiro, sofá, louças, "
        "bancada…), com o espaço de uso de cada peça e as passagens — antes de gerar o BIM. Com compartimentos "
        "escolhidos, só nesses. Mostra onde o equipamento não cabe; não altera paredes, vãos nem limites.",
        "Tries in each regular room the furniture of its function (bed and wardrobe, sofa, fixtures, bench…), with "
        "each piece's use space and the ways through — before the BIM is generated. With rooms chosen, in those "
        "only. Shows where the equipment does not fit; it changes no wall, opening or limit."),
    "concept.act.furnish_clear": ("Tirar o mobiliário do estudo", "Remove the study's furniture"),
    "concept.act_tip.furnish_clear": (
        "Tira do estudo prévio o mobiliário esquemático (dos compartimentos escolhidos, ou de todos). O modelo BIM "
        "não é tocado.",
        "Takes the schematic furniture out of the concept (of the rooms chosen, or all). The BIM model is not "
        "touched."),
    "concept.act.furnish_bim": ("Mobilar no BIM os compartimentos gerados", "Furnish the generated rooms in BIM"),
    "concept.act_tip.furnish_bim": (
        "Depois de «Gerar BIM»: põe o mobiliário real nos ambientes gerados a partir dos compartimentos com estudo "
        "em dia, verificado de novo com as dimensões definitivas do modelo.",
        "After «Generate BIM»: places the real furniture in the rooms generated from the rooms whose study is up "
        "to date, verified again with the model's definitive dimensions."),
    "concept.act.show_furniture": ("Mostrar o mobiliário do estudo", "Show the study's furniture"),
    "concept.act_tip.show_furniture": ("Mostra ou esconde no quadro as peças esquemáticas e os seus espaços de uso.",
                                       "Shows or hides the schematic pieces and their use spaces on the board."),
    "concept.furnish.err.regular": (
        "Nenhum dos compartimentos escolhidos é interior e está regularizado: use «Regularizar» primeiro.",
        "None of the rooms chosen is an indoor regular room: use «Regularise» first."),
    "concept.furnish.err.no_bim": (
        "Nenhum compartimento com estudo de mobiliário em dia foi ainda gerado no BIM: use «Mobilar o estudo» e "
        "«Gerar BIM» primeiro.",
        "No room with an up-to-date furniture study has been generated in BIM yet: use «Furnish the study» and "
        "«Generate BIM» first."),
    "concept.issue.furnish_unfit": (
        "{rooms}: o equipamento da função não cabe com os espaços de uso e as passagens — sem lugar: {note}. "
        "A ver: as dimensões do compartimento, a posição da porta ou da janela (o programa não as altera).",
        "{rooms}: the function's equipment does not fit with its use spaces and the ways through — no place for: "
        "{note}. To look at: the room's size, the door's or the window's place (the program does not change them)."),
    "concept.issue.furnish_stale": (
        "{rooms}: o compartimento, a porta ou a janela mudou depois do estudo do mobiliário — repita «Mobilar o "
        "estudo».",
        "{rooms}: the room, its door or its window changed after the furniture study — run «Furnish the study» "
        "again."),
    "concept.msg.furnished": ("Mobiliário do estudo: {fit} compartimento(s) com tudo no lugar",
                              "Study's furniture: {fit} room(s) with everything in place"),
    "concept.msg.furnished_unfit": ("; em {n} o equipamento da função NÃO cabe ({rooms})",
                                    "; in {n} the function's equipment does NOT fit ({rooms})"),
    "concept.msg.furnished_without": ("; {n} de função sem programa de equipamento (não mobilados)",
                                      "; {n} whose use has no equipment programme (not furnished)"),
    "concept.msg.furnished_irregular": ("; {n} por regularizar (não mobilados)", "; {n} not regular yet (not furnished)"),
    "concept.msg.furnished_none": (
        "Nada para mobilar: não há compartimentos interiores regularizados com função conhecida.",
        "Nothing to furnish: there are no indoor regular rooms of a known use."),
    "concept.msg.furnish_cleared": ("Mobiliário do estudo tirado de {n} compartimento(s).",
                                    "Study's furniture removed from {n} room(s)."),
    "concept.msg.furnish_cleared_none": ("O estudo não tem mobiliário para tirar.",
                                         "The study has no furniture to remove."),
    "concept.msg.furnish_bim": (
        "Mobiliário no BIM: {n} ambiente(s) mobilados com {objects} peça(s), verificados de novo com as dimensões "
        "do modelo.",
        "Furniture in BIM: {n} room(s) furnished with {objects} piece(s), verified again with the model's "
        "dimensions."),
    "concept.msg.furnish_bim_differs": (" Atenção: no modelo o resultado não é o do estudo em {rooms} — vale o modelo.",
                                        " Note: in the model the result is not the study's in {rooms} — the model "
                                        "is what counts."),
    "concept.ui.room.furnish_fits": ("Mobiliário (estudo): cabe — {n} peça(s), passagem mais apertada {throat} m.",
                                     "Furniture (study): it fits — {n} piece(s), narrowest way {throat} m."),
    "concept.ui.room.furnish_unfit": ("Mobiliário (estudo): NÃO cabe — sem lugar: {what}.",
                                      "Furniture (study): it does NOT fit — no place for: {what}."),
    "concept.ui.room.furnish_left": ("Deixado de fora (não é do programa mínimo): {what}.",
                                     "Left out (not of the least programme): {what}."),
    "concept.ui.room.furnish_stale": (
        "Mobiliário (estudo): desatualizado — o compartimento, a porta ou a janela mudou. Repita «Mobilar o estudo».",
        "Furniture (study): out of date — the room, its door or its window changed. Run «Furnish the study» again."),
    "auto.data.study": ("{fit} compartimento(s) com tudo no lugar, {unfit} em que o equipamento da função não cabe",
                        "{fit} room(s) with everything in place, {unfit} where the function's equipment does not fit"),
    "auto.data.study_none": ("nenhum compartimento regularizado para mobilar", "no regular room to furnish"),
    "auto.data.study_room_fits": ("{room} ({programme}): cabe — {n} peça(s), passagem mais apertada {throat} m",
                                  "{room} ({programme}): it fits — {n} piece(s), narrowest way {throat} m"),
    "auto.data.study_room_unfit": ("{room} ({programme}): NÃO cabe — sem lugar: {what}",
                                   "{room} ({programme}): it does NOT fit — no place for: {what}"),
    # (0.700) AutoFinishing's conceptual mode: the «Concepção» tab's own words for it
    "concept.act.finish": ("Acabamentos do estudo", "Finishes of the study"),
    "concept.act_tip.finish": (
        "Dá a cada compartimento regularizado (ou só aos escolhidos) o perfil de acabamentos da sua função — os que "
        "já têm um guardam-no — e mostra no quadro o pavimento, a parede de destaque e as áreas estimadas. O modelo "
        "BIM não é tocado.",
        "Gives each regular room (or only those chosen) the finish profile of its use — those that have one keep "
        "it — and shows on the board the floor, the accent wall and the areas estimated. The BIM model is not "
        "touched."),
    "concept.act.finish_survey": ("Estimativa dos acabamentos", "Estimate of the finishes"),
    "concept.act_tip.finish_survey": (
        "As áreas dos acabamentos do estudo, compartimento a compartimento e no total — uma estimativa: o BIM volta "
        "a medir com as paredes reais.",
        "The areas of the study's finishes, room by room and in total — an estimate: the BIM measures them again "
        "from the real walls."),
    "concept.act.finish_bim": ("Acabar no BIM os compartimentos gerados", "Finish the generated rooms in BIM"),
    "concept.act_tip.finish_bim": (
        "Depois de «Gerar BIM»: aplica nos ambientes gerados os acabamentos escolhidos no estudo (perfil, pavimento, "
        "parede de destaque), sobre as paredes, portas e janelas reais, sem nada para escolher outra vez; compara as "
        "áreas do modelo com as estimadas.",
        "After «Generate BIM»: lays in the rooms generated the finishes chosen in the study (profile, floor, accent "
        "wall), on the real walls, doors and windows, with nothing to choose again; sets the model's areas beside "
        "the estimate."),
    "concept.act.finish_clear": ("Tirar os acabamentos do estudo", "Remove the study's finishes"),
    "concept.act_tip.finish_clear": (
        "Tira do estudo prévio os acabamentos escolhidos (dos compartimentos escolhidos, ou de todos). O modelo BIM "
        "não é tocado.",
        "Takes the finishes chosen out of the concept (of the rooms chosen, or all). The BIM model is not touched."),
    "concept.act.show_finishes": ("Mostrar os acabamentos do estudo", "Show the study's finishes"),
    "concept.act_tip.show_finishes": ("Mostra ou esconde no quadro a cor e a esquadria dos pavimentos e as paredes "
                                      "de destaque.",
                                      "Shows or hides on the board the floors' colour and joints and the accent "
                                      "walls."),
    "concept.finish.err.no_bim": (
        "Nenhum compartimento com acabamentos escolhidos foi ainda gerado no BIM: escolha-os e use «Gerar BIM» "
        "primeiro.",
        "No room with finishes chosen has been generated in BIM yet: choose them and use «Generate BIM» first."),
    "concept.finish.err.regenerate": (
        "Gere o BIM outra vez primeiro: em {rooms} ainda está o pavimento do estudo, que dá lugar ao do perfil de "
        "acabamentos (nunca dois pavimentos um sobre o outro).",
        "Generate the BIM again first: in {rooms} the study's floor is still there, which gives way to the finish "
        "profile's (never two floors over each other)."),
    "concept.issue.finish_profile_gone": (
        "{rooms}: o perfil de acabamentos escolhido ({note}) já não existe — escolha outro.",
        "{rooms}: the finish profile chosen ({note}) is not there any more — choose another."),
    "concept.issue.finish_other_use": (
        "{rooms}: o perfil de acabamentos ({note}) é de outra função — confirme que é o que quer.",
        "{rooms}: the finish profile ({note}) is another use's — make sure it is the one you want."),
    "concept.issue.finish_accent_none": (
        "{rooms}: a parede de destaque está num lado sem parede.",
        "{rooms}: the accent wall is on a side with no wall."),
    "concept.msg.finished": (
        "Acabamentos do estudo: {n} compartimento(s), {floor} m² de pavimento e {walls} m² de paredes (estimativa)",
        "Study's finishes: {n} room(s), {floor} m² of floor and {walls} m² of walls (estimate)"),
    "concept.msg.finished_without": ("; {n} de função sem perfil de acabamentos", "; {n} whose use has no finish profile"),
    "concept.msg.finished_none": (
        "Nada para acabar: não há compartimentos interiores regularizados com um perfil de acabamentos.",
        "Nothing to finish: there are no indoor regular rooms with a finish profile."),
    "concept.msg.finish_cleared": ("Acabamentos do estudo tirados de {n} compartimento(s).",
                                   "Study's finishes removed from {n} room(s)."),
    "concept.msg.finish_cleared_none": ("O estudo não tem acabamentos para tirar.",
                                        "The study has no finishes to remove."),
    "concept.msg.finish_bim": ("Acabamentos no BIM: {n} ambiente(s) acabados, {made} revestimento(s) feitos.",
                               "Finishes in BIM: {n} room(s) finished, {made} covering(s) made."),
    "concept.msg.finish_bim_differs": (" As áreas do modelo afastam-se da estimativa em {rooms} — vale o modelo.",
                                       " The model's areas are far from the estimate in {rooms} — the model is what "
                                       "counts."),
    "concept.msg.finish_bim_waiting": (" Por acabar até gerar o BIM outra vez: {rooms}.",
                                       " Left until the BIM is generated again: {rooms}."),
    "concept.ui.room.finish": ("Acabamentos", "Finishes"),
    "concept.ui.room.finish_tip": (
        "O perfil de acabamentos do compartimento (pavimento, paredes, rodapé, teto), o do programa ou um seu. "
        "Passa para o BIM com o compartimento: não é preciso escolhê-lo outra vez.",
        "The room's finish profile (floor, walls, skirting, ceiling), the program's or one of yours. It goes on to "
        "the BIM with the room: no need to choose it again."),
    "concept.ui.room.finish_none": ("— sem acabamentos —", "— no finishes —"),
    "concept.ui.room.finish_use": ("o da função do compartimento", "the room's use's"),
    "concept.ui.room.finish_gone": ("Perfil «{profile}» (já não existe)", "Profile «{profile}» (not there any more)"),
    "concept.ui.room.finish_floor": ("Pavimento", "Floor"),
    "concept.ui.room.finish_floor_tip": ("O pavimento do compartimento: o do perfil, ou outro.",
                                         "The room's floor: the profile's, or another."),
    "concept.ui.room.finish_floor_profile": ("o do perfil ({name})", "the profile's ({name})"),
    "concept.ui.room.accent": ("Parede de destaque", "Accent wall"),
    "concept.ui.room.accent_tip": (
        "Uma parede com outro acabamento: o do perfil dá lugar a este nessa parede (por cima do rodapé ou do "
        "azulejo, ou do chão ao teto onde o perfil reveste a parede toda).",
        "A wall with another finish: the profile's gives way to it on that wall (over the skirting or the tiles, or "
        "from floor to ceiling where the profile covers the whole wall)."),
    "concept.ui.room.accent_none": ("nenhuma", "none"),
    "concept.ui.room.accent_side": ("a que olha a {side}", "the one facing {side}"),
    "concept.ui.room.accent_finish": ("Acabamento da parede de destaque", "Accent wall's finish"),
    "concept.ui.room.finish_not_regular": ("Acabamentos: por estimar até o compartimento estar regularizado.",
                                           "Finishes: to be estimated once the room is regular."),
    "concept.ui.room.finish_now": ("Acabamentos: {name}.", "Finishes: {name}."),
    "concept.ui.room.finish_floor_now": ("Pavimento: {name}, {area} m².", "Floor: {name}, {area} m²."),
    "concept.ui.room.finish_walls_now": ("Paredes: {area} m² ({what}).", "Walls: {area} m² ({what})."),
    "concept.ui.room.finish_skirting_now": ("Rodapé: {name}, {length} m.", "Skirting: {name}, {length} m."),
    "concept.ui.room.finish_ceiling_now": ("Teto: {name}, {area} m².", "Ceiling: {name}, {area} m²."),
    "concept.ui.room.finish_dominant": ("Material dominante: {name}.", "Dominant material: {name}."),
    "concept.ui.room.finish_accent_now": ("Parede de destaque: {name}, a que olha a {side}, {area} m².",
                                          "Accent wall: {name}, the one facing {side}, {area} m²."),
    "concept.ui.room.finish_note_accent_none": ("A parede de destaque está num lado sem parede.",
                                                "The accent wall is on a side with no wall."),
    "concept.ui.room.finish_note_no_study": (
        "As zonas do equipamento (duche, bancada…) ficam por estimar: use «Mobilar o estudo».",
        "The equipment's zones (shower, bench…) are not estimated: use «Furnish the study»."),
    "concept.ui.room.finish_note_other_use": ("O perfil é de outra função.", "The profile is another use's."),
    "concept.ui.room.finish_note_open_sides": ("Os lados abertos (sem parede) não levam acabamento de parede.",
                                               "The open sides (no wall) have no wall finish."),
    "concept.ui.room.finish_estimate": (
        "Estimativa do estudo prévio: o BIM volta a medir com as paredes reais.",
        "An estimate of the concept: the BIM measures again from the real walls."),
    "concept.survey.title": ("Estimativa dos acabamentos do estudo", "Estimate of the study's finishes"),
    "concept.survey.note": (
        "Áreas estimadas nos compartimentos como a geração os vai fazer (entre as faces das paredes, sem as portas "
        "e as janelas). Não são medições: depois de «Gerar BIM» e «Acabar no BIM» contam as do modelo.",
        "Areas estimated on the rooms as the generation will make them (between the walls' faces, less the doors "
        "and windows). They are not measurements: after «Generate BIM» and «Finish in BIM» the model's count."),
    "concept.survey.total": ("Total do estudo", "Study's total"),
    "concept.survey.role.floor": ("Pavimento", "Floor"),
    "concept.survey.role.walls": ("Paredes", "Walls"),
    "concept.survey.role.above": ("Paredes (por cima)", "Walls (over)"),
    "concept.survey.role.skirting": ("Rodapé", "Skirting"),
    "concept.survey.role.zone": ("Zona de equipamento", "Equipment zone"),
    "concept.survey.role.ceiling": ("Teto", "Ceiling"),
    "concept.survey.col.room": ("Compartimento", "Room"),
    "concept.survey.col.role": ("Onde", "Where"),
    "concept.survey.col.finish": ("Acabamento", "Finish"),
    "concept.survey.col.qty": ("Quantidade", "Quantity"),
    "auto.data.concept_finish": ("{n} compartimento(s) com acabamentos: {floor} m² de pavimento, {walls} m² de "
                                 "paredes (estimativa)",
                                 "{n} room(s) with finishes: {floor} m² of floor, {walls} m² of walls (estimate)"),
    "auto.data.concept_finish_room": ("{room} ({profile}): pavimento {floor} m², paredes {walls} m²",
                                      "{room} ({profile}): floor {floor} m², walls {walls} m²"),
    "auto.data.concept_finish_bim": ("{room}: pavimento {floor_model} m² no modelo ({floor_estimate} m² estimados), "
                                     "paredes {walls_model} m² ({walls_estimate} m² estimados){far}",
                                     "{room}: floor {floor_model} m² in the model ({floor_estimate} m² estimated), "
                                     "walls {walls_model} m² ({walls_estimate} m² estimated){far}"),
    "auto.data.concept_finish_far": (" — longe da estimativa: vale o modelo", " — far from the estimate: the model "
                                     "counts"),
}

from ..techdoc.texts import STRINGS as _TECHDOC_STRINGS  # noqa: E402  (0.701: AutoDetails and AutoSpecification)
STRINGS.update(_TECHDOC_STRINGS)
from ..visual.texts import STRINGS as _VISUAL_STRINGS  # noqa: E402  (0.713: AutoVisualSchedule)
STRINGS.update(_VISUAL_STRINGS)
from ..mep.texts import STRINGS as _MEP_STRINGS  # noqa: E402  (0.722: AutoMEP)
STRINGS.update(_MEP_STRINGS)
from ..coordination.texts import STRINGS as _COORDINATION_STRINGS  # noqa: E402  (0.727: AutoCoordination)
STRINGS.update(_COORDINATION_STRINGS)
