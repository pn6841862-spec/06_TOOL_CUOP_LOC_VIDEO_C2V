@echo off
chcp 65001 >nul
title Đóng gói WireGuard Proxy thành EXE
echo ====================================================
echo        BUILD STANDALONE WIREGUARD PROXY EXE
echo ====================================================
echo.

cd /d "%~dp0"

echo [1/3] Đang đóng gói qua PyInstaller...
pyinstaller --noconsole --onedir --name "WireGuardProxy" --icon "assets/app.ico" --add-data "assets;assets" gui_app.py --clean -y
if %errorlevel% neq 0 (
    echo [LỖI] Đóng gói thất bại!
    pause
    exit /b 1
)

echo [2/3] Sao chép core wireproxy.exe vào thư mục dist...
copy /Y "wireproxy.exe" "dist\WireGuardProxy\wireproxy.exe" >nul

echo [3/3] Cập nhật biểu tượng Shortcut trên Desktop...
python create_desktop_shortcut.py

echo.
echo ====================================================
echo  BUILD THÀNH CÔNG!
echo  File thực thi: dist\WireGuardProxy\WireGuardProxy.exe
echo ====================================================
echo.
pause
