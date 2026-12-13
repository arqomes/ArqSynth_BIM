# ArqSynth — AutoDetails e AutoSpecification

Pedido «ARQSYNTH BIM & CAD — AutoDetails & AutoSpecification — Motor de geração automática de pormenores
construtivos, documentação técnica e especificações de execução» (65 secções). Primeira versão: **0.701.0**
(2026-12-11).

Dois módulos da aba **Automação**, no conjunto «Documentação Técnica» (dois grupos do painel: «Documentação Técnica
— AutoDetails» e «Documentação Técnica — AutoSpecification»). Como o AutoFurnishing, o AutoFinishing e o
AutoStructure, **não têm motor próprio**: são comandos do registo (`model/techdoc_commands.py`) e automações de
origem (`core/automation/native.py`) — um passo de desfazer, Ensaiar, perfis, MCP — sobre o que o programa já tinha.

Regras do pedido que mandam no desenho:

- determinístico e local — a IA é opcional e não está nesta versão;
- **nada se inventa**: propriedades técnicas, referências normativas, dimensões, intenções e justificações do autor
  nunca são escritas pelo programa; o que o modelo não diz fica «[por definir: …]» ou «[A escrever pelo
  projetista …]»;
- nada do programa é dado como aprovado ou validado: a biblioteca de origem está «por rever pelo projetista», os
  pormenores ficam «conceptual» ou «gerado», nunca «aprovado»;
- as regras portuguesas não são aplicadas a Cabo Verde (as regras verificadas vêm dos pacotes ativos do
  Verificador, que já distinguem o país);
- não há botões sem função; não se duplicam bibliotecas (materiais, tipos, regras e medições são os que já existem).

---

## 1. Arquitetura

| Peça | Ficheiro | O que faz |
|---|---|---|
| Condições e campos | `core/techdoc/conditions.py` | condições JSON seguras e campos `{chave}` — nenhum código corre a partir de um ficheiro |
| ConstructionKnowledgeLibrary | `core/techdoc/knowledge.py` | sistemas construtivos, pormenores-modelo, especificações, cláusulas da memória; ficheiro JSON do arquiteto |
| ConstructionJunctionEngine | `core/techdoc/junctions.py` | encontros construtivos lidos de dados simples; agrupamento em soluções típicas e variantes |
| DetailRequirementAnalyzer + DetailMatchingEngine | `core/techdoc/requirements.py` | o que cada fase e perfil pede; o pormenor-modelo de cada solução |
| Documentos escritos | `core/techdoc/documents.py` | memória descritiva e justificativa compostas de factos; auditoria; comparação de versões; HTML |
| Ficheiros editáveis | `core/techdoc/writers.py` | `.docx` e `.odt` escritos à mão (sem bibliotecas novas), com os estilos de título do processador |
| Textos | `core/techdoc/texts.py` | juntos aos da Automação (`core/automation/texts.py`) |
| Leitura do modelo e estado | `model/techdoc.py` | o modelo lido para o motor; factos dos documentos; registo de pormenores; versões; estado no projeto |
| Comandos | `model/techdoc_commands.py` | `doc.techdoc.configure`, `doc.details.*`, `doc.spec.*` |

O núcleo (`core/techdoc`) não importa nada do modelo nem do Qt: testa-se com dados simples
(`tests/test_techdoc_core.py`). O lado do projeto testa-se numa casa real (`tests/test_techdoc_doc.py`).

### 1.1 O que se reutiliza (não se fez de novo)

- camadas e materiais das paredes: `doc.ifc.material_layers`, `layer_strengths` (estrutura, suporte, isolamento,
  acabamentos), `catalog.material_by_name` (categoria do material);
- eixos, alturas, espessuras: `wall_axis`, `wall_params`; exterior: `property_values(..., ("external",))` corrigido
  pela geometria (§3.2); estruturas leves: `framing_settings` (Steel / Wood frame);
- vãos: `HasOpenings → HasFillings`, `_local_aabb`; lajes: `slab_outline`; coberturas: `roof_params`; pilares:
  `column_box`; existente / novo / a demolir: `doc.status_of`;
- compartimentos, funções e conteúdos: `verify.reader.read`, `program_rules.room_uses`;
- lote, PDM e parâmetros urbanísticos: `doc.ifc.lot()`, `verify.urban.implantation` / `floor_area`;
- regras verificadas: `verify.check.check(doc)` (com o artigo e o pacote de cada regra);
- carimbo: `doc.title_block`; PDF: `ui/report_pdf.html_to_pdf`; cache por revisão: `model/kept.py`;
- estado guardado como os outros módulos: JSON no IfcBuilding (`_params` / `_set_params`) dentro de
  `doc.execute(IfcCommand(...))` — um passo de desfazer, nada no ficheiro da suite.

---

## 2. Biblioteca de conhecimento construtivo (`knowledge.py`)

### 2.1 Sistemas

`SYSTEMS`: alvenaria de blocos, alvenaria de tijolo, parede dupla, ETICS, betão armado, gesso cartonado, LSF, Wood
frame, parede genérica, laje de betão, cobertura plana, cobertura inclinada, caixilharias (alumínio, PVC, madeira,
aço, genérica) e portas. O sistema de uma parede é **reconhecido pelas camadas**, não pelo nome do tipo
(`wall_system`): estrutura de betão → betão armado; dois panos com isolamento entre eles → parede dupla; isolamento
exterior com acabamento delgado → ETICS; placas de gesso com isolamento → gesso cartonado; uma estrutura leve
(`framing_settings`) → LSF ou Wood frame; tijolo / bloco pela categoria do material; o resto → parede genérica.

### 2.2 Pormenores-modelo

`TEMPLATES` — 16 pormenores-modelo genéricos, cada um com: código, encontros que documenta, categoria (as 24 do §9
do pedido), condição de aplicação, parâmetros (lidos do modelo ou do projetista), componentes (selagem, fixação,
impermeabilização…), escalas, requisitos, especificações associadas, artigos do caderno de encargos, disciplina,
origem, versão, estado «por_rever», fabricante (vazio). Composição de parede, ombreira, verga, peitoril, soleira,
parede–pavimento, topo de laje na fachada, parede–pilar, canto de paredes, platibanda, beirado, bordo de cobertura
plana, parede junto ao terreno, zona húmida, base de duche, novo–existente.

