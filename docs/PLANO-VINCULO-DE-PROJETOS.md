# Vínculo de projetos — um projeto grande feito de blocos

Pedido do dono do projeto (2026-12-09): «trabalhar o sistema de vínculo de projetos. nesse momento estou com um
projeto grande que vai ser trabalhado em blocos. a ideia é trabalhar cada bloco separadamente, e depois juntar tudo
no terreno num único ficheiro. gostaria que o vínculo incluísse as folhas também que já são paginadas, tabelas e
outros parâmetros.»

## 1. Como se trabalha

- **Um ficheiro por bloco.** Cada bloco é um projeto normal, desenhado à volta da sua própria origem, com os seus
  pavimentos, as suas folhas e as suas tabelas.
- **Um ficheiro de conjunto.** Tem o terreno (e o que for comum: arranjos exteriores, implantação) e **vínculos**
  para os ficheiros dos blocos. O conjunto não guarda cópias dos blocos: lê os ficheiros deles.
- **O bloco edita-se no ficheiro dele** (pode estar aberto noutra aba do programa). No conjunto vê-se, mede-se,
  agarra-se com os snaps e põe-se no sítio — não se edita.

## 2. Decisões do dono (2026-12-09)

| # | Pergunta | Decisão |
|---|---|---|
| 1 | O vínculo é vivo ou é uma cópia? | **Vivo.** Ao abrir o conjunto, ao voltar a ele ou em «Recarregar», o bloco aparece como está gravado (modelo, folhas, tabelas). |
| 2 | Como se numeram as folhas dos blocos no conjunto? | **Prefixo por bloco**, escolhido pelo utilizador (A, B…): A-01, A-02, B-01… As folhas do conjunto ficam como estão; nada muda nos ficheiros dos blocos. |
| 3 | Onde fica guardada a posição de cada bloco? | **No conjunto.** X, Y, cota e rotação de cada vínculo. O ficheiro do bloco nunca é alterado pelo conjunto; o mesmo bloco pode ser posto duas vezes. |
| 4 | Que outros dados passam para o conjunto? | **Portas, quantitativos de material**, etc., e **ambientes e áreas**. |
| 5 | Vem sempre tudo? | **Não: o utilizador escolhe**, em cada vínculo, o que quer trazer (folhas, tabelas, ambientes e áreas…), com caixas de marcar. |

## 3. Passos

1. ~~**Vincular um bloco e pô-lo no terreno**~~ (0.666.0): Inserir ▸ Vincular ▸ **Vincular um projeto…** e
   **Projetos vinculados…** (nome, prefixo, X, Y, cota, rotação, mostrar, fixar, recarregar, abrir o bloco, mover e
   rodar com o rato). O bloco vê-se no 3D, nas plantas, cortes e alçados do ecrã, e os snaps agarram-lhe os cantos.
2. ~~**As folhas dos blocos no conjunto**~~ (0.667.0): no Navegador ▸ Folhas, um grupo por bloco, com o prefixo
   (A-01…); abrir (só para ver), imprimir e exportar junto com as folhas do conjunto; caixa «Folhas» em cada vínculo.
3. ~~**As tabelas e as áreas dos blocos**~~ (0.668.0): Inserir ▸ Vincular ▸ Tabelas dos blocos — as tabelas do
   conjunto que somam os blocos (portas, janelas, quantidades de material, ambientes e áreas, paredes, lajes…),
   linha a linha com a coluna «Bloco», por tipo ou por bloco; as tabelas já feitas em cada bloco, vistas no
   conjunto; exportar; caixas «Tabelas» e «Ambientes e áreas» em cada vínculo.
