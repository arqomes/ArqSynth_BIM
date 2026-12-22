# AutoMEP — o pedido do dono, palavra por palavra

Recebido a 2026-12-22. É o texto original, sem alterações (só os títulos ganharam formatação).
O estado e o plano estão em `ARQSYNTH_AUTOMEP.md`.

## 1. OBJECTIVO GERAL

Implementar na aba existente AUTOMAÇÃO do ArqSynth BIM & CAD uma funcionalidade denominada AutoMEP, destinada à concepção, modelação, pré-dimensionamento, análise, optimização e documentação automática das instalações técnicas dos edifícios.
O sistema deverá aproveitar a informação existente no modelo arquitectónico, estrutural e funcional para gerar redes tecnicamente coerentes, respeitando a intenção do projecto, as condicionantes arquitectónicas, a regulamentação aplicável e as condições construtivas locais.
O objectivo não é simplesmente automatizar o desenho de tubagens e cabos, mas desenvolver um motor capaz de compreender as necessidades técnicas do edifício e propor soluções integradas.
Antes de iniciar a implementação, analisar detalhadamente a arquitectura actual do ArqSynth BIM & CAD, identificar os serviços existentes e reutilizar os mecanismos de geometria, entidades BIM, materiais, propriedades, eventos, transacções e automações.
Não criar uma aplicação independente nem duplicar funcionalidades existentes.

## 2. FILOSOFIA DE FUNCIONAMENTO

O AutoMEP deverá funcionar prioritariamente através de:

* Algoritmos determinísticos;
* Geometria computacional;
* Grafos de conectividade;
* Algoritmos de pesquisa de trajectos;
* Programação por restrições;
* Optimização matemática;
* Fórmulas de engenharia;
* Bibliotecas de componentes;
* Regras técnicas e regulamentares;
* Bases de dados locais.

A inteligência artificial deverá ser opcional, utilizada apenas para interpretar instruções complexas ou auxiliar na configuração de estratégias.
Não utilizar IA para substituir cálculos hidráulicos, eléctricos ou verificações de segurança.
Garantir funcionamento local e offline, sempre que tecnicamente possível, sem consumo recorrente de tokens.
Os resultados deverão ser reproduzíveis, editáveis, verificáveis e auditáveis.

## 3. ORGANIZAÇÃO DOS MÓDULOS

Criar uma arquitectura modular denominada AutoMEP, composta por:

* AutoWater — Abastecimento de água;
* AutoSewage — Drenagem de águas residuais;
* AutoDrainage — Drenagem pluvial;
* AutoElectrical — Instalações eléctricas;
* AutoLighting — Iluminação;
* AutoTelecom — Telecomunicações;
* AutoHVAC — Climatização e ventilação;
* AutoFire — Segurança contra incêndios;
* AutoSolar — Energia solar;
* AutoGas — Redes de gás;
* AutoMEPCoordination — Coordenação multidisciplinar.

Implementar prioritariamente as instalações hidráulicas, sanitárias, pluviais, eléctricas e de iluminação.
Preparar contratos de integração para os módulos futuros, sem criar funcionalidades fictícias.

## 4. INTERFACE NA ABA AUTOMAÇÃO

Criar um grupo denominado Instalações Técnicas — AutoMEP.
Disponibilizar os seguintes comandos:

* Configurar instalações;
* Analisar necessidades técnicas;
* Definir pontos de abastecimento;
* Definir pontos de descarga;
* Definir quadros eléctricos;
* Definir zonas técnicas;
* Gerar redes hidráulicas;
* Gerar redes sanitárias;
* Gerar redes pluviais;
* Gerar instalações eléctricas;
* Gerar iluminação;
* Gerar todas as redes seleccionadas;
* Pré-dimensionar instalações;
* Optimizar trajectos;
* Verificar conectividade;
* Verificar incompatibilidades;
* Comparar alternativas;
* Regenerar redes;
* Gerar esquemas técnicos;
* Gerar documentação;
* Gerar medições e orçamento.

Permitir trabalhar em planta, corte, alçado, esquema técnico e modelo tridimensional.

## 5. INTENÇÃO DO PROJECTO

Criar perfis configuráveis de concepção das instalações.
A. Economia
Privilegiar soluções que reduzam:

* Comprimentos de tubagens;
* Comprimentos de cabos;
* Número de acessórios;
* Trabalhos de abertura de roços;
* Equipamentos desnecessários;
* Complexidade de instalação;
* Custos globais.

B. Melhor relação custo-benefício
Equilibrar custo, durabilidade, desempenho, manutenção e facilidade de execução.
C. Robustez e facilidade de execução
Privilegiar:

* Sistemas simples;
* Materiais disponíveis localmente;
* Ligações acessíveis;
* Componentes normalizados;
* Redução de ligações ocultas;
* Facilidade de fiscalização;
* Redução da sensibilidade a desvios admissíveis de execução.

Não considerar a simplicidade construtiva como substituto do controlo de qualidade.
D. Facilidade de manutenção
Privilegiar:

* Válvulas de seccionamento;
* Acessos técnicos;
* Caixas de inspecção;
* Componentes substituíveis;
* Ductos acessíveis;
* Organização clara das redes;
* Possibilidade de intervenção localizada.

E. Elevado desempenho
Privilegiar:

* Conforto;
* Continuidade de serviço;
* Desempenho hidráulico;
* Eficiência eléctrica;
* Controlo;
* Fiabilidade;
* Redução de ruído;
* Durabilidade.

F. Sustentabilidade
Privilegiar:

* Eficiência hídrica;
* Eficiência energética;
* Aproveitamento de águas pluviais;
* Reutilização de águas, quando admissível;
* Energia solar;
* Redução de desperdícios;
* Equipamentos eficientes.

G. Perfil personalizado
Permitir combinar prioridades mediante pesos configuráveis.
Os requisitos obrigatórios de segurança não poderão ser reduzidos para melhorar o custo ou a classificação de uma alternativa.

## 6. CONTEXTO CONSTRUTIVO E INFRA-ESTRUTURAS LOCAIS

Permitir configurar:

* País;
* Ilha;
* Município;
* Tipologia;
* Número de utilizadores;
* Disponibilidade de água;
* Pressão de abastecimento;
* Continuidade do fornecimento;
* Existência de rede pública de saneamento;
* Características da alimentação eléctrica;
* Disponibilidade de materiais;
* Disponibilidade de equipamentos;
* Capacidade de manutenção;
* Qualificação da mão-de-obra;
* Condições ambientais;
* Exposição marítima;
* Condições de corrosão;
* Capacidade de fiscalização.

Para Cabo Verde, considerar especialmente sistemas com armazenamento de água, abastecimento intermitente, diferenças altimétricas, bombagem, protecção contra ambientes agressivos e disponibilidade local de componentes.
Não assumir automaticamente valores de pressão, tensão, caudal, autonomia ou características das redes públicas.
Solicitar ou identificar os dados necessários e distinguir dados confirmados de pressupostos preliminares.

## 7. LEITURA AUTOMÁTICA DO PROJECTO

Analisar todos os pisos e edifícios relacionados.
Extrair:

* Paredes;
* Lajes;
* Vigas;
* Pilares;
* Fundações;
* Compartimentos;
* Portas;
* Janelas;
* Tectos falsos;
* Mobiliário;
* Equipamentos;
* Instalações sanitárias;
* Cozinhas;
* Lavandarias;
* Espaços técnicos;
* Coberturas;
* Terraços;
* Piscinas;
* Jardins;
* Estacionamentos;
* Rampas;
* Terreno;
* Redes existentes;
* Pontos de ligação exteriores.

Identificar automaticamente os compartimentos que necessitam de instalações específicas.
Exemplos:

* Uma instalação sanitária necessita de abastecimento, drenagem, iluminação e eventualmente ventilação.
* Uma cozinha necessita de abastecimento, drenagem e alimentação eléctrica dos equipamentos.
* Uma lavandaria necessita de ligações para os equipamentos efectivamente previstos.
* Uma garagem necessita de iluminação e instalações compatíveis com a sua utilização.
* Um jardim poderá necessitar de rega e iluminação exterior.
* Uma piscina necessita de sistemas próprios de circulação, tratamento e segurança.

Não gerar instalações desnecessárias apenas porque são comuns numa determinada tipologia.

## 8. INTEGRAÇÃO COM O AUTOFURNISHING

Todos os equipamentos BIM deverão poder possuir pontos técnicos de ligação.
Exemplos:
Sanita

* Entrada de água;
* Saída de águas residuais;
* Alimentação eléctrica, se aplicável.

Lavatório

* Água fria;
* Água quente, quando prevista;
* Descarga.

Duche

* Água fria;
* Água quente, quando prevista;
* Descarga;
* Outros pontos específicos do equipamento.

Máquina de lavar roupa

* Abastecimento de água;
* Descarga;
* Alimentação eléctrica.

Máquina de lavar loiça

* Abastecimento;
* Descarga;
* Alimentação eléctrica.

Frigorífico

* Alimentação eléctrica;
* Ligação de água, quando exigida pelo modelo.

Termoacumulador

* Entrada de água;
* Saída de água quente;
* Alimentação energética;
* Ligações e dispositivos de segurança aplicáveis.

Unidade de climatização

* Alimentação eléctrica;
* Ligações frigoríficas;
* Drenagem de condensados;
* Ligações de controlo.

Permitir adicionar conectores aos objectos existentes na biblioteca.
Quando um equipamento não possuir conectores definidos, permitir configuração manual ou aplicação de um perfil genérico claramente identificado.

## 9. SISTEMA UNIVERSAL DE CONECTORES MEP

Criar uma entidade paramétrica denominada `MEPConnector`.
Cada conector deverá possuir:

* Identificador persistente;
* Equipamento associado;
* Tipo de sistema;
* Posição tridimensional;
* Orientação;
* Dimensão nominal;
* Geometria de ligação;
* Material compatível;
* Sentido de fluxo;
* Caudal;
* Pressão;
* Potência;
* Tensão;
* Número de fases, quando aplicável;
* Estado de ligação;
* Restrições;
* Propriedades técnicas.

Nem todas as propriedades serão aplicáveis a todos os tipos de conectores.
Distinguir conectores:

* Hidráulicos;
* Sanitários;
* Pluviais;
* Eléctricos;
* Telecomunicações;
* Ventilação;
* Climatização;
* Controlo;
* Outros sistemas.

Garantir que apenas conectores compatíveis podem estabelecer ligações automáticas.
Uma ligação geométrica não deverá ser considerada uma ligação funcional sem validação das respectivas propriedades.

## 10. REPRESENTAÇÃO DAS REDES ATRAVÉS DE GRAFOS

Criar uma estrutura comum para representar redes técnicas.
Os nós poderão representar:

* Equipamentos;
* Conectores;
* Reservatórios;
* Bombas;
* Válvulas;
* Quadros;
* Caixas;
* Acessórios;
* Pontos de distribuição;
* Pontos de ligação;
* Pontos de descarga.

As arestas poderão representar:

* Tubagens;
* Cabos;
* Condutas;
* Calhas;
* Ligações;
* Segmentos técnicos.

Cada rede deverá possuir identificação, tipo, topologia, propriedades, conectividade e relações com os elementos físicos.
Permitir detectar:

* Segmentos desconectados;
* Equipamentos sem alimentação;
* Ligações incompatíveis;
* Ramificações;
* Percursos interrompidos;
* Circuitos inválidos;
* Ligações duplicadas;
* Direcções de fluxo incoerentes.

Suportar redes ramificadas, redes em anel e outras topologias quando tecnicamente admissíveis.
Não tratar todos os sistemas como redes com a mesma topologia.

## 11. MOTOR DE ZONAS TÉCNICAS

Identificar e permitir definir zonas preferenciais para instalações.
Exemplos:

* Ductos verticais;
* Tectos falsos;
* Paredes técnicas;
* Pavimentos técnicos;
* Corredores;
* Caixas de escadas;
* Compartimentos de equipamentos;
* Shafts;
* Galerias técnicas;
* Zonas exteriores;
* Espaços acessíveis para manutenção.

Classificar as regiões em:

* Permitidas;
* Preferenciais;
* Condicionadas;
* Proibidas;
* Reservadas para determinado sistema.

Identificar como condicionantes:

* Elementos resistentes;
* Zonas corta-fogo;
* Aberturas;
* Espaços de circulação;
* Zonas de manobra;
* Áreas de manutenção;
* Pé-direito disponível;
* Elementos arquitectónicos protegidos.

Permitir definir manualmente regiões de passagem e pontos obrigatórios de trajecto.

## 12. MOTOR DE OPTIMIZAÇÃO DE TRAJECTOS

Implementar um motor capaz de gerar trajectos tridimensionais entre os pontos de origem e destino.
Avaliar técnicas como:

* A*;
* Dijkstra;
* Grafos de visibilidade;
* Grelhas espaciais;
* Grafos de corredores técnicos;
* Pesquisa heurística;
* Optimização combinatória;
* Aproximações de árvores de Steiner para redes ramificadas;
* Programação por restrições.

O algoritmo deverá considerar:

* Comprimento do percurso;
* Número de mudanças de direcção;
* Número de acessórios;
* Desníveis;
* Pendentes;
* Diâmetros;
* Raios de curvatura;
* Interferências;
* Afastamentos;
* Espaço de manutenção;
* Custo de instalação;
* Disponibilidade de materiais;
* Facilidade de execução.

Não escolher necessariamente o percurso geometricamente mais curto.
O percurso mais curto poderá ser tecnicamente inviável ou economicamente mais dispendioso.
Utilizar obstáculos tridimensionais expandidos de acordo com a dimensão real da rede, incluindo isolamento, suportes e folgas quando aplicável.
Permitir gerar várias alternativas admissíveis.

## 13. ORGANIZAÇÃO AUTOMÁTICA DAS PRUMADAS

Analisar as instalações sanitárias, cozinhas, lavandarias e espaços técnicos de todos os pisos.
Identificar oportunidades de:

