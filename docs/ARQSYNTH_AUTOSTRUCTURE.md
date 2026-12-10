# ArqSynth Automation Engine — AutoStructure

Concepção estrutural automática orientada pela intenção do projeto. Módulo do motor de automação
(`docs/ARQSYNTH_AUTOMATION_ROADMAP.md`), irmão do AutoFurnishing e do AutoFinishing.

**Princípio:** o arquiteto diz o que quer da estrutura e onde é construída; o ArqSynth lê a arquitetura de todos
os pisos, propõe um traçado coerente, mostra os conflitos e mantém a proposta em dia. **O engenheiro dimensiona,
verifica e assina.**

Estados usados neste documento: **Planeada** · **Em desenvolvimento** · **Implementada** (código feito, sem teste
automático) · **Testada** (testes automáticos e janela real). Nada é dado por concluído só porque o botão existe.

---

## 1. O que o pedido exige (as regras que mandam)

- Um módulo **do motor de automação existente**, no grupo **AutoStructure** da aba Automação — não uma aplicação
  à parte. Reutilizar o que o programa já tem; não duplicar.
- **Algoritmos determinísticos primeiro.** A IA é opcional e nunca calcula nem valida a segurança. Tudo funciona à
  mão, sem rede; os resultados são reproduzíveis, auditáveis e editáveis.
- **Não usar coeficientes arbitrários** para compensar materiais desconhecidos ou falta de fiscalização. Dados
  essenciais em falta → avisos, e nunca «validado».
- Ler **todos os pisos de uma vez**; nunca resolver cada piso sozinho. Restrições obrigatórias nunca são violadas.
- **Não alterar** paredes, portas, janelas nem compartimentos sem autorização: mostrar os conflitos e o que teria
  de mudar.
- Não escolher sozinho sistemas cujo cálculo não esteja implementado, a não ser como proposta conceptual dita
  como tal. Fundações sem dados geotécnicos: só estudo preliminar condicionado.
- Não assumir a regulamentação portuguesa por inteiro (Cabo Verde). Não apresentar estimativas empíricas como
  cálculo certificado, nem percentagens de segurança sem fundamento analítico.
- **Nunca** classificar sozinho uma estrutura conceptual como pronta para construir. Guardar o histórico.
- Não criar funções fictícias, resultados simulados dados como reais, nem botões sem função.

## 2. O que o programa já tinha (e o AutoStructure reutiliza)

| O quê | Onde | Como o AutoStructure o usa |
|---|---|---|
| Pilares, vigas, sapatas e lajes como elementos IFC paramétricos, com tipos do catálogo e do projeto | `model/bim.py` (`add_column`, `add_beam`, `add_footing`), `ifc/model.py` | Os pilares, as vigas e (0.693) as lajes gerados **são esses mesmos elementos** — nos desenhos, nas tabelas, no IFC |
| Vigas presas aos seus dois pilares (seguem-nos) | `ifc/edit.py` `tie_beam`, `beams_of` | Cada viga gerada fica presa |
| A parede recortada onde passa a estrutura (0.531) | `ifc/structure_cuts.py` | Automático: por isso **não é preciso baixar nem alterar paredes** |
| Nós de um conjunto de paredes (cantos, T, cruzamentos, extremos) | `core/structure.py` `proposal_nodes` (0.98) | O grafo de cada piso |
| «Propor estrutura» de um piso a partir das paredes (0.98) | `bim.propose_structure` | Fica como estava (um piso, um pilar em cada encontro, baixa as paredes). Os pilares que fizer contam como «seus» |
| Modelo analítico a partir do modelo físico, com verificações de modelo | `core/structural.py`, `bim.analytical_model`, `ifc/structural.py` (IfcStructuralAnalysisModel) | Lê os pilares e as vigas gerados sem alteração (testado) |
| Ações, análise de pórtico 3D, combinações, P-Δ | `model/structure_loads.py`, `structure_analysis.py`, `core/space_frame.py` | Fase 2 e 4 |
| Verificação de betão armado, alvenaria resistente, aço | `model/structure_design.py`, `core/ec2`, `model/wall_loads.py`, `model/steel_analysis.py` | Fase 5 |
| Quantidades e memória de cálculo | `model/structure_quantities.py`, `structure_report.py` | Fases 3 e 4 |
| Função de cada compartimento | `verify/reader.py`, `model/program_rules.py` (`room_uses`) | Onde um pilar solto não pode ficar |
| Comandos, automações, ensaio, um passo de desfazer, painel | `model/commands.py`, `core/automation`, `ui/automation_panel.py` | Tudo: o AutoStructure só acrescenta comandos e textos |

