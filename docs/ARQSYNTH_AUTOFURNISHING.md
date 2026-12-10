# ArqSynth AutoFurnishing — especificação técnica

Equipamento e organização espacial automática. Módulo do **ArqSynth Automation Engine**
(`docs/ARQSYNTH_AUTOMATION_ROADMAP.md`): não tem motor próprio — os seus comandos estão no registo único
(`model/commands.py`), correm pelo motor da automação (`model/automation.py`: um passo de desfazer, ensaio que não
altera o projeto) e aparecem no grupo **AutoFurnishing** da aba Automação.

> **Princípio:** um objeto não ocupa só o espaço da sua geometria. Ocupa também o espaço de que precisa para
> funcionar, para ser usado e para se relacionar com o resto da arquitetura.

Estados usados neste documento: **Planeada** · **Em desenvolvimento** · **Implementada** (código escrito) ·
**Testada** (com testes automáticos que passam e, quando tem interface, verificada na janela real).

---

## 1. O que já existia e é reutilizado

| Necessidade | O que o programa já tem | Como é usado |
|---|---|---|
| Peças de mobiliário | `core/loose_furniture.py` (camas, mesas de cabeceira, sofás, poltrona, mesas, cadeira, secretária, estante, móvel de TV, planta), `bim.add_loose` | São as peças que o AutoFurnishing coloca. Não há segunda biblioteca de geometria |
| Roupeiros | `core/cabinets.py` (módulo «wardrobe», largura paramétrica até 2,70 m), `bim.add_cabinet` | O roupeiro do quarto; a largura é a «variante dimensional autorizada» da família |
| Louças sanitárias | `ifc/sanitary.py` (`FIXTURES`: sanita, lavatório, bidé, base de duche, banheira, com as ligações de água e esgoto e a zona livre de 0,80 × 0,70 m desenhada a tracejado), `bim.add_fixture` | São as louças que o AutoFurnishing coloca (0.679; um teste prende as medidas da biblioteca às de `FIXTURES`). Acrescentado o lava-mãos |
| Cozinhas | Móveis inferiores e superiores com canto cego (`core/cabinets.py`, `bim.add_cabinet`), bancada única sobre os móveis, recortada para a placa e o lava-loiça e refeita sozinha quando eles mudam (`core/kitchens.py`, `ifc.add_worktop`, `follow_worktops`), aparelhos com as ligações (`core/appliances.py`, `ifc.add_appliance`), lava-loiça (`ifc/sanitary.py`) | São as peças com que o AutoFurnishing faz a cozinha (0.680; um teste prende as medidas da biblioteca às destes módulos). Não há segunda cozinha: a ferramenta manual «Cozinha» e a automação criam os mesmos elementos |
| Compartimentos e a sua função | Ambientes (`IfcSpace`) lidos pelo Verificador (`verify/reader.py`: contorno, área, uso deduzido ou escolhido), programa de necessidades (`model/program_rules.py`: 48 usos, tipos de edifício) | O contorno útil e a função de cada compartimento; o tipo de edifício do projeto |
| Portas e janelas | `ifc.filling_state` (posição, largura, peitoril, altura, lado), `ifc.door_hinge` (dobradiças), `door_swing_points` (para onde abre) | Varrimento da porta, zona de aproximação, altura do peitoril |
| O que já está no compartimento | `doc.objects` (malhas) | Contorno simplificado (envolvente convexa em planta) e altura de cada objeto — a malha não é percorrida outra vez |
| Percursos | `model/escape_routes.py` (caminho mais curto até à saída, largura nula) | Mantém-se para a evacuação. O Spatial Flow Engine é novo: verifica percursos **com largura** |
| Tipologias | `core/concept/library.py` (tipologias da Concepção, extensíveis por ficheiro) | A função dos compartimentos gerados pela Concepção chega pelo Ambiente |
| Regras com fonte | `core/automation/profiles.py` (`Rule`: regulamento / recomendação / gabinete / utilizador) | Os valores ergonómicos são **recomendações**, nunca apresentados como lei |

O que **não** existia: dados funcionais dos objetos (frente, zonas de uso), reconhecimento das zonas das portas e
janelas, verificação de percursos com largura, programas de equipamento, distribuição automática.

## 2. Arquitetura

```
core/furnish/            geometria pura (sem IFC, sem Qt) — testável com polígonos
    objects.py           biblioteca inteligente: dados funcionais de cada peça, envelopes, modos de uso
    envelopes.py         tipos de envelope e matriz de compatibilidade
    room.py              o compartimento reconhecido: contorno, lados, zonas das portas e janelas, o que lá está
    flow.py              Spatial Flow Engine: área livre, área percorrível com uma largura, alcance, estrangulamento
    programs.py          programas de equipamento por função (do programa / recomendado / opcional); os do utilizador
    scene.py             o teste único «pode estar aqui?» (cada «nunca» da matriz) e «corta um percurso?»
    kitchen.py           (0.680) a bancada de cozinha feita à medida das paredes livres do compartimento
    layout.py            candidatos, filtros, composição com retrocesso, pontuação explicada, alternativas
    check.py             verificação do mobiliário que existe, seja de quem for — com os mesmos testes de scene.py
model/furnish.py         lê o compartimento do projeto, aplica a solução, reconhece o que foi feito à mão
model/furnish_commands.py   comandos `doc.furnish.*` no registo único
model/concept_furnish.py    (0.683) modo conceptual: lê os compartimentos da Concepção, faz e guarda o estudo
model/concept_furnish_commands.py   (0.683) comandos `concept.furnish*` no registo único
core/automation/native.py   automações de origem do grupo AutoFurnishing
```

Referencial de um objeto: **x** ao longo da largura, **y** da frente (−profundidade/2, o lado de onde se usa) para
as costas (+profundidade/2), **z** para cima — o das peças soltas já existentes.

## 3. Objetos inteligentes (`core/furnish/objects.py`)

