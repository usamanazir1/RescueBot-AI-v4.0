@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto deps
py -3.12 -m venv .venv
if errorlevel 1 goto failed
:deps
if exist ".venv\ready-v4" goto run
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
echo OK > ".venv\ready-v4"
:run
".venv\Scripts\python.exe" main.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo Check Python 3.12 and your internet connection for first-time setup. See README.md.
pause
exit /b 1
