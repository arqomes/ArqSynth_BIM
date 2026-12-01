@echo off
rem Instala o ArqSynth BIM nesta pasta: o Python do programa (.venv), as bibliotecas e os atalhos.
rem Veja LEIA-ME.txt. Correr outra vez repara uma instalacao.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar\instalar.ps1"
