"""アプリのアイコン(assets/app_icon.ico と .png)を Pillow で描いて書き出す。

draw_icon() の中身をアプリの内容に合わせて描き替えて使う(下は「重なった本+チェック」の例)。
実行: `python make_icon.py <アプリのフォルダ>`(省略時はこのファイルの 1 つ上のフォルダ)
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ASSETS_DIR_NAME = "assets"
APP_ICON_ICO = "app_icon.ico"
APP_ICON_PNG = "app_icon.png"

#: 描画キャンバスの一辺(大きく描いて縮小すると小さいサイズでも輪郭がきれいに出る)
CANVAS = 1024
#: .ico に入れるサイズ(Windows のタスクバー・エクスプローラー・高DPI 用)
ICO_SIZES = ((16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256))
PNG_SIZE = 256
#: .ico 内の画像形式。Pillow 既定の "png"(PNG 圧縮)は Tk 8.6 の iconbitmap が読めず、
#: ウィンドウ・タスクバーが Python のアイコンのままになるため、全サイズ BMP(DIB)で書く。
ICO_BITMAP_FORMAT = "bmp"

DATE_TEXT = "25"
FONT_PATHS = (
    "C:/Windows/Fonts/verdanab.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "DejaVuSans-Bold.ttf",
)

BACKGROUND = (37, 99, 175)
BOOK_BACK = (190, 210, 236)
BOOK_FRONT = (255, 255, 255)
BOOK_SPINE = (230, 120, 40)
CHECK_CIRCLE = (46, 160, 67)
CHECK_MARK = (255, 255, 255)


def draw_icon() -> Image.Image:
    """壁紙カレンダー: 暗い背景に、赤いヘッダーのカレンダーと太陽+雲(天気)。"""

    s = CANVAS
    image = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    # 背景: 上が黒、下がオレンジ寄りのグラデーション(壁紙の配色)
    grad = Image.new("RGBA", (s, s))
    gd = ImageDraw.Draw(grad)
    for y in range(s):
        t = y / s
        gd.line([(0, y), (s, y)], fill=(int(24 + 150 * t), int(20 + 70 * t), int(24 + 10 * t), 255))
    mask = Image.new("L", (s, s), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0.03 * s, 0.03 * s, 0.97 * s, 0.97 * s), radius=0.20 * s, fill=255)
    image.paste(grad, (0, 0), mask)

    # カレンダーのカード
    draw.rounded_rectangle((0.14 * s, 0.17 * s, 0.86 * s, 0.86 * s), radius=0.08 * s, fill=(255, 255, 255))
    red = (226, 48, 48)
    draw.rounded_rectangle((0.14 * s, 0.17 * s, 0.86 * s, 0.38 * s), radius=0.08 * s, fill=red)
    draw.rectangle((0.14 * s, 0.30 * s, 0.86 * s, 0.38 * s), fill=red)
    # とじ具
    for cx in (0.34, 0.66):
        draw.rounded_rectangle((cx * s - 0.03 * s, 0.10 * s, cx * s + 0.03 * s, 0.25 * s), radius=0.03 * s, fill=(60, 60, 70))

    # 日付「25」(太字・大きく。16pxでも読めるよう本体いっぱいに描く)
    font = None
    for path in FONT_PATHS:
        try:
            font = ImageFont.truetype(path, int(0.46 * s))
            break
        except OSError:
            continue
    if font is None:
        font = ImageFont.load_default()
    draw.text((0.50 * s, 0.63 * s), DATE_TEXT, font=font, fill=(40, 40, 52), anchor="mm")
    return image


def main() -> None:
    app_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
    assets = app_dir / ASSETS_DIR_NAME
    assets.mkdir(parents=True, exist_ok=True)
    image = draw_icon()
    image.save(assets / APP_ICON_ICO, sizes=list(ICO_SIZES), bitmap_format=ICO_BITMAP_FORMAT)
    image.resize((PNG_SIZE, PNG_SIZE), Image.LANCZOS).save(assets / APP_ICON_PNG)
    print(f"書き出し: {assets / APP_ICON_ICO} / {assets / APP_ICON_PNG}")


if __name__ == "__main__":
    main()
