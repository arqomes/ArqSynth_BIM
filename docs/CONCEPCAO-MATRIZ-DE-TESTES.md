# Concepção — Matriz de testes (0.665.0, 2026-12-09)

Tudo o que está nesta página foi **corrido de facto** na data de cada versão — até à 0.663 no WSL (Ubuntu 24.04,
Python 3.12, a janela com `QT_QPA_PLATFORM=xcb`); na 0.664 os testes sem janela no Windows (Python 3.13) e a
janela no WSL; na 0.665 os testes sem janela no Windows e a janela no WSL. Onde um critério não
está coberto, está escrito. Nenhum número foi estimado.

## Resultado das baterias — 0.665.0 (a porta abre sozinha para o lado certo)

| Bateria | Onde correu | Resultado |
|---|---|---|
| Todos os testes automáticos do programa (`unittest discover`) | Windows, pasta de trabalho (com o trabalho por gravar de outra sessão) | **1747 testes, 0 falhas** (9 saltados, como antes), 1 329 s. Mais 36 do que na 0.664 (1711): 35 são desta versão (28 + 7); o outro não é da Concepção (há trabalho de outra sessão por gravar na pasta). |
| As baterias da Concepção e dos comandos | Windows, pasta de trabalho | **324 testes, 0 falhas**, 144 s (comandos, MCP, núcleo, geração, tela e coluna, portas, pavimentos, à mão, janelas, núcleo de geometria). |
| A janela, só a Concepção (`concept_tab_flow`) | WSL | **21 verificações, 0 falhas**, à primeira corrida (nova: `concepcao_porta_abre_sozinha`). Correu com a bateria sem janela a correr ao mesmo tempo no Windows. |
| A janela, todos os percursos (`gui_smoke.py`) | — | **Não repetida nesta versão** |
| «Verificar Windows» (`scripts/verificar_windows.py`) | Windows | passa |

### O que os testes novos cobrem (0.665)

| Ficheiro | Testes | O quê |
|---|---:|---|
| `tests/test_concept_doors.py` | 28 | **as regras, sem modelo** (para dentro do compartimento servido; o grau dos usos; dois compartimentos iguais; a folha à parede mais próxima — a do compartimento para onde abre; a entrada; o edifício público: exterior, pátio, lotação 50 / 51; a regra pelo perfil e pela tipologia; o que é posto à mão fica; virar e voltar), **os comandos** (`concept.door.flip`, os erros, um passo de desfazer, `opens` / `hinge` na relação, `door_swing` no perfil, a folha a acompanhar a porta) e **o modelo** (as 11 portas da casa geradas como a regra diz; a porta perto do canto; virada = a mesma porta, mesmo GUID; edifício público = 2 portas viradas; a porta virada no modelo é respeitada e adotada; a porta movida no modelo fica a abrir como estava; as portas geradas pela versão anterior são viradas) |
| `tests/test_concept_board.py` | +7 (29) | a tela e a coluna com o rato, fora do ecrã: cada porta desenhada como abre; a folha muda de parede **enquanto** se arrasta; as duas setas (onde estão, o que dizem, o clique, um passo de desfazer cada, um arrasto começado numa seta não faz nada, só com «Selecionar»); a pré-visualização da ferramenta Porta; a regra do edifício público na tela; na coluna «Abre para…», Lado / Dobradiça / Automático, «Portas abrem», «Lotação (pessoas)» (80; texto que não é número) |
| `tests/test_concept_bim.py` | 2 acertados | a porta que acompanha a parede tem agora a sua abertura (`swing`); adotar uma porta movida no modelo deixa a Concepção e o modelo de acordo |
| `tests/gui_smoke.py` `concept_tab_flow` | +1 | `concepcao_porta_abre_sozinha`: clicar na porta, a coluna, as setas, arrastar (a folha acompanha), clicar na seta do lado, «Gerar BIM» (a mesma porta, virada no modelo), «Automático», «Gerar BIM», Ctrl+Z cinco vezes |

**Não coberto (0.665):** o Windows nativo com a janela; o aspeto das setas noutros temas e escalas; o desempenho não foi medido de novo (a tela calcula a abertura de cada porta em cada atualização: contas simples, sem geometria do modelo).

## Resultado das baterias — 0.664.0 (portas e janelas à mão, várias paredes, bloqueio do Windows)

| Bateria | Onde correu | Resultado |
|---|---|---|
| Todos os testes automáticos do programa (`unittest discover`) | Windows, pasta de trabalho (com o trabalho por gravar de outra sessão), antes da correção do campo `window` → `pane` | **1711 testes, 0 falhas** (9 saltados), 1 314 s. 68 eram novos |
| As baterias da Concepção e dos comandos, depois dessa correção (à mão 35, tela 22, núcleo de geometria 12, projeto, janelas, pavimentos, núcleo, comandos, MCP) | Windows, pasta de trabalho | **289 testes, 0 falhas**, 123 s |
| A janela, só a Concepção (`concept_tab_flow`) | WSL, pasta de trabalho | **20 verificações, 0 falhas** (nova: `concepcao_portas_janelas_e_paredes_a_mao`). **À primeira corrida: 1 falha** — a tela tinha um campo `window` que tapava `QWidget.window()`; corrigido e repetido |
| A janela, todos os percursos (`gui_smoke.py`) | — | **Não repetida nesta versão** (45 minutos). Mudou código comum (`IfcCommand.do`, as chamadas ao núcleo de geometria): coberto pelos testes sem janela, não pela janela |
| «Verificar Windows» (`scripts/verificar_windows.py`) | Windows | passa (com «o motor de geometria (as formas de várias paredes de uma vez)») |

