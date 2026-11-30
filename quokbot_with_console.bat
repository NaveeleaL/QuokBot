@echo off
rem Startet QuokBot MIT Konsolenfenster (zum Befehle tippen oder zur Fehlersuche).
title QuokBot
cd /d "%~dp0"
set QUOKBOT_BAT=1
:start
where py >nul 2>nul
if %errorlevel%==0 (py quokbot.py %*) else (python quokbot.py %*)
if %errorlevel%==3 goto start
if %errorlevel%==4 exit /b
pause
