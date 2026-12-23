@echo off
title Kestrel Launcher
cd /d "%~dp0"
if exist "%LOCALAPPDATA%\Python\bin\pythonw.exe" (
    start "" "%LOCALAPPDATA%\Python\bin\pythonw.exe" "Antigravity.pyw"
    exit /b 0
)
where pythonw >nul 2>&1
if %errorlevel%==0 (
    start "" pythonw "Antigravity.pyw"
    exit /b 0
)
python "Antigravity.pyw"
