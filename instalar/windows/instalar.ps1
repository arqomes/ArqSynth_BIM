# Instala o ArqSynth BIM nesta pasta (Windows 10 ou 11, 64 bits): o Python do programa na pasta .venv, as
# bibliotecas nas versoes exatas de requirements-lock.txt, e os atalhos no Ambiente de Trabalho e no menu Iniciar.
# Corre a partir de «Instalar ArqSynth BIM.bat», na raiz da pasta. Fora desta pasta so cria os dois atalhos e, se
# o utilizador disser que sim, instala o Python 3.13 pelo winget (so para este utilizador).
# Correr outra vez repara uma instalacao (as bibliotecas que ja estao certas ficam).

# ARQSYNTH_TESTE=1 (os testes da release): sem atalhos, sem perguntas, sem esperar pelo Enter no fim.

$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $root
$Host.UI.RawUI.WindowTitle = 'ArqSynth BIM - instalação'
$test = [bool]$env:ARQSYNTH_TESTE

function Wait-Enter {
    if (-not $test) { Read-Host 'Carregue em Enter para fechar' | Out-Null }
}

function Stop-Install($text) {
    Write-Host ''
    Write-Host $text -ForegroundColor Red
    Write-Host ''
    Wait-Enter
    exit 1
}

function Find-Python {
    # o lançador «py» do python.org, com a versão pedida
    foreach ($v in '3.13', '3.12') {
        if (Get-Command py -ErrorAction SilentlyContinue) {
            $exe = & py "-$v" -c 'import sys, struct; print(sys.executable if struct.calcsize("P") == 8 else "")' 2>$null
            if ($LASTEXITCODE -eq 0 -and $exe) { return ($exe | Select-Object -First 1).Trim() }
        }
    }
    # um python no PATH (não o atalho da Microsoft Store, que só abre a loja)
    foreach ($name in 'python', 'python3') {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if ($cmd -and $cmd.Source -notlike '*WindowsApps*') {
            $ver = & $cmd.Source -c 'import sys, struct; print("%d.%d-%d" % (sys.version_info[0], sys.version_info[1], struct.calcsize("P") * 8))' 2>$null
            if ($ver -in '3.13-64', '3.12-64') { return $cmd.Source }
        }
    }
    # o do winget / python.org, instalado só para este utilizador
    foreach ($v in '313', '312') {
        $guess = Join-Path $env:LOCALAPPDATA "Programs\Python\Python$v\python.exe"
        if (Test-Path $guess) { return $guess }
    }
    return $null
}

Write-Host ''
Write-Host 'ArqSynth BIM - instalação' -ForegroundColor Cyan
Write-Host "Pasta: $root"
Write-Host ''

# 1. o Python
$py = Find-Python
if (-not $py) {
    Write-Host 'Não encontrei o Python 3.13 (ou 3.12) de 64 bits neste computador.'
    if (-not $test -and (Get-Command winget -ErrorAction SilentlyContinue)) {
        $answer = Read-Host 'Instalar agora o Python 3.13 com o winget da Microsoft (cerca de 30 MB)? [S/N]'
        if ($answer -match '^[sSyY]') {
            winget install --id Python.Python.3.13 --exact --scope user --source winget
            $py = Find-Python
        }
    }
    if (-not $py) {
        Stop-Install ('Instale o Python 3.13 de 64 bits a partir de https://www.python.org/downloads/ ' +
                      '(marque «Add python.exe to PATH») e volte a fazer duplo clique em «Instalar ArqSynth BIM.bat».')
    }
}
Write-Host "Python: $py"

# 2. o Python do programa, nesta pasta — num caminho que o Windows aguente: as bibliotecas (o Qt) têm ficheiros
# 170 caracteres abaixo de .venv, e o Windows não passa dos 260 sem os «caminhos longos» ligados
$MOST = 85
$venvDir = Join-Path $root '.venv'
$longPaths = (Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem' -Name LongPathsEnabled `
              -ErrorAction SilentlyContinue).LongPathsEnabled -eq 1
$tooLong = 'O caminho desta pasta é comprido demais para o Windows ({0} caracteres; o máximo é {1}). ' +
           'Mova a pasta «{2}» para um sítio curto, por exemplo C:\ArqSynth BIM, e volte a fazer duplo clique em ' +
           '«Instalar ArqSynth BIM.bat».'
if (-not $longPaths -and $venvDir.Length -gt $MOST) {
    Stop-Install ($tooLong -f $venvDir.Length, $MOST, $root)
}
$venvPy = Join-Path $venvDir 'Scripts\python.exe'
if (-not (Test-Path $venvPy)) {
    Write-Host 'A criar o Python do programa (pasta .venv)...'
    & $py -m venv (Join-Path $root '.venv')
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $venvPy)) { Stop-Install 'Não consegui criar a pasta .venv.' }
}

# 3. as bibliotecas
Write-Host ''
Write-Host 'A instalar as bibliotecas do programa: cerca de 400 MB descarregados do PyPI (o repositório oficial do'
Write-Host 'Python). Pode demorar alguns minutos.'
Write-Host ''
& $venvPy -m pip install --disable-pip-version-check --upgrade pip
$log = Join-Path $env:TEMP 'arqsynth-bim-instalar.txt'
& $venvPy -m pip install --disable-pip-version-check --no-deps -r (Join-Path $root 'requirements-lock.txt') 2>&1 |
    Tee-Object -FilePath $log | ForEach-Object { "$_" }
if ($LASTEXITCODE -ne 0) {
    if (Select-String -Path $log -Pattern 'WinError 206|too long' -Quiet) {
        Stop-Install ($tooLong -f $venvDir.Length, $MOST, $root)
    }
    Stop-Install ('A instalação das bibliotecas falhou: veja as mensagens acima (sem internet? sem espaço no disco?). ' +
                  'Volte a fazer duplo clique em «Instalar ArqSynth BIM.bat».')
}

# 4. o Windows deixa-as carregar?
Write-Host ''
Write-Host 'A verificar...'
& $venvPy -c 'import ifcopenshell.geom, manifold3d, PySide6.QtWidgets, wgpu, pygfx' 2>$null
if ($LASTEXITCODE -ne 0) {
    Stop-Install ('As bibliotecas foram instaladas, mas o Windows não as deixa carregar. Normalmente é o ' +
                  '«Controlo Inteligente de Aplicações» (Smart App Control), que bloqueia bibliotecas sem assinatura. ' +
                  'Veja em LEIA-ME.txt o que fazer.')
}

# 5. os atalhos
$pythonw = Join-Path $root '.venv\Scripts\pythonw.exe'
$icon = Join-Path $root 'instalar\arqsynth-bim.ico'
$shell = New-Object -ComObject WScript.Shell
$folders = if ($test) { @() } else { @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs')) }
foreach ($folder in $folders) {
    if (-not $folder) { continue }
    $link = $shell.CreateShortcut((Join-Path $folder 'ArqSynth BIM.lnk'))
    $link.TargetPath = $pythonw
    $link.Arguments = '-m arqbim'
    $link.WorkingDirectory = $root
    $link.Description = 'ArqSynth BIM'
    if (Test-Path $icon) { $link.IconLocation = $icon }
    $link.Save()
}

Write-Host ''
Write-Host 'Pronto. O ArqSynth BIM abre pelo atalho «ArqSynth BIM» no Ambiente de Trabalho ou no menu Iniciar' -ForegroundColor Green
Write-Host '(ou com duplo clique em «ArqSynth BIM.bat», nesta pasta).' -ForegroundColor Green
Write-Host ''
Wait-Enter
