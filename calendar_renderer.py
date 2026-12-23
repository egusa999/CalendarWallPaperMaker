"""16:9画像の下部にカレンダーを描画する処理を担当するモジュール。"""

import calendar
import logging

from PIL import Image, ImageDraw, ImageFont

from constants import (
    ROW_HEIGHT_FACTOR,
    TITLE_BLOCK_HEIGHT_FACTOR,
    CALENDAR_SIDE_MARGIN_RATIO,
    CALENDAR_BOTTOM_MARGIN_RATIO,
    TITLE_TO_CELL_FONT_SIZE_RATIO,
    CELL_FONT_SIZE_REFERENCE_HEIGHT,
    CELL_FONT_SIZE_MIN,
    CELL_FONT_SIZE_MAX,
    CELL_FONT_SIZE_DEFAULT,
    TITLE_TO_GRID_GAP_RATIO,
    OVERLAY_COLOR,
    OVERLAY_ALPHA_DEFAULT,
    FONT_CANDIDATES_SYMBOL,
    OVERLAY_ALPHA_MIN,
    OVERLAY_ALPHA_MAX,
    COLOR_WHITE,
    COLOR_ACCENT_ORANGE,
    COLOR_WEEKEND,
    COLOR_HIGHLIGHT_TEXT,
    COLOR_HIGHLIGHT_BG,
    HIGHLIGHT_FONT_SIZE_RATIO,
    TEXT_STROKE_COLOR,
    TEXT_STROKE_WIDTH_RATIO,
    STROKE_ENABLED_DEFAULT,
    WEEKDAY_LABELS_SUNDAY_FIRST,
    WEEKEND_INDEXES,
    MONTH_NAMES_EN,
    FONT_CANDIDATES_BOLD,
    FONT_CANDIDATES_REGULAR,
    YEAR_MIN,
    YEAR_MAX,
    LAYOUT_HORIZONTAL,
    LAYOUT_WEEKLY_GRID,
    LAYOUT_TODAY,
    CALENDAR_LAYOUTS,
    DEFAULT_LAYOUT,
)

logger = logging.getLogger(__name__)


class InvalidCalendarDateError(Exception):
    """年・月の指定が不正であることを表す例外。"""


def _load_font(candidates: list[str], size: int) -> ImageFont.FreeTypeFont:
    for path in candidates:
        if not path:
            continue
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    logger.warning("指定フォントが見つからないため、デフォルトフォントを使用します。")
    return ImageFont.load_default()


def _variant(font, size: int):
    """同じフォントでサイズだけ変えたものを返す(組み込みビットマップ等で不可なら元のフォント)。"""
    try:
        return font.font_variant(size=size)
    except (AttributeError, OSError):
        return font


def _is_symbol_char(ch: str) -> bool:
    # ASCII 以外の記号(☁☂ や天気絵文字)は記号フォントで描く。異体字セレクタは描かない。
    return ord(ch) > 0x2000


def format_temperature_range(high: int, low: int) -> str:
    """最高/最低気温を整形する(例: "4/-2°C"。符号は氷点下の「-」だけ付ける)。

    "℃"(1文字)は通常フォントに無いことがあるため "°C" を使う。
    """
    return f"{high}/{low}°C"


def _draw_text_with_symbols(draw, x, y, text, font, symbol_font, fill, stroke_width):
    """通常文字は font、記号は symbol_font で、同じ行に続けて描く。"""
    text = text.replace("\ufe0f", "")
    run, run_is_symbol, cx = "", False, float(x)

    def flush():
        nonlocal run, cx
        if not run:
            return
        f = symbol_font if run_is_symbol else font
        draw.text((cx, y), run, font=f, fill=fill, stroke_width=stroke_width, stroke_fill=TEXT_STROKE_COLOR)
        cx += draw.textlength(run, font=f)
        run = ""

    for ch in text:
        sym = _is_symbol_char(ch)
        if run and sym != run_is_symbol:
            flush()
        run_is_symbol = sym
        run += ch
    flush()