## 3. Estratégia estrutural (`core/autostructure/strategy.py`)

Guardada **no projeto** (no edifício do IFC, `ArqSynth_Parametros.AutoEstrutura`), com o estado e o histórico.

**Objetivo** — o que se quer da estrutura. Nesta fase define só o vão máximo entre apoios e quanto pesa, na
escolha, um pilar solto dentro de um compartimento do piso de baixo:

| Objetivo | Vão de partida | Peso do pilar solto |
|---|---|---|
| Robustez e facilidade de execução | 4,0 m | 1,0 |
| Menor custo global | 4,5 m | 0,8 |
| Melhor relação custo-benefício (de origem) | 5,0 m | 0,8 |
| Grandes vãos | 7,0 m | 1,5 |
| Elevado desempenho estrutural | 4,5 m | 1,0 |
| Flexibilidade arquitectónica | 6,0 m | 1,5 |
| Sustentabilidade | 5,0 m | 0,8 |
| Personalizado | o vão escrito à mão (2 a 12 m) | o do objetivo escolhido |

**Contexto de construção** — onde é construída. **Não muda nenhum coeficiente de segurança**: com controlo
limitado pede um traçado mais simples e regular (vão mais curto) e diz os ensaios e dados em falta.

| Contexto | Vão máximo | Diz em falta |
|---|---|---|
| Materiais com rastreabilidade ou controlo limitado | 4,0 m | ensaios do betão, certificados do aço, fiscalização, cura |
| Construção convencional (de origem) | 5,5 m | ensaios do betão |
| Fiscalização rigorosa | o do objetivo | — |
| Construção industrializada | o do objetivo | — |

Sempre ditos em falta, em qualquer projeto: **dados geotécnicos** (fundações só como estudo preliminar),
**regulamentação aplicável** (país e versão — a portuguesa não é assumida) e **ações** por confirmar.

Os valores são **predefinições editáveis** (`docs/VALORES-A-CONFIRMAR.md` §19), não regulamento nem cálculo.
Um vão escrito à mão acima do que o contexto recomenda é aceite e dito.

(0.693) A estratégia guarda também o **tipo de laje** (de origem «laje de 15 cm» do catálogo — a espessura é a do
tipo, não é um dimensionamento) e **que lajes se fazem**: todas (pisos e cobertura, de origem), só as de piso, ou
nenhuma.

## 4. Zonas estruturais

| Zona | O que é | Estado |
|---|---|---|
| Preferenciais | Encontros de paredes (cantos, T, cruzamentos) — sobretudo os que coincidem em vários pisos | **Testada** |
| Permitidas | Ao longo das paredes das linhas de apoio, fora dos vãos | **Testada** |
| Condicionadas | Um pilar solto dentro de um compartimento do piso de baixo, ou fora do contorno desse piso: aceite, avisado | **Testada** |
| Proibidas | Portas e janelas (com 10 cm de folga); circulações, entradas, escadas e garagens; os ambientes que o arquiteto fechou. Um pilar do piso de cima que caia numa delas **nasce numa viga de transição** (0.692, §5) | **Testada** |
| Bloqueados pelo utilizador | Pilares do arquiteto, pilares automáticos movidos, mudados de secção ou trancados: ficam, e o traçado contorna-os | **Testada** |
| Zonas desenhadas (polígonos livres) | O núcleo aceita-as (`building.Zone`); falta a ferramenta de desenhar | Planeada |

