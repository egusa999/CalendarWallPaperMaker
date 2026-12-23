# Calendar Wallpaper Maker

English | [日本語](README.md)

A GUI app that turns any image (or a plain default background) into a 16:9 desktop wallpaper and draws today's date or a calendar on it.

## Features

- **Two tabs**
  - **Today** (default): month/year, date, weekday (3-letter English) and the weather at the bottom left. Meant to be rewritten every day, so there is no month picker and no dark band.
  - **Calendar (pick month)**: choose a year and month and draw a single-row or weekly-grid calendar.
- **Weather location**: pick from the list, or search for any place in the world and choose a match. "Current location (auto)" uses the Windows location service and falls back to an estimate from your IP address, which may be off. Coordinates are rounded to about 1 km before being sent. Updated every 3 hours.
- **Set as wallpaper**: one button saves the current design as an image and sets it as the desktop wallpaper (Windows / macOS / Linux).
- **System tray residency** (requires `pystray`): keeps running after the window is closed and refreshes the wallpaper when the date changes.
- **Start with the PC** (Windows / Linux): starts in the tray and sets today's wallpaper.
- **Single instance**: launching a second copy just brings up the window of the running one.
- **Language switch**: Japanese / English (the "Language" box at the bottom of the window).
- Background image, resolution (1280x720 to 4K), PNG/JPEG, font, text size, black outline.

## Requirements

- Python 3.10+, Pillow, Tkinter (on Linux: `sudo apt install python3-tk`)
- `pystray` if you want the tray features

```bash
pip3 install -r requirements.txt
```

## Usage

```bash
python3 app.py             # GUI
python3 app.py --tray      # start hidden in the tray (used for autostart)
python3 cli.py --help      # generate a wallpaper without the GUI
python3 daily_wallpaper.py # generate and apply today's wallpaper (for cron / Task Scheduler)
```

### Double-click launch on Windows

1. Double-click `create_shortcut.bat` once. It creates an icon shortcut on the desktop and in this folder.
2. Launch from the shortcut from then on (it goes through `launch_gui.vbs`, so no console window appears). If startup fails, the cause is written to `launch_error.log`.
3. Regenerate the icon with `python3 tools/make_icon.py .`.

### Optional: build an exe (Windows)

Run `build_exe.bat` to produce `%LOCALAPPDATA%\CalendarWallpaperMaker\dist\CalendarWallpaperMaker\CalendarWallpaperMaker.exe` (the icon is bundled). Then run `create_shortcut.bat` so the shortcuts point at the exe. The autostart entry also points at the exe (toggle the checkbox off and on again). The tray entry is then named "CalendarWallpaperMaker".

## Files

| File | Role |
|---|---|
| app.py | GUI (tabs, preview, save, set as wallpaper, tray, language switch) |
| i18n.py | UI strings (Japanese / English) |
| tray_support.py | Tray, autostart, single-instance guard, applying the wallpaper per OS |
| calendar_renderer.py | Drawing (Today / single row / weekly grid) |
| weather.py | Weather lookup (wttr.in / OpenWeatherMap) |
| cli.py / daily_wallpaper.py | Generate without the GUI / daily auto-update |
| geolocation.py | Current location (Windows) and place search ([Open-Meteo](https://open-meteo.com/) / GeoNames) |
| image_processor.py, font_utils.py, constants.py | Image processing, font list, constants |
| launch_gui.vbs, create_shortcut.bat, tools/make_icon.py, assets/ | Windows launcher and icon |

## Notes

- If the weather lookup fails, the wallpaper is drawn without weather. The default location is Okayama City (for `daily_wallpaper.py`, set `WEATHER_LOCATION`).
- Many fonts lack the symbols (cloud, umbrella), so only the symbols are drawn with a separate symbol font.
- The tray entry may be listed as "Python" by Windows, because the app runs under Python itself (packaging it as an exe fixes this).
- The tray menu and dialogs follow the selected language; log messages and the `cli.py` help stay in Japanese.
- See `rules.md` for detailed specifications and `open_issues.md` for open issues (both in Japanese).

## License

MIT (see [LICENSE](LICENSE)).
