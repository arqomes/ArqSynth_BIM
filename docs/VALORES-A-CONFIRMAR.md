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
Ø16 → 12 mm, Ø20 → 16, Ø25 → 20, Ø32 → 26, Ø40 → 32.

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