### O que os testes novos cobrem (0.664)

| Ficheiro | Testes | O quê |
|---|---:|---|
| `tests/test_concept_places.py` | 35 | janelas à mão (ficam onde foram postas; mínimos de 5 e 10 cm; a que se move cede; vão com o compartimento; o que deixa de caber é dito), portas (posição, parede, entrada noutra parede), os comandos novos e os seus erros, várias paredes com um tipo num passo, e no modelo: **o mesmo elemento movido** (mesmo GUID) |
| `tests/test_concept_board.py` | 22 | a tela e a coluna com o rato, fora do ecrã: Shift + clique, retângulo, Ctrl+A, Todas / Exteriores / Interiores, arrastar porta e janela, ferramentas Porta e Janela, Delete, a página da janela, o tipo para todas com um Ctrl+Z; nenhum campo tapa uma função do Qt |
| `tests/test_kernel.py` | 12 | o bloqueio **simulado**: repete só nesse erro, desiste ao fim das esperas, o comando falha por inteiro (nenhuma parede fica no IFC), a mensagem é a do texto em português, e a seguir funciona |
| `tests/gui_smoke.py` `concept_tab_flow` | +1 | na janela real: porta arrastada 60 cm, janela arrastada 50 cm («Posta à mão»), 20 paredes interiores com um tipo num passo, «Gerar BIM» = 2 elementos atualizados, 0 novos, 0 removidos, os mesmos GUID; Ctrl+Z três vezes: tudo como estava |

**Não coberto (0.664):** o bloqueio verdadeiro do Windows (não se reproduz a pedido); o cursor em forma de mão; «Ver no 3D» depois de mover (vê-se pelos GUID e pelas posições, não por imagem); a janela no Windows nativo; o desempenho não foi medido de novo (a geração não mudou; arrastar calcula as janelas de um compartimento a cada movimento do rato).

## Resultado das baterias — 0.663.0 (laje de piso e pavimentos)

| Bateria | Onde correu | Resultado |
|---|---|---|
| Todos os testes automáticos do programa (`unittest discover`) | pasta de trabalho (com o trabalho por gravar de outra sessão), antes dos últimos retoques de texto | **1643 testes, 0 falhas**, 1 213 s. 39 são novos (`tests/test_concept_floors.py`) |
| A janela, só a Concepção (`concept_tab_flow`) | pasta de trabalho | **19 verificações, 0 falhas** (nova: `concepcao_gera_laje_e_pavimentos`) |
| A janela, todos os percursos (`gui_smoke.py`) | — | **Não repetida nesta versão** (45 minutos): só mudaram ficheiros da Concepção e textos, nenhum código comum. Valem os números da 0.661, abaixo |


| Bateria | Onde correu | Resultado |
|---|---|---|
| Todos os testes automáticos do programa (`unittest discover`) | sobre **exatamente o que foi gravado** nesta versão | **1604 testes, 0 falhas**, 1 188 s. 37 são novos (`tests/test_concept_windows.py`) |
| Os mesmos, na pasta de trabalho (com o trabalho por gravar de outra sessão), antes dos últimos retoques de texto | pasta de trabalho | 1604 testes, 0 falhas, 1 185 s |
| Os testes da Concepção, depois dos últimos retoques (janelas 37, projeto 61, núcleo 60, comandos 19, MCP 4 e 9) | pasta de trabalho | 190 testes, 0 falhas, 55 s |
| A janela, só a Concepção (`concept_tab_flow`) | sobre exatamente o que foi gravado | **18 verificações, 0 falhas** (nova: `concepcao_gera_janelas`) |
| A janela, todos os percursos (`gui_smoke.py`) | — | **Não repetida nesta versão** (45 minutos): só mudaram ficheiros da Concepção e textos, nenhum código comum. Valem os números da 0.661, abaixo |

O que se segue até «Janelas geradas» é o registo da 0.661.0 (etapas A a D); os testes que cita continuam a passar
(estão dentro dos 1604).

- «núcleo» = `tests/test_concept_core.py` · «projeto» = `tests/test_concept_bim.py` · «comandos» =
  `tests/test_commands.py` · «MCP» = `tests/test_command_mcp.py` · «janela» = o percurso `concept_tab_flow` de
  `tests/gui_smoke.py`, feito com o rato e o teclado na janela real.

## Resultado das baterias — 0.661.0

