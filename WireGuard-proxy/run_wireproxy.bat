@echo off
cd /d "%~dp0"
if not exist "wireproxy.conf" (
    echo Chua co file wireproxy.conf!
    echo Hay copy wireproxy.conf.example thanh wireproxy.conf va dien thong tin WireGuard [Interface]/[Peer] cua ban.
    pause
    exit /b 1
)
wireproxy.exe -c wireproxy.conf
pause

