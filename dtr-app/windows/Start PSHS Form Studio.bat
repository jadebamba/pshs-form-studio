@echo off
setlocal enabledelayedexpansion
title PSHS Form Studio
cd /d "%~dp0.."

echo.
echo   PSHS Form Studio
echo   ------------------------------------------------------------
echo.

rem ---- find Python 3 -------------------------------------------------------
set "PY="
for %%C in (py python python3) do (
    if not defined PY (
        %%C -c "import sys; raise SystemExit(0 if sys.version_info>=(3,9) else 1)" >nul 2>&1
        if not errorlevel 1 set "PY=%%C"
    )
)
if not defined PY (
    echo   Python 3.9 or newer is required.
    echo   Install it from https://www.python.org/downloads/windows/
    echo   and tick "Add python.exe to PATH" during setup.
    echo.
    pause
    exit /b 1
)

rem ---- a private copy of the libraries, created once ----------------------
if not exist ".venv\Scripts\python.exe" (
    echo   Setting things up the first time - this takes a minute...
    %PY% -m venv .venv
)
set "VPY=.venv\Scripts\python.exe"

"%VPY%" -c "import pypdf" >nul 2>&1
if errorlevel 1 (
    echo   Installing the PDF library...
    "%VPY%" -m pip install --upgrade pip --quiet
    "%VPY%" -m pip install -r requirements.txt --quiet
)
"%VPY%" -c "import pymupdf" >nul 2>&1
if errorlevel 1 (
    echo   Installing the page preview library - optional, the preview still works...
    "%VPY%" -m pip install pymupdf --quiet
)

echo   Starting...
echo.
"%VPY%" server.py --no-browser
if errorlevel 1 (
    echo.
    echo   Something went wrong. The message above says what.
    pause
)
