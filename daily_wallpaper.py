#!/usr/bin/env python3
"""每日カレンダー壁紙更新スクリプト。

cronなどで每日実行し、本日のカレンダー壁紙を生成・保存する。
前日のファイルが存在する場合は上書きされる。

cron設定例(毎日朝6時に実行):
    0 6 * * * /usr/bin/python3 /root/onedrive/ClaudeCode/CalendarWallPaperMaker/daily_wallpaper.py

壁紙の適用はOS依存のため、別途設定が必要(例: xwallpaper, feh, gsettings等)。
"""

import datetime
import logging
import os
import subprocess
import sys

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# 出力先(必要に応じて変更)
WALLPAPER_PATH = os.path.expanduser("~/calendar_wallpaper.png")

# 背景画像(未指定時はグラデーション)
BACKGROUND_IMAGE = None  # "bg.jpg" のようにパスを指定

# 天気情報の設定
WEATHER_LOCATION = "岡山"  # 天気の場所(岡山市。"" なら接続元から現在地を推定)
WEATHER_SOURCE = "wttr"     # "wttr"(デフォルト・APIキー不要) または "openweather"
OPENWEATHER_API_KEY = None  # WEATHER_SOURCE="openweather" のみ必要
OPENWEATHER_LAT = None      # WEATHER_SOURCE="openweather" のみ必要
OPENWEATHER_LON = None      # WEATHER_SOURCE="openweather" のみ必要


def update_wallpaper():
    """本日のカレンダー壁紙を生成する。"""
    today = datetime.date.today()
    logger.info("=== 每日壁紙更新: %d年%d月%d日 ===", today.year, today.month, today.day)

    # CLIスクリプトを呼び出して生成
    cmd = [
        sys.executable,
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "cli.py"),
        "--year", str(today.year),
        "--month", str(today.month),
        "--highlight-today",
        "--output", WALLPAPER_PATH,
        "--location", WEATHER_LOCATION,
        "--weather-source", WEATHER_SOURCE,
    ]

    if BACKGROUND_IMAGE:
        cmd.extend(["--image", BACKGROUND_IMAGE])

    if WEATHER_SOURCE == "openweather" and OPENWEATHER_API_KEY:
        cmd.extend(["--api-key", OPENWEATHER_API_KEY])

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if result.returncode != 0:
            logger.error("cli.py の実行に失敗しました:\n%s", result.stderr)
            return False
        logger.info(result.stdout.strip())
    except subprocess.TimeoutExpired:
        logger.error("cli.py の実行がタイムアウトしました(60秒)")
        return False
    except Exception as exc:
        logger.error("cli.py の実行中にエラー: %s", exc)
        return False

    if not os.path.isfile(WALLPAPER_PATH):
        logger.error("壁紙ファイルが生成されませんでした: %s", WALLPAPER_PATH)
        return False

    logger.info("壁紙生成完了: %s", WALLPAPER_PATH)
    return True


def apply_wallpaper():
    """生成した壁紙をデスクトップに適用する(OS依存)。"""
    if not os.path.isfile(WALLPAPER_PATH):
        logger.warning("壁紙ファイルが存在しません: %s", WALLPAPER_PATH)
        return

    # Linux(X11)の場合: feh で適用
    try:
        subprocess.run(
            ["feh", "--bg-fill", WALLPAPER_PATH],
            capture_output=True, text=True, timeout=10,
        )
        logger.info("壁紙をfehで適用しました")
        return
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass

    # GNOMEの場合: gsettings で適用
    try:
        subprocess.run(
            ["gsettings", "set", "org.gnome.desktop.background", "picture-uri", f"file://{WALLPAPER_PATH}"],
            capture_output=True, text=True, timeout=10,
        )
        logger.info("壁紙をgsettingsで適用しました")
        return
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass

    logger.warning("壁紙の自動適用に対応したデスクトップ環境が見つかりませんでした。")
    logger.info("手動で適用してください: %s", WALLPAPER_PATH)


if __name__ == "__main__":
    if update_wallpaper():
        apply_wallpaper()
    else:
        sys.exit(1)
