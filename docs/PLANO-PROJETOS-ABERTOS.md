# Plano — fechar o projeto, vários projetos abertos e transferir normas

Pedido do dono, 2026-11-17, palavra por palavra:

> «vamos trabalhar para que o programa possa fechar um projeto, sem fechar o programa, e abrir mais de um projeto ao
> mesmo tempo, os projetos abertos podem fazer troca de configurações e componentes entre eles, preciso de ferramenta
> de tranferir norma de projeto assim como nos programas BIM profissionais»

São três partes:

1. **Fechar o projeto sem fechar o programa.** O programa volta à página inicial e pergunta «Guardar?» se houver
   alterações.
2. **Vários projetos abertos ao mesmo tempo**, e passar de um para o outro como nos programas BIM profissionais. Cada projeto guarda as suas
   vistas e abas. A janela, a fita e os painéis são os mesmos e mostram sempre o projeto da frente.
3. **Trocar normas e componentes entre projetos abertos:**
   - a ferramenta **Gerir ▸ Transferir normas do projeto**, como a dos programas BIM profissionais;
   - copiar e colar elementos e componentes de um projeto para outro.

Este plano diz primeiro como o programa está montado hoje, depois a direção proposta, as decisões que são do dono e,
por fim, os passos. Cada passo é uma versão, a começar na 0.645.

---

## 1. Como está hoje (estudado na 0.644)

### Um só projeto, sempre o mesmo objeto

- A janela cria **um** `Document` ao abrir (`ui/main_window.py`, `self.doc = Document()`) e nunca o troca.
- **Novo** (`doc.new`) e **Abrir** (`doc.show_file`, `doc.show_preview` → `finish_opening`) **despejam o conteúdo de
  outro projeto nesse mesmo objeto** e avisam os ouvintes de que tudo mudou.
- Por isso tudo o que guardou uma referência ao documento continua certo depois de abrir outro ficheiro:
  - a vista 3D (`Viewport(canvas, doc)` subscreve o documento);
  - o painel Materiais (`material_editor.dock(self, self.doc)`);
  - o Verificador (`verify_bar.Verifier(self, self.doc, …)`);
  - as ferramentas (`host.doc.subscribe(...)` em `tools/select.py`, `tools/slab.py`, `tools/bim_draw.py`,
    `tools/roof_blocks.py` e `tools/wall_profile.py`);
  - a ligação à IA (`mcp/tools.Session.doc`);
  - a aba do Presentation, as Tabelas e o Gráfico Visual.
- O documento guarda muito mais do que o IFC (`doc.ifc`):
  - os esboços, as guias e as cotas;
  - os cortes, as folhas e o carimbo (`title_block`);
  - os modelos e os estilos de vista, o estilo gráfico e o estilo de cotas;
  - as definições das tabelas, as imagens e as ligações CAD e de nuvens de pontos;
  - as cenas do Presentation e a grelha;
  - as abas abertas (`open_views`) e as duas pilhas de desfazer e refazer.
- O documento também guarda **atributos acrescentados quando são precisos pela primeira vez** (`doc._wall_axes`,
  `doc._controls`…).
- Os resultados calculados de todo o documento guardam-se em `model/kept.py` (pelo documento e pelo seu IFC).
  Isto já está certo para vários projetos.

### O que hoje é «de todo o programa» mas devia ser «do projeto»

- **O catálogo de tipos** (`ifc/catalog.py`): `BY_KEY`, `MATERIALS`, `_PROJECT`, `OPENING_BY_KEY` e
  `_PROJECT_OPENINGS` guardam os tipos, os materiais, as portas e as janelas **do projeto aberto**.
  - `MainWindow._refresh_types` volta a preenchê-los a cada mudança (`catalog.set_project`, `set_project_openings`).
  - Os padrões de preenchimento seguem o mesmo caminho (`core/patterns.set_project`).
  - `catalog.add_project_type` / `add_project_opening` (em `model/bim.py`) **escrevem lá diretamente**.
