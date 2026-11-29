@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Atlas
.venv\Scripts\python.exe -m atlas %*
pause
