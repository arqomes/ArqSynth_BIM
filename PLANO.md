# Plano de desenvolvimento — ArqSynth BIM

Versão do plano: 2026-10-22, feito a partir do levantamento do **ArqSynth Modeler 1.1.0** (o addon para programas de modelação 3D) e do
estado do programa na **0.76**. Substitui a lista «Próximos passos» da ARQUITETURA.md como roteiro; a ARQUITETURA
continua a guardar as decisões técnicas.

## 1. Ponto de partida

**ArqSynth BIM** (até à 0.76 chamava-se ArqBIM) é um programa independente, com janela própria, que trabalha
diretamente em IFC. O ArqSynth Modeler é a mesma marca dentro dos programas de modelação 3D: tem muitas mais ferramentas, mas com a
interface e os limites dos programas de modelação 3D. O plano traz para o ArqSynth BIM o que o addon faz, com quatro regras que se
mantêm:

1. **IFC nativo e sempre válido** — cada ferramenta nova diz em que classe IFC grava (indicado entre parêntesis).
2. **Comportamento dos programas BIM profissionais** — snaps, cotas temporárias e propriedades visíveis; as ligações nunca se partem; o
   que está ligado acompanha.
3. **Passos pequenos e testáveis** — cada passo é uma versão, com testes automáticos e passos de teste numerados
   para o dono do projeto.
4. **O addon é a referência de funções e de fluxos, não de interface** — não se copiam o «header», os painéis e o
   T-panel dos programas de modelação 3D; copia-se o que eles fazem.

### O que o addon ensina, e se adota

- **Quatro ambientes de trabalho:** Conceito, BIM, Estrutura e Docs. Cada um tem as suas ferramentas.
- **Barra contextual:** muda com o ambiente, com a ferramenta e **com o que está selecionado**. Por exemplo: eixos
  selecionados → «Inserir pilares»; pilares selecionados → «Sapatas» e «Vigas»; vigas fechadas → «Inserir lajes».
- **Um contrato igual para todas as ferramentas:**
  - o primeiro clique começa;
  - a barra de estado diz o passo seguinte;
  - ESC ou o botão direito sai; ENTER confirma;
  - medidas escritas (VCB);
  - teclas comuns: R / Shift+R roda ±90°, Espaço / Shift+Espaço muda o ponto de inserção, F inverte, X / Y / N
    bloqueia o eixo, Shift dá ortogonal temporário.
- **Pisos tipo («equalizados», =):** o que se desenha num piso repete-se nos pisos iguais e acompanha as edições.
- **Automações:** pilares na grelha, sapatas sob pilares, vigas entre pilares, lajes nos vãos das vigas,
  propostas completas de estrutura, elétrica, abastecimento e drenagem.

### Onde o ArqSynth BIM deve ser melhor do que o addon

O próprio levantamento lista estes limites do addon (secção 5). No ArqSynth BIM devem ficar resolvidos:

| No addon | No ArqSynth BIM |
|---|---|
| Mover um pilar não leva a sapata nem as vigas | A sapata e as vigas acompanham o pilar (como as paredes ligadas, 0.71) |
| Mudar a grelha não mexe nos pilares | Os pilares presos a um cruzamento seguem os eixos |
| Mudar as vigas não refaz a laje | A laje feita a partir das vigas refaz-se |
| «Pilares na grelha» só com eixos selecionados | Também «em todos os cruzamentos», num clique |
| Dados nos objetos dos programas de modelação 3D | Tudo no IFC, que um programa BIM profissional e os outros programas abrem |

## 2. O que já existe e o que falta (0.76 × addon)

| Família | Já existe no ArqSynth BIM | Falta (vem do addon) |
|---|---|---|
| Conceito / modelação | Linha, Retângulo, Push/Pull, Mover, Rodar, cópias e séries, Fita métrica, componentes, grupos, Classificar volumes em BIM | Círculo, arco, offset, espelho, escala; imagem de fundo calibrada; volumetria por primitivas |
| Paredes | Desenho em cadeia, junções L/T e meia-esquadria, referência eixo/faces, camadas, ligações mantidas, restrições de base e topo, Push/Pull paramétrico | Retângulo, arco, círculo; parede a partir de face; varinha mágica; dividir, juntar/separar, aparar, estender, alinhar, espelhar, ortogonalizar; perfil; ligar o topo à cobertura; **editor de tipos**; fachada de vidro |
| Pisos e lajes | Laje retangular, vãos e nichos | Por polígono, círculo e varinha mágica; editar o contorno; função (estrutural / acabamento / excluída); rampas; editor de tipos |
| Coberturas | — | Plana a partir de piso; por paredes (águas); por esboço; extrusão; camadas e aberturas; mais tarde orgânicas, madeiramento e telhas |
| Escadas e guarda-corpos | — | Reta, L, U, V, circular; guarda-corpo por caminho, vão ou vazio |
| Vãos | Portas e janelas (5 tipos), vãos vazios, mover, virar, copiar | Editor de tipos, kits de vãos, numeração, orientação |
| Tetos e revestimentos | — | Teto por sala ou contorno, sancas, rasgos, luminárias; revestimentos em camadas |
| Salas | — | Espaços com área, nome e acabamentos; varinha mágica |
| Estrutura | Grelha (desenho, gerador, edição), pilares, vigas, sapatas isoladas e corridas | Automações; pilares circulares, L e T com 9 pontos de inserção; sistemas de vigas; radier, estaca, bloco; proposta de estrutura; modelo analítico; cálculo pelos Eurocódigos; armaduras; desenhos estruturais |
| Instalações | Tubos e condutas, curvas, portas IFC | Inclinação, tês, reduções, quedas verticais; terminais e equipamentos com conectores; elétrica toda; propostas automáticas; cálculo de redes |
| Mobiliário e equipamento | Componentes e biblioteca entre projetos | Mobiliário paramétrico (cozinhas, divisões, fachadas, lista de corte); equipamentos com conectores |
| Docs | Plantas, cortes e alçados ao vivo; propriedades e modelos de vista; cotas e cotas automáticas de paredes; folhas com legenda; PDF vetorial; tabelas (CSV); regras gráficas | Desenho 2D (linha, região, trama, texto), símbolos, chamadas, marcas de nível; cotas em cadeia e angulares; salas com etiqueta; estilos de linha e trama; revisões e modelos de folha; exportar PNG/SVG/DXF; tabelas com fórmulas |
| Coordenação | IDS, notas BCF, verificação para certificação, trabalho em equipa | Deteção de conflitos entre disciplinas, com relatório |
| Importação | IFC de outros programas | DXF → modelo; nuvem de pontos → BIM; topografia por pontos/DXF |
| Seleção / navegação | Seleção completa (0.75–0.76); órbita, pan, zoom ao cursor, vistas, caixa de corte | Cubo de vistas, zoom janela, vista anterior, caminhar, … (Fase 1) |

## 3. Decisões do dono do projeto (2026-10-22)

| # | Decisão | Escolha |
|---|---|---|
| 1 | Nome guardado nos ficheiros | **Mudar e continuar a ler os antigos** |
| 2 | Tecla Espaço | **As duas:** dentro das ferramentas de colocação muda o ponto de inserção; fora delas é Selecionar |
| 3 | Código do addon | **Aproveitar a lógica sem depender de outro programa** — a fonte é `D:\Nova pasta\arqsynth_modeler (2).zip` (é a 1.1.0, de 17-08-2026) |
| 4 | Ordem das fases | **Como abaixo** (Navegação primeiro) |
| 5 | Esquema do rato | a decidir na Fase 1 |

O texto de cada decisão, como foi posto:

1. **Nome guardado nos ficheiros.** Na 0.77 mudou só o que se vê. Nos dados continua «ArqBIM»:
   - o conjunto de propriedades `ArqBIM_Parametros` dentro do IFC, que um programa BIM profissional mostra;
   - a extensão `.arqbim` do ficheiro que acompanha o IFC;
   - as pastas de trabalho.

   Proposta: gravar com o nome novo e continuar a ler os antigos, para os projetos existentes abrirem sem perder
   nada.
2. **A tecla Espaço.** No addon, Espaço muda o ponto de inserção; no ArqSynth BIM, Espaço ativa a ferramenta
   Selecionar (como nos programas de modelação 3D). Proposta: dentro das ferramentas de colocação (pilar, sapata, porta, componente),
   Espaço muda o ponto de inserção; fora delas continua a ser Selecionar.
3. **Reaproveitar código do addon.** No ZIP antigo (`D:\Nova pasta\arqsynth_modeler (2).zip`), só cerca de 0,5 MB
   dos 6,6 MB de Python não dependem dos programas de modelação 3D: dá para aproveitar algoritmos (cálculo, propostas, tolerâncias),
   não ferramentas inteiras. É preciso saber:
   - onde está a pasta da versão 1.1.0;
   - a licença: o código do addon é do dono do projeto e pode ser reutilizado; o código de terceiros que lá vem
     (ezdxf, fontTools, pyparsing) é MIT e também pode. O código escrito para um programa de modelação 3D (bpy) só serve de
     referência.
4. **A ordem das fases** — a recomendada está abaixo.
5. **O esquema do rato na navegação** (Fase 1). Hoje é como nos programas de modelação 3D: o botão do meio orbita, Shift + botão do
   meio desloca. Num programa bim profissional é o contrário. Proposta: as duas opções, à escolha nas preferências.

## 4. Fases (ordem recomendada)

Cada passo é uma versão: testes automáticos, registo no CHANGELOG e passos de teste numerados para o dono do
projeto. Os tamanhos são relativos: P (um ou dois dias de trabalho meu), M (alguns), G (várias versões).

### Fase 0 — Marca (P)
1. ~~Nome visível «ArqSynth BIM»~~ (feito, 0.77.0): janela, mensagens, PDF, cabeçalho do IFC, «ArqSynth BIM.bat».
2. ~~Nome nos ficheiros, com leitura dos antigos~~ (feito, 0.77.0): `ArqSynth_Parametros`, `.arqsynthbim`,
   pasta «ArqSynth BIM».
3. ~~Ícone e ecrã de arranque da marca~~ (feito, 0.82.0): o símbolo de www.arqsynth.com. O nome definitivo do
   programa BIM está por decidir (o dono vai mudá-lo; até lá, «ArqSynth BIM»).

### Fase 1 — Navegação (M)
1. ~~**Comandos de zoom**~~ (feito, 0.78.0): zoom janela, enquadrar a seleção, enquadrar tudo; vista anterior e
   seguinte; duplo clique do botão do meio enquadra tudo.
2. ~~**Cubo de vistas**~~ (feito, 0.79.0; como o dos programas BIM profissionais, 0.81.0): faces, arestas e cantos clicáveis e realçados;
   anel com N, E, S, O; triângulos para a face ao lado; rodar 90°; arrastar orbita; casa e vista inicial; menu ▾.
3. ~~**Ferramentas de navegação**~~ (feito, 0.78.0): Orbitar (O), Deslocar (H), Zoom (Z); o botão do meio como no
   Programas de modelação 3D ou num programa BIM profissional, à escolha (Vista ▸ Navegação) — decisão 5 resolvida assim.
4. ~~**Órbita**~~ à volta do ponto sob o cursor (já existia); enquadrar o que está selecionado: Shift+F (0.78.0).
5. ~~**Caminhar e olhar em volta**~~ (feito, 0.80.0), com a altura dos olhos e a câmara posta num ponto; sem
   atravessar paredes, as portas atravessam-se, Alt atravessa tudo (0.83.0).
6. ~~**Plantas e cortes**~~ só com deslocar e zoom (já existia; a ferramenta Orbitar também só desloca, 0.78.0).
7. **Desempenho em modelos grandes:** ~~o motor de geometria noutro processo~~ (0.283.0: medido com o dono — não
   compensa: as mesmas pausas e o mesmo tempo, mais metade da memória). Fica por fazer, no próprio processo: a
   reabertura (2,7 s no grande, ≈ 30 s para 500 MB), ~~as pausas da janela ao abrir (até 1,4 s: a 1.ª imagem — 0,4 s a
   juntar os lotes, que pode ir para a tarefa de fundo, e 0,5 s a enviar para a placa)~~ (0.328.0: os lotes feitos
   aos poucos, uns por imagem, e a leitura à espera deles — a maior pausa ao abrir pela 1.ª vez 838 → 464 ms e ao
   reabrir 1448 → 317 ms; ficou na tarefa da janela, porque os objetos da placa não se fazem com segurança noutra
   tarefa). Continua por fazer: reabrir 500 MB (≈ 20 s, no limite da meta) — sobretudo ler o IFC e pôr os elementos
   no documento. e ~~mudar um grupo com 1000
   cópias (8 s)~~ (0.287.0: 2,75 s).

### Fase 2 — Base do ambiente de trabalho (M)
1. ~~**Ambientes** Conceito / BIM / Estrutura / Docs~~ (feito, 0.84.0): a barra lateral mostra as ferramentas do
   ambiente; separadores no topo; Ctrl+1…4.
2. ~~**Barra contextual**~~ (feito, 0.85.0): a barra de Seleção da 0.75 passa a mudar com a ferramenta e com a
   seleção — as opções da ferramenta (tipo, altura, linha de referência, pavimento) e os botões da seleção (os
   automáticos chegam com a Fase 3; o ponto de inserção, com as teclas comuns).
3. ~~**Teclas comuns**~~ (feito, 0.86.0) nas ferramentas de colocação: R / Shift+R, F, X / Y / N, Shift, ponto de
   inserção com Espaço (decisão 2); Esc volta a Selecionar.
4. **Editor de tipos** (fundamental): criar, duplicar e editar tipos de parede, piso, cobertura, pilar, viga,
   porta e janela — camadas, materiais, perfis. Os tipos vivem no IFC (`IfcWallType`… com
   `IfcMaterialLayerSet` / `ProfileSet`); o catálogo atual fica como ponto de partida.
   - ~~Paredes, lajes, pilares, vigas, sapatas, tubos e condutas~~ (feito, 0.87.0).
   - ~~Portas e janelas~~ (feito, 0.88.0); ~~coberturas quando houver coberturas (Fase 4)~~ (0.278.0: tipos de
     cobertura, `IfcRoofType`).
5. ~~**Materiais:**~~ (feito, 0.89.0) biblioteca com cor, trama e propriedades físicas (`IfcMaterial` +
   `Pset_Material…`).
6. ~~**Pisos tipo (equalizados):**~~ (feito, 0.90.0) marcar pisos iguais; o que se desenha num repete-se nos
   outros e acompanha as edições (por grupos, automático por piso). **Fase 2 completa.**

### Fase 3 — Estrutura automática (M) — o fluxo principal do levantamento
1. ~~**Grelha:**~~ (feito, 0.91.0) esquema de etiquetas (numérico ou alfabético por direção), renumerar, cotas
   entre eixos, tamanho da bolha. O gerador já existe.
2. ~~**Pilares na grelha:**~~ (feito, 0.92.0) nos cruzamentos dos eixos selecionados (X × Y), ou em todos. O
   pilar fica preso ao cruzamento e segue os eixos (melhor do que o addon).
3. ~~**Sapatas:**~~ (feito, 0.93.0) sob os pilares selecionados, sob todos, ou por ponto; tipos isolada, corrida,
   bloco sobre estacas (1, 2, 4), radier (dois cantos) e estaca (`IfcFooting`, `IfcPile`). A sapata segue o pilar.
   ~~Falta: a sapata combinada (sob dois pilares)~~ (0.249.0; a verificação EC2 e as armaduras: 0.250.0).
4. ~~**Vigas entre pilares:**~~ (feito, 0.94.0) pilares em linha em X ou Y, só vizinhos, recuadas às faces dos
   pilares, topo no topo do pilar, com tolerância. As vigas seguem os pilares. (A viga com o centro ou a base no
   topo do pilar: muda-se depois o «topo» da viga, no painel.)
5. ~~**Paredes entre pilares e sob as vigas**~~ (feito, 0.95.0), presas às vigas.
6. ~~**Lajes nos vãos das vigas:**~~ (feito, 0.96.0) contornos fechados encontrados nas vigas, laje entre as faces
   interiores; a laje refaz-se quando as vigas mudam. Só vãos retangulares até haver lajes de polígono (Fase 4).
7. ~~**Pilares e vigas mais completos:**~~ (feito, 0.86.0 e 0.97.0) secções retangular, circular, L e T; 9 pontos
   de inserção; rotação; sistemas de vigas (grelha ou paralelas, por número ou espaçamento).
8. ~~**Propor estrutura a partir das paredes:**~~ (feito, 0.98.0) pilares nos cantos e cruzamentos, intermédios
   pelo vão máximo, vigas, sapatas; refazer e remover a proposta. **Fase 3 completa** (~~falta a sapata combinada~~ (0.249.0)).

### Fase 4 — Arquitetura essencial (G)
1. ~~**Salas**~~ (feito, 0.99.0) (`IfcSpace`): por clique dentro de paredes (varinha mágica), nome, número, área,
   acabamentos; acompanham as paredes. São a base das etiquetas, dos quadros de áreas e das propostas automáticas.
2. ~~**Pisos e lajes:**~~ (feito, 0.100.0 e 0.101.0) por polígono, círculo e varinha mágica; editar o contorno;
   função estrutural / acabamento / excluída; rampas (`IfcSlab`, `IfcRamp`). (As rampas com patamares e
   lanços, `IfcRampFlight`, vêm com as escadas, passo 6.)
3. ~~**Paredes:**~~ (feito, 0.102.0 a 0.109.0)
   - criar por ~~retângulo, arco, círculo, a partir de uma face, ou pela varinha mágica~~ (feito, 0.102.0 e 0.103.0:
     a face de uma laje ou de um esboço; as curvas ~~sem cantos~~ — 0.189.0: cantos exatos com paredes retas e
     curvas, ponta com ponta —, ~~nem vãos~~ — 0.177.0: portas e janelas). Fica para depois: ~~uma parede a encontrar
     uma curva a meio (em T)~~ (0.246.0);
   - ~~editar: dividir, juntar e separar, aparar o canto, estender, alinhar, espelhar, ortogonalizar~~ (feito,
     0.104.0 a 0.108.0);
   - ~~ligar o topo a uma laje ou cobertura~~ (feito, 0.106.0 e 0.112.0);
   - ~~editar o perfil~~ (feito, 0.109.0).
4. **Vãos:** ~~tipos editáveis~~ (0.88.0), ~~kits (porta + bandeira…), numeração~~ (0.110.0), ~~orientação~~
   (0.86.0, F e o painel), ~~vão sem caixilho~~ (0.110.0) (`IfcDoorType`, `IfcWindowType`).
5. **Coberturas:** ~~plana a partir de um piso (com ralos)~~ (0.113.0); ~~por paredes (águas, beirados)~~
   (0.111.0, contornos convexos; 0.112.0: as paredes e pilares sob ela); ~~por esboço~~ (0.113.0: uma face); ~~por
   extrusão~~ (0.180.0: abóbada e borboleta); ~~camadas~~ (as do tipo); ~~aberturas~~ (0.113.0) (`IfcRoof`; no
   programa, com corpo próprio). ~~Os contornos com cantos para dentro~~ (0.179.0: quatro águas sobre contornos em
   esquadria — L, T, U; ~~os de lados oblíquos~~ — 0.190.0: o esqueleto reto, sobre qualquer contorno). Fica para
   depois: ~~um perfil de extrusão desenhado pelo utilizador~~ (0.251.0); ~~duas águas sobre um contorno com cantos para dentro~~ (0.247.0).
6. ~~**Escadas** reta, L, U, V e circular, com patamares, e **guarda-corpos** por caminho, num vão ou num vazio~~
   (feito, 0.114.0 a 0.116.0; também nos lados das escadas; 0.256.0: a laje sob os degraus, medida ao canto interior; 0.257.0: patamar e lanços numa peça, sem linhas a mais) (`IfcStair`, `IfcRailing`).
7. **Fachada de vidro:** ~~grelha de montantes e travessas~~ (0.117.0), ~~tipos de painel~~ (`IfcCurtainWall`; no
   programa, com corpo próprio). ~~Os tipos de painel por célula~~ (0.181.0: vidro, opaco, porta, vazio). ~~Embutir
   numa parede~~ (0.188.0: abre o seu vão e vai com a parede, como uma porta). Fica para depois: ~~embutir numa
   parede curva~~ (0.252.0).
8. ~~**Tetos e revestimentos:** teto por sala ou contorno, grelha de placas~~ (0.118.0), ~~sanca, rasgo,
   luminárias; revestimentos de parede~~ (0.119.0: azulejo, reboco ou pedra numa face, até uma altura, recortados
   nos vãos e a acompanhar a parede) (`IfcCovering`, `IfcLightFixture`). ~~Falta: várias camadas na mesma face~~
   (0.178.0).
   **Fase 4 completa** (faltam os restos anotados nos passos 3, 5 e 7: ~~o T com uma curva~~ (0.246.0), ~~o perfil desenhado~~ (0.251.0) ~~e as
   duas águas com cantos para dentro~~ (0.247.0) nas coberturas, ~~a fachada numa parede curva~~ (0.252.0): todos
   feitos).

### Fase 5 — Documentação (G)
1. ~~**Desenho 2D nas vistas:** linha, polilinha, retângulo, círculo, arco, região com trama, texto~~ (0.120.0;
   guardado com as cotas, fora do IFC — `IfcAnnotation` pode vir como exportação). ~~Editar os pontos com pegas,
   mudar o texto e rodar~~ (0.191.0; o Rodar só nas plantas).
2. **Símbolos e anotações:** ~~chamadas de corte e alçado; marcas de nível nos cortes; norte~~ (0.121.0:
   calculados do modelo, duplo clique abre a vista); ~~chamadas de detalhe~~ (0.133.0, com as vistas de detalhe);
   ~~marcas de nível em planta~~ (0.192.0); ~~keynotes~~ (0.194.0: notas-chave no tipo, etiquetas e legenda).
   Fica para depois: ~~a tabela de notas-chave própria do projeto (hoje a do programa)~~ (0.248.0).
3. ~~**Cotas:** em cadeia e angulares~~ (0.122.0); ~~estilos~~ (0.124.0: um estilo do projeto); ~~cotas
   automáticas de fachada e de interiores~~ (0.123.0; as das paredes já existiam). ~~Tipos de cota por cota~~
   (0.193.0).
4. ~~**Salas no papel:** etiquetas, áreas, quadro de áreas e de acabamentos~~ (0.125.0; os quadros nas folhas
   vêm com as tabelas nas folhas, passo 7).
5. ~~**Estilos gráficos:** tipos de linha, tramas, como cada material se desenha~~ (0.126.0: por tipo de material,
   as canetas; os tipos de linha no desenho 2D).
6. ~~**Folhas:** modelos~~ (0.130.0: da legenda — completa, compacta, faixa lateral), ~~assistente de folhas
   por piso, revisões, campos próprios, numeração~~ (0.127.0), ~~conjuntos, publicação; exportar PNG, SVG~~
   (0.128.0) ~~e DXF~~ (0.129.0: de uma vista) (o PDF já existe); ~~imprimir~~ (0.128.0). ~~Os comandos da folha
   na barra de parâmetros, importar DWG/DXF/imagem/SVG para a folha e editar o carimbo da empresa~~ (0.472.0, pedido
   do dono com captura); ~~o carimbo desenhado na própria folha, com linhas, retângulos, textos, imagens e campos~~
   (0.473.0, o dono: «maior liberdade criativa»).
7. ~~**Tabelas:** editor com campos, fórmulas, filtros e modelos~~ (0.131.0: tabelas próprias do projeto,
   guardadas com nome); ~~tabelas nas folhas~~ (0.132.0).
   **Tabelas como nos programas BIM profissionais e numa folha de cálculo** (pedido do dono, 2026-11-08: «a tabela deve ser gerada na tela… algo
   abrangente para criar quantificação, exportar… para o KazaFix Cost… em células como nas folhas de cálculo… guardável no arquivo
   base»), por fases:
   1. ~~O painel lateral «Tabelas» com a árvore de todas; cada tabela numa aba na tela; os comandos na barra de
      parâmetros; Propriedades como nos programas BIM profissionais (Campos disponíveis ↔ tabelados, Filtro, Classificar/Agrupar); exportar
      JSON para o KazaFix Cost~~ (0.477.0).
   2. ~~Células como nas folhas de cálculo: unir células, alinhamento, bordas, fórmulas (=SOMA(C2:C9)…), linhas e células livres
      (títulos, notas); inserir campos e fórmulas numa célula com o botão direito ou pelo painel~~ (0.478.0: também
      a cor de fundo, negrito e itálico, os dados do projeto num texto, a grelha exportada para uma folha de cálculo com as fórmulas
      e posta na folha). Restos: copiar e colar células (Ctrl+C / Ctrl+V); mais funções (SE.ERRO, CONTAR.SE, SOMA.SE…);
      tamanho e cor da letra por célula (na fase 3).
   3. Formatação e Aparência como nos programas BIM profissionais: nome de cada coluna, unidades e casas decimais por campo, totais por campo,
      cabeçalhos e rodapés de grupo, totais gerais, «cada instância», grelha e letra.
   4. Mais tabelas: lista de vistas, lista de folhas, mapa de vãos (portas e janelas juntas), materiais (quantidades
      por camada e material), áreas (implantação, construção, útil), elementos de várias categorias.
   5. As tabelas no modelo base (arquivo base) e na biblioteca do escritório, para os outros projetos; importar as
      tabelas de outro projeto.
8. ~~**Vistas:** alçados cardinais automáticos~~ (já existiam desde a 0.29.0), ~~vistas de detalhe~~
   (0.133.0: pormenores com chamada), ~~vistas 3D nas folhas~~ (0.134.0: em linhas, axonometria).
   **Fase 5 completa** (faltam os restos anotados nos passos 1, 2 e 3).

### Fase 6 — Instalações (G)
~~(Primeiro: perceber porque a conduta do teste do dono do projeto não apareceu.)~~ (0.135.0: ficava acima do corte da planta; agora vê-se a tracejado.)
1. **Água e esgoto:** ~~inclinação, tubo de queda~~ (0.136.0), ~~ramais e coletor; tês, reduções~~ (0.137.0) e ~~subidas com curvas verticais~~ (0.136.0). Restos: ~~um ramal a outra altura do principal ainda não desce sozinho até ele~~ (0.195.0: desce na vertical, com o tê); ~~tês de 45° com forma de Y~~ (0.200.0: forquilhas nos ramais de esgoto).
2. ~~**AVAC:** condutas redondas e retangulares, terminais~~ (0.138.0) ~~e equipamentos (`IfcAirTerminal`, `IfcUnitaryEquipment`)~~ (0.139.0). Restos: ~~tubagem de refrigerante~~ (0.196.0); ~~curvas de conduta em S quando a descida não cabe~~ (0.197.0).
3. **Equipamentos com conectores** (~~água, esgoto~~ (0.140.0: louças), gás, elétrica, ~~AVAC~~ (0.139.0)):
   ~~ligar à rede, ramal automático~~ (0.142.0: água e esgoto), ~~zonas livres~~ (0.140.0). Sistemas com cores (0.141.0). Restos: ~~gás e elétrica (no passo 4)~~ (0.198.0: aparelhos ligados à rede de gás, alimentação e circuitos); ~~o ramal ainda não contorna obstáculos~~ (0.199.0: pilares e sapatas isoladas, curvas em esquadria).
4. **Elétrica:**
   - ~~pontos: tomadas, interruptores, luminárias, caixas, quadros~~ (0.143.0; as luminárias desde a 0.119.0);
   - ~~perfis por tipo de sala~~ (0.145.0);
   - ~~opções de iluminação, tomadas e interruptores, com pré-visualização~~ (0.145.0);
   - ~~circuitos e cálculo~~ (0.144.0; e o quadro de cargas);
   - ~~canalizações e ligação ao quadro~~ (0.146.0);
   - ~~validação, quadro de cargas e quantidades~~ (0.147.0; o quadro de cargas na 0.144.0). **Passo 4 completo.**

   Classes IFC: `IfcOutlet`, `IfcSwitchingDevice`, `IfcLightFixture`, `IfcElectricDistributionBoard`,
   `IfcJunctionBox`, `IfcCableCarrierSegment`, `IfcDistributionCircuit`.
5. ~~**Propostas automáticas** de abastecimento, drenagem e elétrica a partir das salas e dos aparelhos (removíveis)~~ (0.145.0 elétrica, 0.148.0 águas e esgotos).
6. ~~**Coordenação:** deteção de conflitos entre disciplinas, estados, relatório e notas BCF~~ (0.149.0). **Fase 6 completa.**

### Fase 7 — Conceito e terreno (M)
1. ~~**Primitivas:** círculo (0.150.0), arco (0.151.0), offset (0.152.0), espelho (0.108.0), escala (0.153.0) — com medidas escritas e snaps.~~
   Fica para depois: ~~o offset de faces côncavas (uma face em L), e escalar a partir do centro (com Ctrl, como nos programas de modelação 3D)~~ (0.206.0).
2. ~~**Imagem de fundo:** importar, calibrar a escala com uma medida conhecida, bloquear~~ (0.154.0).
   Fica para depois: ~~a imagem nas folhas (PDF) e no DXF~~ (0.207.0; no DXF, o contorno e o nome); ~~uma imagem numa fachada (vertical)~~ (0.208.0: Pôr numa fachada); ~~recortar a imagem~~ (0.209.0). **Fase 7 sem restos.**