* Alinhamento vertical de equipamentos;
* Agrupamento de redes;
* Redução de ramificações;
* Criação de ductos partilhados;
* Concentração de zonas húmidas;
* Optimização das descargas;
* Redução de atravessamentos;
* Facilidade de manutenção.

Gerar propostas de localização para prumadas hidráulicas, sanitárias, eléctricas e outras redes.
Respeitar a separação entre sistemas quando exigida.
Não modificar automaticamente a arquitectura para criar um ducto.
Quando o espaço disponível for insuficiente, apresentar propostas de adaptação ao arquitecto.

## 14. AUTOWATER — ABASTECIMENTO DE ÁGUA

Gerar redes de abastecimento de água fria e quente considerando:

* Origem do abastecimento;
* Ponto de entrada;
* Contadores;
* Reservatórios;
* Bombas;
* Equipamentos;
* Consumos;
* Pressão disponível;
* Diferenças de nível;
* Caudais;
* Válvulas;
* Acessórios;
* Necessidades de manutenção.

Suportar progressivamente:

* Abastecimento directo;
* Abastecimento indirecto;
* Reservatório elevado;
* Reservatório inferior;
* Sistemas pressurizados;
* Sistemas combinados;
* Distribuição por colectores;
* Distribuição ramificada;
* Redes de água não potável.

Cada sistema deverá possuir regras próprias e condições de utilização.
Avaliar a necessidade de válvulas de isolamento e outros dispositivos de protecção conforme os requisitos técnicos aplicáveis.
Não permitir ligações indevidas entre redes potáveis e não potáveis.

## 15. PRÉ-DIMENSIONAMENTO HIDRÁULICO

Preparar um motor de cálculo para determinar:

* Caudal de projecto;
* Caudais nos segmentos;
* Diâmetros;
* Velocidade de escoamento;
* Perdas de carga lineares;
* Perdas de carga localizadas;
* Pressões disponíveis;
* Diferenças de nível;
* Pressão residual nos equipamentos;
* Necessidade de bombagem;
* Potência hidráulica;
* Condições de funcionamento.

Implementar métodos de cálculo reconhecidos e adequados ao sistema analisado, incluindo Darcy-Weisbach ou outros métodos devidamente justificados.
Separar os métodos de determinação do caudal provável de utilização dos métodos de cálculo das perdas de carga.
Considerar propriedades reais dos materiais, rugosidade, diâmetro interior, temperatura e características dos equipamentos.
Seleccionar diâmetros comerciais disponíveis na biblioteca de produtos.
Cada cálculo deverá apresentar:

* Dados de entrada;
* Método utilizado;
* Fórmulas;
* Resultados;
* Unidades;
* Limitações;
* Verificações pendentes.

Não classificar uma rede como dimensionada quando faltarem dados essenciais.

## 16. RESERVATÓRIOS E AUTONOMIA DE ABASTECIMENTO

Criar um assistente para concepção de sistemas de armazenamento.
Considerar:

* Número de utilizadores;
* Tipologia;
* Consumo previsto;
* Autonomia pretendida;
* Frequência de abastecimento;
* Capacidade disponível;
* Espaço técnico;
* Condições de manutenção;
* Qualidade da água;
* Reservas específicas aplicáveis;
* Possibilidade de expansão.

Permitir avaliar:

* Reservatórios enterrados;
* Reservatórios ao nível do solo;
* Reservatórios em pisos técnicos;
* Reservatórios elevados;
* Sistemas combinados.

Identificar necessidades de acessibilidade, limpeza, drenagem, ventilação e dispositivos de protecção.
Integrar com o AutoStructure para comunicar as cargas dos reservatórios e dos equipamentos.
Não colocar automaticamente reservatórios pesados sobre lajes sem sinalizar a necessidade de verificação estrutural.

## 17. SISTEMAS DE BOMBAGEM

Preparar um motor para analisar a necessidade de bombagem.
Considerar:

* Caudal requerido;
* Altura manométrica;
* Pressão de serviço;
* Diferenças altimétricas;
* Perdas de carga;
* Curvas características das bombas;
* Rendimento;
* Consumo energético;
* Condições de aspiração;
* Necessidade de redundância;
* Facilidade de manutenção.

Utilizar dados técnicos dos fabricantes quando disponíveis.
Não seleccionar bombas exclusivamente pela potência nominal.
Quando não existirem curvas características ou dados essenciais, apresentar apenas uma especificação preliminar de requisitos.

## 18. ÁGUA QUENTE SANITÁRIA

Gerar redes de água quente considerando:

* Equipamentos que necessitam de água quente;
* Sistema de produção;
* Localização dos equipamentos;
* Comprimentos de distribuição;
* Isolamento térmico;
* Temperatura;
* Consumos;
* Tempo de espera;
* Perdas térmicas;
* Recirculação, quando necessária;
* Eficiência energética;
* Manutenção.

Preparar suporte para:

* Termoacumuladores;
* Bombas de calor;
* Sistemas solares térmicos;
* Sistemas centralizados;
* Sistemas individuais;
* Outras tecnologias compatíveis.

Verificar requisitos de protecção térmica, segurança e qualidade sanitária quando as regras correspondentes estiverem implementadas.

## 19. AUTOSEWAGE — DRENAGEM DE ÁGUAS RESIDUAIS

Gerar automaticamente redes de drenagem a partir dos equipamentos sanitários.
Identificar:

* Sanitas;
* Lavatórios;
* Duches;
* Banheiras;
* Lava-loiças;
* Máquinas de lavar;
* Ralos;
* Equipamentos industriais;
* Outros pontos de descarga.

Gerar, quando aplicável:

* Ramais de descarga;
* Tubos de queda;
* Colectores;
* Ramais de ligação;
* Sifões;
* Caixas de inspecção;
* Acessórios;
* Pontos de ventilação;
* Ligações exteriores.

O algoritmo deverá considerar:

* Sentido do escoamento;
* Pendentes;
* Cotas de entrada e saída;
* Diâmetros;
* Capacidade hidráulica;
* Comprimentos;
* Mudanças de direcção;
* Acessibilidade;
* Ventilação;
* Possibilidade de limpeza;
* Interferências estruturais.

Não aplicar às redes gravíticas a mesma estratégia de encaminhamento utilizada para redes pressurizadas.

## 20. MOTOR DE TRAJECTOS COM PENDENTE

Desenvolver um algoritmo específico para redes gravíticas.
Cada segmento deverá possuir:

* Cota inicial;
* Cota final;
* Comprimento horizontal;
* Comprimento real;
* Pendente;
* Diâmetro;
* Sentido de escoamento;
* Ligação a montante;
* Ligação a jusante.

O algoritmo deverá determinar se existe um percurso contínuo compatível com:

* Cota de descarga disponível;
* Espessura do pavimento;
* Altura do tecto falso;
* Profundidade de instalação;
* Pendente exigida;
* Dimensões dos acessórios;
* Estrutura;
* Outras instalações.

Não gerar segmentos ascendentes numa rede gravítica convencional.
Quando não existir uma solução gravítica válida, apresentar alternativas conceptuais, incluindo reorganização dos equipamentos, alteração das zonas técnicas ou sistemas de elevação de águas residuais devidamente analisados.
Não reduzir arbitrariamente a pendente para resolver incompatibilidades.