def _validate_year_month(year: int, month: int) -> None:
    if not (YEAR_MIN <= year <= YEAR_MAX):
        raise InvalidCalendarDateError(f"年が範囲外です: {year}")
    if not (1 <= month <= 12):
        raise InvalidCalendarDateError(f"月が不正です: {month}")


def _validate_overlay_alpha(overlay_alpha: int) -> None:
    if not (OVERLAY_ALPHA_MIN <= overlay_alpha <= OVERLAY_ALPHA_MAX):
        raise ValueError(f"透過度が範囲外です: {overlay_alpha}")


def _validate_layout(layout: str) -> None:
    if layout not in CALENDAR_LAYOUTS:
        raise ValueError(f"未対応のレイアウトです: {layout}")


def _validate_cell_font_size(cell_font_size: int) -> None:
    if not (CELL_FONT_SIZE_MIN <= cell_font_size <= CELL_FONT_SIZE_MAX):
        raise ValueError(f"フォントサイズが範囲外です: {cell_font_size}")


def _build_day_sequence(year: int, month: int) -> list[tuple[int, int]]:
    """その月の全日について (日, 曜日インデックス) のリストを返す。

    曜日インデックスは WEEKDAY_LABELS_SUNDAY_FIRST に対応させるため、
    日曜=0 始まりに変換する(calendar.weekday() は月曜=0 始まりのため)。
    """
    n_days = calendar.monthrange(year, month)[1]
    sequence = []
    for day in range(1, n_days + 1):
        monday_first_weekday = calendar.weekday(year, month, day)
        sunday_first_weekday = (monday_first_weekday + 1) % 7
        sequence.append((day, sunday_first_weekday))
    return sequence


def _build_week_rows(year: int, month: int) -> list[list[int]]:
    """日曜始まりの週ごとの日付リストを返す(その週に月外の日があれば0)。"""
    cal = calendar.Calendar(firstweekday=6)  # 6 = 日曜始まり
    return cal.monthdayscalendar(year, month)


