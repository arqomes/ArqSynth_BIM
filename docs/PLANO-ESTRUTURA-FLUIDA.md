# Plano — estrutura fluida (aprender com um programa BIM de código aberto)

Data: 2026-11-15. Estudo dos programas BIM de código aberto (github.com/engdennylsonsantos-cloud/programas BIM de código aberto, MIT): `docs/01-ARQUITETURA.md`,
`docs/02-MODELO-BIM.md`, `docs/desempenho/*`, `apps/web/src/editor/fluxoEdicao.ts`, `resolucaoAssincrona.ts`,
`interacaoAtiva.ts`, `packages/render/src/gpu/*`.

## 1. Porque um programa BIM de código aberto é fluido

A linguagem conta pouco. Contam seis regras de organização.

| # | Regra dos programas BIM de código aberto | Como funciona |
|---|---|---|
| H1 | **O modelo guarda só decisões do utilizador** | Pontos, tipo, nível, deslocamentos, parâmetros. Nada derivado é gravado (altura final, contorno das junções, área). Os dados são simples (JSON). O IFC é só exportação. |
| H2 | **Cada edição sabe o que alcança** | Um comando devolve «elementos alterados + níveis afetados» (`calcularAlteracao`, `niveisAfetados`). Um grafo de dependências (parede ← abertura, piso ← parede) marca só os dependentes como «sujos». |
| H3 | **Primeiro o provisório, depois o exato** | No mesmo instante do clique desenha-se uma geometria barata do que mudou, sem junções (meta: 50 ms). O cálculo exato (junções, camadas, recortes) corre noutro processo (Worker) e chega como **remendo**: só as paredes que mudaram. Se entretanto houve outra edição, o resultado velho deita-se fora (versão). |
| H4 | **O desenho junta tudo em poucos lotes e só envia a faixa alterada** | Um lote global por categoria + material: 251 → 14 chamadas de desenho num prédio de 60 pisos. Quando um piso muda, envia-se só o troço desse piso no lote. Com a câmara parada: zero envios, zero reconstruções. |
| H5 | **A interface só se redesenha se o que mostra mudou** | O painel que mostra X só acorda quando X muda. Exemplo medido: a janela principal deixou de «ouvir» o projeto inteiro. Os avisos/verificações correm fatiados, fora do momento do clique. |
| H6 | **O trabalho de fundo dá passagem ao gesto** | Enquanto se orbita, arrasta ou faz zoom, nada pesado corre (`interacaoAtiva`, 150 ms de folga). O pré-cálculo dos outros pisos corre quando o programa está parado, do piso visível para fora. |

E, por baixo de tudo, **medem**: cenários sintéticos de 10/30/60 pisos, metas em ms escritas antes de mexer, e cada
mudança testada A/B (antes e depois, lado a lado).

## 2. Como o ArqSynth está hoje (mapa de 2026-11-15)

| Regra | ArqSynth | Consequência |
|---|---|---|
| H1 | **O IFC vivo é a fonte de verdade** (`ifc/model.py`, `Document.ifc`). Cada edição escreve entidades IFC numa transação. Os parâmetros ficam em psets (`ArqSynth_Parametros`; `_set_params` chama sempre `get_psets`). A forma 3D é uma representação IFC que o kernel OpenCascade do IfcOpenShell triangula. | Cada clique paga: escrever IFC + ler psets + triangular sólidos com o kernel (o passo mais caro). O que num programa BIM de código aberto é «mudar um número» aqui é «reescrever um sólido IFC». |
| H2 | **24 passos fixos em cada edição** (`IfcCommand.do`, `model/document.py:444`): 19 `follow_*` + `update_spaces`, `update_external`, `fill_ifc_data`… Vários varrem o ficheiro inteiro, seja qual for a edição: revestimentos, bancadas, fornos, sapatas, perfis, espaços, divisões com shapely. | Mudar uma janela faz recalcular as bancadas da cozinha. O custo cresce com cada versão nova (cada função nova acrescenta um `follow_`) e com o tamanho do projeto. |
| H3 | **Tudo síncrono na thread da interface.** Só a abertura do ficheiro corre noutra thread. O desenho fantasma existe ao arrastar (bom). Mas o clique final faz IFC + follow-ups + triangulação + hachuras + painéis de seguida, com o rato parado à espera. | O «gasgalo» que se sente no clique. |
| H4 | Lotes por piso + classe + marca, até 30 000 triângulos (`render/batches.py`). Bom princípio, mas **um lote sujo reconstrói-se inteiro**. E a cada edição `apply_storey_view()` refaz grelha, lote, divisões, imagens, CAD, nuvens, curvas de nível, recorte e hachuras de corte. As hachuras (`_show_cut_hatches`) recalculam-se com shapely sobre **todos** os elementos visíveis. | Uma parede mexida faz refazer o piso visível quase todo. |
| H5 | A cada edição: as Propriedades apagam e recriam todos os campos (`properties.py:931`). `_refresh_types` relê todos os tipos, materiais e padrões. O Navegador chama sempre `spatial_tree()`. As tabelas refazem-se se visíveis. As folhas perdem a cache. A cor EC3 reanalisa todo o aço. | Mais 50–200 ms por clique, sem nada ter mudado nesses painéis. |
| H6 | Não existe. Hachuras e juntas adiadas correm na mesma thread e podem cair a meio de uma órbita. | Pequenos soluços ao navegar logo depois de editar. |

