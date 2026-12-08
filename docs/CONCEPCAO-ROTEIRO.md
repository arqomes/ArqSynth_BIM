# Concepção — Roteiro

Ordem do pedido: etapas A a D primeiro (o fluxo vertical do MVP); E a H só depois de o fluxo passar os critérios de
aceitação. Cada passo fecha com o ciclo completo (auditar, planear, pôr em causa, fazer, testar, inspecionar,
forçar, criticar, corrigir, voltar a testar, documentar, porta).

## Estado (0.661.0, 2026-12-08)

Etapas **A, B, C e D feitas e testadas** numa só versão (o fluxo vertical do MVP: do compartimento desenhado à mão
até paredes BIM geradas, editadas e regeneradas). O detalhe de cada fase está em
[CONCEPCAO-PROGRESSO.md](CONCEPCAO-PROGRESSO.md); os 30 critérios de aceitação, os 8 cenários e as medições em
[CONCEPCAO-MATRIZ-DE-TESTES.md](CONCEPCAO-MATRIZ-DE-TESTES.md). Etapas E a H: **pendentes**, à espera de o dono
validar o MVP e dizer por onde seguir.

Restos das etapas A a D (ditos, não escondidos):

- **B1** — só a habitação unifamiliar tem biblioteca; as outras tipologias do pedido não aparecem enquanto não
  tiverem valores trabalhados (o utilizador pode fazer a sua tipologia).
- **B3** — a forma livre guarda-se e volta com o desfazer, mas depois de regularizada é sempre um retângulo (modo
  ortogonal); os modos angular e orgânico são da etapa G.
- **C3** — fronteiras geradas: parede, porta, vão aberto, espaço aberto. Os outros tipos do pedido (meia parede,
  envidraçado, guarda, desnível…) estão previstos no formato e não se oferecem na interface.
- **D1** — espaços exteriores (pátio, varanda) não geram ambiente; num nó onde se encontram em linha uma parede
  grossa e uma fina fica um ressalto de 9 cm (o eixo é comum); o sentido de abertura das portas é fixo.
- **D2** — separações de ambientes e eixos de composição que mudam de sítio são substituídos, não movidos.
- **D3** — «Atualizar a partir do BIM» não lê paredes rodadas, só encurtadas, alturas, nem portas mudadas de
  parede: ficam como «alterado à mão» e o programa diz quais.
- As mensagens de erro de parâmetros dos comandos (as que uma IA ou uma automação recebem) estão em inglês; as que o
  arquiteto vê na janela estão em português.
## Etapa A — Fundação

| Passo | O quê | Fase do pedido |
|---|---|---|
| A0 | Auditoria e documentos | Fase Zero |
| A1 | Motor de comandos: registo, validação, transação com retrocesso, origem, diário; MCP `commands` / `command` | Fase 1 |
| A2 | Modelo de dados da Concepção, formato `arqsynth-concept`, gravar / abrir / desfazer | Fase 2 |

## Etapa B — Concepção visual

| Passo | O quê | Fase |
|---|---|---|
| B1 | Biblioteca de habitação unifamiliar; tipologia personalizada | 3 |
| B2 | Aba «Concepção»: tela, colunas, barra de parâmetros, rodapé | 4 |
| B3 | Balões: modo livre e modo dimensionado, pegas, bloqueios, conversão do desenho livre | 5 |
| B4 | Zonas funcionais e hierarquia | 6 |
| B5 | Relações (comunicação, adjacência, proximidade, separação) e circulação manual | 7 |

## Etapa C — Geometria

| Passo | O quê | Fase |
|---|---|---|
| C1 | Motor espacial, níveis 1 e 2: conversão direta e regularização ortogonal | 8, 9 |
| C2 | Topologia: limites partilhados, nós, espaços residuais | 9 |
| C3 | Limites inteligentes: parede, porta, virtual (os outros tipos preparados) | 10 |
| C4 | Eixos de composição | 11 |
| C5 | Validação geométrica, dimensional e funcional | 26 |

## Etapa D — Conversão BIM

| Passo | O quê | Fase |
|---|---|---|
| D1 | Paredes, separações, portas e ambientes, num só passo, com proveniência | 12 |
| D2 | Regeneração não destrutiva (três estados), estados de associatividade | 13 |
| D3 | Atualizar a Concepção a partir do BIM (paredes deslocadas) | 13 |
| D4 | Projeto T3 de referência, os 8 cenários, os 30 critérios de aceitação, 10 / 25 / 50 / 100 compartimentos | 28–30 |

## Depois do MVP (não começar sem o fluxo validado)

| Etapa | O quê |
|---|---|
| E | Janelas, pavimentos, lajes; automação por eventos; macros e gravador; outras tipologias; quantificação |
| F | IA opcional: linguagem natural → dados estruturados, pré-visualização, cache, gestor de custos |
| G | Nível 3 (restrições com solver) e Nível 4 (alternativas), modos angular e orgânico, vários pisos |
| H | Integração efetiva com o ArqSynth CAD, programação por nós, bibliotecas partilhadas |

Funcionalidades comerciais (loja de automações, IA externa paga) só com o âmbito aprovado pelo dono.
