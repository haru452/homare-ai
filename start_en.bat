@echo off
rem Start Homare in English (you can also double-click this file)
cd /d "%~dp0"
.venv\Scripts\python -m vtuber.main --lang en %*
pause
