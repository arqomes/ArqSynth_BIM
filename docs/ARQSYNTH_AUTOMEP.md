# ArqSynth Automation Engine — AutoMEP

Concepção, geração, pré-dimensionamento e compatibilização automática das instalações técnicas. Módulo do motor de
automação (`docs/ARQSYNTH_AUTOMATION_ROADMAP.md`), irmão do AutoStructure, do AutoFurnishing e do AutoFinishing.
O pedido do dono, palavra por palavra (59 secções): **`docs/ARQSYNTH_AUTOMEP_PEDIDO.md`** (2026-12-22).

**Princípio:** não desenhar cada instalação uma a uma — definir a intenção, reconhecer as necessidades do edifício e
gerar redes coerentes e coordenadas. **Os técnicos responsáveis dimensionam, verificam e aprovam.**

Estados: **Planeada** · **Em desenvolvimento** · **Implementada** (código feito, sem teste automático) · **Testada**.
Nada é dado por concluído só porque o botão existe ou porque o desenho parece certo.

---

## 1. As regras que mandam (do pedido)

- Dentro do motor de automação que existe, no grupo **AutoMEP** da aba Automação. Sem aplicação à parte, sem
  duplicar motores de geometria, de trajectos ou de conectividade.
- Algoritmos determinísticos. A IA é opcional e nunca faz um cálculo nem uma verificação. Tudo local, sem rede.
- **Nada inventado:** sem valores presumidos de pressão, tensão, caudal, autonomia, intensidade de chuva ou
  resistência de terra. Um dado em falta é dito em falta; um valor de partida do programa é dito como tal.
- As necessidades vêm dos **equipamentos que estão no projeto** e da função dos compartimentos, não do que é
  costume na tipologia.
- Uma ligação geométrica não é uma ligação funcional. Uma rede sem colisões não está, por isso, dimensionada; uma
  rede dimensionada não está, por isso, executada nem ensaiada.
- Redes gravíticas nunca sobem, e a pendente não é reduzida para resolver um conflito.
- Não furar nem alterar elementos resistentes ou arquitectura: propor e pedir decisão.
- O que o arquitecto colocou, moveu ou trancou fica.
- Cabo Verde: a regulamentação portuguesa ou europeia não é assumida como obrigatória.

## 2. O que o programa já tinha (e o AutoMEP reutiliza)

| Pedido | O que existe | Onde | Como o AutoMEP o usa |
|---|---|---|---|
| §9 Conectores | Cada louça, aparelho, unidade de climatização e ponto eléctrico traz as suas ligações (`IfcDistributionPort`: nome, sistema, sentido, posição, orientação) | `ifc/sanitary.py`, `core/appliances.py`, `ifc/equipment.py`, `ifc/electrical.py`, `ifc/terminals.py` | **São o `MEPConnector`** do pedido; não se cria outra entidade |
| §10 Sistemas | 12 sistemas com nome, cor e tipo IFC (água fria e quente, águas negras e saponáceas, pluviais, gás, refrigerante, ar) | `ifc/systems.py` | O tipo de cada rede do grafo |
| §39 Acessórios | Curvas, tês, forquilhas e reduções feitos pela geometria e ligados porta a porta; acompanham o diâmetro | `ifc/services.py` | Toda a geração passa por aqui |
| §12 Trajectos | O ramal contorna pilares e sapatas em planta (Dijkstra, ângulos rectos) | `core/routing.py`, `ifc/branches.py` | Base do motor de trajectos; alarga-se, não se faz outro |
| §14, §19 Geração | «Propor águas» de **um piso**: um tubo de queda por compartimento, água ao longo da parede, cada louça ligada | `model/water_proposal.py` | Fica como está; o AutoMEP faz o edifício inteiro (passo 2) |
| §15 Cálculo de água | Caudais, simultaneidade, diâmetros pela velocidade, perdas, pressão no aparelho mais desfavorável | `model/water_calc.py`, `core/water_supply.py` | «Pré-dimensionar» chama-o |
| §18 Água quente | Termoacumulador, esquentador, bomba de calor; capacidade; espera; aviso de retorno | `model/hot_water.py` | Idem |
| §19–20 Esgotos | Ramais, tubos de queda e colectores; inclinação e enchimento | `model/drain_calc.py` | Idem |
| §23 Pluviais | Área de cada caleira pelo telhado, chuva da região, tubos de queda | `core/rainwater.py` | Idem |
| §25–30 Eléctrica | Pontos por tipo de compartimento, circuitos, secção e disjuntor pela queda de tensão, quadro de cargas, unifilar, ficha | `model/electrical_proposal.py`, `ifc/circuits.py`, `model/electrical_sheet.py` | Idem; a distribuição pelo mobiliário é nova (passo 4) |
| §36 Incêndio | Equipamentos propostos e ficha | `model/fire_equipment.py` | Ligação futura |
| §41–42 Colisões | Instalações × estrutura, × instalações, × paredes, com estado e relatório | `model/clashes.py` | «Verificar incompatibilidades» classifica o que ele encontra |
| §44 Quantidades | Tabelas de águas, esgotos, circuitos; memória descritiva das redes | `model/schedules.py`, `model/networks_report.py` | Idem |
| §50 Folhas e desenhos | Folhas com vistas, escalas e carimbo; plantas, quadros e esquema unifilar; saída em PDF, DXF, SVG e PNG | `model/sheets.py`, `model/drawings.py`, `ui/pdf.py`, `model/dxf.py`, `model/unifilar.py` | Os desenhos das redes são mais três tipos de vista; não há outro motor de folhas (passo 10) |
| §8 Equipamentos | O AutoFurnishing põe louças, bancadas e aparelhos já com as ligações | `core/furnish` | É daí que vêm as necessidades |

**Falta de raiz:** o grafo comum das redes, a leitura das necessidades do edifício, as prumadas entre pisos, o
percurso desde a entrada da água até às louças, zonas técnicas, alternativas, estados por rede, telecomunicações,
bombagem, reservatórios, solar. (Feito até à 0.736.)

## 3. Nomes do pedido e onde ficam no programa

| Pedido (§54) | No programa | Estado |
|---|---|---|
| `MEPConnectorRegistry` | `IfcDistributionPort`, lido por `model/mep.py` | **Testada (0.722)** |
| `MEPNetworkGraph`, `MEPValidationEngine` (conectividade) | `core/mep/graph.py` | **Testada (0.722)** |
| `MEPBuildingAnalyzer` | `core/mep/needs.py`, `model/mep.py` | **Testada (0.722)** |
| `MEPClashIntegration` | `core/mep/crossings.py` sobre `model/clashes.py` | **Testada (0.722)** |
| `MEPIntentEngine` | `core/mep/context.py` (dados do local — 0.722; perfis de concepção — 0.729) | **Testada (0.729)**, sem o perfil Sustentabilidade |
| `MEPAlternativeEngine` | `core/mep/options.py`, `model/mep_options.py`, `ui/mep_options_window.py` | **Testada (0.729)**; só águas e esgotos |
| `MEPRoutingEngine` | `core/mep/routes.py` (o custo de cada metro conforme o sítio) | **Testada (0.723)** |
| `TechnicalZoneMapper` | `core/mep/zones.py`, `ifc/tech_zones.py`, `model/mep_zones.py`, `tools/tech_zone.py`, `ui/mep_zones.py` | **Testada (0.746)**; ver o que falta na §7-T |
| `GravityRoutingEngine`, `VerticalShaftOptimizer` | `core/mep/plumbing.py` (coletores e prumadas); courettes propostas em `model/mep_zones.py` (0.746) | **Testada (0.723, 0.746)** |
| `WaterSupplyEngine`, `WastewaterEngine` (geração) | `core/mep/plumbing.py`, `core/mep/entries.py`, `model/mep_water.py` | **Testada (0.723)**; o cálculo num botão é o de baixo |
| `HydraulicCalculationEngine`, `StormwaterEngine` (num só comando) | `model/mep_size.py` sobre `model/water_calc.py`, `drain_calc.py`, `hot_water.py`, `rain_calc.py`, que já existiam | **Testada (0.724)** |
| `MEPValidationEngine` (estados) | `core/mep/states.py` | **Testada (0.724)** |
| `ElectricalLayoutEngine`, `LightingLayoutEngine` | `core/mep/electrical.py`, `model/mep_electric.py` | **Testada (0.725)** |
| `MEPCenterPanel` | `model/mep_center.py`, `ui/mep_center.py` | **Testada (0.726)** |
| Atualização parcial (§43; o pedido não lhe dá nome) | `model/mep_update.py`, `model/mep_patch.py`, `ui/mep_watch.py` | **Testada (0.728)** |
| `WaterStorageEngine` (nome nosso; o pedido §16 chama-lhe assistente) | `core/mep/storage.py`, `core/mep/supply.py`, `model/mep_supply.py` | **Testada (0.730)** |
| `PumpingEngine` | `core/mep/pumping.py`, `model/mep_supply.py` | **Testada (0.730)** |
| `SanitaryVentilationEngine` | `core/mep/vents.py`, `core/mep/sewer.py`, `model/mep_sewer.py` | **Testada (0.731)**: verifica tudo, mas só gera a ventilação primária |
| `TelecomLayoutEngine` (nome nosso; o pedido §34 chama-lhe AutoTelecom) | `core/mep/telecom.py`, `model/mep_telecom.py`, `model/mep_made.py`, `ifc/telecom.py` | **Testada (0.733)**; ver o que falta na §7-J |
| `HVACLoadEngine`, `HVACLayoutEngine` (nomes nossos; o pedido §35 chama-lhe AutoHVAC) | `core/mep/sky.py`, `core/mep/loads.py`, `core/mep/hvac.py`, `model/mep_loads.py`, `model/mep_hvac.py` | **Testada (0.734)**; ver o que falta na §7-K |
| `SolarYearEngine`, `SolarLayoutEngine` (nomes nossos; o pedido §37 chama-lhe AutoSolar) | `core/mep/sky.py`, `core/mep/panels.py`, `ifc/solar.py`, `model/mep_solar.py` | **Testada (0.735)**; ver o que falta na §7-L |
| `GasSizingEngine`, `GasLayoutEngine` (nomes nossos; o pedido chama-lhe AutoGas) | `core/mep/gas.py`, `ifc/gas.py`, `model/mep_gas.py` | **Testada (0.736)**; ver o que falta na §7-M |
| Documentação das redes (§50; o pedido não lhe dá nome) | `core/mep/drawn.py`, `core/mep/scheme.py`, `model/mep_drawings.py`, `model/mep_schemes.py`, `model/mep_sheets.py` | **Testada (0.732)**: plantas, esquemas verticais e isometrias; ver o que falta na §7-I |
| `ElectricalCircuitEngine` | já existia (§2); os circuitos são formados por `core/mep/electrical.py` | Reutilizado |
| `MEPFittingGenerator` | `ifc/services.py` (já existia), `core/mep/pieces.py`, `ifc/pieces.py`, `ifc/swept_mesh.py`, `model/mep_pieces.py` | **Testada (0.739)**; ver o que falta na §7-O |
| `MEPCostIntegration` | `core/mep/budget.py`, `model/mep_budget.py`, `model/mep_budget_commands.py` | **Testada (0.744)**; ver o que falta na §7-S |
| Os outros | — | Planeados; sem botão até existirem |

## 4. Dados do local (`core/mep/context.py`)

Guardados **no projecto** (no edifício do IFC, `ArqSynth_Parametros.AutoMEP`). Todos começam **por indicar**; nenhum
é presumido. A pressão e o país são os do Verificador (um só sítio para cada dado).

| Dado | Valores | Para que serve |
|---|---|---|
| Abastecimento de água | por indicar · rede pública contínua · rede pública intermitente · reservatório próprio (autotanque, furo) | Diz se é preciso armazenar e bombar |
| Pressão na entrada (kPa) | por indicar · o valor | É a que o cálculo da água usa; sem ela o cálculo usa 300 kPa **e isso é dito** |
| Esgotos | por indicar · rede pública · sistema próprio · sistema colectivo privado (0.731) · existente | Para onde vão, o que se desenha depois da última caixa e o que falta saber |
| Distância da última caixa (0.731) | por indicar · 0,5 a 300 m da parede | Sem ela, junto ao limite do lote ou a 1 m da parede |
| Profundidade da rede (0.731) | por indicar · 0,2 a 8 m abaixo do piso térreo | Diz se os esgotos lá chegam por gravidade. Sem ela a rede fica com verificações pendentes |
| Cobertura visitável (0.731) | por indicar · sim · não | A altura a que as prumadas abrem. Por indicar, uma cobertura plana conta como terraço |
| Alimentação eléctrica | por indicar · monofásica · trifásica | Dito em falta |
| Ocupantes | por indicar · número | Água quente, reservatório |
| Dias de autonomia (0.730) | por indicar · até 60 | Volume do reservatório. Sem ele não há volume |
| Litros por pessoa e dia (0.730) | por indicar · 20 a 500 | Idem. Sem ele contam 125, **e isso é dito** |
| Reserva específica, margem para crescer (0.730) | por indicar · litros · % | Somam-se ao volume. A água para incêndio é o técnico de segurança que a diz |
| Horas para encher (0.730) | por indicar · até 24 | Caudal da rede que enche o reservatório. Sem ele contam 8, ou 2 quando é uma bomba que o enche |
| Exposição marítima | por indicar · sim · não | Aviso de corrosão |
| Intensidade da chuva (0.724) | por indicar · 10 a 1000 mm/h, dos 5 minutos mais fortes | Caleiras e tubos de queda. Sem ela vale a da região escolhida no Verificador; sem nenhuma das duas, não se verificam. Só é pedida se houver caleiras |
| Temperatura exterior de verão (0.734) | por indicar · 15 a 55 °C | Carga de arrefecimento. Sem ela não há carga |
| Humidade de verão (0.734) | por indicar · 10 a 100 % | Humidade do ar novo. Sem ela não é contada, **e isso é dito** |
| Temperatura exterior de inverno (0.734) | por indicar · −40 a 24 °C | Carga de aquecimento. Sem ela só há a de arrefecimento |
| Estores e portadas com sol (0.734) | por indicar (abertos) · abertos · fechados | O factor solar com que as janelas entram na carga |
| Electricidade por ano (0.735) | por indicar · 50 a 50 000 000 kWh | Quantos painéis são precisos. Sem ela não há número |
| Sol por ano (0.735) | por indicar · 600 a 2800 kWh/m² no plano horizontal | A produção. Conferido com a latitude |
| A rede aceita a energia a mais (0.735) | por indicar · sim · não | Só o que se diz do que sobra. Por indicar é dito como em falta |
| Como chega o gás (0.736) | por indicar · garrafas · depósito no terreno · rede da rua | Sem isto não há rede de gás |
| Tipo de gás (0.736) | por indicar · butano · propano · natural | O poder calorífico e a densidade. Sem ele não há diâmetros |
| Pressão do gás (0.736) | por indicar · 10 a 4000 mbar, depois do redutor | A fórmula e os limites. Sem ela não há diâmetros |
| Lado por onde o gás entra (0.736) | por indicar · cima · baixo · esquerda · direita da planta | Onde ficam as garrafas ou a caixa. Por indicar, o programa escolhe e di-lo |
| Destino, lado e profundidade da água da chuva (0.742) | por indicar · rede pública, valeta, terreno do lote ou rede existente · os lados · 0,05 a 8 m | Sem destino, os tubos de queda param no chão |
| Jardim, tipo de jardim, pavimentos a lavar (0.743) | por indicar · m² · canteiros ou relvado | Volume do reservatório da água da chuva. Sem nada disto não há reservatório |
| Chuva por ano, dias sem chuva, volume (0.743) | por indicar · 10 a 12 000 mm · até 180 · 1000 a 100 000 l | O que a cobertura dá; sem dias contam 30, **e isso é dito** |
| Lado por onde a água entra (0.723) | por indicar · cima · baixo · esquerda · direita da planta | Onde começa a rede de água |
| Lado por onde os esgotos saem (0.723) | por indicar · os mesmos | Onde acabam os coletores |

## 5. Necessidades (`core/mep/needs.py`)

- **Água, esgoto e gás:** as ligações dos equipamentos que estão em cada compartimento, ligadas ou por ligar. Um
  compartimento sem equipamentos não recebe redes.
- **Electricidade:** aparelhos com potência e se já estão num circuito; tomadas e luzes existentes.
- **Iluminação:** compartimento interior sem nenhuma luz.
- **Ventilação:** instalação sanitária ou cozinha sem janela — «a estudar», não é um cálculo.
- **O que falta para saber:** instalação sanitária sem louças, cozinha sem lava-loiça, lavandaria sem máquinas,
  equipamento sem ligações definidas (de outro programa), água quente pedida sem aparelho que a produza.

## 6. Grafo das redes e conectividade (`core/mep/graph.py`)

Nós: tubos, condutas, acessórios, equipamentos. Arestas: ligações porta a porta (`IfcRelConnectsPorts`). Uma rede é o
que está ligado sem atravessar um equipamento (a água que entra num termoacumulador é uma rede; a que sai, outra).

| O que encontra | Nível |
|---|---|
| Água potável ligada a esgoto ou pluviais | Erro |
| Água fria e quente ligadas sem aparelho entre elas | Erro |
| Outros sistemas diferentes na mesma rede (gás com água, ar com tubos) | Erro |
| Ligação de um equipamento a uma rede de outro sistema | Erro |
| Esgoto que sobe no sentido da descarga | Erro |
| Anel numa rede de esgotos | Erro |
| Dois tubos do mesmo sistema um sobre o outro | Erro |
| Pontas que se tocam mas não estão ligadas | Aviso |
| Equipamento com uma ligação por ligar | Aviso |
| Rede sem nenhum equipamento | Aviso |
| Rede de esgoto sem descarga; rede de água sem entrada | Aviso |
| Pontas abertas que não são a entrada nem a descarga | Nota |
| Anel numa rede de água | Nota (é admissível; o cálculo não o faz) |
| Tubo sem sistema | Nota |

Águas negras com águas saponáceas na mesma rede é admitido (o programa liga umas às outras). A ponta livre mais alta
de um tubo de queda é a ventilação, a mais baixa a descarga; numa rede de água, a entrada é a que o cálculo usa.

## 7. Incompatibilidades (`core/mep/crossings.py`)

Lê as colisões do detector que já existia e diz **o que cada uma pede**:

| Elemento atravessado | O que é dito | Nível |
|---|---|---|
| Laje, por um tubo vertical | Passagem: precisa de abertura ou manga | Nota |
| Laje, por um tubo que corre dentro dela | Tubo dentro da laje: decidir com o engenheiro | Aviso |
| Viga ou pilar | Não se fura sem o engenheiro: desviar | Erro |
| Fundação | Passagem a prever com o engenheiro | Aviso |
| Parede resistente | Passagem a verificar com o engenheiro | Aviso (só se pedir as paredes) |
| Divisória | Roço ou passagem | Nota (só se pedir as paredes) |
| Outra instalação | Colisão entre redes | Erro |

Nada é furado, desviado nem alterado.

## 7-A. Geração das redes de água e esgotos (0.723)

`core/mep/routes.py` (trajectos), `core/mep/plumbing.py` (traçado), `core/mep/entries.py` (entrada e saída),
`model/mep_water.py` (o projecto lido e os tubos feitos com os serviços que já existiam). Tudo determinístico: o mesmo
edifício dá a mesma rede, mesmo desenhado de novo. Os valores estão em `docs/VALORES-A-CONFIRMAR.md` §21.

**Trajecto.** Grelha de linhas à esquadria do edifício (tirada dos obstáculos, dos corredores e das pontas dos tubos) e
o caminho mais barato (Dijkstra com distância restante). Custo de um caminho:

> comprimento + 1,0 m por curva + Σ (metros dentro de cada zona × preço da zona) + 6,0 m por cruzamento com outro tubo à
> mesma altura

| Zona | Preço por metro |
|---|---|
| Corredor, entrada, instalação sanitária, cozinha e outras zonas de serviço | 0 |
| Quarto, sala e outras zonas de estar | + 1,0 |
| Meio de um compartimento que não é de serviço (a mais de 35 cm das paredes) | + 0,6 |
| Fora do edifício | + 3,0 |
| Divisória | + 4,0 |
| Escada | + 6,0 |
| Debaixo de uma viga | + 10,0 |
| Parede resistente | + 14,0 |
| Pilar, prumada de esgoto; para a água quente, a subida da fria | proibido |

**Prumadas.** Do piso mais alto para o mais baixo. Um compartimento com esgotos usa a prumada que já desce nele ou atrás
da sua parede; só faz outra quando essa ficaria mais de 2 m mais perto. Conta contra uma prumada que os ramais saiam da
parede das louças e atravessem o compartimento. Um ramal que passe pelo vão de uma
porta conta como mais 8 m: havendo outro canto, a prumada fica do outro lado. O canto escolhido evita portas, janelas, vigas, sapatas e o meio dos ambientes por onde passa, para
baixo e para cima até à cobertura.

**Coletores.** Árvore enterrada a partir da saída, a prumada mais próxima primeiro. As cotas são calculadas a partir da
prumada que precisa de mais queda, com 2 % em todos os troços; a pendente nunca é reduzida. O que recebe uma sanita
passa a águas negras daí para jusante.

**Mudar de direcção nos esgotos** (0.737). Nenhum tubo de esgoto ou de pluviais vira com uma curva de 90°. Uma mudança de direcção de mais de 60° é feita
com duas curvas, cada uma com metade do ângulo (45° + 45°), e um troço direito entre elas (`ifc/services.join_run`).

| Tubo que vira 90° | Raio de cada curva | Troço direito | Quanto tira a cada tubo, a partir do canto |
|---|---|---|---|
| Com espaço | 1 diâmetro | 1,5 diâmetros | Ø50: 10,3 cm · Ø100: 20,6 cm |
| Apertado | até 0,52 diâmetros | até 2 cm | Ø50: 4,0 cm · Ø100: 6,6 cm |

> o que tira = troço / (2 · cos(ângulo/2)) + raio · tan(ângulo/4) · (1 + 1 / cos(ângulo/2))

- O troço entre as duas curvas é um tubo como os outros nas quantidades. No cálculo, nas pendentes e nos desenhos faz parte da curva: não é verificado como ramal, não leva
  diâmetro escrito, e toma a medida do tubo para onde a água segue.
- **Sanita junto à prumada:** o ramal sai para a parede, segue ao longo dela e entra na prumada a 45°. A entrada desce os milímetros precisos para manter 2 %.
- **Queda pequena** (menos do que duas curvas duplas pedem, 10 a 15 cm): a entrada na prumada desce o que falta; se não puder, o ramal desce inclinado para o lado aonde vai.
- **Junto a sapatas, pilares e poços:** a curva dupla corta o canto do caminho, por isso o tubo passa mais longe (17 cm em vez de 10, em Ø100), ou a curva é feita mais pequena.
- **Sem espaço nenhum** fica uma curva só. Uma curva de esgoto de mais de 70° é dita nas notas do estado da rede.
- Os tês onde um ramal entra na prumada, e onde dois coletores se juntam, continuam direitos.

**Água.** Um tubo ao longo da parede das louças de cada compartimento; as subidas ficam na ponta desse tubo mais afastada
da prumada de esgoto. A água quente parte do aparelho mais próximo que a produz.

**Água produzida ou recebida num piso do meio** (0.747). Quando o termoacumulador, ou a entrada da água, fica num piso com compartimentos a servir por cima e por baixo, a rede sobe e desce **no mesmo
sítio**: um só tubo vertical na ponta do tubo daquele piso, com um tê onde os dois se encontram (`ifc/services.fork`). O tubo do piso entra pelo lado do tê; a água sai para cima e para baixo.

- Antes havia dois tubos verticais, um em cada ponta do mesmo tubo, e o tubo principal tinha de dar a volta para chegar às duas: era aí que se cruzava consigo próprio.
- Se a água entra no edifício mesmo junto de uma coluna que sobe, a entrada continua por aí acima, e o que desce parte da outra ponta.
- Se não houver espaço para o tê, o tubo que sobe leva uma curva e o que desce fica por ligar, e é dito.
- Ao atualizar, o tê aparece e desaparece com os compartimentos: tirar as louças de um piso deixa uma curva, ou o tubo a direito, e os outros tubos ficam os mesmos.

**De onde um tubo pode sair** (0.747). Um tubo principal não sai do tubo de um compartimento em cima da ligação de uma louça, nem onde a água quente dessa louça desce: 16,5 cm de uma ligação da mesma água (13 cm até à 0.748), 5 cm
da descida da água quente. Um lugar desses conta como mais 3 m de tubo: havendo outro, o tubo sai desse.

**De um compartimento para o do lado** (0.748). O tubo continua a direito da ponta livre do outro, sem peça nenhuma entre os dois. Também pode virar logo nessa ponta, com uma curva. Só sai por um tê quando isso é
melhor.

- Do tubo onde a água quente começa, o do termoacumulador, continua-se para os dois lados: da ponta e do princípio.
- Se uma coluna sobe (ou desce) da ponta, o tubo passa por ela 20 cm e continua; a coluna passa a sair dele por um tê. Se nesse sítio a coluna sobe **e** desce, já lá está um tê: ninguém continua dali, e o tubo
  do compartimento do lado sai por um tê, como antes.
- O tubo só deixa a linha para contornar o que está à frente, como um tubo de queda. De dois caminhos iguais fica o que se mantém mais tempo na linha: contorna o obstáculo junto dele e volta.
- O preço conta a curva da chegada, quando o tubo vira para entrar na linha do compartimento. Continuar a direito custa só o comprimento.
- Quando a água entra a menos de 12 cm da linha do primeiro tubo, a entrada acaba nessa linha, e o tubo fica paralelo à parede. Antes ia enviesado de um lado ao outro do compartimento.
- Ao atualizar por partes, um tubo que fica e que tinha sido cortado na última louça recebe a ponta de volta, dos dois lados.

