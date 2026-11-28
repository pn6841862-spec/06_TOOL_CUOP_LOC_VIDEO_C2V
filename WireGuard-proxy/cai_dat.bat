@echo off
chcp 65001 >nul
title Cài đặt WireGuard Proxy Desktop
echo ====================================================
echo        CÀI ĐẶT WIREGUARD PROXY DESKTOP TOOL
echo ====================================================
echo.

cd /d "%~dp0"

echo [1/3] Kiểm tra môi trường Python...
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [LỖI] Không tìm thấy Python! Vui lòng cài đặt Python 3.10+ từ python.org
    pause
    exit /b 1
)

echo [2/3] Cài đặt các thư viện cần thiết...
pip install -r requirements_gui.txt
if %errorlevel% neq 0 (
    echo [CẢNH BÁO] Có lỗi khi tải thư viện qua pip. Tiếp tục kiểm tra...
)

echo [3/3] Tạo biểu tượng Shortcut ra màn hình Desktop...
python create_desktop_shortcut.py

echo.
echo ====================================================
echo  CÀI ĐẶT THÀNH CÔNG!
echo  Biểu tượng "WireGuard Proxy" đã xuất hiện trên Desktop.
echo ====================================================
echo.
set /p launch="Bạn có muốn khởi chạy ứng dụng ngay bây giờ không? (Y/N): "
if /i "%launch%"=="Y" (
    start "" run_gui.bat
)
exit