3. **Topografia:**
   - ~~pontos (0.155.0) ou DXF (0.156.0) → terreno, com curvas de nível (0.155.0)~~;
   - ~~plataformas~~ (0.157.0);
   - ~~corte e aterro~~ (0.157.0);
   - ~~cores de inclinação e cotas pontuais~~ (0.156.0). **Fase 7 completa** (0.157.0).

   Classes IFC: `IfcSite`, `IfcGeographicElement` TERRAIN.
   Fica para depois:
   - ~~as cores de inclinação nas folhas (PDF), com a legenda~~ (0.201.0);
   - ~~o valor escrito nas curvas mestras~~ (0.202.0: no papel, no DXF e no ecrã);
   - ~~o pé dos taludes desenhado na planta (a linha onde encontram o terreno, com os traços de talude)~~ (0.203.0);
   - ~~editar o contorno de uma plataforma já feita (hoje apaga-se e faz-se outra)~~ (0.204.0: Editar plataforma);
   - ~~rampas de acesso entre plataformas~~ (0.205.0: Rampa de acesso). **Topografia sem restos.**

### Fase 8 — Importação e levantamento (M)
1. ~~**DXF → modelo:** analisar layers e blocos, pré-visualizar (0.158.0: o DXF ligado, por camadas, com snaps),
   gerar paredes (0.159.0), vãos e mobiliário; guardar o perfil de mapeamento (0.160.0).~~
   Fica para depois: ~~paredes curvas (arcos duplos)~~ (0.210.0); ~~pilares (retângulos e círculos fechados)~~ (0.211.0); ~~a altura dos vãos lida
   de textos do desenho~~ (0.212.0); ~~o DWG~~ (0.286.0: pelo ODA File Converter, autorizado pelo dono — o
   DWG convertido em DXF).
2. ~~**Nuvem de pontos → BIM:** (0.161.0: a nuvem ligada, em XYZ / PLY / LAS, às fatias nas plantas) detetar planos,
   reconstruir, aparar, ortogonalizar, converter em paredes e lajes~~ (0.162.0).
   Fica para depois: ~~os vãos (portas e janelas) lidos na nuvem~~ (0.213.0); ~~vários pisos de uma vez~~ (0.214.0); ~~paredes curvas~~ (0.215.0); ~~o LAZ e o
   E57~~ (0.284.0: com o laspy/lazrs e o pye57, autorizados pelo dono).
3. ~~Gaussian splat (exportação para apresentação) — no fim.~~ (0.176.0: o modelo em splats, num PLY para os
   visualizadores no navegador.) **Fase 8 completa.**
   Fica para depois: splats a partir de fotografias (precisa de treino com placa gráfica); ~~ou da nuvem de pontos~~
   (0.216.0: ponto a ponto, sem treino).

### Fase 9 — Cálculo estrutural pelos Eurocódigos (G, várias versões)
1. ~~**Modelo analítico** derivado do físico (`IfcStructuralAnalysisModel`); validação com lista de problemas~~ (0.163.0).
2. ~~**Ações:** materiais, vento, sismo, cargas, solo~~ (0.164.0).
   Fica para depois: ~~a neve~~ (0.217.0); ~~o uso por laje (hoje é um para os pisos e outro para a cobertura)~~
   (0.218.0); ~~confirmar as
   categorias de terreno do vento no Anexo Nacional~~ (0.219.0).
3. ~~**Análise:** pórtico 2D, modelo global 3D; caminho das cargas~~ (0.165.0: o modelo global 3D, que contém o 2D).
   Fica para depois: ~~os diagramas de esforços desenhados no modelo~~ (0.220.0: os momentos); ~~as lajes como cascas~~ (0.223.0: triângulos DKT); ~~a 2.ª ordem~~ (0.222.0: o θ do EC8); ~~os
   resultados no IFC (`IfcStructuralResultGroup`)~~ (0.221.0).
4. ~~**Verificação EC2;** betão armado; armaduras (`IfcReinforcingBar`) e listas de fabrico~~ (0.166.0).
   Fica para depois: ~~a armadura superior das lajes sobre os apoios~~ (0.224.0: sobre as vigas); ~~a armadura de pele e a segunda camada~~ (0.226.0: a segunda camada; a pele avisada, a área por confirmar); ~~os
   pilares circulares e em L/T~~ (0.227.0); ~~as sapatas corridas e os maciços de estacas~~ (0.228.0); ~~os pormenores de emendas~~ (0.230.0) ~~e dispensas
   de varões (hoje inteiros de ponta a ponta)~~ (0.229.0: as dispensas); ~~as armaduras no piso tipo~~ (0.231.0: a do mais esforçado); ~~ligar a armadura ao elemento também por
   `IfcRelAggregates`~~ (0.285.0: o dono escolheu — como a «peça de betonagem» dos programas de estruturas metálicas).
5. ~~**Desenhos estruturais,**~~ (0.168.0) ~~quantidades, memória de cálculo~~ (0.167.0). **Fase 9 completa**
   (0.168.0).
   Fica para depois: ~~as cotas nos desenhos de armaduras~~ (0.232.0); ~~os cortes a uma escala própria (hoje ampliados no mesmo
   desenho)~~ (0.234.0); ~~os pormenores tipo (nós viga-pilar, emendas)~~ (0.237.0); ~~a planta de estrutura vista de baixo (a cofragem
   refletida)~~ (0.235.0); ~~as etiquetas à mão (mudar de sítio)~~ (0.238.0); ~~as marcas dos cortes nos alçados (por onde passa o A–A)~~ (0.236.0);
   ~~a memória de cálculo com os desenhos~~ (0.233.0).

Esta fase depende muito do código do addon (decisão 3).

### Fase 10 — Design e fabrico (M)
1. **Mobiliário paramétrico:** ~~blocos~~ (0.169.0: módulos inferior, superior e coluna), ~~cozinhas em L/U~~
   (0.170.0), ~~divisões~~ (0.172.0, e o roupeiro), ~~fachadas, puxadores~~, ~~bancada~~ (0.170.0), ~~rodapé~~,
   ~~equipamentos e gás~~ (0.171.0), ~~lista de corte~~ (0.169.0).
   Fica para depois: ~~módulos de canto (cegos, em L, carrossel)~~ (0.239.0: cegos; 0.240.0: em L e carrossel); ~~compartimentos de larguras diferentes, arrastados~~ (0.244.0);
   ~~portas de correr~~ (0.241.0); ~~o forno numa coluna~~ (0.242.0); ~~as frentes com outro material e cor~~ (0.243.0: no IFC e na lista de corte; no ecrã, a cor do móvel); as dobradiças e corrediças pela
   marca.
   Por rever: comparar com o `tools/furniture` do addon quando o disco D: voltar.
2. ~~**Superfícies**~~ (0.175.0: onduladas, em costelas), ~~painéis perfurados~~ (0.173.0), ~~Profile Pen~~
   (0.174.0: rodapé, sanca, friso, cimalha), ~~ripado~~ (0.173.0, e o canelado), ~~com exportação para fabrico~~
   (0.173.0: o DXF dos painéis, com os furos, e das ripas; 0.174.0: as peças dos perfis com as esquadrias; 0.175.0:
   o contorno de cada costela). **Fase 10 completa.**
   Fica para depois: ~~um perfil desenhado pelo utilizador (uma face do Conceito como secção)~~ (0.245.0).
   Por rever: comparar com o addon quando o disco D: voltar — em especial o que eram as «Superfícies».

### Interface — os 8 painéis (proposta do dono do projeto, 2026-10-25)
A «Ficha técnica dos 8 painéis da interface» (versão conceptual 1.0) passa à frente dos restos das fases. Faz-se
por etapas, sem mudar o motor de modelação nem as funções que já existem:
1. ~~**Cabeçalho (1) e faixa de ferramentas (2):** as disciplinas (Início, Modelagem, Arquitetura, Estrutura,
   Instalações, Terreno, Anotar, Massa e Estudos, Visualizar, Gerenciar, Render, Colaborar) em vez dos ambientes;
   as ferramentas com ícone e nome; os menus passam para as disciplinas~~ (0.182.0). ~~Barra de título própria com Novo, Abrir,
   Gravar, Desfazer, Refazer, Sincronizar, Tema e Ajuda, e os ícones das ferramentas principais redesenhados~~ (0.751.0).
2. ~~**Parâmetros contextuais (3):** o novo aspeto da barra (que já muda com a ferramenta)~~ (0.183.0: o ícone e o
   nome da ferramenta, os campos com rebordo, a validação a vermelho, a roda dentada do tipo em uso).
3. ~~**Barra compacta (4) e Navegador do Projeto (5):** os módulos (Projeto, Biblioteca, Materiais, Ambientes,
   Folhas, Quantitativos, Configurações), o navegador com pesquisa; os Pavimentos e as Regras gráficas como
   módulos~~ (0.184.0).
4. ~~**Propriedades (7):** grupos recolhíveis, pesquisa, o tipo em cima, instância e tipo distinguidos, o Navegador
   de Materiais~~ (0.185.0). ~~As propriedades comuns de vários elementos selecionados, editáveis em conjunto~~
   (0.187.0).
5. ~~**Rodapé (8):** a navegação (já lá está desde a 0.182.0), a escala, as unidades, a grelha, o estilo visual e o
   piso ativo~~ (0.186.0: mais a orientação). As unidades são do utilizador; se o dono as quiser por projeto,
   guardam-se com o projeto.

### Guardas-corpos profissionais (pedido do dono do projeto, 2026-10-26)
«Quero uma ferramenta poderosa onde podemos criar tipos variados de guarda-corpo» (com imagens de referência:
barras, cabos, vidro com grampos e encastrado, malha, ziguezague, corrimão de madeira):
1. ~~Tipos de guarda (IfcRailingType): corrimão, prumos e chapas de base, enchimento (barras, travessas, cabos, vidro
   com grampos, vidro encastrado, chapa, malha, ziguezague), travessa inferior, corrimão de apoio, materiais; dez
   tipos feitos~~ (0.258.0).
2. ~~As cores dos materiais de cada peça no 3D (madeira, vidro, inox, aço preto)~~ (0.259.0; o vidro ainda opaco).
3. ~~O editor de tipos de guarda, com pré-visualização: criar, duplicar, mudar e apagar tipos~~ (0.260.0).
4. ~~Guardas de escada contínuas: nos patamares, prumos a prumo nos lanços~~ (0.261.0); ~~prolongamentos e remates nas
   pontas~~ (0.282.0: as medidas do DL 163/2006, anexo 2.4.9 — um cobertor na base, inclinado, 0,30 m no topo, de nível
   —, as pontas viradas para o piso).

### Telhados por blocos (pedido do dono do projeto, 2026-10-26)
«Vamos deixar o telhado simples por face, e vamos adicionar essa outra possibilidade de telhado por bloco», como no
ArqSynth Modeler (formas complexas que de outra forma não se conseguem):
1. ~~Coberturas por blocos: retângulos com águas por lado, juntos pela envolvente de cima; a ferramenta Cobertura →
   Por blocos~~ (0.262.0).
2. ~~Editor de blocos: por lado, água ou empena, inclinação e beirado; mover, rodar, apagar e duplicar blocos~~ (0.263.0).
3. ~~Pegas para esticar os blocos na planta e no 3D (como o `roof_block_stretch` do addon)~~ (0.264.0).
4. ~~Arestas classificadas e medições: comprimentos de beirado, cumeeira, rincão e laró (como o `roof_frame_model` do
   addon), nas Propriedades e nas tabelas~~ (0.265.0).
5. ~~Coberturas assentes nas paredes (todas, não só as por blocos)~~ (0.275.0): hoje o topo da cobertura passa pela aresta de fora
   do topo da parede, e essa aresta vê-se como uma linha na água. Assentar a face de baixo na parede, como os programas BIM profissionais.
   A ajuda dos programas BIM profissionais diz que a altura «onde a parede e a cobertura se encontram» (Plate Offset from Base) se mede
   pela face de dentro da parede com «Rafter» e pela de fora com «Truss». (2026-10-28: o dono deixou a escolha ao
   programa — face de dentro, «Rafter»: sem folga nem linha, sem precisar de ligar o topo.)
6. ~~Madeiramento (pedido do dono, 2026-10-28), a partir das águas e das arestas classificadas, como a fase R2 do
   addon (roof_carpentry): frechal nos beirados, fileira nas cumeeiras, varas de rincão e de laró, terças (vão do
   caibro até 1,50 m), caibros a 0,50 m e ripas à galga da telha, com as medidas do addon por omissão (8×16, 5×6,
   5×1,5 cm); no IFC, peças IfcMember da cobertura~~ (0.276.0).
7. ~~Madeiramento: as medidas e os afastamentos escolhidos numa janela (secções, caibros, galga, vão das terças) e a
   tabela de madeira (peças, comprimentos, volume por tipo) nas Tabelas~~ (0.277.0).

### Telhas (o «telhado realista» do addon, fase R3; o dono: «vai por ordem», 2026-10-28)
1. ~~As telhas do addon (marselha, colonial, plana) assentes nas águas: fiadas à galga, colunas à largura
   útil, cortadas nos rincões, larós, cumeeiras e empenas, telhas de cumeeira; no IFC, um IfcCovering ROOFING com a telha
   guardada uma vez e repetida (IfcMappedItem)~~ (0.279.0).
2. ~~Chapas e painéis (a chapa ondulada e o painel sanduíche do addon): por colunas à largura útil, ao comprimento da
   água, divididos pelo comprimento de fabrico~~ (0.280.0; e nenhum triângulo descoberto junto aos rincões).
3. ~~A telha do utilizador: uma forma própria (um componente) com a largura útil, a galga e o peso do fabricante, como
   o «Registar telha» do addon~~ (0.281.0). **Telhas completas.**

### Motor de portas e janelas (pedido do dono, 2026-10-28: «motor gerador de portas e janelas avançado»)
O addon não tinha gerador de caixilharia; este é novo. Cada tipo de porta ou janela é um desenho: um aro à volta de
linhas de células, e cada célula é uma folha que abre de uma maneira (ou um fixo), com vidro ou painel cego.
1. ~~Motor de base: o desenho (linhas e células com abertura e enchimento; aro, folhas, montantes e travessas, vidro)
   dá o corpo 3D em peças com o seu material, o símbolo em planta e os nomes do IFC (OperationType / PartitioningType,
   IfcDoorLiningProperties / IfcWindowLiningProperties, propriedades das folhas). O desenho fica guardado no tipo e as
   portas e janelas do catálogo são feitas por ele. Corrigir a bandeira que se perdia ao inverter as dobradiças e o
   aro de 10 cm que as janelas ganhavam ao mexer~~ (0.288.0; e as guarnições das portas, que já existiam).
2. ~~O gerador nas mãos do utilizador: uma janela com o alçado desenhado ao vivo, a grelha editável (dividir e juntar
   células, medidas, abertura e enchimento de cada uma) e uma biblioteca de modelos prontos. Espelhar também as
   janelas que não são simétricas (oscilobatente à esquerda passa a à direita)~~ (0.289.0).
3. ~~Guarnições à escolha, soleira e peitoril com pingadeira, puxadores e dobradiças desenhados~~ (0.290.0; e virar a
   janela de lado nas Propriedades, para o peitoril ficar para fora).
4. ~~Estores e persianas (caixa e lâminas), mosquiteiros, grades~~ (0.291.0: o estore de enrolar; as portadas de
   lâminas ficam para quando o dono as pedir).
5. ~~Os símbolos de abertura nos alçados (o triângulo da folha)~~ (0.292.0) ~~e o mapa de vãos nas folhas~~ (0.293.0).
6. ~~Vãos em arco (de volta inteira, abatido, ogival)~~ (0.294.0). **Motor de portas e janelas completo.** Ficam para
   quando o dono pedir: portadas de lâminas, folhas em arco (com a travessa curva), pôr sozinho o peitoril para o lado
   de fora (pelo IsExternal da parede).

Pedido do dono, 2026-10-29 («avance com esses»):

7. ~~Portadas de lâminas: uma ou duas folhas por fora da caixilharia, fechadas no vão à face da parede ou abertas
   (rebatidas sobre a parede), com aro e lâminas inclinadas; cortadas pelo arco num vão em arco~~ (0.295.0).
8. ~~Folhas de abrir dentro do arco, com a travessa de cima curva numa só peça~~ (0.296.0).
9. ~~O peitoril para o lado de fora sozinho: a janela posta numa parede exterior (IsExternal) fica virada com o peitoril
   para o lado de fora do edifício, e volta a virar-se quando as paredes mudam; virada à mão, fica como o utilizador a
   deixou~~ (0.297.0).

### Modificadores de paredes e a fita por disciplinas (pedido do dono do projeto, 2026-10-29)
«Vamos criar os modificadores de paredes e colocá-los na barra de ferramentas. Aliás, a barra de ferramentas
precisa de uma atenção especial: organizar de acordo com as disciplinas e de forma lógica do fluxo de trabalho em
BIM.» Medido antes: a 1280 px, metade das ferramentas de cada disciplina ficava escondida na seta » (na Arquitetura,
a cobertura, as salas, o mobiliário e as ferramentas das paredes) e os separadores já não cabiam no cabeçalho.
1. ~~**A fita nova:**~~ (0.298.0)
   - as disciplinas pela ordem do trabalho: Início · Modelagem (desenhar e modificar, em qualquer fase) · Gerenciar
     (preparar o projeto) · Massa e Estudos · Terreno · Arquitetura · Estrutura · Instalações · Colaborar
     (coordenar) · Anotar · Visualizar · Render;
   - em cada disciplina, painéis com nome (como nos programas BIM profissionais), pela ordem em que se usam;
   - botões grandes para as ferramentas principais e colunas de três botões pequenos para as outras;
   - quando a janela é estreita, os painéis da direita recolhem-se num botão com o nome do painel e as suas
     ferramentas, em vez de as esconder;
   - o separador **«Modificar | Paredes»** (como nos programas BIM profissionais) aparece sozinho quando se selecionam paredes, com todos
     os modificadores, e desaparece quando a seleção se esvazia. Também: repor o perfil e desligar o topo.
2. ~~Virar a parede~~ (0.299.0) (o interior e o exterior trocam: as camadas passam para o outro lado) e voltar a ligar as pontas
   soltas.
3. ~~Dividir com folga, e aparar / estender até um limite (uma parede ou várias de uma vez)~~ (0.300.0).
4. ~~Junções de paredes: num canto, meia-esquadria ou topo a topo, e qual das paredes passa~~ (0.301.0).
5. ~~Ligar a base (a uma laje ou sapata por baixo) e desligar o topo e a base~~ (0.302.0; o topo, 0.298.0).
6. ~~Abertura na parede: um retângulo desenhado na face da parede, sem porta nem janela~~ (0.303.0).
7. ~~Rodapé, sanca, friso ou cimalha na parede~~ (0.304.0): o perfil corrido preso à face de uma parede, que a acompanha quando
   ela muda, cortado nas portas.
8. ~~Ranhura: um friso rebaixado na face de uma parede, horizontal ou vertical, que a acompanha~~ (0.305.0).

### Caixilho Studio (pedido do dono do projeto, 2026-10-29)
«Verifiquei o gerador de porta e janela, mas não gostei. Fiz este protótipo e quero que implemente» (o protótipo
«Caixilho Studio — editor visual», HTML):
1. ~~O núcleo por colunas: os montantes a toda a altura e as travessas por coluna (ligadas ou não); um enchimento
   por painel — vidro, vidro fosco, painel opaco, madeira, veneziana; os sistemas (alumínio, PVC, madeira, aço) e as
   cores do perfil (grafite, branco, bronze, madeira natural) como materiais~~ (0.306.0).
2. ~~O Caixilho Studio no lugar do gerador: o vão à escala, montantes e travessas arrastados, cotas editáveis com
   contas, o cartão do painel, vistas exterior e interior, vários vãos em separadores, modelos de arranque,
   «Inserir no modelo»; o resto do gerador em «Mais opções…»~~ (0.307.0).
3. ~~«O tema deve ser coerente: quando criarmos o tema escuro vai ser assim, mas agora o tema é claro» — o Studio nas
   cores claras do programa; as do protótipo guardadas como tema escuro~~ (0.308.0).
4. ~~«Tem parâmetros para igualar todas as divisões? Caso não, faça» — «Larguras iguais» e «Alturas iguais» como
   parâmetros do tipo (mantidos ao pôr e tirar montantes e travessas e ao mudar o tamanho; guardados no IFC),
   «Igualar tudo»~~ (0.309.0).

### Modelação como nos programas de modelação 3D (pedido do dono do projeto, 2026-10-29)
«Construí um retângulo, fiz o offset, mas o push/pull negativo criou um sólido, e as partes são selecionadas todas
juntas; não consigo selecionar apenas uma face. Isso não está a ser semelhante aos programas de modelação 3D» e «quando usar o push/pull
com Control ligado, ele deve criar um sólido independentemente da direção»:
1. ~~Um clique escolhe só a face de um esboço (dois: com as arestas; três: o esboço inteiro); Delete, Mover e Rodar
   na face sozinha; o Push/Pull tira a face do sítio (um rebaixo aberto); Ctrl, «Criar sólido», deixa a face de
   partida e faz um sólido fechado para cima ou para baixo~~ (0.310.0).
2. ~~Push/Pull em várias faces escolhidas ao mesmo tempo, na mesma direção («que ele possa extrudir na mesma direção
   várias faces selecionadas»): a mesma distância para todas, as que se tocam como uma peça, um só passo~~ (0.311.0).

### Desenho livre como nos programas de modelação 3D (pedido do dono do projeto, 2026-11-03)
«A parte de modelagem livre precisa melhorar, para assemelhar aos programas de modelação 3D. Não consigo selecionar uma linha, copiar,
ou usar o offset. Preciso de ferramenta de arco nesse grupo, linha livre, curvas de Bézier.» O que havia: um clique
numa linha escolhia a cadeia inteira (as linhas desenhadas de seguida), o Copiar levava-a toda, o Offset só aceitava
faces e uma face escolhida sozinha não se copiava; os arcos só com o Tab da Linha.
1. ~~**Uma linha sozinha, como nos programas de modelação 3D:** um clique escolhe só a linha clicada (um arco, uma curva: inteiros); dois
   cliques, a cadeia; três, tudo o que está ligado. Apagar, Mover, Rodar, Copiar, Matriz e Ctrl+C / Ctrl+V nela; as
   linhas ligadas às pontas acompanham quando ela se move. As faces escolhidas sozinhas também se copiam~~ (0.373.0).
2. ~~**Offset de linhas:** um clique numa linha (ou as linhas escolhidas) e o rato — ou a distância digitada — fazem a
   paralela da cadeia no seu plano, cantos vivos; num arco, o arco concêntrico~~ (0.373.0).
3. ~~**Arco (A) no painel Desenhar:** dois pontos e a flecha (o arco dos programas de modelação 3D), centro e ângulo, três pontos, e
   setor (fecha a face); o raio, a flecha ou o ângulo digitados; os segmentos à escolha. Um arco que fecha um contorno
   com outras linhas faz a face, como nos programas de modelação 3D — também linhas de cadeias diferentes~~ (0.373.0; a Linha também
   fecha com outras cadeias; pegas e Propriedades do arco).
4. ~~**Linha livre (à mão):** arrastar desenha a curva, simplificada; fechada, faz a face~~ (0.373.0).
5. ~~**Curvas de Bézier:** clique = ponto de canto, arrastar = ponto com tangentes (como nos programas de desenho vetorial); Enter acaba,
   no primeiro ponto fecha; escolhida, as pegas dos pontos e das tangentes mudam-lhe a forma~~ (0.373.0).

### Modelos da suite — «Arquivo Modelo» (pedido do dono do projeto, 2026-11-04)
«Criar um sistema de Arquivo Modelo (template) que define as configurações iniciais de cada projeto novo, guarda os
modelos numa biblioteca partilhada legível pelos outros programas da suite, e permite guardar um modelo como PADRÃO.»
Por fases, parando no fim de cada uma para o dono testar:
1. ~~TemplateManager (ler, gravar, validar) e modelo de fábrica~~ (0.393.0: `arqsynth_templates/`, «ArqSynth Padrão»,
   `Modelos - verificar.bat`).
2. Carregar o padrão no arranque e em «Novo Projeto»: aplicá-lo ao projeto novo (unidades, IfcProject/Site/Building,
   pisos, tipos, materiais, estilos, interface), nunca a um projeto que se abre; guardar no projeto o modelo usado
   (nome + versão); avisar do que veio do de fábrica.
3. Gestor de Modelos (janela): lista com ★, aplicar ao projeto atual, guardar a configuração atual como modelo,
   atualizar, definir padrão, repor fábrica, abrir a pasta, duplicar, mudar o nome, apagar; Ficheiro ▸ «Guardar como
   Modelo…» e «Definir configuração atual como padrão»; escolher o modelo na página inicial / Novo Projeto.
4. Importar / exportar (partilhar com colegas) e a partilha com os outros programas da suite.

### Arcos e curvas no perfil da parede (pedido do dono do projeto, 2026-11-04)
«Na edição do perfil da parede preciso de mais controlo para poder criar arcos ou curva Bézier.»
1. ~~Cada lado do perfil reto, em arco (por um ponto de passagem) ou em curva de Bézier (pelas tangentes), escolhido
   na barra da edição do perfil (Tab), com pegas para o ponto do arco e as tangentes; gravado no IFC, liso, a esticar
   com a parede~~ (0.375.0).

### Ferramentas de arquitetura do addon e os temas do estudo (pedido do dono do projeto, 2026-11-03)
«Gostaria que criasse mais ferramentas de arquitetura para corresponder ao que existe num programa de modelação 3D de acordo com o
inventário de ferramentas na pasta raiz. Depois crie os temas de acordo com o estudo em html na pasta raiz.» O
inventário é `D:\BIM\# Inventário de ferramentas — ArqSy.txt` (ArqSynth Modeler 1.1); o estudo,
`C:\BIM\proposta-interface-arqsynth.html` (a fita de Arquitetura e cinco paletas). Já havia: paredes por linha,
retângulo, arco, círculo e face (escondidas na barra de contexto), lajes também pela varinha mágica, coberturas por
blocos, pelas paredes e por face, telhas e madeiramento, escadas reta/L/U/V/caracol, rampas, guarda-corpos por
caminho, vazio e escada, forros, revestimentos (também ripado e perfurado), nichos pelo Push/Pull, ambientes por
clique dentro das paredes. Falta, pela ordem do estudo:
1. ~~**A fita de Arquitetura do estudo:** Paredes — Parede, Parede cortina e, à vista, Retangular, Circular, Arco, Por
   face e Varinha mágica; Aberturas — Porta, Janela, Abertura na parede, Abertura na cobertura, Nicho; Pisos e
   coberturas — Laje, Cobertura, Piso, Forro, Calha; Circulação — Escada, Rampa, Elevador, Guarda-corpo; Ambientes —
   Ambiente, Separador, Identificar, Áreas. O que já lá estava (caixilho, revestimentos, perfis, móveis) continua~~
   (0.374.0).
2. ~~**Parede pela varinha mágica** (o `wall_magic_wand` do addon): arrastar uma janela sobre duas linhas paralelas de
   um desenho (DWG/DXF ligado, linhas de esboço) faz a parede entre elas, a espessura medida~~ (0.374.0).
3. ~~**Nicho:** um clique na face de uma parede faz um nicho (largura, altura, profundidade, peitoril) — o rebaixo
   IFC que o Push/Pull já fazia, agora direto~~ (0.374.0).
4. ~~**Piso:** o revestimento de piso de um ambiente (clique dentro) ou de um polígono — IfcCovering FLOORING, com
   espessura e material, nas quantidades~~ (0.374.0).
5. ~~**Calha:** num beirado da cobertura, a calha ao longo dele~~ (0.374.0, uma caixa em U de alumínio);
   ~~a meia-cana e o tubo de queda~~ (0.438.0: Secção e Tubos de queda na barra e nas Propriedades; fica por fazer o
   cotovelo do tubo até à parede).
6. ~~**Elevador:** a caixa e a cabina (IfcTransportElement ELEVATOR) em planta, por pavimentos~~ (0.374.0, a frente
   aberta); ~~as portas de patamar e abrir as lajes por cima sozinho~~ (0.439.0).
7. ~~**Ambientes — Separador, Identificar, Áreas:** linhas que separam ambientes sem paredes (contam como limite);
   identificar todos os espaços fechados do pavimento de uma vez; as áreas (útil e bruta) do pavimento~~ (0.374.0).
8. ~~**Guarda de vão:** o guarda-corpo dentro de uma porta ou janela escolhida (de batente a batente)~~ (0.374.0).
9. ~~**Temas do estudo:** as paletas Bege, Areia, Pedra, Escuro e Grafite (nove cores: barra e fundo, fita, painéis,
   cabeçalhos, destaque, texto, área de desenho, divisórias, campos) em Visualizar ▸ Tema, e «Explorar cores» para
   as afinar e guardar, como no estudo~~ (0.374.0).
