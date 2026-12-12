@echo off
setlocal
cd /d "%~dp0"
title Zebline - local YOLO11 setup and camera
echo Zebline YOLO11 - CPU only, no cloud account needed.
if exist ".venv\Scripts\python.exe" goto install
echo Creating a separate Python environment...
py -3.11 -m venv .venv 2>nul
if exist ".venv\Scripts\python.exe" goto install
py -3.12 -m venv .venv 2>nul
if exist ".venv\Scripts\python.exe" goto install
py -3 -m venv .venv
if exist ".venv\Scripts\python.exe" goto install
python -m venv .venv
if exist ".venv\Scripts\python.exe" goto install
echo Python was not found. Install 64-bit Python 3.11 or 3.12 from python.org,
echo enable Add Python to PATH, then run this file again.
goto fail
:install
if exist ".venv\zebline-ready.txt" goto run
echo First setup downloads CPU PyTorch and dependencies. This can take several minutes.
echo Keep this window open and connected to the internet.
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto fail
".venv\Scripts\python.exe" -m pip freeze > installed-versions.txt
echo ready>".venv\zebline-ready.txt"
:run
if not exist ".env" copy /y ".env.example" ".env" >nul
echo Starting local camera inspection. S saves, Q quits.
".venv\Scripts\python.exe" app.py
if errorlevel 1 goto fail
pause
exit /b 0
:fail
echo.
echo Setup or execution stopped. Copy the last error from this window for troubleshooting.
pause
exit /b 1