**Nenhum tem cotas, espessuras de produtos ou desempenhos**: os parâmetros vêm do modelo (camadas, altura do
peitoril, material do caixilho, secção do pilar…) ou ficam por definir.

### 2.3 Especificações e cláusulas

- `SPECS` — 17 especificações genéricas, cada uma com os 15 campos do §21 (trabalho, materiais, características,
  desempenho, execução, tolerâncias, ensaios, aceitação, medição, referências…). Os campos de produto
  (`PRODUCT_FIELDS`: características, desempenho, tolerâncias, ensaios, aceitação, referências) ficam **vazios** —
  são do projetista ou do fabricante; o programa não os preenche.
- `CLAUSES` — as cláusulas da memória descritiva: secção, texto com campos, condição (`quando`) e exceção. Os campos
  são factos do modelo (§5).
- `CHAPTERS` 01–21 — capítulos do caderno de encargos a que as especificações pertencem.

### 2.4 O ficheiro do arquiteto

`configuracao/conhecimento_construtivo.json` na pasta da suite (formato `arqsynth-knowledge`, versão 1, campos em
português: `especificacoes`, `clausulas`, `chave`, `texto`, `quando`, `exceto`…). Lido com validação total — uma
condição com um operador desconhecido, um campo que não é nome, uma secção que não existe e o ficheiro é recusado
inteiro, com o erro dito. O que o arquiteto escreve vence o de origem com a mesma chave. `export_file` escreve a
biblioteca atual para o arquiteto partir dela.

---

## 3. Encontros construtivos (`junctions.py`)

### 3.1 O que se encontra

| Encontro | Como | Criticidade |
|---|---|---|
| Composição de parede (`wall_type`) | um por parede (as camadas) | 2 |
| Paredes que se encontram (`wall_wall`) | ponta de uma parede sobre o eixo infinito de outra, dentro do seu comprimento ± (meia espessura + 5 cm); L, T ou cruz | 3 |
| Parede–pilar (`wall_column`) | o eixo da parede passa pelo retângulo do pilar ou uma ponta está a menos de meia espessura + 5 cm dele | 2 |
| Parede–pavimento (`wall_floor`) | parede interior sobre a face de cima de uma laje (±2 cm) | 3 |
| Topo de laje na fachada (`wall_slab_edge`) | parede exterior sobre uma laje que não é a mais baixa | 1 |
| Parede junto ao terreno (`wall_ground`) | parede exterior do nível mais baixo | 1 |
| Ombreira / verga / peitoril (`window_*`) | cada janela numa parede exterior | 1 |
| Soleira (`door_threshold`) | cada porta numa parede exterior | 1 |
| Platibanda (`roof_parapet`) | parede que sobe mais de 20 cm acima da face de cima de uma cobertura plana | 1 |
| Beirado (`roof_eaves`) / bordo (`roof_edge`) | parede debaixo da cobertura (menos de 60 cm entre o topo da parede e a face de baixo), inclinada / plana | 1 |
| Zona húmida (`wet_room`) / base de duche (`shower_drain`) | compartimento de função húmida (`WET_USES`); com duche ou banheira nos conteúdos | 1 |
| Novo–existente (`new_existing`) | um encontro de paredes entre uma nova e uma existente | 1 |
| Pavimento (`floor_finish`, 0.705) | o pavimento que o AutoFinishing pôs num compartimento, na parede mais comprida dele (com o rodapé e a laje por baixo) | 3 |
| Revestimento de parede (`wall_finish`, 0.705) | um revestimento de parede que não é pintura (mais de 2 mm), no seu remate superior; o mesmo acabamento uma vez por compartimento | 3 |
| Teto falso (`false_ceiling`, 0.705) | o teto falso que o AutoFinishing pôs, na parede mais comprida do compartimento (o plenum fica fora da assinatura) | 2 |

### 3.2 O exterior pela geometria

A propriedade «IsExternal» do IFC não é de confiança (uma parede interior pode vir marcada como exterior). Por isso
`mark_exterior`: em cada piso preenche-se a união das paredes e dos compartimentos; em cada face de cada parede
tomam-se 5 pontos a meia espessura + 5 cm da face; se 3 ou mais estão fora de tudo o que está fechado, a parede é
exterior. Um piso sem nada fechado (uma parede solta) fica como o IFC diz.

### 3.3 Soluções típicas e variantes

Cada encontro tem uma assinatura (`signature`): o tipo, a exposição e os dados de construção (camadas com material,
espessura e função; material do caixilho; secção do pilar…) — **sem** comprimentos, larguras, nomes de
compartimentos, níveis ou pisos. Encontros com a mesma assinatura são **uma** solução (vinte instalações sanitárias
iguais = um pormenor típico; os cantos dos três pisos = um pormenor). Dentro do mesmo tipo e exposição, assinaturas
diferentes são **variantes** numeradas (a mesma parede com o bloco de 20 cm em vez de 15 é a variante 2).
Parecido não é igual: a mesma espessura com outro material é outra solução.

---

## 4. O que cada fase pede (`requirements.py`)

| Fase | Profundidade | Pede |
|---|---|---|
| Estudo prévio | 0 | só as composições das paredes |
| Anteprojeto, Licenciamento | 1 | e os encontros críticos (fachada, cobertura, vãos, terreno, zonas húmidas) |
| Projeto de execução, Fabrico e montagem, Construção e manutenção | 3 | todos |

Perfis: económica (−1 de profundidade, mínimo 1), convencional, elevada qualidade técnica (+ axonometria),
mão-de-obra pouco especializada (+ sequência e ampliação), industrializada (+ montagem), reabilitação
(+ encontros novo–existente em qualquer fase), concursos, personalizado.

O pormenor-modelo de cada solução é o primeiro da biblioteca cujos encontros a aceitam e cuja condição se cumpre nos
seus dados (`match`). A escala é a do modelo, a mais larga nas fases iniciais. **A escolha do projetista vence**:
retirado da lista fica retirado; reposto entra mesmo que a fase não o peça.

