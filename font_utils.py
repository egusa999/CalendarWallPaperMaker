"""システムにインストール済みのフォントを列挙するユーティリティ。

Windows/Mac/Linux のいずれでも動くよう、OSごとのフォントディレクトリを
直接走査し、Pillow (ImageFont.truetype) で実際に読み込める(= 描画時にも
確実に使える)ファイルだけをフォント一覧として採用する。fc-list 等の
外部コマンドには依存しない。
"""

import logging
import os
import platform

from PIL import ImageFont

from constants import FONT_FAMILY_EXCLUDE_KEYWORDS

logger = logging.getLogger(__name__)

FontPathMap = dict[str, dict[str, str]]

_FONT_EXTENSIONS = (".ttf", ".ttc", ".otf")
_PROBE_FONT_SIZE = 24  # ファミリー名取得のために一時的に読み込む際のサイズ(描画には使わない)


def list_available_font_families() -> FontPathMap:
    """フォントファミリー名 -> {"regular": path, "bold": path} の辞書を返す。

    実際に Pillow で開けたフォントだけを候補にするため、後段の描画処理で
    「フォントが見つからずデフォルトフォントにフォールバックする」ことがない。
    """
    candidates_by_family: dict[str, list[tuple[str, str]]] = {}

    for font_path in _iter_font_files(_font_search_directories()):
        probed = _probe_font(font_path)
        if probed is None:
            continue
        family, style = probed
        if not family:
            continue
        if any(keyword in family for keyword in FONT_FAMILY_EXCLUDE_KEYWORDS):
            continue
        candidates_by_family.setdefault(family, []).append((font_path, style))

    families: FontPathMap = {}
    for family, entries in candidates_by_family.items():
        regular_path = _pick_best_style(entries, want_bold=False)
        bold_path = _pick_best_style(entries, want_bold=True)
        # 実際に指定サイズで読み込めることを最終確認してから採用する
        if _load_font_safely(regular_path) is None:
            continue
        families[family] = {
            "regular": regular_path,
            "bold": bold_path if _load_font_safely(bold_path) is not None else regular_path,
        }

    if not families:
        logger.warning("利用可能なフォントが見つかりませんでした。Pillowの組み込みフォントを使用します。")
        return _builtin_fallback_families()
    return families


def _font_search_directories() -> list[str]:
    system = platform.system()
    dirs: list[str] = []

    if system == "Windows":
        windir = os.environ.get("WINDIR", r"C:\Windows")
        dirs.append(os.path.join(windir, "Fonts"))
        local_appdata = os.environ.get("LOCALAPPDATA")
        if local_appdata:
            dirs.append(os.path.join(local_appdata, "Microsoft", "Windows", "Fonts"))
    elif system == "Darwin":
        dirs += [
            "/System/Library/Fonts",
            "/Library/Fonts",
            os.path.expanduser("~/Library/Fonts"),
        ]
    else:
        dirs += [
            "/usr/share/fonts",
            "/usr/local/share/fonts",
            os.path.expanduser("~/.fonts"),
            os.path.expanduser("~/.local/share/fonts"),
        ]

    return [d for d in dirs if os.path.isdir(d)]


def _iter_font_files(directories: list[str]):
    for base in directories:
        for root, _dirs, files in os.walk(base):
            for name in files:
                if name.lower().endswith(_FONT_EXTENSIONS):
                    yield os.path.join(root, name)


def _probe_font(font_path: str) -> tuple[str, str] | None:
    """フォントファイルを実際に読み込み、(ファミリー名, スタイル名) を返す。読めなければ None。"""
    font = _load_font_safely(font_path)
    if font is None:
        return None
    try:
        name = font.getname()
    except Exception:
        return None
    if not name or len(name) != 2:
        return None
    return name[0], name[1] or ""


def _load_font_safely(font_path: str) -> ImageFont.FreeTypeFont | None:
    try:
        return ImageFont.truetype(font_path, _PROBE_FONT_SIZE)
    except Exception:
        return None


def _pick_best_style(entries: list[tuple[str, str]], want_bold: bool) -> str:
    """(path, style) の候補群から、Italic/Obliqueを避けつつ目的のウェイトに最も近いものを選ぶ。"""
    def score(style: str) -> int:
        style_lower = style.lower()
        is_bold = "bold" in style_lower
        is_slanted = "italic" in style_lower or "oblique" in style_lower
        is_plain = style_lower in ("regular", "book", "roman", "normal", "")

        points = 0
        points += 2 if is_bold == want_bold else 0
        points += 2 if not is_slanted else 0
        points += 1 if is_plain else 0
        return points

    best_path, _ = max(entries, key=lambda item: score(item[1]))
    return best_path


def _builtin_fallback_families() -> FontPathMap:
    """フォントが1つも見つからない極端な環境向けの最終フォールバック。

    Pillow の組み込みビットマップフォントはサイズ指定を無視するため、
    見た目のスライダー操作は反映されなくなる(その旨は上位でログ済み)。
    """
    default_font = ImageFont.load_default()
    path = getattr(default_font, "path", "")
    return {
        "(組み込みフォント)": {"regular": path, "bold": path},
    }
