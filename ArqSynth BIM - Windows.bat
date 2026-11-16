@echo off
rem Abre o ArqSynth BIM diretamente no Windows (o Python de .venv), sem o Linux do Windows (WSL): as janelas e a
rem tela 3D respondem mais depressa (medido em 2026-11-16: 19 ms ate ao ecra, contra 58 ms pelo WSL).
rem Se o Smart App Control do Windows bloquear uma biblioteca do IfcOpenShell, este arranque avisa e abre pelo WSL
rem (ArqSynth BIM.bat). Verificar: "ArqSynth BIM - verificar Windows.bat".
rem Erros ficam em %LOCALAPPDATA%\ArqSynth BIM\arqbim.log
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Falta o Python do programa em .venv: abra pelo "ArqSynth BIM.bat".
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -c "import ifcopenshell.geom, manifold3d" 2>nul
if errorlevel 1 (
    echo O Windows bloqueou uma biblioteca do programa ^(Smart App Control^).
    echo A abrir pelo Linux do Windows, como antes...
    call "%~dp0ArqSynth BIM.bat"
    exit /b 0
)
start "" ".venv\Scripts\pythonw.exe" -m arqbim %*