Medidas já feitas confirmam a direção. Em 0.225: mudar uma parede passou de 175 para 18 ms, só por cortar varrimentos.
Em 0.587: selecionar custava 60–180 ms, por causa do painel de Propriedades.

## 3. O que NÃO resolve

- **Reescrever em Rust/TypeScript.** O pesado já é C++ (OpenCascade, IfcOpenShell, shapely/GEOS, wgpu). Um programa BIM de código aberto é
  rápido porque não chama esse trabalho a cada clique, não por ser TypeScript.
- **Threads de Python** para trabalho em Python: o GIL faz com que disputem o mesmo núcleo (já medido em 0.328).
  Para correr de verdade em paralelo é preciso **outro processo**, ou funções C que libertem o GIL (o iterador do
  IfcOpenShell e o shapely 2 em bloco libertam-no).

## 4. Proposta — três fases, cada uma medida antes e depois

### Fase 0 — Régua (1 versão)
- Cenários sintéticos como os dos programas BIM de código aberto: 1, 5 e 20 pisos com ~100 paredes cada, portas, janelas, lajes e revestimentos
  (`scripts/benchmark.py` passa a gerá-los).
- Medir: abrir; inserir porta / janela / parede; mover parede; selecionar; orbitar; zoom em planta.
- Metas: **clique → imagem ≤ 50 ms**; selecionar ≤ 30 ms; órbita/zoom ≤ 16 ms; e nada disto cresce com o nº de pisos.
- Sonda no programa (como o `?perf=1` dos programas BIM de código aberto): uma linha no rodapé com o tempo de cada passo da última edição.

### Fase 1 — Cada edição só toca o que alcança (H2 + H5), sem mudar o formato
1. **Porteiro dos follow-ups.** Cada `follow_*` declara de que classes depende (`depends_on = {"IfcWall", "IfcOpening…"}`).
   Corre só se a alteração (`ifc.last_changes()`) tocar essas classes, e só sobre os elementos ligados. Não percorre o
   ficheiro.
2. **Índices em vez de varrimentos.** Mapas «anfitrião → hospedados», «piso → elementos», «tipo → instâncias»,
   mantidos em `_put`/`_drop`. Os follow-ups e os espaços perguntam ao índice.
3. **`apply_storey_view` dividido.** Uma edição de elemento refaz só a peça, as juntas vizinhas e as hachuras desses
   elementos (cache de hachura por elemento + versão). A vista inteira só se refaz quando muda o piso, a visibilidade
   ou o recorte.
4. **Painéis por assinatura.** As Propriedades só se reconstroem se a seleção ou o tipo mudou; senão atualizam os
   valores dos campos existentes. Os tipos só se releem se a alteração tocou tipos/materiais. O Navegador acrescenta ou
   tira só as linhas mexidas. As tabelas só recalculam as linhas dos elementos alterados.
5. **Lotes com troço.** Em `BatchedElements`, a peça que muda com o mesmo nº de vértices escreve só a sua faixa no
   buffer. Só compacta o lote quando o tamanho muda.

Ganho esperado: o grosso do «gasgalo» do clique. É trabalho de várias versões, mas cada passo é pequeno, medível e
reversível.

