# Concepção — Arquitetura

Como o módulo novo encaixa no que existe. Os nomes do pedido (Command Engine, Spatial Engine…) são os conceitos; os
nomes dos ficheiros seguem as pastas do projeto (`core` = contas puras, `model` = documento, `ifc` = IFC, `ui` =
janela).

## 1. Camadas

```
ui/concept_mode.py      a aba «Concepção», a tela 2D, as duas colunas, a barra de parâmetros
ui/concept_canvas.py    a tela (QPainter): balões, pegas, relações, cotas — sem contas próprias
        │  chama só comandos registados
        ▼
model/commands.py       MOTOR DE COMANDOS: registo, validação, transação, origem, diário
model/concept_commands.py   os comandos da Concepção e os comandos BIM que ela usa, registados
model/concept_doc.py    a Concepção no documento: guardar, abrir, desfazer (ConceptChange)
model/concept_bim.py    GERADOR BIM: plano de geração, comparação de três estados, execução num só IfcCommand
        │
        ▼
core/concept/           NÚCLEO PURO (sem Qt, sem IFC, sem documento) — o que o ArqSynth CAD pode reaproveitar
    data.py             modelo de dados + formato de intercâmbio «arqsynth-concept» (versão, migração)
    library.py          tipologias e modelos de compartimento
    spatial.py          MOTOR ESPACIAL: regularização ortogonal, restrições, avaliação
    topology.py         limites partilhados, nós, espaços residuais
    axes.py             eixos de composição a partir dos limites
    validate.py         MOTOR DE VALIDAÇÃO: ocorrências geométricas, dimensionais, funcionais
```

Regra: **a interface, os algoritmos, a automação e a IA passam todos por `model/commands.run()`**. Ninguém mexe em
`doc.concept` nem no IFC por fora.

## 2. Motor de comandos (`model/commands.py`)

Um comando registado tem: `id` estável (`concept.space.create`), nome, categoria, versão, esquema dos parâmetros,
pré-condição, função que o executa e, opcionalmente, função de pré-visualização.

```python
result = commands.run(doc, "concept.space.create", {"name": "Sala", "target_area": 25}, origin="manual")
result.ok, result.created, result.changed, result.removed, result.data, result.error
```

- **Validação** antes de tudo: tipos, obrigatórios, enumerações, mínimos e máximos, chaves a mais recusadas.
- **Transação**: tudo o que o comando executar no documento fica **um** passo de desfazer; se falhar a meio, o que
  já tinha feito é desfeito (`Document.rollback_to`) e o resultado diz porquê. Dentro de um `IfcCommand` continua a
  valer o retrocesso do IfcOpenShell.
- **Pré-visualização**: `commands.run(..., preview=True)` valida, verifica a pré-condição e devolve o que o comando
  faria, sem tocar no documento.
- **Origem**: `manual`, `rule`, `spatial`, `macro`, `automation`, `event`, `local_language`, `ai_cache`,
  `ai_external`. Fica no diário (`doc.command_log`, em memória, e num ficheiro local quando ligado).
- Os comandos antigos (`doc.execute(IfcCommand…)`) continuam a funcionar sem mudança; o motor é uma camada por cima,
  e os comandos BIM que a geração usa ficam também registados (`bim.walls.create`…).
- O MCP ganha duas ferramentas — `commands` (lista) e `command` (executa) — para a IA usar os mesmos comandos.

## 3. Modelo de dados (`core/concept/data.py`)

Um **compartimento conceptual** é um objeto com identidade (uid), não uma forma desenhada.

| Entidade | Para quê |
|---|---|
| `ConceptProject` | o contentor: tipologia, modo (livre / dimensionado), referencial local, perfil de geração |
| `ConceptSpace` | o compartimento: intenção (áreas, mínimos, proporção, requisitos), esboço, geometria regular, bloqueios |
| `Zone` | zona funcional (com zona-mãe: hierarquia) |
| `Relation` | ligação entre dois compartimentos (comunicação, adjacência, proximidade, separação…) |
| `Site` | limite de implantação (retângulo no MVP) |
| `BoundaryRule` | a classificação de um limite: parede, porta, virtual… |
| `Profile` | perfil de geração: tipos de parede, alturas, porta, tolerâncias, pesos |
| `Link` | ligação a um elemento BIM gerado: de onde veio, regra, revisão, estado, fotografia do que foi gerado |
| `Variant` | uma disposição guardada, para repor |