Cada objeto tem, além da peça que o desenha (`maker`: peça solta ou armário):

| Campo | Significado |
|---|---|
| `key`, `category`, `names` | identificador persistente, classificação (cama, roupeiro, secretária, assento…), nome |
| `maker`, `piece` | a peça do programa que o desenha: peça solta (`loose`), armário (`cabinet`), louça sanitária (`fixture`, 0.679) ou aparelho de cozinha (`appliance`, 0.680) |
| `raised`, `housed`, `sill` | (0.680) a que altura do chão começa (móvel superior, exaustor); se está embutido noutra peça (placa, forno, lava-loiça: não é um corpo à parte); se foi feito para ficar debaixo de uma janela (móvel inferior, máquina de lavar loiça) |
| `uses` | funções de compartimento compatíveis |
| `size`, `widths` | dimensões reais; larguras autorizadas pela família (nunca deformado fora delas — pedir outra é recusado) |
| `wall` | como se relaciona com a parede: costas encostadas, livre |
| `light` | peça leve que se afasta para passar ou usar (a cadeira): pode estar numa zona de uso — mas não no varrimento nem na aproximação de uma porta (0.678) |
| `under` | (0.678) quanto uma cadeira entra debaixo do seu bordo (mesa de jantar, secretária: 0,30 m); 0 = nada. Uma cadeira arrumada até aí não é colisão; mais fundo, ou debaixo de outro móvel, é |
| `modes` | os envelopes, em **modos** de uso (ex.: cama de solteiro usada pela esquerda *ou* pela direita) |

A altura (de `size`) é comparada com o peitoril de cada janela: mais alto, não pode ficar à frente dela; mais
baixo, pode mas desconta.

Os dados funcionais não dependem da malha: são retângulos no referencial do objeto. O utilizador pode acrescentar
ou corrigir objetos num ficheiro (`<pasta da suite>/mobilar/objetos.json`) sem tocar no código.

### Envelopes (`core/furnish/envelopes.py`)

| Envelope | O que é | Exemplo |
|---|---|---|
| físico | o que o objeto ocupa | a cama |
| uso | onde a pessoa está para o usar | a faixa ao lado da cama; a cadeira afastada da secretária |
| movimento | o que as partes móveis varrem | as portas do roupeiro |
| manutenção | acesso para limpar, reparar | (fases seguintes) |
| acessibilidade | aproximação e manobra do perfil escolhido; **folgas** que têm de ficar livres mas onde ninguém precisa de chegar | círculo de rotação; os 21 cm de cada lado da sanita (0.679) |

Um envelope da frente ou das costas pode ser **mais largo ou mais estreito** que o objeto (`wider`) e **deslocado**
ao longo dele (`shift`) — 0.679: a frente da sanita tem 80 cm para uma louça de 38; da banheira de 1,70 m só 90 cm
têm de estar livres, numa ponta ou a meio (três modos de uso).

Zonas do compartimento tratadas como envelopes: **varrimento da porta**, **aproximação da porta**, **frente da
janela**, **corredor obrigatório**, **zona proibida**.

Matriz de compatibilidade (o que pode sobrepor-se):

| | físico | uso | movimento | porta | janela |
|---|---|---|---|---|---|
| **físico** | nunca | nunca | nunca | nunca | depende da altura: mais alto que o peitoril, nunca; mais baixo, a evitar |
| **uso** | nunca | pode (não se usam ao mesmo tempo) | pode | pode | pode |
| **movimento** | nunca | pode | a evitar | a evitar | pode |

«Nunca» elimina a posição. «A evitar» desconta na pontuação e fica dito no resultado.

## 4. Reconhecimento do compartimento (`core/furnish/room.py`, `model/furnish.py`)

Lido de cada Ambiente: contorno útil (faces acabadas), furos (pilares), área, função, portas (ombreiras, largura,
para onde abre, dobradiças, número de folhas), janelas (largura, peitoril, altura), objetos existentes (contorno
simplificado e altura) e quais foram postos ou mexidos à mão.

Zonas geradas:
- **porta que abre para dentro**: o setor que a folha varre (uma folha com dobradiças conhecidas) ou o retângulo
  das folhas (duas folhas); **porta de correr ou que abre para fora**: só a aproximação;
- **aproximação da porta**: um retângulo à largura do vão, para dentro;
- **frente da janela**: uma faixa à largura do vão, com o peitoril e a verga guardados.

O que não se consegue decidir é dito, não adivinhado: compartimento sem função reconhecida («sem programa»),
porta sem lado de abertura legível (tratada como abrindo para dentro, o caso mais exigente, e assinalada).

## 5. Spatial Flow Engine (`core/furnish/flow.py`)

- **Área livre** = contorno útil − envelopes físicos.
- **Área percorrível com a largura L** = área livre encolhida de L/2: onde pode estar o centro de uma pessoa
  (um disco de diâmetro L) sem tocar em nada. Um caminho de largura nula não conta.
- **Alcance**: dois sítios estão ligados com a largura L quando a mesma parte da área percorrível chega aos dois.
- **Estrangulamento**: a maior largura com que dois sítios continuam ligados (procura por bisseção).
- **Manobra**: existe um círculo livre de diâmetro D ligado à porta (perfis de acessibilidade).

Percursos obrigatórios de um compartimento: de cada porta a cada zona de uso dos objetos do programa, e das portas
entre si. Perfis de circulação (larguras) em `objects.PROFILES`, ajustáveis; os valores são recomendações
(§10).

## 6. Programas de equipamento (`core/furnish/programs.py`)

Por função de compartimento, uma lista de **unidades** (uma peça ou um conjunto rígido de peças — a cama com as
mesas de cabeceira, a secretária com a cadeira), cada uma com papel (**do programa** / recomendada / opcional),
prioridade e alternativas por ordem de preferência (a maior primeiro; não cabe → a seguinte).

«Do programa» quer dizer que o programa de equipamento a pede — **não é uma obrigação legal**.

