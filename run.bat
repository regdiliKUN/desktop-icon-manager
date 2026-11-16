@echo off
setlocal
cd /d "%~dp0"

rem Prefer the standalone EXE if it has been built
if exist "dist\DesktopIconManager.exe" (
    start "" "dist\DesktopIconManager.exe"
    exit /b
)

where pythonw.exe >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw.exe "desktop_icon_manager.py"
    exit /b
)

where python.exe >nul 2>nul
if %errorlevel%==0 (
    python "desktop_icon_manager.py"
    if errorlevel 1 pause
    exit /b
)

echo.
echo  Python was not found on this computer.
echo.
echo  1^) Run dist\DesktopIconManager.exe directly (no Python needed), or
echo  2^) Install Python 3.9+ from https://www.python.org/downloads/
echo     and make sure "Add python.exe to PATH" is checked.
echo.
pause