def draw_calendar(
    base_image: Image.Image,
    year: int,
    month: int,
    overlay_alpha: int = OVERLAY_ALPHA_DEFAULT,
    layout: str = DEFAULT_LAYOUT,
    font_regular_path: str | None = None,
    font_bold_path: str | None = None,
    cell_font_size: int = CELL_FONT_SIZE_DEFAULT,
    stroke_enabled: bool = STROKE_ENABLED_DEFAULT,
    highlight_date: tuple[int, int, int] | None = None,
    weather_data: dict | None = None,
) -> Image.Image:
    """base_image(16:9)の下部にカレンダーを重ねて描画した新しい画像を返す。

    overlay_alpha: カレンダー帯の半透明具合(0=帯なし・写真そのまま透過, 255=不透明)。
    layout: LAYOUT_TODAY(本日の表示) / LAYOUT_HORIZONTAL(曜日・日付を横一列) / LAYOUT_WEEKLY_GRID(週ごとの表形式)。
    font_regular_path / font_bold_path: 曜日・日付・タイトルに使うフォントファイル(未指定時はデフォルトフォント)。
    cell_font_size: 曜日・日付フォントサイズ(基準解像度 CELL_FONT_SIZE_REFERENCE_HEIGHT に対するpt数)。
        実際の描画サイズは画像の高さに比例して自動調整される。タイトル(月/年)のサイズもこれに連動する。
    stroke_enabled: True の場合、白背景の写真でも文字が読めるよう黒縁取りを付ける。
    highlight_date: (年, 月, 日) のタプル。この日付を強調表示する(未指定时为め表示なし)。
    weather_data: 天気情報辞書 {"emoji": str|None, "high_temp": int|None, "low_temp": int|None, "precipitation_prob": int|None}。
        layout=LAYOUT_TODAY のみ使用。
    """
    _validate_year_month(year, month)
    _validate_overlay_alpha(overlay_alpha)
    _validate_layout(layout)
    _validate_cell_font_size(cell_font_size)

    image = base_image.convert("RGBA")
    width, height = image.size

    side_margin = int(width * CALENDAR_SIDE_MARGIN_RATIO)
    bottom_margin = int(height * CALENDAR_BOTTOM_MARGIN_RATIO)
    if layout == LAYOUT_TODAY:
        # 本日の表示は余白を小さくして左下に寄せる
        side_margin = int(width * TODAY_SIDE_MARGIN_RATIO)
        bottom_margin = int(height * TODAY_BOTTOM_MARGIN_RATIO)
    top_padding = int(height * TITLE_TO_GRID_GAP_RATIO)
    title_to_grid_gap = int(height * TITLE_TO_GRID_GAP_RATIO)

    scaled_cell_font_size = max(
        1, round(cell_font_size * height / CELL_FONT_SIZE_REFERENCE_HEIGHT)
    )
    title_font_size = round(scaled_cell_font_size * TITLE_TO_CELL_FONT_SIZE_RATIO)

    # 曜日・日付の行数(横一列レイアウトは常に2行、週ごとグリッドは曜日ヘッダー+週数)
    n_rows = 2 if layout == LAYOUT_HORIZONTAL else len(_build_week_rows(year, month)) + 1

    title_block_height = round(title_font_size * TITLE_BLOCK_HEIGHT_FACTOR)
    row_height = round(scaled_cell_font_size * ROW_HEIGHT_FACTOR)
    content_height = row_height * n_rows
    if layout == LAYOUT_TODAY:
        # 本日の表示: 帯は日付(大)+タイトルの分だけにする
        content_height = round(title_font_size * TODAY_DATE_SIZE_RATIO * TODAY_DATE_BLOCK_HEIGHT_FACTOR)

    calendar_area_height = (
        top_padding + title_block_height + title_to_grid_gap + content_height + bottom_margin
    )

    overlay_top = height - calendar_area_height
    if overlay_alpha > 0:
        overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
        overlay_draw = ImageDraw.Draw(overlay)
        overlay_draw.rectangle(
            [0, overlay_top, width, height],
            fill=(*OVERLAY_COLOR, overlay_alpha),
        )
        image = Image.alpha_composite(image, overlay)

    regular_candidates = [font_regular_path] + FONT_CANDIDATES_REGULAR
    bold_candidates = [font_bold_path] + FONT_CANDIDATES_BOLD

    draw = ImageDraw.Draw(image)
    title_font = _load_font(bold_candidates, title_font_size)
    cell_font = _load_font(regular_candidates, scaled_cell_font_size)
    cell_font_bold = _load_font(bold_candidates, scaled_cell_font_size)

    # 今日強調用のフォント(基準サイズに倍率を掛けたもの)
    highlight_font = None
    if highlight_date is not None:
        highlight_size = round(scaled_cell_font_size * HIGHLIGHT_FONT_SIZE_RATIO)
        highlight_font = _load_font(regular_candidates, highlight_size)

    title_stroke_width = round(title_font_size * TEXT_STROKE_WIDTH_RATIO) if stroke_enabled else 0
    cell_stroke_width = round(scaled_cell_font_size * TEXT_STROKE_WIDTH_RATIO) if stroke_enabled else 0

    title_y = overlay_top + top_padding
    x = side_margin
    month_text = f"{MONTH_NAMES_EN[month - 1]} "
    draw.text(
        (x, title_y), month_text, font=title_font, fill=COLOR_WHITE,
        stroke_width=title_stroke_width, stroke_fill=TEXT_STROKE_COLOR,
    )
    month_width = draw.textlength(month_text, font=title_font)
    draw.text(
        (x + month_width, title_y), str(year), font=title_font, fill=COLOR_ACCENT_ORANGE,
        stroke_width=title_stroke_width, stroke_fill=TEXT_STROKE_COLOR,
    )

    if layout == LAYOUT_TODAY:
        # 本日レイアウト: 月年タイトルが上、日付・曜日・天気が下(間隔は狭く)
        title_glyph_bottom = title_y + title_font.getbbox("December 2026")[3]
        grid_top = title_glyph_bottom + int(height * TODAY_DATE_TITLE_GAP_RATIO)
    else:
        grid_top = title_y + title_block_height + title_to_grid_gap
    grid_bottom = grid_top + content_height
    grid_left = side_margin
    grid_right = width - side_margin
    grid_width = grid_right - grid_left

    if layout == LAYOUT_TODAY:
        # 今日レイアウト: タイトル + 本日数字(左寄せ) + 天気
        return _draw_today_layout(
            image, year, month, highlight_date,
            weather_data,
            title_font, cell_font, cell_font_bold, highlight_font,
            title_stroke_width, cell_stroke_width,
            side_margin, overlay_top, grid_top, grid_bottom, grid_width,
            title_font_size,
        )
    elif layout == LAYOUT_HORIZONTAL:
        _draw_horizontal_layout(
            draw, year, month, grid_left, grid_top, grid_width, grid_bottom,
            cell_font, cell_font_bold, cell_stroke_width,
            highlight_date, highlight_font,
        )
    else:
        _draw_weekly_grid_layout(
            draw, year, month, grid_left, grid_top, grid_width, grid_bottom,
            cell_font, cell_font_bold, cell_stroke_width,
            highlight_date, highlight_font,
        )

    return image.convert("RGB")


