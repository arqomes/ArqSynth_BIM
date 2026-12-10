# ArqSynth Automation Engine — AutoFinishing

Revestimentos e acabamentos automáticos. Módulo do motor de automação (`docs/ARQSYNTH_AUTOMATION_ROADMAP.md`),
irmão do AutoFurnishing (`docs/ARQSYNTH_AUTOFURNISHING.md`).

**Princípio:** o arquiteto especifica o sistema de acabamento; o ArqSynth calcula, aplica, organiza, quantifica,
documenta e atualiza.

Estados usados neste documento: **Planeada** · **Em desenvolvimento** · **Implementada** (código feito, sem teste
automático) · **Testada** (testes automáticos e janela real). Nada é dado por concluído só porque a interface
existe, nem só porque uma superfície mudou de cor.

---

## 1. O que o pedido exige (resumo das regras que mandam)

- Um módulo **do motor de automação existente** — não um motor paralelo. Reutilizar materiais, paredes,
  pavimentos, tetos, compartimentos, geometria, exportação e o AutoFurnishing; não duplicar.
- Determinístico, local, sem IA. A IA (opcional, fase 8) só traduz um pedido em comandos autorizados.
- Acabamentos **geometricamente corretos, semanticamente identificados, quantificáveis, editáveis,
  documentáveis e associados ao modelo de origem**.
- **Não inventar**: propriedades desconhecidas ficam por definir; consumos sem rendimento do produto ficam
  «indeterminados»; nada é apresentado como garantia de estanqueidade, de desempenho ou de segurança.
- Separar **especificação de projeto**, **recomendação técnica** e **requisito legal confirmado**. Os valores
  deste módulo (alturas, faixas) são predefinições editáveis, não exigências.
- Função desconhecida → não aplicar um sistema especializado; dizer e deixar o arquiteto atribuir a função.
- Reexecução sem duplicar; desfazer e refazer; pré-visualização que não altera o projeto; o que o arquiteto
  tranca ou altera à mão fica.
- Explicar que regra originou cada acabamento.

---

## 2. O que já existe e é reutilizado

Analisado antes de escrever código (0.684). O programa já tem um gerador de revestimentos completo
(0.562–0.572); o AutoFinishing **decide onde e o quê**, e manda fazer com o que existe.

| Necessidade do AutoFinishing | O que já existe | Como é usado |
|---|---|---|
| Elemento de acabamento com semântica IFC | `ifc/tiled_coverings.py`: `IfcCovering` «Revestimento» com `IfcCoveringType`, camadas (`IfcMaterialLayerSet`: cama + peça), `IfcRelCoversBldgElements` (parede) ou `IfcRelCoversSpaces` (pavimento, teto), `Qto_CoveringBaseQuantities` | Cada zona de acabamento é um destes elementos. Nenhum elemento novo |
| Catálogo de acabamentos (peça, espessura, junta, cama, betume) | `core/covering_finishes.py`: 31 acabamentos + «os meus» (`revestimentos.json`) | Os perfis apontam para chaves deste catálogo |
| Materiais com cor, textura, densidade, condutibilidade | `ifc/catalog.py` `MATERIALS`, painel Materiais | Sem alteração |
| Face de uma parede virada para um compartimento, com os vãos descontados | `model/covering_targets.py` `room_walls`, `core/face_region.py` `face_at` / `clip_to_stretch` | O «Surface Recognition Engine» da fase 1 é isto; o AutoFinishing junta-lhe o compartimento e o troço |
| Referência persistente à face (não ao índice da malha) | `remember_face`: ponto e normal no referencial do elemento de origem + `Recorte` (troço e altura) | Usado tal como está: o retângulo de cada zona é um `Recorte` |
| Atualização quando a parede muda ou ganha um vão | `follow_tiled` (chamado pelo motor de edição) | Sem alteração: as zonas seguem a parede ao vivo |
| Paginação (15 aparelhos, origem automática sem tiras estreitas, corte mínimo) | `core/tiling.py` | Sem alteração; a continuidade entre zonas é da fase 4 |
| Quantidades (peças inteiras e cortadas, área a comprar, juntas, cola, betume), desenho de paginação DXF, lista XLSX | `core/covering_quantities.py`, `bim.covering_quantities`, `bim.covering_export` | `doc.finish.quantities` soma por compartimento e por acabamento |
| Função do compartimento | `model/program_rules.room_uses` (a mesma do AutoFurnishing e do Verificador) | Escolhe o perfil |
| Equipamentos do compartimento (o que são, onde estão, altura) | `model/furnish.read_room` (peças do AutoFurnishing **e** postas à mão) | As zonas dependentes de equipamentos |
| Mapa de acabamentos por compartimento | Tabela «Acabamentos» (`Pset_SpaceCoveringRequirements`) e tabela «Revestimentos» | O AutoFinishing preenche o Pset do compartimento; as tabelas já existem |
| Regras por nome de compartimento | `model/covering_rules.py` (0.567: «WC|banho» → pavimento, paredes até altura, rodapé, teto) | Fica como está (ferramenta manual). O AutoFinishing parte da **função** e dos **equipamentos**, e sabe o que fez |
| Rodapé, sanca, friso como perfil corrido | `bim.room_profile`, `wall_sweep` (`core/profiles.py`) | Não usado na 0.684 (o rodapé é uma zona de revestimento, para poder ser interrompido pelos móveis); a ligar na fase 2 completa |
| Tetos falsos e pavimentos simples | `bim.add_ceiling`, `add_flooring` | Não usados na 0.684; tetos falsos na fase 2 completa |
| Registo de comandos, automações, aba Automação, histórico | `model/commands.py`, `core/automation/`, `ui/automation_panel.py` | Os comandos `doc.finish.*` e o grupo «AutoFinishing» |

---

## 3. Arquitetura

```
core/finish/profiles.py      perfis de acabamento (dados simples) e a escolha por função
core/finish/zones.py         motor de zonas: troços de parede + equipamentos + perfil → retângulos com acabamento
model/finish.py              lado do projeto: lê o compartimento, planeia, aplica, marca, compara
model/finish_commands.py     comandos `doc.finish.*` no registo único
core/automation/native.py    automações de origem do grupo AutoFinishing
ui/automation_panel.py       o que a aba Automação diz de cada passo
```

`core/finish` é geometria pura (shapely, sem janela e sem IFC) — testável com números. `model/finish.py` é a
única parte que toca no projeto, e fá-lo pelas funções que já existiam.

### 3.1. Reconhecimento (o que é lido)

De cada compartimento: o contorno útil e o pé-direito; a função; cada **troço** do contorno com a parede e a
face que olha para dentro (com os vãos já descontados na face); os equipamentos com a pegada, a base e o topo.
Uma parede entre dois compartimentos tem uma face para cada um: cada face recebe o acabamento do seu lado.

### 3.2. Motor de zonas

Em cada troço de parede:

1. projetam-se no troço os equipamentos encostados a ele (a menos de 6 cm) — cada um dá um intervalo;
2. em cada intervalo monta-se a «receita» de baixo para cima, pela hierarquia do §3.3;
3. juntam-se os intervalos vizinhos com a mesma faixa — cada faixa é um retângulo (troço × altura);
4. cada retângulo é uma **zona**, com: papel (pavimento, paredes, acima, rodapé, zona de equipamento, teto),
   acabamento, a regra que o originou e o equipamento de que depende.

Na mesma camada as zonas não se sobrepõem (é uma partição da face).

### 3.3. Hierarquia

Do mais forte para o mais fraco (pedido §10). Implementado na 0.684 o que está marcado:

1. Restrições obrigatórias e incompatibilidades técnicas conhecidas — *planeada (não há dados de
   incompatibilidade confirmados)*;
2. **Alterações manuais trancadas — feito**;
3. Especificação particular da superfície — *planeada (editor de zonas, fase 2 completa)*;
4. **Regras de equipamento — feito** (duche, banheira, lavatório, bancada);
5. **Regras do compartimento — feito** (o perfil da função, com as opções do pedido);
6. Regras do piso · 7. Regras da tipologia · 8. Perfil geral do projeto — *planeadas*.

Cada zona guarda a regra de origem; o resultado di-la por palavras.

### 3.4. O que fica escrito no modelo

- Em cada Revestimento feito pelo programa: o parâmetro `Acabar` (compartimento, papel, regra, equipamento de
  origem, perfil, identificação da zona, acabamento) e, se o arquiteto o trancar, `AcabarTrancado`.
- No compartimento: `Acabar` (perfil e opções com que foi acabado) e o `Pset_SpaceCoveringRequirements`
  (pavimento, paredes, teto) que a tabela «Acabamentos» mostra.

### 3.5. Atualização associativa

