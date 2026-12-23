"""天気情報の取得モジュール。

デフォルト: wttr.in(無料・APIキー不要)
オプション: OpenWeatherMap(APIキーが必要)
"""

import json
import logging
import re
import urllib.parse
import urllib.request
from types import SimpleNamespace

logger = logging.getLogger(__name__)

HTTP_TIMEOUT_SEC = 10


def _fetch_url(url: str) -> SimpleNamespace:
    """URLを取得する(curl外部プロセスは使わない: Windowsでコンソール窓が一瞬出るため)。

    成功なら returncode=0 と stdout(本文)、HTTPエラー・通信失敗なら OSError を送出する。
    """
    req = urllib.request.Request(url, headers={"User-Agent": "curl/8"})  # wttr.in は curl 風UAで簡潔な形式を返す
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_SEC) as resp:
        return SimpleNamespace(returncode=0, stdout=resp.read().decode("utf-8", errors="replace"))


# 天気取得ソース
WEATHER_SOURCE_WTTR = "wttr"
WEATHER_SOURCE_OPENWEATHER = "openweather"
DEFAULT_WEATHER_SOURCE = WEATHER_SOURCE_WTTR


def _wttr_url(location: str, fmt: str) -> str:
    """wttr.in のURLを作る(日本語の地名も可。空文字なら接続元IPから現在地を推定)。"""
    return f"https://wttr.in/{urllib.parse.quote(location.strip(), safe='')}?format={fmt}"


def _parse_place(data: dict) -> str | None:
    """実際に天気を取得した地点名を返す(例: "Kurashiki, Okayama")。無ければ None。"""
    try:
        area = data["nearest_area"][0]
        names = [area[key][0]["value"] for key in ("areaName", "region")]
        names = ["".join(ch for ch in name if ch.isprintable()).strip() for name in names]
    except (KeyError, IndexError, TypeError):
        return None
    return ", ".join(dict.fromkeys(name for name in names if name)) or None


def fetch_weather_wttr(location: str = "Japan") -> str:
    """wttr.inから天気を取得する(APIキー不要)。

    例: "晴のち曇 / 18→22°C"
    """
    try:
        result = _fetch_url(_wttr_url(location, "%c+%C"))
        if result.returncode == 0 and result.stdout.strip():
            # 例: "☀️ +22°C" または " partly cloudy "
            text = result.stdout.strip()
            # 温度を抽出(例: +18°C → 18, -3°C → -3)
            temp_match = re.search(r"([+-]?\d+)°[CF]?", text)
            condition = re.sub(r"[+-]?\d+°[CF]?", "", text).strip()
            if temp_match:
                temp = temp_match.group(1)
                return f"{condition} {temp}°C".strip()
            return text
    except OSError as exc:
        logger.warning("wttr.inからの天気取得に失敗: %s", exc)
    return ""


def fetch_weather_detailed_wttr(location: str = "Japan") -> dict:
    """wttr.inから詳細天気を取得する(JSON形式)。

    返り値: {
        "emoji": str,   # 天気絵文字(例: "🌧️")
        "high_temp": int,  # 最高気温(℃)
        "low_temp": int,   # 最低気温(℃)
        "precipitation_prob": int,  # 降水確率(%)
        "place": str,  # 実際に取得した地点名(成功時のみ。不明ならNone)
    }
    取得失敗時は全Noneを返す。
    """
    try:
        result = _fetch_url(_wttr_url(location, "j1"))
        if result.returncode != 0:
            logger.warning("wttr.inのJSON取得に失敗(HTTPエラー)")
            return {"emoji": None, "high_temp": None, "low_temp": None, "precipitation_prob": None}

        data = json.loads(result.stdout)

        # 天気絵文字: current_conditionのweatherDescから取得
        emoji = ""
        current = data.get("current_condition", [{}])[0]
        weather_desc = current.get("weatherDesc", [{}])[0].get("value", "")
        # 天気説明に絵文字が含まれていれば使う
        import re as _re
        emoji_match = _re.search(r"[\U0001F300-\U0001F9FF]", weather_desc)
        if emoji_match:
            emoji = emoji_match.group(0)
        else:
            # 絵文字がない場合は簡易マッピング
            desc_lower = weather_desc.lower()
            if "clear" in desc_lower or "sunny" in desc_lower or "fine" in desc_lower:
                emoji = "☀️"
            elif "partly cloudy" in desc_lower or "partial cloud" in desc_lower:
                emoji = "⛅"
            elif "cloudy" in desc_lower or "overcast" in desc_lower:
                emoji = "☁️"
            elif "rain" in desc_lower or "drizzle" in desc_lower or "shower" in desc_lower:
                emoji = "🌧️"
            elif "thunder" in desc_lower or "storm" in desc_lower:
                emoji = "⛈️"
            elif "snow" in desc_lower or "sleet" in desc_lower or "hail" in desc_lower:
                emoji = "🌨️"
            elif "fog" in desc_lower or "mist" in desc_lower:
                emoji = "🌫️"
            else:
                emoji = "🌤️"

        # 最高/最低気温: todayのforecastから
        weather_list = data.get("weather", [])
        high_temp = None
        low_temp = None
        if weather_list:
            today = weather_list[0]
            high_temp = int(today.get("maxtempC", 0) or 0)
            low_temp = int(today.get("mintempC", 0) or 0)

        # 降水確率: hourlyから最大値を取得
        precipitation_prob = None
        if weather_list:
            hourly = weather_list[0].get("hourly", [])
            max_rain = 0
            for h in hourly:
                chance = int(h.get("chanceofrain", 0) or 0)
                if chance > max_rain:
                    max_rain = chance
            precipitation_prob = max_rain if max_rain > 0 else None

        return {
            "emoji": emoji,
            "high_temp": high_temp,
            "low_temp": low_temp,
            "precipitation_prob": precipitation_prob,
            "place": _parse_place(data),
        }
    except (OSError, json.JSONDecodeError, KeyError, ValueError) as exc:
        logger.warning("wttr.inからの詳細天気取得に失敗: %s", exc)
    return {"emoji": None, "high_temp": None, "low_temp": None, "precipitation_prob": None}


