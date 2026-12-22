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
| §8 Equipamentos | O AutoFurnishing põe louças, bancadas e aparelhos já com as ligações | `core/furnish` | É daí que vêm as necessidades |

**Falta de raiz:** o grafo comum das redes, a leitura das necessidades do edifício, as prumadas entre pisos, o
percurso desde a entrada da água até às louças, zonas técnicas, alternativas, estados por rede, telecomunicações,
bombagem, reservatórios, solar.

## 3. Nomes do pedido e onde ficam no programa

| Pedido (§54) | No programa | Estado |
|---|---|---|
| `MEPConnectorRegistry` | `IfcDistributionPort`, lido por `model/mep.py` | **Testada (0.722)** |
| `MEPNetworkGraph`, `MEPValidationEngine` (conectividade) | `core/mep/graph.py` | **Testada (0.722)** |
| `MEPBuildingAnalyzer` | `core/mep/needs.py`, `model/mep.py` | **Testada (0.722)** |
| `MEPClashIntegration` | `core/mep/crossings.py` sobre `model/clashes.py` | **Testada (0.722)** |
| `MEPIntentEngine` | `core/mep/context.py` (dados do local — 0.722; perfis de concepção quando houver o que mudem) | Em desenvolvimento |
| `MEPRoutingEngine`, `TechnicalZoneMapper` | `core/mep/routes.py` (o custo de cada metro conforme a zona) | **Testada (0.723)** |
| `GravityRoutingEngine`, `VerticalShaftOptimizer` | `core/mep/plumbing.py` (coletores e prumadas) | **Testada (0.723)** |
| `WaterSupplyEngine`, `WastewaterEngine` (geração) | `core/mep/plumbing.py`, `core/mep/entries.py`, `model/mep_water.py` | **Testada (0.723)**; o cálculo num botão é o passo 3 |
| `HydraulicCalculationEngine`, `StormwaterEngine`, `ElectricalCircuitEngine`, `MEPFittingGenerator` | já existiam (§2) | Reutilizados |
| Os outros | — | Planeados; sem botão até existirem |

## 4. Dados do local (`core/mep/context.py`)

Guardados **no projecto** (no edifício do IFC, `ArqSynth_Parametros.AutoMEP`). Todos começam **por indicar**; nenhum
é presumido. A pressão e o país são os do Verificador (um só sítio para cada dado).

| Dado | Valores | Para que serve |
|---|---|---|
| Abastecimento de água | por indicar · rede pública contínua · rede pública intermitente · reservatório próprio (autotanque, furo) | Diz se é preciso armazenar e bombar |
| Pressão na entrada (kPa) | por indicar · o valor | É a que o cálculo da água usa; sem ela o cálculo usa 300 kPa **e isso é dito** |
| Esgotos | por indicar · rede pública · sistema próprio · existente | Diz que falta a solução de tratamento |
| Alimentação eléctrica | por indicar · monofásica · trifásica | Dito em falta |
| Ocupantes | por indicar · número | Água quente, reservas |
| Exposição marítima | por indicar · sim · não | Aviso de corrosão |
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

**Água.** Um tubo ao longo da parede das louças de cada compartimento; as subidas ficam na ponta desse tubo mais afastada
da prumada de esgoto. A água quente parte do aparelho mais próximo que a produz.

**Entrada e saída.** O arquitecto diz o lado; o programa propõe o ponto nesse lado mais perto do que vai servir, junto a
um canto e nunca numa porta ou janela, e diz que é uma proposta a confirmar com a entidade gestora.

**Refazer.** Cada tubo leva a marca do programa e o seu eixo de origem. Uma rede trancada, com um tubo movido ou com um
tubo do arquitecto ligado fica inteira; o que falta continua a partir dela quando há um tubo à altura corrente. Um tubo do
arquitecto nunca é marcado nem tirado. Sem nada de novo, nada é alterado.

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
| Pré-dimensionar instalações | — | Passo 3 |
| Gerar instalações eléctricas e iluminação | — | Passo 4 |
| Os outros comandos do pedido §4 | — | Passos 5 em diante |

## 9. Os passos