- **A parede muda, ganha ou perde um vão:** os revestimentos dela são refeitos ao vivo (mecanismo existente).
- **Um equipamento muda de sítio, o perfil muda, o compartimento muda de forma:** o compartimento passa a
  **desatualizado** — dito por «Verificar os acabamentos» — e «Atualizar os acabamentos» refaz **só as zonas que
  mudaram** (as outras ficam o elemento que eram). Não é automático nesta versão (ver §12).

---

## 4. Perfis de acabamento

Um perfil diz: pavimento · paredes (acabamento e até que altura) · acima dessa altura · teto · rodapé · zonas de
equipamento · se reveste por trás dos móveis encostados. Totalmente editável pelas opções do comando; os perfis
de origem (0.684):

### Instalação sanitária residencial (`is_residencial`, função «sanitário»)

| Superfície | Predefinição | Opção |
|---|---|---|
| Pavimento | Porcelânico 60 × 60 | `floor` |
| Paredes | Azulejo 30 × 60 até 2,10 m; pintura acima | `walls`: até uma altura · até ao teto · só nas zonas húmidas; `wall_height` |
| Zona de duche / banheira | O azulejo das paredes do pavimento ao teto, nas paredes a que a base de duche ou a banheira encosta | — |
| Lavatório (só com «só nas zonas húmidas») | Azulejo do pavimento até 1,20 m atrás do lavatório | — |
| Teto | Pintura | `ceiling` |
| Rodapé | Nenhum onde a parede é azulejada desde o pavimento; cerâmico de 8 cm onde é pintada | `skirting` |

### Cozinha residencial (`cozinha_residencial`, função «cozinha»)

| Superfície | Predefinição | Opção |
|---|---|---|
| Pavimento | Porcelânico 60 × 60 | `floor` |
| Paredes gerais | Pintura | `paint` |
| Zona de bancada | Azulejo 10 × 20 desencontrado, do tampo até à base dos móveis superiores; onde não há móvel superior, 60 cm acima do tampo | `splash` |
| Por trás dos móveis e dos eletrodomésticos encostados | Sem acabamento | `behind` |
| Teto | Pintura | `ceiling` |
| Rodapé | Cerâmico de 8 cm, interrompido nos móveis e nos vãos | `skirting` |

Todos os valores são **predefinições de projeto**, não recomendações técnicas confirmadas nem requisitos legais
(`docs/VALORES-A-CONFIRMAR.md` §18). A pintura do catálogo é uma pintura genérica: o programa **não afirma** que é
lavável, resistente à humidade ou ao calor — essas propriedades não estão definidas no material.

### Compartimento corrente — reboco e pintura (`geral`, 0.685)

Para as funções correntes — estar, quarto, copa, refeições, entrada, circulação, escada, arrumos, escritório,
reuniões, atendimento, sala de aula, biblioteca, camarata — e para os compartimentos **sem função indicada**
(«outro» ou nenhuma, dito no resultado). Um reboco com pintura não é um sistema especializado; as funções que pedem
um (lavandaria, garagem, área técnica, saúde, laboratório, alimentar, segurança, exterior) **não recebem o perfil
geral por adivinhação**: são ditas e não acabadas, até o arquiteto lhes dar um perfil seu (0.686).

| Superfície | Predefinição | Opção |
|---|---|---|
| Pavimento | Porcelânico 60 × 60 | `floor` |
| Paredes | Pintura branca sobre o reboco da parede; onde a parede não tem reboco, reboco pintado 2 cm | `above`, `render` |
| Teto | Pintura branca sobre o reboco da laje; onde não tem (betão à vista, ou laje não encontrada), reboco pintado 2 cm | `ceiling`, `render` |
| Rodapé | Cerâmico de 8 cm, interrompido nos vãos e nos móveis encastrados | `skirting` |

**Regra do reboco (todos os perfis, 0.685).** As paredes do catálogo já têm reboco nas suas camadas (alvenaria:
2 cm de cada lado) e as placas de gesso já são o acabamento de base. O programa lê a **camada da parede do lado do
compartimento** (a camada do `IfcMaterialLayerSetUsage` desse lado, pela categoria do material) e, por baixo do
teto, a camada inferior da laje: se for reboco ou gesso, aplica **só a pintura** — o reboco não é medido duas vezes
—; se for betão, bloco, ou não se souber, aplica o acabamento `render` do perfil (reboco pintado). O resultado diz
qual dos dois casos aconteceu, e cada zona guarda a camada que encontrou. O núcleo da parede nunca é alterado.
Os azulejos aplicados diretamente sobre betão ou bloco à vista ainda não recebem reboco de regularização por baixo
(fase 5, camadas).

### 4.3. Perfis do arquiteto — ficheiro JSON (0.686)

Os perfis do programa são um ponto de partida. O arquiteto (ou o atelier) escreve os seus num ficheiro JSON — à
mão, ou pedindo a uma IA que preencha o **formulário** que o programa exporta — e importa-o na aba Automação
(**Mais ▸ Importar**, o mesmo botão das automações: o programa reconhece o ficheiro pelo campo `formato`). Os
perfis ficam guardados na pasta da suite (`<suite>/automacoes/configuracao/perfis_acabamento.json`) e valem para
**todos os projetos**.

- **Formulário**: **Mais ▸ Exportar perfis de acabamento (formulário)** escreve todos os perfis de agora (os do
  programa e os seus) e, em `_valores`, tudo o que um perfil pode nomear — acabamentos (chave e nome), funções,
  peças de equipamento, materiais, aparelhos, modos —, com `_instrucoes` em português. É o que se dá a uma IA:
  ela só precisa de escolher valores dessas listas.
- **Verificação campo a campo**: um campo desconhecido, um acabamento, função, peça ou material que não existe,
  um modo inválido, uma chave repetida ou em falta, um JSON mal escrito — cada erro é dito com o sítio exato
  (`perfis[0] «mau».pavimento: acabamento desconhecido «kryptonite»`, `linha 1, coluna 52`) e **nada do ficheiro
  é aceite** enquanto houver um erro. Nada em falta é adivinhado.
- **Prioridade**: um perfil seu com a mesma `chave` de um do programa substitui-o; um perfil seu que nomeia uma
  função passa a ser o dessa função. Um compartimento já acabado passa ao perfil novo da sua função na execução
  seguinte («Verificar os acabamentos» diz-o desatualizado entretanto).
- **Perfil escolhido para um compartimento**: campo «Perfil» de «Aplicar acabamentos» (ou `profile` no comando):
  esse perfil nos compartimentos escolhidos, mesmo de outra função (por exemplo, uma lavandaria com o perfil de
  instalação sanitária). O compartimento guarda-o; `none` volta ao da função.
- **Acabamentos próprios** no mesmo ficheiro (`acabamentos`): peça, material do catálogo, medidas, aparelho —
  entram no grupo «Os meus revestimentos» com o prefixo `proprio_`; um perfil do ficheiro pode nomeá-los pela
  chave curta.
- **Repor**: **Mais ▸ Repor os perfis de acabamento do programa** tira os seus (pede confirmação).
- Um ficheiro guardado estragado à mão: os seus perfis deixam de valer (valem os do programa) e os erros ficam
  ditos; o programa não adivinha o que se queria.

Campos de um perfil: `chave`, `nome`, `nome_en`, `funcoes` (lista), `pavimento`, `paredes`, `modo_paredes`
(`altura`, `teto`, `zonas_humidas`), `altura_paredes`, `acima`, `teto`, `rodape`, `salpicos`, `reboco`,
`revestir_atras_moveis`, `sem_revestimento_atras` (peças), `zonas` (cada uma: `chave`, `nome`, `pecas`,
`acabamento` — vazio = o das paredes, `salpicos` = o dos salpicos —, `base` `pavimento`/`tampo`, `topo`
`teto`/`altura`/`acima_do_tampo`, `altura`, `lateral`, `modos`). Exemplo comentado:
`docs/exemplos/perfis_acabamento_exemplo.json` (quarto com soalho, lavandaria, garagem).

O formato `arqsynth-automation-config` (configuração da automação) é aceite com as mesmas listas, para um só
ficheiro poder vir a juntar várias configurações.

### 4.4. Remates — pavimento, teto e esquinas (0.687)

Cada revestimento é um sólido com a espessura da peça e da cama. Sem remate, dois acabamentos que se encontram
ocupam o mesmo sítio — o azulejo de uma parede dentro do da outra, o rodapé dentro do pavimento. Desde a 0.687:

- **Pavimento / parede**: os acabamentos das paredes **assentam no pavimento acabado** — o que começava no chão
  começa à cota de cima do pavimento (a sua espessura com a cama); o **rodapé** sobe com ele e mantém a sua
  altura. As alturas pedidas (azulejo até 2,10 m, lavatório até 1,20 m) continuam medidas do chão do
  compartimento.