### Fase 2 — Provisório já, exato depois (H3 + H6)
1. No clique, mostrar logo uma geometria provisória do elemento: a caixa da parede com os vãos, sem junções nem
   camadas, feita com numpy (sem kernel).
2. O exato — triangulação OpenCascade, juntas, hachuras de corte — corre num **processo de cálculo** à parte, que
   recebe só os elementos alterados e devolve as malhas em arrays. Cada resultado traz a versão: se entretanto houve
   outra edição, deita-se fora.
3. Os painéis e o verificador preenchem-se depois da imagem (o padrão de `_refresh_properties_soon` estendido a todos).
4. Sinal «gesto ativo»: durante órbita, zoom ou arrasto, o trabalho de fundo espera.

Risco: o IFC continua na thread principal (um `ifcopenshell.file` não se partilha entre processos). Envia-se ao
processo de cálculo só o elemento serializado (a sua representação ou os seus parâmetros).

### Fase 3 — Modelo próprio, IFC derivado (H1) — decisão grande, só com o seu acordo
O passo que um programa BIM de código aberto deu desde o primeiro dia. Paredes, lajes, aberturas e coberturas passam a ser dados simples
(parâmetros + pontos) num modelo do ArqSynth. A geometria calcula-se a partir deles. O IFC escreve-se em segundo
plano e ao gravar, já não em cada clique.
- **A favor:** o clique deixa de escrever IFC e de chamar o kernel. É o único caminho para ficar «como os programas BIM de código aberto» em
  projetos grandes.
- **Contra:** mexe no coração do programa. Os ~50 mixins de `ifc/` passam a ser «exportadores». O desfazer muda (hoje
  usa o histórico do IfcOpenShell). E a promessa «dados IFC preenchidos em cada elemento» passa a ser cumprida na
  gravação. Faz-se classe a classe, começando pela parede, com as duas vias a dar o mesmo resultado (testes de
  igualdade, como os programas BIM de código aberto fez com o caminho `instanciar: false`).
- Só faz sentido decidir depois de medir o que as Fases 1–2 já ganharam.

## 4-A. Linha de base (0.596, 2026-11-15, WSL/OpenGL, RTX 3050)

Régua: `scripts/benchmark.py` (vista 3D fora do ecrã, secção «Edições») e `scripts/sonda_janela.py` (janela real, com
os painéis). Cada passo cronometrado por `arqbim/core/perf.py`.

Edifício médio (6×6 apartamentos × 5 pisos, 3 241 elementos), **janela real**:

| Edição | Até voltar | Onde vai o tempo |
|---|---|---|
| Selecionar uma parede | 66 ms + 91 ms depois | Propriedades |
| Pôr uma porta | 305 ms | janela 219 (Propriedades 91, controlos 68, Navegador 53) · triangular 42 · vista 16 |
| Desfazer | 266 ms | janela 221 · vista 14 · triangular 14 |
| Alongar a parede | 319 ms | janela 131 · exteriores 86 · orientar janelas 31 · vista 13 |
| Mover a parede 10 cm | 414 ms | janela 132 · triangular 103 · exteriores 87 · orientar janelas 33 |
| Mover uma janela de um grupo (180 cópias) | 4 571 ms | comando 2 256 · triangular 938 (181×) · vista 438 · cortes estruturais 362 |

Leitura:
- **Os painéis da janela custam ~130–220 ms por edição**, mesmo quando a seleção não mudou. É o maior bocado nas
  edições do dia a dia.
- **«exteriores» (`update_external`) e «orientar janelas»** crescem com o tamanho do piso: 18 ms no edifício pequeno,
  86 ms no médio.
- **Triangular com o OpenCascade**: 40 ms por parede com vão; 100–160 ms ao mover uma parede (ela e as vizinhas, uma
  a uma).
- Nas edições de grupo, cada cópia é refeita e triangulada uma a uma, e `follow_structure_cuts` percorre tudo.
- A vista refaz `_show_view_marks` e `apply_storey_view` (10–12 ms) em cada edição.

## 4-B. Feito na 0.597 (Fase 0 + começo da Fase 1)

- **Régua:** `core/perf.py` (cronómetro por passo, sempre ligado, custo de um teste fora de uma edição);
  `scripts/benchmark.py` secção «Edições»; `scripts/sonda_janela.py` (janela real, `benchmark/janela.md`); com a
  variável `ARQSYNTH_PERF=1` o rodapé mostra os passos mais lentos da última edição.