«Definir zonas estruturais» fecha ou abre **ambientes** a pilares soltos (parâmetro `AutoEstruturaZona` do
compartimento), por cima do que a função diz.

## 5. Como o traçado é gerado (`core/autostructure/layout.py`)

Sempre da mesma maneira para o mesmo edifício (a ordem das paredes não muda o resultado):

1. **Grafo de cada piso.** As paredes retas com 1,50 m ou mais de altura; um nó em cada canto, T, cruzamento e
   extremo. Os contornos fechados são as células; a sua união, a implantação do piso. Parede com a implantação só
   de um lado = exterior; a que não fecha nada = solta (fica de fora). As curvas e as baixas não são lidas (dito).
2. **Linhas de apoio.** As paredes exteriores; e as interiores precisas para que nenhum **painel de laje** (parte
   da implantação entre linhas de apoio) tenha o vão menor — o maior círculo que lá cabe — acima do vão máximo:
   toma-se a parede que passa mais perto do meio do maior painel, até não haver nenhum acima ou não haver parede
   (dito: pede viga à vista, pilar interior ou outro tipo de laje). **Não se força uma malha ortogonal**: as
   linhas são as da arquitetura, em qualquer ângulo.
3. **Pilares, do piso de cima para baixo.** Em cada linha de apoio (paredes em fila): um pilar em cada extremo e
   os menos possíveis entre eles para manter os vãos — primeiro nos encontros, fora das portas e janelas,
   repartidos por igual. Um sítio vale menos se, nos pisos de baixo, o pilar ficasse solto num compartimento; não
   é escolhido se ficasse numa porta, numa passagem ou num ambiente fechado. **Cada pilar desce por todos os pisos
   de baixo**; onde não pode, pára e **nasce numa viga de transição** do piso de baixo (0.692, a seguir).
4. **Vigas.** Entre pilares vizinhos de cada linha, pelo eixo da parede, de face a face, com o topo no topo dos
   pilares (o nível do piso de cima).
5. **Encaixe.** O pilar tem o lado maior ao longo da parede; no extremo de uma linha fica **dentro da parede**, com
   o topo à face exterior do canto. Diz-se: pilar dentro de um vão, mais largo do que a parede, dois a menos de
   80 cm, viga ou painel acima do vão.

Se as paredes não fecham nenhum contorno, todas são linhas de apoio (como a proposta da 0.98) e isso é dito.

### 5.1 Pilar que nasce em viga de transição (0.692)

Só acontece quando não há outro sítio: os sítios por cima de uma porta, de uma passagem ou de um ambiente fechado
continuam a ser evitados na escolha (custam mais do que qualquer outro); sobram os pilares obrigatórios — os
extremos das linhas do piso de cima, um canto de um piso recuado.

| O que fica por baixo | A viga de transição | Pilares novos |
|---|---|---|
| Porta ou janela de uma **linha de apoio** (uma fachada) | A viga da própria linha, entre os pilares que a linha já tem de um lado e do outro do vão | Nenhum |
| Porta de uma parede que **não é linha de apoio** | Viga curta por cima da porta | Um de cada lado, a 10 cm da ombreira |
| Passagem, entrada, escada, garagem, ambiente fechado ou zona fechada (sem parede por baixo) | Viga de parede a parede, pelo sítio do pilar: ao longo da parede em que o pilar está ou atravessada — a que der a solução mais curta, contando 1 m por cada pilar novo | Um em cada ponta, dentro da parede, se lá não houver já um; descem como os outros |

- O pilar de cima fica com o pé no nível desse piso, chama-se **«Pilar sobre viga N»** e a viga **«Viga de
  transição N»** (no nome, nas Propriedades, nas tabelas); ambos levam a marca no elemento.
- É dito como **aviso**, não como erro: «solução possível, mas a viga recebe uma carga concentrada e tem de ser
  calculada pelo engenheiro». Se a viga passar o vão máximo da estratégia, há um segundo aviso com o comprimento.