- **Parede / teto**: os acabamentos das paredes que iam até ao teto **param debaixo do acabamento do teto** (o
  reboco pintado tem 2 cm; a pintura 0,5 mm).
- **Esquinas interiores** (as duas faces olham uma para a outra): **o mais fino encosta ao mais grosso** — o
  reboco pintado encosta ao azulejo, a pintura ao reboco; com a mesma espessura, o seguinte na volta do
  compartimento encosta ao anterior. O corte é feito **só nas alturas em que os dois se encontram**: uma parede
  com azulejo até 2,10 m e pintura por cima, ao lado de uma zona de duche com azulejo até ao teto, fica com o
  canto certo em cada altura (a forma do revestimento leva um degrau).
- **Esquinas exteriores** (um pilar, um nicho, a volta de uma parede): **o mais grosso continua** por cima da
  aresta do mais fino, até à face dele; sem buraco no canto.
- O remate fica **guardado em cada revestimento** (no recorte da face): quando a parede muda e o revestimento a
  acompanha, o remate mantém-se. Fica também na marca do AutoFinishing (`ends`), e as quantidades contam a área
  já sem o que encosta (o rodapé de um quarto fica 4 × 1,3 cm mais curto que o perímetro menos a porta).
- Um compartimento acabado antes da 0.687 aparece **desatualizado** na verificação; «Atualizar os acabamentos»
  refá-lo com os remates.

Não há perfis de remate (cantoneiras, juntas de dilatação, silicone): o encontro é geométrico. A junta
pavimento/parede de material elástico, quando especificada, é uma linha de pormenor, não um elemento.

### 4.5. Paginação contínua (0.688)

Até à 0.687 cada zona era paginada por si («início automático»: sem tiras estreitas nas pontas dela), e duas
zonas vizinhas do mesmo azulejo — a do duche e a do lado, as duas partes de uma parede cortada por uma porta —
tinham as juntas desencontradas. Desde a 0.688:

- **Uma grelha por parede**: todas as zonas de uma parede com o mesmo acabamento partilham a mesma grelha. O
  início é o que melhor serve **a parede inteira** (sem tiras estreitas nos cantos dela), não o de cada zona.
- **Fiadas a partir do pavimento acabado**: a primeira fiada começa inteira em cima do pavimento, em todas as
  paredes do compartimento — as juntas horizontais dão a volta ao compartimento à mesma altura. Uma zona que não
  começa no chão (os salpicos da bancada) começa inteira onde começa (em cima do tampo).
- **Uma grelha por piso para o pavimento**: os pavimentos do mesmo acabamento num piso têm a mesma grelha — as
  juntas continuam de um compartimento para o outro através das portas. A grelha é a que melhor serve o **maior
  compartimento do piso** (o principal): depende só da planta, nunca de quais compartimentos estão acabados —
  acabar ou tirar um compartimento não mexe nos outros.
- O início fica **guardado em cada revestimento** (paginação «a partir de um ponto», com uma junta nele) e na
  marca do AutoFinishing (`datum`, em coordenadas do mundo). A pintura e o reboco (contínuos) não têm grelha.
- Um compartimento acabado antes da 0.688 aparece desatualizado; «Atualizar os acabamentos» refá-lo com a grelha
  contínua.

Não muda: a grelha não continua **de uma parede para a seguinte** na esquina (as juntas verticais de duas paredes
não se correspondem — em obra cada pano começa no seu canto); o arquiteto pode mudar o início de um revestimento
à mão (Propriedades ▸ Paginação), e o AutoFinishing guarda essa mudança (é dele).

### 4.6. Camadas por baixo do acabamento — impermeabilização e outras (0.689)

Um perfil pode dizer o que vai **por baixo** dos seus acabamentos (`Profile.under`, uma lista de `Layer`): o
material (do catálogo), a espessura e onde — o pavimento, as paredes, as paredes acima, o teto, o rodapé, todas
as zonas do equipamento, ou a chave de uma zona do perfil.

- **Instalação sanitária residencial** (predefinição, decisão A19): tela impermeabilizante de 2 mm debaixo do
  pavimento e das paredes da **zona de duche / banheira**. As outras paredes revestidas assentam só na cama.
- A camada é **construída** em cada revestimento, entre a face da parede (ou a laje) e a cama: está no sólido, nas
  camadas de material do `IfcCovering` (é a primeira, a mais perto da face) e na espessura total. Fica num
  parâmetro do revestimento («Camadas»), por isso segue a parede como o resto.
- **Os remates contam-na**: o pavimento acabado sobe a espessura da tela, as paredes assentam em cima dele, e
  numa esquina a zona do duche (tela + cama + azulejo) é a mais grossa.
- **Dita como especificação**: o resultado diz «Impermeabilização (Tela impermeabilizante, 2,0 mm) sob Zona de
  duche e pavimento: <área> m² — especificação do perfil, não garantia de estanqueidade nem de desempenho». As
  quantidades dão a área de cada camada por material; o consumo é o do produto e fica **não conhecido** (nunca
  estimado).
- **Sem as camadas**: a opção `layers: false` de `doc.finish.rooms` (guardada no compartimento como as outras).
- **No ficheiro do arquiteto** (§4.3): `"camadas": [{"nome": "Impermeabilização", "material": "tela",
  "espessura": 0.002, "onde": ["pavimento", "duche"]}]`; cada erro dito (material desconhecido, espessura fora de
  0,1 mm–10 cm, «onde» que não é um sítio nem uma zona do perfil). O formulário exportado traz as camadas de cada
  perfil e a lista `_valores.onde`.
- Um compartimento acabado antes da 0.689 aparece desatualizado onde a camada passa a ir; «Atualizar os
  acabamentos» refá-lo.

### 4.7. Plantas de acabamentos e mapa de acabamentos (0.690)

A automação **«Plantas de acabamentos»** (grupo AutoFinishing; comando `doc.finish.plans`) faz, para cada piso
com compartimentos acabados pela automação:

- **A planta de acabamentos numa folha** («Acabamentos — Térreo»): a planta do piso como sai no papel, cada
  compartimento acabado **pintado pela cor do seu pavimento**, a etiqueta de cada um com a área e os seus
  **códigos**, e a **legenda dos pavimentos** ao lado. É uma vista de pormenor própria («Planta de acabamentos —
  Térreo», 1:100), que aparece no painel Projeto e se pode mudar de escala ou de folha como as outras.
- **O mapa de acabamentos noutra folha**: uma linha por código — onde vai, o acabamento, a espessura (peça e
  cama), os compartimentos e a área assente — com a nota de que os acabamentos são recomendações do perfil.

**Os códigos**, como nas plantas de acabamentos portuguesas: **P** pavimento, **Rd** rodapé, **R** paredes (as
zonas do equipamento incluídas), **T** teto, numerados no projeto inteiro (P1, P2…) — o mesmo acabamento tem o mesmo
código em todos os pisos e no mapa. Um acabamento mudado à mão pelo arquiteto entra com o seu código.

Correr outra vez **não duplica** as folhas nem as plantas: põe o retângulo de cada planta em dia (o edifício
cresceu) e, se nada mudou, não gasta um passo de desfazer. Os desenhos são refeitos a partir do modelo sempre que
a folha é desenhada: acabar ou mudar um compartimento aparece na folha sem correr de novo.

O programa não escolhe **que** sistema de impermeabilização se usa (membrana líquida, tela, banda nas esquinas)
nem lhe dá propriedades: põe o material que o perfil nomeia, com a espessura que o perfil diz.

### 4.8. Ficha técnica dos materiais (0.695, pedido §4)

Cada material do projeto tem uma **ficha técnica**, no painel **Materiais ▸ Editar ▸ Ficha técnica** (por baixo
de «Dados»). Todos os campos começam **«Não definida»** e o programa **não preenche nenhum**: nem os materiais do
catálogo trazem valores (pedido: «As propriedades desconhecidas deverão permanecer como não definidas»).

| Campo | O que é |
|---|---|
| Especificação | **Genérico (estudo)** — o material do estudo prévio — ou **Produto comercial** |
| Código, Fabricante, Referência comercial, Descrição técnica | texto livre |
| Unidade de medição | m², m, peça(s), kg, l — a unidade em que o preço é dado |
| Preço unitário | por essa unidade |
| Rendimento + Unidade do rendimento | m² por litro, m² por kg, kg por m², litros por m² |
| Demãos | quantas vezes a área é coberta (tintas) |
| Resistência à humidade, à abrasão, ao escorregamento; Reação ao fogo; Características acústicas | texto livre (a classe tal como o fabricante a escreve) |
| Resistência térmica (m²·K/W) | número |
| Condições de instalação e de manutenção; Documentação técnica | texto livre |
| **Fonte das propriedades** | de onde vêm os valores (ficha do fabricante, ensaio, estimativa do estudo) |