10. **Do inventário, ainda por fazer** (fora da fita do estudo): ~~escadas a colocar já feitas (arrastar a escada
    pronta)~~ (0.435.0: Escada ▸ Colocar ▸ Pronta — a escada presa ao rato, R roda, Espaço o ponto do 1.º degrau),
    ~~pisos com declive por vértice~~ (0.433.0: o grupo Declive nas Propriedades — lado alto e %, a altura de cada
    canto, Pôr plana; corpo de triângulos no IFC), ~~fachada de vidro em arco e por face~~ (0.436.0: Parede cortina ▸
    Forma ▸ Arco — três cliques — e Por face — o retângulo de pé da face, por fora dela), ~~Steel/Wood frame~~ (0.437.0:
    Propriedades da parede ▸ Estrutura leve — guias, montantes, ombreiras, vergas, peitoris, travamentos no núcleo,
    refeita quando a parede muda; ficam por fazer as placas por face como peças e a estrutura nas listas), ~~mobiliário
    solto de catálogo~~ (0.440.0, «Sim, peças próprias»: Mobiliário ▸ Mobiliário solto — 14 peças paramétricas do
    próprio programa, por divisão, R/Espaço, cores por parte, peça no topo das Propriedades; o catálogo do addon usa
    ficheiros .blend de terceiros, que não vêm),
    ~~o «W + letra» das paredes~~ (0.432.0: W e, em 1,25 s, a letra do comando; L novo — as paredes ligadas), ~~ripado
    como ferramenta própria~~ (0.434.0: Acabamentos ▸ Ripado — clique na face ou retângulo, moldura, ripas de fixação,
    lista de corte; ~~o ripado solto, sem parede — divisória ou brise~~ — 0.441.0: Acabamentos ▸ Ripado solto, dois
    cliques).
    ~~Painel perfurado como ferramenta própria~~ (0.389.0:
    furos redondos/quadrados, malha reta/45°, placas com junta, imagem, retângulo na face). ~~Cobertura orgânica~~
    (0.390.0: cúpula/abóbada/onda tiradas do contorno; casca, gridshell, envidraçada, pérgola curva; aro e apoios).
    ~~Da cobertura orgânica fica por fazer: o loft entre 2+ curvas e a superfície por 4 bordos (o addon tem), nós
    desenhados nos cruzamentos das barras~~ — substituída (o dono: «não é isso que eu quero… estude a superfície
    paramétrica»; «não chamaria cobertura») pela **Superfície paramétrica** (0.395.0): ver a secção abaixo.

### Superfície paramétrica (pedido do dono do projeto, 2026-11-04)
O conceito do addon (`EXEMPLOS DO ADDON\tools\surfaces`): forma primeiro (curvas do modelo → loft, 4 bordos,
revolução, extrusão, varrimento, tampa, fórmula; modificadores), construção depois (casca, nervuras, ripas,
entrelaçado, gridshell, anel de bordo, pilares, painéis com caixilho/abertura/perfuração, vidro spider), a seguir as
curvas quando mudam; o Uso escolhe a classe IFC (estrutura, cobertura, fachada, pala).
1. ~~Motor, construção, elemento, ferramenta, Propriedades, ligação às curvas, Anel de controlo, lista de peças,
   definição .arqsurf~~ (0.395.0).
2. **Por fazer, do addon:** «Superfície esculpível» (4 secções Bézier já em loft, para editar à mão), biblioteca de
   definições (guardar/usar com outras curvas), curvas de expressão desenhadas na ferramenta, «Mapa de peças» numa
   folha, painel a CNC (a chapa plana de uma célula, como o painel perfurado), números de peça (P001, N001) na vista.
3. **Por fazer, além do addon** (o estudo aponta): apoios interiores e form-finding (pontos fixos no solver da
   membrana; densidade de forças para gridshells), aberturas/óculos na superfície, pilares em árvore, mapas de
   planaridade/inclinação/curvatura, camadas da cobertura (isolamento, impermeabilização) e caleiras nos pontos baixos.

### Portas e janelas limpas (pedido do dono do projeto, 2026-10-30)
«Quero que as linhas de junções das peças não apareçam, para que portas e janelas fiquem mais limpas» (com capturas
dos cantos do aro, das folhas e das guarnições marcados):
1. ~~O aro, cada folha, as guarnições, o peitoril, as portadas e o mosquiteiro, cada um uma superfície só, sem linhas
   onde as peças se encontram; fica a linha à volta de cada folha~~ (0.312.0).
2. ~~O tipo no cabeçalho das Propriedades, em todos os elementos com tipo («colocar o botão do tipo no cabeçalho e
   com lista com miniatura dos vãos», «para todos os elementos»): uma lista com a miniatura de cada tipo; as mesmas
   miniaturas na barra de cima e no editor de tipos~~ (0.313.0).

### Gráficos dos materiais e estilos de vista (pedido do dono do projeto, 2026-10-30)
«Programe mais camadas de desenvolvimento no gráfico final do projeto. Quero poder criar estilos de vistas com tramas
e sombreamentos. E para isso os materiais devem receber mais detalhes, de apresentação de superfície e cortes.» O que
já havia: a cor de cada material (o estilo de superfície no IFC), a trama de corte tirada da categoria do material e
o estilo gráfico do projeto (0.126: trama, cor, ângulo e afastamento por categoria; as penas); os quatro aspetos da
vista 3D (sombreado, linhas escondidas, arames, raio-X) e as arestas. Fica assim, passo a passo:
1. ~~**Os padrões e os gráficos de cada material, como nos programas BIM profissionais:** uma biblioteca de padrões feitos de famílias de
   linhas (traços e pontos), de desenho (medidos no papel: diagonal, cruzada, betão, areia, isolamento, terra,
   madeira…) e de modelo (medidos na obra: azulejo, tijolo à vista, pedra aparelhada, réguas, telha…). Cada material
   ganha a superfície (padrão de primeiro plano e de fundo, cada um com a sua cor; a cor de sombreamento; a
   transparência) e o corte (padrão de primeiro plano e de fundo, com cores; vazio = o do estilo gráfico do projeto
   pela categoria, como até aqui). Editados na janela dos materiais, com a amostra de cada um; gravados no IFC, para
   reabrir igual e ler noutro programa. As miniaturas dos tipos usam os padrões dos materiais~~ (0.314.0).
2. ~~**Os cortes no papel pelos materiais:** plantas, cortes, folhas e PDF pintam o corte de cada camada com o fundo e
   o primeiro plano do seu material; o estilo gráfico do projeto passa a ter os padrões novos por categoria~~
   (0.314.0).
3. ~~**Estilos de vista com nome:** criar, nomear, duplicar, editar e apagar (Visualizar ▸ Estilos de vista…): faces,
   cores, arestas e espessura, sombras, padrões de superfície, cortes e transparência. Os quatro aspetos de sempre
   ficam como estilos do programa, e juntam-se «Cores consistentes» e «Realista». Dão-se às vistas nas Propriedades,
   no botão do rodapé e nos modelos de vista; ficam com as vistas no ficheiro do projeto~~ (0.315.0).
4. ~~**O 3D pelo estilo:** as cores dos materiais, camada a camada (a pedra por fora, as camadas lado a lado no topo
   da parede); as cores sem luz; o vidro transparente; os padrões de superfície nas faces; as sombras do sol; arestas
   mais grossas~~ (0.315.0).
5. ~~**Os desenhos pelo estilo:** alçados, cortes, plantas e vistas 3D nas folhas e no PDF com as faces pintadas
   (sombreadas ou em cores consistentes), os padrões de superfície nas faces vistas e o corte como o estilo diz~~
   (0.315.0).


6. ~~**As sombras no papel e o sol à escolha** (o dono: «sim, faz»): as sombras projetadas pelo sol do estilo nos
   alçados, cortes, plantas e vistas 3D das folhas e do PDF; o sol de cada estilo por azimute e altura, ou calculado
   pelo local do terreno, pelo dia e pela hora~~ (0.316.0).

7. ~~**Os padrões de modelo alinhados à mão numa face** (como o «alinhar» dos programas BIM profissionais)~~ (0.332.0, decidido pelo dono a
   2026-11-01: Modificar ▸ Alinhar numa linha do padrão — desloca ou roda; guardado no elemento, acompanha-o).

### Tramas como sistema: no ecrã, criadas pelo projeto, por categoria (pedido do dono do projeto, 2026-10-30)
«As tramas ainda não são um sistema que permite criar muitos materiais, e não consigo colocar uma trama para um
elemento cortado e outra trama para a superfície projetada.» O que faltava: no ecrã, o corte das plantas e dos cortes
saía sempre escuro e as superfícies projetadas sem trama (as tramas só apareciam no PDF, e a da superfície só com um
estilo); os padrões eram uma lista fixa, sem como criar outros. Fica assim:
1. ~~**As tramas no ecrã:** nas plantas e nos cortes, o que é cortado mostra-se com o fundo e o primeiro plano de cada
   camada (do material, ou da categoria no estilo gráfico do projeto), como no papel e à escala da vista; as
   superfícies projetadas mostram a trama de superfície do seu material, também no estilo Sombreado~~ (0.317.0).
2. ~~**As superfícies projetadas no papel sem estilo:** os desenhos de sempre (linhas) também desenham a trama de
   superfície das faces vistas, escondida pelo que está à frente~~ (0.317.0).
3. ~~**Padrões do projeto:** uma janela para criar, duplicar, mudar e apagar padrões (de desenho ou de modelo; simples
   ou com várias famílias de linhas e traços), com a amostra; gravados no próprio IFC; nas listas dos materiais e do
   estilo gráfico~~ (0.318.0).
4. ~~**Tramas por categoria nos estilos de vista:** o corte e a superfície projetada de cada categoria (primeiro plano
   e fundo), por cima das dos materiais, no ecrã e no papel~~ (0.318.0).
5. ~~**Uma biblioteca de materiais maior**, por famílias, cada um com as suas tramas de corte e de superfície; a
   janela dos materiais por família e com pesquisa~~ (0.318.0).

6. ~~**Escolher a trama como nos programas BIM profissionais** (o dono: «ainda não consigo colocar uma trama na superfície e no corte; deveria
   ter opção nos 2 grupos para melhor intuição»): cada padrão um botão com a amostra; clicado, a janela com todas as
   tramas, «Nenhum», «Novo…» e «Editar…»; a amostra do grupo também a abre~~ (0.319.0).

7. ~~**As tramas também por elemento numa vista** (como «Substituir gráficos na vista ▸ Por elemento» dos programas BIM profissionais), além
   de por categoria~~ (0.331.0, decidido pelo dono a 2026-11-01: Visualizar ▸ Tramas por elemento e o botão direito
   do Selecionar; corte e superfície, só nessa vista, no ecrã e no papel).

### Junção automática pelo material (pedido do dono do projeto, 2026-10-30)
«Quero que os elementos com o mesmo material tenham uma junção automática: em corte ou em vista, as partes com o mesmo
material mantêm-se unidas e não aparecem linhas de junção.» O que se via (casa de ensaio: paredes em L, em T e em
fila, lajes): no ecrã, cada parede cortada com o seu contorno, uma linha em cada encontro; no papel, o contorno
grosso faltava nas faces de dentro das paredes e o reboco de uma parede atravessava o bloco da outra nos cantos; no
alçado e no 3D, uma linha (ou duas) onde duas paredes iguais se seguem. Como num programa BIM profissional (limpeza das junções pela
prioridade das camadas), sem mudar a forma de cada elemento no IFC — só o desenho:
1. ~~**O corte unido pelo material (papel e ecrã):** onde dois elementos se sobrepõem, fica a camada mais forte (o
   núcleo — a camada mais grossa — ganha aos acabamentos; empate: pilar, viga, laje, parede); nos cantos em L de
   paredes com camadas, as camadas dobram a esquina em meia-esquadria (o reboco de fora continua por fora, o bloco
   com o bloco, o reboco de dentro por dentro); numa parede que encosta a outra (T), o núcleo dela entra até ao
   núcleo da outra, cortando o reboco. Depois, o mesmo material junta-se num só: linha fina só onde o material
   muda, contorno grosso só à volta de tudo o que é cortado. No PDF, no DXF, nos detalhes e no ecrã (planta e
   corte), cada elemento continua escolhível pelo seu corte~~ (0.320.0).
2. ~~**As vistas sem linhas de junção (papel e ecrã):** num alçado, num corte (o que se vê para lá do plano), na
   vista 3D e nas folhas, a aresta de um elemento que fica no meio de uma face de outro, no mesmo plano e do mesmo
   material (duas paredes iguais seguidas, uma parede que continua outra no piso de cima), não se desenha; onde o
   material muda, a linha fica. No ecrã refaz-se só à volta do que muda (os vizinhos), sem percorrer o modelo~~
   (0.320.0; ao abrir um projeto, aos poucos depois de cada imagem).
3. ~~**Testes e capturas:** unitários (corte em L, T, sobreposição, pilar na parede, vistas), da janela e capturas
   de perto da casa de ensaio no ecrã e no papel~~ (0.320.0).

4. ~~**«Desunir» à mão dois elementos** (como «Unjoin Geometry» dos programas BIM profissionais)~~ (0.333.0, decidido pelo dono a
   2026-11-01: Modelagem ▸ Desunir / Unir geometria; a linha entre eles volta no corte e nas vistas).

5. ~~**A prioridade das camadas escolhida no tipo** (estrutura, substrato, isolamento, acabamento), em vez de só «a
   mais grossa é o núcleo»~~ (0.334.0, decidido pelo dono a 2026-11-01: a coluna Função no editor de tipos; no IFC4,
   Priority e Category de cada camada).

### Dados IFC em cada elemento (pedido do dono do projeto, 2026-10-26)
«Ao desenhar, cada elemento devia trazer uma categoria de dados de IFC e parâmetros correspondentes — seja telha,
porta, parede ou qualquer elemento. A filosofia deste aplicativo é ser o mais prático possível e diminuir o tempo de
modelagem.» As propriedades são as das tabelas do IFC4 da buildingSMART, que vêm com o IfcOpenShell; não se inventam
nomes.
1. ~~O conjunto comum completo de cada elemento (Pset_…Common da sua classe) nas Propriedades: as propriedades com
   valor e as vazias, prontas a preencher no sítio, sem diálogo, com os nomes em português. O que o programa sabe
   preenche-se sozinho ao desenhar e acompanha as mudanças: a Referência (o tipo) e os valores já conhecidos. O que
   o utilizador escreve à mão não volta a ser mudado pelo programa~~ (0.266.0).
2. ~~Exterior ou interior calculado: paredes no contorno do edifício, portas e janelas pela parede, coberturas,
   fachadas~~ (0.267.0).
3. ~~Dados do tipo: o que vale para todos os elementos de um tipo (fogo, acústica, U…) no próprio tipo (IfcWallType…),
   editável no editor de tipos; os elementos herdam e podem mudar o seu~~ (0.271.0).
4. ~~Transmissão térmica U das paredes, lajes e coberturas, pelas camadas (EN ISO 6946), para a
   ThermalTransmittance~~ (0.272.0).
5. ~~Verificação antes de entregar: a lista dos elementos com dados em falta, por classe~~ (0.273.0).

### Ligação à IA por MCP (pedido do dono do projeto, 2026-10-26)
«Também quero que o programa tenha bom MCP para poder ligar a IA e ser mais barato no uso de tokens.»
1. ~~Servidor MCP (stdio, JSON-RPC 2.0, só com a biblioteca padrão do Python, sem bibliotecas novas), sobre um
   ficheiro IFC e sem janela, com poucas ferramentas genéricas e descrições curtas: resumo do modelo; consulta com
   filtros, campos escolhidos e páginas, em texto de tabela e não em JSON comprido; descrição de um elemento; criar,
   mudar, apagar e desfazer; abrir e gravar~~ (0.268.0).
2. ~~Ligação à janela aberta: o programa escuta só no próprio computador (localhost, com uma chave). A IA trabalha no
   modelo aberto, à vista e com desfazer~~ (0.269.0).
3. ~~Instalação no Claude (Desktop e Code) e medida dos tokens de uma sessão típica~~ (0.270.0).
4. ~~Os dados IFC pelo MCP: o que falta, num resumo; os tipos em tabela e preenchidos numa só chamada~~ (0.274.0).

### O programa diz o que falta, onde se vê (análise pedida pelo dono do projeto, 2026-10-31)
«Testei algumas [ferramentas] mas não funcionaram; não sei se estou a usar errado ou se a ferramenta ainda não
funciona.» Medido antes, na 0.320: um teste automático carregou em cada botão da fita (187 comandos) no projeto
vazio, numa casa de ensaio e com as paredes escolhidas — 382 cliques. **Nenhum erro: todos respondem.** Mas 84 vezes
(50 comandos diferentes) a resposta foi um aviso ⚠ porque faltava alguma coisa antes — uma seleção, uma planta
aberta, eixos, salas, pilares —, e mais 8 ferramentas ligam-se só para dizer o que fazer primeiro. Esse aviso:
- aparece numa linha pequena no rodapé, à esquerda, e desaparece ao fim de 10 s;
- fica cortado pelo resto do rodapé (Pavimento, Medidas, navegação): a 1440 px lê-se «⚠ Ainda não há eixos:
  desenhe-os (ferramenta Eixos) ou gere-os» e o resto não aparece;
- ao mudar de separador, a mensagem do separador tapa durante 10 s a dica da ferramenta escolhida a seguir (Anotar ▸
  Cota na vista 3D: a dica «abra primeiro uma planta (F4)» não se vê).

Quem não olha para o rodapé vê um botão que «não faz nada». Fica assim, por ordem:
1. ~~**Avisos e dicas à vista:** um balão por cima da vista (em cima, ao centro), com o texto inteiro, que fica até ao
   clique seguinte ou ao Esc; a dica da ferramenta ativa sempre inteira; a mensagem do separador deixa de tapar a
   dica~~ (0.321.0).
2. ~~**Escolher dentro do comando, como nos programas BIM profissionais:** os comandos que hoje recusam sem seleção passam a pedir os
   elementos («clique nas paredes… Enter») e continuam — Espelhar, Escala, Ligar topo / base (as paredes, depois a
   laje ou a cobertura), Juntar paredes, Editar perfil, Editar contorno, Sapata combinada, Novo circuito, Repetir nos
   pavimentos, Fazer componente / grupo, Perfil a partir de uma face, Perfil da cobertura, Caixa à volta da seleção~~
   (0.322.0; e Desagrupar, Editar componente, Editar plataforma).
3. ~~**Anotar a partir do 3D:** Cota, Desenho 2D e Pormenor escolhidos na vista 3D abrem sozinhos a planta do
   pavimento ativo~~ (0.323.0).
4. ~~**O que falta, com um botão para o fazer:** quando um comando precisa de algo que ainda não existe, o balão diz o
   quê e oferece o passo — Pilares na grelha sem eixos → «Gerar eixos…»; Calibrar sem imagem → «Importar imagem…»;
   Plataforma sem terreno → «Terreno por pontos…»; propostas elétrica e de águas sem salas → a ferramenta Sala;
   Vigas entre pilares, Lajes nos vãos, Bancada, do mesmo modo~~ (0.324.0; 23 comandos e ferramentas).
5. ~~**Pequenos defeitos achados na varredura**~~ (0.325.0; e os avisos que mandavam para menus escondidos desde a
   0.182, e Apagar sem seleção que pede o que apagar, como os programas BIM profissionais):
   - passos de desfazer vazios: Numerar vãos sem vãos, Soltar ligações e Ortogonalizar sem efeito (o Ctrl+Z seguinte
     parece não fazer nada);
   - Apagar sem nada escolhido, e Pavimento acima / abaixo no último pavimento, não dizem nada;
   - a dica da Rampa de acesso fala em «Plataforma»;
   - «Esses pilares já têm sapata (ou não há pilares)» passa a dizer qual dos dois;
   - o Modelo analítico de uma casa só com paredes diz «0 barras, 0 apoios» sem explicar que as paredes de alvenaria
     não entram no cálculo.
6. ~~**Copiar e Matriz na fita** (painel Modificar, como nos programas BIM profissionais), Ctrl+C / Ctrl+V e Colar nos pavimentos (o «Colar
   alinhado» dos programas BIM profissionais). Hoje copiar é um gesto escondido: Ctrl dentro do Mover, «3x» na caixa de medidas~~ (0.326.0;
   a matriz polar — cópias à volta de um centro — continua no Rodar com «3x»).
7. ~~**A ajuda de cada ferramenta:** F1 (ou um «?» na barra de cima) com uma ferramenta ativa mostra os seus passos —
   o que escolher antes, onde clicar, as teclas —; e «Primeiros passos»: uma casa feita passo a passo, com o programa
   a mostrar onde clicar. (Hoje o F1 é uma lista de teclas.)~~ (0.327.0: o painel Ajuda — a ferramenta em uso, procurar
   um comando e mostrar onde está, primeiros passos, teclas). **Os sete passos estão feitos.**

Medido de novo na 0.327 (a mesma varredura, 394 cliques): nenhum erro; nenhum botão calado (o F1 abre um painel); das
84 recusas ⚠ da 0.320, 33 passaram a pedir os elementos (balão verde) e as que ficam dizem o que falta, com o botão
para o fazer sempre que há o que oferecer (83 balões com botão); as restantes são casos sem nada a fazer (não há
proposta a tirar, a vista está vazia, as paredes já estão a direito).

Ferramentas que ainda faltam, a decidir com o dono (não entram sem ele dizer):
- **Render:** ~~exportar a vista 3D como imagem em alta resolução~~ (0.329.0, decidido pelo dono a 2026-11-01:
  **Render ▸ Imagem da vista** — a vista 3D, planta, corte ou alçado, até 7680 px, fundo do céu, branco ou
  transparente, sem a seleção nem as marcas das ferramentas). ~~Falta, mais tarde, um render realista~~ (0.343.0,
  secção própria abaixo).
- ~~Os botões e as janelas do próprio Qt (Cancel, Save, File name…) em português de Portugal~~ (0.330.0, pedido do
  dono a 2026-11-01).
- As ideias já anotadas acima: ~~tramas por elemento numa vista~~ (0.331.0); ~~alinhar à mão os padrões de modelo
  numa face~~ (0.332.0); ~~«Desunir» à mão~~ (0.333.0); ~~a prioridade das camadas escolhida no tipo~~ (0.334.0).
- ~~Paredes de alvenaria estrutural no modelo analítico (hoje só pilares, vigas, lajes e sapatas)~~ (0.335.0 a
  0.337.0): secção própria abaixo («Paredes resistentes no cálculo»).
- ~~O tema escuro (as cores do protótipo do Caixilho Studio estão guardadas)~~ (0.338.0 a 0.340.0): secção própria
  abaixo («Tema escuro»).

### Paredes resistentes no cálculo (decidido pelo dono do projeto, 2026-11-01)
«Alvenaria no cálculo.» Hoje, uma casa só com paredes resistentes dá «0 barras, 0 apoios»: as paredes só entram no
peso dos pisos e na sapata corrida. Fica assim, pelos métodos simplificados do Eurocódigo 6 (NP EN 1996-3 e
1996-1-1). Como o resto, é pré-dimensionamento; o projeto de estruturas é do engenheiro. As paredes não entram como
cascas no pórtico: as cargas descem por áreas de influência e a força horizontal reparte-se pela rigidez de cada
parede, o caminho habitual destes métodos.
1. ~~**As paredes resistentes no modelo analítico**~~ (0.335.0):
   - entram as paredes marcadas «Estrutural (resistente)» nas Propriedades (o `Pset_WallCommon.LoadBearing` do IFC),
     piso a piso, cada uma com o seu plano (eixo, base, topo, espessura total e da camada resistente) e os vãos;
   - cada parede apoia-se numa sapata corrida, na parede de baixo ou na fundação; as vigas que acabam numa parede, e
     os pilares sobre ela, ficam apoiados nela; as lajes também;
   - os problemas são ditos: parede suspensa, parede sobre uma laje, parede na fundação sem sapata;
   - no IFC entram como IfcStructuralSurfaceMember (SHELL); a vista 3D do modelo analítico mostra-as.
2. ~~**As cargas nas paredes**~~ (0.336.0):
   - cada laje dá a cada viga e a cada parede a área mais perto, como já faz com as vigas;
   - juntam-se as reações das vigas e dos pilares apoiados nas paredes e o peso próprio de cada parede;
   - de cima para baixo, a carga passa à parede de baixo (pelo comprimento comum) e à sapata corrida;
   - as forças horizontais de cada piso (vento e sismo) repartem-se pelas paredes de cada direção pela sua rigidez;
   - a sapata corrida passa a usar a carga real da parede.
3. ~~**A verificação pelo Eurocódigo 6**~~ (0.337.0):
   - a alvenaria do projeto vai nas definições da estrutura: grupo e resistência do bloco, argamassa, classe de
     execução e γM (a classe de execução entra pelo γM que lhe corresponde no Anexo Nacional);
   - cada parede verifica-se à compressão no topo, a meio e na base (Φ pela excentricidade e pela esbelteza;
     esbelteza ≤ 27) e ao corte no seu plano;
   - o resultado é OK / atenção / falha, com as notas, na janela da verificação e na memória de cálculo.
   - Fica para depois, se o dono pedir: ~~as paredes de betão armado (pelo EC2)~~ (0.342.0, secção própria abaixo), ~~a
     flexão para fora do plano (vento na fachada, sobretudo em paredes de enchimento)~~ (0.345.0, secção própria
     abaixo), e ~~a alvenaria por tipo de parede em vez de uma só para o projeto~~ (0.346.0, secção própria abaixo).

### Importação e exportação noutros formatos (pedido do dono do projeto, 2026-11-02)
«Importação e exportação a outros formatos.»

Hoje o programa:
- **abre e grava IFC**, e traz componentes de outro IFC;
- **liga** desenhos DXF/DWG e nuvens de pontos (XYZ, PTS, PLY, LAS, LAZ, E57); importa imagens e pontos de
  levantamento;
- **lê** IDS e BCF;
- **grava** PDF (vista, folhas, memória de cálculo), DXF (vista e CNC), PNG/SVG das folhas, imagem e render
  PNG/JPEG, Gaussian splat PLY, CSV das tabelas, BCF e HTML.

Falta o 3D para os outros programas, e trazer 3D de fora.
1. ~~**Exportar o 3D em GLB / glTF.**~~ (0.348.0) É o formato do ArqSynth Presentation, dos visualizadores na
   internet, dos programas de modelação 3D, dos programas de render e dos programas de modelação 3D. Leva o modelo todo, ou só o que está à vista:
   - as peças agrupadas por pavimento ▸ categoria ▸ elemento, com nomes legíveis;
   - os materiais com a sua cor, transparência e acabamento (baço, brilhante, metal, vidro);
   - os dados de cada elemento (GlobalId, classe IFC, tipo, pavimento).

   Escreve-se em NumPy, sem biblioteca nova.
2. ~~**OBJ e STL:**~~ (0.349.0) o OBJ, com os materiais (MTL), para quase todos os programas 3D; o STL para imprimir
   maquetas em 3D, à escala escolhida.
3. ~~**Importar 3D:**~~ (0.351.0) SKP, 3DM, GLB/glTF, OBJ e STL como componente (mobiliário, equipamento), com uma
   peça por material na sua cor, colocado com um clique ou onde está no ficheiro; ou como esboço, com as faces inteiras.
4. ~~**DWG e SVG:** a vista em DWG, pelo conversor ODA que o programa já usa para importar, e em SVG~~ (0.369.0: no
   mesmo comando do DXF, «Exportar vista (DXF, DWG, SVG)…»; corrigido de caminho o SVG das folhas, cujas tramas o
   gerador do Qt deixava sair das paredes).
5. **A decidir com o dono:** formatos que pedem bibliotecas ou kits de outros fabricantes:
   - ~~programas de modelação 3D SKP~~ — **sim** (o dono, 2026-11-02); a exportação na 0.350.0. O kit oficial não existe para Linux;
     vai pelo OpenSKP (MIT), que lê dos programas de modelação 3D 2013 aos atuais e grava no formato 2013–2020, que qualquer programas de modelação 3D
     abre. Cada elemento é um grupo com etiqueta e dados, e as faces vão inteiras;
   - ~~programas de modelação 3D 3DM~~ — **sim** (o dono, 2026-11-02): rhino3dm (MIT, do fabricante); a exportação na 0.350.0, com camadas
     por pavimento e categoria;
   - FBX (o kit do fabricante);
   - ~~USDZ, para a realidade aumentada no telemóvel (usd-core)~~ — **sim** (o dono, 2026-11-03); na 0.371.0, no
     «Exportar modelo 3D…»: as mesmas peças, materiais e dados do GLB, Y para cima, pousado no chão;
   - ~~folhas de cálculo XLSX nas tabelas (openpyxl)~~ — **sim** (o dono, 2026-11-03); na 0.370.0, nas Tabelas, na Lista de
     armaduras, nas Quantidades da estrutura e na Lista de corte, os números como números.

### O que precisa corrigir e melhorar (documento do dono, 2026-11-02)
O documento «O QUE PRECISA CORRIGIR E MELHORAR» (OneDrive ▸ Documentos), com capturas; «depois faça essas
correções». Por ordem:
1. ~~**Paredes no 3D sem o núcleo à vista:**~~ (0.352.0) «no 3D aparecem os materiais de núcleo, que não faz sentido,
   se em planta não é assim». As esquinas exteriores mostravam a ponta da parede cortada pelas camadas; agora o reboco
   dá a volta, como na planta.