- **Memórias guardadas pelo endereço do documento** (`id(self.doc)`):
  - em `render/viewport.py` há cerca de 8 sítios;
  - mais `tools/base.py:391` (`(id(doc), revision)`) e `ui/main_window.py:10982`.
  - Com o mesmo objeto a mostrar outro projeto, o endereço não muda e a revisão pode coincidir. Hoje isto já é um
    risco ao abrir outro ficheiro, e com a troca de projetos passaria a acontecer a toda a hora.
- **A janela guarda estado de um só projeto:**
  - as abas das vistas (`ViewTabs`), a seleção, a ferramenta ativa e a área de transferência (`_clipboard`, por ids);
  - a caixa de corte, a regra gráfica mostrada e o elemento isolado;
  - a aba do Presentation.
- **O que já é de todo o programa, e deve continuar a ser:**
  - o tema, o esquema do rato e a língua;
  - os recentes da página inicial;
  - o carimbo da empresa (`<suite>/carimbo.json`);
  - a biblioteca e as texturas.

### Onde vivem as «normas» de um projeto

| Norma (como nos programas BIM profissionais) | Onde vive no ArqSynth | Como se lê / escreve |
|---|---|---|
| Tipos de paredes, lajes, coberturas, pilares, vigas, sapatas, tubos… | IFC (tipos) | `project_types.read` / `bim.save_type` |
| Tipos de portas e janelas | IFC | `project_types.read_openings` / `bim.save_type` |
| Materiais | IFC | `project_types.materials` / `bim.save_material` |
| Padrões de preenchimento | IFC | `ifc.patterns()` / `bim.save_pattern` |
| Tipos de guarda-corpos | IFC | `ifc.railing_types()` / `bim.set_railing_type` |
| Telhas | IFC | `ifc.tile_types()` / `bim.register_tile` |
| Tipos dos outros elementos (0.414: superfícies, mobiliário…) | IFC | `model/element_types.py` |
| Componentes e grupos | IFC (tipos com forma) | `ifc.library()` / `append_components` |
| Estilos de vista | `.arqsynthbim` | `doc.view_styles` |
| Modelos de vista (com as regras gráficas) | `.arqsynthbim` | `doc.templates` |
| Estilos de objetos (penas e tramas por categoria) | `.arqsynthbim` | `doc.graphic_style` |
| Estilo das cotas | `.arqsynthbim` | `doc.dim_style` |
| Definições das tabelas | `.arqsynthbim` | `doc.schedule_defs` |
| Informações do projeto (campos do carimbo) | `.arqsynthbim` | `doc.title_block` |
| Definições da grelha | `.arqsynthbim` | `doc.grid_settings` |
| Definições da verificação (país, uso, obra, zonas…) | IFC (IfcProject «Verificacao») | `verify/project.py` |
| Definições estruturais (ações, vento…) | IFC | `ifc.structural_settings()` |
| Tabela de notas-chave | IFC | `ifc.keynote_table()` |
| Programa de necessidades | IFC | `ifc.room_program()` |

---

## 2. A direção proposta (técnica — decido eu, explico ao dono em palavras simples)

### 2.1 «Estacionar» o projeto que vai para trás

**Escolha:** a janela continua a ter **um só** `Document`, o da frente. Os outros projetos ficam **estacionados**.

- **Trocar de projeto** = guardar à parte todo o conteúdo do documento e pôr lá o do outro (`Document.park()` /
  `Document.unpark(estado)`), e avisar os ouvintes de que tudo mudou, como ao abrir um ficheiro.
- **O conteúdo é o `__dict__` inteiro**, tirando os ouvintes e o `relay`. Assim vão também os atributos
  acrescentados quando são precisos e as pilhas de desfazer e refazer: cada projeto tem **o seu próprio desfazer**.
- **Um projeto estacionado é um `Document` a sério, só que sem ouvintes.** Pode ser lido, por exemplo pela
  Transferência de normas e pelo colar entre projetos, sem vir para a frente.
- **Porque esta e não «uma vista 3D por projeto»:**
  - tudo o que hoje segura o documento continua certo sem mexer: a vista 3D, os painéis, as ferramentas, o
    Verificador e a ligação à IA;
  - várias telas 3D ao mesmo tempo no OpenGL do WSL são um risco que não vale a pena correr agora.
