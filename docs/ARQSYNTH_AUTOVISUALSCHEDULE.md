# ArqSynth Automation Engine — AutoVisualSchedule

Pedido do dono a 2026-12-14: «ARQSYNTH AUTOMATION ENGINE — AUTOVISUALSCHEDULE — Mapas Visuais e Informativos de
Componentes» (29 secções; resumo em `ARQSYNTH_AUTOVISUALSCHEDULE_PEDIDO.md`). Primeira versão: **0.713.0**
(2026-12-14) — Fase 1 inteira e o caso completo das **bancadas das instalações sanitárias** (pedido §29), com o motor
universal por baixo.

Estados: **Planeada** · **Implementada** (existe e corre) · **Testada** (testes automáticos a passar) ·
**Limitação conhecida** · **Por confirmar** (decisão do dono).

Princípio do pedido: *qualquer elemento modelado deve poder transformar-se automaticamente num documento visual,
informativo, técnico e quantificável, adequado a quem precisa dessa informação.*

---

## 1. Regras do pedido que mandam no desenho

- determinístico e local; nenhuma IA nesta versão (a IA do §25 é a Fase 7);
- **nada se inventa** (§6, §10, §11): cada valor diz de onde veio — *modelo*, *calculado*, *introduzido*,
  *documentação técnica* ou *não disponível* — e o que falta fica «[por definir]»;
- um motor universal, perfis por categoria (§4) — não há código por categoria;
- medidas reais no referencial próprio do elemento, não a caixa global (§7);
- uma ficha de dimensões gerais não é um desenho de fabrico (§16): o nível 4 diz o que falta antes de se dar como
  pronto;
- reexecutar não duplica; códigos preservados; notas manuais preservadas; uma ficha emitida nunca muda em
  silêncio (§13, §20);
- não duplicar motores (§2): as vistas são o desenho de sempre (`drawings._draw`), as cotas as de sempre
  (`Drawing.dims` + `core/dim_layout`), as folhas as de sempre (`model/sheets.py`), o PDF o de sempre (`ui/pdf.py`).

---

## 2. Arquitetura

| Peça | Ficheiro | O que faz |
|---|---|---|
| Categorias e perfis | `core/visual/categories.py` | 21 categorias do §4 como dados: classes IFC, carimbo «Elemento», tipo predefinido, palavras; prefixo do código (BC, ARM, P, J, SAN, EQ, GD, CR, MOB, EST…); cotas do perfil; se esquerda/direita contam para o fabrico; vistas |
| Motor de análise dimensional | `core/visual/geometry.py` | planta do elemento (união dos triângulos que olham para cima: os recortes ficam furos), referencial próprio (a colocação do elemento quando a tem; senão o menor retângulo à volta da planta), frente (a colocação; senão o lado comprido junto à parede), comprimento × profundidade × altura, forma (retangular / L / poligonal / curva), recortes, área, volume (só sólidos fechados) |
| Assinaturas e agrupamento | `core/visual/signature.py` | planta no referencial próprio em múltiplos da tolerância (5 mm), igual para a peça rodada, diferente para a espelhada; grupos; relações (espelhada de, mesmo tipo com outras medidas, igual noutro material) |
| Numeração | `core/visual/codes.py` | BC-001…; um grupo fica com o código que a maioria das suas peças tinha; um grupo dividido: o maior fica com ele; novos números depois do mais alto; um código dado uma vez nunca é dado a outro (`reserved`) |
| Valores, níveis, verificação | `core/visual/fields.py` | `Value(valor, origem, unidade)`; campos por nível (§16); o que falta para fabrico; verificação (§26) em erros, avisos, recomendações, informações; observações automáticas só quando são verdade |
| Textos | `core/visual/texts.py` | juntos aos da Automação |
| Leitura do modelo, mapas, desenhos | `model/visual_schedule.py` | ler um elemento (`read`), escolher (`find`), agrupar e codificar (`build`), fazer/atualizar as folhas (`make`), as vistas, as tabelas, desatualizadas, comparar, emitir, valores à mão, frente, onde está, páginas sem a janela, exportar |
| Comandos | `model/visual_commands.py` | `doc.visual.*` (§5 abaixo) |

O núcleo (`core/visual`) não conhece o modelo nem o Qt: testa-se com malhas feitas no teste
(`tests/test_visual_core.py`). O lado do projeto testa-se num projeto com seis compartimentos
(`tests/visual_scene.py`, `tests/test_visual_doc.py`).

### 2.1 O que se reutiliza (não se fez de novo)

- a geometria de cada elemento: `doc.get(guid).mesh` (triângulos no mundo), `doc.ifc.placement` (a sua colocação);
- compartimentos e usos: `doc.ifc.spaces()`, `program_rules.room_uses` (o uso do programa, senão o do Verificador:
  «sanitario», «cozinha»…);
- materiais: `doc.ifc.material_names`; densidade do catálogo (`catalog.material_by_name(...).density`) para o peso;
- fabricante e referência: `Pset_ManufacturerTypeInformation` / `Pset_ManufacturerOccurrence` do IFC;
- bancadas do programa: `ifc.worktop_shape` (as peças de uma bancada em L), o parâmetro «Espessura»;
- vistas: `drawings._draw` (linhas vistas, linhas ocultas tiradas) só com o elemento, num plano à frente dele —
  como a vista 3D numa folha (`view3d_drawing`); planta de localização: `drawings.plan` + `drawings.crop`;
- cotas: `rebar_drawings._dim` → `Drawing.dims` (o motor de aparência das cotas desenha-as na folha);
- imagem sombreada: `ui/component_thumbs.render_image` (o desenho das miniaturas da Biblioteca, agora numa QImage
  que uma tarefa de fundo pode fazer, com a direção de vista dada);