Ordem que nenhuma pontuação troca: primeiro o que é **do programa**, depois o **recomendado**; os **opcionais** só
entram se não tirarem lugar aos outros nem à circulação, e são pesados pela pontuação.

**Relações entre peças (0.678)** — uma necessidade pode dizer como fica em relação a outra peça do compartimento
(posta pelo programa ou à mão):

| Relação | O que pede | Exemplo |
|---|---|---|
| `facing` (em frente a) | virada para a outra (até 20° de desvio), entre `least` e `most` da frente dela, com o meio a não mais de `off` do eixo dela; a faixa entre as duas (1,00 m de largura, a partir do que a outra tem à frente) passa a ser **espaço de uso**: nada lá é posto e tem de caber no compartimento | o móvel de TV e o sofá: 1,80–4,50 m, 0,60 m |
| `at` (junto a) | num dos lugares dados no referencial da outra (`spots`: dx, dy, ângulo) | a poltrona no topo da mesa de centro, virada para ela |

Quem tem uma relação `facing` é colocado logo a seguir à peça a que se liga, seja qual for o seu papel — a faixa de
visão é tomada antes de a mesa de jantar procurar o meio da sala. Se a relação não se consegue cumprir, a peça
**não é posta** (motivo «relação») e é dita; nunca fica de lado. Sem a outra peça no compartimento, é colocada como
qualquer outra.

**Necessidades feitas à medida do compartimento (0.680).** Uma necessidade pode ter `fit` em vez de uma lista de
unidades: as alternativas são então compostas para aquele compartimento, cada uma com o seu único lugar
(`Unit.at`), e passam pelo mesmo teste único e pela mesma procura que as outras. Hoje há um `fit`: `kitchen`, a
bancada de cozinha (`core/furnish/kitchen.py`):

- **Onde pode haver bancada**: em cada lado do compartimento, os troços livres de 60 cm de fundo — fora do
  varrimento e da aproximação das portas, do que já lá está e das janelas com peitoril abaixo da bancada.
- **Ordem de trabalho**: frigorífico, móvel de apoio, lava-loiça (80 cm), máquina de lavar loiça ao lado dele,
  bancada de preparação (60 cm; 30 no mínimo), placa (60 cm) com o forno por baixo e o exaustor por cima, 30 cm de
  móvel depois da placa; o que sobra do troço são mais móveis, até 4,80 m.
- **Formas**: em linha; em **L** à volta de um canto reto (móvel de canto cego de 1,00 m encostado ao canto, a
  zona de águas numa perna e a de cozedura na outra, a placa a 30 cm pelo menos do canto); em linha com o
  **frigorífico noutra parede**, quando não cabe na da bancada.
- **Quando não cabe tudo**, por esta ordem: sai a máquina de lavar loiça; o frigorífico passa para outra parede; a
  bancada de preparação desce para 30 cm; sai o móvel depois da placa. Sem lava-loiça, placa e frigorífico não há
  bancada — é dito.
- **Nunca**: frigorífico, exaustor (logo, a placa) ou móveis superiores à frente de uma janela; móveis inferiores
  à frente de uma janela mais baixa que a bancada; menos de 90 cm livres à frente da bancada, do frigorífico e da
  máquina de lavar loiça; a bancada no caminho de uma porta ou a cortar uma passagem.
- **Mérito de cada bancada (explicado)**: lava-loiça debaixo da janela (0,25); triângulo de trabalho — soma das
  distâncias entre os meios das frentes do lava-loiça, da placa e do frigorífico — entre 3,60 e 6,60 m (0,25);
  comprimento de bancada até 3,60 m (0,20); frigorífico mais perto da porta do que a placa (0,15); 1,20 m livres
  à frente do lava-loiça (0,15). Entre bancadas igualmente completas ganha a de maior mérito.
- **Móveis superiores** por cima dos inferiores (de 1,45 a 2,17 m), fora das janelas, do frigorífico e do
  exaustor; podem ser dispensados (campo «Móveis superiores»).
- **Colisões por altura**: uma peça por cima de outra (móvel superior sobre a bancada, exaustor sobre a placa) não
  colide com ela; `scene._collide` compara os níveis.

Programas de origem: **cozinha** (0.680: a bancada), **cozinha com mesa** (0.680: a bancada e, opcional, uma mesa de
1,20 m com 4 cadeiras — é a das cozinhas com 12 m² ou mais), **casa de banho** (0.679: banheira — ou base de duche quando não cabe —, sanita, lavatório,
bidé opcional ao lado da sanita, relação `at`), **instalação sanitária de serviço** (0.679: sanita e lavatório, ou
lava-mãos quando o lavatório não cabe; é a dos compartimentos com menos de 2,5 m² ou chamados «lavabo», «serviço»,
«social»; «banho», «suite» pedem a casa de banho), **sala de estar** (0.678: sofá de 3 ou de 2 lugares com ou sem mesa de centro; móvel de TV
recomendado, em frente ao sofá; poltrona, estante e planta opcionais), **sala de jantar** (0.678: mesa de 1,80 m com
6 cadeiras, de 1,20 m com 4, ou de 1,20 m encostada à parede com 4; planta opcional — só até 30 m²: maior é um
refeitório, ainda sem programa), **sala de estar e jantar** (0.678: as duas; escolhida quando o nome o diz —
«jantar», «comum» — ou quando a sala tem 18 m² ou mais e o projeto não tem sala de refeições), **quarto de casal** (cama de casal com 2, 1 ou nenhuma mesa de cabeceira; roupeiro de
2,00 a 1,00 m; secretária opcional), **quarto individual** (cama de solteiro com ou sem mesa; roupeiro de 1,50 a
0,80 m; secretária recomendada), **escritório** (secretária com cadeira; estante recomendada). Um quarto é de casal
ou individual pelo nome («casal», «suite», «individual», «solteiro»…), senão pela área (a partir de 10,5 m², de
casal), ou como se pedir na automação.