- **Painéis depois da imagem (H5):** as Propriedades e o Navegador refazem-se depois da imagem seguinte, juntando
  várias edições numa só atualização. Quem lê antes (editores, linhas) força a atualização nesse momento.
- **Olhos e cadeados do Navegador** só se repintam quando uma marca muda (antes: 50–70 ms em cada edição).
- **Exteriores:** a planta de cada parede fica guardada até uma edição a mudar (`IfcModel.forget_room_parts`; tudo
  esquecido ao desfazer ou refazer). As janelas só se reorientam nas paredes mexidas, ou nas que mudaram de
  exterior/interior ou de lado de ambiente (antes: todas as janelas do piso).
- **Cortes estruturais:** cada piso é visto uma vez, não uma vez por parede.

Janela real, edifício médio (0.596 → 0.597):

| Edição | 0.596 | 0.597 |
|---|---|---|
| Pôr uma porta | 305 ms | 100 ms |
| Desfazer | 266 ms | 71 ms |
| Alongar a parede | 319 ms | 107 ms |
| Mover a parede 10 cm | 414 ms | 207 ms |
| Mover uma janela de um grupo | 4 571 ms | 4 302 ms |

**O que sobra, por ordem de peso (próximos passos):**
1. **Triangular com o OpenCascade** (40 ms por parede com vão, 110–150 ms a mover uma parede). `create_shape`
   segura o GIL: em várias tarefas não ganha nada (medido: 41 ms em série, 42–46 ms em 4–8 tarefas). Saídas:
   - um processo de cálculo à parte (Fase 2);
   - ou a malha das paredes simples feita por nós (extrusão − caixas dos vãos, com o `manifold3d` já instalado),
     com testes de igualdade contra o kernel. É a ideia H1 dos programas BIM de código aberto, a começar pela parede.
2. **Edições de grupo:** `element_frame` triangula a parede inteira só para a medir (181× = ~1 s). Calcular a
   moldura a partir dos parâmetros da parede.
3. **`update_external`** ainda 45–57 ms. O que pesa: `kind_of` e `placement` de todos os elementos do piso. Num
   tipo mudado em todas as cópias de um grupo: 924 ms (todos os pisos).
4. **Vista:** `_show_view_marks` + `apply_storey_view` refazem 20 ms em cada edição sem nada ter mudado nelas.

## 4-C. Feito na 0.598 (H1 + H2: as formas simples são nossas; cache por elemento e versão)

Medir primeiro mudou o alvo: a parede simples custa só ~5 ms no OpenCascade. O que pesava era (a) cada vão a mais na
parede (+5 ms cada), (b) as portas e janelas (10–20 ms cada, muitas peças) refeitas sempre que a parede se mexia.

- **Formas próprias** (`ifc/quick_mesh.py`): o elemento cujo corpo é um prisma (parede reta, laje, pilar retangular,
  sapata…) com os vãos (caixas, contornos, malhas dos cortes da estrutura) é feito com o `manifold3d` em números de 64
  bits. O que não é simples (arcos, várias peças, cores por peça) continua no kernel.
- **Versão por entidade** (`IfcModel._stamp_done`): cada entidade IFC tem um número que muda quando uma transação a
  cria, edita ou apaga, e volta atrás ao desfazer.
- **Memória de formas** (`_shape_key` / `_shape_recall` / `remember_shapes`): enquanto as entidades de que a forma é
  feita (corpo, vãos e onde estão, estilos das peças, material) mantêm a versão, a forma não se refaz: põe-se onde o
  elemento está agora. Uma porta que acompanha a parede, um desfazer, um refazer: zero kernel.
- **Biblioteca por conteúdo** (`_shape_lib_get`): uma forma nova feita das mesmas coisas que outra já feita (porta do
  mesmo tipo e medida, cópia de uma parede) reutiliza-a.
- **Segurança:** `ARQSYNTH_KERNEL_ONLY=1` desliga tudo isto. `ARQSYNTH_CHECK_SHAPES=<ficheiro>` refaz no kernel cada
  forma própria, lembrada ou da biblioteca e escreve uma linha por cada diferença; as duas baterias correm com isto
  ligado e o ficheiro tem de ficar vazio.
- **De caminho:** uma janela copiada perdia as cores das peças (os estilos não eram copiados): corrigido.

