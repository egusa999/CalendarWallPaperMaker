"""アプリ全体で使う定数(マジックナンバー・マジックワードの集約先)。"""

# --- バージョン(ウィンドウのタイトル・トレイ・ログに表示。変更を配布するたびに上げる) ---
APP_VERSION = "1.2.0"

# --- 天気の場所 ---
WEATHER_LOCATION_AUTO = ""  # 現在地(wttr.in が接続元のIPアドレスから推定)
DEFAULT_WEATHER_LOCATION = "岡山"  # "Okayama" は県の中央付近に解決されるため日本語で指定する
WEATHER_LOCATION_PRESETS = [
    "岡山", "倉敷", "札幌", "仙台", "東京", "横浜", "名古屋", "京都", "大阪", "神戸",
    "広島", "高松", "福岡", "那覇",
]
WEATHER_LOCATION_MAX_LENGTH = 100

# --- 出力解像度プリセット (代表的な16:9画面解像度) ---
# 各タプル: (表示ラベル, 幅, 高さ)
RESOLUTION_PRESETS = [
    ("1280 x 720 (HD)", 1280, 720),
    ("1366 x 768 (HD+)", 1366, 768),
    ("1600 x 900 (HD+)", 1600, 900),
    ("1920 x 1080 (フルHD)", 1920, 1080),
    ("2560 x 1440 (WQHD)", 2560, 1440),
    ("3840 x 2160 (4K UHD)", 3840, 2160),
]
DEFAULT_RESOLUTION_LABEL = "1920 x 1080 (フルHD)"

# --- 出力画像サイズのデフォルト値(解像度未選択時のフォールバック) ---
OUTPUT_WIDTH = 1920
OUTPUT_HEIGHT = 1080

# --- 出力フォーマット ---
FORMAT_PNG = "PNG"
FORMAT_JPEG = "JPEG"
OUTPUT_FORMATS = [FORMAT_PNG, FORMAT_JPEG]
DEFAULT_OUTPUT_FORMAT = FORMAT_PNG
JPEG_SAVE_QUALITY = 95

# --- カレンダー描画レイアウト種別 ---
LAYOUT_HORIZONTAL = "horizontal"     # 曜日1行+日付1行を月末まで横一列に並べる
LAYOUT_WEEKLY_GRID = "weekly_grid"   # 週ごとに改行する一般的なカレンダー形式
LAYOUT_TODAY = "today"               # 本日の日付と天気を表示
CALENDAR_LAYOUTS = [LAYOUT_TODAY, LAYOUT_HORIZONTAL, LAYOUT_WEEKLY_GRID]
LAYOUT_LABELS = {
    LAYOUT_TODAY: "本日の表示",
    LAYOUT_HORIZONTAL: "横一列",
    LAYOUT_WEEKLY_GRID: "週ごとグリッド",
}
DEFAULT_LAYOUT = LAYOUT_TODAY

# --- カレンダー描画共通レイアウト ---
# カレンダー帯の高さはフォントサイズから動的に算出する(固定比率だと、
# フォントサイズを上げたときに曜日行・日付行・週の行同士が重なってしまうため)。
ROW_HEIGHT_FACTOR = 1.4        # 各行の高さ = 曜日・日付フォントサイズ × この係数(行間確保)
TITLE_BLOCK_HEIGHT_FACTOR = 1.3  # タイトル行の高さ = タイトルフォントサイズ × この係数

CALENDAR_SIDE_MARGIN_RATIO = 0.03  # 左右マージン(画像幅に対する割合)
CALENDAR_BOTTOM_MARGIN_RATIO = 0.04  # 下マージン(画像高さに対する割合)

# タイトル(月/年)フォントサイズは、曜日・日付フォントサイズ(cell_font_size)に連動させる。
# こうすることで「曜日・日付のサイズ」スライダー1つで年月の見た目も一緒に大きくなる。
TITLE_TO_CELL_FONT_SIZE_RATIO = 1.45