A massa volúmica e a condutibilidade térmica continuam em «Dados», nos conjuntos de propriedades do IFC4
(`Pset_MaterialCommon`, `Pset_MaterialThermal`). A ficha fica no IFC ao lado do material, no conjunto
**`ArqSynth_FichaTecnica`**; um campo não definido não é escrito. Lê-se de volta ao abrir o ficheiro e desfaz-se
como qualquer outra alteração do material.

**O que a ficha muda nas quantidades** («Quantidades dos acabamentos»):

- **Consumo** de uma tinta ou de uma camada (a tela): área × demãos ÷ rendimento (m²/l, m²/kg) ou × rendimento
  (kg/m², l/m²). Sem rendimento: **indeterminado**, como antes.
- **Custo estimado** de cada linha: preço unitário × a quantidade na unidade da ficha — m² a comprar (as peças
  cortadas contam inteiras), m de rodapé, número de peças, ou kg / l consumidos. Falta o preço, a unidade ou a
  quantidade nessa unidade: «custo indeterminado» com o que falta. O total diz quantas linhas ficaram sem custo e
  que **não é um orçamento** (sem quebras, embalagens, mão de obra nem IVA).

**«Verificar os acabamentos»** diz, como informação, cada material dos acabamentos (e das camadas) que **não tem
ficha técnica**.

### 4.9. Substituir materiais (0.696, pedido §2 e §4)

No estudo prévio usa-se um material **genérico** («Tinta branca»); mais tarde escolhe-se o **produto**. Para trocar
um pelo outro: **Materiais ▸ Editar** (com o material genérico escolhido) **▸ Substituir…**, escolher o produto e
onde:

- **Em todo o projeto (e no que se fizer depois)**: todas as camadas dos tipos e dos elementos (paredes, lajes…),
  os revestimentos e as cores das formas passam ao novo; o que se fizer depois com o material antigo (uma parede
  nova do mesmo tipo, um acabamento) já usa o novo.
- **Só nos revestimentos (e nos que se fizerem depois)**: os revestimentos que existem e os que o AutoFinishing
  fizer depois; as paredes e os outros elementos ficam.

Também é uma automação do grupo AutoFinishing, **«Substituir materiais»** (comando `doc.material.replace`, por
chave ou por nome do material), com uma terceira escolha: **nos compartimentos selecionados** (só agora, sem ficar
guardada).

O que depende do material acompanha: as camadas e a cor de cada revestimento, as **quantidades e o custo** (passam
a ler a ficha técnica do novo), a verificação (deixa de pedir a ficha do antigo), a transmissão térmica dos
elementos (pelos dados do novo). Os acabamentos **não** ficam «desatualizados»: o perfil continua o mesmo.

A troca fica guardada no projeto (no edifício, `ArqSynth_Parametros` «MateriaisSubstituidos»). Trocar de volta
esquece-a; uma troca que apontava para o material antigo passa a apontar para o novo. O material antigo **fica no
projeto** (o painel Materiais pode apagá-lo quando nada o usar). Um passo de desfazer; pedido outra vez, nada muda.

### 4.10. Tetos falsos (0.697, pedido §14 AutoCeiling)

Um perfil (ou a automação «Aplicar acabamentos», ou o ficheiro do arquiteto) pode pedir um **teto falso** debaixo da
laje: um **sistema** e a **altura do teto acabado** acima do pavimento.

| Sistema (chave) | Elemento | Material | Espessura |
|---|---|---|---|
| Teto falso contínuo em gesso cartonado (`teto_gesso`) | o «Teto» do programa, contínuo | Placa de gesso | 12,5 mm |
| Teto falso contínuo em gesso cartonado hidrófugo (`teto_hidrofugo`) | o «Teto», contínuo | Gesso cartonado hidrófugo | 12,5 mm |
| Teto falso modular 60 × 60 (`teto_modular_60`) | o «Teto», placas na grelha de 60 cm | Placa de gesso | 15 mm |

Nenhum perfil do programa tem teto falso de origem. Sem altura dita: **2,50 m** (predefinição do projeto, VALORES
§18). Na automação: **Teto falso** (como o perfil diz · sem teto falso · um dos três) e **Altura do teto (m)** (0 = a
do perfil). No ficheiro do arquiteto: `"teto_falso": "teto_gesso", "altura_teto": 2.40`.

O que acontece:

- O teto falso é o **elemento «Teto» que o programa já tem** (`IfcCovering` CEILING, `ifc/coverings.py`), com o
  contorno do compartimento (pilares e courettes de fora), a face inferior à altura pedida, ligado ao compartimento
  (`IfcRelCoversSpaces`) e marcado como feito pela automação. Não há elemento novo.
- As **paredes acabam debaixo dele**: as zonas «até ao teto» e o acabamento de cima das paredes vão até à face
  inferior do teto falso, não até à laje.
- O **acabamento do teto** (a pintura) vai **no teto falso**. É placa: só a pintura, sem reboco.
- O compartimento diz-o em `Pset_SpaceCoveringRequirements` («Teto falso… + Pintura branca»), e o Verificador da
  legislação passa a medir o **pé-direito** pelo teto falso.
- Dito no resultado: o sistema, a altura, a área e o **plenum** (do topo do teto falso à laje). A **suspensão**
  (tirantes, perfis, afastamentos) é a do sistema escolhido: **não é desenhada nem dimensionada** (pedido: «não
  inventar soluções de fixação estrutural»).
- Correr outra vez: nada se repete. Outra altura ou outro sistema: o teto é refeito. «Sem teto falso»: é tirado e as
  paredes voltam a ir até à laje. Trancado: fica, e não se faz outro por cima. «Tirar os acabamentos automáticos»
  tira-o (se não estiver trancado). Ctrl+Z desfaz.

**O que ele encontra é dito, nunca mudado** (o pedido: «assegurar que a criação automática do teto falso não gera
conflitos com os elementos existentes»):

| Situação | O que o programa faz |
|---|---|
| O teto falso não cabe debaixo da laje (a altura + a espessura passam o pé-direito do compartimento) | **Não o faz**; as paredes vão até à laje; dito |
| Já há um teto feito à mão no compartimento | **Não faz outro** por cima; dito |
| Uma viga, uma conduta, um tubo ou um caminho de cabos atravessa o plano do teto falso | Faz o teto; diz o elemento e a cota (baixar o teto, fazer uma sanca ou mudar o elemento) |
| Uma luminária, um difusor, um detetor fica por cima do teto falso | Faz o teto; diz o elemento (descê-lo para o teto) |
| Uma porta ou uma janela tem a padieira acima do teto falso | Faz o teto; diz o vão |
| Uma peça de mobiliário é mais alta do que o teto falso | Faz o teto; diz a peça |

Uma viga ou uma conduta **toda dentro do plenum** (acima do teto falso) não é conflito. «Verificar os
acabamentos» diz os mesmos conflitos como avisos.

**Quantidades:** por sistema e material, a **área** e o **perímetro** (o remate ao longo das paredes e à volta dos
pilares). No modular, também as **placas** (inteiras e cortadas) e a área a comprar (uma placa cortada conta
inteira). No contínuo, as placas não são contadas: o tamanho delas é do produto. Com preço na ficha técnica do
material (§4.8), o custo estimado.

### 4.11. Otimização da paginação (0.698, pedido §18.3–18.4 AutoTileLayout)

Onde começam as peças de um revestimento modular (pavimento, azulejo, rodapé). Até à 0.697 havia só a
**continuidade** (0.688): uma grelha por parede e uma por piso para os pavimentos. Desde a 0.698 o perfil, a
automação («Aplicar acabamentos» ▸ **Paginação**) ou o ficheiro do arquiteto (`"paginacao"`) podem pedir, compartimento
a compartimento:

| Prioridade (chave) | Escolhe |
|---|---|
| Continuidade entre compartimentos (`continuidade`) | a grelha da parede e do piso, como antes (predefinição) |
| Menor desperdício (`desperdicio`) | menos peças a comprar; depois menos cortes; depois os cortes mais largos |
| Menor número de cortes (`cortes`) | menos peças cortadas; depois menos peças a comprar |
| Paginação simétrica (`simetrica`) | o meio da superfície numa junta ou no meio de uma peça, nos dois sentidos — os cortes iguais dos dois lados; dos simétricos, o de cortes mais largos |
| Alinhada com as portas (`porta`) | o eixo de cada porta numa junta ou no meio de uma peça; no pavimento, uma **fiada inteira à soleira** quando cabe; nas paredes, o eixo das portas e das janelas dessa parede |
| Alinhada com o equipamento (`equipamento`) | o eixo do lavatório, da sanita, do bidé, da base de duche, da banheira, do lava-loiça, da placa (no pavimento, pelo lado maior da peça; nas paredes, o equipamento encostado a menos de 0,80 m) |
| Melhor composição visual (`visual`) | sem tiras com menos de um terço de peça; depois simétrica; depois os cortes mais largos; depois menos cortes |