- folhas, paginação, carimbo, revisões: `model/sheets.py`; PDF e PNG: `ui/pdf.write_sheets` / `write_images`;
- estado guardado: JSON no IfcBuilding (`ArqSynth_Parametros` «MapasVisuais») dentro de um `IfcCommand` — um
  passo de desfazer, como AutoDetails.

### 2.2 Alterações a código que já existia

- `model/sheets.py`: (1) `layout` ganhou a composição em coluna para as fichas (`_column_layout`: a tabela à
  direita, as vistas à esquerda à maior escala de 1:1 a 1:1000 em que cabem); (2) **defeito antigo corrigido**: ao
  reabrir um projeto, as vistas «finish_map» (mapa de acabamentos, 0.690), «detail_index» (índice de pormenores,
  0.704) e «finish_room:…» (tabela de acabamentos do compartimento, 0.699) desapareciam das folhas — `from_dict`
  só aceitava os tipos de `KINDS`. Agora fazem parte de `KINDS` / `KIND_PREFIXES`;
- `model/drawings.of_view`: os três tipos novos de vista;
- `ui/component_thumbs.py`: `render_image` (a `render` de sempre passa por ela, igual ao que era);
- `ui/main_window.py`: «Gerar ficha visual» no menu do botão direito com elementos selecionados
  (`MainWindow.visual_card`); o nome das vistas novas nas folhas (`view_label`);
- `ui/automation_panel.py`: «Mais ▸ Exportar mapas visuais…» (`export_visual`); os resultados `doc.visual.*` com as
  suas linhas;
- `core/automation/flow.py`: categoria «visual»; `core/automation/native.py`: 13 automações de origem;
  `model/commands.py`: carrega `visual_commands`.

---

## 3. Interface (pedido §3)

Grupo **«AutoVisualSchedule — Mapas visuais»** na aba Automação (ícone da Automação na barra da esquerda):

| Comando do pedido | Automação de origem | Estado |
|---|---|---|
| (caso §29) | Mapa de bancadas das instalações sanitárias | **Testada** |
| Gerar mapa visual | Gerar mapa visual (componentes à escolha, onde) | **Testada** |
| Gerar ficha individual | Gerar ficha individual (seleção) — e **botão direito ▸ Gerar ficha visual** | **Testada** (comando); menu na janela por verificar na janela real |
| Gerar catálogo de componentes | Gerar catálogo de componentes (nível 1) | **Implementada** |
| Gerar mapa para fornecedor | Gerar mapa para fornecedor (nível 2, sem dados do cliente) | **Implementada** |
| Gerar consulta de preços | Gerar consulta de preços (nível 2 + colunas em branco) | **Testada** |
| Gerar mapa de instalação | Gerar mapa de instalação (nível 3) | **Implementada** |
| Gerar mapa de fabrico | Gerar mapa de fabrico (nível 4, diz o que falta) | **Implementada** |
| Agrupar componentes semelhantes | Agrupar componentes semelhantes (só diz) | **Testada** |
| Comparar componentes | Comparar componentes | **Testada** |
| Atualizar mapas | Atualizar mapas | **Testada** |
| Verificar | Verificar mapas visuais | **Testada** |
| (emitir — §20) | Emitir mapas visuais | **Testada** |
| Exportar mapas visuais | Mais ▸ Exportar mapas visuais… (escreve ficheiros: não é automação de origem) | **Testada** (comando) |
| Gerar vistas explodidas | — | **Planeada** (Fase 5) |
| Configurar modelos de documentos | — | **Planeada** (Fase 3, editor) |

Não há botões sem função: os dois comandos planeados não aparecem.

---

## 4. Como funciona

### 4.1 Escolher (§5)

`find(doc, query)`: `category`, `uses` (usos dos compartimentos: «sanitario»…), `exclude_uses`, `storeys`,
`rooms`, `elements`, `words` (no nome ou no tipo), `material`, `classes`. Os filtros combinam-se. «Encontrar
componentes» (`doc.visual.find`) mostra o que seria levado antes de fazer o documento.

Ficam sempre de fora: paredes, lajes, coberturas, compartimentos, aberturas, terreno, armaduras, tubagens.

O compartimento de uma peça: o que tem mais da sua planta (pelo menos 30 %), no seu piso; senão o que contém o
meio dela.

### 4.2 Medir (§7)

- **Referencial**: a colocação do elemento quando diz para onde está virado (um móvel, uma louça: X ao longo da
  largura, Y para fora da parede) e concorda com a planta; senão o menor retângulo à volta da planta (uma bancada do
  programa tem a colocação nos eixos do projeto, mesmo rodada).
- **Frente**: a do elemento; senão, o lado comprido mais perto das paredes do compartimento é a traseira. O
  arquiteto pode escolher outra face (`doc.visual.set` com `element` + `front`, em quartos de volta).
- **Dimensões**: comprimento (x), profundidade (y), altura (z); espessura (bancada: o parâmetro «Espessura» do
  modelo; vidros, espelhos, painéis, revestimentos: a altura); recortes (furos da planta, com largura,
  profundidade e posição); peças (uma bancada em L do programa: as suas peças); altura de instalação (bancada: o
  tampo acima do pavimento acabado do piso; o resto: a base); área em planta; volume (só sólidos fechados); peso
  (volume × densidade do material no catálogo — dito «calculado»).
- **Não medido** (dito «não disponível», nunca adivinhado): dimensões interiores, de componentes e de fabrico de
  peças modeladas como um volume único; bordos; tolerâncias; fixações.

### 4.3 Agrupar e numerar (§12, §13)

