# Concepção — Registo de progresso

Atualizado: 2026-12-09, versão 0.664.0. Estados usados: Pendente · Em desenvolvimento · Em testes · Bloqueado ·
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
| 12 | Geração BIM | Validado para paredes, portas, separações, ambientes e eixos (0.661), **janelas** (0.662), **laje de piso e pavimentos** (0.663), **portas e janelas onde o arquiteto as põe** (0.664); tetos falsos, coberturas, revestimentos e o resto do §18.6 Pendentes |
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

## Etapa E1 — Janelas geradas (fase 12, §18.4 do pedido) — 0.662.0

- **Estado:** Validado.
- **Objetivo:** o mesmo «Gerar BIM» põe as janelas dos compartimentos que pedem luz natural, por regras
  determinísticas, sem as apresentar como comprovação de coisa nenhuma.
- **Feito, ponto por ponto do pedido:**

  | O pedido (§18.4) | Como ficou |
  |---|---|
  | Necessidade de iluminação natural | o visto **Luz natural (gera janelas)** de cada compartimento (`Space.daylight`); só interiores |
  | Contacto com fachada | só fronteiras que são parede para fora ou para um espaço exterior (pátio, varanda); sem fachada → aviso |
  | Orientação | **Janelas viradas a** (N, NE, E, SE, S, SO, O, NO) no compartimento ou no perfil; conta o norte do terreno |
  | Comprimento disponível | troços livres da fachada, descontados cantos e portas; a fachada com o troço livre mais comprido primeiro |
  | Dimensões | largura e altura do tipo de janela; mais alta do que a parede → aviso e não se gera |
  | Peitoril | o do tipo de janela |
  | Espaçamento | as janelas repartem-se por igual no troço; nunca mais perto umas das outras (nem das portas) do que o afastamento do perfil |
  | Afastamentos | ao canto (0,40 m) e entre janelas e portas (0,40 m), ambos do perfil de geração |
  | Tipo de janela | o do perfil, ou o do compartimento; «Não gerar janelas» desliga |
  | Não apresentar como comprovação | nota fixa no perfil e em cada compartimento; ocorrências na categoria «função» |

- **Quantas:** as pedidas pelo arquiteto (**N.º de janelas**), ou as precisas para a **área de vão pretendida**
  (10 % da área útil, por omissão). Menos do que as pedidas → aviso; menos do que a percentagem → nota.
- **Regeneração:** como as portas — atualizada no lugar quando o compartimento mexe; movida ou trocada à mão fica;
  apagada à mão não é refeita sem ordem; o que o arquiteto pôs na parede (uma janela sua, uma porta) é respeitado
  (a janela gerada que lhe ficaria por cima é recusada e dita). Bloquear / Independente / Associar / Desligar
  funcionam nas janelas.
- **Ficheiros criados:** `arqbim/core/concept/windows.py`, `tests/test_concept_windows.py`.
- **Ficheiros modificados:** `arqbim/core/concept/data.py` (campos novos), `samples.py` (a entrada do T3),
  `arqbim/model/concept_bim.py` (plano, geração, ligações), `concept_commands.py` (parâmetros),
  `arqbim/ui/concept_mode.py` e `concept_canvas.py` (campos e desenho), `arqbim/i18n.py` (39 textos, pt e en),
  `tests/test_concept_bim.py` (contagens: 54 → 62 ligações), `tests/gui_smoke.py` (`concepcao_gera_janelas`).
- **Componentes reutilizados:** `add_opening`, `move_filling`, `set_filling_type`, `filling_state` (os mesmos das
  portas), o catálogo de tipos de janela, a orientação automática das janelas do programa, a comparação de três
  estados, a topologia.
- **Decisões:** D33 a D41.
- **Dependências novas:** nenhuma.
- **Problemas encontrados e corrigidos:** com afastamentos de 0,60 m a sala do exemplo ficava sem janelas (a porta
  de entrada a meio da fachada) — afastamentos a 0,40 m e a entrada do exemplo a 15 % da fachada; a contagem pedia
  duas janelas a compartimentos de 14,5 m² por um arredondamento — passou a descontar a tolerância de área; a
  janela da cozinha ia para a parede do pátio por esta ter mais comprimento total livre — passou a contar o troço
  livre mais comprido.