- **Continua a ser erro** quando não há onde a pôr: nenhuma parede de um dos lados, a ponta cai numa porta ou
  numa zona fechada, o pilar da ponta não pode descer, ou a viga teria mais de 12 m.
- As vigas das paredes param nos pilares das pontas da viga de transição (nenhuma viga passa por um pilar).
- Regenerar: se a arquitetura mudar e o pilar já puder descer, a viga de transição e os seus pilares saem e o
  pilar passa a descer.

### 5.2 Lajes (0.693)

Por cima de cada piso lido, **uma laje** — o chão do piso de cima, ou a cobertura por cima do último:

| | Regra |
|---|---|
| Contorno | O contorno exterior do piso (o mesmo que separa paredes exteriores de interiores), levado até à **face de fora das vigas das fachadas** (metade da largura da viga para fora do eixo da parede). Um piso em L dá uma laje em L; dois corpos separados, duas lajes |
| Nível | O topo da laje no nível do piso de cima (o topo dos pilares e das vigas que a seguram); a de cobertura, no topo do último piso. A laje fica no piso cujo chão é, como as lajes desenhadas à mão |
| Espessura | A do tipo de laje da estratégia. **Não é dimensionada** |
| Onde o piso de cima é mais pequeno | A laje cobre o piso de baixo todo: a parte sem piso por cima é um terraço |
| Onde o piso de cima é maior (balanço) | A laje **não é prolongada**; é dito como aviso, com a área que fica de fora |
| Laje do arquiteto | Onde já há uma laje estrutural sua a esse nível (o nível dentro do corpo da laje, ±10 cm) sobre mais de metade da área, **fica a sua** e nenhuma é feita; se cobrir só uma parte, faz-se o resto ao lado |
| Aberturas (0.694) | Onde chega uma escada e onde passa a caixa de um elevador — §5.3 |
| O que não faz | A laje do piso mais baixo (é das fundações), aberturas de courettes, lajes inclinadas, rebaixos |

- É a laje do programa (tipo do catálogo ou do projeto, função «estrutural»), com a marca `AutoEstrutura` e o
  estado «Proposta conceptual». Entra no mesmo passo de desfazer dos pilares e das vigas.
- **Regenerar**: a que está igual fica; se o contorno, o nível ou o tipo mudarem, é refeita. Uma laje gerada que
  o arquiteto **mudou à mão** (uma abertura para a escada, outro contorno, outro tipo) ou **trancou** fica como a
  deixou e conta como laje sua.
- «Tirar a estrutura automática» tira-as com o resto; as mudadas à mão e as trancadas ficam.
- Os painéis de laje continuam a ser medidos pelas linhas de apoio (§5, ponto 2): a laje gerada é uma só por piso,
  não uma por painel.

### 5.3 Aberturas das escadas e dos elevadores (0.694) (`core/autostructure/openings.py`)

A laje gerada é **aberta** onde uma escada do projeto chega a ela e onde a caixa de um elevador a atravessa. A
abertura faz parte do contorno da laje (um furo, ou um recorte quando toca o bordo), não é um elemento à parte.

| | Regra |
|---|---|
| Que escadas | As do programa — de betão (reta, em L, em U, em V, em caracol) e metálicas. Uma escada vinda de outro programa, sem parâmetros, não abre nada |
| Que laje | A laje a que a escada **chega**: o topo da escada a 5 cm ou menos do nível da laje, e o pé pelo menos 50 cm abaixo. Uma escada de meio piso não abre nada; a do piso de cima abre a laje seguinte, não a do seu chão |
| A abertura | A planta inteira dos lanços e dos patamares intermédios, com a largura da escada; o último lanço **até ao último espelho** (daí para a frente o lanço assenta na laje). Numa escada em U, o intervalo entre os lanços fica aberto também. Numa metálica, mais 10 cm de cada lado para as vigas laterais |
| Elevador | O contorno de fora da caixa (com as paredes de 15 cm), em todas as lajes acima de 50 cm do fundo da caixa — a de cobertura incluída |
| Pé-direito | **Não é medido**: a abertura não é encurtada onde já haveria altura para passar por baixo da laje. Quem a quiser mais curta muda o contorno à mão (a laje fica como a deixar) |

