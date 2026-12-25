# Valores a confirmar

Nas versões 0.608 a 0.618 entraram no programa números de regulamentos e de normas **escritos de memória, sem o
texto oficial à frente**. Estão todos marcados «a confirmar» e o programa diz isso em cada aviso. Esta lista junta-os
num só sítio, com o diploma onde se conferem e o sítio onde se mudam.

**Como confirmar um valor de um regulamento:** em **Analisar ▸ Editar regulamentos…**, abra o regulamento, corrija o
valor se for preciso e marque a caixa **Conferido**. A partir daí o aviso deixa de dizer «valor a confirmar».

**Como mudar um valor que não é de um regulamento** (materiais, caixilhos, caudais): diga-me qual e eu mudo no
programa; os dos materiais mudam-se também em **Gerenciar ▸ Materiais**.

## 1. Térmica — REH (pacote «REH», `arqbim/regulamentos/PT/reh.json`)

Conferir na **Portaria n.º 138-I/2021** (requisitos da envolvente, Portugal continental).

| O quê | I1 | I2 | I3 |
|---|---|---|---|
| U máximo das paredes exteriores (W/m²K) | 0,70 | 0,60 | 0,50 |
| U máximo das coberturas (W/m²K) | 0,50 | 0,45 | 0,40 |

| O quê | Valor |
|---|---|
| U de uma ponte térmica plana (pilar, viga na parede) ÷ U da parede | no máximo 2 vezes |

Por conferir também: se os máximos são diferentes nas regiões autónomas; se há valores próprios para pavimentos e
para elementos em contacto com espaços não úteis (o programa ainda não os verifica).

## 2. Materiais — condutibilidade térmica λ e massa volúmica (`arqbim/ifc/catalog.py`, `THERMAL`)

Conferir no **ITE 50 do LNEC** (ou nas fichas dos fabricantes).

| Material | Massa (kg/m³) | λ (W/m·K) |
|---|---|---|
| Reboco | 1900 | 1,30 |
| Bloco cerâmico (valor equivalente do tijolo furado) | 900 | 0,38 |
| Placa de gesso | 750 | 0,25 |
| Lã mineral | 40 | 0,040 |
| Betão | 2400 | 2,00 |
| Madeira | 550 | 0,15 |
| Alumínio | 2700 | 160 |
| Vidro | 2500 | 1,00 |
| Azulejo cerâmico | 2300 | 1,30 |
| Pedra natural | 2500 | 2,30 |
| Telha cerâmica | 1900 | 1,00 |
| Fibrocimento | 1800 | 0,60 |
| Multicamada (PEX-Al-PEX) | 950 | 0,43 |

O bloco cerâmico é o que mais pesa no U de uma parede de alvenaria: o valor depende do tijolo (furação, espessura).

## 3. Janelas — Uw estimado (`arqbim/core/window_thermal.py`)

Conferir na **EN ISO 10077-1** (anexos) ou, melhor, usar o Uw declarado pelo fabricante (escreve-se à mão na janela).

| O quê | Valor (W/m²K) |
|---|---|
| Vidro simples (até 10 mm) | 5,8 |
| Vidro duplo (até 30 mm) | 2,8 |
| Vidro triplo | 1,8 |
| Caixilho de alumínio com corte térmico | 3,4 |
| Caixilho de PVC | 1,8 |
| Caixilho de madeira | 2,0 |
| Caixilho de aço | 5,9 |
| Bordo do vidro (espaçador de alumínio), ψ em W/m·K: caixilho metálico / outro | 0,08 / 0,06 |

## 4. Incêndio — SCIE (pacote «SCIE», `arqbim/regulamentos/PT/scie.json`)

Conferir no **DL 220/2008** (categorias de risco) e na **Portaria 1532/2008** (RT-SCIE, resistência ao fogo).

Categoria de risco da habitação (utilização-tipo I):

| Categoria | Altura até | Pisos abaixo do plano de referência até |
|---|---|---|
| 1.ª | 9 m | 1 |
| 2.ª | 28 m | 3 |
| 3.ª | 50 m | 5 |
| 4.ª | mais | mais |

Resistência ao fogo da estrutura (pilares e vigas R; lajes e paredes resistentes REI), em minutos:

| 1.ª | 2.ª | 3.ª | 4.ª |
|---|---|---|---|
| 30 | 60 | 90 | 120 |

Por conferir também: como se mede a altura da utilização-tipo (o programa usa a cota do piso mais alto acima do piso à
cota 0).

Distância a percorrer até à saída (0.624, regra «Distância a percorrer até à saída»; RT-SCIE, art. 57.º):

| Situação | Máximo |
|---|---|
| Uma só saída (ponto em impasse) | 15 m |
| Saídas distintas | 30 m |

Por conferir também: a que compartimentos se aplica (o programa verifica os que não são de um fogo — zonas comuns,
comércio, serviços, garagem — e não exige nada no interior dos fogos); os valores próprios das vias horizontais de
evacuação e de cada utilização-tipo; se a distância se conta até à escada ou até à porta da caixa de escada.

Extintores (0.641, `arqbim/model/fire_equipment.py`) — conferir no **RT-SCIE, art. 163.º**:

| O quê | Valor |
|---|---|
| Onde se exigem | em todos os espaços, exceto no interior dos fogos de habitação |
| Número por piso | 1 por cada 200 m² de pavimento ou fração, com o mínimo de 2 |
| Distância de qualquer saída de um local ao extintor mais próximo | 15 m |
| Altura do manípulo | 1,20 m no máximo |

Escolhas do programa: a distância mede-se em linha reta, da porta mais afastada de cada compartimento; a proposta
põe um sinal de saída e uma luz de emergência por cima de cada porta para o exterior e uma luz a meio de cada
ambiente — uma regra prática, não a do regulamento. Por conferir também: as exigências de deteção, alarme, bocas de
incêndio, iluminação de emergência e sinalização por utilização-tipo e categoria de risco, que o programa ainda não
verifica; a regra dos 18 L de agente extintor por 500 m², que não entra.
## 5. Águas — DR 23/95 (pacote «DR 23/95» e `arqbim/core/water_supply.py`)

Conferir no **Decreto Regulamentar n.º 23/95**: art. 94.º (velocidades), Anexo IV (caudais instantâneos) e Anexo V
(caudais de cálculo).

| O quê | Valor |
|---|---|
| Velocidade mínima / máxima nos tubos | 0,5 / 2,0 m/s |
| Sanita (autoclismo), lavatório, bidé | 0,10 l/s |
| Duche, máquina de lavar loiça | 0,15 l/s |
| Lava-loiça, máquina de lavar roupa | 0,20 l/s |
| Banheira | 0,25 l/s |

Caudal de cálculo Qc a partir do caudal acumulado Qa (conforto médio), nunca mais do que Qa:

| Qa (l/s) | Qc |
|---|---|
| até 3,5 | 0,5469 × Qa^0,5137 |
| de 3,5 a 25 | 0,5226 × Qa^0,5364 |
| mais de 25 | 0,2525 × Qa^0,7587 |

Outros valores do cálculo (prática corrente, não do regulamento): perda de carga pela fórmula de Flamant (b =
0,000134 nos plásticos); acessórios contados como 20 % de comprimento a mais; diâmetro interior dos tubos multicamada
Ø16 → 12 mm, Ø20 → 16, Ø25 → 20, Ø32 → 26, Ø40 → 32, Ø50 → 40,8, Ø63 → 51,4 (os dois últimos, 0.724).

Pressão nos aparelhos (0.633, `arqbim/model/water_calc.py` e regras «pressão» do pacote DR 23/95):

| O quê | Valor | Fonte a conferir |
|---|---|---|
| Pressão mínima num aparelho | 50 kPa | DR 23/95, art. 87.º |
| Pressão máxima num aparelho | 600 kPa | DR 23/95, art. 87.º |
| Pressão da rede à entrada, quando o projeto não a diz | 300 kPa | valor habitual do programa: pedir à entidade gestora |

Águas pluviais (0.631, `arqbim/core/rainwater.py`; regras «pluviais» do pacote DR 23/95):

| O quê | Valor | Fonte a conferir |
|---|---|---|
| Intensidade da chuva, região A | I = 259,26 · t^(−0,562) mm/h (T = 5 anos) | DR 23/95, Anexo IX |
| Região B / região C | 0,8 × / 1,2 × a da região A | idem |
| Duração da chuva | 5 minutos (dá 105 mm/h na região A) | idem |
| Coeficiente de escoamento da cobertura | 1,0 | idem |
| Caleira meia-cana, em nível | Q = 0,9 × 2,78·10⁻⁵ × A^1,25 l/s (A em mm²) | EN 12056-3 |
| Caleira de outra secção | Q = 0,9 × 3,48·10⁻⁵ × A^1,25 l/s | EN 12056-3 |
| Tubo de queda (Wyly–Eaton) | Q = 2,5·10⁻⁴ × k^(−1/6) × d^(8/3) × f^(5/3) l/s, k = 0,25 mm, f = 0,33 | EN 12056-3 |

Por conferir também: que concelhos são de cada região; as dimensões das calhas do programa (15 × 10 cm) e o tubo de
queda de 8 cm.

## 6. Elétrica — queda de tensão (`arqbim/ifc/circuits.py`)

Conferir nas **RTIEBT** (Portaria 949-A/2006), secção 525.

| O quê | Valor |
|---|---|
| Queda de tensão máxima, iluminação | 3 % |
| Queda de tensão máxima, outros usos | 5 % |
| Resistividade do cobre à temperatura de serviço | 0,0225 Ω·mm²/m |

Já existiam (desde a 0.144) e também são «valores habituais do programa»: disjuntor e secção por tipo de circuito
(iluminação 10 A e 1,5 mm²; tomadas 16 A e 2,5 mm²; cozinha e aparelhos 20 A e 4 mm²) e o número máximo de pontos por
circuito (8 na iluminação e nas tomadas).

## 7. Resíduos de demolição — códigos LER (`arqbim/model/phase_tables.py`)

Conferir na **Lista Europeia de Resíduos** (Decisão 2014/955/UE), capítulo 17.