def _draw_horizontal_layout(
    draw, year, month, grid_left, grid_top, grid_width, grid_bottom,
    cell_font, cell_font_bold, stroke_width,
    highlight_date=None, highlight_font=None,
):
    """曜日1行+日付1行を月末まで横一列に並べるレイアウト。"""
    day_sequence = _build_day_sequence(year, month)
    n_days = len(day_sequence)
    col_width = grid_width / n_days

    row_height = (grid_bottom - grid_top) / 2
    weekday_row_y = grid_top
    date_row_y = grid_top + row_height

    for col_index, (day, weekday_index) in enumerate(day_sequence):
        is_weekend = weekday_index in WEEKEND_INDEXES
        color = COLOR_WEEKEND if is_weekend else COLOR_WHITE
        cell_x = grid_left + col_index * col_width
        label = WEEKDAY_LABELS_SUNDAY_FIRST[weekday_index]
        _draw_centered_text(
            draw, cell_x, weekday_row_y, col_width, row_height, label, cell_font_bold,
            color, stroke_width,
        )
        is_today = (
            highlight_date is not None
            and highlight_date[0] == year
            and highlight_date[1] == month
            and highlight_date[2] == day
        )
        font = highlight_font if is_today else cell_font
        _draw_centered_text(
            draw, cell_x, date_row_y, col_width, row_height, str(day), font,
            COLOR_HIGHLIGHT_TEXT if is_today else color, stroke_width,
        )


def _draw_weekly_grid_layout(
    draw, year, month, grid_left, grid_top, grid_width, grid_bottom,
    cell_font, cell_font_bold, stroke_width,
    highlight_date=None, highlight_font=None,
):
    """曜日ヘッダー1行 + 週ごとに改行する一般的なカレンダー表形式のレイアウト。"""
    week_rows = _build_week_rows(year, month)
    n_weeks = len(week_rows)
    n_cols = 7
    col_width = grid_width / n_cols
    row_height = (grid_bottom - grid_top) / (n_weeks + 1)  # +1 は曜日ヘッダー行

    for col_index in range(n_cols):
        is_weekend = col_index in WEEKEND_INDEXES
        color = COLOR_WEEKEND if is_weekend else COLOR_WHITE
        cell_x = grid_left + col_index * col_width
        label = WEEKDAY_LABELS_SUNDAY_FIRST[col_index]
        _draw_centered_text(
            draw, cell_x, grid_top, col_width, row_height, label, cell_font_bold,
            color, stroke_width,
        )

    for row_i, week in enumerate(week_rows, start=1):
        row_y = grid_top + row_i * row_height
        for col_index, day in enumerate(week):
            if day == 0:
                continue
            is_weekend = col_index in WEEKEND_INDEXES
            color = COLOR_WEEKEND if is_weekend else COLOR_WHITE
            cell_x = grid_left + col_index * col_width
            is_today = (
                highlight_date is not None
                and highlight_date[0] == year
                and highlight_date[1] == month
                and highlight_date[2] == day
            )
            font = highlight_font if is_today else cell_font
            _draw_centered_text(
                draw, cell_x, row_y, col_width, row_height, str(day), font,
                COLOR_HIGHLIGHT_TEXT if is_today else color, stroke_width,
            )


