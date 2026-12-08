# Concepção — Registo de progresso

Atualizado: 2026-12-08, versão 0.661.0. Estados usados: Pendente · Em desenvolvimento · Em testes · Bloqueado ·
Necessita de revisão · Validado · Concluído. «Validado» quer dizer: feito, com os testes automáticos a passar e
verificado na janela real; passa a «Concluído» quando o dono do projeto o experimentar e aceitar.

Para outra sessão continuar: ler, por esta ordem, [a auditoria](CONCEPCAO-AUDITORIA.md),
[a arquitetura](CONCEPCAO-ARQUITETURA.md), [as decisões](CONCEPCAO-DECISOES.md), [o roteiro](CONCEPCAO-ROTEIRO.md),
este registo e [a matriz de testes](CONCEPCAO-MATRIZ-DE-TESTES.md). Como correr os testes está no fim deste
documento.

## Resumo

| Fase do pedido | O quê | Estado |
|---|---|---|
| Zero | Auditoria e documentos | Validado |
| 1 | Motor de comandos | Validado |
| 2 | Modelo de dados conceptuais | Validado |
| 3 | Biblioteca de tipologias | Validado para habitação unifamiliar; as outras tipologias Pendentes |
| 4 | Interface «Concepção» | Validado |
| 5 | Balões de estudo prévio | Validado |
| 6 | Zonas funcionais | Validado |
| 7 | Relações e circulações | Validado (relação vertical só registada) |
| 8 | Motor espacial, níveis 1 e 2 | Validado; níveis 3 e 4 Pendentes |
| 9 | Regularização geométrica | Validado no modo ortogonal; angular e orgânico Pendentes |
| 10 | Limites espaciais | Validado para parede, porta, vão aberto e espaço aberto; os outros tipos Pendentes |
| 11 | Eixos | Validado |
| 12 | Geração BIM | Validado para paredes, portas, separações, ambientes e eixos; janelas, pavimentos e lajes Pendentes |
| 13 | Associatividade e regeneração | Validado |
| 14–19 | Automação, IA, cache, gravador, alternativas, CAD | Pendente (só depois do MVP aceite) |
| 26 | Validação | Validado |

Dependências introduzidas: **nenhuma** (chegaram o shapely e o NumPy que o programa já usava). Licenças: sem
alteração (MPL 2.0).

---

## Fase Zero — Auditoria

- **Estado:** Validado.
- **Objetivo:** conhecer o que existe antes de escrever uma linha; decidir o que se reaproveita.
- **Feito:** arquitetura atual, ferramentas reutilizáveis, dependências e licenças, desempenho medido, lacunas.
- **Ficheiros criados:** `docs/CONCEPCAO-AUDITORIA.md`, `-ARQUITETURA.md`, `-DECISOES.md`, `-ROTEIRO.md`.
- **Componentes reutilizados (em todo o trabalho):** `Document.execute` e os comandos IFC (desfazer / refazer),
  `_make_wall`, `add_opening`, os encontros de paredes, a «separação de ambientes» (`IfcVirtualElement`), os
  ambientes e as suas regiões (`core/rooms`), os eixos (`GridAxis`), o catálogo de tipos, o ficheiro ao lado
  `.arqsynthbim`, o padrão do Presentation (aba fixa, colunas trocadas, barra de parâmetros), o tema
  (`ui/theme.py`), o i18n, o servidor MCP.
- **Problemas encontrados:** a versão gravada no ficheiro ao lado não era lida (não havia migração); a união de
  paredes resolve encontros em L e T, não em X.
- **Riscos:** outra sessão tem trabalho por gravar na mesma pasta (barra de título, ícones, tema): os ficheiros
  comuns foram alterados só nos sítios da Concepção.

## Fase 1 — Motor de comandos

- **Estado:** Validado.
- **Objetivo:** uma só porta para alterar o projeto, igual para a janela, as automações e a IA.
- **Feito:** registo de comandos com identificador estável, nome (pt / en), categoria, parâmetros com esquema
  (obrigatórios, tipos, valores por omissão), pré-condições, pré-visualização (`preview=True` não altera nada),
  execução numa transação (um passo de desfazer; se falhar a meio, volta tudo atrás), origem de quem pediu
  (`manual`, `rule`, `spatial`, `macro`, `automation`, `event`, `local_language`, `ai_cache`, `ai_external`),
  duração, diário de execuções por documento. Um defeito num comando é um resultado com erro, nunca uma queda do programa.
  - 28 comandos: 27 `concept.*` e `bim.walls.create`.
  - MCP: `commands` (lista, ou o esquema de um) e `command` (corre um comando registado, origem `ai_external`).
