@echo off
rem Create shortcuts (desktop + this folder) for Calendar Wallpaper Maker (ASCII only on purpose).
rem Double-click once on Windows. Re-run to recreate the shortcut.
setlocal
set "APPDIR=%~dp0"
set "ICONDIR=%LOCALAPPDATA%\CalendarWallpaperMaker"

if not exist "%APPDIR%launch_gui.vbs" (
    echo launch_gui.vbs not found in %APPDIR%
    pause
    exit /b 1
)

rem Copy the icon out of OneDrive (online-only files show a blank icon).
if not exist "%ICONDIR%" mkdir "%ICONDIR%"
copy /y "%APPDIR%assets\app_icon.ico" "%ICONDIR%\app_icon.ico" >nul

powershell -NoProfile -ExecutionPolicy Bypass -Command "$q=[char]34; $targets=@([Environment]::GetFolderPath(\"Desktop\"), \"%APPDIR:~0,-1%\"); foreach ($d in $targets) { $l=Join-Path $d \"CalendarWallpaperMaker.lnk\"; $s=(New-Object -ComObject WScript.Shell).CreateShortcut($l); $s.TargetPath=\"wscript.exe\"; $s.Arguments=$q+\"%APPDIR%launch_gui.vbs\"+$q; $s.WorkingDirectory=\"%APPDIR:~0,-1%\"; $s.IconLocation=\"%ICONDIR%\app_icon.ico\"; $s.Description=\"Calendar Wallpaper Maker\"; $s.Save(); Write-Host (\"Created: \" + $l) }"
if errorlevel 1 (
    echo Failed to create the shortcut.
    pause
    exit /b 1
)

ie4uinit.exe -show
echo Done. Launch it from the "CalendarWallpaperMaker" shortcut (desktop or this folder).
pause