4. **Atualização e acabamento**: o que falta da lista do §5.
   - ~~**Os blocos nas folhas do conjunto**~~ (0.669.0): plantas, cortes, alçados e vistas 3D do conjunto — nas
     folhas, em PDF, DXF e imagem — desenham os blocos com as suas camadas, tramas, portas com arco e ambientes;
     cada bloco cortado à altura da planta dele; um edifício esconde o que está atrás; no ecrã da planta, as tramas
     e os arcos das portas dos blocos.
   - ~~**Escolher um bloco com um clique**~~ (0.670.0): com Selecionar, um clique num bloco escolhe-o inteiro (caixa
     tracejada, nome e posição em baixo); duplo clique abre Projetos vinculados nesse bloco.
   - ~~**As tabelas somadas numa folha do conjunto e no painel Tabelas**~~ (0.671.0): «Pôr numa folha…» na janela
     das tabelas dos blocos; a tabela refaz-se quando a folha se desenha; grupo «Conjunto e blocos vinculados» no
     painel Tabelas.
   - ~~**As folhas dos blocos nos conjuntos de folhas a publicar**~~ (0.672.0): uma folha num conjunto no ficheiro
     do bloco entra no conjunto com o mesmo nome no ficheiro do conjunto; um só PDF (ou PNG/SVG).
   - ~~**As folhas dos blocos numa aba**~~ (0.673.0): o duplo clique no Navegador abre a folha de um bloco numa aba
     das vistas («A-01 · …»); Anterior/Seguinte levam a aba; fecha-se sozinha quando o bloco deixa de a trazer.

## 4. Como está feito (para quem programa)

- `model/project_links.py`: `ProjectLink` (nome, caminho, origem, ângulo, prefixo, `brings`, visível, fixo) e a
  memória dos blocos lidos — um `Document` sem ouvintes por ficheiro (`read` num fio de trabalho, `adopt` no fio
  da janela). O carimbo (`stamp_of`) é o tamanho e a hora do `.ifc` e do `.arqsynthbim`: `stale` diz se o bloco
  mudou no disco.
- Os vínculos gravam-se no `.arqsynthbim` do conjunto (`"links"`), com o caminho absoluto e o relativo à pasta do
  conjunto (a pasta do projeto pode mudar de sítio ou de máquina).
- `Viewport._show_links`: os elementos de cada bloco entram nos mesmos lotes do modelo (`BatchedElements`), com a
  matriz do vínculo, no pavimento do conjunto cuja cota os contém, com o id `link:<vínculo>:<GlobalId>`. Não são
  `doc.objects`: nada os seleciona nem edita. Os snaps recebem um `LinkSnapObject` por elemento.
- `tools/place_link.py`: mover (2 cliques) e rodar (centro, direção, direção ou ângulo escrito) um vínculo; cada
  gesto é um passo de desfazer (`ProjectLinksChange`).
- `ui/links_dialog.py`: a janela «Projetos vinculados» e a leitura dos blocos com a barra de progresso.
- `model/link_sheets.py` e `ui/link_sheets.py` (0.667): as folhas de um bloco são páginas feitas com o `Document`
  do bloco (`drawings.of_view`, `sheets.layout`, `sheets.title_texts`), com o número `prefixo-número`; nada delas
  se grava no conjunto. Cada página leva o carimbo da empresa do seu projeto (`sheets.PAGE_COMPANY`).
- `model/link_tables.py` e `ui/link_tables.py` (0.668): as linhas de uma tabela são as de `schedules.rows` do
  conjunto e do `Document` de cada bloco que a traz, cada uma com o nome do bloco; os materiais vêm das camadas de
  cada elemento (`IfcModel.material_layers`) e do volume da sua forma. Nada se grava no conjunto.
- `model/link_drawings.py` (0.669): um bloco desenha-se nas vistas do conjunto com o código de desenho de sempre
  (`drawings._draw`) e o `Document` dele, no plano e no papel do conjunto escritos nas coordenadas do bloco
  (`Placed.frame`); o resultado junta-se ao desenho do conjunto (`merge`). Numa planta, cada pavimento do bloco
  corta-se à sua cota mais a altura de corte da planta dele; num corte, alçado ou 3D, os triângulos dos outros
  edifícios escondem (`_draw(…, others)`). `drawings.plan/section(…, links=False)` desenha só o conjunto.

