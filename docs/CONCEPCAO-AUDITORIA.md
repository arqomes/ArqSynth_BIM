# Concepção — Auditoria do ArqSynth BIM (Fase Zero)

Data: 2026-12-08. Versão auditada: 0.660.0 (commit `3bb1b5a`, ramo `main`).
Pedido do dono: «ArqSynth BIM — Concept, Spatial Engine & Deterministic Automation» (metodologia Gauntlet Loop).

Documentos irmãos: [arquitetura](CONCEPCAO-ARQUITETURA.md) · [roteiro](CONCEPCAO-ROTEIRO.md) ·
[progresso](CONCEPCAO-PROGRESSO.md) · [matriz de testes](CONCEPCAO-MATRIZ-DE-TESTES.md) ·
[decisões](CONCEPCAO-DECISOES.md).

## 0. Estado da pasta quando a auditoria começou

- Havia alterações **por gravar que não são deste trabalho**: a barra de título nova
  (`arqbim/ui/title_bar.py`, e mexidas em `main_window.py`, `ribbon.py`, `theme.py`, `art_icons.py`, `i18n.py`,
  `tests/gui_smoke.py`, `tests/test_projects.py`, `tests/test_start.py`), de 2026-12-02. A janela arranca com elas
  (`tests.test_start` e `tests.test_projects`: 13 testes, OK). **Ficam como estão**: não são desfeitas, e os commits
  da Concepção levam só o que é da Concepção.
- Outro worktree: `C:\BIM-bateria` (ramo `bateria-gui`, parado na 0.537). Não é tocado.

## 1. Arquitetura atual

| Tema | O que existe | Onde |
|---|---|---|
| Linguagem | Python 3.12 no Linux (WSL), 3.13 no Windows | `requirements.txt` |
| Interface | Qt (PySide6 6.12): `MainWindow` ligada à mão, sem sistema de extensões | `ui/main_window.py` |
| 3D e plantas | pygfx sobre wgpu; plantas e cortes são vistas da mesma cena 3D | `render/viewport.py` |
| Motor geométrico 3D | OpenCascade, dentro do IfcOpenShell 0.9; `manifold3d` só para os volumes de diagrama | `ifc/` |
| Geometria 2D | shapely 2.2 (já vem com o IfcOpenShell) e NumPy | `core/rooms.py`, `core/slabs.py`, `core/walls.py`… |
| Núcleo BIM | **O IFC vivo é a fonte de verdade** (`IfcModel`, ~45 mixins); só `ifc/` importa o IfcOpenShell | `ifc/model.py` |
| Camada de comandos BIM | Funções em `model/bim.py`, cada uma embrulha um `IfcCommand` | `model/bim.py` |
| Documento | `Document`: IFC + esboços + vistas + folhas + cotas… | `model/document.py` |
| Coordenadas | Metros; planta (x, y), z para cima; origem deslocada se o modelo estiver a mais de 1 km | `ifc/model.py` (`origin`) |
| Unidades | Camada do modelo em metros; o ficheiro IFC em mm; medidas escritas por `core/units.py` | — |
| Tolerâncias | **Não há constante comum**: cada módulo tem a sua (1e-6 a 1e-3; 2 cm para fechar ambientes) | vários |
| Seleção | `Viewport.set_selection`, `select_rooms`; seleção pela GPU | `render/viewport.py` |
| Snaps | `viewport.snap`, `infer_point`, `direction_snap` — todos presos à vista 3D | `tools/base.py` |
| Ferramentas | Classe `Tool` (`pointer_down/move/up`, `typed`, `options`), lista `ALL_TOOLS` | `tools/` |
| Propriedades | `PropertiesPanel`: um método `show_*` por tipo de objeto, sem protocolo | `ui/properties.py` |
| Eventos | `Document.subscribe(fn)`; marcadores (`__grid__`, `__views__`…) no conjunto de alterados | `model/document.py` |
| Desfazer / refazer | Pilha própria (`_undo`, `_redo`); o IFC com as transações do IfcOpenShell | `model/document.py` |
| Agrupar num passo | `undo_mark()` + `join_since()` → `JoinedCommand` | idem |
| Pisos | `IfcBuildingStorey`; `doc.active_storey`, `doc.storeys()`, `work_level()` | idem |
| Vistas | Abas próprias (`ViewTabs`): 3D, planta, corte, folha, tabela, início, Presentation | `ui/view_tabs.py` |
| Materiais | Catálogo de tipos por camadas (`TypeSpec`) e de vãos (`OpeningSpec`) | `ifc/catalog.py` |
| IFC | Ler e gravar IFC4; validação com as regras EXPRESS nos testes | `ifc/` |
| Gravação | `.ifc` + ficheiro ao lado `.arqsynthbim` (JSON) + `.bcfzip`; dados também em `ArqSynth_Parametros` | `model/document.py` |
| Testes | 80 ficheiros `unittest` + `tests/gui_smoke.py` (janela real, ~630 verificações) | `tests/` |
| IA | Servidor MCP próprio (14 ferramentas), ligado à janela; sem cliente de IA dentro do programa | `mcp/`, `ui/ai_link.py` |

