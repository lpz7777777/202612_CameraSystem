@echo off
setlocal
chcp 65001 >nul
wsl.exe -d Ubuntu --cd "%~dp0.." -- python3 -B -u run.py --build s5 --gallery
set "result=%ERRORLEVEL%"
if not "%result%"=="0" pause
exit /b %result%