def fetch_weather_openweather(
    lat: float, lon: float, api_key: str, lang: str = "ja"
) -> str:
    """OpenWeatherMapから天気を取得する(APIキー必要)。

    例: "晴 / 18°C"
    """
    try:
        import urllib.request
        import json

        url = (
            f"https://api.openweathermap.org/data/2.5/weather?"
            f"lat={lat}&lon={lon}&appid={api_key}&units=metric&lang={lang}"
        )
        req = urllib.request.Request(url, headers={"User-Agent": "CalendarWallpaper/1.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())

        main = data.get("weather", [{}])[0].get("main", "")
        desc = data.get("weather", [{}])[0].get("description", "")
        temp = data.get("main", {}).get("temp", 0)

        # 日本語の説明があればそれを使う
        display = desc if desc and desc != main else main
        return f"{display} / {temp:.0f}°C"
    except Exception as exc:
        logger.warning("OpenWeatherMapからの天気取得に失敗: %s", exc)
    return ""


def fetch_weather(
    source: str = DEFAULT_WEATHER_SOURCE,
    location: str = "Japan",
    lat: float | None = None,
    lon: float | None = None,
    api_key: str | None = None,
) -> str:
    """天気情報を取得する(旧形式・文字列)。

    source: "wttr"(デフォルト) または "openweather"
    location: wttr.in 用の場所(例: "Tokyo", "Japan")
    lat/lon: OpenWeatherMap 用の座標
    api_key: OpenWeatherMap のAPIキー

    取得失敗時は空文字列を返す。
    """
    if source == WEATHER_SOURCE_OPENWEATHER:
        if not api_key:
            logger.warning("OpenWeatherMap用APIキーが未設定です。wttr.inにフォールバックします。")
            return fetch_weather_wttr(location)
        if lat is None or lon is None:
            logger.warning("OpenWeatherMap用座標が未設定です。wttr.inにフォールバックします。")
            return fetch_weather_wttr(location)
        return fetch_weather_openweather(lat, lon, api_key)

    return fetch_weather_wttr(location)


def fetch_weather_detailed(
    source: str = DEFAULT_WEATHER_SOURCE,
    location: str = "Japan",
    lat: float | None = None,
    lon: float | None = None,
    api_key: str | None = None,
) -> dict:
    """天気情報を詳細取得する(新形式・辞書)。

    返り値: {
        "emoji": str | None,   # 天気絵文字
        "high_temp": int | None,  # 最高気温
        "low_temp": int | None,   # 最低気温
        "precipitation_prob": int | None,  # 降水確率(%)
    }
    """
    if source == WEATHER_SOURCE_OPENWEATHER:
        if not api_key:
            logger.warning("OpenWeatherMap用APIキーが未設定です。wttr.inにフォールバックします。")
            return fetch_weather_detailed_wttr(location)
        if lat is None or lon is None:
            logger.warning("OpenWeatherMap用座標が未設定です。wttr.inにフォールバックします。")
            return fetch_weather_detailed_wttr(location)
        return fetch_weather_detailed_openweather(lat, lon, api_key)

    return fetch_weather_detailed_wttr(location)


def fetch_weather_detailed_openweather(
    lat: float, lon: float, api_key: str,
) -> dict:
    """OpenWeatherMapから詳細天気を取得する。"""
    try:
        import urllib.request
        import json

        url = (
            f"https://api.openweathermap.org/data/2.5/weather?"
            f"lat={lat}&lon={lon}&appid={api_key}&units=metric"
        )
        req = urllib.request.Request(url, headers={"User-Agent": "CalendarWallpaper/1.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())

        main = data.get("weather", [{}])[0].get("main", "")
        desc = data.get("weather", [{}])[0].get("description", "")
        temp = data.get("main", {}).get("temp", 0)

        # 簡易マッピング
        emoji = _map_openweather_to_emoji(main, desc)

        return {
            "emoji": emoji,
            "high_temp": None,
            "low_temp": None,
            "precipitation_prob": None,
        }
    except Exception as exc:
        logger.warning("OpenWeatherMapからの詳細天気取得に失敗: %s", exc)
    return {"emoji": None, "high_temp": None, "low_temp": None, "precipitation_prob": None}


def _map_openweather_to_emoji(main: str, desc: str) -> str:
    """OpenWeatherMapの天気メインから絵文字をマッピング。"""
    main_lower = main.lower()
    desc_lower = desc.lower()
    if "clear" in main_lower or "sunny" in main_lower:
        return "☀️"
    elif "cloud" in main_lower:
        return "☁️"
    elif "rain" in main_lower or "drizzle" in main_lower:
        return "🌧️"
    elif "thunder" in main_lower or "storm" in main_lower:
        return "⛈️"
    elif "snow" in main_lower or "ice" in main_lower:
        return "🌨️"
    elif "fog" in main_lower or "mist" in main_lower:
        return "🌫️"
    return "🌤️"