Assinatura = categoria + altura + material + número de partes + planta no referencial próprio (contorno e
recortes) em múltiplos de 5 mm, a menor das quatro rotações. Rodada 90° ou 180° = a mesma; espelhada = outra
(assinalada «espelhada de BC-00x»). Tolerância por mapa (`tolerance`). Uma ficha por modelo igual, ou uma por
elemento (`by_instance`).

Códigos: prefixo da categoria (com o piso ou o bloco à frente, se o mapa pedir — `prefix_scope`), três dígitos.
Guardados por elemento no estado; correr outra vez não renumera.

### 4.4 Desenhar (§8, §9, §10, §14)

Cada ficha é uma folha com vistas de tipos próprios, feitas de novo do modelo cada vez que se mostram:

| Vista (`visual_view`, ref «mapa\|código\|vista») | O quê |
|---|---|
| `image` | imagem sombreada (cor do material, luz), de frente, da direita e de cima; um ficheiro PNG guardado por forma |
| `iso` | perspetiva axonométrica em linhas, linhas ocultas tiradas (nível 4) |
| `plan` | planta, frente em baixo, no referencial da peça (uma peça rodada aparece direita); cotas: total, cadeia dos cantos (pernas de um L) e dos recortes |
| `front` | alçado frontal; cotas: espessura, comprimento, linha do pavimento acabado e altura de instalação |
| `side` | alçado lateral (nível 4) |
| `location` | planta do piso cortada aos compartimentos das peças, as peças pintadas e com o código; escala própria 1:50 / 1:100 / 1:200 |

`visual_card` (ref «mapa\|código»): a tabela da ficha — campo, valor, origem — e as observações.
`visual_summary` (ref «mapa\|página»): o mapa coletivo, 24 linhas por folha.

Composição da ficha: tabela numa coluna à direita; vistas à esquerda à maior escala em que cabem (1:20 para uma
bancada em A3).

### 4.5 Níveis (§16)

| Nível | Para | Vistas | Campos |
|---|---|---|---|
| 1 Visual | cliente | imagem, planta | código, descrição, dimensões, material, quantidade, observações |
| 2 Informativo | fornecedor | + alçado | + categoria, tipo, espessura, acabamento, cor, unidade, localização, fabricante, referência, preço |
| 3 Técnico | empreiteiro, instalador | + localização | + forma, recortes, peças, altura de instalação, área, volume, peso |
| 4 Fabrico | produção | perspetiva, planta, alçados, localização | + bordos, tolerâncias, fixações; «não está pronto para fabrico» enquanto acabamento, bordos, tolerâncias e fixações não estiverem definidos |

Finalidades (`purpose`): `client`/`catalogue` → 1, `supplier`/`quote` → 2, `technical`/`installation` → 3,
`fabrication` → 4. A consulta de preços (§19) acrescenta ao mapa as colunas em branco «Prazo pretendido»,
«Observações», «Preço unitário», «Preço total», «Proposta alternativa»; as cópias para fornecedor e consulta saem
sem o dono de obra nem o local no carimbo.

### 4.6 Observações automáticas (§26)

Só as que são verdade: «Confirmar dimensões em obra antes do fabrico» (nível ≥ 2); «Material sujeito a aprovação»
(material do modelo, não escolhido à mão); «Informação preliminar» (mapa não emitido); «Pormenores construtivos
por definir» (nível ≥ 3 com informação de fabrico em falta); «Documento destinado exclusivamente a consulta de
preços» (consulta); «Não é um desenho de fabrico» (nível < 4). Configuráveis (`state.notes`).

### 4.7 Associação, atualização, emissão, comparação (§20, §21)

- O mapa guarda a sua definição; «Atualizar mapas» refaz tudo a partir dela: folhas existentes acertadas (não
  duplicadas), a de um grupo que deixou de existir tirada — **a não ser que o mapa tenha sido emitido**: aí fica,
  dita na lista.
- Valores à mão (`doc.visual.set`: descrição, acabamento, cor, fabricante, referência, preço, bordos, tolerâncias,
  fixações, observações, material) guardados por código: sobrevivem a qualquer atualização.
- «Emitir» guarda uma revisão (01, 02…) com a impressão digital de cada grupo e escreve-a nas folhas; nunca muda.
- Desatualizada = impressão digital agora ≠ a da última emissão (ou da última atualização).
- «Comparar» diz, por código, novo / já não existe / alterado (dimensões, recortes, material, quantidade,
  localização, elementos, geometria, valores introduzidos) e se precisa de nova consulta de preços ou de revisão de
  fabrico.

### 4.8 Exportar (§22)

`doc.visual.export` (Mais ▸ Exportar mapas visuais…): `MAPA_BANCADAS[_REV01].pdf` (todas as folhas), uma ficha por
ficheiro (`BC-001_CASA_DE_BANHO.pdf` — o compartimento quando todas as peças estão num com o mesmo nome),
`…xlsx`, `…csv`. Prefixo pelo fim: MAPA, CONSULTA, CATALOGO, FABRICO, INSTALACAO, FORNECEDOR. PNG/SVG/DXF de uma
folha: pela exportação de folhas que já existia.

### 4.9 Armários (0.714)

Um móvel feito pelo programa (`Elemento` «cabinet») é lido pelos seus parâmetros (`ifc.cabinet_params`), não
adivinhado da geometria — origem **modelo**:

- descrição = o módulo (Móvel inferior / superior / Coluna / Roupeiro) e a primeira parte da composição;
- composição = portas, portas de correr, gavetas, gavetas interiores, prateleiras, divisórias, varões, puxador —
  contados no próprio arranjo do móvel (`core/cabinets.layout`, o mesmo da lista de corte);