**Programas do utilizador, sem código** — `<pasta da suite>/mobilar/programas.json`:

```json
{"programmes": [
  {"key": "quarto_hospedes", "names": ["Quarto de hóspedes", "Guest room"], "use": "quarto", "match": ["hóspedes"],
   "needs": [
     {"slot": "cama", "role": "programme", "names": ["Cama", "Bed"],
      "units": [{"kind": "bed", "object": "cama_solteiro", "tables": "left", "prefs": [["not_door_wall", 1.0]]},
                {"kind": "bed", "object": "cama_solteiro", "tables": "none", "use": "left"}]},
     {"slot": "roupeiro", "role": "recommended", "units": [{"kind": "wardrobe", "width": 1.2}]},
     {"slot": "estante", "role": "optional", "units": [{"kind": "single", "object": "estante"}]}]}]}
```

Conjuntos (`kind`): `bed` (cama com mesas de cabeceira), `wardrobe`, `desk` (secretária com cadeira), `single` (uma
peça), e desde a 0.678 `sofa` (`object`, `table`: com mesa de centro) e `dining` (`object`, `ends`: cadeiras nos
topos, `wall`: encostada). Relações, na necessidade:
`"relations": [{"kind": "facing", "category": "sofa", "least": 1.8, "most": 4.5, "off": 0.6}]` ou
`{"kind": "at", "category": "sofa", "spots": [[-1.43, -1.33, 90], [1.43, -1.33, 270]]}`.

Com a chave de um programa de origem, toma o lugar dele; com `match`, é o dos compartimentos dessa função com uma
dessas palavras no nome; com chave nova e sem `match`, passa a ser o programa dessa função (assim se dá programa a
uma função que o programa ainda não tem). Uma entrada errada (objeto que não existe, largura fora da família) é
dita no resultado e fica de fora; as outras valem. Preferências de lugar (`prefs`): `not_door_wall`, `away_door`,
`near_door`, `centred`, `corner`, `not_window_wall`, `near_window`, `long_wall` e, desde a 0.679, `wet_wall` (na
parede onde já há louças — uma só prumada; senão, quanto mais perto delas melhor) e `out_of_sight` (fora da faixa
que se vê pela porta aberta — a sanita). Uma peça pode pedir um modo de uso (`"mode"`: a base de duche em que se
entra pela frente, pela esquerda, pela direita).

## 7. Distribuição (`core/furnish/layout.py`)

Determinística — as mesmas condições dão a mesma solução; não há sorteio.

1. **Análise** — compartimento, função, zonas, o que já lá está (fixo).
2. **Seleção** — o programa da função; unidades já satisfeitas pelo que existe saem da lista.
3. **Áreas** — proibidas (portas), condicionadas (janelas), livres.
4. **Candidatos** — por unidade: cada lado reto do compartimento × posições (cantos, centro do lado, encostado ao
   que já está, passo regular) × modos de uso. **Unidades livres** (0.678 — a mesa de jantar com as cadeiras): uma
   grelha de 25 cm que passa pelo centro do compartimento, paralela e perpendicular ao lado maior; a melhor posição
   é o meio do maior espaço que sobra (mais chão a toda a volta). Unidades com relação `at`: só os lugares dados.
5. **Filtragem** — fora os que violam um «nunca» (§3) ou cortam um percurso obrigatório (§5).
6. **Composição** — primeiro as do programa e as mais difíceis; **retrocesso** quando uma escolha impede a
   seguinte; feixe limitado dos melhores candidatos de cada unidade — desde a 0.678 o melhor de **cada parede**
   primeiro (o sofá é experimentado em paredes diferentes), e mais largo para o que é do programa (3) do que para
   o recomendado (2) e o opcional (1).
7. **Pontuação** — só de soluções que cumprem tudo o que é obrigatório.
8. **Validação** — cada posição e a solução completa passam pelos mesmos testes (`scene.py`) com que se verifica o
   mobiliário feito à mão (`check.py`).
9. **Apresentação** — as melhores, diferentes entre si, cada uma com os seus números e os motivos.
10. **Aplicação** — objetos nativos (peças soltas, armários), cada um com a marca do compartimento e do lugar que
    ocupa na solução.

### Pontuação explicada

`pontuação = Σ peso × critério`, cada critério entre 0 e 1 e guardado com a frase que o explica: largura do
percurso mais apertado, área livre contínua, janelas desimpedidas, relações (cabeceira fora da parede da porta,
secretária junto à luz…), opcionais colocadas e, desde a 0.678, **relações** (quão centrado e a que distância fica
o que está em frente a outra peça). Os objetivos («Equilíbrio», «Circulação mais larga», «Mais área livre» — este sem os
opcionais) mudam os pesos. Uma pontuação alta **não é uma certificação**.

### Quando o programa não cabe todo (0.679)

Primeiro procura-se uma solução com **tudo** o que o programa pede, com todas as alternativas de cada peça (uma
banheira que não deixa lugar à sanita dá lugar à base de duche antes de se desistir da sanita). Se não houver,
deixa-se de fora **uma** das peças pedidas, da última para a primeira (o lavatório antes da sanita, o roupeiro
antes da cama), e procura-se outra vez; depois duas, e assim por diante. Fica a solução com mais peças do programa
e, com as mesmas, a que guarda as primeiras. Entre as soluções com as mesmas peças ganha a que tem a alternativa
preferida de cada uma (a maior), pela ordem do programa; só depois entra a pontuação.

### Sem solução

O resultado diz o que não coube e porquê (quantas posições foram experimentadas e o que as eliminou: fora do
compartimento, porta, janela, uso de outro objeto, percurso) e o que se pode fazer: outra peça, uma largura
menor autorizada, tirar um opcional, rever uma abertura ou a geometria — **propostas**, nunca executadas sem
ordem. Paredes, vãos e limites de compartimentos não são alterados.

## 8. O que é do arquiteto fica

