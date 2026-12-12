@echo off
rem Start Homare in Japanese (you can also double-click this file)
cd /d "%~dp0"
.venv\Scripts\python -m vtuber.main --lang ja %*
pause