| Material | Código |
|---|---|
| Betão, blocos de betão | 17 01 01 |
| Tijolos | 17 01 02 |
| Ladrilhos, telhas e cerâmicos | 17 01 03 |
| Rebocos e argamassas (mistura) | 17 01 07 |
| Madeira / vidro / plástico | 17 02 01 / 17 02 02 / 17 02 03 |
| Misturas betuminosas | 17 03 02 |
| Cobre / alumínio / zinco / ferro e aço | 17 04 01 / 17 04 02 / 17 04 04 / 17 04 05 |
| Pedra e solos | 17 05 04 |
| Isolamentos | 17 06 04 |
| Gesso | 17 08 02 |
| Outros (mistura) | 17 09 04 |

## 8. Acústica — RRAE e a estimativa do Rw (`arqbim/model/sound_separations.py`, `arqbim/core/acoustics.py`)

Conferir no **RRAE** (DL 129/2002, na redação do DL 96/2008), artigo 5.º (edifícios habitacionais e mistos). A
proteger: quartos e zonas de estar dos fogos.

| Separação | Índice | Valor |
|---|---|---|
| Entre fogos | DnT,w mínimo | 50 dB |
| Com zona de circulação comum | DnT,w mínimo | 48 dB |
| Com garagem de parqueamento (coletiva) | DnT,w mínimo | 50 dB |
| Com comércio, indústria, serviços ou diversão | DnT,w mínimo | 58 dB |
| Com o exterior (fachada), zona mista | D2m,nT,w mínimo | 33 dB |
| Com o exterior (fachada), zona sensível | D2m,nT,w mínimo | 28 dB |

Os quatro mínimos entre compartimentos estão no pacote «RRAE» (`arqbim/regulamentos/PT/rrae.json`, mudam-se no editor de
regulamentos), e os dois da fachada também (regra «Isolamento sonoro da fachada», pela zona acústica escolhida nas
Definições da verificação).

O programa ainda **não** aplica: os 40 dB do caminho de circulação vertical com elevador; o acréscimo de 3 dB nas
fachadas com muita área de envidraçado.