Cada objeto posto pelo AutoFurnishing leva a marca de como foi feito (compartimento, unidade, posição). Ao repetir:

| Objeto | O que acontece |
|---|---|
| posto à mão (sem marca) | fica; conta como obstáculo e, se for do tipo pedido, como já satisfeito |
| automático, mexido à mão (posição, tamanho, peça) | passa a ser do arquiteto: fica como está |
| automático, intacto | pode ser reposto pela nova solução; se a solução é a mesma, nada muda (nem passo de desfazer) |
| automático, **trancado** (0.682) | fica onde está, como se fosse do arquiteto, e a necessidade do programa para que foi posto conta como satisfeita — com o conjunto todo a que pertence (a cama com as mesas de cabeceira, a bancada da cozinha) |

Nunca é apagado nem substituído mobiliário manual.

## 9. Comandos e automações

| Comando | O que faz | Estado |
|---|---|---|
| `doc.furnish.check` | Verifica o mobiliário que existe: colisões físicas e funcionais, portas, janelas, percursos com largura, manobra. Não altera nada | Testada (0.677) |
| `doc.furnish.rooms` | Mobila os compartimentos pedidos (o selecionado, um piso, todos) com o programa da função de cada um, num passo de desfazer. `uses`: só os compartimentos dessas funções; `bath`: banheira se couber / só banheira / só duche; `upper`: cozinhas com ou sem móveis superiores; `alternative` / `choice` (0.681): qual dos arranjos do compartimento | Testada — quartos e escritórios (0.677), salas de estar, de jantar e comuns (0.678), instalações sanitárias (0.679), cozinhas (0.680) |
| `doc.furnish.clear` | Tira o mobiliário automático intacto; o trancado fica (0.682) | Testada (0.677) |
| `doc.furnish.lock` | (0.682) Tranca (`locked` falso: destranca) as peças automáticas indicadas em `elements` — ou, indicando um ambiente, todas as dele. Um passo de desfazer; nada a mudar: nenhum. As peças postas à mão são ditas, não alteradas (ficam sempre) | Testada (0.682) |
| `concept.furnish` | (0.683) Modo conceptual: mobila como **estudo** os compartimentos interiores regularizados da Concepção (`uids`: só esses), com o programa da função de cada um. Não cria nada no modelo; o estudo fica guardado no compartimento. Um passo de desfazer; pedido duas vezes, nada muda. Com `preview`, diz o resultado sem guardar | Testada (0.683) |
| `concept.furnish.clear` | (0.683) Tira o estudo de mobiliário (de `uids`, ou de todos) | Testada (0.683) |
| `concept.furnish.state` | (0.683) Só leitura: de cada compartimento com estudo, se está em dia ou desatualizado, se cabe, e o ambiente do BIM gerado a partir dele | Testada (0.683) |
| `concept.furnish.to_bim` | (0.683) Passa o estudo para o modelo: mobila com `doc.furnish.rooms` os ambientes gerados a partir dos compartimentos com estudo em dia, com o perfil e o objetivo do estudo, e diz onde o modelo não confirma o estudo | Testada (0.683) |

Automações de origem no grupo **AutoFurnishing** (só as que têm comando real por trás): **Mobilar os
compartimentos** (Onde · Quartos · Banho · Preferir · Passagens para), **Equipar as instalações sanitárias** (0.679 —
o AutoSanitary do pedido: o mesmo comando, só para as instalações sanitárias; Onde · Banho · Passagens para),
**Equipar as cozinhas** (0.680 — o AutoKitchen do pedido: o mesmo comando, só para as cozinhas; Onde · Móveis
superiores · Passagens para), **Verificar circulação e colisões**, **Tirar o mobiliário automático**, **Trancar /
Destrancar as peças selecionadas** (0.682), **Mobilar o estudo prévio (Concepção)** (0.683 · Preferir · Passagens
para). As categorias
AutoEquipment, AutoLandscape, AutoParking, AutoFunctional e AutoOptimize do pedido ainda não têm comandos e por
isso **não aparecem** — não há botões sem função.

Numa cozinha, os móveis inferiores, superiores, os aparelhos e o lava-loiça levam a marca «Mobilar»; a **bancada
(tampo)** é criada no mesmo passo de desfazer sobre os móveis inferiores e pertence-lhes: segue-os quando mudam e
sai com eles. O resultado diz a forma, o comprimento e o triângulo de trabalho.

O resultado de «Mobilar» diz, por compartimento: o programa escolhido e porquê (nome, área, pedido), o que foi
posto, a passagem mais apertada, a área livre, a pontuação com os seus critérios, o que não teve lugar e porquê,
quantos objetos do arquiteto foram mantidos, quantas alternativas diferentes existiam, e os compartimentos cuja
função ainda não tem programa.

### Alternativas a escolher (0.681)

Cada compartimento mobilado é dito com **os seus arranjos possíveis** (até 6, o melhor primeiro; `options` no
resultado do comando): onde fica cada peça — «parede de cima / de baixo / da esquerda / da direita» da planta, ou
«no meio do compartimento» —, o que cada um deixa de fora e a pontuação. Todos passaram pelos mesmos testes: um
arranjo alternativo não é um arranjo pior verificado com menos rigor, nem o compartimento com uma peça do programa
a menos.

- **No comando** (`doc.furnish.rooms`): `alternative` = `keep` (o escolhido antes para o compartimento, senão o
  melhor), `next` / `previous` (o seguinte / o anterior, em roda), `best` (outra vez o primeiro); `choice` = o
  número do arranjo (1 = o melhor).
- **Na aba Automação**: depois de «Mobilar os compartimentos», «Equipar as instalações sanitárias» ou «Equipar as
  cozinhas», aparece por baixo dos botões a linha **Alternativa: [compartimento] ◀ 2 de 3 ▶**. As setas correm a
  mesma automação só nesse compartimento, com o que foi pedido da primeira vez — um passo de desfazer cada uma. O
  resultado lista os arranjos e marca (▸) o que está feito. «Alternativa» é uma entrada escondida das três
  automações (`hidden`): não é um campo, para não ficar esquecida em «seguinte» e mudar os compartimentos a cada
  execução.