- **Limitações:** as do [roteiro](CONCEPCAO-ROTEIRO.md) (sem sítio próprio na Concepção; peitoril do tipo; só luz
  natural; só fachadas direitas).
- **Riscos:** os valores por omissão estão por confirmar (D38); num projeto da 0.661 já gerado, a geração seguinte
  acrescenta janelas — é um passo de desfazer, e «Não gerar janelas» no perfil evita-o.
- **A dizer ao dono:** depois de gerar, o Verificador analisa as janelas como quaisquer outras. Com o regulamento
  que estava ativo no teste (CTE), o quarto de 12 m² com uma janela de 120×120 é assinalado: «área de vidro para o
  exterior 0,78 m² — mínimo 1,51 m² (valor a confirmar)». Não é um defeito da geração — é a prova de que as
  janelas geradas **não são** uma verificação: a regra da Concepção conta a área do vão inteiro (10 % da área
  útil), o regulamento conta o vidro e tem o seu próprio mínimo. Quem quer mais vidro sobe a percentagem no perfil
  ou escolhe um tipo de janela maior.

## Etapa E2 — Laje de piso e pavimentos gerados (fase 12, §18.6 do pedido) — 0.663.0

- **Estado:** Validado.
- **Objetivo:** o mesmo «Gerar BIM» põe a laje de piso debaixo da planta e o pavimento de cada compartimento, como
  elementos nativos que se editam depois — sem dimensionamento estrutural (§18.6: «não incluir o dimensionamento
  estrutural ou de especialidades no primeiro MVP»).
- **Feito:**

  | O quê | Como ficou |
  |---|---|
  | Laje de piso | uma por parte da planta: compartimentos interiores + paredes à volta, até à face de fora das paredes exteriores; pátios fechados = furos; topo no nível do piso; tipo do perfil (**Laje de piso**, por omissão a laje de 15 cm; «Não gerar laje») |
  | Pavimento | um por compartimento, entre as faces das paredes (numa fronteira aberta, até à linha); a área confere com a área útil do ambiente no modelo (±0,03 m²) |
  | Acabamento | o do compartimento (**Pavimento**: «O do perfil de geração», «Sem pavimento» ou um dos 5); senão o do perfil (**Pavimento**: «Pelo uso do compartimento», um dos 5, «Não gerar pavimentos») |
  | Espaços exteriores | nunca laje; pavimento só com acabamento dado pelo arquiteto |
  | O que está previsto | na coluna da direita, por compartimento: «Pavimento previsto: Cerâmico — 14,73 m²» |
  | Regeneração | como as portas: no lugar (contorno, tipo, acabamento); alterado à mão fica; apagado à mão não é refeito sem ordem («Planta: laje de piso gerado(a) e depois apagado(a)…»); Bloquear / Independente / Associar / Desligar |
  | Não é um dimensionamento | nota fixa no perfil, por baixo das escolhas |

- **De caminho — a regra dos cantos das paredes (D50, D51):** para os pavimentos acertarem nas faces das paredes foi
  preciso que as paredes estivessem onde a regra diz. Medido antes desta versão (0.662, mesma casa e mesmas
  mudanças): ao gerar de novo depois de mudar um compartimento, **10 de 10 casos** ficavam com paredes sobrepostas
  nos cantos (até 1,36 m²) e 5 com uma parede por encurtar («opening_outside»); na geração inicial da T3 havia
  0,10 m² de paredes sobrepostas e um entalhe no canto da cozinha. Agora há **uma só regra** para os cantos
  (`topology.wall_ends`), aplicada às pontas de cada parede gerada depois de feitas e ligadas; as portas e janelas
  geradas que prendiam uma parede a encurtar saem e voltam a ser feitas onde vão. Resultado: 0 m² de paredes
  sobrepostas, 0 m² de folga entre paredes, pavimentos e laje, 0 recusas — nos 10 casos de mudança, em 6 + 4
  plantas com tipos de parede misturados ao acaso (6 espessuras, 10 a 37 cm) e em grelhas de 12, 30, 40 e 100
  compartimentos.
