@echo off
rem Diz se o ArqSynth BIM pode correr diretamente no Windows (cada biblioteca, e uma parede com porta de teste).
rem Nao altera nada no computador.
cd /d "%~dp0"
".venv\Scripts\python.exe" -W ignore scripts\verificar_windows.py
echo.
pause