### 4.1 Registo de pormenores (`model/techdoc.register`)

- Número por disciplina: DET-ARQ-001, … (o prefixo vem da disciplina do pormenor-modelo); **um número fica do seu
  pormenor** — correr outra vez não renumera.
- Estado: «conceptual» no estudo prévio e anteprojeto, «gerado» depois. Nunca «aprovado» (§54: esse é do
  projetista).
- Um pormenor cuja construção saiu do modelo fica «desatualizado» (nunca apagado: pode ter sido emitido); se estava
  aprovado, emitido ou revisto, fica marcado «a rever». Volta a «gerado» se a construção voltar.
- Retirado pelo projetista: «arquivado».

---

## 5. Documentos escritos (`documents.py`, `model/techdoc.facts`)

### 5.1 Factos

`facts(doc)` dá chaves planas: `projeto.*` (carimbo), `edificio.uso`, `lote.pdm`, `terreno.area`,
`area.implantacao`, `area.construcao`, `building.*` (pisos e nomes), `rooms.*`, `walls.*` (sistemas, exteriores,
interiores), `roof.*` (plana / inclinada e áreas), `windows.*`, `doors.*`, `structure.*`, escadas e elevadores,
redes (águas, esgotos, eletricidade), acabamentos (`finish.existing`), os pisos com os compartimentos e as regras
verificadas.

### 5.2 Composição

`compose` percorre as 22 secções da memória descritiva (§33) e põe as cláusulas cujas condições se cumprem, com os
campos preenchidos (`conditions.fill` — vírgula decimal, listas com «e»). Regras:

- um campo que o modelo não sabe → «[por definir: requerente]» (assinalado a amarelo no HTML) e contado nos campos
  em falta;
- as secções **só do projetista** (objetivos, organização arquitetónica, estratégias ambientais, considerações
  finais) levam «[A escrever pelo projetista — o programa não escreve argumentos nem intenções em nome do autor.]»;
- uma secção sem nada → «[Sem informação no modelo para esta secção.]»;
- a estrutura sem nada no modelo → remete para o projeto de estruturas; as instalações → para os projetos de
  especialidade;
- os pisos descritos em três níveis: resumida (um parágrafo), convencional (lista), detalhada (tabela).

**Parágrafos do projetista**: acrescentados numa secção («m:<secção>:<n>»), ou por cima de uma cláusula
(«c:<cláusula>»). Trancado, fica sempre, mesmo quando a memória é gerada de novo; por cima de uma cláusula, fica no
lugar dela.

**Memória justificativa**: parâmetros urbanísticos medidos no modelo e as regras do Verificador agrupadas (cumpre /
não cumpre / não medido, com o artigo e o pacote, e as exceções). A justificação das opções é do projetista.

### 5.3 Versões e emissão

Uma versão nova só quando o texto muda (gerar outra vez sem mudanças não cria passo de desfazer). Emitir guarda o
texto como está; uma alteração do modelo depois disso dá uma nova versão — a emitida nunca é alterada e pode ser
exportada tal como foi emitida. Histórico das últimas 20 versões (data e impressão digital dos factos).

### 5.4 Consistência (`audit`, `doc.spec.check`)

Diz, sem corrigir:

- documento desatualizado (os factos do modelo mudaram desde que foi gerado);
- **contradição** num parágrafo do projetista: uma espessura em cm numa frase sobre paredes / alvenaria / blocos /
  tijolo / panos que nenhuma parede do modelo tem (nem inteira nem o núcleo estrutural; tolerância 0,5 cm); um
  sistema que o modelo não tem (cobertura plana / inclinada, elevador, LSF, Wood frame, ETICS);
- campos por definir, secções por escrever;
- pormenores desatualizados, aprovados a rever, sem pormenor-modelo.

`fail_on: "warning"` faz o comando falhar quando há avisos (para usar numa automação de publicação).

### 5.5 Exportação (`writers.py`, `doc.spec.export`)

`.docx` (OOXML mínimo com os estilos Title, Heading1, TableGrid e dois estilos próprios: Manual e Prompt) e `.odt`
(ODF com o `mimetype` primeiro e sem compressão) escritos com `zipfile` — sem bibliotecas novas. HTML e PDF (o PDF
pelo `report_pdf` que já existia, sem as marcas de cor). Pasta de origem «Documentação técnica» ao lado do ficheiro
do projeto; `issued` exporta uma versão emitida.

---

## 6. Comandos e automações

| Comando | Automação (aba Automação) |
|---|---|
| `doc.techdoc.configure` (fase, perfil, nível) | Configurar documentação |
| `doc.details.junctions` (só leitura) | Detetar encontros construtivos |
| `doc.details.analyse` (só leitura) | Analisar necessidades de pormenorização |
| `doc.details.register` | Gerar a lista de pormenores |
| `doc.details.draw` (papel, carimbo) — 0.702 | Desenhar pormenores |
| `doc.details.choose` (elementos, aceite) | Retirar da lista os pormenores da seleção · Repor na lista |
| `doc.details.index` (só leitura) | Gerar índice de pormenores |
| `doc.spec.generate` (memória descritiva / justificativa) | Gerar memória descritiva · Gerar memória justificativa |
| `doc.spec.paragraph` (secção, texto, id, trancado, retirar) | Acrescentar texto do projetista |
| `doc.spec.check` (só leitura) | Verificar consistência documental |
| `doc.spec.issue` | Emitir memória descritiva |
| `doc.spec.export` (formatos, pasta, versão emitida) | — (escreve ficheiros: as automações de origem nunca o fazem, `tests/test_automation_library`). No painel: **Mais ▸ Exportar a memória descritiva…** (a versão emitida, ou a atual, em .docx, .odt e .pdf na pasta escolhida); também pelo MCP e nas automações do arquiteto |

Cada resultado traz `words` (uma frase) e `lines` (o detalhe), que o painel mostra (`ui/automation_panel.py`:
`techdoc_lines`).

---

## 6A. O desenho dos pormenores (0.702, `model/detail_drawings.py`)