## 21. VENTILAÇÃO SANITÁRIA

Preparar geração de sistemas de ventilação das redes de águas residuais.
Considerar:

* Tubos de queda;
* Ramais de ventilação;
* Comprimentos;
* Configuração da rede;
* Pressões internas;
* Protecção dos fechos hídricos;
* Pontos de saída;
* Interferências com aberturas;
* Requisitos sanitários.

Permitir verificar a coerência entre a drenagem e a ventilação.
Não considerar a rede sanitária completa apenas porque todos os equipamentos estão ligados a uma tubagem de descarga.

## 22. LIGAÇÃO À REDE PÚBLICA E SANEAMENTO AUTÓNOMO

Permitir seleccionar:

* Ligação à rede pública;
* Sistema individual de tratamento;
* Sistema colectivo privado;
* Sistema existente;
* Solução ainda por definir.

Considerar cotas, localização do ponto de ligação, condições do terreno, características do efluente e requisitos da entidade gestora.
Quando não existir rede pública, permitir estudos conceptuais de alternativas de saneamento.
A selecção e o dimensionamento de sistemas autónomos deverão depender dos dados geotécnicos, hidrogeológicos, ambientais e regulamentares necessários.
Não gerar automaticamente fossas, poços de infiltração ou outras soluções como projectos aprovados sem as respectivas verificações.

## 23. AUTODRAINAGE — ÁGUAS PLUVIAIS

Analisar automaticamente:

* Coberturas;
* Terraços;
* Varandas;
* Pátios;
* Estacionamentos;
* Pavimentos exteriores;
* Terreno;
* Zonas impermeabilizadas.

Identificar:

* Áreas de contribuição;
* Pendentes;
* Pontos baixos;
* Trajectórias de escoamento;
* Zonas de acumulação;
* Possíveis percursos de descarga.

Gerar propostas de:

* Sumidouros;
* Ralos;
* Caleiras;
* Tubos de queda;
* Colectores;
* Caixas;
* Drenagem superficial;
* Reservatórios de aproveitamento de água;
* Descargas de emergência, quando necessárias.

Considerar intensidade de precipitação, período de retorno, características das superfícies e dados locais devidamente identificados.
Não utilizar uma intensidade de chuva universal.
Não descarregar águas pluviais arbitrariamente em terrenos vizinhos, vias públicas ou redes sanitárias.

## 24. APROVEITAMENTO DE ÁGUAS PLUVIAIS E REUTILIZAÇÃO

Preparar alternativas para:

* Rega;
* Limpeza;
* Utilizações sanitárias compatíveis;
* Armazenamento;
* Reutilização de águas tratadas, quando admissível.

Considerar:

* Precipitação local;
* Área de captação;
* Eficiência de recolha;
* Capacidade de armazenamento;
* Tratamento;
* Qualidade da água;
* Procura;
* Sazonalidade;
* Separação das redes.

Identificar claramente redes de água potável e não potável.
Aplicar requisitos de protecção contra contaminação e ligações cruzadas.

## 25. AUTOELECTRICAL — INSTALAÇÕES ELÉCTRICAS

Criar um motor capaz de gerar propostas de instalações eléctricas com base na função dos compartimentos e nos equipamentos existentes.
Identificar necessidades de:

* Tomadas;
* Interruptores;
* Pontos de iluminação;
* Alimentações dedicadas;
* Quadros eléctricos;
* Caixas de derivação;
* Tubagens eléctricas;
* Cabos;
* Calhas;
* Circuitos;
* Sistemas de ligação à terra;
* Dispositivos de protecção.

Considerar:

* Tipologia;
* Ocupação;
* Utilização;
* Potência dos equipamentos;
* Alimentação disponível;
* Localização dos quadros;
* Acessibilidade;
* Condições ambientais;
* Método de instalação;
* Requisitos de segurança.

Não utilizar uma distribuição universal de tomadas e circuitos para todas as tipologias.

## 26. DISTRIBUIÇÃO AUTOMÁTICA DE TOMADAS

Gerar tomadas considerando a utilização real dos espaços.
Quartos

* Camas;
* Mesas-de-cabeceira;
* Secretárias;
* Equipamentos previstos;
* Disposição do mobiliário.

Salas

* Televisão;
* Equipamentos multimédia;
* Sofás;
* Áreas de trabalho;
* Equipamentos de utilização geral.

Cozinhas

* Frigorífico;
* Forno;
* Placa;
* Microondas;
* Exaustor;
* Máquinas;
* Bancadas;
* Outros equipamentos definidos.

Escritórios

* Postos de trabalho;
* Computadores;
* Impressoras;
* Equipamentos de rede;
* Distribuição do mobiliário.

Instalações sanitárias

* Equipamentos admissíveis;
* Zonas de protecção;
* Afastamentos;
* Condições de humidade;
* Requisitos técnicos aplicáveis.

As quantidades, alturas e localizações deverão resultar de regras configuráveis e requisitos regulamentares validados.
Evitar tomadas atrás de mobiliário fixo, em zonas inacessíveis ou incompatíveis com equipamentos.

## 27. DISTRIBUIÇÃO AUTOMÁTICA DE INTERRUPTORES

Identificar:

* Entradas dos compartimentos;
* Sentido de abertura das portas;
* Percursos de circulação;
* Escadas;
* Corredores;
* Quartos;
* Zonas de utilização;
* Grupos de iluminação.

Gerar propostas de localização dos comandos.
Preparar suporte para:

* Comandos simples;
* Comandos a partir de vários locais;
* Reguladores;
* Sensores de presença;
* Temporizadores;
* Sistemas de controlo inteligente.

Associar cada comando aos pontos ou grupos de iluminação correspondentes.
Distinguir a relação lógica de comando do trajecto físico dos cabos.
Verificar se o interruptor permanece acessível quando a porta está aberta.

## 28. ORGANIZAÇÃO AUTOMÁTICA DOS CIRCUITOS

Criar circuitos considerando:

* Tipo de utilização;
* Potência instalada;
* Equipamentos;
* Distribuição espacial;
* Alimentações dedicadas;
* Continuidade de serviço;
* Requisitos de protecção;
* Condições ambientais;
* Comprimentos;
* Equilíbrio de fases, quando aplicável.

Permitir organizar circuitos por:

* Iluminação;
* Tomadas de utilização geral;
* Cozinha;
* Equipamentos específicos;
* Climatização;
* Bombagem;
* Espaços exteriores;
* Serviços comuns;
* Sistemas de emergência;
* Outros grupos configuráveis.

Não estabelecer circuitos exclusivamente com base no número de tomadas.
Permitir personalizar a distribuição e bloquear circuitos definidos manualmente.

## 29. MOTOR DE CÁLCULO ELÉCTRICO

Desenvolver progressivamente um motor de cálculo capaz de analisar:

