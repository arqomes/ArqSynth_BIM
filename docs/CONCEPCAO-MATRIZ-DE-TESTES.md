# Concepção — Matriz de testes (0.661.0, 2026-12-08)

Tudo o que está nesta página foi **corrido de facto** nesta data, no WSL (Ubuntu 24.04, Python 3.12, a janela com
`QT_QPA_PLATFORM=xcb`). Onde um critério não está coberto, está escrito. Nenhum número foi estimado.

- «núcleo» = `tests/test_concept_core.py` · «projeto» = `tests/test_concept_bim.py` · «comandos» =
  `tests/test_commands.py` · «MCP» = `tests/test_command_mcp.py` · «janela» = o percurso `concept_tab_flow` de
  `tests/gui_smoke.py`, feito com o rato e o teclado na janela real.

## Resultado das baterias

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

Gerado da casa T3: 17 paredes, 11 portas, 11 ambientes, 1 separação de ambientes, 14 eixos; 54 ligações. Desvio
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