Cada pormenor da lista (estados conceptual, gerado, incompleto, em revisão, revisto, aprovado, emitido — não os
desatualizados nem os arquivados) passa a ser uma **vista de pormenor** do projeto (`DetailView`, a mesma das
vistas de pormenor feitas à mão), cuja origem é o próprio registo: `("construction_detail", <assinatura>)`. O
desenho é refeito a partir do modelo sempre que a folha o pede (`drawings.of_view`), por isso segue o modelo.

- **O corte**: o plano vem do pormenor-modelo (`section` horizontal ou vertical) ou, sem ele, do tipo de encontro.
  Horizontal = planta à altura do encontro (ombreira, encontro de paredes, composição da parede); vertical = corte
  perpendicular à parede principal (peitoril, verga, soleira, terreno, laje, cobertura, zona húmida). A composição
  da parede é cortada no troço da parede mais afastado de outras paredes e de vãos. Entram os elementos até 2 m do
  encontro, desenhados com o motor das plantas e cortes (`_draw`, detalhe «fino»), recortados ao retângulo do tipo.
- **As camadas**: cada camada cortada tracejada com a trama do seu material; etiqueta «Material — mm» à direita,
  à altura do que nomeia, com linha de chamada horizontal (nenhuma se cruza). Um vão tem «<sistema> — perfil por
  definir» (o perfil não se inventa); um elemento de um só material, o nome do material.
- **As cotas**: a cadeia das espessuras da parede principal, em cm, do lado onde a parede chega à borda do desenho.
- **As notas** (por baixo): «A especificar (só indicado, não desenhado)» com os componentes do pormenor-modelo que
  o modelo não tem (selagens, pingadeiras, impermeabilizações…), «A decidir» com os dois primeiros requisitos,
  quantos locais representa, «Gerado a partir do modelo — por rever pelo projetista. Não aprovado.» e as unidades.
- **As folhas**: «Pormenores construtivos 01, 02…» (A3 por omissão), cada pormenor na primeira dessas folhas onde
  cabe com os que já lá estão; os que já estão numa folha não se mexem. Um só passo de anular; correr outra vez sem
  mudanças não faz nada. Um pormenor cuja construção saiu do modelo deixa de ter desenho (a vista fica, vazia, até o
  projetista a apagar). Na casa de teste: 12 pormenores em 7 folhas A3, a 1:5 e 1:10.
- **Os componentes em esquema** (0.703, `model/detail_parts.py`): o que o pormenor-modelo acrescenta ao modelo é
  desenhado onde o corte mostra que vai — cordões de selagem nas duas pontas do contacto caixilho–parede, a
  fixação do aro (tracejado), a verga (retângulo tracejado na camada mais grossa, 20 cm), o peitoril exterior
  com pendente (do caixilho para fora, 3 cm além da face), a soleira, o isolamento do topo da laje, a ligação
  parede–pilar ou novo–existente (ziguezague), na cobertura plana o isolamento, a camada de forma, a
  impermeabilização (dobrada na platibanda ou no bordo), o capeamento e o rufo com pingadeira, a caleira do
  beirado, o corte de capilaridade na base da parede, a impermeabilização da zona húmida subida na parede e o
  reforço do canto. Cada um com a etiqueta «… — esquema, por especificar», sem cotas, com espessuras de
  esquema (nunca dadas como medida). O lado de fora vem da planta do edifício (como a deteção de paredes
  exteriores). O que não se consegue pôr (o caixilho do modelo já faz o peitoril, não há caixilho no corte)
  fica escrito nas notas; o que depende do projeto («drenagem periférica, só se prevista») nunca se desenha.
  Notas: «Em esquema, sem medidas (por especificar): …» e «A especificar (só indicado, não desenhado): …».
- **As chamadas** (0.703, `detail_drawings.callouts`): na planta de cada piso, os pormenores cortados na
  horizontal (composição da parede, encontros de paredes, ombreira) em cada um dos seus locais; num corte
  que olha ao longo de uma parede, os pormenores verticais dessa parede onde o corte a atravessa (peitoril e
  verga só quando passa pela janela). Retângulo tracejado e o número do pormenor (007), como as vistas de
  pormenor feitas à mão — na folha e na vista viva; clicar na cabeça abre o pormenor; ocultam-se como elas.
  Duas chamadas no mesmo sítio: a segunda afasta-se.
- **As chamadas nos alçados** (0.704): em cada alçado, só nas fachadas que ele vê (o lado de fora da parede
  virado para quem olha), a verga e o peitoril de cada janela e a soleira de cada porta no sítio do vão, e a
  base da parede, o topo da laje e o bordo, platibanda ou beirado da cobertura uma vez por parede, a meio.
  Os pormenores cortados na horizontal e a zona húmida não se chamam no alçado.
- **O índice dos pormenores como folha** (0.704, `detail_drawings.index_table`, vista de folha
  «detail_index»): «Desenhar pormenores» põe também uma folha «Índice de pormenores construtivos», à frente
  das folhas dos pormenores, com uma tabela — N.º, designação, escala, folha onde está desenhado, número de
  locais, pisos e estado (os desatualizados também, com o estado escrito; arquivados e substituídos não). A
  tabela lê o registo cada vez que a folha se desenha: fica sempre em dia. Nota no fim: o estado é o do
  registo e um pormenor só é aprovado pelo projetista.
- **Pavimentos, revestimentos e tetos falsos** (0.705): o que o AutoFinishing deixou no modelo (revestimentos e
  tetos falsos com o seu carimbo) é lido como `junctions.Finish` e dá três encontros novos (tabela §3.1) com
  três pormenores-modelo: «Pavimento — camadas e remate na parede» (junta periférica em esquema; isolamento a
  sons de percussão só escrito), «Revestimento de parede — remate superior» (remate em esquema; juntas e cantos
  escritos), «Teto falso — encontro com a parede» (suspensão até à laje e perfil perimetral em esquema; alçapão
  só escrito). O corte faz-se no troço livre da parede dentro do compartimento (longe de vãos e de outras
  paredes), o lado do compartimento à parte. A etiqueta de um revestimento dá as suas camadas com espessura
  («Tela impermeabilizante 2 mm + Cola cimentícia 5 mm + Porcelânico 60×30 10 mm»); uma pintura, só o nome.
  Pede-os o projeto de execução (criticidade 3 e 2), não o licenciamento. Numa zona húmida a exposição é
  «húmida»: o mesmo teto falso numa instalação sanitária e numa sala são dois pormenores.
