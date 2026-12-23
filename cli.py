#!/usr/bin/env python3
"""カレンダー壁紙メーカー: CLIエントリポイント。

GUIなしでカレンダー壁紙を生成する。
cron等での每日自動更新にも使える。

Usage:
    python cli.py                          # 今日の本表示を ~/calendar_wallpaper.png に保存
    python cli.py --layout horizontal        # 横一列カレンダー
    python cli.py --layout weekly_grid       # 週ごとグリッド
    python cli.py --highlight-today        # 今日の日付を強調表示
    python cli.py --image bg.jpg           # 背景画像を指定
    python cli.py --output ~/wallpaper.jpg --format jpeg
    python cli.py --location Tokyo         # 天気の場所指定
"""

import argparse
import datetime
import logging
import os
import sys

from PIL import Image, ImageDraw

from constants import (
    CELL_FONT_SIZE_DEFAULT,
    DEFAULT_LAYOUT,
    DEFAULT_RESOLUTION_LABEL,
    FORMAT_EXTENSIONS,
    FORMAT_FILE_TYPES,
    FORMAT_JPEG,
    FORMAT_PNG,
    JPEG_SAVE_QUALITY,
    LAYOUT_LABELS,
    OVERLAY_ALPHA_DEFAULT,
    RESOLUTION_PRESETS,
    STROKE_ENABLED_DEFAULT,
)
from calendar_renderer import draw_calendar, format_temperature_range
from weather import fetch_weather_detailed, DEFAULT_WEATHER_SOURCE

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# デフォルト出力先
DEFAULT_OUTPUT_PATH = os.path.expanduser("~/calendar_wallpaper.png")


def parse_args():
    parser = argparse.ArgumentParser(description="カレンダー壁紙メーカー (CLI)")
    parser.add_argument(
        "--year", type=int, default=None,
        help=f"対象年(デフォルト: 今日={datetime.date.today().year})",
    )
    parser.add_argument(
        "--month", type=int, default=None,
        help=f"対象月(1-12, デフォルト: 今日={datetime.date.today().month})",
    )
    parser.add_argument(
        "--highlight-today", action="store_true",
        help="今日の日付を強調表示する",
    )
    parser.add_argument(
        "--image", type=str, default=None,
        help="背景画像のパス(未指定時は黒背景)",
    )
    parser.add_argument(
        "--output", type=str, default=DEFAULT_OUTPUT_PATH,
        help=f"出力先パス(デフォルト: {DEFAULT_OUTPUT_PATH})",
    )
    parser.add_argument(
        "--format", type=str, choices=[FORMAT_PNG, FORMAT_JPEG, "png", "jpg", "jpeg"], default=None,
        help="出力形式(デフォルトは出力先の拡張子から自動判定)",
    )
    parser.add_argument(
        "--resolution", type=str, default=None,
        help=f"解像度プリセット(例: {RESOLUTION_PRESETS[3][0]})",
    )
    parser.add_argument(
        "--layout", type=str, default=None,
        choices=list(LAYOUT_LABELS.keys()),
        help=f"カレンダーレイアウト(デフォルト: {LAYOUT_LABELS[DEFAULT_LAYOUT]})",
    )
    parser.add_argument(
        "--font-size", type=int, default=None,
        help=f"曜日・日付フォントサイズ(デフォルト: {CELL_FONT_SIZE_DEFAULT})",
    )
    parser.add_argument(
        "--overlay-alpha", type=int, default=None,
        help=f"カレンダー帯の濃さ(0-255, デフォルト: {OVERLAY_ALPHA_DEFAULT})",
    )
    parser.add_argument(
        "--location", type=str, default="Japan",
        help="天気情報の場所(日本語の地名も可。空文字なら接続元から現在地を推定。デフォルト: Japan)",
    )
    parser.add_argument(
        "--weather-source", type=str, default=DEFAULT_WEATHER_SOURCE,
        choices=["wttr", "openweather"],
        help="天気取得ソース(デフォルト: wttr)",
    )
    parser.add_argument(
        "--api-key", type=str, default=None,
        help="OpenWeatherMapのAPIキー(weather-source=openweather時に必要)",
    )
    return parser.parse_args()