- painéis = cada papel com quantos (lateral 2, base 1, travessa 2, costas 1, rodapé 1, frente de gaveta 3…);
- ferragens = as do arranjo (dobradiças, pares de corrediças, puxadores, pés…);
- acabamento = o das frentes («Frentes em Folheado de carvalho»); espessura = a dos painéis (18 mm);
- assinatura com os parâmetros todos (`Piece.extra`): dois móveis do mesmo tamanho com frentes diferentes são dois
  modelos.

Alçado frontal: as larguras das portas e gavetas em cadeia por baixo, as alturas (rodapé incluído) em cadeia à
direita, as juntas de 3 mm entre frentes contadas a meio. Só quando a frente é a do próprio móvel (com outra face
escolhida como frente, só o total).

### 4.10 Portas e janelas (0.715)

- Lidas como o mapa de vãos as lê (`ifc.opening_design`, o tipo de cada uma — uma porta de mão direita com o seu
  tipo espelhado): marca (P1, J1 — o `Tag` do IFC), tipo, vão (largura × altura do elemento, senão do tipo), modo de
  abrir (batente, basculante, correr…), peitoril (o parâmetro do tipo — origem modelo —, senão onde a janela está —
  calculado). Origem **modelo**.
- Vista própria `joinery` em vez do alçado da malha: «Alçado (visto do exterior)» com caixilho, folhas, vidro,
  soleira ou peitoril e os sinais de abertura (`core/joinery.pieces`, `elevation_signs` — o desenho do mapa de
  vãos), largura e altura cotadas; numa janela, a linha do pavimento acabado e o peitoril.
- Assinatura com o tipo, o vão e o desenho; mais a planta da peça — o aro segue a espessura da parede, por isso a
  mesma porta em paredes de espessuras diferentes são dois modelos (o aro é outro).
- O compartimento de uma porta ou janela, que está dentro da parede: o que tem mais área a 30 cm dela (numa porta
  entre dois compartimentos, um deles).
- Grupo com todas as marcas («J1, J2»). Mapa coletivo com as colunas Código, Marca, Descrição, Vão, Abertura,
  Peitoril («—» nas portas), Quantidade, Localização.
- **Peso**: só com um único material. Uma peça de vários (caixilho e vidro) não tem uma densidade — o peso fica
  «[por definir]» (na 0.713 multiplicava o volume inteiro pela densidade do primeiro material: corrigido).

### 4.11 Mobiliário (0.716)

- Peça solta do programa (`Elemento` «loose», `ifc.loose_params`): descrição e tipo = o nome do catálogo (Cama de
  casal, Sofá de 3 lugares, Cadeira…), dimensões nominais (largura × profundidade × altura dos parâmetros), composição
  = as partes por material («7 peça(s) em tecido de estofo, 4 peça(s) em madeira» — `core/loose_furniture.parts`).
  Origem **modelo**.
- Referencial: a colocação de uma peça solta olha para as suas **costas** (+y), ao contrário de um móvel de cozinha
  ou de uma louça (+y para fora da parede, a frente): o referencial é virado ao contrário, para a planta ter as costas
  em cima e o alçado mostrar a frente.
- Assinatura com a peça e as suas medidas: as quatro cadeiras de uma mesa de jantar são um modelo × 4.
- Mobiliário de outra origem (Biblioteca, IFC importado): descrição = o seu ObjectType ou o nome do seu tipo.
- Peso: só as peças de um material (uma cadeira de madeira); um sofá (tecido e madeira) fica «[por definir]».

### 4.12 Serralharias (0.717)

**Guardas e corrimãos** (`Elemento` «railing», `ifc.railing_params` + `core/railing_types`):

- Descrição «Guarda — Barras verticais» / «Corrimão — Corrimão de parede» (o corrimão pelo tipo HANDRAIL), tipo,
  **altura** (o parâmetro da guarda, origem modelo), **desenvolvimento** (o comprimento ao longo do caminho), forma
  (reta, em L, poligonal, fechada; «inclinada» numa escada).
- **Composição** pelo tipo: corrimão, prumos (secção, material, espaçamento máximo), chapa de base, enchimento (barras,
  travessas, cabos, vidro com grampos, vidro em perfil, chapa, malha, ziguezague, com folga ou passo), travessa
  inferior, corrimão de apoio.
- **Componentes** e **lista de corte** pelas mesmas peças com que o corpo da guarda é feito (`core/railing_types.parts`):
  cada peça reconhecida pela secção e material do tipo (corrimão, prumos, enchimento, travessa inferior, vidros,
  chapas, grampos, perfil de base, corrimão de apoio, suportes, chapas de base); «prumos 40×40 mm aço galvanizado:
  4 × 960 mm», «vidros 10 mm vidro: 2 × 918 × 878 mm». Origem **calculado**.
- **Peso: não disponível**. O tipo desenha barras e prumos como secções cheias; se são tubos, e de que parede, não
  diz — não se adivinha.
- **Igualdade** pelo próprio caminho (`Piece.identity`): tipo, altura, cada troço (em planta e a subir) e cada
  viragem (esquerda/direita), igual percorrida de qualquer ponta (o lado do corrimão de apoio e os prolongamentos
  acompanham) e, fechada, a partir de qualquer canto. Uma guarda em L rodada é o mesmo modelo; a espelhada não (fica
  assinalada).
- Cotas: em **planta** cada troço do caminho, do lado de fora; no **alçado** os prumos entre eixos em cadeia, o
  comprimento total e a altura sobre o pé (pavimento ou focinhos) na ponta onde começa.
- Mapa coletivo próprio: Código, Descrição, Altura, Desenvolvimento, Material, Quantidade, Localização.