def _draw_centered_text(draw, x, y, cell_width, cell_height, text, font, fill, stroke_width=0, highlight=False):
    bbox = draw.textbbox((0, 0), text, font=font, stroke_width=stroke_width)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]
    center_x = x + (cell_width - text_w) / 2 - bbox[0]
    center_y = y + (cell_height - text_h) / 2 - bbox[1]
    if highlight:
        pad_x = max(2, int(cell_width * 0.12))
        pad_y = max(2, int(cell_height * 0.12))
        box_x1 = x + pad_x
        box_y1 = center_y - text_h // 2 - pad_y // 2
        box_x2 = x + cell_width - pad_x
        box_y2 = center_y + text_h // 2 + pad_y // 2
        box_x1 = max(box_x1, x)
        box_y1 = max(box_y1, y)
        box_x2 = min(box_x2, x + cell_width)
        box_y2 = min(box_y2, y + cell_height)
        if box_x2 > box_x1 and box_y2 > box_y1:
            draw.rectangle([box_x1, box_y1, box_x2, box_y2], fill=COLOR_HIGHLIGHT_BG)
    draw.text(
        (center_x, center_y), text, font=font, fill=COLOR_HIGHLIGHT_TEXT if highlight else fill,
        stroke_width=stroke_width, stroke_fill=TEXT_STROKE_COLOR,
    )


TODAY_DATE_BLOCK_HEIGHT_FACTOR = 0.75  # 日付ブロックの高さ(日付フォントサイズ比。数字の高さ約0.73em+余裕)
TODAY_SIDE_MARGIN_RATIO = 0.015   # 本日の表示: 左マージン(画像幅比)
TODAY_BOTTOM_MARGIN_RATIO = 0.015  # 本日の表示: 下マージン(画像高さ比)
TODAY_DATE_SIZE_RATIO = 1.8        # 本日の日付のフォントサイズ(タイトル比)
TODAY_WEATHER_SIZE_RATIO = 1.0      # 本日の天気のフォントサイズ(タイトル比)
TODAY_DATE_TITLE_GAP_RATIO = 0.015  # 日付とタイトルの間隔(画像高さ比)