2. ~~**«+» nas pontas da parede escolhida:**~~ (0.353.0) um «+» em cada ponta; clicar num deles continua a desenhar
   a parede a partir dessa ponta, ligada a ela.
3. ~~**TAB, a edição rápida dos elementos:**~~ (0.354.0) com um elemento escolhido, o TAB abre junto dele uma janelinha
   com o tipo e as restrições e dimensões (na parede: comprimento, base e topo com os desvios, altura, perfil; na
   porta, na janela, na laje, no telhado: as suas). Nas ferramentas de desenho o TAB continua a fazer o que fazia.
4. ~~**Duplo clique numa parede: editar o perfil**~~ (0.355.0).
5. ~~**Telhado por blocos**~~ (0.356.0; o addon ArqSynth Modeler, no disco D:, não estava ligado, por isso parti do que
   o dono descreve e do que o editor já tinha): a altura de cada beirado e a inclinação de cada água já se mudavam lado
   a lado no editor de blocos, mas só lá se chegava pelas Propriedades. Agora o duplo clique no telhado abre o editor no
   bloco clicado, e há a «Altura do bloco» (o bloco todo para cima ou para baixo).
6. ~~**Linha de corte e símbolos:**~~
   - ~~escolhida, a linha de corte tem pegas para a esticar ou encurtar nas pontas~~ (0.358.0);
   - ~~uma seta para mudar o lado para onde olha~~ (0.358.0: o losango);
   - ~~a aparência das linhas e dos símbolos do corte editável~~ (0.360.0);
   - ~~um gerador de símbolos, onde o utilizador define como são os símbolos do programa: corte, vista, pormenor,
     etc.~~ (0.360.0: Anotar ▸ Símbolos…, com o corte, o alçado, o pormenor e o nível, cada um desenhado ao lado).
7. ~~**«Ambiente» em vez de «Sala»:**~~ (0.357.0) interior ou exterior; o programa de necessidades importado de um CSV
   ou texto; arrastar um nome da lista para dentro de um espaço da planta cria aí o ambiente com esse nome.
   ~~O gestor do programa no painel lateral (Ambientes): lista por piso com uso e área pretendida, colocar com um
   clique ou arrastando, verde / laranja / vermelho, zonas conflitantes por tipo de edifício, importar JSON de uma
   IA~~ (0.475.0, pedido do dono).
8. ~~**A porta em planta:**~~ (0.359.0)
   - o aro, a folha e os remates (guarnições) desenhados como peças separadas, não como uma massa só (em todas as
     escalas: a planta desenha a porta pelo seu desenho, não pelo corte do corpo 3D);
   - a porta desenhada fechada mostra a folha no aro e só a linha simbólica da abertura (o arco e uma linha fina); a
     aberta, a folha aberta e o arco, sem a folha fechada a dobrar;
   - no Caixilho Studio, «Planta…»: aberta ou fechada, a linha de abertura contínua ou tracejada, as guarnições e a
     soleira, com a planta desenhada ao lado;
   - a colocar: a pré-visualização mostra o lado (a face onde está o rato; F troca) e as dobradiças (Espaço troca),
     e um clique fixa-a — a 2.ª forma que o dono deu («ou na pré-visualização já escolher o lado e direção»);
   - com uma porta escolhida, duas setas ao lado dela: as dobradiças para o outro aro, a abertura para o outro lado.
9. ~~**As cotas temporárias**~~ (0.361.0; pedido a seguir, 2026-11-02): «em projetos mais complexos, com divisão
   interna, ao selecionar a parede aparece a cota da extensão da parede, mas não aparece a relação da parede com outras
   paredes».
   - ~~com uma parede escolhida, as cotas até às paredes vizinhas dos dois lados (as paralelas mais próximas, também
     as interiores)~~, e da ponta solta até à parede à frente;
   - ~~a escolha entre eixo a eixo e face a face (e trocar de uma para a outra com um clique)~~ (no separador verde ou
     na linha da cota);
   - ~~o aspeto das cotas mais próximo do addon dos programas de modelação 3D~~ (o disco D: voltou: `tools/walls/wall_dimensions.py` e
     `ui/ui_utils._arch_dim_2d` do addon — tracejado, setas abertas, o número ao longo da linha, âmbar e verde).

10. ~~**A Linha fecha a face onde o contorno se fecha**~~ (0.372.0; o dono, 2026-11-03: «só cria o polígono se a
    geometria fechar no mesmo lugar que iniciou. Gostaria que ele criasse faces ao intersetar e fechar o polígono mesmo
    que não termine no ponto inicial»): acabar num ponto ou a meio de uma linha do que se desenhou, ou atravessá-lo,
    fecha a face do laço, como nos programas de modelação 3D; o resto fica linha.
11. ~~**As cotas temporárias com o aspeto novo do addon**~~ (0.372.0; o dono: «a aparência da cota temporária eu queria
    como na imagem»; a versão mais recente do addon não está nesta máquina — partiu-se da imagem e da cópia de setembro
    em `E:\ArqSynth_CAD\arqsynth\referencia`): linhas azul-claro contínuas, o valor branco numa caixa escura pousada
    na linha, «↔» nas distâncias.

### Integração com o ArqSynth Presentation (pedido do dono do projeto, 2026-11-02)
«Preparar as cenas aqui e exportar para o ArqSynth Presentation de forma mais organizada e eficiente.»

O Presentation (arqsynth.com, a plataforma de apresentações da marca) recebe:
- plantas em PDF ou imagem, com pontos de interesse e panoramas 360° presos a eles;
- um modelo GLB com as peças em camadas;
- cenas: a câmara, os cortes e as peças visíveis;
- salas como zonas (nome, tipo, piso, unidade), ligadas por fluxos para os percursos.

Hoje faz-se tudo à mão, lá dentro. O dono vai fornecer o formato de entrada do Presentation. Até lá, os passos
abaixo são a proposta.

2026-11-02 (mais tarde), o dono: «examinar a última versão do Aplicativo de visualização e apresentação, e fazer uma
integração entre os dois … O utilizador pudesse fazer vários processos no ArqSynth BIM antes de enviar para o
Presentation: cenas 3D, cortes, animações, efeitos etc. podia ser preparada aqui no BIM e depois migrada para a
plataforma de apresentação». O código do Presentation está em `C:\BIM\arqsynth` (Next.js + Supabase; «a pasta do
projeto foi colocada dentro da raiz do programa»).

**O que o Presentation lê** (examinado 2026-11-03): cada projeto é um `_slides.json` no armazenamento; uma página 3D
(`Model3DData`, `lib/store/editor-store.ts`) tem o GLB (metros, Y para cima), as camadas (`Model3DLayer`, os nós pelo
nome que o three.js lhes dá), as cenas (`Scene3D`: câmara, estilo, ambiente com o sol, visibilidade, planos de corte,
transição, narração, efeito sol / construção / explosão, movimentos de câmara pelos `CAMERA_PRESETS`), as etiquetas
dos ambientes e o Passeio Virtual (pisos, zonas, fluxos). Não tem nenhuma entrada para outro programa (nem API, nem
importação de cenas): a integração precisa dos dois lados. O envelope de troca da marca já existe
(`arqsynth-ecosystem-handoff` 1.0, `lib/concept/integration.ts`, usado pelo Concept).

**A ponte:** um só ficheiro — o GLB do modelo com a descrição da apresentação dentro (`asset.extras.arqsynth`, o
envelope 1.0 com destino «presentation» e origem «ArqSynth BIM»). O Presentation já aceita GLB; ao importá-lo,
reconhece a descrição e traz as cenas, as camadas e o resto. A descrição diz o que o arquiteto quis (a câmara, o
corte, «uma órbita aérea»), e o importador faz os objetos dele com as suas próprias funções (`createScene3D`,
`createClipFromPreset`…): uma versão nova do Presentation não parte os ficheiros antigos.
1. ~~**O pacote (BIM):** Início ▸ Exportar ▸ Para o ArqSynth Presentation… — o GLB com nós de nomes únicos (os do
   three.js, previstos), as camadas por pavimento e categoria, e uma cena por vista 3D com nome (câmara, categorias à
   vista, caixa de corte → planos, estilo), por planta (vista de cima, corte horizontal à altura de corte, o pavimento)
   e por corte (o plano vertical); o sol pelo terreno (latitude, longitude, norte)~~ (0.362.0; uma camada por
   elemento, como o Presentation faz as suas, nas pastas «Categoria · Pavimento»).
2. ~~**O importador (Presentation):** `lib/presentation/bim-import.ts` (puro: a descrição → as camadas e as cenas, com
   as funções dele), o teste `scripts/test-bim-import.mts` como os outros, e a ligação ao carregar um GLB numa página
   3D. Num ramo próprio do git dele~~ (2026-11-03: `bim-import.ts`, a ligação no `model-3d-import-manager.ts`
   («Atualizar» junta ao trabalho da página), o teste com um GLB real do BIM (`scripts/fixtures/arqsynth-bim-casa.glb`,
   feito por `scripts/fixture_presentation.py`), a secção no GUIA_UTILIZADOR dele. Node 24 no WSL (`/opt/node24`):
   `npm run test:bim-import` 6/6, `tsc -p tsconfig.check.json` sem erros, eslint sem erros. Commit `f62c951` no ramo
   `integracao-arqsynth-bim`, feito de lado: o Presentation continua no `checkpoint/pre-harmonizacao-ui`, com os
   ficheiros por fazer commit na pasta como estavam.)
3. ~~**O painel Apresentação (BIM):** as cenas por ordem, a de entrada, a transição, o efeito (sol, construção,
   explosão), a narração (texto), as ocultas; miniaturas pela Imagem da vista~~ (0.363.0: Render ▸ Cenas da
   apresentação; também o tempo na cena; no Presentation, o importador lê as escolhas e sobe as miniaturas, no mesmo
   ramo `integracao-arqsynth-bim`. Desde a 0.489.0 um «Atualizar» leva as mudanças do BIM às cenas que já lá estavam).
4. ~~**Movimentos de câmara (BIM):** por cena, um dos movimentos do Presentation (órbita, aproximação, recuo, voo,
   subida de fachada, os de interior), com o centro e o tamanho do edifício ou do ambiente, vistos no BIM antes~~
   (0.364.0: os 21, o tempo, o ambiente dos de interior, «Ver movimento»; no Presentation o importador fá-los com a
   biblioteca dele, no ramo `integracao-arqsynth-bim`).
5. ~~**Ambiente e efeitos:** o sol do dia e da hora (e a animação do dia ou do ano), a exposição; vidro, água e luzes
   pelos acabamentos dos materiais~~ (0.365.0: e o céu; «Ver sol» no 3D; a água como acabamento e material novos do
   BIM; no Presentation, ajustes de material da página).
6. ~~**Ambientes e passeio:** os ambientes como etiquetas (nome, área, número) e como zonas do Passeio Virtual (pisos,
   polígonos, centro, câmara); os fluxos entre eles pelas portas~~ (0.366.0: e as escadas entre pisos como ligações; o
   início por onde se entra; as duas escolhas no painel).
7. ~~**Plantas e panoramas:** as folhas como páginas de planta (PDF) com os ambientes como zonas~~ (0.367.0: o pacote
   ZIP e o botão «ArqSynth BIM» no Presentation); ~~panoramas 360° do render realista~~ (0.368.0: seis faces do Mitsuba
   juntas numa imagem equirretangular, guardadas com o projeto e listadas no painel; no Presentation, pontos 360° na
   planta do seu pavimento, atualizados ao importar outra vez sem tirar os feitos à mão). **Integração completa.**
   ~~Fica por decidir pelo dono: se o «Atualizar» deve levar as mudanças do BIM também às cenas que já existem no
   Presentation~~ (0.489.0, o dono: «O "Atualizar" primeiro» — o que se prepara no BIM manda, o que só se faz no
   Presentation fica: as cenas do BIM recebem o que mudou lá, nos seus lugares e pela ordem do BIM; as feitas no
   Presentation ficam; as apagadas no BIM saem). ~~O mesmo para as etiquetas dos ambientes e o Passeio de uma página que
   já existe~~ (0.490.0, o dono: «Sim, também»: nome, área e número das etiquetas do BIM, o aspeto e o sítio dentro do
   ambiente do Presentation; o passeio do BIM — pisos, zonas, caminhos, escadas, início, visita, tempo, ligado —, o
   desenhado e afinado lá fica).
8. ~~**A aba «ArqSynth Presentation»** (o dono, 2026-11-08: «use as 2 colunas para replicar a experiência que se tem no
   ArqSynth Presentation… ao clicar na aba a tela muda a interface para a interface do ArqSynth Presentation»)~~
   (0.479.0): a última aba das vistas; as colunas do Presentation (páginas e cartões das cenas com os seis botões,
   Transição; a barra de ícones com Camadas e os olhos, Cenas 3D, Ambiente, Etiquetas, Imagens, Efeitos, Passeio) e os
   seus comandos sobre o 3D (Criar cena, Persp / Orto, FOV, cadeado, T/E/F/D/B/Trás, Renderizado · Auto, sol); cada
   cena leva a câmara, o modo, a qualidade, a oclusão e as camadas escondidas; no Presentation o importador lê o
   cadeado, a qualidade e a oclusão. ~~O ícone na barra da esquerda e sem o painel que dividia a coluna~~ (0.480.0,
   o dono: «não quero essa divisão na coluna… não vi ainda a aba de ArqSynth Presentation na esquerda»: o painel
   Apresentação da 0.363 saiu; Render ▸ Cenas da apresentação abre a interface). ~~Como a versão nova do Presentation~~
   (0.481.0, o dono: «faça de acordo com o novo… o cubo de navegação devia continuar o mesmo do programa… apenas quero o
   ícone»: a aba só existe enquanto a interface está aberta; a câmara na barra de parâmetros, «Renderizado · Auto» e o
   sol no rodapé, «+ Criar cena» no rodapé fixo da coluna, o leitor das cenas por baixo do 3D, «Página final»; o cubo e
   a navegação do BIM). Ficam para depois, se o dono quiser:
   - **Capa, Texto e Concept** feitos no BIM (o pacote só leva o Modelo 3D e as plantas; o Presentation teria de ler
     páginas novas);
   - os separadores do Presentation que o BIM ainda não prepara: Biblioteca, Material, Textos, Cortes (planos de corte
     por cena), Diagramas, Fluxos e zonas, Áudio, Notas;
   - a «Página final» do Presentation.
9. **Preparar no BIM o que o Presentation faz** (o dono, 2026-11-09, depois de importar o pacote no Presentation local:
   «o que é importante fazer no BIM é criar cenas… o BIM ainda não tem animação de transição entre as cenas como
   acontece no AP, não tem ainda ferramentas de cortes, passeio virtual… é importante criar cortes, ter diagramas,
   etiqueta, efeitos»; e «há 2 camadas de janela, uma é window (vidro) e outra janela (estrutura), mas poderia ser
   apenas 1»). Por passos, um por versão:
   1. ~~**Uma camada por janela**~~ (0.483.0: o vidro e a água de cada elemento num nó próprio do GLB, com nome,
      dentro da camada do elemento — o Presentation dava ao vidro dono próprio pelo material e fazia dele «Window»).
   2. ~~**Transições animadas entre as cenas**~~ (0.483.0: um clique num cartão ou o leitor voam até à cena no tempo
      da sua chegada, com a lente, como o «Voo suave» do Presentation; «Corte seco» chega de uma vez).
   3. ~~**Cortes** (o separador «Cortes» do Presentation): por cena, planos de corte horizontais (à altura escolhida) e
      verticais (por um eixo e uma posição), vistos no 3D do BIM enquanto se escolhem; vão nas cenas como
      `section.planes` (o importador do Presentation já os lê)~~ (0.484.0: Horizontal, Vertical X, Vertical Z, até 6,
      com a posição exata, inverter e remover; guardados ao Criar/Atualizar). Ficam por fazer o plano inclinado e a
      caixa de corte própria da cena (hoje vai a da vista 3D com nome), e o aspeto do corte do Presentation (cor,
      padrão, «Sólido / Poché / Categoria»).
   4. ~~**Etiquetas** (o separador «Etiquetas»): texto num ponto do modelo — além das dos ambientes, que já vão —, vistas
      no 3D; vão como etiquetas da página 3D (o importador do Presentation passa a lê-las)~~ (0.485.0: Piso, Parede, Em
      pé e Chamada com um clique no modelo; nome, nota, número, retângulo ou círculo, cores, opacidade, tamanho,
      rotação, poste/chamada, «Virar para a câmara», «Ocultar quando tapada»; o olho de cada uma guardado na cena; o
      importador do Presentation lê-as e, ao «Atualizar», muda as do BIM no lugar). Fica por fazer mover uma etiqueta
      no 3D (arrastar) e as cotas do separador (a secção «Cotas» por baixo das etiquetas no Presentation).
   5. ~~**Efeitos**: ver no BIM, antes de exportar, a construção peça a peça e a explosão como o Presentation as toca (o
      sol do dia e o movimento de câmara já se veem)~~ (0.486.0: separador Efeitos com Modelo / Câmara como lá — tipo,
      duração, reproduzir ao entrar, distância, sequência de construção com as peças tiradas —, «Pré-visualizar» no 3D
      com as contas do Presentation, o ▶ das cenas toca-os; no Presentation a fase de obra já não lê o pavimento
      «Piso 0» como estrutura). Fica por fazer arrastar a ordem de uma peça à mão (o Presentation também não o faz).
   6. ~~**Diagramas** (o separador «Diagramas»): volumes, setas e zonas coloridas sobre o modelo; vão para a página 3D
      (o importador do Presentation passa a lê-los)~~ (0.487.0: os «Volumes para diagramas» do Presentation — caixa,
      cilindro, esfera, cone, plano — por cena, com medidas, posição, rotação, escala, cor, opacidade, linhas, olho,
      cadeado e descrição; o importador lê-os). Fica por fazer: as animações dos volumes (crescer, explodir,
      organizar, repetir). Mexer com o rato: 0.492.0 (item 10.2); combinar e recortar: 0.493.0 (item 10.3).
   7. ~~**Passeio virtual**: ver no BIM as zonas dos ambientes e os caminhos pelas portas e escadas que vão para o
      Passeio do Presentation, e percorrê-lo no 3D (a ferramenta Caminhar)~~ (0.488.0: separador Passeio com as contas,
      o início, o tempo em cada ambiente e a visita guiada pela ordem em que se percorre, ambientes de fora; zonas e
      caminhos no 3D; «Percorrer a visita guiada» e «Ir até ao escolhido» à altura dos olhos; o importador lê tudo e a
      visita deixa de ser recusada quando um ambiente não tem porta). Fica por fazer: mudar à mão a ordem da visita,
      os apartamentos do Presentation e os movimentos de câmara dos fluxos (suave, humano, técnico, cinemático).
10. **Pedidos do dono ao testar a 0.488** (2026-11-09: «podemos inserir as primitivas para fazer o diagrama, mas elas
    podem ser editáveis usando as ferramentas de Modelagem, e podemos incluir ferramentas de adição, subtração,
    interseção etc. nativo mesmo para este caso, quando exportamos para o ArqSynth, já vai pronto. Também seria bom
    termos o preenchimento das paredes nos cortes aqui no BIM»):
    1. ~~**Corte preenchido**: nos cortes da interface do Presentation (e na caixa de corte do 3D), o que é cortado
       preenchido como no papel — cada parede com a trama dos seus materiais (alvenaria, betão, isolamento, reboco),
       como nas plantas e cortes do BIM — em vez do escuro liso de hoje; e o aspeto do corte do Presentation (Sólido /
       Poché / Categoria, a cor), que vai na cena~~ (0.491.0: Material / Poché / Sólido / Aberto e a cor, na cena;
       no Presentation «Mat./cat.» com o material de cada categoria). Fica por fazer: a «Categoria» do Presentation
       (uma cor por categoria) e a cor e espessura da linha do corte.
    2. ~~**Volumes de diagrama editáveis com a Modelagem**: escolher um volume no 3D com o rato e mexer-lhe com Mover,
       Rodar, Escala (e as pegas das faces, como no Presentation), sem passar pelos campos~~ (0.492.0: clicar escolhe,
       arrastar move de 10 em 10 cm, as pegas das faces mudam uma face com a oposta fixa; Mover, Copiar, Rodar e
       Escala da Modelagem no volume escolhido; Delete; tudo com Ctrl+Z). Fica por fazer: Espelhar e Alinhar nos
       volumes, e escolher vários volumes de uma vez.
    3. ~~**Combinar volumes, nativo**: União, Subtrair, Interseção e Diferença de dois volumes, calculados no BIM com o
       mesmo motor do Presentation (manifold), as origens guardadas; vão já prontos como o «volume resultante» do
       Presentation (`source: "boolean"` com a malha). Precisa da biblioteca `manifold3d` no Python do programa~~
       (0.493.0: secção COMBINAR E RECORTAR no separador Diagramas, as cinco operações do Presentation, origens
       escondidas e guardadas, `manifold3d` 3.5.4 autorizado pelo dono; a mais que no Presentation: o resultado volta
       a ser calculado sozinho quando uma origem muda, também em cadeia). Fica por fazer: escolher A e B com o rato no
       3D (Ctrl+clique) e ver uma prévia antes de aplicar.

### Alvenaria por tipo de parede (decidido pelo dono do projeto, 2026-11-02)
«Alvenaria por tipo.» Até aqui a alvenaria do cálculo (os blocos, o seu grupo, a sua resistência fb, a argamassa)
era uma só para o projeto, na janela das Ações e materiais. Num edifício convivem tijolo furado nas fachadas, blocos de
betão na cave, tijolo maciço num muro: cada tipo de parede passa a poder ter a sua. (0.346.0: o passo.)
1. ~~**A alvenaria no tipo**~~ (uma versão):
   - em Gerenciar ▸ Tipos, num tipo de parede: «Alvenaria própria deste tipo» — os blocos, o grupo, o fb e a
     argamassa; desligada, a do projeto (como até aqui). O γM fica no projeto: vem da classe de execução da obra;
   - guarda-se no IFC, nos parâmetros do tipo (o IfcWallType), e acompanha as suas paredes;
   - a verificação pelo EC6 (compressão, corte e flexão pelo vento) usa a de cada parede; as notas dizem os blocos e
     de onde vêm (do tipo ou do projeto); o resumo e a memória de cálculo mostram as de cada tipo.

### Flexão das paredes para fora do plano (decidido pelo dono do projeto, 2026-11-02)
«Flexão das paredes.» O vento empurra as fachadas: cada pano de alvenaria tem de levar essa pressão até aos seus
apoios (a laje de baixo e a de cima, os pilares e as paredes que o travam nos lados). Pelo Eurocódigo 6 (NP EN
1996-1-1, 6.3 e Anexo E), para pré-dimensionamento, nas paredes de alvenaria exteriores — as resistentes e, sobretudo,
as de enchimento, que até aqui não eram verificadas. (0.345.0: o passo.)
1. ~~**A verificação**~~ (uma versão):
   - as paredes de fachada são as exteriores do modelo (o IsExternal, que o programa já calcula pelas salas), de
     alvenaria;
   - o vento de cálculo em cada parede: 1,5 × qp(z) no seu topo × o coeficiente das paredes — 1,1 a meio da fachada
     (pressão +0,8 e sucção interior −0,3) e 1,4 perto das esquinas (sucção −1,2 da zona A e pressão interior +0,2);
     as janelas e portas passam a sua parte ao pano à volta delas;
   - os apoios de cada pano, vistos no modelo: a base sempre; o topo se tem uma laje, viga ou cobertura em cima; cada
     lado se lá está um pilar ou outra parede (contínua ou de través);
   - a resistência à flexão da alvenaria (fxk1 e fxk2, valores recomendados do quadro 3.4, pelos blocos e pela
     argamassa do projeto), a de fxk1 aumentada pela compressão vertical permanente (6.3.1(3));
   - o momento pelo método das linhas de rotura de que vêm os coeficientes do Anexo E, com os bordos apoiados
     simplesmente (do lado seguro) e a relação ortogonal μ; quando a flexão não chega e a parede está presa em cima,
     o efeito de arco vertical (6.3.2: qlat = fd (t/h)², até h/t = 25);
   - o resultado OK / atenção / falha, com as notas, na janela da verificação e na memória de cálculo, para as
     resistentes junto ao resto da sua verificação e para as de enchimento numa linha própria.

### Render realista (decidido pelo dono do projeto, 2026-11-01)
«Render realista.» O motor é o Mitsuba 3 (path tracing no processador, licença BSD; o «sim» do dono à biblioteca nova
a 2026-11-01): a luz ressalta nas superfícies (iluminação global), sombras suaves, vidro, céu físico com o sol. O
render corre num processo à parte — o programa continua a responder, a imagem vai aparecendo e afinando, pode-se
parar a meio. A imagem da vista (0.329) continua a ser a rápida, do motor da vista 3D. (0.343.0: os três passos.)
1. ~~**O motor e a cena:**~~ o modelo como se vê na vista 3D (o que está à vista, a câmara dela), cada face com a cor
   do seu material (ou da sua categoria), o vidro transparente; o céu físico e o sol do estilo de vista; **Render ▸
   Render realista…**: o tamanho e a qualidade (rascunho, normal, alta); a janela do render com a imagem a afinar,
   Parar e Guardar (PNG / JPEG).
2. ~~**Os acabamentos e as luzes:**~~ cada material com o seu acabamento (baço, acetinado, brilhante, metálico,
   vidro, vidro fosco), pela sua categoria e escolhido no editor de materiais; as luminárias do modelo acesas
   (interiores e noite).
3. ~~**O sol do sítio e a revisão:**~~ o sol pela localização do terreno, o dia e a hora; a exposição; os interiores
   (mais ressaltos, menos pontos de ruído — o vidro deixa passar o sol, e um filtro do grão guiado pelas normais,
   profundidades e cores); renders de ensaio de fora e de dentro, com capturas e tempos.

### Paredes de betão pelo Eurocódigo 2 (decidido pelo dono do projeto, 2026-11-01)
«Paredes de betão EC2.» As paredes resistentes já entram no modelo analítico e já recebem as cargas (0.335–0.336),
mas só as de alvenaria são verificadas (EC6, 0.337); as de betão ficam de fora. Pré-dimensionamento, como o resto.
(0.342.0: os dois passos.)
1. ~~**A verificação**~~ (NP EN 1992-1-1, por metro de parede, como um pilar de 1 m × t):
   - tipos novos no catálogo: paredes de betão armado de 15, 20 e 25 cm (a camada «Estrutura» toda a espessura);
   - a compressão no topo, a meio e na base com a excentricidade das lajes e a mínima (6.1(4)), a esbelteza com
     l0 = h (presa no topo e na base) e, numa parede esbelta, os efeitos de 2.ª ordem (curvatura nominal, 5.8.8);
   - a armadura vertical nas duas faces pelo diagrama N–M, entre 0,002 Ac e 0,04 Ac, espaçada no máximo 3t e 40 cm
     (9.6.2); a horizontal, pelo menos 25 % da vertical e 0,001 Ac, espaçada no máximo 40 cm (9.6.3);
   - o corte no plano: VRd,c com a compressão (6.2.2), e a armadura horizontal como armadura de corte quando não
     chega (6.2.3), com VRd,max;
   - o resultado na janela da verificação e na memória de cálculo, como as outras.
2. ~~**As armaduras no modelo**~~ (e o alçado armado): as malhas vertical e horizontal nas duas faces, interrompidas nos vãos e com dois
   varões de reforço de cada lado deles; os arranques da sapata (ou da parede de baixo) com o comprimento de
   emenda; a lista de armaduras e as quantidades (betão, cofragem das duas faces, aço).