Como escolhe: faz as origens candidatas — de quarto em quarto da repetição do aparelho, centradas (junta ou meio de
peça no meio da superfície) e as das portas e do equipamento — e assenta cada uma (o motor de paginação de
sempre). Mede de cada uma as peças inteiras e cortadas, o corte mais estreito, a área a comprar (cada peça cortada
conta inteira) e a sobra, a simetria e com o que está alinhada. **A restrição obrigatória vem primeiro**: só
entram as que não têm cortes mais estreitos do que o mínimo do acabamento (5 cm nos de origem). Se nenhuma
cumpre — por exemplo réguas de comprimentos variáveis —, fica a melhor que havia e **é dito**. Sem portas (ou
sem equipamento) para alinhar, fica a simétrica, dito.

Nas paredes, as fiadas continuam a começar no pavimento acabado: só se escolhe o início ao longo da parede, e
uma grelha por parede e por acabamento serve todas as suas zonas, como na 0.688. Com outra prioridade que não a
continuidade, cada compartimento tem a sua grelha de pavimento: as juntas já não seguem pela porta para o
compartimento ao lado.

**«Comparar paginações»** (automação e comando `doc.finish.tiling`, só leitura) mostra, para o pavimento de cada
compartimento, as sete lado a lado — peças inteiras e cortadas, o corte mais estreito, a área a comprar e a sobra,
e com o que alinha —, para o arquiteto escolher. Ajustes à mão: o início de cada revestimento continua a poder ser
mudado nas suas propriedades; fica assim enquanto a prioridade e a zona não mudarem (outra prioridade refaz-o).

### 4.12. Alçados interiores (0.699)

Para cada compartimento acabado pela automação, **um alçado de cada parede visto de dentro**: um corte pelo meio do
compartimento a olhar para essa parede, recortado a ela (as paredes laterais, o pavimento e a laje por cima ficam
cortados nas bordas). As paredes têm letras **A, B, C…** à volta do compartimento, a começar pela que dá para sul
(empate: a mais a poente). As paredes em linha (duas paredes seguidas no mesmo alinhamento) formam um só alçado; um
troço com menos de 0,30 m, ou sem parede, não tem alçado.

Em cada alçado:
- o que a automação assentou na parede, pintado pela cor do seu código (as cores das regras gráficas, pela ordem dos
  códigos R e depois Rd), com as juntas das peças como o motor de paginação as desenha;
- a etiqueta de cada código (R paredes, Rd rodapé) num retângulo com chamada — a do rodapé por baixo do pavimento,
  para não tapar o mobiliário;
- as alturas onde os acabamentos mudam, numa cadeia de cotas à direita: do pavimento acabado ao teto acabado;
- as portas e janelas com os sinais de abertura; o mobiliário solto que o corte apanharia ao meio fica de fora (uma
  cama não aparece cortada em dois).

Ficam numa folha do compartimento («Alçados interiores — 1 Quarto», A3, alçados a 1:50) com a **tabela dos seus
acabamentos**: cada código, o acabamento, a espessura e os alçados onde está (o pavimento e o teto: «todo o
compartimento»). As **marcas dos alçados** (a letra na cabeça, a olhar para a parede) aparecem na planta de
acabamentos do piso (§ 0.690). Cada alçado é uma vista de pormenor de tipo próprio, refeita a partir do modelo
cada vez que é desenhada: nada é escrito no IFC. Correr outra vez não duplica as folhas: põe os alçados em dia
(o retângulo de cada um), tira o de uma parede que já não existe e põe na folha o de uma parede nova.

Automação **«Alçados interiores»** (grupo Acabamentos, «Onde»: o piso ativo, o ambiente selecionado ou todos os
pisos) e comando `doc.finish.elevations`.

---

## 5. Comandos

| Comando | O que faz | Estado |
|---|---|---|
| `doc.finish.rooms` | Aplica a cada compartimento o perfil da sua função (hoje: instalações sanitárias e cozinhas). Um passo de desfazer; pedido duas vezes, nada muda. `update`: só os compartimentos já acabados, com o perfil e as opções que cada um guardou. Com `preview`: diz as zonas e as áreas sem criar nada. (0.697) `false_ceiling` (`teto_gesso`, `teto_hidrofugo`, `teto_modular_60`, `none`) e `ceiling_height` (m): o teto falso (§4.10) | **Testada (0.684.0; teto falso 0.697.0)** |
| `doc.finish.elevations` | Os alçados interiores dos compartimentos acabados (estes, os destes pisos, ou todos), numa folha de cada compartimento com a tabela dos seus acabamentos; as marcas na planta de acabamentos (§4.12). Uma vez só desfaz; já em dia: nada | **Testada (0.699.0)** |
| `doc.finish.tiling` | Só leitura: para o pavimento de cada compartimento, onde começar as peças por cada prioridade e o que dá cada uma (§4.11). (0.698) `doc.finish.rooms` aceita `layout` (`continuidade`, `desperdicio`, `cortes`, `simetrica`, `porta`, `equipamento`, `visual`) | **Testada (0.698.0)** |
| `concept.finish` | (0.700) Dá aos compartimentos regularizados do estudo prévio o perfil (`profile`: um, `use` o da função, vazio o que têm ou o da função), o pavimento próprio (`floor`, `profile`) e a parede de destaque (`accent`, `accent_side`). Um passo de desfazer; outra vez, nada muda. Responde com a estimativa (§8) | **Testada (0.700.0)** |
| `concept.finish.survey` | (0.700) Só leitura: a estimativa dos acabamentos do estudo, compartimento a compartimento e no total | **Testada (0.700.0)** |
| `concept.finish.to_bim` | (0.700) Acaba no BIM os ambientes gerados com o que cada compartimento do estudo guardou; áreas do modelo ao lado das estimadas | **Testada (0.700.0)** |
| `concept.finish.clear` | (0.700) Tira os acabamentos escolhidos do estudo (o modelo não é tocado) | **Testada (0.700.0)** |
| `doc.finish.check` | Só leitura: de cada compartimento, se os acabamentos estão em dia, o que mudou, zonas sobrepostas, revestimentos cuja parede desapareceu | **Testada (0.684.0)** |
| `doc.finish.quantities` | Só leitura: por compartimento e por acabamento — área líquida, área bruta, área a comprar, peças inteiras e cortadas, juntas, cola, betume, comprimento de rodapé; (0.695) consumo pelo rendimento e custo estimado pelo preço da ficha técnica, onde a ficha os diz | **Testada (0.684.0; ficha 0.695.0)** |
| `doc.finish.clear` | Tira os acabamentos que o programa fez (ficam os trancados e os alterados à mão) | **Testada (0.684.0)** |
| `doc.finish.lock` | Tranca ou destranca revestimentos automáticos: ficam como estão nas execuções seguintes | **Testada (0.684.0)** |

Automações de origem (aba Automação, grupo **AutoFinishing**): Aplicar acabamentos · Atualizar os acabamentos ·
Verificar os acabamentos · Quantidades dos acabamentos · Tirar os acabamentos automáticos · Trancar /
Destrancar os acabamentos selecionados. Só aparecem categorias com comandos reais.

---

## 6. Quantidades — o que é medido e o que não é

- **Área líquida**: a que fica revestida (vãos descontados geometricamente).
- **Área bruta**: o retângulo da zona sem descontar vãos. O critério contratual de medição (por exemplo, não
  descontar vãos pequenos) **não está configurado** — as duas áreas são dadas para o arquiteto aplicar o seu.
- **Área a comprar**: cada peça cortada conta como uma inteira (do módulo de quantidades existente). Não inclui
  margem de quebras, embalagens nem arredondamento comercial (fase 6).
- **Cola e betume**: estimativa com um valor genérico por m² e por mm (existente desde a 0.570), **não o
  rendimento de um produto**. Por confirmar.
- **Pintura**: só a área. Os litros ficam **indeterminados** enquanto a ficha técnica do material não tiver
  rendimento; desde a 0.695, com rendimento e demãos na ficha, os litros (ou kg) são dados (§4.8).
- **Camadas** (0.689): a área de cada uma por material e espessura (a face revestida). O consumo é o do produto:
  **não conhecido** sem rendimento na ficha, nunca estimado.
- **Custo** (0.695): só onde a ficha do material tem preço unitário e unidade (§4.8); estimativa, não orçamento.
- **Rodapé**: comprimento líquido (interrompido nos vãos e nos móveis).

---

## 7. Fases