- (0.705) A coluna das etiquetas de cada pormenor tem a largura da etiqueta mais comprida (antes 58 mm fixos: as
  dos esquemas saíam do quadro); o quadro que se guarda na vista é o do desenho.

### 6B. Caderno de encargos (0.706)

Terceiro documento escrito (`documents.DOCUMENTS`, chave `caderno_encargos`), gerado, guardado, verificado,
emitido e exportado pelos mesmos comandos da memória descritiva (`doc.spec.generate`, `doc.spec.paragraph`,
`doc.spec.check`, `doc.spec.issue`, `doc.spec.export`) e pela automação «Gerar caderno de encargos».

- **Secções**: «Disposições gerais» (um parágrafo sobre a origem dos artigos e o lugar do projetista — as
  condições do contrato são dele) e os capítulos 01–21 (`knowledge.CHAPTERS`). Só entra um capítulo com um
  trabalho do modelo ou um parágrafo do projetista (secções `cap01`…`cap21`).
- **Artigos** (`model/techdoc.caderno_facts`): um por especificação da biblioteca que um trabalho do modelo pede —
  as especificações do sistema de cada parede (`SYSTEMS[...].specs`), das coberturas (plana ou inclinada), das
  lajes e pilares (betão armado), de cada janela e porta pelo seu sistema, de cada acabamento que o AutoFinishing
  pôs (`knowledge.finish_spec`: papel, chave e família do acabamento → artigo) e das zonas húmidas. Elementos a
  demolir não entram. Oito especificações novas: pavimento cerâmico, de pedra, de madeira e semelhantes, outros;
  rodapés; revestimento de pedra e de paredes (outros); teto falso.
- **Cada artigo**: subtítulo «06.01 Alvenaria de blocos — ESP-ALV-001» e uma tabela com os 15 campos da
  especificação (o texto da biblioteca; «[por definir]» onde ela não dá nada — sempre os campos de produto),
  a localização no modelo (paredes exteriores/interiores, coberturas, compartimentos, marcas dos vãos), os
  sistemas e acabamentos do modelo, a unidade, a **medição no modelo com o critério** («área das paredes
  (comprimento no eixo × altura), sem descontar os vãos», «área da cobertura em planta», «contados no modelo»,
  «área dos revestimentos colocados», «área dos pavimentos dos compartimentos húmidos»; desde 0.711 também o
  reboco, o betão armado e os rodapés, §6G) — «[por medir]» quando o modelo não a tem —, os **pormenores** da lista que o desenham, com a folha, e os
  **mapas** (mapa de vãos nas Tabelas; mapa de acabamentos nas folhas do AutoFinishing, ou «por gerar»).
- **Ligação aos pormenores** (`knowledge.details_of_spec` + elementos): o pormenor-modelo nomeia a especificação,
  ou não nomeia nenhuma e é da mesma categoria e capítulo, ou é do capítulo do artigo e cortado por um elemento do
  próprio artigo (a soleira de uma porta de madeira entra nas carpintarias).
- **Desatualizado**: a impressão digital do caderno junta as medições, os locais, os pormenores e os mapas de cada
  artigo — uma janela a menos torna-o desatualizado na verificação.
- **Ficheiros**: os artigos são títulos de nível 2 no .docx e no .odt (navegáveis); no HTML e no PDF, `<h3>` e
  os «por definir» e «por medir» realçados também nas tabelas. Mais ▸ «Exportar o caderno de encargos…» no
  painel da Automação.

### 6C. Referências cruzadas pormenor ↔ caderno de encargos (0.707)

- `model/techdoc.articles_of_details(doc)`: {número do pormenor: [(artigo, código, nome)]} — os artigos que
  listam o pormenor, numerados como o caderno os numera (por capítulo, pela ordem); guardado até o modelo mudar.
- **Nas notas de cada pormenor** (`detail_drawings.articles_note`, antes de «Representa N locais»): «Caderno de
  encargos: art. 13.01 Caixilharia exterior.» quando o caderno já foi gerado; antes, «Especificação: ESP-CAI-001
  Caixilharia exterior (caderno de encargos por gerar).» — os códigos da biblioteca não mudam. No máximo três
  artigos, depois «…». Um pormenor que nenhum artigo lista não diz nada (nada é afirmado).
- **No índice dos pormenores** (folha e `doc.details.index`): coluna «Caderno» com «art. 11.01, 13.01» (ou os
  códigos antes do caderno; «—» quando nenhum); no comando, `articles` com número, código e nome.
- O outro sentido já estava no caderno (0.706): cada artigo lista os pormenores, com a folha.

### 6D. Escadas, guardas e rampas como pormenores (0.708)

- **Lidas do modelo** (`model/techdoc._stairs / _ramps / _railings`): as escadas que o programa faz (de laje e
  metálicas sobre vigas), com o pé e o sentido do primeiro lanço tirados da colocação e do traçado da própria
  escada, o espelho, o cobertor, a espessura e o material; as rampas (inclinação, largura, espessura, material);
  as guardas (traçado, altura, tipo, enchimento, materiais das partes).
- **Três encontros novos** (`core/techdoc/junctions`): `stair_flight` (importante) — corte vertical pelo eixo do
  primeiro lanço, com a laje onde arranca; `railing` (crítico: quedas) — corte transversal ao troço mais comprido
  da guarda, com o suporte («laje», «escada» ou «rampa» — uma guarda inclinada sobre uma escada é da escada);
  `ramp` (importante) — corte pelo eixo, com a laje onde arranca. Exterior quando fora da planta do edifício
  desse piso (`exposure_at`, a mesma planta que marca as paredes exteriores). Iguais (o mesmo espelho, cobertor,
  espessura e material; o mesmo tipo, altura e suporte; a mesma inclinação) são um só pormenor.