- **A escolha fica guardada no compartimento** (parâmetro `MobilarEscolha` do Ambiente: a assinatura do arranjo —
  que peça em que lado), no mesmo passo de desfazer. Correr outra vez **mantém o arranjo escolhido**, mesmo com
  outro «Preferir» ou sem móveis superiores; «Tirar o mobiliário automático» apaga a escolha. Se o compartimento
  mudar e o arranjo escolhido deixar de existir, é feito o melhor.
- **Cozinhas**: as alternativas são outras bancadas igualmente completas — noutra parede, à volta de outro canto,
  em linha em vez de em L —, pela ordem do mérito de cada uma. Duas bancadas com o lava-loiça, a placa e o
  frigorífico nas mesmas paredes e pela mesma ordem contam como uma só (não são alternativas dois arranjos que só
  diferem num módulo de 10 cm).

### Trancar uma peça (0.682)

«Esta fica onde está; arruma o resto à volta.» A peça leva a marca `MobilarTrancada` (em `ArqSynth_Parametros`,
ao lado de «Mobilar») e passa a ser tratada como as que o arquiteto pôs à mão: nunca é movida nem tirada, conta
como obstáculo com o seu espaço de uso, e a necessidade do programa que satisfaz não é posta outra vez.

- **Na aba Automação**, de duas maneiras: o botão do **cadeado** no fim da linha «Alternativa» (aparece depois de
  mobilar) tranca as peças selecionadas no desenho — ou destranca-as, se todas já estiverem trancadas; e as
  automações **«Trancar as peças selecionadas»** e **«Destrancar as peças selecionadas»** (AutoFurnishing). As
  duas vias correm a mesma automação pelo motor: um passo de desfazer, uma linha no histórico.
- **Depois de trancar**, as setas ◀ ▶ percorrem só os arranjos à volta da peça trancada; entre as setas fica «…»
  até à primeira troca (o número de alternativas já não é o que estava dito). O resultado de «Mobilar» nomeia as
  peças trancadas de cada compartimento.
- **Um conjunto é uma coisa só**: trancar uma mesa de cabeceira mantém a cama e a outra mesa; trancar um móvel,
  o lava-loiça ou o frigorífico de uma cozinha mantém a bancada inteira (com o tampo).
- **Um ambiente selecionado** tranca (ou destranca) todas as peças automáticas dele: «este compartimento está
  bom, não lhe mexas».
- **O arranjo não salta**: com uma peça trancada, correr outra vez mantém o que está de pé à volta dela — a
  escolha guardada no compartimento é reconhecida mesmo dizendo mais (ou menos) peças do que os arranjos de
  agora, e, não havendo escolha guardada, fica o arranjo que lá está se for um dos possíveis.
- **«Tirar o mobiliário automático» deixa as trancadas** e diz quantas. Para as tirar: destrancar primeiro, ou
  apagá-las à mão.
- Uma peça que pôs ou moveu à mão **não precisa de cadeado**: o comando diz isso e não escreve nada.

### Modo conceptual (0.683)

Mobilar **antes de gerar o BIM**, ainda na aba «Concepção», para saber se cada compartimento tem área **e
proporções** para a sua função — o caso do pedido: um quarto com a área pretendida em que a cama e o roupeiro não
cabem com a circulação.

- **O que é lido** (`concept_furnish.read`): cada compartimento interior regularizado é visto como o motor vê um
  ambiente do modelo — o contorno **entre as faces das paredes** (os mesmos retângulos sobre os quais a geração
  faz as paredes), as portas **onde a geração as vai pôr** e a abrir para o lado para que vão abrir (regra ou
  escolha do arquiteto), as janelas onde as regras (ou o arquiteto) as têm, com o peitoril do tipo. Um teste
  compara este compartimento com o ambiente do BIM gerado a partir dele: contorno, porta, janela e dobradiças
  coincidem.
- **O programa de equipamento** é o da função do compartimento (o uso que a tipologia lhe dá ou que o arquiteto
  escolheu), o mesmo do modo BIM: quarto de casal ou individual pelo nome e pela área, sala com mesa de jantar
  se a casa não tiver sala de jantar, etc.
- **O motor é o mesmo** (`core/furnish`): restrições rígidas primeiro, pontuação depois. Não há um segundo
  algoritmo «simplificado»; simplificado é o desenho.
- **O que fica guardado** (`Space.furnish`, gravado com o projeto): contornos esquemáticos das peças e dos seus
  espaços de uso, em metros a partir do canto do compartimento; o que não teve lugar e porquê; a passagem mais
  apertada; e a **assinatura** do compartimento para que o estudo foi feito (contorno, portas, janelas, função,
  perfil, objetivo).
- **Em dia ou desatualizado**: mover a planta inteira mantém o estudo (as medidas são relativas ao compartimento);
  redimensionar o compartimento, mexer na porta, na janela ou numa parede vizinha deixa-o **desatualizado** — é
  desenhado a tracejado cinzento, sem espaços de uso, as propriedades dizem-no e a validação tem uma informação.
  Nunca é mostrado como verdadeiro o que deixou de o ser. «Mobilar o estudo» outra vez refaz só o que mudou.
- **No quadro**: as peças são contornos claros por baixo do nome do compartimento, os espaços de uso uma mancha
  leve; o que está pendurado na parede (móveis superiores) vai a tracejado. Com o rato parado sobre uma peça,
  aparece o nome; de perto (70 px por metro) o nome vai escrito dentro dela. «Mais ▸ Mostrar o mobiliário do
  estudo» esconde e mostra.
- **Quando não cabe**: o compartimento fica com o contorno de aviso, a mensagem diz quais, as propriedades dizem
  o que não teve lugar, e a validação ganha um **aviso** (categoria função) com a proposta por palavras — ver as
  dimensões, a posição da porta ou da janela. **Nenhuma parede, vão ou limite é alterado**; o aviso não impede
  «Gerar BIM».