- **Custo da troca:** a vista 3D refaz os lotes a partir das formas já em memória. Não volta a ler o IFC nem a
  calcular a geometria. Num projeto pequeno como os do dono, deve levar menos de 1 s.
  - Medir com `core/perf.py` no passo 2.
  - Se pesar, guardar também os lotes da placa gráfica por projeto (fica para depois).

### 2.2 Cada projeto com o seu estado de janela

Ao estacionar um projeto, guardam-se com ele (`ProjectSlot`, em `ui/projects.py`):

- as abas das vistas (`views.state()`), a aba da frente e a câmara de cada uma;
- a seleção, a regra gráfica mostrada, a caixa de corte e o pavimento ativo;
- o estado da aba do Presentation.

A ferramenta que estiver a meio é cancelada antes da troca, como ao abrir um ficheiro.

### 2.3 Os estados de todo o programa

- **O catálogo segue sempre o projeto da frente.** Ao trocar de projeto, as listas de tipos, materiais, portas,
  janelas e padrões passam a ser as do outro (`_refresh_types` corre na troca). Os menus de tipos e a barra de
  parâmetros acompanham.
- **Só se altera o projeto da frente.** A transferência de normas e o colar trazem **para** o projeto da frente
  **de** outro, como nos programas BIM profissionais. O projeto de origem só é lido. Assim o catálogo global nunca mistura dois projetos.
- **As memórias guardadas por `id(doc)` passam a usar um número próprio de cada projeto** (`doc.uid`, que vai e
  vem com o estado).
  - A `revision` passa a ser contada para o programa inteiro, para nunca se repetir entre projetos.
  - Uma sonda de teste troca A → B → A e confirma que nenhum desenho de um aparece no outro.
- **Enquanto um projeto está a ser lido ou um trabalho corre** (`run_busy`, `Document.loading`), não se troca de
  projeto nem se fecha: o botão fica cinzento e a dica diz porquê.

### 2.4 Sem projeto nenhum

Ao fechar o último projeto, a janela fica só com a página inicial (o estado «sem projeto»):

- da fita ficam só Novo, Abrir, Novo a partir de modelo e os recentes;
- os painéis ficam vazios e cinzentos.

Por dentro continua a haver um `Document` vazio, que não aparece em lado nenhum. É o que já se faz hoje enquanto um
ficheiro está a ser lido (`_set_loading`), por isso a peça já existe.

---

## 3. Decisões que são do dono (perguntadas antes de começar)

**Decididas a 2026-11-17: o dono escolheu as quatro recomendadas** («Sim, as recomendadas»):

- abas de projeto no cabeçalho;
- página inicial sem projeto ao fechar o último;
- normas vindas dos projetos abertos e de um ficheiro no disco;
- ao colar, fica o tipo do projeto de destino, com aviso.

1. **Como se troca de projeto?**
   - **(a) Abas de projeto no cabeçalho, por cima das abas das vistas, como num navegador** — *recomendado*:
     - vê-se sempre o que está aberto e troca-se com um clique;
     - o × fecha o projeto e o * diz que tem alterações por guardar.
   - **(b) Uma lista ▾ no nome do projeto no cabeçalho**, mais **Vista ▸ Janelas ▸ Trocar de projeto**, como o
     «Alternar janelas» dos programas BIM profissionais.
   - **(c) As abas das vistas de todos os projetos juntas numa só fila**, cada projeto com a sua cor, como nos programas BIM profissionais
     2020+.

   Em qualquer escolha fica também **Vista ▸ Janelas ▸ Trocar de projeto** (o hábito dos programas BIM profissionais) e a página inicial
   mostra os «Projetos abertos».
2. **Ao fechar o último projeto:**
   - página inicial sem projeto nenhum, como nos programas BIM profissionais — *recomendado*;
   - ou abre logo um «Sem título» vazio, como hoje ao arrancar.