## 5. Limites conhecidos (por fazer ou por decidir)

- As tabelas somadas veem-se na janela «Tabelas do conjunto e dos blocos» e numa folha do conjunto, mas não numa
  aba das vistas como as tabelas do projeto, nem se formatam como folha de cálculo. As tabelas de cálculo (térmica, acústica, águas, elétrica,
  fases) não se somam entre blocos.
- As folhas dos blocos veem-se numa aba (0.673), só para ver: nada se muda nelas no conjunto. Entram nos conjuntos
  de folhas a publicar (e aí em PNG/SVG), mas o conjunto de uma folha de um bloco escolhe-se no ficheiro do bloco.
  As vistas dessas folhas mostram só o bloco, como no ficheiro dele. A aba de uma folha de um bloco só volta ao
  reabrir o conjunto se o bloco já estiver lido.

- **No ecrã**, a planta do conjunto ainda corta todos os blocos à mesma altura (a do pavimento do conjunto): um
  bloco numa plataforma mais alta é cortado mais abaixo do que na planta dele (ou não aparece, se estiver todo
  acima do corte). **Nas folhas** (0.669) cada bloco já é cortado à altura da sua planta. No 3D do ecrã os
  elementos dos blocos aparecem com as cores da categoria.
- Um bloco escolhido com um clique não mostra as suas propriedades no painel Propriedades (diz-se na barra de
  baixo) e não se move com as pegas nem com Mover/Rodar da fita: move-se e roda-se em «Projetos vinculados» (duplo
  clique no bloco).
- As cotas e as anotações desenhadas num bloco não aparecem nas folhas do conjunto (só a geometria, os ambientes e
  os símbolos das portas); as do conjunto, sim.
- Mover com o rato é em planta (X, Y); a cota escreve-se.
- Vínculos dentro de vínculos (um bloco que por sua vez vincula outro) não se mostram.
- O programa não vigia a pasta: um bloco gravado noutro computador aparece ao abrir o conjunto, ao voltar a ele
  ou em «Recarregar».

## 6. Como testar

Os passos abaixo foram verificados pelos testes automáticos sem janela (`tests/test_project_links.py`,
`tests/test_link_sheets.py`, `tests/test_link_tables.py` e `tests/test_link_drawings.py`, que usam o código da
própria janela para as folhas e para exportar) e pelo percurso na janela real (`project_link_flow`,
`linked_sheets_flow`, `linked_tables_flow`, `linked_drawings_flow`, `linked_choice_flow`, `linked_sheet_tables_flow` e `linked_publish_flow`
de `tests/gui_smoke.py`), corrido a 2026-12-09 no Linux do Windows (WSL): os sete passam.
No Windows nativo a janela real não foi conduzida por testes.

### 6.1 Preparar dois blocos (uma vez)

1. Abra o programa. Clique em **Ficheiro ▸ Abrir…** e escolha `C:\BIM\exemplos\casa_exemplo.ifc`.
2. Clique em **Ficheiro ▸ Guardar como…**, crie uma pasta nova (por exemplo `Documentos\Teste blocos`) e grave com
   o nome `Bloco A`.
3. Na barra de ícones da esquerda, clique em **Folhas** (o Navegador do Projeto mostra a aba «Folhas»).
4. Clique com o botão direito em **Folhas (0)** e escolha **Folhas por pavimento…**. Marque **Uma folha com os quatro
   alçados** e clique em **OK**. Ficam feitas uma folha por pavimento e uma com os alçados.
5. Clique em **Ficheiro ▸ Guardar** (Ctrl+S).
6. Clique outra vez em **Ficheiro ▸ Guardar como…** e grave na mesma pasta com o nome `Bloco B` (um segundo bloco,
   igual, para o teste).

### 6.2 O conjunto: vincular os blocos e pô-los no sítio (0.666)

