# Plano — os recursos que faltam ao arquiteto e ao engenheiro

Pedido do dono do projeto, 2026-11-16: «Faça planos para adicionar os recursos que faltam e devem ser simples de
manejar e intuitivos.» Parte da análise «satisfaz um arquiteto e engenheiro?» feita no mesmo dia, sobre a 0.602.

**Correção à análise.** A análise disse que as fases de obra não existiam. Existem desde a 0.45: cada elemento tem
Existente / Novo / A demolir / Temporário (propriedade `Status` do IFC), há a regra gráfica dos amarelos e vermelhos,
os modelos de vista «Existente», «Proposta» e «Alterações» e o papel com as cores portuguesas. O capítulo A trata só
do que lhes falta. Também as sapatas já verificam a tensão no terreno (tensão admissível e excentricidade, EC7 Anexo
D, `core/ec2.footing`): o capítulo I.3 acrescenta o resto, não começa do zero.

## 0. O contrato da simplicidade (vale para todos os capítulos)

Cada recurso novo cumpre estas regras. Se um passo não as cumprir, não está acabado.

1. **Não pergunta nada para começar.** O programa deduz o que pode do que já está desenhado:
   - o uso dos ambientes, os fogos e a tipologia (o leitor do Verificador, 0.416);
   - os materiais das camadas (dão a condutibilidade, a massa e a resistência ao fogo);
   - o concelho e a altitude (dão a zona climática e a zona de vento);
   - os aparelhos sanitários e os pontos elétricos (dão os caudais e as cargas).

   O arquiteto só corrige o que estiver mal. Cada valor deduzido mostra o porquê («Zona I2 — pelo concelho de Braga
   e pela altitude do terreno, 190 m»).
2. **Um botão por especialidade**, na aba **Analisar** da fita: Térmica, Acústica, Incêndio, Águas, Elétrica,
   Telecomunicações. Cada um abre um painel na coluna da direita, sempre com a mesma forma:
   - em cima, o semáforo (✓ cumpre / ⚠ recomendações / ✗ incumprimentos);
   - por baixo, a lista: ambiente ou elemento → regra → medido / exigido / artigo;
   - em baixo, os botões **Dimensionar** (quando o programa sabe escolher), **Ficha PDF/XLSX** e **Ver na planta**.
3. **Tudo no mesmo rodapé.** Cada especialidade entra como mais uma fonte do Verificador (filtro próprio, desligável).
   Quando uma ação cria um incumprimento, a faixa do rodapé fica vermelha com a frase inteira, como já acontece com o
   CTE e o RGEU.
4. **Vê-se na vista.** Cada especialidade tem uma regra gráfica de um clique (Colorir por ▸ …): a envolvente térmica,
   as classes de resistência ao fogo, os diâmetros das redes, as separações acústicas. Também tem um modelo de vista
   pronto para a folha, com a legenda posta sozinha.
5. **As Propriedades dizem o resultado.** Cada parede, laje, janela, porta ou tubo mostra um grupo com o valor e o
   estado: «U = 0,38 W/m²K ✓ (máx. 0,50)», «Rw ≈ 52 dB ✓», «EI 30 ✗ (exigido EI 60)», «DN 20, 1,2 m/s ✓».
6. **Cada falha diz como se corrige.** Quando a resposta é única aparece **Corrigir**:
   - «aumentar o isolamento para 6 cm»;
   - «trocar para a porta EI 60 da biblioteca»;
   - «subir para DN 25».

   Quando não é única, diz as opções.
7. **Nunca bloqueia, nunca pede contas.** Avisa. As contas estão na ficha, para quem as quiser ver.
8. **As regras são dados, os valores ficam «a confirmar».** Os números de cada regulamento vivem num pacote JSON
   (`arqbim/regulamentos/<país>/`), editável no editor de regulamentos (0.426), com a coluna «Conferido». O projeto
   guarda a cópia com que foi verificado.
9. **Rápido.** Depois de cada edição refaz-se só o que mudou e o que depende disso (como o vigilante do Verificador):
   menos de 50 ms por edição no projeto do dono, medido na janela real, em planta (lição das 0.597–0.602).
10. **Honesto.** Onde o resultado é uma estimativa de projeto e não o projeto da especialidade, a ficha e o painel
    dizem-no numa linha («Estimativa: o projeto de acústica é do especialista»).

