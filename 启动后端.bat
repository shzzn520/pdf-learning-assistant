@echo off
title PDF Learning Assistant - Backend
cd /d "%~dp0backend"

echo ==========================================
echo  PDF Learning Assistant - Demo Backend
echo  http://127.0.0.1:8000/api/v1
echo  Keep this window open while demoing.
echo  Press Ctrl+C to stop.
echo ==========================================
echo.

python run_demo.py

echo.
echo Backend stopped. Press any key to close.
pause >nul