- **Ficheiros criados:** `arqbim/core/concept/floors.py`, `tests/test_concept_floors.py` (39 testes).
- **Ficheiros modificados:** `arqbim/core/concept/data.py` (`Space.floor`, `Profile.slab`, `Profile.floor`, tipos de
  ligação `slab` e `floor`), `topology.py` (`wall_ends`, `wall_boxes`), `arqbim/model/concept_bim.py` (plano,
  geração, ligações, cantos), `concept_commands.py` (parâmetros e verificação), `arqbim/ui/concept_mode.py` e
  `concept_canvas.py` (campos), `arqbim/i18n.py` (textos pt e en), `tests/test_concept_bim.py` (contagens: 62 → 74
  ligações), `tests/gui_smoke.py` (`concepcao_gera_laje_e_pavimentos`).
- **Componentes reutilizados:** `add_slab_outline`, `set_slab_outline`, `set_element_type`, `slab_outline` (a laje
  do programa); `add_flooring`, `set_flooring`, `set_covering_outline`, `ceiling_params` (o piso do programa); os 5
  acabamentos e os seus nomes; `set_wall_end`, `wall_joints` (as juntas das paredes); a comparação de três estados.
- **Decisões:** D42 a D51.
- **Dependências novas:** nenhuma (shapely e NumPy já estavam).
- **Problemas encontrados e corrigidos:** as paredes nos cantos de três paredes e ao gerar de novo (acima, vinham
  da 0.661); durante o trabalho, a área da laje com pátios fechados descontava os furos duas vezes, e uma primeira
  versão da correção dos cantos fazia parar a geração quando um troço de parede ficava sem comprimento — ambos
  apanhados pelos testes antes de gravar.
- **Limitações:** as do [roteiro](CONCEPCAO-ROTEIRO.md) (sem dimensionamento; laje só com a planta toda; sem
  pavimento debaixo das portas; os 5 acabamentos do programa; não volta para a Concepção).
- **Riscos:** num projeto da 0.662 já gerado, a geração seguinte acrescenta a laje e os pavimentos e acerta as
  pontas das paredes nos cantos — é um passo de desfazer; «Não gerar laje» e «Não gerar pavimentos» no perfil
  evitam a laje e os pavimentos. Valores por omissão por confirmar (D45, D46).

## 0.664.0 — Reparos do dono ao testar no Windows (fases 9, 10 e 12)

- **Estado:** Validado.
- **Pedido (2026-12-09, com duas capturas):** «da primeira vez ao gerar BIM o windows bloqueou, depois consegui gerar o bim. permitir selecionar várias paredes ou todas para definir o tipo de parede mais fácil. também achei que o utilizador não tem controlo na posição das portas e janelas onde colocá-las, mas devia ter e ser um processo simples e fácil».
- **Feito:**

  | O quê | Como ficou |
  |---|---|
  | Portas | arrastam-se ao longo da parede (saltos de 5 cm; Ctrl: sem saltos; as duas distâncias aos cantos à vista); a entrada arrasta-se para outra parede exterior do compartimento; ferramenta **Porta**: um clique numa parede põe a porta (e cria a relação de Acesso se não havia); Delete apaga |
  | Janelas | arrastam-se ao longo da parede e para outra parede exterior do mesmo compartimento; ferramenta **Janela**: um clique numa parede exterior põe mais uma; Delete apaga; **Repor as janelas automáticas** devolve o compartimento às regras; ficam onde foram postas (só 5 cm ao canto e 10 cm entre vãos) |
  | Várias paredes | Shift + clique, retângulo por cima das paredes, Ctrl+A, botões **Todas / Exteriores / Interiores**; um tipo de parede para todas num só passo de desfazer; cada uma fica o que é (com porta, aberta) |
  | Bloqueio do Windows | o programa repete a chamada ao núcleo de geometria (4 tentativas, ≈ 4 s), carrega as bibliotecas ao abrir, e se falhar diz porquê em português e **não deixa nada meio feito** |