Cada passo é uma versão: testes automáticos (núcleo e janela real), captura, CHANGELOG, e passos de teste numerados
clique a clique para o dono.

---

## A. Fases de obra — acabar o que existe (P, 4 versões)

**Para quê.** Em Portugal grande parte dos projetos são alterações e reabilitação. Hoje dá-se a fase à mão a cada
elemento, depois de desenhado. Falta que o desenho de alterações seja tão rápido como o de obra nova.

1. ~~**A fase com que se desenha, no rodapé.**~~ (0.604.0; a escolha não se guarda no projeto — ao abrir começa em
   «Novo»; dividir/juntar/aparar mantém a fase) Um botão «A desenhar: Novo ▾» (Existente / Novo / Temporário). O que se
   desenha a seguir fica com essa fase. Ao abrir a vista «Existente», o botão passa sozinho a Existente: o
   levantamento desenha-se aí sem pensar nisso. Um projeto sem fases não mostra o botão até se usar a primeira.
2. ~~**Ferramenta Demolir (o martelo)**~~ (0.605.0: Modelagem ▸ Geometria e Gerenciar ▸ Projeto; o troço marca-se
   a arrastar, não com dois cliques — um gesto, como o dono prefere desde a 0.380; o menu do botão direito veio na
   0.619.0), em Modelagem e no menu do botão direito:
   - um clique num elemento → A demolir (amarelo); outro clique → volta a Existente;
   - numa parede, dois cliques marcam só um troço: a parede divide-se e o troço fica A demolir;
   - Esc sai, como todas as ferramentas.
3. ~~**Vãos em paredes existentes, sozinhos.**~~ (0.606.0: nas plantas, no ecrã e no papel; Emparedar nas
   Propriedades da porta/janela. Restos: os alçados e cortes; alargar um vão existente)
   - Uma porta ou janela nova numa parede existente fica Nova (vermelho), e o pedaço de parede que sai aparece a
     amarelo na planta e no alçado, sem desenhar nada.
   - Uma porta existente marcada A demolir deixa o vão a fechar: um clique em **Emparedar** põe lá a parede nova
     (vermelho), com as camadas da parede onde está.
4. ~~**Quadros e medições por fase.**~~ (0.607.0: Quadro de alterações, Resíduos de demolição por código LER — a
   mais do plano —, legenda das fases no papel. O Verificador a olhar só para a proposta e o nível de intervenção do
   CTE ficam por fazer)
   - O quadro de áreas existente / proposta (para o licenciamento).
   - As medições do que se demole (m² de parede, m³ de entulho por material) e do que se constrói, nas Tabelas e no
     JSON do KazaFix Cost.
   - A legenda das cores das fases posta na folha quando a vista usa a regra das fases.

   O Verificador passa a olhar para a Proposta (ignora o que se demole) e usa a fase para o nível de intervenção (CTE
   art. 6.º).

Por decidir com o dono: se Cabo Verde usa a mesma convenção de cores (vermelho constrói, amarelo demole).

---

## B. Térmica — REH (Portugal) (G, 7 versões)

**Para quê.** O licenciamento pede o comportamento térmico. O arquiteto quer saber, enquanto desenha, se a parede, a
cobertura e a janela cumprem, e entregar as plantas de marcação da envolvente. O certificado energético (SCE) é do
perito qualificado: o programa prepara os dados, não o substitui.

Fonte: DL 101-D/2020 e Portaria 138-I/2021 (requisitos), Despacho com as zonas climáticas; valores da ITE 50 do LNEC
para os materiais. Tudo «a confirmar» com o texto publicado.

1. ~~**Materiais térmicos.**~~ (0.608.0: λ e massa nos materiais de base; os projetos antigos pela biblioteca; duas
   paredes isoladas novas no catálogo — faltam lajes e coberturas isoladas) Cada material da biblioteca ganha condutibilidade (λ), massa volúmica e calor específico
   (já se lê `Pset_MaterialThermal`, 0.272). Os materiais de origem vêm preenchidos com os valores da ITE 50. Nas
   Propriedades de cada parede, laje e cobertura: «U = 0,38 W/m²K», sempre visível.
