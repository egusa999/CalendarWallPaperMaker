@echo off
rem Build CalendarWallpaperMaker.exe with PyInstaller (Windows). ASCII only on purpose.
rem Work files and output go OUTSIDE OneDrive (OneDrive locks files and makes PyInstaller fail with PermissionError).
rem Output: %LOCALAPPDATA%\CalendarWallpaperMaker\dist\CalendarWallpaperMaker\CalendarWallpaperMaker.exe
rem Close the running app (also quit it from the tray) and run this from a NON-administrator window.
setlocal
cd /d "%~dp0"
set "ROOT=%LOCALAPPDATA%\CalendarWallpaperMaker"
set "WORK=%ROOT%\build"
set "DIST=%ROOT%\dist"
if not exist "%ROOT%" mkdir "%ROOT%"

rem A running exe locks its own files, so stop before building. (CSV output: the table format cuts long names.)
tasklist /FI "IMAGENAME eq CalendarWallpaperMaker.exe" /FO CSV /NH 2>nul | "%SystemRoot%\System32\find.exe" /I "CalendarWallpaperMaker.exe" >nul
if not errorlevel 1 (
    echo CalendarWallpaperMaker is still running.
    echo Right-click its tray icon, choose Quit, then run this file again.
    goto :fail
)

py -m pip install --upgrade pyinstaller pystray pillow
if errorlevel 1 goto :fail

py -m PyInstaller --noconfirm --clean --noconsole --name CalendarWallpaperMaker ^
  --workpath "%WORK%" --distpath "%DIST%" --specpath "%WORK%" ^
  --icon "%~dp0assets\app_icon.ico" ^
  --add-data "%~dp0assets;assets" ^
  --hidden-import pystray._win32 ^
  "%~dp0app.py"
if errorlevel 1 goto :fail

echo.
echo Build finished: %DIST%\CalendarWallpaperMaker\CalendarWallpaperMaker.exe
echo Next: run create_shortcut.bat to point the shortcuts at the exe.
pause
exit /b 0

:fail
echo Build failed.
pause
exit /b 1