### Tema escuro (decidido pelo dono do projeto, 2026-11-01)
«Tema escuro.» As cores são as do protótipo do Caixilho Studio que o dono trouxe a 2026-10-29 (fundo #17191c, barras
#111316, linhas #2a2e34, texto #dde1e6, destaque âmbar #f0b44c, seleção azul #5b9cff) — «quando criarmos o tema
escuro, vai ser assim». Escolhe-se em **Visualizar ▸ Tema**, fica guardado no computador (não no projeto) e muda na
hora, sem reabrir o programa. Nenhuma cor de tema fica escrita no meio do código: todas saem de `ui/theme.py`.
1. ~~**A base, as peças da janela e os ícones**~~ (0.338.0):
   - `ui/theme.py` com as duas paletas; as janelas normais do Qt (diálogos, tabelas, campos, listas, menus, barras de
     deslocamento, dicas) seguem o tema pela paleta do estilo Fusion;
   - o cabeçalho das disciplinas, a fita e o separador contextual, a barra contextual, a barra dos módulos, o painel
     de propriedades, os balões, o painel da ajuda e o rodapé, com as cores do tema;
   - os ícones: no escuro, os traços escuros passam a claros e os fundos brancos a cinzento-escuro; as cores (o azul,
     o amarelo, os materiais) ficam. Todos de uma vez, e trocam na hora com o tema.
2. ~~**As janelas com cores próprias**~~ (0.339.0; os desenhos dentro delas ficam em papel branco): o Caixilho Studio no escuro do protótipo; os editores de materiais, padrões,
   tipos, coberturas e grades; as janelas da estrutura (OK / atenção / falha legíveis no escuro); as notas cinzentas
   e as dicas azuis das outras janelas.
3. ~~**A revisão**~~ (0.340.0: 37 janelas e painéis medidos, o rodapé, o título das propriedades e os botões de cor
   corrigidos): uma varredura que abre cada janela e painel no tema escuro, mede o contraste do texto com o fundo e
   corrige o que se lê mal; capturas de cada uma.
- As vistas (3D, plantas, cortes, alçados, folhas) ficam como estão: o papel é branco, como nos programas BIM profissionais, onde o tema da
  interface e o do desenho são coisas separadas. Um fundo escuro nas vistas fica para depois, se o dono pedir.

### Fundo escuro nas vistas (decidido pelo dono do projeto, 2026-11-01)
«Fundo escuro nas vistas.» Como o «tema do desenho» dos programas BIM profissionais, é uma escolha à parte do tema da interface: **Visualizar
▸ Tema ▸ Vistas escuras** (liga e desliga), guardada no computador, na hora. As vistas 3D, as plantas, os cortes e os
alçados ficam com o fundo escuro, e o que é neutro inverte-se: as linhas pretas, o cortado, as cotas e os textos passam
a claros; as faces brancas e cinzentas (as cores das categorias) passam a escuras, para as linhas se continuarem a ver
sobre elas. As cores ficam como estão: os materiais num estilo de vista realista, o vidro, o tijolo, os sistemas, as
fases, a seleção azul, os eixos vermelho, verde e azul. As folhas continuam em papel branco, e o que se exporta (PDF,
DXF, a imagem da vista com fundo branco ou transparente) sai sempre como em papel.
(0.341.0: os três passos; no 3D o modelo fica com as suas cores, como nos programas BIM profissionais — só as plantas, cortes e alçados se
invertem.)
1. ~~**A base**~~: a escolha; o fundo; as arestas e as faces dos elementos e dos esboços; o cortado (poché); a grelha do
   chão; as cotas, os textos, as marcas dos cortes e dos níveis, os eixos estruturais, as guias.
2. ~~**O resto do que se desenha nas vistas**~~: as tramas do cortado, os símbolos das plantas, as salas, o terreno, as
   imagens e os desenhos CAD, os pré-visionamentos, as dicas e as cotas temporárias das ferramentas; a imagem da vista
   com fundo branco ou transparente feita em papel.
3. ~~**A revisão**~~: uma varredura que mostra cada tipo de vista com cada estilo de vista nas vistas escuras e mede se as
   linhas e os textos se distinguem do fundo; capturas.
- Continuam à espera do dono: o documento da Reference View, o catálogo das dobradiças por marca, o disco D: (comparar
  o mobiliário com o addon), a confirmação num programa BIM profissional elemento a elemento e o nome definitivo do programa.

### Cotas como nos programas BIM profissionais (pedido do dono do projeto, 2026-11-05)
«Agora vamos turbinar a aba documentação. As cotas precisam de opções mais robustas para satisfazer às necessidades do
arquiteto e engenheiro. Quero cotas automáticas, para cotar o interior com um clique; a mesma coisa para a cotação
externa; e vamos ter também cotação manual — mas como nos programas BIM profissionais. E um motor de edição da aparência da cota.» E, logo a
seguir: «precisa ter opção de cotar acabamento externo, núcleo da parede, eixos da parede etc.»
Até aqui (0.114–0.193): a ferramenta Cota (dois pontos e a posição, em cadeia), «Cotar paredes / fachadas / ambientes»
de uma vez para o pavimento ativo (as fachadas só nos quatro lados N/S/E/O), e um estilo pequeno (altura do texto, marca,
unidade, decimais, tipos com nome). Cada cota desenhava-se em quatro sítios com medidas próprias (ecrã, PDF, SVG, DXF).
1. ~~**O motor da aparência**~~ (0.398.0) (tipos de cota como as propriedades de tipo dos programas BIM profissionais): um só desenhador de cotas
   (`core/dim_layout.py`) para o ecrã, o PDF, o SVG e o DXF — o ecrã à escala da vista, como fica no papel; marcas
   (traço oblíquo fino e grosso, setas aberta, fechada e cheia, ponto cheio e vazio, nenhuma) e o seu tamanho e
   espessura; a linha de cota (espessura, cor, prolongamento para lá das linhas de chamada); as linhas de chamada
   (afastadas do elemento ou de comprimento fixo, o afastamento, o prolongamento); o texto (letra, altura, largura,
   negrito, itálico, sublinhado, afastamento da linha, por cima ou a meio da linha, alinhado com a linha ou sempre
   horizontal, fundo opaco, cor); as unidades (m / cm / mm, decimais, arredondamento, símbolo, milímetros em expoente
   como «2,47⁵», prefixo e sufixo); a altura dos vãos por baixo da largura; o texto das cotas iguais («IG»); os valores
   que não cabem saem para cima com uma linha de chamada. **Anotar ▸ Tipos de cota…**: a lista dos tipos (duplicar,
   mudar o nome, apagar, o tipo por omissão), as propriedades por grupos e uma amostra em papel que muda a cada valor.
2. ~~**As referências das paredes e as cadeias:**~~ (0.398.0–0.399.0) a «preferência» dos programas BIM profissionais em todas as cotas — eixo da parede, faces de
   acabamento, face de acabamento exterior / interior, faces do núcleo, eixo do núcleo (o núcleo = as camadas
   «Estrutura» do tipo, senão a mais grossa) —; uma cadeia de cotas é uma só cota com várias linhas de chamada (escolhe-se
   inteira, move-se inteira), cada ponta presa à face ou eixo da sua parede: a parede mexe-se, a cota segue.
3. ~~**Cotas exteriores num clique**~~ (0.399.0) (Anotar ▸ Cotas exteriores): passar o rato sobre o edifício mostra-as, um clique
   pousa-as à volta de todo o pavimento, em qualquer direção (não só N/S/E/O); as filas por ordem de fora para dentro —
   o total, os cantos (saliências e reentrâncias), as paredes interiores que chegam à fachada, os vãos (as ombreiras ou os
   eixos); quais filas, a distância ao edifício e entre filas, e a referência das paredes na barra contextual.
4. ~~**Cotas interiores num clique**~~ (0.400.0) (Anotar ▸ Cotas interiores): um clique dentro de um compartimento — com Ambiente ou
   só fechado por paredes — cota-o: a largura e a profundidade de face a face; «corrida» (a linha atravessa o edifício
   pelo ponto do clique: cada compartimento e cada espessura de parede, de fora a fora); «com os vãos» (ao longo de cada
   parede do compartimento, os vãos e as paredes que chegam). Um botão para todos os compartimentos do pavimento.
5. ~~**Cota manual como nos programas BIM profissionais**~~ (0.401.0) (C): clicar as referências umas a seguir às outras (faces, eixos e núcleo das paredes,
   ombreiras e eixos dos vãos, eixos estruturais, cantos e pontos) — a referência sob o rato acende-se, o Tab passa à
   seguinte no mesmo sítio —, e um clique no vazio pousa a cadeia; «paredes inteiras» (um clique numa parede dá as duas
   faces, os vãos e as paredes que a cruzam); alinhada, linear (horizontal / vertical) e angular.
6. ~~**Editar as cotas como nos programas BIM profissionais**~~ (0.402.0) (Selecionar): pegas para mover a linha da cadeia, mover o texto, levar uma linha de
   chamada para outra referência; botão direito: apagar uma linha de chamada, acrescentar uma; «IG» iguala os
   segmentos (move as paredes / vãos do meio) e escreve IG; com um elemento escolhido, o valor das cotas presas a ele
   clica-se e escreve-se para o mover; duplo clique no valor: substituir pelo texto, prefixo, sufixo, texto por cima e
   por baixo.
7. ~~**A revisão:**~~ (0.402.0) capturas no WSL de cada passo (no ecrã e no PDF), a bateria GUI completa, o GUIA.
   (Unitários 779/779; janela 549 verificações, 3 refeitas sozinhas e passadas — 2 eram um teste que deixava a
   ferramenta em «eixos»; o desenho das cotas medido e acelerado: 128 cotas 0,28 → 0,06 s.)

### Propriedades e tipos para todos os elementos (pedido do dono do projeto, 2026-11-05)
O dono, com a captura das propriedades de uma superfície paramétrica: «vamos arrumar o painel de propriedades para
tornar visualmente mais interessante… pode ser mais bem organizado, destacando os títulos colapsáveis e com trama para
melhorar a distinção de parâmetros. Quero todos os elementos IFC tenham tipo, guardado e aplicado a outros elementos.»
Até aqui têm tipos (TypeSpec do catálogo, escolhidos no topo do painel e editados no editor de tipos) as paredes, lajes,
pilares, vigas, sapatas, portas, janelas, tubos, condutas e coberturas; as escadas, rampas, guardas, tetos e outros só
mostram o tipo; a superfície paramétrica, o piso (acabamento), os móveis e outros não têm.
1. ~~**O painel Propriedades:**~~ (0.414.0) os títulos dos grupos numa faixa própria, em negrito e mais altos, recolhíveis com um
   clique em todo o título; os subgrupos (Forma, Nervuras…) numa faixa mais leve; as linhas em faixas alternadas
   («trama»); os botões que não cabem na coluna dos valores em linha inteira. Cores só do tema, nos dois temas.
2. ~~**Tipos guardados e aplicados — o mecanismo e a superfície paramétrica:**~~ (0.414.0) «Guardar como tipo…» (nome) faz um tipo
   do elemento (IfcTypeObject da classe dele, os valores do tipo num pset); no topo do painel, a lista dos tipos dessa
   natureza: escolher um aplica-o ao elemento — ou a todos os escolhidos —; «Atualizar o tipo» leva as mudanças de um
   elemento ao tipo e a todos os elementos desse tipo (como «Editar tipo» num programa BIM profissional). Na superfície, o tipo é a forma
   (operação, divisões), os modificadores, a construção e o uso — não as curvas, que são de cada uma.
3. ~~**Os outros elementos sem tipo**~~ (0.415.0): piso, teto, revestimentos, escadas, rampas, paredes cortina e móveis
   com tipos guardados; as guardas com os seus tipos no cabeçalho; luminárias, terminais, equipamentos e perfis com o
   tipo do catálogo no cabeçalho (só mostrado). Ficam sem tipo, se o dono os quiser: elevador, calha, nicho, terreno,
   ambientes e os aparelhos de catálogo (trocá-los no lugar pede refazer o corpo).

### Estrutura fluida — desempenho como os programas BIM de código aberto (pedido do dono, 2026-11-15)
«Uma das razões porque o ArqSynth não tem performance é a estrutura do programa, e não somente a linguagem.» Estudo,
linha de base e fases em `docs/PLANO-ESTRUTURA-FLUIDA.md`. Feito na 0.597: a régua (`core/perf.py`, benchmark
«Edições», `scripts/sonda_janela.py`) e o começo da Fase 1 (painéis depois da imagem, exteriores e cortes estruturais
sem varrer). Na 0.598: formas simples sem o OpenCascade, memória e biblioteca de formas (secção 4-C). Pôr uma porta
305 → 57 ms; mover uma parede 414 → 108 ms. Na 0.599: exteriores, símbolos da vista e medidas sem forma (4-D): mover uma
parede 58 ms. Próximos passos na secção 5 desse documento.
### Aprender com um programa BIM de código aberto (pedido do dono do projeto, 2026-11-06)
«Encontrei um clone dos programas BIM profissionais que está com boa performance e gráfico muito interessante… gostei de poder simplesmente
selecionar e pegar qualquer elemento e arrastar para reposicionar. Gostei da verificação de acordo com a legislação, mas
vamos fazer isso melhor. Gostei do gráfico da parede em planta, do tipo e editar tipo, do painel de propriedades, da
navegação… podemos personalizar alguma coisa do nosso jeito.» Um programa BIM de código aberto (github.com/engdennylsonsantos-cloud/programas BIM de código aberto,
brasileiro, licença MIT) é um BIM no navegador (TypeScript, WebGL2/WebGPU). Estudado o código de 2026-11-05 (commit
9f0192e). A MIT deixa aproveitar ideias e algoritmos; o que se traduzir de perto leva o aviso de autoria MIT num
ficheiro de terceiros.

O que se viu, ponto a ponto (programas BIM de código aberto → ArqSynth 0.415):
- **Arrastar:** num programa BIM de código aberto escolhe-se e depois arrasta-se, só na planta; as paredes ligadas esticam, portas e janelas
  deslizam na parede, um só Ctrl+Z. Não há cotas nem medida escrita durante o arraste, nem móveis, nem 3D. No ArqSynth,
  arrastar com o Selecionar desenha a caixa (`tools/select.py`); mover é a ferramenta Mover (ponto base → destino).
- **Parede em planta:** as espessuras das linhas estão em mm de papel por escala (1:50 / 1:100 / 1:200) e passam para o
  ecrã a cada zoom — o corte sai grosso, as camadas finas; o fundo é a cor do material clareada para o papel (a
  alvenaria salmão), com a trama por cima; trama e linhas das camadas somem quando a parede fica fina demais no ecrã; o
  pormenor dos vãos segue o zoom; «linhas finas» só no ecrã. No ArqSynth o recorte e as junções já são do mesmo nível
  (junção pelo material, 0.320; níveis de detalhe), mas no ecrã todas as linhas têm 1–1,5 px e o corte é um cinzento
  escuro fixo (`render/batches.py`, `POCHE_COLOR`): as canetas só existem no papel.
- **Tipos:** o diálogo edita um rascunho (Aplicar / OK / Cancelar, cada um um Ctrl+Z), com o corte da parede ao vivo
  (núcleo marcado, espessuras, total), «usado em N paredes», Duplicar a partir do rascunho e Apagar bloqueado com
  «Substituir por…». O ArqSynth tem o editor com camadas e contagem (`ui/type_editor.py`), sem corte ao vivo.
- **Propriedades:** os valores que vêm do tipo levam um selo «tipo»; as exceções por elemento têm «usar o valor do
  tipo»; os campos aceitam contas (3,50+0,15) e mudam com as setas e a roda. O ArqSynth já tem procura no painel (o
  Programas BIM de código aberto não), multi-seleção e a vista sem seleção; não aceita contas (`core/units.py`, `parse_length`).
- **Navegação:** equivalente; dos programas BIM de código aberto vale só o zoom no 3D que pára antes da primeira superfície.
- **Legislação:** num programa BIM de código aberto só escadas (Blondel, espelho, cobertor, patamares, altura livre), rampas (tabela da NBR 9050
  editável no tipo, com «norma conferida») e portas / janelas dentro do diálogo do tipo. Os limites estão quase todos
  escritos no código, quase nenhuma mensagem cita o artigo, não há relatório nem «ignorar», e o lote / zoneamento ficou
  no papel. Os avisos vivem num botão do rodapé («2 avisos») com «Ir para». O ArqSynth não verifica legislação (o 2h+p
  da escada só se mostra) nem tem uma lista de avisos permanente.
- **Desempenho:** o ArqSynth já está medido e bem (57 imagens/s, escolher 1,6 ms, refazer uma parede 24 ms). Dos programas BIM de código aberto
  valem uma camada própria na placa para a pré-visualização (o arraste não mexe no resto) e um contorno provisório logo
  ao largar, com o exato a seguir.

Passos propostos (a ordem decide-a o dono):
1. ~~**Arrastar para mover, à nossa maneira:**~~ (0.427.0: com o Mover por baixo — snaps, distância escrita, Shift,
   Ctrl ao largar copia, Esc, paredes ligadas esticam, portas e janelas deslizam na parede; lajes, pisos, coberturas e
   terreno pela borda na planta; «Arrastar elementos» na barra da seleção. Por fazer: as cotas temporárias aos
   vizinhos durante o arraste, Alt para soltar as paredes ligadas, o fantasma das paredes que esticam.) Com o
   Selecionar, carregar num elemento — escolhido ou não — e arrastar
   move-o, na planta e no 3D (no plano de trabalho); a partir do vazio continua a ser a caixa; mais de 6 px conta como
   arraste. O ponto agarrado prende-se aos snaps e o destino também; cotas temporárias aos vizinhos durante o arraste e
   a distância pode escrever-se; as paredes ligadas acompanham (Alt solta-as); portas e janelas deslizam na parede, com
   fantasma, sem sair dela; Ctrl copia; Shift prende a ortogonal; Esc cancela; um só Ctrl+Z. Lajes, pisos e terreno
   agarram-se pela borda na planta (para a caixa não os levar sem querer); interruptor «Arrastar elementos» na barra da
   seleção, como nos programas BIM profissionais.
2. ~~**Paredes em planta no ecrã como no papel:**~~ (0.428.0: as canetas do estilo gráfico em mm de papel, pela escala
   da vista e pelo zoom — o contorno do corte com a de corte, mínimo 2 px, as costuras entre camadas e a trama com a da
   trama, mínimo 1 px, máximo 6 px; a trama sai quando 1 mm de papel tem menos de 2 px, as costuras com menos de 1;
   «Linhas finas» no Visualizar. Por fazer: o fundo do corte na cor do material clareada — hoje é o do estilo gráfico
   (branco na alvenaria), que o dono pode mudar em Estilos gráficos; as arestas vistas para lá do corte com a caneta
   «vista».) As canetas em mm por escala, convertidas a cada zoom (corte grosso,
   camadas finas, mínimo 1 px); o fundo do corte na cor do material clareada, como na folha, em vez do cinzento fixo,
   com a trama por cima; trama e linhas das camadas somem quando a parede fica fina demais; o pormenor dos vãos pelo
   zoom; botão «Linhas finas» (só no ecrã). Cores do tema, papel branco.
3. ~~**Editar tipo com corte ao vivo:**~~ (0.429.0: o corte desenhado — cor e trama do material, núcleo, espessuras,
   total, exterior / interior —, OK / Cancelar / Aplicar, Onde se usa, apagar em uso substituindo por outro num só
   Ctrl+Z; Duplicar já partia do rascunho.) Na parede, laje, piso e cobertura, o corte das camadas desenhado no editor (face
   exterior / interior, núcleo, espessuras, total), que muda a cada valor; rascunho com Aplicar / OK / Cancelar;
   Duplicar a partir do rascunho; tipo em uso: «Substituir por… e apagar»; «Onde se usa» (escolhe e enquadra).
4. ~~**Propriedades mais rápidas:**~~ (0.430.0: contas em `parse_length` — nas Propriedades, nos dados IFC e nas
   Medidas; ↑ ↓ e a roda nos comprimentos; o selo «tipo» que abre o tipo; «↺» para voltar ao valor do tipo nos dados
   IFC. As áreas e volumes já não atrasavam o clique.) Selo «tipo» nos valores do tipo (clique → Editar tipo); exceções por elemento com
   «usar o valor do tipo»; contas nos campos (3,50+0,15; 2*1,20; com unidades); setas ↑↓ e roda a ajustar; áreas e
   volumes calculados sem atrasar o clique.
5. ~~**Avisos do modelo sempre à vista:**~~ (0.431.0: o pacote «Modelo» no Verificador — paredes sobrepostas,
   elementos repetidos, ambientes não fechados, vários ambientes no mesmo espaço; no rodapé, na faixa, no painel com Ir
   para e Exceção com nota, na ficha; desligável. **A secção «Aprender com um programa BIM de código aberto» fica completa (0.427–0.431).**)
   No rodapé «⚠ 3 avisos» / «✓ sem avisos»; a lista por gravidade e categoria;
   «Ir para» abre a planta, enquadra e escolhe todos os elementos envolvidos; «Ignorar, com nota»; exportar. Calculados
   em fundo depois de cada edição.
6. ~~**Verificação regulamentar**~~ (0.416–0.426: o Verificador, os seus 9 passos) — desenhada a seguir, na secção «O Verificador» (o dono, a 2026-11-06: Portugal e
   Cabo Verde primeiro, com lugar para outros países).

### O Verificador — legislação e boas práticas a vigiar o projeto (pedido do dono do projeto, 2026-11-06)
«Vamos seguir a legislação portuguesa e o código técnico de Cabo Verde, mas quero que tenha espaço para outras
legislações, pois o programa pode ser utilizado noutros lugares. Quero um sistema de verificação melhor e mais
abrangente. Enquanto o arquiteto estiver a fazer o seu projeto, esse sistema deve vigiar e verificar. Por exemplo, o
arquiteto faz uma sala; quando colocar os ambientes, o verificador entenderá a tipologia — por exemplo um T2 — e pode
verificar a área da sala; se for inferior à legislação, coloca uma mensagem no rodapé com fundo vermelho de alerta.
É bom verificar a largura da escada, a inclinação da rampa, a largura da porta, o pé-direito, as áreas dos
compartimentos, a ventilação e a iluminação… incompatibilidade de material e outras coisas.»

**O que a legislação obriga o sistema a saber fazer** (lido nos textos, 2026-11-06):
- **Portugal:** o RGEU continua em vigor. O DL 10/2024 (Simplex urbanístico) revogava-o a 1 de junho de 2026; o DL
  108/2026 adiou a revogação até entrar o diploma das regras técnicas dos edifícios; o Despacho 12528/2026 (15 de
  outubro) só criou a equipa que prepara o Código da Construção. Quando este chegar, troca-se o pacote, não o programa.
  O DL 10/2024 também mexeu no art. 66.º (áreas). Acessibilidades: DL 163/2006 e alterações; incêndio: SCIE; térmica:
  REH. Os textos consolidados do Diário da República não se leem fora do navegador: os valores de Portugal tiram-se do
  texto oficial com o dono.
- **Cabo Verde:** Código Técnico da Edificação (CTE), Portaria conjunta n.º 4/2012 (impressa «4/2011»), B.O. I Série n.º
  2, de 12 de janeiro de 2012, ao abrigo do DL 18/2011; não achei revisões depois (confirmar com o dono). Lido o texto
  todo. Mostra os tipos de regra que o motor tem de saber — e não basta comparar números:
  - limites por uso do compartimento: pé-direito de habitação, mais baixo em vestíbulos, corredores, instalações
    sanitárias e arrumos; em tetos inclinados, o mínimo em 80 % da área (art. 27.º);
  - tabelas pela tipologia: áreas mínimas da sala, cozinha, quartos e suplementos (art. 40.º, Anexo I — no T2 a sala
    pede 14 m²) e a área bruta do fogo, com regra própria para medir o fogo (art. 40.º n.º 4 e n.º 10, Tn = 1,2 × Ahab);
  - figuras que têm de caber: um círculo na sala, um quadrado nos quartos, um cilindro livre na cozinha, a profundidade
    face à fachada com vãos (art. 41.º); um círculo de 1,50 m no patamar que as portas não varram (art. 35.º);
  - proporções: envidraçado contra a área útil a até 6 m do vão (art. 76.º); obstáculo fronteiro a mais de metade da
    sua altura (art. 77.º); horas de sol direto no compartimento maior (art. 78.º);
  - presença de equipamento: lava-loiça, bancada e exaustão na cozinha (art. 42.º);
  - dependências do edifício: a largura da escada comum muda com a altura do edifício (art. 35.º); elevador a partir de
    certo número de pisos (art. 37.º); o nível da intervenção em edifício existente, I a IV (art. 6.º);
  - materiais e espessuras: espessuras mínimas das paredes pelo material e pela função (art. 92.º, Anexo II);
    pavimentos de locais húmidos e em contacto com o solo (arts. 98.º–100.º);
  - lei supletiva: no que o CTE não cobre aplica-se a regulamentação portuguesa (art. 4.º); os municípios
    pormenorizam (art. 5.º); exceções por vontade expressa do dono de obra (art. 27.º n.º 7).

**Como funciona — cinco peças:**
1. **O leitor (perceber o projeto).** O uso de cada ambiente — sala, quarto, cozinha, instalação sanitária, corredor,
   vestíbulo, arrumos, tratamento de roupa, varanda, garagem… — pelo nome e pelo que lá está dentro (sanita ou duche →
   instalação sanitária; lava-loiça e bancada → cozinha; cama → quarto, cama de casal → quarto de casal), mostrado nas
   Propriedades com o porquê («Quarto — pelo nome e pela cama») e corrigível. O **fogo**: os ambientes ligados por portas
   a partir de uma porta de entrada (para o exterior ou para um espaço comum); numa moradia, um fogo. A **tipologia** Tn
   pelo número de quartos de dormir (CTE art. 40.º n.º 1), viva, na etiqueta da planta e nas Propriedades. O
   **edifício**: uso, altura, número de pisos, obra nova ou intervenção (nível I–IV). Nos elementos: largura útil da
   porta (o vão livre com a folha a 90°), área envidraçada e de ventilação de cada janela e se dá para o exterior,
   espelho, cobertor, largura e altura livre da escada, inclinação e lanços da rampa, altura das guardas, camadas e U
   das paredes.
2. **Os medidores.** Uma biblioteca de medidas feitas no programa e testadas, cada uma com um nome que as regras usam:
   área útil, área bruta do fogo, pé-direito (o mínimo e a percentagem da área acima de um valor), maior círculo e
   maior quadrado inscritos, menor dimensão, profundidade face à fachada, envidraçado ÷ área útil, distância a
   obstáculos, horas de sol (o sol do terreno, 0.365), largura útil, zonas livres das portas e das louças (0.140), 2e+c,
   desnível por lanço, U. Uma regra nova não pede programação; uma medida nova, sim.
3. **Os regulamentos (as regras são dados).** Um pacote por país — Portugal e Cabo Verde primeiro; Brasil, Angola,
   Moçambique… quando vierem —; cada diploma com a data, as alterações, o estado (em vigor, revogado, proposta) e a
   fonte; cada regra com o artigo (n.º e alínea), o texto curto, onde se aplica (ambiente de um uso, fogo, porta de
   entrada, escada comum, rampa, parede exterior, par de camadas, edifício, lote), a condição sobre os medidores (≥, ≤,
   entre, tabela pela tipologia, conta simples), a gravidade e a correção sugerida. Por projeto: o país, os diplomas à
   data do pedido de licença, o regulamento municipal / PDM (os valores escritos pelo arquiteto) e as regras do
   gabinete; Cabo Verde chama Portugal como supletivo. Cada valor fica «a confirmar» até o arquiteto o conferir no texto
   publicado. O projeto guarda a cópia das regras com que foi verificado (a ficha de 2026 não muda com o pacote de
   2027; atualizar é um botão). Um editor de regulamentos no programa — tabela, sem programar — e «duplicar um país»
   para adaptar a outro.
4. **O vigilante.** Depois de cada edição (cada passo de Ctrl+Z) refazem-se só as regras do que mudou e do que depende
   disso (o ambiente ← as paredes, portas e janelas à volta; o fogo ← os seus ambientes; a escada ← a laje de cima, pela
   altura livre), em fundo, depois de ~0,3 s parado, nunca durante uma órbita ou um arraste; o resultado guarda-se por
   elemento até ele mudar. Meta: menos de 50 ms por edição; ao abrir, o projeto todo em fundo. Ao desenhar: a porta, a
   escada e a rampa mostram ✓ / ⚠ na barra da ferramenta antes do clique; ao pousar um ambiente, o uso, o fogo e a
   tipologia refazem-se e a área é comparada logo.
5. **Mostrar e agir.**
   - **Rodapé:** um indicador permanente — verde «✓ Cumpre o CTE», âmbar «⚠ 2 recomendações», vermelho «✗ 3
     incumprimentos». Quando a última ação cria um incumprimento, a faixa do rodapé fica vermelha com a frase inteira:
     «✗ Sala do fogo A (T2): 12,40 m² — CTE, art. 40.º e Anexo I: mínimo 14,00 m²   [Ir para] [Porquê] [Exceção]», até à
     ação seguinte.
   - **Na vista:** o ambiente ou o elemento que falha com uma trama vermelha transparente e um ⚠; desliga-se.
   - **Propriedades:** um grupo «Verificação» em cada elemento e ambiente — cada regra com ✓ / ✗, o medido, o exigido e
     o artigo.
   - **Painel Verificação:** por fogo → ambiente → regra, ou por diploma; filtros (incumprimentos, recomendações,
     exceções, a confirmar); «Ir para» abre a planta, enquadra e escolhe todos os envolvidos; «Corrigir» quando a
     resposta é única (o número de degraus, o tipo de porta seguinte que cumpre, o corrimão que falta); «Exceção» com a
     justificação (vontade do dono de obra, edifício existente…), quem e quando.
   - **Ficha de verificação** em PDF e XLSX para o licenciamento: diploma, artigo, exigido, projeto, estado, exceções
     justificadas; o quadro de áreas por fogo com a tipologia.
   - Nunca bloqueia: avisa.
   - **Tudo num só lugar:** o mesmo rodapé e o mesmo painel juntam o que já se verifica noutros sítios, cada um como
     uma fonte com o seu filtro — a coerência do modelo (vãos fora da parede, paredes sobrepostas, ambientes abertos),
     as boas práticas dos materiais, os conflitos entre disciplinas, a elétrica, a estrutura (EC2 / EC6) e o IFC para
     certificação (IDS).

**Materiais incompatíveis (pacote «Boas práticas», à parte da lei, desligável):** cada material ganha uma família (gesso
cartonado normal ou hidrófugo, madeira, aço, alumínio, cobre, zinco, betão, argamassa de cimento ou de cal, pedra, EPS,
XPS, lã mineral, betume, PVC, vidro…); as regras olham para as camadas que se tocam e para o material no seu sítio — gesso
normal em instalação sanitária ou cozinha; madeira em contacto com o terreno; metais em contacto que corroem (alumínio
com cobre, zinco com cobre); poliestireno com produtos betuminosos com solventes; argamassa de cimento sobre alvenaria
antiga de cal; local húmido sem revestimento impermeável; parede mais fina do que o mínimo do seu material e função
(CTE Anexo II); U da parede exterior acima do máximo (REH, em Portugal). Cada regra diz o porquê.

**O que verificar, por tema** (Cabo Verde lido no CTE; Portugal a fixar no texto oficial):

| Tema | Cabo Verde (CTE) | Portugal |
|---|---|---|
| Pé-direito | art. 27.º | RGEU, art. 65.º |
| Áreas dos compartimentos e dos fogos pela tipologia | art. 40.º e Anexo I | RGEU, arts. 66.º–67.º (DL 10/2024) |
| Forma dos compartimentos | art. 41.º | RGEU |
| Iluminação, ventilação, obstáculos, sol | arts. 76.º–78.º | RGEU |
| Portas e zonas livres | arts. 30.º e 115.º | DL 163/2006 |
| Escadas, rampas, corredores, passagens | arts. 35.º–39.º | RGEU; DL 163/2006 |
| Cozinha e instalações sanitárias | arts. 42.º–43.º | RGEU; DL 163/2006 |
| Elevador | art. 37.º | DL 163/2006 |
| Paredes e pavimentos (material, espessura, humidade) | arts. 92.º, 98.º–100.º, Anexo II | — |
| Urbanismo: parâmetros, alturas de fachada, afastamentos, pátios | arts. 19.º–23.º e regulamento municipal | PDM; RGEU |
| Incêndio | arts. 59.º–62.º (remete para legislação própria) | SCIE (mais tarde) |
| Térmica | art. 79.º | REH |

**Passos (uma versão cada, parar em cada um para o dono testar):**
1. ~~**O leitor:** uso dos ambientes (nome e equipamento), fogos e tipologia automáticos, na planta e nas Propriedades,
   corrigíveis~~ (0.416.0; o uso e os fogos no IFC ao gravar — IfcSpace.ObjectType, IfcZone —, calculados em memória
   a cada mudança). As Propriedades do projeto (país, regulamentos, tipo de obra, uso e altura do edifício) passam
   para o passo 2, com os regulamentos.
2. ~~**O motor, o vigilante e o rodapé:** o formato dos pacotes, os primeiros medidores (área útil, área bruta do fogo,
   pé-direito, largura útil das portas), a vigilância por edição, a faixa do rodapé, o grupo Verificação nas
   Propriedades; o pacote de Cabo Verde com os arts. 27.º, 30.º, 40.º e o Anexo I. Teste: um T2 com a sala pequena → o
   rodapé vermelho~~ (0.417.0; e as Propriedades do projeto que eram do passo 1: país, uso, obra, altura; o
   indicador ficou à esquerda do rodapé — à direita empurrava os botões do rodapé a 1280 px).
3. ~~**O painel Verificação:** a lista, Ir para, Exceção com justificação, filtros, as marcas na vista; as verificações que
   já existem entram como fontes~~ (0.418.0; as exceções no IFC com as definições do projeto; as outras verificações a
   um clique no mesmo painel — os resultados delas continuam nas janelas próprias).
4. ~~**Escadas, rampas, corredores e guardas:** os medidores e as regras dos arts. 35.º–39.º~~ (0.419.0; e a forma
   dos compartimentos do art. 41.º, as instalações sanitárias do 43.º, a circulação do 44.º, os arrumos do 45.º e as
   guardas do 131.º). Por fazer: os corrimãos (número e prolongamentos, arts. 35.º e 36.º), os patamares, a altura
   livre das rampas; ✓ / ⚠ na barra das ferramentas ao desenhar e «Corrigir» (o vigilante já avisa 0,3 s depois de
   cada clique).
5. ~~**Iluminação, ventilação e forma:** envidraçado ÷ área até 6 m, círculos e quadrados inscritos, profundidade,
   obstáculos fronteiros~~ (0.420.0; os círculos e quadrados vieram na 0.419). Por fazer: as **horas de sol** (art.
   78.º: cinco horas entre as 7 e as 17 horas solares — o texto não diz em que dia do ano; perguntar ao dono) e a
   **profundidade face à fachada** (art. 41.º a).
6. ~~**Portugal:** RGEU, DL 163/2006; Cabo Verde → Portugal supletivo~~ (0.421.0; o RGEU do texto da Ordem dos
   Arquitectos — redação do DL 650/75 — e do consolidado da PGD Lisboa até ao DL 108/2026; o DL 163/2006 do texto de
   2006: confirmar com o dono as alterações do DL 10/2024 ao art. 66.º e as de 2014–2019 às normas técnicas). Por
   fazer: o **U do REH** (os máximos pela zona climática, Portaria 138-I/2021 — preciso do quadro) e a **SCIE**.
7. ~~**Materiais e boas práticas:** as famílias, as camadas em contacto, o material no seu sítio~~ (0.422.0; o CTE
   arts. 92.º n.º 3, 98.º e 99.º n.º 1 a); um pacote «Boas práticas» para qualquer país, só avisos e só onde a lei do
   projeto não diz nada, que se desliga nos Regulamentos do projeto; a verificação de um edifício de 2161 elementos
   em ~0,6 s por edição). Por fazer: **as espessuras do Anexo II** do CTE (preciso do quadro — o B.O. que li não o
   traz legível) e os materiais pela sua posição em altura (o corte de humidade na base das paredes).