**Nada passa por nada** (0.749). São quatro cuidados, por esta ordem:

1. **Os ramais de uma louça** (`core/branch_clear.py`, usado por `ifc/branches.py`). O ramal sai do tubo por cima da entrada de água. Quando isso o faria passar por outro tubo, o da água fria e o da quente são escolhidos
   **em conjunto**: até 40 cm para cada lado, de centímetro a centímetro, o par mais perto que deixa 4 cm livres; não havendo, 1,2 cm. Quando não há cruzamento, nada muda. O esgoto da louça é ligado antes da água.
   Se o esgoto, a direito para a prumada, passasse pelas torneiras da própria louça, desce primeiro na parede e passa por baixo.
2. **Os tubos verticais** (`plumbing._place`, `_trouble`). Cada lugar possível é avaliado em todos os pisos que o tubo percorre: o meio do tubo de um compartimento, os ramais de esgoto, outro tubo vertical, as torneiras
   (9 cm para cada lado) e os tubos da outra água. Fica o lugar do costume quando não tem nenhum problema. Senão, o mais barato dos que têm menos, na linha de um dos tubos ou até 40 cm além da ponta dele. O tubo do piso cresce até lá,
   ou o vertical sai dele por um tê.
3. **O tubo de cada compartimento** chega ao canto quando é aí que uma louça com as duas águas toma a que lhe fica mais longe (`past_the_taps`): 16,5 cm além da torneira, ou até 7 cm da parede, e só se não houver lá um
   tubo de queda. Num compartimento com uma só louça junto ao canto, o tubo cresce para o outro lado até ter 60 cm.
4. **Conferir e repetir** (`clashes`, `layout`). O traçado inteiro é conferido. Se um tubo atravessa outro, o que o causou é posto noutro lugar, ou a água entra por outro sítio do mesmo lado (até 6 lugares). São 10 tentativas no máximo e
   fica a melhor: primeiro a que liga mais compartimentos, depois a que tem menos cruzamentos. Os esgotos são traçados uma só vez.

As louças são ligadas pela posição, não pela identificação interna: a mesma casa dá sempre a mesma rede. Em cada compartimento vai primeiro o que aquece a água, depois a louça mais longe da prumada. Quando a prumada está ocupada à altura
certa, o esgoto entra mais abaixo, até 80 cm; num piso alto isso pode ficar por baixo da laje, como já fica o esgoto de um duche.

Ensaio com casas ao acaso, de 1 a 3 pisos, louças diferentes em cada um e o prédio a 0°, 30° ou 90°: 103 casas novas deram 1 com defeito; na 0.748, 52 em 101 (as mesmas).

**Entrada e saída.** O arquitecto diz o lado; o programa propõe o ponto nesse lado mais perto do que vai servir, junto a
um canto e nunca numa porta ou janela, e diz que é uma proposta a confirmar com a entidade gestora.

**Refazer.** Cada tubo leva a marca do programa e o seu eixo de origem. Uma rede trancada, com um tubo movido ou com um
tubo do arquitecto ligado fica inteira; o que falta continua a partir dela quando há um tubo à altura corrente. Um tubo do
arquitecto nunca é marcado nem tirado. Sem nada de novo, nada é alterado.

## 7-B. Pré-dimensionamento e estados das redes (0.724)

`doc.mep.size` («Pré-dimensionar redes») e `doc.mep.state` («Estado das redes», só leitura). Não há cálculo novo: os
diâmetros vêm dos mesmos cálculos dos botões «Dimensionar águas» e «Dimensionar esgotos». Os valores e as fórmulas estão
em `docs/VALORES-A-CONFIRMAR.md` e saem escritos na memória descritiva das redes.

**O que o pedido manda dizer de cada cálculo (§15)**

| | Água fria e quente | Esgotos | Aparelho de água quente | Caleiras |
|---|---|---|---|---|
| Dados de entrada | Louças ligadas e o seu caudal; comprimentos e alturas do modelo; pressão à entrada, se indicada | Louças ligadas e o seu caudal; pendentes do modelo | Pessoas (as indicadas; se não, as da convenção pelo número de quartos); caudal da rede quente | Área das águas da cobertura; chuva indicada ou da região |
| Método | Caudal de cálculo por simultaneidade; velocidade até 2,0 m/s; perdas pela fórmula de Flamant com mais 20 % para acessórios | Caudal de cálculo, enchimento e pendente; nunca mais fino do que o que nele descarrega | Consumo diário (acumulação) ou caudal instantâneo | Caudal = intensidade × área; capacidade pela EN 12056-3 |
| Resultados | Diâmetro, velocidade, perda, pressão em cada equipamento | Diâmetro, enchimento, prumadas | Capacidade pedida e a que tem | Capacidade e número de tubos de queda |
| Unidades | mm, m/s, kPa | mm, % | l ou l/min | l/s, mm/h |
| Limitações | Sem anéis; sem contador, válvulas nem perda no aparelho | Sem ventilação secundária | — | — |

**A pressão indicada engrossa os tubos.** Primeiro, o diâmetro mais pequeno que cumpre a velocidade. Depois, se a pressão
à entrada foi indicada e um equipamento fica com menos de 50 kPa:

1. escolhe o equipamento a que mais falta;
2. no caminho até ele, engrossa uma medida o tubo que mais pressão gasta por metro (e antes dele o que o alimenta: nenhum
   tubo fica mais fino do que o seguinte);
3. repete até todos terem 50 kPa.

Nenhum tubo cresce mais de duas medidas. Um equipamento que nem assim fosse servido não engrossa nada: é dito que é caso de
estudar bombagem. Se os tubos que já lá estão servem e não gastam mais de 2 % de tubo a mais, ficam: repetir não muda nada.
Sem a pressão indicada, o resultado diz a que seria precisa à entrada.

**O que fica como está.** Todos os tubos de uma rede trancada. Os que o arquitecto desenhou, a não ser que ligue «Incluir os
meus tubos». O cálculo conta-os com o diâmetro que têm, e diz quantos seriam diferentes.

**Um diâmetro mudado à mão num tubo automático** volta a ser calculado na vez seguinte. Para o manter, tranque a rede.

**Estados (§52).** São três coisas separadas, porque nenhuma prova as outras. Nada disto é guardado: é lido do modelo de cada
vez, para que uma parede ou uma louça mudada nunca deixe para trás um «dimensionada» que já não é verdade.

| Coisa | Estados |
|---|---|
| Traçado | proposto pelo programa · com tubos do arquitecto · desenhado pelo arquitecto (e se está trancado) |
| Ligações | sem erros nem avisos · com N erros e avisos |
| Cálculo | sem cálculo (e porquê) · por dimensionar · com problemas que o diâmetro não resolve · diâmetros calculados com verificações pendentes (e o que falta) · pré-dimensionada |

Uma rede só é dada como «pré-dimensionada» quando nada do que precisa está por indicar:

| Rede | Precisa de |
|---|---|
| Água fria | pressão à entrada; por onde a água entra |
| Água quente | pressão à entrada; aparelho que a aqueça |
| Esgotos | para onde vão no fim da prumada |
| Caleiras | chuva do local ou região |

A aprovação não é um estado do programa: cabe ao técnico responsável, e isso é dito em todos os resultados.

**Curvas.** Um tubo mais grosso do que a curva onde chega obriga a refazê-la com raio de um diâmetro; os dois tubos ficam um
pouco mais curtos, no mesmo eixo. Se não houver espaço, a curva fica como estava e é dita entre os problemas da rede. (0.737) Numa curva dupla
são refeitas as duas curvas e o troço entre elas, no mesmo canto.

## 7-C. Eletricidade e iluminação (0.725)

`doc.mep.electric.generate` («Gerar eletricidade e luz», com ensaio) e `doc.mep.electric.state` («Estado da eletricidade», só
leitura). Os pontos, os circuitos e os tubos são os que o programa já tinha (`ifc/electrical.py`, `circuits.py`,
`conduits.py`). Os valores estão em `docs/VALORES-A-CONFIRMAR.md` §23.

**O que lê.** Cada ambiente com as suas paredes, portas (e para que lado abrem), janelas, móveis, louças e aparelhos; o que pende
do teto; os pontos que já lá estão. A que habitação pertence cada ambiente vem do Verificador: uma habitação tem cozinha; com
uma só, a casa é toda dela; com várias, o resto são partes comuns; sem nenhuma, conta cada piso.

**Onde ficam os pontos**

| Ponto | Regra |
|---|---|
| Tomadas do mobiliário | dos dois lados da cama; sobre a secretária e atrás da televisão (dupla, e uma de dados); ao lado do sofá |
| Tomadas de água perto | uma junto ao lavatório, fora da zona da banheira e do duche; as de bancada longe do lava-loiça e da placa |
| Tomadas das paredes | uma junto à porta; depois a que mais falta faz, até nenhum ponto da parede ficar longe de uma |
| Interruptores | do lado do puxador da porta por onde se entra, dobrando o canto se for preciso; dois comutadores quando há outra porta afastada |
| Luzes | grelha igual, alinhada com o ambiente, desviada até 1 m do que pende do teto; à face do teto falso, ou sob a laje |
| Quadro | junto à entrada da habitação, em parede com 60 cm livres; nunca em instalação sanitária nem em escada |

Um ponto nunca fica onde não há parede, atrás de um móvel alto, atrás de uma folha de porta aberta (interruptores), num vão ou na
zona da banheira e do duche. Quando não há lugar, não se força: diz-se qual falta e onde.

**Que luzes comanda cada interruptor** fica escrito no próprio interruptor (propriedade «Comanda»), separado do caminho dos cabos.

**Circuitos.** Um para cada aparelho de 1500 W ou mais e para o que aquece água; depois a cozinha, as tomadas, a iluminação e a
emergência. Juntam-se ambientes vizinhos do mesmo piso, sem partir um ambiente se couber, até ao número de pontos e à potência
que o circuito aguenta. Os aparelhos ligam directamente, sem tomada própria.

**O que se diz de cada cálculo (§15)**

| | Circuitos | Iluminância |
|---|---|---|
| Dados de entrada | Potência de cada ponto e aparelho; comprimento dos tubos, ou o previsto | Área; fluxo das luminárias, se indicado |
| Método | Corrente = potência ÷ 230 V; disjuntor pelo tipo; secção pelo disjuntor e pela queda de tensão | Método do fluxo simplificado: fluxo × 0,50 × 0,80 ÷ área |
| Resultados | Corrente, disjuntor, secção, queda de tensão | Iluminância média |
| Unidades | W, A, mm², % | lux |
| Limitações | Monofásico; potências somadas, sem simultaneidade | Não vê sombras, reflexos nem uniformidade |
| Verificações pendentes | Curto-circuito e poder de corte; cabos agrupados e temperatura; diferenciais e coordenação; terra | Simulação com a luminária escolhida |

**Refazer.** Cada ponto e cada circuito guarda como foi feito. Numa nova geração, só se troca o que está igual a isso. O que foi
movido, trancado ou alterado fica e conta. Um ponto apagado é lembrado e não volta; se apagar todos, começa-se de novo. Pode
gerar só tomadas ou só luzes sem tocar nas outras.

**O estado nunca é «dimensionada».** Diz-se sempre o que falta verificar e que a aprovação cabe ao técnico responsável. Não há
valor presumido de resistência de terra.

## 7-D. Centro MEP (0.726)

Um painel no fundo da janela, ao lado do Verificador, com tudo o que as instalações são. Abre-se na aba Automação: escolhe-se
uma automação do grupo AutoMEP e carrega-se em «Abrir o Centro MEP». Não calcula nada de seu e não altera o projecto: lê as
ligações (`model/mep.py`), os estados (`model/mep_size.py`), os circuitos (`model/mep_electric.py`) e as colisões
(`model/clashes.py`).

| O que o pedido §53 quer ver | Onde está |
|---|---|
| Redes existentes, trajectos gerados, comprimentos | Secção «Redes»: cada rede com o traçado, as ligações, os diâmetros e as peças |
| Equipamentos ligados e por ligar | O número em cada rede; secção «Por ligar», com o que falta a cada um |
| Quadros e circuitos | Secção «Quadros e circuitos» |
| Conflitos | Secção «Conflitos», pelo que cada um pede |
| Verificações pendentes | Secção própria: dados por indicar, o que o programa não calcula, paredes por comparar |
| Resultados de cálculo | Linhas de cada rede e de cada circuito; mapas na vista |
| Custos | Quantos artigos estão sem preço (0.744, §7-S); sem nenhum preço, é dito como pendente |
| Estado de desenvolvimento | Coluna «Estado», nunca «aprovado» |

**Ver por** redes e circuitos, disciplina, tipo de rede, piso, compartimento, circuito, diâmetro, material ou estado. Um
elemento que serve dois sistemas aparece nos dois.

**Na vista.** Um clique numa linha escolhe os seus elementos; dois cliques levam lá (numa planta, muda de piso se for preciso).
«Isolar», «Ocultar» e «Transparente» actuam sobre o que está escolhido. Sem nada escolhido, «Transparente» deixa ver as
instalações através do edifício. «Mostrar tudo» desfaz os três. Fechar o painel também.

**Mapas** (caixa «Na vista»): estado do cálculo, o que está ligado a quê, por ligar, sentido da água, caudais, pressões,
pendentes, quedas de tensão, cargas, conflitos.

| Mapa | De onde vem | Quando não aparece |
|---|---|---|
| Sentido da água, caudais | `water_calc`, `drain_calc` | Rede que não se consegue seguir: é dito quantas |
| Pressões | `water_calc.pressures` | Sem a pressão à entrada, ou com a rede por dimensionar |
| Pendentes | `drain_calc` (troços deitados) | Sem esgotos |
| Quedas de tensão | `mep_electric.report` | Sem a alimentação eléctrica indicada |
| Cargas | Potências dos circuitos, sem simultaneidade | Sem circuitos |
| Conflitos | `model/clashes.py` | Nunca diz «sem conflitos» sobre as paredes, que não foram comparadas |

Num mapa que não pode aparecer, o painel diz porquê e a vista fica como estava. Os números escrevem-se só onde cabem. Nos
cortes e alçados há só as cores: as linhas ver-se-iam através das paredes. Só têm marcas os elementos que a vista mostra.

**Actualizar.** Depois de uma alteração, o painel volta a ler o projecto se a última leitura demorou menos de 1,2 s. Num projecto
maior, retira o mapa e pede para carregar em «Atualizar».

O comando `doc.mep.overview` dá a mesma lista por texto.

## 7-E. Atualizar só o que mudou (0.728)

`doc.mep.update` («Atualizar instalações», com ensaio). Só olha para o que o programa gerou neste projecto. Nunca corre sozinho: o
arquitecto manda, pela automação, pelo aviso na vista ou pelo botão do Centro MEP. Desde a 0.752, mover uma louça já leva os tubos dela (§7-V); isto é para o que não pôde acompanhar e para as outras mudanças.

**Como sabe o que mudou.** Volta a fazer o plano com o edifício como está e compara-o com o que lá está, unidade a unidade: uma
prumada, o tubo de um compartimento, o ramal de uma louça, uma tomada, um circuito. O que é igual fica: o mesmo elemento, o mesmo
diâmetro, o que lá foi escrito. O que já não consta do plano sai; o que falta é feito e ligado ao que ficou.

| Rede | O que é refeito |
|---|---|
| Gerada e intacta | Só as unidades que mudaram |
| Com um tubo mudado ou acrescentado à mão | Só o ramal da louça que saiu do sítio, até ao mesmo tubo e com o diâmetro que tinha |
| Ramal desenhado pelo arquitecto | Nada, e é dito. Com «Incluir os meus ramais», como a anterior |
| Trancada | Nada, e é dito |

**Se não couber.** Quando as peças novas não encaixam nas que ficaram, a rede é refeita inteira, como até à 0.727. O ramal de uma louça
que não caiba fica como estava, e a louça é dita. Tudo num só passo de desfazer.

**Um piso que sobe ou desce** leva os seus tubos e pontos consigo: não contam como mudados à mão. Refazem-se as prumadas e as subidas.

**O pedido §43, ponto por ponto**

| Mudou | O pedido | Onde está |
|---|---|---|
| Uma louça | Conector, abastecimento, descarga, pendente | O ramal é refeito com a pendente da geração |
| | Incompatibilidades, cálculos | «Pré-dimensionar no fim» e «Ver cruzamentos no fim», ligados de origem |
| | Quantidades | As tabelas lêem o modelo: mudam sozinhas |
| Uma parede | Equipamentos, tomadas e interruptores | Os pontos do programa vão para a parede nova. As louças e os pontos do arquitecto não andam: são ditos |
| | Elementos bloqueados | Ficam |
| A altura de um piso | Prumadas, pendentes, comprimentos, pressões | Prumadas refeitas; o resto no cálculo do fim |
| Um aparelho eléctrico | Potência, circuito | O circuito fica; o disjuntor e a secção são calculados outra vez se a corrente ou o comprimento mudaram. São ditos |
| | Orçamento | Refaz-se sozinho: é uma leitura do modelo (0.744, §7-S) |

**Uma louça fora do sítio** (mais de 1 cm entre a sua ligação e o tubo) conta como por ligar: na conectividade é um erro, a
rede fica «sem cálculo» com a razão escrita, e o Centro MEP mostra-a. O aviso na vista só olha para as peças que
acabaram de mudar, e não repete uma peça já dita.

**Dois ambientes no mesmo espaço** (sem parede entre eles) são tratados como um só na electricidade, e são ditos.

**O que fica não mexe no resto** (0.736). Vale para pontos eléctricos, telecomunicações, climatização, energia solar e gás. Uma peça da automação que o arquitecto trancou ou moveu
conta como uma das que o programa ali poria: toma o lugar mais próximo e as outras não saem do sítio. O lugar de uma peça apagada fica vazio e reservado, para nenhuma outra o tomar. Uma peça que ele próprio desenhou é outra coisa: na iluminação, um ambiente com
uma luz sua fica como ele o quis. Há uma excepção: uma tomada das que se repartem ao longo das paredes, deslocada para outro ponto da parede, faz repartir as outras a partir dela,
porque a regra é a distância máxima entre duas. As garrafas de gás apagadas
voltam, noutro lugar, porque sem elas não há rede. Ensaiado trancando, subindo e apagando cada peça, uma a uma, e gerando outra vez.

## 7-F. Perfis de concepção e alternativas (0.729)

`doc.mep.alternatives` («Comparar alternativas das redes», só leitura) e a escolha «Prioridade» de «Gerar águas e esgotos».
Aplica-se às águas e aos esgotos; a electricidade não tem alternativas.

**O que pode mudar num traçado.** Só o que muda mesmo as redes, e só o que o programa já sabe fazer:

| Escolha | Valores |
|---|---|
| Prumadas | partilhadas por ambientes vizinhos (habitual) · uma por cada coluna de ambientes |
| Caminho da água | pelos corredores e paredes (habitual) · o mais curto · poucas paredes · longe de quartos e salas |
| Velocidade para que a água é calculada | 2,0 m/s (a da regra) · 1,5 m/s (menos ruído e menos perda de pressão, tubos mais grossos) |

**Como se compara**

1. Todos os traçados possíveis (até 8) são feitos no papel, a partir de uma só leitura do edifício, e medidos.
2. **Primeiro as restrições, depois as preferências.** É posto de lado o traçado que deixa por servir uma louça que outro serve,
   ou que atravessa mais paredes resistentes do que o habitual. Quantos foram, é dito.
3. Dos que ficam, marcam-se os que nenhum outro bate em tudo (fronteira de Pareto).
4. Cada prioridade escolhe o traçado que lhe custa menos, em metros de tubo: cada coisa vale tantos metros (tabela abaixo). Em
   empate, o mais parecido com o habitual.
5. Os escolhidos são feitos com tubos, calculados e medidos num ensaio que se desfaz. A vista não chega a desenhá-los.

| Metros de tubo que vale | Economia | Equilibrada | Fácil de executar | Fácil de manter | Elevado desempenho |
|---|---|---|---|---|---|
| 1 m de tubo | 1 | 1 | 0,4 | 0,2 | 0,2 |
| Uma curva ou um tê | 0,5 | 0,5 | 1,5 | 1 | 0,5 |
| Atravessar uma parede | 0,5 | 1 | 3 | 0,5 | 0,2 |
| Atravessar uma parede resistente | 6 | 8 | 15 | 6 | 6 |
| Atravessar uma laje | 1 | 1,5 | 3 | 0,5 | 0,2 |
| 1 m por cima de um quarto ou sala | — | 1 | — | 3 | 2 |
| Uma prumada dentro de um quarto ou sala | — | 3 | — | 6 | 6 |
| 1 m entre o aparelho de água quente e a louça mais distante | — | 0,25 | — | — | 2 |
| Velocidade da água | 2,0 m/s | 2,0 m/s | 2,0 m/s | 2,0 m/s | 1,5 m/s |

São preferências do programa, não preços (A74). «A minha prioridade» junta quatro, de 0 a 10 cada: menos tubo, menos furos, fora
dos quartos, água quente depressa. Só escolhe entre traçados já estudados, e por isso responde logo.

**O que se mostra de cada uma (§46)**

| O pedido | Onde está |
|---|---|
| Modelo tridimensional | Um desenho por alternativa, com os tubos na cor do sistema; rodam todos juntos |
| Comprimentos, acessórios | Por sistema e por diâmetro; curvas e tês; prumadas |
| Equipamentos | Os mesmos em todas: é dito |
| Quantidades | Os comprimentos por diâmetro e as peças. Depois de aplicada, as tabelas do projecto |
| Custos | Mostrados quando todos os tubos têm preço (0.744, §7-S); não entram na recomendação. Sem preços, **por avaliar** |
| Espaço ocupado | Metros por cima de quartos e salas; prumadas |
| Conflitos | Vigas, pilares, tubos dentro da laje, outros tubos; círculo vermelho no desenho. Paredes e lajes atravessadas à parte |
| Verificações realizadas e pendentes | O estado do cálculo de cada rede, com o que falta indicar |
| Vantagens e desvantagens | Só onde a diferença entre elas se nota, com o seu número e o da melhor ou pior |
| Guardar sem modificar o modelo | «Guardar…»: o traçado e os números, com um nome, no edifício do IFC (até 12). Diz se ainda vale ou se o projecto mudou |
| Aceitar uma rede completa ou componentes | «Aplicar a»: águas e esgotos, só as águas ou só os esgotos |

**Critérios do §45 sem classificação**, por falta de dados, e é dito na janela: custo, consumo energético, durabilidade e
disponibilidade de materiais. «Complexidade» e «facilidade de execução» são medidas pelos furos e pelas curvas; «facilidade de
manutenção», pelo tubo fora de quartos e salas. **A simplicidade não substitui a fiscalização nem os ensaios:** é dito junto dessa
alternativa.

**O que nenhuma prioridade muda:** a pendente, os diâmetros mínimos, os 2,0 m/s de limite, contornar vigas e pilares, e as paredes
resistentes. Uma rede trancada ou alterada à mão fica como está em todas, e é dito.

**Os lados da entrada e da saída** podem ser ditos na própria comparação, sem mudar o projecto; ficam nele com a alternativa aceite. Sem
eles, as redes não têm entrada nem colector, e a janela diz que isso falta em todas.

**Aplicar.** Corre «Gerar águas e esgotos» com o traçado escolhido e o cálculo no fim, num só passo de desfazer. A escolha fica nos
dados do local: «Atualizar instalações» e gerar outra vez respeitam-na. «Nenhuma (traçado habitual)» volta ao de sempre.

**Edifícios simples.** Muitas moradias só têm um traçado possível: é dito, e entre prioridades só mudam os diâmetros.

**Medido** (moradia de dois pisos, 21 louças, três instalações sanitárias afastadas por piso): Economia 217 m de tubo, com 27 m por cima de quartos
e salas; Fácil de manter 229 m, com 5 m. Elevado desempenho pede 129 kPa em vez de 171, mas a água quente demora 97 s em vez de 68.

## 7-G. Reservatórios e bombas (0.730)

`doc.mep.supply.options` (comparar os esquemas, só leitura), `doc.mep.supply.place` (pôr, com ensaio), `doc.mep.supply.data` (os
dados de um reservatório ou de uma bomba) e `doc.mep.supply.state` (só leitura). Na aba Automação é uma só automação, «Reservatório e
bomba». Os valores estão em `docs/VALORES-A-CONFIRMAR.md` §24.

**Nada é posto por ser costume.** O programa sugere um esquema só pelo que foi dito da rede, e di-lo com a razão. Sem isso, não sugere.

| O que foi dito | Sugestão |
|---|---|
| Rede contínua, com pressão que chega | Nenhum: não é preciso |
| Rede contínua, com pressão a menos | Só bomba |
| Rede com cortes, ou sem rede | Reservatório em baixo e bomba |
| Por indicar | Sem sugestão; diz o que falta |

**Os esquemas**

| Esquema | O caminho da água |
|---|---|
| Reservatório em baixo e bomba | rua → reservatório → bomba → casa |
| Reservatório elevado | rua → reservatório na cobertura → casa, pela altura |
| Reservatório elevado e bomba | rua → reservatório na cobertura → bomba → casa |
| Em baixo, bomba e elevado | rua → reservatório → bomba → reservatório na cobertura → casa |
| Só bomba | rua → bomba → casa (confirmar com a entidade gestora se o permite) |

O reservatório de baixo fica no exterior, enterrado ou num compartimento técnico, garagem, arrumos ou lavandaria do piso térreo.

**O volume**

> volume = pessoas × litros por pessoa e dia × dias × (1 + margem para crescer) + reserva específica

