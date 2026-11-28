@echo off
title BETA TOOL - TiktokAutoUploader Login
cd /d "%~dp0"
set /p acc="Nhap ten dinh danh tai khoan (vi du: acc1, tiktok_chinh): "
if "%acc%"=="" set acc=my_account
echo Dang mo trinh duyet dang nhap cho tai khoan: %acc%...
autotok login -n %acc%
echo.
echo Kiem tra trang thai:
autotok accounts check %acc%
pause