- **Pormenores-modelo** `escada` (DET-ARQ-ESC, 1:20), `guarda` (DET-ARQ-GUA, 1:10) e `rampa` (DET-ARQ-RAM,
  1:20). Em esquema: o revestimento dos degraus por cima dos cobertores e à frente dos espelhos, o arranque na
  laje (ziguezague onde se tocam), a fixação da guarda (chapa sobre o suporte, por baixo da guarda, e dois
  chumbadores a tracejado), o revestimento antiderrapante e o remate no arranque da rampa. Só escritos: o
  focinho, o remate da base da guarda, a drenagem no pé da rampa (só exterior e se prevista).
- **As medidas do modelo no desenho** (`detail_drawings._place_facts`): espelho e cobertor do primeiro degrau,
  altura da guarda sobre o seu traçado, «Inclinação 6,0 % (do modelo)» na rampa — lidas, nunca escolhidas; os
  esquemas continuam sem medidas.
- **No caderno de encargos**: «Escadas» (ESP-ESC-001, cap. 05, contadas), «Guardas e corrimãos» (ESP-GUA-001,
  cap. 12, comprimento em planta pelo traçado) e «Rampas» (ESP-RAM-001, cap. 05, comprimento × largura), cada um
  com os seus pormenores; sem mapas (nenhum mapa do projeto os lista).
- Corrigido no recorte de todos os desenhos (`drawing2d.clip_ring_to_rect`): uma peça fora do retângulo que só
  lhe tocava a borda deixava uma linha nessa borda.

### 6E. Mapa de vãos ligado (0.709)

- **Numa folha própria**: «Desenhar pormenores» põe o mapa de vãos do programa (`model/openings_map.py`, a
  1:50) numa folha «Mapa de vãos» a seguir às dos pormenores, uma vez, quando o projeto tem portas ou janelas e
  nenhuma folha o mostra (`detail_drawings._openings_unmapped`; outro nome se já houver uma folha com esse).
- **Ligado**: por baixo de cada tipo, «Pormenores: DET-ARQ-002, …» — os pormenores do registo cortados pelas
  suas portas ou janelas (o vão é o primeiro elemento do encontro: ombreira, peitoril, verga, soleira; no
  máximo quatro, depois «…») — e «Caderno: art. 13.01», os artigos que as especificam («Especificação:
  ESP-CAI-001» antes de o caderno ser gerado). `techdoc.links_of_elements(doc)` dá {elemento: pormenores e
  artigos}, guardado até o modelo mudar; vazio sem registo — o mapa fica como era.
- **No caderno de encargos**: os artigos dos capítulos 11–13 passam a dizer «Mapa de vãos (folha «Mapa de
  vãos»)»; antes de o mapa estar numa folha, «Mapa de vãos (Tabelas)» como até aqui. Pôr o mapa na folha
  deixa o caderno desatualizado (a referência mudou).

### 6F. Referências cruzadas pormenor ↔ memória descritiva (0.710)

- Cada categoria de pormenores tem a secção da memória que descreve o que eles desenham
  (`knowledge.MEMORIA_OF_CATEGORY`, `memoria_section`): alvenarias, fachadas e isolamentos → «Paredes
  exteriores e interiores»; coberturas → «Coberturas»; pavimentos → «Pavimentos»; revestimentos, tetos falsos e
  impermeabilizações → «Revestimentos»; portas e janelas, carpintarias e serralharias → «Portas e janelas»;
  estruturas e fundações → «Solução estrutural»; escadas, rampas e guardas → «Circulação e acessibilidade»;
  instalações → «Instalações técnicas»; exteriores e piscinas → «Espaços exteriores».
- **Na memória** (`techdoc.memoria_facts`, `documents.compose`): no fim das cláusulas de cada uma dessas
  secções, «Pormenores construtivos (ver as folhas dos pormenores):» e a lista «DET-ARQ-004 Janela — corte pelo
  peitoril (folha «Pormenores construtivos 04»)». Só com a lista de pormenores; a lista conta na impressão
  digital — um pormenor a mais ou a menos, ou posto numa folha, deixa a memória desatualizada.
- **Nas notas de cada pormenor** (`detail_drawings.memoria_note`, linha a seguir à do caderno): «Memória
  descritiva: secção 17. Portas e janelas.», com «(memória por gerar)» enquanto não houver memória.

### 6G. As quantidades que faltavam no caderno (0.711)

- **Reboco** (`techdoc._plastered_sides`): cada face da parede cuja camada exterior ou interior é de reboco ou
  estuque (categoria «plaster») conta comprimento no eixo × altura; sem descontar os vãos (dito). Uma parede
  com as camadas lidas e as faces nuas não entra no artigo; uma sem camadas lidas fica «sem medição lida».
- **Betão armado** (m³): lajes e lajes de cobertura — área em planta pelo contorno × espessura das camadas de
  betão (`_concrete`: sem camadas lidas, a espessura toda; com camadas e nenhuma de betão, «sem medição
  lida»), sem descontar aberturas; pilares — área da própria secção (redonda, em L, em T: `ifc.edit.profile_size`)
  × altura; paredes de betão — comprimento × altura × espessura do betão. Um pilar de aço ou madeira deixou de
  entrar no betão armado.
- **Rodapés** (m, `_skirting_length`): o comprimento dos rodapés que o AutoFinishing colocou — área da face ÷
  altura do rodapé, como as quantidades dos acabamentos o medem.
- Cada medição diz o critério na linha «Medição no modelo»; mudar uma quantidade deixa o caderno desatualizado.
  O reboco das camadas da parede e um «reboco pintado» colocado pelo AutoFinishing aparecem em linhas
  separadas do mesmo artigo (o projetista decide se é o mesmo trabalho).

### 6H. Patamar e chegada da escada (0.712)

- A leitura da escada guarda todos os lanços e patamares em coordenadas do mundo (`jn.Stair.flights`,
  `landings`, de `core/stairs.layout`); uma escada metálica tem um lanço; a de caracol nenhum (sem pormenores
  novos).