| Bateria | Onde correu | Resultado |
|---|---|---|
| Todos os testes automáticos do programa (`unittest discover`) | sobre **exatamente o que foi gravado** nesta versão (sem o trabalho por gravar de outra sessão que está na mesma pasta) | **1567 testes, 0 falhas**, 1 173 s. 144 são novos: comandos 19, núcleo 60, projeto 61, MCP 4 |
| Os mesmos, na pasta de trabalho (com o trabalho da outra sessão), antes dos últimos retoques da interface | pasta de trabalho | 1565 testes, 0 falhas, 1 148 s |
| A janela, só a Concepção (`concept_tab_flow`) | sobre exatamente o que foi gravado | **17 verificações, 0 falhas** |
| A janela, todos os percursos (`gui_smoke.py`) | pasta de trabalho | 752 verificações: **743 passam, 9 falham — nenhuma da Concepção** (45 minutos) |
| A janela, todos os percursos, **sem este trabalho** (para comparar) | cópia da pasta sem as alterações da Concepção | 736 verificações: 726 passam, 10 falham — as mesmas 9 e mais uma instável (`ver_enquanto_le_o_ifc`) |

As 9 verificações da janela que falham **com e sem** este trabalho (não foram tocadas nem corrigidas aqui):
`escolher_dentro_do_comando`, `plano_de_trabalho_e_rodar_xyz` (a fita a 1536 px), `edicao_rapida_tab`,
`faces_sozinhas`, `terreno_dxf`, `copiar_porta_na_parede`, `rodar_copiar_em_serie`, `paineis_cabem_nas_colunas` (a
Biblioteca com 277 px numa coluna de 270) e `janela_nao_cresce` (a janela cresce 10 px depois de «nota_nova»).
Três delas (`escolher_dentro_do_comando`, `faces_sozinhas`, `terreno_dxf`) passam quando o seu percurso corre
sozinho, com e sem este trabalho, e também logo a seguir ao percurso da Concepção: falham só na bateria longa.

## Os 30 critérios de aceitação (§29 do pedido)

