@echo off
setlocal
title Build PSHS Form Studio.exe
cd /d "%~dp0.."
echo This builds a single PSHSFormStudio.exe that needs no Python on the target PC.
echo.
py -m pip install --upgrade pyinstaller --quiet
py -m PyInstaller --noconfirm --onefile --name PSHSFormStudio ^
   --add-data "ui.html;." ^
   --add-data "assets;assets" ^
   --add-data "profiles;profiles" ^
   --add-data "schedules;schedules" ^
   --hidden-import pypdf ^
   --hidden-import pymupdf ^
   launch_windows.py
echo.
echo Done - look in the dist folder for PSHSFormStudio.exe
pause