* Potência instalada;
* Potência prevista;
* Factores de utilização;
* Factores de simultaneidade;
* Correntes de projecto;
* Correntes admissíveis;
* Secções dos condutores;
* Quedas de tensão;
* Comprimentos;
* Condições de instalação;
* Agrupamento de circuitos;
* Temperatura;
* Correntes de curto-circuito;
* Capacidade de corte;
* Coordenação de protecções;
* Protecção contra contactos eléctricos;
* Ligação à terra;
* Equilíbrio de fases;
* Continuidade dos condutores de protecção.

Considerar a regulamentação e os métodos de cálculo aplicáveis.
Seleccionar condutores e equipamentos a partir de bibliotecas com características técnicas verificadas.
Não utilizar tabelas simplificadas de secções e disjuntores como substituto do dimensionamento completo.
Quando não existirem dados da alimentação, instalação ou protecção, identificar as verificações que não podem ser concluídas.
Não apresentar a instalação como electricamente segura apenas porque a modelação geométrica foi concluída.

## 30. QUADROS ELÉCTRICOS

Gerar propostas de localização e organização de quadros eléctricos.
Considerar:

* Distribuição dos circuitos;
* Acessibilidade;
* Espaço disponível;
* Condições ambientais;
* Manutenção;
* Expansão futura;
* Alimentação;
* Separação entre unidades de utilização;
* Serviços comuns;
* Equipamentos de protecção;
* Características dos invólucros.

Preparar a geração automática de:

* Lista de circuitos;
* Mapas de cargas;
* Identificação de protecções;
* Distribuição de fases;
* Esquemas unifilares;
* Lista de componentes;
* Identificação dos circuitos.

Não confundir a disposição conceptual dos componentes com um quadro electricamente dimensionado e validado.

## 31. LIGAÇÃO À TERRA E PROTECÇÕES

Preparar uma arquitectura de suporte para:

* Condutores de protecção;
* Ligações equipotenciais;
* Eléctrodos de terra;
* Sistemas de ligação à terra;
* Dispositivos diferenciais;
* Protecção contra sobreintensidades;
* Protecção contra sobretensões;
* Protecção contra descargas atmosféricas, quando aplicável.

A selecção deverá depender do sistema de alimentação, das características do terreno, das condições de instalação e dos requisitos regulamentares.
Não gerar valores presumidos de resistência de terra.
Identificar ensaios, medições e verificações obrigatórios que não podem ser substituídos pela modelação BIM.

## 32. AUTOLIGHTING — ILUMINAÇÃO AUTOMÁTICA

Gerar propostas de iluminação considerando:

* Função dos compartimentos;
* Área;
* Pé-direito;
* Geometria;
* Mobiliário;
* Postos de trabalho;
* Acabamentos;
* Iluminação natural;
* Características das luminárias;
* Eficiência energética;
* Conforto visual;
* Necessidades de manutenção.

Permitir diferentes estratégias:

* Iluminação geral;
* Iluminação localizada;
* Iluminação decorativa;
* Iluminação de trabalho;
* Iluminação indirecta;
* Iluminação exterior;
* Iluminação de emergência.

Integrar com tectos falsos, sancas, mobiliário e elementos estruturais.
Evitar a colocação de luminárias em posições incompatíveis com vigas, condutas, equipamentos ou sistemas de fixação.

## 33. CÁLCULO LUMINOTÉCNICO

Implementar inicialmente métodos simplificados de estimativa, claramente identificados.
Preparar evolução para análise fotométrica detalhada utilizando:

* Fluxo luminoso;
* Curvas de distribuição luminosa;
* Ficheiros IES;
* Ficheiros LDT;
* Reflectância das superfícies;
* Factores de manutenção;
* Altura de montagem;
* Plano de trabalho;
* Obstáculos;
* Características dos materiais.

Avaliar:

* Iluminância média;
* Iluminância mínima;
* Uniformidade;
* Consumo energético;
* Encandeamento, quando o motor permitir uma avaliação válida.

Não apresentar o método simplificado como uma simulação fotométrica completa.
Permitir integrar motores especializados quando necessário.

## 34. AUTOTELECOM — TELECOMUNICAÇÕES

Preparar suporte para:

* Tomadas de dados;
* Pontos de rede;
* Televisão;
* Fibra óptica;
* Pontos de acesso Wi-Fi;
* Bastidores;
* Caixas;
* Canalizações;
* Intercomunicadores;
* Sistemas de controlo de acessos;
* Outros equipamentos de comunicação.

Considerar a disposição dos postos de trabalho, equipamentos, espaços técnicos e necessidades de expansão.
Garantir afastamentos e compatibilização com redes eléctricas e outras instalações conforme as regras aplicáveis.
Não apresentar estimativas de cobertura Wi-Fi como resultados de uma simulação de radiofrequência sem um motor adequado.

## 35. AUTOHVAC — CLIMATIZAÇÃO E VENTILAÇÃO

Preparar uma extensão para:

* Unidades interiores;
* Unidades exteriores;
* Condutas;
* Grelhas;
* Difusores;
* Tubagens frigoríficas;
* Drenagem de condensados;
* Ventilação mecânica;
* Equipamentos de tratamento de ar.

Considerar:

* Orientação;
* Área;
* Volume;
* Ocupação;
* Ganhos térmicos;
* Envolvente;
* Equipamentos;
* Ventilação;
* Condições climáticas;
* Cargas térmicas.

Não seleccionar equipamentos exclusivamente com base na área do compartimento.
Preparar integração com futuros motores de análise térmica e energética.

## 36. AUTOFIRE — SEGURANÇA CONTRA INCÊNDIOS

Preparar suporte futuro para:

* Detectores;
* Alarmes;
* Botoneiras;
* Extintores;
* Iluminação de emergência;
* Sinalização;
* Redes de incêndio;
* Sistemas de sprinklers;
* Equipamentos de bombagem;
* Reservas de água;
* Outros sistemas aplicáveis.

A necessidade, localização e dimensionamento destes sistemas deverá depender da tipologia, risco, ocupação e regulamentação aplicável.
Não gerar uma solução genérica como prova de conformidade de segurança contra incêndios.
Integrar com o AutoCompliance e exigir revisão especializada.

## 37. AUTOSOLAR — SISTEMAS SOLARES

Preparar suporte futuro para:

* Painéis fotovoltaicos;
* Colectores solares térmicos;
* Inversores;
* Baterias;
* Quadros;
* Protecções;
* Cablagem;
* Tubagens;
* Estruturas de suporte.

Considerar:

* Orientação;
* Inclinação;
* Sombreamento;
* Área disponível;
* Recursos solares;
* Consumo energético;
* Capacidade dos equipamentos;
* Características da ligação à rede;
* Manutenção.

Integrar com AutoStructure para avaliação das cargas e das condições de fixação.
Não dimensionar sistemas exclusivamente pela área disponível na cobertura.

## 38. BIBLIOTECA DE COMPONENTES MEP

Criar uma biblioteca paramétrica reutilizável.
Incluir progressivamente:

* Tubos;
* Curvas;
* Tês;
* Reduções;
* Uniões;
* Válvulas;
* Sifões;
* Colectores;
* Bombas;
* Reservatórios;
* Caixas;
* Tomadas;
* Interruptores;
* Luminárias;
* Cabos;
* Calhas;
* Quadros;
* Equipamentos;
* Suportes;
* Fixações.

