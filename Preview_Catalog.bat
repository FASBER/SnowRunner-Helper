@echo off
chcp 65001 >nul
cd /d "%~dp0"
py -3 -c "import tkinter; import PIL" || (echo Requires Python with tkinter and Pillow. Install Pillow: py -3 -m pip install Pillow & pause & exit /b 1)
py -3 vehicle_catalog_v320.py --user-dir "%LOCALAPPDATA%\SnowRunnerHelperCatalogPreview"
pause