**Intenção e geometria ficam separadas** em cada compartimento:

| Grandeza | Onde vive |
|---|---|
| área pretendida | `target_area` (nunca é substituída pelo resultado) |
| área do balão | calculada do esboço (`sketch`) |
| área regular | calculada do retângulo regularizado (`rect`) |
| área útil prevista | retângulo menos meia espessura das paredes de cada lado |
| área útil medida | lida do `IfcSpace` gerado (`Qto_SpaceBaseQuantities`) |

**Gravação.** No ficheiro ao lado do IFC (`.arqsynthbim`), chave `concept`, com
`{"format": "arqsynth-concept", "version": 1, …}`. Ao abrir: versão mais velha é migrada passo a passo; versão mais
nova do que o programa é lida no que se conhece e **o resto é guardado tal como veio** (`extra`), para não se perder
ao gravar. O mesmo dicionário é o formato de intercâmbio para o ArqSynth CAD.

**Desfazer.** `ConceptChange` guarda o antes e o depois (só do que mudou) e marca `__concept__`.

## 4. Motor espacial (`core/concept/spatial.py`, `topology.py`)

Sem IA e sem aleatoriedade: os compartimentos são sempre percorridos pela mesma ordem (prioridade, depois uid).

1. **Retângulo de partida** de cada compartimento (o desenhado; ou a envolvente do balão, levada à área pretendida).
2. **Alinhamento**: as coordenadas das arestas são agrupadas dentro da tolerância; os bloqueados são âncoras.
3. **Sobreposições pequenas** são resolvidas levando a aresta comum ao meio; as grandes são **conflito**.
4. **Implantação**: o que sai fora por pouco é encostado; o resto é conflito.
5. **Ajuste de área** só por arestas livres e só em compartimentos não bloqueados.
6. **Topologia**: limites partilhados, limites exteriores, nós (L, T, X), espaços residuais.
7. **Verificação** das restrições obrigatórias, separada da **avaliação** (pesos normalizados).

Resultado com estado explícito: `valid`, `partial`, `invalid`, `undetermined`. Uma restrição obrigatória nunca é
relaxada em silêncio: aparece como ocorrência.

## 5. Gerador BIM (`model/concept_bim.py`)

Sequência: esboço → regularização → geometria aprovada → eixos → BIM.

- **Plano de geração** (sem tocar no modelo): paredes (um troço por limite entre dois nós, juntando os que seguem
  em linha com o mesmo tipo e sem cruzamento), separações de ambientes (limites virtuais), portas (uma por relação
  de comunicação), ambientes (um por compartimento), eixos.
- **Comparação de três estados** por elemento e por propriedade: o que foi gerado da última vez (`Link.base`), o que
  o BIM tem agora, o que a Concepção propõe agora.
  - proposta = última geração → não se toca (as mexidas manuais ficam);
  - BIM = última geração e proposta diferente → atualiza-se o elemento **no lugar** (mesmo GlobalId);
  - os três diferentes → **conflito**: fica o BIM e a validação diz qual a propriedade (`bim_conflict`).
- **Execução**: um só `IfcCommand` (paredes com `_make_wall`, portas com `add_opening`, separações, ambientes,
  proveniência em `ArqSynth_Concepcao`) + eixos + ligações, tudo um passo de desfazer.
- **Estados de cada elemento gerado**: associativo, associativo com alterações manuais, bloqueado, independente —
  e «apagado no modelo» (nunca refeito sem ordem: `bim_deleted`).
- **Atualizar no lugar**: uma parede que a Concepção mexeu é levada ao eixo novo (`_reset_axis`), solta dos
  encontros antigos e unida de novo (`_join_end`, `ifc.rejoin`); mantém o GlobalId, as portas e o que lhe está
  cotado. Recusas (uma porta ficaria de fora) ficam no relatório (`refused`) e tentam-se na geração seguinte.