# 曜日・日付フォントサイズは「基準解像度の高さに対するpt数」で管理する。
# こうすることで解像度を変えても見た目のサイズ比が保たれる。
CELL_FONT_SIZE_REFERENCE_HEIGHT = 1080
CELL_FONT_SIZE_MIN = 16
CELL_FONT_SIZE_MAX = 96
CELL_FONT_SIZE_DEFAULT = 40  # 従来比(旧: 1080pxで約22px)より大きめのデフォルト値

TITLE_TO_GRID_GAP_RATIO = 0.015  # タイトルとカレンダー本体の間隔

# --- 半透明の背景帯(可読性確保用) ---
OVERLAY_COLOR = (0, 0, 0)
OVERLAY_ALPHA_DEFAULT = 0  # 黒帯なし  # 0(完全透過・帯なし) - 255(不透明)
OVERLAY_ALPHA_MIN = 0
OVERLAY_ALPHA_MAX = 255

# --- 色 ---
COLOR_WHITE = (255, 255, 255)
COLOR_ACCENT_ORANGE = (255, 140, 0)  # 月名・週末の強調色
COLOR_WEEKEND = (255, 140, 0)
COLOR_HIGHLIGHT_TEXT = (255, 0, 0)  # 今日強調表示の文字色(赤)
COLOR_HIGHLIGHT_BG = (255, 0, 0, 60)  # 今日強調表示の背景色(RGBA, 半透明赤)
HIGHLIGHT_FONT_SIZE_RATIO = 1.5  # 今日強調表示のフォントサイズ倍率

# --- 文字の縁取り(白背景の写真でも読めるようにする可読性対策) ---
TEXT_STROKE_COLOR = (0, 0, 0)
TEXT_STROKE_WIDTH_RATIO = 0.07  # フォントサイズに対する縁取り太さの割合
STROKE_ENABLED_DEFAULT = True

# --- 曜日 ---
# Python の calendar モジュールは月曜始まり(0=月)なので、
# 見た目を日曜始まりにするため表示用に並べ替える。
WEEKDAY_LABELS_SUNDAY_FIRST = ["S", "M", "T", "W", "T", "F", "S"]
WEEKEND_INDEXES = (0, 6)  # WEEKDAY_LABELS_SUNDAY_FIRST 内での日曜・土曜の位置

MONTH_NAMES_EN = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]

# --- フォント候補(存在するものを先頭から探して使用するフォールバック) ---
FONT_CANDIDATES_BOLD = [
    "C:/Windows/Fonts/verdanab.ttf",  # 既定フォント Verdana(Windows)
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]
FONT_CANDIDATES_REGULAR = [
    "C:/Windows/Fonts/verdana.ttf",  # 既定フォント Verdana(Windows)
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]
# 記号(☁☂など)用フォント。Verdana などの通常フォントには記号グリフが無いため別フォントで描く。
FONT_CANDIDATES_SYMBOL = [
    "C:/Windows/Fonts/seguisym.ttf",   # Windows: Segoe UI Symbol
    "/System/Library/Fonts/Apple Symbols.ttf",  # macOS
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",  # Linux
]
DEFAULT_FONT_FAMILY = "Verdana"

# --- フォント一覧取得時に除外するファミリー名キーワード(記号専用フォント等) ---
FONT_FAMILY_EXCLUDE_KEYWORDS = ["Symbols", "D050000L", "Z003", "C059", "P052"]

# --- ファイル選択ダイアログ ---
IMAGE_FILE_TYPES = [
    ("画像ファイル", "*.jpg *.jpeg *.png *.bmp *.webp"),
    ("すべてのファイル", "*.*"),
]
FORMAT_EXTENSIONS = {
    FORMAT_PNG: ".png",
    FORMAT_JPEG: ".jpg",
}
FORMAT_FILE_TYPES = {
    FORMAT_PNG: [("PNG画像", "*.png")],
    FORMAT_JPEG: [("JPEG画像", "*.jpg *.jpeg")],
}

# --- 年の選択範囲(GUIのスピンボックス用) ---
YEAR_MIN = 2000
YEAR_MAX = 2100

PREVIEW_MAX_WIDTH = 800
PREVIEW_MAX_HEIGHT = 450
