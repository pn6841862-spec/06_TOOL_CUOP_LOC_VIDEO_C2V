@echo off
title BETA TOOL — Proxy Farm
cd /d "%~dp0"

if exist "app\out\BETA TOOL-win32-x64\BETA TOOL.exe" (
    start "" "app\out\BETA TOOL-win32-x64\BETA TOOL.exe"
    exit /b 0
)

echo Dang khoi dong BETA TOOL qua pnpm...
cd app
pnpm start
pause

