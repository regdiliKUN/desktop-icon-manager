@echo off
setlocal
cd /d "%~dp0"

echo Building DesktopIconManager.exe ...
python -m PyInstaller --noconfirm --onefile --windowed ^
  --name DesktopIconManager --icon app.ico ^
  --distpath dist --workpath ..\build_tmp --specpath ..\build_tmp ^
  desktop_icon_manager.py

if errorlevel 1 (
    echo.
    echo Build failed. Install PyInstaller first:  python -m pip install pyinstaller
    pause
    exit /b 1
)

echo.
echo Done: dist\DesktopIconManager.exe
pause
