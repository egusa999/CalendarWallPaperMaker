"""タスクトレイ常駐・OS起動時の自動起動・壁紙適用のOS依存処理。

pystray が未インストールの環境ではトレイ機能だけが無効になる(アプリ本体は動く)。
"""

import json
import logging
import os
import subprocess
import sys

from constants import APP_VERSION
from i18n import t

logger = logging.getLogger(__name__)

try:
    import pystray
except Exception:  # ImportError や、GUI無しの環境での初期化失敗
    pystray = None

APP_NAME = "CalendarWallpaperMaker"
SETTINGS_PATH = os.path.expanduser("~/.calendar_wallpaper_settings.json")
_APP_PY = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.py")


def is_frozen() -> bool:
    """PyInstaller で exe 化されて動いているか。"""
    return bool(getattr(sys, "frozen", False))


def resource_path(*parts: str) -> str:
    """同梱ファイル(assets など)のパス。exe化時は展開先(_MEIPASS)、通常はこのファイルの隣。"""
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, *parts)


def tray_available() -> bool:
    return pystray is not None


# ---- 設定の保存 -------------------------------------------------------------

def load_settings() -> dict:
    try:
        with open(SETTINGS_PATH, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(settings: dict) -> None:
    try:
        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(settings, f, ensure_ascii=False, indent=2)
    except OSError:
        logger.exception("設定の保存に失敗しました: %s", SETTINGS_PATH)


# ---- 自動起動 ---------------------------------------------------------------

def _launch_command() -> list[str]:
    if is_frozen():
        return [sys.executable, "--tray"]  # exe 自身を起動する
    exe = sys.executable
    if sys.platform == "win32":
        pythonw = os.path.join(os.path.dirname(exe), "pythonw.exe")
        if os.path.isfile(pythonw):
            exe = pythonw  # コンソールを出さない
    return [exe, _APP_PY, "--tray"]


def _linux_autostart_path() -> str:
    return os.path.expanduser(f"~/.config/autostart/{APP_NAME}.desktop")


def autostart_supported() -> bool:
    return sys.platform == "win32" or sys.platform.startswith("linux")


def is_autostart_enabled() -> bool:
    if sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run"
            ) as key:
                winreg.QueryValueEx(key, APP_NAME)
            return True
        except OSError:
            return False
    if sys.platform.startswith("linux"):
        return os.path.isfile(_linux_autostart_path())
    return False


def set_autostart(enabled: bool) -> None:
    """OSログイン時の自動起動を有効/無効にする。非対応OSは NotImplementedError。"""
    cmd = _launch_command()
    if sys.platform == "win32":
        import winreg
        with winreg.CreateKey(
            winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run"
        ) as key:
            if enabled:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, subprocess.list2cmdline(cmd))
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
    elif sys.platform.startswith("linux"):
        path = _linux_autostart_path()
        if enabled:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(
                    "[Desktop Entry]\nType=Application\n"
                    f"Name={APP_NAME}\nExec={' '.join(repr(c) if ' ' in c else c for c in cmd)}\n"
                    "X-GNOME-Autostart-enabled=true\n"
                )
        elif os.path.isfile(path):
            os.remove(path)
    else:
        raise NotImplementedError("このOSの自動起動設定には対応していません。")


# ---- 壁紙の適用 -------------------------------------------------------------

def apply_wallpaper_file(path: str) -> bool:
    """画像ファイルをデスクトップ壁紙に設定する。成功したら True。"""
    if not os.path.isfile(path):
        logger.warning("壁紙ファイルが存在しません: %s", path)
        return False
    if sys.platform == "win32":
        import ctypes
        SPI_SETDESKWALLPAPER, UPDATE_AND_SEND = 20, 3
        return bool(ctypes.windll.user32.SystemParametersInfoW(
            SPI_SETDESKWALLPAPER, 0, os.path.abspath(path), UPDATE_AND_SEND))
    if sys.platform == "darwin":
        script = f'tell application "System Events" to set picture of every desktop to "{path}"'
        return subprocess.run(["osascript", "-e", script], capture_output=True).returncode == 0
    for cmd in (
        ["feh", "--bg-fill", path],
        ["gsettings", "set", "org.gnome.desktop.background", "picture-uri", f"file://{path}"],
    ):
        try:
            if subprocess.run(cmd, capture_output=True, timeout=10).returncode == 0:
                return True
        except (FileNotFoundError, subprocess.TimeoutExpired):
            continue
    return False


# ---- トレイアイコン ---------------------------------------------------------

def create_tray_icon(on_open, on_refresh, on_quit):
    """トレイアイコンを作る(pystray未導入なら None)。run_detached() で起動すること。"""
    if pystray is None:
        return None
    from PIL import Image
    icon_path = resource_path("assets", "app_icon.png")
    try:
        img = Image.open(icon_path).convert("RGBA").resize((64, 64), Image.LANCZOS)
    except (OSError, ValueError):
        logger.warning("トレイ用アイコンを読めません: %s(単色で代用)", icon_path)
        img = Image.new("RGBA", (64, 64), (226, 48, 48, 255))
    menu = pystray.Menu(
        pystray.MenuItem(t("tray_open"), lambda: on_open(), default=True),
        pystray.MenuItem(t("tray_refresh"), lambda: on_refresh()),
        pystray.MenuItem(t("tray_quit"), lambda: on_quit()),
    )
    return pystray.Icon(APP_NAME, img, f"{t('app_title')} v{APP_VERSION}", menu)


# ---- 二重起動の防止 ---------------------------------------------------------
# ローカルホストのポートを1つだけ占有する方式(OS共通)。2つ目の起動は、
# 先に動いている側へ「開く」を送って自分は終了する。
SINGLE_INSTANCE_PORT = 47653
_SHOW_MESSAGE = b"show"


def acquire_single_instance(on_show):
    """最初の起動なら待受ソケットを返す(on_show は別スレッドから呼ばれる)。
    すでに起動中なら先客へ「開く」を送って None を返す。"""
    import socket
    import threading

    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        server.bind(("127.0.0.1", SINGLE_INSTANCE_PORT))
        server.listen(5)
    except OSError:
        server.close()
        try:
            with socket.create_connection(("127.0.0.1", SINGLE_INSTANCE_PORT), timeout=2) as c:
                c.sendall(_SHOW_MESSAGE)
        except OSError:
            logger.warning("起動中のインスタンスへ接続できませんでした。")
        return None

    def serve():
        while True:
            try:
                conn, _ = server.accept()
            except OSError:
                return  # 終了
            with conn:
                try:
                    conn.settimeout(1)
                    if conn.recv(16) == _SHOW_MESSAGE:
                        on_show()
                except OSError:
                    pass

    threading.Thread(target=serve, daemon=True).start()
    return server