- **Defeito antigo encontrado e corrigido:** um comando do IFC cujas formas não se conseguiam fazer deixava o IFC alterado **sem passo de desfazer** — foi assim que a primeira tentativa bloqueada deixou paredes escondidas no ficheiro, e a segunda fez outras por cima. Vale para todos os comandos do programa, não só a Concepção (`IfcCommand._back_out`).
- **Defeito desta versão apanhado pela janela real antes de sair:** a tela guardava a janela escolhida num campo `window`, que tapa `QWidget.window()`; a primeira tecla na tela rebentava. Os testes fora do ecrã não o viam (a janela de substituição não tem o filtro de teclas da janela principal). Renomeado para `pane`; teste novo `test_no_field_hides_a_function_of_the_widget`.
- **Ficheiros criados:** `arqbim/ifc/kernel.py`, `tests/test_concept_places.py` (35), `tests/test_concept_board.py` (22), `tests/test_kernel.py` (12).
- **Ficheiros modificados:** `arqbim/core/concept/data.py` (`Relation.seg`, `Space.window_manual`, `window_places`), `windows.py` (à mão), `arqbim/model/concept_bim.py`, `concept_commands.py`, `document.py` (`_back_out`), `arqbim/ifc/model.py`, `arqbim/app.py`, `arqbim/ui/concept_canvas.py`, `concept_mode.py`, `arqbim/i18n.py`, `scripts/verificar_windows.py`, `tests/gui_smoke.py` (`concepcao_portas_janelas_e_paredes_a_mao`).
- **Decisões:** D52 a D61. **Dependências novas:** nenhuma.
- **Limitações:** as portas não se desviam das janelas; um só tipo de janela por compartimento; uma janela movida no 3D não volta para a tela; o bloqueio do Windows não se reproduz a pedido — o comportamento do programa perante ele está testado com um bloqueio simulado, não com o verdadeiro.
- **Riscos:** um projeto **gravado depois de ver a mensagem do bloqueio numa versão anterior** pode ter paredes repetidas escondidas; convém recomeçar num projeto novo. Os mínimos à mão (5 cm, 10 cm) e o salto de 5 cm estão por confirmar (D54, D59).

## Fases 14 a 19

- **Estado:** Pendente. O motor de comandos, o formato e as origens (`rule`, `macro`, `automation`, `event`,
  `local_language`, `ai_cache`, `ai_external`) já as admitem; nada delas aparece na interface.

---

## Resultados dos testes

O pormenor (critério a critério, cenários, medições) está na [matriz de testes](CONCEPCAO-MATRIZ-DE-TESTES.md).
Até à 0.663 correram no WSL (Python 3.12); na 0.664 os testes sem janela correram no Windows (Python 3.13) e a
janela real no WSL.

**0.665.0 (a porta abre sozinha para o lado certo) — 2026-12-09:**

- **Todos os testes automáticos do programa**, no Windows, na pasta de trabalho (com o trabalho por gravar de
  outra sessão): **1747 testes, 0 falhas** (9 saltados, como antes), 1 329 s. Mais 36 do que na 0.664 (1711): 35 são desta versão (28 + 7); o outro não é da Concepção (há trabalho de outra sessão por gravar na pasta).