A estimativa do Rw de uma parede ou laje maciça pela massa por m² (m'), em `core/acoustics.py`:

| Massa | Fórmula | Fonte a conferir |
|---|---|---|
| m' ≥ 150 kg/m² | Rw = 37,5 lg m' − 42 | EN ISO 12354-1, anexo B |
| m' < 150 kg/m² | Rw = 16,6 lg m' + 5 (nunca mais do que a de cima aos 150) | prática corrente (lei da massa das paredes simples leves) |

O cálculo entre compartimentos (0.621, `core/acoustics.py`):

| O quê | Valor | Fonte a conferir |
|---|---|---|
| Transmissões marginais (R'w = Rw − K) | K = 3 dB | EN ISO 12354-1, método simplificado: 2 a 4 dB em junções rígidas entre elementos pesados de massa semelhante; mais com paredes ou lajes leves aos lados |
| DnT,w = R'w + 10 lg(0,32 V / S) | T0 = 0,5 s | EN ISO 12354-1 |
| Parede dupla com lã mineral na caixa de ar (≥ 3 cm, panos ≥ 80 kg/m²) | + 2 dB sobre a lei da massa | prática corrente; com poliestireno na caixa, nada |
| Altura do compartimento sem laje por cima | 2,60 m | só para o volume |

A fachada (0.622, `core/acoustics.py`):

| O quê | Valor | Fonte a conferir |
|---|---|---|
| Janela de vidro simples (até 10 mm) | Rw 27 dB | catálogos de fabricantes; EN 12758 para o vidro |
| Janela de vidro duplo (até 30 mm, 4/16/4) | Rw 31 dB | idem |
| Janela de vidro mais espesso, laminado ou triplo | Rw 34 dB | idem |
| Porta exterior não envidraçada (maciça, com vedantes) | Rw 28 dB | idem |
| D2m,nT,w = R'w + 10 lg(V / 3S), fachada plana (ΔLfs = 0), sem transmissões marginais | — | EN ISO 12354-3 |

Os sons de percussão (0.623, pacote «RRAE» e `core/acoustics.py`):

| O quê | Valor | Fonte a conferir |
|---|---|---|
| L'nT,w máximo vindo de outro fogo ou de zona comum | 60 dB | RRAE, art. 5.º, n.º 1, al. e) |
| L'nT,w máximo vindo de comércio, indústria, serviços ou diversão | 50 dB | RRAE, art. 5.º, n.º 1, al. f) |
| Laje maciça nua | Ln,w,eq = 164 − 35 lg m' | EN ISO 12354-2, anexo B (100 a 600 kg/m²) |
| Transmissões marginais | K = 2 dB | EN ISO 12354-2 (tabela de 0 a 6 dB pelas massas) |
| L'nT,w = Ln,w,eq − ΔLw + K − 10 lg(0,032 V) | — | EN ISO 12354-2 |
| Betonilha flutuante sobre manta acústica (resiliente) | ΔLw = 22 dB | catálogos de fabricantes |
| Alcatifa | ΔLw = 22 dB | idem |
| Soalho ou laminado flutuante | ΔLw = 17 dB | idem |
| Cortiça | ΔLw = 15 dB | idem |
| Vinílico, linóleo | ΔLw = 8 dB | idem |

Valor de ensaio habitual da parede leve do catálogo (`catalog.SOUND`): «Parede drywall 10 cm» (uma placa de 12,5 mm
de cada lado, montantes de 75 mm com lã mineral) → **Rw 44 dB**. Conferir no relatório de ensaio do fabricante.

## 9. Elétrica — volumes das casas de banho (pacote «RTIEBT», `arqbim/model/bath_volumes.py`)

Conferir nas **RTIEBT** (Portaria 949-A/2006), secção 701 (locais que contêm banheira ou chuveiro).

| O quê | Valor |
|---|---|
| Volume 2: distância para lá da banheira ou da base de duche | 0,60 m |
| Altura dos volumes 1 e 2 acima do pavimento | 2,25 m |
| Tomadas, interruptores e caixas nos volumes 1 e 2 | não permitidos (0) |

Por conferir também: os casos especiais permitidos (tomada com transformador de separação, tensão reduzida de
segurança); o volume 3 (2,40 m para lá do volume 2) e a exigência do diferencial de 30 mA, que o programa ainda não
verifica; se nos duches sem base o volume 1 se mede a 1,20 m do ponto de água.

## 10. Elétrica — potência a contratar (`arqbim/model/unifilar.py`)

Valores habituais do programa, não de um regulamento: conferir com o técnico responsável e com o comercializador.

| O quê | Valor |
|---|---|
| Simultaneidade tomada para a potência a contratar | 0,5 da potência instalada |
| Escalões de potência contratada (monofásico, 230 V) | 1,15 · 2,3 · 3,45 · 4,6 · 5,75 · 6,9 · 10,35 · 13,8 · 17,25 · 20,7 kVA |

Por conferir também: as potências mínimas por tipologia de habitação e a passagem a trifásico.

## 11. Esgotos — dimensionamento (pacote «DR 23/95», `arqbim/core/drainage.py`, `arqbim/model/drain_calc.py`)

Conferir no **Decreto Regulamentar n.º 23/95**, título V (drenagem predial de águas residuais) e anexos XIV a XVII.

| O quê | Valor |
|---|---|
| Caudal de descarga da bacia de retrete | 90 l/min |
| Caudal de descarga do lavatório, bidé, chuveiro, lava-loiça | 30 l/min |
| Caudal de descarga da banheira, máquina de lavar roupa, máquina de lavar loiça | 60 l/min |
| Diâmetro mínimo do ramal individual da bacia de retrete | 90 mm |
| Diâmetro mínimo do ramal individual do lavatório, bidé, chuveiro, banheira | 40 mm |
| Diâmetro mínimo do ramal individual do lava-loiça e das máquinas | 50 mm |
| Caudal de cálculo | Qc = 7,3497 × Qa^0,5352 (l/min), nunca acima de Qa |
| Inclinação dos ramais de descarga e dos coletores prediais | 10 a 40 mm/m (1 % a 4 %) |
| Ramais não individuais e coletores | escoamento a meia secção, Manning-Strickler |
| Rugosidade K do PVC (betão 75; grés e metal 90) | 120 m^(1/3)/s |
| Tubo de queda | D = 4,4205 × Qc^(3/8) × ts^(−5/8) (D em mm, Qc em l/min) |
| Taxa de ocupação ts sem ventilação secundária | 1/3 até 50 mm · 1/4 até 75 · 1/5 até 100 · 1/6 até 125 · 1/7 acima |
| Diâmetro mínimo do tubo de queda | 50 mm, e nunca abaixo do maior ramal que nele descarrega |
| Diâmetro mínimo do coletor predial | 100 mm |
| Diâmetro interior do tubo de PVC (EN 1329) | Ø40 → 34 · Ø50 → 44 · Ø75 → 69 · Ø90 → 84 · Ø100 → 93,6 · Ø110 → 103,6 · Ø125 → 118,6 · Ø160 → 153,6 · Ø200 → 192,2 mm |

Escolhas do programa, não do regulamento: o ramal individual é verificado só pelo diâmetro mínimo do aparelho (não pela
capacidade a secção cheia nem pela distância ao tubo de queda); o pedaço que sai do aparelho (a cauda do sifão) fica
fora da regra das inclinações; um troço vertical só é «tubo de queda» com mais de um aparelho. Por conferir também:
quando é obrigatória a ventilação secundária, as caixas de visita e as câmaras de ramal de ligação, que o programa
ainda não verifica.

## 12. Água quente (`arqbim/core/hot_water.py`, pacote «Boas práticas»)

Valores de referência, não exigências legais — o programa só avisa.

| O quê | Valor | Fonte a conferir |
|---|---|---|
| Ocupantes convencionais do fogo | 2 num T0 ou T1; quartos + 1 nos outros | REH (Despacho 15793-K/2013 e seguintes) |
| Consumo diário de água quente a 60 °C | 40 l por ocupante | REH (MAQS = 40 l × n) |
| Aquecimento da água para a energia útil | 35 °C, 365 dias | REH |
| Depósito (termoacumulador, bomba de calor) | volume ≥ consumo de um dia | prática corrente; os fabricantes indicam menos para tarifa simples |
| Esquentador | caudal nominal (l/min a ΔT 25 °C) ≥ caudal de cálculo da rede quente | prática corrente |
| Retorno de água quente | acima de 3 l de água parada entre o equipamento e a torneira | DVGW W 551 (regra alemã dos 3 litros); não há número no DR 23/95 que o programa conheça |
| Potência para os circuitos | termoacumulador 1500 W; bomba de calor 700 W | catálogos de fabricantes |
| Capacidades à escolha | 50, 80, 100, 150, 200 l · 150, 200, 270, 300 l · 11, 14, 17, 20, 24, 27 l/min | catálogos de fabricantes |

Por conferir também: se o DR 23/95 fixa uma distância ou um tempo de espera a partir do qual a circulação é
obrigatória; a regra do esquentador pelo caudal de cálculo inteiro é exigente (um T2 com cozinha e uma casa de banho
pede cerca de 22 l/min, quando o habitual é 11 a 14) — pode querer-se uma regra por «pontos em simultâneo».

## 13. Térmica — fator solar dos vãos envidraçados (pacote «REH», `arqbim/core/solar.py`)

Conferir na **Portaria n.º 138-I/2021** (fatores solares máximos) e no Despacho dos parâmetros térmicos (tabela dos
fatores solares dos vãos com dispositivos de proteção).

| O quê | Valor |
|---|---|
| g do vidro (incolor): simples · duplo · triplo | 0,85 · 0,75 · 0,65 |
| Vidro de referência das proteções | 0,75 (duplo) · 0,85 (simples) |
| gT máximo, inércia média ou forte | 0,56 (V1) · 0,56 (V2) · 0,50 (V3) |
| gT máximo, inércia fraca | 0,15 (V1) · 0,10 (V2) · 0,10 (V3) |
| Isenção | vãos do quadrante norte (NO a NE); vãos até 5 % do pavimento do compartimento |
| Acima de 15 % do pavimento | máximo × 0,15 / (área dos vãos / área de pavimento) |

Fator do vão com a proteção ativada sobre vidro duplo (cor clara · média · escura); entre parênteses, sobre vidro simples:

| Proteção | Valor |
|---|---|
| Persiana exterior de réguas (estore) | 0,04 · 0,07 · 0,09 (0,07 · 0,10 · 0,13) |
| Portadas de lâminas exteriores | 0,04 · 0,05 · 0,06 (0,05 · 0,08 · 0,10) |
| Portadas opacas exteriores | 0,03 · 0,05 · 0,06 (0,04 · 0,07 · 0,09) |
| Estore veneziano exterior | 0,09 (0,14) |
| Toldo de lona opaca | 0,04 · 0,06 · 0,08 (0,07 · 0,09 · 0,12) |
| Cortina opaca interior | 0,37 · 0,46 · 0,55 (0,33 · 0,44 · 0,54) |
| Cortina translúcida interior | 0,38 · 0,48 · 0,58 (0,36 · 0,46 · 0,56) |
| Estore de lâminas interior | 0,47 · 0,59 · 0,69 (0,45 · 0,56 · 0,65) |
| Portadas interiores | 0,35 · 0,46 · 0,58 (0,30 · 0,40 · 0,50) |

Fator de sombreamento da pala horizontal no verão, Fo (0.640), pelo ângulo com que a pala se vê do meio do vão — a
conferir na tabela do Despacho (era o Quadro V.1 do RCCTE). **Confiança média: confira estes números primeiro.**

| Orientação | 30° | 45° | 60° |
|---|---|---|---|
| N | 0,98 | 0,97 | 0,94 |
| NE e NO | 0,86 | 0,78 | 0,70 |
| E e O | 0,75 | 0,64 | 0,55 |
| SE e SO | 0,68 | 0,57 | 0,50 |
| S | 0,63 | 0,55 | 0,52 |

Sem pala, Fo = 1; entre os ângulos o programa interpola em linha reta; acima de 60° usa o valor dos 60°.

**Falta dar: a tabela do fator Ff das palas verticais** (por orientação, ângulo e lado esquerdo ou direito). O
programa mede os ângulos mas conta Ff = 1 até a ter (`solar.FINS`).

Escolhas do programa: a área do vão é a do vão inteiro (largura × altura); o norte é o +Y da planta; a cor da
proteção desenhada sai da luminosidade do material; a pala mede-se da face exterior da parede e só conta se cobrir o
vão em toda a largura; os obstáculos do horizonte não entram; a inércia térmica é escolhida pelo arquiteto, não
calculada. Por conferir também: se a regra do REH em vigor compara
gT ou gT · Fo · Ff, e se a soma dos vãos do compartimento conta os virados a norte.

## 14. Concepção — janelas geradas (`arqbim/core/concept/data.py`, `Profile`)

**Não são valores de nenhum regulamento**: são escolhas do programa para um primeiro esboço (0.662), e as janelas
geradas não comprovam iluminação natural, ventilação nem conforto. Mudam-se na aba **Concepção**, sem nada
escolhido na tela, em **Perfil de geração** (coluna da direita); se o dono quiser outros valores de fábrica, diga
quais e eu mudo no programa.

| O quê | Valor por omissão |
|---|---|
| Tipo de janela | 120×120, peitoril a 1,00 m (`janela_120`) |
| Área de vão pretendida | 10 % da área útil do compartimento |
| Janela ao canto, no mínimo | 0,40 m |
| Entre janelas e portas, no mínimo | 0,40 m |
| Janelas viradas a | sem preferência (a fachada com o troço livre mais comprido) |

Escolhas do programa: a área do vão é a do vão inteiro (largura × altura do tipo); o número de janelas desconta a
tolerância de área do perfil (5 % por omissão) antes de arredondar para cima; o norte é o do terreno da Concepção.

### Portas e janelas postas à mão na tela (0.664; `core/concept/windows.py`, `ui/concept_canvas.py`)

Escolhas do programa, não de nenhum regulamento. O que o arquiteto põe ou arrasta à mão só é desviado por estes mínimos (as distâncias de 0,40 m acima valem só para as janelas que o programa põe sozinho).

| O quê | Valor |
|---|---|
| Do aro de uma janela à mão à face da parede que chega ao canto, no mínimo (`HAND_CORNER`) | 0,05 m |
| Entre uma janela à mão e outra porta ou janela na mesma parede, no mínimo (`HAND_GAP`) | 0,10 m |
| Salto ao arrastar uma porta ou uma janela (`OPENING_STEP`; Ctrl: sem saltos) | 0,05 m, a contar do início da parede |
| Da porta ao canto da parede, no mínimo | a «folga da porta» do perfil (0,10 m) + meia espessura da parede exterior — como já era |

### Para onde as portas abrem (0.665; `core/concept/doors.py`)

Escolhas do programa para um primeiro desenho, **não tiradas de nenhum regulamento**: não comprovam a segurança contra incêndio nem as acessibilidades. Cada porta pode ser virada à mão.

| O quê | Valor |
|---|---|
| Lotação de um compartimento acima da qual as portas dele abrem no sentido da saída, com a regra «Saídas para fora» (`CROWD`) | 50 pessoas |
| Usos de passagem — a porta abre a partir deles (grau 0) | circulação, entrada, escada |
| Usos por onde se passa para outros (grau 1) | estar, refeições, atendimento, loja |
| Usos de fim de percurso — a porta abre para dentro deles (grau 3) | sanitário, arrumos, lavandaria, vestiário, técnica, lixo, câmara frigorífica, armazém, cofre |
| Todos os outros usos (grau 2) | quarto, cozinha, escritório, sala de aula… |
| Dois compartimentos do mesmo grau | abre para o que tem menos portas; depois, para o mais pequeno |
| Porta exatamente a meio da parede | dobradiça do lado do início da parede (a esquerda ou o lado de baixo, em planta) |
| Tipologia sem regra dita no perfil | `habitacao…`: para dentro; qualquer outra: saídas para fora |

## 15. Concepção — laje de piso e pavimentos gerados (`arqbim/core/concept/floors.py`, `BY_USE`; `data.py`, `Profile`)

**Não são valores de nenhum regulamento nem um dimensionamento estrutural**: são escolhas do programa para um
primeiro esboço (0.663). A laje gerada tem a espessura do tipo escolhido e nada mais; quem a dimensiona é o
projeto de estruturas. Mudam-se na aba **Concepção**: a laje e o pavimento de todo o estudo em **Perfil de
geração** (sem nada escolhido na tela); o pavimento de um compartimento nas propriedades desse compartimento.

| O quê | Valor por omissão |
|---|---|
| Tipo de laje de piso | Laje de concreto 15 cm (`laje_15`), face de cima à cota do piso |
| Pavimento | «Automático»: o habitual para o uso do compartimento (tabela abaixo) |
| Menos do que isto não é pavimento nem pátio dentro da laje | 0,05 m² |

| Uso do compartimento | Pavimento habitual |
|---|---|
| Estar, refeições, quarto, escritório, circulação | madeira |
| Cozinha, instalação sanitária, lavandaria, entrada, arrumos | cerâmico |
| Garagem | betão |
| Outro uso que não está na tabela | cerâmico |

Escolhas do programa: um espaço exterior só leva pavimento se o arquiteto lho der (o seu próprio, ou «Automático»
escolhido nesse espaço — então cerâmico); o pavimento ocupa o compartimento até às faces das paredes, sem entrar
nos vãos das portas.

## 16. Automação — perfis de documentação de origem (`arqbim/core/automation/profiles.py`, `_NATIVE`)

**Não são valores de nenhum regulamento nem de nenhuma norma de desenho**: são a proposta do programa para cada
fase do projeto (0.674), para as automações terem por onde começar. Escolhe-se o perfil do projeto no cimo do
painel **Automação**. Para ter valores seus: por agora, diga-me quais e eu mudo no programa (o editor de perfis na
janela ainda não existe).

| Perfil | Filas de cotas por fora | Vãos | Cotas tiradas a | Cotas por dentro | Papel | Carimbo | Alçados | Cortes |
|---|---|---|---|---|---|---|---|---|
| Estudo prévio | total | não | faces | não | A3 | compacto | sim | não |
| Anteprojeto | cantos, total | não | faces | sim | A3 | completo | sim | sim |
| Licenciamento (o de origem) | vãos, paredes, cantos, total | ombreiras | faces | sim | A2 | completo | sim | sim |
| Projeto de execução | vãos, paredes, cantos, total | ombreiras | faces do núcleo (tosco) | sim | A1 | completo | sim | sim |
| Projeto de especialidades | paredes, cantos, total | não | eixos | não | A1 | completo | não | sim |
| Telas finais | vãos, paredes, cantos, total | ombreiras | faces | sim | A2 | completo | sim | sim |
| Apresentação comercial | total | não | faces | não | A3 | faixa | sim | não |

Por confirmar com o dono: se estas escolhas são as do gabinete em cada fase; se o perfil de origem deve ser o
Licenciamento; e que mais deve um perfil guardar (escalas por tipo de vista, tabelas obrigatórias, numeração das
folhas) — entra nas fases 2 a 6 do roteiro (docs/ARQSYNTH_AUTOMATION_ROADMAP.md).

As distâncias das filas de cotas ao edifício (8 mm de papel a primeira, 7 mm entre filas) são as que a ferramenta
**Cotas exteriores** já usava; passam para o perfil na Fase 2.

## 17. AutoFurnishing — espaços de uso e larguras de passagem (`arqbim/core/furnish/objects.py`, `programs.py`)

**Não são valores de nenhum regulamento**: são recomendações ergonómicas correntes, propostas pelo programa (0.677)
para o mobiliário automático saber quanto espaço deixar. O programa nunca os apresenta como exigência legal. Para
ter os seus: diga-me quais, ou escreva-os em `<pasta da suite>/mobilar/objetos.json`.

| Valor | O que é | Proposta |
|---|---|---|
| Ao lado da cama | faixa por onde se entra na cama e se faz a cama (cada lado da cama de casal; um lado da de solteiro) | 0,60 m |
| Junto à cabeceira | parte dessa faixa que pode ser ocupada pela mesa de cabeceira | 0,45 m |
| Aos pés da cama | desejável, não indispensável (desconta na pontuação se faltar) | 0,60 m |
| Portas do roupeiro | o que as portas varrem ao abrir | 0,50 m |
| Frente do roupeiro | onde se está para o usar | 0,70 m |
| Secretária | espaço da cadeira afastada | 0,75 m |
| Estante | frente | 0,60 m |
| Sofá e poltrona | frente (pernas, mesa de centro) | 0,45 m |
| Mesa de jantar | à volta (cadeira afastada) | 0,60 m |
| Frente de uma janela | faixa onde não fica nada mais alto que o peitoril | 0,50 m (0,60 nos perfis folgado e cadeira de rodas) |
| Aproximação a uma porta | profundidade livre atrás da porta, à largura do vão | 0,80 m (0,90 folgado; 1,20 cadeira de rodas) |

| Perfil de circulação | Largura de passagem | Círculo de manobra |
|---|---|---|
| Uma pessoa (o de origem) | 0,60 m | — |
| Passagem folgada | 0,80 m | — |
| Cadeira de rodas | 0,90 m | 1,50 m de diâmetro, ligado à porta |

| Regra do programa | Proposta |
|---|---|
| Quarto sem «casal» nem «individual» no nome: de casal a partir de | 10,5 m² |
| Largura dos roupeiros experimentados, do maior para o menor | casal: 2,00 · 1,80 · 1,50 · 1,20 · 1,00 m; individual: 1,50 · 1,20 · 1,00 · 0,80 m |
| Preferências de lugar | cama: fora da parede da porta e da da janela, longe da porta, a de casal centrada na parede e a de solteiro ao canto; roupeiro: ao canto, fora da parede da janela, perto da porta; secretária: perto da janela |
| Secretária | opcional no quarto de casal; recomendada no individual |
| Uma faixa ao lado de um móvel conta como «sem uso» quando | mais de metade dela não é alcançada por uma pessoa com a largura do perfil |

Salas (0.678):

| Valor | O que é | Proposta |
|---|---|---|
| Sofá — mesa de centro | entre a frente do sofá e a mesa de centro | 0,45 m |
| Sofá — móvel de TV | da frente do sofá à frente do móvel | entre 1,80 m e 4,50 m (preferida: 3,00 m) |
| Desvio do móvel de TV | quanto o meio do móvel pode estar fora do eixo do sofá; e quanto pode estar rodado | 0,60 m; 20° |
| Faixa de visão | largura da faixa entre a mesa de centro e o móvel de TV onde nada é posto | 1,00 m |
| Poltrona | do topo da mesa de centro à poltrona, virada para a mesa | 0,45 m |
| Cadeira debaixo da mesa | quanto uma cadeira arrumada entra debaixo do tampo (mesa de jantar, secretária) sem ser colisão | até 0,30 m (o programa arruma-as a 0,15 m) |
| Mesa livre «bem posta» | chão a toda a volta a partir do qual mais não melhora a pontuação | 1,20 m |
| Sala de estar com mesa de jantar | a partir de que área, quando o projeto não tem sala de refeições | 18 m² |
| Sala de jantar de habitação | até que área (maior: refeitório, sem programa) | 30 m² |
| Mesas experimentadas | da maior para a menor | 1,80 × 0,90 m com 6 cadeiras; 1,20 × 0,80 m com 4; 1,20 × 0,80 m encostada, com 4 |
| Preferências de lugar | sofá: parede maior, fora da parede da porta, centrado, longe da porta, fora da parede da janela; planta: ao canto, perto da janela; móvel de TV recomendado; poltrona, estante e planta opcionais |

Instalações sanitárias (0.679):

| Valor | O que é | Proposta |
|---|---|---|
| Frente de uma louça | onde se está para a usar (é a profundidade da zona livre que o programa já desenhava a tracejado) | 0,70 m |
| Largura da frente | sanita e bidé | 0,80 m centrados na louça; lavatório e lava-mãos: a largura da própria louça |
| Folga lateral da sanita e do bidé | livre de cada lado (o eixo a 0,40 m de uma parede ou de outra louça) | 0,21 m |
| Sanita — bidé | entre as duas louças, lado a lado, costas alinhadas | 0,25 m |
| Entrada da banheira | parte do comprimento que tem de estar livre à frente (numa ponta ou a meio) | 0,90 m (× 0,70 m) |
| Entrada da base de duche | pela frente ou por um dos lados | 0,80 × 0,70 m |
| Instalação de serviço | área abaixo da qual só leva sanita e lavatório (quando o nome não diz) | 2,5 m² |
| Lava-mãos (louça nova) | medidas; caudal de água e descarga para as redes | 0,45 × 0,32 × 0,85 m; os de um lavatório (0,10 l/s; 30 l/min, ramal de 40 mm) |
| Ordem do programa | o que se deixa de fora primeiro quando não cabe tudo | casa de banho: bidé (opcional), lavatório, sanita, banho; a banheira dá lugar à base de duche antes de se desistir de uma louça |
| Preferências de lugar | banho: ao canto, longe da porta; sanita: fora da vista da porta, na parede das outras louças; lavatório: na parede das outras louças, perto da porta, fora da parede da janela; bidé opcional |

Cozinhas (0.680):

| Valor | O que é | Proposta |
|---|---|---|
| Frente da bancada | livre à frente dos móveis inferiores, do frigorífico e da máquina de lavar loiça | 0,90 m |
| Bancada de preparação | entre o lava-loiça (ou a máquina) e a placa | 0,60 m; 0,30 m no mínimo, quando não cabe mais |
| Depois da placa | móvel entre a placa e o fim da bancada ou a parede | 0,30 m (dispensado em último caso) |
| Placa junto ao canto de um L | do móvel de canto até à placa | 0,30 m pelo menos |
| Comprimento de uma bancada em linha | o máximo que o programa faz | 4,80 m |
| Perna de cozedura de um L | móveis depois da placa, no máximo | 1,80 m |
| Parede mínima | troço livre seguido para haver bancada (lava-loiça + bancada + placa) | 1,70 m |
| Triângulo de trabalho | soma das distâncias entre os meios das frentes do lava-loiça, da placa e do frigorífico, no seu melhor | entre 3,60 e 6,60 m |
| Móveis superiores | do chão à base e ao topo; fundo | 1,45 m e 2,17 m; 0,35 m (os do programa) |
| Módulos | larguras dos móveis | 30, 40, 45, 50, 60, 80, 90, 100 e 120 cm (as do programa) |
| Mesa na cozinha | área a partir da qual a cozinha recebe mesa (1,20 × 0,80 m, 4 cadeiras), se couber | 12 m² |
| Mérito de uma bancada | pesos | lava-loiça debaixo da janela 0,25; triângulo 0,25; comprimento (até 3,60 m) 0,20; frigorífico mais perto da porta que a placa 0,15; 1,20 m livres à frente do lava-loiça 0,15 |
| O que sai primeiro quando não cabe | por ordem | máquina de lavar loiça; frigorífico para outra parede; preparação para 0,30 m; móvel depois da placa |

Por confirmar com o dono: se estes espaços são os que usa; nas cozinhas, os 0,90 m à frente da bancada (com 1,00 ou
1,10 m as cozinhas estreitas deixam de ter bancada), o triângulo de trabalho, se a máquina de lavar loiça deve ser
sempre posta, a altura dos móveis superiores e a área a partir da qual a cozinha recebe mesa; se o perfil «Cadeira de rodas» deve seguir os valores
das normas de acessibilidade em vigor (hoje são valores correntes, **não verificados contra a norma** — o programa
não declara conformidade); a área a partir da qual um quarto é de casal; e, nas salas, as distâncias ao móvel de
TV e a área a partir da qual a sala de estar recebe a mesa de jantar; nas instalações sanitárias, os 0,70 m à frente
das louças (com 0,60 m a banheira já cabe na casa de banho de 1,70 × 2,10 m), se o bidé deve ser pedido ou
opcional, e os valores do lava-mãos para as redes.

## 18. AutoFinishing — perfis de acabamento (`arqbim/core/finish/profiles.py`, `PROFILES`)

**Não são valores de nenhum regulamento**: são predefinições do programa (0.684) para os acabamentos automáticos.
Configuráveis em cada execução (campos «Paredes», «Altura do revestimento», «Revestir por trás dos móveis») e
guardadas no compartimento. O programa nunca as apresenta como exigência legal nem como garantia de desempenho.

| Valor | O que é | Proposta |
|---|---|---|
| Altura do azulejo na instalação sanitária | paredes revestidas até esta altura, pintura por cima | 2,10 m |
| Zona de duche / banheira | paredes onde encostam, do pavimento ao teto, na largura da peça | até ao teto |
| Zona do lavatório (modo «só zonas húmidas») | atrás do lavatório e do lava-mãos | até 1,20 m, 0,15 m para cada lado |
| Salpicos da bancada da cozinha | do tampo até à base dos móveis superiores; sem móvel por cima | 0,60 m acima do tampo |
| Por trás dos móveis encastrados e do frigorífico | revestir ou não | não (opção) |
| Rodapé | onde a parede não é revestida desde o chão; interrompido em vãos e móveis | rodapé cerâmico 8 cm |
| Acabamentos de origem | instalação sanitária: porcelânico 60 × 60, azulejo 30 × 60, pintura branca; cozinha: porcelânico 60 × 60, pintura branca, azulejo de metro 10 × 20, rodapé cerâmico | — |
| Cola e betume | estimativa genérica por m² e por mm de espessura (desde a 0.570), não o rendimento de um produto | 1,4 kg/m²/mm |
| Tinta | sem rendimento no material | indeterminada |
| Perfil geral (0.685) | funções correntes e não indicadas: pavimento, rodapé, paredes e teto | porcelânico 60 × 60, rodapé cerâmico 8 cm, reboco pintado 2 cm (só a pintura onde a parede ou a laje já tem reboco ou gesso) |
| Funções sem perfil (0.685) | não acabadas, ditas | lavandaria, garagem, técnica, lixo, saúde, laboratório, alimentar, segurança, exterior |
| Perfis do arquiteto (0.686) | onde ficam e a quem valem | na pasta da suite, para todos os projetos; o perfil do arquiteto vence o do programa com a mesma chave ou função (decisão A18) |
| Impermeabilização da instalação sanitária (0.689) | debaixo do pavimento e das paredes da zona de duche / banheira; as outras paredes revestidas sem ela; especificação, não garantia (decisão A19) | tela impermeabilizante 2 mm |
| Teto falso (0.697) | altura do teto acabado quando o perfil pede um sistema e não diz a altura; espessuras dos sistemas (as do «Teto» do programa); nenhum perfil do programa tem teto falso de origem | 2,50 m; gesso cartonado 12,5 mm, placa modular 15 mm (60 × 60, junta 6 mm) |
| Otimização da paginação (0.698) | prioridade de origem; tolerância de alinhamento; «tira» na composição visual; equipamento «encostado» a uma parede | continuidade (como antes); 1 mm; menos de um terço da peça; a menos de 0,80 m da face |
| Modo conceptual (0.700) | acabamento da parede de destaque quando só se escolhe o lado; quanto uma parede pode rodar e ainda ser «a que olha a» esse lado; quando as áreas do modelo se dizem longe da estimativa (regra de apresentação, não tolerância de nenhuma norma) | papel de parede; 30°; mais de 10 % no pavimento ou nas paredes |

## 19. AutoStructure — estratégia e traçado (`arqbim/core/autostructure/strategy.py`, `layout.py`, `building.py`)

Valores de partida do programa para **propor** um traçado; nenhum é de regulamento nem substitui o cálculo.

| Valor | Para quê | Agora |
|---|---|---|
| Vão máximo por objetivo | distância máxima entre apoios e vão menor de um painel de laje | robustez 4,0 m; menor custo 4,5 m; custo-benefício 5,0 m; grandes vãos 7,0 m; desempenho 4,5 m; flexibilidade 6,0 m; sustentabilidade 5,0 m |
| Vão máximo por contexto | limite ao vão do objetivo (não é coeficiente de segurança) | controlo limitado 4,0 m; convencional 5,5 m; fiscalização rigorosa e industrializada: sem limite próprio |
| Vão escrito à mão | limites aceites | 2 a 12 m |
| Peso de um pilar solto num compartimento de baixo | quanto conta contra um sítio, face a um pilar novo (1,0 num encontro; 1,3 ao longo da parede) | 0,8 a 1,5 conforme o objetivo |
| Secções de origem | com que o traçado é desenhado | pilar 20×50, viga 20×50 |
| Distância mínima entre pilares de uma linha | abaixo disto não se acrescenta um pilar | o maior de 1,0 m e 25 % do vão |
| Folga a portas e janelas | da face do pilar ao limite do vão | 10 cm |
| Funções livres de pilares soltos | onde um pilar do piso de cima não desce | circulação, entrada, escada, garagem |
| Paredes não lidas | abaixo desta altura (muretes, guardas) | 1,50 m |
| Pilares «muito juntos» | dito como nota | menos de 80 cm entre centros |
| Continuidade vertical | alinhado / desalinhado / sem apoio | até 5 cm; até 60 cm; mais |
| Viga de transição (0.692) | comprimento máximo proposto; o que conta um pilar novo na escolha do caminho | 12 m; 1 m por pilar |
| Pilar em cima de uma viga (0.692) | do centro do pilar à face da viga, para se dizer que assenta nela | até 10 cm |
| Laje gerada (0.693) | tipo de origem; até onde vai | laje de 15 cm (a espessura do tipo, não dimensionada); face de fora das vigas das fachadas |
| Laje do arquiteto que conta como a do piso (0.693) | diferença de nível; parte da área coberta | o nível do piso dentro do corpo da laje, ±10 cm; mais de metade |
| Balanço avisado (0.693) | área do piso de cima fora da laje de baixo | mais de 0,5 m² |
| Laje que uma escada abre (0.694) | do topo da escada ao nível da laje; do pé da escada à laje | até 5 cm; pelo menos 50 cm |
| Abertura da escada (0.694) | o que se abre; folga de cada lado de uma escada metálica; intervalo entre peças fechado numa só abertura | a planta dos lanços até ao último espelho (pé-direito não medido); 10 cm; até 16 cm |
| Viga na abertura avisada (0.694) | comprimento de viga dentro da abertura (5 cm para dentro do bordo) | mais de 20 cm |

## 20. AutoDetails e AutoSpecification — encontros e profundidade dos pormenores (`arqbim/core/techdoc/junctions.py`, `requirements.py`)

Valores de partida do programa para **propor** a lista de pormenores; nenhum é de regulamento.

| Valor | Para quê | Agora |
|---|---|---|
| Ponta de parede sobre outra | distância ao eixo da outra para contar como encontro | meia espessura da outra + 5 cm |
| Níveis iguais | uma parede assenta numa laje | ±2 cm |
| Platibanda | quanto uma parede sobe acima da face de cima de uma cobertura plana | mais de 20 cm |
| Beirado / bordo | do topo da parede à face de baixo da cobertura | menos de 60 cm |
| Parede exterior | pontos em cada face, a meia espessura + 5 cm, fora do que está fechado no piso | 3 de 5 |
| Funções húmidas | compartimentos que pedem pormenor de zona húmida | instalação sanitária, tratamento de roupa, cozinha, sala-cozinha |
| Profundidade por fase | até que criticidade (1 críticos — 3 todos) | estudo prévio 0 (só composições); anteprojeto e licenciamento 1; execução, fabrico e manutenção 3 |
| Perfil económico | menos um nível de profundidade | mínimo 1 |
| Escala de um pormenor | a do pormenor-modelo | a mais larga da lista nas fases iniciais, a mais fina na execução |
| Contradição de espessura | diferença aceite entre o texto e a parede | 0,5 cm |
| Versões guardadas | histórico de cada documento | 20 |

## 21. AutoMEP — traçado das redes de água e esgotos (`arqbim/core/mep/plumbing.py`, `entries.py`, `routes.py`)

Valores de partida do programa para **propor** o traçado; nenhum é de regulamento nem de cálculo.

| Valor | Para quê | Agora |
|---|---|---|
| Altura da água fria e da quente | tubos principais, do piso ao eixo (e pelo menos 45 cm abaixo do piso de cima) | 2,40 m e 2,50 m |
| Afastamento da parede | eixo da água fria, da quente, e da prumada de esgoto às duas paredes do canto | 10 cm, 16 cm, 15 cm |
| Prumada partilhada | até onde fica do compartimento; até onde fica da sanita | 60 cm; 6 m |
| Prumada nova | quanto tem de aproximar para valer a pena | 2 m |
| Vão que pára um ramal de esgoto | peitoril acima do piso | menos de 60 cm (portas e janelas até ao chão) |
| Topo da prumada | acima do último piso, sem cobertura no modelo (com ela, §25) | 50 cm |
| Pé da prumada | abaixo do piso mais baixo, no ponto mais alto da rede enterrada | 60 cm |
| Curva dupla dos esgotos (0.737) | a partir de que ângulo; raio de cada curva; troço direito entre as duas | 60°; 1 diâmetro; 1,5 diâmetros |
| Curva dupla apertada (0.737) | sem espaço: o menor raio; o menor troço | 0,52 diâmetros; 2 cm |
| Curva de esgoto que é dita (0.737) | uma curva só, a partir de que ângulo | 70° |
| Pendente dos coletores | todos os troços | 2 % |
| Entrada da água | altura acima do piso térreo; saída do tubo para fora da parede | 60 cm; 50 cm |
| Saída dos esgotos | para fora da parede (com lote desenhado, §25) | 1 m |
| Diâmetros antes de dimensionar | água; prumadas e coletores | 25 mm; 100 mm |
| Preços do trajecto | curva; cruzamento à mesma altura; por metro em cada zona | 1 m; 6 m; tabela em `ARQSYNTH_AUTOMEP.md` §7-A |
| De onde um tubo sai (0.747; 0.749) | afastado da ligação de uma louça da mesma água e da ponta do tubo; da descida da água quente; quanto custa não se afastar | 16,5 cm; 5 cm; 20 m |
| Tubo que segue a direito (0.748) | quanto passa de uma coluna que sobe da ponta dele; até onde a entrada da água é acertada com a linha do primeiro tubo | 20 cm; 12 cm |
| Ramais de água de uma louça (0.749) | quanto se podem afastar da entrada; espaço livre entre dois tubos; o mínimo quando não há tanto | 40 cm; 4 cm; 1,2 cm |
| Lugar de um tubo vertical (0.749) | das torneiras de uma louça; além da ponta do tubo do compartimento | 9 cm; 40 cm |
| Tubo de um compartimento junto ao canto (0.749) | distância à parede do canto | 7 cm |
| Esgoto que entra mais abaixo na prumada (0.728; 0.749) | quando à altura certa já entra outro | até 80 cm |
| Tentativas (0.749) | traçados ensaiados quando há um cruzamento; lugares para a entrada da água; distância entre eles | 10; 6; 30 cm |

## 22. AutoMEP — pré-dimensionamento (`arqbim/model/water_calc.py`, `arqbim/core/mep/context.py`)

Os valores do cálculo são os de cima (águas, esgotos, água quente, pluviais). Estes são regras do programa:

| Valor | Para quê | Agora |
|---|---|---|
| Crescer pela pressão | quantas medidas um tubo de água pode subir acima da que a velocidade pede | 2 |
| Folga para não mudar | tubo a mais que se aceita para deixar os diâmetros que já servem | 2 % |
| Intensidade da chuva que se pode indicar | limites do campo | 10 a 1000 mm/h |
| Velocidade da água com «Elevado desempenho» (0.729) | diâmetros mais folgados; o limite da regra continua 2,0 m/s | 1,5 m/s |
| O que vale cada coisa para cada prioridade (0.729) | escolher entre traçados (`arqbim/core/mep/options.py`) | tabela em `ARQSYNTH_AUTOMEP.md` §7-F |

## 23. AutoMEP — eletricidade e iluminação (`arqbim/core/mep/electrical.py`)

Regras de concepção do programa, todas a confirmar pelo dono e pelo técnico responsável. As potências por ponto, o número de
pontos por circuito, os disjuntores, as secções e o limite da queda de tensão são os que o programa já usava
(`arqbim/ifc/circuits.py`).

| Valor | Para quê | Agora |
|---|---|---|
| Altura das tomadas | geral · ao lado da cama · secretária · televisão · bancada e lavatório | 0,30 · 0,70 · 0,90 · 0,60 · 1,10 m |
| Altura do interruptor · do quadro | meio do aparelho | 1,10 m · 1,50 m |
| Distância à banheira e ao duche | nem tomada nem interruptor mais perto do que isto | 0,60 m |
| Distância ao lava-loiça · à placa | tomadas de bancada | 0,60 m · 0,30 m |
| Bancada livre por tomada | uma tomada por cada | 1,20 m |
| Ponto da parede mais longe de uma tomada | «Habitual» · «Mais tomadas» · «Só móveis e portas» | 4,0 m · 2,5 m · sem regra |
| Distância ao aro da porta · ao canto | interruptores e tomadas | 0,15 m · 0,12 m |
| Interruptor mais longe da porta | dobrando o canto, se for preciso | 1,20 m |
| Dois comutadores | quando há outra porta a esta distância ou mais | 3,0 m |
| Distância entre luzes, sem fluxo indicado | painel · foco | 3,0 m · 3,6 m |
| Iluminância pretendida | circulação e entrada 100 · escada 150 · sala, quarto e outros conforme `LUX` | lux |
| Fluxo que chega ao plano de trabalho | método do fluxo, simplificado | 0,50 |
| Fluxo que fica com o tempo e a sujidade | idem | 0,80 |
| Circuito próprio | aparelho com esta potência ou mais, e o que aquece água | 1500 W |
| Ambiente sem pontos | exterior, recreio, e áreas menores do que | 1,0 m² |

O comprimento previsto de um circuito, sem tubos desenhados, vai de ponto em ponto pelo mais próximo: sobe a 2,75 m do piso,
segue as direcções do edifício e desce. É sempre igual ou maior do que a direito.

## 24. AutoMEP — reservatórios e bombas (`arqbim/core/mep/storage.py`, `pumping.py`, `supply.py`)

Regras de concepção do programa, a confirmar pelo dono e pelo técnico responsável. Nenhuma é de regulamento: o DR 23/95 não dá volume
para um reservatório predial (art. 108.º), e o de Cabo Verde não é conhecido.

| Valor | Para quê | Agora |
|---|---|---|
| Água por pessoa e dia, sem outra indicação | volume do reservatório (DR 23/95, art. 13.º: 80 a 175 l para redes públicas) | 125 l |
| Tempo para encher | caudal do tubo que enche | 8 h pela rede · 2 h por uma bomba |
| Volume mais pequeno · maior | abaixo ou acima, não se propõe | 200 l · 200 000 l |
| Dois compartimentos | a partir de | 3000 l |
| Reservatório de cima, quando há dois | no máximo | 1 dia de consumo, e nunca mais de metade |
| Altura de água | enterrado · no exterior · dentro · na cobertura | 1,80 · 1,50 · 1,30 · 1,00 m |
| Paredes, fundo e tampa | enterrado · os outros | 20 cm · 6 cm |
| Água que fica no fundo · folga por cima | não sai, para o que assenta · ar, descarga e entrada | 14 cm · 20 cm |
| Afastamento da parede | reservatório e bomba | 40 cm; enterrado, tanto quanto desce |
| Livre à frente · a uma porta ou janela · à beira da cobertura | usar e limpar · abrir · trabalhar em segurança | 60 cm · 90 cm · 60 cm |
| Tubos no exterior | abaixo do terreno | 40 cm |
| Folga do NPSH | aspiração da bomba, além do que a curva pede | 0,50 m |
| Pressão do ar · vapor da água | NPSH disponível (nível do mar, 20 °C) | 10,33 m · 0,24 m |
| Potência da bomba, sem outra indicação | circuito eléctrico | 1000 W |

## 25. AutoMEP — ventilação, caixas de visita e saída dos esgotos (`arqbim/core/mep/sewer.py`, `vents.py`)

Os primeiros são do regulamento português (DR 23/95); fora de Portugal são pontos de partida. Os outros são regras do programa, a
confirmar pelo dono e pelo técnico responsável.

| Valor | Para quê | Agora |
|---|---|---|
| Topo da prumada (art. 233.º) | acima da cobertura · do terraço · da verga de portas e janelas a menos de 4 m | 0,50 · 2,00 · 1,00 m |
| Distância entre caixas (art. 246.º) | no máximo | 15 m |
| Lado da caixa (art. 158.º e 261.º) | menos de 1 m de profundidade · de 1 a 2,5 m · mais | 0,8 × a profundidade · 1,00 m · 1,25 m |
| Do pé da prumada à primeira caixa (art. 236.º) | no máximo; além disso, caixa mais perto ou ventilação | 10 diâmetros |
| Ramal de ligação (art. 146.º a 152.º) | diâmetro mínimo | 125 mm |
| Coluna de ventilação (art. 231.º, Anexo XXI) | pedida acima de altura **e** caudal · diâmetro | 35 m e 700 l/min · 0,3901 × altura^0,187 × diâmetro |
| Distância do sifão à ventilação (Anexo XVI) | ramal de uma louça que pode correr cheio | 1,5 a 3,2 m, lidos no gráfico |
| Troço vertical de um ramal (art. 217.º) | mais do que isto conta como prumada | 2,00 m |
| Bocas de limpeza (art. 235.º) | no pé, no ramal mais alto e, no máximo, de tantos em tantos pisos | 3 |
| Cobertura plana | pendente até à qual conta como terraço | 6 % |
| Tubo enterrado | eixo abaixo do terreno, no mínimo | 40 cm |
| Última caixa | ao limite do lote · à parede, sem lote · mais longe, se ajudar as caixas | 90 cm · 1,00 m · mais 60 cm |
| Espaço para uma caixa entre a parede e o limite do lote | menos do que isto, não cabe | 1,50 m |
| Ramal de ligação desenhado, sem lote | comprimento | 1,00 m |
| Caixa mais pequena | lado interior | 40 cm |
| Fundo da caixa · folga à volta das curvas | abaixo do eixo do tubo · de cada lado | 10 cm · 15 cm |
| Paredes da caixa | menos de 1 m de profundidade · mais | 10 cm · 15 cm |
| Duas caixas numa só | centros a menos de · paredes a menos de | 80 cm · 20 cm |
| Escolha do traçado | cada caixa · cada metro acima de 1,25 m de lado, e cada caixa sem lugar | 2 m · 12 m de tubo |
| Afastamento ao poço de um elevador | tubos enterrados | 30 cm |

## 26. AutoMEP — desenhos das redes (`arqbim/core/mep/drawn.py`, `arqbim/model/mep_drawings.py`)

As linhas e as letras partem dos anexos II e XIII do DR 23/95; o resto são regras do programa. Mudam-se em «Aspeto das redes no papel» as que
têm asterisco.

| Valor | Para quê | Agora |
|---|---|---|
| Espessura da linha* | até Ø16 · Ø25 · Ø50 · Ø75 · Ø110 · mais | 0,25 · 0,35 · 0,45 · 0,60 · 0,80 · 1,00 mm |
| Linhas finas · grossas* | sobre as habituais | × 0,7 · × 1,4 |
| Letras | diâmetros e aparelhos · prumadas, caixas e circuitos | 2,2 · 2,4 mm |
| Letras das prumadas* | água fria · água quente · residuais · ventilação · pluviais | AF · AQ · D · V · P |
| Tipo de linha* | água fria, residuais · água quente, pluviais · ventilação | contínua · traço e ponto · tracejada |
| A mesma prumada | tubos a prumo a menos de, em planta | 3 cm |
| Prumada com nome | comprimento mínimo, se não atravessar um piso | 1,80 m |
| O mesmo diâmetro escrito outra vez | distância mínima no papel, em troços seguidos | 45 mm |
| Escala | a primeira que couber | 1:100 · 1:200 · 1:500 |
| Largura do esquema vertical | mais do que isto, as redes continuam por baixo | 360 mm |

## 27. AutoMEP — telecomunicações (`arqbim/core/mep/telecom.py`, `arqbim/model/mep_telecom.py`)

Tudo regras do programa: nenhum regulamento de telecomunicações está carregado.

| Valor | Para quê | Agora |
|---|---|---|
| Tomada de dados | ao centro da tomada eléctrica com que vai | 20 cm |
| Tomada de televisão | à tomada de dados | 40 cm |
| Afastamento entre caixas | telecomunicações a eléctricas · bastidor a quadro | 5 cm · 30 cm |
| Tomada eléctrica do bastidor | no máximo | 1,50 m |
| Cabo de cobre | do bastidor à tomada, no máximo | 90 m |
| Pontos num bastidor | acima disto, o tamanho dele é para decidir | 24 |
| Alturas do eixo | bastidor · intercomunicador · botoneira | 1,50 · 1,40 · 1,40 m |
| Ponto Wi-Fi | a uma luz · mais longe, para ficar num corredor ou numa sala | 60 cm · 3 m |
| Tubos | diâmetro · altura sobre o piso · entre bastidores | 20 mm · 2,60 m · 2,50 m |

## 28. AutoMEP — climatização (`arqbim/core/mep/loads.py`, `sky.py`, `hvac.py`)

As fórmulas são as correntes da física dos edifícios; os valores abaixo são do programa. Nenhum regulamento de climatização está carregado.

| Valor | Para quê | Agora |
|---|---|---|
| Temperatura interior | verão · inverno | 25 °C · 20 °C |
| Humidade interior | verão | 50 % |
| Absorção do sol α · troca exterior he | paredes e coberturas de cor média | 0,60 · 25 W/m²K |
| Redução b | espaço não aquecido · terreno, no inverno | 0,60 · 0,45 |
| Reflexão do terreno | luz que volta do chão | 20 % |
| Pessoa sentada | sensível · latente | 70 W · 50 W |
| Quarto | luz · aparelhos | 5 · 3 W/m² |
| Sala | luz · aparelhos | 6 · 5 W/m² |
| Escritório | m² por pessoa · luz · aparelhos · ar novo | 10 · 8 · 12 W/m² · 30 m³/h |
| Outros usos | reuniões, atendimento, sala de aula, loja, biblioteca | tabela `USES` |
| Ar novo na habitação | renovações por hora | 0,6 |
| Classes das unidades | kW de frio | 2,0 · 2,5 · 3,5 · 5,0 · 7,1 |
| Tubos de refrigerante | no máximo | 15 m |
| Unidade exterior | à parede · livre à frente · a portas e janelas · ao bordo da cobertura | 10 · 60 · 60 · 80 cm |
| Peso dito ao engenheiro | por unidade exterior | 25 a 60 kg |
| Extração | renovações por hora · mínimo | 4 · 45 m³/h |

## 29. AutoMEP — energia solar (`arqbim/core/mep/panels.py`, `sky.py`)

As fórmulas são as correntes da energia solar; os valores abaixo são do programa. Nenhum regulamento de produção de energia está carregado.

| Valor | Para quê | Agora |
|---|---|---|
| Parte da potência que chega ao quadro | painéis | 75 % |
| Rendimento do colector | média do ano | 40 % |
| Parte da água quente pedida aos colectores | no ano | 70 % |
| Reflexão do terreno | luz que volta do chão | 20 % |
| Tamanho | painel · colector | 1,13 × 1,76 m · 1,10 × 2,00 m |
| Ao bordo | água inclinada · cobertura plana | 30 · 80 cm |
| Ao que está na cobertura | chaminés, clarabóias, guardas | 30 cm |
| Passagem entre filas | cobertura plana, no mínimo | 50 cm |
| Inclinações possíveis | cobertura plana | 10° a 35° |
| Sombra entre filas | nenhuma, no dia mais curto | das 10 às 14 h |
| Sombra que se aceita num lugar | sol directo do ano | até 20 % |
| Plano que dá pouco | face ao melhor do local | menos de 80 % |
| Peso dito ao engenheiro | por m² de painel, sem lastro | 12 a 20 kg |
| Limpidez do ar possível | para recusar um valor de sol impossível | 0,25 a 0,80 |
| Inversor · bateria | a parede que ocupam | 45 × 55 cm · 65 × 75 cm |

## 30. AutoMEP — gás (`arqbim/core/mep/gas.py`)

As fórmulas são as de Renouard, tal como as dá Luís Mesquita (*Redes de Gás*, cap. 5, Instituto Politécnico de Bragança, 2005). Os limites e as distâncias são da
prática portuguesa. **Nenhum regulamento de gás está carregado**, nem o português nem o de Cabo Verde: confirmar com técnico habilitado.

| Valor | Para quê | Agora |
|---|---|---|
| Poder calorífico inferior | natural · propano · butano | 10 · 24,5 · 32 kWh/m³ |
| Densidade em relação ao ar | natural · propano · butano | 0,65 · 1,55 · 2,00 |
| Densidade corrigida das fórmulas | natural · propano · butano | 0,62 · 1,16 · 1,44 |
| Baixa · média pressão | que fórmula e que limites | abaixo de 50 mbar · daí para cima |
| Perda máxima até um aparelho | baixa · média pressão | 1,5 · 30 mbar |
| Velocidade máxima | baixa · média pressão | 10 · 15 m/s |
| Curvas e tês | comprimento a mais | 20 % |
| Simultaneidade | todos os aparelhos ao mesmo tempo | não se aplica |
| Potência mínima de um esquentador | litros por minuto · 25 °C de aumento | 1,74 kW por l/min |
| Tubo de cobre (por fora / por dentro) | diâmetros | 15/13, 18/16, 22/20, 28/25, 35/32, 42/39, 54/50 mm |
| Garrafas e caixa a portas e janelas | no mínimo | 1,00 m |
| Torneira | altura · distância ao aparelho | 1,00 a 1,40 m (posta a 1,20) · até 80 cm |
| Tubos | altura · à parede | 2,30 m (2,22 dentro do fogo) · 4 cm |
| Contador | altura da base · distância à porta do fogo | 1,20 m · até 2,50 m |
| Base da caixa de corte | acima do chão | 60 cm |
| Abertura de ventilação | dita, não verificada | 100 cm² |
| Piso enterrado | abaixo da rua | 50 cm |

## 31. AutoCoordination — o que conta como desatualizado (`arqbim/model/dims_now.py`, `arqbim/model/coordination.py`)

| Valor | Para quê | Agora |
|---|---|---|
| Diferença entre duas medidas | uma cota automática ainda mostra o modelo | 2 mm |
| Linhas de um tipo ditas uma a uma | o resto fica numa linha só | 12 |
| Casos de mobiliário ditos por compartimento | o resto é contado | 3 |
| Tempo sem mexer no rato nem no teclado | o painel «Coordenação» começa a verificar sozinho (A166) | 1 s |
| Tempo de leitura de um módulo | até aqui é lido sozinho; acima, espera por um clique (A166) | 0,4 s |
| Diferença de área de um compartimento | o ensaio diz que a área mudou | 0,005 m² |
| Parede encostada ao contorno de um compartimento | conta como parede dele | até 3 cm, em 10 cm de comprimento ou mais |
| Tomada, interruptor ou louça junto de uma parede | conta como estando nela | até 10 cm |
| Elementos de que se pode perguntar ao mesmo tempo | «O que depende disto» | 12 |

## 32. AutoMEP — peças das redes (`arqbim/core/mep/pieces.py`, `arqbim/model/mep_pieces.py`)

As medidas são de desenho: próximas das correntes, sem marca nem catálogo. Os lugares são prática corrente. Os artigos do regulamento português (DR 23/95, instalação de válvulas nas redes
de água e bocas de limpeza nos tubos de queda) foram citados de memória: confirmar o texto, e o que se aplica em Cabo Verde. *d* é o diâmetro exterior do tubo.

| Valor | Para quê | Agora |
|---|---|---|
| Quanto a união cobre o tubo | anel ou colada · prensada · soldada · roscada · conduta redonda | 14 mm + 0,32 d · 12 mm + 0,65 d · 1 mm + 0,65 d · 5 mm + 0,50 d · 50 mm |
| Flange de conduta retangular | largura · espessura de cada lado | 30 · 10 mm |
| Comprimento de um registo | ao longo do tubo | 40 mm + 1,8 d |
| Comprimento de uma válvula de retenção ou de segurança | ao longo do tubo | 36 mm + 1,7 d |
| Comprimento de um contador | ao longo do tubo | 160 mm + d |
| Comprimento de uma boca de limpeza | ao longo do tubo | 60 mm + 1,6 d |
| Altura dos registos | à mão · ao alcance | 0,30 a 1,80 m · 0,10 a 2,10 m |
| Altura da boca de limpeza | acima do chão | 0,60 m |
| Bocas de limpeza numa prumada | primeiro piso, último e de tantos em tantos | 3 pisos |
| Entre duas peças no mesmo tubo | folga | 12 mm |

## 33. AutoMEP — águas pluviais (`arqbim/core/mep/rain.py`, `arqbim/model/mep_rain.py`, `arqbim/model/mep_rain_places.py`)

Os valores com artigo foram lidos no DR 23/95 (<https://files.dre.pt/1s/1995/08/194b00/52845319.pdf>): falta confirmar o que se aplica em Cabo Verde. Os outros são prática corrente ou regras do programa. As
curvas da chuva e as fórmulas da caleira e do tubo estão no quadro «Águas pluviais (0.631)».

| Valor | Para quê | Agora | Fonte |
|---|---|---|---|
| Altura da água na caleira | da altura dela, no máximo | 0,7 | DR 23/95, art. 227.º |
| Diâmetro mínimo de um tubo de queda | — | 50 mm (o programa usa 75 ou mais) | art. 232.º |
| Desvio de um tubo de queda | acima disso, conta como colector | 10 diâmetros | art. 233.º |
| Entrada no tubo | α (aresta viva) · β | 0,453 · 0,350 | Anexo XIX |
| Secções das caleiras novas | largura × altura; meia-cana: só a largura | 15 × 10 · 20 × 12,5 · 25 × 15 · 30 × 20 cm | programa |
| Tubos | diâmetros exteriores; por dentro, 0,92 | 75 · 90 · 110 · 125 · 160 mm | programa |
| Água a correr até ao tubo | na caleira · numa cobertura plana | 12 m · 12 m | corrente |
| Água sobre o ralo | cobertura plana | 35 mm | corrente |
| Ralos no mínimo | com platibanda, a partir de | 2 · 25 m² | corrente |
| Pendente do tubo do ralo até à fachada | — | 2 % (o regulamento pede 0,5 % ou mais, art. 214.º) | programa |
| Cobertura plana | pendente abaixo de | 2 % | programa |
| Beiral que recebe caleira | comprimento, desnível | 0,50 m ou mais · até 2 % | programa |
| Tubo à parede | folga | 3 cm | programa |
| Tubo aos vãos | ao lado · em frente · à volta, em paredes curvas | 12 · 45 · 30 cm | programa |
| Junto a uma esquina | até | 35 cm | programa |
| Beiral saliente | o tubo ainda recua até à parede | 2,50 m | programa |
| Ralo | à borda · à platibanda · no máximo para dentro | 25 · 18 · 120 cm | programa |
| Ralo do arquitecto | distância à borda até à qual é ligado | 3 m | programa |
| Tubo que acaba no ar | altura sobre o chão | 0,30 m | programa |

## 34. AutoMEP — destino das águas pluviais (`arqbim/core/mep/rain_out.py`, `arqbim/model/mep_rain_out.py`)

Os valores com artigo foram lidos no DR 23/95 (<https://files.dre.pt/1s/1995/08/194b00/52845319.pdf>): falta confirmar o que se aplica em Cabo Verde.

| Valor | Para quê | Agora | Fonte |
|---|---|---|---|
| Queda dos colectores | usada · aceite | 1 % · 0,5 a 4 % | DR 23/95, art. 246.º |
| Diâmetro mínimo | colector · tubo até à rede pública | 110 mm (o regulamento pede 100) · 125 mm | arts. 247.º e 146.º |
| Diâmetros | exteriores | 110 · 125 · 160 · 200 mm | programa |
| Rugosidade | Manning–Strickler, plástico | K = 120 | Anexo do DR 23/95 |
| Distância entre caixas | no máximo | 15 m | art. 249.º |
| Terra sobre o eixo | em geral · para a valeta | 0,50 m · 0,20 m | corrente |
| Distância às paredes | colector · última caixa sem lote · última caixa com a água no terreno | 0,90 m · 2 m · 3 m | corrente |
| Folga a outro tubo enterrado | ao cruzar | 10 cm | corrente |
| Colectores lado a lado | entre eixos | 30 cm | corrente |
| Tubo de queda por cima de uma sapata | desvio · altura da curva · folga à sapata | 15 a 60 cm · 20 cm acima do chão · 5 cm | corrente |
| Tubo de queda dentro do chão | antes da redução | 6 cm | programa |

## 35. AutoMEP — água da chuva guardada (`arqbim/core/mep/reuse.py`, `reuse_lay.py`, `arqbim/model/mep_reuse.py`)

ADAPTIS-01: <https://www.adaptis.uc.pt/uploads/article_document/file/11/ESPEC__T_CNICA_ADAPTIS-01.pdf>. Falta confirmar o que se aplica em Cabo Verde, onde a chuva cai em poucos meses.

| Valor | Para quê | Agora | Fonte |
|---|---|---|---|
| Rega | jardim · relvado | 3 · 6 l/m² por dia de verão | ADAPTIS-01 (1,5 a 5 · 5 a 7): o meio é do programa |
| Lavagem de pavimentos | cada vez · de quanto em quanto | 5 l/m² · 7 dias | ADAPTIS-01 · programa |
| Dias sem chuva | se ninguém disser · aviso | 30 · mais de 90 | ADAPTIS-01 |
| O que a cobertura dá | escoamento · filtro | 0,8 · 0,9 | ADAPTIS-01 |
| Volume total | sobre o útil | 1,2 | ADAPTIS-01 |
| Volume | mínimo · máximo · dois compartimentos | 1 · 100 · a partir de 20 m³ | programa |
| Torneira | caudal · pressão · altura | 0,45 l/s · 150 kPa · 0,60 m | DR 23/95, anexo IV e art. 87.º · programa |
| Mangueira | alcance | 20 m | programa |
| Reservatório | à casa · ao limite do lote · ao que está enterrado | 1,50 · 0,50 · 0,30 m | corrente |
| Tubos das torneiras | profundidade · sob a água potável | 0,30 m · 10 cm livres | corrente |
| Rendimento da bomba | para a ordem da potência | 0,40 | programa |

## 36. AutoMEP — medições e orçamento das redes (`arqbim/core/mep/budget.py`)

São valores correntes de obra, sem norma por trás. Só mexem nas quantidades estimadas; as medidas no modelo não dependem deles. Os preços não estão aqui: o programa não traz nenhum.

| Valor | Para quê | Agora | Fonte |
|---|---|---|---|
| Abraçadeiras de água e gás | até Ø25 · até Ø50 · acima | 1 · 1,5 · 2 m | corrente |
| Abraçadeiras de esgoto e pluvial | horizontal · mínimo · vertical | 10 diâmetros · 0,50 m · 2 m | corrente |
| Suportes de conduta | distância | 2 m | corrente |
| Vala | de cada lado do tubo · areia por baixo e por cima | 0,20 m · 0,10 m | corrente |
| Escavação de caixas e reservatórios | livre à volta | 0,30 m | corrente |
| Condutores por circuito | fase, neutro e terra | 3 | corrente |
| Percentagens | desperdício · imprevistos · IVA, no máximo | 50 · 100 · 100 %; começam a zero | programa |

## 37. AutoMEP — zonas técnicas (`arqbim/core/mep/zones.py`, `arqbim/model/mep_zones.py`)

São valores correntes de projecto ou escolhas do programa, sem norma por trás. Os custos estão em metros de tubo: um custo de 12 quer dizer que o tubo prefere dar uma volta de 12 m.

| Valor | Para quê | Agora | Fonte |
|---|---|---|---|
| Zona preferencial | custo de cada metro fora dela | 1,5 m | programa |
| Zona condicionada | custo de cada metro · de um tubo vertical | 12 · 8 m | programa |
| Prumada na courette | distância às louças · o que os ramais podem custar a mais | 6 · 8 m | programa |
| Água na courette | distância dos tubos à dos esgotos · a outra | 6 · 3 m | programa |
| Prumada na courette e a água da parede | distância entre eixos | 10 cm | programa |
| Lugar do tubo de água na courette | ao lado do tubo de outro compartimento ou de um ramal · a tocar-lhe · se o tubo tiver de voltar para trás | 3 a 6 · mais 12 · 1 m | programa |
| Conta como tocar (0.747) | eixo de um tubo de água · de um ramal · de um ramal de sanita | 4 · 5 · 8 cm | programa |
| Courettes propostas | lugares ensaiados · louças de dois pisos são as mesmas até | 12 · 60 cm | programa |
| Tubo de queda ao lado de uma courette | é avisado até | 3 m | programa |
| Eixo do tubo à face da courette | esgoto · água | 8 · 5 cm | corrente |
| Entre eixos | esgoto–esgoto · esgoto–água · água–água | 20 · 15 · 10 cm | corrente |
| Tamanho da courette | entre tubos · às faces · lugar de reserva · arredondamento | 5 · 5 · 5 · 5 cm | corrente |
| Isolamento | água fria · água quente | 13 · 20 mm | corrente |
| Courette de electricidade e telecomunicações | por dentro | 60 × 25 cm | corrente |
| Em frente | de uma porta · de uma janela | 80 · 30 cm | corrente |
| Courette | cheia · quase cheia | 100 · 70 % da área com folgas | programa |
| Zona junto ao tecto | começa a | 2,30 m do chão, ou 50 cm abaixo do piso de cima | corrente |
| Pé-direito livre por baixo | mínimo | 2,20 m | corrente |
| Zona debaixo do chão | de · até | 5 cm · 2 m abaixo do piso mais baixo | programa |

## 38. AutoMEP — mover um tubo à mão (`arqbim/core/pipe_moves.py`, `arqbim/ifc/pipe_follow.py`)

| O quê | Quando | Valor | De onde |
|---|---|---|---|
| Queda do desvio de um esgoto | mínima | 1 % | a mesma com que as redes são traçadas |
| Pendente de um ramal que roda | de · até (ou a que já tinha) | 1 % · 4 % | corrente |
| Quanto pode rodar | no máximo | 31° | programa |
| Troço nivelado à saída da louça | até | 30 cm | programa (o de «Verificar conectividade») |
| Troço mais curto entre duas peças | mínimo | 2 cm | programa |
| Um tubo inclinado movido na horizontal | pode subir ou descer | 10 % do movimento | programa |
| Desvio mais pequeno | água Ø25 · esgoto Ø50 · esgoto Ø100 | 4,5 · 11 · 16 cm | da medida das curvas |

## 39. AutoMEP — mover uma louça com os tubos (`arqbim/model/fixture_follow.py`, `arqbim/ifc/branches.py`)

| O quê | Quando | Valor | De onde |
|---|---|---|---|
| Queda de um esgoto refeito no mesmo ponto | mínima | 1 % | a dos desvios (§38) |
| Água de nível à altura das torneiras | avisa acima de | 1,0 m | programa |
| «À altura das torneiras» | acima e abaixo da ligação | 40 cm | programa |
| Louças movidas de uma vez | levam os tubos até | 20 | programa |
| Descida de água ao lado da torneira | mais perto do que isto não há espaço para a curva | 8 cm | da medida das curvas |
| Entrada de água, ao actualizar | fica no mesmo sítio, ou até | 30 cm dele | programa |

## 40. AutoMEP — alçados, cortes e pormenores (`arqbim/model/mep_cuts.py`, `arqbim/core/mep/side.py`)

| O quê | Quando | Valor | De onde |
|---|---|---|---|
| Louça encostada a uma parede | até | 25 cm | programa |
| Escalas dos alçados | a primeira que couber | 1:25 · 1:50 | programa |
| Escalas dos cortes | a primeira que couber | 1:50 · 1:100 · 1:200 | programa |
| Escalas dos pormenores | a primeira com dois por folha | 1:10 · 1:20 · 1:25 | programa |
| Tubos verticais no mesmo corte | ao longo da parede · para trás | 4 m · 60 cm | programa |
| Por baixo do piso, no alçado | tubos do próprio compartimento, até | 95 cm | programa |
| Tubos da louça, no pormenor | para cada lado, até | 45 cm | programa |

## 41. AutoMEP — tubos e condutas da climatização (`arqbim/core/mep/hvac_lines.py`)

| O quê | Quando | Valor | De onde |
|---|---|---|---|
| Queda dos condensados | nos troços deitados | 1 % | o mínimo dos códigos americanos (1/8 de polegada por pé) [a]; por confirmar com a prática portuguesa e cabo-verdiana |
| Tubo dos condensados | sempre | Ø25 | acima dos 3/4 de polegada por dentro que esses códigos pedem [a] |
| Destino dos condensados | por ligar | ponta aberta a 12 cm do chão | os códigos pedem um sítio aprovado, nunca a rua ou um passeio [a] [b] |
| Ar na conduta de extração | avisa acima de | 3,0 m/s | ramais de extração, 2,5 a 3 m/s [c]; habitação, cerca de 3 m/s [d] |
| Conduta de extração | sempre | Ø125 | a medida da boca |
| Saída da conduta | longe de portas e janelas | 30 cm | programa |
| Tubos na fachada | do eixo à parede | 6 cm; 12 cm quando passam à frente de outro | programa |
| Entre o tubo do líquido e o do gás | eixo a eixo | 10 cm | as ligações das unidades do programa |
| Folga em volta | de qualquer outra peça | 2 cm | programa |

Fontes, lidas a 2026-12-25, nenhuma delas portuguesa:
[a] https://hvacrschool.com/condensate-drain-codes-best-practices/ ·
[b] https://inspectapedia.com/aircond/Condensate_Handling.php ·
[c] https://www.engineeringtoolbox.com/velocities-ventilation-ducts-d_211.html ·
[d] https://www.engineeringtoolbox.com/duct-velocity-d_928.html
