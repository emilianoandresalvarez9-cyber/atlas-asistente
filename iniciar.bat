@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Atlas
set PYTHONUTF8=1
if not exist ".venv\Scripts\python.exe" (
  echo Atlas no esta instalado todavia. Ejecuta instalar.bat primero.
  pause
  exit /b 1
)
.venv\Scripts\python.exe -m atlas %*
pause