2. **A zona climática sem perguntar.** (0.609.0, primeira parte: a zona escolhe-se nas Definições da verificação;
   pelo concelho e pela altitude quando houver as tabelas oficiais, com o dono) O concelho escolhe-se numa lista na Localização (que já existe), e a altitude
   lê-se no terreno. Daí saem a zona de inverno (I1–I3) e a de verão (V1–V3), escritas no rodapé da análise
   térmica.
3. ~~**A envolvente desenhada sozinha.**~~ (0.610.0: paredes, coberturas e lajes térreas; 0.626.0: as lajes entre
   pisos — sobre garagem, sobre o exterior, terraços; falta o btr; uma parede só com uma cor)
   - Os ambientes dividem-se em úteis (aquecidos) e não úteis (garagem, arrumos, desvão, caixa de escada comum),
     pelo uso que o Verificador já percebe.
   - Cada parede, laje e cobertura classifica-se como exterior, interior com espaço não útil (com o seu coeficiente
     btr) ou em contacto com o solo.
   - **Colorir por ▸ Envolvente térmica** dá as plantas e cortes de marcação: exterior a vermelho, com espaço não útil
     a azul, solo a castanho, com a legenda.
   - O arquiteto corrige um ambiente pelo uso; não há nada a desenhar à parte.
4. **Os vãos envidraçados.** (0.613.0, primeira parte: o Uw estimado pelo desenho; 0.639.0: o fator solar do vidro,
   a proteção — a escolhida na janela, ou o estore e as portadas do tipo —, a orientação e a regra do máximo do REH
   com «Corrigir»; 0.640.0: a pala por cima de cada vão medida no modelo e o seu Fo na regra, o que está ao lado
   medido e mostrado; faltam a tabela de Ff das palas verticais, os obstáculos do horizonte, o norte do projeto
   rodado e a inércia calculada)
   - O Uw de cada janela sai do Caixilho Studio (perfil + vidro).
   - Também o fator solar do vidro e da proteção (estore, portada), a orientação (pelo norte do projeto) e as
     palas, palas laterais e obstruções, medidas no modelo.
5. **Pontes térmicas.** (0.612.0, as planas — pilares, vigas e peças nas paredes exteriores, regra do dobro; faltam
   as caixas de estore e as lineares ψ)
   - Planas: pilares, vigas e caixas de estore na parede exterior, com o U de cada uma comparado com o da parede
     corrente (o máximo é o dobro). Na vista, um contorno laranja nas que falham, com «Corrigir: isolar pelo
     exterior».
   - Lineares: os valores de ψ da tabela por defeito, por tipo de ligação, contados pelo comprimento real no modelo.
6. **Os requisitos no Verificador (pacote «REH»).** (0.609.0, primeira parte: U máximo das paredes exteriores e das
   coberturas, valores a confirmar; 0.611.0: o «Corrigir» das paredes; faltam o fator solar, o U de referência e a
   ficha; 0.627.0: a ficha como tabela «Térmica: envolvente (REH)» — áreas, U, U máximo, orientação dos vãos —,
   exportável; faltam as plantas de marcação juntas no mesmo PDF)
   - U máximo por zona e por elemento, fator solar máximo, U de referência.
   - Cada falha com **Corrigir**: a espessura de isolamento que chega, calculada; ou a janela seguinte que cumpre.
   - Ficha PDF/XLSX: quadro dos U, das áreas, das orientações, e as plantas de marcação.
7. **Estimativa da classe (opcional, por decidir).** As necessidades de aquecimento e arrefecimento pelo método sazonal
   simplificado e a classe estimada, com a frase «Estimativa — o certificado é do perito qualificado». Mais as
   exportações para os programas dos peritos (por saber quais o dono usa).

Por decidir com o dono:
- o passo 7 (se entra ou não);
- se há regulamento térmico em Cabo Verde que se deva seguir (o CTE trata a ventilação e a insolação, não o U).

---

## C. Acústica — RRAE (Portugal) (M, 5 versões)

**Para quê.** Saber cedo se as paredes entre fogos, as lajes e a fachada chegam ao que o RRAE pede. O projeto de
acústica é do especialista: o programa avisa e prepara os dados.

Fonte: RRAE (DL 129/2002, alterado pelo DL 96/2008); método simplificado da EN ISO 12354. Valores «a confirmar».

