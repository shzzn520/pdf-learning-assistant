@echo off
title PDF Learning Assistant - Frontend Demo
cd /d "%~dp0"

echo ==========================================
echo  PDF Learning Assistant - H5 Demo
echo  http://127.0.0.1:5173/
echo  已禁用浏览器缓存，刷新即可看到最新构建
echo  Keep this window open while demoing.
echo  Press Ctrl+C to stop.
echo ==========================================
echo.

python serve_frontend.py 5173

echo.
echo Frontend stopped. Press any key to close.
pause >nul
