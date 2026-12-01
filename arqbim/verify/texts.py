"""(0.416) The Verifier's texts (Portuguese, English), added to the program's (i18n._STRINGS) — kept here, apart from
the program's long list, so the Verifier's words are found together."""

STRINGS = {
    "cmd.room_use": ("Uso do ambiente", "Room use"),
    "cmd.room_dwelling": ("Fogo do ambiente", "Room's dwelling"),
    "cmd.verify_settings": ("Regulamentos do projeto", "Project regulations"),
    "props.room_use": ("Uso", "Use"),
    "props.room_use_auto": ("Automático — {use} ({why})", "Automatic — {use} ({why})"),
    "props.room_use_why.name": ("pelo nome", "by its name"),
    "props.room_use_why.contents": ("pelo que tem dentro", "by what is inside"),
    "props.room_use_why.none": ("sem pistas", "no clue"),
    "props.room_use_why.chosen": ("escolhido", "chosen"),
    "props.room_dwelling": ("Fogo", "Dwelling"),
    "props.room_dwelling_tip": ("O fogo deste ambiente. Vazio: o programa encontra-o pelas portas. Escreva um nome "
                                "(«Fogo B») para juntar ambientes que as portas não juntam — um duplex, moradias "
                                "lado a lado.",
                                "This room's dwelling. Empty: the program finds it by the doors. Type a name "
                                "(«Dwelling B») to join rooms the doors do not join — a duplex, houses side by side."),
    "props.room_typology": ("Tipologia do fogo", "Dwelling type"),
    "props.room_typology_value": ("{t} — {n} quarto(s), {a} m² úteis", "{t} — {n} bedroom(s), {a} m² useful"),
    "props.room_common": ("— (espaço comum do edifício)", "— (the building's common area)"),
    "props.room_no_dwelling": ("— (sem fogo)", "— (no dwelling)"),
    "room.dwelling_label": ("{name} · {t}", "{name} · {t}"),
    # (0.417) the rules, the footer, the settings
    "act.verify_settings": ("Regulamentos do projeto…", "Project regulations…"),
    "tip.verify_settings": ("O país onde o projeto se constrói (os seus regulamentos: Cabo Verde — CTE; Portugal — "
                            "RGEU…), o uso do edifício, o tipo de obra e a altura. O Verificador vigia o projeto por "
                            "eles e diz no rodapé o que falha.",
                            "The country the project is built in (its regulations), the building's use, the kind of "
                            "work and its height. The Verifier watches the project by them and says in the footer "
                            "what fails."),
    "verify.message": ("{subject}: {measure} {value} — {law}, {article}: {side} {limit}",
                       "{subject}: {measure} {value} — {law}, {article}: {side} {limit}"),
    "verify.side.min": ("mínimo", "at least"),
    "verify.side.max": ("máximo", "at most"),
    "verify.unconfirmed": (" (valor a confirmar)", " (value to be confirmed)"),
    "verify.door": ("Porta", "Door"),
    "verify.building": ("Edifício", "Building"),
    "verify.m.area_util": ("área útil", "useful area"),
    "verify.m.pe_direito_min": ("pé-direito mais baixo", "lowest ceiling height"),
    "verify.m.pe_direito_80": ("pé-direito (em 80 % da área)", "ceiling height (over 80 % of it)"),
    "verify.m.area_bruta": ("área bruta", "gross area"),
    "verify.m.area_habitavel": ("área habitável", "habitable area"),
    "verify.m.areas_quartos": ("áreas dos quartos", "bedroom areas"),
    "verify.m.n_quartos": ("quartos", "bedrooms"),
    "verify.m.area_sala_cozinha_suplementos": ("sala, cozinha, refeições e roupa", "living, kitchen, dining and laundry"),
    "verify.m.largura_util": ("largura útil", "clear width"),
    "verify.m.altura_util": ("altura útil", "clear height"),
    "verify.m.altura": ("altura", "height"),
    # (0.419)
    "verify.kind.stair": ("Escada", "Stair"),
    "verify.kind.ramp": ("Rampa", "Ramp"),
    "verify.kind.railing": ("Guarda", "Railing"),
    "verify.m.circulo_inscrito": ("círculo inscrito (diâmetro)", "inscribed circle (diameter)"),
    "verify.m.largura_min": ("largura mais estreita", "narrowest width"),
    "verify.m.quadrado_inscrito": ("quadrado inscrito (lado)", "inscribed square (side)"),
    "verify.m.circulo_livre": ("círculo livre de móveis (diâmetro)", "circle clear of furniture (diameter)"),
    "verify.m.comprimento": ("comprimento", "length"),
    "verify.m.espelho": ("espelho", "riser"),
    "verify.m.cobertor": ("cobertor", "tread"),
    "verify.m.desnivel_lanco": ("desnível de um lanço", "rise of a flight"),
    "verify.m.altura_livre": ("altura livre", "headroom"),
    "verify.m.blondel": ("2 espelhos + 1 cobertor", "2 risers + 1 tread"),
    "verify.m.inclinacao": ("inclinação", "slope"),
    "verify.m.comprimento_lanco": ("comprimento do lanço", "length of the flight"),
    "verify.m.desnivel": ("desnível", "rise"),
    "verify.m.area_arrumos": ("arrumos (com roupeiros)", "storage (wardrobes included)"),
    "verify.m.is_completa_maior": ("maior instalação sanitária completa", "largest complete bathroom"),
    "verify.m.n_is_completas": ("instalações sanitárias completas", "complete bathrooms"),
    # (0.420)
    "verify.m.envidracado": ("área de vidro para o exterior", "glazed area to the outside"),
    "verify.m.area_iluminada": ("área a até 6 m das janelas", "area within 6 m of the windows"),
    "verify.m.area_sem_luz": ("área a mais de 6 m das janelas", "area further than 6 m from the windows"),
    "verify.m.n_vaos_exteriores": ("vãos para o exterior", "openings to the outside"),
    "verify.m.afastamento_fronteiro": ("afastamento ao que está em frente", "distance to what stands in front"),
    "verify.m.altura_fronteira": ("altura do que está em frente", "height of what stands in front"),
    "verify.m.area_vidro": ("área de vidro", "glazed area"),
    # (0.422)
    "verify.kind.wall": ("Parede", "Wall"),
    "verify.kind.slab": ("Laje", "Slab"),
    "verify.kind.roof": ("Cobertura", "Roof"),
    "verify.m.gesso_normal_em_humido": ("paredes com gesso cartonado normal", "walls with plain gypsum board"),
    "verify.m.pavimento_nao_estanque": ("pavimento de madeira ou alcatifa", "wood or carpet floor"),
    "verify.m.contactos_galvanicos": ("metais em contacto que corroem", "metals in contact that corrode"),
    "verify.m.contactos_eps_betume": ("poliestireno encostado a betume", "polystyrene against bitumen"),
    "verify.m.contactos_cimento_cal": ("cimento contra alvenaria antiga ou cal", "cement against old masonry or lime"),
    "verify.m.pano_exterior_duplo": ("pano exterior da parede dupla", "double wall's outer leaf"),
    "verify.m.camada_estanque": ("camada estanque contra a humidade do terreno", "damp-proof layer"),
    "verify.panel.fix": ("Corrigir", "Fix"),                                                      # (0.611)
    "verify.panel.fix_all": ("Corrigir todos ({n})", "Fix all ({n})"),                            # (0.626)
    "verify.panel.fix_all_tip": ("Aplica a mesma correção a todos os resultados de «{rule}» que a têm. Um só Ctrl+Z "
                                 "desfaz tudo.",
                                 "Applies the same fix to every result of «{rule}» that has one. One Ctrl+Z undoes it "
                                 "all."),
    "verify.panel.fix_all_done": ("Corrigir todos: {rule} ({n})", "Fix all: {rule} ({n})"),
    "verify.panel.fixed_msg": ("{n} correção(ões) feita(s) em «{rule}» (Ctrl+Z desfaz todas).",
                               "{n} fix(es) made in «{rule}» (Ctrl+Z undoes them all)."),
    "verify.panel.fix_none": ("Este resultado não tem uma correção única: veja «Porquê» para as opções.",
                              "This result has no single fix: see «Why» for the options."),
    "verify.fix.wall_type": ("Passar a parede para o tipo «{name}» (U = {u} W/m²K)",
                             "Change the wall to the type «{name}» (U = {u} W/m²K)"),
    "verify.fix.wall_sound": ("Passar a parede para o tipo «{name}» (Rw ≈ {rw} dB)",                  # (0.621)
                              "Change the wall to the type «{name}» (Rw ≈ {rw} dB)"),
    "verify.m.rw": ("isolamento sonoro Rw", "sound reduction index Rw"),
    "verify.m.pontos_nos_volumes": ("tomadas, interruptores ou caixas nos volumes da banheira ou do duche",   # (0.628)
                                    "sockets, switches or boxes in the bath's or shower's volumes"),
    "verify.m.distancia_saida": ("distância a percorrer até à saída", "distance to the way out"),              # (0.624)
    "verify.m.lntw": ("sons de percussão L'nT,w (estimado)", "impact sound level L'nT,w (estimated)"),         # (0.623)
    "verify.m.d2mntw": ("isolamento sonoro da fachada D2m,nT,w (estimado)", "façade sound insulation D2m,nT,w (estimated)"),
    "verify.settings.thermal_inertia": ("Inércia térmica do edifício (REH)", "Building's thermal inertia (REH)"),   # (0.639)
    "verify.settings.thermal_inertia_tip": ("A massa que o interior tem à vista para guardar o calor: fraca numa "
                                            "construção leve (madeira, gesso cartonado, tetos falsos e pavimentos "
                                            "flutuantes em tudo), forte com lajes e paredes pesadas à vista. O fator "
                                            "solar máximo dos vãos depende dela e da zona de verão.",
                                            "The mass the inside has exposed to store heat: low in a light building, "
                                            "high with heavy slabs and walls exposed. The openings' highest solar "
                                            "factor depends on it and on the summer zone."),
    "verify.m.fator_solar": ("fator solar do vão (proteção ativada e sombra da pala)",
                             "opening's solar factor (protection shut, overhang's shade)"),
    "verify.m.fator_solar_maximo": ("fator solar máximo", "highest solar factor"),
    "verify.fix.solar": ("Dar a este vão persiana exterior clara (proteção solar)",
                         "Give this opening a light outside roller shutter (sun protection)"),
    "verify.settings.acoustic_zone": ("Zona acústica (RRAE)", "Acoustic zone (RRAE)"),                  # (0.622)
    "verify.settings.acoustic_tip": ("Do mapa de ruído do município (Regulamento Geral do Ruído): numa zona mista a fachada "
                                     "dos quartos e salas tem de isolar mais do que numa zona sensível.",
                                     "From the town's noise map: in a mixed zone the façade of bedrooms and living "
                                     "rooms has to insulate more than in a sensitive one."),
    "verify.m.dntw": ("isolamento a sons aéreos DnT,w (estimado)", "airborne sound insulation DnT,w (estimated)"),
    "verify.m.ponte_termica": ("U da ponte térmica ÷ U da parede", "thermal bridge's U ÷ wall's U"),   # (0.612)
    "verify.m.resistencia_fogo": ("resistência ao fogo", "fire resistance"),                            # (0.614)
    "verify.m.velocidade": ("velocidade da água", "water velocity"),                                    # (0.617)
    "verify.kind.pipe": ("Tubo", "Pipe"),
    "verify.kind.fixture": ("Aparelho", "Fixture"),                                                  # (0.633)
    "verify.m.pressao": ("pressão da água no aparelho", "water pressure at the fixture"),
    "verify.settings.water_pressure": ("Pressão da rede de água à entrada (kPa)", "Water supply's pressure (kPa)"),
    "verify.settings.water_pressure_tip": ("A pressão que a entidade gestora garante à entrada do prédio. Vazio: o "
                                           "programa usa 300 kPa (cerca de 3 bar).",
                                           "The pressure the water company gives at the building's entry. Empty: "
                                           "the program takes 300 kPa (about 3 bar)."),
    "verify.kind.gutter": ("Calha", "Gutter"),                                                       # (0.631)
    "verify.m.uso_caleira": ("água da cobertura na caleira, da sua capacidade", "roof water in the gutter, of what it carries"),
    "verify.m.tubos_queda": ("tubos de queda", "downpipes"),
    "verify.m.tubos_necessarios": ("tubos de queda necessários", "downpipes needed"),
    # (0.641) fire equipment
    "verify.kind.fire_floor": ("Piso", "Storey"),
    "verify.m.extintores": ("extintores no piso", "extinguishers on the storey"),
    "verify.m.extintores_necessarios": ("extintores pedidos", "extinguishers asked"),
    "verify.m.distancia_extintor": ("distância da porta ao extintor mais próximo", "door to the nearest extinguisher"),
    "verify.fix.fire": ("Propor os equipamentos de incêndio deste piso", "Propose this storey's fire equipment"),
    # (0.638) hot water
    "verify.kind.heater": ("Equipamento de água quente", "Water heater"),
    "verify.m.capacidade": ("capacidade do equipamento", "heater's capacity"),
    "verify.m.capacidade_necessaria": ("capacidade pedida", "capacity asked"),
    "verify.m.volume_agua_quente": ("água parada no tubo até ao equipamento", "water standing in the pipe from the heater"),
    "verify.fix.heater": ("Passar o equipamento para {c}", "Give the heater {c}"),
    # (0.637) a drain pipe
    "verify.m.diametro": ("diâmetro do tubo de esgoto", "drain pipe's diameter"),
    "verify.m.diametro_minimo": ("diâmetro mínimo deste troço", "this stretch's least diameter"),
    "verify.m.inclinacao_esgoto": ("inclinação para a saída", "slope towards the outlet"),
    "verify.m.enchimento": ("caudal de cálculo, da capacidade do tubo", "design flow, of what the pipe carries"),
    "verify.fix.downpipes": ("Pôr um tubo de queda em cada ponta desta calha", "Put a downpipe at each end of this gutter"),
    "verify.settings.rain_region": ("Região pluviométrica (DR 23/95)", "Rainfall region (DR 23/95)"),
    "verify.settings.rain_tip": ("Do mapa das regiões pluviométricas do regulamento: dela sai a intensidade da chuva "
                                 "com que se verificam as caleiras e os tubos de queda.",
                                 "From the regulation's map of rainfall regions: it gives the rain the gutters and "
                                 "downpipes are checked for."),
    "verify.fix.drains": ("Dimensionar os esgotos desta rede (o menor diâmetro que serve em cada troço)",
                          "Size this network's drains (the thinnest diameter that serves on each stretch)"),
    "verify.fix.pipe": ("Passar o tubo para Ø{d} (o diâmetro do seu caudal de cálculo)",
                        "Change the pipe to Ø{d} (the diameter for its design flow)"),
    "verify.kind.column": ("Pilar", "Column"), "verify.kind.beam": ("Viga", "Beam"),
    "verify.fix.fire_type": ("Registar «{value}» como resistência ao fogo do tipo «{name}» (todos os seus elementos) — "
                             "confirme que a solução construtiva a garante",
                             "Record «{value}» as the fire resistance of the type «{name}» (all its elements) — make "
                             "sure the construction gives it"),
    "verify.fix.fire_element": ("Registar «{value}» como resistência ao fogo deste elemento — confirme que a solução "
                                "construtiva a garante",
                                "Record «{value}» as this element's fire resistance — make sure the construction "
                                "gives it"),
    "verify.m.u": ("U (transmissão térmica)", "U (thermal transmittance)"),                       # (0.609)
    "verify.settings.good_practice": ("Boas práticas (onde a lei não diz nada)",
                                      "Good practice (where the law says nothing)"),
    # (0.421)
    "verify.m.area_vaos": ("área dos vãos (no tosco)", "openings' area (rough)"),
    "verify.m.area_is_total": ("área das instalações sanitárias", "bathrooms' area"),
    "verify.m.n_is": ("instalações sanitárias", "bathrooms"),
    "verify.m.n_is_acessiveis": ("instalações sanitárias com lavatório, sanita, bidé e banheira",
                                 "bathrooms with basin, toilet, bidet and bath"),
    "verify.m.fachadas_opostas": ("janelas em fachadas opostas", "windows on opposite façades"),
    "verify.m.fachadas_diferentes": ("janelas em fachadas de orientação diferente",
                                     "windows on façades of different orientation"),
    "verify.m.n_pisos": ("pisos", "storeys"),
    "verify.foot.off": ("§ Regulamento?", "§ Regulations?"),
    "verify.foot.ok": ("{law} ✓", "{law} ✓"),
    "verify.foot.fail": ("{law} ✗ {n}", "{law} ✗ {n}"),
    "verify.foot.warn": ("{law} ⚠ {n}", "{law} ⚠ {n}"),
    "verify.foot.both": ("{law} ✗ {n} ⚠ {w}", "{law} ✗ {n} ⚠ {w}"),
    "verify.foot.none": ("{law} —", "{law} —"),
    "verify.foot.count": ("{n} incumprimento(s), {w} aviso(s).", "{n} failure(s), {w} warning(s)."),
    "verify.foot.tip": ("O Verificador vigia o projeto pelos regulamentos de {country} ({laws}). Clique para ver o que "
                        "falha ou mudar os regulamentos.",
                        "The Verifier watches the project against the regulations of {country} ({laws}). Click to see "
                        "what fails or change the regulations."),
    "verify.foot.tip_off": ("O Verificador vigia o projeto pelos regulamentos do país onde se constrói. Clique para "
                            "o escolher.",
                            "The Verifier watches the project against the regulations of the country it is built in. "
                            "Click to choose it."),
    "verify.menu.settings": ("Regulamentos do projeto…", "Project regulations…"),
    "verify.menu.marks": ("Mostrar na planta o que falha", "Show what fails on the plan"),
    "verify.strip.goto": ("Ir para", "Go to"),
    "verify.strip.why": ("Porquê", "Why"),
    "verify.strip.more": ("(+{n} outro(s))", "(+{n} more)"),
    "verify.why.title": ("Porquê — {law}, {article}", "Why — {law}, {article}"),
    "verify.why.text": ("{title}\n\n«{text}»\n\nMedido: {value}\nExigido: {side} {limit}\n\nFonte: {source}\n{state}",
                        "{title}\n\n«{text}»\n\nMeasured: {value}\nRequired: {side} {limit}\n\nSource: {source}\n{state}"),
    "verify.why.confirmed": ("Valor conferido com o texto publicado.", "Value checked against the published text."),
    "verify.why.unconfirmed": ("Valor ainda por conferir com o texto publicado (Regulamentos do projeto…).",
                               "Value not yet checked against the published text (Project regulations…)."),
    "verify.why.fix": ("\nComo resolver: {fix}", "\nHow to solve it: {fix}"),
    "verify.settings.title": ("Regulamentos do projeto", "Project regulations"),
    "verify.settings.country": ("País", "Country"),
    "verify.settings.no_country": ("(nenhum — sem verificação)", "(none — no verification)"),
    "verify.settings.use": ("Uso do edifício", "Building use"),
    "verify.settings.work": ("Tipo de obra", "Kind of work"),
    # (0.609) the REH's climatic zones
    "verify.settings.climate_winter": ("Zona climática de inverno (REH)", "Winter climatic zone (REH)"),
    "verify.settings.climate_summer": ("Zona climática de verão (REH)", "Summer climatic zone (REH)"),
    "verify.settings.climate_tip": ("A zona do concelho e da altitude da obra, como o Despacho das zonas climáticas a "
                                    "dá. As regras térmicas (U máximo das paredes e coberturas) usam-na; sem ela, ficam "
                                    "por verificar.",
                                    "The zone of the site's municipality and altitude, as the climatic zones' Despacho "
                                    "gives it. The thermal rules (the walls' and roofs' highest U) use it; without it they "
                                    "are not checked."),
    "verify.settings.height": ("Altura do edifício (m)", "Building height (m)"),
    "verify.settings.height_auto": ("automática ({h})", "automatic ({h})"),
    "verify.settings.packs": ("Regulamentos verificados", "Regulations checked"),
    "verify.settings.supplementary": ("supletivo", "supplementary"),
    "verify.settings.rules": ("{n} regras", "{n} rules"),
    "verify.settings.note": ("Os valores das regras vêm dos textos publicados; cada um fica «a confirmar» até o "
                             "arquiteto o conferir. O Verificador avisa — nunca impede de desenhar.",
                             "The rules' values come from the published texts; each stays «to be confirmed» until the "
                             "architect checks it. The Verifier warns — it never stops the drawing."),
    # (0.418) the Verification panel
    "act.verify_panel": ("Verificação", "Verification"),
    "tip.verify_panel": ("O painel da Verificação: tudo o que o Verificador encontrou, por fogo ou por regulamento — "
                         "um clique leva ao sítio; «Porquê» diz a regra; «Exceção…» aceita uma falha com a razão "
                         "escrita. E as outras verificações do programa num só lugar.",
                         "The Verification panel: everything the Verifier found, by dwelling or by regulation — a "
                         "click takes you there; «Why» says the rule; «Exception…» accepts a failure with its reason. "
                         "And the program's other checks in one place."),
    "verify.menu.panel": ("Abrir o painel de verificação", "Open the verification panel"),
    "verify.panel.title": ("Verificação", "Verification"),
    "verify.panel.filter.problems": ("Incumprimentos e avisos", "Failures and warnings"),
    "verify.panel.filter.failures": ("Só incumprimentos", "Failures only"),
    "verify.panel.filter.excepted": ("Exceções", "Exceptions"),
    "verify.panel.filter.unknown": ("Por medir", "Not measured"),
    "verify.panel.filter.all": ("Tudo", "Everything"),
    "verify.panel.group.dwelling": ("Por fogo", "By dwelling"),
    "verify.panel.group.law": ("Por regulamento", "By regulation"),
    "verify.panel.except": ("Exceção…", "Exception…"),
    "verify.panel.unexcept": ("Tirar a exceção", "Remove the exception"),
    "verify.panel.except_title": ("Exceção — {rule}", "Exception — {rule}"),
    "verify.panel.except_ask": ("Porque é aceite (fica no projeto e na ficha de verificação):",
                                "Why it is accepted (kept in the project and in the verification sheet):"),
    "verify.panel.except_hint": ("Vontade expressa do dono de obra (CTE, art. 27.º, n.º 7).",
                                 "The owner's express will (CTE, art. 27, no. 7)."),
    "verify.panel.excepted": ("exceção: {why}", "exception: {why}"),
    "verify.panel.other": ("Outras verificações ▾", "Other checks ▾"),
    "verify.panel.other.clashes": ("Conflitos entre disciplinas", "Clashes between disciplines"),
    "verify.panel.other.check_ifc": ("IFC para certificação", "IFC for certification"),
    "verify.panel.other.check_ids": ("Requisitos IDS…", "IDS requirements…"),
    "verify.panel.other.electrical_check": ("Instalação elétrica", "Electrical installation"),
    "verify.panel.other.verify_ec2": ("Estrutura (EC2 / EC6)", "Structure (EC2 / EC6)"),
    "verify.panel.col.what": ("O quê", "What"),
    "verify.panel.col.result": ("Resultado", "Result"),
    "verify.panel.col.article": ("Artigo", "Article"),
    "verify.panel.building": ("Edifício e espaços comuns", "Building and common areas"),
    "verify.panel.none": ("Escolha os regulamentos do projeto para o Verificador o vigiar.",
                          "Choose the project's regulations for the Verifier to watch it."),
    "verify.panel.summary": ("{laws}: {e} incumprimento(s), {w} aviso(s), {x} exceção(ões), {ok} a cumprir, "
                             "{u} por medir.",
                             "{laws}: {e} failure(s), {w} warning(s), {x} exception(s), {ok} complying, "
                             "{u} not measured."),
    "cmd.verify_exception": ("Exceção na verificação", "Verification exception"),
    "verify.props.group": ("Verificação", "Verification"),
    "verify.props.ok": ("✓ {value} ({side} {limit})", "✓ {value} ({side} {limit})"),
    "verify.props.fail": ("✗ {value} ({side} {limit})", "✗ {value} ({side} {limit})"),
    "verify.props.unknown": ("— sem medida ({side} {limit})", "— not measured ({side} {limit})"),
    # (0.423) the lot and the town plan
    "verify.kind.lot": ("Lote", "Lot"),
    # (0.431) the model's own warnings
    "verify.kind.element": ("Elemento", "Element"),
    "verify.m.sobreposicao": ("área sobreposta a outras paredes", "area over other walls"),
    "verify.m.duplicado": ("outro igual no mesmo sítio", "another just like it in the same place"),
    "verify.m.fechado": ("fechado pelas paredes", "closed by the walls"),
    "verify.m.partilha_regiao": ("outros ambientes no mesmo espaço", "other rooms in the same space"),
    "verify.m.zona_conflitante": ("ambientes de uso incompatível ligados por uma porta",            # (0.475)
                                  "rooms of an incompatible use joined by a door"),
    "verify.model_message": ("{subject}: {title}{amount}", "{subject}: {title}{amount}"),
    "verify.settings.model_warnings": ("Avisos do modelo", "Model warnings"),
    "verify.settings.model_warnings_tip": ("Paredes sobrepostas, elementos repetidos no mesmo sítio, ambientes que as "
                                           "paredes já não fecham — o que está mal desenhado, em qualquer país.",
                                           "Walls over each other, elements repeated in one place, rooms the walls no "
                                           "longer close — what is badly drawn, in any country."),
    # (0.424) the law's façade heights and setbacks
    "verify.m.altura_fachada": ("altura da fachada", "façade height"),
    "verify.m.afastamento_fachada_oposta": ("afastamento à fachada oposta", "distance to the façade opposite"),
    "verify.m.afastamento_fachada_via": ("afastamento à fachada do outro lado da via", "distance to the façade across "
                                                                                       "the street"),
    "verify.m.afastamento_estrema": ("afastamento ao lote vizinho", "distance to the next lot"),
    "verify.m.afastamento_fachada_fronteira": ("afastamento à fachada em frente", "distance to the façade in front"),
    "verify.m.altura_patio": ("altura da fachada mais alta do pátio", "highest façade round the courtyard"),
    "verify.m.altura_sobre_via": ("altura sobre a via pública (face inferior)", "height over the street (underside)"),
    "verify.m.area_logradouro": ("área do logradouro", "backyard area"),
    "verify.m.area_lote": ("área do lote", "lot area"),
    "verify.m.area_implantacao": ("área de implantação", "footprint area"),
    "verify.m.area_construcao": ("área de construção (acima do solo)", "gross floor area (above ground)"),
    "verify.m.indice_ocupacao": ("índice de ocupação do solo", "site coverage ratio"),
    "verify.m.indice_utilizacao": ("índice de utilização", "floor area ratio"),
    "verify.m.pisos_acima_solo": ("pisos acima do solo", "storeys above ground"),
    "verify.m.pisos_abaixo_solo": ("pisos abaixo do solo", "storeys below ground"),
    "verify.m.cercea": ("cércea (altura da fachada)", "façade height"),
    "verify.m.altura_edificio": ("altura da construção", "building height"),
    "verify.m.afastamento_frontal": ("afastamento à frente do lote", "front setback"),
    "verify.m.afastamento_lateral": ("afastamento às estremas laterais", "side setback"),
    "verify.m.afastamento_posterior": ("afastamento ao fundo do lote", "rear setback"),
    "verify.m.fora_do_lote": ("área construída fora do lote", "area built outside the lot"),
    "verify.m.impermeabilizacao": ("índice de impermeabilização", "sealed surface ratio"),
    "verify.plan.short": ("Plano municipal", "Town plan"),
    "verify.plan.title": ("Parâmetros urbanísticos deste lote", "This lot's planning parameters"),
    "verify.plan.source": ("os valores escritos pelo arquiteto nos Regulamentos do projeto (do PDM, do plano de "
                           "pormenor ou do alvará de loteamento)",
                           "the values the architect wrote in the Project regulations (from the town plan, the detail "
                           "plan or the allotment permit)"),
    "verify.plan.article": ("parâmetro do plano", "plan parameter"),
    "verify.plan.article_lot": ("limites do lote", "lot boundaries"),
    "verify.plan.inside": ("Construção dentro do lote", "Building inside the lot"),
    "verify.plan.inside_text": ("Nada do edifício — nem o que sai das fachadas — pode ficar fora do lote.",
                                "Nothing of the building — nor what juts out of its façades — may stand outside the lot."),
    "verify.plan.text": ("Valor fixado para este lote por «{name}» e escrito nos Regulamentos do projeto.",
                         "The value «{name}» sets for this lot, written in the Project regulations."),
    "verify.plan.f.lote_min": ("Área mínima do lote", "Least lot area"),
    "verify.plan.f.ios_max": ("Índice de ocupação do solo máximo", "Greatest site coverage ratio"),
    "verify.plan.f.iu_max": ("Índice de utilização máximo", "Greatest floor area ratio"),
    "verify.plan.f.implantacao_max": ("Área de implantação máxima", "Greatest footprint area"),
    "verify.plan.f.construcao_max": ("Área de construção máxima", "Greatest gross floor area"),
    "verify.plan.f.pisos_max": ("Número máximo de pisos acima do solo", "Most storeys above ground"),
    "verify.plan.f.caves_max": ("Número máximo de pisos abaixo do solo", "Most storeys below ground"),
    "verify.plan.f.cercea_max": ("Cércea máxima", "Greatest façade height"),
    "verify.plan.f.altura_max": ("Altura máxima da construção", "Greatest building height"),
    "verify.plan.f.frontal_min": ("Afastamento frontal mínimo", "Least front setback"),
    "verify.plan.f.lateral_min": ("Afastamento lateral mínimo", "Least side setback"),
    "verify.plan.f.posterior_min": ("Afastamento posterior mínimo", "Least rear setback"),
    "verify.plan.f.impermeabilizacao_max": ("Índice de impermeabilização máximo", "Greatest sealed surface ratio"),
    "verify.settings.plan": ("Lote e plano municipal", "Lot and town plan"),
    "verify.settings.plan_name": ("Plano", "Plan"),
    "verify.settings.plan_name_hint": ("PDM da Praia, Plano de Pormenor…", "Town plan, detail plan…"),
    "verify.settings.plan_none": ("—", "—"),
    "verify.settings.plan_note": ("Só se verifica o que tiver um valor. Os índices de 0 a 1 (0,50 = 50 %).",
                                  "Only what has a value is checked. The ratios from 0 to 1 (0.50 = 50 %)."),
    "verify.settings.lot_none": ("Sem lote desenhado — desenhe-o com Terreno ▸ Lote.",
                                 "No lot drawn — draw it with Terrain ▸ Lot."),
    "verify.settings.lot": ("Lote: {a}, {n} estremas. Implantação {i}, construção {c}, {p} piso(s) acima do solo.",
                            "Lot: {a}, {n} sides. Footprint {i}, floor area {c}, {p} storey(s) above ground."),
    "verify.settings.fronts": ("Frente para a via pública:", "Front to the street:"),
    "verify.settings.front_auto": ("Automática (a estrema mais perto da entrada)",
                                   "Automatic (the side nearest the entrance)"),
    "verify.settings.side": ("Estrema {k} — {l}", "Side {k} — {l}"),
    "tool.lot": ("Lote", "Lot"),
    "rpanel.lot": ("Lote", "Lot"),
    "tip.lot": ("O lote em planta (como a «linha de propriedade» dos programas BIM profissionais): um retângulo, um polígono ou o contorno "
                "do terreno. O Verificador mede nele a implantação, os índices, a cércea e os afastamentos, pelos valores "
                "do plano municipal escritos nos Regulamentos do projeto.",
                "The lot in plan (as professional BIM programs' property line): a rectangle, a polygon or the terrain's outline. The "
                "Verifier measures on it the footprint, the ratios, the façade height and the setbacks, by the town "
                "plan's values written in the Project regulations."),
    "ctx.lot_shape": ("Forma", "Shape"),
    "lotshape.rect": ("Retângulo", "Rectangle"),
    "lotshape.poly": ("Polígono", "Polygon"),
    "lotshape.terrain": ("Contorno do terreno", "Terrain's outline"),
    "info.lot_shape": ("Lote: {shape}.", "Lot: {shape}."),
    "hint.lot.start": ("Lote: clique num canto (Tab: polígono, contorno do terreno).",
                       "Lot: click a corner (Tab: polygon, terrain's outline)."),
    "hint.lot.end": ("Clique no canto oposto, ou escreva as medidas («20;30») e Enter.",
                     "Click the opposite corner, or type its size («20;30») and Enter."),
    "hint.lot.poly_start": ("Lote: clique no primeiro canto.", "Lot: click the first corner."),
    "hint.lot.poly_next": ("Clique no canto seguinte (ou escreva a distância); Enter, ou um clique no primeiro, fecha. "
                           "Delete tira o último.",
                           "Click the next corner (or type the distance); Enter, or a click on the first, closes it. "
                           "Delete takes the last back."),
    "hint.lot.terrain": ("Clique: o lote passa a ser o contorno do terreno.",
                         "Click: the lot becomes the terrain's outline."),
    "hint.lot.no_terrain": ("Não há um terreno (ou há mais de um): desenhe o lote com o retângulo ou o polígono.",
                            "There is no terrain (or more than one): draw the lot as a rectangle or a polygon."),
    "err.lot_bad": ("Esse contorno não serve para lote: os lados cruzam-se ou é pequeno demais.",
                    "That outline will not do for a lot: its sides cross or it is too small."),
    "info.lot": ("Lote com {a} e {n} estremas. A frente para a via pública escolhe-se nos Regulamentos do projeto "
                 "(sem escolha: a estrema mais perto da entrada). Ctrl+Z desfaz.",
                 "Lot of {a} with {n} sides. The front to the street is chosen in the Project regulations (none "
                 "chosen: the side nearest the entrance). Ctrl+Z undoes."),
    "lot.street": ("via pública", "street"),
    "cmd.lot": ("Lote", "Lot"),
    # (0.425) the verification sheet
    "act.verify_sheet": ("Ficha de verificação…", "Verification sheet…"),
    "tip.verify_sheet": ("A ficha de verificação para o processo de licenciamento: o projeto, os regulamentos, o lote e "
                         "o plano municipal, o quadro de áreas de cada fogo e cada regra verificada com o seu "
                         "resultado e as exceções — em PDF ou numa folha de cálculo (XLSX).",
                         "The verification sheet for the permit file: the project, the regulations, the lot and the "
                         "town plan, each dwelling's table of areas and every rule checked with its result and the "
                         "exceptions — as a PDF or a spreadsheet (XLSX)."),
    "verify.panel.sheet": ("Ficha…", "Sheet…"),
    "sheet.save_title": ("Gravar a ficha de verificação", "Save the verification sheet"),
    "sheet.filter": ("PDF (*.pdf);;Folha de cálculo XLSX (*.xlsx)", "PDF (*.pdf);;XLSX spreadsheet (*.xlsx)"),
    "sheet.saved": ("Ficha de verificação gravada: {path}", "Verification sheet saved: {path}"),
    "sheet.failed": ("Não foi possível gravar a ficha: {e}", "The sheet could not be saved: {e}"),
    "sheet.none": ("Escolha primeiro os regulamentos do projeto (rodapé ▸ Regulamentos do projeto…).",
                   "Choose the project's regulations first (footer ▸ Project regulations…)."),
    "sheet.untitled": ("Projeto sem nome", "Untitled project"),
    "sheet.title": ("Ficha de verificação regulamentar", "Regulatory verification sheet"),
    "sheet.date": ("Data", "Date"),
    "sheet.country": ("País", "Country"),
    "sheet.use": ("Uso do edifício", "Building use"),
    "sheet.work": ("Tipo de obra", "Kind of work"),
    "sheet.height": ("Altura do edifício", "Building height"),
    "sheet.auto": ("automática", "automatic"),
    "sheet.laws": ("Regulamentos", "Regulations"),
    "sheet.summary": ("{e} incumprimento(s), {w} aviso(s), {x} exceção(ões), {ok} a cumprir, {u} por medir.",
                      "{e} failure(s), {w} warning(s), {x} exception(s), {ok} complying, {u} not measured."),
    "sheet.lot_title": ("Lote e plano municipal", "Lot and town plan"),
    "sheet.lot": ("Lote com {a} e {n} estremas.", "Lot of {a} with {n} sides."),
    "sheet.areas": ("Quadro de áreas", "Table of areas"),
    "sheet.useful": ("Área útil do fogo", "Dwelling's useful area"),
    "sheet.gross": ("Área bruta do fogo", "Dwelling's gross area"),
    "sheet.rules": ("Verificação regra a regra", "Rule by rule"),
    "sheet.exceptions": ("Exceções aceites", "Exceptions accepted"),
    "sheet.legend": ("✓ cumpre · ✗ não cumpre · ⚠ aviso · — por medir · ✓* exceção aceite (ver as exceções).",
                     "✓ complies · ✗ fails · ⚠ warning · — not measured · ✓* exception accepted (see the exceptions)."),
    "sheet.unconfirmed": ("¹ {n} valor(es) ainda por conferir com o texto publicado do regulamento.",
                          "¹ {n} value(s) not yet checked against the regulation's published text."),
    "sheet.col.article": ("Artigo", "Article"),
    "sheet.col.rule": ("Regra", "Rule"),
    "sheet.col.subject": ("Onde", "Where"),
    "sheet.col.asked": ("Exigido", "Required"),
    "sheet.col.has": ("Projeto", "Project"),
    "sheet.col.result": ("Resultado", "Result"),
    "sheet.col.confirmed": ("Conferido", "Checked"),
    "sheet.col.law": ("Regulamento", "Regulation"),
    "sheet.col.dwelling": ("Fogo", "Dwelling"),
    "sheet.col.room": ("Compartimento", "Room"),
    "sheet.col.use": ("Uso", "Use"),
    "sheet.col.area": ("Área", "Area"),
    "sheet.col.why": ("Justificação", "Reason"),
    "sheet.col.when": ("Data", "Date"),
    "sheet.col.what": ("O quê", "What"),
    "sheet.col.value": ("Valor", "Value"),
    "sheet.tab.summary": ("Resumo", "Summary"),
    "sheet.tab.areas": ("Quadro de áreas", "Areas"),
    "sheet.tab.rules": ("Verificação", "Verification"),
    "sheet.tab.exceptions": ("Exceções", "Exceptions"),
    # (0.426) the rules editor
    "act.rules_editor": ("Editar regulamentos…", "Edit regulations…"),
    "tip.rules_editor": ("Os regulamentos que o Verificador usa, regra a regra: os limites, a gravidade, se o valor já "
                         "foi conferido, ligar e desligar. Os do programa ficam como estão — o que se muda guarda-se "
                         "numa cópia sua. E outro país, a partir de um que já existe.",
                         "The regulations the Verifier uses, rule by rule: the limits, how serious, whether the value "
                         "was checked, on and off. The program's stay as they are — a change is kept in your own "
                         "copy. And another country, from one that is there."),
    "regs.title": ("Editor de regulamentos", "Regulations editor"),
    "regs.duplicate": ("Duplicar", "Duplicate"),
    "regs.new_country": ("Novo país…", "New country…"),
    "regs.restore": ("Repor o original", "Restore the original"),
    "regs.folder": ("Abrir a pasta", "Open the folder"),
    "regs.col.article": ("Artigo", "Article"),
    "regs.col.title": ("Regra", "Rule"),
    "regs.col.measure": ("Medida", "Measure"),
    "regs.col.limit": ("Limite", "Limit"),
    "regs.col.unit": ("Unidade", "Unit"),
    "regs.col.severity": ("Gravidade", "Severity"),
    "regs.col.confirmed": ("Conferido", "Checked"),
    "regs.col.on": ("Ativa", "On"),
    "regs.severity.error": ("Incumprimento", "Failure"),
    "regs.severity.warning": ("Aviso", "Warning"),
    "regs.severity.info": ("Nota", "Note"),
    "regs.table_limit": ("por tabela (no ficheiro)", "by a table (in the file)"),
    "regs.limit_tip": ("Um número (12,5) ou uma fórmula das medidas (max(5; altura_fachada / 2)).",
                        "A number (12.5) or a formula of the measures (max(5; altura_fachada / 2))."),
    "regs.any_country": ("Qualquer país", "Any country"),
    "regs.yours": ("seu", "yours"),
    "regs.programs": ("do programa", "the program's"),
    "regs.head": ("{short} — {title} ({whose})\n{instrument}", "{short} — {title} ({whose})\n{instrument}"),
    "regs.note": ("Os regulamentos do programa não se alteram: ao gravar, o que mudou fica numa cópia sua, que passa "
                   "a valer em vez do original («Repor o original» tira-a). Marque «Conferido» quando tiver confirmado "
                   "o valor no texto publicado — deixa de aparecer «a confirmar».",
                   "The program's regulations are never changed: on saving, what changed is kept in your own copy, "
                   "which counts instead of the original («Restore the original» takes it away). Tick «Checked» once "
                   "you have confirmed the value in the published text — «to be confirmed» goes."),
    "regs.saved": ("Gravado em {path}", "Saved in {path}"),
    "regs.ask_save": ("Gravar as alterações deste regulamento?", "Save the changes to this regulation?"),
    "regs.copy": ("cópia", "copy"),
    "regs.country_code": ("Código do país", "Country code"),
    "regs.country_name": ("Nome", "Name"),
    "regs.country_from": ("A partir de", "From"),
    "regs.country_note": ("Copia os regulamentos desse país com outro nome; todos os valores ficam «a confirmar» até "
                           "os conferir com a lei do novo país.",
                           "Copies that country's regulations under another name; every value stays «to be "
                           "confirmed» until you check it against the new country's law."),
    "sheet.others_ok": ("mais {n} que cumprem", "{n} more that comply"),
    "sheet.absent": ("{n} sem nada a medir (cumprem)", "{n} with nothing to measure (comply)"),
    "sheet.yes": ("sim", "yes"),
    "sheet.no": ("a confirmar", "to be confirmed"),
    "cmd.lot_fronts": ("Frente do lote", "Lot front"),
    "cmd.remove_lot": ("Apagar o lote", "Delete the lot"),
}
