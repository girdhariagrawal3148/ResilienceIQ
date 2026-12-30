@echo off
setlocal DisableDelayedExpansion
set "PYTHONUTF8=1"
if exist ".venv\Scripts\python.exe" goto existing
py -3 -c "import sys;sys.exit(sys.version_info < (3,11))" >nul 2>&1
if not errorlevel 1 goto launcher
python -c "import sys;sys.exit(sys.version_info < (3,11))" >nul 2>&1
if not errorlevel 1 goto plain
echo Install Python 3.15 for Windows from https://www.python.org/downloads/windows/
echo Enable the Python launcher or add Python to PATH, then try again.
exit /b 1
:existing
".venv\Scripts\python.exe" -X utf8 -m scripts.windows %1
exit /b %errorlevel%
:launcher
py -3 -X utf8 -m scripts.windows %1
exit /b %errorlevel%
:plain
python -X utf8 -m scripts.windows %1
exit /b %errorlevel%
