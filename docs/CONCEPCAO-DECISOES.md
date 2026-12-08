# Concepção — Decisões técnicas

Cada decisão: o que se escolheu, porquê, e o que se rejeitou. As que o dono deve confirmar estão marcadas
**(a confirmar)**.

| # | Decisão | Porquê | Rejeitado |
|---|---|---|---|
| D1 | A Concepção é um módulo da barra da esquerda com aba fixa própria, como o Presentation | já existe o padrão (aba, colunas, barra de parâmetros); não se refaz a janela | uma aplicação à parte; um separador novo na fita |
| D2 | A tela é 2D pura (QPainter), não a vista 3D | resposta imediata ao arrastar; nenhum 3D enquanto se organizam balões | desenhar balões na planta do pygfx (cada mexida passaria pelo motor 3D) |
| D3 | O núcleo (`core/concept`) não importa Qt, IFC nem o documento | é a parte que o ArqSynth CAD pode reaproveitar | pôr as contas dentro da interface |
| D4 | O programa de necessidades é o que já existe (`Need`, painel Ambientes) | uma só lista de previsto / feito no projeto | uma segunda lista só da Concepção |
| D5 | Os dados da Concepção vão no ficheiro ao lado (`.arqsynthbim`), chave `concept` | é onde estão vistas, folhas, cotas e eixos; tem formato e versão próprios | JSON dentro do IFC (ficaria um texto enorme no `IfcProject`) |
| D6 | Formato `arqsynth-concept` com versão **lida** e migração | lacuna encontrada na auditoria (a versão gravada hoje não é lida) | — |
| D7 | Motor de comandos por cima de `Document.execute`, sem reescrever os comandos antigos | 600 versões de comandos a funcionar; o risco de os reescrever não se justifica | substituir `IfcCommand` |
| D8 | **Convenção dimensional: o limite conceptual é o eixo da parede** **(a confirmar)** | um limite partilhado dá uma só parede centrada nele; a topologia fica exata | face interior: obrigaria a folgas da espessura da parede entre balões |
| D9 | A área pretendida nunca é reescrita; mostram-se ao lado a área regular, a útil prevista e a útil medida | pedido expresso («comparar intenção e resultado») | — |
| D10 | Limite virtual = «separação de ambientes» que já existe (`IfcVirtualElement`) | é exatamente o conceito; os ambientes já a respeitam | uma entidade nova |
| D11 | Os limites são partidos em todos os nós antes de gerar paredes | os encontros do programa resolvem L e T, não X | ensinar o X aos encontros (mexe no núcleo das paredes) |
| D12 | Toda a geração num só `IfcCommand` | um só retrocesso se algo falhar; um só passo de desfazer; os 24 passos de acompanhamento correm uma vez | um comando por parede (lento e sem retrocesso de conjunto) |
| D13 | Regeneração por comparação de três estados, propriedade a propriedade; em conflito fica o BIM | «não eliminar alterações manuais» | apagar e recriar |
| D14 | Identidade de uma parede gerada = os limites que ela cobre (`A\|B`, `A\|N`…) | mantém o GlobalId quando os compartimentos mexem sem mudar de vizinhos | identidade por coordenadas (mudaria a cada mexida) |
| D15 | Proveniência em dois sítios: conjunto `ArqSynth_Concepcao` no elemento e `Link` na Concepção | o IFC sozinho diz de onde veio; a comparação de três estados precisa da fotografia | só um deles |
| D16 | Eixos gerados são `GridAxis` normais, marcados como «de composição» na Concepção | editáveis com as ferramentas de eixos que já existem | uma segunda grelha |
| D17 | Tipos por omissão: exterior `parede_dupla_xps` (33,5 cm), interior `parede_alv_15`, porta `porta_80` **(a confirmar)** | são os do catálogo; escolhem-se no perfil de geração | — |
| D18 | Valores da biblioteca de habitação são **recomendados**, com essa etiqueta | o pedido proíbe apresentá-los como lei | ir buscar mínimos legais sem perfil normativo |
| D19 | Sem dependências novas no MVP | shapely e NumPy chegam; ver a auditoria | NetworkX, OR-Tools, Pydantic |
| D20 | Modo ortogonal com **referencial local** (origem + ângulo) | o edifício não tem de alinhar com os eixos do projeto | rodar cada compartimento à parte (fica para o modo angular) |
| D21 | As outras tipologias não entram na biblioteca até terem valores trabalhados | o pedido proíbe funcionalidades a fingir; a biblioteca aceita tipologias do utilizador | listas de nomes sem dados |
| D22 | Diário de comandos em memória; o ficheiro local só com `ARQSYNTH_DIARIO` definido | nada de dados do projeto escritos sem o dono saber | gravar sempre |
| D23 | As áreas pretendidas, mínimas e máximas são áreas **úteis** (entre faces de paredes); o motor e a validação descontam meia espessura de cada parede do limite | é a área que o arquiteto pede e a que o ambiente gerado mede; confirmado na casa T3: desvio máximo de 4,1 % entre o pedido e o medido no modelo | comparar áreas de eixo a eixo (dava 8–15 % a mais em compartimentos pequenos) |
| D24 | Alinhamento por proximidade: só se juntam arestas a menos de `snap` (15 cm) **e** a menos de `align_reach` (2,50 m) uma da outra no plano | sem isto, duas paredes a 6 m de distância com 15 cm de diferença eram puxadas para a mesma linha e um plano já válido mexia-se | alinhar tudo o que está perto numa coordenada |
| D25 | O limite do terreno não é âncora de alinhamento | um compartimento não deve colar-se ao limite do lote por estar perto dele | usá-lo como linha de alinhamento |
| D26 | Espaços exteriores (pátio, varanda) não geram ambiente nem pavimento no MVP; a parede entre eles e o interior é exterior | não há ainda «ambiente exterior aberto» gerado com rigor; fica dito na validação e no roteiro | gerar um `IfcSpace` sem limites reais |
| D27 | Separadores de ambientes e eixos de composição que mudam de sítio são substituídos (identidade nova); paredes, portas e ambientes são atualizados no lugar | os dois primeiros não têm nada pendurado; nos outros a identidade é o que segura cotas, portas e etiquetas | mover tudo no lugar (não há «mover separador» no programa) |
| D28 | Um elemento gerado que foi apagado à mão nunca é refeito sem ordem: fica o aviso; «Desligar da Concepção» manda refazer | «não eliminar alterações manuais» inclui apagar | refazer sempre o que falta |
| D29 | Uma parede gerada que já não corresponde a nada e tem portas ou janelas postas à mão (ou foi alterada à mão) fica no modelo, com aviso | o que o arquiteto pôs não se apaga em silêncio | apagar a parede com o que tem |
| D30 | Gerar sem nada para fazer não cria passo de desfazer nem sobe a revisão | o histórico só deve ter o que mudou | um passo vazio por cada clique |
| D31 | Pela ligação de IA (MCP) só existem `commands` (lista) e `command` (correr um comando registado, origem `ai_external`) | a IA usa exatamente os comandos e a validação da janela; não há outra porta | ferramentas próprias para a IA |
| D32 | Uma Concepção que esta versão não consegue ler (formato desconhecido) abre vazia e é gravada de volta tal como estava; campos desconhecidos são preservados | nunca perder dados de uma versão mais nova | ignorar e deixar perder ao gravar |
