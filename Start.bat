@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
call scripts\windows.bat start
set "result=%errorlevel%"
popd
if not "%result%"=="0" echo See WINDOWS.txt for setup and troubleshooting.
if not "%result%"=="0" pause
exit /b %result%
