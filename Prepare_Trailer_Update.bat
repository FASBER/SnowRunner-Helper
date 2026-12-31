@echo off
setlocal
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  py -3 prepare_trailer_update.py %*
) else (
  python prepare_trailer_update.py %*
)
if errorlevel 1 (
  echo Preparation failed. No source project files were modified.
  pause
  exit /b 1
)
pause
