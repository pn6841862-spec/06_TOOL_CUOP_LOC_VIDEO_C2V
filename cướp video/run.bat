@echo off
title BETA TOOL - Tu Dong Reup YouTube sang TikTok
cd /d "%~dp0"
python main.py
if errorlevel 1 (
    echo.
    echo [!] Co loi xay ra khi chay chuong trinh.
    pause
)