Com dois reservatórios, o de cima guarda no máximo um dia de consumo e nunca mais de metade: o peso fica no terreno. A partir de
3000 l há dois compartimentos, para limpar um enquanto o outro serve. As medidas são o espaço a prever, não um produto.

**O peso.** Cada reservatório diz quanto pesa a água, cheio, e quanto carrega por m². Sobre a estrutura do edifício é sempre dito que
precisa de verificação por um engenheiro de estruturas. O aviso aparece ao pôr, nas Propriedades, no AutoStructure e no modelo de
cálculo estrutural. O peso próprio do reservatório é do fabricante.

**Onde ficam.** Em baixo: no lado por onde a água entra, encostados à parede com 40 cm para os tubos, sem tapar portas nem janelas, com
60 cm livres à frente e dentro do lote. Um reservatório enterrado fica tão longe da parede quanto desce. Na cobertura: só numa laje
plana, a mais de 60 cm da beira, o mais perto possível das paredes e vigas que a suportam. Se não há lugar, não se força: diz-se quanto
espaço falta e a alternativa.

**As redes.** «Gerar águas e esgotos» lê os reservatórios e as bombas onde estiverem, também os que o arquitecto pôs ou moveu, e faz os
tubos da rua até eles, de um para o outro e daí para a casa. O enchimento entra por cima do nível da água, para nunca voltar à rede
pública.

**O cálculo.** Uma rede que sai de um reservatório parte da altura da água quase no fundo; uma que sai de uma bomba, da pressão que a
bomba tem de dar. O tubo que enche é calculado para encher nas horas indicadas.

| | Reservatório | Bomba |
|---|---|---|
| Dados de entrada | Pessoas, dias, litros, reserva, margem | Rede dimensionada; altura de cada equipamento; pressão ou nível à entrada |
| Método | A fórmula de cima | Altura = (pressão pedida à saída − pressão à entrada) ÷ 9,81 + desnível |
| Potência | — | Da água = 9,81 × caudal × altura. No veio, a dividir pelo rendimento da curva |
| Resultados | Litros, compartimentos, medidas, peso, autonomia, caudal de enchimento | Caudal, altura, NPSH disponível; com curva, o ponto de funcionamento e se serve |
| Unidades | l, m, kN, kN/m² | l/s e m³/h, m, kPa, W, kWh |
| Limitações | Sem perdas por evaporação nem fugas | Sem contador nem válvulas; NPSH ao nível do mar e a 20 °C |
| Verificações pendentes | Estrutura, entidade gestora, qualidade da água, limpeza | Curva, circuito, protecção contra falta de água, ruído |

**Sem curva não há escolha.** Uma bomba sem a curva do fabricante só tem a especificação do que lhe é pedido. A potência nominal nunca
serve para dizer que chega. Com a curva escrita nas Propriedades (caudal em m³/h, altura em m e, se a ficha os der, rendimento e NPSH):

| O que se compara | Se falha |
|---|---|
| A altura que dá ao caudal pedido | Não chega |
| O caudal pedido está na curva | Fora da curva |
| NPSH disponível, com 0,50 m de folga | A aspiração não chega |
| Pressão sem consumo, até 600 kPa | Precisa de regulação ou redutor (aviso) |

O que a curva não traz fica dito como por saber.

**Duas bombas** são iguais e trabalham à vez: a segunda serve quando a primeira avaria. Com uma só, é dito que a casa fica sem água.

**Eletricidade.** Uma bomba tem circuito próprio, com a potência indicada ou, sem ela, 1000 W como ponto de partida.

**O que o arquitecto pôs, moveu ou trancou fica** e conta para o esquema. Mudar de esquema só troca o que o programa pôs. «Tirar os
automáticos» faz o mesmo.

**Regulamento português (DR 23/95).** Pede autorização da entidade gestora para um reservatório predial e deixa-lhe a construção, o
dimensionamento e a localização (art. 108.º); não dá regra de volume. Os 125 l são o meio dos valores de consumo doméstico que indica
para as redes públicas (art. 13.º, de 80 a 175 l). Não se conhece regra de Cabo Verde, e nenhuma é assumida.

## 7-H. Ventilação, caixas de visita e saída dos esgotos (0.731)

`doc.mep.sewer.chambers` (pôr as caixas), `doc.mep.sewer.chamber` (os dados de uma) e `doc.mep.sewer.state` (só leitura). As redes fazem-se
com o comando que já existia, «Gerar águas e esgotos», que passa a pôr as caixas e a subir as prumadas à altura certa. Na aba Automação há
uma automação nova, «Esgotos até à rua», que corre tudo de seguida. Código: `core/mep/sewer.py` (caixas, alturas, saída), `core/mep/vents.py`
(ventilação), `model/mep_sewer.py`. Os valores estão em `docs/VALORES-A-CONFIRMAR.md` §25.

**Ligada não é completa.** Uma rede com todas as louças ligadas só passa a «pré-dimensionada» quando também se sabe que as prumadas abrem
ao ar, que as caixas estão no sítio e para onde vão os esgotos. O que falta é dito pelo nome.

**A altura das prumadas.** Lida na cobertura do modelo, no ponto por onde a prumada passa:

| O que está por cima ou perto | Abre a |
|---|---|
| Cobertura inclinada, ou plana onde ninguém vai | 0,50 m acima dela |
| Cobertura plana (até 6 % de pendente), se não for dito que ninguém lá vai | 2,00 m acima dela |
| Porta ou janela a menos de 4 m | pelo menos 1,00 m acima da verga |
| Sem cobertura no modelo | 0,50 m acima do último piso, **e a altura fica por confirmar** |

**As caixas de visita**, na rede enterrada:

- onde o coletor muda de direcção, onde dois se juntam, à saída, e de forma a nunca haver mais de 15 m sem uma;
- junto ao pé de uma prumada dentro de casa, quando a primeira caixa ficaria a mais de 10 diâmetros. Só onde a tampa se possa abrir;
- dentro de casa, só em zonas de serviço e de passagem, com tampa vedada. Nunca num quarto, numa sala ou sob uma parede: isso é dito;
- nunca sob o que está pousado no terreno, nem a bater numa sapata, num pilar ou no poço de um elevador.

| Profundidade | Lado interior mínimo |
|---|---|
| Menos de 1,00 m | 0,8 × a profundidade, e nunca menos de 40 cm |
| De 1,00 a 2,50 m | 1,00 m |
| 2,50 m ou mais | 1,25 m |

Duas caixas a menos de 80 cm, ou quase encostadas, passam a ser uma, que apanha as duas curvas.

**O traçado conta com elas.** O coletor escolhe entre vários sítios para a última caixa e, no melhor, entre troços mais curtos ou mais
compridos. O que se compara, em metros de tubo:

> comprimento e curvas (§7-A) + 2 por caixa + 12 por cada metro que uma caixa passe de 1,25 m + 12 por cada caixa sem lugar

**A saída.**

| Destino dos esgotos | Onde fica a última caixa | O que se desenha depois |
|---|---|---|
| Rede pública | A 90 cm do limite do lote, se estiver desenhado; senão a 1 m da parede | Ramal de ligação, até ao limite do lote ou 1 m |
| Sistema colectivo privado, ou rede que já existe no local | Igual | Nada |
| Sistema próprio, ou por decidir | A 1 m da parede | Nada |

A distância à parede pode ser dita, e manda. Se entre a parede e o limite do lote não couber uma caixa (menos de 1,50 m), é dito.

**Chega por gravidade?** Com a profundidade da rede no ponto de ligação, compara-se com a cota a que os esgotos saem. Se não chegarem, diz-se
quanto falta e o que estudar: louças mais perto da saída, outro lado, um coletor mais curto, ou uma estação elevatória projectada por um
técnico. **A pendente nunca é reduzida.** As louças abaixo do nível da rua são assinaladas: esses esgotos têm de ser elevados.

**Sistema próprio.** O programa lista as soluções a estudar e os dados que faltam (infiltração, nível da água no solo, distância a poços,
pessoas, entidade competente). **Não gera nem dimensiona fossas**, e a rede nunca aparece como pré-dimensionada.

| | Ventilação | Caixas e saída |
|---|---|---|
| Dados de entrada | Cobertura, portas e janelas, caudal e altura de cada prumada | Rede enterrada, terreno, lote, profundidade da rede |
| Método | Alturas de cima; coluna de ventilação pedida acima de 35 m **e** 700 l/min | Regras de cima, medidas nos próprios tubos |
| Fórmulas | Diâmetro da coluna = 0,3901 × altura^0,187 × diâmetro da prumada | Profundidade = tampa − eixo do tubo mais baixo + 10 cm |
| Resultados | Altura a que abre cada prumada e a que devia abrir; mm da coluna | Lado e profundidade de cada caixa; metros que faltam à saída |
| Unidades | m, l/min, mm | m, mm |
| Limitações | A coluna de ventilação não é desenhada; a pressão do ar nos tubos não é calculada | Sem o solo, sem o nível da água, sem outras redes enterradas |
| Verificações pendentes | Sifões e bocas de limpeza | Entidade gestora: ponto de ligação, cota e diâmetro |

**Os ramais compridos.** Um ramal de uma só louça pode correr cheio até uma certa distância da ventilação (Anexo XVI, conforme a louça e a
pendente). Mais longe, passa a ser calculado a meia secção, para o sifão não perder a água.

**O que o arquitecto pôs, mudou ou trancou fica.** Uma caixa sua onde faz falta uma conta como posta. O lado, a profundidade e a tampa
mudam-se nas Propriedades, que dizem se servem para os tubos que a caixa recebe. Nos esgotos desenhados à mão só se põem caixas com «Incluir os meus tubos»
ligado.

**Regulamento português (DR 23/95).** Usados: ventilação e altura das prumadas (art. 203.º, 231.º e 233.º), caixas (155.º a 159.º, 236.º,
246.º a 250.º e 261.º), ramal de ligação (146.º a 152.º), ramais (214.º e 217.º, Anexo XVI) e coluna de ventilação (Anexo XXI). Fora de
Portugal são valores de partida, e é dito. Não se conhece regra de Cabo Verde, e nenhuma é assumida.

## 7-I. Plantas por rede, esquemas verticais, isometrias e folhas (0.732)

**Módulos.** `core/mep/drawn.py` (o desenho no papel: linhas, sinais, palavras com lugar, legenda) e `core/mep/scheme.py` (a disposição do
esquema vertical), puros e sem IFC; `model/mep_drawings.py` (a leitura das redes e as plantas), `model/mep_schemes.py` (esquemas e
isometrias), `model/mep_sheets.py` e `model/mep_sheets_commands.py` (`doc.mep.sheets`, `doc.mep.look`).

**Nada fica guardado além do nome, da escala e do lugar na folha.** Cada desenho é feito do modelo de cada vez que se vê ou se imprime. Se um
diâmetro muda, a planta, o esquema e a isometria mudam com ele. Com a folha aberta, «Atualizar desenhos» mostra a mudança.

**O que se desenha de cada rede**

| Rede | Planta de cada piso | Esquema vertical | Isometria |
|---|---|---|---|
| Água fria, água quente | sim, e da cobertura plana se lá houver reservatório ou tubos | sim | sim |
| Águas residuais (com a ventilação) | sim, com as caixas de visita no piso mais baixo | sim | sim |
| Ventilação, à parte | só se for pedida | na das águas residuais | na das águas residuais |
| Águas pluviais | caleiras e tubos de queda; diz as caleiras sem tubo de queda | não: os tubos de queda não estão ligados a uma rede | não |
| Tomadas, iluminação, circuitos | sim | o esquema unifilar, que já existia | — |

**De onde vem cada coisa.** Diâmetros, pendentes e caudais são os do cálculo (§7-B); as alturas de abertura ao ar são as da §7-H. O desenho não
calcula nada. Uma rede sem cálculo é desenhada, e a nota por baixo da legenda diz em que estado está. Todos os desenhos dizem que são uma
proposta conceptual.

**Entrada de água por confirmar.** Se ninguém disse por onde a água entra, o programa segue a rede a partir de uma ponta livre e escreve
«Entrada de água, por confirmar».

**Regras do desenho no papel** (valores em VALORES §26)

| | |
|---|---|
| Dados de entrada | Redes, diâmetros, pendentes, caudais, aparelhos, prumadas, caixas, compartimentos, escala |
| Lugar das palavras | O diâmetro vai ao longo do tubo e lê-se de baixo ou da direita. A etiqueta de uma prumada procura lugar livre à volta, primeiro longe dos tubos e das paredes. Duas palavras nunca ficam uma sobre a outra |
| Sem lugar | A palavra não é escrita e a legenda diz quantas faltam: numa escala maior cabem |
| Prumadas | Tubos a prumo a menos de 3 cm em planta são a mesma. Têm nome as que atravessam um piso. O nome é o mesmo na planta, no esquema, no estado da saída e na memória («Prumada D1») |
| Esquema vertical | Os pisos são faixas. Cada ramal tem a sua linha e cada aparelho aparece uma vez, no seu piso. Nenhuma linha fica sobre outra |
| Isometria | Eixos a 30°; os comprimentos medem-se à escala ao longo dos três eixos; um tubo que passa atrás de outro é interrompido |
| Unidades | mm (diâmetros), % (pendentes), l/s ou l/min (caudais), m (cotas) |
| Limitações | O esquema não tem escala. Não há símbolos de válvulas, sifões ou bocas de limpeza, porque não estão no modelo |

**Símbolos.** As linhas e as letras seguem os anexos II e XIII do DR 23/95. Fora de Portugal são um ponto de partida. As cores são do programa.

**Folhas.** Uma folha para as plantas de cada rede e outra para o esquema e a isometria, os quadros de cálculo do que já foi calculado e o
esquema unifilar. A escala é 1:100, ou a que couber (1:200, 1:500), e o papel é o mais pequeno que serve, de A3 a A0. O que já está numa
folha não volta a ser posto noutra. O que deixou de existir sai, e a folha vazia também. Uma folha que o arquitecto mudou de nome, ou a que
juntou alguma coisa, não é refeita.

**Aspeto.** Tinta (cores ou só preto) e espessura das linhas, para todas. De cada rede, a cor, o tipo de linha e as letras das prumadas. Fica
no projeto e vale para todos os desenhos das redes. Duas redes não podem ter as mesmas letras.

**Corrigido pelo caminho** (vale para todo o programa)

- A água quente já não deixa uma ponta tapada junto ao aparelho que a produz.
- O tubo de entrada de um prédio, por baixo do terreno, ficava registado no piso de cima. As redes que já existem ficam certas ao serem
  geradas ou actualizadas.
- Um quadro mais alto do que a folha continua em colunas ao lado, em vez de sair do papel.
- O esquema unifilar de muitos quadros põe-nos lado a lado.
- No Navegador, o duplo clique num desenho que só existe em papel abre a folha onde está.

**Do pedido §50.** Vieram depois: as plantas de telecomunicações (0.733), climatização (0.734), energia solar (0.735) e gás (0.736), o orçamento (0.744, §7-S) e os alçados, cortes e pormenores (0.753, §7-X). Por fazer: escolha de unidades; símbolos próprios além das letras. As memórias, as medições e os mapas de equipamentos, tubagens e
circuitos já existiam (§2) e continuam onde estavam.

## 7-J. Telecomunicações (0.733)

**O que faz.** «Gerar telecomunicações» põe em todos os pisos, num só passo de desfazer: tomadas de dados e de televisão, pontos de
acesso Wi-Fi no tecto, intercomunicadores, a botoneira do lado de fora da porta da rua, e os bastidores. Cada ponto fica ligado
ao bastidor da sua habitação. É uma estrela, sem pontos em série.

**Regras** (`core/mep/telecom.py`, sem projecto nem interface; os valores estão em `VALORES-A-CONFIRMAR.md` §27)

- **Tomadas de dados:** uma sobre cada secretária e atrás de cada televisão. Conforme a escolha, mais uma em cada quarto, sala, gabinete,
  sala de aula ou loja, e ainda outra para o futuro. Ficam ao lado da tomada eléctrica, com 5 cm livres entre as caixas.
- **Televisão:** ao lado da tomada de dados. Sem televisão no modelo, uma por sala.
- **Wi-Fi:** um ponto por habitação e por piso, ao centro da área, de preferência no corredor ou na sala; nunca numa instalação sanitária,
  num arrumo ou numa garagem. Afasta-se das luzes. **Não é um cálculo de cobertura**, e isso é dito no resultado, no estado e no desenho.
- **Intercomunicadores:** junto ao puxador da porta por onde se entra em cada habitação. A botoneira fica na face de fora da parede. Num prédio
  com várias habitações só há uma, na porta das partes comuns.
- **Bastidor:** no ambiente do quadro eléctrico e perto dele, com 30 cm livres. Sem quadro, junto à entrada. Num prédio há mais um nas partes
  comuns, a que os outros ligam; prefere um ambiente técnico.
- **Tubos**, só quando pedidos: do bastidor a cada ponto, abaixo dos tubos eléctricos, em leque e a alturas diferentes, para não se
  cruzarem. O da botoneira sobe por dentro da parede.

**No projecto** (`model/mep_telecom.py`, `ifc/telecom.py`). Cada bastidor é um `IfcDistributionSystem` do tipo DATA com os seus pontos; o
bastidor de cada ponto fica guardado nele. As tomadas são `IfcOutlet` (DATAOUTLET, AUDIOVISUALOUTLET), os outros são
`IfcCommunicationsAppliance`. As tomadas de dados que já existem são aproveitadas e ligadas.

**O que é comum aos sistemas do passo 11** (`model/mep_made.py`). Saber o que a automação fez, o que o arquitecto moveu, trancou ou apagou;
repetir sem duplicar; tirar. Cada sistema só diz o que quer pôr e onde. «Trancar» e «Destrancar pontos e equipamentos» servem para a
electricidade e para estes; «Tirar outras instalações automáticas» tira-os.

**Com a electricidade.** As telecomunicações seguem os pontos eléctricos, e a electricidade não se desvia do que vai ser refeito a seguir.
Um bastidor sem tomada ao pé recebe uma quando a electricidade for gerada ou actualizada. «Atualizar instalações» trata das duas até nada
mudar, no máximo três voltas. Se gerar a electricidade outra vez, as telecomunicações acompanham no mesmo passo.

**«Estado das telecomunicações»** diz, por bastidor, os pontos e o cabo mais comprido; pontos sem bastidor; cabos com mais de 90 m; pontos
fora de um ambiente, em zona de água, atrás de móveis ou colados a caixas eléctricas; bastidores sem tomada; ambientes sem tomada de dados.
No fim diz o que o programa **não** verifica: a entrada do operador, a cobertura Wi-Fi, as regras do país e os ensaios. O estado nunca passa de
«verificações pendentes».

**Também em:** Centro MEP (cada bastidor com os seus pontos), «Folhas das redes» (planta de telecomunicações por piso, com símbolos e
legenda), «Aspeto das redes no papel», Navegador, quantidades.

**Medido.** Prédio de ensaio de dois pisos e quatro habitações: 26 elementos em 1,3 s, 3 s com os tubos; nenhum cruzamento entre tubos num
piso com duas habitações. Casa de teste do dono: 0,9 s.

**Por fazer deste ponto do pedido (§34).** Controlo de acessos, caixas de passagem, calhas técnicas, fibra desenhada até à rua, câmaras e
outros equipamentos: não são gerados.

## 7-K. Climatização e extração (0.734)

**O que faz.** «Calcular cargas térmicas» diz quanto frio e quanto calor pede cada ambiente de permanência. «Gerar climatização e
extração» põe em cada um uma unidade de parede com a classe de potência que essa carga pede, a sua unidade exterior e, nas instalações
sanitárias sem janela, uma boca de extração. Tudo num passo de desfazer, com os circuitos eléctricos das unidades.

**Nunca só pela área** (pedido §35). A carga vem do que cada ambiente é. Sem os dados do local ou o U de um elemento, não há carga: a unidade
é posta com a «potência por calcular», e o resultado diz o que falta.

**Dados de entrada**

- Do local, em «Configurar instalações»: temperatura exterior de verão e de inverno, humidade de verão, estores com sol. Da localização do
  terreno: a latitude. Nenhum é presumido.
- Do modelo: janelas (área, U, factor solar, orientação, palas e corpos do próprio edifício, estores), fachadas de vidro, paredes,
  cobertura e pavimento com o seu U, o que está do outro lado de cada parede (exterior, espaço não aquecido, outro ambiente), as camas, o uso.

**Método** (`core/mep/loads.py`, `core/mep/sky.py`; regime permanente, hora a hora das 7 às 19 h do dia 21 dos três meses mais quentes)

| Parcela | Fórmula |
|---|---|
| Sol pelos vidros | A · fracção de vidro · g · (directa · F + difusa) |
| Calor pelos vidros | A · Uw · (Te − Ti) |
| Paredes, cobertura | A · U · (Te − Ti + α · I / he) |
| Espaço não aquecido | A · U · b · (Te − Ti) |
| Pessoas | n · (sensível + latente) |
| Luzes, aparelhos | W/m² · área, pelo uso |
| Ar novo | 0,34 · V · (Te − Ti), mais 1,2 · 2501 · V / 3,6 · (we − wi) quando a humidade é conhecida |
| Aquecimento | (Σ A · U + 0,34 · V) · (20 − Te), sem descontar o sol nem as pessoas |

O sol é o de céu limpo do modelo da ASHRAE (coeficientes A, B e C do dia 21 de cada mês). Fica a pior hora de cada ambiente. **Limitações:** não
conta a inércia, as pontes térmicas nem os edifícios vizinhos. **Unidades:** W, e kW no resultado, arredondados por cima aos 50 W.

**Regras dos lugares** (`core/mep/hvac.py`)

- **Classe:** 2,0 · 2,5 · 3,5 · 5,0 · 7,1 kW, pela maior das duas cargas. Acima de 7,1 kW, duas ou três unidades iguais; mais do que isso pede um sistema
  central, e é dito. São classes correntes do mercado, não um produto.
- **Unidade interior:** a 2,10 m, fora de janelas, portas, roupeiros e do que estiver pendurado, longe da cama, com ar livre pela frente e, sempre que
  se possa, numa parede exterior, por causa dos condensados.
- **Unidade exterior:** «O programa escolhe» prefere a cobertura plana, se não for terraço e os tubos não passarem de 15 m; senão, o chão, a
  60 cm de portas e janelas, dentro do lote e fora da fachada da entrada. As de um mesmo ambiente ficam juntas, sempre que caibam.
- **Extração:** no tecto, sobre a banheira ou o duche, ou no canto mais longe da porta. Caudal para 4 renovações por hora, no mínimo 45 m³/h. Sem tecto
  falso fica pendurada sob a laje, sem entrar nela, e é dito que a conduta precisa de um tecto falso.

**No projecto** (`model/mep_hvac.py`). `IfcUnitaryEquipment` e `IfcAirTerminal`. Cada elemento guarda a potência, as duas cargas e o seu par. O que
o arquitecto já tem num ambiente (unidade, difusor) conta, e esse ambiente não recebe outra. Mover, trancar, apagar e repetir são iguais às
telecomunicações (`model/mep_made.py`). Trancar uma unidade guarda também o seu par.

**Com a electricidade.** O par tem um só circuito, na unidade interior, com 0,40 W eléctricos por cada W de frio até haver produto. Se a electricidade
automática existir, refaz-se no mesmo passo.

**«Estado da climatização»** diz cada unidade com a potência face ao que hoje é pedido, e as que estão aquém, sem par, sem circuito, longe de mais
ou numa parede interior; ambientes sem unidade; instalações sanitárias sem janela nem extração. **Não verifica**, e di-lo: o equipamento, os
tubos de cobre, os condensados, o ar novo, as condutas e o ventilador, o ruído e os apoios. O estado nunca passa de «verificações pendentes».

**Também em:** Centro MEP, «Atualizar instalações» (se a carga mudar, a classe muda), «Folhas das redes» (planta por piso e da cobertura, com as
cargas de cada ambiente), «Aspeto das redes no papel», «Tirar outras instalações automáticas».

**Medido.** Dois pisos, quatro habitações: cargas em 0,5 s, 20 elementos em 0,2 s, 2,7 s com os circuitos. Casa de teste do dono: 2,1 s.

**Por fazer deste ponto do pedido.** Os tubos de refrigerante, os condensados e as condutas de extração vieram na 0.754 (§7-Y). Faltam
grelhas de insuflação, tratamento de ar, sistemas centrais; escrever nas Propriedades a potência de uma unidade posta à mão; ligação a
um motor de análise energética.

## 7-L. Energia solar (0.735)

**O que faz.** «Gerar energia solar» põe nas coberturas painéis fotovoltaicos, colectores para água quente ou os dois; e, numa parede
perto do quadro, o inversor e, se for pedida, uma bateria. Tudo num passo de desfazer.

**Nunca só pela área** (pedido §37). O número de painéis vem da electricidade que o edifício gasta num ano; o de colectores, da água quente
que o projecto pede. A cobertura só diz se cabem todos. Sem os dados, o programa não põe nenhum e diz o que falta; ou então o arquitecto escreve quantos quer.

**Dados de entrada**

- Do local: a latitude (localização do terreno) e o sol que recebe num ano no plano horizontal, em kWh/m² (um atlas solar di-lo). Um valor impossível
  a essa latitude é recusado, com aviso.
- Do edifício, em «Configurar instalações»: a electricidade de um ano, e se a rede aceita a energia a mais.
- Do fabricante: a potência de cada painel, em W. O tamanho é 1,13 × 1,76 m enquanto ninguém disser outro.
- Do modelo: os planos das coberturas (inclinação, orientação, contorno), o que está em cima deles e o que lhes faz sombra. Os vizinhos contam se
  estiverem desenhados, nem que seja como volume de esboço.