**Estrutura metálica** (pilares e vigas de perfil de aço, peças de aço, chapas e parafusos das ligações):

- Reaproveita a leitura do aço (`IfcModel.steel_pieces`) e as **marcas** (`core/steel_marks`): o mesmo grupo = a mesma
  marca (perfil, classe, comprimento de corte ao milímetro, cortes e recortes das pontas, furos). Uma asna inclinada
  ou deitada é a mesma peça. Marca com origem **modelo** quando já está escrita na peça, **calculado** quando é a que
  receberia.
- Um pilar ou uma viga de perfil de aço passa da categoria Pilar/Viga para **Estrutura metálica**.
- Ficha: marca, «Pilar HEB 200», perfil, classe do aço, comprimento de corte (mm), peso e área de pintura (pela massa
  e perímetro do perfil, calculados), furos; chapa: o seu nome, espessura e medidas dos parâmetros, furos.
- Vista **«Desenho de fabrico»** no lugar do alçado: o desenho de fabrico da marca, o mesmo da folha «Peças de aço»
  (contorno de lado com cortes e recortes, furos, cotas em mm, linha de texto; a chapa vista de frente, ampliada).
- Parafusos e chumbadouros: um modelo por nome e tamanho («Parafuso M20» × 32).
- Mapa coletivo próprio: Código, Marca, Descrição, Perfil, Classe do aço, Comprimento de corte, Quantidade, Peso
  (unitário), Área de pintura; no fim o **peso total**.

**Geral (0.717)**:

- Campo «não se aplica» (`fields.not_applicable`): espessura de uma guarda, altura de instalação e recortes de uma
  peça de aço — não aparece na ficha («—» na tabela) e não conta como falta para fabrico.
- Valores longos (lista de corte, composição, observações) partidos em várias linhas na ficha.
- Folha com tabela mais alta do que o espaço acima do carimbo: a tabela vai para a esquerda e desce até à margem,
  as vistas ficam à direita (`sheets._column_layout`).

### 4.13 Composições do mapa coletivo e ordenação (0.718, §18)

- Parâmetro **Composição** do mapa (`composition`, também na automação):
  - **«Tabela e uma ficha por modelo»** (`fichas`, a de sempre): o mapa coletivo em tabela e as fichas.
  - **«Tabela com imagens e uma ficha por modelo»** (`table_images`): a tabela com as colunas próprias do mapa (as
    do aço, as dos vãos, as das guardas…), uma imagem sombreada por linha, o total no fim; e as fichas.
  - **«Catálogo em grelha (sem fichas)»** (`grid`): um cartão por modelo — imagem, código × quantidade, descrição,
    dimensões, material —, 4 × 3 cartões numa A3 deitada; sem fichas. É a composição por omissão de «Gerar catálogo
    de componentes» (nível 1, cliente).
- Vista nova `visual_gallery` («mapa|página|grid» ou «table»), desenhada em milímetros de papel a 1:100 fixo, **sem
  escala escrita** (as imagens cabem nas suas caixas: `Drawing.unscaled`, também fora das escalas do carimbo).
- Páginas: tantas quantas as que o papel pede (`per_page` pela área de desenho da folha).
- **Ordenar por** (`order`): código (omissão), piso, compartimento, material, descrição — a tabela, a grelha e a
  ordem das fichas (`sheets_of`); os códigos não mudam.
- Mudar a composição de um mapa já feito muda as folhas desse mapa (a do mapa coletivo é a mesma folha; as fichas
  aparecem ou saem), nada duplicado; um mapa emitido guarda as fichas emitidas.
- Fica por fazer: «duas fichas por página», «álbum» (uma imagem grande por página) e o QR.

### 4.14 Janela «Completar ficha» (0.719, §6)

- **Botão direito** numa peça que já está num mapa visual ▸ **«Completar ficha visual…»** (desativado enquanto a
  peça não tem código); numa **folha de ficha aberta**, o mesmo comando na barra de parâmetros.
- A janela mostra os campos que se escrevem à mão (`fields.MANUAL`): descrição, acabamento, cor, fabricante,
  referência comercial, preço, acabamento dos bordos, tolerâncias, fixações e ligações, observações, material. Em
  cada um, a cinzento, o que o modelo diz («do modelo: …») ou «por definir»; o que foi escrito antes aparece escrito.
- OK guarda só os campos mudados, pelo código (`doc.visual.set` com `values`, `visual_schedule.set_manuals`): **um
  passo de anular** para todos; a ficha, o mapa e as peças iguais passam a mostrá-los com a origem «introduzido».
  Um campo esvaziado devolve o valor do modelo. Nada mudado: nada feito.
- `ui/visual_complete.py` (`CompleteCardDialog`), `MainWindow.visual_complete` / `visual_code_of`,
  `SheetWindow.visual_code`.

### 4.15 Modelos de ficha (0.720, §15 — primeira parte)

- Um **modelo** é uma lista de blocos, cada um numa caixa da área de desenho da folha em frações (x, y, largura,
  altura, a partir do canto de cima à esquerda): o mesmo modelo serve numa A4 e numa A3 (`core/visual/models.py`).
- **Blocos:** vista (imagem, perspetiva, planta, alçado, alçado lateral, localização — ajustada à caixa na maior escala
  que cabe; numa porta o alçado é o do desenho do tipo, no aço o desenho de fabrico), tabela (o nível que o modelo
  pede, ou só os campos que nomeia), texto com **campos dinâmicos** (`{code}`, `{description}`, `{material}`,
  `{sizes}`… — os valores reais que o mapa lê; `{project}`, `{map}`, `{date}`, `{quantity}`, `{level}`, `{purpose}`),
  campo com o seu nome, logótipo (a primeira imagem do carimbo da empresa; sem ela, o lugar marcado «[logótipo]»),
  imagem, linha, retângulo, observações (o «não está pronto para fabrico» primeiro), revisões do mapa, assinaturas,
  legenda da origem dos valores, símbolo do código (hexágono), **campos próprios** (rótulo + caixa; preenchidos à mão
  em «Completar ficha» — `custom.<rótulo>` — ou em branco para preencher no papel).