| # | Teste | Resultado obrigatório | Onde se verifica | Resultado |
|---|---|---|---|---|
| 1 | Criar compartimentos | Objetos conceptuais reais com identificadores únicos | projeto `Rooms.test_from_the_library`, `test_refusals`; janela `concepcao_coloca_da_biblioteca`, `concepcao_desenha_compartimento` | Passa |
| 2 | Arrastar elementos da biblioteca | Criação imediata na tela | janela `concepcao_arrasta_da_biblioteca` (os eventos de arrastar e largar entregues à tela; o gesto do rato do sistema não se consegue automatizar) | Passa |
| 3 | Desenhar um balão livre | Preservação da forma e dados conceptuais | projeto `Rooms.test_drawn_free_and_then_given_numbers`, `Kept.test_saved_and_opened` (o esboço volta igual); núcleo `Engine.test_bubbles_and_free_shapes`, `Sketching.test_a_line_drawn_by_hand` | Passa |
| 4 | Alterar área pretendida | Atualização da informação associada | janela `concepcao_propriedades`; núcleo `Engine.test_the_area_wanted_is_the_clear_one` | Passa |
| 5 | Redimensionar um espaço | Recálculo da área atual | janela `concepcao_move_e_estica`; núcleo `Sketching.test_catching_the_others_sides` | Passa |
| 6 | Criar uma relação | Ligação semântica persistente | projeto `ZonesAndRelations.test_relations`; núcleo `Data.test_round_trip_is_the_same`; janela `concepcao_relacao` | Passa |
| 7 | Agrupar espaços | Criação de zona funcional editável | projeto `ZonesAndRelations.test_zones`; núcleo `Data.test_zones_inside_zones`; janela `concepcao_coloca_da_biblioteca` (a zona nasce com o compartimento) | Passa |
| 8 | Mover uma zona | Preservação das relações internas | janela `concepcao_move_a_zona` (os compartimentos da zona movem-se o mesmo, os outros ficam, as relações são as mesmas; Ctrl+Z) | Passa |
| 9 | Bloquear um compartimento | Posição respeitada durante a regularização | núcleo `Engine.test_a_locked_room_does_not_move`, `test_a_locked_size_is_kept`; projeto `Rooms.test_locks`, `Scenarios.test_4_locked_rooms` | Passa |
| 10 | Regularizar um esboço válido | Geometria ortogonal válida | núcleo `Engine.test_a_sketch_becomes_a_plan`, `Topology.test_every_room_is_closed_by_its_boundaries`; janela `concepcao_regulariza` (12 de 12 retângulos, 0 erros) | Passa |
| 11 | Regularizar um esboço incompatível | Identificação explícita dos conflitos | núcleo `Engine.test_two_locked_rooms_over_each_other_are_said`, `test_small_overlaps_are_resolved_and_deep_ones_said`; projeto `Scenarios.test_5_relations_that_cannot_both_be` | Passa |
| 12 | Criar limites comuns | Topologia consistente | núcleo `Topology` (9 testes: `test_walls_never_cross`, `test_a_side_in_pieces_has_a_key_for_each`…); projeto `Generated.test_one_wall_for_each_shared_boundary` | Passa |
| 13 | Criar limite virtual | Nenhuma parede física gerada | projeto `Generated.test_open_space_has_a_separator_not_a_wall`, `Again.test_open_space_and_back`, `Scenarios.test_6_open_space` | Passa |
| 14 | Gerar eixos | Eixos editáveis e sem duplicações indevidas | núcleo `Axes.test_reference_house`, `test_short_and_near_alignments`; projeto `Generated.test_what_was_made`, `Steps.test_nothing_changed_nothing_done`; janela (14 eixos no Navegador) | Passa |
| 15 | Gerar paredes | Elementos BIM nativos e paramétricos | projeto `Generated.test_they_are_the_program_s_own_elements`, `Again.test_the_profile_changes_types_and_heights_in_place`; janela `concepcao_gera_bim` (17 paredes) | Passa |
| 16 | Gerar portas | Hospedagem e dimensões válidas | projeto `Generated.test_doors_where_rooms_open_into_each_other`, `Again.test_a_wall_takes_its_door_with_it` | Passa |
| 17 | Gerar espaços BIM | Preservação dos dados conceptuais | projeto `Generated.test_rooms_have_their_clear_area`, `test_each_element_says_where_it_came_from` | Passa |
| 18 | Deslocar parede | Atualização das áreas afetadas | projeto `BackFromTheModel.test_a_wall_moved` (do modelo para a Concepção), `Again.test_the_concept_moves_a_wall_in_place` (da Concepção para o modelo) | Passa |
| 19 | Alterar espessura | Recálculo da geometria e das áreas úteis | projeto `Again.test_the_profile_changes_types_and_heights_in_place` (a área útil medida diminui com paredes mais grossas); núcleo `Validation.test_clear_sizes_are_inside_the_walls` | Passa |
| 20 | Modificar elemento manualmente | Registo da alteração | projeto `Again.test_a_wall_moved_by_hand_stays`, `test_one_property_at_a_time`; janela `concepcao_respeita_o_que_foi_alterado` («alterado à mão» na lista) | Passa |
| 21 | Regenerar | Preservação das alterações manuais | os mesmos, e projeto `Again.test_changed_on_both_sides_the_model_wins_and_it_is_said`, `test_deleted_by_hand_is_not_made_again_in_silence`, `Scenarios.test_7_changed_by_hand_after_generating` | Passa |
| 22 | Regenerar sem alterações | Ausência de elementos duplicados | projeto `Steps.test_nothing_changed_nothing_done`, `Stress` (10 a 100 compartimentos: a segunda geração não faz nada); janela (o censo do modelo não muda) | Passa |
| 23 | Cancelar geração | Nenhuma alteração parcial inválida | comandos `Running.test_failing_half_way_undoes_it_all`, `test_preview_changes_nothing`; projeto `Steps.test_blocked_touches_nothing`, `test_a_type_that_is_not_there_blocks`; janela `concepcao_cancela_a_geracao` (responder «Não») | Passa |
| 24 | Executar Undo | Recuperação do estado anterior | projeto `Kept.test_undo_and_redo`, `Steps.test_undo_and_redo_in_one_step`; janela `concepcao_gera_bim`, `concepcao_move_e_estica` | Passa |
| 25 | Executar Redo | Recuperação do estado posterior | os mesmos | Passa |
| 26 | Guardar projeto | Persistência integral dos dados | projeto `Kept.test_saved_and_opened`, `test_what_this_version_does_not_know_is_written_back` | Passa |
| 27 | Reabrir projeto | Recuperação das associações | projeto `Kept.test_saved_and_opened` (54 ligações reencontradas; gerar de novo não faz nada) | Passa |
| 28 | Desligar Internet | Funcionamento integral do MVP | projeto `Offline.test_the_whole_flow_with_the_network_refused` (com todas as ligações de rede recusadas); nenhum módulo da Concepção importa rede | Passa |
| 29 | Repetir a geração | Resultados deterministicamente equivalentes | projeto `Repeated.test_generating_twice_gives_the_same`; núcleo `Engine.test_the_same_in_gives_the_same_out`, `Data.test_order_does_not_depend_on_how_it_was_made`, `Validation.test_issues_are_always_in_the_same_order` | Passa |
| 30 | Abrir projeto antigo | Preservação das funcionalidades existentes | projeto `Kept.test_a_project_without_one`; comandos `Running.test_the_old_way_still_works`; a bateria completa do programa (acima) | Passa: 1567 testes sem falhas; na janela, as mesmas 9 falhas com e sem este trabalho (nenhuma nova) |

## O projeto de referência: casa T3 (§28)

12 compartimentos, 161 m² programados. O percurso completo sem IA: esboço → Regularizar → Validar → Gerar BIM.

| Cenário | Teste | Resultado |
|---|---|---|
| 1. Configuração válida | projeto `Scenarios.test_1_valid` | Passa: 0 erros, 0 avisos |
| 2. Com sobreposições | `test_2_overlaps` | Passa: a sobreposição é erro e impede a geração; a regularização resolve-a e diz a folga que deixou |
| 3. Área insuficiente | `test_3_area_not_enough` | Passa: aviso quando é um desejo; erro que impede a geração quando é obrigatória |
| 4. Compartimentos bloqueados | `test_4_locked_rooms` | Passa |
| 5. Relações incompatíveis | `test_5_relations_that_cannot_both_be` | Passa: o conflito é dito |
| 6. Espaços em open space | `test_6_open_space` | Passa: separação de ambientes, nenhuma parede |
| 7. Alterações manuais após geração | `test_7_changed_by_hand_after_generating` | Passa |
| 8. Regeneração parcial | `test_8_part_of_it_generated_again` | Passa |