- **Ficheiros criados:** `arqbim/model/commands.py`, `arqbim/mcp/command_tools.py`, `tests/test_commands.py`,
  `tests/test_command_mcp.py`.
- **Ficheiros modificados:** `arqbim/mcp/tools.py` (as duas ferramentas), `arqbim/model/document.py` (marca de
  desfazer, transação), `tests/test_mcp.py` (lista de ferramentas e o limite de tamanho da lista: 4900 → 5550
  caracteres, por duas ferramentas a mais).
- **Decisões:** D7, D22, D31.
- **Testes:** `tests.test_commands` (19), `tests.test_command_mcp` (4), `tests.test_mcp`.
- **Limitações:** as mensagens de erro de parâmetros estão em inglês (são para quem programa ou para a IA); o
  diário fica em memória e só vai para ficheiro com `ARQSYNTH_DIARIO` definido.
- **Segurança da IA (§21.5 do pedido):** pela ligação só se correm comandos registados, com os parâmetros
  verificados; não há execução de código, acesso a ficheiros nem alteração direta do modelo por esta via
  (`test_nothing_but_the_registered_commands`). Nada é enviado para fora: não há nenhuma chamada de rede.

## Fase 2 — Modelo de dados

- **Estado:** Validado.
- **Feito:** `Concept` (modo, tipologia, pavimento, referencial local, compartimentos, zonas, relações, regras de
  fronteira, terreno, perfil de geração, ligações aos elementos gerados, variantes, revisão), `Space`, `Zone`,
  `Relation`, `Site`, `Profile`, `Link`. A intenção (área pretendida, mínimos, o que é obrigatório) fica separada
  da geometria (esboço e retângulo regular). Formato `arqsynth-concept` com versão, migração passo a passo, campos
  desconhecidos preservados, dados inválidos postos de lado e ditos. Gravado com o projeto; desfazer e refazer.
- **Ficheiros criados:** `arqbim/core/concept/data.py`, `arqbim/model/concept_doc.py`,
  `arqbim/model/concept_commands.py`, `tests/test_concept_core.py`, `tests/test_concept_bim.py`.
- **Ficheiros modificados:** `arqbim/model/document.py` (a Concepção no documento, gravar / abrir / novo).
- **Decisões:** D3, D5, D6, D9, D32.
- **Limitações:** um piso por Concepção (o pavimento escolhido).

## Fase 3 — Biblioteca de tipologias

- **Estado:** Validado para habitação unifamiliar. As restantes: Pendente.
- **Feito:** 20 modelos de compartimento (sala de estar, sala de jantar, cozinha, quartos, suite, closet,
  instalações sanitárias, escritório, lavandaria, despensa, arrumos, garagem, circulação, entrada, varanda,
  terraço, pátio, jardim), cada um com área, largura mínima, proporção, zona, privacidade, luz natural, fachada —
  **valores recomendados, com essa etiqueta na interface, nunca apresentados como lei**. Tipologia do utilizador
  (guardada na pasta de dados do programa). Casa T3 de referência (12 compartimentos, 161 m²).
- **Ficheiros criados:** `arqbim/core/concept/library.py`, `samples.py`. **Modificado:** `arqbim/paths.py`.
- **Decisões:** D18, D21.
- **Limitações:** habitação coletiva, educação, saúde, comércio, indústria, hotelaria, religiosos e
  administrativos não têm biblioteca; não aparecem na lista enquanto não tiverem valores trabalhados.

## Fase 4 — Interface

- **Estado:** Validado.
- **Feito:** ícone na barra da esquerda, aba fixa «Concepção», tela 2D, coluna esquerda (biblioteca, programa,
  zonas), coluna direita (propriedades, validação, elementos gerados), barra de ferramentas, rodapé. Ver
  [arquitetura §6](CONCEPCAO-ARQUITETURA.md) e [o guia](CONCEPCAO-GUIA.md).
- **Ficheiros criados:** `arqbim/ui/concept_mode.py`, `arqbim/ui/concept_canvas.py`,
  `arqbim/core/concept/sketching.py`.
