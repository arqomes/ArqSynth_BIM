# ArqSynth Automation Engine — diagnóstico e roteiro

Pedido do dono a 2026-12-09 («ArqSynth BIM & CAD — Motor de Automação Inteligente», 30 secções). Este documento
tem o diagnóstico do código como estava na 0.673.0, a arquitetura escolhida, o plano por fases e o estado de cada
uma. É atualizado a cada versão.

Estados usados: **Planeada** · **Em desenvolvimento** · **Implementada** (existe e corre) · **Testada** (com testes
automáticos a passar) · **Limitação conhecida** · **Pendente**.

Princípio: automatizar tudo o que pode ser calculado, preservar a liberdade do arquiteto, e recorrer à IA só quando
acrescentar valor. Nada do que aqui está precisa de Internet nem de IA.

---

## 1. Diagnóstico (código na 0.673.0)

### 1.1 Arquitetura existente

Programa independente em Python 3.13 + Qt (PySide6) + wgpu/pygfx, IFC nativo (IfcOpenShell). Pacote `arqbim`:

| Pacote | O que tem | Ficheiros .py |
|---|---|---|
| `core/` | lógica pura, sem janela nem modelo: geometria, cotas no papel (`dim_layout`), ambientes (`rooms`), Concepção (`core/concept`), Gráfico Visual (`core/graph`) | 127 |
| `model/` | o documento aberto, desfazer/refazer, cotas, anotações, folhas, tabelas, vistas, comandos por nome | 124 |
| `ifc/` | o modelo IFC (o único pacote que conhece o IfcOpenShell) | 59 |
| `verify/` | o Verificador: regras em JSON por país, medidas, ocorrências, correções | 15 |
| `tools/` | ferramentas interativas (rato) | 72 |
| `ui/` | janela, fita, painéis, folhas, PDF | 114 |
| `mcp/` | ligação a uma IA externa (ferramentas `commands` / `command`, entre outras) | 9 |
| `render/` | a vista 3D | 8 |

Fora do `arqbim`: `arqsynth_templates/` (a pasta partilhada da suite, `%APPDATA%\ArqSynth`, onde já vivem os modelos
de projeto, o carimbo da empresa e os operadores do Gráfico Visual).

### 1.2 O que já existe e se reutiliza (não se faz de novo)

| O pedido chama-lhe | Já existe | Onde |
|---|---|---|
| Command Registry | Motor de comandos da Concepção (0.661): comandos por nome estável, esquema de parâmetros verificado antes de correr, pré-condição, pré-visualização, resultado com criados/alterados/removidos, diário com a origem (`manual`, `automation`, `macro`, `ai_external`…) | `model/commands.py` |
| Transaction Manager | `commands.transaction` (um passo de desfazer; se falha a meio, desfaz tudo) sobre `Document.undo_mark` / `join_since` / `rollback_to` | `model/commands.py`, `model/document.py` |
| Execution Logger (por projeto) | `Document.command_log`, `commands.journal` | `model/commands.py` |
| AI Interpreter (a porta de entrada) | MCP `commands` (lista) e `command` (corre um, com `preview`) — a IA só corre comandos registados | `mcp/command_tools.py` |
| AutoConcepção | Aba Concepção: regularizar, validar, gerar BIM, regenerar (34 comandos `concept.*`) | `core/concept/`, `model/concept_*.py`, `ui/concept_mode.py` |
| AutoDimension (boa parte) | Cotas exteriores num clique: filas hierárquicas (vãos, paredes interiores, cantos, total), contorno de qualquer forma (não só retângulos), distâncias em mm de papel conforme a escala; cotas interiores (largura/profundidade, corrida, ao longo das paredes, todos os compartimentos); referências faces / núcleo / eixo | `model/auto_dims.py`, `model/dim_refs.py` |
| Cotas associativas | Cada ponta guarda o elemento (GlobalId) e a linha da parede; a posição calcula-se ao desenhar; cadeado (`Dimension.lock`) | `model/dimensions.py`, `model/dim_locks.py` |
| Aparência dependente da escala | Motor de aparência das cotas (texto, marcas, linhas de chamada em mm de papel; arruma textos que não cabem) | `core/dim_layout.py` |
| Etiquetas de ambientes | Calculadas em cada desenho, num ponto interior (`representative_point`, não o centróide) | `core/rooms.py`, `model/drawings.room_labels` |
| Numeração de vãos | P1, P2… / J1, J2… pela ordem de leitura da planta | `ifc/model.renumber_openings` |
| AutoViews (peças) | Plantas, cortes, alçados, pormenores, vistas 3D; modelos de vista (escala, detalhe, fases) | `model/drawings.py`, `model/view_templates.py` |
| AutoSchedules | Tabelas por categoria (portas, janelas, ambientes, acabamentos, quantidades…), tabelas próprias, células como numa folha de cálculo, XLSX/CSV/JSON | `model/schedules.py`, `model/table_sheet.py` |
| AutoSheet (peças) | Folhas A4–A0, vertical/horizontal, carimbos (3 modelos + o da empresa, desenhado), numeração com prefixo, revisões, conjuntos de folhas; colocação automática em prateleiras à maior escala em que tudo cabe; «Folhas por piso» | `model/sheets.py`, `ui/title_block_editor.py` |
| AutoCheck (regulamentar e do modelo) | Verificador: ocorrências com gravidade, elemento, regra, fonte e estado «confirmado»; correções («Corrigir todos») | `verify/` |
| AutoPublish (peças) | PDF multipágina, PNG/SVG por folha, DXF/DWG por vista, publicar um conjunto | `ui/pdf.py`, `model/dxf.py`, `core/dwg.py` |
| Editor por nós (base) | Gráfico Visual: nós, portas com tipos, ligações, ordenação sem ciclos, JSON | `core/graph/`, `ui/visual_graph.py` |
| Biblioteca local (modelo a seguir) | Operadores do Gráfico Visual na pasta da suite: listar, guardar, duplicar, importar, exportar | `core/graph/operators.py` |
| Normas entre projetos | «Transferir normas» (modelos de vista, tabelas, carimbo, definições do Verificador) | `model/transfer_standards.py` |

### 1.3 O que não existia

- Comandos registados para a documentação: só havia `concept.*` e `bim.walls.create`. As cotas, a numeração, as
  folhas e o Verificador só se chamavam pela janela.
- Automações guardadas (um fluxo de vários comandos), a sua validação, biblioteca, favoritos e histórico.
- Perfis de documentação (por fase, tipologia, organização).
- Um ambiente «Automação» na interface.
- Índice espacial e deteção geral de colisões entre anotações (só há, numa cadeia de cotas, o arrumar dos textos;
  e um posicionamento de etiquetas com lugares candidatos nas plantas de montagem do aço, `steel_erection._label_at`).
- Etiquetas de portas e janelas desenhadas na planta (a marca só aparece nas Propriedades e nas tabelas).
- Estado de uma cota cujo elemento foi apagado (fica onde estava, sem aviso).
- Estado «publicada / aprovada» de uma folha; duplicar vista; fases de projeto como dados (só o campo «fase» do
  carimbo).
- Publicar sem a janela: a montagem das páginas está em `MainWindow._sheet_pages`.

### 1.4 Módulos criados e adaptados

Criados (Fase 1): `core/automation/` (`flow`, `library`, `profiles`, `native`, `texts`), `model/automation.py` (o
motor), `model/doc_commands.py` (comandos da documentação), `ui/automation_panel.py`.

Adaptados (Fase 1): `model/commands.py` (campo `external`, carregar os comandos novos), `model/document.py` (o perfil
do projeto guardado no `.arqsynthbim`), `ui/main_window.py` (módulo «automation»), `ui/icons.py` (ícone), `i18n.py`
(junta os textos do módulo).

A adaptar nas fases seguintes: `model/auto_dims.py` (filas pelo perfil, implantação, eixos), `model/dimensions.py`
(estado «referência perdida»), `model/drawings.py` (etiquetas de vãos), `model/sheets.py` (paginação com mais
critérios), `ui/pdf.py` + `main_window._sheet_pages` (publicar sem janela).

### 1.5 Dependências

Fase 1: nenhuma nova. O `shapely` (já usado nas cotas e nos ambientes) traz um índice espacial (`STRtree`), que
serve o AutoLayout sem instalar nada. Qualquer biblioteca nova será pedida ao dono antes.

### 1.6 Riscos técnicos

| Risco | Como se trata |
|---|---|
| Dois sistemas paralelos de comandos | Um só registo (`model/commands.py`); a janela, a Concepção, as automações e a IA passam todos por `commands.run` |
| Uma automação deixar o projeto a meio | Corre dentro de uma transação: ou fica tudo (um passo de desfazer), ou nada |
| A pré-visualização alterar o projeto | O «ensaio» corre de verdade e desfaz logo; repõe a lista de refazer e o estado «alterado»; comandos que escrevem ficheiros ficam de fora |
| Reexecutar e duplicar | As cotas automáticas já substituem as suas (pela etiqueta `ext:` / `int:`); cada comando novo tem de dizer se é repetível, e há teste disso |
| Ficheiros partilhados com outra sessão de trabalho (`i18n.py`, `main_window.py`, `gui_smoke.py`) | Alterações pequenas e localizadas; os textos do módulo num ficheiro próprio |
| Painel novo alargar a coluna ou a janela | Guardas do `gui_smoke` («paineis_cabem_nas_colunas», «janela_nao_cresce») cobrem o painel novo |
| Uma operação longa parar a janela | Fase 1: progresso e cancelar entre passos; um passo sozinho não se interrompe (limitação dita) |
| Apresentar preferências como exigência legal | Cada regra de um perfil diz o que é (regulamento confirmado / recomendação / gabinete / utilizador), com fonte e estado; os perfis de origem só trazem preferências |
| Código arbitrário numa automação | O formato não tem onde o pôr: um passo é o nome de um comando registado e os seus parâmetros, verificados |

### 1.7 Estratégia de integração

1. O motor é o registo de comandos que já existia, com três coisas por cima: fluxos (`core/automation/flow.py`), quem
   os corre (`model/automation.py`) e onde se guardam (`core/automation/library.py`).
2. Cada função da documentação que já existia ganha um comando registado que a chama (não uma cópia). A ferramenta
   interativa e a automação usam a mesma função de cálculo.
3. A aba Automação é um módulo da barra da esquerda, como Ambientes ou Tabelas: o painel na coluna, a vista ativa
   ao centro. A aba Concepção não foi tocada.
4. A biblioteca e os perfis ficam na pasta da suite (`%APPDATA%\ArqSynth\automacoes`, `…\perfis`), fora de qualquer
   projeto, para servirem também o ArqSynth CAD.
5. Projetos existentes abrem como antes: a única coisa nova no `.arqsynthbim` é uma secção opcional `automation`.

### 1.8 Plano de testes

- Sem janela (`python -m unittest`): `tests/test_automation_flow.py` (formato e validação),
  `test_automation_engine.py` (correr, falhar a meio, saltar um passo, ensaio, cancelar, limite de tempo,
  desfazer/refazer, valores de passo para passo, perfil do projeto gravado e reaberto),
  `test_automation_library.py` (as automações de origem todas válidas; guardar, duplicar, importar, exportar,
  favoritos, histórico; perfis), `test_doc_commands.py` (os comandos da documentação em plantas retangular, em L,
  em U e em T com medidas escritas no teste, dois pisos, a casa T3 gerada pela Concepção),
  `test_automation_panel.py` (o painel fora do ecrã).
- Janela real (`tests/gui_smoke.py`, percurso `automation_flow`): abrir o módulo pelo ícone, ensaiar, executar,
  Ctrl+Z, repetir, mudar o perfil, abrir e fechar a Concepção; as guardas de largura («paineis_cabem_nas_colunas»,
  «janela_nao_cresce») incluem o painel novo.
- A partir da Fase 2: paredes inclinadas e curvas, compartimentos côncavos, pátios, com medidas esperadas escritas
  no teste.

---

## 2. Arquitetura do motor

| Nome no pedido | No código | Estado |
|---|---|---|
| Automation Core | `model/automation.py` (`run`, `Run`, `StepRun`) | Testada (0.674) |
| Command Registry | `model/commands.py` (já existia) + `model/doc_commands.py` | Testada |
| Transaction Manager | `commands.transaction` (já existia) + `Document.trial()` para o ensaio | Testada |
| Workflow Engine | `core/automation/flow.py` (formato, validação, ordem, referências, condições) | Testada |
| Dependency Manager (entre passos) | `flow.order`, `flow.needs_of` | Testada |
| Automation Library | `core/automation/library.py` | Testada |
| Validation Engine (dos fluxos) | `flow.validate` | Testada |
| Execution Logger | `Run.to_dict` → `library.record`; diário do projeto (`commands.journal`) | Testada |
| Perfis de documentação | `core/automation/profiles.py` | Testada (dados e gestão); consumo pelos algoritmos nas fases 2–6 |
| BIM Adapter | os comandos `doc.*` / `concept.*` / `bim.*` | Testada (7 comandos `doc.*`); cresce em cada fase |
| Geometry Adapter, CAD Adapter | — | Planeada (Fase 10) |
| Rule Engine | o do Verificador (`verify/rules.py`) para regras regulamentares; regras de documentação | Planeada (Fase 7) |
| Constraint Solver, Spatial Index (AutoLayout) | — | Planeada (Fase 4) |
| Dependency Manager (elementos → documentação) | hoje: referências por GlobalId nas cotas | Planeada (Fases 2 e 6) |
| AI Interpreter | MCP `commands` / `command` (já existia) | Planeada a parte nova (Fase 9) |

AutoDoc: AutoDimension, AutoAnnotation, AutoViews, AutoSchedules, AutoLayout, AutoSheet, AutoCheck, AutoPublish são
grupos de comandos `doc.*` no mesmo registo, não motores separados.

### 2.1 Hierarquia de decisão (pedido §3)

1. Comando nativo → `commands.run`. 2. Automação guardada → `library` + `automation.run`. 3–4. Regras e algoritmos
locais → dentro dos comandos. 5–6. IA → só para escrever um fluxo, que é validado por `flow.validate` e guardado; as
execuções seguintes não gastam nada (Fase 9).

### 2.2 Formato de uma automação (`arqsynth-automation`, versão 1)

```json
{"format": "arqsynth-automation", "version": 1, "uid": "…", "name": "Cotar as plantas",
 "description": "…", "category": "dimension", "author": "", "revision": 1,
 "inputs": {"rows": {"type": "array", "default": ["openings", "walls", "corners", "overall"]}},
 "steps": [
   {"id": "cotar", "command": "doc.dimensions.exterior",
    "params": {"storeys": {"$context": "storeys"}, "rows": {"$input": "rows"},
               "preference": {"$profile": "dimensions.preference", "default": "faces"}}},
   {"id": "folhas", "command": "doc.sheets.by_storey", "needs": ["cotar"],
    "when": {"step": "cotar", "key": "created", "op": "not_empty"}, "on_error": "skip"}]}
```

- Um passo = um comando registado + parâmetros. `needs`: os passos que têm de correr antes (omitido: o anterior —
  uma sequência). O mesmo formato serve o editor em sequência e o editor por nós.
- Um valor pode vir de fora: `$input` (parâmetro da automação), `$step` (resultado de um passo anterior), `$profile`
  (valor do perfil em uso), `$context` (vista, piso, pisos, seleção onde corre).
