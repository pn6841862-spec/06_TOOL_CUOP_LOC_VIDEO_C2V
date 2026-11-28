@echo off
REM VPN Proxy Pool - Desktop App
set "PATH=C:\Program Files\Docker\Docker\resources\bin;%PATH%"
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" desktop\main.py
) else (
    python desktop\main.py
)
pause
