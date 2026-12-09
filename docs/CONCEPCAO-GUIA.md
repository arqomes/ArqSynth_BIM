# Concepção — Guia e passos de teste (0.665)

**O arquiteto concebe. O ArqSynth desenvolve. O arquiteto valida.**

A «Concepção» é a aba onde se desenha o estudo prévio com compartimentos, zonas e relações; o programa regulariza o
esboço e gera paredes, portas, janelas, ambientes, a laje de piso, os pavimentos e os eixos BIM verdadeiros, que se
editam com as ferramentas de sempre. Tudo funciona sem Internet e sem IA.

**Novo na 0.665: a porta abre sozinha para o lado certo** — ver o
[Teste 11](#teste-11--a-porta-abre-sozinha-para-o-lado-certo-0665).
**Na 0.664: portas e janelas onde as quiser, e várias paredes de uma vez** — ver o
[Teste 10](#teste-10--portas-e-janelas-onde-as-quiser-e-várias-paredes-de-uma-vez-0664).
**Na 0.663: a laje de piso e os pavimentos** — ver o [Teste 9](#teste-9--laje-de-piso-e-pavimentos-0663).
**Na 0.662: as janelas** — ver o [Teste 8](#teste-8--janelas-0662).

## Onde está cada coisa

- **Ícone «Concepção»** na barra de ícones da esquerda (dois balões ligados e um retângulo, entre «Ambientes» e
  «Tabelas»). Um clique abre a aba «Concepção»; outro clique fecha-a.
- **Coluna da esquerda:** tipologia, pavimento, os botões **Livre** e **Dimensionado**, a lista dos compartimentos
  (biblioteca e programa) e as **Zonas**.
- **Ao centro:** a tela de desenho, em planta.
- **Coluna da direita:** as propriedades do que está escolhido, a **Validação** e os **Elementos gerados**.
- **Barra por cima da tela:** Selecionar, Compartimento, Forma livre, Relação, Porta, Janela, Terreno ·
  Regularizar, Validar, Gerar BIM · Ver no 3D · Mais.
- **Rodapé:** quantos compartimentos, as áreas, os erros e avisos, e a geração.

Na tela: a roda do rato aproxima; o botão do meio (ou Alt + arrastar) desloca; **F** enquadra tudo; **Esc** ou o
botão direito voltam a «Selecionar»; **Ctrl+Z** desfaz; **Delete** apaga o que está escolhido. Depois de
regularizar: as **portas** e as **janelas** arrastam-se ao longo das paredes; **Shift + clique** escolhe várias
paredes; a porta escolhida tem **duas setas** ao lado, para a inverter.

## Teste 1 — A casa de exemplo, do esboço ao 3D (5 minutos)

1. Abra o programa (**ArqSynth BIM - Windows.bat**, ou **ArqSynth BIM.bat**) e comece um projeto novo (**Ctrl+N**).
2. Na barra de ícones da esquerda, clique no ícone **Concepção**. Abre-se a aba «Concepção», com a tela vazia.
3. Na barra por cima da tela, clique em **Mais** (à direita) e depois em **Exemplo: casa T3**. Aparecem 12
   compartimentos em esboço (bolhas e formas tortas, a tracejado), com as zonas por trás e as relações em linhas.
   O rodapé diz «12 compartimento(s)» e «12 por regularizar».
4. Clique em **Regularizar**. Os compartimentos passam a retângulos alinhados, com as fronteiras partilhadas. Cada
   um mostra a sua área útil e a pretendida (por exemplo «24,4 / 25,0 m²»). O rodapé passa a «0 erro(s)».
5. Na coluna da direita, na lista **Validação**, clique numa linha: a tela mostra o compartimento de que ela fala.
6. Clique em **Gerar BIM**. Um balão diz «BIM gerado (geração n.º 1): 17 parede(s), 11 porta(s), 8 janela(s), 11
   ambiente(s), 1 laje(s) e 11 pavimento(s) novos». Na tela, as paredes aparecem com a sua espessura, e as portas e
   as janelas no sítio.
7. Clique em **Ver no 3D**: está lá a casa, com paredes, portas, janelas, ambientes, a laje e os pavimentos
   verdadeiros. No Navegador há 14 eixos.
8. Clique numa parede no 3D: é uma parede normal do programa, com o seu tipo e a sua altura nas Propriedades, e
   edita-se com as ferramentas de sempre. (No ficheiro IFC leva também o grupo de propriedades
   «ArqSynth_Concepcao», que diz de que compartimentos veio.)
9. Carregue em **Ctrl+Z** uma vez: a geração inteira desaparece. **Ctrl+Y**: volta.
10. Clique outra vez no ícone **Concepção** para voltar à tela.

## Teste 2 — Desenhar à mão

1. Projeto novo (**Ctrl+N**) e ícone **Concepção**.
2. Na lista da esquerda, **arraste** «Sala de estar» para a tela e largue: fica um retângulo de 25 m², escolhido, já
   na «Zona social».
3. Clique em «Cozinha» na lista (sem arrastar) e depois clique na tela, à direita da sala: fica a cozinha. O
   compartimento continua «na mão»: carregue em **Esc** para o largar.
4. Clique em **Compartimento** na barra e arraste um retângulo na tela: é um compartimento sem modelo. Escreva-lhe
   um nome na coluna da direita, em **Nome**, e Enter.
5. Clique em **Selecionar**. Arraste a cozinha para junto da sala: os lados apanham os da sala (aparece a linha de
   alinhamento). Com **Ctrl** carregado não apanham.
6. Com a cozinha escolhida, arraste uma das pegas (os quadradinhos): o compartimento estica e a área muda logo.
7. Clique em **Relação**, depois na sala e depois na cozinha: fica uma relação de **Acesso** (um «A» na linha).
   Na barra, ao lado, pode escolher outro tipo antes de clicar: Adjacência, Proximidade, Afastamento, Circulação,
   Dependência, Relação vertical (esta última fica registada, mas ainda não é verificada: só há um piso).
8. Clique em **Relação**, clique na sala e depois **fora** de todos os compartimentos: é a entrada da casa (uma
   porta para o exterior).
9. Na coluna da direita, com a sala escolhida, mude a **Área pretendida** para `30` e Enter: a etiqueta da sala na
   tela passa a comparar com 30 m².
10. Clique em **Regularizar** e depois em **Gerar BIM**.

## Teste 3 — Modo livre (balões) e forma livre

1. Projeto novo, ícone **Concepção**. Na coluna da esquerda clique em **Livre**.
2. Clique em «Quarto duplo» na lista e depois na tela, duas vezes em sítios diferentes; **Esc**. Ficam dois balões.
3. Clique em **Forma livre** e desenhe à mão uma forma fechada (volte perto do ponto onde começou): fica um
   compartimento com essa forma.
4. Clique em **Regularizar**: os três passam a retângulos com a área que tinham (ou a pretendida).
5. **Ctrl+Z**: voltam as formas desenhadas — o esboço nunca se perde.

## Teste 4 — Zonas

1. No exemplo T3 (Teste 1, passos 1 a 3), olhe para **Zonas**, em baixo na coluna da esquerda.
2. Clique em «Zona privada» e depois em **Escolher os compartimentos da zona**: ficam escolhidos os cinco.
3. Arraste um deles: movem-se os cinco juntos, e as relações entre eles vão atrás. **Ctrl+Z** repõe.
4. Clique num compartimento na tela, depois numa zona da lista e em **Atribuir**: o compartimento muda de zona (e
   de cor).
5. **Nova zona** cria outra (social, serviço… ou com o nome que escrever); **Cor…** muda-lhe a cor; duplo clique no
   nome muda o nome; **Apagar** tira a zona e deixa os compartimentos.

## Teste 5 — Bloquear, espaço aberto e portas

1. No exemplo T3 já regularizado, clique na «Suite» e, na coluna da direita, ponha o visto em **Bloqueado**.
2. Arraste o «I.S. da suite» de modo a ficar um pouco por cima da suite (uns 20 cm) e clique em **Regularizar**: a
   suite não sai do sítio nem muda de medidas; é o outro que se afasta. (Uma sobreposição grande demais não é
   resolvida à força: aparece como erro na Validação.)
3. Clique na linha entre a «Sala de estar» e a «Sala de jantar» (uma fronteira): na coluna da direita, em
   **Fronteira ▸ Tipo**, estão **Automático**, **Parede** e **Espaço aberto (sem parede)**. No exemplo esta já é
   espaço aberto: ao gerar, entre as duas não há parede — fica uma separação de ambientes, e cada sala continua a
   ter o seu ambiente. Mude para **Parede** e gere de novo: aparece a parede.
4. Clique numa relação de Acesso (o «A»): na coluna da direita pode mudar a **Largura**, a **Posição** da porta ao
   longo da fronteira e se é **Porta** ou **Vão aberto**. (Desde a 0.664 a porta também se arrasta na tela: ver o
   Teste 10.)

## Teste 6 — Mexer no modelo e gerar de novo (nada se perde)

1. Faça o Teste 1 até ao passo 7 (casa gerada, vista 3D).
2. No 3D, escolha uma parede interior e mude-lhe o tipo nas Propriedades (por exemplo para alvenaria de 20).
3. Clique no ícone **Concepção**. Na coluna da direita, em **Elementos gerados**, essa parede aparece como
   **alterado à mão** e o compartimento tem um lápis na tela.
4. Clique em **Gerar BIM**: o balão diz «O modelo já está de acordo com a Concepção: nada a gerar.» A parede
   continua com o tipo que lhe deu.
5. Na tela, escolha a «Garagem» e arraste a pega do meio do lado esquerdo cerca de meio metro para fora da casa.
   Clique em **Gerar BIM**: a parede exterior desse lado vai para o sítio novo **sem ser refeita** (é a mesma
   parede, com o que tinha), e as que nela tocam acompanham. O balão diz quantos elementos foram atualizados.
6. No 3D, mova uma parede interior de lado com a ferramenta Mover. Volte à Concepção e clique em **Mais ▸
   Atualizar a partir do BIM**: os dois compartimentos dessa parede acompanham-na na tela, e as áreas mudam.
7. Em **Elementos gerados**, escolha uma linha e experimente **Bloquear** (a Concepção deixa de lhe tocar),
   **Independente** (fica no modelo, fora da Concepção), **Associar** (volta ao normal) e **Desligar**.
8. Apague um compartimento na tela (**Delete**) e clique em **Gerar BIM**: o programa pergunta antes de tirar do
   modelo as paredes, portas e ambientes dele. Responda **Não**: o modelo fica exatamente como estava.

## Teste 7 — Gravar e abrir

1. Com a casa gerada, grave (**Ctrl+S**), feche o projeto e abra-o de novo.
2. Clique no ícone **Concepção**: os compartimentos, zonas, relações e a lista dos elementos gerados estão lá.
3. Clique em **Gerar BIM**: «nada a gerar» — não aparece nenhuma parede repetida.

## Teste 8 — Janelas (0.662)

**As janelas geradas são um ponto de partida de desenho. Não comprovam iluminação natural, ventilação, conforto nem
o cumprimento de regulamentos.**

1. Projeto novo (**Ctrl+N**), ícone **Concepção**, **Mais ▸ Exemplo: casa T3**, **Regularizar**.
2. Antes de gerar, olhe para a tela: nas paredes de fora da sala, da cozinha, da sala de jantar, dos quartos e da
   suite já estão desenhadas as janelas previstas (um retângulo estreito com uma linha ao meio, a cor de destaque).
   A garagem, as instalações sanitárias, a lavandaria e a circulação não têm: não pedem luz natural.
3. Clique num espaço vazio da tela (nada escolhido). Na coluna da direita, em **Perfil de geração**, estão os
   campos das janelas: **Janela** (o tipo), **Área de vão pretendida (% da área)** — 10 —, **Janela ao canto, no
   mínimo (m)** — 0,40 —, **Entre janelas e portas, no mínimo (m)** — 0,40 —, e **Janelas viradas a**. Por baixo, a
   nota de que as janelas não comprovam nada.
4. Clique em **Gerar BIM**: o balão conta «8 janela(s)». Clique em **Ver no 3D**: a sala tem 2 janelas a sul, a
   suite 2 a poente, a cozinha e a sala de jantar 1 a sul cada, e cada quarto 1 a norte. São janelas normais do
   programa: clique numa e veja o tipo e o peitoril (1,00 m) nas Propriedades.
5. Volte à Concepção (ícone **Concepção**). Clique no «Quarto 02». Na coluna da direita, por baixo de
   **Bloqueado**: o visto **Luz natural (gera janelas)**, **Tipo de janela**, **N.º de janelas** e **Janelas
   viradas a**; no fim, «Janelas previstas: 1 — 1,44 m² de vão (12 % da área útil)…».
6. Em **Tipo de janela** escolha **Janela 150×120 (peitoril 1,00)**: a janela do quarto fica mais larga na tela e a
   linha de baixo passa a «1 — 1,80 m² de vão (15 % da área útil)». Clique em **Gerar BIM**: o balão diz «1
   elemento(s) atualizado(s)» — é **a mesma janela**, com o tipo trocado no lugar.
7. Em **N.º de janelas** escolha **2**: na fachada deste quarto não cabem duas janelas com os afastamentos, e o
   programa não as aperta — na lista **Validação** aparece o aviso «Quarto 02: cabem 1 janela(s) das 2
   pretendidas.» Volte a pôr **Automático**.
8. Clique na «Suite» e em **Janelas viradas a** escolha **Norte**: uma das janelas passa para a parede norte na
   tela; a outra fica a poente (a norte só cabe uma). **Gerar BIM**: a que mudou de parede é trocada por uma nova
   nessa parede; a outra é acertada no lugar.
9. Clique na «Sala de estar» e em **N.º de janelas** escolha **1**: fica uma só janela, a meio do troço livre.
   **Gerar BIM**: o programa pergunta antes de tirar uma janela do modelo; responda **Sim**.
10. Clique em **Ver no 3D** e mova à mão a janela da cozinha uns 30 cm ao longo da parede (ferramenta Mover). Volte
    à Concepção: em **Elementos gerados** essa janela aparece como **alterado à mão**. **Gerar BIM**: «nada a
    gerar» — fica onde a pôs.
11. Clique no «Quarto 01» e tire o visto **Luz natural (gera janelas)**: a janela dele desaparece da tela. **Gerar
    BIM**: o programa pergunta; **Sim** tira-a do modelo. Faça o mesmo na «Cozinha»: a janela dela, que foi movida
    à mão no passo 10, **não é tirada** — fica no modelo, e a Validação diz que é uma janela gerada que já não
    corresponde a nada na Concepção.
12. Clique na «I.S. comum» (não tem parede para fora) e ponha-lhe o visto **Luz natural**: a Validação diz «I.S.
    comum: pede luz natural e não tem nenhuma parede para o exterior — fica sem janelas.» Tire o visto.
13. Clique num espaço vazio da tela e, no **Perfil de geração**, em **Janela**, escolha **Não gerar janelas**:
    ficam sem janelas os compartimentos que não têm um tipo de janela próprio (o «Quarto 02», que tem o seu desde
    o passo 6, mantém a dele). **Gerar BIM** pergunta e tira as outras; a da cozinha, mexida à mão, fica.
    **Ctrl+Z** repõe.

## Teste 9 — Laje de piso e pavimentos (0.663)

**A laje gerada é um elemento para continuar o projeto, com a espessura do tipo escolhido: não é um dimensionamento
estrutural.**

1. Projeto novo (**Ctrl+N**), ícone **Concepção**, **Mais ▸ Exemplo: casa T3**, **Regularizar**.
2. Clique num espaço vazio da tela (nada escolhido). Na coluna da direita, em **Perfil de geração**, por baixo dos
   campos das janelas: **Laje de piso** — «Laje de concreto 15 cm» — e **Pavimento** — «Pelo uso do
   compartimento». Por baixo, a nota de que a laje não é um dimensionamento estrutural.
3. Clique na «Cozinha». Na coluna da direita, no fim dos campos, **Pavimento** está em «O do perfil de geração», e
   a última linha diz «Pavimento previsto: Cerâmico — 14,73 m²». Clique na «Sala de estar»: «Madeira — 24,42 m²»;
   na «Garagem»: «Betão afagado — 23,59 m²»; no «Pátio exterior» não aparece nenhum (um espaço exterior só tem o
   pavimento que lhe der).
4. Clique em **Gerar BIM**: o balão diz «… 11 ambiente(s), 1 laje(s) e 11 pavimento(s) novos». Em **Elementos
   gerados** (coluna da direita, em baixo) aparecem «laje de piso — 11 compartimento(s)» e um «pavimento» por
   compartimento.
5. Clique em **Ver no 3D**. A laje está debaixo da casa toda, até à face de fora das paredes exteriores (a faixa
   cinzenta de 15 cm por baixo delas); por cima, dentro de cada compartimento, o pavimento vai de parede a parede.
   Clique num pavimento: nas Propriedades é um **Piso** normal do programa, com o **Acabamento**.
6. Volte à Concepção (ícone **Concepção**). Clique na «Sala de estar» e em **Pavimento** escolha **Pedra**: a
   última linha passa a «Pavimento previsto: Pedra — 24,42 m²». **Gerar BIM**: «1 elemento(s) atualizado(s)» — é
   **o mesmo pavimento**, com o acabamento trocado.
7. Clique na «Garagem» e em **Pavimento** escolha **Sem pavimento**. **Gerar BIM**: o programa pergunta antes de
   tirar 1 pavimento do modelo; responda **Sim** («1 removido(s)»).
8. Clique no «Pátio exterior» e em **Pavimento** escolha **Pedra** («Pavimento previsto: Pedra — 14,21 m²»).
   **Gerar BIM**: «1 pavimento(s) novos». A laje fica como estava: debaixo de um espaço exterior nunca há laje.
9. Clique num espaço vazio da tela e, em **Laje de piso**, escolha **Laje de concreto 12 cm**. **Gerar BIM**: «1
   elemento(s) atualizado(s)» — a mesma laje, mais fina, com o topo no mesmo sítio (0,00).
10. **Ver no 3D**, clique no pavimento da cozinha e, nas Propriedades, em **Acabamento** escolha **Vinílico**.
    Volte à Concepção: em **Elementos gerados** esse pavimento aparece como **alterado à mão**. **Gerar BIM**:
    «nada a gerar» — fica como o deixou.
11. **Ver no 3D**, clique na laje (a faixa por baixo das paredes de fora) e carregue em **Delete**. Volte à
    Concepção: a **Validação** diz «Planta: laje de piso gerado(a) e depois apagado(a) no modelo — não é feito(a)
    de novo sem ordem sua.» **Gerar BIM**: «nada a gerar» — a laje não volta sozinha. **Ctrl+Z**: a laje volta.
12. Clique num espaço vazio da tela e, no perfil, escolha **Não gerar laje** em **Laje de piso** e **Não gerar
    pavimentos** em **Pavimento**. **Gerar BIM** pergunta antes de tirar 1 laje e 8 pavimentos; **Sim**. Ficam
    3 pavimentos: os da sala de estar e do pátio (têm um acabamento seu, dos passos 6 e 8) e o da cozinha (mexido à
    mão no passo 10). **Ctrl+Z** repõe.

## Teste 10 — Portas e janelas onde as quiser, e várias paredes de uma vez (0.664)

**O que puser à mão fica onde o pôs.** O programa só o desvia o que a construção obriga: 5 cm da face da parede
que chega ao canto e 10 cm de outra porta ou janela. As distâncias do Perfil de geração (40 cm) valem só para as
janelas que o programa põe sozinho.

1. Projeto novo (**Ctrl+N**), ícone **Concepção**, **Mais ▸ Exemplo: casa T3**, **Regularizar**. Na tela ficam as
   paredes com as portas (um arco) e as janelas (um retângulo estreito) previstas.
2. **Arrastar uma porta.** Ponha o rato em cima da porta entre a «Circulação» e o «Quarto 01» (o cursor passa a
   uma mão). Carregue no botão esquerdo, arraste para a direita ao longo da parede e largue. Enquanto arrasta, a
   porta anda em saltos de 5 cm e aparecem dois números: as distâncias aos dois cantos da parede. Com **Ctrl**
   carregado não há saltos. Na coluna da direita fica a **Relação** «Circulação ↔ Quarto 01», com a **Posição**
   em percentagem.
3. **Ferramenta Porta.** Na barra por cima da tela clique em **Porta**. Passe o rato pela parede entre a «Suite» e
   a «I.S. comum»: a porta aparece em pré-visualização. Clique: fica a porta (e a relação de Acesso «Suite ↔ I.S.
   comum» na coluna da direita). Clique agora na parede de baixo da «Garagem» (uma parede exterior): fica uma porta
   para o exterior («Garagem ↔ Exterior»). Carregue em **Esc** para largar a ferramenta.
4. **A entrada muda de parede.** Arraste a porta da garagem que acabou de pôr para a parede da esquerda da
   garagem (leve o rato até lá, um pouco para fora da casa) e largue: a porta passa para essa parede.
5. **Apagar uma porta.** Clique na porta entre a «Suite» e a «I.S. comum» e carregue em **Delete**: a porta
   desaparece (com a relação).
6. **Arrastar uma janela.** Ponha o rato em cima da janela do «Quarto 01» (parede de cima), arraste-a meio metro
   para a esquerda e largue. Na coluna da direita: **Janela** — «Quarto 01 — janela 1», «Virada a: Norte», «Posta
   à mão: fica onde a pôs.»
7. **A janela muda de parede.** A «Suite» tem duas janelas na parede da esquerda. Arraste a de baixo até à parede
   de cima da suite e largue: passa para essa parede; a outra fica exatamente onde estava.
8. **Ferramenta Janela.** Clique em **Janela** na barra e depois na parede de baixo da «Garagem», a cerca de metro
   e meio do canto esquerdo: fica uma janela (a garagem, que não pedia luz natural, passa a pedir). Clique numa
   parede entre dois quartos: nada acontece e o rodapé diz «Aí não cabe uma janela: clique em cima de uma parede
   exterior de um compartimento.» Carregue em **Esc**.
9. **Apagar uma janela.** Clique na janela da garagem e carregue em **Delete**: desaparece (era a única: a
   garagem deixa de pedir luz natural).
10. **Voltar às regras.** Clique na janela do «Quarto 01» e, na coluna da direita, em **Repor as janelas
    automáticas**: a janela volta para o meio da parede e passa a dizer «Posição automática (pelas regras do
    perfil).»
11. **Uma parede.** Clique na parede entre o «Quarto 01» e o «Quarto 02». Na coluna da direita: **Fronteira** —
    «Quarto 01 | Quarto 02», os botões **Todas**, **Exteriores** e **Interiores**, o **Tipo** e o **Tipo de
    parede**.
12. **Todas as interiores com um tipo.** Clique em **Interiores**: ficam todas realçadas e o título passa a «20
    paredes escolhidas — 54,20 m no total» (**Exteriores**: 15; **Todas**: 35). Em **Tipo de parede** escolha
    **Parede alvenaria 20 cm**: as paredes interiores ficam todas mais grossas na tela, e as portas ficam.
    Carregue em **Ctrl+Z** uma só vez: voltam todas ao que eram.
13. **Algumas paredes.** Clique num espaço vazio da tela. Clique numa parede; com **Shift** carregado clique
    noutra: o título diz «2 paredes escolhidas». Shift + clique numa já escolhida tira-a. Com uma parede
    escolhida, **Ctrl+A** escolhe todas. Também pode arrastar um retângulo por cima de um canto da casa (sem
    apanhar um compartimento inteiro): ficam escolhidas as paredes que o retângulo cruza.
14. **Gerar.** Clique num espaço vazio da tela e em **Gerar BIM**: «… 17 parede(s), 12 porta(s), 8 janela(s)…».
    Clique em **Ver no 3D**: as portas e as janelas estão onde as pôs. Volte à Concepção (ícone **Concepção**).
15. **Gerar de novo não destrói.** Arraste a janela do «Quarto 02» uns 40 cm para a direita e clique em **Gerar
    BIM**: «0 … novos; 1 elemento(s) atualizado(s), 0 removido(s)» — é **a mesma janela**, mudada de sítio. Clique
    outra vez em **Gerar BIM**: «O modelo já está de acordo com a Concepção: nada a gerar.»

**Se o Windows bloquear ao gerar.** Na primeira vez que se gera depois de abrir o programa, o Windows (Smart App
Control) pode recusar uma biblioteca de geometria. O programa tenta de novo sozinho durante uns segundos; se
mesmo assim aparecer o aviso «O Windows (Smart App Control) bloqueou uma biblioteca de geometria do programa», o
projeto fica exatamente como estava: clique outra vez em **Gerar BIM**. Não é preciso mudar nada no Windows.

## Teste 11 — A porta abre sozinha para o lado certo (0.665)

**Não é preciso dizer para onde a porta abre.** Em habitação abre para dentro do compartimento que serve, com a
folha encostada à parede mais próxima. Pode sempre invertê-la com um clique.

1. Projeto novo (**Ctrl+N**), ícone **Concepção**, **Mais ▸ Exemplo: casa T3**, **Regularizar**. Repare nas
   portas: as dos quartos e das casas de banho abrem para dentro deles (a folha e o arco ficam do lado do quarto,
   não do corredor); a porta de entrada, na parede de baixo da «Sala de estar», abre para dentro da sala.
2. **Ver para onde abre.** Clique na porta entre a «Circulação» e o «Quarto 01». Na coluna da direita, na
   **Relação**, lê-se «Abre para: Quarto 01.» e «Automático: para dentro do compartimento que serve, com a folha
   encostada à parede mais próxima.» Por baixo, **Inverter:** com os botões **Lado**, **Dobradiça** e
   **Automático** (este apagado, porque a porta já é automática). Na tela, ao lado da porta (do lado do
   corredor), aparecem **duas setas pequenas** dentro de círculos.
3. **A folha acompanha.** Arraste a porta para a direita, até perto do canto do quarto, e largue: a folha passa a
   encostar à parede da direita do quarto (vê-se a mudar enquanto arrasta). Arraste-a para a esquerda, até perto
   do outro canto: a folha passa para a parede da esquerda.
4. **Inverter o lado.** Clique na seta **mais afastada** da parede (a que atravessa a parede). A porta passa a
   abrir para o corredor. Na coluna: «Abre para: Circulação.» e «Virada à mão: fica como a deixou. «Automático»
   devolve-a às regras.» As duas setas passam para o lado do quarto.
5. **Inverter a dobradiça.** Clique na seta **mais perto** da parede (a que está ao comprido da parede): a
   dobradiça passa para a outra ombreira. (Os botões **Lado** e **Dobradiça** da coluna fazem o mesmo.)
6. **Voltar ao automático.** Na coluna da direita clique em **Automático**: a porta volta a abrir para dentro do
   «Quarto 01», com a folha encostada à parede mais próxima.
7. **Edifício público.** Clique num espaço vazio da tela. Na coluna da direita fica o **Perfil de geração**. Na
   linha **Portas abrem** escolha **Saídas para fora (edifício público)**. A porta de entrada da «Sala de estar»
   passa a abrir para fora da casa, e a da «Cozinha» para o «Pátio exterior» também. As outras ficam como estavam.
8. **Lotação.** Clique dentro do «Quarto 01». Na coluna da direita apareceu a linha **Lotação (pessoas)**. Escreva
   **80** e carregue em **Enter**: a porta do quarto passa a abrir para o corredor (o sentido da saída). Para
   voltar à habitação: apague o 80 e carregue em **Enter**; clique num espaço vazio da tela e, em **Portas abrem**,
   escolha **Pela tipologia**. A porta de entrada volta a abrir para dentro.
9. **Gerar.** Clique num espaço vazio da tela e em **Gerar BIM**; depois em **Ver no 3D** (ou abra a planta do
   piso): as portas abrem para o mesmo lado que na tela da Concepção. Volte à Concepção (ícone **Concepção**).
10. **Virar não destrói.** Clique na porta do «Quarto 02», clique na seta mais afastada da parede e depois em
    **Gerar BIM**: «… 1 elemento(s) atualizado(s), 0 removido(s)» — é **a mesma porta**, virada. Clique outra vez
    em **Gerar BIM**: «O modelo já está de acordo com a Concepção: nada a gerar.»

**Projetos gerados com a versão anterior.** As portas tinham ficado todas a abrir para o mesmo lado. Abra o
projeto, vá à Concepção e clique em **Gerar BIM**: as portas que não abrem como as regras mandam são viradas (as
mesmas portas, nada é apagado). Uma porta que tenha virado à mão no modelo 3D fica como a deixou.

## O que esta versão ainda não faz
- Um só piso de cada vez, organização ortogonal (retângulos); tetos falsos, coberturas e revestimentos fazem-se
  depois, com as ferramentas habituais.
- **Laje e pavimentos:** **não há dimensionamento estrutural** — a laje tem a espessura do tipo; a laje só se gera
  com a planta toda («Gerar só a seleção» não lhe toca); debaixo das portas (a soleira, na espessura da parede) não
  há pavimento; os acabamentos são os 5 do programa (Cerâmico, Madeira, Pedra, Vinílico, Betão afagado); a escolha
  «pelo uso» e a laje de 15 cm são **valores a confirmar**; uma laje ou um pavimento mudados à mão ficam como estão
  e não voltam para a Concepção.
- **Abertura das portas (0.665):** a regra é um ponto de partida de projeto e **não comprova a segurança contra
  incêndio nem as acessibilidades**; as 50 pessoas da lotação e a ordem dos usos são **valores a confirmar**; só
  há portas de uma folha de batente (uma porta de duas folhas ou de correr não tem lado para virar); a regra do
  edifício público escolhe-se no Perfil de geração (as tipologias além da habitação ainda não têm biblioteca);
  o programa não vê os móveis nem as janelas ao escolher a parede a que a folha encosta.
- **Portas e janelas à mão (0.664):** as portas não se desviam das janelas (são as janelas que cedem à porta);
  todas as janelas de um compartimento são do mesmo tipo (o tipo escolhe-se no compartimento); uma janela movida
  no modelo 3D fica «alterado à mão» e é respeitada, mas não volta para a tela da Concepção.
- **Janelas:** o peitoril e as medidas são os do tipo de janela; o visto «Luz natural» ou a ferramenta **Janela**
  é que as pedem (não há regra de ventilação); **não comprovam iluminação nem regulamentos**. O
  Verificador do programa analisa-as depois, como a quaisquer janelas: com um regulamento ativo pode dizer, por
  exemplo, que a área de vidro de um quarto é pouca (a Concepção conta o vão inteiro, 10 % da área útil; o
  regulamento conta o vidro). Suba a **Área de vão pretendida** no perfil, ou escolha uma janela maior.
- Espaços exteriores (pátio, varanda) ficam na Concepção e na validação; só geram um pavimento, e só se lhe
  escolher um acabamento.
- As outras tipologias (escolas, saúde, comércio…) ainda não têm biblioteca: só habitação unifamiliar e a
  tipologia que o utilizador fizer.
- «Atualizar a partir do BIM» lê paredes movidas de lado, tipos de parede, portas deslocadas e nomes; uma parede
  rodada, só encurtada, ou uma porta mudada para outra parede ficam como «alterado à mão» e o programa diz quais.
- As áreas da biblioteca são **valores recomendados para um primeiro esboço, não valores legais**.
- Depois de gerar, o Verificador do programa analisa o modelo como sempre: com o regulamento ativo pode assinalar,
  por exemplo, a largura útil das portas de 80 cm. O tipo de porta escolhe-se no **Perfil de geração** (coluna da
  direita, sem nada escolhido na tela).
