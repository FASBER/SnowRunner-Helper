@echo off
chcp 65001 >nul
cd /d "%~dp0"
if "%~1"=="" (py -3 prepare_update.py) else (py -3 prepare_update.py --base-zip "%~1")
pause
