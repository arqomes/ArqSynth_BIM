# Concepção — Roteiro

Ordem do pedido: etapas A a D primeiro (o fluxo vertical do MVP); E a H só depois de o fluxo passar os critérios de
aceitação. Cada passo fecha com o ciclo completo (auditar, planear, pôr em causa, fazer, testar, inspecionar,
forçar, criticar, corrigir, voltar a testar, documentar, porta).

## Estado (0.664.0, 2026-12-09)

Etapas **A, B, C e D feitas e testadas** na 0.661.0 (o fluxo vertical do MVP: do compartimento desenhado à mão
até paredes BIM geradas, editadas e regeneradas). Da etapa **E**, a pedido do dono, estão feitas e testadas a
**geração de janelas** (E1, 0.662.0, «Etapa E: janelas») e a **laje de piso e os pavimentos** (E2, 0.663.0, «Sim,
siga»); o resto da etapa E (E3, E4) e as etapas F a H continuam **pendentes**, à espera de ordem. O detalhe de cada
fase está em [CONCEPCAO-PROGRESSO.md](CONCEPCAO-PROGRESSO.md); os 30 critérios de aceitação, os 8 cenários, as
janelas, a laje, os pavimentos e as medições em [CONCEPCAO-MATRIZ-DE-TESTES.md](CONCEPCAO-MATRIZ-DE-TESTES.md).

**0.665.0 — reparo do dono ao testar a 0.664** (não é uma etapa nova): a porta abre sozinha para o lado certo — para dentro do compartimento que serve, com a folha encostada à parede mais próxima; num edifício público as saídas abrem para fora; duas setas na tela para a inverter. Não comprova a segurança contra incêndio.

**0.664.0 — reparos do dono ao testar no Windows** (não é uma etapa nova): portas e janelas postas e arrastadas à mão na tela, várias paredes escolhidas de uma vez para lhes dar um tipo, e o bloqueio do Windows ao gerar (o programa tenta de novo sozinho e, se falhar, não deixa nada meio feito). Restos, ditos: as portas não se desviam das janelas; todas as janelas de um compartimento são do mesmo tipo; uma janela movida no 3D não volta para a tela; dos percursos da janela real só o da Concepção foi corrido nesta versão (20 verificações, 0 falhas).

Restos da E2, laje e pavimentos (ditos, não escondidos):

- **Não há dimensionamento estrutural** (§18.6 do pedido): a laje tem a espessura do tipo escolhido no perfil.
- A laje só se gera com a **planta toda** (com «Gerar BIM» só para alguns compartimentos fica como está).
- **Debaixo das portas** (a soleira, na espessura da parede) não há pavimento: o pavimento acaba na face da parede.
- Espaços exteriores: nunca laje; pavimento só se o arquiteto lhe der um acabamento (e vai até às linhas do
  espaço, não há paredes).
- Os acabamentos são os 5 do programa (cerâmico, madeira, pedra, vinílico, betão afagado), com a espessura de cada
  um; não há acabamento próprio do utilizador. A tabela «pelo uso» e a laje de 15 cm estão **por confirmar**.
- Laje ou pavimento alterados à mão ficam «alterado à mão» e não voltam para a Concepção.
- Tetos falsos, coberturas, revestimentos, rodapés, mobiliário, equipamentos e estruturas (§18.6) continuam por
  fazer.
- De caminho, a regra dos cantos das paredes geradas passou a ser uma só (D50 em
  [CONCEPCAO-DECISOES.md](CONCEPCAO-DECISOES.md)): acabaram as paredes sobrepostas nos cantos de três paredes de
  espessuras diferentes e ao gerar de novo depois de mudar a planta.

Restos da E1, janelas (ditos, não escondidos):

- A janela gerada **não tem sítio próprio na Concepção**: é calculada pelas regras. Movida ou trocada de tipo à mão
  no modelo fica «alterado à mão» e a geração respeita-a, mas «Atualizar a partir do BIM» não a traz de volta (não
  há para onde). Uma janela que as regras mudam de parede é trocada por uma nova (como as portas), não movida.
- Com «Não gerar janelas» no perfil, um compartimento com tipo de janela próprio continua a recebê-las (é assim
  que se pede «só este compartimento»).
- O **peitoril** e as medidas são sempre os do tipo de janela; não há peitoril por compartimento.
- Só o visto **Luz natural** pede janelas: não há regra de ventilação, de vistas nem de privacidade.
- Só fachadas direitas (o modo ortogonal); uma janela nunca é encolhida nem trocada por uma mais estreita para
  caber — a falta é dita na validação.
- As janelas **não comprovam** iluminação natural, ventilação, conforto nem regulamentos (§18.4 do pedido); os
  valores por omissão (10 %, 0,40 m, 0,40 m) estão por confirmar com o dono.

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

## Etapa E — Mais elementos e automação (uma parte de cada vez, com ordem do dono)

| Passo | O quê | Fase | Estado |
|---|---|---|---|
| E1 | Janelas: luz natural, fachada, orientação, comprimento disponível, medidas, peitoril, espaçamento, afastamentos, tipo | 12 (§18.4) | **Feito (0.662.0)** |
| E2 | Laje de piso (planta toda, até às faces de fora, topo no nível) e pavimento de cada compartimento (entre as faces, acabamento pelo uso ou escolhido) | 12 (§18.6) | **Feito (0.663.0)** |
| — | Portas e janelas à mão na tela (arrastar, ferramentas Porta e Janela), várias paredes com um tipo, bloqueio do Windows ao gerar | 9, 10, 12 | **Feito (0.664.0)**, a pedido do dono |
| — | A porta abre sozinha para o lado certo (habitação: para dentro; edifício público: saídas para fora; folha à parede mais próxima; inverter com um clique) | 9, 12 | **Feito (0.665.0)**, a pedido do dono |
| E3 | Automação por eventos; macros e gravador | 14, 17 | Pendente |
| E4 | Outras tipologias; quantificação | 3 | Pendente |

## Depois do MVP (não começar sem o fluxo validado)

| Etapa | O quê |
|---|---|
| E | (ver acima) o que falta: automação por eventos; macros e gravador; outras tipologias; quantificação; tetos falsos, coberturas, revestimentos, rodapés (§18.6) |
| F | IA opcional: linguagem natural → dados estruturados, pré-visualização, cache, gestor de custos |
| G | Nível 3 (restrições com solver) e Nível 4 (alternativas), modos angular e orgânico, vários pisos |
| H | Integração efetiva com o ArqSynth CAD, programação por nós, bibliotecas partilhadas |

Funcionalidades comerciais (loja de automações, IA externa paga) só com o âmbito aprovado pelo dono.
