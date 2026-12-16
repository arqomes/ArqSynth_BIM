# Verificar a 0.721 — editor do modelo da ficha e código QR

Guardado a 2026-12-16 para o dono verificar mais tarde.

## Antes de começar

- No GitHub Desktop, carregar em **«Push origin»** (a versão já está gravada).
- No outro computador, instalar uma vez a biblioteca dos códigos QR (sem ela as fichas saem sem QR):

```powershell
.venv\Scripts\python.exe -m pip install segno==1.6.6
```

## Passos

1. Abrir o programa com «ArqSynth BIM - Windows.bat» e abrir um projeto com instalações sanitárias com bancadas.
2. Na barra da esquerda, clicar no ícone **Automação**.
3. Escolher a automação dos mapas visuais das bancadas; em **«Modelo da ficha»** escolher **«Ficha de fabrico»** e
   gerar.
4. No navegador, aba **Folhas**, fazer duplo clique numa das fichas novas.
5. Confirmar que no canto superior direito do cabeçalho aparece um pequeno quadrado — o código QR.
6. Na barra de parâmetros, por cima da folha, clicar em **«Editar modelo da ficha…»**: aparecem caixas azuis sobre
   cada bloco.
7. Experimentar: arrastar uma caixa, puxar um canto de outra, **«Acrescentar»** um bloco de texto, clicar numa caixa e
   carregar em Delete, Ctrl+Z para desfazer.
8. Clicar em **«Concluir»**: a ficha redesenha-se com o novo arranjo. Ctrl+Z na janela principal volta ao que estava.
9. Ler o QR com a câmara do telemóvel (no ecrã ou impresso): deve mostrar o projeto, o mapa, o código, a descrição,
   as medidas e o material da peça.

## O que dizer se algo falhar

O número do passo e, se possível, uma captura do ecrã.