1. ~~**O isolamento de cada parede e laje.**~~ (0.620.0: escrito no `AcousticRating`; o escrito à mão e o do tipo
   mandam; a parede leve do catálogo com 44 dB. Restos: as paredes duplas contam só a massa total; coberturas)
   - Rw estimado pela massa (a lei da massa, a partir da massa volúmica e da espessura das camadas — os mesmos
     materiais da térmica).
   - Para as paredes leves (gesso cartonado, wood frame), o valor do catálogo do tipo.
   - Nas Propriedades: «Rw ≈ 52 dB».
2. ~~**As separações sozinhas.**~~ (0.620.0: paredes e lajes, com os dB exigidos na legenda; no ecrã e no papel.
   Restos: os 40 dB da caixa de escada com elevador; a zona sensível/mista escolhe-se no passo 4) Pelo leitor dos fogos: entre fogos, entre fogo e zona comum, entre fogo e comércio ou
   garagem, fachada. **Colorir por ▸ Separações acústicas** pinta cada parede e laje pela exigência.
3. ~~**Entre fogos (sons aéreos).**~~ (0.621.0: pacote «RRAE» no Verificador, paredes e lajes; transmissões
   marginais por um valor único de 3 dB, não caminho a caminho; Corrigir muda o tipo da parede; a contra-parede e o
   teto falso ficam como conselho no «Porquê») O isolamento entre dois compartimentos (DnT,w), com o volume do compartimento
   recetor e as transmissões marginais pelo método simplificado, comparado com o mínimo. Cada falha com as opções:
   parede dupla, contra-fachada, mais massa.
4. ~~**Fachada.**~~ (0.622.0: Rw da janela pelo vidro, fachada por compartimento no pacote «RRAE», zona nas
   Definições da verificação — não na Localização, para ficar ao lado das zonas climáticas. Restos: caixa de estore,
   entradas de ar, coberturas inclinadas, acréscimo das fachadas muito envidraçadas) O Rw da parede e o das janelas (vidro e caixilho do Caixilho Studio, caixa de estore, entradas de ar)
   juntos pela área de cada um → D2m,nT,w, comparado com o exigido pela zona (sensível ou mista, escolhida uma vez na
   Localização).
5. ~~**Pavimentos (sons de percussão).**~~ (0.623.0: regras de percussão no pacote «RRAE»; o pavimento lido pelo
   nome dos materiais; a ficha é a tabela «Acústica: verificação (RRAE)», que exporta para XLSX e PDF. Restos: tetos
   falsos, lajes aligeiradas) Laje + revestimento (pavimento flutuante, manta) → L'nT,w estimado contra o
   máximo. Ficha acústica PDF/XLSX.

Por decidir com o dono: se Cabo Verde tem exigências acústicas a seguir.

---

## D. Segurança contra incêndio — SCIE (Portugal) (G, 6 versões)

**Para quê.** Numa moradia ou num edifício pequeno (1.ª categoria de risco) o que se entrega é a **ficha de
segurança**, e é o arquiteto que a faz. Nos maiores há o projeto de SCIE do especialista, mas a arquitetura tem de
respeitar as distâncias de evacuação, as larguras das saídas e a compartimentação desde o primeiro esboço.

Fonte: DL 220/2008 (alterado pelos DL 224/2015 e 95/2019) e RT-SCIE (Portaria 1532/2008, alterada pela Portaria
135/2020). Valores «a confirmar».

1. **Utilização-tipo e categoria de risco, sem perguntar.** (0.614.0, a UT I — habitação — pela altura e pelos pisos
   abaixo; faltam as outras UT, pelo efetivo)
   - A utilização-tipo (I habitacional, II estacionamento, III administrativo, …) sai do uso dos ambientes.
   - A altura da UT medida como o regulamento a define.
   - O efetivo pelos índices de ocupação por m² de cada uso.
   - Daí a categoria (1.ª a 4.ª), no rodapé e nas Propriedades do edifício, com o porquê.
2. **Resistência ao fogo.** (0.614.0: a estrutura — pilares, vigas, lajes, paredes resistentes — e o Corrigir no tipo;
   0.626.0: «Corrigir todos» aplica o exigido a todos os tipos de uma vez; a regra gráfica «Resistência ao fogo» já
   existia; faltam a compartimentação e as portas EI)
   - A exigida a cada elemento (estrutura R, paredes e lajes de compartimentação REI, portas EI), comparada com a
     `FireRating` que já existe no IFC.
   - **Colorir por ▸ Resistência ao fogo** para a planta de compartimentação.
   - Um botão **Aplicar o exigido aos tipos** preenche de uma vez o que falta.