- **Os 12 modelos do pedido:** catálogo comercial, apresentação ao cliente, consulta de preços (preço unitário, prazo
  de entrega, validade da proposta), mapas de carpintarias, serralharias, bancadas e vãos, ficha técnica, ficha de
  fabrico (4 vistas, revisões, Desenhou/Verificou/Aprovou), ficha de instalação (Instalado por/Data), mapa de
  manutenção (periodicidade, operações, responsável), mapa personalizado.
- **Escolha:** parâmetro `model` do mapa e «Modelo da ficha» nas automações dos mapas visuais; «» = a ficha como até
  agora. O mapa guarda uma cópia do modelo: num computador sem esse modelo a ficha fica igual.
- **Modelos do gabinete:** JSON `arqsynth-modelo-ficha` na pasta da suite (`modelos_fichas/<chave>.json`,
  `model/visual_models.py`), usados em todos os projetos.
- Folha: `Placed.box` (guardado no ficheiro), `sheets._box_layout`; os textos do modelo são a vista
  `visual_model` sem nome nem escala (`UNLABELLED_KINDS`); `sheets.view_area`.
- Corrigido de passagem: dois mapas da mesma finalidade com nomes diferentes já não partilham as fichas (a segunda
  ficava com as folhas da primeira pelo nome).
- **Segunda parte (0.721):** o editor gráfico e o código QR — §4.16.

### 4.16 Editor dos modelos na folha e código QR (0.721, §15 — segunda parte)

- Numa folha de ficha, barra de parâmetros ▸ **«Editar modelo da ficha…»**: cada bloco do modelo do mapa aparece
  como uma caixa azul por cima da folha, com o nome numa etiqueta («Vista: Planta», «Tabela», «Código QR»…). Um mapa
  sem modelo começa pelo «Mapa personalizado».
- **Rato:** arrastar uma caixa move-a; arrastar um canto da caixa escolhida redimensiona-a (o canto oposto fica);
  as caixas ficam dentro da folha e saltam de 0,5 % em 0,5 %. **Teclas:** Delete apaga, setas empurram (Shift: 5×),
  Ctrl+Z / Ctrl+Y, Esc larga a escolha.
- **Barra:** Concluir, Cancelar (pergunta se mudou alguma coisa), «Acrescentar» (qualquer dos 15 tipos de bloco, no
  meio da folha), e para a caixa escolhida o que ela mostra — a vista, o texto (com `{campos}`), o campo, o rótulo
  do campo próprio, o tamanho da letra —, Apagar; «Guardar como modelo do gabinete…» (pede o nome).
- **Concluir** = `doc.visual.model` (um passo de anular): o modelo fica do mapa (`edited`: refazer o mapa mantém-no;
  o modelo dado de onde veio não muda) e todas as fichas do mapa são arrumadas de novo.
- **Código QR** (bloco `qr`): a identificação da peça — obra · mapa · código · descrição · dimensões · material,
  só as partes com valor — com a biblioteca `segno` (autorizada pelo dono a 2026-12-16; correção de erros M, margem
  de 4 módulos), em PNG guardado pelo texto. Está no cabeçalho das fichas de fabrico, de instalação e de manutenção;
  o texto muda-se na barra do editor.
- `ui/model_editor.py` (`ModelEditor`), `SheetWindow.start_model_editor` / `visual_ref`,
  `visual_schedule.set_map_model`, `qr_picture`; `visual_models.get` devolve o modelo editado do mapa.
- Corrigido de passagem: as mensagens «Não há o mapa…» (mapas visuais) e «Perfil … (já não existe)» (Concepção)
  rebentavam em vez de aparecer (o campo `{key}` chocava com o nome do próprio texto).

---

## 5. Comandos

| Comando | O quê | Altera o projeto |
|---|---|---|
| `doc.visual.find` | componentes encontrados (pré-visualização) | não |
| `doc.visual.map` | fazer / pôr em dia um mapa | sim (um passo) |
| `doc.visual.card` | fichas dos elementos dados (mapa «fichas», uma por elemento, acumula) | sim |
| `doc.visual.group` | grupos e relações, sem fazer nada | não |
| `doc.visual.update` | refazer os mapas (um ou todos) | sim |
| `doc.visual.check` | verificação antes de publicar | não |
| `doc.visual.compare` | alterações desde a última emissão | não |
| `doc.visual.issue` | emitir (revisão) | sim |
| `doc.visual.set` | valor à mão, ou outra face como frente | sim |
| `doc.visual.where` | em que mapas e fichas está um elemento | não |
| `doc.visual.export` | escrever PDF / XLSX / CSV | não (escreve ficheiros) |

Todos estão no registo de comandos: a IA externa (MCP) já os vê e corre.

---

## 6. Fases (pedido §28)