## 2. Inventário do que se reaproveita

Nada disto é refeito; a Concepção chama-o.

| Para quê | O que já existe | Como a Concepção o usa |
|---|---|---|
| Programa de necessidades | `room_program.Need` (nome, área, quantidade, uso, piso, uid), gravado no IFC; painel «Ambientes» | É **o** programa da Concepção: previsto / colocado / pendente contam-se sobre as mesmas linhas |
| Usos e tipos de edifício | `program_rules.USES` (40 usos), `BUILDING_TYPES` (16) | Os modelos de compartimento apontam para estes usos |
| Zonas conflitantes | `program_rules.conflict_of`, regra `MOD-zonas-conflitantes` | A validação avisa de uma comunicação direta entre usos em conflito **antes** de haver portas |
| Paredes com encontros | `bim._make_wall` + `core.walls.find_joint/joint` (L e T), como em `model_from_cad` | A geração cria as paredes com o mesmo código, num só passo |
| Portas | `IfcModel.add_opening`, `core.openings.fits/clamp_s`, `move_filling` | Uma porta por relação de comunicação, com verificação de cabimento |
| Ambientes | `IfcModel.add_space` (ponto dentro de paredes), `update_spaces` automático a cada edição | Um `IfcSpace` por compartimento; a área útil vem do próprio ambiente |
| Limite virtual | `add_separator` → `IfcVirtualElement` («separação de ambientes») | Limite virtual = separação de ambientes: dois espaços contados, nenhuma parede |
| Ligação programa ↔ ambiente | `set_room_need` («Programa», «UsoPrograma» no `IfcSpace`) | Os ambientes gerados ficam ligados à linha do programa |
| Eixos | `GridAxis`, `bim.set_grid` (um passo), `next_grid_tag` | Os eixos gerados são eixos normais do projeto, editáveis como os outros |
| Dados no elemento | `IfcModel.set_property`, `ArqSynth_Parametros`, `ArqSynth_Controlo` | Proveniência no conjunto `ArqSynth_Concepcao` |
| Variantes | `design_options` (`IfcGroup` «Variante») | Fica para a fase de alternativas (os ambientes não entram em variantes hoje) |
| Verificador | regras em JSON, achados com «esperado / encontrado», «Ir para» | O mesmo formato de ocorrência; regras legais só com perfil normativo |
| Abas e colunas próprias | padrão do Presentation (`PresentationMode`): ícone na barra da esquerda, aba fixa, colunas e barra de parâmetros suas | A Concepção segue o mesmo padrão |
| Tela 2D | `SheetCanvas` (folhas): QPainter, zoom na roda, deslocar com o botão do meio | A tela da Concepção é uma página do mesmo género |
| MCP | tabela de ferramentas com esquema e verificação (`protocol.check`) | A IA passa a poder chamar os **mesmos** comandos registados |
| Régua de desempenho | `core/perf.py`, `scripts/benchmark.py`, `scripts/sonda_janela.py` | Os passos da Concepção são medidos com a mesma régua |

## 3. Lacunas (o que não existe em lado nenhum)

1. **Registo de comandos com identificador estável.** Um comando é só um objeto com `label` (texto traduzido), `do`,
   `undo`. Não há nome estável, versão, esquema de parâmetros nem resultado estruturado — exceto na tabela do MCP.
2. **Origem das operações.** Nenhum comando sabe se veio da mão, de uma regra, de um algoritmo ou da IA.
3. **Transação com retrocesso para grupos.** Dentro de um `IfcCommand` há retrocesso (`ifc.discard()`); num grupo
   (`undo_mark`/`join_since`), se o 3.º comando falha, os dois primeiros ficam feitos e soltos.
4. **Versão do formato lida ao abrir.** O ficheiro ao lado grava `"version": 1`, mas nada o lê; não há migrações.
5. **Diagrama de balões, relações desejadas, zonas do utilizador.** Só existem adjacências *proibidas* (zonas
   conflitantes) e *observadas* (portas entre ambientes).
6. **Áreas por omissão para habitação.** Não há lista de compartimentos de uma moradia nem áreas recomendadas.
7. **Ambiente a partir de um polígono.** Um ambiente nasce sempre de um ponto dentro de paredes fechadas.
8. **Cruzamentos de paredes em X.** Os encontros resolvem L e T; duas paredes que se cruzam a meio não são ligadas.
9. **Porta sem verificação ao criar.** `bim.add_opening` não confirma que a porta cabe nem a distância às esquinas.
10. **Parede interior × exterior por omissão.** Há um só tipo por omissão (`parede_alv_20`); «exterior» é calculado
    depois (`update_external`).
