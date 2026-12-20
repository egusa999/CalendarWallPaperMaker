@echo off
rem Create shortcuts (desktop + this folder) for Calendar Wallpaper Maker (ASCII only on purpose).
rem Double-click once on Windows. Re-run to recreate the shortcut.
setlocal
set "APPDIR=%~dp0"
set "ICONDIR=%LOCALAPPDATA%\CalendarWallpaperMaker"

rem Use the built exe if it exists (run build_exe.bat first), otherwise the VBS launcher.
set "EXEDIR=%ICONDIR%\dist\CalendarWallpaperMaker"
set "EXE=%EXEDIR%\CalendarWallpaperMaker.exe"
if exist "%EXE%" (
    set "SC_TARGET=%EXE%"
    set "SC_ARGS="
    set "SC_WORKDIR=%EXEDIR%"
    echo Target: exe
) else if exist "%APPDIR%launch_gui.vbs" (
    set "SC_TARGET=wscript.exe"
    set SC_ARGS="%APPDIR%launch_gui.vbs"
    set "SC_WORKDIR=%APPDIR:~0,-1%"
    echo Target: launch_gui.vbs
) else (
    echo Neither the exe nor launch_gui.vbs was found.
    pause
    exit /b 1
)

rem Copy the icon out of OneDrive (online-only files show a blank icon).
if not exist "%ICONDIR%" mkdir "%ICONDIR%"
copy /y "%APPDIR%assets\app_icon.ico" "%ICONDIR%\app_icon.ico" >nul

powershell -NoProfile -ExecutionPolicy Bypass -Command "$targets=@([Environment]::GetFolderPath(\"Desktop\"), \"%APPDIR:~0,-1%\"); foreach ($d in $targets) { $l=Join-Path $d \"CalendarWallpaperMaker.lnk\"; $s=(New-Object -ComObject WScript.Shell).CreateShortcut($l); $s.TargetPath=$env:SC_TARGET; $s.Arguments=[string]$env:SC_ARGS; $s.WorkingDirectory=$env:SC_WORKDIR; $s.IconLocation=\"%ICONDIR%\app_icon.ico\"; $s.Description=\"Calendar Wallpaper Maker\"; $s.Save(); Write-Host (\"Created: \" + $l) }"
if errorlevel 1 (
    echo Failed to create the shortcut.
    pause
    exit /b 1
)

ie4uinit.exe -show
echo Done. Launch it from the "CalendarWallpaperMaker" shortcut (desktop or this folder).
pause
