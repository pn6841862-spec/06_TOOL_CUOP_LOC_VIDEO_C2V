@echo off
cd /d "%~dp0"
if exist "dist\WireGuardProxy\WireGuardProxy.exe" (
    start "" "dist\WireGuardProxy\WireGuardProxy.exe"
) else (
    start "" pythonw gui_app.py
)
exit