**Método** (`core/mep/sky.py`, classe `Year`; Duffie e Beckman, *Solar Engineering of Thermal Processes*)

| Passo | Fórmula |
|---|---|
| Sol fora da atmosfera | H₀ do dia médio de cada mês, pela latitude e declinação |
| Limpidez do ar | Kt = sol do ano indicado / soma de H₀ no ano; a mesma em todos os meses |
| Luz difusa | correlação de Erbs: Kd em função de Kt |
| Hora a hora | repartição de Collares-Pereira e Rabl (global) e de Liu e Jordan (difusa) |
| No plano do painel | I = Ib · Rb · s + Id · (1 + cos β)/2 + 0,20 · I · (1 − cos β)/2, com s = 0 quando o sol directo está tapado |
| Painel | E = P/1000 · H · 0,75 |
| Colector | E = A · H · 0,40; pede-se-lhes 70 % da água quente do ano |

**Conferido:** Lisboa, com 1750 kWh/m² no plano, dá cerca de 2010 a 35° virado a sul; a melhor inclinação na Praia sai 15°. São os
valores correntes dos atlas. **Limitações:** a limpidez é igual todo o ano, por isso o programa não diz valores por mês; o balanço é de um ano
inteiro e não de cada hora; o efeito da temperatura está nos 75 %. A sombra tapa o painel todo ou nada, vista do seu meio. **Unidades:** kWh por
ano, W e kW, arredondados.

**Regras dos lugares** (`core/mep/panels.py`)

- **Cobertura inclinada:** deitados sobre a água, em filas, ao alto ou ao baixo conforme caibam mais. 30 cm do bordo, dos rincões e da cumeeira.
- **Cobertura plana:** com a inclinação que dá mais nesse local (10° a 35°), virados ao equador tanto quanto as direcções do edifício deixem.
  80 cm do bordo. Filas afastadas para que nenhuma faça sombra à outra das 10 às 14 h do dia mais curto, com 50 cm livres no mínimo.
- 30 cm do que estiver em cima da cobertura. Uma guarda ou platibanda a toda a volta não tapa o meio.
- Primeiro os planos que dão mais. Os que dão menos de 80 % do melhor ficam para o fim, e é dito. Os lugares que perdem mais de 20 % do sol directo não
  são usados. Os colectores escolhem antes dos painéis.
- **O que fica** (0.736): um painel trancado, movido ou posto à mão que esteja num lugar das filas conta como parte delas, e os outros não saem do sítio. Fora das filas, elas
  continuam a partir dele, à mesma distância que entre si. Virado para outro lado, é tratado como o que está na cobertura (30 cm).
- Uma cobertura plana que seja terraço fica de fora. Uma cobertura orgânica também.

**No projecto** (`ifc/solar.py`, `model/mep_solar.py`). `IfcSolarDevice` (SOLARPANEL, SOLARCOLLECTOR), `IfcTransformer` (INVERTER) e
`IfcElectricFlowStorageDevice` (BATTERY), num sistema POWERGENERATION. Mover, trancar, apagar e repetir são iguais aos outros sistemas. Os painéis que o
arquitecto põe ou move contam para o total. Se faltar um dado para saber quantos são precisos, os que lá estão ficam.

**Para a estrutura** (pedido §37). O resultado diz o peso em cada cobertura: 12 a 20 kg por m² de painel, sem lastro. O programa **não** soma esse
peso ao cálculo estrutural nem avalia o vento ou a fixação: é dito em cada resultado.

**«Estado da energia solar»** diz os painéis de cada cobertura e o que se espera que dêem face ao consumo; os que têm sombra ou não estão
sobre nenhuma cobertura; a falta de inversor. **Não verifica**, e di-lo: fiadas e inversor, protecções, terra e cabos, licença da rede, estrutura,
fixação e impermeabilização, acesso; dos colectores, o depósito, a bomba e os tubos. O estado nunca passa de «verificações pendentes».

**Também em:** Centro MEP (cada painel com a parte do sol directo que recebe), «Atualizar instalações», «Folhas das redes» (planta de todas as
coberturas e a do piso do inversor), «Aspeto das redes no papel», «Tirar outras instalações automáticas», «Trancar».

**Medido.** Dois pisos, quatro habitações: 27 painéis em 1,0 s; repetir sem mudanças, 0,6 s. Casa de teste do dono: 1,4 s na conta; 3,4 s com o desenho na janela.

**Por fazer deste ponto do pedido.** Cabos e tubos desenhados, quadro e protecções próprios, estrutura de suporte dimensionada, balanço hora a hora com a
bateria, depósito solar, ligação ao AutoStructure.

## 7-M. Gás (0.736)

O pedido só dá o nome («AutoGas — Redes de gás», §3 e §57, fase 6). As regras abaixo são a proposta do programa.

**O que faz.** «Gerar rede de gás» lê as placas e os esquentadores a gás que estão no projecto e faz, num passo de desfazer: as garrafas, ou a
caixa de corte quando o gás vem de um depósito ou da rua, no exterior e encostadas à parede; os tubos de cobre; uma torneira em cada aparelho;
um contador por fogo, quando há vários; e os diâmetros.

**Nada disto é um projecto de gás.** O projecto, o ensaio de estanquidade e a aprovação são de técnico e entidade habilitados. É dito em cada resultado. O estado nunca passa de
«verificações pendentes».

**Dados de entrada**

- Do local, em «Configurar instalações» ou no próprio comando: como chega o gás (garrafas, depósito, rede da rua), o tipo (butano, propano, natural), a pressão depois
  do redutor (mbar) e o lado por onde entra.
- Do fabricante: a potência da placa e a do esquentador, em kW.
- Do modelo: os aparelhos com ligação de gás e os seus ambientes; paredes, portas, janelas, pilares, vigas, escadas e elevadores; os tubos das outras redes.

Sem saber como chega o gás não faz nada. Sem o resto desenha os tubos, **não os dimensiona** e diz o que falta. Um tipo de gás que não existe na forma escolhida (natural em garrafas) conta como em falta.