3. **De onde vêm as normas a transferir?**
   - dos projetos abertos **e também de um ficheiro no disco** (por exemplo um modelo da empresa ou um projeto
     antigo, lido sem o mostrar) — *recomendado*;
   - ou só dos projetos abertos, como nos programas BIM profissionais.
4. **Ao colar elementos de outro projeto, quando já há um tipo com o mesmo nome:**
   - usa o tipo do projeto de destino, como nos programas BIM profissionais, e avisa «N tipos duplicados: ficaram os deste projeto» —
     *recomendado*;
   - ou traz o de origem com outro nome («Parede 20 (2)»).

---

## 4. Os passos (cada um é uma versão)

Em todos os passos:

- testes em `tests/test_projects.py` (e nos testes do módulo mexido);
- um percurso na janela real em `tests/gui_smoke.py`, com capturas vistas;
- o desenho do ícone em `ui/art_icons.py` para cada botão novo da fita;
- entrada no `CHANGELOG.md`, e linha na tabela de decisões e no «Estado atual» do `ARQUITETURA.md`;
- a bateria completa limpa e um commit;
- os passos de teste para o dono, numerados clique a clique.

### Passo 1 — 0.645 Fechar o projeto sem fechar o programa

**Feito na 0.645** (commit dfa5f67). Também ficou o programa a arrancar sem projeto aberto, como nos programas BIM profissionais.

- **Ficheiro ▸ Fechar projeto** (e no menu do botão do programa): pergunta «Guardar?» se houver alterações
  (`_confirm_discard`), fecha e mostra a página inicial.
- **O estado «sem projeto»:**
  - fita só com Novo, Abrir e os recentes;
  - painéis vazios, abas das vistas fechadas e título da janela sem projeto.
- Do estado «sem projeto»: **Novo**, **Abrir**, um recente ou **Novo a partir de modelo** voltam ao trabalho
  normal.
- **Sair do programa** sem projeto aberto não pergunta nada.
- **Teste na janela:** abrir a casa de exemplo, mudar uma parede, Fechar projeto → «Guardar?» → Não → página
  inicial com a fita cinzenta → abrir o recente → a parede como estava no ficheiro.
- Esta versão só tem um projeto de cada vez. Os seguintes juntam os outros.

### Passo 2 — 0.646 Vários projetos abertos (o motor)

**Feito na 0.646.** O que ficou diferente do previsto:
- abrir de novo o ficheiro do projeto da frente volta a lê-lo no lugar (é o que o Sincronizar faz);
- partilhar um projeto põe a cópia local no lugar dele, em vez de abrir outro projeto ao lado;
- trocar para um projeto de 116 elementos leva ~0,2 s. As juntas fazem-se depois, aos poucos, como ao abrir.

- `Document.park()` / `unpark()`, `doc.uid` e a revisão contada para o programa inteiro.
- Trocar os `id(self.doc)` das memórias da vista 3D e das ferramentas por `doc.uid`.
- `ui/projects.py`: a lista dos projetos abertos (`ProjectSlot`: o documento estacionado + o estado da janela,
  ponto 2.2).
- **Abrir** e **Novo** passam a **acrescentar** um projeto, em vez de substituir o da frente.
  - Abrir um ficheiro que já está aberto só o traz para a frente, com aviso no rodapé.
- **Fechar projeto** passa para o projeto seguinte. Só com o último fechado é que fica a página inicial.
- **Sair** pergunta «Guardar?» projeto a projeto (Guardar / Não guardar / Cancelar, com o nome de cada um).
- **Medir a troca** num projeto pequeno e no grande do benchmark, e escrever os tempos no `benchmark/resultados.md`.
- **Testes:**
  - A → B → A: os elementos, cotas, abas, desfazer e catálogo de cada um voltam certos;
  - um tipo novo no A não aparece no B;
  - desfazer no B não mexe no A;
  - o Verificador e as Tabelas mostram o projeto da frente.
- Nesta versão troca-se só por **Vista ▸ Janelas ▸ Trocar de projeto** (lista simples). A forma escolhida pelo dono
  vem no passo 3.

