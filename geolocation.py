"""天気の場所を決めるための位置情報(Windowsの現在地・世界の地名検索)。

どちらも失敗時は None / 空リストを返し、呼び出し側で代替手段に切り替える。
座標は約1km単位(小数第2位)に丸め、正確な位置を外部へ送らない。
"""

import json
import logging
import math
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request

logger = logging.getLogger(__name__)

SEARCH_URL = "https://geocoding-api.open-meteo.com/v1/search"  # 無料・APIキー不要(非商用)
SEARCH_TIMEOUT_SEC = 10
SEARCH_MAX_RESULTS = 8
DEVICE_LOCATION_WAIT_SEC = 12
_CREATE_NO_WINDOW = 0x08000000  # コンソール窓を出さない(rules.md F-5)

# System.Device は Windows PowerShell 5.1 (.NET Framework) に標準で入っている
_DEVICE_LOCATION_SCRIPT = f"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Device
$w = New-Object System.Device.Location.GeoCoordinateWatcher
$w.Start($true)
$limit = (Get-Date).AddSeconds({DEVICE_LOCATION_WAIT_SEC})
while ($w.Position.Location.IsUnknown -and $w.Permission -ne 'Denied' -and (Get-Date) -lt $limit) {{
    Start-Sleep -Milliseconds 200
}}
$p = $w.Position.Location
$w.Stop()
if (-not $p.IsUnknown) {{
    [string]::Format([Globalization.CultureInfo]::InvariantCulture, '{{0:F4}},{{1:F4}}', $p.Latitude, $p.Longitude)
}}
"""


def format_coordinates(latitude, longitude) -> str | None:
    """緯度・経度を wttr.in に渡せる "34.66,133.93" 形式にする。不正値は None。"""
    try:
        lat, lon = float(latitude), float(longitude)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(lat) and math.isfinite(lon) and abs(lat) <= 90 and abs(lon) <= 180):
        return None
    return f"{lat:.2f},{lon:.2f}"


def get_device_coordinates() -> str | None:
    """Windowsの位置情報サービスから現在地を取る。Windows以外・無効・未許可なら None。"""
    if sys.platform != "win32":
        return None
    powershell = os.path.join(
        os.environ.get("SystemRoot", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    try:
        result = subprocess.run(
            [powershell, "-NoProfile", "-NonInteractive", "-Command", _DEVICE_LOCATION_SCRIPT],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace",
            timeout=DEVICE_LOCATION_WAIT_SEC + 10, creationflags=_CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        logger.warning("Windowsの位置情報を取得できません: %s", exc)
        return None
    match = re.fullmatch(r"(-?\d+\.\d+),(-?\d+\.\d+)", result.stdout.strip())
    if not match:
        logger.warning("Windowsの位置情報を取得できません(終了コード %d)", result.returncode)
        return None
    return format_coordinates(*match.groups())


def _search(name: str, language: str) -> list[dict]:
    query = urllib.parse.urlencode({"name": name, "count": SEARCH_MAX_RESULTS, "language": language})
    try:
        with urllib.request.urlopen(f"{SEARCH_URL}?{query}", timeout=SEARCH_TIMEOUT_SEC) as resp:
            results = json.loads(resp.read()).get("results", [])
    except (OSError, ValueError, AttributeError) as exc:
        logger.warning("地名検索に失敗: %s", exc)
        return []
    return [r for r in results if isinstance(r, dict)] if isinstance(results, list) else []


def search_places(name: str, language: str = "ja") -> list[tuple[str, str]]:
    """地名を世界中から検索し、[(表示名, "緯度,経度"), ...] を返す。"""
    name = name.strip()
    if not name:
        return []
    queries = [name]
    # 「岡山」「倉敷」のような漢字の市名は「市」が無いと見つからないため、付けた形を先に探す
    if re.fullmatch(r"[\u3005\u4e00-\u9fff]+", name) and name[-1] not in "市区町村都道府県":
        queries.insert(0, name + "市")
    places: dict[str, str] = {}  # 座標 → 表示名(重複を除く)
    for query in queries:
        for item in _search(query, language):
            coordinates = format_coordinates(item.get("latitude"), item.get("longitude"))
            parts = [item.get(key) for key in ("name", "admin1", "country")]
            label = ", ".join(dict.fromkeys(p for p in parts if isinstance(p, str) and p))
            if coordinates and label:
                places.setdefault(coordinates, label)
    return [(label, coordinates) for coordinates, label in places.items()][:SEARCH_MAX_RESULTS]