- Dito no resultado: «Lajes abertas para: Escada 1 (laje por cima de Térreo)…»; «Analisar a arquitetura» diz, em
  cada piso, o que atravessa a laje de cima.
- **Regenerar**: uma escada colocada, movida ou mudada depois faz a verificação dizer «desatualizada»; gerar outra
  vez refaz só a laje que mudou (pilares e vigas ficam). A escada nunca é alterada.
- Avisos novos: **uma viga atravessa a abertura** (fica por cima de quem sobe — com o comprimento atravessado) e
  **um pilar fica dentro da abertura**. Nada é mudado sozinho.
- A laje do arquiteto não é aberta (é dele). Um elevador colocado depois continua a abrir as lajes que encontrar,
  como já fazia; ao gerar outra vez, a laje gerada passa a ter a abertura no próprio contorno.

## 6. Continuidade vertical (`core/autostructure/continuity.py`)

«Verificar a continuidade vertical» olha para **todos** os pilares do projeto, feitos por quem for: cada um que
não nasça no nível mais baixo tem de ter por baixo um pilar no mesmo sítio (5 cm) ou uma parede marcada como
resistente. Desalinhado até 60 cm: aviso com a distância. Sem nada: erro. Só geometria.

(0.692) Um pilar que assenta numa **viga** — o seu centro sobre a viga ou a menos de 10 cm da face dela, o pé no
topo da viga — é dito como «nasce em cima de «Viga …» (viga com x m) — uma viga de transição, a calcular pelo
engenheiro»: aviso, não erro, para a viga de quem for (da automação ou desenhada à mão).

## 7. Comandos e automações

Grupo **AutoStructure** da aba Automação (`core/automation/native.py`), sobre comandos do registo único
(`model/autostructure_commands.py`):

| Automação | Comando | Estado |
|---|---|---|
| Configurar a estratégia estrutural (0.693: tipo de laje e que lajes se fazem) | `doc.structure.strategy` | **Testada (0.691.0, 0.693.0)** |
| Analisar a arquitetura | `doc.structure.analyse` (só leitura) | **Testada (0.691.0)** |
| Definir zonas estruturais (ambientes) | `doc.structure.zone` | **Testada (0.691.0)** |
| Gerar a estrutura automática (e regenerar: correr outra vez) — pilares, vigas e (0.693) lajes | `doc.structure.generate` (com ensaio) | **Testada (0.691.0–0.693.0)** |
| Verificar conflitos da estrutura | `doc.structure.check` (só leitura) | **Testada (0.691.0)** |
| Verificar a continuidade vertical | `doc.structure.continuity` (só leitura) | **Testada (0.691.0)** |
| Trancar / Destrancar os pilares, vigas e (0.693) lajes selecionados | `doc.structure.lock` | **Testada (0.691.0, 0.693.0)** |
| Tirar a estrutura automática | `doc.structure.clear` | **Testada (0.691.0)** |
| Gerar alternativas · Comparar alternativas | — | Planeadas (fase 3) |
| Pré-dimensionar | — | Planeada (fase 2) |
| Optimizar estrutura | — | Planeada (fase 3) |
| Exportar modelo analítico · Gerar relatório estrutural | hoje pelos comandos da fita Estrutura que já existiam | Planeadas no grupo (fase 4) |

**Regenerar** é correr «Gerar» outra vez: o que está igual fica o elemento que é; o que mudou é refeito; o que o
arquiteto colocou, moveu, mudou de secção ou trancou fica e o traçado contorna-o. Tudo num passo de desfazer;
sem nada para mudar, nenhum passo.

## 8. O que cada elemento guarda