| Fase | Conteúdo | Estado |
|---|---|---|
| 1 Fundação | Perfis, reconhecimento de superfícies por compartimento, motor de zonas | **Testada (0.684.0)** no necessário para o caso sanitário + cozinha. Ficha técnica dos materiais com as propriedades do pedido §4, genérico / produto: **testada (0.695.0)**. Substituir um material genérico por um produto: **testada (0.696.0)**. Sistemas multicamada além de cama + peça: planeados |
| 2 Acabamentos interiores | Paredes, pavimentos, tetos, rodapés, desconto de vãos, pré-visualização | **Testada (0.684.0)** nas duas funções; compartimentos correntes (0.685), perfis do arquiteto (0.686), remates das esquinas e do pavimento/teto (0.687). **Tetos falsos (contínuo, hidrófugo, modular) com os conflitos ditos: testados (0.697.0)**. Sancas, zonas rebaixadas, alçapões, editor gráfico de zonas: planeados |
| 3 Integração funcional | AutoFurnishing, zonas húmidas, cozinhas, louças, regras de equipamento | **Testada (0.684.0)**: base de duche, banheira, lavatório, bancada com os móveis superiores. Camadas por baixo (impermeabilização da zona de duche e do pavimento): **testadas (0.689.0)**, como especificação do perfil |
| 4 Paginação | Continuidade entre zonas e entre compartimentos, origem comum, otimização | **Testada (0.688.0)**: uma grelha por parede, fiadas do pavimento acabado, uma grelha de pavimento por piso. **Otimização por prioridade (desperdício, cortes, simetria, portas, equipamento, composição visual), restrição do corte mínimo primeiro, comparação das alternativas: testada (0.698.0)**. Padrões novos (chevron, padrões do utilizador), direção da textura, restrições do fabricante: planeados |
| 5 Expansão construtiva | Fachadas, pavimentos exteriores, escadas, rampas, carpintarias, serralharias | Planeada |
| 6 Quantificação | Mapas, consumos por rendimento, fornecimento, custos, sobras | Quantidades geométricas (0.684); **consumo por rendimento e custo estimado pela ficha técnica: testados (0.695.0)**. Quebras, embalagens, sobras, mapa de quantidades em folha: planeados |
| 7 Documentação | Plantas de acabamentos, alçados interiores, cotagem, anotação, folhas | **Plantas e mapa de acabamentos: testados (0.690.0)** (folha por piso, códigos P/Rd/R/T, legenda, mapa). **Alçados interiores: testados (0.699.0)** (um por parede, A, B, C… a partir da sul, códigos e alturas, folha do compartimento com a tabela, marcas na planta). Cotagem em planta das zonas, alçados de bancadas e móveis: planeados |
| 8 Integração avançada | AutoFluxos, adaptador CAD, exportação BIM verificada, IA opcional, atualização ao vivo | **Modo conceptual (perfis, pavimento e parede de destaque no estudo prévio, quadro, estimativa, passagem para o BIM): testado (0.700.0)**. O resto: planeado |

---

## 8. Modo conceptual (pedido §23)

**Feito na 0.700.** Na aba **Concepção**, antes de gerar o BIM, cada compartimento regularizado pode ter os seus
acabamentos (`Space.finish`, guardado com o projeto):

- **Acabamentos** (Propriedades do compartimento, ou vários compartimentos de uma vez): o perfil — o do
  programa, um do arquiteto, ou «o da função do compartimento». «Mais ▸ Acabamentos do estudo» dá a todos os
  regularizados o da sua função; os que já têm um guardam-no.
- **Pavimento**: o do perfil ou outro do catálogo (com a cor de cada um na lista).
- **Parede de destaque**: um lado do compartimento, dito pelo vento para onde olha (Norte, Nascente…, a partir
  do norte do terreno), e o seu acabamento (papel de parede se só se escolheu o lado). Nessa parede o
  acabamento principal do perfil dá lugar ao do destaque: o de cima do rodapé ou do azulejo, ou o da parede
  toda onde o perfil reveste do chão ao teto. Contam as paredes cuja face olha até 30° desse lado.

**O quadro** mostra o pavimento de cada compartimento na cor do material do seu acabamento, com as juntas das
peças quando são grandes o bastante no ecrã (desencontradas nas réguas e no aparelho corrido, a 45° no
diagonal), e a parede de destaque como uma faixa da sua cor junto à face. «Mais ▸ Mostrar os acabamentos do
estudo» liga e desliga.

**A estimativa** (Propriedades do compartimento; «Mais ▸ Estimativa dos acabamentos», comando
`concept.finish.survey`) usa o mesmo motor de zonas que o BIM, no compartimento como a geração o vai fazer:
entre as faces das paredes, com as portas e as janelas onde vão ficar, o equipamento do estudo de mobiliário
quando há um em dia (sem ele, as zonas do duche ou da bancada ficam por estimar, e diz-se). Os lados abertos
(sem parede) não levam acabamento de parede, como no BIM. Dá o pavimento, as paredes por acabamento sem os
vãos, o rodapé em metros, o teto, o material dominante (o de maior área) e a parede de destaque; e o total do
estudo por acabamento.

**Para o BIM**: o pavimento do estudo (0.663) não é feito num compartimento cujo perfil põe pavimento — o do
perfil é que é assente, nunca dois pavimentos um sobre o outro. Depois de «Gerar BIM», «Mais ▸ Acabar no BIM os
compartimentos gerados» (`concept.finish.to_bim`) corre `doc.finish.rooms` nos ambientes gerados com o que cada
compartimento guardou — perfil, pavimento, parede de destaque (a direção passada para a planta do projeto) —,
sem nada para escolher outra vez, sobre as paredes, portas e janelas reais. O perfil fica guardado no
revestimento como escolhido pelo arquiteto (`options.profile`): as execuções seguintes mantêm-no. A resposta
põe ao lado de cada compartimento a área do modelo e a estimada (pavimento e paredes); onde se afastam mais de
10 % diz-se — vale o modelo. Se o BIM foi gerado antes de se escolherem os acabamentos, o pavimento do estudo
ainda lá está: o compartimento fica por acabar e pede-se «Gerar BIM» outra vez (que o retira).

**Validação** (com as outras da Concepção): perfil que já não existe (aviso); perfil de outra função e parede de
destaque num lado sem parede (informação).

`doc.finish.rooms` aceita também `accent` (acabamento, ou `none`) com `accent_side` (`N`, `E`, `S`, `W` da
planta) ou `accent_dir` (graus), para a parede de destaque diretamente no BIM.

---

## 9. Interoperabilidade

Os acabamentos são `IfcCovering` (FLOORING, CLADDING, CEILING) com tipo, camadas, quantidades base e relação com
a parede ou com o compartimento — não objetos genéricos. O esquema é o IFC4 que o programa já escreve. Falta
verificar a ida e volta noutros programas BIM (fase 8).

---

## 10. Testes

Em `tests/test_finish_core.py` (geometria, com resultados calculados à mão) e `tests/test_finish_doc.py`
(no projeto), e na janela real (`automation_finish_part` em `tests/gui_smoke.py`). O estado de cada um está no
§11.

---

## 11. Estado

**0.684.0 — caso funcional completo de instalação sanitária e cozinha residencial: Testado.**

| O que o pedido §36 pede para o primeiro caso | Onde | Estado |
|---|---|---|
| Reconhecimento do compartimento | `model/finish.read` (função pelo programa de necessidades, contorno, nível, pé-direito, equipamento do AutoFurnishing com o topo do tampo) | Testado |
| Identificação das faces | `covering_targets.room_faces`: cada lado do contorno com a face da parede virada para o compartimento (normal para dentro); lado sem parede dito | Testado |
| Aplicação de materiais | um Revestimento (`IfcCovering` com tipo, material, camadas) por zona, com o acabamento do perfil | Testado |
| Revestimento parcial e integral | até 2,10 m + pintura; até ao teto; só zonas húmidas | Testado |
| Desconto de vãos | geométrico (a face da parede tem os vãos como furos; uma porta do chão aos 2,10 parte a zona em duas) | Testado |
| Integração com equipamentos | base de duche e banheira (até ao teto nas paredes onde encosta), lavatório (zona de 1,20 m, 15 cm para cada lado, no modo «só zonas húmidas»), bancada (do tampo aos móveis superiores ou 0,60 m), nada por trás dos móveis encastrados nem do frigorífico, rodapé interrompido | Testado |
| Atualização associativa | parede ou vão que muda: o revestimento segue sozinho (como os da 0.562); equipamento ou perfil que muda: «desatualizado» na verificação; «Atualizar os acabamentos» refaz só as zonas que mudaram (as outras mantêm o GlobalId) | Testado |
| Quantificação | `doc.finish.quantities`: área assente, bruta, a comprar, peças, cortes, juntas, cola/betume (valor genérico, dito), rodapé em metros; tinta indeterminada; (0.689) área de cada camada por material, consumo não conhecido | Testado |
| Pré-visualização | Ensaiar na aba Automação e `preview` no comando: zonas e áreas sem alterar o projeto | Testado |
| Edição manual | um acabamento mudado à mão fica enquanto a sua zona existir; trancar / destrancar; «Tirar» deixa os dois | Testado |
| Desfazer e refazer | cada execução é um passo; correr duas vezes não cria nada nem gasta um passo | Testado |