Gerado da casa T3: 17 paredes, 11 portas, 8 janelas (desde a 0.662), 11 ambientes, 1 separação de ambientes, 14
eixos; 62 ligações (54 na 0.661). Desvio
máximo entre a área útil pedida e a medida no modelo: abaixo de 5 % em todos os compartimentos (verificado em
`Generated.test_rooms_have_their_clear_area`).

## Desempenho e memória (§29, §31)

Medido em 2026-12-08 no computador do dono (WSL2, Python 3.12), **uma execução de cada caso, cada um num processo
novo** (para o pico de memória ser só desse caso), só os comandos — sem a janela. Os casos de 10 a 100 são plantas
em filas de compartimentos de um lado e do outro de corredores, cada um com porta para o seu corredor, com os lados tortos 10 cm (`samples.grid_plan`); o T3 é a casa de referência em
esboço. Os tempos mudam alguns milissegundos de execução para execução.

| Caso | Regularizar | Validar | Pré-visualizar a geração | Gerar BIM | O que gerou (paredes / portas / ambientes / eixos) | Gerar de novo sem mudanças | Mudar um lado 20 cm e gerar | Desfazer a geração | Memória (pico do processo) |
|---|---:|---:|---:|---:|---|---:|---:|---:|---:|
| Casa T3 (12) | 7 ms | 27 ms | 5 ms | 648 ms | 17 / 11 / 11 / 14 (+ 1 separação) | 17 ms | 176 ms (6 elementos atualizados) | 34 ms | 163 MB |
| 10 compartimentos | 66 ms | 24 ms | 4 ms | 512 ms | 15 / 8 / 10 / 10 | 15 ms | 165 ms | 34 ms | 153 MB |
| 25 compartimentos | 74 ms | 26 ms | 8 ms | 1 077 ms | 30 / 23 / 25 / 15 | 37 ms | 231 ms | 40 ms | 181 MB |
| 50 compartimentos | 91 ms | 34 ms | 20 ms | 1 781 ms | 57 / 47 / 50 / 20 | 75 ms | 329 ms | 50 ms | 206 MB |
| 100 compartimentos | 147 ms | 59 ms | 59 ms | 3 481 ms | 107 / 96 / 100 / 27 | 225 ms | 525 ms | 58 ms | 258 MB |

- Um projeto vazio, com as bibliotecas carregadas e sem janela, ocupa 88 MB: a Concepção de 100 compartimentos
  **com o modelo BIM gerado** acrescenta 170 MB (o grosso é o modelo IFC e as formas das paredes, não a Concepção).
- Em todos os casos nenhuma parede, porta ou ambiente foi recusado, e a segunda geração não fez nada (nenhum passo
  de desfazer, nenhum elemento repetido).
- **Enquanto se arrumam compartimentos na tela não há 3D nem geração:** mover ou esticar um compartimento redesenha
  a tela (QPainter) e corre um comando de dados; a validação e as listas das colunas refazem-se uma vez, depois do
  gesto.
- **Leitura:** regularizar e validar ficam abaixo de 0,15 s até 100 compartimentos (resposta imediata); gerar uma
  casa demora cerca de 0,65 s e cresce linearmente (35 a 50 ms por compartimento); levar uma alteração ao
  modelo custa 0,2 a 0,5 s.
- **Limitações:** não foi medido acima de 100 compartimentos, nem no Windows nativo, nem com a janela (a que
  acresce o redesenho da vista 3D quando se muda para ela). O benchmark geral do programa (ARQUITETURA.md,
  «Desempenho») não foi repetido nesta versão; o código partilhado que mudou (regiões dos ambientes de um piso,
  posição das portas) ficou mais rápido, e a bateria completa do programa demorou o mesmo que antes (1 135 s
  antes, 1 148 s agora, com mais testes).
- Os testes automáticos `Stress.test_10_rooms` a `test_100_rooms` repetem estes casos com limites folgados (20, 30,
  45 e 90 s) para apanhar uma regressão grande, não para medir.

## Janelas geradas (0.662, §18.4 do pedido)

«janelas» = `tests/test_concept_windows.py` (37 testes: `Rules` são as regras puras, sem modelo; `House` a casa T3
gerada; `Again` gerar de novo; `Commands` os comandos e o ficheiro).