- `when`: condição simples (igual, maior, vazio…). `on_error`: `stop` (desfaz tudo) ou `skip` (salta o passo).
- Validação antes de correr: comando inexistente, parâmetro que o comando não tem ou de tipo errado, passo que
  precisa de outro que não existe, círculo, referência a nada, mais de 200 passos, campos desconhecidos.

### 2.3 Perfis (`arqsynth-doc-profile`, versão 1)

Um perfil tem `settings` (preferências que as automações leem com `$profile`) e `rules` (cada uma com `kind`:
`regulation` / `recommendation` / `office` / `user`, `source`, `jurisdiction`, `version`, `in_force`, `validated`).
Os 7 perfis de origem (um por fase do pedido) só têm preferências; nenhum declara regras regulamentares. Os valores
de origem estão **por confirmar** com o dono (docs/VALORES-A-CONFIRMAR.md §16).

---

## 3. Grupos da aba Automação

| Grupo | Comandos que existem (0.674) | Automações de origem | Fase |
|---|---|---|---|
| AutoConcepção | `concept.regularise`, `concept.validate`, `concept.generate` (já existiam) | Regularizar e gerar BIM | 1 |
| AutoModelação | `bim.walls.create` (já existia) | — | — |
| **AutoMEP — Instalações técnicas** (0.722–0.754) | `doc.mep.zones.list`, `doc.mep.zone.add`, `doc.mep.zone.set`, `doc.mep.zone.remove`, `doc.mep.zones.propose`, `doc.mep.zones.state`, `doc.mep.budget`, `doc.mep.budget.price`, `doc.mep.budget.rate`, `doc.mep.budget.prices`, `doc.mep.rain.generate`, `doc.mep.rain.tank`, `doc.mep.rain.gutter`, `doc.mep.rain.state`, `doc.mep.pieces.generate`, `doc.mep.pieces.add`, `doc.mep.pieces.state`, `doc.mep.gas.generate`, `doc.mep.gas.state`, `doc.mep.solar.generate`, `doc.mep.solar.state`, `doc.mep.hvac.loads`, `doc.mep.hvac.generate`, `doc.mep.hvac.state`, `doc.mep.telecom.generate`, `doc.mep.telecom.state`, `doc.mep.made.clear`, `doc.mep.configure`, `doc.mep.needs`, `doc.mep.water.generate`, `doc.mep.alternatives`, `doc.mep.alternatives.keep`, `doc.mep.alternatives.forget`, `doc.mep.supply.options`, `doc.mep.supply.place`, `doc.mep.supply.data`, `doc.mep.supply.state`, `doc.mep.sewer.chambers`, `doc.mep.sewer.chamber`, `doc.mep.sewer.state`, `doc.mep.sheets`, `doc.mep.look`, `doc.mep.update`, `doc.mep.size`, `doc.mep.state`, `doc.mep.water.lock`, `doc.mep.water.clear`, `doc.mep.electric.generate`, `doc.mep.electric.state`, `doc.mep.electric.lock`, `doc.mep.electric.clear`, `doc.mep.connectivity`, `doc.mep.clashes`, `doc.mep.overview` | Configurar instalações; Analisar necessidades técnicas; Gerar águas e esgotos; Comparar alternativas das redes; Esgotos até à rua; Folhas das redes; Aspeto das redes no papel; Reservatório e bomba; Atualizar instalações; Pré-dimensionar redes; Estado das redes; Trancar e Destrancar as redes selecionadas; Tirar as redes automáticas; Gerar eletricidade e luz; Estado da eletricidade; Trancar e Destrancar pontos e equipamentos; Tirar a eletricidade automática; Gerar telecomunicações; Estado das telecomunicações; Calcular cargas térmicas; Gerar climatização e extração; Estado da climatização; Gerar energia solar; Estado da energia solar; Gerar rede de gás; Estado da rede de gás; Gerar águas pluviais; Estado das águas pluviais; Tirar outras instalações automáticas; Definir zonas técnicas; Propor courettes; Verificar as zonas técnicas; Verificar conectividade; Verificar incompatibilidades; botão «Abrir o Centro MEP» | módulo próprio — `docs/ARQSYNTH_AUTOMEP.md` |
| **AutoCoordination — Coordenação** (0.738, painel na 0.740, dependências e ensaio na 0.745) | `doc.coord.pending`, `doc.coord.update`, `doc.coord.related`, `doc.coord.impact`, `doc.coord.change` | O que está desatualizado; Atualizar o que é seguro; O que depende do elemento selecionado; O que acontece se mudar o elemento selecionado | módulo próprio — `docs/ARQSYNTH_AUTOCOORDINATION.md` |
| **AutoFurnishing** (0.677) | `doc.furnish.rooms`, `doc.furnish.check`, `doc.furnish.clear` | Mobilar os compartimentos; Verificar circulação e colisões; Tirar o mobiliário automático | módulo próprio — `docs/ARQSYNTH_AUTOFURNISHING.md` |
| **AutoFinishing** (0.684) | `doc.finish.rooms`, `doc.finish.check`, `doc.finish.quantities`, `doc.finish.clear`, `doc.finish.lock` | Aplicar acabamentos; Atualizar os acabamentos; Verificar os acabamentos; Quantidades dos acabamentos; Tirar os acabamentos automáticos; Trancar / Destrancar os acabamentos selecionados | módulo próprio — `docs/ARQSYNTH_AUTOFINISHING.md` |
| **Documentação Técnica — AutoDetails** (0.701–0.702) | `doc.details.junctions`, `doc.details.analyse`, `doc.details.register`, `doc.details.draw`, `doc.details.choose`, `doc.details.index` | Detetar encontros construtivos; Analisar necessidades de pormenorização; Gerar a lista de pormenores; Desenhar pormenores; Retirar / Repor na lista os pormenores da seleção; Gerar índice de pormenores | módulo próprio — `docs/ARQSYNTH_AUTODETAILS_AUTOSPEC.md` |
| **Documentação Técnica — AutoSpecification** (0.701) | `doc.techdoc.configure`, `doc.spec.generate`, `doc.spec.paragraph`, `doc.spec.check`, `doc.spec.issue`, `doc.spec.export` | Configurar documentação; Gerar memória descritiva; Gerar memória justificativa; Acrescentar texto do projetista; Verificar consistência documental; Emitir memória descritiva (exportar: Mais ▸ Exportar a memória descritiva…, não é automação — escreve ficheiros) | módulo próprio — `docs/ARQSYNTH_AUTODETAILS_AUTOSPEC.md` |
| **AutoVisualSchedule — Mapas visuais** (0.713) | `doc.visual.find`, `doc.visual.map`, `doc.visual.card`, `doc.visual.group`, `doc.visual.update`, `doc.visual.check`, `doc.visual.compare`, `doc.visual.issue`, `doc.visual.set`, `doc.visual.where`, `doc.visual.export` | Mapa de bancadas das instalações sanitárias; Gerar mapa visual; Gerar ficha individual (e botão direito ▸ Gerar ficha visual); Gerar catálogo de componentes; Gerar mapa para fornecedor; Gerar consulta de preços; Gerar mapa de instalação; Gerar mapa de fabrico; Agrupar componentes semelhantes; Comparar componentes; Atualizar mapas; Verificar mapas visuais; Emitir mapas visuais (exportar: Mais ▸ Exportar mapas visuais…, não é automação — escreve ficheiros) | módulo próprio — `docs/ARQSYNTH_AUTOVISUALSCHEDULE.md`; é a extensão visual de AutoSchedules, AutoViews, AutoDimension, AutoSheet e AutoPublish, sem motores novos |
| AutoCotagem | `doc.dimensions.exterior`, `doc.dimensions.interior`, `doc.dimensions.clear` | Cotar por fora; Cotar por dentro; Cotar as plantas; Tirar as cotas automáticas | 1 → 2 |
| AutoAnotação | `doc.openings.renumber` | Numerar portas e janelas | 1 → 3 |
| AutoVistas | — | — | 5 |
| AutoMapas | — | — | 5 |
| AutoPaginação | `doc.sheets.by_storey` | Folhas por piso | 1 → 6 |
| AutoVerificação | `doc.check.run`, `doc.model.summary` | Verificar o projeto | 1 → 7 |
| AutoPublicação | — | — | 7 |
| AutoFluxos | as automações do utilizador | Documentação base | 1 → 8 |

Um grupo sem comandos não aparece na interface (não há botões sem função).

---

## 4. Fases

### Fase 1 — Fundação — **Testada (0.674.0)**

| Item | Estado |
|---|---|
| Análise do código, diagnóstico, este roteiro | Feito |
| Motor central (`model/automation.py`): correr um fluxo num só passo de desfazer, tudo-ou-nada, ensaio sem alterar o projeto, cancelar entre passos, limite de tempo, registo de execução | Testada |
| Registo de comandos: o existente, com `external` e 7 comandos `doc.*` | Testada |
| Formato e validação dos fluxos | Testada |
| Biblioteca local: guardar, duplicar, mudar o nome, apagar, importar, exportar, favoritos, histórico | Testada |
| Sistema de perfis: formato, 7 perfis de origem por fase, perfil do projeto guardado e com desfazer, importar/exportar/duplicar | Testada (as automações de origem já leem a preferência das cotas e o papel das folhas do perfil) |
| Aba Automação: ícone na barra da esquerda, biblioteca por grupos, favoritos, parâmetros, onde corre, Ensaiar, Executar, resultado, histórico | Testada (painel fora do ecrã e percurso na janela real) |
| Aba Concepção preservada | Sem alterações no código dela; o percurso da janela abre-a e fecha-a a partir da Automação, e os testes que ela já tinha passam |

Resultados dos testes da 0.674.0 (2026-12-09):

- Testes novos sem janela: 137 (formato 30, motor 27, biblioteca e perfis 31, comandos da documentação 30, painel
  19), todos a passar.
- Janela real (`ARQBIM_GUI_ONLY=automation_flow`, no Linux do Windows): 8 verificações, todas a passar —
  `automacao_abre_o_painel`, `automacao_ensaia_sem_alterar`, `automacao_executa_num_passo`,
  `automacao_repetir_nao_duplica`, `automacao_perfil_do_projeto`, `automacao_preserva_a_concepcao`,
  `automacao_recolhe_o_painel`, `janela_nao_cresce`. Captura: `tests/saida_gui/674_automacao.png`.
- Bateria completa sem janela (Windows): 1968 testes, 2 falhas — `test_core.Panorama.test_rendered` e
  `test_render.RealisticRender.test_render`, ambas porque o Windows bloqueou uma biblioteca do render realista
  («An Application Control policy has blocked this file», `mitsuba/plugins/sunsky.dll`). Não têm relação com a
  automação.
- O que foi gravado (o commit, sem o trabalho por gravar de outra sessão) foi testado à parte, numa cópia: os 160
  testes da automação e dos comandos, e três percursos da janela real — Automação (8/8), Concepção (20/20) e
  «os painéis cabem nas colunas».
- **Falha que já existia** (igual na versão 0.673, sem a Automação): em «os painéis cabem nas colunas», o painel
  da Biblioteca mede 277 px numa coluna de 270 px e tira 7 px à vista. O painel da Automação cabe (128 px). Fica
  por corrigir fora deste roteiro.
- **Não corrida**: a bateria completa da janela (`gui_smoke.py` inteiro, cerca de 630 verificações). Só correram
  os três percursos acima. O `gui_smoke.py` tem alterações por gravar de outra sessão de trabalho (barra de
  título nova); a bateria inteira deve correr quando esse trabalho estiver fechado.

Limitações conhecidas da Fase 1:

- A interface mostra a biblioteca e as propriedades **no mesmo painel da coluna esquerda** (biblioteca em cima,
  propriedades e resultado em baixo); o painel direito próprio do pedido (§4.3) fica para a Fase 8, com o editor.
- Não há editor de fluxos na janela: uma automação própria faz-se duplicando uma de origem, ou importando um
  ficheiro `.json` (o formato está no §2.2). O editor em sequência e o editor por nós são a Fase 8.
- O ensaio mostra **quantos** elementos seriam criados, alterados e removidos em cada passo, em texto; não os
  desenha na vista (a pré-visualização gráfica das cotas vem na Fase 2).
- Cancelar só entre passos. Um passo longo não se interrompe.
- `doc.openings.renumber` numera **todas** as portas e janelas de novo (é a função que já existia); a numeração que
  não mexe nas marcas já dadas é da Fase 3.
- `doc.sheets.by_storey` não repete uma folha com o mesmo nome (não duplica), mas não atualiza uma folha existente.
- As mensagens de erro de parâmetros dos comandos continuam em inglês (resto já anotado na Concepção); as da
  validação dos fluxos estão em português e inglês.
- Os comandos da documentação ainda não substituem os botões da fita (Anotar ▸ Cotas exteriores continua a ser a
  ferramenta de rato, que usa a mesma função de cálculo). O acesso contextual pelo mesmo comando (§22) faz-se
  grupo a grupo, nas fases 2–7.

### Fase 2 — AutoCotagem — **Em desenvolvimento** (parte já existia; passos 2.1 e 2.2 feitos)

Já existe: filas exteriores (vãos, paredes, cantos, total) em contornos de qualquer forma; interiores; referências;
associatividade; escala. Passos, um por versão:

| Passo | O quê | Estado |
|---|---|---|
| 2.1 | Qualidade das cotas interiores automáticas: a linha com folga às paredes em compartimentos não retangulares; cantos de paredes não unidas sem cota falsa | **Testada** (0.675.0) |
| 2.2 | Reexecutar preserva o que o arquiteto fez numa cota automática (linha arrastada, cadeado, texto próprio, linhas de chamada ajustadas, tipo de cota); sem alterações no modelo, não mexe em nada | **Testada** (0.676.0) |
| 2.3 | Afastamentos das filas (mm de papel) lidos do perfil; ligar e desligar filas na própria automação | Planeada |
| 2.4 | Cotas com «referência perdida» (o elemento foi apagado): comando que as encontra, automação que as lista e as tira | Planeada |
| 2.5 | Cotar só a seleção (as paredes escolhidas) e só a vista ativa | Planeada |
| 2.6 | Cadeia dos eixos estruturais (grelha) e de implantação (limites do terreno) | Planeada |
| 2.7 | Pré-visualização gráfica na vista antes de aplicar | Planeada |
| 2.8 | Posições candidatas e função de custo (com a Fase 4) | Planeada |

Testes a acrescentar: paredes curvas, pátios (compartimento com um vazio ao meio).

#### Passo 2.1 — cotas interiores escolhidas pelo programa (0.675.0) — **Testada**

Vale para «todos os compartimentos» (os comandos `doc.dimensions.interior` e a ferramenta do rato com
«Compartimentos: Todos»). O clique num só compartimento não mudou: a cota passa pelo ponto clicado.

Como funciona (`model/auto_dims.py`, determinístico, sem IA):

1. **O compartimento** é o vazio entre as paredes. Onde duas paredes só se encostam no canto (não unidas) fica um
   entalhe de meia espessura de parede; `_without_notches` tira-o (dois lados seguidos mais curtos que meia parede
   + 1 cm, entre lados compridos, e só se a área tirada for a do entalhe). Um nicho verdadeiro fica.
2. **Onde passa cada linha** (`_best_line`): o compartimento é cortado em faixas nos seus cantos; ganha a faixa onde
   o compartimento é mais comprido nessa direção (num L, U ou T: o comprimento todo), desde que tenha pelo menos
   50 cm de largura; em caso de empate, a mais larga, depois a primeira. Faixas que só diferem por um degrau de
   menos de 25 cm contam como uma.