3. **Caminhos de evacuação desenhados sozinhos.** (0.624.0: Analisar ▸ Caminhos de evacuação — do ponto mais
   afastado de cada compartimento à saída, com a distância; a regra dos 15 / 30 m fora dos fogos; vermelho o que
   falha; refaz-se sozinho. 0.625.0: guardados com cada vista e impressos nas plantas das folhas. Faltam: as unidades
   de passagem, o sentido das portas, as saídas pelo efetivo)
   - De cada ambiente até à saída, pelas portas (o mesmo grafo que já liga os fogos), desenhados na planta como
     linhas com a distância escrita.
   - Impasses e distâncias máximas comparadas com o regulamento; número de saídas pelo efetivo.
   - Largura em unidades de passagem (1 UP, 2 UP…) nas portas e corredores; sentido de abertura das portas.
   - A linha que falha fica vermelha. Mexe-se uma parede e a linha refaz-se.
4. **Equipamentos, com proposta automática (removível, como a da elétrica):** (0.641.0: os sete equipamentos com
   símbolo na planta, a proposta para os ambientes fora dos fogos — sinais de saída, luzes de emergência e
   extintores —, as duas regras dos extintores com «Corrigir», a tabela e a secção da ficha. Faltam: propor e
   verificar a deteção, o alarme e as bocas de incêndio pela utilização-tipo e categoria; verificar a iluminação de
   emergência e a sinalização; a distância ao extintor pelo caminho real)
   - extintores, sinalização e iluminação de emergência, deteção, botões de alarme, bocas de incêndio;
   - classes IFC `IfcFireSuppressionTerminal`, `IfcAlarm`, `IfcSensor`, `IfcLightFixture` (emergência);
   - símbolos normalizados na planta.
5. **Peças de SCIE.** (0.632.0: Analisar ▸ Dados para a ficha de segurança… — categoria, estrutura e caminhos de
   evacuação num PDF, para preencher o impresso; a planta com os caminhos já se imprime desde a 0.625. Faltam o
   impresso oficial da ANEPC, por combinar com o dono, e o modelo de vista «Segurança contra incêndio») Modelo de vista «Segurança contra incêndio» (compartimentos coloridos, caminhos, símbolos,
   legenda) e a **ficha de segurança** da 1.ª categoria preenchida a partir do modelo, em PDF.
6. **Acessos dos bombeiros** (vias, fachadas acessíveis, pontos de penetração), medidos no lote do Verificador
   (0.423).

Por decidir com o dono:
- a regulamentação de incêndio de Cabo Verde, se houver;
- a forma da ficha de segurança (o modelo oficial da ANEPC).

---

## E. Variantes de projeto (M, 3 versões)

**Para quê.** Mostrar ao cliente duas ou três soluções (a cozinha aberta ou fechada, a escada reta ou em L) sem
copiar o projeto inteiro.

1. ~~**Painel Variantes**, em Gerenciar.~~ (0.615.0; feito antes de D3 e C, que esperam valores oficiais)
   - Cria-se um conjunto («Cozinha») com as opções A, B, C.
   - Enquanto uma opção está ativa (o seu nome no rodapé, a cor de fundo da vista muda ligeiramente), o que se
     desenha fica nela.
   - A opção principal vê-se em todas as vistas; cada vista pode mostrar outra.
   - No IFC: um `IfcGroup` por opção, com o conjunto de propriedades do ArqSynth (os outros programas veem tudo).
2. **Comparar.** (0.616.0: a tabela lado a lado e as tabelas só com a principal; 0.643.0: Variantes ▸ Comparar lado
   a lado… — uma imagem da vista por opção, os números, a verificação dos elementos de cada uma e «Aceitar esta
   opção»; faltam duas vistas vivas ao mesmo tempo — uma mudança de fundo, por decidir com o dono — e as regras de
   ambiente e de edifício por opção)
   - Duas vistas lado a lado, uma por opção.
   - As áreas, as Tabelas e o Verificador por opção («B cumpre, A não»).
   - **Aceitar a opção B** apaga as outras (um Ctrl+Z).