| Fase | O quê | Estado |
|---|---|---|
| 1 Motor de extração | seleção, classificação, propriedades, dimensões, identificação, localização | **Testada (0.713)** |
| 2 Representação visual | isolamento, vista 3D (imagem e axonometria), vistas ortogonais, enquadramento à medida, cotagem automática | **Testada (0.713)** para bancadas; perfis de cotagem das outras categorias: só total e alturas |
| 3 Mapas e fichas | modelos de documentos, fichas, mapas coletivos, agrupamento, numeração, paginação | **Testada (0.713)**: fichas, mapa coletivo, agrupamento, numeração, paginação em coluna; **(0.718)** grelha / catálogo compacto, tabela com imagens, ordenação; **(0.720)** modelos de ficha (12 dados + do gabinete); **(0.721)** editor dos modelos na folha, código QR. **Planeado**: «duas fichas por página», «álbum» |
| 4 Atualização e publicação | associação, atualização incremental, revisões, validação, exportação | **Testada (0.713)**. **Planeado**: SVG/DWG/DXF/HTML/GLB próprios do mapa, pasta por fornecedor, enviar só os elementos de um fornecedor (hoje: fazer um mapa com essa escolha) |
| 5 Componentes compostos | assemblagens, vistas explodidas, listas de componentes | **Planeada** |
| 6 Expansão para fabrico (AutoFabrication, §17) | listas de corte, mapas de peças, otimização, etiquetas | **Planeada** — a lista de corte dos móveis (0.169) e o NC1 do aço (0.505) já existem e serão a base |
| 7 Integração avançada | AutoFlows, IA opcional, ArqSynth CAD, ArqSynth Presentation, catálogos 3D | **Planeada** — os comandos já estão no registo (AutoFlows e MCP correm-nos) |

### 6.1 A seguir (um passo por versão, pela ordem do §29)

1. ~~Armários~~ (**0.714.0**, §4.9): a ficha lê os parâmetros do móvel (origem «modelo»); portas e gavetas
   cotadas em cadeia no alçado. Fica para a Fase 5: a vista explodida dos painéis reais e as cotas das divisões e
   prateleiras (interiores: precisam de um corte).
2. ~~Portas e janelas~~ (**0.715.0**, §4.10): o alçado desenhado pelo desenho do próprio tipo, marcas P1/J1 ao lado
   do código, colunas do mapa de vãos no mapa coletivo.
3. ~~Mobiliário~~ (**0.716.0**, §4.11): as peças soltas do programa pelo seu catálogo; as de outra origem pelo seu
   nome. Equipamentos sanitários: já documentados pelo motor geral (louças com a sua geometria e localização);
   falta ler as ligações (esgoto, água) para a ficha de instalação.
4. ~~Serralharias~~ (**0.717.0**, §4.12): guardas e corrimãos pelo tipo e caminho (composição, componentes, lista
   de corte; a L espelhada separada); estrutura metálica pelas marcas do aço, com o desenho de fabrico da marca.
   Escadas metálicas e rampas: pelo motor geral (falta ler os degraus, as longarinas e os patamares).
5. ~~Composições do mapa coletivo~~ (**0.718.0**, §4.13): tabela com imagens, catálogo em grelha, ordenação.
6. ~~Janela «Completar ficha»~~ (**0.719.0**, §4.14); ~~modelos de ficha~~ (**0.720.0**, §4.15: dados, 12
   modelos, campos dinâmicos, modelos do gabinete); ~~editor gráfico dos modelos e código QR~~ (**0.721.0**, §4.16).
7. Vistas explodidas dos componentes compostos (Fase 5) e AutoFabrication (Fase 6).

---

## 7. Testes

- `tests/test_visual_core.py` (25): retângulo 1,20 × 0,60 × 0,03; rodado 30° mantém as suas medidas (e a caixa
  global é maior); o referencial da colocação; L (6 cantos, área); recorte 0,76 × 0,40; curva; malha aberta sem
  volume; frente pela parede; rodadas iguais; espelhadas não; tolerância; outro material e mesmo tipo com outras
  medidas; recorte faz outro modelo; uma ficha por elemento; códigos novos, mantidos, sem renumerar, reservados,
  grupo dividido, prefixo por piso; categorias; perfis como dados; origens; níveis; fabrico nunca presumido;
  verificação; observações só quando verdadeiras.
- `tests/test_visual_doc.py` (11), projeto com cinco instalações sanitárias e uma cozinha: medidas próprias,
  compartimento, altura de instalação 0,90, peso pelo material, nada inventado; rodada ao longo da parede
  nascente; L e as suas peças; recorte; escolha com filtros combinados (a cozinha fora); o caso §29 inteiro (4
  modelos, BC-001 × 2, espelhadas assinaladas, cotas 1,20 / 0,60 / 0,03 / 0,90, localização pintada, tabela,
  mapa, repetir sem passo de desfazer, desfazer tudo); alteração do modelo → desatualizada → comparar → atualizar
  (código e acabamento à mão mantidos, sem folhas a mais); emitida nunca muda em silêncio, nova revisão 02;
  ficha da seleção e outra frente; consulta de preços e exportação (5 páginas, nomes dos ficheiros, sem dono de
  obra); gravar e reabrir (mapas, códigos, vistas das folhas — e as do mapa de acabamentos e do índice de
  pormenores, que antes se perdiam).
- `tests/test_visual_doc.py`, armários (0.714, 2): o que o modelo diz (módulo, composição, ferragens, espessura 18 mm,
  frentes de carvalho, instalação a 1,45); frentes cotadas (0,15 + 3 × 0,24 = 0,87; 0,60 + 0,60 = 1,20) e o mesmo
  tamanho com outras frentes = outro modelo.
- `tests/test_visual_doc.py`, portas e janelas (0.715, 2): marca, vão 0,80 × 2,10, abertura, peitoril 1,00, sem
  peso com dois materiais, compartimento ao lado da parede; duas janelas em paredes diferentes = J-001 «J1, J2»;
  alçado cotado (1,20 / 1,20 / 1,00) com o desenho; colunas do mapa; peitoril «—» nas portas.
