# Concepção — Guia e passos de teste (0.661)

**O arquiteto concebe. O ArqSynth desenvolve. O arquiteto valida.**

A «Concepção» é a aba onde se desenha o estudo prévio com compartimentos, zonas e relações; o programa regulariza o
esboço e gera paredes, portas, ambientes e eixos BIM verdadeiros, que se editam com as ferramentas de sempre. Tudo
funciona sem Internet e sem IA.

## Onde está cada coisa

- **Ícone «Concepção»** na barra de ícones da esquerda (dois balões ligados e um retângulo, entre «Ambientes» e
  «Tabelas»). Um clique abre a aba «Concepção»; outro clique fecha-a.
- **Coluna da esquerda:** tipologia, pavimento, os botões **Livre** e **Dimensionado**, a lista dos compartimentos
  (biblioteca e programa) e as **Zonas**.
- **Ao centro:** a tela de desenho, em planta.
- **Coluna da direita:** as propriedades do que está escolhido, a **Validação** e os **Elementos gerados**.
- **Barra por cima da tela:** Selecionar, Compartimento, Forma livre, Relação, Terreno · Regularizar, Validar,
  Gerar BIM · Ver no 3D · Mais.
- **Rodapé:** quantos compartimentos, as áreas, os erros e avisos, e a geração.

Na tela: a roda do rato aproxima; o botão do meio (ou Alt + arrastar) desloca; **F** enquadra tudo; **Esc** ou o
botão direito voltam a «Selecionar»; **Ctrl+Z** desfaz; **Delete** apaga o que está escolhido.

## Teste 1 — A casa de exemplo, do esboço ao 3D (5 minutos)

1. Abra o programa com **ArqSynth BIM.bat** e comece um projeto novo (**Ctrl+N**).
2. Na barra de ícones da esquerda, clique no ícone **Concepção**. Abre-se a aba «Concepção», com a tela vazia.
3. Na barra por cima da tela, clique em **Mais** (à direita) e depois em **Exemplo: casa T3**. Aparecem 12
   compartimentos em esboço (bolhas e formas tortas, a tracejado), com as zonas por trás e as relações em linhas.
   O rodapé diz «12 compartimento(s)» e «12 por regularizar».
4. Clique em **Regularizar**. Os compartimentos passam a retângulos alinhados, com as fronteiras partilhadas. Cada
   um mostra a sua área útil e a pretendida (por exemplo «24,4 / 25,0 m²»). O rodapé passa a «0 erro(s)».
5. Na coluna da direita, na lista **Validação**, clique numa linha: a tela mostra o compartimento de que ela fala.
6. Clique em **Gerar BIM**. Um balão diz «BIM gerado (geração n.º 1): 17 parede(s), 11 porta(s) e 11 ambiente(s)
   novos». Na tela, as paredes aparecem com a sua espessura e as portas no sítio.
7. Clique em **Ver no 3D**: está lá a casa, com paredes, portas e ambientes verdadeiros. No Navegador há 14 eixos.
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
   longo da fronteira e se é **Porta** ou **Vão aberto**.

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

## O que esta versão ainda não faz

- Um só piso de cada vez, organização ortogonal (retângulos); janelas, pavimentos, lajes e coberturas geram-se
  depois, com as ferramentas habituais.
- Espaços exteriores (pátio, varanda) ficam na Concepção e na validação, mas não geram elementos.
- As outras tipologias (escolas, saúde, comércio…) ainda não têm biblioteca: só habitação unifamiliar e a
  tipologia que o utilizador fizer.
- «Atualizar a partir do BIM» lê paredes movidas de lado, tipos de parede, portas deslocadas e nomes; uma parede
  rodada, só encurtada, ou uma porta mudada para outra parede ficam como «alterado à mão» e o programa diz quais.
- As áreas da biblioteca são **valores recomendados para um primeiro esboço, não valores legais**.
- Depois de gerar, o Verificador do programa analisa o modelo como sempre: com o regulamento ativo pode assinalar,
  por exemplo, a largura útil das portas de 80 cm. O tipo de porta escolhe-se no **Perfil de geração** (coluna da
  direita, sem nada escolhido na tela).