- **Sem nada para fazer** não há passo de desfazer nem sobe a revisão.
- **Caminho de volta** (`adopt`): parede movida de lado → lados dos compartimentos; tipo mudado → regra do limite;
  porta movida ao longo da parede → posição da relação; nome do ambiente → nome do compartimento. O que não se
  consegue ler (parede rodada, só o comprimento, altura, porta noutra parede) é dito e fica como alteração manual.
- **Custo** (medido, 2026-12-08, WSL): casa T3 0,8 s a gerar e 0,1 s a gerar de novo sem mudanças; 100
  compartimentos 3,4 s e 0,3 s. Para isto as regiões dos ambientes de um piso passaram a ser calculadas uma vez
  por comando (`core/rooms.region_at`, `IfcModel.update_spaces`) — melhoria que serve todo o programa — e a
  posição de uma porta lê-se sem medir a parede inteira (`IfcModel.filling_place`).

## 5a. Janelas (`core/concept/windows.py`) — 0.662

Regras determinísticas, no núcleo (sem Qt nem IFC). **Não são uma verificação**: não comprovam iluminação natural,
ventilação, conforto nem regulamentos, e a interface diz isso.

- **Entrada:** a Concepção, a topologia, o tamanho de cada tipo de janela (`size_of(key) → largura, altura,
  peitoril`, dado pelo catálogo em `model/concept_bim.window_size_of`), a espessura das paredes e os vãos das
  portas (`concept_bim.door_spans`). **Saída:** `place(...) → (janelas, ocorrências)`.
- **Quem:** `wants(concept, space)` — compartimento interior, com `daylight`, e um tipo de janela (o seu, `window`,
  ou o do perfil; os dois vazios = nenhuma).
- **Fachadas:** `facades()` — as fronteiras do compartimento que são parede para fora ou para um espaço exterior.
  Um espaço aberto (sem parede) não é fachada.
- **Quantas:** `count_wanted()` — `window_count` do compartimento, ou
  `ceil(window_ratio × área útil × (1 − area_tolerance) / (largura × altura))`, no mínimo 1.
- **Onde:** em cada fachada, os troços livres (`_free`): fora dos cantos (`window_corner` + meia espessura da
  parede exterior) e das portas (± `window_gap`). As fachadas ordenam-se por: virada ao lado preferido
  (`orientation` do compartimento, ou `window_orientation` do perfil; `facing()` usa o norte do terreno), depois o
  troço livre mais comprido, depois o identificador da fronteira. As janelas repartem-se por igual no troço
  (`_spread`), nunca a menos de `window_gap` umas das outras; as que não cabem numa fachada vão para a seguinte.
- **Identidade:** `"<compartimento>#w<índice>"`, pela ordem acima — a origem (`Link.source`) do elemento gerado.
- **Ocorrências** (categoria «função»): `window_too_tall` (peitoril + altura não cabem na parede),
  `window_no_facade`, `window_no_room` (nenhum troço livre chega para a largura), `window_fewer` (aviso se o número
  foi pedido pelo arquiteto, nota se foi calculado).
- **Quem chama:** `concept_bim.check()` (validação), a tela (`ConceptCanvas._planned_windows`, para as desenhar
  antes de gerar), `concept_bim.plan()` (o plano de geração) e `window_share()` (n.º, área de vão, parte da área
  útil — a linha «Janelas previstas» das propriedades).
- **No gerador** (`plan` / `generate`, passo 6b): como as portas — `Link` do tipo `window` com a fotografia do que
  foi gerado (posição, tipo, compartimento), comparação de três estados, atualizar no lugar (`move_filling`,
  `_retype_window`), trocar por uma nova quando muda de parede, recusar e dizer quando o sítio está ocupado por
  outra coisa (`_taken` → `occupied`). O lado de fora da janela é a face oposta ao compartimento.
