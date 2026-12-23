# ArqSynth Automation Engine — AutoCoordination

Coordenação do projeto: saber o que depende de quê, dizer o que ficou desatualizado depois de uma alteração, atualizar o
que é seguro e pedir decisão no resto. Módulo do motor de automação (`docs/ARQSYNTH_AUTOMATION_ROADMAP.md`).

Pedido: a conversa partilhada pelo dono (parte «01 — AutoCoordination», 41 secções; os § abaixo são os dela). O dono
escolheu-o a 2026-12-22 como módulo seguinte, a começar pela **lista única do que fica desatualizado**, depois de o
AutoMEP em curso estar gravado.

**Princípio:** alterar uma vez; o que depende da alteração acompanha ou é dito. As decisões ficam com o arquiteto e com
os técnicos.

Estados: **Planeada** · **Em desenvolvimento** · **Implementada** (código feito, sem teste automático) · **Testada**.

---

## 1. As regras que mandam

- Não há um segundo motor. Os eventos são os do documento (`Document.subscribe`), as transações são as que existem (um
  passo de desfazer), os comandos são os do registo único.
- Cada módulo já sabe verificar o que fez. A Coordenação **pergunta-lhe**; não repete nem adivinha a resposta dele.
- «Coordenado» nunca quer dizer calculado, verificado ou aprovado. Um cálculo não é dado por válido por o desenho estar em
  dia.
- O que não foi possível verificar é dito como não verificado, nunca como em dia.
- Nada trancado, posto à mão, aprovado ou emitido é alterado.
- Sem botões sem função, sem dados simulados, sem IA.

## 2. O que já existe

| Pedido | O que existe | Onde |
|---|---|---|
| §4 Identificadores permanentes | GlobalId do IFC; `uid` das folhas, pormenores e vistas 3D | `ifc/`, `model/document.py` |
| §6 Eventos | `Document.subscribe`: o que mudou e o que saiu, uma vez por operação, também ao desfazer | `model/document.py` |
| §8–10 Parede, vãos, compartimentos | As portas e janelas vão com a parede; rebocos, revestimentos, perfis, rodapés, armaduras, bancadas e ambientes são refeitos **no mesmo passo** | `IfcCommand.do` (`follow_*`, `update_spaces`) |
| §16 Cotas associativas | Cada ponta presa ao elemento; o valor calcula-se ao desenhar; cadeado | `model/dimensions.py`, `dim_locks.py` |
| §17 Vistas e folhas | Plantas, cortes, alçados e folhas desenham-se do modelo, não guardam cópia | `model/drawings.py` |
| §18 Quantidades | As tabelas leem o modelo de cada vez | `model/schedules.py` |
| §20 Bloqueio | Cadeado por elemento e cadeados próprios do mobiliário, acabamentos, estrutura e redes | `ui/controls`, comandos `*.lock` |
| §22 Conflitos | Colisões entre disciplinas, mobiliário, conectividade das redes, Verificador | `model/clashes.py`, `doc.*.check` |
| §26 Transações | Um passo de desfazer, tudo ou nada, ensaio sem alterar | `commands.transaction`, `Document.trial` |
| §34 Registo das automações | Um só registo de comandos | `model/commands.py` |

**Falta de raiz:** a lista única, saber que folhas e documentos uma alteração toca, ver as dependências de um elemento, o
impacto antes de mudar, os modos, o histórico das alterações, a comparação de ficheiros externos, o custo de uma alteração.

## 3. Níveis de impacto (§7)

| Nível | Quer dizer | Exemplo |
|---|---|---|
| 0 | Sem efeito | — |
| 1 | Acompanha sozinho | porta na parede movida, área do ambiente, cota presa, planta |
| 2 | Um comando atualiza, sem mexer em decisões | acabamentos, cotas automáticas, lista de pormenores, mapas visuais |
| 3 | Rever: há uma decisão ou um cálculo | mobiliário, estrutura, redes, documento emitido, folha já revista |
| 4 | Conflito | erro de um módulo: colisão, água potável ligada a esgoto, pilar sem apoio |

Um módulo que falhe ou não consiga ler dá **«não verificado»**, fora dos níveis.

## 4. A lista única (passo 1)

Cada linha: módulo, nível, o que está mal, onde (piso, compartimento), elementos, e com que automação se resolve.