Cada componente deverá possuir:

* Identificador;
* Geometria;
* Material;
* Dimensões;
* Conectores;
* Características técnicas;
* Fabricante;
* Referência comercial;
* Requisitos de instalação;
* Espaço de manutenção;
* Preço;
* Unidade comercial;
* Vida útil, quando conhecida.

Permitir bibliotecas genéricas e bibliotecas de fabricantes.
Não inventar características de produtos comerciais.

## 39. GERAÇÃO AUTOMÁTICA DE ACESSÓRIOS

O sistema não deverá representar as redes apenas através de linhas ou cilindros.
Quando dois segmentos necessitarem de ligação, identificar o acessório adequado.
Exemplos:

* Mudança de direcção: curva compatível;
* Ramificação: tê ou outro acessório admissível;
* Mudança de dimensão: redução;
* Ligação entre segmentos: união adequada;
* Necessidade de isolamento: válvula;
* Terminação: componente correspondente.

Considerar:

* Material;
* Diâmetro;
* Tipo de sistema;
* Ângulo;
* Pressão;
* Sentido de fluxo;
* Método de ligação;
* Disponibilidade comercial;
* Requisitos de execução.

Não gerar acessórios inexistentes na biblioteca como produtos efectivamente disponíveis.

## 40. ABERTURAS E PASSAGENS TÉCNICAS

Quando uma instalação necessitar de atravessar uma parede ou laje, gerar uma proposta de passagem.
Representar:

* Localização;
* Dimensões;
* Elemento atravessado;
* Sistema associado;
* Manga ou reserva;
* Folgas;
* Selagem;
* Requisitos de impermeabilização;
* Requisitos corta-fogo, quando aplicáveis;
* Estado de aprovação.

Integrar com AutoStructure e AutoClash.
Distinguir:

* Atravessamento de divisória não resistente;
* Atravessamento de parede resistente;
* Atravessamento de laje;
* Atravessamento de viga;
* Atravessamento de fundação.

Não efectuar automaticamente perfurações ou aberturas em elementos resistentes sem autorização e verificação técnica.
Manter as propostas de abertura como entidades independentes até serem aprovadas.

## 41. COMPATIBILIZAÇÃO ENTRE INSTALAÇÕES

Criar um motor de coordenação espacial que analise todas as redes simultaneamente.
Considerar:

* Espaço disponível;
* Dimensões das instalações;
* Isolamento;
* Suportes;
* Afastamentos;
* Pendentes;
* Raios de curvatura;
* Acessibilidade;
* Manutenção;
* Pé-direito;
* Estrutura;
* Compartimentação.

As prioridades de encaminhamento deverão ser configuráveis.
Redes gravíticas e elementos de grandes dimensões poderão apresentar restrições geométricas mais severas, mas a ordem de geração não deverá ser universal.
Avaliar a viabilidade global antes de consolidar os trajectos.
Evitar que a primeira rede gerada ocupe todo o espaço e impossibilite a instalação das restantes.

## 42. INTEGRAÇÃO COM AUTOCLASH E AUTOAUDIT

Executar verificações de:

* Intersecções físicas;
* Afastamentos;
* Conectividade;
* Equipamentos sem ligação;
* Segmentos isolados;
* Atravessamentos indevidos;
* Pendentes;
* Espaços de manutenção;
* Pé-direito;
* Incompatibilidades entre redes;
* Propriedades técnicas em falta;
* Componentes duplicados;
* Inconsistências documentais.

Quando existir um conflito:

1. Identificar os elementos envolvidos.
2. Determinar as restrições aplicáveis.
3. Consultar elementos bloqueados.
4. Procurar alternativas.
5. Verificar as consequências.
6. Apresentar propostas.
7. Solicitar aprovação quando necessária.
8. Reavaliar as redes afectadas.

Não resolver incompatibilidades através de alterações arbitrárias da estrutura ou arquitectura.

## 43. INTEGRAÇÃO COM O AUTOCORDINATION

Quando o utilizador alterar o projecto, identificar as redes afectadas.
Exemplos:
Deslocamento de uma sanita

* Actualizar o conector;
* Analisar a ligação de abastecimento;
* Analisar a ligação de descarga;
* Verificar a pendente;
* Detectar incompatibilidades;
* Actualizar quantidades;
* Invalidar cálculos afectados.

Deslocamento de uma parede

* Actualizar equipamentos hospedados;
* Verificar tomadas e interruptores;
* Analisar tubagens embutidas;
* Verificar trajectos;
* Preservar elementos bloqueados.

Alteração da altura de um piso

* Actualizar prumadas;
* Reavaliar pressões;
* Reavaliar pendentes;
* Verificar comprimentos;
* Actualizar documentação.

Alteração de um equipamento eléctrico

* Actualizar potência;
* Reavaliar o circuito;
* Identificar verificações necessárias;
* Actualizar medições e orçamento.

Executar actualizações incrementais, sem regenerar todo o edifício quando apenas uma região é afectada.
Preservar decisões e alterações manuais autorizadas.

## 44. INTEGRAÇÃO COM AUTOQUANTITIES E AUTOBUDGET

Extrair automaticamente:

* Comprimentos de tubagens;
* Comprimentos de cabos;
* Comprimentos de condutas;
* Quantidades de acessórios;
* Válvulas;
* Bombas;
* Reservatórios;
* Tomadas;
* Interruptores;
* Luminárias;
* Quadros;
* Caixas;
* Suportes;
* Fixações;
* Isolamentos;
* Trabalhos auxiliares.

Calcular custos com base em:

* Materiais;
* Mão-de-obra;
* Equipamentos;
* Transporte;
* Trabalhos de instalação;
* Ensaios;
* Comissionamento;
* Manutenção.

Distinguir quantidades modeladas de estimativas.
Permitir comparar alternativas de distribuição e avaliar o seu impacto económico.
Não considerar uma alternativa mais económica como tecnicamente superior sem verificar os requisitos de desempenho e segurança.

## 45. OPTIMIZAÇÃO MULTICRITÉRIO

Gerar alternativas que representem diferentes compromissos entre:

* Custo;
* Comprimento das redes;
* Desempenho;
* Consumo energético;
* Facilidade de execução;
* Facilidade de manutenção;
* Durabilidade;
* Complexidade;
* Disponibilidade de materiais;
* Aproveitamento espacial;
* Sustentabilidade.

Aplicar restrições obrigatórias antes de classificar as alternativas.
Permitir apresentar uma fronteira de Pareto quando existirem soluções eficientes com diferentes vantagens.
Explicar por que razão determinada solução foi recomendada.
Quando não existirem dados suficientes para calcular um critério, não inventar classificações ou indicadores.

## 46. COMPARAÇÃO DE ALTERNATIVAS

Apresentar, sempre que existam soluções distintas:

* Alternativa económica;
* Alternativa equilibrada;
* Alternativa orientada para manutenção;
* Alternativa de elevado desempenho.

Para cada alternativa apresentar:

* Modelo tridimensional;
* Comprimentos;
* Número de acessórios;
* Equipamentos;
* Quantidades;
* Custos;
* Espaço ocupado;
* Conflitos;
* Verificações realizadas;
* Verificações pendentes;
* Vantagens;
* Desvantagens.

Permitir guardar alternativas sem modificar o modelo principal.
Permitir aceitar uma rede completa ou componentes seleccionados.

## 47. MOTOR REGULAMENTAR

Integrar com o AutoCompliance.
Organizar regras por:

* País;
* Município;
* Entidade gestora;
* Disciplina;
* Tipologia;
* Norma;
* Versão;
* Campo de aplicação.

Considerar referenciais técnicos reconhecidos, incluindo:

* IEC 60364 para instalações eléctricas de baixa tensão;
* EN 806 para instalações de água destinada ao consumo humano;
* EN 1717 para protecção contra contaminação por refluxo;
* EN 12056 para sistemas gravíticos de drenagem no interior dos edifícios;
* Outros referenciais pertinentes.

Para Cabo Verde, identificar e implementar as disposições nacionais aplicáveis, incluindo o enquadramento das instalações eléctricas de baixa tensão, água e saneamento e requisitos das entidades gestoras.
Confirmar as versões vigentes e a aplicabilidade de cada disposição.
Não assumir que a regulamentação portuguesa ou europeia é automaticamente obrigatória em Cabo Verde.
Cada regra deverá possuir fonte, versão, unidade, condições de aplicação, fórmula, critérios de aceitação e limitações.

## 48. MODOS DE UTILIZAÇÃO

Disponibilizar quatro modos.
Modo manual assistido
O utilizador define os trajectos e o sistema auxilia na modelação, conectividade e verificação.
Modo automático
O utilizador define a intenção, os equipamentos e os pontos principais. O sistema gera propostas de redes.
Modo híbrido
O utilizador fixa determinados segmentos e o sistema completa as restantes ligações.
Modo optimização
O sistema compara soluções existentes e procura alternativas tecnicamente admissíveis.
Em todos os modos, preservar os elementos bloqueados e exigir aprovação para decisões críticas.

## 49. EDIÇÃO PARAMÉTRICA

Permitir:

* Mover equipamentos;
* Alterar trajectos;
* Alterar níveis;
* Alterar materiais;
* Alterar diâmetros;
* Alterar secções;
* Adicionar acessórios;
* Eliminar segmentos;
* Alterar conectores;
* Reorganizar circuitos;
* Bloquear componentes;
* Bloquear trajectos;
* Regenerar uma região;
* Regenerar um piso;
* Regenerar uma rede.

Manter a conectividade durante a edição sempre que tecnicamente possível.
Quando uma alteração produzir desconexões, indicar explicitamente os pontos afectados.
Invalidar os cálculos dependentes de propriedades modificadas.

## 50. DOCUMENTAÇÃO AUTOMÁTICA

Integrar com AutoDimension, AutoAnnotation e AutoLayout.
Gerar progressivamente:

* Plantas de água fria;
* Plantas de água quente;
* Plantas de águas residuais;
* Plantas de ventilação sanitária;
* Plantas de águas pluviais;
* Plantas de tomadas;
* Plantas de iluminação;
* Plantas de circuitos;
* Plantas de telecomunicações;
* Plantas de climatização;
* Cortes técnicos;
* Pormenores;
* Esquemas verticais;
* Esquemas hidráulicos;
* Esquemas unifilares;
* Isometrias;
* Mapas de equipamentos;
* Mapas de tubagens;
* Mapas de circuitos;
* Mapas de cargas;
* Memórias de cálculo;
* Memórias descritivas;
* Medições;
* Orçamentos.

Permitir configurar símbolos, cores, espessuras de linha, unidades, escalas e identificação das redes.
Manter as representações associadas ao modelo BIM.

## 51. INTEROPERABILIDADE BIM E IFC

Preparar suporte para as entidades compatíveis com a versão IFC utilizada pelo ArqSynth, incluindo:

* `IfcDistributionSystem`
* `IfcDistributionPort`
* `IfcRelConnectsPorts`
* `IfcPipeSegment`
* `IfcPipeFitting`
* `IfcValve`
* `IfcPump`
* `IfcSanitaryTerminal`
* `IfcTank`
* `IfcCableSegment`
* `IfcCableCarrierSegment`
* `IfcOutlet`
* `IfcSwitchingDevice`
* `IfcLightFixture`
* `IfcElectricDistributionBoard`
* `IfcDistributionCircuit`
* `IfcDuctSegment`
* `IfcDuctFitting`

Preservar propriedades, identificadores, relações, sistemas e conectividade.
Preparar exportação IFC, DWG, DXF, PDF, XLSX, CSV e JSON conforme os formatos suportados.
Avaliar interfaces com motores de cálculo especializados.
Não garantir interoperabilidade integral sem testes de importação e exportação.

## 52. ESTADOS DE DESENVOLVIMENTO E VALIDAÇÃO

Cada rede deverá possuir um estado claramente identificável:

* Conceptual;
* Trajecto preliminar;
* Modelada;
* Conectividade verificada;
* Pré-dimensionada;
* Analisada;
* Verificações pendentes;
* Verificada pelo motor implementado;
* Revista pelo técnico responsável;
* Aprovada pelo responsável técnico.

Separar o estado da geometria, o estado do cálculo e o estado da aprovação.
Uma rede sem colisões não é necessariamente uma rede correctamente dimensionada.
Uma rede dimensionada não é necessariamente uma instalação executada e ensaiada.

## 53. INTERFACE E VISUALIZAÇÃO

Criar um painel permanente denominado MEP Center.
Apresentar:

* Redes existentes;
* Equipamentos ligados;
* Equipamentos por ligar;
* Trajectos gerados;
* Comprimentos;
* Conflitos;
* Verificações pendentes;
* Resultados de cálculo;
* Custos;
* Estado de desenvolvimento.

Permitir visualização por:

* Disciplina;
* Tipo de rede;
* Piso;
* Compartimento;
* Sistema;
* Circuito;
* Diâmetro;
* Material;
* Estado de validação.

Permitir ocultar, isolar e tornar transparentes determinados elementos.
Criar representações temporárias de:

* Sentido de fluxo;
* Pressões;
* Caudais;
* Pendentes;
* Quedas de tensão;
* Cargas;
* Conectividade;
* Conflitos;
* Equipamentos desconectados.

Não apresentar mapas de resultados quando o cálculo correspondente não tiver sido executado.

## 54. ARQUITECTURA MODULAR DO SOFTWARE

Adaptar os seguintes serviços ao código existente:

* `MEPIntentEngine`
* `MEPBuildingAnalyzer`
* `MEPConnectorRegistry`
* `MEPNetworkGraph`
* `MEPComponentLibrary`
* `TechnicalZoneMapper`
* `MEPRoutingEngine`
* `VerticalShaftOptimizer`
* `WaterSupplyEngine`
* `HydraulicCalculationEngine`
* `WastewaterEngine`
* `GravityRoutingEngine`
* `SanitaryVentilationEngine`
* `StormwaterEngine`
* `WaterStorageEngine`
* `PumpSelectionEngine`
* `ElectricalLayoutEngine`
* `ElectricalCircuitEngine`
* `ElectricalCalculationEngine`
* `LightingLayoutEngine`
* `PhotometricAnalysisAdapter`
* `MEPFittingGenerator`
* `MEPOpeningRequestEngine`
* `MEPClashIntegration`
* `MEPCostIntegration`
* `MEPOptimizationEngine`
* `MEPDocumentationEngine`
* `MEPValidationEngine`
* `MEPExportEngine`

Cada módulo deverá possuir responsabilidades, contratos de entrada e saída, documentação e testes.
Evitar implementar várias versões independentes do mesmo motor de trajectos ou conectividade.

## 55. DESEMPENHO

Garantir funcionamento em edifícios com múltiplos pisos e milhares de componentes.
Implementar:

* Índices espaciais;
* Actualização incremental;
* Cache de trajectos;
* Cache de geometria;
* Processamento por região;
* Pesquisa hierárquica;
* Limites de processamento;
* Cancelamento de operações;
* Processamento paralelo quando seguro.

Não reconstruir todas as redes sempre que um equipamento for deslocado.
Durante operações interactivas, utilizar representações simplificadas quando necessário.
Regenerar a geometria detalhada após confirmação das alterações.

## 56. CENÁRIOS DE TESTE OBRIGATÓRIOS

Criar projectos de referência para testar:

1. Moradia unifamiliar com cozinha e instalações sanitárias.
2. Edifício habitacional de vários pisos.
3. Edifício com estacionamento na cave.
4. Escola.
5. Clínica.
6. Armazém.
7. Edifício comercial.
8. Edifício com abastecimento por reservatório elevado.
9. Edifício com reservatório inferior e bombagem.
10. Edifício sem ligação pública de saneamento definida.
11. Rede com percurso gravítico inviável.
12. Tubagem a interferir com uma viga.
13. Equipamento sem conector.
14. Rede com ligações incompatíveis.
15. Circuito eléctrico com dados insuficientes.
16. Alteração de posição de uma sanita.
17. Alteração de um quadro eléctrico.
18. Alteração de um nível.
19. Alteração da potência de um equipamento.
20. Conflitos entre instalações em tectos falsos.
21. Equipamento bloqueado pelo utilizador.
22. Alteração do orçamento após regeneração.
23. Exportação e reimportação IFC.
24. Desfazer e refazer alterações.
25. Projecto com milhares de componentes.
26. Tentativa de ligação entre redes potáveis e não potáveis.
27. Falha do algoritmo em encontrar um trajecto admissível.
28. Verificação de resultados desactualizados após alteração do modelo.

Validar os motores de cálculo através de exemplos analíticos, casos de referência e comparação com ferramentas especializadas.
Não considerar uma funcionalidade concluída apenas porque produz um desenho visualmente correcto.

## 57. IMPLEMENTAÇÃO POR FASES


### FASE 1 — Infraestrutura universal MEP


* Conectores;
* Grafos de redes;
* Biblioteca de componentes;
* Zonas técnicas;
* Motor de trajectos;
* Edição paramétrica;
* Integração com AutoCoordination;
* Integração com AutoClash.


### FASE 2 — Redes hidráulicas e sanitárias


* Reconhecimento de equipamentos;
* Água fria;
* Água quente;
* Ramais;
* Prumadas;
* Drenagem gravítica;
* Acessórios;
* Verificação de conectividade;
* Plantas e esquemas.


### FASE 3 — Instalações eléctricas e iluminação


* Tomadas;
* Interruptores;
* Luminárias;
* Quadros;
* Circuitos;
* Canalizações;
* Identificação de equipamentos;
* Esquemas unifilares preliminares.


### FASE 4 — Motores de cálculo


* Dimensionamento hidráulico;
* Análise de pressões;
* Bombagem;
* Drenagem;
* Cálculo eléctrico;
* Verificações de segurança;
* Análise luminotécnica.

Validar cada motor antes de disponibilizar resultados como verificações técnicas.

### FASE 5 — Coordenação e optimização avançada


* Optimização simultânea das redes;
* Comparação de alternativas;
* Medições;
* Orçamentos;
* Análise económica;
* Listas de materiais;
* Documentação detalhada.


### FASE 6 — Especialidades complementares


* Telecomunicações;
* AVAC;
* Segurança contra incêndios;
* Energia solar;
* Redes de gás;
* Sistemas inteligentes;
* Outras instalações.


## 58. INSTRUÇÕES PARA A IMPLEMENTAÇÃO NO REPOSITÓRIO

Antes de alterar o código:

1. Analisar a arquitectura actual do ArqSynth BIM & CAD.
2. Inventariar as entidades e componentes existentes.
3. Identificar ferramentas de instalações já desenvolvidas.
4. Verificar a biblioteca de equipamentos.
5. Verificar a implementação do AutoCoordination.
6. Verificar a implementação do AutoClash e AutoAudit.
7. Identificar mecanismos geométricos reutilizáveis.
8. Avaliar formatos de persistência e exportação.
9. Identificar limitações técnicas.
10. Elaborar um plano de implementação.

Implementar prioritariamente a Fase 1 e uma primeira versão funcional da geração de redes de abastecimento, drenagem e instalações eléctricas.
Durante a implementação:

* Não eliminar funcionalidades existentes.
* Não duplicar motores geométricos.
* Não criar botões sem funcionalidade.
* Não inventar resultados de cálculo.
* Não inventar dados técnicos de materiais.
* Não utilizar IA para cálculos determinísticos.
* Não modificar elementos críticos sem autorização.
* Não apresentar soluções conceptuais como verificadas.
* Não introduzir dependências desnecessárias.
* Criar testes unitários e de integração.
* Executar os testes disponíveis.
* Corrigir regressões.
* Documentar algoritmos, fórmulas e regras.
* Garantir persistência das redes.
* Identificar funcionalidades concluídas e pendentes.

Quando determinado motor de cálculo ainda não estiver implementado, permitir apenas modelação ou pré-dimensionamento dentro dos limites efectivamente suportados.

## 59. RESULTADO ESPERADO

O AutoMEP deverá transformar a concepção das instalações técnicas num processo integrado, automatizado, coordenado e optimizável.
O arquitecto deverá poder desenvolver a arquitectura, distribuir mobiliário e equipamentos e solicitar a geração automática das instalações necessárias.
O sistema deverá reconhecer os equipamentos, identificar pontos de ligação, propor trajectos, gerar componentes, detectar conflitos, apresentar alternativas, calcular quantidades e preparar documentação.
Os profissionais responsáveis deverão poder editar, analisar, verificar e aprovar as soluções.
A inteligência artificial deverá permanecer opcional.
Os algoritmos determinísticos, a geometria computacional, os grafos, as regras técnicas e os motores de cálculo constituirão o núcleo do AutoMEP.
Princípio fundamental: não desenhar cada instalação individualmente, mas definir a intenção, reconhecer as necessidades do edifício e gerar redes tecnicamente coerentes e coordenadas.