- **Não há caminho de volta:** `adopt()` devolve as janelas mexidas à mão na lista do que não leu (D40).

## 5b. Laje de piso e pavimentos (`core/concept/floors.py`) — 0.663

Regras determinísticas, no núcleo (sem Qt nem IFC), no referencial da Concepção. **Não são um dimensionamento**: a
laje tem a espessura do tipo escolhido, e a interface diz isso.

- **As paredes** (`bands()` → `topology.wall_boxes`): o retângulo onde cada parede gerada fica — centrado no seu
  limite, com a espessura do tipo, as pontas onde a regra dos cantos as deixa (`topology.wall_ends`, D50). O
  gerador põe as paredes do modelo exatamente aí (passo 4b), por isso os pavimentos acertam nas faces.
- **A laje** (`slabs()`): a união dos retângulos dos compartimentos interiores e das paredes que lhes tocam; uma
  laje por parte (a maior primeiro, `slab#<n>`), com os pátios fechados (≥ `MIN_AREA`) como furos. Os espaços
  exteriores ficam de fora.
- **O pavimento** (`floors()`): o retângulo do compartimento menos as paredes; a maior parte que sobra
  (`<compartimento>#f`). Nada sobra → `floor_no_room` (aviso, categoria «função»).
- **O acabamento** (`finish_of()`): o do compartimento (`Space.floor`: um dos acabamentos, ou `"none"`); senão o do
  perfil (`Profile.floor`: `"auto"` → `BY_USE` pelo uso do compartimento, um acabamento, ou `""` nenhum); espaço
  exterior: só o seu.
- **Contornos** canónicos (`_ring`: sentido direto, a partir do canto mais baixo à esquerda, sem cantos a meio de um
  lado), guardados numa lista plana (`pack` / `unpack`) e comparados pela área da diferença simétrica (`same`).
- **No gerador** (`plan` → `lying()`; `generate` passos 8 e 9): `Link` do tipo `slab` (fotografia: contorno
  pretendido `shape_w`, tipo `key`, compartimentos `rooms`; e o que o modelo tem, `shape` e `type`) e `floor`
  (`shape_w`, `key` = acabamento; `shape`, `finish`). Comparação de três estados por «geometria» e «tipo»; atualizar
  no lugar (`set_slab_outline`, `set_element_type` — o topo fica; `set_flooring`, `set_covering_outline`). A laje
  nasce com `add_slab_outline(tipo, contorno, nível − espessura, …, furos)` e o pavimento com
  `add_flooring(contorno, nível, …, acabamento)`. A laje só entra no plano quando se gera a planta toda.
- **Não há caminho de volta:** `adopt()` devolve a laje e os pavimentos mexidos à mão na lista do que não leu (D49).

### A regra dos cantos das paredes (`topology.wall_ends`) — 0.663

Num sítio onde paredes se encontram: se uma passa direita, as outras param nas faces dela; senão a mais grossa
(em igualdade, a primeira de `wall_runs`) enche o canto até à face de fora da mais grossa que lhe chega de través,
a que está em linha com ela começa onde ela acaba e as de través param nas faces dela. Em `generate` as paredes
continuam a ser feitas e ligadas como antes (`_make_wall`, `_join_end`, `ifc.rejoin`, com `_meeting` e `_in_line`
para não refazer um canto já cheio); no passo 4b cada parede gerada (não as movidas à mão) é levada às pontas da
regra (`set_wall_end`). Uma parede que a Concepção encurta e que tem portas ou janelas geradas que ficariam de fora
solta-as primeiro (`release`) e elas voltam a ser feitas onde vão (D51).

## 5c. Portas e janelas postas à mão, várias paredes (0.664)