| Módulo | Como se sabe | O que o resolve |
|---|---|---|
| Cotas | ponta presa a um elemento que já não existe | tirar ou voltar a prender (decisão) |
| Cotas automáticas | as medidas que o programa faria agora, pedidas da mesma maneira, não são as que lá estão (`model/dims_now.py`; §4-A) | «Atualizar o que é seguro»; «Cotar por fora», «Cotar por dentro» |
| Acabamentos | `doc.finish.check` | «Atualizar os acabamentos» |
| Mobiliário | `doc.furnish.check`: os casos graves, uma linha por compartimento | rever; «Verificar circulação e colisões» |
| Estrutura | `doc.structure.check` | «Gerar a estrutura automática» |
| Instalações automáticas | o que «Atualizar instalações» refaria agora (`mep_update.look`), e o que deixaria para o arquiteto | «Atualizar instalações» |
| Redes | `doc.mep.connectivity`, `doc.mep.state`, `doc.mep.clashes` | «Pré-dimensionar redes», «Verificar conectividade», «Verificar incompatibilidades» |
| Eletricidade | `doc.mep.electric.state` | rever; «Estado da eletricidade» |
| Telecomunicações, climatização, energia solar, gás | o estado de cada uma (`doc.mep.*.state`): casos a rever; sem os dados do projeto, «por verificar» | rever; o «Estado…» de cada uma |
| Pormenores | a lista que o modelo pede agora contra a que está registada | «Gerar a lista de pormenores» |
| Memórias e caderno de encargos | `doc.spec.check` (as medições do caderno incluídas) | gerar de novo; um emitido pede nova emissão |
| Mapas visuais | `visual_schedule.outdated` | «Atualizar mapas»; um emitido pede nova emissão |
| Folhas | uma vista posta na folha já não existe | decisão |

Um módulo sem nada no projeto não aparece. As tabelas e os desenhos leem o modelo: não ficam desatualizados, e isso é dito.

## 4-A. Como ficou o passo 1 (0.738) — **Testada**

| Peça | Onde |
|---|---|
| Níveis, linha da lista, contagens (regras puras) | `core/coordination/levels.py` |
| Textos em português e inglês | `core/coordination/texts.py` |
| Um leitor por módulo, a ordem de atualizar, a lista em palavras | `model/coordination.py` |
| `doc.coord.pending` (só leitura) e `doc.coord.update` (um passo de desfazer, com ensaio) | `model/coordination_commands.py` |
| Cotas automáticas em dia ou não | `model/dims_now.py` |
| Automações «O que está desatualizado» e «Atualizar o que é seguro», grupo «AutoCoordination — Coordenação» | `core/automation/native.py` |

**Cotas automáticas.** O projeto passa a guardar como foram pedidas (referência, vãos, filas, tipo) e que linhas foram feitas.
Compara-se só o que medem, com 2 mm de tolerância: uma linha arrastada, outra escala ou outro texto não as torna
desatualizadas. Uma linha apagada ou mudada à mão é do arquiteto e não volta por «Atualizar o que é seguro»; volta se ele
pedir a cotagem outra vez. As postas com um clique, num só compartimento ou num só lado, também são dele. As de uma versão
anterior à 0.738 que não coincidam com o que o programa faria são ditas «por verificar» até serem refeitas uma vez. Se
refazer perdesse um ajuste dele, não se refaz: passa a «rever».

**Ordem de atualizar:** acabamentos, cotas, lista de pormenores, mapas visuais; cada um é lido outra vez depois do anterior.
Se um falhar, nada muda.

**Não atualiza, e diz porquê:** uma lista de pormenores em que um pormenor revisto ou aprovado foi atingido; um mapa emitido;
um mapa em que atualizar tiraria uma folha onde o arquiteto pôs outros desenhos.

**Por verificar, e dito:** redes a que faltam dados ou ligações para os diâmetros; tubos de outro programa sem pontos de ligação;
cotas automáticas de versões anteriores; um módulo que falhe.

**Edifícios grandes:** de cada tipo dizem-se as primeiras 12 linhas; o resto fica contado numa só, e atualiza-se na mesma.

**Tempo medido** (casa de teste com acabamentos, estrutura, pormenores, memória e mapa de janelas): a lista 5 s, atualizar 14 s.
É a pedido, por isso aceitável; para verificar sozinho (passo 2) é preciso ler só os módulos tocados.

**O que não faz:** o texto aparece na caixa de resultado do painel, que num ecrã baixo mostra poucas linhas de cada vez
(resolvido na 0.740, com o painel); a lista não inclui o Verificador nem a janela de colisões; clicar numa linha ainda não leva ao elemento
(resolvido na 0.740); os pormenores novos ficam na lista por desenhar («Desenhar pormenores»); as memórias e o caderno nunca são gerados
sozinhos; as cotas de alçados e cortes só são verificadas quanto a referências perdidas.

## 4-B. Como ficou o passo 2 (0.740) — **Testada**

Painel «Coordenação», ao fundo da janela (`ui/coordination_panel.py`), com a lista do passo 1. Não calcula nada: pergunta a
`model/coordination_watch.py`, que toma nota de cada alteração e diz o que voltar a ler.

**O que uma alteração toca** (`core/coordination/watch.py`): só fica de fora o que de certeza nada tem a ver com ela. Uma parede
toca em tudo; um móvel não toca na estrutura nem nas cotas; um tubo não toca nos acabamentos; uma folha ou um corte só tocam em cotas,
pormenores, documentos, mapas e folhas. O que o programa não reconhece toca em tudo. Uma prova altera uma casa com quase tudo
gerado e confirma que os módulos deixados de fora dizem o mesmo antes e depois.