- Pilar e viga gerados: `ArqSynth_Parametros.AutoEstrutura` (JSON: identidade, sítio, secção, **estado**;
  0.692: `born: "beam"` no pilar que nasce em viga, `transfer: n` na viga que leva n pilares),
  `AutoEstruturaTrancado`.
- (0.693) Laje gerada: a mesma marca (identidade — piso, nível, tipo e contorno —, área, espessura, nível e canto
  de quando foi feita: é por aí que se sabe se foi mudada à mão; `roof` na de cobertura), `AutoEstruturaTrancado`.
- Edifício: estratégia (objetivo, contexto, vão, tipos; 0.693: tipo de laje e que lajes se fazem), **estado de
  validação** e **histórico** das gerações (as últimas 20: objetivo, contexto, vão, pilares, vigas, lajes, erros,
  estado).
- Compartimento: `AutoEstruturaZona` («forbidden», «allowed» ou vazio).

## 9. Estados de validação

`Proposta conceptual` → `Pré-dimensionada` → `Analisada` → `Verificações pendentes` → `Verificada pelo motor
regulamentar implementado` → `Revista pelo engenheiro responsável` → `Aprovada pelo responsável técnico`.

**Na 0.691 o programa só põe «Proposta conceptual».** Os dois últimos estados só poderão ser postos por uma
pessoa. Nenhum estado significa «pronta para construir».

## 10. Fases

| Fase | Conteúdo | Estado |
|---|---|---|
| 1 Concepção geométrica | Leitura de todos os pisos, zonas, linhas de apoio, pilares e vigas, continuidade, conflitos, edição à mão e cadeado, regeneração | **Em desenvolvimento** — primeiro caso completo **Testado (0.691.0)**; pilar que nasce em viga de transição **Testado (0.692.0)**; lajes geradas **Testado (0.693.0)**; aberturas das escadas e dos elevadores nas lajes **Testado (0.694.0)**; faltam: zonas desenhadas, vigas sem parede por baixo para os painéis de laje, núcleos e paredes resistentes, fundações preliminares |
| 2 Análise conceptual e pré-dimensionamento | Ligar às ações, à análise e à verificação que já existem; secções propostas; estado «Pré-dimensionada» | Planeada |
| 3 Optimização económica | Base de custos local com incerteza, três alternativas (execução simplificada, custo-benefício, liberdade espacial), frente de Pareto com a segurança como restrição | Planeada |
| 4 Análise e interoperabilidade | Modelo analítico e relatório no grupo; formatos de troca só os testados | Planeada |
| 5 Verificação regulamentar avançada | Biblioteca de regulamentos por país e versão (cada regra com fonte, versão, âmbito, unidades, validade) | Planeada |

## 11. Limitações conhecidas (0.694.0)

- **Não dimensiona nem verifica.** As secções (20×50 de origem) são as do desenho, não de cálculo.
- Só estrutura reticulada de pilares e vigas sobre as paredes, com uma laje por cima de cada piso (0.693). Não
  gera fundações, núcleos, paredes resistentes nem contraventamentos; não propõe vigas onde não há parede (avisa).
- **Aberturas (0.694):** a abertura da escada é a planta inteira da escada — o pé-direito por baixo da laje não é
  medido, por isso não é encurtada; não há viga de bordo (cadeia) à volta da abertura nem reforço: é só o furo. A
  laje do arquiteto não é aberta nem se avisa que lhe falta a abertura. As courettes não são abertas.
- **Lajes (0.693):** a espessura é a do tipo, igual em todos os pisos — não depende do vão. Não se faz a laje do
  piso mais baixo. Um
  balanço não é desenhado (aviso). A laje, a viga e a parede de fachada têm as faces de fora no mesmo plano e a
  laje ocupa os 15 cm de cima das paredes de baixo: o corpo das paredes não é recortado pela laje (só pelos
  pilares e vigas). A laje de cobertura é plana, sem platibanda nem pendentes.
- Não lê paredes curvas nem com menos de 1,50 m de altura.
- Uma linha de apoio não salta um intervalo sem parede entre duas paredes em fila.
- Um pilar de canto junto a uma porta (a menos de 50 cm do canto dos eixos, com pilar de 50 cm) é dito como
  conflito; não é rodado sozinho.