- **As baterias da Concepção e dos comandos**, no Windows: **324 testes, 0 falhas**, 144 s (comandos, MCP, núcleo, geração, tela e coluna, portas, pavimentos, à mão, janelas, núcleo de geometria).
- **A Concepção na janela real** (`concept_tab_flow`, WSL): **21 verificações, 0 falhas**, à primeira corrida (nova: `concepcao_porta_abre_sozinha`). Correu com a bateria sem janela a correr ao mesmo tempo no Windows.
- **«Verificar Windows»** (`scripts/verificar_windows.py`): passa.
- **Os passos do Teste 11 do guia** foram corridos antes de serem escritos, pelos comandos e com o rato entregue
  à tela fora do ecrã (`tests/test_concept_board.py` e duas sondas): o que a coluna diz em cada passo, as setas,
  a folha a acompanhar o arrasto, a regra do edifício público, a lotação. As frases do «Gerar BIM» dos passos 9 e
  10 são as da 0.664 (a contagem «1 atualizado» foi confirmada pelos comandos, não lida na janela).
- **Não coberto:** a janela no Windows nativo; o aspeto das setas com outro tema ou outra
  escala do ecrã (vistas numa imagem tirada fora do ecrã, tema claro); portas de duas folhas ou de correr (o
  perfil só oferece portas de uma folha; viradas, ficam como estão).

**0.664.0 (portas e janelas à mão, várias paredes, bloqueio do Windows) — 2026-12-09:**

- **Todos os testes automáticos do programa**, no Windows, na pasta de trabalho: **1711 testes, 0 falhas** (9
  saltados, como antes), 1 314 s. Correram **antes** da correção do campo `window` → `pane`; depois dela foram
  repetidas as baterias da Concepção e dos comandos: **289 testes, 0 falhas**, 123 s.
- **A Concepção na janela real** (`concept_tab_flow`, WSL): **20 verificações, 0 falhas** (a nova é
  `concepcao_portas_janelas_e_paredes_a_mao`). À primeira corrida falhou — o defeito do campo `window`, acima.
- **Todos os percursos da janela: não foram repetidos nesta versão.** Mudou código comum (`model/document.py`,
  `ifc/model.py`, `app.py`): está coberto pelos 1711 testes sem janela, não pela janela.
- **«Verificar Windows»** (`scripts/verificar_windows.py`): passa, com a verificação nova do motor de geometria.
- **Os passos do Teste 10 do guia** foram corridos um a um, com o rato entregue à tela fora do ecrã, antes de
  serem escritos. Os passos 14 e 15 («Ver no 3D») não foram vistos no 3D com o rato.
- **Não coberto:** o bloqueio verdadeiro do Windows (simulado nos testes); o cursor em forma de mão; a janela
  no Windows nativo.

**0.663.0 (laje de piso e pavimentos):**

- **Todos os testes automáticos do programa**, na pasta de trabalho: **1643 testes, 0 falhas** (39 novos, da laje
  e dos pavimentos), 1 213 s.
- **A Concepção na janela real** (`concept_tab_flow`): **19 verificações, 0 falhas** (a nova é
  `concepcao_gera_laje_e_pavimentos`).
- **Todos os percursos da janela: não foram repetidos nesta versão** — só mudaram os ficheiros da Concepção e textos.
- **Os passos do Teste 9 do guia** foram corridos um a um pelos comandos antes de serem escritos (mensagens, áreas,
  cotas da laje, o texto da ocorrência ao apagar a laje). Os cliques no 3D dos passos 10 e 11 não foram feitos com
  o rato.

**0.662.0 (janelas):**

- **Todos os testes automáticos do programa**, sobre exatamente o que foi gravado nesta versão: **1604 testes, 0
  falhas** (37 novos, das janelas), 1 188 s. Na pasta de trabalho, com o trabalho por gravar da outra sessão: 1604
  testes, 0 falhas, 1 185 s.
- **A Concepção na janela real** (`concept_tab_flow`), sobre exatamente o que foi gravado: **18 verificações, 0
  falhas** (a nova é `concepcao_gera_janelas`).
- **Todos os percursos da janela: não foram repetidos nesta versão.** Esta versão só mexeu nos ficheiros da
  Concepção e em textos; nenhum código comum do programa mudou (ao contrário da 0.661). Os números abaixo são os
  da 0.661.