1. Clique em **Ficheiro ▸ Novo** (Ctrl+N). Clique em **Ficheiro ▸ Guardar como…** e grave na mesma pasta com o nome
   `Conjunto`.
2. Clique no separador **Inserir**. No painel **Vincular**, clique em **Vincular projeto** e escolha `Bloco A.ifc`.
   O bloco aparece no 3D; em baixo lê-se «Bloco A.ifc vinculado: … Folhas com o prefixo «A»».
3. Clique outra vez em **Vincular projeto** e escolha `Bloco B.ifc`. Fica por cima do A (os dois na origem).
4. No painel **Vincular**, clique em **Projetos vinculados** (o primeiro dos três botões pequenos). Na lista veem-se
   «A — Bloco A» e «B — Bloco B».
5. Clique em **B — Bloco B**. Em **X** escreva `20` e carregue em Enter; em **Cota** escreva `1,5` e Enter; em
   **Rotação (°)** escreva `90` e Enter. Clique em **Fechar**. O bloco B está agora ao lado, mais alto e rodado.
6. Abra outra vez **Projetos vinculados**, escolha **A — Bloco A** e clique em **Mover com o rato**. Na tela, clique
   num canto do bloco A (o cursor agarra-o) e depois clique onde esse canto deve ficar. O bloco muda de sítio.
7. Carregue em **Ctrl+Z**: o bloco volta ao sítio anterior. **Ctrl+Y** repõe.
8. Clique num elemento de um bloco: o **bloco inteiro** fica escolhido — uma caixa tracejada azul à volta dele, e em
   baixo «Bloco vinculado «A — Bloco A» (Bloco A.ifc): X …, Y …, cota …, rotação …». Nenhum elemento fica
   selecionado (os blocos não se editam no conjunto). Faça **duplo clique** no bloco: abre-se **Projetos vinculados**
   já nessa linha. Clique em **Fechar**, e depois clique num sítio vazio: a caixa desaparece.
9. Carregue em **F4** (planta): os blocos veem-se em planta. Com a **Fita métrica**, meça entre um canto do bloco A
   e um canto do bloco B: o cursor agarra os cantos.

### 6.3 As folhas dos blocos no conjunto (0.667)

1. Na barra de ícones da esquerda, clique em **Folhas**. Por baixo de «Folhas (0)» há dois grupos: «Bloco A —
   folhas do bloco (…)» e «Bloco B — folhas do bloco (…)», com as folhas numeradas **A-01, A-02…** e **B-01,
   B-02…**.
2. Faça **duplo clique** em «A-01 · …». A folha abre-se numa **aba nova** («A-01 · …», ao lado da do 3D), tal
   como está no bloco; na legenda, o número é **A-01**.
3. Na aba, rode a roda do rato sobre a folha (aproxima), arraste (desloca) e faça duplo clique (mostra tudo).
   Clique em **Seguinte ›**: passa para a A-02.
4. Clique em **Exportar em PDF…**, escolha o sítio e grave. Abra o PDF: uma página, a folha A-02.
5. Feche a aba da folha (o **×** na aba). No Navegador, clique com o botão direito em **Folhas (0)** e escolha **Exportar todas,
   com as dos blocos, em PDF…**. Grave e abra o PDF: as folhas do bloco A seguidas das do bloco B.
6. Abra **Inserir ▸ Vincular ▸ Projetos vinculados**, escolha **B — Bloco B**, e em **Prefixo das folhas** escreva
   `T2` e Enter. Clique em **Fechar**: no Navegador as folhas do bloco B passam a **T2-01, T2-02…**
7. Abra outra vez **Projetos vinculados**, escolha **B — Bloco B** e desmarque **Folhas** (em «Trazer deste
   bloco:»). Feche: o grupo de folhas do bloco B desaparece do Navegador (e a aba de uma folha dele, se estiver
   aberta, fecha-se); o modelo do bloco B continua a ver-se.
   **Ctrl+Z** traz as folhas de volta.