| Passo | Versão | Conteúdo | Pedido |
|---|---|---|---|
| 1 | 0.722 | Dados do local, necessidades, grafo comum, conectividade, incompatibilidades | §6–10, §40, §42, §52 |
| ~~2~~ | 0.723 (feito) | Prumadas partilhadas entre pisos e geração das redes de água e esgotos do edifício inteiro, da entrada às louças e das louças à descarga; pendentes; regenerar, trancar, tirar | §11–14, §19, §20, §49 |
| 3 | 0.724 | Pré-dimensionar tudo num botão (água, água quente, esgotos, pluviais) com os dados em falta ditos; estados por rede | §15, §18, §23, §52 |
| 4 | 0.725 | Tomadas pelo mobiliário, interruptores pela porta, luzes; circuitos por utilização; todos os pisos | §25–28, §32 |
| 5 | 0.726 | Painel «Centro MEP»: redes, por ligar, conflitos, estado, ver por sistema e por piso | §53 |
| 6 | — | Actualizar só o que mudou quando uma louça ou uma parede muda | §43 |
| 7 | — | Perfis de concepção e alternativas comparadas (comprimentos, acessórios, conflitos; custo só com preços do projecto) | §5, §45, §46 |
| 8 | — | Reservatórios e autonomia; bombagem (requisitos; escolha só com curvas do fabricante) | §16, §17 |
| 9 | — | Ventilação sanitária, caixas de visita, colector até à rua | §21, §22 |
| 10 | — | Plantas por rede, esquemas verticais e isometrias em folhas | §50 |
| 11 | — | Telecomunicações, climatização, solar, gás | §34–37 |

## 10. Limitações conhecidas (0.723)

- **A geração não dimensiona.** Os tubos vêm com 25 mm (água) e 100 mm (esgoto); os ramais das louças com os diâmetros
  que o programa já lhes dava. «Dimensionar águas» e «Dimensionar esgotos» fazem o cálculo; num só botão, no passo 3.
- Só as louças que estão num ambiente entram na rede; as outras são ditas.
- Fica uma ponta tapada por fazer junto ao aparelho que produz a água quente, e a do topo de cada prumada (ventilação).
- As sapatas isoladas são contornadas pelos coletores; as contínuas (vigas de fundação) não: «Verificar
  incompatibilidades» diz a passagem.
- Sem caixas de visita, sem coletor até à rua, sem ventilação secundária (passo 9); sem retorno de água quente, sem
  válvulas de seccionamento.
- Uma rede trancada feita a outra altura que não a corrente não recebe a parte nova: é dito, e ficam duas.
- Fazer os tubos leva cerca de 0,4 s por louça (uma moradia, 2 a 5 s; 85 louças em quatro pisos, 35 s). O traçado leva
  1 a 2 s; repetir sem nada de novo, o mesmo.
- Os circuitos eléctricos são verificados pelas regras que já existiam (`model/electrical_check.py`); os cabos não têm
  grafo próprio.
- «Tubos um sobre o outro» só vê tubos rectos; condutas rectangulares são comparadas pelo eixo.
- A posição de um equipamento num compartimento é a do seu centro em planta.

## 11. Decisões a confirmar com o dono

| N.º | Decisão tomada | Porquê |
|---|---|---|
| A37 | Os conectores do pedido são as ligações IFC que o programa já tinha, sem entidade nova | O pedido proíbe duplicar; viajam no ficheiro |
| A38 | O grupo chama-se «AutoMEP» na aba Automação | O pedido usa os dois nomes; os irmãos chamam-se assim |
| A39 | Os perfis de concepção (economia, manutenção…) só aparecem quando mudarem o resultado | O pedido proíbe botões sem função |
| A40 | Um tubo vertical que atravessa uma laje é uma passagem a prever, não um conflito; numa viga ou num pilar é erro | §40 |
| A41 | Alturas dos tubos: água fria a 2,40 m e quente a 2,50 m do piso, a 10 e 16 cm da parede; prumadas a 15 cm das duas paredes do canto; coletores a partir de 50 cm abaixo do piso mais baixo, com 2 % | Valores de partida do programa (VALORES §21) |
| A42 | Uma prumada é partilhada quando desce no compartimento ou até 60 cm dele, a menos de 6 m da sanita, e sem os ramais atravessarem o compartimento | Menos prumadas, sem tubos à vista |
| A43 | A prumada sobe 50 cm acima da cobertura, também quando passa num quarto do piso de cima (é dito) | Ventilação primária; a alternativa (válvula de admissão de ar) é decisão do projetista |
| A44 | O arquitecto diz o lado da entrada e da saída; o ponto exacto é proposto | O programa não sabe onde passa a rede pública |
| A45 | Uma rede com um só tubo movido ou acrescentado à mão fica inteira como está | Nunca desfazer trabalho manual |