**0.700.0 — modo conceptual: Testado.** `tests/test_concept_finish.py` (12), contas feitas à parte do motor: um
quarto do estudo com o perfil geral — pavimento = área entre as faces das paredes, rodapé = perímetro menos a
porta, pintura = perímetro × (do rodapé ao teto acabado) menos a porta e a janela, teto = pavimento; outra vez
nada e sem passo de desfazer; a parede de destaque no lado poente: uma parede, na face poente, a área da
pintura menos exatamente a do papel, a área contada à mão; o lado aberto para o corredor sem rodapé nem
pintura; os ventos dos lados com o norte noutro sítio; o pavimento próprio e o pavimento do estudo que dá
lugar ao do perfil (e volta quando se tiram os acabamentos); recusado o que não existe; validação (perfil de
outra função, perfil que já não existe); guardado no ficheiro e desfeito. No BIM: gerado e acabado sem
escolher nada outra vez — pavimento do modelo a menos de 2 % do estimado, paredes a menos de 5 %, perfil,
pavimento e destaque guardados no revestimento, o papel só na parede poente, um só pavimento; outra vez nada;
com o pavimento do estudo ainda no modelo, recusado até gerar outra vez. Janela real (T3 do exemplo): perfil e
parede de destaque escolhidos nas Propriedades, pavimento de soalho, o quadro e o texto; «Acabamentos do
estudo» nos 9 compartimentos; a estimativa numa janela; «Acabar no BIM» recusado e depois feito, sem nenhum
compartimento longe da estimativa (`700_concepcao_acabamentos.png`, `700_concepcao_acabamentos_todos.png`,
`700_estimativa_acabamentos.png`, `700_acabamentos_no_bim.png`).

**0.699.0 — alçados interiores: Testado.** `tests/test_finish_elevations.py` (7): as paredes da casa de banho com
letras a partir da sul (sul, nascente, norte, poente; a sul vista da ponta nascente), comprimentos 3,00 e 2,40;
alçado C com R1 e R2 etiquetados, o azulejo de 0 a 3,00 (14 mm antes da esquina, onde o da vizinha passa) com a
janela recortada (área), as alturas 2,08 e o resto, as paredes laterais cortadas; uma letra que não existe: nada;
a tabela (P1, R1, R2, T1; R1 nos alçados A–D; P1 «todo o compartimento»); a folha (4 alçados com o nome de cada um
e a tabela), outra vez nada e sem passo de desfazer, as marcas A–D na planta de acabamentos, desfeito tudo; duas
paredes em linha = um alçado; um quarto com rodapé (Rd1 etiquetado, a planta de acabamentos feita com ele); nada
acabado: recusado. Janela real: «Alçados interiores» e «Plantas de acabamentos» no quarto
(`699_alcados_interiores.png`, `699_planta_com_marcas.png`). Corrigido: a planta de acabamentos da 0.690 parava com
um erro quando havia rodapé (código «Rd1»).

**0.698.0 — otimização da paginação: Testado.** Núcleo (`tests/test_tile_layout.py`, pavimento 3,10 × 2,45 com
60 × 60 e junta de 3 mm, contas à mão): simétrica com junta no meio num sentido e meio de peça no outro (cortes de
0,35 e 0,325 dos dois lados; os outros deixavam tiras de 5 e 2,5 cm); menos cortes = 15 inteiras e 15 cortadas
(6 colunas × 5 fiadas); menos desperdício = 30 peças, o mínimo; nenhuma escolha com corte abaixo de 5 cm, e com
um mínimo de 40 cm, impossível, dito; porta: eixo numa junta ou meio de peça e fiada inteira à soleira; sem porta,
simétrica dita; parede: só ao longo, fiadas do pavimento; acabamento contínuo sem escolha. Perfis e ficheiro
(`paginacao`, erro dito). No projeto (casa de banho 3,10 × 2,55): «simétrica» muda o início do pavimento para o meio
do compartimento, guardada (outra vez nada, sem passo), Ctrl+Z repõe; «equipamento» alinha paredes; comparação das
7 sem mudar nada, a da porta alinhada; valor errado recusado. Janela real: «Comparar paginações» e «Aplicar
acabamentos» com «Simétrica» (`698_comparar_paginacoes.png`, `698_pavimento_simetrico.png`).

**0.697.0 — tetos falsos: Testado.** Perfis (sistema e altura, «nenhum», sistema desconhecido ignorado),
ficheiro do arquiteto (`teto_falso`, `altura_teto`, ida e volta, erro dito). No projeto
(`tests/test_false_ceiling.py`, quarto 4,00 × 3,00): o teto à cota pedida, em placa de gesso, 12,00 m², num passo
de desfazer; as paredes acabam debaixo dele; a pintura no teto falso; plenum e suspensão ditos; o compartimento
diz-o; outra vez nada; Ctrl+Z tira tudo. Outra altura refaz; sem altura dita guarda a pedida; «sem teto falso»
tira-o e as paredes voltam à laje. Um que não cabe não é feito. Uma viga que o atravessa e uma luminária por cima
são ditas (nada mexido); uma janela com a padieira acima, a 2,10 m; a viga no plenum, a 2,10 m, não. Um teto feito
à mão: nenhum automático. Modular: placas inteiras + cortadas, área a comprar, perímetro 14,00 m, sem preço o custo
fica indeterminado; trancado fica, «Tirar» tira-o. Valores errados recusados. Janela real: campos «Teto falso» e
«Altura do teto» no painel, o teto a 2,40 m e as paredes até lá, dito, sem repetir, desfeito
(`697_teto_falso_painel.png`, `697_teto_falso_3d.png`).

**0.696.0 — substituir materiais: Testado.** Trocas guardadas (esquecer ao voltar, encadear sem voltas); a tinta
de uma casa de banho trocada por um produto só nos revestimentos (camadas e cor do novo, nenhum com o antigo,
quantidades com os litros e o custo da ficha do novo, a verificação sem pedir a ficha, nada «desatualizado»;
outra vez sem passo; Ctrl+Z repõe); acabamentos feitos depois já com o novo; em todo o projeto (as paredes e uma
parede nova do mesmo tipo com o bloco novo, o antigo sem elementos); só no compartimento selecionado (não
guardada); ensaio e erros (material desconhecido, o mesmo, sem seleção); material renomeado no painel (a cor
encontrada no próprio material); botão do painel e automação. Janela real: botão **Substituir…**, janela
preenchida, revestimentos com o produto, custo, desfazer (`696_substituir_janela.png`,
`696_material_substituido.png`).

**0.695.0 — ficha técnica dos materiais: Testado.** Núcleo (`core/finish/material_sheet.py`): nada definido de
origem (nem nos materiais do catálogo), valores verificados (número, lista, texto longo, campo desconhecido),
escrita e leitura do conjunto de propriedades, consumo pelas quatro unidades de rendimento com as demãos, custo
com o que falta dito. No projeto (`tests/test_material_sheet.py`): sem ficha, nenhum custo e o rendimento dito em
falta; com ficha, os litros da tinta (área × 2 ÷ 10) e o custo da tinta e do azulejo (m² a comprar × preço), o
total; a ficha guardada no IFC escrito e lido, e desfeita; a verificação diz os materiais sem ficha e deixa de dizer
o que a recebeu. Janela real: os campos preenchidos no painel Materiais, as quantidades com litros e custo
(`695_ficha_tecnica.png`, `695_quantidades_com_custo.png`).

**0.690.0 — plantas e mapa de acabamentos: Testado.** No projeto: códigos por sítio (um por acabamento onde
vai, P1 o pavimento), a planta com o compartimento pintado pela cor do pavimento (a área pintada igual à do
compartimento), a legenda e a etiqueta com os códigos, a planta pintada no papel; o mapa pela ordem P, Rd, R, T
com a espessura e a área assente; as duas folhas num passo de desfazer, a planta guardada como vista de pormenor
que ainda pinta depois de recortada, outra vez sem folhas a mais nem passo de desfazer, desfazer tira tudo; sem
nada acabado, dito; janela real com as duas folhas abertas (`690_planta_de_acabamentos.png`,
`690_mapa_de_acabamentos.png`).