- **Patamar** (`stair_landing`, escadas, criticidade 2): corte pelo eixo do primeiro lanço no seu último
  espelho, o patamar com a profundidade do modelo (`width`, cm — uma medida, fora da assinatura). Pormenor-
  -modelo «Escada — chegada ao patamar» (DET-ARQ-ESC-PT): os últimos degraus, o patamar e a laje (uma só,
  como o programa a faz); revestimento dos degraus e do patamar em esquema; focinho só escrito.
- **Chegada** (`stair_arrival`, escadas, 2): o último espelho do último lanço e a laje do piso cujo topo está
  à cota de chegada, procurada 15 cm e 40 cm à frente (o apoio da escada é de 10 cm, `stairs.BEARING`); sem
  laje, sem pormenor. «Escada — chegada ao piso» (DET-ARQ-ESC-CH): revestimento dos degraus e apoio na laje em
  esquema; remate com o pavimento só escrito.
- No desenho: espelho e cobertor do modelo (a cota do espelho no ar sobre o último cobertor), a profundidade
  do patamar; ambos ligados ao artigo «Escadas» do caderno e à secção 10 da memória.
- `drawing2d.clip_ring_to_rect` tira os picos que o recorte deixava num contorno côncavo que sai e volta a
  entrar pelo canto (uma linha curta por baixo da laje da escada, a mais do preenchimento).

---

## 7. Estado por fase do pedido

| Fase do pedido | Feito (0.701–0.702) | Por fazer |
|---|---|---|
| **1 Infraestrutura de conhecimento** | sistemas, regras de aplicação (condições), reconhecimento de encontros, pormenores-modelo paramétricos (dados), especificações associadas, ficheiro do arquiteto | biblioteca de materiais própria (usa-se o catálogo existente); editor visual da biblioteca |
| **2 Pormenorização arquitetónica** | lista, registo, índice e estados dos pormenores de paredes, janelas, portas, coberturas, zonas húmidas; **o desenho de cada pormenor** cortado do modelo (camadas com tramas, etiquetas, cadeia de espessuras, notas, folhas próprias — 0.702); componentes em esquema e chamadas nas plantas e cortes (0.703); chamadas nos alçados e índice como folha (0.704); pavimentos, revestimentos e tetos falsos (0.705); escadas, guardas e rampas (0.708); patamar e chegada da escada (0.712) | caixilharia interior como pormenor; escada de caracol; chamadas dos pormenores verticais de escadas, guardas e rampas; base de duche e drenagem do caixilho em esquema |
| **3 Documentação escrita** | memória descritiva e justificativa, campos dinâmicos, parágrafos do projetista, versões, emissão, DOCX/ODT/HTML/PDF; caderno de encargos com especificações por artigo, medições do modelo, pormenores e mapas ligados (0.706); reboco, betão e rodapés medidos (0.711) | vigas e sapatas (o modelo não as lê ainda na documentação); editor de documentos na janela |
| **4 Coordenação documental** | auditoria (desatualizado, contradições, em falta), atualização incremental das versões, controlo de versões, pormenores desatualizados | referências cruzadas pormenor ↔ planta (chamadas, 0.703–0.704), pormenor ↔ caderno de encargos (0.707), mapa de vãos (0.709) e pormenor ↔ memória descritiva (0.710) feitas; ligação ao AutoDimension / AutoAnnotation / AutoLayout |
| **5 Pormenorização especializada** | — (encontros novo–existente e LSF / Wood frame reconhecidos) | estrutura, instalações, fachadas especiais, industrializados, piscinas, reabilitação, sequências |
| **6 Gestão avançada** | — | planos de qualidade, manuais de manutenção, documentação de obra, bibliotecas comerciais, alternativas, fluxos completos, IA opcional |

### 7.1 Limitações conhecidas

- O texto de origem das cláusulas e dos pormenores-modelo é genérico, por rever; os desempenhos e referências ficam
  por preencher pelo projetista.
- A contradição de espessura só lê frases com uma das palavras de parede e números seguidos de «cm».
- Uma laje só é cobertura quando é IfcRoof ou IfcSlab do tipo ROOF; uma cobertura inclinada é a de forma diferente
  de «flat».
- A deteção de exterior precisa de um piso fechado (paredes ou compartimentos); um piso só com paredes soltas fica
  com a propriedade do IFC.
- A memória justificativa só tem as regras dos pacotes ativos do Verificador; sem pacotes fica com a secção vazia.
- (0.706) As áreas das paredes do caderno são brutas (eixo × altura, vãos não descontados) e dizem-no; (0.711) o reboco
  (por face), o betão (lajes, pilares, paredes) e os rodapés também; as vigas e as sapatas não. Um parágrafo do projetista não substitui um artigo (só se
  acrescenta ao capítulo). (0.709) O mapa de vãos vai para uma folha com «Desenhar pormenores»; sem pormenores
  na lista não é posto.
- (0.708) Só as escadas, rampas e guardas feitas pelo programa são lidas (as de outros programas não têm os
  parâmetros). A escada é cortada pelo primeiro lanço; a guarda pelo seu troço mais comprido, entre prumos se
  calhar (a fixação é um esquema). Os pormenores verticais destas não têm chamada nas plantas nem nos cortes.

---

## 8. Testes

- `tests/test_techdoc_core.py` (25): condições e campos sem código; sistemas reconhecidos pelas camadas; nada da
  biblioteca dado como validado; cada encontro com o seu pormenor-modelo; ficheiro do arquiteto validado; encontros
  de uma caixa de paredes (L, T, pavimento, terreno), janela, porta, pilar, platibanda, beirado, bordo, zona húmida,
  duche, novo–existente; exterior pela geometria; soluções típicas por pisos e variantes; o que cada fase pede e a
  escolha do projetista; memória composta por condições, parágrafo trancado, três níveis dos pisos, contradição de
  espessura e de sistema, desatualizado, comparação de versões, `.docx` e `.odt` válidos.
- `tests/test_techdoc_doc.py` (9): uma casa real (parede dupla, parede de blocos, janela, porta, laje, cobertura
  plana, instalação sanitária e sala) — encontros, fase e perfil, registo com números que ficam e sem passo de
  desfazer na repetição, desatualizados ao mudar o tipo de uma parede, retirar e repor, memória gerada, parágrafo
  trancado e contradição, emissão que fica, um passo de desfazer, exportação, as 14 automações validadas e corridas (13 até 0.705).
