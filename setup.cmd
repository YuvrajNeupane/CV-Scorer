@echo off
rem Finds Python, then runs scripts\setup.py, which does the rest.
setlocal
title CV Scorer setup
cd /d "%~dp0"
set "RESULT=1"
rem Without this, newer versions of "py" can install Python without asking.
set "PYTHON_MANAGER_AUTOMATIC_INSTALL=false"

if not exist "scripts\setup.py" goto not_unzipped
call :find_python
if defined PYTHON goto run

echo CV Scorer needs Python 3.12, 3.13, 3.14 or 3.15 (64-bit), which was not found.
echo Python is free and runs the part of CV Scorer that reads and scores your CV.
echo.
where winget >nul 2>nul
if errorlevel 1 goto no_python
echo Windows can install Python 3.13 for your account now. This does not change
echo any Python that you already have.
choice /c YN /m "Install Python 3.13"
if errorlevel 2 goto no_python
winget install --exact --id Python.Python.3.13 --source winget --scope user
call :find_python
if defined PYTHON goto run

:no_python
echo.
echo To install it yourself, get Python 3.13 from https://www.python.org/downloads/
echo Then open setup.cmd again.
goto end

:not_unzipped
echo Some files are missing. If you opened this from inside the ZIP file, close it,
echo right-click the ZIP file and select Extract All. Then open setup.cmd again.
goto end

:run
%PYTHON% scripts\setup.py
set "RESULT=%ERRORLEVEL%"

:end
echo.
pause
exit /b %RESULT%

:find_python
set "PYTHON="
call :try py -3.13
call :try py -3.14
call :try py -3.12
call :try py -3.15
call :try python
call :try "%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
exit /b

:try
if defined PYTHON exit /b
%* -c "import sys; sys.exit(not ((3, 12) <= sys.version_info[:2] <= (3, 15) and sys.maxsize > 2**32))" >nul 2>nul
if not errorlevel 1 set PYTHON=%*
exit /b
