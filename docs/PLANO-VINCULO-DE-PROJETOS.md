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
2. **As folhas dos blocos no conjunto** (0.667.0): no Navegador ▸ Folhas, um grupo por bloco, com o prefixo
   (A-01…); abrir (só para ver), imprimir e exportar junto com as folhas do conjunto; caixa «Folhas» em cada vínculo.
3. **As tabelas e as áreas dos blocos** (0.668.0): as tabelas já feitas em cada bloco, vistas no conjunto, e
   tabelas do conjunto que somam os blocos (portas, quantitativos de material, ambientes e áreas), com a coluna
   «Bloco»; caixas «Tabelas» e «Ambientes e áreas» em cada vínculo.
4. **Atualização e acabamento**: o que falta da lista do §5.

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

## 5. Limites conhecidos (por fazer ou por decidir)

- Uma planta do conjunto corta todos os blocos à mesma altura (a do pavimento do conjunto): um bloco numa
  plataforma mais alta é cortado mais abaixo do que na planta dele.
- As portas dos blocos não têm o arco de abertura na planta do conjunto; os elementos dos blocos aparecem com as
  cores da categoria.
- As folhas **do conjunto** (as vistas postas em folha, o PDF, o DXF) ainda não desenham os blocos — só o ecrã.
- Um bloco não se seleciona com um clique na tela: escolhe-se em «Projetos vinculados».
- Mover com o rato é em planta (X, Y); a cota escreve-se.
- Vínculos dentro de vínculos (um bloco que por sua vez vincula outro) não se mostram.
- O programa não vigia a pasta: um bloco gravado noutro computador aparece ao abrir o conjunto, ao voltar a ele
  ou em «Recarregar».