- **Janelas** (`core/concept/windows.py`): um compartimento com `window_manual` tem as janelas de `window_places` — `[[lado, fração 0…1]…]`, limpas por `data.clean_places`. `place(…, by_hand, moving)` põe-nas com `_by_hand`: cada uma no seu lado, o mais perto possível de onde foi posta, livre do canto (`HAND_CORNER`), das portas e das outras (`HAND_GAP`); `moving` diz qual está a ser arrastada (é posta por último: cede às outras). O que não tem parede fica por fazer e dá a ocorrência `window_place_lost`. Auxiliares: `side_line`, `side_of`, `place_of`, `places_now` (as janelas das regras como sítios à mão), `nearest_facade`, `settled` (o sítio onde ficou de facto).
- **Portas** (`model/concept_bim.py`): `door_segs` (as paredes onde a porta de uma relação pode estar), `door_place` (a parede e a fração mais perto de um ponto), `door_seat` (usa `Relation.seg` enquanto essa parede existir; senão a mais comprida). `adopt` passa a ler também a parede de uma porta mudada no modelo.
- **Comandos** (`model/concept_commands.py`): `concept.door.place {boundary, position}`, `concept.window.place {room, index?, x,y | side,t}`, `concept.window.remove {room, index}`, `concept.window.auto {uids}`; `concept.boundary.set` com `keys` e `kind: "keep"`; `concept.relation.update` com `seg`. Cada um é um passo de desfazer.
- **Tela** (`ui/concept_canvas.py`): `_doors` (onde cada porta fica agora) e `_windows`; `_hit_opening` apanha a porta ou a janela antes da parede; arrastar mostra a tentativa (`_door_trial`, `_window_trial`) com as distâncias aos cantos (`_paint_clearances`) e só ao largar pede o comando; as ferramentas `door` e `window` mostram a pré-visualização (`_tool_preview`). A seleção passa a ter `boundaries` (várias paredes) e `pane` (a janela escolhida — não `window`: um campo com esse nome tapa `QWidget.window()` e a janela principal rebenta à primeira tecla). `walls(which)` / `select_walls` dão todas, as exteriores, as interiores.
- **Identidades na geração:** as mesmas de antes (`<compartimento>#w<n>` e o uid da relação) — por isso uma porta ou janela mudada de sítio é **a mesma** no modelo, movida.

## 5d. Para onde a porta abre (0.665)

- **Regras** (`core/concept/doors.py`, sem Qt nem IFC): `rule_of(concept, building)` (a regra: `IN` habitação, `EXITS_OUT` edifício público — do perfil, senão da tipologia), `rank(space)` (quanto um compartimento é «de chegada»), `into(concept, rel, seg, rule)` (para que compartimento abre), `hinge(…)` (a ombreira da dobradiça: a mais perto de uma parede desse compartimento), `swing(…)` → `Swing(into, sign, hinge, into_by_hand, hinge_by_hand)`, `leaf(seg, centre, width, swing)` (os três pontos da folha em planta: dobradiça, batente, ponta da folha aberta), `flipped(…, what)` (o que fica na relação ao virar).
- **Dados** (`core/concept/data.py`): `Relation.opens` (uid do compartimento ou exterior; vazio = regra), `Relation.hinge` (`lo` / `hi`; vazio = regra), `Profile.door_swing` (vazio = pela tipologia; `in`; `exits_out`), `Space.occupancy` (já existia).
- **Geração** (`model/concept_bim.py`): `door_rule`, `door_swing`; cada porta pedida leva `swing_w` (o que a Concepção quer, «compartimento:ombreira»), `hinge_w` e `opens_w` (pontos no mundo); a porta nova nasce com o `side` certo (`_door_side`) e é acertada na mão por `_turn_door`; a existente é virada no sítio. A base da ligação guarda `swing` (lado e mão lidos do modelo por `ifc.door_swing`) e `swing_w`. `adopt` lê `ifc.door_swing_points` e escreve `opens` / `hinge` só onde o modelo difere da regra.
- **Convenção medida no modelo** (`ifc/edit.py`): `side = −1` abre para +y do referencial da parede; mão esquerda com `side −1` tem a dobradiça na ombreira de x menor; `flip_door(guid, hinge, side)` vira sem refazer a porta.
- **Comandos:** `concept.door.flip {relation, what}`; `concept.relation.update` aceita `opens` (só um dos dois lados da relação) e `hinge`; `concept.profile.set {door_swing}`.
- **Tela e coluna:** `ConceptCanvas._swings` (calculado em `refresh`), `_paint_door(…, swing)`, as setas `_flip_points` / `_flip_at` / `_paint_flips` (só com «Selecionar» e uma porta escolhida), `swing_chosen()`; na coluna, `relation_swing`, `door_flips`, `profile_door_swing`, `room_occupancy`.