def _get_default_background() -> Image.Image:
    """黒からオレンジへのグラデーション背景を生成する。"""
    width, height = 1920, 1080
    img = Image.new("RGBA", (width, height), (0, 0, 0, 255))
    draw = ImageDraw.Draw(img)
    for y in range(height):
        t = y / height
        r = int(0 + t * 40)
        g = int(0 + t * 20)
        b = int(0 + t * 10)
        draw.line([(0, y), (width, y)], fill=(r, g, b, 255))
    return img


def main():
    args = parse_args()

    # 年月の決定
    today = datetime.date.today()
    year = args.year if args.year is not None else today.year
    month = args.month if args.month is not None else today.month

    if not (1 <= month <= 12):
        logger.error("月は1-12の範囲で指定してください。: %d", month)
        sys.exit(1)

    # 強調日の決定
    highlight_date = None
    if args.highlight_today:
        highlight_date = (year, month, today.day)

    # 背景画像の決定
    if args.image and os.path.isfile(args.image):
        base_image = Image.open(args.image).convert("RGBA")
    else:
        base_image = _get_default_background()

    # 解像度の決定
    target_width, target_height = 1920, 1080
    if args.resolution:
        for label, w, h in RESOLUTION_PRESETS:
            if args.resolution.lower() in label.lower():
                target_width, target_height = w, h
                break
        else:
            logger.warning("解像度 '%s' は未登録です。デフォルト(1920x1080)を使用します。", args.resolution)

    # 出力形式の決定
    fmt = args.format
    if not fmt:
        ext = os.path.splitext(args.output)[1].lower()
        if ext in (".jpg", ".jpeg"):
            fmt = FORMAT_JPEG
        else:
            fmt = FORMAT_PNG
    elif fmt.lower() in ("jpg", "jpeg"):
        fmt = FORMAT_JPEG
    elif fmt.lower() == "png":
        fmt = FORMAT_PNG

    # レイアウトの決定
    layout = args.layout if args.layout else DEFAULT_LAYOUT

    # フォントサイズ
    cell_font_size = args.font_size if args.font_size is not None else CELL_FONT_SIZE_DEFAULT

    # オーバーレイ濃さ
    if args.overlay_alpha is not None:
        overlay_alpha = args.overlay_alpha
    elif layout == "today":
        overlay_alpha = 0  # 本日の表示は黒帯なし
    else:
        overlay_alpha = OVERLAY_ALPHA_DEFAULT

    # 天気情報の取得(LAYOUT_TODAY のみ)
    weather_data = None
    if layout == DEFAULT_LAYOUT or layout == "today":
        weather_data = fetch_weather_detailed(
            source=args.weather_source,
            location=args.location,
            lat=None,
            lon=None,
            api_key=args.api_key,
        )

    # 画像生成
    logger.info(
        "カレンダー壁紙を生成中: %d年%d月 | 解像度: %dx%d | レイアウト: %s | 出力: %s",
        year, month, target_width, target_height, LAYOUT_LABELS.get(layout, layout), args.output,
    )

    rendered = draw_calendar(
        base_image,
        year=year,
        month=month,
        overlay_alpha=overlay_alpha,
        layout=layout,
        cell_font_size=cell_font_size,
        stroke_enabled=STROKE_ENABLED_DEFAULT,
        highlight_date=highlight_date,
        weather_data=weather_data,
    )

    # 保存
    save_kwargs = {"quality": JPEG_SAVE_QUALITY} if fmt == FORMAT_JPEG else {}
    rendered.convert("RGB").save(args.output, format=fmt, **save_kwargs)
    logger.info("保存完了: %s (%dx%d)", args.output, rendered.width, rendered.height)

    if highlight_date:
        logger.info("本日の日付を強調表示しました: %d年%d月%d日", *highlight_date)
    if weather_data:
        emoji = weather_data.get("emoji")
        high = weather_data.get("high_temp")
        low = weather_data.get("low_temp")
        precip = weather_data.get("precipitation_prob")
        parts = []
        if emoji:
            parts.append(emoji)
        if high is not None and low is not None:
            parts.append(format_temperature_range(high, low))
        if precip is not None:
            parts.append(f"降水{precip}%")
        logger.info("天気情報: %s", " ".join(parts))


if __name__ == "__main__":
    main()