def _draw_today_layout(
    image, year, month, highlight_date,
    weather_data,
    title_font, cell_font, cell_font_bold, highlight_font,
    title_stroke_width, cell_stroke_width,
    side_margin, overlay_top, grid_top, grid_bottom, grid_width,
    title_font_size,
):
    """「本日の表示」レイアウトを描画する。

    タイトル(月 年) → 本日の日付(大・左寄せ) + 天気 → 曜日
    """
    draw = ImageDraw.Draw(image)
    width, height = image.size

    # 本日の日付を取得
    today_day = highlight_date[2] if highlight_date else None
    today_weekday = ""
    if today_day is not None:
        try:
            import datetime
            d = datetime.date(year, month, today_day)
            # 英語の曜日名(date.weekday() は月曜=0)
            weekday_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
            today_weekday = weekday_names[d.weekday()]
        except (ValueError, OverflowError):
            today_weekday = ""

    # タイトル位置(既存のタイトル描画は既に済み)

    # 日付のフォントサイズ: タイトルと同じサイズ
    date_font = title_font.font_variant(size=max(1, round(title_font_size * TODAY_DATE_SIZE_RATIO)))

    # 日付テキスト(左寄せ)
    date_text = str(today_day) if today_day else ""
    date_bbox = draw.textbbox((0, 0), date_text, font=date_font)
    date_text_w = date_bbox[2] - date_bbox[0]
    date_text_h = date_bbox[3] - date_bbox[1]

    # 日付の位置: 左寄せ・グリッド領域の中央揃え(Y軸)
    date_x = side_margin
    # 月年タイトルのすぐ下に日付の上端を寄せる(grid_top はタイトル直下)
    date_y = grid_top - date_bbox[1]

    # 日付を描画(本日の場合は赤文字)
    is_today = highlight_date is not None and highlight_date[0] == year and highlight_date[1] == month and highlight_date[2] == today_day
    date_fill = COLOR_WHITE
    draw.text(
        (date_x, date_y), date_text, font=date_font, fill=date_fill,
        stroke_width=cell_stroke_width, stroke_fill=TEXT_STROKE_COLOR,
    )

    # 曜日(英語短縮形)を日付の右隣に、日付のベースラインに揃えて表示
    next_x = date_x + date_text_w + int(grid_width * 0.015)
    if today_weekday:
        weekday_font_size = max(1, round(title_font_size * TODAY_DATE_SIZE_RATIO))  # 日付と同サイズ
        weekday_font = _variant(title_font, weekday_font_size)  # 日付と同じ太字

        weekday_bbox = draw.textbbox((0, 0), today_weekday, font=weekday_font)
        weekday_text_w = weekday_bbox[2] - weekday_bbox[0]
        weekday_x = next_x - weekday_bbox[0]
        # 下端(ベースライン側)を日付の下端に揃える
        weekday_y = date_y + date_bbox[3] - weekday_bbox[3]
        draw.text(
            (weekday_x, weekday_y), today_weekday, font=weekday_font, fill=COLOR_WHITE,
            stroke_width=round(cell_stroke_width * 0.3), stroke_fill=TEXT_STROKE_COLOR,
        )
        next_x += weekday_text_w + int(grid_width * 0.012)

    # 天気を日付の右隣に表示
    if weather_data:
        emoji = weather_data.get("emoji")
        high_temp = weather_data.get("high_temp")
        low_temp = weather_data.get("low_temp")
        precip = weather_data.get("precipitation_prob")

        # 天気文字列を構築: "🌧️ 15/-5°C ☂80%"
        parts = []
        if emoji:
            parts.append(emoji)
        if high_temp is not None and low_temp is not None:
            parts.append(format_temperature_range(high_temp, low_temp))
        if precip is not None:
            parts.append(f"☂{precip}%")
        weather_str = " ".join(parts)

        if weather_str:
            weather_font_size = max(1, round(title_font_size * TODAY_WEATHER_SIZE_RATIO))
            weather_font = _variant(title_font, weather_font_size)  # 太字
            symbol_font = _load_font(FONT_CANDIDATES_SYMBOL, weather_font_size)

            # 通常フォント(Verdana等)には ☁☂ のグリフが無いため、記号だけ別フォントで描く
            weather_bbox = draw.textbbox((0, 0), "0/-0°C 0%", font=weather_font)
            weather_text_w = weather_bbox[2] - weather_bbox[0]
            weather_text_h = weather_bbox[3] - weather_bbox[1]

            # 日付の右側、日付のベースラインに揃えて配置
            weather_x = next_x
            weather_y = date_y + date_bbox[3] - weather_bbox[3]  # 下端を日付に揃える
            _draw_text_with_symbols(
                draw, weather_x, weather_y, weather_str, weather_font, symbol_font,
                COLOR_WHITE, round(cell_stroke_width * 0.5),
            )

    return image.convert("RGB")