### Passo 3 — 0.647 Trocar de projeto na janela

**Feito na 0.647.** A ligação à IA, as Tabelas e a aba do Presentation seguem a troca sozinhos, porque seguram o
mesmo documento. O modelo partilhado mostra as reservas do projeto que fica à frente.

- A forma escolhida pelo dono (decisão 1): abas de projeto, lista ▾ ou abas misturadas.
  - Nome, * por guardar, × para fechar e dica com o caminho do ficheiro.
- Atalho para o projeto seguinte: **Ctrl+F6**. Ctrl+Tab e Ctrl+Shift+Tab já passam as vistas, e Ctrl+W fecha a
  vista. Para fechar o projeto proponho **Ctrl+F4**, como nas janelas do Windows.
- Página inicial: um bloco «Projetos abertos» por cima dos recentes.
- O título da janela e o cabeçalho com o nome do projeto da frente.
- **Acompanham a troca:**
  - a ligação à IA (MCP), que passa a trabalhar no projeto da frente;
  - a aba do Presentation;
  - o painel de Tabelas, o Gráfico Visual e o modelo partilhado (Colaborar).
- **Teste na janela:** abrir dois projetos, trocar pelas abas, desenhar uma parede em cada, desfazer em cada,
  fechar um pelo ×.

### Passo 4 — 0.648 Transferir normas do projeto (1/2): tipos e materiais

**Feito na 0.648.** As telhas (tipos com forma) ficam para o passo 7, com os componentes. Os tipos dos outros
elementos já vieram neste passo.

- **Gerir ▸ Tipos ▸ Transferir normas do projeto** (ícone novo). A janela é como a dos programas BIM profissionais:
  - **«Copiar de:»** a lista dos outros projetos abertos (e, se o dono quiser, «Ficheiro no disco…», decisão 3);
  - **a lista de categorias com caixas**, mais **Marcar todos** e **Nenhum**: materiais, padrões de preenchimento,
    tipos de paredes, de lajes, de coberturas, de pilares e vigas, de sapatas, de portas, de janelas, de
    guarda-corpos, telhas e tipos dos outros elementos;
  - ao lado de cada categoria, quantos itens tem e quantos já existem no projeto da frente.
- **Quando um item já existe** (o mesmo nome), aparece a janela dos programas BIM profissionais com a lista dos repetidos:
  - **Substituir** — o item do projeto da frente fica igual ao de origem, e os elementos que o usam mudam;
  - **Novo apenas** — traz só os que faltam;
  - **Cancelar**.
- **As dependências vêm sozinhas:** um tipo de parede traz os seus materiais, e um material traz o seu padrão.
  - Um material que já existe é reaproveitado, a não ser que se tenha escolhido Substituir.
- **Tudo num só passo de desfazer** («Transferir normas de Casa B»).
- No fim, o rodapé diz «Transferidos 12 tipos, 5 materiais, 2 padrões; 3 substituídos».
- **Testes:** cada categoria, as três respostas aos repetidos, as dependências, o desfazer e o refazer, e o projeto
  de origem sem alteração nenhuma.

### Passo 5 — 0.649 Transferir normas do projeto (2/2): vistas, gráficos e definições

**Feito na 0.649.** As definições que são uma só, quando este projeto ainda está com as do programa, vêm mesmo com
«Novo apenas».

Mais categorias na mesma janela:

- estilos de vista e modelos de vista (com as suas regras gráficas; um modelo traz o estilo de vista que usa);
- estilos de objetos (penas e tramas por categoria: `graphic_style`) e estilo das cotas;
- definições das tabelas;
- informações do projeto (campos do carimbo);
- definições da verificação (país, uso, tipo de obra, zonas climática, acústica e de vento);
- definições estruturais, tabela de notas-chave, programa de necessidades e definições da grelha.

As definições que são uma só (estilo das cotas, verificação…) não têm «Novo apenas»: ou se substituem, ou não.

**Testes:** cada categoria, ida e volta por gravar e reabrir, e desfazer.

### Passo 6 — 0.650 Copiar e colar entre projetos