- **Ficheiros modificados:** `arqbim/ui/main_window.py` (módulo, aba, teclas, limpar ao mudar de projeto),
  `arqbim/ui/view_tabs.py` (aba fixa), `arqbim/ui/icons.py` (ícone), `arqbim/i18n.py` (274 textos, pt e en),
  `tests/gui_smoke.py` (o percurso `concept_tab_flow`).
- **Decisões:** D1, D2, D4.
- **Problemas encontrados e corrigidos:** uma barra de abas solta por cima da tela; o rodapé apertado; a tela
  enquadrava o terreno inteiro e a casa ficava um selo; nomes e áreas cortados nas etiquetas; as etiquetas
  comparavam a área pelos eixos com a área útil pedida.
- **Limitações:** a 1280 px de largura, numa casa com 19 m de frente, os compartimentos mais pequenos só mostram a
  área (sem a pretendida); aproximando com a roda aparece tudo.

## Fases 5, 6 e 7 — Balões, zonas, relações

- **Estado:** Validado.
- **Feito:** modo Livre (balões) e Dimensionado (retângulos com medidas); forma livre à mão, guardada como esboço;
  mover, esticar pelas pegas, apanhar os lados dos vizinhos, bloquear (tudo, na interface; só a posição, a largura,
  o comprimento ou a área, pelos comandos); zonas com cor,
  zonas dentro de zonas, atribuir, escolher e mover uma zona inteira; relações de acesso (porta ou vão aberto,
  largura, posição), adjacência, proximidade, afastamento, circulação, dependência; relação com o exterior (a
  entrada); estado de cada relação (cumprida / por cumprir, com o pedido e o existente).
- **Limitações:** a relação vertical fica registada e não é verificada (um só piso); a circulação é um
  compartimento como os outros, desenhado pelo arquiteto (não há circulação gerada sozinha).

## Fases 8 e 9 — Motor espacial e regularização

- **Estado:** Validado (níveis 1 e 2, modo ortogonal).
- **Feito:** conversão direta do esboço; regularização assistida — alinhar lados próximos, tirar sobreposições
  pequenas, fechar folgas, partilhar fronteiras, ajustar às áreas úteis pedidas onde há um lado livre, respeitar
  bloqueios e o limite do terreno, arredondar ao módulo. Determinístico (a mesma entrada dá a mesma saída, pela
  mesma ordem). Cancelável e com limite de tempo. O que não consegue resolver fica como ocorrência — nunca relaxa
  uma obrigação em silêncio. Topologia: fronteiras partilhadas, nós, sobras, compartimentos sem tamanho.
- **Ficheiros criados:** `arqbim/core/concept/spatial.py`, `topology.py`.
- **Decisões:** D8, D11, D20, D23, D24, D25.
- **Limitações:** nível 3 (restrições com solver) e nível 4 (alternativas) por fazer; o OR-Tools só entra, com a
  licença verificada (Apache 2.0), quando o nível 3 começar.

## Fases 10 e 11 — Limites e eixos

- **Estado:** Validado.
- **Feito:** cada fronteira é parede interior, parede exterior, espaço aberto (sem parede) ou o que o arquiteto
  fixar; portas e vãos abertos pelas relações de acesso; eixos de composição pelas linhas de parede (sem
  duplicados: dois mais perto do que a distância de alinhamento do perfil são um só), como eixos normais do
  programa.
- **Ficheiros criados:** `arqbim/core/concept/axes.py`, `validate.py`.
- **Decisões:** D10, D16.

## Fases 12 e 13 — Geração BIM e associatividade

- **Estado:** Validado.
- **Feito:** ver [arquitetura §5](CONCEPCAO-ARQUITETURA.md). Paredes, portas, separações, ambientes e eixos num só
  passo de desfazer; proveniência no elemento (`ArqSynth_Concepcao`) e na Concepção (`Link`); regeneração por três
  estados; estados associado / alterado à mão / bloqueado / independente / apagado; gerar só os compartimentos
  escolhidos; «Atualizar a partir do BIM».
- **Ficheiros criados:** `arqbim/model/concept_bim.py`.
- **Ficheiros modificados:** `arqbim/ifc/edit.py`, `arqbim/ifc/spaces.py`, `arqbim/core/rooms.py` (regiões de um
  piso calculadas uma vez por comando; posição de uma porta lida sem medir a parede — melhorias que servem todo o
  programa).
