@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist ".venv\Scripts\python.exe" py -3 -m venv .venv 2>nul
if not exist ".venv\Scripts\python.exe" python -m venv .venv 2>nul
if not exist ".venv\Scripts\python.exe" (
  echo Python bulunamadi. python.org adresinden Python 3.13 kurun, kurulumda "Add python.exe to PATH" secin, sonra yeniden deneyin.
  pause
  exit /b 1
)
.venv\Scripts\python.exe baslat.py --sifirla %*
if errorlevel 1 pause
pause