## 5e. Mobiliário do estudo (AutoFurnishing, modo conceptual) — 0.683

Especificação em `docs/ARQSYNTH_AUTOFURNISHING.md` («Modo conceptual»). Na Concepção fica só o que é dela:

- **Dados** (`core/concept/data.py`): `Space.furnish` — o estudo guardado pelo compartimento (peças e espaços de uso como contornos em metros a partir do seu canto, o que não teve lugar, a assinatura do compartimento para que foi feito). Vazio não é escrito no ficheiro: um projeto sem estudo grava-se como antes.
- **Leitura e estudo** (`model/concept_furnish.py`): `read` (compartimento → `core.furnish.room.Room`, com `floors_core.bands`, `door_seat`, `doors_core.swing`/`leaf`, `windows_of`), `study`, `states` (em dia / desatualizado), `issues` (para `concept_bim.check`), `shown` (o que o quadro desenha), `generated` (compartimento → ambiente do BIM).
- **Comandos** (`model/concept_furnish_commands.py`): `concept.furnish`, `concept.furnish.clear`, `concept.furnish.state`, `concept.furnish.to_bim` (chama `doc.furnish.rooms` por `commands.call`, na mesma transação).
- **Validação**: `furnish_unfit` (aviso, função) e `furnish_stale` (informação). Só existem em compartimentos com estudo.
- **Tela e coluna**: `ConceptCanvas._furniture` (calculado em `refresh`, só quando há estudos), `_paint_furniture` (por baixo do nome do compartimento), `_piece_at` (nome da peça sob o rato); `ConceptMode.furnish` / `furnish_clear` / `furnish_bim`, botão «Mobilar o estudo» na barra de parâmetros, três entradas em «Mais»; `furnish_words` nas propriedades do compartimento. Os textos estão em `core/automation/texts.py`.

### O núcleo de geometria e o Windows (`ifc/kernel.py`) — 0.664

`kernel.call(fn)` envolve as três chamadas ao núcleo do IfcOpenShell (`geom.iterator`, `initialize`, `create_shape` em `ifc/model.py`): repete quando o erro diz que o Windows bloqueou uma biblioteca, e levanta `KernelBlocked` (código `kernel_blocked`, texto `lib.kernel_blocked`) quando o bloqueio se mantém. `kernel.warm()` (chamado em `app._read_ahead`) carrega as bibliotecas num processo à parte ao abrir. `IfcCommand.do` desfaz o passo do IFC quando as formas falham (`_back_out`), para o comando por nome poder dizer com verdade «o documento ficou como estava».

## 6. Interface (`ui/concept_mode.py`, `ui/concept_canvas.py`)

O padrão do ArqSynth Presentation, sem refazer a janela:

- **Entrada**: ícone «Concepção» na barra da esquerda (`MODULES`, `MainWindow.set_module`) → abre a aba fixa
  «Concepção» (`view_tabs.CONCEPT`, antes da do Presentation) e troca as colunas; o mesmo ícone fecha-a. As colunas
  do BIM voltam com a largura que tinham (`ConceptMode.enter` / `leave`); a janela não cresce.