3. ~~**Apresentar.**~~ Cada opção numa cena do ArqSynth Presentation, com o mesmo enquadramento, para passar de uma
   para a outra. (0.644.0: Comparar lado a lado ▸ Criar uma cena por opção; cada cena mostra a sua opção na aba do
   Presentation, nas miniaturas e no que se envia. Resto: a lista de camadas da aba não assinala o que a variante
   esconde)

---

## F. Águas e esgotos — dimensionamento (M, 5 versões)

**Para quê.** As redes já se desenham, com propostas automáticas (0.136–0.148). Falta saber o diâmetro de cada troço,
e a memória de cálculo.

Fonte: DR 23/95 (Regulamento Geral dos Sistemas Públicos e Prediais). Valores «a confirmar». Cabo Verde: por decidir.

1. ~~**Caudais sozinhos.**~~ (0.617.0; a entrada da rede escolhida pelo programa e corrigível num clique)
   - Cada aparelho (que já tem os seus conectores) traz o caudal instantâneo da tabela.
   - Em cada troço: o caudal acumulado e o caudal de cálculo com o coeficiente de simultaneidade, escritos nas
     Propriedades do tubo.
2. **Dimensionar a água** (um botão): (0.617.0: os diâmetros pela velocidade, a tabela, o pacote DR 23/95 e o
   Corrigir; 0.633.0: a pressão em cada aparelho, o mais desfavorável primeiro, com a pressão da rede nas Definições
   da verificação; 0.634.0: as curvas, tês e reduções acompanham o diâmetro; 0.635.0: os diâmetros escritos na planta, por
   escolha da vista; 0.636.0: «Colorir por ▸ Diâmetro». O passo 2 fica completo)
   - escolhe o diâmetro de cada troço para a velocidade ficar entre os limites;
   - calcula as perdas de carga e a pressão no aparelho mais desfavorável;
   - **Colorir por ▸ Diâmetro** e etiquetas DN postas sozinhas na planta;
   - o que não chega, a vermelho com «Corrigir».
3. **Água quente.** O equipamento (termoacumulador, caldeira, bomba de calor), os caudais e o retorno onde a distância
   o pede.
   (0.638.0: termoacumulador, esquentador a gás e bomba de calor como origem da rede quente e consumidor da fria; a
   capacidade pedida pelos ocupantes do fogo ou pelo caudal, com «Dar a capacidade pedida»; a espera em cada
   aparelho e o aviso de retorno acima de 3 l; duas tabelas; três regras de boa prática. Faltam: desenhar o retorno
   e a bomba de circulação, juntar as redes quentes de várias casas de banho sozinho, painéis solares, caldeira com
   aquecimento central)
4. **Dimensionar os esgotos.**
   - Caudais de descarga, ramais pelo aparelho, tubos de queda pela taxa de ocupação, coletores pela inclinação e
     pelo enchimento.
   - Os mesmos botões e cores.
   (0.637.0: cada rede lida das ligações a partir da saída; cada troço é ramal individual, ramal, tubo de queda ou
   coletor; diâmetro mínimo, inclinação 1–4 % e enchimento; a tabela «Esgotos: dimensionamento», quatro regras no
   Verificador com «Corrigir», «Instalações ▸ Dimensionar esgotos», as Propriedades do tubo; tubos PVC Ø40 a Ø200 no
   catálogo; a proposta de águas passa a ligar o chuveiro ao tubo de queda. Faltam: a ventilação secundária, as
   caixas de visita, o coletor até à rua desenhado sozinho, corrigir a inclinação com um botão)
5. **Águas pluviais.** (0.631.0: a área de cada calha lida do telhado, o caudal pela região pluviométrica, a
   capacidade de caleiras e tubos de queda, a tabela, as regras e o Corrigir; faltam as coberturas planas, o diâmetro
   dos tubos à escolha e a memória descritiva)
   - A área de cada água da cobertura (já se conhece) × a intensidade da chuva da região → as caleiras (a calha
     meia-cana da 0.432 já existe) e os tubos de queda.
   - A memória descritiva e de cálculo das redes em PDF, com os quadros por troço. (0.642.0: Instalações ▸ Memória
  descritiva das redes… — águas, água quente, esgotos, pluviais e quantidades, em PDF ou HTML; faltam as plantas
  das redes no mesmo documento e os cálculos passo a passo de cada troço)

---

## G. Elétrica pelas RTIEBT (M, 4 versões)