- `tests/test_visual_doc.py`, mobiliário (0.716, 2): sala mobilada pelo AutoFurnishing — sofá com descrição,
  dimensões nominais 2,20 × 0,90 × 0,85, composição, sem peso, costas no +y da colocação; cadeira com peso; as
  cadeiras todas num modelo (MOB-001).
- `tests/test_visual_doc.py`, serralharias (0.717, 3): guarda reta (altura 1,00 modelo, desenvolvimento 3,00,
  composição, 4 prumos de 960 mm, sem peso, espessura «não se aplica»), vidro com 16 grampos em L, corrimão de parede;
  mapa de guardas (3 modelos: retas juntas, L rodada junta, L espelhada à parte e assinalada; prumos 1,00 × 3 + 3,04
  + altura 1,00; planta 2,00 / 1,50; colunas); aço (pilar HEB 200 S275 3,00 m 183,9 kg, marca calculada; P1, P2, V1,
  Ch1; um modelo de parafuso; desenho de fabrico da viga com 4760 mm; peso total).
- `tests/test_visual_models.py`, editor e QR (0.721, 2): caixa movida, redimensionada pelo canto, presa dentro da
  folha, desfeita; QR acrescentado e texto mudado na barra; assinaturas apagadas; desenha; «Concluir» num passo de
  anular, fichas de novo com o texto novo e os QR; refazer o mapa mantém o modelo do mapa; anular repõe; guardado
  como modelo do gabinete; mapa inexistente dito; QR guardado pelo texto.
- `tests/test_visual_models.py` (0.720, 4): os 12 modelos bem feitos, campos dinâmicos, caixa fora da folha
  recusada; ficha de fabrico pelo modelo (vistas nas caixas, textos, símbolo, assinaturas, «não está pronto», tabela
  de nível 4, caixas guardadas no ficheiro, de volta sem modelo nas mesmas folhas); campos próprios preenchidos e dois
  mapas da mesma finalidade com folhas próprias; modelo desconhecido dito; modelo do gabinete guardado, usado e a
  cópia do mapa mantida.
- `tests/test_visual_panel.py`, «Completar ficha» (0.719, 1): sem mapa, dito; textos a cinzento do modelo e «por
  definir»; três campos num passo de anular, no grupo com origem «introduzido»; nada mudado, nada feito; campo
  esvaziado devolve o modelo; anular repõe.
- `tests/test_visual_doc.py`, composições (0.718, 1): grelha com 3 imagens e «GD-001 ×2», sem fichas e sem escala;
  tabela com imagens com as colunas das guardas e o total, 3 fichas pela ordem pedida; de volta a tabela simples, as
  mesmas 4 folhas.
- `tests/test_visual_core.py` (0.717, +1 e casos novos): identidade própria (iguais por ela, espelho pelo espelho,
  sem mão), classificação de guarda/corrimão/parafuso, «não se aplica» não falta para fabrico.
- `tests/test_visual_panel.py` (4): o grupo e as 13 automações no painel; «Mapa de bancadas das instalações
  sanitárias» pelo botão Executar (um passo de desfazer, códigos e espelhadas no resultado); Mais ▸ Exportar mapas
  visuais… (antes de haver mapas: dito); botão direito ▸ Gerar ficha visual com o método da janela (folha aberta,
  nomes das vistas; sem seleção: aviso).
- Bateria completa sem janela (2026-12-14): 2500 testes; as 2 falhas (lista de categorias do registo e marcadores
  de um título em inglês) corrigidas e repetidas.
- **Não corrida**: a bateria da janela real (`gui_smoke.py`), que tem trabalho por gravar de outra sessão.

---

## 8. Limitações conhecidas

- A frente automática de uma peça sem colocação própria em L é o lado comprido junto à parede: numa bancada em L
  pode sair rodada 90° em relação ao que o arquiteto esperaria — corrige-se com «outra face como frente».
- Os recortes vêm do que o modelo tem: numa bancada do programa, as placas e os lava-loiças embutidos; um lavatório
  pousado (`basin`) não recorta a bancada no modelo, por isso a ficha diz «nenhum modelado».
- O material de um elemento é um nome; o acabamento, a cor, o fabricante e o preço só existem quando o modelo os
  tem ou o arquiteto os escreve.
- A imagem sombreada é desenhada sem placa gráfica (as faces por ordem de profundidade): peças com faces que se
  cruzam podem mostrar pequenas sobreposições.
- Os campos à mão ainda não têm janela própria: escrevem-se pelo comando `doc.visual.set` (IA/MCP ou automação
  própria). A janela vem com o editor de modelos (Fase 3).
- Exportação só por comando e pelo menu Mais: não há automação de origem que escreva ficheiros (regra do motor).
- (0.717) Guardas: sem peso (secções cheias ou tubos: o tipo não diz). O alçado de uma guarda em L mostra um troço de
  frente e o outro de topo (não é desdobrado); a planta cota cada troço.
- (0.717) Um pilar de aço deixa de aparecer num mapa de «Pilares»: está no de «Estruturas metálicas».

## 9. Por confirmar com o dono (A32–A36)

- A32 — papel por omissão das fichas: **A3 deitado** (a bancada cabe a 1:20 com a tabela); o pedido fala em A4 no
  exemplo do carpinteiro — A4 funciona mas as vistas descem a 1:50.
- A33 — tolerância de agrupamento 5 mm.
- A34 — prefixos dos códigos (BC, ARM, P, J, GD, CR, MOB, EQ, SAN, EST e os novos LUM, ESP, VD, ESC, RMP, PL, VG,
  RV, PN, VEG, CMP).
- A35 — altura de instalação de uma bancada medida ao tampo (topo); dos outros à base.
- A36 — as observações automáticas ligadas por omissão (as seis do §26).