8. ~~**Urbanismo:** lote e estremas (do terreno), índices, alturas de fachada, afastamentos, os valores do regulamento
   municipal / PDM por projeto~~ (0.423.0: a ferramenta Lote — retângulo, polígono, contorno do terreno — no `IfcSite`
   «FootPrint»; a frente escolhida ou a estrema mais perto da entrada; o pacote «Plano municipal» feito dos valores
   escritos para o projeto; a construção dentro do lote. 0.424.0: CTE arts. 21.º, 22.º, 23.º a) e 24.º n.º 2; RGEU
   arts. 59.º, 60.º e 62.º § 2.º; o uso «Pátio»; a verificação aos bocados, sem prender a janela). Por fazer: o lote
   escolhido com o rato e as suas pegas (hoje redesenha-se); o lote nas tabelas; o art. 21.º n.os 2–4 (elementos
   recuados, fachadas contíguas, terreno em declive), o 23.º b)–g) (acesso ao pátio, cotas) e o 24.º n.os 3–4.
9. ~~**A ficha de verificação** (PDF e XLSX) e o **editor de regulamentos** (duplicar um país para outro)~~ (0.425.0:
   o projeto, os regulamentos, o lote e o plano municipal, o quadro de áreas, regra a regra por artigo, as exceções;
   no PDF as regras de muitos sítios resumidas. 0.426.0: o editor — limites, gravidade, conferido, ativa; os do programa
   nunca alterados, as mudanças numa cópia do arquiteto que vale em vez deles; Novo país a partir de outro).

**O Verificador está completo nos 9 passos (0.416–0.426).** Ficam anotados, para quando o dono decidir: as horas de sol
(art. 78.º: em que dia do ano), o art. 41.º a), o U do REH (o quadro da Portaria 138-I/2021), a SCIE, os corrimãos e os
patamares, ✓/⚠ ao desenhar e «Corrigir», as espessuras do Anexo II do CTE, o lote escolhido com o rato e as suas pegas.

**Decisões do dono antes do passo 1** (formato dos dados, difíceis de desfazer):
- O uso dos ambientes e os fogos no IFC: o uso em `IfcSpace.ObjectType` e cada fogo uma `IfcZone` com a tipologia
  (um programa BIM profissional e os outros programas leem-nos) — proposta.
- Os pacotes de regras: ficheiros JSON numa pasta «regulamentos» do programa (um por diploma) e a cópia usada no
  `.arqsynthbim` do projeto — proposta.
- As fontes: Cabo Verde do texto do B.O. de 2012 que li (o dono confirma se houve alterações); Portugal do texto
  consolidado oficial (o dono traz ou confirma).

### O painel «Desenhar» dos programas BIM profissionais, completo (pedido do dono do projeto, 2026-11-07)

O dono: «nos programas BIM profissionais temos algumas outras ferramentas interessantes que não devemos deixar de fora; estude esses comandos
e crie para o ArqSynth. por exemplo criar por seleção, o arco por seleção de 2 elementos, criar com offset a x
distância etc». As formas já estão em ícones na barra de parâmetros (0.450). O estudo, ferramenta a ferramenta:

| Programas BIM profissionais (Modificar ▸ Colocar ▸ Desenhar) | ArqSynth hoje | Passo |
| --- | --- | --- |
| Linha, Retângulo, Círculo | Parede e Linha | — |
| Polígono inscrito / circunscrito | Círculo com lados (só linhas) — 0.456–0.458: em tudo | 5 |
| Arco início-fim-raio, arco centro-pontas | Arco de 2 pontos e de centro (linhas); parede só de 3 pontos | 4 |
| Arco tangente na ponta | «Linha com arcos» (linhas, Tab); parede não | 4 |
| **Arco de concordância** (escolher 2 elementos) | não há | 2 |
| Spline | Bézier | — |
| Elipse, elipse parcial | não há — 0.456–0.458: lajes, regiões, linhas | 5 |
| **Escolher linhas** (criar sobre uma linha ou aresta existente) | só a varinha (2 linhas paralelas de um desenho) | 1 |
| Escolher faces / escolher paredes | «Por face» / a varinha (laje dentro das paredes) | — |
| Barra: **Afastamento** (a X da linha desenhada ou escolhida) | não há | 1 |
| Barra: **Raio** (cantos arredondados ao desenhar em cadeia) | só no perfil (Alt + clique num canto) | 3 |
| Barra: **Cadeia** (desligada: troços soltos) | sempre em cadeia | 3 |

1. ~~**Afastamento e Escolher linhas** (Parede e Linha)~~ (0.451.0: `tools/pick_lines.py`; a parede desenhada fica à
   esquerda do sentido do desenho, a escolhida do lado do rato; nas lajes / pisos ainda não).
2. ~~**Arco de concordância**~~ (0.452.0: `core/fillet.py`, `IfcModel.fillet_walls`, `line_edit.fillet_lines`. Por
   fazer: a parede curva fica tangente às duas mas sem junta registada — mover uma parede depois não arrasta o
   arco).
3. ~~**Raio e Cadeia** na barra da Parede e da Linha: com «Raio» ligado, cada canto da cadeia sai arredondado com esse
   raio; com «Cadeia» desligada, cada troço começa num clique novo.~~ (0.453.0: o Raio só na Parede — nas linhas o
   arco de concordância acrescenta vértices e a cadeia continua do último; fica por fazer o Raio da Linha.)
4. ~~**Arcos da parede como os dos programas BIM profissionais**: início-fim-raio, centro-pontas e tangente na ponta (continuar a cadeia em
   arco).~~ (0.454.0: o «Arco» que havia é o início-fim-raio; novos `arcs.arc_tangent` / `arc_from_centre`; a cadeia
   passa de «Linha» a «Arco tangente» e volta sem se partir. Por fazer: o arco e a parede reta que se tocam não
   ficam ligados — mover uma não arrasta a outra.)
5. ~~**Polígonos e elipses**: polígono inscrito e circunscrito (paredes, linhas, lajes, regiões) e elipse / elipse
   parcial (linhas, regiões, desenho 2D).~~ (0.456.0: lajes, pisos, tetos, regiões e máscaras; 0.457.0: paredes;
   0.458.0: na fila «Desenhar» da Linha — o Círculo desenha-os —, a elipse uma face, a elipse parcial uma meia elipse
   escolhida inteira, os semieixos nas cotas temporárias. Fica por fazer: as linhas do Desenho 2D sem elipse.)
6. ~~**Concordância como nos programas BIM profissionais em tudo o que se desenha**~~ (0.455.0, o dono: «o arco não é um arco, mas um monte
   de segmentos… tentei no polígono… também na região, máscara»): nas linhas um arco verdadeiro, escolhido inteiro, o
   raio na cota temporária e nas Propriedades (as linhas seguem, tangentes); no canto de um polígono; no Desenho 2D
   (região, máscara, polilinha, retângulo: o lado guardado como arco — «bulge»; duas linhas: um arco 2D). Teste na
   janela real: `tests/gui_desenho_tecnico.py`. Por fazer: mudar depois o raio no polígono e na região. (0.459.0: no
   polígono feito — um clique no contorno escolhe o lado ou o arco inteiro, `core/arc_runs.py`; na região ainda não.
   Também a parede por «Escolher linhas» sobre um arco inteiro e a cota do raio da parede curva, uma concordância
   continuando tangente.)
7. ~~**Laje, Piso, Teto e Região com as mesmas opções**~~ (0.456.0, o dono, 2026-11-07: «Sim, põe»): polígono inscrito /
   circunscrito, elipse, Escolher linhas (o contorno das linhas clicadas), Afastamento e Raio dos cantos —
   `core/outline_shapes.py`, os contornos como `core/outline_loops` (arcos e Bézier). Falta: a Cobertura (as suas
   formas são outras), a elipse parcial e os polígonos na Parede e na Linha (passo 5).

### Estrutura metálica e pormenores de fabrico (pedido do dono do projeto, 2026-11-09)
«Faça plano para inserir a parte metálica e detalhes estruturais», com um programa de estruturas metálicas como referência
(de código aberto, licença Apache 2.0, JavaScript, versão 0.9). Estudado a 2026-11-09 (a página, a pasta `app/` e os ficheiros `connections.js`, `profiles.js`, `marks.js`,
`shop.js`, `nc1.js`, `rebar.js`, `rc/*`, `nest.js`, `erection.js`, `constructability.js`). A Apache 2.0 deixa aproveitar
ideias e código; o que se traduzir de perto leva o aviso de autoria (NOTICE) num ficheiro de terceiros, como os programas BIM de código aberto.

**O que um programa de estruturas metálicas faz** («modela-se uma vez, os desenhos de fabrico seguem»):
- perfis de catálogos (AISC; europeus IPE, HEA, HEB, UPN; ingleses UB, UC, tubos SHS/RHS/CHS — 2311 secções; sem HEM,
  UPE nem as cantoneiras e tubos EN), chapas paramétricas «PL t×l»;
- seis ligações, cada uma guardada só como {tipo, peças, parâmetros} e refeita a cada mudança (as chapas, os furos, os
  parafusos, as soldaduras e os recortes vão atrás das peças): chapa de topo (rente ou estendida), cutelo de alma (fin
  plate), chapa de base (chumbadouros, nervuras, argamassa, cutelo de corte), gousset de contraventamento (cantoneira,
  chapa ou tubo), emenda com cobrejuntas, meia-esquadria com chapas; os nós achados sozinhos (ponta de viga num pilar,
  diagonal num elemento, pontas em linha, dois perfis num nó, pilar sem pilar por baixo) e «copiar para os nós iguais»
  (mesmos perfis, mesma face); avisos pelo EN 1993-1-8 Quadro 3.3 (e1, e2 ≥ 1,2 d0; p1 ≥ 2,2 d0; p2 ≥ 2,4 d0) e de
  encaixe — sem cálculo de resistência;
- marcas de peça e de conjunto: a mesma marca quando perfil, material, comprimento, furos, recortes e cortes são iguais
  (1 mm), também virada; conjuntos = peça principal + as soldadas; numeradas de novo a cada vez (sem marcas estáveis);
- desenho de cada peça (alçado, planta do banzo com furos, corte; cotas dos furos em cadeia, recortes, ângulos; «n × Ø d»;
  carimbo com marca, perfil, material, comprimento, quantidade, peso) — sem desenhos de conjunto nem símbolos de
  soldadura;
- DSTV NC1 para as máquinas de corte e furação (blocos ST, AK, BO, EN), corte de barras (6/12 m, serra 3 mm, sobras
  ≥ 500 mm aproveitáveis), listas de material e de parafusos;
- armaduras: varões à mão e por elemento (viga, pilar, laje, parede, sapata), formas BS 8666, amarrações e emendas pelo
  EC2, verificações de recobrimento e espaçamento, mapa de armaduras;
- montagem (pesos, centro de gravidade, ordem pelas fases e pelos apoios, grua) e construtibilidade (espaço para a
  chave, soldaduras, furos de escoamento para a galvanização).

**O que o ArqSynth tem (0.493):** toda a parte de betão armado — modelo analítico, ações, pórtico 3D e cascas, EC2,
armaduras `IfcReinforcingBar` com formas BS 8666 e emendas a 12 m, mapa de armaduras, desenhos de estrutura e de
armaduras, pormenores tipo (Fase 9). Da metálica só há o material «Aço estrutural S275», o Steel/Wood frame (0.437,
com montantes que são caixas) e as chapas de base dos guardas-corpos. Os pilares e as vigas só têm secções retangular,
circular, L e T (`ifc/catalog.py` `TypeSpec`, `ifc/model.py` `ensure_type`); não há perfis I/U/tubos, `IfcPlate`,
parafusos, soldaduras, cortes 3D nas pontas, vigas inclinadas, contraventamentos, treliças, marcas, desenhos de fabrico
nem DSTV. O modelo analítico avisa «fora do dimensionamento do EC2» nos elementos que não são de betão. O addon também
não tem metálica (só o Steel frame e as ideias do Profile Pen, dos cortes da carpintaria e do corte das barras de 12 m).

**Onde o ArqSynth deve ser melhor:** em IFC nativo (as peças, as ligações e os conjuntos lidos pelos programas BIM profissionais e pelo
Programas de estruturas metálicas); ligações que nunca se partem ao mexer nas peças, como as paredes; marcas estáveis (não mudam enquanto a peça não
muda); desenhos de conjunto com símbolos de soldadura (ISO 2553); verificação pelo EC3 sobre o modelo analítico que já
existe; tudo em português e pelas normas europeias.

Passos propostos (cada um uma ou mais versões; a ordem decide-a o dono — a recomendada é esta):
1. ~~**Catálogo de perfis e classes de aço.**~~ (0.494.0: `core/steel.py` com 400+ perfis conferidos contra as massas
   publicadas, propriedades pelo contorno, S235–S460; «Perfil de aço» no Editar tipo; IFC com o perfil verdadeiro e o
   nome normalizado; peso nas quantidades e nas Propriedades; etiquetas das plantas de estrutura. Fica para depois: o
   perfil cortado cheio a preto nas escalas 1:100+, o `Pset_ProfileMechanical` no IFC, os tubos laminados a quente EN
   10210 e as madres de fabricantes.) Perfis pela EN 10365 (IPE, HEA, HEB, HEM, UPN, UPE), EN 10056-1
   (cantoneiras de abas iguais e desiguais) e EN 10210/10219 (tubos quadrados, retangulares e redondos), perfis
   enformados a frio C, Z e Ω
   (madres) e chapa. Cada um com h, b, tw, tf, r, área, kg/m, área de pintura, Iy, Iz, Wel, Wpl, It, Iw, raios de
   giração (o que o EC3 vai pedir). Classes S235, S275, S355 e S460 com fy e fu pela espessura (EN 10025-2; EC3-1-1
   Quadro 3.1). Tipos «Viga IPE 300 — S275» em Gerenciar ▸ Tipos e no Editar tipo, com a escolha no catálogo (família ▸
   tamanho). IFC: `IfcIShapeProfileDef`, `IfcUShapeProfileDef`, `IfcLShapeProfileDef`, `IfcRectangleHollowProfileDef`,
   `IfcCircleHollowProfileDef`, `IfcCShapeProfileDef`, `IfcZShapeProfileDef` com o nome normalizado («IPE300») num
   `IfcMaterialProfileSet`. Nas plantas e cortes, o perfil cortado cheio a preto (a forma real em 1:20/1:50, uma linha
   grossa em 1:100+). Os dados são das normas (medidas não têm autor); não se copia a tabela dos programas de estruturas metálicas.
2. **Peças metálicas.** (0.495.0, a primeira parte: a ferramenta Peça metálica entre dois pontos — viga, pilar,
   contraventamento, madre, elemento; inserção, rotação, cotas ou pontos 3D —, contraventamento em X ou diagonal entre
   dois pilares, as vigas de aço à face dos pilares a 10 mm. 0.496.0: meia-esquadria entre duas peças, recorte
   automático de uma viga de aço sobre outra, cortes e recortes guardados por ponta. Falta: o corte por um plano à
   escolha, as peças a seguirem os pilares quando estes se mexem — vai com as ligações, passo 3 —, e as Tabelas
   «Estrutura metálica» — vai com as marcas, passo 5.)
   Pilar e viga com perfil (as ferramentas que já existem, com o catálogo), viga inclinada (dois
   pontos com cotas, ou pela inclinação), contraventamento (diagonal, em X, em K, entre pilares ou na cobertura), o ponto
   de inserção (os 9 e o eixo) e a rotação do perfil. As pontas como nos programas de estruturas metálicas: a viga pára na face do pilar (banzo ou
   alma) com uma folga, recorte (cope) quando o banzo bate, meia-esquadria entre duas vigas (joelho de pórtico), corte
   por um plano. Arrastar um pilar leva as vigas ligadas (como as paredes). `IfcBeam`, `IfcColumn`, `IfcMember`
   (BRACE, PURLIN), peso nas Propriedades e nas Tabelas (categoria nova «Estrutura metálica»).
3. **Ligações.** (0.497.0: o motor das ligações — `ifc/steel_connections.py`, {tipo, peças, parâmetros} num
   `IfcElementAssembly`, refeitas no fim de cada comando que muda as peças, apagadas inteiras — e a **chapa de base**
   com os chumbadouros e a soldadura, medidas nas Propriedades, avisos do EC3-1-8. 0.498.0: **chapa de topo** e
   **cutelo** nas pontas das vigas que chegam a pilares de aço. 0.503.0: **gousset** dos contraventamentos em
   cantoneira nos pilares — chapa recortada soldada à alma, contraventamento recuado e aparafusado —, posto pelo
   Pórtico de nave nas paredes. 0.504.0: **apoio de madre** — orelha soldada ao banzo da asna, madre C/Z/U aparafusada
   pela alma —, posto pelo Pórtico de nave em todas as madres (que passam 15 cm além das empenas). 0.505.0:
   **«Aplicar aos nós iguais»** nas Propriedades de cada ligação (as medidas para as iguais, a ligação posta nos nós
   iguais sem ela). 0.506.0: **viga–viga** — o cutelo também na alma de uma viga principal. 0.513.0: o **joelho
   aparafusado** (chapas de topo na meia-esquadria do joelho e da cumeeira; opção do Pórtico de nave). Faltam: o
   gousset dos tubos (ranhura) e no telhado (sobre as asnas, com a cantoneira rodada), cantoneiras de alma, emenda,
   chapa de topo na alma de uma viga principal, o joelho com chapa estendida e esquadro (haunch).
   Anotado: as duas diagonais de uma cruz ficam no mesmo plano — no real uma vai de cada lado do gousset/da outra.)
   Como as seis dos programas de estruturas metálicas, com os nomes daqui — chapa de base, chapa de topo (rente ou estendida),
   cutelo de alma, cantoneiras de alma (a mais), emenda com cobrejuntas, gousset de contraventamento, joelho com chapas —
   e a ligação madre–asna (cantoneira de apoio). Guardadas como {tipo, peças, parâmetros} e refeitas quando as peças
   mudam; os nós achados sozinhos; «Aplicar a todos os nós iguais»; avisos de disposição do EC3-1-8 (Quadro 3.3) e de
   encaixe (chapa mais larga que o banzo, espaço para a chave). Parafusos M12–M30 classe 8.8/10.9 com anilhas e porcas
   (comprimento pelo aperto), chumbadouros, soldaduras de ângulo com a espessura. IFC: `IfcPlate`,
   `IfcMechanicalFastener` (BOLT, ANCHORBOLT), `IfcFastener` (WELD), os furos como `IfcOpeningElement` nas peças, tudo
   num `IfcElementAssembly` por conjunto. Uma ligação escolhida mostra os parâmetros nas Propriedades (com «Editar
   tipo» para os tipos de ligação, como nos programas BIM profissionais).
4. **Estruturas prontas** (0.499.0: o **pórtico de nave** — ferramenta com dois cliques, pórticos com joelhos e
   cumeeira em meia-esquadria, madres, contraventamentos em X nas pontas, chapas de base. 0.507.0: a **treliça** de
   banzos paralelos — Pratt, Howe, Warren — com dois cliques. 0.508.0: o **piso metálico** pelo Sistema de vigas com
   um tipo de aço (secundárias nas almas das principais, recortadas, com cutelo, a seguirem o vão). 0.509.0: a
   **escada metálica** reta — degraus abertos em grelha ou chapa xadrez entre vigas de escada em UPN, cortadas no
   chão e no piso de cima. Faltam: a treliça de duas águas, as ligações dos nós da treliça (gousset), a escada
   metálica em L/U com patamar e as ligações dos degraus às vigas, e a nave, a treliça e a escada como conjuntos
   editáveis pelos parâmetros depois de feitos.)
   (o prático e rápido): pórtico de nave (pilares, vigas de cobertura inclinadas com joelho e
   cumeeira, madres, contraventamentos de cobertura e de fachada, ligações postas), treliça (Pratt, Warren, Howe; banzos e
   diagonais em cantoneira ou tubo), madres em C ou Z pelo espaçamento (como a carpintaria do telhado), estrutura de piso
   metálica (principais e secundárias, como o sistema de vigas) e escada metálica (vigas de escada em UPN, degraus em
   chapa xadrez ou grelha). Cada uma um `IfcElementAssembly` que se edita pelos parâmetros.
5. **Marcas e listas.** (0.500.0: marcas de peça P/V/CV/M/E/Ch pela regra dos programas de estruturas metálicas com as voltas das peças
   simétricas, guardadas na `Tag` e mantidas enquanto a peça não muda — «Numerar peças» —; tabelas «Estrutura
   metálica: lista de material» com peso e pintura reais e «… parafusos». 0.512.0: os **furos nas peças** (pelos
   eixos dos parafusos das ligações) entram na regra das marcas, nos NC1 (BO) e no desenho de fabrico. Faltam: as
   marcas de conjunto e «Renumerar» à mão.) Marcas de peça e de conjunto pela regra dos programas de estruturas metálicas (perfil, material, comprimento, furos,
   recortes, cortes; virada), com os prefixos daqui (proposta: P pilar, V viga, CV contraventamento, M madre, Ch chapa;
   conjuntos em maiúsculas) e estáveis: guardadas no IFC, só mudam quando a peça muda; «Renumerar» à mão. Listas:
   material (marca, perfil, comprimento, quantidade, kg/m, peso, área de pintura), parafusos, chapas, conjuntos com peso
   — no painel Tabelas e em XLSX/CSV.
6. **Desenhos de fabrico e de montagem.** (0.502.0: a vista **Peças de aço (fabrico)** — cada marca de perfil de lado
   com os cortes e recortes como estão, comprimento e altura cotados e a linha de texto; as chapas a 1:10 com os furos e
   as cotas em cadeia — numa folha a 1:50. 0.510.0: a **Planta de montagem (aço)** — tudo visto de cima, os eixos, a
   marca de cada peça num lugar livre —, a 1:100. 0.515.0: os **Conjuntos de aço (fabrico)** — cada conjunto com as
   chapas soldadas e os símbolos ISO 2553 (garganta, dos dois lados, toda a volta). Faltam: a planta do banzo com
   furos nos perfis, os cortes das secções, a lista de peças em cada conjunto, os alçados de montagem e os pormenores
   tipo das ligações.)
   Desenho de peça (como o dos programas de estruturas metálicas), desenho de conjunto (a mais: a peça
   principal com as chapas soldadas, símbolos de soldadura ISO 2553, lista de peças) e planta de montagem (plantas e
   alçados com as marcas dos conjuntos, eixos e níveis); os pormenores tipo de cada ligação (1:10) com chamadas nas
   plantas, como os pormenores tipo do betão (0.237). Folhas de tipos novos, com o carimbo da empresa.
7. **Fabrico.** (0.501.0: NC1 por marca — ST com os ângulos dos cortes, chapas com AK e BO — e o corte das barras de
   12 m, em ficheiros e na tabela. 0.511.0: a marcação **SI** em cada NC1 e o **chapas.dxf** (contornos, furos,
   textos, em mm). Faltam: os recortes no AK dos perfis e barras de 6 m por perfil.) DSTV NC1 por peça (ST, AK, BO, EN e a marcação SI; os recortes no contorno AK de cada face, as
   aberturas interiores por IK), o DXF das chapas para laser ou
   plasma (o escritor do `model/fabrication.py`) e o corte das barras (primeiro o maior que cabe; barras de 6 e 12 m,
   serra 3 mm, sobras aproveitáveis) com a lista de barras a comprar e o desperdício.