- **Decisões:** D12 a D15, D17, D26 a D30.
- **Problemas encontrados e corrigidos:** gerar 100 compartimentos demorava dezenas de segundos (as regiões dos
  ambientes eram refeitas por cada ambiente); depois da correção, ver as medições na matriz de testes.
- **Limitações:** as do roteiro (espaços exteriores, ressalto de 9 cm, sentido das portas, separações e eixos
  substituídos, o que «Atualizar a partir do BIM» não lê).
- **A dizer ao dono:** depois de gerar, o Verificador analisa o modelo como sempre. Com o regulamento que estava
  ativo no teste (CTE), as portas interiores de 80 cm do perfil por omissão são assinaladas (largura útil 0,76 m,
  mínimo 0,90 m «valor a confirmar»). Não é um defeito da geração: é a escolha D17, que o dono deve confirmar.

## Fases 14 a 19

- **Estado:** Pendente. O motor de comandos, o formato e as origens (`rule`, `macro`, `automation`, `event`,
  `local_language`, `ai_cache`, `ai_external`) já as admitem; nada delas aparece na interface.

---

## Resultados dos testes (2026-12-08, WSL, Python 3.12)

O pormenor (critério a critério, cenários, medições) está na [matriz de testes](CONCEPCAO-MATRIZ-DE-TESTES.md).

- **Todos os testes automáticos do programa**, sobre exatamente o que foi gravado nesta versão: 1567 testes, 0
  falhas (144 novos).
- **A Concepção na janela real** (`concept_tab_flow`): 17 verificações, 0 falhas.
- **Todos os percursos da janela:** 752 verificações, 743 passam; as 9 que falham são as mesmas que falham sem este
  trabalho (bateria de comparação: 736 verificações, 10 falhas). Nenhuma regressão.
- **Os 30 critérios de aceitação:** 30 passam (o 2.º — arrastar da biblioteca — com os eventos de arrastar e largar
  entregues à tela; o gesto do rato verifica-se à mão).
- **Os 8 cenários da casa T3:** 8 passam.
- **Medido:** casa T3 gerada em 0,65 s; 100 compartimentos regularizados em 0,15 s e gerados em 3,5 s; gerar de
  novo sem mudanças, 0,02 s (T3) a 0,23 s (100); pico de memória de 163 MB (T3) a 258 MB (100 compartimentos com o
  modelo gerado).
- **Não coberto por testes automáticos:** o gesto de arrastar do sistema, as janelas de pergunta, o tema escuro, o
  Windows nativo, mais de 100 compartimentos.
- **Deixado pelos testes na pasta:** a bateria da janela grava de novo `exemplos/Casa de teste completa.ifc` e
  `.arqsynthbim`; não entram no commit (basta «Discard changes» nesses dois ficheiros no GitHub Desktop).

## Riscos

- **Convenção dimensional (D8) e tipos por omissão (D17) por confirmar** com o dono: mudam números, não a
  arquitetura.
- **Trabalho de outra sessão por gravar na mesma pasta:** o commit desta versão leva só as alterações da
  Concepção; a outra sessão terá de usar um número de versão acima de 0.661.
- **O ficheiro `tests/gui_smoke.py`** é muito grande (28 mil linhas); o percurso da Concepção corre sozinho com
  `ARQBIM_GUI_ONLY=concept_tab_flow`.

## Próxima etapa

O dono experimenta o MVP ([guia e passos de teste](CONCEPCAO-GUIA.md)) e decide: confirmar D8 e D17; por onde
seguir (E: janelas, pavimentos, automação; F: IA opcional; G: solver e alternativas; H: CAD) e que tipologia vem a
seguir à habitação.

## Como correr os testes

No WSL (Ubuntu 24.04), na pasta do projeto:

- Núcleo e geração: `/opt/arqbim/venv/bin/python -m unittest tests.test_commands tests.test_concept_core
  tests.test_concept_bim tests.test_command_mcp tests.test_mcp`
- Tudo: `/opt/arqbim/venv/bin/python -m unittest discover -s tests` (cerca de 20 minutos).
- A janela, só a Concepção: `QT_QPA_PLATFORM=xcb ARQBIM_GUI_ONLY=concept_tab_flow /opt/arqbim/venv/bin/python
  tests/gui_smoke.py` (com o programa do dono fechado e sem outros testes a correr).