11. **Gravador de macros, motor de regras de automação, adaptador de IA, gestor de custos.** Não existem.

## 4. Dependências e licenças

Tudo o que o MVP precisa **já está instalado**. Nenhuma dependência nova.

| Biblioteca | Licença | Uso na Concepção |
|---|---|---|
| NumPy 2.5 | BSD-3 | contas |
| shapely 2.2 | BSD-3 | espaços residuais (união de retângulos) — já usada em `core/` |
| IfcOpenShell 0.9 | LGPL-3.0 | só através de `ifc/` |
| PySide6 6.12 | LGPL-3.0 | tela e painéis |

Candidatas do pedido, avaliadas e **não introduzidas** nesta etapa:

| Candidata | Decisão | Porquê |
|---|---|---|
| NetworkX | não | o grafo de relações do MVP são dicionários; ligações e componentes fazem-se em 30 linhas |
| OR-Tools (CP-SAT) | adiar para o Nível 3 | o MVP (conversão direta + regularização) não precisa de solver; Apache-2.0, sem obstáculo de licença, mas ~30 MB a redistribuir — pede-se ao dono quando o Nível 3 começar |
| SciPy | não | sem uso |
| Pydantic | não | a validação de esquemas faz-se com o verificador próprio (`mcp/protocol.check`, alargado) |
| SQLite | não | os dados da Concepção são JSON no ficheiro ao lado, como todos os outros |
| R-tree | não agora | 100 compartimentos = 4 950 pares; medido na matriz de testes |
| Open CASCADE direto | não | já chega pelo IfcOpenShell |

## 5. Linha de base de desempenho

Medida na janela real (WSL, `scripts/sonda_janela.py`), 0.658.0, projeto `ArqSynthP.ifc` (38 elementos) —
`benchmark/janela.md`, 2026-12-01:

| Edição | Até voltar | Trabalho depois (soma) |
|---|---|---|
| Abrir o projeto | 2,2 s | — |
| Selecionar uma parede | 34–44 ms | 80–90 ms |
| Pôr uma porta numa parede | 61–63 ms | 150 ms |
| Desfazer / refazer | 52–57 ms | 147 ms |
| Alongar uma parede | 46–47 ms | 143 ms |
| Mover uma parede 10 cm | 54–57 ms | 138 ms |

Estes números são a referência: a Concepção não os pode piorar (o módulo só trabalha quando a sua aba está aberta ou
quando se manda gerar). As medidas próprias da Concepção (10 / 25 / 50 / 100 compartimentos) ficam na
[matriz de testes](CONCEPCAO-MATRIZ-DE-TESTES.md), medidas e não estimadas.

Custos conhecidos que a geração herda: cada `IfcCommand` corre ~24 passos de acompanhamento e triangula o que mudou
(`docs/PLANO-ESTRUTURA-FLUIDA.md`). Por isso a geração faz **um só** `IfcCommand` para tudo.

## 6. Riscos

| Risco | Efeito | Como se trata |
|---|---|---|
| `main_window.py` tem alterações alheias por gravar | conflito ao gravar commits | mexidas mínimas e localizadas; commits só com os troços da Concepção |
| Cruzamentos em X | paredes por ligar | os limites são partidos em todos os nós antes de gerar: nunca há X, só L e T |
| Ambiente só nasce de paredes fechadas | um compartimento aberto não ganha `IfcSpace` | limites virtuais e de espaços exteriores viram separações de ambientes, que fecham o contorno |
| Convenção dimensional (eixo × face) | áreas úteis menores do que as desenhadas | convenção declarada (ver decisões); área útil **prevista** mostrada antes de gerar e **medida** depois |
| Regeneração apagar trabalho manual | perda de trabalho | comparação de três estados por propriedade; por omissão o BIM alterado à mão fica |
| Painel novo alargar a coluna | 3D estreita-se, testes em cascata | guardas existentes (`janela_nao_cresce`, `paineis_cabem_nas_colunas`) aplicadas ao painel novo |
| Valores da biblioteca lidos como lei | erro de projeto | cada valor leva a etiqueta «recomendado»; nenhuma regra legal sem perfil normativo |

## 7. Pré-requisitos resolvidos antes da Etapa A

- O ambiente de testes responde no Linux (11 testes de `test_room_program_manager` + `test_kept` em 1,5 s).
- Nenhum bloqueio crítico: não é preciso substituir componentes, mudar licenças nem alterar a arquitetura.