8. **Verificação pelo EC3** (0.516.0: a tabela **Estrutura metálica: verificação EC3** — a estrutura metálica no
   pórtico 3D que já existia (`core/space_frame`), com as ligações rígidas das excentricidades; peso próprio,
   revestimento e sobrecarga/neve pelas madres; classe, resistência, encurvadura por flexão e com flexão, flechas
   L/200; contraventamentos só à tração. 0.517.0: a **utilização em cores** no 3D (Regras gráficas ▸ Utilização EC3).
   0.518.0: o **vento** (NP EN 1991-1-4: pressão de pico, cpe médios das paredes e da cobertura, cpi, quatro direções,
   combinações da EN 1990). 0.519.0: a **encurvadura lateral** dos perfis I e U (Mcr com C1 = 1 entre os nós que os
   seguram, curvas dos laminados). 0.520.0: as **ligações** pela EN 1993-1-8 (parafusos ao corte, esmagamento,
   tração, chumbadouros, soldaduras) com as forças nas pontas das peças, numa tabela. Faltam: o banzo comprimido junto
   aos joelhos (momentos negativos, não travado pelas madres), as chapas à flexão (T-stub) e o betão sob a chapa de
   base, as cargas dos pisos nas vigas de aço. 0.521.0: a **memória de cálculo da estrutura metálica** em PDF/HTML.)
   (pré-dimensionamento, no modelo analítico que já existe): o aço com E = 210 GPa e as
   secções do catálogo no pórtico 3D; EN 1993-1-1 — classe da secção, resistência (N, V, M e interação), encurvadura
   por flexão (curvas a–d), encurvadura lateral, flechas; EN 1993-1-8 — parafusos ao corte e ao esmagamento, soldaduras
   de ângulo; memória de cálculo como a do EC2. O aviso «fora do dimensionamento» passa a dizer o que falta.
9. **Armaduras à mão e malhas** (o lado de betão dos programas de estruturas metálicas que aqui falta): varão desenhado (reto, L, U, estribo,
   livre) com o código de forma BS 8666 (o que o ArqSynth já usa), malhas eletrossoldadas (`IfcReinforcingMesh`, as
   designações comerciais portuguesas), verificação de recobrimento, espaçamento livre e congestionamento (EC2 4.4.1.2,
   8.2), no mapa de armaduras que já existe. (0.522.0: as **malhas eletrossoldadas** genéricas — por Ø e espaçamento
   dos fios, a escolha do dono, as designações comerciais por confirmar —, na face inferior, superior ou nas duas,
   cortadas pelo contorno da laje menos o recobrimento, seguem a laje quando muda; painéis 6,00 × 2,40 m com 0,30 m de
   sobreposição, peso; verificação do recobrimento, do espaçamento (EC2 9.3.1.1) e do aço mínimo (9.2.1.1). Faltam: o
   varão desenhado à mão, o congestionamento. 0.523.0: as malhas na **Lista de armaduras** (M1, M2…, painéis, peso),
   nos totais, nas quantidades e na memória de cálculo do betão.)
10. **Montagem e construtibilidade** (0.514.0: a tabela **Estrutura metálica: montagem** — cada conjunto, peça com
    as chapas soldadas, pela ordem de montagem por fases, com o peso a içar e o centro de gravidade. Faltam: as fases
    escolhidas à mão, a ordem pelos apoios, a construtibilidade.) Fases de montagem, peso e centro de gravidade de cada conjunto, ordem
    pelos apoios; espaço para a chave, furos de escoamento e respiro para a galvanização, peças maiores que o transporte
    ou que a tina de galvanização, choques entre peças.

### Transversal (ao longo das fases)
- Confirmar num programa BIM profissional, elemento a elemento, os IFC gravados.
- ~~Investigar: no papel, o contorno grosso das paredes falhou uma vez num canto (a união dos contornos pelo Qt, `pdf._paths`); não se repetiu ao desenhar de novo.~~ (0.253.0: os contornos saíam do corte num sentido ou noutro; agora orientados por elemento; 0.254.0: o pilar recorta a parede no papel.)
- Exportação «Reference View» para certificação. (2026-10-26: por fazer — preciso do texto da MVD IFC4 Reference
  View 1.2, sobretudo a geometria permitida e os vãos já recortados; o sítio da buildingSMART só abre depois de
  uma verificação de pessoa. O dono pode trazer o documento.)
- Desempenho medido a cada fase (as metas da secção 6 das instruções). (0.255.0: medido no fim dos restos — sem regressões do código; falta a meta de abrir 500 MB, ~29 s pela proporção do edifício grande, e a pausa de ~1,3 s ao reabrir um modelo grande.) (0.344.0: ~~reabrir~~ — 1,0 s até à 1.ª imagem no edifício grande, ~12 s estimados para 500 MB; ~~a pausa ao reabrir~~ — 0,3 s desde a 0.328; a navegação a 57 imagens/s, medida fora do ecrã com a leitura da imagem. Fica a 1.ª abertura de 500 MB, ~32 s: mais de metade é o IfcOpenShell a ler o ficheiro, ~17 s só isso.)

### Navegador como o Outliner dos programas de modelação 3D (pedido 2026-11-10)

- ~~Controlos por elemento, categoria, piso e edifício: seta (selecionável / bloqueado), olho, câmara, impressora;
  gravados no IFC (pset «ArqSynth_Controlo»); clicar e arrastar pela coluna; Shift / Ctrl; menu do botão direito
  (Editar tipo, Copiar, Duplicar, Replicar no piso ▸, Excluir, Isolar na vista, Revelar tudo, Ocultar…).~~ (0.524.0)
- ~~Atalhos como nos programas de modelação 3D: Shift+H isolar, Alt+H revelar tudo, Ctrl+H ocultar (o H é a Mão).~~ (0.525.0)
- ~~Cursor por ferramenta, dicas do rodapé por cima, janelas flutuantes ao centro.~~ (0.526.0)
- ~~Mudar elementos de piso (Propriedades ▸ Pavimento, Navegador ▸ Mudar para o piso); trama nas categorias; aba ativa
  do Navegador destacada.~~ (0.527.0) Por fazer: arrastar linhas do Navegador para outro piso (como no Outliner do
  Programas de modelação 3D); ver se a «Restrição da base» das paredes deve mudar o piso também.
- Por fazer: os controlos nos esboços (não são IFC), o
  bloqueio também nas edições feitas por fórmulas/IA (hoje: não se escolhe na vista, nem se exclui ou duplica pelo
  Navegador), a impressora nas imagens 3D das folhas (hoje: plantas, cortes, alçados e PDF/DWG/SVG dessas vistas).

### Gráfico Visual — nós que mostram resultados (pedido do dono do projeto, 2026-11-11)

Um editor de nós (como as ferramentas de programação visual, mas para arquitetos): cada nó é um cartão com miniatura viva do resultado,
parâmetros em barras deslizantes, sem listas nem árvores de dados à vista. Decisões do dono: começar pelos **painéis
perfurados** (cerca de 15 nós); a saída é **BIM (IFC, na parede/fachada) e fabrico (DXF/CNC)**. Aproveita o perfurado
de `core/surfaces.py` (0.389), a Superfície paramétrica (0.395), o `manifold3d` (0.493), o DXF e o MCP (`arqbim/mcp`).

1. ~~Núcleo sem janela: `core/graph/` — registo de nós com esquema (entradas, saídas, limites, descrição, exemplo),
   avaliação por ordem com cache, grafo guardado em JSON (`arqsynth-grafo`, versão 1). Testes.~~ (0.538.0)
2. ~~Primeiros nós: Painel plano, Grelha, Hexágono, Voronoi, Atrator, Gradiente, Imagem (luminância), Ruído, Perfurar,
   Verificar fabrico (furo mínimo, ponte mínima), Exportar DXF, Aplicar à parede/fachada (o perfurado do BIM).~~
   (0.539.0) Por fazer no passo 3: o revestimento do BIM aceitar a lista de furos do nó «Aplicar à parede/fachada»
   (hoje o perfurado do BIM é grelha + imagem). ~~Feito na 0.540: furos livres no revestimento perfurado
   (`FurosLivres`).~~
3. ~~Módulo «Gráfico Visual» na barra da esquerda: tela de nós com cartões, ligações a arrastar, miniatura viva em cada
   nó, barras deslizantes; cores de `ui/theme.py`.~~ (0.540.0: janela própria, `ui/visual_graph.py`)
4. ~~O caso forte: imagem → painel perfurado, com aviso de fabrico em cada furo que falha.~~ (0.540.0: Modelos ▾,
   `core/graph/templates.py`)
5. ~~Relevo/Emboss, Extrudir, Dobrar, Subdividir; Fachada a partir do BIM (a face escolhida como base).~~ (0.540.0,
   `core/graph/nodes_3d.py`) Por fazer: levar o sólido Extrudido/Dobrado/Relevo para o modelo (hoje vai a chapa
   plana perfurada); o Relevo não fura.
6. ~~MCP~~ (0.540.0: `graph_nodes`, `graph`, `graph_eval` com imagem, `graph_apply` — quatro em vez de nove, pela
   regra de poucos tokens; `mcp/graph_tools.py`). Por fazer: o gráfico da IA ligado à janela aberta (hoje cada um
   tem o seu).
7. ~~Biblioteca com miniatura/animação curta de cada nó; quantidades do painel nas Tabelas.~~ (0.540.0: animação na
   lista de nós, `core/graph/examples.py`; Tabelas ▸ Painéis perfurados)
- Depois (fora do 1.º lote): formas orgânicas (SubD, Relaxar malha, Crescimento, Superfície mínima), Planificar;
  arrastar nós da lista para a tela (hoje: duplo clique); desfazer dentro do gráfico; o gráfico guardado dentro do
  projeto (hoje: ficheiro .json à parte).

#### Gráfico Visual, 2.ª fase — fluxo de trabalho intuitivo (pedido do dono, 2026-11-11)

O dono esperava outro fluxo: o botão do BIM abre só um **painel lateral com os operadores guardados**; o gráfico
trabalha sobre **a superfície escolhida no modelo**, que se vê ao vivo enquanto se mexe nos nós.

1. ~~Painel lateral «Operadores» (o ícone da barra da esquerda deixa de abrir a janela): lista com miniatura e nome de
   cada operador guardado; botões **Aplicar** (à superfície/face selecionada), **Criar novo**, **Editar**,
   Duplicar, Apagar, Importar/Exportar.~~ (0.541.0, `ui/operators_panel.py`)
2. ~~Biblioteca de operadores fora do projeto (`<suite>/operadores/*.json` com miniatura PNG), servindo todos os
   projetos~~ (0.541.0, `core/graph/operators.py`). Por fazer: o elemento guardar o operador usado e as medidas, para
   se poder reabrir e reaplicar.
3. ~~«Criar»/«Editar» com uma parede selecionada: abre o editor já com o nó de entrada «Superfície do modelo» ligado
   a ela (aberturas, contorno). Sem nada selecionado, uma face de exemplo.~~ (0.541.0) Por fazer — **pede decisão do dono** (estudado em
   2026-11-12): paredes curvas, a Superfície paramétrica e lajes como superfície. O painel perfurado do BIM é hoje um
   revestimento só de parede direita (`ifc/coverings.py`); a parede curva é outro tipo de elemento
   (`ifc/curved_walls.py`), sem revestimentos; a laje e a Superfície paramétrica também não os têm. Cada uma pede um
   elemento novo: ~~(a) parede curva — a face desenrolada (comprimento do arco × altura) como superfície, e a chapa
   dobrada sobre o arco~~ (0.548.0: `ifc.curved_face`, `_curved_cladding_body`, `surfaces.split_strips/bend/weld`);
   ~~(b) laje~~ (0.549.0, o dono: «Teto falso» — o próprio teto perfurado, `ifc.set_ceiling_perforation`; com uma
   laje escolhida, um teto falso 30 cm por baixo, `bim.perforated_ceiling_under`; ~~tirar os furos pelo
   painel, os tetos na tabela dos perfurados, a altura por baixo da laje à escolha~~ — 0.551.0) — (b) era: laje — decidir se o painel é um teto falso, um pavimento ou uma pala; ~~(c) Superfície
   paramétrica — a chapa levada à superfície ponto a ponto (furos deformados)~~ (0.550.0: `core/surface_sheet.py`,
   `ifc.set_surface_perforation`; ~~o lado, tirá-la pelo painel~~ — 0.551.0; ~~a chapa na lista de peças CSV
   da superfície~~ — 0.552.0). Ordem sugerida: (a), (b), (c); ~~a face de trás espelhada~~ (0.546.0: `nodes_3d.mirrored`, a medida «Face» da
   «Superfície do modelo»).
4. ~~Editor com a superfície e a **pré-visualização ao vivo** ao lado da tela dos nós; ao mexer numa medida a
   superfície atualiza-se sem «Aplicar».~~ (0.541.0: em alçado; os sólidos em axonometria) ~~A pré-visualização na própria
   vista 3D do modelo~~ (0.547.0: `Viewport.show_operator_preview`, `visual_graph.model_preview`). Por fazer:
   aproximar/arrastar a superfície no editor.
5. ~~**Shift+A** na tela: menu de procura com nome e desenho do que cada nó faz (como os programas de modelação 3D), por famílias;
   escrever filtra; o nó aparece onde está o rato e, se houver uma ligação selecionada, entra no meio dela.~~
   (0.541.0)
6. ~~Operadores poderosos e lógicos (nós novos): Distância a aresta/linha, Distância a aberturas, Zona, Misturar
   campos, Remapear (curva, degraus), Aleatório com semente, Ondas, Anéis, Ao longo do contorno, Escolher / Desalinhar
   / Juntar pontos, Escalar / Juntar furos, Levar à área aberta, Corrigir para fabrico.~~ (0.542.0,
   `core/graph/nodes_logic.py`; três operadores novos de origem) ~~Formas de furo (triângulo, losango, ranhura), rodar e alongar por
   campo~~ (0.545.0: «FurosLivres» com ângulo e alongamento por furo; nós Rodar furos e Alongar furos). ~~O furo de
   desenho próprio~~ (0.551.0: `ui/hole_drawing.py`, forma «desenho:» no `FurosLivres`). ~~A área aberta
   por módulo~~ (0.552.0: o relatório e «Levar à área aberta ▸ Cada módulo»). Por fazer: um nó de número/matemática para ligar medidas entre nós.
7. ~~Gravar como operador: nome, miniatura automática, medidas expostas (as que aparecem no painel lateral para
   ajustar sem abrir o editor).~~ (0.543.0: caixa «à vista» em cada medida; `operators.exposed_of`)
8. ~~Aplicar a várias superfícies de uma vez~~ (0.541); ~~a parede guarda o operador~~ (0.543.0: propriedade
   «Operador» do revestimento, `operators.record/operator_of/update`; botões «Atualizar na parede» e «Editar o da
   parede»). ~~Atualizar **sozinho** quando a parede muda~~ (0.544.0: `operators.rework`, chamado por
   `ifc.follow_claddings` no passo de desfazer da própria parede).
9. ~~Desfazer (Ctrl+Z) no editor; o gráfico da IA aparece na janela aberta.~~ (0.543.0)

### Aprimorar o Gráfico Visual (pedido do dono do projeto, 2026-11-13)

O dono: «estude as imagens em C:\BIM\VISUAL GRAFIC; como podemos aprimorar o nosso VG», e a conversa «ferramentas de programação visual no
Programas BIM profissionais» (assistentes de IA): GV Player, painelizador de superfícies, geometria → BIM, fachadas responsivas.

**O que as 61 imagens mostram:**
- Já se faz hoje: chapa perfurada com furos graduados por atrator, gradiente, imagem ou ruído (cerca de 10).
- **Falta a maior parte** (cerca de 40):
  - **módulos 3D repetidos por célula**: pirâmides e funis com abertura deslocada, caixotões, losangos dobrados,
    prismas hexagonais, peças em «Y», conchas — rodados, mais fundos ou escolhidos por regra;
  - **tijolo e blocos** (cobogó, jaali): unidades sólidas salientes, rodadas ou omitidas;
  - **brises e aletas** de ângulo e profundidade variáveis;
  - **favos e furos fundos** (células 3D);
  - **um desenho contínuo** na fachada inteira, cortado em painéis;
  - **logótipo ou meio-tom** nos furos;
  - **cortes em linha**;
  - **costelas, waffle e grelha** sobre superfícies livres.
- Hoje todos os 41 nós trabalham numa **chapa plana com furos**: nenhum põe um sólido 3D em cada célula.

**A pergunta dos assistentes de IA** («os painéis do GV tornam-se elementos IFC editáveis?»):
- na parede, o GV dá um `IfcCovering` CLADDING (perfurado) com os furos guardados (`FurosLivres`); segue a
  parede e edita-se;
- numa face desenhada dá um `IfcPlate`;
- ainda não há painéis numerados por tipo, nem módulos 3D como elementos.

(Passos 1–4 feitos na 0.573.0: grupo «Módulos 3D», «Aplicar módulos à parede» em paredes retas; nas curvas e em
outras superfícies fica para o passo 9.)

1. ~~**Colocar módulo**~~ (o nó que abre a maior parte das imagens):
   - um sólido em cada ponto de um padrão (grelha, hexágono, paginação, Voronoi);
   - biblioteca paramétrica: pirâmide ou funil com abertura deslocada, caixotão, concha, losango dobrado, prisma
     hexagonal, «Y», cubo;
   - profundidade, rotação, escala e ponto do ápice dados por qualquer modulador.
2. **Variante por célula**:
   - escolher entre 2 a 4 módulos ou rotações (0/90/180/270);
   - ao acaso, em xadrez, por limiar de um modulador ou por uma imagem.
3. **Tijolo e blocos (cobogó / jaali)**:
   - unidades sólidas nos aparelhos da paginação (`core/tiling`), com juntas abertas;
   - por unidade: saliência, rotação e omissão dadas por um modulador.
4. **Brises e aletas**:
   - aletas verticais ou horizontais;
   - ângulo, profundidade e afastamento dados por atrator, onda ou **orientação solar** (fachada responsiva).
5. ~~**GV Player**~~ (0.574.0: nas Propriedades do elemento; a pré-visualização leve ao arrastar fica para o
   passo 6, onde o desenho é o da fachada inteira) (a ideia de que o dono gostou):
   - num nó, um parâmetro marcado «Expor»;
   - escolhido o elemento, as Propriedades mostram só esses controlos (deslizadores, listas, material);
   - predefinições guardadas e reutilizadas entre projetos;
   - pré-visualização leve enquanto se arrasta, geração final ao largar.
6. ~~**Desenho contínuo cortado em painéis**~~ (0.575.0: nó «Painéis de fabrico»):
   - o padrão na fachada inteira, depois cortado nas medidas de painel, com juntas;
   - **painéis iguais agrupados por tipo** (código, área bruta e perfurada, massa);
   - DXF por tipo;
   - tabela de fabrico.
7. ~~**Logótipo, texto e meio-tom**~~ (0.576.0):
   - um SVG, DXF ou texto como zona sem furos (ou só com furos);
   - imagem em meio-tom (pontos ligados e desligados, por difusão de erro) além do tamanho contínuo.
8. ~~**Furos fundos e células 3D**~~ (0.577.0: nó «Furos fundos / favo»):
   - cada furo extrudido com chanfro ou afunilado;
   - favo de mel com abertura variável;
   - pirâmides dobradas numa chapa.
9. ~~**Sobre superfícies curvas e livres**~~ (0.578.0: paredes curvas, costelas / waffle; 0.581: módulos sobre
   superfícies paramétricas; 0.583: grelha de perfis — gridshell — em IfcMember):
   - o padrão mapeado em paredes curvas e superfícies paramétricas (painéis curvos ou planos, como no
     revestimento 0.572);
   - **costelas / waffle** (cortes paralelos de uma forma);
   - grelha diagonal com perfis (gridshell) → elementos BIM.
10. ~~**Cortes em linha**~~ (0.578.0: nó «Motivo em linhas»): ranhuras e motivos de linhas (estrelas, retícula de cubos), exportados para corte.
11. ~~**Assar em BIM**~~ (0.579.0: tipo IFC por operador e tabelas; 0.582: cada módulo um elemento com geometria
    partilhada — `IfcMappedItem`; 0.580: pré-visualização leve no Player; **resto**: identificadores estáveis ao
    regenerar — hoje os módulos refeitos têm GlobalIds novos):
    - os módulos tornam-se elementos com **tipos partilhados** (instâncias: leves mesmo aos milhares);
    - identificadores estáveis ao regenerar;
    - contagem por variante nas Tabelas.

Ordem proposta: 1 → 2 → 3 → 4 (a família dos módulos 3D) → 5 (Player) → 6 → 7 → 8 → 9 → 10 → 11. Cada passo uma
versão, com testes, captura e passos de teste.

### Gerador de revestimentos 3D em IFC (pedido do dono do projeto, 2026-11-12)

O dono: «gerador de revestimento 3D IFC… aplicado por categoria de estrutura, face, plano ou polígono selecionado.
O revestimento compreende tudo o que se possa fazer para acabamento de uma estrutura. Paginação de diferentes formas
e controlo sobre tudo».

**O que já existe** (levantamento de 2026-11-12):
- revestimentos de parede `ifc/coverings.py` (azulejo, reboco, pedra, ripado, canelado, perfurado, ondulado — os
  três primeiros são uma placa só, sem peças nem juntas);
- piso `add_flooring` (uma placa só);
- teto em placas `core/ceilings.py` (uma quadrícula fixa de 0,60 m, nada é parâmetro);
- painel numa face plana qualquer `add_plane_panel` (só perfurado, IfcPlate);
- o motor de telhas `core/roof_tiles.py` (assentamento, corte nas arestas — a base a reaproveitar);
- o padrão desenhado e o seu alinhamento só à vista (`material_graphics`, `pattern_align`).

Falta:
- peças reais com juntas e aparelhos;
- origem, rotação e regras de corte;
- alvos por categoria, por qualquer face, por plano ou polígono;
- subestruturas e fixações;
- quantidades por peça.

**Proposta:**
- um elemento **Revestimento** (`IfcCovering`, com `IfcCoveringType` editável como nos programas BIM profissionais) sobre uma ou mais
  superfícies;
- as camadas (suporte, isolamento, cola/argamassa, peça) e a **paginação** como parâmetros guardados;
- as peças geradas como geometria do revestimento (`IfcMappedItem`: leve, mesmo com milhares de peças);
- a opção «peças separadas» (cada peça um elemento) para fachadas ventiladas e painéis grandes que se encomendam um
  a um;
- os acabamentos antigos (azulejo, pedra, piso cerâmico, teto em placas) passam a usar este motor, e os ficheiros
  antigos abrem como estão.

1. ~~**Núcleo da paginação**~~ (0.562.0) (`core/tiling.py`, sem janela):
   - **aparelhos:**
     - a eito (stack);
     - juntas desencontradas (½, ⅓, ¼ ou livre);
     - espinha de peixe (90° e 45°);
     - cestaria;
     - diagonal;
     - Versalhes / opus romano;
     - réguas de comprimento variável (soalho, deck);
     - hexágono;
     - escama;
     - tijolo (meia vez, flamengo, inglês);
     - mosaico livre (uma imagem ou um padrão do utilizador);
   - **parâmetros:**
     - peça L × A × espessura;
     - junta (horizontal e vertical à parte);
     - **origem** (canto, centro, eixo de simetria ou ponto escolhido);
     - rotação;
     - **corte mínimo** (redistribui para não ficar uma tira estreita);
   - sobre um polígono com furos, num plano;
   - devolve peças inteiras e cortadas, com marca e contagem.
2. ~~**O elemento Revestimento em IFC:**~~ (0.563.0; as peças num `IfcTriangulatedFaceSet` por material — tão
   leve como o `IfcMappedItem` e sem uma forma por peça cortada)
   - `IfcCovering` + `IfcCoveringType` com `IfcMaterialLayerSet` (suporte, argamassa/cola, peça);
   - as peças como `IfcMappedItem` e as juntas recuadas;
   - `Pset_CoveringCommon` e `Qto_CoveringBaseQuantities`;
   - `IfcRelCoversBldgElements` (elementos) e `IfcRelCoversSpaces` (ambientes);
   - o tipo editável (Editar tipo) e as Propriedades com toda a paginação.
3. ~~**Alvos — face, plano, polígono:**~~ (0.564.0: ferramenta Revestimento, `core/face_region.py`;
   desenhar o polígono faz-se com as ferramentas de desenho num plano de trabalho e revestir o escolhido)
   - **a face clicada de qualquer elemento** (parede, laje e o seu bordo, pilar, viga, escada, cobertura,
     superfície paramétrica plana);
   - **um polígono desenhado** num plano de trabalho;
   - **um polígono ou face escolhido** (os desenhos fechados da 0.553);
   - vãos e furos recortados sozinhos;
   - o revestimento **segue** o elemento quando este muda (como os da 0.374).
4. ~~**Alvos — por categoria:**~~ (0.567.0: Revestir por categoria, Revestir ambientes, regras do projeto
   aplicadas quando se pede — não sozinhas a cada edição, pelo peso; o encontro nas esquinas fica com o passo 6)
   - todas as paredes, pisos, tetos, pilares ou vigas de um tipo, de um pavimento ou do modelo;
   - faces exteriores e/ou interiores;
   - **por ambiente**: o pavimento, as paredes até uma altura, o rodapé, o teto, num clique;
   - uma regra guardada («todas as instalações sanitárias: azulejo 30×60 até 2,10 m»), reaplicada quando o modelo
     muda.
5. ~~**Controlo na tela:**~~ (0.565–0.566: pré-visualização, Paginação com pegas e encaixes, faixas, cercadura,
   mistura, pincel peça a peça; a paginação que continua à volta da esquina fica com o passo 4)
   - pré-visualização ao vivo enquanto se escolhe;
   - pegas para **mover a origem** e **rodar**;
   - pôr uma junta num eixo ou no meio de um vão (alinhar com o Alinhar dos programas BIM profissionais);
   - **editar peça a peça**: trocar material, cor ou tamanho de uma peça, faixas e frisos, cercaduras;
   - variação de cor aleatória (pedra, madeira);
   - uma paginação copiada de uma superfície para outra (as juntas continuam à volta da esquina).
6. ~~**Remates e acabamentos de bordo:**~~ (0.567–0.568: rodapés, peitoris, soleiras, capeamentos, juntas de
   dilatação, esquinas sobrepostas e prolongar; restos: a peça que dobra para a ombreira, perfil de esquina e
   meia-esquadria):
   - rodapés;
   - cantoneiras e perfis de esquina;
   - soleiras;
   - peitoris e capeamentos;
   - frisos;
   - juntas de dilatação;
   - remate em vãos (a peça dobra para a ombreira ou leva perfil);
   - o encontro em esquina (meia-esquadria, sobreposta, perfil).
7. ~~**Subestruturas e fixações:**~~ (0.571.0; as partes no corpo do Revestimento, não `IfcMember` separados —
   a decidir com o dono se quer «peças separadas» também aqui)
   - **fachada ventilada** (montantes, travessas, esquadros, grampos ou rebites, caixa de ar, isolamento);
   - **ETICS / capoto** (isolamento + rede + reboco delgado);
   - **soalho flutuante e pavimento sobrelevado** (apoios reguláveis);
   - **teto falso** (perfis, tirantes);
   - **ripado e deck** (barrotes, afastamentos);
   - todas com espaçamentos e afastamentos como parâmetros;
   - todas `IfcMember` / `IfcMechanicalFastener` em IFC.
8. ~~**Superfícies curvas e não planas:**~~ (0.572.0: paredes curvas, peças curvadas ou facetadas; **restos**:
   pilares redondos, e superfícies paramétricas / formas orgânicas em painéis pela grelha):
   - paredes curvas (peças facetadas ou curvadas);
   - pilares redondos;
   - **superfícies paramétricas e formas orgânicas** (painéis pela grelha, com a análise de planaridade da 0.559 a
     dizer o que é plano).
9. ~~**Catálogo de revestimentos:**~~ (0.569.0: 31 revestimentos em 8 grupos, contínuo, os meus revestimentos no
   projeto e na biblioteca; as texturas vêm do material, como nos outros elementos)
   - cerâmico, porcelânico, pedra natural, madeira, compósito, HPL, chapa metálica, cassete, tijolo face à vista,
     deck, microcimento, pintura, papel de parede, gesso cartonado, ETICS;
   - com texturas (Poly Haven, 0.471) e peças tipo de mercado;
   - tudo editável e guardado no modelo e na biblioteca.
10. ~~**Quantidades, desenho e fabrico:**~~ (0.570.0; o desenho vai para a folha pelo importar DXF; o
    aproveitamento dos restos de corte fica por fazer)
    - tabela de peças inteiras e cortadas, com m², desperdício, juntas em ml, cola e argamassa em kg e fixações;
    - **o desenho de paginação** (alçado ou planta da superfície com as peças, cotas e marcas) numa folha;
    - DXF e XLSX para o fornecedor;
    - nós no Gráfico Visual («Paginação», «Revestir») e comandos MCP.

Ordem proposta: 1 → 2 → 3 (já se usa a sério) → 5 → 4 → 6 → 9 → 10 → 7 → 8. Cada passo uma versão, com testes,
captura e passos de teste para o dono.

Por decidir com o dono:
- (a) peças como geometria do revestimento (proposta), com «peças separadas» à escolha;
- (b) os acabamentos antigos passam a usar este motor (proposta: sim);
- (c) a ordem.

### Gerador de formas orgânicas (pedido do dono do projeto, 2026-11-12)