- A viga gerada segue o eixo da parede; se depois mover um dos seus pilares à mão, o programa refá-la entre os
  centros dos dois (comportamento das vigas presas, anterior a este módulo).
- Tipos metálicos do catálogo são aceites como tipo de pilar ou viga, mas não foram testados neste módulo.
- O objetivo ainda não altera custos, carbono nem desempenho: só o vão e o peso do pilar solto (dito no
  resultado).
- **Viga de transição (0.692):** é só o traçado — a viga tem a secção das outras (20×50 de origem) e não é
  dimensionada para a carga concentrada; o modelo analítico lê a viga e o pilar, mas a ligação do pilar a meio
  da viga não foi verificada na análise. Numa viga atravessada, um pilar de canto pode ficar até 15 cm fora do
  eixo da viga (fica dentro da parede de cima). Uma porta encostada ao fim da parede (sem espaço para o pilar)
  continua a dar erro. Os pilares das pontas podem ficar perto de outros da mesma parede (dito como nota).
- Um pilar que desce de um canto do piso de cima mantém a orientação desse canto: no piso de baixo pode ficar
  atravessado numa parede (30 cm para dentro do compartimento). Por melhorar.
- Projetos de aceitação do pedido cobertos por testes: moradia com pisos desalinhados, piso recuado, passagem a
  manter livre, pilar do arquiteto. Por cobrir: cave de estacionamento, escola, comércio de grandes vãos,
  armazém, geometria irregular com curvas, piscina na cobertura, terreno inclinado.

## 12. Decisões a confirmar com o dono

| N.º | Decisão tomada | Porquê |
|---|---|---|
| A20 | A estratégia, o estado e o histórico ficam no projeto (no edifício do IFC), não na pasta da suite | Viajam com o ficheiro e desfazem-se com Ctrl+Z |
| A21 | Livres de pilares soltos por função: circulação, entrada, escada, garagem; os outros compartimentos aceitam, com aviso | O arquiteto pode fechar ou abrir qualquer ambiente |
| A22 | Linhas de apoio = paredes exteriores + as interiores precisas para os painéis de laje; não todas as paredes | Menos pilares do que um em cada encontro; a «Propor estrutura» antiga continua para quem a quiser |
| A23 | Pilar com o lado maior ao longo da parede e, no canto, dentro da parede à face exterior; viga 20×50 e pilar 20×50 de origem | Não sair da parede; valores de desenho, por confirmar |
| A24 | O AutoStructure não baixa as paredes até à viga (a proposta antiga baixava) | O pedido proíbe alterar paredes sem autorização; o recorte da 0.531 já resolve o desenho |
| A27 | (0.694) A laje gerada é aberta para cada escada que chega a ela (a planta inteira da escada, até ao último espelho; sem medir o pé-direito) e para a caixa de cada elevador; uma viga ou um pilar na abertura é só avisado | Pedido do dono a 2026-12-10 («Sim, faça a 0.694»); as medidas são escolhas minhas, a confirmar |
| A26 | (0.693) Uma laje por cima de cada piso, cobertura incluída, até à face de fora das vigas das fachadas, com a espessura do tipo (15 cm de origem — não é dimensionamento); onde o arquiteto já tem laje estrutural a esse nível, fica a dele; sem laje no piso mais baixo e sem aberturas de escadas; um balanço é só avisado | Pedido do dono a 2026-12-10 («Sim, faça a 0.693»); o resto são escolhas minhas, a confirmar |
| A25 | (0.692) Um pilar que não pode descer nasce numa viga de transição, dita como **aviso** e não como erro; por cima de um vão de fachada usa-se a viga da fachada sem pilares novos; noutros casos a viga mais curta de parede a parede (1 m por pilar novo), até 12 m | Pedido do dono a 2026-12-10 (desenho do pilar deslocado sobre a viga); a segurança fica com o engenheiro |
