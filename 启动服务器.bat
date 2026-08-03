@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在启动方言调查软件服务器...
echo.
python app.py
pause
