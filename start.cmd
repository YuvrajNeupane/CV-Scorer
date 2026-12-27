@echo off
rem Starts the server and opens the panel. Close the window to stop the server.
setlocal
title CV Scorer
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto not_set_up
".venv\Scripts\python.exe" scripts\start.py
if errorlevel 1 pause
exit /b

:not_set_up
echo CV Scorer is not set up yet. Open setup.cmd first.
echo.
pause
exit /b 1