**Para quê.** Os pontos, os circuitos, as canalizações e o quadro de cargas já existem (0.143–0.147). Falta escolher o
cabo e a proteção de cada circuito e verificar as regras das instalações de utilização.

Fonte: RTIEBT (Portaria 949-A/2006). Valores «a confirmar». Cabo Verde: por decidir.

1. ~~**Dimensionar os circuitos**~~ (0.618.0: a queda de tensão e o botão; sem o modo de instalação dos cabos)
   (um botão):
   - a secção do cabo e o disjuntor de cada circuito (a corrente de serviço ≤ a nominal ≤ a admissível pelo modo de
     instalação);
   - a queda de tensão pelo comprimento real das canalizações desenhadas;
   - tudo escrito no quadro de cargas.
2. **As regras dos circuitos no Verificador:** (0.628.0: os volumes das casas de banho — desenhados na planta e
   verificados, pacote «RTIEBT»; o número máximo de pontos já existia na verificação elétrica; falta o diferencial de
   30 mA)
   - o número máximo de pontos por circuito;
   - o diferencial de 30 mA onde é exigido;
   - os **volumes das casas de banho** (0, 1, 2) desenhados na planta à volta da banheira e do duche, como as zonas
     livres das louças, com o aviso quando uma tomada ou interruptor cai dentro.
3. ~~**Esquema unifilar do quadro**~~ (0.629.0: «Esquema unifilar dos quadros» no Navegador, para pôr numa folha;
   a potência a contratar com simultaneidade 0,5 por confirmar; sem os diferenciais, que os circuitos não têm)
   desenhado sozinho numa folha, a partir dos circuitos, e a potência a contratar.
4. ~~**Ficha eletrotécnica**~~ (0.630.0: Instalações ▸ Ficha eletrotécnica… em PDF ou HTML; em XLSX servem as
   tabelas «Circuitos: quadro de cargas» e as quantidades, que já exportam) em PDF/XLSX, com as quantidades (já
   existentes) e a memória.

---

## H. Telecomunicações — ITED (M, 3 versões; a última por prioridade)

**Para quê.** O projeto ITED é do técnico ITED, mas o arquiteto precisa das tomadas, do ATI e da tubagem no modelo
para coordenar.

Fonte: Manual ITED (4.ª edição). Valores «a confirmar».

1. **Proposta automática** (removível), como a elétrica:
   - o ATI e o primário;
   - as tomadas de cada compartimento pela tipologia (pares de cobre, coaxial, fibra);
   - a tubagem até ao ATI;
   - classes IFC `IfcCommunicationsAppliance`, `IfcOutlet` (DATAOUTLET), `IfcCableCarrierSegment`.
2. **Verificação** no Verificador (tomadas por compartimento, distâncias, diâmetros da tubagem) e quantidades.
3. **Plantas e esquema** ITED numa folha, com os símbolos.

---

## I. Estrutura — da confiança ao que falta (G, 5 versões)

**Para quê.** Um engenheiro só assina com números em que confia. Hoje o cálculo é pré-dimensionamento, e diz-se.

1. ~~**Casos de validação.**~~ (0.619.0: nove casos — vigas, consolas, contínua, tirante, pórtico de três rótulas,
   laje apoiada nos quatro lados — e o relatório em Analisar ▸ Relatório de validação…. Restos: o pilar esbelto, a
   treliça e o edifício de exemplo com sismo)
   - Quinze casos com resposta conhecida, de livro ou de normas: viga apoiada, consola, pórtico, laje apoiada nos
     quatro lados, pilar esbelto, treliça, um edifício de exemplo com sismo.
   - Cada um corre na bateria de testes e compara-se com a resposta, com a tolerância escrita.
   - **Relatório de validação** em PDF, com os casos, os valores e as diferenças, que o engenheiro pode anexar.
2. **Verificar noutro programa.**
   - **Exportar o modelo de cálculo** (nós, barras, apoios, cargas e combinações) num formato de troca de modelos
     estruturais que os programas de cálculo comerciais leem (o SAF em XLSX, ou o IFC estrutural que já existe
     desde a 0.163 — confirmar qual o engenheiro parceiro usa).
   - Um botão **Comparar com resultados** lê os esforços que voltam e mostra as diferenças, barra a barra, com cores.