3. **Posição dentro da faixa**: a largura a três quartos (longe do nome do ambiente, que está ao meio); a
   profundidade ao meio, ou 20 % para a esquerda ou para a direita se ao meio passar a menos de 5 mm de papel do
   valor de outra cota do compartimento. Nunca a menos de 25 cm (`CLEAR`) dos lados da faixa.
4. **Cantos interiores**: a cota é partida nos cantos do compartimento que ficam entre os dois extremos, menos os
   de degraus com menos de 25 cm e os que deixariam um troço com menos de 25 cm.

Testes: `tests/test_auto_dims_rooms.py` (13: retângulo, L, U, T com paredes unidas e só encostadas, nicho
verdadeiro, parede inclinada, dois compartimentos, compartimento estreito, escalas 1:100 e 1:50, o comando e a
repetição) e, na janela real, `automacao_cota_por_dentro_em_L` (captura
`tests/saida_gui/675_automacao_cotas_interiores.png`). Os testes que já existiam das cotas interiores (0.400–0.409)
passam sem alterações. Na casa de exemplo os números fixados nos testes da Fase 1 mudaram de propósito (23 → 20
cotas interiores: saíram três troços de 9 cm).

Resultados da 0.675.0 (2026-12-09): bateria completa sem janela — 1981 testes, as mesmas 2 falhas da 0.674 (o
Windows bloqueia bibliotecas do render realista); janela real — percursos `automation_flow` (9/9),
`exterior_dims_flow` com `interior_dims_flow` e `auto_dims_flow` (todos a passar). A bateria completa da janela
continua por correr (ver Fase 1).

Limitações conhecidas do passo 2.1:

- Não evita o nome do ambiente, o mobiliário nem as cotas de outros compartimentos (é a Fase 4, com as caixas
  reais dos textos). A folga ao valor das outras cotas é uma distância fixa (5 mm de papel), não a largura real do
  texto.
- Num compartimento com menos de 1 m numa direção, o valor de uma cota pode ficar a menos de 5 mm da linha da
  outra: não há onde pôr melhor sem tirar a cota para fora do compartimento.
- Um compartimento em L muito desigual (uma sala grande com um corredor comprido ao lado) é medido pelo
  comprimento total, e a largura própria da sala não tem cota separada. Cotar cada «retângulo» do compartimento
  fica para o passo 2.8.
- Compartimentos fechados por paredes curvas: não testado.

#### Passo 2.2 — repetir mantém o que foi feito à mão (0.676.0) — **Testada**

Até à 0.675 repetir a cotagem tirava todas as cotas automáticas da planta e fazia-as de novo. Agora
(`model/dims_again.py`, determinístico):

- **Cada troço sabe como foi feito** (`Dimension.auto`, guardado no ficheiro do projeto): a fiada a que pertence
  (do lado: vãos, paredes, cantos, total; do compartimento: largura, profundidade, parede), onde o programa pôs a
  linha, o tipo de cota, os dois extremos por palavras e quantos troços tinha a fiada.
- **Ao repetir**, fiada a fiada:

  | A fiada que o programa faria agora… | O que acontece |
  |---|---|
  | é igual à que lá está (mesmos extremos, mesma linha automática, mesmo tipo) | Fica como está, com tudo o que lhe foi feito à mão. Se todas estão assim, não há passo de desfazer |
  | é diferente (janela nova, outra escala, outro tipo pedido) | É feita de novo; vai para a linha para onde tinha sido arrastada, e cada troço com os mesmos extremos fica com o seu texto, cadeado, linhas de chamada, «IG» e tipo |
  | corresponde a uma cujos troços foram mudados à mão (linha de chamada apagada ou levada para outra referência, troço apagado, fiada continuada) | A do arquiteto fica como está; a automática não é feita. Apagando-a, a automática volta |
  | já não é feita (fiada desligada, compartimento que deixou de existir) | É tirada |

- **O que não pôde ser mantido é contado** (`lost_by_hand` no resultado do comando; o painel e a mensagem da
  ferramenta dizem-no): nunca é tirado em silêncio.
- Uma parede apagada não conta como «mudado à mão»: a fiada é refeita.
- As cotas automáticas de versões anteriores (sem `auto`) são refeitas uma vez; cada troço com os mesmos extremos
  leva o cadeado, o texto, as linhas de chamada e o «IG» que tinha.
- Resultado dos comandos `doc.dimensions.exterior` / `interior`: `created` e `removed` (só o que mudou),
  `dimensions` (quantas há agora), `unchanged`, `by_hand`, `lost_by_hand`.
- A ferramenta do rato para **um** compartimento (clique) continua a substituir as cotas desse compartimento: o
  clique diz onde passa a linha.

Testes: `tests/test_auto_dims_again.py` (15) e, na janela real, `automacao_mantem_ajustes_manuais` (captura
`tests/saida_gui/676_automacao_ajustes_mantidos.png`).

Limitações conhecidas do passo 2.2:

- O valor de uma cota arrastado para outro sítio (o texto, não a linha) é mantido como «texto próprio» do troço;
  se o troço mudar de extremos, perde-se e é contado.
- Uma fiada do arquiteto (troços mudados à mão) deixa de acompanhar o modelo: uma janela nova nessa parede não
  entra nela. É de propósito (o programa não desfaz o que o arquiteto fez), mas não há ainda um aviso na planta
  a dizer «esta fiada já não é automática».
- Se o compartimento mudar de forma ao ponto de o programa lhe dar outro nome interno (o ponto ao centro muda),
  as cotas interiores dele são refeitas e os ajustes contam como perdidos.
- Cotas automáticas copiadas para outro piso ou coladas noutro projeto levam a marca de «automáticas» consigo.

Observado na Fase 1 e ainda por resolver:

- **Cotas por fora sobre os símbolos de alçado**: numa planta pequena as filas de cotas passam por cima dos
  marcadores N/S/E/O (ver `tests/saida_gui/674_automacao.png`). É matéria do AutoLayout (Fase 4).

### Fase 3 — AutoAnotação — **Planeada**

Etiquetas de portas e janelas na planta; modelos de etiquetas com campos; numeração estável (só o que não tem
marca; por piso, tipo, sequência espacial); posição da etiqueta do ambiente com espaço livre (Polylabel) e mobiliário;
etiquetas exteriores com linha de chamada.

### Fase 4 — AutoLayout — **Planeada**

Caixas reais dos textos (já há `dim_layout.text_width`), índice espacial (`shapely.STRtree`), obstáculos, posições
candidatas, custo com pesos, restrições obrigatórias à parte das preferências, conflito explícito quando não há
solução.

### Fase 5 — AutoVistas e AutoMapas — **Planeada**

Comandos para criar cortes e alçados propostos, aplicar modelos de vista pelo perfil, duplicar vista (não existe);
comandos para criar as tabelas do perfil e pô-las em folhas.

### Fase 6 — AutoPaginação — **Planeada**

Caixa da vista com cotas e anotações; alternativas quando não cabe (formato, orientação, escala permitida, dividir,
mais folhas) sem mudar a escala em silêncio; critérios de composição e prioridades; numeração por disciplina
(`AR-001`); bloquear vistas e folhas; números publicados preservados.

### Fase 7 — AutoVerificação e AutoPublicação — **Planeada**

Verificações documentais (ambientes sem nome, cotas sem referência, vistas fora da folha, códigos repetidos…) como
regras do Verificador; publicar sem a janela (PDF, imagens, DXF/DWG, IFC, tabelas) numa estrutura de pastas; estado
publicado e revisões.

### Fase 8 — AutoFluxos — **Planeada**

Editor em sequência; editor por nós (sobre o Gráfico Visual); painel de propriedades à direita; repetição e
ramificação.

### Módulo AutoFurnishing — Equipamento e organização espacial automática — **Em desenvolvimento** (0.677.0–0.683.0)

Módulo integrante do motor (pedido «ARQSYNTH AUTOMATION ENGINE — AUTOFURNISHING»): **não tem motor próprio**. Os
seus comandos estão no registo único, correm pelo motor desta automação (um passo de desfazer, Ensaiar que não
altera o projeto, histórico) e as suas automações estão no grupo **AutoFurnishing** da aba Automação. A
especificação, as 10 fases próprias e as limitações estão em **`docs/ARQSYNTH_AUTOFURNISHING.md`**.

| Fase do AutoFurnishing | Estado |
|---|---|
| 1 Fundação geométrica (objetos inteligentes, envelopes, compartimento, aberturas, colisões) | **Testada (0.677.0)** |
| 2 Circulação (Spatial Flow Engine: percursos com largura, estrangulamento, manobra) | **Testada (0.677.0)** |
| 3 Habitação | **Testada** — quartos e escritório (0.677.0); salas de estar, de jantar e de estar e jantar, com relações entre peças (TV em frente ao sofá, cadeiras à volta da mesa) (0.678.0) |
| 4 Sanitários e cozinhas | instalações sanitárias testadas (0.679.0: louças do programa com as ligações, banheira que dá lugar ao duche, lava-mãos, folgas da sanita, parede das águas) e cozinhas (0.680.0: bancada à medida das paredes livres, em linha, em L ou com o frigorífico noutra parede; móveis, tampo e aparelhos do programa; triângulo de trabalho) — **Testada**; sem U, paralela nem ilha |
| 6 Tipologias especializadas · 7 Paisagismo · 8 Estacionamento · 9 Documentação · 10 Fluxos e IA | Planeadas |
| 5 Otimização | **Testada** — alternativas mostradas e escolhidas na aba Automação, guardadas no compartimento (0.681.0); peças trancadas com o resto arrumado à volta (0.682.0) |
| Integração com a Concepção (modo conceptual) | **Testada (0.683.0)** — os compartimentos regularizados mobilados como estudo antes do BIM, desenhados no quadro da Concepção; aviso na validação quando o equipamento da função não cabe; o estudo passa para o BIM com nova verificação. Sem alternativas nem peças à mão na Concepção |

O que usa do motor central: `commands.command` (registo), `automation.run` (transação, ensaio, contexto — o piso
ativo, a seleção), `native._FLOWS` (automações de origem), `automation_panel.step_words` (o resultado em
palavras). O que acrescentou ao motor: o grupo «furnishing» em `flow.CATEGORIES`; e, no painel, um passo que não
se aplica por ser o gémeo de outro que correu (o mesmo comando para outro «Onde») deixa de ser dito.

### Módulo AutoFinishing — Acabamentos automáticos — **Em desenvolvimento** (0.684.0–0.690.0, 0.695.0–0.700.0)

Módulo integrante do motor (pedido «ARQSYNTH AUTOMATION ENGINE — AUTOFINISHING»), como o AutoFurnishing: **não
tem motor próprio** nem gerador de geometria próprio. Decide o quê, onde e porquê (perfil da função do
compartimento, regras do equipamento, opções guardadas no compartimento) e manda fazer pelo **gerador de
revestimentos que já existia** (0.562–0.572: `IfcCovering` com tipo e camadas, face da parede com os vãos,
paginação, quantidades, revestimento que segue a parede). Lê o que o AutoFurnishing pôs (base de duche, banheira,
lavatório, bancada com o tampo e os móveis superiores). Comandos no registo único, automações no grupo
**AutoFinishing** da aba Automação, um passo de desfazer, Ensaiar. Especificação, 8 fases e limitações:
**`docs/ARQSYNTH_AUTOFINISHING.md`**.

| Fase do AutoFinishing | Estado |
|---|---|
| 1 Fundação · 2 Acabamentos interiores · 3 Integração funcional | **Testada (0.684.0)** no caso pedido para começar: instalação sanitária e cozinha residencial (reconhecimento, faces, materiais, parcial/integral, vãos, equipamento, atualização, quantidades, ensaio, edição à mão, desfazer) |
| Compartimentos correntes (perfil geral: reboco e pintura, só a pintura onde a parede ou a laje já tem reboco) | **Testada (0.685.0)** |
| Perfis do arquiteto em JSON (importar pelo botão das automações, formulário para preencher à mão ou por IA, verificação campo a campo, perfil escolhido para um compartimento) | **Testada (0.686.0)** |
| Remates: o revestimento das paredes assenta no pavimento acabado e para debaixo do teto; nas esquinas interiores o mais fino encosta ao mais grosso (por alturas), nas exteriores o mais grosso continua; guardado em cada revestimento | **Testada (0.687.0)** |
| 4 Paginação contínua: uma grelha por parede para todas as suas zonas, fiadas a partir do pavimento acabado, uma grelha de pavimento por piso (a do maior compartimento) | **Testada (0.688.0)** |
| Camadas por baixo do acabamento: a impermeabilização da zona de duche e do pavimento da instalação sanitária, camadas próprias no ficheiro do arquiteto, construídas no revestimento, medidas e ditas como especificação | **Testada (0.689.0)** |
| 7 Documentação (parte): plantas de acabamentos por piso (compartimentos pela cor do pavimento, códigos P/Rd/R/T, legenda) e mapa de acabamentos, em folhas | **Testada (0.690.0)** |
| 1 Fundação (parte): ficha técnica dos materiais no painel Materiais (as propriedades do pedido §4, genérico / produto, fonte), todas «não definida» de origem, guardada no IFC; 6 Quantificação (parte): consumo pelo rendimento e custo estimado pelo preço da ficha, o que falta dito | **Testada (0.695.0)** |
| Substituir materiais (genérico → produto): em todo o projeto ou só nos revestimentos, guardado para o que se fizer depois; no painel Materiais e como automação | **Testada (0.696.0)** |
| 2 Acabamentos interiores (parte): tetos falsos (gesso cartonado, hidrófugo, modular 60 × 60) à altura pedida, as paredes debaixo dele, a pintura nele; o que ele encontra (vigas, condutas, luminárias, vãos, mobiliário, um teto feito à mão, laje baixa) dito e nunca mudado; medidos | **Testada (0.697.0)** |
| 4 Paginação (otimização): o início das peças por prioridade — menor desperdício, menor número de cortes, simétrica, alinhada com as portas, com o equipamento, melhor composição visual —, a restrição do corte mínimo primeiro; «Comparar paginações» mostra as alternativas | **Testada (0.698.0)** |
| 7 Documentação (parte): alçados interiores — um por parede de cada compartimento acabado, visto de dentro, com os acabamentos pela cor do código, as etiquetas e as alturas; folha do compartimento com a tabela dos acabamentos; marcas na planta de acabamentos | **Testada (0.699.0)** |
| Modo conceptual (§23 do pedido): perfil, pavimento e parede de destaque nos compartimentos da aba Concepção; o quadro com a cor e as juntas dos pavimentos e as paredes de destaque; a estimativa das áreas pelo mesmo motor de zonas; o pavimento do estudo dá lugar ao do perfil; «Acabar no BIM os compartimentos gerados» com o que cada compartimento guardou, áreas do modelo ao lado das estimadas | **Testada (0.700.0)** |
| 5 Expansão construtiva · 6 Quantificação (resto) · 7 Documentação (resto) · 8 Integração avançada | Planeadas |

O que acrescentou ao motor: o grupo «finishing» em `flow.CATEGORIES`; `covering_targets.room_faces` (cada lado do
compartimento com a face da parede virada para ele), que a cobertura de um compartimento da 0.565 pode passar a
usar.

### Módulo AutoStructure — Concepção estrutural automática — **Em desenvolvimento** (0.691.0–0.694.0)