### 6.4 Alterar um bloco e ver o conjunto acompanhar

1. Abra **Projetos vinculados**, escolha **A — Bloco A** e clique em **Abrir o bloco**. O bloco abre numa aba de
   projeto ao lado da do conjunto.
2. No bloco, desenhe uma parede nova (separador **Arquitetura ▸ Parede**, dois cliques) e, no Navegador ▸ Folhas,
   mude o nome de uma folha (F2). Grave (**Ctrl+S**).
3. Clique na aba do projeto **Conjunto** (no cimo da janela). Em baixo lê-se «1 bloco(s) vinculado(s) lido(s) do
   ficheiro»: a parede nova vê-se no conjunto e a folha aparece com o nome novo.
4. Grave o conjunto (**Ctrl+S**), feche o programa e abra outra vez `Conjunto.ifc`: os blocos são lidos ao abrir e
   aparecem nos mesmos sítios.

### 6.5 As tabelas, os materiais e as áreas dos blocos (0.668)

1. Com o `Conjunto` aberto, clique no separador **Inserir** e, no painel **Vincular**, clique em **Tabelas dos
   blocos** (o botão pequeno com uma tabela e uma casa). Abre-se a janela «Tabelas do conjunto e dos blocos».
2. Em **Tabela:** escolha **Portas (4)**. Em **Ver:** está «Somado por tipo»: duas linhas, «Porta 80×210 — 2» e
   «Porta 90×210 — 2» (uma de cada em cada bloco).
3. Em **Ver:** escolha **Linha a linha**: quatro linhas, cada porta com o nome do seu bloco na coluna **Bloco**.
4. Em **Ver:** escolha **Somado por bloco**: «Bloco A — 2» e «Bloco B — 2». Por baixo: «Total — Quantidade: 4».
5. Em **Tabela:** escolha **Materiais: quantidades**, e em **Ver:** «Somado por tipo»: uma linha por material
   (Bloco cerâmico, Concreto, Reboco) com os m² e os m³ dos dois blocos somados. Por baixo, o total dos volumes.
6. Clique em **Exportar…**, escolha o sítio e o tipo (XLSX) e grave. Abra o ficheiro numa folha de cálculo: as
   mesmas linhas, com os números como números.
7. No fim da lista **Tabela:** aparecem as tabelas feitas em cada bloco, se as houver («Bloco A · … (tabela do
   bloco)»). A casa de exemplo não tem nenhuma: para ver, abra o Bloco A, faça uma tabela no painel Tabelas, grave
   e volte ao conjunto.
8. Clique em **Fechar**. Abra **Projetos vinculados**, escolha **B — Bloco B** e desmarque **Tabelas**. Feche.
9. Abra outra vez **Tabelas dos blocos** e escolha **Portas**, «Somado por bloco»: só o Bloco A. Por baixo lê-se
   «Fora desta conta: Bloco B (ficheiro por ler, ou «Tabelas» desmarcado em Projetos vinculados)».
10. **Ambientes e áreas.** A casa de exemplo não tem ambientes. Abra o Bloco A (**Projetos vinculados ▸ Abrir o
    bloco**), clique no separador **Arquitetura**, no painel **Ambiente e área** clique em **Ambiente** e clique
    dentro da casa. Grave (**Ctrl+S**) e volte à aba do projeto **Conjunto**.
11. Abra **Tabelas dos blocos**, escolha **Ambientes: quadro de áreas** e «Somado por bloco»: o Bloco A com um
    ambiente e a sua área. (O Bloco B é outro ficheiro: não tem o ambiente.)

### 6.6 Os blocos nas folhas do conjunto (0.669)

1. Com o `Conjunto` aberto (os blocos A e B no sítio, como em 6.2), na barra de ícones da esquerda clique em
   **Folhas**. Clique com o botão direito em **Folhas (0)** e escolha **Folhas por pavimento…**. Marque **Uma folha
   com os quatro alçados** e clique em **OK**.