**Método** (`core/mep/gas.py`; Luís Mesquita, *Redes de Gás*, cap. 5, Instituto Politécnico de Bragança, 2005,
<https://pages.unipb.pt/~lmesquita/nova/redesdegas/Cap5.PDF>)

| Passo | Fórmula |
|---|---|
| Caudal | Q (m³/h) = potência / poder calorífico inferior; todos os aparelhos ao mesmo tempo |
| Perda, abaixo de 50 mbar | Δp (mbar) = 23200 · dc · L · Q^1,82 / D^4,82 (Renouard) |
| Perda, de 50 mbar para cima | (P₁ + 1,01325)² − (P₂ + 1,01325)² = 48,6 · dc · L · Q^1,82 / D^4,82, em bar |
| Curvas e tês | L = 1,2 × o comprimento desenhado |
| Subir ou descer | 0,1293 · (dr − 1) · h mbar: butano e propano perdem a subir, o natural ganha |
| Velocidade | v = 354 · Q / (D² · P absoluta) |
| Diâmetro | o menor da série de cobre (Ø15 a Ø54) que cumpre a perda e a velocidade; nenhum tubo é mais fino do que os que alimenta |

Limites: 1,5 mbar e 10 m/s em baixa pressão; 30 mbar e 15 m/s em média. **Unidades:** mbar, m³/h, m/s, kW, mm. **Limitações:** não aplica
simultaneidade, o que dá tubos por excesso; não conta o que o contador e as torneiras perdem; em média pressão o redutor de cada fogo não é
posto, e é dito.

**Regras dos lugares**

- **Garrafas e caixa de corte:** no piso da rua, dentro do lote, sem nada à frente e a 1 m ou mais de portas e janelas, contando os aros. A distância manda sobre o comprimento
  do tubo: se num lado não há 1 m, vai para outro. Se não houver em nenhum, fica no melhor sítio e é dito.
- **Tubos:** à vista, a 4 cm das paredes, por cima das portas (2,30 m; 2,22 m dentro de cada fogo). Atravessam paredes a direito e nunca correm por dentro delas, nem
  pelo meio dos ambientes. Não passam por garagens, casas do lixo, caixas de elevador nem por outro fogo.
- **Descida:** ao lado do aparelho, com a torneira entre 1,00 e 1,40 m do chão.
- **Vários fogos:** o contador fica nas partes comuns, à porta de cada um. Há uma só coluna para os pisos.
- **Um aparelho numa ilha** fica sem tubo, e é dito: levá-lo pelo pavimento é decisão do projectista. O mesmo para um piso enterrado com um gás mais pesado do que o ar.

**No projecto** (`ifc/gas.py`, `model/mep_gas.py`). `IfcTank` (garrafas), `IfcValve` (caixa de corte e GASCOCK), `IfcFlowMeter` (GASMETER) e os tubos do
programa, num sistema GAS. Os tubos são feitos pelos mesmos serviços das redes de água. Mover, trancar, apagar e repetir são iguais aos outros sistemas; uma rede trancada, ou com
um tubo do arquitecto, fica inteira e a parte nova sai dela.

**«Estado da rede de gás»** diz a que aparelhos chega o gás, quanto perde cada um e o que não está bem: por ligar; ligado a um tubo que não vem de lado nenhum; abaixo do solo;
esquentador num quarto ou numa instalação sanitária; ambiente sem janela nem porta para o exterior; sem torneira à mão; tubo onde não deve passar; garrafas perto de
um vão; potência a menos para os litros do esquentador; perda ou velocidade a mais. **Não verifica**, e di-lo: licença, ensaio, aberturas de ventilação, saída de fumos, redutor, distância
à electricidade, ligação à terra, protecção nas travessias.

**Também em:** Centro MEP, «Atualizar instalações», «Folhas das redes» (planta por piso, esquema e isometria), «Aspeto das redes no papel», «Tirar outras instalações automáticas»,
«Trancar as redes selecionadas» (tubos) e «Trancar pontos e equipamentos» (garrafas, contadores, torneiras).

**Medido.** Uma habitação: 1 s. Dois pisos com quatro habitações e oito aparelhos: 122 elementos em 3 a 4 s; perda máxima abaixo de 1,5 mbar, conferida por contas à mão.
Casa de teste do dono: cerca de 3 s na janela, 25 elementos, perda máxima de 0,91 mbar; as garrafas vão para o lado esquerdo, porque em baixo não há 1 m livre de portas e janelas.

**Por fazer deste ponto.** Aberturas de ventilação e chaminés como elementos; redutores; simultaneidade nos prédios; depósito enterrado e o seu afastamento; tubo pelo pavimento.

## 7-O. Peças com a forma das verdadeiras (0.739)

Pedido do dono (2026-12-23): «detalhar as peças. curvas, Tês, registos, entre outro com detalhes». Pedido do AutoMEP: §38 e §39 («não representar as redes apenas através de
linhas ou cilindros»; «não gerar acessórios inexistentes na biblioteca como produtos efectivamente disponíveis»).

**As uniões aos tubos** (`core/mep/pieces.py`, `ifc/pieces.py`). Cada curva, tê, forquilha e redução leva, em cada boca, o que segura o tubo:

| O tubo | A união |
|---|---|
| Plástico, esgotos e pluviais | Bolsa com anel de vedação |
| Plástico, água; tubo de eletricidade | Bolsa colada |
| Multicamada, PEX | Manga prensada |
| Cobre | Bolsa soldada |
| Aço, ferro | Roscada |
| Conduta redonda · retangular | Encaixe com nervura · flange |

São sólidos IFC dentro da própria peça, a seguir aos que já lá estavam. O corpo da peça não mudou, e por isso o diâmetro, o ângulo e as ligações lêem-se como antes. A peça guarda o que
a sua união segura; quando um tubo ao lado muda, é refeita no mesmo passo de desfazer. Um projeto anterior abre como estava e fica todo detalhado com a primeira peça que mudar.
«Uniões nas curvas e tês» desligado deixa-as simples.

**O que assenta nos tubos** (`model/mep_pieces.py`). As peças do pedido e onde o programa as põe:

| Peça (IFC) | Onde |
|---|---|
| Registo de corte (`IfcValve ISOLATING`) | À entrada da água; antes de cada autoclismo, máquina, aparelho de água quente e reservatório; no compartimento com uma só louça |
| Registo de compartimento (`IfcValve STOPCOCK`) | No primeiro tubo que só serve esse compartimento, quando tem mais de uma louça. Se não couber, ou se ficar no teto de um compartimento por onde passa a água de outros, cada louça tem o seu, à altura da mão (0.748) |
| Válvula de retenção (`IfcValve CHECK`) | Antes do termoacumulador; à saída da bomba. Olha o sentido da água |
| Válvula de segurança (`IfcValve PRESSURERELIEF`) | Encostada ao termoacumulador, sem registo entre os dois |
| Contador (`IfcFlowMeter WATERMETER`) | Só à mão |
| Boca de limpeza (`IfcPipeFitting`, «CLEANOUT») | Na prumada: no primeiro piso servido, no último e de três em três, ao alcance da mão |
| Chapéu (`IfcStackTerminal COWL`) | Em cada ventilação que abre ao ar livre à altura pedida |

O lugar procura-se ao longo do tubo, no sentido da água: primeiro dentro do compartimento e entre 0,30 e 1,80 m do chão; depois entre 0,10 e 2,10 m; depois onde houver tubo a
direito, e então é dito que a peça fica alta. Não assenta numa união nem noutra peça. Quando não há lugar, diz-se de quem é o registo que falta; nunca se encurta nem desvia um tubo.

**Uma peça vai com o seu tubo.** Movido, cortado por um ramal, engrossado ou refeito o tubo, a peça fica no eixo dele e com o tamanho dele. Apagado o tubo, vai com ele. Movida à mão,
corre ao longo do eixo; tirada para longe, fica solta e o estado diz isso. Depois de gerar, dimensionar ou atualizar, os registos do programa voltam aos seus lugares no mesmo passo
de desfazer. O que o arquitecto pôs, moveu, trancou ou apagou não é refeito.

**Onde se vê.** Propriedades (peça, tubo, altura, rede, o que fica sem água), tabelas «Redes: curvas, tês e reduções» e «Redes: registos e acessórios», Centro MEP, memória das redes,
plantas e isometria (com legenda). O grafo das redes salta estas peças: não têm portas e não partem uma rede ao meio.

**Medido.** Casa de ensaio com dois pisos: 18 peças, postas em meio segundo. Casa de exemplo do dono: 25 curvas e tês, 8 peças; com um termoacumulador a mais, gerar e dimensionar passou de 8,8 para 10,6 s.
As malhas são feitas pelo programa (0,05 ms por sólido, contra 5 ms no núcleo de geometria) e conferidas contra o núcleo. A procura de conflitos olha só para a zona comum às
duas peças: mesmas respostas em 261 pares, 7,2 s para 1,3 s.

**Por fazer deste ponto.** Catálogo de produtos reais (marca, referência, perda de carga); purgadores, juntas de dilatação e abraçadeiras; forquilhas de 45° nos tês dos esgotos
(A149); porta de visita ou caixa para as peças embutidas; torneiras de esquadria nas louças.

## 7-P. Águas pluviais: caleiras, ralos e tubos de queda (0.741)

Pedido §4 e §23. Até à 0.740 as caleiras eram verificadas; quem as punha era o arquitecto.

**O que faz.** «Gerar águas pluviais» lê as coberturas e faz, num passo de desfazer: uma caleira em cada beiral que ainda não a tem, unida nas esquinas; os bocais; os tubos de queda
até ao chão; e, nas coberturas planas, os ralos junto à fachada com o tubo por fora. Se nenhuma cobertura estiver desenhada, conta a laje que cobre o último piso.

**Dados de entrada**

- Do local: a intensidade da chuva, em mm/h, escrita no próprio comando ou em «Configurar instalações»; ou a região escolhida no Verificador (5 minutos, 5 anos). **Não há uma chuva por
  omissão.** Sem ela, as peças são postas só pelas distâncias, com os tamanhos mais pequenos, e tudo fica «por dimensionar».
- Do modelo: as águas das coberturas, as caleiras e os ralos que já lá estão, paredes, pilares, portas, janelas, envidraçados, lajes, terreno e o que estiver no caminho.

**Por onde escorre a água** (`core/mep/rain.py`, `trace`). Cada água é cortada em tiras ao longo da pendente, e cada tira sai pela aresta a que desce: um beiral, outra água mais abaixo, ou um
rincão, que a leva até onde acaba. A área é a medida em planta. O que vai ter a uma linha baixa de nível, ou contra uma parede, é dito e não é feito: precisa de uma caleira interior.

**Método** (DR 23/95, lido na fonte: <https://files.dre.pt/1s/1995/08/194b00/52845319.pdf>)

| Passo | Fórmula |
|---|---|
| Chuva por região | I = a · t^b, com t = 5 min e retorno de 5 anos (art. 210.º, Anexo IX) |
| Caudal | Q (l/s) = I (mm/h) × área em planta (m²) / 3600; coeficiente de escoamento 1 (art. 211.º) |
| Caleira de nível | Q = 0,9 × 3,48·10⁻⁵ × A^1,25, A em mm² (meia-cana: 2,78·10⁻⁵; EN 12056-3), com a água até 0,7 da altura (art. 227.º) |
| Tubo de queda | Q = 2,5·10⁻⁴ × k^(−1/6) × d^(8/3) × f^(5/3), k = 0,25 mm, f = 0,33, d interior em mm |
| Entrada no tubo | Q = (0,453 + 0,350 · H/D) × π · D · H · √(2gH) (art. 231.º, Anexo XIX); conta o menor dos dois |

**O que se escolhe, por esta ordem:** o menor número de tubos que leva a água e deixa cada ponto da caleira a 12 m ou menos de um; os lugares junto às esquinas ou aos pilares; a caleira mais pequena; o
tubo mais fino. As caleiras de um conjunto ficam todas com a mesma secção. Uma caleira do arquitecto mantém a sua: se for pequena para a chuva, é dito.

**Regras dos lugares** (`model/mep_rain_places.py`)

- **Tubo de queda:** encostado à parede (3 cm), a 12 cm ou mais dos vãos e nunca em frente deles. Recua sob o beiral com duas curvas de 45°. Não atravessa uma cobertura mais baixa. Só passa por uma laje
  saliente, em frente de um vidro ou sem parede atrás quando não há outro sítio, e é dito.
- **Ralos:** a 25 cm ou mais da borda e a 18 cm ou mais da platibanda. O tubo sai para a fachada com 2 % e desce por fora. A abertura na borda ou na platibanda é só uma proposta: precisa de aprovação.
  Com platibanda e 25 m² ou mais, são dois ralos no mínimo.
- **Um ralo do arquitecto** é ligado se estiver a 3 m ou menos da borda. Mais para dentro, o tubo teria de descer pelo interior: fica por fazer, e é dito.
- **Os tubos param no chão.** Nenhum é ligado aos esgotos domésticos (arts. 198.º e 206.º) nem levado para fora do lote.

**No projecto** (`ifc/rain.py`, `model/mep_rain.py`). As caleiras são as do programa; os bocais e os ralos são `IfcWasteTerminal`; os tubos, os das outras redes, no sistema de águas pluviais. Mover, trancar, apagar
e repetir são iguais aos outros sistemas. Mudar a secção de uma caleira refaz os bocais e os tubos do seu conjunto. Apagar uma caleira leva os bocais e os tubos que dela dependiam.

**«Estado das águas pluviais»** lê o que está desenhado, tenha-o feito quem o fez: a área e a água de cada tubo face à que leva; beiral sem caleira; caleira sem tubo; peça pequena; tubo que
estreita para baixo; tubo que acaba no ar; ligação aos esgotos. **Não verifica**, e di-lo: o destino da água, as pendentes das coberturas planas, varandas e pavimentos exteriores, limpeza e protecção
contra folhas, fixação e ruído, e as regras do sítio da obra fora de Portugal continental.

**Também em:** Propriedades, Centro MEP, «Atualizar instalações», «Folhas das redes» (planta por piso, esquema e isometria), «Tirar outras instalações automáticas», «Trancar as redes selecionadas» e
AutoCoordination.

**Medido.** Casa de teste do dono: 6 caleiras novas, mais as que já lá estavam, e 5 tubos de queda em cerca de 4 s, nenhum em conflito com vãos. Outra vez, nada muda, em cerca de 1 s.

**Por fazer deste ponto (§23 e §24 do pedido).** O destino da água foi feito na 0.742 (§7-Q). Faltam: reservatório de aproveitamento e a sua rede não potável; varandas, pátios, estacionamentos e
terreno; caleiras interiores e rufos; saídas de emergência nas platibandas; tubos por dentro do edifício.

## 7-Q. Águas pluviais: coletores enterrados, caixas e descarga (0.742)

Pedido §20, §21 e §23. Continua a §7-P: até à 0.741 os tubos de queda paravam no chão.

**Quem decide o destino é o arquitecto.** Três dados do local, em «Gerar águas pluviais» ou «Configurar instalações»: o destino (`rain_to`), o lado por onde sai (`rain_side`; sem ele, o dos
esgotos, e é dito) e a profundidade do que recebe a água (`rain_depth`). Sem destino não se enterra nada.

| Destino | O que se desenha | Fica por verificar, e é dito |
|---|---|---|
| Rede pluvial pública | Coletores, caixas e tubo até ao limite do lote (125 mm ou mais, art. 146.º) | Autorização da entidade gestora e ramal na rua |
| Valeta ou sarjeta da rua | O mesmo, com 20 cm de terra em vez de 50 (art. 236.º, n.º 3 b) | Autorização do município e protecção dos tubos |
| Terreno do lote | Coletores e caixas; a última a 3 m do edifício | O que infiltra a água não é desenhado: pede ensaio do solo, nível freático e afastamentos |
| Rede existente no local | Como a rede pública | Se a rede leva esta água |

**Método** (DR 23/95, lido na fonte: <https://files.dre.pt/1s/1995/08/194b00/52845319.pdf>)

| Passo | Regra |
|---|---|
| Traçado | Uma árvore a partir da última caixa, a 0,90 m das paredes, sempre fora do edifício e dentro do lote. Vêem-se até 5 saídas ao longo do lado, fora as que têm a casa ou uma caixa à frente. Da melhor saída experimentam-se outras ordens de juntar os tubos (90 no máximo); fica a de menor custo |
| Custo de um traçado | Metros de tubo e de caixas, mais o que se quer evitar: um tubo que não chega à saída, uma caixa que não abre ou que entra na casa ou no que está enterrado, caixas largas, ir encostado à parede |
| Entre colectores | Nunca se cruzam, nem ao tubo que sai para a rua; lado a lado ficam a 30 cm ou mais |
| Sapatas | Nenhuma é furada (pedido §40). As isoladas contornam-se. Um tubo de queda por cima de uma afasta-se da parede acima do chão, de 15 a 60 cm, com duas curvas de 45°, e desce a 5 cm dela. Sem espaço, pára no chão, e é dito |
| Queda | 1 % em todo o traçado (o regulamento aceita de 0,5 a 4 %, art. 246.º). Nenhum troço sobe, e a queda não se reduz para chegar a um ponto alto |
| Profundidade | A menor que deixa 0,50 m de terra sobre o eixo em todo o traçado; desce tudo por igual para passar sob outro tubo |
| Diâmetro | Secção cheia, Q = 120 · A · R^(2/3) · √i, com medidas interiores; 110 mm no mínimo (art. 247.º); nunca mais fino a jusante (art. 248.º) |
| Caixas | Na origem, em mudanças de direcção, confluências e saída, e a 15 m no máximo (art. 249.º); largura pela profundidade (as mesmas regras das caixas de visita) |
| Cruzamentos | 10 cm livres entre tubos; sempre sob a água potável |

**Sem solução por gravidade:** se o ponto que recebe a água estiver mais alto, o resultado diz quanto falta e o que estudar: outro lado, mais do que uma saída, canais à superfície, deixá-la no
lote, ou elevá-la. O estado passa a «com problemas». O programa não escolhe por si.

**Onde está.** `core/mep/rain_out.py` (o cálculo, sem projecto), `model/mep_rain_out.py` (o projecto), caixas como `IfcDistributionChamberElement` do tipo `rain_chamber`. Os colectores são tubos do
sistema de águas pluviais, com «Tê» nas junções e duas curvas de 45° nas esquinas. Tudo num passo de desfazer com o resto.

**O que o arquitecto muda fica.** Uma caixa movida ou com outras medidas conta como dele. Uma rede trancada ou alterada fica inteira, com as suas caixas; os tubos de queda novos param então no chão, e
é dito. Apagar uma caleira refaz os colectores comuns no mesmo passo.

**«Estado das águas pluviais»** lê os colectores tenha-os feito quem os fez: a água e a capacidade de cada um, a queda, e as faltas — sobe, tem menos de 0,5 %, cheio, menos de 100 mm, sem caixa numa
esquina, junção ou saída, mais de 15 m entre caixas, caixa pequena, saída mais funda do que o destino.

**Medido.** Casa rectangular de dois pisos: caleiras, tubos de queda, 37 m de colectores e 5 caixas em 3,2 s. Casa em L de dois pisos: 45 m e 8 caixas, sem conflitos. Casa de exemplo do dono: 69 m e 11 caixas em cerca de 10 s, sem conflitos em nenhum dos quatro lados de saída. Só o traçado de um edifício de 60 × 20 m com 20 tubos de queda: 6 a 9 s.

**Por fazer deste ponto.** O reservatório de aproveitamento foi feito na 0.743 (§7-R). Faltam: varandas, pátios, estacionamentos e terreno; caleiras interiores e rufos; saídas de emergência nas platibandas; tubos por
dentro do edifício; o dispositivo de infiltração.

## 7-R. Aproveitar a água da chuva: reservatório e rede não potável (0.743)

Pedido §14 e §24. Continua a §7-Q: o reservatório enche-se com a água que os colectores juntam, e o que sobra segue para o destino já indicado.

**Para que serve.** Só rega de jardins e lavagem de pavimentos. O DR 23/95 (art. 86.º) limita a água não potável a esses usos, ao combate a incêndios e a certas indústrias; as sanitas não estão na
lista. Por isso o programa não as liga, e di-lo.

**Quem decide é o arquitecto.** Dados do local, em «Aproveitar a água da chuva» ou «Configurar instalações»:

| Dado | Se ninguém disser |
|---|---|
| Jardim a regar (m²), tipo de jardim, pavimentos a lavar (m²) | Sem nenhum, nem volume, não há reservatório |
| Dias sem chuva a aguentar | 30, e é dito |
| Chuva por ano (mm) | O volume não é limitado pela chuva, e é dito |
| Volume (litros), em vez do calculado | O calculado |
| Destino, lado e profundidade da água que sobra (§7-Q) | Sem destino não se põe reservatório: cheio, a água não teria para onde ir |

**Volume** (especificação ADAPTIS-01 da Universidade de Coimbra, feita sobre a ETA 0701:
<https://www.adaptis.uc.pt/uploads/article_document/file/11/ESPEC__T_CNICA_ADAPTIS-01.pdf>)

| Conta | Fórmula |
|---|---|
| Consumo de um dia de verão | 3 l/m² no jardim, 6 l/m² no relvado, 5 l/m² por lavagem, uma por semana |
| O que os dias pedem | V = consumo · dias |
| O que a chuva do local justifica | V = 0,0015 · P · A · dias (P em mm por ano, A em m² de cobertura) |
| Volume útil | O menor dos dois; de 1 a 100 m³ |
| Volume total | 1,2 vezes o útil, no mínimo |
| Água que a cobertura dá num ano | Va = 0,8 · 0,9 · P · A |

**Lugar e tubos**

| O quê | Regra |
|---|---|
| Entrada da água | Um tê no tubo que sai da última caixa, a olhar para baixo: o reservatório enche primeiro. O nível mais alto da água fica à cota desse tubo; cheio, a água segue em frente |
| Lugar | Enterrado, a 1,50 m da casa ou mais, a 0,50 m do limite do lote e a 0,30 m do que está enterrado. Quanto mais fundo, mais longe da casa se procura |
| Outras saídas | Se não couber, ou se uma caixa bater nele, vêem-se as outras saídas dos colectores; fica a que tem menos problemas |
| Compartimentos | Dois a partir de 20 m³ |
| Torneiras | Uma por cada 40 m de parede exterior (duas mangueiras de 20 m), longe umas das outras, fora de portas, janelas e tubos de queda; a 60 cm do chão |
| Tubos | Enterrados a 30 cm, à volta da casa e nunca por baixo dela; sempre sob a água potável, com 10 cm livres |
| Diâmetro | 0,45 l/s por torneira (anexo IV), com simultaneidade; velocidade até 2 m/s |
| Bomba | Dentro do reservatório. Altura = desnível + 150 kPa na torneira + perdas, com mais 20 % para as peças. Só o caudal e a altura: o modelo é do técnico |

**Nunca com a água potável.** É um sistema próprio (`reuse`), com cor, sigla e folhas próprias. O programa nunca lhe junta água potável. Se alguém o fizer à mão, «Verificar conectividade» dá erro e o
estado passa a «com problemas». A água da rede para os dias secos só pode entrar em queda livre: fica por projectar, e é dito.

**O que o arquitecto muda fica.** Um reservatório ou uma torneira movidos, trancados ou postos à mão ficam onde estão, e os tubos vão ter com eles. Um reservatório alto de mais para receber a água é
dito, com os centímetros. O que se apaga não volta sozinho; volta quando se pede outra vez a área do jardim. O volume muda-se nas Propriedades (`doc.mep.rain.tank`).

**«Estado das águas pluviais»** passa a dizer também: reservatório sem água, sem torneiras, torneira solta, tubos ligados à água potável e torneira de rega com água potável.

**Onde está.** `core/mep/reuse.py` (volume, medidas, bomba), `core/mep/reuse_lay.py` (lugar, tubos, torneiras), `model/mep_reuse.py` (o projecto). O reservatório é um `IfcTank`; a torneira de rega,
uma `IfcValve`.

**Medido.** Casa rectangular de dois pisos: 2,8 m³ e 1 torneira, cerca de 5 s com os colectores. Casa em L: 5,4 m³, 2 torneiras e 25 m de tubo. Casa de exemplo do dono: 3,8 m³, 2 torneiras e 38 m
de tubo, 13 a 15 s, sem conflitos novos.

**Fica por verificar, e é dito.** O filtro e o desvio das primeiras águas; as contas mês a mês entre a chuva e a rega; o sifão, a rede e a válvula na saída do reservatório cheio; a escavação e o
reservatório vazio a flutuar; as placas «água não potável» e a chave amovível das torneiras; o controlo da qualidade da água.

**Por fazer deste ponto.** Rega automática; reutilização de águas tratadas; sanitas, que pedem autorização; a água da rede para os dias secos.

## 7-S. Medições e orçamento das redes (0.744)

Pedido §38, §43, §44, §46 e §50. É uma leitura do modelo: não desenha nada e não guarda quantidades. Só os preços e as percentagens ficam no projecto (no edifício do IFC, `AutoMEPPrecos`).

**Artigos.** Cada produto ou trabalho tem um código fixo (`TUBO.MULTI.20`, `CAIXA.APARELHAGEM`), igual em todos os projectos e nas duas línguas. O preço é do artigo: vale em todos os capítulos onde
ele aparece.

**Capítulos.** Água fria, água quente, esgotos, águas pluviais, água não potável, gás, climatização e ventilação, electricidade, telecomunicações, energia solar, segurança contra incêndio, louças, outras
peças, trabalhos auxiliares, ensaios e arranque. A manutenção anual vem no fim e não entra no total.

**Medido no modelo.** Tudo o que é `IfcDistributionElement`, feito pelo programa, à mão ou por outro programa. Ficam de fora, e é dito: o que existe ou é para demolir, as opções que não são a principal e
os electrodomésticos de cozinha e lavandaria.

**Estimado a partir do modelo.** Cada linha diz a sua conta na coluna «Origem da quantidade»:

| Trabalho | Conta |
|---|---|
| Abraçadeiras de água e gás | Uma por metro até Ø25, 1,5 m até Ø50, 2 m acima |
| Abraçadeiras de esgoto e pluvial | 10 diâmetros nos horizontais, 50 cm no mínimo; 2 m nos verticais |
| Suportes de conduta | De 2 em 2 m |
| Isolamento | Todo o tubo de água quente |
| Vala e areia | 20 cm de cada lado do tubo, à profundidade a que está; 10 cm de areia por baixo e por cima |
| Escavação de caixas e reservatórios | 30 cm livres à volta |
| Passagens | Cada parede, laje ou cobertura que um tubo atravessa no modelo |
| Roços | Metros de tubo e de tubo eléctrico dentro das paredes |
| Condutores | 3 por circuito, ao longo do tubo desenhado; sem tubo, ao longo do percurso previsto |
| Cabos de dados e televisão | Uma ligação por ponto até ao bastidor |
| Caixas de aparelhagem | Uma por tomada, interruptor e ponto de telecomunicações |
| Ensaios, arranque, transporte | Um ensaio por rede, um arranque por aparelho, um transporte por obra |
| Manutenção | Aparelhos de água quente, reservatórios, bombas, caixas, calhas, climatização, painéis e gás, uma vez por ano |

**Preços.** O programa não traz preços nem os sugere. Aceita «12,50», «12.5», «1 250,00 €». «1.250» é recusado com uma pergunta, porque pode ser mil duzentos e cinquenta ou um e um quarto. As curvas,
os tês e as reduções contam como incluídos no preço do tubo, a não ser que tenham preço próprio.

| Conta | Fórmula |
|---|---|
| Artigo | quantidade · (material + mão de obra) |
| Desperdício | % só do material do que se mede em metros |
| Imprevistos | % de (artigos + desperdício) |
| IVA | % de (artigos + desperdício + imprevistos) |

Um artigo sem preço nunca vale zero: fica por somar, e o total diz quantos faltam. Sem nenhum preço não há total. A moeda é a do país do projecto (€ em Portugal, CVE em Cabo Verde); noutro país, só o número.

**Ficheiros.** A tabela exporta para XLSX, CSV e JSON. «Trazer preços…» lê os mesmos formatos pelas colunas «Artigo», «Material» e «Mão de obra». Um preço que não é número fica de fora, e é dito; de dois
preços diferentes para o mesmo artigo fica o primeiro, e é dito. Os preços de artigos que o projecto não tem ficam guardados.

**Alternativas (§7-F).** Cada uma mostra o custo dos tubos, peças, caixas e trabalhos que mudam com o traçado. Só se comparam se todos os tubos de todas elas tiverem preço: sem isso, a que usa o tubo sem
preço parecia a mais barata. O custo não entra na recomendação (pedido §44).

**Onde está.** `core/mep/budget.py` (artigos, estimativas, preços, somas), `model/mep_budget.py` (o que se mede no projecto), `model/mep_budget_commands.py` (os comandos). As tabelas são duas categorias de
`model/schedules.py`, na mesma página das outras: vão para folhas, agrupam-se por capítulo e podem ser copiadas como tabela do projecto.

**No papel.** Só o que se lê numa folha: designação, unidade, quantidade, preços e custo, com os capítulos como títulos e «*» no que é estimado. Uma tabela mais alta do que a folha continua em colunas lado a
lado (0.732). A casa medida abaixo cabe num A3, em três colunas. Se nem assim couber, uma folha **nova** toma o papel seguinte que a leve, até A0 (`sheets.paper_for`, para todas as tabelas); numa folha que
já existe o papel é o que lá está, e muda-se em «Editar tipo…».

**Medido.** Casa de dois pisos com todas as redes: 84 artigos, medidos em 0,4 a 1,1 s. Escrever um preço não mede outra vez: menos de 10 ms. A tabela só se mede quando alguém a abre.

**Fica por prever, e é dito.** Interruptores diferenciais, terra, ramais das redes públicas, taxas e projectos.

**Por fazer deste ponto.** Vida útil dos componentes; custo de energia; caudal de compras por fornecedor; subpreços por zona da obra.

## 7-T. Zonas técnicas (0.746)

Pedido §4, §11, §13, §41, §42 e §57. Uma zona é uma parte do edifício de que o arquitecto diz alguma coisa às redes: um contorno em planta entre duas alturas, com um tipo, uma regra e as redes a que se
refere (nenhuma escolhida: todas).

| Tipo | Regra de partida | Altura de partida |
|---|---|---|
| Courette | Preferencial | Todos os pisos |
| Tecto falso, corredor | Preferencial | Só junto ao tecto |
| Parede técnica, galeria técnica | Preferencial | Do chão ao tecto |
| Pavimento técnico | Preferencial | Alturas próprias |
| Compartimento de equipamentos | Permitida | Do chão ao tecto |
| Zona exterior | Permitida | Debaixo do chão |
| Caixa de escadas, zona corta-fogo, outra | Condicionada | Do chão ao tecto |
| Espaço de manutenção | Condicionada | Alturas próprias |
| Elemento protegido | Proibida | Do chão ao tecto |
| Passagem obrigatória | Passagem obrigatória | Do chão ao tecto |

**Regras.** Entram no custo que o traçado já usava (`core/mep/routes.py`), em metros de tubo:

| Regra | O que muda no traçado |
|---|---|
| Permitida | O programa deixa de evitar o sítio (o meio de uma sala, um quarto, uma escada) |
| Preferencial | O mesmo, e cada metro fora dela custa mais 1,5 m, nos pisos onde essa rede tem uma |
| Condicionada | Cada metro custa mais 12 m: só se a volta for maior. É sempre dito |
| Proibida | Nenhum percurso entra: sem outro caminho, o troço fica por fazer, e é dito. Um tubo vertical só lá fica se não houver outro sítio, e é dito como erro |
| Reservada | Preferencial para as redes escolhidas, proibida para as outras |
| Passagem obrigatória | O tubo que traz a água ou o gás, e o colector dos esgotos, passam por lá |

Um reservatório, uma bomba ou um armário de gás não ficam numa zona proibida nem num espaço de manutenção. A entrada da água e a do gás procuram um lado que não atravesse uma zona proibida.

**Courettes.** Cada tubo vertical tem o seu lugar dentro dela, afastado dos outros, para a primeira rede não ocupar o lugar da seguinte (pedido §42). Uma prumada vai para a courette até 6 m das louças, se
os ramais não ficarem muito mais compridos (8 m de custo). As louças do piso mais baixo só usam a courette quando já lá desce uma prumada e ela está a 60 cm do compartimento, ou quando o compartimento por
cima deles vai para lá. A água sobe na courette por onde descem os esgotos dos mesmos compartimentos, até 6 m, ou noutra até 3 m. O gás só sobe numa courette que o nomeie. Um ambiente chamado «Courette», «Ducto», «Shaft» ou «Prumada» conta como courette, e os que estão uns sobre os outros contam como uma só.

Em cada courette há um só tubo vertical de água fria, e um só de água quente, para todos os compartimentos que serve, também quando sobe e desce a partir de um piso do meio (0.747, §7-A). O lugar é
escolhido entre todos os da courette, de 2,5 em 2,5 cm: conta o que o tubo atravessa, se o tubo de cada compartimento segue a direito a partir dele, se fica em cima do tubo de outro compartimento e se fica no
caminho de um ramal dos esgotos. A prumada dos esgotos afasta-se 10 cm da água que corre pela parede, ou o mais que a courette deixar.
Quando a coluna de água fica no prolongamento do tubo de um compartimento, sobe da ponta desse tubo.

O preço de cada lugar (0.747) tem dois degraus: passar mesmo ao lado de um tubo custa entre 3 e 6 m, tanto mais quanto mais perto; tocar-lhe custa outros 12 m. Conta como tocar menos de 4 cm ao eixo do tubo de
outro compartimento, 5 cm ao de um ramal de lavatório, duche ou cozinha, e 8 cm ao de uma sanita. De dois lugares iguais fica o do lado de onde a água vem, para o tubo que lá chega não passar em frente dos outros.

**Propor courettes** (`doc.mep.zones.propose`). Junta as louças que estão umas sobre as outras (as mesmas prumadas da §7-A). Para cada grupo:

1. O tamanho por dentro sai dos tubos: o diâmetro de cada um com o isolamento, 5 cm entre eles e até às faces, lugar para mais um de 5 cm, arredondado a 5 cm. Com três ou mais tubos prefere duas filas (cerca de 35 × 30 cm) e tenta depois uma só (cerca de 55 × 20 cm).
2. Procura-se em cada canto dos compartimentos um rectângulo desse tamanho que caiba em todos os pisos, os mais perto dos esgotos primeiro. Dos que cabem, ensaiam-se até 12 com o traçado dos esgotos, e fica o
   primeiro que serve todos os compartimentos do grupo, ou o que serve mais. Um grupo que uma courette já proposta serve não recebe outra.
3. Não pode ficar em frente de uma porta (80 cm) ou de uma janela (30 cm), nem sobre uma louça, um móvel, um pilar, uma viga, uma escada, um elevador ou outra courette. Atravessar um quarto de outro piso é
   possível, custa mais e é dito.
4. Se couber, fica reservada como zona. Se não couber, diz-se, piso a piso, o que está no caminho e quantos centímetros faltam. Nada da arquitectura muda (pedido §13).

Num edifício com várias habitações propõe também uma de 60 × 25 cm na circulação comum, para electricidade e telecomunicações. Louças só no piso mais baixo não pedem courette. Correr outra vez refaz as que o
programa propôs; a que o arquitecto mudou fica como ele a deixou.

**Verificar** (`doc.mep.zones.state`). Lê todas as redes desenhadas, feitas pelo programa ou à mão:

| Aviso | Nível |
|---|---|
| Tubo em zona proibida, ou reservada para outra rede | Erro |
| Courette cheia (os tubos com 5 cm de folga passam da área); quase cheia a partir de 70 % | Erro · aviso |
| Courette sobre um pilar, uma viga ou uma fundação | Erro |
| Tubo em zona condicionada ou corta-fogo; rede numa courette que não é para ela | Aviso |
| Rede que não passa pela passagem obrigatória | Aviso |
| Tubo de queda a menos de 3 m de uma courette e fora dela | Aviso |
| Gás, electricidade ou telecomunicações na mesma courette que a água | Aviso |
| Espaço de manutenção ocupado; menos de 2,20 m livres por baixo de um tecto técnico | Aviso |
| Lajes atravessadas pela courette | Nota: a abertura é do engenheiro de estruturas |

O painel mostra ainda com que o programa conta sem nenhuma zona: corredores, quartos e salas, escadas, elevadores, paredes resistentes, pilares e vigas.

**Onde fica.** Cada zona é um `IfcSpatialZone` do piso onde foi desenhada («ZONA_TECNICA», com `ZonaTecnica` em ArqSynth_Parametros): um espaço, como os ambientes, e nunca um elemento. Não entra nas tabelas,
nos cortes, no orçamento nem nos conflitos. Desfaz-se e refaz-se com Ctrl+Z e Ctrl+Y, vai no ficheiro IFC e acompanha os pisos: se um piso muda de cota, a zona muda com ele; se o piso é apagado, só ficam as de todos os
pisos. Um ficheiro IFC2X3 não tem esta entidade, e a zona é recusada com essa razão.

**Uma zona não mexe em tubos.** As redes só mudam quando forem geradas outra vez, e o programa diz isso em cada alteração.

**Na vista e no papel.** Com o painel aberto, as zonas vêem-se em planta e em 3D na cor da sua regra. Fechado o painel, a vista fica como estava. Nas plantas das redes, as courettes, os compartimentos de
equipamentos, as galerias e os espaços de manutenção daquela rede saem a tracejado, com o nome e a legenda, em todos os formatos (camada `ZONAS_TECNICAS` no DXF).

**Onde está.** `core/mep/zones.py` (regras, lugares na courette, tamanhos), `ifc/tech_zones.py` (o que se guarda), `model/mep_zones.py` (leitura, verificação, propostas), `model/mep_zones_commands.py`,
`tools/tech_zone.py`, `ui/mep_zones.py` e `render/tech_zones.py`.

**Medido.** Casa de teste do dono: ler e verificar 0,07 s, mudar uma zona 0,01 s, propor courettes 0,8 s. Sem zonas no projecto, o traçado das redes é o de antes: comparado com a 0.744 em 140 prédios, igual em todos.

**Ensaiado.** Blocos ao acaso, de um a três módulos e de dois a quatro pisos, direitos e rodados, com courettes e zonas: 240 prédios com o termoacumulador no piso mais baixo ou no mais alto, sem tubos da mesma
rede a cruzarem-se, sem água em cima de uma prumada e sem compartimentos por servir (18 deles ficam em `tests/test_mep_zones_core.py`).
Com o termoacumulador em qualquer piso (0.747): 425 prédios, com e sem courettes, sem nenhum cruzamento nem compartimento por servir; 263 com a água a entrar em qualquer piso, igual (`tests/test_mep_middle.py`).

**Por fazer deste ponto.** Electricidade, telecomunicações, climatização e energia solar são verificadas, mas o traçado delas não segue as zonas. As caleiras e os tubos de queda da chuva também não. As
paredes da courette, a porta de visita e as aberturas nas lajes não são desenhadas. As zonas corta-fogo são só as que o arquitecto desenhar.

## 7-U. Mover um tubo à mão (0.750)

Pedido do dono (2026-12-24): «Permite edição manual?», e «Sim» a corrigi-la. Até à 0.749, mover um tubo abria-lhe as ligações, e mudar a cota do eixo levava tudo o que estivesse ligado, incluindo
louças, esgotos e termoacumulador.

**As regras**, por esta ordem:

1. **Um tubo mantém a direcção.** Movido, leva as pontas dos que lhe estão ligados. Cada um deles cresce ou encolhe na sua própria linha; só se desloca pela parte do movimento que não consegue absorver
   assim, e passa essa parte ao seguinte. Um tubo de tecto movido para o lado só estica os que o cruzam; subido, leva os horizontais ligados a ele até aos verticais, que crescem.
2. **O que não é tubo fica.** Louças, aparelhos, quadros, grelhas, bocais, caixas e depósitos. O tubo que acaba num deles não se desloca: faz-se um **desvio**, um troço atravessado com uma curva em cada
   ponta (num esgoto, duas de 45° em cada ponta e pelo menos 1 % de queda). Se o tubo não tiver canto próprio, é cortado perto da ponta.
3. **Um esgoto roda.** O ramal vai a direito da louça ao tubo de queda; quando este se move, o ramal roda à volta da ponta da louça, com a pendente que tinha. O tê do tubo de queda sobe ou desce o que
   for preciso. Se tiver de mudar, a pendente fica entre 1 % e 4 % (ou entre os valores que já tinha), e o ramal não roda mais de 31°. Quando outro esgoto entra a meio, os troços em linha rodam como um só e
   o que entra acompanha. Também roda o tubo de água que já chegava enviesado à louça, como o de um duche.
4. **Um troço curto entre dois cantos** que ficaria sem comprimento é refeito para o outro lado, se os cantos ficarem afastados o suficiente para duas curvas.
5. **O que está em linha** (uma redução, dois troços do mesmo tubo) é empurrado quando o tubo ficaria com menos de 2 cm.
6. **Um tubo inclinado movido na horizontal** sobe ou desce até 10 % do movimento, se isso bastar para os vizinhos ficarem na sua linha.
7. **O troço nivelado à saída da louça** não cresce além de 30 cm: seria um esgoto sem queda (o mesmo limite de «Verificar conectividade»). Um esgoto que já estava desenhado nivelado cresce à vontade.

Entre as soluções possíveis escolhe a que tem menos desvios, depois menos tubos rodados, depois menos tubos deslocados. O cálculo só olha para os tubos a que o movimento chega.

**Quando não dá.** Nada muda, e a mensagem diz qual é o tubo e, quando se sabe, quanto pode andar ou quanto é preciso que ande. Se depois de tudo feito alguma ligação ficasse aberta mais de 1 mm, o
movimento é anulado.

**Registos e válvulas** vão com o tubo e ficam à altura (ou à distância) em que estavam, mesmo que o tubo cresça para esse lado. Os desvios entram no sistema do tubo e, num circuito eléctrico, no circuito.

**O que se moveu é do arquitecto; o que foi atrás continua a ser do programa.** A rede fica «alterada à mão» (A45): gerar outra vez não a desfaz. Mas se depois se mover uma louça, «Atualizar instalações»
refaz o ramal dela até ao tubo onde ele ficou, mesmo que esse ramal tenha rodado ou andado atrás de outro. Só não mexe no ramal que o próprio arquitecto moveu, e di-lo; «Incluir os meus ramais» muda isso. Um
esgoto que já não caiba com a pendente fica como estava, e a louça é dita. (Na marca do tubo, `f` diz onde ficou ao ir atrás: `model/pipe_follow.mark`.)

**Vale para** tubos, condutas e tubos de electricidade, do programa ou desenhados à mão, com «Mover» e «Alinhar», com «Cota do eixo» e «Comprimento» nas Propriedades, e pelas ferramentas
externas. Pode mover-se uma curva, um tê, vários tubos, ou tubos e louças juntos.

**Onde está.** `core/pipe_moves.py` (o cálculo, só pontos e direcções), `ifc/pipe_follow.py` (leitura da rede e o que se refaz nela), `model/pipe_follow.py` (as recusas em palavras).

**Medido.** Um tubo de água: cerca de 60 ms. Um tubo de queda com os seus ramais: 0,7 s numa casa; num edifício de dois pisos com saída à rua, 0,65 s em média e 1,4 s no pior caso.

**Ensaiado.** Redes ao acaso só no cálculo (400, `tests/test_pipe_moves.py`) e redes geradas em casas ao acaso, de um e dois pisos: 46 casas, 414
movimentos seguidos de 5 a 30 cm em qualquer direcção, de um tubo, de vários ou de uma curva. 200 foram feitos e 214 recusados com a razão; nenhuma ligação aberta, nenhuma louça fora do sítio, IFC sempre válido.
Um tubo de água movido 5 cm para o lado acompanha em 82 a 94 % dos casos, e mudar-lhe a cota em todos; um tubo de queda, 85 a 91 %; um esgoto junto às louças, 20 a 50 %, porque as saídas estão a uma altura
certa. O mesmo ensaio em redes de gás, pluviais, colectores, rega, condutas e tubos eléctricos.

## 7-V. Mover uma louça: os tubos vão com ela (0.752)

Até à 0.751, mover uma louça deixava os tubos para trás até se carregar em «Atualizar instalações». Agora acompanham no mesmo passo, e um só desfazer repõe tudo.

**Como**, para cada ligação da louça (água fria, água quente, esgoto):

1. **O ramal estica.** Os tubos são os mesmos, mais compridos, mais curtos ou deslocados, pelas regras da §7-U. Só se aceita se nada mais sair do sítio: o tubo de onde o ramal vem pode crescer, não pode
   andar.
2. **Se não servir, o ramal é feito de novo,** até ao mesmo tubo e com o diâmetro que tinha. Isto só vale para ramais do programa. Um esgoto volta ao ponto do tubo de queda onde entrava, se ainda lá chegar com
   pelo menos 1 % de queda.
3. **Primeiro tenta-se sem atravessar nada.** Se o único caminho passar por outra peça, os tubos ficam ligados e o aviso diz qual é. Uma laje não conta.

**O que é dito**, num balão na vista com o botão «Atualizar instalações»:

| O que aconteceu | O que se vê |
|---|---|
| Os tubos acompanharam, sem atravessar nada | Nada: não há o que dizer |
| Acompanharam, mas passam por dentro de outra peça | Quais |
| A água passou a ir mais de 1 m à altura das torneiras | Quantos metros. É um caminho curto, mas costuma atravessar a frente das outras louças |
| Um ramal não pôde acompanhar | Porquê: a rede está trancada, um tubo não tem comprimento, o esgoto ficaria a subir… |

**A louça vai sempre para onde foi posta.** O que não acompanha fica como estava, por ligar, e conta como desatualizado no Centro MEP e em «Coordenação».

**O que é do arquitecto.** Um tubo desenhado ou movido à mão pode esticar, mas nunca é apagado nem refeito. Numa rede trancada nenhum tubo se mexe.

**Continua em dia.** Uma louça que levou os seus tubos não pede actualização: a rede é comparada com a louça onde estava quando foi gerada (marca `AutoMEPSeguiu`). Se os tubos atravessam alguma peça, a rede
fica «por atualizar» até isso se resolver.

**Vale para** louças, termoacumulador e máquinas ligadas a águas e esgotos, com «Mover», «Rodar», «Alinhar», cotas e as ferramentas externas. Até 20 de cada vez; acima disso esperam por «Atualizar instalações».
**Não vale para** reservatórios, bombas, gás, condutas e linhas de frio, nem para mudar uma louça de piso.

**A entrada de água fica onde está.** «Atualizar instalações» podia refazer a rede com a entrada noutro ponto da fachada, só porque uma louça se moveu. Agora tenta primeiro a entrada que existe (ou até 30 cm
dela) e só procura outra se essa der cruzamentos ou deixar de servir. Medido em 62 actualizações: a entrada mudava em 18, agora em 2, com o mesmo número de cruzamentos.

**Corrigido no gerador.** Uma descida de água que ficaria a menos de 8 cm da torneira, sem ser por cima dela, vai agora um pouco mais adiante no tubo. Antes, esse tubo era posto de parte (e a água vinha de
mais longe), ou a descida ficava ligada com uma folga de até 5 cm por desenhar. Em 71 casas ao acaso com louças a várias distâncias da parede, os cruzamentos desceram de 81 para 68 e nenhuma piorou.

**Onde está.** `model/fixture_follow.py`; o esticar em `core/pipe_moves.py` e `model/pipe_follow.py`; o refazer em `model/mep_update.py` (`_Branches`); os avisos em `ui/mep_watch.py`.

**Medido.** Mover uma louça com os seus tubos: cerca de 0,3 s numa casa, até 0,9 s no pior caso. O detector de colisões ficou um terço mais rápido, com as mesmas respostas em 3026 pares ao acaso.

**Ensaiado.** 185 movimentos em 30 casas ao acaso, de um e dois pisos, de 5 a 80 cm, em qualquer direcção ou rodando: em 82 % os tubos acompanharam sem nada a dizer; em 15 % ficaram ligados com aviso; em 3 %
algum ficou para trás, com a razão. Nenhum cruzamento novo ficou por dizer, e desfazer repôs sempre tudo. Ao longo da parede quase sempre dá; 10 a 20 cm para fora da parede é o mais difícil, porque os tubos verticais
estão logo à frente dela. Nos casos com aviso, «Atualizar instalações» deixou a rede sem cruzamentos em 21 de 30.

## 7-X. Alçados, cortes e pormenores das instalações (0.753)

Até à 0.752, as folhas das redes tinham plantas, esquemas e isometrias. Faltava ver as redes de frente, contra a parede onde vão ser feitas. Chegam três desenhos, todos com águas, esgotos e gás juntos, sobre o
edifício em cinzento.

| Desenho | O que mostra | Escala |
|---|---|---|
| **Alçados técnicos**, compartimento a compartimento | Uma planta do compartimento com a letra de cada parede, e um alçado de cada parede com louças ou aparelhos encostados. Os tubos veem-se como se nada os tapasse. Em cada ligação: a rede, o diâmetro e a altura do eixo acima do piso. A distância de cada louça aos cantos, cotada | 1:25, ou 1:50 |
| **Cortes técnicos** T1, T2… | Os tubos verticais, de cima a baixo. De cada um: o diâmetro, de que altura a que altura vai, e as alturas em que atravessa cada laje, teto falso, cobertura, viga ou fundação | 1:50, 1:100 ou 1:200 |
| **Pormenores de ligação** | Uma louça de cada tipo, de frente e de lado, só com os tubos dela; e uma caixa de visita cortada, com as soleiras de cada tubo e a lista das medidas de todas | 1:10, 1:20 ou 1:25 |

**Como se escolhe**

| | |
|---|---|
| Paredes | As que têm uma louça ou um aparelho encostado (a 25 cm ou menos), dentro de um compartimento. As letras são as mesmas dos alçados interiores |
| Louças sem alçado | As que não têm compartimento à volta, ou não estão encostadas a uma parede dele. São ditas ao fazer as folhas |
| Cortes | Um corte junta os tubos verticais que estão até 4 m uns dos outros ao longo da parede e até 60 cm para a frente ou para trás. Cada tubo vertical aparece num só corte. Olha-se do lado que tem menos à frente |
| Lugar do corte | Nas plantas de cada rede aparece a marca T1, T2…, desde que o corte esteja numa folha |
| Pormenor | A ligação mais repetida no projeto. O desenho diz quantas são iguais: «Ligação igual no modelo: 3 de 4» |

**De onde vem cada coisa.** Alturas e atravessamentos são medidos no modelo; diâmetros e pendentes são os do cálculo (§7-B). O desenho não calcula nada e não fica guardado: é feito do modelo de cada vez que se vê ou se
imprime. Um tubo atravessa uma laje inteira, da face de baixo à de cima, contando com a largura dele: um tubo com o eixo à beira de uma sapata, mas que lhe toca, é dito.

**O que é dito em vez de inventado**

- Onde um tubo sobe um piso e o modelo não tem laje: «Piso 1 (+3,00): sem laje no modelo neste ponto».
- Os sifões não estão no modelo: o pormenor diz que são precisos e que o programa não os desenha.
- As aberturas nas lajes ficam por aprovar por quem calcula a estrutura. O corte dá as alturas, não abre nada (§40 do pedido).
- O estado do cálculo e «proposta conceptual», em todos.

**Folhas.** «Folhas das redes», em «Desenhos»: «Todos» inclui agora estes três; «Só alçados das paredes com louças», «Só cortes pelos tubos verticais» e «Só pormenores de ligação» fazem um de cada vez. Os desenhos de um
compartimento vão juntos e à mesma escala. Os pormenores vão todos à mesma escala, pelo menos dois por folha. A escala pedida no formulário vale só para as plantas e as isometrias. Pedidos por rede («Águas»,
«Esgotos», «Gás»), só saem os que têm alguma coisa dessa rede, e só se forem pedidos pelo nome.

**Seguem o projeto.** Mover uma louça muda as cotas e as alturas do alçado dela. Com a folha aberta, «Atualizar desenhos (o modelo mudou)» mostra a mudança, como nas outras folhas. Um compartimento apagado tira os seus
alçados das folhas na vez seguinte em que se fizerem.

**Em ficheiro.** PDF, SVG e DXF. No DXF, o contorno das peças de cada rede fica numa camada própria (`…_PECAS`), as cotas de nível em `PISOS`, as louças em `LOUCAS` e as marcas dos cortes em `CORTES`.

**Onde está.** `core/mep/side.py` (o plano vertical, o que um tubo atravessa, que tubos entram em cada corte; puro), `model/mep_cuts.py` (os desenhos), `model/mep_sheets.py` (as folhas).

**Medido.** Entre 0,1 e 1,5 s por desenho. As folhas todas de um prédio de 3 pisos com 2 fogos por piso (12 compartimentos com louças) levam cerca de 8 s; sem os desenhos novos levavam 3 s.

**Ensaiado.** 29 casas ao acaso, de um a três pisos, direitas e viradas, com lajes, tetos falsos e coberturas: 358 desenhos. As 296 alturas escritas foram comparadas com as ligações no ficheiro, e os 108
atravessamentos com um cálculo à parte, feito com volumes. Nenhum diferente. Nenhuma palavra ficou por escrever à escala da folha.

## 7-Y. Tubos e condutas da climatização (0.754)

Até à 0.753, «Gerar climatização e extração» punha as unidades e dizia que faltavam os tubos. Agora desenha-os no mesmo passo de desfazer.

| Linha | De onde a onde | Por onde vai |
|---|---|---|
| **Tubos de cobre** (líquido e gás, lado a lado) | Da unidade interior à sua unidade exterior, cada um na sua ligação | Atravessa a parede atrás da unidade e desce pela fachada, ou sobe à cobertura plana. Evita os ambientes; quando passa por um, vai encostado à parede e ao tecto |
| **Condensados** (Ø25) | Da unidade interior ao pé da fachada | Sempre a descer, 1 % nos troços deitados. Viram com duas curvas de 45°, como os esgotos |
| **Conduta de extração** (Ø125) | Da boca de extração ao exterior | Por cima do tecto falso, e sai por uma parede ou pela cobertura. Nunca à vista num ambiente |

**Como se escolhe o caminho** (`core/mep/space.py`). O edifício é lido como volumes: paredes, lajes, vigas, pilares, portas e janelas, ambientes, o espaço por cima dos tectos falsos, o mobiliário e os equipamentos, e os
tubos das outras redes. De todos os caminhos em esquadria que não tocam em nada, fica o mais barato: comprimento, curvas e um preço por metro consoante o sítio (dentro de uma parede, através de uma laje, num quarto).
Portas, janelas, vigas e pilares nunca se atravessam. Entre duas curvas há sempre o troço que as peças pedem. O mesmo modelo dá sempre o mesmo resultado.

**Regras** (`core/mep/hvac_lines.py`)

- O diâmetro do cobre é o corrente para a classe da unidade. Não é um cálculo: quem o confirma é o fabricante.
- Os condensados não se ligam ao esgoto: isso pede um sifão, que é decisão do técnico. A ponta fica aberta a 12 cm do chão, e é dito.
- Os condensados de um piso que descem por cima dos de outro juntam-se num só tubo.
- Numa conduta com ar a mais de 3 m/s, é dito.
- **Nenhum furo é feito no modelo.** O resultado diz quantas paredes, paredes resistentes e lajes são atravessadas.
- O que não tem caminho não é desenhado, e diz-se porquê: sem caminho livre, sem espaço para as curvas, tecto falso baixo de mais, unidade exterior solta.

**Seguem o projecto**

- «Atualizar instalações» refaz as linhas quando uma unidade muda, ou quando outra rede passa a ocupar o caminho.
- Mover um tubo à mão: fica onde o pôs, e o programa não o volta a fazer. Trancar uma linha guarda também as duas unidades dela, e não mexe em nenhuma outra.
- Apagar uma linha: não volta enquanto a unidade for a mesma.
- Um projecto com climatização anterior à 0.754 não ganha tubos sozinho: é preciso correr «Gerar climatização e extração» outra vez.

**Também em:** Centro MEP (metros de tubo de cada unidade), «Estado da climatização», planta de climatização nas «Folhas das redes» (um tubo a prumo é um círculo pequeno), medições e orçamento, zonas técnicas,
«Verificar incompatibilidades».

**Onde está.** `core/mep/space.py` (o caminho a três dimensões; puro), `core/mep/hvac_lines.py` (as regras; puro), `model/mep_hvac_lines.py` (ler o edifício, traçar, desenhar, manter).

**Medido.** Uma casa pequena: 1 a 3 s com as unidades; até 8 s num prédio de três pisos.

**Ensaiado.** Casas ao acaso de um a três pisos, direitas e viradas, com e sem tectos falsos, cobertura plana ou inclinada, com e sem as outras redes, conferidas por um cálculo à parte: nenhuma linha atravessa outra
peça nem uma janela, e nenhum condensado sobe. Ficou por desenhar uma conduta, num canto de instalação sanitária sem espaço, e é dito. Cada linha foi trancada, apagada e movida, uma a uma.

**Por fazer deste ponto do pedido.** Grelhas de insuflação, tratamento de ar, sistemas centrais, escolha do ventilador e da grelha exterior, isolamento e perdas de carga, e a linha seguir uma zona técnica.

## 8. Automações do grupo

| Automação | Comando | Estado |
|---|---|---|
| Configurar instalações | `doc.mep.configure` | **Testada (0.722)** |
| Analisar necessidades técnicas | `doc.mep.needs` (só leitura) | **Testada (0.722)** |
| Verificar conectividade | `doc.mep.connectivity` (só leitura) | **Testada (0.722)** |
| Verificar incompatibilidades | `doc.mep.clashes` (só leitura) | **Testada (0.722)** |
| Gerar águas e esgotos (todos os pisos) | `doc.mep.water.generate` (com ensaio) | **Testada (0.723)** |
| Trancar · Destrancar as redes selecionadas | `doc.mep.water.lock` | **Testada (0.723)** |
| Tirar as redes automáticas | `doc.mep.water.clear` | **Testada (0.723)** |
| Pré-dimensionar redes | `doc.mep.size` (com ensaio); também no fim de «Gerar águas e esgotos», se ligado | **Testada (0.724)** |
| Estado das redes | `doc.mep.state` (só leitura) | **Testada (0.724)** |
| Gerar eletricidade e luz (todos os pisos) | `doc.mep.electric.generate` (com ensaio) | **Testada (0.725)** |
| Estado da eletricidade | `doc.mep.electric.state` (só leitura) | **Testada (0.725)** |
| Trancar · Destrancar pontos e equipamentos (até à 0.732, «pontos elétricos») | `doc.mep.electric.lock` | **Testada (0.725, 0.733)** |
| Tirar a eletricidade automática | `doc.mep.electric.clear` | **Testada (0.725)** |
| Botão «Abrir o Centro MEP» (com qualquer automação do grupo) | painel; `doc.mep.overview` (só leitura) | **Testada (0.726)** |
| Atualizar instalações (0.728) | `doc.mep.update` (com ensaio), `doc.mep.size`, `doc.mep.clashes`; também no aviso da vista e no Centro MEP | **Testada (0.728)** |
| Comparar alternativas das redes (0.729) | `doc.mep.alternatives` (só leitura), com janela própria; `.keep` e `.forget`; «Prioridade» em «Gerar águas e esgotos» | **Testada (0.729)** |
| Reservatório e bomba (0.730) | `doc.mep.supply.options` ou `doc.mep.supply.place` seguido de `doc.mep.water.generate`, `doc.mep.size` e `doc.mep.supply.state` (com ensaio); `doc.mep.supply.data` nas Propriedades | **Testada (0.730)** |
| Esgotos até à rua (0.731) | `doc.mep.configure`, `doc.mep.water.generate`, `doc.mep.sewer.chambers` (só com «Incluir os meus tubos»), `doc.mep.size` e `doc.mep.sewer.state` (com ensaio); `doc.mep.sewer.chamber` nas Propriedades | **Testada (0.731)** |
| Folhas das redes (0.732); com alçados, cortes e pormenores (0.753) | `doc.mep.sheets` (com ensaio) | **Testada (0.732, 0.753)** |
| Aspeto das redes no papel (0.732) | `doc.mep.look` (com ensaio) | **Testada (0.732)** |
| Gerar telecomunicações (0.733) | `doc.mep.telecom.generate` (com ensaio) | **Testada (0.733)** |
| Estado das telecomunicações (0.733) | `doc.mep.telecom.state` (só leitura) | **Testada (0.733)** |
| Tirar outras instalações automáticas (0.733) | `doc.mep.made.clear` | **Testada (0.733)** |
| Calcular cargas térmicas (0.734) | `doc.mep.hvac.loads` (só leitura) | **Testada (0.734)** |
| Gerar climatização e extração (0.734); com tubos e condutas (0.754) | `doc.mep.hvac.generate` (com ensaio) | **Testada (0.734, 0.754)** |
| Estado da climatização (0.734) | `doc.mep.hvac.state` (só leitura) | **Testada (0.734)** |
| Gerar energia solar (0.735) | `doc.mep.solar.generate` (com ensaio) | **Testada (0.735)** |
| Estado da energia solar (0.735) | `doc.mep.solar.state` (só leitura) | **Testada (0.735)** |
| Gerar rede de gás (0.736) | `doc.mep.gas.generate` (com ensaio) | **Testada (0.736)** |
| Estado da rede de gás (0.736) | `doc.mep.gas.state` (só leitura) | **Testada (0.736)** |
| Detalhar as peças das redes (0.739) | `doc.mep.pieces.generate` (com ensaio); também no fim de «Gerar águas e esgotos», se ligado | **Testada (0.739)** |
| Pôr um registo no tubo (0.739) | `doc.mep.pieces.add`; também nas Propriedades de um tubo | **Testada (0.739)** |
| Estado das peças (0.739) | `doc.mep.pieces.state` (só leitura) | **Testada (0.739)** |
| Gerar águas pluviais (0.741) | `doc.mep.rain.generate` (com ensaio); `doc.mep.rain.gutter` nas Propriedades | **Testada (0.741)** |
| Estado das águas pluviais (0.741) | `doc.mep.rain.state` (só leitura) | **Testada (0.741)** |
| Aproveitar a água da chuva (0.743) | `doc.mep.rain.generate` (com ensaio); `doc.mep.rain.tank` nas Propriedades | **Testada (0.743)** |
| Medições e orçamento das redes (0.744) | `doc.mep.budget` (só leitura); `doc.mep.budget.price`, `.rate` e `.prices` nas tabelas | **Testada (0.744)** |
| Definir zonas técnicas (0.746) | `doc.mep.zones.list` (só leitura), que abre o painel; `doc.mep.zone.add`, `.set` e `.remove` no painel | **Testada (0.746)** |
| Propor courettes (0.746) | `doc.mep.zones.propose` (com ensaio) | **Testada (0.746)** |
| Verificar as zonas técnicas (0.746) | `doc.mep.zones.state` (só leitura) | **Testada (0.746)** |
| O que falta do pedido §4 | — | Ver a §9-A |

## 9. Os passos

| Passo | Versão | Conteúdo | Pedido |
|---|---|---|---|
| 1 | 0.722 | Dados do local, necessidades, grafo comum, conectividade, incompatibilidades | §6–10, §40, §42, §52 |
| ~~2~~ | 0.723 (feito) | Prumadas partilhadas entre pisos e geração das redes de água e esgotos do edifício inteiro, da entrada às louças e das louças à descarga; pendentes; regenerar, trancar, tirar | §11–14, §19, §20, §49 |
| ~~3~~ | 0.724 (feito) | Pré-dimensionar tudo num botão (água, água quente, esgotos, pluviais) com os dados em falta ditos; estados por rede | §15, §18, §23, §52 |
| ~~4~~ | 0.725 (feito) | Tomadas pelo mobiliário, interruptores pela porta, luzes; circuitos por utilização; todos os pisos | §25–28, §32 |
| ~~5~~ | 0.726 (feito) | Painel «Centro MEP»: redes, circuitos, por ligar, conflitos, pendentes; isolar, ocultar, transparente; mapas dos resultados | §53 |
| ~~6~~ | 0.728 (feito) | Actualizar só o que mudou quando uma louça, uma parede, um piso ou um aparelho muda | §43 |
| ~~7~~ | 0.729 (feito) | Perfis de concepção e alternativas comparadas (comprimentos, acessórios, conflitos, pressão, espera); custo por avaliar enquanto o projecto não tiver preços; Sustentabilidade com os passos 8 e 11 | §5, §45, §46 |
| ~~8~~ | 0.730 (feito) | Reservatórios e autonomia; bombagem (requisitos; escolha só com curvas do fabricante) | §16, §17 |
| ~~9~~ | 0.731 (feito) | Ventilação sanitária, caixas de visita, colector até à rua; coluna de ventilação verificada mas não desenhada | §21, §22 |
| ~~10~~ | 0.732 (feito) | Plantas por rede, esquemas verticais e isometrias em folhas; cor, linha e letras de cada rede. Ficam por fazer os cortes técnicos, os pormenores e o orçamento | §50 |
| 11a | 0.733 (feito) | Telecomunicações: dados, televisão, Wi-Fi, intercomunicadores, bastidores; planta própria | §34 |
| 11b | 0.734 (feito) | Climatização: cargas térmicas, unidades interiores e exteriores, extração; plantas próprias. Sem tubos nem condutas | §35 |
| 11c | 0.735 (feito) | Energia solar: painéis e colectores pelo consumo, sombra e produção do ano, inversor e bateria; plantas próprias. Sem cabos nem protecções | §37 |
| — | 0.737 (feito) | Esgotos sem curvas de 90°: duas de 45° (pedido do dono, §7-A) | §39 |
| — | 0.739 (feito) | Peças com a forma das verdadeiras; registos, válvulas, bocas de limpeza e chapéus (pedido do dono, §7-O) | §38, §39 |
| 11d | 0.736 (feito) | Gás: garrafas ou caixa de corte, tubos, torneiras, contadores e diâmetros pelo que os aparelhos gastam; planta, esquema e isometria. Sem ventilação nem fumos | §3, §57 |
| 12 | 0.741 (feito) | Águas pluviais: caleiras, bocais, ralos e tubos de queda até ao chão, pela água de cada beiral (§7-P) | §4, §23 |
| 13 | 0.742 (feito) | Destino das águas pluviais: colectores enterrados, caixas e descarga (§7-Q) | §20, §21, §23 |
| 14 | 0.743 (feito) | Aproveitamento da água da chuva para rega e lavagem: reservatório enterrado, torneiras e rede não potável (§7-R) | §14, §24 |
| 15 | 0.744 (feito) | Medições e orçamento das redes, com os preços do arquitecto; custo das alternativas (§7-S) | §43, §44, §46, §50 |
| 16 | 0.746 (feito) | Zonas técnicas: por onde as redes podem, devem ou não podem passar; courettes propostas e verificação (§7-T) | §4, §11, §13, §41, §42, §57 |
| — | 0.747 (feito) | Água quente a partir de um piso do meio: um só tubo vertical para cima e para baixo, sem cruzamentos (§7-A) | §15, §18 |
| — | 0.748 (feito) | Tubos de água a direito de um compartimento para o do lado; a entrada acertada com a linha do primeiro (§7-A) | §15, §18, §45 |
| — | 0.749 (feito) | Ramais e tubos verticais que não passam uns pelos outros, também com louças diferentes em cada piso (§7-A) | §15, §18, §42, §45 |
| — | 0.750 (feito) | Mover um tubo à mão: os ligados acompanham, as louças ficam, e diz-se quando não pode ser (§7-U) | «Preservar decisões e alterações manuais», editável |
| — | 0.752 (feito) | Mover uma louça leva os tubos dela; a entrada de água fica onde está quando se actualiza (§7-V) | §43, editável |
| 17 | 0.753 (feito) | Alçados das paredes com louças, cortes pelos tubos verticais e pormenores de ligação, em folhas (§7-X) | §50 |
| 18 | 0.754 (feito) | Tubos de cobre, condensados e condutas de extração, desenhados com as unidades (§7-Y) | §35 |

### 9-A. O que o pedido tem e o programa ainda não faz

Os onze passos estão feitos. Falta, por ordem de proximidade ao que já existe:

| Falta | Pedido | O que já há |
|---|---|---|
| ~~Gerar as redes pluviais: caleiras e tubos de queda~~ | §4, §23 | Feito na 0.741 (§7-P) |
| ~~Destino das águas pluviais: caixas, colectores enterrados e descarga~~ | §23 | Feito na 0.742 (§7-Q) |
| ~~Reservatório de aproveitamento da água da chuva e rede não potável~~ | §24 | Feito na 0.743 (§7-R). Sanitas e águas tratadas ficam de fora: pedem autorização |
| ~~Medições e orçamento das redes~~ | §4, §44, §46, §50 | Feito na 0.744 (§7-S). Os preços são do arquitecto |
| ~~Definir zonas técnicas~~ | §4, §11, §13, §57 | Feito na 0.746 (§7-T). Falta a electricidade, as telecomunicações e a climatização seguirem-nas no traçado |
| ~~Cortes técnicos e pormenores das instalações~~ | §50 | Feito na 0.753 (§7-X), para águas, esgotos, pluviais e gás |
| ~~Tubos de refrigerante, condensados e condutas de extração~~ | §35 | Feito na 0.754 (§7-Y) |
| Insuflação, tratamento de ar, sistemas centrais; cabos dos painéis solares | §35, §37 | São ditos como pendentes |
| Segurança contra incêndios | §36 | O pedido só quer «suporte futuro» e revisão especializada. O programa já tem extintores, detectores e botoneiras (0.641) e os caminhos de evacuação, fora do AutoMEP |
| Sistemas inteligentes e outras | §57, fase 6 | Nada |

## 10. Limitações conhecidas (0.754)

- **Tubos e condutas da climatização** (0.754, §7-Y): vão sempre em esquadria com o edifício; numa fachada curva ou enviesada podem não ter caminho, e é dito. Os furos em paredes e lajes não são feitos nem verificados.
  O programa não verifica o comprimento e o desnível que o fabricante permite, a carga de gás, o isolamento, o ruído nem a pressão do ventilador. A conduta termina na face da parede ou acima da cobertura, sem grelha nem
  chapéu. A ponta dos condensados fica por ligar. Uma unidade exterior solta no terreno, longe de uma parede, não recebe tubos. Uma conduta sem tecto falso não é desenhada. As linhas contornam as zonas técnicas proibidas
  mas não procuram as recomendadas.
- **Alçados, cortes e pormenores** (0.753, §7-X): só águas, esgotos, pluviais e gás; não há alçados de electricidade, telecomunicações nem climatização. Uma louça no meio de um compartimento, ou sem compartimento à volta,
  não tem alçado, e é dito. Uma louça encostada a uma parede curva também não. As louças e máquinas trazidas de outros programas aparecem, mas não têm alçado próprio: o ficheiro não diz qual é a face de trás. A numeração
  T1, T2… segue a ordem dos tubos verticais: juntar um tubo de queda pode mudar o número dos outros cortes. As vigas e as sapatas atravessadas são ditas, não verificadas. As caixas pluviais têm pormenor; as caleiras e os
  reservatórios não.
- **Mover uma louça** (0.752, §7-V): 10 a 20 cm para fora da parede, os tubos ficam muitas vezes ligados mas a atravessar outros, e é dito. «Atualizar instalações» resolve a maior parte, não todos. O diâmetro não é
  recalculado sozinho. Mudar a louça de piso não leva os tubos.
- **Mover um tubo à mão** (0.750, §7-U): rodar um tubo não leva os que lhe estão ligados. O programa não procura outro caminho nem impede que o tubo
  movido passe por outro ou saia da parede: diz-se em «Verificar incompatibilidades». Um esgoto junto a uma louça tem pouca margem, porque a saída dela está a uma altura certa: muitas vezes só anda para um dos
  lados, ou é preciso que ande cerca de 11 cm (Ø50) ou 16 cm (Ø100) para caber o desvio. Não se remove um troço que ficasse sem comprimento; é preciso apagá-lo. O diâmetro não é recalculado sozinho. Nas tomadas em fila, o tubo eléctrico que sai de uma tomada para a seguinte não está preso a ela no
  modelo: movido, afasta-se.
- **Zonas técnicas:** guiam as águas, os esgotos, o gás, os colectores pluviais e a rega. A electricidade, as telecomunicações, a climatização e a energia solar só são verificadas contra elas. A courette
  proposta é um lugar reservado: as paredes, a porta de visita, as aberturas nas lajes e a resistência ao fogo ficam por fazer e são ditas. O programa não verifica a ventilação da courette, o peso dos tubos nem
  se alguém lhes chega para os reparar. As caleiras e os tubos de queda da chuva não seguem as zonas.
- **Água que chega por baixo, dentro de uma courette, a um piso do meio:** se a entrada ficar exactamente no lugar do tubo que sobe e desce, não cabe o tê; o tubo que desce fica por ligar, e é dito. Não
  aconteceu em nenhum dos prédios ensaiados.
- **De um piso do meio, onde a coluna sobe e desce da ponta de um tubo,** o tubo do compartimento do lado sai por um tê e corre a 12 cm da linha do primeiro (§7-A).
- **Cruzamentos que restam** (0.749): em casas muito apertadas pode ficar um tubo a atravessar outro, uma louça por ligar ou um resto de tubo aberto, cerca de 1 casa em cada 100 nos ensaios. O caso mais claro é o de um
  termoacumulador no mesmo canto por onde passa o tubo de queda: o aparelho e o tubo querem o mesmo lugar. É sempre dito em «Verificar incompatibilidades» ou «Verificar conectividade»; afastar a louça uns 10 cm costuma resolver.
- **Orçamento das redes:** as estimativas usam distâncias e larguras correntes, por confirmar. Os condutores contam 3 por circuito, sem os retornos dos interruptores. As passagens e os roços só contam onde o
  tubo está mesmo desenhado dentro da parede. A vala conta à profundidade média de cada tubo, com paredes a direito. Não há preços de fornecedores nem actualização de preços no tempo. Numa folha que já existe, uma tabela que não
  caiba passa do papel: muda-se o papel em «Editar tipo…».
- **Água da chuva guardada:** um reservatório por edifício, sempre enterrado, só para rega e lavagem. O volume sai dos dias sem chuva, não de um balanço mensal: num clima com o verão seco, a chuva do
  inverno pode não chegar, e é dito. O filtro e a bomba não são desenhados.
- **Colectores pluviais:** uma só saída por edifício e uma só queda (1 %). Não há canais à superfície, bombas nem dispositivos de infiltração. Um pátio interior fechado fica sem saída, e é dito. O terreno
  só conta onde está desenhado; no resto, conta a cota do piso térreo.
- **Águas pluviais:** sem destino indicado, os tubos param no chão. Não há caleiras interiores, rufos, funis nem tubos por dentro do edifício. Uma cobertura de forma livre não recebe
  caleiras. Numa cobertura plana a água vai para o ralo mais próximo, em linha recta: as pendentes não são desenhadas. A caleira conta sempre de nível, e as curvas não lhe tiram caudal.
  Varandas, terraços e pavimentos exteriores não são contados.
- **Peças das redes:** as medidas são de desenho, sem marca nem catálogo. O registo assenta no tubo, que não é cortado: o comprimento do tubo conta inteiro nas tabelas. A perda
  de pressão nos registos e nas válvulas não entra no cálculo. Não há purgadores, juntas de dilatação, abraçadeiras, sifões de pavimento nem tampões de ponta. Uma peça embutida
  não abre roço nem porta de visita.

- **Curvas duplas nos esgotos:** uma louça que tem a prumada à sua frente, e não atrás ou ao lado, pode ficar com um canto por fazer junto à saída. Numa prova com 462
  ramais ao acaso ficaram assim 6, e 1 com uma curva de 90° (na 0.736 eram 85 e 309). Mudar o sistema de um tubo já desenhado para esgoto não lhe troca as curvas.
- **Coletor que dá a volta junto à saída:** uma curva a menos de 80 cm da parede custa mais no traçado, por isso um coletor pode passar além da saída e voltar a ela. A volta
  fica dentro da caixa de visita. Já era assim na 0.731.
- **Gerar não dimensiona.** Os tubos vêm com 25 mm (água) e 100 mm (esgoto); os ramais das louças com os diâmetros que o
  programa já lhes dava. Quem os calcula é «Pré-dimensionar redes», que «Gerar águas e esgotos» corre no fim.
- O pré-dimensionamento usa os números do regulamento português (DR 23/95), em qualquer país: isso é dito quando o país do
  projeto não é Portugal. Não há outro regulamento carregado.
- O cálculo da pressão não conta o contador, as válvulas nem o que se perde dentro do aparelho de água quente, e não faz
  redes em anel. Não escolhe redutores de pressão: diz que são precisos.
- A maior medida de água é Ø63. Num prédio que peça mais, a rede aparece com troços acima de 2,0 m/s.
- Um tubo que engrossa pode passar a tocar noutro ao lado: o resultado manda correr outra vez «Verificar
  incompatibilidades». No prédio de ensaio aconteceu num ponto, com pressão a menos e tubos de Ø63.
- «Pré-dimensionar redes» verifica as caleiras e não as muda. Quem lhes escolhe a medida é «Gerar águas pluviais», e só às que ele próprio põe.
- Só as louças que estão num ambiente entram na rede; as outras são ditas.
- O topo de cada prumada de esgoto é a ventilação e fica aberto. (A ponta tapada que ficava junto ao aparelho que produz a água quente
  acabou na 0.732; nas redes já feitas desaparece ao gerar ou actualizar.)
- As sapatas isoladas são contornadas pelos coletores; as contínuas (vigas de fundação) não: «Verificar
  incompatibilidades» diz a passagem.
- Sem retorno de água quente.
- Uma rede trancada, ou um tubo do arquitecto, a outra altura que não a corrente não recebe a parte nova: é dito, e ficam
  duas redes.
- Fazer os tubos leva cerca de 0,4 s por louça (uma moradia, 2 a 5 s; 85 louças em quatro pisos, 35 s). O traçado leva
  1 a 2 s; repetir sem nada de novo, o mesmo.
- Dimensionar leva cerca de 1 a 2 s numa moradia e 7 a 11 s num edifício de quatro pisos com 85 louças.
- **Eletricidade:** não calcula correntes de curto-circuito, poder de corte, cabos agrupados, coordenação de protecções,
  diferenciais nem terra; não reparte circuitos pelas três fases; não aplica simultaneidade à potência somada. Tudo isso é
  dito no «Estado da eletricidade».
- As regras de quantidade e altura são do programa e não de um regulamento. Nenhum regulamento eléctrico está carregado.
- Sem mobiliário, só há tomadas de porta e de parede: é dito quais os ambientes por mobilar.
- Um prédio cujo corredor não se chame «comum» pode ser lido como uma só habitação: quando tem várias cozinhas, é dito.
- O ângulo de abertura da porta conta como 90°; portas de correr não tapam a parede ao lado.
- Os tubos, quando pedidos, vão a direito entre os pontos. Demoram cerca de 1 min num prédio de 20 habitações; sem eles, a
  geração leva menos de 1 s numa casa e cerca de 8 s nesse prédio.
- Exterior, emergência e comandos por presença, regulação ou horário: não gerados; se lá estiverem, contam.
- **Telecomunicações:** as quantidades, as alturas e os afastamentos são regras do programa. Nenhum regulamento de infraestruturas de
  telecomunicações está carregado. O comprimento dos cabos é estimado em linhas paralelas às paredes.
- Os tubos de telecomunicações vão a direito do bastidor ao ponto. Num edifício grande podem cruzar-se com outras instalações:
  «Verificar incompatibilidades» diz onde. O tamanho do bastidor não é calculado: acima de 24 pontos, é dito.
- Um ambiente chamado só «Ambiente» não tem uso conhecido: recebe tomadas de dados só onde há secretária ou televisão, e é dito.
- **Gás:** nenhum regulamento está carregado; os limites são da prática portuguesa e não valem por si noutro país. Um tubo que desce atrás de móveis altos é possível: a
  automação só foge de louças e aparelhos. Não verifica a distância a tomadas e quadros. A ventilação só é vista por haver ou não janela ou porta para fora.
- **Energia solar:** a produção é uma estimativa para um ano médio. Das lajes planas só conta a mais alta do edifício; outras zonas planas têm de ser
  desenhadas como cobertura. A capacidade da bateria e a potência do inversor não são calculadas. O peso não entra no cálculo estrutural.
- **Climatização:** a carga é uma estimativa de concepção, em geral por excesso, por não contar a inércia. Uma porta opaca para o exterior conta como
  parede. A sombra de edifícios vizinhos não é contada. A classe de potência é a nominal: a que o aparelho dá à temperatura do local
  é do fabricante.
- O comprimento dos tubos é estimado em linhas paralelas às paredes. O peso das unidades na cobertura não entra no cálculo estrutural.
- Os circuitos eléctricos são verificados pelas regras que já existiam (`model/electrical_check.py`); os cabos não têm
  grafo próprio.
- «Tubos um sobre o outro» só vê tubos rectos; condutas rectangulares são comparadas pelo eixo.
- A posição de um equipamento num compartimento é a do seu centro em planta.
- **Centro MEP:** a leitura leva cerca de 0,5 s numa moradia e 4 a 5 s num prédio de 20 habitações. «Por ligar» de um circuito
  mostra o pior estado dos seus elementos (uma unidade de ar condicionado com circuito, mas sem os tubos do refrigerante,
  conta como por ligar).
- **Atualizar:** as louças e as tomadas do arquitecto não andam com a parede; é dito quais ficaram para trás. Um tubo do
  arquitecto que só serve uma louça não é refeito: não há rede a que voltar.
- Um tubo que fica e passa a curvar para um tubo novo mais grosso toma a medida deste até ao cálculo seguinte.
- Atualizar demora cerca de 1 a 2 s numa moradia e 11 s num prédio de 9 habitações (gerar tudo de novo, mais do dobro). Só
  verificar que está tudo em dia, 1 s e 8 s.
- A electricidade feita na 0.725 ou na 0.726 não guardou as opções com que foi pedida: é dito, e basta gerá-la outra vez.
- **Alternativas:** só para águas e esgotos. O perfil Sustentabilidade do pedido não aparece: depende de pluviais, reutilização e
  solar (passos 8 e 11). Válvulas de seccionamento, colectores por ambiente e ductos visitáveis, que o pedido associa à manutenção,
  ainda não são gerados. As caixas de visita são postas em cada alternativa (0.731), mas não pesam na classificação: os problemas que tiverem são ditos.
- Comparar demora 2 a 5 s numa casa com um só traçado, cerca de 40 s numa moradia de dois pisos com 21 louças e cerca de 1 min
  a 1 min e meio num prédio de quatro a nove habitações. Pode ser interrompido.
- A lista «Traçados estudados» usa contas feitas antes dos tubos, com os ramais de esgoto a direito: servem para comparar entre
  si, não como quantidades. As colunas são medidas nos tubos.
- Com prumadas separadas, ou com a água a 1,5 m/s, um prédio pode ficar com cruzamentos entre água quente e fria junto à última
  louça de uma linha (medido: 3 e 9 em nove habitações). Contam como conflitos na comparação.
- **Reservatórios e bombas:** o cálculo estrutural do programa **não soma** o peso do reservatório às cargas: diz que falta. O peso
  próprio do reservatório e o da bomba também não são contados.
- Um esquema tem no máximo um reservatório em baixo, uma bomba e um reservatório em cima. Um segundo no mesmo nível fica de fora da
  rede, e é dito.
- Num telhado inclinado não há reservatório na cobertura: precisa de uma base própria, que o programa não faz.
- Não há reservatórios para incêndio, para água da chuva nem para água quente solar. A reserva específica é só um volume a mais.
- As válvulas, a boia, a descarga de superfície e a de fundo, o desvio e o vaso de expansão são ditos como coisas a prever: não são
  desenhados nem ligados ao esgoto.
- O NPSH conta com o nível do mar: a 1000 m de altitude há cerca de 1 m a menos.
- Pôr um reservatório e refazer as redes demora 6 a 11 s numa moradia e 18 s num prédio de nove habitações.
- **Ventilação e saída dos esgotos:** só há ventilação primária. A coluna de ventilação é pedida, com o diâmetro, e não é desenhada;
  os ramais de ventilação também não.
- Sifões e bocas de limpeza são ditos, não desenhados.
- Fossas, poços de infiltração e estações elevatórias não são geradas nem dimensionadas: o programa diz o que estudar e o que falta.
- Quando vários coletores chegam à última caixa, ela pode ter até 1,6 m de lado, para apanhar todos. No prédio de 9 habitações uma
  caixa de união ficou com 1,8 m.
- O ramal de ligação é um começo: a rede pública não está no modelo. O ponto, a cota e o diâmetro são da entidade gestora.
- A pressão do ar nas prumadas e a protecção dos sifões não são calculadas; aplicam-se as distâncias e os diâmetros do regulamento.
- Decidir o traçado dos esgotos, agora com as caixas, demora até 2 s nos edifícios de ensaio.
- Redes geradas antes da 0.731 ficam como estão até serem geradas ou actualizadas: até lá aparecem sem caixas.
- Isolar, ocultar, transparente e os mapas são temporários: não ficam na vista guardada nem saem nas folhas.
- Um tubo isolado numa casa vista de longe mal se vê: dois cliques na linha aproximam a vista.
- **Desenhos das redes:** a 1:100, numa casa de banho pequena, uma ou outra palavra pode não ter lugar (medido em quatro edifícios: no
  máximo 4 numa isometria de uma moradia com 21 louças). A legenda diz quantas; a 1:50 cabem.
- Os desenhos das redes só se vêem em folhas. Não são vistas onde se possa desenhar ou cotar por cima.
- A cobertura só tem planta própria quando é plana e tem tubos de água ou um reservatório.
- Fazer as folhas demora 1 a 4 s nos edifícios de ensaio. Mudar a cor com uma folha aberta volta a desenhá-la, em cerca de 1,5 s.
- Os ficheiros DXF, SVG e PDF foram gerados e lidos nos testes, mas não foram abertos noutro programa.

## 11. Decisões a confirmar com o dono

| N.º | Decisão tomada | Porquê |
|---|---|---|
| A37 | Os conectores do pedido são as ligações IFC que o programa já tinha, sem entidade nova | O pedido proíbe duplicar; viajam no ficheiro |
| A38 | O grupo chama-se «AutoMEP» na aba Automação | O pedido usa os dois nomes; os irmãos chamam-se assim |
| A39 | Os perfis de concepção (economia, manutenção…) só aparecem quando mudarem o resultado | O pedido proíbe botões sem função |
| A40 | Um tubo vertical que atravessa uma laje é uma passagem a prever, não um conflito; numa viga ou num pilar é erro | §40 |
| A41 | Alturas dos tubos: água fria a 2,40 m e quente a 2,50 m do piso, a 10 e 16 cm da parede; prumadas a 15 cm das duas paredes do canto; coletores a partir de 60 cm abaixo do piso mais baixo (50 até à 0.736), com 2 % | Valores de partida do programa (VALORES §21) |
| A42 | Uma prumada é partilhada quando desce no compartimento ou até 60 cm dele, a menos de 6 m da sanita, e sem os ramais atravessarem o compartimento | Menos prumadas, sem tubos à vista |
| A43 | A prumada sobe 50 cm acima da cobertura, também quando passa num quarto do piso de cima (é dito) | Ventilação primária; a alternativa (válvula de admissão de ar) é decisão do projetista |
| A44 | O arquitecto diz o lado da entrada e da saída; o ponto exacto é proposto | O programa não sabe onde passa a rede pública |
| A45 | Uma rede com um só tubo movido ou acrescentado à mão fica inteira como está | Nunca desfazer trabalho manual |
| A46 | «Pré-dimensionada» só quando nada do que a rede precisa está por indicar; se faltar, «verificações pendentes» | O pedido: não classificar como dimensionada com dados em falta |
| A47 | Com a pressão indicada, um tubo cresce até duas medidas acima da que a velocidade pede; mais do que isso é caso de bombagem | Uma moradia com tubos de Ø63 para evitar uma bomba não é solução |
| A48 | Os tubos do arquitecto ficam com o diâmetro que têm, a não ser que ele ligue «Incluir os meus tubos» | O que o arquitecto colocou fica |
| A49 | O aparelho de água quente só muda de capacidade se isso for ligado | É uma escolha de equipamento, com custo |
| A50 | «Gerar águas e esgotos» calcula os diâmetros no fim, por omissão ligado | Poupa um passo; os diâmetros correntes não servem para nada |
| A51 | Sem a chuva do local nem a região, as caleiras ficam «por verificar» | O pedido: não usar uma intensidade de chuva universal |
| A52 | Com um só aparelho de água quente, contam os ocupantes indicados para o projecto e não os da convenção | O dado do arquitecto vale mais do que a convenção |
| A53 | As quantidades e alturas são regras do programa, num só sítio, e o resultado diz que são por confirmar | O pedido: regras configuráveis, sem distribuição universal |
| A54 | «Habitual»: nenhum ponto da parede a mais de 4 m de uma tomada | Um fio de aparelho tem 1,5 a 2 m; é um ponto de partida |
| A55 | Um aparelho (frigorífico, forno, máquina) liga ao circuito sem tomada desenhada | Já traz a sua ligação no modelo |
| A56 | Sem o fluxo das luminárias, as luzes ficam espaçadas e não se diz iluminância | Nada inventado |
| A57 | Um quadro por habitação e um para as partes comuns, junto à entrada | §31 |
| A58 | Os tubos não se desenham de origem; a queda de tensão conta o comprimento previsto | A planta fica limpa; é rápido; o previsto nunca é menor do que o desenhado a direito |
| A59 | Uma tomada apagada não volta, nem outra ao lado dela | O arquitecto decidiu |
| A60 | As luzes do teto passam a ver-se em todas as plantas, com símbolo | Os interruptores e tomadas já se viam; esconde-se pela categoria Luminárias |
| A61 | «Circulação comum» é parte comum do prédio, também no Verificador | Separa as habitações umas das outras |
| A62 | O Centro MEP abre-se por um botão na aba Automação e fica no fundo da janela, entre as colunas laterais | O pedido: painel permanente, sem aplicação à parte; a lista precisa de largura |
| A63 | Isolar, ocultar, transparente e mapas são só do momento; fechar o painel repõe a vista | «Representações temporárias», no pedido |
| A64 | Um mapa sem o seu cálculo não aparece, e o painel diz o que falta | O pedido §53 |
| A65 | As cores dos mapas: verde dentro dos limites, laranja a rever, vermelho fora ou por ligar | Leitura imediata, com a legenda escrita |
| A68 | O programa avisa que uma louça saiu do sítio, mas só actualiza quando o arquitecto manda | Está a meio de um desenho; os tubos não devem mudar sozinhos |
| A69 | Numa rede alterada à mão, só o ramal da louça que se mexeu; os ramais do arquitecto só com a opção ligada | «Preservar decisões e alterações manuais» |
| A70 | Um esgoto pode entrar na prumada até 80 cm mais abaixo do que o habitual (40 cm até à 0.748) | Sem isso, um duche afastado ficava por ligar; a pendente nunca é reduzida |
| A71 | As louças e as tomadas do arquitecto não andam com a parede: são ditas | O programa não muda a arquitectura sozinho |
| A72 | Dois ambientes no mesmo espaço recebem electricidade como um só | Se não, tudo ficava a dobrar |
| A73 | Os tubos novos vêm com a medida corrente e são calculados no fim, por omissão ligado | O mesmo que ao gerar (A50) |
| A74 | Cada prioridade é uma tabela de quanto vale cada coisa em metros de tubo (§7-F) | Sem preços no projecto, é a única maneira de comparar sem inventar custos; a tabela está à vista |
| A75 | «Elevado desempenho» calcula a água para 1,5 m/s | Menos ruído e menos perda de pressão; a regra continua a ser 2,0 |
| A76 | Sem prioridade escolhida, a recomendada é a Equilibrada | É a que não sacrifica nada por completo |
| A77 | Uma alternativa guardada é a receita e os números, não os tubos | Leve, e não se confunde com o projecto; volta a ser feita quando se aplica |
| A78 | O mesmo edifício dá o mesmo traçado, seja qual for a ordem em que foi desenhado; em empate decide a posição | Resultado reprodutível; nalguns edifícios muda redes geradas antes |
| A79 | Sem pessoas e sem dias não há reservatório: são sempre pedidos | O pedido: não assumir a autonomia |
| A80 | Sem os litros por pessoa, contam 125 por dia, e é dito | O meio dos valores do DR 23/95 para redes públicas; é um ponto de partida |
| A81 | Com cortes de água, a sugestão é reservatório em baixo e bomba | Guarda água sem pôr peso na estrutura; os outros esquemas estão sempre à escolha |
| A82 | Com dois reservatórios, o de cima guarda no máximo um dia | O que está em cima pesa na estrutura |
| A83 | A partir de 3000 l, dois compartimentos | Limpa-se um enquanto o outro serve |
| A84 | Enche em 8 horas pela rede e em 2 horas por uma bomba | Pontos de partida: a rede pode só ter água parte do dia; a bomba não deve trabalhar o dia todo |
| A85 | Um reservatório enterrado afasta-se da parede tanto quanto desce | Para não descalçar a fundação; o engenheiro confirma |
| A86 | Uma bomba só é dada como boa ou má com a curva do fabricante | O pedido: não escolher pela potência nominal |
| A87 | Sem a potência indicada, a bomba conta 1000 W no seu circuito | Só para haver circuito; muda ao escrever a potência |
| A88 | O reservatório é desenhado oco, com paredes, tampa, acesso e respiro | Lê-se em planta e em corte |
| A89 | Uma cobertura plana conta como terraço, com as prumadas a abrir 2 m acima, até ser dito que ninguém lá vai | É o lado seguro: o cheiro longe das pessoas |
| A90 | A última caixa fica junto ao limite do lote, ou a 1 m da parede se não houver lote desenhado | Perto da rede pública e de fácil acesso; a distância pode ser dita |
| A91 | Dentro de casa, caixas só em zonas de serviço e de passagem, com tampa vedada | Ninguém quer uma caixa de esgoto no quarto ou na sala |
| A92 | Uma caixa junto ao pé da prumada quando a primeira ficaria a mais de 10 diâmetros | DR 23/95, art. 236.º; a alternativa é ventilação secundária, que o programa não desenha |
| A93 | O coletor pode ser um pouco mais comprido para ter caixas normais e em bom sítio | Uma caixa enorme ou sob uma parede custa mais do que uns metros de tubo |
| A94 | Sem o destino e a profundidade da rede, os esgotos ficam com «verificações pendentes» | O pedido §21 e §22: ligada não é completa |
| A95 | Com sistema próprio, a rede nunca aparece como pré-dimensionada | O tratamento e a infiltração são projecto de um técnico |
| A96 | A coluna de ventilação é pedida e calculada, mas não desenhada | Só é obrigatória acima de 35 m e 700 l/min, raro em moradias e em prédios baixos |
| A97 | O ramal de ligação tem 125 mm no mínimo | DR 23/95, art. 146.º a 152.º; a entidade gestora pode pedir mais |
| A98 | Uma caixa mudada à mão fica como está, mesmo pequena demais, e é dito | O que o arquitecto decidiu fica |
| A99 | A ventilação sai na planta das águas residuais; à parte só se for pedida | São os mesmos tubos; menos folhas |
| A100 | O nome de uma prumada é o do desenho («D1», «AF2») em todo o lado, também nos relatórios | Uma prumada com dois nomes engana na obra |
| A101 | Só têm nome as prumadas que atravessam um piso, ou com mais de 1,80 m e mais do que um aparelho | A descida a um lavatório não é uma prumada |
| A102 | Quando uma palavra não cabe, não é escrita e a legenda diz quantas faltam | Melhor do que letras umas sobre as outras; uma escala maior resolve |
| A103 | Plantas a 1:100 em A3 se couberem; se não, papel maior, e só depois escala menor | É a escala de uma especialidade; muda-se no painel |
| A104 | Uma folha das redes que o arquitecto mudou de nome, ou a que juntou alguma coisa, já não é refeita | O trabalho dele fica |
| A105 | Sem se dizer por onde a água entra, os desenhos dizem «por confirmar» | O pedido: distinguir o que é confirmado do que é suposto |
| A106 | As letras são AF, AQ, D, V e P; as das prumadas de esgoto e as linhas são as do DR 23/95 | Conhecidas em Portugal; mudam-se em «Aspeto das redes no papel» |
| A107 | «Repor o habitual» ligado manda no resto do quadro | Se não, repunha e voltava a pôr o que estava escolhido antes |
| A108 | Os desenhos das redes têm grupo próprio no Navegador, «Desenhos das redes» | Não são pormenores construtivos |
| A109 | Uma tomada de dados por quarto, sala, gabinete, sala de aula e loja, além das que o mobiliário pede | Uso corrente; muda-se em «Tomadas de dados» |
| A110 | Um ponto Wi-Fi por habitação e por piso, ao centro | O pedido proíbe dar estimativas por simulação; o número confirma-se na obra |
| A111 | O bastidor perto do quadro eléctrico, com 30 cm livres | Partilham a entrada das infraestruturas |
| A112 | Num prédio, uma só botoneira de porta, na entrada comum | Uma por porta de habitação só nas moradias |
| A113 | 5 cm livres entre caixas de telecomunicações e eléctricas | O pedido pede afastamentos «conforme as regras aplicáveis»; não há regulamento carregado |
| A114 | O que apagar não volta noutro sítio do mesmo ambiente | Apagar quer dizer «não quero», não «muda de lugar» |
| A115 | Gerar a electricidade outra vez refaz também as telecomunicações da automação, no mesmo passo | Seguem as tomadas eléctricas |
| A116 | Os tubos de telecomunicações só se pedidos | Como os eléctricos: demoram mais e enchem o modelo |
| A117 | Classes de 2,0 a 7,1 kW; acima, até três unidades iguais no mesmo ambiente | As correntes em unidades de parede; mais do que isso é um sistema central |
| A118 | A classe é dada pela maior das duas cargas, frio ou calor | A mesma unidade aquece |
| A119 | Unidades exteriores na cobertura plana quando ninguém lá vai e os tubos não passam de 15 m; senão no chão | Menos ruído e menos impacto na fachada; muda-se em «Unidades exteriores» |
| A120 | O par tem um só circuito, na unidade interior, com 0,40 W eléctricos por W de frio | Até haver produto; o fabricante diz por onde se alimenta |
| A121 | Extração só onde não há janela, com 4 renovações por hora e 45 m³/h no mínimo | Uso corrente; nenhum regulamento de ventilação está carregado |
| A122 | 25 °C no verão e 20 °C no inverno dentro de casa | Conforto corrente |
| A123 | Pessoas pelas camas desenhadas; sem cama, duas por quarto; na sala, as que dormem na habitação | Nunca pela área nas habitações |
| A124 | Estores contados como abertos, salvo indicação | É o caso mais desfavorável |
| A125 | Os tubos de refrigerante e os condensados não são desenhados pela automação | Dependem do fabricante e do sifão; ditos como pendentes |
| A126 | O número de painéis cobre 100 % da electricidade de um ano, salvo indicação | O pedido manda ir pelo consumo; muda-se em «Cobrir do consumo» |
| A127 | 75 % da potência chega ao quadro | Valor corrente para calor, cabos, inversor e pó; o projectista confirma |
| A128 | Colectores com 40 % de rendimento no ano, para 70 % da água quente | Mais do que isso dá calor a mais no verão |
| A129 | 1,13 × 1,76 m e 1,10 × 2,00 m enquanto não houver produto | Tamanhos correntes de painel e de colector |
| A130 | 30 cm do bordo nas águas, 80 cm nas coberturas planas, 30 cm do que lá estiver | Vento e passagem; nenhum regulamento está carregado |
| A131 | Filas sem sombra das 10 às 14 h do dia mais curto; 50 cm livres no mínimo | Uso corrente |
| A132 | Um lugar que perde mais de 20 % do sol directo não é usado | A sombra num painel prejudica a fiada toda |
| A133 | A energia que sobra não é contada como poupança | Depende do que a rede aceita e paga |
| A134 | Bateria só quando é pedida, com a capacidade que for escrita | Calculá-la pede o consumo hora a hora, que o programa não tem |
| A135 | O peso é dito (12 a 20 kg/m²), não somado ao cálculo estrutural | A fixação e o lastro são do engenheiro |
| A136 | Painéis já postos não saem por faltar um dado | Um dado apagado não é uma ordem para tirar |
| A137 | Conta-se com todos os aparelhos acesos ao mesmo tempo | É o caso mais exigente; os factores de simultaneidade são portugueses e só contam em prédios |
| A138 | 1,5 mbar e 10 m/s abaixo de 50 mbar; 30 mbar e 15 m/s acima | Prática portuguesa, do texto citado; a confirmar para Cabo Verde |
| A139 | Poder calorífico: natural 10, propano 24,5, butano 32 kWh/m³ | Valores correntes, por baixo; dá caudais por excesso. Quem fornece o gás diz os certos |
| A140 | Garrafas e caixa a 1 m ou mais de portas e janelas | Valor prudente; a distância exigida depende do regulamento e da quantidade de gás |
| A141 | A distância aos vãos manda sobre o comprimento do tubo | Uma regra de segurança não cede ao custo (pedido §45) |
| A142 | Tubos de cobre à vista, junto às paredes, a 2,30 m | Vêem-se, reparam-se e não ficam gás dentro de paredes |
| A143 | Um contador por fogo, nas partes comuns, à porta; havendo mais de um fogo | Uso corrente; pode ser pedido um armário único à entrada |
| A144 | O gás não passa por garagens, casas do lixo, elevadores nem por outro fogo | Do texto citado |
| A145 | Esquentador num quarto ou instalação sanitária é dito como problema; o tubo é feito na mesma | Quem muda o aparelho é o arquitecto |
| A146 | Um aparelho numa ilha fica por ligar | O tubo pelo pavimento é decisão do projectista |
| A147 | Sem a potência de um aparelho, nenhum tubo é dado como dimensionado | «Não classificar uma rede como dimensionada quando faltarem dados essenciais» |
| A148 | Esgotos e pluviais viram com duas curvas de 45°, com 1,5 diâmetros de tubo entre elas | Pedido do dono (2026-12-23): um ângulo mais suave. O comprimento do troço está por confirmar |
| A149 | Os tês dos ramais na prumada e as junções de coletores ficam direitos | São junções, não curvas; passar a forquilhas de 45° é decisão do dono |
| A150 | O pé da prumada desce de 50 para 60 cm | Para o ramal de uma base de duche caber por cima da curva dupla |
| A151 | As uniões e os registos têm medidas de desenho, próximas das correntes e sem marca | «Não inventar características de produtos comerciais» (pedido §38) |
| A152 | Um registo por compartimento, e um próprio nos autoclismos, máquinas e aparelhos de água quente | Prática corrente; fecha-se uma louça sem cortar a casa. O regulamento do local está por confirmar |
| A153 | Registos entre 0,30 e 1,80 m do chão, sempre que o tubo lá passa | À altura da mão |
| A154 | No termoacumulador: registo, retenção e segurança por esta ordem, sem registo entre a de segurança e o aparelho | Uma válvula de segurança que se pudesse isolar não protegia |
| A155 | Boca de limpeza no primeiro piso servido, no último e de três em três, a 60 cm do chão | O número de pisos é o que o programa já usava (0.731); a altura está por confirmar |
| A156 | Chapéu só na ventilação que já abre à altura pedida | Um chapéu numa ponta baixa daria por boa uma saída que não o é |
| A157 | O registo assenta no tubo sem o cortar | A rede, os comprimentos e os cálculos ficam iguais com e sem registos |
| A158 | «Gerar águas e esgotos» põe os registos, se não se desligar | Uma rede sem eles não fica completa (pedido §39) |
| A159 | Um projeto anterior fica detalhado com a primeira peça que mudar, e não ao abrir | Abrir um ficheiro não o altera; e não ficam umas peças detalhadas e outras não |
| A169 | Sem a chuva do local nem a região, as caleiras e os tubos são postos pelas distâncias e ficam «por dimensionar» | O pedido: não usar uma intensidade de chuva universal |
| A170 | Primeiro o menor número de tubos, depois a caleira mais pequena, depois o tubo mais fino | Cada tubo é uma descida na fachada; a caleira e o diâmetro vêem-se menos |
| A171 | A água não corre mais de 12 m até ao tubo, na caleira ou numa cobertura plana | Valor corrente, por confirmar; acima disso é dito |
| A172 | Caleiras de 15 × 10, 20 × 12,5, 25 × 15 ou 30 × 20 cm; tubos Ø75 a Ø160 | São as do programa; o catálogo do fornecedor é que manda |
| A173 | Tubos de queda por fora, junto às esquinas ou aos pilares, a 12 cm ou mais dos vãos | Ficam discretos na fachada; o regulamento prefere-os por fora (art. 234.º) |
| A174 | Um tubo que só cabe a atravessar uma laje saliente é feito, e dito como dependente de aprovação | Pedido §40; a alternativa era deixar a caleira sem tubo |
| A175 | Nas coberturas planas, ralos junto à fachada e tubos por fora, nunca pelo interior | O percurso por dentro é uma decisão de arquitectura |
| A176 | Com platibanda e 25 m² ou mais, dois ralos no mínimo, e a saída de emergência é pedida | Se um entupir, há o outro; o programa não abre a platibanda |
| A177 | Sobre o ralo de uma cobertura plana contam 35 mm de água | Valor corrente, por confirmar |
| A178 | Os tubos param no chão, junto à parede; nunca são ligados aos esgotos nem saem do lote | Pedido §23; o destino é o passo seguinte |
| A179 | As caleiras e os ralos do arquitecto não mudam de medida; recebem os tubos que lhes faltam | O que ele desenhou fica |
| A180 | Mudar a secção de uma caleira à mão refaz os bocais e os tubos do conjunto | «As ligações nunca se partem» |
| A181 | Sem destino indicado, os tubos de queda param no chão | Pedido §23: não descarregar arbitrariamente; a decisão é do arquitecto |
| A182 | Sem o lado da água da chuva, usa-se o dos esgotos, e é dito | Costumam sair para a mesma rua |
| A183 | Uma só saída por edifício | Uma ligação à rede; mais do que uma é decisão do arquitecto |
| A184 | Queda de 1 % em todos os colectores | O mínimo da regra geral do art. 246.º; menos queda só com cálculo próprio |
| A185 | 0,50 m de terra sobre o eixo, ou 0,20 m quando vão para a valeta | Valor corrente, por confirmar; a valeta está perto da superfície |
| A186 | Colectores a 0,90 m das paredes | Fora das sapatas; por confirmar com a estrutura |
| A187 | Com a água a ficar no lote, a última caixa a 3 m do edifício; nada mais é desenhado | Pedido §22 e §23: não gerar poços de infiltração sem as verificações |
| A188 | Sempre sob a água potável; 10 cm livres entre tubos | Protecção da água potável; a folga por confirmar |
| A189 | Uma rede pluvial trancada não recebe tubos de queda novos: param no chão, e é dito | O que está trancado não muda |
| A190 | Tubo de queda por cima de uma sapata: desvia-se por fora dela, a menos de 60 cm da parede; mais longe do que isso, pára no chão | Pedido §40: não furar elementos resistentes sem autorização; o desvio à vista é o que se faz em obra |
| A191 | Colectores lado a lado a 30 cm ou mais, sem se cruzarem | Espaço para abrir a vala e reparar; por confirmar |
| A192 | A água da chuva guardada serve só para rega e lavagem de pavimentos | DR 23/95, art. 86.º: as sanitas não estão na lista |
| A193 | Sem destino para a água que sobra, não se põe reservatório | Cheio, a água não teria para onde ir |
| A194 | 30 dias sem chuva, se ninguém disser; mais de 90 dias é avisado | ADAPTIS-01: a água guardada muito tempo estraga-se |
| A195 | 3 l/m² por dia no jardim, 6 l/m² no relvado; pavimentos lavados uma vez por semana | O meio dos valores da ADAPTIS-01; a semana é do programa |
| A196 | Reservatório a 1,50 m da casa ou mais, e a 0,50 m do limite do lote | Fora das fundações; por confirmar com a estrutura |
| A197 | Dois compartimentos a partir de 20 m³ | Para limpar um enquanto o outro serve; por confirmar |
| A198 | Uma torneira por cada 40 m de parede, a 60 cm do chão | Duas mangueiras de 20 m; por confirmar |
| A199 | A bomba fica dentro do reservatório; só se dizem o caudal e a altura | Pedido §17: escolher a bomba só com as curvas do fabricante |
| A200 | Um reservatório apagado não volta sozinho; volta quando se indica outra vez o jardim | O que o arquitecto apaga fica apagado |
| A201 | O programa não traz nenhum preço nem percentagem: são todos do arquitecto | Pedido: «não inventar características de produtos comerciais» |
| A202 | As curvas, os tês e as reduções estão no preço do tubo, a não ser que tenham preço próprio | É como muitos orçamentos os contam; por confirmar |
| A203 | O preço de um artigo é o mesmo em todos os capítulos | Um tubo Ø20 custa o mesmo na água fria e na quente |
| A204 | Distâncias entre abraçadeiras: 1 · 1,5 · 2 m na água; 10 diâmetros nos esgotos | Correntes; por confirmar com o fabricante |
| A205 | Vala com 20 cm de cada lado do tubo e 10 cm de areia por baixo e por cima; 30 cm à volta das caixas | Correntes; por confirmar |
| A206 | 3 condutores por circuito, sem os retornos dos interruptores | Circuitos monofásicos; por confirmar com o electricista |
| A207 | Isolamento em todo o tubo de água quente | Por confirmar |
| A208 | Desperdício só no material do que se mede em metros | As peças contam-se à unidade |
| A209 | A manutenção é uma vez por ano para tudo, fora do total da obra | Por confirmar com os fabricantes |
| A210 | O que já existe, o que é para demolir, as outras opções e os electrodomésticos de cozinha não contam | Não se compram nesta obra, ou são mobiliário |
| A211 | O custo não entra na recomendação das alternativas; só se compara se todos os tubos tiverem preço | Pedido §44: mais barata não é tecnicamente melhor |
| A212 | A moeda é a do país do projecto: € ou CVE; noutro país, só o número | O programa não adivinha moedas |
| A220 | Uma zona técnica é um espaço do IFC, nunca um elemento | Não entra em tabelas, cortes, orçamento nem conflitos |
| A221 | As regras são as cinco do pedido e «passagem obrigatória» | Pedido §11: «pontos obrigatórios de trajecto» |
| A222 | Fora de uma zona preferencial, cada metro custa mais 1,5 m, só nos pisos onde essa rede tem uma | Procura a zona sem dar voltas absurdas; por confirmar |
| A223 | Uma zona condicionada custa mais 12 m por metro, como uma parede resistente, e é sempre dita | Por confirmar |
| A224 | Uma prumada vai para a courette até 6 m, se os ramais não custarem mais 8 m; a água vai para a dos esgotos até 6 m, para outra até 3 m | Por confirmar |
| A225 | As louças do piso mais baixo só usam a courette se já lá descer uma prumada, a 60 cm do compartimento, ou se o compartimento por cima for para lá | A mesma distância da prumada partilhada (A42) |
| A226 | O gás só sobe numa courette que o nomeie, e com outras redes é sempre avisado | Separação entre sistemas, pedido §13 |
| A227 | Tamanho da courette: 5 cm entre tubos e até às faces, lugar para mais um tubo de 5 cm, arredondado a 5 cm; duas filas antes de uma | Corrente; por confirmar |
| A228 | Louças só no piso mais baixo não pedem courette; com várias habitações há outra de 60 × 25 cm na circulação comum | Por confirmar com o projectista |
| A229 | A courette não fica a menos de 80 cm em frente de uma porta nem de 30 cm em frente de uma janela | Por confirmar |
| A230 | Propor uma courette não desenha paredes, porta nem aberturas nas lajes | Pedido §13: «Não modificar automaticamente a arquitectura» |
| A231 | Uma courette proposta e mudada à mão passa a ser do arquitecto | Preservar o que é feito à mão |
| A232 | Desenhar uma zona não muda tubos: só ao gerar outra vez | Nada muda sem ordem |
| A233 | Reservatórios, bombas e armários de gás não ficam em zonas proibidas nem em espaços de manutenção | Pedido §11 e §41 |
| A234 | Pé-direito livre por baixo de um tecto técnico: 2,20 m; a zona junto ao tecto começa a 2,30 m do chão | Por confirmar com o regulamento de cada caso |
| A235 | Um ambiente chamado courette, ducto, shaft ou prumada conta como courette | Já era assim que se desenhavam |
| A236 | Electricidade, telecomunicações, climatização e energia solar são só verificadas contra as zonas | O traçado delas é outro passo |
| A237 | Em cada courette há um só tubo vertical de cada rede de água, para todos os compartimentos que serve | Vários ao lado uns dos outros enchiam-na e os tubos cruzavam-se |
| A238 | A courette proposta é ensaiada com o traçado dos esgotos: fica a que serve mais compartimentos do grupo | Pedido §13: ductos partilhados, menos ramificações |
| A239 | Num piso do meio, a água sobe e desce no mesmo sítio, com um tê; o tubo desse piso entra pelo lado do tê | Uma só coluna: menos tubo, menos furos nas lajes e nada a cruzar-se |
| A240 | Um tubo principal afasta-se 16,5 cm (13 cm até à 0.748) das ligações das louças da mesma água e 5 cm da descida da água quente, se houver outro lugar | Medida de dois tês seguidos em Ø25; por confirmar |
| A241 | Numa courette, tocar no tubo de outro compartimento ou num ramal custa muito mais do que passar ao lado | O duche rodado mostrou a água quente em cima do ramal |
| A242 | De dois lugares iguais na courette, fica o do lado de onde a água vem | O tubo que lá chega deixa os outros livres |
| A243 | De um compartimento para o do lado, o tubo de água segue a direito da ponta do outro; só se afasta para contornar o que está à frente e volta logo à linha | Pedido do dono («Endireitar os tubos») |
| A244 | Os dois tubos em linha tocam-se sem peça contada: a união entre varas não vai ao orçamento | Uma instalação leva uniões onde as varas acabam; por confirmar se quer contá-las |
| A245 | O tubo passa 20 cm de uma coluna que sobe da ponta dele, e a coluna sai por um tê | Espaço para o tê e para a junção; por confirmar |
| A246 | A entrada da água é acertada com a linha do primeiro tubo quando está a menos de 12 cm | O tubo fica paralelo à parede; a entrada muda no máximo 12 cm, só para dentro ou para fora |
| A247 | Um tubo do programa que comece da outra ponta, na mesma linha, não conta como mudado à mão | O sítio é o mesmo |
| A248 | O registo do compartimento dá lugar a um por louça quando não cabe, ou quando só cabe junto ao tecto num compartimento por onde passa a água de outros | Nenhuma louça fica por fechar; completa a A152 e a A153, por confirmar |
| A249 | Os dois ramais de água de uma louça são escolhidos em conjunto, até 40 cm para cada lado da entrada, com 4 cm livres ou, não havendo, 1,2 cm | Pedido do dono («Corrigir o cruzamento»); as folgas estão por confirmar |
| A250 | Um tubo vertical não passa a menos de 9 cm das torneiras de uma louça, e pode ficar até 40 cm além da ponta do tubo do compartimento | Fica livre o lugar das ligações; por confirmar |
| A251 | Havendo um cruzamento, a entrada da água pode mudar para outro lugar do mesmo lado do edifício | O lado é do arquitecto; o ponto continua a ser uma proposta a confirmar com a entidade gestora |
| A252 | O esgoto de uma louça encostada à prumada desce na parede e passa por baixo das torneiras dela | De outro modo atravessava a água da própria louça |
| A253 | O tubo de um compartimento pode chegar a 7 cm da parede do canto, quando uma louça toma aí a água e não há tubo de queda nesse canto | Sem isso a água fria tinha de passar pela quente; por confirmar |
| A254 | Mover um tubo, ou mudar-lhe a cota, deixa as louças e os aparelhos no sítio e só mexe nos tubos a que o movimento chega | Substitui o que havia (0.74), em que ia tudo atrás; foi o que o dono pediu |
| A255 | Quando o tubo está ligado a uma louça, faz-se um desvio com duas curvas em vez de recusar | «As ligações nunca se partem» |
| A256 | O desvio de um esgoto cai pelo menos 1 % | A pendente mínima com que as redes são traçadas; por confirmar |
| A257 | Um ramal de esgoto pode rodar até 31° e ficar com 1 % a 4 % de pendente, ou com a que tinha se já estava fora disso | Acompanha o tubo de queda sem desvios; por confirmar |
| A258 | O troço nivelado à saída da louça não passa de 30 cm | O mesmo limite que já se usa para dizer «sem pendente»; por confirmar |
| A259 | Um troço curto entre dois cantos passa para o outro lado sozinho | De outro modo o tubo só podia andar 5 a 10 cm |
| A260 | Um tubo inclinado movido na horizontal pode subir ou descer até 10 % do movimento | Evita mexer nos vizinhos; são milímetros |
| A261 | O programa não impede que o tubo movido passe por outro; só o diz quando se verifica | A mão do arquitecto manda; por confirmar se quer aviso na altura |
| A262 | O ramal que foi atrás de um tubo movido à mão continua a ser do programa, e «Atualizar instalações» pode refazê-lo | Só conta como do arquitecto o que ele próprio moveu; por confirmar |
| A263 | Mover uma louça leva logo os tubos dela, sem perguntar; um só desfazer repõe tudo | Proposto ao dono e aceite («Avançar», 2026-12-24) |
| A264 | Quando os tubos não podem acompanhar, a louça vai na mesma e diz-se porquê | A alternativa seria recusar o movimento, e a posição da louça é do arquitecto |
| A265 | Quando o único caminho atravessa outra peça, os tubos ficam ligados e o cruzamento é dito | Ligado e avisado é melhor do que desligado; por confirmar |
| A266 | O ramal refeito mantém o diâmetro que tinha | «Pré-dimensionar redes» volta a calcular |
| A267 | Um esgoto refeito no mesmo ponto do tubo de queda pode ter menos de 2 % de queda, nunca menos de 1 % | O mesmo mínimo da §7-U; por confirmar com o técnico |
| A268 | A água que passa a ir mais de 1 m de nível, a menos de 40 cm da altura das torneiras, é dita | Valores do programa; por confirmar |
| A269 | Mais de 20 louças movidas de uma vez esperam por «Atualizar instalações» | Evita uma espera longa ao mover um piso inteiro |
| A270 | Atravessar uma laje não é dito como cruzamento ao mover a louça | Os ramais atravessam-na sempre; «Verificar incompatibilidades» continua a contá-la |
| A271 | Ao actualizar, a água continua a entrar pelo mesmo sítio, ou até 30 cm dele, enquanto não der cruzamentos | A ligação à rua não deve mudar por causa de uma louça; por confirmar |
| A272 | Só têm alçado as paredes com louças ou aparelhos encostados, a 25 cm ou menos | As outras paredes não têm ligações a mostrar; por confirmar |
| A273 | A altura de cada ligação é a do eixo do tubo, a partir do nível do piso do compartimento | É como se marca na obra, mas há quem conte do pavimento acabado; por confirmar |
| A274 | Os alçados, os cortes e os pormenores juntam águas, esgotos e gás no mesmo desenho | Mostra o que tem de caber na mesma parede; por confirmar se quer também um por rede |
| A275 | Um corte junta os tubos verticais até 4 m de distância e 60 cm de fundo | Valores do programa; por confirmar |
| A276 | O pormenor de cada tipo de louça é o da ligação mais repetida, e diz quantas são iguais | Um pormenor por louça enchia as folhas; por confirmar |
| A277 | «Todos» em «Folhas das redes» passa a incluir os alçados, os cortes e os pormenores | Um projecto que já tinha folhas ganha as novas da próxima vez que se correr; quem não as quiser escolhe «Só plantas» |
| A278 | Os pormenores vão todos à mesma escala, pelo menos dois por folha | A 1:10 ficava um por folha A3; por confirmar |
| A279 | Os sifões não são desenhados, e o pormenor di-lo | Não estão no modelo, e desenhar um seria inventar a peça |
| A280 | Os tubos do ar condicionado descem à vista pela fachada, a 6 cm da parede | É o mais curto e não abre roços; por confirmar se prefere calha ou por dentro da parede |
| A281 | Os condensados descem até ao pé da fachada e ficam com a ponta aberta, a 12 cm do chão | Ligá-los ao esgoto pede sifão; por confirmar com o técnico onde descarregam |
| A282 | Os condensados caem 1 % nos troços deitados | VALORES §41; por confirmar |
| A283 | Os condensados viram com duas curvas de 45°, como os esgotos | Segue a sua regra para os esgotos |
| A284 | A conduta de extração é sempre Ø125, a medida da boca; acima de 3 m/s é dito | VALORES §41; por confirmar |
| A285 | A conduta sai a mais de 30 cm de portas e janelas | Valor do programa; por confirmar |
| A286 | Nenhum furo é feito: diz-se quantas paredes e lajes são atravessadas | §40 do pedido: aberturas só com autorização |
| A287 | «Desenhar os tubos e as condutas» vem ligado; projectos antigos só os ganham ao gerar outra vez | «Atualizar instalações» não deve acrescentar o que não foi pedido |
| A288 | Trancar uma linha guarda também as duas unidades dela | Mudar uma unidade deixava os tubos soltos |
| A289 | Uma linha apagada não volta enquanto a unidade for a mesma | Uma decisão sua não se desfaz sozinha |
| A290 | A unidade exterior fica, se puder, por baixo dos tubos da interior | Menos curvas e menos tubo à vista |