3. **Fundações (EC7), completar.** Além da tensão no terreno que já se verifica:
   - as abordagens de cálculo do Anexo Nacional;
   - o deslizamento e o derrubamento;
   - os assentamentos estimados.

   Os parâmetros do terreno (tensão, ângulo de atrito, coesão, peso), copiados do relatório geotécnico, ficam nas
   Propriedades do terreno, com valores por defeito marcados «a confirmar».
4. **Análise modal e espectro de resposta (EC8).**
   - Os modos de vibração, com 90 % da massa e a combinação CQC.
   - O programa verifica a regularidade em planta e em altura e escolhe o método (forças laterais ou modal), dizendo
     porquê.
   - Os modos **animados na vista 3D**, com o período e a massa de cada um: percebe-se num olhar se o edifício roda.
5. **Madeira (EC5).** Vigas, barrotes, asnas e madres da cobertura (o madeiramento já existe), paredes wood frame:
   - classes de serviço, flexão, corte, encurvadura, flechas e ligações simples;
   - no mesmo painel e com a mesma forma que o aço (EC3);
   - classes de madeira (C24, GL24h…) na biblioteca de materiais.

Por decidir com o dono:
- um engenheiro parceiro para escolher os casos de validação e o programa de comparação;
- se o EC5 entra antes ou depois das especialidades.

---

## J. Correções pequenas encontradas na análise (P) — feito na 0.603.0

O que se viu ao fazer: no carimbo o programa estava bem; só faltavam as fontes quando desenha sem ecrã (os testes, os
desenhos pedidos pela IA). Os comandos não ficaram cinzentos: saber se uma biblioteca carrega custa alguns segundos
no Windows (o render), por isso o comando pergunta quando é usado e responde com a mensagem.

1. ~~**Carimbo no Windows:**~~ (0.603.0: `QT_QPA_FONTDIR` sem ecrã) o texto cinzento «‹Dono de obra›» dos campos vazios não aparece quando se desenha o carimbo
   no arranque pelo Windows (`tests/test_title_block_drawn.py::Painting::test_paint`). Ver no ecrã e corrigir.
2. ~~**Teste das imagens no papel:**~~ (0.603.0) `tests/test_ifc.py::ImagesOnPaper::test_plan_and_dxf` espera um caminho à maneira
   do Linux. É o teste que está mal, não o programa: o teste passa a aceitar as duas formas.
3. ~~**Bibliotecas no Windows.**~~ (0.603.0: `arqbim/libraries.py`, a mensagem; devolver as bibliotecas fica por
   decidir com o dono) No arranque pelo Windows ficam de fora os ficheiros 3DM e dos programas de modelação 3D, as nuvens
   LAZ e E57, o render realista e **também a exportação USDZ** (não estava na lista da 0.602). Primeiro, dizer isto no
   próprio programa: o comando fica cinzento com «abra pelo WSL para usar». Depois, decidir com o dono como as
   devolver: versões das bibliotecas que o Smart App Control aceita, ou outro caminho.

---

## Ordem recomendada

| # | Capítulo | Porquê nesta ordem | Tamanho |
|---|---|---|---|
| 1 | J — correções pequenas | Rápido, e o dono já usa o Windows | P |
| 2 | A — fases de obra | Usado em quase todos os projetos de reabilitação; a base existe | P |
| 3 | B — térmica (passos 1–6) | Peça obrigatória do licenciamento; o U já se calcula | G |
| 4 | D — incêndio (1, 2, 5 primeiro) | A ficha de segurança da 1.ª categoria é do arquiteto | G |
| 5 | C — acústica | Usa os mesmos materiais (massa) da térmica | M |
| 6 | E — variantes | Pedido frequente dos clientes | M |
| 7 | F — águas | As redes já existem; falta o cálculo | M |
| 8 | G — elétrica | Os circuitos já existem; falta o cálculo | M |
| 9 | I — estrutura | Precisa de um engenheiro parceiro para validar | G |
| 10 | H — ITED | Projeto de outro técnico; só a coordenação | M |

**Antes de começar, por decidir com o dono:**
1. a ordem acima;
2. os regulamentos de Cabo Verde equivalentes (térmica, acústica, incêndio, redes, elétrica), se existirem;
3. a estimativa da classe energética (B.7);
4. o engenheiro parceiro e o programa de comparação (I.1, I.2);
5. o caminho para as bibliotecas bloqueadas no Windows (J.3).