2. Faça **duplo clique** na folha do pavimento **Térreo**. Na folha veem-se os dois blocos onde estão no terreno, o
   B rodado: as paredes cortadas com as tramas (tijolo, reboco…), as portas com o **arco de abertura**, e os nomes
   e áreas dos ambientes, se os blocos os tiverem.
3. O bloco B está 1,5 m mais alto: na folha aparece cortado como na planta dele (vê-se a porta e as janelas
   cortadas), e não pelas paredes de baixo.
4. Feche a folha e faça **duplo clique** na folha dos alçados. Cada alçado tem os dois blocos; onde um fica atrás
   do outro, as linhas de trás não se veem.
5. Clique com o botão direito em **Folhas (2)** e escolha **Exportar todas em PDF…**. Abra o PDF: os blocos estão lá,
   como na folha.
6. Abra **Inserir ▸ Vincular ▸ Projetos vinculados**, escolha **B — Bloco B** e desmarque **Visível**. Feche. Abra
   outra vez a folha do Térreo: só o bloco A. Volte a marcar **Visível**.
7. Carregue em **F4** (planta do ecrã): as paredes cortadas dos blocos têm as tramas e as portas o arco. (No ecrã
   o bloco B, mais alto, ainda é cortado à altura do conjunto — ver §5.)

### 6.7 As tabelas do conjunto e dos blocos numa folha (0.671)

1. Com o `Conjunto` aberto, na barra de ícones da esquerda clique em **Tabelas**. No painel, por baixo das tabelas
   de sempre, há um grupo **Conjunto e blocos vinculados (2)** com Portas, Janelas, Materiais: quantidades…
2. Clique em **Portas** nesse grupo: abre-se a janela «Tabelas do conjunto e dos blocos» já nas portas.
3. Em **Ver:** escolha **Somado por bloco**. Clique em **Pôr numa folha…**, escolha **Folha nova** e clique em
   **OK**. Por baixo lê-se «… posta na folha …». Clique em **Fechar**.
4. Na barra da esquerda clique em **Folhas** e faça **duplo clique** na folha nova: tem a tabela «Portas — conjunto
   e blocos, Somado por bloco», com uma linha por bloco.
5. Abra o Bloco A (**Projetos vinculados ▸ Abrir o bloco**), apague uma porta, grave (**Ctrl+S**) e volte à aba do
   **Conjunto**. Abra outra vez a folha: a linha do Bloco A tem menos uma porta.
6. No painel **Tabelas**, clique com o botão direito em **Janelas** (do grupo dos blocos) e escolha **Pôr numa
   folha nova**: fica numa folha nova, com as janelas somadas por tipo.

### 6.8 As folhas dos blocos num conjunto a publicar (0.672)

1. Abra **Projetos vinculados**, escolha **A — Bloco A** e clique em **Abrir o bloco**. Na aba do Bloco A, na barra
   da esquerda clique em **Folhas**; no navegador, clique com o botão direito numa folha (por exemplo a planta) e
   escolha **Conjuntos…**. Escreva **Licenciamento** na caixa de baixo e clique em **OK**. Grave
   (**Ctrl+S**).
2. Volte à aba do **Conjunto**. Ponha também uma folha do conjunto no conjunto **Licenciamento** (o mesmo clique
   com o botão direito ▸ **Conjuntos…**).
3. No navegador, clique com o botão direito no título **Folhas** e abra **Publicar o conjunto**: aparece
   **Licenciamento**. Clique nele, escolha onde gravar o PDF e clique em **Guardar**.
4. Abra o PDF: primeiro a folha do conjunto, depois a do Bloco A, com o número **A-01** e o carimbo do bloco. Em
   baixo lê-se «Conjunto de folhas «Licenciamento» publicado: … (2 folha(s), 1 delas dos blocos)».
