@echo off
rem Abre o ArqSynth BIM (depois de instalado com "Instalar ArqSynth BIM.bat").
rem Erros ficam em %LOCALAPPDATA%\ArqSynth BIM\arqbim.log
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    echo O ArqSynth BIM ainda nao esta instalado nesta pasta.
    echo Faca duplo clique em "Instalar ArqSynth BIM.bat".
    pause
    exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" -m arqbim %*