Armadilhas encontradas pela verificação (para quem mexer aqui):
- `manifold3d.CrossSection` guarda números de 32 bits (0,2 m → 0,200000003): os prismas fazem-se com `Mesh64`.
- Um corte que devia ficar à face (pilar da altura da parede) mas cujos números passaram por uma matriz deixa uma
  «pele» sem espessura: cada corte cresce 1 nm para todos os lados (`GROW`).

Janela real, edifício médio: pôr uma porta 305 → 100 → **57 ms**; desfazer 266 → 71 → **36 ms**; mover uma parede
414 → 207 → **108 ms**; mover uma janela de um grupo 4 571 → 4 302 → **3 226 ms**.

## 4-D. Feito na 0.599

- `update_external`: o que foi escrito em cada parede (`_external_known`) e o que cada elemento é (`_room_kinds`)
  ficam guardados; largam-se os elementos que a edição mudou (`forget_room_parts`) e tudo ao desfazer. 47 → 10–16 ms.
- Símbolos da vista (`_show_view_marks`) depois da imagem (`apply_storey_view(marks_later=True)`); as propriedades
  `_mark_objects` / `_mark_heads` / `_level_geom` refazem-nos na hora se alguém os ler antes.
- `_local_aabb` e `element_frame` pelos cantos do prisma (`quick_mesh.body_points`, `_prism_frame`), sem forma.

Janela real, edifício médio: alongar 98 → **49 ms**; mover uma parede 108 → **58 ms**; desfazer 36 → **27 ms**.
A primeira imagem a seguir custa ~21 ms (12 ms parada).

## 4-E. A lição da 0.602 (2026-11-16)

O dono testou as 0.597–0.599 e não sentiu melhoria. Tinha razão, por duas razões que as medições não viam:

1. **Medi o cenário errado.** 3D, fora do ecrã, 3 241 elementos. Ele trabalha em **planta**, num projeto de 34
   elementos, na janela real. Ali a soma «antes + depois da imagem» era igual à da 0.596, e adiar trabalho criava
   imagens a mais (40 ms cada na janela).
2. **A infraestrutura pesava mais do que o código.** O programa corria em Linux dentro do WSL e a janela era
   transmitida para o Windows: 30 ms por cima de cada pintura, 58 ms na tela 3D. Direto no Windows: 8 e 19 ms.

Regras que ficam:
- Medir na janela real, com o ficheiro e a vista do dono, a **soma** do tempo até a janela sossegar
  (`ab_janela.py`, `frames_janela.py` no scratchpad da sessão; `scripts/sonda_janela.py`).
- Comparar com a versão anterior num worktree, lado a lado.
- Adiar para depois da imagem não é ganho; uma imagem a mais custa caro.
- Em planta, o que pesa são os desenhos 2D (cotas, símbolos, ambientes, junções de corte), não as formas 3D.

Feito na 0.602: arranque direto no Windows; uma imagem por edição; Propriedades da vista, cotas, símbolos, ambientes e
planos de recorte só refeitos quando mudam; junções de corte só à volta do que mudou (`cut_joins._join_again`, com
`ARQSYNTH_CHECK_JOINS` para comparar); filtros de eventos da janela por classe de evento.

## 5. Próximos passos (por peso, medido na 0.599; ver também 4-E)
1. **Edições de grupo (3–7 s).** Medido numa janela movida em 180 cópias: comando 1,4 s (a biblioteca IFC, cópia a
   cópia: `edit_object_placement` recalcula os filhos, 23 matrizes por cópia), `show_object` 360× = 0,45 s, formas
   0,35 s. Caminho: aplicar a edição uma vez e repetir o resultado nas cópias; mostrar as cópias em bloco.
2. **Selecionar (59 ms + 74 ms depois):** o painel de Propriedades reconstrói todos os campos; atualizar só os valores.
3. **Depois da imagem ficam ~25 ms** (símbolos da vista, juntas): cabem num quadro, mas somam-se ao seguinte.
4. **Pôr uma porta de um tipo ainda não feito na sessão:** 10–20 ms no kernel (peças com cor). Fazer as peças da
   caixilharia com `quick_mesh` (várias peças sem união, cor por peça).
5. **Fase 2** (processo de cálculo à parte) só se o que sobra o justificar; **Fase 3** (modelo próprio) só com o dono.