- **Os passos do Teste 8 do guia** foram corridos um a um pelos comandos; dois passos que eu tinha escrito de
  cabeça estavam errados e foram corrigidos (num quarto de 3,15 m não cabem duas janelas de 1,20 m com os
  afastamentos; a suite virada a norte fica com uma janela a norte e outra a poente).

**0.661.0 (etapas A a D):**

- **Todos os testes automáticos do programa**, sobre exatamente o que foi gravado nessa versão: 1567 testes, 0
  falhas (144 novos).
- **A Concepção na janela real** (`concept_tab_flow`): 17 verificações, 0 falhas.
- **Todos os percursos da janela:** 752 verificações, 743 passam; as 9 que falham são as mesmas que falham sem este
  trabalho (bateria de comparação: 736 verificações, 10 falhas). Nenhuma regressão.
- **Os 30 critérios de aceitação:** 30 passam (o 2.º — arrastar da biblioteca — com os eventos de arrastar e largar
  entregues à tela; o gesto do rato verifica-se à mão).
- **Os 8 cenários da casa T3:** 8 passam.
- **Medido:** casa T3 gerada em 0,65 s; 100 compartimentos regularizados em 0,15 s e gerados em 3,5 s; gerar de
  novo sem mudanças, 0,02 s (T3) a 0,23 s (100); pico de memória de 163 MB (T3) a 258 MB (100 compartimentos com o
  modelo gerado). **Com as janelas (0.662):** casa T3 em 0,83 s (8 janelas); 100 compartimentos com luz natural em
  todos, 4,0 s (27 janelas) e 268 MB.
- **Não coberto por testes automáticos:** o gesto de arrastar do sistema, as janelas de pergunta, o tema escuro, o
  Windows nativo, mais de 100 compartimentos.
- **Deixado pelos testes na pasta:** a bateria da janela grava de novo `exemplos/Casa de teste completa.ifc` e
  `.arqsynthbim`; não entram no commit (basta «Discard changes» nesses dois ficheiros no GitHub Desktop).

## Riscos

- **Convenção dimensional (D8) e tipos por omissão (D17) por confirmar** com o dono: mudam números, não a
  arquitetura.
- **Trabalho de outra sessão por gravar na mesma pasta:** o commit desta versão leva só as alterações da
  Concepção; a outra sessão terá de usar um número de versão acima de 0.665.
- **O ficheiro `tests/gui_smoke.py`** é muito grande (28 mil linhas); o percurso da Concepção corre sozinho com
  `ARQBIM_GUI_ONLY=concept_tab_flow`.

## Próxima etapa

O dono experimenta o MVP, as janelas, a laje com os pavimentos, as portas e janelas à mão e a abertura das portas
([guia e passos de teste](CONCEPCAO-GUIA.md), Testes 8 a 11) e decide: confirmar D63 a D65 (a ordem dos usos, a
dobradiça a meio da parede, as 50 pessoas); confirmar D8, D17, D38 (os valores das janelas), D45 e D46 (acabamentos pelo uso e laje de
15 cm); por onde seguir (o resto da E: automação por eventos, gravador, tetos falsos, coberturas; F: IA opcional;
G: solver e alternativas; H: CAD) e que tipologia vem a seguir à habitação. Nada disto começa sem ordem.

## Como correr os testes

No WSL (Ubuntu 24.04), na pasta do projeto:

- Núcleo e geração: `/opt/arqbim/venv/bin/python -m unittest tests.test_commands tests.test_concept_core
  tests.test_concept_bim tests.test_concept_windows tests.test_concept_floors tests.test_command_mcp tests.test_mcp`
  (229 testes, 1,5 minutos)
- Tudo: `/opt/arqbim/venv/bin/python -m unittest discover -s tests` (cerca de 20 minutos).
- A janela, só a Concepção: `QT_QPA_PLATFORM=xcb ARQBIM_GUI_ONLY=concept_tab_flow /opt/arqbim/venv/bin/python
  tests/gui_smoke.py` (com o programa do dono fechado e sem outros testes a correr).