- `tests/test_detail_drawings.py` (7, 0.702): todos os pormenores da lista desenhados e postos em folhas (várias por
  folha); cada tipo cortado com camadas e etiquetas; o peitoril com o XPS, o caixilho «perfil por definir», a cadeia
  1,5/11/4/15/2 e as notas; repetir sem passo de desfazer, anular e refazer; sem lista, dito; construção que saiu do
  modelo sem desenho; nomes e chaves da janela verdadeira; como automação.
- `tests/test_techdoc_book.py` (11, 0.706): artigo de cada acabamento; que pormenores desenham um trabalho; nada
  de produto dado pela biblioteca; na casa acabada: capítulos só com trabalhos e por ordem, artigos numerados,
  campos de produto «por definir», medições e critério (paredes, janelas, cobertura; reboco e betão «por
  medir»), pormenores e mapas ligados (a soleira na porta de madeira), títulos de nível 2 nos ficheiros;
  parágrafo do projetista num capítulo e nas disposições gerais, uma janela a menos — desatualizado e sem
  artigo; como automação; comparação de versões vê um artigo mudado.
- `tests/test_techdoc_book.py` (+2, 0.707): a nota do pormenor e a coluna do índice antes do caderno (códigos) e
  depois (artigos), «—» e nenhuma nota quando nenhum artigo lista o pormenor, `doc.details.index` com os artigos;
  os números são os mesmos do caderno.
- `tests/test_techdoc_landings.py` (8, 0.712): patamar e chegada encontrados (onde, a direção, a profundidade,
  dois iguais = um pormenor, a laje de chegada, nenhum na escada reta nem sem laje); a biblioteca (códigos
  únicos); recorte sem picos; numa casa: lanços e patamar lidos, os modelos na lista, desenhados com 100 /
  17,4 / 28 e os esquemas, no artigo «Escadas».
- `tests/test_techdoc_quantities.py` (7, 0.711): o betão de um elemento pelas camadas; as faces rebocadas; o
  betão das lajes, do pilar redondo (π r² × altura) e da parede de betão, sem o pilar de aço; o reboco das duas
  faces e não na parede de betão; os rodapés pelo seu comprimento; nada «por medir» na casa; desatualizado com
  um pilar a mais.
- `tests/test_techdoc_memoria.py` (4, 0.710): todas as categorias e modelos com secção; sem lista nada; nos
  dois sentidos (a lista na secção 17 com a folha, as paredes na 13, a nota antes e depois da memória, sem
  avisos, os quadros não mudam); desatualizada ao gerar a lista e ao desenhar.
- `tests/test_techdoc_maps.py` (4, 0.709): sem registo o mapa não diz nada; a folha depois dos pormenores, a
  1:50, uma só vez; por baixo da janela o peitoril e o código ESP-CAI-001, depois do caderno o número do
  artigo; a porta com a soleira; os artigos da caixilharia com a folha; «(Tabelas)» antes; nome livre.
- `tests/test_techdoc_stairs.py` (7, 0.708): encontros de escadas (iguais agrupadas, com a laje), rampa exterior
  com a inclinação, guarda na laje e na escada; recorte sem linha na borda; biblioteca; na casa com escada,
  rampa e duas guardas: lidas do modelo, na lista com os seus modelos e escalas, desenhadas com espelho 17,5 e
  cobertor 28, altura 100 e inclinação 6,0 %, esquemas e notas; no caderno com as medições e os pormenores.
- `tests/test_detail_drawings.py` (+5, 0.705): suspensão até à laje e perfil perimetral do lado do compartimento,
  remate por cima do revestimento (corte à mão); na casa acabada: pavimentos por compartimento (húmido e
  interior, com e sem rodapé), só o azulejo como revestimento, dois tetos falsos, nada disto no licenciamento;
  esquemas e camadas nas etiquetas, nenhuma «0 mm»; o corte da instalação sanitária fora da janela; nenhuma
  etiqueta fora do quadro.
- `tests/test_detail_drawings.py` (+2, 0.704): chamadas no alçado Sul (verga e peitoril na mesma vertical, base
  da parede uma só vez, nada horizontal) e nenhuma da janela no Norte; o índice numa folha só, antes da
  «Pormenores construtivos 01», uma linha por pormenor com a sua folha.
- `tests/test_detail_drawings.py` (+5, 0.703): componentes em esquema por tipo, etiquetas «esquema», nenhuma cota
  dada a um esquema, notas «Em esquema» / «A especificar», o peitoril do lado de fora, a selagem da porta escrita
  na mesma linha; chamadas na planta (cantos, ombreira, composição — nenhum vertical) e num corte pela janela
  (peitoril, verga, terreno, bordo da cobertura; cabeças sem sobreposição); `detail_parts` num corte feito à
  mão (peitoril de cada lado, platibanda empilhada, nada fora do recorte, nada a pôr).
- `tests/test_automation_panel.py` (+2): Mais ▸ Exportar a memória descritiva… escreve .docx, .odt e .pdf; Desenhar
  pormenores pelo painel (antes da lista, dito; depois, folhas e nomes DET-ARQ).

### 8.1 Limitações do desenho (0.702)

- Desenha o que o modelo tem: a soleira da casa de teste mostra a laje a acabar antes da fachada, porque é assim
  que está modelada; um caixilho é a sua forma simplificada do catálogo.
- O desenho é sempre refeito do modelo: ainda não há desenho à mão por cima que acompanhe as mudanças do modelo.
- As etiquetas de uma camada sem altura livre levam linha de chamada inclinada.
- (0.705) O AutoFinishing assenta o revestimento dentro da espessura do reboco da parede (é a geometria do
  modelo): no pormenor o azulejo aparece sobre a face da parede, não por fora dela.
- (0.703) Os esquemas têm espessuras de desenho fixas (selagem 12 mm, peitoril 3 cm, isolamento 8 cm…): servem
  para mostrar a posição, não são medidas; o caixilho da casa de teste tem a aba para o lado de dentro (é a
  geometria do catálogo), por isso o peitoril em esquema fica à parte dela.