| O pedido | Resultado obrigatório | Onde se verifica | Resultado |
|---|---|---|---|
| Necessidade de iluminação natural | Só quem pede luz natural recebe janelas | janelas `Rules.test_a_room_that_wants_light_gets_windows_for_its_area`, `test_no_light_asked_no_window`; `Again.test_no_more_light_asked_its_windows_go_but_not_one_changed_by_hand` | Passa |
| Contacto com fachada | Janelas só em paredes para o exterior; sem fachada é dito | `Rules.test_a_wall_to_an_outdoor_space_is_a_facade_and_an_open_boundary_is_not`, `test_what_cannot_be_met_is_said`; `House.test_each_in_an_outside_wall_of_its_room_where_planned` | Passa |
| Orientação | A fachada preferida primeiro (compartimento, depois perfil), contando o norte | `Rules.test_where_they_look` | Passa |
| Comprimento disponível | O troço livre mais comprido primeiro; o resto na fachada seguinte | `Rules.test_the_longest_free_stretch_first_and_the_rest_in_the_next` | Passa |
| Dimensões e peitoril | As do tipo de janela; mais alta do que a parede é dito e não se gera | `House.test_each_in_an_outside_wall_of_its_room_where_planned` (1,20 × 1,20, peitoril 1,00), `Again.test_the_type_changed_in_place_its_sill_with_it`, `Rules.test_what_cannot_be_met_is_said` | Passa |
| Espaçamento e afastamentos | Longe dos cantos, das portas e umas das outras; nunca mais perto do que o afastamento | `Rules.test_clear_of_corners_doors_and_each_other`, `test_never_nearer_than_the_gap`; `House.test_clear_of_the_doors_and_of_each_other_in_the_model` (medido no modelo gerado) | Passa |
| Tipo de janela | O do perfil ou o do compartimento; um tipo que não existe é recusado | `Rules.test_the_profile_turns_them_off_and_a_room_has_its_own_type`; `Commands.test_the_profile_and_the_room_through_their_commands`, `test_a_type_the_project_does_not_have_stops_the_generation` | Passa |
| Quantas | As pedidas, ou as da área de vão pretendida (com a tolerância) | `Rules.test_how_many`, `test_share`; `Again.test_how_many_changed` | Passa |
| Não apresentar como comprovação | A nota diz que não comprovam; nenhuma ocorrência de regulamento | `House.test_said_in_words` (o texto «não comprovam» na nota); janela `concepcao_gera_janelas` (a nota está no perfil) | Passa |
| Determinismo | A mesma planta dá as mesmas janelas, por qualquer ordem | `Rules.test_the_same_whatever_the_order`; `Again.test_the_same_in_two_projects` | Passa |
| Elementos nativos, um só passo | Janelas do programa, na parede certa, o lado de fora para fora, com proveniência; desfazer e refazer | `House.test_made_in_the_same_step_each_knowing_where_it_came_from`, `test_their_outer_side_to_the_outside`; `Again.test_undo_and_redo` | Passa |
| Regenerar sem alterações | Nenhuma janela repetida, nenhum passo de desfazer | `Again.test_generating_again_changes_nothing` | Passa |
| Regenerar com a Concepção mudada | A mesma janela, no sítio novo | `Again.test_a_room_made_wider_its_window_follows_in_place`, `test_the_type_changed_in_place_its_sill_with_it` | Passa |
| Alterações manuais | Movida, trocada ou apagada à mão: fica, e é dito | `Again.test_moved_by_hand_it_stays_and_a_conflict_is_said`, `test_the_type_changed_by_hand_stays`, `test_deleted_by_hand_it_is_not_made_again_in_silence`, `test_locked_and_independent_are_not_touched` | Passa |
| O que o arquiteto pôs na parede | A janela gerada não fica por cima: é recusada e dita | `Again.test_what_the_architect_put_in_the_wall_is_kept_clear_of` | Passa |
| Geração parcial, compartimento apagado, perfil desligado | Só o pedido muda | `Again.test_only_some_rooms`, `test_a_room_taken_away_takes_its_windows`, `test_turned_off_in_the_profile` | Passa |
| Gravar e abrir | Campos e ligações voltam; ficheiros da 0.661 leem-se | `Rules.test_kept_in_the_file_and_read_safely`; `Commands.test_saved_and_opened` | Passa |

Casa T3: **8 janelas** — sala de estar 2 (sul), suite 2 (poente), cozinha 1 e sala de jantar 1 (sul), quarto 01 e
quarto 02 1 cada (norte); nenhuma ocorrência de janelas; nenhuma recusada. Os passos do Teste 8 do
[guia](CONCEPCAO-GUIA.md) foram corridos um a um pelos comandos antes de serem escritos (o que cada um dá é o que lá
está).

**Não coberto:** fachadas que não são direitas (não existem no modo ortogonal); o aspeto das janelas na tela no tema
escuro; a pergunta «Continuar?» ao tirar janelas (o teste responde por ela).

### Desempenho com janelas (0.662)

Medido em 2026-12-08 da mesma maneira que a tabela acima (uma execução de cada caso, cada um num processo novo, só
os comandos). «L» = os mesmos casos com **Luz natural em todos os compartimentos** (só os que têm fachada recebem
janela).

| Caso | Gerar BIM | Janelas | Gerar de novo sem mudanças | Memória (pico) |
|---|---:|---:|---:|---:|
| Casa T3 (12) | 829 ms (0.661: 648 ms) | 8 | 28 ms | 169 MB |
| 10 compartimentos, sem luz natural | 493 ms | 0 | — | — |
| 25 compartimentos, sem luz natural | 1 044 ms | 0 | — | — |
| 50 compartimentos, sem luz natural | 1 865 ms | 0 | — | — |
| 100 compartimentos, sem luz natural | 3 719 ms | 0 | — | — |
| 25 L | 1 241 ms | 13 | 43 ms | 185 MB |
| 50 L | 2 100 ms | 20 | 102 ms | 213 MB |
| 100 L | 4 040 ms | 27 | 195 ms | 268 MB |