**Quando lê:** com o painel à vista e 1 s sem ninguém mexer no rato nem no teclado, um módulo de cada vez. O aviso «mudou e ainda
não foi verificado» aparece logo, antes de ler.

**O que demora não é lido sozinho.** Um módulo que leve mais de 0,4 s fica à espera de dois cliques ou de «Verificar», e as linhas
antigas dele ficam a cinzento. Nunca é dado por em dia. A primeira leitura de um projeto é sempre a pedido.

**Medido** numa casa pequena com quase tudo gerado (312 elementos), depois de mover uma parede: 1,9 s a 2,7 s ao todo, em leituras
curtas, quase todas até 0,4 s. Ficam à espera de um clique as instalações automáticas (1 s) e, com redes de águas e esgotos, também as
«Águas e esgotos» (1 s). «Verificar» tudo: 4,7 s.

**As folhas que mostram o que mudou:** contam-se desde que se abriu o painel ou se carregou em «Contar a partir de agora». A planta
do piso e a tabela dos elementos mudados mostram-no de certeza; cortes, alçados, vistas 3D e pormenores só «podem mostrar». Só
contam alterações de elementos: uma cota ou um texto posto numa vista não conta.

**O que não faz:** a contagem das folhas perde-se ao fechar o projeto; a lista continua sem o Verificador e sem a janela de colisões; o que
«Estado das peças» (0.739) diz faltar — um registo, uma boca de limpeza — ainda não entra na lista; não
há aviso nenhum com o painel fechado, a não ser o das louças afastadas dos tubos, que já existia.

## 5. Os passos

| Passo | Conteúdo | Pedido |
|---|---|---|
| ~~1~~ **Testada (0.738)** | A lista única; «O que está desatualizado» e «Atualizar o que é seguro» (só nível 2, um passo de desfazer) na aba Automação | §3, §7, §22, §28, §29 |
| ~~2~~ **Testada (0.740)** | Painel «Coordenação» (§4-B) | §24, §25, §30 |
| 3 | Dependências do elemento escolhido e impacto antes de mudar (ensaio) | §5, §31, §32 |
| 4 | Modos (automático, assistido, manual) e bloqueio por aspeto (posição, material, tipo…) | §20, §21, §37 |
| 5 | Histórico das alterações e comparação de dois momentos do projeto | §27 |
| 6 | Estrutura: invalidar as verificações cujos pressupostos mudaram (as instalações já o fazem desde a 0.728) | §14, §15 |
| 7 | Ficheiros externos (IFC, DXF/DWG): o que mudou entre versões | §35, §36 |
| 8 | Medições e custo de uma alteração (com o módulo de medições e orçamento) | §18 |
| 9 | Regras configuráveis, sem código dentro | §19, §33 |

## 6. Riscos

| Risco | Como se trata |
|---|---|
| Verificar tudo a cada edição torna o programa lento | Só com o painel à vista, só os módulos tocados, um de cada vez e com o programa parado; o que demora fica à espera de um clique |
| Deixar de verificar um módulo que a alteração tocou | Só fica de fora o que está numa lista fechada; o desconhecido toca em tudo; prova com uma casa completa |
| Dizer «desatualizado» sem ser verdade | Cada módulo responde por si; cotas automáticas comparadas com as referências possíveis (faces, núcleo, eixo) antes de serem dadas por diferentes |
| Duas sessões no mesmo código | Ficheiros próprios; nos partilhados, acrescentos pequenos |
| «Em dia» lido como «aprovado» | Dito em todos os resultados |

## 7. Decisões a confirmar com o dono

| N.º | Decisão | Porquê |
|---|---|---|
| A160 | O mobiliário, a estrutura e as redes nunca são refeitos por «Atualizar o que é seguro» | Mexem em decisões do arquiteto ou do técnico |
| A161 | Uma cota com a referência perdida é dita, não apagada | Pode ter sido posta à mão |
| A162 | Um documento ou mapa emitido pede nova emissão; o emitido fica como está. As memórias e o caderno, mesmo por emitir, só se geram a pedido | §17, §37; têm texto do projetista |
| A163 | Uma cota automática só está desatualizada pelo que mede; a apagada à mão não volta sozinha; a posta com um clique é do arquiteto | Não desfazer o que ele arrumou |
| A164 | Se um pormenor revisto ou aprovado foi atingido, a lista de pormenores não se atualiza sozinha | Atualizá-la tirava-lhe a aprovação |
| A165 | Mobiliário que tapa uma porta ou uma janela conta como conflito, mesmo que sempre lá tenha estado | É o que «Verificar circulação e colisões» já diz |
| A166 | O painel verifica sozinho ao fim de 1 s sem mexer no rato nem no teclado, e só módulos que se leiam em 0,4 s ou menos; os outros esperam por um clique | Não interromper o trabalho |
| A167 | A primeira verificação de um projeto é sempre a pedido | Num edifício grande pode demorar |
| A168 | As folhas que mostram o que mudou contam-se desde que se abre o painel, e não ficam guardadas no projeto | O histórico das alterações é o passo 5 |