Módulo integrante do motor (pedido «ARQSYNTH BIM & CAD — AUTOSTRUCTURE»), como o AutoFurnishing e o AutoFinishing:
**não tem motor próprio nem elementos próprios**. Decide onde ficam os pilares e as vigas (linhas de apoio, vão
máximo da estratégia, continuidade entre pisos) e cria-os com os pilares e vigas que o programa já tinha — IFC,
presos, recortados nas paredes, lidos pelo modelo analítico e pela análise existentes. Especificação, regras,
fases e limitações: **docs/ARQSYNTH_AUTOSTRUCTURE.md**.

| Fase do módulo | Estado |
|---|---|
| 1 Concepção geométrica: estratégia (objetivo, contexto, vão, tipos) no projeto; leitura de todos os pisos; linhas de apoio pelos painéis de laje; pilares de cima para baixo; vigas pelo eixo; zonas por ambiente; conflitos; continuidade vertical; regenerar; cadeado | **Testada (0.691.0)** — primeiro caso completo |
| 1 Pilar que nasce em viga de transição: por cima de um vão de uma linha de apoio, a viga da linha; por cima de uma passagem ou de um ambiente fechado, uma viga de parede a parede com um pilar em cada ponta; aviso (a calcular pelo engenheiro); a continuidade vertical reconhece o pilar em viga | **Testada (0.692.0)** |
| 1 Lajes geradas: uma por cima de cada piso (o chão do piso de cima e a cobertura), até à face de fora das vigas das fachadas, com a espessura do tipo escolhido; a laje do arquiteto fica; regenerar, trancar e tirar como os pilares e as vigas | **Testada (0.693.0)** |
| 1 Aberturas nas lajes geradas: onde chega uma escada (a planta dos lanços, até ao último espelho) e onde passa a caixa de um elevador; regenerar refaz só a laje que mudou; avisos de viga e de pilar na abertura | **Testada (0.694.0)** |
| 1 (resto): zonas desenhadas, vigas sem parede por baixo para os painéis, núcleos, paredes resistentes, fundações preliminares | Planeadas |
| 2 Pré-dimensionamento · 3 Custos, alternativas e optimização · 4 Modelo analítico e relatório · 5 Regulamentos | Planeadas |

O que acrescentou ao motor: o grupo «structure» em `flow.CATEGORIES`; `structure_words` / `structure_lines` no
painel. Nada foi mudado no motor.

### Módulo AutoMEP — Instalações técnicas — **Em desenvolvimento** (0.722.0–0.754.0)

Pedido «AutoMEP — Motor de concepção, geração, dimensionamento e compatibilização automática das instalações
técnicas» (2026-12-22, palavra por palavra em `docs/ARQSYNTH_AUTOMEP_PEDIDO.md`). Sem motor próprio, sem geometria
própria e sem conectores próprios: lê as ligações IFC que o programa já dava a louças, aparelhos e unidades, e usa o
detector de colisões e os cálculos que já existiam. Plano por passos, regras e limitações:
**docs/ARQSYNTH_AUTOMEP.md**.

| Passo | Estado |
|---|---|
| 1 Dados do local, necessidades por ambiente, grafo comum das redes, conectividade, incompatibilidades | **Testada (0.722.0)** |
| 2 Prumadas partilhadas e redes de água e esgotos do edifício inteiro | **Testada (0.723.0)** |
| 3 Pré-dimensionar tudo num botão, estados por rede | **Testada (0.724.0)** |
| 4 Instalações elétricas e iluminação pelo mobiliário e pelos equipamentos | **Testada (0.725.0)** |
| 5 Centro MEP: lista, isolar, ocultar, transparente e mapas dos resultados | **Testada (0.726.0)** |
| 6 Atualizar só o que mudou, com aviso na vista | **Testada (0.728.0)** |
| 7 Prioridades de concepção e alternativas das redes lado a lado | **Testada (0.729.0)** |
| 8 Reservatórios, autonomia e bombagem | **Testada (0.730.0)** |
| 9 Ventilação dos esgotos, caixas de visita e saída até à rua | **Testada (0.731.0)** |
| 10 Plantas por rede, esquemas verticais e isometrias em folhas | **Testada (0.732.0)**; cortes técnicos, pormenores e orçamento por fazer |
| 11 Outros sistemas | Telecomunicações **Testada (0.733.0)**; climatização **Testada (0.734.0)**; energia solar **Testada (0.735.0)**; gás **Testada (0.736.0)**. O que falta do pedido: `docs/ARQSYNTH_AUTOMEP.md` §9-A |
| 12 Águas pluviais: caleiras, ralos e tubos de queda | **Testada (0.741.0)** |
| 13 Destino das águas pluviais: colectores, caixas e descarga | **Testada (0.742.0)** |
| 14 Aproveitamento da água da chuva: reservatório, torneiras de rega e rede não potável | **Testada (0.743.0)** |
| 15 Medições e orçamento das redes, com os preços do arquitecto | **Testada (0.744.0)** |
| 16 Zonas técnicas: regras de passagem, courettes propostas e verificação | **Testada (0.746.0)** |
| — Água quente a partir de um piso do meio: um só tubo vertical, sem cruzamentos | **Testada (0.747.0)** |
| — Tubos de água a direito de um compartimento para o do lado | **Testada (0.748.0)** |
| — Ramais e tubos verticais que não passam uns pelos outros | **Testada (0.749.0)** |
| — Mover um tubo à mão, com os ligados a acompanhar | **Testada (0.750.0)** |
| — Mover uma louça leva os tubos dela | **Testada (0.752.0)** |
| — Alçados, cortes e pormenores das instalações em folhas | **Testada (0.753.0)** |
| — Tubos de cobre, condensados e condutas da climatização | **Testada (0.754.0)** |

O que acrescentou ao motor: o grupo «mep» em `flow.CATEGORIES`; as palavras dos comandos `doc.mep.` no painel; os
textos juntos aos da Automação. Nada foi mudado no motor.

### Módulo AutoCoordination — Coordenação — **Em desenvolvimento** (0.745.0)

Escolhido pelo dono a 2026-12-22. Sem motor próprio: pergunta a cada módulo pela verificação que ele já tem e junta as
respostas numa lista com níveis. Regras, passos e limitações: **docs/ARQSYNTH_AUTOCOORDINATION.md**.

| Passo | Estado |
|---|---|
| 1 «O que está desatualizado» e «Atualizar o que é seguro» | **Testada (0.738.0)** |
| 2 Painel «Coordenação»: verifica sozinho, leva ao elemento, filtros, folhas que mostram o que mudou | **Testada (0.740.0)** |
| 3 «O que depende disto» e «Antes de mudar» (ensaio e alteração com aceitação de cada conflito) | **Testada (0.745.0)** |
| 4 Modos e bloqueios · 5 Histórico · 6 Verificações invalidadas · 7 Ficheiros externos · 8 Custo de uma alteração · 9 Regras configuráveis | Planeadas |

O que acrescentou ao motor: o grupo «coordination» em `flow.CATEGORIES`; as palavras dos comandos `doc.coord.` no painel; o
registo de como as cotas automáticas foram pedidas (`Document.automation["dims"]`).

### Módulos AutoDetails e AutoSpecification — Documentação Técnica — **Em desenvolvimento** (0.701.0–0.712.0)

Pedido «ARQSYNTH BIM & CAD — AutoDetails & AutoSpecification». Sem motor próprio: biblioteca de conhecimento
construtivo, encontros construtivos lidos do modelo, pormenores pedidos por fase e perfil, registo de pormenores com
números estáveis, memória descritiva e justificativa compostas do modelo (sem escrever intenções em nome do autor),
consistência documental, emissão e exportação DOCX/ODT/HTML/PDF. Especificação, algoritmos, estado por fase e
limitações: **docs/ARQSYNTH_AUTODETAILS_AUTOSPEC.md**.

| Fase do pedido | Estado |
|---|---|
| 1 Infraestrutura de conhecimento construtivo (sistemas, regras, encontros, pormenores-modelo, especificações) | **Testada (0.701.0)** — primeira versão |
| 2 Pormenorização arquitetónica — lista, registo, índice e desenho | **Testada (0.701.0–0.702.0)**: o desenho de cada pormenor cortado do modelo, com camadas, etiquetas, espessuras e notas, em folhas próprias (0.702); componentes em esquema e chamadas nas plantas e cortes (0.703); chamadas nos alçados e índice como folha (0.704); pavimentos, revestimentos e tetos falsos (0.705); escadas, guardas e rampas (0.708); patamar e chegada da escada (0.712) |
| 3 Documentação escrita — memória descritiva e justificativa, campos, parágrafos, versões, exportação | **Testada (0.701.0)**; caderno de encargos com artigos, medições, pormenores e mapas (0.706); reboco, betão e rodapés medidos (0.711); editor por fazer |
| 4 Coordenação documental — auditoria e versões | **Testada (0.701.0)** em parte; referências cruzadas pormenor ↔ caderno de encargos (0.707), mapa de vãos (0.709) e pormenor ↔ memória (0.710) |
| 5 Pormenorização especializada · 6 Gestão avançada | Planeadas |

O que acrescentou ao motor: os grupos «details» e «specification» em `flow.CATEGORIES`; `techdoc_lines` e as
palavras dos comandos `doc.details.` / `doc.spec.` / `doc.techdoc.` no painel; os textos juntos aos da Automação.
Nada foi mudado no motor.

### Fase 9 — IA opcional — **Planeada**

Linguagem natural → fluxo no formato do §2.2, validado localmente, mostrado, guardado; fornecedores e custos.

### Fase 10 — ArqSynth CAD — **Planeada**

Adaptador CAD (linhas, camadas, blocos → categorias, com incerteza dita), o mesmo `core/automation`.

---

## 5. Decisões