- Na casa T3, mudar um lado 20 cm e gerar de novo: 227 ms.
- **Leitura:** cada janela custa 12 a 22 ms a gerar (o vão na parede e a forma). Sem janelas, os tempos ficam
  entre 4 % abaixo e 7 % acima dos da 0.661 (512 / 1 077 / 1 781 / 3 481 ms) — com uma execução de cada caso não
  se consegue dizer se a diferença nos 100 compartimentos é real ou variação. «—» = não medido nesta versão.

## Laje de piso e pavimentos (0.663, §18.6 do pedido)

«pavimentos» = `tests/test_concept_floors.py` (39 testes: `Rules` as regras puras, sem modelo; `Generated` a casa
T3 gerada; `Steps` gerar de novo; `Commands` os comandos e o ficheiro; `Corners` a regra dos cantos das paredes).

| O pedido | Resultado obrigatório | Onde se verifica | Resultado |
|---|---|---|---|
| Laje debaixo da planta | Uma por parte, até à face de fora, topo no nível, pátios fechados como furos; nada debaixo dos espaços exteriores | pavimentos `Rules.test_one_room_its_floor_between_the_faces_and_the_slab_to_the_outer_faces`, `test_a_yard_closed_in_is_a_hole_in_the_slab`, `test_a_plan_in_two_parts_has_two_slabs_the_larger_first`, `test_an_outdoor_space_has_no_slab_and_only_the_floor_it_is_given`; `Generated.test_the_slab_its_top_at_the_level_its_type_the_profile_s` | Passa |
| Pavimento de cada compartimento | Entre as faces das paredes; numa fronteira aberta até à linha; a área útil | `Rules.test_two_rooms_a_thin_wall_between_and_an_open_boundary`, `test_walls_of_two_thicknesses_at_a_corner`; `Generated.test_each_floor_is_the_room_s_clear_area` (±0,03 m² da área do ambiente no modelo) | Passa |
| Acabamento | O do compartimento, o do perfil, «pelo uso», nenhum | `Rules.test_the_finish_the_room_s_own_then_the_profile_s`; `Generated.test_one_slab_and_a_floor_in_each_indoor_room` | Passa |
| Sem folgas nem sobreposições | Paredes + pavimentos = laje; nenhuma parede sobre outra; nenhum pavimento dentro de uma parede | `Generated.test_walls_and_floors_cover_the_slab_and_nothing_stands_over_anything`; `Corners` (todos) | Passa |
| Não é dimensionamento | A nota diz «não é um dimensionamento estrutural» | `Commands.test_the_words_are_there`; janela `concepcao_gera_laje_e_pavimentos` (a nota está no perfil) | Passa |
| Determinismo | A mesma planta dá a mesma laje e os mesmos pavimentos, por qualquer ordem | `Rules.test_the_same_concept_gives_the_same_whatever_the_order` | Passa |
| Elementos nativos, um só passo | Laje e pisos do programa, com proveniência; desfazer e refazer | `Generated.test_they_know_what_they_came_from`; `Steps.test_one_step_to_undo_and_generating_again_does_nothing` | Passa |
| Regenerar | No lugar (acabamento, contorno, tipo — o topo fica); tirados quando deixam de ser pedidos | `Steps.test_a_finish_changed_in_the_concept_changes_in_place`, `test_a_room_made_wider_its_floor_and_the_slab_follow_in_place`, `test_another_slab_type_keeps_its_top`, `test_no_floor_for_a_room_and_none_at_all` | Passa |
| Alterações manuais | Mudado, apagado ou bloqueado: fica e é dito; não volta para a Concepção | `Steps.test_changed_by_hand_it_is_left_alone_and_said`, `test_deleted_by_hand_it_is_not_made_again_in_silence`, `test_locked_it_is_not_touched` | Passa |
| Geração parcial | Só os pavimentos dos escolhidos; a laje nunca | `Steps.test_only_some_rooms_their_floors_and_never_the_slab` | Passa |
| Recusas | Tipo de laje ou acabamento que não existe: recusado em palavras; num ficheiro, bloqueia a geração | `Commands.test_what_is_not_there_is_refused_in_words`, `test_a_type_gone_from_the_project_blocks_the_generation_and_says_so` | Passa |
| Gravar e abrir | Campos e ligações voltam; ficheiros da 0.662 leem-se (laje 15 cm, «pelo uso») | `Steps.test_saved_and_opened`; `Commands.test_kept_in_the_file_s_words_and_read_from_older_files` | Passa |
| Cantos das paredes | Uma só regra; gerar de novo depois de mudar a planta e tipos de parede misturados sem sobreposições nem recusas; parede movida à mão não é reposta | `Corners.test_the_one_rule_of_the_corners`, `test_the_walls_boxes_never_stand_over_each_other`, `test_generated_again_after_the_plan_changed`, `test_wall_types_of_every_thickness_mixed`, `test_a_wall_moved_by_hand_is_not_put_back`, `test_a_plan_of_many_rooms` | Passa |