**0.689.0 — camadas por baixo do acabamento: Testado.** No projeto: a tela só no pavimento e na zona de duche
de uma casa de banho (não nas outras paredes nem no teto), primeira camada de material do revestimento,
espessura total certa e o topo do pavimento à cota certa; dita no resultado com a área e as quantidades com o
consumo não conhecido; correr outra vez não muda nada, sem as camadas refaz as zonas; camada de um perfil do
arquiteto nas paredes e nas zonas, e cada erro de uma camada mal escrita dito; janela real com a frase no
resultado (`689_camadas_no_resultado.png`).

**0.688.0 — paginação contínua: Testado.** No projeto: as zonas de azulejo da mesma parede com o mesmo
início, peça a peça (as juntas de todas as peças inteiras na mesma grelha, ao décimo de milímetro), as fiadas a
partir do pavimento acabado; os pavimentos de dois compartimentos ligados por uma porta acabados um de cada vez
com a mesma grelha, e o primeiro intocado quando o segundo (o maior) é tirado; janela real com captura da junta
entre a zona do duche e a do lado (`688_paginacao_continua.png`).

**0.687.0 — remates: Testado.** Motor (`zones.corners`, `zones.thickness`): pavimento, teto, esquinas
interiores do mesmo acabamento, azulejo contra reboco por alturas, esquina exterior num compartimento em L; no
projeto: contas exatas de cada área com os remates (diferença menor que 0,02 m²), nenhum revestimento dentro de
outro (caixas de cada sólido), o remate mantido quando o revestimento acompanha a parede; janela real com
captura de perto de uma esquina (`687_remate_esquina.png`).

**0.686.0 — perfis do arquiteto em JSON: Testado.** Importação pelo botão das automações, formulário
exportado e reimportado igual, perfil do arquiteto para quartos (e um já acabado que passa a ele), chave do
programa substituída, acabamento próprio do ficheiro nomeado por um perfil, zonas de um perfil próprio
(lavandaria), cada erro dito com o sítio e nada aceite, ficheiro guardado estragado, perfil escolhido para um
compartimento e de volta ao da função, exemplo da documentação lido; janela real (exportar, importar, aplicar,
repor) com captura `686_perfis_importados.png`.

**0.685.0 — perfil geral (reboco e pintura) para os compartimentos correntes: Testado.** Quarto de alvenaria
(só pintura, reboco da parede dito), paredes de betão (reboco pintado), parede com ETICS por fora (lida a face de
dentro), laje de betão por cima (reboco pintado no teto), função não indicada, função especializada dita e não
acabada, habitação com instalação sanitária, cozinha e sala num só pedido; janela real com captura
`685_acabamentos_quarto.png`.

Testes: `tests/test_finish_core.py` (19, geometria com valores calculados à mão), `tests/test_finish_doc.py`
(24, no projeto: casa de banho 3,00 × 2,40 com porta e janela, cozinha 3,00 × 3,60 mobilada pelo AutoFurnishing,
parede entre dois compartimentos, IFC escrito e lido), janela real `automation_finish_part` (5 verificações, 3
capturas: `684_acabamentos_casa_de_banho.png`, `684_acabamentos_cozinha.png`, `684_acabamentos_resultado.png`).

---

## 12. Limitações conhecidas

Na 0.684.0:

- Na 0.684 só havia perfis para instalações sanitárias e cozinhas; **desde a 0.685** os compartimentos correntes
  e os de função não indicada têm o perfil geral (reboco e pintura). As funções especializadas continuam ditas e
  não acabadas (pedido §8).
- A laje por cima é procurada pela face inferior à cota do teto do compartimento (6 cm de tolerância); uma
  cobertura inclinada ou uma laje desencontrada não são reconhecidas — o teto é dado como «sem reboco». (Desde a
  0.697 um teto falso pedido pelo perfil é sabido: a pintura vai nele.)
- Desde a 0.687 as esquinas e o encontro com o pavimento e o teto têm remate (§4.4). Uma zona que encontra, na
  mesma esquina, duas zonas de espessura diferente é cortada por alturas; a junta entre as peças de duas paredes
  (a última fiada cortada) não é desenhada como peça à parte.
- Desde a 0.688 a paginação é contínua entre as zonas de uma parede e entre os pavimentos de um piso (§4.5); não
  continua de uma parede para a seguinte na esquina, nem do pavimento para a parede. Desde a 0.698 o início pode
  ser escolhido por prioridade (§4.11): por compartimento e por parede, não para o piso inteiro de uma vez; as
  zonas de uma parede partilham a grelha escolhida para a sua primeira zona; uma porta ou um equipamento só se
  alinha quando o seu eixo é paralelo ao aparelho; a comparação é só do pavimento; não há direção de textura nem
  restrições do fabricante; a área a comprar não tem quebras nem embalagens.
- Desde a 0.689 um perfil põe **camadas por baixo** do acabamento (§4.6: a tela da zona de duche e do pavimento
  da instalação sanitária). Não há sistemas completos (bandas nas esquinas, ralo, rodapé da tela a subir a
  parede fora do duche, isolamento acústico com as suas regras): a camada vai só onde vai o revestimento do seu
  sítio. A aplicação automática **não é garantia de estanqueidade**.
- Equipamento ou perfil que muda **não refaz sozinho**: a verificação diz «desatualizado» e «Atualizar os
  acabamentos» refaz. Paredes e vãos seguem ao vivo.
- **Tetos falsos** (0.697): um teto plano à mesma altura em todo o compartimento. **Sancas, zonas rebaixadas,
  alçapões e áreas de manutenção** não são feitos automaticamente — o «Teto» do programa tem sanca e rasgo, à mão
  nas Propriedades. A suspensão não é desenhada nem dimensionada. Os conflitos são procurados nas vigas, condutas,
  tubos, caminhos de cabos, luminárias, difusores, detetores, vãos e mobiliário **do mesmo piso**, pela caixa de
  cada um (uma viga inclinada conta pela caixa toda). O teto falso não entra nas plantas de acabamentos (o código
  T é o da pintura). Na substituição de materiais «só nos revestimentos», o teto falso não conta (em «todo o
  projeto», sim). Pavimentos com desnível, soleiras e remates de vão: não.
- Os perfis do arquiteto valem para **todos os projetos** (pasta da suite); um perfil só deste projeto ainda
  não existe (a escolha por compartimento fica no projeto).
- O formulário diz que valores existem; **não** impede uma IA de propor um acabamento inadequado à função — o
  ficheiro é verificado quanto ao que nomeia, não quanto ao bom senso construtivo.
- O **critério contratual de medição** (descontar ou não vãos pequenos) não está configurado: são dadas a área
  bruta e a líquida.
- **Cola e betume** por um valor genérico; tinta sem rendimento = indeterminada; sem margem de quebras nem
  embalagens.
- **Ficha técnica** (0.695): os valores são os que o arquiteto escreve — o programa não os confirma nem os compara
  com a regulamentação (por exemplo, a classe de escorregamento de uma instalação sanitária). O custo é uma
  estimativa por preço unitário.
- **Substituir materiais** (0.696): em todo o projeto, troca as referências ao material no IFC (camadas,
  constituintes, perfis, associações, cores das formas). Elementos que guardam o material nos seus próprios
  parâmetros e se refazem a partir deles (painéis perfurados, módulos 3D) só o tomam quando forem refeitos — os
  revestimentos são refeitos logo. Os nomes dos conjuntos de camadas antigos (por exemplo «Bloco 15 mm») não são
  renomeados.
- **Modo conceptual** (0.700): as áreas do estudo são uma **estimativa** — o BIM mede outra vez com as paredes
  reais. Só compartimentos retangulares regularizados; as zonas do equipamento só com um estudo de mobiliário
  em dia. Uma parede de destaque por compartimento, num lado do retângulo; o quadro desenha as juntas como
  esquema (sem a origem nem a paginação do BIM). Não há «estilos» de acabamento à parte dos perfis: a
  «paleta» é o perfil com o seu pavimento e a sua parede de destaque.
- **Plantas de acabamentos** (0.690): só nas folhas (papel, PDF, imagem) — na vista de planta do ecrã não há o
  modo «acabamentos». A cor é a do pavimento; as paredes e o teto vão por código. Os
  acabamentos não são escritos nas propriedades do compartimento no IFC (`Pset_SpaceCoveringRequirements`): estão
  em cada revestimento.
- **Alçados interiores** (0.699): só nas folhas, a 1:50 (como as plantas de acabamentos); paredes em arco ou em
  curva não têm alçado (só os lados retos); o corte é pelo meio do compartimento, por isso o que está entre ele e
  a parede oposta não se vê (num compartimento em L, a outra perna pode tapar uma parte); o mobiliário solto que o
  corte apanha fica de fora; só se cotam as alturas (do pavimento acabado ao teto acabado, onde os acabamentos
  mudam), não os comprimentos; os tetos falsos aparecem como estão no modelo, sem código próprio.
- Os acabamentos do perfil são **recomendações configuráveis**, não exigências legais (decisão A16).