| N.º | Decisão | Estado |
|---|---|---|
| A1 | Um só registo de comandos: o da Concepção. Os comandos da documentação chamam-se `doc.*` | Tomada |
| A2 | Biblioteca e perfis na pasta da suite, fora dos projetos | Tomada |
| A3 | A automação inteira é um passo de desfazer; `on_error: stop` desfaz tudo | Tomada |
| A4 | O ensaio corre e desfaz (dá números exatos), em vez de cada comando adivinhar | Tomada |
| A5 | A aba Automação é um painel da coluna esquerda com a vista ativa ao centro (não uma tela própria) | **Por confirmar com o dono** |
| A6 | Valores dos perfis de origem (escalas, papel, filas de cotas por fase) | **Por confirmar** (VALORES-A-CONFIRMAR §16) |
| A7 | Automações de origem não se alteram: duplicam-se | Tomada |
| A8 | AutoFurnishing: os valores ergonómicos (espaço ao lado da cama, frente do roupeiro, larguras de passagem, área a partir da qual um quarto é de casal) são recomendações do programa | **Por confirmar** (VALORES-A-CONFIRMAR §17) |
| A9 | AutoFurnishing: «Onde» começa em «O piso ativo»; aplica a melhor solução e diz quantas alternativas havia | **Por confirmar com o dono** |
| A10 | AutoFurnishing: uma sala de estar com 18 m² ou mais recebe também a mesa de jantar quando o projeto não tem sala de refeições; se o móvel de TV não pode ficar em frente ao sofá, não é posto (e é dito) | **Por confirmar com o dono** (VALORES-A-CONFIRMAR §17) |
| A11 | AutoFurnishing: casa de banho com banheira quando cabe (senão base de duche); bidé opcional; menos de 2,5 m² = sanita e lavatório; lava-mãos novo com o caudal e a descarga de um lavatório | **Por confirmar com o dono** (VALORES-A-CONFIRMAR §17) |
| A12 | AutoFurnishing: cozinha com a bancada feita à medida (linha, L, frigorífico noutra parede); 0,90 m livres à frente; preparação 0,60 m (mínimo 0,30); 0,30 m depois da placa; bancada até 4,80 m; triângulo de trabalho entre 3,60 e 6,60 m; mesa nas cozinhas com 12 m² ou mais; móveis superiores de 1,45 a 2,17 m; pesos do mérito | **Por confirmar com o dono** — docs/VALORES-A-CONFIRMAR.md §17 «Cozinhas (0.680)» |
| A13 | AutoFurnishing: a alternativa escolhida para um compartimento fica mesmo quando se muda «Preferir» ou se volta a correr (só «◀ ▶» ou «Tirar o mobiliário automático» a mudam); até 6 alternativas por compartimento; numa cozinha a primeira é a bancada de maior mérito, não a de maior pontuação do compartimento | **Por confirmar com o dono** |
| A14 | AutoFurnishing: trancar uma peça de um conjunto mantém o conjunto todo (cama e mesas de cabeceira; a bancada inteira de uma cozinha); com uma peça trancada, correr outra vez mantém o arranjo que está de pé à volta dela em vez de saltar para o melhor; «Tirar o mobiliário automático» deixa as trancadas; o cadeado não impede mover a peça à mão | **Por confirmar com o dono** |
| A16 | AutoFinishing: perfil escolhido pela **função** do compartimento (só sanitário e cozinha nesta versão; os outros ditos e não acabados); instalação sanitária com azulejo até 2,10 m e pintura por cima, até ao teto nas paredes da base de duche ou da banheira, lavatório com zona de 1,20 m só no modo «só zonas húmidas»; cozinha com pintura nas paredes, rodapé cerâmico, e na bancada azulejo do tampo até aos móveis superiores (ou 0,60 m); nada por trás dos móveis encastrados nem do frigorífico (opção «Revestir por trás dos móveis»); pavimento por baixo de tudo; cada zona é um Revestimento na face da parede que segue a parede ao vivo, mas equipamento ou perfil que muda só se refaz com «Atualizar os acabamentos»; as opções pedidas ficam guardadas no compartimento; um acabamento mudado à mão fica enquanto a zona existir | **Por confirmar com o dono** (VALORES-A-CONFIRMAR §18) |
| A17 | AutoFinishing, perfil geral: as funções correntes e as não indicadas recebem pavimento porcelânico, rodapé cerâmico, reboco e pintura branca; o reboco só onde a parede ou a laje não o tem nas suas camadas (lido do lado do compartimento); laje não encontrada = sem reboco; as funções especializadas (lavandaria, garagem, técnica, saúde, laboratório, alimentar, segurança, exterior) não são acabadas | **Por confirmar com o dono** (VALORES-A-CONFIRMAR §18) |
| A32 | AutoVisualSchedule: fichas em A3 horizontal por omissão (A4 possível, com as vistas a 1:50) | **Por confirmar com o dono** |
| A33 | AutoVisualSchedule: peças iguais com tolerância de 5 mm; rodadas são a mesma, espelhadas não (quando a categoria tem esquerda e direita) | **Por confirmar com o dono** |
| A34 | AutoVisualSchedule: prefixos dos códigos por categoria (BC, ARM, P, J, GD, CR, MOB, EQ, SAN, EST e os novos LUM, ESP, VD, ESC, RMP, PL, VG, RV, PN, VEG, CMP) | **Por confirmar com o dono** |
| A35 | AutoVisualSchedule: altura de instalação de uma bancada ao tampo, dos outros à base | **Por confirmar com o dono** |
| A36 | AutoVisualSchedule: as seis observações automáticas do pedido §26 ligadas por omissão, cada uma só quando é verdade | **Por confirmar com o dono** |
| A37 | AutoMEP: os conectores do pedido são as ligações IFC (`IfcDistributionPort`) que louças, aparelhos e unidades já tinham; sem entidade nova | **Por confirmar com o dono** |
| A38 | AutoMEP: o grupo chama-se «AutoMEP — Instalações técnicas» | **Por confirmar com o dono** |
| A39 | AutoMEP: os perfis de concepção do pedido §5 (economia, manutenção…) só aparecem quando mudarem o resultado | **Por confirmar com o dono** |
| A40 | AutoMEP: um tubo vertical por uma laje é uma passagem a prever (nota); numa viga ou num pilar é erro | **Por confirmar com o dono** |
| A41–A45 | AutoMEP, geração das redes: alturas e afastamentos, prumadas partilhadas, topo da prumada, lado da entrada e da saída, redes alteradas à mão (`docs/ARQSYNTH_AUTOMEP.md` §11) | **Por confirmar com o dono** |
| A46–A52 | AutoMEP, pré-dimensionamento: quando uma rede é dada como pré-dimensionada, até onde crescem os tubos pela pressão, tubos do arquitecto, aparelho de água quente, chuva, ocupantes (`docs/ARQSYNTH_AUTOMEP.md` §11) | **Por confirmar com o dono** |
| A53–A61 | AutoMEP, eletricidade e iluminação: onde ficam os pontos, quantos, quadros, circuitos, tubos não desenhados de origem, luzes nas plantas (`docs/ARQSYNTH_AUTOMEP.md` §11) | **Por confirmar com o dono** |
| A62–A65 | AutoMEP, Centro MEP: onde se abre, o que é temporário, mapas só com cálculo, cores (`docs/ARQSYNTH_AUTOMEP.md` §11) | **Por confirmar com o dono** |
| A68–A73 | AutoMEP, atualizar: quando corre, redes alteradas à mão, esgoto mais baixo na prumada, o que não anda com a parede, dois ambientes num espaço (`docs/ARQSYNTH_AUTOMEP.md` §11) | **Por confirmar com o dono** |
| A99–A108 | AutoMEP, desenhos das redes: ventilação na planta dos esgotos, nomes das prumadas, palavras que não cabem, escala e papel, folhas que já não são refeitas, letras (`docs/ARQSYNTH_AUTOMEP.md` §11) | **Por confirmar com o dono** |
| A74–A78 | AutoMEP, alternativas: quanto vale cada coisa para cada prioridade, água a 1,5 m/s com «Elevado desempenho», recomendada a Equilibrada, o que se guarda, mesmo edifício mesmo traçado (`docs/ARQSYNTH_AUTOMEP.md` §11) | **Por confirmar com o dono** |
| A160–A165 | AutoCoordination: o que nunca é refeito sozinho, cotas com referência perdida, emitidos, cotas automáticas apagadas ou postas com um clique, pormenores aprovados, mobiliário que tapa vãos (`docs/ARQSYNTH_AUTOCOORDINATION.md` §7) | **Por confirmar com o dono** |
| A166–A168 | AutoCoordination, painel: quando verifica sozinho e o que espera por um clique, primeira verificação a pedido, folhas contadas desde a abertura do painel (§7 do mesmo) | **Por confirmar com o dono** |
| A213–A217 | AutoCoordination, dependências e ensaio: conflitos aceites um a um, elementos com cadeado, o que já vem com visto, o que a lista diz, ensaio só a pedido (§7 do mesmo) | **Por confirmar com o dono** |
| A31 | AutoSpecification: o programa não escreve os objetivos, a organização arquitetónica, as estratégias ambientais nem as considerações finais — deixa a indicação «A escrever pelo projetista»; o que o modelo não sabe fica «por definir»; o texto de origem é genérico, por rever | A confirmar |
| A30 | AutoSpecification: o estado (fase, perfil, registo de pormenores, documentos, versões emitidas) fica no projeto (no edifício do IFC); o ficheiro do arquiteto `conhecimento_construtivo.json` fica na pasta da suite, para todos os projetos | A confirmar |
| A29 | AutoDetails: profundidade por fase (estudo prévio só composições; anteprojeto e licenciamento os encontros críticos; execução, fabrico e manutenção todos) e por perfil (económica −1) | **Por confirmar com o dono** (VALORES-A-CONFIRMAR §20) |
| A28 | AutoDetails: uma parede é exterior pela geometria (3 de 5 pontos de uma face fora do que está fechado no piso), não pela propriedade IsExternal; platibanda acima de 20 cm sobre a cobertura plana | **Por confirmar com o dono** (VALORES-A-CONFIRMAR §20) |
| A27 | AutoStructure: a laje gerada é aberta para cada escada que chega a ela (a planta inteira, até ao último espelho, sem medir o pé-direito) e para a caixa de cada elevador; viga ou pilar na abertura só avisados | A confirmar |
| A26 | AutoStructure: uma laje por cima de cada piso, cobertura incluída, até à face de fora das vigas das fachadas, com a espessura do tipo (15 cm de origem, não é dimensionamento); onde o arquiteto já tem laje estrutural a esse nível fica a dele; sem laje no piso mais baixo nem aberturas de escadas; balanço só avisado | A confirmar |
| A25 | AutoStructure: um pilar que não pode descer nasce numa viga de transição, dita como aviso e não como erro (a calcular pelo engenheiro); por cima de um vão de fachada usa-se a viga da fachada, sem pilares novos; noutros casos a viga mais curta de parede a parede, até 12 m | A confirmar |
| A24 | AutoStructure: não baixa as paredes até à viga, como fazia a «Propor estrutura» da 0.98 — o pedido proíbe alterar paredes sem autorização e o recorte de estrutura da 0.531 já limpa o desenho | A confirmar |
| A23 | AutoStructure: pilar com o lado maior ao longo da parede; no canto fica dentro da parede, à face exterior; de origem pilar 20×50 e viga 20×50 (valores de desenho, não de cálculo) | A confirmar |
| A22 | AutoStructure: linhas de apoio = paredes exteriores + as interiores precisas para que nenhum painel de laje passe o vão máximo (não um pilar em cada encontro de paredes) | A confirmar |
| A21 | AutoStructure: ficam livres de pilares soltos, pela função, circulações, entradas, escadas e garagens; nos outros compartimentos um pilar solto é aceite com aviso; o arquiteto fecha ou abre qualquer ambiente | A confirmar |
| A20 | AutoStructure: a estratégia, o estado de validação e o histórico ficam no projeto (no edifício do IFC), não na pasta da suite; o programa só põe o estado «Proposta conceptual» | A confirmar |
| A19 | AutoFinishing, camadas por baixo: a instalação sanitária residencial leva de origem uma tela impermeabilizante de 2 mm debaixo do pavimento e das paredes da zona de duche / banheira (não nas outras paredes revestidas); a camada é dita como especificação do perfil, nunca como garantia de estanqueidade; o consumo fica não conhecido | **Por confirmar com o dono** |
| A18 | AutoFinishing, perfis do arquiteto: um ficheiro JSON com os campos em português (`arqsynth-finish-profiles`), importado pelo mesmo «Importar» das automações, guardado na pasta da suite para todos os projetos (não no projeto); um erro e nada é aceite; o perfil do arquiteto vence o do programa com a mesma chave ou a mesma função, e um compartimento já acabado passa a ele na execução seguinte; um perfil escolhido para um compartimento fica com ele | **Por confirmar com o dono** |
| A15 | AutoFurnishing, modo conceptual: o estudo usa o mesmo motor e os mesmos valores do modo BIM (o que é simplificado é o desenho); fica guardado no compartimento e **não se refaz sozinho** — depois de uma alteração é mostrado como desatualizado; «não cabe» é um **aviso** que não impede gerar o BIM; nenhuma parede, vão ou limite é alterado; para o BIM os ambientes gerados são mobilados de novo e verificados com as dimensões do modelo (não se copiam peças); o botão da Concepção usa o perfil de uma pessoa e o objetivo equilíbrio | **Por confirmar com o dono** |

---

## 6. Registo de progresso