Casa T3: **1 laje** (170,26 m², topo a 0,00, base a −0,15) e **11 pavimentos** — madeira nas salas, quartos, suite e
circulação, cerâmico na cozinha, lavandaria e nas duas I.S., betão afagado na garagem; nenhum no pátio. Os passos
do Teste 9 do [guia](CONCEPCAO-GUIA.md) foram corridos um a um pelos comandos antes de serem escritos (o que cada
um dá é o que lá está); o clique no 3D que escolhe o pavimento e a laje (passos 10 e 11) não foi feito com o rato.

**Medido à parte (scripts de ensaio, não ficam na bateria):** a mesma casa, dez mudanças diferentes de um
compartimento seguidas de «Gerar BIM» — na 0.662 todas deixavam paredes sobrepostas (0,02 a 1,36 m²) e cinco uma
parede por encurtar; na 0.663, 0 m² e 0 recusas nas dez. Tipos de parede escolhidos ao acaso (6 espessuras) em 6
casas T3 e 4 grelhas de 20 compartimentos: 0 m² de sobreposições e de folgas.

**Não coberto:** o pavimento debaixo das portas (não existe: limitação dita); o aspeto da laje e dos pisos na tela
da Concepção (não se desenham lá — vêem-se no 3D); a pergunta «Continuar?» ao tirá-los (o teste responde por ela).

### Desempenho com laje e pavimentos (0.663)

Medido em 2026-12-08 da mesma maneira (uma execução de cada caso, cada um num processo novo, só os comandos).

| Caso | Gerar BIM | Laje + pavimentos | Gerar de novo sem mudanças | Memória (pico) |
|---|---:|---:|---:|---:|
| Casa T3 (12) | 966 ms (0.662: 829 ms) | 1 + 11 | 42 ms | 171 MB |
| 25 L | 1 298 ms (1 241 ms) | 1 + 25 | 71 ms | 190 MB |
| 50 L | 2 591 ms (2 100 ms) | 1 + 50 | 165 ms | 224 MB |
| 100 L | 4 857 ms (4 040 ms) | 1 + 100 | 429 ms | 296 MB |

- Na casa T3, mudar um lado 20 cm e gerar de novo: 256 ms (0.662: 227 ms).
- **Leitura:** cada pavimento custa cerca de 8 ms a gerar; gerar de novo sem mudanças passou de 195 para 429 ms nos
  100 compartimentos (lê-se o contorno de cada pavimento e da laje para os comparar). Uma execução de cada caso.

## Situações extremas (§30)

| Situação | Onde | Resultado |
|---|---|---|
| Área zero, valores negativos, coordenadas inválidas | projeto `Rooms.test_refusals`; núcleo `Engine.test_a_room_with_no_size`, `Topology.test_overlaps_and_rooms_of_no_size`; comandos `Params.test_what_is_refused` | Recusado com a razão, nada alterado |
| Segmentos demasiado pequenos | núcleo `Engine.test_tiny_differences_leave_no_tiny_walls`, `Axes.test_short_and_near_alignments` | Passa |
| Polígonos que se cruzam a si próprios | núcleo `Validation.test_sketch_that_crosses_itself` | Dito na validação |
| Geometrias coincidentes | núcleo `Engine.test_two_locked_rooms_over_each_other_are_said`, `Topology.test_overlaps_and_rooms_of_no_size` | Dito |
| Identificadores duplicados | núcleo `Data.test_bad_data_is_left_out_and_said`; comandos `Registry.test_registered_once` | Passa |
| Referências eliminadas | projeto `Rooms.test_deleting_a_room_takes_what_was_its`, `Again.test_a_wall_deleted_by_hand` | Passa |
| Restrições contraditórias | projeto `Scenarios.test_5_relations_that_cannot_both_be`; núcleo `Validation.test_programme_and_conflicts` | Dito |
| Espaços fora da implantação | núcleo `Engine.test_the_site` | Dito |
| Cancelamento durante a execução | núcleo `Engine.test_cancel_and_time` | Passa: nada é alterado |
| Falha a meio de uma transação | comandos `Running.test_failing_half_way_undoes_it_all`, `test_a_command_made_of_others_is_all_or_nothing`, `test_a_defect_is_a_result_not_a_crash` | Passa: volta tudo atrás |
| Projetos de versões anteriores / mais novas | núcleo `Data.test_an_older_file_is_migrated_step_by_step`, `test_a_newer_file_is_kept_and_said`; projeto `Kept.test_one_that_cannot_be_read_is_not_thrown_away` | Passa |
| Alterações simultâneas | — | **Não coberto:** o programa tem um só utilizador e um só fio de execução a alterar o projeto; não há alterações simultâneas na Concepção |
| Eventos circulares | — | **Não coberto:** o motor de automação por eventos (fase 14) ainda não existe |

## O que não está coberto por testes automáticos

- O gesto de arrastar com o rato do sistema operativo entre a lista e a tela (testa-se a entrega dos eventos à
  tela; o gesto verifica-se à mão — Teste 2 do [guia](CONCEPCAO-GUIA.md)).
- As janelas de pergunta («Continuar?») e a de escolha de cor: o teste responde por elas.
- O aspeto no tema escuro e a 4K (as cores vêm todas de `ui/theme.py`; não foi tirada captura no tema escuro).
- O Windows nativo: tudo foi corrido no WSL; a Concepção não usa nada que dependa do sistema.