**Feito na 0.650.** Para já, «Colar nos pavimentos escolhidos» funciona só dentro do mesmo projeto (Ctrl+Shift+V).
Entre projetos: Ctrl+V ou Colar no mesmo lugar, e depois Repetir nos pavimentos.

- **Ctrl+C** no projeto A, trocar para o B, **Ctrl+V** no cursor, como o Ctrl+V de hoje.
- **Colar alinhado ▸ No mesmo lugar** (o «Paste Aligned ▸ Same Place» dos programas BIM profissionais) e **Nos pavimentos escolhidos**.
- **A área de transferência guarda o projeto de origem e os ids.** Ao colar, lê o projeto estacionado. Se ele já
  foi fechado, o rodapé diz que a cópia se perdeu.
- **Paredes, lajes, coberturas, pilares, vigas, escadas, guardas e mobiliário** vêm com:
  - os seus parâmetros (perfil, furos, ligações dentro do que se copiou);
  - as portas e janelas que têm;
  - o seu tipo e os seus materiais (decisão 4 para os repetidos).
- **Pavimentos:** cada elemento vai para o pavimento do B com o mesmo nome. Não havendo, vai para o de cota igual e,
  por fim, para o pavimento ativo, com aviso.
- **Esboços e linhas** copiam-se como hoje. Ambientes e cotas: só os ambientes. As cotas ficam para depois, como as
  anotações dos programas BIM profissionais, que pedem vista de destino.
- **Testes:**
  - copiar uma parede com janela de A para B, no cursor e no mesmo lugar;
  - o tipo repetido;
  - desfazer no B;
  - o IFC do B validado depois de gravado.

### Passo 7 — 0.651 Componentes entre projetos pela Biblioteca

**Feito na 0.651.** «Carregar no projeto» está no botão direito de um componente da Biblioteca (origem «No
projeto»), não no «Editar tipo».

**Plano completo (0.645–0.651).** Ficou por fazer:
- as telhas próprias (tipos com forma) na Transferir normas;
- ~~copiar cotas e anotações entre projetos~~ — feito na 0.652, a pedido do dono;
- guardar as juntas e os lotes da vista 3D com o projeto que fica atrás, para a troca ser instantânea em projetos
  grandes.

- Na Biblioteca, uma secção **«Projetos abertos»** com os componentes e os grupos de cada um, com miniatura.
  - Um clique coloca no projeto da frente (como os componentes de um ficheiro hoje, `append_components`).
  - **«Carregar no projeto»** só traz o tipo, sem colocar.
- Pela página dos tipos, **Editar tipo ▸ Carregar em ▸ (projeto aberto)**, como o «Load into Project» dos programas BIM profissionais,
  para mandar um tipo feito aqui para outro projeto aberto.
  - Esta é a única escrita no projeto que está para trás.
  - É feita trazendo-o à frente por um instante, para respeitar o ponto 2.3.
- **Teste na janela:** dois projetos, colocar no B um móvel do A pela Biblioteca, desfazer.

**Pronto** quando as três partes do pedido funcionam na janela real, com os testes e a bateria limpos.

---

## 5. Riscos e cuidados

- **Memória.** Cada projeto aberto ocupa a sua (IFC, formas e lotes). Num portátil, 3 ou 4 projetos pequenos não
  pesam. A página inicial mostra a memória usada se passar de um limite (a decidir depois de medir).
- **Trabalhos a meio.** Leitura de IFC, render, cálculo das redes e `run_busy`: não se troca de projeto nem se fecha
  enquanto correm.
- **Modelo partilhado (Colaborar).** As reservas são por projeto. Fechar um projeto partilhado com reservas pergunta
  se as devolve, como o «Sincronizar e fechar» dos programas BIM profissionais.
- **Testes antigos** que dependem de «Novo» substituir o projeto: o gui_smoke abre e cria muitos projetos seguidos.
  - Com o passo 2, cada Novo acrescentaria um projeto.
  - O `gui_smoke` passa a fechar o projeto de cada percurso no fim (`close_all`) para começar sempre limpo.