- **Tela** (`ConceptCanvas`, QPainter puro — nenhum 3D enquanto se organizam compartimentos): grelha de 1 m e
  escala, limite do terreno e norte, zonas por trás, compartimentos (bolha, forma livre ou retângulo; nome, área
  útil / área pretendida, cadeado, marca de «alterado à mão»), fronteiras como vão ser geradas (parede com a sua
  espessura, parede exterior, separação aberta), portas, relações com a cor do estado (cumprida / por cumprir).
  - A tela **só pede**: cada alteração sai como um comando (`asked(id, params)`) que o `ConceptMode.run` corre com
    `commands.run(..., origin="manual")` — exatamente o que uma automação ou uma IA correria.
  - O que está por baixo do rato, onde um lado apanha o dos vizinhos e como estica uma pega vêm de
    `core/concept/sketching.py` (sem Qt, com testes próprios).
  - (0.664) Portas e janelas arrastam-se ao longo das paredes (saltos de 5 cm; Ctrl: sem saltos); Shift + clique junta paredes; uma caixa sem nenhum compartimento inteiro lá dentro escolhe as paredes que cruza; Ctrl+A com uma parede escolhida escolhe todas.
  - Gestos: clique escolhe (Shift junta), arrastar move (Ctrl: sem apanhar os vizinhos), pegas esticam, caixa
    escolhe vários, roda do rato aproxima, botão do meio ou Alt+arrastar desloca, F enquadra, setas movem 10 cm
    (Shift: 1 cm), Delete apaga, Esc / botão direito volta a Selecionar.
  - Um compartimento da biblioteca **arrasta-se** da lista para a tela (`LibraryTree.mimeData` →
    `dragEnterEvent` / `dropEvent`), ou clica-se na lista e depois na tela (fica «na mão» até Esc).
- **Coluna da esquerda** (`ConceptPanel`, 270 px): tipologia, pavimento, modo Livre / Dimensionado, biblioteca e
  programa (área recomendada, colocados / previstos), totais, a nota «valores recomendados — não são valores
  legais», zonas (Nova zona, Atribuir, Cor…, Apagar, Escolher os compartimentos da zona).
- **Coluna da direita** (`ConceptSide`): propriedades do que está escolhido (perfil de geração — com o tipo de
  janela, a área de vão pretendida, os afastamentos e a orientação (0.662) —, um compartimento — com «Luz
  natural», o tipo, o número e a orientação das janelas e a linha «Janelas previstas» —; desde a 0.663 o perfil tem
  também **Laje de piso** e **Pavimento** com a nota «não é um dimensionamento estrutural», e o compartimento o seu
  **Pavimento** e a linha «Pavimento previsto»; vários, uma relação, uma fronteira — ou várias paredes, com os botões Todas / Exteriores / Interiores e o tipo de parede para todas (0.664) —, uma janela (0.664: de que compartimento, virada para onde, à mão ou automática, Ver o compartimento, Repor as janelas automáticas, Apagar)), a lista da validação (um clique mostra onde) e a lista dos elementos gerados
  com o seu estado (associado, alterado à mão, bloqueado, independente, apagado no modelo) e os botões Bloquear,
  Independente, Associar e Desligar.
- **Barra de parâmetros** (`ConceptMode.context_items`): Selecionar, Compartimento, Forma livre, Relação (com o
  tipo), Porta e Janela (0.664), Terreno · Regularizar, Validar, Gerar BIM · Ver no 3D · Mais (Gerar só a seleção, Atualizar a partir do
  BIM, variantes, enquadrar, mostrar relações / grelha, exemplo T3, limpar).
- **Rodapé**: compartimentos e área bruta, área útil pretendida, quantos por regularizar, erros e avisos, geração
  n.º e elementos gerados.
- **Atualização**: a tela redesenha-se logo; as colunas e a validação refazem-se numa volta do ciclo de eventos
  (`refresh_soon`), para um arrasto não refazer listas a cada passo.
- **Gerar** pergunta só quando a geração tiraria do modelo elementos gerados (paredes, portas, janelas, ambientes,
  laje, pavimentos); «Não» não toca em nada.
## 7. O que fica preparado e não feito

IA (adaptador, cache, custos), gravador de automações, alternativas automáticas, modos angular e orgânico, vários
pisos, integração efetiva com o ArqSynth CAD; do §18.6, tetos falsos, coberturas, revestimentos, rodapés,
mobiliário, equipamentos e estruturas (os tipos de ligação novos entram em `data.LINK_KINDS`, como `slab` e
`floor`). O formato e o motor de comandos já os admitem; ver o
[roteiro](CONCEPCAO-ROTEIRO.md).
