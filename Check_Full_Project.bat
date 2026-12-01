@echo off
chcp 65001 >nul
cd /d "%~dp0"
if "%~1"=="" (py -3 check_full_project.py) else (py -3 check_full_project.py --base-zip "%~1")
pause
