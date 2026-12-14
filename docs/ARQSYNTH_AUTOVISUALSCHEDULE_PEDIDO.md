# Pedido do dono — AutoVisualSchedule (2026-12-14)

Texto do pedido tal como chegou, guardado para não se perder (a primeira vez perdeu-se num erro da sessão). A
especificação técnica e o estado estão em `ARQSYNTH_AUTOVISUALSCHEDULE.md`.

Resumo das 29 secções:

1. Contexto — módulo «AutoVisualSchedule — Mapas Visuais e Informativos de Componentes» na aba Automação:
   levantamento, medição, classificação, representação gráfica e documentação de qualquer elemento; catálogos,
   fichas técnicas, mapas de componentes, consulta de preços, fichas de fabrico e de instalação. Determinístico,
   local, sem IA.
2. Integração — extensão de AutoSchedules, AutoViews, AutoDimension, AutoAnnotation, AutoSheet e AutoPublish; não
   duplicar motores de geometria, cotagem ou paginação; preservar a Concepção.
3. Interface — grupo AutoVisualSchedule com 13 comandos (gerar mapa visual, ficha individual, catálogo, mapa de
   fabrico, de instalação, para fornecedor, consulta de preços, vistas explodidas, agrupar, comparar, atualizar,
   configurar modelos, exportar) e «Gerar ficha visual» no menu do botão direito de um elemento.
4. Categorias — motor universal com perfis por categoria (bancadas, armários, mobiliário, portas, janelas,
   sanitários, equipamentos, vidros, espelhos, guardas, corrimãos, escadas, rampas, pilares, vigas, aço, perfis,
   revestimentos, painéis, carpintarias, serralharias, luminárias, vegetação, decorativos, personalizados,
   conjuntos, assemblagens, famílias).
5. Seleção — elemento(s), categoria, família, tipo, compartimento(s), piso(s), edifício, bloco, disciplina,
   propriedade, material, classificação, região; filtros combinados (ex.: bancadas das instalações sanitárias dos
   pisos 1 a 5 sem as das cozinhas); pré-visualização dos elementos encontrados.
6. Propriedades — identificador, código, nome, categoria, família, tipo, dimensões, área, volume, peso, material,
   acabamento, cor, fabricante, referência, quantidade, localização, orientação, altura de instalação, preço,
   observações, personalizadas; origem de cada valor (modelo / calculada / manual / documentação / não disponível);
   não inventar; completar na interface.
7. Dimensões — reais, no referencial próprio do elemento (não a caixa global); exteriores, interiores, instalação,
   componentes, recortes, funcionais, fabrico (só quando há dados; dizer a limitação).
8. Vistas — isométrica, 3D, planta, inferior, alçados (frente, trás, lados), cortes, pormenores, explodida,
   localização; orientação principal automática, frente escolhida pelo utilizador; vistas isoladas da geometria real.
9. Apresentação — estilos (técnico, linhas ocultas, monocromático, sombreado, materiais, render simples,
   transparência, axonometria, explodida); fundo, espessuras, sombras, cores, enquadramento, resolução, escala,
   margens, detalhe; enquadramento à medida do componente.
10. Cotagem — AutoDimension nas vistas; perfis de cotagem por categoria (bancadas, armários…); não deduzir
    pormenores.
11. Vista explodida — só peças reais; decomposição proposta fica «proposta» até validada.
12. Agrupamento — assinaturas geométricas, tolerâncias, idênticos / mesmo tipo / semelhantes / materiais diferentes /
    espelhados / alterados; espelhados não se juntam quando a orientação conta; código, quantidade, instâncias,
    pisos, compartimentos, diferenças.
13. Numeração — BC-001, ARM-001, P-001…; prefixos por bloco/piso/disciplina; códigos preservados; sem renumerar.
14. Localização — projeto, bloco, piso, compartimento, zona, código, coordenadas, planta de localização com o
    elemento destacado; navegar mapa ↔ modelo.
15. Modelos de fichas — editor visual (logótipo, cabeçalho, campos dinâmicos, vistas, tabelas, QR, revisões…);
    modelos reutilizáveis (catálogo, cliente, consulta de preços, carpintarias, serralharias, bancadas, vãos, ficha
    técnica, fabrico, instalação, manutenção, personalizado).
16. Níveis — 1 Visual (cliente), 2 Informativo (fornecedor), 3 Técnico (empreiteiro), 4 Fabrico (só com
    informação definida e validada; dizer o que falta).
17. AutoFabrication (futuro) — listas de corte, nesting, etiquetas…; nunca instruções definitivas sem dados;
    aprovação antes de exportar para fabrico.
18. Mapas coletivos — ordenação por categoria, tipo, material, piso…; composições (uma/duas fichas por página,
    grelha, catálogo, tabela com imagens, álbum, contínuo, folha grande); AutoSheet; não partir uma ficha.
19. Consulta de preços — perfil próprio; PDF e Excel; só os elementos de cada fornecedor; sem dados privados.
20. Associação — fichas ligadas aos elementos; atualizar só o afetado; preservar notas manuais; não duplicar;
    publicadas = versões históricas; nunca mudar em silêncio uma ficha enviada.
21. Comparar revisões — antes/depois, relatório, o que precisa de nova consulta.
22. Exportação — PDF, PNG, JPEG, SVG, DWG, DXF, XLSX, CSV, HTML, IFC, GLB, catálogo ArqSynth; nomes como
    BC-001_IS_SUITE.pdf, MAPA_BANCADAS_REV01.pdf.
23. ArqSynth Presentation — reutilizar modelos isolados, imagens, fichas; catálogos 3D interativos (opcional).
24. Integração com AutoFurnishing, AutoFinishing, AutoDimension, AutoAnnotation, AutoViews, AutoSchedules,
    AutoSheet, AutoCheck, AutoPublish, AutoFlows (fluxo de exemplo em 13 passos).
25. IA opcional — instrução em linguagem natural → fluxo de comandos; cálculo sempre local; guardar e repetir sem IA.
26. Verificação — sem código, dimensões inválidas, propriedades em falta, materiais desconhecidos, códigos
    duplicados, fichas desatualizadas, informação insuficiente para fabrico…; erros/avisos/recomendações/informação;
    observações automáticas configuráveis («Confirmar dimensões em obra antes do fabrico»…).
27. Testes — bancadas retangulares, em L, com recortes, rodadas, espelhadas, armários compostos, importados,
    irregulares, curvos, repetidos, semelhantes, materiais diferentes, vistas, explodidas, extração, agrupamento,
    numeração, localização, alterações, atualização, revisões, paginação, exportação, offline, reexecução.
28. Fases — 1 extração; 2 representação visual; 3 mapas e fichas; 4 atualização e publicação; 5 compostos;
    6 fabrico; 7 integração avançada.
29. Instrução final — atualizar o roteiro; criar `ARQSYNTH_AUTOVISUALSCHEDULE.md`; analisar o código antes;
    começar pelo caso completo das **bancadas das instalações sanitárias** (identificar, dimensões reais, materiais,
    localização, agrupar, quantidades, vistas 3D, plantas e alçados cotados, fichas, paginar, PDF, atualizar após
    alterações); depois armários, portas, janelas, mobiliário, serralharias e o resto. Princípio: qualquer elemento
    modelado pode transformar-se num documento visual, informativo, técnico e quantificável.
