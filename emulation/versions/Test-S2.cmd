@echo off
setlocal
chcp 65001 >nul
wsl.exe -d Ubuntu --cd "%~dp0.." -- python3 -B -u run.py --test --build studio
set "result=%ERRORLEVEL%"
pause
exit /b %result%