O dono: «gerador de formas orgânicas baseada em polígonos ou faces de parede ou piso, ou com medidas indicadas».
Parte-se de um **contorno** — um polígono ou qualquer face desenhada (0.553), a face de uma parede, o contorno de uma
laje, de um piso ou de um teto, ou **medidas escritas** (retângulo L × P, círculo, elipse, polígono regular) — e
**encontra-se a forma** como um engenheiro de estruturas leves a encontraria: uma membrana esticada, uma almofada
inflada, uma casca pendurada e invertida, um volume moldado. Não é modelação à mão: escolhem-se os apoios, os pontos
altos e baixos e as forças, e a forma resolve-se sozinha (como o Kangaroo das ferramentas de programação visual ou um programa de modelação 3D «Membrane»).

**Decisão de arquitetura (proposta):** o resultado é uma **Superfície paramétrica** (0.395) com uma operação nova
«orgânica», não um elemento novo. Assim herda tudo o que já existe: Uso → classe IFC (estrutura, cobertura, fachada,
pala), construção (casca, nervuras, ripas, gridshell, painéis, vidro), lista de peças, os operadores do Gráfico Visual
(chapa perfurada, 0.550) e o seguir as curvas de origem. Só `numpy` (já instalado) e o `manifold3d` (já autorizado,
0.493) — nenhuma biblioteca nova.

O dono: «Faça e não pare» (2026-11-12) — a proposta (Superfície paramétrica) e a ordem aprovadas.

1. ~~**Núcleo de procura de forma**~~ (0.554.0) (`core/form_finding.py`, sem janela): relaxação dinâmica sobre a grelha da
   superfície, com os bordos presos. Quatro comportamentos:
   - **Membrana tensionada** (superfície mínima): esticada entre o contorno e pontos altos/baixos — tendas, velas,
     palas tipo Frei Otto.
   - **Almofada inflada**: pressão para cima (ETFE, coberturas pneumáticas, «nuvens»).
   - **Catenária invertida**: pesa para baixo e vira-se — a forma de casca que só trabalha à compressão (Gaudí,
     Isler); dá abóbadas e gridshells «honestos».
   - **Suavizar** (Laplace/Taubin): arredonda sem encolher; para limpar formas e bordos.
   Testes de física: contorno plano → membrana plana; catenária com a flecha certa; área mínima a descer a cada passo.
2. ~~**A ferramenta «Forma orgânica»**~~ (0.555.0: op «organic» da Superfície paramétrica, `bim.add_organic_form`,
   `ui/organic_dialog.py`; superfícies paramétricas desenhadas lisas) (Modelagem ▸ Massa e Estudos, e no painel «Operadores»): escolhe-se o polígono,
   a face de parede, a laje/piso/teto — ou escrevem-se as medidas num pequeno quadro (retângulo, círculo, elipse,
   polígono de N lados). Escolhe-se o comportamento e a altura; o resultado aparece logo, como Superfície paramétrica
   com o contorno guardado. Se o contorno for um desenho do modelo, a forma **segue-o** quando muda.
3. ~~**Apoios e pontos de controlo na própria forma**~~ (0.556.0: `tools/organic_points.py`, «points»/«lines»/
   «free_edges» da op «organic», cabo dos bordos em `form_finding`): clicar na superfície para pôr um **mastro** (ponto alto), um
   **apoio** (ponto baixo, até ao chão) ou uma **linha de cumeeira/vale**; arrastá-los muda a altura e a forma
   resolve-se de novo (com pré-visualização ao vivo). Bordos **livres** (que sobem em arco entre apoios, como uma
   vela) ou **presos**.
4. ~~**Óculos e aberturas**~~ (0.557.0: óculos redondos com anel rígido livre, «holes» da op «organic»; por fazer: a
   Construção a respeitar os óculos; aberturas de outro contorno): furos na membrana/casca com anel (claraboias, entradas de luz), desenhados como polígonos
   sobre a planta; a forma contorna-os (anel rígido ou bordo livre).
5. ~~**Volumes orgânicos** (fechados)~~ (0.560.0: «volume» assente/lente da op «organic»; op «blobs» por raios a
   partir do centro — formas em anel ou arco ficam com o contorno exterior): «almofada» a partir de um polígono extrudido e arredondado (subdivisão), e
   **massas fundidas** (pontos/linhas que se fundem como gotas — metaballs) para pavilhões, bancos, pilares árvore;
   superfície tirada por marching cubes (numpy). Uniões e cortes com o «Combinar e recortar» (0.493).
6. ~~**Contornos orgânicos**~~ (0.561.0: `core/organic_lines.py`, Massa e Estudos ▸ Contorno orgânico, nó do
   Gráfico Visual; **o plano está completo** — restos: a Construção não respeita os óculos, óculos não redondos,
   massas fundidas que um raio do centro atravessa duas vezes): suavizar um polígono em curva, **crescimento diferencial** (a linha que cresce e se
   dobra sem se cruzar) para lajes, canteiros, bancos e brises — o resultado é um desenho do modelo, que serve de
   contorno aos passos 2 e 5.
7. ~~**No Gráfico Visual**~~ (0.558.0: «Forma orgânica» e «Furos sobre a forma», `core/graph/nodes_organic.py`;
   «Crescimento» fica para o passo 6): nós «Membrana», «Inflar», «Catenária», «Suavizar», «Crescimento» — a forma como base dos
   painéis perfurados, das nervuras e das matrizes.
8. ~~**Análise e fabrico**~~ (0.559.0: `core/surface_analysis.py`, botões nas Propriedades da superfície): mapa de **curvatura** (onde a forma é plana, cilíndrica ou de dupla curvatura) e de
   **planaridade dos painéis** (o que pode ser vidro plano), **planificar** em faixas para corte (lona, chapa,
   madeira), e a lista de peças com áreas reais.

Ordem proposta: 1 → 2 → 3 (é aqui que já se usa a sério) → 4 → 7 → 8 → 5 → 6. Cada passo uma versão, com testes,
captura e passos de teste para o dono. Por decidir com o dono antes de começar: (a) se o resultado deve mesmo ser
uma Superfície paramétrica (proposta acima) ou um elemento próprio «Forma orgânica»; (b) a ordem dos passos.

### Os recursos que faltam ao arquiteto e ao engenheiro (pedido do dono do projeto, 2026-11-16)
«Faça planos para adicionar os recursos que faltam e devem ser simples de manejar e intuitivos.» Saiu da análise
«satisfaz um arquiteto e engenheiro?» feita sobre a 0.602. O plano inteiro, com os passos de cada capítulo, está em
**docs/PLANO-RECURSOS-EM-FALTA.md**. Começa por um «contrato da simplicidade»:
- não perguntar nada para começar (deduzir do que está desenhado);
- um botão por especialidade na aba Analisar;
- tudo no rodapé e no painel do Verificador;
- cores de um clique na vista e o resultado nas Propriedades;
- «Corrigir» quando a resposta é única;
- regras em JSON «a confirmar»;
- menos de 50 ms por edição.

Capítulos, pela ordem proposta:
1. ~~**J** — correções pequenas: o carimbo no Windows, um teste com caminho do Linux, as bibliotecas bloqueadas no
   Windows (também o USDZ).~~ (0.603.0)
2. ~~**A** — fases de obra: acabar o que existe desde a 0.45 (fase com que se desenha, ferramenta Demolir, vãos novos em
   paredes existentes, quadros e medições por fase).~~ (0.604–0.607; restos no documento do plano)
3. **B** — térmica pelo REH (materiais térmicos, zona climática, envolvente desenhada sozinha, vãos, pontes térmicas,
   requisitos e ficha).
4. **D** — incêndio pela SCIE (categoria de risco, resistência ao fogo, caminhos de evacuação, equipamentos, ficha de
   segurança).
5. **C** — acústica pelo RRAE (Rw pela massa, separações, fachada, percussão).
6. **E** — variantes de projeto.
7. **F** — dimensionamento das águas, esgotos e pluviais (DR 23/95).
8. **G** — elétrica pelas RTIEBT (cabos, proteções, volumes das casas de banho, unifilar).
9. **I** — estrutura: casos de validação, exportar e comparar noutro programa, EC7 completo, análise modal do EC8,
   EC5.
10. **H** — ITED.

Por decidir com o dono antes de começar:
- a ordem;
- os regulamentos equivalentes de Cabo Verde;
- a estimativa da classe energética;
- o engenheiro parceiro para validar a estrutura;
- o caminho para as bibliotecas bloqueadas no Windows.

### Concepção: do estudo prévio ao BIM (pedido do dono do projeto, 2026-12-08)
«O arquitecto concebe. O ArqSynth desenvolve. O arquitecto valida.» O arquiteto desenha compartimentos, zonas,
relações e o limite do terreno; algoritmos determinísticos (sem IA, sem Internet) regularizam e geram elementos BIM
nativos e editáveis. O roteiro inteiro está em **docs/CONCEPCAO-ROTEIRO.md**; o estado de cada fase em
**docs/CONCEPCAO-PROGRESSO.md**; os critérios de aceitação e os resultados em **docs/CONCEPCAO-MATRIZ-DE-TESTES.md**.

1. ~~**A** — fundação: auditoria, motor de comandos, modelo de dados.~~ (0.661.0)
2. ~~**B** — concepção visual: biblioteca de habitação, aba «Concepção», balões, zonas, relações.~~ (0.661.0)
3. ~~**C** — geometria: regularização ortogonal, topologia, fronteiras, eixos, validação.~~ (0.661.0)
4. ~~**D** — conversão BIM: paredes, portas, ambientes, regeneração não destrutiva, atualizar a partir do BIM.~~
   (0.661.0)
5. **E** — ~~janelas geradas~~ (0.662.0: compartimentos com «Luz natural», fachadas, área de vão pretendida,
   afastamentos, orientação; regeneradas sem destruir; não comprovam regulamentos); ~~pavimentos e lajes
   gerados~~ (0.663.0: uma laje de piso por parte da planta, pátios como furos, um pavimento por compartimento até
   às faces das paredes; uma só regra para as pontas das paredes; não é dimensionamento estrutural); ~~portas e
   janelas postas e arrastadas à mão na tela, várias paredes com um tipo de uma vez, bloqueio do Windows ao
   gerar~~ (0.664.0, reparos do dono ao testar no Windows); ~~a porta abre sozinha para o lado certo: para
   dentro do compartimento, folha à parede mais próxima, saídas para fora no edifício público, inverter com
   um clique~~ (0.665.0, reparo do dono; não comprova a segurança contra incêndio); **por fazer:**
   automação por eventos; gravador; outras tipologias — cada parte só com ordem do dono.
6. **F** — IA opcional (os mesmos comandos, com pré-visualização, cache e gestor de custos).
7. **G** — restrições com solver, alternativas, modos angular e orgânico, vários pisos.
8. **H** — integração com o ArqSynth CAD, programação por nós, bibliotecas partilhadas.

Por decidir com o dono antes de continuar:
- a convenção dimensional (o limite do compartimento é o eixo da parede; as áreas pedidas são úteis);
- os tipos por omissão (parede exterior dupla, interior de 15, portas de 80 e de 90 na entrada);
- os valores das janelas (10 % da área útil em vão, 0,40 m aos cantos, 0,40 m entre janelas e portas, janela de
  120×120): docs/VALORES-A-CONFIRMAR.md §14;
- a laje e os pavimentos por omissão (laje de 15 cm; madeira nas salas e quartos, cerâmico nas zonas húmidas,
  betão na garagem): docs/VALORES-A-CONFIRMAR.md §15;
- por onde seguir depois do MVP (E a H) e que tipologia vem a seguir à habitação.

### Vínculo de projetos — um projeto grande feito de blocos (pedido do dono do projeto, 2026-12-09)
«Trabalhar cada bloco separadamente, e depois juntar tudo no terreno num único ficheiro»; o vínculo traz também as
folhas já paginadas, as tabelas e outros parâmetros. As decisões do dono (vínculo vivo, prefixo por bloco nas
folhas, posição guardada no conjunto, portas/quantitativos/ambientes e áreas, o utilizador escolhe o que cada
vínculo traz), o modo de fazer e os limites estão em **docs/PLANO-VINCULO-DE-PROJETOS.md**.

1. ~~**Vincular um bloco e pô-lo no terreno**~~ (0.666.0: Inserir ▸ Vincular ▸ Vincular um projeto… e Projetos
   vinculados…; X, Y, cota e rotação por vínculo; mover e rodar com o rato; visto no 3D e nas plantas, cortes e
   alçados do ecrã, com snaps; recarregado ao abrir, ao voltar ao conjunto e em «Recarregar»).
2. ~~**As folhas dos blocos no conjunto**~~ (0.667.0: um grupo por bloco no Navegador ▸ Folhas, numeradas com o
   prefixo do vínculo — A-01…; janela só para ver; exportar em PDF e imprimir, sozinhas, por bloco ou todas com as
   do conjunto; caixa «Folhas» em cada vínculo — o utilizador escolhe o que o bloco traz).
3. ~~**As tabelas e as áreas dos blocos**~~ (0.668.0: Inserir ▸ Vincular ▸ Tabelas dos blocos — portas, janelas,
   quantidades de material, ambientes e áreas, paredes, lajes… do conjunto somadas com as dos blocos, linha a linha
   com a coluna «Bloco», por tipo ou por bloco; as tabelas já feitas em cada bloco; exportar; caixas «Tabelas» e
   «Ambientes e áreas» em cada vínculo).
4. **Atualização e acabamento**: ~~as folhas do conjunto a desenhar os blocos, a planta de cada bloco à sua altura
   de corte, o arco das portas~~ (0.669.0: plantas, cortes, alçados e vistas 3D do conjunto — no ecrã das folhas, em
   PDF e DXF — desenham os blocos com as suas tramas, portas com arco e ambientes; cada bloco cortado à altura da
   planta dele; um edifício esconde o que está atrás; no ecrã da planta, as tramas e os arcos dos blocos);
   ~~selecionar um bloco com um clique~~ (0.670.0: caixa na cor da seleção, nome e posição em baixo, duplo clique
   abre Projetos vinculados nele); ~~as tabelas somadas numa folha do conjunto e no painel Tabelas~~ (0.671.0: «Pôr numa folha…», grupo no painel Tabelas); ~~as folhas dos
   blocos nos conjuntos de folhas a publicar~~ (0.672.0: o conjunto com o mesmo nome no ficheiro do bloco); ~~as folhas
   dos blocos numa aba~~ (0.673.0: duplo clique no Navegador, Anterior/Seguinte levam a aba). Passo 4 feito.

### Motor de automação — ArqSynth Automation Engine (pedido do dono do projeto, 2026-12-09)
«Automatizar tudo o que pode ser calculado, preservar a liberdade do arquiteto, e recorrer à IA só quando
acrescentar valor.» Um motor central de automação para a documentação (cotas, anotações, vistas, mapas, folhas,
verificação, publicação), com uma aba **Automação** própria e a aba Concepção preservada. O diagnóstico, a
arquitetura, as 10 fases e o estado de cada uma estão em **docs/ARQSYNTH_AUTOMATION_ROADMAP.md**.

1. ~~**Fase 1 — Fundação**~~ (0.674.0: motor, formato das automações, biblioteca local, perfis de documentação por
   fase, 7 comandos `doc.*`, 9 automações de origem, aba Automação com Ensaiar / Executar / Favorito / Histórico).
2. **Fase 2 — AutoCotagem** (em curso, um passo por versão): ~~2.1 cotas interiores escolhidas pelo programa~~
   (0.675.0: L, U e T medidos onde são mais compridos, linhas afastadas das paredes e do valor das outras cotas,
   sem cota falsa em paredes só encostadas); ~~2.2 repetir mantém o que foi ajustado à mão~~ (0.676.0: linha
   arrastada, cadeado, texto, linhas de chamada e tipo ficam; sem alterações no modelo nada é refeito; o que não
   pôde ser mantido é dito); 2.3–2.8 no roteiro.
3. **Fase 3 — AutoAnotação** … **Fase 10 — ArqSynth CAD**: ver o roteiro.
4. **Módulo AutoFurnishing — equipamento e organização espacial automática** (em curso; especificação e fases
   próprias em **docs/ARQSYNTH_AUTOFURNISHING.md**): ~~fundação geométrica e circulação~~ (0.677.0: objetos
   inteligentes com espaços de uso, zonas das portas e janelas, percursos com largura); **habitação** — ~~quartos e
   escritório~~ (0.677.0), ~~salas de estar e de jantar~~ (0.678.0: TV em frente ao sofá, mesa com cadeiras);
   ~~instalações sanitárias~~ (0.679.0: louças do programa, banheira que dá lugar ao duche, lava-mãos);
   ~~cozinhas~~ (0.680.0: bancada à medida em linha ou em L, móveis, tampo e aparelhos do programa, triângulo de
   trabalho; faltam U, paralela e ilha); ~~alternativas a escolher na janela~~ (0.681.0: «Alternativa ◀ ▶» na aba Automação,
   guardada no compartimento); ~~cadeado de uma peça~~ (0.682.0: `doc.furnish.lock`, botão do cadeado, o resto
   arruma-se à volta); ~~modo conceptual~~ (0.683.0: «Mobilar o estudo» na aba Concepção — estudo antes do BIM,
   aviso quando o equipamento da função não cabe, passagem para o BIM com nova verificação); a seguir cozinhas
   em U/paralela/ilha, tipologias especializadas, paisagismo, estacionamento, documentação. Um passo por versão; nada se dá por
   feito só por pôr móveis dentro do compartimento.
5. **Módulo AutoFinishing — acabamentos automáticos** (em curso; especificação e 8 fases próprias em
   **docs/ARQSYNTH_AUTOFINISHING.md**): ~~caso funcional completo de instalação sanitária e cozinha residencial~~
   (0.684.0: perfis pela função, zonas pelo equipamento do AutoFurnishing — duche e banheira até ao teto,
   lavatório, bancada do tampo aos móveis superiores —, vãos descontados, revestimentos que seguem a parede,
   «Atualizar» só do que mudou, quantidades, ensaio, à mão e trancados mantidos); ~~compartimentos correntes~~
   (0.685.0: perfil geral com reboco e pintura branca, só a pintura onde a parede ou a laje já tem reboco); a
   seguir ~~perfis do arquiteto em JSON~~ (0.686.0: formulário para preencher à mão ou por IA, importado pelo
   botão das automações, verificado campo a campo), ~~esquinas e encontros~~ (0.687.0: o mais fino encosta, por alturas; sobre o
   pavimento e debaixo do teto acabados),
   ~~paginação contínua entre zonas~~ (0.688.0: uma grelha por parede, fiadas do pavimento acabado,
   pavimento contínuo no piso), ~~impermeabilização e outras camadas~~ (0.689.0: tela de 2 mm no pavimento e na
   zona de duche, camadas do arquiteto no ficheiro, ditas como especificação), ~~plantas de acabamentos~~ (0.690.0:
   folha por piso com os compartimentos pela cor do pavimento, códigos P/Rd/R/T e legenda, mapa de acabamentos),
   ~~ficha técnica dos materiais~~ (0.695.0: propriedades do pedido §4, todas «não definida» de origem; consumo
   pelo rendimento e custo estimado pelo preço nas quantidades), ~~substituir um material genérico por um
   produto~~ (0.696.0: em todo o projeto ou só nos revestimentos, guardado para o que se fizer depois),
   ~~otimização da paginação~~ (0.698.0: por prioridade — desperdício, cortes, simetria, portas, equipamento,
   composição visual —, sem cortes abaixo do mínimo, «Comparar paginações»),
   ~~tetos falsos~~ (0.697.0: gesso cartonado, hidrófugo ou modular à altura pedida, as paredes debaixo dele, os
   conflitos com vigas, condutas, luminárias e vãos ditos, nunca resolvidos sozinhos; sancas e alçapões à mão),
   outros compartimentos (com perfis só quando a função é conhecida), sistemas
   multicamada especificados, ~~alçados interiores~~ (0.699.0: um por parede vista de dentro, A, B, C…, códigos,
   alturas, folha do compartimento com a tabela, marcas na planta de acabamentos), ~~modo conceptual~~ (0.700.0:
   perfil, pavimento e parede de destaque nos compartimentos do estudo prévio, o quadro com a cor e as juntas, a
   estimativa das áreas, «Acabar no BIM» sem escolher nada outra vez e com as áreas do modelo ao lado). Não se dá
   por concluído só por mudar a cor ou a textura de uma superfície.

6. **Módulo AutoStructure — concepção estrutural automática** (em curso; especificação e fases próprias em
   **docs/ARQSYNTH_AUTOSTRUCTURE.md**): ~~fase 1, primeiro caso completo~~ (0.691.0: estratégia no projeto, leitura
   de todos os pisos, linhas de apoio, pilares que descem por todos os pisos, vigas, zonas por ambiente, conflitos,
   continuidade vertical, regenerar, cadeado), ~~pilar que nasce em viga de transição~~ (0.692.0: a viga da
   fachada por cima de um vão, ou uma viga de parede a parede; aviso, a calcular pelo engenheiro); ~~lajes geradas~~
   (0.693.0: uma por cima de cada piso, cobertura incluída, com a espessura do tipo; a laje do arquiteto fica);
   falta da fase 1: zonas desenhadas, vigas sem parede por baixo para os painéis de laje, núcleos e paredes
   resistentes, fundações preliminares; ~~aberturas de escadas e de elevadores nas lajes~~ (0.694.0); depois fase 2 (pré-dimensionamento com a
   análise que já existe), 3 (custos e alternativas), 4 (modelo analítico e relatório no grupo), 5 (biblioteca de
   regulamentos). Nunca dar uma proposta conceptual como verificada.

7. **Módulos AutoDetails e AutoSpecification — Documentação Técnica** (em curso; especificação, algoritmos e fases
   próprias em **docs/ARQSYNTH_AUTODETAILS_AUTOSPEC.md**): ~~primeira versão~~ (0.701.0: biblioteca de conhecimento
   construtivo, encontros construtivos lidos do modelo e agrupados em soluções típicas, pormenores pedidos por fase
   e perfil, registo com números estáveis e estados, memória descritiva e justificativa compostas do modelo,
   parágrafos do projetista trancados, consistência, emissão, DOCX/ODT/HTML/PDF); ~~desenho dos pormenores~~
   (0.702.0: cada pormenor cortado do modelo com camadas, tramas, etiquetas, espessuras e notas, em folhas
   próprias); ~~componentes em esquema e chamadas nas plantas e cortes~~ (0.703.0); ~~chamadas nos alçados e índice como
   folha~~ (0.704.0); ~~pavimentos, revestimentos e tetos falsos como pormenores~~ (0.705.0); ~~caderno de
   encargos e especificações por artigo~~ (0.706.0); ~~referências cruzadas pormenor ↔ caderno~~ (0.707.0); ~~escadas, guardas e rampas como pormenores~~ (0.708.0); ~~mapa de vãos ligado~~ (0.709.0); ~~referências pormenor ↔ memória~~ (0.710.0); ~~reboco, betão e rodapés medidos no caderno~~ (0.711.0); ~~patamar e chegada da escada~~ (0.712.0); depois pormenorização especializada e
   gestão avançada (fases 5 e 6 do pedido). Nunca escrever intenções em nome do autor nem dar um pormenor como
   aprovado.

8. **Módulo AutoVisualSchedule — mapas visuais e informativos de componentes** (em curso; pedido de 2026-12-14,
   especificação, algoritmos e fases em **docs/ARQSYNTH_AUTOVISUALSCHEDULE.md**): ~~fase 1 e o caso das bancadas
   das instalações sanitárias~~ (0.713.0: motor universal por perfis de categoria, medidas reais no referencial
   próprio, compartimento e piso, agrupamento por assinatura — rodadas iguais, espelhadas não —, códigos BC-001
   mantidos, fichas com imagem, planta e alçado cotados, localização e tabela com a origem de cada valor, mapa
   coletivo, níveis 1–4, consulta de preços, atualizar, emitir, comparar, PDF/XLSX/CSV, «Gerar ficha visual» no
   botão direito); ~~armários~~ (0.714.0: composição, painéis, ferragens e acabamento do próprio móvel, frentes
   cotadas em cadeia); ~~portas e janelas~~ (0.715.0: marca, vão, abertura, peitoril, alçado pelo desenho do
   tipo); ~~mobiliário~~ (0.716.0: nome, dimensões nominais e partes por material de cada peça); ~~serralharias~~
   (0.717.0: guardas e corrimãos pelo tipo e caminho, com lista de corte; estrutura metálica pelas marcas do aço, com
   o desenho de fabrico da marca); ~~composições do mapa~~ (0.718.0: tabela com imagens, catálogo em grelha,
   ordenação); ~~janela «Completar ficha»~~ (0.719.0: botão direito e folha da ficha, um passo de anular);
   ~~modelos de ficha~~ (0.720.0: 12 modelos, campos dinâmicos, modelos do gabinete); ~~editor dos modelos na folha
   e código QR~~ (0.721.0); depois vistas explodidas, AutoFabrication. Nada inventado: o que o modelo não tem
   fica «[por definir]»; uma ficha de dimensões gerais nunca é dada como desenho de fabrico.

9. **Módulo AutoMEP — instalações técnicas** (em curso; pedido de 2026-12-22 em
   **docs/ARQSYNTH_AUTOMEP_PEDIDO.md**, plano por passos em **docs/ARQSYNTH_AUTOMEP.md**): ~~passo 1~~ (0.722.0: dados do
   local sem valores presumidos, necessidades por ambiente, grafo comum das redes, conectividade, incompatibilidades);
   ~~passo 2~~ (0.723.0: redes de água e esgotos do edifício inteiro com prumadas partilhadas, trancar, refazer, tirar);
   ~~passo 3~~ (0.724.0: pré-dimensionar todas as redes de uma vez, estado de cada rede, chuva do local);
   ~~passo 4~~ (0.725.0: tomadas, interruptores, luzes, quadros e circuitos do edifício inteiro, estado da eletricidade);
   ~~passo 5~~ (0.726.0: painel «Centro MEP», com isolar, ocultar, transparente e mapas dos resultados na vista);
   ~~passo 6~~ (0.728.0: «Atualizar instalações» refaz só o que mudou, com aviso na vista quando uma louça sai do sítio);
   ~~passo 7~~ (0.729.0: prioridades de concepção e «Comparar alternativas das redes», lado a lado, com números medidos);
   ~~passo 8~~ (0.730.0: «Reservatório e bomba», com volume pela autonomia, peso para a estrutura e curva do fabricante);
   ~~passo 9~~ (0.731.0: «Esgotos até à rua», com prumadas à altura certa, caixas de visita e verificação da saída por gravidade);
   ~~passo 10~~ (0.732.0: «Folhas das redes», com plantas por rede, esquemas verticais e isometrias, e «Aspeto das redes no papel»);
   passo 11, um sistema por versão: ~~telecomunicações~~ (0.733.0: dados, televisão, Wi-Fi, intercomunicadores e bastidores); ~~climatização~~ (0.734.0:
   cargas térmicas, unidades e extração); ~~energia solar~~ (0.735.0: painéis, coletores, inversor e bateria); ~~gás~~ (0.736.0: garrafas ou caixa de corte, tubos,
   torneiras, contadores e diâmetros). Os esgotos viram com duas curvas de 45° (0.737.0); as peças têm forma real, com registos, bocas de limpeza e chapéus (0.739.0). Caleiras, ralos e tubos de queda gerados (0.741.0), com coletores enterrados, caixas e descarga (0.742.0), e reservatório para rega e lavagem com rede não potável (0.743.0). Medições e orçamento das redes, com os preços do arquitecto (0.744.0). Zonas técnicas: por onde as redes podem, devem ou não podem passar, com courettes propostas (0.746.0). Água quente a partir de um piso do meio sem cruzamentos (0.747.0). Tubos de água a direito de um compartimento para o do lado (0.748.0). Ramais e tubos verticais que não se atravessam, também em casas com louças diferentes em cada piso (0.749.0). Mover um tubo à mão leva os que lhe estão ligados e deixa as louças no sítio (0.750.0). Mover uma louça leva os tubos dela (0.752.0). «Folhas das redes» faz também os alçados das paredes com louças, os cortes pelos tubos verticais e os pormenores de ligação (0.753.0). «Gerar climatização e extração» desenha também os tubos de cobre, os condensados e as condutas (0.754.0). Os onze passos estão feitos; o que falta do pedido está em `docs/ARQSYNTH_AUTOMEP.md` §9-A. Só «proposta conceptual»: o técnico responsável
   dimensiona, verifica e aprova.

10. **Módulo AutoCoordination — coordenação do projeto** (em curso; escolhido pelo dono a 2026-12-22; plano por passos em
   **docs/ARQSYNTH_AUTOCOORDINATION.md**): ~~passo 1~~ (0.738.0: «O que está desatualizado», uma só lista de todos os
   módulos, e «Atualizar o que é seguro», num passo de desfazer); ~~passo 2~~ (0.740.0: painel «Coordenação», que verifica
   sozinho o que a alteração tocou, leva ao elemento e diz que folhas mostram o que mudou); ~~passo 3~~ (0.745.0: «O que depende disto» e «Antes de mudar», com ensaio); depois 4 a 9 no plano. «Em dia» nunca quer dizer calculado, verificado nem aprovado.

## 5. Como se trabalha cada passo

1. Uma versão por passo, com testes automáticos (núcleo e janela real) e uma captura do que o dono do projeto deve
   ver.
2. CHANGELOG e ARQUITETURA (decisões) atualizados; este plano risca o passo feito.
3. No fim de cada passo, passos de teste numerados, clique a clique.
4. Decisões difíceis de desfazer — formato dos dados, motor, licença — perguntam-se antes.