- **Do estudo para o BIM** (`concept.furnish.to_bim`, «Mais ▸ Mobilar no BIM os compartimentos gerados»): os
  ambientes gerados são mobilados pelo comando do modo BIM, que **lê o ambiente do modelo** (faces reais das
  paredes, portas e janelas como ficaram) e **verifica tudo outra vez** com essas dimensões. Como o motor é o
  mesmo e é determinístico, o resultado é o do estudo quando o modelo é o que a Concepção gerou (testado na casa
  T3: as peças reais ficam onde o estudo as desenhou); onde o modelo já foi alterado e o resultado difere, é
  dito, e **vale o modelo**.

## 10. Valores — recomendações a confirmar

Nenhum destes valores é apresentado como exigência legal. Estão em `docs/VALORES-A-CONFIRMAR.md` (§17) e são
ajustáveis por ficheiro.

## 11. Fases e estado

| Fase | Conteúdo | Estado |
|---|---|---|
| 1 | Fundação geométrica: objetos inteligentes, envelopes, compartimento, aberturas, colisões | **Testada (0.677)** |
| 2 | Circulação: área percorrível, alcance, larguras, manobra | **Testada (0.677)** |
| 3 | Habitação: quartos; salas de estar; salas de jantar; escritórios | **Testada** — quartos (casal, individual) e escritório com secretária (0.677); salas de estar, de jantar e de estar e jantar (0.678). Limites no §12 |
| 4 | Sanitários e cozinhas (AutoSanitary, AutoKitchen) | **Testada** — instalações sanitárias (0.679); cozinhas em linha, em L e com o frigorífico noutra parede (0.680). Limites no §12 |
| 5 | Otimização: alternativas por objetivo, objetos bloqueados | **Testada** — retrocesso, pontuação explicada e 3 objetivos (0.677); alternativas mostradas e escolhidas na janela (0.681); peças trancadas, com o resto arrumado à volta (0.682). Limitações no §12 |
| — | Integração com a Concepção: modo conceptual (estudo antes do BIM, aviso de função que não cabe, passagem para o BIM com nova verificação) | **Testada (0.683)** — 19 testes de geometria e de projeto, 2 do quadro, janela real (5 verificações, 3 capturas). Limitações no §12 |
| 6 | Tipologias especializadas (escolas, escritórios, clínicas, comércio, igrejas, auditórios, armazéns) | Planeada |
| 7 | Paisagismo (AutoLandscape) — precisa de dados botânicos verificados; nenhum é inventado | Planeada |
| 8 | Estacionamento (AutoParking) | Planeada |
| 9 | Documentação: plantas mobiladas, mapas, anotação | Planeada |
| 10 | Fluxos e IA opcional (a IA só escolhe parâmetros; as posições são do motor local) | Planeada |

## 12. Limitações conhecidas

Na 0.683.0:

- **Têm programa: quartos, salas de estar, salas de jantar, salas de estar e jantar, escritórios, instalações
  sanitárias e cozinhas.** Refeitórios (sala de refeições com mais de 30 m²) e as outras funções são ditas no
  resultado («função ainda sem programa») e não são mobiladas. O utilizador pode descrever um programa num
  ficheiro (§6).
- **Cozinhas**: três formas — em linha, em L, em linha com o frigorífico noutra parede. **Não há cozinha em U,
  em duas linhas paralelas, com ilha ou península.** Os aparelhos são os do programa, de medida fixa: placa
  elétrica de 60 cm (não a de gás), forno por baixo da placa (não em coluna), exaustor de 60 cm, máquina de lavar
  loiça, frigorífico de 60 × 65 × 185 cm; não há micro-ondas, máquina de lavar roupa, coluna de despensa nem
  frigorífico encastrado. É preciso **1,70 m seguidos de parede livre** e lugar para o frigorífico; sem isso não há
  bancada, e é dito. O programa **não sabe onde estão as prumadas, a chaminé nem a conduta do exaustor**, nem a
  altura do teto (os móveis superiores acabam a 2,17 m). Não verifica se a torneira deixa abrir a janela. Um móvel
  inferior posto ou movido à mão conta como a bancada inteira do arquiteto: o programa não completa uma cozinha
  começada à mão. Uma **cozinha com sala** («sala e cozinha») recebe só a bancada e a mesa — sem sofá. A bancada
  (tampo) não se escolhe: é a do programa, com 2 cm de saliência. Uma cozinha demora 0,1 a 0,4 s.
- **Instalações sanitárias**: as louças são as do programa, de medida fixa — uma banheira (1,70 × 0,75 m), uma
  base de duche (0,80 × 0,80 m), um lavatório (0,60 × 0,45 m), um lava-mãos (0,45 × 0,32 m); não há bases de
  duche retangulares, banheiras menores, lavatórios duplos nem móveis de lavatório. Com as folgas propostas (70 cm
  à frente), a casa de banho mínima corrente de 1,70 × 2,10 m leva base de duche e não banheira. **Num lavabo de
  1,00 m de largura com a porta a abrir para dentro o lava-mãos não cabe** — é dito. O programa **não sabe onde
  está a prumada** nem a casa de banho do piso de baixo: junta as louças numa parede, não as alinha com as de
  outro piso. A base de duche conta como obstáculo à passagem (não se atravessa). **Não é uma verificação de
  acessibilidade**: o perfil «Cadeira de rodas» pede as larguras e o círculo de manobra, não as barras, as alturas
  nem a zona de transferência — isso continua no Verificador.
- Mudar o campo «Banho» (banheira ↔ duche) pode arrumar de novo as outras louças automáticas à volta; as que
  moveu ou pôs à mão ficam.