| Versão | Data | O quê |
|---|---|---|
| 0.674.0 | 2026-12-09 | Fase 1: motor, formato, biblioteca, perfis, 7 comandos `doc.*`, 9 automações de origem, aba Automação |
| 0.675.0 | 2026-12-09 | Fase 2, passo 2.1: cotas interiores escolhidas pelo programa (L, U, T; folga às paredes e aos valores; paredes só encostadas) |
| 0.676.0 | 2026-12-09 | Fase 2, passo 2.2: repetir a cotagem mantém o que foi feito à mão; sem alterações no modelo não mexe em nada |
| 0.677.0 | 2026-12-09 | Módulo AutoFurnishing, fases 1–2 e início da 3: objetos inteligentes, envelopes, reconhecimento do compartimento, percursos com largura, quartos e escritório mobilados e verificados; 3 comandos `doc.furnish.*`, 3 automações de origem |
| 0.678.0 | 2026-12-09 | AutoFurnishing, fase 3 completa: salas de estar, de jantar e de estar e jantar; relações entre peças («em frente a», «junto a»), unidades livres (mesa com cadeiras), cadeira arrumada debaixo da mesa não é colisão |
| 0.679.0 | 2026-12-09 | AutoFurnishing, fase 4 (1.ª parte): instalações sanitárias com as louças do programa; automação «Equipar as instalações sanitárias»; lava-mãos; quando o programa não cabe todo fica o mais importante |
| 0.680.0 | 2026-12-09 | AutoFurnishing, fase 4 (2.ª parte): cozinhas — bancada composta para cada compartimento (core/furnish/kitchen.py) com os móveis, o tampo e os aparelhos do programa; automação «Equipar as cozinhas»; colisões por altura (uma peça por cima de outra); a verificação vê os aparelhos | Testada: 13 testes de geometria, 6 no projeto, 1 de automação; janela real (5 verificações, 2 capturas) |
| 0.681.0 | 2026-12-09 | AutoFurnishing, fase 5 (1.ª parte): alternativas a escolher — `doc.furnish.rooms` com `alternative` / `choice` e os arranjos ditos um a um; linha «Alternativa ◀ n de N ▶» na aba Automação; a escolha guardada no compartimento; cozinhas com várias bancadas em alternativa | Testada: 3 testes de geometria, 4 no projeto, 1 de automação, 1 do painel; janela real (5 verificações, 1 captura) |
| 0.682.0 | 2026-12-09 | AutoFurnishing, fase 5 (2.ª parte): trancar uma peça — `doc.furnish.lock`; a peça trancada fica e a sua necessidade conta como satisfeita; automações «Trancar / Destrancar as peças selecionadas» e botão do cadeado na linha «Alternativa»; a descrição da automação passa a ter deslocamento (os campos de «Mobilar» ficavam espremidos) | Testada: 2 testes de geometria, 5 no projeto, 1 de automação, 1 do painel (alargado); janela real (3 verificações, 1 captura) |
| 0.683.0 | 2026-12-09 | AutoFurnishing, modo conceptual (integração com a Concepção): `model/concept_furnish.py` lê cada compartimento regularizado como o motor vê um ambiente (contorno entre faces, portas e janelas como vão ser geradas) e guarda o estudo em `Space.furnish`; comandos `concept.furnish`, `.clear`, `.state`, `.to_bim`; botão «Mobilar o estudo» na barra da Concepção, peças esquemáticas no quadro, linha nas propriedades, aviso `furnish_unfit` e informação `furnish_stale` na validação; automação «Mobilar o estudo prévio (Concepção)» | Testada: 19 testes de geometria e de projeto (incl. compartimento lido = ambiente gerado, peças reais onde o estudo as desenhou), 2 do quadro; janela real (5 verificações, 3 capturas) |
| 0.684.0 | 2026-12-10 | Módulo AutoFinishing, caso sanitário + cozinha residencial: `core/finish/` (perfis, motor de zonas por faixas com hierarquia: compartimento < regras de equipamento < nada por trás dos móveis), `model/finish.py` (leitura do compartimento e do equipamento, plano de zonas, comparação com o que existe pelo carimbo `Acabar`, aplicação num passo), 5 comandos `doc.finish.*`, 7 automações de origem no grupo AutoFinishing; `covering_targets.room_faces` | Testada: 19 testes de geometria, 24 no projeto (incl. IFC escrito e lido, parede entre dois compartimentos); janela real (5 verificações, 3 capturas) |
| 0.685.0 | 2026-12-10 | AutoFinishing, perfil geral (`geral`) para as funções correntes e as não indicadas; regra do reboco em todos os perfis: a camada da parede do lado do compartimento e a camada inferior da laje lidas do `IfcMaterialLayerSetUsage` — reboco ou gesso = só pintura, senão o acabamento `render` do perfil; compartimentos exteriores e de função especializada ditos e não acabados | Testada: 8 testes no projeto (alvenaria, betão, ETICS, laje, função não indicada, função especializada, habitação inteira); janela real (1 verificação, 1 captura) |
| 0.686.0 | 2026-12-10 | AutoFinishing, perfis do arquiteto: `core/finish/library.py` (formato `arqsynth-finish-profiles` com campos em português, verificação campo a campo com o sítio de cada erro, guardado em `<suite>/automacoes/configuracao/`, formulário com `_valores` para preencher à mão ou por IA, repor); `doc.finish.rooms` com `profile` (perfil escolhido, guardado pelo compartimento) e `render`; o perfil da função lido de novo em cada execução; aba Automação: «Importar» reconhece o ficheiro de perfis e diz o resultado no painel, «Exportar perfis de acabamento (formulário)», «Repor os perfis do programa», campo «Perfil»; campos das automações com dica (`help`) e títulos curtos; exemplo em `docs/exemplos/` | Testada: 13 testes; janela real (1 verificação, 1 captura) |
| 0.687.0 | 2026-12-10 | AutoFinishing, remates: `core/finish/zones.py` (`thickness`, faixas do pavimento acabado ao teto acabado, `corner_kind`, `corners` — interior: o mais fino encosta; exterior: o mais grosso continua; só nas alturas em que se encontram); `core/face_region.clip_to_stretch(ends=…)` (cortes e prolongamentos por alturas); `ifc/tiled_coverings` guarda os remates no «Recorte» e mantém-nos ao acompanhar a parede; `model/finish.py` (o teto como fica assente, `Job.ends`, `ends` na marca, identidade com os remates) | Testada: 6 testes novos (4 do motor, 2 no projeto) e 10 postos às medidas novas; janela real (1 verificação, 1 captura) |
| 0.696.0 | 2026-12-10 | AutoFinishing, substituir materiais: `ifc/edit.py` (`material_swaps`, `swapped`, `set_material_swap`, `replace_material_refs`; «MateriaisSubstituidos» no edifício), `ifc/model._material` e `tiled_params` aplicam a troca, `cabinets._material_style` (o estilo do próprio material; renomeado com ele em `save_material`), `finish_commands` (`material_key`, `_replace_plan`, comando `doc.material.replace` com ensaio; quantidades e verificação pelo material de cada revestimento), `native.py` (automação «Substituir materiais»), `ui/material_editor.py` (botão «Substituir…», `_ReplaceDialog`), `ui/automation_panel.py` (`matswap_lines`). Testes: `tests/test_material_swap.py` (8) e na janela real `automacao_substituir_material` com 2 capturas |
| 0.697.0 | 2026-12-10 | AutoFinishing, tetos falsos: `core/finish/profiles.py` (`CeilingSystem`, `CEILING_SYSTEMS`, `false_ceiling`/`ceiling_height` no perfil, `false_height`), `library.py` (`teto_falso`, `altura_teto`), `model/finish.py` (`plan` debaixo do teto falso, `false_ceiling` com o que ele encontra, `Over`, `compare_ceiling`, `existing_ceilings`, `ceiling_quantities`; `apply` faz o «Teto» do programa), `ifc/coverings.add_ceiling(material=)`, `cover_space` aceita tetos, `finish_commands` (opções, conflitos na verificação, `_ceiling_rows` nas quantidades, tirar e trancar), `native.py` (campos «Teto falso» e «Altura do teto»), `ui/automation_panel.py`. Testes: `tests/test_false_ceiling.py` (9) e na janela real `automacao_teto_falso` com 2 capturas |
| 0.698.0 | 2026-12-10 | AutoFinishing, otimização da paginação: `core/finish/tile_layout.py` novo (`Surface`, `Anchor`, `Option`, `choose`, `compare`; origens candidatas, medidas, restrição do corte mínimo, prioridades), `core/tiling.lay_from`/`pattern_axes`, `profiles.layout` e `paginacao` no ficheiro, `model/finish.py` (`floor_anchors`, `wall_anchors`, `floor_choice`; `plan` escolhe o início do pavimento e das paredes; `Job.chosen`), `finish_commands` (opção `layout`, comando `doc.finish.tiling`), `native.py` (campo «Paginação», automação «Comparar paginações»), `ui/automation_panel.py` (`tiling_words`). Testes: `tests/test_tile_layout.py` (11) e na janela real `automacao_paginacao` com 2 capturas |
| 0.700.0 | 2026-12-10 | AutoFinishing, modo conceptual: `model/concept_finish.py` novo (`survey`, `totals`, `issues`, `shown`, `options_of`, `profile_for`, `floor_has_profile`, `side_wind`, `generated_floors`), `model/concept_finish_commands.py` novo (`concept.finish`, `.clear`, `.survey`, `.to_bim`), `Space.finish`, `concept_bim.floors_of` sem o pavimento do estudo onde o perfil põe um, `core/finish/profiles` (`accent`, `accent_dir`, `SIDES`, `accented`), `core/finish/zones` (`looks`, `is_accent`, `room_zones(ccw)`), `finish_commands` (opções `accent`, `accent_side`, `accent_dir`; resumo `accent`), `native.py` (2 automações), `ui/concept_mode.py` (campos Acabamentos, Pavimento, Parede de destaque; menu Mais; `FinishSurveyDialog`), `ui/concept_canvas.py` (`_paint_finishes`, `_paint_joints`), `ui/automation_panel.py`. Testes: `tests/test_concept_finish.py` (12) e na janela real 3 verificações com 4 capturas |
| 0.701.0 | 2026-12-11 | Módulos AutoDetails e AutoSpecification («Documentação Técnica»): `core/techdoc/` (novo: `conditions`, `knowledge`, `junctions`, `requirements`, `documents`, `writers`, `texts`), `model/techdoc.py` e `model/techdoc_commands.py` (11 comandos), 12 automações de origem, grupos «details» e «specification» em `flow.CATEGORIES`, `techdoc_lines` e Mais ▸ Exportar a memória descritiva… no painel | Testada: 35 testes novos (núcleo 25, projeto 9, painel 1); bateria 2395 com 2 falhas das categorias novas, corrigidas |
| 0.702.0 | 2026-12-11 | AutoDetails desenha os pormenores: `model/detail_drawings.py` (novo: corte no encontro, camadas etiquetadas, cadeia das espessuras em cm, notas «a especificar / a decidir / não aprovado», folhas «Pormenores construtivos NN»), vista de pormenor com origem `construction_detail` em `drawings.of_view`, comando `doc.details.draw`, automação «Desenhar pormenores» | Testada: 8 testes novos (desenhos 7, painel 1); bateria 2404 testes, 0 falhas |
| 0.703.0 | 2026-12-11 | Componentes dos pormenores em esquema (`model/detail_parts.py`, novo: selagem, fixação, verga, peitoril, soleira, topo da laje, ligação, isolamento, camada de forma, impermeabilização, capeamento, rufo, caleira, corte de capilaridade, zona húmida) e chamadas dos pormenores nas plantas e cortes (`detail_drawings.callouts`, em `drawings._add_dimensions` e na vista viva) | Testada: 5 testes novos; janela verdadeira (chamadas na planta); bateria 2409 testes, 0 falhas |
| 0.704.0 | 2026-12-11 | Chamadas dos pormenores nos alçados (só nas fachadas vistas: verga, peitoril, soleira no vão; base, laje e cobertura a meio da parede) e índice dos pormenores numa folha própria (`detail_drawings.index_table`, vista «detail_index») | Testada: 2 testes novos; janela verdadeira (chamadas no alçado); bateria 2411 testes, 0 falhas |
| 0.705.0 | 2026-12-11 | Pavimentos, revestimentos de parede e tetos falsos do AutoFinishing como pormenores (`junctions.Finish`, encontros `floor_finish`, `wall_finish`, `false_ceiling`, três pormenores-modelo, esquemas da junta periférica, do remate superior, da suspensão e do perfil perimetral); corte no troço livre da parede do compartimento; coluna das etiquetas à medida | Testada: 5 testes novos; bateria 2416 testes, 0 falhas |
| 0.706.0 | 2026-12-11 | Caderno de encargos (`caderno_encargos`): capítulos 01–21 só com trabalhos do modelo, um artigo por especificação com os campos da biblioteca («por definir» os de produto), localização, medição no modelo com o critério, pormenores da lista e mapas; oito especificações novas (pavimentos, rodapés, revestimentos, teto falso); automação «Gerar caderno de encargos» e exportação no painel | Testada: 11 testes novos; bateria 2428 testes, 0 falhas |
| 0.707.0 | 2026-12-11 | Referências cruzadas pormenor ↔ caderno de encargos: nota em cada pormenor com os artigos que o especificam (os códigos antes de o caderno ser gerado), coluna «Caderno» no índice dos pormenores e artigos em `doc.details.index` | Testada: 2 testes novos; bateria 2430 testes, 0 falhas |
| 0.708.0 | 2026-12-11 | Escadas, guardas e rampas como pormenores: lidas do modelo, três encontros novos (escada, guarda crítica, rampa), pormenores-modelo com esquemas, as medidas do modelo no desenho (espelho, cobertor, altura, inclinação) e três artigos novos no caderno de encargos, medidos no modelo; corrigido o recorte que deixava uma linha na borda | Testada: 7 testes novos; bateria 2437 testes, 0 falhas |
| 0.709.0 | 2026-12-12 | Mapa de vãos ligado: posto numa folha própria por «Desenhar pormenores», cada tipo com os pormenores que cortam as suas portas e janelas e os artigos do caderno de encargos que as especificam; os artigos da caixilharia e das portas apontam para a folha do mapa | Testada: 4 testes novos; bateria 2441 testes, 0 falhas |
| 0.710.0 | 2026-12-12 | Referências cruzadas pormenor ↔ memória descritiva: cada secção da memória (paredes, coberturas, pavimentos, revestimentos, portas e janelas, estrutura, circulação…) lista os seus pormenores com a folha; cada pormenor diz a sua secção nas notas; a memória fica desatualizada quando a lista muda | Testada: 4 testes novos; bateria 2445 testes, 0 falhas |
| 0.711.0 | 2026-12-12 | Quantidades que faltavam no caderno de encargos: reboco pelas faces rebocadas das paredes, betão armado das lajes, pilares (secção própria) e paredes de betão em m³, rodapés pelo comprimento colocado; cada uma com o critério; um pilar de aço deixa de entrar no betão | Testada: 7 testes novos; bateria 2452 testes, 0 falhas |
| 0.712.0 | 2026-12-13 | Patamar e chegada da escada como pormenores: o lanço que chega ao patamar (com a profundidade do patamar do modelo) e o último degrau apoiado na laje do piso; espelho, cobertor e patamar do modelo, revestimento e apoio em esquema; o recorte dos pormenores deixa de deixar picos no canto | Testada: 8 testes novos; bateria 2460 testes, 0 falhas |
| 0.713.0 | 2026-12-14 | Módulo AutoVisualSchedule (pedido de 2026-12-14; `docs/ARQSYNTH_AUTOVISUALSCHEDULE.md`): `core/visual/` (novo: `categories`, `geometry`, `signature`, `codes`, `fields`, `texts`), `model/visual_schedule.py` e `model/visual_commands.py` (11 comandos `doc.visual.*`), 13 automações de origem no grupo «visual», vistas `visual_view` / `visual_card` / `visual_summary` em `drawings.of_view`, ficha em coluna em `sheets.layout`, `component_thumbs.render_image`, «Gerar ficha visual» no botão direito, Mais ▸ Exportar mapas visuais…; corrigido: as vistas `finish_map`, `detail_index` e `finish_room:…` perdiam-se ao reabrir o projeto | Testada: 40 testes novos (núcleo 25, projeto 11, painel e botão direito 4); bateria 2500 testes com 2 falhas das categorias e textos novos, corrigidas |
| 0.714.0 | 2026-12-14 | AutoVisualSchedule, armários: a ficha lê os parâmetros do móvel do programa (módulo, composição, painéis, ferragens, acabamento das frentes, espessura dos painéis — origem «modelo»), portas e gavetas cotadas em cadeia no alçado, assinatura paramétrica (`Piece.extra`: o mesmo tamanho com outras frentes é outro modelo) | Testada: 2 testes novos; os do módulo, do registo e dos textos a passar |
| 0.715.0 | 2026-12-14 | AutoVisualSchedule, portas e janelas: marca, tipo, vão, abertura e peitoril (origem «modelo»), vista `joinery` desenhada pelo desenho do tipo (o do mapa de vãos), compartimento ao lado da parede, marcas do grupo, colunas do mapa de vãos; corrigido: peso só para peças de um material | Testada: 2 testes novos; 100 testes do módulo, registo, textos e biblioteca a passar |
| 0.716.0 | 2026-12-14 | AutoVisualSchedule, mobiliário: peça solta do programa pelo seu catálogo (nome, dimensões nominais, partes por material — origem «modelo»), referencial virado para as costas da peça, assinatura pela peça e medidas; mobiliário de outra origem pelo seu nome | Testada: 2 testes novos; 102 testes do módulo a passar; bateria completa 2506 testes, 0 falhas |
| 0.717.0 | 2026-12-14 | AutoVisualSchedule, serralharias: guardas e corrimãos pelo tipo e caminho (altura, desenvolvimento, composição, componentes e lista de corte pelas peças de `core/railing_types.parts`; sem peso), igualdade pelo caminho (`Piece.identity`: rodada junta, espelhada não), cotas de troços e prumos; estrutura metálica pelas marcas do aço (`steel_pieces`/`steel_marks`), vista «Desenho de fabrico» reutilizando `steel_drawings`, parafusos por tamanho, peso total; campo «não se aplica», valores longos em várias linhas, tabela alta à esquerda da folha | Testada: 3 testes novos no projeto e 1 no núcleo; 50 testes do módulo; bateria completa 2510 testes, 1 falha alheia (render realista: o Windows bloqueou a biblioteca do motor — Application Control) |
| 0.718.0 | 2026-12-14 | AutoVisualSchedule, composições do mapa coletivo (§18): «Tabela e uma ficha por modelo», «Tabela com imagens e uma ficha por modelo» (as colunas próprias de cada mapa e uma imagem por linha), «Catálogo em grelha» (cartões, sem fichas; omissão do catálogo de componentes); «Ordenar por» código/piso/compartimento/material/descrição; vista `visual_gallery`, `Drawing.unscaled` (sem escala na etiqueta nem no carimbo) | Testada: 1 teste novo; 82 testes dos mapas e da automação; bateria completa 2511 testes, 2 falhas alheias (as duas do render realista bloqueado pelo Windows) |
| 0.719.0 | 2026-12-14 | AutoVisualSchedule, janela «Completar ficha visual…» (§6): botão direito numa peça com código ou barra de parâmetros da folha da ficha; os campos que se escrevem à mão, cada um com o valor do modelo a cinzento ou «por definir»; OK guarda só o que mudou pelo código num passo de anular (`doc.visual.set` com `values`, `set_manuals`); campo vazio devolve o modelo | Testada: 1 teste novo da janela; 52 testes dos mapas; bateria completa 2512 testes, 3 falhas alheias (as duas do render realista bloqueado pelo Windows; a leitura de 3DM caiu uma vez e passa sozinha) |
| 0.720.0 | 2026-12-14 | AutoVisualSchedule, modelos de ficha (§15, primeira parte): `core/visual/models.py` (blocos em caixas fracionárias — vista, tabela, texto com campos dinâmicos, campo, logótipo, imagem, linha, retângulo, observações, revisões, assinaturas, legenda, símbolo do código, campos próprios), os 12 modelos do pedido, modelos do gabinete na pasta da suite (`model/visual_models.py`), «Modelo da ficha» nas automações; folha `Placed.box` + `_box_layout`, vista `visual_model` sem nome; campos próprios na janela «Completar ficha»; dois mapas da mesma finalidade já não partilham fichas | Testada: 4 testes novos; 93 testes dos mapas, automação e folhas; bateria completa 2516 testes, 2 falhas alheias (render realista bloqueado pelo Windows) |
| 0.721.0 | 2026-12-16 | AutoVisualSchedule, editor dos modelos na folha e código QR (§15, segunda parte): `ui/model_editor.py` novo (caixas dos blocos sobre a ficha: mover, redimensionar pelos cantos, setas, acrescentar, apagar, valores por tipo de bloco, desfazer, «Guardar como modelo do gabinete…»), «Editar modelo da ficha…» na barra de parâmetros da folha (`sheet_view`), comando `doc.visual.model` (`visual_schedule.set_map_model`; o modelo editado fica guardado no mapa), bloco «qr» com `segno` 1.6.6 (BSD-3, autorizado pelo dono a 2026-12-16; sem a biblioteca a ficha sai sem QR) nas fichas de fabrico, de instalação e de manutenção; corrigidos três textos cujo campo `{key}` chocava com `t()` | Testada: 2 testes novos; 560 testes dos mapas, folhas, automação e concepção; bateria completa 2518 testes, sem falhas (6 saltados) |
| 0.722.0 | 2026-12-22 | AutoMEP, passo 1 (pedido de 2026-12-22; `docs/ARQSYNTH_AUTOMEP.md`): `core/mep/` novo (`context` — dados do local, «por indicar» de origem; `needs` — o que os equipamentos de cada compartimento pedem e o que falta; `graph` — as redes como um só grafo e o que está mal; `crossings` — o que cada colisão pede; `texts`), `model/mep.py` (lê as ligações IFC, os usos dos compartimentos, os vãos; guarda os dados no edifício, a pressão onde o Verificador já a tinha), `model/mep_commands.py` (`doc.mep.configure`, `.needs`, `.connectivity`, `.clashes`), 4 automações no grupo «AutoMEP» | Testada: 45 testes novos (`tests/test_mep_core.py` 23, `tests/test_mep_doc.py` 22), painel visto em imagem |
| 0.723.0 | 2026-12-22 | AutoMEP, passo 2 (`docs/ARQSYNTH_AUTOMEP.md` §7-A): `core/mep/routes.py`, `plumbing.py`, `entries.py`, `model/mep_water.py`, `model/mep_water_commands.py` (`doc.mep.water.generate`, `.lock`, `.clear`): prumadas partilhadas, coletores, água fria e quente do edifício inteiro | Testada: 45 testes novos (`tests/test_mep_water.py`) |
| 0.724.0 | 2026-12-22 | AutoMEP, passo 3 (`docs/ARQSYNTH_AUTOMEP.md` §7-B): `core/mep/states.py` (traçado, ligações e cálculo, cada um com o seu estado), `model/mep_size.py` e `model/mep_size_commands.py` (`doc.mep.size`, `doc.mep.state`), `water_calc.sizes` (os tubos crescem pela pressão indicada), `drain_calc.sizes`, `bim.set_pipe_types` (um só passo, cerca de 5 vezes mais rápido), `services._widen_bend` (curvas refeitas para o tubo mais grosso), Ø50 e Ø63 no catálogo, chuva do local em `context` e `rain_calc`, ocupantes indicados em `hot_water`, hipóteses ditas em `networks_report`; 2 automações novas e um segundo passo em «Gerar águas e esgotos» | Testada: 28 testes novos (`tests/test_mep_size.py` 27, `tests/test_mep_core.py` 1), casa, casa rodada, prédio de 85 louças e casa de teste do dono; painel visto em imagem |
| 0.725.0 | 2026-12-22 | AutoMEP, passo 4 (`docs/ARQSYNTH_AUTOMEP.md` §7-C): `core/mep/electrical.py` (regras puras: tomadas pelo mobiliário, interruptores pela porta, luzes, quadros, circuitos, pontos mal colocados), `model/mep_electric.py`, `model/mep_electric_commands.py` (`doc.mep.electric.generate`, `.state`, `.lock`, `.clear`), símbolo das luzes do teto nas plantas (`ifc/electrical.point_symbol`), partes comuns pelo nome (`verify/uses.py`); 5 automações novas | Testada: 43 testes novos (`tests/test_mep_electric.py`), casa de teste do dono, prédio de 20 habitações, prédio rodado, habitações mobiladas; painel e planta vistos em imagem |
| 0.726.0 | 2026-12-22 | AutoMEP, passo 5 (`docs/ARQSYNTH_AUTOMEP.md` §7-D): `model/mep_center.py` (uma leitura de redes, circuitos, ligações, conflitos e pendentes; lista por nove agrupamentos; dez mapas dos resultados; `doc.mep.overview`), `ui/mep_center.py` (painel «Centro MEP»), `Viewport.set_faded` e `set_service_marks`, `graph.ways` (o sentido da água) | Testada: 34 testes novos (`tests/test_mep_center.py`) e 29 passos na janela verdadeira, fora do ecrã (`tests/gui_mep_center.py`), com a casa de teste do dono; painel, planta e 3D vistos em imagem |
| 0.728.0 | 2026-12-22 | AutoMEP, passo 6 (`docs/ARQSYNTH_AUTOMEP.md` §7-E): `model/mep_patch.py` (as redes refeitas só onde mudaram, entre os tubos que ficam), `model/mep_update.py` e `model/mep_update_commands.py` (`doc.mep.update`), `ui/mep_watch.py` (aviso na vista), botão no Centro MEP, achado «apart» em `graph` (louça longe dos seus tubos), pontos e circuitos que não mudaram mantidos em `mep_electric`, ramal de esgoto até 40 cm mais baixo e sem tubos soltos em `ifc/branches.py`; 1 automação nova | Testada: 35 testes novos (`tests/test_mep_update.py` 32, `tests/test_mep_center.py` 2, `tests/test_mep_core.py` 1), 37 passos na janela verdadeira, fora do ecrã (`tests/gui_mep_center.py`); casa, prédio de 9 habitações e prédio rodado comparados com a geração por inteiro |
| 0.749.0 | 2026-12-24 | AutoMEP, tubos de água que não se atravessam (`docs/ARQSYNTH_AUTOMEP.md` §7-A): `core/branch_clear.py` (os dois ramais de uma louça em conjunto) usado por `ifc/branches.py`; em `core/mep/plumbing.py` o lugar dos tubos verticais (`_place`, `_trouble`), o tubo do compartimento até ao canto (`past_the_taps`), a conferência (`clashes`) e as tentativas (`layout`), com os esgotos traçados uma só vez; outros lugares para a entrada e louças ligadas pela posição em `model/mep_water.py` | Testada: 33 testes novos (`tests/test_branch_clear.py`, `tests/test_mep_crossings.py`), bateria de 3581 testes (1 saltado), 17 provas na janela; 103 casas ao acaso com louças diferentes em cada piso (1 com defeito; na 0.748, 52 em 101) |
| 0.754.0 | 2026-12-25 | AutoMEP, tubos e condutas da climatização (`docs/ARQSYNTH_AUTOMEP.md` §7-Y): `core/mep/space.py` (o caminho a três dimensões, um tubo ou dois lado a lado), `core/mep/hvac_lines.py` (as regras), `model/mep_hvac_lines.py` (ler o edifício, traçar, desenhar, manter), sistema «condensate», conduta Ø125, opção «Desenhar os tubos e as condutas»; as unidades exteriores deixam lugar para os tubos; `mep_update`, `mep_center`, `mep_drawings`, `mep_budget` e `zones` contam com eles | Testada no WSL (o Windows recusava o motor de geometria nesse dia): 42 testes novos (`tests/test_mep_hvac_lines.py`), bateria de 3736 testes (3 falham só no Linux, e já falhavam na 0.753: letra mais larga e biblioteca dos códigos QR por instalar lá), 22 provas na janela (nova: `tests/gui_mep_hvac_lines.py`; 4 verificações do Centro MEP e das folhas falham no Linux, iguais na 0.753), casas ao acaso com conferência à parte; cada linha trancada, apagada e movida |
| 0.753.0 | 2026-12-24 | AutoMEP, alçados, cortes e pormenores (`docs/ARQSYNTH_AUTOMEP.md` §7-X): `core/mep/side.py` (o plano vertical, o que um tubo atravessa, os cortes), `model/mep_cuts.py` (alçados técnicos, cortes técnicos, pormenores de ligação), `core/mep/drawn.py` (níveis, cadeias de cotas, contornos das peças, letras das vistas), `model/mep_sheets.py` («Só alçados…», «Só cortes…», «Só pormenores…», escalas próprias) | Testada: bateria de 3694 testes (um acertado e repetido à parte), 21 provas na janela, 61 verificações no WSL; 29 casas ao acaso, com alturas e atravessamentos comparados com o modelo |
| 0.752.0 | 2026-12-24 | AutoMEP, mover uma louça com os tubos (`docs/ARQSYNTH_AUTOMEP.md` §7-V): `model/fixture_follow.py` (estica o ramal, ou refá-lo até ao mesmo tubo; o que atravessa é dito), `bim.transform_objects` passa por aí; `model/mep_water.py` (a rede que acompanhou continua em dia; a entrada de água fica), `core/clash.py` mais rápido, `ifc/branches.py` e `core/branch_clear.py` (a descida nunca fica encostada à torneira) | Testada: 23 testes novos (`tests/test_fixture_follow.py`, `tests/test_mep_center.py`), bateria de 3651 testes (1 saltado), 20 provas na janela (nova: `tests/gui_fixture_move.py`), 185 movimentos em 30 casas ao acaso; `mep_water._as_laid` compara a rede com a louça onde estava quando foi gerada |
| 0.750.0 | 2026-12-24 | AutoMEP, mover um tubo à mão (`docs/ARQSYNTH_AUTOMEP.md` §7-U): `core/pipe_moves.py` (quem cresce, quem se desloca, desvios, ramais que rodam, troços que trocam de lado), `ifc/pipe_follow.py` (a rede lida só até onde o movimento chega, e refeita), `model/pipe_follow.py` (as recusas em palavras); `transform_objects` e `resize_segment` passam por aí | Testada: 45 testes novos (`tests/test_pipe_moves.py`, `tests/test_pipe_follow.py`), bateria de 3627 testes (1 saltado), 19 provas na janela (nova: `tests/gui_pipe_move.py`), 46 casas ao acaso; o que só foi atrás continua a ser do programa (`mark`), e «O que depende disto» conta com os tubos que acompanham |
| 0.748.0 | 2026-12-24 | AutoMEP, tubos de água a direito (`docs/ARQSYNTH_AUTOMEP.md` §7-A): em `core/mep/routes.py` um caminho pode partir da ponta livre de um tubo (`Laid.ahead`, `Way.end`), e a curva da chegada conta; em `core/mep/plumbing.py` os inícios «join» em linha e «head», as colunas por tê no meio de um tubo e a entrada acertada com a linha (`_squared`); junções pela cabeça em `model/mep_water.py` e `model/mep_patch.py`; um tubo virado não conta como mudado à mão; registo por louça onde o do compartimento não cabe (`model/mep_pieces.py`) | Testada: 30 testes novos (`tests/test_mep_straight.py`, `tests/test_mep_pieces.py`), bateria de 3549 testes (1 saltado), 17 provas na janela; 140 prédios ao acaso comparados com a 0.747 (405 desvios antes, 131 agora) e 509 com courettes e zonas |
| 0.747.0 | 2026-12-24 | AutoMEP, correcção do traçado da água num piso do meio (`docs/ARQSYNTH_AUTOMEP.md` §7-A): um só tubo vertical para cima e para baixo em `core/mep/plumbing.py` (`_Upright`, início «fork»), lugares ocupados em `core/mep/routes.py`, o tê de topo em `ifc/services.py` (`fork`), atualização em `model/mep_patch.py`; preço dos lugares numa courette | Testada: 19 testes novos (`tests/test_mep_middle.py`), bateria de 3519 testes (1 saltado), 17 provas na janela; 425 prédios ao acaso com o termoacumulador em qualquer piso e 263 com a entrada da água em qualquer piso |
| 0.746.0 | 2026-12-24 | AutoMEP, zonas técnicas (`docs/ARQSYNTH_AUTOMEP.md` §7-T): `core/mep/zones.py` (regras, courettes, tamanhos), `ifc/tech_zones.py` (`IfcSpatialZone`), `model/mep_zones.py` e `model/mep_zones_commands.py`, `tools/tech_zone.py`, `ui/mep_zones.py`, `render/tech_zones.py`; águas, esgotos, gás, colectores pluviais e rega traçados por elas; zonas nas plantas das redes; 3 automações novas | Testada: 3467 testes (1 saltado), 16 provas na janela e 240 prédios ao acaso |
| 0.745.0 | 2026-12-24 | AutoCoordination, passo 3 (`docs/ARQSYNTH_AUTOCOORDINATION.md` §4-C): `core/coordination/relations.py`, `model/relations.py`, `model/impact.py`, `ui/coordination_pages.py`; `doc.coord.related`, `.impact`, `.change`; `Document.state()` e `changes`; corrigidos `Document.trial` (repõe a lista de refazer do ficheiro), `forget_room_parts` (esquece ao desfazer o que sabia dos lados das paredes), `_derive` (contava sempre zero) e as cores nas paredes cortadas | Testada: 33 testes novos (`tests/test_coordination_relations.py`, `tests/test_coordination_impact.py`), o painel na janela real (`tests/gui_coordination_change.py`, 44 verificações); bateria completa com 3500 testes, com a 0.746 dentro |
| 0.744.0 | 2026-12-23 | AutoMEP, medições e orçamento das redes (`docs/ARQSYNTH_AUTOMEP.md` §7-S): `core/mep/budget.py` (artigos, estimativas, preços, somas), `model/mep_budget.py`, `model/mep_budget_commands.py`; duas tabelas em `model/schedules.py`; preços escritos na tabela ou trazidos de um ficheiro; custo nas alternativas e no Centro MEP | Testada: 42 testes novos (`tests/test_mep_budget.py`), 33 passos na janela (`tests/gui_mep_budget.py`), bateria de 3393 testes |
| 0.743.0 | 2026-12-23 | AutoMEP, aproveitamento da água da chuva (`docs/ARQSYNTH_AUTOMEP.md` §7-R): `core/mep/reuse.py` e `reuse_lay.py` (volume, lugar, tubos, bomba), `model/mep_reuse.py`; sistema «Água não potável»; reservatório e torneira de rega como peças; `doc.mep.rain.tank`; folhas, Centro MEP, memória descritiva, conflitos, Coordenação | Testada: 61 testes novos (`tests/test_mep_reuse.py`), 15 passos na janela verdadeira, fora do ecrã (`tests/gui_mep_reuse.py`); bateria completa com 3353 testes; lote largo, lote pequeno e casa de exemplo do dono, pelos quatro lados, vistos em imagem |
| 0.742.0 | 2026-12-23 | AutoMEP, destino das águas pluviais (`docs/ARQSYNTH_AUTOMEP.md` §7-Q): `core/mep/rain_out.py` (traçado, queda, diâmetros, caixas), `model/mep_rain_out.py`; caixa pluvial como peça; `rain_to`, `rain_side` e `rain_depth` em `doc.mep.configure` e `doc.mep.rain.generate`; folhas, Centro MEP, memória descritiva, conflitos | Testada: 44 testes novos (`tests/test_mep_rain_out.py`), 10 passos na janela verdadeira, fora do ecrã (`tests/gui_mep_rain_out.py`); bateria completa com 3292 testes; casa em L e casa de exemplo do dono, pelos quatro lados, vistas em imagem |
| 0.741.0 | 2026-12-23 | AutoMEP, águas pluviais (`docs/ARQSYNTH_AUTOMEP.md` §7-P): `core/mep/rain.py` (por onde escorre a água, quantos tubos e onde), `ifc/rain.py` (bocais e ralos com ligação), `model/mep_rain.py`, `model/mep_rain_places.py` (os lugares de um tubo no edifício), `model/mep_rain_commands.py` (`doc.mep.rain.generate`, `.state`, `.gutter`); `model/rain_calc.py` passa a contar a água de cada beiral pela forma da cobertura; a secção de uma caleira muda-se nas Propriedades; Centro MEP, folhas, atualizar, coordenação; 2 automações novas | Testada: 45 testes novos (`tests/test_mep_rain_core.py`, `tests/test_mep_rain.py`); 22 passos na janela verdadeira, fora do ecrã (`tests/gui_mep_rain.py`), com a casa de teste do dono |
| 0.740.0 | 2026-12-23 | AutoCoordination, passo 2 (`docs/ARQSYNTH_AUTOCOORDINATION.md` §4-B): `core/coordination/watch.py` (o que uma alteração toca, o que uma folha mostra), `model/coordination_watch.py` (`Watch`: toma nota, diz o que ler a seguir, folhas que mostram o que mudou), `ui/coordination_panel.py` (painel ao fundo da janela), o botão no painel da Automação (`FOOT_PANELS`), `Row.view`; `finish.auto_start` e `mep_electric._hull` guardam o que já calcularam | Testada: 20 testes novos (`tests/test_coordination_watch.py`) e o painel na janela real (`tests/gui_coordination.py`, 45 verificações) |
| 0.739.0 | 2026-12-23 | AutoMEP, peças com a forma das verdadeiras (`docs/ARQSYNTH_AUTOMEP.md` §7-O): `core/mep/pieces.py` (as uniões e as peças), `ifc/pieces.py` (nas peças do IFC; seguem os tubos), `ifc/swept_mesh.py` (as malhas), `model/mep_pieces.py`, `model/mep_pieces_commands.py` (`doc.mep.pieces.generate`, `.add`, `.state`); tabelas, desenhos, Centro MEP e memória das redes; `core/clash.py` mais rápido |
| 0.738.0 | 2026-12-23 | AutoCoordination, passo 1 (`docs/ARQSYNTH_AUTOCOORDINATION.md`): `core/coordination/` (níveis, textos), `model/coordination.py` (um leitor por módulo, todas as instalações incluídas; a ordem de atualizar), `model/coordination_commands.py` (`doc.coord.pending`, `doc.coord.update`), `model/dims_now.py` (cotas automáticas em dia ou não), `dims_again` (`PlaceAutomatic`, `as_named`, `_by_faces`), `auto_dims.names_now`; corrigidos `autostructure` e `techdoc` com um desenho livre no projeto; `core/visual/geometry.footprint` guarda o contorno | Testada: 37 testes novos (`tests/test_coordination_dims.py`, `tests/test_coordination_doc.py`) e a janela real (`automation_flow`) |
| 0.737.0 | 2026-12-23 | AutoMEP, esgotos sem curvas de 90° (`docs/ARQSYNTH_AUTOMEP.md` §7-A): `ifc/services.py` (`join_run`: duas curvas de metade do ângulo e um troço entre elas; refeitas com o diâmetro), `ifc/branches.py` (ramais junto à parede, quedas pequenas, contorno de sapatas), leitura das curvas em `drain_calc`, `mep_drawings`, `mep_size` e `mep_center` | Testada: 20 testes novos (`tests/test_mep_elbows.py`) e os das redes; 462 ramais ao acaso comparados com a 0.736; redes da 0.736 geradas de novo |
| 0.736.0 | 2026-12-23 | AutoMEP, passo 11, gás (`docs/ARQSYNTH_AUTOMEP.md` §7-M): `core/mep/gas.py` (as fórmulas, os lugares, os diâmetros), `ifc/gas.py`, `model/mep_gas.py`, `model/mep_gas_commands.py` (`doc.mep.gas.generate`, `.state`); a árvore de tubos da água serve também o gás (`plumbing.tree`); quatro dados novos em `core/mep/context.py`; planta, esquema e isometria; secção no Centro MEP; 2 automações novas; uma peça trancada ou movida passa a contar como uma das que a automação poria, e não mexe nas outras (`electrical.still`, `There.ours`, `panels.Face.stay`, `hvac.layout(stay=)`) | Testada: 43 testes novos (`tests/test_mep_gas.py`), com a perda de pressão conferida por contas à mão em oito aparelhos; 23 passos na janela verdadeira, fora do ecrã (`tests/gui_mep_gas.py`), com a casa de teste do dono e os aparelhos postos com a ferramenta |
| 0.735.0 | 2026-12-23 | AutoMEP, passo 11, energia solar (`docs/ARQSYNTH_AUTOMEP.md` §7-L): `core/mep/sky.py` (`Year`: o sol de um ano num plano), `core/mep/panels.py` (os lugares, a sombra e quantos), `ifc/solar.py`, `model/mep_solar.py`, `model/mep_solar_commands.py` (`doc.mep.solar.generate`, `.state`); três dados novos em `core/mep/context.py`; planta das coberturas; secção no Centro MEP; 2 automações novas | Testada: 43 testes novos (`tests/test_mep_solar.py`), com a produção conferida por contas à mão e a sombra entre filas medida; 18 passos na janela verdadeira, fora do ecrã (`tests/gui_mep_solar.py`), com a casa de teste do dono |
| 0.734.0 | 2026-12-23 | AutoMEP, passo 11, climatização (`docs/ARQSYNTH_AUTOMEP.md` §7-K): `core/mep/sky.py` (sol de céu limpo), `core/mep/loads.py` (cargas térmicas), `core/mep/hvac.py` (as regras dos lugares), `model/mep_loads.py`, `model/mep_hvac.py`, `model/mep_hvac_commands.py` (`doc.mep.hvac.loads`, `.generate`, `.state`); dados do clima em `core/mep/context.py`; um circuito por par; plantas por piso e da cobertura; secção no Centro MEP; 3 automações novas | Testada: 50 testes novos (`tests/test_mep_hvac.py`), com cargas conferidas por contas à mão; 20 passos na janela verdadeira, fora do ecrã (`tests/gui_mep_hvac.py`), com a casa de teste do dono |
| 0.733.0 | 2026-12-23 | AutoMEP, passo 11, telecomunicações (`docs/ARQSYNTH_AUTOMEP.md` §7-J): `core/mep/telecom.py` (as regras), `model/mep_made.py` (o que é comum ao que as automações põem: repetir sem duplicar, trancar, tirar), `model/mep_telecom.py`, `model/mep_telecom_commands.py` (`doc.mep.telecom.generate`, `.state`, `doc.mep.made.clear`), `ifc/telecom.py` (um sistema por bastidor, tubos em estrela); cinco pontos novos em `ifc/electrical.py`; electricidade e telecomunicações actualizadas juntas; planta e secção no Centro MEP; 3 automações novas | Testada: 37 testes novos (`tests/test_mep_telecom.py`), 15 passos na janela verdadeira, fora do ecrã (`tests/gui_mep_telecom.py`), com a casa de teste do dono; prédios de ensaio de um e dois pisos |
| 0.732.0 | 2026-12-23 | AutoMEP, passo 10 (`docs/ARQSYNTH_AUTOMEP.md` §7-I): `core/mep/drawn.py` (desenho no papel: linhas, sinais, palavras com lugar, legenda), `core/mep/scheme.py` (disposição do esquema vertical), `model/mep_drawings.py`, `model/mep_schemes.py`, `model/mep_sheets.py` e `model/mep_sheets_commands.py` (`doc.mep.sheets`, `doc.mep.look`), três tipos de vista novos em `drawings.of_view` com saída em PDF, SVG e DXF; quadros altos em colunas (`sheets.folded`), quadros lado a lado no unifilar, grupo no Navegador, piso certo da entrada de água, fim da ponta tapada da água quente; 2 automações novas | Testada: 56 testes novos (`tests/test_mep_drawings.py`, `tests/test_mep_sheets.py`), 21 passos na janela verdadeira, fora do ecrã (`tests/gui_mep_sheets.py`), com a casa de teste do dono; 1000 redes ao acaso no esquema vertical, sem linhas sobrepostas; moradias, casa com reservatórios e prédio rodado 27° |
| 0.731.0 | 2026-12-23 | AutoMEP, passo 9 (`docs/ARQSYNTH_AUTOMEP.md` §7-H): `core/mep/sewer.py` (caixas de visita, altura das prumadas, saída por gravidade), `core/mep/vents.py` (distância à ventilação, coluna de ventilação), `model/mep_sewer.py` e `model/mep_sewer_commands.py` (`doc.mep.sewer.chambers`, `.chamber`, `.state`), caixa de visita como `IfcDistributionChamberElement`, traçado dos coletores escolhido também pelas caixas (`plumbing._collectors`), procura mais rápida no terreno (`routes`), última caixa e ramal de ligação pelo lote (`entries.places`), ramal de ligação de 125 mm e ramais compridos a meia secção em `drain_calc`, estados dos esgotos mais exigentes, linha no Centro MEP, capítulo na memória das redes, campos nas Propriedades; 1 automação nova | Testada: 33 testes novos (`tests/test_mep_sewer.py`), 15 passos na janela verdadeira, fora do ecrã (`tests/gui_mep_sewer.py`), com a casa de teste do dono; moradias de um a três pisos, com e sem lote, e prédios de 4 e 9 habitações, um deles rodado 27° |
| 0.730.0 | 2026-12-22 | AutoMEP, passo 8 (`docs/ARQSYNTH_AUTOMEP.md` §7-G): `core/mep/storage.py` (volume, medidas, peso), `core/mep/pumping.py` (altura, potência, NPSH, curva do fabricante), `core/mep/supply.py` (onde ficam e como se ligam), `model/mep_supply.py` e `model/mep_supply_commands.py` (`doc.mep.supply.options`, `.place`, `.data`, `.state`), reservatório e bomba como `IfcTank` e `IfcPump` em `core/appliances.py` e `ifc/appliances.py`, `water_calc` com redes que partem de um reservatório ou de uma bomba, circuito próprio da bomba, aviso do peso no AutoStructure e no modelo de cálculo, secção no Centro MEP, capítulo na memória das redes, campos nas Propriedades; 1 automação nova | Testada: 40 testes novos (`tests/test_mep_supply.py`), 20 passos na janela verdadeira, fora do ecrã (`tests/gui_mep_supply.py`), com a casa de teste do dono; cinco esquemas em moradias de um a três pisos e em prédios de 4 e 9 habitações, um deles rodado 27° |
| 0.729.0 | 2026-12-22 | AutoMEP, passo 7 (`docs/ARQSYNTH_AUTOMEP.md` §7-F): `core/mep/options.py` (medir, pôr de lado, Pareto, prioridades), `plumbing.Choice` (prumadas e caminhos), `model/mep_options.py` e `model/mep_options_commands.py` (`doc.mep.alternatives`, `.keep`, `.forget`), prioridade, traçado e velocidade em `doc.mep.water.generate`, `ui/mep_options_window.py` (janela lado a lado), `Document.trial(unseen=True)` (ensaios que a vista não desenha), empates decididos pela posição, ramal que não sai de um tubo a menos de 8 cm da torneira em `ifc/branches.py`; 1 automação nova | Testada: 25 testes novos (`tests/test_mep_options.py`), 29 passos na janela verdadeira, fora do ecrã (`tests/gui_mep_options.py`), com a casa de teste do dono; moradias de um e dois pisos e prédios de 4 e 9 habitações |
| 0.699.0 | 2026-12-10 | AutoFinishing, alçados interiores: `model/finish_elevations.py` novo (`sides`, `elevation`, `zones_on`, `room_table`, `plan_marks`, `make`), `drawings.of_view` com `finish_elevation` e `finish_room:<compartimento>`, `detail_drawing` guarda as marcas da planta de acabamentos (`kept_marks`), `finish_commands` (comando `doc.finish.elevations`), `native.py` (automação «Alçados interiores»), `ui/automation_panel.py`; corrigida a ordem dos códigos «Rd» na legenda da planta de acabamentos. Testes: `tests/test_finish_elevations.py` (7) e na janela real `automacao_alcados_interiores` com 2 capturas |
| 0.695.0 | 2026-12-10 | AutoFinishing, ficha técnica dos materiais: `core/finish/material_sheet.py` (novo: `FIELDS`, `clean`, `to_props`/`from_props`, `consumption`, `cost`), `catalog.MaterialSpec.sheet`, `ifc/edit.py` (`set_material_sheet`, `material_sheet`; conjunto `ArqSynth_FichaTecnica`), `project_types.read_material`/`materials`, `finish_commands` (`_sheets`, `_priced`; quantidades com `consumption`, `cost`, total `cost`/`cost_rows`/`unpriced`, nota `estimated_cost`; verificação «material_unspecified»), `ui/material_editor.py` (secção «Ficha técnica»), `ui/automation_panel.py` (`_used`, `_cost_words`), textos em `core/automation/texts.py`. Testes: `tests/test_material_sheet.py` (9: núcleo 5, projeto 4) e na janela real `automacao_ficha_tecnica_dos_materiais` com 2 capturas |
| 0.694.0 | 2026-12-10 | AutoStructure, aberturas nas lajes: `core/autostructure/openings.py` (novo: `stair_rings`, `shaft_ring`, `goes_through`, `region`), `building.Void`, `layout.py` (`voids`, `Slab.voids`, `facts["through"]`, conflitos «void_beam» e «void_column»), `model/autostructure.py` (`_voids`, `Read.voids`, `Plan.slab_voids`), resumo e textos | Testada: 13 testes novos (núcleo 7, projeto 6) e janela real (1 verificação nova, 4 capturas) |
| 0.693.0 | 2026-12-10 | AutoStructure, lajes geradas: `strategy.py` (`SLAB`, `SLABS`), `layout.py` (`Slab`, `slab_outlines`, `Layout.slabs`, conflito «overhang»), `model/autostructure.py` (`slab_spec_of`, `_read_slab`, `_plan_slabs`, lajes em `apply`), comandos (`slab`, `slabs`; trancar aceita lajes), textos e painel; `ui/automation_panel.py` (`_Fields`: campos com deslocamento) | Testada: 14 testes novos (núcleo 5, projeto 8, painel 1), janela real (1 verificação nova, 5 capturas) |
| 0.692.0 | 2026-12-10 | AutoStructure, pilar que nasce em viga de transição: `layout.py` (`carry`, `held`, `_reach`, `_beside`, `_over`, `Column.on_beam`, `Beam.carries`, `Layout.transfers`, conflitos «transfer» e «transfer_long»), `continuity.py` (`Bar`, «on_beam»), `model/autostructure.py` (nomes «Viga de transição» e «Pilar sobre viga», marca e identidade, vigas lidas na continuidade), números com vírgula nas mensagens | Testada: 8 testes novos (núcleo 7, projeto 1) e 1 alargado, janela real (1 verificação, 5 capturas) |
| 0.691.0 | 2026-12-10 | AutoStructure, fase 1 (primeiro caso completo): `core/autostructure/` (`strategy` — objetivos e contextos; `building` — o edifício lido; `layout` — linhas de apoio, pilares, vigas, conflitos; `continuity`), `model/autostructure.py` (ler, planear, aplicar num passo, regenerar, trancar, zonas, estado e histórico no edifício), `model/autostructure_commands.py` (`doc.structure.strategy`, `.analyse`, `.zone`, `.generate`, `.check`, `.continuity`, `.lock`, `.clear`), 9 automações no grupo «AutoStructure» | Testada: 49 testes novos (`tests/test_autostructure_core.py` 27, `tests/test_autostructure_doc.py` 22), janela real (4 verificações, 5 capturas) |
| 0.690.0 | 2026-12-10 | AutoFinishing, plantas de acabamentos: `model/finish_plans.py` (`codes`, `room_codes`, `finish_plan`, `schedule`, `make`), vistas de folha «finishes» (planta, guardada como vista de pormenor) e «finish_map» (mapa) em `drawings.of_view`, cor dos pavimentos e legenda no PDF (`ui/pdf.py`); comando `doc.finish.plans` e automação «Plantas de acabamentos» | Testada: 5 testes novos (`tests/test_finish_plans.py`); janela real (1 verificação, 2 capturas) |
| 0.689.0 | 2026-12-10 | AutoFinishing, camadas por baixo do acabamento: `core/finish/profiles.py` (`Layer`, `Profile.under`, `layers_for`, `WATERPROOFING`, opção `layers`), `zones.floor_top`, `ifc/tiled_coverings.py` (parâmetro «Camadas», `set_tiled_covering(under=)`, camadas construídas debaixo da cama e nas camadas de material), `model/finish.py` (`Job.under`, `under` na marca e na identidade), quantidades e resultado; «camadas» no ficheiro do arquiteto | Testada: 2 testes novos no projeto, os do AutoFinishing postos em dia; janela real (1 verificação, 1 captura) |
| 0.688.0 | 2026-12-10 | AutoFinishing, paginação contínua: `model/finish.py` (`auto_start`, `FloorDatums` — a grelha do maior compartimento do piso —, `plan(floor_datum)` com um início por parede e acabamento, `Job.datum`, `layout_at` — paginação «ponto» com junta no início —, `datum` na marca e na identidade da zona); `doc.finish.rooms` e `.check` com a mesma grelha | Testada: 2 testes novos no projeto (grelha peça a peça), os do AutoFinishing postos em dia; janela real (1 verificação, 1 captura) |