- **Sala de estar**: o sofá fica sempre encostado a uma parede (não é posto no meio da sala a dividir zonas) e o
  móvel de TV precisa de **parede em frente ao sofá** entre 1,80 m e 4,50 m — sem ela não é posto, e é dito. Não
  há sofás de canto na biblioteca. A poltrona só é experimentada nos dois topos da mesa de centro.
- **Mesa de jantar**: retangular, de 4 ou 6 lugares, paralela ou perpendicular ao lado maior da sala; não há
  aparador nem mesas redondas ou extensíveis. **Na sala de estar e jantar o programa não sabe qual é a porta da
  cozinha**: a mesa vai para o maior espaço livre, não para junto dela.
- **Uma sala de estar e jantar demora 1 a 2 s** a mobilar (um quarto, 0,1 a 0,3 s).
- **Alternativas (0.681)**: são ditas por palavras (em que parede fica cada peça), **não há miniaturas nem
  pré-visualização lado a lado** — vê-se cada uma fazendo-a (um clique, um Ctrl+Z para voltar). São no máximo 6
  por compartimento e diferem pelo lado em que as peças principais ficam; um compartimento pequeno pode ter só
  uma. As setas trocam um compartimento de cada vez. A escolha é guardada pela assinatura do arranjo: se mexer nas
  paredes, nas portas ou puser uma peça à mão, o arranjo escolhido pode deixar de existir e é feito o melhor, sem
  aviso próprio (o resultado diz «alternativa 1»). Trocar de objetivo («Preferir») só dá outra solução nos
  compartimentos onde ainda não escolheu.
- **Uma peça recomendada não faz encolher uma do programa**: se a secretária só coubesse com um roupeiro menor,
  fica o roupeiro maior e a secretária é dita como sem lugar. (Experimentado ao contrário: dava roupeiros de 80 cm
  sem necessidade.)
- **Paredes curvas**: nada é encostado a uma parede curva (os lados com menos de 30 cm não contam como lado); o
  resto do compartimento é mobilado e nada atravessa a curva.
- **Objetos que o programa não conhece** (importados, de outras famílias) contam pelo contorno em planta (envolvente
  convexa) e pela altura; não têm zona de uso. Um objeto em L fica com o canto interior dado como ocupado.
- **O que está acima de 1,90 m do chão** não conta como obstáculo. Desde a 0.680 os móveis superiores e o exaustor
  são lidos com a altura a que começam: não colidem com o que está por baixo, mas contam à frente de uma janela.
- **Porta de duas folhas**: o varrimento é o das duas folhas iguais; folhas desiguais não são lidas. **Porta sem
  lado de abertura legível**: tratada como abrindo para dentro pelos dois lados, e assinalada.
- **Peças trancadas (0.682)**: **não há sinal no desenho** de que uma peça está trancada — sabe-se pelo resultado
  de «Mobilar» (que as nomeia) e pelo botão do cadeado, que destranca o que está selecionado e trancado. O
  cadeado é só do AutoFurnishing: **não impede mover ou apagar a peça à mão**. Numa cozinha tranca-se a bancada
  toda, não é possível fixar só o lava-loiça e deixar o resto mudar de parede. Uma peça trancada que deixe de
  funcionar (porque mudou uma porta, por exemplo) **não é corrigida**: «Verificar circulação e colisões»
  assinala-a. Uma peça trancada copiada para outro compartimento fica lá como obstáculo, sem satisfazer o
  programa desse compartimento.
- **A marca do AutoFurnishing** vai no conjunto de propriedades do objeto (`ArqSynth_Parametros`, «Mobilar»);
  copiar um objeto automático para outro compartimento copia a marca — nesse outro compartimento passa a ser do
  arquiteto (a marca diz o compartimento de origem).
- **Modo conceptual (0.683)**:
  - Só os compartimentos **interiores e regularizados** (retângulos). Os esboços (bolhas, formas livres) e os
    espaços exteriores não são mobilados — é dito quantos ficaram por regularizar.
  - Guarda **só o melhor arranjo**: na Concepção não há alternativas ◀ ▶, nem cadeado, nem peças postas à mão.
    As peças esquemáticas **não são objetos** — não se selecionam nem se arrastam no quadro.
  - O botão «Mobilar o estudo» usa o perfil «Uma pessoa (0,60 m)» e o objetivo «Equilíbrio»; para outros, a
    automação «Mobilar o estudo prévio (Concepção)» da aba Automação. Quarto de casal ou individual: pelo nome
    e pela área (não há campo na Concepção).
  - O estudo **não se refaz sozinho**: depois de mexer no compartimento, na porta ou na janela fica
    desatualizado até pedir «Mobilar o estudo» outra vez (a casa T3 demora cerca de 2 s).
  - Quando não cabe, o programa **diz o quê e porquê, mas não calcula quanto falta** (não propõe «mais 40 cm de
    largura») nem experimenta sozinho outra posição da porta.
  - Um lado **sem parede** (limite «virtual»: sala aberta para a cozinha) é tratado como parede: podem ficar
    peças de costas para ele e a passagem entre os dois espaços não é guardada. No modo BIM é igual.
  - **Para o BIM não vão as peças do estudo uma a uma**: os ambientes gerados são mobilados de novo pelo mesmo
    motor. A alternativa que depois escolher no BIM não volta para o estudo.
  - Circulações, garagens, lavandarias e as outras funções sem programa não têm estudo (ditas no resultado). Os
    programas próprios de cada tipologia (sala de aula, consultório…) são a fase 6.
- **Perfis de circulação**: três de origem; não há ainda editor na janela (mudam-se por ficheiro ou pedindo).
- **Edifícios grandes**: não há ainda barra de progresso por compartimento
  (a da automação é por passo).
- Os valores ergonómicos são **propostas por confirmar** (`docs/VALORES-A-CONFIRMAR.md` §17). O programa não declara
  conformidade regulamentar, de acessibilidade ou outra: o perfil «Cadeira de rodas» só pede mais largura e um
  círculo de manobra — não substitui a verificação das normas de acessibilidade.
